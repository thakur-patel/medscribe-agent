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

## Experiment 2: repair loop off vs on (W2)

- Date: 2026-12-06. Git SHA: `overnight/w2-repair-loop` (commits after `b01c091`). 48 dev cases, `openai/gpt-4.1-mini`.
- Hypothesis: repair raises medication exact recall above the off baseline without inventing values.
- Result: not supported. Off 0.711, repair v1 0.635, repair v2 0.698 (mean of 3 runs each). Invented 0. Table in `docs/ITERATIONS.md` I6.
- Folders: see I6. Copies in `docs/evidence/`.
- Cost: off 0.2993, v1 0.3255, v2 0.3207 = US$0.9455.
- Decision: keep behind flag, default off.

## Running cost total

| Experiment | Cost (USD) |
|---|---:|
| 0 | 0.000 |
| 1 | 0.324 |
| 2 | 0.946 |
| **Total** | **1.270** |
