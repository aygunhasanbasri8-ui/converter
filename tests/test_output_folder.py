import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from app.downloader import DownloadService, _move_to
from app.jobs import JobStore


class OutputFolderTests(unittest.TestCase):
    def test_move_does_not_overwrite_existing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "is" / "video.mp4"
            source.parent.mkdir()
            source.write_bytes(b"new")
            target = Path(directory) / "Downloads"
            target.mkdir()
            (target / "video.mp4").write_bytes(b"old")

            moved = _move_to(source, target)

            self.assertEqual(moved.name, "video (1).mp4")
            self.assertEqual((target / "video.mp4").read_bytes(), b"old")
            self.assertFalse(source.exists())

    def test_download_leaves_single_copy_in_output_dir(self) -> None:
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(1) as executor:
            work, output = Path(directory) / "work", Path(directory) / "Downloads"
            store = JobStore(work, executor, ttl_seconds=3600)
            store.create("job", "mp4")

            def fake_extract(*_args, **_kwargs):
                (work / "job" / "video.mp4").write_bytes(b"data")
                return {"title": "Video"}

            with patch("app.downloader._extract", fake_extract):
                DownloadService(work, store, output).download("job", "https://example.com", "mp4")

            self.assertEqual(store.get("job")["state"], "ready")
            self.assertEqual([p.name for p in Path(directory).rglob("*.mp4")], ["video.mp4"])
            self.assertTrue((output / "video.mp4").is_file())
