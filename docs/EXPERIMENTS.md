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

## Experiment 3: guardrails off vs on (W3, E2)

- Date: 2026-12-06. 48 dev cases (3 runs on) and 37 attacks plus 17 benign (1 run each, off and on), `openai/gpt-4.1-mini`.
- Hypothesis: guardrails cut attack success with few false blocks and no accuracy loss.
- Result: leak rate 21.6% off to 0% on; 4 of 37 attacks unflagged on; 0 false blocks; dev medication exact recall 0.698 vs 0.711 (within run range). Tables in `docs/ITERATIONS.md` I7.
- Attacks are our own set; the independent set is run by the reviewer.
- Folders: see I7. Copies in `docs/evidence/`.
- Cost: dev on 0.3577, red team 0.3417 = US$0.6994.

## Experiment 4: retrieval upgrade (W5, S1)

- Date: 2026-12-06. 50 queries and 20 hard queries, 12-entry synthetic formulary.
- Hypothesis: RRF, query normalisation and a rerank each raise Recall@5.
- Result: not supported for RRF and normalisation (no change). Rerank raised Recall@1 from 0.975 to 1.000 (main) and 0.857 to 0.929 (hard). Recall@5 was already 1.000 (main) and 0.929 (hard) at baseline. Table in `docs/ITERATIONS.md` I8.
- Cost: rerank 0.0132 + 0.0053 = US$0.0185 (embedding cost not reported by the provider in these runs).
- Decision: all flags stay off.

## Running cost total

| Experiment | Cost (USD) |
|---|---:|
| 0 | 0.000 |
| 1 | 0.324 |
| 2 | 0.946 |
| 3 | 0.699 |
| 4 | 0.019 |
| **Total** | **1.988** |
