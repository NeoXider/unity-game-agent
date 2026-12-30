"""Offline checks for LogicAtlas concept handoff."""
import hashlib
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
        self.card = dict(id="T", rev="r2", attachments=[dict(item) for item in items])
        self.index_card()

    def index_card(self):
        rows = self.card["attachments"]
        self.card.update(ok=True, attachment_count=len(rows), attachment_limit=100,
                         attachment_remaining=100-len(rows), next_offset=None)
        for index, row in enumerate(rows):
            row["index"] = index

    def bundle(self, schema="files", change=None):
        import json
        rows = [dict(r, width=16, height=32) for r in self.receipt["attachments"]]
        doc = {"task" if schema == "files" else "task_id": "T", schema: rows}
        if schema == "files":
            for row in rows:
                del row["image"]
        if change:
            change(doc, rows)
        raw = json.dumps(doc).encode()
        self.card["attachments"] = [a for a in self.card["attachments"] if a["name"] != "asset-manifest.json"]
        self.card["attachments"].append(dict(name="asset-manifest.json", image=False, size=len(raw),
                                             sha256=hashlib.sha256(raw).hexdigest(),
                                             url="/api/task-files/f_"+"f"*32))
        self.index_card()
        return raw

    def test_current_bytes_and_visible_slot_win_over_prior_receipt(self):
        first = self.card["attachments"][0]
        for change in (dict(sha256="f"*64), dict(size=0), dict(sha256=None), dict(image=False)):
            self.card["attachments"][0] = dict(first, **change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "changed uploaded"):
                self.check()
        self.card["attachments"][0] = first
        latest = dict(first, name=first["name"].upper().replace(".PNG", ".WEBP"),
                      url="/api/task-files/f_"+"a"*32)
        self.card["attachments"].append(latest)
        self.index_card()
        with self.assertRaisesRegex(ValueError, "changed uploaded"):
            self.check()
        self.card["attachments"].insert(0, self.card["attachments"].pop())
        self.index_card()
        self.check()
        self.card["attachments"].append(dict(latest, url="https://example.org/design.png"))
        self.index_card()
        self.check()

    def test_manifest_size_is_an_integer_byte_count(self):
        data = self.bundle()
        self.card["attachments"][-1]["size"] = float(len(data))
        with self.assertRaisesRegex(ValueError, "current asset"):
            tool["recheck_manifest"](data, "T", self.card)

    def test_manifest_is_bound_to_stored_bytes_and_all_task_pages(self):
        recheck = tool["recheck_manifest"]
        for schema in ("files", "frames"):
            data = self.bundle(schema)
            n = sum(f["size"] for f in self.files.values())
            self.assertEqual(recheck(data, "T", self.card), n)
            rows = self.card["attachments"]
            first = dict(self.card, attachments=rows[:5], next_offset=5)
            second = dict(self.card, attachments=rows[5:])
            self.assertEqual(recheck(data, "T", [first, second]), n)
            for bad in (first, [first, dict(second, rev="stale")]):
                with self.assertRaises(ValueError):
                    recheck(data, "T", bad)
            with self.assertRaisesRegex(ValueError, "current asset"):
                recheck(data+b" ", "T", self.card)
        for change in (lambda doc, rows: doc.update(task_id="other"),
                       lambda doc, rows: doc.update(frames=rows),
                       lambda doc, rows: rows.pop(),
                       lambda doc, rows: rows[0].update(width=17),
                       lambda doc, rows: rows[0].update(sha256=rows[1]["sha256"]),
                       lambda doc, rows: rows[0].update(url=rows[1]["url"])):
            data = self.bundle(change=change)
            with self.assertRaises(ValueError):
                recheck(data, "T", self.card)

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
        self.index_card()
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
        self.index_card()
        with self.assertRaisesRegex(ValueError, "changed uploaded"):
            self.check()


if __name__ == "__main__":
    unittest.main()
