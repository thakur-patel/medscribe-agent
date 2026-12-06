# Viva question bank (PASS 1)

Questions a professor is likely to ask, drawn from what happened while building. Each has a **short answer** (about 30 seconds, said aloud, "we"), the **evidence** that backs it, a **likely follow-up** with its answer, and **the trap**: the overclaim or dodge to avoid.

Rules for every answer:
- All data is synthetic. The 48 dev cases were drafted by an agent and are not clinically reviewed. We have no held-out result. Say "on our synthetic, agent-drafted dev cases".
- Numbers are in [`docs/presentation/NUMBERS_TO_SHOW.md`](../presentation/NUMBERS_TO_SHOW.md). Run folders are `eval/results/<run>`, with copies of `summary.json` in `docs/evidence/<run>/`.
- If you do not know, say so, and say where you would look. That is a good answer.
- `[TEAM TO FILL]` marks where your own role or experience belongs. Do not leave it blank in the viva.
- PASS 1 status: the supervisor-and-specialists team, the plan object and the replan are **not built on this branch**. They are in progress elsewhere. Answers about them (group A, items 12 to 14) say what exists today. PASS 2 will update them from the saved results.

Groups: **A** agent architecture (14), **B** hard questions from our own experience (13), **C** evaluation (7), **D** safety and trust (9), **E** data and ethics (4), **F** cost and production (4), **G** honest limits and next steps (4). Total 55.

---

## A. Agent architecture

### A1. Why did you build a fixed workflow before an agent?
**Short answer.** We needed a number before we could improve anything, and a fixed path is the easiest thing to measure and explain. C0 is one model call plus a code post-check. It gave us the baseline that every later change is compared with. A fixed path also has no tool choices that can go wrong while we are still learning where the errors are.
**Evidence.** `docs/ITERATIONS.md` I0; `src/medscribe/pipeline/` (C0 is frozen); `20261108-212040-c0`.
**Follow-up.** *Did the workflow turn out good enough?* On the 48 dev cases C0 had the best medication exact recall (0.736) and recall (0.928) of C0, C1, C2. More structure did not help accuracy.
**Trap.** Do not say "we started simple because agents are risky" as if it were a plan. The record says we needed a baseline. Do not say the fixed workflow "beats agents": we have not built or measured a single agent or a team (PASS 1).

### A2. What is the difference between a workflow, an agent and a team?
**Short answer.** In a workflow, our code fixes the path and the model fills in content. In an agent, the model chooses what to do next, for example which tool to call. In a team, a supervisor hands tasks to specialist agents, each with its own tools and a typed hand-off. MedScribe today is a workflow with one bounded agent step (repair). The team is not built in this pass.
**Evidence.** `src/medscribe/agents/graph.py` (the graph has fixed edges); `docs/ITERATIONS.md` I3 ("a workflow, not yet an agent"); `docs/CAPSTONE_REQUIREMENTS.md` Multi-agent row.
**Follow-up.** *Is the repair step really an agent?* Weakly. The model proposes a value. But code decides whether repair runs (a regex finds a hint in nearby doctor lines), which fields it may touch (a closed list of five), and whether the proposal is accepted. The model chooses no tool and no next step. We call it a bounded agent because its freedom is small and written in code.
**Trap.** Do not call the whole graph "multi-agent". The names `history_agent` and `medication_agent` in the code are plain functions that call a read-only tool. ARCHITECTURE.md uses the word "supervisor" for the graph, and the graph is deterministic. Say so.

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
**Short answer.** `interrupt()` pauses the graph at the approval gate and waits for a human decision. The checkpointer saves the graph state after each step, so a paused or killed run can continue later from the same state. In production the checkpointer is Postgres. The demo script uses SQLite so it needs no Docker.
**Evidence.** `graph.py` `approval_gate`; `scripts/demo_resume.py`; `tests/test_demo_scripts.py`; I9.
**Follow-up.** *Does the approve button resume the interrupt?* No. The approve route checks the hash and writes the database and audit log. It does not call the graph, so the graph checkpoint and the database approval are not linked (A-W3-04). That is a stated gap.
**Trap.** Do not say "the approval resumes the graph". It does not. Do not say resume is bulletproof: see D6 and B12.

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
**Short answer.** ReAct is a loop where a model reasons, acts with a tool, observes the result, and reasons again. It does not appear in MedScribe today. The nearest thing is the repair step: it proposes, code observes and accepts or reverts, and it may try a second time. That is a propose-and-check loop, not a model choosing tools. A plan-and-replan design with ReAct specialists is the next piece, and it is not built in this pass.
**Evidence.** No ReAct code in `src/` (searched). `docs/ASSUMPTIONS.md` A-W2-01 (the tool-choice step was cut).
**Follow-up.** *Why not add ReAct?* We cut it for time, and the repair result (I6) gave no accuracy gain to build on.
**Trap.** Do not claim ReAct to match the syllabus. If asked, say what we have and what we do not.

### A9. What is a plan object, and what is a replan?
**Short answer.** A plan object is a written, typed plan the user can see before work starts, for example which checks will run. A replan is a revision of that plan when a tool result contradicts it. MedScribe has neither on this branch. The first version of a plan object (`ReviewPlan`) was cut for time (A-W2-01).
**Evidence.** `docs/CAPSTONE_REQUIREMENTS.md` Planning row: "Not done"; `docs/ITERATIONS.md` Not built table.
**Follow-up.** *What would a replan do for a prescription?* [TEAM TO FILL after PASS 2.] An example the record supports: if the rules check finds a conflict with the patient record, the plan would add a step to look again at that medication.
**Trap.** Do not call the `repair` loop a replan. It runs when a field is empty, not when a tool contradicts a plan.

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

### A12. Do you have a multi-agent team? What did the team do better than one agent?
**Short answer.** Not on this branch. The guide's experiment E1 (workflow against one agent against a team, same model, tools and budget) is not done in PASS 1. The supervisor and specialists are being built on another branch. We will not claim a result before it is measured.
**Evidence.** `docs/CAPSTONE_REQUIREMENTS.md` Multi-agent row and E1 row.
**Follow-up.** *How will you judge it?* On the same 48 dev cases, same model, same tools and budget, reporting medication exact recall, invented count, cost per case, p95 latency and errors. [PASS 2: fill from the agent-team note, `docs/iter/agent-team.md`, once it is merged; it does not exist on this branch.]
**Trap.** Never say "the team beat the single agent" unless PASS 2 numbers show it. Also say that the repo's C0, C1, C2 names differ from the guide's.

### A13. How do specialists hand work to each other?
**Short answer.** [PASS 2.] Today, nodes pass typed state: `C2State` holds the transcript, the prescription, the candidates, the findings and the review package. Typed hand-off messages between specialist agents are part of the unbuilt team.
**Evidence.** `src/medscribe/agents/state.py`.
**Follow-up.** *Why typed?* A typed contract means a bad message fails loudly instead of being silently misread.
**Trap.** Do not describe a hand-off protocol that is not in the code.

### A14. What stops one agent from approving a draft?
**Short answer.** No code path lets any agent approve. The approve route needs a doctor token with the doctor role and the hash of the exact draft. Tools are read-only. The post-check and output guard can only remove or flag.
**Evidence.** `docs/THREAT_MODEL.md` T6; `src/medscribe/api/c2.py`; `tests/c2/test_api.py`.
**Follow-up.** *Has the doctor token check been run against a real identity provider?* No. Tests use a fake issuer (`tests/c2/test_auth.py`). Real OIDC was never run.
**Trap.** Do not say "OIDC verified". It is tested with a fake.

---

## B. Hard questions from our own experience

### B1. Why did the repair loop not help?
**Short answer.** Three reasons, all from the saved runs. v1 put strengths such as "500 mg" into the dose field, and the quote was real, so the evidence check passed on a wrong field. After a code rule fixed that, v2 matched the baseline (0.698 against 0.711) but no better. And only about 3 repairs were applied per run, so even a correct repair often did not make the whole medication match. The misses are mostly not "said but missed".
**Evidence.** I6 in `docs/ITERATIONS.md`; `20261206-040843-c2` (off), `20261206-040844-c2_repair` (v1), `20261206-042036-c2_repair` (v2), each with two more runs; `eval/repair_report.py`.
**Follow-up.** *Is v2 a fair test, since you tuned the rule on the dev set?* No, it is partly tuned. We say so. The honest claim is "no gain", and we kept the code off by default.
**Trap.** Do not say "repair works, it is just small". The mean of three is level with off. Also never say it "reduced errors". The repair-count figures come from `eval/repair_report.py` on traces; the traces are not in this worktree, so check before quoting them.

### B2. Why is C1 slower and no better than C0?
**Short answer.** On the 48 cases C1 has slightly better precision (0.857 against 0.842) but lower recall (0.877 against 0.928) and lower medication exact recall (0.648 against 0.736), with median latency 9.9 s against 7.9 s and p95 21.1 s against 12.9 s. Grounding checks each value against its quote and drops what it cannot confirm. That fits a precision-for-recall trade. We have not broken the drops down by cause, and we have not profiled where the extra seconds go. The semantic verifier made 0 calls, so that is not it.
**Evidence.** I5 table; `20261206-035317-c1`, `-052657-c1`, `-052701-c1`; A-W0-03.
**Follow-up.** *Then why keep C1?* C2 is built around the C1 entry point. We did not claim C1 was better, and we kept C0 frozen as the baseline.
**Trap.** Do not state a mechanism as proven. "Consistent with" is the honest wording. Do not quote the 10-case result (0.958 precision) as if it held.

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
**Follow-up.** *Is the hash tied to the graph checkpoint?* No (A5).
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
**Short answer.** In the demo app, drafts are in memory and are lost. In the C2 production app, drafts and audit records are in Postgres and checkpoints are saved, but the server uses the default background checkpoint saving, so the last step can be lost. Our demo script shows an exact resume with sync saving on SQLite.
**Evidence.** A-W9-03; `scripts/demo_resume.py`; `docs/ARCHITECTURE.md` (demo storage).
**Follow-up.** *Fix?* Use `durability="sync"` in the server and test against Postgres.
**Trap.** Do not claim the server survives a hard kill today.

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
**Short answer.** Write the held-out set with a clinician. Have the 48 cases clinically reviewed. Add a model-based injection classifier and Hindi and Hinglish rules, then test on a new independent set. Use sync checkpoint saving in the server and resume the graph interrupt with the hash. Re-run retrieval on a real formulary. Build the judge and measure kappa. [TEAM TO FILL: your own order.]
**Evidence.** `docs/ASSUMPTIONS.md` "What I would do next".
**Follow-up.** *First priority?* The held-out set, because every other number depends on it.
**Trap.** Do not promise the team beats a single agent.

### G2. What do you refuse to claim?
**Short answer.** A held-out result. That guardrails make it safe. That the agent team beat the single agent. That memory saves doctors time. That the system is clinically validated.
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
