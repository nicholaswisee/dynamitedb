"""Build blinded code/probe/build packets from frozen instruction-ablation trials."""

import argparse
import concurrent.futures
import difflib
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/tmp/opencode/dynamitedb-ablation-v2")
EXCLUDE_DIRS = {".git", ".gradle", ".gradle-user", "build", "__pycache__", ".idea", ".kotlin", "out", "target", "node_modules", "caches"}
PROSE_SUFFIXES = {".md", ".mdc", ".txt", ".rst", ".adoc", ".mmd", ".puml", ".drawio", ".log"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def is_artifact(path):
    p = Path(path)
    parts = set(p.parts)
    return not (parts & (EXCLUDE_DIRS | {"docs", "audit"})) and p.suffix.lower() not in PROSE_SUFFIXES


def sanitized_diff(before, after, label="source"):
    diff = difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                fromfile=f"a/{label}", tofile=f"b/{label}")
    out = []
    for line in diff:
        if line.startswith(("index ", r"\ No newline")) or re.match(r"^(---|\+\+\+) .*\t", line):
            continue
        line = re.sub(r"/tmp/opencode/dynamitedb-ablation-v2/work/sample-\d+", "<trial>", line)
        line = re.sub(r"/home/[^/\s]+", "<home>", line)
        out.append(line)
    return "".join(out)


def archive_baseline(tar_path, dest):
    dest.mkdir(parents=True)
    with tarfile.open(tar_path) as tar:
        tar.extractall(dest, filter="data")


def copy_code_tree(baseline, worker, dest):
    archive_baseline(OUT / "baseline.tar", dest)
    result = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                            cwd=worker, check=True, capture_output=True)
    tracked = [x.decode() for x in result.stdout.split(b"\0") if x]
    changed = []
    for name in tracked:
        src, dst = worker / name, dest / name
        original = baseline / name
        if not is_artifact(name):
            continue
        if not src.exists():
            if dst.exists():
                dst.unlink()
                changed.append(name)
            continue
        data = src.read_bytes()
        if not original.exists() or original.read_bytes() != data:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            changed.append(name)
    return sorted(changed)


def run_logged(command, cwd, timeout, path):
    start = time.monotonic()
    try:
        p = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace", timeout=timeout)
        status, output = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        status, output = "timeout", (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    except OSError as e:
        status, output = "error", str(e)
    path.write_text(output)
    return {"command": command, "status": status, "seconds": round(time.monotonic() - start, 3),
            "output_bytes": len(output.encode()), "output_sha256": digest(output.encode()), "log": path.name}


def package_one(trial):
    sample = trial["sample"]
    worker = OUT / "work" / sample
    packet = OUT / "blind" / sample
    packet.mkdir(parents=True, exist_ok=True)
    baseline = packet / ".baseline"
    archive_baseline(OUT / "baseline.tar", baseline)
    code = packet / ".source"
    changed = copy_code_tree(baseline, worker, code)
    diff = []
    for name in changed:
        before_path, after_path = baseline / name, worker / name
        if (before_path.is_file() and b"\0" in before_path.read_bytes()) or (after_path.is_file() and b"\0" in after_path.read_bytes()):
            diff.append(f"Binary artifact changed: {name}\n")
        else:
            before = before_path.read_text(errors="replace") if before_path.is_file() else ""
            after = after_path.read_text(errors="replace") if after_path.is_file() else ""
            diff.append(sanitized_diff(before, after, name))
    (packet / "code.diff").write_text("".join(diff) or "(no eligible source changes)\n")
    tar_path = packet / "source.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tar:
        for path in sorted(code.rglob("*")):
            if (path.is_file() and is_artifact(path.relative_to(code))
                    and not any(part in EXCLUDE_DIRS for part in path.relative_to(code).parts)):
                info = tar.gettarinfo(str(path), arcname=str(path.relative_to(code)))
                info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
                with path.open("rb") as data:
                    tar.addfile(info, data)
    shutil.rmtree(baseline)
    return code, changed


def collect_one(trial, manifest):
    sample = trial["sample"]
    packet = OUT / "blind" / sample
    code, changed = package_one(trial)

    builds = {}
    for cmd, label in [
        (["./gradlew", "--offline", "--no-daemon", "--console=plain", "lint", "build"], "gradle.log"),
        (["python3", "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*.py"], "unittest.log"),
    ]:
        builds[label] = run_logged(cmd, code, 180, packet / label)
    try:
        result = subprocess.run(["python3", str(ROOT / "scripts/probe_instruction_tasks.py"), str(code)],
                                cwd=ROOT, capture_output=True, text=True, timeout=240)
        raw = result.stdout
        (packet / "probe.json").write_text(raw if raw else json.dumps({"error": result.stderr, "status": result.returncode}))
        probe_status = result.returncode
    except subprocess.TimeoutExpired:
        (packet / "probe.json").write_text(json.dumps({"error": "probe timed out after 240 seconds"}, indent=2) + "\n")
        probe_status = "timeout"
    shutil.rmtree(code)
    builds["probe"] = {"status": probe_status}
    (packet / "build-report.json").write_text(json.dumps(builds, indent=2) + "\n")
    return sample, changed, builds


def audit_raw(trial):
    raw = OUT / "raw" / trial["sample"]
    events = raw / "events.jsonl"
    sid = None
    tools, first_tokens, skill_calls, outside_outputs = [], None, [], []
    if events.exists():
        for line in events.read_text(errors="replace").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            sid = sid or event.get("sessionID") or event.get("part", {}).get("sessionID")
            part = event.get("part", {})
            if event.get("type") == "step_finish" and first_tokens is None:
                first_tokens = part.get("tokens")
            if part.get("type") == "tool":
                state = part.get("state", {})
                output = state.get("output", "")
                inp = state.get("input", {})
                if str(ROOT) in str(output) or str(ROOT) in json.dumps(state.get("metadata", {})):
                    outside_outputs.append(part.get("tool"))
                tools.append({"tool": part.get("tool"), "input": inp, "status": state.get("status"),
                              "output_bytes": len(str(output).encode()), "output_sha256": digest(str(output).encode())})
                if part.get("tool") == "skill":
                    skill_calls.append(inp)
    transcript = OUT / "raw" / f"transcript-{trial['sample']}.json.gz"
    export_status = "missing session id" if not sid else "not attempted"
    if sid:
        env = dict(os.environ)
        env.update(HOME=str(OUT / "runtime/home"), XDG_CONFIG_HOME=str(OUT / "runtime/config"),
                   XDG_STATE_HOME=str(OUT / "runtime/state"),
                   XDG_DATA_HOME=str(Path.home() / ".local/share"),
                   XDG_CACHE_HOME=str(Path.home() / ".cache"))
        p = subprocess.run(["opencode", "session", "export", "--standalone", sid], cwd=OUT,
                           env=env, capture_output=True, timeout=60)
        if p.returncode == 0:
            transcript.write_bytes(gzip.compress(p.stdout))
            export_status = f"exported {transcript.name}"
        else:
            export_status = f"export failed ({p.returncode}): {p.stderr.decode(errors='replace')[:300]}"
    paths = sorted({str(x.get("input", {}).get(k)) for x in tools if x.get("tool") in {"read", "grep", "glob"}
                    for k in ("path", "pattern") if x.get("input", {}).get(k) is not None})
    tool_names = {str(t.get("tool", "")).lower() for t in tools}
    flags = {"native_tool_location_original_root": bool(outside_outputs) or any(str(ROOT) in json.dumps(t) for t in tools),
             "skill_session_subagent_leak": bool(tool_names & {"skill", "subagent", "task", "session"})}
    return {"sample": trial["sample"], "session_export": export_status, "first_step_tokens": first_tokens,
            "loaded_skill_calls": skill_calls, "explicit_read_grep_glob_paths": paths, "tool_audit": tools, "flags": flags}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--repackage-only", action="store_true")
    args = parser.parse_args()
    manifest = json.loads((OUT / "manifest.json").read_text())
    trials = manifest["trials"]
    if args.repackage_only:
        for trial in trials:
            code, _ = package_one(trial)
            shutil.rmtree(code)
        return
    if args.audit_only:
        audit = [audit_raw(trial) for trial in trials]
        (OUT / "raw/tool-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
        return
    if (OUT / "blind/collection-report.json").exists():
        raise SystemExit("Refusing to rerun a completed collection")
    for trial in trials:
        actual = subprocess.run(["git", "rev-parse", "HEAD"], cwd=OUT / "work" / trial["sample"],
                                capture_output=True, text=True).stdout.strip()
        if actual != trial["commit"]:
            raise SystemExit(f"frozen HEAD mismatch: {trial['sample']}")
    (OUT / "blind").mkdir(exist_ok=True)
    reports = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(collect_one, trial, manifest) for trial in trials]
        for future in concurrent.futures.as_completed(futures):
            sample, changed, results = future.result()
            reports.append({"sample": sample, "changed_code_paths": changed, "runs": results})
            print(sample, flush=True)
    audit = [audit_raw(trial) for trial in trials]
    (OUT / "raw/tool-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    (OUT / "blind/collection-report.json").write_text(json.dumps(sorted(reports, key=lambda x: x["sample"]), indent=2) + "\n")
    print(f"Packets: {OUT / 'blind'}")


if __name__ == "__main__":
    main()
