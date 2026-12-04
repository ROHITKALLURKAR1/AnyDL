from pathlib import Path
import os
from urllib.parse import urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

TEMP_DIR = Path(os.getenv("ANYDL_TEMP_DIR", BASE_DIR / "temp"))
DB_PATH = Path(os.getenv("ANYDL_DB_PATH", BASE_DIR / "anydl.sqlite3"))
FRONTEND_DIST_DIR = Path(os.getenv("ANYDL_FRONTEND_DIST_DIR", BASE_DIR / "frontend" / "dist"))
TURNSTILE_SITE_KEY = os.getenv("ANYDL_TURNSTILE_SITE_KEY", "").strip()
TURNSTILE_SECRET_KEY = os.getenv("ANYDL_TURNSTILE_SECRET_KEY", "").strip()
TURNSTILE_TEST_MODE = os.getenv("ANYDL_TURNSTILE_TEST_MODE", "").strip().lower() in {
    "1", "true", "yes",
}
CORS_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "ANYDL_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
ALLOWED_HOSTNAMES = {
    parsed.hostname
    for parsed in (urlparse(origin) for origin in CORS_ORIGINS)
    if parsed.hostname
}
MAX_CONCURRENT_DOWNLOADS = max(1, int(os.getenv("ANYDL_MAX_CONCURRENT_DOWNLOADS", "2")))
MAX_DOWNLOAD_BYTES = max(1, int(os.getenv("ANYDL_MAX_DOWNLOAD_BYTES", str(2 * 1024**3))))
DOWNLOAD_TIMEOUT_SECONDS = max(60, int(os.getenv("ANYDL_DOWNLOAD_TIMEOUT_SECONDS", "1800")))
TEMP_FILE_TTL_SECONDS = max(600, int(os.getenv("ANYDL_TEMP_FILE_TTL_SECONDS", "7200")))

TEMP_DIR.mkdir(parents=True, exist_ok=True)

