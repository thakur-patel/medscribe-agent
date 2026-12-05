from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

from medscribe.api import c2_runtime


class FakePool:
    def __init__(self):
        self.opened = False
        self.closed = False

    def open(self, *, wait):
        assert wait is True
        self.opened = True

    def close(self):
        self.closed = True


class FakeCheckpointer(MemorySaver):
    def __init__(self, pool):
        super().__init__()
        self.pool = pool
        self.configured = False

    def setup(self):
        self.configured = True


class FakeRepository:
    def __init__(self, database_url):
        assert database_url.startswith("postgresql")
        self.schema_created = False
        self.closed = False

    def create_schema(self):
        self.schema_created = True

    def close(self):
        self.closed = True


class FakeLLM:
    @classmethod
    def from_config(cls, config, model_key):
        assert model_key in config.models
        return cls()

    def complete(self, messages):
        raise AssertionError("runtime factory must not make model calls")

    def complete_semantic(self, messages):
        raise AssertionError("runtime factory must not make model calls")


def test_runtime_factory_wires_services_and_closes_resources(monkeypatch):
    pool = FakePool()
    checkpointer = FakeCheckpointer(pool)
    repository = FakeRepository("postgresql+psycopg://user:pass@db:5432/medscribe")

    monkeypatch.setattr(c2_runtime, "ConnectionPool", lambda **kwargs: pool)
    monkeypatch.setattr(c2_runtime, "PostgresSaver", lambda value: checkpointer)
    monkeypatch.setattr(c2_runtime, "DraftRepository", lambda url: repository)
    monkeypatch.setattr(c2_runtime, "OpenRouterLLM", FakeLLM)
    monkeypatch.setattr(c2_runtime, "MCPFormularyClient", lambda url: object())
    monkeypatch.setattr(c2_runtime, "MCPPatientRecordClient", lambda url: object())
    monkeypatch.setattr(c2_runtime, "OIDCJWTAuthenticator", lambda **kwargs: object())
    monkeypatch.setattr(
        c2_runtime, "OpenRouterWhisperTranscriber", lambda *args, **kwargs: object()
    )
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@db:5432/medscribe")
    monkeypatch.setenv("OPENROUTER_API_KEY", "not-a-real-key")
    monkeypatch.setenv("OIDC_ISSUER", "https://issuer.example")
    monkeypatch.setenv("OIDC_AUDIENCE", "medscribe")
    monkeypatch.setenv("OIDC_JWKS_URL", "https://issuer.example/.well-known/jwks.json")

    app = c2_runtime.app_factory()
    assert pool.opened and checkpointer.configured and repository.schema_created
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
    assert pool.closed and repository.closed


def test_checkpoint_url_requires_postgresql():
    assert (
        c2_runtime._checkpoint_connection_string("postgresql+psycopg://user:pass@db:5432/medscribe")
        == "postgresql://user:pass@db:5432/medscribe"
    )
    try:
        c2_runtime._checkpoint_connection_string("sqlite:///local.db")
    except ValueError as exc:
        assert "PostgreSQL" in str(exc)
    else:
        raise AssertionError("non-PostgreSQL checkpoint URL was accepted")
