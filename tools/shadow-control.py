"""Compare a composite and two frozen GameView controls for the independent reviewer."""
import argparse
import hashlib
import io
import json
import math
from fnmatch import fnmatchcase
from pathlib import Path
import re
import runpy
import sys

from PIL import Image, ImageChops, ImageStat


probe = runpy.run_path(str(Path(__file__).with_name("shadow-probe.py")))
ui, load = probe["ui"], probe["load"]
required = ui["required"]


def under(root, path):
    result = (root / path).resolve(strict=True)
    if root not in result.parents:
        raise ValueError(f"outside evidence folder: {path}")
    return result


def number(v):
    return type(v) in (int, float) and math.isfinite(v)


def read_frame(root, case, size, phase, frame):
    image = under(root, required(case, "image"))
    metadata = under(root, required(case, "measurements"))
    if image.suffix.lower() != ".png" or image.with_suffix(".json") != metadata:
        raise ValueError("require the original PNG and adjacent measurements")
    data = load(metadata)
    for field in ("revision", "state", "profile"):
        if data.get(field) != case[field]:
            raise ValueError(f"{metadata}: {field} differs from capture")
    if type(data.get("frame")) is not int or data["frame"] != frame:
        raise ValueError(f"{metadata}: expected consecutive frame {frame}")
    if data.get("motionPhase") != phase or not number(data.get("gameTime")):
        raise ValueError(f"{metadata}: expected motionPhase {phase!r} and finite gameTime")
    if size != data.get("size") or any(type(i) is not int for i in data["size"]):
        raise ValueError(f"{metadata}: wrong viewport size")
    raw = image.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if not raw.startswith(b"\x89PNG\r\n\x1a\n") or digest != data.get("pngSha256"):
        raise ValueError(f"{image}: invalid PNG or pngSha256 mismatch")
    images = []
    measured, _ = ui["inspect"](io.BytesIO(raw), images.append)
    if measured != size:
        raise ValueError(f"{image}: wrong PNG dimensions")
    record = dict(frame=frame, image=image.as_uri(), measurements=metadata.as_uri(), pngSha256=digest)
    return data, images[0], record


def check_mesh(data, name, textures):
    node = data[name]
    required(node, "id")
    path = required(node, "path")
    # AddVisual disambiguates repeated hierarchy paths on the parent of /Shadow.
    if path != name and not (path in data and path.endswith("/Shadow")
                             and re.fullmatch(re.escape(path[:-7]) + r"\[[1-9]\d*\]/Shadow", name)):
        raise ValueError(f"shadow path {path} does not match {name}")
    for field in ("rendererAlpha", "inheritedAlpha"):
        if not number(node.get(field)) or not 0 < node[field] <= 1:
            raise ValueError(f"{name}: require visible {field} in (0, 1]")
    alpha = textures.get(required(node, "texture"))
    if alpha is None:
        raise ValueError(f"{name}: missing shadowLayers alpha atlas for {node['texture']}")
    source = node.get("source")
    if (not isinstance(source, list) or len(source) != 4
            or any(type(v) is not int or v < 0 for v in source) or min(source[2:]) < 1):
        raise ValueError("invalid shadow source")
    x, y, w, h = source
    if x+w > alpha.width or y+h > alpha.height:
        raise ValueError("shadow source outside alpha atlas")
    if not alpha.crop((x, alpha.height-y-h, x+w, alpha.height-y)).getbbox():
        raise ValueError("shadow source fully transparent in alpha atlas")
    mesh = node.get("xyuva")
    if (not isinstance(mesh, list) or len(mesh) < 3
            or any(not isinstance(pt, list) or len(pt) != 5 or not all(map(number, pt))
                   or not 0 <= pt[4] <= 1 for pt in mesh)
            or not any(pt[4] for pt in mesh)):
        raise ValueError("require visible projected shadow vertices [x,y,u,v,a] in xyuva")
    if any(not (x-.01 <= u*alpha.width <= x+w+.01 and y-.01 <= v*alpha.height <= y+h+.01)
           for _, _, u, v, _ in mesh):
        raise ValueError("shadow xyuva UV outside source")
    xs, ys, *_ = zip(*mesh)
    bounds = [min(xs), min(ys), max(xs), max(ys)]
    if (not ui["valid_rect"](node.get("ink")) or not ui["valid_rect"](bounds)
            or any(abs(x-y) > .01 for x, y in zip(bounds, node["ink"]))):
        raise ValueError("shadow xyuva bounds disagree with ink")


def check_layers(before, after, removed, frame):
    unexpected = (before.keys() - removed) ^ after.keys()
    if unexpected:
        raise ValueError(f"frame {frame}: unexpected or missing layer/field {min(unexpected)}")
    for key in sorted(after.keys() - {"frame", "pngSha256"}):
        if before[key] != after[key]:
            a, b = before[key], after[key]
            if isinstance(a, dict) and isinstance(b, dict):
                key += "." + next(k for k in sorted(a.keys() | b.keys())
                                  if k not in a or k not in b or a[k] != b[k])
            raise ValueError(f"frame {frame}: changed {key}")


def sample(rgb, data, textures, name, spec):
    node = data[name]
    args = (rgb.load(), rgb.size, data, textures, ui["shadow_panels"](data), node)
    original = ui["shadow_sample"](*args)
    exposed = ui["shadow_sample"](*args, strict=True)
    reasons = list(ui["shadow_probe_issues"](data, name, spec, exposed))
    if exposed != original:
        exposed["original_spans"] = original["spans"]
    return exposed, reasons


def pixel_box(ink, height):
    l, b, r, t = ink
    return [math.floor(l), math.floor(height-t), math.ceil(r), math.ceil(height-b)]


def compare(images, ink, exposed, effects):
    composite, visible, absent = images
    fx = ImageChops.difference(composite, visible)
    delta = ImageChops.difference(visible, absent)
    changed = delta.getbbox()
    box = pixel_box(ink, delta.height)
    if not fx.getbbox():
        raise ValueError("no visible effect difference between composite and visible")
    if not changed:
        raise ValueError("no visible shadow difference between controls")
    if not ui["inside"](list(changed), box):
        raise ValueError(f"changed pixels outside shadow ink {box}, difference bounds {changed}")
    x, y = exposed["center"]
    spans = exposed["spans"]
    effect_on_edge = any(fx.crop((s["left"], y-3, s["right"], y+3)).getbbox() for s in spans)
    # A layer drawn behind the shadow can still show through it. Check the
    # union of the measured effect bounds, including those lower layers.
    for name, layer in effects.items():
        if not ui["valid_rect"](layer.get("ink")):
            raise ValueError(f"{name}: missing or invalid effect ink")
        fx.paste(0, pixel_box(layer["ink"], fx.height))
    if fx.getbbox():
        raise ValueError(f"changed pixels outside measured effect ink: {fx.getbbox()}")
    if not any(delta.crop((s["left"], max(y-12, 0), s["right"], y)).getbbox() for s in spans):
        raise ValueError("no visible shadow difference in the sampled lower edge")
    # Keep the original 30 x 15 diagnostic strip, clipped at the viewport.
    strip = [max(x-15, 0), max(y-12, 0), min(x+15, delta.width), y+3]
    rows = [round(sum(ImageStat.Stat(delta.crop((strip[0], i, strip[2], i+1))).mean)/3, 2)
            for i in range(strip[1], strip[3])]
    # An underlying colour boundary can cancel a real cut on the visible composite.
    isolated = ImageChops.invert(delta)
    pixels = isolated.load()
    contrasts = [ui["shadow_edge_contrast"](pixels, y, s["left"], s["right"])
                 for s in spans + exposed.get("original_spans", [])]
    return dict(ink_box=box, changed_box=changed, strip=strip, delta=rows,
                effect_on_edge=effect_on_edge, isolated_contrast=max(contrasts))


def diagnose(manifest, revision, key, state, profile, name,
             visible="frames/visible", without_shadow="frames/without-shadow"):
    base = manifest.resolve(strict=True).parent
    plan = load(manifest)
    if not re.fullmatch("[a-f0-9]{40}", revision) or plan["revision"] != revision:
        raise ValueError("supply the reviewed Git SHA")
    if ui["plan_key"](plan) != key:
        raise ValueError("unexpected UI plan key")
    state_spec = ui["unique_map"](plan["states"], ["id"])[state,]
    spec = ui["shadow_contract"](state_spec).get(name)
    if not spec or not spec["overlays"]:
        raise ValueError("require a frozen shadow probe with effect paths")
    case = ui["unique_map"](plan["captures"], ["state", "profile"])[state, profile]
    size = plan["profiles"][profile]["size"]
    if (case["revision"] != revision or case["state"] != state or case["profile"] != profile
            or profile not in state_spec.get("profiles", plan["profiles"])
            or type(case.get("frame")) is not int or case["frame"] < 0
            or len(size) != 2 or any(type(i) is not int or i < 1 for i in size)):
        raise ValueError("invalid capture revision, profile, size or frame")
    roots = [base, under(base, visible), under(base, without_shadow)]
    data, images, frames = zip(*(read_frame(root, case, size, spec["phase"], case["frame"]+i)
                                for i, root in enumerate(roots)))
    original, clear, absent = data
    node = original.get(name)
    if not isinstance(node, dict):
        raise ValueError(f"missing shadow {name}")
    textures = ui["shadow_layer_textures"](original, base)
    check_mesh(original, name, textures)
    if any(v is not node and isinstance(v, dict) and v.get("id") == node["id"] for v in original.values()):
        raise ValueError(f"ambiguous shadow id {node['id']}")
    effects = {k: v for k, v in original.items() if isinstance(v, dict)
               and any(fnmatchcase(k, p.replace("[", "[[]")) for p in spec["overlays"])}
    if not effects or name in effects:
        raise ValueError("expected distinct measured effect layers")
    check_layers(original, clear, effects.keys(), clear["frame"])
    check_layers(clear, absent, {name}, absent["frame"])
    check_mesh(clear, name, textures)
    for path in original.get("shadowLayers", {}).values():
        if len({hashlib.sha256(under(root, path).read_bytes()).digest() for root in roots}) != 1:
            raise ValueError(f"shadow layer texture changed: {path}")
    reasons = []
    for label, d, rgb, frame in zip(("composite", "visible"), data, images, frames):
        info, issues = sample(rgb, d, textures, name, spec)
        frame["edge"] = info
        reasons.extend(f"{label}: {message}" for message in issues)
        if any(s["contrast"] for s in info["spans"] + info.get("original_spans", [])):
            reasons.append(f"{label}: abrupt lower shadow edge")
    difference = compare(images, node["ink"], frames[1]["edge"], effects)
    if difference["isolated_contrast"]:
        reasons.append("isolated difference: abrupt lower shadow edge")
    if not difference["effect_on_edge"]:
        reasons.append("no visible effect difference on the sampled edge")
    return dict(revision=revision, plan=key, state=state, profile=profile, size=size, path=name,
                id=node["id"], vertices=len(node["xyuva"]), gameTime=original["gameTime"],
                motionPhase=spec["phase"], removed_effects=len(effects), frames=frames,
                difference=difference, requires_review=reasons, independent_inspection_required=True)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    for field in ("revision", "plan-key", "state", "profile", "shadow"):
        cli.add_argument("--" + field, required=True)
    cli.add_argument("--visible", default="frames/visible", help="control root relative to manifest")
    cli.add_argument("--without-shadow", default="frames/without-shadow", help="second control root")
    args = cli.parse_args(argv)
    try:
        report = diagnose(args.manifest, args.revision, args.plan_key, args.state,
                          args.profile, args.shadow, args.visible, args.without_shadow)
        print(json.dumps(report, indent=2, allow_nan=False))
        return int(bool(report["requires_review"]))
    except (OSError, KeyError, ValueError, TypeError, AttributeError, IndexError,
            OverflowError, Image.DecompressionBombError) as error:
        print(f"Invalid shadow controls: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
