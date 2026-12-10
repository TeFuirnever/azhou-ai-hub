import itertools
import unittest

from benchmark import decide


def ledger(tasks=("task",), scores=None):
    scores = scores or {}
    return [
        dict(task=task, arm=arm, replicate=rep, score=scores.get((task, arm), 5),
             hard_pass=True, audit="clean")
        for task, arm, rep in itertools.product(tasks, "ABC", (1, 2, 3))
    ]


class DecisionTest(unittest.TestCase):
    def test_tie_prefers_minimal(self):
        self.assertEqual("C", decide(["task"], ledger())["selected"])

    def test_threshold_is_inclusive_and_compares_with_incumbent(self):
        rows = ledger(scores={("task", "B"): 7, ("task", "A"): 8})
        self.assertEqual("B", decide(["task"], rows)["selected"])

    def test_medians_not_best_attempt(self):
        rows = ledger()
        rows[0]["score"] = 10
        self.assertEqual("C", decide(["task"], rows)["selected"])

    def test_no_cross_task_compensation(self):
        tasks = ("one", "two")
        rows = ledger(tasks, {("one", "A"): 10, ("two", "A"): 6})
        self.assertEqual("C", decide(tasks, rows)["selected"])

    def test_hard_failure_overrides_higher_score(self):
        rows = ledger(scores={("task", "A"): 10})
        rows[0]["hard_pass"] = False
        self.assertEqual("C", decide(["task"], rows)["selected"])

    def test_no_eligible_arm_is_a_hold(self):
        rows = ledger()
        for row in rows:
            row["hard_pass"] = False
        self.assertEqual("hold", decide(["task"], rows)["outcome"])

    def test_missing_or_unauditable_evidence_is_a_hold(self):
        rows = ledger()
        self.assertEqual("hold", decide(["task"], rows[:8])["outcome"])
        for value in ("unknown", "contaminated"):
            rows[0]["audit"] = value
            self.assertEqual("hold", decide(["task"], rows)["outcome"])

    def test_duplicate_and_non_finite_score_are_rejected(self):
        rows = ledger()
        with self.assertRaises(ValueError):
            decide(["task"], rows + [rows[0]])
        rows[0]["score"] = float("nan")
        with self.assertRaises(ValueError):
            decide(["task"], rows)
