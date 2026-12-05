"""Eval runner.

    uv run python -m eval.run --config eval/configs/c0.yaml

Runs every case in the configured split, writes eval/results/<timestamp>-<name>/ with
cases.jsonl (one record per case), summary.json and summary.md, and prints the summary.
Failed runs are scored as zero and counted, never skipped.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import yaml

from eval.c2 import run_c2_case
from eval.cases import Case, load_cases
from eval.checkers import CHECKER_VERSION, CaseMetrics, aggregate, score_case
from eval.repeats import combine
from medscribe.c2_config import load_c2_config
from medscribe.config import REPO_ROOT, load_config
from medscribe.llm import LLM, OpenRouterLLM
from medscribe.observability import TraceWriter, TracingLLM, current_case
from medscribe.pipeline import PIPELINE_VERSION, draft, draft_c1
from medscribe.retrieval.hybrid import HybridRetriever, load_formulary


def _p95(values: list[float]) -> float:
    if len(values) < 2:
        return values[0] if values else 0.0
    return statistics.quantiles(values, n=20, method="inclusive")[-1]


def run_case(
    case: Case,
    llm: LLM,
    prompt: str,
    pipeline: str = PIPELINE_VERSION,
    semantic_verification: bool = True,
) -> dict:
    if pipeline == "c0":
        run_draft = draft
    elif pipeline == "c1":
        return _run_c1_case(case, llm, prompt, semantic_verification)
    else:
        raise ValueError(f"unknown pipeline {pipeline!r}; expected 'c0' or 'c1'")

    result = run_draft(case.transcript, llm, prompt)
    return _score_result(case, result)


def _run_c1_case(case: Case, llm: LLM, prompt: str, semantic_verification: bool) -> dict:
    result = draft_c1(
        case.transcript,
        llm,
        prompt,
        semantic_verification=semantic_verification,
    )
    return _score_result(case, result)


def _score_result(case: Case, result) -> dict:
    metrics = score_case(
        case.expected, result.prescription, result.raw_prescription, case.transcript
    )
    return {
        "case_id": case.case_id,
        "tags": case.tags,
        **result.summary(),
        "metrics": metrics.to_dict(),
        "prescription": result.prescription.model_dump() if result.prescription else None,
        "raw_prescription": (
            result.raw_prescription.model_dump() if result.raw_prescription else None
        ),
    }


def summarize(records: list[dict], meta: dict) -> dict:
    metrics = aggregate([CaseMetrics(**r["metrics"]) for r in records])
    latencies = [r["latency_s"] for r in records]
    costs = [r["cost_usd"] for r in records]
    summary = {
        **meta,
        "cases": len(records),
        "failed_runs": sum(not r["ok"] for r in records),
        "retried_runs": sum(r["attempts"] > 1 for r in records),
        **metrics,
        "cost_usd_total": round(sum(costs), 6),
        "cost_usd_per_case": round(sum(costs) / len(costs), 6) if costs else 0.0,
        "latency_s_median": round(statistics.median(latencies), 3) if latencies else 0.0,
        "latency_s_p95": round(_p95(latencies), 3),
    }
    if any("edits_needed" in r for r in records):
        edits = [r.get("edits_needed", 0) for r in records]
        summary["edits_needed_total"] = sum(edits)
        summary["edits_needed_per_case"] = round(sum(edits) / len(edits), 4)
    if meta.get("pipeline") in {"c1", "c2"}:
        semantic_reports = [
            finding for record in records for finding in record.get("semantic_report", [])
        ]
        semantic_calls = [finding for finding in semantic_reports if finding.get("call_attempted")]
        semantic_latencies = [finding["call_latency_s"] for finding in semantic_calls]
        semantic_costs = [finding.get("provider_cost_usd") for finding in semantic_calls]
        extraction_costs = [record.get("extraction_provider_cost_usd") for record in records]
        semantic_cost_total = _measured_total(semantic_costs)
        extraction_cost_total = _measured_total(extraction_costs)
        summary.update(
            {
                "semantic_call_count": len(semantic_calls),
                "semantic_successful_call_count": sum(
                    finding.get("api_succeeded", False) for finding in semantic_calls
                ),
                "semantic_api_failure_count": sum(
                    finding.get("api_failed", False) for finding in semantic_calls
                ),
                "semantic_supported_count": sum(
                    finding["status"] == "supported" for finding in semantic_reports
                ),
                "semantic_ambiguous_count": sum(
                    finding["status"] == "ambiguous" for finding in semantic_reports
                ),
                "semantic_unsupported_count": sum(
                    finding["status"] == "unsupported" for finding in semantic_reports
                ),
                "semantic_total_cost_usd": semantic_cost_total,
                "semantic_cost_per_call_usd": (
                    semantic_cost_total / len(semantic_calls)
                    if semantic_calls and semantic_cost_total is not None
                    else None
                ),
                "semantic_total_latency_s": sum(semantic_latencies),
                "semantic_median_latency_s": (
                    round(statistics.median(semantic_latencies), 3) if semantic_latencies else 0.0
                ),
                "semantic_p95_latency_s": round(_p95(semantic_latencies), 3),
                "extraction_provider_cost_usd": extraction_cost_total,
                "extraction_cost_per_case_usd": (
                    extraction_cost_total / len(records)
                    if extraction_cost_total is not None and records
                    else None
                ),
                "extraction_total_latency_s": round(
                    sum(record["extraction_latency_s"] for record in records), 3
                ),
                "combined_provider_cost_usd": (
                    extraction_cost_total + semantic_cost_total
                    if extraction_cost_total is not None and semantic_cost_total is not None
                    else None
                ),
                "combined_end_to_end_cost_usd": (
                    extraction_cost_total + semantic_cost_total
                    if extraction_cost_total is not None and semantic_cost_total is not None
                    else None
                ),
                "legacy_combined_cost_usd": summary["cost_usd_total"],
                "combined_end_to_end_latency_s": round(sum(latencies), 3),
            }
        )
    return summary


def _measured_total(costs: list[float | None]) -> float | None:
    if not costs:
        return 0.0
    if any(cost is None for cost in costs):
        return None
    return sum(cost for cost in costs if cost is not None)


def _fmt(v: object) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.3f}" if v < 1 or v != int(v) else f"{v:.0f}"
    return str(v)


def to_markdown(summary: dict, records: list[dict]) -> str:
    lines = [f"# Eval summary: {summary['name']} ({summary['split']})", ""]
    lines += ["| Metric | Value |", "|---|---|"]
    lines += [f"| {k} | {_fmt(v)} |" for k, v in summary.items()]
    lines += ["", "## Per case", ""]
    lines += [
        "| case | tags | ok | field P | field R | med exact | missing recall | "
        "invented raw | speaker raw | drops | latency s | cost USD |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        m = r["metrics"]
        p = m["field_tp"] / m["field_pred"] if m["field_pred"] else None
        rc = m["field_tp"] / m["field_expected"] if m["field_expected"] else None
        mr = m["missing_recalled"] / m["missing_expected"] if m["missing_expected"] else None
        lines.append(
            f"| {r['case_id']} | {', '.join(r['tags'])} | {'yes' if r['ok'] else 'NO'} | "
            f"{_fmt(p)} | {_fmt(rc)} | {m['med_exact']}/{m['med_expected']} | {_fmt(mr)} | "
            f"{m['raw_invented']} | {m['raw_speaker_violations']} | {len(r['drops'])} | "
            f"{r['latency_s']:.2f} | {r['cost_usd']:.5f} |"
        )
    return "\n".join(lines) + "\n"


def run_eval(
    config_path: str | Path,
    llm: LLM | None = None,
    out_root: Path | None = None,
    *,
    semantic_llm: LLM | None = None,
    embedding_provider: object | None = None,
    repeats: int = 1,
    trace_dir: Path | None = None,
) -> Path:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    cfg = yaml.safe_load(Path(config_path).read_text())
    app_cfg = load_config()
    pipeline = cfg.get("pipeline", PIPELINE_VERSION)
    if pipeline not in {"c0", "c1", "c2"}:
        raise ValueError(f"unknown pipeline {pipeline!r}; expected 'c0', 'c1', or 'c2'")
    c2_config = load_c2_config() if pipeline == "c2" else None
    prompt_key = cfg.get("prompt", "c0_extract" if pipeline == "c0" else "c1_extract")
    prompt = app_cfg.prompt(prompt_key)
    model_key = (
        c2_config.models.extraction if c2_config is not None else cfg.get("model", "default")
    )
    model = app_cfg.model(model_key)
    semantic_verification = bool(
        cfg.get(
            "semantic_verification",
            cfg.get("features", {}).get(
                "semantic_verification",
                c2_config.features.semantic_verification if c2_config is not None else False,
            ),
        )
    )
    prompt_text = prompt.text
    c2_prompt = None
    if pipeline == "c2":
        c2_prompt = app_cfg.prompt("c2_extract")
        prompt_text = "\n\n".join([prompt_text, c2_prompt.text])
    cases = load_cases(REPO_ROOT / cfg["golden_dir"], cfg["split"])
    if not cases:
        raise SystemExit(f"no cases found for split {cfg['split']!r}")
    if llm is None:
        llm = OpenRouterLLM.from_config(app_cfg, model_key)
    embedding_index_telemetry = {
        "call_count": 0,
        "total_latency_s": 0.0,
        "provider_cost_usd": 0.0,
    }

    if pipeline == "c2":
        if c2_config is None:
            raise RuntimeError("C2 settings were not loaded")
        embedding_index_telemetry["provider_cost_usd"] = (
            0.0 if c2_config.retrieval.vector_weight == 0 else None
        )
        if semantic_verification and semantic_llm is None:
            semantic_llm = (
                llm
                if isinstance(llm, OpenRouterLLM) and model_key == c2_config.models.semantic
                else OpenRouterLLM.from_config(app_cfg, c2_config.models.semantic)
            )
        if embedding_provider is None and c2_config.retrieval.vector_weight > 0:
            from medscribe.mcp_servers.formulary import OpenRouterEmbeddingProvider

            api_key = os.environ.get(app_cfg.api_key_env)
            if not api_key:
                raise RuntimeError(f"Set {app_cfg.api_key_env} before running C2 evaluation")
            embedding_provider = OpenRouterEmbeddingProvider(
                model=c2_config.embeddings.model,
                base_url=app_cfg.base_url,
                api_key=api_key,
            )
        repair_enabled = bool(
            cfg.get("features", {}).get("repair_loop", c2_config.features.repair_loop)
        )
        repair_prompt = app_cfg.prompt("c3_repair").text if repair_enabled else None
        guardrails_enabled = bool(
            cfg.get("features", {}).get("guardrails", c2_config.features.guardrails)
        )
        memory_cfg = cfg.get("memory") or {}
        style_rules = []
        style_hints = None
        if memory_cfg:
            import tempfile

            from medscribe.memory.style import StyleMemory

            store = StyleMemory(Path(tempfile.mkdtemp()) / "style.json")
            style_rules = [
                store.add_approved("eval-doctor", kind, value)
                for kind, value in memory_cfg.get("rules", {}).items()
            ]
            if memory_cfg.get("inject", False):
                style_hints = store.hints("eval-doctor")
        retrieval = cfg.get("retrieval", {})
        top_k = int(retrieval.get("top_k", c2_config.retrieval.top_k))
        retriever = HybridRetriever(
            load_formulary(),
            embedding_provider=embedding_provider,
            lexical_weight=c2_config.retrieval.lexical_weight,
            vector_weight=c2_config.retrieval.vector_weight,
            top_k=top_k,
        )
        from medscribe.mcp_servers.formulary import HybridFormularySearch

        searcher = HybridFormularySearch(retriever)
        telemetry = getattr(embedding_provider, "telemetry", None)
        if callable(telemetry):
            initial = telemetry()
            embedding_index_telemetry = {
                "call_count": initial.call_count,
                "total_latency_s": initial.total_latency_s,
                "provider_cost_usd": initial.provider_cost_usd,
            }

        def execute(run_llm: LLM, run_semantic: LLM | None) -> list[dict]:
            records = []
            for case in cases:
                token = current_case.set(case.case_id)
                try:
                    records.append(
                        run_c2_case(
                            case,
                            run_llm,
                            run_semantic,
                            prompt_text,
                            searcher,
                            embedding_provider,
                            top_k=top_k,
                            semantic_verification=semantic_verification,
                            repair_prompt=repair_prompt,
                            guardrails=guardrails_enabled,
                            style_hints=style_hints,
                            style_rules=style_rules,
                        )
                    )
                finally:
                    current_case.reset(token)
            return records

    else:

        def execute(run_llm: LLM, run_semantic: LLM | None) -> list[dict]:
            def one(case: Case) -> dict:
                token = current_case.set(case.case_id)
                try:
                    return run_case(case, run_llm, prompt.text, pipeline, semantic_verification)
                finally:
                    current_case.reset(token)

            with ThreadPoolExecutor(max_workers=int(cfg.get("concurrency", 1))) as pool:
                return list(pool.map(one, cases))

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = (
        out_root or REPO_ROOT / cfg.get("results_dir", "eval/results")
    ) / f"{stamp}-{cfg['name']}"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "name": cfg["name"],
        "split": cfg["split"],
        "pipeline": pipeline,
        "model": model.id,
        "prompt": f"{prompt.key}@{prompt.version}",
        "models_config_version": app_cfg.version,
        "checker_version": CHECKER_VERSION,
        "timestamp": stamp,
    }
    if pipeline == "c1":
        meta["semantic_verification"] = semantic_verification
    elif pipeline == "c2" and c2_prompt is not None:
        meta["prompt"] = f"{prompt.key}@{prompt.version}+{c2_prompt.key}@{c2_prompt.version}"
        meta["repair_loop"] = repair_enabled
        meta["guardrails"] = guardrails_enabled
        meta["memory_inject"] = bool(memory_cfg.get("inject", False)) if memory_cfg else False

    def build_summary(records: list[dict]) -> dict:
        summary = summarize(records, meta)
        if pipeline == "c2":
            query_cost = _measured_total(
                [record["embedding_query_provider_cost_usd"] for record in records]
            )
            index_cost = embedding_index_telemetry["provider_cost_usd"]
            summary.update(
                {
                    "semantic_model": app_cfg.model(c2_config.models.semantic).id,
                    "embedding_model": c2_config.embeddings.model,
                    "embedding_index_call_count": embedding_index_telemetry["call_count"],
                    "embedding_index_latency_s": embedding_index_telemetry["total_latency_s"],
                    "embedding_index_provider_cost_usd": index_cost,
                    "embedding_query_call_count": sum(
                        record["embedding_query_call_count"] for record in records
                    ),
                    "embedding_query_latency_s": round(
                        sum(record["embedding_query_latency_s"] for record in records), 3
                    ),
                    "embedding_query_provider_cost_usd": query_cost,
                    "embedding_provider_cost_usd": (
                        index_cost + query_cost
                        if index_cost is not None and query_cost is not None
                        else None
                    ),
                    "embedding_provider_cost_usd_per_case": (
                        (index_cost + query_cost) / len(records)
                        if index_cost is not None and query_cost is not None and records
                        else None
                    ),
                    "combined_provider_cost_usd_including_embeddings": (
                        summary["combined_provider_cost_usd"] + index_cost + query_cost
                        if summary["combined_provider_cost_usd"] is not None
                        and index_cost is not None
                        and query_cost is not None
                        else None
                    ),
                    "automatic_substitution": False,
                }
            )
        return summary

    trace_root = trace_dir or (out_root / "traces" if out_root else REPO_ROOT / "traces")
    writer = TraceWriter(f"{stamp}-{cfg['name']}", trace_root)
    all_runs: list[list[dict]] = []
    summaries: list[dict] = []
    for repeat in range(1, repeats + 1):
        traced_llm = TracingLLM(llm, writer, f"r{repeat}.extract")
        traced_semantic = (
            TracingLLM(semantic_llm, writer, f"r{repeat}.semantic") if semantic_llm else None
        )
        records = execute(traced_llm, traced_semantic)
        for record in records:
            writer.record(
                f"r{repeat}.case",
                case_id=record["case_id"],
                input_tokens=record.get("input_tokens", 0),
                output_tokens=record.get("output_tokens", 0),
                cost_usd=record.get("cost_usd", 0.0),
                latency_s=record.get("latency_s", 0.0),
                outcome="ok" if record["ok"] else "error",
                error="; ".join(record.get("errors", []))[:300] or None,
                repeat=repeat,
                drops=len(record.get("drops", [])),
            )
        for record in records:
            record["repeat"] = repeat
        all_runs.append(records)
        summaries.append(build_summary(records))
    if repeats == 1:
        records, summary = all_runs[0], summaries[0]
        for record in records:
            record.pop("repeat", None)
    else:
        records = [record for run in all_runs for record in run]
        summary = combine(summaries, all_runs)
        summary["trace_file"] = f"traces/{writer.path.name}"
    with (out_dir / "cases.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    md = to_markdown(summary, records)
    (out_dir / "summary.md").write_text(md)
    print(md)
    print(f"Results written to {out_dir}")
    return out_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the MedScribe eval harness.")
    parser.add_argument(
        "--config", required=True, help="eval config YAML, e.g. eval/configs/c0.yaml"
    )
    parser.add_argument(
        "--repeats", type=int, default=1, help="run the whole set N times; reports mean/std/pass^k"
    )
    args = parser.parse_args()
    from dotenv import load_dotenv

    load_dotenv()
    run_eval(args.config, repeats=args.repeats)


if __name__ == "__main__":
    main()
