"""Reject production Java references from one DBMS implementation to another."""

from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = {
    "contracts": "contracts",
    "query-processor": "qp",
    "query-optimizer": "qo",
    "storage-manager": "sm",
    "concurrency-manager": "ccm",
    "recovery-manager": "frm",
}
IMPLEMENTATION_REFERENCE = re.compile(
    r"\bdynamitedb\s*\.\s*(qp|qo|sm|ccm|frm|app)\s*\."
)
NON_CODE = re.compile(
    r'/\*.*?\*/|//[^\n]*|"""(?:\\.|(?!""").)*"""|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
    re.DOTALL,
)


def violations(root):
    errors = []
    for module, own_package in COMPONENTS.items():
        source_root = Path(root) / module / "src/main/java"
        if not source_root.exists():
            continue
        for source in source_root.rglob("*.java"):
            code = NON_CODE.sub(" ", source.read_text(encoding="utf-8"))
            for match in IMPLEMENTATION_REFERENCE.finditer(code):
                package = match.group(1)
                if package != own_package:
                    errors.append(
                        f"{source}: implementation reference to dynamitedb.{package}"
                    )
    return errors


def main():
    errors = violations(ROOT)
    if errors:
        print("Component boundary violations:", file=sys.stderr)
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Component boundaries verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
