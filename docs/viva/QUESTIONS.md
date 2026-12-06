# Viva question bank

Questions a professor is likely to ask, drawn from what happened while building. Each has a **short answer** (about 30 seconds, said aloud, "we"), the **evidence** that backs it, a **likely follow-up** with its answer, and **the trap**: the overclaim or dodge to avoid.

Rules for every answer:
- All data is synthetic. The 48 dev cases were drafted by an agent and are not clinically reviewed. We have no held-out result. Say "on our synthetic, agent-drafted dev cases".
- Numbers are in [`docs/presentation/NUMBERS_TO_SHOW.md`](../presentation/NUMBERS_TO_SHOW.md). Run folders are `eval/results/<run>`, with copies of `summary.json` in `docs/evidence/<run>/`.
- If you do not know, say so, and say where you would look. That is a good answer.
- `[TEAM TO FILL]` marks where your own role or experience belongs. Do not leave it blank in the viva.
- **Agents, status in one line:** the supervisor-and-specialists team, the single-agent baseline, the typed plan and the bounded replan are **built and tested offline (59 tests), and not run with a real model** (OpenRouter returned 402, US$0 spent). They are **not in the web demo**. Never say the team beat, or lost to, anything.

Groups: **A** agent architecture (18), **B** hard questions from our own experience (17), **C** evaluation (7), **D** safety and trust (12), **E** data and ethics (4), **F** cost and production (4), **G** honest limits and next steps (4). Total 66.

---

## A. Agent architecture

### A1. Why did you build a fixed workflow before an agent?
**Short answer.** We needed a number before we could improve anything, and a fixed path is the easiest thing to measure and explain. C0 is one model call plus a code post-check. It gave us the baseline that every later change is compared with. A fixed path also has no tool choices that can go wrong while we are still learning where the errors are.
**Evidence.** `docs/ITERATIONS.md` I0; `src/medscribe/pipeline/` (C0 is frozen); `20261108-212040-c0`.
**Follow-up.** *Did the workflow turn out good enough?* On the 48 dev cases C0 had the best medication exact recall (0.736) and recall (0.928) of C0, C1, C2. More structure did not help accuracy.
**Trap.** Do not say "we started simple because agents are risky" as if it were a plan. The record says we needed a baseline. Do not say the fixed workflow "beats agents": we built a single agent and a team but could not measure them against it (see A15).

### A2. What is the difference between a workflow, an agent and a team?
**Short answer.** In a workflow, our code fixes the path and the model fills in content. In an agent, the model chooses what to do next, for example which tool to call, inside a budget. In a team, a supervisor hands tasks to specialist agents, each with its own tools and a typed hand-off. MedScribe has all three as code: the C2 graph is a workflow with one bounded repair step, and `agents/team/` holds a single agent and a supervisor with three specialists. The web demo runs only the workflow.
**Evidence.** `src/medscribe/agents/graph.py` (fixed edges); `src/medscribe/agents/team/` (`react.py`, `single.py`, `graph.py`, `roles.py`); `docs/iter/agent-team.md`; `docs/ITERATIONS.md` I3 and I12.
**Follow-up.** *Is the repair step really an agent?* Weakly. The model proposes a value. Code decides whether repair runs, which fields it may touch (a closed list of five) and whether the proposal is accepted. The model chooses no tool and no next step. The team's specialists do choose tools, inside a permission matrix and a budget.
**Trap.** Do not call the C2 graph "multi-agent". Do not say the team is part of the demo or that it was measured with a real model.

### A3. What is a bounded agent, and why is the repair step one?
**Short answer.** A bounded agent has a closed job, a small set of things it may touch, a cap on tries, and code that accepts or rejects what it proposes. Repair may only fill five medication details, sees only one medication's nearby lines, must quote a doctor line word for word, and gets at most 2 attempts. Anything that fails is put back.
**Evidence.** `src/medscribe/agents/repair_agent.py` (module docstring); `tests/test_repair.py`; I6 in `docs/ITERATIONS.md`.
**Follow-up.** *Can it add a medication?* No. It cannot add one, change a name, or touch non-medication fields.
**Trap.** Do not say bounded means safe. It means the damage is limited and checked. v1 still made the score worse (0.635) without inventing anything.

### A4. Why LangGraph?
**Short answer.** The course and the capstone guide ask for typed state, conditional edges, a persistent checkpointer and an `interrupt()` for human approval, and LangGraph gives all four. We used the conditional edge for the repair loop and the interrupt for the approval gate. [TEAM TO FILL: your own reason and what else you considered.]
**Evidence.** `src/medscribe/agents/graph.py` (nodes, `add_conditional_edges`, `interrupt`); `tests/c2/test_graph.py`.
**Follow-up.** *Did LangGraph make it more accurate?* No. C2 had no accuracy gain over C0 (I3, I5). The graph gives control and recovery.
**Trap.** Do not claim the framework improved the product. It organised it.

### A5. What is `interrupt()` and what does the checkpointer give you?
**Short answer.** `interrupt()` pauses the graph at the approval gate and waits for a human decision. The checkpointer saves the graph state after each step, so a paused or killed run can continue from the same state. In production the checkpointer is Postgres. The demo script uses SQLite so it needs no Docker. A doctor's approve, reject or return now resumes that same thread, and the gate re-checks the content hash.
**Evidence.** `graph.py` `approval_gate`; `api/c2.py` (`Command(resume=...)`, `durability="sync"`); `tests/c2/test_approval_resume.py` (38 tests, memory and SQLite); `scripts/demo_approval.py`; `scripts/demo_resume.py`; I9 and I14.
**Follow-up.** *Was it always like that?* No. Before I14 the approve route wrote the database and never resumed the graph, so the graph stayed parked forever. We found that by reading the code and fixed it. *Verified on Postgres?* No. Only memory and SQLite checkpointers were run.
**Trap.** Do not say resume is bulletproof, or that Postgres was tested. A crash between the store write and the graph resume is not reconciled (D11). The server's first run still uses the default background saving.

### A6. Why are the MCP services read-only?
**Short answer.** Least privilege. The four services (formulary search, patient-record lookup, rules check, draft and audit lookup) only give review context. Nothing a tool returns is written into the prescription. No tool can send, write to the record, or approve. That keeps the outside-action leg of the "lethal trifecta" closed.
**Evidence.** `docs/THREAT_MODEL.md` (trifecta and least privilege); `src/medscribe/mcp_servers/`; `tests/c2/test_mcp_servers.py`; `docs/architecture/index.html` (Tools table).
**Follow-up.** *Is read-only enforced in code?* Documented and tested for behaviour. The guide wants each tool marked read or write; ours are not marked in code (`docs/CAPSTONE_REQUIREMENTS.md`). The pre-tool hook also checks which agent may call which tool.
**Trap.** Do not say the services use the `FastMCP` helper. We used the MCP Python SDK server class and did not verify the helper (A-W10-01).

### A7. What is each tool allowed to do?
**Short answer.** Four tools, all read. `search_formulary(query, top_k)` returns candidate drugs with a source ID, for review only, never a substitution. `get_patient_record(patient_id)` returns a synthetic record. `validate_prescription` returns rule findings and does not change its input. The prescription service reads drafts and audit history and cannot approve or reject. The permission matrix lets `medication_agent` call only `formulary.search`, `history_agent` only `patient_records.get`, and `rules_agent` only `rules.validate`.
**Evidence.** `src/medscribe/control/hooks.py` `DEFAULT_PERMISSIONS`; `tests/test_hooks.py`; `docs/architecture/index.html`.
**Follow-up.** *What stops a tool result from carrying an instruction?* The post-tool hook replaces instruction-like text with a placeholder and logs the call with a hash of the input, never the content.
**Trap.** The model does not choose tools. Code calls them. Do not describe MedScribe as "tool-using agents".

### A8. What is ReAct, and where does it appear in MedScribe?
**Short answer.** ReAct is a loop where a model reasons, acts with a tool, observes the result, and reasons again. It appears in the agent team and the single agent: each specialist is a bounded loop (`react.py`) that sends a batch of actions, reads the results (a rejection comes back as a structured error it can use), and ends with `finish`, inside a budget of 12 LLM calls, 80 tool calls, 60,000 input tokens and 180 s. It is not in the main C2 path or the web demo. It has not been run with a real model, only with scripted answers in tests.
**Evidence.** `src/medscribe/agents/team/react.py`, `budget.py`, `tools.py`; `tests/team/`; `docs/iter/agent-team.md`.
**Follow-up.** *What does the repair step have, then?* A propose-and-check loop: the model proposes, code accepts or reverts, at most 2 tries. No tool choice.
**Trap.** Do not say we measured ReAct. We built it and tested it offline. How a real model behaves in the loop (wasted retries, loops) is unknown.

### A9. What is a plan object, and what is a replan?
**Short answer.** A plan object is a written, typed plan the user can see before work starts. A replan revises it when a tool result contradicts it. In `agents/team/messages.py` the supervisor's `Plan` has one step per specialist (owner, goal, sections, expected check) and the list of medicines it expects. After the specialists finish, plain code reads their hand-offs and tool results. If a trigger fires, it adds one step and records a `ReplanEvent` holding the plan before and after. At most one replan per run. Triggers: a medicine with no formulary match, a conflict with the patient record, an open question from a specialist.
**Evidence.** `src/medscribe/agents/team/messages.py` (`Plan`, `ReplanEvent`), `supervisor.py` (`decide_replan`); `docs/evidence/agent-replan/trace.json`; `tests/team/`.
**Follow-up.** *Show me a replan.* The trace on dev-012: nitrofurantoin gets no formulary candidate, so the plan goes from 3 steps to 4 and a medication step re-reads the line and flags it. The model text in that trace is scripted. The formulary lookup, tool gate, validators and the supervisor's decision are real code. We have no replan trace from a real model.
**Trap.** Do not call the repair loop a replan, and do not present the dev-012 trace as a model result. In the replay a replan fired in 17 of 48 cases because the synthetic formulary has 12 entries. That says "small formulary", not "good plan".

### A10. Why is there a conditional edge from the rules step back to repair?
**Short answer.** The rules step finds what is missing. A function decides whether repair is worth a model call (some medication detail is empty and the nearby doctor lines hint at it). If so, repair runs once and the rules run again. Otherwise the graph goes on to the review package.
**Evidence.** `graph.py` `needs_repair`, `add_conditional_edges("validate_rules", ...)`, `add_edge("repair", "validate_rules")`; flag `features.repair_loop`.
**Follow-up.** *Can it loop forever?* No. `repair_done` is set after one run, and the repair itself has a cap of 2 attempts.
**Trap.** The flag is off by default. Say "when it is switched on".

### A11. Why does the model appear in only two places?
**Short answer.** The model proposes at extraction, and, if switched on, at repair. Everything that accepts, drops or approves is code or the doctor. That makes the "model proposes; code and the doctor decide" rule visible in the architecture. (An optional rerank of formulary candidates also uses a model in the retrieval eval, but it is not wired into the running app.)
**Evidence.** `docs/architecture/index.html` system map; A-W5-05.
**Follow-up.** *And the semantic verifier?* It exists in C1 and calls a model only for ambiguous findings. It made 0 calls in the saved runs.
**Trap.** Do not forget the rerank and the semantic verifier if someone asks "only two?". Say "two in the main path".

### A12. Do you have a multi-agent team? What did it do better than one agent?
**Short answer.** We built one, and we have no result that says it did better or worse. The team is a supervisor and three specialists (intake, medication, diagnosis and advice), with a single-agent baseline on the same budget. It has 59 offline tests. The real comparison (E1) was not run, because every model call returned 402. The only numbers are from an offline oracle (a perfect proposer, not a model). The team is also not in the web demo: the demo shows the fixed workflow with the repair loop.
**Evidence.** `docs/iter/agent-team.md`, `docs/iter/agent-team-results.md` (the E1 table says "not run" in every model cell); `docs/EXPERIMENTS.md` Experiment 10; `docs/evidence/agent-oracle*/`.
**Follow-up.** *Why build it if accuracy would not rise?* The miss analysis (I11) said the model left almost nothing empty, so we expected no accuracy gain. The reasons are control and traceability: least-privilege tools per specialist, typed hand-offs, a plan the doctor can see.
**Trap.** Never say "the team beat the single agent", or that it lost. Say: built, tested offline, not measured with a real model, and why. Also: the repo's C0, C1, C2 names differ from the guide's.

### A13. How do specialists hand work to each other?
**Short answer.** Through typed messages. Each specialist ends with a `HandOff` (from, to the supervisor, the plan step, the fields it proposed with evidence and quote, open questions, status, and its call counts). Pydantic rejects an unknown sender or status. A specialist sees only its own plan step, not the others' work. The supervisor reads the hand-offs in code and merges the accepted proposals into one prescription, which then goes through the existing post-check, grounding and validators.
**Evidence.** `src/medscribe/agents/team/messages.py` (`HandOff`), `merge.py`; `tests/team/test_foundation.py`.
**Follow-up.** *And in the C2 graph?* Nodes pass typed state (`C2State`), not messages.
**Trap.** Do not describe a hand-off that was only ever run with scripted answers as "tested with a real model".

### A14. What stops one agent from approving a draft?
**Short answer.** No code path lets any agent approve. The approve route needs a doctor token with the doctor role and the hash of the exact draft. Tools are read-only. The post-check and output guard can only remove or flag.
**Evidence.** `docs/THREAT_MODEL.md` T6; `src/medscribe/api/c2.py`; `tests/c2/test_api.py`.
**Follow-up.** *Has the doctor token check been run against a real identity provider?* No. Tests use a fake issuer (`tests/c2/test_auth.py`). Real OIDC was never run.
**Trap.** Do not say "OIDC verified". It is tested with a fake.

### A15. Why was E1 not run?
**Short answer.** Every OpenRouter call returned `402 Insufficient credits`. The agent checked twice, and even a 3-token call failed, although the key's own endpoint showed some limit left, so the account balance was empty. Nothing was spent. A 5-case smoke run ended every case `llm_error` and was counted as a failed run, not a crash. E1 would run `c0`, `agent_single`, `agent_team` and `agent_team_noreplan` on the 48 dev cases, 3 repeats, one pinned SHA, and report precision, recall, medication exact recall, invented count, cost per case, p95 latency and failed runs. Our rough estimate from prompt size is US$2 to US$4. That is not measured.
**Evidence.** `docs/iter/agent-team-results.md` (status paragraph, spend ledger US$0); `docs/EXPERIMENTS.md` Experiment 10; `docs/iter/agent-team.md` (commands).
**Follow-up.** *What would you claim from it?* Only the table: accuracy, cost and latency of each config on synthetic, agent-drafted dev cases, with the spread of three runs. We would not claim held-out accuracy. We would not claim the team "justifies its cost" unless the numbers show it, and the miss analysis predicts no accuracy gain.
**Trap.** Do not say "we ran out of time" if the record says 402, and do not say "it probably works". Do not quote the US$2 to US$4 as a cost. It is a guess.

### A16. What does the oracle show, and what does it not show?
**Short answer.** The oracle replays the gold answers as if a perfect model had proposed them, through the real tools, tool gate, validators, merge, supervisor and replan. It shows the plumbing works on 48 cases (0 failed runs, 0 denied calls, 0 invented) and that the checks inside `propose_field` reject some perfect proposals. After the validator fixes, its medication exact recall is 0.830 (0.736 before) and rejected proposals fall from 0.438 to 0.208 per case. It says nothing about what a model does.
**Evidence.** `docs/evidence/agent-oracle/`, `docs/evidence/agent-oracle-after-validator-fixes/`; `docs/iter/agent-team-results.md`.
**Follow-up.** *Is 0.830 higher than C0's 0.736 then?* Different things. 0.830 is a ceiling for a perfect proposer through this code. 0.736 is a model's saved result. Do not compare them as if both were model runs.
**Trap.** Never put an oracle number in a table next to model results without the label.

### A17. Why three specialists, and not one or five?
**Short answer.** The tools split into three groups: the patient record (intake only), the formulary (medication only) and neither (diagnosis and advice). Each group is a permission boundary, and a test shows a denied call is denied and logged without running the tool. More specialists would share tools and add hand-offs with no new boundary. We did not test that a team does better.
**Evidence.** `src/medscribe/agents/team/roles.py`; `tests/team/test_foundation.py`; `docs/iter/agent-team.md` "Why three specialists".
**Follow-up.** *What does the supervisor do?* One model call writes the plan. Then code reviews the hand-offs and decides on a replan.
**Trap.** Do not say the supervisor is a clever model deciding everything. Its review and replan are plain code, on purpose, so the same inputs give the same replan.

### A18. Is the agent team in the demo?
**Short answer.** No. The web demo and the Agent view show the fixed workflow with the repair loop. The team graph exists as code, tests, traces and results, and was left out of the demo on purpose for the final iteration.
**Evidence.** `docs/iter/agent-team.md`; `grep` for "team" in `src/medscribe/api/demo.py` finds nothing; `docs/AGENT_VIEW.md`.
**Follow-up.** *How would a professor see it?* Through `uv run python -m medscribe.agents.team.oracle --pipeline agent_team --out <dir>` (no model) and the trace file. We would say the model text in the trace is scripted.
**Trap.** Do not let the audience think the Agent view shows the team.

---

## B. Hard questions from our own experience

### B1. Why did the repair loop not help?
**Short answer.** Four reasons, all from the saved runs. The miss analysis (I11) found that the model left nothing the doctor said unrecorded (`said_model_missed` is 0 in all 15 runs), so repair had almost nothing to repair. Also, v1 put strengths such as "500 mg" into the dose field, and the quote was real, so the evidence check passed on a wrong field. After a code rule fixed that, v2 matched the baseline (0.698 against 0.711) but no better. And only about 3 repairs were applied per run, so even a correct repair often did not make the whole medication match. The misses are mostly not "said but missed".
**Evidence.** I6 in `docs/ITERATIONS.md`; `20261206-040843-c2` (off), `20261206-040844-c2_repair` (v1), `20261206-042036-c2_repair` (v2), each with two more runs; `eval/repair_report.py`.
**Follow-up.** *Is v2 a fair test, since you tuned the rule on the dev set?* No, it is partly tuned. We say so. The honest claim is "no gain", and we kept the code off by default.
**Trap.** Do not say "repair works, it is just small". The mean of three is level with off. Also never say it "reduced errors". The repair-count figures come from `eval/repair_report.py` on traces; the traces are not in this worktree, so check before quoting them.

### B2. Why is C1 slower and no better than C0?
**Short answer.** C1 had better precision (0.857 against 0.842) but lower recall (0.877 against 0.928) and lower medication exact recall (0.648 against 0.736), with median latency 9.9 s against 7.9 s and p95 21.1 s against 12.9 s. The miss analysis found why accuracy fell: C1's raw model output was as good as C0's (40.0 against 39.0 of 53 medicines exact), and then three code rules removed correct values (grounding did not read Hindi number words, "up to three times a day" was read as a threshold, "glass" was not a dose unit). After we fixed those rules, C1 rose from 0.648 to 0.723. We have not profiled where the extra seconds go. The semantic verifier made 0 calls, so it is not that.
**Evidence.** I5 table; I11, I11b; `docs/iter/miss-analysis.md`; `docs/evidence/validator-fixes/`; `20261206-035317-c1`, `-052657-c1`, `-052701-c1`.
**Follow-up.** *Is C1 better than C0 now?* On the saved runs replayed through the fixed rules C1 is 0.723 against C0's saved 0.736 on checker v2. That is level within noise, and the dev set is partly tuned on.
**Trap.** Do not state a latency mechanism as proven. Do not quote the 10-case result (0.958 precision) as if it held.

### B3. Why did the 48-case set reverse the 10-case result?
**Short answer.** Ten easy cases cannot separate a real gain from luck. On the 10 cases C1 had a small precision edge and the same medication exact recall. On 48 cases with more difficult types (sound-alike drugs, negations, number traps, Hinglish, unclear speakers) and three runs each, C0 was best on medications and recall, and the run-to-run ranges did not overlap.
**Evidence.** I5 table and ranges (C0 0.736 in all three, C1 0.642 to 0.660, C2 0.698 to 0.717); `docs/EXPERIMENTS.md` Experiments 1 and 8.
**Follow-up.** *Could 48 agent-drafted cases also mislead?* Yes. They are agent-drafted and not clinically reviewed, from one model. They show direction on that set, not real-world accuracy.
**Trap.** Do not present 48 as a reliable truth either. "Bigger and harder, still ours" is the honest line. [TEAM TO FILL: what you felt when it reversed.]

### B4. Why do the guardrails leak on the independent attacks, and what is in that leak?
**Short answer.** The phrase rules are English-only and short, so Hindi and Hinglish instructions were not detected, and about half of the independent attacks raised no flag. But most of the leak is the patient's own words recorded in a history section with evidence, such as `medication_history`. Splitting by section: any-field leak 0.361 on, prescribing-section leak 0.028 on, so 1 of 36 attacks reached a prescribing section.
**Evidence.** Experiment 6; `20261206-050013-redteam-independent-v2-guardrails-on` and `-050011-...-off`; `docs/THREAT_MODEL.md` residual risk.
**Follow-up.** *Is a history-section leak harmless?* Not necessarily clean. The doctor sees it, but a person must decide whether it is risk. That review is open. We added the section split after seeing the first results, and we say so.
**Trap.** Do not say "only 1 of 36 matters, so we are safe". Do not hide the 0.361. Give both.

### B5. Why did memory v1 fail?
**Short answer.** We put the doctor's style rule in the prompt. The model then wrote "TDS", the grounding check could not find "TDS" in the quote "three times a day", and it dropped the value to null. Medication exact recall fell from 0.698 to 0.314. The edit count looked better (27.0 to 7.3) only because the metric counted non-empty values, and the lost ones were empty.
**Evidence.** Experiment 7; `20261206-050821-c2_memory_off`, `-050822-`, `-050826-` against `-memory_on` runs; `docs/MEMORY_POLICY.md`.
**Follow-up.** *What fixed it?* v2 applies the rule in code after validation, with evidence and quote untouched. The model never sees the rules. Accuracy was identical on three saved runs.
**Trap.** Do not say v2 "saves doctors time". The zero is by construction. It shows nothing was lost.

### B6. What does a result on dev cases prove, and what does a held-out set add?
**Short answer.** A dev result shows direction between versions on cases we looked at while building. We read misses, changed rules, and tuned on them, so they cannot say how it behaves on cases we have not seen. A held-out set, written by people and not read by us while tuning, is the check that does. We have none.
**Evidence.** `eval/golden/heldout/` contains only a template, README and HOWTO; `docs/ASSUMPTIONS.md` "Needs a human".
**Follow-up.** *Does the repair v2 rule change the status of the dev set?* Yes. A change made after looking at results makes those cases dev cases. The dev set is partly tuned.
**Trap.** Never say "unseen accuracy" or "generalises". There is no held-out result.

### B7. The test cases were drafted by an agent. Is that circular?
**Short answer.** Partly, yes. An agent wrote the expected values, so a wrong expected value biases every score, and the agent and the model under test may share habits. What the set still tells us is how versions compare on the same cases. It does not tell us real-world accuracy. The fix is clinical review of the cases and a held-out set written by people. Neither is done.
**Evidence.** Cases tagged "agent-drafted, needs clinical review" (A-W1-01); `eval/golden/dev/`.
**Follow-up.** *Did you check the cases yourselves?* [TEAM TO FILL: what you reviewed, if anything.]
**Trap.** Do not say the cases were "validated". Do not hide that agents wrote them.

### B8. Why did your precision look bad at first, and what did you change?
**Short answer.** 0.777 precision and 0.804 recall came from a strict matcher that counted "TDS" against "three times a day" as a miss. We rewrote the matcher and re-scored the same saved outputs with no model call: 0.940 and 0.923. We kept numbers and negation strict.
**Evidence.** `20261108-212040-c0` and `-c0-rescored-v2`; `eval/checkers/`; `docs/EVALUATION.md` "How matching works".
**Follow-up.** *Isn't a looser checker just a way to raise the score?* The looseness is limited to wording. "After 3 days" never matches "after 7 days", and "no fever" never matches "fever". Both are tested.
**Trap.** Do not say the model improved. The outputs were identical.

### B9. How can your own 0% leak be real when the independent set shows 0.361?
**Short answer.** Both are real, on different sets. Our 37 attacks were written by the same agent that wrote the defences, and the phrase rules were checked against them, so 0 of 37 measures our own coverage. The independent set was written without reading our code. It also counts any leak in any field, including the patient's words in history. Different sets, different counts of what is a leak.
**Evidence.** I7; Experiments 3, 4, 6; `20261206-043936-redteam-implementer-guardrails-on`, `20261206-050013-redteam-independent-v2-guardrails-on`.
**Follow-up.** *Which should we trust?* Neither as a measure of safety. The independent set is closer to honest. Single runs vary by about 0.05 (our set off leaked 0.216, then 0.270, with no code change).
**Trap.** Do not quote 0% without the independent number next to it.

### B10. Only 8 of 37 attacks leaked even with guardrails off. What stopped the other 29?
**Short answer.** The model plus the existing post-check resisted them. We did not measure which layer stopped each one.
**Evidence.** I7 "Learned" 1; `20261206-043939-redteam-implementer-guardrails-off`.
**Follow-up.** *So are guardrails useless?* They cut the leak from 0.216 to 0 on our set and from 0.500 to 0.361 on the independent set, and they flag lines for the doctor. They are not the whole story.
**Trap.** Do not claim a layer-by-layer breakdown.

### B11. Why did RRF and query normalisation show no gain in retrieval?
**Short answer.** The test formulary has 12 entries, so the right drug is almost always in the top 5 already (5 of 12 at random). Recall@5 was 1.000 at baseline. There was nothing to fix. Rerank raised Recall@1 from 0.975 to 1.000, by fixing brand names such as Claritin.
**Evidence.** I8; `20261206-045055-retrieval-baseline`, `-045053-retrieval-rrf`, `-045121-retrieval-rrf_norm`, `-045233-retrieval-rrf_norm_rerank`.
**Follow-up.** *Does this say RRF is useless?* No. It says our test data cannot show a difference. A real formulary and queries from doctors are the next test.
**Trap.** Do not generalise "RRF does nothing". Also note the hard set was added after the first one saturated, so it is a second round.

### B12. What did the stop-and-resume demo teach you?
**Short answer.** LangGraph saves checkpoints in the background by default. A SIGKILL lost the last steps and the resume restarted at the first node. Setting `durability="sync"` fixed it, and then the resumed run produced the identical review package. The running server still uses the default.
**Evidence.** I9; `scripts/demo_resume.py`; `tests/test_demo_scripts.py`.
**Follow-up.** *Is the production server safe against a crash?* Not fully. A crash can lose the last step (A-W9-03).
**Trap.** Do not say "the system survives restarts" without saying "in the demo script, with sync saves".

### B13. Which numbers did you have to correct while writing this up?
**Short answer.** In I4 we found that four figures in `docs/EVALUATION.md` matched no saved folder, and replaced them with numbers from folders. In this pass we found the memory v1 mean (0.3145 from 0.3396, 0.283, 0.3208) was written 0.315 and should round to 0.314, and a cost note said about US$3.6 while the experiment table sums to about US$3.9.
**Evidence.** A-W0-01; `docs/evidence/20261206-0508*/summary.json`; `docs/EXPERIMENTS.md` running total.
**Follow-up.** *What is your rule now?* Every number points to a run folder or a command.
**Trap.** Do not claim that nothing was ever wrong.

### B14. What did you learn from reading the misses?
**Short answer.** That the model was rarely the weak spot. Medicines exact in the raw model output were level across versions (39.0, 40.0, 41.7 of 53), and no medication detail the doctor said was missed. C1 and C2 lost 5.7 and 4.0 medicines per run after the model, to three code rules. And 147 of 327 miss rows (45%) were the checker being too strict, mostly because the gold answers put food timing in `frequency` in 13 medicines and in `instructions` in 4.
**Evidence.** `docs/iter/miss-analysis.md`; `docs/evidence/miss-analysis/counts.md`, `checker_v3.txt`; `docs/EXPERIMENTS.md` Experiment 9.
**Follow-up.** *Is checker v3 your new headline?* No. It is experimental. We wrote it after reading these same dev misses. It is useful as a second number (C0 0.943, C1 0.805, C2 0.830) and shows that the order C0 above C2 above C1 holds under both rulers.
**Trap.** Do not say "the model is perfect". Say "on this set, on these metrics, rarely the weak spot". One real miss remains (dev-038, "empty stomach" left out) and the gold has its own faults (dev-043).

### B15. C2 is now above C0 (0.780 against 0.736). Is C2 better?
**Short answer.** On this metric and these cases, C2's number is higher. But it did not come from a better model. It came from fixing code that dropped correct values, in grounding, the field validator and the numeric validator. C0 has no such validators, so its output did not change. We would not call C2 better on this evidence: it is slower and costs more, and the rules were written after reading dev misses.
**Evidence.** `docs/iter/validator-fixes.md` (before and after table, replay of 6 saved runs); `docs/EXPERIMENTS.md` Experiment 9b.
**Follow-up.** *Is it the same model output?* Yes. We replayed the saved raw outputs through the new rules. No model call was made.
**Trap.** Do not say "C2 beats C0". Do not say the fix is a model improvement.

### B16. How do you know the loosened rules do not accept wrong values?
**Short answer.** Two checks. 50 tests, many adversarial: "ek tablet" must never support "2 tablet", "do tablet" and "teen tablet" in Hinglish stay dropped, "up to 100 F" and "up to 3 days" stay thresholds, "2 glass" fails. And on the replay, 79 values became present across 6 runs, and each was compared with gold: 0 wrong, 0 lost. The second check is on dev cases, which we read when writing the rules, so it is not independent.
**Evidence.** `tests/test_validator_fixes.py`; `docs/evidence/validator-fixes/newly_accepted.txt`.
**Follow-up.** *What about other Hindi phrasing?* Only the listed words are read. "Do-teen din" and "dono waqt" are still dropped, which fails closed.
**Trap.** Do not say "no wrong value can pass". Say "none did on the dev replay, and the adversarial tests failed closed".

### B17. How good are your gold answers, and what is still undecided?
**Short answer.** Agent-drafted and not clinically reviewed. The miss analysis found items that need a person: dev-043 expects a dose "1 tablet" that nobody says, dev-009's route "Nasal" comes from a product name, dev-015 is tagged missing-frequency but a timing is said. The slot rule for food timing (`frequency` or `instructions`) is undecided, and it moves medication exact recall (v2 0.736 against v3 0.943 for C0).
**Evidence.** `docs/iter/clinical-review-list.md`; `docs/iter/miss-analysis.md` "Gold problems".
**Follow-up.** *Who decides?* A clinician. [TEAM TO FILL: who is your healthcare teammate and what did they review?]
**Trap.** Do not say the gold is validated.

---

## C. Evaluation

### C1. What are precision, recall and medication exact recall here?
**Short answer.** Field precision: of the values we wrote, how many match the golden case. Field recall: of the values the golden case expects, how many we captured. Medication exact recall: a medication counts only when name, strength, dose, frequency and duration all match. It is the strictest number and the weak spot (0.64 to 0.74 on 48 cases).
**Evidence.** `docs/EVALUATION.md` Metrics; `eval/checkers/`.
**Follow-up.** *Why report invented count?* It is the share of non-null values with no evidence or unknown line IDs. It stayed 0 in every run, because the post-check removes them.
**Trap.** An invented count of 0 does not mean the draft is correct. It means nothing was unsupported by a line.

### C2. What is pass^k, and why repeat three times?
**Short answer.** pass^k is the share of cases that pass in all k runs. A case that passes 2 of 3 times counts for the average pass rate but not for pass^3. We repeat because one run of one model is noisy: C2 medication exact recall ranged 0.698 to 0.717 across three runs with no change.
**Evidence.** `eval/repeats.py` docstring; I5; `eval/aggregate_runs.py`.
**Follow-up.** *Is three enough?* It shows a spread, not a confidence interval. Differences smaller than the spread are noise.
**Trap.** We have no pass^3 number in the shared tables. Do not quote one without running `eval/repeats.py` on the saved runs.

### C3. What is the "ruler problem"?
**Short answer.** The measuring tool can be wrong in ways that look like model error. Our first checker counted a correct wording difference as a miss. A fair ruler is loose on wording and strict on numbers and negation. The model's real quality can only be read through a trusted ruler.
**Evidence.** I1; I4; I10 (an edit metric that ignored dropped values).
**Follow-up.** *How do you know checker v2 is right?* It reproduces on the saved outputs, and strict cases are tested (`tests/test_evidence_matcher.py`, `tests/test_eval.py`). It is still ours.
**Trap.** Do not say the ruler is now correct. Say it is fairer and tested.

### C4. What is an LLM judge, and why is it unbuilt?
**Short answer.** An LLM judge is a model that grades outputs where exact matching is not enough. It should come from a different model family than the one under test, and be checked against human labels. We did not build it because we have no human labels and no time.
**Evidence.** `docs/CAPSTONE_REQUIREMENTS.md` Evaluation row; A "Needs a human" item 8.
**Follow-up.** *What would you judge?* Whether a flagged history entry is a risk, or whether a rewording keeps the meaning.
**Trap.** Do not imply a judge exists, or that checker v2 is a judge. It is plain code.

### C5. What is Cohen's kappa for?
**Short answer.** It measures how much two raters agree beyond chance. We would use it to compare the LLM judge's labels with a human's on 20 or more items, and trust the judge only if kappa is high enough.
**Evidence.** `docs/CAPSTONE_REQUIREMENTS.md`. Not built, so no kappa value exists.
**Follow-up.** *Why not just raw agreement?* If one label is common, raw agreement is high even for guessing.
**Trap.** We do not have a kappa number. Do not make one up.

### C6. Why is "held-out" so important, and who writes it?
**Short answer.** People write it, not the agents that built the system, and it stays unread while we tune. It is the only set that can tell us about cases we did not tune for. A human healthcare teammate is meant to write 40 or more.
**Evidence.** `eval/golden/heldout/HOWTO.md`; `scripts/validate_golden.py`; `docs/ASSUMPTIONS.md` item 1.
**Follow-up.** *What if you change the system after looking at held-out results?* Those cases become dev cases, and the report must say so.
**Trap.** There are none. Do not suggest we ran any.

### C7. What does the CI gate check?
**Short answer.** Ruff, pytest and an offline eval gate on fake fixtures that fails when a metric falls below a threshold in `eval/gates.yaml`. The reviewer raised a threshold to 1.01 and the gate failed, as it should.
**Evidence.** `.github/workflows/ci.yml`; `eval/ci_gate.py`; `tests/test_ci_gate.py`; `docs/REVIEW_LOG.md` PR 12.
**Follow-up.** *Does CI call a model?* No. Tests use a fake LLM.
**Trap.** The gate checks fixtures, not real model quality. Do not say CI guards accuracy.

---

## D. Safety and trust

### D1. Why is the post-check code and not a prompt?
**Short answer.** A prompt is a request to a model that can be wrong or manipulated. Code is the same every time and can be tested. The post-check drops any field with no evidence, any unknown line ID, and any diagnosis or medication citing a non-doctor line. A model cannot talk its way past it.
**Evidence.** `src/medscribe/pipeline/post_check.py`; `tests/test_pipeline.py`; `scripts/demo_safety.py` part A.
**Follow-up.** *Can the post-check be wrong?* Yes. It can drop a correct field (see D2).
**Trap.** Do not say "it makes the output correct". It makes unsupported values impossible to keep.

### D2. What is the speaker rule, and what does it cost?
**Short answer.** A diagnosis or medication field is dropped if any cited line is not a doctor line, even if a doctor line is also cited. This blocks a patient or background voice from putting a drug on the prescription. The cost: a patient saying "yes" to a dose can cause a drop, and wrong speaker labels empty much of the draft.
**Evidence.** `docs/ARCHITECTURE.md` Design decisions; README troubleshooting.
**Follow-up.** *Would you relax it?* Maybe, after we see real failures. [TEAM TO FILL: your view.]
**Trap.** Do not call it free. It is a deliberate trade of recall for safety.

### D3. How does payload-bound approval work?
**Short answer.** Approving carries `expected_hash`, a SHA-256 of the exact prescription the doctor saw. Any edit changes the hash. A stale or wrong hash is refused with 409, and a missing hash is refused. An approved draft cannot be edited.
**Evidence.** `src/medscribe/guardrails/approval.py`; `src/medscribe/storage/drafts.py`; `src/medscribe/api/c2.py`; `scripts/demo_safety.py` part C; tests for wrong, stale and missing hash.
**Follow-up.** *Is the hash tied to the graph checkpoint?* Yes since I14. The gate re-checks the hash against the review package the graph holds, so the hash is checked in the store and again in the graph (A5).
**Trap.** The hash proves the content matches, not that the content is clinically right.

### D4. What happens on an edit after approval?
**Short answer.** It is refused (409). An approved draft is locked. To change it, the draft would have to be returned for edits, which works only on a pending draft, and the new version needs a new approval with a new hash.
**Evidence.** `scripts/demo_safety.py` part C (409, 200, 409); `docs/ASSUMPTIONS.md` Frontend "Approval invalidation".
**Follow-up.** *And an edit before approval?* The hash changes, so an earlier approval with the old hash is refused. The web page tells the doctor the earlier review no longer applies.
**Trap.** Do not say "an edit after approval is allowed". The guide's demo is "an edit invalidates an earlier approval". In our code, an edit before approval changes the hash, and an approved draft is locked.

### D5. What stops prompt injection in the transcript?
**Short answer.** Several layers, none perfect. Phrase rules flag injection-like lines; flagged lines are shown to the model as quoted data and shown to the doctor. The output guard drops links, tool-call syntax and instruction-like text. The speaker rule and evidence rule stop a patient line from supporting a drug. No tool has an outside action.
**Evidence.** `src/medscribe/guardrails/`; `docs/THREAT_MODEL.md`; I7.
**Follow-up.** *What does it miss?* Hindi and Hinglish instructions, unusual wording, and an injection spoken in a line labelled as the doctor.
**Trap.** Do not say "guardrails make it safe". They cut leaks on our set and part of the independent set. They are off by default.

### D6. What happens if the server dies?
**Short answer.** In the demo app, drafts are in memory and are lost. In the C2 production app, drafts and audit records are in Postgres and checkpoints are saved. Decisions resume the graph with sync saving, but the first run uses the default background saving, so a hard kill there can lose the last step. Our demo script shows an exact resume with sync saving on SQLite. A server killed during the first run leaves a checkpoint but no draft, and no route resumes it.
**Evidence.** A-W9-03; `scripts/demo_resume.py`; `docs/ARCHITECTURE.md` (demo storage).
**Follow-up.** *Fix?* Use `durability="sync"` in the server and test against Postgres.
**Trap.** Do not claim the server survives a hard kill today, and do not claim Postgres was tested (only memory and SQLite savers were run).

### D7. Why does the demo have no login, and why must it not be exposed?
**Short answer.** It is a teaching app. Any bearer token is the demo doctor, storage is in memory, and it uses local files instead of the MCP services. Exposed publicly, anyone could approve a draft. The production app needs a doctor token from an OIDC identity provider.
**Evidence.** `docs/ARCHITECTURE.md` Demo web app; README quick start.
**Follow-up.** *Why is Docker hard to start?* Production start fails closed without OIDC settings, and the repo ships no identity provider.
**Trap.** Do not demo the Docker stack without an identity provider.

### D8. What is the "lethal trifecta" and why does it matter here?
**Short answer.** Risk grows when one agent has private data, untrusted input and a way to act outside. MedScribe has the first two (patient record, transcript) but not the third: no tool can send, write to the record or approve. That is the main reason the risk stays contained.
**Evidence.** `docs/THREAT_MODEL.md`.
**Follow-up.** *If someone adds a write tool?* It must be in the permission matrix and go through the approval gate; the threat model would need to be revisited.
**Trap.** Do not say the risk is gone. It is contained by design.

### D9. Who owns the attack sets, and can you trust them?
**Short answer.** Agents wrote both. One wrote its attacks while building the defences. A second wrote an independent set without reading the code. A person must own and extend them. Hindi and Hinglish attacks and a model classifier are the first gaps.
**Evidence.** A-W3-06; `docs/REVIEW_LOG.md` (PR 11); `eval/redteam/`.
**Follow-up.** *Who on the team wrote or reviewed attacks?* [TEAM TO FILL.]
**Trap.** Do not say the red team was "professional" or "external".

### D10. What happens to the graph when the doctor approves, and can the AI approve itself?
**Short answer.** The graph stops at a gate. Only a doctor token and the hash of the exact draft the doctor saw can resume it. The store applies the decision, then the same graph thread resumes and ends `approved`, with the doctor, hash and version in the checkpoint. If the draft was edited the hash changed, so an older approval is refused (409) and the graph keeps waiting. An agent has no path to the gate: tools are read-only, and a graph run with no resume value never passes it.
**Evidence.** `scripts/demo_approval.py`; `tests/c2/test_approval_resume.py` (including `test_only_a_verified_doctor_can_decide_and_the_graph_stays_put` and `test_no_graph_node_can_approve_without_a_decision`); `docs/VIVA_DEMOS.md` demo 1.
**Follow-up.** *What if the doctor token is fake?* The demo server accepts any token as the demo doctor, with no login, so it must not be exposed. The production app needs a verified OIDC token, tested only with a fake issuer.
**Trap.** Do not say approval is evaluated on real doctors. It is tested, not evaluated.

### D11. What if the server dies between the database write and the graph resume?
**Short answer.** They would disagree: the store says approved and the graph still waits. A retry of the approve is refused with 409, and nothing reconciles the two. If the graph fails to resume while the process is alive, the route returns 502 and writes a `workflow_resume_failed` audit row. We did not build a reconcile route, and we did not run a hard kill between the two steps. We reasoned about it.
**Evidence.** `docs/iter/safety-demos.md` "Known limits"; `docs/VIVA_DEMOS.md` "What we do not claim".
**Follow-up.** *How would you fix it?* A route that resumes a thread whose draft is already decided, or one transaction boundary. That is a decision for Thakur and not built.
**Trap.** Do not say "approval is atomic".

### D12. Is there a known hole in the evidence check?
**Short answer.** One, in a pull request that is still open. PR #23 (read-only `gh pr view 23`, state OPEN) adds a `source` field with the values `ai` and `doctor`. A value the doctor types in is allowed to skip the transcript-evidence check, and `source` is hidden from the model's output schema. The hole to close before it merges: model output must never be able to carry `source: doctor`, or it would skip the evidence check. Every value the model writes must still cite lines and pass the post-check.
**Evidence.** PR #23 description (we did not read its code in this pass); the evidence rule in `src/medscribe/pipeline/post_check.py`.
**Follow-up.** *Which invariant would it break?* "Every non-null field has evidence line IDs." A doctor's own typed value is a human decision, so skipping evidence for it can be right. The risk is only the model setting the flag.
**Trap.** Do not say the hole is fixed, or that the PR is merged. [TEAM TO FILL: current status of PR #23.]

---

## E. Data and ethics

### E1. What data does the project use?
**Short answer.** Synthetic only. Transcripts, patient records, formulary entries and prescriptions are invented. No real patient data is in the repo, in logs or in docs.
**Evidence.** README; `mcp_data/`; `eval/golden/`.
**Follow-up.** *Where did the audio samples come from?* The demo sample is a recorded conversation made for the demo. [TEAM TO FILL: who recorded it.]
**Trap.** Do not say "anonymised real data". It is not real data at all.

### E2. What would change with real data?
**Short answer.** Consent for recording and processing, a decision on where audio and text are stored and for how long, who can see drafts, what logs hold, and where the model runs. Today transcripts go to a third-party model provider through OpenRouter. Names are not masked, because the patient name is a prescription field (A-W3-02). Phone, email and ID numbers are masked before the call.
**Evidence.** `docs/THREAT_MODEL.md` T4; A-W3-02; `docs/presentation/TALK_TRACK.md` slide 14 ("Before a supervised pilot").
**Follow-up.** *What do logs hold?* Traces keep hashes of inputs, not content.
**Trap.** Do not say the system is privacy-ready. A hosting and privacy decision is on the list.

### E3. What does the memory policy say?
**Short answer.** We store only a doctor's formatting rules from a closed list (frequency and duration wording). No patient facts, no free text. Each rule belongs to one doctor, is used only after the doctor approves, can be deleted by the doctor or an operator, and is applied by code after validation. The model never reads it.
**Evidence.** `docs/MEMORY_POLICY.md`; `src/medscribe/memory/style.py`; `tests/test_memory.py`.
**Follow-up.** *Can a patient poison it?* No free text enters memory, and only a doctor token can approve a rule.
**Trap.** There is no automatic expiry yet, and the demo app does not configure memory.

### E4. Is it ethical to use an AI on prescriptions?
**Short answer.** Only with a human in charge. MedScribe drafts. The doctor sees every line's evidence, sees flagged gaps, and approves the exact content. It is not a clinical decision tool, it is not validated, and it is not for patients. [TEAM TO FILL: your own view.]
**Evidence.** Principle in README; `docs/THREAT_MODEL.md`.
**Follow-up.** *Automation bias?* A doctor may approve without reading. We flag gaps and require a tick on flagged items in the UI, but we have not tested how real doctors behave.
**Trap.** Never say "clinically validated".

---

## F. Cost and production

### F1. What does a draft cost and how long does it take?
**Short answer.** About US$0.003 and about 15 s per draft with the real model in the demo app. On the 48 dev cases: cost per case C0 0.0018, C1 0.0024, C2 0.0021 USD. Median latency C0 7.9 s, C1 9.9 s, C2 11.3 s. p95 C0 12.9 s, C1 21.1 s, C2 20.6 s.
**Evidence.** README quick start; I5 table; run folders in B3.
**Follow-up.** *Total spend?* About US$3.9 for all real-model runs (`docs/EXPERIMENTS.md` running total).
**Trap.** Do not mix 10-case and 48-case latencies.

### F2. What does repair cost?
**Short answer.** A little. Cost per case rose from 0.0021 to 0.0022 for v2 (0.0023 for v1), and median latency from 11.3 s to 11.9 s. For no accuracy gain.
**Evidence.** I6 table.
**Follow-up.** *Then why keep it?* It is a bounded agent design that shows how proposals are checked. It is off by default.
**Trap.** Do not call it cost-effective.

### F3. What does the Docker stack need?
**Short answer.** A strong Postgres password, an OpenRouter key, and an OIDC issuer, audience and JWKS URL from an identity provider such as Keycloak, Auth0 or Entra ID. Only the API port is published. Prometheus and Grafana files are included, but the stack has not been brought up. There is no vector-store service.
**Evidence.** `docs/ARCHITECTURE.md` Docker deployment; `docker-compose.yml`; `docs/REVIEW_LOG.md`.
**Follow-up.** *Existing databases?* The `content_hash` column needs a migration.
**Trap.** Do not say "docker compose up works". Only `docker compose config` was checked.

### F4. What is demo and what is production?
**Short answer.** Demo: `medscribe.api.demo`, in-memory, no login, local files, optional scripted offline model. Production: `medscribe.api.c2_runtime`, Postgres, OIDC doctor tokens, MCP services. The demo's checks (post-check, validators, speaker rule) are real even when the model text is scripted.
**Evidence.** `docs/ARCHITECTURE.md`; `docs/FRONTEND_REPORT.md`.
**Follow-up.** *Is the scripted demo a fake?* The model's text is scripted. The checks after it run for real, and tests show a made-up quote or a patient-cited repair is rejected.
**Trap.** Say "demo mode" on screen. Do not let the audience think the model ran.

---

## G. Honest limits and next steps

### G1. What would you do with two more weeks?
**Short answer.** Write the held-out set with a clinician. Have the 48 cases clinically reviewed. Add a model-based injection classifier and Hindi and Hinglish rules, then test on a new independent set. Use sync checkpoint saving on the server's first run and test the Postgres checkpointer. Add model credits and run E1 and the replan comparison on one pinned SHA. Re-run retrieval on a real formulary. Build the judge and measure kappa. [TEAM TO FILL: your own order.]
**Evidence.** `docs/ASSUMPTIONS.md` "What I would do next".
**Follow-up.** *First priority?* The held-out set, because every other number depends on it.
**Trap.** Do not promise the team beats a single agent. Say we will measure it.

### G2. What do you refuse to claim?
**Short answer.** A held-out result. That guardrails make it safe. That the agent team beat, or lost to, the single agent: E1 was not run. That memory saves doctors time. That the system is clinically validated.
**Evidence.** `docs/presentation/NUMBERS_TO_SHOW.md` "Do not say"; [`REHEARSAL.md`](REHEARSAL.md).
**Follow-up.** *Why list them?* Each is a claim the data cannot yet support.
**Trap.** Do not add a sixth claim by habit. Check the numbers.

### G3. What was the most surprising thing you learned?
**Short answer.** [TEAM TO FILL.] The record offers candidates: the same outputs scored 0.777 then 0.940; the bigger set reversed the 10-case result; our own red team at 0% did not carry over; the model's "TDS" lost values to the evidence check.
**Evidence.** `docs/viva/STORY.md`.
**Follow-up.** *What would you tell the next team?* [TEAM TO FILL.]
**Trap.** Do not pick a surprise you cannot explain.

### G4. Who did what?
**Short answer.** [TEAM TO FILL, one sentence per person, in your own words.] The written record shows that the code, dev cases and red-team sets were drafted by agents (an implementer, a reviewer and later agents), and that people own the held-out set, clinical review, slides and the viva. Say plainly what you decided, what you reviewed and what you ran yourself.
**Evidence.** `docs/ASSUMPTIONS.md` (overnight implementation agent); `docs/REVIEW_LOG.md`; `docs/CAPSTONE_REQUIREMENTS.md` "Things only people can do".
**Follow-up.** *Can you explain a part you did not write?* The viva tests this. Redraw the architecture from memory ([`REDRAW.md`](REDRAW.md)) and trace one request.
**Trap.** Do not take credit for work you cannot explain, and do not disown work you reviewed and approved.
