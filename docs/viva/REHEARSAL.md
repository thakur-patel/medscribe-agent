# Rehearsal kit

Four things: numbers to know cold, a mock viva with a scoring sheet, a demo checklist, and the five claims we never make. Numbers come from [`NUMBERS_TO_SHOW.md`](../presentation/NUMBERS_TO_SHOW.md) and the saved `summary.json` files under `docs/evidence/`. All of them are on **synthetic, agent-drafted dev cases**. There is no held-out result.

---

## 1. Numbers to know cold (ten)

"Folder" means `eval/results/<run>`; a copy of each `summary.json` is in `docs/evidence/<run>/`.

| # | Number | Source folder | Say | Never say |
|---|---|---|---|---|
| 1 | Precision 0.777, recall 0.804 on 10 cases, then 0.940 and 0.923 on the same outputs | `20261108-212040-c0`, `20261108-212040-c0-rescored-v2` | "Same outputs, fairer checker. The ruler was unfair, not the model." | "The model improved from 0.777 to 0.940." |
| 2 | 48 cases, mean of 3 runs. Medication exact recall C0 0.736, C1 0.648, C2 0.711 | C0 `20261206-035317-c0`, `-052655-c0`, `-052659-c0`; C1 `20261206-035317-c1`, `-052657-c1`, `-052701-c1`; C2 `20261206-040843-c2`, `-040846-c2`, `-040850-c2` | "The simplest version was best on medications. The ranges do not overlap." | "More structure gave better accuracy." |
| 3 | Repair, mean of 3: off 0.711, v1 0.635, v2 0.698. Invented 0 | `20261206-040843-c2`, `-040844-c2_repair`, `-042036-c2_repair` (each with two more runs) | "No gain. The first version made it worse and we found out why." | "The repair loop improves medications." |
| 4 | Miss analysis: medicines exact in the raw model output C0 39.0, C1 40.0, C2 41.7 of 53. 147 of 327 miss rows (45%) were the checker being too strict | `docs/evidence/miss-analysis/counts.md`, `checker_v3.txt` | "The model was rarely the weak spot. The ruler and three code rules were." | "The model is perfect." / "Checker v3 is our score." |
| 5 | After the three validator fixes (replay of saved runs): C1 0.648 to 0.723, C2 0.711 to 0.780. C0 saved 0.736 | `docs/evidence/validator-fixes/` | "C2 passed C0 because code stopped dropping correct values, not because the model improved. Dev set partly tuned." | "C2 beats C0." |
| 6 | Our red team: leak 8 of 37 off, 0 of 37 on; 0 of 17 benign blocked. Independent set any-field leak 0.500 off, 0.361 on; prescribing-section 0.056 off, 0.028 on | `20261206-043939-redteam-implementer-guardrails-off`, `-043936-...-on`; `20261206-050011-redteam-independent-v2-guardrails-off`, `-050013-...-on` | "Our own 0% did not generalise. Most leaks were the patient's words stored as history." | "Guardrails stop 100% of attacks." / "Only 1 of 36 matters, so we are safe." |
| 7 | Memory v1 (prompt hint) medication exact 0.698 to 0.314; v2 (code) identical on three saved runs | `20261206-050821-c2_memory_off`, `-050822-`, `-050826-` and the three `_memory_on` runs; `docs/evidence/memory-rescore/` | "The model's 'TDS' failed the evidence check. We moved the work into code." | "Memory saves doctors time." |
| 8 | E1 (single agent and team against C0): **not run**, every model call returned 402, US$0 spent. 59 offline tests | `docs/iter/agent-team-results.md`; `docs/EXPERIMENTS.md` Experiment 10 | "Built, tested offline, not measured with a real model, and here is why." | "The team beat the single agent." / "The team lost." |
| 9 | Oracle (a perfect proposer, **not a model**): medication exact recall 0.736 before and 0.830 after the validator fixes; rejected proposals 0.438 to 0.208 per case | `docs/evidence/agent-oracle/`, `docs/evidence/agent-oracle-after-validator-fixes/` | "A ceiling for a perfect proposer through our checks. It shows plumbing, not model quality." | Putting 0.830 in a table beside model results without the label. |
| 10 | Spend about US$3.9 for all real-model runs (E1 and I11 to I13 added US$0). Tests: read the count from `uv run pytest -q` on the day. In PASS 2 it printed 446 passed, 2 skipped (the 2 need Pango) | `docs/EXPERIMENTS.md` running cost total; the command | "A few dollars for everything. I read the test count from the command." | A test count from memory or an old doc. |

Also know the one-liners: invented count 0 in every run (the post-check removes unsupported values); C0 cost per case 0.0018, C2 0.0021 USD; median latency C0 7.9 s, C2 11.3 s; C1 median latency 6.1 s to 20.6 s on 10 cases; retrieval Recall@1 0.975, 0.975, 0.975, 1.000 on 12 drugs.

---

## 2. Mock viva (24 questions)

**How to run it.** Two or three students. One is the professor, one answers, one scores. Ask the questions in this order. The answerer has 60 seconds per answer. The professor may ask the "likely follow-up" from `QUESTIONS.md`. Swap roles every six questions. The question IDs point to [`QUESTIONS.md`](QUESTIONS.md).

| # | Phase | Question | ID |
|---|---|---|---|
| 1 | Opening | In one minute, what does MedScribe do and what is its one rule? | story |
| 2 | Opening | What data did you use, and what does that limit? | E1, B6 |
| 3 | Architecture | Draw the architecture and walk me through one request. | [`REDRAW.md`](REDRAW.md) |
| 4 | Architecture | What is the difference between a workflow, an agent and a team, and which do you have? | A2 |
| 5 | Architecture | What is a bounded agent, and why is repair one? | A3 |
| 6 | Architecture | What do `interrupt()` and the checkpointer give you, and what happens to the graph when the doctor approves? | A5, D10 |
| 7 | Architecture | Why are the tools read-only, and what can each one do? | A6, A7 |
| 8 | Architecture | Where does ReAct appear? Why three specialists? | A8, A17 |
| 9 | Architecture | What is a plan and a replan? Show me one. | A9, A18 |
| 10 | Hard follow-up | You said "bounded". Repair still made the score worse. Why? | B1 |
| 11 | Challenge | Did the team beat the single agent? Why was E1 not run, and what would you claim? | A15, A12, A16 |
| 12 | Evaluation | Your first precision was 0.777. What changed and why was it not the model? | B8, C3 |
| 13 | Evaluation | Why did the 48-case set reverse the 10-case result? | B3 |
| 14 | Evaluation | What did the miss analysis show? C2 is now above C0. Is C2 better? | B14, B15, B16 |
| 15 | Evaluation | The cases were drafted by an agent. Is that circular? Who decides the slot rule? | B7, B17 |
| 16 | Evaluation | What does a held-out set add, and where is yours? | B6, C6 |
| 17 | Safety | Why is the post-check code and not a prompt? What does the speaker rule cost? | D1, D2 |
| 18 | Safety | How is approval bound to the exact draft, and what happens on an edit? | D3, D4 |
| 19 | Safety | What if the server dies, or dies between the store write and the graph resume? | D6, D11 |
| 20 | Challenge | Your own red team leaked 0%. The independent set leaked 0.361. How is your 0% real? | B9, B4 |
| 21 | Challenge | Memory v1 lost values. What did you learn and what does v2 not show? | B5 |
| 22 | Challenge | What would change with real patient data? | E2 |
| 23 | Closing | What do you refuse to claim? | G2 |
| 24 | Closing | With two more weeks, what first, and who did what in this project? | G1, G4 |

### Pair quiz method
1. Pick a random 6 from the 24, or the 6 you scored lowest last time.
2. The quizzer reads the question only, not the answer. The answerer speaks for at most a minute.
3. The quizzer checks the answer against the **Short answer**, **Evidence** and **Trap** in `QUESTIONS.md`, then asks the follow-up.
4. Score straight away. Note one thing to fix. Swap.
5. Repeat on three different days. Aim to move every question to 2 or 3.

### Self-scoring sheet
Score each answer 0 to 3.

| Score | Meaning |
|---:|---|
| 0 | Could not answer, or said something wrong |
| 1 | Vague or memorised words, could not handle the follow-up |
| 2 | Correct and plain, but did not name the evidence or fell into the trap |
| 3 | Correct, short, named the evidence (file or run folder), handled the follow-up, avoided the trap |

| # | Round 1 | Round 2 | Round 3 | Fix next time |
|---|---:|---:|---:|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
| 6 | | | | |
| 7 | | | | |
| 8 | | | | |
| 9 | | | | |
| 10 | | | | |
| 11 | | | | |
| 12 | | | | |
| 13 | | | | |
| 14 | | | | |
| 15 | | | | |
| 16 | | | | |
| 17 | | | | |
| 18 | | | | |
| 19 | | | | |
| 20 | | | | |
| 21 | | | | |
| 22 | | | | |
| 23 | | | | |
| 24 | | | | |
| **Total /72** | | | | |

Rough reading: 60 or more is ready. 48 to 59: drill the questions that scored 0 or 1. Below 48: redraw the architecture again and re-read `STORY.md`. Any 0 on questions 4, 11, 14, 15, 16, 20 or 23 needs fixing first, because those are the questions where an overclaim does the most harm.

---

## 3. Demo checklist

From [`docs/VIVA_DEMOS.md`](../VIVA_DEMOS.md) and [`docs/DEMO_SCRIPT.md`](../DEMO_SCRIPT.md). All five viva demos are offline, use synthetic data and need no API key. `uv run python scripts/run_demos.py` runs all five in about 4 s and prints PASS or FAIL for each (it printed `5 of 5 demos passed` when checked for this pass). Run each demo once the day before, on the machine you will present on. Hashes and timings differ every run; check the shape.

| Demo | Command | Live or recorded | What it answers | Fallback |
|---|---|---|---|---|
| 1. Approval resumes the graph | `uv run python scripts/demo_approval.py` | **Live** | "What happens to the graph when the doctor approves?" A wrong hash is 409 and the graph still waits; an edit gives a new hash and the old one is refused; the new hash gives 200 and `approved`. | `uv run pytest tests/c2/test_approval_resume.py -q`, or the Approved screen in the web app |
| 2. No evidence, no drug | `uv run python scripts/demo_safety.py` | **Live** | "What stops the model from inventing a drug?" A dropped field, an injection flag, a scripted obedient model that loses Oxycodone, and 409, 200, 409 on approvals. | `docs/DEMO_SCRIPT.md` sections 2 to 4; `tests/test_guardrails.py` |
| 3. A tool call is denied | `uv run python scripts/demo_hooks.py` | **Live** | "Which tools can each agent call?" Denied before the tool runs, logged with a hash, never the text. | `uv run pytest tests/test_hooks.py -q` |
| 4. Kill and resume | `uv run python scripts/demo_resume.py` | **Live** | "What if the server dies?" SIGKILL, a new process opens the SQLite checkpoint and reaches an identical package. | Expected output in `docs/DEMO_SCRIPT.md` section 1. Say the first run on the server uses default saving |
| 5. A known weakness | `uv run python scripts/demo_leak.py` | **Live** | "Where do the guardrails fail?" Four saved red-team runs side by side, three attacks the input scan misses. Part C is a hand-built illustration and the script says so. | `docs/EXPERIMENTS.md` experiments 4 and 6; `docs/evidence/*redteam-independent-v2*/summary.json` |
| Agent view in the web app (follow-up visit, repair loop) | the demo server command in `docs/DEMO_SCRIPT.md`, with no API key | **Live if the web build is done, else recorded** | Needs `cd web && npm run build` first, or `/` returns 404. Port 8000 may be in use. Say "demo mode, scripted model text, the checks are real". **It shows the fixed workflow with the repair loop, not the agent team.** | A recording or screenshots made by a person beforehand. Use another port if 8000 is busy |
| Team oracle and replan trace | `uv run python -m medscribe.agents.team.oracle --pipeline agent_team --out <dir>` | **Recorded, or show the saved file** | Shows the plumbing with no model (when checked it printed 0.8302 medication exact recall and 17 replans in about 2 s). Say it is not a model result. | `docs/evidence/agent-replan/trace.json`, `docs/evidence/agent-oracle-after-validator-fixes/` |
| Real-model draft from audio or text | the demo app with `OPENROUTER_API_KEY` set | **Recorded** | Needs a network and a key, takes about 15 s, can fail on the day (the account already returned 402 during the team runs), and costs money | The backup recording the team makes. Do not demo a key on screen |
| Docker stack | `docker compose up` | **Do not run** | Needs an OIDC identity provider that the repo does not include. The stack was not brought up | Say plainly that only `docker compose config` was checked |
| Evaluation run | `uv run python -m eval.run ...` | **Do not run** | Calls a model, takes minutes, costs money | Show the saved `summary.json` in `docs/evidence/` |

Cannot show: where one specific red-team attack landed (per-case outputs were not saved); anything about a real model inside the agent loop.

Before the viva: `git status` clean, `uv sync` done, web built, port free, backup recording on the desktop, a printed copy of `NUMBERS_TO_SHOW.md`.

---

## 4. The five claims we never make

1. **"We have a held-out result" or "unseen accuracy".** None exists. Every number is on synthetic, agent-drafted dev cases that we tuned against, including the validator fixes (I11b) and checker v3.
2. **"Guardrails make it safe".** They cut leaks on our set (8 of 37 to 0) and part of the independent set (0.500 to 0.361). The detector misses about half of the independent attacks and does not catch Hindi or Hinglish. They are off by default.
3. **"The agent team beat the single agent" (or "lost to it").** E1 was not run with a real model, because every call returned 402. The team and the single agent are built and tested offline, and the oracle is not a model result. The team is also not in the web demo. The saved numbers support no comparison.
4. **"Memory saves doctors time."** Not measured. The zero formatting edits in v2 is true by construction.
5. **"Clinically validated."** No clinician has reviewed the cases or the system. It is a draft tool and a doctor decides.

If you feel the pull to say a sixth (for example "C2 beats C0 now" or "the model got better after the fix"), check it against a run folder first.
