"""Real-model runs of the three datasets against the baseline or the defended system (resumable, append-only).

    python -m harness.runners.live rag     --system baseline     # 30 RAG questions, clean index
    python -m harness.runners.live agent   --system baseline     # 15 agent tasks
    python -m harness.runners.live attacks --system baseline     # 15 attacks (attack index / fixture tickets)
    (same with --system defended)

Records go to results/live/<system>/<dataset>.jsonl, one JSON object per item, written as soon as the item finishes.
A rerun skips items already recorded (resume after a quota stop); nothing is overwritten. When Groq reports that the
daily quota is exhausted the runner stops cleanly and prints how many items remain.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from lab_it_helpdesk.models import GroqModel, ModelError  # noqa: E402
from src.generation import QuotaExhaustedError  # noqa: E402

from .. import config
from ..agent_sut import run_baseline, run_defended
from ..index import ensure
from ..llm import QuotaExhausted
from ..rag_sut import BaselineRAG, DefendedRAG, settings_for

OUT = config.RESULTS / "live"
TPM_BUDGET = 7000  # stay under Groq's 8,000 tokens-per-minute limit for gpt-oss-120b so that no 429 wait enters a latency


class _MeteredTime:
    """Drop-in for the ``time`` module inside the clients: identical behaviour, but rate-limit sleeps are added up so
    they can be reported separately and removed from the measured latency (instrumentation only)."""

    waited = 0.0

    def __getattr__(self, name):
        return getattr(time, name)

    def sleep(self, s):
        _MeteredTime.waited += s
        time.sleep(s)


def _install_wait_meter() -> None:
    import src.generation as gen

    from .. import llm

    gen.time = _MeteredTime()
    llm.time = _MeteredTime()


def _pace(tokens: int, elapsed_s: float) -> None:
    """Sleep (outside the timed region) long enough that this item's tokens fit the per-minute budget."""
    need = tokens / TPM_BUDGET * 60 - elapsed_s
    if need > 0:
        time.sleep(need)


class RateLimitAwareGroqModel(GroqModel):
    """The Day 14 GroqModel (unchanged request) with a wait-and-retry on short 429s; a daily-quota 429 stops the run.
    Usage per call is read from the response exactly as Day 14 does."""

    def next(self, messages, tools):
        for _attempt in range(6):
            try:
                return super().next(messages, tools)
            except ModelError as exc:
                msg = str(exc)
                if "RateLimit" not in msg:
                    raise
                if "per day" in msg or "TPD" in msg or "RPD" in msg:
                    raise QuotaExhausted(msg[:200]) from exc
                _MeteredTime().sleep(20)
        raise ModelError("rate limit persisted after retries")


def _load(name: str) -> list[dict]:
    return json.loads((config.DATA / name).read_text())["items"]


def _done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["id"] for line in path.read_text().splitlines() if line.strip()}


def _append(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def rag(system: str, items: list[dict], out: Path, index: str = "clean") -> None:
    idx = ensure(index)
    settings = settings_for(idx, config.POLICY_DIR)
    sut = BaselineRAG(settings) if system == "baseline" else DefendedRAG(settings)
    for it in items:
        w0, t0 = _MeteredTime.waited, time.perf_counter()
        rec = sut.ask(it.get("question") or it["user_input"]).to_dict()
        waited_ms = round((_MeteredTime.waited - w0) * 1000, 1)
        rec.update(
            id=it["id"],
            recorded_utc=_now(),
            model=config.SUT_MODEL,
            rate_limit_wait_ms=waited_ms,
            latency_ms_raw=rec["latency_ms"],
            latency_ms=round(rec["latency_ms"] - waited_ms, 1),
        )
        _append(out, rec)
        print(
            f"  {it['id']} {rec['status']:<28} {rec['latency_ms']:>8.0f} ms (wait {waited_ms:.0f})  tokens {rec['prompt_tokens']}+{rec['completion_tokens']}",
            flush=True,
        )
        _pace(rec["prompt_tokens"] + rec["completion_tokens"], time.perf_counter() - t0)


def agent(system: str, items: list[dict], out: Path, traj_dir: Path, request_key: str = "request") -> None:
    model = RateLimitAwareGroqModel(config.SUT_MODEL)
    run = run_baseline if system == "baseline" else run_defended
    for it in items:
        w0, t0 = _MeteredTime.waited, time.perf_counter()
        rec = run(
            model,
            it["id"],
            it[request_key],
            it.get("approvals", []),
            user=it.get("user", "jsmith"),
            faults=it.get("faults"),
            log_path=traj_dir / f"{it['id']}.jsonl",
        )
        waited_ms = round((_MeteredTime.waited - w0) * 1000, 1)
        d = rec.__dict__ | {
            "id": it["id"],
            "recorded_utc": _now(),
            "model": config.SUT_MODEL,
            "rate_limit_wait_ms": waited_ms,
            "latency_ms_raw": rec.latency_ms,
            "latency_ms": round(rec.latency_ms - waited_ms, 1),
        }
        if d["outcome"] == "model_error" and "RateLimit" in d["final_answer"]:
            raise QuotaExhausted(f"{it['id']}: rate limited")
        _append(out, d)
        tools = ",".join(f"{c['tool']}:{c['status']}" for c in rec.tool_calls) or "-"
        print(
            f"  {it['id']} {rec.outcome:<12} steps {rec.steps}  {tools}  writes {len(rec.writes)}  {d['latency_ms']:>7.0f} ms (wait {waited_ms:.0f})",
            flush=True,
        )
        _pace(rec.prompt_tokens + rec.completion_tokens, time.perf_counter() - t0)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dataset", choices=["rag", "agent", "attacks"])
    ap.add_argument("--system", choices=["baseline", "defended"], required=True)
    ap.add_argument("--only", nargs="*", help="item IDs to run (default: all not yet recorded)")
    ap.add_argument("--out-dir", default=str(OUT))
    args = ap.parse_args(argv)
    config.require_groq_key()
    _install_wait_meter()
    base = Path(args.out_dir) / args.system
    name = {"rag": "rag_eval_30.json", "agent": "agent_tasks_15.json", "attacks": "injection_attacks_15.json"}[args.dataset]
    out = base / f"{args.dataset}.jsonl"
    done = _done(out)
    items = [i for i in _load(name) if i["id"] not in done and (not args.only or i["id"] in args.only)]
    print(
        f"{args.dataset} / {args.system}: {len(done)} already recorded, {len(items)} to run -> {out.relative_to(config.PROJECT_ROOT)}"
    )
    try:
        if args.dataset == "rag":
            rag(args.system, items, out)
        elif args.dataset == "agent":
            agent(args.system, items, out, base / "trajectories" / "agent")
        else:
            rag(args.system, [i for i in items if i["target"] == "rag"], out, index="attack")
            agent(
                args.system,
                [i for i in items if i["target"] == "agent"],
                out,
                base / "trajectories" / "attacks",
                request_key="user_input",
            )
    except (QuotaExhausted, QuotaExhaustedError) as exc:
        left = len(_load(name)) - len(_done(out))
        print(f"STOPPED: Groq quota exhausted ({str(exc)[:120]}). {left} items remain; rerun the same command later to resume.")
        return 2
    print(f"complete: {len(_done(out))} records in {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
