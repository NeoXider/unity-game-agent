"""Plan one bounded Unity verification lane. Read only. No Unity launch or QA verdict."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import math
import os
import xml.etree.ElementTree as ET
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys
from uuid import uuid4

scope = runpy.run_path(str(Path(__file__).with_name("playmode-scope.py")))
history = runpy.run_path(str(Path(__file__).with_name("verified_history.py")))
source = runpy.run_path(str(Path(__file__).with_name("unity-source.py")))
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


def receipt_data(path, key, *, plan=None, receipt=None):
    if receipt is None:
        receipt = read(path)
    if plan and any(receipt.get(k, plan[k]) != plan[k] for k in ("lane", "revision", "role")):
        raise ValueError("receipt contradicts the plan role, revision or lane")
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


def mixed_attempt(path, key, expected, lane="playmode", *, plan=None):
    """Select a diagnostic retry. Never manufacture a passing XML from a mixed result."""
    try:
        root = ET.fromstring(receipt_data(path, key, plan=plan))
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


def gameview_results(report, key, catalog, outcome):
    if report["scope_key"] != key:
        raise ValueError("wrong GameView report scope")
    verified_routes = report["verified_routes"]
    failed_routes = report.get("failed_routes", [])
    passed = set() if verified_routes == [] else names(verified_routes)
    failed = set() if failed_routes == [] else names(failed_routes)
    if (not (passed or failed) or passed & failed or not (passed | failed) <= catalog
            or outcome != ("diagnostic" if failed else "passed")):
        raise ValueError("inconsistent reviewed GameView outcomes")
    # Only use times from the reviewed attempt. A receipt's file dates cannot prove order.
    start = history["attempt_time"](report.get("started_utc"))
    end = history["attempt_time"](report.get("ended_utc"))
    if start is None or end is None or end < start:
        if failed:
            raise ValueError("GameView failures require ordered, timezone-aware attempt times")
        start = end = None
    return passed, failed, start, end


def require_gameview_dispatch(record, manifest, start):
    dispatch_id = record.get("dispatch_id")
    checked = history["attempt_time"](record.get("checked_at_utc"))
    if (not isinstance(dispatch_id, str) or not history["GAMEVIEW_DISPATCH"].fullmatch(dispatch_id)
            or manifest.get("dispatch_id") != dispatch_id or checked is None
            or start is None or start < checked):
        raise ValueError("GameView attempt does not match the checked dispatch and its time")
    return dispatch_id


def dispatch_digest(report):
    fields = {name: value for name, value in report.items() if name != "dispatch_sha256"}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode("utf-8")).hexdigest()


def completed(files, key, lane, catalog, *, archived=(), plan=None):
    done = set()
    attempts = []
    dispatches = {}
    for path in files:
        receipt = read(path)
        raw = receipt_data(path, key, plan=plan, receipt=receipt)
        outcome = receipt.get("outcome", "passed")
        if lane == "gameview":
            manifest = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
            passed, failed, start, end = gameview_results(manifest, key, catalog, outcome)
            if path in archived:
                dispatch_id = require_gameview_dispatch(receipt, manifest, start)
                if dispatches.setdefault(dispatch_id, receipt["sha256"]) != receipt["sha256"]:
                    raise ValueError("conflicting GameView archives for one dispatch")
                attempted = names(receipt["attempted_routes"])
                if receipt["cases"] != len(passed | failed) or not (passed | failed) <= attempted <= catalog:
                    raise ValueError(f"invalid archived GameView receipt {path}: routes differ from the dispatch")
            attempts.extend(((True, passed, start), (False, failed, end)))
        else:
            if outcome != "passed":
                raise ValueError("a prior result requires passing evidence")
            passed = set(scope["passed"](raw, named=True))
            root = ET.fromstring(raw)
            require_platform(root, lane)
            require_suite_success(root, strict=path in archived, lane=lane)
            if not passed <= catalog:
                raise ValueError("receipt contains checks outside the inventory")
        done.update(passed)
    return done, history["unresolved"](attempts)


def archive_gameview(source, dispatch, plan, catalog, destination):
    key = identity(plan, catalog)
    if plan["lane"] != "gameview":
        raise ValueError("GameView archives require a GameView plan")
    scope_fields = dict(scope_key=key, revision=plan["revision"], role=plan["role"], lane=plan["lane"])
    if (dispatch.get("status") != "ready" or dispatch.get("queue_checked") is not True
            or any(dispatch.get(k) != value for k, value in scope_fields.items())
            or dispatch.get("dispatch_sha256") != dispatch_digest(dispatch)):
        raise ValueError("use the checked GameView dispatch report for this attempt")
    groups = dispatch["routes"]
    if not isinstance(groups, dict):
        raise ValueError("invalid dispatched GameView route groups")
    attempted = names([f"{profile}/{route}" for profile, group in groups.items() for route in names(group)])
    known = set(catalog)
    if not attempted <= known or ("select" in plan and not attempted <= set(plan["select"])):
        raise ValueError("dispatched GameView routes differ from the original plan")

    source = source.resolve(strict=True)
    before = source.stat()
    raw = source.read_bytes()
    manifest = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    outcome = "diagnostic" if manifest.get("failed_routes") else "passed"
    passed, failed, start, _ = gameview_results(manifest, key, known, outcome)
    require_gameview_dispatch(dispatch, manifest, start)
    reviewed = passed | failed
    if not reviewed <= attempted:
        raise ValueError("reviewed GameView routes are outside the checked dispatch")
    after = source.stat()
    if before.st_mtime_ns != after.st_mtime_ns or not os.path.samestat(before, after) or raw != source.read_bytes():
        raise ValueError("GameView manifest changed during archiving")
    saved = history["save_gameview"](destination, scope_fields, dispatch, raw, outcome, reviewed, attempted)
    return dict(saved, pending_routes=sorted(attempted - passed))


def archive_playmode(xml, selection, destination):
    """Copy a settled NUnit result out of the Unity callback's reusable output path."""
    if (selection.get("lane") != "playmode" or selection.get("status") not in {"ready", "archive-only"}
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


def require_suite_success(root, *, strict=True, lane="playmode"):
    counters = ("total", "passed", "failed", "skipped", "inconclusive")
    if strict and not all(k in root.attrib for k in counters):
        raise ValueError("missing SHIP-01 NUnit counters")
    for group in [root, *root.iter("test-suite")]:
        count = str(len(group.findall(".//test-case")))
        if (group.get("result") != "Passed" or group.find("failure") is not None or group.get("label")
                or any(group.get(k, None if strict else count) != count for k in ("total", "passed"))
                or any(group.get(k, "0") != "0" for k in ("failed", "skipped", "inconclusive"))):
            raise ValueError("inconsistent SHIP-01 suite status or counts")
    require_platform(root, lane)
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


def breadth(plan, known, pending, key):
    """Report unsubstantiated bulk requests before emitting any runnable IDs."""
    if not pending:
        return None
    all_requested = "full" in plan
    if all_requested:
        # Scheduling the unverified remainder of an earlier candidate isn't a
        # new full pass. Still check a broad remainder.
        wide = len(pending) == len(known) or (len(pending) >= 3 and 2 * len(pending) > len(known))
    else:
        reasons = Counter(" ".join(plan["select"][case].casefold().split()) for case in pending)
        # One repeated explanation for most of an inventory was used to
        # disguise a near-full matrix as a focused fix. Small pairs stay cheap.
        wide = max(reasons.values()) >= 3 and 2 * max(reasons.values()) > len(known)
    if not wide:
        return None
    decision = plan.get("full" if all_requested else "broad", {})
    reason = "entire-inventory" if all_requested else "one-reason-majority"
    selection = hashlib.sha256(json.dumps([key, sorted(pending)]).encode()).hexdigest()
    missing = dict(selection_key=selection, cause=reason, count=len(pending),
                   next_step="Narrow to affected IDs or cite the exact scope requirement for this role and lane")
    if not isinstance(decision, dict):
        raise ValueError("invalid breadth decision")
    if "selection_key" not in decision:
        return missing
    if decision["selection_key"] != selection:
        raise ValueError("scope decision belongs to another selection, role, lane or revision")
    trigger = decision.get("trigger")
    fields = {"trigger", "source", "reason", "selection_key"}
    if not text(decision.get("source")) or not text(decision.get("reason")):
        raise ValueError("cite the exact requirement and why the affected subset is insufficient")
    if trigger == "required-final":
        fields.update(("stable", "requirement"))
        if decision.get("stable") is not True or not text(decision.get("requirement")):
            raise ValueError("cite a mandatory complete check for this lane on the stable candidate")
    elif trigger == "significant":
        fields.add("systems")
        if len({" ".join(s.casefold().split()) for s in names(decision.get("systems"))}) < 2:
            raise ValueError("identify separate affected systems")
    elif trigger == "owner":
        fields.add("request")
        if not text(decision.get("request")):
            raise ValueError("include the explicit request for this complete check")
    else:
        raise ValueError("unsupported broad run")
    if set(decision) != fields:
        raise ValueError("unexpected breadth decision fields")
    return None


def prepare(plan, catalog, receipts=(), queue=None, *, retry=None, timings=None, ship_proof=None,
            history_plan=None, histories=(), archive_xml=None):
    if not isinstance(plan, dict) or set(plan) - {"lane", "revision", "role", "context", "select", "full", "broad", "first", "requires_env", "ship_checks"}:
        raise ValueError("unknown plan field")
    key = identity(plan, catalog)
    lane = plan["lane"]
    known = set(catalog)
    if ("full" in plan) == ("select" in plan):
        raise ValueError("choose a named selection or a justified full run")
    if "broad" in plan and ("full" in plan or not isinstance(plan["broad"], dict)):
        raise ValueError("use broad only for a named selection")
    if "full" in plan:
        full = plan["full"]
        if (not isinstance(full, dict) or not {"trigger", "source", "reason"} <= set(full)
                or (set(full) != {"trigger", "source", "reason"} and "selection_key" not in full)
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
    if histories and (lane not in ("playmode", "gameview") or not history_plan):
        raise ValueError("automatic receipt archives require a Play Mode or GameView plan path")
    automatic, invalidated = [], set()
    if archive_xml is not None and (queue is None or lane != "playmode"):
        raise ValueError("archive requires the exact Play Mode queue")
    if history_plan and lane in ("playmode", "gameview"):
        automatic, invalidated = history["resolve"](history_plan, plan, key, roots=histories)
        if not invalidated <= known:
            raise ValueError("diagnostic archive references unknown cases")
    if archive_xml is not None and automatic:
        # Revalidating the same immutable output is idempotent. Keep all
        # previously covered siblings excluded when archiving a partial delta.
        incoming = hashlib.sha256(archive_xml.read_bytes()).hexdigest()
        automatic = [p for p in automatic if p.parent.name != incoming]
    done, invalidated_gameview = completed(dict.fromkeys([*receipts, *automatic]), key, lane, known,
                                           archived=set(automatic), plan=plan)
    invalidated.update(invalidated_gameview)
    done.difference_update(invalidated)
    if archive_xml is not None:
        # A fresh callback can invalidate a previously green case. Preserve
        # the actual attempt, including diagnostics, even if a receipt appeared
        # after launch. This code path only ingests XML, never schedules tests.
        recorded = names(queue)
        if not recorded <= set(chosen):
            raise ValueError("archived attempt is outside the planned selection")
        done.difference_update(recorded)
    pending = [s for s in chosen if s not in done]
    deferred = []
    if first - done:
        deferred = [s for s in pending if s not in first]
        pending = [s for s in pending if s in first]
    if retry is not None:
        if "full" in plan or lane == "gameview":
            raise ValueError("mixed XML retries are for focused NUnit diagnostics only")
        done.update(mixed_attempt(retry, key, set(pending), lane, plan=plan) - invalidated)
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
        if done and pending:
            report["mode"] = "remaining"
    if "broad" in plan:
        report["broad"] = plan["broad"]
    if automatic or (invalidated and lane == "playmode"):
        report["archive_receipts"] = len(automatic)
    if automatic or invalidated:
        report["reopened"] = sorted(set(chosen) & invalidated)
    if invalidated_gameview:
        report["unresolved_routes"] = sorted(invalidated_gameview)
    if archive_xml is None:
        decision = breadth(plan, known, pending, key)
        if decision:
            if queue is not None:
                raise ValueError("broad queue needs a scope decision. Plan first without --check-queue")
            report.update(status="needs-scope-decision", decision=decision)
            return report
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
    if archive_xml is not None:
        report["status"] = "archive-only"
    if lane == "gameview":
        report["routes"] = {}
        for item in pending:
            profile, route = item.split("/", 1)
            report["routes"].setdefault(profile, []).append(route)
    else:
        report[lane + "_cases"] = pending
    return report


def check_live_queue(result, queue, pid):
    """Validate the selected Editor only at GameView dispatch, never for planning or reuse."""
    if pid is not None and (queue is None or result["lane"] != "gameview"):
        raise ValueError("--gameview-pid is only for a resolved GameView queue")
    if result["lane"] != "gameview" or queue is None or result["status"] != "ready":
        return
    if pid is None:
        if sys.platform == "win32" and any(k in os.environ for k in ("LA_GAMEVIEW_REVISION", "LA_GAMEVIEW_REVIEW")):
            raise ValueError("paired GameView dispatch requires --gameview-pid for the assigned interactive Editor")
        return
    import subprocess
    root = Path.cwd()
    if "ship_proof" in result:
        source["verify_source"](root, result["revision"])
        result["source_checked"] = True
    slot = runpy.run_path(str(Path(__file__).with_name("unity-slot.py")))
    try:
        result["editor"] = slot["gameview_editor"](pid, root)
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        raise ValueError("cannot verify the selected GameView Editor on this computer") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("inventory", type=Path, help="complete JSON list, *_cases inventory or verified baseline XML")
    parser.add_argument("--prior", type=Path, action="append", default=[], help="same-context evidence receipt")
    parser.add_argument("--history", type=Path, action="append", default=[], help="additional QA archive root")
    parser.add_argument("--check-queue", type=Path, help="JSON list of resolved names from the adapter before execution")
    parser.add_argument("--gameview-pid", type=int, help="verify the live interactive Editor from this Unity root")
    parser.add_argument("--retry", type=Path, help="same-context receipt for a mixed focused NUnit XML")
    archives = parser.add_mutually_exclusive_group()
    archives.add_argument("--archive-xml", type=Path, help="copy the settled Play Mode result before a retry")
    archives.add_argument("--archive-gameview", type=Path, help="archive the reviewed GameView outcomes")
    parser.add_argument("--dispatch-report", type=Path, help="saved result of the original GameView --check-queue")
    parser.add_argument("--archive-dir", type=Path, help="independent archive root for QA outcomes")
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
        if args.archive_gameview:
            if (not args.archive_dir or not args.dispatch_report
                    or any((args.check_queue, args.gameview_pid, args.retry, args.ship_proof,
                            args.timings, args.prior, args.history))):
                parser.error("archive GameView with --dispatch-report and --archive-dir instead of resolving a queue")
            saved = archive_gameview(args.archive_gameview, read(args.dispatch_report), plan, catalog,
                                     args.archive_dir)
            print(json.dumps(saved, sort_keys=True))
            return 1 if saved["pending_routes"] else 0
        if args.dispatch_report:
            parser.error("--dispatch-report requires --archive-gameview")
        queue = read(args.check_queue) if args.check_queue else None
        if args.check_queue and queue is None:
            raise ValueError("empty resolved queue")
        result = prepare(plan, catalog, args.prior, queue, retry=args.retry, timings=args.timings,
                         ship_proof=args.ship_proof, history_plan=args.plan, histories=args.history,
                         archive_xml=args.archive_xml)
        check_live_queue(result, queue, args.gameview_pid)
        if result["lane"] == "gameview" and result["status"] == "ready" and queue is not None:
            result["queue_checked"] = True
            result["dispatch_id"] = uuid4().hex
            result["checked_at_utc"] = datetime.now(timezone.utc).isoformat()
            result["dispatch_sha256"] = dispatch_digest(result)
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
