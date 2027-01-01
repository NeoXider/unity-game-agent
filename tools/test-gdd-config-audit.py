import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest


api = runpy.run_path(str(Path(__file__).with_name("gdd-config-audit.py")))


@unittest.skipUnless(importlib.util.find_spec("yaml"), "requires optional PyYAML reader")
class GddConfigAuditTests(unittest.TestCase):
    def test_separates_nested_level_data_from_actual_source_references(self):
        config = {
            "levels": "[2,4,6]",
            "level_models": '[{"experience":4},{"experience":10}]',
            "ads_config": {"ad_places": {"daily": "fixture"}}
        }
        asset = "%YAML 1.1\n--- !u!114 &11400000\nMonoBehaviour:\n  defaultConfig: |-\n    "
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "Assets/Resources/RemoteConfigSettings.asset"
            path.parent.mkdir(parents=True)
            path.write_text(asset + json.dumps(config) + "\n", encoding="utf-8")
            scripts = root / "Assets/Scripts/Core"
            scripts.mkdir(parents=True)
            (scripts / "Прогресс.cs").write_text('Read("level_models");\n', encoding="utf-8")
            (scripts / "notes.md").write_text('"levels" appears in the config.\n', encoding="utf-8")
            git = ["git", "-C", str(root), "-c", "user.name=Fixture",
                   "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                   "-c", "core.autocrlf=false"]
            subprocess.check_call(git + ["init", "-q"])
            subprocess.check_call(git + ["add", "."])
            subprocess.check_call(git + ["commit", "-qm", "Fixture"])
            revision = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
            keys = api["audit"](root, revision, path.relative_to(root).as_posix(), list(config),
                                ["Assets/Scripts"])["keys"]
        self.assertEqual(keys["levels"]["shape"],
                         dict(stored_as="str", parsed_as="list", items=3, first=2, last=6))
        self.assertEqual(keys["levels"]["literal_references"], [])
        self.assertEqual(keys["level_models"]["shape"]["items"], 2)
        self.assertEqual(keys["level_models"]["literal_references"], ["Assets/Scripts/Core/Прогресс.cs"])
        self.assertEqual(keys["ads_config"]["shape"]["collection_sizes"], {"ad_places": 1})


if __name__ == "__main__":
    unittest.main()
