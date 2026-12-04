# AnyDL

AnyDL is a web application for analyzing supported [yt-dlp](https://github.com/yt-dlp/yt-dlp) sources and delivering selected downloads to the user's device. It has a React interface and a FastAPI backend. yt-dlp handles media extraction and temporary downloads; FFmpeg is used for merging and converting media. Download history stores metadata only in SQLite.

## Features

- Inspect media details and available formats before downloading.
- Download video in the best available quality or choose an available video format.
- Extract audio as M4A, MP3, Opus, WAV, or FLAC.
- Configure subtitles, thumbnails, metadata, and chapters where the source supports them.
- Track download progress, cancel active jobs, and view or remove private history items.
- Switch between light, dark, and system appearance.
- Stream completed files to the browser as attachments; temporary media is removed after delivery or expiration.

Available sources and options depend on yt-dlp, the media source, and its access requirements. Private, restricted, or otherwise unavailable media may not be downloadable.

## Requirements

- Python 3.11 or newer
- Node.js 20 or newer (includes npm)
- FFmpeg, with both `ffmpeg` and `ffprobe` available on `PATH`

## Run locally on Windows

For a one-click setup and launch, double-click `start-anydl.bat`. It checks for Python, Node.js, and FFmpeg, installs/checks the app dependencies, starts both servers, and opens the app in your browser. Keep the two server windows open while using AnyDL.

## Run locally on macOS

Install Python 3.11 or newer, Node.js 20 or newer, and FFmpeg (including `ffprobe`). In Terminal, go to the project folder and make the launcher executable:

```bash
chmod +x start-anydl.command
```

Then double-click `start-anydl.command` in Finder. It checks for the required tools, installs/checks the app dependencies, starts both servers, and opens the app in your browser. Keep the Terminal window open while using AnyDL; press **Control-C** there to stop the servers.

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
5. Select **Save to device** when the job completes. Open **History** to review previous jobs or remove an entry.

Files are staged in the configured temporary directory and removed after delivery or expiration; AnyDL does not keep a permanent media library.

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

Copy `.env.example` to `.env` and add a Cloudflare Turnstile widget's site key and secret key. On macOS, use `cp .env.example .env`; in PowerShell, use `Copy-Item .env.example .env`. Configure the widget for the app's hostnames. AnyDL verifies Turnstile tokens on the backend, then permits analysis, job, and history actions for that browser session. Grants expire after eight hours and are cleared when the backend restarts; users can verify again to continue accessing history associated with the same browser. Keep `.env` private; it is excluded from Git.

Create a widget in the [Cloudflare Turnstile dashboard](https://dash.cloudflare.com/?to=/:account/turnstile), then set:

```text
ANYDL_TURNSTILE_SITE_KEY=your-site-key
ANYDL_TURNSTILE_SECRET_KEY=your-secret-key
```

The backend loads these values from `.env` at startup. Restart AnyDL after changing them. Without both keys configured, the app blocks analysis and downloads and displays setup guidance. Turnstile requires an internet connection to load and verify challenges.

For local development or automated browser previews where Turnstile rejects the browser, use Cloudflare's official test sitekey and secret from its [testing guide](https://developers.cloudflare.com/turnstile/troubleshooting/testing/) and set `ANYDL_TURNSTILE_TEST_MODE=true`. In this mode the backend accepts verification only for `localhost` and `127.0.0.1`, and the frontend skips loading the challenge. Never enable test mode or use test keys in a public deployment.

The backend also supports these environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANYDL_TEMP_DIR` | `temp` in the project folder | Temporary job files; cleaned after delivery or expiration |
| `ANYDL_DB_PATH` | `anydl.sqlite3` in the project folder | SQLite download-history database |
| `ANYDL_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated exact browser origins |
| `ANYDL_MAX_CONCURRENT_DOWNLOADS` | `2` | Per-process active download limit |
| `ANYDL_MAX_DOWNLOAD_BYTES` | `2147483648` | Maximum download size in bytes |
| `ANYDL_DOWNLOAD_TIMEOUT_SECONDS` | `1800` | Maximum download duration |
| `ANYDL_TEMP_FILE_TTL_SECONDS` | `7200` | Expiration window for abandoned temporary files |

Set a variable before starting the backend. For example, in PowerShell:

```powershell
$env:ANYDL_TEMP_DIR = "D:\AnyDL\Temp"
python app.py
```

## Docker deployment

Build and run the production image:

```powershell
docker build -t anydl .
docker run --rm -p 8000:8000 `
  -e ANYDL_TURNSTILE_SITE_KEY=your-site-key `
  -e ANYDL_TURNSTILE_SECRET_KEY=your-secret-key `
  -e ANYDL_CORS_ORIGINS=https://your-app.example.com `
  -v anydl-data:/data anydl
```

The image builds the Vite frontend, installs Python dependencies and FFmpeg, and starts FastAPI with Uvicorn (one worker). `/api/health` is the container health check. Mount a persistent application volume at `/data` for SQLite; media staging uses ephemeral `/tmp/anydl` and should not be mounted persistently. On Railway, deploy from the repository using the Dockerfile, add a volume mounted at `/data`, and configure the Turnstile keys plus the exact generated Railway origin in `ANYDL_CORS_ORIGINS`. Add the custom domain to that variable when configured.

The in-process job runner requires one application worker. SQLite records job/history metadata, but active work is not a distributed queue; do not scale this image horizontally without moving job execution and ownership/session state to shared infrastructure.

## API endpoints

- `POST /api/analyze` — inspect a media URL.
- `POST /api/download` — queue a download.
- `GET /api/captcha/config` and `POST /api/captcha/verify` — configure and verify the Turnstile challenge.
- `GET /api/download/{job_id}` — get a download's status.
- `POST /api/download/{job_id}/cancel` — cancel an owned active job.
- `POST /api/download/{job_id}/ticket` and `GET /api/download/file` — issue a short-lived, single-use browser download link and stream the temporary file.
- `GET /api/downloads` — list download history.
- `DELETE /api/downloads/{job_id}` — remove an item from history.
- `DELETE /api/downloads` — clear this browser's history.
- `GET /api/health` — deployment health check.
- `GET /api/system/status` — check yt-dlp and FFmpeg status.

Analysis, job status, download creation/cancellation, download tickets, and history access/deletion require a session grant issued after successful CAPTCHA verification. Jobs and history are scoped to a random browser client ID. URLs and media paths are not persisted in history.

## Responsible use

Only download media when you have the right to do so and comply with the source platform's terms and applicable laws. AnyDL does not bypass DRM, paywalls, access controls, or private-media restrictions. URL checks reject localhost and private/reserved IP resolutions, and generic direct-file sources are rejected. For public deployment, enforce outbound network policy at the hosting layer as well: yt-dlp may follow source-controlled redirects, and application-level DNS checks cannot by themselves guarantee protection against redirect-based SSRF or DNS rebinding.
