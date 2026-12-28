"""Compare darkening across a measured inset in two matched GameView PNGs."""
import argparse
import json
import sys

import numpy as np
from PIL import Image


def compare(before, opened, edge, inset, tint=(0, 0, 0)):
    if before.shape != opened.shape or before.ndim != 3 or before.shape[2] != 3:
        raise ValueError("use same-size RGB frames")
    if edge not in ("top", "bottom", "left", "right"):
        raise ValueError("unknown edge")
    if len(tint) != 3 or not all(0 <= c <= 255 for c in tint):
        raise ValueError("expected three 8-bit tint components")
    if edge in ("left", "right"):
        before, opened = before.transpose(1, 0, 2), opened.transpose(1, 0, 2)
    if edge in ("bottom", "right"):
        before, opened = before[::-1], opened[::-1]
    h, w = before.shape[:2]
    depth = min(24, inset)
    if depth < 2 or inset + depth > h or w < 32:
        raise ValueError("need a measured inset with visible pixels on both sides")

    def dim(start):
        area = np.s_[start:start+depth, w//8:w-w//8]
        base = before[area].astype(float)
        # Project the observed change onto the background-to-tint vector.
        # Dividing by brightness alone misreads tinted dimmers over a dark HUD.
        direction = base - tint
        total = (direction ** 2).sum(axis=2)
        valid = total >= 16 ** 2
        if valid.mean() < .5:
            raise ValueError("insufficient visible background")
        change = ((base - opened[area]) * direction).sum(axis=2)
        return float(np.median(change[valid] / total[valid]))

    outside, inside = dim(inset-depth), dim(inset)
    if inside < .08:
        raise ValueError("missing or too weak reference dimming inside safe area")
    return dict(edge=edge, inset=inset, outside=round(outside, 4), inside=round(inside, 4),
                mismatch=abs(outside-inside) > max(.06, .25*inside))


def read(path):
    with Image.open(path) as image:
        if image.format != "PNG":
            raise ValueError("use lossless GameView PNGs")
        return np.asarray(image.convert("RGB"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("opened")
    parser.add_argument("edge", choices=("top", "bottom", "left", "right"))
    parser.add_argument("inset", type=int)
    parser.add_argument("--tint", type=int, nargs=3, default=(0, 0, 0), metavar=("R", "G", "B"))
    args = parser.parse_args()
    try:
        result = compare(read(args.before), read(args.opened), args.edge, args.inset, args.tint)
        print(json.dumps(result))
        return int(result["mismatch"])
    except (OSError, ValueError) as error:
        print("Incomplete comparison:", error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
