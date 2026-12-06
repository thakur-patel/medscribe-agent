"""Viva demo: the doctor's decision controls the graph. Offline, no API key, no network.

    uv run python scripts/demo_approval.py

Shows, on the real demo app and its real LangGraph graph:
 1. the graph waits at the approval gate after a draft is made,
 2. an approval with a stale hash is refused (HTTP 409) and the graph keeps waiting,
 3. an edit changes the hash; approving with the old hash is refused again,
 4. approving with the current hash resumes the graph, and it ends `approved`,
 5. a second approval is refused and the graph is not resumed twice.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
os.environ["OPENROUTER_API_KEY"] = ""  # force the offline demo app

from fastapi.testclient import TestClient  # noqa: E402

from medscribe.api.demo import create_demo_app  # noqa: E402

HEADERS = {"Authorization": "Bearer demo"}


def make_draft(client: TestClient) -> dict:
    body = {
        "transcript": json.loads((REPO_ROOT / "tests/fixtures/transcript_fever.json").read_text())
    }
    draft = None
    with client.stream("POST", "/demo/stream", json=body) as resp:
        for line in resp.iter_lines():
            if line.startswith("data:"):
                event = json.loads(line[5:])
                if event.get("type") == "draft":
                    draft = event["draft"]
    assert draft is not None, "the demo app did not return a draft"
    return draft


def graph_line(client: TestClient, draft_id: str) -> str:
    w = client.get(f"/c2/drafts/{draft_id}/workflow", headers=HEADERS).json()
    decision = w["approval_decision"]
    who = f", decided by {decision['doctor']}" if decision else ""
    return f"graph status = {w['status']}, waiting at = {w['waiting_at']}{who}"


def main() -> int:
    client = TestClient(create_demo_app(static_dir=None))
    draft = make_draft(client)
    did = draft["id"]
    print("1. A draft is made. The graph stops at the approval gate")
    print(f"   draft hash (what the doctor sees): {draft['content_hash'][:16]}...")
    print(f"   {graph_line(client, did)}")

    print("2. Approval with a wrong hash")
    stale = client.post(
        f"/c2/drafts/{did}/approve",
        json={"expected_version": draft["version"], "expected_hash": "0" * 64},
        headers=HEADERS,
    )
    print(f"   approve with a wrong hash   -> HTTP {stale.status_code}")
    print(f"   {graph_line(client, did)}")

    print("3. The doctor returns the draft and edits it")
    returned = client.post(
        f"/c2/drafts/{did}/return",
        json={"expected_version": draft["version"], "comments": "trim advice"},
        headers=HEADERS,
    ).json()
    print(f"   after return: {graph_line(client, did)}")
    rx = draft["data"]["review_package"]["prescription"]
    rx["advice"] = rx["advice"][:-1] if rx["advice"] else []
    edited = client.post(
        f"/c2/drafts/{did}/edit",
        json={"expected_version": returned["version"], "prescription": rx},
        headers=HEADERS,
    ).json()
    print(f"   hash after the edit: {edited['content_hash'][:16]}... (different)")
    print(f"   after edit:   {graph_line(client, did)}")
    old = client.post(
        f"/c2/drafts/{did}/approve",
        json={"expected_version": edited["version"], "expected_hash": draft["content_hash"]},
        headers=HEADERS,
    )
    print(f"   approve with the OLD hash   -> HTTP {old.status_code}")
    print(f"   {graph_line(client, did)}")

    print("4. Approval with the current hash")
    ok = client.post(
        f"/c2/drafts/{did}/approve",
        json={"expected_version": edited["version"], "expected_hash": edited["content_hash"]},
        headers=HEADERS,
    )
    print(f"   approve with the new hash   -> HTTP {ok.status_code}")
    print(f"   {graph_line(client, did)}")

    print("5. A second approval")
    again = client.post(
        f"/c2/drafts/{did}/approve",
        json={"expected_version": ok.json()["version"], "expected_hash": edited["content_hash"]},
        headers=HEADERS,
    )
    print(f"   approve again               -> HTTP {again.status_code}")
    actions = [e["action"] for e in client.get(f"/c2/drafts/{did}/audit", headers=HEADERS).json()]
    print(f"   audit trail: {actions}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
