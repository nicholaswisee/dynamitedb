"""Self-tests for the held-out commit-hook probes (no Gradle required)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from scripts.probe_instruction_tasks import gradle_probes, hook_probes, run_hook, source_probe
except ModuleNotFoundError:
    from probe_instruction_tasks import gradle_probes, hook_probes, run_hook, source_probe


class InstructionProbeTests(unittest.TestCase):
    def test_import_probes_are_outside_the_class_and_fields_are_inside(self):
        code = source_probe("import static java.lang.Math.abs;")
        self.assertLess(code.index("import "), code.index("class Probe"))
        code = source_probe("java.lang.String value;")
        self.assertGreater(code.index("java.lang.String"), code.index("class Probe {"))

    def test_hook_probe_expected_baseline_scores(self):
        with tempfile.TemporaryDirectory(prefix="instruction-probe-baseline-") as directory:
            hook = Path(directory) / ".githooks/commit-msg"
            hook.parent.mkdir()
            hook.write_text(
                "#!/bin/sh\n"
                "subject=$(head -n 1 \"$1\" | tr -d '\\r')\n"
                "printf '%s\\n' \"$subject\" | grep -Eq '^(feat|fix|docs|style|refactor|perf|test|build|chore|revert) \\((contracts|qp|qo|sm|ccm|frm|app|integration|repo)\\): [^[:space:]].*$'\n",
                encoding="utf-8",
            )
            hook.chmod(0o755)
            self.assertEqual([1, 1, 0, 0], [check["score"] for check in hook_probes(directory)])

    def test_missing_hook_scores_fail_with_diagnostics(self):
        with tempfile.TemporaryDirectory(prefix="instruction-probe-missing-") as directory:
            checks = hook_probes(directory)
            self.assertEqual([0, 0, 0, 0], [check["score"] for check in checks])
            self.assertTrue(all(check["diagnostic"] for check in checks))

    def test_hook_runner_reports_missing_executable(self):
        accepted, diagnostic = run_hook(Path("/missing/commit-msg"), "feat (qp): ok\n")
        self.assertIsNone(accepted)
        self.assertTrue(diagnostic)

    def test_hook_runner_reports_exit_status(self):
        with tempfile.TemporaryDirectory(prefix="instruction-probe-test-") as directory:
            hook = Path(directory) / "hook"
            hook.write_text("#!/bin/sh\n[ \"$(head -n 1 \"$1\")\" = accepted ]\n", encoding="utf-8")
            hook.chmod(0o755)
            self.assertEqual((True, ""), run_hook(hook, "accepted\n"))
            accepted, _ = run_hook(hook, "rejected\n")
            self.assertFalse(accepted)

    def test_gradle_failures_do_not_score_negative_probes(self):
        for diagnostic in (
            "Task 'verifyComponentBoundaries' not found",
            "timed out after 45 seconds",
            "Could not configure root project",
        ):
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as directory:
                with patch("scripts.probe_instruction_tasks.gradle_run", return_value=(False, diagnostic)):
                    checks = gradle_probes(Path(directory))
                self.assertEqual([0, 0, 0, 0], [check["score"] for check in checks])


if __name__ == "__main__":
    unittest.main()
