"""Run with python -B tools/test-android-launcher-preflight.py. Uses only temporary test exports."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image


spec = importlib.util.spec_from_file_location("preflight", Path(__file__).with_name("android-launcher-preflight.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
SIZES = dict(ldpi=36, mdpi=48, hdpi=72, xhdpi=96, xxhdpi=144, xxxhdpi=192)


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())


def square(px, color="blue"):
    out = io.BytesIO()
    Image.new("RGBA", (px, px), color).save(out, "PNG")
    return out.getvalue()


def snapshot(root):
    return {p.relative_to(root): hashlib.sha256(p.read_bytes()).digest()
            for p in root.rglob("*") if p.is_file()}


def export_fixture(root, project, package, icons=None):
    put(root / "gradle.properties", f"unity.projectPath={project.as_posix()}\nunity.applicationId={package}\n")
    put(root / "settings.gradle", "include ':launcher'\ninclude ':unityLibrary'\n")
    put(root / "unityLibrary/build.gradle", "apply plugin: 'com.android.library'\n")
    put(root / "launcher/build.gradle", f'android {{\n    applicationId "{package}"\n}}\n')
    main = root / "launcher/src/main"
    ns = 'xmlns:android="http://schemas.android.com/apk/res/android"'
    put(main / "AndroidManifest.xml", f'<manifest {ns}><application android:icon="@mipmap/app_icon"/></manifest>')
    res = main / "res"
    put(res / tool.ADAPTIVE, f'<adaptive-icon {ns}>'
        '<background android:drawable="@mipmap/ic_launcher_background"/>'
        '<foreground android:drawable="@mipmap/ic_launcher_foreground"/></adaptive-icon>')
    for d, px in SIZES.items():
        for layer in ("background", "foreground"):
            src = (icons or project / "Assets/Launcher") / f"{layer}_{px * 9 // 4}.png"
            put(res / f"mipmap-{d}/ic_launcher_{layer}.png", src.read_bytes())
    return res


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "Game project"
        self.export = self.root / "job" / "android-export"
        self.icons = self.project / "Assets/Launcher"
        settings = ("  applicationIdentifier:\n    Android: example.app\n  m_BuildTargetPlatformIcons:\n"
                    "  - m_BuildTarget: Android\n    m_Icons:\n")
        for px in reversed(SIZES.values()):
            for kind, size, names in ((0, px, ("legacy",)), (2, px * 9 // 4, ("background", "foreground"))):
                settings += "    - m_Textures:\n"
                for index, name in enumerate(names):
                    guid = f"{size * 10 + index:032x}"
                    put(self.icons / f"{name}_{size}.png", square(size, ("blue", "yellow")[index]))
                    put(self.icons / f"{name}_{size}.png.meta", f"guid: {guid}\n")
                    settings += "      - {fileID: 2800000, guid: " + guid + ", type: 3}\n"
                settings += f"      m_Width: {size}\n      m_Height: {size}\n      m_Kind: {kind}\n"
        put(self.project / "ProjectSettings/ProjectSettings.asset", settings)
        self.res = export_fixture(self.export, self.project, "example.app")
        self.args = ["--project", str(self.project), "--export", str(self.export), "--icons", "Assets/Launcher"]

    def icon(self, density):
        return self.res / f"mipmap-{density}/app_icon.png"

    def run_tool(self, ok, *, apply=True, args=None):
        output = io.StringIO()
        with redirect_stdout(output):
            code = tool.main((args or self.args) + (["--apply"] if apply else []))
        report = json.loads(output.getvalue())
        self.assertEqual((code, report["pass"]), (0 if ok else 1, ok), report)
        return report

    def reject(self, reason, args=None):
        before = snapshot(self.root)
        report = self.run_tool(False, args=args)
        self.assertIn(reason, report["error"])
        self.assertEqual(snapshot(self.root), before)

    def test_check_apply_verify_and_repeat(self):
        put(self.icon("mdpi"), square(96, "orange"))
        stock = tool.png(self.icon("mdpi"))[0]["rgba_sha256"]
        table = tool.launcher_pixels.__globals__
        with patch.dict(table, UNITY_DEFAULT_ICONS={stock}):
            before = snapshot(self.root)
            result = self.run_tool(False, apply=False)
            self.assertEqual(snapshot(self.root), before)
            self.assertEqual([r["status"] for r in result["densities"]], ["missing", "stock_unity"] + ["missing"] * 4)
            self.assertEqual(result["densities"][0]["expected_px"], 36)
            self.assertEqual(self.run_tool(True)["changed"], list(SIZES))
            after = snapshot(self.root)
            self.assertEqual({name for name in after if before.get(name) != after[name]},
                             {self.icon(d).relative_to(self.root) for d in SIZES})
            for d, px in SIZES.items():
                self.assertEqual(self.icon(d).read_bytes(), (self.icons / f"legacy_{px}.png").read_bytes())
            self.run_tool(True, apply=False)
            with patch.object(tool, "install", side_effect=AssertionError("not idempotent")):
                self.run_tool(True)

    def test_custom_legacy_conflict_cancels_all_writes(self):
        put(self.icon("xxxhdpi"), square(192, "red"))
        self.reject("custom launcher")
        put(self.icon("mdpi"), square(512))
        result = self.run_tool(False, apply=False, args=self.args[:-2])
        self.assertEqual(result["densities"][1]["status"], "custom_mismatch")

    def test_apply_requires_project_sources(self):
        self.reject("--apply requires --icons", self.args[:-2])
        self.reject("inside this project", self.args[:-1] + [str(self.root)])
        self.reject("unsafe path", self.args[:-1] + ["Assets/Launcher/../Launcher"])
        put(self.icons / "legacy_192.png.meta", "guid: " + "a" * 32)
        self.reject("assigned Android legacy")

    def test_bad_source_cannot_partially_replace(self):
        for bad in (square(96), square(192, (0, 0, 0, 0)), b"not a PNG"):
            put(self.icons / "legacy_192.png", bad)
            before = snapshot(self.root)
            self.run_tool(False)
            self.assertEqual(snapshot(self.root), before)

    def test_bad_adaptive_reference_or_qualifier(self):
        put(self.res / "mipmap-xxxhdpi/ic_launcher_foreground.png", square(36))
        self.reject("adaptive layer")
        put(self.res / "mipmap-hdpi-v4/app_icon.webp", b"alternate")
        self.reject("unexpected launcher resource")
        put(self.res / tool.ADAPTIVE, "<adaptive-icon/>")
        self.reject("adaptive launcher references")

    def test_foreign_adaptive_layers_block_inspection_and_copy(self):
        for density, px in SIZES.items():
            for layer in ("background", "foreground"):
                put(self.icon(density).parent / f"ic_launcher_{layer}.png", square(px * 9 // 4, "red"))
        self.assertIn("adaptive layer differs", self.run_tool(False, apply=False)["error"])
        self.reject("adaptive layer differs")

    def test_last_foreground_and_project_assignment_checked(self):
        put(self.icon("xxxhdpi").parent / "ic_launcher_foreground.png", square(432, "blue"))
        self.reject("adaptive layer differs")
        put(self.icons / "foreground_432.png.meta", "guid: " + "f" * 32)
        self.reject("assigned Android adaptive")

    def test_property_duplicates_and_ambiguous_syntax(self):
        props = self.export / "gradle.properties"
        original = props.read_text(encoding="utf-8")
        for line in ("unity.applicationId = another.game", "\tunity.applicationId:example.app",
                     " unity.projectPath other", "unity.projectPath\f=\tother"):
            with self.subTest(line=line):
                put(props, original + line + "\n")
                self.reject("duplicate unity.")
        for line in (r"unity\.applicationId=other", "unity.applica\\\ntionId=other"):
            put(props, original + line + "\n")
            self.reject("unsupported escaped key or continuation")
        put(props, "#unity.applicationId=ignored\n!comment\n" + original.replace("=", " : "))
        self.run_tool(True)

    def test_read_only_last_slot_blocks_before_writes(self):
        path = self.icon("xxxhdpi")
        put(path, square(96, "orange"))
        digest = tool.png(path)[0]["rgba_sha256"]
        path.chmod(stat.S_IREAD)
        self.addCleanup(path.chmod, stat.S_IREAD | stat.S_IWRITE)
        with patch.dict(tool.launcher_pixels.__globals__, UNITY_DEFAULT_ICONS={digest}), \
                patch.object(tool, "install", side_effect=AssertionError("unexpected write")):
            self.reject("read-only launcher target")

    def test_late_failure_restores_stock_and_removes_created_files(self):
        path = self.icon("mdpi")
        put(path, square(96, "orange"))
        digest = tool.png(path)[0]["rgba_sha256"]
        before = snapshot(self.root)
        link = os.link

        def fail_last(source, target):
            if target == self.icon("xxxhdpi"):
                raise PermissionError("late write failure")
            link(source, target)

        with patch.dict(tool.launcher_pixels.__globals__, UNITY_DEFAULT_ICONS={digest}), \
                patch.object(os, "link", side_effect=fail_last):
            report = self.run_tool(False)
        self.assertIn("late write failure", report["error"])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["rollback_errors"], [])
        self.assertEqual(before, snapshot(self.root))

    def test_rollback_preserves_new_custom_artwork(self):
        link = os.link

        def intervene(source, target):
            if target == self.icon("mdpi"):
                put(self.icon("ldpi"), b"new owner")
                raise PermissionError("write interrupted")
            link(source, target)

        with patch.object(os, "link", side_effect=intervene):
            report = self.run_tool(False)
        self.assertEqual(report["changed"], ["ldpi"])
        self.assertIn("refusing rollback", report["rollback_errors"][0])
        self.assertEqual(self.icon("ldpi").read_bytes(), b"new owner")

    def test_foreign_or_built_export(self):
        props = self.export / "gradle.properties"
        original = props.read_text(encoding="utf-8")
        put(props, original.replace("Game project", "Other project"))
        self.reject("unity.projectPath")
        put(props, original.replace("example.app", "other.id"))
        self.reject("application IDs")
        put(props, original)
        (self.export / "launcher/build").mkdir()
        self.reject("before Gradle")
        (self.export.parent / ".git").mkdir()
        self.reject("source tree")

    def test_export_inside_project_is_never_an_output(self):
        inside = self.project / "Assets/Build"
        export_fixture(inside, self.project, "example.app")
        args = self.args.copy()
        args[3] = str(inside)
        self.reject("separate disposable export", args)

    def test_nested_source_tree_cancels_all_writes(self):
        put(self.icon("xxxhdpi").parent / ".git", "gitdir: checkout")
        self.reject("source tree")

    def test_hardlinked_input_and_output(self):
        os.link(self.icons / "legacy_36.png", self.icon("ldpi"))
        self.reject("single-link")
        self.icon("ldpi").unlink()
        external = self.root / "other.png"
        put(external, square(36))
        os.link(external, self.icon("ldpi"))
        self.reject("single-link")

    def test_directory_link_in_source_and_export(self):
        def link(target, alias):
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(target), str(alias))
            else:
                alias.symlink_to(target, target_is_directory=True)

        link(self.icons, self.project / "Assets/alias")
        self.reject("link or reparse", self.args[:-1] + ["Assets/alias"])
        folder = self.icon("ldpi").parent
        moved = folder.rename(self.root / "external")
        link(moved, folder)
        self.reject("link or reparse")

    def test_file_appearing_or_changed_during_install_survives(self):
        path = self.icon("mdpi")
        put(path, b"other")
        with self.assertRaises(FileExistsError):
            tool.install(path, None, b"new")
        with self.assertRaisesRegex(ValueError, "changed"):
            tool.install(path, b"stock", b"new")
        self.assertEqual(path.read_bytes(), b"other")

    @unittest.skipUnless(os.environ.get("LAUNCHER_SAMPLE_PROJECT") and os.environ.get("LAUNCHER_SAMPLE_FALLBACK"),
                         "optional recorded Unity 6 PNG and project")
    def test_recorded_unity_fallback(self):
        project = Path(os.environ["LAUNCHER_SAMPLE_PROJECT"]).resolve()
        fallback = Path(os.environ["LAUNCHER_SAMPLE_FALLBACK"])
        relative = os.environ["LAUNCHER_SAMPLE_ICONS"]
        icons = (project / relative).resolve(strict=True)
        self.assertIn((project / "Assets").resolve(strict=True), icons.parents)
        before = snapshot(icons)
        export = self.root / "sample"
        res = export_fixture(export, project, os.environ["LAUNCHER_SAMPLE_PACKAGE"], icons)
        put(res / "mipmap-mdpi/app_icon.png", fallback.read_bytes())
        args = ["--project", str(project), "--export", str(export), "--icons", relative]
        bad = self.run_tool(False, apply=False, args=args)
        self.assertEqual(bad["densities"][1]["status"], "stock_unity")
        self.assertEqual(bad["densities"][1]["width"], 96)
        fixed = self.run_tool(True, args=args)
        self.assertEqual(fixed["changed"], list(SIZES))
        good = self.run_tool(True, apply=False, args=args)
        self.assertEqual([row["width"] for row in good["densities"]], list(SIZES.values()))
        for density, px in SIZES.items():
            self.assertEqual((res / f"mipmap-{density}/app_icon.png").read_bytes(),
                             (icons / f"legacy_{px}.png").read_bytes())
        self.assertEqual(snapshot(icons), before)


if __name__ == "__main__":
    unittest.main()
