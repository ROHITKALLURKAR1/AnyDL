# AnyDL

AnyDL is a local web application for analyzing and downloading media from URLs supported by [yt-dlp](https://github.com/yt-dlp/yt-dlp). It has a React interface and a FastAPI backend. yt-dlp handles media extraction and downloads; FFmpeg is used for merging and converting media. Download history is stored locally in SQLite.

## Features

- Inspect media details and available formats before downloading.
- Download video in the best available quality or choose an available video format.
- Extract audio as M4A, MP3, Opus, WAV, or FLAC.
- Configure subtitles, thumbnails, metadata, and chapters where the source supports them.
- Track download progress and view or remove items from download history.
- Switch between light, dark, and system appearance.

Available sources and options depend on yt-dlp, the media source, and its access requirements. Private, restricted, or otherwise unavailable media may not be downloadable.

## Requirements

- Python 3.11 or newer
- Node.js 20 or newer (includes npm)
- FFmpeg, with both `ffmpeg` and `ffprobe` available on `PATH`

## Run locally on Windows

For a one-click setup and launch, double-click `start-anydl.bat`. It checks for Python, Node.js, and FFmpeg, installs/checks the app dependencies, starts both servers, and opens the app in your browser. Keep the two server windows open while using AnyDL.

To run the steps manually, open a terminal in the project folder and create the Python environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
```

If PowerShell prevents environment activation, either allow local scripts for your user or run the environment's Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Start the backend in this terminal:

```powershell
python app.py
```

In a second terminal, install and start the frontend:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open [http://localhost:5173](http://localhost:5173). Keep both terminals running while using AnyDL. The backend listens on `http://127.0.0.1:8000`.

## Use AnyDL

1. Paste a media URL in the **Media URL** field and select **Analyze**.
2. After analysis, choose video or audio. For video, select a listed quality or **Best available**, then choose the container. For audio, choose an output format.
3. Optionally adjust subtitle, thumbnail, metadata, or chapter settings under **Advanced options**.
4. Select **Download** and monitor its progress in the download queue.
5. Open **History** to review previous jobs or remove a history entry. Removing a history entry does not delete the downloaded media file.

Downloads are saved in the project’s `downloads` directory by default. Temporary media files are stored in `temp`.

## Development

Run the backend with auto-reload:

```powershell
python -m uvicorn backend.app.main:app --reload --port 8000
```

Run the frontend development server from the `frontend` directory:

```powershell
npm install
npm run dev
```

Build the frontend for production:

```powershell
npm run build
```

FastAPI's interactive API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) while the backend is running.

## Configuration and local data

The backend supports these optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANYDL_DOWNLOAD_DIR` | `downloads` in the project folder | Completed download location |
| `ANYDL_TEMP_DIR` | `temp` in the project folder | Temporary media location |
| `ANYDL_DB_PATH` | `anydl.sqlite3` in the project folder | SQLite download-history database |

Set a variable before starting the backend. For example, in PowerShell:

```powershell
$env:ANYDL_DOWNLOAD_DIR = "D:\Media\AnyDL"
python app.py
```

## API endpoints

- `POST /api/analyze` — inspect a media URL.
- `POST /api/download` — queue a download.
- `GET /api/download/{job_id}` — get a download's status.
- `GET /api/downloads` — list download history.
- `DELETE /api/downloads/{job_id}` — remove an item from history.
- `GET /api/system/status` — check yt-dlp and FFmpeg status.
- `WS /ws` — receive live download progress updates.

## Responsible use

Only download media when you have the right to do so and comply with the source platform's terms and applicable laws. AnyDL does not bypass access controls or provide access to private media.
