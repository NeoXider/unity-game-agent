"""Lossless GameView manifest packing for LogicAtlas. Never modifies the input."""
import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import runpy
import sys


ui = runpy.run_path(str(Path(__file__).with_name("ui-review.py")))
MAX_BYTES = 4 * 1024 * 1024


def encode(plan):
    return json.dumps(plan, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def pack(plan):
    if "pathPrefix" in plan:
        raise ValueError("manifest is already packed. Expand it first")
    names = ui["named_icon_keys"](plan)
    paths = [name for row in plan["captures"] for name in row.get("icons", {})
             if name not in names[row["state"]]]
    prefix = os.path.commonprefix(paths).rpartition("/")[0] + "/"
    if not paths or prefix == "/" or not prefix.startswith("/"):
        return plan
    rows = []
    for row in plan["captures"]:
        if "icons" in row:
            icons = {}
            reserved = names[row["state"]]
            for name, data in row["icons"].items():
                key = name if name in reserved else name[len(prefix):]
                if not key or key.startswith("/") or key in icons or (key in reserved and key != name):
                    return plan
                icons[key] = data
            row = dict(row, icons=icons)
        rows.append(row)
    result = dict(plan, pathPrefix=prefix, captures=rows)
    if encode(ui["restore_icon_paths"](result)) != encode(plan):
        raise ValueError("lossless round trip failed")
    return result if len(encode(result)) < len(encode(plan)) else plan


def convert(source, output, expand=False):
    if source.resolve().parent != output.resolve().parent:
        raise ValueError("place the output beside its source to preserve evidence paths")
    data = source.read_bytes()
    obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=ui["distinct_keys"])
    # Do not silently round decimal measurements that need more precision
    # than the normal Python JSON reader retains.
    if json.loads(data.decode("utf-8-sig"), parse_float=Decimal) != json.loads(encode(obj), parse_float=Decimal):
        raise ValueError("measurement precision would change")
    key = ui["plan_key"](obj)
    result = ui["restore_icon_paths"](obj) if expand else pack(obj)
    encoded = encode(result)
    if ui["plan_key"](result) != key:
        raise ValueError("changed review scope")
    if not expand and len(encoded) > MAX_BYTES:
        raise ValueError(f"{len(encoded)} bytes after lossless packing, over {MAX_BYTES}. No file written")
    with output.open("xb") as stream:
        stream.write(encoded)
    return dict(before=len(data), after=len(encoded), plan=key, captures=len(obj["captures"]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--expand", action="store_true", help="restore full icon paths for inspection")
    try:
        print(json.dumps(convert(**vars(p.parse_args()))))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Invalid manifest: {error}", file=sys.stderr)
        sys.exit(2)
