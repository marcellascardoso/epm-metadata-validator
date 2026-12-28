from __future__ import annotations

import argparse
import json
import sys

from .validator import run


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="epm-validate", description="Validate dimension metadata CSV files before import")
    p.add_argument("file", help="metadata CSV (columns: Member, Parent, Alias, Data Storage, Account Type)")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.add_argument("--strict", action="store_true", help="treat warnings as failures")
    args = p.parse_args(argv)

    try:
        report = run(args.file)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(
            {"members": report.members, "errors": report.errors, "warnings": report.warnings,
             "issues": [i.__dict__ for i in report.issues]}, indent=2, ensure_ascii=False))
    else:
        for issue in report.issues:
            print(issue)
        print(f"\n{report.members} members checked: {report.errors} error(s), {report.warnings} warning(s)")
        print("RESULT: PASS" if report.ok and not (args.strict and report.warnings) else "RESULT: FAIL")

    return 0 if report.ok and not (args.strict and report.warnings) else 1


if __name__ == "__main__":
    raise SystemExit(main())
