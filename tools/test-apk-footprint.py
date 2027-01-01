"""Targeted fixtures. No Android tools, Unity launch or project changes."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile


api = runpy.run_path(str(Path(__file__).with_name("apk-footprint.py")))
GUID = "a" * 32
OTHER = "b" * 32


class FootprintTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        settings = self.root / "ProjectSettings/ProjectSettings.asset"
        settings.parent.mkdir()
        settings.write_text("  applicationIdentifier:\n    Android: com.example.game\n")
        self.meta = self.root / "Assets/UI/menu title.png.meta"
        self.meta.parent.mkdir(parents=True)
        self.meta.write_text(f"fileFormatVersion: 2\nguid: {GUID}\n")
        self.meta.with_suffix("").write_bytes(b"fixture")
        self.rev = self.commit()
        self.receipt = self.root / "checked.json"
        self.apk = self.root / "test.apk"
        self.pack()

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
                                        "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                        *args], cwd=self.root).decode().strip()

    def commit(self):
        self.git("add", "--", "Assets", "ProjectSettings")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def pack(self, abis=("arm64-v8a", "armeabi-v7a"), extra=b""):
        with zipfile.ZipFile(self.apk, "w") as out:
            out.writestr("AndroidManifest.xml", b"fixture")
            # A marker for this parser only. The real CLI consumes a verified receipt.
            out.writestr("META-INF/TEST.SF", b"fixture")
            for abi in abis:
                out.writestr("lib/" + abi + "/libexample.so", b"lib")
            out.writestr("assets/bin/Data/" + GUID, b"data" + extra)
            out.writestr("assets/bin/Data/" + GUID + ".resS", b"stream")
            out.writestr("assets/bin/Data/" + OTHER, b"unknown")
            out.writestr("assets/bin/Data/other", b"other")
            out.writestr("classes.dex", b"abc")
        raw = self.apk.read_bytes()
        attrs = dict(abis=abis, package="com.example.game", signing="signed", bytes=len(raw),
                     sha256=hashlib.sha256(raw).hexdigest())
        self.attrs = dict(attrs, **{"pass": True})
        self.receipt.write_text(json.dumps(self.attrs))

    def measure(self, rev=None):
        return api["inventory"](self.apk, self.receipt, self.root, rev or self.rev, 10)[0]

    def test_commit_map_preserves_unresolved_names_and_totals(self):
        self.meta.write_text("guid: " + OTHER)
        report = self.measure()
        self.assertEqual(sum(report["compressed_bytes"].values()), self.apk.stat().st_size)
        first, second = report["top_containers"]
        self.assertEqual(first["asset"], "Assets/UI/menu title.png")
        self.assertEqual((first["entries"], first["packed"], first["raw"]), (2, 10, 10))
        self.assertIsNone(second["asset"])
        self.assertEqual(report["above_target_bytes"], 0)

    def test_texture_layout_comes_from_primary_container_and_reports_parse_errors(self):
        requests = []
        textures = [dict(name="Menu", format="RGBA32", width=2048, height=683, payload_bytes=5595136)]

        def read_metadata(raw):
            requests.append(raw)
            if raw == b"unknown":
                raise ValueError("fixture cannot decode this object layout")
            return textures

        report, _ = api["inventory"](self.apk, self.receipt, self.root, self.rev, 2,
                                     texture_reader=read_metadata)
        first, second = report["top_containers"]
        self.assertEqual(requests, [b"data", b"unknown"])
        self.assertEqual(first["texture_layout"], dict(status="read", textures=textures))
        self.assertEqual(second["texture_layout"]["status"], "unsupported-object-container")
        self.assertEqual(sum(report["compressed_bytes"].values()), self.apk.stat().st_size)
        self.assertNotIn("texture_layout", self.measure()["top_containers"][0])

    def test_texture_metadata_respects_decoding_budget(self):
        with zipfile.ZipFile(self.apk) as archive, patch.dict(
                api["texture_layout"].__globals__, TEXTURE_SCAN_BYTES=4):
            layouts = api["texture_layout"](archive, [GUID, OTHER, "c" * 32], lambda raw: [])
        self.assertEqual(layouts[GUID], dict(status="read", textures=[]))
        self.assertEqual(layouts[OTHER]["status"], "read-budget-exceeded")
        self.assertEqual(layouts["c" * 32]["status"], "no-object-container")

    def test_same_abis_only_and_component_deltas_reconcile(self):
        previous = self.measure()
        self.pack(extra=b"larger")
        delta = api["compare"](self.measure(), previous)
        self.assertEqual(delta["delta_bytes"], 6)
        self.assertEqual(sum(delta["by_group"].values()), 6)
        for different in (dict(previous, package="com.example.other"), dict(previous, abis=["arm64-v8a"])):
            with self.assertRaisesRegex(ValueError, "identical ABI"):
                api["compare"](self.measure(), different)

    def test_reject_bad_receipts_wrong_commit_and_changed_bytes(self):
        for diff in ({"pass": False}, {"signing":"unsigned"}, {"package":"com.example.wrong"},
                     {"abis":["arm64-v8a"]}, {"bytes":0}, {"sha256":"4"*64}):
            self.receipt.write_text(json.dumps(dict(self.attrs, **diff)))
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                self.measure()
        self.receipt.write_text(json.dumps(self.attrs))
        with self.assertRaisesRegex(ValueError, "full source"):
            self.measure("HEAD")
        with self.apk.open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError, "receipt"):
            self.measure()

    def test_orphan_folder_and_editor_metadata_are_not_player_files(self):
        source = self.meta.with_suffix("")
        source.unlink()
        orphan = self.measure(self.commit())
        first = orphan["top_containers"][0]
        self.assertIsNone(first["asset"])
        self.assertEqual(first["mapping"], "missing-or-non-file")
        source.mkdir()
        (source / "child").write_text("folder")
        self.assertIsNone(self.measure(self.commit())["top_containers"][0]["asset"])
        editor = self.root / "Assets/Editor"
        editor.mkdir()
        (editor / "art.png").write_bytes(b"fixture")
        self.meta.rename(editor / "art.png.meta")
        item = self.measure(self.commit())["top_containers"][0]
        self.assertIsNone(item["asset"])
        self.assertEqual(item["mapping"], "editor-only")

    def test_no_fact_claim_for_unbound_receipt_or_invalid_abi(self):
        self.assertEqual(self.measure()["source_binding"], "inferred-from-supplied-commit")
        self.receipt.write_text(json.dumps(dict(self.attrs, revision=self.rev)))
        self.assertEqual(self.measure()["source_binding"], "declared-in-receipt")
        self.receipt.write_text(json.dumps(dict(self.attrs, revision="4"*40)))
        with self.assertRaisesRegex(ValueError, "different source"):
            self.measure()
        self.receipt.write_text(json.dumps(self.attrs))
        with self.assertRaisesRegex(ValueError, "source commit"):
            self.measure(self.git("rev-parse", "HEAD^{tree}"))
        self.receipt.write_text(json.dumps(dict(self.attrs, abis=dict.fromkeys(self.attrs["abis"], False))))
        with self.assertRaisesRegex(ValueError, "ABI"):
            self.measure()
        for name in ("fake-abi", "X86"):
            self.pack((name,))
            with self.assertRaisesRegex(ValueError, "ABI"):
                self.measure()

    def test_duplicate_committed_guids_stop_attribution(self):
        self.meta.with_name("duplicate.meta").write_text("guid: " + GUID + "\n")
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.measure(self.commit())


if __name__ == "__main__":
    unittest.main()
