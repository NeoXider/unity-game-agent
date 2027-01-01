"""Prepare and stamp a fresh Unity Gradle export for an approved LogicAtlas QA build."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import sys


RECORD = "build.json"
EXPORT = "gradle"
unique_fields = runpy.run_path(str(Path(__file__).with_name("apk-check.py")))["unique_fields"]


def approval():
    revision = os.getenv("LA_GAMEVIEW_REVISION", "")
    review = os.getenv("LA_GAMEVIEW_REVIEW", "")
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not review.strip():
        raise ValueError("use the authorized Android session with its exact independent Unity review")
    return revision, review


def inside(root, *parts):
    path = root.joinpath(*parts)
    if path.resolve() != path:
        raise ValueError(f"use the original path inside the build workspace: {path}")
    return path


def apk_name(name):
    if Path(name).name != name or Path(name).suffix.lower() != ".apk":
        raise ValueError("use an APK filename without a directory")
    return name


def begin(studio, folder, repo, name, min_sdk=None, offline=False):
    approval()
    repo = repo.resolve(strict=True)
    workspace = folder.resolve()
    if workspace.is_relative_to(repo) or folder.is_symlink():
        raise ValueError("prepare a fresh workspace outside the Unity repository")
    output = workspace / apk_name(name)
    workspace.mkdir()
    record = studio["begin"](repo, output, workspace / RECORD, min_sdk, offline)
    studio["stamp"](record, workspace)
    return {"record": str(workspace / RECORD), "export": str(workspace / EXPORT), "apk": str(output)}


def read_evidence(path, limit):
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError(f"invalid build evidence: {path.name}")
    return data


def launcher_assets(export):
    app = inside(export, "launcher")
    for folder, script in ((export, "settings.gradle"), (app, "build.gradle")):
        if not any(inside(folder, n).is_file() for n in (script, script + ".kts")):
            raise ValueError("finish the Unity Gradle export at the prepared path")
    if not inside(app, "src", "main", "AndroidManifest.xml").is_file():
        raise ValueError("Unity launcher manifest is missing from this export")
    return inside(app, "src", "main", "assets")


def stage(studio, folder):
    revision, review = approval()
    workspace = folder.resolve(strict=True)
    record = json.loads(read_evidence(inside(workspace, RECORD), 65536), object_pairs_hook=unique_fields)
    repo = Path(record["repository"]).resolve(strict=True)
    recorded_apk = Path(record["apk"])
    output = inside(workspace, apk_name(recorded_apk.name))
    if workspace.is_relative_to(repo) or output != recorded_apk or output.exists():
        raise ValueError("use the original workspace and a fresh APK output")
    if (record.get("revision") != revision or record.get("gameview_review") != review
            or not re.fullmatch(r"[a-f0-9]{32}", record.get("build_id", ""))):
        raise ValueError("the pre-build record differs from the current Unity approval")
    if studio["clean_revision"](repo) != revision:
        raise ValueError("Unity source revision changed after build preparation")

    marker = studio["MARKER"]
    expected = studio["build_stamp"](record)
    stamp = read_evidence(inside(workspace, marker), 1024)
    if json.loads(stamp, object_pairs_hook=unique_fields) != expected:
        raise ValueError("the staged marker differs from the original build record")
    export = inside(workspace, EXPORT)
    assets = launcher_assets(export)
    target = inside(assets, marker)
    for module in ("launcher", "unityLibrary"):
        sources = inside(export, module, "src")
        for other in sources.glob(f"*/assets/{marker}"):
            if other != target:
                raise ValueError(f"another build marker is present at {other.relative_to(export)}")
    assets.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("xb") as file:
            file.write(stamp)
    except FileExistsError:
        if read_evidence(target, 1024) != stamp:
            raise ValueError("the export already contains a different build marker") from None
    return {"marker": str(target), "logicatlas_build": expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio-android", required=True, type=Path,
                        help="studio_android.py from the matching LogicAtlas installation")
    modes = parser.add_subparsers(dest="action", required=True)
    prepare = modes.add_parser("begin")
    prepare.add_argument("workspace", type=Path)
    prepare.add_argument("repo", type=Path)
    prepare.add_argument("apk")
    prepare.add_argument("--min-sdk", type=int)
    prepare.add_argument("--offline", action="store_true")
    install = modes.add_parser("stage")
    install.add_argument("workspace", type=Path)
    args = parser.parse_args()
    try:
        studio = runpy.run_path(str(args.studio_android.resolve(strict=True)))
        if args.action == "begin":
            result = begin(studio, args.workspace, args.repo, args.apk, args.min_sdk, args.offline)
        else:
            result = stage(studio, args.workspace)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Android export is not ready: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
