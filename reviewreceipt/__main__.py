"""Command-line interface. Exit 0: report, 1: gate not met, 2: bad input."""
import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .core import InputError, check


def _console(text, stream):
    """Escape only characters unsupported by the active console encoding."""
    encoding = getattr(stream, "encoding", None)
    if encoding is not None:
        text = text.encode(encoding, errors="backslashreplace").decode(encoding)
    print(text, file=stream)


def _literal(identifier):
    if any(c in identifier for c in '>|"\\'):
        return json.dumps(identifier, ensure_ascii=False)
    return identifier


def _summary_line(report):
    counts = [f"{name}={count}" for name, count in report["summary"].items()]
    return " | ".join([*counts, f"approved_skipped={report['approved_skipped']}"])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="reviewreceipt", description="Verify denied group memberships using local snapshots.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", help="compare one offline evidence bundle")
    chk.add_argument("bundle", type=Path, help="directory containing manifest.json and three CSV files")
    chk.add_argument("--format", choices=("table", "json"), default="table")
    chk.add_argument("--summary-only", action="store_true", help="print counts without evidence or bundle details")
    chk.add_argument("--strict", action="store_true", help="exit 1 if no denials or not all denials have removal evidence")
    args = parser.parse_args(argv)
    try:
        report = check(args.bundle)
    except (InputError, OSError) as exc:
        if args.summary_only:
            error = "Cannot verify bundle (run without --summary-only for details)."
        else:
            error = f"Cannot verify bundle: {exc}"
        if args.format == "json":
            print(json.dumps({"error": error, "schema": 1}, ensure_ascii=True))
        else:
            _console(error, sys.stderr)
        return 2
    if args.format == "json":
        data = report
        if args.summary_only:
            data = {key: report[key] for key in ("schema", "scope", "summary", "approved_skipped")}
            data["summary_only"] = True
        print(json.dumps(data, indent=2, ensure_ascii=True))
    elif args.summary_only:
        print(_summary_line(report))
    else:
        m = report["manifest"]
        lines = [f"ReviewReceipt | target group: {_literal(m['target_group'])}", "Scope: group membership only"]
        for row in report["receipts"]:
            route = row["after_path"] or row["before_path"]
            if route:
                snapshot = "after" if row["after_path"] else "before"
                path = f"{snapshot}: " + " > ".join(map(_literal, route))
            else:
                path = "no observed path"
            user = _literal(row["subject_id"])
            lines.append(f"{row['status']:14} {user} | {row['reason']} | {path}")
        lines.append(_summary_line(report))
        if not report["receipts"]:
            lines.append("No Deny decisions to check.")
        _console("\n".join(lines), sys.stdout)
    bad = not report["receipts"] or report["summary"]["retained"] or report["summary"]["cannot_verify"]
    return 1 if args.strict and bad else 0


if __name__ == "__main__":
    sys.exit(main())
