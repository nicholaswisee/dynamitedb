"""Exercise configured Gradle dependencies, not their source spelling."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DependencyGraphTests(unittest.TestCase):
    def test_aliases_named_paths_and_runtime_back_edges_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="component-graph-") as directory:
            fixture = Path(directory)
            for name in ("build.gradle", "settings.gradle", "scripts/check_component_boundaries.py"):
                target = fixture / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, target)
            modules = ("contracts", "query-processor", "query-optimizer", "storage-manager",
                       "concurrency-manager", "recovery-manager", "app", "integration-tests")
            for module in modules:
                (fixture / module).mkdir()

            def verify():
                return subprocess.run(
                    [str(ROOT / ("gradlew.bat" if os.name == "nt" else "gradlew")), "--offline", "--no-daemon", "--console=plain",
                     "-p", str(fixture), "verifyComponentBoundaries"],
                    capture_output=True, text=True, timeout=60,
                )

            baseline = verify()
            self.assertEqual(0, baseline.returncode, baseline.stdout + baseline.stderr)
            for module, declaration in [
                ("query-processor", "def sibling = project(':query-optimizer')\ndependencies { implementation sibling }"),
                ("query-processor", "dependencies { runtimeOnly project(path: ':query-optimizer') }"),
                ("contracts", "dependencies { implementation project(path: ':query-processor') }"),
            ]:
                with self.subTest(module=module, declaration=declaration):
                    build = fixture / module / "build.gradle"
                    build.write_text(declaration + "\n")
                    try:
                        result = verify()
                    finally:
                        build.unlink()
                    self.assertNotEqual(0, result.returncode)
                    self.assertIn("non-contract project dependencies", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
