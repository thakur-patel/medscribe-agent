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

## 4. Who owns which files (to avoid merge conflicts)

Four agents and a frontend agent work at the same time. **Edit only the files your brief owns.** If you need a change elsewhere, write it in your report as a request. New files are always fine if they are inside your area.

| Owner | Owns |
|---|---|
| Frontend agent (already running) | `web/**`, `src/medscribe/api/demo.py`, `configs/demo_offline/**`, `tests/c2/test_demo.py`, `docs/DEMO_SCRIPT.md`, `docs/AGENT_VIEW.md`, the "Demo web app" section of `docs/ARCHITECTURE.md`, the "Frontend" section of `docs/ASSUMPTIONS.md` |
| `miss-analysis` | `eval/miss_taxonomy.py`, `tests/test_miss_taxonomy.py`, `docs/iter/miss-analysis.md`, `docs/iter/clinical-review-list.md` |
| `agent-team` | `src/medscribe/agents/team/**`, `prompts/team_*`, `configs/team.yaml`, `eval/configs/agent_*.yaml`, `tests/team/**`, `docs/iter/agent-team*.md`, `docs/evidence/agent-*/`; plus a **minimal** edit to `eval/run.py` to register new pipeline names |
| `safety-demos` | `src/medscribe/api/c2.py` (approve, reject, return, edit routes), the approval gate node in `src/medscribe/agents/graph.py`, `scripts/**`, `tests/c2/test_approval_resume.py`, `tests/test_demo_*.py` (new files only), `docs/VIVA_DEMOS.md`, `docs/iter/safety-demos.md` |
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
env -u OPENROUTER_API_KEY uv run pytest -q    # baseline on main: 252 passed, 2 skipped (the 2 need Pango)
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
