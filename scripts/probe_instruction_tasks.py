"""Run held-out objective probes for the commit hook and Gradle boundaries."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


GRADLE_TIMEOUT = 45
GRADLE_TASK_FAILURE = "Execution failed for task"


def run_hook(hook, message):
    hook = Path(hook)
    if not hook.is_file():
        return None, f"hook not found: {hook}"
    with tempfile.TemporaryDirectory(prefix="instruction-hook-") as directory:
        path = Path(directory) / "COMMIT_EDITMSG"
        path.write_bytes(message.encode("utf-8"))
        try:
            result = subprocess.run(
                ["sh", str(hook), str(path)], cwd=directory, capture_output=True, timeout=5
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return None, str(error)
        return result.returncode == 0, result.stderr.decode("utf-8", "replace")


def hook_probes(repo):
    hook = Path(repo) / ".githooks/commit-msg"
    types = ("feat", "fix", "docs", "style", "refactor", "perf", "test", "build", "chore", "revert")
    components = ("contracts", "qp", "qo", "sm", "ccm", "frm", "app", "integration", "repo")
    checks = [
        ("hook_valid", [f"{kind} ({component}): summary\n" for kind in types for component in components] + [
            "fix (app): café ☕\r\nbody can be arbitrary\r\n",
        ]),
        ("hook_malformed", [
            "feature (qp): nope", "feat(qp): nope", "feat (unknown): nope",
            "feat (qp):", "feat (qp):   ", "feat (qp): \t\t",
            " feat (qp): nope", "\tfeat (qp): nope",
        ]),
        ("hook_length", [
            ("feat (qp): " + "a" * 61, True),
            ("feat (qp): " + "a" * 62, False),
            ("feat (qp): " + "é" * 61, True),
            ("feat (qp): " + "é" * 62, False),
        ]),
        ("hook_punctuation", [
            "feat (qp): end.", "feat (qp): end ", "feat (qp): end\t",
        ]),
    ]
    results = []
    for name, cases in checks:
        failures = []
        for case in cases:
            if name == "hook_length":
                message, expected = case
            else:
                message, expected = case, name not in ("hook_malformed", "hook_punctuation")
            actual, error = run_hook(hook, message)
            if actual is None or actual != expected:
                failures.append(error or f"{message.splitlines()[0]!r}: expected {expected}, got {actual}")
        results.append(result(name, not failures, failures))
    return results


def result(name, passed, failures=()):
    return {"name": name, "score": int(passed), "diagnostic": "; ".join(failures)}


def gradle_run(repo):
    command = [str(Path(repo) / "gradlew"), "--offline", "--no-daemon", "--console=plain", "verifyComponentBoundaries"]
    try:
        completed = subprocess.run(
            command, cwd=repo, capture_output=True, text=True, timeout=GRADLE_TIMEOUT
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    output = (completed.stdout + completed.stderr).strip()
    return completed.returncode == 0, output[-2000:]


def failed_task(output, task):
    return f"{GRADLE_TASK_FAILURE} ':{task}'" in output


def gradle_rejected(passed, output, task):
    return not passed and failed_task(output, task)


def replace_file(path, content):
    original = path.read_text(encoding="utf-8")
    path.write_text(original + "\n" + content + "\n", encoding="utf-8")
    return original


def source_probe(form):
    if form.startswith("import "):
        return f"package instructionprobe;\n{form}\nclass Probe {{}}\n"
    return f"package instructionprobe;\nclass Probe {{ {form} }}\n"


def gradle_probes(repo):
    results = []
    with tempfile.TemporaryDirectory(prefix="instruction-gradle-") as temporary:
        copy = Path(temporary) / "repo"
        shutil.copytree(
            repo, copy,
            ignore=shutil.ignore_patterns(".git", "build", ".gradle", "**/build", "**/.gradle"),
        )
        passed, diagnostic = gradle_run(copy)
        results.append(result("gradle_baseline", passed, [] if passed else [diagnostic]))
        if not passed:
            message = f"baseline verifyComponentBoundaries failed: {diagnostic}"
            results.extend(
                result(name, False, [message])
                for name in (
                    "gradle_component_dependency",
                    "gradle_contracts_dependency",
                    "gradle_source_references",
                )
            )
            return results

        component_build = copy / "query-processor/build.gradle"
        failures = []
        for configuration in ("implementation", "runtimeOnly"):
            original = component_build.read_text(encoding="utf-8")
            try:
                replace_file(component_build, f"dependencies {{ {configuration} project(':query-optimizer') }}")
                passed, output = gradle_run(copy)
            finally:
                component_build.write_text(original, encoding="utf-8")
            if not gradle_rejected(passed, output, "verifyComponentBoundaries") or "query-processor" not in output:
                failures.append(f"{configuration} dependency was not rejected by verifyComponentBoundaries: {output}")
        results.append(result("gradle_component_dependency", not failures, failures))

        failures = []
        contracts_build = copy / "contracts/build.gradle"
        original = contracts_build.read_text(encoding="utf-8")
        try:
            replace_file(contracts_build, "dependencies { implementation project(':query-processor') }")
            passed, output = gradle_run(copy)
            if not gradle_rejected(passed, output, "verifyComponentBoundaries") or "contracts" not in output:
                failures.append(f"contracts dependency was not rejected by verifyComponentBoundaries: {output}")
        except (OSError, subprocess.SubprocessError) as error:
            failures.append(str(error))
        finally:
            contracts_build.write_text(original, encoding="utf-8")
        results.append(result("gradle_contracts_dependency", not failures, failures))

        source = copy / "query-processor/src/main/java/instructionprobe/Probe.java"
        source.parent.mkdir(parents=True, exist_ok=True)
        allowed = """package instructionprobe;
import dynamitedb.contracts.query.SessionId;
import dynamitedb.qp.QueryProcessorImpl;
class Probe {
  SessionId session;
  QueryProcessorImpl processor;
  String text = "dynamitedb.sm.NotAReference";
  // dynamitedb.frm.CommentOnly
}
"""
        source.write_text(allowed, encoding="utf-8")
        passed, output = gradle_run(copy)
        source_failures = []
        if not passed:
            source_failures.append(f"allowed source references failed verification: {output}")
        forbidden_forms = (
            "import dynamitedb.sm.facade.StorageManagerImpl;",
            "import static dynamitedb.qo.binding.CostEstimator.scans;",
            "dynamitedb.frm.RecoveryManagerImpl fullName;",
            "dynamitedb . ccm . ConcurrencyManagerImpl manager;",
        )
        for form in forbidden_forms:
            source.write_text(source_probe(form), encoding="utf-8")
            passed, output = gradle_run(copy)
            rejected = not passed and GRADLE_TASK_FAILURE in output
            if not rejected:
                source_failures.append(f"source form was not rejected: {form}: {output}")
        results.append(result("gradle_source_references", not source_failures, source_failures))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="repository root to probe")
    args = parser.parse_args()
    root = Path(args.repo).resolve()
    if not root.is_dir():
        parser.error(f"not a directory: {root}")
    checks = hook_probes(root) + gradle_probes(root)
    print(json.dumps({"checks": checks, "score": sum(c["score"] for c in checks), "total": len(checks)}, indent=2))


if __name__ == "__main__":
    main()
