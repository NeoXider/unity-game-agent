"""Cross-reference a prior Unity finding with every affected screen on a fresh delivery."""
import argparse
import json
from pathlib import Path
import re
import runpy
import sys

ui = runpy.run_path(str(Path(__file__).with_name("ui-review.py")))


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=ui["distinct_keys"])


def compare(before, after, issue, plan_key, revision, consumers=()):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", issue):
        raise ValueError("use one stable finding ID")
    old, new = load(before), load(after)
    if any(ui["plan_key"](p) != plan_key for p in (old, new)):
        raise ValueError("unexpected UI plan or changed scope")
    if (new["revision"] != revision or old["revision"] == revision
            or any(not re.fullmatch("[0-9a-f]{40}", p["revision"]) for p in (old, new))):
        raise ValueError("require distinct full revisions and the expected delivery SHA")
    states = {k[0]: v for k, v in ui["unique_map"](new["states"], ["id"]).items()}
    profiles = {key for key in new["profiles"] if key.startswith("gameview-")}
    if not states or not profiles or not set(consumers) <= states.keys():
        raise ValueError("unknown consumer or empty scope")
    expected = {(state, profile) for state in states for profile in profiles}
    matrices = []
    for doc in (old, new):
        rows = ui["unique_map"](doc["captures"], ["state", "profile"])
        if rows.keys() != expected or any(c.get("target") != "gameview" or
                                          c.get("revision") != doc["revision"] for c in rows.values()):
            raise ValueError("missing, extra or stale GameView captures")
        matrices.append(rows)
    previous, current = matrices
    token = re.compile(r"(?<![a-zA-Z0-9_-])" + re.escape(issue) + r"(?![a-zA-Z0-9_-])", re.I)
    failed = {k for k, c in previous.items() if c.get("review") == "fail" and token.search(c.get("note", ""))}
    if not failed:
        raise ValueError("no prior failed observation with this exact ID")
    affected = set(consumers) | {state for state, _ in failed}
    pairs, errors = [], []
    for key in sorted(expected):
        state, profile = key
        a, b = previous[key], current[key]
        spec = states[state]
        route = spec.get("destination")
        problems = []
        issue_text = ui["review_note_issue"](b.get("note"))
        if issue_text:
            problems.append(issue_text)
        if b.get("review") != "pass" or not str(b.get("note") or "").strip():
            problems.append("review not passed")
        for check in ui["DESIGN_CHECKS"]:
            if b.get("checks", {}).get(check) != "pass":
                problems.append(check)
        if route and b.get("observed") != route:
            problems.append("wrong destination")
        if state in affected:
            sources = {}
            for field in (["image", "trace"] if route else ["image"]):
                paths = []
                for item, path in ((a, before), (b, after)):
                    evidence = (path.parent / ui["required"](item, field)).resolve()
                    if not evidence.is_file() or not evidence.stat().st_size:
                        problems.append("missing " + field)
                    paths.append(evidence)
                if paths[0] == paths[1] or (all(p.is_file() for p in paths) and paths[0].samefile(paths[1])):
                    problems.append("reused " + field + " path")
                if field == "trace":
                    if paths[1] == (after.parent / b["image"]).resolve():
                        problems.append("trace is the screenshot")
                    if paths[1].name.endswith(".trace.json") and ("frame" in b or "measurements" in b):
                        try:
                            ui["validate_unity_trace"](b, paths[1], after.parent, new["profiles"][profile])
                        except (OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
                            problems.append(f"invalid Unity trace: {exc}")
                sources[field] = [a[field], b[field]]
            pairs.append(dict(state=state, profile=profile, prior_failure=key in failed,
                              action=spec.get("action"), expected=route, observed=b.get("observed"),
                              sources=sources))
        if problems:
            errors.append(dict(state=state, profile=profile, issues=problems))
    return dict(issue=issue, before=old["revision"], after=revision, plan=plan_key, prior=len(failed),
                consumers=sorted(affected), comparisons=pairs, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--issue", required=True)
    parser.add_argument("--plan-key", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--consumer", dest="consumers", action="append", default=[])
    parser.add_argument("--out", type=Path)
    args = vars(parser.parse_args())
    output = args.pop("out")
    try:
        report = compare(**args)
        if output:
            with output.open("x", encoding="utf-8") as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
        print(json.dumps(dict(issue=report["issue"], prior=report["prior"],
                              pairs=len(report["comparisons"]), problems=len(report["errors"]),
                              first_problem=next(iter(report["errors"]), None)), ensure_ascii=False))
        return int(bool(report["errors"]))
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as error:
        print(f"Invalid comparison: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
