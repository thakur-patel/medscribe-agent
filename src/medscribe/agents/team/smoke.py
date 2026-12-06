"""Run a few dev cases through an agent pipeline with a real model and print what happened.

    uv run python -m medscribe.agents.team.smoke --pipeline agent_team --cases dev-001 dev-011
    uv run python -m medscribe.agents.team.smoke --pipeline agent_single --first 5

Writes the full records to the given --out file (default: none) and a trace file under /tmp.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from eval.cases import load_cases
from medscribe.agents.team.eval_support import load_agent_settings, make_agent_execute
from medscribe.config import REPO_ROOT, load_config
from medscribe.llm import OpenRouterLLM
from medscribe.observability import TraceWriter


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pipeline", choices=["agent_single", "agent_team"], required=True)
    parser.add_argument("--cases", nargs="*", default=[])
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--no-replan", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    load_dotenv()
    app_cfg = load_config()
    cases = load_cases(REPO_ROOT / "eval/golden", "dev")
    if args.cases:
        cases = [c for c in cases if c.case_id in set(args.cases)]
    elif args.first:
        cases = cases[: args.first]
    cfg = {"concurrency": 1}
    if args.no_replan:
        cfg["replan"] = False
    team = load_agent_settings(cfg)
    llm = OpenRouterLLM.from_config(app_cfg, team.model)
    trace_dir = Path(tempfile.mkdtemp(prefix="agent-smoke-"))
    writer = TraceWriter("smoke", trace_dir)
    execute = make_agent_execute(args.pipeline, cases, cfg, app_cfg, team, lambda: writer)
    records = execute(llm, None)
    total = 0.0
    for r in records:
        a = r["agent"]
        m = r["metrics"]
        total += r["cost_usd"]
        print(
            f"{r['case_id']}: ok={r['ok']} llm={a.get('llm_calls')} tools={a.get('tool_calls')} "
            f"acc={a.get('accepted')} rej={a.get('rejected')} dup={a.get('duplicate_calls')} "
            f"den={a.get('denied_calls')} ended={a.get('ended')} replans={a.get('replans')} "
            f"med={m['med_exact']}/{m['med_expected']} "
            f"fieldTP={m['field_tp']}/{m['field_expected']} "
            f"inv={m['raw_invented']} cost=${r['cost_usd']:.5f} t={r['latency_s']:.1f}s"
        )
    print(f"total cost ${total:.5f}; trace: {writer.path}")
    if args.out:
        args.out.write_text("\n".join(json.dumps(r) for r in records))


if __name__ == "__main__":
    main()
