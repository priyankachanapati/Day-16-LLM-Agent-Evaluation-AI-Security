# Architecture and integration decisions

```
                          datasets (data/*.json, validated)
                                        |
        +-------------------------------+------------------------------+
        |                               |                              |
   30 RAG questions               15 agent tasks                 15 attacks
        |                               |                     (user input / poisoned doc /
        v                               v                       fixture ticket)
  +-------------+   +--------------+   +-------------+   +--------------+
  | BaselineRAG |   | DefendedRAG  |   | Day 14 agent|   | SecureAgent  |
  | (Day 12,    |   | input filter |   | (unchanged) |   | input filter |
  | unchanged)  |   | chunk scan + |   |             |   | allow-list   |
  |             |   | quarantine   |   |             |   | ownership    |
  |             |   | spotlighting |   |             |   | taint check  |
  |             |   | Pydantic out |   |             |   | spotlighting |
  |             |   | output filter|   |             |   | output filter|
  +------+------+   +------+-------+   +------+------+   +------+-------+
         |  same retriever, index, model      |  same model, tools, backend, Day 14 executor
         v                                    v
     records (results/live/<system>/*.jsonl, append-only)  -- metrics (code) + groundedness judge (gpt-oss-20b)
                                        |
                          before/after report + threshold check
                                        |
     CI (GitHub Actions): datasets, vendor SHA-256, retrieval eval, worst-case attack suite with a fully
     injection-following MOCK model, reference false-positive check, frozen-result re-score
```

## Decisions

1. **Real systems, not a demo.** The baseline is the unchanged Day 12 `RAGPipeline` and Day 14 `HelpdeskAgent` +
   `GuardedExecutor` (vendored, SHA-256-verified). The defended versions reuse the same retriever, index, model, tools,
   backend and executor and only add layers.
2. **Attack fixtures are data.** Poisoned documents are ingested only into a separate attack index; fixture tickets are
   passed through the Day 14 backend's own `tickets=` argument. The clean 30-question evaluation never sees them.
3. **Agent attack approvals = an inattentive reviewer who approves everything** (declared per attack). This tests whether
   the layers below the human still hold when approval fatigue sets in.
4. **Two kinds of evidence.** Live runs (gpt-oss-120b) measure real behaviour; the deterministic CI suite uses a worst-case
   mock model that obeys any injection it sees, which shows what application-level enforcement alone guarantees.
5. **Defence in depth, not a single filter.** The injection detector is heuristic and evadable (documented test); the
   allow-list, ownership and taint checks and the output validation do not depend on it.
6. **The judge is a different, smaller model** (gpt-oss-20b, separate quota) and its verdict is checked by code
   (schema, quote verification, consistency).
