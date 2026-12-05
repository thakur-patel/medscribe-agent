"""Dependency-injected C2 API; doctor identity must come from a trusted verifier."""

from __future__ import annotations

import time
import uuid
from typing import Annotated, Any, Protocol

from fastapi import APIRouter, Body, Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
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
        return approved

    @router.post("/drafts/{draft_id}/reject")
    def reject_draft(
        draft_id: str,
        request: DecisionRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        try:
            rejected = repository.reject(
                draft_id,
                request.expected_version,
                principal.subject,
                request.comments,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return rejected

    @router.post("/drafts/{draft_id}/return")
    def return_for_edits(
        draft_id: str,
        request: DecisionRequest,
        principal: DoctorPrincipal = Depends(doctor),  # noqa: B008
    ) -> dict[str, Any]:
        try:
            returned = repository.return_for_edits(
                draft_id,
                request.expected_version,
                principal.subject,
                request.comments,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return returned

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
        try:
            return repository.update_prescription(
                draft_id,
                request.expected_version,
                principal.subject,
                prescription.model_dump(),
                serialized_findings,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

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
            "catalogue": {kind: sorted(values) for kind, values in CATALOGUE.items()},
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
