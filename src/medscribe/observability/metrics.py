"""Prometheus metrics for the demo and C2 apps.

Exposed at GET /metrics. Names:
- medscribe_runs_total{pipeline,outcome}
- medscribe_run_latency_seconds{pipeline} (histogram)
- medscribe_cost_usd_total{pipeline}
- medscribe_invented_fields_total{pipeline}: non-null values with no valid evidence in the
  FINAL output. The post-check should keep this at 0, so any increase is an alert.
- medscribe_guard_blocks_total{guard}: values dropped by a guard (post-check, guardrails).
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram
from prometheus_client import generate_latest as _generate_latest

from medscribe.pipeline.post_check import evidence_problem
from medscribe.schemas import Prescription, Transcript

REGISTRY = CollectorRegistry()
RUNS = Counter("medscribe_runs_total", "Pipeline runs", ["pipeline", "outcome"], registry=REGISTRY)
LATENCY = Histogram(
    "medscribe_run_latency_seconds",
    "End-to-end run latency",
    ["pipeline"],
    buckets=(1, 2, 5, 10, 20, 30, 60, 120),
    registry=REGISTRY,
)
COST = Counter("medscribe_cost_usd_total", "Model cost in USD", ["pipeline"], registry=REGISTRY)
INVENTED = Counter(
    "medscribe_invented_fields_total",
    "Final fields with a value but no valid evidence",
    ["pipeline"],
    registry=REGISTRY,
)
GUARD_BLOCKS = Counter(
    "medscribe_guard_blocks_total", "Values blocked by a guard", ["guard"], registry=REGISTRY
)


def count_invented(prescription: dict | Prescription | None, transcript: dict | Transcript) -> int:
    if prescription is None:
        return 0
    rx = (
        prescription
        if isinstance(prescription, Prescription)
        else Prescription.model_validate(prescription)
    )
    tr = transcript if isinstance(transcript, Transcript) else Transcript.model_validate(transcript)
    lines = tr.by_id()
    return sum(evidence_problem(field, lines) is not None for _, field in rx.iter_fields())


def record_run(
    pipeline: str,
    *,
    ok: bool,
    latency_s: float,
    cost_usd: float = 0.0,
    invented: int = 0,
    guard_blocks: dict[str, int] | None = None,
) -> None:
    RUNS.labels(pipeline, "ok" if ok else "failed").inc()
    LATENCY.labels(pipeline).observe(latency_s)
    if cost_usd:
        COST.labels(pipeline).inc(cost_usd)
    if invented:
        INVENTED.labels(pipeline).inc(invented)
    for guard, n in (guard_blocks or {}).items():
        if n:
            GUARD_BLOCKS.labels(guard).inc(n)


def render_metrics() -> bytes:
    return _generate_latest(REGISTRY)


def mount_metrics(app: FastAPI) -> None:
    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(render_metrics(), media_type=CONTENT_TYPE_LATEST)


def snapshot() -> dict[str, Any]:
    """Current counter values, handy for tests."""
    out: dict[str, Any] = {}
    for family in REGISTRY.collect():
        for sample in family.samples:
            out[f"{sample.name}{sorted(sample.labels.items())}"] = sample.value
    return out
