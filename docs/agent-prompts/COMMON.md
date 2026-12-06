# Common rules for every iteration agent

Read this file first. Your task brief comes after it and adds rules for your task. If the two disagree, the task brief wins.

## 1. What MedScribe is

A GenAI capstone for IIT Bombay ("Generative AI: From Foundations to Autonomous Agents"). MedScribe turns a doctor and patient consultation transcript into a **draft ePrescription** that the doctor reviews and approves. Principle: **the model proposes; code and the doctor decide.** Nothing on the prescription may be invented. Every field cites transcript line IDs, and anything not said stays empty and flagged.

All data is synthetic. Never add real patient data.

The team presents to professors, and each member is quizzed individually. Everything you build must be **explainable in plain words, measured, and written down honestly**.

## 2. Where the facts are (read what your task needs, do not skim)

- `docs/ITERATIONS.md`: the story so far, I0 to I10, each with trigger, change, result, learned.
- `docs/EXPERIMENTS.md`: one entry per measured run, with folders, cost and decision. Running cost total at the bottom.
- `docs/ARCHITECTURE.md`, `docs/EVALUATION.md`, `docs/THREAT_MODEL.md`, `docs/MEMORY_POLICY.md`, `docs/ASSUMPTIONS.md`, `docs/REVIEW_LOG.md`, `docs/CAPSTONE_REQUIREMENTS.md`.
- `docs/presentation/NUMBERS_TO_SHOW.md` and `TALK_TRACK.md`.
- `docs/evidence/<run>/summary.json`: committed copies of saved eval results. `eval/results/<run>/` holds the full runs (`cases.jsonl`, `summary.json`).
- Code: `src/medscribe/` (schemas, llm, pipeline, grounding, agents, control, guardrails, memory, retrieval, mcp_servers, api), `eval/` (runner, checkers, diagnose scripts), `prompts/`, `configs/`, `scripts/`, `tests/`.

## 3. Hard rules (never break)

1. **Work only in your own git worktree and branch** (the launcher creates them; the path and branch are named in your brief). Never touch the primary checkout (`/Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent`) or another agent's worktree.
2. **Never push. Never open a PR. Never merge. Never force anything. Never delete branches.** Commit locally on your branch in small commits with clear messages. Thakur merges.
3. **C0 is frozen.** Do not change `pipeline/c0*`, `prompts/c0_extract.v*.md`, or C0 behaviour. Never edit an existing prompt version: add a new file. New behaviour goes behind a feature flag or a new config, off by default.
4. **Never weaken the invariants.** Every non-null field has evidence line IDs. The post-check runs on every final prescription. Diagnosis and medication fields cannot cite non-doctor lines. No agent can approve a draft. Approval is bound to the exact draft content (`content_hash`). Add a test for each invariant your change touches.
5. **Synthetic data only. No secrets** in code, commits, logs, PR text or docs. Use `.env` (gitignored). Never print `.env`. Read the API key through the existing config path.
6. **Tests never call a model.** Use `FakeLLM`. Only the eval runner calls a real model, and only where your brief says so.
7. **Do not fabricate numbers.** Every number you write in a doc must be copied from a `summary.json` or a command output that you produced or that is already saved. If something was not run, write "not run" and why. Never quote an old test count: read it from `uv run pytest -q`.
8. **Held-out cases are written by people.** Never create or read `eval/golden/heldout/*.jsonl` content.
9. **Report negative results plainly.** A change that did not help is a finding, not a failure. Do not tune against the dev set until a number looks good without saying so. If you change a rule after seeing results, say so in the write-up (the dev set is then partly tuned on).
10. **Prefer boring, small dependencies.** Add one only if unavoidable, pin it, and record why in your doc.
11. If a command would delete data outside your worktree, or needs anything beyond `git`, `gh` (read-only), `uv`, `npm`, `docker`, stop and note it in your doc instead.

12. **Keep each file's line endings.** Some files on `main` use CRLF (for example `src/medscribe/api/c2.py`, `src/medscribe/pipeline/evidence_matcher.py`, `src/medscribe/pipeline/strict_schema.py`). An editor that rewrites them as LF turns a 10-line change into a 600-line diff and causes merge conflicts. Before every commit run `git diff --stat` and check that no file shows a change far larger than your edit. If a file's line endings flipped, restore them (`unix2dos` or `sed -i '' 's/$/\r/'`) before committing. Never convert a file's line endings in a feature commit.

## 3b. You share this machine and this git repository with other agents

The human (Thakur) may be running the demo app and a web dev server on this machine, and other iteration agents run beside you. The frontend work is merged into `dev` (PR #24), so you build on top of it. **Nothing you do may disturb the other worktrees or the running servers.**

1. **Ports.** Never bind or use ports **8000, 5173, 8001 to 8004, 5432, 9090, 3000** (the demo server, the web dev server, the MCP services, Postgres, Prometheus and Grafana). Prefer in-process tests (`TestClient`, `ASGITransport`). If a script truly needs a server, bind port `0` (a free port chosen by the system) and print it. Do not start `docker compose`.
2. **Processes.** Only stop processes that **you** started, by the PID you saved. Never use `pkill`, `killall`, or kill by name or by port. Never kill `uvicorn`, `node`, `vite`, `chromium` or `kiro-cli`.
3. **Git is shared between all worktrees.** Use only commands that act on your own branch and worktree. **Never use** `git stash` (the stash list is shared by every worktree, so a pop can restore another agent's work), `git reset --hard`, `git clean`, `git gc`, `git prune`, `git worktree remove`, `git worktree prune`, `git branch -D`, `git branch -m`, `git fetch --prune`, `git rebase`, `git checkout` of another branch, or any command with `-C` pointing at another worktree. Do not edit `.git/` or git config. Reading other branches is fine (`git log other`, `git show other:path`).
4. **Files outside your worktree** are read-only for you, including the other agents' worktrees and `~/workspace/medscribe-dev-wt`. Write only inside your worktree and your own log.
5. **Python environments are per worktree** (`uv sync` creates `.venv` in your worktree). Never point your tools at another worktree's `.venv`. Do not run `npm` unless your brief says so. Do not run `uv cache clean`.
6. **Be gentle on the machine.** Keep real eval runs to one at a time, with `--repeats` as your brief says. Do not run long loops in the background that outlive your session.
7. If something fails because another agent holds a resource (a port, a file lock), **wait and retry once, then work around it and note it**. Do not take the resource.

## 4. Who owns which files (to avoid merge conflicts)

Several agents work at the same time, and the frontend work (PR #24) is already merged into `dev`. **Edit only the files your brief owns.** If you need a change elsewhere, write it in your report as a request. New files are always fine if they are inside your area.

| Owner | Owns |
|---|---|
| Frontend (PR #24 is merged; a follow-up agent may start later) | `web/**`, `src/medscribe/api/demo.py`, `src/medscribe/api/demo_offline.py`, `configs/demo_offline/**`, `tests/c2/test_demo.py`, `tests/c2/test_demo_agentic.py`, `web/public/samples/**`, `docs/DEMO_SCRIPT.md`, `docs/AGENT_VIEW.md`, `docs/FRONTEND_REPORT.md`, `docs/evidence/frontend/**`, the "Demo web app" section of `docs/ARCHITECTURE.md`, the "Frontend" section of `docs/ASSUMPTIONS.md` |
| `miss-analysis` (done, merged) | `eval/miss_taxonomy.py`, `eval/checker_v3.py`, `tests/test_miss_taxonomy.py`, `docs/iter/miss-analysis.md`, `docs/iter/clinical-review-list.md`, `docs/evidence/miss-analysis/` |
| `validator-fixes` | `src/medscribe/pipeline/evidence_matcher.py`, `src/medscribe/grounding/**`, their tests, `docs/iter/validator-fixes.md`, `docs/evidence/validator-fixes/` |
| `agent-team` | `src/medscribe/agents/team/**`, `prompts/team_*`, `configs/team.yaml`, `eval/configs/agent_*.yaml`, `tests/team/**`, `docs/iter/agent-team*.md`, `docs/evidence/agent-*/`; plus a **minimal** edit to `eval/run.py` to register new pipeline names |
| `safety-demos` (done, merged) | `src/medscribe/api/c2.py` (approve, reject, return, edit routes), the approval gate node in `src/medscribe/agents/graph.py`, `scripts/**`, `tests/c2/test_approval_resume.py`, `tests/test_demo_*.py` (new files only), `docs/VIVA_DEMOS.md`, `docs/iter/safety-demos.md` |
| `viva-story` | `docs/viva/**`, `docs/journey/**`, `docs/presentation/**`, `docs/ITERATIONS.md`, `docs/EXPERIMENTS.md`, `docs/CAPSTONE_REQUIREMENTS.md` |

Your own notes, assumptions and results go in **`docs/iter/<your-name>.md`**, not in `docs/ASSUMPTIONS.md` or `docs/ITERATIONS.md`. The `viva-story` agent later consolidates them into the shared logs. Shared files you may append to without conflict: none. If you add a config entry to `configs/models.yaml`, add only new keys.

## 5. Evidence and experiments

- Run evals with `uv run python -m eval.run --config eval/configs/<name>.yaml --repeats 3`. Save results under `eval/results/` (already ignored or tracked as the repo does) and **copy each run's `summary.json` into `docs/evidence/<run>/`** as earlier iterations did.
- For each experiment write an entry in your `docs/iter/<name>.md` with: **Hypothesis**, **Setup** (git SHA, config, model, cases, repeats), **Result** (table copied from summaries), **Cost** (from summary cost fields), **Decision**, and **What this does not show**. Always include: precision, recall, medication exact recall, invented count (must stay 0), cost per case, median and p95 latency, and errors or timeouts.
- Say "synthetic, agent-drafted dev cases" wherever you report a number. There is no held-out result. Never claim one.
- Use the default cheap model (`openai/gpt-4.1-mini` through `configs/models.yaml`) unless your brief says otherwise.

## 6. Spend

Your brief gives a cap in US dollars for real model calls. Track spend from the `cost` fields of `summary.json` in a ledger table in your `docs/iter/<name>.md`. At 80% of the cap, stop real runs and finish with offline work. A brief that says "no model calls" means none.

## 7. Before you start

```bash
git status                       # clean, on your branch
uv sync
env -u OPENROUTER_API_KEY uv run pytest -q    # baseline on `dev`: 337 passed, 2 skipped (the 2 need Pango)
uv run ruff check . && uv run ruff format --check .
```
If the baseline fails, stop and write why in your doc. Do not fix unrelated tests.

## 8. Done means

- `uv run pytest -q` passes (same skips), `ruff check` and `ruff format --check` pass, and any web build you touched passes.
- Your doc and your final report are written, with commands and results copied from real output.
- Everything is committed on your branch. Nothing is pushed.

**Final report** (put it at the end of `docs/iter/<name>.md`, under 60 lines): what changed (files), what you ran and the real results, what you could not verify, what Thakur must decide, and requests for other owners' files.

## 9. Style

Plain, short sentences. Name things for what they do. No filler, no hype. Do not claim something works unless you ran it and saw it work. If a test, build or eval fails, say so and show the error.
