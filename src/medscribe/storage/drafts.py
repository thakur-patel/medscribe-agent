"""Transactional draft versioning, optimistic approval, and audit history."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Integer, String, create_engine, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

from medscribe.guardrails.approval import content_hash


class _Base(DeclarativeBase):
    pass


class _Draft(_Base):
    __tablename__ = "drafts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    validated_version: Mapped[int] = mapped_column(Integer, nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approval_comments: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class _DraftVersion(_Base):
    __tablename__ = "draft_versions"

    draft_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    actor: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class _AuditEvent(_Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    draft_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class _DoctorApproval(_Base):
    __tablename__ = "doctor_approvals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    draft_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    doctor_id: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    comments: Mapped[str | None] = mapped_column(String, nullable=True)
    draft_version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


@dataclass(frozen=True)
class DoctorPrincipal:
    subject: str
    roles: tuple[str, ...]


class DraftRepository:
    """SQLAlchemy repository; the caller owns database URL and schema lifecycle."""

    def __init__(self, database_url: str, *, engine: Engine | None = None):
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine = engine or create_engine(
            database_url,
            connect_args=connect_args,
            poolclass=StaticPool if database_url in {"sqlite://", "sqlite:///:memory:"} else None,
        )

    def create_schema(self) -> None:
        _Base.metadata.create_all(self.engine)

    def close(self) -> None:
        self.engine.dispose()

    def create_draft(self, draft_id: str, data: dict[str, Any]) -> dict[str, Any]:
        now = _now()
        with Session(self.engine) as session, session.begin():
            record = _Draft(
                id=draft_id,
                version=1,
                status="pending_review",
                data=data,
                validated_version=1,
                created_at=now,
                updated_at=now,
            )
            session.add(record)
            session.add(
                _DraftVersion(
                    draft_id=draft_id,
                    version=1,
                    snapshot=data,
                    actor="system",
                    action="created",
                    created_at=now,
                )
            )
            _audit(session, draft_id, "system", "created", 1, {}, now)
        return self.get_draft(draft_id)

    def get_draft(self, draft_id: str) -> dict[str, Any]:
        with Session(self.engine) as session:
            row = session.get(_Draft, draft_id)
            if row is None:
                raise KeyError(draft_id)
            return _draft_dict(row)

    def list_audit(self, draft_id: str) -> list[dict[str, Any]]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(_AuditEvent)
                .where(_AuditEvent.draft_id == draft_id)
                .order_by(_AuditEvent.created_at)
            )
            events = list(rows)
            if not events and session.get(_Draft, draft_id) is None:
                raise KeyError(draft_id)
            return [
                {
                    "id": event.id,
                    "draft_id": event.draft_id,
                    "actor": event.actor,
                    "action": event.action,
                    "version": event.version,
                    "details": event.details,
                    "created_at": event.created_at.isoformat(),
                }
                for event in events
            ]

    def record_event(
        self,
        draft_id: str,
        actor: str,
        action: str,
        version: int,
        details: dict[str, Any],
    ) -> None:
        """Append an audit row only. It never changes the draft, its status or its version."""
        with Session(self.engine) as session, session.begin():
            _audit(session, draft_id, actor, action, version, details, _now())

    def submit(self, draft_id: str, expected_version: int, doctor_id: str) -> dict[str, Any]:
        return self._transition(
            draft_id,
            expected_version,
            from_status=("pending_review",),
            to_status="pending_review",
            doctor_id=doctor_id,
            action="submitted",
            comments=None,
        )

    def approve(
        self,
        draft_id: str,
        expected_version: int,
        doctor_id: str,
        expected_hash: str,
        comments: str | None = None,
    ) -> dict[str, Any]:
        """Approve exactly the content the doctor saw. A changed draft has a different hash."""
        now = _now()
        with Session(self.engine) as session, session.begin():
            current = session.get(_Draft, draft_id)
            if current is None:
                raise ValueError(
                    "Draft is stale, missing, unvalidated, or no longer awaiting approval"
                )
            if not expected_hash or expected_hash != _hash_of(current):
                raise ValueError("Approval hash does not match the current draft content")
            row = session.execute(
                update(_Draft)
                .where(
                    _Draft.id == draft_id,
                    _Draft.version == expected_version,
                    _Draft.status.in_(("pending_review", "returned_for_edits")),
                    _Draft.validated_version == expected_version,
                )
                .values(
                    status="approved",
                    approved_by=doctor_id,
                    approval_comments=comments,
                    version=expected_version + 1,
                    updated_at=now,
                )
            )
            if row.rowcount != 1:
                raise ValueError(
                    "Draft is stale, missing, unvalidated, or no longer awaiting approval"
                )
            draft = session.get(_Draft, draft_id)
            assert draft is not None
            approved_data = dict(draft.data)
            review_package = dict(approved_data.get("review_package", {}))
            review_package.update(status="approved", version=expected_version + 1)
            approved_data["review_package"] = review_package
            draft.data = approved_data
            session.add(
                _DraftVersion(
                    draft_id=draft_id,
                    version=expected_version + 1,
                    snapshot=approved_data,
                    actor=doctor_id,
                    action="approved",
                    created_at=now,
                )
            )
            session.add(
                _DoctorApproval(
                    id=uuid.uuid4().hex,
                    draft_id=draft_id,
                    doctor_id=doctor_id,
                    decision="approved",
                    comments=comments,
                    draft_version=expected_version,
                    content_hash=expected_hash,
                    created_at=now,
                )
            )
            _audit(
                session,
                draft_id,
                doctor_id,
                "approved",
                expected_version + 1,
                {"comments": comments, "content_hash": expected_hash},
                now,
            )
        return self.get_draft(draft_id)

    def reject(
        self,
        draft_id: str,
        expected_version: int,
        doctor_id: str,
        comments: str | None = None,
    ) -> dict[str, Any]:
        return self._transition(
            draft_id,
            expected_version,
            from_status=("pending_review", "returned_for_edits"),
            to_status="rejected",
            doctor_id=doctor_id,
            action="rejected",
            comments=comments,
        )

    def return_for_edits(
        self,
        draft_id: str,
        expected_version: int,
        doctor_id: str,
        comments: str | None = None,
    ) -> dict[str, Any]:
        return self._transition(
            draft_id,
            expected_version,
            from_status=("pending_review",),
            to_status="returned_for_edits",
            doctor_id=doctor_id,
            action="returned_for_edits",
            comments=comments,
        )

    def update_prescription(
        self,
        draft_id: str,
        expected_version: int,
        doctor_id: str,
        prescription: dict[str, Any],
        validation_findings: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = _now()
        blockers = [
            finding for finding in validation_findings if finding.get("status") == "unsupported"
        ]
        if blockers:
            raise ValueError("Edited prescription contains unsupported values and cannot be saved")
        with Session(self.engine) as session, session.begin():
            record = session.get(_Draft, draft_id)
            if (
                record is None
                or record.version != expected_version
                or record.status != "returned_for_edits"
            ):
                raise ValueError("Draft is stale, missing, or not returned for editing")
            new_data = dict(record.data)
            new_data["prescription"] = prescription
            new_data["validation_findings"] = validation_findings
            new_version = expected_version + 1
            review_package = dict(new_data.get("review_package", {}))
            review_package.update(
                prescription=prescription,
                status="pending_review",
                version=new_version,
            )
            new_data["review_package"] = review_package
            record.data = new_data
            record.version = new_version
            record.status = "pending_review"
            record.validated_version = new_version
            record.updated_at = now
            session.add(
                _DraftVersion(
                    draft_id=draft_id,
                    version=new_version,
                    snapshot=new_data,
                    actor=doctor_id,
                    action="edited_and_revalidated",
                    created_at=now,
                )
            )
            _audit(
                session,
                draft_id,
                doctor_id,
                "edited_and_revalidated",
                new_version,
                {"validation_findings": validation_findings},
                now,
            )
        return self.get_draft(draft_id)

    def _transition(
        self,
        draft_id: str,
        expected_version: int,
        *,
        from_status: tuple[str, ...],
        to_status: str,
        doctor_id: str,
        action: str,
        comments: str | None,
    ) -> dict[str, Any]:
        now = _now()
        new_version = expected_version + 1
        with Session(self.engine) as session, session.begin():
            values: dict[str, Any] = {
                "status": to_status,
                "version": new_version,
                "updated_at": now,
            }
            if action == "submitted":
                values["validated_version"] = new_version
            result = session.execute(
                update(_Draft)
                .where(
                    _Draft.id == draft_id,
                    _Draft.version == expected_version,
                    _Draft.status.in_(from_status),
                )
                .values(**values)
            )
            if result.rowcount != 1:
                raise ValueError("Draft is stale, missing, or no longer in the required state")
            row = session.get(_Draft, draft_id)
            assert row is not None
            new_data = dict(row.data)
            review_package = dict(new_data.get("review_package", {}))
            review_package.update(status=to_status, version=new_version)
            new_data["review_package"] = review_package
            row.data = new_data
            session.add(
                _DraftVersion(
                    draft_id=draft_id,
                    version=new_version,
                    snapshot=new_data,
                    actor=doctor_id,
                    action=action,
                    created_at=now,
                )
            )
            if action == "rejected":
                session.add(
                    _DoctorApproval(
                        id=uuid.uuid4().hex,
                        draft_id=draft_id,
                        doctor_id=doctor_id,
                        decision=action,
                        comments=comments,
                        draft_version=expected_version,
                        created_at=now,
                    )
                )
            _audit(
                session,
                draft_id,
                doctor_id,
                action,
                new_version,
                {"comments": comments},
                now,
            )
        return self.get_draft(draft_id)


def _hash_of(row: _Draft) -> str:
    package = row.data.get("review_package", {})
    return content_hash(row.id, package.get("prescription"))


def _draft_dict(row: _Draft) -> dict[str, Any]:
    return {
        "content_hash": _hash_of(row),
        "id": row.id,
        "version": row.version,
        "status": row.status,
        "data": row.data,
        "validated_version": row.validated_version,
        "approved_by": row.approved_by,
        "approval_comments": row.approval_comments,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def _audit(
    session: Session,
    draft_id: str,
    actor: str,
    action: str,
    version: int,
    details: dict[str, Any],
    created_at: datetime,
) -> None:
    session.add(
        _AuditEvent(
            id=uuid.uuid4().hex,
            draft_id=draft_id,
            actor=actor,
            action=action,
            version=version,
            details=details,
            created_at=created_at,
        )
    )


def _now() -> datetime:
    return datetime.now(UTC)
