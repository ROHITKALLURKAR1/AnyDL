@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python was not found. Install Python 3.11 or newer and try again.
    goto :error
)

where npm.cmd >nul 2>nul
if errorlevel 1 (
    echo npm was not found. Install Node.js 20 or newer and try again.
    goto :error
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo FFmpeg was not found on PATH. Install FFmpeg, then try again.
    goto :error
)

where ffprobe >nul 2>nul
if errorlevel 1 (
    echo ffprobe was not found on PATH. Install FFmpeg, then try again.
    goto :error
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 goto :error
)

echo Installing or checking Python dependencies...
".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
if errorlevel 1 goto :error

if not exist "frontend\node_modules\vite\bin\vite.js" (
    echo Installing frontend dependencies...
    pushd frontend
    call npm.cmd install --no-package-lock
    if errorlevel 1 (
        popd
        goto :error
    )
    popd
)

echo Starting AnyDL backend...
start "AnyDL Backend" /D "%~dp0" "%ComSpec%" /k ""%~dp0.venv\Scripts\python.exe" app.py"
echo Starting AnyDL frontend...
start "AnyDL Frontend" /D "%~dp0frontend" "%ComSpec%" /k npm.cmd run dev

echo Waiting for the frontend to start...
ping 127.0.0.1 -n 6 >nul 2>&1
start "" "http://localhost:5173"
echo AnyDL is starting. Keep both server windows open while using the app.
pause
exit /b 0

:error
echo.
echo AnyDL could not be started. Fix the issue above and run this file again.
pause
exit /b 1
