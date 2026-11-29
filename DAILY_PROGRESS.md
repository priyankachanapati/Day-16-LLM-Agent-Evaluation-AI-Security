# Day 16 – AI08 LLM & Agent Evaluation, AI Security – progress and recovery notes

Repository (private): https://github.com/priyankachanapati/Day-16-LLM-Agent-Evaluation-AI-Security
Code: `01-Code/day16-eval-security-harness/` · Evidence: `03-Evidence/` · Brief/checklist: `02-Documentation/Day-16-assignment-brief.md`

## Status (updated 2026-11-29 04:05 UTC)

| Deliverable | Status |
|---|---|
| Main Lab – datasets (30/15/15 + 20 calibration), defences, metrics, judge, CI | Implemented, unit-tested (42 tests), CI-verified on GitHub (green main; red deliberate-regression branch) |
| Main Lab – live baseline runs (RAG 30, agent 15, attacks 15) | Complete (gpt-oss-120b) |
| Main Lab – live defended runs | Complete: RAG 30/30, agent 15/15, attacks 15/15, judge 25/25 answered. Report generated (`results/reports/before-after.md`); 1 threshold FAIL (defended agent argument accuracy 0.833 < 0.85, AT-07 asked for a title) |
| Judge calibration (v1) | Complete: 20/20 agreement (labels assigned by the assistant; learner review pending) |
| Activity 1 | Complete: 9/10 agreement |
| Activity 2 | Live run complete (7 runs); findings in `results/activity2/findings.md` (A2-T1 fabricated tool outcome) |
| Activity 3 | Prompt-only live run in progress (resume loop) |
| Human-review tables | Built: `results/reports/human-review/` (6 labels flagged) |
| Activity 4 | Pack prepared; **pending a real QA-track partner** |
| Google Doc | Not yet created (built once the live runs finish, so screenshots can be embedded in one document) |

## Exact recovery step

The background loop `scripts/resume_live.sh` resumes every interrupted live run (append-only, skips recorded items) and
retries every 10 minutes. If it is no longer running, restart it from the project folder:

```bash
DAY16_ENV_FILE=/Users/vamsi/Documents/AI-Engineering-Training/Day-14/01-Code/day14-agent-development/.env bash scripts/resume_live.sh
```

Then: `python -m harness.report`, `python -m activities.activity2_agent_eval report`, `python -m activities.activity3_guardrails report`,
freeze the live results (SHA-256 manifest), capture the remaining screenshots, commit/push, build the Google Doc.

## Log

- 2026-11-28: project created; Day 12/13/14 files vendored byte-identically from their commits (SHA-256 manifests);
  datasets built and validated; defences, metrics, judge, CI gate and workflow implemented; baseline live runs complete;
  judge calibrated (v1 20/20); Activity 1 done; repository created and CI verified (runs 46149673456 green,
  46149856580 red on the deliberate regression); defended live runs started and stopped by the daily token quota.
- 2026-11-29: quota recovered; defended RAG/agent/attacks and the defended judge completed by the resume loop;
  before/after report generated; Activity 2 live run complete; human-review tables built.
