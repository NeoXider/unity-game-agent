"""Offline checks for LogicAtlas concept handoff."""
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image
from PIL.PngImagePlugin import PngInfo


tool = runpy.run_path(str(Path(__file__).with_name("concept-delivery.py")))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for i, (n, kind) in enumerate(sorted(tool["SLOTS"])):
            image = Image.new("RGB", (16, 32))
            image.putpixel((i, 1), (255, 255, 255))
            image.save(self.root / f"concept-{n}-{kind}.png")
        self.files = tool["inventory"](self.root)
        items = [dict(info, url=f"/api/task-files/f_{i:032x}", image=True)
                 for i, info in enumerate(self.files.values())]
        self.receipt = dict(task="T", attachments=items)
        self.card = dict(id="T", rev="r2", attachments=[
            dict(name=r["name"], url=r["url"], image=True) for r in items])

    def check(self):
        tool["delivery"](self.files, "T", self.receipt, self.card)

    def test_receipt_from_windows_powershell(self):
        path = self.root / "receipt.json"
        for encoding in ("utf-16", "utf-8", "utf-8-sig"):
            path.write_bytes('{"task":"T"}'.encode(encoding))
            self.assertEqual(tool["load"](path)["task"], "T")
        path.write_bytes('{"task":"T","task":"other"}'.encode("utf-16"))
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            tool["load"](path)

    def test_complete_pairs_and_earlier_versions(self):
        self.card["attachments"].append(dict(name="concept-1-menu.png", url="old"))
        self.card["attachments"].reverse()
        self.check()

    def test_missing_and_duplicate_slot(self):
        first = self.root / "concept-1-menu.png"
        with Image.open(first) as im:
            im.save(first.with_suffix(".jpg"))
        with self.assertRaisesRegex(ValueError, "duplicate concept slot"):
            tool["inventory"](self.root)
        first.with_suffix(".jpg").unlink()
        first.unlink()
        with self.assertRaisesRegex(ValueError, "missing slots"):
            tool["inventory"](self.root)

    def test_identical_pixels_under_different_hashes(self):
        info = PngInfo()
        info.add_text("author", "fixture")
        with Image.open(self.root / "concept-2-menu.png") as im:
            im.save(self.root / "concept-2-gameplay.png", pnginfo=info)
        with self.assertRaisesRegex(ValueError, "repeated image pixels"):
            tool["inventory"](self.root)

    def test_wrong_geometry_or_blank(self):
        dest = self.root / "concept-3-menu.png"
        Image.new("RGB", (16, 32)).save(dest)
        with self.assertRaisesRegex(ValueError, "blank"):
            tool["inventory"](self.root)
        with Image.open(self.root / "concept-4-menu.png") as im:
            im.resize((24, 32)).save(dest)
        with self.assertRaisesRegex(ValueError, "dimensions differ"):
            tool["inventory"](self.root)

    def test_reject_stale_card_hash_or_url(self):
        orig = self.receipt["attachments"][0].copy()
        for change in (dict(sha256="0"*64), dict(size=1), dict(url="/api/task-files/f_"+"c"*32)):
            self.receipt["attachments"][0] = dict(orig, **change)
            with self.assertRaisesRegex(ValueError, "changed uploaded"):
                self.check()
        self.receipt["attachments"][0] = orig
        self.card["id"] = "other"
        with self.assertRaisesRegex(ValueError, "same task"):
            self.check()
        self.card["id"] = "T"
        self.card["attachments"].pop()
        with self.assertRaisesRegex(ValueError, "changed uploaded"):
            self.check()


if __name__ == "__main__":
    unittest.main()
