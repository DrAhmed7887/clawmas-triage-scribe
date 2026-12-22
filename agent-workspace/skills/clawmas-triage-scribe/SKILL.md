---
name: clawmas-triage-scribe
description: Triage a SYNTHETIC ED vignette (mock JSON) through parse, NEWS2, guideline lookup, note, and rubric check. Demo only, not clinical.
metadata: {"openclaw": {"emoji": "🎄", "requires": {"bins": ["python3"]}}}
---

# ClawmasTriageScribe

Demo skill. It works ONLY on synthetic vignettes (JSON with `"_synthetic": true`) and a mock guideline. It is not a medical device and must not be used with real patient data. If the user supplies anything that looks like real patient information, stop and say so.

You drive a fixed pipeline of tool calls with `exec`. The tool is one Python script. Every step reads and writes a per-case state file, so progress survives between calls and the order is enforced.

The script is `scripts/triage.py` inside this skill's own directory, the directory that holds this SKILL.md. Build its absolute path from the location you loaded this file from (replace the trailing `SKILL.md` with `scripts/triage.py`). Do not look for it anywhere else.

Every call has this form (the shell is zsh, so do NOT store the command in a shell variable; write the full command each time):

```
python3 <skill dir>/scripts/triage.py --state-dir <STATE_DIR> <subcommand> ...
```

Below, `triage.py` is shorthand for that whole prefix.

`<STATE_DIR>` is the directory the user gives you. If none is given, use `triage-state`. Use the same value for every call. Every command prints JSON. Exit code 2 means an error: read `error` and `hint`, fix the call, and do not guess results.

## Pipeline (run in this order, one `exec` per step)

1. **Parse and validate**: `triage.py parse --vignette <path to vignette.json>`
   Gives `case_id`, `missing_vitals`. On error, report the error and stop.
2. **NEWS2 score**: `triage.py news2 --case <case_id>`
   If `complete` is false there is NO valid NEWS2 score. Never quote `partial_score` as the score.
3. **Guideline lookup**: `triage.py guideline --case <case_id>`
   Gives `red_flags`, `recommended_actions`, `default_acuity`, `escalate_to_acuity_2_if`, and `news2_acuity_ceiling` (the assigned acuity number must be this or lower).
4. **Write the note (state)**: decide the fields below from the tool outputs only, then
   `triage.py write-note --case <case_id> --note-json '<JSON>'`
   Fields: `acuity_level` (integer 1-5, 1 = most urgent), `rationale` (one or two sentences naming the evidence), `recommended_actions` (list, taken from the guideline), `disposition` (short text), `red_flags_present` (list of guideline red flags that the vignette actually shows, `[]` if none), and `data_gaps` (list of vital names that were missing, `[]` if none).
   Judge red flags yourself from the vignette text and vitals against the guideline's `red_flags` and `escalate_to_acuity_2_if`. Start from `default_acuity`, escalate when the guideline says so, and never exceed the NEWS2 ceiling.
   The tool adds the facts itself (age, sex, vitals, score, guideline id, synthetic notice). Do not send them.
5. **Rubric check**: `triage.py check --case <case_id>`
   - `status: pass` or `pass_with_flags` with no fixable blockers: go to step 6.
   - Any flag with `fixable_by_rewriting_note: true`: fix it, call `write-note` again with the full corrected note, then `check` again. Make at most 2 rewrites.
   - Warnings that cannot be fixed by rewriting (for example missing vitals) must be reported to the user, not hidden.
6. **Final summary**: reply with a short plain-text summary built only from the tool outputs:
   - case id and one-line complaint
   - NEWS2 score and band (or "not computable: missing <vitals>")
   - guideline id
   - final acuity level, disposition, red flags present, recommended actions
   - rubric status, each remaining flag, and how many note versions were written
   - the state file path
   - the line: `SYNTHETIC DEMO DATA. Mock guideline. Not for clinical use.`

To resume or inspect a case at any time: `triage.py status --case <case_id>`. It lists completed steps and the next step. If a case already has steps done, continue from `next_step` instead of repeating them.

## Rules

- Call the tools. Do not compute the NEWS2 score, read the guideline file, or run the rubric yourself.
- Never invent vitals, scores, guideline text, or flags that the tool output does not contain.
- Do not edit the state file by hand.
- Process only the vignette path the user names.
