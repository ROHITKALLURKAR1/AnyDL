import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.services.ytdlp_service import MediaError, YtdlpService


class YtdlpUrlValidationTests(unittest.TestCase):
    def setUp(self):
        self.service = YtdlpService()

    def test_rejects_non_http_urls_and_credentials(self):
        for value in ("file:///etc/passwd", "ftp://example.com/media", "https://user:pass@example.com/"):
            with self.subTest(value=value), self.assertRaises(MediaError):
                self.service.validate_url(value)

    def test_rejects_local_hosts_without_dns_resolution(self):
        with patch("backend.app.services.ytdlp_service.socket.getaddrinfo") as resolve:
            for value in ("http://localhost/media", "http://service.local/media", "http://127.0.0.1/"):
                with self.subTest(value=value), self.assertRaises(MediaError):
                    self.service.validate_url(value)
            resolve.assert_not_called()

    def test_rejects_hosts_that_resolve_to_private_addresses(self):
        private_result = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))
        with patch(
            "backend.app.services.ytdlp_service.socket.getaddrinfo",
            return_value=[private_result],
        ):
            with self.assertRaisesRegex(MediaError, "not allowed"):
                self.service.validate_url("https://media.example/video")

    def test_accepts_publicly_resolved_https_hosts(self):
        public_result = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))
        with patch(
            "backend.app.services.ytdlp_service.socket.getaddrinfo",
            return_value=[public_result],
        ):
            self.assertEqual(
                self.service.validate_url("https://media.example/video"),
                "https://media.example/video",
            )

    def test_unrecognized_extraction_errors_do_not_return_internal_details(self):
        self.assertEqual(
            self.service._friendly_error("Unexpected failure at /srv/private/media"),
            "The media source could not be processed.",
        )

    def test_completed_media_is_written_inside_the_job_temp_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "sample [id].mp4"

            class FakeYoutubeDL:
                def __init__(self, options):
                    self.options = options

                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    return False

                def extract_info(self, url, download):
                    self.assert_download = download
                    target.write_bytes(b"test media")
                    return {"title": "sample", "extractor_key": "Test"}

                def prepare_filename(self, info):
                    return str(target)

            with patch.object(self.service, "validate_url", return_value="https://media.example/video"), patch(
                "backend.app.services.ytdlp_service.yt_dlp.YoutubeDL", FakeYoutubeDL
            ):
                result = self.service.download(
                    "https://media.example/video",
                    "video",
                    None,
                    "mp4",
                    None,
                    None,
                    lambda _: None,
                    Path(temp_dir),
                    [],
                    False,
                    False,
                    False,
                    False,
                )

            self.assertEqual(Path(result["file_path"]), target)
            self.assertTrue(target.is_relative_to(Path(temp_dir)))


if __name__ == "__main__":
    unittest.main()
