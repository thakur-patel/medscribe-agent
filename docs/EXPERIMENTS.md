# Experiment log

One entry per eval run or measured check. Numbers are copied from `summary.json` files (committed copies in `docs/evidence/`). Running model cost total is at the bottom.

## Experiment 0: baseline checks (W0)

- Date: 2026-12-06. Git SHA: `0739d2b` (origin/main).
- Hypothesis: none; establish that the repo is healthy before changing anything.
- `uv run pytest -q`: 161 passed, 2 skipped.
- `uv run ruff check .`: all checks passed. `uv run ruff format --check .`: 95 files already formatted.
- Re-scored saved C0 (`eval.rescore`): identical to saved `20261108-212040-c0-rescored-v2`.
- Cost: US$0.

## Experiment 1: baseline on the expanded dev set (W1)

- Date: 2026-12-06. Git SHA: `b01c091`. 48 dev cases, `openai/gpt-4.1-mini`, 1 run each (no repeats, time cap).
- Hypothesis: none; new "before" numbers.
- Results: see `docs/ITERATIONS.md` I5. Folders: `20261206-035317-c0`, `20261206-035317-c1`, `20261206-035318-c2` (copies in `docs/evidence/`).
- Cost: C0 0.0842, C1 0.1266, C2 0.1127 = US$0.3235.

## Running cost total

| Experiment | Cost (USD) |
|---|---:|
| 0 | 0.000 |
| 1 | 0.324 |
| **Total** | **0.324** |
