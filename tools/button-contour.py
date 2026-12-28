"""Compare visible corner profiles of related buttons in the same viewport and state."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image


def contour(mask):
    if mask.ndim != 2 or not mask.any():
        raise ValueError("empty silhouette")
    y, x = np.nonzero(mask)
    shape = mask[y.min():y.max()+1, x.min():x.max()+1]
    h, w = shape.shape
    if h < 24 or w < h or not shape.any(axis=1).all():
        raise ValueError("need a complete horizontal button with a resolved silhouette")
    # Average narrow row bands to reduce single-pixel specular noise.
    def corners(rows):
        result = []
        for f in (.04, .08, .12, .18, .24, .32, .40):
            at = round((h - 1) * f)
            band = rows[max(0, at-1):at+2]
            for side in (band, band[:, ::-1]):
                result.append(float(np.median(np.argmax(side, axis=1))) / h)
        return result

    return h, np.array(corners(shape) + corners(shape[::-1]))


def compare(first, other):
    height, left = contour(first)
    other_height, right = contour(other)
    deviation = np.abs(left-right)
    # Require evidence at several sampled points, beyond quantization noise.
    limit = max(.035, 2/min(height, other_height))
    outside = int(np.count_nonzero(deviation > limit))
    return dict(heights=[height, other_height], peak=round(float(deviation.max()), 4),
                differing_samples=outside, mismatch=outside >= 3)


def read(path):
    with Image.open(path) as image:
        if image.format != "PNG" or image.mode != "L":
            raise ValueError("supply grayscale PNG silhouettes with visible outer edges in white")
        return np.asarray(image) >= 128


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("peers", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        paths = [p.resolve(strict=True) for p in (args.reference, *args.peers)]
        if len(set(paths)) != len(paths):
            raise ValueError("use different measured controls")
        first = read(paths[0])
        results = {str(p): compare(first, read(p)) for p in paths[1:]}
        print(json.dumps(results))
        return int(any(v["mismatch"] for v in results.values()))
    except (OSError, ValueError) as error:
        print("Incomplete comparison:", error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
