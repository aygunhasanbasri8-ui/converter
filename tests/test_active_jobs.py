import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.jobs import JobStore


class ActiveJobTests(unittest.TestCase):
    def test_has_active_until_every_job_finishes(self) -> None:
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(1) as executor:
            store = JobStore(Path(directory), executor, ttl_seconds=3600)
            self.assertFalse(store.has_active())
            store.create("job", "mp4")
            self.assertTrue(store.has_active())
            store.update("job", state="error")
            self.assertFalse(store.has_active())
