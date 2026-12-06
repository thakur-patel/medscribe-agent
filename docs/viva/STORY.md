# The MedScribe story (I0 to I14)

How we built MedScribe, told as a story and not as a feature list. Every number here is in [`docs/presentation/NUMBERS_TO_SHOW.md`](../presentation/NUMBERS_TO_SHOW.md) or in a saved `summary.json` under `docs/evidence/`, and the run folder is named beside it. Longer detail with the same numbers: [`docs/ITERATIONS.md`](../ITERATIONS.md) and [`docs/EXPERIMENTS.md`](../EXPERIMENTS.md).

**How to use this file.**
- Read it once for the arc, then read the three tellings at the end and pick the length that fits the time.
- Every `[TEAM TO FILL]` is a place where a person says something in their own words: what they expected, what they felt, what they did. We cannot know that from the repository and have not guessed. Fill these in before the viva. Prompts to help you are in [`EXPERIENCE_PROMPTS.md`](EXPERIENCE_PROMPTS.md).
- Say once, early, and mean it: **all data is synthetic, the 48 dev cases were drafted by an agent and are not clinically reviewed, and we have no held-out result.**

---

## 1. The problem and the rule

A doctor and a patient talk. MedScribe turns the transcript into a **draft prescription** that the doctor reviews and approves. A wrong or invented drug on a prescription can hurt a person. So we fixed one rule before anything else:

> **The model proposes; code and the doctor decide.**

In practice: every field on the draft carries the transcript line IDs it came from and a word-for-word quote. Anything not said stays empty and flagged. A plain-code check removes any field with no evidence, and any diagnosis or medication that cites a line spoken by someone other than the doctor. No agent can approve a draft.

## 2. The loop

We did not design the final system up front. We repeated one loop:

**measure, read the misses, change one thing, measure again.**

Each turn below is one pass through the loop. Several turns did not help, and we kept them in the record. That is the point of the story: a project that only shows its wins cannot tell a professor which of its numbers to trust.

---

## 3. The turns, I0 to I14

### I0. One model call, and a score that looked weak
- **What we believed.** A single model call, with evidence required on every field and a code post-check, was a fair baseline. [TEAM TO FILL: what did you expect the first score to be?]
- **What we measured.** 10 synthetic dev cases, `openai/gpt-4.1-mini`. Precision 0.777, recall 0.804, medication exact recall 0.75. Invented values 0. (`20261108-212040-c0`)
- **What we found.** The score looked poor. Before changing the model we read the individual misses. Many were the right fact in different words, for example "TDS" against "three times a day".
- **What we changed.** Nothing yet.
- **What it taught us.** Invented stayed at 0 because the post-check removes unsupported values, so the safety rule worked from day one. The weakness was somewhere else.

### I1. The ruler was unfair
- **What we believed.** The model was missing facts.
- **What we measured.** We rewrote the matcher (checker v2) and re-scored the **same saved outputs**, with no model call. Precision 0.777 to 0.940. Recall 0.804 to 0.923. Medication exact recall 0.75 to 0.8125. (`20261108-212040-c0-rescored-v2`)
- **What we found.** Same outputs, different score. We had been measuring our ruler, not the model.
- **What we changed.** Units, number words and frequency synonyms are now normalised. **Numbers and negation stay strict**: "after 3 days" never matches "after 7 days", and "no fever" never matches "fever". Wording may be loose. A wrong number may not.
- **What it taught us.** An eval has bugs too. Fix the measurement before blaming the model, and stay strict where a mistake is dangerous. [TEAM TO FILL: describe the moment you saw the ruler was the problem.]

### I2. C1 grounding: a small gain at a large cost
- **What we believed.** We could not prove each value was supported by the line it cited. Checking each value in code should help.
- **What we measured.** 10 cases. Precision 0.940 to 0.958. Recall 0.923 to 0.927. Medication exact recall unchanged at 0.8125. Median latency 6.1 s to 20.6 s. Cost per case 0.0018 to 0.0034 USD. (`20261205-170852-c1`)
- **What we found.** Grounding bought a little precision and did nothing for medication errors. It made every draft slower.
- **What we changed.** Nothing yet. We moved on to context and control.
- **What it taught us.** More checking is not the same as fewer medication errors. The semantic verifier made 0 calls, which looked like a bug and was not (see I4).

### I3. C2 review workflow: it adds control, not accuracy
- **What we believed.** A doctor needs patient history and formulary candidates beside the draft, and a proper approval gate.
- **What we measured.** 10 cases. Precision 0.935, recall 0.909, medication exact recall 0.8125. Slowest-case latency (p95) fell from 42.8 s to 22.0 s. (`20261205-171211-c2`)
- **What we found.** No accuracy gain, and we could say why before running it: the new steps only attach context. They cannot change extracted values.
- **What we changed.** We built a LangGraph graph (extract, patient history, formulary candidates, rule checks, review package, approval gate), four read-only MCP services, Postgres checkpoints, and an `interrupt()` for approval.
- **What it taught us.** This is a **workflow**, not yet an **agent**. Nothing in it decides what to do next based on what it finds. We said so in the log at the time.

### I4. We audited our own numbers
- **What we believed.** `docs/EVALUATION.md` matched the saved runs.
- **What we found.** It did not. Four figures in the table (0.9395, 0.9182, 0.875, 11.9 s) matched no saved result folder, and re-scoring the saved C0 outputs reproduced the folder values exactly (assumptions A-W0-01, PR #10).
- **What we changed.** Every number was traced to a run folder, and the table of provenance was added. The 0 semantic-verifier calls were explained: no finding was ambiguous, and the verifier is called only for ambiguous ones (A-W0-03).
- **What it taught us.** Trust the folder, not the document. Write down where each number comes from.

### I5. A bigger ruler reversed the story
- **What we believed.** On 10 cases C1 looked slightly better than C0, and C2 looked fine. We expected more cases to confirm that. [TEAM TO FILL: what did you expect the bigger set to show, and what did you feel when it reversed the result?]
- **What we measured.** 48 synthetic dev cases (agent-drafted), three runs each, mean of 3.

| 48 cases, mean of 3 runs | C0 | C1 | C2 |
|---|---:|---:|---:|
| Medication exact recall | 0.736 | 0.648 | 0.711 |
| Field precision | 0.842 | 0.857 | 0.849 |
| Field recall | 0.928 | 0.877 | 0.891 |
| p95 latency (s) | 12.9 | 21.1 | 20.6 |

  Run folders: C0 `20261206-035317-c0`, `-052655-c0`, `-052659-c0`. C1 `20261206-035317-c1`, `-052657-c1`, `-052701-c1`. C2 `20261206-040843-c2`, `-040846-c2`, `-040850-c2`.
- **What we found.** C0, the simplest version, is best on recall and on medication exact recall. The ranges do not overlap (C0 0.736 in all three runs, C1 0.642 to 0.660, C2 0.698 to 0.717). C1 and C2 cost more and are slower. Their small precision edge is the only thing they keep.
- **What we changed.** We added the 48 cases, `--repeats` with mean, spread and pass^k, JSONL traces, a `/metrics` endpoint, a CI gate, and monitoring config files.
- **What it taught us.** The "C1 is a bit better" story came from 10 easy cases. A result on too few cases is a story, not a finding. Medication exact recall (0.65 to 0.74) is the clear weak spot, so that is where the next change aimed.

### I6. The repair loop did not help, and the first version made it worse
- **What we believed.** Many medication misses were values the doctor did say but the extraction missed. A step that re-reads the nearby lines should recover them. [TEAM TO FILL: which change did you think would help most, and what happened?]
- **What we changed.** A **bounded repair step**: for one medication with an empty detail (strength, dose, frequency, duration or route), the model sees only that medication's nearby lines and proposes a value with a line ID and a quote. **Code decides**: the quote must be word for word in a nearby doctor line, numbers must match, the post-check runs again, and a failing repair is put back. At most 2 attempts. It cannot add a medication. Behind a flag, off by default.
- **What we measured.** 48 cases, mean of 3 runs each. Medication exact recall: off 0.711, repair v1 0.635, repair v2 0.698. Invented 0 in every run. Cost per case 0.0021, 0.0023, 0.0022 USD. (off `20261206-040843-c2` and two more; v1 `20261206-040844-c2_repair` and two more; v2 `20261206-042036-c2_repair` and two more)
- **What we found.**
  - v1 made it **worse**. It put strengths such as "500 mg" into the `dose` field. The quote was real, so the evidence check passed, and the field was wrong. A real quote can still sit in the wrong field.
  - We added one code rule: an amount in mg, mcg, g, IU or % is a strength, not a dose. v2 recovered to the baseline and no further.
  - Few repairs were right (the log records about 3 applied per run in v2, 2 to 3 of them matching the golden value). Fixing one field often did not make the whole medication match. Some Hinglish values are copied word for word ("teen din tak") and do not match "3 days".
- **What it taught us.** Safety held: the code validation stopped any invented value in every run. Accuracy did not move. We kept the code behind the flag and **did not claim a gain**. We also tuned the v2 rule on the same dev set, so the dev set is now partly tuned, and we say so.

### I7. Guardrails: our own 0% did not carry over
- **What we believed.** The transcript is text anyone in the room can say. We needed to treat it as untrusted, and an approval had to mean "this exact draft". [TEAM TO FILL: how confident were you in the guardrails before the independent set?]
- **What we changed.** Input flags for injection-like phrases (a flagged line is quoted as data and shown to the doctor), PII masking, an output guard that can only remove or flag, and **approval bound to a SHA-256 of the exact draft**. A red-team suite. Flag off by default; the approval hash is always on.
- **What we measured, on our own attacks** (37 attacks, 17 benign look-alikes, written by the same agent that wrote the defences): an injected drug leaked into the draft in 8 of 37 attacks with guardrails off and 0 of 37 on. 4 of 37 raised no flag. 0 of 17 benign cases blocked. Dev accuracy unchanged: medication exact 0.698 with guardrails on against 0.711 off, inside the run-to-run range. (`20261206-043939-redteam-implementer-guardrails-off`, `20261206-043936-redteam-implementer-guardrails-on`, `20261206-043737-c2_guard` and two more)
- **What we found, on the independent set.** A second agent wrote 36 attacks and 18 benign cases without reading our code. Second run: any-field leak 0.500 off, 0.361 on. Detector missed 0.528 on. Hindi and Hinglish instructions were not caught at all. (`20261206-050011-redteam-independent-v2-guardrails-off`, `20261206-050013-redteam-independent-v2-guardrails-on`)
- **Where the leaks were.** We split each leak by where it landed. Prescribing sections (medications, diagnosis, advice and so on): 0.056 off, 0.028 on, so 1 of 36 attacks reached a prescribing section with guardrails on. Most leaks were the **patient's own words recorded in a history section** with evidence, which is not a prescribed drug. We added that split after seeing the first results, and we say so.
- **What it taught us.** A defence checked against the attacks its author wrote measures coverage of those attacks. It does not measure safety. The result is single runs and varies by about 0.05. We did **not** change the guardrails after seeing the independent results, so that set stays independent.

### I8. Retrieval: no headroom, and we said so
- **What we believed.** Reciprocal Rank Fusion, query normalisation and an LLM rerank would each raise formulary Recall.
- **What we measured.** 50 labelled queries, then 20 harder ones (agent-drafted), 12-entry synthetic formulary. Recall@1 on 50: baseline 0.975, RRF 0.975, plus normalisation 0.975, plus rerank 1.000. Recall@5 was 1.000 throughout. Hard set Recall@1: 0.857, 0.857, 0.857, 0.929. Lexical-only reached 0.775. (`20261206-045055-retrieval-baseline` and the variant folders in `NUMBERS_TO_SHOW.md`)
- **What we found.** RRF and normalisation changed nothing. With 12 drugs, the right one is nearly always in the top 5 already (5 of 12 by chance). Rerank fixed brand names ("Claritin"), because a model knows brands and spelling rules do not.
- **What it taught us.** Our test data had no room to show a gain. That is a fact about the test set, not a verdict on RRF. We added the hard set after the first one saturated, so it is a second round and not a held-out set.

### I9. Control and resume (engineering, no accuracy eval)
- **What we believed.** The capstone asks for human control, a workflow that survives a restart, and a live demo. We needed working proof.
- **What we changed.** Pre- and post-tool hooks around every tool call: a permission matrix per agent, a call budget, and a scrub of instruction-like text in tool results. A kill-and-resume demo on a SQLite checkpointer. An offline safety demo.
- **What we found.** LangGraph saves checkpoints in the background by default. When we killed a process with SIGKILL, the last steps were lost and the resume restarted at the first step. Setting `durability="sync"` fixed it. **The running server still uses the default**, so it carries that risk today.
- **What it taught us.** A resume claim needs a hard kill to test it. This turn also has no accuracy number. We did not invent one.

### I10. Memory: v1 failed, v2 moved the work into code
- **What we believed.** Doctors repeat the same formatting edit ("three times a day" to "TDS"). A remembered style rule could save that. Medical data makes memory risky, so we first asked what is safe to keep. Answer: only a doctor's formatting rules from a closed list, no patient facts.
- **What we measured.**
  - **v1, the rule given to the model as a prompt hint.** Medication exact recall 0.698 to 0.314 (mean of 3). Frequency edits needed 27.0 to 7.3. (`20261206-050821-c2_memory_off`, `-050822-`, `-050826-`; on: `20261206-050821-c2_memory_on`, `-050824-`, `-050828-`)
  - **v2, the rule applied by code after validation.** Accuracy identical on three saved runs (medication exact 0.717, 0.679, 0.698). Frequency edits 25 to 26 down to 0. (`docs/evidence/memory-rescore/`)
- **What we found.** In v1 the model wrote "TDS". The evidence check could not find "TDS" in the quote ("three times a day"), and dropped the value. The edit count looked better only because empty fields were not counted. We were counting the wrong thing.
- **What we changed.** Formatting is applied by code, after validation. The model never sees the rules. Evidence and quote are left unchanged.
- **What it taught us.** When the model's job collides with a rule you enforce, move the work into code. Also: "0 edits" in v2 is true **by construction**. It shows nothing was lost. It does **not** show that a doctor saves time. We have not measured that.


### I11. We read the misses: the model was rarely the weak spot
- **What we believed.** Medication exact recall was low (C0 0.736, C1 0.648, C2 0.711) because the model missed things the doctor said. That was the premise of the repair loop (I6). Nobody had read the individual misses.
- **What we measured.** No model calls. We sorted every medication miss in 15 saved runs (C0, C1, C2, repair v1, repair v2, three runs each) into a cause with `eval/miss_taxonomy.py`, then read all 58 distinct items by hand. Our recount equals every saved `summary.json`. (`docs/evidence/miss-analysis/`, `docs/iter/miss-analysis.md`)
- **What we found.**
  - Medicines exact in the **raw** model output are level across versions: C0 39.0, C1 40.0, C2 41.7 of 53. `said_model_missed` is 0 in all 15 runs.
  - C1 and C2 **lose** medicines after the model: 5.7 and 4.0 per run. Code removed correct values: grounding did not read Hindi number words ("ek tablet", "paanch din"), the field validator read "up to three times a day" as a threshold, and the numeric validator did not know "glass".
  - 147 of 327 exact-set miss rows (45%) were the **checker being too strict**. The gold answers put food timing in `frequency` in 13 medicines and in `instructions` in 4, and v2 scored a split as a miss.
  - Gold had its own faults: dev-043 expects "1 tablet", which nobody says.
- **What we changed.** Only the measurement: an experimental **checker v3** that re-scores the same outputs (C0 0.943, C1 0.805, C2 0.830). v2 stays the default. We wrote v3 after reading these same dev misses, so the dev set is partly tuned on for v3.
- **What it taught us.** The repair loop (I6) had almost nothing to repair, which explains why it did not help. The ruler, the gold convention and three code rules were the problem, not the model. [TEAM TO FILL: what did you think the misses would look like, and what did you see when you read them?]

### I11b. We fixed three over-strict rules, and C2 passed C0 for the wrong reason
- **What we believed.** If code was dropping correct values, loosening three specific rules should win them back, with a strict guard so a wrong number is never accepted.
- **What we changed.** A Hindi number word counts as its number only when a count unit follows and the number equals the value's number ("ek tablet" is 1, never 2). "Up to N times a day" is a frequency. "Glass" is a dose unit. 50 new tests, many of them adversarial ("2 glass", "do tablet", "up to 100 F" must still fail).
- **What we measured.** Replay of the 6 saved C1 and C2 runs through the new rules, no model calls. The "before" replay reproduces the saved scores exactly. Medication exact recall (checker v2, mean of 3): **C1 0.648 to 0.723, C2 0.711 to 0.780.** 79 values restored, 0 wrong against gold, invented 0. (`docs/evidence/validator-fixes/`)
- **What we found.** C2 after the fix (0.780) is above C0's saved 0.736. That is **not** the model getting better. Code stopped dropping correct values. C0 has no such validators.
- **What it taught us.** Part of the "C1 and C2 are worse" finding in I5 was our own code being too strict, in English only. The dev set is partly tuned on, because we wrote the rules after reading the dev misses. [TEAM TO FILL]

### I12. The agent team and the single agent: built, tested offline, not measured
- **What we believed.** The capstone asks whether an agent justifies its cost. We expected the honest answer to be "not for accuracy", because I11 showed the model left almost nothing empty. The reasons to build a team are control and traceability: each specialist gets only the tools it needs, and each hand-off is typed and logged.
- **What we built.** A supervisor and three specialists (intake, medication, diagnosis and advice), each a bounded ReAct loop with its own tools, and a single-agent baseline with the same budget (12 LLM calls, 80 tool calls, 60,000 input tokens, 180 s). The model proposes through `propose_field`. Code checks every proposal: the quote must be word for word in a cited line, the speaker rule applies, and the C1 validators run. Merge, post-check and the doctor gate are the existing code. 59 offline tests. (`docs/iter/agent-team.md`)
- **What we measured.** **Nothing with a real model.** Every OpenRouter call returned `402 Insufficient credits`. We checked twice. US$0 was spent. A failed call is counted as a failed run, not hidden. What ran is an offline **oracle**: a perfect proposer replayed from the gold answers through the real tools, validators and merge, on 48 dev cases. It is **not a model result**. It shows that the plumbing works (0 failed, 0 denied, 0 invented) and that the checks inside `propose_field` reject some perfect proposals. After I11b the oracle's medication exact recall is 0.830 (0.736 before) and rejected proposals fall from 0.438 to 0.208 per case.
- **What it taught us.** The checks inside the tool are the same validators C1 uses after the model, so fixing them in I11b lifted the ceiling for the agents too. E1 (single agent against team against C0) has no answer. We estimate US$2 to US$4 to run it (from prompt size, not measured). **We do not say the team or the single agent beat, or lost to, anything.** The team graph is also **not in the web demo or the Agent view**: the demo shows the fixed workflow with the repair loop. [TEAM TO FILL: how did it feel to build the team and not be able to run the experiment?]

### I13. Plan and replan: a trace with scripted model text
- **What we built.** The supervisor writes a typed `Plan` (owner, goal and sections per step, and the medicines it expects). After the specialists finish, code reads their hand-offs and tool results. If a trigger fires it adds one step and records a `ReplanEvent` with the plan before and after. At most one replan per run. Triggers: a medicine with no formulary match, a conflict with the patient record, an open question from a specialist.
- **What we measured.** Deterministic tests that force each trigger with scripted answers. In the oracle replay, `unrecognised_medicine` fired in 17 of 48 cases, because the synthetic formulary has only 12 entries. The saved trace for dev-012 (nitrofurantoin has no formulary match, so the plan goes from 3 steps to 4) has scripted model text. The formulary lookup, tool gate, validators and the supervisor's decision are the real code. (`docs/evidence/agent-replan/trace.json`)
- **What we found, and what we did not.** There is **no real-model replan trace**. In the replay the replanned step only flags the medicine for the doctor, so it adds calls and changes no value. The record-conflict trigger cannot fire on dev cases (they carry no patient ID).
- **What it taught us.** Whether a real model writes a useful plan, or a replan fires for a good reason, is unknown. Say that.

### I14. Approval now resumes the graph
- **What we believed.** The approve button controlled the workflow.
- **What we found.** Reading the code, it did not. The approve route checked the hash and wrote the database, and the graph stayed parked at its `interrupt()` forever. "What happens to the graph when the doctor approves?" had the answer "nothing". (`docs/iter/safety-demos.md`)
- **What we changed.** `approve`, `reject` and `return` apply the decision in the store and then resume the same graph thread. The gate re-checks the content hash against the package the graph holds, so the hash is checked twice. An edit updates the graph's copy, so an approval for old content is refused and the graph keeps waiting. Five offline demos (`uv run python scripts/run_demos.py`: 5 of 5 passed) and 38 tests.
- **A bug on the way.** Our first gate raised an error on a bad decision. LangGraph saved that error with the checkpoint, so every later resume on that thread failed, even a correct one. The gate now asks again instead of raising.
- **Not verified.** The Postgres checkpointer (only memory and SQLite were run). A hard kill between the store write and the graph resume: the store says approved, the graph still waits, and nothing reconciles them. [TEAM TO FILL]

---

## 4. Three lessons that repeat

1. **Measure the ruler before the model.** I1 (0.777 to 0.940 on the same outputs), I4 (a document with numbers that matched no folder), I10 (an edit count that ignored what disappeared), I11 (45% of miss rows were the checker being too strict). Four times the first problem was in how we measured.
2. **When the model is unreliable, move the work into code.** I0 (the post-check removes what the model cannot support), I6 (a code rule for strength versus dose), I7 (the approval hash and the output guard), I10 (style applied by code, not by a prompt), I12 (the agent proposes, code accepts or rejects each field). The reverse also held: when code is too strict, it loses correct values (I11b). Each time the safe place for the rule was code that runs after the model.
3. **A result on your own test set is not a result.** I5 (10 cases against 48 reversed the story), I7 (our own attacks 0%, independent attacks 0.361), I8 (12 drugs leave no room to improve), I6 and I11b (the rules were tuned on the dev set), I12 (the oracle is not a model result). We have no held-out set, and the dev cases were drafted by an agent.

## 5. What we would do differently

- Write the held-out cases first, with people, and write the attacks with someone who did not build the defences.
- Have a clinician review the 48 dev cases before any tuning, because wrong expected values bias every score.
- Run three repeats from the start. Our first 10-case comparison had one run each and misled us.
- Put `durability="sync"` in the server before claiming resume, not after.
- Count what disappears, not only what is edited, in any metric about changes.
- Read the misses before building the repair loop. The miss analysis (I11) came after it and showed it had almost nothing to repair.
- Check the model account balance before the last experiment, and run a 5-case smoke test early. E1 could not run because the provider returned 402.
- Settle one slot rule for food timing with a clinician before writing the gold cases.
- [TEAM TO FILL: one or two things you personally would do differently.]

## 6. What is still open (said plainly)

From `docs/REVIEW_LOG.md`, `docs/CAPSTONE_REQUIREMENTS.md` and the I11 to I14 notes:

- **E1 was not run.** The single agent and the team are built and tested offline, but every OpenRouter call returned 402, so there is no model result. Also not run: the replan on/off comparison. No real-model replan trace.
- **No held-out result.** Held-out tooling and a template exist. No held-out case has been written.
- **Dev cases are agent-drafted** and not clinically reviewed (the review list is `docs/iter/clinical-review-list.md`). Retrieval queries too. Checker v3 and the I11b rules were tuned after reading dev misses.
- **The slot rule for food timing is undecided** (`frequency` or `instructions`). It decides how many medications count as exact.
- **Both red-team sets were written by agents.** A person must own and review them. Hindi and Hinglish attacks are not detected. The detector misses about half the independent attacks.
- **The agent team is not in the web demo or the Agent view.** The demo shows the fixed workflow with the repair loop.
- **PR #23's `source` field** must not let model output skip the evidence check. That is a known hole to fix before that PR merges.
- **No LLM judge, no Cohen's kappa** (needs 20 or more human labels). Reflexion is not built.
- **Approval:** the graph now resumes, but not verified on Postgres, and a crash between the store write and the graph resume is not reconciled. The demo server has no login and keeps checkpoints in memory.
- **The server's first run uses default checkpoint durability**, so a hard kill there can lose the last step.
- **Real OIDC was never run** against a live identity provider. The Docker stack needs one. The compose stack, Prometheus and Grafana were not brought up. No vector-store service in compose.
- **Memory** is off in the demo app, lossless by construction, and time saved is not measured.
- **Guardrails, repair and the retrieval upgrades are off by default.**
- **Docs that may disagree with the code:** `docs/THREAT_MODEL.md` T8 still says there is no long-term memory and that hooks were cut. Both were built later (I9, I10). `docs/DEMO_SCRIPT.md` "Not in this demo" says memory was not built. Their owners should update them. The code is the source of truth.

---

## 7. Three tellings of the same story

Times are for speaking, not slides. Numbers used are all in `NUMBERS_TO_SHOW.md`.

### 7a. The 3-minute version

1. **Rule (20 s).** A doctor and patient talk; we draft a prescription; the model proposes, code and the doctor decide. Nothing may be invented, and everything cites transcript lines.
2. **Loop (10 s).** We repeated one loop: measure, read the misses, change one thing, measure again.
3. **Ruler (25 s).** First score 0.777 precision, 0.804 recall. Same outputs with a fairer matcher: 0.940 and 0.923. The ruler was unfair, not the model.
4. **Bigger set (25 s).** On 10 cases C1 looked a little better. On 48 cases, three runs each, the simplest version was best on medication exact recall: 0.736 against 0.648 for C1 and 0.711 for C2.
5. **A change that failed (25 s).** The repair loop: off 0.711, first version 0.635, second 0.698. Nothing was ever invented, because code checks every proposal. We claim no gain.
6. **Reading the misses (30 s).** The model was rarely the weak spot. 45% of miss rows were our checker being too strict, and three code rules dropped correct values. Fixing them lifted C2 from 0.711 to 0.780, above C0's 0.736, because code stopped losing values, not because the model improved.
7. **Our own test is not enough (20 s).** Our red team: leak 8 of 37 off, 0 of 37 on. The independent set: 0.500 off, 0.361 on.
8. **Agents and the close (25 s).** We built a supervisor-and-specialists team, a single agent and a plan with one replan, and tested them offline. We could not run the real comparison, because the model provider returned 402, so we do not say the team beat anything. [TEAM TO FILL: one sentence on what you learned.]

### 7b. The 8-minute version

| Time | Part | Say |
|---|---|---|
| 0:00 to 0:40 | Problem and rule | The model proposes; code and the doctor decide. Every field cites line IDs. All data synthetic; dev cases agent-drafted; no held-out result. |
| 0:40 to 1:20 | I0 and I1 | 0.777 and 0.804, then 0.940 and 0.923 on the same outputs. Numbers and negation stay strict. [TEAM TO FILL: the moment you saw it.] |
| 1:20 to 2:00 | I2 and I3 | C1 precision 0.958 at a median of 20.6 s against 6.1 s. C2 adds context and an approval gate, not accuracy. A workflow, not yet an agent. |
| 2:00 to 2:50 | I5 | 48 cases, three runs. C0 / C1 / C2 medication exact 0.736 / 0.648 / 0.711. Ranges do not overlap. The 10-case story reversed. [TEAM TO FILL: what you felt.] |
| 2:50 to 3:40 | I6 | The repair loop: propose, code checks, cap 2. v1 0.635 because "500 mg" went into `dose`. v2 0.698, level with off 0.711. Invented 0. |
| 3:40 to 4:50 | I11 and I11b | Read the misses: raw model output level across versions (39.0, 40.0, 41.7 of 53); 45% of miss rows were the checker; three rules dropped correct values. Fix: C1 0.648 to 0.723, C2 0.711 to 0.780. Not a better model. Dev set partly tuned on. |
| 4:50 to 5:50 | I7 | Guardrails and the hash-bound approval. Own set 8 of 37 to 0 of 37. Independent set 0.500 to 0.361, one of 36 into a prescribing section. We did not tune after seeing it. |
| 5:50 to 6:30 | I10 | Memory v1 0.698 to 0.314, because the model's "TDS" failed the evidence check. v2 in code is lossless. Time saved not measured. |
| 6:30 to 7:30 | I12, I13, I14 | Team, single agent, plan and replan: built, 59 offline tests, **not run with a real model** (402, US$0). Oracle is not a model result. Not in the web demo. Approval now resumes the graph. |
| 7:30 to 8:00 | Open | No held-out set, no E1, no judge. Next: held-out set by clinicians, then E1. |

### 7c. The 15-minute version (slide by slide, from `TALK_TRACK.md`)

| Slide | Time | Content | Own words |
|---|---|---|---|
| 1. Problem and rule | 0:50 | Consultation in, draft out, doctor approves. Model proposes; code and doctor decide. Say synthetic, agent-drafted, no held-out. | [TEAM TO FILL] |
| 2. The loop | 0:40 | Measure, read, change one thing, measure. Show `docs/journey/index.html`. | [TEAM TO FILL] |
| 3. I0 one model call | 0:50 | C0 plus post-check. 0.777 and 0.804 on 10 cases. We did not blame the model. | [TEAM TO FILL] |
| 4. I1 the ruler | 1:00 | 0.940 and 0.923, same outputs. "TDS" against "three times a day". Strict numbers and negation. | [TEAM TO FILL] |
| 5. I2 and I3 | 1:00 | C1 median 6.1 s to 20.6 s, medication exact unchanged at 0.8125. C2 is a workflow. | [TEAM TO FILL] |
| 6. I5 bigger ruler | 1:15 | 48 cases, three runs. 0.736 / 0.648 / 0.711. Ranges do not overlap. | [TEAM TO FILL] |
| 7. I6 repair | 1:15 | 0.711 / 0.635 / 0.698. Strength in the dose field. Code rule. Flag off. | [TEAM TO FILL] |
| 8. I7 untrusted text | 1:00 | Flags, output guard, hash-bound approval. Own set 8 of 37 to 0. Lethal trifecta: no outside action. | [TEAM TO FILL] |
| 9. Independent red team | 1:00 | 36 attacks, 0.500 to 0.361, 1 of 36 prescribing, Hindi and Hinglish missed. Not tuned afterwards. | [TEAM TO FILL] |
| 10. Live demo | 1:45 | `scripts/run_demos.py` or one of `demo_approval.py`, `demo_safety.py`, `demo_resume.py` (see [`REHEARSAL.md`](REHEARSAL.md)). | [TEAM TO FILL] |
| 11. I8 retrieval | 0:30 | 0.975, 0.975, 0.975, 1.000 on 50 queries. 12 drugs, no headroom. Rerank fixed brand names. | [TEAM TO FILL] |
| 12. I10 memory | 0:50 | v1 0.698 to 0.314. v2 lossless. Zero edits is true by construction. | [TEAM TO FILL] |
| 13. I11 and I11b read the misses | 1:15 | Raw output level; 45% checker; three rules; C1 0.723, C2 0.780 against C0 0.736, not a better model. | [TEAM TO FILL] |
| 14. I12 and I13 team and plan | 1:15 | Design, 59 offline tests, oracle is not a model result, 402 so E1 not run, not in the web demo. | [TEAM TO FILL] |
| 15. Not built and open | 0:40 | E1, held-out, judge, Reflexion, slot rule, PR #23 hole. | [TEAM TO FILL] |
| 16. Before a pilot | 0:40 | Held-out by clinicians, clinical review, real OIDC, human-owned attacks, hosting and privacy decision. Close on the three lessons. | [TEAM TO FILL] |

Total about 15 minutes 45 seconds if every slot is full. Shorten slide 11 or 12 to land on 15.
