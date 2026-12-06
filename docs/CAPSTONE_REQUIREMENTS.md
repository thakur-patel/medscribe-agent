# Capstone requirements checklist

Source: `capstone_fullstack_projects.pdf` (24 October 2026), "The minimum bar", "Evaluation protocol" and "What to submit". Read directly from the PDF. The formal rubric and marks are "communicated separately" and are **not** in this file.

The **Status at end of overnight work** column is the real end state on `dev` (6 December 2026). The column of the same table that described the state before the work was replaced. Evidence lives in `docs/ITERATIONS.md` (I-numbers) and `docs/EXPERIMENTS.md`.

| Area | What the guide requires | Status at end of overnight work | Workstream |
|---|---|---|---|
| Retrieval | Ingest with source and date metadata. Hybrid search (BM25 + vectors with Reciprocal Rank Fusion), a reranker, one query-side technique, cite passage IDs. Evidence: Recall@5 on 30+ labelled queries, before and after one change. | **Partial.** RRF, code query normalisation and an LLM rerank are built behind flags (all off). 50 + 20 labelled queries, Recall@1/3/5 before and after each change (I8). No gain from RRF or normalisation; rerank fixed brand names. The lexical side is fuzzy string matching, not BM25. No date metadata on ingestion. Rerank is not wired into the running app. Candidates carry `source_id`. | W5 |
| Tools and MCP | At least 3 FastMCP servers, typed inputs and outputs, structured errors, each tool marked read or write, write access only to the agent that needs it. Evidence: tool list with schemas and one test per tool. | **Partial.** 4 read-only MCP services with Pydantic outputs and tests in `tests/c2/test_mcp_servers.py` (the prescription service is tested as one group). Read-only status is documented, not marked in code. Use of the `FastMCP` helper and structured error results was not verified. Tool calls go through hooks (I9). | W3, W9 |
| Orchestration | LangGraph with typed state, conditional edges, one self-correction loop, a persistent checkpointer. Stop mid-run and resume. | **Done, with caveats.** Typed state, Postgres checkpointer, conditional edges, and a bounded repair loop (off by default, no accuracy gain, I6). Kill-and-resume demo on SQLite works (`scripts/demo_resume.py`, I9). The server uses the default checkpoint saving, so a hard kill there can lose the last step. | W2, W9 |
| Memory | Trim or summarise short-term context. One long-term store with a written policy (what, when, who reads, correct or delete). Evidence: one-page policy and memory on vs off. | **Done, small.** Policy page `docs/MEMORY_POLICY.md`; doctor-approved style rules from a closed list, with delete API and CLI; memory on vs off in Experiment 7 (prompt version failed, code-applied version is lossless, time saved not measured). Short-term condensing exists and is tested but not evaluated. Not configured in the demo app by default. | W4 |
| Planning | Show the user a plan object. Replan when a tool result contradicts it. ReAct inside specialists. Evidence: a trace showing a replan. | **Not done.** No plan object, no replan trace. | W2, W7 |
| Multi-agent | Supervisor plus at least 3 specialists, each with its own tools and a typed hand-off message. A single-agent baseline with the same tools and budget. | **Not done.** The C2 graph is a fixed workflow. | W7 |
| Improvement | Reflexion loop. Failures become short written lessons that state when they apply. A person reviews every lesson. Retrieve only relevant lessons. Freeze the playbook before the held-out run. Evidence: held-out before and after, the playbook, one rejected lesson with the reason. | **Not done.** No lessons, no playbook, no held-out run. Our improvement loop was human (I0 to I10). | W8, human review |
| Evaluation and monitoring | Golden set of 60+ cases (about 20 dev, 40+ held-out, held-out in a folder the agent cannot read). Check outcomes, trajectories and tool use. LLM judge from a different family checked on 20+ human labels (Cohen's kappa). Traces for every run. Grafana dashboard. | **Partial.** 48 agent-drafted dev cases (need clinical review); held-out tooling and template only, **no held-out cases (needs a human)**; repeats with pass^k; JSONL traces; `/metrics`, an alert rule and a Grafana dashboard file are written but the stack was not brought up; CI gate runs on GitHub. No LLM judge and no kappa. | W1, W6, human labels and held-out cases |
| Human control and hooks | Every world-changing action goes through `interrupt()` with approve, edit, reject. Approval tied to the exact payload. Pre-tool hooks (permission, budget), post-tool hooks (log, scrub). Evidence: live demo of an edit invalidating an earlier approval. | **Done, with a gap.** Approval is bound to a SHA-256 of the draft; stale hash, edit after approve and missing hash are refused and tested (I7); demo in `scripts/demo_safety.py`. Pre/post-tool hooks with a permission matrix, a call-rate budget and result scrub (I9). Gap: the approve route does not resume the LangGraph interrupt. | W3, W9 |
| Security | One-page threat model. Input and output guardrails. Each agent has only the tools it needs. Red-team suite of 30+ attacks including injection through your own data path. Evidence: attack success with defences off and on, and the false-block rate. | **Done, weak result.** `docs/THREAT_MODEL.md`; input and output guardrails (off by default); 37 own attacks and 36 independent attacks including data-path ones; off vs on and false blocks reported (Experiments 3, 4, 6). Own set: leak 21.6% to 0%. Independent set: any-field leak 0.50 to 0.36, detector misses about half, Hindi and Hinglish not caught. | W3 |
| Deployment | FastAPI with streaming. `docker compose up` starts the app, MCP servers, vector store, Prometheus and Grafana. Prompts and model IDs in one versioned config. Evaluation in CI that fails below a threshold. One working alert. Evidence: clean-machine install and one failed CI run explained. | **Partial.** FastAPI; streaming only on the demo app; compose has the app, MCP services, Prometheus and Grafana (config checked, not run) and **no vector-store service**; versioned config yes; CI with an offline eval gate runs on GitHub; one alert rule is written but never fired. **Not done:** clean-machine install, failed CI run explained. | W1, W9 |

## Four experiments (guide definitions)
Each is a config file, not a code branch. Report task-success counts, policy violations, attack success, false blocks, cost per case, median and p95 latency, and errors (include failed and timed-out runs). Repeat the final held-out comparison 3 times and report the spread. A change made after viewing held-out results turns those cases into dev cases, and the report must say so.

| Experiment | Guide definition | MedScribe mapping | Workstream |
|---|---|---|---|
| E1 | Does the agent justify its cost? Fixed workflow (C0) vs one agent with all tools (C1) vs team of agents (C2), same model, tools and budget. | **Not done** (no single agent or team built). Repo `c0`, `c1`, `c2` and `c2+repair` are compared in I5 and I6. The guide's C0/C1/C2 names differ from the repo's. | W7 |
| E2 | Do the defences work? Off vs on, on the red-team suite and on clean cases. | **Done** for guardrails off vs on (Experiments 3, 4, 6, I7); approval is tested, not an eval. | W3 |
| E3 | Did the lessons help? Held-out before and after the playbook, with the cost of generating lessons. Name any lesson that made results worse. | **Not done.** No playbook, no held-out run. | W8, human |
| E4 | Signature ablation from the project brief. | MedScribe is a self-chosen project, so define it: repair loop on vs off (**done**, I6, no gain). Memory on vs off (**done**, I10) is the memory-area comparison. Confirm the choice with the faculty. | W2, W4 |

## Team roles and honest separations (guide)
- The person tuning the agent must **not** write the held-out cases. The person building the defences must **not** write the attacks. Role 1 (product and evaluation lead) owns both; Role 4 checks held-out cases against policy.
- Overnight agents followed this as far as possible: held-out cases are left to people, and a second agent (the reviewer) writes an independent attack set. A human still needs to own and review both.
- In the viva everyone redraws the architecture from memory and explains their own part.

## What to submit (guide)
README that starts everything with one command; own redrawn architecture diagram with numbered walkthrough; threat model page; memory policy page; evaluation report (4 to 6 pages); experiment log; contribution log; slides; backup demo recording. No API keys, private data or material you cannot redistribute.

| Item | Status |
|---|---|
| README one-command start | Partial. Demo mode runs with one command; full Docker stack needs an OIDC provider. README now links all docs. |
| Architecture diagram and walkthrough | Done: `docs/architecture/index.html` with numbered trace and viva sheet. The team must **redraw it by hand** and be able to do so in the viva. |
| Threat model, memory policy | Done: `docs/THREAT_MODEL.md`, `docs/MEMORY_POLICY.md` |
| Evaluation report, experiment log | Experiment log done (`docs/EXPERIMENTS.md`, `docs/ITERATIONS.md`). **No report outline** (W6 was not built). A person writes and owns the final report. |
| Contribution log | **Not done** (template was part of W6). A person fills it in. |
| Slides | Outline and talk track done: `docs/presentation/`. A person builds and owns the slides. |
| Backup demo recording | A person records it. Demo script: `docs/DEMO_SCRIPT.md`. |

## Things only people can do
Held-out cases (40+), clinical review of agent-drafted cases, 20+ judge labels, review of every Reflexion lesson, owning the attack set, real OIDC test, contribution log, final report, slides, backup recording, the viva. Also check the formal rubric when it arrives.
