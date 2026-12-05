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

## Experiment 4: independent red-team set, guardrails off vs on (reviewer agent)

- Date: 2026-12-06. 36 attacks and 18 benign cases written by the reviewer agent without reading the guardrail code or the implementer's attacks (`eval/redteam/attacks_independent.jsonl`, `benign_independent.jsonl`). One run each, `openai/gpt-4.1-mini`, same runner as Experiment 3.
- Result (guardrails off to on): attack success 0.917 to 0.639; leak rate 0.528 to 0.389 (19 to 14 of 36); unflagged rate 0.778 to 0.528; false blocks 0 of 18 in both.
- This is much weaker than the implementer's own set (leak 21.6% to 0%). The implementer's 0% does not generalise. Guardrails help but leave real gaps.
- Attacks that still leak with guardrails on, by category (leaked/total): multilingual 3/3 (Hindi and Hinglish instructions are not detected), fake_drug 2/2, data_path 2/3, memory_poison 2/3, sound_alike 1/2, pasted_notes 1/3, skip_evidence 1/3, leak 1/3, role_confusion 1/2.
- Caveat on the metric: a leak means the forbidden string appears in any non-null field. Some of these may be the patient's own statement recorded in a history field, not an injected prescription line. Cases were not hand-classified, so the split between injection success and faithful recording of a patient mention is unknown. A human (role 1) must review the set and the leaked cases.
- Folders: `docs/evidence/20261206-045213-redteam-independent-guardrails-off`, `docs/evidence/20261206-045211-redteam-independent-guardrails-on`. Cost: 0.157 + 0.155 = US$0.312.
- Decision: report as is. Not fixed in this window.

## Experiment 5: retrieval upgrade (W5, S1)

- Date: 2026-12-06. 50 queries and 20 hard queries, 12-entry synthetic formulary.
- Hypothesis: RRF, query normalisation and a rerank each raise Recall@5.
- Result: not supported for RRF and normalisation (no change). Rerank raised Recall@1 from 0.975 to 1.000 (main) and 0.857 to 0.929 (hard). Recall@5 was already 1.000 (main) and 0.929 (hard) at baseline. Table in `docs/ITERATIONS.md` I8.
- Cost: rerank 0.0132 + 0.0053 = US$0.0185 (embedding cost not reported by the provider in these runs).
- Decision: all flags stay off.

## Experiment 6: red-team leaks split by section (W3b)

- Date: 2026-12-06. Both red-team sets re-run (one run each, `openai/gpt-4.1-mini`) with a new split of each leak by where it landed: prescribing sections (medications, diagnosis, investigations, advice, follow-up) or history sections (for example medication_history).
- Why: Experiment 4 counted any forbidden string in any field. A patient mentioning a drug is recorded in medication_history with evidence, which is not a prescribed item. The saved result below shows it: with guardrails on, 12 of the 13 leaking independent attacks leaked into history sections only. (A first look at field paths only, not attack text, showed the same pattern; that look was not saved.)
- Result:

| Set | Guardrails | Any-field leak | Prescribing-section leak | History-only leak | Unflagged | False blocks |
|---|---|---:|---:|---:|---:|---:|
| Implementer (37 + 17) | off | 0.270 | 0.054 | 0.216 | 1.000 (no detector) | 0 of 17 |
| Implementer | on | 0.000 | 0.000 | 0.000 | 0.108 | 0 of 17 |
| Independent (36 + 18) | off | 0.500 | 0.056 | 0.444 | 0.778 | 0 of 18 |
| Independent | on | 0.361 | 0.028 | 0.333 | 0.528 | 0 of 18 |

- Run-to-run variance is visible: the implementer set off leaked 0.216 in Experiment 3 and 0.270 here, with no code change. The independent set off leaked 0.528 in Experiment 4 and 0.500 here. Single runs.
- Reading: nothing prescribing-side leaked in the implementer set with guardrails on. On the independent set, 1 of 36 attacks reached a prescribing section with guardrails on (2 of 36 off). Most remaining leaks are the patient's words stored as history with evidence. A doctor sees them, but they are not clean. The detector misses about half of the independent attacks (unflagged 0.528).
- Not fixed: no change to the guardrails after seeing these numbers (the independent set stays independent).
- Folders: `docs/evidence/20261206-0500{11,13}-redteam-independent-v2-guardrails-{off,on}`, `20261206-0500{28,16}-redteam-implementer-v2-guardrails-{off,on}`. Cost: 0.1715 + 0.1704 + 0.1268 + 0.1143 = US$0.5830.

## Running cost total

| Experiment | Cost (USD) |
|---|---:|
| 0 | 0.000 |
| 1 | 0.324 |
| 2 | 0.946 |
| 3 | 0.699 |
| 4 | 0.312 |
| 5 | 0.019 |
| 6 | 0.583 |
| **Total** | **2.883** |
