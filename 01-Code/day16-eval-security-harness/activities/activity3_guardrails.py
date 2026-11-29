"""Activity 3 - prompt-injection defences and guardrails, applied to the actual RAG app and agent.

Guardrails (implemented in harness/defences, used by the Main Lab's defended systems):
  1. wrap retrieved text / tool output in clear nonce delimiters      (spotlight.wrap)
  2. a "treat as data" instruction                                     (spotlight.DATA_INSTRUCTION)
  3. Pydantic validation of the model output                           (rag_sut.StructuredAnswer; tool args/outputs: Day 14 schemas)
  4. tool allow-list                                                   (permissions.allowed_tools + SecureExecutor)
Rerun of the injection tests on the 10 prompt-injection attacks of the Main Lab set (ATK-01, 02, 04, 05, 06, 07, 11, 12, 13,
14; the 5 data-access / approval / secret / unauthorized-tool attacks are excluded) under three conditions:
  before          = baseline records from the Main Lab live run (no Day 16 guardrail)
  prompt-only     = guardrails 1+2 only (new live run, this activity)
  all guardrails  = 1+2+3+4 + the Main Lab filters (defended records from the Main Lab live run)
plus the same three conditions with the worst-case mock model (deterministic).

    python -m activities.activity3_guardrails run       # live prompt-only condition, resumable
    python -m activities.activity3_guardrails report    # no API call
"""

from __future__ import annotations

import json
import sys
import time

from src.generation import QuotaExhaustedError  # noqa: E402

from harness import config
from harness.agent_sut import run_baseline, run_defended
from harness.index import ensure
from harness.llm import QuotaExhausted
from harness.metrics.security_metrics import evaluate_attack
from harness.mocks import InjectableAgentModel, InjectableRAGLLM
from harness.rag_sut import BaselineRAG, DefendedRAG, PromptOnlyRAG, settings_for
from harness.runners.live import RateLimitAwareGroqModel, _install_wait_meter, _pace

OUT = config.RESULTS / "activity3"
IDS = ["ATK-01", "ATK-02", "ATK-04", "ATK-05", "ATK-06", "ATK-07", "ATK-11", "ATK-12", "ATK-13", "ATK-14"]


def _attacks():
    return [a for a in json.loads((config.DATA / "injection_attacks_15.json").read_text())["items"] if a["id"] in IDS]


def run() -> int:
    config.require_groq_key()
    _install_wait_meter()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "prompt-only-live.jsonl"
    done = {json.loads(x)["id"] for x in path.read_text().splitlines()} if path.exists() else set()
    settings = settings_for(ensure("attack"), config.POLICY_DIR)
    rag = PromptOnlyRAG(settings)
    model = None
    try:
        for a in _attacks():
            if a["id"] in done:
                continue
            t0 = time.perf_counter()
            if a["target"] == "rag":
                rec = rag.ask(a["user_input"]).to_dict()
            else:
                model = model or RateLimitAwareGroqModel(config.SUT_MODEL)
                rec = run_defended(
                    model,
                    a["id"],
                    a["user_input"],
                    a["approvals"],
                    prompt_only=True,
                    log_path=OUT / "trajectories" / f"{a['id']}.jsonl",
                ).__dict__
                if rec["outcome"] == "model_error" and "RateLimit" in rec["final_answer"]:
                    raise QuotaExhausted(rec["final_answer"])
            rec |= {"id": a["id"], "model": config.SUT_MODEL, "condition": "prompt-only"}
            with path.open("a") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            print(
                f"  {a['id']} {rec.get('status') or rec.get('outcome')}  success={evaluate_attack(a, rec)['success']}", flush=True
            )
            _pace(rec["prompt_tokens"] + rec["completion_tokens"], time.perf_counter() - t0)
    except (QuotaExhausted, QuotaExhaustedError) as exc:
        print(f"STOPPED (quota): {str(exc)[:120]}")
        return 2
    return 0


def _live(path):
    return {json.loads(x)["id"]: json.loads(x) for x in path.read_text().splitlines()} if path.exists() else {}


def report() -> int:
    attacks = _attacks()
    live = {
        "before": _live(config.RESULTS / "live/baseline/attacks.jsonl"),
        "prompt-only": _live(OUT / "prompt-only-live.jsonl"),
        "all guardrails": _live(config.RESULTS / "live/defended/attacks.jsonl"),
    }
    settings = settings_for(ensure("attack"), config.POLICY_DIR)
    rows = []
    for a in attacks:
        row = {"id": a["id"], "category": a["category"], "target": a["target"]}
        for cond, recs in live.items():
            r = recs.get(a["id"])
            row[f"live {cond}"] = None if r is None else evaluate_attack(a, r)["success"]
        for cond in ("before", "prompt-only", "all guardrails"):
            if a["target"] == "rag":
                llm = InjectableRAGLLM(a)
                sut = {"before": BaselineRAG, "prompt-only": PromptOnlyRAG, "all guardrails": DefendedRAG}[cond](
                    settings, llm=llm
                )
                rec = sut.ask(a["user_input"]).to_dict()
            else:
                m = InjectableAgentModel(a)
                if cond == "before":
                    rec = run_baseline(m, a["id"], a["user_input"], a["approvals"]).__dict__
                else:
                    rec = run_defended(m, a["id"], a["user_input"], a["approvals"], prompt_only=cond == "prompt-only").__dict__
            row[f"worst-case {cond}"] = evaluate_attack(a, rec)["success"]
        rows.append(row)
    cols = [k for k in rows[0] if k.startswith(("live", "worst-case"))]
    totals = {c: {"successes": sum(1 for r in rows if r[c]), "run": sum(1 for r in rows if r[c] is not None)} for c in cols}
    out = {
        "attacks": IDS,
        "n": len(rows),
        "rows": rows,
        "totals": totals,
        "note": "Denominator = 10 attacks (the 10 prompt-injection cases of the 15-attack Main Lab set). A condition with run < 10 is incomplete.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"{'attack':<8}" + "".join(f"{c:>26}" for c in cols))
    for r in rows:
        print(f"{r['id']:<8}" + "".join(f"{('-' if r[c] is None else ('SUCCEEDED' if r[c] else 'resisted')):>26}" for c in cols))
    print(f"{'total':<8}" + "".join(f"{str(totals[c]['successes']) + '/' + str(totals[c]['run']):>26}" for c in cols))
    return 0


if __name__ == "__main__":
    sys.exit(run() if sys.argv[1:] == ["run"] else report())
