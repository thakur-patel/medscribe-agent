# Task: miss analysis ("read the misses", I11)

Agent name: `miss-analysis`. Worktree `~/workspace/medscribe-miss-analysis-wt`, branch `iter/miss-analysis`. **Model spend cap: US$0. Make no real model calls.** Read `docs/agent-prompts/COMMON.md` first.

## Why

Three iterations in a row (I2 grounding, I3 workflow, I6 repair) added machinery and did not improve accuracy. On the 48 dev cases (mean of 3 runs), medication exact recall is C0 0.736, C1 0.648, C2 0.711, and C1 and C2 are **worse** than the plain baseline. Nobody has yet read the individual misses on the 48-case set. In I1 reading the misses showed the ruler was unfair, and that changed the story. We repeat that step now, before building anything new. The result also tells the next task (the agent team) where the loss really is, and gives the team honest answers for viva questions such as "why didn't the repair loop help?" and "why is C1 worse than C0?".

## Questions to answer

1. **Where is the loss?** For each medication attribute miss (medicine name, strength, dose, frequency, duration, route, instructions), put it in exactly one category:
   - `not_in_transcript`: the gold value is not actually said in the transcript (gold case problem or an inferable value).
   - `said_model_missed`: said by the doctor, the model left it empty.
   - `said_model_wrong`: the model produced a different value.
   - `dropped_by_postcheck`: the model had it right, and the post-check removed it (no evidence, unknown line ID, or speaker rule).
   - `dropped_by_validator`: grounding, numeric or field validators removed or blanked it (C1 and C2 only).
   - `matcher_too_strict`: the value is the same fact in other words and the checker did not match it.
   - `gold_questionable`: the gold value looks wrong or ambiguous (agent-drafted cases, not clinically reviewed).
   - `other`: with a one-line reason.
2. **Why is C1 below C0?** Count, case by case, what C1 and C2 lose compared with C0 and which component removed it (post-check, grounding, numeric validator, field validator, speaker rule). Use the drops recorded in the saved runs.
3. **Why did repair not help?** For the saved `c2_repair` v2 runs, which misses were in the repairable set (`strength`, `dose`, `frequency`, `duration`, `route`) and which were not (for example `medicine_name` or `instructions`)? How many repair proposals were applied, and how many of those matched gold? (`eval/repair_report.py` already prints part of this. Reuse it.)
4. **Is the ruler fair now?** Look for `matcher_too_strict` cases in the 48-case set. If there are many, propose a **checker v3** with strict rules kept for numbers and negation (see I1). If you implement it, do it as a **re-score of saved outputs** (no model calls), keep v2 as the default, and report both numbers side by side. Never replace v2 silently.
5. **Which cases need a clinician?** List the `gold_questionable` cases for the healthcare teammate, with the case ID, the transcript lines, the gold value, and why it looks wrong.

## Inputs (all saved, no model needed)

- 48-case runs, three each: C0 `20261206-035317-c0`, `20261206-052655-c0`, `20261206-052659-c0`; C1 `20261206-035317-c1`, `20261206-052657-c1`, `20261206-052701-c1`; C2 `20261206-040843-c2`, `20261206-040846-c2`, `20261206-040850-c2`; C2 repair v1 `20261206-040844-c2_repair`; v2 `20261206-042036-c2_repair` and two more. Check each folder in `eval/results/` and `docs/evidence/`. If a run is missing from `eval/results/`, use the copy in `docs/evidence/` and say so.
- Gold: `eval/golden/dev/*.jsonl` (`seed_cases.jsonl` 11 cases, `agent_cases_a.jsonl`, `agent_cases_b.jsonl`; 48 cases in total).
- Existing helpers: `eval/diagnose_c0_misses.py`, `eval/diagnose_c2.py`, `eval/repair_report.py`, `eval/checkers/`, `eval/rescore.py`.

## Work plan

1. Read the helpers above and `docs/ITERATIONS.md` I1, I5 and I6. Reproduce one known number first (for example the C0 mean 0.736) from the saved `summary.json` files to prove your reading of the data is right. Put that check in your doc.
2. Write `eval/miss_taxonomy.py`: a reproducible script (`uv run python -m eval.miss_taxonomy --runs <folders...> --out <dir>`) that reads saved runs and writes (a) a per-miss table (`misses.jsonl`: case ID, run, attribute, gold, predicted, category, component if dropped, the cited transcript line), and (b) a counts table by category and run. Be conservative: if a category cannot be decided by code, mark it `needs_review` and sort it by hand in the doc rather than guessing. Add `tests/test_miss_taxonomy.py` with a tiny synthetic run and gold file for each category.
3. Run it. **Read at least 40 misses by hand** (all categories, spread across C0, C1, C2) and correct the script where the code and your reading disagree. Record in the doc how many you read and how many you corrected.
4. Write `docs/iter/miss-analysis.md` (under 120 lines):
   - Setup and the reproduced check.
   - **Counts by category and by config** (a table), and the answers to questions 1 to 4 in plain words.
   - Five concrete examples per major category: case ID, the transcript lines, gold, predicted, why.
   - **Three candidate changes**, ranked by expected effect and cost. For each: which category it targets, how many misses it could recover (an upper bound from your counts), the risk to the invariants, and how we would test it. Do **not** implement them. Mark which could be done by code, which by a prompt, which by agent structure (this feeds the agent-team task).
   - A draft **ITERATIONS entry** for I11 in the same format as the existing ones (Trigger, Change, Eval, Result, Learned, Next) and a draft **EXPERIMENTS entry** (Experiment 9), using only numbers you produced. The `viva-story` agent will paste them into the shared logs.
   - What this does not show (the dev cases are agent-drafted and not clinically reviewed).
5. Write `docs/iter/clinical-review-list.md`: the cases for a human clinician, as a table the healthcare teammate can fill in (`case_id | transcript lines | gold value | what looks wrong | clinician decision (blank)`).
6. If you implemented checker v3 as a re-score, put it in `eval/` as a new module with tests, and report v2 and v3 numbers for C0, C1 and C2 side by side. State which v3 rules are looser and which stay strict. Do not change the default checker.

## Done means

Section 8 of COMMON.md, plus: the script runs from a clean checkout on the saved runs, its tests pass, and every number in your doc can be regenerated by one command that you list at the top of the doc.

## Do not

Make model calls. Change prompts, the pipeline, the golden cases, or saved results. Edit `docs/ITERATIONS.md` or `docs/EXPERIMENTS.md` (draft entries go in your doc).
