"""Print a run trace as a readable timeline.

uv run python scripts/show_trace.py traces/<run_id>.jsonl [--case dev-001]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from medscribe.observability import read_trace


def render(events: list[dict], case_id: str | None = None) -> str:
    rows = [e for e in events if case_id is None or e.get("case_id") == case_id]
    if not rows:
        return "no events"
    out = [f"run {rows[0]['run_id']}  ({len(rows)} events)"]
    total_cost = 0.0
    for e in rows:
        total_cost += e.get("cost_usd") or 0.0
        mark = "ok " if e["outcome"] == "ok" else "ERR"
        tokens = f"{e['input_tokens']}+{e['output_tokens']} tok"
        line = (
            f"{e['ts'][11:23]} {mark} {e.get('case_id') or '-':<10} {e['stage']:<26} "
            f"{e.get('model') or '':<22} {tokens:>14} {e['latency_s']:>7.2f}s "
            f"${e.get('cost_usd') or 0:.5f}"
        )
        if e.get("error"):
            line += f"  error: {e['error']}"
        extra = e.get("extra") or {}
        if extra:
            line += "  " + " ".join(f"{k}={v}" for k, v in extra.items())
        out.append(line)
    out.append(f"total cost ${total_cost:.5f}")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--case")
    args = parser.parse_args()
    print(render(read_trace(args.trace), args.case))
    return 0


if __name__ == "__main__":
    sys.exit(main())
