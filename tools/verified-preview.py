"""Validate exact preview files against the designer's delivered frame index."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


def distinct(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise ValueError(f"duplicate preview entry: {key}")
        result[key] = value
    return result


def verify(index, digest, folder, requested, corrections=None):
    data = index.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("frame index differs from delivery manifest")
    frames = json.loads(data, object_pairs_hook=distinct)
    if not isinstance(frames, dict) or not frames:
        raise ValueError("empty preview inventory")
    base = folder.resolve(strict=True)
    overlay = corrections.resolve(strict=True) if corrections is not None else None
    if not base.is_dir() or (overlay is not None and not overlay.is_dir()):
        raise ValueError("preview roots must be directories")
    names = list(frames) if requested is None else requested
    if not names or len(set(names)) != len(names):
        raise ValueError("empty or duplicated selection")
    verified = []
    for name in names:
        if not isinstance(name, str) or name not in frames or not isinstance(frames[name], str):
            raise ValueError(f"unlisted frame: {name}")
        relative = Path(name)
        if (relative.drive or relative.is_absolute() or ".." in relative.parts
                or relative.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
                or not re.fullmatch("[0-9a-f]{64}", frames[name])):
            raise ValueError(f"invalid preview entry: {name}")
        # Select the explicitly supplied replacement before verifying. Never
        # fall back to an older matching frame when a replacement is corrupt.
        root = base
        if overlay is not None:
            try:
                (overlay / relative).lstat()
            except FileNotFoundError:
                pass
            else:
                root = overlay
        path = (root / relative).resolve(strict=True)
        if root not in path.parents or not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"invalid preview path: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != frames[name]:
            raise ValueError(f"stale or changed preview: {name}")
        verified.append(path)
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--index-sha256", required=True)
    parser.add_argument("--frames", nargs="+")
    parser.add_argument("--corrections", type=Path, help="directory of reviewed replacements by exact name")
    args = parser.parse_args()
    try:
        paths = verify(args.index, args.index_sha256, args.folder, args.frames, args.corrections)
    except (OSError, ValueError, TypeError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps({"count": len(paths), "selected": [str(p) for p in paths] if args.frames else []}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
