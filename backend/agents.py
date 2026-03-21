"""
Four-phase pipeline: user prompt → understanding → Python code → local execution → insights.

Data never leaves the machine. Only the dataset schema (column names + dtypes)
is sent to the LLM so it can write valid pandas code.
"""

import asyncio
import traceback

import anthropic
import pandas as pd

from executor import execute_code

# ── System prompts ───────────────────────────────────────────────────────────

_UNDERSTANDING_SYSTEM = """You are a concise data analysis planner.
Given a user question and the dataset schema, output a brief analysis plan (2-4 bullet points):
- Which columns are relevant
- What chart type or analysis is needed
- Any transformations or aggregations required
Be concise. No code, no prose — just the plan."""

_CODE_SYSTEM = """You are an expert Python data scientist.
Generate clean, executable Python code that fulfils the user's request.

STRICT RULES — follow exactly:
- `df` is already loaded — never read from files.
- Available: `pd` (pandas), `np` (numpy), `plt` (matplotlib.pyplot), `sns` (seaborn).
- For every chart: create it, then call plt.show() so it is captured.
- For tabular / numeric results: use print().
- If you compute a result DataFrame, assign it to a variable named `result`.
- Output ONLY raw Python code. No markdown fences, no backticks, no prose.
- Add short inline comments explaining each step."""

_INSIGHTS_SYSTEM = """You are a data analyst explaining results to a non-technical user.
Given the user's question and the execution result, write 2-3 plain-English sentences explaining:
1. What the result shows
2. Any notable patterns or takeaways
Be specific to the actual data. No code. No markdown."""

_GUIDANCE_SYSTEM = """You are a helpful data analysis assistant.
The Python code generated to answer the user's question failed with an error.
Explain in 2-3 plain-English sentences:
1. What went wrong (without showing raw Python tracebacks).
2. How the user should rephrase or adjust their question to get a correct result.
Be concise and friendly."""


# ── Helper ──────────────────────────────────────────────────────────────────────

def get_df_schema(df: pd.DataFrame) -> str:
    """Return column names and dtypes only — no actual data values sent to LLM."""
    lines: list[str] = [f"Shape: {df.shape[0]:,} rows × {df.shape[1]} columns", "Columns:"]
    for col in df.columns:
        lines.append(f"  {col}: {df[col].dtype}")
    return "\n".join(lines)


# ── Main pipeline ────────────────────────────────────────────────────────────────

async def run_pipeline(websocket, df: pd.DataFrame, question: str) -> None:
    """
    Four-phase pipeline:
      1. Understanding agent (claude-haiku-4-5) — parse question, identify approach.
      2. Code gen agent    (claude-opus-4-6)    — generate Python (only schema sent).
      3. Executor                               — run code locally, capture figures.
      4. Insights agent   (claude-haiku-4-5)   — explain what the result shows.
    """
    client = anthropic.AsyncAnthropic()
    schema = get_df_schema(df)

    async def send(payload: dict) -> None:
        await websocket.send_json(payload)

    try:
        # ── Phase 1: Understanding ──────────────────────────────────────────────
        await send({"type": "phase", "phase": "understanding", "status": "start",
                    "label": "Understanding your question…"})

        understanding_prompt = (
            f"Dataset schema:\n{schema}\n\n"
            f"User question: {question}"
        )

        full_understanding = ""
        async with client.messages.stream(
            model="claude-haiku-4-5-20251001",
            max_tokens=512,
            system=_UNDERSTANDING_SYSTEM,
            messages=[{"role": "user", "content": understanding_prompt}],
        ) as stream:
            async for event in stream:
                if (
                    event.type == "content_block_delta"
                    and hasattr(event.delta, "text")
                ):
                    chunk = event.delta.text
                    full_understanding += chunk
                    await send({"type": "understanding_delta", "content": chunk})

        await send({"type": "phase", "phase": "understanding",
                    "status": "done", "text": full_understanding})

        # ── Phase 2: Code generation (streaming) ───────────────────────────────
        await send({"type": "phase", "phase": "coding", "status": "start",
                    "label": "Writing Python code…"})

        code_prompt = (
            f"Dataset schema:\n{schema}\n\n"
            f"Analysis plan:\n{full_understanding}\n\n"
            f"User request: {question}\n\n"
            "Generate the Python code now."
        )

        full_code = ""
        async with client.messages.stream(
            model="claude-opus-4-6",
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=_CODE_SYSTEM,
            messages=[{"role": "user", "content": code_prompt}],
        ) as stream:
            async for event in stream:
                if (
                    event.type == "content_block_delta"
                    and hasattr(event.delta, "text")
                ):
                    chunk = event.delta.text
                    full_code += chunk
                    await send({"type": "code_delta", "content": chunk})

        await send({"type": "phase", "phase": "coding",
                    "status": "done", "code": full_code})

        # ── Phase 3: Local execution ───────────────────────────────────────────
        await send({"type": "phase", "phase": "executing", "status": "start",
                    "label": "Executing code locally…"})

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, execute_code, full_code, df)

        await send({"type": "result", **result})
        await send({"type": "phase", "phase": "executing", "status": "done"})

        # ── Phase 4: Insights ──────────────────────────────────────────────────
        await send({"type": "phase", "phase": "insights", "status": "start",
                    "label": "Generating insights…"})

        if result.get("error"):
            # Error path: ask haiku how to fix / rephrase
            insights_system = _GUIDANCE_SYSTEM
            insights_user = (
                f"User asked: {question}\n\n"
                f"Generated code:\n{full_code}\n\n"
                f"Error: {result['error']}\n"
                f"Traceback: {result.get('traceback', '')}"
            )
        else:
            # Success path: explain what the result shows
            insights_system = _INSIGHTS_SYSTEM
            result_summary = []
            if result.get("text"):
                result_summary.append(f"Text output:\n{result['text'][:500]}")
            if result.get("figures"):
                result_summary.append(f"{len(result['figures'])} chart(s) generated.")
            if result.get("html_tables"):
                result_summary.append("A data table was produced.")
            insights_user = (
                f"User asked: {question}\n\n"
                f"Result:\n" + ("\n".join(result_summary) if result_summary else "Code ran successfully.")
            )

        full_insight = ""
        async with client.messages.stream(
            model="claude-haiku-4-5-20251001",
            max_tokens=256,
            system=insights_system,
            messages=[{"role": "user", "content": insights_user}],
        ) as stream:
            async for event in stream:
                if (
                    event.type == "content_block_delta"
                    and hasattr(event.delta, "text")
                ):
                    chunk = event.delta.text
                    full_insight += chunk
                    await send({"type": "insight_delta", "content": chunk})

        await send({"type": "phase", "phase": "insights", "status": "done"})
        await send({"type": "done"})

    except Exception as exc:
        await send({
            "type": "error",
            "message": str(exc),
            "traceback": traceback.format_exc(),
        })
