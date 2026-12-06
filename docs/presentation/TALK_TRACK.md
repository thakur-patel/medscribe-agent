# Talk track (16 sections)

The slides are [`../MedScribe-Final-Slides.pdf`](../MedScribe-Final-Slides.pdf) (15 slides, source in [`../slides/slides.html`](../slides/slides.html)). This file is the longer outline and speaker notes. Sections map to PDF slides like this:

| PDF slide | Outline section |
|---|---|
| 1 Title, 2 Problem, 3 Architecture | 1 |
| 4 The loop (timeline I0 to I11, including I2, I3) | 2, 5 |
| 5 Evals | 2 |
| 6 I0 to I1 | 3, 4 |
| 7 I5 | 6 |
| 8 Repair, retrieval, memory | 7, 11, 12 |
| 9 I11 | 13 |
| 10 Guardrails and control | 8, 9 |
| 11 Product, 15 Demo | 10 |
| 12 Lessons, 13 Scoreboard | none (summary slides) |
| 14 Scope | 15, 16 |

Section 14 (agent team) has no PDF slide. It appears only under scope.

The story: we started with one model call, measured it, read where it failed, changed one thing, measured again, and repeated. Several changes did not help. We say so. The team records the backup demo. Every number is in `NUMBERS_TO_SHOW.md` with its source.

Say once, early: **all data is synthetic, and the dev cases were drafted by an agent and are not clinically reviewed. We have no held-out result.**

## 1. The problem and the rule
- Slide: a consultation goes in, a draft prescription comes out, a doctor approves. Principle: the model proposes; code and the doctor decide.
- Notes: nothing may be invented. Every field cites transcript lines. Empty and flagged is better than wrong.

## 2. The loop we repeated
- Slide: measure, read the misses, change one thing, measure again. Show `docs/journey/index.html`.
- Notes: we did not design the final system up front. Each slide after this is one turn of the loop.

## 3. I0: one model call (C0)
- Slide: pipeline of one call plus a plain-code post-check. First score: precision 0.777, recall 0.804 on 10 cases.
- Notes: it looked weak. We did not blame the model first.

## 4. I1: the ruler was wrong
- Slide: same outputs re-scored with a fairer matcher: precision 0.940, recall 0.923.
- Notes: "TDS" vs "three times a day" counted as a miss. Numbers and negation stay strict. We improved the measurement, not the product.

## 5. I2 and I3: two obvious upgrades that did not help
- Slide: C1 (grounding) and C2 (LangGraph review workflow). Median latency 6 s to 21 s for C1; medication exact recall unchanged.
- Notes: C2 adds context and an approval gate. It cannot raise accuracy because its extra steps only attach context. Honest finding: workflow, not yet an agent.

## 6. I5: a bigger ruler changes the story
- Slide: 48 cases, three runs each. C0 medication exact 0.736, C1 0.648, C2 0.711.
- Notes: on 10 cases C1 looked slightly better. On 48 it did not, and the ranges do not overlap. Add repeats, traces, CI gate. Say the cases are agent-drafted.

## 7. I6: the repair loop (negative result)
- Slide: propose, code checks, cap 2. Off 0.711, first version 0.635, second 0.698.
- Notes: the first version put strengths ("500 mg") in the dose field, because a quote can be real and in the wrong field. A code rule fixed that; result is level with off. Kept behind a flag. Invented values stayed at 0 throughout.

## 8. I7: treat the transcript as untrusted
- Slide: threat model, input flags, output guard, approval bound to a hash. Our red team: leak 21.6% off, 0% on.
- Notes: the lethal trifecta: private data, untrusted input, outside action. We have no outside action, which limits the harm.

## 9. The independent red team
- Slide: the reviewer wrote 36 attacks without reading our code. Any-field leak 0.50 off, 0.36 on. 1 of 36 reached a prescribing section.
- Notes: our own 0% did not generalise. Hindi and Hinglish attacks went undetected. The metric counts any field, and most leaks were the patient's words in a history section. We did not tune the guardrails after seeing this, so the set stays independent.

## 10. Live demo: pick two or three
- Slide: `uv run python scripts/run_demos.py` runs all five offline demos in about 4 s. Pick from `scripts/demo_approval.py` (the doctor's decision resumes the graph; a stale hash is refused), `scripts/demo_safety.py` (missing evidence dropped, injection flagged), `scripts/demo_resume.py` (kill and resume), `scripts/demo_hooks.py` (a tool call denied), `scripts/demo_leak.py` (where the guardrails fail).
- Notes: follow `docs/VIVA_DEMOS.md` and `docs/DEMO_SCRIPT.md`. Expected output and fallbacks are there. The web demo shows the fixed workflow with the repair loop, not the agent team.

## 11. I8: retrieval upgrade
- Slide: RRF, query normalisation, rerank. Recall@1 0.975, 0.975, 0.975, 1.000 on 50 queries.
- Notes: only a 12-entry formulary, so Recall@5 was already 1.0 and nothing could show a gain. Rerank fixed brand names. Be ready to say this tells us about our test data, not about RRF.

## 12. I10: memory, and the one that failed
- Slide: doctor style rules from a closed list. Prompt version: medication exact 0.698 to 0.314. Code-applied version: accuracy unchanged.
- Notes: the model wrote "TDS", the evidence check could not find it, the value was dropped. The edit-count metric looked better because it ignored empty fields. Lesson: formatting belongs in code after validation. "Zero edits" is true by construction; it does not prove time saved.

## 13. I11 and I11b: reading the misses, and three rules that dropped correct values
- Slide: raw model output is level across versions (medicines exact: C0 39.0, C1 40.0, C2 41.7 of 53). 45% of miss rows (147 of 327) were the checker being too strict. After fixing three code rules (replay, no model calls): C1 0.648 to 0.723, C2 0.711 to 0.780, against C0's saved 0.736.
- Notes: the model was rarely the weak spot. C2 passing C0 is not the model improving; code stopped dropping correct values. Say the rules were written after reading dev misses, so the dev set is partly tuned on. Checker v3 is experimental and not our headline.

## 14. I12 and I13: the agent team, the single agent, plan and replan (built, not measured)
- Slide: supervisor and three specialists with their own tools, a single-agent baseline on the same budget, a typed plan, one bounded replan. 59 offline tests. E1 not run: every model call returned 402, US$0 spent. Oracle (a perfect proposer): medication exact recall 0.830 after the fixes, 0.736 before.
- Notes: the oracle is not a model result. No real-model replan trace exists; the dev-012 trace has scripted model text and real code. The team is not in the web demo. Say we expected no accuracy gain (the model left almost nothing empty), and the reasons are control and traceability. Never say the team beat, or lost to, anything. E1 would cost roughly US$2 to US$4, an estimate, not measured.

## 15. What we did not build, and what is open
- Slide: E1 run, held-out set, LLM judge, Reflexion, slot rule for food timing, PR #23's `source` field must not skip the evidence check for model output, vector-store service, failed-CI demo.
- Notes: say plainly, with reasons. Approval now resumes the graph (I14), but the Postgres checkpointer was not run and a crash between the store write and the graph resume is not reconciled. See `docs/ITERATIONS.md` Not built.

## 16. Before a supervised pilot
- Slide: held-out set by clinicians, clinical review of cases, real OIDC test, human-owned attack set, stronger guardrails, hosting and privacy decision, migrations and sync checkpoints.
- Notes: close on what we learned: the biggest gains came from fixing the ruler and the code that dropped correct values, and the biggest risks from our own attack set looking better than the independent one.
