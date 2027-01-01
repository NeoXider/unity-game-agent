"""Audit one LogicAtlas assignment. No dispatches, model or board changes."""
import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import runpy
import sys
from urllib.parse import urlencode


shared = runpy.run_path(str(Path(__file__).with_name("parallel-production.py")))
required, read = shared["required"], shared["read"]
# Mirror studio_flow.design_task. Verify parity on the target server release.
DESIGN_COLUMNS = {"rd_plan", "rd_todo", "rd_work", "rd_qa", "dev_in", "doing", "qa"}
DESIGN_TAGS = {"gf:final", "gf:design", "gf:polish"}
QA_COLUMNS = {"rd_qa", "gdd_qa", "qa"}
FEATURE_BOUNDARIES = {"project", "area", "service", "process"}
# Current agent_inbox.RESOURCE_WAITS, plus older agents and folder locks.
RESOURCE_WAITS = {"resource_wait", "unity_wait", "project_wait", "folder_wait",
                  "unity_project_wait", "unity_slot_wait", "unity_memory_wait", "unity_check_wait"}


def tags(task):
    labels = task.get("labels") or task.get("tags") or []
    if not isinstance(labels, list) or not all(isinstance(s, str) for s in labels):
        raise ValueError("use full task data with a label list")
    return set(labels)


def design_task(task):
    return (required(task, "column") in DESIGN_COLUMNS
            and task.get("work_type", "task") not in {"project", "process"}
            and bool(DESIGN_TAGS & tags(task)))


def dispatch_plan(task, profile, intent):
    """Match the approved scope. Never infer it from the title or strip tags."""
    agent = required(profile["agent"], "id")
    marked = design_task(task)
    if intent not in {"functional", "design", "polish", "final"}:
        raise ValueError("provide the authorized work intent")
    # The server omits the switch when it is disabled or hidden from this viewer.
    restricted = profile.get("design_route_per_task", False if profile.get("can_manage") is True else None)
    if type(restricted) is not bool:
        raise ValueError("unconfirmed design route policy")
    special = marked and restricted
    route = profile.get("design_route_id") if special else profile.get("routes", {}).get("active_id")
    flags = []
    if tags(task) & shared["HOLDS"] or task["column"] in {"done", "gf_history", "gf_shipped"}:
        flags.append("held-or-closed")
    if task.get("external_claim") and task["column"] in QA_COLUMNS:
        flags.append("external-claim-at-review")
    if restricted:
        if marked and intent == "functional":
            flags.append("check-design-labels-against-functional-scope")
        if not marked and intent != "functional" and task["column"] in DESIGN_COLUMNS:
            flags.append("check-missing-design-route")
        if special and (not route or not any(r.get("id") == route for r in profile["routes"]["items"])):
            flags.append("missing-design-profile")
    return dict(task=required(task, "id"), agent=agent, intent=intent, column=task["column"],
                design_labels=sorted(DESIGN_TAGS & tags(task)), dedicated=special,
                configured_route=route, flags=flags)


def seconds(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("invalid server time")
    return value


def reviewer(task):
    review = task.get("qa_review") or {}
    if review.get("status") == "reserved":
        required(review, "id")
        return required(review, "reviewer_id")
    return None


def observed_retry(agent, task):
    if agent.get("retry_task_id") != task:
        return None
    entry = agent.get("retry")
    if not isinstance(entry, dict) or not isinstance(entry.get("reason"), str):
        return None
    retry = {"reason": entry["reason"]}
    if entry.get("at") is not None:
        retry["at"] = seconds(entry["at"])
    return retry


def inspect_job(task, profile, intent, presence, runs, job_id=None):
    """Require the same assignment, not a chat, a stale attempt or an idle online agent."""
    out = dispatch_plan(task, profile, intent)
    tid, aid = out["task"], out["agent"]
    review = reviewer(task)
    if (review or task.get("assignee")) != aid:
        raise ValueError("assignment changed, reread the task")
    if review:
        out["reservation"] = task["qa_review"]["id"]
    if job_id is not None and (type(job_id) is not int or job_id <= 0):
        raise ValueError("invalid job ID")
    agents = [a for a in presence["agents"] if a["id"] == aid]
    if len(agents) != 1:
        raise ValueError("no unique presence for this agent")
    agent, now = agents[0], seconds(presence["now"])
    out["observed_at"] = now
    if agent.get("run_state") != "active":
        out["flags"].append("verify-agent-mode")
    if "held-or-closed" in out["flags"] or agent.get("run_state") != "active":
        return dict(out, state="held")
    status = (task.get("qa_review") or {}).get("status")
    # The light board has ready + qa-loop during handoff. The old author's
    # heartbeat may still be visible while the runner is returning its result.
    feature = task.get("feature") if task["column"] in QA_COLUMNS and not status else None
    if not feature and task["column"] in QA_COLUMNS and (status == "awaiting_reservation" or
            (not status and {"ready", "qa-loop"} <= tags(task))):
        return dict(out, state="awaiting-reviewer")
    pending = [q for q in profile["queue"]["next"]
               if q.get("kind") == "task_assigned" and q.get("task_id") == tid]
    assigned = [j for j in agent["jobs"] if j.get("kind") == "task_assigned"
                and j.get("task_id") == tid and not j.get("reply_only")]
    matched = [j for j in assigned if j.get("run")]
    active = [j["run"] for j in matched]
    ids = {q["job_id"] for q in pending} | {r["id"] for r in active}
    if not all(type(i) is int and i > 0 for i in ids):
        raise ValueError("invalid observed job ID")
    if len(ids) > 1 or len(assigned) > 1:
        out["flags"].append("multiple-jobs-reconcile-first")
        return dict(out, state="conflict", jobs=sorted(ids))
    if job_id is not None and ids and job_id not in ids:
        return dict(out, state="different-job", jobs=sorted(ids))
    job_id = job_id or next(iter(ids), None)
    out["job_id"] = job_id
    out["attempts"] = [{k: row.get(k) for k in ("id", "status", "model", "effort", "duration_s", "started",
                                                "reason_code", "next_action")}
                       for row in runs["runs"] if job_id and row.get("job_id") == job_id
                       and row.get("agent_id") == aid and row.get("task_id") == tid
                       and row.get("kind") == "task_assigned" and row.get("via") != "chat"]
    if assigned:
        activity = assigned[0].get("activity")
        if activity in RESOURCE_WAITS:
            return dict(out, state="resource-wait", reason=activity)
        if not active:
            # The runner owns the offer even before it reports its first tool.
            return dict(out, state="awaiting-heartbeat")
    elif (agent.get("state") == "waiting" and agent.get("pending_task_id") == tid
          and agent.get("pending_activity") in RESOURCE_WAITS):
        return dict(out, state="resource-wait", reason=agent["pending_activity"])
    if active:
        job = matched[0]
        if (job.get("activity") == "review") != bool(review):
            return dict(out, state="unconfirmed-reservation")
        run = active[0]
        start, beat, expiry = (seconds(run[k]) for k in ("started_at", "heartbeat_at", "expires_at"))
        if (not (0 < start <= beat <= now < expiry)
                or agent["state"] not in {"working", "reviewing"}):
            return dict(out, state="unconfirmed-lease")
        # Alert before expiry, without presuming that the worker has stopped.
        if now - beat >= (expiry - beat) * .75:
            return dict(out, state="check-heartbeat", heartbeat_age_s=round(now-beat, 2),
                        remaining_s=round(expiry-now, 2))
        if job is not agent["jobs"][0]:
            return dict(out, state="unconfirmed-route")
        # active_dispatch is only defined for jobs[0]. The profile often shows
        # a regular fallback while a design task is actually running elsewhere.
        actual = agent.get("active_dispatch", agent)
        if not actual.get("model"):
            return dict(out, state="unconfirmed-lease")
        if out["dedicated"]:
            pinned = next((r for r in profile["routes"]["items"] if r.get("id") == out["configured_route"]), {})
            if any(not pinned.get(k) or pinned[k] != actual.get(k) for k in ("engine", "model", "effort")):
                out["flags"].append("verify-design-model-and-effort")
        # Never fold the duration of a failed provider attempt into queue time.
        attempts = out["attempts"]
        if (matched[0].get("since") and len(runs["runs"]) < 50
                and all(a.get("started") is not None for a in attempts)):
            since = datetime.fromisoformat(matched[0]["since"].replace("Z", "+00:00"))
            first = min([start] + [seconds(a["started"]) for a in attempts])
            if since.tzinfo and since.timestamp() <= first:
                out["observed_wait_s"] = round(first-since.timestamp(), 2)
        return dict(out, state="live", engine=actual.get("engine"), model=actual.get("model"), effort=actual.get("effort"),
                    heartbeat_age_s=round(now-beat, 2), attempt_s=round(now-start, 2))
    retry = observed_retry(agent, tid)
    if retry:
        out["retry"] = retry
    if pending:
        created = datetime.fromisoformat(required(pending[0], "created").replace("Z", "+00:00"))
        if created.tzinfo is None or created.timestamp() > now:
            raise ValueError("queue timestamp needs a timezone and cannot be in the future")
        if retry == {"reason": "queued"} and agent.get("state") == "waiting":
            last = max((row for row in out["attempts"] if type(row.get("id")) is int and row["id"] > 0),
                       key=lambda row: row["id"], default={})
            if (last.get("status") == "limited" and last.get("reason_code") == "route_retry"
                    and last.get("next_action") == "wait_for_takeover"):
                out["flags"].append("queued-after-route-failure")
                checklist = task.get("checklist")
                if isinstance(checklist, list) and checklist and all(
                        isinstance(item, dict) and item.get("done") is True for item in checklist):
                    out["flags"].append("completed-checklist-on-retry")
        return dict(out, state="queued", queue_age_s=round(now-created.timestamp(), 2))
    if retry:
        return dict(out, state="runner-recheck")
    if review:
        return dict(out, state="reserved")
    if feature:
        return dict(out, state="feature-qa", feature=feature)
    # A previous attempt can be followed by a provider fallback on the same job.
    return dict(out, state="no-current-lease")


def owning_feature(rows, row):
    """Find the feature reviewed by the queue for a work item."""
    if row.get("work_type") == "feature":
        return None
    seen = set()
    parent_id = row.get("parent_id")
    while isinstance(parent_id, str) and parent_id and parent_id not in seen:
        parent = rows.get(parent_id)
        if not parent or parent.get("work_type") in FEATURE_BOUNDARIES:
            return None
        if parent.get("work_type") == "feature":
            return parent_id
        seen.add(parent_id)
        parent_id = parent.get("parent_id")
    return None


def read_assignment(client, task_id, intent, *, candidate=None, job_id=None):
    """Use the current signed-in runner. Avoid printing documents or private profile contents."""
    def card():
        rows = client.request("/api/tasks?summary=1")["tasks"]
        row = rows[task_id]
        result = dict(id=task_id, **{k: row.get(k) for k in ("column", "work_type", "assignee",
                                                             "labels", "tags", "external_claim", "qa_review",
                                                             "checklist")})
        if row.get("column") in QA_COLUMNS:
            result["feature"] = owning_feature(rows, row)
        return result
    first = card()
    assignee = candidate or reviewer(first) or required(first, "assignee")
    profile = client.request("/api/agents/profile?" + urlencode({"agent_id": assignee}))
    if required(profile["agent"], "id") != assignee:
        raise ValueError("unexpected agent profile")
    if candidate:
        result = dispatch_plan(first, profile, intent)
        result["state"] = "preflight"
    else:
        runs = client.request("/api/agents/runs?" + urlencode(dict(task=task_id, agent=assignee, limit=50)))
        presence = client.request("/api/agents/presence")
        result = inspect_job(first, profile, intent, presence, runs, job_id)
    if first != card():
        raise ValueError("assignment or routing changed while sampling, re-read")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--task", help="task ID in an authenticated LogicAtlas runner environment")
    source.add_argument("--snapshot", type=Path, help="local task and profile pair, preflight only")
    parser.add_argument("--intent", required=True, choices=["functional", "design", "polish", "final"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--candidate", help="agent ID for pre-assignment routing only")
    mode.add_argument("--job", type=int, help="check a known assignment ID, including any fallback")
    args = parser.parse_args(argv)
    try:
        if args.snapshot:
            if args.job is not None or args.candidate:
                parser.error("--snapshot includes its own candidate and cannot confirm live work")
            item = read(args.snapshot)
            result = dispatch_plan(item["task"], item["profile"], args.intent)
            result["state"] = "preflight"
        else:
            if not os.getenv("LA_URL") or not os.getenv("LA_TOKEN"):
                parser.error("use an authenticated runner session or a local --snapshot")
            from la import Client
            from errors import AppError
            try:
                client = Client(os.environ["LA_URL"], token=os.environ["LA_TOKEN"], local_dir=Path.cwd())
                result = read_assignment(client, args.task, args.intent,
                                         candidate=args.candidate, job_id=args.job)
            except AppError as error:
                parser.error(f"Cannot inspect assignment ({error.status})")
        print(json.dumps(result, indent=2, allow_nan=False))
        return int(bool(result["flags"]) or result["state"] not in {"preflight", "live"})
    except (OSError, KeyError, ValueError, TypeError, AttributeError, ImportError) as error:
        print(f"Invalid dispatch evidence: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
