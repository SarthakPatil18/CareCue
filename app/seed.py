"""Idempotent fictional seed data.

Startup inserts the demo directory once. A later request, including one that
deleted a row, does not insert it again. POST /api/v1/demo/reset is the only
path that rebuilds the directory, and only when that route is enabled.
"""

from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    STATUS_CONFIRMED,
    AppMeta,
    Base,
    Caregiver,
    CareRecipient,
    Handover,
)
from app.parser import parse_transcript
from app.services.records import append_parse_result

SEED_MARKER = "initial_seed_completed"
ASHA_TAI_ID = "11111111-1111-4111-8111-111111111111"
MEENA_ID = "22222222-2222-4222-8222-222222222222"
IMRAN_ID = "33333333-3333-4333-8333-333333333333"
SEED_HANDOVER_ID = "44444444-4444-4444-8444-444444444444"

SEED_TRANSCRIPT = (
    "Asha tai ate a small bowl of dal rice, drank one glass of water, "
    "and rested for one hour in the afternoon."
)
SEEDED_AT = datetime(2020, 1, 15, 8, 0, tzinfo=timezone.utc)
CONFIRMED_AT = datetime(2020, 1, 15, 8, 30, tzinfo=timezone.utc)


def seed_if_needed(db: Session) -> None:
    marker = db.get(AppMeta, SEED_MARKER)
    if marker is not None:
        return
    _insert_seed(db)
    db.add(AppMeta(key=SEED_MARKER, value="1"))
    db.commit()


def reset_database(db: Session) -> dict:
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(delete(table))
    db.commit()
    seed_if_needed(db)
    return {
        "reset": True,
        "care_recipients": db.scalar(select(func.count()).select_from(CareRecipient)) or 0,
        "caregivers": db.scalar(select(func.count()).select_from(Caregiver)) or 0,
        "confirmed_handovers": db.scalar(
            select(func.count()).select_from(Handover).where(Handover.status == STATUS_CONFIRMED)
        )
        or 0,
        "speak_text": "Demo data has been reset.",
    }


def _insert_seed(db: Session) -> None:
    parsed = parse_transcript(SEED_TRANSCRIPT)
    categories = {item.category for item in parsed.observations}
    expected = {"meals", "fluids", "rest_sleep"}
    if categories != expected:
        raise RuntimeError(f"Seed parse categories were {sorted(categories)}")
    for item in parsed.observations:
        if item.record_state != "recorded":
            raise RuntimeError(f"Seed observation {item.category} was not recorded")
        if item.quantity_text and "ml" in item.quantity_text.lower():
            raise RuntimeError("Seed quantity was converted")

    recipient = CareRecipient(
        id=ASHA_TAI_ID,
        name="Asha tai",
        description="Fictional care recipient for the SaathNote demo. Not a real person.",
        created_at=SEEDED_AT,
    )
    meena = Caregiver(
        id=MEENA_ID,
        name="Meena Deshmukh",
        shift_label="Day shift",
        languages=["en", "hi", "mr"],
        created_at=SEEDED_AT,
    )
    imran = Caregiver(
        id=IMRAN_ID,
        name="Imran Shaikh",
        shift_label="Evening shift",
        languages=["hi", "mr"],
        created_at=SEEDED_AT,
    )
    handover = Handover(
        id=SEED_HANDOVER_ID,
        care_recipient_id=recipient.id,
        caregiver_id=meena.id,
        status=STATUS_CONFIRMED,
        original_transcript=SEED_TRANSCRIPT,
        revision=1,
        missing_prompts_issued=0,
        created_at=SEEDED_AT,
        updated_at=CONFIRMED_AT,
        confirmed_at=CONFIRMED_AT,
    )
    handover.care_recipient = recipient
    handover.caregiver = meena
    db.add(recipient)
    db.add(meena)
    db.add(imran)
    db.add(handover)
    append_parse_result(handover, parsed, SEEDED_AT)
