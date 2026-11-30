import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Set

from fastapi import WebSocket

from .db import db
from .services.ytdlp_service import YtdlpService, MediaError


class ConnectionManager:
    def __init__(self):
        self.connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        self.connections.discard(websocket)

    async def broadcast(self, payload: dict):
        stale = []
        for websocket in list(self.connections):
            try:
                await websocket.send_json(payload)
            except Exception:
                stale.append(websocket)
        for websocket in stale:
            self.disconnect(websocket)


connections = ConnectionManager()
jobs: Dict[str, dict] = {}


def create_job(request: dict) -> str:
    job_id = uuid.uuid4().hex
    jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "percentage": 0,
        "downloaded_bytes": 0,
        "total_bytes": None,
        "speed": None,
        "eta": None,
        "title": "Preparing download",
        "request": request,
    }
    with db() as connection:
        connection.execute(
            "INSERT INTO downloads (id,url,title,status,media_type,quality,container) VALUES (?,?,?,?,?,?,?)",
            (job_id, request["url"], "Preparing download", "queued", request["media_type"],
             request.get("quality"), request.get("container")),
        )
    return job_id


def update_job(job_id: str, **changes):
    jobs[job_id].update(changes)
    with db() as connection:
        status = changes.get("status")
        if status:
            connection.execute("UPDATE downloads SET status=? WHERE id=?", (status, job_id))
        if "title" in changes:
            connection.execute("UPDATE downloads SET title=? WHERE id=?", (changes["title"], job_id))
        if "error" in changes:
            connection.execute("UPDATE downloads SET error=? WHERE id=?", (changes["error"], job_id))
        if "file_path" in changes:
            connection.execute(
                "UPDATE downloads SET file_path=?, size_bytes=?, completed_at=CURRENT_TIMESTAMP WHERE id=?",
                (changes["file_path"], changes.get("size_bytes"), job_id),
            )


async def run_job(job_id: str):
    request = jobs[job_id]["request"]
    service = YtdlpService()

    def progress_hook(event):
        status = event.get("status")
        payload = {"job_id": job_id}
        if status == "downloading":
            payload.update({
                "status": "downloading",
                "percentage": event.get("_percent_str", "").replace("%", "").strip(),
                "downloaded_bytes": event.get("downloaded_bytes", 0),
                "total_bytes": event.get("total_bytes") or event.get("total_bytes_estimate"),
                "speed": event.get("speed"),
                "eta": event.get("eta"),
            })
            try:
                payload["percentage"] = float(payload["percentage"]) if payload["percentage"] else 0
            except ValueError:
                payload["percentage"] = 0
        elif status == "finished":
            payload.update({"status": "processing", "percentage": 100})
        asyncio.run_coroutine_threadsafe(connections.broadcast(payload), loop)
        update_job(job_id, **{key: value for key, value in payload.items() if key != "job_id"})

    loop = asyncio.get_running_loop()
    update_job(job_id, status="analyzing")
    asyncio.run_coroutine_threadsafe(connections.broadcast({"job_id": job_id, "status": "analyzing"}), loop)

    try:
        result = await asyncio.to_thread(
            service.download,
            request["url"],
            "%(title)s [%(id)s].%(ext)s",
            request["media_type"],
            request.get("format_id"),
            request.get("container"),
            request.get("audio_format"),
            request.get("quality"),
            progress_hook,
            request.get("subtitle_languages", []),
            request.get("embed_subtitles", False),
            request.get("embed_thumbnail", True),
            request.get("write_metadata", True),
            request.get("embed_chapters", False),
        )
        file_path = result["file_path"]
        size = Path(file_path).stat().st_size if file_path and Path(file_path).exists() else None
        update_job(job_id, status="completed", title=result["title"], file_path=file_path, size_bytes=size)
        await connections.broadcast({
            "job_id": job_id,
            "status": "completed",
            "percentage": 100,
            "title": result["title"],
            "file_path": file_path,
            "total_bytes": size,
        })
    except MediaError as error:
        update_job(job_id, status="failed", error=str(error))
        await connections.broadcast({"job_id": job_id, "status": "failed", "error": str(error)})
    except Exception as error:
        update_job(job_id, status="failed", error="An unexpected download error occurred.")
        await connections.broadcast({
            "job_id": job_id,
            "status": "failed",
            "error": "An unexpected download error occurred.",
            "technical_details": str(error),
        })
