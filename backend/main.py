"""
FastAPI server for Natural DS.

Endpoints:
  POST /upload          — upload CSV / Excel, returns file_id + schema
  WS   /ws/{file_id}   — stream analysis results for a given file
  GET  /health          — liveness probe
"""

import io
import uuid

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agents import run_pipeline

load_dotenv()

app = FastAPI(title="Natural DS", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store (swap for Redis/S3 in production)
_dataframes: dict[str, pd.DataFrame] = {}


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
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={"error": f"Could not parse file: {exc}"},
        )

    file_id = str(uuid.uuid4())
    _dataframes[file_id] = df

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
            meta["min"] = float(non_null.min()) if len(non_null) else None
            meta["max"] = float(non_null.max()) if len(non_null) else None
        else:
            meta["sample_values"] = df[col].dropna().astype(str).head(5).tolist()
        columns_info.append(meta)

    # Safe JSON preview (replace NaN/Inf with None)
    preview_df = df.head(10).where(pd.notnull(df.head(10)), other=None)

    return {
        "file_id": file_id,
        "filename": file.filename,
        "rows": len(df),
        "columns_count": len(df.columns),
        "columns": columns_info,
        "preview": preview_df.to_dict(orient="records"),
    }


# ── WebSocket analysis ──────────────────────────────────────────────────────────

@app.websocket("/ws/{file_id}")
async def websocket_endpoint(websocket: WebSocket, file_id: str):
    await websocket.accept()

    df = _dataframes.get(file_id)
    if df is None:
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
            await run_pipeline(websocket, df, question)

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
