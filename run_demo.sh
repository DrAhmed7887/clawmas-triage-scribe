#!/usr/bin/env bash
# ClawmasTriageScribe: real end-to-end OpenClaw run.
#
# For each synthetic vignette this sends one message to the running OpenClaw
# gateway (openclaw agent --agent triage-scribe). The agent loads the
# clawmas-triage-scribe skill, calls the tools with its exec tool, and keeps
# state in demo/state/<case>.json. The script then:
#   1. exports the session trajectory and prints the tool calls the model made
#   2. independently checks the state file to confirm all 5 steps ran
# Everything is written to demo/transcript.txt (home directory shown as ~).
#
# Usage: ./run_demo.sh [CASE_ID ...]      default: SYN-001 SYN-002 SYN-003
# Needs: openclaw (gateway running), python3. Uses the configured default model.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT="triage-scribe"
STAMP="$(date +%Y%m%d-%H%M%S)"
STATE_DIR="$ROOT/demo/state"
TRANSCRIPT="$ROOT/demo/transcript.txt"
CASES=("$@")
[ ${#CASES[@]} -eq 0 ] && CASES=(SYN-001 SYN-002 SYN-003)

command -v openclaw >/dev/null || { echo "openclaw not found on PATH" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 not found on PATH" >&2; exit 1; }

# Preflight: gateway reachable, dedicated agent present (create it if missing).
openclaw gateway status 2>&1 | grep -q "Connectivity check: ok" \
  || { echo "OpenClaw gateway is not reachable on loopback. Start it first." >&2; exit 1; }
if ! openclaw agents list 2>&1 | grep -q "^- $AGENT"; then
  echo "Creating isolated agent '$AGENT' with workspace $ROOT/agent-workspace"
  openclaw agents add "$AGENT" --non-interactive --workspace "$ROOT/agent-workspace" >/dev/null || exit 1
fi

rm -rf "$STATE_DIR"; mkdir -p "$STATE_DIR" "$ROOT/demo"
TRAJ_WS="$(mktemp -d)"
trap 'rm -rf "$TRAJ_WS"' EXIT

run_all() {
  echo "ClawmasTriageScribe demo run $STAMP"
  echo "openclaw: $(openclaw --version 2>&1 | head -1)"
  echo "agent: $AGENT   model: $(openclaw agents list 2>&1 | awk -v a="- $AGENT" '$0 ~ "^"a {f=1} f && /Model:/ {print $2; exit}')"
  echo "skill check: $(openclaw skills list --agent "$AGENT" 2>&1 | grep -c 'clawmas-triage-scribe') line(s) mention clawmas-triage-scribe in the agent's skill list"
  echo "DATA: synthetic vignettes only (data/vignettes). No patient data."
  local failures=0
  for CASE in "${CASES[@]}"; do
    local SID="clawmas-demo-$CASE-$STAMP"
    local KEY="agent:$AGENT:explicit:$SID"
    echo
    echo "=================================================================="
    echo "CASE $CASE   session-id $SID"
    echo "=================================================================="
    local MSG="Use the clawmas-triage-scribe skill on the synthetic vignette $ROOT/data/vignettes/$CASE.json. State directory: $STATE_DIR. Run the full pipeline and give me the final summary."
    echo ">>> openclaw agent --agent $AGENT --session-id $SID --message \"$MSG\""
    echo
    echo "----- agent reply -----"
    openclaw agent --agent "$AGENT" --session-id "$SID" --timeout 300 --message "$MSG" 2>&1
    echo "(openclaw agent exit code: $?)"
    echo
    echo "----- tool calls the agent made (from exported session trajectory) -----"
    if openclaw sessions export-trajectory --agent "$AGENT" --session-key "$KEY" \
         --workspace "$TRAJ_WS" --output "$CASE" >/dev/null 2>&1; then
      python3 "$ROOT/harness/render_trace.py" "$TRAJ_WS/.openclaw/trajectory-exports/$CASE"
    else
      echo "(trajectory export failed)"
    fi
    echo
    echo "----- independent state-file check -----"
    python3 - "$STATE_DIR/$CASE.json" <<'PY'
import json, sys
try:
    st = json.load(open(sys.argv[1]))
except Exception as e:
    print("FAIL: no readable state file (%s)" % e); sys.exit(1)
steps = st["steps_completed"]
want = ["parse", "news2", "guideline", "write-note", "check"]
n = st.get("note", {})
print("steps_completed :", steps)
print("note version    :", n.get("version"), "| acuity:", n.get("acuity_level"), "| news2:", n.get("news2_score"), n.get("news2_band"))
print("rubric status   :", (st.get("check") or {}).get("status"), [f["id"] for f in (st.get("check") or {}).get("flags", [])])
ok = all(s in steps for s in want)
print("RESULT:", "PASS all 5 tool steps recorded in state" if ok else "FAIL missing steps")
sys.exit(0 if ok else 1)
PY
    [ $? -eq 0 ] || failures=$((failures+1))
  done
  echo
  echo "Cases with missing steps: $failures"
  return $failures
}

run_all 2>&1 | sed "s|$HOME|~|g" | tee "$TRANSCRIPT"
rc=${PIPESTATUS[0]}
echo "Transcript saved to $TRANSCRIPT"
exit $rc
