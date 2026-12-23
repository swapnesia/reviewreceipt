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

    def run_cli(self):
        return subprocess.run([sys.executable, "-m", "reviewreceipt", "check", str(self.bundle)],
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
