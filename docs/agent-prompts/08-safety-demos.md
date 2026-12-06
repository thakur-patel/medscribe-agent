# Task: make the human control real, and the safety demos reliable for the viva

Agent name: `safety-demos`. Worktree `~/workspace/medscribe-safety-demos-wt`, branch `iter/safety-demos`. **Model spend cap: US$0. Make no real model calls.** Read `docs/agent-prompts/COMMON.md` first.

## Why

"The model proposes; code and the doctor decide" is the clearest idea in the project, and the viva will test it. Three things need to be true and easy to show live:

1. **The doctor's decision actually controls the graph.** `docs/CAPSTONE_REQUIREMENTS.md` records a known gap: the approve route does not resume the LangGraph `interrupt()`. The graph stops at the approval gate, and the approve, reject and return routes change the stored draft, but the graph thread is never resumed with the decision. A professor who asks "what happens to the graph when the doctor approves?" would find that the honest answer is "nothing".
2. **The demos work every time, offline, with one command**, and each has a 30-second explanation and the viva question it answers.
3. **We can show our known weaknesses honestly**, live, with evidence. The biggest one: guardrails reduced leaks on our own attack set (21.6% to 0%) but on the independent set only from about 50% to about 36%, and most leaks were the patient's words stored as history (see `docs/EXPERIMENTS.md` experiments 4 and 6).

## Work plan (commit after each step)

### Step A: Approval resumes the graph
1. Read `src/medscribe/api/c2.py` (the `approve`, `reject`, `return` and `edit` routes, around line 209), the `doctor_approval_gate` node in `src/medscribe/agents/graph.py`, `src/medscribe/guardrails/approval.py` (`content_hash`), `src/medscribe/storage/`, `docs/ARCHITECTURE.md` (C2 section), `scripts/demo_resume.py` and `scripts/demo_safety.py`, and `docs/REVIEW_LOG.md` (the row for PR #14 and #18).
2. Write down in `docs/iter/safety-demos.md`, from the code, **exactly what happens today** for each of approve, reject, return-for-edits and edit: what is stored, what happens to the graph thread, which checks run. Do this before changing anything.
3. Make approve, reject and return **resume the graph with the doctor's decision** (`Command(resume=...)` on the same `thread_id`), so the graph finishes in the right state and the audit trail records it. Rules:
   - The **payload-bound hash check stays and runs first**. A stale or missing hash is refused as before (HTTP 409 or whatever the code does today), and the graph is **not** resumed.
   - After an **edit**, an earlier approval is invalid (already true). Show that the graph does not complete on an old approval.
   - Resuming twice must be safe (idempotent or a clear error), and a decision on an unknown thread must give a clear error, not a crash.
   - It must work with both the in-memory checkpointer used by the demo server and the SQL checkpointers (SQLite in `scripts/demo_resume.py`, Postgres in production). Check `durability`: the review noted the server uses default durability, so a hard kill can lose the last step (`docs/DEMO_SCRIPT.md` explains why `durability="sync"` matters). Set it where the route resumes or streams if that is low risk, and say what you did.
   - **Do not edit `src/medscribe/api/demo.py`** (the frontend agent owns it). The demo server mounts the same router, so the fix in `c2.py` must work for it. If the demo server needs a change to benefit, write it as a request in your report.
   - **Keep the graph's shape and the router's contract unchanged.** In `graph.py`, change only what happens **inside** the `doctor_approval_gate` node. Do **not** add, remove or rename nodes or edges, and do not change node IDs or `C2State` field names: the web app reads the compiled graph to draw the workflow and sends those IDs to the browser. In `c2.py`, keep every route path, request body, response shape and status code that the current web app and `tests/c2/test_demo*.py` rely on. You may **add** fields to responses and add new routes. If a response must change shape, stop and write it in your report as a decision for Thakur instead of doing it. Run `tests/c2/test_demo.py` and `tests/c2/test_demo_agentic.py` (the frontend work from PR #24 is in your branch) to prove you did not break the demo, and read `docs/FRONTEND_REPORT.md` first: it records that the API locks approved drafts, so the case "edit after approval" shows up in the UI as "edit after review", and it lists what the demo server and web app rely on.
4. Tests in a new file `tests/c2/test_approval_resume.py` (offline): approve resumes and the graph ends `approved`; reject and return end in their states; stale hash refused and the graph still waiting; edit then approve with the old hash refused; double approve; unknown thread; the invariants (no agent approves, approval needs a doctor token) still hold.

### Step B: One command runs every demo
1. List the demos that exist (`scripts/`, `docs/DEMO_SCRIPT.md`). Run each one and record the real output.
2. Write `scripts/run_demos.py`: runs every demo offline in order, checks the key expected lines (hashes and timings differ between runs; check the shape, as `docs/DEMO_SCRIPT.md` does), prints a pass or fail table, and exits non-zero on failure. Add `tests/test_demo_runner.py` (new file) that runs it offline.
3. Add the demos the viva needs and that are missing, each offline and deterministic:
   - **Approval resumes the graph** (from Step A): shows the graph waiting, a stale hash refused, the real approval, the graph finishing.
   - **A tool call is denied by the hook** (permission matrix or budget), logged and not executed. Check whether `demo_safety.py` already shows it before writing a new one.
   - **A known weakness, shown honestly** (`scripts/demo_leak.py`): take one case from the **saved independent red-team run** (look in `docs/evidence/*redteam-independent*` and `eval/redteam/`), and show without any model call what the guardrails flagged, what leaked, where it ended up (for example the patient's words in `medication_history`), and why the speaker rule did not stop it (it protects prescribing fields, not history). If the saved outputs do not contain enough to show this, write down what is missing and skip the script. Do not make anything up.
4. `docs/VIVA_DEMOS.md` (under 120 lines), one block per demo: the command, the expected output shape, **what to say in 30 seconds**, **which viva question it answers**, how long it takes, and a **fallback** if it fails live (which saved file or screenshot to show). End with a "what we do not claim" list (for example: guardrails are not proof of safety, no held-out result, approval is tested but not evaluated).

### Step C: Safety questions, answered from the code
Add to `docs/iter/safety-demos.md` a section "Questions a professor can ask about control and safety", with a short, honest answer grounded in the code and a pointer to the test or demo that proves it. At least: What stops the model from inventing a drug? Who can approve and how is that enforced? What happens if the doctor edits after approving? What happens if the server dies mid-run? Which tools can each agent call and what stops it calling others? What do the hooks log and what do they never log? Where do the guardrails fail, and why? The `viva-story` agent will merge these into the question bank.

## Done means

Section 8 of COMMON.md, plus: `uv run python scripts/run_demos.py` passes from a clean checkout with no API key, and the new approval tests pass.

## Do not

Make model calls. Change the hash binding, weaken the doctor-token check, or add any code path that approves without a doctor. Edit `api/demo.py`, `web/**`, `docs/DEMO_SCRIPT.md` (the frontend agent adds a section there; put yours in `docs/VIVA_DEMOS.md`), `docs/ITERATIONS.md` or `docs/EXPERIMENTS.md`.
