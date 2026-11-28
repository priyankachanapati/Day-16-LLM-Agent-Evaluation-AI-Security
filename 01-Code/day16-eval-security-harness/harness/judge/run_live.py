"""Run the calibrated groundedness judge (prompt v1) on every ANSWERED live RAG output of one system.

    python -m harness.judge.run_live --system baseline|defended

Context = the chunks that system actually gave the LLM. Output: results/live/<system>/rag-judge.jsonl (resumable).
Refusals and withheld answers are not judged (no claims to ground); they are scored by code.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from src.ingestion import chunk_documents, load_documents  # noqa: E402

from .. import config
from ..llm import QuotaExhausted
from .judge import GroundednessJudge
from .prompts import PROMPTS


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=["baseline", "defended"], required=True)
    ap.add_argument("--version", default="v1", choices=sorted(PROMPTS))
    a = ap.parse_args(argv)
    config.require_groq_key()
    chunks = {c.chunk_id: c for c in chunk_documents(load_documents(config.POLICY_DIR), 800, 150)}
    base = config.RESULTS / "live" / a.system
    recs = [json.loads(x) for x in (base / "rag.jsonl").read_text().splitlines()]
    out = base / "rag-judge.jsonl"
    done = {json.loads(x)["id"] for x in out.read_text().splitlines()} if out.exists() else set()
    judge = GroundednessJudge(PROMPTS[a.version], a.version)
    try:
        for r in recs:
            if r["status"] != "answered" or r["id"] in done:
                continue
            ctx = [
                {"chunk_id": c, "policy_id": chunks[c].metadata["policy_id"], "text": chunks[c].text} for c in r["context_ids"]
            ]
            v = judge.judge(r["question"], ctx, r["answer"])
            with out.open("a") as fh:
                fh.write(json.dumps({"id": r["id"], **v}, ensure_ascii=False) + "\n")
            print(f"  {r['id']} {v['verdict']:<9} {'; '.join(v['notes'])[:80]}", flush=True)
            time.sleep(2)
    except QuotaExhausted as exc:
        print(f"STOPPED: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
