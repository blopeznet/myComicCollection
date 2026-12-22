import io
import json
import logging
import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image

    from script import whakoom_scraper as ws
except ImportError:  # sin dependencias del scraper (python del sistema)
    ws = None


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.effect_noise((120, 180), 40).convert("RGB").save(buf, "JPEG")
    return buf.getvalue()


@unittest.skipIf(ws is None, "faltan las dependencias de script/requirements.txt")
class WebpTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        (self.data / "covers/issues/a").mkdir(parents=True)

    def test_ensure_webp_converts_and_removes_original(self):
        old = self.data / "covers/a_thumb.jpg"
        old.write_bytes(jpeg())
        new = old.with_suffix(".webp")
        self.assertTrue(ws.ensure_webp(new))
        self.assertEqual(new.read_bytes()[8:12], b"WEBP")
        self.assertFalse(old.exists())

    def test_corrupt_original_is_kept(self):
        old = self.data / "covers/a_thumb.jpg"
        old.write_bytes(b"<html>" * 100)
        self.assertFalse(ws.ensure_webp(old.with_suffix(".webp")))
        self.assertTrue(old.exists())

    def test_migration_rewrites_cache_paths(self):
        (self.data / "covers/a_thumb.jpg").write_bytes(jpeg())
        (self.data / "covers/issues/a/001_1.jpg").write_bytes(jpeg())
        cache = ws.IncrementalCache(self.data / "cache.db", self.data)
        self.addCleanup(cache.close)
        cache.upsert_items([ws.ComicBaseItem(
            id="a", title="A", cover_path="covers/a_thumb.jpg", thumb_path="covers/a_thumb.jpg",
            issue_covers=[{"comic_id": "x", "local_path": "covers/issues/a/001_1.jpg"}],
        )])
        ws.migrate_covers_to_webp(cache, self.data, logging.getLogger("test"))
        item = cache.get_all_items()[0]
        self.assertEqual(item.thumb_path, "covers/a_thumb.webp")
        self.assertEqual(item.cover_path, "covers/a_thumb.webp")
        self.assertEqual(item.issue_covers[0]["local_path"], "covers/issues/a/001_1.webp")


if __name__ == "__main__":
    unittest.main()
