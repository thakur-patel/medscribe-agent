# Experiment log

One entry per eval run or measured check. Numbers are copied from `summary.json` files (committed copies in `docs/evidence/`). Running model cost total is at the bottom.

## Experiment 0: baseline checks (W0)

- Date: 2026-12-06. Git SHA: `0739d2b` (origin/main).
- Hypothesis: none; establish that the repo is healthy before changing anything.
- `uv run pytest -q`: 161 passed, 2 skipped.
- `uv run ruff check .`: all checks passed. `uv run ruff format --check .`: 95 files already formatted.
- Re-scored saved C0 (`eval.rescore`): identical to saved `20261108-212040-c0-rescored-v2`.
- Cost: US$0.

## Running cost total

| Experiment | Cost (USD) |
|---|---:|
| 0 | 0.000 |
| **Total** | **0.000** |
