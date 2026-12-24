"""Offline checks of the saved cache."""
import tempfile
import unittest
from pathlib import Path

from services.cache_manager import DiskCache


class DiskCacheTests(unittest.TestCase):
    def test_kept_after_restart_and_emptied_when_the_code_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cache.db"
            DiskCache(path, "1").set("a", {"x": [1, 2.5, None]}, 60)
            self.assertEqual(DiskCache(path, "1").get("a")[0], {"x": [1, 2.5, None]})
            self.assertIsNone(DiskCache(path, "2").get("a"))

    def test_expired_and_unsafe_values_are_not_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = DiskCache(Path(folder) / "cache.db", "1")
            cache.set("old", 1, -1)
            cache.set("keys", {1: "a"}, 60)
            cache.set("nan", float("nan"), 60)
            cache.set("object", object(), 60)
            self.assertEqual([cache.get(k) for k in ("old", "keys", "nan", "object")], [None] * 4)


if __name__ == "__main__":
    unittest.main()
