# Next iteration plan: the agent architecture and the viva

The six things we want for the viva, and who does each:

| # | Viva item | Who does it |
|---|---|---|
| 1 | A real agent: supervisor plus specialists, against a single-agent baseline and the fixed workflow (E1), measured | agent `agent-team` (`07-agent-team.md`) |
| 2 | Planning: a plan object, and a replan with a trace | agent `agent-team` |
| 3 | The story: measure, read the misses, change one thing, measure again (I0 to I13) | agent `viva-story` (`09-viva-story.md`), pass 1 now, pass 2 later |
| 4 | Safety by design live: approval controls the graph, demos that always work, an honest weakness demo | agent `safety-demos` (`08-safety-demos.md`) |
| 5 | The Agent view as the demo screen | the frontend agent (`03-frontend.md`, running), then a small follow-up to add the team nodes |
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
| frontend (already running) | `feat/dev-frontend` | none | US$0 | nothing |

All agents work in their own worktree, commit locally, and **never push, merge or delete**. You merge.

## Order

1. **Wave 1, now, in parallel (all light, no real model calls):** `miss-analysis`, `safety-demos`, `viva-story` pass 1. The launcher allows three iteration agents at once by default (`MAX_PARALLEL=3`) so the machine stays responsive for the frontend agent.
2. **Wave 2, when `miss-analysis` has finished (usually within an hour or two):** `agent-team`. It is the only heavy one (real model runs, about one hour of evals), and it benefits from the miss analysis. Its evals run one at a time.
3. **When each finishes,** review its branch (`git log dev..iter/<name>`, read `docs/iter/<name>.md`, run the tests), then merge it into `dev` in this order: **frontend first** (`feat/dev-frontend`, see below), then `miss-analysis`, `safety-demos`, `agent-team`.
4. **Then:** run `viva-story` pass 2 so the story, the question bank and the logs include everything.
5. **Then:** a small follow-up task for the frontend: add the team nodes to the Agent view manifest and wire the team graph into the demo stream (the catalogue is in `docs/iter/agent-team-nodes.md`).
6. **Last:** merge `dev` into `main`, bump the version (v0.3.0), tag.

## Protecting the running frontend agent

The frontend agent works in `~/workspace/medscribe-fe-wt` on `feat/dev-frontend`. I checked what it has changed so far (demo server, offline scenarios, `web/**`, its two demo test files) against every file these briefs let the new agents edit: **there is no overlap.** The briefs add these protections:

- **Files:** `COMMON.md` section 4 lists the frontend agent's files as off-limits, including `demo_offline.py` and `test_demo_agentic.py` that it created.
- **Ports:** the new agents may not use 8000, 5173, 8001 to 8004, 5432, 9090 or 3000. The frontend agent's demo server is on 8000 right now. They use in-process tests or port 0.
- **Shared git state:** no `git stash` (the stash list is shared by all worktrees), no `reset --hard`, `clean`, `gc`, `prune`, `rebase`, no branch deletion, no commands against other worktrees. No `pkill` or kill by name or port.
- **The graph and the router are frozen in shape.** `safety-demos` may change what happens inside the approval gate and add response fields, but must not rename or add nodes or edges, and must not change route paths, bodies or status codes the web app uses, because the frontend draws the workflow from the compiled graph and calls those routes.
- **Load:** the launcher runs each agent at low priority (`nice -n 10`) and limits parallel agents.
- **Nothing is installed or built in the frontend worktree.** Each agent has its own worktree and its own Python environment.

**One thing to watch at merge time:** `safety-demos` changes what the approve route does (it will resume the graph). The frontend's Review screen and its end-to-end tests call that route. **Merge the frontend branch first**, then merge `safety-demos` and re-run `uv run pytest -q` and the frontend's Optics run once. The briefs make this safe by only adding to responses, but it is the one place the two pieces of work touch.

## Who owns which files

See the table in `COMMON.md` section 4. The point: no two agents edit the same file, so your merges should be clean. Shared logs (`docs/ITERATIONS.md`, `docs/EXPERIMENTS.md`) are written only by `viva-story` pass 2, from each agent's `docs/iter/<name>.md`.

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
