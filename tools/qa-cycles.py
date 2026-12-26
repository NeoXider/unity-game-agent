"""Report time to QA and recurrence from one full LogicAtlas card history. Read only."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
from statistics import median
import sys
from urllib.parse import urlencode


WORK = {"doing", "rd_work", "gdd_work"}
QA = {"qa", "rd_qa", "gdd_qa"}
TOKEN = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
IDS = rf"{TOKEN}(?:,{TOKEN})*"
AUDIT = re.compile(rf"rev=({TOKEN}) open=({IDS}) checked=({IDS}) (.+) \[QA\]\(/api/task-files/f_[0-9a-f]{{32}}\)")


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("use a timestamp with UTC offset")
    return dt


def findings(value):
    return set(value.lower().split(",")) - {"none", "blocked"}


def summarize(record, split_at=None):
    """Count only structured verdicts as ID evidence, independently of board moves."""
    history = record["history"]
    if not isinstance(history, list) or not history or record.get("history_summary"):
        raise ValueError("supply the full card history, not a board summary")
    cutoff = timestamp(split_at) if split_at else None
    periods = {}
    for key in (("before", "after") if cutoff else ("all",)):
        periods[key] = dict(deliveries=[], failed_reviews=0, passed_reviews=0,
                            blocked_reviews=0, legacy_passes=0, legacy_failures=0,
                            releases_without_verdict=0, returns_without_verdict=0,
                            repeat_ids=[], rechecked_ids=[], reopened_ids=[])
    prior, started = None, None
    verdicts, releases, failed, clear = set(), set(), set(), set()
    for event in history:
        at = timestamp(event["at"])
        if prior and at < prior:
            raise ValueError("history is out of chronological order")
        prior = at
        period = periods["all" if not cutoff else "before" if at < cutoff else "after"]
        changes = event.get("changes") or {}
        move = changes.get("column") or {}
        kind = event["type"]
        review = changes.get("qa_review") or {}
        if kind == "task.qa_release":
            rid = (review.get("before") or {}).get("id")
            if rid and rid not in releases and rid not in verdicts:
                releases.add(rid)
                period["releases_without_verdict"] += 1
            continue
        if kind == "task.qa_reserve":
            continue
        if kind == "task.qa_verdict":
            result = review.get("after") or {}
            rid = result.get("id")
            if not rid or rid in verdicts or result.get("status") not in {"pass", "fail"}:
                continue
            verdicts.add(rid)
            match = AUDIT.fullmatch(result.get("reason") or "")
            if not match:
                period["legacy_passes" if result["status"] == "pass" else "legacy_failures"] += 1
            elif "blocked" in match[2].lower().split(","):
                period["blocked_reviews"] += 1
            else:
                opened = findings(match[2]) if result["status"] == "fail" else set()
                checked = findings(match[3]) - opened
                period["failed_reviews" if result["status"] == "fail" else "passed_reviews"] += 1
                period["repeat_ids"].extend(sorted(opened & failed))
                period["reopened_ids"].extend(sorted(opened & clear))
                period["rechecked_ids"].extend(sorted(checked & failed))
                failed.update(opened)
                clear.difference_update(opened)
                clear.update(checked & failed)
        previous, current = move.get("before"), move.get("after")
        if move.get("conflict") or not current or previous == current:
            continue
        if current in WORK:
            if previous in QA and kind != "task.qa_verdict":
                period["returns_without_verdict"] += 1
            if previous not in WORK:
                started = at
        elif previous in WORK:
            if current in QA:
                rev = re.match(r"rev=(" + TOKEN + r")(?: |$)", event.get("reason") or "")
                period["deliveries"].append(dict(
                    submitted=event["at"], revision=rev[1] if rev else None,
                    crossed_rollout=(started < cutoff <= at) if cutoff and started else None,
                    elapsed_s=round((at-started).total_seconds(), 3) if started else None))
            started = None
    for metrics in periods.values():
        times = [d["elapsed_s"] for d in metrics["deliveries"] if d["elapsed_s"] is not None]
        metrics["timed_deliveries"] = len(times)
        metrics["median_elapsed_s"] = median(times) if times else None
        comparable = [d["elapsed_s"] for d in metrics["deliveries"]
                      if d["elapsed_s"] is not None and not d["crossed_rollout"]]
        metrics["within_period_count"] = len(comparable)
        metrics["within_period_median_s"] = median(comparable) if comparable else None
    return dict(task=record.get("id"), periods=periods, split_at=split_at,
                unresolved_ids=sorted(failed-clear))


def read_task(client, task_id):
    return client.request("/api/tasks?" + urlencode({"history": task_id}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--history", type=Path, help="Local full history JSON from the card endpoint")
    source.add_argument("--task", help="Task UUID in the current authorized LogicAtlas runner session")
    parser.add_argument("--split-at", help="ISO timestamp of the workflow change with UTC offset")
    args = parser.parse_args()
    try:
        if args.history:
            record = json.loads(args.history.read_text(encoding="utf-8-sig"))
        else:
            if not os.getenv("LA_URL") or not os.getenv("LA_TOKEN"):
                parser.error("Use a signed-in runner session or supply --history.")
            from la import Client
            from errors import AppError
            try:
                client = Client(os.environ["LA_URL"], token=os.environ["LA_TOKEN"], local_dir=Path.cwd())
                record = read_task(client, args.task)
                if record.get("id") != args.task:
                    parser.error("Unexpected task ID in history response.")
            except AppError as error:
                parser.error(f"Cannot read the requested card ({error.status}).")
        print(json.dumps(summarize(record, args.split_at), ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, ImportError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
