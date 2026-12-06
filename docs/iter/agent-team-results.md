# E1 results: does the agent justify its cost? (I12, I13)

> **Read the last section too.** The oracle rows below were produced on the code before `validator-fixes` (I11b) was merged. That change loosened exactly the rules that rejected proposals here, so the oracle numbers moved. The refreshed numbers are in "Update after validator-fixes was merged" at the end. **E1 itself (real model, single agent against team) was not run**: see the status paragraph.

All data is synthetic, agent-drafted dev cases (48 cases, 53 gold medicines). There is no held-out result. Design: `docs/iter/agent-team.md`.

## Status in one paragraph
**The real-model runs were not done, so E1 has no answer yet.** Every OpenRouter call returned `402 Insufficient credits`. I checked twice; a 3-token call failed too, while the key's own `/auth/key` endpoint reported US$0.659 of a US$5 limit remaining (the account balance, not the key limit, is empty). The brief said to wait and retry once; I did. Nothing was spent (US$0 of the US$10 cap). What exists: the full agent code, 59 offline tests, the comparison tool, and an offline **gold-replay** ("oracle") run that exercises the real tools, gate, validators, merge, supervisor and replan on all 48 dev cases with a scripted stand-in for the model. The oracle shows what the code does. It says nothing about what a model does. Every cell below that needs a model says "not run".

One thing the failed smoke test did show (5 dev cases, `agent_single`, real client, 402 on every call): each run ended `llm_error`, was counted as a **failed run** (`ok=False`, scored as empty), did not crash, and cost US$0. So failed runs are counted, as required.

## E1 table (checker v2 default; v3 experimental, tuned on these dev cases)
Rows `c0` and `c2` are the saved 48-case runs (3 runs each, same cases, `openai/gpt-4.1-mini`, copied from `docs/evidence/20261206-035317-c0`, `-052655-c0`, `-052659-c0`, `-040843-c2`, `-040846-c2`, `-040850-c2`). They ran on an older SHA, so they are reference rows, not a pinned-SHA comparison. Spread is min to max over the 3 runs. v3 for the saved rows is from `docs/evidence/miss-analysis/checker_v3.txt` (mean).

| config | field P | field R | med exact v2 | med exact v3 | invented | cost US$/case | latency s median / p95 | failed | LLM / tool calls per case | budget runs out |
|---|---|---|---|---|---|---|---|---|---|---|
| c0 (saved) | 0.842 (0.839 to 0.845) | 0.928 (0.925 to 0.931) | 0.736 (0.736 to 0.736) | 0.943 | 0 | 0.0018 | 7.9 / 12.9 | 0 | 1 (+ retry) / 0 | n/a |
| c2 (saved) | 0.849 (0.846 to 0.852) | 0.891 (0.888 to 0.894) | 0.711 (0.698 to 0.717) | 0.830 | 0 | 0.0021 | 11.3 / 20.6 | 0 | n/a | n/a |
| agent_single | not run | not run | not run | not run | not run | not run | not run | not run | not run | not run |
| agent_team | not run | not run | not run | not run | not run | not run | not run | not run | not run | not run |
| agent_team, replan off | not run | not run | not run | not run | not run | not run | not run | not run | not run | not run |

Rough cost estimate for the missing runs, from prompt size only, **not measured**: the rendered prompts are 0.7k to 1.4k tokens each. If each agent needs 1 to 3 calls, one team case is about 6 to 12 calls of 1.4k to 2.5k input tokens and a few hundred output tokens, which I estimate at US$0.004 to US$0.01 per case on gpt-4.1-mini. Four configs x 48 cases x 3 repeats would then be about US$2 to US$4. Treat this as a guess until a 5-case smoke run gives a real number.

### Oracle rows (offline, gold replay, NOT a model result)
Committed: `docs/evidence/agent-oracle/summary_oracle_*.json`, `compare.md`. One repeat (the replay is deterministic).

| config | field P | field R | med exact v2 | med exact v3 | invented | failed | LLM / tool calls per case | proposals rejected per case | runs with a rejection |
|---|---|---|---|---|---|---|---|---|---|
| oracle, agent_single | 1.000 | 0.898 | 0.736 | 0.736 | 0 | 0 | 1.312 / 15.333 | 0.438 | 15 of 48 |
| oracle, agent_team | 1.000 | 0.898 | 0.736 | 0.736 | 0 | 0 | 4.667 / 15.708 | 0.438 | 15 of 48 |
| oracle, agent_team, replan off | 1.000 | 0.898 | 0.736 | 0.736 | 0 | 0 | 4.312 / 15.333 | 0.438 | 15 of 48 |

Read this as "what a perfect proposer would get through this code": the value the gold answer holds, quoted from its cited line, then checked. The call counts are a lower bound (each loop needed one turn because nothing was rejected twice and no model was unsure).

## Per section
Real models: not run. Oracle (gold replay through the checks), field precision and recall pooled over 48 cases, same for single and team:

| config | intake sections | medications | diagnosis, investigations, advice, follow-up |
|---|---|---|---|
| oracle, single and team | P 1.000 / R 0.858 | P 1.000 / R 0.908, exact 0.736 | P 1.000 / R 0.966 |

A perfect proposer loses 14% of intake fields, 9% of medication fields and 3% of the plan fields before the doctor sees them. Where it goes is below. `python -m medscribe.agents.team.compare` makes the same table for real runs, with spread over repeats.

## Trajectory checks
Real runs: not run. Oracle: both pipelines ended every agent loop by `finish` (48 of 48 single, 161 of 161 team loops), 0 budget exhaustions, 0 repeated-call loops, **0 denied calls**. Denial itself is tested in `tests/team/test_foundation.py` (a diagnosis specialist calling `lookup_formulary`, a medication specialist calling `get_patient_record`, the supervisor calling `propose_field`: all denied, logged, and the tool never ran).

## What the offline run did show
1. **The rule checks inside `propose_field` reject perfect proposals in 15 of 48 cases** (21 proposals, `docs/evidence/agent-oracle/tool_rejections.json`):

   | Reason from the C1 validators | Count |
   |---|---:|
   | numeric value or unit absent from the quote (Hinglish "ek tablet", "paanch din"; dev-043 "1 tablet" never said) | 8 |
   | meal timing assigned to frequency; keep it in instructions | 5 |
   | frequency pattern absent from the quote (Hinglish, "as needed") | 3 |
   | numeric threshold assigned to frequency ("up to three times a day") | 2 |
   | threshold operator or number differs from the quote | 1 |
   | "1 glass" does not belong to dose | 1 |
   | route not explicitly supported | 1 |

   These are the same Hinglish, "up to N times", "glass" and slot-convention rules that `miss-analysis` found drop correct values in C1 and C2. In C1 they drop silently. In the agent they come back as an error, so a real model has a chance to move "after food" to `instructions`. It cannot fix the Hinglish cases (the quote must stay verbatim, and the number check reads digits). Whether feedback recovers values is the open question E1 would answer.
2. **Medication exact recall for a perfect proposer is 0.736, the same as C0's saved runs** (39 of 53). Both numbers are limited by the same slot convention and the same validators, not by what is said.
3. **The replan trigger "unrecognised medicine" fires in 17 of 48 cases** (35%). The synthetic formulary has 12 entries, and 18 of the 53 gold medicines have no candidate. With replan on, the team used 4.667 LLM calls per case against 4.312 with replan off (17 extra calls over 48 cases, +0.354 per case, in this idealised replay). The step only sets a flag, so it cannot change accuracy; it adds calls. With a larger formulary it would fire less.
4. **Whole-line quotes make grounding drop 47 gold values** (19 "quote does not contain enough of the extracted value", 17 "disagree about negation", 11 "number absent from its quote"). I did not analyse this further; it comes from how the oracle quotes (the whole line) and from paraphrased gold values. It is not evidence about a model.

## The one replan trace
No real-model replan exists (no model ran). The trace below is from the oracle on real dev case **dev-012**: the model text is scripted, **the formulary lookup, tool gate, validators, supervisor decision and plan change are the real code**. Raw file: `docs/evidence/agent-replan/trace.json`.

```
dev-012  "I am prescribing nitrofurantoin 100 mg, one capsule twice a day for five days." (u07, doctor)
 1 plan                         model plan (scripted): 3 steps, 1 expected medicine
 2 intake_specialist            5 fields proposed, 0 rejected, 1 LLM call, 6 tool calls, finish
 3 medication_specialist        lookup_formulary("Nitrofurantoin") -> 0 candidates
                                5 fields proposed, 0 rejected, 1 LLM call, 6 tool calls, finish
 4 diagnosis_advice_specialist  3 fields proposed, 0 rejected, 1 LLM call, 3 tool calls, finish
 5 supervisor_review            TRIGGER unrecognised_medicine: "formulary returned no candidate for:
                                Nitrofurantoin (medications[0].medicine_name)"
                                plan v1 (3 steps) -> v2 (4 steps); new step s4 owner medication_specialist,
                                added_by replan, goal "Re-read the lines around each unrecognised medicine
                                and flag it for the doctor. Keep the doctor's spelling..."
 6 replan_step                  1 LLM call, 1 accepted, 0 rejected, finish
 7 merge                        13 proposed fields -> 3 dropped by the C1 checks; ok
 8 team_report, then the approval gate (waits for a doctor)
result: medications[0].medicine_name = "Nitrofurantoin", flag needs_doctor_check, evidence u07
```
Real-model search for a firing replan (run the 48 cases once and look): **not done**.

## Spend ledger
| Item | Source | US$ |
|---|---|---:|
| 5-case smoke, agent_single | 402 on every call | 0 |
| Oracle runs (3) | no model | 0 |
| **Total of US$10 cap** | | **0** |

## Verdict (plain language)
**Not answerable from data yet.** What I can say without a model run: (a) the design gives control and traceability the fixed workflow does not have (typed steps, a permission matrix, a plan the doctor can see, a recorded replan); (b) it costs more calls (4.7 against 1.3 per case even in the idealised replay, against 1 for C0); (c) the miss analysis predicts no accuracy gain on medication, and nothing here contradicts that; (d) the most likely real effect of the agents is through the rule-check feedback in `propose_field` (item 1 above), which the oracle cannot test. I will not guess a number. E1 is a negative or flat result until a run says otherwise.

## Failure modes seen
- Provider failure (402): handled, counted as a failed run, no crash.
- Rule checks and gold conventions disagree (item 1): five meal-timing rejections are the slot convention the miss analysis called inconsistent.
- Formulary too small: a noisy replan trigger (item 3).
- Not seen, because no model ran: loops, wasted retries, plan-quality problems, parse errors.

## Draft ITERATIONS entries (for viva-story, after real numbers replace "not run")
## I12: Agent team versus a single agent
- **Trigger:** `docs/ITERATIONS.md` I3 calls MedScribe "a workflow, not yet an agent". The capstone asks whether an agent justifies its cost. I11 said the model leaves almost nothing empty, so a gain was not expected.
- **Change:** a supervisor plus three specialists (intake, medication, diagnosis and advice), each a bounded ReAct loop with its own tools, and a single-agent baseline with all tools and the same budget (12 LLM calls, 80 tool calls, 60,000 input tokens, 180 s). The model proposes through `propose_field`; code checks verbatim quotes, evidence IDs, the speaker rule and the C1 validators. Merge, grounding, post-check and the doctor gate are the existing code.
- **Eval:** 48 synthetic, agent-drafted dev cases, 3 repeats, `gpt-4.1-mini`. **Not run** (OpenRouter 402). Offline gold replay on 48 cases: 0 failed runs, 0 denied calls, 0 invented.
- **Result:** not run. Offline: a perfect proposer reaches medication exact recall 0.736, the same as C0, because the checks and slot convention bind first.
- **Learned (offline):** moving the C1 validators into the tool turns silent drops into errors the agent can see; 21 gold proposals are rejected in 15 cases.
- **Next:** add credits, run the four configs on one pinned SHA, report both checkers and the spread.

## I13: Planning and replanning
- **Trigger:** the guide asks for a plan the user can see and a replan when a tool result contradicts it.
- **Change:** a typed `Plan`; a supervisor review that reads hand-offs and tool results; one replan per run for three triggers (unrecognised medicine, record conflict, open question); a `ReplanEvent` with the plan before and after.
- **Eval:** offline tests force each trigger with scripted answers. Gold replay on 48 dev cases: the unrecognised-medicine trigger fired in 17 (the synthetic formulary has 12 entries). No real-model replan trace.
- **Result:** replan on used 4.667 LLM calls per case against 4.312 off in the replay; the replanned step only flags, so it changes no value.
- **Learned:** the trigger depends on formulary coverage; a record-conflict trigger cannot fire on dev cases (no patient ID).
- **Next:** find a real-model replan; give some dev cases a patient ID and record to test trigger b with a model.

## Draft EXPERIMENTS entries
## Experiment 10: agent team versus single agent (E1, I12)
- Planned: 48 dev cases x 3 repeats for `c0`, `agent_single`, `agent_team`, `openai/gpt-4.1-mini`, one pinned SHA, checkers v2 and v3.
- Status: **not run**. OpenRouter returned 402 on every call. Cost US$0. Running total unchanged at 3.945.
- Offline only: gold replay of both agents on 48 cases (`docs/evidence/agent-oracle/`): 0 failed, 0 invented, med exact 0.736 (v2 and v3), 21 proposals rejected by the rule checks in 15 cases.

## Experiment 11: replan on versus off (I13)
- Planned: `agent_team` against `agent_team_noreplan`, same settings.
- Status: **not run**. Offline gold replay: trigger fired in 17 of 48 cases; LLM calls per case 4.667 with replan, 4.312 without. Cost US$0.

## Next steps
1. Add OpenRouter credits. 2. `git rev-parse HEAD` and write it down; run `uv run python -m medscribe.agents.team.smoke --pipeline agent_team --first 5` and read the traces (`scripts/show_trace.py`). 3. Run the four commands in `agent-team.md`. 4. `compare` for the tables. 5. Copy each `summary.json` to `docs/evidence/agent-<run>/`. 6. If `validator-fixes` has merged, run once more on the new SHA and report both.

## Update after validator-fixes was merged (offline oracle, re-run on `dev`)

`docs/iter/validator-fixes.md` (I11b) made three rules less strict: Hindi number words in the grounding number check, "up to N times a day" as a frequency, and "glass" as a dose unit. The oracle goes through those rules, so it was re-run on `dev` after the merge with the same commands, no model call, US$0:

```
uv run python -m medscribe.agents.team.oracle --pipeline agent_single --out /tmp/oracle_after
uv run python -m medscribe.agents.team.oracle --pipeline agent_team   --out /tmp/oracle_after
```
Summaries are committed in `docs/evidence/agent-oracle-after-validator-fixes/`. One repeat (the replay is deterministic). **This is still not a model result.** It is what a perfect proposer gets through this code.

| Perfect proposer (oracle), 48 dev cases | before validator-fixes | after validator-fixes |
|---|---:|---:|
| field precision | 1.000 | 1.000 |
| field recall | 0.898 | 0.920 |
| medication exact recall (checker v2) | 0.736 | 0.830 |
| proposals rejected per case | 0.438 | 0.208 |
| runs with at least one rejected proposal | 15 of 48 | 10 of 48 |
| runs with a replan (agent_team) | 17 | 17 |
| invented values, failed runs | 0, 0 | 0, 0 |

Single and team give the same numbers, as before. Two sentences above are now out of date: "Medication exact recall for a perfect proposer is 0.736, the same as C0's saved runs" (it is now 0.830), and the count of 15 runs with a rejection (now 10). The per-reason table of rejections was not regenerated; the five remaining runs with no rejection left are the ones that the three loosened rules covered. Checker v3 was not recomputed for the oracle.

What this adds to the story: the checks inside `propose_field` are the same checks the C1 pipeline applies after the model. Fixing them in one place lifted the ceiling for the agents and for C1 and C2 together (C1 0.648 to 0.723, C2 0.711 to 0.780 in the I11b replay).

