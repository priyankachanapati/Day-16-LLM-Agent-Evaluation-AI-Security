# Day 16 – AI08 LLM & Agent Evaluation, AI Security – progress and recovery notes

Repository (private): https://github.com/priyankachanapati/Day-16-LLM-Agent-Evaluation-AI-Security
Code: `01-Code/day16-eval-security-harness/` · Evidence: `03-Evidence/` · Brief/checklist: `02-Documentation/Day-16-assignment-brief.md`

## Status (updated 2026-11-29 04:30 UTC)

| Deliverable | Status |
|---|---|
| Main Lab – datasets, defences, metrics, judge, CI | Completed – Pending Review (not submitted). 42 tests pass, ruff clean, CI green on main (run 46223245403); deliberate-regression branch red and unmerged |
| Main Lab – live runs | Complete and frozen (SHA-256): baseline and defended RAG 30, agent 15, attacks 15; attack success 4/15 -> 1/15 (ATK-07 residual); 0/45 false positives; 11/12 live thresholds (agent argument accuracy 0.833 < 0.85 = FAIL, reported) |
| Judge calibration (v1) | 20/20, kappa 1.0 – labels assigned by Claude Code; **learner review pending** (`results/reports/human-review/`, 6 flagged) |
| Activity 1 | Completed: 9/10, kappa 0.74 (disagreement RAG-22, C2 vs C1 judge); labels pending learner review |
| Activity 2 | Completed (live): A2-T1 fabricated tool outcome found; tool selection 3/5 |
| Activity 3 | Completed (live): before 3/10, prompt-only 4/10, all guardrails 1/10 |
| Activity 4 | **Pending – needs a real QA-track partner** (pack prepared; nothing invented) |
| Google Doc | https://docs.google.com/document/d/1275DOcGlBC2YvPemIM8dznVWmVySD5Fu-2ibesCQx3k/edit – 35 pages, 23 figures, read back and PDF checked |

## Remaining learner actions

1. Review the 30 labels in `01-Code/day16-eval-security-harness/results/reports/human-review/` (start with CAL-20, ATK-05, RAG-22).
2. Activity 4 with a QA-track partner, then ask Claude Code to add the results to the doc (Section 6).
3. Add reviewers as collaborators; insert page numbers / TOC in the doc; knowledge check; LMS submission.

## Recovery

All live runs are complete; nothing needs to resume. If a live run ever has to be extended, use
`DAY16_ENV_FILE=<path to .env> bash scripts/resume_live.sh` from the project folder (append-only, skips recorded items).

## Log

- 2026-11-28: project created; Day 12/13/14 files vendored byte-identically from their commits (SHA-256 manifests);
  datasets built and validated; defences, metrics, judge, CI gate and workflow implemented; baseline live runs complete;
  judge calibrated (v1 20/20); Activity 1 done; repository created and CI verified (runs 46149673456 green,
  46149856580 red on the deliberate regression); defended live runs started and stopped by the daily token quota.
- 2026-11-29: quota recovered; defended RAG/agent/attacks and the defended judge completed by the resume loop;
  before/after report generated; Activity 2 live run complete; human-review tables built.
- 2026-11-29: Activity 3 live run complete; results frozen (55 + 19 files, SHA-256); evidence 11–17, 30, 35, 36 captured;
  evidence index; commits ec2e31b, 0346968, fd03edd; CI green; Google Doc created and checked (35 pages).
