# Frontend report: agent workflow in the web app

Branch `feat/dev-frontend` (from `d3d55c8`). Nothing pushed.

## What changed
- **Backend (`src/medscribe/api/demo.py`, new `demo_offline.py`).** The demo stream now includes the `repair` step, `iteration` on every node event, `skipped` with a reason, `start.edges` (read from the compiled graph), `start.scenario`, `tool` events (each names its node), the guardrail summary in the `extract` summary, and `repair_report`, `guardrail_report` and `tool_events` in the stored draft. The repair loop and guardrails are on in the demo (`MEDSCRIBE_DEMO_AGENTIC=0` turns them off). Offline mode now picks a scripted result by a hash of the line texts (`configs/demo_offline/`), with the fever result as the fallback.
- **New sample** `web/public/samples/price-of-development-followup.json` (13 lines, text only).
- **Web, new files:** `agents/manifest.ts`, `useRunTrace.ts`, `graph.ts` (layout), `details.tsx`, `repair.ts`, `DevView.tsx`, `agents.css`; `components/FlowStrip.tsx`, `icons.tsx`, `ModeChip.tsx`, `RepairBadge.tsx`, `AgentChecks.tsx`, `ApprovalNotice.tsx`; `screens/AgentView.tsx`.
- **Web, rewritten:** `screens/Pipeline.tsx`. **Small edits:** `types.ts`, `samples.ts`, `NewConsultation.tsx`, `Approved.tsx`, `App.tsx`, `Review.tsx`.
- **Docs:** ASSUMPTIONS ("Frontend"), DEMO_SCRIPT section 6, ARCHITECTURE (Demo web app), samples README, `AGENT_VIEW.md`, this report.

## Verified (real output)
- `env -u OPENROUTER_API_KEY uv run pytest -q`: `265 passed, 2 skipped` (baseline 252; new tests in `tests/c2/test_demo_agentic.py`; one assertion in `tests/c2/test_demo.py` updated because `repair` is now a node).
- `uv run ruff check .`: `All checks passed!`. `uv run ruff format --check .`: `159 files already formatted`.
- `cd web && npm run build`: passes (`tsc --noEmit`, vite build).
- **Optics MCP, headless Chromium, demo server with no key, text locators only.** Follow-up visit: loaded the sample, generated, saw "Repair, Bounded agent, Done", "Pass 2", "How the agents work" opened the Agent view (loop-back, labels, "Done" repair records), Review showed "Filled by repair agent" on dose, frequency and duration, ticking the review box then editing and saving showed "You changed the draft after you reviewed it (version 1 to 3)…" and cleared the tick, approval worked (audit trail: created, returned for edits, edited and revalidated, approved v4). Original sample (text path): "Repair, Bounded agent, Skipped" with "No medication on this draft", review shows "No medication prescribed.", no "Filled by repair agent", gaps flagged. In my first check two `expect_present` lines I wrote were wrong ("Back to Safety rules" on the Agent view, "Skipped" in the follow-up run) and one `expect_absent` ("Diagnosis") matched the flagged gap heading. These were my wrong expectations, not app faults. The Optics steps are in the session record only; I did not save a suite, so `optics-lsp lint` was not run.
- Screenshots in `docs/evidence/frontend/` (1280 px and 1024 px, mid-run, finished with the loop, review with repair badge, invalidation notice, skipped repair, reduced-motion). Taken with Playwright from the Optics tool environment.
- Reduced motion: computed `animation-name` of a node is `none`.
- Extensibility: with a made-up step `style_memory` and no manifest entry, the layout puts it beside `repair` and routes its arrows (checked by running `layoutGraph`). Rendering of an unknown id uses `specFor`, which returns a generic box. I did not render it in a browser.

## Not verified
- Safari and Firefox. A real model run (no key was set). The follow-up and original flows with audio playback.
- The Agent view at 1024 px was captured but only reviewed briefly. The diagram scales down there and its text is small.
- The 1024 px layout of the compact flow wraps to two rows. I looked at the screenshot only.

## Thakur must decide
1. **"Edit after approval."** The API locks approved drafts, so that case cannot happen. I show the invalidation after an edit of a reviewed draft and explain the lock on the approved screen. If you want a real "approved, then changed" state, the backend needs it.
2. **Demo default.** The repair loop and guardrails are on in the demo server by default. Production defaults are unchanged.
3. **Scripted wording** of both scenarios (clinical text, not clinician-reviewed).
4. **Port.** `localhost:8000` was held by another server from the primary checkout, so I used 8011.

## Files for the `feat/review-edit-ux` rebase
- `web/src/App.tsx`: imports; `View` gains `"agents"`; `run` state replaced by `useRunTrace()`; `onEvent` now calls `apply`; `generate`, `newConsult`, `backToCapture` use `begin`, `clear`, `fail`; new `openAgents`, `draftTrace`, `agentTrace`; sidebar mode text; `Pipeline` props; new `AgentView` render; `Review` gets `mode` and `onAgents`.
- `web/src/screens/Review.tsx`: imports; `STATUS_LABEL.pending_review`; `Props` gains `mode`, `onAgents`; `repairs` and `clearAck`; `<RepairBadge>` in `fieldView` and in the medication cell; `<ModeChip>` in the header; `<ApprovalNotice>` above `.rev`; `<AgentChecks>` at the end of the Checks tab.
