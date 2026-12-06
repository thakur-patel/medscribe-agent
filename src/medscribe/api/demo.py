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
from medscribe.agents.repair_agent import RepairAgent
from medscribe.api.c2 import AuthenticationError, create_c2_router
from medscribe.api.demo_offline import FALLBACK_ID, load_scenarios, match_scenario, scripted_llm
from medscribe.audio.chat_transcription import DEFAULT_AUDIO_MODEL, ChatAudioTranscriber
from medscribe.c2_config import load_c2_config
from medscribe.config import REPO_ROOT, AppConfig, load_config
from medscribe.control import GatedFormulary, GatedPatientRecords, ToolGate
from medscribe.guardrails.adapter import GuardedC1Adapter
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
    "repair",
    "assemble_review_package",
    "doctor_approval_gate",
]
# Rendered as "end" in the stream; LangGraph names these two nodes with underscores.
_GRAPH_ENDS = {"__start__": "start", "__end__": "end"}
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
    """The fixed fever result for every transcript. Kept for scripts/demo_resume.py."""
    fixture = (REPO_ROOT / "configs" / "demo_offline" / "fever_fallback.json").read_text()
    return FakeLLM(lambda _messages: fixture)


def demo_agentic_enabled() -> bool:
    """The demo shows the repair loop and guardrails unless MEDSCRIBE_DEMO_AGENTIC=0.

    Production and evaluation read the flags from configs/c2.yaml only. This switch exists for
    the demo server, so the web app can show the whole workflow.
    """
    return os.environ.get("MEDSCRIBE_DEMO_AGENTIC", "1").strip().lower() not in {"0", "false", "no"}


def graph_edges(graph: Any) -> list[dict[str, Any]]:
    """Every edge of the compiled graph, for the stream's start event.

    A conditional edge carries the key LangGraph routes on. When that key equals the target
    node's name, LangGraph drops it, so the target name is used.
    """
    edges = []
    for edge in graph.get_graph().edges:
        source = _GRAPH_ENDS.get(edge.source, edge.source)
        target = _GRAPH_ENDS.get(edge.target, edge.target)
        item: dict[str, Any] = {"from": source, "to": target, "conditional": bool(edge.conditional)}
        if edge.conditional:
            item["condition"] = edge.data or target
        edges.append(item)
    return edges


def _guardrail_summary(report: dict[str, Any] | None) -> dict[str, Any]:
    """The guardrail report for the UI: flagged lines, masked PII count, output actions."""
    if report is None:
        return {"enabled": False}
    return {
        "enabled": True,
        "injection_flagged": bool(report.get("injection_flagged")),
        "flags": report.get("flags", []),
        "masked_tokens": report.get("masked_tokens", 0),
        "output_actions": report.get("output_actions", []),
    }


def _repair_summary(report: dict[str, Any]) -> dict[str, Any]:
    records = report.get("records", [])
    count = {
        s: sum(r["status"] == s for r in records) for s in ("rejected", "reverted", "not_stated")
    }
    applied = report.get("applied", 0)
    return {
        "headline": f"{applied} detail(s) filled from doctor lines, "
        f"{count['rejected']} proposal(s) rejected, {count['reverted']} reverted",
        "ok": True,
        "attempts_used": report.get("attempts_used", 0),
        "applied": applied,
        "rejected": count["rejected"],
        "reverted": count["reverted"],
        "not_stated": count["not_stated"],
        "calls": report.get("calls", 0),
        "cost_usd": report.get("cost_usd", 0.0),
        "latency_s": report.get("latency_s", 0.0),
        "records": records,
    }


def _skip_reason(values: dict[str, Any], repair_enabled: bool) -> str:
    """Why the repair branch was not taken, in plain words."""
    if not repair_enabled:
        return "The repair loop is switched off in this configuration"
    rx = values.get("prescription") or {}
    if not any((m.get("medicine_name") or {}).get("value") for m in rx.get("medications", [])):
        return "No medication on this draft"
    return "No missing medication detail that a nearby doctor line hints at"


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
            "guardrails": _guardrail_summary(update.get("guardrail_report")),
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
    if node == "repair":
        return _repair_summary(update.get("repair_report", {}))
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
    agentic = demo_agentic_enabled()
    repair_on = c2.features.repair_loop or agentic
    guardrails_on = c2.features.guardrails or agentic
    prompt_template = "\n\n".join([cfg.prompt("c1_extract").text, cfg.prompt("c2_extract").text])
    scenarios = load_scenarios() if offline else []
    if llm is None:
        llm = (
            scripted_llm(prompt_template, scenarios)
            if offline
            else OpenRouterLLM.from_config(cfg, c2.models.extraction)
        )
    semantic_llm = (
        OpenRouterLLM.from_config(cfg, c2.models.semantic)
        if not offline and c2.features.semantic_verification
        else None
    )
    c1 = C1Adapter(
        extraction_llm=llm,
        semantic_llm=semantic_llm,
        prompt_template=prompt_template,
        semantic_verification=semantic_llm is not None,
    )
    data_dir = REPO_ROOT / "mcp_data"
    tool_gate = ToolGate()  # pre/post-tool hooks: permission matrix, call budget, result scrub
    services = C2Services(
        c1=GuardedC1Adapter(c1) if guardrails_on else c1,
        repair_agent=RepairAgent(llm, cfg.prompt("c3_repair").text) if repair_on else None,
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
    edges = graph_edges(graph)
    # Optional pause before each step, so a presenter can watch the run. Off by default.
    pace_s = max(0.0, float(os.environ.get("MEDSCRIBE_DEMO_PACE_S", "0") or 0))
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
            "model": "scripted sample" if offline else cfg.model(c2.models.extraction).id,
            "agentic": {"repair_loop": repair_on, "guardrails": guardrails_on},
            "scenarios": [
                {"id": sc.id, "title": sc.title, "fingerprint": sc.fingerprint} for sc in scenarios
            ],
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
            scenario = match_scenario(transcript, scenarios) if offline else None
            yield _sse(
                {
                    "type": "start",
                    "draft_id": draft_id,
                    "nodes": NODE_ORDER,
                    "edges": edges,
                    "agentic": {"repair_loop": repair_on, "guardrails": guardrails_on},
                    "scenario": (
                        None
                        if not offline
                        else {"id": scenario.id, "title": scenario.title, "matched": True}
                        if scenario
                        else {"id": FALLBACK_ID, "title": "Fixed fever sample", "matched": False}
                    ),
                }
            )
            started = time.perf_counter()
            task_start: dict[str, float] = {}
            runs: dict[str, int] = {}  # node -> how many times it has finished
            tool_mark = len(tool_gate.events)
            run_tools: list[dict[str, Any]] = []  # stored with the draft, for the review screen
            try:
                for mode, chunk in graph.stream(
                    {
                        "request_id": draft_id,
                        "transcript": transcript.model_dump(),
                        "patient_id": patient_id,
                        "approval_required": True,
                        "status": "started",
                        "errors": [],
                    },
                    config=thread,
                    stream_mode=["tasks", "updates"],
                ):
                    if mode == "tasks":
                        node = chunk.get("name")
                        if node not in NODE_ORDER or "result" in chunk or "error" in chunk:
                            continue
                        if node == "assemble_review_package" and "repair" not in runs:
                            reason = _skip_reason(graph.get_state(thread).values, repair_on)
                            yield _sse(
                                {
                                    "type": "node",
                                    "node": "repair",
                                    "status": "skipped",
                                    "iteration": 1,
                                    "ms": 0,
                                    "summary": {"headline": reason, "reason": reason},
                                }
                            )
                            runs["repair"] = 0
                        if node == "doctor_approval_gate":
                            continue  # shown as "waiting" once the draft is stored
                        yield _sse(
                            {
                                "type": "node",
                                "node": node,
                                "status": "running",
                                "iteration": runs.get(node, 0) + 1,
                            }
                        )
                        if pace_s:
                            time.sleep(pace_s)  # demo pacing only; not counted in the node's time
                        task_start[node] = time.perf_counter()
                        continue
                    for node, update in chunk.items():
                        if node not in NODE_ORDER or not isinstance(update, dict):
                            continue
                        runs[node] = runs.get(node, 0) + 1
                        ms = round((time.perf_counter() - task_start.get(node, started)) * 1000)
                        summary = _node_summary(node, update)
                        for event in tool_gate.events[tool_mark:]:
                            tool_event = {
                                "node": node,
                                "agent": event.get("agent"),
                                "tool": str(event.get("stage", "")).removeprefix("tool."),
                                "outcome": event.get("outcome"),
                                "latency_s": event.get("latency_s"),
                                "scrubbed": event.get("scrubbed", 0),
                                "input_hash": event.get("input_hash"),
                            }
                            run_tools.append(tool_event)
                            yield _sse({"type": "tool", **tool_event})
                        tool_mark = len(tool_gate.events)
                        yield _sse(
                            {
                                "type": "node",
                                "node": node,
                                "status": "failed" if summary.get("ok") is False else "done",
                                "iteration": runs[node],
                                "ms": ms,
                                "summary": summary,
                            }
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
                        "iteration": 1,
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
                        "tool_events": run_tools,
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
