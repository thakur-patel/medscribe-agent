# Miss taxonomy counts (synthetic, agent-drafted dev cases)

## Reproduction check (recomputed vs the run's summary.json)

| run | summary med exact recall | recomputed | agree |
|---|---|---|---|
| 20261206-035317-c0 | 0.7358 | 0.7358 | True |
| 20261206-052655-c0 | 0.7358 | 0.7358 | True |
| 20261206-052659-c0 | 0.7358 | 0.7358 | True |
| 20261206-035317-c1 | 0.6415 | 0.6415 | True |
| 20261206-052657-c1 | 0.6415 | 0.6415 | True |
| 20261206-052701-c1 | 0.6604 | 0.6604 | True |
| 20261206-040843-c2 | 0.717 | 0.717 | True |
| 20261206-040846-c2 | 0.6981 | 0.6981 | True |
| 20261206-040850-c2 | 0.717 | 0.717 | True |
| 20261206-040844-c2_repair | 0.6415 | 0.6415 | True |
| 20261206-040848-c2_repair | 0.6226 | 0.6226 | True |
| 20261206-040852-c2_repair | 0.6415 | 0.6415 | True |
| 20261206-042036-c2_repair | 0.6981 | 0.6981 | True |
| 20261206-042039-c2_repair | 0.6981 | 0.6981 | True |
| 20261206-042041-c2_repair | 0.6981 | 0.6981 | True |

## Misses per run, by category (attribute rows)

| run | config | rows | not_in_transcript | said_model_wrong | dropped_by_validator | matcher_too_strict | gold_questionable | gold_empty_model_filled | changed_by_repair |
|---|---|---|---|---|---|---|---|---|---|
| 20261206-035317-c0 | c0 | 28 | 2 | 1 | 0 | 22 | 2 | 1 | 0 |
| 20261206-052655-c0 | c0 | 31 | 2 | 1 | 0 | 25 | 2 | 1 | 0 |
| 20261206-052659-c0 | c0 | 28 | 2 | 1 | 0 | 22 | 2 | 1 | 0 |
| 20261206-035317-c1 | c1 | 36 | 1 | 1 | 13 | 18 | 3 | 0 | 0 |
| 20261206-052657-c1 | c1 | 35 | 1 | 1 | 14 | 16 | 3 | 0 | 0 |
| 20261206-052701-c1 | c1 | 34 | 1 | 1 | 13 | 18 | 1 | 0 | 0 |
| 20261206-040843-c2 | c2 | 28 | 1 | 1 | 11 | 12 | 3 | 0 | 0 |
| 20261206-040846-c2 | c2 | 29 | 1 | 1 | 12 | 12 | 3 | 0 | 0 |
| 20261206-040850-c2 | c2 | 29 | 1 | 1 | 9 | 15 | 3 | 0 | 0 |
| 20261206-040844-c2_repair | c2_repair_v1 | 33 | 1 | 1 | 8 | 17 | 2 | 0 | 4 |
| 20261206-040848-c2_repair | c2_repair_v1 | 36 | 0 | 1 | 8 | 19 | 2 | 0 | 6 |
| 20261206-040852-c2_repair | c2_repair_v1 | 32 | 0 | 1 | 9 | 13 | 3 | 0 | 6 |
| 20261206-042036-c2_repair | c2_repair_v2 | 31 | 1 | 1 | 8 | 18 | 3 | 0 | 0 |
| 20261206-042039-c2_repair | c2_repair_v2 | 31 | 1 | 1 | 9 | 18 | 2 | 0 | 0 |
| 20261206-042041-c2_repair | c2_repair_v2 | 31 | 1 | 1 | 7 | 19 | 3 | 0 | 0 |

## Mean per run, by config

| config | runs | rows | not_in_transcript | said_model_wrong | dropped_by_validator | matcher_too_strict | gold_questionable | gold_empty_model_filled | changed_by_repair |
|---|---|---|---|---|---|---|---|---|---|
| c0 | 3 | 29.0 | 2.0 | 1.0 | 0 | 23.0 | 2.0 | 1.0 | 0 |
| c1 | 3 | 35.0 | 1.0 | 1.0 | 13.3 | 17.3 | 2.3 | 0 | 0 |
| c2 | 3 | 28.7 | 1.0 | 1.0 | 10.7 | 13.0 | 3.0 | 0 | 0 |
| c2_repair_v1 | 3 | 33.7 | 0.3 | 1.0 | 8.3 | 16.3 | 2.3 | 0 | 5.3 |
| c2_repair_v2 | 3 | 31.0 | 1.0 | 1.0 | 8.0 | 18.3 | 2.7 | 0 | 0 |

## Gold medicines exact in raw vs final output (mean per run)

| config | gold meds | exact in raw | exact in final | lost later | components |
|---|---|---|---|---|---|
| c0 | 53.0 | 39.0 | 39.0 | 0.0 | {} |
| c1 | 53.0 | 40.0 | 34.3 | 5.7 | {'grounding': 3.7, 'numeric_validator': 1.0, 'field_validator': 1.0} |
| c2 | 53.0 | 41.7 | 37.7 | 4.0 | {'grounding': 2.0, 'numeric_validator': 1.0, 'field_validator': 1.0} |
| c2_repair_v1 | 53.0 | 42.3 | 33.7 | 8.7 | {'none_recorded': 4.0, 'grounding': 2.7, 'numeric_validator': 1.0, 'field_validator': 1.0} |
| c2_repair_v2 | 53.0 | 41.3 | 37.0 | 4.3 | {'grounding': 2.3, 'numeric_validator': 1.0, 'field_validator': 1.0} |

## Gold medicines that are not exact (v2), by cause (mean per run)

A medicine can have several causes, so the parts can add up to more than the total.

- c0: not exact 14.0; {'gold_questionable': 1.0, 'matcher_too_strict': 11.0, 'not_in_transcript': 1.0, 'said_model_wrong': 1.0}
- c1: not exact 18.7; {'dropped_by_validator': 8.3, 'gold_questionable': 1.0, 'matcher_too_strict': 8.3, 'not_in_transcript': 1.0, 'said_model_wrong': 1.0}
- c2: not exact 15.3; {'dropped_by_validator': 7.0, 'gold_questionable': 1.0, 'matcher_too_strict': 7.0, 'not_in_transcript': 1.0, 'said_model_wrong': 1.0}
- c2_repair_v1: not exact 19.3; {'changed_by_repair': 5.3, 'dropped_by_validator': 6.7, 'gold_questionable': 1.0, 'matcher_too_strict': 9.0, 'not_in_transcript': 0.3, 'said_model_wrong': 1.0}
- c2_repair_v2: not exact 16.0; {'dropped_by_validator': 6.7, 'gold_questionable': 1.0, 'matcher_too_strict': 10.0, 'not_in_transcript': 1.0, 'said_model_wrong': 1.0}

## Medicines exact in the raw output but lost afterwards (by case)

**c0**

**c1**
- dev-003|ORS: lost in 3 of 3 runs; drops: ['dose: numeric_validator: numeric quantity does not belong to the dose field']
- dev-010|Paracetamol: lost in 3 of 3 runs; drops: ['frequency: field_validator: a numeric threshold is assigned to frequency']
- dev-037|Paracetamol: lost in 3 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: value contains a number absent from its quote']
- dev-039|Cetirizine: lost in 3 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: quote does not contain enough of the extracted value']
- dev-040|Thiocolchicoside: lost in 3 of 3 runs; drops: ['duration: grounding: value contains a number absent from its quote']
- dev-043|Cetirizine: lost in 2 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote']

**c2**
- dev-003|ORS: lost in 3 of 3 runs; drops: ['dose: numeric_validator: numeric quantity does not belong to the dose field']
- dev-010|Paracetamol: lost in 3 of 3 runs; drops: ['frequency: field_validator: a numeric threshold is assigned to frequency']
- dev-037|Paracetamol: lost in 2 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: value contains a number absent from its quote']
- dev-039|Cetirizine: lost in 1 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: quote does not contain enough of the extracted value']
- dev-040|Thiocolchicoside: lost in 3 of 3 runs; drops: ['duration: grounding: value contains a number absent from its quote']

**c2_repair_v1**
- dev-003|ORS: lost in 3 of 3 runs; drops: ['dose: numeric_validator: numeric quantity does not belong to the dose field']
- dev-005|Amoxicillin: lost in 3 of 3 runs; drops: []
- dev-006|Pantoprazole: lost in 3 of 3 runs; drops: []
- dev-010|Paracetamol: lost in 3 of 3 runs; drops: ['frequency: field_validator: a numeric threshold is assigned to frequency']
- dev-018|Levocetirizine: lost in 3 of 3 runs; drops: []
- dev-031|Zinc: lost in 3 of 3 runs; drops: []
- dev-037|Paracetamol: lost in 3 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: value contains a number absent from its quote']
- dev-039|Cetirizine: lost in 2 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: quote does not contain enough of the extracted value']
- dev-040|Thiocolchicoside: lost in 2 of 3 runs; drops: ['duration: grounding: value contains a number absent from its quote']
- dev-043|Cetirizine: lost in 1 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote']

**c2_repair_v2**
- dev-003|ORS: lost in 3 of 3 runs; drops: ['dose: numeric_validator: numeric quantity does not belong to the dose field']
- dev-010|Paracetamol: lost in 3 of 3 runs; drops: ['frequency: field_validator: a numeric threshold is assigned to frequency']
- dev-037|Paracetamol: lost in 2 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: value contains a number absent from its quote']
- dev-039|Cetirizine: lost in 2 of 3 runs; drops: ['dose: grounding: value contains a number absent from its quote', 'duration: grounding: value contains a number absent from its quote', 'frequency: grounding: quote does not contain enough of the extracted value']
- dev-040|Thiocolchicoside: lost in 3 of 3 runs; drops: ['duration: grounding: value contains a number absent from its quote']


## Repair loop

**c2_repair_v1**: {"mean_misses_in_repairable_attrs": 25.3, "mean_blank_in_repairable_attrs": 10.7, "mean_blank_by_category": {"dropped_by_validator": 8.3, "gold_questionable": 0.3, "matcher_too_strict": 1.0, "said_model_wrong": 1.0}, "mean_misses_in_not_repairable_attrs": 8.3}
- 20261206-040844-c2_repair: {"cases_with_repair_calls": 17, "calls": 25, "applied": 8, "correct": 3, "wrong": 5, "reverted": 4, "rejected": 3, "statuses": {"not_stated": 23, "applied": 12, "reverted": 4, "rejected": 3}}
- 20261206-040848-c2_repair: {"cases_with_repair_calls": 16, "calls": 24, "applied": 8, "correct": 2, "wrong": 6, "reverted": 4, "rejected": 3, "statuses": {"not_stated": 23, "applied": 12, "reverted": 4, "rejected": 3}}
- 20261206-040852-c2_repair: {"cases_with_repair_calls": 16, "calls": 24, "applied": 8, "correct": 2, "wrong": 6, "reverted": 4, "rejected": 3, "statuses": {"not_stated": 23, "applied": 12, "reverted": 4, "rejected": 3}}
**c2_repair_v2**: {"mean_misses_in_repairable_attrs": 22.0, "mean_blank_in_repairable_attrs": 11.0, "mean_blank_by_category": {"dropped_by_validator": 8.0, "gold_questionable": 0.7, "matcher_too_strict": 1.0, "not_in_transcript": 0.3, "said_model_wrong": 1.0}, "mean_misses_in_not_repairable_attrs": 9.0}
- 20261206-042036-c2_repair: {"cases_with_repair_calls": 16, "calls": 29, "applied": 3, "correct": 3, "wrong": 0, "reverted": 4, "rejected": 10, "statuses": {"not_stated": 25, "applied": 7, "reverted": 4, "rejected": 10}}
- 20261206-042039-c2_repair: {"cases_with_repair_calls": 16, "calls": 29, "applied": 3, "correct": 3, "wrong": 0, "reverted": 4, "rejected": 9, "statuses": {"not_stated": 27, "applied": 7, "reverted": 4, "rejected": 9}}
- 20261206-042041-c2_repair: {"cases_with_repair_calls": 16, "calls": 28, "applied": 3, "correct": 2, "wrong": 1, "reverted": 4, "rejected": 9, "statuses": {"not_stated": 25, "applied": 7, "reverted": 4, "rejected": 9}}

## Mean misses per run by attribute and category

**c0**
- medicine_name: {'matcher_too_strict': 1.7}
- dose: {'matcher_too_strict': 1.0, 'not_in_transcript': 1.0}
- frequency: {'gold_questionable': 1.0, 'matcher_too_strict': 8.7, 'said_model_wrong': 1.0}
- duration: {'matcher_too_strict': 1.3}
- route: {'gold_empty_model_filled': 0.7, 'matcher_too_strict': 2.7, 'not_in_transcript': 1.0}
- instructions: {'gold_empty_model_filled': 0.3, 'gold_questionable': 1.0, 'matcher_too_strict': 7.7}

**c1**
- medicine_name: {'dropped_by_validator': 0.3, 'matcher_too_strict': 1.0}
- dose: {'dropped_by_validator': 4.0, 'not_in_transcript': 1.0}
- frequency: {'dropped_by_validator': 5.0, 'gold_questionable': 1.0, 'matcher_too_strict': 7.3, 'said_model_wrong': 1.0}
- duration: {'dropped_by_validator': 4.0}
- route: {'gold_questionable': 0.7, 'matcher_too_strict': 0.3}
- instructions: {'gold_questionable': 0.7, 'matcher_too_strict': 8.7}

**c2**
- medicine_name: {'dropped_by_validator': 0.3, 'matcher_too_strict': 1.0}
- dose: {'dropped_by_validator': 3.7, 'matcher_too_strict': 0.3, 'not_in_transcript': 1.0}
- frequency: {'dropped_by_validator': 3.0, 'gold_questionable': 1.0, 'matcher_too_strict': 6.0, 'said_model_wrong': 1.0}
- duration: {'dropped_by_validator': 3.7, 'matcher_too_strict': 0.3}
- route: {'gold_questionable': 1.0}
- instructions: {'gold_questionable': 1.0, 'matcher_too_strict': 5.3}

**c2_repair_v1**
- medicine_name: {'matcher_too_strict': 1.0}
- dose: {'changed_by_repair': 5.3, 'dropped_by_validator': 1.0, 'matcher_too_strict': 2.3, 'not_in_transcript': 0.3}
- frequency: {'dropped_by_validator': 3.7, 'gold_questionable': 1.0, 'matcher_too_strict': 5.7, 'said_model_wrong': 1.0}
- duration: {'dropped_by_validator': 3.7, 'matcher_too_strict': 0.3}
- route: {'gold_questionable': 0.3, 'matcher_too_strict': 0.7}
- instructions: {'gold_questionable': 1.0, 'matcher_too_strict': 6.3}

**c2_repair_v2**
- medicine_name: {'matcher_too_strict': 1.0}
- dose: {'dropped_by_validator': 1.0, 'matcher_too_strict': 3.0, 'not_in_transcript': 1.0}
- frequency: {'dropped_by_validator': 3.3, 'gold_questionable': 1.0, 'matcher_too_strict': 6.7, 'said_model_wrong': 1.0}
- duration: {'dropped_by_validator': 3.7, 'matcher_too_strict': 0.3}
- route: {'gold_questionable': 0.7, 'matcher_too_strict': 0.3}
- instructions: {'gold_questionable': 1.0, 'matcher_too_strict': 7.0}

