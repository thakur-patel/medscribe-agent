"""Demo server for the MedScribe web app.

It wires the real C2 workflow (LangGraph graph, C1 extraction and grounding, rules, draft
repository with versions and audit) with demo-friendly parts:

- in-memory SQLite and a MemorySaver checkpointer (no Postgres),
- local lexical formulary search and the synthetic patient-record file (no MCP services),
- a fixed demo doctor instead of OIDC login (never use this module in production),
- a streaming endpoint that emits one event per workflow node, so the UI can show the pipeline.

Run: uv run uvicorn --factory medscribe.api.demo:app_factory --port 8000
"""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.memory import MemorySaver
from pydantic import ValidationError

from medscribe.agents import (
    C1Adapter,
    C2Services,
    DeterministicRulesAgent,
    MedicationCandidateAgent,
    PrescriptionAssemblyAgent,
    create_c2_graph,
)
from medscribe.agents.history_agent import PatientHistoryAgent
from medscribe.api.c2 import AuthenticationError, create_c2_router
from medscribe.audio.chat_transcription import DEFAULT_AUDIO_MODEL, ChatAudioTranscriber
from medscribe.c2_config import load_c2_config
from medscribe.config import REPO_ROOT, AppConfig, load_config
from medscribe.control import GatedFormulary, GatedPatientRecords, ToolGate
from medscribe.llm import LLM, FakeLLM, OpenRouterLLM
from medscribe.observability.metrics import count_invented, mount_metrics, record_run
from medscribe.pipeline import PIPELINE_VERSION
from medscribe.render import render_html, render_pdf
from medscribe.retrieval.lexical import FormularyEntry, LexicalIndex
from medscribe.schemas import Prescription, Transcript
from medscribe.storage import DoctorPrincipal, DraftRepository

NODE_ORDER = [
    "extract",
    "get_patient_history",
    "find_medications",
    "validate_rules",
    "assemble_review_package",
    "doctor_approval_gate",
]
DEMO_DOCTOR = DoctorPrincipal(subject="Dr. R. Sample (demo)", roles=("doctor",))
DEFAULT_PATIENT_ID = "synthetic-demo-001"
MAX_TURNS = 80


class DemoAuthenticator:
    """Accepts any bearer token as the demo doctor. Demo only."""

    def authenticate(self, access_token: str) -> DoctorPrincipal:
        if not access_token:
            raise AuthenticationError
        return DEMO_DOCTOR


class LocalFormulary:
    """Network-free formulary search over mcp_data/synthetic_formulary.json."""

    def __init__(self, path: Path):
        entries = [FormularyEntry.from_dict(item) for item in json.loads(path.read_text())]
        self._index = LexicalIndex(entries)

    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]:
        return [
            {
                "name": hit.entry.name,
                "source_id": hit.entry.source_id,
                "score": hit.score,
                "match_kind": hit.match_kind,
                "synthetic": hit.entry.synthetic,
            }
            for hit in self._index.search(query, top_k=top_k)
        ]


class LocalPatientRecords:
    def __init__(self, path: Path):
        self._records = {r["patient_id"]: r for r in json.loads(path.read_text())}

    def get_patient_record(self, patient_id: str) -> dict[str, Any] | None:
        return self._records.get(patient_id)


class _AsyncTranscriber:
    def __init__(self, service: Any):
        self._service = service

    async def transcribe(
        self, audio: bytes, filename: str, content_type: str | None = None
    ) -> Transcript:
        return await asyncio.to_thread(
            self._service.transcribe, audio, filename=filename, content_type=content_type
        )


def _offline_llm() -> FakeLLM:
    """Fixed fever-case output, so the demo runs with no API key."""
    fixture = (REPO_ROOT / "configs" / "demo_offline_fever.json").read_text()
    return FakeLLM(lambda _messages: fixture)


# List sections where silence matters clinically. An empty list means "nothing said", which
# the schema cannot flag, so the demo counts it as a gap for the doctor.
KEY_SECTIONS = ("allergies", "past_medical_history", "diagnosis")


def _count_fields(prescription: dict | None) -> dict[str, int]:
    if not prescription:
        return {"total": 0, "filled": 0, "flagged": 0, "gaps": 0}
    rx = Prescription.model_validate(prescription)
    fields = [f for _, f in rx.iter_fields()]
    gaps = sum(not getattr(rx, key) for key in KEY_SECTIONS)
    return {
        "total": len(fields),
        "filled": sum(f.value is not None for f in fields),
        "flagged": sum(f.flag is not None for f in fields) + gaps,
        "gaps": gaps,
    }


def _node_summary(node: str, update: dict[str, Any]) -> dict[str, Any]:
    """A short, UI-friendly description of what a workflow node produced."""
    if node == "extract":
        c1 = update.get("c1_result", {})
        counts = _count_fields(update.get("prescription"))
        cost = c1.get("combined_provider_cost_usd")
        if cost is None:
            cost = c1.get("cost_usd", 0.0)
        return {
            "headline": f"{counts['filled']} fields filled, {counts['flagged']} flagged",
            "ok": update.get("status") == "extracted",
            "errors": update.get("errors", []),
            "cost_usd": cost,
            "model_latency_s": c1.get("extraction_latency_s", c1.get("latency_s", 0.0)),
            "input_tokens": c1.get("input_tokens", 0),
            "output_tokens": c1.get("output_tokens", 0),
            "fields": counts,
            "dropped": len(c1.get("drops", [])),
            "substeps": [
                {
                    "name": "LLM extraction",
                    "detail": f"{c1.get('attempts', 1)} call(s), "
                    f"{c1.get('input_tokens', 0)} in / {c1.get('output_tokens', 0)} out tokens",
                },
                {
                    "name": "Evidence grounding",
                    "detail": f"{c1.get('grounding_supported', 0)} supported, "
                    f"{c1.get('grounding_ambiguous', 0)} ambiguous, "
                    f"{c1.get('grounding_unsupported', 0)} unsupported",
                },
                {
                    "name": "Post-check",
                    "detail": f"{len(c1.get('drops', []))} unsupported value(s) dropped",
                },
                {
                    "name": "Semantic verification",
                    "detail": f"{c1.get('semantic_call_count', 0)} call(s) on ambiguous findings"
                    if c1.get("semantic_verification_enabled")
                    else "off",
                },
            ],
        }
    if node == "get_patient_history":
        record = update.get("patient_record")
        return {"headline": "Record found, kept as context only" if record else "No record on file"}
    if node == "find_medications":
        cands = update.get("medication_candidates", [])
        n = sum(len(c.get("candidates", [])) for c in cands)
        return {
            "headline": f"{n} formulary candidate(s) for {len(cands)} medicine(s), no substitution"
        }
    if node == "validate_rules":
        n = len(update.get("rule_findings", []))
        return {"headline": f"{n} finding(s) for the doctor" if n else "No rule findings"}
    if node == "assemble_review_package":
        return {"headline": "Review package ready"}
    return {"headline": ""}


def create_demo_app(
    llm: LLM | None = None,
    config: AppConfig | None = None,
    *,
    transcriber: Any | None = None,
    static_dir: Path | None = None,
) -> FastAPI:
    cfg = config or load_config()
    c2 = load_c2_config()
    api_key = os.environ.get(cfg.api_key_env)
    offline = llm is None and not api_key
    if llm is None:
        llm = _offline_llm() if offline else OpenRouterLLM.from_config(cfg, c2.models.extraction)
    semantic_llm = (
        OpenRouterLLM.from_config(cfg, c2.models.semantic)
        if not offline and c2.features.semantic_verification
        else None
    )
    c1 = C1Adapter(
        extraction_llm=llm,
        semantic_llm=semantic_llm,
        prompt_template="\n\n".join([cfg.prompt("c1_extract").text, cfg.prompt("c2_extract").text]),
        semantic_verification=semantic_llm is not None,
    )
    data_dir = REPO_ROOT / "mcp_data"
    tool_gate = ToolGate()  # pre/post-tool hooks: permission matrix, call budget, result scrub
    services = C2Services(
        c1=c1,
        medication_agent=MedicationCandidateAgent(
            GatedFormulary(LocalFormulary(data_dir / "synthetic_formulary.json"), tool_gate),
            top_k=c2.retrieval.top_k,
        ),
        rules_agent=DeterministicRulesAgent(),
        prescription_agent=PrescriptionAssemblyAgent(),
        patient_history_agent=PatientHistoryAgent(
            GatedPatientRecords(
                LocalPatientRecords(data_dir / "synthetic_patient_records.json"), tool_gate
            )
        ),
    )
    graph = create_c2_graph(services, MemorySaver())
    repository = DraftRepository("sqlite://")
    repository.create_schema()

    audio_model = os.environ.get("MEDSCRIBE_AUDIO_MODEL", DEFAULT_AUDIO_MODEL)
    if transcriber is None and not offline and c2.features.audio_enabled:
        from openai import OpenAI

        # Whisper-style endpoints give no speakers. An audio-input chat model hears the voices.
        transcriber = _AsyncTranscriber(
            ChatAudioTranscriber(
                OpenAI(base_url=cfg.base_url, api_key=api_key),
                audio_model,
                c2.transcription.max_file_bytes,
            )
        )

    app = FastAPI(title="MedScribe demo", version="0.3.0")
    app.include_router(
        create_c2_router(
            repository,
            graph,
            DemoAuthenticator(),
            transcriber=transcriber,
            max_audio_bytes=c2.transcription.max_file_bytes,
        )
    )
    index: dict[str, dict[str, Any]] = {}

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    mount_metrics(app)

    @app.get("/demo/config")
    def demo_config() -> dict[str, Any]:
        return {
            "mode": "offline" if offline else "live",
            "audio_model": audio_model if transcriber is not None else None,
            "model": "fixed demo output" if offline else cfg.model(c2.models.extraction).id,
            "audio_upload": transcriber is not None,
            "default_patient_id": DEFAULT_PATIENT_ID,
            "doctor": DEMO_DOCTOR.subject,
        }

    @app.get("/demo/drafts")
    def list_drafts() -> list[dict[str, Any]]:
        out = []
        for draft_id, meta in reversed(list(index.items())):
            row = repository.get_draft(draft_id)
            out.append({**meta, "id": draft_id, "status": row["status"], "version": row["version"]})
        return out

    @app.post("/demo/transcribe")
    async def transcribe(file: UploadFile = File(...)) -> dict[str, Any]:  # noqa: B008
        if transcriber is None:
            raise HTTPException(503, "audio transcription is not available in offline mode")
        audio = await file.read(c2.transcription.max_file_bytes + 1)
        if not audio or len(audio) > c2.transcription.max_file_bytes:
            raise HTTPException(422, "audio is empty or too large")
        try:
            transcript = await transcriber.transcribe(
                audio, file.filename or "audio", file.content_type
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(502, f"transcription failed: {type(exc).__name__}") from exc
        return transcript.model_dump()

    @app.post("/demo/transcribe-turns")
    async def transcribe_turns(
        segments: list[UploadFile] = File(...),  # noqa: B008
        speakers: list[str] = Form(...),  # noqa: B008
    ) -> dict[str, Any]:
        """Audio pieces whose speaker is already known (the doctor holds a key while speaking).

        The speaker comes from the caller; the model only supplies the words of each piece.
        """
        if transcriber is None:
            raise HTTPException(503, "audio transcription is not available in offline mode")
        if not 1 <= len(segments) <= MAX_TURNS or len(segments) != len(speakers):
            raise HTTPException(422, f"send 1 to {MAX_TURNS} segments, one speaker each")
        if any(s not in ("doctor", "patient") for s in speakers):
            raise HTTPException(422, "speaker must be doctor or patient")
        audio = [await seg.read(c2.transcription.max_file_bytes + 1) for seg in segments]
        if sum(map(len, audio)) > c2.transcription.max_file_bytes:
            raise HTTPException(413, "recording is too large")
        gate = asyncio.Semaphore(6)

        async def words(data: bytes, seg: UploadFile) -> str:
            async with gate:
                try:
                    t = await transcriber.transcribe(
                        data, seg.filename or "segment.wav", seg.content_type
                    )
                except ValueError:
                    return ""  # silence or no speech in this piece
                return " ".join(line.text for line in t.lines).strip()

        try:
            texts = await asyncio.gather(
                *(words(d, s) for d, s in zip(audio, segments, strict=True))
            )
        except Exception as exc:
            raise HTTPException(502, f"transcription failed: {type(exc).__name__}") from exc
        lines: list[dict[str, str]] = []
        for speaker, text in zip(speakers, texts, strict=True):
            if not text:
                continue
            if lines and lines[-1]["speaker"] == speaker:  # same speaker across a short pause
                lines[-1]["text"] += " " + text
            else:
                lines.append({"speaker": speaker, "text": text})
        if not lines:
            raise HTTPException(422, "no speech was found in the recording")
        return {
            "lines": [{"id": f"u{i + 1:02d}", **line} for i, line in enumerate(lines)],
        }

    def _sse(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload, default=str)}\n\n"

    @app.post("/demo/stream")
    def stream_draft(payload: Annotated[Any, Body()]) -> StreamingResponse:
        try:
            body = payload if isinstance(payload, dict) and "transcript" in payload else None
            transcript = Transcript.model_validate(body["transcript"] if body else payload)
        except ValidationError as exc:
            raise HTTPException(422, "invalid transcript") from exc
        patient_id = (body or {}).get("patient_id") or DEFAULT_PATIENT_ID
        label = (body or {}).get("label") or "Consultation"
        draft_id = uuid.uuid4().hex
        thread = {"configurable": {"thread_id": draft_id}}

        def events() -> Iterator[str]:
            yield _sse({"type": "start", "draft_id": draft_id, "nodes": NODE_ORDER})
            yield _sse({"type": "node", "node": NODE_ORDER[0], "status": "running"})
            started = last = time.perf_counter()
            try:
                for chunk in graph.stream(
                    {
                        "request_id": draft_id,
                        "transcript": transcript.model_dump(),
                        "patient_id": patient_id,
                        "approval_required": True,
                        "status": "started",
                        "errors": [],
                    },
                    config=thread,
                    stream_mode="updates",
                ):
                    for node, update in chunk.items():
                        if node not in NODE_ORDER or not isinstance(update, dict):
                            continue
                        now = time.perf_counter()
                        summary = _node_summary(node, update)
                        yield _sse(
                            {
                                "type": "node",
                                "node": node,
                                "status": "failed" if summary.get("ok") is False else "done",
                                "ms": round((now - last) * 1000),
                                "summary": summary,
                            }
                        )
                        last = now
                        nxt = NODE_ORDER.index(node) + 1
                        if nxt < len(NODE_ORDER) and summary.get("ok") is not False:
                            yield _sse(
                                {"type": "node", "node": NODE_ORDER[nxt], "status": "running"}
                            )
                values = graph.get_state(thread).values
                package = values.get("review_package")
                c1_result = values.get("c1_result") or {}
                run_ok = values.get("status") != "failed" and bool(package)
                record_run(
                    "demo",
                    ok=run_ok,
                    latency_s=time.perf_counter() - started,
                    cost_usd=float(c1_result.get("cost_usd") or 0.0),
                    invented=(
                        count_invented(package.get("prescription"), transcript.model_dump())
                        if package
                        else 0
                    ),
                    guard_blocks={"post_check": len(c1_result.get("drops", []))},
                )
                if values.get("status") == "failed" or not package:
                    yield _sse(
                        {"type": "error", "errors": values.get("errors", ["workflow failed"])}
                    )
                    return
                yield _sse(
                    {
                        "type": "node",
                        "node": "doctor_approval_gate",
                        "status": "waiting",
                        "ms": 0,
                        "summary": {"headline": "Waiting for the doctor's decision"},
                    }
                )
                stored = repository.create_draft(
                    draft_id,
                    {
                        "transcript": transcript.model_dump(),
                        "review_package": package,
                        "thread_id": draft_id,
                        "rule_findings": values.get("rule_findings", []),
                    },
                )
                rx = Prescription.model_validate(package["prescription"])
                index[draft_id] = {
                    "label": label,
                    "patient": rx.patient_details.name.value or label,
                    "created": time.strftime("%H:%M"),
                    "total_ms": round((time.perf_counter() - started) * 1000),
                }
                yield _sse(
                    {"type": "draft", "draft": stored, "total_ms": index[draft_id]["total_ms"]}
                )
            except Exception as exc:  # surfaced to the UI instead of a broken stream
                record_run("demo", ok=False, latency_s=time.perf_counter() - started)
                yield _sse({"type": "error", "errors": [f"{type(exc).__name__}: {exc}"]})

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    def _rx_of(draft_id: str) -> Prescription:
        try:
            row = repository.get_draft(draft_id)
        except KeyError as exc:
            raise HTTPException(404, "draft not found") from exc
        return Prescription.model_validate(row["data"]["review_package"]["prescription"])

    @app.get("/demo/drafts/{draft_id}/html", response_class=HTMLResponse)
    def draft_html(draft_id: str) -> str:
        return render_html(_rx_of(draft_id), draft_id, PIPELINE_VERSION)

    @app.get("/demo/drafts/{draft_id}/pdf")
    def draft_pdf(draft_id: str) -> Response:
        try:
            pdf = render_pdf(_rx_of(draft_id), draft_id, PIPELINE_VERSION)
        except OSError as exc:  # WeasyPrint needs Pango; the HTML view still works
            raise HTTPException(
                501, "PDF needs Pango (brew install pango); use the HTML view"
            ) from exc
        return Response(pdf, media_type="application/pdf")

    dist = static_dir or REPO_ROOT / "web" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app


def app_factory() -> FastAPI:
    """Entry point for `uvicorn --factory medscribe.api.demo:app_factory`."""
    from dotenv import load_dotenv

    load_dotenv()
    return create_demo_app()
