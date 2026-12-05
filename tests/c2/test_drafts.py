from __future__ import annotations

import pytest

from medscribe.storage import DraftRepository


@pytest.fixture
def repository():
    repo = DraftRepository("sqlite:///:memory:")
    repo.create_schema()
    return repo


def test_draft_version_approval_and_audit_are_transactional(repository):
    created = repository.create_draft("draft-1", {"prescription": {"medications": []}})
    assert created["status"] == "pending_review"
    assert created["version"] == 1

    approved = repository.approve("draft-1", 1, "doctor-1", "Reviewed")
    assert approved["status"] == "approved"
    assert approved["version"] == 2
    assert approved["approved_by"] == "doctor-1"
    assert [event["action"] for event in repository.list_audit("draft-1")] == [
        "created",
        "approved",
    ]


def test_duplicate_approval_and_stale_version_are_rejected(repository):
    repository.create_draft("draft-2", {"prescription": {}})
    repository.approve("draft-2", 1, "doctor-1")

    with pytest.raises(ValueError, match="stale"):
        repository.approve("draft-2", 1, "doctor-2")


def test_returned_edits_must_be_revalidated_before_approval(repository):
    repository.create_draft("draft-3", {"prescription": {"medications": []}})
    returned = repository.return_for_edits("draft-3", 1, "doctor-1", "Check dose")
    assert returned["status"] == "returned_for_edits"

    with pytest.raises(ValueError, match="unsupported"):
        repository.update_prescription(
            "draft-3",
            2,
            "doctor-1",
            {"medications": []},
            [{"status": "unsupported", "field": "medications[0].dose"}],
        )

    edited = repository.update_prescription(
        "draft-3",
        2,
        "doctor-1",
        {"medications": []},
        [{"status": "supported", "field": "medications"}],
    )
    assert edited["version"] == 3
    assert edited["validated_version"] == 3
    assert edited["status"] == "pending_review"
    assert repository.approve("draft-3", 3, "doctor-1")["status"] == "approved"
