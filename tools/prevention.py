"""Join QA-06 card summaries into a repair queue. No writes or automatic verdicts."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys


cycles = runpy.run_path(str(Path(__file__).with_name("qa-cycles.py")))
timestamp = cycles["timestamp"]


def distinct(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key}")
        result[key] = value
    return result


def text(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError("use a non-empty, trimmed identifier")
    return value


def ids(row, key):
    raw = row[key]
    if not isinstance(raw, list):
        raise ValueError(f"expected a list for {key}")
    return {text(name).lower() for name in raw}


def queue(summaries, routing=None):
    """Deduplicate by source and review. A sibling game's check cannot clear this card."""
    routes, owners = {}, {}
    for route in routing or []:
        cause = text(route["cause"])
        if ("/" in cause or cause.casefold() in {key.casefold() for key in owners}
                or not route["sources"] or not isinstance(route["sources"], list)):
            raise ValueError(f"duplicate cause or empty sources for {cause}")
        owners[cause] = {k: text(route[k]) for k in ("ticket", "owner", "reproduce")}
        for source in route["sources"]:
            key = text(source).lower()
            if key in routes or key.count("/") != 1 or not all(key.split("/")):
                raise ValueError(f"ambiguous source {source}")
            routes[key] = cause
    events, cards, skipped = {}, {}, {}
    for card in summaries:
        task = text(card["task"]).lower()
        if not isinstance(card["observations"], list):
            raise ValueError("expected observations from qa-cycles")
        for record in card["observations"]:
            record = dict(record, review=text(record["review"]).lower())
            key = (task, record["review"])
            if events.setdefault(key, record) != record:
                raise ValueError(f"conflicting copies of {key}")
            if type(record["blocked"]) is not bool:
                raise ValueError("expected boolean blocked")
            text(record["revision"])
        copy = [dict(r, review=r["review"].lower()) for r in card["observations"]]
        if cards.setdefault(task, copy) != copy:
            raise ValueError(f"conflicting copies of card {task}, use its latest full history")
        # Legacy decisions have no reliable defect identifiers.
        if "periods" in card:
            skipped[task] = max(skipped.get(task, 0), sum(
                p["legacy_failures"] + p["legacy_passes"] for p in card["periods"].values()))
    if not cards:
        raise ValueError("supply at least one summary")
    groups, pending, cleared = {}, set(), set()
    blocked_now, reopened_now = set(), set()
    # Sorting is stable. Preserve the authoritative order within a card at equal times.
    for (task, review), row in sorted(events.items(), key=lambda item: (timestamp(item[1]["at"]), item[0][0])):
        opened = ids(row, "opened")
        for defect in sorted(opened | ids(row, "checked")):
            source = task + "/" + defect
            cause = routes.get(source, source)
            g = groups.setdefault(cause, dict(cause=cause, **owners.get(cause, {}),
                                              examples=[], reopened=0, checked_while_blocked=[]))
            example = dict(source=source, review=review, at=row["at"], revision=row["revision"])
            if defect in opened:
                blocked_now.discard(source)
                if source in cleared:
                    reopened_now.add(source)
                    g["reopened"] += 1
                cleared.discard(source)
                pending.add(source)
                g["examples"].append(example)
            elif row["blocked"]:
                g["checked_while_blocked"].append(example)
                if source in pending:
                    blocked_now.add(source)
            elif source in pending:
                pending.remove(source)
                blocked_now.discard(source)
                reopened_now.discard(source)
                cleared.add(source)
    for card in summaries:
        if "unresolved_ids" in card:
            source = card["task"].lower() + "/"
            if {source + i for i in ids(card, "unresolved_ids")} != {key for key in pending if key.startswith(source)}:
                raise ValueError(f"{source}observations differ from unresolved_ids")
    result = []
    for cause, item in groups.items():
        seen = {e["source"] for e in item["examples"]}
        item["pending"] = sorted(seen & pending)
        item["occurrences"] = len(item["examples"])
        if not seen and not item["checked_while_blocked"]:
            continue
        if not seen:
            action = "inspect-blocked-evidence"
        elif seen & reopened_now:
            action = "reopen-and-fix-check"
        elif seen & blocked_now:
            action = "reconcile-blocked-evidence"
        elif not item["pending"]:
            action = "watch-next-delivery"
        elif len(item["examples"]) > 1:
            action = "fix-shared-cause-and-check" if len(seen) > 1 else "confirm-cause-and-fix-check"
        else:
            action = "reproduce-and-fix"
        item["next"] = action
        result.append(item)
    result.sort(key=lambda g: (not g["pending"], -g["reopened"], -g["occurrences"], g["cause"]))
    return dict(cards=len(cards), unique_reviews=len(events), legacy_without_ids=sum(skipped.values()),
                groups=result, unmapped=[g["cause"] for g in result if "owner" not in g and g["pending"]])

def validate_plan(plan, checks):
    """Bind each known failure to existing, distinct checks before freezing."""
    if "prevention" not in plan:
        return
    cases = plan["prevention"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("prevention requires at least one scoped case")
    names = set()
    for case in cases:
        cause = text(case["cause"]).casefold()
        if cause in names:
            raise ValueError("duplicate prevention cause")
        names.add(cause)
        for key in ("ticket", "original", "author"):
            text(case[key])
        scope = [text(case[role]) for role in ("repro", "control", "sibling")]
        if len(set(scope)) != 3 or set(scope) - checks:
            raise ValueError(f"{cause}: map repro, control and sibling to three distinct planned checks")


def actor(name):
    value = text(name).removeprefix("@").casefold()
    if not value or value.startswith("@") or any(c.isspace() for c in value):
        raise ValueError("use a single reviewer or author account ID")
    return value


def validate_evidence(plan, run, base, revision):
    """Tie evidence to the current source, not a copied closure comment or stale file.

    The caller verifies the exact signed package, results and independent QA
    reservation. Identity fields here are an extra consistency check only.
    """
    if "prevention" not in plan:
        return
    results = {r["id"]: r for r in run["results"]}
    reviewer = actor(run["reviewer"])
    authors = {actor(c["author"]) for c in plan["prevention"]}
    if not reviewer or "" in authors or reviewer in authors:
        raise ValueError("prevention: independent reviewer required")
    root = base.resolve(strict=True)
    digests = {}
    for case in plan["prevention"]:
        for role in ("repro", "control", "sibling"):
            name = case[role]
            row = results[name]
            if row["status"] != "pass" or row["revision"] != revision or row["apk_sha256"] != run["apk_sha256"]:
                raise ValueError(f"{name}: require a current passing prevention check")
            path = (root / text(row["evidence"])).resolve(strict=True)
            if not path.is_file() or root not in path.parents or path.stat().st_size == 0:
                raise ValueError(f"{name}: expected local evidence inside the run folder")
            if path not in digests:
                h = hashlib.sha256()
                with path.open("rb") as stream:
                    for part in iter(lambda: stream.read(1024 * 1024), b""):
                        h.update(part)
                digests[path] = h.hexdigest()
            if digests[path] != row.get("evidence_sha256"):
                raise ValueError(f"{name}: mismatched prevention evidence hash")
            text(row["observation"])
        # One capture can cover multiple events. Locate each event explicitly.
        locators = {(results[case[k]]["evidence_sha256"], " ".join(results[case[k]]["observation"].casefold().split()))
                    for k in ("repro", "control", "sibling")}
        if len(locators) != 3:
            raise ValueError("prevention: identify three distinct observations")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=distinct)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("summaries", type=Path, nargs="+", help="qa-cycles output, one card per file")
    cli.add_argument("--routes", type=Path, help="reviewed aliases and owners, independent of status")
    cli.add_argument("--require-routing", action="store_true", help="fail if pending work has no owner and ticket")
    args = cli.parse_args(argv)
    try:
        routes = load(args.routes) if args.routes else []
        if not isinstance(routes, list):
            raise ValueError("expected a list of reviewed aliases")
        result = queue([load(p) for p in args.summaries], routes)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return int(args.require_routing and bool(result["unmapped"]))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Invalid prevention data: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
