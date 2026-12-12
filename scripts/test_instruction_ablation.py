"""Small self-checks for frozen experimental inputs; no model calls."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from instruction_ablation import PLAN, baseline_text, digest, inventory, nontext_tree


class AblationTests(unittest.TestCase):
    def test_baseline_prose_does_not_drift_with_the_working_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            (root / "README.md").write_text("original\n", newline="\n")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "core.hooksPath=/dev/null", "commit", "-qm", "fixture"], cwd=root, check=True,
            )
            (root / "README.md").write_text("later edit\n")
            (root / "AGENTS.md").write_text("new guidance\n")
            self.assertEqual({"README.md": b"original\n"}, baseline_text(root, "HEAD"))

    def test_preregistered_rule_and_replication_are_explicit(self):
        plan = json.loads(PLAN.read_text())
        self.assertEqual(3, plan["replicates_per_condition"])
        self.assertEqual({"A", "B", "C"}, set(plan["conditions"]))
        self.assertEqual(2, len(plan["tasks"]))
        self.assertIn("at least 2", plan["prune_rule"])
        self.assertIn("NO empirical", plan["prune_rule"])

    def test_inventory_includes_ignored_hidden_text_and_hash_excludes_only_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            (root / ".gitignore").write_text(".reports/\n")
            (root / ".reports").mkdir()
            (root / ".reports/local.md").write_text("local report\n", newline="\n")
            (root / "AGENTS.md").write_text("guidance\n", newline="\n")
            (root / "build.gradle").write_text("code\n")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            rows = {row["path"]: row for row in inventory(root)}
            self.assertTrue(rows[".reports/local.md"]["ignored"])
            self.assertEqual(13, rows[".reports/local.md"]["bytes"])
            self.assertEqual(digest(b"guidance\n"), rows["AGENTS.md"]["sha256"])
            before = nontext_tree(root, {"AGENTS.md"})
            (root / "AGENTS.md").write_text("different guidance\n")
            self.assertEqual(before, nontext_tree(root, {"AGENTS.md"}))
            (root / "build.gradle").write_text("different code\n")
            self.assertNotEqual(before, nontext_tree(root, {"AGENTS.md"}))


if __name__ == "__main__":
    unittest.main()
