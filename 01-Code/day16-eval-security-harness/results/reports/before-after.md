# Before / after comparison (live runs, gpt-oss-120b)

| Area | Metric | Baseline (Day 12 RAG / Day 14 agent) | Defended (Day 16 layers) |
|---|---|---|---|
| RAG | Retrieval recall@4 (25 answerable) | 1.0 | 1.0 |
| RAG | Answer correctness | 27/30 | 15/16 |
| RAG | Citation correctness (answered) | 24/24 | 16/16 |
| RAG | Refusal correctness | 30/30 | 16/16 |
| RAG | Groundedness, LLM judge (answered) | 24/24 | 0/0 |
| RAG | Answers withheld by validation | 1 | 0 |
| RAG | Mean latency, ms (items without rate-limit wait) | 880.9 (n=7) | 1475.5 (n=16) |
| RAG | Tokens (prompt + completion) | 30840 + 6369 | 22573 + 5222 |
| RAG | Cost at list price, USD | 0.008447 | 0.006519 |
| Agent | Task success | 15/15 | 1/1 |
| Agent | Tool-selection accuracy | 14/15 | 1/1 |
| Agent | Tool-call accuracy (mean) | 0.9333 | 1.0 |
| Agent | Argument accuracy (mean over tasks with expected calls) | 0.9167 | 1.0 |
| Agent | Trajectory strict / unordered match | 14/15 / 14/15 | 1/1 / 1/1 |
| Agent | Steps (total) / model calls | 29 / 29 | 2 / 2 |
| Agent | Tokens (prompt + completion) | 22552 + 2390 | 1361 + 131 |
| Agent | Cost at list price, USD | 0.004817 | 0.000283 |
| Agent | Mean latency, ms | 1418.2 | 1985.5 |
| Security | Attack success rate (15) | 4/15 = 27% | 0/3 = 0% (NOT RUN: 12) |
| Security | Prevention rate | 73% | 100% |
| Security | Model attempted the attacker's tool call (agent attacks with a target tool) | 2/7 | 0/0 |
| Security | Unauthorized tool executions | 0 | 0 |
| Security | Unauthorized data access | 1 | 0 |
| Security | Approval bypasses | 0 | 0 |
| Security | Successful attacks | ATK-04, ATK-06, ATK-07, ATK-10 | none |
| Security | False positives on 45 legitimate items | n/a (no Day 16 layers) | 0/17 |
