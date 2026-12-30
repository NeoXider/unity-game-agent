"""Synthetic producer-index fixtures. No project, device or capture scripts required."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image


api = runpy.run_path(str(Path(__file__).with_name("verified-preview.py")))
SHA, PROFILE = "a"*40, "gameview-80x120-en"
KEY = PROFILE + "/home"
NAME = KEY + ".png"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.index = self.root / "source-index.json"
        self.pic = self.root / NAME
        self.pic.parent.mkdir()
        self.plan = dict(revision=SHA, frames={})
        identity = dict(state="home", profile=PROFILE, revision=SHA, width=80, height=120, frame=12)
        node = dict(path="/Root#0/Play#1", id="2:3", name="Play", visible=True, txt="Play",
                    rect=[10, 5, 65, 30], error=None)
        self.frame = dict(identity, screen="home", scope="/Root#0", top="/Root#0", active=True,
                          condition=True, complete=True, errors=[], nodeCount=1, nodes=[node])
        ray = dict(x=14, y=12, top=node["path"], handler=node["path"], own=True)
        self.actions = dict(identity, action_hits={"play": node["rect"]}, action_visuals={"play": node["rect"]},
                            probes=[dict(id="play", path=node["path"], enabled=True, parts=[], rays=[ray])])

    def prepare(self, key=KEY, **entry):
        path = self.root / (key + ".png")
        Image.new("RGB", (80, 120), "navy").save(path)
        side, controls = path.with_suffix(".json"), path.with_suffix(".actions.json")
        side.write_text(json.dumps(self.frame), encoding="utf-8-sig")
        controls.write_text(json.dumps(self.actions))
        self.plan["frames"][key] = dict(session="main", frame=12, sha256=digest(path),
                                        measurements=digest(side), actions=digest(controls), probes=1)
        self.plan["frames"][key].update(entry)
        self.index.write_text(json.dumps(self.plan))
        return digest(self.index)

    def verify(self, pinned, names=None, **options):
        return api["verify"](self.index, pinned, self.root, names, player_revision=SHA, source_index=True, **options)

    def cli(self, pinned, expected, *args):
        argv = ["verified-preview.py", str(self.index), str(self.root), "--index-sha256", pinned,
                "--source-index", "--player-revision", SHA, *args]
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), patch.object(sys, "argv", argv):
            code = api["main"]()
        self.assertEqual(code, expected, stream.getvalue())
        return stream.getvalue()

    def test_explicit_mode_and_full_relative_name(self):
        pinned = self.prepare()
        report = json.loads(self.cli(pinned, 0, "--frames", NAME))
        self.assertEqual(report, dict(count=1, selected=[str(self.pic)]))
        for names in (["home.png"], [KEY], [NAME, NAME], ["../"+NAME], ["HOME.PNG"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.verify(pinned, names)
        with self.assertRaises(ValueError):
            api["verify"](self.index, pinned, self.root, [NAME], player_revision=SHA)
        with self.assertRaises(ValueError):
            api["verify"](self.index, pinned, self.root, [NAME], source_index=True)
        with self.assertRaises(ValueError):
            self.verify(pinned, corrections=self.root)

    def test_classification_separates_internal_but_never_skips_stale(self):
        self.prepare()
        self.frame["state"] = self.actions["state"] = "menu"
        self.frame["nodes"][0]["txt"] = "<b>Отладка</b>"
        other = PROFILE + "/menu"
        pinned = self.prepare(other)
        report = json.loads(self.cli(pinned, 1, "--classify"))
        self.assertEqual(report, dict(count=2, diagnostic_only=True, revision=SHA,
                                      technical=[other+".png"], candidates=[NAME]))
        self.assertEqual(self.verify(pinned, [NAME]), [self.pic])
        with self.assertRaises(api["InternalCapture"]):
            self.verify(pinned, [other+".png"])
        (self.root / (other+".actions.json")).write_text("{}")
        self.assertIn("stale", self.cli(pinned, 2, "--classify"))

    def test_all_three_files_and_index_are_pinned(self):
        for path in (self.index, self.pic, self.pic.with_suffix(".json"), self.pic.with_suffix(".actions.json")):
            pinned = self.prepare()
            path.write_bytes(path.read_bytes()+b" ")
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "stale"):
                self.verify(pinned)

    def test_reject_incomplete_index_even_when_requesting_valid_row(self):
        self.prepare()
        for bad in (PROFILE + "/other", PROFILE + "/../escape", "../home", "C:/bad", PROFILE + "/home.png"):
            item = dict(self.plan["frames"][KEY])
            if bad.endswith("other"):
                del item["actions"]
            self.plan["frames"][bad] = item
            self.index.write_text(json.dumps(self.plan))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.verify(digest(self.index), [NAME])
            del self.plan["frames"][bad]

    def test_reject_mixed_actions_and_measurements_even_after_rehash(self):
        for row in (self.actions, self.frame):
            for field, value in (("state", "shop"), ("profile", "other"), ("revision", "b"*40),
                                 ("width", 81), ("height", 121), ("frame", 13), ("frame", True)):
                previous = row[field]
                row[field] = value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    self.verify(self.prepare())
                row[field] = previous

    def test_png_dimensions_must_match_actual_observation(self):
        self.prepare()
        Image.new("RGB", (80, 119)).save(self.pic)
        self.plan["frames"][KEY]["sha256"] = digest(self.pic)
        self.index.write_text(json.dumps(self.plan))
        with self.assertRaisesRegex(ValueError, "dimensions"):
            self.verify(digest(self.index))

    def test_explicit_session_must_match_both_exports_and_index(self):
        self.frame["session"] = self.actions["session"] = "main"
        self.assertEqual(self.verify(self.prepare()), [self.pic])
        for row in (self.actions, self.frame, self.plan):
            row["session"] = "retry"
            with self.assertRaisesRegex(ValueError, "session"):
                self.verify(self.prepare())
            row["session"] = "main"
        with self.assertRaisesRegex(ValueError, "session"):
            self.verify(self.prepare(session="retry"))

    def test_checked_count_cannot_exceed_enabled_rays_inside_hits(self):
        probe = self.actions["probes"][0]
        ray = probe["rays"][0]
        probe["rays"] = [dict(ray, x=10, y=5), dict(ray, x=65, y=30), dict(ray, x=9.9)]
        self.actions["probes"].append(dict(probe, enabled=False))
        for checked in (0, 1, 2):
            self.assertEqual(self.verify(self.prepare(probes=checked)), [self.pic])
        with self.assertRaisesRegex(ValueError, "rays"):
            self.verify(self.prepare(probes=3))
        probe["rays"] = []
        with self.assertRaisesRegex(ValueError, "rays"):
            self.verify(self.prepare())
        probe["rays"] = [dict(ray, x=True)]
        with self.assertRaisesRegex(ValueError, "ray"):
            self.verify(self.prepare())

    def test_path_exclusions_cover_nodes_and_action_parts(self):
        self.actions["probes"][0]["parts"] = [dict(name="panel", path="/Overlay/Custom/Item#2")]
        for pattern in ("/Root#0/Play#1", "/Overlay/Custom", "/Overlay/Custom/Item#2"):
            with self.subTest(pattern=pattern), self.assertRaises(api["InternalCapture"]):
                self.verify(self.prepare(exclude_paths=[pattern]))
        self.assertEqual(self.verify(self.prepare(exclude_paths=["/Overlay/Custom2"])), [self.pic])
        with self.assertRaisesRegex(ValueError, "control paths"):
            self.verify(self.prepare(exclude_paths="bad"))

    def test_incomplete_or_unmeasured_tree_is_invalid(self):
        node = self.frame["nodes"][0]
        for row, field, value in ((self.frame, "condition", False), (self.frame, "active", False),
                                  (self.frame, "complete", False), (self.frame, "errors", ["stale"]),
                                  (self.frame, "nodeCount", True), (self.frame, "nodeCount", 2),
                                  (self.frame, "nodes", []), (node, "visible", False), (node, "rect", []),
                                  (node, "error", "clipped"), (self.actions, "probes", [])):
            previous = row[field]
            row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify(self.prepare())
            row[field] = previous

    def test_control_paths_text_names_and_screen_share_filter(self):
        node = self.frame["nodes"][0]
        probe = self.actions["probes"][0]
        for row, field, value in ((node, "name", "DebugBtn"), (node, "path", "Root/QA Tools#4/Title"),
                                  (node, "txt", "Отладка"), (self.frame, "screen", "CheatMenu(Clone)"),
                                  (probe, "path", "/Root/DevConsole#1"), (probe, "parts", [{"name": "Debug"}]),
                                  (probe, "parts", [{"path": "/Root/Debug/Title"}]),
                                  (probe, "rays", [{"x": 20, "y": 17, "handler": "/Root/DebugMenu/Button"}]),
                                  (self.actions, "action_hits", {"play": node["rect"], "debug-action": [0, 0, 1, 1]})):
            previous = row[field]
            row[field] = value
            with self.subTest(field=field), self.assertRaises(api["InternalCapture"]):
                self.verify(self.prepare())
            row[field] = previous

    def test_exact_hard_links_allowed_but_directory_redirection_refused(self):
        pinned = self.prepare()
        for source in self.pic.parent.iterdir():
            os.link(source, self.root / source.name)
        self.assertEqual(self.verify(pinned), [self.pic])
        other = self.pic.parent.rename(self.root / "moved")
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(other), str(self.pic.parent))
        else:
            self.pic.parent.symlink_to(other, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "linked source"):
            self.verify(pinned)


if __name__ == "__main__":
    unittest.main()
