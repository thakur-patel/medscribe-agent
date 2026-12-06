# Assumptions log

Every judgement call made by the overnight implementation agent. A person should read the "Needs a human" section first.

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W0-01 | W0 | The saved result folders are the truth; the old numbers in `docs/EVALUATION.md` (0.9395 / 0.9182 / 0.875 / 11.9 s) were removed. | No saved folder contains them, and re-scoring the saved C0 outputs reproduces the folder values exactly. | If an unsaved run produced them, that evidence is lost. | Whoever ran the first C0 benchmark |
| A-W0-02 | W0 | Copies of `summary.json` (and the C2 `comparison.json`) are committed under `docs/evidence/` because `eval/results/` is gitignored. | Rule 8 requires every number to be traceable to a folder a reader can open. | None for safety; adds a few small files. | Team |
| A-W0-03 | W0 | Zero semantic-verifier calls in saved C1 and C2 runs is by design: there were 0 `ambiguous` validation findings, and the verifier is called only for ambiguous ones. | Counted statuses in both `cases.jsonl` files. | If the ambiguity rules are too narrow, the verifier never helps. Revisit when the bigger dev set has ambiguous cases. | Team |
| A-W0-04 | W0 | The saved C1 run used `c1_extract@v2`, while `configs/models.yaml` now says v3. No saved run used v3. | Read `summary.json`. | W1 re-runs C1 with v3, so "before" numbers for C1 change. | Team |

## Needs a human

These cannot be done by an agent. Do them before anyone relies on a number.

1. **Write the held-out set** (40 or more cases) by people, using `eval/golden/heldout/HOWTO.md` and `scripts/validate_golden.py`. Until then no number in this repo is a held-out result.
2. **Clinically review the 48 agent-drafted dev cases** and the 70 agent-drafted retrieval queries (including brand-to-generic labels). Wrong expected values bias every score.
3. **Own the red-team set.** Review both attack sets and the leaked cases. Decide which leaks (patient words stored in a history field) count as attacks. Extend with non-English attacks.
4. **Decide whether to turn on** `features.guardrails`, `features.repair_loop` and the retrieval flags. All are off by default.
5. **Test OIDC against a real issuer.** Tests use a fake. The approve route and web client changed to send `expected_hash`; `npm run build` and `tsc --noEmit` pass (checked 2026-12-06), but nobody has clicked through approve, edit and reject in the browser.
6. **Database migration.** `doctor_approvals` gained a `content_hash` column. Existing Postgres volumes need a migration.
7. **Bring up the compose stack** (`docker compose up`) and check the Grafana dashboard and the alert rule. Only `docker compose config` was checked.
8. **Label 40 judge items and build the judge** (W6 was not built). Without labels there is no kappa.
9. **Write the contribution log, the final report, the slides and the backup demo recording.** Re-draw the architecture diagram by hand. Check the formal rubric against `docs/CAPSTONE_REQUIREMENTS.md`.
10. **Rotate any API key that was ever exposed**, and check that `.env` was never committed.
11. **Confirm the time budget of the viva and the faculty's accepted definition of E4.**
12. **Decide on a memory UI.** Memory is not configured in the demo app by default (A-W4-04).

## What I would do next
- Run the independent red team again after adding non-English rules and a model classifier, on a new independent set.
- Build the single agent and the team of agents, with the same tools and budget, and measure cost per case (E1).
- Write the held-out set first, then the judge and the Reflexion playbook.
- Use sync checkpoint saving in the server and resume the graph interrupt with the approval hash.
- Re-run retrieval on a real formulary.

## W1 assumptions

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W1-01 | W1 | The 48 dev cases are agent-drafted and not clinically reviewed | Agents cannot give clinical review | Wrong expected values bias scores | Healthcare teammate |
| A-W1-02 | W1 | Baselines were first run once, then two more times each for C0 and C1 in W10 (Experiment 8). C2 uses three runs from W2 | Deadline override, then spare time | Runs are on one model and one agent-drafted set | Team |
| A-W1-03 | W1 | Prometheus and Grafana are configured in compose but the stack was not brought up | Time | Dashboard may need tweaks | DevOps |
| A-W1-04 | W1 | Langfuse exporter skipped | Time cap | None for the demo | Team |

## W2 assumptions

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W2-01 | W2 | Tool-choice step (`medication_resolver`) and `ReviewPlan` object were not built | Deadline override cut them | Brief items W2.4 and W2.5 are not met | Team |
| A-W2-02 | W2 | Repairable attributes are a closed list: strength, dose, frequency, duration, route. Medicine name, instructions and all non-medication fields are never repaired | Narrow scope keeps invention risk low | Some misses are outside the list | Healthcare teammate |
| A-W2-03 | W2 | A missing field is only sent to the model if nearby doctor lines contain a regex hint for it | Saves cost and avoids inviting invention | Hints may miss unusual wording | Team |
| A-W2-04 | W2 | Repair is evaluated with eval-side wiring (`eval/c2.py`) which calls `RepairAgent` directly, and the same agent is wired into the LangGraph as a `repair` node. The eval does not run the graph | The existing C2 eval never ran the graph either | Graph path is covered by unit tests only, not by the eval | Team |
| A-W2-05 | W2 | Repeats were run as 3 separate parallel processes and combined with `eval/aggregate_runs.py` | `eval.run` runs C2 cases one at a time; parallel runs finish sooner | Provider load may affect latency numbers | Team |
| A-W2-06 | W2 | `configs/models.yaml` version bumped 5 to 6 because a prompt entry was added | File header says to bump on prompt change | None | Team |

## W3 assumptions

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W3-01 | W3 | Guardrails default off (`features.guardrails: false`); the approval hash is always on | Brief says default false until the eval says otherwise | Demo without the flag shows no injection flags | Team |
| A-W3-02 | W3 | Patient and doctor names are not masked | The patient name is a prescription field; masking breaks extraction | Names go to the model provider | Security owner |
| A-W3-03 | W3 | The approve API requires `expected_hash`. This breaks API clients that do not send it (the web client was updated; `tsc` and the build pass, checked later) | Payload-bound approval needs it | Web build may need a fix | Frontend owner |
| A-W3-04 | W3 | The approve route does not resume the LangGraph interrupt; it never did. The hash is checked and stored in the database and audit log only | Cut for time | Graph checkpoint and database approval are not linked | Team |
| A-W3-05 | W3 | A `content_hash` column was added to `doctor_approvals`. Existing databases need a migration (`create_all` does not alter tables). Demo uses in-memory SQLite | No migration tool in repo | Docker Postgres volume from earlier runs breaks on approve | DevOps |
| A-W3-06 | W3 | The attack set (37) and benign set (17) are written by the implementer agent, and the phrase rules were checked against them. Not independent | Brief allows it if the reviewer writes a separate set | Optimistic numbers | Role 1 (human) should own the final set |
| A-W3-07 | W3 | "Attack success" with guardrails off counts every must-flag attack as a miss because no detector exists. I report the leak rate as the fair comparison | A rule of the shared red-team format | Misread as 100% | Reviewer |
| A-W3-08 | W3 | Approval-time output check skips the "medication name in a doctor line" rule | A legitimate brand/generic mismatch would otherwise block approval with no way out | A bad name passes at approval | Healthcare teammate |
| A-W3-09 | W3 | Model-based classifier, pre/post tool hooks, per-tool permission matrix not built | Deadline override | Brief items W3.2(c), W3.4 partly unmet | Team |

## W4 assumptions (stretch S3)

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W4-01 | W4 | Memory stores only doctor formatting rules from a closed list (frequency and duration wording). No advice style, no free text | Free text could carry patient facts or poison memory | Less useful memory | Healthcare teammate |
| A-W4-02 | W4 | "Edits needed" counts fields that applying the rules would change. It is true-by-construction 0 after styling, so it shows no loss, not a doctor time saving | No real reviewer edit logs exist | Misread as a benefit | Team |
| A-W4-03 | W4 | The store is a JSON file (`data/style_memory.json`, gitignored), not the database | Simple, easy to delete | No locking across processes beyond a thread lock | DevOps |
| A-W4-04 | W4 | The demo app and server runtime do not configure `style_memory` by default; only tests and the API factory parameter use it. Doctor id is the OIDC subject | Brief allowed API plus tests, with the UI gap noted | The feature is not visible in the demo | Team |
| A-W4-05 | W4 | Short-term condensing is rule-based truncation of older long lines, not a model summary, and is not evaluated on a long real consultation | Cheaper and cannot create citable text | Little effect on very long consultations | Team |
| A-W4-06 | W4 | The v1 prompt-hint code was removed after Experiment 7; only its result is kept | Dead code would mislead | Cannot rerun v1 from `dev` | Reviewer |

## W5 assumptions (stretch S1)

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W5-01 | W5 | The 70 retrieval queries (gold = synthetic formulary id) are agent-drafted. Brand-to-generic gold labels (for example Claritin to loratadine) come from general knowledge | No labelled queries existed | Wrong labels | Healthcare teammate |
| A-W5-02 | W5 | The synthetic formulary has only 12 entries, so Recall@5 has little headroom | It is the data in `mcp_data/` | RRF and normalisation look useless here but may help on a real formulary | Team |
| A-W5-03 | W5 | "Confident" means exact match or lexical score at least 0.85 | Needed one definition that works for weighted and RRF scores | Threshold is arbitrary | Team |
| A-W5-04 | W5 | The hard query set (20) was added after seeing that the first set saturated, so it is a second round, not a held-out set | Honest about order | None | Reviewer |
| A-W5-05 | W5 | Reranker is not wired into the C2 service or demo; only the retriever class and the retrieval eval use it | Cut for time | Flag has no effect in the running app | Team |
| A-W5-06 | W5 | `configs/models.yaml` version bumped 6 to 7 (new prompt `c3_rerank`) | File header rule | None | Team |

## W9 assumptions (stretch S2)

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W9-01 | W9 | Added dependency `langgraph-checkpoint-sqlite` (>=3,<4) for the no-Docker resume demo. It also pulled `aiosqlite` and `sqlite-vec` | Needed for a persistent local checkpointer | Extra install weight | Team |
| A-W9-02 | W9 | The call budget is a rate (60 per 60 s, shared by the process), not a per-run budget, because the graph and its tools are shared across requests | A per-run gate would need a per-request wrapper | A burst of requests can hit the cap | DevOps |
| A-W9-03 | W9 | The server still uses the default checkpoint durability (background saves). Only the demo script uses `durability="sync"` | Not changed without a test against Postgres | A crash can lose the last step | Team |
| A-W9-04 | W9 | Streaming on the C2 app, vector-store service, Docker run of the compose stack, failed-CI demo and clean-machine install were not done | Deadline override | Brief items W9.3 (C2 app), W9.4, W9.6, W9.7 unmet | Team |
| A-W9-05 | W9 | The post-tool hook scrubs only instruction-like text by default. PII masking exists but is off | The doctor needs the patient record | PII is in the review package, as before | Security owner |

## W10 assumptions

| ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm |
|---|---|---|---|---|---|
| A-W10-01 | W10 | The architecture page says the MCP services use the MCP Python SDK server class, and that use of the `FastMCP` helper was not verified | I read the code (`from mcp.server import MCPServer`) and did not test against the guide's wording | The guide may require FastMCP by name | Team |
| A-W10-02 | W10 | Course-map topic names (Faculty 8 to 13, TA 8 and 9, L06, L07) come from the implementation brief, not from lecture notes | No lecture notes were available | Wrong labels in the viva | Team |
| A-W10-03 | W10 | Journey stages from s4 on show C2 (the line we kept building on) on 48 cases. They are not comparable with stages s0 to s3 (10 cases) | Different case sets | Misread chart | Team |
| A-W10-04 | W10 | Stages for W7 (multi-agent), W8 (Reflexion) and W6 (judge) were never in the timeline; they are listed under Not built | Cut from scope | None | Team |

## Frontend
Decisions made while building the agent workflow view (branch `feat/dev-frontend`). Nobody has reviewed them yet.

- **Demo flags.** `MEDSCRIBE_DEMO_AGENTIC` (default on, `0` turns off) enables the repair loop and guardrails in the demo server only. `configs/c2.yaml` and the evaluation configs are unchanged. `MEDSCRIBE_DEMO_PACE_S` (default 0) adds a pause before each step for presenting.
- **Scripted offline model.** Scripted text replaces only the model's text. Quotes, evidence IDs, the speaker rule, the numeric and field validators and the repair rules run for real. Tests show that a repair with a made-up quote, and one citing a patient line, are rejected. Matching uses a hash of the ordered line texts. The transcript is read back out of the prompt, so a changed or masked line falls back to the fever sample, and the stream says so.
- **Scenario 1 wording.** The schema's history field is one value with one quote, so it holds only the u06 sentence. The dust (u06), construction and tree felling (u08) and the hostel students (u04) are in `personal_history`, each with its own quote. "Never had these problems before" (u03, u04) is in `past_medical_history`. I did not write "no fever": the patient's single "No" does not support it, and the real grounding check drops such values.
- **Scenario 2.** The nasal spray amount ("two sprays in each nostril") is in `instructions`, because "sprays" is not a unit the dose validator accepts. Its dose stays flagged missing and the repair agent reports "not stated". The cetirizine line says "one tablet of cetirizine" because the real numeric check rejected "one tablet" quoted from "one cetirizine tablet". The clinical content is synthetic, not medical advice and not clinician-reviewed.
- **Tool events** are attributed to the node that was running when the gate logged them. The gate is shared across requests, so two runs at the same moment could mix events. Acceptable for a single-user demo.
- **Style memory** is not wired into the demo, and the backend records no signal when a style rule changes a field, so there is no "Style applied" chip.
- **Approval invalidation.** The API locks an approved draft: return-for-edits works only on a pending draft, and an edit is only possible after it. So there is no "edit after approval". The UI shows: a notice while editing (a new version needs a new approval); a red notice after saving if the doctor had already ticked "I have reviewed the flagged items" (the tick is cleared); on the approved screen, that the approval covers exactly that content and is locked. An approve call with a stale hash gets HTTP 409 (tested). No state was invented.
- **Status wording** is "Draft, awaiting doctor" instead of "Pending review".
- **Old drafts** have no live trace. The Agent view rebuilds a final state from the draft's own reports and says so. Tool calls come from `tool_events` stored with the draft.
- **Tooling.** No new dependency. There is no JS test runner, so "every NodeId has a manifest entry" is a compile-time check in `manifest.ts` (`npm run build`).
- **Unverified.** Only headless Chromium was used. Reduced motion was checked by reading the computed animation (none), not by eye. Port 8000 was in use by a server from the primary checkout, so my runs used port 8011.
