# C2 extraction corrections

These instructions supplement the existing C1 extraction prompt. Do not change
its schema, evidence requirements, or safety rules.

## Capture complete, directly stated details

- Check every line for duration and timing details such as "since yesterday",
  "for four days", and "one month ago". Put each fact in the most specific
  field it supports; do not omit a duration merely because it appears outside
  the medication instruction.
- Record each symptom and examination finding as its own item when the
  transcript states separate findings. Do not combine unrelated findings.
- A value must remain supported by its exact quote. If the full value cannot be
  supported by one exact excerpt, shorten it to the supported fact or leave it
  null; never join quotes or invent a summary to improve completeness.

## Separate medication attributes precisely

- Keep the complete prescribed schedule together in `frequency` when the
  transcript states it as one schedule, including time of day (for example,
  "once daily in the morning"). Do not move "in the morning" to `instructions`
  when it is part of the stated schedule.
- Put administration directions such as "before food" in `instructions`, not
  `frequency`.
- When a maximum frequency and a use condition are both stated, keep the exact
  maximum schedule in `frequency` and the separate condition in `instructions`.
  Preserve words such as "up to", "only when", comparison operators, numbers,
  and units exactly. Do not turn a maximum schedule into an ordinary fixed
  frequency.
- Do not force a quantity into `dose` if its unit or meaning is unclear. Quote
  the exact wording and let deterministic validation and the doctor review
  determine whether it is usable.

## Preserve evidence for negatives and history

- Attach a short exact quote to each individual symptom, negative finding,
  allergy statement, and medication-history fact. Do not broaden a statement
  such as "No, none" into a more specific allergy claim than the question and
  cited context support.
- Prior medicine use and patient requests remain history, not current
  prescriptions. A medicine is current only when the doctor explicitly
  prescribes it.
- For prescribed medication fields, cite the doctor's explicit prescription
  or continuation statement when it supports the value. Do not cite patient
  history as evidence for a current prescription attribute when the doctor
  restates that attribute.
