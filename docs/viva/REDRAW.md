# Redraw the architecture by hand

The capstone guide asks every student to redraw the architecture from memory in the viva and explain their own part. Use this file to practise. It fits on one sheet of paper (A4, landscape).

Study material: [`docs/architecture/index.html`](../architecture/index.html) and [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md). Do not copy those pictures. A drawing you can reproduce is worth more than a nice one you cannot.

## The idea in one line

The model sits in one small box. Everything around it is code that checks it, or a person who decides. Draw it that way.

## The 10-step walkthrough

Draw left to right. Number each box as you draw it, then say the number aloud when you explain.

1. **Input.** Audio or pasted text of a doctor and patient talking. Mark it **untrusted**: anyone in the room can say anything. (Draw a dashed line after it: the trust boundary.)
2. **Transcript lines.** Audio becomes lines with IDs (`u01`, `u02`) and a speaker label: doctor, patient or unclear. Every later claim points back to these IDs.
3. **Extraction (the model).** One model call fills a prescription JSON. Every field has a value, line IDs and a word-for-word quote. Shade this box: **the model proposes**. Optional: input guardrail before it (flags injection-like lines, masks phone, email and ID numbers).
4. **Post-check (code).** Drops a field with no evidence or an unknown line ID, and any diagnosis or medication citing a non-doctor line. Failures become null and flagged. **Code decides.**
5. **Grounding and validators (code).** Checks that each quote is inside its cited line, numbers match, and values sit in the right field. Optional **repair** box (model proposes a missing medication detail, code checks it, cap 2 tries) with an arrow back to the rules step.
6. **Workflow nodes (LangGraph).** In order: extract, patient history, find medications, validate rules, (repair), assemble review package, doctor approval gate. Typed state passes along the arrows. Saved checkpoints under it.
7. **Tools and MCP (read-only).** Four services hang off the workflow: formulary search, patient records, rules, draft and audit lookup. Mark each **read**. A gate (permission matrix, call budget, scrub) sits between the workflow and the tools. Results are context for the doctor, never written into the prescription.
8. **Approval gate.** The graph pauses (`interrupt()`). The doctor approves, edits or rejects. Approval carries the **SHA-256 of the exact draft**. An edit changes the hash and the earlier approval is refused. The doctor's decision resumes the same graph thread, and the gate checks the hash again. Mark this box **human decides**.
9. **Audit.** Every step (created, submitted, edited, approved) is stored with who and which hash.
10. **Outputs.** Approved prescription (HTML or PDF) and the audit trail. Add the side outputs: metrics and traces for the evaluation.

Colour or shape code (pick any, state it in a legend): **model proposes**, **code decides**, **doctor decides**, **dashed = behind a flag, off by default**.

## A layout to start from

Not a picture to copy: only the order of regions on the sheet.

```
 [1 input]--|trust boundary|-->[2 lines]-->[3 model]-->[4 post-check]-->[5 grounding]
                                                                          |  ^
                                                                          v  | (repair, dashed)
        [7 tools: read-only, gated] <---- [6 workflow with checkpoints] --+
                                                  |
                                                  v
                                       [8 doctor approval, hash] --> [9 audit] --> [10 outputs]
```

## Practice routine (20 minutes, alone or in pairs)

1. **Draw from memory in 5 minutes.** No notes, no screen. Pencil.
2. **Compare for 5 minutes** with `docs/architecture/index.html` and `ARCHITECTURE.md`. In a different colour, add what you missed and fix what is wrong.
3. **Write the gaps** in three lines at the bottom: what I forgot, what I got wrong, what I could not explain.
4. **Redraw in 3 minutes** with the gaps fixed, on a fresh sheet.
5. **Explain it aloud in 2 minutes** to a classmate, following the numbers 1 to 10. They tick the checklist below.
6. **Repeat on another day.** Date every sheet and keep them. Three clean drawings in a row is the target.
7. **Trace one request.** Pick the follow-up visit scenario in the demo (see `docs/DEMO_SCRIPT.md` section 6) and say which box it passes through at each step, and where the repair step runs.

## Checklist: what a good drawing has

| Tick | Item |
|---|---|
| | The **trust boundary**: the transcript is drawn as untrusted input |
| | **Where the model sits**: one box at extraction, and a second, dashed, at repair. Nowhere else in the main path |
| | **Where code checks**: post-check, grounding, validators, output guard. They come after every model box |
| | **Where the human decides**: the approval gate, with the hash. Nothing after it can be changed by an agent |
| | **What is read-only**: the four tool services, each marked read |
| | The **tool gate**: permission matrix and call budget between the workflow and the tools |
| | The **loop**: repair back to the rules step, with the cap of 2 |
| | **Checkpoints** under the workflow, and what they allow (pause for approval, resume after a kill) |
| | The **audit trail** and what it stores (who, what, which hash) |
| | **Flags**: repair, guardrails and the retrieval upgrades drawn dashed, off by default |
| | A **legend** for the shapes or colours |
| | You can **trace one request** through the numbers without looking |

## Questions to answer from your drawing

- Where could a patient's spoken instruction enter, and which boxes stop it from reaching the prescription?
- Which boxes call a model? Which would still work with the model replaced by a fake?
- What happens at box 8 if the draft was edited after the doctor looked at it?
- What does the picture not show? (Examples: the server's first run uses default checkpoint saving; the Postgres checkpointer was not run; the agent team is not in the demo. Say these honestly.)
- Which box did you build, review or run yourself? [TEAM TO FILL]

## Things the picture must not claim

- No box called "team of agents" inside the C2 workflow or the web demo. The demo graph is a fixed workflow with one bounded repair agent. The team (`docs/iter/agent-team.md`) is a separate graph that was built and tested offline and not run with a real model. If you draw it, draw it on its own sheet, dashed, and write "not measured" on it.
- No arrow from the doctor's decision that stops at the database. Since I14 the decision also resumes the graph thread at the gate.
- No arrow from an agent to "approve".
- No "validated" stamp on anything.
