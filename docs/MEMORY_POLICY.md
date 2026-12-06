# Memory policy (one page)

MedScribe remembers very little, on purpose. Medical data makes memory risky, so we store **formatting preferences of a doctor, and nothing about patients.**

## What is kept
- A doctor's **style rules**, chosen from a fixed list (`CATALOGUE` in `src/medscribe/memory/style.py`):
  - `frequency_style`: abbreviations (OD, BD, TDS, QID) or plain words
  - `duration_style`: digits ("3 days") or words ("three days")
- Per rule we store: an id, the doctor id, the kind, the value, the status (`proposed` or `approved`), a timestamp and who approved it.
- Nothing else. The store file has no place for transcript text, patient names, diagnoses, drug names or doses.

## What is never kept
Patient facts of any kind. A rule is not free text, so there is no way to write a patient fact, a drug or an instruction into memory. The API rejects any kind or value outside the list (HTTP 422).

## Why
Style rules save the doctor from making the same formatting edit every time. Everything clinical still has to be proved by the transcript on every draft.

## Who controls it
- **Scope:** every rule belongs to one doctor id. Another doctor never sees or uses it (tested).
- **Approval:** a rule is used only when its status is `approved`. A doctor approves by adding it or approving a proposal through the doctor-authenticated API (`POST /c2/memory`, `POST /c2/memory/{id}/approve`). The system may propose; it cannot approve.
- **Use:** code applies an approved rule to the draft **after** extraction and validation (`apply_style`). It rewrites only an exact, known wording (for example "three times a day" to "TDS") and leaves evidence and quote unchanged. The model never sees the rules. We tried putting them in the prompt first; that made the model write values the evidence check could not support, so they were dropped (`docs/ITERATIONS.md` I10).
- **Size:** at most one rule per kind, so at most two rules per doctor. A new value replaces the old one.

## How long and how to delete
- Kept until the doctor deletes it. There is no automatic expiry yet.
- Deleting: `DELETE /c2/memory/{id}` for one rule and `DELETE /c2/memory` for all of the doctor's rules. Operators can use `uv run python scripts/memory_cli.py list|delete|delete-all DOCTOR_ID`.
- The store is one file (`data/style_memory.json`, gitignored). Deleting the file deletes all memory.

## Who can read it
The signed-in doctor, through the API. Operators with access to the file can read it; the file holds only the rule fields above.

## Poisoning defence
- No free text enters memory, so a patient, a pasted note or a tool result cannot plant words in it.
- Only a doctor token can approve a rule.
- Rules are formatting only. A rule cannot add a medication or a value: it rewrites a wording that already passed validation.
- A bad rule can only make formatting worse (for example abbreviations when the doctor wants words), and the doctor can delete it.
- The model does not read the rules, so a prompt injection cannot reach them through the model either.

## Short-term context (long consultations)
For transcripts above a configured number of lines (`condense_over_lines`, default off), older long lines are cut short before the model sees them. Line ids and speakers are unchanged, no summary line is created, and a quote taken from a shortened line is still a word-for-word part of the original. Evidence ids therefore always name original lines. This was tested but not evaluated on a long real consultation.

## Not built
Automatic proposals from a doctor's edits, expiry, per-patient memory (deliberately not planned), and a doctor-facing screen. Today the API and CLI are the only ways to manage rules.
