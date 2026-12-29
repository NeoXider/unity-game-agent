"""Cross-card recurrence uses structured evidence, never automatic approval."""
from pathlib import Path
import runpy
import unittest


queue = runpy.run_path(str(Path(__file__).with_name("prevention.py")))["queue"]


def issue(number, name, checked=False, blocked=False):
    return dict(review=str(number), at=f"2026-01-01T01:{number:02}:00Z", revision=str(number),
                opened=[] if checked else [name], checked=[name] if checked else [], blocked=blocked)


class PreventionTests(unittest.TestCase):
    def setUp(self):
        self.one = dict(task="abc", observations=[issue(1, "id-1")])
        self.two = dict(task="def", observations=[issue(2, "ID-1")])
        self.route = dict(cause="offset", ticket="T-5", owner="UI", reproduce="Check last digit at full scale",
                          sources=["abc/id-1", "def/ID-1"])

    def test_scoped_ids_and_reviewed_cross_game_mapping(self):
        self.assertEqual(len(queue([self.one, self.two])["groups"]), 2)
        q = queue([self.one, self.two, self.one], [self.route])
        self.assertEqual((q["cards"], q["unique_reviews"], len(q["groups"])), (2, 2, 1))
        linked = q["groups"][0]
        self.assertEqual((linked["occurrences"], linked["ticket"]), (2, "T-5"))
        self.assertEqual(linked["next"], "fix-shared-cause-and-check")
        self.assertFalse(q["unmapped"])

    def test_blocker_and_other_product_cannot_clear_a_return(self):
        self.one["observations"].append(issue(3, "id-1", True, True))
        self.two["observations"].append(issue(4, "id-1", True))
        r = queue([self.one, self.two], [self.route])["groups"][0]
        self.assertEqual(r["pending"], ["abc/id-1"])
        self.assertEqual(len(r["checked_while_blocked"]), 1)
        self.assertEqual(r["next"], "reconcile-blocked-evidence")

    def test_return_after_explicit_recheck_reopens_same_ticket(self):
        self.one["observations"].extend([issue(2, "other", True), issue(3, "id-1", True)])
        r = queue([self.one])["groups"][0]
        self.assertEqual(r["next"], "watch-next-delivery")
        self.one["observations"].append(issue(4, "id-1"))
        r = queue([self.one], [self.route])["groups"][0]
        self.assertEqual((r["reopened"], r["next"]), (1, "reopen-and-fix-check"))

    def test_history_order_and_stale_blockers(self):
        self.one["observations"] = [dict(issue(1, "id-1", True), review="z"),
                                    dict(issue(1, "id-1"), review="a")]
        r = queue([self.one])["groups"][0]
        self.assertEqual(r["pending"], ["abc/id-1"])
        self.one["observations"].extend([issue(2, "id-1", True, True), issue(3, "id-1", True)])
        self.assertEqual(queue([self.one, self.two], [self.route])["groups"][0]["next"],
                         "fix-shared-cause-and-check")
        self.one["observations"].append(issue(4, "id-1"))
        self.assertEqual(queue([self.one], [self.route])["groups"][0]["next"], "reopen-and-fix-check")
        with self.assertRaisesRegex(ValueError, "latest full history"):
            queue([self.one, dict(task="abc", observations=[])])

    def test_missing_data_and_case_duplicates(self):
        with self.assertRaisesRegex(ValueError, "unresolved_ids"):
            queue([dict(self.one, unresolved_ids=[])])
        self.one["observations"][0]["review"] = "abc"
        duplicate = dict(self.one, observations=[dict(self.one["observations"][0], review="ABC")])
        self.assertEqual(queue([self.one, duplicate])["unique_reviews"], 1)

    def test_no_guessing_from_partial_input(self):
        with self.assertRaisesRegex(ValueError, "conflicting copies"):
            queue([self.one, dict(task="abc", observations=[issue(1, "different")])])
        with self.assertRaisesRegex(ValueError, "duplicate cause"):
            queue([self.one], [self.route, dict(self.route, cause="OFFSET")])
        with self.assertRaisesRegex(ValueError, "ambiguous source"):
            queue([self.one], [self.route, dict(self.route, cause="size")])
        with self.assertRaises(ValueError):
            queue([dict(task="abc", observations=[dict(issue(2, "foo"), blocked="false")])])
        with self.assertRaises(ValueError):
            queue([self.one], [dict(self.route, owner="")])


if __name__ == "__main__":
    unittest.main()
