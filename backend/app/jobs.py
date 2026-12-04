import asyncio
import hmac
import logging
import secrets
import shutil
import threading
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from fastapi import HTTPException

from .config import MAX_CONCURRENT_DOWNLOADS, TEMP_DIR, TEMP_FILE_TTL_SECONDS
from .db import db
from .services.ytdlp_service import YtdlpService, MediaError

logger = logging.getLogger("anydl.jobs")

jobs: Dict[str, dict] = {}
job_tasks: Dict[str, asyncio.Task] = {}
cancel_events: Dict[str, threading.Event] = {}
download_slots = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)
download_tickets: Dict[str, tuple[str, str, float]] = {}


def create_job(request: dict, owner_id: str) -> str:
    active_count = sum(
        job["status"] in {"queued", "analyzing", "downloading", "processing"}
        for job in jobs.values()
    )
    if active_count >= MAX_CONCURRENT_DOWNLOADS:
        raise HTTPException(status_code=429, detail="The server is busy. Try again shortly.")
    job_id = uuid.uuid4().hex
    work_dir = Path(tempfile.mkdtemp(prefix=f"{job_id}-", dir=TEMP_DIR))
    jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "percentage": 0,
        "downloaded_bytes": 0,
        "total_bytes": None,
        "speed": None,
        "eta": None,
        "title": "Preparing download",
        "owner_id": owner_id,
        "request": request,
        "work_dir": str(work_dir),
        "file_path": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    cancel_events[job_id] = threading.Event()
    try:
        with db() as connection:
            connection.execute(
                "INSERT INTO downloads (id,title,status,media_type,quality,container,owner_id) VALUES (?,?,?,?,?,?,?)",
                (job_id, "Preparing download", "queued", request["media_type"],
                 request.get("quality"), request.get("container"), owner_id),
            )
    except Exception:
        remove_work_dir(work_dir)
        jobs.pop(job_id, None)
        cancel_events.pop(job_id, None)
        raise
    return job_id


def remove_work_dir(path: Path) -> bool:
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        return True
    except OSError as error:
        logger.warning("Temporary job cleanup failed (%s)", type(error).__name__)
        return False
    return True


def owns_job(job: dict, owner_id: str) -> bool:
    return hmac.compare_digest(str(job.get("owner_id", "")), owner_id)


def update_job(job_id: str, **changes):
    if job_id in jobs:
        jobs[job_id].update(changes)
    with db() as connection:
        status = changes.get("status")
        if status:
            connection.execute("UPDATE downloads SET status=? WHERE id=?", (status, job_id))
        if "title" in changes:
            connection.execute("UPDATE downloads SET title=? WHERE id=?", (changes["title"], job_id))
        if "error" in changes:
            connection.execute("UPDATE downloads SET error=? WHERE id=?", (changes["error"], job_id))
        if "size_bytes" in changes:
            connection.execute(
                "UPDATE downloads SET size_bytes=?, completed_at=CURRENT_TIMESTAMP WHERE id=?",
                (changes["size_bytes"], job_id),
            )


async def run_job(job_id: str):
    request = jobs[job_id]["request"]
    service = YtdlpService()
    work_dir = Path(jobs[job_id]["work_dir"])
    cancel_event = cancel_events[job_id]
    if cancel_event.is_set():
        update_job(job_id, status="cancelled", error=None)
        remove_work_dir(work_dir)
        return

    def progress_hook(event):
        if cancel_event.is_set():
            raise MediaError("Download cancelled.")
        status = event.get("status")
        if status == "downloading":
            changes = {
                "status": "downloading",
                "percentage": event.get("_percent_str", "").replace("%", "").strip(),
                "downloaded_bytes": event.get("downloaded_bytes", 0),
                "total_bytes": event.get("total_bytes") or event.get("total_bytes_estimate"),
                "speed": event.get("speed"),
                "eta": event.get("eta"),
            }
            try:
                changes["percentage"] = float(changes["percentage"]) if changes["percentage"] else 0
            except ValueError:
                changes["percentage"] = 0
        elif status == "finished":
            changes = {"status": "processing", "percentage": 100}
        else:
            return
        update_job(job_id, **changes)

    update_job(job_id, status="analyzing")

    try:
        async with download_slots:
            result = await asyncio.to_thread(
                service.download,
                request["url"],
                request["media_type"],
                request.get("format_id"),
                request.get("container"),
                request.get("audio_format"),
                request.get("quality"),
                progress_hook,
                work_dir,
                request.get("subtitle_languages", []),
                request.get("embed_subtitles", False),
                request.get("embed_thumbnail", True),
                request.get("write_metadata", True),
                request.get("embed_chapters", False),
            )
        if cancel_event.is_set():
            raise MediaError("Download cancelled.")
        file_path = result["file_path"]
        size = Path(file_path).stat().st_size if file_path and Path(file_path).exists() else None
        update_job(job_id, status="completed", title=result["title"], file_path=file_path,
                   size_bytes=size, total_bytes=size, percentage=100)
    except MediaError as error:
        if cancel_event.is_set():
            update_job(job_id, status="cancelled", error=None)
            remove_work_dir(work_dir)
        else:
            update_job(job_id, status="failed", error=str(error))
            remove_work_dir(work_dir)
    except Exception as error:
        logger.error("Download job failed (%s)", type(error).__name__)
        update_job(job_id, status="failed", error="An unexpected download error occurred.")
        remove_work_dir(work_dir)


def issue_download_ticket(job_id: str, owner_id: str) -> str:
    ticket = secrets.token_urlsafe(32)
    download_tickets[ticket] = (job_id, owner_id, datetime.now(timezone.utc).timestamp() + 300)
    return ticket


def consume_download_ticket(ticket: str) -> dict:
    record = download_tickets.pop(ticket, None)
    if not record or record[2] <= datetime.now(timezone.utc).timestamp():
        raise HTTPException(status_code=404, detail="Download link is invalid or expired.")
    job = jobs.get(record[0])
    if not job or not owns_job(job, record[1]) or not job.get("file_path"):
        raise HTTPException(status_code=404, detail="Download is no longer available.")
    return job


def cleanup_job_files(job_id: str):
    job = jobs.get(job_id)
    if job and job.get("work_dir"):
        if remove_work_dir(Path(job["work_dir"])):
            job["file_path"] = None


def cleanup_expired_files():
    now = datetime.now(timezone.utc).timestamp()
    active_dirs = {
        str(Path(job["work_dir"]).resolve())
        for job in jobs.values()
        if job.get("status") in {"queued", "analyzing", "downloading", "processing"}
    }
    for path in TEMP_DIR.iterdir():
        try:
            if str(path.resolve()) not in active_dirs:
                if now - path.stat().st_mtime > TEMP_FILE_TTL_SECONDS:
                    if path.is_dir():
                        shutil.rmtree(path)
                    elif path.is_file():
                        path.unlink()
                    for job in jobs.values():
                        if job.get("work_dir") == str(path):
                            job["file_path"] = None
        except FileNotFoundError:
            continue
