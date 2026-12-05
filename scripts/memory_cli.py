"""List or delete a doctor's style preferences.

    uv run python scripts/memory_cli.py list DOCTOR_ID
    uv run python scripts/memory_cli.py delete DOCTOR_ID RULE_ID
    uv run python scripts/memory_cli.py delete-all DOCTOR_ID

The store file defaults to data/style_memory.json (override with --path).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from medscribe.memory.style import StyleMemory  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--path", default="data/style_memory.json")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").add_argument("doctor_id")
    d = sub.add_parser("delete")
    d.add_argument("doctor_id")
    d.add_argument("rule_id")
    sub.add_parser("delete-all").add_argument("doctor_id")
    args = parser.parse_args()
    memory = StyleMemory(args.path)
    if args.cmd == "list":
        print(json.dumps([r.to_dict() for r in memory.list(args.doctor_id)], indent=2))
    elif args.cmd == "delete":
        print("deleted" if memory.delete(args.doctor_id, args.rule_id) else "not found")
    else:
        print(f"deleted {memory.delete_all(args.doctor_id)} rule(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
