"""Audit horizontal fill clipping in paired lossless Unity captures. Never grants a verdict."""
import argparse
import json
import math
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image


STEPS = (0, 1, 25, 40, 50, 99, 100)


def distinct(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def slice_issues(width, height, border, ppu):
    """Use actual local dimensions and Image.multipliedPixelsPerUnit."""
    if (len(border) != 4 or any(type(v) not in (int, float) or not math.isfinite(v)
                                or v < 0 for v in [width, height, ppu, *border])
            or min(width, height, ppu) <= 0):
        raise ValueError("invalid slice geometry")
    left, bottom, right, top = border
    for axis, span, caps in (("x", width, left + right), ("y", height, bottom + top)):
        if caps and caps / ppu >= span:
            yield f"{axis}: nine-slice center collapses ({caps / ppu:g} >= {span:g})"


def pixels(path, mode):
    with Image.open(path) as image:
        if image.format != "PNG":
            raise ValueError("use lossless PNG evidence")
        return np.asarray(image.convert(mode), dtype=np.int16)


def inspect(mask, images):
    """Compare visible changes to an independent inner silhouette and clip plane."""
    if mask.ndim != 2 or not mask.any() or mask.all():
        raise ValueError("supply the intended channel mask with its surrounding frame")
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    left, right = int(xs.min()), int(xs.max()) + 1
    if left == 0 or right == w or ys.min() == 0 or ys.max() == h-1 or right-left < 8:
        raise ValueError("include the rim and margins around the whole channel")
    if set(images) != set(STEPS):
        raise ValueError("incomplete progress sweep")
    if any(img.shape != (h, w, 3) for img in images.values()):
        raise ValueError("inconsistent bar crops")
    empty = images[0].astype(np.int16)
    # Allow one pixel of antialiasing along the curved inner edge.
    core, limit = mask.copy(), mask.copy()
    for axis in (0, 1):
        for shift in (-1, 1):
            neighbour = np.roll(mask, shift, axis)
            core &= neighbour
            limit |= neighbour
    if not core.any():
        raise ValueError("inner channel unresolved at this scale")
    columns = np.arange(w) + .5
    channel_rows = np.count_nonzero(mask, axis=0)
    allowed_missing_rows = np.maximum(1, channel_rows // 4)
    previous = np.zeros_like(mask)
    for step in STEPS[1:]:
        image = images[step].astype(np.int16)
        changed = np.max(np.abs(image - empty), axis=2) >= 12
        edge = left + (right-left)*step/100
        expected = core & (columns < edge - (0 if step == 100 else 1))
        spill = changed & (~limit | (columns > edge + 1))
        holes = expected & ~changed
        # A thin fill can cover the entire eroded core while leaving most of the channel empty.
        missing_rows = np.count_nonzero(mask & ~changed, axis=0)
        shallow = expected.any(axis=0) & ~holes.any(axis=0) & (missing_rows > allowed_missing_rows)
        if spill.any():
            yield f"{step}%: paint outside inner channel or past value ({int(spill.sum())} px)"
        if holes.any():
            yield f"{step}%: inset, hole or short fill ({int(holes.sum())} px)"
        if shallow.any():
            yield f"{step}%: incomplete fill height ({int(shallow.sum())} columns)"
        if (previous & ~changed & core).any():
            yield f"{step}%: previously filled pixels disappeared"
        previous = changed


def audit(data, root, revision):
    if not re.fullmatch("[0-9a-f]{40}", revision) or data["revision"] != revision:
        raise ValueError("wrong revision")
    profiles, bars = data["profiles"], data["bars"]
    for names in (profiles, bars):
        if not isinstance(names, list) or not names or not all(isinstance(n, str) and n.strip() for n in names) or len(set(names)) != len(names):
            raise ValueError("empty or duplicated scope")
    seen, issues = set(), {}
    for case in data["cases"]:
        key = case["profile"], case["bar"]
        if key in seen or key[0] not in profiles or key[1] not in bars:
            raise ValueError("unexpected or repeated bar case")
        seen.add(key)
        problems = []
        for part in case["slices"]:
            problems.extend(slice_issues(part["width"], part["height"], part["border"], part["ppu"]))
        mask = pixels(root / case["mask"], "L") >= 128
        images = {step: pixels(root / case["frames"][str(step)], "RGB") for step in STEPS}
        problems.extend(inspect(mask, images))
        if problems:
            issues[" / ".join(key)] = problems
    if len(seen) != len(profiles)*len(bars):
        raise ValueError("missing bar/profile combination")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    try:
        data = json.loads(args.manifest.read_bytes(), object_pairs_hook=distinct)
        issues = audit(data, args.manifest.parent, args.revision)
        print(json.dumps({"cases": len(data["cases"]), "issues": issues}, ensure_ascii=False))
        return int(bool(issues))
    except (OSError, ValueError, TypeError, KeyError) as error:
        print("Incomplete bar evidence:", error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
