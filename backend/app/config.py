from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parents[2]
DOWNLOAD_DIR = Path(os.getenv("ANYDL_DOWNLOAD_DIR", BASE_DIR / "downloads"))
TEMP_DIR = Path(os.getenv("ANYDL_TEMP_DIR", BASE_DIR / "temp"))
DB_PATH = Path(os.getenv("ANYDL_DB_PATH", BASE_DIR / "anydl.sqlite3"))

for directory in (DOWNLOAD_DIR, TEMP_DIR):
    directory.mkdir(parents=True, exist_ok=True)

