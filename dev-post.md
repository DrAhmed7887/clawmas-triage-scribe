---
title: ClawmasTriageScribe: an OpenClaw skill that walks a synthetic ED triage note through five tool steps
published: false
tags: openclawchallenge, openclaw, python, healthcare
---

*This is a submission for the [OpenClaw Challenge: Round 2](https://dev.to/challenges/openclaw-2026-12-16).*

> **Synthetic data only.** Every vignette is invented for this demo. The guideline is a mock written for this project. The NEWS2 scoring is an educational re-implementation. This is not a medical device and must not be used for real patients.

## What it does

ClawmasTriageScribe is an OpenClaw skill that turns a synthetic emergency-department chief-complaint vignette into a triage note. The note has an acuity level, a rationale, red flags, recommended actions and a disposition.

The skill does not ask the model to do the arithmetic or the lookups. A Python tool computes the NEWS2 score and band from the vitals. A second tool looks up the complaint category in a local mock guideline and derives an acuity ceiling from the NEWS2 band. The agent makes the clinical-style judgement, and a rubric checks the note before the run ends.

The repo includes three synthetic cases:

- `SYN-001`: chest pain with several mock-guideline red flags and a low NEWS2 score.
- `SYN-002`: suspected infection with a high NEWS2 score.
- `SYN-003`: abdominal pain with two vitals missing, so no valid NEWS2 score is produced.

## How it works

OpenClaw runs a dedicated agent, `triage-scribe`, whose workspace contains the skill. The agent calls the tools itself and keeps state in one file per case.

The pipeline has five tool steps and one final summary:

| # | Step | Kind | What happens |
|---|------|------|--------------|
| 1 | `parse` | tool | Checks types, ranges and the `_synthetic: true` flag, then opens the case state file |
| 2 | `news2` | tool | Computes the NEWS2 score and band. With missing vitals it returns no valid score |
| 3 | `guideline` | tool | Looks up the complaint category in the mock guideline and sets the acuity ceiling |
| 4 | `write-note` | state | The agent records acuity, rationale, red flags and actions. The tool merges them with the stored facts and saves a versioned note |
| 5 | `check` | tool | Runs a 12-rule rubric. Blocking failures send the agent back to step 4 |
| 6 | summary | agent | The agent writes the final summary from the tool outputs |

The state file enforces the order of the steps. A case can be resumed, and `status` shows which step runs next.

The tool script uses only the Python standard library. Its unit tests run without a model.

## Demo

The demo is a real run through the OpenClaw gateway with a configured model (`mistral/mistral-large-latest`). It is recorded as a terminal transcript in the repo at `demo/transcript.txt`. The per-case state files from that run are in `demo/state/`.

The transcript shows, for each case:

- the tool calls the agent made, exported from the OpenClaw session trajectory;
- the final summary the agent wrote;
- the state file check, which confirms all five tool steps were recorded.

In that run, `SYN-001` and `SYN-002` passed the rubric with no flags. `SYN-003` passed with two warning-level flags (`R2-vitals-complete` and `R4-news2-score`, both caused by the missing vitals).

**Video:** `demo/demo.mp4` (1280x720 H.264, 92 s) renders the recorded three-case run — the same `demo/transcript.txt` shown above — as a paged terminal replay with a title card. It will be uploaded to DEV or YouTube unlisted at publish time: [VIDEO LINK: to be added before publishing].

**Repo:** [REPO LINK: to be added at publish time]. The repository is private until publication.

## Track

Workshop Wonders

## Setup

Requirements: OpenClaw 2026.11.13 with the gateway running on loopback, `python3`, and a configured model. The demo used `mistral/mistral-large-latest`, which uses that provider's quota. No other paid service is required.

```bash
# one-time: a dedicated agent whose workspace is this repo's agent-workspace/
# (run_demo.sh does this automatically if the agent is missing)
openclaw agents add triage-scribe --non-interactive \
  --workspace "$PWD/agent-workspace" --model mistral/mistral-large-latest

openclaw skills list --agent triage-scribe   # clawmas-triage-scribe should show as ready
```

Run the demo:

```bash
./run_demo.sh                 # all three vignettes
./run_demo.sh SYN-003         # one vignette
```

Run the offline tests, which do not call a model:

```bash
python3 -m unittest discover -s tests -v
```

`openclaw agents add` edits `~/.openclaw/openclaw.json`. To undo it, run `openclaw agents delete triage-scribe`.

## Disclosures

- **Model provider:** Mistral, `mistral-large-latest`, for the demo run. Any configured model works in principle, but only this one was used for the recorded run.
- **Third-party code:** OpenClaw. The tool script uses only the Python standard library.
- **Pre-existing work:** None. The repo was started for this challenge.
- **Paid services:** The model provider's usage costs apply to any run. The repo does not need other paid services.
- **Data:** All vignettes, the guideline and the NEWS2 scoring are synthetic or educational. The tool refuses any input that is not marked `_synthetic: true`.

## Limits

- The skill depends on the model following `SKILL.md`. The state file and rubric catch wrong order and many bad notes, but not every wrong clinical judgement.
- The rewrite loop (rubric flags a blocker, agent rewrites the note) is covered by unit tests. The recorded model run did not trigger it.
- The demo is a terminal transcript rendered to video (`demo/demo.mp4`).
