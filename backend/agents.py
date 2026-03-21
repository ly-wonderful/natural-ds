"""
Single-agent pipeline: user prompt → Python code → local execution → output.

Data never leaves the machine. Only the dataset schema (column names + dtypes)
is sent to the LLM so it can write valid pandas code.
"""

import asyncio
import traceback

import anthropic
import pandas as pd

from executor import KernelSession

# ── System prompt ───────────────────────────────────────────────────────────────

_GUIDANCE_SYSTEM = """You are a helpful data analysis assistant.
The Python code generated to answer the user's question failed with an error.
Explain in 2-3 plain-English sentences:
1. What went wrong (without showing raw Python tracebacks).
2. How the user should rephrase or adjust their question to get a correct result.
Be concise and friendly."""

_CODE_SYSTEM = """You are an expert Python data scientist.
Generate clean, executable Python code that fulfils the user's request.

STRICT RULES — follow exactly:
- `df` is already loaded — never read from files.
- Available: `pd` (pandas), `np` (numpy), `plt` (matplotlib.pyplot), `sns` (seaborn).
- Variables from previous cells are already in scope — use them directly if relevant.
- For every chart: create it, then call plt.show() so it is captured.
- For tabular / numeric results: use print().
- If you compute a result DataFrame, assign it to a variable named `result`.
- Output ONLY raw Python code. No markdown fences, no backticks, no prose.
- Add short inline comments explaining each step."""


# ── Helpers ──────────────────────────────────────────────────────────────────────

def get_df_schema(df: pd.DataFrame) -> str:
    """Return column names and dtypes only — no actual data values sent to LLM."""
    lines: list[str] = [f"Shape: {df.shape[0]:,} rows × {df.shape[1]} columns", "Columns:"]
    for col in df.columns:
        lines.append(f"  {col}: {df[col].dtype}")
    return "\n".join(lines)


def get_kernel_context(kernel: KernelSession) -> str:
    """Build the full schema string, including user-defined variables from prior cells."""
    df = kernel.namespace["df"]
    schema = get_df_schema(df)

    user_vars = kernel.get_user_vars()
    if user_vars:
        var_lines = "\n".join(f"  {name}: {type_name}" for name, type_name in user_vars.items())
        schema += f"\n\nVariables already in scope from previous cells:\n{var_lines}"

    return schema


# ── Main pipeline ────────────────────────────────────────────────────────────────

async def run_pipeline(websocket, kernel: KernelSession, question: str) -> None:
    """
    Two-phase pipeline:
      1. LLM generates Python code (only schema + prior variable names sent, never row data).
      2. Code executes locally inside the persistent kernel namespace.
    """
    client = anthropic.AsyncAnthropic()
    schema = get_kernel_context(kernel)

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
        result = await loop.run_in_executor(None, kernel.execute, full_code)

        await send({"type": "result", **result})
        await send({"type": "phase", "phase": "executing", "status": "done"})

        # ── Error guidance ─────────────────────────────────────────────────
        if result.get("error"):
            guidance_resp = await client.messages.create(
                model="claude-haiku-4-5",
                max_tokens=256,
                system=_GUIDANCE_SYSTEM,
                messages=[{
                    "role": "user",
                    "content": (
                        f"User asked: {question}\n\n"
                        f"Generated code:\n{full_code}\n\n"
                        f"Error: {result['error']}\n"
                        f"Traceback: {result.get('traceback', '')}"
                    ),
                }],
            )
            await send({"type": "guidance", "content": guidance_resp.content[0].text})

        await send({"type": "done"})

    except Exception as exc:
        await send({
            "type": "error",
            "message": str(exc),
            "traceback": traceback.format_exc(),
        })
