import asyncio
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

import yt_dlp
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .captcha import issue_session_grant, require_session_grant, verify_turnstile
from .config import (
    CORS_ORIGINS,
    FRONTEND_DIST_DIR,
    TURNSTILE_SECRET_KEY,
    TURNSTILE_SITE_KEY,
    TURNSTILE_TEST_MODE,
)
from .db import init_db, db
from .jobs import (
    cleanup_expired_files,
    cleanup_job_files,
    consume_download_ticket,
    cancel_events,
    create_job,
    download_tickets,
    jobs,
    job_tasks,
    issue_download_ticket,
    owns_job,
    run_job,
)
from .models import AnalyzeRequest, DownloadRequest, TurnstileVerifyRequest
from .services.ffmpeg_service import FfmpegService
from .services.ytdlp_service import YtdlpService, MediaError

logger = logging.getLogger("anydl")
_rate_buckets: dict[str, tuple[float, int]] = {}
_rate_lock = asyncio.Lock()


async def cleanup_worker():
    while True:
        await asyncio.sleep(300)
        try:
            cleanup_expired_files()
            now = time.time()
            for ticket, (_, _, expires_at) in list(download_tickets.items()):
                if expires_at <= now:
                    download_tickets.pop(ticket, None)
        except OSError:
            logger.exception("Temporary download cleanup failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    with db() as connection:
        connection.execute(
            """UPDATE downloads SET status='failed',
               error='The server restarted before this download finished.'
               WHERE status IN ('queued','analyzing','downloading','processing')"""
        )
    cleanup_expired_files()
    cleanup_task = asyncio.create_task(cleanup_worker())
    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="AnyDL", version="1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_safety_headers(request: Request, call_next):
    async with _rate_lock:
        now = time.monotonic()
        key = request.client.host if request.client else "unknown"
        start, count = _rate_buckets.get(key, (now, 0))
        if now - start >= 60:
            start, count = now, 0
        if count >= 120:
            return JSONResponse(status_code=429, content={"detail": "Too many requests. Try again shortly."})
        _rate_buckets[key] = (start, count + 1)
        if len(_rate_buckets) > 10000:
            _rate_buckets.clear()
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    return response


init_db()


def public_job(job: dict) -> dict:
    result = {
        key: job[key]
        for key in (
            "job_id", "status", "percentage", "downloaded_bytes", "total_bytes",
            "speed", "eta", "title", "error", "created_at", "cancel_requested",
        )
        if key in job
    }
    file_path = job.get("file_path")
    result["file_available"] = bool(file_path and Path(file_path).is_file())
    return result


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/captcha/config")
def captcha_config():
    configured = bool(TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY)
    return {
        "configured": configured,
        "site_key": TURNSTILE_SITE_KEY if configured else None,
        "test_mode": TURNSTILE_TEST_MODE,
    }


@app.post("/api/captcha/verify")
async def captcha_verify(request: Request, body: TurnstileVerifyRequest):
    if not TURNSTILE_SITE_KEY or not TURNSTILE_SECRET_KEY:
        raise HTTPException(status_code=503, detail="CAPTCHA is not configured.")
    await asyncio.to_thread(
        verify_turnstile,
        body.token,
        request.headers.get("origin"),
    )
    return {"session_token": issue_session_grant(body.client_id)}


@app.get("/api/system/status")
def system_status():
    ffmpeg = FfmpegService().detect()
    return {
        "ffmpeg": ffmpeg,
        "ytdlp": {"installed": True, "version": yt_dlp.version.__version__},
    }


@app.post("/api/analyze")
def analyze(request: AnalyzeRequest, _: str = Depends(require_session_grant)):
    try:
        return YtdlpService().extract(request.url)
    except MediaError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/download")
async def download(request: DownloadRequest, owner_id: str = Depends(require_session_grant)):
    try:
        YtdlpService().validate_url(request.url)
    except MediaError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    job_id = create_job(request.model_dump(), owner_id)
    task = asyncio.create_task(run_job(job_id))
    job_tasks[job_id] = task
    task.add_done_callback(lambda _: job_tasks.pop(job_id, None))
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/download/file")
def stream_download(ticket: str):
    job = consume_download_ticket(ticket)
    file_path = Path(job["file_path"])
    if not file_path.is_file():
        raise HTTPException(status_code=410, detail="The temporary download is no longer available.")

    def file_chunks():
        delivered = False
        try:
            with file_path.open("rb") as media_file:
                while True:
                    chunk = media_file.read(64 * 1024)
                    if not chunk:
                        delivered = True
                        break
                    yield chunk
        finally:
            if delivered:
                cleanup_job_files(job["job_id"])

    safe_filename = file_path.name.replace('"', "_").replace("\r", "_").replace("\n", "_")
    return StreamingResponse(
        file_chunks(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe_filename)}"},
    )


@app.get("/api/download/{job_id}")
def get_job(job_id: str, owner_id: str = Depends(require_session_grant)):
    job = jobs.get(job_id)
    if not job:
        with db() as connection:
            row = connection.execute(
                "SELECT * FROM downloads WHERE id=? AND owner_id=?", (job_id, owner_id)
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Download not found.")
        return {
            "job_id": row["id"], "status": row["status"], "title": row["title"],
            "error": row["error"], "total_bytes": row["size_bytes"],
            "created_at": row["created_at"], "file_available": False,
        }
    if not owns_job(job, owner_id):
        raise HTTPException(status_code=404, detail="Download not found.")
    return public_job(job)


@app.get("/api/downloads")
def downloads(limit: int = 100, owner_id: str = Depends(require_session_grant)):
    with db() as connection:
        rows = connection.execute(
            """SELECT id,title,status,media_type,quality,container,size_bytes,error,created_at,completed_at
               FROM downloads WHERE owner_id=? ORDER BY created_at DESC LIMIT ?""",
            (owner_id, max(1, min(limit, 100))),
        ).fetchall()
    history = []
    for row in rows:
        item = dict(row)
        job = jobs.get(item["id"])
        item["file_available"] = bool(
            job
            and owns_job(job, owner_id)
            and job.get("file_path")
            and Path(job["file_path"]).is_file()
        )
        history.append(item)
    return history


@app.delete("/api/downloads/{job_id}")
def delete_download(job_id: str, owner_id: str = Depends(require_session_grant)):
    job = jobs.get(job_id)
    if job and owns_job(job, owner_id) and job["status"] in {
        "queued", "analyzing", "downloading", "processing"
    }:
        raise HTTPException(status_code=409, detail="Cancel the active download before removing it.")
    with db() as connection:
        cursor = connection.execute(
            "DELETE FROM downloads WHERE id=? AND owner_id=?", (job_id, owner_id)
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Download not found.")
    if job and owns_job(job, owner_id):
        cleanup_job_files(job_id)
        jobs.pop(job_id, None)
    return {"ok": True}


@app.delete("/api/downloads")
def clear_downloads(owner_id: str = Depends(require_session_grant)):
    with db() as connection:
        active = connection.execute(
            """SELECT id FROM downloads WHERE owner_id=?
               AND status IN ('queued','analyzing','downloading','processing') LIMIT 1""",
            (owner_id,),
        ).fetchone()
        if active:
            raise HTTPException(status_code=409, detail="Cancel active downloads before clearing history.")
        connection.execute("DELETE FROM downloads WHERE owner_id=?", (owner_id,))
    for job_id, job in list(jobs.items()):
        if owns_job(job, owner_id):
            cleanup_job_files(job_id)
            jobs.pop(job_id, None)
            cancel_events.pop(job_id, None)
            download_tickets_copy = [
                ticket for ticket, record in download_tickets.items() if record[0] == job_id
            ]
            for ticket in download_tickets_copy:
                download_tickets.pop(ticket, None)
    return {"ok": True}


@app.post("/api/download/{job_id}/cancel")
def cancel_download(job_id: str, owner_id: str = Depends(require_session_grant)):
    job = jobs.get(job_id)
    if not job or not owns_job(job, owner_id):
        raise HTTPException(status_code=404, detail="Download not found.")
    if job["status"] in {"completed", "failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="This download is no longer active.")
    job["cancel_requested"] = True
    cancel_event = cancel_events.get(job_id)
    if not cancel_event:
        raise HTTPException(status_code=503, detail="This download cannot be cancelled right now.")
    cancel_event.set()
    return {"job_id": job_id, "status": "cancelling"}


@app.post("/api/download/{job_id}/ticket")
def create_download_ticket(job_id: str, owner_id: str = Depends(require_session_grant)):
    job = jobs.get(job_id)
    if not job or not owns_job(job, owner_id):
        raise HTTPException(status_code=404, detail="Download not found.")
    if job["status"] != "completed" or not job.get("file_path"):
        raise HTTPException(status_code=409, detail="The download is not ready.")
    if not Path(job["file_path"]).is_file():
        raise HTTPException(status_code=410, detail="The temporary download is no longer available.")
    return {"ticket": issue_download_ticket(job_id, owner_id)}


if FRONTEND_DIST_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST_DIR, html=True), name="frontend")
