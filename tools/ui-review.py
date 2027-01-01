"""Build a local HTML review sheet and audit declared UI evidence. Python 3.9+, Pillow."""
import argparse
from datetime import datetime
import hashlib
from fnmatch import fnmatchcase
from html import escape
import io
import json
import math
from statistics import median
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import xml.etree.ElementTree as ET
from urllib.parse import quote

from PIL import Image, ImageChops, ImageFilter


def distinct_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def required(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {key}")
    return value.strip()


def review_note_issue(note):
    """Catch lossy transport of findings while allowing a literal '???' game label."""
    if isinstance(note, str) and ("\ufffd" in note or re.search(r"[?]{3}\s+[?]{3}", note)):
        return "review note encoding: restore UTF-8 text from the original observations"
    return None


def shadow_layer_textures(data, base):
    """Load alpha only for sprites with explicitly measured render order and projection."""
    layers = data.get("shadowLayers", {})
    if not isinstance(layers, dict):
        raise ValueError("invalid shadow layer evidence")
    textures = {}
    for name, file in layers.items():
        if not isinstance(file, str) or not file:
            raise ValueError("invalid shadow layer texture path")
        path = (base / file).resolve()
        if not path.is_relative_to(base.resolve()):
            raise ValueError("shadow layer texture must belong to the capture evidence")
        with Image.open(path) as texture:
            if "A" not in texture.getbands():
                raise ValueError("shadow layer texture needs an alpha channel")
            textures[name] = texture.getchannel("A")
    return textures


def sprite_alpha(alpha, source, quad, x, y):
    left, bottom, right, top = quad
    if not left < x < right or not bottom < y < top:
        return 0
    sx, sy, width, height = source
    u = sx + width * (x-left) / (right-left) - .5
    v = alpha.height - sy - height * (y-bottom) / (top-bottom) - .5
    iu, iv = math.floor(u), math.floor(v)
    if not (sx <= iu < sx+width-1 and alpha.height-sy-height <= iv < alpha.height-sy-1):
        return 0
    dx, dy = u-iu, v-iv
    pixels = alpha.load()
    upper = pixels[iu, iv]*(1-dx) + pixels[iu+1, iv]*dx
    lower = pixels[iu, iv+1]*(1-dx) + pixels[iu+1, iv+1]*dx
    return upper*(1-dy) + lower*dy


def visible_shadow_spans(data, textures, shadow, y, start, stop):
    order = shadow.get("drawOrder")
    if type(order) is not int or not textures:
        return [(start, stop)]
    spans = []
    hidden = set()
    for layer in data.values():
        if not isinstance(layer, dict) or type(layer.get("drawOrder")) is not int or layer["drawOrder"] <= order:
            continue
        texture = layer.get("texture")
        if not isinstance(texture, str) or texture not in textures or layer.get("opaqueSprite") is not True:
            continue
        source, quad = layer.get("source"), layer.get("ink")
        alpha = textures[texture]
        if (not isinstance(source, list) or len(source) != 4 or any(type(v) is not int for v in source)
                or min(source) < 0 or source[2] == 0 or source[3] == 0
                or source[0]+source[2] > alpha.width or source[1]+source[3] > alpha.height
                or not valid_rect(quad)):
            raise ValueError("invalid foreground sprite projection")
        left, bottom, right, top = quad
        if right <= start or left >= stop or y+.5 <= bottom or y-.5 >= top:
            continue
        for x in range(max(start, math.floor(left)), min(stop, math.ceil(right))):
            a = sprite_alpha(alpha, source, quad, x+.5, y+.5)
            b = sprite_alpha(alpha, source, quad, x+.5, y-.5)
            # A solid foreground or a transition across its silhouette means
            # these two pixels cannot be compared as samples of one layer.
            if min(a, b) >= 254 or (max(a, b) >= 230 and min(a, b) <= 25):
                hidden.add(x)
    for x in sorted(hidden):
        if x > start:
            spans.append((start, x))
        start = x+1
    if start < stop:
        spans.append((start, stop))
    return spans


def shadow_edge_contrast(pixels, y, start, stop):
    jump, noise = [], []
    for i in range(start, stop):
        rows = [pixels[i, j] for j in range(y-3, y+3)]
        jump.append((sum(rows[3])-sum(rows[2])) / 3)
        for k in (0, 1, 3, 4):
            noise.extend(abs(a-b) for a, b in zip(rows[k], rows[k+1]))
    contrast = median(jump)
    return contrast if contrast > max(14, median(noise)*3) else 0


def shadow_contract(spec):
    """Freeze the moving subject and phase. A whole-screen scan cannot establish coverage."""
    if "shadow_probes" not in spec:
        return {}
    probes = spec["shadow_probes"]
    if spec.get("frame_sync") is not True or not isinstance(probes, list) or not probes:
        raise ValueError("declare non-empty shadow_probes with frame_sync")
    result = {}
    for probe in probes:
        if not isinstance(probe, dict) or set(probe) != {"path", "phase", "overlays"}:
            raise ValueError("shadow probe needs path, phase and overlays")
        name, phase = required(probe, "path"), required(probe, "phase")
        layers = probe["overlays"]
        if (not name.endswith("/Shadow") or name in result or "*" in name or "?" in name
                or not isinstance(layers, list)
                or any(not isinstance(p, str) or not p.strip() or p != p.strip() for p in layers)
                or len(layers) != len(set(layers))):
            raise ValueError(f"{name}: invalid or duplicate shadow probe")
        if result and next(iter(result.values()))["phase"] != phase:
            raise ValueError("all probes in one state need the same phase")
        result[name] = probe
    return result


def shadow_panels(data):
    return [node["ink"] for name, node in data.items()
            if "/WindowLayer/" in name and name.endswith("/Panel")
            and isinstance(node, dict) and valid_rect(node.get("ink"))]


def shadow_sample(pixels, size, data, textures, panels, node, *, strict=False):
    """Return all usable spans, including the coordinates needed to reproduce a hit."""
    w, h = size
    l, b, r, _ = node["ink"]
    x, y = round((l+r)/2), round(h-b)
    radius = min(22, int((r-l)/4))
    sample = dict(center=[x, y], radius=radius, spans=[])
    if radius < 5 or x-radius < 0 or x+radius > w or not 3 <= y <= h-3:
        return dict(sample, hidden="off screen or too small")
    if any(inside([x-radius, h-y-3, x+radius, h-y+3], panel) for panel in panels):
        return dict(sample, hidden="behind a panel")
    spans = visible_shadow_spans(data, textures, node, h-y, x-radius, x+radius)
    if strict:
        # Even a partially covered band must leave ten uninterrupted pixels.
        for left, bottom, right, top in panels:
            if top <= h-y-3 or bottom >= h-y+3:
                continue
            spans = [(a, b) for start, stop in spans for a, b in (
                (start, min(stop, math.floor(left))), (max(start, math.ceil(right)), stop))
                     if b-a >= 10]
    for start, stop in spans:
        if stop-start < 10:
            continue
        mid = (start+stop)//2
        sample["spans"].append(dict(left=start, right=stop, x=mid,
                                    before=pixels[mid, y-1], after=pixels[mid, y],
                                    contrast=shadow_edge_contrast(pixels, y, start, stop)))
    if not sample["spans"]:
        sample["hidden"] = "no continuous visible span of 10 pixels"
    return sample


def shadow_interference(data, sample, subject, patterns, height):
    """Conservative bounds. Unknown order or alpha never cancels a contrast finding."""
    y = height - sample["center"][1]
    depth = subject.get("drawOrder")
    overlays, unknown = [], []
    atlas = data.get("shadowLayers", {})
    for name, layer in data.items():
        if layer is subject:
            continue
        # Square brackets form part of a captured instance ID, e.g. Wave[1].
        effect = any(name == p or fnmatchcase(name, p.replace("[", "[[]")) for p in patterns)
        opaque = isinstance(layer, dict) and layer.get("opaqueSprite") is True
        if not (effect or opaque):
            continue
        order = layer.get("drawOrder") if isinstance(layer, dict) else None
        ordered = type(order) is int and type(depth) is int and order >= 0 and depth >= 0
        if ordered and order < depth:
            continue
        if not isinstance(layer, dict) or not valid_rect(layer.get("ink")):
            unknown.append(name)
            continue
        l, b, r, t = layer["ink"]
        if (b >= y+3 or t <= y-3
                or not any(l < s["right"] and r > s["left"] for s in sample["spans"])):
            continue
        if opaque and (not ordered or order == depth or not isinstance(layer.get("texture"), str)
                       or layer["texture"] not in atlas):
            unknown.append(name)
        elif effect:
            overlays.append(name)
    return overlays, unknown


def shadow_probe_issues(data, name, probe, sample):
    node = data[name]
    source = node.get("source")
    if (type(node.get("drawOrder")) is not int or node["drawOrder"] < 0
            or not isinstance(source, list) or len(source) != 4
            or any(type(v) is not int or v < 0 for v in source) or min(source[2:]) < 1):
        yield f"{name}: require measured shadow depth and source rectangle"
    if data.get("motionPhase") != probe["phase"]:
        yield f"{name}: expected shadow phase {probe['phase']}"
    if sample.get("hidden"):
        yield f"{name}: {sample['hidden']}. Capture the visible edge in the same phase"
    layers, unknown = shadow_interference(data, sample, node, probe["overlays"], data["size"][1])
    if unknown:
        yield f"{name}: unknown projection or alpha for {', '.join(unknown[:4])}"
    if layers:
        yield (f"{name}: mixed shadow sample with {', '.join(layers[:4])}. "
               "Capture an unobstructed view in the same phase")


def geometry(path, measured):
    """An indexed capture supplies one parsed snapshot to all geometry checks."""
    if measured is not None:
        return measured
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=distinct_keys)


def frame_geometry(case, base, *, sync=False, image_bytes=None, measured=None):
    if not case.get("measurements"):
        if sync:
            raise ValueError("missing synchronized frame measurements")
        return None
    path = (base / required(case, "measurements")).resolve()
    if path != (base / required(case, "image")).with_suffix(".json").resolve():
        raise ValueError("measurements must accompany the same captured image")
    data = geometry(path, measured)
    if not isinstance(data, dict):
        raise ValueError("invalid frame geometry")
    if sync or "pngSha256" in data:
        frame = data.get("frame")
        if type(frame) is not int or frame < 0:
            raise ValueError("missing render frame in measurements")
        if sync or "frame" in case:
            if type(case.get("frame")) is not int or case["frame"] != frame:
                raise ValueError("capture and geometry refer to different render frames")
        if image_bytes is None:
            image_bytes = (base / required(case, "image")).read_bytes()
        if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("synchronized measurements require the original PNG")
        if data.get("pngSha256") != hashlib.sha256(image_bytes).hexdigest():
            raise ValueError("measured frame does not match the captured PNG bytes")
    return data


def edge_issues(rgb, case, spec, viewport, base, *, image_bytes=None, measured=None):
    """Report a flat gutter at an inset or a sharply truncated soft shadow."""
    w, h = rgb.size
    if [w, h] != viewport["size"]:
        return
    area = viewport.get("safeArea")
    rendered = case.get("rendered")
    has_backdrop = "background" in spec.get("art", {}) or (isinstance(rendered, dict) and "background" in rendered)
    if area and has_backdrop and valid_rect(area):
        # Image coordinates run down from the top. Test only bands ending at
        # the measured safe boundary, never arbitrary flat regions of the art.
        left, top, right, bottom = map(round, (area[0], h-area[3], area[2], h-area[1]))
        for side, depth, outer, inner in (
            ("top", top, (0, 0, w, top), (0, top, w, top+2)),
            ("bottom", h-bottom, (0, bottom, w, h), (0, bottom-2, w, bottom)),
            ("left", left, (0, 0, left, h), (left, 0, left+2, h)),
            ("right", w-right, (right, 0, w, h), (right-2, 0, right, h)),
        ):
            if depth < 4 or min(inner) < 0 or inner[2] > w or inner[3] > h:
                continue
            colors = rgb.crop(outer).getcolors(1)
            neighbor = rgb.crop(inner)
            if colors and neighbor.getcolors(1) != [(neighbor.width * neighbor.height, colors[0][1])]:
                yield f"background: flat {side} strip at the safe edge ({depth}px)"
    probes = shadow_contract(spec)
    sync = spec.get("frame_sync", False)
    if type(sync) is not bool:
        raise ValueError("frame_sync must be a boolean")
    data = frame_geometry(case, base, sync=sync, image_bytes=image_bytes, measured=measured)
    if data is None:
        return
    if probes:
        for field in ("revision", "state", "profile"):
            if required(case, field) != required(data, field):
                raise ValueError(f"{field} mismatch in shadow measurements")
        if data.get("size") != [w, h] or not all(type(v) is int for v in data["size"]):
            raise ValueError("shadow measurements have the wrong viewport")
        for name in probes:
            if not isinstance(data.get(name), dict) or not data[name].get("source"):
                yield f"{name}: planned shadow missing or no source"
    textures = shadow_layer_textures(data, base)
    # The lower edge of a tile behind a modal often crosses a *foreground*
    # glyph or button. Only measure portions that can actually be seen.
    panels = shadow_panels(data)
    pixels = rgb.load()
    worst = None
    for name, node in data.items():
        if not name.endswith("/Shadow") or not isinstance(node, dict) or not node.get("source"):
            continue
        if not valid_rect(node.get("ink")):
            raise ValueError(f"{name}: invalid shadow ink")
        sample = shadow_sample(pixels, (w, h), data, textures, panels, node)
        if name in probes:
            exposed = shadow_sample(pixels, (w, h), data, textures, panels, node, strict=True)
            yield from shadow_probe_issues(data, name, probes[name], exposed)
            # Also keep the original scan so narrowing a sample never hides a failure.
            if exposed != sample:
                sample["spans"].extend(exposed["spans"])
        for span in sample["spans"]:
            contrast = span["contrast"]
            if contrast and (worst is None or contrast > worst[0]):
                worst = contrast, name, span["x"], sample["center"][1]
    if worst:
        contrast, name, x, y = worst
        yield f"{name}: abrupt lower shadow edge at pixel ({x},{y}), contrast {contrast:.1f}"


def inspect(path, check=None):
    with Image.open(path) as im:
        im.load()
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, "black")
        bg.alpha_composite(rgba)
        rgb = bg.convert("RGB")
        if not ImageChops.difference(rgb, Image.new("RGB", im.size, rgb.getpixel((0, 0)))).getbbox():
            raise ValueError("blank or transparent frame")
        if check is not None:
            check(rgb)
        return list(im.size), hashlib.sha256(rgb.tobytes()).hexdigest()


def unique_map(rows, keys):
    result = {}
    for entry in rows:
        key = tuple(required(entry, k) for k in keys)
        if key in result:
            raise ValueError(f"duplicate entry {key}")
        result[key] = entry
    return result


DESIGN_CHECKS = ("alignment", "text", "safe_area", "overlays", "style")


def plan_key(plan):
    """Fingerprint planned coverage independently of revision and observed results."""
    for state in plan["states"]:
        shadow_contract(state)
        tutorial_pointer_contract(state)
        counter_rules(state)
    scope = {k: plan[k] for k in ("states", "profiles")}
    data = json.dumps(scope, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def chest_light(closed, phase, subject):
    """Screen for missing light outside the moving silhouette in composited frames."""
    x0, y0, x1, y1 = subject  # Pillow coordinates
    wing = round((x1 - x0) * .65)
    if wing < 8 or y1 - y0 < 16 or x0 < wing or x1 + wing > closed.width:
        raise ValueError("chest needs the full silhouette and space on both sides")
    delta = ImageChops.subtract(phase, closed)
    if sum(delta.histogram()[60:]) > closed.width * closed.height * .25:
        raise ValueError("broad flash or scene change during chest opening")
    coverage, spots, centers = [], [], []
    for side, left in enumerate((x0 - wing, x1)):
        # A fixed grid makes the measurement independent of capture resolution.
        patch = delta.crop((left, y0, left + wing, y1)).resize((64, 96), getattr(Image, "Resampling", Image).BOX)
        # A few isolated white stars should not count as a broad glow.
        broad = patch.filter(ImageFilter.MinFilter(13))
        coverage.append(sum(broad.histogram()[16:]) / (64 * 96))
        local = ImageChops.subtract(patch, patch.filter(ImageFilter.GaussianBlur(3)))
        points = {(x, y) for y in range(96) for x in range(64)
                  if patch.getpixel((x, y)) >= 60 and local.getpixel((x, y)) >= 28}
        count = 0
        while points:
            todo = [points.pop()]
            group = []
            while todo:
                x, y = todo.pop()
                group.append((x, y))
                for i in range(x - 1, x + 2):
                    for j in range(y - 1, y + 2):
                        if (i, j) in points:
                            points.remove((i, j))
                            todo.append((i, j))
            if 2 <= len(group) <= 180:
                count += 1
                centers.append((side, sum(x for x, y in group) / len(group), sum(y for x, y in group) / len(group)))
        spots.append(count)
    return coverage, spots, centers


def chest_issues(samples):
    peak, tail = samples
    issues = []
    if min(peak[0]) < .02:
        issues.append("no visible chest halo on both sides")
    if not min(peak[1]) or sum(peak[1]) < 4:
        issues.append("insufficient isolated highlights during chest opening")
    moved = sum(not any(s == side and math.hypot(x - u, y - v) < 3 for s, u, v in peak[2])
                for side, x, y in tail[2])
    if sum(tail[1]) < 2 or moved < 2:
        issues.append("missing or static chest sparkle trail")
    return issues


def reveal_frames(case, spec, profile, base, *, image_bytes=None):
    """Check that the subject visibly changes before the result becomes visible."""
    steps = spec["reveal_steps"]
    if (not isinstance(steps, list) or len(steps) < 4
            or not all(isinstance(s, str) and s.strip() for s in steps)
            or len(set(steps)) != len(steps)):
        raise ValueError("declare distinct start, transition, completion and result steps")
    reveal = case.get("reveal")
    if not isinstance(reveal, dict) or reveal.get("revision") != case.get("revision"):
        raise ValueError("missing or stale reveal evidence")
    frames, area = reveal.get("frames"), reveal.get("subject")
    if not isinstance(frames, list) or len(frames) != len(steps):
        raise ValueError("missing reveal steps")
    width, height = profile["size"]
    if (not valid_rect(area) or not all(type(v) is int for v in area)
            or area[0] < 0 or area[1] < 0 or area[2] > width or area[3] > height):
        raise ValueError("invalid reveal subject bounds")
    crop = (area[0], height-area[3], area[2], height-area[1])
    fx = spec.get("chest_fx")
    if "chest_fx" in spec and (not isinstance(fx, list) or len(fx) != 2
                               or any(stage not in steps[1:-1] for stage in fx)
                               or steps.index(fx[0]) >= steps.index(fx[1])):
        raise ValueError("chest_fx needs an ordered peak and tail before the result")
    samples = []
    last, seen, images, shots = -1, set(), set(), []
    for stage, item in zip(steps, frames):
        if not isinstance(item, dict) or item.get("stage") != stage:
            raise ValueError(f"expected reveal step {stage}")
        number = item.get("frame")
        if type(number) is not int or number <= last:
            raise ValueError(f"out-of-order reveal frame at {stage}")
        last = number
        final = stage == steps[-1]
        if item.get("result_visible") is not final:
            raise ValueError(f"incorrect result visibility at {stage}")
        path = (base / required(item, "image")).resolve()
        if final and path != (base / required(case, "image")).resolve():
            raise ValueError("result must be the reviewed capture")
        with Image.open(io.BytesIO(image_bytes) if final and image_bytes is not None else path) as im:
            if list(im.size) != profile["size"]:
                raise ValueError(f"wrong reveal frame size at {stage}")
            full = im.convert("RGBA")
            if fx and (stage == steps[0] or stage in fx):
                composite = Image.new("RGB", full.size, "black")
                composite.paste(full, mask=full.getchannel("A"))
                luma = composite.convert("L")
                if stage == steps[0]:
                    closed = luma
                else:
                    samples.append(chest_light(closed, luma, crop))
            image_key = hashlib.sha256(full.tobytes()).digest()
            if image_key in images:
                raise ValueError(f"repeated reveal frame at {stage}")
            images.add(image_key)
            region = full.crop(crop)
            rendered = Image.new("RGBA", region.size, "black")
            rendered.alpha_composite(region)
            digest = hashlib.sha256(rendered.tobytes()).digest()
        if not final and digest in seen:
            raise ValueError(f"unchanged reveal subject at {stage}")
        seen.add(digest)
        shots.append((stage, number, path))
    if fx:
        issues = chest_issues(samples)
        if issues:
            raise ValueError(", ".join(issues))
    return shots


def motion_issues(case, spec):
    """Prove moving ink clears protected text throughout each declared flight."""
    guards = spec.get("motion_guards")
    if guards is None:
        return
    if not isinstance(guards, dict) or not guards:
        raise ValueError("motion_guards must map each effect to the text it must clear")
    traces = case.get("motion_traces")
    for effect, protected in guards.items():
        if (not isinstance(effect, str) or not effect.strip() or not isinstance(protected, list)
                or not protected or not all(isinstance(k, str) and k.strip() for k in protected)
                or len(set(protected)) != len(protected)):
            raise ValueError("invalid motion guard or protected identifiers")
        trace = traces.get(effect) if isinstance(traces, dict) else None
        if not isinstance(trace, dict) or trace.get("revision") != case.get("revision"):
            yield f"{effect}: missing or stale motion trace"
            continue
        first, last = trace.get("first"), trace.get("last")
        samples = trace.get("frames")
        if (type(first) is not int or first < 0 or type(last) is not int or last-first < 2
                or not isinstance(samples, list) or len(samples) != last-first+1):
            yield f"{effect}: need all frames from appearance to arrival"
            continue
        seen = set()
        for index, row in enumerate(samples, first):
            if (not isinstance(row, dict) or type(row.get("frame")) is not int
                    or row["frame"] != index or not valid_rect(row.get("ink"))):
                yield f"{effect}: missing frame or invalid ink at {index}"
                break
            left, bottom, right, top = row["ink"]
            seen.add(tuple(row["ink"]))
            regions = row.get("protected")
            for name in protected:
                rect = regions.get(name) if isinstance(regions, dict) else None
                if not valid_rect(rect):
                    yield f"{effect}: missing {name} bounds at frame {index}"
                    break
                x0, y0, x1, y1 = rect
                width = min(right, x1) - max(left, x0)
                height = min(top, y1) - max(bottom, y0)
                if width > 0 and height > 0:
                    yield f"{effect} overlaps {name} at frame {index} ({width:.2f} x {height:.2f} px)"
                    break
            else:
                continue
            break
        else:
            if len(seen) < 2:
                yield f"{effect}: no movement measured"


def review_bounds(case, spec, profile):
    """Check declared visible regions, in bottom-left screen pixels after layout."""
    names = spec.get("controls")
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
        raise ValueError(f"{spec['id']}: declare controls that must remain visible together")
    if len(set(names)) != len(names):
        raise ValueError(f"{spec['id']}: duplicate control")
    width, height = profile["size"]
    safe = profile.get("safeArea", [0, 0, width, height])
    if not valid_rect(safe) or safe[0] < 0 or safe[1] < 0 or safe[2] > width or safe[3] > height:
        raise ValueError("invalid safeArea for viewport")
    bounds = case.get("bounds")
    visible = {}
    for name in names:
        rect = bounds.get(name) if isinstance(bounds, dict) else None
        if not valid_rect(rect):
            yield f"{name}: missing or invalid visible bounds"
            continue
        left, bottom, right, top = rect
        if left < safe[0] or bottom < safe[1] or right > safe[2] or top > safe[3]:
            yield f"{name}: outside safe area"
        for other, (x0, y0, x1, y1) in visible.items():
            if min(right, x1) > max(left, x0) and min(top, y1) > max(bottom, y0):
                yield f"{name} overlaps {other}"
        visible[name] = rect


def action_part_issues(case, spec, profile):
    """Verify the visible parts that promise a tap, including separate click surfaces."""
    plan = spec.get("action_parts")
    measured = case.get("action_parts")
    if not isinstance(plan, dict) or not plan or plan.keys() - set(spec["action_targets"]):
        yield "action_parts: declare a nonempty map of planned actions"
        return
    gaps = spec.get("action_part_gaps", {})
    if "action_part_gaps" in spec and (not isinstance(gaps, dict) or not gaps or gaps.keys() - plan.keys()):
        yield "action_part_gaps: name planned composite actions"
        return
    if not isinstance(measured, dict) or measured.keys() != plan.keys():
        yield "action_parts: missing measurements or unexpected actions"
        return
    safe = profile.get("safeArea", [0, 0, *profile["size"]])
    areas = list(case["action_hits"].items()) + list(case["action_visuals"].items())
    for name, parts in plan.items():
        if (not isinstance(parts, list) or not parts
                or not all(isinstance(p, str) and p.strip() for p in parts)
                or len(set(parts)) != len(parts)):
            yield f"action_parts.{name}: declare unique nonempty part IDs"
            continue
        rows = measured[name]
        if not isinstance(rows, dict) or rows.keys() != set(parts):
            yield f"action_parts.{name}: missing or unexpected parts"
            continue
        ink_owners = {}
        for part in parts:
            key = f"action_parts.{name}.{part}"
            row = rows[part]
            if not isinstance(row, dict) or row.keys() - {"ink", "target", "hit"}:
                yield f"{key}: invalid measurement"
                continue
            if row.get("target") != name:
                yield f"{key}: raycast did not reach {name}"
            ink = row.get("ink")
            hit = row.get("hit", case["action_hits"][name])
            if not inside(ink, case["action_visuals"][name]):
                yield f"{key}: missing ink or outside action visuals"
            else:
                owner = ink_owners.setdefault(tuple(ink), part)
                if owner != part:
                    yield f"{key}: identical ink bounds to {owner}"
            if not inside(hit, safe) or not inside(ink, hit):
                yield f"{key}: invalid hit area or ink outside hit area"
            elif "hit" in row:
                # Extra surfaces may overlap their own action, never another one.
                x0, y0, x1, y1 = hit
                for other, (a, b, c, d) in areas:
                    if name != other and min(x1, c) > max(x0, a) and min(y1, d) > max(y0, b):
                        yield f"{key}: hit area overlaps {other}"
                        break
                areas.append((name, hit))
        if name in gaps:
            face = case["action_visuals"][name]
            yield from part_gap_issues(name, parts, rows, gaps[name], face[3] - face[1])


def part_gap_issues(name, parts, rows, rules, height):
    """Measure edge-to-edge distance within a single action, in screen pixels."""
    key = f"action_part_gaps.{name}"
    if not isinstance(rules, list) or not rules:
        yield f"{key}: supply pairs of visible parts"
        return
    for rule in rules:
        if not isinstance(rule, list) or len(rule) != 4:
            yield f"{key}: expected [first, left|above, second, minimum]"
            continue
        first, direction, second, ratio = rule
        if (first not in parts or second not in parts or first == second
                or direction not in ("left", "above") or type(ratio) not in (int, float)
                or not 0 < ratio < 1):
            yield f"{key}: invalid parts, direction or clearance"
            continue
        if not all(isinstance(rows[p], dict) and valid_rect(rows[p].get("ink")) for p in (first, second)):
            continue  # action_part_issues already rejects missing or malformed ink.
        a, b = rows[first]["ink"], rows[second]["ink"]
        gap = b[0] - a[2] if direction == "left" else a[1] - b[3]
        if gap + 1e-6 < ratio * height:
            yield f"{key}: {first} {direction} {second}, gap {gap:g}px below {ratio * height:g}px"


def action_issues(case, spec, profile):
    """Check individual actions inside grouped controls, including expanded hit areas."""
    keys = ("action_targets", "action_visuals", "action_hits")
    if "action_part_gaps" in case:
        yield "action_part_gaps: clearance rules belong only in the state plan"
    check_parts = "action_parts" in spec or "action_parts" in case or "action_part_gaps" in spec
    if not check_parts and keys[0] not in spec and not any(k in case for k in keys[1:]):
        return
    names = spec.get("action_targets")
    if (not isinstance(names, list) or not names or
            not all(isinstance(n, str) and n.strip() for n in names)
            or len(set(names)) != len(names)):
        yield "declare a nonempty list of unique action_targets"
        return
    gap = spec.get("action_gap_px", 0)
    if type(gap) not in (int, float) or not math.isfinite(gap) or gap < 0:
        yield "invalid action_gap_px"
        return
    regions = []
    for field in keys[1:]:
        data = case.get(field)
        if not isinstance(data, dict) or set(data) != set(names):
            yield f"{field}: targets differ from the expected actions"
            return
        for issue in review_bounds({"bounds": data}, {"controls": names, "id": spec["id"]}, profile):
            yield f"{field}: {issue}"
        if not all(valid_rect(r) for r in data.values()):
            return
        regions.append(data)
    ink, hits = regions
    if check_parts:
        yield from action_part_issues(case, spec, profile)
    for i, name in enumerate(names):
        x0, y0, x1, y1 = ink[name]
        for other in names[:i]:
            a, b, c, d = ink[other]
            if 0 <= max(a-x1, x0-c, b-y1, y0-d) < gap:
                yield f"{name} and {other}: visual clearance below {gap}px"
        for other in names:
            a, b, c, d = hits[other]
            overlaps = min(x1, c) > max(x0, a) and min(y1, d) > max(y0, b)
            if name == other and not (a <= (x0+x1)/2 <= c and b <= (y0+y1)/2 <= d):
                yield f"{name}: visual center outside own hit area"
            if name != other and overlaps:
                yield f"{name}: visible control covered by {other} hit area"


def valid_rect(rect):
    return (isinstance(rect, list) and len(rect) == 4
            and all(type(v) in (float, int) and math.isfinite(v) for v in rect)
            and rect[0] < rect[2] and rect[1] < rect[3])


def design_issues(case, spec, locale):
    if case.get("locale") != locale:
        yield "observed locale differs from plan"
    checks = case.get("checks")
    for name in DESIGN_CHECKS:
        if not isinstance(checks, dict) or checks.get(name) != "pass":
            yield f"{name}: failed or unreviewed"
    # Width and height describe the complete art quad, before clipping. A viewport
    # is not that quad when cover or contain is in use.
    art = spec.get("art")
    if not isinstance(art, dict):
        raise ValueError(f"{spec['id']}: declare art source sizes or an empty object")
    for name, source in art.items():
        if not isinstance(source, list) or len(source) != 2 or not all(type(v) is int and v > 0 for v in source):
            raise ValueError(f"{name}: invalid source size")
        rendered = case.get("rendered")
        size = rendered.get(name) if isinstance(rendered, dict) else None
        if not isinstance(size, list) or len(size) != 2 or not all(
                type(v) in (float, int) and math.isfinite(v) and v > 0 for v in size):
            yield f"{name}: missing rendered size"
            continue
        sx, sy = size[0] / source[0], size[1] / source[1]
        if abs(sx - sy) > max(sx, sy) * 0.01:
            yield f"{name}: non-uniform artwork scale ({sx:.4g} vs {sy:.4g})"



def backdrop_issues(case, spec, profile):
    """Preserving aspect alone can still leave empty side bands on tablets."""
    if "background" not in spec["art"]:
        return
    rect = case.get("background_bounds")
    rendered = (case.get("rendered") or {}).get("background") if isinstance(case.get("rendered"), dict) else None
    if not valid_rect(rect):
        yield "background: missing artwork bounds before clipping"
        return
    if isinstance(rendered, list) and len(rendered) == 2:
        for measured, size in zip((rect[2] - rect[0], rect[3] - rect[1]), rendered):
            if type(size) in (float, int) and abs(measured - size) > 1:
                yield "background: bounds disagree with rendered size"
                break
    width, height = profile["size"]

    def covers(bounds):
        return bounds[0] <= 1 and bounds[1] <= 1 and bounds[2] >= width - 1 and bounds[3] >= height - 1

    if min(rect[2], width) <= max(0, rect[0]) or min(rect[3], height) <= max(0, rect[1]):
        yield "background: outside viewport"
    if covers(rect):
        return
    layer = case.get("underlay")
    if not isinstance(layer, dict) or not valid_rect(layer.get("bounds")) or not covers(layer["bounds"]):
        yield "background: uncovered viewport, verify the sides and top/bottom edges"
        return
    source = layer.get("source")
    if not isinstance(source, list) or len(source) != 2 or not all(type(v) is int and v > 0 for v in source):
        yield "underlay: missing original dimensions"
        return
    left, bottom, right, top = layer["bounds"]
    sx, sy = (right - left) / source[0], (top - bottom) / source[1]
    if abs(sx - sy) > max(sx, sy) * .01:
        yield "underlay: non-uniform artwork scale"


def inside(inner, outer, inset=0):
    return (valid_rect(inner) and valid_rect(outer) and inner[0] >= outer[0] + inset
            and inner[1] >= outer[1] + inset and inner[2] <= outer[2] - inset and inner[3] <= outer[3] - inset)


def tutorial_pointer_contract(spec):
    rule = spec.get("tutorial_pointer")
    if "tutorial_pointer" not in spec or rule is False:
        return rule
    if (not isinstance(rule, dict) or set(rule) != {"target", "max_angle"}
            or not isinstance(rule["target"], str) or rule["target"] not in spec.get("controls", ())
            or type(rule["max_angle"]) not in (int, float) or not 0 < rule["max_angle"] <= 90):
        raise ValueError("tutorial pointer must name a planned control and angle within 90 degrees")
    return rule


def tutorial_pointer_issues(case, spec, profile):
    rule = tutorial_pointer_contract(spec)
    measured = case.get("tutorial_pointer")
    if rule is None:
        if "tutorial_pointer" in case:
            yield "tutorial pointer needs a rule in the state plan"
        return
    if rule is False:
        if measured is not False:
            yield "tutorial pointer must be absent"
        return
    target = rule["target"]
    if not isinstance(measured, dict) or measured.get("handler") != target:
        yield f"tutorial pointer does not reach the {target} handler"
        return
    bounds = case.get("bounds")
    visible = bounds.get(target) if isinstance(bounds, dict) else None
    hit = measured.get("hit")
    safe = profile.get("safeArea", [0, 0, *profile["size"]])
    if not inside(visible, safe) or not inside(hit, safe):
        yield "tutorial pointer target has no visible and hittable bounds inside the safe area"
        return
    tip, base = measured.get("tip"), measured.get("base")
    if not all(isinstance(p, list) and len(p) == 2 and
               all(type(v) in (int, float) and math.isfinite(v) for v in p) for p in (tip, base)):
        yield "tutorial pointer needs visible finger base and tip coordinates"
        return
    x, y = tip
    if not all(a < x < c and b < y < d for a, b, c, d in (visible, hit)):
        yield f"tutorial pointer tip misses the visible or tappable bounds of {target}"
        return
    l, b, r, t = safe
    if not (l <= base[0] <= r and b <= base[1] <= t):
        yield "tutorial pointer base is outside the safe area"
        return
    a, b, c, d = visible
    dx, dy = x - base[0], y - base[1]
    aim_x, aim_y = (a + c) / 2 - base[0], (b + d) / 2 - base[1]
    magnitude = math.hypot(dx, dy) * math.hypot(aim_x, aim_y)
    if magnitude == 0 or (dx * aim_x + dy * aim_y) / magnitude < math.cos(math.radians(rule["max_angle"])):
        yield f"tutorial pointer points away from {target}"


def scroll_issues(case, spec, profile):
    """Count unique fully rendered pages, independent of initial scroll direction."""
    if "scroll_pages" not in spec:
        return
    pages = spec["scroll_pages"]
    if (not isinstance(pages, list) or not pages
            or not all(isinstance(p, str) and p.strip() for p in pages)
            or len(set(pages)) != len(pages)):
        raise ValueError("declare unique scroll page IDs")
    trace = case.get("scroll_trace")
    if (not isinstance(trace, dict) or trace.get("revision") != case.get("revision")
            or not isinstance(trace.get("frames"), list)):
        yield "missing or stale scroll trace"
        return
    last, seen = -1, set()
    expected = set(pages)
    safe = profile.get("safeArea", [0, 0, *profile["size"]])
    for sample in trace["frames"]:
        number = sample.get("frame") if isinstance(sample, dict) else None
        if type(number) is not int or number <= last:
            yield "invalid or unordered scroll frame"
            return
        last = number
        view, rows = sample.get("viewport"), sample.get("pages")
        if (not inside(view, safe) or not isinstance(rows, dict) or not rows
                or not expected.issuperset(rows)):
            yield f"invalid viewport or pages at scroll frame {number}"
            return
        # Apply the same visible-ink and overlap rules as for stationary controls.
        errors = review_bounds({"bounds":rows}, {"id":spec["id"], "controls":list(rows)},
                               dict(profile, safeArea=view))
        for error in errors:
            yield f"scroll frame {number}: {error}"
            return
        seen.update(rows)
    if seen != expected:
        missing = ", ".join(sorted(expected - seen)[:5])
        yield f"scroll: {len(seen)}/{len(expected)} pages visible, missing {missing}"


def centred(inner, outer, axes=(0, 1)):
    return all(abs((inner[i] + inner[i+2] - outer[i] - outer[i+2]) / 2) <= 1 for i in axes)


def icon_ink(path, quad):
    """Project the actual alpha silhouette of an upright icon into bottom-left screen pixels."""
    with Image.open(path) as image:
        if "A" not in image.getbands():
            raise ValueError("need a transparent icon layer")
        box = image.getchannel("A").getbbox()
        if not box:
            raise ValueError("empty icon layer")
        x, y, right, top = quad
        sx, sy = (right - x) / image.width, (top - y) / image.height
        if abs(sx - sy) > .01 * max(sx, sy):
            raise ValueError("non-uniform icon scale")
        # A mask touching a quad edge already has an exact coordinate. A scale
        # round trip can otherwise turn a flush edge into a one-ULP overflow.
        return [x + sx * box[0],
                y if box[3] == image.height else top - sy * box[3],
                right if box[2] == image.width else x + sx * box[2],
                top - sy * box[1]]


def counter_rules(spec, profiles=None):
    rules = spec.get("counter_groups", {})
    if not isinstance(rules, dict):
        raise ValueError("counter_groups must map controls to rules")
    required_fields = {"order", "insets", "gap"}
    for name, rule in rules.items():
        if (name not in spec["controls"] or not isinstance(rule, dict)
                or not required_fields <= rule.keys() <= required_fields | {"icon_value_gap_px"}):
            raise ValueError(f"{name}: invalid counter group contract")
        order, ratios, gap = rule["order"], rule["insets"], rule["gap"]
        if (not isinstance(order, list) or not order or not all(isinstance(k, str) and k.strip() for k in order)
                or len(set(order)) != len(order) or not isinstance(ratios, list) or len(ratios) != 2
                or not all(type(v) in (float, int) and 0 < v < .5 for v in (*ratios, gap))):
            raise ValueError(f"{name}: invalid counter order, insets or gap")
        if "icon_value_gap_px" not in rule:
            continue
        limits = rule["icon_value_gap_px"]
        if not isinstance(limits, dict) or not limits:
            raise ValueError(f"{name}: specify pixel gap ranges by viewport")
        if profiles is not None:
            planned = {"x".join(map(str, profiles[target]["size"])) for target in spec.get("profiles", profiles)}
            if limits.keys() - planned:
                raise ValueError(f"{name}: pixel gap viewport is outside the state plan")
        for size, limits_px in limits.items():
            if (not re.fullmatch(r"[1-9][0-9]*x[1-9][0-9]*", size)
                    or not isinstance(limits_px, list) or len(limits_px) != 2
                    or not all(type(v) in (int, float) for v in limits_px)
                    or not 0 < limits_px[0] <= limits_px[1] <= int(size.split("x", 1)[0])):
                raise ValueError(f"{name}: invalid icon and value pixel gap range")
    return rules


def counter_group_issues(case, spec, profile):
    """Check visible icon/number rows as one group inside the actual rim."""
    rules = counter_rules(spec)
    measured = case.get("counter_groups", {})
    if not isinstance(measured, dict):
        raise ValueError("counter_groups must map controls to measured rows")
    if set(measured) - set(rules):
        yield "counter_groups: unplanned counter measurement"
    safe = profile.get("safeArea", [0, 0, *profile["size"]])
    viewport = "x".join(map(str, profile["size"]))
    for name, rule in rules.items():
        order, ratios, gap = rule["order"], rule["insets"], rule["gap"]
        pixel_range = rule.get("icon_value_gap_px", {}).get(viewport)
        group = measured.get(name)
        if not isinstance(group, dict) or not isinstance(group.get("items"), dict):
            yield f"{name}: missing counter group"
            continue
        if "icon_value_gap_px" in group:
            yield f"{name}: pixel gap rules belong only in the state plan"
        items, inner = group["items"], group.get("inner")
        if set(items) != set(order):
            yield f"{name}: visible rewards differ from planned row"
            continue
        plate = (case.get("bounds") or {}).get(name)
        clip = group.get("clip_bounds", safe)
        if (not inside(plate, safe) or not inside(inner, plate) or not centred(inner, plate)
                or not inside(inner, clip)):
            yield f"{name}: clipped or off-centre counter interior"
            continue
        width, height = inner[2] - inner[0], inner[3] - inner[1]
        pad_x, pad_y = ratios[0] * width, ratios[1] * height
        previous = first = None
        for key in order:
            part = items[key]
            value = part.get("value") if isinstance(part, dict) else None
            if (not isinstance(value, str) or not re.search(r"\d", value) or "<" in value or ">" in value
                    or not valid_rect(part.get("icon_ink")) or not valid_rect(part.get("ink"))):
                yield f"{name}.{key}: missing visible icon or value"
                break
            for tag in ("icon_ink", "ink"):
                rect = part[tag]
                left, bottom, right, top = rect
                if first is None:
                    first = left
                if (min(left - inner[0], inner[2] - right) + 1e-6 < pad_x
                        or min(bottom - inner[1], inner[3] - top) + 1e-6 < pad_y):
                    yield f"{name}.{key}.{tag}: counter too close to the inner rim"
                if not centred(rect, inner, (1,)):
                    yield f"{name}.{key}.{tag}: counter off the vertical centre"
                if tag == "ink" and pixel_range is not None:
                    low, high = pixel_range
                    actual = left - previous
                    if not low - 1e-6 <= actual <= high + 1e-6:
                        yield (f"{name}.{key}: icon/value gap {actual:.2f} px outside "
                               f"{low:g} to {high:g} px at {viewport}")
                elif previous is not None and left - previous + 1e-6 < gap * height:
                    yield f"{name}.{key}.{tag}: insufficient counter gap or overlap"
                previous = right
        else:
            offset = (first + previous - inner[0] - inner[2]) / 2
            if abs(offset) > 1:
                yield f"{name}: visible counter group off centre by {offset:.2f} px"


def counter_frame(case, controls, size, base, *, image_bytes, measured):
    data = frame_geometry(case, base, sync=True, image_bytes=image_bytes, measured=measured)
    if data.get("size") != size or any(data.get(field) != case[field] for field in ("state", "profile", "revision")):
        raise ValueError("counter measurements refer to a different state, profile, revision or viewport")
    for field in ("bounds", "counter_groups"):
        captured, observed = data.get(field), case.get(field)
        if not isinstance(captured, dict) or not isinstance(observed, dict):
            raise ValueError(f"missing synchronized counter {field}")
        for name in controls:
            if name not in captured or captured[name] != observed.get(name):
                raise ValueError(f"{name}: counter evidence differs from the synchronized {field}")
    return data


def layout_issues(case, spec, profile, base):
    """Measure nested visual elements separately from the non-overlapping controls."""
    safe = profile.get("safeArea", [0, 0, *profile["size"]])
    bounds = case.get("bounds") or {}
    controls = set(spec["controls"])
    boosters = controls & {"hint", "shuffle"}
    pairs = controls & {"matches", "pairs"}
    expected = {
        "centered_text": set(),
        "tips": {n for n in controls if n.split("-")[-1] in ("tip", "tooltip", "toast")},
        "hud": {"level", "score"} | pairs if "score" in controls and pairs else set(),
        "badges": boosters | {n for n in controls if n.split("-")[-1] in ("badge", "counter", "count", "plus", "+")},
        "icons": boosters | {n for n in controls if n.split("-")[-1] == "icon"},
    }
    # A row with optional rewards replaces a single automatically inferred
    # numeric badge. Explicit badge measurements still apply to the same ID.
    if isinstance(spec.get("counter_groups"), dict):
        for name in spec["counter_groups"]:
            if name.split("-")[-1] in ("count", "counter"):
                expected["badges"].discard(name)
    if spec["id"] == "ftue-2" and boosters == {"hint", "shuffle"}:
        expected["tips"].add("hint-tip")
    insets = spec.get("label_insets", {})
    if not isinstance(insets, dict):
        raise ValueError(f"{spec['id']}: label_insets must map controls to horizontal and vertical ratios")
    for name, pair in insets.items():
        if (name not in controls or not isinstance(pair, list) or len(pair) != 2
                or not all(type(v) in (int, float) and 0 <= v < .5 for v in pair) or not any(pair)):
            raise ValueError(f"{spec['id']}: invalid label_insets for {name}")
        expected["centered_text"].add(name)
    measure = spec.get("measure", {})
    if not isinstance(measure, dict) or measure.keys() - expected.keys():
        raise ValueError(f"{spec['id']}: invalid measurement roles")
    for role, names in expected.items():
        extra = measure.get(role, [])
        if not isinstance(extra, list) or not all(isinstance(n, str) and n.strip() for n in extra):
            raise ValueError(f"{spec['id']}: invalid measure.{role}")
        items = case.get(role, {})
        if not isinstance(items, dict) or not all(isinstance(v, dict) for v in items.values()):
            raise ValueError(f"{spec['id']}: invalid {role} measurements")
        for name in sorted((names | set(extra)) - items.keys()):
            yield f"{role}.{name}: missing measurement"

    for name, caption in case.get("centered_text", {}).items():
        button = bounds.get(name)
        slot = caption.get("slot", button)
        ink = caption.get("ink")
        if (not inside(button, safe) or not inside(slot, button) or not inside(ink, slot)
                or not inside(ink, caption.get("clip_bounds", safe))):
            yield f"{name}: text or slot outside measured control"
            continue
        if not centred(ink, slot):
            yield f"{name}: visible text off centre"
        if name in insets:
            if "slot" not in caption:
                yield f"{name}: measure the label slot inside the border"
            for axis, ratio in enumerate(insets[name]):
                low, high = slot[axis], slot[axis + 2]
                room = min(ink[axis] - low, high - ink[axis + 2])
                needed = (high - low) * ratio
                if room + 1e-6 < needed:
                    yield f"{name}: {'xy'[axis]} label inset {room:.2f} px below {needed:.2f} px"
        for badge_id, badge in case.get("badges", {}).items():
            plate = badge.get("plate")
            if (valid_rect(plate) and min(ink[2], plate[2]) > max(ink[0], plate[0])
                    and min(ink[3], plate[3]) > max(ink[1], plate[1])):
                yield f"{name}: badge {badge_id} overlaps visible text"

    for name, tip in case.get("tips", {}).items():
        panel, text = tip.get("panel"), tip.get("text")
        if not inside(panel, safe) or not inside(text, panel):
            yield f"{name}: invalid or clipped tip panel or text"
        elif not centred(panel, safe, (0,)) or not centred(text, panel):
            yield f"{name}: tip panel or text off centre"
        if name in controls and not inside(panel, bounds.get(name)):
            yield f"{name}: tip outside measured bounds"

    sizes, baselines = [], []
    for name, label in case.get("hud", {}).items():
        size, baseline, ink = label.get("font_px"), label.get("baseline"), label.get("ink")
        if (not all(type(v) in (float, int) and math.isfinite(v) for v in (size, baseline))
                or size <= 0 or not inside(ink, safe, 1) or not ink[1] - 1 <= baseline <= ink[3]
                or (name in controls and not inside(ink, bounds.get(name)))):
            yield f"{name}: invalid HUD text metrics or clipped glyphs"
            continue
        sizes.append(size)
        baselines.append(baseline)
    if sizes and max(sizes) - min(sizes) > 1:
        yield f"HUD text sizes differ: {sizes} px"
    if baselines and max(baselines) - min(baselines) > 1:
        yield f"HUD baselines differ: {baselines} px"

    for name, badge in case.get("badges", {}).items():
        button = badge.get("button", bounds.get(name))
        plate, ink = badge.get("plate"), badge.get("ink")
        value = badge.get("value")
        if name.split("-")[-1] in ("plus", "+") and value != "+":
            yield f"{name}: expected visible +"
        if (not isinstance(value, str) or not value.strip() or not inside(button, safe)
                or not inside(plate, safe, 1) or not inside(plate, button, 1) or not inside(ink, plate, 1)
                or not inside(plate, badge.get("clip_bounds", safe))
                or (name in boosters and not inside(plate, bounds.get(name), 1))):
            yield f"{name}: missing or clipped counter, require padding inside screen, button and plate"
        elif not centred(ink, plate):
            yield f"{name}: counter or plus off centre"

    for name, icon in case.get("icons", {}).items():
        slot, quad = icon.get("slot"), icon.get("quad")
        if (not valid_rect(quad) or not inside(slot, safe)
                or (name in controls and not inside(slot, bounds.get(name)))):
            yield f"{name}: invalid icon quad or slot"
            continue
        try:
            ink = icon_ink(base / required(icon, "mask"), quad)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            yield f"{name}: invalid icon mask: {exc}"
            continue
        if not inside(ink, icon.get("clip_bounds", safe)):
            yield f"{name}: icon silhouette cut by a parent mask"
        elif not inside(ink, slot) or not centred(ink, slot):
            yield f"{name}: icon silhouette clipped or off centre: {ink}"


def verify_pairs(profiles):
    """Keep the original Android scope intact while auditing Unity separately."""
    suffixes = set()
    for name in profiles:
        target, _, suffix = name.partition("-")
        if target not in ("gameview", "android") or not suffix or suffix != suffix.strip():
            raise ValueError(f"{name}: require gameview-<id> and android-<id> profiles")
        suffixes.add(suffix)
    for suffix in sorted(suffixes):
        pair = [f"{target}-{suffix}" for target in ("gameview", "android")]
        for name in pair:
            if name not in profiles:
                raise ValueError(f"missing paired profile {name}")
        editor, device = (profiles[name] for name in pair)
        if any(editor[key] != device[key] for key in ("size", "locale")):
            raise ValueError(f"{suffix}: paired size or locale differs")
    if len(suffixes) < 4:
        raise ValueError("require at least four paired GameView and Android profiles")


def measured_cutout(case, profile, base, *, measured=None):
    return measured_viewport(case, profile, base, cutout=True, measured=measured)


def measured_viewport(case, profile, base, *, cutout, measured=None):
    """Match the live platform inset and the laid-out safe root to this exact frame."""
    path = (base / required(case, "measurements")).resolve()
    if path != (base / required(case, "image")).with_suffix(".json").resolve():
        raise ValueError("cutout measurements must accompany the same captured image")
    data = geometry(path, measured)
    if not isinstance(data, dict):
        raise ValueError("invalid cutout geometry")
    width, height = profile["size"]
    if data.get("size", [data.get("width"), data.get("height")]) != [width, height]:
        raise ValueError("wrong cutout viewport size")
    for field in ("revision", "state", "profile"):
        if required(data, field) != required(case, field):
            raise ValueError(f"cutout measurement {field} mismatch")
    area = data.get("reportedSafeArea", data.get("safeArea"))
    if not valid_rect(area) or not inside(area, [0, 0, width, height]):
        raise ValueError("platform safe area outside the captured viewport")
    if cutout and max(area[0], area[1], width - area[2], height - area[3]) < 1:
        raise ValueError("full viewport cannot demonstrate a cutout")
    if "safeArea" in profile and profile["safeArea"] != area:
        raise ValueError("measured inset differs from the frozen profile")
    root = data.get("safe")
    if not valid_rect(root) or any(abs(a-b) > 1 for a, b in zip(area, root)):
        raise ValueError("safe root differs from the reported platform area")
    return area


def overlay_issues(case, rules, profile, base, *, sweep=(), measured=None):
    """Check specified visible layers even when the background cannot receive input."""
    def regions(patterns, mandatory):
        if not isinstance(patterns, list) or not patterns:
            raise ValueError("declare nonempty overlay and protected path lists")
        result = {}
        for pattern in patterns:
            if not isinstance(pattern, str) or not pattern.strip():
                raise ValueError("invalid overlay path pattern")
            matches = [key for key, node in data.items() if isinstance(node, dict)
                       and fnmatchcase(key, pattern)]
            if mandatory and not matches:
                raise ValueError(f"missing visible region: {pattern}")
            for name in matches:
                ink = data[name].get("ink")
                if not valid_rect(ink):
                    raise ValueError(f"invalid visible bounds: {name}")
                result[name] = ink
        return result

    path = (base / required(case, "measurements")).resolve()
    if path != (base / required(case, "image")).with_suffix(".json").resolve():
        raise ValueError("measurements must accompany the same captured image")
    data = geometry(path, measured)
    if not isinstance(data, dict) or data.get("size") != profile["size"]:
        raise ValueError("wrong measurement size")
    for field in ("revision", "state", "profile"):
        if field in data and data[field] != case[field]:
            raise ValueError(f"measurement {field} mismatch")
    # Keep every named state strict. A shared overlay on another screen can
    # appear above only a subset of the original controls.
    required_rules = list(rules.items())
    pairs = required_rules + [pair for pair in sweep if pair not in required_rules]
    for index, (issue, rule) in enumerate(pairs):
        if not isinstance(rule, dict) or set(rule) != {"overlays", "protect"} or not issue.strip():
            raise ValueError("invalid overlay guard")
        mandatory = index < len(required_rules)
        front = regions(rule["overlays"], mandatory)
        if not front:
            continue
        back = regions(rule["protect"], mandatory)
        if front.keys() & back.keys():
            raise ValueError(f"{issue}: a region cannot guard itself")
        for name, (x0, y0, x1, y1) in front.items():
            for target, (a, b, c, d) in back.items():
                width, height = min(x1, c) - max(x0, a), min(y1, d) - max(y0, b)
                if width > 0 and height > 0:
                    yield f"{issue}: {name} overlaps {target} ({width:.2f} x {height:.2f} px)"


def named_icon_keys(plan):
    """Logical controls are not truncated Transform paths, even in a packed file."""
    return {state["id"]: {key for key in (*state.get("controls", []),
                                          *state.get("measure", {}).get("icons", []))
                          if "/" not in key} for state in plan["states"]}


def restore_icon_paths(plan):
    """Expand only capture icon paths before comparing with the original control IDs."""
    if "pathPrefix" not in plan:
        return plan
    prefix = plan["pathPrefix"]
    if not isinstance(prefix, str) or not prefix.startswith("/") or not prefix.endswith("/") or len(prefix) < 3:
        raise ValueError("invalid icon pathPrefix")
    names = named_icon_keys(plan)
    restored = []
    for row in plan["captures"]:
        if "icons" in row:
            icons = row["icons"]
            if not isinstance(icons, dict) or any(not name or name.startswith("/") for name in icons):
                raise ValueError("invalid compact icon path")
            reserved = names[row["state"]]
            row = dict(row, icons={(name if name in reserved else prefix + name): icon
                                   for name, icon in icons.items()})
        restored.append(row)
    result = dict(plan, captures=restored)
    del result["pathPrefix"]
    return result


POINTER_INPUTS = {"click", "tap", "swipe"}
ROUTE_INPUTS = POINTER_INPUTS | {"back", "input", "scroll"}


def interaction_contract(intent, state, profile):
    """Resolve the frozen target for this profile, never from the observed trace."""
    if not isinstance(intent, dict) or set(intent) != {"group", "phase", "inputs", "result"}:
        raise ValueError(f"{state}: declare interaction group, phase, inputs and result")
    group = required(intent, "group")
    phase = intent["phase"]
    steps = intent["inputs"]
    if phase not in ("before", "after") or not isinstance(steps, list) or not steps:
        raise ValueError(f"{state}: invalid interaction phase or empty inputs")
    wanted = []
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError(f"{state}: invalid interaction input")
        kind = required(step, "type")
        if kind == "back" and set(step) == {"type", "detail"}:
            wanted.append((kind, None, required(step, "detail")))
            continue
        fields = {"click": (), "tap": ("cell",), "swipe": ("cell", "to")}.get(kind)
        if fields is None or set(step) != {"type", "handler", *fields}:
            raise ValueError(f"{state}: invalid interaction input {kind}")
        handler = step["handler"]
        if isinstance(handler, dict):
            handler = handler.get(profile)
        if not isinstance(handler, str) or not handler.startswith("/") or not handler.strip("/ "):
            raise ValueError(f"{state}: require exact interaction handler for {profile}")
        cells = []
        for field in fields:
            cell = step[field]
            if not isinstance(cell, list) or len(cell) != 2 or any(type(n) is not int for n in cell):
                raise ValueError(f"{state}: invalid interaction {field}")
            cells.append(f"{cell[0]},{cell[1]}")
        detail = handler if not cells else f"{cells[0]} ->" + (f" {cells[1]}" if len(cells) == 2 else "")
        wanted.append((kind, handler, detail))
    if not any(kind in POINTER_INPUTS for kind, _, _ in wanted):
        raise ValueError(f"{state}: interaction needs a measured pointer action")
    result = intent["result"]
    if not isinstance(result, dict):
        raise ValueError(f"{state}: invalid interaction result")
    kind = required(result, "type")
    if kind == "capture" and set(result) == {"type", "state", "screen"}:
        target = required(result, "state")
        if (phase == "before") != (target == state):
            raise ValueError(f"{state}: expected capture conflicts with interaction phase")
        detail = f"{target} root={required(result, 'screen')} active=True predicate=True"
    elif (set(result) == {"type", "detail"} and kind not in ROUTE_INPUTS
          and kind not in {"ray", "fixture", "capture", "capture-begin", "route-begin", "route-end", "audio"}):
        detail = required(result, "detail")
    else:
        raise ValueError(f"{state}: require an observed effect or capture as interaction result")
    return group, phase, wanted, (kind, detail)


def capture_marker(log, index):
    """Keep both ends of a capture so a different visit cannot supply the outcome."""
    events = log["events"][index-1:index+1]
    return log["session"], tuple((e["group"], e["seq"], e["frame"], e["type"], e["detail"],
                                  e.get("utc")) for e in events)


def check_capture_marker(case, log, frame, capture, group):
    events = log["events"]
    session = required(log, "session")
    profile = case["profile"]
    if (case.get("session", session) != session or frame.get("session", session) != session
            or log.get("profile", profile) != profile or frame.get("actionGroup") != group
            or events[0]["group"] != group or any(
                e.get("profile", profile) != profile or e.get("session", session) != session
                or (0 < i < len(events)-1 and e["type"] in ("route-begin", "route-end"))
                for i, e in enumerate(events))):
        raise ValueError("interaction profile, session or route mismatch")
    begin = events[capture-1]
    if (begin["type"] != "capture-begin" or begin["detail"] != case["state"]
            or type(frame.get("seq")) is not int or begin["seq"] != frame["seq"]
            or begin["frame"] != frame["frame"]):
        raise ValueError("interaction capture marker mismatch")
    # Older exporters put the session only in the trace and profile only in geometry.
    # Require their common UTC capture interval as an independent join in that format.
    if "session" not in frame or "profile" not in log or "utc" in frame:
        def instant(item):
            utc = required(item, "utc")
            match = re.fullmatch(r"(.{19})(?:\.(\d{1,9}))?Z", utc)
            if not match:
                raise ValueError("invalid interaction capture time")
            return datetime.fromisoformat(match[1]), (match[2] or "").ljust(9, "0")

        if not instant(begin) <= instant(frame) <= instant(events[capture]):
            raise ValueError("interaction capture time mismatch")


def check_interaction(log, capture, contract, receivers):
    """Only the visit immediately adjoining this screenshot can prove the interaction."""
    _, phase, wanted, result = contract
    events = log["events"]
    barriers = {"fixture", "capture", "capture-begin", "route-begin", "route-end"}
    if phase == "before":
        end = capture - 1
        start = 1 + max(i for i in range(end) if events[i]["type"] in barriers)
    else:
        start = capture + 1
        end = next(i for i in range(start, len(events)) if events[i]["type"] in barriers)
    actions = [i for i in range(start, end) if events[i]["type"] in ROUTE_INPUTS]
    if phase == "before":
        actions = actions[-len(wanted):]
    if len(actions) < len(wanted):
        raise ValueError(f"missing planned input {phase} capture in this fixture")
    for i, (kind, handler, detail) in zip(actions, wanted):
        event = events[i]
        if (event["type"] != kind or required(event, "detail") != detail
                or (handler is not None and receivers.get(i) != handler)):
            raise ValueError(f"expected {kind} {handler or detail} {phase} capture in this fixture")
    # A later action must not lend its outcome to an earlier one.
    last = actions[len(wanted)-1]
    stop = actions[len(wanted)] if len(actions) > len(wanted) else end
    if result[0] == "capture":
        if (stop == end and events[end]["type"] == "capture-begin"
                and events[end+1]["type"] == "capture" and events[end+1]["detail"] == result[1]
                and events[end]["frame"] == events[end+1]["frame"]
                and result[1].startswith(events[end]["detail"] + " root=")):
            return capture_marker(log, end+1)
    elif any((e["type"], e["detail"]) == result for e in events[last+1:stop]):
        return
    raise ValueError(f"missing interaction result {result[0]} after planned input in this fixture")


def validate_unity_trace(case, trace, base, profile, contract=None, *, linked=False, measured=None):
    """Check the frame-bound Unity event export, including the actual UI raycast target."""
    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=distinct_keys)

    image = (base / required(case, "image")).resolve()
    measurement = (base / required(case, "measurements")).resolve()
    if trace != image.with_suffix(".trace.json") or measurement != image.with_suffix(".json"):
        raise ValueError("use the screenshot's own trace and geometry")
    log, frame = read(trace), geometry(measurement, measured)
    number = case["frame"]
    if (type(number) is not int or number < 0 or log["frame"] != number or frame["frame"] != number
            or log["geometry"] != measurement.name or log["source"] != case["revision"]
            or any(frame[key] != case[key] for key in ("state", "profile", "revision"))
            or [frame["width"], frame["height"]] != profile["size"]):
        raise ValueError("trace, frame or capture identity mismatch")
    screen = required(log, "actual")
    if (frame["screen"] != screen or frame["errors"] != []
            or any(frame[key] is not True for key in ("complete", "active", "condition"))):
        raise ValueError("inactive or incomplete Unity destination")
    events = log["events"]
    if (not isinstance(events, list) or not events or events[0]["type"] != "route-begin"
            or events[-1]["type"] != "route-end"):
        raise ValueError("incomplete interaction route")
    expected = f"{case['state']} root={screen} active=True predicate=True"
    previous = None
    captures = []
    receivers = {}
    for index, event in enumerate(events):
        kind = event["type"]
        if (event["group"] != events[0]["group"] or type(event["frame"]) is not int
                or type(event["seq"]) is not int or (previous and (
                    event["seq"] <= previous["seq"] or event["frame"] < previous["frame"]))):
            raise ValueError("inconsistent interaction event order")
        if kind in {"case-failure", "route-failure", "console-error", "level-failed", "failed"}:
            raise ValueError(f"{kind} in interaction trace")
        if kind == "capture" and event["frame"] == number and event["detail"] == expected:
            captures.append(index)
        if kind in ("click", "swipe") or ((contract or linked) and kind == "tap"):
            if not previous or previous["type"] != "ray" or previous["frame"] != event["frame"]:
                raise ValueError(f"{kind} without matching ray at frame {event['frame']}")
            target, sep, hit = required(previous, "detail").rpartition(" top=")
            target, at, position = target.rpartition(" @")
            point = re.fullmatch(r"\(([0-9]+(?:\.[0-9]+)?),\s*([0-9]+(?:\.[0-9]+)?)\)", position)
            if not point or any(float(n) >= size for n, size in zip(point.groups(), profile["size"])):
                raise ValueError(f"{kind} has invalid screen coordinates at frame {event['frame']}")
            if (not sep or not at or not target or (kind == "click" and target != event["detail"])
                    or not (hit == target or hit.startswith(target + "/"))):
                raise ValueError(f"{kind} hit a different control at frame {event['frame']}")
            if contract and (previous.get("handler", target) != target or event.get("handler", target) != target
                             or (hit != target and "handler" not in previous and "handler" not in event)):
                raise ValueError(f"{kind} requires the measured handler for the ray hit")
            receivers[index] = target
        previous = event
    if len(captures) != 1 or not receivers:
        raise ValueError("require a unique matching capture and a measured input on the route")
    if contract or linked:
        if contract:
            required(case, "session")
        group = contract[0] if contract else required(frame, "actionGroup")
        check_capture_marker(case, log, frame, captures[0], group)
        outcome = check_interaction(log, captures[0], contract, receivers) if contract else None
        return capture_marker(log, captures[0]), outcome


def check_input_policy(state, item, states, strict):
    if "passive" in item:
        required(item, "passive")
        if {"interaction", "action", "destination", "test"} & item.keys():
            raise ValueError(f"{state}: passive state cannot declare an action or interaction")
    elif strict:
        if "interaction" not in item:
            raise ValueError(f"{state}: declare interaction or give a passive reason")
        required(item, "action")
        required(item, "destination")
        if "test" in item:
            raise ValueError(f"{state}: keep NUnit XML separate from an interaction")
        result = item["interaction"]["result"]
        if result["type"] == "capture":
            target = required(result, "state")
            if (target,) not in states:
                raise ValueError(f"{state}: include result capture {target} in the strict plan")


class PlayerIndex:
    """Pin the bytes used by this audit. Eligibility for display is a separate check."""

    def __init__(self, manifest):
        self.root = manifest.absolute().parent
        self.entries, self.sources, self.errors = {}, {}, []
        # Reuse the offline path check for links, junctions and Windows stream names.
        self.safe = runpy.run_path(str(Path(__file__).with_name("android-launcher-preflight.py")))["safe"]

    @staticmethod
    def stamp(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink

    def read(self, path, *, recheck=False):
        path = path.absolute()
        if self.root not in path.parents or (not recheck and path in self.sources):
            raise ValueError(f"expected a unique file under {self.root}: {path}")
        self.safe(path)
        initial = self.stamp(path.lstat())
        with path.open("rb") as stream:
            if self.stamp(os.fstat(stream.fileno())) != initial:
                raise ValueError(f"file changed before reading: {path}")
            payload = stream.read()
            if self.stamp(os.fstat(stream.fileno())) != initial or len(payload) != initial[2]:
                raise ValueError(f"file changed during reading: {path}")
        identity = initial, hashlib.sha256(payload).hexdigest()
        if recheck:
            if self.sources[path] != identity:
                raise ValueError(f"file changed during audit: {path}")
        else:
            self.sources[path] = identity
        return payload

    def capture(self, base, case, spec, size):
        path = base / required(case, "image")
        if not case.get("measurements"):
            self.errors.append(f"{path}: missing adjacent measurements")
            return None, None
        side = base / required(case, "measurements")
        if path.suffix.lower() != ".png" or side != path.with_suffix(".json"):
            raise ValueError(f"{path}: require original PNG and adjacent measurements")
        encoded, raw = self.read(path), self.read(side)
        measured = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=distinct_keys)
        try:
            self.record(path, case, spec, size, encoded, measured)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            # A packaging problem must not hide other findings from the sheet.
            self.errors.append(f"{path}: {exc}")
        return encoded, measured

    def record(self, path, case, spec, size, encoded, measured):
        item = dict(sha256=self.sources[path][1], measurements_sha256=self.sources[path.with_suffix(".json")][1],
                    state=case["state"], profile=case["profile"], revision=case["revision"], size=size)
        if (not isinstance(measured, dict) or measured.get("size") != size
                or any(type(v) is not int for v in measured["size"])
                or any(measured.get(k) != item[k] or item[k] != required(case, k)
                       for k in ("revision", "state", "profile"))):
            raise ValueError("wrong measurement state, profile, revision or size")
        if spec.get("frame_sync") or "frame" in case or "frame" in measured or "pngSha256" in measured:
            number = measured.get("frame")
            if (type(number) is not int or number < 0 or measured.get("pngSha256") != item["sha256"]
                    or type(case.get("frame", number)) is not int or case.get("frame", number) != number):
                raise ValueError("inconsistent frame or PNG hash")
            item["frame"] = number
        if not any("/" in k and isinstance(v, dict) and valid_rect(v.get("ink")) for k, v in measured.items()):
            raise ValueError("missing measured visual tree")
        if any(k != "shadowLayers" and isinstance(v, dict) and "path" in v and not isinstance(v["path"], str)
               for k, v in measured.items()):
            raise ValueError("invalid measured node path")
        for source in (spec, case):
            if "exclude_paths" in source:
                paths = source["exclude_paths"]
                if not isinstance(paths, list) or any(not isinstance(p, str) or not p.strip() for p in paths):
                    raise ValueError("invalid exclude_paths")
                item.setdefault("exclude_paths", []).extend(paths)
        with Image.open(io.BytesIO(encoded)) as im:
            if im.format != "PNG" or list(im.size) != size:
                raise ValueError("wrong PNG format or dimensions")
            im.verify()
        self.entries[path.relative_to(self.root).as_posix()] = item

    def create(self, path, payload):
        path = path.absolute()
        self.safe(path, missing=True)
        with path.open("xb") as stream:
            self.safe(path)
            created = os.fstat(stream.fileno())
            if not os.path.samestat(path.lstat(), created):
                raise ValueError(f"output path changed: {path}")
            stream.write(payload)
        return created

    def owns_index(self, path, created, payload):
        self.safe(path)
        with path.open("rb") as stream:
            return (os.path.samestat(created, os.fstat(stream.fileno()))
                    and stream.read(len(payload)+1) == payload and os.path.samestat(created, path.lstat()))

    def check_sources(self):
        for source, (stamp, _) in self.sources.items():
            self.safe(source)
            if self.stamp(source.lstat()) != stamp:
                raise ValueError(f"file changed during audit: {source}")

    def write(self, path, count):
        if not count or len(self.entries) != count:
            raise ValueError("incomplete player index")
        payload = json.dumps(self.entries, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")
        path = path.absolute()
        self.safe(path.parent, folder=True)
        # Only remove private staging. No check can make unlinking a public name safe.
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".player-index-") as folder:
            staged = Path(folder) / path.name
            created = self.create(staged, payload)
            # Recheck original bytes even if a writer restored both mtime and length.
            for source in self.sources:
                self.read(source, recheck=True)
            self.check_sources()
            if not self.owns_index(staged, created, payload):
                raise ValueError(f"index changed during staging: {path}")
            self.safe(path, missing=True)
            # Both operations fail atomically if a competing writer took the name.
            if os.name == "nt":
                os.rename(staged, path)
            else:
                os.link(staged, path)
        self.check_sources()
        if not self.owns_index(path, created, payload):
            raise ValueError(f"index changed during publication: {path}")
        print(f"Player index: {count} pairs sha256={hashlib.sha256(payload).hexdigest()} - {path}")


def audit(plan, base, *, redesign=False, gameview_only=False, overlay_guards=None, sweep_overlays=False,
          cutout_profiles=(), require_interactions=False, player_index=None, inherited_profiles=None):
    plan = restore_icon_paths(plan)
    revision = required(plan, "revision")
    profiles = plan["profiles"]
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("profiles must be a nonempty object")
    contract_profiles = {**(inherited_profiles or {}), **profiles}
    if gameview_only:
        if not redesign:
            raise ValueError("--gameview-only requires --redesign")
        if not re.fullmatch("[0-9a-f]{40}", plan["revision"]):
            raise ValueError("GameView requires a full lowercase Git revision")
        verify_pairs(profiles)
    expected, contracts, links = {}, {}, {}
    states = unique_map(plan["states"], ["id"])
    for key in cutout_profiles:
        if not redesign or key not in profiles or (gameview_only and not key.startswith("gameview-")):
            raise ValueError(f"{key}: choose an active redesign cutout profile")
    if overlay_guards is not None and (not isinstance(overlay_guards, dict) or not overlay_guards
            or any((name,) not in states for name in overlay_guards)):
        raise ValueError("declare supplemental overlay guards for planned states")
    sweep = []
    for (state,), item in states.items():
        if shadow_contract(item) and not redesign:
            raise ValueError(f"{state}: planned shadow probes require --redesign")
        check_input_policy(state, item, states, require_interactions)
        tutorial_pointer_contract(item)
        rules = {}
        for source in (item.get("overlay_guards", {}), (overlay_guards or {}).get(state, {})):
            if not isinstance(source, dict) or rules.keys() & source.keys():
                raise ValueError(f"{state}: invalid or duplicate overlay guard")
            rules.update(source)
        if (state in (overlay_guards or {}) and not overlay_guards[state]
                or "overlay_guards" in item and not item["overlay_guards"]):
            raise ValueError(f"{state}: empty overlay guards")
        if rules:
            item = dict(item, overlay_guards=rules)
            if gameview_only or sweep_overlays:
                for pair in rules.items():
                    if pair not in sweep:
                        sweep.append(pair)
        if "test" in item:
            required(item, "test")
            if "interaction" in item:
                raise ValueError(f"{state}: interaction needs a Unity event trace. Keep NUnit XML in a separate state")
        if "action" in item or "destination" in item or "test" in item or "interaction" in item:
            required(item, "action")
            required(item, "destination")
        targets = item.get("profiles", list(profiles))
        if not isinstance(targets, list) or not targets:
            raise ValueError(f"{state}: no profiles")
        if set(cutout_profiles) - set(targets):
            raise ValueError(f"{state}: missing cutout profile")
        if gameview_only and set(targets) != profiles.keys():
            raise ValueError(f"{state}: require every GameView and Android profile")
        counter_rules(item, contract_profiles)
        for profile in targets:
            if (state, profile) in expected or not isinstance(profile, str) or not profile.strip():
                raise ValueError(f"{state}: invalid or duplicate profile {profile}")
            required(profiles[profile], "locale")
            size = profiles[profile]["size"]
            if not isinstance(size, list) or len(size) != 2 or not all(type(v) is int and v > 0 for v in size):
                raise ValueError(f"invalid capture size for {profile}")
            if "interaction" in item:
                intent = item["interaction"]
                contracts[state, profile] = interaction_contract(intent, state, profile)
                if intent["phase"] == "after" and intent["result"]["type"] == "capture":
                    target = required(intent["result"], "state")
                    if (target,) in states:
                        links[state, profile] = target, profile
            expected[state, profile] = item
    if not expected:
        raise ValueError("empty review plan")
    captures = unique_map(plan.get("captures", []), ["state", "profile"])
    extras = captures.keys() - expected.keys()
    if extras:
        raise ValueError(f"unplanned captures {sorted(extras)}")
    if gameview_only:
        expected = {key: spec for key, spec in expected.items() if key[1].startswith("gameview-")}
    # Resolve every reference before checking captures so plan order cannot hide a copy.
    references, errors, fingerprints = {}, {}, {}
    for spec in expected.values():
        if "reference" not in spec:
            continue
        path = (base / required(spec, "reference")).resolve()
        if path in references or path in errors:
            continue
        try:
            size, digest = inspect(path)
            references[path] = digest
            fingerprints[tuple(size), digest] = path
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            errors[path] = f"invalid reference: {exc}"
    seen, rows, test_runs, markers = {}, [], {}, {}
    linked = set(links.values())
    for key, spec in expected.items():
        state, profile = key
        case = captures.get(key, {})
        issues = []
        row = dict(state=state, profile=profile, locale=profiles[profile]["locale"],
                   note=str(case.get("note", "")), issues=issues)
        rows.append(row)
        if spec.get("reference"):
            ref = (base / required(spec, "reference")).resolve()
            if ref in errors:
                issues.append(errors[ref])
            else:
                row["reference"] = ref
        if not case:
            issues.append("capture missing")
            continue
        if isinstance(case.get("measurements"), str) and case["measurements"].strip():
            row["measurements"] = (base / case["measurements"].strip()).resolve()
        viewport = profiles[profile]
        encoded = measured = None
        if player_index is not None:
            encoded, measured = player_index.capture(base, case, spec, viewport["size"])
        if profile in cutout_profiles:
            try:
                viewport = dict(viewport, safeArea=measured_cutout(case, viewport, base, measured=measured))
            except (OSError, ValueError, UnicodeError) as exc:
                issues.append(f"invalid cutout evidence: {exc}")
        if sweep or "overlay_guards" in spec:
            try:
                issues.extend(overlay_issues(case, spec.get("overlay_guards", {}), profiles[profile], base,
                                             sweep=sweep, measured=measured))
            except (OSError, ValueError, UnicodeError) as exc:
                issues.append(f"invalid overlay evidence: {exc}")
        issues.extend(action_issues(case, spec, viewport))
        issues.extend(tutorial_pointer_issues(case, spec, viewport))
        issues.extend(scroll_issues(case, spec, viewport))
        issues.extend(motion_issues(case, spec))
        if "chest_fx" in spec and "reveal_steps" not in spec:
            issues.append("chest_fx requires ordered reveal_steps")
        if "reveal_steps" in spec:
            try:
                row["reveal"] = reveal_frames(case, spec, profiles[profile], base, image_bytes=encoded)
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                issues.append(f"invalid reveal: {exc}")
        if redesign:
            issues.extend(design_issues(case, spec, profiles[profile]["locale"]))
            issues.extend(review_bounds(case, spec, viewport))
            issues.extend(backdrop_issues(case, spec, profiles[profile]))
        if "counter_groups" in spec or "counter_groups" in case:
            if not redesign:
                issues.extend(review_bounds(case, spec, viewport))
            issues.extend(counter_group_issues(case, spec, viewport))
        if gameview_only or (profile in cutout_profiles and profile.startswith("gameview-")):
            if case.get("target") != "gameview":
                issues.append("expected target gameview")
            issues.extend(layout_issues(case, spec, viewport, base))
        if case.get("revision") != revision:
            issues.append("stale or unknown revision")
        dimensions = "x".join(map(str, viewport["size"]))
        pixel_counters = [name for name, rule in spec.get("counter_groups", {}).items()
                          if dimensions in rule.get("icon_value_gap_px", {})]
        try:
            path = (base / required(case, "image")).resolve()
            if encoded is None and (pixel_counters or redesign and spec.get("frame_sync")):
                encoded = path.read_bytes()
            def check_edges(rgb):
                snapshot = measured
                if pixel_counters:
                    snapshot = counter_frame(case, pixel_counters, viewport["size"], base,
                                             image_bytes=encoded, measured=measured)
                if redesign:
                    issues.extend(edge_issues(rgb, case, spec, viewport, base, image_bytes=encoded, measured=snapshot))
            size, digest = inspect(io.BytesIO(encoded) if encoded is not None else path, check_edges)
            row.update(image=path, size=size, digest=digest)
            if size != profiles[profile]["size"]:
                issues.append(f"actual {size}, expected {profiles[profile]['size']}")
            original = fingerprints.get((tuple(size), digest))
            if original:
                issues.append(f"matches reference pixels ({original.name}), verify original runtime capture")
            previous = seen.setdefault((tuple(size), digest), key)
            reason = case.get("duplicate_reason")
            if previous != key and not (isinstance(reason, str) and reason.strip()):
                issues.append(f"identical to {previous}, explain or recapture")
            elif previous != key:
                row["duplicate"] = f"Same frame as {previous}: {reason}"
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            issues.append(f"invalid capture: {exc}")
        if "interaction" in case or "passive" in case:
            issues.append("declare interaction or passive in the frozen state")
        if "destination" in spec:
            destination = required(spec, "destination")
            row["route"] = f"{required(spec, 'action')} → {destination}"
            if case.get("observed") != destination:
                issues.append(f"unexpected destination: {case.get('observed')}")
        if "destination" in spec or key in linked:
            proof = case.get("trace")
            if not isinstance(proof, str) or not (base / proof).is_file():
                issues.append("interaction trace missing")
            else:
                trace = (base / proof).resolve()
                if not trace.stat().st_size or trace == row.get("image") or trace in references:
                    issues.append("interaction trace empty or same as frame")
                else:
                    row["trace"] = trace
                    if (key in contracts or key in linked
                            or trace.name.endswith(".trace.json") and ("frame" in case or "measurements" in case)):
                        try:
                            markers[key] = validate_unity_trace(case, trace, base, viewport, contracts.get(key),
                                                                linked=key in linked, measured=measured)
                        except (OSError, KeyError, TypeError, AttributeError, ValueError, UnicodeError) as exc:
                            issues.append(f"invalid Unity trace: {exc}")
                    if "test" in spec:
                        test = spec["test"]
                        try:
                            if trace not in test_runs:
                                test_runs[trace] = ET.parse(trace).findall(".//test-case")
                            matches = [t for t in test_runs[trace] if t.get("fullname") == test]
                            if len(matches) != 1 or matches[0].get("result") != "Passed":
                                issues.append(f"expected exactly one passing test: {test}")
                        except (OSError, ET.ParseError) as exc:
                            issues.append(f"invalid NUnit trace: {exc}")
        issue = review_note_issue(case.get("note"))
        if issue:
            issues.append(issue)
        if case.get("review") != "pass" or not isinstance(case.get("note"), str) or not row["note"].strip():
            issues.append("visual review failed or pending")
    # Resolve links after every profile has been validated, regardless of state order.
    for row in rows:
        key = row["state"], row["profile"]
        if key in links and key in markers:
            peer = markers.get(links[key])
            if not peer or markers[key][1] != peer[0]:
                row["issues"].append(f"interaction result differs from linked capture {links[key][0]}")
    return rows


def link(path, folder):
    try:
        return quote(Path(os.path.relpath(path, folder)).as_posix(), safe="/")
    except ValueError:  # different Windows drive
        return path.as_uri()


def render(rows, revision, folder, *, gameview_only=False, handoff_block=None):
    failed = sum(bool(row["issues"]) for row in rows)
    title = "GameView only · Android pending" if gameview_only else "UI review"
    html = ["""<!doctype html><meta charset="utf-8"><title>Unity UI review</title>
<style>body{background:#121719;color:#eef6fa;font:15px/1.5 system-ui;margin:2rem}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:18px}
article{background:#202a30;padding:16px;border-top:4px solid #45c9aa;overflow-wrap:anywhere}
.bad{border-color:#ff8869}strong{display:block;color:#ffaf94}
section{display:flex;gap:8px}a{flex:1;color:#94d8ff;min-width:0}img{width:100%;height:440px;object-fit:contain}
h2{font-size:18px;margin:0}p{margin:.5em 0}</style>""",
            f"<h1>{title} · {escape(revision)}</h1><p>{len(rows)} planned · {failed} incomplete or flagged</p>"]
    if handoff_block:
        html.append(f"<p><strong>{escape(handoff_block)}</strong></p>")
    html.append("<main>")
    for row in rows:
        flag = "bad" if row["issues"] else "ok"
        html.append(f'<article class="{flag}"><h2>{escape(row["state"])}</h2>')
        html.append(f'<p>{escape(row["profile"])} · {escape(row["locale"])} · {row.get("size", "")}</p><section>')
        for field in ("reference", "image"):
            if field in row:
                url = link(row[field], folder)
                html.append(f'<a href="{url}">{field}<img loading="lazy" src="{url}" alt="{field}"></a>')
        html.append("</section>" + escape(row.get("route", "")))
        for stage, number, path in row.get("reveal", []):
            html.append(f' · <a href="{link(path, folder)}">{escape(stage)} #{number}</a>')
        if "trace" in row:
            html.append(f' · <a href="{link(row["trace"], folder)}">trace</a>')
        html.append(f'<p>{escape(row["note"])}</p>')
        if "duplicate" in row:
            html.append(f'<p>{escape(row["duplicate"])}</p>')
        html.extend(f"<strong>{escape(error)}</strong>" for error in row["issues"])
        html.append("</article>")
    return "\n".join(html) + "</main>\n"


def add_cutout_options(parser):
    parser.add_argument("--cutout-review", type=Path, help="additional simulator manifest outside the frozen matrix")
    parser.add_argument("--cutout-key", help="previously frozen scope key for the additional inset run")


def audit_cutout(plan, path, key, guards=None, apk_sha256=None, *, player_index=None):
    """Reuse the frozen states on a real simulator size absent from the paired scope."""
    if path is None and key is None:
        return []
    if not path or not key:
        raise ValueError("provide --cutout-review and --cutout-key together")
    raw = path.read_bytes() if player_index is None else player_index.read(path)
    extra = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=distinct_keys)
    if plan_key(extra) != key or extra["states"] != plan["states"]:
        raise ValueError("cutout plan changed or states differ from the main plan")
    if extra["revision"] != plan["revision"] or not re.fullmatch("[0-9a-f]{40}", extra["revision"]):
        raise ValueError("stale cutout review revision")
    profiles = extra["profiles"]
    locales = {item["locale"] for item in plan["profiles"].values()}
    if not profiles or any(not name.startswith("gameview-") or name in plan["profiles"]
                           or spec["locale"] not in locales for name, spec in profiles.items()):
        raise ValueError("require additional GameView cutout profiles in a planned locale")
    primary_sizes = [item["size"] for item in plan["profiles"].values()]
    if any(item["size"] in primary_sizes for item in profiles.values()):
        raise ValueError("use --cutout-profile for an existing viewport")
    for case in extra.get("captures", []):
        if apk_sha256 and case.get("apk_sha256") != apk_sha256:
            raise ValueError("cutout capture is not paired with the tested APK")
    return audit(extra, path.resolve().parent, redesign=True, overlay_guards=guards,
                 sweep_overlays=True, cutout_profiles=set(profiles), player_index=player_index,
                 inherited_profiles=plan["profiles"])


def print_failures(rows, compact):
    """Deduplicate console evidence only. Keep the report and gate unchanged."""
    if not compact:
        for row in rows:
            print(row["state"], row["profile"], " | ".join(row["issues"]))
        return
    groups = {}
    for row in rows:
        for issue in dict.fromkeys(row["issues"]):
            if ": abrupt lower shadow edge at pixel" in issue:
                key = "abrupt lower shadow edge"
            elif issue.startswith("background: flat "):
                key = issue.split(" (")[0]
            else:
                key = issue
            count, profiles, example = groups.setdefault(key, [0, set(), (row["state"], row["profile"], issue)])
            profiles.add(row["profile"])
            groups[key][0] = count + 1
    for count, profiles, example in groups.values():
        print(f"{count} findings / {len(profiles)} profiles. Example", *example)


# la_store.MAX_TASK_ATTACHMENTS. The optional audit-only slot never counts
# as room for a regular upload. Use the live card's limit on older servers.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--redesign", action="store_true", help="require visual checks and measured art proportions")
    parser.add_argument("--require-interactions", action="store_true",
                        help="require a frozen interaction or passive reason on every state")
    parser.add_argument("--gameview-only", action="store_true",
                        help="audit every pre-build GameView case in a paired --redesign plan")
    parser.add_argument("--overlay-guards", type=Path, help="additional protected regions by planned state")
    add_cutout_options(parser)
    parser.add_argument("--cutout-profile", action="append", default=[],
                        help="require platform insets and matching safe root on every state of this profile")
    parser.add_argument("--compact", action="store_true", help="group repeated console findings, preserve all HTML evidence")
    parser.add_argument("--atlas-ready", action="store_true",
                        help="check developer handoff format, byte limit and attachment capacity")
    parser.add_argument("--atlas-limit", type=int,
                        help="reported project attachment_limit, excluding the audit slot (legacy offline fallback 100)")
    parser.add_argument("--atlas-card", type=Path, help="one current task_work_get items response with counters")
    parser.add_argument("--atlas-task-id", help="expected task ID for --atlas-card")
    parser.add_argument("--atlas-occupied", type=int, help="current attachment count from task_work_get")
    parser.add_argument("--atlas-pending", type=int, help="remaining developer uploads before QA")
    parser.add_argument("--plan-key", help="reject changes to the previously reviewed plan SHA-256")
    parser.add_argument("--player-index", type=Path,
                        help="write a new paired PNG/JSON inventory for verified-preview.py after a full GameView audit")
    parser.add_argument("--out", type=Path, help="local .html file, defaults to manifest stem")
    args = parser.parse_args()
    output = args.out or args.manifest.with_suffix(".gameview.html" if args.gameview_only else ".html")
    try:
        if output.suffix.lower() != ".html" or output.resolve() == args.manifest.resolve():
            raise ValueError("choose a separate .html output")
        player_index = None
        if args.player_index:
            if not (args.redesign and args.gameview_only and args.plan_key):
                raise ValueError("--player-index requires --redesign --gameview-only and --plan-key")
            if args.player_index.suffix.lower() != ".json":
                raise ValueError("choose a new .json file for --player-index")
            player_index = PlayerIndex(args.manifest)
            for target in (args.player_index, output):
                if player_index.safe(target.absolute(), missing=True):
                    raise ValueError(f"choose new --player-index and --out paths, file exists: {target}")
        handoff_block = None
        counts = (args.atlas_occupied, args.atlas_limit)
        if any(v is not None for v in (*counts, args.atlas_pending, args.atlas_card, args.atlas_task_id)):
            if not args.atlas_ready or args.atlas_pending is None:
                raise ValueError("use --atlas-ready and --atlas-pending for attachment planning")
            budget = runpy.run_path(str(Path(__file__).with_name("evidence-preflight.py")))
            if args.atlas_card is not None or args.atlas_task_id is not None:
                if not args.atlas_card or not args.atlas_task_id or any(v is not None for v in counts):
                    raise ValueError("use --atlas-card and --atlas-task-id without manual attachment counts")
                page = budget["read_snapshot"](args.atlas_card)
                status = budget["page_capacity"](page, args.atlas_task_id, args.atlas_pending)
            else:
                if args.atlas_limit is None and any(k in os.environ for k in ("LA_GAMEVIEW_REVISION", "LA_GAMEVIEW_REVIEW")):
                    raise ValueError("paired handoff needs --atlas-card or the actual --atlas-limit for this project")
                limit = budget["LEGACY_ATLAS_TASK_LIMIT"] if args.atlas_limit is None else args.atlas_limit
                status = budget["capacity"](args.atlas_occupied, limit, args.atlas_pending)
            handoff_block = status["handoff_block"]
        elif args.atlas_ready:
            handoff_block = ("LogicAtlas handoff blocked. Supply --atlas-card and --atlas-task-id "
                             "or --atlas-occupied, plus --atlas-pending to check attachment capacity.")
        data = args.manifest.read_bytes() if player_index is None else player_index.read(args.manifest)
        if args.atlas_ready:
            if not (args.redesign and args.gameview_only and args.plan_key):
                raise ValueError("--atlas-ready requires --redesign --gameview-only and --plan-key")
            if not re.search(r"(?:^|[ ._-])gameview-review\.json$", args.manifest.name, re.I):
                raise ValueError("use a gameview-review.json filename for LogicAtlas")
            if len(data) > 4 * 1024 * 1024:
                raise ValueError(f"LogicAtlas GameView manifest is {len(data)} bytes (limit 4194304). "
                                 "Compact JSON without dropping measurements and rerun before upload.")
        plan = json.loads(data.decode("utf-8-sig"), object_pairs_hook=distinct_keys)
        del data
        if args.redesign or args.plan_key:
            identity = plan_key(plan)
            if args.plan_key and args.plan_key != identity:
                raise ValueError("review plan changed")
        base = args.manifest.resolve().parent
        guards = None
        if args.overlay_guards:
            guards = json.loads(args.overlay_guards.read_text(encoding="utf-8-sig"), object_pairs_hook=distinct_keys)
            if not guards:
                raise ValueError("empty supplemental overlay guards")
        rows = audit(plan, base, redesign=args.redesign, gameview_only=args.gameview_only, overlay_guards=guards,
                     cutout_profiles=args.cutout_profile, require_interactions=args.require_interactions,
                     player_index=player_index)
        if (args.cutout_review or args.cutout_key is not None) and not (args.gameview_only and args.plan_key):
            raise ValueError("supplemental cutout review requires a frozen GameView plan")
        extra = audit_cutout(plan, args.cutout_review, args.cutout_key, guards, player_index=player_index)
        evidence = {row.get(field) for row in rows + extra for field in ("reference", "trace", "image", "measurements")}
        if args.cutout_review:
            evidence.add(args.cutout_review.resolve())
        if args.gameview_only:
            # The editor sheet must also preserve Android evidence outside this pass.
            for case in plan.get("captures", []):
                for field in ("trace", "image", "measurements"):
                    if isinstance(case.get(field), str):
                        evidence.add((base / case[field].strip()).resolve())
                if case.get("target") == "gameview":
                    for icon in case.get("icons", {}).values():
                        if isinstance(icon.get("mask"), str):
                            evidence.add((base / icon["mask"].strip()).resolve())
        for case in plan.get("captures", []):
            reveal = case.get("reveal")
            if isinstance(reveal, dict):
                for frame in reveal.get("frames", []):
                    if isinstance(frame, dict) and isinstance(frame.get("image"), str):
                        evidence.add((base / frame["image"].strip()).resolve())
        target = output.resolve()
        linked_output = target.is_file() and target.stat().st_nlink > 1
        if target in evidence or (linked_output and any(
                path and path.is_file() and target.samefile(path) for path in evidence)):
            raise ValueError("output must not replace evidence")
        html = render(rows + extra, plan["revision"], output.resolve().parent,
                      gameview_only=args.gameview_only, handoff_block=handoff_block)
        if player_index is None:
            output.write_text(html, encoding="utf-8")
        else:
            player_index.create(output, html.encode("utf-8"))
            if player_index.errors:
                raise ValueError("incomplete player index: " + " | ".join(player_index.errors))
            if not handoff_block and not any(row["issues"] for row in rows + extra):
                player_index.write(args.player_index, len(rows) + len(extra))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, SyntaxError,
            Image.DecompressionBombError) as exc:
        print(f"Invalid review input: {exc}", file=sys.stderr)
        return 2
    failed = [r for r in rows if r["issues"]]
    extra_bad = [r for r in extra if r["issues"]]
    if extra:
        print_failures(extra_bad, args.compact)
        print(f"Additional cutout coverage: {len(extra)-len(extra_bad)}/{len(extra)} key={args.cutout_key}")
    print_failures(failed, args.compact)
    scope = "GameView only, Android pending. " if args.gameview_only else ""
    print(f"{scope}Evidence: {len(rows)-len(failed)}/{len(rows)} complete - {output}")
    if args.gameview_only:
        # verify_pairs and per-state coverage guarantee exactly one Android peer per row.
        ui = f"{identity}:{2 * len(rows)}"
        print(f"UI plan: ui={ui}")
        if handoff_block:
            print(handoff_block, file=sys.stderr)
            return 2
        if extra_bad:
            return 1
        if not failed:
            print(f"GameView-Review: rev={plan['revision']} ui={ui} passed={len(rows)} failed=0 skipped=0")
    elif args.redesign:
        print(f"UI plan: ui={identity}:{len(rows)}")
        if not failed:
            print(f"UI-Review: rev={plan['revision']} ui={identity}:{len(rows)} passed={len(rows)} failed=0")
    return int(bool(failed))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    sys.exit(main())
