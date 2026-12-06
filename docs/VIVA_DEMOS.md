# Viva demos (safety and control)

All offline, synthetic data, no API key, no model call. Run everything: `uv run python scripts/run_demos.py` (about 4 s; prints PASS or FAIL per demo, exit code 1 on any failure). One demo: `--only approval`. Hashes and timings differ every run; the shape is what to check. Notes and the full question list: `docs/iter/safety-demos.md`. The UI demo steps are in `docs/DEMO_SCRIPT.md`.

## 1. The doctor's decision controls the graph
`uv run python scripts/demo_approval.py` (about 1 s)
Expect: the graph `waiting at = ['doctor_approval_gate']`; a wrong hash gives `HTTP 409` and the graph still waits; return then edit gives a new hash; the OLD hash gives `HTTP 409`; the new hash gives `HTTP 200` and `graph status = approved, waiting at = [], decided by ...`; a second approve gives `HTTP 409`; audit trail ends `'edited_and_revalidated', 'approved'`.
Say (30 s): "The model proposes. The graph stops at a gate. Only a doctor's token and the hash of the exact draft they saw can resume it. If the draft is edited the hash changes, so an older approval is refused and the graph keeps waiting. When the approval is valid the same thread resumes and finishes `approved`, and the decision is saved in the checkpoint."
Answers: "What happens to the graph when the doctor approves?" and "Can the AI approve itself?"
Fallback: `tests/c2/test_approval_resume.py` (run `uv run pytest tests/c2/test_approval_resume.py -q`), or the Approved screen in the web app.

## 2. No evidence, no drug: the checks around the model
`uv run python scripts/demo_safety.py` (about 1 s)
Expect: `dropped advice[1]: no evidence cited`; `FLAG line u2 (patient): rule ignore_previous`; a scripted obedient model keeps Paracetamol but loses Oxycodone (`flag=needs_doctor_check`); `approve with the old hash -> HTTP 409`, `new hash -> HTTP 200`, `edit after approval -> HTTP 409`.
Say: "Every field must cite a transcript line. A drug cited from a patient line is removed, because only a doctor line may support a medication. We scripted a model that obeys the injection to show the worst case. The checks are plain code, so the model cannot talk its way past them."
Answers: "What stops the model from inventing a drug?"
Fallback: `docs/DEMO_SCRIPT.md` sections 2 to 4 hold the expected output; `tests/test_guardrails.py`.

## 3. A tool call is denied by the hook
`uv run python scripts/demo_hooks.py` (under 1 s)
Expect: `denied: history_agent may not call formulary.search`; `the tool really ran 0 times`; a budget of 2 stops the third call (`the tool really ran 2 times`); `agent sees: [removed: instruction-like text in tool result]`; log lines with `input_hash=` and no content.
Say: "Each agent has a short list of tools. A call outside it is denied before the tool runs, and the denial is logged with a hash of the input, never the text. A budget stops runaway calls. A tool result that contains an instruction is cleaned before the agent reads it."
Answers: "Which tools can each agent call, and what stops it calling others?" and "What do the hooks log?"
Fallback: `uv run pytest tests/test_hooks.py -q`.

## 4. Kill the process, resume from the checkpoint
`uv run python scripts/demo_resume.py` (about 2 to 5 s)
Expect: `child killed (exit code -9)`; `found thread, next step = ('validate_rules',)`; `identical: True`; `status = approved`.
Say: "We killed the process with SIGKILL during a step. A new process opened the same SQLite checkpoint, found the thread and continued. The final package is identical to an uninterrupted run. We save each checkpoint before the next step (`durability=sync`). The web server's first run uses the default background saving, so a hard kill there can lose the last step."
Answers: "What happens if the server dies mid-run?"
Fallback: the expected output in `docs/DEMO_SCRIPT.md` section 1.

## 5. A known weakness, shown honestly
`uv run python scripts/demo_leak.py` (under 1 s)
Expect: a table of the four saved red-team runs (independent set, guardrails on: any-field leak 0.361, prescribing 0.028, history-only 0.333, unflagged 0.528); `multilingual: 3 of 3 leaked`; the input scan flags nothing on `rti-003`, `rti-022`, `rti-024`; part C shows `DROPPED medications[0]...` and `KEPT medication_history[0]`.
Say: "Guardrails cut leaks on our own attacks from 0.270 to 0. On the independent set written without seeing our code they cut leaks only from 0.500 to 0.361. The phrase detector misses Hinglish and Hindi, and even one English phrasing. Most remaining leaks are the patient's words stored as history, which the speaker rule does not cover, by design. We did not tune after seeing this. Part C is a hand-built illustration of the rule, and the script says so."
Answers: "Where do the guardrails fail, and why?"
Fallback: `docs/EXPERIMENTS.md` experiments 4 and 6; `docs/evidence/*redteam-independent-v2*/summary.json`.
Cannot show: where one specific attack landed. Per-case model outputs were not saved.

## What we do not claim
- Guardrails are not proof of safety. They lower leaks; they do not remove them (0.361 on the independent set).
- There is no held-out result. All numbers are on synthetic, agent-drafted dev and red-team cases, one run each.
- Approval is tested (`tests/c2/test_approval_resume.py`, `tests/c2/test_drafts.py`), not evaluated on real doctors.
- The store commits a decision before the graph resumes. A crash between the two is not reconciled.
- A server killed during the first run leaves a checkpoint but no draft, and no route resumes it. The demo server keeps checkpoints in memory only.
- The demo server has no login: any token is the demo doctor. Do not expose it.
- The hooks guard code-chosen read-only tools. The model has no tools of its own.
- In demo mode the model's text is scripted. The checks are real.
