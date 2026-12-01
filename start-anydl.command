#!/bin/bash

set -u

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT" || exit 1

fail() {
    printf "\nAnyDL could not be started. %s\n" "$1"
    read -r -p "Press Return to close this window..." _
    exit 1
}

for tool in python3 npm ffmpeg ffprobe curl; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        fail "$tool was not found. Install the required tools and try again."
    fi
done

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
    fail "Python 3.11 or newer is required."
fi

if ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)' >/dev/null 2>&1; then
    fail "Node.js 20 or newer is required."
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv .venv || fail "Could not create the Python virtual environment."
fi

echo "Installing or checking Python dependencies..."
.venv/bin/python -m pip install -r backend/requirements.txt || fail "Python dependency installation failed."

if [ ! -f "frontend/node_modules/vite/bin/vite.js" ]; then
    echo "Installing frontend dependencies..."
    (cd frontend && npm install --no-package-lock) || fail "Frontend dependency installation failed."
fi

cleanup() {
    kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
}

echo "Starting AnyDL backend..."
.venv/bin/python app.py &
BACKEND_PID=$!

echo "Starting AnyDL frontend..."
(cd frontend && npm run dev -- --host 127.0.0.1 --strictPort) &
FRONTEND_PID=$!

trap cleanup EXIT
trap 'exit 130' INT TERM

echo "Waiting for AnyDL to start..."
ready=0
for attempt in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:8000/api/system/status >/dev/null 2>&1 \
        && curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 2
done

if [ "$ready" -ne 1 ]; then
    fail "The servers did not become ready. Check the messages above for errors."
fi

echo "Opening AnyDL at http://localhost:5173"
open http://localhost:5173
echo "Keep this Terminal window open while using AnyDL. Press Control-C to stop the servers."

wait "$BACKEND_PID" "$FRONTEND_PID"
