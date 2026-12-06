# MedScribe architecture

How MedScribe is built, and why. For how to run it, see the [README](../README.md). For metrics and results, see [EVALUATION.md](EVALUATION.md).

**Principle: the model proposes; code and the doctor decide.** Nothing on the prescription may be invented. Every field points to the transcript lines it came from, and anything not said is left empty and flagged.

This repository preserves **C0** as the fixed baseline, includes a versioned **C1** pipeline for evidence grounding and deterministic validation, and adds **C2**, a LangGraph review workflow around C1.

## Contents

- [Shared building blocks](#shared-building-blocks)
- [C0: baseline](#c0-baseline)
- [C1: grounding and validation](#c1-grounding-and-validation)
- [C2: review workflow](#c2-review-workflow)
- [Docker deployment](#docker-deployment)
- [Demo web app](#demo-web-app)
- [Design decisions](#design-decisions)
- [Repository layout](#repository-layout)

## Shared building blocks

- **Contracts** (`src/medscribe/schemas/`): every leaf is a `Field` with `value`, `evidence` (line IDs) and `flag` (`missing`, `unclear`, `needs_doctor_check`). A null value must have a flag.
- **Post-check** (`src/medscribe/pipeline/post_check.py`): drops any non-null field with no evidence or unknown line IDs, and any diagnosis or medication field that cites a non-doctor line. Dropped fields become null with flag `needs_doctor_check`, and the drop is logged with the original value.
- **Config** (`configs/models.yaml`): model IDs and prompt versions in one versioned file. Default model `openai/gpt-4.1-mini` through OpenRouter's OpenAI-compatible API.
- **Prompts** (`prompts/`): plain files with six parts: role, context, task, constraints, format, examples.
- **LLM interface** (`medscribe.llm.LLM`): the model sits behind a small interface. Tests use `FakeLLM`, which returns fixtures, so tests never call a model.

## C0: baseline

```
transcript JSON
  -> one LLM call (prompts/c0_extract.v1.md)
  -> Pydantic validation (one retry with the errors appended)
  -> post-check in plain code
  -> Prescription JSON -> HTML / PDF
```

The plain C0 API (`medscribe.api:app_factory`) exposes it:

| Endpoint | What it does |
|---|---|
| `POST /draft` | Transcript JSON in (a list of lines, or `{"lines": [...]}`), Prescription JSON out, plus an `id`, the post-check drops, cost and latency |
| `GET /draft/{id}/html` | The draft as HTML, flagged fields highlighted |
| `GET /draft/{id}/pdf` | The same as PDF |

Drafts are kept in memory, so they disappear when the server restarts.

## C1: grounding and validation

The separate C1 path keeps the same extraction model and adds transcript grounding, field and numeric validation, medication mention matching, and conditional semantic verification.

- Semantic verification runs only for ambiguous non-null findings, uses a strict structured response, and revalidates cited transcript lines in code.
- Its result is recorded separately. It never rewrites a field or overrides deterministic unsupported findings.
- The C0 route does not invoke these C1 checks.
- Semantic verification is enabled for the C1 evaluation in `eval/configs/c1.yaml` and can be disabled there.
- C1 reports extraction, semantic, and combined latency separately. Provider-reported costs are exposed independently and remain unavailable when OpenRouter does not return a cost; the legacy `cost_usd` field keeps its existing fallback for compatibility.

## C2: review workflow

C2 adds a deterministic LangGraph supervisor around the C1 extraction entry point. C1 remains the source of the prescription. C2:

- stores C1's raw and grounded outputs separately,
- runs deterministic rules,
- attaches patient-history and formulary context to a doctor-review package only. Formulary matches are candidates with source IDs, not medication substitutions.
- never lets an agent approve a draft.

Configuration is separate from C0/C1:

- `configs/c2.yaml` configures model routes, audio, features, MCP URLs, and retrieval weights.
- `configs/models.yaml` keeps GPT-4.1 Mini as `default`. The extra semantic and medication-explainer model entries are not used by the C0 pipeline.
- `eval/configs/c2.yaml` selects the same `dev` cases for C2 evaluation.

### Services and storage

Four MCP services expose formulary search, synthetic or local patient-record lookup, deterministic rules, and read-only draft and audit lookup. Doctor approval and rejection remain API operations.

Draft versions, audit events, and approvals are persisted transactionally. Approval uses a doctor JWT verified against a configured OIDC issuer, audience, and JWKS endpoint. Production startup fails closed when those settings are absent.

The audio transcription adapter marks speaker identity `unclear` unless the transcription provider supplies a validated speaker label.

### C2 API routes

`POST /c2/draft`, `POST /c2/audio`, `GET /c2/drafts/{id}`, `POST /c2/drafts/{id}/submit`, `POST /c2/drafts/{id}/approve`, `POST /c2/drafts/{id}/reject`, `POST /c2/drafts/{id}/return`, `POST /c2/drafts/{id}/edit`, and `GET /c2/drafts/{id}/audit`. Each route requires an OIDC access token with the configured doctor role.

The API also accepts an injected repository, graph, authenticator, and fake transcriber, so tests run offline.

## Docker deployment

The stack runs the API, PostgreSQL and the four MCP services. It needs an OIDC identity provider that issues doctor access tokens (for example Keycloak, Auth0 or Entra ID). This repository does not include one, and without it the stack does not start, because production startup fails closed. To try the approval flow without an identity provider, use the demo web app, which has no login.

Copy `.env.example` to `.env`, set the OpenRouter key, a strong PostgreSQL password, and the OIDC issuer, audience and JWKS URL, then run:

```bash
docker compose up --build
```

Only the API is published, on port 8000. PostgreSQL and the MCP services stay on the internal Docker network.

## Demo web app

A React app (`web/`) over the real C2 workflow. Flow: capture (live mic, replay, audio upload or pasted text), a live view of the workflow nodes, doctor review with evidence highlighting, approve, audit trail. The server is `medscribe.api.demo`.

- **Modes.** With `OPENROUTER_API_KEY` set it calls the real model (about 15 s per draft, about $0.003). Without a key it runs in **demo mode** (shown as "Demo mode · scripted sample"): the model's text is replaced by a scripted answer, so the UI works with no network. Every check after that text (post-check, grounding, validators, the repair agent's rules, the speaker rule) still runs for real. In demo mode the options that need the AI to transcribe (Record conversation, Record with spacebar, Upload a recording) are locked. Play sample conversation and Type or paste text still work.
- **Not for production.** The demo server uses in-memory storage, local formulary and patient-record files instead of the MCP services, and **no login** (any bearer token is the demo doctor). Never expose it publicly. The production app is `medscribe.api.c2_runtime`.
- **Play sample conversation** plays *The Price of Development*, a calm voice recording of about 3 minutes, while its transcript is written out line by line. Demo mode has a scripted result for it (see below); other conversations need an API key. Files and how they were made: [web/public/samples](../web/public/samples/README.md).
- **Scripted scenarios (demo mode).** `configs/demo_offline/` holds one JSON file per scenario: a fingerprint (hash of the ordered line texts), the scripted extraction answer and, for the follow-up visit, the scripted repair answer. *The Price of Development* gets an honest draft of what is said (complaints, exposure, empty flagged gaps, no medication, repair skipped). The text-only *follow-up visit* has two medicines. The first extraction misses one medicine's dose, frequency and duration, the repair agent proposes them from a later doctor line, and the real validators accept them. Any other transcript gets the old fixed fever result, and the stream says so (`start.scenario.matched = false`). `MEDSCRIBE_DEMO_AGENTIC=0` turns off the repair loop and guardrails in the demo server (default on; production reads only `configs/c2.yaml`). `MEDSCRIBE_DEMO_PACE_S=0.8` pauses before each step so a presenter can watch the run (default 0).
- **Stream events** (`POST /demo/stream`, server-sent events). `start`: `draft_id`, `nodes` (now includes `repair`), `edges` (`from`, `to`, `conditional`, `condition`, read from the compiled graph), `agentic`, `scenario`. `node`: `node`, `status` (`running`, `done`, `failed`, `waiting`, `skipped`), `iteration` (the safety-rules step has pass 1 and pass 2 when the loop runs), `ms`, `summary`. A skipped step carries `summary.reason`. The `extract` summary carries the guardrail summary; the `repair` summary carries its records. `tool`: one event per formulary or patient-record lookup, with `node`, `agent`, `tool`, `outcome`, `latency_s`, `scrubbed` and an input hash, never the input. `draft` and `error` are unchanged. The stored draft also carries `repair_report`, `guardrail_report` and `tool_events`. Older clients that ignore unknown fields keep working.
- **Record conversation** (needs a key): press Start, talk, press Stop. Nothing is transcribed in the browser. The server transcribes the whole recording and identifies the speakers from the voices (`POST /demo/transcribe`).
- **Record with spacebar** (needs a key): press Start, then **hold the spacebar while the doctor speaks**. Anything else is the patient. You can also hold the on-screen bar with the mouse. The browser cuts the audio at each press and release, and the server transcribes each piece (`POST /demo/transcribe-turns`). Speakers come from the key presses; the words come from the audio model. Press the key just before speaking. Nearly silent pieces are never sent, because a model asked to transcribe silence can invent words.
- **Upload a recording** (needs a key) has no key presses, so an audio-input model (`google/gemini-3.1-flash-lite` by default, override with `MEDSCRIBE_AUDIO_MODEL`) identifies speakers from the voices. Whisper models are not used: they return no speakers, and some accounts block them with a guardrail. Each option has an (i) icon in the app that explains it.
- **Check the lines before generating.** Wrong speaker labels are safe but costly: diagnosis and medication cited from a patient line are dropped by the speaker rule.
- **UI development with hot reload:** run the demo server, then `cd web && npm run dev` (port 5173, proxies to 8000).
- **PDF export** needs Pango; without it the app falls back to a printable HTML page.

## Design decisions

- **Strict speaker rule.** A diagnosis or medication field is dropped if *any* cited line is not a doctor line, even if a doctor line is also cited. This is conservative: a patient saying "yes" to a dose can cause a drop. Worth revisiting once we see real failures.
- **Route is not inferred.** If the doctor says "tablet" but not "orally", the expected route is null and flagged. This keeps "never invent" strict; the healthcare member may prefer to allow obvious routes.
- **List sections.** Sections like `diagnosis` and `advice` are lists of fields, one per item, so each item has its own evidence. An empty list means nothing was said. Missing-info recall only covers single-value fields and the attributes of expected medications.
- **History sections (expert feedback, 2026-12-05).** `duration` is how long ago the complaint started, not how long it has been worse; if the start is not said, it stays null and flagged. The HOPI tells only the current complaint's story (onset, triggers, change over time). Comorbidities go in `past_medical_history`, family illnesses in `family_history`, and habits such as smoking in `personal_history`. Prompts `c0_extract@v2` and `c1_extract@v3` carry these rules. The saved eval numbers in [EVALUATION.md](EVALUATION.md) were produced with the earlier prompt versions.
- **Missing fields in golden cases** are left out of `expected_prescription`; the schema fills them as null with flag `missing`.

## Repository layout

```
configs/models.yaml        model IDs, provider, prompt versions
configs/c2.yaml            C2 routes, audio, features, MCP URLs, retrieval weights
prompts/                   prompt files
web/                       React demo web app (web/dist is built with npm, not committed)
mcp_data/                  synthetic formulary and patient-record data
Dockerfile, docker-compose.yml   C2 stack: API, PostgreSQL, four MCP services
src/medscribe/
  schemas/                 Transcript, Prescription, Field
  llm/                     LLM interface, OpenRouterLLM, FakeLLM
  pipeline/                C0 baseline, C1 pipeline, and post-check
  grounding/               C1 evidence, numeric, field, medication, and semantic checks
  agents/                  C2 LangGraph nodes and C1 adapter
  retrieval/               C2 lexical and vector formulary search
  mcp_servers/             C2 formulary, patient, rules, and draft services
  storage/                 C2 versioned drafts and audit records
  render/                  Jinja2 HTML and WeasyPrint PDF
  audio/                   audio transcription and speaker handling
  api/                     FastAPI apps: C0 API, demo.py (demo web app), c2_runtime.py (production C2)
eval/
  golden/{dev,heldout}/    golden cases (JSONL)
  checkers/                metrics in plain code
  configs/                 eval configs (c0.yaml, c1.yaml, c2.yaml)
  run.py                   runner
tests/                     offline tests and fixtures
```
