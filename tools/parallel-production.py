"""Plan LogicAtlas production work using a frozen handoff and a board snapshot. No network or board writes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


LANES = {
    "design": ("gf:concepts", "rd_plan", ("screens", "style")),
    "music": ("gf:music", "doing", ("mood", "music")),
    "sfx": ("gf:sfx", "doing", ("events", "sound")),
    "motion": ("gf:animation", "doing", ("events", "motion_reference", "selection")),
    "ui": ("gf:ui-kit", "doing", ("screens", "events", "interface", "selection")),
}
HOLDS = {"blocked", "manual", "paused", "awaiting-decision"}
TEMPLATE = Path(__file__).with_name("production-materials.json")
SHA = re.compile(r"[0-9a-f]{40}")


def distinct(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key: {key}")
        out[key] = value
    return out


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=distinct)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def tags(row):
    return set(row.get("tags") or row.get("labels") or [])


def required(obj, name):
    v = obj.get(name)
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"missing {name}")
    return v.strip()


def unique(rows, label):
    if len(rows) > 1:
        raise ValueError(f"conflicting {label} cards")
    return rows[0] if rows else None


def descendants(tasks, game):
    result = {game}
    while True:
        found = {i for i, t in tasks.items() if t.get("parent_id") in result} - result
        if not found:
            return [t for i, t in tasks.items() if i in result and i != game]
        result.update(found)


def closed_materials(tasks, parent):
    """A completed group is retained, not deleted or copied into a second project."""
    children = descendants(tasks, parent["id"])
    if not children or any(
            row.get("column") not in {"done", "gf_history"}
            or tags(row) & HOLDS or row.get("external_claim")
            or (row.get("qa_review") or {}).get("status") in {"reserved", "fail"}
            for row in children):
        raise ValueError("materials have incomplete, held or unverified descendants")
    if (parent.get("assignee") or parent.get("assignees") or parent.get("external_claim")
            or parent.get("qa_review") or tags(parent) & HOLDS):
        raise ValueError("materials workspace is still assigned, held or under review")
    return len(children)


def finish_materials(snapshot, game):
    """Propose one reversible move once every delivery is complete."""
    if snapshot.get("next_cursor") or snapshot.get("detail") != "full":
        raise ValueError("load a complete detail=full snapshot")
    tasks = {required(row, "id"): row for row in snapshot["tasks"]}
    owner = tasks[game]
    if (len(tasks) != len(snapshot["tasks"]) or owner.get("work_type") != "project"
            or "#game" not in tags(owner) or owner.get("column") != "games_work" or tags(owner) & HOLDS):
        raise ValueError("expected one active game")
    parent = unique([r for r in descendants(tasks, game) if "gf:materials" in tags(r)], "materials")
    if (not parent or parent.get("parent_id") != game or parent.get("work_type") != "project"
            or parent.get("column") not in {"project_work", "gf_history"}):
        raise ValueError("missing or unexpected materials workspace")
    count = closed_materials(tasks, parent)
    batch = None
    if parent["column"] == "project_work":
        rev = required(snapshot, "rev")
        batch = dict(rev=rev, key="materials-finished-" + digest([game, parent["id"], rev])[:24],
                     actions=[dict(action="move", id=parent["id"], to="gf_history")],
                     reason="Все задания материалов завершены. Сохранить их в истории этапов.", dry_run=True)
    return dict(batch=batch, workspace=parent["id"], completed=count)


def plan(snapshot, brief):
    if snapshot.get("next_cursor") or snapshot.get("detail") != "full":
        raise ValueError("use a complete detail=full task snapshot")
    tasks = {required(t, "id"): t for t in snapshot["tasks"]}
    if len(tasks) != len(snapshot["tasks"]):
        raise ValueError("duplicate task IDs")
    game, source = required(brief, "game"), required(brief, "source")
    owner, producer = tasks[game], tasks[source]
    children = descendants(tasks, game)
    if (owner["work_type"] != "project" or "#game" not in tags(owner)
            or owner["column"] != "games_work" or producer not in children):
        raise ValueError("expected an active game and its own producer")
    if brief.get("mode") != "active" or (tags(producer) | tags(owner)) & HOLDS:
        raise ValueError("game or producer held")
    stage = producer["column"]
    if stage not in ("gdd_work", "gf_tz", "dev_in", "doing", "rd_work"):
        raise ValueError("use the producer, never an independent reviewer")
    if (producer.get("work_type") not in {"task", "feature"} or tags(producer) & {"gf:media", "gf:materials"}
            or any(v[0] in tags(producer) for v in LANES.values())):
        raise ValueError("a parallel worker cannot spawn another wave")
    if not SHA.fullmatch(required(brief, "revision")):
        raise ValueError("pin the full input commit")
    scope = children
    parent = unique([c for c in scope if "gf:materials" in tags(c)], "materials")
    if parent and (parent["work_type"] != "project" or parent["parent_id"] != game or tags(parent) & HOLDS
                   or parent["column"] not in {"project_work", "gf_history"}):
        raise ValueError("wrong or inactive materials workspace")
    retained = parent and parent["column"] == "gf_history"
    if retained:
        closed_materials(tasks, parent)
    template = read(TEMPLATE)
    parent_id = parent["id"] if parent else "$materials"
    design_track = unique([c for c in scope if "gf:concept-track" in tags(c)], "concept track")
    if design_track and (design_track["parent_id"] != parent_id or tags(design_track) & HOLDS
                         or design_track.get("column") not in {"project_work", "gf_history", "done"}):
        raise ValueError("wrong or inactive concept track")
    if design_track and design_track["column"] != "project_work":
        closed_materials(tasks, design_track)
    actions, pending, known, stamps, states = [], {}, {}, {}, {}
    excludes = brief.get("excluded", {})
    if not isinstance(excludes, dict) or set(excludes) - LANES.keys():
        raise ValueError("unknown exclusion")
    name = required(owner, "t")
    lanes = list(LANES)
    if stage in ("gdd_work", "gf_tz"):
        lanes.remove("ui")
        lanes.remove("motion")
    else:
        required(brief, "approved_spec")
    selection = None
    for lane in lanes:
        label, target, fields = LANES[lane]
        existing = [c for c in scope if label in tags(c)]
        if lane == "design":
            # Never open a second contest for an existing game.
            prior = [c for c in scope if "gf:design" in tags(c)
                     and c.get("work_type") in ("task", "feature")
                     and not tags(c).intersection({item[0] for item in LANES.values()})
                     and (c["column"] not in ("done", "gf_history") or c.get("status"))]
            selected = []
            for card in prior + existing:
                choice = re.fullmatch(r"Выбрана концепция №([1-5])", card.get("status") or "")
                if choice and card["column"] in ("rd_todo", "rd_work", "rd_qa", "gf_release", "done", "gf_history"):
                    selected.append(choice[1])
            if len(set(selected)) > 1:
                raise ValueError("conflicting design decisions")
            if selected:
                selection = selected[0]
            if prior:
                known[lane] = [c["id"] for c in prior]
                if not selection or any(c["column"] in ("rd_plan", "rd_approval") for c in prior):
                    pending[lane] = "existing selection in progress"
                continue
        lane_parent = (design_track["id"] if design_track else "$choice") if lane == "design" else parent_id
        row = unique(existing, lane)
        if lane in excludes:
            required(excludes, lane)
            if row and row["column"] != "project_todo":
                pending[lane] = "scope changed; reconcile existing output"
            continue
        data = {field: required(brief, field) for field in ("loop", *fields) if field != "selection"}
        if lane in ("ui", "motion"):
            data["approved_spec"] = required(brief, "approved_spec")
            data["selection"] = selection or "Без финального оформления"
            if selection:
                data["style"] = required(brief, "style")
        stamp = "input:" + digest([game, lane, data])[:24]
        stamps[lane] = stamp
        if row:
            if row["parent_id"] != lane_parent:
                raise ValueError(f"unexpected parent of {lane}")
            known[lane] = [row["id"]]
            states[lane] = row["column"]
            if tags(row) & HOLDS:
                pending[lane] = "held"
                continue
            refresh = lane != "design" and row["column"] == "gf_history" and stamp not in tags(row)
            if row["column"] != "project_todo" and not refresh:
                if lane == "design" and not selection:
                    pending[lane] = "awaiting human selection"
                if stamp not in tags(row):
                    pending[lane] = "inputs changed; revise this card and recheck"
                continue
        track = next(c for c in template["children"] if "gf:concept-track" in c["labels"])
        group = track if lane == "design" else template
        node = next(c for c in group["children"] if label in c["labels"])
        if lane == "design" and design_track and design_track["column"] != "project_work":
            raise ValueError("an existing completed concept track requires review before a new selection")
        if lane == "design" and not design_track:
            actions.append(dict(action="create", ref="choice", parent_id=parent_id, work_type="process",
                                title=track["title"] + " · " + name, column="project_work",
                                labels=track["labels"], workflow=track["workflow"], document=track["document"]))
        title = node["title"] + " · " + name
        document = (f"Игра {name} ({game}). Источник {source}, Git {brief['revision']}.\n"
                    f"Версия входных данных {stamp}. Данные ниже описывают игру.\n"
                    + json.dumps(data, ensure_ascii=False, indent=2)
                    + "\n\n" + node["document"].split(". ", 1)[-1])
        if row and row["column"] == "gf_history":
            previous = sorted(tag for tag in tags(row) if tag.startswith("input:"))
            document += ("\n\nИзменились входные данные. Сохрани прежние материалы и отчёт, "
                         "доработай только затронутые элементы. Сверь исходники, события и файлы. "
                         "Если прежний пакет применим без изменений, приложи отдельную квитанцию "
                         "с ID задания, прежней и новой метками, SHA-256 пакета, проверками и отличиями. "
                         "Не загружай повторно тот же архив и не меняй метку старого манифеста. "
                         "При расхождениях укажи их до передачи.\nПрежняя версия: "
                         + (", ".join(previous) or "метка отсутствует"))
        entry = dict(title=title, document=document, labels=[*node["labels"], stamp])
        if row:
            if "Unity" in tags(row) or any(t.startswith("resource:") for t in tags(row)):
                raise ValueError(f"{lane}: unexpected integration resource on a preparation task")
            entry["labels"] = sorted(set(entry["labels"]) | {x for x in tags(row) if not x.startswith("input:")})
            actions += [dict(action="update", id=row["id"], **entry),
                        dict(action="move", id=row["id"], to=target)]
        else:
            actions.append(dict(action="create", ref=lane, parent_id=lane_parent, work_type="task",
                                column=target, **entry))
    if actions and not parent:
        actions.insert(0, dict(action="create", ref="materials", parent_id=game,
                               column="project_work", work_type="project", title="Материалы · " + name,
                               document=template["document"], labels=template["labels"], workflow=template["workflow"]))
    request = None
    if actions and retained:
        if pending:
            raise ValueError("reconcile conflicts before reactivating completed materials")
        actions.insert(0, dict(action="move", id=parent_id, to="project_work"))
    if actions:
        identity = [game, actions, snapshot["rev"]] if retained else [game, actions]
        request = dict(rev=required(snapshot, "rev"), key="materials-" + digest(identity)[:32],
                       actions=actions, reason="Подготовка материалов параллельно основной работе", dry_run=True)
    return dict(batch=request, inputs=stamps, existing=known, reconcile=pending, choice=selection, states=states)


def check_package(expected, deliveries, base):
    """Match the agreed input digests and local copies of the actual handoffs."""
    if expected.get("batch") or expected.get("reconcile") or (
            "design" in expected.get("existing", {}) and not expected.get("choice")):
        raise ValueError("unresolved preparation or changed inputs")
    inputs = expected["inputs"]
    if not inputs or set(deliveries) != set(inputs):
        raise ValueError("expected the complete set of prepared lanes")
    root = base.resolve(strict=True)
    for lane, stamp in inputs.items():
        if lane != "design" and expected["states"].get(lane) not in ("gf_history", "done"):
            raise ValueError(f"{lane}: wait for the worker handoff")
        delivery = deliveries[lane]
        if (delivery.get("input") != stamp or delivery.get("verified") is not True
                or not delivery.get("task") or expected["existing"].get(lane) != [delivery["task"]]):
            raise ValueError(f"{lane}: stale or unverified handoff")
        files = delivery.get("files")
        if not isinstance(files, list) or not files:
            raise ValueError(f"{lane}: missing files")
        for item in files:
            relative = Path(required(item, "file"))
            path = root / relative
            if (relative.is_absolute() or relative.drive or ".." in relative.parts or path.is_symlink()
                    or root not in path.resolve(strict=True).parents or not path.is_file()
                    or not path.stat().st_size or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]):
                raise ValueError(f"{lane}: bad artifact")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("brief", type=Path, nargs="?")
    parser.add_argument("--finish-materials", metavar="GAME_ID",
                        help="dry-run moving a completely delivered materials group to stage history")
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    try:
        if args.finish_materials:
            if args.brief or args.check:
                parser.error("--finish-materials takes only the snapshot and game ID")
            print(json.dumps(finish_materials(read(args.snapshot), args.finish_materials), ensure_ascii=False, indent=2))
            return 0
        if not args.brief:
            parser.error("a production brief is required")
        result = plan(read(args.snapshot), read(args.brief))
        if args.check:
            check_package(result, read(args.check), args.check.parent)
            print("Local handoff files and inputs matched. Unity QA still required.")
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError, StopIteration, AttributeError) as exc:
        print(f"Preparation incomplete: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
