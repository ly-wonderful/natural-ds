"""
Safe Python code executor that captures matplotlib figures, text output,
and dataframe results from dynamically generated code.
"""

import base64
import io
import traceback
from contextlib import redirect_stdout

import matplotlib
matplotlib.use("Agg")  # Non-interactive backend — must be set before pyplot import
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    import seaborn as sns
    HAS_SEABORN = True
except ImportError:
    HAS_SEABORN = False


def clean_code(code: str) -> str:
    """Strip markdown code fences that Claude sometimes adds despite instructions."""
    code = code.strip()
    if code.startswith("```"):
        lines = code.splitlines()
        # Remove opening fence (```python or ```)
        lines = lines[1:]
        # Remove closing fence
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        code = "\n".join(lines)
    return code.strip()


def execute_code(code: str, df: pd.DataFrame) -> dict:
    """
    Execute Python code with `df` in scope.

    Returns a dict with:
      - figures: list of base64-encoded PNG strings
      - text:    captured stdout
      - html_tables: list of HTML table strings (from `result` variable)
      - error:   exception message (None if success)
      - traceback: full traceback (None if success)
    """
    code = clean_code(code)
    output: dict = {
        "figures": [],
        "text": "",
        "html_tables": [],
        "error": None,
        "traceback": None,
    }

    plt.close("all")
    captured_figures: list[str] = []

    # Intercept plt.show() so figures are captured instead of displayed
    original_show = plt.show

    def _capture_show(*args, **kwargs):
        for fig_num in plt.get_fignums():
            _save_figure(plt.figure(fig_num), captured_figures)
        plt.close("all")

    plt.show = _capture_show

    # Build namespace available to the generated code
    namespace: dict = {
        "df": df.copy(),
        "pd": pd,
        "np": np,
        "plt": plt,
        "__builtins__": __builtins__,
    }
    if HAS_SEABORN:
        namespace["sns"] = sns

    stdout_capture = io.StringIO()

    try:
        with redirect_stdout(stdout_capture):
            exec(code, namespace)  # noqa: S102

        # Capture any figures that were created but not explicitly .show()-ed
        for fig_num in plt.get_fignums():
            _save_figure(plt.figure(fig_num), captured_figures)
        plt.close("all")

        output["figures"] = captured_figures
        output["text"] = stdout_capture.getvalue()

        # If the code stored a DataFrame in `result`, render it as HTML
        result_var = namespace.get("result")
        if isinstance(result_var, pd.DataFrame):
            output["html_tables"].append(
                result_var.to_html(classes="result-table", index=True, max_rows=50)
            )

    except Exception as exc:
        output["error"] = str(exc)
        output["traceback"] = traceback.format_exc()

    finally:
        plt.show = original_show
        plt.close("all")

    return output


def _save_figure(fig, destination: list[str]) -> None:
    """Render a matplotlib figure to a base64 PNG and append to destination."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", dpi=150, facecolor="white")
    buf.seek(0)
    destination.append(base64.b64encode(buf.read()).decode("utf-8"))
