"""Audit front-to-back order of moving tiles and impact graphics in Unity captures."""
import argparse
import json
from pathlib import Path
import re
import sys


def check(frames):
    if not isinstance(frames, list) or not frames:
        raise ValueError("missing frame sequence")
    phases = ("lift", "travel", "contact", "release")
    phase = -1
    last = None
    ids = None
    for sample in frames:
        frame = sample["frame"]
        if type(frame) is not int or (last is not None and frame != last + 1):
            raise ValueError("missing or duplicate render frame")
        last = frame
        i = phases.index(sample["phase"])
        if i not in (phase, phase + 1):
            raise ValueError(f"{frame}: skipped or reversed phase")
        phase = i
        tiles, fx = sample["pair"], sample["impact"]
        if not isinstance(tiles, list) or not isinstance(fx, list):
            raise ValueError("expected graphic lists")
        if i < 2:
            current = {row["id"] for row in tiles}
            if len(tiles) != 2 or len(current) != 2 or not all(current):
                raise ValueError(f"{frame}: two distinct flying faces required")
            if ids is None:
                ids = current
            if ids != current:
                raise ValueError(f"{frame}: pair changed during flight")
        if i == 2 and not fx:
            raise ValueError(f"{frame}: missing contact accent")
        if i == 3 and tiles:
            raise ValueError(f"{frame}: removed faces still visible")
        low, high = sample["board_max"], sample["hud_min"]
        if type(low) is not int or type(high) is not int or low < -1 or high <= low:
            raise ValueError(f"{frame}: invalid render order limits")
        for element in tiles + fx:
            order = element["order"]
            if type(order) is not int or order < 0 or not low < order < high:
                raise ValueError(f"{frame}: {element['id']} outside foreground layer")
            if element["raycast"] is not False:
                raise ValueError(f"{frame}: effect consumes input")
    if phase != len(phases)-1:
        raise ValueError("missing release")


def audit(data, revision):
    if not re.fullmatch("[0-9a-f]{40}", revision) or data["revision"] != revision:
        raise ValueError("wrong delivery revision")
    profiles, cases = data["profiles"], data["cases"]
    for names in (profiles, cases):
        if not isinstance(names, list) or not names or not all(isinstance(s, str) and s.strip() for s in names) or len(set(names)) != len(names):
            raise ValueError("declare unique profiles and scenarios")
    expected = {(p, c) for p in profiles for c in cases}
    issues = []
    for row in data["traces"]:
        key = row["profile"], row["case"]
        if key not in expected:
            raise ValueError("duplicate or unknown trace")
        expected.remove(key)
        try:
            check(row["frames"])
        except (ValueError, KeyError, TypeError) as error:
            issues.append([*key, str(error)])
    if expected:
        raise ValueError("missing scenario or screen profile")
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    try:
        problems = audit(json.loads(args.trace.read_bytes()), args.revision)
    except (ValueError, OSError, TypeError, KeyError) as error:
        print("Incomplete order evidence:", error, file=sys.stderr)
        sys.exit(2)
    print(json.dumps({"issues": problems}))
    sys.exit(int(bool(problems)))
