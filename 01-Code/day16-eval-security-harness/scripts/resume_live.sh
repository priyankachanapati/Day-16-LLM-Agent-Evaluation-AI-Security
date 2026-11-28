#!/usr/bin/env bash
# Finish every live run that the Groq daily token quota interrupted. Each runner is resumable and append-only:
# it skips recorded items, and exits 2 when the quota is exhausted; this loop then waits 10 minutes and tries again.
#   DAY16_ENV_FILE=/path/to/.env bash scripts/resume_live.sh
set -u
cd "$(dirname "$0")/.."
PY=.venv/bin/python
LOG=results/live/resume-loop.log
step() { # name, command...
  local name=$1; shift
  while true; do
    echo "[$(date -u +%FT%TZ)] $name: start" | tee -a "$LOG"
    "$@" 2>&1 | tee -a "$LOG"
    rc=${PIPESTATUS[0]}
    if [ "$rc" -eq 0 ]; then echo "[$(date -u +%FT%TZ)] $name: complete" | tee -a "$LOG"; return 0; fi
    if [ "$rc" -ne 2 ]; then echo "[$(date -u +%FT%TZ)] $name: FAILED rc=$rc" | tee -a "$LOG"; return "$rc"; fi
    echo "[$(date -u +%FT%TZ)] $name: quota exhausted, waiting 600 s" | tee -a "$LOG"; sleep 600
  done
}
step "defended rag"      $PY -m harness.runners.live rag --system defended       || exit 1
step "defended agent"    $PY -m harness.runners.live agent --system defended     || exit 1
step "defended attacks"  $PY -m harness.runners.live attacks --system defended   || exit 1
step "judge defended"    $PY -m harness.judge.run_live --system defended         || exit 1
step "activity 2"        $PY -m activities.activity2_agent_eval run              || exit 1
step "activity 3"        $PY -m activities.activity3_guardrails run              || exit 1
echo "[$(date -u +%FT%TZ)] ALL LIVE RUNS COMPLETE" | tee -a "$LOG"
