# Task: a real agent team, a single-agent baseline, and planning with replanning (E1, I12 and I13)

Agent name: `agent-team`. Worktree `~/workspace/medscribe-agent-team-wt`, branch `iter/agent-team`. **Model spend cap: US$10 for real model calls. Stop real runs at US$8.** Read `docs/agent-prompts/COMMON.md` first.

## Why

The capstone guide asks whether an agent justifies its cost. MedScribe today is a **fixed workflow**: one model call extracts everything, and the rest is plain code (plus a bounded repair step). `docs/ITERATIONS.md` I3 says so itself: "a workflow, not yet an agent". For a course on agents this is the biggest gap. The guide asks for:

- a **supervisor plus at least 3 specialists**, each with its own tools and a typed hand-off message,
- a **single-agent baseline with the same tools and budget**,
- a **plan object** the user can see, and a **replan** when a tool result contradicts the plan, with a trace that shows it,
- **ReAct** (reason, act, observe, repeat) inside the agents.

This is experiment **E1**: *Does the agent justify its cost?* Fixed workflow versus one agent with all tools versus a team, same model, same tools, same budget. **A negative result is acceptable and must be reported plainly.** The earlier iterations (I2, I3, I6) added machinery without accuracy gains, and the story treats that as a finding. What is not acceptable is an unfair comparison or an unexplained result.

### What the miss analysis (I11, already merged into `dev`) changes about this task

Read `docs/iter/miss-analysis.md` before anything else. Its findings, which you can re-check in `docs/evidence/miss-analysis/`:
- **The model is not the weak spot on this set.** Of 233 gold medication values, the plain C0 model left only about 2 empty. `said_model_missed` is 0 in all 15 saved runs. About 11 of C0's 14 inexact medicines per run (of 53) are the **checker being too strict** about which slot a fact goes in (food timing in `frequency` or in `instructions`).
- **C1 and C2 score below C0 because of code after the model**: grounding drops correct Hinglish values ("ek tablet", "paanch din"), and two validator rules are too strict ("up to three times a day", "one glass"). A separate agent is fixing those (`10-validator-fixes.md`). Do not touch `src/medscribe/grounding/**`.
- So a team of agents has **almost no accuracy headroom on medication extraction** here. **Expect E1 to show no accuracy gain for the single agent or the team.** That is not a failure of this task. Design and report the experiment so that it still answers the real question, *what does the agent cost, and what does it buy?*, with these measured quantities: accuracy under **both checker v2 (default) and checker v3 (experimental, `eval/checker_v3.py`, tuned on dev, report as a second number only)**, cost per case, median and p95 latency, LLM and tool calls per case, errors and timeouts, how often the budget runs out, and the trajectories (loops, denied calls, plan and replan events). What an agent can still plausibly add: **controllability and traceability** (every action is a typed, checked step), **tool-grounded checks** (formulary, patient record contradictions leading to a replan), and **per-section behaviour**. Test those honestly.
- **Do not spend design effort or budget trying to push the medication number up.** If a specialist helps a section, show it with the spread. If nothing helps, say so with the cost.

## Read first

- `docs/iter/miss-analysis.md` and `docs/iter/clinical-review-list.md` (on `dev`). Read them first and in full. Then read `docs/iter/safety-demos.md` and `docs/VIVA_DEMOS.md`: **doctor decisions now resume the graph**, `doctor_approval_gate` re-checks the content hash, and `GET /c2/drafts/{id}/workflow` reports the graph thread. Your team graph must end at **that same gate** and keep its behaviour (reuse the gate logic, do not write a second one).
- `docs/ITERATIONS.md` I2, I3, I5, I6. `docs/THREAT_MODEL.md`. `src/medscribe/agents/` (`graph.py`, `repair_agent.py`, `c1_adapter.py`, `medication_agent.py`, `history_agent.py`), `src/medscribe/control/hooks.py` (`ToolGate`, permission matrix, budget), `src/medscribe/pipeline/` (post-check, C1), `src/medscribe/grounding/`, `src/medscribe/observability/trace.py`, `src/medscribe/llm/`, `eval/run.py` and how it picks a pipeline from the config's `pipeline:` key.

## The design (follow it, record any deviation in your doc)

**What "agent" means here.** The model chooses the next action in a loop: it reasons, calls a tool, reads the result, and decides again, within a hard budget. Code checks every action. The model never writes to the prescription directly: it proposes through a tool, and **code accepts or rejects** (the same pattern as the repair agent).

**Tools** (typed Pydantic inputs and outputs, structured errors, each marked `read` or `write`):
- `read_lines(from_id, to_id)` (read): transcript lines in a range.
- `search_transcript(query)` (read): lines matching a word or phrase (lexical, no model).
- `lookup_formulary(name)` (read): formulary candidates through the existing gated formulary. Candidates only, never a substitution.
- `get_patient_record()` (read): the patient record through the existing gated source. Context only, never merged into the prescription.
- `propose_field(path, value, evidence_line_ids, quote)` (write to a **draft**, not the final prescription): code checks that every evidence ID exists, the quote is a verbatim part of a cited line, the speaker rule holds (diagnosis and medication need doctor lines), and numeric and field validators pass. On failure it returns a structured error the agent can use to try again. That is real self-correction through tool feedback.
- `finish()`: ends the loop. Anything not proposed stays empty and flagged `missing`.

Use the existing `ToolGate` for permission and budget so denied calls are logged. **Each specialist gets only the tools it needs.** The permission matrix must say so, and a test must prove a denied call is denied.

**Budget** (a small class, enforced in code, identical for the single agent and the whole team): maximum LLM calls, maximum tool calls, maximum input tokens, maximum wall time. Pick the numbers from the cost of the current C2 run (about US$0.0023 per case, see `docs/EXPERIMENTS.md`) and write them down. When the budget runs out the run ends with what it has, flagged. It never invents the rest.

**Single agent baseline `agent_single`:** one ReAct loop with all tools, producing the whole prescription.

**Team `agent_team`** (a LangGraph graph in a new module, `src/medscribe/agents/team/`, **without editing `agents/graph.py`**):
- `plan` (supervisor): reads the transcript and writes a **typed `Plan` object**: ordered steps, each with an owner specialist, a goal, the sections it covers, and an expected check. The plan is data: it is stored in state and returned in the review package as `plan_report`.
- Three specialists, each a bounded ReAct loop with its own tools, prompt and budget share:
  1. `intake_specialist`: `patient_details`, `chief_complaints`, `history_of_present_illness`, `duration`, `associated_symptoms`, `past_medical_history`, `family_history`, `personal_history`, `medication_history`, `allergies`, `examination_findings`.
  2. `medication_specialist`: `medications` (medicine name and every attribute) with the formulary tool. Medication is the section with the most structure (several attributes per drug, the formulary, and the slot question of where food timing or "when needed" goes), so it is the natural place for a tool-using specialist. Design it around the real failure modes in the miss analysis (the slot convention, Hinglish phrasing, values that are only implied), **not around raising a score**. Never invent a value to fill a slot.
  3. `diagnosis_advice_specialist`: `diagnosis`, `investigations`, `advice`, `follow_up` (doctor lines only).
- **Typed hand-off messages** between agents (`HandOff` with: from, to, section, proposed fields with evidence, open questions, a status). Validate them with Pydantic. The supervisor reads hand-offs. Specialists do not read each other's chat.
- `merge` (plain code): assembles a `Prescription` from the accepted proposals, runs the **same post-check and the same C1 grounding and validation** as the other pipelines, then continues into the existing downstream steps (patient history, formulary candidates, rules, review package, doctor approval gate). **Reuse these, do not rewrite them.** The approval gate stays: no agent approves.
- **Replan** (the supervisor, bounded to **one** replan per run): triggers are concrete tool contradictions, for example (a) the plan expected a medicine and the formulary returns no candidate for the named drug, so the supervisor adds a step "re-read the lines around the mention and flag it as unrecognised", never inventing a drug; (b) the patient record contradicts a statement (for example an allergy in the record but "no allergies" in the consultation), so the supervisor adds a step to flag the conflict for the doctor; (c) a specialist returns `open_questions`. Record a `ReplanEvent` (trigger, tool result summary, the plan before and after).
- Every node emits a short, honest `summary` (what it did, in numbers) so the demo stream can show it later. Each node has a stable ID, a kind (`model`, `bounded_agent`, `code`, `human`), a one-sentence description, what it reads and writes, and its edges.

**Prompts:** new files `prompts/team_plan.v1.md`, `team_intake.v1.md`, `team_medication.v1.md`, `team_diagnosis_advice.v1.md`, `agent_single.v1.md`, in the existing six-part format (role, context, task, constraints, format, examples). Register them in `configs/models.yaml` by **adding keys only**. Flags and budgets go in a new `configs/team.yaml`. Do not change `configs/c2.yaml` defaults.

## Work plan (commit after each step)

1. **Foundation.** `Budget`, the tool set with validation, `Plan`, `HandOff`, `ReplanEvent`, trace events (use `observability/trace.py`). Tests with `FakeLLM` for: budget enforcement, a rejected `propose_field` (quote not in the line, evidence ID unknown, patient line for a medication), the structured error that lets the agent retry, a denied tool call (specialist outside its matrix), and that `finish()` leaves unproposed fields empty and flagged.
2. **`agent_single`.** The ReAct loop and a pipeline registered in `eval/run.py` (minimal edit) with `eval/configs/agent_single.yaml`. Smoke test on **5 cases** with a real model (a few cents). Look at the traces by hand (`scripts/show_trace.py`). Fix obvious loops (repeated identical calls, no progress) with code, not prompt wishes.
3. **`agent_team`** without replan, `eval/configs/agent_team.yaml`. Smoke test on 5 cases. Read the traces.
4. **Plan and replan.** Add the supervisor plan and the bounded replan. Build a **deterministic offline test** that forces each trigger with a scripted `FakeLLM` and a scripted tool result, and asserts the replan event and the changed plan. Then find **one real dev case** where a replan fires with the real model (search by running the 48 cases once; if none fires, say so and keep the offline trace, do not fake it). Save the trace as `docs/evidence/agent-replan/trace.json` and render a readable version in your doc.
5. **E1 evaluation.** **Pin the code first:** record the git SHA of `dev` at the start of your evaluation, and run every configuration (`c0`, the reused saved runs aside, `agent_single`, `agent_team`) on that same SHA, so the grounding and validator code is identical for all of them. Another agent may merge validator fixes into `dev` while you work. Do not merge them mid-experiment. If they land before you finish and you have budget left, re-run **once** on the new SHA and report both. Score every run with checker v2 **and** checker v3 (`eval/checker_v3.py`, a re-score), and label v3 as experimental. On the 48 dev cases with `--repeats 3`: `c0` (fixed workflow), `agent_single`, `agent_team`; reuse the saved 48-case C2 and C0 runs as extra rows (same cases, same model, noted in the table). Add the **replan on versus off** ablation for the team if the budget allows. Report: precision, recall, medication exact recall, invented (must be 0), cost per case, median and p95 latency, **errors and timeouts (failed runs count)**, mean LLM calls and tool calls per case, denied calls, budget-exhausted runs, and the run-to-run spread. Add **trajectory checks**: percent of runs that ended by `finish()` versus budget exhaustion, repeated-call loops, and any denied tool call. Look at the **per-section** difference too: where does the team help, where does it hurt?
6. **Write-up** (below). Re-read your numbers against the `summary.json` files before you finish.

If the team or the single agent is clearly worse and you can see why in the traces, you may make **one** well-reasoned design change and re-run. Record it as a second iteration of the same experiment, disclose that the dev set is now partly tuned on, and do not keep iterating until a number looks good.

## Tests

`tests/team/**`, all offline with `FakeLLM`: budget, tools (valid and invalid), permission denial, hand-off validation, plan schema, replan triggers (each of the three), merge runs the post-check, graph reaches the approval gate and stops there (`interrupt`), no agent can approve, the speaker rule survives the team path, the offline full run on a fixture transcript produces a valid `Prescription` with 0 invented fields. The whole suite must stay green.

## Deliverables

- `src/medscribe/agents/team/**`, prompts, `configs/team.yaml`, eval configs, tests, and the minimal `eval/run.py` edit.
- `docs/iter/agent-team.md` (design, under 150 lines): a numbered walkthrough that a student can **redraw by hand in five minutes** (a Mermaid diagram plus numbered steps: input, plan, three specialists, hand-offs, merge, checks, approval gate), the tool table (name, read or write, who may call it), the budget numbers, and the replan triggers. Write it so a professor's question like "why three specialists and not one?" is answered by the document itself.
- `docs/iter/agent-team-results.md`: the E1 table, the per-section table, the trajectory checks, the spend ledger, a **plain-language verdict** (does the agent justify its cost, yes, no or only partly, and for which section), the one real replan trace, and a list of the failure modes you saw. Include **draft ITERATIONS entries I12 (agent team versus single agent) and I13 (planning and replan)** and **draft EXPERIMENTS entries 10 and 11**, in the existing format, using only numbers from saved summaries.
- `docs/iter/agent-team-nodes.md`: a node catalogue (ID, title, kind, description, reads, writes, edges) in a table, so the frontend manifest can add the new nodes later. Note that the demo server is not changed by this task (the frontend agent owns it), and write exactly what a follow-up must do to wire the team graph into the demo stream.
- Committed copies of each used `summary.json` in `docs/evidence/agent-*/`.

## Do not

Edit `agents/graph.py`, `api/demo.py`, anything under `web/`, `docs/ITERATIONS.md` or `docs/EXPERIMENTS.md`. Give any agent a way to approve or to write the final prescription without the post-check. Raise the budget for the team above the single agent's. Claim the team "beat" anything unless the saved numbers show it with the spread reported.
