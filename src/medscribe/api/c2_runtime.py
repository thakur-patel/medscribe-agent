"""Production C2 application factory and service wiring."""

from __future__ import annotations

import asyncio
import os

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import ConnectionPool

from medscribe.agents.c1_adapter import C1Adapter
from medscribe.agents.graph import C2Services, create_c2_graph
from medscribe.agents.history_agent import PatientHistoryAgent
from medscribe.agents.medication_agent import MedicationCandidateAgent
from medscribe.agents.prescription_agent import PrescriptionAssemblyAgent
from medscribe.agents.repair_agent import RepairAgent
from medscribe.agents.rules_agent import DeterministicRulesAgent
from medscribe.api.auth import OIDCJWTAuthenticator
from medscribe.api.c2 import create_c2_app
from medscribe.audio.transcription import (
    OpenRouterWhisperTranscriber,
    TranscriptionConfig,
    TranscriptionService,
)
from medscribe.c2_config import load_c2_config
from medscribe.config import load_config
from medscribe.control import GatedFormulary, GatedPatientRecords, ToolGate
from medscribe.guardrails.adapter import GuardedC1Adapter
from medscribe.llm import OpenRouterLLM
from medscribe.mcp_clients import MCPFormularyClient, MCPPatientRecordClient
from medscribe.schemas import Transcript
from medscribe.storage import DraftRepository


class _NoFormularySearch:
    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, object]]:
        _ = query, top_k
        return []


class _AsyncTranscriber:
    def __init__(self, service: TranscriptionService):
        self._service = service

    async def transcribe(
        self,
        audio: bytes,
        filename: str,
        content_type: str | None = None,
    ) -> Transcript:
        return await asyncio.to_thread(
            self._service.transcribe,
            audio,
            filename=filename,
            content_type=content_type,
        )


def _checkpoint_connection_string(database_url: str) -> str:
    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    if database_url.startswith("postgresql://"):
        return database_url
    raise ValueError("DATABASE_URL must use PostgreSQL for C2 graph checkpointing")


def app_factory():
    """Create the configured application; required services fail closed on misconfiguration."""
    c2_config = load_c2_config()
    app_config = load_config()
    if not c2_config.features.doctor_approval_required:
        raise RuntimeError("C2 doctor approval cannot be disabled")
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required for the C2 API")

    api_key = os.environ.get(app_config.api_key_env)
    if not api_key:
        raise RuntimeError(f"Set {app_config.api_key_env} before starting the C2 API")

    extraction_llm = OpenRouterLLM.from_config(app_config, c2_config.models.extraction)
    semantic_llm = (
        OpenRouterLLM.from_config(app_config, c2_config.models.semantic)
        if c2_config.features.semantic_verification
        else None
    )
    c1_adapter = C1Adapter(
        extraction_llm=extraction_llm,
        semantic_llm=semantic_llm,
        prompt_template="\n\n".join(
            [
                app_config.prompt("c1_extract").text,
                app_config.prompt("c2_extract").text,
            ]
        ),
        semantic_verification=c2_config.features.semantic_verification,
    )

    formulary_client = (
        MCPFormularyClient(os.environ.get("FORMULARY_MCP_URL", c2_config.mcp.formulary_url))
        if c2_config.features.formulary_enabled
        else _NoFormularySearch()
    )
    patient_client = MCPPatientRecordClient(
        os.environ.get("PATIENT_RECORDS_MCP_URL", c2_config.mcp.patient_records_url)
    )
    tool_gate = ToolGate()  # pre/post-tool hooks
    services = C2Services(
        c1=GuardedC1Adapter(c1_adapter) if c2_config.features.guardrails else c1_adapter,
        medication_agent=MedicationCandidateAgent(
            GatedFormulary(formulary_client, tool_gate),
            top_k=c2_config.retrieval.top_k,
        ),
        rules_agent=DeterministicRulesAgent(),
        prescription_agent=PrescriptionAssemblyAgent(),
        patient_history_agent=PatientHistoryAgent(GatedPatientRecords(patient_client, tool_gate)),
        repair_agent=(
            RepairAgent(extraction_llm, app_config.prompt("c3_repair").text)
            if c2_config.features.repair_loop
            else None
        ),
    )

    repository = DraftRepository(database_url)
    pool: ConnectionPool | None = None
    try:
        repository.create_schema()
        pool = ConnectionPool(
            conninfo=_checkpoint_connection_string(database_url),
            min_size=1,
            max_size=int(os.environ.get("CHECKPOINT_POOL_MAX_SIZE", "10")),
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        )
        pool.open(wait=True)
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()
        graph = create_c2_graph(services, checkpointer)

        issuer = os.environ.get("OIDC_ISSUER")
        audience = os.environ.get("OIDC_AUDIENCE")
        jwks_url = os.environ.get("OIDC_JWKS_URL")
        if not issuer or not audience or not jwks_url:
            raise RuntimeError("OIDC_ISSUER, OIDC_AUDIENCE, and OIDC_JWKS_URL are required")
        authenticator = OIDCJWTAuthenticator(
            issuer=issuer,
            audience=audience,
            jwks_url=jwks_url,
            role_claim=os.environ.get("OIDC_ROLE_CLAIM", "roles"),
        )

        transcriber = None
        if c2_config.features.audio_enabled:
            transcription_config = TranscriptionConfig(
                model=c2_config.transcription.model,
                max_audio_bytes=c2_config.transcription.max_file_bytes,
            )
            transcriber = _AsyncTranscriber(
                TranscriptionService(
                    OpenRouterWhisperTranscriber(
                        transcription_config,
                        api_key=api_key,
                        base_url=app_config.base_url,
                    ),
                    transcription_config,
                )
            )
        app = create_c2_app(
            repository,
            graph,
            authenticator,
            transcriber=transcriber,
            max_audio_bytes=c2_config.transcription.max_file_bytes,
        )
    except Exception:
        if pool is not None:
            pool.close()
        repository.close()
        raise

    if pool is None:
        raise RuntimeError("C2 checkpoint pool was not initialized")
    app.router.on_shutdown.extend([pool.close, repository.close])
    return app
