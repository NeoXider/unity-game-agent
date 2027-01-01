"""Report time to QA and recurrence from one full LogicAtlas card history. Read only."""
import argparse
from datetime import datetime
import json
import math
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
FULL_HISTORY = "Use --task or supply the full card history from GET /api/tasks?history=<task UUID>."


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("use a timestamp with UTC offset")
    return dt


def findings(value):
    return set(value.lower().split(",")) - {"none", "blocked"}


def history_changes(event):
    changes = event.get("changes") or {}
    fields = event.get("fields") or []
    if not isinstance(changes, dict) or not isinstance(fields, list):
        raise ValueError("invalid card history event")
    missing = {"column", "qa_review"}.intersection(fields) - changes.keys()
    if missing:
        raise ValueError(f"compact history omits {', '.join(sorted(missing))}. {FULL_HISTORY}")
    return changes


def summarize(record, split_at=None):
    """Count only structured verdicts as ID evidence, independently of board moves."""
    history = record.get("history")
    if (not isinstance(history, list) or not history or record.get("history_summary")
            or record.get("next_offset") is not None or record.get("total", len(history)) != len(history)):
        raise ValueError(FULL_HISTORY)
    cutoff = timestamp(split_at) if split_at else None
    periods = {}
    for key in (("before", "after") if cutoff else ("all",)):
        periods[key] = dict(deliveries=[], failed_reviews=0, passed_reviews=0,
                            blocked_reviews=0, legacy_passes=0, legacy_failures=0,
                            releases_without_verdict=0, returns_without_verdict=0,
                            repeat_ids=[], rechecked_ids=[], reopened_ids=[])
    prior, started = None, None
    verdicts, releases, failed, clear = {}, set(), set(), set()
    observations = []
    for event in history:
        at = timestamp(event["at"])
        if prior and at < prior:
            raise ValueError("history is out of chronological order")
        prior = at
        period = periods["all" if not cutoff else "before" if at < cutoff else "after"]
        changes = history_changes(event)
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
            if not isinstance(rid, str) or not rid.strip() or result.get("status") not in {"pass", "fail"}:
                raise ValueError(f"QA verdict lacks its ID or status. {FULL_HISTORY}")
            rid = rid.lower()
            identity = (result["status"], result.get("reason"))
            if rid in verdicts:
                if verdicts[rid] != identity:
                    raise ValueError(f"conflicting duplicate verdict {rid}")
                continue
            verdicts[rid] = identity
            match = AUDIT.fullmatch(result.get("reason") or "")
            if match:
                open_ids, checked_ids = (set(raw.lower().split(",")) for raw in match.group(2, 3))
                if ("blocked" in checked_ids or (result["status"] == "pass") != (open_ids == {"none"})
                        or any("none" in part and len(part) > 1 for part in (open_ids, checked_ids))):
                    raise ValueError(f"inconsistent QA verdict {rid}")
                blocked = "blocked" in open_ids
                opened = findings(match[2])
                checked = findings(match[3]) - opened
                # Preserve scoped evidence without treating a blocked verdict as clearance.
                observations.append(dict(review=rid, at=event["at"], revision=match[1],
                                         blocked=blocked, opened=sorted(opened), checked=sorted(checked)))
            if not match:
                period["legacy_passes" if result["status"] == "pass" else "legacy_failures"] += 1
            else:
                if blocked:
                    period["blocked_reviews"] += 1
                    checked = set()
                else:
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
                unresolved_ids=sorted(failed-clear), observations=observations)


def run_delta(page, task_id, after_id):
    """Filter one completed-run page without trusting unbounded linked chat rows."""
    if not task_id or type(after_id) is not int or after_id < 0:
        raise ValueError("supply the expected task ID and last recorded run ID")
    since = page["since"]
    rows = page["runs"]
    if not isinstance(rows, list) or type(since) not in (int, float) or not math.isfinite(since) or since < 0:
        raise ValueError("invalid agent_runs response")
    total = page["totals"]["runs"]
    if type(total) is not int or total < 0 or total > len(rows) or len(rows) >= 200:
        raise ValueError("possibly incomplete run window, narrow it without advancing the cursor")
    selected = {}
    chat_ids, task_ids = set(), set()
    stale = 0
    for row in rows:
        number, ended = row["id"], row["ended"]
        if (row["task_id"] != task_id or type(number) is not int or number < 1
                or type(ended) not in (int, float) or not math.isfinite(ended) or ended <= 0):
            raise ValueError("unexpected task, run ID or completion time")
        if ended < since:
            stale += 1
            continue
        if number <= after_id:
            continue
        tokens = row.get("tokens") or {}
        duration = row.get("duration_s")
        if duration is not None and (type(duration) not in (float, int) or not math.isfinite(duration) or duration < 0):
            raise ValueError("invalid duration")
        counts = [tokens.get(k) for k in ("input_tokens", "cached_tokens", "output_tokens")]
        if any(v is not None and (type(v) is not int or v < 0) for v in counts):
            raise ValueError("invalid token counter")
        price, pricing = row.get("api_usd"), row.get("price_source")
        if price is not None and (type(price) not in (int, float) or not math.isfinite(price) or price < 0):
            raise ValueError("invalid API cost")
        if pricing is not None and (not isinstance(pricing, str) or not pricing.strip()):
            raise ValueError("invalid API cost source")
        item = dict(id=number, job=row.get("job_id"), status=row["status"], ended=ended,
                    duration_s=duration, fresh=counts[0], cached=counts[1], output=counts[2],
                    api_usd=price, price_source=pricing)
        if selected.setdefault(number, item) != item:
            raise ValueError(f"conflicting metrics for run {number}")
        # A linked chat carries the queried task ID too. Keep this expense,
        # but never present it as time spent implementing or testing the game.
        if row.get("via") == "chat" or row.get("kind") == "chat_unread":
            chat_ids.add(number)
        if row.get("kind") == "task_assigned":
            task_ids.add(number)
    groups = {}
    new_runs = []
    for number in sorted(selected):
        item = selected[number]
        source = "chat" if number in chat_ids else "task" if number in task_ids else "unknown"
        item["source"] = source
        new_runs.append(item)
        totals = groups.setdefault(source, dict(runs=0, duration_s=0, fresh=0, cached=0, output=0,
                                                priced={}, unpriced_runs=0, empty_failures=[]))
        totals["runs"] += 1
        if item["api_usd"] is None or item["price_source"] is None:
            totals["unpriced_runs"] += 1
        else:
            bucket = totals["priced"].setdefault(item["price_source"], dict(runs=0, api_usd=0))
            bucket["runs"] += 1
            bucket["api_usd"] += item["api_usd"]
        if (item["status"] == "failed" and item["duration_s"] == 0
                and all(item[field] is None for field in ("fresh", "cached", "output"))):
            totals["empty_failures"].append(number)
        for key in ("duration_s", "fresh", "cached", "output"):
            if totals[key] is None or item[key] is None:
                totals[key] = None
            else:
                totals[key] += item[key]
    for totals in groups.values():
        for bucket in totals["priced"].values():
            bucket["api_usd"] = round(bucket["api_usd"], 9)
    return dict(last_id=max(selected, default=after_id), excluded_before_since=stale,
                new_runs=new_runs, by_source=groups)


def slot_summary(lines):
    """Count completed unity-slot probes without retaining commands, PIDs or device details."""
    known = {"unity_present", "low_ram_mib", "low_commit_mib", "stability_pending"}
    reasons = {name: 0 for name in sorted(known)}
    seen = set()
    waiting = ready = duplicates = invalid = 0
    elapsed = 0.0
    for line in lines:
        if "unity-slot.py" not in line or "item.completed" not in line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "item.completed":
            continue
        item = event.get("item")
        if not isinstance(item, dict) or item.get("type") != "command_execution":
            continue
        if not re.search(r"(?<![A-Za-z0-9._-])unity-slot[.]py(?![A-Za-z0-9._-])", str(item.get("command", ""))):
            continue
        event_id = item.get("id")
        output = item.get("aggregated_output")
        if not isinstance(event_id, str) or not event_id or not isinstance(output, str):
            invalid += 1
            continue
        found = False
        for index, raw in enumerate(output.splitlines()):
            if not raw.lstrip().startswith("{"):
                continue
            try:
                sample = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(sample, dict) or not {"unity", "elapsed_s", "reasons"} <= sample.keys():
                continue
            duration = sample["elapsed_s"]
            flags = sample["reasons"]
            if (not isinstance(sample["unity"], list) or type(duration) not in (int, float)
                    or not math.isfinite(duration) or duration < 0 or not isinstance(flags, list)
                    or any(not isinstance(flag, str) or flag not in known for flag in flags)
                    or sample.get("status") != ("waiting" if flags else "recheck_lease")
                    or bool(sample["unity"]) != ("unity_present" in flags)):
                continue
            found = True
            key = (event_id, index)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            if flags:
                waiting += 1
                elapsed += duration
                for flag in set(flags):
                    reasons[flag] += 1
            else:
                ready += 1
        if not found:
            invalid += 1
    if not seen:
        raise ValueError("no valid completed Unity slot probes")
    return dict(waiting_probes=waiting, recheck_probes=ready, elapsed_wait_s=round(elapsed, 2),
                reasons=reasons, duplicates=duplicates, unmeasured_commands=invalid)


def read_task(client, task_id):
    return client.request("/api/tasks?" + urlencode({"history": task_id}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--slot-log", type=Path, help="local single-session Codex JSONL with Unity slot probes")
    source.add_argument("--runs", help="agent_runs data object as JSON file, or - for stdin")
    parser.add_argument("--task-id", help="expected task UUID for --runs")
    parser.add_argument("--after-id", type=int, help="last accounted run ID for this task")
    source.add_argument("--history", type=Path, help="Local full history JSON from the card endpoint")
    source.add_argument("--task", help="Task UUID in the current authorized LogicAtlas runner session")
    parser.add_argument("--split-at", help="ISO timestamp of the workflow change with UTC offset")
    args = parser.parse_args()
    try:
        if args.slot_log is not None:
            if args.split_at or args.after_id is not None or args.task_id is not None:
                parser.error("--slot-log is a separate single-session observation")
            with args.slot_log.open(encoding="utf-8-sig", errors="replace") as stream:
                print(json.dumps(slot_summary(stream), separators=(",", ":"), allow_nan=False))
            return
        if args.runs is not None:
            if args.split_at:
                parser.error("--split-at applies only to task history")
            raw = sys.stdin.buffer.read() if args.runs == "-" else Path(args.runs).read_bytes()
            print(json.dumps(run_delta(json.loads(raw.decode("utf-8-sig")), args.task_id, args.after_id),
                             separators=(",", ":"), allow_nan=False))
            return
        if args.after_id is not None or args.task_id is not None:
            parser.error("--task-id and --after-id require --runs")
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
