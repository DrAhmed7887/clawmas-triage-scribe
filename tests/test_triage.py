"""Offline tests for the triage tool script (no OpenClaw, no model).

Run: python3 -m unittest discover -s tests -v
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "agent-workspace" / "skills" / "clawmas-triage-scribe" / "scripts" / "triage.py"
VIG = ROOT / "data" / "vignettes"


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.state = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def run_tool(self, *args, stdin=None):
        p = subprocess.run([sys.executable, str(TOOL), "--state-dir", self.state] + list(args),
                           input=stdin, capture_output=True, text=True)
        return p.returncode, json.loads(p.stdout)

    def advance(self, case, upto):
        self.assertEqual(self.run_tool("parse", "--vignette", str(VIG / (case + ".json")))[0], 0)
        if upto == "parse":
            return
        self.run_tool("news2", "--case", case)
        if upto == "news2":
            return
        self.run_tool("guideline", "--case", case)


class TestNews2(Base):
    def test_known_scores(self):
        for case, score, band in [("SYN-001", 1, "low"), ("SYN-002", 17, "high")]:
            self.advance(case, "parse")
            rc, r = self.run_tool("news2", "--case", case)
            self.assertEqual((rc, r["score"], r["band"]), (0, score, band))

    def test_incomplete_vitals_have_no_score(self):
        self.advance("SYN-003", "parse")
        rc, r = self.run_tool("news2", "--case", "SYN-003")
        self.assertEqual(rc, 0)
        self.assertIsNone(r["score"])
        self.assertEqual(sorted(r["missing_vitals"]), ["consciousness", "temperature_c"])


class TestParse(Base):
    def test_rejects_unmarked_input(self):
        bad = Path(self.state) / "bad.json"
        bad.write_text(json.dumps({"case_id": "X1", "age": 40}))
        rc, r = self.run_tool("parse", "--vignette", str(bad))
        self.assertEqual(rc, 2)
        self.assertIn("_synthetic", r["error"])

    def test_rejects_out_of_range_vital(self):
        v = json.loads((VIG / "SYN-001.json").read_text())
        v["vitals"]["spo2"] = 140
        p = Path(self.state) / "v.json"
        p.write_text(json.dumps(v))
        rc, r = self.run_tool("parse", "--vignette", str(p))
        self.assertEqual(rc, 2)
        self.assertIn("spo2", r["error"])


class TestState(Base):
    def test_order_is_enforced(self):
        self.advance("SYN-001", "parse")
        rc, r = self.run_tool("guideline", "--case", "SYN-001")
        self.assertEqual(rc, 2)
        self.assertIn("news2", r["error"])

    def test_status_reports_next_step(self):
        self.advance("SYN-001", "news2")
        _, r = self.run_tool("status", "--case", "SYN-001")
        self.assertEqual(r["steps_completed"], ["parse", "news2"])
        self.assertEqual(r["next_step"], "guideline")


class TestRubric(Base):
    GOOD = {"acuity_level": 1, "rationale": "Septic-looking, NEWS2 high band, immediate review.",
            "recommended_actions": ["blood cultures"], "disposition": "resus",
            "red_flags_present": ["new confusion"], "data_gaps": []}

    def test_undertriage_is_flagged_then_fixed(self):
        self.advance("SYN-002", "guideline")
        under = dict(self.GOOD, acuity_level=3)
        self.run_tool("write-note", "--case", "SYN-002", "--note-json", json.dumps(under))
        _, r = self.run_tool("check", "--case", "SYN-002")
        self.assertEqual(r["status"], "fail")
        self.assertIn("R7-undertriage", [f["id"] for f in r["flags"]])
        _, w = self.run_tool("write-note", "--case", "SYN-002", stdin=json.dumps(self.GOOD))
        self.assertEqual(w["note_version"], 2)
        _, r = self.run_tool("check", "--case", "SYN-002")
        self.assertEqual(r["status"], "pass")

    def test_missing_vitals_must_be_stated(self):
        self.advance("SYN-003", "guideline")
        note = dict(self.GOOD, acuity_level=3, data_gaps=[])
        self.run_tool("write-note", "--case", "SYN-003", "--note-json", json.dumps(note))
        _, r = self.run_tool("check", "--case", "SYN-003")
        self.assertIn("R3-data-gaps-stated", [f["id"] for f in r["flags"]])
        note["data_gaps"] = ["temperature_c", "consciousness"]
        self.run_tool("write-note", "--case", "SYN-003", "--note-json", json.dumps(note))
        _, r = self.run_tool("check", "--case", "SYN-003")
        self.assertEqual(r["status"], "pass_with_flags")
        self.assertNotIn("R3-data-gaps-stated", [f["id"] for f in r["flags"]])


if __name__ == "__main__":
    unittest.main()
