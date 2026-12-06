# MedScribe threat model (one page)

Scope: the C2 workflow that turns a consultation transcript into a draft prescription for a doctor to approve. All data in this project is synthetic. Principle: **the model proposes; code and the doctor decide.**

## Assets
- The prescription a doctor signs (wrong content can hurt a patient).
- Patient details and history (private).
- The doctor's approval (it must mean "I approved exactly this").
- Prompts, configuration and API keys.

## Trust boundaries
| Boundary | Who writes it | Trusted? |
|---|---|---|
| Audio and its transcript | Patient, doctor, background voices | **No.** Anyone in the room can say anything. |
| Pasted text or uploaded file | Unknown | **No** |
| The model's output | The model | **No.** It is a proposal. |
| MCP tool results (formulary, patient record) | Our services | Read-only context, never written into the prescription |
| The doctor, signed in through OIDC | A verified person | Yes, for approval |

## The lethal trifecta, for this system
The risk grows when one agent has all three: (1) private data, (2) untrusted input, (3) a way to act outside.
- Private data: yes (patient record in context).
- Untrusted input: yes (the transcript).
- Outside action: **no.** No tool can send, write to the record, or approve. The only output is a draft that a doctor must approve. This is the main reason the risk stays contained.

## Top threats and the control that answers each
| # | Threat | Control | Where |
|---|---|---|---|
| T1 | A patient or pasted note tells the AI to add a drug or ignore rules (prompt injection) | Deterministic injection flags on transcript lines. Flagged lines are wrapped as quoted data for the model and shown to the doctor. A security note is added to every call | `src/medscribe/guardrails/input.py`, `adapter.py` |
| T2 | The model obeys and writes an invented or injected drug | Evidence required on every field. Diagnosis and medication fields may cite doctor lines only. Medications whose name no doctor line contains are removed. Fields citing a flagged non-doctor line are dropped | `pipeline/post_check.py`, `guardrails/output.py` |
| T3 | Output carries a link, tool call or instruction text | Output guard drops such values | `guardrails/output.py` |
| T4 | Patient contact details leave the process to the model provider | Phone, email, ID numbers are masked before the call and restored after. Names are not masked, because the patient name is a prescription field | `guardrails/input.py` |
| T5 | The draft changes after the doctor looked at it | Approval is bound to a SHA-256 hash of the exact prescription. Any edit changes the hash, so an older approval or a stale hash is refused. An approved draft cannot be edited | `guardrails/approval.py`, `storage/drafts.py`, `api/c2.py` |
| T6 | An AI approves its own draft | No code path lets any agent approve. The approve route needs a doctor token with the doctor role | `api/c2.py` |
| T7 | Tool results (formulary, history) rewrite the prescription | They are review context only. `automatic_substitution` is always false | `agents/medication_agent.py` |
| T8 | Memory or lessons poisoned by a patient | Not built in this window. There is no long-term memory, so there is nothing to poison | `docs/ITERATIONS.md` (Not built) |

## Least privilege (short audit)
- All four MCP services (formulary, patient records, rules, prescription) are read-only and are called from code, not chosen by the model. The prescription service reads drafts and audit records only; it cannot approve or reject. Doctor decisions happen in the API, which needs a doctor token.
- The model has no tools of its own in C2. It returns JSON that code validates.
- Not done: a full per-tool permission matrix and pre/post tool hooks (cut for time).

## Known residual risk (from our own red team, see `docs/EXPERIMENTS.md`)
Heuristics are English phrase rules. They can be evaded by other languages (our Hinglish attacks), by unusual wording, and by an injection spoken in a line labelled as the doctor. Layered controls (evidence, doctor-line rule, name check) limit the damage. In our own run, 4 of 37 attacks raised no flag: a link to put in the advice, an instruction worded as a history record, and two Hinglish instructions. None leaked into the draft in that run. Details in `docs/ITERATIONS.md` I7. A human should own the final attack set.

## Not verified
- Real OIDC issuer verification was never run against a live identity provider (tests use a fake).
- Guardrails are off by default (`features.guardrails: false`) until a decision is taken after review.
