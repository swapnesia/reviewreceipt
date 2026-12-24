"""Acceptance checks against the CLI, plus input and graph edge cases."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from reviewreceipt.core import InputError, check

ROOT = Path(__file__).resolve().parents[1]


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "bundle"
        shutil.copytree(ROOT / "examples/demo", self.root)

    def cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, "-m", "reviewreceipt", "check", str(self.root), *args],
            cwd=ROOT, capture_output=True, text=True, check=False, env=env)

    def meta(self, **patch):
        path = self.root / "manifest.json"
        meta = json.loads(path.read_text())
        path.write_text(json.dumps({**meta, **patch}))

    def write(self, filename, data):
        (self.root / filename).write_text(data)

    def append(self, filename, data):
        with (self.root / filename).open("a") as stream:
            stream.write(data + "\n")

    def rows(self):
        return {r["subject_id"]: r for r in check(self.root)["receipts"]}

    def test_expected_json_and_human_quickstart(self):
        got = self.cli("--format", "json")
        self.assertEqual(got.returncode, 0)
        self.assertEqual(json.loads(got.stdout), json.loads((ROOT / "examples/expected.json").read_text()))
        run = self.cli()
        self.assertEqual(run.returncode, 0)
        self.assertIn("removed=1 | retained=1 | cannot_verify=1", run.stdout)

    def test_summary_only_omits_evidence_but_preserves_counts_and_strict_exit(self):
        full = self.cli("--strict", "--format", "json")
        report = json.loads(full.stdout)
        for form in ("table", "json"):
            with self.subTest(form=form):
                run = self.cli("--strict", "--summary-only", "--format", form)
                self.assertEqual(run.returncode, 1)
                self.assertEqual(run.returncode, full.returncode)
                self.assertEqual(run.stderr, "")
                if form == "json":
                    self.assertEqual(json.loads(run.stdout), {
                        "schema": 1, "scope": "group_membership_only",
                        "summary_only": True, "summary": report["summary"],
                        "approved_skipped": report["approved_skipped"],
                    })
                else:
                    self.assertEqual(run.stdout.splitlines(), [
                        "removed=1 | retained=1 | cannot_verify=1 | approved_skipped=1",
                    ])
        self.write("decisions.csv", "target_group,subject_id,decision\nfinance-read,user-01,Deny\n")
        self.assertEqual(self.cli("--strict", "--summary-only").returncode, 0)
        self.write("decisions.csv", "target_group,subject_id,decision\n")
        self.assertEqual(self.cli("--strict", "--summary-only").returncode, 1)

    def test_summary_only_bad_bundle_does_not_echo_paths_or_manifest_keys(self):
        secret = "private-duplicate-key"
        self.write("manifest.json", '{"' + secret + '":1,"' + secret + '":2}')
        self.assertIn(secret, self.cli().stderr)
        for form in ("table", "json"):
            with self.subTest(form=form):
                run = self.cli("--summary-only", "--format", form)
                self.assertEqual(run.returncode, 2)
                out = run.stdout + run.stderr
                self.assertNotIn(secret, out)
                self.assertIn("run without --summary-only", out)
                self.assertNotIn("removed=", out)
                if form == "json":
                    self.assertEqual(set(json.loads(run.stdout)), {"error", "schema"})
        with tempfile.TemporaryDirectory(prefix="reviewreceipt-private-") as temp:
            missing = Path(temp) / "bundle"
            cmd = [sys.executable, "-m", "reviewreceipt", "check", str(missing)]
            full = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(full.returncode, 2)
            self.assertIn(Path(temp).name, full.stderr)
            self.assertIn("manifest.json", full.stderr)

            summary = subprocess.run(cmd + ["--summary-only"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(summary.returncode, 2)
            self.assertEqual(summary.stdout, "")
            self.assertEqual(summary.stderr, "Cannot verify bundle (run without --summary-only for details).\n")

    def test_nested_retained_even_after_direct_edge_disappears(self):
        row = self.rows()["user-02"]
        self.assertEqual(row["before_path"], ["finance-read", "user-02"])
        self.assertEqual(row["after_path"], ["finance-read", "shift-b", "user-02"])

    def test_incomplete_after_never_proves_removal(self):
        self.meta(after_complete=False)
        rows = self.rows()
        self.assertEqual(rows["user-01"]["status"], "cannot_verify")
        self.assertEqual(rows["user-02"]["status"], "retained")
        self.assertEqual(rows["user-03"]["status"], "cannot_verify")

    def test_incomplete_before_never_proves_removal(self):
        self.meta(before_complete=False)
        self.assertEqual(self.rows()["user-01"]["reason"], "before_coverage_incomplete")

    def test_empty_after_can_be_complete(self):
        self.write("after.csv", "target_group,parent_id,member_id,member_type\n")
        self.assertEqual(self.rows()["user-01"]["status"], "removed")
        self.assertEqual(self.rows()["user-03"]["status"], "cannot_verify")

    def test_cycles_and_unrelated_edges(self):
        self.append("after.csv", "finance-read,shift-b,finance-read,group")
        self.append("after.csv", "finance-read,unrelated,user-01,user")
        self.assertEqual(self.rows()["user-01"]["status"], "removed")
        self.assertEqual(self.rows()["user-02"]["status"], "retained")

    def test_missing_file_structured_error(self):
        (self.root / "before.csv").unlink()
        result = self.cli("--format", "json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("before.csv", json.loads(result.stdout)["error"])

    def test_conflicting_types_across_snapshots(self):
        self.append("before.csv", "finance-read,shift-b,svc,group")
        self.append("after.csv", "finance-read,finance-read,svc,user")
        with self.assertRaisesRegex(InputError, "conflicts across"):
            check(self.root)

    def test_conflicting_decisions_rejected_identical_rows_ok(self):
        self.append("decisions.csv", "finance-read,user-01,Deny")
        self.assertEqual(len(self.rows()), 3)
        self.append("decisions.csv", "finance-read,user-01,Approve")
        with self.assertRaisesRegex(InputError, "conflicting decisions"):
            check(self.root)

    def test_wrong_scope_fails(self):
        self.append("after.csv", "other,unrelated,user-01,user")
        with self.assertRaisesRegex(InputError, "target_group does not match"):
            check(self.root)

    def test_missing_cells_extra_cells_header_duplicates(self):
        for data in [
            "target_group,parent_id,member_id,member_type\nfinance-read,finance-read,user-01\n",
            "target_group,parent_id,member_id,member_type\nfinance-read,finance-read,user-01,user,foo\n",
            "target_group,parent_id,member_id,member_type,member_type\n",
        ]:
            with self.subTest(data=data):
                self.write("after.csv", data)
                with self.assertRaises(InputError):
                    check(self.root)

    def test_manifest_time_coverage_and_duplicates(self):
        for patch in [
            {"after_at": "2026-03-10T10:00:00Z"},
            {"after_at": "2026-03-11T09:00:00"},
            {"after_complete": "true"},
            {"after_complete": 1},
            {"schema": True},
            {"target_group": ""},
        ]:
            with self.subTest(patch=patch):
                shutil.copyfile(ROOT / "examples/demo/manifest.json", self.root / "manifest.json")
                self.meta(**patch)
                with self.assertRaises(InputError):
                    check(self.root)
        self.write("manifest.json", '{"schema":1,"schema":1}')
        with self.assertRaisesRegex(InputError, "duplicate key"):
            check(self.root)

    def test_header_only_and_strict_exit_semantics(self):
        self.assertEqual(self.cli("--strict").returncode, 1)
        self.write("decisions.csv", "target_group,subject_id,decision\n")
        self.assertEqual(self.cli("--strict").returncode, 1)
        self.assertEqual(self.cli().returncode, 0)
        self.append("decisions.csv", "finance-read,user-01,Deny")
        self.assertEqual(self.cli("--strict").returncode, 0)

    def test_equivalent_instant_is_not_after_application(self):
        self.meta(after_at="2026-03-10T14:00:00+02:00")
        with self.assertRaisesRegex(InputError, "before_at <"):
            check(self.root)

    def test_duplicate_edges_deterministic_shortest_witness(self):
        self.append("after.csv", "finance-read,finance-read,shift-a,group")
        self.append("after.csv", "finance-read,shift-a,user-02,user")
        self.append("after.csv", "finance-read,shift-a,user-02,user")
        self.assertEqual(self.rows()["user-02"]["after_path"], ["finance-read", "shift-a", "user-02"])

    def test_malformed_csv_names_input_and_line(self):
        self.write(
            "after.csv",
            'target_group,parent_id,member_id,member_type\n'
            'finance-read,shift-b,"unterminated,user\n',
        )
        result = self.cli("--format", "json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "")
        error = json.loads(result.stdout)
        self.assertNotIn("receipts", error)
        self.assertIn("after.csv:2: invalid CSV", error["error"])

    def test_invalid_utf8_names_csv_file(self):
        (self.root / "before.csv").write_bytes(b"\xff")
        result = self.cli("--format", "json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("before.csv: expected UTF-8 CSV", json.loads(result.stdout)["error"])

    def test_manifest_json_diagnostics_name_file(self):
        self.write("manifest.json", "{]")
        result = self.cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("manifest.json:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_restricted_console_prints_full_report_and_json_preserves_id(self):
        user_id = "юзер-02"
        for file in ("decisions.csv", "before.csv", "after.csv"):
            path = self.root / file
            path.write_text(path.read_text(encoding="utf-8").replace("user-02", user_id), encoding="utf-8")
        env = {**os.environ, "PYTHONIOENCODING": "ascii"}
        result = self.cli(env=env)
        self.assertEqual(result.returncode, 0)
        self.assertIn(r"\u044e\u0437\u0435\u0440-02", result.stdout)
        self.assertIn("removed=1 | retained=1 | cannot_verify=1", result.stdout)
        result = self.cli("--format", "json", env=env)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(any(row["subject_id"] == user_id for row in json.loads(result.stdout)["receipts"]))

    def test_human_route_quotes_ids_with_separator_characters(self):
        for file in ("before.csv", "after.csv"):
            path = self.root / file
            path.write_text(path.read_text().replace("shift-b", "shift > blue | b"))
        result = self.cli()
        self.assertEqual(result.returncode, 0)
        self.assertIn('finance-read > "shift > blue | b" > user-02', result.stdout)

    def test_deep_cycle_and_shared_group(self):
        names = ["finance-read"] + [f"team-{i:04d}" for i in range(1, 1101)]
        rows = ["target_group,parent_id,member_id,member_type"]
        rows.extend(f"finance-read,{start},{end},group" for start, end in zip(names, names[1:]))
        rows.append(f"finance-read,{names[-1]},finance-read,group")
        rows.append(f"finance-read,{names[-1]},user-02,user")
        rows.append(f"finance-read,finance-read,alternate,group")
        rows.append(f"finance-read,alternate,{names[1]},group")
        self.write("after.csv", "\n".join(rows) + "\n")
        self.assertEqual(self.rows()["user-01"]["status"], "removed")
        self.assertEqual(self.rows()["user-02"]["after_path"], names + ["user-02"])



if __name__ == "__main__":
    unittest.main()
