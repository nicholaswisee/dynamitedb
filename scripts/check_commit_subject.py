"""Validate commit subjects and PR titles with the same rule."""

import argparse
from pathlib import Path
import re


SUBJECT = re.compile(
    r"(feat|fix|docs|style|refactor|perf|test|build|chore|revert) "
    r"\((contracts|qp|qo|sm|ccm|frm|app|integration|repo)\): \S(?:.*\S)?"
)


def valid_subject(subject):
    return len(subject) <= 72 and not subject.endswith(".") and SUBJECT.fullmatch(subject) is not None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("message_file", nargs="?")
    parser.add_argument("--subject")
    args = parser.parse_args()
    if args.subject is None and args.message_file is None:
        parser.error("provide a message file or --subject")
    try:
        if args.subject is not None:
            subject = args.subject
        else:
            with Path(args.message_file).open("rb") as message:
                subject = message.readline().removesuffix(b"\n").removesuffix(b"\r").decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        parser.exit(1, f"Cannot read UTF-8 commit subject: {error}\n")
    if not valid_subject(subject):
        parser.exit(1, "Use <type> (<component>): <description>; max 72 characters, no trailing period or whitespace\n")


if __name__ == "__main__":
    main()
