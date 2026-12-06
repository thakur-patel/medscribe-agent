# viva-story: notes and report

Agent `viva-story`, branch `iter/viva-story`, PASS 1. Docs only. No model calls (spend US$0). Nothing pushed.

## Baseline (before any edit)
Commands run in `~/workspace/medscribe-viva-story-wt`:
- `uv sync`: ok.
- `env -u OPENROUTER_API_KEY uv run pytest -q`: `265 passed, 2 skipped in 15.08s`.
- `uv run ruff check .`: All checks passed. `uv run ruff format --check .`: 167 files already formatted.

## Assumptions
- A-V1-01. The team's own experience cannot be read from the repository. Every such place is `[TEAM TO FILL]`. Nothing was written in the team's voice about feelings or memories.
- A-V1-02. The viva docs state, from `docs/ASSUMPTIONS.md` and `docs/REVIEW_LOG.md`, that agents drafted the code, the dev cases and both red-team sets. `QUESTIONS.md` G4 leaves "who did what" for the team to fill.
- A-V1-03. "ReAct" is answered as "not present in the code" (searched `src/` and `prompts/`; no match). The repair step is described as a propose-and-check loop.
- A-V1-04. Why C1 is slower is not profiled in any saved doc. `QUESTIONS.md` B2 says "consistent with" and does not state a mechanism as proven.
- A-V1-05. The repair counts ("about 3 applied per run", "2 to 3 matched") are copied from `docs/ITERATIONS.md` I6. `eval/results/` is not present in this worktree, so I could not re-run `eval/repair_report.py`. They are marked as copied.

## Numbers verified against saved `summary.json` (in `docs/evidence/`)
Recomputed by script from the committed summaries:
- C0 10 cases `20261108-212040-c0`: precision 0.7768, recall 0.8044, med exact 0.75. Re-scored v2: 0.9398, 0.9227, 0.8125.
- C1 10 cases `20261205-170852-c1`: precision 0.9577, recall 0.9273, med exact 0.8125, median 20.589 s (C0 6.05 s), p95 42.813 s, cost per case 0.003381 (about 1.9 times C0 0.001801).
- C2 10 cases `20261205-171211-c2`: 0.9346, 0.9091, 0.8125, p95 21.995 s.
- 48 cases, mean of 3: med exact C0 0.7358 (all three), C1 0.6415, 0.6415, 0.6604 (mean 0.648; range 0.642 to 0.660), C2 0.717, 0.6981, 0.717 (mean 0.711; range 0.698 to 0.717). Precision, recall, median and p95 latency and cost per case for C0, C1, C2 match the I5 table.
- Repair: off 0.717, 0.6981, 0.717 (0.711); v1 0.6415, 0.6226, 0.6415 (0.635); v2 0.6981 in all three. Invented 0 in all.
- Guardrails dev (three runs): med exact 0.6981 in all, precision mean 0.851. Invented 0.
- Red team own set: leak 0.2162 off, 0.0 on; unflagged 1.0 and 0.1081; false block 0. Independent v1: leak 0.5278 / 0.3889, unflagged 0.7778 / 0.5278. Independent v2: leak 0.5 / 0.3611, prescribing leak 0.0556 / 0.0278, history-only 0.4444 / 0.3333.
- Retrieval: Recall@1 0.975, 0.975, 0.975, 1.0 (50 queries); hard set 0.8571, 0.8571, 0.8571, 0.9286; lexical-only 0.775; rerank cost 0.01318 and 0.005284.
- Memory v1 on-runs: 0.3396, 0.283, 0.3208. Edits needed: off 27, 27, 27; on 7, 6, 9 (mean 7.3). Memory v2 re-score: frequency edits 26, 26, 25 to 0; accuracy identical.
- Spend: every experiment total in `docs/EXPERIMENTS.md` recomputed from the summaries; the sum is 3.944 USD.

## Errors found and fixed (docs only)
1. **Memory v1 mean written 0.315, correct value 0.314.** The three on-runs are 0.3396, 0.2830, 0.3208. The mean is 0.31447. Fixed in `docs/ITERATIONS.md` (2 places), `docs/EXPERIMENTS.md` (plus a correction note), `docs/journey/journey-data.js`, `docs/presentation/NUMBERS_TO_SHOW.md`, `docs/presentation/TALK_TRACK.md`, `docs/architecture/index.html`. Not changed: `docs/REVIEW_LOG.md` (a dated historical record that says "0.315 recomputed").
2. **`NUMBERS_TO_SHOW.md` row 14 said "About US$3.6".** The experiment table sums to 3.945 and the recomputed sum is 3.944. Now "About US$3.9".
3. Added to `NUMBERS_TO_SHOW.md` rows 5 and 12: the latency, cost and edit-count figures that the viva docs quote (all recomputed above).

Journey page check: `node` loads `docs/journey/journey-data.js` and reports 10 stages (s0 to s9). All stage metrics s0 to s5 were recomputed and match.

## Docs that disagree with the code (owners should update; not edited by me)
- `docs/THREAT_MODEL.md`: T8 says "no long-term memory" and "Not done: a full per-tool permission matrix and pre/post tool hooks". Memory (I10) and hooks (I9) were built later.
- `docs/DEMO_SCRIPT.md` "Not in this demo": says memory was not built and that there is no replan trace. The first is stale.
- `docs/journey/journey-data.js` stage order is s7 memory, s8 retrieval, s9 control. Build order was retrieval (PR 16), hooks (PR 18), memory (PR 19). I did not reorder: the page does not depend on the order of ids, but the file's own rule 3 says "in the order built". Left for PASS 2.
- `docs/ARCHITECTURE.md` calls C2 "a deterministic LangGraph supervisor". The graph has fixed edges and no supervisor-with-specialists. The viva docs say so.

## Checks on the viva docs
- Every decimal in `docs/viva/*.md` (outside code spans) was compared with `NUMBERS_TO_SHOW.md` and the saved summaries. Not found there, and explained: 0.9395, 0.9182, 11.9 (old figures that matched no folder, quoted as such); 3.6 (the old spend figure, quoted as old); 1.01 (a gate threshold from the review log); 0.3145 (unrounded mean). 0.642, 12.9, 21.1, 7.9, 9.9, 27.0, 7.3, 42.8 are rounded means or values recomputed from the summaries.
- Every file path in backticks and every relative link in `docs/viva/*.md` was checked with `os.path.exists`. Missing on purpose and marked "does not exist yet": `docs/VIVA_DEMOS.md`, `docs/iter/agent-team.md`.

## What this does not show
Nothing here is a new result. No eval was run. The viva docs organise the existing record. The held-out set, clinical review and the team's own answers are still missing.

## Final report

**What changed.** New: `docs/viva/STORY.md`, `QUESTIONS.md`, `EXPERIENCE_PROMPTS.md`, `REDRAW.md`, `REHEARSAL.md`, and this file. Edited (number fixes only): `docs/ITERATIONS.md`, `docs/EXPERIMENTS.md`, `docs/journey/journey-data.js`, `docs/presentation/NUMBERS_TO_SHOW.md`, `docs/presentation/TALK_TRACK.md`, `docs/architecture/index.html`. No code, config or test was touched.

**What I ran.** `uv sync`, `uv run pytest -q` (265 passed, 2 skipped), ruff check and format check (clean), `node` load of `journey-data.js` (10 stages), scripts that recompute the numbers above from `docs/evidence/*/summary.json`, and path and number checks on `docs/viva/*.md`. Read-only `gh pr list`. No model call.

**Not verified.** The repair counts (A-V1-05). The cause of C1's extra latency (A-V1-04). That the web UI demo runs on the presenting machine (I did not build or run `web/`). Pass^k values (no pass^3 number is quoted anywhere in the viva docs).

**Thakur must decide.**
1. Fill every `[TEAM TO FILL]` and answer the 30 prompts in `EXPERIENCE_PROMPTS.md` yourselves.
2. Whether to accept the 0.315 to 0.314 correction in the shared logs.
3. Whether the "who did what" answer (QUESTIONS G4) should say plainly that agents drafted the code and cases.
4. Which demos to run live (REHEARSAL section 3).

**Requests for other owners.** Update `docs/THREAT_MODEL.md` (T8 and "Not done") and `docs/DEMO_SCRIPT.md` "Not in this demo". Consider stating in `docs/ARCHITECTURE.md` that the C2 graph is a fixed workflow and not a supervisor with specialists.

**PASS 2 to do.** Merge I11 to I13 and Experiments 9 to 11 into the shared logs, update CAPSTONE_REQUIREMENTS after checking code, extend STORY, QUESTIONS (A9, A12, A13), REHEARSAL (numbers, demos, the third claim), journey stages and NUMBERS and TALK_TRACK.

### Checklist
- Files created: `docs/viva/STORY.md`, `QUESTIONS.md`, `EXPERIENCE_PROMPTS.md`, `REDRAW.md`, `REHEARSAL.md`, `docs/iter/viva-story.md`.
- Questions in the bank: 55 (A 14, B 13, C 7, D 9, E 4, F 4, G 4).
- Experience prompts: 30.
- `[TEAM TO FILL]` markers: STORY 23 (I0, I1, I5, I6, I7 turns; "do differently"; 3-, 8- and 15-minute versions), QUESTIONS 13 (in A4, A9, B3, B7, D2, D9, E1, E4, G1, G3 and G4), REDRAW 1. EXPERIENCE_PROMPTS is the harvest itself.
- Numbers verified against `summary.json`: the list above.


---

# PASS 2 (after miss-analysis, validator-fixes, agent-team and safety-demos merged into `dev`)

Docs only. No model calls (US$0). Nothing pushed. Branch `iter/viva-story`, started from `dev` at `0b99b0b`.

## Baseline before PASS 2 edits
- `uv sync` ok. `env -u OPENROUTER_API_KEY uv run pytest -q`: `446 passed, 2 skipped`. After my edits the same command printed `446 passed, 2 skipped`. `ruff check` all passed, `ruff format --check` 226 files formatted.
- `uv run python scripts/run_demos.py`: `5 of 5 demos passed`. `tests/team`: 59 passed. `tests/c2/test_approval_resume.py`: 38 passed. `tests/test_validator_fixes.py`, `tests/test_miss_taxonomy.py` and the approval tests together: 118 passed.
- `uv run python -m medscribe.agents.team.oracle --pipeline agent_team --out ./tmp_oracle_check` (a no-model run, output deleted afterwards): medication exact recall 0.8302, 0.208 rejected proposals per case, 17 runs with a replan. These match the committed summary.

## Numbers verified before writing (from files I opened or commands I ran)
- `docs/evidence/agent-oracle*/summary_oracle_*.json`: before the fixes, single and team: precision 1.0, recall 0.8976, med exact 0.7358, rejected per case 0.438, runs with a rejection 15, invented 0, failed 0, denied 0, team replans 17, LLM calls per case team 4.667, single 1.312, no-replan 4.312. After: recall 0.92, med exact 0.8302, rejected 0.208, runs with a rejection 10, team replans 17, LLM calls team 4.562, single 1.208.
- `docs/evidence/validator-fixes/{before,after}`: recomputed from the six summaries. C1 before 0.6415, 0.6415, 0.6604 (mean 0.6478), after 0.717, 0.717, 0.7358 (0.7233). C2 before 0.717, 0.6981, 0.717 (0.7107), after 0.7925, 0.7736, 0.7736 (0.7799). Precision and recall means match `docs/iter/validator-fixes.md`. Invented 0 in all. `newly_accepted.txt` says 79 present, 0 wrong.
- `docs/evidence/miss-analysis/`: recount agrees with each saved summary (`counts.md`). From `misses.jsonl` I recomputed: 472 rows, 58 distinct items, 327 exact-set rows, 147 `matcher_too_strict` (0.45). Raw and final exact medicines (39.0 / 40.0 / 41.7 and 39.0 / 34.3 / 37.7) are in `counts.md`. v3 means from `checker_v3.txt`: 0.9434, 0.805, 0.8302 (also 0.7610 and 0.837 for repair v1 and v2 in the doc).
- Tests: `tests/team` 59, `tests/c2/test_approval_resume.py` 38, total 446 passed, 2 skipped.
- Code facts opened: `Plan`, `PlanStep`, `HandOff`, `ReplanEvent` in `agents/team/messages.py`; `decide_replan` in `supervisor.py`; `Command(resume=decision)` and `durability="sync"` in `api/c2.py`; `interrupt` in `agents/graph.py`; `configs/team.yaml` budget (12, 80, 60,000, 180 s); no mention of the team in `api/demo.py`. PR #23 read with `gh pr view 23` (state OPEN).
- Not verifiable by me: the 402 (taken from the agent's own report in `docs/iter/agent-team-results.md`; the cost estimate US$2 to US$4 is theirs and is marked "not measured" everywhere I use it).

## Edits to the drafts (where they said more than the evidence supports)
1. **I11:** "the model was never the weak spot" became "rarely" (one real miss, dev-038, and gold faults remain). Added the caveats (v3 tuned on dev misses; gold not clinically reviewed).
2. **I11b:** added that C2 above C0 is from fixed code, not a better model; "0 wrong" now says "against gold" (agent-drafted); added that C0 has no such validators.
3. **I12:** the draft's Result and Learned said a perfect proposer reaches 0.736 and "21 proposals rejected in 15 cases". Both predate I11b. I replaced them with the after-fix oracle numbers (0.830, 0.208 per case) and labelled the oracle "not a model result". Added "not in the web demo". Clarified that the supervisor's plan is one model call and its review and replan are code.
4. **I13:** labelled the 4.667 against 4.312 comparison as before I11b (the no-replan replay was not repeated), and said the dev-012 trace has scripted model text.
5. **Experiments 9, 9b, 10, 11:** added the tuning caution to 9; the "failed run counted, no crash" note and the after-fix oracle numbers to 10; the "not repeated after I11b" note to 11. Cost table rows added, total unchanged at 3.945.
6. **Added I14** (approval resumes the graph) to `ITERATIONS.md`. The brief listed I11, I11b, I12, I13 only; I14 covers the safety-demos work, which the brief asks the story to include.
7. **Not copied from a draft:** the draft claim in `agent-team-results.md` that "Medication exact recall for a perfect proposer is 0.736, the same as C0's saved runs". Stale after I11b, and the two numbers are different things.

## Other edits
- `docs/CAPSTONE_REQUIREMENTS.md`: Planning (partly done, offline), Multi-agent (built, tested offline, not measured), Human control (gap closed, with what is not verified), E1 (built, not run). Each checked against the files named in the cell.
- `docs/architecture/index.html` (not on the owner list, edited in PASS 1 too): the agent_single and agent_team rows, the course map row, viva answer 3 and the Not built table said "not built". Now they say built, tested offline, not run with a real model.
- `docs/journey/journey-data.js`: stages s10 to s14. s12 and s13 stay `pending` with `metrics: null` (rule 2 of that file). `node` load: 15 stages, no stage missing its fields. I did not open the page in a browser.
- `docs/presentation/NUMBERS_TO_SHOW.md` rows 16 to 22 and the "Do not say" list; `TALK_TRACK.md` is now 16 slides.

## Disagreements between docs that I found and did not fix (not mine)
- `docs/THREAT_MODEL.md` T8 and `docs/DEMO_SCRIPT.md` "Not in this demo" (stale, as noted in PASS 1).
- `docs/iter/agent-team.md` "Final report" says a 396-test total on its branch. On `dev` the total is 446 (validator-fixes added 50).
- `docs/iter/agent-team-results.md` still has the pre-fix oracle table in the body and the after-fix numbers at the end. I used the after-fix numbers and labelled both.

## Final report

**What changed.** `docs/ITERATIONS.md` (I11, I11b, I12, I13, I14, Not built table, viva-use list), `docs/EXPERIMENTS.md` (9, 9b, 10, 11, cost table), `docs/CAPSTONE_REQUIREMENTS.md`, `docs/viva/STORY.md`, `QUESTIONS.md`, `REHEARSAL.md`, `REDRAW.md`, `EXPERIENCE_PROMPTS.md`, `docs/presentation/NUMBERS_TO_SHOW.md`, `TALK_TRACK.md`, `docs/journey/journey-data.js`, `docs/architecture/index.html`, this file. No code, config or test.

**What I ran.** The commands in the baseline section. Real output: 446 passed, 2 skipped; ruff clean; 5 of 5 demos passed; oracle reproduces 0.8302. A script checked that every backticked path and relative link in the edited docs exists (only `web/dist` is missing, the build output) and that every run folder named in `docs/viva/*.md` exists under `docs/evidence/`. A script listed decimals in the viva docs that are not in `NUMBERS_TO_SHOW.md`, the iter notes or the evidence files; what remained was in older shared-log text (for example 21.6, 0.0034 from PASS 1).

**Could not verify.** The 402 and the US$2 to US$4 estimate (agent's report only). The Postgres checkpointer and the hard-kill gap. That the journey page renders in a browser. Anything about a real model in the agent loop. PR #23's code (only its description).

**Thakur must decide.**
1. Fill every `[TEAM TO FILL]` (counts below) and answer the 34 prompts.
2. Accept or reject I14 as a separate entry, and the architecture page edit.
3. Whether to add credits and run E1 on one pinned SHA before the viva. If you do, update I12, I13, Experiments 10 and 11, the journey stages s12 and s13, REHEARSAL number 8 and claim 3.
4. Whether to turn C2 0.780 into a headline. This pass says no.
5. The status of PR #23's `source` field (QUESTIONS D12 has a `[TEAM TO FILL]`).

**Requests for other owners.** `docs/THREAT_MODEL.md` and `docs/DEMO_SCRIPT.md` stale lines. The agent-team owner: put one "oracle is not a model result" line at the top of the pre-fix table in `agent-team-results.md`.

### Checklist (PASS 2)
- Files created in PASS 2: none new (all edits to existing files). Total viva files: STORY, QUESTIONS, EXPERIENCE_PROMPTS, REDRAW, REHEARSAL.
- Questions in the bank: 66 (A 18, B 17, C 7, D 12, E 4, F 4, G 4). New: A15 to A18, B14 to B17, D10 to D12; A2, A5, A8, A9, A12, A13, B2 and others rewritten.
- Experience prompts: 34 (4 added for I11, I11b, I12, I14).
- `[TEAM TO FILL]` remaining: STORY 30 (one in the how-to-use text, I0, I1, I5, I6, I7, I11, I11b, I12, I14, "do differently", 3-minute close, two in the 8-minute table, 16 in the 15-minute table), QUESTIONS 14 (A4, B3, B7, B17, D2, D9, D12, E1, E4, G1, G3 twice, G4, and one in the intro rule), REDRAW 1, EXPERIENCE_PROMPTS 1 (the instruction line itself).
- Numbers verified against `summary.json`: the list in "Numbers verified".
