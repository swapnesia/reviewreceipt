"""Command-line interface. Exit 0: report, 1: gate not met, 2: bad input."""
import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .batch import BatchError, check_many, gate_met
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
    return _counts_line({**report["summary"], "approved_skipped": report["approved_skipped"]})


def _counts_line(counts):
    return " | ".join(f"{name}={count}" for name, count in counts.items())


def _batch_command(args):
    try:
        batch = check_many(args.bundles)
    except BatchError as exc:
        if args.format == "json":
            print(json.dumps({"schema": 1, "position": exc.position, "error": str(exc)}))
        else:
            print(f"Bundle {exc.position}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(batch, indent=2))
    else:
        for row in batch["bundles"]:
            state = "met" if row["gate_met"] else "not met"
            print(f"Bundle {row['position']}: {state} | " + _counts_line(row["counts"]))
        print("Totals: " + _counts_line(batch["totals"]))
    return int(args.strict and not all(row["gate_met"] for row in batch["bundles"]))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="reviewreceipt", description="Verify denied group memberships using local snapshots.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", help="compare one offline evidence bundle")
    chk.add_argument("bundle", type=Path, help="directory containing manifest.json and three CSV files")
    chk.add_argument("--format", choices=("table", "json"), default="table")
    chk.add_argument("--summary-only", action="store_true", help="print counts without evidence or bundle details")
    chk.add_argument("--strict", action="store_true", help="exit 1 if no denials or not all denials have removal evidence")
    batch = sub.add_parser("batch", help="check several local bundles independently; print counts only")
    batch.add_argument("bundles", type=Path, nargs="+", help="one or more evidence directories, in report order")
    batch.add_argument("--format", choices=("table", "json"), default="table")
    batch.add_argument("--strict", action="store_true", help="require every bundle to meet its strict gate")
    args = parser.parse_args(argv)
    if args.command == "batch":
        return _batch_command(args)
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
    return int(args.strict and not gate_met(report["summary"]))


if __name__ == "__main__":
    sys.exit(main())
