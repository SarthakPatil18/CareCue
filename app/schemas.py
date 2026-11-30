from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer


def iso_utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


class ErrorBody(BaseModel):
    code: str
    message: str
    speak_text: str
    details: dict = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorBody


class AssignedPatientOut(BaseModel):
    id: str
    name: str
    description: str


class AssignedCaregiverOut(BaseModel):
    id: str
    name: str
    shift_label: str


class CaregiverOut(BaseModel):
    id: str
    name: str
    shift_label: str
    languages: list[str]
    assigned_patients: list[AssignedPatientOut] = []


class CaregiverList(BaseModel):
    caregivers: list[CaregiverOut]
    speak_text: str


class CareRecipientOut(BaseModel):
    id: str
    name: str
    description: str
    assigned_caregivers: list[AssignedCaregiverOut] = []


class CareRecipientList(BaseModel):
    care_recipients: list[CareRecipientOut]
    speak_text: str


class ObservationOut(BaseModel):
    id: str
    category: str
    record_state: str
    source_wording: str
    extracted_wording: str
    quantity_text: str | None = None
    item_text: str | None = None
    canonical_item: str | None = None
    detail_status: str
    attributes: dict
    position: int


class CategoryOut(BaseModel):
    category: str
    label: str
    state: str
    summary: str
    observations: list[ObservationOut]


class UnclassifiedOut(BaseModel):
    id: str
    position: int
    source_wording: str
    reason: str


class AmbiguityOut(BaseModel):
    id: str
    kind: str
    category: str | None = None
    description: str
    status: str
    observation_ids: list[str]


class ClarificationOut(BaseModel):
    id: str
    kind: str
    category: str | None = None
    prompt: str
    speak_text: str
    status: str
    response_text: str | None = None


class CorrectionEventOut(BaseModel):
    id: str
    revision_before: int
    revision_after: int
    transcript: str
    summary: str
    snapshot_before: dict
    snapshot_after: dict
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        rendered = iso_utc(value)
        if rendered is None:
            raise ValueError("created_at is required")
        return rendered


class HandoverOut(BaseModel):
    id: str
    care_recipient_id: str
    caregiver_id: str
    care_recipient_name: str
    caregiver_name: str
    status: str
    original_transcript: str
    revision: int
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None = None

    @field_serializer("created_at", "updated_at", "confirmed_at")
    def serialize_timestamps(self, value: datetime | None) -> str | None:
        return iso_utc(value)
    observations: list[ObservationOut]
    categories: list[CategoryOut]
    unclassified: list[UnclassifiedOut]
    ambiguities: list[AmbiguityOut]
    clarifications: list[ClarificationOut]
    corrections: list[CorrectionEventOut]
    pending_clarification: ClarificationOut | None = None
    speak_text: str


class DraftRequest(BaseModel):
    caregiver_id: UUID
    care_recipient_id: UUID
    transcript: str = Field(max_length=20000)

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "caregiver_id": "22222222-2222-4222-8222-222222222222",
                    "care_recipient_id": "11111111-1111-4111-8111-111111111111",
                    "transcript": (
                        "She ate half a bowl of khichdi, drank one glass of water, "
                        "did not sleep in the afternoon, and needed support walking to the bathroom."
                    ),
                }
            ]
        }
    )


class CorrectionRequest(BaseModel):
    transcript: str = Field(max_length=20000)
    expected_revision: int = Field(ge=1)
    observation_id: UUID | None = None

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "transcript": "Change one glass to two glasses.",
                    "expected_revision": 1,
                }
            ]
        }
    )


class ClarificationRequest(BaseModel):
    response: str = Field(max_length=20000)
    expected_revision: int = Field(ge=1)
    clarification_id: UUID | None = None

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"response": "skip", "expected_revision": 1}]}
    )


class ConfirmRequest(BaseModel):
    revision: int = Field(ge=1)
    confirm: bool

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"revision": 1, "confirm": True}]}
    )


class SummaryOut(BaseModel):
    handover_id: str
    revision: int
    status: str
    summary_text: str
    speak_text: str
    categories: list[CategoryOut]
    unclassified: list[UnclassifiedOut]
    unresolved_ambiguities: list[AmbiguityOut]
    can_confirm: bool
    confirm_blockers: list[str]


class CorrectionResponse(BaseModel):
    applied: bool
    handover: HandoverOut
    speak_text: str


class UtteranceRequest(BaseModel):
    transcript: str = Field(max_length=20000)
    expected_revision: int = Field(ge=1)

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "transcript": "She ate lunch, drank one glass of water and slept for an hour.",
                    "expected_revision": 1,
                }
            ]
        }
    )


class UtteranceResponse(BaseModel):
    duplicate: bool
    handover: HandoverOut
    speak_text: str


class QuestionRequest(BaseModel):
    question: str = Field(max_length=20000)

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"question": "Did she sleep?"}]}
    )


class QuestionOut(BaseModel):
    answer_text: str
    speak_text: str
    handover_id: str
    care_recipient_id: str
    observation_ids: list[str]
    information_status: str
    category: str | None = None


class ResetOut(BaseModel):
    reset: bool
    care_recipients: int
    caregivers: int
    confirmed_handovers: int
    speak_text: str


class HealthOut(BaseModel):
    status: str
    database: str
    service: str
