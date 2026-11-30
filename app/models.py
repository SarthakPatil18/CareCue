import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.timeutil import as_utc, utcnow

CATEGORIES = (
    "meals",
    "fluids",
    "rest_sleep",
    "bathroom",
    "mobility",
    "other",
)
CATEGORY_LABELS = {
    "meals": "Food / Meals",
    "fluids": "Fluids",
    "rest_sleep": "Rest / Sleep",
    "bathroom": "Bathroom",
    "mobility": "Mobility",
    "other": "Other observations",
}
PROMPT_CATEGORIES = ("fluids", "meals", "rest_sleep", "bathroom", "mobility")
MAX_MISSING_PROMPTS = 2

RECORD_RECORDED = "recorded"
RECORD_ABSENT = "explicitly_did_not_happen"
DETAIL_KNOWN = "known"
DETAIL_UNKNOWN = "unknown"

STATUS_DRAFT = "draft"
STATUS_CONFIRMED = "confirmed"


class UtcDateTime(TypeDecorator):
    """Store timezone-aware UTC instants as ISO 8601 strings."""

    impl = String(40)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise TypeError("expected a datetime")
        return as_utc(value).isoformat()

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, datetime):
            return as_utc(value)
        parsed = datetime.fromisoformat(value)
        return as_utc(parsed)


class Base(DeclarativeBase):
    pass


def new_id() -> str:
    return str(uuid.uuid4())


class AppMeta(Base):
    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(200), nullable=False)


class CareRecipient(Base):
    __tablename__ = "care_recipients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(400), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    handovers: Mapped[list["Handover"]] = relationship(
        back_populates="care_recipient",
        passive_deletes=True,
    )
    assignments: Mapped[list["CaregiverAssignment"]] = relationship(
        back_populates="care_recipient",
        passive_deletes=True,
    )


class Caregiver(Base):
    __tablename__ = "caregivers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    shift_label: Mapped[str] = mapped_column(String(80), nullable=False)
    languages: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    handovers: Mapped[list["Handover"]] = relationship(back_populates="caregiver")
    assignments: Mapped[list["CaregiverAssignment"]] = relationship(
        back_populates="caregiver",
        passive_deletes=True,
    )


class CaregiverAssignment(Base):
    """Which fictional caregivers are assigned to which fictional patients."""

    __tablename__ = "caregiver_assignments"

    caregiver_id: Mapped[str] = mapped_column(
        ForeignKey("caregivers.id", ondelete="CASCADE"), primary_key=True
    )
    care_recipient_id: Mapped[str] = mapped_column(
        ForeignKey("care_recipients.id", ondelete="CASCADE"), primary_key=True
    )

    caregiver: Mapped[Caregiver] = relationship(back_populates="assignments")
    care_recipient: Mapped[CareRecipient] = relationship(back_populates="assignments")


class Handover(Base):
    __tablename__ = "handovers"
    __table_args__ = (
        Index("ix_handover_recipient_status", "care_recipient_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    care_recipient_id: Mapped[str] = mapped_column(
        ForeignKey("care_recipients.id", ondelete="CASCADE"), nullable=False
    )
    caregiver_id: Mapped[str] = mapped_column(
        ForeignKey("caregivers.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=STATUS_DRAFT)
    original_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[int] = mapped_column(nullable=False, default=1)
    missing_prompts_issued: Mapped[int] = mapped_column(nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    care_recipient: Mapped[CareRecipient] = relationship(back_populates="handovers")
    caregiver: Mapped[Caregiver] = relationship(back_populates="handovers")
    observations: Mapped[list["Observation"]] = relationship(
        back_populates="handover",
        cascade="all, delete-orphan",
        order_by="Observation.position",
    )
    unclassified_segments: Mapped[list["UnclassifiedSegment"]] = relationship(
        back_populates="handover",
        cascade="all, delete-orphan",
        order_by="UnclassifiedSegment.position",
    )
    ambiguities: Mapped[list["Ambiguity"]] = relationship(
        back_populates="handover",
        cascade="all, delete-orphan",
    )
    clarifications: Mapped[list["Clarification"]] = relationship(
        back_populates="handover",
        cascade="all, delete-orphan",
        order_by="Clarification.created_at",
    )
    corrections: Mapped[list["CorrectionEvent"]] = relationship(
        back_populates="handover",
        cascade="all, delete-orphan",
        order_by="CorrectionEvent.created_at",
    )


class Observation(Base):
    __tablename__ = "observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    handover_id: Mapped[str] = mapped_column(
        ForeignKey("handovers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    record_state: Mapped[str] = mapped_column(String(40), nullable=False)
    source_wording: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_wording: Mapped[str] = mapped_column(Text, nullable=False)
    quantity_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    item_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    canonical_item: Mapped[str | None] = mapped_column(String(80), nullable=True)
    detail_status: Mapped[str] = mapped_column(String(20), nullable=False, default=DETAIL_KNOWN)
    attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    position: Mapped[int] = mapped_column(nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    handover: Mapped[Handover] = relationship(back_populates="observations")


class UnclassifiedSegment(Base):
    __tablename__ = "unclassified_segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    handover_id: Mapped[str] = mapped_column(
        ForeignKey("handovers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(nullable=False)
    source_wording: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)

    handover: Mapped[Handover] = relationship(back_populates="unclassified_segments")


class Ambiguity(Base):
    __tablename__ = "ambiguities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    handover_id: Mapped[str] = mapped_column(
        ForeignKey("handovers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="unresolved")
    observation_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    handover: Mapped[Handover] = relationship(back_populates="ambiguities")


class Clarification(Base):
    __tablename__ = "clarifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    handover_id: Mapped[str] = mapped_column(
        ForeignKey("handovers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ambiguity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    handover: Mapped[Handover] = relationship(back_populates="clarifications")


class CorrectionEvent(Base):
    __tablename__ = "correction_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    handover_id: Mapped[str] = mapped_column(
        ForeignKey("handovers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    revision_before: Mapped[int] = mapped_column(nullable=False)
    revision_after: Mapped[int] = mapped_column(nullable=False)
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_before: Mapped[dict] = mapped_column(JSON, nullable=False)
    snapshot_after: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    handover: Mapped[Handover] = relationship(back_populates="corrections")
