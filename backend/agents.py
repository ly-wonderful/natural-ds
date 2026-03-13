"""
Single-agent pipeline: user prompt → Python code → local execution → output.

Data never leaves the machine. Only the dataset schema (column names + dtypes)
is sent to the LLM so it can write valid pandas code.
"""

import asyncio
import traceback

import anthropic
import pandas as pd

from executor import execute_code

# ── System prompt ───────────────────────────────────────────────────────────────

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
    Two-phase pipeline:
      1. LLM generates Python code (only schema is sent, never row data).
      2. Code executes locally against the full DataFrame.
    """
    client = anthropic.AsyncAnthropic()
    schema = get_df_schema(df)

    async def send(payload: dict) -> None:
        await websocket.send_json(payload)

    try:
        # ── Phase 1: Code generation (streaming) ───────────────────────────────
        await send({"type": "phase", "phase": "coding", "status": "start",
                    "label": "Writing Python code…"})

        prompt = (
            f"Dataset schema:\n{schema}\n\n"
            f"User request: {question}\n\n"
            "Generate the Python code now."
        )

        full_code = ""
        async with client.messages.stream(
            model="claude-opus-4-6",
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=_CODE_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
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

        # ── Phase 2: Local execution ───────────────────────────────────────────
        await send({"type": "phase", "phase": "executing", "status": "start",
                    "label": "Executing code locally…"})

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, execute_code, full_code, df)

        await send({"type": "result", **result})
        await send({"type": "phase", "phase": "executing", "status": "done"})
        await send({"type": "done"})

    except Exception as exc:
        await send({
            "type": "error",
            "message": str(exc),
            "traceback": traceback.format_exc(),
        })
