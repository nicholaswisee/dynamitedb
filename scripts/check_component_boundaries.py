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
    r'/\*.*?\*/|//[^\r\n]*|"""(?:\\.|(?!""").)*"""|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
    re.DOTALL,
)
UNICODE_ESCAPE = re.compile(r"\\u+([0-9a-fA-F]{4})")


def translate_unicode_escapes(source):
    # Java translates eligible escapes before recognizing comments and tokens.
    result, index, backslashes, escaped = [], 0, 0, False
    while index < len(source):
        char = source[index]
        match = UNICODE_ESCAPE.match(source, index) if char == "\\" and (escaped or backslashes % 2 == 0) else None
        if match:
            char = chr(int(match.group(1), 16))
            index = match.end()
        else:
            index += 1
        result.append(char)
        backslashes = backslashes + 1 if char == "\\" else 0
        escaped = match is not None
    return "".join(result)


def violations(root):
    errors = []
    for module, own_package in COMPONENTS.items():
        source_root = Path(root) / module / "src/main/java"
        if not source_root.exists():
            continue
        for source in source_root.rglob("*.java"):
            code = NON_CODE.sub(" ", translate_unicode_escapes(source.read_text(encoding="utf-8")))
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
