"""Portable tests for same-game parallel delivery planning."""
import copy
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest


api = runpy.run_path(str(Path(__file__).with_name("parallel-production.py")))
plan = api["plan"]


class Production(unittest.TestCase):
    def setUp(self):
        self.game = dict(id="g", t="Game", work_type="project", column="games_work", tags=["#game"])
        self.producer = dict(id="s", t="GDD", work_type="task", column="gdd_work", parent_id="g", tags=["gf:gdd"])
        self.board = dict(rev="v1", detail="full", next_cursor=None, tasks=[self.game, self.producer])
        self.brief = dict(game="g", source="s", revision="a"*40, mode="active",
                          loop="pair", mood="calm", music="lobby", sound="quiet", events="win",
                          screens="home, board", style="night", motion_reference="GDD/video", approved_spec="TZ v2", interface="onWin(points)")

    def get(self):
        return plan(self.board, self.brief)

    def simulate(self):
        batch = self.get()["batch"]
        for a in batch["actions"]:
            row = dict(a, id=a["ref"], parent_id=a["parent_id"].lstrip("$"))
            self.board["tasks"].append(row)
        self.board["rev"] = "v2"

    def test_human_choice_belongs_only_to_design(self):
        node = api["read"](api["TEMPLATE"])
        self.assertNotIn("rd_approval", node["workflow"]["columns"])
        self.assertNotIn("rd_work", node["workflow"]["columns"])
        self.assertEqual(len(node["children"]), 5)
        design, *lanes = node["children"]
        self.assertEqual(design["stage"], "project_work")
        self.assertEqual(design["workflow"]["columns"][:3], ["project_todo", "rd_plan", "rd_approval"])
        self.assertNotIn("doing", design["workflow"]["columns"])
        self.assertNotIn("rd_work", design["workflow"]["columns"])
        for worker in lanes:
            self.assertEqual(worker["stage"], "project_todo")
            self.assertNotIn("Unity", worker["labels"])
            self.assertNotIn("gf:v1", worker["labels"])
        self.simulate()
        for row in self.board["tasks"][4:]:
            self.assertEqual(row["parent_id"], "choice" if row["id"] == "design" else "materials")

    def test_finish_materials_reuses_one_workspace_on_changed_inputs(self):
        self.producer["column"] = "doing"
        self.simulate()
        workspace, track, design = self.board["tasks"][2:5]
        design["status"] = "Выбрана концепция №2"
        for row in self.board["tasks"][3:]:
            row["column"] = "gf_history"
        finish = api["finish_materials"]
        b = finish(self.board, "g")
        self.assertTrue(b["batch"]["dry_run"])
        self.assertEqual(b["batch"]["actions"], [{"action":"move", "id":"materials", "to":"gf_history"}])
        workspace["column"] = "gf_history"
        self.assertIsNone(finish(self.board, "g")["batch"])
        # Pin the prior selected style for UI and animation, so only new sound data changes.
        for row in self.board["tasks"][5:]:
            if row["id"] in {"ui", "motion"}:
                key = self.get()["inputs"][row["id"]]
                row["labels"] = [t for t in row["labels"] if not t.startswith("input:")] + [key]
        self.assertIsNone(self.get()["batch"])
        self.brief["sound"] = "new contact timing"
        delta = self.get()["batch"]["actions"]
        self.assertEqual([(a["action"], a["id"]) for a in delta],
                         [("move", "materials"), ("update", "sfx"), ("move", "sfx")])
        self.assertEqual(delta[0]["to"], "project_work")
        workspace["column"] = "project_work"
        row = next(r for r in self.board["tasks"] if r["id"] == "sfx")
        row.update(column="doing", labels=delta[1]["labels"])
        self.assertIsNone(self.get()["batch"])

    def test_finish_materials_rejects_active_held_or_incomplete(self):
        self.simulate()
        def check():
            with self.assertRaises(ValueError):
                api["finish_materials"](self.board, "g")
        check()
        for row in self.board["tasks"][3:]:
            row["column"] = "gf_history"
        self.board["next_cursor"] = "more"
        check()
        self.board["next_cursor"] = None
        for change in (dict(column="doing"), dict(tags=["paused"]),
                       dict(qa_review={"status":"reserved"}), dict(external_claim={"id":"x"})):
            row = self.board["tasks"][-1]
            before = row.copy()
            row.update(change)
            check()
            self.board["tasks"][-1] = before
        self.board["tasks"][2]["assignee"] = "artist"
        check()

    def test_create_once_and_start_early(self):
        batch = self.get()["batch"]
        self.assertTrue(batch["dry_run"])
        self.assertEqual(self.get()["batch"]["key"], batch["key"])
        self.assertEqual([a["ref"] for a in batch["actions"]], ["materials", "choice", "design", "music", "sfx"])
        self.simulate()
        self.assertIsNone(self.get()["batch"])
        self.producer["column"] = "doing"
        later = self.get()["batch"]["actions"]
        self.assertEqual([a["ref"] for a in later], ["motion", "ui"])
        self.assertIn("Без финального оформления", later[0]["document"])

    def test_prepared_tasks_activate_without_duplication(self):
        template = api["read"](api["TEMPLATE"])
        self.board["tasks"].append(dict(template, id="p", parent_id="g", column="project_work"))
        track, *siblings = template["children"]
        self.board["tasks"].append(dict(track, id="choice", parent_id="p", column="project_work"))
        for n, child in enumerate(track["children"] + siblings):
            self.board["tasks"].append(dict(child, id=f"w{n}", parent_id="choice" if n == 0 else "p", column="project_todo"))
        self.assertEqual([a["action"] for a in self.get()["batch"]["actions"]], ["update", "move"]*3)
        self.board["tasks"][5]["labels"].append("paused")
        r = self.get()
        self.assertEqual(r["reconcile"]["music"], "held")
        self.assertEqual(len(r["batch"]["actions"]), 4)

    def test_reuse_design_from_existing_workflow(self):
        existing = dict(id="early", parent_id="g", column="rd_approval", work_type="task", tags=["gf:design"])
        self.board["tasks"].append(existing)
        self.producer["column"] = "doing"
        self.assertIn("design", self.get()["reconcile"])
        existing.update(column="rd_todo", status="Выбрана концепция №3")
        p = self.get()
        self.assertEqual(p["choice"], "3")
        self.assertNotIn("design", [a["ref"] for a in p["batch"]["actions"]])
        self.assertIn('"selection": "3"', p["batch"]["actions"][-1]["document"])

    def test_changed_mood_reopens_only_music(self):
        self.simulate()
        self.board["tasks"][4].update(column="rd_todo", status="Выбрана концепция №4")
        self.brief["revision"] = "b"*40
        self.assertEqual(self.get()["reconcile"], {})
        self.brief["mood"] = "loud"
        self.assertEqual(list(self.get()["reconcile"]), ["music"])
        self.assertIsNone(self.get()["batch"])

    def test_ui_can_start_neutral_and_refresh_once_after_choice(self):
        self.producer["column"] = "doing"
        self.simulate()
        self.assertIsNone(self.get()["batch"])
        self.board["tasks"][-1]["column"] = "gf_history"
        self.board["tasks"][4].update(column="rd_todo", status="Выбрана концепция №2")
        delta = self.get()["batch"]["actions"]
        self.assertEqual([(a["action"], a["id"]) for a in delta], [("update", "ui"), ("move", "ui")])
        self.assertIn('"selection": "2"', delta[0]["document"])
        prior = next(t for t in self.board["tasks"][-1]["labels"] if t.startswith("input:"))
        self.assertIn(prior, delta[0]["document"])
        self.assertIn("SHA-256", delta[0]["document"])
        self.assertNotIn(prior, delta[0]["labels"])
        self.board["tasks"][-1].update(column="doing", labels=delta[0]["labels"])
        self.assertIsNone(self.get()["batch"])
        self.brief["events"] = "new reward"
        self.assertEqual(set(self.get()["reconcile"]), {"ui", "sfx", "motion"})
        self.assertIsNone(self.get()["batch"])

    def test_motion_needs_reference_and_cannot_trigger_another_wave(self):
        self.producer["column"] = "doing"
        with self.assertRaisesRegex(ValueError, "motion_reference"):
            plan(self.board, dict(self.brief, motion_reference=""))
        self.simulate()
        self.assertIsNone(self.get()["batch"])
        self.brief["motion_reference"] = "recording from the latest build"
        self.assertIn("motion", self.get()["reconcile"])
        self.assertNotIn("ui", self.get()["reconcile"])
        with self.assertRaisesRegex(ValueError, "another wave"):
            plan(self.board, dict(self.brief, source="motion"))

    def test_block_invalid_input_and_recursion(self):
        for delta in [dict(mode="paused"), dict(mode="answer_only"), dict(revision="short"),
                      dict(game="missing"), dict(screens="")]:
            with self.subTest(delta=delta), self.assertRaises((KeyError, ValueError)):
                plan(self.board, dict(self.brief, **delta))
        with self.assertRaises(ValueError):
            plan(dict(self.board, next_cursor="page2"), self.brief)
        for column in ("gf_doc_qa", "rd_qa", "done"):
            self.producer["column"] = column
            with self.assertRaises(ValueError):
                self.get()
        self.producer.update(column="doing", tags=["gf:ui-kit"])
        with self.assertRaises(ValueError):
            self.get()

    def test_duplicate_and_changed_handoffs(self):
        self.simulate()
        self.board["tasks"].append(copy.deepcopy(dict(self.board["tasks"][-1],id="duplicate")))
        with self.assertRaises(ValueError):
            self.get()
        self.board["tasks"].pop()
        self.board["tasks"][4].update(column="rd_todo", status="Выбрана концепция №4")
        for row in self.board["tasks"][5:]:
            row["column"] = "gf_history"
        p = self.get()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            items = {}
            for lane, stamp in p["inputs"].items():
                (root/lane).write_bytes(lane.encode())
                items[lane] = dict(input=stamp, task=lane, verified=True,
                                   files=[dict(file=lane, sha256=hashlib.sha256(lane.encode()).hexdigest())])
            check = api["check_package"]
            check(p, items, root)
            with self.assertRaisesRegex(ValueError, "worker handoff"):
                check(dict(p, states=dict(p["states"], music="doing")), items, root)
            for bad in (dict(task="wrong"),dict(input="old"),dict(verified=False),dict(files=[])):
                with self.assertRaises(ValueError):
                    check(p, dict(items, music=dict(items["music"], **bad)), root)
            with self.assertRaises(ValueError):
                check(p, {}, root)
            (root/"sfx").write_bytes(b"overwritten")
            with self.assertRaises(ValueError):
                check(p, items, root)


if __name__ == "__main__":
    unittest.main()
