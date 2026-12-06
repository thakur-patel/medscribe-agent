# MedScribe Agent

A GenAI capstone for IIT Bombay (Generative AI: From Foundations to Autonomous Agents). MedScribe turns a doctor and patient outpatient consultation into a **draft ePrescription** that the doctor reviews and approves.

**Principle: the model proposes; code and the doctor decide.** Nothing on the prescription may be invented. Every field points to the transcript lines it came from, and anything not said is left empty and flagged.

> All data in this repository is synthetic. Never add real patient data.

- [Slides (PDF)](https://github.com/thakur-patel/medscribe-agent/blob/main/docs/MedScribe-Final-Slides.pdf)
- **[Architecture](docs/ARCHITECTURE.md):** the C0, C1 and C2 pipelines, services, design decisions and repository layout
- **[Evaluation](docs/EVALUATION.md):** metrics, how matching works, golden cases and saved results

### Project documents
- **[Iteration log](docs/ITERATIONS.md):** the story, one turn of the loop at a time, with real numbers and what was not built. Start here.
- **[Evaluation journey](docs/journey/index.html)** (open in a browser) and **[architecture page](docs/architecture/index.html)** with the system map, a traced request and the viva sheet
- [Threat model](docs/THREAT_MODEL.md) · [Memory policy](docs/MEMORY_POLICY.md) · [Demo script](docs/DEMO_SCRIPT.md)
- [Experiments log](docs/EXPERIMENTS.md) · [Assumptions and what needs a human](docs/ASSUMPTIONS.md) · [Capstone requirements status](docs/CAPSTONE_REQUIREMENTS.md)
- [Talk track and numbers to show](docs/presentation/TALK_TRACK.md)
- Checks that run on every push: `.github/workflows/ci.yml` (ruff, pytest, an offline eval gate; change a threshold in `eval/gates.yaml`). Monitoring files (Prometheus alert rule, Grafana dashboard) are in `ops/` and are part of `docker-compose.yml`.

## Demo

https://github.com/user-attachments/assets/a1d31412-bc76-409d-9f85-02c5a0aa3dcd

## Quick start

You need Python 3.11+, [uv](https://docs.astral.sh/uv/) and Node.js 20+ (tested on 22).

```bash
git clone https://github.com/thakur-patel/medscribe-agent.git
cd medscribe-agent
uv sync                                          # Python dependencies
cp .env.example .env                             # then optionally add OPENROUTER_API_KEY
cd web && npm install && npm run build && cd ..  # build the web UI
uv run uvicorn --factory medscribe.api.demo:app_factory --port 8000
```

Open <http://localhost:8000>.

- **Without an API key** the app runs in demo mode: the UI works offline and shows a fixed sample result. Recording and uploading are locked.
- **With `OPENROUTER_API_KEY` in `.env`** it calls the real model (about 15 s and $0.003 per draft) and all input options work: play the sample conversation, record, upload audio, or paste text.

The demo server has no login. Do not expose it publicly. Details of each input option are in [Architecture](docs/ARCHITECTURE.md#demo-web-app).

Leave the other variables in `.env.example` (`DATABASE_URL`, `POSTGRES_PASSWORD`, `OIDC_*`) empty. They are only for the [Docker stack](docs/ARCHITECTURE.md#docker-deployment).

## PDF output (optional)

PDF export needs Pango: `brew install pango` on macOS, `apt install libpango-1.0-0 libpangoft2-1.0-0` on Debian or Ubuntu. On Apple Silicon you may also need `export DYLD_FALLBACK_LIBRARY_PATH=$(brew --prefix)/lib`. Without Pango everything else works, the demo app falls back to a printable HTML page, and the two PDF tests are skipped.

## Run the tests

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Tests never call a model; they use a fake LLM.

## Run the plain C0 API

The baseline pipeline without the web UI: transcript JSON in, draft out.

```bash
uv run uvicorn --factory medscribe.api:app_factory --reload
curl -s localhost:8000/draft -H 'content-type: application/json' \
  -d @tests/fixtures/transcript_fever.json | python -m json.tool
```

Endpoints and behaviour: [Architecture](docs/ARCHITECTURE.md#c0-baseline). Needs `OPENROUTER_API_KEY`.

## Run the evaluation

```bash
uv run python -m eval.run --config eval/configs/c0.yaml
```

Calls the model on the 10 dev cases (costs a few cents). Metrics, configs for C1 and C2, and saved results: [Evaluation](docs/EVALUATION.md).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Address already in use` | Another server holds the port. Stop it, or pass a different `--port` and open that number in the browser. |
| Blank page at `/` on the demo app | `web/dist` is missing. Run `cd web && npm install && npm run build`. |
| PDF fails, or the PDF tests are skipped | Install Pango (see above). |
| Record and Upload options are locked | No `OPENROUTER_API_KEY` is set, so the app is in demo mode. Add the key to `.env` and restart. |
| Microphone does not work | Browsers allow it on `localhost` or HTTPS only. |
| Draft is mostly empty and flagged | Speaker labels are wrong or `unclear`. The speaker rule drops diagnosis and medication fields cited from non-doctor lines. Fix the labels before generating. |
