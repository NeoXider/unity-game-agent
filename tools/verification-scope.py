"""Plan one bounded Unity verification lane. Read only. No Unity launch or QA verdict."""
import argparse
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
    return hashlib.sha256(json.dumps(data, ensure_ascii=True).encode()).hexdigest()


def completed(files, key, lane, catalog):
    done = set()
    for path in files:
        receipt = read(path)
        if receipt["scope_key"] != key:
            raise ValueError("stale or foreign receipt: review its original scope separately")
        evidence = path.parent / receipt["evidence"]
        raw = evidence.read_bytes()
        if not raw or hashlib.sha256(raw).hexdigest() != receipt["sha256"]:
            raise ValueError("changed or missing evidence")
        if lane == "gameview":
            # A reviewed manifest lists positively verified routes, never inferred from screenshots.
            report = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
            if report["scope_key"] != key:
                raise ValueError("wrong GameView report scope")
            passed = names(report["verified_routes"])
        else:
            passed = set(scope["passed"](raw, named=True))
        if not passed <= catalog:
            raise ValueError("receipt contains checks outside the inventory")
        done.update(passed)
    return done


def prepare(plan, catalog, receipts=(), queue=None):
    if not isinstance(plan, dict) or set(plan) - {"lane", "revision", "role", "context", "select", "full"}:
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
    done = completed(receipts, key, lane, known)
    pending = [s for s in chosen if s not in done]
    if queue is not None:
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
        result = prepare(plan, catalog, args.prior, queue)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == "ready" else 3
    except (ValueError, KeyError, TypeError, RecursionError, OSError) as exc:
        print(f"Invalid verification scope: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
