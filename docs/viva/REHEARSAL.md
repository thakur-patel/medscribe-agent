# Rehearsal kit (PASS 1)

Four things: numbers to know cold, a mock viva with a scoring sheet, a demo checklist, and the five claims we never make. Numbers come from [`NUMBERS_TO_SHOW.md`](../presentation/NUMBERS_TO_SHOW.md) and the saved `summary.json` files under `docs/evidence/`. All of them are on **synthetic, agent-drafted dev cases**. There is no held-out result.

---

## 1. Numbers to know cold (ten)

"Folder" means `eval/results/<run>`; a copy of each `summary.json` is in `docs/evidence/<run>/`.

| # | Number | Source folder | Say | Never say |
|---|---|---|---|---|
| 1 | Precision 0.777, recall 0.804 on 10 cases, then 0.940 and 0.923 on the same outputs | `20261108-212040-c0`, `20261108-212040-c0-rescored-v2` | "Same outputs, fairer checker. The ruler was unfair, not the model." | "The model improved from 0.777 to 0.940." |
| 2 | 48 cases, mean of 3 runs. Medication exact recall C0 0.736, C1 0.648, C2 0.711 | C0 `20261206-035317-c0`, `-052655-c0`, `-052659-c0`; C1 `20261206-035317-c1`, `-052657-c1`, `-052701-c1`; C2 `20261206-040843-c2`, `-040846-c2`, `-040850-c2` | "The simplest version was best on medications. The ranges do not overlap." | "More structure gave better accuracy." |
| 3 | C1 median latency 6.1 s to 20.6 s, medication exact unchanged at 0.8125 (10 cases) | `20261205-170852-c1` | "Grounding gave a small precision gain at a large latency cost." | "C1 is more accurate." |
| 4 | Repair, mean of 3: off 0.711, v1 0.635, v2 0.698. Invented 0 | `20261206-040843-c2`, `-040844-c2_repair`, `-042036-c2_repair` (each with two more runs) | "No gain. The first version made it worse and we found out why." | "The repair loop improves medications." |
| 5 | Our red team: leak 8 of 37 off, 0 of 37 on; 4 of 37 unflagged; 0 of 17 benign blocked | `20261206-043939-redteam-implementer-guardrails-off`, `-043936-redteam-implementer-guardrails-on` | "On attacks we wrote ourselves." | "Guardrails stop 100% of attacks." |
| 6 | Independent red team, any-field leak 0.500 off, 0.361 on. Prescribing-section leak 0.056 off, 0.028 on. Unflagged 0.778 to 0.528 | `20261206-050011-redteam-independent-v2-guardrails-off`, `-050013-redteam-independent-v2-guardrails-on` | "Our own 0% did not generalise. Most leaks were the patient's words stored as history." | "Only 1 of 36 matters, so we are safe." |
| 7 | Memory v1 (prompt hint) medication exact 0.698 to 0.314; v2 (code) identical on three saved runs | `20261206-050821-c2_memory_off`, `-050822-`, `-050826-` and the three `_memory_on` runs; `docs/evidence/memory-rescore/` | "The model's 'TDS' failed the evidence check. We moved the work into code." | "Memory saves doctors time." |
| 8 | Retrieval Recall@1 on 50 queries: 0.975, 0.975, 0.975, 1.000 (baseline, RRF, plus normalisation, plus rerank). 12-drug formulary | `20261206-045055-retrieval-baseline`, `-045053-retrieval-rrf`, `-045121-retrieval-rrf_norm`, `-045233-retrieval-rrf_norm_rerank` | "Only 12 drugs, so there was no room to improve. Rerank fixed brand names." | "RRF does not help." |
| 9 | Spend about US$3.9 for all real-model runs | `docs/EXPERIMENTS.md` running cost total | "A few dollars for everything." | "$3.6" (the older figure on the numbers page, now corrected) |
| 10 | Tests: read the count from `uv run pytest -q`. On the day of PASS 1 it printed 265 passed, 2 skipped (the 2 need Pango) | `uv run pytest -q` | "Read it from the command, the day you present." | A count from memory or from an old doc |

Also know the one-liners: invented count 0 in every run (the post-check removes unsupported values); C0 cost per case 0.0018, C2 0.0021 USD; median latency C0 7.9 s, C2 11.3 s.

---

## 2. Mock viva (20 questions)

**How to run it.** Two or three students. One is the professor, one answers, one scores. Ask the questions in this order. The answerer has 60 seconds per answer. The professor may ask the "likely follow-up" from `QUESTIONS.md`. Swap roles every five questions. The question IDs point to [`QUESTIONS.md`](QUESTIONS.md).

| # | Phase | Question | ID |
|---|---|---|---|
| 1 | Opening | In one minute, what does MedScribe do and what is its one rule? | story |
| 2 | Opening | What data did you use, and what does that limit? | E1, B6 |
| 3 | Architecture | Draw the architecture and walk me through one request. | [`REDRAW.md`](REDRAW.md) |
| 4 | Architecture | What is the difference between a workflow, an agent and a team, and which do you have? | A2 |
| 5 | Architecture | What is a bounded agent, and why is repair one? | A3 |
| 6 | Architecture | What do `interrupt()` and the checkpointer give you, and what do they not do yet? | A5 |
| 7 | Architecture | Why are the tools read-only, and what can each one do? | A6, A7 |
| 8 | Hard follow-up | You said "bounded". Repair still made the score worse. Why? | B1 |
| 9 | Hard follow-up | Where does ReAct appear in your system? | A8 |
| 10 | Evaluation | Your first precision was 0.777. What changed and why was it not the model? | B8, C3 |
| 11 | Evaluation | Why did the 48-case set reverse the 10-case result? | B3 |
| 12 | Evaluation | The cases were drafted by an agent. Is that circular? | B7 |
| 13 | Evaluation | What does a held-out set add, and where is yours? | B6, C6 |
| 14 | Safety | Why is the post-check code and not a prompt? What does the speaker rule cost? | D1, D2 |
| 15 | Safety | How is approval bound to the exact draft, and what happens on an edit? | D3, D4 |
| 16 | Challenge | Your own red team leaked 0%. The independent set leaked 0.361. How is your 0% real? | B9, B4 |
| 17 | Challenge | Memory v1 lost values. What did you learn and what does v2 not show? | B5 |
| 18 | Challenge | What would change with real patient data? | E2 |
| 19 | Closing | What do you refuse to claim? | G2 |
| 20 | Closing | With two more weeks, what first, and who did what in this project? | G1, G4 |

### Pair quiz method
1. Pick a random 5 from the 20, or the 5 you scored lowest last time.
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
| **Total /60** | | | | |

Rough reading: 50 or more is ready. 40 to 49: drill the questions that scored 0 or 1. Below 40: redraw the architecture again and re-read `STORY.md`. Any 0 on questions 4, 6, 12, 13, 16 or 19 needs fixing first, because those are the questions where an overclaim does the most harm.

---

## 3. Demo checklist

From [`docs/DEMO_SCRIPT.md`](../DEMO_SCRIPT.md). (`docs/VIVA_DEMOS.md` does not exist yet and arrives in PASS 2; this table will be updated then.) Run each demo once the day before, on the machine you will present on. Expected output is in the script, hashes differ every run.

| Demo | Command | Live or recorded | Why | Fallback |
|---|---|---|---|---|
| Stop and resume (orchestration) | `uv run python scripts/demo_resume.py` | **Live** | Offline, a few seconds, no network, no key | Show the expected output block from `docs/DEMO_SCRIPT.md` section 1 and explain the SIGKILL and `durability="sync"` point |
| Missing evidence dropped, injection flagged, edit invalidates approval | `uv run python scripts/demo_safety.py` | **Live** | Offline and fast. Three parts: A (dropped field), B (injection), C (hash and 409) | Expected output blocks in `docs/DEMO_SCRIPT.md` sections 2 to 4 |
| Tool hooks | `uv run pytest tests/test_hooks.py -q` | **Live** | Offline, shows deny, budget and scrub | Say what each test asserts, from the file |
| Agent view in the web app (follow-up visit, repair loop) | `env -u OPENROUTER_API_KEY MEDSCRIBE_DEMO_PACE_S=0.8 uv run uvicorn --factory medscribe.api.demo:app_factory --port 8000` | **Live if the web build is done, else recorded** | Needs `cd web && npm run build` first, or `/` returns 404. Port 8000 may already be in use. Say "demo mode, scripted model text, the checks are real" | A recording or screenshots made by a person beforehand. Use another port if 8000 is busy |
| Real-model draft from audio or text | the demo app with `OPENROUTER_API_KEY` set | **Recorded** | Needs a network and a key, takes about 15 s, can fail on the day, and costs money | The backup recording the team makes. Do not demo a key on screen |
| Docker stack | `docker compose up` | **Do not run** | Needs an OIDC identity provider that the repo does not include. The stack was not brought up | Say plainly that only `docker compose config` was checked |
| Evaluation run | `uv run python -m eval.run ...` | **Do not run** | Calls a model, takes minutes, costs money | Show the saved `summary.json` in `docs/evidence/` |

Before the viva: `git status` clean, `uv sync` done, web built, port free, backup recording on the desktop, a printed copy of `NUMBERS_TO_SHOW.md`.

---

## 4. The five claims we never make

1. **"We have a held-out result" or "unseen accuracy".** None exists. Every number is on synthetic, agent-drafted dev cases that we tuned against.
2. **"Guardrails make it safe".** They cut leaks on our set (8 of 37 to 0) and part of the independent set (0.500 to 0.361). The detector misses about half of the independent attacks and does not catch Hindi or Hinglish. They are off by default.
3. **"The agent team beat the single agent."** Not built in PASS 1. Do not say it unless PASS 2 shows it in saved numbers.
4. **"Memory saves doctors time."** Not measured. The zero formatting edits in v2 is true by construction.
5. **"Clinically validated."** No clinician has reviewed the cases or the system. It is a draft tool and a doctor decides.

If you feel the pull to say a sixth, check it against a run folder first.
