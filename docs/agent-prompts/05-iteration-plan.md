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

1. **Now, in parallel:** `miss-analysis`, `safety-demos`, `agent-team`, `viva-story` pass 1. (The frontend agent is already running.) The miss analysis is short, so `agent-team` should find it merged or at least committed by the time it designs the medication specialist. If you prefer, start `agent-team` about an hour after `miss-analysis`.
2. **When each finishes,** review its branch (`git log main..iter/<name>`, read `docs/iter/<name>.md`, run the tests), then merge it into `dev` in this order: `miss-analysis`, `safety-demos`, `agent-team`.
3. **Then:** run `viva-story` pass 2 so the story, the question bank and the logs include everything.
4. **Then:** a small follow-up task for the frontend: add the team nodes to the Agent view manifest and wire the team graph into the demo stream (the catalogue is in `docs/iter/agent-team-nodes.md`).
5. **Last:** merge `dev` into `main`, bump the version (v0.3.0), tag.

## Who owns which files

See the table in `COMMON.md` section 4. The point: no two agents edit the same file, so your merges should be clean. Shared logs (`docs/ITERATIONS.md`, `docs/EXPERIMENTS.md`) are written only by `viva-story` pass 2, from each agent's `docs/iter/<name>.md`.

## Launch

From any terminal (the integration worktree holds the prompts):

```bash
cd ~/workspace/medscribe-integration-wt
bash docs/agent-prompts/launch.sh miss-analysis
bash docs/agent-prompts/launch.sh safety-demos
bash docs/agent-prompts/launch.sh agent-team
bash docs/agent-prompts/launch.sh viva-story 1
```

Watch: `tail -f ~/medscribe-iter-logs/<name>.log`. Stop: `kill $(cat ~/medscribe-iter-logs/<name>.pid)`.

## What only people can do (the agents leave markers for these)

Write the held-out cases (40+). Clinically review the dev cases (the miss analysis writes the list). Label 20+ examples for the judge. Answer the experience prompts in your own words (`docs/viva/EXPERIENCE_PROMPTS.md`). Fill the `[TEAM TO FILL]` markers. Build the slides and record the backup demo. Redraw the architecture by hand and practise the mock viva.
