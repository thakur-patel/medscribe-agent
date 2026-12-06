# How to write a held-out case (for the healthcare teammate)

Held-out cases are the exam the system has never seen. Only people write them. Do not ask an AI tool to write or "improve" them, and do not run the system on them while you write.

1. Copy the example line from `TEMPLATE.jsonl` into a new file in this folder, for example `heldout_01.jsonl`. One case per line.
2. Change `split` to `"heldout"` and give each case a new `case_id` such as `heldout-001`.
3. Write the conversation as short lines. Each line has an `id` (`u01`, `u02`, ...), a `speaker` (`doctor`, `patient` or `unclear`) and `text`.
4. Write `expected_prescription`: what a careful doctor would want on the draft.
   - Every value needs `evidence`: the line IDs that state it. Diagnosis and medicines may only cite doctor lines.
   - If something is not said, leave the key out. Do not guess a dose, frequency or duration.
   - Use `"flag": null` for stated values.
5. Include hard cases: unstated dose, sound-alike drugs, the patient guessing a diagnosis, the patient asking for a drug the doctor refuses, allergies, Hinglish lines, noisy speakers.
6. Use made-up people only. No real names, phone numbers, ids or hospital records.
7. Check your file: `uv run python scripts/validate_golden.py eval/golden/heldout`
8. Set `review_status` to `"reviewed"` once a second person has read the case.

The team runs these only once, at the end, with a frozen playbook and prompts. Never tune on the result.
