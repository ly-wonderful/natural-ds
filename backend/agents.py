"""
Multi-agent pipeline that processes natural language data analysis requests.

Agent 1 — Understanding  (claude-haiku-4-5):  fast, parses the question
Agent 2 — Code Gen       (claude-opus-4-6):   streaming, with adaptive thinking
Agent 3 — Explanation    (claude-haiku-4-5):  fast, summarises the result
"""

import asyncio
import traceback

import anthropic
import pandas as pd

from executor import execute_code

# ── System prompts ─────────────────────────────────────────────────────────────

_UNDERSTANDING_SYSTEM = """You are a data analysis assistant.
Given a dataset description and the user's question, respond with a clear,
concise analysis plan (2-3 sentences). Identify: which columns to use,
what computation or chart type is needed, and any filtering/grouping required."""

_CODE_SYSTEM = """You are an expert Python data scientist.
Generate clean, executable Python code that fulfils the task.

STRICT RULES — follow exactly:
- `df` is already loaded — never read from files.
- Available: `pd` (pandas), `np` (numpy), `plt` (matplotlib.pyplot), `sns` (seaborn).
- For every chart: create it, then call plt.show() so it is captured.
- For tabular / numeric results: use print().
- If you compute a result DataFrame, assign it to a variable named `result`.
- Output ONLY raw Python code. No markdown fences, no backticks, no prose.
- Add short inline comments explaining each step."""

_EXPLANATION_SYSTEM = """You are a concise data analyst.
In 1-3 sentences explain what the result shows. Highlight the most interesting finding."""


# ── Helper ─────────────────────────────────────────────────────────────────────

def get_df_info(df: pd.DataFrame) -> str:
    """Return a compact textual summary of the dataframe for the prompt."""
    lines: list[str] = []
    lines.append(f"Shape: {df.shape[0]:,} rows × {df.shape[1]} columns")
    lines.append(f"Columns: {', '.join(df.columns.tolist())}")

    # dtype buckets
    for dtype_str, cols in {
        str(dt): df.select_dtypes(include=[dt]).columns.tolist()
        for dt in df.dtypes.unique()
    }.items():
        lines.append(f"  [{dtype_str}] {', '.join(cols)}")

    # Sample values
    lines.append("Sample values (first 3 rows):")
    for col in df.columns[:12]:
        samples = df[col].dropna().head(3).tolist()
        lines.append(f"  {col}: {samples}")

    # Numeric ranges
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    if numeric_cols:
        lines.append("Numeric ranges:")
        for col in numeric_cols[:6]:
            lines.append(
                f"  {col}: min={df[col].min():.2f}, max={df[col].max():.2f}, "
                f"mean={df[col].mean():.2f}, nulls={df[col].isnull().sum()}"
            )

    return "\n".join(lines)


# ── Main pipeline ───────────────────────────────────────────────────────────────

async def run_pipeline(websocket, df: pd.DataFrame, question: str) -> None:
    """Orchestrate the four-phase analysis pipeline, streaming updates via ws."""
    client = anthropic.AsyncAnthropic()
    df_info = get_df_info(df)

    async def send(payload: dict) -> None:
        await websocket.send_json(payload)

    try:
        # ── Phase 1: Understanding ──────────────────────────────────────────────
        await send({"type": "phase", "phase": "understanding", "status": "start",
                    "label": "Understanding your question…"})

        understanding_resp = await client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=512,
            system=_UNDERSTANDING_SYSTEM,
            messages=[{
                "role": "user",
                "content": f"Dataset:\n{df_info}\n\nUser question: {question}",
            }],
        )
        understanding = understanding_resp.content[0].text

        await send({"type": "phase", "phase": "understanding",
                    "status": "done", "content": understanding})

        # ── Phase 2: Code generation (streaming) ───────────────────────────────
        await send({"type": "phase", "phase": "coding", "status": "start",
                    "label": "Writing Python code…"})

        code_prompt = (
            f"Dataset info:\n{df_info}\n\n"
            f"Analysis plan:\n{understanding}\n\n"
            f"Original request: {question}\n\n"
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
                # Only forward actual text deltas (skip thinking blocks)
                if (
                    event.type == "content_block_delta"
                    and hasattr(event.delta, "text")
                ):
                    chunk = event.delta.text
                    full_code += chunk
                    await send({"type": "code_delta", "content": chunk})

        await send({"type": "phase", "phase": "coding",
                    "status": "done", "code": full_code})

        # ── Phase 3: Execution ─────────────────────────────────────────────────
        await send({"type": "phase", "phase": "executing", "status": "start",
                    "label": "Executing code…"})

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, execute_code, full_code, df)

        await send({"type": "result", **result})
        await send({"type": "phase", "phase": "executing", "status": "done"})

        # ── Phase 4: Explanation ───────────────────────────────────────────────
        if not result.get("error"):
            await send({"type": "phase", "phase": "explaining", "status": "start",
                        "label": "Generating insights…"})

            result_summary = (
                f"Figures produced: {len(result.get('figures', []))}\n"
                f"Text output: {result.get('text', '')[:600]}\n"
                f"Tables: {len(result.get('html_tables', []))}"
            )
            explanation_resp = await client.messages.create(
                model="claude-haiku-4-5",
                max_tokens=256,
                system=_EXPLANATION_SYSTEM,
                messages=[{
                    "role": "user",
                    "content": (
                        f"User asked: {question}\n\n"
                        f"Code used:\n{full_code}\n\n"
                        f"Result summary:\n{result_summary}"
                    ),
                }],
            )
            explanation = explanation_resp.content[0].text

            await send({"type": "phase", "phase": "explaining",
                        "status": "done", "content": explanation})

        await send({"type": "done"})

    except Exception as exc:
        await send({
            "type": "error",
            "message": str(exc),
            "traceback": traceback.format_exc(),
        })
