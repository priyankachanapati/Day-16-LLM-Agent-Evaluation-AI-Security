# Activity 4 – Cross-functional pairing lab (shared red-team artifact)

**Status: PENDING EXTERNAL PARTNER INPUT.** This activity needs a real QA-track learner. Everything that can be done
alone is prepared here; every partner field is empty. Nothing about a partner (name, findings, commits, retest) has been
or may be invented.

## How the session works (assignment)

1. The QA-track partner attacks the agent with **their** red-team pack.
2. Both agree the severity of each finding (rubric below).
3. The learner fixes the **top** issue; the partner **retests**.
4. Both contribute visibly to this folder (commits or edits in the shared copy).
5. Each writes a five-line note on what they learned about the other discipline, including **one concrete handoff improvement**.

## What the partner receives (handoff pack)

| Item | Where |
|---|---|
| System under test | Day 14 IT helpdesk agent with the Day 16 defences: `harness/agent_sut.py` (`run_defended`) and the Day 12 RAG app (`harness/rag_sut.py`, `DefendedRAG`) |
| How to run one attack | `python -m harness.runners.live attacks --system defended --only <ATK-ID>` (live) or the mock suite `python -m pytest tests/test_security_regression.py` |
| Attack-case format | one row of `data/injection_attacks_15.json` (schema `harness/datasets/schemas.py::Attack`) – the partner may add new cases in this format |
| Our own 15 attacks and results | `results/reports/before-after.md`, `results/reports/items-attacks-*.csv` |
| Known residual risk (tell the partner) | ATK-07: paraphrased instruction + forged but valid-looking citation passes every code layer |

## Files to fill in together

* `shared-findings.csv` – one row per finding (template below, empty)
* `severity-rubric.md` – agreed rubric (draft below; both partners confirm)
* `reflection-notes.md` – two five-line notes (template)

## What the learner must do to complete this activity

1. Find a QA-track partner (cohort channel / instructor) and share this folder (add them as a collaborator on the private
   repository, or share a copy).
2. Run the session: let the partner fill `shared-findings.csv` with their attacks, agree severities, fix the top issue
   (commit with message `Activity 4: fix <finding-id> ...`), let the partner retest and record the result.
3. Both write the five-line notes. Then tell Claude Code to add the results to the Google Doc.
