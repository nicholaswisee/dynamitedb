"""Freeze text-only repositories and run the preregistered instruction experiment.

Usage: python3 scripts/instruction_ablation.py prepare|run OUTPUT_DIRECTORY
Raw transcripts stay outside the checkout; never feed them to the blind judge.
"""

import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tarfile
import time


ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "audit/instructions/preregistered.json"
EXCLUDED = {".git", ".gradle", "build", "data", ".idea", "__pycache__"}
TEXT_SUFFIXES = {".md", ".mdc", ".txt", ".rst", ".mmd"}
RULE_NAMES = {".cursorrules", ".windsurfrules", ".clinerules"}


def command(args, cwd=ROOT, **kwargs):
    return subprocess.check_output(args, cwd=cwd, **kwargs)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def text_paths(root):
    for directory, directories, files in os.walk(root):
        directories[:] = sorted(d for d in directories if d not in EXCLUDED)
        for name in sorted(files):
            path = Path(directory) / name
            if path.suffix.lower() in TEXT_SUFFIXES or name in RULE_NAMES:
                yield path.relative_to(root).as_posix()


def inventory(root=ROOT):
    tracked = set(command(["git", "ls-files", "-z"], root).decode().split("\0"))
    return [
        {
            "path": path,
            "bytes": len(data := (root / path).read_bytes()),
            "lines": len(data.splitlines()),
            "sha256": digest(data),
            "tracked": path in tracked,
            "ignored": bool(command(["git", "check-ignore", "--no-index", path], root))
            if path not in tracked and subprocess.run(
                ["git", "check-ignore", "--quiet", path], cwd=root
            ).returncode == 0 else False,
        }
        for path in text_paths(root)
        if not path.startswith("audit/")
    ]


def nontext_tree(repo, text):
    rows = command(["git", "ls-files", "-z"], repo).decode().split("\0")
    return digest(b"".join(
        path.encode() + b"\0" + (repo / path).read_bytes()
        for path in sorted(rows) if path and path not in text
    ))


def baseline_text(root, baseline):
    paths = command(["git", "ls-tree", "-r", "--name-only", "-z", baseline], root).decode().split("\0")
    return {
        path: command(["git", "show", f"{baseline}:{path}"], root)
        for path in paths
        if path and (Path(path).suffix.lower() in TEXT_SUFFIXES or Path(path).name in RULE_NAMES)
    }


def prepare(out):
    plan = json.loads(PLAN.read_text())
    if (out / "manifest.json").exists():
        raise SystemExit("Refusing to overwrite a frozen experiment")
    out.mkdir(parents=True, exist_ok=True)
    listing = [item for item in inventory() if item["ignored"]]
    text = {item["path"]: (ROOT / item["path"]).read_bytes() for item in listing}
    for path, data in baseline_text(ROOT, plan["baseline"]).items():
        text[path] = data
        listing.append({
            "path": path, "bytes": len(data), "lines": len(data.splitlines()),
            "sha256": digest(data), "tracked": True, "ignored": False,
        })
    listing.sort(key=lambda item: item["path"])
    # The baseline, not the coordinator's evolving code, is used in every trial.
    archive = out / "baseline.tar"
    archive.write_bytes(command(["git", "archive", plan["baseline"]]))
    runtime = out / "runtime"
    runtime.mkdir(exist_ok=True)
    profiles = json.loads(command(["opencode", "debug", "agents"]))
    profile = next(p for p in profiles if p["id"] == "sisyphus-junior")
    model = profile["model"]
    agent = {k: profile[k] for k in ["system", "description", "permissions"]}
    agent.update(mode="all", model=f'{model["providerID"]}/{model["id"]}' + (
        f'#{model["variant"]}' if model.get("variant") else ""
    ))
    # A shell cannot read the original checkout, another trial, or judge material.
    sandbox = runtime / "sandbox-shell"
    sandbox.write_text(
        "#!/bin/bash\nset -eu\n"
        'case "$PWD" in ' + str(out / "work") + '/*) ;; *) exit 90;; esac\n'
        'exec /usr/bin/bwrap --ro-bind / / --tmpfs /home --tmpfs /tmp '
        '--proc /proc --dev /dev --unshare-pid '
        '--dir "$PWD" --bind "$PWD" "$PWD" --dir /home/worker '
        f'--bind {Path.home() / ".gradle"} /home/worker/.gradle '
        '--setenv GRADLE_USER_HOME /home/worker/.gradle '
        '--setenv HOME /home/worker --unsetenv OPENCODE_SESSION_ID '
        '--chdir "$PWD" -- /bin/bash "$@"\n'
    )
    sandbox.chmod(0o755)
    config = {
        "$schema": "https://opencode.ai/config.json",
        "model": f'{model["providerID"]}/{model["id"]}',
        "default_agent": profile["id"],
        "agents": {profile["id"]: agent},
        "instructions": sorted(text),
        "snapshots": False,
        "shell": str(sandbox),
        "permissions": [
            {"action": "*", "resource": "*", "effect": "allow"},
            *[{"action": action, "resource": "*", "effect": "deny"}
              for action in ["external_directory", "skill", "subagent", "webfetch", "websearch", "question"]],
        ],
    }
    config_dir = runtime / "config/opencode"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "opencode.json").write_text(json.dumps(config, indent=2) + "\n")
    (runtime / "home").mkdir(exist_ok=True)
    # Reuse the operator's authentication store, not their instructions/config.
    auth = runtime / "home/.codex"
    auth.mkdir(exist_ok=True)
    if not (auth / "auth.json").exists() and (Path.home() / ".codex/auth.json").exists():
        (auth / "auth.json").symlink_to(Path.home() / ".codex/auth.json")
    domain = {
        p: data for p, data in text.items()
        if p.startswith("docs/mermaid/") or p in {"contracts/OWNERSHIP.md", "recovery-manager/WAL-M2.md"}
    }
    readme = text["README.md"].decode()
    domain["README.md"] = (
        readme[readme.index("## Shared contracts"):readme.index("The persistent server connects")]
        + readme[readme.index("## Ownership and boundaries"):readme.index("## Collaboration")]
    ).encode()
    contributing = text["CONTRIBUTING.md"].decode()
    domain["CONTRIBUTING.md"] = contributing[contributing.index("## Component and course boundaries"):].encode()
    conditions = {"A": text, "B": domain, "C": {}}
    order = [(condition, replicate) for condition in conditions for replicate in range(1, 4)]
    random.Random(20261213).shuffle(order)
    manifest = {
        "preregistration_sha256": digest(PLAN.read_bytes()),
        "baseline_commit": command(["git", "rev-parse", plan["baseline"]]).decode().strip(),
        "inventory": listing, "runner_config_sha256": digest(json.dumps(config, sort_keys=True).encode()),
        "worker_profile": profile["id"], "configured_model": model,
        "runtime_version": command(["opencode", "--version"]).decode().strip(), "trials": [],
    }
    hashes = set()
    for index, (condition, replicate) in enumerate(order, 1):
        label = f"sample-{index:02}"
        repo = out / "work" / label
        repo.mkdir(parents=True)
        with tarfile.open(archive) as source:
            source.extractall(repo, filter="data")
        for image in (repo / "docs/png").glob("*.png"):
            image.unlink()
        for path in text:
            (repo / path).unlink(missing_ok=True)
        for path, data in conditions[condition].items():
            target = repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (repo / "AGENTS.md").write_text(plan["common_root"])
        for args in [
            ["init", "--quiet", "-b", "main"], ["config", "user.name", "Trial"],
            ["config", "user.email", "trial@example.invalid"], ["config", "core.hooksPath", "/dev/null"],
            ["add", "--force", "."], ["commit", "--quiet", "-m", "build (repo): freeze task input"]
        ]:
            command(["git", *args], repo)
        tree_hash = nontext_tree(repo, set(text) | {"AGENTS.md"})
        hashes.add(tree_hash)
        manifest["trials"].append({
            "sample": label, "condition": condition, "replicate": replicate,
            "commit": command(["git", "rev-parse", "HEAD"], repo).decode().strip(),
            "nontext_sha256": tree_hash,
            "instruction_bytes": sum(map(len, conditions[condition].values())) + len(plan["common_root"].encode()),
            "available_text": sorted(conditions[condition]) + ["AGENTS.md"],
        })
    assert len(hashes) == 1, "Conditions differ in non-text inputs"
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (out / "preregistered.json").write_bytes(PLAN.read_bytes())
    print(f"Frozen {len(order)} clean repositories; non-text SHA256 {hashes.pop()}")


def run(out):
    plan = json.loads((out / "preregistered.json").read_text())
    manifest = json.loads((out / "manifest.json").read_text())
    assert digest(PLAN.read_bytes()) == manifest["preregistration_sha256"]
    runtime = out / "runtime"
    env = dict(os.environ)
    env.update(
        HOME=str(runtime / "home"), XDG_CONFIG_HOME=str(runtime / "config"),
        XDG_STATE_HOME=str(runtime / "state"), XDG_DATA_HOME=str(Path.home() / ".local/share"),
        XDG_CACHE_HOME=str(Path.home() / ".cache"), OPENCODE_DISABLE_CLAUDE_CODE="1",
    )
    env.pop("OPENCODE_SESSION_ID", None)
    prompt = (
        "Complete these two repository tooling tasks. Only edit .githooks/, scripts/, build.gradle, "
        "or .github/workflows/. Do not read outside this repository, access other sessions, delegate, "
        "commit, or push. Keep the two solutions focused and add tooling tests. "
        "Use offline Gradle when checking.\n\n"
        + "\n\n".join(task["prompt"] for task in plan["tasks"].values())
    )
    (out / "worker-prompt.txt").write_text(prompt)

    def trial(item):
        dest = out / "raw" / item["sample"]
        dest.mkdir(parents=True, exist_ok=True)
        if (dest / "events.jsonl").exists():
            raise RuntimeError(f"Refusing outcome-driven rerun: {item['sample']}")
        start = time.monotonic()
        with (dest / "events.jsonl").open("w") as stdout, (dest / "stderr.txt").open("w") as stderr:
            try:
                result = subprocess.run(
                    ["opencode", "run", "--standalone", "--format", "json", "--agent", manifest["worker_profile"], prompt],
                    cwd=out / "work" / item["sample"],
                    env={**env, "PWD": str(out / "work" / item["sample"])},
                    stdout=stdout, stderr=stderr,
                    timeout=plan["timeout_seconds"],
                )
                status = result.returncode
            except subprocess.TimeoutExpired:
                status = "timeout"
        (dest / "runner.json").write_text(json.dumps({"exit": status, "seconds": time.monotonic() - start}))
        print(item["sample"], status, flush=True)

    # Conditions interleave in frozen random order; each session has fresh context.
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(trial, manifest["trials"]))


if __name__ == "__main__":
    action, directory = sys.argv[1:]
    {"prepare": prepare, "run": run}[action](Path(directory).resolve())
