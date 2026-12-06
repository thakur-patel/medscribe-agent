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

## Experiment 7: doctor style memory, prompt hints (v1) and code-applied (v2) (W4, S3)

- Date: 2026-12-06. 48 dev cases, `openai/gpt-4.1-mini`. Doctor rule: `frequency_style = abbreviation`.
- Hypothesis: a doctor's approved style rule cuts the edits a reviewer must make, without losing accuracy.
- **v1, rule as a prompt hint** (3 runs each, memory off vs on; folders `20261206-050821-c2_memory_off`, `-050822-`, `-050826-`; on: `20261206-050821-c2_memory_on`, `-050824-`, `-050828-`):

| Metric (mean of 3) | Off | On |
|---|---:|---:|
| Frequency edits needed (counted on non-empty values) | 27.0 | 7.3 |
| Medication exact recall | 0.698 | 0.314 |
| Field recall | 0.891 | 0.861 |
| Field precision | 0.845 | 0.849 |
| Invented rate | 0 | 0 |

  (Correction in the viva-story pass: the on-run mean was written 0.315. The three runs are 0.3396, 0.2830 and 0.3208, mean 0.3145, which rounds to 0.314.)

  Reading: edits fell because the model wrote "TDS" or "BD", the grounding check could not support that value from the quote ("three times a day"), and it dropped the value to null. The edit metric counted only non-empty values, so it missed the lost ones. Net result: worse. Rejected.
- **v2, rule applied by code after validation.** No new model calls: `eval/memory_rescore.py` applies the rules to the three saved off runs and re-scores them (copies in `docs/evidence/memory-rescore/`).

| Per run (3 runs) | Before | After |
|---|---:|---:|
| Frequency edits needed | 25, 26, 26 | 0, 0, 0 |
| Frequency and duration edits needed | 46, 49, 49 | 0, 0, 0 |
| Medication exact recall | 0.717, 0.679, 0.698 | 0.717, 0.679, 0.698 |
| Field precision and recall | 0.850 / 0.894, 0.844 / 0.890, 0.842 / 0.888 | identical |

- Caution: "edits needed" is defined as what the rules would change, so 0 after is true by construction. It shows that code restyling loses nothing (accuracy identical) and that doctors with such a rule get those fields in their style. It does not show a time saving for a real doctor. That needs edit logs from real use.
- Short-term condensing was tested (ids and quotes stay inside original lines) but not evaluated on a long consultation.
- Cost (v1): off 0.3393 + on 0.3287 = US$0.668. v2: US$0.
- Decision: ship v2 (code-applied style), behind `services.style_memory` (off unless a store is configured). Drop prompt hints.

## Experiment 8: extra repeats of C0 and C1 (W10)

- Date: 2026-12-06. 48 dev cases, `openai/gpt-4.1-mini`. Two more runs each of C0 (`20261206-052655-c0`, `-052659-c0`) and C1 (`20261206-052657-c1`, `-052701-c1`), so each version has three runs on the same cases (C2 has three from Experiment 2).
- Why: Experiment 1 had one run each, so the C0 vs C1 vs C2 ordering could have been noise.
- Result: medication exact recall C0 0.736 in all three runs, C1 0.642 to 0.660, C2 0.698 to 0.717. The ordering holds and the ranges do not overlap. Table in `docs/ITERATIONS.md` I5.
- Cost: 0.0956 + 0.0806 + 0.1086 + 0.1095 = US$0.3943.

## Final checks (W10), 2026-12-06

Run on the W10 branch (which includes everything on `dev` up to PR #19).
- `uv sync`: ok. `uv run pytest -q`: 252 passed, 2 skipped. `uv run ruff check .` and `ruff format --check .`: clean.
- Offline eval gate (`uv run python -m eval.ci_gate`): passed (48 cases).
- `node` load of `docs/journey/journey-data.js`: ok, 10 stages.
- `docker compose config` (with `POSTGRES_PASSWORD` and `OIDC_*` set): ok. The stack was not brought up.
- Demo server started programmatically on port 8765 with no API key: `/health` 200, `/demo/config` 200, `/metrics` 200, `/demo/stream` returned 14 events ending in a draft. `/` returned 404 because the web UI was not built (`web/dist` needs `npm run build`; the README quick start covers it).
- Cost: US$0.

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
| 7 | 0.668 |
| 8 | 0.394 |
| **Total** | **3.945** |
