# I11: Read the misses (miss analysis)

Branch `iter/miss-analysis`, branch head on top of `dev` 9709aaa (see `git log`). **No model calls, cost US$0.** All data is synthetic, agent-drafted dev cases (48 cases, 53 gold medicines), not clinically reviewed. There is no held-out result here.

**Regenerate every number below with one command:** `docs/evidence/miss-analysis/regenerate.sh` (writes `misses.jsonl`, `counts.md`, `counts.json`, `checker_v3.txt` in that folder). It needs the full run folders (`cases.jsonl`) in `eval/results/`. Only `summary.json` is committed under `docs/evidence/`, so I copied the 15 folders from `medscribe-overnight-impl/eval/results/` (read only). Tests: `uv run pytest tests/test_miss_taxonomy.py`.

## Setup and the reproduced check
- Runs: C0 `20261206-035317-c0`, `-052655-c0`, `-052659-c0`; C1 `-035317-c1`, `-052657-c1`, `-052701-c1`; C2 `-040843-c2`, `-040846-c2`, `-040850-c2`; repair v1 `-040844`, `-040848`, `-040852` (`-c2_repair`); repair v2 `-042036`, `-042039`, `-042041` (`-c2_repair`).
- Check: my own recount of medication exact recall equals `summary.json` for all 15 runs (see `counts.md`). From the summaries, C0 is 0.7358 in all three runs (39 of 53 medicines), C1 mean (0.6415 + 0.6415 + 0.6604) / 3 = 0.648, C2 mean (0.717 + 0.6981 + 0.717) / 3 = 0.711.
- `eval/miss_taxonomy.py` compares each gold medicine with the model's raw output, the final output and the recorded drops, and gives each missed attribute one category. Anything the code cannot decide is `needs_review`; I sorted those by hand in `eval/miss_taxonomy_review.json` (6 entries, each with a note).
- **Reading:** the 472 miss rows are 58 distinct (case, medicine, attribute) items. I read all 58 (with transcript lines; the frequency, dose and duration matcher rows again after the last rule change) and corrected the code or the review file where my reading disagreed 9 times: a trailing-dot token bug, a case-sensitive regex, an unstable stemmer ("breathless"), Hindi "do" read as 2, a word "one" found in an unrelated line ("one second"), and four missing rules (Hindi frequency phrase, "when needed" family, slot pooling, dropped-but-never-said). Six items were decided by hand (dev-007, 009, 010, 015, 016, 043).
- The v3 rules were written after reading these same dev misses, so the dev set is partly tuned on for v3. Category names `gold_empty_model_filled` and `changed_by_repair` are additions to the brief's list.

## Counts (mean per run, 3 runs per config; medication attributes in the exact-match set: name, strength, dose, frequency, duration)
| Category (attribute rows) | C0 | C1 | C2 | repair v1 | repair v2 |
|---|---:|---:|---:|---:|---:|
| matcher_too_strict | 12.7 | 8.3 | 7.7 | 9.3 | 11.0 |
| dropped_by_validator | 0 | 13.3 | 10.7 | 8.3 | 8.0 |
| not_in_transcript (gold inferred) | 1.0 | 1.0 | 1.0 | 0.3 | 1.0 |
| gold_questionable | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| said_model_wrong | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| said_model_missed / dropped_by_postcheck | 0 | 0 | 0 | 0 | 0 |
| changed_by_repair | 0 | 0 | 0 | 5.3 | 0 |
| Gold medicines not exact (of 53) | 14.0 | 18.7 | 15.3 | 19.3 | 16.0 |

**Q1, where is the loss?** In C0, 11 of the 14 inexact medicines per run are the ruler (`matcher_too_strict`). The other 3 are one inferred gold value (dev-043 dose "1 tablet", never said), one questionable gold (dev-015) and one real model miss (dev-038 frequency, "empty stomach" left out). `said_model_missed` is 0 in all 15 runs: whatever the doctor said, the model wrote down. The post-check removed nothing: 0 post-check drops in the 12 runs I counted (C0, C1, C2, repair v2), and C0 has no drops at all.

**Q2, why is C1 below C0?** The model output is not worse. Medicines exact in the raw output (before post-check, grounding and validators): C0 39.0, C1 40.0, C2 41.7. After the validators: C0 39.0, C1 34.3, C2 37.7. C1 loses 5.7 medicines per run, C2 4.0, all to grounding (3.7 and 2.0), the numeric validator (1.0 each) and the field validator (1.0 each). By case (C1): dev-037, 039, 040 (Hinglish: grounding says "number absent from its quote", 3 of 3 runs), dev-003 ORS (numeric validator, "glass"), dev-010 (field validator, "up to three times a day"), dev-043 (grounding drops "1 tablet", correct because the doctor never said it).

**Q3, why did repair not help?** The I6 premise was values the doctor said and the model missed. That count is 0 (above). Of 22.0 repairable-attribute misses per run in repair v2, 11.0 were blank, and 8.0 of those were blank because a validator removed a correct value (mostly Hinglish). Repair v2 per run: 28 to 29 calls; statuses not_stated 25 to 27, applied 7, reverted 4, rejected 9 to 10; 3 kept, of which 3, 3 and 2 matched gold (from `eval.repair_report`, fuzzy match). The kept ones are source-language copies ("ek tablet", "teen din tak") that strict v2 does not count as exact, and a medicine stays inexact if any other attribute fails. Repair v1 changed 5.3 medicines per run for the worse: it wrote strengths into `dose` (dev-005 amoxicillin "500 mg", dev-006, dev-018, dev-031, and dev-038 where it replaced a dropped "1 tablet" with "40 mg").

**Q4, is the ruler fair?** No. 147 of 327 exact-set miss rows (45%) are `matcher_too_strict`. Cause: the gold slot convention is inconsistent. 13 gold medicines put food, breakfast or "when needed" timing in `frequency` (dev-005, 011, 013, 014, 020, 022, 023, 033, 034, 035, 036, 038, 044); 4 put it in `instructions` (dev-003, 004, 006 twice). The model picks either, and v2 scores a split as a miss. I built **checker v3** (`eval/checker_v3.py`, re-score only, v2 stays the default; it accepts everything v2 accepts, except instructions that differ in a negation word):

| Medication exact recall (mean of 3) | C0 | C1 | C2 | repair v1 | repair v2 |
|---|---:|---:|---:|---:|---:|
| v2 (default) | 0.736 | 0.648 | 0.711 | 0.635 | 0.698 |
| v3 (experimental) | 0.943 | 0.805 | 0.830 | 0.761 | 0.837 |
| exact in raw output, v3 (of 53) | 50.0 | 50.7 | 50.0 | 50.3 | 50.0 |

Looser in v3: dosage-form words in the name; extra words in dose and duration; Hindi day, night and number words; frequency words found in the dose, route or instructions of the same medicine. Strict in v3 (and tested): strength, every number, count words ("twice" is not "three times"), "once a week" is not "once a day", negation, and an empty gold against a filled value unless the same words sit in another slot of the gold medicine. The order C0 > C2 > C1 holds under v3, and the C0 to C1 gap gets larger (0.138 against 0.088), because the fair ruler helps C0 most.

## Examples (case, transcript line, gold, predicted)
**matcher_too_strict**
1. dev-013 u07 "Take diclofenac 50 mg, one tablet twice a day after food for five days." Gold frequency "Twice a day after food". Model: frequency "Twice a day", instructions "After food". Same facts, other slot.
2. dev-039 u05 "Cetirizine 10 mg raat ko ek tablet, paanch din." Gold "5 days". C0 wrote "5 din" (copied).
3. dev-018 u05 "...a cough syrup, dextromethorphan, ten ml." Gold name "Dextromethorphan". Model "Dextromethorphan cough syrup".
4. dev-003 u11 "Take ORS, one glass after every loose motion." Gold dose "1 glass", frequency "After every loose motion". Model dose "One glass after every loose motion".
5. dev-005 u09 "...one tablet when you have fever." Gold frequency "As needed for fever". Model: instructions "When you have fever".

**dropped_by_validator** (the model was right)
1. dev-037 u05 "Paracetamol 650 mg, ek tablet din mein teen baar, teen din tak lena hai." Raw "1 tablet", "3 times daily", "3 days". Grounding: "value contains a number absent from its quote" (C1 3 of 3, C2 2 of 3).
2. dev-039 u05 (above). Raw dose "1 tablet", duration "5 days" dropped by grounding.
3. dev-040 u05 "Thiocolchicoside lena hai, paanch din." Raw "5 days" dropped by grounding.
4. dev-003 raw dose "one glass" dropped by the numeric validator: "numeric quantity does not belong to the dose field".
5. dev-010 u09 "...one tablet up to three times a day, only when the temperature is above 100." Raw frequency "Up to three times a day" dropped by the field validator: "a numeric threshold is assigned to frequency". Same rule drops dev-014 "up to four times a day".

**Gold problems** (not_in_transcript, gold_questionable; list in `clinical-review-list.md`)
1. dev-043 u07 "Take steam inhalation twice a day and tablet cetirizine 10 mg at night for five days." Gold dose "1 tablet" is not said.
2. dev-009 u09 "Use saline nasal drops, ..." Gold route "Nasal" comes from the product name.
3. dev-007 u13 "Avoid prawns and other shellfish. Do not drive after taking it..." Gold instructions empty, so the model's filled value counts as an error.
4. dev-015 u05 "...sumatriptan 50 mg, one tablet at the onset of the headache." Case is tagged missing-frequency, but a timing is said.
5. dev-016 u05 "Apply clotrimazole cream twice a day on the affected area." Gold route is a site; "Topical" (model) is not said.

**changed_by_repair (v1)**: dev-005 u08 "I am starting amoxicillin 500 mg for five days." Gold dose empty; repair wrote "500 mg" into dose. Same for dev-006, dev-018, dev-031.

## Three candidate changes, not implemented (upper bound = medicines per run, v3 ruler, of 53)
| # | Change | Type | Targets | Upper bound | Risk to invariants | How to test |
|---|---|---|---|---|---|---|
| 1 | Grounding's number check reads Hindi number words (ek, teen, paanch, din) as digits | code | dropped_by_validator (grounding), dev-037, 039, 040 | C1 +3.0, C2 +2.7 (about +0.05) | The check exists to stop invented numbers. Keep it strict: "ek tablet" supports "1 tablet", never "2 tablet". Post-check and evidence rules unchanged | Unit tests with positive and negative pairs, then re-run the 3 Hinglish cases. Does not help dev-043 (correct drop) |
| 2 | Fix three validator false positives: "up to N times a day" is not a threshold (dev-010, 014); "glass" is a valid dose unit (dev-003) | code | dropped_by_validator (field and numeric validators) | C1 +3.0, C2 +3.0 (+0.057); C1 only also dev-002 (+1.0) | The numeric rule stops strengths in `dose` (the repair v1 failure). Keep the mass and percent rule, add volume and household units only | Tests for each phrase, plus the v1 case "500 mg" in dose must still be dropped |
| 3 | Report v3 next to v2, and settle one slot rule with the clinician (food timing goes in instructions or frequency) | code, gold, clinician | matcher_too_strict | 11.0 medicines in C0 (measured 0.736 to 0.943), 8.3 C1, 7.0 C2. A measurement fix, not an accuracy gain | None (scoring only). Risk is over-fitting v3 to dev | Score on the held-out set written by people, report both |
No prompt change is supported by these counts. Agent structure: model misses are about 1 medicine per run (dev-038), so a team of agents has almost nothing to recover on this metric. Changes 1 and 2 could win back most of the 8.0 (C1) and 6.0 (C2) medicines lost after the model under v3, except dev-043, which is a correct drop. Raw output under v3 is 50.0 to 50.7 of 53 for every config.

## Draft ITERATIONS entry (for viva-story to paste)
## I11: Read the misses
- **Trigger:** I2, I3 and I6 added machinery and medication exact recall did not rise (C0 0.736, C1 0.648, C2 0.711 on 48 cases). Nobody had read the individual misses.
- **Change:** `eval/miss_taxonomy.py` sorts every medication miss in 15 saved runs into a cause; `eval/checker_v3.py` re-scores the same outputs with a fairer matcher (v2 stays default). No model calls.
- **Eval:** saved runs of C0, C1, C2, repair v1 and v2 (3 each), 48 synthetic, agent-drafted dev cases. Cost US$0.
- **Result:** medicines exact in the raw model output are level across configs (C0 39.0, C1 40.0, C2 41.7 of 53). C1 and C2 lose 5.7 and 4.0 medicines per run after the model, to grounding (Hinglish number words), and two validator rules. In C0, 11 of 14 inexact medicines are ruler problems. Under v3: C0 0.943, C1 0.805, C2 0.830.
- **Learned:** the model was never the weak spot on this set; the ruler, the gold slot convention and three validator rules were. The repair loop had nothing to repair because `said_model_missed` is 0.
- **Next:** candidate changes 1 to 3 above; clinician review of 5 gold values; measure on the held-out set.

## Draft EXPERIMENTS entry
## Experiment 9: miss analysis of saved runs (I11)
- No model calls. 15 saved runs on 48 dev cases (synthetic, agent-drafted). Folders as in Setup. Code: `eval/miss_taxonomy.py`, `eval/checker_v3.py`; outputs in `docs/evidence/miss-analysis/`.
- Why: medication exact recall of C1 and C2 was below C0 and the cause was unknown.
- Result: recount equals every `summary.json`. Raw-output exact medicines: C0 39.0, C1 40.0, C2 41.7. Lost after the model: C1 5.7, C2 4.0. v2 / v3 recall: C0 0.736 / 0.943, C1 0.648 / 0.805, C2 0.711 / 0.830, repair v1 0.635 / 0.761, repair v2 0.698 / 0.837.
- Cost: US$0. Running total unchanged at 3.945.

## What this does not show
Dev cases are agent-drafted and not reviewed by a clinician, and gold slot choices are unclear in 6 items. Three runs of one model. v3 was tuned after reading these misses and has not been scored on held-out cases. The categories split by code plus 6 hand decisions; another reader may sort a few differently. Only medication fields were analysed; grounding also drops about 22 non-medication fields per C1 run (symptoms, history; 66 over 3 runs), which affect field recall and were not read here.

## Final report
- **Changed:** new `eval/miss_taxonomy.py`, `eval/miss_taxonomy_review.json`, `eval/checker_v3.py`, `tests/test_miss_taxonomy.py` (30 tests), `docs/iter/miss-analysis.md`, `docs/iter/clinical-review-list.md`, `docs/evidence/miss-analysis/*`. No existing file changed.
- **Ran:** `env -u OPENROUTER_API_KEY uv run pytest -q`: 295 passed, 2 skipped (baseline 265 passed, 2 skipped, so +30). `ruff check` and `ruff format --check`: clean. `regenerate.sh`: ran, output committed.
- **Not verified:** nothing on held-out cases; no clinician has read any gold value.
- **Thakur must decide:** whether to adopt v3 as a second reported number; whether to build candidates 1 and 2 (they touch `src/medscribe/grounding/*`, not mine); the food-timing slot rule with the healthcare teammate.
- **Requests:** agent-team: plan around candidates 1 to 2, not around new extraction agents. viva-story: paste the two draft entries; I11 is a read-only analysis of existing runs.
