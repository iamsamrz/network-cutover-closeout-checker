import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from closeout import assess, main, read_json

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
NEIGHBOR = "Site B routing neighbor"


class CloseoutTests(unittest.TestCase):
    def setUp(self):
        self.handoff = read_json(EXAMPLES / "handoff-open-items.json")
        self.followup = read_json(EXAMPLES / "recovered-recovery.json")

    def test_sample_outputs(self):
        for case, code, status, label, fragment in [
            ("stale", 1, "open", "OPEN", "Observation is stale"),
            ("down", 1, "open", "OPEN", "Fresh observation differs from baseline"),
            ("recovered", 0, "ready_to_close", "READY TO CLOSE", "established"),
        ]:
            with self.subTest(case=case):
                args = ["--handoff", str(EXAMPLES / "handoff-open-items.json"),
                        "--followup", str(EXAMPLES / f"{case}-recovery.json")]
                result = subprocess.run([sys.executable, str(ROOT / "closeout.py"), *args],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(f"**{label}**", result.stdout)
                self.assertIn(fragment, result.stdout)
                for fmt in ("json", "markdown"):
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(main([*args, "--format", fmt]), code)
                    if fmt == "markdown":
                        self.assertEqual(out.getvalue(), result.stdout)
                    else:
                        report = json.loads(out.getvalue())
                        self.assertEqual(report["status"], status)
                        self.assertEqual(report["handoff_at"], "2026-12-20T03:42:00+00:00")
                        self.assertEqual(report["followup_at"], "2026-12-20T03:46:00+00:00")
                        self.assertEqual(len(report["open_items"]), code)
                        items = report["open_items"] if code else report["resolved_items"]
                        self.assertEqual(items[0]["check"], NEIGHBOR)

    def test_missing_reused_or_changed_evidence_stays_open(self):
        for field, value, reason in [
            (None, None, "Check missing"),
            ("observed_at", "2026-12-19T22:42:00-05:00", "No passing observation newer"),
            ("expected", "up", "Follow-up baseline differs"),
        ]:
            with self.subTest(field=field):
                followup = copy.deepcopy(self.followup)
                if field is None:
                    del followup["checks"][NEIGHBOR]
                else:
                    check = followup["checks"][NEIGHBOR]
                    check[field] = value
                    if field == "expected":
                        check["observed"] = value
                result = assess(self.handoff, followup)
                self.assertEqual(result["status"], "open")
                self.assertIn(reason, result["open_items"][0]["reason"])

    def test_new_failure_keeps_closeout_open_even_when_original_resolves(self):
        self.followup["checks"]["Site A uplink"].update(
            status="fail", observed="down", reason="Fresh observation differs from baseline")
        self.followup["outcome"] = "incomplete"
        report = assess(self.handoff, self.followup)
        self.assertEqual(report["status"], "open")
        self.assertEqual(report["open_items"][0]["check"], "Site A uplink")
        self.assertEqual(report["resolved_items"][0]["check"], NEIGHBOR)

    def test_invalid_handoff(self):
        item = self.handoff["open_items"][0]
        for changes in [
            {"evaluated_at": None}, {"evaluated_at": "2026-12-20T03:42:00"},
            {"evaluated_at": "2026-12-20T03:46:00Z"}, {"open_items": {}},
            {"open_items": [item, item]}, {"open_items": [{**item, "check": ""}]},
            {"open_items": [{**item, "check": 5}]}, {"open_items": [{**item, "status": "pass"}]},
            {"outcome": "incomplete"},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                assess({**self.handoff, **changes}, self.followup)

    def test_invalid_followup_and_typed_baselines(self):
        for update in [
            {"status": "unknown"}, {"reason": []}, {"observed_at": "2026-12-20T03:46:01Z"},
            {"observed": False, "expected": 0},
        ]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                followup = copy.deepcopy(self.followup)
                followup["checks"][NEIGHBOR].update(update)
                assess(self.handoff, followup)
        for changes in [{"checks": []}, {"checks": {}}, {"outcome": "pending"}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                assess(self.handoff, {**self.followup, **changes})

    def test_duplicate_json_writes_no_report(self):
        with tempfile.TemporaryDirectory() as folder:
            invalid = Path(folder) / "duplicate.json"
            invalid.write_text('{"a": 1, "a": 2}')
            with contextlib.redirect_stderr(io.StringIO()) as error, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["--handoff", str(invalid), "--followup", str(invalid)]), 2)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("duplicate JSON key", error.getvalue())
