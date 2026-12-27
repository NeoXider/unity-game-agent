import json
from pathlib import Path
import runpy
import tempfile
import unittest

tool = runpy.run_path(str(Path(__file__).with_name("pack-review.py")))
convert = tool["convert"]


class PackingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "source.json"
        self.dst = self.root / "gameview-review.json"
        self.obj = dict(revision="1a"*20, states=[dict(id="home")],
                        profiles={"phone": dict(locale="en", size=[1080, 1920])},
                        captures=[dict(state="home", profile="phone", note="Проверка", icons={
                            f"/Canvas/Safe/Figure{i}": dict(slot=[1.23456789012345, 0, 12, 9], mask="layers/1.png")
                            for i in range(24)})])
        self.src.write_text(json.dumps(self.obj, indent=2), encoding="utf-8")

    def test_roundtrip_keeps_scope_names_and_precision(self):
        original = self.src.read_bytes()
        report = convert(self.src, self.dst)
        self.assertLess(report["after"], report["before"])
        self.assertEqual(self.src.read_bytes(), original)
        compressed = json.loads(self.dst.read_bytes())
        self.assertEqual(compressed["pathPrefix"], "/Canvas/Safe/")
        expanded = self.root / "expanded.json"
        self.assertEqual(report["plan"], convert(self.dst, expanded, expand=True)["plan"])
        self.assertEqual(self.obj, json.loads(expanded.read_bytes()))
        self.assertEqual(self.obj, tool["ui"]["restore_icon_paths"](compressed))

    def test_no_overwrites_or_moved_references(self):
        with self.assertRaises(FileExistsError):
            convert(self.src, self.src)
        with self.assertRaises(ValueError):
            convert(self.src, self.root / "other" / "gameview-review.json")
        convert(self.src, self.dst)
        with self.assertRaises(ValueError):
            convert(self.dst, self.root / "twice.json")

    def test_bad_or_oversized_manifest_leaves_no_output(self):
        self.src.write_text('{"states":[],"states":[]}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            convert(self.src, self.dst)
        self.obj["captures"][0]["note"] = "x" * tool["MAX_BYTES"]
        self.src.write_text(json.dumps(self.obj))
        with self.assertRaisesRegex(ValueError, "over 4194304"):
            convert(self.src, self.dst)
        self.assertFalse(self.dst.exists())

    def test_rejects_silent_float_rounding(self):
        self.src.write_text(json.dumps(self.obj).replace("1.23456789012345", "1.234567890123456789012"))
        with self.assertRaisesRegex(ValueError, "precision"):
            convert(self.src, self.dst)
        self.assertFalse(self.dst.exists())

    def test_packed_hierarchy_preserves_named_control_aliases_and_explicit_roles(self):
        state = self.obj["states"][0]
        state.update(controls=["icon"], measure={"icons": ["wallet"]})
        row = self.obj["captures"][0]
        row["icons"].update(icon={"mask": "gift.png"}, wallet={"mask": "cash.png"})
        packed = tool["pack"](self.obj)
        self.assertIn("pathPrefix", packed)
        restored = tool["ui"]["restore_icon_paths"](packed)
        self.assertEqual(restored, self.obj)
        del packed["captures"][0]["icons"]["icon"]
        self.assertNotIn("icon", tool["ui"]["restore_icon_paths"](packed)["captures"][0]["icons"])

    def test_alias_collision_keeps_both_original_paths(self):
        self.obj["states"][0]["controls"] = ["icon"]
        row = self.obj["captures"][0]
        row["icons"].update({"icon": {"slot": 1}, "/Canvas/Safe/icon": {"slot": 2}})
        self.assertEqual(tool["pack"](self.obj), self.obj)

    def test_simple_icon_names_are_not_shortened(self):
        self.obj["captures"][0]["icons"] = {"hint": {}, "shuffle": {}}
        self.assertEqual(self.obj, tool["pack"](self.obj))


if __name__ == "__main__":
    unittest.main()
