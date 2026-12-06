"""Wiring for `eval.run` when the pipeline is agent_single or agent_team."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from eval.cases import Case
from medscribe.agents.medication_agent import MedicationCandidateAgent
from medscribe.agents.team.config import TeamConfig, load_team_config
from medscribe.agents.team.graph import TeamServices
from medscribe.agents.team.runner import (
    build_team_graph_for_eval,
    run_single_case,
    run_team_case,
)
from medscribe.config import AppConfig
from medscribe.observability import current_case
from medscribe.retrieval.hybrid import HybridRetriever, load_formulary

AGENT_PIPELINES = ("agent_single", "agent_team")
TEAM_PROMPTS = ("team_plan", "team_intake", "team_medication", "team_diagnosis_advice")


def load_agent_settings(cfg: dict[str, Any]) -> TeamConfig:
    path = cfg.get("team_config")
    team = load_team_config(path) if path else load_team_config()
    if "replan" in cfg:
        team = team.model_copy(
            update={"features": team.features.model_copy(update={"replan": bool(cfg["replan"])})}
        )
    return team


def prompt_versions(app_cfg: AppConfig, pipeline: str) -> str:
    keys = ["agent_single"] if pipeline == "agent_single" else list(TEAM_PROMPTS)
    return "+".join(f"{app_cfg.prompt(k).key}@{app_cfg.prompt(k).version}" for k in keys)


def make_agent_execute(
    pipeline: str,
    cases: list[Case],
    cfg: dict[str, Any],
    app_cfg: AppConfig,
    team: TeamConfig,
    sink_getter: Callable[[], Any],
) -> Callable[[Any, Any], list[dict]]:
    from medscribe.mcp_servers.formulary import HybridFormularySearch

    retriever = HybridRetriever(
        load_formulary(),
        embedding_provider=None,
        lexical_weight=team.formulary.lexical_weight,
        vector_weight=team.formulary.vector_weight,
        top_k=team.formulary.top_k,
    )
    searcher = HybridFormularySearch(retriever)
    concurrency = int(cfg.get("concurrency", 1))

    def execute(run_llm: Any, run_semantic: Any) -> list[dict]:
        _ = run_semantic
        sink = sink_getter()
        if pipeline == "agent_single":
            prompt = app_cfg.prompt("agent_single").text

            def run_one(case: Case) -> dict:
                return run_single_case(case, run_llm, prompt, team, formulary=searcher, sink=sink)

        else:
            services = TeamServices(
                llm=run_llm,
                prompts={k: app_cfg.prompt(k).text for k in TEAM_PROMPTS},
                config=team,
                medication_agent=MedicationCandidateAgent(searcher, top_k=team.formulary.top_k),
                formulary=searcher,
                sink=sink,
            )
            graph = build_team_graph_for_eval(services)

            def run_one(case: Case) -> dict:
                return run_team_case(case, graph)

        def one(case: Case) -> dict:
            token = current_case.set(case.case_id)
            try:
                return run_one(case)
            finally:
                current_case.reset(token)

        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            return list(pool.map(one, cases))

    return execute
