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
| I5 | Stronger ruler | 10 cases is too few to trust small differences | 48 dev cases (agent-drafted), `--repeats` with pass^k, JSONL traces, `/metrics`, CI gate, Prometheus and Grafana config | On 48 cases (1 run each): C0 medication exact 0.736, C1 0.642, C2 0.698. Precision 0.845 / 0.854 / 0.850 | The bigger set reversed the 10-case story: C1 and C2 are not better than C0 on medications. |
| I6 | Repair loop | Filled in when finished | | | |
| I7 | Guardrails and approval | Filled in when finished | | | |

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
- **Eval:** one run each (3 repeats were not run, to save time). Runs `20261206-035317-c0`, `20261206-035317-c1`, `20261206-035318-c2`. Cost about US$0.32 in total.
- **Result (48 cases):**

| Metric | C0 | C1 | C2 |
|---|---:|---:|---:|
| Field precision | 0.8453 | 0.8538 | 0.8502 |
| Field recall | 0.9264 | 0.8784 | 0.8896 |
| Medication exact recall | 0.7358 | 0.6415 | 0.6981 |
| Invented rate (final) | 0 | 0 | 0 |
| Median latency (s) | 7.9 | 9.6 | 11.5 |
| p95 latency (s) | 12.6 | 28.4 | 22.3 |
| Cost per case (US$) | 0.00175 | 0.00264 | 0.00235 |

- **Learned:** on the harder set C0 is the best on recall and medication exact recall, and C1 and C2 cost more and are slower. The earlier "C1 is a bit better" came from 10 easy cases. With one run each we cannot say whether C1 vs C0 is signal or noise. Medication exact recall (about 0.64 to 0.74) is the clear weak spot.
- **Next:** I6, a bounded repair step aimed at medication fields.

<!-- The implementation agent appends I5, I6 and I7 below as each one finishes.
     Copy the structure above: Trigger, Change, Eval (run folder), Result, Learned, Next.
     Use only numbers from a saved run. If a change did not help, say so. -->

---

## Not built in this capstone window (honest scope)
These are in the official capstone guide and are not done yet. Each has a reason and a next step. Say this plainly in the viva.

| Area | Status | Why | Next step |
|---|---|---|---|
| Multi-agent team vs single agent (E1) | Not built | Needed more than the time available | Supervisor + 3 specialists (history, medication, diagnosis and advice), same tools and budget as a single ReAct baseline |
| Reflexion improvement loop with human-reviewed lessons (E3) | Not built | Needs held-out cases and human review first | Build after the held-out set exists |
| Long-term and short-term memory | Not built | Medical data makes memory risky; policy first | Doctor-scoped style preferences only, no patient facts |
| Retrieval upgrades (RRF, reranker, query rewriting, Recall@5) | Not built | Formulary search works; gain not yet measured | 30+ labelled queries, change one thing at a time |
| LLM judge with Cohen's kappa | Not built | Needs 20+ human labels | Team labels, then calibrate |
| Hooks, stop-and-resume demo, streaming, vector-store service, Grafana alerts | Partly or not built | Time | See `docs/CAPSTONE_REQUIREMENTS.md` for the current status |
| Held-out set (40+ cases written by people) | Not built | Must be written by people, not agents | Healthcare teammate, using `eval/golden/heldout/HOWTO.md` |

## How to use this in the viva
1. Start with I0 and the first score. Say the score looked weak and why we did not blame the model.
2. Show I1: same outputs, higher score. That is the point about measurement.
3. Show I2 and I3 as "we tried two obvious improvements and the evals told us they were not enough". That is honest and it is what drove I5 onward.
4. Show I5 to I7 as the changes that responded to those findings.
5. End with the table above: what is not done and what we would do next.
