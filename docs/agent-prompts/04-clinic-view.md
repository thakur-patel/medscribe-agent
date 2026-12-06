# Clinic view brief: "the doctor's agentic back office" (LATER TASK)

**Status: do not start this until the frontend brief (`03-frontend.md`) is finished and reviewed.** This is the second, creative view of the Agent view. It is kept as a separate task on purpose, so it can be done if time allows at the end.

You are the **frontend agent**. Work in a new git worktree on a new branch `feat/clinic-view` created **from `feat/dev-frontend`** (after the 03 work is committed there). Ask Thakur only if you are blocked. Record decisions in `docs/ASSUMPTIONS.md` under "Clinic view".

## 0. Mission

The Developer view (flow diagram with arrows) already shows how the agents work, for engineers. Add the **Clinic view**: a flat, friendly illustration that a doctor or a professor can follow without knowing what a graph is. A consultation room with a doctor and a patient talking, the usual clinic furniture and instruments around them, and a **back office** of staff, each of whom stands for one agent, doing visible work as the real workflow runs.

Success check:
1. In the Agent view a **Developer | Clinic** switcher appears (the registry from the 03 work now has two entries). The choice is remembered in `localStorage`.
2. In a run of the follow-up scenario, the doctor and patient show the real transcript lines as speech bubbles, one after another. The back-office staff react **only when the matching real event happens**. The repair loop is visible as the folder going back to the safety nurse's desk with a "pass 2" label.
3. The doctor's stamp stays greyed until a real approval exists.
4. The view is understandable with animation switched off.
5. A node the manifest has no illustration for still appears as a generic staff member.
6. `npm run build` passes and an Optics run passes.

## 1. Hard rules

1. Work only in the new worktree. Never touch the primary checkout (`/Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent`) or other worktrees. **Never push, open a PR, merge or force anything.** Commit locally in small commits.
2. Ignore `feat/review-edit-ux`. Put new UI in **new files** under `web/src/agents/`. Keep edits to existing files small and local (`AgentView.tsx` registry entry, the manifest `role` fields).
3. **Honesty.** The scene is a metaphor, and it must never mislead.
   - (a) Staff animate only on real events from the run store, never on a timer for show. If nothing is happening, nothing moves.
   - (b) Only the doctor decides. No staff member may carry an approval stamp, sign anything, or appear to finalise a prescription. The stamp belongs to the doctor and becomes active only after a real approval.
   - (c) AI staff look different from plain-code staff (role table below), so a viewer can tell "a model proposed" from "code checked".
   - (d) A visible caption: "An illustration of the real workflow. The model proposes; code and the doctor decide."
   - (e) Never show the repair agent's output as approved or final. A repair shows "checked by code" only if the real record has status `applied`. A `rejected` or `reverted` record shows the fix crossed out.
4. **Illustration rules.** Inline SVG and CSS in React. No new libraries, no images from the internet, no stock art, no copyrighted characters. Simple, flat, friendly, gender-neutral. No real people, and no faces that could be mistaken for real patients. Check text contrast. Respect `prefers-reduced-motion`. Show state with labels and icons as well as motion.
5. Synthetic data only. No secrets. Tests never call a real model. Add a dependency only if unavoidable, and record why.
6. Never weaken the invariants (evidence on every field, post-check on every final prescription, speaker rule, no agent approves, approval bound to `content_hash`).
7. **No replay.** Do not build replay controls. The view shows the live run, or the final state of a finished run.

## 2. Inputs you build on (from the 03 work)

`web/src/agents/manifest.ts` (entries with `id`, `title`, `kind`, `description`, `reads`, `writes`, `edges`, `layout`, and an unused optional `role`), `web/src/agents/useRunTrace.ts` (the run store), `web/src/screens/AgentView.tsx` (header, side panel, selected-step state, view registry), `web/src/agents/DevView.tsx` (reference for how views read the store). The stream events carry `iteration`, `skipped`, `tool` calls naming their node, `start.edges`, and the guardrail report in the `extract` summary. The transcript lines the user supplied are available to the Pipeline and Agent views. Read these files first.

## 3. The scene

A flat cutaway of a clinic floor:
- **Consultation room** (left or centre): a doctor and a patient sitting at a desk. Speech bubbles show the **real transcript lines** (doctor and patient in different colours, line IDs small), at a readable pace driven by the real transcript. Around them: stethoscope, BP monitor, desk lamp, prescription pad, plant, wall clock, a poster or two. Keep it light.
- **Back office** (the other side of a wall or corridor): a row of small workstations, one per agent, each staffed by an illustrated person with a clear prop and a name tag with the agent's real name.
- A visible **paper trail**: a folder or prescription sheet moves from station to station along the real graph edges (`start.edges`) and shows its state (draft, checked, "needs doctor"). The repair loop is the folder going back to the safety nurse's desk for a second pass, with a "pass 2" label.
- **The doctor's desk** is the last stop. It holds the stamp, greyed until a real approval. While the workflow waits, a banner says "Waiting for the doctor's decision".

**Role table.** Fill the manifest `role` field for each node and build the matching station. Extend it for any node added since.

| Graph node | Staff and prop | Looks like | What the animation shows (only on the real event) |
|---|---|---|---|
| input scan, guardrails | Front-desk screener at the door with a clipboard | plain code | Reads each incoming transcript line, raises a small flag over a line that matched a rule (from the guardrail report), shows a masked token |
| `extract` | Scribe at a laptop (an AI model) | model look: soft glow and a "model proposes" badge | Writes fields onto the prescription sheet, each with a tiny line-ID tag. Unsupported values dropped by the post-check are shown crossed out |
| `get_patient_history` | Records clerk at a filing cabinet | plain code | Pulls a patient file, with the note "context only, not merged" |
| `find_medications` | Pharmacist at a formulary shelf | plain code | Lights up candidate bottles, with the note "candidates, never substitutions" |
| `validate_rules` | Safety nurse with a checklist | plain code | Ticks checks off, circles a problem in red, shows "pass 2" on the second iteration |
| `repair` | Charge nurse with a red pen and a magnifier | bounded-agent look: model badge plus a "closed list of fields" note | Reads only the nearby doctor lines, proposes one fix. "Checked by code" appears only for a real `applied` record. `rejected` or `reverted` shows the fix crossed out, with the reason |
| tool hooks | A permission log and guard at the records-room door | plain code | A small gate that opens ("allowed") or shows a red X ("denied", with the reason) for each real tool call |
| `assemble_review_package` | Prescription desk assistant who bundles a folder | plain code | Gathers sheet, raw output, checks and context into one folder |
| `doctor_approval_gate` | The doctor's own desk and stamp | human | Folder lands on the desk, stamp stays greyed until approval |
| style memory (only if the stream signals it) | A "doctor's preference card" on the desk | plain code | Highlights a field restyled by an approved rule. Skip if the backend gives no signal |

**Behaviour.**
- The scene is driven **only** by the run store. Each station has idle, working, done, skipped and problem states, and a plain-words caption from the real summaries ("Safety nurse: checking 6 rules", "Charge nurse: fixed 1 detail, checked by code").
- A "Show names" toggle overlays the real agent and node names on each staff member, so the metaphor is traceable to the code. A legend explains the looks: AI model, bounded agent, plain code, human.
- Clicking a staff member opens the same side panel as the Developer view, with the same real data.
- Stations are laid out from the manifest (row wrap or a second room), not hard-coded coordinates for exactly six. A node with no illustration falls back to a generic staff member with the node title.
- Legible at 1280 px, graceful at 1024 px (stations wrap).

## 4. Work plan

1. **C1: Static scene.** Room, doctor, patient, back-office stations from the manifest, legend, caption, switcher. States shown by labels and icons. Commit.
2. **C2: Live state.** Connect to the run store: station states, captions, speech bubbles from the transcript, the folder moving along real edges, the repair pass, the tool-call gate, the greyed stamp. Commit.
3. **C3: Polish.** Show-names toggle, side-panel click-through, reduced motion, 1024 px layout. Commit.

If time is short, ship C1 plus the state highlights and speech bubbles of C2, and skip the moving folder. A working simple scene beats a half-working animation.

## 5. Verification

1. `cd web && npm run build` passes. Run the Python tests too (`env -u OPENROUTER_API_KEY uv run pytest -q`) to prove nothing else moved.
2. **Optics MCP run** (driver `playwright`, headless chromium, demo server started without `OPENROUTER_API_KEY`, `launch_app` at `http://localhost:8000`). **English text-based locators only, no XPath, avoid CSS.** Lint any saved suite with `optics-lsp lint <project> --json`. Flow: pick the follow-up sample, generate, open "How the agents work", switch to Clinic view. Check the caption "An illustration of the real workflow", the legend, the charge nurse station showing "pass 2" and "checked by code", and "Waiting for the doctor's decision". Approve in Review, return to the Clinic view and check the stamp is now active. Give key elements accessible names so these locators work.
3. Screenshots under `docs/evidence/frontend/`: Clinic view mid-run, Clinic view at the doctor's desk, Clinic view with the stamp active, Clinic view at 1024 px, Clinic view with reduced motion.
4. **Extensibility check:** add one fake node to a test copy of the manifest and confirm a generic staff member appears.

## 6. Deliverables

- Commits on `feat/clinic-view` (do not push).
- `docs/AGENT_VIEW.md`: add the steps to give a new node a clinic role and prop.
- `docs/ASSUMPTIONS.md` "Clinic view" section, and a short `docs/CLINIC_VIEW_REPORT.md` (under 40 lines): files changed, what you verified (real command output), what you could not verify, decisions for Thakur.

## 7. Style

Plain, short sentences. Do not claim something works unless you ran it and saw it work. If a build or an Optics run fails, show the error.
