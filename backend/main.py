"""
FastAPI server for Natural DS.

Endpoints:
  POST /upload          — upload CSV / Excel, returns file_id + schema
  WS   /ws/{file_id}   — stream analysis results for a given file
  GET  /health          — liveness probe
"""

import io
import math
import re
import uuid

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agents import run_pipeline
from executor import KernelSession

load_dotenv()

app = FastAPI(title="Natural DS", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store: one persistent kernel per uploaded file (swap for Redis in production)
_kernels: dict[str, KernelSession] = {}


def _safe(val):
    """Replace float NaN / Inf with None so the value is JSON-serialisable."""
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


_CURRENCY_RE = re.compile(r"^\s*[\-\(]?\s*\$?\s*[\d,]+\.?\d*\)?\s*$")
_DIGITS_RE = re.compile(r"[\d]+\.?\d*")


def _to_float(s: str) -> float:
    """Parse currency / numeric strings like '$1,234.56', '- $32.40', '(122.40)'."""
    s = str(s).strip()
    negative = s.startswith("-") or s.startswith("(")
    nums = _DIGITS_RE.findall(s)
    if not nums:
        return float("nan")
    try:
        # join to handle thousand-separated integers ("1,234" → ["1", "234"])
        val = float("".join(nums))
        return -val if negative else val
    except ValueError:
        return float("nan")


def _parse_df(df: pd.DataFrame) -> pd.DataFrame:
    """
    Improve dtypes after raw CSV/Excel parsing:
      - Currency/numeric strings ("$1,234.56", "- $32.40", "- 122.40") → float
      - Object columns that look like dates → datetime
      - Object columns that are purely numeric → numeric
    """
    df = df.copy()
    for col in df.columns:
        if not pd.api.types.is_string_dtype(df[col]):
            continue

        non_null = df[col].dropna()
        if non_null.empty:
            continue

        # ── Currency detection ─────────────────────────────────────────────
        if non_null.astype(str).str.match(_CURRENCY_RE).mean() > 0.8:
            df[col] = df[col].map(_to_float)
            continue

        # ── Datetime detection ─────────────────────────────────────────────
        try:
            converted = pd.to_datetime(non_null.astype(str), infer_datetime_format=True)
            if converted.notna().mean() > 0.8:
                df[col] = pd.to_datetime(df[col], infer_datetime_format=True, errors="coerce")
                continue
        except Exception:
            pass

        # ── Numeric strings ────────────────────────────────────────────────
        numeric = pd.to_numeric(df[col], errors="coerce")
        if numeric.notna().sum() / max(len(non_null), 1) > 0.8:
            df[col] = numeric

    return df


# ── Health ──────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


# ── File upload ─────────────────────────────────────────────────────────────────

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    content = await file.read()
    fname = (file.filename or "").lower()

    try:
        if fname.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content))
        elif fname.endswith((".xlsx", ".xls")):
            df = pd.read_excel(io.BytesIO(content))
        else:
            return JSONResponse(
                status_code=400,
                content={"error": "Only CSV (.csv) and Excel (.xlsx / .xls) files are supported."},
            )
        df = _parse_df(df)
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={"error": f"Could not parse file: {exc}"},
        )

    file_id = str(uuid.uuid4())
    _kernels[file_id] = KernelSession(df)

    # Build per-column metadata
    columns_info = []
    for col in df.columns:
        meta: dict = {
            "name": col,
            "dtype": str(df[col].dtype),
            "null_count": int(df[col].isnull().sum()),
            "unique_count": int(df[col].nunique()),
        }
        if pd.api.types.is_numeric_dtype(df[col]):
            non_null = df[col].dropna()
            meta["min"] = _safe(float(non_null.min())) if len(non_null) else None
            meta["max"] = _safe(float(non_null.max())) if len(non_null) else None
        else:
            meta["sample_values"] = df[col].dropna().astype(str).head(5).tolist()
        columns_info.append(meta)

    # Safe JSON preview — sanitise every cell value
    def _serialize(v):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return None
        if hasattr(v, "isoformat"):  # datetime / Timestamp
            return v.isoformat()
        return v

    preview = [
        {k: _serialize(v) for k, v in row.items()}
        for row in df.head(10).to_dict(orient="records")
    ]

    return {
        "file_id": file_id,
        "filename": file.filename,
        "rows": len(df),
        "columns_count": len(df.columns),
        "columns": columns_info,
        "preview": preview,
    }


# ── WebSocket analysis ──────────────────────────────────────────────────────────

@app.websocket("/ws/{file_id}")
async def websocket_endpoint(websocket: WebSocket, file_id: str):
    await websocket.accept()

    kernel = _kernels.get(file_id)
    if kernel is None:
        await websocket.send_json({
            "type": "error",
            "message": "File not found. Please upload a file first.",
        })
        await websocket.close()
        return

    try:
        while True:
            data = await websocket.receive_json()
            question = (data.get("question") or "").strip()
            if not question:
                await websocket.send_json({"type": "error", "message": "Empty question."})
                continue
            await run_pipeline(websocket, kernel, question)

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass


# ── Dev entrypoint ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
