import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


BASE = Path(__file__).resolve().parents[1]


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bundle = Path(tmp.name) / "example"
        shutil.copytree(BASE / "examples/demo", self.bundle)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "reviewreceipt", "check", str(self.bundle), *args],
                              capture_output=True, text=True)

    def time(self, suffix):
        p = self.bundle / "manifest.json"
        meta = json.loads(p.read_text())
        meta["after_at"] = "2026-03-11T09:00:00" + suffix
        p.write_text(json.dumps(meta))

    def test_reject_offset_components_instead_of_normalizing(self):
        for offset in ("+04:75", "-03:00:70", "+0475", "+12:65:04", "+24:00"):
            with self.subTest(offset=offset):
                self.time(offset)
                r = self.run_cli()
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
                self.assertIn("after_at", r.stderr)

    def test_valid_offset_forms_preserved(self):
        for offset in ("Z", "+04:30", "-03:25:15", "+0430"):
            with self.subTest(offset=offset):
                self.time(offset)
                r = self.run_cli()
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("removed=1", r.stdout)

    def test_compact_offsets_match_their_extended_spellings(self):
        for compact, extended in (
            ("+0430", "+04:30"), ("-032515", "-03:25:15"), ("+0000", "+00:00"),
        ):
            with self.subTest(compact=compact):
                self.time(compact)
                actual = self.run_cli()
                self.time(extended)
                canonical = self.run_cli()
                self.assertEqual(actual.returncode, 0, actual.stderr)
                self.assertEqual(canonical.returncode, 0, canonical.stderr)
                self.assertEqual(actual.stdout, canonical.stdout)

    def test_row_errors_identify_column_without_field_values(self):
        for row, cue in (("finance-read,secret-id", "column 3 (decision): missing"),
                         ("finance-read, secret-id,Deny", "column 2 (subject_id): invalid"),
                         ("finance-read,user-01,Deny,secret-id", "column 4")):
            with self.subTest(cue=cue):
                (self.bundle / "decisions.csv").write_text("target_group,subject_id,decision\n" + row + "\n")
                r = self.run_cli()
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
                self.assertIn("decisions.csv:2:", r.stderr)
                self.assertIn(cue, r.stderr)
                self.assertNotIn("secret-id", r.stderr)

    def test_csv_header_diagnostics_do_not_echo_unknown_input(self):
        for header, expected in (
            ("", "missing CSV header: expected target_group,subject_id,decision"),
            ("decision,subject_id\n", "missing required columns: target_group"),
            ("subject_id,target_group,target_group\n", "column 3 repeats target_group; missing required columns: decision"),
            ("target_group,private-header,decision\n", "unexpected header at column 2; missing required columns: subject_id"),
            ("subject_id,target_group,decision,private-header\n", "unexpected header at column 4"),
        ):
            with self.subTest(header=header):
                (self.bundle / "decisions.csv").write_text(header)
                run = self.run_cli()
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                self.assertIn("decisions.csv: " + expected, run.stderr)
                self.assertNotIn("private-header", run.stderr)

    def test_header_only_reordered_columns_are_still_valid(self):
        (self.bundle / "decisions.csv").write_text("decision,subject_id,target_group\n")
        run = self.run_cli()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("No Deny decisions", run.stdout)

    def test_header_errors_preserve_json_and_summary_redaction(self):
        (self.bundle / "before.csv").write_text("member_type,private-header,member_type\n")
        full = self.run_cli("--format", "json", "--strict")
        self.assertEqual(full.returncode, 2)
        self.assertEqual(full.stderr, "")
        self.assertEqual(json.loads(full.stdout), {
            "schema": 1,
            "error": "Cannot verify bundle: before.csv: unexpected header at column 2; "
                     "missing required columns: target_group, parent_id, member_id",
        })
        message = "Cannot verify bundle (run without --summary-only for details)."
        for form in ("table", "json"):
            with self.subTest(form=form):
                run = self.run_cli("--summary-only", "--format", form, "--strict")
                self.assertEqual(run.returncode, 2)
                if form == "json":
                    self.assertEqual(run.stderr, "")
                    self.assertEqual(json.loads(run.stdout), {"schema": 1, "error": message})
                else:
                    self.assertEqual(run.stdout, "")
                    self.assertEqual(run.stderr, message + "\n")
