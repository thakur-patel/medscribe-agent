# MedScribe Agent

A GenAI capstone for IIT Bombay (Generative AI: From Foundations to Autonomous Agents). MedScribe turns a doctor and patient outpatient consultation into a **draft ePrescription** that the doctor reviews and approves.

**Principle: the model proposes; code and the doctor decide.** Nothing on the prescription may be invented. Every field points to the transcript lines it came from, and anything not said is left empty and flagged.

> All data in this repository is synthetic. Never add real patient data.

## Demo and slides

- Final presentation slides (PDF): [docs/MedScribe-Final-Slides.pdf](https://github.com/thakur-patel/medscribe-agent/blob/main/docs/MedScribe-Final-Slides.pdf)
- Demo recording (plays below; file copy in [docs/demo.mp4](https://github.com/thakur-patel/medscribe-agent/blob/main/docs/demo.mp4))
- Source code: [github.com/thakur-patel/medscribe-agent](https://github.com/thakur-patel/medscribe-agent)

https://github.com/user-attachments/assets/f240cdc3-f288-49ce-95f0-262b6e80cfc7

This repository preserves **C0** as the fixed baseline and includes a versioned **C1** development pipeline for evidence grounding and deterministic validation.

## Quick start (demo web app)

The fastest way to see MedScribe working. It needs no API key; without one it runs in demo mode on a fixed sample.

```bash
git clone https://github.com/thakur-patel/medscribe-agent.git
cd medscribe-agent
uv sync                                          # Python dependencies
cd web && npm install && npm run build && cd ..  # build the web UI
uv run uvicorn --factory medscribe.api.demo:app_factory --port 8000
```

Open <http://localhost:8000>. Choose **Play sample conversation**, generate the draft, review it, approve it and open the audit trail. To use the real model, set `OPENROUTER_API_KEY` in `.env` (see Setup) and restart. If port 8000 is busy, use another number in the command and in the URL. Prerequisites are listed under Setup.

## Setup

Prerequisites:

| Tool | Version | Needed for |
|---|---|---|
| Python | 3.11+ | everything |
| [uv](https://docs.astral.sh/uv/) | recent | installing and running the Python code |
| Node.js and npm | 20+ (tested on 22) | building the demo web app in `web/` |
| Pango | any | PDF output only (see below) |
| Docker | recent | the C2 Docker stack only |

```bash
uv sync
cp .env.example .env
```

Set `OPENROUTER_API_KEY` in `.env` to make real model calls (extraction, audio transcription, evals). Tests, demo mode and the sample conversation need no key. The other variables in `.env.example` (`DATABASE_URL`, `POSTGRES_PASSWORD`, `OIDC_*`) are only for the Docker stack in the C2 section; leave them empty for everything else. Never commit `.env`.

PDF output uses WeasyPrint, which needs Pango from the system: `brew install pango` on macOS, `apt install libpango-1.0-0 libpangoft2-1.0-0` on Debian or Ubuntu. On macOS, Homebrew's libraries must match Python's CPU architecture (Apple Silicon Python needs the `/opt/homebrew` install), and you may need `export DYLD_FALLBACK_LIBRARY_PATH=$(brew --prefix)/lib`. Without Pango, everything except PDF works and the two PDF tests are skipped.

## Run the tests

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Tests never call a model. The LLM sits behind a small interface (`medscribe.llm.LLM`) and tests use `FakeLLM`, which returns fixtures.

## Run the C0 API

The plain C0 API: transcript JSON in, draft out, no web UI. The demo web app (Quick start, and "Demo web app" below) is a separate entry point, `medscribe.api.demo`, that runs the full C2 workflow.

```bash
uv run uvicorn --factory medscribe.api:app_factory --reload
```

| Endpoint | What it does |
|---|---|
| `POST /draft` | Transcript JSON in (a list of lines, or `{"lines": [...]}`), Prescription JSON out, plus an `id`, the post-check drops, cost and latency |
| `GET /draft/{id}/html` | The draft as HTML, flagged fields highlighted |
| `GET /draft/{id}/pdf` | The same as PDF |

Try it with the test fixture:

```bash
curl -s localhost:8000/draft -H 'content-type: application/json' \
  -d @tests/fixtures/transcript_fever.json | python -m json.tool
```

Drafts are kept in memory, so they disappear when the server restarts.

## Demo web app

A React app (`web/`) over the real C2 workflow, for demos. Flow: capture (live mic, replay, audio upload or pasted text), a live view of the workflow nodes, doctor review with evidence highlighting, approve, audit trail.

```bash
cd web && npm install && npm run build && cd ..      # once, and after UI changes
uv run uvicorn --factory medscribe.api.demo:app_factory --port 8000
# open http://localhost:8000
```

- With `OPENROUTER_API_KEY` set in `.env` it calls the real model (about 15 s per draft, about $0.003). Without a key it runs in **demo mode** (shown in the app as "Demo mode · sample result") on a fixed output for the fever demo case, so the UI works with no network. In demo mode, the options that need the AI to transcribe (Record conversation, Record with spacebar, Upload a recording) are locked; Play sample conversation and Type or paste text still work.
- The demo server uses in-memory storage, local formulary and patient-record files instead of the MCP services, and **no login** (any bearer token is the demo doctor). Never expose it publicly. The production app stays `medscribe.api.c2_runtime`.
- **Play sample conversation** plays *The Price of Development*, a calm voice recording of about 3 minutes, while its transcript is written out line by line. Drafting a prescription from it needs an API key, because demo mode only has a stored result for a fever case. Files and how they were made: [web/public/samples](web/public/samples/README.md).
- **Record conversation** (no keys): press Start, talk, press Stop. Nothing is transcribed in the browser; the server transcribes the whole recording and identifies the speakers from the voices (`POST /demo/transcribe`).
- **Record with spacebar**: press Start, then **hold the spacebar while the doctor speaks**. Anything else is the patient (you can also hold the on-screen bar with the mouse). The browser cuts the audio at each press and release, and the server transcribes each piece (`POST /demo/transcribe-turns`). Speakers come from the key presses; the words come from the audio model. Press the key just before speaking. Pieces that are nearly silent are never sent, because a model asked to transcribe silence can invent words.
- **Upload a recording** has no key presses, so an audio-input model (`google/gemini-3.1-flash-lite` by default, override with `MEDSCRIBE_AUDIO_MODEL`) identifies speakers from the voices. Whisper models are not used: they return no speakers, and some accounts block them with a guardrail. All audio options need a key. Each option has an (i) icon in the app that explains it.
- Always check the lines before generating. Wrong speaker labels are safe but costly: diagnosis and medication cited from a patient line are dropped by the speaker rule.
- The microphone options work on `localhost` or HTTPS only. Browsers block the microphone on plain HTTP at other addresses.
- UI development with hot reload: run the server above, then `cd web && npm run dev` (port 5173, proxies to 8000).
- PDF export needs Pango (see Setup); without it the app falls back to a printable HTML page.

## Run the eval

```bash
uv run python -m eval.run --config eval/configs/c0.yaml
```

This runs every case in `eval/golden/dev/` and writes `eval/results/<timestamp>-c0/` with `cases.jsonl` (one record per case, including raw and final output), `summary.json` and `summary.md`. Failed runs score zero and are counted, never skipped.

| Metric | Meaning |
|---|---|
| `field_precision`, `field_recall` | Non-null predicted values vs expected values, excluding stated negatives. See "How matching works" below. |
| `negatives_recall`, `negatives_extra` | Stated negatives ("no known drug allergies", "no rash"). Recall covers the negatives the golden case expects; extras are other negatives the model recorded, reported but not penalised, since golden cases do not list every negative. |
| `med_exact_recall`, `med_exact_precision` | A medication counts only if name, strength, dose, frequency and duration all match. |
| `missing_info_recall` | Of the fields that were never stated, how many came back null and flagged instead of filled. |
| `invented_rate_raw`, `invented_rate_final` | Share of non-null values with no evidence or with line IDs that do not exist. Raw is what the model wrote; final is after the post-check. |
| `speaker_violations_raw`, `speaker_violations_final` | Diagnosis or medication fields citing a patient line. |
| `cost_usd_*`, `latency_s_median`, `latency_s_p95` | Per case. Cost is OpenRouter's reported cost, or computed from the prices in `configs/models.yaml`. |

### How matching works (checker v2)

Fair on wording, strict on meaning. Every summary records its `checker_version`.

- **Everything is normalised first:** lower case, units (`500mg` = `500 mg`), number words (`forty-five` = `45`), plurals of days and tablets, and frequency synonyms (`TDS` = `three times a day`, `when you have fever` = `SOS`).
- **Medication name, strength, dose, frequency and duration, and patient details, must match exactly** after normalising. "Twice a day before food" is not a frequency of "twice a day".
- **Free-text items** (symptoms, history, findings, diagnosis, investigations, advice, follow-up, allergies, medication instructions) match when at least half the content words of the shorter value appear in the other. Content words skip filler words and are lightly stemmed (`breathlessness` = `breathless`).
- **Numbers and negation must agree.** "After 3 days" never matches "after 7 days", "BP 152/96" never matches "BP 128/82", and "no fever" never matches "fever".
- **Neighbouring sections count:** chief complaints and associated symptoms are one pool, and so are advice and follow-up.
- **Matching is one-to-one:** one predicted item can satisfy only one expected item.
- **Known leniency:** a short history of present illness matches a longer expected one if it is mostly contained in it.

To re-score a saved run with the current checkers (no model calls, so model outputs stay fixed):

```bash
uv run python -m eval.rescore eval/results/<run-folder>
```

### Golden cases

- `eval/golden/dev/seed_cases.jsonl`: 10 synthetic seed cases (4 routine visits, 2 with a dose or frequency never stated, a sound-alike drug, a patient-reported allergy, a patient asking for a drug the doctor does not give, a patient guessing a diagnosis the doctor does not confirm). They are a **draft that needs clinical review** by the team's healthcare member.
- `eval/golden/heldout/`: written by people only and never read during development. See its README.

## What C0 is

```
transcript JSON
  -> one LLM call (prompts/c0_extract.v1.md)
  -> Pydantic validation (one retry with the errors appended)
  -> post-check in plain code
  -> Prescription JSON -> HTML / PDF
```

The separate C1 path keeps the same extraction model and adds transcript grounding,
field/numeric validation, medication mention matching, and conditional semantic
verification. Semantic verification runs only for ambiguous non-null findings, uses
a strict structured response, and revalidates cited transcript lines in code. Its
result is recorded separately; it never rewrites a field or overrides deterministic
unsupported findings. The C0 route does not invoke these C1 checks.

Semantic verification is explicitly enabled for the C1 evaluation in
`eval/configs/c1.yaml` and can be disabled there. C1 reports extraction, semantic,
and combined latency separately. Provider-reported costs are exposed independently
and remain unavailable when OpenRouter does not return a cost; the legacy
`cost_usd` field retains its existing fallback behavior for compatibility.

## C2 workflow (separate development layer)

C2 adds a deterministic LangGraph supervisor around the existing C1 extraction
entry point. C1 remains the source of the prescription; C2 stores its raw and
grounded outputs separately, runs rules, and attaches patient-history and
formulary context only to a doctor-review package. Formulary matches are candidates
with source IDs, not medication substitutions. No agent can approve a draft.

The C2 configuration is separate from the C0/C1 evaluation configuration:

- `configs/c2.yaml` configures model routes, audio, features, MCP URLs, and
  retrieval weights.
- `configs/models.yaml` retains GPT-4.1 Mini as `default`; the extra semantic and
  medication-explainer model entries are not used by the C0 pipeline.
- `eval/configs/c2.yaml` selects the same `dev` cases for C2 evaluation.

The four MCP services expose formulary search, synthetic/local patient-record
lookup, deterministic rules, and read-only draft/audit lookup. Doctor approval
and rejection remain API operations. Draft versions, audit events, and approvals
are persisted transactionally; approval uses a doctor JWT verified against a
configured OIDC issuer, audience, and JWKS endpoint. Production startup fails
closed when those settings are absent. The audio transcription adapter marks
speaker identity `unclear` unless the transcription provider supplies a validated
speaker label.

For local Docker deployment, copy `.env.example` to `.env`, set the OpenRouter
key, a strong PostgreSQL password, and the OIDC issuer/audience/JWKS URL, then run:

```bash
docker compose up --build
```

The Docker stack needs an OIDC identity provider that issues doctor access tokens (for example Keycloak, Auth0 or Entra ID). This repository does not include one, and without it the stack does not start, because production startup fails closed. To try the approval flow without an identity provider, use the demo web app, which has no login.

Only the API is published on port 8000. PostgreSQL and MCP services stay on the
internal Docker network. The API also supports injecting a repository, graph,
authenticator, and fake transcriber for offline tests.

The API routes are `POST /c2/draft`, `POST /c2/audio`, `GET /c2/drafts/{id}`,
`POST /c2/drafts/{id}/submit`, `POST /c2/drafts/{id}/approve`,
`POST /c2/drafts/{id}/reject`, `POST /c2/drafts/{id}/return`,
`POST /c2/drafts/{id}/edit`, and `GET /c2/drafts/{id}/audit`. Each route
requires an OIDC access token with the configured doctor role.

Run the C2 evaluation only after the offline suite passes. It uses the same
development cases and C1 extraction/grounding path, adds synthetic formulary
retrieval and deterministic rule findings, and records embedding telemetry.
Model and embedding calls use OpenRouter and may incur costs; audio, database
approval, and networked MCP service startup are integration-tested separately.

```bash
uv run python -m eval.run --config eval/configs/c2.yaml
```

Compare the generated C2 run with saved C0/C1 result directories:

```bash
uv run python -m eval.compare \
  --c0 eval/results/<saved-c0-run> \
  --c1 eval/results/<saved-c1-run> \
  --c2 eval/results/<new-c2-run>
```

The comparison command writes `comparison.json` and `comparison.md` into the C2
run directory and rejects runs with different case IDs or splits. C2 must not
be judged by added graph nodes or service calls: its context is review-only and
cannot improve or change the C1-derived prescription values.

- **Contracts** (`src/medscribe/schemas/`): every leaf is a `Field` with `value`, `evidence` (line IDs) and `flag` (`missing`, `unclear`, `needs_doctor_check`). A null value must have a flag.
- **Post-check** (`src/medscribe/pipeline/post_check.py`): drops any non-null field with no evidence or unknown line IDs, and any diagnosis or medication field that cites a non-doctor line. Dropped fields become null with flag `needs_doctor_check`, and the drop is logged with the original value.
- **Config** (`configs/models.yaml`): model IDs and prompt versions in one versioned file. Default model `openai/gpt-4.1-mini` through OpenRouter's OpenAI-compatible API.
- **Prompts** (`prompts/`): plain files with six parts: role, context, task, constraints, format, examples.

### Decisions worth knowing

- **Strict speaker rule.** A diagnosis or medication field is dropped if *any* cited line is not a doctor line, even if a doctor line is also cited. This is conservative: a patient saying "yes" to a dose can cause a drop. Worth revisiting once we see real failures.
- **Route is not inferred.** If the doctor says "tablet" but not "orally", the expected route is null and flagged. This keeps "never invent" strict; the healthcare member may prefer to allow obvious routes.
- **List sections.** Sections like `diagnosis` and `advice` are lists of fields, one per item, so each item has its own evidence. An empty list means nothing was said; missing-info recall only covers single-value fields and the attributes of expected medications.
- **History sections (expert feedback, 2026-12-05).** `duration` is how long ago the complaint started, not how long it has been worse; if the start is not said, it stays null and flagged. The HOPI tells only the current complaint's story (onset, triggers, change over time). Comorbidities go in `past_medical_history`, family illnesses in `family_history`, and habits such as smoking in `personal_history`. Prompts `c0_extract@v2` and `c1_extract@v3` carry these rules; the saved eval numbers below were produced with the earlier prompt versions.
- **Missing fields in golden cases** are simply left out of `expected_prescription`; the schema fills them as null with flag `missing`.

### Saved C0 baseline (2026-12-05, checker v2)

`openai/gpt-4.1-mini`, prompt `c0_extract@v1`, 10 dev seed cases (still a draft pending clinical review).

The checked-in saved run is the comparison reference; checker v2 is the current scorer.

| Metric | C0 |
|---|---:|
| Failed runs / retries | 0 / 0 |
| Field precision / recall | 0.9395 / 0.9182 |
| Negatives recall | 0.800 (12 extra negatives recorded) |
| Medication exact recall / precision | 0.875 / 0.875 |
| Missing-info recall | 0.9787 |
| Invented rate (raw and final) | 0.000 / 0.000 |
| Cost per case | $0.001791 |
| Latency median / p95 | 11.946 s / 16.460 s |

## C2 status

C2 is implemented as a separate development layer: it keeps C1 as the
prescription source, adds a checkpointed LangGraph review workflow, hybrid
formulary retrieval, deterministic rules, synthetic patient-history context,
four MCP services, audio transcription, and authenticated versioned approval.
Offline tests cover these components with fakes. A credentialed C2 dev benchmark
was run on 2026-12-05. Docker images built successfully, and a local Compose
startup verified healthy API, database, and all four MCP services. The API
health endpoint responded and a protected draft route rejected an unauthenticated
request. Authenticated approval with a real OIDC issuer and doctor token remains
unverified.

| Metric | C0 | C1 | C2 |
|---|---:|---:|---:|
| Field precision / recall | 0.9395 / 0.9182 | 0.9434 / 0.9091 | 0.9349 / 0.9136 |
| Medication exact recall | 0.8750 | 0.7500 | 0.8125 |
| Invented rate raw / final | 0 / 0 | 0 / 0 | 0 / 0 |
| Model cost per case | $0.001791 | $0.003268 | $0.002556 |
| Median latency | 11.946 s | 14.334 s | 18.033 s |
| P95 latency | 16.460 s | 16.481 s | 47.671 s |

C2 does not meet the C0 no-regression gates: field precision is 0.9349 vs
0.9395, field recall is 0.9136 vs 0.9182, and medication exact recall is
0.8125 vs 0.8750. Invented rates remain zero. The measured embedding cost was
an additional $0.00000234 for the whole 10-case run; see the latest generated
comparison report for full details. The benchmark cases are synthetic
development data and still require clinical review. Do not treat C2 as a
quality pass or proceed to a later milestone until those gates are resolved.

## Layout

```
configs/models.yaml        model IDs, provider, prompt versions
configs/c2.yaml           C2 routes, audio, features, MCP URLs, retrieval weights
prompts/                   prompt files
web/                       React demo web app (web/dist is built with npm, not committed)
mcp_data/                  synthetic formulary and patient-record data
Dockerfile, docker-compose.yml   C2 stack: API, PostgreSQL, four MCP services
src/medscribe/
  schemas/                 Transcript, Prescription, Field
  llm/                     LLM interface, OpenRouterLLM, FakeLLM
  pipeline/                C0 baseline, C1 pipeline, and post-check
  grounding/                C1 evidence, numeric, field, medication, and semantic checks
  agents/                   C2 LangGraph nodes and C1 adapter
  retrieval/                C2 lexical and vector formulary search
  mcp_servers/              C2 formulary, patient, rules, and draft services
  storage/                  C2 versioned drafts and audit records
  render/                  Jinja2 HTML and WeasyPrint PDF
  audio/                    audio transcription and speaker handling
  api/                      FastAPI apps: C0 API, demo.py (demo web app), c2_runtime.py (production C2)
eval/
  golden/{dev,heldout}/    golden cases (JSONL)
  checkers/                metrics in plain code
  configs/                 eval configs (c0.yaml, c1.yaml, c2.yaml)
  run.py                   runner
tests/                     offline tests and fixtures
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Address already in use` | Another server holds the port. Stop it, or pass a different `--port` and open that number in the browser. |
| Blank page at `/` on the demo app | `web/dist` is missing. Run `cd web && npm install && npm run build`. |
| PDF fails, or the PDF tests are skipped | Install Pango (see Setup). The demo app falls back to a printable HTML page. |
| Record and Upload options are locked | No `OPENROUTER_API_KEY` is set, so the app is in demo mode. Add the key to `.env` and restart. |
| Draft is mostly empty and flagged | Speaker labels are wrong or `unclear`. The speaker rule drops diagnosis and medication fields cited from non-doctor lines. Fix the labels before generating. |
