import ipaddress
import logging
import re
import socket
from datetime import datetime
from pathlib import Path
import time
from typing import Callable, Optional
from urllib.parse import urlparse

import yt_dlp

from ..config import DOWNLOAD_TIMEOUT_SECONDS, MAX_DOWNLOAD_BYTES

logger = logging.getLogger("anydl.ytdlp")


class MediaError(RuntimeError):
    pass


class YtdlpService:
    def validate_url(self, value: str) -> str:
        value = value.strip()
        parsed = urlparse(value)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise MediaError("Enter a complete HTTP or HTTPS media URL.")
        hostname = parsed.hostname.rstrip(".").lower()
        if hostname == "localhost" or hostname.endswith((".localhost", ".local")):
            raise MediaError("This media URL is not allowed.")
        try:
            literal_address = ipaddress.ip_address(hostname)
        except ValueError:
            literal_address = None
        if literal_address is not None:
            addresses = {literal_address}
        else:
            try:
                addresses = {
                    ipaddress.ip_address(result[4][0])
                    for result in socket.getaddrinfo(
                        hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
                    )
                }
            except (OSError, ValueError):
                raise MediaError("The media host could not be resolved.")
        if not addresses or any(not address.is_global for address in addresses):
            raise MediaError("This media URL is not allowed.")
        return value

    def extract(self, url: str) -> dict:
        url = self.validate_url(url)
        options = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": False,
            "extract_flat": False,
            "skip_download": True,
            "socket_timeout": 15,
            "allowed_protocols": ["http", "https"],
            "enable_file_urls": False,
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError as error:
            message = str(error)
            if "Private video" in message or "login" in message.lower():
                raise MediaError("This media is private or requires authentication.")
            logger.warning("yt-dlp analysis failed (%s)", type(error).__name__)
            raise MediaError(self._friendly_error(message))
        except Exception as error:
            logger.warning("yt-dlp analysis failed (%s)", type(error).__name__)
            raise MediaError(self._friendly_error(str(error)))
        return self._serialize_info(info)

    def _friendly_error(self, message: str) -> str:
        lower = message.lower()
        if "sign in to confirm" in lower or "not a bot" in lower:
            return "The source requires sign-in or bot verification. Try again later or use a publicly accessible URL."
        if "429" in lower or "too many requests" in lower:
            return "The source is rate-limiting requests. Try again later."
        if "unsupported url" in lower:
            return "This URL is from a platform or address that yt-dlp does not recognize."
        if "403" in lower or "forbidden" in lower:
            return "The source denied access to this media."
        if "not available" in lower or "unavailable" in lower:
            return "This media is unavailable or has been removed."
        if "timeout" in lower or "timed out" in lower:
            return "The media source timed out. Try again."
        if len(message) > 300:
            return "The media source could not be analyzed."
        return "The media source could not be processed."

    def _serialize_info(self, info: dict) -> dict:
        entries = info.get("entries") or []
        is_playlist = bool(entries or info.get("_type") in ("playlist", "multi_video"))
        formats = []
        for item in info.get("formats") or []:
            if not item.get("url"):
                continue
            video_codec = item.get("vcodec")
            audio_codec = item.get("acodec")
            if video_codec not in (None, "none") or audio_codec not in (None, "none"):
                formats.append({
                    "format_id": item.get("format_id"),
                    "ext": item.get("ext"),
                    "container": item.get("ext"),
                    "resolution": item.get("resolution") or (
                        f"{item.get('width')}x{item.get('height')}" if item.get("width") or item.get("height") else None
                    ),
                    "width": item.get("width"),
                    "height": item.get("height"),
                    "fps": item.get("fps"),
                    "video_codec": None if video_codec == "none" else video_codec,
                    "audio_codec": None if audio_codec == "none" else audio_codec,
                    "vbr": item.get("vbr"),
                    "abr": item.get("abr"),
                    "tbr": item.get("tbr"),
                    "filesize": item.get("filesize") or item.get("filesize_approx"),
                    "format_note": item.get("format_note"),
                    "has_video": video_codec not in (None, "none"),
                    "has_audio": audio_codec not in (None, "none"),
                    "source": item.get("protocol"),
                    "hdr": bool(item.get("dynamic_range") and item.get("dynamic_range") != "SDR"),
                })

        playlist = None
        if is_playlist:
            playlist = {
                "title": info.get("title"),
                "count": len(entries),
                "items": [
                    {
                        "index": i + 1,
                        "title": entry.get("title") or f"Item {i + 1}",
                        "url": entry.get("webpage_url") or entry.get("url"),
                        "duration": entry.get("duration"),
                        "thumbnail": entry.get("thumbnail"),
                    }
                    for i, entry in enumerate(entries[:100])
                ],
            }

        upload_date = info.get("upload_date")
        if upload_date:
            try:
                upload_date = datetime.strptime(upload_date, "%Y%m%d").strftime("%Y-%m-%d")
            except ValueError:
                pass

        return {
            "title": info.get("title") or "Untitled media",
            "uploader": info.get("uploader") or info.get("channel"),
            "duration": info.get("duration"),
            "upload_date": upload_date,
            "thumbnail": info.get("thumbnail"),
            "platform": info.get("extractor_key") or info.get("extractor"),
            "webpage_url": info.get("webpage_url"),
            "live": bool(info.get("is_live")),
            "playlist": playlist,
            "formats": formats,
            "subtitles": sorted(list((info.get("subtitles") or {}).keys())),
            "automatic_captions": sorted(list((info.get("automatic_captions") or {}).keys())),
        }

    def download(
        self,
        url: str,
        media_type: str,
        format_id: Optional[str],
        container: Optional[str],
        audio_format: Optional[str],
        quality: Optional[str],
        progress_hook: Callable[[dict], None],
        output_dir: Path,
        subtitle_languages: list[str],
        embed_subtitles: bool,
        embed_thumbnail: bool,
        write_metadata: bool,
        embed_chapters: bool,
    ) -> dict:
        url = self.validate_url(url)
        started_at = time.monotonic()

        def guarded_progress_hook(event):
            if time.monotonic() - started_at > DOWNLOAD_TIMEOUT_SECONDS:
                raise MediaError("The download exceeded the time limit.")
            if event.get("downloaded_bytes", 0) > MAX_DOWNLOAD_BYTES:
                raise MediaError("The download exceeded the size limit.")
            progress_hook(event)

        if format_id and not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", format_id):
            raise MediaError("The selected media format is invalid.")
        if quality and quality != "best" and (
            not quality.isdecimal() or len(quality) > 4 or int(quality) < 1 or int(quality) > 4320
        ):
            raise MediaError("The selected video quality is invalid.")
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", language) for language in subtitle_languages):
            raise MediaError("The selected subtitle language is invalid.")
        final_container = (container or "mp4").lower()
        if media_type == "audio":
            if not audio_format:
                audio_format = "m4a"
            audio_format = audio_format.lower()
            if audio_format not in ("m4a", "mp3", "opus", "wav", "flac"):
                raise MediaError("This audio format is not supported.")
            format_selector = "bestaudio/best"
        else:
            if final_container not in ("mp4", "mkv", "webm"):
                final_container = "mp4"
            if format_id:
                format_selector = f"{format_id}+bestaudio/{format_id}"
            elif quality and quality != "best":
                format_selector = f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]"
            else:
                format_selector = "bv*+ba/best"

        options = {
            "quiet": True,
            "no_warnings": True,
            "paths": {"home": str(output_dir), "temp": str(output_dir)},
            "outtmpl": str(output_dir / "%(title)s [%(id)s].%(ext)s"),
            "format": format_selector,
            "progress_hooks": [guarded_progress_hook],
            "socket_timeout": 15,
            "max_filesize": MAX_DOWNLOAD_BYTES,
            "allowed_protocols": ["http", "https"],
            "enable_file_urls": False,
            "match_filter": lambda info, incomplete: (
                "This source isn't supported."
                if info.get("extractor_key") == "Generic"
                else (
                    "This media exceeds the download size limit."
                    if (info.get("filesize") or info.get("filesize_approx") or 0) > MAX_DOWNLOAD_BYTES
                    else None
                )
            ),
            "merge_output_format": final_container if media_type == "video" else None,
            "writethumbnail": media_type == "audio" and embed_thumbnail,
            "embedthumbnail": media_type == "audio" and embed_thumbnail,
            "writeinfojson": False,
            "writemetadata": write_metadata,
            "embedmetadata": write_metadata,
            "embedchapters": embed_chapters,
        }

        if media_type == "audio":
            options["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_format,
                "preferredquality": "192",
            }]
            if embed_thumbnail:
                options["postprocessors"].append({
                    "key": "EmbedThumbnail",
                    "already_have_thumbnail": False,
                })

        if subtitle_languages:
            options["writesubtitles"] = True
            options["writeautomaticsub"] = False
            options["subtitleslangs"] = subtitle_languages
            options["subtitlesformat"] = "srt/vtt"
            if embed_subtitles:
                options["embedsubtitles"] = True

        try:
            file_path = None
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=True)
                if info:
                    file_path = ydl.prepare_filename(info)
                    stem = Path(file_path).stem
                    candidates = [
                        item for item in output_dir.iterdir()
                        if item.is_file()
                        and item.stem == stem
                        and not item.name.endswith(".part")
                        and item.suffix.lower() not in (".part", ".ytdl", ".json", ".description", ".webp")
                    ]
                    if candidates:
                        candidates.sort(key=lambda item: item.stat().st_mtime, reverse=True)
                        file_path = str(candidates[0])
            if not file_path or not Path(file_path).is_file():
                raise MediaError("The source did not produce a downloadable file.")
            if Path(file_path).stat().st_size > MAX_DOWNLOAD_BYTES:
                raise MediaError("The download exceeded the size limit.")
            return {"file_path": file_path, "title": info.get("title") if info else "Untitled"}
        except MediaError:
            raise
        except yt_dlp.utils.DownloadError as error:
            logger.warning("yt-dlp download failed (%s)", type(error).__name__)
            raise MediaError(self._friendly_error(str(error)))
        except Exception as error:
            logger.warning("yt-dlp download failed (%s)", type(error).__name__)
            raise MediaError(self._friendly_error(str(error)))
