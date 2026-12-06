"""An offline stand-in for the model that replays a golden answer. NOT a model result.

`OracleLLM` reads a case's expected prescription and answers every agent turn with the tool calls
a perfect agent would send: each gold value, citing the gold evidence lines, quoting the first
cited line in full. It makes no model call and costs nothing.

What it is for: it runs the real code path (tools, permission gate, validators, merge, C1
grounding, supervisor, replan) on all 48 dev cases, so plumbing bugs and the effect of the
checks show up without spending money. It says nothing about how well a real model does.

    uv run python -m medscribe.agents.team.oracle --pipeline agent_team \
        --out docs/evidence/agent-oracle
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from eval.cases import Case, load_cases
from medscribe.agents.medication_agent import MedicationCandidateAgent
from medscribe.agents.team.config import TeamConfig, load_team_config
from medscribe.agents.team.graph import TeamServices
from medscribe.agents.team.roles import ALL_SECTIONS, SECTIONS
from medscribe.agents.team.runner import (
    agent_summary,
    build_team_graph_for_eval,
    run_single_case,
    run_team_case,
)
from medscribe.agents.team.tools import parse_path
from medscribe.config import REPO_ROOT, load_config
from medscribe.llm import LLMResponse, Message

_ROLES = (
    ("You are the intake specialist", "intake_specialist"),
    ("You are the medication specialist", "medication_specialist"),
    ("You are the diagnosis and advice specialist", "diagnosis_advice_specialist"),
    ("You are the supervisor", "supervisor"),
    ("working as one agent with tools", "single_agent"),
)
_TARGET = re.compile(r"(medications\[\d+\]\.medicine_name) = '([^']*)'")


def _action(tool: str, **kw: Any) -> dict[str, Any]:
    base = dict.fromkeys(
        (
            "from_id",
            "to_id",
            "query",
            "name",
            "path",
            "value",
            "evidence_line_ids",
            "quote",
            "flag",
            "open_questions",
        )
    )
    base.update(kw, tool=tool)
    return base


class OracleLLM:
    def __init__(self, case: Case) -> None:
        self.case = case
        self.lines = case.transcript.by_id()
        self.calls = 0
        self.expected = {p: f for p, f in case.expected.iter_fields() if f.value is not None}

    def _role(self, text: str) -> str:
        for marker, role in _ROLES:
            if marker in text:
                return role
        return "single_agent"

    def _proposals(self, sections: tuple[str, ...]) -> list[dict[str, Any]]:
        rows = []
        for path, field in self.expected.items():
            parsed = parse_path(path)
            if parsed is None or parsed[0] not in sections:
                continue
            ids = [i for i in field.evidence if i in self.lines]
            if not ids:
                continue  # the gold cites nothing usable; a perfect agent cannot quote it
            rows.append(
                _action(
                    "propose_field",
                    path=path,
                    value=str(field.value),
                    evidence_line_ids=ids,
                    quote=self.lines[ids[0]].text,
                )
            )
        return rows

    def complete(self, messages: list[Message]) -> LLMResponse:
        self.calls += 1
        first = messages[0]["content"]
        role = self._role(first)
        if role == "supervisor":
            meds = [
                f.value
                for p, f in self.expected.items()
                if re.fullmatch(r"medications\[\d+\]\.medicine_name", p)
            ]
            return LLMResponse(
                json.dumps({"steps": [], "expected_medicines": [str(m) for m in meds]}),
                "oracle",
            )
        if len(messages) > 1:  # the first reply already proposed everything
            return LLMResponse(self._step([_action("finish", open_questions=[])]), "oracle")
        if "Targets:" in first:  # a replan step: re-propose the flagged medicine names
            actions = []
            for path in dict.fromkeys(p for p, _ in _TARGET.findall(first)):
                field = self.expected.get(path)
                if field is None:
                    continue
                ids = [i for i in field.evidence if i in self.lines]
                actions.append(
                    _action(
                        "propose_field",
                        path=path,
                        value=str(field.value),
                        evidence_line_ids=ids,
                        quote=self.lines[ids[0]].text,
                        flag="needs_doctor_check",
                    )
                )
            return LLMResponse(
                self._step([*actions, _action("finish", open_questions=[])]), "oracle"
            )
        sections = SECTIONS.get(role, ALL_SECTIONS)
        actions = self._proposals(sections)
        if role in {"medication_specialist", "single_agent"}:
            for path, field in self.expected.items():
                if re.fullmatch(r"medications\[\d+\]\.medicine_name", path):
                    actions.insert(0, _action("lookup_formulary", name=str(field.value)))
        if role in {"intake_specialist", "single_agent"}:
            actions.append(_action("get_patient_record"))
        actions.append(_action("finish", open_questions=[]))
        return LLMResponse(self._step(actions), "oracle")

    @staticmethod
    def _step(actions: list[dict[str, Any]]) -> str:
        return json.dumps({"thought": "replay of the gold answer", "actions": actions})


def run_oracle(
    pipeline: str, cases: list[Case], team: TeamConfig, *, replan: bool | None = None
) -> list[dict[str, Any]]:
    from medscribe.mcp_servers.formulary import HybridFormularySearch
    from medscribe.retrieval.hybrid import HybridRetriever, load_formulary

    app_cfg = load_config()
    searcher = HybridFormularySearch(
        HybridRetriever(
            load_formulary(),
            embedding_provider=None,
            lexical_weight=team.formulary.lexical_weight,
            vector_weight=team.formulary.vector_weight,
            top_k=team.formulary.top_k,
        )
    )
    prompts = {
        k: app_cfg.prompt(k).text
        for k in ("team_plan", "team_intake", "team_medication", "team_diagnosis_advice")
    }
    records = []
    for case in cases:
        llm = OracleLLM(case)
        if pipeline == "agent_single":
            records.append(
                run_single_case(
                    case, llm, app_cfg.prompt("agent_single").text, team, formulary=searcher
                )
            )
        else:
            services = TeamServices(
                llm=llm,
                prompts=prompts,
                config=team,
                medication_agent=MedicationCandidateAgent(searcher),
                formulary=searcher,
            )
            records.append(
                run_team_case(case, build_team_graph_for_eval(services, enable_replan=replan))
            )
    return records


def main() -> None:
    from eval.run import summarize

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pipeline", choices=["agent_single", "agent_team"], required=True)
    parser.add_argument("--no-replan", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = load_cases(REPO_ROOT / "eval/golden", "dev")
    team = load_team_config()
    records = run_oracle(args.pipeline, cases, team, replan=False if args.no_replan else None)
    meta = {
        "name": f"oracle_{args.pipeline}{'_noreplan' if args.no_replan else ''}",
        "split": "dev",
        "pipeline": args.pipeline,
        "model": "oracle (gold replay, no model call)",
        "note": "NOT a model result: plumbing check only",
    }
    summary = summarize(records, meta)
    summary["agent"] = agent_summary(records)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"summary_{meta['name']}.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (args.out / f"cases_{meta['name']}.jsonl").open("w") as fh:
        for r in records:
            fh.write(json.dumps({k: v for k, v in r.items() if k != "raw_prescription"}) + "\n")
    print(json.dumps({k: summary[k] for k in summary if k != "agent"}, indent=1))
    print(json.dumps(summary["agent"], indent=1))


if __name__ == "__main__":
    main()
