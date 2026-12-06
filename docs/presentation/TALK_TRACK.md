# Talk track (14 slides)

The story: we started with one model call, measured it, read where it failed, changed one thing, measured again, and repeated. Several changes did not help. We say so. The team builds the slides and records the backup demo; this file is the outline and the speaker notes. Every number is in `NUMBERS_TO_SHOW.md` with its source.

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

## 10. Live demo: three things
- Slide: `scripts/demo_resume.py` (kill and resume), `scripts/demo_safety.py` (missing evidence dropped, injection flagged, edit invalidates approval).
- Notes: follow `docs/DEMO_SCRIPT.md`. Expected output is there.

## 11. I8: retrieval upgrade
- Slide: RRF, query normalisation, rerank. Recall@1 0.975, 0.975, 0.975, 1.000 on 50 queries.
- Notes: only a 12-entry formulary, so Recall@5 was already 1.0 and nothing could show a gain. Rerank fixed brand names. Be ready to say this tells us about our test data, not about RRF.

## 12. I10: memory, and the one that failed
- Slide: doctor style rules from a closed list. Prompt version: medication exact 0.698 to 0.314. Code-applied version: accuracy unchanged.
- Notes: the model wrote "TDS", the evidence check could not find it, the value was dropped. The edit-count metric looked better because it ignored empty fields. Lesson: formatting belongs in code after validation. "Zero edits" is true by construction; it does not prove time saved.

## 13. What we did not build
- Slide: team vs single agent, Reflexion, LLM judge, held-out set, vector-store service, failed-CI demo.
- Notes: say plainly, with reasons. See `docs/ITERATIONS.md` Not built.

## 14. Before a supervised pilot
- Slide: held-out set by clinicians, clinical review of cases, real OIDC test, human-owned attack set, stronger guardrails, hosting and privacy decision, migrations and sync checkpoints.
- Notes: close on what we learned: the biggest gains came from fixing the ruler, and the biggest risks from our own attack set looking better than the independent one.
