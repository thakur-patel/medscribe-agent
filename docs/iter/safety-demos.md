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
