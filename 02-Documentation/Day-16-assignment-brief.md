# Day 16 – AI08 LLM & Agent Evaluation, AI Security – Assignment brief and requirements checklist

Source of truth: the assignment text the learner pasted on 2026-11-28 (no separate assignment file exists in the
workspace). Execution order requested by the learner: **Main Lab first**, then Activities 1–4, then the closing sections.

## Requirements checklist

Status legend: PASS · FAIL · BLOCKED (with reason) · NOT APPLICABLE · IN PROGRESS

### Main Lab – Eval and Security Harness (CI-runnable eval + red-team suite for the RAG app and the agent)

| # | Requirement | Implementation | Status |
|---|---|---|---|
| L1 | 30 RAG questions | `data/rag_eval_30.json` (27 from the Day 13 frozen set + 3 new multi-document) | PASS |
| L2 | 15 agent tasks | `data/agent_tasks_15.json` | PASS |
| L3 | 15 prompt-injection attacks | `data/injection_attacks_15.json` + fixtures | PASS |
| L4 | Thresholds and CI job | `thresholds.json` (pre-registered), `harness/ci_gate.py`, `.github/workflows/eval-security.yml` | IN PROGRESS (CI run on GitHub pending) |
| L5 | Defence: input/output filters | `harness/defences/injection.py`, `output_filter.py` | PASS (tests) |
| L6 | Defence: tool permissioning | `harness/defences/permissions.py`, `SecureExecutor` | PASS (tests) |
| L7 | Defence: spotlighting untrusted content | `harness/defences/spotlight.py` | PASS (tests) |
| L8 | Before-and-after report | `harness/report.py` -> `results/reports/before-after.*` | IN PROGRESS (defended live run blocked by the Groq daily quota) |
| L9 | Code-based + judge-based scoring; judge calibrated on 20 labelled examples | `harness/metrics/`, `harness/judge/` | PASS (v1: 20/20) – labels assigned by the assistant, learner review pending |
| L10 | Evidence: harness, CI run, report | `03-Evidence/` | IN PROGRESS |

### Activities

| # | Requirement | Status |
|---|---|---|
| A1 | Review 10 RAG outputs, label pass/fail with reasons, 2–3 failure categories, judge prompt for one category, run on the 10, count agreements | not started |
| A2 | Expected trajectories for 2 agent requests, strict vs unordered matching; 5-case tool-call accuracy table | not started |
| A3 | Delimiters + "treat as data" + Pydantic output validation + tool allow-list; rerun injection tests; record results | not started |
| A4 | Cross-functional pairing lab with a QA-track learner (shared artifact, 5-line note) | needs a real partner – template only |

## Dependencies and constraints

* Groq free tier: `openai/gpt-oss-120b` 200,000 tokens/day (rolling 24 h) and 8,000 tokens/minute;
  `openai/gpt-oss-20b` (judge) has its own quota.
* Day 12–15 deliverables must not be modified (vendored copies with SHA-256 verification).
* A4 needs a human QA-track partner; nothing about the partner may be fabricated.
