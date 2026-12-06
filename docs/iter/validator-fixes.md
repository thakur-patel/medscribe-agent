# I11b: three over-strict checks (validator-fixes)

Branch `iter/validator-fixes`. Code commit `edf3178`, replay script `docs/evidence/validator-fixes/replay_validators.py`.
All numbers are **synthetic, agent-drafted dev cases (48), mean of 3 saved runs per config, replayed offline. No model calls, US$0 spent.** There is no held-out result.

**Tuning disclosure.** I read the dev misses (`docs/iter/miss-analysis.md`) to write these rules, so the dev set is partly tuned on. The adversarial negatives in `tests/test_validator_fixes.py` are my own and are not from the dev set.

## What each rule admits now (one sentence each)

1. **Grounding and numeric check, Hindi number words** (`normalizers.py`, `evidence_matcher.py`). A Hindi number word counts as its number only if a count unit follows it directly ("ek tablet" is 1, "teen baar" is 3, "paanch din" is 5). The mapped number must equal the number in the value, so "ek tablet" never supports "2 tablet". "din" reads as day and "baar" as time, so "3 days" meets "teen din" and "3 times daily" meets "din mein teen baar".
2. **Field validator, frequency cap.** "up to" or "at most" followed by N and "times a day / per week / per month / daily" is a frequency, not a threshold. "up to 100 F", "up to 3 days", "at most 3 tablets", "above 100", "more than 3 times a day" stay thresholds.
3. **Numeric validator, dose unit.** "glass" (also "glasses") is a dose unit. No other unit was added: the data shows only "glass", so spoon, cup, sachet and similar are not added.

Word list: ek 1, do 2, teen 3, chaar 4, paanch 5, panch 5, saat 7, aath 8, nau 9, dus 10.
Units after the number word: din, baar, hafta, hafte, mahina, mahine, ghanta, ghante, goli, goliyan, chammach, chamach, boond. English "tablet, capsule, glass, puff" also count, **except** after "do", "teen" and "panch" (these are English words or names, so "do tablet" is not read).
Excluded on purpose: "char" (burnt), "che" and "chhe" (common fragments), "pal" (friend, moment), "das" (German word, common surname). Numbers above 10 in Hindi, and any word not listed, are not read as numbers, so those values are still dropped. This also means "teen tablet" and "do tablet" in Hinglish are still dropped (fail closed).

Also added: frequency signature "din mein N baar" and "N baar din mein" (= N per day), needed so the numeric validator accepts "3 times daily" against "din mein teen baar".

## Tests: `tests/test_validator_fixes.py` (50 tests, all offline, FakeLLM)

- Positive: the six cases from the brief, run through the real `draft_c1`.
- Negative, Hinglish: wrong number (2, 10 tablet; 2, 4 times; 5, 30, 13 days), wrong unit (3 weeks, 3 hours), a Hindi word with no count unit ("ek baat", "teen se"), the number quoted from a different part of the line, invented 7 in a Hinglish line.
- Negative, English: "Do you take...", "do tablet counts", "The teen wants...", "Mr Das", "char marks", "Do not take", "teen tablet".
- Negative, thresholds as frequency: "above 100", "if temperature is more than 100", "above 100 F", "up to 100 F", "up to 3 days", "at most 3 tablets", "more than/above/less than 3 times a day", "up to 3 times" without a period, "up to five times" when the quote says three.
- Negative, dose: "2 glass", "one cup", "5 days", "2 times", "5 %", "650 mg" against "500 mg".
- Invented number (not in the quote), English and Hinglish: dropped, with the existing reason "number absent".

Full suite: `env -u OPENROUTER_API_KEY uv run pytest -q` gives **387 passed, 2 skipped** (baseline was 337 passed, 2 skipped; +50 new). `ruff check` and `ruff format --check` clean. `git diff --stat` shows no line-ending flips (CRLF files stay CRLF; edits were made with a CRLF-preserving script).

## Finding that differs from the brief

The brief says the numeric validator is what stops "500 mg" being written into `dose`. It is not: `_DOSE_UNITS` already includes mg, ml, g and mcg, and a dose "500 mg" with that quote returns "supported" today (I ran it, before and after). That protection is the repair agent's rule "a mass or percent amount is a strength, not a dose" (`repair_agent.py`, test `test_a_strength_is_not_accepted_as_a_dose`, still passing). I did not touch either. If Thakur wants the numeric validator to block it as well, that is a separate decision (see the end).

## Replay method

`replay_validators.py` hands each saved `raw_prescription` to the real `draft_c1` through `FakeLLM`, with the semantic verifier off (it is a model call). "Before" is the same replay on the code at commit `c77f005`. **The "before" replay reproduces the saved scores exactly** (C1 0.6478, C2 0.7107 medication exact recall, same precision and recall), which shows the replay path matches the real runs. Runs: C1 `20261206-035317-c1`, `-052657-c1`, `-052701-c1`; C2 `20261206-040843-c2`, `-040846-c2`, `-040850-c2`.

## Before and after (mean of 3 runs, 48 dev cases)

| | C1 before | C1 after | C2 before | C2 after |
|---|---:|---:|---:|---:|
| Medication exact recall, checker v2 | 0.6478 | 0.7233 | 0.7107 | 0.7799 |
| Medication exact recall, checker v3 (experimental) | 0.8050 | 0.8994 | 0.8302 | 0.9308 |
| Medication exact precision, v2 | 0.6397 | 0.7143 | 0.7018 | 0.7702 |
| Field precision | 0.8568 | 0.8583 | 0.8491 | 0.8494 |
| Field recall | 0.8773 | 0.8981 | 0.8912 | 0.9083 |
| Values dropped (all drop types, per run) | 40.0 | 26.0 | 34.7 | 22.3 |
| Medicines exact in raw output lost after the model (v3, per run) | 8.0 | 3.0 | 6.0 | 0.7 |
| Invented (final) | 0 | 0 | 0 | 0 |
| Speaker violations (final) | 0 | 0 | 0 | 0 |

Per run, v2: C1 before 0.6415, 0.6415, 0.6604; after 0.7170, 0.7170, 0.7358. C2 before 0.7170, 0.6981, 0.7170; after 0.7925, 0.7736, 0.7736.
C0 reference (saved): 0.736. Cost per case, latency and errors are unchanged because no model call is replayed (saved: C1 US$0.00239, median 9.9 s, p95 21.1 s; C2 US$0.00208, median 11.3 s, p95 20.6 s; 0 failed runs). Gain is +0.075 (C1) and +0.069 (C2), above the miss analysis estimate of about +0.05, because dev-038 (Hinglish) and dev-014 also recover.

**Newly present values:** 79 over the 6 runs (63 medication fields, 16 patient symptom durations such as "2 days" from "do din se"). Judged against gold (a value is wrong only if neither checker v2 nor v3 accepts it): **0 wrong**. No value that was present before is missing after (0 lost). Cases that changed: dev-003, 010, 014, 037, 038, 039, 040. The list is in `docs/evidence/validator-fixes/newly_accepted.txt`.

## What this does not show

- No held-out result. The dev set is partly tuned on.
- The semantic verifier was off in both replays. In the saved runs it made 1 call in each C2 run, so the effect is small, but the replay is not byte-for-byte a full run.
- Still lost, not part of these three rules: dev-002 (frequency dropped as a neighbour of an instructions drop), dev-039 "At night" against "raat ko" (language, not a number), dev-018 (medicine name). dev-043 is a correct drop.
- Hinglish coverage is the words in the list. Other phrasing ("do-teen din", "dono waqt") is still dropped.
- Whether the real model would behave differently on a new run. Not run (no model calls).

## For Thakur

- Decide whether to add spoon, cup, sachet as dose units. Not done: no dev evidence.
- Decide whether the numeric validator should also reject a mass in `dose` (the brief assumed it did).
- Merge touches CRLF files `evidence_matcher.py` and `normalizers.py`; line endings are preserved.

## Draft ITERATIONS entry (I11b)

## I11b: Three over-strict checks fixed (validators)
- **Trigger:** the miss analysis (I11) showed C1 and C2 lose correct medicines after the model, because code removes them. Medicines exact in the raw output were level across C0, C1 and C2.
- **Change:** grounding and the numeric validator read Hindi number words only when a count unit follows and the number equals the value's number ("ek tablet" = 1, never 2); "up to N times a day" is a frequency, not a threshold; "glass" is a dose unit. Words that are also English or names (char, che, chhe, pal, das) are excluded, and do, teen, panch need a Hindi unit. 50 new tests, including adversarial negatives.
- **Result (replay of 6 saved runs, no model calls, 48 synthetic dev cases):** medication exact recall v2 C1 0.648 to 0.723, C2 0.711 to 0.780 (C0 0.736). Values dropped per run C1 40 to 26, C2 34.7 to 22.3. 79 values restored, 0 wrong against gold, invented 0.
- **Learned:** much of the C1 and C2 gap came from checks that read English only. The dev set is partly tuned on.

## Draft EXPERIMENTS entry (9b)

## Experiment 9b: validator fixes replayed offline
- Date: 2026-12-06 (replay). Saved raw outputs of C1 `20261206-035317-c1`, `-052657-c1`, `-052701-c1` and C2 `20261206-040843-c2`, `-040846-c2`, `-040850-c2`, 48 synthetic dev cases, run through the validators at commit `edf3178` with `docs/evidence/validator-fixes/replay_validators.py`. Before replay (commit `c77f005`) equals the saved scores.
- Result: table in `docs/iter/validator-fixes.md`. Medication exact recall v2: C1 0.6478 to 0.7233, C2 0.7107 to 0.7799. 79 newly present values, 0 wrong. Invented 0.
- Cost: US$0 (no model calls). Evidence: `docs/evidence/validator-fixes/`.

## Final report

- **Changed:** `src/medscribe/grounding/normalizers.py`, `src/medscribe/pipeline/evidence_matcher.py`, `tests/test_validator_fixes.py` (new), `docs/evidence/validator-fixes/` (replay script, before and after summaries, newly accepted list), this file. `field_validator.py` and `numeric_validator.py` needed no edit: their behaviour changed through the shared normalizers.
- **Ran:** pytest 387 passed, 2 skipped; ruff clean; replay before equals saved; replay after as in the table.
- **Could not verify:** a fresh real-model run, held-out accuracy, the semantic verifier path.
- **Requests for other owners:** viva-story pastes the two drafts above. `eval/results/` copies in this worktree are untracked copies of the originals.
