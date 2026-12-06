# Task: fix three over-strict checks that drop correct values (I11b)

Agent name: `validator-fixes`. Worktree `~/workspace/medscribe-validator-fixes-wt`, branch `iter/validator-fixes`. **Model spend cap: US$0 for the main work (replay saved outputs offline). If, and only if, a replay is impossible, US$3 for a real re-run of C1 and C2 with `--repeats 3`.** Read `docs/agent-prompts/COMMON.md` first.

## Why

The miss analysis (I11, merged into `dev`: `docs/iter/miss-analysis.md`, candidate changes 1 and 2) found that C1 and C2 score below C0 on medication exact recall (0.648 and 0.711 against 0.736, mean of 3 runs, 48 synthetic dev cases) **because code after the model removes correct values**, not because the model is worse. Medicines exact in the raw model output are level across configs (C0 39.0, C1 40.0, C2 41.7 of 53). After the validators, C1 loses 5.7 medicines per run and C2 loses 4.0. The measured causes:

1. **Grounding's number check does not read Hindi or Hinglish number words.** Message: "value contains a number absent from its quote". Line `u05` of dev-037: "Paracetamol 650 mg, ek tablet din mein teen baar, teen din tak lena hai." The model correctly wrote "1 tablet", "3 times daily", "3 days", and grounding dropped them. Also dev-039 ("ek tablet", "paanch din") and dev-040 ("paanch din"). The check is in `src/medscribe/pipeline/evidence_matcher.py` (around line 209).
2. **The field validator treats "up to three times a day" as a numeric threshold.** Message: "a numeric threshold is assigned to frequency" (`src/medscribe/grounding/field_validator.py`, around line 153). It wrongly drops "Up to three times a day" (dev-010) and "up to four times a day" (dev-014).
3. **The numeric validator rejects "glass" as a dose unit.** Message: "numeric quantity does not belong to the dose field" (`src/medscribe/grounding/numeric_validator.py`, around line 122). It wrongly drops "one glass" (dev-003, ORS). The same rule is what stops a **strength such as "500 mg" being written into `dose`**, which was the repair v1 failure in I6. **That protection must stay.**

These checks exist to stop invented or misplaced numbers. **They are a safety layer. Loosening them is only acceptable if it admits exactly the cases above and nothing else.** Your job is a narrow, tested, measured fix, not a general relaxation.

## Rules specific to this task

1. **Strict by construction.** A Hindi or Hinglish number word may support a value only if the **mapped number equals** the number in the value, and the word appears as a whole word in the **cited quote**. "ek tablet" supports "1 tablet" and never "2 tablet". "teen din" supports "3 days" and never "5 days" or "30 days". A wrong number must still be rejected.
2. **Mind ambiguous words.** Some Hindi number words are also English words or other words (for example "do" means two in Hindi and is a common English word, "char", "pal", "chhe/che"). Do not map a word that is ambiguous in English text, unless the surrounding words make the Hindi reading certain (for example "do tablet", "do din" next to a unit or "din", "tablet", "baar"). Write down your rule and the words you excluded, with the reason.
3. **Keep every other rule.** After your change, strengths in `dose` ("500 mg", "5 %") must still be dropped, numeric thresholds in frequency ("above 100", "if temperature is more than 100") must still be dropped, and a number that is not in the quote must still be flagged. Do not change the post-check or the speaker rule. The `evidence`, `quote` and doctor-line requirements are untouched.
4. **C0 and prompts frozen.** Do not change `pipeline/c0*` or any prompt. Only the three rules above, their tests, and the new docs.
5. **No tuning on one case.** Each rule you change needs tests with **positive and negative pairs**, and you must write at least **eight adversarial negative cases of your own** (a wrong number word, a wrong unit, a threshold dressed as a frequency, a strength dressed as a dose, an English sentence containing "do" or "one" in an unrelated phrase) that must still be rejected. Put them in the tests.
6. **Disclose the tuning.** You are reading dev misses to write the rules, so the dev set is partly tuned on. Say so in your write-up. Do not claim held-out accuracy.
7. You may edit: `src/medscribe/pipeline/evidence_matcher.py`, `src/medscribe/grounding/numeric_validator.py`, `src/medscribe/grounding/field_validator.py`, `src/medscribe/grounding/normalizers.py` (only if a number-word table belongs there), and their tests (`tests/test_evidence_matcher.py`, `tests/test_numeric_validator.py`, `tests/test_field_validator.py`, or new test files), plus `docs/iter/validator-fixes.md` and evidence under `docs/evidence/validator-fixes/`. Nothing else. **Keep line endings** exactly as each file has them (see COMMON.md rule 12): check `git diff --stat` before every commit.

## Work plan (commit after each step)

1. **Read** `docs/iter/miss-analysis.md` (all of it), `docs/evidence/miss-analysis/misses.jsonl` (filter `category = dropped_by_validator`), the three source files and their tests. Reproduce the failing cases with a tiny script or test **before** changing anything: dev-037, 039, 040 (grounding), dev-010, 014 (field validator), dev-003 (numeric validator). Show each one failing today.
2. **Fix 1** (Hindi and Hinglish number words in the grounding number check), with positive and negative tests. Commit.
3. **Fix 2** ("up to N times a day" is not a threshold). Define precisely what it admits (for example "up to" or "maximum" or "at most" followed by a count and a time unit) and keep every other threshold rule. Tests. Commit.
4. **Fix 3** ("glass" and similar household or volume units as dose: for example glass, cup, spoon, teaspoon, tablespoon, ml, drops, puffs, sachet, only if that is what the data supports; check what the dose rule already accepts). Keep the mass and percent rule. Tests, including "500 mg" in `dose` still dropped. Commit.
5. **Measure.** Replay the **saved raw model outputs** of the C1 and C2 runs through the changed validators, offline, and score the result. The saved runs are in `eval/results/` of this worktree **only if they are present**. If that folder is empty, the full run folders (with `cases.jsonl`) are in the read-only worktree `~/workspace/medscribe-miss-analysis-wt/eval/results/` (also `~/Documents/IITB/GenAI-Foundations/capstone/medscribe-overnight-impl/eval/results/`). **Copy them into your worktree's `eval/results/` (copy, never move or edit the originals).** The runs are C1 `20261206-035317-c1`, `-052657-c1`, `-052701-c1` and C2 `20261206-040843-c2`, `-040846-c2`, `-040850-c2`. Use the same pipeline code path that C1 uses after the model call (read `src/medscribe/pipeline/c1.py`, `eval/miss_taxonomy.py` and `eval/rescore.py` for how raw outputs and drops are recorded and replayed). Report, for C1 and C2 (mean of 3), **before and after**: medication exact recall under checker v2 (default) and checker v3 (`eval/checker_v3.py`, experimental), precision, recall, the number of values the validators drop, and a count of **values the new rules newly accept that gold says are wrong** (must be 0, and say which cases changed). If a replay is truly impossible, say why and use the US$3 re-run, with `--repeats 3`, on the 48 dev cases.
6. **Check the safety side.** Run the existing red-team and invariant tests (all offline ones in `tests/`), and add a test that a prescription with an invented number (not in the quote) is still flagged and dropped, including in Hinglish. Confirm `invented` stays 0.
7. **Write-up** `docs/iter/validator-fixes.md` (under 120 lines): what each rule did before and after (the exact phrases it admits), the word list and the excluded words, the adversarial cases, the before and after table, the cases that changed, what this does not show, and a **draft ITERATIONS entry I11b** and **draft EXPERIMENTS entry 9b** in the existing format, using only numbers you produced. The `viva-story` agent will paste them.

## Success check

- Every case in the "Why" section is fixed, **and** every adversarial negative case is still rejected.
- `invented` is 0, no new wrong value is accepted on dev, and precision does not fall beyond run-to-run noise.
- You can state, in one sentence per rule, exactly what it newly accepts.
- A before and after table for C1 and C2 that Thakur can quote, with the caveat that the dev set is partly tuned on.
- It is acceptable if the gain is smaller than the miss analysis's upper bound (about +0.05 for C1 and C2). Report the real number.

## Done means

Section 8 of COMMON.md, plus: new and updated tests pass, the safety tests still pass, `ruff` is clean, and `git diff --stat` shows no whole-file line-ending changes.

## Do not

Change the post-check, the speaker rule, evidence requirements, C0, prompts, the checker v2 default, `eval/checker_v3.py`, or any gold case. Make real model calls (unless step 5 says so and within the cap). Edit `docs/ITERATIONS.md` or `docs/EXPERIMENTS.md`.
