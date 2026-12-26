"""Build a local HTML review sheet and audit declared UI evidence. Python 3.9+, Pillow."""
import argparse
import hashlib
from html import escape
import json
import math
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from urllib.parse import quote

from PIL import Image, ImageChops


def required(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {key}")
    return value.strip()


def inspect(path):
    with Image.open(path) as im:
        im.load()
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, "black")
        bg.alpha_composite(rgba)
        rgb = bg.convert("RGB")
        if not ImageChops.difference(rgb, Image.new("RGB", im.size, rgb.getpixel((0, 0)))).getbbox():
            raise ValueError("blank or transparent frame")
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
    scope = {k: plan[k] for k in ("states", "profiles")}
    data = json.dumps(scope, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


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


def audit(plan, base, *, redesign=False):
    revision = required(plan, "revision")
    profiles = plan["profiles"]
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("profiles must be a nonempty object")
    expected = {}
    for (state,), item in unique_map(plan["states"], ["id"]).items():
        if "test" in item:
            required(item, "test")
        if "action" in item or "destination" in item or "test" in item:
            required(item, "action")
            required(item, "destination")
        targets = item.get("profiles", list(profiles))
        if not isinstance(targets, list) or not targets:
            raise ValueError(f"{state}: no profiles")
        for profile in targets:
            if (state, profile) in expected or not isinstance(profile, str) or not profile.strip():
                raise ValueError(f"{state}: invalid or duplicate profile {profile}")
            required(profiles[profile], "locale")
            size = profiles[profile]["size"]
            if not isinstance(size, list) or len(size) != 2 or not all(type(v) is int and v > 0 for v in size):
                raise ValueError(f"invalid capture size for {profile}")
            expected[state, profile] = item
    if not expected:
        raise ValueError("empty review plan")
    captures = unique_map(plan.get("captures", []), ["state", "profile"])
    extras = captures.keys() - expected.keys()
    if extras:
        raise ValueError(f"unplanned captures {sorted(extras)}")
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
    seen, rows, test_runs = {}, [], {}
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
        if redesign:
            issues.extend(design_issues(case, spec, profiles[profile]["locale"]))
            issues.extend(review_bounds(case, spec, profiles[profile]))
            issues.extend(backdrop_issues(case, spec, profiles[profile]))
        if case.get("revision") != revision:
            issues.append("stale or unknown revision")
        try:
            path = (base / required(case, "image")).resolve()
            size, digest = inspect(path)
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
        if "destination" in spec:
            destination = required(spec, "destination")
            row["route"] = f"{required(spec, 'action')} → {destination}"
            if case.get("observed") != destination:
                issues.append(f"unexpected destination: {case.get('observed')}")
            proof = case.get("trace")
            if not isinstance(proof, str) or not (base / proof).is_file():
                issues.append("interaction trace missing")
            else:
                trace = (base / proof).resolve()
                if not trace.stat().st_size or trace == row.get("image") or trace in references:
                    issues.append("interaction trace empty or same as frame")
                else:
                    row["trace"] = trace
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
        if case.get("review") != "pass" or not isinstance(case.get("note"), str) or not row["note"].strip():
            issues.append("visual review failed or pending")
    return rows


def link(path, folder):
    try:
        return quote(Path(os.path.relpath(path, folder)).as_posix(), safe="/")
    except ValueError:  # different Windows drive
        return path.as_uri()


def render(rows, revision, folder):
    failed = sum(bool(row["issues"]) for row in rows)
    html = ["""<!doctype html><meta charset="utf-8"><title>Unity UI review</title>
<style>body{background:#121719;color:#eef6fa;font:15px/1.5 system-ui;margin:2rem}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:18px}
article{background:#202a30;padding:16px;border-top:4px solid #45c9aa;overflow-wrap:anywhere}
.bad{border-color:#ff8869}strong{display:block;color:#ffaf94}
section{display:flex;gap:8px}a{flex:1;color:#94d8ff;min-width:0}img{width:100%;height:440px;object-fit:contain}
h2{font-size:18px;margin:0}p{margin:.5em 0}</style>""",
            f"<h1>UI review · {escape(revision)}</h1><p>{len(rows)} planned · {failed} incomplete or flagged</p><main>"]
    for row in rows:
        flag = "bad" if row["issues"] else "ok"
        html.append(f'<article class="{flag}"><h2>{escape(row["state"])}</h2>')
        html.append(f'<p>{escape(row["profile"])} · {escape(row["locale"])} · {row.get("size", "")}</p><section>')
        for field in ("reference", "image"):
            if field in row:
                url = link(row[field], folder)
                html.append(f'<a href="{url}">{field}<img loading="lazy" src="{url}" alt="{field}"></a>')
        html.append("</section>" + escape(row.get("route", "")))
        if "trace" in row:
            html.append(f' · <a href="{link(row["trace"], folder)}">trace</a>')
        html.append(f'<p>{escape(row["note"])}</p>')
        if "duplicate" in row:
            html.append(f'<p>{escape(row["duplicate"])}</p>')
        html.extend(f"<strong>{escape(error)}</strong>" for error in row["issues"])
        html.append("</article>")
    return "\n".join(html) + "</main>\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--redesign", action="store_true", help="require visual checks and measured art proportions")
    parser.add_argument("--plan-key", help="reject changes to the previously reviewed plan SHA-256")
    parser.add_argument("--out", type=Path, help="local .html file, defaults to manifest stem")
    args = parser.parse_args()
    output = args.out or args.manifest.with_suffix(".html")
    try:
        if output.suffix.lower() != ".html" or output.resolve() == args.manifest.resolve():
            raise ValueError("choose a separate .html output")
        plan = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        rows = audit(plan, args.manifest.resolve().parent, redesign=args.redesign)
        if args.redesign or args.plan_key:
            identity = plan_key(plan)
            if args.plan_key and args.plan_key != identity:
                raise ValueError("review plan changed")
        if any(output.resolve() == row.get(field) for row in rows for field in ("reference", "trace", "image")):
            raise ValueError("output must not replace evidence")
        html = render(rows, plan["revision"], output.resolve().parent)
        output.write_text(html, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        print(f"Invalid review input: {exc}", file=sys.stderr)
        return 2
    failed = [r for r in rows if r["issues"]]
    for row in failed:
        print(row["state"], row["profile"], " | ".join(row["issues"]))
    print(f"Evidence: {len(rows)-len(failed)}/{len(rows)} complete - {output}")
    if args.redesign:
        print(f"UI plan: ui={identity}:{len(rows)}")
        if not failed:
            print(f"UI-Review: rev={plan['revision']} ui={identity}:{len(rows)} passed={len(rows)} failed=0")
    return int(bool(failed))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    sys.exit(main())
