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
