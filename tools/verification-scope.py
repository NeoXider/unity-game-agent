"""Plan one bounded Unity verification lane. Read only. No Unity launch or QA verdict."""
import argparse
from collections import Counter
import math
import os
import xml.etree.ElementTree as ET
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

scope = runpy.run_path(str(Path(__file__).with_name("playmode-scope.py")))
LANES = {"editmode", "playmode", "gameview"}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def text(value):
    return isinstance(value, str) and value.strip() == value and bool(value)


def names(values):
    if (not isinstance(values, list) or not values or not all(text(v) for v in values)
            or len(values) != len(set(values))):
        raise ValueError("expected nonempty unique exact names")
    return set(values)


def identity(plan, catalog):
    lane = plan["lane"]
    if lane not in LANES or plan["role"] not in {"author", "independent"}:
        raise ValueError("expected one lane and one responsibility")
    if not re.fullmatch("[0-9a-f]{40}", plan["revision"]) or not text(plan["context"]):
        raise ValueError("expected a full SHA and a project, runner and evidence context")
    known = names(catalog)
    if lane == "gameview" and not all(re.fullmatch(r"gameview-[^/\s]+/[^/\s]+", s) for s in known):
        raise ValueError("use exact gameview-profile/route IDs")
    data = [lane, plan["role"], plan["revision"], plan["context"], sorted(known)]
    if "ship_checks" in plan:
        if lane != "gameview":
            raise ValueError("ship_checks belong to a GameView plan")
        data.append(sorted(names(plan["ship_checks"])))
    return hashlib.sha256(json.dumps(data, ensure_ascii=True).encode()).hexdigest()


def receipt_data(path, key):
    receipt = read(path)
    if receipt["scope_key"] != key:
        raise ValueError("stale or foreign receipt: review its original scope separately")
    raw = (path.parent / receipt["evidence"]).read_bytes()
    if not raw or hashlib.sha256(raw).hexdigest() != receipt["sha256"]:
        raise ValueError("changed or missing evidence")
    return raw


def require_platform(root, lane):
    if any(p.get("value", "").casefold() != lane
           for p in root.findall(".//property[@name='platform']")):
        raise ValueError(f"wrong test platform for {lane}")


def mixed_attempt(path, key, expected, lane="playmode"):
    """Select a diagnostic retry. Never manufacture a passing XML from a mixed result."""
    try:
        root = ET.fromstring(receipt_data(path, key))
    except (ET.ParseError, LookupError) as exc:
        raise ValueError("unreadable retry XML") from exc
    require_platform(root, lane)
    cases = root.findall(".//test-case")
    if root.tag != "test-run" or names([c.get("fullname") for c in cases]) != expected:
        raise ValueError("retry XML does not match the previous exact selection")
    outcomes = {c.attrib["fullname"]: c.attrib["result"] for c in cases}
    counts = Counter(outcomes.values())
    if (set(counts) - {"Passed", "Skipped", "Failed", "Inconclusive"}
            or root.get("total") != str(len(cases))
            or root.get("testcasecount", str(len(cases))) != str(len(cases))
            or any(root.get(k.lower(), "0") != str(counts[k])
                   for k in ("Passed", "Failed", "Skipped", "Inconclusive"))):
        raise ValueError("invalid or inconsistent NUnit retry counters")
    if not 0 < counts["Passed"] < len(cases):
        raise ValueError("retry needs a mixed result. Use --prior for a passing run")
    result = root.get("result")
    if counts["Failed"]:
        if result not in ("Failed", "Failed(Child)"):
            raise ValueError("unexpected failure status")
    elif result not in ("Skipped", "Skipped:Ignored", "Inconclusive", "Passed"):
        raise ValueError("unexpected partial run status")
    for group in [root] + root.findall(".//test-suite"):
        if (group.get("site") not in (None, "Child")
                or (group.get("result") == "Failed" and group.get("site") != "Child")
                or (group.find("failure") is not None and group.get("site") != "Child"
                    and group.get("result") != "Failed(Child)")):
            raise ValueError("suite-level error requires review before reuse")
    for case in cases:
        if case.get("result") == "Passed" and (case.find("failure") is not None or case.get("label")):
            raise ValueError("inconsistent passed test in retry XML")
    return {name for name, result in outcomes.items() if result == "Passed"}


def estimate(history, lane, pending):
    data = read(history)
    if data["schema"] != 1:
        raise ValueError("unknown qa-timing schema")
    timings = data["timings"]["gameview" if lane == "gameview" else "nunit"]
    costs = {}
    for case in pending:
        if case in timings:
            seconds = timings[case]["median_s"]
            if type(seconds) not in (float, int) or seconds < 0 or not math.isfinite(seconds):
                raise ValueError("invalid timing estimate")
            costs[case] = seconds
    return dict(known_median_sum_s=round(sum(costs.values()), 3),
                unknown=len(pending) - len(costs),
                slowest=sorted(costs, key=costs.get, reverse=True)[:3])


def completed(files, key, lane, catalog):
    done = set()
    for path in files:
        raw = receipt_data(path, key)
        if lane == "gameview":
            # A reviewed manifest lists positively verified routes, never inferred from screenshots.
            report = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
            if report["scope_key"] != key:
                raise ValueError("wrong GameView report scope")
            passed = names(report["verified_routes"])
        else:
            passed = set(scope["passed"](raw, named=True))
            require_platform(ET.fromstring(raw), lane)
        if not passed <= catalog:
            raise ValueError("receipt contains checks outside the inventory")
        done.update(passed)
    return done


def archive_playmode(xml, selection, destination):
    """Copy a settled NUnit result out of the Unity callback's reusable output path."""
    if (selection.get("lane") != "playmode" or selection.get("status") != "ready"
            or selection.get("role") not in {"author", "independent"}
            or not re.fullmatch("[0-9a-f]{40}", selection["revision"])
            or not re.fullmatch("[0-9a-f]{64}", selection["scope_key"])):
        raise ValueError("use the verified Play Mode selection for this attempt")
    expected = names(selection["playmode_cases"])
    if set(selection["reasons"]) != expected:
        raise ValueError("planned names and reasons differ")
    xml = xml.resolve(strict=True)
    declared = re.fullmatch(r"PlayMode-([a-f0-9]{40})(?:-.+)?\.xml", xml.name, re.I)
    if declared and declared[1].lower() != selection["revision"]:
        raise ValueError("XML names a different revision")
    path = xml.parent / "receipt.json"
    prior = read(path) if path.exists() else None
    if ((isinstance(prior, dict) and "scope_key" in prior and prior.get("evidence") == xml.name)
            or (re.fullmatch("[a-f0-9]{64}", xml.parent.name)
                and re.fullmatch("[a-f0-9]{64}", xml.parent.parent.name))):
        raise ValueError("an existing archived run cannot be relabeled as a new selection")
    before = xml.stat()
    if before.st_nlink != 1 or not xml.is_file():
        raise ValueError("a single unlinked callback file is required, independent of the live archive")
    raw = xml.read_bytes()
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, LookupError) as e:
        raise ValueError("unfinished Play Mode XML") from e
    cases = root.findall(".//test-case")
    if not cases or root.tag != "test-run":
        raise ValueError("no Play Mode tests discovered")
    require_platform(root, "playmode")
    if names([c.get("fullname") for c in cases]) != expected:
        raise ValueError("observed test names differ from this attempt's selection")
    if root.get("result") == "Passed":
        scope["focused"](raw, selection)
        require_suite_success(root)
        outcome = "passed"
    else:
        # Keep failed evidence as diagnostic only. The existing --retry
        # policy independently validates all counters and suite outcomes.
        outcome = "diagnostic"
    digest = hashlib.sha256(raw).hexdigest()
    directory = destination.resolve() / selection["scope_key"] / digest
    target = directory / ("PlayMode-" + selection["revision"] + ".xml")
    receipt = directory / "receipt.json"
    if target == xml.resolve():
        raise ValueError("use a separate destination from the Unity callback")
    after = xml.stat()
    if (before.st_mtime_ns != after.st_mtime_ns or not os.path.samestat(before, after)
            or after.st_nlink != 1 or raw != xml.read_bytes()):
        raise ValueError("callback changed the result during capture")
    directory.mkdir(parents=True, exist_ok=True)
    if directory.resolve() != directory:
        raise ValueError("use an ordinary evidence directory")
    record = {k: selection[k] for k in ("scope_key", "revision", "role", "lane")}
    record.update(evidence=target.name, sha256=digest, outcome=outcome, cases=len(cases))
    for path, data in ((target, raw), (receipt, json.dumps(record, sort_keys=True).encode("utf-8"))):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("linked archive path")
        try:
            with path.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            pass
        if path.samefile(xml) or path.stat().st_nlink != 1:
            raise ValueError("archive must be independent of the live XML and other files")
        if path.read_bytes() != data:
            raise ValueError("archive collision, retain existing evidence")
    return dict(receipt=str(receipt), **record)


def require_suite_success(root):
    counters = ("total", "passed", "failed", "skipped", "inconclusive")
    if not all(k in root.attrib for k in counters):
        raise ValueError("missing SHIP-01 NUnit counters")
    for group in [root, *root.iter("test-suite")]:
        count = str(len(group.findall(".//test-case")))
        if (group.get("result") != "Passed" or group.find("failure") is not None or group.get("label")
                or any(group.get(k) != count for k in ("total", "passed"))
                or any(group.get(k, "0") != "0" for k in ("failed", "skipped", "inconclusive"))):
            raise ValueError("inconsistent SHIP-01 suite status or counts")
    require_platform(root, "playmode")
    for case in root.iter("test-case"):
        if case.find("failure") is not None or case.get("label"):
            raise ValueError("unresolved Play Mode result in SHIP-01 evidence")


def shipping_preflight(plan, key, receipt):
    """Use the existing editor XML as a prerequisite, never as GameView coverage."""
    fields = read(receipt)
    if (fields.get("role") != plan["role"] or fields.get("revision") != plan["revision"]
            or fields.get("lane") != "playmode"):
        raise ValueError("SHIP-01 requires Play Mode evidence from this role and revision")
    source = fields.get("evidence")
    if not text(source) or Path(source).name != f"PlayMode-{plan['revision']}.xml":
        raise ValueError("expected the candidate PlayMode-<full SHA>.xml")
    raw = receipt_data(receipt, key)
    scope["passed"](raw, plan["ship_checks"])
    root = ET.fromstring(raw)
    require_suite_success(root)
    return dict(sha256=hashlib.sha256(raw).hexdigest(), cases=sorted(plan["ship_checks"]))


def prepare(plan, catalog, receipts=(), queue=None, *, retry=None, timings=None, ship_proof=None):
    if not isinstance(plan, dict) or set(plan) - {"lane", "revision", "role", "context", "select", "full", "first", "requires_env", "ship_checks"}:
        raise ValueError("unknown plan field")
    key = identity(plan, catalog)
    lane = plan["lane"]
    known = set(catalog)
    if ("full" in plan) == ("select" in plan):
        raise ValueError("choose a named selection or a justified full run")
    if "full" in plan:
        full = plan["full"]
        if (not isinstance(full, dict) or set(full) != {"trigger", "source", "reason"}
                or full["trigger"] not in {"significant", "required-final", "owner"}
                or not text(full["source"]) or not text(full["reason"])):
            raise ValueError("full run needs a significant impact, required final gate or explicit owner request with evidence")
        chosen = dict.fromkeys(catalog, full["reason"])
    else:
        chosen = plan["select"]
        if (not isinstance(chosen, dict) or not chosen or not set(chosen) <= known
                or not all(text(v) for v in chosen.values())):
            raise ValueError("list exact inventory IDs and a reason for each")
        if set(chosen) == known and len(known) > 1:
            raise ValueError("selection expands to the entire inventory: narrow it or justify a full run")
    first = names(plan["first"]) if "first" in plan else set()
    if first and ("full" in plan or not first < set(chosen)):
        raise ValueError("first must be a strict subset of the focused selection")
    done = completed(receipts, key, lane, known)
    pending = [s for s in chosen if s not in done]
    deferred = []
    if first - done:
        deferred = [s for s in pending if s not in first]
        pending = [s for s in pending if s in first]
    if retry is not None:
        if "full" in plan or lane == "gameview":
            raise ValueError("mixed XML retries are for focused NUnit diagnostics only")
        done.update(mixed_attempt(retry, key, set(pending), lane))
        pending = [s for s in pending if s not in done]
    requirements = plan.get("requires_env", {})
    if not isinstance(requirements, dict) or not set(requirements) <= set(chosen):
        raise ValueError("environment requirements must reference selected tests")
    for keys in requirements.values():
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) for k in names(keys)):
            raise ValueError("invalid environment variable name")
    if queue is not None:
        missing = {k for s in pending for k in requirements.get(s, []) if not os.environ.get(k, "").strip()}
        if missing:
            raise ValueError(f"missing runner environment variables: {sorted(missing)}")
        scheduled = names(queue)
        if scheduled != set(pending):
            raise ValueError(f"resolved queue differs: extra={sorted(scheduled - set(pending))[:5]}, "
                             f"missing={sorted(set(pending) - scheduled)[:5]}")
    report = dict(scope_key=key, revision=plan["revision"], lane=lane, role=plan["role"],
                  status="ready" if pending else "nothing-to-launch",
                  mode="full" if "full" in plan else "focused", inventory_count=len(catalog),
                  covered=[s for s in chosen if s in done], reasons={s: chosen[s] for s in pending})
    if "full" in plan:
        report["full"] = plan["full"]
    if deferred:
        report["deferred"] = deferred
    if retry is not None:
        report["diagnostic_retry"] = True
    if timings is not None:
        report["estimate"] = estimate(timings, lane, pending)
    if ship_proof is not None:
        if "ship_checks" not in plan:
            raise ValueError("freeze the expected ship_checks before supplying proof")
        report["ship_proof"] = shipping_preflight(plan, key, ship_proof)
    elif "ship_checks" in plan and pending:
        if queue is not None:
            raise ValueError("verify release defaults with --ship-proof before the GameView queue")
        report["status"] = "needs-ship-proof"
        report["ship_checks"] = sorted(plan["ship_checks"])
        return report
    if not pending:
        return report
    if lane == "gameview":
        report["routes"] = {}
        for item in pending:
            profile, route = item.split("/", 1)
            report["routes"].setdefault(profile, []).append(route)
    else:
        report[lane + "_cases"] = pending
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("inventory", type=Path, help="complete JSON list, *_cases inventory or verified baseline XML")
    parser.add_argument("--prior", type=Path, action="append", default=[], help="same-context evidence receipt")
    parser.add_argument("--check-queue", type=Path, help="JSON list of resolved names from the adapter before execution")
    parser.add_argument("--retry", type=Path, help="same-context receipt for a mixed focused NUnit XML")
    parser.add_argument("--archive-xml", type=Path, help="copy the settled Play Mode result before a retry")
    parser.add_argument("--archive-dir", type=Path, help="independent evidence directory for --archive-xml")
    parser.add_argument("--ship-proof", type=Path, help="Play Mode receipt covering the planned release-default tests")
    parser.add_argument("--timings", type=Path, help="qa-timing.py JSON for estimates only, never coverage")
    args = parser.parse_args()
    try:
        plan = read(args.plan)
        if args.inventory.suffix.lower() == ".xml":
            if plan["lane"] == "gameview":
                raise ValueError("GameView needs a route inventory")
            catalog = scope["passed"](args.inventory.read_bytes(), named=True)
        else:
            catalog = read(args.inventory)
            if isinstance(catalog, dict):
                catalog = catalog[plan["lane"] + "_cases"]
        queue = read(args.check_queue) if args.check_queue else None
        if args.check_queue and queue is None:
            raise ValueError("empty resolved queue")
        result = prepare(plan, catalog, args.prior, queue, retry=args.retry, timings=args.timings,
                         ship_proof=args.ship_proof)
        if args.archive_xml or args.archive_dir:
            if not args.archive_xml or not args.archive_dir or not args.check_queue:
                parser.error("archive with the exact --check-queue, --archive-xml and --archive-dir")
            archived = archive_playmode(args.archive_xml, result, args.archive_dir)
            print(json.dumps(archived, sort_keys=True))
            return 0 if archived["outcome"] == "passed" else 1
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == "ready" else 3
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError, OSError) as exc:
        print(f"Invalid verification scope: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
