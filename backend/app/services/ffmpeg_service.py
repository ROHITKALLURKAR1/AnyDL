import shutil
import subprocess
from typing import Optional


class FfmpegService:
    def detect(self) -> dict:
        path = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        version = None
        if path:
            try:
                result = subprocess.run(
                    [path, "-version"], capture_output=True, text=True,
                    timeout=10, check=False,
                )
                version = result.stdout.splitlines()[0] if result.stdout else "Installed"
            except Exception:
                version = "Detected"
        return {"installed": bool(path), "path": path, "ffprobe": bool(ffprobe), "version": version}

    def run(self, args: list[str]) -> Optional[str]:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return "FFmpeg is not installed"
        try:
            subprocess.run([ffmpeg, *args], capture_output=True, timeout=3600, check=True)
            return None
        except subprocess.CalledProcessError as error:
            return error.stderr.decode("utf-8", "replace") if isinstance(error.stderr, bytes) else str(error)
        except subprocess.TimeoutExpired:
            return "FFmpeg processing timed out"
