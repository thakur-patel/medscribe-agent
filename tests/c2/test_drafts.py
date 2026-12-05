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

    approved = repository.approve("draft-1", 1, "doctor-1", created["content_hash"], "Reviewed")
    assert approved["status"] == "approved"
    assert approved["version"] == 2
    assert approved["approved_by"] == "doctor-1"
    assert [event["action"] for event in repository.list_audit("draft-1")] == [
        "created",
        "approved",
    ]


def test_duplicate_approval_and_stale_version_are_rejected(repository):
    created = repository.create_draft("draft-2", {"prescription": {}})
    repository.approve("draft-2", 1, "doctor-1", created["content_hash"])

    with pytest.raises(ValueError, match="stale"):
        repository.approve("draft-2", 1, "doctor-2", created["content_hash"])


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
    approved = repository.approve("draft-3", 3, "doctor-1", edited["content_hash"])
    assert approved["status"] == "approved"


def test_approve_with_wrong_hash_is_rejected(repository):
    repository.create_draft("draft-h1", {"review_package": {"prescription": {"a": 1}}})
    with pytest.raises(ValueError, match="hash"):
        repository.approve("draft-h1", 1, "doctor-1", "0" * 64)
    with pytest.raises(ValueError, match="hash"):
        repository.approve("draft-h1", 1, "doctor-1", "")


def test_edit_after_approve_is_rejected(repository):
    created = repository.create_draft("draft-h2", {"review_package": {"prescription": {"a": 1}}})
    repository.approve("draft-h2", 1, "doctor-1", created["content_hash"])
    with pytest.raises(ValueError):
        repository.update_prescription("draft-h2", 2, "doctor-1", {"a": 2}, [])
    approved = repository.get_draft("draft-h2")
    assert approved["content_hash"] == created["content_hash"]  # content did not change


def test_hash_from_before_an_edit_is_stale_after_the_edit(repository):
    created = repository.create_draft("draft-h3", {"review_package": {"prescription": {"a": 1}}})
    old_hash = created["content_hash"]
    repository.return_for_edits("draft-h3", 1, "doctor-1", "fix")
    edited = repository.update_prescription("draft-h3", 2, "doctor-1", {"a": 2}, [])
    assert edited["content_hash"] != old_hash
    with pytest.raises(ValueError, match="hash"):
        repository.approve("draft-h3", 3, "doctor-1", old_hash)
    assert repository.approve("draft-h3", 3, "doctor-1", edited["content_hash"])["status"] == (
        "approved"
    )


def test_approval_records_the_hash_in_audit(repository):
    created = repository.create_draft("draft-h4", {"review_package": {"prescription": {}}})
    repository.approve("draft-h4", 1, "doctor-1", created["content_hash"])
    audit = repository.list_audit("draft-h4")
    assert audit[-1]["details"]["content_hash"] == created["content_hash"]
