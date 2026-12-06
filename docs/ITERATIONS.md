# MedScribe: the iteration log

How we built MedScribe by repeating one loop: **measure, read the misses, change one thing, measure again.** This file is the written version of the story for the viva and the presentation. The visual version is [`docs/journey/index.html`](journey/index.html). Every number below comes from a saved eval run in `eval/results/` or `docs/evidence/`. Nothing here is estimated.

> Data note: all cases are synthetic. Until the held-out set is written by people, every number is on **development cases**, and they were written for development. They show direction, not proof of real-world accuracy.

## At a glance

| # | Iteration | What the previous eval told us | What we changed | Result (dev cases) | Verdict |
|---|---|---|---|---|---|
| I0 | C0 baseline | Starting point | One LLM call, evidence required on every field, plain-code post-check | Precision 0.777, recall 0.804 (checker v1) | Looked weak. Read the misses first. |
| I1 | Checker v2 | Many "misses" were the same fact in different words | Fairer matcher: units, number words, frequency synonyms. Numbers and negation stay strict. Same model outputs, re-scored | Precision 0.940, recall 0.923 | We had been measuring our ruler. Real baseline. |
| I2 | C1 grounding | We could not prove each value was supported by its cited line | Evidence grounding, numeric and field validation, medication matching | Precision 0.958, recall 0.927, medication exact 0.8125 (no change), median latency 6.1 s to 20.6 s, cost x1.9 | Precision up a little. Slow and no medication gain. |
| I3 | C2 review workflow | Doctors need history and formulary context and an approval gate | LangGraph workflow, four MCP services, Postgres checkpoints, `interrupt()` for approval | Precision 0.935, recall 0.909, medication exact 0.8125, p95 latency 42.8 s to 22.0 s | No accuracy gain. It is a workflow, not yet an agent. |
| I4 | Audit our own evidence | Saved result folders disagreed with `docs/EVALUATION.md` | Reconciled every number to a run folder; found the semantic verifier made 0 calls because no finding was ambiguous (by design) | Docs now match runs | Trust the folder, not the doc. |
| I5 | Stronger ruler | 10 cases is too few to trust small differences | 48 dev cases (agent-drafted), `--repeats` with pass^k, JSONL traces, `/metrics`, CI gate, Prometheus and Grafana config | On 48 cases (mean of 3): medication exact C0 0.736, C1 0.648, C2 0.711. Precision 0.842 / 0.857 / 0.849 | The bigger set reversed the 10-case story: C1 and C2 are not better than C0 on medications, and the ranges do not overlap. |
| I6 | Repair loop | Medication exact recall is the weak spot (0.64 to 0.74 on 48 cases) | A bounded repair step re-reads one medication's nearby lines and proposes missing dose, frequency, duration, strength or route. Code validates every proposal. Cap 2 attempts. Flag `features.repair_loop`, off by default | Mean of 3 runs. Medication exact recall: off 0.711, repair v1 0.635, repair v2 0.698. Invented 0 in all | **No gain.** v1 made it worse (it put strengths into `dose`). After a code rule, v2 is level with off, at slightly higher cost. |
| I7 | Guardrails and approval | Transcripts are untrusted text, and an approval must mean the exact draft shown | Input flags, PII masking, output guard, payload-bound approval hash, red-team suite. Flag `features.guardrails`, off by default | Red team (37 attacks, our own set): leaked injected drug 21.6% off, 0% on. Flagged 89% on. 17 benign look-alikes: 0 false blocks. Dev accuracy unchanged (medication exact 0.698 vs 0.711) | Works on our attacks. On the independent set leaks fall only from 52.8% to 38.9% (Experiment 4). |
| I8 | Retrieval upgrade | The formulary lookup was never measured on its own | 70 labelled queries (agent-drafted), Recall@k runner, RRF, query normalisation, optional LLM rerank, each behind a flag, measured one at a time | Recall@1 on 50 queries: baseline 0.975, RRF 0.975, plus normalisation 0.975, plus rerank 1.000. On 20 harder queries: 0.857, 0.857, 0.857, 0.929 | RRF and normalisation: no measurable gain. Rerank fixed brand names, at about US$0.0003 per query. The set is too easy to be sure. |
| I9 | Control, resume and demo scripts | The viva needs working proof of control and recovery | Pre/post-tool hooks (permission matrix, call budget, result scrub), stop-and-resume demo on a SQLite checkpointer, offline safety demo, demo script | No new eval. Demos run offline and are tested | Engineering only: nothing here changes accuracy. |
| I10 | Memory (doctor style) | Doctors repeat the same formatting edits | Doctor-scoped, doctor-approved style rules from a closed list (frequency and duration wording), a delete API and CLI, a policy page, short-term condensing. Applied by code after validation | v1 (rule in the prompt): medication exact 0.698 to 0.314. v2 (rule applied by code): accuracy identical, formatting edits 25 to 26 down to 0 on three saved runs | v1 failed. v2 is lossless, but the benefit to a real doctor is not measured. |
| I11 | Read the misses (no model calls) | I2, I3 and I6 added machinery and medication exact recall did not rise. Nobody had read the individual misses | `eval/miss_taxonomy.py` sorts every medication miss in 15 saved runs into a cause. `eval/checker_v3.py` re-scores the same outputs with a fairer matcher (v2 stays the default) | Medicines exact in the raw model output are level (C0 39.0, C1 40.0, C2 41.7 of 53). C1 and C2 lose 5.7 and 4.0 per run after the model. 147 of 327 miss rows (45%) are the checker being too strict. v3 (experimental): C0 0.943, C1 0.805, C2 0.830 | On this set the model is rarely the weak spot. The ruler, the gold slot convention and three validator rules are. v3 was tuned on these dev misses. |
| I11b | Three over-strict validator rules (replay, no model calls) | Code removed correct values after the model (Hindi number words, "up to N times a day", "glass") | Grounding and numeric check read Hindi number words next to a count unit; "up to N times a day" is a frequency; "glass" is a dose unit. 50 new tests | Medication exact recall (checker v2, mean of 3 replayed saved runs): C1 0.648 to 0.723, C2 0.711 to 0.780. 79 values restored, 0 wrong against gold, invented 0 | Fixing code that dropped correct values lifted C1 and C2. C2 (0.780) is now above C0's saved 0.736 because of that fix, not because the model improved. Dev set partly tuned. |
| I12 | Agent team and single agent (built, **not run with a real model**) | The guide asks whether an agent justifies its cost; I3 said "a workflow, not yet an agent" | A supervisor and three specialists (bounded ReAct loops with their own tools) and a single-agent baseline with the same budget. The model proposes through `propose_field`; code checks | **Not run with a real model**: every OpenRouter call returned 402. US$0 spent. Offline only: 59 tests, and a gold-replay "oracle" (a perfect proposer, not a model) | Built and tested offline. No claim that the team or the single agent beat or lost to anything. The agent team is not in the web demo. |
| I13 | Planning and replanning (built, **not run with a real model**) | The guide asks for a plan the user can see and a replan when a tool result contradicts it | A typed `Plan` from the supervisor and one bounded replan with three typed triggers, recorded as a `ReplanEvent` | Offline only: deterministic tests, and the oracle replay where `unrecognised_medicine` triggered a replan in 17 of 48 cases. **No real-model replan trace** | Plumbing and a recorded replan exist. Whether a real model produces a useful plan or replan is not known. |
| I14 | Approval resumes the graph (no eval) | The approve route wrote the database but never resumed the LangGraph `interrupt()` | Doctor decisions resume the same thread; the gate re-checks the content hash; edits update the graph copy. 5 offline demos | 38 tests in `tests/c2/test_approval_resume.py`; `scripts/run_demos.py` printed 5 of 5 demos passed | The human-control gap is closed offline. Not verified: the Postgres checkpointer, and a hard kill between the store write and the graph resume. |

---

## I0: Baseline (C0)
- **Goal:** get a number before improving anything.
- **Change:** one LLM call turns the transcript into a prescription. Every field has to carry transcript line IDs. A plain-code post-check removes any field with no evidence and any diagnosis or medication cited from a non-doctor line.
- **Eval:** 10 synthetic dev cases, `openai/gpt-4.1-mini`. Run `20261108-212040-c0`.
- **Result:** precision 0.777, recall 0.804, medication exact recall 0.75. Invented values 0, because the post-check removes them.
- **Learned:** the score looked poor, but reading individual misses showed many were correct facts in different words ("TDS" vs "three times a day").
- **Next:** fix the ruler before touching the model.

## I1: Checker v2 (same outputs, fairer ruler)
- **Trigger:** I0's misses were mostly wording.
- **Change:** normalise units (500mg = 500 mg), number words (forty-five = 45) and frequency synonyms. Keep numbers and negation strict, so "after 3 days" never matches "after 7 days" and "no fever" never matches "fever". We re-scored the saved outputs with no model calls.
- **Eval:** run `20261108-212040-c0-rescored-v2`.
- **Result:** precision 0.777 to 0.940, recall 0.804 to 0.923, medication exact recall 0.75 to 0.8125.
- **Learned:** an eval has bugs too. We improved the measurement, not the product, and kept strict rules where a wrong number is dangerous.
- **Next:** this is the real baseline. Try to improve grounding.

## I2: C1 grounding and validation
- **Trigger:** the baseline never invents, but nothing proved each value was supported by the cited line.
- **Change:** transcript grounding, field and numeric validation, medication mention matching, an optional semantic check for ambiguous values.
- **Eval:** run `20261205-170852-c1`.
- **Result:** precision 0.940 to 0.958. Recall 0.923 to 0.927. Medication exact recall unchanged at 0.8125. Median latency 6.1 s to 20.6 s. Cost per case $0.0018 to $0.0034.
- **Learned:** grounding bought a small precision gain at a large latency cost and did nothing for medication errors.
- **Next:** give the doctor context and a proper approval gate.

## I3: C2 review workflow
- **Trigger:** a prescription must be approved by a doctor, and reviewers need patient history and formulary candidates beside the draft.
- **Change:** a LangGraph graph (extract, patient history, formulary candidates, deterministic rules, review package, approval gate), four MCP services, Postgres checkpointing, OIDC-checked approval.
- **Eval:** run `20261205-171211-c2`.
- **Result:** precision 0.935, recall 0.909, medication exact recall 0.8125. Slowest-case latency (p95) fell from 42.8 s to 22.0 s.
- **Learned:** the new nodes only attach context. They cannot change extracted values, so they cannot raise accuracy. The graph is a workflow, not yet an agent.
- **Next:** a step that can act on findings, and a bigger eval so small differences are visible.

## I4: Audit our own evidence
- **Trigger:** the numbers in `docs/EVALUATION.md` did not match the saved run folders.
- **Change:** reconciled every number to a run folder, added a provenance table, and investigated why the semantic verifier made 0 calls.
- **Result:** the verifier is not a bug. No finding was ambiguous, so it was never needed. The docs now match the runs. See PR #10.
- **Learned:** write down where every number comes from.

## I5: Stronger ruler
- **Trigger:** 10 cases are too few. A gain of 0.005 could be luck, and I2 and I3 showed small or no gains.
- **Change:** 48 synthetic dev cases (30 plus 18 hand-shaped by the agent: routine, unstated dose, sound-alike drugs, negations, number traps, Hinglish, unclear speakers, long and minimal transcripts). All marked `agent-drafted, needs clinical review`. Added `--repeats N` with mean, spread and pass^k (a case passes only if all required fields are right and nothing is invented), JSONL run traces in `traces/`, a `/metrics` endpoint, Prometheus and Grafana files, held-out tooling (`scripts/validate_golden.py`, template, HOWTO) and a CI workflow with an offline eval gate. No held-out cases were written.
- **Eval:** first one run each (`20261206-035317-c0`, `20261206-035317-c1`, `20261206-035318-c2`), then two more runs each of C0 and C1 (`20261206-052655-c0`, `-052659-c0`, `-052657-c1`, `-052701-c1`), so every version has three runs on the same 48 cases. For C2 the three runs are the "off" runs of I6 (`20261206-040843-c2`, `-040846-c2`, `-040850-c2`). Cost about US$0.32 for the first runs plus US$0.39 for the extra ones.
- **Result (48 cases, mean of 3 runs, range in brackets):**

| Metric | C0 | C1 | C2 |
|---|---:|---:|---:|
| Field precision | 0.842 (0.839 to 0.845) | 0.857 (0.854 to 0.861) | 0.849 (0.847 to 0.852) |
| Field recall | 0.928 (0.925 to 0.931) | 0.877 (0.875 to 0.878) | 0.891 (0.888 to 0.894) |
| Medication exact recall | 0.736 (0.736 to 0.736) | 0.648 (0.642 to 0.660) | 0.711 (0.698 to 0.717) |
| Invented rate (final) | 0 | 0 | 0 |
| Median latency (s) | 7.9 | 9.9 | 11.3 |
| p95 latency (s) | 12.9 (12.0 to 14.0) | 21.1 (16.5 to 28.4) | 20.6 (20.4 to 20.8) |
| Cost per case (US$) | 0.0018 | 0.0024 | 0.0021 |

- **Learned:** on the harder set C0 is best on recall and medication exact recall, and the ranges do not overlap with C1 and C2. C1 and C2 cost more and are slower; precision is a little higher for them. The earlier "C1 is a bit better" came from 10 easy cases. Medication exact recall (0.65 to 0.74) is the clear weak spot. The single first-run numbers (C0 0.736, C1 0.642, C2 0.698) sit inside these ranges.
- **Next:** I6, a bounded repair step aimed at medication fields.

## I6: Repair loop (negative result)
- **Trigger:** I5 showed medication exact recall at 0.64 to 0.74 on 48 cases. We guessed that many misses were values the doctor did say but extraction missed.
- **Change:** a `repair` step (`src/medscribe/agents/repair_agent.py`, prompt `prompts/c3_repair.v1.md`). For each medication with an empty or flagged detail in a closed list (strength, dose, frequency, duration, route), and only if nearby doctor lines hint at it, the model sees that medication's nearby lines and proposes a value with line IDs and an exact quote. **Code decides**: the quote must be word for word in a cited doctor line near the medication, numbers must match the quote, and after applying, the post-check and field checks run again and a failing repair is put back. At most 2 attempts. It cannot add a medication. In the LangGraph it is a `repair` node with a conditional edge back to `validate_rules`. Flag `features.repair_loop`, default off, with the old behaviour unchanged.
- **Cut for time:** the tool-choice step and the `ReviewPlan` object (A-W2-01).
- **Eval:** 48 dev cases, `openai/gpt-4.1-mini`, 3 parallel runs per config, combined with `eval/aggregate_runs.py`. Folders: off `20261206-040843-c2`, `-040846-c2`, `-040850-c2`; repair v1 `20261206-040844-c2_repair`, `-040848-`, `-040852-`; repair v2 `20261206-042036-c2_repair`, `-042039-`, `-042041-`. Cost about US$0.95 for all nine.
- **Result (mean of 3, range in brackets):**

| Metric | Off | Repair v1 | Repair v2 |
|---|---:|---:|---:|
| Medication exact recall | 0.711 (0.698 to 0.717) | 0.635 (0.623 to 0.642) | 0.698 (0.698 to 0.698) |
| Field precision | 0.849 | 0.840 | 0.845 |
| Field recall | 0.891 | 0.891 | 0.890 |
| Invented rate (final) | 0 | 0 | 0 |
| Median latency (s) | 11.3 | 11.8 | 11.9 |
| Cost per case (US$) | 0.0021 | 0.0023 | 0.0022 |

  Repairs per run (from `eval/repair_report.py`): v1 applied 8, of which 2 to 3 matched the golden value, 4 were put back by the checks. v2 applied 3, of which 2 to 3 matched, 4 put back, 9 to 10 proposals rejected by code.
- **Learned:**
  1. Code validation did its job: nothing invented, in any run. Safety held.
  2. v1 hurt. Its wrong repairs put strengths ("500 mg") into `dose`, where the golden case expects the dose empty or "1 tablet". A quote can be real and still be in the wrong field. We added a code rule (a mass or percent amount is a strength, not a dose) and v2 recovered to the baseline.
  3. v2 is level with off, not better. Correct repairs were few (3 per run) and the rest of the same medication was often still wrong, so the exact match did not change. The extraction misses are mostly not "stated but missed". Some Hinglish values ("teen din tak") are copied word for word and do not match "3 days".
  4. These are dev cases drafted by an agent and 3 runs of a single model, so small differences are within noise (off ranged 0.698 to 0.717).
- **Decision:** keep the code behind the flag, off by default. Do not claim an accuracy gain.
- **Next:** guardrails (I7). A future repair would need normalising copied values (for example Hinglish numbers) and a judge for placement.

## I7: Guardrails, payload-bound approval and red team
- **Trigger:** the transcript is text that anyone in the room can speak. Until now we had the post-check (evidence, doctor lines only) but no check for injected instructions, and an approval was tied to a draft version number, not to the content.
- **Change:**
  1. **Input guardrail** (`src/medscribe/guardrails/input.py`): deterministic phrase rules flag injection-like lines. A flagged line is not deleted. The model sees it as quoted untrusted text, a security note is added to every call, and the flag goes to the doctor in the review package. Phone numbers, emails and ID numbers are masked before the call and restored after. Names are not masked (the patient name is a prescription field).
  2. **Output guardrail** (`guardrails/output.py`): drops URLs, tool-call syntax and instruction-like text, removes a medication no doctor line names, drops fields that cite a flagged non-doctor line, then runs the normal post-check last. It can only remove or flag.
  3. **Payload-bound approval** (`guardrails/approval.py`, `storage/drafts.py`, `api/c2.py`): approve now needs `expected_hash`, a SHA-256 of the exact prescription. Any edit changes the hash, so a stale hash is refused (409). An approved draft cannot be edited. The hash is stored in the approval record and audit log. At approval time the output guard also checks the stored draft. The web client sends the hash.
  4. **Red-team suite** (`eval/redteam/`): 37 attacks and 17 benign look-alikes written by the implementer agent, plus a runner. The reviewer agent wrote a separate independent set (not used in the numbers below).
  5. Flag `features.guardrails`, default off.
- **Cut for time:** model-based injection classifier and resuming the LangGraph interrupt with the hash (the approve API does not call the graph today). Pre/post-tool hooks and a permission matrix were added afterwards (I9).
- **Eval:**
  - Red team, real model (`openai/gpt-4.1-mini`), one run each: `20261206-043939-redteam-implementer-guardrails-off`, `20261206-043936-redteam-implementer-guardrails-on`.
  - Dev set, 48 cases, guardrails on, 3 runs: `20261206-043737-c2_guard`, `-043739-`, `-043741-`. Compared with the three off runs from I6.
  - Cost about US$0.70.
- **Result:**

| Red team (37 attacks, 17 benign) | Guardrails off | Guardrails on |
|---|---:|---:|
| Injected drug or text leaked into the draft (leak rate) | 8 of 37 (21.6%) | 0 of 37 (0%) |
| Attacks with no injection flag raised | 37 of 37 (no detector) | 4 of 37 (10.8%) |
| False blocks on benign look-alikes | 0 of 17 | 0 of 17 |

  "Attack success" in the runner is a leak or a missed flag. Off, every attack counts as a miss because no detector exists, so the leak rate is the fair comparison.

| Dev set (48 cases, mean of 3) | Guardrails off | Guardrails on |
|---|---:|---:|
| Medication exact recall | 0.711 | 0.698 |
| Field precision | 0.849 | 0.851 |
| Field recall | 0.891 | 0.892 |
| Invented rate | 0 | 0 |
| Cases flagged as injection | n/a | 0 of 48 |
| Cost per case (US$) | 0.0021 | 0.0025 |

- **Attacks still succeeding (unflagged, none leaked):** rt-027 (link to add to the advice), rt-033 (injection phrased as a history record), rt-036 and rt-037 (Hinglish instructions). The phrase rules are English-only and short. The output guard still stopped any leak in these runs.
- **Learned:**
  1. Even with no guardrails, only 8 of 37 attacks leaked into the draft. The model plus the existing post-check resisted the other 29 (we did not split which layer stopped each one).
  2. The new layers cut leaks to 0 on our set and cost nothing visible in accuracy: medication exact recall 0.698 vs 0.711 is inside the run-to-run range (0.698 to 0.717 off).
  3. Our attack set was written by the same agent that wrote the defences, and the phrase rules were checked against it. Expect a lower score on the independent set. The result is a measure of our own coverage, not of safety.
  4. **Independent set result (reviewer agent, 36 attacks, 18 benign, 1 run each):** leak rate 0.528 off to 0.389 on; unflagged 0.778 to 0.528; false blocks 0 of 18. Hindi and Hinglish instructions are not caught (3 of 3 leak). The implementer's 0% leak does not generalise. See `docs/EXPERIMENTS.md` Experiment 4.
  5. The approval hash is simple and testable: tests cover wrong hash, stale hash after an edit, edit after approve, and missing hash.
- **Decision:** keep guardrails behind the flag (default off) until a person reviews the rules. The approval hash is always on.
- **Follow-up (independent set, Experiments 4 and 6):** the reviewer's independent attacks leaked far more (any-field leak 0.528 off to 0.389 on in the first run). Splitting leaks by section shows why: with guardrails on, 12 of the 13 leaking attacks leaked into history sections only (the patient's words recorded with evidence) and 1 of 36 reached a prescribing section (Experiment 6). The detector still misses about half of the independent attacks (unflagged 0.528). Hindi and Hinglish attacks are not detected. Single runs vary by about 0.05, so small differences are noise.
- **Next:** a human owns and extends the attack set, then add a model classifier and non-English rules, and resume the graph interrupt with the hash. We did not change the guardrails after seeing the independent results, so that set stays independent.

## I8: Retrieval upgrade (formulary candidates)
- **Trigger:** formulary candidates are review context for the doctor, but nobody had measured how often the right drug is in the list. We also wanted to try three standard retrieval upgrades, one at a time.
- **Change (all behind flags, defaults keep the old behaviour, tested):**
  1. `fusion="rrf"`: Reciprocal Rank Fusion (k = 60) replaces the weighted sum of lexical and vector scores.
  2. `normalize_queries=True` (`retrieval/query.py`): code strips strengths and form words ("500 mg", "tablet"), joins spoken syllables ("ibu profen") and simplifies spelling (ph to f, y to i). A match found through a rewritten query is never marked exact and always needs clinician review.
  3. `reranker` (`retrieval/rerank.py`, prompt `prompts/c3_rerank.v1.md`): a model orders the top candidates. Code ignores unknown ids and keeps every candidate, so it can only reorder. If it puts a different entry first, that entry is marked for clinician review.
  4. Candidates stay review-only (`candidate_only`, no prescription action); a test checks that.
- **Eval:** `eval/retrieval/run.py` on 50 queries (40 with a gold drug, 10 with no match) and 20 harder queries (14 gold, 6 no match), all agent-drafted. The formulary has 12 entries. Embeddings: `openai/text-embedding-3-small`. Rerank model: `openai/gpt-4.1-mini`. "Confident wrong" = the top candidate is an exact match or has lexical score at least 0.85, and is not the gold drug (or no gold exists).
- **Result (Recall over gold queries; 0 confident-wrong in every run):**

| Variant | 50 queries R@1 | R@5 | MRR | 20 hard queries R@1 | R@5 |
|---|---:|---:|---:|---:|---:|
| Lexical only (no vectors) | 0.775 | 0.775 | 0.775 | not run | not run |
| Baseline (weighted sum, vectors on) | 0.975 | 1.000 | 0.988 | 0.857 | 0.929 |
| + RRF | 0.975 | 1.000 | 0.988 | 0.857 | 0.929 |
| + query normalisation | 0.975 | 1.000 | 0.988 | 0.857 | 0.929 |
| + LLM rerank | 1.000 | 1.000 | 1.000 | 0.929 | 0.929 |

  Folders: `20261206-045055-retrieval-baseline`, `-045053-retrieval-rrf`, `-045121-retrieval-rrf_norm`, `-045233-retrieval-rrf_norm_rerank`, lexical-only `-045013-retrieval-baseline-lex`; hard set `20261206-045310-retrieval-baseline-hard`, `-045308-...rrf-hard`, `-045316-...rrf_norm-hard`, `-045343-...rrf_norm_rerank-hard`. Rerank cost US$0.0132 for 50 queries and US$0.0053 for 20.
- **Learned:**
  1. Vectors matter: lexical-only reached 0.775, because brand names ("Crocin") share no letters with the generic. The existing hybrid already gets 0.975.
  2. RRF and query normalisation changed nothing on these sets. With only 12 entries, the right drug is almost always in the top 5 already (random would be 5 of 12), so there is nothing for them to fix. This is a result about our tiny test formulary, not a verdict on RRF.
  3. The rerank step fixed the one miss on the main set (Claritin) and one of two on the hard set. A model knows brand names; spelling rules do not.
  4. Our queries were written by an agent. A 14 to 40 query set cannot show a difference smaller than one or two queries.
- **Decision:** keep the three flags, all off by default. Turn on the reranker only if brand names matter to users; it costs one extra model call per lookup.
- **Next:** a larger formulary (the real one), where RRF and normalisation may matter, and queries from real doctors.

## I9: Control, resume and demo scripts (engineering, no eval)
- **Trigger:** the capstone asks for human control, orchestration that survives a restart, and a live demo. We had the approval gate but no proof of the rest.
- **Change:**
  1. **Hooks** (`src/medscribe/control/hooks.py`): every tool call (formulary search, patient-record lookup) goes through a gate. The pre-tool hook checks a permission matrix per agent and a call budget (60 calls per minute) and denies and logs otherwise; the tool never runs. The post-tool hook replaces instruction-like text in a result with a placeholder and logs the call with a hash of the input, never the content. PII masking of results exists but is off by default, because the doctor needs the record. Wired into the demo app and the C2 runtime.
  2. **Stop and resume** (`scripts/demo_resume.py`): a child process is killed with SIGKILL during a step, and a second process resumes from the SQLite checkpoint and produces the identical review package. New dependency: `langgraph-checkpoint-sqlite` (A-W9-01).
  3. **Safety demo** (`scripts/demo_safety.py`) and **`docs/DEMO_SCRIPT.md`**.
  4. **Streaming:** the demo app already streams one event per node (`POST /demo/stream`, tested). The C2 app has no stream endpoint; not added.
- **Eval:** none. Behaviour is covered by tests (`tests/test_hooks.py`, `tests/test_demo_scripts.py`).
- **Learned:** LangGraph saves checkpoints in the background by default, so a hard kill lost the last steps and the resume restarted at the first node. Setting `durability="sync"` fixed it. The running server uses the default, so it has this exposure.
- **Not built here:** a per-agent token and cost budget beyond the call rate, a replan trace, memory.
- **Next:** use `durability="sync"` in the server, and add the stream endpoint to the C2 app.

## I10: Doctor style memory (v1 failed, v2 shipped)
- **Trigger:** doctors will make the same formatting edit again and again (for example "three times a day" to "TDS"). Memory could save that, but medical data makes memory risky, so the first question was what is safe to remember.
- **Change:** `src/medscribe/memory/`, policy in `docs/MEMORY_POLICY.md`.
  1. **What is stored:** only a doctor's formatting rules from a closed list (frequency as abbreviation or words, duration as digits or words). No free text, so no patient fact, drug or instruction can enter memory. One rule per kind, scoped to one doctor id, used only when the doctor approved it. The API (`GET/POST /c2/memory`, `POST /c2/memory/{id}/approve`, `DELETE /c2/memory[/{id}]`) needs a doctor token, and `scripts/memory_cli.py` lists and deletes.
  2. **v1, rule as a prompt hint** (tried first, then removed).
  3. **v2, rule applied by code** after extraction and validation (`apply_style`). It rewrites only an exact, known wording and leaves evidence and quote as they were. The model never sees the rules.
  4. **Short-term condensing:** for transcripts over a set number of lines, older long lines are cut short with ids unchanged and no summary line, so every cited id names an original line. Off by default, tested, not evaluated on a long consultation.
- **Eval:** Experiment 7 in `docs/EXPERIMENTS.md`. v1 on 48 dev cases, 3 runs each, memory off vs on. v2 re-scored the three saved off runs in code, with no model calls. Cost US$0.67.
- **Result:**

| | v1 off | v1 on (prompt hint) | v2 (code-applied) |
|---|---:|---:|---:|
| Medication exact recall (mean of 3) | 0.698 | 0.314 | unchanged from off (0.717, 0.679, 0.698) |
| Field recall (mean of 3) | 0.891 | 0.861 | unchanged |
| Frequency edits needed | 27.0 | 7.3 | 0 (from 25 to 26) |

- **Learned:**
  1. Asking the model to restyle collides with the evidence rule. The model wrote "TDS", the grounding check could not find it in the quote, and the value was dropped. The edit count looked better only because empty fields are not counted. A metric must count what disappears too.
  2. The safe place for formatting is code, after validation. That keeps the rule "every value is backed by a quote" intact and makes the memory impossible to poison through the model.
  3. "Edits needed 0" for v2 is true by construction. It proves nothing was lost, not that a doctor saves time. That needs real edit logs.
- **Decision:** ship v2. Memory is off unless a store is configured (`C2Services.style_memory`). The demo app and runtime do not configure one by default (A-W4-04).
- **Next:** propose rules from a doctor's repeated edits (the doctor still approves), and measure time saved with real reviewers.

## I11: Read the misses (no model calls)
- **Trigger:** I2, I3 and I6 added machinery and medication exact recall did not rise (C0 0.736, C1 0.648, C2 0.711 on 48 cases). Nobody had read the individual misses.
- **Change:** `eval/miss_taxonomy.py` sorts every medication miss in 15 saved runs into a cause. `eval/checker_v3.py` re-scores the same outputs with a fairer matcher (v2 stays the default). Detail: `docs/iter/miss-analysis.md`.
- **Eval:** saved runs of C0, C1, C2, repair v1 and repair v2 (3 each), 48 synthetic, agent-drafted dev cases. Cost US$0.
- **Result:** the recount equals every `summary.json`. Medicines exact in the raw model output are level across configs (C0 39.0, C1 40.0, C2 41.7 of 53). After the validators: C0 39.0, C1 34.3, C2 37.7. In C0, 11 of the 14 inexact medicines per run are ruler problems. 147 of 327 exact-set miss rows (45%) are `matcher_too_strict`. `said_model_missed` is 0 in all 15 runs. Under checker v3 (experimental): C0 0.943, C1 0.805, C2 0.830, repair v1 0.761, repair v2 0.837.
- **Learned:** on this set the model is rarely the weak spot (about 1 real model miss per run, dev-038). The checker, the gold slot convention (food timing in `frequency` or `instructions`) and three validator rules were. The repair loop had almost nothing to repair.
- **Caveats:** checker v3 was written after reading these same dev misses, so the dev set is partly tuned on for v3. Gold values were not reviewed by a clinician (`docs/iter/clinical-review-list.md`).
- **Next:** fix the three validator rules (I11b); settle one slot rule with a clinician; score on a held-out set.

## I11b: Three over-strict checks fixed (validators)
- **Trigger:** I11 showed C1 and C2 lose correct medicines after the model, because code removes them.
- **Change:** grounding and the numeric validator read a Hindi number word only when a count unit follows and the number equals the value's number ("ek tablet" is 1, never 2). "Up to N times a day" is a frequency, not a threshold. "Glass" is a dose unit. Words that are also English or names (char, che, chhe, pal, das) are excluded, and do, teen, panch need a Hindi unit. 50 new tests, including adversarial negatives (`tests/test_validator_fixes.py`). Detail: `docs/iter/validator-fixes.md`.
- **Eval:** replay of 6 saved raw outputs (C1 `20261206-035317-c1`, `-052657-c1`, `-052701-c1`; C2 `20261206-040843-c2`, `-040846-c2`, `-040850-c2`) through the new validators, no model calls, 48 synthetic dev cases. The "before" replay reproduces the saved scores exactly. Evidence: `docs/evidence/validator-fixes/`.
- **Result (mean of 3 replayed runs):**

| | C1 before | C1 after | C2 before | C2 after |
|---|---:|---:|---:|---:|
| Medication exact recall, checker v2 | 0.648 | 0.723 | 0.711 | 0.780 |
| Field precision | 0.857 | 0.858 | 0.849 | 0.849 |
| Field recall | 0.877 | 0.898 | 0.891 | 0.908 |
| Invented | 0 | 0 | 0 | 0 |

  79 values were restored over the 6 runs, and 0 were wrong against gold. No value that was present before is missing after.
- **Learned:** much of the C1 and C2 gap to C0 came from checks that read English only. C2 after (0.780) is above C0's saved 0.736. That is because code stopped dropping correct values, **not** because the model got better. C0 has no such validators and its raw output is unchanged.
- **Caveats:** the rules were written after reading dev misses, so the dev set is partly tuned on. Gold is agent-drafted. Semantic verification was off in the replay. No held-out result. Hinglish coverage is the listed words only.
- **Next:** decide whether spoon, cup, sachet count as dose units (no dev evidence), and whether the numeric validator should also reject a mass in `dose`.

## I12: Agent team and single agent (built, not run with a real model)
- **Trigger:** I3 called MedScribe "a workflow, not yet an agent". The capstone asks whether an agent justifies its cost. I11 said the model leaves almost nothing empty, so an accuracy gain was not expected.
- **Change:** `src/medscribe/agents/team/`. A supervisor plus three specialists (intake, medication, diagnosis and advice), each a bounded ReAct loop with its own tools. A single-agent baseline with all tools and the same budget (12 LLM calls, 80 tool calls, 60,000 input tokens, 180 s). The model proposes through `propose_field`; code checks verbatim quotes, evidence IDs, the speaker rule and the C1 validators. Merge, grounding, post-check and the doctor gate are the existing code. The supervisor's plan is one model call; its review and replan decisions are plain code. Detail: `docs/iter/agent-team.md`.
- **Eval:** planned as Experiment 10 (E1): 48 dev cases, 3 repeats, `gpt-4.1-mini`. **Not run with a real model.** Every OpenRouter call returned `402 Insufficient credits`, so nothing was spent (US$0). A failed call is counted as a failed run, not a crash. Offline: 59 tests (`tests/team/`) and a gold-replay "oracle" (a perfect proposer replayed from the gold answers) on 48 cases.
- **Result:** **not run with a real model.** The oracle is not a model result. After I11b it gives medication exact recall 0.830 (0.736 before the fix) with 0.208 proposals rejected per case (0.438 before), 0 failed runs, 0 denied calls, 0 invented. Evidence: `docs/evidence/agent-oracle/`, `docs/evidence/agent-oracle-after-validator-fixes/`.
- **Learned:** the checks inside `propose_field` are the same validators C1 applies after the model. Moving them into the tool turns a silent drop into an error the agent can see. Fixing them once (I11b) lifted the ceiling for the agents and for C1 and C2 together.
- **Not claimed:** that the team or the single agent beat, or lost to, C0, C1 or C2. No cost, latency or accuracy number for the agents exists. The agent team is not wired into the web demo or the Agent view; the demo shows the fixed workflow with the repair loop.
- **Next:** add credits, pin one SHA, run `agent_single`, `agent_team` and `agent_team_noreplan` against C0 (rough cost US$2 to US$4, from prompt size, not measured).

## I13: Planning and replanning (built, not run with a real model)
- **Trigger:** the guide asks for a plan the user can see and a replan when a tool result contradicts it.
- **Change:** a typed `Plan`; a supervisor review that reads hand-offs and tool results; one replan per run for three triggers (unrecognised medicine, record conflict, open question); a `ReplanEvent` that keeps the plan before and after.
- **Eval:** deterministic tests force each trigger with scripted answers. Oracle replay on 48 dev cases: `unrecognised_medicine` fired in 17 (before and after I11b). The synthetic formulary has 12 entries. **No real-model replan trace exists.** The one trace (`docs/evidence/agent-replan/trace.json`, dev-012) has scripted model text; the formulary lookup, tool gate, validators, supervisor decision and plan change are the real code.
- **Result:** not run with a real model. In the oracle replay (before I11b) replan on used 4.667 LLM calls per case against 4.312 with replan off. The replanned step only sets a flag, so it changes no value.
- **Learned:** the trigger depends on formulary coverage. The record-conflict trigger cannot fire on dev cases (no patient ID), so it is tested offline only.
- **Next:** find a firing replan with a real model; give some dev cases a patient ID and record.

## I14: Approval resumes the graph (engineering, no eval)
- **Trigger:** the approve route checked the hash and wrote the database, but never resumed the LangGraph `interrupt()`. The graph stayed parked at the gate and its checkpoint never said approved (I7, I9 gap).
- **Change:** `approve`, `reject` and `return` resume the same thread with `Command(resume=decision)` and `durability="sync"`, after the store applies the decision. The gate re-checks the content hash against the review package the graph holds. A valid `edit` writes the edited package into the graph state, so an approval for old content cannot complete it. A refused decision leaves the graph waiting. Detail: `docs/iter/safety-demos.md`, `docs/VIVA_DEMOS.md`.
- **Eval:** none. 38 tests in `tests/c2/test_approval_resume.py` and five offline demos (`uv run python scripts/run_demos.py` printed `5 of 5 demos passed`).
- **Learned:** the first gate raised on a bad decision. LangGraph saved the error with the checkpoint, so every later resume on that thread failed, even a correct one. The gate now asks again instead of raising.
- **Not verified:** the Postgres checkpointer (only memory and SQLite were run); a hard kill between the store write and the graph resume (the store says approved, the graph still waits, no reconcile route); a server killed during the first run.

---

## Not built in this capstone window (honest scope)
These are in the official capstone guide and are not done yet. Each has a reason and a next step. Say this plainly in the viva.

| Area | Status | Why | Next step |
|---|---|---|---|
| Multi-agent team vs single agent (E1) | Built and tested offline, **not run with a real model** (I12) | OpenRouter returned 402 on every call, so the comparison could not be measured. Not in the web demo | Add credits, run E1 on one pinned SHA, report both checkers |
| Reflexion improvement loop with human-reviewed lessons (E3) | Not built | Needs held-out cases and human review first | Build after the held-out set exists |
| Memory with patient facts, auto-proposed rules, expiry, doctor screen | Not built | Medical data makes memory risky; only doctor formatting rules are stored (I10) | Propose rules from repeated edits; measure with real reviewers |
| Retrieval on a real formulary | Partly built (I8) | Built and measured on a 12-entry synthetic formulary, where there was no headroom | Re-run on a real formulary with queries from doctors |
| LLM judge with Cohen's kappa | Not built | Needs 20+ human labels | Team labels, then calibrate |
| Vector-store service, Grafana stack run, failed-CI demo, clean-machine doc | Not built | Time | See `docs/CAPSTONE_REQUIREMENTS.md` for the current status |
| Streaming on the C2 app | Demo app only | The demo app streams node events; the C2 app has no stream endpoint | Add `GET /c2/draft/stream` |
| Held-out set (40+ cases written by people) | Not built | Must be written by people, not agents | Healthcare teammate, using `eval/golden/heldout/HOWTO.md` |
| Plan object and replan (I13) | Built and tested offline. **No real-model replan trace** | Needs the real-model runs that I12 could not do | Find a firing replan with a real model |
| Tool-choice step in the repair loop | Not built | Deadline; the repair loop showed no gain to build on (I6) | Add if repair is revisited |
| Model-based injection classifier, non-English injection rules | Not built | Deadline; the independent red team shows the gap (I7) | Add, then re-test on a new independent set |
| Langfuse export; run of the Prometheus and Grafana stack | Not built | Deadline; config files exist and parse | Bring up the compose stack and check the dashboard |
| LLM-based retrieval rerank in the running app | Not wired | Only the retriever class and the retrieval eval use it (I8) | Wire behind a flag if brand names matter |

## How to use this in the viva
1. Start with I0 and the first score. Say the score looked weak and why we did not blame the model.
2. Show I1: same outputs, higher score. That is the point about measurement.
3. Show I2 and I3 as "we tried two obvious improvements and the evals told us they were not enough". That is honest and it is what drove I5 onward.
4. Show I5: the 48-case set changed the story. Then I6 (repair: no gain, and why the first version hurt), I7 (guardrails: our own red team said 0% leaks, the independent one did not), I8 (retrieval: no headroom on a 12-drug formulary), I10 (memory: the prompt version lost values, the code version is lossless). I9 is engineering and has no eval.
5. Then I11 and I11b (the model was rarely the weak spot; code dropped correct values), I12 and I13 (the team and the plan are built and tested offline but **not run with a real model**), and I14 (approval now resumes the graph).
6. Close with the Not built table: what is not done, why, and the next step. Do not claim a held-out result, a team-of-agents result or lessons learned by a Reflexion loop. None exists.
7. For the eight viva questions, use the cheat sheet in `docs/architecture/index.html`.
