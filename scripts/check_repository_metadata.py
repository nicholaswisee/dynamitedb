"""Check tracked-file hygiene and the initial shared-contract ownership ledger."""

from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ROLE = re.compile(r"(?:QP|QO|SM|CCM|FRM)[1-5]|UNASSIGNED")


def ownership_errors(root):
    base = root / "contracts/src/main/java/dynamitedb/contracts"
    types = {p.relative_to(base).as_posix() for p in base.rglob("*.java")}
    seen = set()
    errors = []
    for line in (root / "contracts/owners.tsv").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 2 or parts[0] not in types or not ROLE.fullmatch(parts[-1]):
            errors.append(f"Invalid ownership row: {line}")
            continue
        if parts[0] in seen:
            errors.append(f"Duplicate ownership: {parts[0]}")
        seen.add(parts[0])
    errors.extend(f"Missing ownership entry: {name}" for name in sorted(types - seen))
    return errors


def hygiene_errors(paths):
    errors = []
    for name in paths:
        path = Path(name)
        if (
            any(part in {"build", ".gradle", ".idea", ".vscode", "__pycache__"} for part in path.parts)
            or name.startswith(("data/", "app/data/"))
            or path.suffix in {".class", ".pyc", ".iml", ".pem", ".key"}
            or path.name in {".env", "id_rsa", "id_ed25519"}
            or (path.name.startswith(".env.") and path.name != ".env.example")
        ):
            errors.append(f"Local/generated/sensitive file is tracked: {name}")
    return errors


def main():
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    errors = ownership_errors(ROOT) + hygiene_errors(filter(None, paths))
    if errors:
        print("\n".join(errors), file=sys.stderr)
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
