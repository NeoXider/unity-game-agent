"""Inspect one shadow edge from a Unity UI review. Read only, never a game verdict."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import sys
from PIL import Image


ui = runpy.run_path(str(Path(__file__).with_name("ui-review.py")))
required = ui["required"]


def load(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"), object_pairs_hook=ui["distinct_keys"])


def diagnose(manifest, revision, key, state, profile, name, extra=()):
    base = manifest.resolve(strict=True).parent
    plan = load(manifest)
    if not re.fullmatch("[a-f0-9]{40}", revision) or revision != plan["revision"]:
        raise ValueError("supply the reviewed Git SHA")
    if ui["plan_key"](plan) != key:
        raise ValueError("unexpected UI plan key")
    spec = ui["unique_map"](plan["states"], ["id"])[state,]
    case = ui["unique_map"](plan["captures"], ["state", "profile"])[state, profile]
    size = plan["profiles"][profile]["size"]
    if case["revision"] != revision or profile not in spec.get("profiles", plan["profiles"]):
        raise ValueError("unexpected capture revision or profile")
    image = (base / required(case, "image")).resolve(strict=True)
    metadata = (base / required(case, "measurements")).resolve(strict=True)
    if base not in image.parents or metadata != image.with_suffix(".json") or image.suffix.lower() != ".png":
        raise ValueError("require the original PNG and adjacent measurements under the run folder")
    data = load(metadata)
    if not name.endswith("/Shadow") or not ui["valid_rect"](data[name].get("ink")):
        raise ValueError("specify one measured /Shadow path")
    node = data[name]
    if not node.get("source"):
        raise ValueError("missing shadow source")
    for field in ("state", "revision", "profile"):
        if required(data, field) != required(case, field):
            raise ValueError(f"{field} differs from capture")
    raw = image.read_bytes()
    if data["size"] != size or any(type(v) is not int for v in data["size"]) or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("expected recorded viewport and original PNG")
    textures = ui["shadow_layer_textures"](data, base)
    panels = ui["shadow_panels"](data)
    sample, original = {}, {}

    def inspect(rgb):
        if list(rgb.size) != size:
            raise ValueError("unexpected PNG dimensions")
        original.update(ui["shadow_sample"](rgb.load(), size, data, textures, panels, node))
        sample.update(ui["shadow_sample"](rgb.load(), size, data, textures, panels, node, strict=True))

    ui["inspect"](io.BytesIO(raw), inspect)
    sha = hashlib.sha256(raw).hexdigest()
    bound = (type(case.get("frame")) is int and case["frame"] >= 0
             and type(data.get("frame")) is int and data["frame"] == case["frame"]
             and data.get("pngSha256") == sha)
    probe = ui["shadow_contract"](spec).get(name)
    patterns = list(extra) + (probe["overlays"] if probe else [])
    overlaps, unknown = ui["shadow_interference"](data, sample, node, patterns, size[1])
    reasons = []
    if not bound:
        reasons.append("missing or inconsistent frame/PNG binding")
    if probe:
        reasons.extend(ui["shadow_probe_issues"](data, name, probe, sample))
    else:
        reasons.append("no frozen shadow probe for this target")
    if sample.get("hidden") and not probe:
        reasons.append(sample["hidden"])
    if unknown:
        reasons.append("unknown projection or alpha prevents attribution")
    if overlaps:
        reasons.append("capture a visible same-phase control for possible overlapping layers")
    if any(s["contrast"] for s in sample["spans"] + original["spans"]):
        reasons.append("inspect the original composite and layer for the contrast spike")
    if sample != original:
        sample["original_spans"] = original["spans"]
    return dict(revision=revision, plan=key, state=state, profile=profile, path=name,
                image_sha256=sha, frame=data.get("frame"), frame_bound=bound,
                phase=data.get("motionPhase"), possible_overlays=overlaps,
                unknown_projection=unknown, measurements=sample, requires_review=reasons)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    for name in ("revision", "plan-key", "state", "profile", "shadow"):
        cli.add_argument("--" + name, required=True)
    cli.add_argument("--overlay", action="append", default=[], help="extra diagnostic path glob")
    args = cli.parse_args(argv)
    try:
        report = diagnose(args.manifest, args.revision, args.plan_key, args.state,
                          args.profile, args.shadow, args.overlay)
        print(json.dumps(report, indent=2, allow_nan=False))
        return int(bool(report["requires_review"]))
    except (OSError, KeyError, ValueError, TypeError, AttributeError, IndexError,
            OverflowError, Image.DecompressionBombError) as error:
        print(f"Invalid shadow evidence: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
