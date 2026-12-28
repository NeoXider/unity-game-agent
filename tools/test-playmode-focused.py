import runpy
import unittest
from pathlib import Path


scope = runpy.run_path(str(Path(__file__).with_name("playmode-scope.py")))


def report(*names):
    return ('<test-run result="Passed">' + ''.join(
        f'<test-case fullname="{name}" result="Passed"/>' for name in names
    ) + '</test-run>').encode()


class Focused(unittest.TestCase):
    def setUp(self):
        self.plan = dict(playmode_cases=["Reward"], reasons={"Reward": "chest alignment"})

    def test_only_affected(self):
        self.assertEqual(scope["focused"](report("Reward"), self.plan), ["Reward"])

    def test_extra_or_missing_or_failed(self):
        with self.assertRaisesRegex(ValueError, "unrequested"):
            scope["focused"](report("Reward", "Campaign"), self.plan)
        with self.assertRaisesRegex(ValueError, "missing"):
            scope["focused"](report("Campaign"), self.plan)
        with self.assertRaisesRegex(ValueError, "failing"):
            scope["focused"](report("Reward").replace(b"Passed", b"Failed"), self.plan)

    def test_no_empty_scope_or_explanation(self):
        for plan in [None, {}, dict(self.plan, playmode_cases=[]), dict(self.plan, reasons={"Reward": ""})]:
            with self.assertRaises(ValueError):
                scope["focused"](report("Reward"), plan)

    def test_full_scope_stays_distinct(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            scope["passed"](report("Reward"), ["Reward", "Campaign"])


if __name__ == "__main__":
    unittest.main()
