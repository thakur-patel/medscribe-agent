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
| (feeds 1, 3, 6) | Read the medication misses before building more | agent `miss-analysis` (`06-miss-analysis.md`) |

## Agents, branches and costs

| Agent | Branch | Real model calls | Cap | Depends on |
|---|---|---|---|---|
| `miss-analysis` | `iter/miss-analysis` | none | US$0 | nothing |
| `safety-demos` | `iter/safety-demos` | none | US$0 | nothing |
| `agent-team` | `iter/agent-team` | yes | US$10 (stops real runs at US$8) | reads `miss-analysis` output if it exists |
| `viva-story` pass 1 | `iter/viva-story` | none | US$0 | nothing (uses I0 to I10) |
| `viva-story` pass 2 | same branch | none | US$0 | the other three merged into `dev` |
| frontend | merged into `dev` (PR #24) | none | US$0 | done |

All agents work in their own worktree, commit locally, and **never push, merge or delete**. You merge.

## Order

1. **Wave 1, now, in parallel (all light, no real model calls):** `miss-analysis`, `safety-demos`, `viva-story` pass 1. The launcher allows three iteration agents at once by default (`MAX_PARALLEL=3`) so the machine stays responsive.
2. **Wave 2, when `miss-analysis` has finished (usually within an hour or two):** `agent-team`. It is the only heavy one (real model runs, about one hour of evals), and it benefits from the miss analysis. Its evals run one at a time.
3. **When each finishes,** review its branch (`git log dev..iter/<name>`, read `docs/iter/<name>.md`, run the tests), then merge it into `dev` in this order: `miss-analysis`, `safety-demos`, `agent-team`. (The frontend work, PR #24, is already merged.)
4. **Then:** run `viva-story` pass 2 so the story, the question bank and the logs include everything.
5. **Then:** a small follow-up task for the frontend: add the team nodes to the Agent view manifest and wire the team graph into the demo stream (the catalogue is in `docs/iter/agent-team-nodes.md`).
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
# Wave 1 (light, no real model calls):
bash docs/agent-prompts/launch.sh miss-analysis
bash docs/agent-prompts/launch.sh safety-demos
bash docs/agent-prompts/launch.sh viva-story 1
# Wave 2, after miss-analysis has finished:
bash docs/agent-prompts/launch.sh agent-team
```

Watch: `tail -f ~/medscribe-iter-logs/<name>.log`. Stop: `kill $(cat ~/medscribe-iter-logs/<name>.pid)`.

## Deferred on purpose

- **Saved Optics test suite for the web app.** The frontend agent already did one Optics run in a live session (follow-up visit and original sample, 1280 px and 1024 px, reduced motion) and recorded it in `docs/FRONTEND_REPORT.md`. It did **not** save a suite, so `optics-lsp lint` was never run on one. Turning that run into a saved, linted suite (text locators, no XPath) is a separate later task. None of the iteration agents above use Optics or a browser, so they add no browser load while the demo is finished.
- **The Clinic view** (`04-clinic-view.md`, on `feat/dev-frontend`). When it is started later, treat its Optics section as optional until the saved-suite task above exists.

## What only people can do (the agents leave markers for these)

Write the held-out cases (40+). Clinically review the dev cases (the miss analysis writes the list). Label 20+ examples for the judge. Answer the experience prompts in your own words (`docs/viva/EXPERIENCE_PROMPTS.md`). Fill the `[TEAM TO FILL]` markers. Build the slides and record the backup demo. Redraw the architecture by hand and practise the mock viva.
