"""Audit stationary light text during a transient effect. Pillow, Python 3.9+."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops


def scan(directory, first, last, reference, rect):
    if not (0 <= first < last and last - first >= 2 and reference >= last):
        raise ValueError("use at least three ordered frames and a settled reference at or after the last")
    x, y, right, bottom = rect
    size = None
    digest = hashlib.sha256()
    distinct = set()

    def frame(number, *, sample=False):
        path = directory / f"{number}.png"
        with Image.open(path) as im:
            if im.format != "PNG" or (size and im.size != size):
                raise ValueError(f"{number}: mismatched capture format or size")
            if not (0 <= x < right <= im.width and 0 <= y < bottom <= im.height):
                raise ValueError("line bounds outside frame")
            if "A" in im.getbands() and im.getchannel("A").getextrema()[0] != 255:
                raise ValueError("use composited screenshots")
            rgb = im.convert("RGB")
            if sample:
                # The text must be stationary, but the captured animation cannot
                # consist solely of one still, even if PNG metadata changes.
                distinct.add(hashlib.sha256(rgb.tobytes()).digest())
            return im.size, rgb.crop(rect)

    size, settled = frame(reference)
    r, g, b = settled.split()
    mask = ImageChops.darker(ImageChops.darker(r, g), b).point(lambda v: 255 if v > 205 else 0)
    ink = mask.histogram()[255]
    if ink < 16 or ink > mask.width * mask.height * .8:
        raise ValueError("select a stationary light text line with a contrasting background")
    changed_frames, unstable = [], []
    worst = {"pixels": 0}
    digest.update(settled.tobytes())
    for n in range(first, last + 1):
        _, current = frame(n, sample=True)
        digest.update(n.to_bytes(8, "big"))
        digest.update(current.tobytes())
        a, b, c = ImageChops.difference(settled, current).split()
        diff = ImageChops.lighter(ImageChops.lighter(a, b), c)
        histogram = diff.histogram(mask=mask)
        if sum(histogram[:5]) < ink * .85:
            unstable.append(n)
            continue
        count = sum(histogram[18:])
        if count:
            changed_frames.append(n)
        if count > worst["pixels"]:
            bounds = ImageChops.multiply(mask, diff.point(lambda v: 255 if v >= 18 else 0)).getbbox()
            worst = {"frame": n, "pixels": count, "box": [x+b if i % 2 == 0 else y+b for i, b in enumerate(bounds)]}
    return {"first": first, "last": last, "reference": reference, "rect": list(rect), "ink": ink,
            "changed_frames": len(changed_frames), "unstable_frames": len(unstable),
            "first_unstable": unstable[0] if unstable else None, "worst": worst,
            "distinct_frames": len(distinct),
            "inconclusive": "static sequence: recapture the full effect and text" if len(distinct) < 2 else None,
            "region_sha256": digest.hexdigest(), "clear": len(distinct) > 1 and not changed_frames and not unstable}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory of consecutive frame-number.png captures")
    parser.add_argument("--first", type=int, required=True)
    parser.add_argument("--last", type=int, required=True)
    parser.add_argument("--reference", type=int, required=True, help="clean settled frame number")
    parser.add_argument("--rect", type=int, nargs=4, required=True, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    args = parser.parse_args()
    try:
        report = scan(**vars(args))
    except (ValueError, OSError, OverflowError, Image.DecompressionBombError) as exc:
        print(f"Invalid frame sequence: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, separators=(",", ":")))
    return 0 if report["clear"] else 1


if __name__ == "__main__":
    sys.exit(main())
