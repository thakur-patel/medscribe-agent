"""LangGraph supervisor for the C2 draft-review workflow."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from medscribe.agents.c1_adapter import C1Adapter
from medscribe.agents.history_agent import PatientHistoryAgent
from medscribe.agents.medication_agent import MedicationCandidateAgent
from medscribe.agents.prescription_agent import PrescriptionAssemblyAgent
from medscribe.agents.repair_agent import RepairAgent, find_targets
from medscribe.agents.rules_agent import DeterministicRulesAgent
from medscribe.agents.state import C2State
from medscribe.guardrails.approval import content_hash
from medscribe.memory.short_term import condense_transcript
from medscribe.memory.style import apply_style
from medscribe.schemas import Prescription, Transcript


@dataclass(frozen=True)
class C2Services:
    c1: C1Adapter
    medication_agent: MedicationCandidateAgent
    rules_agent: DeterministicRulesAgent
    prescription_agent: PrescriptionAssemblyAgent
    patient_history_agent: PatientHistoryAgent | None = None
    repair_agent: RepairAgent | None = None  # None means the repair loop is off
    style_memory: Any | None = None  # None means memory is off
    condense_over_lines: int | None = None  # None means no short-term condensing


def create_c2_graph(services: C2Services, checkpointer: Any):
    """Build the graph with an explicit checkpointer; tests may inject MemorySaver."""
    if checkpointer is None:
        raise ValueError("C2 requires an explicit persistent checkpointer")

    def extract(state: C2State) -> dict:
        transcript = Transcript.model_validate(state["transcript"])
        model_view = transcript
        limit = services.condense_over_lines
        if limit is not None and len(transcript.lines) > limit:
            model_view = condense_transcript(transcript, keep_last=limit)
        result = services.c1.run(model_view)
        guard = getattr(result, "guardrail_report", None)
        extra = {"guardrail_report": guard} if guard is not None else {}
        return {
            **extra,
            "status": "extracted" if result.ok else "failed",
            "errors": list(result.errors),
            "prescription": result.prescription.model_dump() if result.prescription else None,
            "raw_prescription": (
                result.raw_prescription.model_dump() if result.raw_prescription else None
            ),
            "c1_result": result.summary(),
        }

    def find_medications(state: C2State) -> dict:
        prescription_data = state.get("prescription")
        prescription = Prescription.model_validate(prescription_data) if prescription_data else None
        candidates = services.medication_agent.run(prescription)
        return {"medication_candidates": candidates}

    def get_patient_history(state: C2State) -> dict:
        if services.patient_history_agent is None:
            return {"patient_record": None}
        return {"patient_record": services.patient_history_agent.run(state.get("patient_id"))}

    def validate_rules(state: C2State) -> dict:
        transcript = Transcript.model_validate(state["transcript"])
        prescription_data = state.get("prescription")
        prescription = Prescription.model_validate(prescription_data) if prescription_data else None
        return {
            "rule_findings": services.rules_agent.run(prescription, transcript),
        }

    def needs_repair(state: C2State) -> str:
        agent = services.repair_agent
        if agent is None or state.get("repair_done") or not state.get("prescription"):
            return "assemble"
        transcript = Transcript.model_validate(state["transcript"])
        prescription = Prescription.model_validate(state["prescription"])
        return "repair" if find_targets(prescription, transcript) else "assemble"

    def repair(state: C2State) -> dict:
        agent = services.repair_agent
        if agent is None:
            raise RuntimeError("repair node reached without a repair agent")
        transcript = Transcript.model_validate(state["transcript"])
        prescription = Prescription.model_validate(state["prescription"])
        outcome = agent.run(prescription, transcript)
        return {
            "prescription": outcome.prescription.model_dump() if outcome.prescription else None,
            "repair_done": True,
            "repair_report": outcome.to_dict(),
        }

    def assemble(state: C2State) -> dict:
        c1_result = state.get("c1_result", {})
        prescription_data = state.get("prescription")
        raw_data = state.get("raw_prescription")
        prescription = Prescription.model_validate(prescription_data) if prescription_data else None
        raw_prescription = Prescription.model_validate(raw_data) if raw_data else None
        if prescription is not None and services.style_memory is not None:
            # Style is applied by code after validation, never by the model.
            rules = services.style_memory.approved(state.get("doctor_id"))
            if rules:
                prescription = apply_style(prescription, rules)
        review_package = services.prescription_agent.run(
            prescription,
            raw_prescription,
            request_id=state["request_id"],
            patient_record=state.get("patient_record"),
            medication_candidates=state.get("medication_candidates", []),
            rule_findings=state.get("rule_findings", []),
            grounding_report=c1_result.get("grounding_report", []),
            validation_report=c1_result.get("validation_report", []),
        )
        if "repair_report" in state:
            review_package = {**review_package, "repair_report": state["repair_report"]}
        if "guardrail_report" in state:
            review_package = {**review_package, "guardrail_report": state["guardrail_report"]}
        return {"review_package": review_package, "status": "pending_review"}

    def approval_gate(state: C2State) -> dict:
        if not state.get("approval_required", True):
            return {}
        package = state.get("review_package") or {}
        expected_hash = content_hash(state["request_id"], package.get("prescription"))
        prompt = {
            "draft_id": state["request_id"],
            "status": "pending_review",
            "message": "A doctor must review and decide this draft.",
        }
        # The API route has already checked the doctor's token and the hash. The node checks
        # again against the graph's own copy of the draft (defence in depth). A refused decision
        # does not raise: a raised error is saved by the checkpointer and would block every later
        # resume. The node asks again instead, and the graph stays waiting.
        while True:
            decision = interrupt(prompt)
            if not isinstance(decision, dict):
                continue
            status = decision.get("status")
            if status not in ("approved", "rejected", "returned_for_edits"):
                continue
            if not decision.get("doctor"):
                continue
            if status == "approved" and decision.get("content_hash") != expected_hash:
                continue
            return {"approval_decision": decision, "status": status}

    workflow = StateGraph(C2State)
    workflow.add_node("extract", extract)
    workflow.add_node("get_patient_history", get_patient_history)
    workflow.add_node("find_medications", find_medications)
    workflow.add_node("validate_rules", validate_rules)
    workflow.add_node("repair", repair)
    workflow.add_node("assemble_review_package", assemble)
    workflow.add_node("doctor_approval_gate", approval_gate)
    workflow.add_edge(START, "extract")
    workflow.add_conditional_edges(
        "extract",
        lambda state: "continue" if state["status"] == "extracted" else "finish",
        {"continue": "get_patient_history", "finish": END},
    )
    workflow.add_edge("get_patient_history", "find_medications")
    workflow.add_edge("find_medications", "validate_rules")
    workflow.add_conditional_edges(
        "validate_rules",
        needs_repair,
        {"repair": "repair", "assemble": "assemble_review_package"},
    )
    workflow.add_edge("repair", "validate_rules")
    workflow.add_edge("assemble_review_package", "doctor_approval_gate")
    workflow.add_edge("doctor_approval_gate", END)
    return workflow.compile(checkpointer=checkpointer)
