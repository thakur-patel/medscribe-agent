# Next iteration plan: the agent architecture and the viva

The six things we want for the viva, and who does each:

| # | Viva item | Who does it |
|---|---|---|
| 1 | A real agent: supervisor plus specialists, against a single-agent baseline and the fixed workflow (E1), measured | agent `agent-team` (`07-agent-team.md`) |
| 2 | Planning: a plan object, and a replan with a trace | agent `agent-team` |
| 3 | The story: measure, read the misses, change one thing, measure again (I0 to I13) | agent `viva-story` (`09-viva-story.md`), pass 1 now, pass 2 later |
| 4 | Safety by design live: approval controls the graph, demos that always work, an honest weakness demo | agent `safety-demos` (`08-safety-demos.md`) |
| 5 | The Agent view as the demo screen | **done and merged** (PR #24: compact flow, Agent view, review badges, scripted offline scenarios), then a small follow-up to add the team nodes |
| 6 | Preparing for hard questions from our own experience | agent `viva-story` (question bank, experience prompts, rehearsal) |
| (feeds 1, 3, 6) | Read the medication misses before building more | agent `miss-analysis` (`06-miss-analysis.md`), **done and merged**. Finding: the model rarely misses; the checker and three validator rules lose the points |
| (from the miss analysis) | Fix three over-strict validator rules that drop correct values | agent `validator-fixes` (`10-validator-fixes.md`) |

## Agents, branches and costs

| Agent | Branch | Real model calls | Cap | Depends on |
|---|---|---|---|---|
| `miss-analysis` | `iter/miss-analysis` | none | US$0 | **merged into `dev`** |
| `safety-demos` | `iter/safety-demos` | none | US$0 | **merged into `dev`** |
| `agent-team` | `iter/agent-team` | yes | US$10 (stops real runs at US$8) | `miss-analysis` and `safety-demos` (both merged). Brief rewritten: expect no accuracy gain, measure cost and behaviour |
| `validator-fixes` | `iter/validator-fixes` | none (US$3 only if replay is impossible) | US$0 to US$3 | `miss-analysis` (merged) |
| `viva-story` pass 1 | `iter/viva-story` | none | US$0 | **merged into `dev`** |
| `viva-story` pass 2 | same branch | none | US$0 | `agent-team` and `validator-fixes` merged into `dev` |
| frontend | merged into `dev` (PR #24) | none | US$0 | done |

All agents work in their own worktree, commit locally, and **never push, merge or delete**. You merge.

## Order

**Done and merged into `dev`:** the frontend (PR #24), `miss-analysis`, `safety-demos`, `viva-story` pass 1 (`dev` passes 337 tests, 2 skipped, and `scripts/run_demos.py` passes 5 of 5).

1. **Now, in parallel:** `agent-team` (heavy: real model runs, capped at US$10) and `validator-fixes` (light, offline replay). They touch different files (`src/medscribe/agents/team/**` against `src/medscribe/grounding/**` and `pipeline/evidence_matcher.py`), so they do not conflict. `agent-team` pins the validator code at its start, so its comparison stays fair even if `validator-fixes` merges first.
2. **When each finishes,** review its branch (`git log dev..iter/<name>`, read `docs/iter/<name>.md`, run the tests), then merge it into `dev`: `validator-fixes` first (it is small), then `agent-team`.
3. **Then:** run `viva-story` pass 2 so the story, the question bank and the shared logs (ITERATIONS I11, I11b, I12, I13 and EXPERIMENTS 9, 9b, 10, 11) include everything.
4. **Left out of this final iteration (decided):** adding the team nodes to the Agent view and wiring the team graph into the demo stream. The catalogue for it will be in `docs/iter/agent-team-nodes.md`, so it can be done later. Until then the team exists as code, tests, traces and docs, and the web demo shows the fixed workflow only.
5. **Separately, before PR #23 can merge:** rebase `feat/review-edit-ux` onto the new `main`, fix the `source` hole (force `source = "ai"` where model output is parsed, `pipeline/c0.py:61`; honour `"doctor"` only from the authenticated edit route), keep line endings, and re-run the tests.
6. **Last:** merge `dev` into `main` (PR #22). **Release commits and tags happen on `main` only, after the merge.** `dev` carries no release or version-bump commits (it holds the v0.2.1 commit only because PR #24's branch was cut from `main`; the commit is identical to the one on `main`, so merging `dev` into `main` adds nothing). The v0.3.0 bump is made on `main` by Thakur.

## Protecting the demo and each other

The frontend work (PR #24) is merged into `dev`, so the new agents build on top of it. Every agent works in its own worktree. The briefs add these protections:

- **Files:** `COMMON.md` section 4 gives each agent its own files, and lists the frontend files (`web/**`, `demo.py`, `demo_offline.py`, `configs/demo_offline/**`, the demo tests) as off-limits for everyone except a later frontend follow-up.
- **Ports:** the agents may not use 8000, 5173, 8001 to 8004, 5432, 9090 or 3000, so a demo you are running stays up. They use in-process tests or port 0.
- **Shared git state:** no `git stash` (the stash list is shared by all worktrees), no `reset --hard`, `clean`, `gc`, `prune`, `rebase`, no branch deletion, no commands against other worktrees. No `pkill` or kill by name or port.
- **The graph and the router are frozen in shape.** `safety-demos` may change what happens inside the approval gate and add response fields, but must not rename or add nodes or edges, and must not change route paths, bodies or status codes the web app uses (the web app draws the workflow from the compiled graph and calls those routes).
- **Load:** agents run at low priority (`nice -n 10`), at most three at a time.

**The one place pieces meet at merge time:** `safety-demos` changes what the approve route does (it will resume the graph), and the web app's Review screen calls that route. The briefs only allow additive changes, so it should be safe. After merging `safety-demos`, run `uv run pytest -q` (includes `tests/c2/test_demo*.py`) and click through the demo once. Also read decision 1 in `docs/FRONTEND_REPORT.md`: approved drafts are locked, so a true "approved, then changed" state would need a backend change that is deliberately **not** in these briefs.

## Launch

From any terminal (the integration worktree holds the prompts):

```bash
cd ~/workspace/medscribe-integration-wt
bash docs/agent-prompts/launch.sh agent-team        # heavy, real model calls (cap US$10)
bash docs/agent-prompts/launch.sh validator-fixes   # light, offline
# later, after both are merged into dev:
bash docs/agent-prompts/launch.sh viva-story 2
```

Watch: `tail -f ~/medscribe-iter-logs/<name>.log`. Stop: `kill $(cat ~/medscribe-iter-logs/<name>.pid)`.

## Deferred on purpose

- **Showing the agent team in the web Agent view.** Left out of the final iteration. Do it later from `docs/iter/agent-team-nodes.md`.
- **Saved Optics test suite for the web app.** The frontend agent already did one Optics run in a live session (follow-up visit and original sample, 1280 px and 1024 px, reduced motion) and recorded it in `docs/FRONTEND_REPORT.md`. It did **not** save a suite, so `optics-lsp lint` was never run on one. Turning that run into a saved, linted suite (text locators, no XPath) is a separate later task. None of the iteration agents above use Optics or a browser, so they add no browser load while the demo is finished.
- **The Clinic view** (`04-clinic-view.md`, on `feat/dev-frontend`). When it is started later, treat its Optics section as optional until the saved-suite task above exists.

## What only people can do (the agents leave markers for these)

Write the held-out cases (40+). Clinically review the dev cases (the miss analysis writes the list). Label 20+ examples for the judge. Answer the experience prompts in your own words (`docs/viva/EXPERIENCE_PROMPTS.md`). Fill the `[TEAM TO FILL]` markers. Build the slides and record the backup demo. Redraw the architecture by hand and practise the mock viva.
