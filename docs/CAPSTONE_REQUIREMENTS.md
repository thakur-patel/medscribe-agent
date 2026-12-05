# Capstone requirements checklist

Source: `capstone_fullstack_projects.pdf` (24 October 2026), "The minimum bar", "Evaluation protocol" and "What to submit". Read directly from the PDF. The formal rubric and marks are "communicated separately" and are **not** in this file.

Status column is the state of the repository **before the overnight upgrade**. The wrap-up workstream (W10) updates it with the real end state.

| Area | What the guide requires | Status before overnight | Workstream |
|---|---|---|---|
| Retrieval | Ingest with source and date metadata. Hybrid search (BM25 + vectors with Reciprocal Rank Fusion), a reranker, one query-side technique, cite passage IDs. Evidence: Recall@5 on 30+ labelled queries, before and after one change. | Partial. Hybrid uses a weighted sum, not RRF. No reranker, no query technique, no Recall@k set. Candidates carry a `source_id`. | W5 |
| Tools and MCP | At least 3 FastMCP servers, typed inputs and outputs, structured errors, each tool marked read or write, write access only to the agent that needs it. Evidence: tool list with schemas and one test per tool. | 4 services exist. Use of FastMCP, typed errors, read/write marking and per-tool tests are not verified. | W3, W9 |
| Orchestration | LangGraph with typed state, conditional edges, one self-correction loop, a persistent checkpointer. Stop mid-run and resume. | Typed state and Postgres checkpointer yes. One trivial conditional edge. No loop. No resume demo. | W2, W9 |
| Memory | Trim or summarise short-term context. One long-term store with a written policy (what, when, who reads, correct or delete). Evidence: one-page policy and memory on vs off. | None. | W4 |
| Planning | Show the user a plan object. Replan when a tool result contradicts it. ReAct inside specialists. Evidence: a trace showing a replan. | None. | W2, W7 |
| Multi-agent | Supervisor plus at least 3 specialists, each with its own tools and a typed hand-off message. A single-agent baseline with the same tools and budget. | None. The current C2 graph is a fixed workflow, not agents. | W7 |
| Improvement | Reflexion loop. Failures become short written lessons that state when they apply. A person reviews every lesson. Retrieve only relevant lessons. Freeze the playbook before the held-out run. Evidence: held-out before and after, the playbook, one rejected lesson with the reason. | None. | W8 (machinery), human review |
| Evaluation and monitoring | Golden set of 60+ cases (about 20 dev, 40+ held-out, held-out in a folder the agent cannot read). Check outcomes, trajectories and tool use. LLM judge from a different family checked on 20+ human labels (Cohen's kappa). Traces for every run. Grafana dashboard. | 10 dev cases. No held-out. No judge. No traces. No dashboard. | W1, W6, human labels and held-out cases |
| Human control and hooks | Every world-changing action goes through `interrupt()` with approve, edit, reject. Approval tied to the exact payload. Pre-tool hooks (permission, budget), post-tool hooks (log, scrub). Evidence: live demo of an edit invalidating an earlier approval. | `interrupt()` and approve/edit/reject routes exist. Approval is not payload-bound. No hooks. | W3, W9 |
| Security | One-page threat model. Input and output guardrails. Each agent has only the tools it needs. Red-team suite of 30+ attacks including injection through your own data path. Evidence: attack success with defences off and on, and the false-block rate. | None. | W3 |
| Deployment | FastAPI with streaming. `docker compose up` starts the app, MCP servers, vector store, Prometheus and Grafana. Prompts and model IDs in one versioned config. Evaluation in CI that fails below a threshold. One working alert. Evidence: clean-machine install and one failed CI run explained. | FastAPI, Docker Compose (API, Postgres, 4 MCP services) and versioned config exist. Streaming not verified. No vector-store service, Prometheus, Grafana, CI or alert. | W1, W9 |

## Four experiments (guide definitions)
Each is a config file, not a code branch. Report task-success counts, policy violations, attack success, false blocks, cost per case, median and p95 latency, and errors (include failed and timed-out runs). Repeat the final held-out comparison 3 times and report the spread. A change made after viewing held-out results turns those cases into dev cases, and the report must say so.

| Experiment | Guide definition | MedScribe mapping | Workstream |
|---|---|---|---|
| E1 | Does the agent justify its cost? Fixed workflow (C0) vs one agent with all tools (C1) vs team of agents (C2), same model, tools and budget. | Repo `c0` (fixed workflow) vs new `agent_single` vs new `agent_team`. Repo `c1`, `c2` and `c2+repair` reported as extra rows. Note the guide's C0/C1/C2 names differ from the repo's. | W7 |
| E2 | Do the defences work? Off vs on, on the red-team suite and on clean cases. | Guardrails and payload-bound approval off vs on. | W3 |
| E3 | Did the lessons help? Held-out before and after the playbook, with the cost of generating lessons. Name any lesson that made results worse. | Playbook from dev failures, reviewed by a person, frozen. Held-out run needs human-written held-out cases. | W8, human |
| E4 | Signature ablation from the project brief. | MedScribe is a self-chosen project, so define it: repair loop on vs off (W2). Memory on vs off (W4) is the memory-area comparison. Confirm the choice with the faculty. | W2, W4 |

## Team roles and honest separations (guide)
- The person tuning the agent must **not** write the held-out cases. The person building the defences must **not** write the attacks. Role 1 (product and evaluation lead) owns both; Role 4 checks held-out cases against policy.
- Overnight agents followed this as far as possible: held-out cases are left to people, and a second agent (the reviewer) writes an independent attack set. A human still needs to own and review both.
- In the viva everyone redraws the architecture from memory and explains their own part.

## What to submit (guide)
README that starts everything with one command; own redrawn architecture diagram with numbered walkthrough; threat model page; memory policy page; evaluation report (4 to 6 pages); experiment log; contribution log; slides; backup demo recording. No API keys, private data or material you cannot redistribute.

| Item | Status |
|---|---|
| README one-command start | Partial. Demo mode runs with one command; full Docker stack needs an OIDC provider. |
| Architecture diagram and walkthrough | `docs/architecture/index.html` (W10), but the team must **redraw it by hand** and be able to do so in the viva. |
| Threat model, memory policy | W3, W4 |
| Evaluation report, experiment log | Outline and log: W6, W1+. A person writes and owns the final report. |
| Contribution log | Template: W6. A person fills it in from day one of the real work. |
| Slides | W10 provides an outline and talk track. A person builds and owns the slides. |
| Backup demo recording | A person records it. W9 provides the demo script. |

## Things only people can do
Held-out cases (40+), clinical review of agent-drafted cases, 20+ judge labels, review of every Reflexion lesson, owning the attack set, real OIDC test, contribution log, final report, slides, backup recording, the viva. Also check the formal rubric when it arrives.
