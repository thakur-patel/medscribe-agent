# Agent team: node catalogue

Source of truth: `src/medscribe/agents/team/nodes.py`. A test (`tests/team/test_nodes.py`) keeps this list equal to the compiled graph (node IDs and edges), so a frontend manifest built from it is true. Fields match the manifest in `web/src/agents/manifest.ts` (`id`, `title`, `kind`, `description`, `reads`, `writes`, `edges`). The demo server was **not** changed by this task; the frontend agent owns it.

Kinds: `model` one model call; `bounded_agent` a ReAct loop with a budget; `code` plain code; `human` waits for a doctor.
Nodes marked "C2" are the C2 graph's own functions, taken as they are. `merge` goes to the end of the graph when the merge fails (status `failed`), as the C2 `extract` node does.

| ID | Title | Kind | Description | Reads | Writes | Edges |
|---|---|---|---|---|---|---|
| `plan` | Plan | model | The supervisor reads the transcript and writes a typed plan: one step per specialist. | transcript | plan, initial_plan, usage | intake_specialist |
| `intake_specialist` | Intake specialist | bounded_agent | Proposes patient details, complaints, history, allergies and findings through tools. | transcript, plan, draft | draft, handoffs, usage, tool_log | medication_specialist |
| `medication_specialist` | Medication specialist | bounded_agent | Proposes each prescribed medicine and its attributes; may look names up in the formulary. | transcript, plan, draft | draft, handoffs, usage, lookups | diagnosis_advice_specialist |
| `diagnosis_advice_specialist` | Diagnosis and advice specialist | bounded_agent | Proposes diagnosis, investigations, advice and follow-up from doctor lines. | transcript, plan, draft | draft, handoffs, usage | supervisor_review |
| `supervisor_review` | Supervisor review | code | Reads the hand-offs and tool results. May add one step to the plan (replan). | plan, handoffs, draft, lookups, patient_lookups | plan, replans, replan_pending | replan_step, merge |
| `replan_step` | Replan step | bounded_agent | Runs the one step the replan added: re-read and flag (agent), or flag a record conflict (code). | plan, replans, draft | draft, plan, conflicts, handoffs, usage | merge |
| `merge` | Merge and C1 checks | code | Builds the prescription from accepted proposals, then runs the C1 post-check, grounding and validators. | draft, transcript | prescription, raw_prescription, c1_result, status | get_patient_history |
| `get_patient_history` | Patient history | code | C2 node: fetches the patient record as context. Never merged into the prescription. | patient_id | patient_record | find_medications |
| `find_medications` | Formulary candidates | code | C2 node: formulary candidates for each prescribed name. Candidates only. | prescription | medication_candidates | validate_rules |
| `validate_rules` | Rule checks | code | C2 node: deterministic numeric and field rule checks. | prescription, transcript | rule_findings | assemble_review_package |
| `assemble_review_package` | Review package | code | C2 node: assembles the draft, reports and candidates for the doctor. | prescription, patient_record, medication_candidates, rule_findings | review_package, status | team_report |
| `team_report` | Team report | code | Adds plan_report and team_report (plan, replans, hand-offs, usage) to the review package. | review_package, plan, replans, handoffs, usage | review_package | doctor_approval_gate |
| `doctor_approval_gate` | Doctor approval gate | human | C2 node, unchanged: waits for a doctor; approval must match the draft's content hash. | review_package, request_id | approval_decision, status | END |

Every node also writes a one-line `summary` (what it did, in numbers) to `node_summaries` in the graph state. The last entry belongs to the node that just ran. Examples, from the offline test run: `5 field(s) proposed, 0 rejected, 1 LLM call(s), 6 tool call(s), ended by finish`.

Extra state keys the team adds to the C2 state: `plan`, `initial_plan`, `draft`, `usage`, `handoffs`, `replans`, `replan_pending`, `conflicts`, `agent_runs`, `tool_events`, `tool_log`, `lookups`, `patient_lookups`, `node_summaries`. The review package gets `plan_report` and `team_report` (they sit outside the `prescription` key, so the content hash is unchanged).

## What a follow-up must do to put the team graph in the demo stream
1. **Build the graph.** In `src/medscribe/api/demo.py` (and `c2_runtime.py` for the real stack), choose the graph by a feature flag (for example `features.agent_team` in `configs/c2.yaml`, default off). Build `TeamServices(llm, prompts, config=load_team_config(), medication_agent, formulary, patient_source, sink)` and call `create_team_graph(services, checkpointer)`. The approval gate, resume and `GET /c2/drafts/{id}/workflow` need no change: the gate is the same function. The state also needs `patient_id` for the record tool.
2. **Node order.** Replace `NODE_ORDER` with the IDs above (the stream test compares stream edges with the compiled graph). `replan_step` is skipped when no trigger fires; the stream should show it as `skipped`.
3. **Per-node summaries.** In `_node_summary(node, update)` add a branch per team node. Use `update["node_summaries"][-1]["summary"]` as the headline. Details: `plan` -> `update["plan"]`; specialists -> `update["handoffs"][-1]`; `supervisor_review` -> `update["replans"]`; `merge` -> `update["c1_result"]` drop count.
4. **Tool and model events.** Pass a `sink` object to `TeamServices` whose `record(stage, **kw)` forwards `agent.llm`, `agent.plan` and `tool.*` events to the stream. `ToolGate` already calls `sink.record("tool.<name>", agent=..., outcome=...)`, and a denied call arrives with `outcome="error"` and `error="denied: not permitted"`.
5. **Types and manifest.** Add the new IDs to `NodeId` in `web/src/types.ts`, then one manifest entry each (generate them from `TEAM_NODES`; conditions: `supervisor_review` -> `replan_step` "a tool result contradicts the plan", -> `merge` "no contradiction").
6. **Plan view.** `plan_report.initial_plan`, `.final_plan` and `.replans` (each with `plan_before` and `plan_after`) are enough to draw the plan and the replan diff.
7. **No-key demo mode.** The scripted scenarios in `configs/demo_offline/` hold one extraction answer. The team needs one answer per agent turn. `medscribe.agents.team.oracle.OracleLLM` already turns a prescription into the tool calls a perfect agent would send; make it accept a prescription plus transcript (it takes a golden `Case` today) and use it for the scripted mode. Label such a run as scripted, as the existing demo does.
