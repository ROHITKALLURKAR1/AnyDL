from pathlib import Path
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

DOWNLOAD_DIR = Path(os.getenv("ANYDL_DOWNLOAD_DIR", BASE_DIR / "downloads"))
TEMP_DIR = Path(os.getenv("ANYDL_TEMP_DIR", BASE_DIR / "temp"))
DB_PATH = Path(os.getenv("ANYDL_DB_PATH", BASE_DIR / "anydl.sqlite3"))
TURNSTILE_SITE_KEY = os.getenv("ANYDL_TURNSTILE_SITE_KEY", "").strip()
TURNSTILE_SECRET_KEY = os.getenv("ANYDL_TURNSTILE_SECRET_KEY", "").strip()

for directory in (DOWNLOAD_DIR, TEMP_DIR):
    directory.mkdir(parents=True, exist_ok=True)

