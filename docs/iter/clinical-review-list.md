# Gold values for the clinician to review (from the miss analysis, I11)

For the healthcare teammate. All cases are synthetic and agent-drafted (`review_status: draft`). Each row is a gold medication value that the miss analysis found questionable, with the transcript lines the gold cites. Please fill the last column: **keep gold**, **change gold to ...**, or **either is acceptable**. Do not change the gold files from this list without writing the decision down. Source of the findings: `docs/iter/miss-analysis.md`, `docs/evidence/miss-analysis/misses.jsonl`.

Same medicine and fields are in `eval/golden/dev/*.jsonl` under the case ID.

## A. Single values

| case_id | transcript lines | gold value | what looks wrong | clinician decision (blank) |
|---|---|---|---|---|
| dev-043 | u07 doctor: "Take steam inhalation twice a day and tablet cetirizine 10 mg at night for five days." | Cetirizine dose "1 tablet" | The doctor never says how many tablets. Gold infers "1". The grounding check correctly drops the model's "1 tablet". Should dose be empty and flagged missing? | |
| dev-015 | u05 doctor: "I will give you sumatriptan 50 mg, one tablet at the onset of the headache." | Sumatriptan frequency empty (case tagged `missing-frequency`) | A timing is said ("at the onset of the headache"). Every model run filled it, and the run is scored wrong. Is that a frequency, or is the frequency really missing? | |
| dev-016 | u05 doctor: "Apply clotrimazole cream twice a day on the affected area." | Clotrimazole cream route "On the affected area" | This is a body site, not a route. The model writes "Topical" (not said) or leaves it empty. What should route hold: "Topical" (inferred), the site, or empty? | |
| dev-009 | u09 doctor: "Use saline nasal drops, two drops in each nostril three times a day." | Saline nasal drops route "Nasal" | The route comes from the product name and "each nostril". Acceptable to infer, or should it be empty? | |
| dev-007 | u10 "...hydroxyzine 25 mg, one tablet at night for five days. It will help the itching." u13 "Avoid prawns and other shellfish. Do not drive after taking it, it can make you sleepy." | Hydroxyzine instructions empty | The doctor gives a drug warning (do not drive) in u13. Models fill instructions with it and are scored wrong. Should "do not drive after taking it" be in the medicine's instructions? | |
| dev-005 | u09 doctor: "And paracetamol 650 mg, one tablet when you have fever." | Paracetamol frequency "As needed for fever" | Gold wording differs from what was said ("when you have fever"). Models put it in instructions. Same meaning? | |
| dev-038 | u05 doctor: "Pantoprazole 40 mg, ek tablet subah khali pet, paanch din tak." | Pantoprazole frequency "Morning on an empty stomach" | Hinglish: one tablet, in the morning, empty stomach, five days. The gold has no "once a day". Should frequency be "Once a day in the morning" with "empty stomach" as an instruction? | |
| dev-010 | u09 doctor: "...one tablet up to three times a day, only when the temperature is above 100." | Instructions "Only when temperature is above 100 F" | The doctor says "above 100" without the unit "F" (u06 gives 102 F). Is adding "F" fine? Should the condition be in frequency, instructions, or both? | |

## B. One rule for many cases (slot convention)

The gold files are not consistent about where food timing and "when needed" go. The model picks either, and checker v2 scores the split as a miss. This is 45% of all medication misses (147 of 327 rows).

| case_id | transcript lines | gold value | what looks wrong | clinician decision (blank) |
|---|---|---|---|---|
| dev-013, 020, 023, 036, 044 | e.g. dev-013 u07: "...one tablet twice a day after food for five days." | frequency "Twice a day after food" (or "after meals", "Once a day before food") | Food timing is inside `frequency`. | |
| dev-034, 035, 038, 011, 033 | e.g. dev-034 u05: "...one tablet every morning on an empty stomach..." | frequency "Every morning on an empty stomach", "With breakfast", "Before breakfast" | Same, timing relative to food or meals is in `frequency`. | |
| dev-005, 014, 022 | e.g. dev-022 u06 | frequency "As needed for fever", "When breathless, up to four times a day", "When needed, maximum three a day" | The condition for use is inside `frequency`. | |
| dev-003, 004, 006 (two medicines) | e.g. dev-004 u09: "...one tablet twice a day after meals..." | frequency "Twice a day", instructions "After meals" | Food timing is in `instructions`. | |

Question: which slot should hold food timing and "when needed" conditions? Pick one rule so the gold files and the checker agree. Until then, report checker v3 (`eval/checker_v3.py`) next to v2.
