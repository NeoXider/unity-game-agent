"""Offline contract tests. Requires Pillow. Region tests also use NumPy and OpenCV."""
import importlib.util
import json
from copy import deepcopy
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parent
ui = runpy.run_path(str(ROOT / "ui-review.py"))


class ChestRevealTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.spec = dict(reveal_steps=["closed", "lift", "burst", "fall", "reward"],
                         chest_fx=["burst", "fall"])
        frames = [dict(stage=name, image=name + ".png", frame=i, result_visible=i == 4)
                  for i, name in enumerate(self.spec["reveal_steps"])]
        self.case = dict(revision="v1", image="reward.png",
                         reveal=dict(subject=[110, 50, 210, 146], revision="v1", frames=frames))
        for i, name in enumerate(self.spec["reveal_steps"]):
            self.render(name, i, effects=i in (2, 3))

    def render(self, name, i, effects=False, shift=None, flash=False, sparks=True):
        im = Image.new("RGB", (320, 196), "white" if flash else "black")
        im.paste("gold", (120, 84-i*5, 200, 125))
        if effects:
            im.paste((50, 34, 20), (66, 65, 110, 135))
            im.paste((50, 34, 20), (210, 65, 254, 135))
            if sparks:
                for x in [76, 96, 220, 240]:
                    y = 65 + (i if shift is None else shift) * 10
                    im.paste("white", (x, y, x + 5, y + 5))
        im.save(self.base / (name + ".png"))

    def check_reveal(self):
        return ui["reveal_frames"](self.case, self.spec, {"size": [320, 196]}, self.base)

    def test_glow_and_moving_sparks_before_reward(self):
        self.assertEqual(len(self.check_reveal()), 5)
        self.render("burst", 2)
        self.render("fall", 3)
        self.render("reward", 4, effects=True)
        with self.assertRaisesRegex(ValueError, "halo"):
            self.check_reveal()
        del self.spec["chest_fx"]
        self.assertEqual(len(self.check_reveal()), 5)

    def test_reject_flash_bare_halo_and_static_trail(self):
        self.render("burst", 2, flash=True)
        with self.assertRaisesRegex(ValueError, "flash"):
            self.check_reveal()
        self.render("burst", 2, effects=True, sparks=False)
        with self.assertRaisesRegex(ValueError, "isolated"):
            self.check_reveal()
        self.render("burst", 2, effects=True, shift=3)
        with self.assertRaisesRegex(ValueError, "static"):
            self.check_reveal()

    def test_never_use_final_popup_or_reversed_stages(self):
        for value in (None, [], ["burst", "reward"], ["closed", "fall"], ["fall", "burst"], ["lift", "lift"]):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "ordered"):
                self.spec["chest_fx"] = value
                self.check_reveal()

    def test_isolated_stars_and_stationary_scale_do_not_substitute_for_glow_and_travel(self):
        closed = Image.new("L", (320, 196), 0)
        def measure(size, halo):
            phase = closed.copy()
            if halo:
                phase.paste(40, (60, 60, 260, 145))
            for x in (74, 96, 224, 246):
                phase.paste(255, (x-size, 95-size, x+size+1, 96+size))
            return ui["chest_light"](closed, phase, (110, 50, 210, 146))
        self.assertIn("halo", " ".join(ui["chest_issues"]([measure(5, False), measure(2, False)])))
        self.assertIn("static", " ".join(ui["chest_issues"]([measure(2, True), measure(3, True)])))


class ActionPartTests(unittest.TestCase):
    def setUp(self):
        # A 154px chest centered at (240, 390). The 49px caption sits 103px below
        # the center, leaving its top edge 1.5px below the hit area.
        self.spec = dict(id="daily", action_targets=["claim"],
                         action_parts={"claim": ["reward", "label"]})
        self.parts = {"reward": dict(ink=[170, 325, 310, 452], target="claim"),
                      "label": dict(ink=[201, 276, 279, 298], target="claim")}
        self.case = dict(action_visuals={"claim": [130, 262.5, 350, 467]},
                         action_hits={"claim": [163, 313, 317, 467]},
                         action_parts={"claim": self.parts})

    def issues(self):
        return " ".join(ui["action_issues"](self.case, self.spec, dict(size=[1080, 1920])))

    def test_action_parts_claim_and_reward_need_complete_coverage(self):
        # Existing plans still check the center of the composite visual.
        legacy = dict(self.case)
        del legacy["action_parts"]
        spec = dict(id="daily", action_targets=["claim"])
        self.assertEqual(list(ui["action_issues"](legacy, spec, dict(size=[1080, 1920]))), [])
        self.assertIn("claim.label: invalid hit area", self.issues())
        self.case["action_hits"]["claim"][1] = 270
        self.assertEqual(self.issues(), "")  # Decorative border remains outside.
        self.parts["reward"]["ink"][0] = 162.5
        self.assertIn("claim.reward: invalid hit area", self.issues())

    def test_action_parts_check_icon_to_multiline_caption_gap(self):
        self.case["action_hits"]["claim"][1] = 270
        self.spec["action_part_gaps"] = {"claim": [["reward", "above", "label", .05]]}
        self.assertEqual(self.issues(), "")
        self.parts["reward"]["ink"][1] = 293.5
        self.assertIn("gap -4.5", self.issues())
        self.parts["reward"]["ink"][1] = 301
        self.assertIn("gap 3", self.issues())
        self.parts["reward"]["ink"][1] = 308.225
        self.assertEqual(self.issues(), "")

    def test_action_parts_keep_visible_price_clear_of_icon_and_validate_rules(self):
        self.case["action_hits"]["claim"][1] = 270
        self.parts["reward"]["ink"] = [169, 321, 220, 355]
        self.parts["label"]["ink"] = [224, 321, 297, 355]
        self.spec["action_part_gaps"] = {"claim": [["reward", "left", "label", .05]]}
        self.assertIn("gap 4", self.issues())
        self.parts["label"]["ink"][0] = 232
        self.assertEqual(self.issues(), "")
        for bad in ({}, None, {"unknown": []}, {"claim": []}, {"claim": ["reward"]},
                    {"claim": [["reward", "wrong", "label", .05]]},
                    {"claim": [["reward", "left", "reward", .05]]},
                    {"claim": [["reward", "left", "other", .05]]},
                    {"claim": [["reward", "left", "label", True]]},
                    {"claim": [["reward", "left", "label", 0]]}):
            with self.subTest(bad=bad):
                self.spec["action_part_gaps"] = bad
                self.assertIn("action_part_gaps", self.issues())

    def test_capture_cannot_supply_or_override_action_part_gaps(self):
        self.case["action_hits"]["claim"][1] = 270
        self.case["action_part_gaps"] = {"claim": [["reward", "above", "label", .05]]}
        self.parts["reward"]["ink"][1] = 283
        self.assertIn("action_part_gaps", self.issues())
        self.spec["action_part_gaps"] = self.case["action_part_gaps"]
        self.assertIn("state plan", self.issues())
        self.assertIn("gap -15", self.issues())

    def test_action_parts_reject_copied_reward_bounds_for_claim_label(self):
        self.parts["label"]["ink"] = self.parts["reward"]["ink"].copy()
        self.assertIn("claim.label: identical ink bounds to reward", self.issues())

    def test_action_parts_separate_hit_requires_same_handler_and_clearance(self):
        label = self.parts["label"]
        label["hit"] = [190, 270, 290, 306]
        self.assertEqual(self.issues(), "")
        label["target"] = "panel"
        self.assertIn("claim.label: raycast", self.issues())
        label["target"] = "claim"
        cutout = dict(size=[1080, 1920], safeArea=[100, 0, 1080, 1920])
        label["hit"][0] = 99
        self.assertIn("claim.label: invalid hit area", " ".join(ui["action_issues"](self.case, self.spec, cutout)))
        label["hit"][0] = 190
        self.spec["action_targets"].append("play")
        self.case["action_visuals"]["play"] = [180, 160, 300, 240]
        self.case["action_hits"]["play"] = [180, 160, 300, 250]
        label["hit"][1] = 249
        self.assertIn("hit area overlaps play", self.issues())

    def test_action_parts_require_matching_plan_and_measurements(self):
        self.case["action_hits"]["claim"][1] = 270
        for value in (None, {}, [], {"claim": []}, {"claim": ["label", "label"]},
                      {"claim": [[]]}, {"claim": [" "]}, {"other": ["label"]}):
            with self.subTest(plan=value):
                self.spec["action_parts"] = value
                self.assertIn("action_parts", self.issues())
        del self.spec["action_parts"]
        self.assertIn("action_parts", self.issues())
        self.spec["action_parts"] = {"claim": ["reward", "label"]}
        for value in (None, {}, [], {"claim": None}, {"claim": {"label": self.parts["label"]}},
                      {"claim": dict(self.parts, extra={})}):
            with self.subTest(capture=value):
                self.case["action_parts"] = value
                self.assertIn("action_parts", self.issues())
        del self.case["action_parts"]
        self.assertIn("action_parts", self.issues())
        self.assertIn("action_targets", " ".join(ui["action_issues"](
            {}, {"id": "daily", "action_parts": self.spec["action_parts"]}, dict(size=[1080, 1920]))))

    def test_action_parts_reject_invalid_ink_and_raycast_data(self):
        valid = dict(self.parts["label"], hit=[190, 270, 290, 306])
        for row in (None, [], {}, dict(valid, target=None), dict(valid, ink=[]),
                    dict(valid, ink=[200, 290, 230, 290]), dict(valid, ink=[200, 290, float("nan"), 300]),
                    dict(valid, hit=None), dict(valid, hit=[False, 250, 300, 320]),
                    dict(valid, hit=[0, 250, 1100, 320]),
                    dict(valid, hit=[0, 250, 300, 320], ink=[120, 276, 279, 298])):
            with self.subTest(row=row):
                self.parts["label"] = row
                self.assertIn("claim.label", self.issues())


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.frame = self.folder / "screen A.png"
        # Synthetic geometry with an exact repeating motif for the template-match tie case.
        im = Image.new("RGB", (80, 120), "navy")
        for left in (10, 40):
            im.paste("gold", (left, 10, left + 10, 22))
        im.save(self.frame)
        self.entry = dict(state="shop", profile="phone", image=self.frame.name, revision="v2",
                          review="pass", note="Checked <price>", observed="shop", trace="tap.xml")
        self.plan = dict(revision="v2", profiles={"phone": dict(size=[80, 120], locale="en")},
                         states=[dict(id="shop", action="Top basket", destination="shop")],
                         captures=[self.entry])
        (self.folder / "tap.xml").write_text("<test/>")

    def add_pointer_capture(self):
        self.plan["states"][0].update(controls=["play"], tutorial_pointer=dict(target="play", max_angle=30))
        self.entry["bounds"] = {"play": [28, 42, 55, 61]}
        self.entry["tutorial_pointer"] = dict(tip=[41, 47], base=[41, 20], hit=[24, 40, 59, 65],
                                               handler="play")

    def test_tutorial_pointer_checks_rendered_tip_handler_and_direction(self):
        self.add_pointer_capture()
        def observed():
            return " ".join(ui["audit"](self.plan, self.folder)[0]["issues"])
        self.assertEqual(observed(), "")
        measure = self.entry["tutorial_pointer"]
        measure["tip"] = [26, 47]  # A hit alone is insufficient; the tip misses the visible button.
        self.assertIn("tip misses", observed())
        measure.update(tip=[41, 47], handler="shop")
        self.assertIn("handler", observed())
        measure.update(handler="play", base=[41, 49])  # The finger points away from the button's center.
        self.assertIn("points away", observed())

    def test_tutorial_pointer_must_disappear_and_cannot_be_added_only_to_capture(self):
        self.add_pointer_capture()
        self.plan["states"][0]["tutorial_pointer"] = False
        def observed():
            return " ".join(ui["audit"](self.plan, self.folder)[0]["issues"])
        self.assertIn("must be absent", observed())
        self.entry["tutorial_pointer"] = False
        self.assertEqual(observed(), "")
        del self.entry["tutorial_pointer"]
        self.assertIn("must be absent", observed())
        del self.plan["states"][0]["tutorial_pointer"]
        self.entry["tutorial_pointer"] = False
        self.assertIn("state plan", observed())
        del self.entry["tutorial_pointer"]
        self.assertEqual(observed(), "")

    def test_tutorial_pointer_rejects_clipped_geometry_and_invalid_plan(self):
        self.add_pointer_capture()
        self.plan["profiles"]["phone"]["safeArea"] = [26, 10, 75, 112]
        issues = ui["audit"](self.plan, self.folder)[0]["issues"]
        self.assertIn("safe area", " ".join(issues))
        self.plan["states"][0]["tutorial_pointer"]["max_angle"] = True
        with self.assertRaisesRegex(ValueError, "tutorial pointer"):
            ui["audit"](self.plan, self.folder)

    def test_partial_preview_corrections_without_copying_or_stale_fallback(self):
        import hashlib
        check = runpy.run_path(str(ROOT / "verified-preview.py"))["verify"]
        patch = self.folder / "fixes"
        patch.mkdir()
        updated = patch / self.frame.name
        updated.write_bytes(b"approved replacement")
        unchanged = self.folder / "other.png"
        unchanged.write_bytes(b"unchanged")
        index = self.folder / "delivered.json"
        index.write_text(json.dumps({f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                                     for f in (updated, unchanged)}))
        key = hashlib.sha256(index.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "stale"):
            check(index, key, self.folder, None)
        self.assertEqual(check(index, key, self.folder, None, patch),
                         [updated.resolve(), unchanged.resolve()])
        (patch / unchanged.name).write_bytes(b"wrong replacement")
        with self.assertRaisesRegex(ValueError, "stale"):
            check(index, key, self.folder, None, patch)
        self.assertEqual(check(index, key, self.folder, [updated.name], patch), [updated.resolve()])

    def test_action_overlap_even_when_groups_pass(self):
        spec = dict(id="home", controls=["side", "play"], action_targets=["draw", "play"])
        profile = dict(size=[1080, 1920])
        case = dict(bounds={"side": [785, 399, 1033, 1500], "play": [161, 204, 919, 354]})
        self.assertEqual(list(ui["review_bounds"](case, spec, profile)), [])
        def issues():
            return " ".join(ui["action_issues"](case, spec, profile))
        self.assertIn("action_visuals", issues())
        case["action_visuals"] = {"draw": [785, 316.5, 1033, 481.5], "play": [161, 204, 919, 354]}
        case["action_hits"] = dict(case["action_visuals"])
        self.assertIn("overlaps", issues())
        case["action_visuals"]["draw"] = [785, 398.5, 1033, 563.5]
        self.assertIn("action_hits", issues())
        case["action_hits"] = dict(case["action_visuals"])
        self.assertEqual(issues(), "")
        spec["action_gap_px"] = 45
        self.assertIn("clearance", issues())
        spec["action_gap_px"] = 44
        case["action_hits"]["play"] = [100, 195, 380, 404]
        case["action_hits"]["draw"] = [785, 405, 1033, 564]
        self.assertIn("center outside", issues())
        case["action_hits"]["play"] = [161, 204, 919, 404]
        self.assertIn("covered by play", issues())
        case["action_hits"]["hidden"] = [1, 1, 3, 3]
        self.assertIn("targets differ", issues())

    def test_checked_previews_reject_stale_file_and_index(self):
        import hashlib
        check = runpy.run_path(str(ROOT / "verified-preview.py"))["verify"]
        index = self.folder / "frames.json"
        index.write_text(json.dumps({self.frame.name: hashlib.sha256(self.frame.read_bytes()).hexdigest()}))
        digest = hashlib.sha256(index.read_bytes()).hexdigest()
        self.assertEqual(check(index, digest, self.folder, None), [self.frame.resolve()])
        with self.assertRaisesRegex(ValueError, "unlisted"):
            check(index, digest, self.folder, ["first.png"])
        self.frame.write_bytes(b"old")
        with self.assertRaisesRegex(ValueError, "stale"):
            check(index, digest, self.folder, [self.frame.name])
        index.write_text("{}")
        with self.assertRaisesRegex(ValueError, "index differs"):
            check(index, digest, self.folder, None)

    def test_corrupted_review_text_cannot_silently_pass(self):
        for note in ("MM-CUTOUT-1. ?????????? ???? ?????. 136 px", "Счётчик \ufffd обрезан"):
            self.entry["note"] = note
            issues = ui["audit"](self.plan, self.folder)[0]["issues"]
            self.assertIn("review note encoding", " ".join(issues))
        self.entry["note"] = "Закрытая награда «???» видна. Стоимость 50 ₽. Play?"
        self.assertEqual([], ui["audit"](self.plan, self.folder)[0]["issues"])

    def test_named_unity_trace_cannot_substitute_a_click_or_failed_capture(self):
        self.entry.update(frame=20, trace="screen A.trace.json", measurements="screen A.json")
        geometry = dict(frame=20, width=80, height=120, profile="phone", state="shop", revision="v2",
                        complete=True, active=True, condition=True, errors=[], screen="store")
        def event(n, kind, frame, detail):
            return dict(seq=n, group="menu", type=kind, frame=frame, detail=detail)
        log = dict(source="v2", geometry="screen A.json", actual="store", frame=20, events=[
            event(1, "route-begin", 1, "menu"),
            event(2, "ray", 10, "/HUD/Buy @(20.00, 50.00) top=/HUD/Buy/Icon"),
            event(3, "click", 10, "/HUD/Buy"),
            event(4, "capture", 20, "shop root=store active=True predicate=True"),
            event(5, "route-end", 21, "menu")])

        def check():
            for field, data in [("trace", log), ("measurements", geometry)]:
                (self.folder / self.entry[field]).write_text(json.dumps(data))
            return " ".join(ui["audit"](self.plan, self.folder)[0]["issues"])

        self.assertEqual("", check())
        del self.entry["frame"]
        self.assertIn("invalid Unity trace", check())
        self.entry["frame"] = 20
        for obj, key, wrong in [
                (log, "frame", 21), (log, "source", "old"), (geometry, "condition", False),
                (geometry, "screen", "home"), (geometry, "errors", ["exception"]),
                (log["events"][1], "detail", "/HUD/Buy @(20, 50) top=/HUD/BuyOther"),
                (log["events"][1], "detail", "/HUD/Buy @(800, 50) top=/HUD/Buy"),
                (log["events"][2], "detail", "/HUD/Other"), (log["events"][2], "frame", 19),
                (log["events"][3], "type", "extra"), (log["events"][0], "seq", 2),
                (log["events"][-1], "type", "route-failure"), (log, "events", [])]:
            with self.subTest(key=key, wrong=wrong):
                original = obj[key]
                obj[key] = wrong
                self.assertIn("invalid Unity trace", check())
                obj[key] = original

    def interaction_evidence(self, case):
        image = Path(case["image"])
        case.update(frame=20, session="visit-3", trace=str(image.with_suffix(".trace.json")),
                    measurements=str(image.with_suffix(".json")))
        width, height = self.plan["profiles"][case["profile"]]["size"]
        geometry = dict(actionGroup="menu", seq=8, width=width, height=height, screen="store",
                        active=True, condition=True, complete=True, errors=[],
                        **{k: case[k] for k in ("frame", "state", "profile", "revision", "session")})
        events = [
            ("route-begin", 1, "menu"), ("fixture", 2, "fresh"),
            ("ray", 3, "/Other/Buy @(5, 5) top=/Other/Buy"), ("click", 3, "/Other/Buy"),
            ("ray", 10, "/HUD/Buy @(20, 50) top=/HUD/Buy"), ("click", 10, "/HUD/Buy"),
            ("opened", 19, "store visible"),
            ("capture-begin", 20, "shop"), ("capture", 20, "shop root=store active=True predicate=True"),
            ("ray", 21, "/Board/A @(12, 16) top=/Board/A"), ("tap", 21, "1,0 -> "),
            ("cast", 22, "energy=0"), ("route-end", 23, "menu")]
        log = dict(source=case["revision"], geometry=image.with_suffix(".json").name,
                   frame=20, actual="store", session=case["session"], profile=case["profile"],
                   events=[dict(seq=i, group="menu", type=k, frame=f, detail=d)
                           for i, (k, f, d) in enumerate(events, 1)])
        return log, geometry

    def write_interaction(self, case, log, geometry):
        for field, data in [("trace", log), ("measurements", geometry)]:
            (self.folder / case[field]).write_text(json.dumps(data))

    def test_interaction_requires_the_planned_hit_and_subsequent_result(self):
        log, geometry = self.interaction_evidence(self.entry)
        spec = self.plan["states"][0]

        def issues(data, frame=geometry):
            self.write_interaction(self.entry, data, frame)
            return " ".join(ui["audit"](self.plan, self.folder)[0]["issues"])

        missing = deepcopy(log)
        del missing["events"][4:6]  # The unrelated /Other/Buy still has a valid ray and click.
        self.assertEqual(issues(missing), "")
        spec["interaction"] = dict(group="menu", phase="before", inputs=[dict(type="click", handler="/HUD/Buy")],
                                   result=dict(type="opened", detail="store visible"))
        self.assertIn("expected click /HUD/Buy", issues(missing))
        self.assertEqual(issues(log), "")
        for name, pos, changes in [
                ("wrong handler", 5, dict(handler="/Other/Buy")),
                ("wrong top", 4, dict(detail="/HUD/Buy @(20, 50) top=/Other/Buy")),
                ("different fixture", 6, dict(type="fixture", detail="same group")),
                ("other result", 6, dict(detail="locked")),
                ("no result", 6, dict(type="audio")),
                ("same named second visit", 6, dict(type="route-begin", detail="menu")),
                ("mixed profile", 4, dict(profile="tablet")),
                ("mixed session", 5, dict(session="visit-4"))]:
            with self.subTest(name=name):
                bad = deepcopy(log)
                bad["events"][pos].update(changes)
                self.assertIn("invalid Unity trace", issues(bad))
        for changes in (dict(seq=7), dict(actionGroup="other"), dict(session="visit-2")):
            self.assertIn("invalid Unity trace", issues(log, dict(geometry, **changes)))
        self.assertIn("invalid Unity trace", issues(dict(log, profile="tablet")))
        self.assertIn("invalid Unity trace", issues(dict(log, session="visit-2")))
        # A valid effect before the planned click cannot prove the later action.
        early = deepcopy(log)
        early["events"][1].update(type="opened", detail="store visible")
        early["events"][6].update(type="extra")
        self.assertIn("missing interaction result", issues(early))
        child = deepcopy(log)
        child["events"][4]["detail"] += "/Icon"
        self.assertIn("measured handler", issues(child))
        child["events"][4]["handler"] = "/HUD/Buy"
        self.assertEqual(issues(child), "")

    def test_interaction_after_marker_cells_and_fixture_boundaries(self):
        log, geometry = self.interaction_evidence(self.entry)
        step = dict(type="tap", handler={"phone": "/Board/A"}, cell=[1, 0])
        intent = dict(group="menu", phase="after", inputs=[step], result=dict(type="cast", detail="energy=0"))
        self.plan["states"][0]["interaction"] = intent

        def issues(data):
            self.write_interaction(self.entry, data, geometry)
            return " ".join(ui["audit"](self.plan, self.folder)[0]["issues"])

        self.assertEqual(issues(log), "")
        for name, pos, changes in [
                ("different cell", 10, dict(detail="2,0 -> ")),
                ("wrong cell ray", 9, dict(detail="/Board/B @(12, 16) top=/Board/B")),
                ("unmeasured tap", 9, dict(type="extra")),
                ("late tap", 10, dict(frame=22)),
                ("missing effect", 11, dict(type="extra"))]:
            with self.subTest(name=name):
                bad = deepcopy(log)
                bad["events"][pos].update(changes)
                self.assertIn("invalid Unity trace", issues(bad))
        for boundary in ("capture-begin", "fixture", "back"):
            bad = deepcopy(log)
            bad["events"].insert(9, dict(seq=10, frame=20, type=boundary, detail="other", group="menu"))
            for event in bad["events"][10:]:
                event["seq"] += 1
            with self.subTest(boundary=boundary):
                self.assertIn("invalid Unity trace", issues(bad))
        intent["phase"] = "before"
        self.assertIn("before capture", issues(log))
        intent["phase"] = "after"
        step.update(type="swipe", to=[1, 1])
        log["events"][10].update(type="swipe", detail="1,0 -> 1,1")
        self.assertEqual(issues(log), "")
        step["to"] = [2, 0]
        self.assertIn("expected swipe", issues(log))

    def test_interaction_requires_the_next_capture_in_the_same_visit(self):
        log, geometry = self.interaction_evidence(self.entry)
        del geometry["session"], log["profile"]
        log["events"][7]["utc"] = "2026-01-01T10:00:00.0123456Z"
        geometry["utc"] = "2026-01-01T10:00:00.1Z"
        log["events"][8]["utc"] = "2026-01-01T10:00:00.1000001Z"
        inputs = [dict(type="tap", handler="/Board/A", cell=[1, 0]),
                  dict(type="back", detail="return"), dict(type="click", handler="/Menu/Bag")]
        self.plan["states"][0]["interaction"] = dict(group="menu", phase="after", inputs=inputs,
                                                     result=dict(type="capture", state="bag", screen="inventory"))
        log["events"].pop()  # Extend the route before its end.
        for i, (kind, detail) in enumerate([
                ("back", "return"), ("ray", "/Menu/Bag @(50, 60) top=/Menu/Bag"), ("click", "/Menu/Bag"),
                ("capture-begin", "bag"), ("capture", "bag root=inventory active=True predicate=True"),
                ("route-end", "menu")], 13):
            log["events"].append(dict(seq=i, group="menu", frame=23, type=kind, detail=detail))

        def issues(data, frame=geometry):
            self.write_interaction(self.entry, data, frame)
            return " ".join(ui["audit"](self.plan, self.folder)[0]["issues"])

        self.assertEqual(issues(log), "")
        self.assertIn("capture time mismatch", issues(log, dict(geometry, utc="2026-01-01T10:00:00.2Z")))
        for index, kind, detail in [(11, "fixture", "reset"), (12, "fixture", "fresh"),
                                    (16, "capture", "other root=inventory active=True predicate=True")]:
            with self.subTest(index=index):
                bad = deepcopy(log)
                bad["events"][index].update(type=kind, detail=detail)
                self.assertIn("invalid Unity trace", issues(bad))
        del log["events"][9:11]  # The later navigation click still opens the expected screen.
        self.assertIn("missing planned input", issues(log))

    def test_interaction_result_must_match_the_planned_peer_and_its_geometry(self):
        source, geometry = self.interaction_evidence(self.entry)
        source["events"].pop()
        for seq, kind, frame, detail in [(13, "capture-begin", 24, "bag"),
                                         (14, "capture", 24, "bag root=inventory active=True predicate=True"),
                                         (17, "route-end", 26, "menu")]:
            source["events"].append(dict(seq=seq, group="menu", type=kind, frame=frame, detail=detail))
        interaction = dict(group="menu", phase="after", inputs=[dict(type="tap", handler="/Board/A", cell=[1, 0])],
                           result=dict(type="capture", state="bag", screen="inventory"))
        self.plan["states"][0]["interaction"] = interaction
        with self.assertRaisesRegex(ValueError, "include result capture bag"):
            ui["audit"](self.plan, self.folder, require_interactions=True)
        # Reverse plan order so checking the link cannot depend on insertion order.
        self.plan["states"].insert(0, dict(id="bag", action="Select item", destination="bag",
                                           interaction=dict(interaction, phase="before")))
        peer = dict(self.entry, state="bag", observed="bag", frame=24, image="bag.png",
                    trace="bag.trace.json", measurements="bag.json")
        with Image.open(self.frame) as image:
            image.putpixel((10, 10), (200, 0, 100))
            image.save(self.folder / peer["image"])
        self.plan["captures"].append(peer)
        peer_frame = dict(geometry, state="bag", screen="inventory", frame=24, seq=13)
        peer_log = dict(source, geometry="bag.json", actual="inventory", frame=24)

        def issues(data):
            self.write_interaction(self.entry, data, geometry)
            self.write_interaction(peer, peer_log, peer_frame)
            rows = ui["audit"](self.plan, self.folder, require_interactions=True)
            self.assertEqual(rows[0]["issues"], [])
            return " ".join(rows[1]["issues"])

        self.assertEqual(issues(source), "")
        for field in ("frame", "seq"):
            bad = deepcopy(source)
            for marker in bad["events"][12:14]:
                marker[field] += -1 if field == "frame" else 1
            with self.subTest(field=field):
                self.assertIn("differs from linked capture bag", issues(bad))
        for kind in ("case-failure", "level-failed"):
            bad = deepcopy(source)
            bad["events"][11]["type"] = kind
            self.assertIn(f"{kind} in interaction trace", issues(bad))
        peer["session"] = peer_frame["session"] = peer_log["session"] = "visit-4"
        self.assertIn("differs from linked capture bag", issues(source))
        peer["session"] = peer_frame["session"] = peer_log["session"] = "visit-3"
        # A passive destination still has to corroborate the source's outcome.
        self.plan["states"][0] = dict(id="bag", passive="Automatic summary after selection")
        self.assertEqual(issues(source), "")
        peer_frame["actionGroup"] = "other"
        peer_log["events"] = [dict(e, group="other") for e in source["events"]]
        self.assertIn("differs from linked capture bag", issues(source))

    def test_interaction_policy_requires_explicit_passive_reason_or_contract(self):
        key = self.paired_plan()
        self.assertEqual(self.editor("--plan-key", key, "--require-interactions").returncode, 2)
        home, shop = self.plan["states"]
        home.update(passive="Startup completes without user input")
        shop["interaction"] = dict(group="menu", phase="before", inputs=[dict(type="click", handler="/HUD/Buy")],
                                   result=dict(type="capture", state="shop", screen="store"))
        with self.assertRaisesRegex(ValueError, "passive state cannot"):
            ui["audit"](self.plan, self.folder, require_interactions=True)
        del home["action"], home["destination"]
        for row in self.plan["captures"]:
            if row["state"] == "shop":
                self.write_interaction(row, *self.interaction_evidence(row))
            else:
                row.pop("trace")
        self.assertNotEqual(key, ui["plan_key"](self.plan))
        result = self.editor("--plan-key", ui["plan_key"](self.plan), "--require-interactions")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for reason in ("", " ", True, None):
            home["passive"] = reason
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, "passive"):
                ui["audit"](self.plan, self.folder, require_interactions=True)

    def test_interaction_rejects_unbound_or_malformed_plan_at_freeze(self):
        self.plan["captures"] = []
        spec = self.plan["states"][0]
        valid = dict(group="menu", phase="before", inputs=[dict(type="click", handler="/HUD/Buy")],
                     result=dict(type="capture", state="shop", screen="store"))
        for invalid in [None, {}, dict(valid, phase="any"), dict(valid, inputs=[]),
                        dict(valid, inputs=[dict(type="back", detail="simulated")]),
                        dict(valid, inputs=[dict(type="click", handler={"tablet": "/HUD/Buy"})]),
                        dict(valid, inputs=[dict(type="tap", handler="/Cell", cell=[True, 1])]),
                        dict(valid, result=dict(type="click", detail="/HUD/Buy")),
                        dict(valid, result=dict(type="capture", state="other", screen="store"))]:
            with self.subTest(intent=invalid), self.assertRaises(ValueError):
                spec["interaction"] = invalid
                ui["audit"](self.plan, self.folder)

    def test_interaction_cli_checks_gameview_and_final_android_pair(self):
        original = self.paired_plan()
        shop = self.plan["states"][1]
        shop["interaction"] = dict(group="menu", phase="before", inputs=[dict(type="click", handler="/HUD/Buy")],
                                   result=dict(type="capture", state="shop", screen="store"))
        key = ui["plan_key"](self.plan)
        self.assertNotEqual(key, original)
        for case in list(self.plan["captures"]):
            device = dict(case, profile=case["profile"].replace("gameview-", "android-"), target="android",
                          image="device-" + case["image"], duplicate_reason="Same static layout")
            (self.folder / device["image"]).write_bytes((self.folder / case["image"]).read_bytes())
            self.plan["captures"].append(device)
            if case["state"] == shop["id"]:
                for row in (case, device):
                    self.write_interaction(row, *self.interaction_evidence(row))

        def run(*options):
            (self.folder / "plan.json").write_text(json.dumps(self.plan))
            return self.run_tool("ui-review.py", "plan.json", "--redesign", "--plan-key", key, *options)

        for options, receipt in [(("--gameview-only",), "GameView-Review:"), ((), "UI-Review:")]:
            result = run(*options)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn(receipt, result.stdout)
        rows = {r["target"]: r for r in self.plan["captures"] if r["state"] == "shop"}
        for target, options in [("android", ()), ("gameview", ("--gameview-only",))]:
            row = rows[target]
            log, frame = self.interaction_evidence(row)
            del log["events"][4:6]
            self.write_interaction(row, log, frame)
            result = run(*options)
            self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
            self.assertIn("expected click /HUD/Buy", result.stdout)
            self.assertNotIn("-Review:", result.stdout)
            if target == "android":
                self.assertEqual(run("--gameview-only").returncode, 0)
        rows["gameview"]["trace"] = "tap.xml"
        self.assertIn("invalid Unity trace", run("--gameview-only").stdout)
        del shop["interaction"]
        self.assertEqual(run("--gameview-only").returncode, 2)

    def test_motion_geometry_matches_render_and_png_before_edge_check(self):
        import hashlib
        case = dict(self.entry, frame=32, measurements="screen A.json")
        viewport = self.plan["profiles"]["phone"]
        data = {"frame": 32, "pngSha256": hashlib.sha256(self.frame.read_bytes()).hexdigest()}

        def check(current):
            (self.folder / case["measurements"]).write_text(json.dumps(current))
            with Image.open(self.frame) as image:
                return list(ui["edge_issues"](image.convert("RGB"), case, {"frame_sync": True}, viewport, self.folder))

        self.assertEqual(check(data), [])
        for current in ({}, dict(data, frame=31), dict(data, frame=True), dict(data, pngSha256="a"*64)):
            with self.assertRaises(ValueError):
                check(current)
        with Image.open(self.frame) as image, self.assertRaises(ValueError):
            list(ui["edge_issues"](image, self.entry, {"frame_sync": True}, viewport, self.folder))

    def test_lower_shadow_edge_uses_visible_pixels_and_excludes_occluded_content(self):
        image = Image.new("RGB", (80, 120), (80, 80, 80))
        image.paste((50, 50, 50), (8, 24, 72, 90))
        self.entry["measurements"] = "screen A.json"
        geometry = {"Board/Tile/Shadow": {"source": [0, 0, 32, 32], "ink": [8, 30, 72, 96]}}
        def check():
            (self.folder / "screen A.json").write_text(json.dumps(geometry))
            return list(ui["edge_issues"](image, self.entry, {}, self.plan["profiles"]["phone"], self.folder))
        self.assertIn("abrupt lower shadow edge", check()[0])
        geometry["Root/WindowLayer/Menu/Panel"] = {"ink": [5, 10, 75, 43]}
        self.assertEqual([], check())
        geometry["Root/WindowLayer/Menu/Panel"]["ink"] = [5, 52, 75, 106]
        self.assertTrue(check())
        for i in range(6):
            image.paste((50+i*5,)*3, (8, 84+i, 72, 85+i))
        self.assertEqual([], check())

    def test_shadow_inspection_uses_foreground_alpha_and_keeps_adjacent_edge(self):
        image = Image.new("RGB", (80, 120), (80, 80, 80))
        image.paste((50, 50, 50), (8, 24, 72, 90))
        atlas = Image.new("RGBA", (80, 24), (0, 0, 0, 0))
        self.entry["measurements"] = "screen A.json"
        foreground = dict(source=[0, 0, 80, 24], ink=[0, 18, 80, 42],
                          drawOrder=2, texture="atlas", opaqueSprite=True)
        geometry = {"Board/Tile/Shadow": dict(source=[0, 0, 32, 32], ink=[8, 30, 72, 96], drawOrder=1),
                    "Foreground": foreground, "shadowLayers": {"atlas": "alpha.png"}}

        def check():
            atlas.save(self.folder / "alpha.png")
            (self.folder / "screen A.json").write_text(json.dumps(geometry))
            return list(ui["edge_issues"](image, self.entry, {}, self.plan["profiles"]["phone"], self.folder))

        self.assertIn("abrupt lower shadow edge", check()[0])
        atlas.paste((255, 255, 255, 255), (0, 0, 80, 24))
        self.assertEqual([], check())
        foreground["drawOrder"] = 0
        self.assertIn("abrupt lower shadow edge", check()[0])
        foreground["drawOrder"] = 2
        foreground["opaqueSprite"] = False
        self.assertIn("abrupt lower shadow edge", check()[0])
        foreground["opaqueSprite"] = True

        atlas.paste((0, 0, 0, 0), (0, 0, 80, 12))
        self.assertEqual([], check())
        atlas.paste((0, 0, 0, 0), (46, 0, 80, 24))
        self.assertIn("abrupt lower shadow edge", check()[0])

    def test_detects_matte_only_at_the_measured_inset_with_rendered_art(self):
        image = Image.new("RGB", (80, 120), "navy")
        image.paste("red", (0, 12, 80, 93))
        profile = dict(size=[80, 120], safeArea=[0, 0, 80, 108])
        def check():
            return list(ui["edge_issues"](image, self.entry, {"art": {}}, profile, self.folder))
        self.assertEqual([], check())
        self.entry["rendered"] = {"background": [80, 108]}
        self.assertIn("flat top strip", check()[0])
        profile["safeArea"] = [0, 0, 80, 120]
        self.assertEqual([], check())
        profile["safeArea"] = [0, 0, 80, 108]
        image.paste("red", (0, 0, 80, 12))
        self.assertEqual([], check())

    def test_check_transient_ink_against_background_controls_and_board(self):
        key = ui["plan_key"](self.plan)
        self.plan["states"][0]["overlay_guards"] = {
            "TOAST-3": {"overlays": ["*/Toast"], "protect": ["*/Hint/Text", "*/Shuffle/Badge"]},
            "FX-5": {"overlays": ["*/Fx_Float*"], "protect": ["*/Tile_*/Face"]}}
        self.assertNotEqual(key, ui["plan_key"](self.plan))
        self.entry["measurements"] = "screen A.json"
        path = self.folder / "screen A.json"
        data = {"size": [80, 120], "Root/Toast": {"ink":[5, 2, 70, 18]},
                "Bar/Hint/Text":{"ink":[10, 4, 25, 16]}, "Bar/Shuffle/Badge":{"ink":[54, 2, 65, 16]},
                "FX/Fx_Float_1":{"ink":[5, 71, 28, 80]}, "FX/Fx_Float_2":{"ink":[5, 82, 28, 92]},
                "Board/Tile_1/Face":{"ink":[6, 90, 32, 110]}}
        def check():
            path.write_text(json.dumps(data))
            return ui["audit"](self.plan, self.folder)[0]["issues"]
        self.assertIn("TOAST-3", " ".join(check()))
        self.assertIn("FX/Fx_Float_2", " ".join(check()))
        data["Root/Toast"]["ink"] = [5, 16, 70, 32]
        data["FX/Fx_Float_2"]["ink"] = [5, 82, 28, 90]
        self.assertEqual([], check())
        data["revision"] = "older"
        self.assertTrue(check())
        del data["revision"]
        del data["Bar/Shuffle/Badge"]
        self.assertTrue(check())
        self.entry["measurements"] = "wrong.json"
        self.assertTrue(check())

    def test_sweep_finds_recurring_ink_on_other_screens_without_weakening_required_states(self):
        guards = {"shop": {"NOTICE": {"overlays": ["*/Toast"], "protect": ["*/Buy", "*/Count"]}}}
        self.plan["states"].append(dict(id="tutorial"))
        self.entry["measurements"] = "screen A.json"
        second = dict(self.entry, state="tutorial", image="second.png", measurements="second.json")
        self.plan["captures"].append(second)
        frame = Image.new("RGB", (80, 120), "green")
        frame.putpixel((12, 12), (255, 255, 255))
        frame.save(self.folder / second["image"])
        region = {"ink": [1, 1, 10, 10]}
        base = {"size": [80, 120], "Root/Toast": region, "Button/Buy": {"ink": [12, 12, 20, 20]}}
        another = dict(base, **{"Button/Buy": region})
        key = ui["plan_key"](self.plan)

        def audit():
            for case, data in zip(self.plan["captures"], (base, another)):
                (self.folder / case["measurements"]).write_text(json.dumps(data))
            rows = ui["audit"](self.plan, self.folder, overlay_guards=guards, sweep_overlays=True)
            return [" ".join(row["issues"]) for row in rows]

        first, later = audit()
        self.assertIn("missing visible region: */Count", first)
        self.assertIn("NOTICE: Root/Toast overlaps Button/Buy", later)
        base["Button/Count"] = {"ink": [10, 10, 12, 12]}
        del another["Root/Toast"]
        self.assertEqual(["", ""], audit())
        another["Root/Toast"] = {"ink": [7, 7, 4, 4]}
        self.assertIn("invalid visible bounds", audit()[1])
        del second["measurements"]
        rows = ui["audit"](self.plan, self.folder, overlay_guards=guards, sweep_overlays=True)
        self.assertIn("missing measurements", " ".join(rows[1]["issues"]))
        self.assertEqual(key, ui["plan_key"](self.plan))

    def test_supplemental_overlay_check_keeps_frozen_plan_and_cannot_mask_existing_rule(self):
        key = ui["plan_key"](self.plan)
        self.entry["measurements"] = "screen A.json"
        path = self.folder / "screen A.json"
        path.write_text('{"size":[80,120],"t":{"ink":[2,2,12,8]},"p":{"ink":[4,4,16,14]}}')
        rule = {"sample":{"overlays":["t"],"protect":["p"]}}
        def run(guards):
            (self.folder/"guards.json").write_text(json.dumps(guards))
            (self.folder/"plan.json").write_text(json.dumps(self.plan))
            return self.run_tool("ui-review.py","plan.json","--plan-key",key,"--overlay-guards","guards.json")
        result = run({"shop":rule})
        self.assertEqual(result.returncode, 1)
        self.assertIn("8.00 x 4.00", result.stdout)
        self.assertEqual(run({"typo":rule}).returncode, 2)
        self.assertEqual(run({}).returncode, 2)
        self.assertEqual(run({"shop":{}}).returncode, 2)
        self.plan["states"][0]["overlay_guards"] = rule
        key = ui["plan_key"](self.plan)
        self.assertEqual(run({"shop":rule}).returncode, 2)

    def test_motion_checks_the_middle_even_when_endpoints_are_clear(self):
        spec = self.plan["states"][0]
        before = ui["plan_key"](self.plan)
        spec["motion_guards"] = {"reward": ["score"]}
        self.assertNotEqual(before, ui["plan_key"](self.plan))
        self.assertTrue(list(ui["motion_issues"](self.entry, spec)))
        # Last digit of 11600 covered by a moving Shuffle icon in a live 1080 x 1920 capture.
        score = [237, 914.2, 839, 1036.2]
        frames = [dict(frame=i, ink=ink, protected={"score":score}) for i, ink in enumerate([
            [700, 1100, 835, 1235], [751.3, 879.7, 886.3, 1014.7], [853, 55, 983, 185]
        ], 64)]
        trace = dict(revision="v2", first=64, last=66, frames=frames)
        self.entry["motion_traces"] = {"reward":trace}
        def errors():
            return list(ui["motion_issues"](self.entry, spec))
        self.assertIn("overlaps score at frame 65 (87.70 x 100.50 px)", errors()[0])
        frames[1]["ink"] = [840, 880, 975, 1015]
        self.assertEqual(errors(), [])
        frames[1]["frame"] = 64
        self.assertTrue(errors())
        frames[1]["frame"] = 65
        trace["revision"] = "old"
        self.assertTrue(errors())
        trace["revision"] = "v2"
        frames[1]["protected"].clear()
        self.assertTrue(errors())
        del frames[1]
        self.assertTrue(errors())

    def test_reward_requires_distinct_opening_frames_before_result(self):
        spec = self.plan["states"][0]
        before = ui["plan_key"](self.plan)
        spec["reveal_steps"] = ["closed", "opening", "open", "reward"]
        self.assertNotEqual(before, ui["plan_key"](self.plan))
        def issues():
            return ui["audit"](self.plan, self.folder)[0]["issues"]
        self.assertTrue(issues())
        frames = []
        for i, stage in enumerate(spec["reveal_steps"]):
            filename = stage + ".png"
            with Image.open(self.frame) as im:
                im.paste(["red", "cyan", "green", "gold"][i], (10, 10, 20, 22))
                im.save(self.folder / filename)
            frames.append(dict(stage=stage, frame=100+i, image=filename, result_visible=i==3))
        self.entry["image"] = frames[-1]["image"]
        reveal = dict(revision="v2", subject=[10, 98, 20, 110], frames=frames)
        self.entry["reveal"] = reveal
        self.assertEqual(issues(), [])
        self.verify(0, "1/1 complete")
        self.assertIn("opening.png", (self.folder / "plan.html").read_text("utf-8"))
        for obj, key, wrong in [(reveal, "revision", "old"), (reveal, "subject", [0, 0, 100, 100]),
                               (frames[1], "frame", 100), (frames[1], "stage", "open"),
                               (frames[1], "result_visible", True), (frames[3], "result_visible", False),
                               (frames[3], "image", self.frame.name), (frames[2], "image", "absent.png")]:
            with self.subTest(key=key):
                saved = obj[key]
                obj[key] = wrong
                self.assertTrue(issues())
                obj[key] = saved
        with Image.open(self.folder / "open.png") as im:
            im.save(self.folder / "copy.png")
        self.entry["image"] = frames[-1]["image"] = "copy.png"
        self.assertIn("repeated", " ".join(issues()))
        self.entry["image"] = frames[-1]["image"] = "reward.png"
        # A sparkling background over a still-closed chest is not an opening.
        with Image.open(self.folder / "closed.png") as im:
            im.paste("lime", (40, 10, 50, 22))
            im.save(self.folder / "opening.png")
        self.assertIn("unchanged", " ".join(issues()))
        frames.pop(1)
        self.assertTrue(issues())

    def test_supplemental_motion_cannot_lose_parallel_effects(self):
        self.plan["states"][0]["motion_guards"] = {"hint": ["score"], "shuffle": ["score"]}
        self.verify(1, "hint: missing or stale motion trace")
        self.verify(1, "shuffle: missing or stale motion trace")
        raw = json.dumps(self.plan).replace('"shuffle":', '"hint":')
        (self.folder / "plan.json").write_text(raw)
        result = self.run_tool("ui-review.py", "plan.json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate JSON key: hint", result.stderr)

    def test_invalid_reveal_still_protects_raw_evidence(self):
        self.plan["states"][0]["reveal_steps"] = ["start", "middle", "end", "result"]
        self.entry["reveal"] = {"frames": [{"image": "raw.html"}]}
        path = self.folder / "raw.html"
        path.write_text("original")
        (self.folder / "plan.json").write_text(json.dumps(self.plan))
        result = self.run_tool("ui-review.py", "plan.json", "--out", path.name)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(path.read_text(), "original")

    def test_scrolling_must_expose_each_page_within_the_viewport(self):
        spec = self.plan["states"][0]
        before = ui["plan_key"](self.plan)
        spec["scroll_pages"] = ["log-0", "log-1", "config-0"]
        self.assertNotEqual(before, ui["plan_key"](self.plan))
        def issues():
            return ui["audit"](self.plan, self.folder)[0]["issues"]
        self.assertTrue(issues())
        bottom = dict(frame=6, viewport=[0, 10, 78, 118], pages={"config-0": [8, 24, 72, 52]})
        trace = dict(revision="v2", frames=[dict(bottom, frame=i) for i in range(72)])
        self.entry["scroll_trace"] = trace
        self.assertIn("1/3", " ".join(issues()))
        # On reopen the scroll position can be at the bottom. Going up is valid.
        top = dict(frame=72, viewport=bottom["viewport"],
                   pages={"log-0": [8, 72, 72, 110], "log-1": [8, 24, 72, 66]})
        trace["frames"].append(top)
        self.assertEqual(issues(), [])
        for obj, key, wrong in [(trace, "revision", "old"), (top, "frame", 71),
                               (top, "viewport", [0, 0, 81, 110]),
                               (top["pages"], "log-0", [8, 72, 72, 119]),
                               (top["pages"], "log-0", [8, 50, 72, 110])]:
            with self.subTest(key=key):
                saved = obj[key]
                obj[key] = wrong
                self.assertTrue(issues())
                obj[key] = saved

    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, "-X", "utf8", str(ROOT / name), *args], cwd=self.folder,
                              capture_output=True, text=True, encoding="utf-8", timeout=45)

    def verify(self, code, message):
        (self.folder / "plan.json").write_text(json.dumps(self.plan))
        result = self.run_tool("ui-review.py", "plan.json")
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertIn(message, result.stderr + result.stdout)

    def test_complete_review(self):
        self.verify(0, "1/1 complete")
        html = (self.folder / "plan.html").read_text(encoding="utf-8")
        self.assertIn("screen%20A.png", html)
        self.assertIn("&lt;price&gt;", html)

    def test_redesign_rejects_stretched_art_missing_checks_and_reduced_scope(self):
        def review(*args):
            (self.folder / "plan.json").write_text(json.dumps(self.plan))
            return self.run_tool("ui-review.py", "plan.json", "--redesign", *args)

        self.plan["states"][0]["art"] = {"lantern": [1080, 1920]}
        self.plan["states"][0]["controls"] = ["counter", "toast"]
        self.plan["profiles"]["phone"]["safeArea"] = [0, 5, 80, 120]
        self.entry["bounds"] = {"counter": [5, 10, 40, 20], "toast": [0, 2, 60, 16]}
        self.entry.update(locale="en", rendered={"lantern": [1200, 1600]},
                          checks={k: "pass" for k in ("alignment", "text", "safe_area", "overlays", "style")})
        broken = review()
        self.assertEqual(broken.returncode, 1)
        self.assertIn("non-uniform", broken.stdout)
        self.assertIn("toast overlaps counter", broken.stdout)
        self.assertIn("outside safe area", broken.stdout)
        self.entry["bounds"]["toast"] = [0, 20, 60, 32]
        self.assertNotIn("UI-Review:", broken.stdout)
        self.entry["rendered"]["lantern"] = [1200, 2133]
        clean = review()
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertIn("UI-Review: rev=v2", clean.stdout)
        key = clean.stdout.split("ui=")[1].split(":")[0]
        self.entry["checks"]["overlays"] = "fail"
        self.entry["locale"] = "fr"
        del self.entry["checks"]["text"]
        failing = review("--plan-key", key)
        self.assertEqual(failing.returncode, 1)
        for part in ("overlays", "text", "locale"):
            self.assertIn(part, failing.stdout)
        self.plan["states"][0]["art"] = {}
        self.assertEqual(review("--plan-key", key).returncode, 2)

    def test_tablet_contain_requires_a_proportional_full_bleed_layer(self):
        spec = {"art": {"background": [1080, 2400]}}
        profile = {"size": [1200, 1600]}
        frame = {"rendered":{"background":[720, 1600]}, "background_bounds":[240, 0, 960, 1600]}
        def issues():
            return list(check(frame, spec, profile))
        check = ui["backdrop_issues"]
        self.assertIn("uncovered", issues()[0])
        frame["underlay"] = {"source":[1086,1448], "bounds":[0,0,1200,1600]}
        self.assertEqual(issues(), [])
        frame["underlay"]["bounds"] = [5,0,1205,1600]
        self.assertIn("uncovered", issues()[0])
        frame["underlay"]["bounds"] = [0,0,1670,1600]
        self.assertIn("non-uniform", issues()[0])
        frame["background_bounds"] = [0,0,1200,1600]
        self.assertIn("disagree", issues()[0])
        frame["background_bounds"] = [0,-533,1200,2134]
        frame["rendered"]["background"] = [1200,2667]
        del frame["underlay"]
        self.assertEqual(issues(), [])
        del frame["background_bounds"]
        self.assertIn("missing", issues()[0])

    def paired_plan(self):
        rev = "1a" * 20
        self.plan = dict(revision=rev, profiles={}, states=[], captures=[])
        for state in ("home", "shop"):
            self.plan["states"].append(dict(id=state, controls=["plus"], art={},
                                            action="open", destination=state))
            for i in range(4):
                for target in ("gameview", "android"):
                    self.plan["profiles"][f"{target}-{i}"] = dict(size=[80, 120+i], locale="en")
                image = f"{state}-{i}.png"
                frame = Image.new("RGB", (80, 120+i))
                frame.putpixel((i, len(self.plan["states"])), (255, 255, 255))
                frame.save(self.folder / image)
                self.plan["captures"].append(dict(
                    self.entry, state=state, observed=state, image=image, revision=rev,
                    profile=f"gameview-{i}", target="gameview", locale="en",
                    bounds={"plus": [5, 5, 35, 35]},
                    badges={"plus": dict(plate=[7, 7, 33, 33], ink=[10, 10, 30, 30], value="+")},
                    checks=dict.fromkeys(ui["DESIGN_CHECKS"], "pass")))
        return ui["plan_key"](self.plan)

    def editor(self, *args):
        (self.folder / "plan.json").write_text(json.dumps(self.plan))
        return self.run_tool("ui-review.py", "plan.json", "--redesign", "--gameview-only", *args)

    def test_atlas_delivery_checks_actual_manifest_before_emitting_receipt(self):
        key = self.paired_plan()
        path = self.folder / "gameview-review.json"
        def check():
            return self.run_tool("ui-review.py", path.name, "--redesign", "--gameview-only",
                                 "--plan-key", key, "--atlas-ready", "--atlas-occupied", "46",
                                 "--atlas-pending", "2")
        original = json.dumps(self.plan).encode()
        # The server measures the uploaded bytes, including whitespace.
        path.write_bytes(original.ljust(4 * 1024 * 1024, b" "))
        self.assertEqual(check().returncode, 0)
        path.write_bytes(path.read_bytes() + b" ")
        result = check()
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("GameView-Review:", result.stdout)
        self.assertIn("4194305", result.stderr)
        path.write_bytes(original)
        self.assertIn("GameView-Review:", check().stdout)
        self.assertNotEqual(self.editor("--plan-key", key, "--atlas-ready").returncode, 0)

    def test_atlas_blocked_handoff_still_audits_every_view(self):
        identity = self.paired_plan()
        path = self.folder / "gameview-review.json"
        path.write_text(json.dumps(self.plan))
        def check(*counts):
            return self.run_tool("ui-review.py", path.name, "--redesign", "--gameview-only", "--compact",
                                 "--plan-key", identity, "--atlas-ready", *counts)
        missing = check()
        self.assertEqual(missing.returncode, 2)
        self.assertNotIn("GameView-Review:", missing.stdout)
        self.assertIn("--atlas-occupied", missing.stderr)
        self.plan["captures"][-1]["review"] = "fail"
        path.write_text(json.dumps(self.plan))
        blocked = check("--atlas-limit", "50", "--atlas-occupied", "50", "--atlas-pending", "0")
        self.assertEqual(blocked.returncode, 2)
        self.assertNotIn("GameView-Review:", blocked.stdout)
        self.assertIn("0 attachment slots", blocked.stderr)
        self.assertIn("7/8 complete", blocked.stdout)
        report = path.with_suffix(".gameview.html").read_text(encoding="utf-8")
        self.assertIn("LogicAtlas handoff blocked", report)
        self.assertEqual(report.count("<article "), 8)
        self.assertIn("visual review failed or pending", report)
        self.plan["captures"][-1]["review"] = "pass"
        path.write_text(json.dumps(self.plan))
        ready = check("--atlas-limit", "50", "--atlas-occupied", "48", "--atlas-pending", "0")
        self.assertEqual(ready.returncode, 0)
        self.assertIn("GameView-Review:", ready.stdout)
        self.assertNotIn("handoff blocked", path.with_suffix(".gameview.html").read_text(encoding="utf-8"))

    def test_overflow_from_live_card_keeps_report_without_delivery_receipt(self):
        identity = self.paired_plan()
        path = self.folder / "gameview-review.json"
        path.write_text(json.dumps(self.plan))
        card = self.folder / "card.json"
        snapshot = dict(id="one", rev="board", ok=True, attachment_count=101, attachment_limit=100,
                        attachment_remaining=0, next_offset=1, attachments=[{"index": 0}])
        card.write_text(json.dumps(snapshot))

        def check(*args):
            return self.run_tool("ui-review.py", path.name, "--redesign", "--gameview-only", "--plan-key",
                                 identity, "--atlas-ready", "--atlas-pending", "4", *args)

        args = ["--atlas-card", card.name, "--atlas-task-id", "one"]
        for extra in (args, ["--atlas-occupied", "101"]):
            result = check(*extra)
            self.assertEqual(result.returncode, 2)
            self.assertIn("Short by 7", result.stderr)
            self.assertNotIn("GameView-Review:", result.stdout)
            report = path.with_suffix(".gameview.html").read_text(encoding="utf-8")
            self.assertIn("101/100", report)
            self.assertEqual(report.count("<article "), 8)
        for extra in (args[:-1] + ["other"], args + ["--atlas-limit", "100"], args + ["--atlas-occupied", "0"]):
            self.assertEqual(check(*extra).returncode, 2)
        card.write_text(json.dumps(dict(snapshot, attachment_count=94, attachment_remaining=6)))
        for bad in (dict(attachments=[{"index": 100}]), dict(next_offset=100)):
            card.write_text(json.dumps(dict(snapshot, attachment_count=94, attachment_remaining=6, **bad)))
            self.assertEqual(check(*args).returncode, 2)
        card.write_text(json.dumps(dict(snapshot, attachment_count=94, attachment_remaining=6)))
        ready = check(*args)
        self.assertEqual(ready.returncode, 0, ready.stderr)
        self.assertIn("GameView-Review:", ready.stdout)

    def test_atlas_room_for_reviewer_after_developer_uploads(self):
        identity = self.paired_plan()
        path = self.folder / "gameview-review.json"
        path.write_text(json.dumps(self.plan))
        def check(used, pending, *extra):
            return self.run_tool("ui-review.py", path.name, "--redesign", "--gameview-only",
                                 "--plan-key", identity, "--atlas-ready", "--atlas-occupied", str(used),
                                 "--atlas-pending", str(pending), *extra)
        for used, pending in [(98, 0), (97, 1), (96, 2), (50, 0), (46, 2), (48, 0), (43, 3)]:
            self.assertEqual(check(used, pending).returncode, 0)
        self.assertEqual(check(96, 2, "--atlas-limit", "100").returncode, 0)
        self.assertEqual(check(48, 0, "--atlas-limit", "50").returncode, 0)
        self.assertEqual(check(99, 0, "--atlas-limit", "101").returncode, 0)
        self.assertEqual(check(196, 2, "--atlas-limit", "200").returncode, 0)
        self.assertEqual(check(998, 0, "--atlas-limit", "1000").returncode, 0)
        for limit, used in [(50, 49), (50, 51), (100, 99), (0, 0), (-1, 0), (1001, 99)]:
            result = check(used, 0, "--atlas-limit", str(limit))
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("GameView-Review:", result.stdout)
        for used, pending in [(99, 0), (97, 2), (98, 1), (-1, 2), (43, -1), (101, 0)]:
            result = check(used, pending)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("GameView-Review:", result.stdout)
            self.assertIn("attachment", result.stderr)

    def test_gameview_scans_for_shared_overlays_without_adding_states(self):
        key = self.paired_plan()
        guard = {"home": {"COINS": {"overlays": ["Notice"], "protect": ["Wallet"]}}}
        (self.folder / "guards.json").write_text(json.dumps(guard))
        for case in self.plan["captures"]:
            case["measurements"] = Path(case["image"]).with_suffix(".json").name
            blocked = case["state"] == "shop" and case["profile"] == "gameview-2"
            data = dict(size=self.plan["profiles"][case["profile"]]["size"],
                        Wallet=dict(ink=[10, 10, 18, 30]))
            if case["state"] == "home" or blocked:
                data["Notice"] = dict(ink=[5, 28 if blocked else 30, 20, 45])
            (self.folder / case["measurements"]).write_text(json.dumps(data))
        result = self.editor("--plan-key", key, "--overlay-guards", "guards.json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("COINS", result.stdout)
        self.assertIn("shop", result.stdout)
        self.assertNotIn("GameView-Review:", result.stdout)

    def test_viewport_preflight_first_frame_is_not_a_qa_verdict(self):
        key = self.paired_plan()
        self.plan["captures"] = []
        (self.folder / "plan.json").write_text(json.dumps(self.plan))
        case = dict(state="home", revision=self.plan["revision"], profile="gameview-0",
                    size=[80, 120], safeArea=[0, 0, 80, 120], safe=[0, 0, 80, 120])
        def probe(obj, *extra):
            (self.folder / "home-0.json").write_text(json.dumps(obj))
            result = self.run_tool("viewport-preflight.py", "plan.json", "home-0.png",
                                   "--profile", "gameview-0", "--state", "home",
                                   "--revision", self.plan["revision"], "--plan-key", key, *extra)
            self.assertNotIn("GameView-Review:", result.stdout)
            self.assertFalse((self.folder / "plan.gameview.html").exists())
            return result
        self.assertEqual(probe(case).returncode, 0)
        self.assertIn("cannot demonstrate", probe(case, "--cutout").stderr)
        inset = dict(case, safeArea=[0, 0, 80, 110], safe=[0, 0, 80, 110.001])
        self.assertEqual(probe(inset, "--cutout").returncode, 0)
        for override, reason in [
                ({"safeArea": [0, 102, 1170, 2391]}, "outside the captured viewport"),
                ({"safe": [0, 0, 80, 117]}, "safe root differs"),
                ({"safe": None}, "safe root differs"),
                ({"profile": "gameview-1"}, "profile mismatch"),
                ({"revision": "stale"}, "revision mismatch"),
                ({"state": "shop"}, "state mismatch")]:
            result = probe(dict(case, **override))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stderr)
        (self.folder / "home-0.png").unlink()
        stale = dict(case, safeArea=[0, 102, 1170, 2391])
        self.assertIn("outside the captured viewport", probe(stale).stderr)
        self.assertNotEqual(probe(case).returncode, 0)
        self.plan["states"].clear()
        (self.folder / "plan.json").write_text(json.dumps(self.plan))
        self.assertIn("empty or changed plan", probe(case).stderr)

    def test_measured_cutout_survives_frozen_scope_and_rejects_simulator_fallback(self):
        key = self.paired_plan()
        args = ["--plan-key", key, "--cutout-profile", "gameview-0"]
        self.assertEqual(self.editor(*args[:-1], "android-0").returncode, 2)
        self.assertIn("missing measurements", self.editor(*args).stdout)
        for case in self.plan["captures"]:
            if case["profile"] != "gameview-0":
                continue
            case["measurements"] = Path(case["image"]).with_suffix(".json").name
            path = self.folder / case["measurements"]
            record = dict(state=case["state"], profile=case["profile"], revision=case["revision"],
                          width=80, height=120, reportedSafeArea=[0, 3, 80, 110], safe=[0, 3.01, 80, 110])
            path.write_text(json.dumps(record))
        self.assertEqual(self.editor(*args).returncode, 0)
        for changes, text in [
                ({"reportedSafeArea": [0, 102, 1170, 2391]}, "outside the captured viewport"),
                ({"reportedSafeArea": [0, 0, 80, 120]}, "cannot demonstrate"),
                ({"safe": [0, 0, 80, 120]}, "safe root differs"),
                ({"state": "home"}, "state mismatch"),
                ({"profile": "gameview-1"}, "profile mismatch"),
                ({"revision": "old"}, "revision mismatch"),
                ({"safe": [0, 12, 80, 110], "reportedSafeArea": [0, 12, 80, 110]}, "outside safe area")]:
            with self.subTest(changes=changes):
                path.write_text(json.dumps(dict(record, **changes)))
                result = self.editor(*args)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(text, result.stdout)
                self.assertNotIn("GameView-Review:", result.stdout)

    def test_extra_simulator_cannot_replace_or_reduce_the_frozen_review(self):
        key = self.paired_plan()
        profile = "gameview-cutout"
        extra = dict(self.plan, profiles={profile: dict(size=[80, 130], locale="en")}, captures=[])
        for case in self.plan["captures"]:
            if case["profile"] != "gameview-0":
                continue
            image = case["state"] + "-cutout.png"
            frame = Image.new("RGB", (80, 130))
            frame.putpixel((len(extra["captures"]), 3), (255, 255, 255))
            frame.save(self.folder / image)
            name = Path(image).with_suffix(".json").name
            extra["captures"].append(dict(case, profile=profile, measurements=name, image=image))
            (self.folder / name).write_text(json.dumps(dict(profile=profile, state=case["state"],
                revision=self.plan["revision"], size=[80, 130], safeArea=[0, 3, 80, 110], safe=[0, 3, 80, 110])))
        def run():
            (self.folder / "extra.json").write_text(json.dumps(extra))
            return self.editor("--plan-key", key, "--cutout-review", "extra.json", "--cutout-key", ui["plan_key"](extra))
        result = run()
        self.assertIn("Additional cutout coverage: 2/2", result.stdout, result.stderr)
        self.assertIn(f"ui={key}:16 passed=8", result.stdout)
        extra["profiles"][profile]["size"] = [80, 120]
        self.assertIn("existing viewport", run().stderr)
        extra["profiles"][profile]["size"] = [80, 130]
        extra["captures"].pop()
        self.assertNotIn("GameView-Review:", run().stdout)
        extra["states"] = extra["states"][:1]
        self.assertEqual(run().returncode, 2)
        extra["states"] = self.plan["states"]
        extra["revision"] = "de" * 20
        self.assertEqual(run().returncode, 2)
        extra["revision"] = self.plan["revision"]
        extra["profiles"] = {"gameview-0": dict(size=[80, 120], locale="en")}
        self.assertEqual(run().returncode, 2)

    def test_extra_cutout_keeps_primary_counter_pixel_contract(self):
        rule = dict(order=["ticket"], insets=[.05, .1], gap=.15, icon_value_gap_px={"80x120": [10, 12]})
        state = dict(id="shop", controls=["tickets"], art={}, counter_groups={"tickets": rule})
        revision = "a" * 40
        primary = dict(revision=revision, states=[state], profiles={"gameview-0": dict(size=[80, 120], locale="en")})
        profile = "gameview-cutout"
        frame = Image.new("RGB", (80, 130), "navy")
        frame.paste("gold", (10, 10, 18, 19))
        frame.save(self.folder / "counter.png")
        (self.folder / "counter.json").write_text(json.dumps(dict(
            revision=revision, state="shop", profile=profile, size=[80, 130],
            safeArea=[0, 3, 80, 110], safe=[0, 3, 80, 110])))
        case = dict(self.entry, profile=profile, locale="en", revision=revision, image="counter.png", target="gameview",
                    checks=dict.fromkeys(ui["DESIGN_CHECKS"], "pass"), measurements="counter.json",
                    bounds={"tickets": [5, 10, 75, 60]}, counter_groups={"tickets": dict(
                        inner=[7, 12, 73, 58], items={"ticket": dict(
                            value="1000", icon_ink=[21, 27, 33, 43], ink=[42, 28, 59, 42])})})
        extra = dict(primary, profiles={profile: dict(size=[80, 130], locale="en")}, captures=[case])
        path = self.folder / "cutout.json"
        path.write_text(json.dumps(extra))
        rows = ui["audit_cutout"](primary, path, ui["plan_key"](extra))
        self.assertEqual(rows[0]["issues"], [])
        changed = deepcopy(extra)
        del changed["states"][0]["counter_groups"]["tickets"]["icon_value_gap_px"]
        path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, "states differ"):
            ui["audit_cutout"](primary, path, ui["plan_key"](changed))

    def test_compact_preserves_all_failures_and_gate(self):
        key = self.paired_plan()
        for case in self.plan["captures"]:
            case["checks"]["text"] = "fail"
        full = self.editor("--plan-key", key)
        report = (self.folder / "plan.gameview.html").read_bytes()
        compact = self.editor("--plan-key", key, "--compact")
        self.assertEqual(full.returncode, 1)
        self.assertEqual(compact.returncode, 1)
        self.assertIn("8 findings / 4 profiles", compact.stdout)
        self.assertNotIn("GameView-Review:", compact.stdout)
        self.assertLess(len(compact.stdout), len(full.stdout))
        self.assertEqual(report, (self.folder / "plan.gameview.html").read_bytes())

    def test_gameview_is_only_a_prebuild_pass_on_the_full_key(self):
        identity = self.paired_plan()
        result = self.editor("--plan-key", identity)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1],
                         f"GameView-Review: rev={'1a'*20} ui={identity}:16 passed=8 failed=0 skipped=0")
        self.assertNotIn("UI-Review:", result.stdout)
        self.assertIn("Android pending", (self.folder / "plan.gameview.html").read_text(encoding="utf-8"))
        full = self.run_tool("ui-review.py", "plan.json", "--redesign", "--plan-key", identity)
        self.assertEqual(full.returncode, 1)
        self.assertIn("8/16 complete", full.stdout)
        self.assertNotIn("UI-Review:", full.stdout)
        self.assertEqual(self.run_tool("ui-review.py", "plan.json", "--gameview-only").returncode, 2)
        self.plan["states"].pop()
        self.plan["captures"] = self.plan["captures"][:4]
        self.assertEqual(self.editor("--plan-key", identity).returncode, 2)

    def test_gameview_rejects_missing_or_mismatched_profiles_and_short_revision(self):
        for mutate in (
                lambda p: p.update(revision="v2"),
                lambda p: p["profiles"].pop("gameview-0"),
                lambda p: p["profiles"].pop("android-0"),
                lambda p: p["profiles"]["android-1"].update(locale="fr"),
                lambda p: p["profiles"]["android-1"].update(size=[80, 122]),
                lambda p: p["states"][1].update(profiles=["gameview-1", "android-1"]),
                lambda p: p["profiles"].update(other=dict(size=[10, 20], locale="en")),
                lambda p: [p["profiles"].pop(t+"-3") for t in ("gameview", "android")]):
            self.paired_plan()
            mutate(self.plan)
            self.plan["captures"] = []
            result = self.editor()
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertNotIn("GameView-Review:", result.stdout)

    def test_gameview_rechecks_every_consumer_of_a_shared_button(self):
        identity = self.paired_plan()
        cases = self.plan["captures"]
        cases[4]["revision"] = "b" * 40
        cases[5]["badges"]["plus"]["ink"] = [14, 10, 30, 30]
        cases[6]["target"] = "android"
        cases.pop()
        cases[1]["checks"]["style"] = "fail"
        cases[2]["observed"] = "elsewhere"
        result = self.editor("--plan-key", identity)
        self.assertEqual(result.returncode, 1)
        for issue in ("stale", "plus off centre", "target gameview", "capture missing", "style", "unexpected"):
            self.assertIn(issue, result.stdout)
        self.assertNotIn("GameView-Review:", result.stdout)

    def test_gameview_leaves_pending_android_evidence_untouched(self):
        identity = self.paired_plan()
        self.plan["captures"].append(dict(state="home", profile="android-0", target="android",
                                          trace="device.html", review="blocked"))
        proof = self.folder / "device.html"
        proof.write_text("pending")
        self.assertEqual(self.editor("--plan-key", identity).returncode, 0)
        self.assertEqual(self.editor("--out", proof.name).returncode, 2)
        self.assertEqual(proof.read_text(), "pending")
        self.plan["captures"][-1]["profile"] = "gameview-typo"
        self.assertEqual(self.editor().returncode, 2)

    def test_battle_counter_centres_icon_and_amount_without_a_hidden_reward(self):
        profile = {"size": [1080, 1920]}
        name = "collected"
        rule = dict(order=["ticket"], insets=[.06, .10], gap=.05)
        spec = dict(id="ability", controls=[name], counter_groups={name: rule})
        # Visible extents relative to the original 1080-wide turn banner.
        part = dict(value="0", icon_ink=[851, 1273, 882, 1297], ink=[887, 1275, 904, 1294])
        group = dict(inner=[849, 1258, 1020, 1312], items={"ticket": part})
        case = dict(bounds={name: [847, 1256, 1022, 1314]}, counter_groups={name: group})

        def check():
            return list(ui["counter_group_issues"](case, spec, profile))

        failed = " ".join(check())
        self.assertIn("inner rim", failed)
        self.assertIn("-57.00 px", failed)
        part.update(icon_ink=[908, 1273, 939, 1297], ink=[944, 1275, 961, 1294])
        self.assertEqual(check(), [])
        part.update(value="1000", icon_ink=[887, 1273, 918, 1297], ink=[923, 1275, 982, 1295])
        self.assertEqual(check(), [])
        group["clip_bounds"] = [850, 1256, 1022, 1314]
        self.assertIn("clipped", str(check()))
        del group["clip_bounds"]
        part["ink"][1] -= 4
        self.assertIn("vertical centre", str(check()))
        group["items"]["chest"] = dict(value="0", icon_ink=[985, 1272, 1002, 1298], ink=[1006, 1275, 1016, 1295])
        self.assertIn("visible rewards", str(check()))

    def test_two_reward_counter_gaps_and_long_values(self):
        rule = dict(order=["tickets", "chests"], insets=[.05, .1], gap=.05)
        plan = dict(id="double", controls=["rewards"], counter_groups={"rewards": rule})
        row = dict(inner=[12, 12, 188, 68], items={
            "tickets": dict(icon_ink=[24, 26, 52, 54], value="1000", ink=[57, 30, 110, 50]),
            "chests": dict(icon_ink=[120, 26, 148, 54], value="12", ink=[153, 30, 176, 50])})
        case = dict(bounds={"rewards": [10, 10, 190, 70]}, counter_groups={"rewards": row})

        def check():
            return list(ui["counter_group_issues"](case, plan, dict(size=[200, 100])))

        self.assertEqual(check(), [])
        row["items"]["tickets"]["ink"][2] = 119
        self.assertIn("gap", str(check()))
        row["items"]["tickets"]["ink"][2] = 121
        self.assertIn("overlap", str(check()))
        row["items"]["tickets"]["ink"][2] = 110
        row["items"]["chests"]["value"] = ""
        self.assertIn("missing visible", str(check()))
        for invalid in (dict(order=[]), dict(order=["x", "x"]), dict(insets=[.05, 0]),
                        dict(gap=True), dict(gap=float("nan"))):
            plan["counter_groups"]["rewards"] = dict(rule, **invalid)
            with self.assertRaises(ValueError):
                check()

    def test_counter_icon_value_gap_uses_the_planned_viewport_range(self):
        rule = dict(order=["ticket"], insets=[.06, .10], gap=.15)
        spec = dict(id="battle", controls=["tickets"], counter_groups={"tickets": rule})
        profile = dict(size=[1200, 1600])
        part = dict(value="1000")
        group = dict(inner=[104, 202, 296, 254], items={"ticket": part})
        case = dict(bounds={"tickets": [100, 200, 300, 256]}, counter_groups={"tickets": group})

        def issues(gap, viewport=profile):
            left = 200 - (70 + gap) / 2
            part.update(icon_ink=[left, 216, left + 30, 240], ink=[left + 30 + gap, 217, left + 70 + gap, 239])
            return list(ui["counter_group_issues"](case, spec, viewport))

        self.assertEqual(issues(9), [])  # The old relative floor is only 7.8 px.
        rule["icon_value_gap_px"] = {"1200x1600": [10, 12]}
        for gap in (9, 13):
            self.assertIn("10 to 12 px", " ".join(issues(gap)))
        for gap in (10, 11, 12):
            self.assertEqual(issues(gap), [])
        self.assertEqual(issues(9, dict(size=[1080, 1920])), [])

    def test_counter_pixel_gate_rejects_unsynchronized_or_changed_geometry(self):
        import hashlib
        import os

        rule = dict(order=["ticket"], insets=[.05, .1], gap=.15, icon_value_gap_px={"80x120": [10, 12]})
        self.plan["states"][0].update(controls=["tickets"], counter_groups={"tickets": rule})
        self.entry["bounds"] = {"tickets": [5, 10, 75, 60]}
        self.entry["counter_groups"] = {"tickets": dict(inner=[7, 12, 73, 58], items={
            "ticket": dict(value="1000", icon_ink=[21, 27, 33, 43], ink=[43, 28, 59, 42])})}

        def check():
            return " ".join(ui["audit"](self.plan, self.folder)[0]["issues"])

        self.assertIn("missing synchronized frame measurements", check())
        measurements = self.frame.with_suffix(".json")
        self.entry.update(measurements=measurements.name, frame=10)
        geometry = dict(state="shop", profile="phone", revision="v2", frame=10, size=[80, 120],
                        pngSha256=hashlib.sha256(self.frame.read_bytes()).hexdigest(),
                        bounds=deepcopy(self.entry["bounds"]), counter_groups=deepcopy(self.entry["counter_groups"]))
        measurements.write_text(json.dumps(geometry), encoding="utf-8")
        self.assertEqual(check(), "")
        saved = measurements.read_bytes()
        (self.folder / "review.json").write_text(json.dumps(self.plan), encoding="utf-8")
        linked_report = self.folder / "report.html"
        os.link(measurements, linked_report)
        overwritten = self.run_tool("ui-review.py", "review.json", "--out", linked_report.name)
        self.assertEqual(overwritten.returncode, 2, overwritten.stdout + overwritten.stderr)
        self.assertEqual(measurements.read_bytes(), saved)
        self.entry["counter_groups"]["tickets"]["items"]["ticket"]["value"] = "9999"
        self.assertIn("counter evidence differs", check())
        self.entry["counter_groups"] = deepcopy(geometry["counter_groups"])
        measurements.write_text(json.dumps(dict(geometry, pngSha256="0" * 64)), encoding="utf-8")
        self.assertIn("does not match the captured PNG", check())
        for bad in ({"80x120": [12, 10]}, {"80x120": []}):
            rule["icon_value_gap_px"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ui["plan_key"](self.plan)
        rule["icon_value_gap_px"] = {"81x120": [10, 12]}
        ui["plan_key"](self.plan)
        with self.assertRaisesRegex(ValueError, "outside the state plan"):
            check()

    def test_group_substitutes_only_an_inferred_counter_and_requires_digits(self):
        rule = dict(order=["ticket"], insets=[.05, .1], gap=.05)
        profile = dict(size=[200, 100])
        spec = dict(id="hud", controls=["points-counter"], counter_groups={"points-counter": rule})
        entry = dict(value="12", icon_ink=[75, 26, 97, 54], ink=[103, 30, 125, 50])
        row = dict(inner=[12, 12, 188, 68], items={"ticket": entry})
        case = dict(bounds={"points-counter": [10, 10, 190, 70]}, counter_groups={"points-counter": row})
        self.assertEqual(list(ui["layout_issues"](case, spec, profile, self.folder)), [])
        self.assertEqual(list(ui["counter_group_issues"](case, spec, profile)), [])
        spec["measure"] = {"badges": ["points-counter"]}
        self.assertIn("missing measurement", str(list(ui["layout_issues"](case, spec, profile, self.folder))))
        for bad in ("", "NaN", "<b></b>", "\u200b", "<size=14></size>"):
            entry["value"] = bad
            self.assertIn("missing visible", str(list(ui["counter_group_issues"](case, spec, profile))))

    def test_counter_rows_do_not_overlap_even_in_a_focused_audit(self):
        controls = ["tickets", "chests"]
        rule = dict(order=["reward"], insets=[.05, .1], gap=.05)
        self.plan["states"][0].update(controls=controls, counter_groups={k: rule for k in controls})
        self.entry["bounds"] = {k: [5, 10, 75, 50] for k in controls}
        part = dict(value="0", icon_ink=[24, 22, 38, 38], ink=[42, 23, 56, 37])
        self.entry["counter_groups"] = {
            k: dict(inner=[7, 12, 73, 48], items={"reward": part}) for k in controls}
        self.assertIn("chests overlaps tickets", ui["audit"](self.plan, self.folder)[0]["issues"])

    def test_missing_group_with_frozen_plan_cannot_pass_editor_audit(self):
        key = self.paired_plan()
        first = self.plan["states"][0]
        first["counter_groups"] = {first["controls"][0]: dict(order=["ticket"], insets=[.06, .1], gap=.06)}
        self.assertNotEqual(key, ui["plan_key"](self.plan))
        result = self.editor()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing counter group", result.stdout + result.stderr)

    def test_caption_uses_visible_glyphs_not_just_the_button_bounds(self):
        profile = dict(size=[320, 640])
        spec = dict(id="home", controls=["play"], measure={"centered_text": ["play"]})
        case = dict(bounds={"play": [20, 40, 300, 120]})

        def issues():
            return list(ui["layout_issues"](case, spec, profile, self.folder))

        self.assertIn("missing measurement", str(issues()))
        # The icon reserves the first 60 pixels of the control.
        caption = dict(slot=[80, 40, 300, 120], ink=[130, 65, 250, 95])
        case["centered_text"] = {"play": caption}
        self.assertEqual(issues(), [])
        caption["ink"] = [130, 55, 250, 85]
        self.assertIn("off centre", str(issues()))
        caption["ink"] = [130, 65, 250, 95]
        caption["slot"] = [80, 39, 300, 121]
        self.assertIn("outside", str(issues()))
        caption["slot"] = [80, 40, 300, 120]
        case["badges"] = {"play": {"value":"1", "ink":[211, 69, 219, 81], "plate":[205, 65, 225, 85]}}
        self.assertIn("overlaps", str(issues()))
        nested = case["badges"].pop("play")
        nested["button"] = case["bounds"]["play"]
        case["badges"]["play-count"] = nested
        self.assertIn("play-count overlaps", str(issues()))
        nested.update(ink=[265, 69, 273, 81], plate=[259, 65, 279, 85])
        self.assertEqual(issues(), [])

    def test_reward_caption_keeps_space_inside_the_illuminated_rim(self):
        profile = dict(size=[1080, 1920])
        spec = dict(id="double", controls=["prize"], label_insets={"prize": [.05, .1]})
        case = dict(bounds={"prize": [548, 808, 736, 1014]})
        def issues():
            return list(ui["layout_issues"](case, spec, profile, self.folder))
        self.assertIn("missing measurement", str(issues()))
        caption = dict(ink=[558, 848, 722, 872], slot=[557, 824, 726, 896])
        case["centered_text"] = {"prize": caption}
        self.assertIn("x label inset 1.00 px", str(issues()))
        caption["ink"] = [567, 848, 716, 872]
        self.assertEqual(issues(), [])
        # A centered caption can still collide with the rim at the landing peak.
        caption["ink"] = [560, 847, 723, 873]
        self.assertIn("x label inset", str(issues()))
        caption["ink"] = [568, 825, 715, 895]
        self.assertIn("y label inset", str(issues()))
        caption.pop("slot")
        self.assertIn("measure the label slot", str(issues()))
        for invalid in (None, {"other": [.1, 0]}, {"prize": [0, 0]}, {"prize": [.5, 0]},
                        {"prize": [False, .1]}, {"prize": [.05]}):
            spec["label_insets"] = invalid
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                issues()

    def test_icon_touching_slot_preserves_exact_quad_edges(self):
        mask = self.folder / "icon.png"
        image = Image.new("RGBA", (270, 285), "gold")
        image.save(mask)
        slot = [70, 79, 164, 173]
        quad = [72.47, 79, 161.53, 173]
        projected = ui["icon_ink"](mask, quad)
        self.assertEqual(projected, quad)
        self.assertTrue(ui["inside"](projected, slot))
        self.assertTrue(ui["centred"](projected, slot))
        clipped = ui["icon_ink"](mask, [72.47, 78.99, 161.53, 173])
        self.assertFalse(ui["inside"](clipped, slot))
        with self.assertRaisesRegex(ValueError, "non-uniform"):
            ui["icon_ink"](mask, [72.47, 79, 161.53, 175])

    def test_scrolled_regions_check_silhouettes_at_rest(self):
        image = Image.new("RGBA", (30, 30))
        image.paste("gold", (3, 3, 27, 27))
        image.save(self.folder / "lock.png")
        clip = [10, 10, 150, 100]
        icon = dict(mask="lock.png", slot=[20, 72, 50, 102], quad=[20, 72, 50, 102], clip_bounds=clip)
        badge = dict(button=[55, 60, 95, 105], plate=[60, 65, 90, 99], ink=[65, 70, 85, 94],
                     value="1", clip_bounds=clip)
        text = dict(ink=[110, 75, 140, 99], clip_bounds=clip)
        case = dict(bounds={"node": [105, 70, 145, 104]}, icons={"lock": icon},
                    badges={"count": badge}, centered_text={"node": text})
        spec = dict(id="map", controls=["node"])

        def issues():
            return list(ui["layout_issues"](case, spec, dict(size=[160, 240]), self.folder))

        self.assertEqual(issues(), [])  # Only transparent icon padding is clipped.
        clip[3] = 82.5
        errors = issues()
        self.assertEqual(len(errors), 3)
        self.assertIn("lock: icon silhouette cut by a parent mask", errors)

    def test_measured_hud_tips_icons_and_badges(self):
        controls = ["score", "matches", "hint", "shuffle", "daily-tip"]
        spec = dict(id="ftue-2", controls=controls)
        profile = dict(size=[120, 150], safeArea=[10, 0, 120, 150])
        bounds = dict(score=[45, 115, 85, 140], matches=[85, 115, 120, 140],
                      hint=[10, 0, 50, 40], shuffle=[80, 0, 120, 40])
        bounds["daily-tip"] = [25, 45, 105, 70]
        hud = {n: dict(font_px=16, baseline=120, ink=[x, 119, x+24, 136])
               for n, x in (("level", 14), ("score", 54), ("matches", 90))}
        tips = {n: dict(panel=[25, y, 105, y+25], text=[35, y+5, 95, y+20])
                for n, y in (("daily-tip", 45), ("hint-tip", 75))}
        icons = {n: dict(mask="mask.png", quad=[x, 10, x+20, 30], slot=[x, 10, x+20, 30])
                 for n, x in (("hint", 20), ("shuffle", 90))}
        badges = {n: dict(plate=[x, 2, x+12, 14], ink=[x+3, 5, x+9, 11], value="1")
                  for n, x in (("hint", 36), ("shuffle", 106))}
        case = dict(bounds=bounds, hud=hud, tips=tips, icons=icons, badges=badges)
        image = Image.new("RGBA", (20, 20))
        image.paste("gold", (4, 4, 16, 16))
        image.save(self.folder / "mask.png")

        def issues():
            return list(ui["layout_issues"](case, spec, profile, self.folder))

        self.assertEqual(issues(), [])
        hud["score"].update(font_px=24, baseline=124)
        tips["hint-tip"].update(panel=[15, 75, 95, 100], text=[25, 80, 85, 95])
        tips["daily-tip"]["text"][0] += 8
        badges["hint"]["plate"][1] = 0
        badges["shuffle"]["plate"][2] = 120
        image.paste("gold", (0, 4, 16, 16))
        image.save(self.folder / "mask.png")
        for part in ("text sizes", "baselines", "hint-tip", "daily-tip", "hint: missing or clipped",
                     "shuffle: missing or clipped", "silhouette"):
            self.assertIn(part, " ".join(issues()))
        case.clear()
        missing = " ".join(issues())
        for part in ("hud.level", "hud.matches", "tips.daily-tip", "tips.hint-tip", "icons.hint", "badges.shuffle"):
            self.assertIn(part, missing)
        self.assertEqual(list(ui["layout_issues"]({}, dict(id="shop", controls=["title"]), profile, self.folder)), [])
        spec = dict(id="shop", controls=["title"], measure={"badges":["wallet-plus"]})
        self.assertIn("badges.wallet-plus", " ".join(issues()))

    def test_missed_device_and_stale_capture(self):
        self.plan["profiles"]["tablet"] = dict(size=[120, 160], locale="fr")
        self.verify(1, "capture missing")
        self.entry["revision"] = "v1"
        self.verify(1, "stale")

    def test_wrong_destination_and_missing_trace(self):
        self.entry["observed"] = "profile"
        self.verify(1, "unexpected destination")
        self.entry["trace"] = self.entry["image"]
        self.verify(1, "same as frame")

    def test_named_nunit_case_must_have_run_and_passed(self):
        self.plan["states"][0]["test"] = "UITests.OpenShop"
        trace = self.folder / "tap.xml"
        for status in ("Failed", "Skipped", "Inconclusive"):
            trace.write_text(f'<test-run><test-case fullname="UITests.OpenShop" result="{status}"/></test-run>')
            self.verify(1, "expected exactly one passing test")
        trace.write_text('<test-run><test-case fullname="UITests.OpenHome" result="Passed"/></test-run>')
        self.verify(1, "expected exactly one passing test")
        trace.write_text('<test-run><test-case fullname="UITests.OpenShop" result="Passed"/></test-run>')
        self.verify(0, "1/1 complete")

    def test_invalid_images_and_wrong_capture_size(self):
        self.plan["profiles"]["phone"]["size"] = [800, 1200]
        self.verify(1, "actual [80, 120]")
        Image.new("RGBA", (80, 120), (32, 45, 54, 0)).save(self.frame)
        self.verify(1, "blank")
        self.frame.write_bytes(b"broken")
        self.verify(1, "invalid capture")
        self.frame.unlink()
        self.verify(1, "invalid capture")

    def test_duplicate_frames_need_explanation(self):
        self.plan["states"].append(dict(id="other"))
        second = dict(self.entry, state="other")
        self.plan["captures"].append(second)
        self.verify(1, "identical")
        second["duplicate_reason"] = "Identical resting state after closing dialog"
        self.verify(0, "2/2 complete")

    def test_reference_cannot_be_submitted_as_capture(self):
        self.plan["states"][0]["reference"] = self.frame.name
        self.verify(1, "matches reference pixels")
        ref = self.folder / "approved.png"
        with Image.open(self.frame) as image:
            image.save(ref, compress_level=0)
        self.plan["states"][0]["reference"] = ref.name
        self.verify(1, "matches reference pixels")
        self.plan["states"][0].pop("reference")
        self.plan["states"].append(dict(id="other", reference=ref.name))
        self.verify(1, "matches reference pixels")
        ref.write_bytes(b"broken")
        self.verify(1, "invalid reference")

    def test_no_vacuous_pass(self):
        self.entry["note"] = " "
        self.verify(1, "review failed or pending")
        self.plan["captures"].append(self.entry)
        self.verify(2, "duplicate entry")
        self.plan["states"] = []
        self.verify(2, "empty review plan")

    @unittest.skipUnless(importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"),
                         "OpenCV and NumPy required for design-diff")
    def test_region_comparison(self):
        def compare(regions, *extra, shot=None):
            (self.folder / "regions.json").write_text(json.dumps(regions))
            return self.run_tool("design-diff.py", shot or self.frame.name, "--ref", self.frame.name,
                                 "--size", "80x120", "--regions", "regions.json", "--out", "diff", *extra)
        valid = [["icon", 35, 5, 55, 30]]
        result = compare(valid)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("RESULT PASS", result.stdout)
        for args in [([],), (valid, "--skip", "icon"), (valid, "--skip", "typo"),
                     ([["offscreen", 10, 10, 81, 50]],), (valid + valid,)]:
            self.assertNotEqual(compare(*args).returncode, 0)
        Image.new("RGB", (120, 80), "green").save(self.folder / "tablet.png")
        self.assertIn("aspect", compare(valid, shot="tablet.png").stderr)
        Image.new("RGB", (80, 120), "green").save(self.folder / "wrong.png")
        self.assertIn("RESULT FAIL", compare(valid, shot="wrong.png").stdout)


if __name__ == "__main__":
    unittest.main()
