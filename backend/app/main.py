import shutil
from pathlib import Path

import yt_dlp
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import DOWNLOAD_DIR
from .db import init_db, db
from .jobs import create_job, jobs, run_job, connections
from .models import AnalyzeRequest, DownloadRequest
from .services.ffmpeg_service import FfmpegService
from .services.ytdlp_service import YtdlpService, MediaError

app = FastAPI(title="AnyDL", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
init_db()


@app.get("/api/system/status")
def system_status():
    ffmpeg = FfmpegService().detect()
    return {
        "ffmpeg": ffmpeg,
        "ytdlp": {"installed": True, "version": yt_dlp.version.__version__},
        "download_directory": str(DOWNLOAD_DIR),
    }


@app.post("/api/analyze")
def analyze(request: AnalyzeRequest):
    try:
        return YtdlpService().extract(request.url)
    except MediaError as error:
        return {"error": str(error)}


@app.post("/api/download")
async def download(request: DownloadRequest):
    job_id = create_job(request.model_dump())
    import asyncio
    asyncio.create_task(run_job(job_id))
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/download/{job_id}")
def get_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        with db() as connection:
            row = connection.execute("SELECT * FROM downloads WHERE id=?", (job_id,)).fetchone()
        if not row:
            return {"error": "Download not found"}
        return dict(row)
    return {key: value for key, value in job.items() if key != "request"}


@app.get("/api/downloads")
def downloads(limit: int = 100):
    with db() as connection:
        rows = connection.execute(
            "SELECT * FROM downloads ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 500)),)
        ).fetchall()
    return [dict(row) for row in rows]


@app.delete("/api/downloads/{job_id}")
def delete_download(job_id: str):
    with db() as connection:
        connection.execute("DELETE FROM downloads WHERE id=?", (job_id,))
    jobs.pop(job_id, None)
    return {"ok": True}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await connections.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connections.disconnect(websocket)
