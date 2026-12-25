import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo"


class BatchCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.clean = self.bundle("private-clean", ["finance-read,user-01,Deny"])
        self.unresolved = self.bundle("private-open")
        self.empty = self.bundle("private-zero", ["finance-read,user-04,Approve"])

    def bundle(self, name, rows=None):
        path = self.root / name
        shutil.copytree(DEMO, path)
        if rows is not None:
            (path / "decisions.csv").write_text("target_group,subject_id,decision\n" +
                                                 "\n".join(rows) + "\n", encoding="utf-8")
        return path

    def run_batch(self, *args):
        return subprocess.run([sys.executable, "-m", "reviewreceipt", "batch", *map(str, args)],
                              text=True, capture_output=True)

    def test_order_counts_and_scope_without_private_identifiers(self):
        run = self.run_batch(self.clean, self.unresolved, "--format", "json")
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["scope"], "group_membership_only")
        self.assertEqual(result["schema"], 1)
        self.assertEqual(result["totals"], {"removed": 2, "retained": 1, "cannot_verify": 1, "approved_skipped": 1})
        self.assertEqual([(b["position"], b["gate_met"]) for b in result["bundles"]], [(1, True), (2, False)])
        self.assertEqual(result["bundles"][0]["counts"], {"removed": 1, "retained": 0, "cannot_verify": 0, "approved_skipped": 0})
        for private in ("private-", "finance-read", "user-0", "shift-b", "2026-"):
            self.assertNotIn(private, run.stdout + run.stderr)

    def test_no_denial_in_one_bundle_fails_even_if_another_is_clean(self):
        run = self.run_batch("--strict", self.clean, self.empty)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("Bundle 1: met", run.stdout)
        self.assertIn("Bundle 2: not met", run.stdout)
        self.assertIn("Totals: removed=1 | retained=0 | cannot_verify=0 | approved_skipped=1", run.stdout)
        self.assertNotIn("private-", run.stdout)

    def test_unresolved_fails_strict_but_all_clean_succeeds(self):
        self.assertEqual(self.run_batch(self.unresolved, "--strict").returncode, 1)
        self.assertEqual(self.run_batch(self.clean, "--strict").returncode, 0)

    def test_late_bad_input_invalidates_whole_batch_without_leaking(self):
        secret = "unknown-private-header"
        (self.unresolved / "decisions.csv").write_text(secret + "\n", encoding="utf-8")
        for fmt in ("table", "json"):
            with self.subTest(fmt=fmt):
                run = self.run_batch(self.empty, self.unresolved, "--strict", "--format", fmt)
                self.assertEqual(run.returncode, 2)
                if fmt == "json":
                    data = json.loads(run.stdout)
                    self.assertEqual(data["position"], 2)
                    self.assertNotIn("bundles", data)
                    self.assertNotIn("totals", data)
                    self.assertEqual(run.stderr, "")
                else:
                    self.assertEqual(run.stdout, "")
                    self.assertIn("Bundle 2", run.stderr)
                self.assertNotIn("private-", run.stdout + run.stderr)

    def test_duplicate_directory_rejected_but_overlapping_subjects_count_independently(self):
        duplicate = self.clean / ".." / self.clean.name
        run = self.run_batch(self.clean, duplicate, "--format", "json")
        self.assertEqual(run.returncode, 2)
        self.assertIn("already", json.loads(run.stdout)["error"])
        self.assertNotIn("private-", run.stdout)
        other = self.bundle("second-copy", ["finance-read,user-01,Deny"])
        result = self.run_batch(self.clean, other, "--format", "json")
        self.assertEqual(json.loads(result.stdout)["totals"]["removed"], 2)

    def test_missing_bundle_is_private_and_requires_one_or_more_arguments(self):
        run = self.run_batch(self.root / "private-missing", "--format", "json")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["position"], 1)
        self.assertNotIn("private-", run.stdout + run.stderr)
        self.assertEqual(self.run_batch().returncode, 2)
