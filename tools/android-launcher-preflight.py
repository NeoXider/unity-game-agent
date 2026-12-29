"""Check Unity 6's exported launcher PNGs before Gradle. See android-launcher-preflight.md."""
import argparse
import io
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
import tempfile
from xml.etree import ElementTree as ET
import zipfile


launcher_pixels = runpy.run_path(str(Path(__file__).with_name("apk-check.py")))["launcher_pixels"]
DENSITIES = {"ldpi": 36, "mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
ANDROID = "{http://schemas.android.com/apk/res/android}"
ADAPTIVE = "mipmap-anydpi-v26/app_icon.xml"
LAYERS = ("ic_launcher_background", "ic_launcher_foreground")


def safe(path, *, folder=False, missing=False):
    """Inspect every component before following it, including Windows junctions."""
    if ".." in path.parts or (os.name == "nt" and (
            path.drive.startswith("\\\\") or any(":" in p or p.endswith((" ", "."))
                                                  for p in path.parts[1:]))):
        raise ValueError(f"unsafe path: {path}")
    for p in (*reversed(path.parents), path):
        try:
            s = p.lstat()
        except FileNotFoundError:
            if missing and p == path:
                return False
            raise
        if stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"link or reparse point: {p}")
        if p != path or folder:
            if not stat.S_ISDIR(s.st_mode):
                raise ValueError(f"expected directory: {p}")
        elif not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
            raise ValueError(f"expected regular, single-link file: {p}")
    return True


def read(path):
    safe(path)
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError(f"oversized file: {path}")
    return path.read_bytes()


def text(path):
    return read(path).decode("utf-8-sig").replace("\r\n", "\n")


def png(path):
    data = read(path)
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"expected PNG: {path}")
    # Reuse the final APK's static raster validation and decoded Unity fingerprints.
    with zipfile.ZipFile(io.BytesIO(), "w") as archive:
        archive.writestr(path.name, data)
        return launcher_pixels(archive, path.name), data


def one(pattern, value, field):
    matches = re.findall(pattern, value, re.M)
    if len(matches) != 1:
        raise ValueError(f"missing or ambiguous {field}")
    return matches[0]


def unity_properties(props):
    """Accept literal Unity output. Count Java properties keys before validating their values."""
    values = {}
    required = ("unity.projectPath", "unity.applicationId")
    for line in re.split(r"[\r\n]", props):
        line = line.lstrip(" \t\f")
        if not line or line.startswith(("#", "!")):
            continue
        key, rest = re.fullmatch(r"([^ \t\f=:]*)(.*)", line).groups()
        if "\\" in key or line.endswith("\\"):
            raise ValueError("unsupported escaped key or continuation in gradle.properties")
        if key not in required:
            continue
        if key in values:
            raise ValueError(f"duplicate {key} in gradle.properties")
        rest = rest.lstrip(" \t\f")
        if rest.startswith(("=", ":")):
            rest = rest[1:].lstrip(" \t\f")
        if not rest or "\\" in rest:
            raise ValueError(f"expected literal {key} in gradle.properties")
        values[key] = rest
    for key in required:
        if key not in values:
            raise ValueError(f"missing {key} in gradle.properties")
    return values


def reject_source_tree(directory):
    if any(os.path.lexists(directory / name) for name in (".git", ".svn", ".hg", "ProjectSettings", "Assets")):
        raise ValueError(f"refusing source tree: {directory}")


def verify_export(project, export, apply):
    safe(project / "Assets", folder=True)
    safe(export, folder=True)
    project, export = project.resolve(), export.resolve()
    if project == export or project in export.parents or export in project.parents:
        raise ValueError("use a separate disposable export outside the Unity project")
    if apply:
        for directory in (export, *export.parents):
            reject_source_tree(directory)
        for name in (".gradle", "build", "launcher/build", "unityLibrary/build"):
            if os.path.lexists(export / name):
                raise ValueError("apply requires a fresh disposable export before Gradle")
    settings = text(project / "ProjectSettings/ProjectSettings.asset")
    ids = one(r"^  applicationIdentifier:\n((?:    .*\n)+)", settings, "applicationIdentifier")
    package = one(r"^    Android: ([\w.]+)$", ids, "project ID")
    props = unity_properties(text(export / "gradle.properties"))
    origin = props["unity.projectPath"]
    if not Path(origin).is_absolute() or Path(origin) != project:
        raise ValueError("unity.projectPath does not match --project")
    launcher = text(export / "launcher/build.gradle")
    declaration = one(r"^[ \t]*applicationId\b(.*)$", launcher, "launcher ID")
    app_id = one(r"""^\s*=?\s*["']([\w.]+)["']\s*$""", declaration, "launcher ID")
    if props["unity.applicationId"] != package or app_id != package:
        raise ValueError("project and export application IDs differ")
    safe(export / "settings.gradle")
    safe(export / "unityLibrary/build.gradle")
    main = export / "launcher/src/main"
    manifest = ET.fromstring(text(main / "AndroidManifest.xml"))
    apps = manifest.findall("application")
    if len(apps) != 1 or apps[0].get(ANDROID + "icon") != "@mipmap/app_icon":
        raise ValueError("expected @mipmap/app_icon in launcher manifest")
    res = main / "res"
    adaptive = ET.fromstring(text(res / ADAPTIVE))
    if apply:
        for directory in (export / "launcher", main.parent, main, res):
            reject_source_tree(directory)
    expected = {"background": "@mipmap/" + LAYERS[0], "foreground": "@mipmap/" + LAYERS[1]}
    if (adaptive.tag != "adaptive-icon" or len(adaptive) != 2 or
            {e.tag: e.get(ANDROID + "drawable") for e in adaptive} != expected):
        raise ValueError("unsupported adaptive launcher references")
    allowed = {ADAPTIVE} | {f"mipmap-{d}/{name}.png" for d in DENSITIES
                            for name in ("app_icon", *LAYERS)}
    for directory in res.iterdir():
        if not directory.name.lower().startswith("mipmap"):
            continue
        safe(directory, folder=True)
        if apply:
            reject_source_tree(directory)
        for file in directory.iterdir():
            if (file.name.lower().split(".")[0] in ("app_icon", *LAYERS)
                    and file.relative_to(res).as_posix() not in allowed):
                raise ValueError(f"unexpected launcher resource: {file}")
    return settings, package, res


def sources(project, icons, settings):
    directory = project / icons
    if project / "Assets" not in directory.parents:
        raise ValueError("--icons must be a folder inside this project's Assets")
    safe(directory, folder=True)
    platform = one(r"^  m_BuildTargetPlatformIcons:\n((?:  (?:- |  ).*\n)+)", settings, "platform icons")
    android = one(r"^  - m_BuildTarget: Android\n((?:    .*\n)+)", platform, "Android icon slots")

    def slot(px, kind, names):
        label = "legacy" if kind == 0 else "adaptive"
        textures = one(r"^    - m_Textures:\n((?:      - .*\n)+)"
                       rf"      m_Width: {px}\n      m_Height: {px}\n      m_Kind: {kind}$",
                       android, f"Android {label} slot at {px}px")
        expected = ""
        images = []
        for name in names:
            path = directory / f"{name}_{px}.png"
            pixels, data = png(path)
            if pixels["stock_unity"] or pixels["width"] != px:
                raise ValueError(f"expected non-stock {px}px source: {path}")
            guid = one(r"^guid: ([0-9a-f]{32})$", text(path.with_suffix(".png.meta")), f"GUID for {path}")
            expected += f"      - {{fileID: 2800000, guid: {guid}, type: 3}}\n"
            images.append((pixels["rgba_sha256"], data))
        if textures != expected:
            raise ValueError(f"source is not the assigned Android {label} icon at {px}px")
        return images

    result = {}
    for size in DENSITIES.values():
        digest, data = slot(size, 0, ("legacy",))[0]
        layers = slot(size * 9 // 4, 2, ("background", "foreground"))
        result[size] = {"digest": digest, "data": data,
                        "adaptive": dict(zip(LAYERS, (item[0] for item in layers)))}
    return result


def inspect(res, originals, rows):
    changes = []
    for density, size in DENSITIES.items():
        folder = res / f"mipmap-{density}"
        path = folder / "app_icon.png"
        row = {"density": density, "expected_px": size, "status": "missing"}
        rows.append(row)
        before = None
        if safe(path, missing=True):
            pixels, before = png(path)
            row.update(pixels)
            if pixels["stock_unity"]:
                row["status"] = "stock_unity"
            elif pixels["width"] != size or (originals and pixels["rgba_sha256"] != originals[size]["digest"]):
                row["status"] = "custom_mismatch"
            else:
                row["status"] = "ok"
        row["path"] = path.relative_to(res).as_posix()
        row["adaptive_rgba_sha256"] = {}
        for layer in LAYERS:
            layer_path = folder / (layer + ".png")
            pixels, _ = png(layer_path)
            if pixels["stock_unity"] or pixels["width"] != size * 9 // 4:
                raise ValueError(f"invalid or stock adaptive layer: {layer_path}")
            row["adaptive_rgba_sha256"][layer] = pixels["rgba_sha256"]
            if originals and pixels["rgba_sha256"] != originals[size]["adaptive"][layer]:
                raise ValueError(f"adaptive layer differs from the assigned project PNG: {layer_path}")
        if row["status"] != "ok":
            changes.append((path, before, density))
    if any(row["status"] == "custom_mismatch" for row in rows):
        raise ValueError("refusing to overwrite custom launcher artwork")
    return changes


def install(path, before, data):
    """Stage in the same directory. The caller must own exclusive access to this export."""
    safe(path.parent, folder=True)
    out = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(out.name)
    try:
        with out:
            out.write(data)
        if read(staged) != data:
            raise ValueError(f"incomplete staging: {path}")
        if before is None:
            safe(path, missing=True)
            os.link(staged, path)  # Atomic create, fails if the name exists.
        else:
            if read(path) != before:
                raise ValueError(f"launcher changed during preflight: {path}")
            os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def repair(changes, res, originals, report):
    for path, before, _ in changes:
        for target in ([path.parent] if before is None else [path.parent, path]):
            safe(target, folder=target == path.parent)
            if not (target.stat().st_mode & 0o222) or not os.access(target, os.W_OK):
                raise ValueError(f"read-only launcher target: {target}")
    report["before"] = report.pop("densities")
    report["changed"] = []
    applied = []
    try:
        for path, before, density in changes:
            data = originals[DENSITIES[density]]["data"]
            install(path, before, data)
            applied.append((path, before, density, data))
            report["changed"].append(density)
        report["densities"] = []
        if inspect(res, originals, report["densities"]):
            raise ValueError("post-copy verification failed")
    except (Exception, KeyboardInterrupt):
        # A writer or ACL change can still intervene after the checks. Undo only our own bytes.
        report["rollback_errors"] = []
        for path, before, density, data in reversed(applied):
            try:
                if read(path) != data:
                    raise ValueError(f"changed since install, refusing rollback: {path}")
                if before is None:
                    path.unlink()
                else:
                    install(path, data, before)
                report["changed"].remove(density)
            except (OSError, ValueError, RuntimeError) as exc:
                report["rollback_errors"].append(str(exc))
        raise


def check(project, export, icons, apply, report):
    project, export = project.absolute(), export.absolute()
    settings, report["package"], res = verify_export(project, export, apply)
    if apply and not icons:
        raise ValueError("--apply requires --icons")
    originals = sources(project, icons, settings) if icons else {}
    report["source_checked"] = bool(originals)
    report["densities"] = []
    changes = inspect(res, originals, report["densities"])
    if changes and not apply:
        raise ValueError("missing or stock Unity legacy icons")
    if changes:
        repair(changes, res, originals, report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--project", required=True, type=Path, help="Unity project root")
    parser.add_argument("--export", required=True, type=Path, help="separate Unity Gradle export")
    parser.add_argument("--icons", type=Path, help="project's Assets/... folder with legacy_<px>.png files")
    parser.add_argument("--apply", action="store_true", help="repair only a fresh disposable export")
    args = parser.parse_args(argv)
    report = {"pass": False, "export": str(args.export), "apply": args.apply}
    try:
        check(args.project, args.export, args.icons, args.apply, report)
        report["pass"] = True
    except (OSError, ValueError, RuntimeError, ET.ParseError) as exc:
        report["error"] = str(exc)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
