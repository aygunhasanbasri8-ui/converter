import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from app.downloader import DownloadService
from app.jobs import JobStore


class InfoReuseTests(unittest.TestCase):
    URL = "https://example.com/video"
    INFO = {"title": "Video", "formats": [{"format_id": "1"}]}

    def run_download(self, known_error: Exception | None):
        """Önce kalite listesini, sonra indirmeyi çalıştırır; iki yolun çağrı sayısını döndürür."""
        calls = {"extract": 0, "known": 0}
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(1) as executor:
            root = Path(directory)
            store = JobStore(root, executor, ttl_seconds=3600)
            store.create("job", "mp4")

            def finish():
                (root / "job" / "video.mp4").write_bytes(b"data")
                return self.INFO

            def extract(_url, _options, download):
                calls["extract"] += 1
                return finish() if download else self.INFO

            def known(_info, _options):
                calls["known"] += 1
                if known_error:
                    raise known_error
                return finish()

            with (
                patch("app.downloader._extract", extract),
                patch("app.downloader._download_known", known),
            ):
                service = DownloadService(root, store)
                service.inspect(self.URL)
                service.inspect(self.URL)
                service.download("job", self.URL, "mp4")
            return calls, store.get("job")["state"]

    def test_download_reuses_info_from_quality_list(self) -> None:
        self.assertEqual(self.run_download(None), ({"extract": 1, "known": 1}, "ready"))

    def test_expired_links_are_extracted_again(self) -> None:
        error = RuntimeError("HTTP Error 403: Forbidden")
        self.assertEqual(self.run_download(error), ({"extract": 2, "known": 1}, "ready"))

    def test_other_errors_do_not_trigger_another_request(self) -> None:
        error = RuntimeError("ffmpeg not found")
        self.assertEqual(self.run_download(error), ({"extract": 1, "known": 1}, "error"))
