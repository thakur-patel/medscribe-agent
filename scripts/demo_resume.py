"""Stop-and-resume demo: kill the process mid-run, resume from the saved checkpoint.

    uv run python scripts/demo_resume.py

What it does (offline, no API key, SQLite checkpointer):
 1. Runs the workflow once without interruption and records the result (the reference).
 2. Starts the same workflow in a child process with a slow `validate_rules` step and
    kills the child with SIGKILL while that step runs.
 3. Starts a new child process that opens the same SQLite file, finds the thread, and resumes
    from the last checkpoint (after `find_medications`).
 4. Compares the resumed review package with the reference. They must be identical.
 5. Resumes the paused approval gate with a doctor decision, to show the approval step
    survives a restart too.

Child modes are internal: `--child start|resume`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

THREAD = "demo-resume-1"
TRANSCRIPT = REPO_ROOT / "tests" / "fixtures" / "transcript_fever.json"


def build_graph(db_path: str, slow_seconds: float = 0.0):
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    from medscribe.agents import (
        C1Adapter,
        C2Services,
        DeterministicRulesAgent,
        MedicationCandidateAgent,
        PrescriptionAssemblyAgent,
        create_c2_graph,
    )
    from medscribe.agents.history_agent import PatientHistoryAgent
    from medscribe.api.demo import LocalFormulary, LocalPatientRecords, _offline_llm
    from medscribe.config import load_config

    cfg = load_config()
    data = REPO_ROOT / "mcp_data"

    class SlowRules(DeterministicRulesAgent):
        def run(self, prescription, transcript):
            if slow_seconds:
                print("child: validate_rules started (slow on purpose)", flush=True)
                time.sleep(slow_seconds)
            return super().run(prescription, transcript)

    services = C2Services(
        c1=C1Adapter(
            _offline_llm(),
            cfg.prompt("c1_extract").text,
            semantic_verification=False,
        ),
        medication_agent=MedicationCandidateAgent(
            LocalFormulary(data / "synthetic_formulary.json")
        ),
        rules_agent=SlowRules(),
        prescription_agent=PrescriptionAssemblyAgent(),
        patient_history_agent=PatientHistoryAgent(
            LocalPatientRecords(data / "synthetic_patient_records.json")
        ),
    )
    connection = sqlite3.connect(db_path, check_same_thread=False)
    return create_c2_graph(services, SqliteSaver(connection))


def initial_state() -> dict:
    return {
        "request_id": THREAD,
        "transcript": json.loads(TRANSCRIPT.read_text()),
        "approval_required": True,
        "status": "started",
        "errors": [],
    }


def package_hash(state: dict) -> str:
    package = state["review_package"]
    blob = json.dumps(package, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def child(mode: str, db_path: str, slow: float) -> None:
    graph = build_graph(db_path, slow)
    config = {"configurable": {"thread_id": THREAD}}
    if mode == "start":
        # durability="sync" saves each checkpoint before the next step starts. The default
        # saves in the background, and a hard kill can lose the last steps.
        graph.invoke(initial_state(), config=config, durability="sync")
    elif mode == "resume":
        snapshot = graph.get_state(config)
        print(f"child: found thread, next step = {snapshot.next}", flush=True)
        graph.invoke(None, config=config, durability="sync")
        final = graph.get_state(config).values
        print(f"child: resumed, package hash = {package_hash(final)}", flush=True)
        print(f"child: now waiting at {graph.get_state(config).next}", flush=True)


def spawn(mode: str, db: str, slow: float) -> subprocess.Popen:
    cmd = [sys.executable, __file__, "--child", mode, "--db", db, "--slow", str(slow)]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, env=os.environ.copy())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--child", choices=["start", "resume"])
    parser.add_argument("--db")
    parser.add_argument("--slow", type=float, default=0.0)
    args = parser.parse_args()
    if args.child:
        child(args.child, args.db, args.slow)
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        ref_db = str(Path(tmp) / "reference.sqlite")
        run_db = str(Path(tmp) / "interrupted.sqlite")

        print("1. Reference run, no interruption")
        graph = build_graph(ref_db)
        config = {"configurable": {"thread_id": THREAD}}
        graph.invoke(initial_state(), config=config)
        reference = package_hash(graph.get_state(config).values)
        print(f"   reference package hash = {reference}")

        print("2. Start a run in a child process and kill it while validate_rules runs")
        proc = spawn("start", run_db, slow=30.0)
        assert proc.stdout is not None
        for line in proc.stdout:
            print("   " + line.strip())
            if "validate_rules started" in line:
                break
        proc.send_signal(signal.SIGKILL)
        proc.wait()
        print(f"   child killed (exit code {proc.returncode})")

        print("3. New process resumes from the saved checkpoint")
        resumed = spawn("resume", run_db, slow=0.0)
        out, _ = resumed.communicate(timeout=120)
        for line in out.strip().splitlines():
            print("   " + line)
        resumed_hash = next(
            (ln.split("= ")[1] for ln in out.splitlines() if "package hash" in ln), "none"
        )

        print("4. Compare")
        same = resumed_hash == reference
        print(f"   reference {reference}  resumed {resumed_hash}  identical: {same}")

        print("5. Resume the approval gate in a third process-like session")
        from langgraph.types import Command

        graph2 = build_graph(run_db)
        from medscribe.guardrails.approval import content_hash

        shown = graph2.get_state(config).values["review_package"]["prescription"]
        decision = {
            "status": "approved",
            "doctor": "demo",
            "content_hash": content_hash(THREAD, shown),  # the gate checks this against its copy
        }
        status = graph2.invoke(Command(resume=decision), config=config)["status"]
        print(f"   after the doctor decision, status = {status}")
        return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main())
