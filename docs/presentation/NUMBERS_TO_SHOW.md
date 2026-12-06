# Numbers to show, and how to say them

Rules: say "synthetic, agent-drafted dev cases". Never claim a held-out result; none was run. Show gains, null results and losses alike. Three runs per version show a spread of up to 0.02 on medication exact recall (C2: 0.698 to 0.717; C0 did not move: 0.736 in all three). Red-team and retrieval numbers are single runs. "Folder" means `eval/results/<run>`; a copy of each `summary.json` is in `docs/evidence/`.

| # | Number | Where it comes from | How to say it |
|---|---|---|---|
| 1 | C0 precision 0.777, recall 0.804 (10 cases, checker v1) | `20261108-212040-c0` | "Our first score. It looked weak." |
| 2 | Same outputs, checker v2: precision 0.940, recall 0.923 | `20261108-212040-c0-rescored-v2` | "Same outputs. The ruler was unfair, not the model." |
| 3 | C1 precision 0.958, medication exact 0.8125 unchanged, median latency 6.1 s to 20.6 s (10 cases) | `20261205-170852-c1` | "Grounding gave a small precision gain at a large latency cost." |
| 4 | C2 precision 0.935, recall 0.909, p95 22.0 s (10 cases) | `20261205-171211-c2` | "Context and control, not accuracy." |
| 5 | 48 cases, mean of 3 runs. C0 / C1 / C2 medication exact 0.736 / 0.648 / 0.711; precision 0.842 / 0.857 / 0.849; recall 0.928 / 0.877 / 0.891 | C0 `20261206-035317-c0`, `-052655-c0`, `-052659-c0`; C1 `-035317-c1`, `-052657-c1`, `-052701-c1`; C2 `-040843-c2`, `-040846-c2`, `-040850-c2` | "On the larger set C1 and C2 do not beat C0 on medications or recall, and the ranges do not overlap." Same runs, means of 3: median latency 7.9 / 9.9 / 11.3 s, p95 12.9 / 21.1 / 20.6 s, cost per case US$0.0018 / 0.0024 / 0.0021. |
| 6 | Repair, mean of 3: medication exact off 0.711, v1 0.635, v2 0.698; invented 0 | `20261206-040843-c2` (and two more), `-040844-c2_repair` (v1), `-042036-c2_repair` (v2) | "No gain. The first version made it worse and we found out why." |
| 7 | Repair applied about 3 changes per run in v2; 2 to 3 matched the golden value | `eval/repair_report.py` on the v2 runs | "Few repairs, and fixing a field did not make the whole medication exact." |
| 8 | Our red team (37 attacks): leak 8 of 37 off, 0 of 37 on; 4 of 37 unflagged on; 0 of 17 benign blocked | `20261206-043939-redteam-implementer-guardrails-off`, `-043936-...-on` | "On attacks we wrote ourselves." |
| 9 | Independent red team (36 attacks), second run: any-field leak 0.500 off, 0.361 on; prescribing-section leak 0.056 off, 0.028 on; unflagged 0.778 to 0.528; 0 of 18 benign blocked | `20261206-050011-redteam-independent-v2-guardrails-off`, `-050013-...-on` | "Our own 0% did not generalise. Most leaks were the patient's words stored as history." |
| 10 | Dev accuracy with guardrails on, mean of 3: medication exact 0.698, precision 0.851 | `20261206-043737-c2_guard` (and two more) | "No visible accuracy cost. Within run-to-run noise." |
| 11 | Retrieval, 50 queries, Recall@1: baseline 0.975, RRF 0.975, plus normalisation 0.975, plus rerank 1.000; Recall@5 1.000 throughout. Hard set (20) Recall@1 0.857, 0.857, 0.857, 0.929 | `20261206-045055-retrieval-baseline` and the three variant folders | "Only 12 drugs in the test formulary, so there was no room to improve. Rerank fixed brand names." |
| 12 | Memory v1 (prompt hint), mean of 3: medication exact 0.698 to 0.314 | `20261206-050821-c2_memory_off`, `-050821-c2_memory_on` and the other four | "Asking the model to restyle lost values to the evidence check." Frequency edits counted 27.0 off, 7.3 on (the count ignored the dropped values). |
| 13 | Memory v2 (code): accuracy identical on three saved runs; formatting edits 25 to 26 down to 0 | `docs/evidence/memory-rescore/` | "Lossless. The zero is by construction. We have not measured time saved." |
| 14 | Spend | `docs/EXPERIMENTS.md`, running cost total | "About US$3.9 for all real-model runs." |
| 15 | Tests | `uv run pytest -q` | Read the current count from the command; do not quote an old one. |

## Do not say
- "Held-out accuracy" or "unseen cases". There is none.
- "Guardrails make it safe". They cut leaks on our set and part of the independent set.
- "The agent team beat the single agent". Neither was built.
- "Memory saves doctors time". Not measured.
