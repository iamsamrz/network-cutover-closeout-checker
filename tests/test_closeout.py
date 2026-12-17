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
