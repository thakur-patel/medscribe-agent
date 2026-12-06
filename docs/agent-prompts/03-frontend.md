# Frontend brief: show the agentic workflow in the MedScribe web app

You are the **frontend agent**. You work in a git worktree on branch `feat/dev-frontend`, which starts from `main` (commit `d3d55c8`, which already contains the merged `review/dev` work). A human (Thakur) reviews your work. Ask him only if you are blocked. Otherwise choose the safest reasonable option and write it down in `docs/ASSUMPTIONS.md` under a heading "Frontend".

## 0. Mission

MedScribe turns a doctor and patient consultation into a **draft ePrescription** that the doctor reviews and approves. Principle: **the model proposes; code and the doctor decide.** Nothing on the prescription may be invented.

The backend on `review/dev` gained real agentic behaviour: a bounded repair loop, guardrails, tool hooks, style memory and payload-bound approval. The web app does not show any of it. The Pipeline screen still draws the old fixed six-step line. More agentic features will be added to the backend later, so the flow will keep growing and **one page cannot hold it**.

The design Thakur wants:

1. **A small flow stays on the Pipeline page.** It stays compact and readable (a simple row of steps with status), plus a clear button with an icon: **"How the agents work"**, for people who want to know how the agents work and think.
2. **A separate "Agent view" screen** that the button opens. For this task it contains the **Developer view**: a flow diagram of nodes and arrows that follows the real LangGraph graph, including the repair loop-back, with a side panel of real data for each step.
3. **One shared description of the workflow** (an "agent manifest" in code) and **one run store** fed by the real stream events drive both the compact flow and the Agent view. When a backend feature is added later, showing it should mean adding one manifest entry, not redrawing screens.
4. **A second view, the Clinic view, comes later as a separate task** (`docs/agent-prompts/04-clinic-view.md`). It is an illustration of a doctor and patient in a consultation room with a "doctor's agentic back office" of staff who stand for the agents. **Do not build it now.** Do build the seams for it (section Step C): the manifest has an optional `role` field, and the Agent view picks its view from a small registry, so adding a second view needs no rewrite. Do not show a toggle while only one view exists.

Success check (this is how Thakur will judge it):
1. Start the demo with no API key, open "New consultation", pick a sample, press generate. The Pipeline page shows a compact live flow and the "How the agents work" button.
2. With the **follow-up visit** sample (see Step A3), the compact flow shows the **repair loop going around** (validate rules, repair, validate rules again). With the **original audio sample**, it shows repair as skipped, with the reason.
3. The button opens the Agent view. The Developer view draws the real graph with arrows and the loop-back, and a side panel shows each step's real data.
4. Every step is labelled by who acts: AI model, bounded agent, plain code, or human.
5. The Review screen marks fields that the repair agent filled in, with the transcript line that supports each one, and shows any guardrail flags.
6. Approval still works, and an edit after approval visibly invalidates the earlier approval (the backend already enforces this; the UI must show it).
7. `npm run build` passes, the Python tests pass, and an Optics run of the demo flow passes.

## 1. Hard rules

1. **Work only in this worktree** (`/Users/thakur/workspace/medscribe-fe-wt`). Never touch `/Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent` (the primary checkout) or `/Users/thakur/workspace/medscribe-dev-wt` (a test worktree).
2. **Never push, never open a PR, never merge, never force anything.** Commit locally on `feat/dev-frontend` in small commits with clear messages. Thakur decides about pushing.
3. **Ignore the branch `feat/review-edit-ux`.** It edits the same files (`web/src/App.tsx`, `web/src/screens/Review.tsx`) and will be rebased later. To make that rebase easy: put new UI in **new files** under `web/src/components/`, `web/src/agents/` and `web/src/screens/`, and keep edits to `App.tsx` and `Review.tsx` small and local (add a prop or a component call, do not restructure or reformat them). Do not run a formatter over whole existing files.
4. **Never weaken the invariants.** Every non-null field has evidence line IDs. The post-check runs on every final prescription. Diagnosis and medication cannot cite non-doctor lines. No agent can approve a draft. Approval is bound to the exact draft content (`content_hash`). The UI must never imply otherwise, and must never offer a way to approve without the doctor.
5. **Synthetic data only. No secrets** in code, commits, logs or docs. Never print `.env`. Tests never call a real model: use `FakeLLM`.
6. **Keep the demo working offline.** With no `OPENROUTER_API_KEY` the app runs without a model. The new UI must work there too (Step A3 defines how).
7. **Scripted model, real checks.** Anything scripted for offline use may replace only the *model's text output*. Every check after it (post-check, validators, the repair agent's rules, the speaker rule) must run for real, and a scripted answer that those checks would reject must be rejected. Never bypass or special-case a check to make a demo look good.
8. Do not change C0 (`pipeline/c0*`, `prompts/c0_extract.v*.md`). Never edit an existing prompt version. Do not change evaluation code or saved results.
9. Add a dependency only if unavoidable. Prefer none. If you add one, pin it and record why in ASSUMPTIONS. Draw diagrams with inline SVG and CSS. No graph library, no images from the internet.
10. Use plain, short, honest wording in the UI. No marketing language. No invented numbers: every number on screen comes from the backend response.
11. Respect `prefers-reduced-motion`. Show state with text and icons as well as colour and motion.

## 2. Setup

```bash
cd /Users/thakur/workspace/medscribe-fe-wt
git status                      # must be clean except this brief, on feat/dev-frontend
uv sync
cd web && npm ci && npm run build && cd ..
env -u OPENROUTER_API_KEY uv run pytest -q     # baseline: 252 passed, 2 skipped (the 2 are PDF/Pango)
uv run uvicorn --factory medscribe.api.demo:app_factory --port 8000
# hot reload UI in a second terminal: cd web && npm run dev   (port 5173, proxies to 8000)
```

Read first, in this order: `docs/ARCHITECTURE.md` (Demo web app section), `docs/ITERATIONS.md`, `docs/THREAT_MODEL.md`, `docs/MEMORY_POLICY.md`, `docs/DEMO_SCRIPT.md`, `docs/ASSUMPTIONS.md`, `web/public/samples/README.md`. Then the code named below.

## 3. What the backend does today (facts you must build on)

I checked these on `review/dev`. Verify each before relying on it. If something differs, trust the code and note it in ASSUMPTIONS.

**The graph** (`src/medscribe/agents/graph.py`): `extract` → `get_patient_history` → `find_medications` → `validate_rules` → (conditional) → either `repair` → back to `validate_rules`, or `assemble_review_package` → `doctor_approval_gate` (`interrupt()`, waits for the doctor).
- `repair` runs only if a repair agent is configured, has not already run (`repair_done`), and `find_targets(...)` finds medication details to fix. It runs once, with up to `max_attempts` (default 2) model rounds inside.
- The repair agent (`agents/repair_agent.py`) is bounded: it may only touch `strength`, `dose`, `frequency`, `duration`, `route` of a medication. A proposal is applied only if it cites nearby **doctor** lines, quotes a cited line word for word, and passes the numeric and field validators. Afterwards the whole prescription goes through the post-check again, and any repaired field that fails is **reverted**. Its report (`repair_report`): `attempts_used`, `records[]` (each `{path, attempt, status: applied|rejected|not_stated|reverted, reason, value, evidence[]}`), `applied`, `calls`, `cost_usd`, `latency_s`.
- Guardrails (`guardrails/`) wrap C1: input scan (prompt-injection phrase rules, PII masking, flagged text wrapped), output check. Report is `guardrail_report` (read `guardrails/adapter.py` and `input.py` for the exact shape).
- Tool hooks (`control/hooks.py`): `ToolGate` is a pre/post-tool hook. Every formulary or patient-record lookup passes through it: permission matrix per agent, call budget, result scrub. It records `events[]` with `{stage: "tool.<name>", agent, outcome: "allowed" | "denied: ...", input_hash, latency_s, scrubbed}`.
- Style memory (`memory/style.py`): doctor-approved style rules (for example how to write frequency) are applied by **code** after validation, never by the model. The graph only does this if `style_memory` is configured.
- Approval is payload-bound (`guardrails/approval.py`, `content_hash`). `web/src/api.ts` already sends `contentHash` on approve.

**The demo server** (`src/medscribe/api/demo.py`) is what the web app talks to, and it does **not** surface any of the above yet:
- `NODE_ORDER` is the old six nodes, with no `repair`. In `/demo/stream` the line `if node not in NODE_ORDER ... continue` silently drops any `repair` update.
- It builds `C2Services` with **no** `repair_agent`, **no** `style_memory`, and the plain (unguarded) C1 adapter. `configs/c2.yaml` has `features.repair_loop: false` and `features.guardrails: false`. The production runtime (`api/c2_runtime.py`) does wire them from config. Copy that pattern.
- `/demo/stream` is Server-Sent Events: `start` (draft_id, nodes), `node` (node, status `running|done|failed|waiting`, ms, summary), `draft`, `error`.
- `ToolGate()` is created in `demo.py`, but its `events` are not streamed.
- Offline mode (`_offline_llm`) returns **one fixed fever result for every transcript** (`configs/demo_offline_fever.json`), whatever the conversation is.
- The web types are in `web/src/types.ts` (`NodeId`, `NodeState`, `Draft`, `ReviewPackage`, `Finding`). The Pipeline screen is `web/src/screens/Pipeline.tsx` (steps from `NODE_IDS` and `META`). Review is `web/src/screens/Review.tsx`.

**The sample** (`web/public/samples/price-of-development.json` and `.mp3`, loaded by `web/src/samples.ts` and `web/src/screens/NewConsultation.tsx`): *The Price of Development*, 19 lines (`u01` to `u19`), about 3.5 minutes of calm voice audio. A student tells a doctor about a two-week cough, irritated throat, burning eyes and breathlessness while walking on campus, worse near construction areas with dust and tree felling, and several hostel students have the same symptoms. The doctor explains particulate matter, says the symptoms need a proper examination, and agrees that responsibility is a fair question. **There is no medication, no diagnosis, no patient name and no age in it.** The patient only says "I can take medicines for my cough" (`u18`). The fever sample was removed earlier, and `NewConsultation.tsx` now shows "Demo mode has a stored result for a fever case only, so it cannot draft this conversation" for any sample in offline mode.

So a frontend-only change cannot work. **You need a backend slice in `demo.py` and tests, then the UI.** Keep the backend slice small and covered by tests.

## 4. Work plan (commit after each step)

Order: **A, B, C, D, E.** Steps A and B are the foundation. Finish A to D completely before polishing.

### Step A: Backend: surface the agentic workflow in the demo stream
1. Enable the repair loop, guardrails and tool-hook events in the demo server **behind the existing config flags** (`load_c2_config().features`), not hard-coded. For the demo, set `repair_loop` and `guardrails` to true in a way that does not change production defaults: for example read the flags from `configs/c2.yaml` and add a demo override with an environment variable such as `MEDSCRIBE_DEMO_AGENTIC=1` that defaults to **on** for the demo server only. Document it in ASSUMPTIONS. Do not change the evaluation configs.
2. Add `repair` to the stream. Extend the stream protocol without breaking old clients: keep `start`, `node`, `draft`, `error` and add fields. Suggested shape (adjust if the code suggests better):
   - `start.nodes` lists all nodes including `repair`, and a new **`start.edges`** field lists every edge as `{from, to, condition?}` including the `repair → validate_rules` loop-back and the `extract → end` failure branch. The Developer view needs this. Build it from the compiled graph if LangGraph exposes it (`graph.get_graph()`), otherwise from one constant next to `NODE_ORDER` that a test keeps in sync with `create_c2_graph`.
   - A `node` event for `validate_rules` can now occur twice. Add an `iteration` number (1, 2) to every `node` event so the UI can draw the second pass. Add `summary` for `repair`: attempts used, records applied/rejected/reverted, cost, latency.
   - When `repair` is skipped (nothing to fix), emit it as `status: "skipped"` with a short reason (for example "No medication on this draft"), so the UI shows that the branch was considered and not taken.
   - Stream tool-hook events as `{type: "tool", node, agent, tool, outcome, latency_s, scrubbed}` while they happen, or attach them to the node summary of the node that made the call. Pick the simplest that works with `graph.stream(..., stream_mode="updates")`. Each one must name the node that made it. Never include patient identifiers or raw inputs in them (the existing `input_hash` is fine).
   - Put the `guardrail_report` (input flags with line IDs and rule names, PII masked count, output drops) in the `extract` node's `summary` as soon as that node finishes. Also keep it in the final `draft` payload, together with `repair_report` (they already live in `review_package`; confirm they reach the client).
3. **Offline scripted scenarios, tied to the existing sample.** Thakur wants the offline demo to use the sample the website already has (the campus dust, construction and tree felling story), not the old fever case. Do this:
   - **Scenario 1: "The Price of Development" (the existing 19-line sample, audio unchanged).** Offline, drafting it must give an **honest** result for what is actually said: the patient's complaints (persistent cough for almost two weeks, throat irritation, burning eyes, breathlessness when walking, from `u02`), the negatives the doctor asked about and the patient answered (`u03`, `u04`), the environmental exposure told in `u06` and `u08` (put it where the schema puts history of present illness, not in diagnosis), and **empty, flagged** fields for everything not said: name, age, gender, medication, diagnosis, examination findings, advice. Do not invent a diagnosis or a medication. The repair step is **skipped** with the reason (no medication on the draft). This scenario honestly shows the "considered and not needed" branch.
   - **Scenario 2: a short follow-up visit on the same story (text only, no audio).** Write a new synthetic transcript of about 10 to 14 lines, `web/public/samples/price-of-development-followup.json`, same shape as the first file (`id`, `speaker`, `text`; no `start`/`end` needed, check how `NewConsultation.tsx` handles lines without timing). Same student, a week later, still campus dust, the doctor has now examined them and **prescribes**: for example an antihistamine tablet and a saline nasal spray, plus advice about masks and avoiding the construction area. Choose plain, common, safe examples. **Leave one medication detail out of the line where the medicine is named and state it in a later doctor line** (for example the doctor names the tablet and strength first, and says "take it once at night for five days" two lines later). The scripted first extraction misses that detail. The repair agent then proposes it from the nearby doctor line, and the real validators accept it. That is how the loop becomes visible. Keep every line natural, short and doctor-and-patient styled like the first sample. Say in ASSUMPTIONS and in the sample README that the clinical content is synthetic, is not medical advice and has not been reviewed by a clinician.
   - **How offline picks a result.** Replace the "one fixed result for every transcript" behaviour with a small lookup: fingerprint the transcript (a hash of the ordered line texts), and load the matching scripted result from new files under `configs/demo_offline/` (one JSON per scenario, with the scripted extraction output and, for scenario 2, the scripted repair response). Unknown transcripts keep the old fever fixture so existing tests stay valid, and the UI says clearly that the result is a fixed sample for a different conversation. The scripted `FakeLLM` must tell the extraction prompt from the repair prompt (look at how `RepairAgent` builds its messages) and return the right file for each.
   - **Real checks stay real** (hard rule 7). Every quote must be a verbatim part of the cited line, every evidence ID must exist, diagnosis and medication must cite doctor lines only. The offline run for both scenarios must end with **0 dropped fields** except where scenario 1 expects flagged gaps. Add tests that prove it, and a test that a deliberately bad scripted repair (quote not in the cited line) is rejected.
   - **UI changes for this** (small, local edits in `web/src/screens/NewConsultation.tsx`): add a second choice next to the audio sample, "Follow-up visit (text only)", which loads the follow-up lines without audio. Remove the "fever case only, cannot draft this conversation" warning for these two samples. Keep it, reworded, for any other conversation in offline mode.
   - Label offline output everywhere it appears: "Demo mode · scripted sample". Update `web/public/samples/README.md` (it says demo mode always returns the fever result) and the Demo web app section of `docs/ARCHITECTURE.md`.
4. Tests (in `tests/c2/test_demo.py` or a new file): the stream contains a `repair` event with `iteration` 1 and 2 on `validate_rules` for scenario 2 and a `skipped` repair event for scenario 1; `start.edges` matches the compiled graph; tool events name their node; the `extract` summary carries the guardrail report; the final `draft` carries `repair_report` and `guardrail_report`; the old event types still parse; the fingerprint lookup returns the right scenario and the fever fallback for anything else; the bad scripted repair is rejected. Use `FakeLLM`. The full suite must stay green: `env -u OPENROUTER_API_KEY uv run pytest -q` and `uv run ruff check . && uv run ruff format --check .`.

### Step B: Shared workflow model, and the compact flow on the Pipeline page
**B1. The agent manifest and the run store (new files, the foundation for everything after).**
- Create `web/src/agents/manifest.ts`: one array describing every workflow element. Each entry has: `id` (the graph node id), `title`, `kind` (`model` | `bounded_agent` | `code` | `human`), `description` (one plain sentence), `reads` and `writes` (what it takes in and what it adds), `edges` (next ids, plus the optional loop-back with its condition), optional `layout` hints, and an optional **`role`** field that stays unused for now (the later Clinic view will fill it). The graph shape comes from `start.nodes` and `start.edges` in the stream when present. The manifest adds the human-readable parts. **A node id that the stream sends but the manifest does not know must still render** as a generic labelled box, so a new backend feature never breaks the UI. Add a test or a build-time check that every `NodeId` has a manifest entry.
- Create `web/src/agents/useRunTrace.ts` (or similar): a small store that consumes the SSE events once and keeps an ordered list of timed events (node running/done/skipped/failed, iteration, tool calls, guardrail flags, repair records). **The compact flow and the Agent view both read from this one store.** Do not make each view parse the stream itself.
- Move the existing `META` text in `Pipeline.tsx` into the manifest, so the Pipeline page and the Agent view read the same titles and descriptions.

**B2. The compact flow on the Pipeline page.** Edit `web/src/types.ts` (add `repair` to `NodeId`, add the new event fields) and `web/src/screens/Pipeline.tsx` (or a new component it imports).
- Keep the page **small and calm**: a single row (wrapping on narrow screens) of step chips, each with an icon, title, kind tag, status and time. A small loop-back arrow from `repair` to `validate_rules` is drawn only when repair actually ran. When repair is skipped, show it greyed with the reason. Show `iteration` on a step that ran twice (for example "Safety rules · pass 2").
- Add a prominent but quiet button with an icon: **"How the agents work"** (a workflow icon plus that text). It opens the Agent view and, if a run is in progress, shows the live state, not a fresh start. Put it near the page title, not inside the step row.
- Keep the details that matter inline and short: the stats row (add "repairs applied" and "tool calls", real numbers only) and one detail panel for the selected step. **Move the long per-record lists, the tool-call table and the guardrail panel into the Agent view** and the Review screen's "Checks and agents" section (Step D). The Pipeline page links to them ("See details").
- Add a fourth kind tag, **Bounded agent**, for `repair` (it uses a model but can only act through code-checked proposals). The existing tags are AI model, Plain code, Human. Update the legend with one sentence for it: *"A bounded agent may propose a fix to a closed list of fields. Code accepts it only if it cites a doctor line, quotes it, and passes the checks."*
- The page must work at 1280 px and not break at 1024 px.

### Step C: Agent view (Developer view)
Add `web/src/screens/AgentView.tsx` and a view state for it in `App.tsx` (a small local edit: one new `View` value and one `<AgentView/>` line). Layout: a header with the run label, the mode chip ("AI connected" or "Demo mode · scripted sample"), and a Back button that returns to the Pipeline page. A side panel shows details for the selected or currently active step (description, who acts, inputs and outputs from the manifest, and the real data for that step: repair records, tool calls, guardrail flags).

**Seam for the later Clinic view.** `AgentView` gets its content from a small registry, for example `const VIEWS = [{ id: "developer", label: "Developer view", component: DevView }]`. Render a Developer | Clinic style switcher **only when the registry has more than one entry** (remember the choice in `localStorage`). With one entry, show no switcher. Everything a second view needs (run store, selected-step state, side panel) lives in `AgentView`, not inside `DevView`.

**Developer view** (`web/src/agents/DevView.tsx`)
- A real flow diagram: nodes as boxes, **arrows between them**, drawn from the manifest and `start.edges`. Use inline SVG with a simple deterministic layered layout that you write (left to right or top to bottom). The `validate_rules → repair → validate_rules` loop is drawn as a curved arrow, with its condition written on it ("when a medication detail is missing and a doctor line hints at it"). The conditional branch after `extract` ("failed → end") is drawn too.
- Node state is shown by colour **and** text or icon: pending, running, done, skipped, failed, waiting for the doctor. The running node pulses (unless reduced motion). Edges that were actually taken are drawn solid and the others dashed. Each node shows its kind tag, its time, and its iteration.
- Clicking a node opens its detail in the side panel: the manifest description, the node's real summary from the stream, and for `repair` the full record list (path, attempt, status, reason, value, evidence IDs with the transcript text). For tool-using nodes list their tool calls (agent, tool, outcome, latency, scrubbed count). Denied calls use a warning style.
- A "Guardrails" strip above the diagram: input flags, PII masked count, output drops. "No flags" is shown plainly.
- Layout must scale when the graph grows: nodes are placed from the data, not by hand-set pixel positions per node.
- Live updates: while a run is in progress, the view updates as events arrive. When a run has finished, it shows the final state. Opening an old draft from the list has no trace: show the final state from the draft's reports and say "Live trace is not available for this draft".

### Step D: Review screen: show what the agents did to the draft
Small, local edits in `web/src/screens/Review.tsx` plus new components.
- A field that the repair agent filled gets a small badge, "Filled by repair agent", with a tooltip or expandable line showing the cited doctor line and the quoted words. A field the repair agent **reverted** or **rejected** shows nothing extra on the field but appears in a "What the repair agent tried" list.
- A "Checks and agents" side section with three short blocks: Repair (n applied, n rejected, n reverted), Guardrails (flags and drops), Tools (calls allowed and denied). Collapsed by default, one line each when collapsed.
- If style rules were applied (look at what `apply_style` returns or records; if nothing is recorded, do not fake it), show a "Style applied: <rule>" chip on the changed field. If the backend gives no signal, skip this and note it in ASSUMPTIONS.
- Approval: the approve action must stay exactly as is (`contentHash` sent). After a doctor edit, the UI must show that **the earlier approval no longer applies**, in plain words ("You changed the draft after approval. It needs a new approval."). Reproduce the backend's behaviour (read `/c2/drafts/{id}/edit` and `/approve` in the C2 router). Do not invent states the API does not have.
- Never show the repair agent's output as approved or final. The draft stays "Draft, awaiting doctor" until the doctor approves.

### Step E: Honest labelling and the demo path
- The Pipeline subtitle, the Agent view and the Review header must say which mode is running: "AI connected" versus "Demo mode · scripted sample".
- Check the `New consultation` flow end to end for both scenarios: pick sample, generate, pipeline, Agent view, review, edit, approve, audit trail, PDF/HTML link. Fix any regression you caused.

## 5. Verification (all of these, with evidence in your final report)

1. `env -u OPENROUTER_API_KEY uv run pytest -q` passes (baseline 252 passed, 2 skipped). `uv run ruff check .` and `uv run ruff format --check .` pass. `cd web && npm run build` passes (it runs `tsc --noEmit`).
2. **Optics MCP end-to-end run**, using the `optics` MCP tools (start with `start_session`, driver `playwright`, `capabilities: {"browser": "chromium", "headless": true}`, then `launch_app` with `http://localhost:8000`, with the demo server started **without** `OPENROUTER_API_KEY`). Locators must be **English text-based** (`text=`, `role=button[name="..."]`, `label=`, `placeholder=`). **No XPath.** Avoid CSS. Assert with `expect_present` or `expect_absent` on text you know. Run two flows:
   - **Follow-up visit:** choose the follow-up sample, generate. Check: the compact flow shows the repair step and "pass 2"; "Bounded agent" tag is present; "How the agents work" opens the Agent view; the Developer view shows the loop-back and the repair records with status "applied"; Review shows "Filled by repair agent"; approve works; an edit after approval shows the invalidation message.
   - **Original sample (text path, no audio playback needed):** load the original lines, generate. Check: repair shows as skipped with its reason; no fabricated medication or diagnosis appears on the draft; gaps are flagged.
   Give key elements accessible names (roles and visible text) so these locators work. Lint any saved suite with `optics-lsp lint <project> --json` before running it. The demo server has no login and the data is synthetic, so running against `localhost` is fine.
3. Screenshots, saved under `docs/evidence/frontend/` with short file names: Pipeline with the compact flow (both scenarios), Agent view mid-run, Agent view finished with the loop, Review with a repaired field, the invalidation message.
4. Manual check in the browser at 1280 px and 1024 px widths, with reduced motion on, and with the back button (do not depend on browser-history work from another branch).
5. **Extensibility check:** add one fake node and edge to a test copy of the manifest and confirm it appears in the compact flow and the Developer view without other code changes. Record the result.

## 6. Deliverables

- Commits on `feat/dev-frontend` (do not push).
- `docs/ASSUMPTIONS.md`: a "Frontend" section with every decision and any unverified claim.
- `docs/DEMO_SCRIPT.md`: add a short section "Show the agentic workflow in the UI" with the exact click path for both scenarios and what the professor should see.
- `docs/ARCHITECTURE.md`: update the Demo web app section for the new stream events (`iteration`, `skipped`, `tool`, `start.edges`, reports in `draft`) and for the offline scripted scenarios, in plain language. `web/public/samples/README.md`: describe the follow-up sample and fix the "always returns the fever result" sentence.
- `docs/AGENT_VIEW.md` (new, under 40 lines): how the manifest and the run store work, and **the exact steps to add a new agent or tool to the compact flow and the Developer view** (which file, which fields). Add a short section "Adding the Clinic view later" that points to `docs/agent-prompts/04-clinic-view.md` and says what the seams are.
- A final report in `docs/FRONTEND_REPORT.md`, under 60 lines: what changed (files), what you verified (commands and results copied from real output), what you could not verify, what Thakur must decide, and a list of the exact files touching `App.tsx` and `Review.tsx` so the later rebase of `feat/review-edit-ux` is easy.

## 7. Style

Write plain, short sentences. Name things for what they do. No filler. Do not claim something works unless you ran it and saw it work. If an Optics run, a test or a build fails, say so and show the error. Do not hide failures.
