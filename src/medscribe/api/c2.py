"""Dependency-injected C2 API; doctor identity must come from a trusted verifier."""

from __future__ import annotations

import time
import uuid
from typing import Annotated, Any, Protocol

from fastapi import APIRouter, Body, Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from medscribe.guardrails.input import InputScan
from medscribe.guardrails.output import check_output
from medscribe.memory.style import CATALOGUE, StyleMemory
from medscribe.observability.metrics import count_invented, mount_metrics, record_run
from medscribe.pipeline.evidence_matcher import assess_prescription
from medscribe.pipeline.post_check import post_check
from medscribe.schemas import Prescription, Transcript
from medscribe.storage import DoctorPrincipal, DraftRepository


class AuthenticationError(Exception):
    """Raised when an external identity provider rejects an access token."""


class DoctorAuthenticator(Protocol):
    def authenticate(self, access_token: str) -> DoctorPrincipal: ...


class AudioTranscriber(Protocol):
    async def transcribe(
        self,
        audio: bytes,
        filename: str,
        content_type: str | None = None,
    ) -> Transcript: ...


class SubmitRequest(BaseModel):
    expected_version: int = Field(ge=1)


class DraftRequest(BaseModel):
    transcript: Transcript
    patient_id: str | None = None


class DecisionRequest(SubmitRequest):
    comments: str | None = None


class ApproveRequest(DecisionRequest):
    """Approval names the exact content it approves (hash from the draft the doctor viewed)."""

    expected_hash: str


class MemoryRuleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    value: str


class EditRequest(SubmitRequest):
    model_config = ConfigDict(extra="forbid")

    prescription: Prescription


bearer = HTTPBearer(auto_error=True)


def create_c2_router(
    repository: DraftRepository,
    graph: Any,
    authenticator: DoctorAuthenticator,
    *,
    transcriber: AudioTranscriber | None = None,
    max_audio_bytes: int = 24_000_000,
    style_memory: StyleMemory | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/c2", tags=["C2"])

    def doctor(
        credentials: HTTPAuthorizationCredentials = Depends(bearer),  # noqa: B008
    ) -> DoctorPrincipal:
        try:
            principal = authenticator.authenticate(credentials.credentials)
        except AuthenticationError as exc:
            raise HTTPException(401, "invalid or expired doctor access token") from exc
        if "doctor" not in {role.casefold() for role in principal.roles}:
            raise HTTPException(403, "doctor role required")
        return principal

    def invoke_transcript(
        transcript: Transcript,
        patient_id: str | None = None,
        doctor_id: str | None = None,
    ) -> dict[str, Any]:
        draft_id = uuid.uuid4().hex
        config = {"configurable": {"thread_id": draft_id}}
        started = time.perf_counter()
        try:
            result = graph.invoke(
                {
                    "request_id": draft_id,
                    "transcript": transcript.model_dump(),
                    "patient_id": patient_id,
                    **({"doctor_id": doctor_id} if style_memory is not None else {}),
                    "approval_required": True,
                    "status": "started",
                    "errors": [],
                },
                config=config,
            )
        except Exception as exc:
            record_run("c2", ok=False, latency_s=time.perf_counter() - started)
            raise HTTPException(502, f"C2 workflow failed: {type(exc).__name__}") from exc
        if result.get("status") == "failed" or not result.get("review_package"):
            record_run("c2", ok=False, latency_s=time.perf_counter() - started)
            raise HTTPException(502, {"errors": result.get("errors", [])})
        c1_result = result.get("c1_result") or {}
        record_run(
            "c2",
            ok=True,
            latency_s=time.perf_counter() - started,
            cost_usd=float(c1_result.get("cost_usd") or 0.0),
            invented=count_invented(
                result["review_package"].get("prescription"), transcript.model_dump()
            ),
            guard_blocks={"post_check": len(c1_result.get("drops", []))},
        )
        stored = repository.create_draft(
            draft_id,
            {
                "transcript": transcript.model_dump(),
                "review_package": result["review_package"],
                "thread_id": draft_id,
                "rule_findings": result.get("rule_findings", []),
            },
        )
        return stored

    def _get_draft(draft_id: str) -> dict[str, Any]:
        try:
            return repository.get_draft(draft_id)
        except KeyError as exc:
            raise HTTPException(404, "draft not found") from exc

    # ---- Doctor decisions resume the graph --------------------------------------------------
    # The graph parks at `doctor_approval_gate` (interrupt). A decision is recorded in the draft
    # store (which checks the doctor's token, the version and the payload hash) and then resumes
    # the same thread with `Command(resume=...)`, so the graph and the store agree. Test doubles
    # without `get_state` (FakeGraph in older tests) skip the graph part.
    gate = "doctor_approval_gate"

    def _thread(draft_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": draft_id}}

    def _graph_is_real() -> bool:
        return hasattr(graph, "get_state") and hasattr(graph, "update_state")

    def _snapshot(draft_id: str) -> Any:
        snapshot = graph.get_state(_thread(draft_id))
        if not snapshot.values and not snapshot.next:
            raise HTTPException(409, "no workflow thread exists for this draft")
        return snapshot

    def _preflight_decision(draft_id: str) -> None:
        """Read-only: refuse early when the graph cannot take a decision (nothing is written)."""
        if not _graph_is_real():
            return
        snapshot = _snapshot(draft_id)
        waiting = tuple(snapshot.next) == (gate,)
        returned = not snapshot.next and snapshot.values.get("status") == "returned_for_edits"
        if not (waiting or returned):
            raise HTTPException(
                409,
                "workflow is not waiting for a decision "
                f"(status {snapshot.values.get('status')!r})",
            )

    def _sync_graph(draft_id: str, stored: dict[str, Any]) -> None:
        """Give the graph the current draft and park it at the gate again.

        Used after an edit (so the graph holds the edited content, and its own hash check
        compares against it) and before a decision on a draft that was returned for edits.
        """
        package = (stored["data"].get("review_package")) or {}
        graph.update_state(
            _thread(draft_id),
            {
                "review_package": package,
                "prescription": package.get("prescription"),
                "status": "pending_review",
                "approval_decision": {},
            },
            as_node="assemble_review_package",
        )

    def _resume_graph(
        draft_id: str,
        stored: dict[str, Any],
        status: str,
        doctor_id: str,
        comments: str | None,
        content_hash_value: str,
    ) -> dict[str, Any] | None:
        """Resume the graph with the doctor's decision. Runs only after the store accepted it."""
        if not _graph_is_real():
            return None
        decision = {
            "status": status,
            "doctor": doctor_id,
            "content_hash": content_hash_value,
            "version": stored["version"],
            "comments": comments,
        }
        try:
            if not graph.get_state(_thread(draft_id)).next:
                _sync_graph(draft_id, stored)  # draft was returned for edits, graph had ended
            graph.invoke(Command(resume=decision), config=_thread(draft_id), durability="sync")
            final = graph.get_state(_thread(draft_id))
            if final.values.get("status") != status:
                raise RuntimeError(f"graph ended in {final.values.get('status')!r}")
        except Exception as exc:
            repository.record_event(
                draft_id,
                doctor_id,
                "workflow_resume_failed",
                stored["version"],
                {"decision": status, "error": type(exc).__name__},
            )
            raise HTTPException(
                502,
                f"decision {status!r} was recorded but the workflow could not resume "
                f"({type(exc).__name__}); see the audit trail",
            ) from exc
        return {"status": final.values.get("status"), "waiting_at": list(final.next)}

    def _with_workflow(stored: dict[str, Any], workflow: dict[str, Any] | None) -> dict[str, Any]:
        return stored if workflow is None else {**stored, "workflow": workflow}

    @router.post("/draft")
    def create_draft(
        payload: Annotated[Any, Body()],
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        try:
            request = (
                DraftRequest.model_validate(payload)
                if isinstance(payload, dict) and "transcript" in payload
                else DraftRequest(transcript=Transcript.model_validate(payload))
            )
        except ValidationError as exc:
            raise HTTPException(422, "invalid transcript") from exc
        return invoke_transcript(request.transcript, request.patient_id, principal.subject)

    @router.post("/audio")
    async def create_audio_draft(
        file: UploadFile = File(...),  # noqa: B008
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        if transcriber is None:
            raise HTTPException(503, "audio transcription is not configured")
        audio = await file.read(max_audio_bytes + 1)
        if len(audio) > max_audio_bytes:
            raise HTTPException(413, "audio upload exceeds configured size limit")
        if not audio:
            raise HTTPException(422, "audio upload is empty")
        try:
            transcript = await transcriber.transcribe(
                audio,
                file.filename or "audio",
                file.content_type,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(502, f"audio transcription failed: {type(exc).__name__}") from exc
        return invoke_transcript(transcript, doctor_id=principal.subject)

    @router.get("/drafts/{draft_id}")
    def get_draft(
        draft_id: str,
        _: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        return _get_draft(draft_id)

    @router.post("/drafts/{draft_id}/submit")
    def submit_draft(
        draft_id: str,
        request: SubmitRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        try:
            return repository.submit(draft_id, request.expected_version, principal.subject)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.post("/drafts/{draft_id}/approve")
    def approve_draft(
        draft_id: str,
        request: ApproveRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        draft = _get_draft(draft_id)
        shown = (draft["data"].get("review_package") or {}).get("prescription")
        if shown is not None:
            transcript = Transcript.model_validate(draft["data"]["transcript"])
            _, report = check_output(
                Prescription.model_validate(shown), transcript, InputScan(), check_names=False
            )
            if report.actions:
                raise HTTPException(422, "draft failed the output guardrail at approval time")
        # The hash check comes first. A stale or missing hash never reaches the graph.
        if not request.expected_hash or request.expected_hash != draft["content_hash"]:
            raise HTTPException(409, "Approval hash does not match the current draft content")
        _preflight_decision(draft_id)
        try:
            approved = repository.approve(
                draft_id,
                request.expected_version,
                principal.subject,
                request.expected_hash,
                request.comments,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        workflow = _resume_graph(
            draft_id,
            approved,
            "approved",
            principal.subject,
            request.comments,
            request.expected_hash,
        )
        return _with_workflow(approved, workflow)

    @router.post("/drafts/{draft_id}/reject")
    def reject_draft(
        draft_id: str,
        request: DecisionRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        _get_draft(draft_id)
        _preflight_decision(draft_id)
        try:
            rejected = repository.reject(
                draft_id,
                request.expected_version,
                principal.subject,
                request.comments,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        workflow = _resume_graph(
            draft_id,
            rejected,
            "rejected",
            principal.subject,
            request.comments,
            rejected["content_hash"],
        )
        return _with_workflow(rejected, workflow)

    @router.post("/drafts/{draft_id}/return")
    def return_for_edits(
        draft_id: str,
        request: DecisionRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        _get_draft(draft_id)
        _preflight_decision(draft_id)
        try:
            returned = repository.return_for_edits(
                draft_id,
                request.expected_version,
                principal.subject,
                request.comments,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        workflow = _resume_graph(
            draft_id,
            returned,
            "returned_for_edits",
            principal.subject,
            request.comments,
            returned["content_hash"],
        )
        return _with_workflow(returned, workflow)

    @router.post("/drafts/{draft_id}/edit")
    def edit_draft(
        draft_id: str,
        request: EditRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        existing = _get_draft(draft_id)
        data = existing["data"]
        transcript = Transcript.model_validate(data["transcript"])
        prescription, drops = post_check(request.prescription, transcript)
        findings = assess_prescription(request.prescription, transcript)
        serialized_findings = [finding.to_dict() for finding in findings]
        serialized_findings.extend(
            {
                "field": drop.path,
                "value": drop.original_value,
                "status": "unsupported",
                "reason": drop.reason,
            }
            for drop in drops
        )
        if drops or prescription.model_dump() != request.prescription.model_dump():
            raise HTTPException(422, "edited prescription failed transcript evidence validation")
        if _graph_is_real():
            _snapshot(draft_id)  # refuse before writing when the workflow thread is gone
        try:
            edited = repository.update_prescription(
                draft_id,
                request.expected_version,
                principal.subject,
                prescription.model_dump(),
                serialized_findings,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        if _graph_is_real():
            # The graph must hold the edited content, parked at the gate, so an earlier
            # approval (a different hash) cannot complete it.
            _sync_graph(draft_id, edited)
        return edited

    @router.get("/drafts/{draft_id}/workflow")
    def get_workflow(
        draft_id: str,
        _: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        """Where the graph thread is: status, the step it waits at, and the recorded decision."""
        _get_draft(draft_id)
        if not _graph_is_real():
            raise HTTPException(501, "this graph cannot report its state")
        snapshot = _snapshot(draft_id)
        return {
            "draft_id": draft_id,
            "status": snapshot.values.get("status"),
            "waiting_at": list(snapshot.next),
            "approval_decision": snapshot.values.get("approval_decision") or None,
        }

    @router.get("/drafts/{draft_id}/audit")
    def get_audit(
        draft_id: str,
        _: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> list[dict[str, Any]]:
        try:
            return repository.list_audit(draft_id)
        except KeyError as exc:
            raise HTTPException(404, "draft not found") from exc

    if style_memory is not None:
        _add_memory_routes(router, style_memory, doctor)

    return router


def _add_memory_routes(router: APIRouter, memory: StyleMemory, doctor: Any) -> None:
    """Style preferences. Every route is scoped to the signed-in doctor's own id."""

    @router.get("/memory")
    def list_memory(principal: DoctorPrincipal = Depends(doctor)) -> dict[str, Any]:  # noqa: B008
        return {
            "rules": [r.to_dict() for r in memory.list(principal.subject)],
            "catalogue": {kind: list(values) for kind, values in CATALOGUE.items()},
        }

    @router.post("/memory")
    def add_memory(
        request: MemoryRuleRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        try:
            return memory.add_approved(principal.subject, request.kind, request.value).to_dict()
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/memory/{rule_id}/approve")
    def approve_memory(
        rule_id: str,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        try:
            return memory.approve(principal.subject, rule_id).to_dict()
        except KeyError as exc:
            raise HTTPException(404, "rule not found") from exc

    @router.delete("/memory/{rule_id}")
    def delete_memory(
        rule_id: str,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        if not memory.delete(principal.subject, rule_id):
            raise HTTPException(404, "rule not found")
        return {"deleted": 1}

    @router.delete("/memory")
    def delete_all_memory(
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        return {"deleted": memory.delete_all(principal.subject)}


def create_c2_app(
    repository: DraftRepository,
    graph: Any,
    authenticator: DoctorAuthenticator,
    *,
    transcriber: AudioTranscriber | None = None,
    max_audio_bytes: int = 24_000_000,
    style_memory: StyleMemory | None = None,
) -> FastAPI:
    app = FastAPI(title="MedScribe C2", version="0.2.0")
    app.include_router(
        create_c2_router(
            repository,
            graph,
            authenticator,
            transcriber=transcriber,
            max_audio_bytes=max_audio_bytes,
            style_memory=style_memory,
        )
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    mount_metrics(app)
    return app
