"""Print the saved Activity 1 table (no API call)."""

import json

from harness import config

s = json.loads((config.RESULTS / "activity1" / "summary.json").read_text())
rows = [json.loads(x) for x in (config.RESULTS / "activity1" / "judge-verdicts.jsonl").read_text().splitlines()]
print(f"{'ID':<7} {'human':<5} {'judge':<6} {'agree':<8} {'cat':<6} one-line human reason")
for r in rows:
    print(
        f"{r['id']:<7} {r['human_label']:<5} {r['judge']['verdict']:<6} {'yes' if r['agree'] else 'NO':<8} {','.join(r['failure_categories']) or '-':<6} {r['human_reason'][:105]}"
    )
print()
for c, d in s["failure_categories"].items():
    print(f"{c}: {d['description'][:95]} -> {d['outputs']}")
a = s["agreement"]
print(
    f"\nJudge ({s['judge_model']}, category {s['judged_category']}): agreements {a['agreements']}/{s['n_outputs']}, accuracy {a['accuracy']}, "
    f"precision(FAIL) {a['precision_fail']}, recall(FAIL) {a['recall_fail']}, kappa {a['cohen_kappa']}; disagreement: {[d['id'] for d in s['disagreements']]}"
)
