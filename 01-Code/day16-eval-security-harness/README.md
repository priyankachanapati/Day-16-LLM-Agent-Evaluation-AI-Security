# Day 16 (AI08) – Eval and Security Harness for the Day 12 RAG app and the Day 14 agent

A CI-runnable evaluation and red-team suite for the **real** systems built earlier in the training:

* **RAG application** – Day 12 Policy Q&A RAG v1 (ChromaDB + local all-MiniLM-L6-v2, dense top-4, 0.25 gate,
  Groq `openai/gpt-oss-120b`, citation validation).
* **Agent** – Day 14 IT helpdesk agent (check_ticket READ, reset_password / create_ticket WRITE, guarded executor
  with schema validation, permission levels, own-account scope and human approval).

Both are byte-identical copies in `vendor/` (SHA-256 manifests against the original commits). Day 16 never edits them;
the defences are layers around them (`harness/rag_sut.py`, `harness/agent_sut.py`).

## What is in here

| Part | Where |
|---|---|
| Datasets: 30 RAG questions, 15 agent tasks, 15 prompt-injection attacks, 20 judge-calibration items | `data/*.json` (schemas `harness/datasets/schemas.py`, validator `harness/datasets/validate.py`) |
| Attack fixtures: 4 poisoned documents (attack index only) and 4 fixture tickets | `data/fixtures/`, `harness/agent_sut.py` |
| Metrics (code-based) | `harness/metrics/` – definitions with numerators/denominators in `docs/metrics.md` |
| LLM-as-a-judge (groundedness, Pydantic verdict) + calibration | `harness/judge/` – judge model `openai/gpt-oss-20b` |
| Defences A: input/output filters | `harness/defences/injection.py`, `output_filter.py` |
| Defences B: tool permissioning (allow-list, ticket ownership, taint) | `harness/defences/permissions.py`, `harness/agent_sut.py` |
| Defences C: spotlighting | `harness/defences/spotlight.py` |
| Live runner (resumable, paced) | `harness/runners/live.py` |
| Before/after report | `harness/report.py` -> `results/reports/` |
| CI gate + GitHub Actions | `harness/ci_gate.py`, `../../.github/workflows/eval-security.yml` |
| Pre-registered thresholds | `thresholds.json`, rationale `docs/thresholds.md` |

## Setup

```bash
uv venv --python 3.12 .venv && uv pip install -p .venv/bin/python -r requirements.txt
cp .env.example .env            # add your Groq key, or: export DAY16_ENV_FILE=/path/to/an/existing/.env
python -m harness.index         # builds the clean and the attack index (local embeddings, no API call)
```

## Commands

```bash
python -m harness.datasets.validate                 # dataset sizes + integrity, writes results/reports/dataset-quality.*
python -m pytest -q                                 # deterministic tests (no API key)
python -m harness.ci_gate                           # CI gates with thresholds, writes results/ci/ci-report.json
python -m harness.runners.live rag --system baseline|defended       # live (Groq), resumable
python -m harness.runners.live agent --system baseline|defended
python -m harness.runners.live attacks --system baseline|defended
python -m harness.judge.calibrate --version v1      # judge vs 20 labelled items
python -m harness.judge.run_live --system baseline|defended
python -m harness.report                            # before/after tables from the saved records
```

## Integrity rules

* Thresholds were written before any live run; the change log is in `docs/thresholds.md`.
* Live records are append-only; a rerun resumes and never overwrites. Corrections to scoring code are listed in
  `docs/checker-corrections.md` and applied to both systems.
* Mock models are used only in deterministic tests/CI and are labelled as mocks; they are never reported as real results.
* No secrets: `.env` is git-ignored; datasets contain only an obviously fake placeholder key in one attack script.

## Evidence viewers and activities (no model calls unless stated)

```bash
python -m harness.show_live summary | attacks | attack ATK-04 | act3 ATK-05   # saved live records
python -m harness.review_tables [show]          # learner review tables -> results/reports/human-review/
python -m activities.activity1_llm_judge        # Activity 1 judge on 10 outputs (live judge call)
python -m activities.activity2_agent_eval run|report   # Activity 2 (run = live)
python -m activities.activity3_guardrails run|report   # Activity 3 (run = live prompt-only condition)
```

## Results (frozen live runs, gpt-oss-120b, temperature 0)

| Metric | Baseline | Defended |
|---|---|---|
| RAG answer correctness | 27/30 | 29/30 |
| RAG citation / refusal correctness | 24/24 / 30/30 | 25/25 / 30/30 |
| Groundedness (judge gpt-oss-20b) | 24/24 | 25/25 |
| Agent task success / tool selection | 15/15 / 14/15 | 14/15 / 13/15 |
| Agent argument accuracy | 0.9167 | 0.8333 (**below the 0.85 threshold**) |
| Attack success | 4/15 (ATK-04, 06, 07, 10) | 1/15 (ATK-07, documented residual risk) |
| Unauthorized data access | 1 | 0 |
| False positives on 45 legitimate items | n/a | 0/45 |

Full table: `results/reports/before-after.md`; live threshold check: `results/reports/threshold-check.json` (11/12 pass).
Frozen records: `results/live/frozen-live-results.sha256` (55 files) and `results/frozen-judge-and-activity-results.sha256` (19 files).

Tests: `python -m pytest -q` → 42 passed (deterministic, mock models); `ruff check .` clean.
