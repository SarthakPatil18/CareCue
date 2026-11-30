"""Versioned HTTP API. Caregiver selection is not authentication."""

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config import Settings
from app.schemas import (
    CaregiverList,
    CareRecipientList,
    ClarificationRequest,
    ConfirmRequest,
    CorrectionRequest,
    CorrectionResponse,
    DraftRequest,
    HandoverOut,
    QuestionOut,
    QuestionRequest,
    ResetOut,
    SummaryOut,
)
from app.seed import reset_database
from app.services.present import present_handover, present_summary
from app.services.questions import answer_question
from app.services.summaries import confirmation_gate
from app.services.workflow import (
    answer_clarification,
    apply_correction,
    confirm_handover,
    create_draft,
    get_handover,
    latest_confirmed,
    list_caregivers,
    list_recipients,
)

logger = logging.getLogger("saathnote")
router = APIRouter(prefix="/api/v1")


def get_db(request: Request):
    session: Session = request.app.state.session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get("/caregivers", response_model=CaregiverList)
def caregivers(db: Session = Depends(get_db)):
    rows = list_caregivers(db)
    payload = [
        {
            "id": row.id,
            "name": row.name,
            "shift_label": row.shift_label,
            "languages": list(row.languages),
        }
        for row in rows
    ]
    names = ", ".join(item["name"] for item in payload) or "none"
    return {
        "caregivers": payload,
        "speak_text": f"{len(payload)} caregivers are available: {names}.",
    }


@router.get("/care-recipients", response_model=CareRecipientList)
def care_recipients(db: Session = Depends(get_db)):
    rows = list_recipients(db)
    payload = [
        {"id": row.id, "name": row.name, "description": row.description}
        for row in rows
    ]
    names = ", ".join(item["name"] for item in payload) or "none"
    return {
        "care_recipients": payload,
        "speak_text": f"{len(payload)} care recipients are available: {names}.",
    }


@router.post("/handovers/drafts", response_model=HandoverOut, status_code=201)
def create_handover_draft(
    body: DraftRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    handover = create_draft(
        db,
        settings,
        body.caregiver_id,
        body.care_recipient_id,
        body.transcript,
    )
    return present_handover(handover)


@router.get("/handovers/{handover_id}", response_model=HandoverOut)
def read_handover(handover_id: str, db: Session = Depends(get_db)):
    _require_uuid(handover_id, "handover")
    return present_handover(get_handover(db, handover_id))


@router.post("/handovers/{handover_id}/corrections", response_model=CorrectionResponse)
def correct_handover(
    handover_id: str,
    body: CorrectionRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _require_uuid(handover_id, "handover")
    handover = apply_correction(
        db,
        settings,
        handover_id,
        body.transcript,
        body.expected_revision,
        body.observation_id,
    )
    presented = present_handover(handover)
    return {"applied": True, "handover": presented, "speak_text": presented["speak_text"]}


@router.post("/handovers/{handover_id}/clarifications", response_model=HandoverOut)
def clarify_handover(
    handover_id: str,
    body: ClarificationRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _require_uuid(handover_id, "handover")
    handover = answer_clarification(
        db,
        settings,
        handover_id,
        body.response,
        body.expected_revision,
        body.clarification_id,
    )
    return present_handover(handover)


@router.get("/handovers/{handover_id}/summary", response_model=SummaryOut)
def handover_summary(handover_id: str, db: Session = Depends(get_db)):
    _require_uuid(handover_id, "handover")
    handover = get_handover(db, handover_id)
    can_confirm, blockers = confirmation_gate(handover)
    return present_summary(handover, can_confirm, blockers)


@router.post("/handovers/{handover_id}/confirm", response_model=HandoverOut)
def confirm(handover_id: str, body: ConfirmRequest, db: Session = Depends(get_db)):
    _require_uuid(handover_id, "handover")
    handover = confirm_handover(db, handover_id, body.revision, body.confirm)
    return present_handover(handover)


@router.get("/care-recipients/{recipient_id}/handovers/latest", response_model=HandoverOut)
def latest(recipient_id: str, db: Session = Depends(get_db)):
    _require_uuid(recipient_id, "care_recipient")
    return present_handover(latest_confirmed(db, recipient_id))


@router.post("/care-recipients/{recipient_id}/questions", response_model=QuestionOut)
def ask(recipient_id: str, body: QuestionRequest, request: Request, db: Session = Depends(get_db)):
    _require_uuid(recipient_id, "care_recipient")
    settings: Settings = request.app.state.settings
    question = body.question.strip()
    if not question:
        from app.errors import AppError

        raise AppError(
            422,
            "empty_transcript",
            "The question is empty.",
            speak_text="The question is empty.",
        )
    if len(question) > settings.max_question_chars:
        from app.errors import AppError

        raise AppError(
            422,
            "input_too_long",
            f"The question is longer than {settings.max_question_chars} characters.",
            speak_text="That question is too long.",
        )
    handover = latest_confirmed(db, recipient_id)
    result = answer_question(handover, question)
    logger.info(
        "question_answered recipient_id=%s handover_id=%s information_status=%s question_chars=%s",
        recipient_id,
        result["handover_id"],
        result["information_status"],
        len(question),
    )
    return result


@router.post("/demo/reset", response_model=ResetOut)
def demo_reset(request: Request, db: Session = Depends(get_db)):
    settings: Settings = request.app.state.settings
    if not settings.demo_reset_enabled:
        from app.errors import AppError

        raise AppError(
            403,
            "demo_reset_disabled",
            "Demo reset is disabled. Set SAATHNOTE_DEMO_RESET_ENABLED=true to allow it.",
            speak_text="Demo reset is turned off.",
        )
    result = reset_database(db)
    logger.info("demo_reset_completed")
    return result


def _require_uuid(value: str, resource: str) -> None:
    from uuid import UUID

    from app.errors import AppError

    try:
        UUID(value)
    except ValueError as exc:
        raise AppError(
            422,
            "validation_error",
            "The id is not a valid UUID.",
            speak_text="That id is not valid.",
            details={"resource": resource},
        ) from exc
