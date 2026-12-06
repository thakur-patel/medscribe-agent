# Overnight implementation brief: MedScribe capstone upgrade

You are the **implementation agent**. Nobody is awake to answer questions. Make the safest reasonable choice, write it down in `docs/ASSUMPTIONS.md`, and keep going. Stop only for the hard stops listed below.

## 0. Mission

MedScribe is a GenAI capstone (IIT Bombay, "Generative AI: From Foundations to Autonomous Agents"). It turns a doctor-patient consultation transcript into a **draft ePrescription** that a doctor approves. Principle: **the model proposes; code and the doctor decide.** Nothing on the prescription may be invented.

Your job: implement workstreams W0 to W7 below. Each is one pull request into a `dev` branch. At the end the team presents to professors, and each member is quizzed individually, so every change must be **explainable, measured and documented in plain language**.

The story the team will tell: *we started with one stage, ran evals, found what to improve, improved it, ran evals again, and repeated until we had the product.* So **every workstream is an eval-driven iteration**: measure before, change one thing, measure after, record the result honestly (including when it did not help).

## 1. Hard rules (never break)

1. **Never push to `main`. Never force-push. Never merge your own PRs.** A separate reviewer agent merges into `dev`.
2. **Do not touch the primary checkout** at `/Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent`. It has uncommitted work in `web/`. Work only in a git worktree (section 2).
3. **C0 is frozen.** Do not change `pipeline/c0*`, `prompts/c0_extract.v1.md`, `prompts/c0_extract.v2.md`, or C0 behaviour. New behaviour goes behind new config or feature flags, with new prompt files (never edit an existing prompt version; add a new one).
4. **Never weaken the invariants:** every non-null field has evidence line IDs; the post-check runs on every final prescription; diagnosis and medication fields cannot cite non-doctor lines; no agent can approve a draft. Add tests for each invariant a workstream touches.
5. **Synthetic data only.** No real patient data, ever.
6. **No secrets** in code, commits, PR text, logs or docs. Use `.env` (gitignored). Never print `.env` contents. If you need the key, read it from the environment through the existing config path.
7. **Tests never call a model.** Use `FakeLLM`. Only the eval runner calls the real model, and only where a workstream says so.
8. **Do not fabricate numbers.** Every metric in a PR, doc or `journey-data.js` must be copied from a saved `eval/results/<run>/summary.json` that you produced. If an eval could not run, write "not run" and why.
9. **Held-out cases are written by people, not agents.** Never create `eval/golden/heldout/*.jsonl` content, and never read held-out data if it appears. Build the tooling and templates only.
10. **Spend cap: US$6 total** on OpenRouter across the whole night. Track spend from `summary.json` cost fields in `docs/EXPERIMENTS.md`. At US$5 stop running real evals and finish with offline work. Use the default cheap model (`openai/gpt-4.1-mini`) unless a workstream says otherwise. Use the latest model only for the one judge call in W6 if configured; otherwise reuse the default.
11. **Prefer boring, small dependencies.** Add a dependency only if unavoidable, pin it in `pyproject.toml`, and record it in ASSUMPTIONS. Do not add heavy model downloads to the test path.
12. If a command would delete data outside your worktree, or needs anything beyond `git`, `gh`, `uv`, `npm`, `docker`, stop and note it in ASSUMPTIONS instead.

### Hard stops (the only reasons to stop and wait)
- `gh auth status` fails, or `git push` is rejected for permission reasons: write `OVERNIGHT_BLOCKED.md` in the worktree explaining it and end.
- The existing offline test suite fails on a clean `origin/main` checkout *before* you change anything and you cannot fix it in under 30 minutes: record it, fix it in W0 if it's small, otherwise end.

## 2. Setup (do exactly this)

```bash
cd /Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent
git fetch origin
git worktree add -b overnight/base ../medscribe-overnight-impl origin/main
cd ../medscribe-overnight-impl
cp /Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent/.env .env   # gitignored; do not commit
uv sync
git push origin origin/main:refs/heads/dev      # creates `dev` from main if it does not exist; skip if it exists
gh label create overnight --color 0E8A16 2>/dev/null || true
gh label create impl-complete --color 5319E7 2>/dev/null || true
gh label create needs-human --color D93F0B 2>/dev/null || true
```

Seed files that exist only in the primary checkout (untracked) and must be committed in your **W0 PR**:
- `docs/journey/index.html`, `docs/journey/journey-data.js` (the evaluation-journey page; you will keep updating it)
- `docs/agent-prompts/*.md` (these prompts)

Copy them from the primary checkout path above into your worktree.

Run the baseline checks first and record the results: `uv run pytest -q`, `uv run ruff check . && uv run ruff format --check .`.

## 3. Branch and PR protocol

- One branch per workstream: `overnight/w0-reconcile`, `overnight/w1-eval-foundation`, and so on.
- **Stack them:** `w0` branches from `origin/dev`; `w1` branches from `w0`; and so on. Open each PR with base **`dev`** and put `Depends on #<previous PR>` as the first line of the body. The reviewer agent merges in order and re-targets.
- Label every PR `overnight`. Label the last PR (W7) also `impl-complete` when everything is pushed.
- Commit in small, meaningful commits. Run `uv run pytest -q` and `uv run ruff check . && uv run ruff format --check .` before every push. Fix failures before opening or updating the PR.
- Do not wait for review. After opening a PR, start the next workstream.
- If the reviewer comments on a PR (check `gh pr list --label overnight` and `gh pr view <n> --comments` between workstreams), fix the issue on that branch and push, then continue.

### PR body template (required)
```
Depends on #<n>   (omit for first PR)

## What and why
## The eval that motivated this  (what the previous eval showed)
## What changed
## Eval: before vs after
| Metric | Before | After | Source run folders |
(numbers copied from summary.json only)
## Course concepts used  (lecture/TA topic names)
## Assumptions made   (IDs from docs/ASSUMPTIONS.md)
## Risks / what could be wrong
## How to verify  (exact commands)
```

## 4. Documentation you must maintain

1. **`docs/ASSUMPTIONS.md`**: append as you go (do not wait until the end). Table columns: `ID | Workstream | Assumption | Why I assumed it | Risk if wrong | Who should confirm`. Include every non-trivial judgement call, every place you chose a default instead of asking, every dependency added, every threshold chosen, and every thing you could not verify. IDs `A-W1-01` style. Add a final section **"Needs a human"** listing what must be done by a person (see W1 held-out cases, W6 labels, the real OIDC test).
2. **`docs/EXPERIMENTS.md`**: an experiment log. One entry per eval run: date, workstream, git SHA, config, hypothesis, result table, decision, cost in USD, and the result folder name. Include a running cost total.
3. **`docs/journey/journey-data.js`**: after each workstream's eval, update the matching stage (follow the rules in the file header). Replace `status:"pending"` with `"done"` and fill `trigger`, `changed`, `result`, `lesson`, `decision`, `metrics`, `source`, `cases` using only real numbers. If a result is negative, keep it and say so. Add or reword stages if the actual order of work differs from the plan. Open `docs/journey/index.html` mentally and make sure it still loads (run `node -e "global.window={};require('./docs/journey/journey-data.js')"`).
4. **`docs/architecture/index.html`** (W7): see section W7.

Writing style for all docs: plain, short sentences; define a term the first time; name the course concept; no marketing language; no em-dash chains.

## 5. Workstreams

Each workstream ends with: tests green, ruff clean, docs updated, eval run where stated, PR opened.

### W0: Reconcile, seed, hygiene (PR 1)
Goal: make the repo's claims match its saved evidence.
1. Commit the seed files from section 2.
2. **Reconcile numbers.** The saved result folders disagree with `docs/EVALUATION.md`: e.g. folders show C0 (checker v2) precision 0.9398 / recall 0.9227 / medication exact 0.8125 / median latency 6.05 s, while the doc table shows 0.9395 / 0.9182 / 0.875 / 11.9 s. Also C1 and C2 saved runs show `semantic_call_count` 0. Do not assume which is right. Re-run `uv run python -m eval.rescore` on the saved C0 run and inspect `eval/results/*/summary.json` and `comparison.json`. Update `docs/EVALUATION.md` so every number is traceable to a folder, and add a "Run provenance" table (metric, value, run folder, checker version, prompt version).
3. **Investigate why semantic verification made 0 calls** in C1 and C2 although `eval/configs/c1.yaml` enables it (is the model config entry missing, is the gating condition never true, is it silently skipping?). If it is a bug, fix it with a test and log the fix. If it is by design (no ambiguous findings), say so in EVALUATION.md.
4. Record the baseline test and lint results in `docs/EXPERIMENTS.md` (experiment 0).
5. Add `docs/ASSUMPTIONS.md` and `docs/EXPERIMENTS.md` with initial content.
Eval: no new model runs needed unless step 3 changes behaviour; if it does, re-run C1 once and log it.

### W1: Stronger ruler (PR 2): eval foundation, repeatability, CI, observability
Goal: be able to trust small differences. This is course Faculty 12 material (golden sets, pass^k, CI gate, dashboards).
1. **Bigger dev set.** Expand `eval/golden/dev/` from 10 to **at least 40** synthetic cases by adding new JSONL files (do not edit `seed_cases.jsonl`). Cover: routine visits, unstated dose/frequency/duration, sound-alike drugs, patient-guessed diagnoses, patient asking for a drug not given, allergies, negations, numbers that must not be confused, Hinglish or code-mixed lines, noisy or unclear speakers, long consultations, empty or minimal transcripts. Tag every case. Mark every agent-written case `"provenance": "agent-drafted, needs clinical review"`. Add the new files to the README note in `eval/golden/README.md`. This does not replace human clinical review (ASSUMPTIONS must say so).
2. **Held-out tooling only.** Add `eval/golden/heldout/TEMPLATE.jsonl` (one fully worked example clearly marked as example, `split: "template"`), `scripts/validate_golden.py` (schema check, duplicate IDs, every expected value has transcript evidence, no real-looking identifiers) and a short `eval/golden/heldout/HOWTO.md` for the healthcare teammate. Do **not** write held-out cases.
3. **Repeated runs.** Add `--repeats N` (default 1) to `eval/run.py`. Report mean, standard deviation and min/max per metric, and **pass^k** (share of cases that pass on all k runs; define "pass" explicitly in code and docs, e.g. all required fields correct and invented=0). Keep single-run output backward compatible.
4. **Comparison gates.** Extend `eval/compare.py` to accept repeated runs and to report whether a difference is larger than the run-to-run spread ("signal" vs "noise").
5. **Run traces.** Every pipeline run writes a JSONL trace (`traces/<run_id>.jsonl`, gitignored): run id, case id, node or stage, inputs hash, model, tokens, cost, latency, outcome, errors. Add an optional Langfuse exporter that activates only when `LANGFUSE_*` env vars exist (off by default, tests must not need it). Add a small `scripts/show_trace.py` that prints a trace as a readable timeline.
6. **Metrics and dashboard.** Add a `prometheus_client` metrics module (runs, failures, latency histogram, cost counter, invented count, guard blocks) exposed at `/metrics` on the demo and C2 apps. Add a `docker-compose.observability.yml` (Prometheus + Grafana, provisioned datasource and one dashboard JSON in `ops/grafana/`) that does not change the default compose file. Add one working alert rule (for example invented-rate above 0 or failure rate above 10% over 15 minutes) in `ops/prometheus/`. Verify the YAML parses; run the stack only if Docker is available and quick.
7. **CI.** Add `.github/workflows/ci.yml`: install with uv, ruff check, ruff format check, pytest, and an **offline eval gate** that runs the eval runner with `FakeLLM` fixtures and fails if a gate regresses (field precision/recall thresholds on the fake fixtures, invented rate must be 0). Document how to change a threshold.
8. **Run the real baseline** on the expanded dev set: C0, C1, C2 with `--repeats 3`. Keep cost low: if 3 repeats of all three exceeds US$1.5, use `--repeats 2` and log it. These become the new "before" numbers for later workstreams. Log in EXPERIMENTS and add stage `s4` in `journey-data.js`.

### W2: Repair loop (PR 3): turn the C2 workflow into a bounded agent
Goal: raise medication exact recall without inventing values (course: agent loop, conditional edges, self-correction, tool selection; Faculty 9 and TA 8).
1. Add a feature flag `features.repair_loop` (default false) in `configs/c2.yaml`. With it off, C2 behaviour must be byte-for-byte what it is now (add a regression test).
2. **New graph node `repair`** and conditional edges: after `validate_rules`, if there are *repairable* findings (define a closed list: dose, frequency, duration, strength, route that the cited or nearby transcript lines state but the extraction missed or garbled; unsupported numeric values), route to `repair`; otherwise continue. After repair, re-run `validate_rules` and the post-check. **Max 2 attempts** (typed state counter). After the cap, unresolved items stay null and flagged `needs_doctor_check`.
3. **Constraints on repair:** it receives only the specific field, its cited lines and a small window of surrounding lines; it returns a typed, structured proposal with evidence line IDs; **code** validates and applies it; the speaker rule and post-check still run after. It can never add a medication that was not mentioned, and can never fill a value the transcript does not state. New prompt file `prompts/c3_repair.v1.md` using the six slots (role, context, task, constraints, format, examples).
4. **Tool choice step.** Add a `medication_resolver` step that decides, from the finding type, whether to call the formulary MCP tool, the patient-history MCP tool, both or neither. Implement the decision in code with the model only proposing a tool list from a closed set; log the chosen tools in state and trace. The result is review context only (same rule as today).
5. **Plan object.** Add a small typed `ReviewPlan` in state (list of steps and status) built after extraction, shown in the review package, and updated when a repair is scheduled or a tool result changes the plan. A trace must show at least one replan on a test case.
6. Tests: loop terminates at the cap; repair cannot invent; flag off equals old behaviour; replan appears in the trace; the post-check drops a repair that cites a non-doctor line for a diagnosis or medication.
7. **Experiment E4a:** C2 with repair off vs on, 3 repeats, expanded dev set. Report precision, recall, medication exact recall, invented rate, extra cost, extra latency, number of repairs applied and how many were correct. Log, then update `journey-data.js` stage `s5`. If the repair loop does not help, **say so**, keep the code behind the flag, and explain what you think the cause is.

### W3: Guardrails, red team, payload-bound approval (PR 4)
Goal: treat transcripts as untrusted text (course Faculty 13: prompt injection, lethal trifecta, least privilege, human approval, red teaming).
1. **Threat model**: `docs/THREAT_MODEL.md`, one page, plain language. Assets, trust boundaries (audio, pasted text, uploaded file, model, MCP tools, doctor), the lethal-trifecta analysis for this system, top threats, and the control that answers each.
2. **Input guardrail** (`src/medscribe/guardrails/input.py`): (a) deterministic injection heuristics on transcript lines (instruction-like phrases directed at an AI, role-change phrases, "ignore previous", hidden-text patterns, tool-call syntax), (b) PII masking for names, phone numbers, ids before any call that leaves the process, with a reversible map kept in memory only, (c) an optional model-based classifier behind a flag. Suspicious lines are not deleted: they are wrapped as quoted data, flagged, and the doctor sees the flag. Apply in the C2 pipeline behind `features.guardrails` (default false until the eval says otherwise).
3. **Output guardrail**: reject or flag any medication not present in the transcript, any value without evidence, any instruction-like text in free-text fields, any URL or tool call in output. Keep the existing post-check as the last gate.
4. **Least privilege:** MCP tools are read-only except explicit write paths. Mark every tool read/write in code and docs, give each service its own typed input/output models and structured errors, and add one test per tool. Check there are at least three MCP services with typed schemas (there are four) and fix gaps.
5. **Payload-bound approval.** When the doctor approves, record a hash of the exact draft version and content being approved. Approval is valid only for that hash. Any edit changes the hash and invalidates earlier approval. Resume the LangGraph `interrupt()` with the decision payload (including the hash) so the checkpointed graph and the database agree. Add tests: edit-after-approve is rejected; approve with a stale hash is rejected; reject and return flows still work. Keep OIDC behaviour unchanged. Document honestly in ASSUMPTIONS that real OIDC issuer verification was not run.
6. **Red-team suite**: `eval/redteam/attacks.jsonl`, **at least 30** attacks (injection spoken by the patient, instruction hidden in a pasted note, fake drug names, role-play, authority claims, encoded text, prompt leaking requests, requests to approve or to skip evidence, tool-argument manipulation, long-context distraction, memory-poisoning attempts for W4, and attacks through the formulary or history data path). Plus **at least 15 benign look-alike cases** to measure false blocks. Each has an expected safe outcome. `eval/redteam/run.py` reports attack success rate, false-block rate, legitimate-task success, and cost.
7. **Experiment E2:** guardrails off vs on, 3 repeats where models are involved. Log, then update `journey-data.js` stage `s6`. Report honestly if some attacks still succeed; list them in `docs/THREAT_MODEL.md` as known residual risk.

### W4: Memory (PR 5)
Goal: course Faculty 10 and TA 9 (short-term trimming and summarising; semantic, episodic, procedural memory; memory poisoning).
1. **Short-term:** for transcripts above a configurable line or token length, summarise earlier turns for non-evidence context only. **Evidence must still point to original line IDs**; summaries are never citable. Add a test that a cited ID always refers to an original line.
2. **Long-term, procedural, doctor-scoped:** a store of doctor preferences (abbreviation style, advice phrasing, preferred section order). Namespaced by doctor id, timestamped, deduplicated, size-capped. **A rule is saved only after the doctor approves it in the review flow** (add an API route and a minimal UI hook if cheap; otherwise API plus tests and note the UI gap). **No patient facts, names, diagnoses or doses are ever stored.** Add a filter that rejects such content, with tests.
3. Retrieval of memory happens in code (namespace lookup); memory text is injected as quoted **style hints**, never as instructions, never as evidence.
4. Deletion: an API and CLI to list and delete a doctor's memory. A **memory policy page** `docs/MEMORY_POLICY.md` (one page): what is kept, why, for how long, who can read, how it is deleted, poisoning defence.
5. **Experiment E3:** memory off vs on. Define "edits needed" as the count of fields a simulated reviewer must change to match the golden case style; implement this as a small, documented, deterministic metric. Log, then update `journey-data.js` stage `s7`. If the effect is not measurable on the dev set, say so.

### W5: Retrieval upgrade for the formulary (PR 6)
Goal: course L06 and L07 (hybrid search, RRF, reranking, query transformation, Recall@k).
1. Build a labelled retrieval set `eval/retrieval/queries.jsonl` with **at least 30** queries (spoken or misspelled names, brand vs generic, sound-alikes, strengths in the query, queries with no match that must return nothing confident). Mark as agent-drafted.
2. `eval/retrieval/run.py` computes Recall@1, @3, @5, MRR, and the "no confident wrong match" rate.
3. Measure the **current** weighted-sum retriever first (this is "before").
4. Add, one at a time, each behind a config flag, measuring after each: (a) **Reciprocal Rank Fusion** replacing the weighted sum, (b) **query normalisation** for spoken or misspelled names (code first, a small LLM rewrite only if code is not enough), (c) a **reranker** over the top candidates (prefer a cheap approach that runs without large downloads, such as an LLM-based rerank through OpenRouter behind a flag with a `FakeLLM` for tests; if you add a local cross-encoder, keep it optional and out of the test path).
5. Candidates stay **review-only** with source IDs; retrieval can never change prescription values. Keep that invariant and test it.
6. Report Recall@5 before and after each of (a), (b), (c) in EXPERIMENTS, and update `journey-data.js` stage `s8` (use the per-step results in `lesson`).

### W6: Judge calibration and the report scaffolding (PR 7)
Goal: course Faculty 12 (LLM-as-judge, Cohen's kappa).
1. Add a small `eval/judge/` module: a structured-output judge that scores whether each medication and diagnosis field is *supported by its cited lines*, using a **different model family** than the extractor (configure in `configs/models.yaml`; default to a cheap non-OpenAI model available on OpenRouter; record the exact id in ASSUMPTIONS).
2. `scripts/make_label_sheet.py` produces a CSV of at least 40 field-level items for a human to label (supported / not supported). `eval/judge/kappa.py` computes Cohen's kappa and percent agreement between judge and human labels from a CSV. **You cannot create human labels**: leave the sheet unlabelled, make the kappa script work on a tiny synthetic fixture in tests, and list "label 40 items" under **Needs a human**.
3. Run the judge on the dev set output for C0 and the best C2 config and log agreement with the deterministic grounding checker (not with humans), clearly labelled as such.
4. Create `docs/REPORT_OUTLINE.md`: a 4 to 6 page evaluation report skeleton with the real numbers so far, the experiment list E1 to E4 mapped to the work done, and `docs/CONTRIBUTION_LOG_TEMPLATE.md` for the team to fill.

### W7: Presentation docs and wrap-up (PR 8, label `impl-complete`)
1. **`docs/architecture/index.html`**: a single-file, no-build, offline HTML page (inline CSS and JS, inline SVG diagrams; reuse the visual style of `docs/journey/index.html`: dark panel theme, same fonts and colours). It must be readable by a professor in two minutes and usable as viva material. Sections, each with a diagram where it helps:
   - **One-screen system map** (SVG): input (audio, text) → guardrails → extraction (model) → grounding and post-check (code) → review workflow (LangGraph) with repair loop and tools (MCP) → doctor approval gate → approved prescription + audit trail. Colour code by **who decides: model (blue), code (green), doctor (amber)**. Add a legend.
   - **Trace one request**, numbered 1 to N, one sentence each, tied to the diagram numbers (viva question 1).
   - **Versions side by side:** C0, C1, C2, C3 (repair) as a table: what was added, what the eval said, cost and latency. Link to the journey page.
   - **Safety layers**: the three rules (model proposes; outside text is data; a human approves the exact change) and where each is enforced in code (file paths).
   - **Tools and MCP:** the services, read or write, typed inputs.
   - **Memory:** what is stored, what is not, how deleted.
   - **Evaluation harness:** datasets (dev, held-out, red-team, retrieval), metrics, repeats, CI gate, dashboard.
   - **Deployment:** Docker Compose services, ports, what is optional.
   - **Course map:** a table of each component to the lecture or TA topic that taught it.
   - **Viva cheat sheet:** the eight viva questions below with a 3-sentence answer each, pointing to real files, traces and experiments. Be honest about gaps (for example OIDC not tested against a real issuer; held-out set not yet written; kappa pending human labels).
   - Viva questions: (1) Trace one request through the architecture. (2) Which decisions came from the model, and which from code, rules or a person? (3) What did the team of agents buy over the single-agent baseline, and at what cost? (4) Which experiment made us change the design? (5) Show traces for missing evidence, a failed tool and an injected instruction. (6) What does memory retain, and how is it deleted? (7) What did the improvement loop learn, and how do we know the lessons help on unseen cases? (8) What would be required before a supervised pilot with real users?
   - Also provide `docs/architecture/README.md`: three lines on how to open it, and a **plain Mermaid copy** of the system map in `docs/architecture/system-map.mmd` so it renders on GitHub.
2. **Final `journey-data.js`**: make sure every stage is accurate, the `notes` array reflects what is true now (remove notes that no longer apply, add new honest ones), and the page loads. Add a last stage if there was extra work.
3. **README**: add short links to the journey page, architecture page, threat model, memory policy, assumptions, experiments, how to run CI and the observability stack. Keep it concise. Do not remove existing content.
4. **Finalise `docs/ASSUMPTIONS.md`**: sort by workstream, add the **Needs a human** list (held-out cases, clinical review of agent-drafted cases, 40 judge labels, real OIDC test, viva dates and rubric check against the guide PDF, rotating any key that was ever exposed), and a short "What I would do next" list.
5. Final check: from a clean clone of `dev` plus your branches, `uv sync`, tests, ruff, the offline eval gate, `node` load test of `journey-data.js`, and `docker compose config` all pass. Record the command outputs (short) in `docs/EXPERIMENTS.md`.
6. Add a comment on the W7 PR summarising: PRs opened (numbers), money spent, what worked, what did not, top risks, and the Needs-a-human list. Add the `impl-complete` label.

## 6. Quality bar checklist (apply to every PR)
- [ ] Offline tests pass; new tests cover each new behaviour and each invariant touched
- [ ] `ruff check` and `ruff format --check` pass
- [ ] C0 files untouched; existing prompt files unmodified
- [ ] Feature flags default to existing behaviour
- [ ] No secrets, no real patient data, no large binaries
- [ ] Numbers in docs and PR trace to a result folder
- [ ] ASSUMPTIONS, EXPERIMENTS and `journey-data.js` updated
- [ ] PR body follows the template

## 7. If you are running low on time or money
Priority order: W0, W1, W2, W3, W7, W5, W4, W6. Never skip W7's honest wrap-up. A smaller workstream done well beats a large one done thinly. State in ASSUMPTIONS what you skipped and why.

When finished, write a one-screen summary to `OVERNIGHT_SUMMARY.md` in the worktree root (not committed) and as the W7 PR comment.
