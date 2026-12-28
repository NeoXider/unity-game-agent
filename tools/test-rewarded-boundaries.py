import copy
import json
from pathlib import Path
import runpy
import unittest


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


if __name__ == "__main__":
    unittest.main()
