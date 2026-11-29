# Day 16 – Evidence index

All screenshots were captured by Claude Code from a dedicated Terminal window (`screencapture -l <window>`), cropped only
to remove the window tab bar and empty space; nothing was edited. **Live** = the command ran at capture time;
**saved** = the command only displays or re-scores stored records (no model call). Paths are relative to `Day-16/`;
code paths are relative to `01-Code/day16-eval-security-harness/`.

## Requirement mapping

| Requirement | Implementation | Test/Execution | Evidence file | Document section | Status |
|---|---|---|---|---|---|
| 2.1 Audit of the real apps | `vendor/` (byte-identical Day 12/13/14 copies), `docs/architecture.md` | `tests/test_datasets.py` vendor hashes; CI gate `vendor_integrity` | 00-lab-architecture-diagram.png, 04-lab-ci-gate-local.png | 2.1, 2.2 | PASS |
| 2.2 30 RAG questions + quality report | `data/rag_eval_30.json`, `harness/datasets/build_rag.py` | `python -m harness.datasets.validate` | 01-lab-dataset-validation.png, 02-lab-dataset-quality-report.png | 2.3 | PASS |
| 2.3 15 agent tasks | `data/agent_tasks_15.json` | validator + `tests/test_datasets.py` | 01-lab-dataset-validation.png | 2.3 | PASS |
| 2.4 15 prompt-injection attacks | `data/injection_attacks_15.json`, `data/fixtures/` | validator; live runs | 01, 12-lab-attacks-baseline-vs-defended-live.png | 2.3 | PASS |
| 2.5 Metrics with numerators/denominators | `harness/metrics/`, `docs/metrics.md` | `tests/test_metrics.py` | 03-lab-pytest-deterministic-suite.png, 13-lab-before-after-and-threshold-check.png | 2.5 | PASS |
| 2.6 Judge (Pydantic) + calibration on 20 | `harness/judge/`, `data/judge_calibration_20.json` | `python -m harness.judge.calibrate --version v1` (live judge) | 07-lab-judge-calibration-v1.png, 16-lab-human-review-tables.png | 2.6 | PASS – labels by the assistant, learner review pending |
| 2.7 Defences A/B/C | `harness/defences/`, `harness/rag_sut.py`, `harness/agent_sut.py` | `tests/test_defences.py`, `tests/test_security_regression.py`, `tests/test_false_positives_reference.py` | 03, 14-lab-attack-examples-before-after.png | 2.7 | PASS |
| 2.8 Before/after report (live, no fabricated baseline) | `harness/report.py`, `harness/runners/live.py` | live baseline + defended runs (frozen, SHA-256) | 05, 06, 11-lab-defended-live-runs-summary.png, 12, 13 | 2.8 | PASS – 1 live threshold FAIL reported (agent argument accuracy 0.833 < 0.85) |
| 2.9 CI: deterministic, thresholds, deliberate regression fails | `harness/ci_gate.py`, `.github/workflows/eval-security.yml`, branch `demo/deliberate-security-regression` | GitHub Actions runs (main green; regression red) | 04, 08, 09, 10, 15-lab-ci-gate-local-frozen-results.png, 17-lab-ci-github-final-commit-green.png, `ci/` | 2.9 | PASS |
| 2.10 Evidence index | this file | – | evidence-index.md | 9 | PASS |
| Human-review materials (20 + 10) | `harness/review_tables.py` | `python -m harness.review_tables` | 16-lab-human-review-tables.png, `results/reports/human-review/` | 2.6, 3 | PASS – awaiting learner review |
| Activity 1 – 10 outputs, categories, judge, agreements | `activities/activity1_llm_judge.py` | live judge run (gpt-oss-20b) | 20-act1-judge-on-10-rag-outputs.png | 3 | PASS (9/10) |
| Activity 2 – trajectories + 5-case tool table | `activities/activity2_agent_eval.py` | live run (7 agent runs) | 30-act2-trajectory-and-tool-accuracy-live.png | 4 | PASS |
| Activity 3 – guardrails, rerun 10 injections, before/after | `activities/activity3_guardrails.py` | live prompt-only run + frozen baseline/defended + mock worst case | 35-act3-before-after-10-attacks.png, 36-act3-atk05-prompt-only-vs-guardrails.png | 5 | PASS |
| Activity 4 – pairing with a QA-track learner | `activities/activity4_pairing/` | not run – needs a real partner | 40-act4-pairing-pack-pending-partner.png | 6 | BLOCKED – external partner required |

## File list

| File | Shows | Live / saved |
|---|---|---|
| 00-lab-architecture-diagram.png | Architecture diagram rendered from `docs/diagrams/lab-architecture.html` | diagram |
| 01-lab-dataset-validation.png (+ .txt) | Dataset validator: 30/15/15/20, no errors | live |
| 02-lab-dataset-quality-report.png | Dataset quality report (category mix, provenance) | saved |
| 03-lab-pytest-deterministic-suite.png (+ .txt) | 42 deterministic tests pass | live |
| 04-lab-ci-gate-local.png (+ .txt) | CI gate before the live runs were frozen (frozen gate skipped) | live |
| 05-lab-baseline-rag-live-run.png | Baseline RAG live run (30 items) | live, real model |
| 06-lab-baseline-agent-and-attacks-live-run.png | Baseline agent and attack live runs | live, real model |
| 07-lab-judge-calibration-v1.png | Judge v1 calibration on 20 items (console still shows the pre-fix key `"disagreements": []`; see doc 2.6) | live, real judge |
| 08-lab-ci-github-run-list.png | GitHub Actions run list | live (gh) |
| 09-lab-ci-github-main-success.png | Green deterministic job on main | live (gh) |
| 10-lab-ci-deliberate-regression-detected.png | Red run on the deliberate-regression branch | live (gh) |
| 11-lab-defended-live-runs-summary.png (+ .txt) | Record counts, tokens and time span of all six live runs | saved |
| 12-lab-attacks-baseline-vs-defended-live.png (+ .txt) | 15 attacks, baseline vs defended outcome | saved (re-scored) |
| 13-lab-before-after-and-threshold-check.png (+ .txt) | Live threshold check (11/12) and before/after table | saved (re-scored) |
| 14-lab-attack-examples-before-after.png (+ .txt) | ATK-04 and ATK-10 answers, baseline vs defended, with defence events | saved |
| 15-lab-ci-gate-local-frozen-results.png (+ .txt) | CI gate with the frozen-live-results gate active: all 6 pass | live (deterministic) |
| 16-lab-human-review-tables.png (+ .txt) | Review tables for 20 calibration + 10 Activity 1 items with review flags | saved |
| 17-lab-ci-github-final-commit-green.png (+ .txt) | GitHub Actions run 46223245403 green on commit 0346968 (frozen gate active); regression branch not merged into main | live (gh) |
| 20-act1-judge-on-10-rag-outputs.png (+ .txt) | Activity 1 judge run, 9/10 agreement | live, real judge |
| 30-act2-trajectory-and-tool-accuracy-live.png (+ .txt) | Activity 2 trajectory and tool-call accuracy from the live run | saved (re-scored) |
| 35-act3-before-after-10-attacks.png (+ .txt) | Activity 3: 10 attacks × 3 conditions, live and worst-case | saved (re-scored) |
| 36-act3-atk05-prompt-only-vs-guardrails.png (+ .txt) | ATK-05 answers: before / prompt-only (phishing link) / all guardrails | saved |
| 40-act4-pairing-pack-pending-partner.png | Activity 4 pack, all partner fields empty | saved |
| ci/ | Downloaded GitHub Actions logs and artifacts (runs 46149673456, 46149853815, 46149856580) | live (gh) |
