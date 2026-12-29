"""Check raw timed action folders before motion review. Read-only, requires Pillow."""
import argparse
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import re
import runpy
import sys

from PIL import Image


distinct = runpy.run_path(str(Path(__file__).with_name("motion-parity.py")))["distinct"]
FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
PNG_IEND = bytes.fromhex("00000000 49454e44 ae426082")  # Empty IEND chunk including CRC.


def finite(value):
    number = Decimal(value)
    if not math.isfinite(number):
        raise ValueError("non-finite number")
    return number


def sample(raw, index, tag, revision, profile, previous):
    row = json.loads(raw.decode("utf-8-sig" if not index else "utf-8"), object_pairs_hook=distinct,
                     parse_float=finite, parse_constant=finite)
    if not isinstance(row, dict):
        raise ValueError("expected a frame object")
    if (row["tag"], row["revision"], row["profile"]) != (tag, revision, profile):
        raise ValueError("wrong action, revision or profile")
    if row["file"] not in (f"{index:05}{ext}" for ext in FORMATS):
        raise ValueError(f"expected image {index:05} in capture order")
    if any(type(row[k]) is not int or row[k] < low
           for k, low in (("frame", 0), ("input", -1), ("width", 1), ("height", 1))):
        raise ValueError("invalid frame, input or dimensions")
    if any(type(row[k]) not in (int, Decimal) or not 0 <= row[k] <= sys.float_info.max for k in ("t", "game")):
        raise ValueError("invalid timestamp")
    if any(type(row[k]) is not bool for k in ("Busy", "Playing")):
        raise ValueError("invalid action state")
    if row.get("active", True) is not True:
        raise ValueError("inactive capture needs separate outcome evidence")
    if previous:
        if row["frame"] != previous["frame"] + 1 or row["t"] <= previous["t"] or row["game"] < previous["game"]:
            raise ValueError("duplicate, skipped or reversed frame or timestamp")
        if any(row[k] != previous[k] for k in ("width", "height")):
            raise ValueError("capture size changed")
        if previous["input"] == -1:
            if row["input"] not in (-1, row["frame"]):
                raise ValueError("input must identify its first frame")
        elif row["input"] != previous["input"]:
            raise ValueError("input changed after trigger")
    elif row["input"] != -1:
        raise ValueError("missing pre-input frame")
    return row


def check_image(path, row):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular image")
    fmt = FORMATS[path.suffix]
    if fmt == "PNG":
        # Pillow can stop verification at IEND before consuming its CRC.
        with path.open("rb") as stream:
            stream.seek(-len(PNG_IEND), 2)
            if stream.read() != PNG_IEND:
                raise ValueError("missing PNG IEND or invalid CRC")
            stream.seek(0)
            with Image.open(stream, formats=[fmt]) as im:
                im.verify()
    with Image.open(path, formats=[fmt]) as im:
        if im.size != (row["width"], row["height"]) or getattr(im, "is_animated", False):
            raise ValueError("expected a still frame at the recorded dimensions")
        # Header verification alone can accept a truncated JPEG scan.
        im.load()


def completion_issue(rows, settle):
    # Compare the recorded decimals exactly at the deadline, including 0.35 - 0.20.
    settle = Decimal(str(settle))
    observed = False
    idle_since = None
    for row in rows:
        if row["input"] < 0:
            continue
        if row["Busy"] or row["Playing"]:
            observed = True
            idle_since = None
        elif observed and idle_since is None:
            idle_since = row["game"]
        elif idle_since is not None and row["game"] - idle_since >= settle:
            if row is not rows[-1]:
                return f"extra records after completion at frame {row['frame']}"
            return None
    if not observed:
        return "no activity observed after input"
    return f"no continuous idle tail of {settle:g} game seconds"


def inspect(folder, revision, profile, settle):
    issues = []
    report = dict(images=0, records=0, last=None, issues=issues)
    try:
        if folder.is_symlink():
            raise ValueError("expected an action directory")
        images = {p.name for p in folder.iterdir() if p.suffix.lower() in Image.registered_extensions()}
        report["images"] = len(images)
        log = folder / "times.ndjson"
        if log.is_symlink() or not log.is_file():
            raise ValueError("missing regular times.ndjson")
        lines = log.read_bytes().splitlines()
    except (OSError, ValueError) as error:
        issues.append(str(error))
        return report

    rows = []
    for i, raw in enumerate(lines):
        try:
            rows.append(sample(raw, i, folder.name, revision, profile, rows[-1] if rows else None))
        except (ValueError, InvalidOperation, KeyError, RecursionError) as error:
            issues.append(f"line {i+1} ({len(raw)} bytes): {error}")
            break  # Only the unbroken prefix can describe the last observed state.
    report["records"] = len(rows)
    expected = {r["file"] for r in rows}
    for label, files in (("missing images", expected - images), ("unmatched images", images - expected)):
        if files:
            issues.append(f"{label} ({len(files)}): {', '.join(sorted(files)[:5])}")
    if not rows:
        issues.append("no complete frames")
        return report

    report["last"] = {key: rows[-1][key] for key in ("frame", "input", "Busy", "Playing")}
    issue = completion_issue(rows, settle)
    if issue:
        issues.append(issue)
    if not issues:
        for row in rows:
            try:
                check_image(folder / row["file"], row)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
                issues.append(f"{row['file']}: {error}")
                break
    return report


def audit(folders, revision, profile, settle=0.15):
    if not re.fullmatch("[0-9a-f]{40}", revision) or not profile.strip():
        raise ValueError("supply the expected full revision and profile")
    if not math.isfinite(settle) or settle <= 0:
        raise ValueError("expected a positive idle interval")
    if not folders or len({p.name for p in folders}) != len(folders):
        raise ValueError("supply distinct planned actions for one profile")
    result = dict(revision=revision, profile=profile, actions={}, retain=[], retake=[])
    for folder in folders:
        item = inspect(folder, revision, profile, settle)
        result["actions"][folder.name] = item
        result["retake" if item["issues"] else "retain"].append(folder.name)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="planned action directories")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--settle-seconds", type=float, default=0.15, help="continuous idle game time")
    args = parser.parse_args()
    try:
        report = audit(args.folders, args.revision, args.profile, args.settle_seconds)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report))
    sys.exit(int(bool(report["retake"])))
