#!/usr/bin/env python3
"""ClawmasTriageScribe tools. SYNTHETIC DATA ONLY. Not a medical device.

Subcommands (each prints one JSON object on stdout):
  parse       validate a synthetic vignette and open a case in the state file
  news2       compute a NEWS2 aggregate score from the stored vitals
  guideline   look up the mock guideline section for the complaint category
  write-note  store the agent-authored triage note (merged with tool facts)
  check       sanity-check the note against the rubric and flag problems
  status      show completed steps and the next step for a case

State lives in <state-dir>/<case_id>.json. Each step reads the previous
steps' results from that file, so a run can be resumed or audited.
Exit code 0 = ok, 2 = error (JSON with "error" and "hint" on stdout).
"""
import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
GUIDELINE_FILE = SKILL_DIR / "references" / "mock-triage-guidelines.md"

STEPS = ["parse", "news2", "guideline", "write-note", "check"]
CATEGORIES = [
    "chest_pain",
    "shortness_of_breath",
    "fever_suspected_infection",
    "abdominal_pain",
    "minor_injury",
]
VITAL_KEYS = [
    "resp_rate",
    "spo2",
    "on_supplemental_o2",
    "systolic_bp",
    "pulse",
    "consciousness",
    "temperature_c",
]
RANGES = {
    "resp_rate": (0, 80),
    "spo2": (50, 100),
    "systolic_bp": (40, 300),
    "pulse": (20, 250),
    "temperature_c": (25.0, 45.0),
}
DISCLAIMER = (
    "SYNTHETIC DEMO DATA. Mock guideline. Not for clinical use. "
    "Not a medical device."
)


class ToolError(Exception):
    def __init__(self, message, hint=None):
        super().__init__(message)
        self.hint = hint


def out(obj, code=0):
    print(json.dumps(obj, indent=2, ensure_ascii=False))
    sys.exit(code)


def state_dir(args):
    d = args.state_dir or os.environ.get("CLAWMAS_STATE_DIR") or "triage-state"
    p = Path(d).expanduser().resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def state_path(args, case_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", case_id or ""):
        raise ToolError("invalid case_id", "use letters, digits, - or _ only")
    return state_dir(args) / (case_id + ".json")


def load_state(args, case_id, need=None):
    p = state_path(args, case_id)
    if not p.exists():
        raise ToolError("no state for case " + case_id, "run: triage.py parse --vignette <file>")
    st = json.loads(p.read_text())
    for step in need or []:
        if step not in st["steps_completed"]:
            raise ToolError(
                "step '%s' has not run for %s" % (step, case_id),
                "run steps in order: " + " -> ".join(STEPS),
            )
    return st


def save_state(args, st, step):
    if step not in st["steps_completed"]:
        st["steps_completed"].append(step)
    st["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    p = state_path(args, st["case_id"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False))
    os.replace(str(tmp), str(p))


def next_step(st):
    for s in STEPS:
        if s not in st["steps_completed"]:
            return s
    return None


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ---------------------------------------------------------------- parse
def cmd_parse(args):
    try:
        raw = json.loads(Path(args.vignette).expanduser().read_text())
    except FileNotFoundError:
        raise ToolError("vignette file not found: " + args.vignette)
    except json.JSONDecodeError as e:
        raise ToolError("vignette is not valid JSON: %s" % e)
    if not isinstance(raw, dict):
        raise ToolError("vignette must be a JSON object")
    if raw.get("_synthetic") is not True:
        raise ToolError(
            "refusing input without \"_synthetic\": true",
            "this tool only accepts clearly marked synthetic vignettes",
        )
    errors = []
    case_id = raw.get("case_id")
    if not isinstance(case_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", case_id):
        errors.append("case_id must be 1-40 chars of letters, digits, - or _")
    age = raw.get("age")
    if not (isinstance(age, int) and not isinstance(age, bool) and 0 <= age <= 120):
        errors.append("age must be an integer 0-120")
    if raw.get("sex") not in ("M", "F", "X"):
        errors.append("sex must be M, F or X")
    cc = raw.get("chief_complaint")
    if not isinstance(cc, str) or len(cc.strip()) < 5:
        errors.append("chief_complaint must be a non-empty string")
    if raw.get("complaint_category") not in CATEGORIES:
        errors.append("complaint_category must be one of: " + ", ".join(CATEGORIES))
    vit = raw.get("vitals")
    missing = []
    if not isinstance(vit, dict):
        errors.append("vitals must be an object")
        vit = {}
    else:
        for k in VITAL_KEYS:
            v = vit.get(k)
            if v is None:
                missing.append(k)
                continue
            if k in RANGES:
                lo, hi = RANGES[k]
                if not is_num(v) or not lo <= v <= hi:
                    errors.append("%s must be a number in %s-%s" % (k, lo, hi))
            elif k == "on_supplemental_o2" and not isinstance(v, bool):
                errors.append("on_supplemental_o2 must be true or false")
            elif k == "consciousness" and v not in ("A", "C", "V", "P", "U"):
                errors.append("consciousness must be one of A, C, V, P, U")
    if errors:
        raise ToolError("vignette failed validation: " + "; ".join(errors))
    st = {
        "case_id": case_id,
        "steps_completed": [],
        "vignette": {k: raw[k] for k in ("case_id", "age", "sex", "chief_complaint", "complaint_category", "vitals")},
        "history": raw.get("history", []),
        "missing_vitals": missing,
    }
    save_state(args, st, "parse")
    out({
        "ok": True,
        "step": "parse",
        "case_id": case_id,
        "category": raw["complaint_category"],
        "missing_vitals": missing,
        "state_file": str(state_path(args, case_id)),
        "next_step": "news2",
    })


# ---------------------------------------------------------------- news2
def band_points(value, upper_bounds):
    """upper_bounds: ascending (max_inclusive, points); last entry uses infinity."""
    for hi, pts in upper_bounds:
        if value <= hi:
            return pts
    raise ValueError("unreachable")


def cmd_news2(args):
    st = load_state(args, args.case, need=["parse"])
    v = st["vignette"]["vitals"]
    INF = float("inf")
    pts = {}
    if v.get("resp_rate") is not None:
        pts["resp_rate"] = band_points(v["resp_rate"], [(8, 3), (11, 1), (20, 0), (24, 2), (INF, 3)])
    if v.get("spo2") is not None:
        pts["spo2"] = band_points(v["spo2"], [(91, 3), (93, 2), (95, 1), (INF, 0)])
    if v.get("on_supplemental_o2") is not None:
        pts["supplemental_o2"] = 2 if v["on_supplemental_o2"] else 0
    if v.get("systolic_bp") is not None:
        pts["systolic_bp"] = band_points(v["systolic_bp"], [(90, 3), (100, 2), (110, 1), (219, 0), (INF, 3)])
    if v.get("pulse") is not None:
        pts["pulse"] = band_points(v["pulse"], [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2), (INF, 3)])
    if v.get("consciousness") is not None:
        pts["consciousness"] = 0 if v["consciousness"] == "A" else 3
    if v.get("temperature_c") is not None:
        pts["temperature_c"] = band_points(v["temperature_c"], [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1), (INF, 2)])
    missing = [k for k in VITAL_KEYS if v.get(k) is None]
    total = sum(pts.values())
    complete = not missing
    if total >= 7:
        band = "high"
    elif total >= 5:
        band = "medium"
    elif any(p == 3 for p in pts.values()):
        band = "low-medium"
    else:
        band = "low"
    result = {
        "complete": complete,
        "score": total if complete else None,
        "partial_score": total,
        "band": band if complete else None,
        "provisional_band_from_available_vitals": None if complete else band,
        "parameter_points": pts,
        "missing_vitals": missing,
        "scale": "NEWS2 scale 1 (educational re-implementation, mock use only)",
    }
    st["news2"] = result
    save_state(args, st, "news2")
    result.update({"ok": True, "step": "news2", "case_id": args.case, "next_step": "guideline"})
    if not complete:
        result["warning"] = "vitals incomplete: aggregate score and band are NOT valid. Do not present partial_score as the NEWS2 score."
    out(result)


# ---------------------------------------------------------------- guideline
def parse_section(text, heading):
    m = re.search(r"^## %s\s*$(.*?)(?=^## |\Z)" % re.escape(heading), text, re.M | re.S)
    return m.group(1).strip() if m else None


def cmd_guideline(args):
    st = load_state(args, args.case, need=["parse", "news2"])
    text = GUIDELINE_FILE.read_text()
    cat = st["vignette"]["complaint_category"]
    sec = parse_section(text, cat)
    if sec is None:
        raise ToolError("no guideline section for category " + cat)
    fields = {}
    for line in sec.splitlines():
        m = re.match(r"- ([a-z0-9_]+): (.*)", line.strip())
        if m:
            fields[m.group(1)] = m.group(2).strip()
    ceiling, response, band = None, None, st["news2"]["band"]
    esc = parse_section(text, "news2-escalation") or ""
    for line in esc.splitlines():
        m = re.match(r"- band: (\S+) \| max_acuity_number: (\d) \| response: (.*)", line.strip())
        if m and m.group(1) == band:
            ceiling, response = int(m.group(2)), m.group(3)
    result = {
        "guideline_id": fields.get("guideline_id"),
        "category": cat,
        "default_acuity": int(fields["default_acuity"]),
        "red_flags": [s.strip() for s in fields.get("red_flags", "").split(";") if s.strip()],
        "recommended_actions": [s.strip() for s in fields.get("recommended_actions", "").split(";") if s.strip()],
        "escalate_to_acuity_2_if": fields.get("escalate_to_acuity_2_if"),
        "news2_band_used": band,
        "news2_acuity_ceiling": ceiling,
        "news2_response": response,
        "acuity_scale": "1 = immediate ... 5 = non-urgent (mock)",
        "source": str(GUIDELINE_FILE.relative_to(SKILL_DIR)),
    }
    st["guideline"] = result
    save_state(args, st, "guideline")
    result.update({"ok": True, "step": "guideline", "case_id": args.case, "next_step": "write-note"})
    if ceiling is None:
        result["warning"] = "no NEWS2 ceiling applied because the NEWS2 score is incomplete"
    out(result)


# ---------------------------------------------------------------- write-note
def cmd_write_note(args):
    st = load_state(args, args.case, need=["parse", "news2", "guideline"])
    raw = sys.stdin.read() if args.note_json in (None, "-") else args.note_json
    try:
        agent = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ToolError("note is not valid JSON: %s" % e, "pass a JSON object with --note-json '...' or on stdin")
    if not isinstance(agent, dict):
        raise ToolError("note must be a JSON object")
    allowed = ["acuity_level", "rationale", "recommended_actions", "disposition", "red_flags_present", "data_gaps"]
    unknown = sorted(set(agent) - set(allowed))
    if unknown:
        raise ToolError("unknown note fields: " + ", ".join(unknown), "allowed: " + ", ".join(allowed))
    v = st["vignette"]
    note = {
        "case_id": st["case_id"],
        "age": v["age"],
        "sex": v["sex"],
        "chief_complaint": v["chief_complaint"],
        "vitals": v["vitals"],
        "news2_score": st["news2"]["score"],
        "news2_band": st["news2"]["band"],
        "guideline_id": st["guideline"]["guideline_id"],
        "synthetic_notice": DISCLAIMER,
    }
    note.update({k: agent[k] for k in allowed if k in agent})
    note["version"] = (st.get("note") or {}).get("version", 0) + 1
    note["written_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    st["note"] = note
    st["steps_completed"] = [s for s in st["steps_completed"] if s != "check"]  # a new note must be re-checked
    st.pop("check", None)
    save_state(args, st, "write-note")
    out({"ok": True, "step": "write-note", "case_id": args.case, "note_version": note["version"],
         "state_file": str(state_path(args, args.case)), "next_step": "check"})


# ---------------------------------------------------------------- check
def cmd_check(args):
    st = load_state(args, args.case, need=["parse", "news2", "guideline", "write-note"])
    n = st["note"]
    flags = []

    def flag(rid, sev, msg, fixable):
        flags.append({"id": rid, "severity": sev, "message": msg, "fixable_by_rewriting_note": fixable})

    def blank(x):
        return x is None or (isinstance(x, (str, list)) and len(x) == 0)

    for k in ("case_id", "age", "sex", "chief_complaint"):
        if blank(n.get(k)):
            flag("R1-identity", "blocker", "missing " + k, False)
    missing = st["news2"]["missing_vitals"]
    if missing:
        flag("R2-vitals-complete", "warning", "vitals missing: " + ", ".join(missing) + ". Recheck at the bedside; cannot be fixed by rewriting the note.", False)
        if blank(n.get("data_gaps")):
            flag("R3-data-gaps-stated", "blocker", "note does not list the missing vitals in data_gaps", True)
        else:
            gaps = json.dumps(n["data_gaps"]).lower()
            absent = [m for m in missing if m.lower() not in gaps and m.replace("_", " ").lower() not in gaps]
            if absent:
                flag("R3-data-gaps-stated", "blocker", "data_gaps omits: " + ", ".join(absent), True)
    if n.get("news2_score") is None:
        flag("R4-news2-score", "warning", "NEWS2 aggregate score unavailable (incomplete vitals)", False)
    if blank(n.get("guideline_id")):
        flag("R5-guideline-cited", "blocker", "no guideline_id", False)
    lvl = n.get("acuity_level")
    if not (isinstance(lvl, int) and not isinstance(lvl, bool) and 1 <= lvl <= 5):
        flag("R6-acuity-valid", "blocker", "acuity_level must be an integer 1-5", True)
    else:
        ceil = st["guideline"]["news2_acuity_ceiling"]
        if ceil is not None and lvl > ceil:
            flag("R7-undertriage", "blocker",
                 "acuity_level %d is less urgent than the NEWS2 %s-band ceiling %d" % (lvl, st["guideline"]["news2_band_used"], ceil), True)
    if not isinstance(n.get("rationale"), str) or len(n["rationale"].strip()) < 20:
        flag("R8-rationale", "blocker", "rationale must be at least 20 characters", True)
    acts = n.get("recommended_actions")
    if not isinstance(acts, list) or not acts:
        flag("R9-actions", "blocker", "recommended_actions must be a non-empty list", True)
    if blank(n.get("disposition")):
        flag("R10-disposition", "blocker", "disposition missing", True)
    if not isinstance(n.get("red_flags_present"), list):
        flag("R11-red-flags-reviewed", "blocker", "red_flags_present must be a list (empty list if none)", True)
    if not n.get("synthetic_notice"):
        flag("R12-synthetic-notice", "blocker", "synthetic notice missing", False)

    blockers = [f for f in flags if f["severity"] == "blocker"]
    fixable_blockers = [f for f in blockers if f["fixable_by_rewriting_note"]]
    status = "fail" if blockers else ("pass_with_flags" if flags else "pass")
    result = {
        "status": status,
        "rules_evaluated": 12,
        "flags": flags,
        "note_version": n["version"],
        "action": (
            "rewrite the note with write-note to fix the fixable blockers, then run check again"
            if fixable_blockers
            else "no further note edits needed; report any warnings to the user"
        ),
    }
    st["check"] = result
    save_state(args, st, "check")
    result.update({"ok": True, "step": "check", "case_id": args.case, "next_step": None})
    out(result)


# ---------------------------------------------------------------- status
def cmd_status(args):
    if args.case:
        st = load_state(args, args.case)
        out({"ok": True, "case_id": args.case, "steps_completed": st["steps_completed"],
             "next_step": next_step(st), "note_version": (st.get("note") or {}).get("version"),
             "check_status": (st.get("check") or {}).get("status"),
             "state_file": str(state_path(args, args.case))})
    cases = sorted(p.stem for p in state_dir(args).glob("*.json"))
    out({"ok": True, "cases": cases, "state_dir": str(state_dir(args))})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state-dir", help="directory for per-case state files (default: $CLAWMAS_STATE_DIR or ./triage-state)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse"); p.add_argument("--vignette", required=True); p.set_defaults(fn=cmd_parse)
    p = sub.add_parser("news2"); p.add_argument("--case", required=True); p.set_defaults(fn=cmd_news2)
    p = sub.add_parser("guideline"); p.add_argument("--case", required=True); p.set_defaults(fn=cmd_guideline)
    p = sub.add_parser("write-note"); p.add_argument("--case", required=True)
    p.add_argument("--note-json", help="note as JSON string; omit or '-' to read stdin"); p.set_defaults(fn=cmd_write_note)
    p = sub.add_parser("check"); p.add_argument("--case", required=True); p.set_defaults(fn=cmd_check)
    p = sub.add_parser("status"); p.add_argument("--case"); p.set_defaults(fn=cmd_status)
    args = ap.parse_args()
    try:
        args.fn(args)
    except ToolError as e:
        out({"ok": False, "error": str(e), "hint": e.hint}, 2)


if __name__ == "__main__":
    main()
