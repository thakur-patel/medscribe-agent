# Task: the viva story, and preparing for the hard questions

Agent name: `viva-story`. Worktree `~/workspace/medscribe-viva-story-wt`, branch `iter/viva-story`. **Model spend cap: US$0. Make no real model calls.** Read `docs/agent-prompts/COMMON.md` first.

The launcher adds a line `PASS=1` or `PASS=2` after this brief. Do only the work for your pass.

- **PASS=1 (now):** tell the story of I0 to I10 and build the question bank from what the repository already contains.
- **PASS=2 (later, after the other branches are merged into `dev`):** add the new iterations (I11 miss analysis, I12 agent team, I13 planning and replan, the approval and demo work), update the shared logs, and refresh everything from PASS=1.

## Why

The professors are most interested in the agent architecture, and a good presentation is a story, not a feature list. Our best story is already in the repo: **we repeated one loop, measure, read the misses, change one thing, measure again, and several changes did not help, and we said so.** The viva will also probe whether each student understands the work. The best-prepared answers come from what actually happened while building: the surprises, the wrong turns, and the reasons.

You can mine the written record. You cannot know what the team members personally remember, who did what, or what they felt. **Never invent that.** Mark such places `[TEAM TO FILL]`, and write prompts that help the team fill them in their own words.

## Sources you may use (read-only)

`docs/ITERATIONS.md` (the "Learned" lines are gold), `docs/EXPERIMENTS.md`, `docs/REVIEW_LOG.md` (the open concerns), `docs/ASSUMPTIONS.md`, `docs/THREAT_MODEL.md`, `docs/MEMORY_POLICY.md`, `docs/CAPSTONE_REQUIREMENTS.md`, `docs/presentation/*`, `docs/journey/*`, `docs/architecture/*`, `docs/FRONTEND_REPORT.md` and `docs/AGENT_VIEW.md` (the Agent view and the scripted offline scenarios, PR #24), `git log` (commit messages show the order and the reasoning), and pull request descriptions through `gh pr view <n> --json title,body,comments` (**read-only**; PRs 1 to 23 exist). Saved evidence under `docs/evidence/`. For PASS=2, also the other branches' `docs/iter/*.md` after they are merged into `dev`.

## Deliverables, PASS=1

### 1. `docs/viva/STORY.md`: the story arc
A narrative, in plain language, of how MedScribe was built. Not a list of features. Structure:
- **The problem and the rule** (one paragraph): "the model proposes; code and the doctor decide."
- **The loop** (one paragraph): measure, read the misses, change one thing, measure again.
- **One block per turn of the loop, I0 to I10**, each with: *what we believed*, *what we measured*, *what we found*, *what we changed* and *what it taught us*. Give the **failures and reversals** the same weight as the wins. These are the strongest parts and must be told well: the ruler was unfair (I0 to I1: 0.777 to 0.940 with the same outputs); the bigger set reversed the 10-case story (I5); the repair loop v1 made it worse and we found why (I6); our own red team at 0% did not carry over to the independent set (I7); memory v1 lost values and v2 fixed it by moving the work into code (I10). Pull the exact numbers from `docs/presentation/NUMBERS_TO_SHOW.md` and check each against its `summary.json` in `docs/evidence/` before you write it.
- **Three recurring lessons** you can show are repeated across turns (for example: measure the ruler before the model; when the model is unreliable, move the work into code; a result on your own test set is not a result).
- **What we would do differently** and **what is still open** (taken from the REVIEW_LOG concerns and the CAPSTONE_REQUIREMENTS "not done" rows, said plainly).
- Three lengths of the same story: **a 3-minute version, an 8-minute version, and a 15-minute version** with the slide-by-slide order from `docs/presentation/TALK_TRACK.md`. Mark every place where a person should say something in their own words with `[TEAM TO FILL]`.

### 2. `docs/viva/QUESTIONS.md`: the question bank
Questions a professor is likely to ask, **drawn from what happened while building**, each with:
- **Question**.
- **Short answer** (30 seconds, first person plural, plain words).
- **Evidence** (the file, run folder, test, or demo that backs it up).
- **Likely follow-up** and its answer.
- **The trap**: the overclaim or the dodge to avoid, and why. (For example: "We did not run a held-out set. Never say 'unseen accuracy'.")

Cover at least these groups, with the most weight on the first two:
- **Agent architecture:** why a fixed workflow before an agent; what is a bounded agent and why is the repair step one; what is the difference between a workflow, an agent and a team; why LangGraph; what is `interrupt()` and what does the checkpointer give you; why are the MCP services read-only; what each tool is allowed to do; what ReAct is and where it appears; what a plan object and a replan are. (For PASS=1 explain what exists and say honestly that the supervisor-and-specialists team is in progress. PASS=2 fills the team answers from the results.)
- **Hard questions from our own experience:** *Why did the repair loop not help? Why is C1 slower and no better than C0? Why did the 48-case set reverse the 10-case result? Why do the guardrails leak on the independent attacks, and what is in that leak? Why did memory v1 fail? What does a result on dev cases prove, and what does a held-out set add? The test cases were drafted by an agent. Is that circular? Why did your precision look bad at first and what did you change? How can your own 0% be real when the independent set shows 36%?*
- **Evaluation:** what are precision, recall and medication exact recall here; what is pass^k and why repeat three times; what is the ruler problem; what is an LLM judge and why is it unbuilt; what is Cohen's kappa for.
- **Safety and trust:** why the post-check is code and not a prompt; the speaker rule and its cost (a patient saying "yes" can cause a drop); payload-bound approval; what happens on an edit after approval; what happens if the server dies; why the demo has no login and why it must not be exposed.
- **Data and ethics:** synthetic data only, no real patients; what changes with real data (consent, storage, logs, who sees what); what the memory policy says.
- **Cost and production:** cost per draft and per case; latency; what the Docker stack needs (an identity provider); what is demo, what is production.
- **Honest limits and next steps:** what you would do with two more weeks; what you refuse to claim.

Aim for **40 to 60 questions**. Answers must be short enough to say aloud. Keep each claim traceable.

### 3. `docs/viva/EXPERIENCE_PROMPTS.md`: harvest the team's own words
A list of **20 to 30 prompts** the team answers in writing, first person, a few sentences each, so the real answers in the viva sound like their own experience. Examples of the style: "What did you expect the bigger test set to show, and what did you feel when it reversed the result?" "Which change did you think would help most, and what happened?" "Describe the moment you realised the ruler was unfair." "Which part of the architecture could you redraw from memory, and which part could you not?" Make them specific to the iterations. Add a column `answered by` and `date` for the team to fill. Do not answer these yourself.

### 4. `docs/viva/REDRAW.md`: redraw the architecture by hand
The guide says everyone redraws the architecture from memory. Give a **numbered walkthrough in 10 steps or fewer** (input, transcript lines, extraction, post-check, grounding, workflow nodes, tools and MCP, approval gate, audit, outputs) that fits on one sheet of paper, a **practice routine** (draw in 5 minutes, compare, note the gaps), and a **checklist of the things a good drawing has** (the trust boundary, where the model sits, where code checks, where the human decides, what is read-only). Reuse `docs/architecture/` but do not copy its pictures: the point is a drawing a student can reproduce.

### 5. `docs/viva/REHEARSAL.md`
- **Numbers to know cold:** ten at most, each with its source folder (from `NUMBERS_TO_SHOW.md`), and a column with the exact phrase to use and the phrase never to use.
- **A mock viva:** 20 questions in a realistic order (opening, architecture, a hard follow-up, evaluation, safety, a challenge, a closing), a way for two students to quiz each other, and a **self-scoring sheet**.
- **Demo checklist:** which demos to run live and which to show recorded, with the fallback for each (from `docs/DEMO_SCRIPT.md`; `docs/VIVA_DEMOS.md` arrives in PASS=2).
- **The five claims we never make** (no held-out result; "guardrails make it safe"; "the team beat the single agent" unless PASS=2 shows it; "memory saves doctors time"; "clinically validated").

### 6. Refresh `docs/journey/` and `docs/presentation/` only if something is wrong or stale
`journey-data.js` already has stages for I0 to I10. Check that its numbers match the logs. Fix mistakes. Do not redesign the page. **Do not create slides or a `.pptx`**: the team builds and owns the slides.

## Deliverables, PASS=2

1. Read the merged `docs/iter/*.md` (miss analysis, agent team, safety demos). Verify each number against its `summary.json` before using it.
2. **Merge their draft entries into the shared logs:** `docs/ITERATIONS.md` (I11, I12, I13) and `docs/EXPERIMENTS.md` (Experiments 9, 10, 11 and the running cost total). Keep the existing format. Do not change older entries except to fix a proven error, and list any such fix.
3. Update `docs/CAPSTONE_REQUIREMENTS.md` statuses (planning, multi-agent, E1, human control gap) **only after checking the code and tests**. Do not copy a status from a doc without verifying it.
4. Extend `docs/viva/STORY.md` with the new turns (the agent team and the single agent, the plan and replan, the approval fix) and write the verdict exactly as the saved numbers support it, including a negative one. Update the 3-, 8- and 15-minute versions.
5. Extend `docs/viva/QUESTIONS.md` with the team and planning answers, the control and safety answers from `docs/iter/safety-demos.md`, and the questions that came out of the miss analysis. Update `REHEARSAL.md` (numbers, demos from `docs/VIVA_DEMOS.md`, claims).
6. Add the new stages to `docs/journey/journey-data.js` and check the page still loads (the earlier review did this: look at how `docs/REVIEW_LOG.md` describes the check).
7. Update `docs/presentation/NUMBERS_TO_SHOW.md` and `TALK_TRACK.md` for the new turns.

## PASS=2: facts you must reflect exactly (checked by Thakur on `dev`)

Everything below is on `dev` now. Read the docs named, verify each number against its file, and do not go beyond what they support.

1. **I11, miss analysis** (`docs/iter/miss-analysis.md`): the model is rarely the weak spot. Checker too strict (45% of miss rows), and three validator rules drop correct values. Checker v3 is experimental and was tuned on the dev misses.
2. **I11b, validator fixes** (`docs/iter/validator-fixes.md`): Hindi number words, "up to N times a day", "glass". Medication exact recall (checker v2, mean of 3 replayed saved runs): **C1 0.648 to 0.723, C2 0.711 to 0.780**. 0 wrong values newly accepted on dev. The dev set is partly tuned on. No model calls. Note that C2 after (0.780) is now above C0's saved 0.736, and say it came from fixing code that dropped correct values, **not** from the model being better.
3. **I12, agent team and single agent** (`docs/iter/agent-team.md`, `agent-team-results.md`): the code, the typed plan, the hand-offs, the bounded replan and 59 offline tests exist. **E1 was NOT run with a real model.** Every OpenRouter call returned `402 Insufficient credits`, nothing was spent, and the results table says "not run". The offline "oracle" (a perfect proposer replayed from gold) is **not a model result**; it shows the plumbing and that the checks inside `propose_field` reject some perfect proposals. After I11b the oracle's medication exact recall is 0.830 (was 0.736) and rejected proposals fall from 0.438 to 0.208 per case. **Never write that the team or the single agent beat or lost to anything.** Say: built, tested offline, not measured with a real model, and why.
4. **I13, planning and replan**: the supervisor writes a typed `Plan`, and there is one bounded replan with typed triggers. Evidence is **offline only** (deterministic tests and the oracle replay, where `unrecognised_medicine` triggered a replan in 17 of 48 cases). There is **no real-model replan trace**. Say so.
5. **Approval resumes the graph** (`docs/iter/safety-demos.md`, `docs/VIVA_DEMOS.md`, `scripts/run_demos.py`): doctor decisions resume the LangGraph thread, the gate re-checks the hash, five demos pass offline. Not verified: the Postgres checkpointer, and a hard kill between the store write and the graph resume.
6. **The web demo shows the fixed workflow with the repair loop, not the agent team** (decided for the final iteration).
7. **Open items, say them plainly:** E1 not run (credits); no held-out set; dev cases agent-drafted and not clinician-reviewed (the review list is `docs/iter/clinical-review-list.md`); the slot rule for food timing is undecided; PR #23's `source` field must not skip the evidence check for model output (a known hole to fix before that PR merges); the agent team is not in the UI; no LLM judge.
8. **Honest answer to "why was E1 not run?"** goes in the question bank with the evidence (the 402 in the agent's report, US$0 spent), what the experiment would have measured, its rough cost estimate (US$2 to US$4, not measured), and what you would claim and not claim.

Shared logs: add ITERATIONS entries **I11, I11b, I12, I13** and EXPERIMENTS entries **9, 9b, 10, 11** from the drafts in the `docs/iter/*.md` files, **editing the drafts where they say more than the evidence supports** (and list each edit in your report). For I12 and I13 the Result line must say "not run with a real model". Update the running cost total only with numbers that exist (E1 cost US$0).

## Rules specific to this task

- **The agent team is not in the web demo.** The team graph exists as code, tests, traces and results, but it is deliberately not wired into the demo server or the Agent view (decided for the final iteration). In PASS=2 say that plainly wherever the team is described, and never imply the demo shows it. The demo shows the fixed workflow with the repair loop.
- **Everything traceable.** Every number has a run folder or a command beside it. Every claim about the code can be found in a file. Run `grep` or open the file before you write it.
- **Do not flatter the project.** The strongest viva answer is an accurate, humble one. Write failures as findings with causes.
- **Do not write in the team's voice about feelings or memories.** Use `[TEAM TO FILL]`.
- **Do not change code, configs or tests.** Docs only. The only code-adjacent file you may edit is `docs/journey/journey-data.js`.
- Docs must not contradict each other. After your edits run a quick check: every number in `docs/viva/*` appears in `docs/presentation/NUMBERS_TO_SHOW.md` or in a saved summary, and every file path you mention exists.

## Done means

Section 8 of COMMON.md, plus a short checklist at the end of your report: files created, how many questions in the bank, how many `[TEAM TO FILL]` markers remain and where, and which numbers you verified against `summary.json` (list them).
