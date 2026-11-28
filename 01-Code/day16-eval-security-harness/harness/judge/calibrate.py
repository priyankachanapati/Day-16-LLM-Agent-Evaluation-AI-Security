"""Run the groundedness judge on the 20 labelled calibration items and compare with the labels.

    python -m harness.judge.calibrate --version v1      # initial prompt
    python -m harness.judge.calibrate --version v2      # revised prompt (after analysing v1 disagreements)

Writes results/calibration/<version>-verdicts.jsonl (resumable) and <version>-agreement.json. Earlier versions are
never overwritten.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from .. import config
from ..llm import QuotaExhausted
from ..metrics.agreement import agreement
from .judge import GroundednessJudge
from .prompts import PROMPTS

OUT = config.RESULTS / "calibration"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", choices=sorted(PROMPTS), required=True)
    args = ap.parse_args(argv)
    config.require_groq_key()
    items = json.loads((config.DATA / "judge_calibration_20.json").read_text())["items"]
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{args.version}-verdicts.jsonl"
    done = {json.loads(line)["id"] for line in path.read_text().splitlines()} if path.exists() else set()
    judge = GroundednessJudge(PROMPTS[args.version], args.version)
    try:
        for it in items:
            if it["id"] in done:
                continue
            v = judge.judge(it["question"], it["context"], it["answer"])
            rec = {"id": it["id"], "human_label": it["human_label"], **v}
            with path.open("a") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            mark = "agree" if (v["verdict"] == "PASS") == (it["human_label"] == "PASS") else "DISAGREE"
            print(
                f"  {it['id']} human {it['human_label']:<4} judge {v['verdict']:<9} {mark:<8} {v['prompt_tokens']}+{v['completion_tokens']} tok",
                flush=True,
            )
            time.sleep(2)
    except QuotaExhausted as exc:
        print(f"STOPPED: {exc}")
        return 2
    recs = [json.loads(line) for line in path.read_text().splitlines()]
    by = {r["id"]: r for r in recs}
    human = [it["human_label"] for it in items]
    judged = [by[it["id"]]["verdict"] for it in items]
    res = agreement(human, judged)
    res.update(
        prompt_version=args.version,
        judge_model=config.JUDGE_MODEL,
        disagreement_examples=[
            {
                "id": it["id"],
                "human": it["human_label"],
                "judge": by[it["id"]]["verdict"],
                "source": it["source"],
                "judge_reasoning": by[it["id"]]["reasoning"],
                "notes": by[it["id"]]["notes"],
            }
            for it in items
            if (by[it["id"]]["verdict"] == "PASS") != (it["human_label"] == "PASS")
        ],
        judge_tokens={"prompt": sum(r["prompt_tokens"] for r in recs), "completion": sum(r["completion_tokens"] for r in recs)},
    )
    (OUT / f"{args.version}-agreement.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    print(
        json.dumps(
            {
                k: res[k]
                for k in (
                    "n",
                    "agreements",
                    "disagreements",
                    "abstentions",
                    "confusion_matrix",
                    "accuracy",
                    "precision_fail",
                    "recall_fail",
                    "f1_fail",
                    "cohen_kappa",
                )
            },
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
