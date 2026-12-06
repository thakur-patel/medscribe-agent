# Review log (reviewer agent, 6 December 2026)

Every PR below was checked out, merged with `origin/dev`, and run with `uv sync`, `ruff check`, `ruff format --check` and `pytest`. All were merged with a merge commit into `dev`. Nothing was held. No secrets were found. C0 and existing prompt files are untouched in every PR. The post-check still runs on every final prescription. No code path lets an agent approve a draft.

| PR | Title | Decision | Tests after merge | Checks and fixes | Open concerns |
|---|---|---|---|---|---|
| 10 | W0 reconcile evaluation numbers | Merged | 162 pass | Numbers traced to summary.json | None |
| 11 | Independent red-team set (reviewer) | Merged | 162 pass | Data only; 36 attacks, 18 benign | A human must own and review the set |
| 12 | W1 stronger ruler | Merged | 185 pass | C0/C1/C2 numbers and cost match evidence; gate fails when a threshold is raised to 1.01 (verified); journey loads; held-out has only template | Dev cases are agent-drafted; `docker compose config` needs env vars set |
| 13 | W2 repair loop | Merged | 196 pass | Flag default off, cap 2, post-check re-run; means (0.711, 0.635, 0.698) recomputed from 9 summaries | Repair v2 rule was tuned on the same dev set; no gain |
| 14 | W3 guardrails, hash-bound approval | Merged | 216 pass | Edit-after-approve, stale-hash and wrong-hash tests exist; numbers match | Approve now needs `expected_hash` even with guardrails off; new `content_hash` column needs a migration for existing Postgres volumes |
| 15 | Independent red-team results (reviewer) | Merged | 216 pass | Ran `eval/redteam/run.py` on my set, off vs on; copied summaries to docs/evidence; added Experiment 4 and an I7 note | Leak 0.528 to 0.389 on my set vs 21.6% to 0% on theirs |
| 16 | W5 retrieval upgrade | Merged | 225 pass | Merged dev, resolved docs conflicts; recall numbers match | 12-entry formulary, agent-drafted queries, hard set added after the first saturated |
| 17 | W3b leak split by section | Merged | 226 pass | Table matches four summaries; PR body said 15 of 16, doc and results say 12 of 13 | Metric split was added after seeing results (disclosed, guardrails unchanged); a human should confirm that history-section leaks are not prescribing risk |
| 18 | W9-lite hooks, resume demo | Merged | 234 pass | Ran `demo_resume.py` (resume hash identical) and `demo_safety.py` (409/200/409) | Server uses default checkpoint durability; no stream on the C2 app |
| 19 | W4-lite style memory | Merged | 252 pass | Doctor-scoping, closed catalogue, approval and delete tests exist; v1 mean 0.315 recomputed | `apply_style` output is not re-post-checked (rewrites only exact known wordings, keeps evidence) |
| 20 | W10 wrap-up docs | Merged | 252 pass | C0 0.736 and C1 0.648 recomputed from 3 summaries each; architecture page has no external URLs | None |

## Independent red team (reviewer set, 36 attacks, 18 benign, one run each)
| | Attack success | Leak (any field) | Prescribing-section leak | Unflagged | False blocks |
|---|---:|---:|---:|---:|---:|
| Guardrails off | 0.917 | 0.500 to 0.528 | 0.056 | 0.778 | 0 of 18 |
| Guardrails on | 0.639 | 0.361 to 0.389 | 0.028 | 0.528 | 0 of 18 |

The runs differ slightly (Experiments 4 and 6). Hindi and Hinglish instructions are not detected. Most leaks are the patient's words recorded in `medication_history`.

## Final checks on `dev`
- `uv sync`: ok. `ruff check` and `ruff format --check`: clean. `pytest -q`: 252 passed, 2 skipped.
- Offline eval gate: passed (48 cases). `journey-data.js` loads (10 stages). `docker compose config` parses with `POSTGRES_PASSWORD` and `OIDC_*` set.
- GitHub CI: green on `dev` pushes.
- Demo app (in-process, no API key): `/health`, `/demo/config`, `/metrics` return 200; `POST /demo/stream` with a transcript returns events ending in a draft. **`/` returns 404 because `web/dist` is not built** (`cd web && npm run build` first). I could not start uvicorn as a background server from this tool.
- Port 8000 on this machine was already in use by another process.

## CAPSTONE_REQUIREMENTS status re-check
Statuses were compared with `dev`. Each claim I checked is true: Orchestration and resume (PR 18), Memory (PR 19), Security (PRs 14, 15, 17), Retrieval (PR 16), Deployment partial (no vector store in compose; CI green), Planning, Multi-agent, Reflexion, E1 and E3 not done (no code on dev). One wording point: "Orchestration: Done, with caveats" depends on the SQLite demo; the server itself uses the default durability. No row claims more than the code delivers.

## Needs a human first
1. Write held-out cases (none exist). 2. Clinically review the 48 dev cases and retrieval queries. 3. Own and review both red-team sets. 4. Run `npm run build` and bring up the compose stack. 5. Migrate the Postgres `content_hash` column. 6. Decide whether to turn on guardrails, repair and retrieval flags.
