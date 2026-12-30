"""Player-facing previews must not mix internal test captures with ordinary screens."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from PIL import Image


api = runpy.run_path(str(Path(__file__).with_name("verified-preview.py")))
verify = api["verify"]
classify = api["classify"]
SHA = "a" * 40


class PlayerPreviews(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pic = self.root / "home.png"
        Image.new("RGB", (100, 120), "navy").save(self.pic)
        self.side = self.pic.with_suffix(".json")
        self.index = self.root / "index.json"
        self.item = dict(state="home", profile="phone", sha256=hashlib.sha256(self.pic.read_bytes()).hexdigest())
        self.frame = dict(state="home", profile="phone", revision=SHA, size=[100,120])
        self.frame["Root/Home/Play"] = dict(ink=[12, 23, 79, 56], text="Play")

    def prepare(self):
        self.side.write_text(json.dumps(self.frame))
        self.item["measurements_sha256"] = hashlib.sha256(self.side.read_bytes()).hexdigest()
        self.index.write_text(json.dumps({self.pic.name:self.item}))
        return hashlib.sha256(self.index.read_bytes()).hexdigest()

    def check(self):
        return verify(self.index, self.prepare(), self.root, None, player_revision=SHA)

    def test_visual_control_on_home_or_under_modal(self):
        self.assertEqual(self.check(), [self.pic.resolve()])
        for layer in ("Home/Debug", "Canvas/Win_Debug#11/Panel", "Root/BtnDebug[2]", "Hud/QA Tools",
                      "Root/Win_Debug#32301:256", "Root/DebugPanel(Clone)", "Root/DebugBtn", "Root/DebugConsole",
                      "Canvas/DebugWindow/Content", "Root/DebugTools", "Root/DebugHud", "Root/DevDebugDrawer"):
            self.frame[layer] = dict(ink=[2,2,4,4])
            with self.subTest(layer=layer), self.assertRaisesRegex(ValueError, "internal QA"):
                self.check()
            del self.frame[layer]
        for field, value in (("text", "Отладка"), ("text", "<b>Debug</b>"), ("text", "DEBUG: ON"),
                             ("path", "Root/DebugPanel(Clone)#-123:42/Label")):
            self.frame["Root/Home/Play"].update(text="Play")
            self.frame["Root/Home/Play"][field] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "internal QA"):
                self.check()

    def test_overlay_must_replace_both_files(self):
        overlay = self.root / "overlay"
        overlay.mkdir()
        digest = self.prepare()
        (overlay / self.side.name).write_bytes(self.side.read_bytes())
        with self.assertRaises(FileNotFoundError):
            verify(self.index, digest, self.root, None, overlay, player_revision=SHA)
        new = overlay / self.pic.name
        new.write_bytes(self.pic.read_bytes())
        self.assertEqual(verify(self.index, digest, self.root, None, overlay, player_revision=SHA), [new.resolve()])

    def test_inconsistent_index_and_incomplete_frame(self):
        for field, value in (("size", [101,120]), ("revision", "b"*40)):
            self.item[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check()
            del self.item[field]
        self.item["frame"] = self.frame["frame"] = 25
        with self.assertRaisesRegex(ValueError, "render frame"):
            self.check()

    def test_classify_all_preserves_evidence_and_separates_internal(self):
        self.prepare()
        entries = {self.pic.name:self.item}
        for name in ("debug", "menu"):
            frame = dict(self.frame, state=name)
            if name == "menu":
                frame["Root/Debug/Tools"] = dict(ink=[1, 1, 3, 3])
            raw = json.dumps(frame).encode()
            (self.root / (name + ".json")).write_bytes(raw)
            (self.root / (name + ".png")).write_bytes(self.pic.read_bytes())
            entries[name + ".png"] = dict(self.item, state=name, measurements_sha256=hashlib.sha256(raw).hexdigest())
        self.index.write_text(json.dumps(entries))
        digest = hashlib.sha256(self.index.read_bytes()).hexdigest()
        result = classify(self.index,digest,self.root,SHA)
        self.assertEqual(result,dict(count=3,technical=["debug.png","menu.png"],candidates=["home.png"],
                                     diagnostic_only=True,revision=SHA))
        with self.assertRaisesRegex(ValueError,"internal QA"):
            verify(self.index,digest,self.root,["menu.png"],player_revision=SHA)
        (self.root / "debug.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"stale measurement"):
            classify(self.index,digest,self.root,SHA)

    def test_no_fallback_or_unmeasured_capture(self):
        digest = self.prepare()
        with self.assertRaisesRegex(ValueError, "paired index"):
            verify(self.index, digest, self.root, None)
        self.side.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "stale measurement"):
            verify(self.index, digest, self.root, None, player_revision=SHA)
        self.frame["Root/Home/Play"]["ink"] = []
        with self.assertRaisesRegex(ValueError, "missing measured"):
            self.check()

    def test_wrong_profile_hash_revision_or_state(self):
        for key, bad in (("state","debug"), ("revision","b"*40), ("profile","tablet"), ("pngSha256","0"*64),
                         ("frame",123)):
            prior = self.frame.copy()
            self.frame[key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check()
            self.frame = prior
        self.frame.update(frame=123, pngSha256=self.item["sha256"])
        self.item["frame"] = 123
        self.assertEqual(self.check(), [self.pic.resolve()])
        self.item["exclude_paths"] = ["Root/Home"]
        with self.assertRaisesRegex(ValueError, "internal QA"):
            self.check()

    def test_mislabeled_dimensions_and_invalid_file(self):
        self.frame["size"] = [101, 120]
        with self.assertRaisesRegex(ValueError, "dimensions"):
            self.check()
        self.pic.write_bytes(b"fake image")
        self.item["sha256"] = hashlib.sha256(self.pic.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "invalid GameView"):
            self.check()

    def test_older_indexes_never_satisfy_a_player_check(self):
        self.index.write_text(json.dumps({self.pic.name: self.item["sha256"]}))
        digest = hashlib.sha256(self.index.read_bytes()).hexdigest()
        self.assertEqual(verify(self.index, digest, self.root, None), [self.pic.resolve()])
        with self.assertRaisesRegex(ValueError, "paired index"):
            verify(self.index, digest, self.root, None, player_revision=SHA)


if __name__ == "__main__":
    unittest.main()
