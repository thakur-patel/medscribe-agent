# I12 and I13: an agent team, a single-agent baseline, and planning with replanning (design)

Branch `iter/agent-team`, started from `dev` e268f7b. Synthetic, agent-drafted dev cases only; there is no held-out result here.

**Status: built and tested offline. The real-model E1 runs were not done.** OpenRouter answered every call with `402 Insufficient credits` (checked twice, the key's own endpoint reports US$0.659 of its US$5 limit left, but the account refuses even a 3-token call). Real spend: US$0. Results and what is missing: `docs/iter/agent-team-results.md`. Nothing below claims a model result.

## What "agent" means here
The model chooses the next action in a loop: it reasons, calls tools, reads the results, and decides again, inside a hard budget. It never writes to the prescription. It proposes through `propose_field`, and code accepts or rejects. A rejection comes back as a structured error the agent can use to try again.

## The graph (redraw it in five minutes)
```mermaid
flowchart TD
  T[transcript] --> P["1 plan (model): typed Plan"]
  P --> I["2 intake_specialist (bounded agent)"]
  I --> M["3 medication_specialist (bounded agent)"]
  M --> D["4 diagnosis_advice_specialist (bounded agent)"]
  D --> R["5 supervisor_review (code): reads hand-offs and tool results"]
  R -- trigger, first one only --> X["6 replan_step"]
  R -- no trigger --> G
  X --> G["7 merge (code): post-check, C1 grounding, validators"]
  G --> H["8 C2 steps: patient history, formulary candidates, rules, review package"]
  H --> TR["9 team_report (code)"]
  TR --> AG["10 doctor_approval_gate (human, the C2 node)"]
```
1. **Input.** A transcript of lines `[id] speaker: text`. Nothing else is trusted.
2. **Plan.** One model call. The supervisor returns a `Plan`: one step per specialist (owner, goal, sections, expected check) and `expected_medicines`. Code repairs the plan (drops a second step for one owner, removes sections outside the owner's list, adds a missing step). If the call fails, a fixed default plan is used and marked `source: default`.
3. **Three specialists**, in order, each a bounded ReAct loop with its own prompt, tools, sections and step cap. Each gets only its plan step, not the other specialists' work.
4. **Hand-off.** Each specialist ends with a typed `HandOff` (from, to=supervisor, step, fields with evidence and quote, open questions, status, calls). Pydantic rejects unknown senders and statuses.
5. **Supervisor review** (code). Reads hand-offs and tool results, and looks for a contradiction (replan triggers below). At most one replan per run.
6. **Replan step.** Runs the one step the replan added (an agent loop, or a code step for a record conflict). A `ReplanEvent` keeps the trigger, the tool result, the plan before and after.
7. **Merge.** Code builds a `Prescription` from the accepted proposals. Anything not proposed stays empty and flagged `missing`. The prescription is then passed through the **existing** `draft_c1` (post-check, evidence grounding, numeric and field validators) by a replay LLM that returns that JSON and makes no model call.
8. **Downstream.** The C2 graph's own nodes: patient history, formulary candidates, rule checks, review package.
9. **Team report.** `plan_report` and `team_report` are added to the review package. They do not change the content hash.
10. **Approval gate.** The C2 `doctor_approval_gate` node, unchanged: it waits for a doctor, and an approval must match the draft's `content_hash`. No agent can approve.

## Why three specialists and not one?
The honest answer first: **the miss analysis says accuracy is not the reason.** The model left about 2 of 233 gold medication values empty; a team has almost nothing to recover. The reasons are control and traceability, and E1 is built to measure what they cost:
- **Least privilege.** The patient record is reachable only by intake, the formulary only by medication, neither by diagnosis. A test proves a denied call is denied and logged.
- **Shorter, section-specific prompts.** The medication rules (slots, Hinglish numbers, "only implied is not said") are only in the medication prompt. The rendered prompts are about 1.0k to 1.4k tokens each (computed from the files, 4 characters per token).
- **Bounded failure.** A specialist that loops uses only its own step share (the shared budget still caps the run).
- **Traceable per section.** A hand-off says what each specialist proposed, rejected and left open.
- **Cost.** One plan call plus three loops: more calls than one agent. Specialists run one after another, not in parallel; they are independent, so parallel is possible, but one sequence keeps the shared draft and the trace deterministic.
Why not two or five? The tool sets split into exactly three groups (record, formulary, none). More specialists would share tools and add hand-offs without a new permission boundary.

## Tools
| Tool | Kind | Who may call | What code checks |
|---|---|---|---|
| `read_lines(from_id, to_id)` | read | intake, medication, diagnosis_advice, single | IDs exist |
| `search_transcript(query)` | read | same | lexical match, no model |
| `lookup_formulary(name)` | read | medication, single | candidates only; records whether any candidate is exact or fuzzy |
| `get_patient_record()` | read | intake, single | context only; "found: false" if no patient ID |
| `propose_field(path, value, evidence_line_ids, quote, flag)` | write (draft only) | all four, supervisor denied | path is valid and in the caller's sections; evidence IDs exist; quote is verbatim in a cited line; speaker rule (diagnosis, medications need doctor lines); next list index only; medicine name before its attributes; C1 numeric and field validators on that medication |
| `finish(open_questions)` | write (ends the loop) | all four | waits if a proposal in the same batch was rejected |
The supervisor has no tools. Every call goes through `ToolGate` (`control/hooks.py`) with the matrix in `agents/team/roles.py`; its post-tool hook also scrubs instruction-like text in tool results. Each turn the model sends a batch of actions (reason, then actions), so a typical specialist needs 1 to 2 calls.

## Budget (one meter per case, same numbers for the single agent and the whole team)
`configs/team.yaml`: **12 LLM calls, 80 tool calls, 60,000 input tokens, 180 s wall time.** Team step caps inside the 12: plan 1, intake 3, medication 4, diagnosis_advice 3, replan 1 (= 12). Single agent: up to 12 steps. Why these numbers: C2 costs about US$0.0021 per case in the saved runs. 60,000 input tokens on gpt-4.1-mini (US$0.40 per million) is at most about US$0.024, about 11 times the C2 cost, as a ceiling a normal run does not approach. A run that hits a limit ends with what it has; the rest is empty and flagged. The team is not given more than the single agent.

## Replan triggers (supervisor, code, first one acts, all are recorded)
a. `unrecognised_medicine`: a proposed medicine got no exact or fuzzy formulary candidate. New step for the medication specialist: re-read the lines, keep the doctor's spelling, flag `needs_doctor_check`. Code sets the flag itself if the agent did not. The synthetic formulary has 12 entries, so this fires often (see results).
b. `record_conflict`: the patient record lists an allergy but the consultation says "no allergies", or a prescribed medicine matches a recorded allergy. New code step: flag the fields for the doctor. The record is never merged. Dev cases carry no patient ID, so this trigger is exercised offline only.
c. `open_question`: a specialist finished with open questions. New step: the same specialist re-reads and proposes or leaves empty.
Replanning can be switched off (`replan: false`): triggers are still recorded with `acted: false`, which gives the ablation.

## Deviations from the brief
1. `ToolGate` tool names are the team tool names, and the formulary is called through `ToolGate.call` around the same searcher, not through `GatedFormulary` (its name is fixed to `formulary.search`).
2. The C2 downstream nodes and the approval gate are nested functions in `agents/graph.py`, which I may not edit. I take them from a C2 graph built at runtime (`graph.nodes[name].bound`). A test checks the gate is `create_c2_graph.<locals>.approval_gate`. This depends on LangGraph internals. Request: expose the nodes at module level.
3. Merge uses a replay LLM into `draft_c1`. Semantic verification is off (C2's saved rows had it on, with a second model).
4. Formulary search is lexical only (no embedding calls); C2's saved rows used hybrid search.
5. The replan decision and the replanned step text are code. The plan itself is written by the model.
6. Style memory and the repair loop are not part of the team path.

## Run it
```
uv run python -m eval.run --config eval/configs/c0.yaml --repeats 3
uv run python -m eval.run --config eval/configs/agent_single.yaml --repeats 3
uv run python -m eval.run --config eval/configs/agent_team.yaml --repeats 3
uv run python -m eval.run --config eval/configs/agent_team_noreplan.yaml --repeats 3
uv run python -m medscribe.agents.team.compare c0=<dir> single=<dir> team=<dir> noreplan=<dir>
uv run python -m medscribe.agents.team.smoke --pipeline agent_team --first 5
uv run python -m medscribe.agents.team.oracle --pipeline agent_team --out <dir>   # no model
```

## Final report
- **Changed (new):** `src/medscribe/agents/team/` (budget, roles, messages, tools, react, merge, supervisor, graph, runner, config, eval_support, compare, oracle, smoke, nodes), 5 prompts, `configs/team.yaml`, 3 eval configs, `tests/team/` (6 files), 3 docs under `docs/iter/`, evidence under `docs/evidence/agent-oracle/` and `agent-replan/`. **Edited:** `eval/run.py` (+31, -3 lines: registers the two pipeline names and adds an `agent` block to the summary), `configs/models.yaml` (5 prompt keys added). No change to `agents/graph.py`, `api/demo.py`, `web/`, `ITERATIONS.md`, `EXPERIMENTS.md`, C0 or `grounding/`.
- **Ran:** `env -u OPENROUTER_API_KEY uv run pytest -q`: 396 passed, 2 skipped (baseline 337 passed, 2 skipped; +59 tests). `ruff check` and `ruff format --check`: clean. Oracle (gold replay, no model) on 48 dev cases for both pipelines: 0 failed runs, 0 denied calls, 0 budget exhaustions, 0 invented.
- **Not run:** every real-model step (smoke tests, the 48-case E1 runs with 3 repeats, the replan ablation, the real replan trace). OpenRouter returned 402. Spend US$0 of the US$10 cap.
- **Could not verify:** that the strict JSON schema for `AgentStep` is accepted by the provider (it uses the same `make_strict` as the prescription schema); how a real model behaves in the loop (loops, wasted retries); any accuracy or cost number for the agents.
- **Thakur must decide:** add OpenRouter credits and run the four commands above (estimated cost in the results doc); whether to keep the C1 validators inside `propose_field` (they reject gold values in 21 cases offline, see results); whether to merge before or after `validator-fixes`, because E1 should be run on one pinned SHA.
- **Requests:** graph owner: expose `approval_gate` and the C2 downstream nodes at module level in `agents/graph.py`. viva-story: paste the draft I12, I13, Experiment 10 and 11 entries from the results doc only after real numbers replace the "not run" cells. `validator-fixes`: the rejections listed in the results doc are the same false positives.
