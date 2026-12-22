# ClawmasTriageScribe

An OpenClaw skill that takes a **synthetic** emergency-department chief-complaint vignette through a six-step triage-note pipeline. OpenClaw's agent calls the tools itself and keeps state in a per-case file between steps.

> **Synthetic data only.** Every vignette in this repo is invented. The guideline is a mock written for this demo. The NEWS2 scoring is an educational re-implementation. This is not a medical device and must not be used for real patients. The tool refuses any input that is not marked `"_synthetic": true`.

Entry for the OpenClaw Challenge: Round 2, track Workshop Wonders.

## Pipeline

| # | Step | Kind | What happens |
|---|------|------|--------------|
| 1 | `parse` | tool | Validates the vignette (types, ranges, `_synthetic` flag) and opens `<state>/<case>.json` |
| 2 | `news2` | tool | Computes the NEWS2 aggregate score and band from the vitals. With missing vitals it returns no score |
| 3 | `guideline` | tool | Looks up the complaint category in a local markdown file and derives the acuity ceiling for the NEWS2 band |
| 4 | `write-note` | state | The agent decides acuity, rationale, red flags and actions. The tool merges them with the stored facts and saves a versioned note |
| 5 | `check` | tool | Runs a 12-rule rubric (missing fields, undertriage against the NEWS2 ceiling, missing-vitals not acknowledged). Fixable blockers send the agent back to step 4 |
| 6 | summary | agent | The agent writes the final summary from the tool outputs |

Steps are enforced in order by the state file. `status` shows what has run and what is next, so a case can be resumed.

## Layout

```
agent-workspace/                       workspace of the dedicated "triage-scribe" agent
  skills/clawmas-triage-scribe/
    SKILL.md                           the skill OpenClaw loads
    scripts/triage.py                  the tools (python3 standard library only)
    references/mock-triage-guidelines.md
data/vignettes/SYN-00{1,2,3}.json      synthetic inputs
harness/render_trace.py                prints the agent's tool calls from an exported session
run_demo.sh                            real end-to-end run through the gateway
demo/transcript.txt                    output of the verified three-case run
demo/demo.mp4                          rendered terminal-replay video (1280x720, 92 s)
demo/state/                            per-case state files written by that run
tests/test_triage.py                   offline tests of the tool script (no model)
dev-post.md                            DEV challenge submission post
```

The three vignettes:

- `SYN-001`: chest pain with several guideline red flags but a low NEWS2 score.
- `SYN-002`: suspected infection with a high NEWS2 score.
- `SYN-003`: abdominal pain with `temperature_c` and `consciousness` missing, so no valid NEWS2 score.

## Setup

Requirements: OpenClaw 2026.11.13 with the gateway running on loopback, `python3`, and a configured model (the demo used the default `mistral/mistral-large-latest`).

```bash
# one-time: a dedicated agent whose workspace is this repo's agent-workspace/
# (run_demo.sh does this automatically if the agent is missing)
openclaw agents add triage-scribe --non-interactive \
  --workspace "$PWD/agent-workspace" --model mistral/mistral-large-latest

openclaw skills list --agent triage-scribe   # clawmas-triage-scribe should show as ready
```

The dedicated agent keeps the skill and its files apart from any other agent's workspace and memory. `openclaw agents add` edits `~/.openclaw/openclaw.json`; undo with `openclaw agents delete triage-scribe`.

## Run

```bash
./run_demo.sh                 # all three vignettes
./run_demo.sh SYN-003         # one vignette
```

For each case the script sends one message to the gateway:

```bash
openclaw agent --agent triage-scribe --session-id <id> --timeout 300 \
  --message "Use the clawmas-triage-scribe skill on the synthetic vignette <path>. State directory: <dir>. Run the full pipeline and give me the final summary."
```

It then exports the session trajectory (`openclaw sessions export-trajectory`) to list the tool calls the model made, and separately reads the state file to confirm that all five tool steps are recorded. The result is saved to `demo/transcript.txt` with the home directory shown as `~`. The run uses the configured model and therefore consumes a small amount of that provider's quota.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

These cover the tool script only: NEWS2 scores, input validation, step ordering, and the rubric (including the undertriage flag and its fix). They do not call a model.

## Limits

- The skill relies on the model following SKILL.md. The state file and rubric catch wrong order and bad notes, not every wrong judgement (for example, which red flags apply).
- In the recorded demo run the first note passed the rubric for every case, so the rewrite loop (check flags a blocker, agent rewrites the note) is covered by the unit tests but was not exercised by the model in that run.
- The recorded demo is a terminal transcript (`demo/transcript.txt`) rendered to video (`demo/demo.mp4`).
