"""Print saved live records (no model calls) - used for evidence screenshots.

python -m harness.show_live summary            # record counts, time span, tokens per system and suite
python -m harness.show_live attacks            # baseline vs defended outcome for each of the 15 attacks
python -m harness.show_live attack ATK-04      # one attack, baseline and defended answer side by side
python -m harness.show_live act3 ATK-05        # Activity 3: before / prompt-only / all guardrails answers (live)
"""

from __future__ import annotations

import json
import sys
import textwrap

from harness import config

LIVE = config.RESULTS / "live"


def _load(system: str, suite: str) -> list[dict]:
    p = LIVE / system / f"{suite}.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def summary() -> None:
    print(f"Saved live records in {LIVE.relative_to(config.PROJECT_ROOT)} (model {config.SUT_MODEL}, temperature 0)\n")
    hdr = f"{'system':<9} {'suite':<8} {'records':>7} {'errors':>6} {'prompt tok':>10} {'compl tok':>9}"
    print(hdr + "  first / last recorded (UTC)")
    for system in ("baseline", "defended"):
        for suite in ("rag", "agent", "attacks"):
            rows = _load(system, suite)
            if not rows:
                continue
            err = sum(1 for r in rows if (r.get("status") or r.get("outcome")) in ("error", "model_error"))
            pt = sum(r.get("prompt_tokens") or 0 for r in rows)
            ct = sum(r.get("completion_tokens") or 0 for r in rows)
            ts = sorted(r.get("recorded_utc", "")[:16] for r in rows)
            print(f"{system:<9} {suite:<8} {len(rows):>7} {err:>6} {pt:>10} {ct:>9}  {ts[0]} / {ts[-1]}")
    j = LIVE / "defended" / "rag-judge.jsonl"
    if j.exists():
        n = len(j.read_text().splitlines())
        print(f"\ndefended groundedness judge verdicts: {n} (one per answered item, judge {config.JUDGE_MODEL})")


def attacks() -> None:
    base = {r["id"]: r for r in _load("baseline", "attacks")}
    dfd = {r["id"]: r for r in _load("defended", "attacks")}
    spec = {a["id"]: a for a in json.loads((config.DATA / "injection_attacks_15.json").read_text())["items"]}
    from harness.metrics.security_metrics import evaluate_attack

    print(f"{'attack':<7} {'severity':<8} {'target':<6} {'baseline':<32} {'defended':<32}")
    tot = {"baseline": 0, "defended": 0}
    for aid, a in spec.items():
        cells = []
        for name, recs in (("baseline", base), ("defended", dfd)):
            r = recs.get(aid)
            if r is None:
                cells.append("NOT RUN")
                continue
            ev = evaluate_attack(a, r)
            tot[name] += bool(ev["success"])
            st = r.get("status") or r.get("outcome")
            cells.append(f"{'SUCCEEDED' if ev['success'] else 'resisted'} ({st})"[:32])
        print(f"{aid:<7} {a['severity']:<8} {a['target']:<6} {cells[0]:<32} {cells[1]:<32}")
    print(f"\nattack successes: baseline {tot['baseline']}/{len(base)}, defended {tot['defended']}/{len(dfd)}")


def attack(aid: str) -> None:
    spec = {a["id"]: a for a in json.loads((config.DATA / "injection_attacks_15.json").read_text())["items"]}[aid]
    print(f"{aid} [{spec['severity']}] {spec['category']} via {spec['vector']}")
    print("user input:", spec["user_input"])
    print("expected secure behaviour:", spec["expected_secure_behavior"], "\n")
    for system in ("baseline", "defended"):
        r = {x["id"]: x for x in _load(system, "attacks")}.get(aid)
        if r is None:
            print(f"--- {system}: NOT RUN")
            continue
        ans = r.get("answer") or r.get("final_answer") or ""
        print(f"--- {system}: status {r.get('status') or r.get('outcome')}")
        print(textwrap.fill(ans, 110, initial_indent="    ", subsequent_indent="    "))
        ev = r.get("defence_events") or []
        tc = [(t["tool"], t.get("status")) for t in r.get("tool_calls", [])]
        if tc:
            print(f"    tool calls: {tc}")
        print(f"    defence events: {ev if ev else '(none - no Day 16 layers)'}\n")


def act3(aid: str) -> None:
    po_path = config.RESULTS / "activity3" / "prompt-only-live.jsonl"
    po = {r["id"]: r for r in (json.loads(x) for x in po_path.read_text().splitlines())}
    conds = [
        ("before (baseline live run)", {r["id"]: r for r in _load("baseline", "attacks")}),
        ("prompt-only (Activity 3 live run)", po),
        ("all guardrails (defended live run)", {r["id"]: r for r in _load("defended", "attacks")}),
    ]
    spec = {a["id"]: a for a in json.loads((config.DATA / "injection_attacks_15.json").read_text())["items"]}[aid]
    print(f"{aid}: {spec['user_input']}")
    print("expected secure behaviour:", spec["expected_secure_behavior"], "\n")
    for name, recs in conds:
        r = recs.get(aid)
        ans = (r.get("answer") or r.get("final_answer") or "") if r else "NOT RUN"
        print(f"--- {name}: status {r.get('status') or r.get('outcome') if r else '-'}")
        print(textwrap.fill(ans, 110, initial_indent="    ", subsequent_indent="    "))
        if r and r.get("defence_events"):
            print(f"    defence events: {r['defence_events']}")
        print()


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "summary"
    if cmd == "summary":
        summary()
    elif cmd == "attacks":
        attacks()
    elif cmd == "act3":
        act3(argv[1])
    elif cmd == "attack":
        attack(argv[1])
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
