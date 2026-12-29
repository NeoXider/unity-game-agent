import copy
import io
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


api = runpy.run_path(str(Path(__file__).with_name("rewarded-boundaries.py")))


class Limits(unittest.TestCase):
    def setUp(self):
        self.offer = "ad_rv_offer {placement=bonus}"
        self.profile = dict(cap=[], shown=[])
        for cap in (0, 1):
            for j in (1, 2):
                n = cap * 100 + j * 10
                self.profile["shown"].append(dict(frame=n, cap=cap, j=j, visible=True, delta=[self.offer]))
                self.profile["cap"].append(dict(frame=n+3, cap=cap, j=j, prev=2+cap*(j-1),
                                                after=2+cap, ad=bool(cap and j == 1)))
        self.options = dict(revision="a"*40, review="review", ui="b"*64,
                            profiles=["gameview-phone"], placement="bonus", reward=1)
        self.data = dict(self.options, profiles={"gameview-phone": self.profile})

    def test_correct_and_hidden_capped_offer(self):
        self.assertEqual(api["audit"](self.data, **self.options), [])
        self.profile["shown"][0].update(visible=False, delta=[])
        self.assertEqual(api["audit"](self.data, **self.options), [])

    def test_existing_cli_without_mode(self):
        args = ["rewarded-boundaries.py", "sample.json", "--revision", "a"*40, "--review", "review",
                "--ui", "b"*64, "--placement", "bonus", "--reward", "1", "--profile", "gameview-phone"]
        with patch("sys.argv", args), patch.object(Path, "read_bytes", return_value=json.dumps(self.data).encode()), \
                patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(api["main"](), 0)
            self.assertEqual(json.loads(out.getvalue()), dict(trials=4, failed=0, errors=[]))

    def test_first_grant_at_zero_and_repeated_grant_at_one(self):
        for index in (0, 3):
            data = copy.deepcopy(self.data)
            data["profiles"]["gameview-phone"]["cap"][index].update(ad=True, after=4, expected=4)
            self.assertEqual(api["audit"](data, **self.options)[0]["issues"], ["daily limit", "grant"])

    def test_click_time_and_wrong_or_duplicate_offer_do_not_count(self):
        self.profile["cap"][2]["trace"] = [self.offer]
        for delta in ([], [self.offer+"2"], [self.offer, self.offer]):
            self.profile["shown"][2]["delta"] = delta
            self.assertEqual(api["audit"](self.data, **self.options)[0]["issues"], ["offer at visibility"])

    def test_empty_stale_and_extra_scopes(self):
        for change in (dict(revision="c"*40), dict(ui="d"*64), dict(review="other"),
                       dict(profiles=[]), dict(profiles=["gameview-phone","gameview-two"])):
            with self.assertRaises(ValueError):
                api["audit"](self.data, **dict(self.options, **change))
        with self.assertRaises(ValueError):
            json.loads('{"cap":1,"cap":0}', object_pairs_hook=api["distinct"])

    def test_incomplete_repeated_and_late_samples(self):
        for key in ("cap", "shown"):
            for action in ("drop", "repeat", "late", "non-number"):
                data = copy.deepcopy(self.data)
                rows = data["profiles"]["gameview-phone"][key]
                if action == "drop":
                    rows.pop()
                elif action == "repeat":
                    rows[1] = rows[0]
                else:
                    rows[0]["frame"] = 500 if action == "late" else True
                with self.assertRaises(ValueError):
                    api["audit"](data, **self.options)


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.options = dict(revision="a"*40, review="review-4", ui="b"*64,
                            profiles=["gameview-phone"], placement="bonus", reward=1,
                            capacity=10, max_rollback_sec=180)

        def row(step, frame, prev, after, ad, used, operation=None, session="A",
                at="2026-05-01T10:00:00"):
            result = dict(id=step, frame=frame, prev=prev, after=after, ad=ad, used=used,
                          grants=after-prev, session=session, at=at)
            if operation is not None:
                result["operation"] = operation
            return result

        self.traces = {
            "midnight": dict(cap=1, used_before=0, rows=[
                row("before", 1, 0, 1, True, 1, at="2026-05-01T23:59:00"),
                row("next", 2, 1, 2, True, 1, at="2026-05-02T00:01:00"),
                row("rollback", 3, 2, 2, False, 1, at="2026-05-01T23:59:00"),
                row("catchup", 4, 2, 2, False, 1, at="2026-05-02T00:01:00"),
            ]),
            "inventory": dict(cap=2, used_before=0, rows=[
                row("fill", 4, 9, 10, True, 1),
                row("full", 6, 10, 10, False, 1),
            ]),
            "callbacks": dict(cap=2, used_before=0, rows=[
                row("skip", 10, 2, 2, True, 0, "a"),
                row("fail", 20, 2, 2, True, 0, "b"),
                row("complete", 30, 2, 3, True, 1, "c"),
                row("duplicate", 40, 3, 3, False, 1, "c"),
                row("restart", 1, 3, 3, False, 1, session="B"),
                row("replay", 2, 3, 3, False, 1, "c", "B"),
                row("fresh", 3, 3, 4, True, 2, "d", "B"),
                row("retry", 4, 4, 4, False, 2, "e", "B"),
            ]),
        }
        self.data = dict(self.options, profiles={"gameview-phone": {"lifecycle": self.traces}})

    def test_measured_routes_and_non_unit_rewards(self):
        self.assertEqual(api["audit_lifecycle"](self.data, **self.options), [])
        self.data["capacity"] = self.options["capacity"] = 20
        self.data["reward"] = self.options["reward"] = 2
        for trace in self.traces.values():
            for row in trace["rows"]:
                row["prev"] *= 2
                row["after"] *= 2
        self.assertEqual(api["audit_lifecycle"](self.data, **self.options), [])

    def test_detects_grants_lost_stock_and_consumed_limits(self):
        for route, index, change, reason in [
                ("midnight", 1, dict(ad=False), "missing ad"),
                ("midnight", 2, dict(ad=True, after=3), "grant"),
                ("midnight", 3, dict(used=0), "daily usage"),
                ("inventory", 1, dict(ad=True), "ad started"),
                ("inventory", 1, dict(grants=1), "grant"),
                ("callbacks", 0, dict(used=1), "daily usage"),
                ("callbacks", 1, dict(after=3), "grant"),
                ("callbacks", 3, dict(grants=1), "grant"),
                ("callbacks", 4, dict(prev=2, after=2), "balance discontinuity"),
                ("callbacks", 4, dict(used=0), "daily usage"),
                ("callbacks", 5, dict(grants=1, after=4), "grant"),
                ("callbacks", 5, dict(used=2), "daily usage"),
                ("callbacks", 6, dict(ad=False), "missing ad"),
                ("callbacks", 6, dict(grants=0, after=3), "grant"),
                ("callbacks", 6, dict(used=1), "daily usage"),
                ("callbacks", 7, dict(ad=True), "ad started"),
                ("callbacks", 7, dict(grants=1, after=5), "grant")]:
            with self.subTest(route=route, index=index, change=change):
                data = copy.deepcopy(self.data)
                row = data["profiles"]["gameview-phone"]["lifecycle"][route]["rows"][index]
                row.update(change)
                issue = api["audit_lifecycle"](data, **self.options)[0]
                self.assertEqual(issue["id"], row["id"])
                self.assertIn(reason, issue["issues"])

    def test_rejects_non_reproductions(self):
        for route, index, change in [
                ("midnight", 0, dict(at="2026-05-02T00:00:01")),
                ("midnight", 2, dict(at="2026-05-01T23:00:00")),
                ("midnight", 2, dict(at="2026-05-02T00:00:10")),
                ("midnight", 3, dict(at="2026-05-02T00:00:59")),
                ("inventory", 0, dict(prev=8)),
                ("inventory", 1, dict(frame=4)),
                ("callbacks", 0, dict(prev=9)),
                ("callbacks", 2, dict(used=True)),
                ("callbacks", 3, dict(operation="different")),
                ("callbacks", 4, dict(session="A", frame=50)),
                ("callbacks", 5, dict(operation="different")),
                ("callbacks", 6, dict(operation="c")),
                ("callbacks", 7, dict(operation="d"))]:
            with self.subTest(route=route, change=change), self.assertRaises(ValueError):
                data = copy.deepcopy(self.data)
                data["profiles"]["gameview-phone"]["lifecycle"][route]["rows"][index].update(change)
                api["audit_lifecycle"](data, **self.options)

    def test_midnight_windows_are_bounded_on_both_sides(self):
        rows = self.traces["midnight"]["rows"]
        rows[0]["at"] = "2026-05-01T23:58:00"
        rows[3]["at"] = "2026-05-02T00:02:00"
        self.assertEqual(api["audit_lifecycle"](self.data, **self.options), [])
        for index, timestamp in [(0, "2026-05-01T00:01:00"), (0, "2026-05-01T23:57:59"),
                                 (3, "2026-05-02T00:02:01"), (3, "2026-05-02T23:58:00")]:
            with self.subTest(timestamp=timestamp), patch.dict(rows[index], at=timestamp):
                with self.assertRaises(ValueError):
                    api["audit_lifecycle"](self.data, **self.options)

    def test_exhausted_quota_cannot_prove_deduplication(self):
        trace = self.traces["callbacks"]
        trace["cap"] = 1
        trace["rows"] = [r for r in trace["rows"] if r["id"] != "fresh"]
        trace["rows"][-1].update(prev=3, after=3, used=1)
        with self.assertRaises(ValueError):
            api["audit_lifecycle"](self.data, **self.options)
        trace["cap"] = 2
        with self.assertRaises(ValueError):
            api["audit_lifecycle"](self.data, **self.options)

    def test_control_is_required_for_each_profile(self):
        self.options["profiles"].append("gameview-tablet")
        tablet = self.data["profiles"]["gameview-tablet"] = copy.deepcopy(self.data["profiles"]["gameview-phone"])
        self.assertEqual(api["audit_lifecycle"](self.data, **self.options), [])
        trace = tablet["lifecycle"]["callbacks"]
        trace["cap"] = 1
        with self.assertRaises(ValueError):
            api["audit_lifecycle"](self.data, **self.options)
        trace["cap"] = 2
        trace["rows"][6]["ad"] = False
        issues = api["audit_lifecycle"](self.data, **self.options)
        self.assertEqual([(i["profile"], i["id"]) for i in issues], [("gameview-tablet", "fresh")])

    def test_cli_scope_missing_records_and_summary(self):
        args = ["rewarded-boundaries.py", "sample.json", "--mode", "lifecycle",
                "--revision", "a"*40, "--review", "review-4", "--ui", "b"*64,
                "--placement", "bonus", "--reward", "1", "--profile", "gameview-phone",
                "--capacity", "10", "--max-rollback-sec", "180"]

        def run(data, argv=args):
            with patch("sys.argv", argv), patch.object(Path, "read_bytes", return_value=json.dumps(data).encode()), \
                    patch("sys.stderr", io.StringIO()), patch("sys.stdout", io.StringIO()) as out:
                return api["main"](), out.getvalue()

        status, output = run(self.data)
        self.assertEqual(status, 0)
        result = json.loads(output)
        self.assertEqual(result["trials"], 14)
        for key in ("revision", "review", "placement", "ui", "profiles"):
            self.assertEqual(result[key], self.options[key])
        for key, value in (("revision", "c"*40), ("review", "other"), ("placement", "other"),
                           ("ui", "c"*64), ("capacity", 11), ("reward", 2), ("profiles", {})):
            self.assertEqual(run(dict(self.data, **{key: value}))[0], 2)
        self.assertEqual(run(self.data, args[:-2])[0], 2)
        self.traces["inventory"]["used_before"] = 1
        self.assertEqual(run(self.data)[0], 2)
        self.traces["inventory"]["used_before"] = 0
        self.traces["inventory"]["rows"][1]["ad"] = True
        self.assertEqual(run(self.data)[0], 1)
        del self.traces["callbacks"]["rows"][0]["used"]
        self.assertEqual(run(self.data)[0], 2)
        self.traces["callbacks"]["rows"].pop()
        self.assertEqual(run(self.data)[0], 2)
        del self.traces["callbacks"]
        self.assertEqual(run(self.data)[0], 2)


if __name__ == "__main__":
    unittest.main()
