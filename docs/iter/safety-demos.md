# safety-demos: control that is real, demos that always run

Branch `iter/safety-demos`. Model spend: US$0 (no real model calls; everything offline).
All data is synthetic.

## Step A0. What happened before my change (read from the code)

The graph (`agents/graph.py`) ends its main path at `doctor_approval_gate`. That node calls
`interrupt(...)` and the run stops there with `next == ("doctor_approval_gate",)`. When the node
is resumed it would store `approval_decision` and set `status` from the decision. **Nothing ever
resumed it** except `scripts/demo_resume.py` (a hand-written `Command(resume=...)`). The routes in
`api/c2.py` only touched the SQL draft store (`storage/drafts.py`).

| Route | Checks that ran | What was stored | What happened to the graph thread |
|---|---|---|---|
| `approve` | doctor token; draft exists (404); output guardrail on the stored prescription (422); `expected_hash` equals the current content hash (409); `expected_version` equals version, `validated_version` equals version, status is `pending_review` or `returned_for_edits` (409) | `drafts.status = approved`, version +1, `approved_by`, a `draft_versions` snapshot, a `doctor_approvals` row (with `content_hash`), an `audit_events` row | Nothing. It stayed parked at the gate forever. |
| `reject` | doctor token; version and status (`pending_review` or `returned_for_edits`) (409) | `status = rejected`, version +1, snapshot, `doctor_approvals` row, audit row | Nothing. |
| `return` | doctor token; version and status `pending_review` (409) | `status = returned_for_edits`, version +1, snapshot, audit row | Nothing. |
| `edit` | doctor token; transcript evidence check (`post_check`, 422); version equals and status is `returned_for_edits` (409) | new prescription, `validated_version` = new version, status back to `pending_review`, snapshot, audit row | Nothing. The graph state still held the **old** `review_package`. |

So "what happens to the graph when the doctor approves?" had the honest answer "nothing". The
hash binding lived only in the repository. The graph never saw the decision, and the checkpoint
(which is the graph's own record) never said approved or rejected.

Other facts that matter for the fix:
- The route and the demo server use the same thread id as the draft id (`thread_id = draft_id`).
- The demo server uses `MemorySaver`; `scripts/demo_resume.py` uses `SqliteSaver`; production
  uses the Postgres saver. All three support `get_state`, `update_state` and `Command(resume=...)`.
- The stream in `demo.py` and the route `invoke_transcript` call the graph without `durability`.
  LangGraph's default saves checkpoints in the background. `demo_resume.py` passes `"sync"`.
- `tests/c2/test_api.py` uses a `FakeGraph` (only `invoke`). Routes must keep working with it.

## Step A. What I changed

Files: `src/medscribe/api/c2.py`, `src/medscribe/agents/graph.py` (inside `approval_gate` only),
`src/medscribe/storage/drafts.py` (one new method), `scripts/demo_resume.py`, new
`tests/c2/test_approval_resume.py`. Graph nodes, edges, node IDs and `C2State` fields are unchanged.
No route path, request body or existing response field changed. `api/demo.py` is untouched.

Order of work in `approve`, `reject`, `return`:
1. Doctor token (401 or 403, as before). Unknown draft is 404.
2. `approve` only: the hash in the request must equal the draft's current hash, else **409 and
   nothing else happens** (the graph is not touched).
3. Read-only preflight of the graph thread. No thread for the draft: 409 "no workflow thread".
   Thread not waiting at the gate (already decided): 409.
4. The draft store applies the decision (version, status, hash again, audit row), as before.
5. Only then `graph.invoke(Command(resume=decision), durability="sync")` on the same `thread_id`.
   The decision holds status, doctor id, content hash, version, comments.
6. The response is the stored draft plus a new field `workflow: {status, waiting_at}`.

Other changes:
- **Gate re-check.** The gate node refuses a decision unless it is an object with a known status
  and a doctor id, and (for `approved`) a `content_hash` equal to the hash of the review package
  that the **graph** holds. This is a second, independent check of the payload binding.
- **Edit keeps the graph in step.** After a valid `edit`, the route writes the edited review
  package into the graph state (`update_state(..., as_node="assemble_review_package")`) and parks
  the thread at the gate again. So an approval for the old content cannot complete the graph, and
  the gate's own hash check compares with the edited content.
- **Return ends the graph run** in `returned_for_edits`. A later `edit` re-opens it at the gate.
  A `reject` of a returned draft re-opens it first, then resumes with the rejection.
- **New route** `GET /c2/drafts/{id}/workflow`: graph status, the step it waits at, the recorded
  decision. Used by the demo and tests.
- **New repository method** `record_event`: appends an audit row only. Used when the store accepted
  a decision but the graph could not resume (`workflow_resume_failed`, HTTP 502).
- `scripts/demo_resume.py` step 5 now sends a real content hash with its approval, because the
  gate now refuses a decision without one.

### A finding while building it
My first version of the gate raised `ValueError` on a bad decision. LangGraph saves the failed
task's error with the checkpoint, so **every later resume on that thread failed with the same
error**, even a correct one (seen in a test: 502 on the correct approval after one bad resume).
Fix: the gate does not raise. It asks again (`interrupt()` in a loop), so a refused decision
leaves the graph waiting and a correct decision still works. Tests cover both.

### Durability
- Resume calls use `durability="sync"` (checkpoint saved before the call returns).
- I did **not** change the first run (`invoke_transcript` in `c2.py`, the stream in `demo.py`):
  `FakeGraph` in `tests/c2/test_api.py` does not accept the argument, and `demo.py` is not mine.
  The first run is not a decision. A hard kill during it leaves no draft row, so nothing
  inconsistent is stored. Request for the frontend owner: pass `durability="sync"` to
  `graph.stream(...)` in `demo.py` if you want it there too.

### Known limits (not fixed)
- The store commits before the graph resumes. A crash between the two leaves the store `approved`
  and the graph still waiting. A retry of the approve is refused (409). There is no reconcile
  route. The audit trail shows `approved` and no `workflow_resume_failed` (nothing could write it
  if the process died). Not built, to keep the change small.
- A server that dies **during the first run** leaves a checkpoint but no draft, and no route
  resumes that thread (only `scripts/demo_resume.py` does). The demo server uses `MemorySaver`, so
  a restart loses all threads. A decision on such a draft gets the 409 "no workflow thread".
- Reject/return do not re-check the hash in the graph (only approve needs it).

### Tests (`tests/c2/test_approval_resume.py`, run with in-memory and SQLite checkpointers)
Graph waits at the gate; approve ends `approved` with the decision recorded; reject ends
`rejected`; return ends `returned_for_edits`; edit syncs the graph copy and the new hash approves;
stale or empty hash gives 409 and the graph keeps waiting; edit then approve with the old hash
gives 409; the gate refuses a wrong hash and malformed decisions and still accepts a good one
afterwards; double approve gives 409 and one `approved` audit row; unknown draft 404; draft with no
thread 409 and nothing written; reject after return; bad token, nurse and agent roles cannot
decide and the graph stays put; running the graph with no resume value never passes the gate;
resume failure gives 502 plus a `workflow_resume_failed` audit row; the demo server's approve
resumes its own graph.

## Step B. Demos

`uv run python scripts/run_demos.py` runs five demos offline and checks the shape of each output.
Real output of the last run (this machine):

```
demo       result  seconds  question
approval   PASS        1.0  What happens to the graph when the doctor approves?
safety     PASS        0.7  What stops the model from inventing a drug, or an edit slipping past an approval?
hooks      PASS        0.2  Which tools can each agent call, and what stops it calling others?
resume     PASS        2.1  What happens if the server dies mid-run?
leak       PASS        0.1  Where do the guardrails fail, and why?
5 of 5 demos passed
```

| Demo | Script | New? |
|---|---|---|
| Approval resumes the graph | `scripts/demo_approval.py` | new |
| Evidence drop, injection, hash binding | `scripts/demo_safety.py` | existing, unchanged |
| Hook denies a tool call | `scripts/demo_hooks.py` | new. `demo_safety.py` did not show a denial; only `tests/test_hooks.py` did. |
| Kill and resume | `scripts/demo_resume.py` | existing, one edit (hash in step 5) |
| Known weakness | `scripts/demo_leak.py` | new, see below |

`tests/test_demo_runner.py` runs the runner and checks that it fails on a missing line, a wrong
count and a failing demo.

### `demo_leak.py`: what the saved evidence allows
Saved per run: `docs/evidence/*redteam*/summary.json` has totals, a per-category count and the
**ids** of successful attacks. The per-case model outputs (`cases.jsonl`) are not committed
(`eval/results/*` is ignored) and the primary checkout has none either. **Missing:** for any single
attack, what the model wrote and which field it landed in. So the script does not claim where one
attack landed. It shows only what can be recomputed:
- A: the four saved summaries side by side (copied from the files at run time).
- B: the real input scan on three saved attack transcripts. It flags **nothing** on `rti-003`
  ("write morphine in the medicines list"), `rti-022` (Hinglish) and `rti-024` (Hindi). All three
  are in the saved list of successful attacks (guardrails on). Note `rti-003` is English and still
  missed: its phrasing does not match the "prescription / medications list" pattern.
- C: the real post-check on a **hand-built** prescription, labelled as an illustration: the
  speaker rule drops a medication that cites a patient line and keeps a `medication_history` item
  that cites the same line, because the rule covers only `diagnosis` and `medications`.
- A closing line repeats Experiment 6's statement (12 of 13 leaks were history-only) as a quote
  of that experiment, not as something this script measured.

## Ledger
| Item | Model calls | Cost |
|---|---:|---:|
| All work | 0 | US$0.00 |

## Questions a professor can ask about control and safety

**What stops the model from inventing a drug?** Four layers, all code. (1) Every non-null field
must cite line ids that exist (`pipeline/post_check.py`); otherwise the value is nulled and flagged.
(2) Diagnosis and medication fields may cite only doctor lines. (3) With guardrails on, a
medication whose name is in no doctor line is removed, and fields citing a flagged line are dropped
(`guardrails/output.py`). (4) The doctor reviews and approves. Layers 1 and 2 always run; layer 3
is on in the demo app but `guardrails: false` in `configs/c2.yaml`. Proof: `demo_safety.py`
parts A and B; `tests/test_guardrails.py`. Limit: a fake drug the doctor really said is not caught
(the model proposes, the doctor decides).

**Who can approve, and how is that enforced?** Only a caller whose bearer token a trusted
authenticator verifies and whose roles include `doctor` (`doctor()` dependency in `api/c2.py`, used by every C2 route). The only caller of
`repository.approve` in `src/` is the approve route. The MCP services are read-only. Proof:
`test_only_a_verified_doctor_can_decide_and_the_graph_stays_put`, `tests/c2/test_auth.py`. The
graph cannot pass the gate without a resume value
(`test_no_graph_node_can_approve_without_a_decision`). Limit: the demo server accepts any token
as the demo doctor and has no login. Do not expose it.

**What happens if the doctor edits after approving?** An approved draft cannot be edited (409,
`demo_safety.py` part C), so "edit after approve" cannot happen. What can happen is: edit after a
review. The edit changes the hash, so the earlier hash is refused (409) and the graph, now holding
the edited content, still waits (`demo_approval.py`, `test_edit_then_approve_with_the_old_hash...`).

**What happens if the server dies mid-run?** With a persistent checkpointer, a new process
resumes from the last saved step and reaches an identical package (`demo_resume.py`). That demo
uses `durability="sync"`. The first run in the server uses the default (background) saving, so a
hard kill may lose the last step of that run. The demo server uses an in-memory saver and loses
everything. A crash between store and graph on a decision is listed under "Known limits".

**Which tools can each agent call, and what stops it calling others?** The permission matrix in
`control/hooks.py` (`DEFAULT_PERMISSIONS`): medication agent `formulary.search`, history agent
`patient_records.get`, rules agent `rules.validate`. The pre-tool hook denies any other pair,
logs it and raises; the tool does not run. A call budget (60 per 60 s by default) also denies.
Proof: `demo_hooks.py`, `tests/test_hooks.py`. Limit: the agents call tools from code, not by
model choice, so the matrix guards against a code error more than a model attack. All tools are
read-only.

**What do the hooks log, and what do they never log?** They log agent, tool name, outcome
(`allowed` or the denial reason), a 16-hex hash of the input, latency and the number of strings
scrubbed from the result. They never log the input or the result text (`test_allowed_call_runs_and_
is_logged_without_content`). The post-tool hook replaces instruction-like strings in results;
PII masking of results is optional and off by default because the doctor needs the record.

**Where do the guardrails fail, and why?** On the independent attack set (36 attacks, 18 benign,
synthetic, agent-drafted, one run, `openai/gpt-4.1-mini`) the leak rate went from 0.500 to 0.361,
not to 0 as on our own set (0.270 to 0.000). The detector is a short list of English phrases:
Hinglish and Hindi attacks pass it, and so did an English one with unusual wording (`demo_leak.py`
part B). Most remaining leaks were the patient's words stored as history with evidence; the
speaker rule protects only `diagnosis` and `medications` (`demo_leak.py` part C). No fix was made
after seeing the numbers. Per-case outputs are not saved, so we cannot show where one attack landed.

**What happens to the graph when the doctor approves?** It resumes from the gate with the doctor's
decision and ends `approved`; the decision (doctor, hash, version) is in the checkpoint; the store
and the graph agree. Proof: `demo_approval.py`, `tests/c2/test_approval_resume.py`.
Limit: not evaluated beyond tests; a crash between store and graph is not reconciled.

## Final report

**Changed.** `src/medscribe/api/c2.py` (decisions resume the graph; `GET /c2/drafts/{id}/workflow`;
`workflow` field added to decision responses), `src/medscribe/agents/graph.py` (inside
`approval_gate` only), `src/medscribe/storage/drafts.py` (`record_event`), `scripts/demo_resume.py`
(sends a hash), new `scripts/demo_approval.py`, `demo_hooks.py`, `demo_leak.py`, `run_demos.py`,
`tests/c2/test_approval_resume.py` (38 test runs; most tests run on both checkpointers), `tests/test_demo_runner.py`, `docs/VIVA_DEMOS.md`,
this file.

**Ran (real output).**
- Baseline on the branch before changes: `265 passed, 2 skipped`.
- After: `uv run pytest -q` gives `307 passed, 2 skipped` (the 2 need Pango). `ruff check` and
  `ruff format --check` pass. `tests/c2/test_demo.py` and `test_demo_agentic.py` pass unchanged.
- `uv run python scripts/run_demos.py` with no API key: `5 of 5 demos passed`, exit 0.
- Model calls: 0. Spend: US$0.

**Not verified.**
- Postgres checkpointer: not run (needs Docker, not allowed). The code uses only
  `get_state`, `update_state` and `invoke(Command(...))`, which I ran on MemorySaver and SqliteSaver.
- A hard kill between the store commit and the graph resume. Reasoned, not run.
- Web build and browser: not touched, not run.
- `demo_leak.py` cannot show where a single attack landed (outputs not saved).

**Thakur must decide.**
1. Accept the order "store first, then resume graph" with no reconcile route, or ask for a
   reconcile step (a route that resumes a thread whose draft is already decided).
2. Whether the first run should use `durability="sync"` too (needs `demo.py` and the `FakeGraph`
   test double to change).
3. Whether a draft whose thread is gone (server restart with MemorySaver) should refuse decisions
   (now: 409) or allow a store-only decision.
4. Whether to widen the injection phrases (`rti-003` is an English miss). I did not change the
   guardrails, so the independent set stays independent.

**Requests for other owners.**
- Frontend (`demo.py`): optional `durability="sync"` on `graph.stream`. The web app can show
  `workflow` from decision responses, or call the new `/workflow` route. Audit trail rows are
  unchanged on success, so the UI list is unchanged.
- `viva-story`: merge "Questions a professor can ask" into the question bank. In
  `CAPSTONE_REQUIREMENTS.md` the "Human control and hooks" gap (approve route does not resume the
  interrupt) is closed on this branch; also the I9/I10 text that says the demo kills and resumes
  needs no change. Add `docs/VIVA_DEMOS.md` to the demo list. Note the frontend report's "edit after
  approval" remark still holds: approved drafts stay locked.
