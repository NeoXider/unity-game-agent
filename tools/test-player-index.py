"""Producer and consumer contract for the optional GameView pair index."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

from PIL import Image


TOOLS = Path(__file__).resolve().parent
fixture = runpy.run_path(str(TOOLS / "test-ui-review.py"))
ui = fixture["ui"]
verify = runpy.run_path(str(TOOLS / "verified-preview.py"))["verify"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PlayerIndexTests(unittest.TestCase):
    def setUp(self):
        review = fixture["ReviewTests"]()
        review.setUp()
        self.addCleanup(review.doCleanups)
        review.paired_plan()
        self.root, self.plan = review.folder, review.plan
        self.manifest = self.root / "gameview-review.json"
        self.index = self.root / "player.json"
        self.out = self.root / "report.html"
        self.sha = self.plan["revision"]
        self.plan["states"][1]["frame_sync"] = True
        self.plan["states"][0]["overlay_guards"] = {
            "label": {"overlays": ["Root/Label"], "protect": ["Root/Play"]}}
        (self.root / "frames").mkdir()
        for c in self.plan["captures"]:
            path = self.root / "frames" / c["image"]
            (self.root / c["image"]).rename(path)
            c["image"] = path.relative_to(self.root).as_posix()
            self.geometry(c, self.root, self.plan["profiles"][c["profile"]]["size"])
        self.first, self.last = self.plan["captures"][0], self.plan["captures"][-1]
        self.key = ui["plan_key"](self.plan)

    def geometry(self, case, base, size, **extra):
        side = Path(case["image"]).with_suffix(".json")
        case["measurements"] = side.as_posix()
        data = dict(state=case["state"], profile=case["profile"], revision=self.sha, size=size, **extra)
        data["Root/Play"] = dict(ink=[8, 8, 40, 28])
        data["Root/Label"] = dict(ink=[8, 50, 40, 64])
        if case["state"] == "shop":
            case["frame"] = data["frame"] = 42
            data["pngSha256"] = digest(base / case["image"])
        (base / side).write_text(json.dumps(data), encoding="utf-8-sig")

    def cli(self, expected, *extra, indexed=True, frozen=True):
        self.manifest.write_text(json.dumps(self.plan))
        args = ["ui-review.py", str(self.manifest), "--redesign", "--gameview-only", "--out", str(self.out)]
        if frozen:
            args.extend(["--plan-key", self.key])
        if indexed:
            args.extend(["--player-index", str(self.index)])
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), patch.object(sys, "argv", args + list(extra)):
            rc = ui["main"]()
        log = stream.getvalue()
        self.assertEqual(rc, expected, log)
        if expected:
            self.assertNotIn("Player index:", log)
        return log

    def test_complete_index_pins_each_original_pair_at_read_time(self):
        opened = []
        original = Path.open

        def tracked(path, *args, **kwargs):
            if path.parent == self.root / "frames":
                opened.append(path)
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", tracked):
            log = self.cli(0)
        # One immutable audit snapshot, then a separate integrity comparison before the receipt.
        self.assertCountEqual(opened, list((self.root / "frames").iterdir()) * 2)
        self.assertIn(f"ui={self.key}:16 passed=8", log)
        self.assertIn(f"8 pairs sha256={digest(self.index)}", log)
        index = json.loads(self.index.read_bytes())
        self.assertEqual(set(index), {c["image"] for c in self.plan["captures"]})
        self.assertNotIn("frame", index[self.first["image"]])
        self.assertEqual(index[self.last["image"]]["frame"], 42)
        self.assertEqual(len(verify(self.index, digest(self.index), self.root, None, player_revision=self.sha)), 8)

    def test_technical_frames_stay_indexed_for_separate_screening(self):
        side = self.root / self.first["measurements"]
        meta = json.loads(side.read_bytes())
        meta["Root/Debug"] = dict(ink=[5, 5, 10, 10])
        side.write_text(json.dumps(meta))
        self.last["exclude_paths"] = ["Root/Play"]
        self.cli(0)
        self.assertEqual(len(json.loads(self.index.read_bytes())), 8)
        for case in (self.first, self.last):
            with self.assertRaisesRegex(ValueError, "internal QA"):
                verify(self.index, digest(self.index), self.root, [case["image"]], player_revision=self.sha)

    def test_failed_or_missing_row_never_produces_subset(self):
        self.last["review"] = "fail"
        self.plan["captures"].pop(0)
        log = self.cli(1)
        self.assertIn("6/8 complete", log)
        self.assertIn("capture missing", log)
        self.assertIn("visual review failed", log)
        self.assertFalse(self.index.exists())

    def test_existing_files_and_unfrozen_plans(self):
        self.assertIn("--plan-key", self.cli(2, frozen=False))
        self.out.write_bytes(b"retained report")
        self.assertIn("file exists", self.cli(2))
        self.assertEqual(self.out.read_bytes(), b"retained report")
        self.out = self.root / "other.html"
        self.index.write_bytes(b"retained index")
        self.assertIn("file exists", self.cli(2))
        self.assertEqual(self.index.read_bytes(), b"retained index")

    def test_inconsistent_or_missing_pair_is_not_indexed(self):
        side = self.root / self.first["measurements"]
        original = json.loads(side.read_bytes())
        cases = [dict(original, **{k: v}) for k, v in (("state", "other"), ("profile", "tablet"),
                 ("revision", "a"*40), ("size", [80, 200]), ("frame", 30), ("pngSha256", "0"*64))]
        cases.append({k: v for k, v in original.items() if "/" not in k})
        cases.append(dict(original, other=dict(path=123)))
        for i, data in enumerate(cases):
            with self.subTest(i=i):
                self.out = self.root / f"{i}.html"
                side.write_text(json.dumps(data))
                self.cli(2)
                self.assertFalse(self.index.exists())

    def test_index_error_retains_the_rest_of_the_review(self):
        self.first.pop("measurements")
        self.last["review"] = "fail"
        self.assertIn("missing adjacent measurements", self.cli(2))
        self.assertIn("visual review failed", self.out.read_text(encoding="utf-8"))
        self.assertFalse(self.index.exists())

    def test_handoff_block_does_not_publish_an_index(self):
        self.assertIn("handoff blocked", self.cli(2, "--atlas-ready"))
        self.assertFalse(self.index.exists())

    def test_unlinked_inputs_only(self):
        for key in ("image", "measurements"):
            with self.subTest(key=key):
                alias = self.root / f"alias-{key}"
                os.link(self.root / self.first[key], alias)
                self.assertIn("single-link", self.cli(2))
                self.assertFalse(self.index.exists())
                alias.unlink()

    def test_replacement_after_inspection_cannot_supply_the_digest(self):
        render = ui["render"]
        side = self.root / self.last["measurements"]
        replacement = self.root / "replacement.json"
        replacement.write_bytes(side.read_bytes())

        def switch(*args, **kwargs):
            os.replace(replacement, side)
            return render(*args, **kwargs)

        with patch.dict(ui["main"].__globals__, render=switch):
            self.assertIn("changed during audit", self.cli(2))
        self.assertFalse(self.index.exists())

    def test_rewritten_frame_with_restored_size_and_time_is_not_published(self):
        render = ui["render"]
        side = self.root / self.last["measurements"]
        before = side.stat()

        def swap(*args, **kwargs):
            raw = side.read_bytes()
            changed = raw.replace(b'"frame": 42', b'"frame": 43')
            self.assertNotEqual(raw, changed)
            side.write_bytes(changed)
            os.utime(side, ns=(before.st_atime_ns, before.st_mtime_ns))
            self.assertEqual(ui["PlayerIndex"].stamp(before), ui["PlayerIndex"].stamp(side.stat()))
            return render(*args, **kwargs)

        with patch.dict(ui["main"].__globals__, render=swap):
            self.assertIn("changed during audit", self.cli(2))
        self.assertFalse(self.index.exists())

    def test_rewrite_at_start_of_index_creation_is_not_published(self):
        create = ui["PlayerIndex"].create
        side = self.root / self.last["measurements"]

        def swap(owner, path, payload):
            if path.name == self.index.name:
                self.assertNotEqual(path.parent, self.index.parent)
                side.write_bytes(b"{}")
            return create(owner, path, payload)

        with patch.object(ui["PlayerIndex"], "create", swap):
            self.assertIn("changed during audit", self.cli(2))
        self.assertFalse(self.index.exists())
        self.assertEqual(side.read_bytes(), b"{}")

    def test_never_remove_another_writers_replacement(self):
        create = ui["PlayerIndex"].create

        def swap(owner, path, payload):
            created = create(owner, path, payload)
            if path.name == self.index.name:
                self.assertFalse(self.index.exists())
                self.index.write_bytes(b"another writer")
                (self.root / self.last["measurements"]).write_bytes(b"{}")
            return created

        with patch.object(ui["PlayerIndex"], "create", swap):
            self.assertIn("changed during audit", self.cli(2))
        self.assertEqual(self.index.read_bytes(), b"another writer")
        self.assertFalse(list(self.root.glob(".player-index-*")))

    def test_concurrent_file_wins_at_atomic_publication(self):
        operation = "rename" if os.name == "nt" else "link"
        publish = getattr(os, operation)

        def competing_writer(staged, target):
            self.assertEqual(target, self.index)
            self.assertEqual(len(json.loads(staged.read_bytes())), 8)
            with target.open("xb") as stream:
                stream.write(b"another writer")
            publish(staged, target)

        with patch.object(os, operation, competing_writer):
            self.cli(2)
        self.assertEqual(self.index.read_bytes(), b"another writer")
        self.assertFalse(list(self.root.glob(".player-index-*")))

    def test_replacement_immediately_after_publication_survives(self):
        operation = "rename" if os.name == "nt" else "link"
        publish = getattr(os, operation)
        replacement = self.root / "other.json"
        replacement.write_bytes(b"other output")

        def switch(staged, target):
            publish(staged, target)
            os.replace(replacement, target)

        with patch.object(os, operation, switch):
            self.assertIn("changed during publication", self.cli(2))
        self.assertEqual(self.index.read_bytes(), b"other output")
        self.assertFalse(list(self.root.glob(".player-index-*")))

    def test_supplemental_cutout_is_included_under_manifest_root(self):
        folder = self.root / "cutout"
        folder.mkdir()
        label, size = "gameview-cutout", [80, 130]
        extra = dict(self.plan, profiles={label: dict(size=size, locale="en")}, captures=[])
        (folder / "tap.xml").write_text("<test/>")
        for i, case in enumerate((self.first, self.last)):
            shot = dict(case, profile=label, image=f"{i}.png")
            image = Image.new("RGB", size)
            image.putpixel((i, 3), (255, 255, 255))
            image.save(folder / shot["image"])
            self.geometry(shot, folder, size, safeArea=[0, 3, 80, 110], safe=[0, 3, 80, 110])
            extra["captures"].append(shot)
        path = folder / "extra.json"
        path.write_text(json.dumps(extra))
        log = self.cli(0, "--cutout-review", str(path), "--cutout-key", ui["plan_key"](extra))
        self.assertIn("10 pairs", log)
        self.assertIn(f"ui={self.key}:16 passed=8", log)
        paths = verify(self.index, digest(self.index), self.root, None, player_revision=self.sha)
        self.assertIn(folder / "1.png", paths)

    def test_legacy_call_preserves_optional_measurements(self):
        self.plan["states"][0].pop("overlay_guards")
        self.first.pop("measurements")
        self.key = ui["plan_key"](self.plan)
        self.assertIn("passed=8", self.cli(0, indexed=False))
        self.assertFalse(self.index.exists())


if __name__ == "__main__":
    unittest.main()
