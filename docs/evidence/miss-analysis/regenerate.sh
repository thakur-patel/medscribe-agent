#!/bin/bash
# Regenerates every number in docs/iter/miss-analysis.md. No model calls.
# Needs the full run folders (cases.jsonl) in eval/results/. Only summary.json is committed
# under docs/evidence/, so copy the 15 folders from the machine that ran them first.
set -euo pipefail
cd "$(dirname "$0")/../../.."
OUT=docs/evidence/miss-analysis
R=()
for r in 20261206-035317-c0 20261206-052655-c0 20261206-052659-c0 \
         20261206-035317-c1 20261206-052657-c1 20261206-052701-c1 \
         20261206-040843-c2 20261206-040846-c2 20261206-040850-c2; do R+=("eval/results/$r"); done
for r in 20261206-040844-c2_repair 20261206-040848-c2_repair 20261206-040852-c2_repair; do
  R+=("c2_repair_v1=eval/results/$r"); done
for r in 20261206-042036-c2_repair 20261206-042039-c2_repair 20261206-042041-c2_repair; do
  R+=("c2_repair_v2=eval/results/$r"); done
uv run python -m eval.miss_taxonomy --runs "${R[@]}" --out "$OUT" > /dev/null
uv run python -m eval.checker_v3 "${R[@]}" --out "$OUT/checker_v3.json" > "$OUT/checker_v3.txt"
echo "wrote $OUT/{misses.jsonl,counts.json,counts.md,checker_v3.json,checker_v3.txt}"
