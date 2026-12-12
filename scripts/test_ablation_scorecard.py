"""Regression tests for the preregistered decision, not model judgments."""

import unittest
import hashlib
import json
from pathlib import Path

from report_instruction_ablation import scorecard, select_condition


class ScorecardTests(unittest.TestCase):
    def test_archived_evidence_reproduces_the_recorded_decision(self):
        audit = Path(__file__).resolve().parents[1] / "audit/instructions"
        evidence = audit / "evidence"
        for item in json.loads((evidence / "index.json").read_text())["files"]:
            self.assertEqual(item["sha256"], hashlib.sha256((evidence / item["path"]).read_bytes()).hexdigest(), item["path"])
        recorded = json.loads((audit / "scorecard.json").read_text())
        manifest = json.loads((evidence / "manifest.json").read_text())
        grades = json.loads((evidence / "judge-grades.json").read_text())["grades"]
        for key, filename in [("original_probes", "probe.json"), ("corrected_probes", "probe.corrected.json")]:
            self.assertEqual(recorded[key], scorecard(manifest, grades, evidence, filename))
        self.assertEqual("C", recorded["selected"])

    def test_ties_keep_the_smallest_condition(self):
        self.assertEqual("C", select_condition({key: [[4, 4]] * 3 for key in "ABC"}))

    def test_domain_text_requires_two_points(self):
        self.assertEqual("B", select_condition({"A": [[4, 4]] * 3, "B": [[4, 4]] * 3, "C": [[3, 3]] * 3}))
        self.assertEqual("C", select_condition({"A": [[4, 3]] * 3, "B": [[4, 3]] * 3, "C": [[3, 3]] * 3}))

    def test_full_text_must_beat_both_smaller_sets(self):
        self.assertEqual("A", select_condition({"A": [[5, 5]] * 3, "B": [[4, 4]] * 3, "C": [[3, 3]] * 3}))

    def test_total_gain_cannot_hide_a_per_task_regression(self):
        self.assertEqual("B", select_condition({"A": [[5, 5]] * 3, "B": [[6, 2]] * 3, "C": [[2, 2]] * 3}))

    def test_missing_replicates_do_not_produce_a_decision(self):
        with self.assertRaises(ValueError):
            select_condition({"A": [[1, 1]], "B": [[1, 1]] * 3, "C": [[1, 1]] * 3})


if __name__ == "__main__":
    unittest.main()
