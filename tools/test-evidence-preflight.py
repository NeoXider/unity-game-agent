import hashlib
import json
import subprocess
import sys
from pathlib import Path
import runpy
import tempfile
import unittest
from PIL import Image


tool = runpy.run_path(str(Path(__file__).with_name("evidence-preflight.py")))
plan = tool["plan"]


class TransferTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        pic = self.root / "sample.png"
        Image.new("RGB", (20, 20), "orange").save(pic)
        self.url = "/api/task-files/f_" + "a" * 32
        self.img = dict(name=pic.name, path=pic.name, sha256=hashlib.sha256(pic.read_bytes()).hexdigest(),
                        index=3, url=self.url, cover=False, refs=["document", "stored"])
        self.inventory = dict(images=[self.img], reports=[])
        for name in self.img["refs"]:
            path = self.root / (name + ".md")
            path.write_bytes(f"![example]({self.url})".encode())
            self.inventory["reports"].append(dict(id=name, name=path.name, path=path.name,
                                                   sha256=hashlib.sha256(path.read_bytes()).hexdigest()))

    def test_duplicates_in_separate_reports_preserved(self):
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        result = plan(self.root, self.inventory)
        self.assertEqual(result["references"], 2)
        self.assertEqual(result["mapping"][self.url]["expected_url"], "/api/doc-images/" + self.img["sha256"] + ".png")
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})

    def test_hash_of_truncated_jpeg_does_not_prove_a_readable_screenshot(self):
        path = self.root / "sample.jpg"
        Image.new("RGB", (480, 320), "orange").save(path)
        original = path.read_bytes()
        self.img.update(name=path.name, path=path.name, sha256=hashlib.sha256(original).hexdigest())
        preview = plan(self.root, self.inventory)
        self.assertEqual(preview["images"], 1)
        self.assertTrue(preview["mapping"][self.url]["expected_url"].endswith(".jpg"))
        # Simulate an already incomplete export whose recorded hash matches the damaged bytes.
        truncated = original[:len(original) * 3 // 4]
        path.write_bytes(truncated)
        self.img["sha256"] = hashlib.sha256(truncated).hexdigest()
        with self.assertRaisesRegex(ValueError, "cannot decode attachment 3"):
            plan(self.root, self.inventory)
        self.assertEqual(path.read_bytes(), truncated)

    def test_incomplete_or_changed_inputs_block(self):
        for change in (dict(cover=True), dict(sha256="0"*64), dict(refs=["document"]),
                       dict(path="../sample.png"), dict(url="/api/task-files/not-an-id")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan(self.root, dict(self.inventory, images=[dict(self.img, **change)]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            plan(self.root, dict(self.inventory, images=[self.img, self.img]))

    def card(self):
        rows = [dict(index=i, name=f"row-{i}", cover=False, url=f"/api/task-files/f_{i:032x}", image=False)
                for i in range(4)]
        rows[3].update(name=self.img["name"], url=self.url, image=True)
        self.inventory["reports"][1].update(index=1, name="stored.md", url=rows[1]["url"])
        rows[1]["name"] = "stored.md"
        return dict(id="card", rev="r1", attachments=rows)

    def test_bind_fresh_card_snapshot(self):
        card = self.card()
        preview = plan(self.root, self.inventory, card=card, task_id="card")
        self.assertEqual(preview["checked_card"], dict(id="card", rev="r1", occupied=4, checked=2))
        self.assertTrue(preview["preview_only"])

    def test_reject_stale_target_and_stale_report(self):
        for index, changed in [(3, dict(cover=True)), (3, dict(url="/api/task-files/f_" + "b"*32)),
                               (1, dict(name="replaced.md")), (3, dict(image=False)),
                               (3, dict(index=2))]:
            card = self.card()
            card["attachments"][index].update(changed)
            with self.subTest(index=index, changed=changed), self.assertRaises(ValueError):
                plan(self.root, self.inventory, card=card, task_id="card")
        with self.assertRaises(ValueError):
            plan(self.root, self.inventory, card=self.card(), task_id="other")
        with self.assertRaises(ValueError):
            plan(self.root, self.inventory, task_id="card")

    def copies(self):
        card = self.card()
        preview = plan(self.root, self.inventory, card=card, task_id="card")
        new = preview["mapping"][self.url]["expected_url"]
        (self.root / "download.png").write_bytes((self.root / self.img["name"]).read_bytes())
        copies = {"images": {new: "download.png"}, "reports": {}}
        for report in self.inventory["reports"]:
            key = report["id"]
            body = (self.root / report["path"]).read_text()
            copies["reports"][key] = key + "-fresh.md"
            (self.root / (key + "-fresh.md")).write_bytes(body.replace(self.url, new).encode())
        return preview, copies

    def test_require_every_download_before_retirement(self):
        preview, copies = self.copies()
        verify = tool["verify_copies"]
        self.assertEqual(verify(self.root, self.inventory, preview, copies), (1, 2))
        for section in ("images", "reports"):
            with self.assertRaisesRegex(ValueError, "inventory"):
                verify(self.root, self.inventory, preview, dict(copies, **{section: {}}))
        (self.root / "stored-fresh.md").write_bytes((self.root / "stored.md").read_bytes())
        with self.assertRaisesRegex(ValueError, "stored"):
            verify(self.root, self.inventory, preview, copies)

    def test_wrong_download_or_original_instead_of_copy(self):
        preview, copies = self.copies()
        verify = tool["verify_copies"]
        url, = copies["images"]
        for path in ("sample.png", "../file", "download.png"):
            copies["images"][url] = path
            (self.root / "download.png").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                verify(self.root, self.inventory, preview, copies)
        self.assertEqual(hashlib.sha256((self.root / "sample.png").read_bytes()).hexdigest(), self.img["sha256"])

    def test_verify_copies_cli_requires_fresh_card(self):
        _, copies = self.copies()
        card = self.card()
        for name, value in (("downloads", copies), ("card", card), ("data", self.inventory)):
            (self.root / name).write_bytes(json.dumps(value).encode("utf-16"))
        command = [sys.executable, "-B", str(Path(__file__).with_name("evidence-preflight.py").resolve()),
                   "data", "--root", ".", "--copies", "downloads"]
        result = subprocess.run(command, cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 2)
        result = subprocess.run(command + ["--card", "card", "--task-id", "card"], cwd=self.root,
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"1 images and 2 reports", result.stdout)

    def test_raw_link_not_silently_lost(self):
        row = self.inventory["reports"][0]
        path = self.root / row["path"]
        path.write_text(self.url)
        row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "unhandled"):
            plan(self.root, self.inventory)


if __name__ == "__main__":
    unittest.main()
