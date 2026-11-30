"""Draft, correction, clarification, and confirmation workflow."""

from __future__ import annotations

import logging
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.errors import AppError
from app.models import (
    CATEGORY_LABELS,
    DETAIL_KNOWN,
    DETAIL_UNKNOWN,
    MAX_MISSING_PROMPTS,
    PROMPT_CATEGORIES,
    STATUS_CONFIRMED,
    STATUS_DRAFT,
    Ambiguity,
    Caregiver,
    CaregiverAssignment,
    CareRecipient,
    Clarification,
    CorrectionEvent,
    Handover,
    Observation,
    new_id,
)
from app.parser import ParseResult, canonical_item_of, find_quantity, parse_transcript
from app.services.records import append_parse_result
from app.timeutil import utcnow

logger = logging.getLogger("saathnote")

LOAD = (
    selectinload(Handover.observations),
    selectinload(Handover.unclassified_segments),
    selectinload(Handover.ambiguities),
    selectinload(Handover.clarifications),
    selectinload(Handover.corrections),
    selectinload(Handover.caregiver),
    selectinload(Handover.care_recipient),
)

MISSING_PROMPTS = {
    "fluids": "The handover does not mention fluids for {name}. What did they drink? You can also say skip or don't know.",
    "meals": "The handover does not mention meals for {name}. What did they eat? You can also say skip or don't know.",
    "rest_sleep": "The handover does not mention rest or sleep for {name}. You can describe it, or say skip or don't know.",
    "bathroom": "The handover does not mention bathroom visits for {name}. You can describe them, or say skip or don't know.",
    "mobility": "The handover does not mention mobility for {name}. You can describe it, or say skip or don't know.",
}
CATEGORY_ALIASES = {
    "meal": "meals",
    "meals": "meals",
    "food": "meals",
    "eating": "meals",
    "fluid": "fluids",
    "fluids": "fluids",
    "drinking": "fluids",
    "sleep": "rest_sleep",
    "rest": "rest_sleep",
    "rest/sleep": "rest_sleep",
    "nap": "rest_sleep",
    "bathroom": "bathroom",
    "toilet": "bathroom",
    "washroom": "bathroom",
    "mobility": "mobility",
    "walking": "mobility",
    "walk": "mobility",
    "other": "other",
}
CHANGE_RE = re.compile(
    r"^\s*(?:please\s+)?(?:change|replace|update)\s+(.+?)\s+(?:to|with|into)\s+(.+?)\s*\.?\s*$",
    re.IGNORECASE,
)
REMOVE_RE = re.compile(
    r"^\s*(?:please\s+)?(?:remove|delete|drop|hatao)\s+(.+?)\s*\.?\s*$",
    re.IGNORECASE,
)
SKIP_REPLIES = {
    "skip",
    "skipped",
    "chhodo",
    "chodo",
    "chod do",
    "skip karo",
    "rehne do",
    "छोड़ो",
    "सोडा",
}
UNKNOWN_REPLIES = {
    "don't know",
    "dont know",
    "do not know",
    "unknown",
    "not sure",
    "not known",
    "nahi pata",
    "nahin pata",
    "nahi malum",
    "malum nahi",
    "mahit nahi",
    "maahit nahi",
    "pata nahi",
    "नहीं पता",
    "पता नहीं",
    "माहित नाही",
    "माहीत नाही",
}


def list_caregivers(db: Session) -> list[Caregiver]:
    return list(
        db.scalars(
            select(Caregiver)
            .options(
                selectinload(Caregiver.assignments).selectinload(CaregiverAssignment.care_recipient)
            )
            .order_by(Caregiver.name)
        )
    )


def list_recipients(db: Session) -> list[CareRecipient]:
    return list(
        db.scalars(
            select(CareRecipient)
            .options(
                selectinload(CareRecipient.assignments).selectinload(CaregiverAssignment.caregiver)
            )
            .order_by(CareRecipient.name)
        )
    )


def get_caregiver(db: Session, caregiver_id) -> Caregiver:
    caregiver = db.scalars(
        select(Caregiver)
        .where(Caregiver.id == str(caregiver_id))
        .options(selectinload(Caregiver.assignments).selectinload(CaregiverAssignment.care_recipient))
    ).first()
    if caregiver is None:
        raise AppError(
            404,
            "not_found",
            "No caregiver exists with that id.",
            speak_text="That caregiver was not found.",
            details={"resource": "caregiver"},
        )
    return caregiver


def get_recipient(db: Session, recipient_id) -> CareRecipient:
    recipient = db.scalars(
        select(CareRecipient)
        .where(CareRecipient.id == str(recipient_id))
        .options(selectinload(CareRecipient.assignments).selectinload(CaregiverAssignment.caregiver))
    ).first()
    if recipient is None:
        raise AppError(
            404,
            "not_found",
            "No care recipient exists with that id.",
            speak_text="That care recipient was not found.",
            details={"resource": "care_recipient"},
        )
    return recipient


def create_draft(db: Session, settings: Settings, caregiver_id, recipient_id, transcript: str) -> Handover:
    text = transcript.strip()
    if not text:
        raise AppError(
            422,
            "empty_transcript",
            "The transcript is empty.",
            speak_text="The transcript is empty. Please say the handover again.",
        )
    if len(text) > settings.max_transcript_chars:
        raise AppError(
            422,
            "input_too_long",
            f"The transcript is longer than {settings.max_transcript_chars} characters.",
            speak_text="That handover is too long. Please shorten it.",
        )
    caregiver = db.get(Caregiver, str(caregiver_id))
    recipient = db.get(CareRecipient, str(recipient_id))
    missing = []
    if caregiver is None:
        missing.append("caregiver")
    if recipient is None:
        missing.append("care_recipient")
    if missing:
        raise AppError(
            404,
            "not_found",
            "The caregiver or care recipient was not found.",
            speak_text="That caregiver or care recipient was not found.",
            details={"missing": missing},
        )
    parsed = parse_transcript(text)
    if not parsed.observations and not parsed.unclassified:
        raise AppError(
            422,
            "empty_transcript",
            "The transcript has no handover content.",
            speak_text="I could not find handover content in that transcript.",
        )
    now = utcnow()
    handover = Handover(
        id=new_id(),
        care_recipient_id=recipient.id,
        caregiver_id=caregiver.id,
        status=STATUS_DRAFT,
        original_transcript=text,
        revision=1,
        missing_prompts_issued=0,
        created_at=now,
        updated_at=now,
    )
    handover.caregiver = caregiver
    handover.care_recipient = recipient
    db.add(handover)
    append_parse_result(handover, parsed, now)
    _refresh_contradictions(db, handover, now)
    issue_next(handover, recipient.name, now)
    db.commit()
    logger.info(
        "draft_created handover_id=%s recipient_id=%s revision=%s transcript_chars=%s",
        handover.id,
        handover.care_recipient_id,
        handover.revision,
        len(text),
    )
    return handover


def append_utterance(
    db: Session,
    settings: Settings,
    handover_id,
    transcript: str,
    expected_revision: int,
) -> tuple[Handover, bool]:
    """Add one completed phrase to a draft without confirming it.

    A repeated phrase whose clauses are already stored is a no-op. The revision
    stays put, so a speech engine that emits the same final text twice does not
    create a second observation.
    """

    text = transcript.strip()
    if not text:
        raise AppError(
            422,
            "empty_transcript",
            "The transcript is empty.",
            speak_text="The transcript is empty. Please say the handover again.",
        )
    if len(text) > settings.max_transcript_chars:
        raise AppError(
            422,
            "input_too_long",
            f"The transcript is longer than {settings.max_transcript_chars} characters.",
            speak_text="That handover is too long. Please shorten it.",
        )
    handover = get_handover(db, handover_id)
    _ensure_editable(handover, expected_revision)
    parsed = parse_transcript(text)
    if not parsed.observations and not parsed.unclassified:
        raise AppError(
            422,
            "empty_transcript",
            "The transcript has no handover content.",
            speak_text="I could not find handover content in that transcript.",
        )
    known = {_normalize_wording(item.source_wording) for item in handover.observations}
    known.update(_normalize_wording(item.source_wording) for item in handover.unclassified_segments)
    fresh_observations = [
        item for item in parsed.observations if _normalize_wording(item.source_wording) not in known
    ]
    fresh_segments = [
        item for item in parsed.unclassified if _normalize_wording(item.source_wording) not in known
    ]
    if not fresh_observations and not fresh_segments:
        return handover, True
    now = utcnow()
    append_parse_result(
        handover,
        ParseResult(observations=fresh_observations, unclassified=fresh_segments),
        now,
    )
    handover.original_transcript = f"{handover.original_transcript} {text}".strip()
    handover.revision += 1
    handover.updated_at = now
    _refresh_contradictions(db, handover, now)
    present = {item.category for item in handover.observations}
    for clarification in handover.clarifications:
        if (
            clarification.status == "pending"
            and clarification.kind == "missing_category"
            and clarification.category in present
        ):
            clarification.status = "answered"
            clarification.response_text = "Covered by a later spoken phrase."
            clarification.resolved_at = now
    issue_next(handover, handover.care_recipient.name, now)
    db.commit()
    logger.info(
        "utterance_appended handover_id=%s revision=%s transcript_chars=%s",
        handover.id,
        handover.revision,
        len(text),
    )
    return handover, False


def discard_draft(db: Session, handover_id) -> None:
    handover = get_handover(db, handover_id)
    if handover.status != STATUS_DRAFT:
        raise AppError(
            409,
            "confirmed_immutable",
            "This handover is confirmed and can no longer be edited.",
            speak_text="This handover is already confirmed and cannot be discarded.",
        )
    db.delete(handover)
    db.commit()
    logger.info("draft_discarded handover_id=%s", handover_id)


def get_handover(db: Session, handover_id) -> Handover:
    handover = db.scalars(
        select(Handover).where(Handover.id == str(handover_id)).options(*LOAD)
    ).first()
    if handover is None:
        raise AppError(
            404,
            "not_found",
            "No handover exists with that id.",
            speak_text="That handover was not found.",
            details={"resource": "handover"},
        )
    return handover


def latest_confirmed(db: Session, recipient_id) -> Handover:
    recipient = db.get(CareRecipient, str(recipient_id))
    if recipient is None:
        raise AppError(
            404,
            "not_found",
            "No care recipient exists with that id.",
            speak_text="That care recipient was not found.",
            details={"resource": "care_recipient"},
        )
    handover = db.scalars(
        select(Handover)
        .where(
            Handover.care_recipient_id == recipient.id,
            Handover.status == STATUS_CONFIRMED,
        )
        .options(*LOAD)
        .order_by(Handover.confirmed_at.desc(), Handover.id.desc())
        .limit(1)
    ).first()
    if handover is None:
        raise AppError(
            404,
            "no_confirmed_handover",
            "There is no confirmed handover for this person yet.",
            speak_text="There is no confirmed handover for this person yet.",
        )
    return handover


def apply_correction(
    db: Session,
    settings: Settings,
    handover_id,
    transcript: str,
    expected_revision: int,
    observation_id=None,
) -> Handover:
    handover = get_handover(db, handover_id)
    _ensure_editable(handover, expected_revision)
    text = transcript.strip()
    if not text:
        raise AppError(
            422,
            "empty_transcript",
            "The correction is empty.",
            speak_text="The correction is empty.",
        )
    if len(text) > settings.max_correction_chars:
        raise AppError(
            422,
            "input_too_long",
            f"The correction is longer than {settings.max_correction_chars} characters.",
            speak_text="That correction is too long.",
        )
    now = utcnow()
    before = _snapshot(handover)
    revision_before = handover.revision
    change = CHANGE_RE.match(text)
    remove = REMOVE_RE.match(text)
    if change:
        source, target = change.group(1).strip(), change.group(2).strip().rstrip(".")
        _apply_phrase_change(handover, source, target, observation_id, now)
        event_summary = None
    elif remove:
        _apply_removal(db, handover, _clean_target(remove.group(1)), observation_id)
        event_summary = None
    else:
        parsed = parse_transcript(text)
        if not parsed.observations:
            raise AppError(
                422,
                "correction_not_understood",
                "Say change X to Y, remove an observation, or state the corrected fact.",
                speak_text="I could not apply that correction. Change one detail, remove it, or restate what happened.",
            )
        _apply_statement(db, handover, parsed, now)
        event_summary = None
    _refresh_contradictions(db, handover, now)
    _close_satisfied(handover, now)
    handover.revision = revision_before + 1
    handover.updated_at = now
    after = _snapshot(handover)
    handover.corrections.append(
        _event(handover, before, after, text, event_summary or _diff(before, after), revision_before, now)
    )
    issue_next(handover, handover.care_recipient.name, now)
    db.commit()
    logger.info(
        "correction_applied handover_id=%s revision=%s",
        handover.id,
        handover.revision,
    )
    return handover


def answer_clarification(
    db: Session,
    settings: Settings,
    handover_id,
    response: str,
    expected_revision: int,
    clarification_id=None,
) -> Handover:
    handover = get_handover(db, handover_id)
    _ensure_editable(handover, expected_revision)
    text = response.strip()
    if not text:
        raise AppError(
            422,
            "empty_transcript",
            "The clarification is empty.",
            speak_text="The clarification is empty.",
        )
    if len(text) > settings.max_clarification_chars:
        raise AppError(
            422,
            "input_too_long",
            f"The clarification is longer than {settings.max_clarification_chars} characters.",
            speak_text="That clarification is too long.",
        )
    pending = _pending(handover)
    if pending is None:
        raise AppError(
            409,
            "no_pending_clarification",
            "This handover has no question waiting for an answer.",
            speak_text="There is no question waiting for an answer.",
        )
    if clarification_id is not None and pending.id != str(clarification_id):
        raise AppError(
            409,
            "wrong_clarification",
            "That question is not the one waiting for an answer.",
            speak_text="That is not the question I am waiting on.",
        )
    kind = _classify_reply(text)
    now = utcnow()
    if pending.kind == "material_ambiguity" and kind == "skip":
        raise AppError(
            422,
            "material_detail_required",
            "This detail needs an answer or an explicit don't know. Skip is only for missing categories.",
            speak_text="This detail needs an answer, or say that you don't know.",
        )
    if kind == "skip":
        pending.status = "skipped"
        pending.response_text = text
        pending.resolved_at = now
        issue_next(handover, handover.care_recipient.name, now)
        db.commit()
        logger.info("clarification_skipped handover_id=%s revision=%s", handover.id, handover.revision)
        return handover

    before = _snapshot(handover)
    revision_before = handover.revision
    event_summary = "Updated the draft from a clarification."
    if pending.kind == "missing_category" and kind == "unknown":
        pending.status = "unknown"
        event_summary = f"Recorded that {pending.category} is unknown."
    elif pending.kind == "missing_category":
        parsed = parse_transcript(text)
        if not parsed.observations and not parsed.unclassified:
            raise AppError(
                422,
                "clarification_not_understood",
                "Say what happened, or say skip or don't know.",
                speak_text="I could not record that. Say what happened, or say skip or don't know.",
            )
        if parsed.observations:
            _apply_statement(db, handover, parsed, now)
        else:
            append_parse_result(handover, ParseResult(observations=[], unclassified=parsed.unclassified), now)
        pending.status = "answered"
        event_summary = "Added a clarification to the draft."
    else:
        ambiguity = _ambiguity_by_id(handover, pending.ambiguity_id)
        if kind == "unknown":
            _acknowledge_unknown(handover, ambiguity, now)
            pending.status = "unknown"
            event_summary = "Left an ambiguous detail unknown."
        else:
            _resolve_material(db, handover, ambiguity, text, now)
            pending.status = "answered"
            event_summary = "Resolved an ambiguous detail."
    pending.response_text = text
    pending.resolved_at = now
    _refresh_contradictions(db, handover, now)
    _close_satisfied(handover, now)
    handover.revision = revision_before + 1
    handover.updated_at = now
    after = _snapshot(handover)
    handover.corrections.append(_event(handover, before, after, text, event_summary, revision_before, now))
    issue_next(handover, handover.care_recipient.name, now)
    db.commit()
    logger.info("clarification_answered handover_id=%s revision=%s", handover.id, handover.revision)
    return handover


def confirm_handover(db: Session, handover_id, revision: int, confirm: bool) -> Handover:
    if not confirm:
        raise AppError(
            422,
            "confirmation_required",
            "Set confirm to true to save this revision.",
            speak_text="Confirm this revision before it is saved.",
        )
    handover = get_handover(db, handover_id)
    if handover.status == STATUS_CONFIRMED:
        if handover.revision == revision:
            logger.info("handover_confirm_repeated handover_id=%s revision=%s", handover.id, handover.revision)
            return handover
        raise AppError(
            409,
            "confirmed_immutable",
            "This handover is confirmed and can no longer be edited.",
            speak_text="This handover is already confirmed and cannot be changed.",
            details={"current_revision": handover.revision, "provided_revision": revision},
        )
    if handover.revision != revision:
        raise AppError(
            409,
            "revision_conflict",
            f"The handover is at revision {handover.revision}. Confirm that revision.",
            speak_text=f"This handover changed. Review revision {handover.revision} before confirming.",
            details={"current_revision": handover.revision, "provided_revision": revision},
        )
    unresolved = [item for item in handover.ambiguities if item.status == "unresolved"]
    if unresolved:
        raise AppError(
            409,
            "unresolved_ambiguity",
            "A detail is still ambiguous. Answer it or say that it is unknown before confirming.",
            speak_text="A detail is still unclear. Answer it, or say that you don't know.",
            details={
                "ambiguity_ids": [item.id for item in unresolved],
                "current_revision": handover.revision,
            },
        )
    now = utcnow()
    for item in handover.clarifications:
        if item.status == "pending" and item.kind == "missing_category":
            item.status = "unanswered"
            item.resolved_at = now
    handover.status = STATUS_CONFIRMED
    handover.confirmed_at = now
    handover.updated_at = now
    db.commit()
    logger.info("handover_confirmed handover_id=%s revision=%s", handover.id, handover.revision)
    return handover


def issue_next(handover: Handover, recipient_name: str, now: datetime) -> None:
    if any(item.status == "pending" for item in handover.clarifications):
        return
    unresolved = [item for item in handover.ambiguities if item.status == "unresolved"]
    unresolved.sort(key=lambda item: (0 if item.kind == "contradiction" else 1, item.created_at))
    asked = {item.ambiguity_id for item in handover.clarifications if item.ambiguity_id}
    for ambiguity in unresolved:
        if ambiguity.id in asked:
            continue
        handover.clarifications.append(
            Clarification(
                id=new_id(),
                handover_id=handover.id,
                kind="material_ambiguity",
                category=ambiguity.category,
                ambiguity_id=ambiguity.id,
                prompt=_material_prompt(ambiguity),
                status="pending",
                created_at=now,
            )
        )
        return
    if handover.missing_prompts_issued >= MAX_MISSING_PROMPTS:
        return
    present = {item.category for item in handover.observations}
    covered = {item.category for item in handover.clarifications if item.kind == "missing_category"}
    for category in PROMPT_CATEGORIES:
        if category in present or category in covered:
            continue
        handover.clarifications.append(
            Clarification(
                id=new_id(),
                handover_id=handover.id,
                kind="missing_category",
                category=category,
                prompt=MISSING_PROMPTS[category].format(name=recipient_name),
                status="pending",
                created_at=now,
            )
        )
        handover.missing_prompts_issued += 1
        return


def _apply_phrase_change(handover: Handover, source: str, target: str, observation_id, now: datetime) -> None:
    if not source or not target:
        raise AppError(
            422,
            "correction_not_understood",
            "Say which words to change and what they should become.",
            speak_text="Say which words to change and what they should become.",
        )
    matches = _matching(handover.observations, source, observation_id)
    if not matches:
        raise AppError(
            422,
            "target_not_found",
            "That wording does not match an observation on this draft.",
            speak_text="I could not find that wording in the draft.",
        )
    if len(matches) > 1:
        _raise_ambiguous(matches)
    row = matches[0]
    pattern = re.compile(re.escape(source), re.IGNORECASE)
    row.source_wording = pattern.sub(target, row.source_wording, count=1)
    if row.quantity_text and source.lower() in row.quantity_text.lower():
        row.quantity_text = pattern.sub(target, row.quantity_text, count=1)
    row.detail_status = DETAIL_KNOWN
    row.updated_at = now
    _settle_quantity_flag(handover, row, now)


def _apply_removal(db: Session, handover: Handover, target: str, observation_id) -> None:
    matches = _matching(handover.observations, target, observation_id)
    if not matches:
        raise AppError(
            422,
            "target_not_found",
            "That wording does not match an observation on this draft.",
            speak_text="I could not find that observation to remove.",
        )
    if len(matches) > 1:
        _raise_ambiguous(matches)
    _detach(db, handover, matches[0])


def _apply_statement(db: Session, handover: Handover, parsed: ParseResult, now: datetime) -> None:
    plans: list[tuple[str, Observation | None, object]] = []
    for item in parsed.observations:
        kind, target, candidates = _select(list(handover.observations), item)
        if kind == "ambiguous":
            _raise_ambiguous(candidates)
        plans.append((kind, target, item))
    seen: set[str] = set()
    for kind, target, item in plans:
        if kind == "update" and target is not None and target.id in seen:
            append_parse_result(handover, ParseResult(observations=[item]), now)
            continue
        if kind == "update" and target is not None:
            seen.add(target.id)
            _overwrite(target, item, now)
            _settle_quantity_flag(handover, target, now)
            if item.ambiguous_quantity:
                _ensure_quantity_ambiguity(handover, target, item.quantity_text, now)
        else:
            append_parse_result(handover, ParseResult(observations=[item]), now)
    if parsed.unclassified:
        append_parse_result(handover, ParseResult(unclassified=parsed.unclassified), now)


def _resolve_material(db: Session, handover: Handover, ambiguity: Ambiguity, text: str, now: datetime) -> None:
    parsed = parse_transcript(text)
    if parsed.observations:
        _apply_statement(db, handover, parsed, now)
        ambiguity.status = "resolved"
        ambiguity.resolved_at = now
        return
    reply = text.strip().rstrip(".")
    found = find_quantity(reply)
    if found and found.lower() == reply.lower():
        for row in _linked(handover, ambiguity):
            if row.quantity_text:
                row.source_wording = re.sub(
                    re.escape(row.quantity_text),
                    reply,
                    row.source_wording,
                    count=1,
                    flags=re.IGNORECASE,
                )
            row.quantity_text = reply
            row.detail_status = DETAIL_KNOWN
            row.updated_at = now
        ambiguity.status = "resolved"
        ambiguity.resolved_at = now
        return
    raise AppError(
        422,
        "clarification_not_understood",
        "Restate the fact, give the amount in the original words, or say don't know.",
        speak_text="Restate the fact, or say that you don't know. I will not choose a value.",
    )


def _acknowledge_unknown(handover: Handover, ambiguity: Ambiguity, now: datetime) -> None:
    for row in _linked(handover, ambiguity):
        row.detail_status = DETAIL_UNKNOWN
        row.updated_at = now
    ambiguity.status = "acknowledged_unknown"
    ambiguity.resolved_at = now


def _matching(rows: list[Observation], phrase: str, observation_id) -> list[Observation]:
    pool = list(rows)
    if observation_id is not None:
        pool = [row for row in rows if row.id == str(observation_id)]
        if not pool:
            raise AppError(
                422,
                "observation_not_found",
                "That observation is not on this handover.",
                speak_text="That observation is not on this handover.",
            )
    matches = [row for row in pool if _row_matches(row, phrase)]
    if observation_id is not None and not matches:
        raise AppError(
            422,
            "phrase_not_in_observation",
            "That wording is not in the selected observation.",
            speak_text="That wording is not in the selected observation.",
        )
    return matches


def _row_matches(row: Observation, phrase: str) -> bool:
    lowered = phrase.lower().strip()
    alias = CATEGORY_ALIASES.get(lowered)
    if alias:
        return row.category == alias
    canonical = canonical_item_of(phrase)
    if canonical and row.canonical_item and _items_overlap(row.canonical_item, canonical):
        return True
    haystacks = [row.source_wording or "", row.quantity_text or "", row.item_text or "", row.extracted_wording or ""]
    return any(lowered in value.lower() for value in haystacks)


def _select(rows: list[Observation], item) -> tuple[str, Observation | None, list[Observation]]:
    same = [row for row in rows if row.category == item.category]
    if item.canonical_item:
        matched = [row for row in same if _items_overlap(row.canonical_item, item.canonical_item)]
        if len(matched) > 1:
            return "ambiguous", None, matched
        if len(matched) == 1:
            return "update", matched[0], matched
        if same and all(row.canonical_item for row in same):
            return "add", None, []
    if len(same) > 1:
        return "ambiguous", None, same
    if len(same) == 1:
        return "update", same[0], same
    return "add", None, []


def _overwrite(row: Observation, item, now: datetime) -> None:
    row.record_state = item.record_state
    row.source_wording = item.source_wording
    row.quantity_text = item.quantity_text
    row.item_text = item.item_text
    row.canonical_item = item.canonical_item
    row.detail_status = DETAIL_KNOWN
    row.attributes = dict(item.attributes)
    row.updated_at = now


def _items_overlap(left: str | None, right: str | None) -> bool:
    if not left or not right:
        return False
    return bool(set(left.split("+")) & set(right.split("+")))


def _settle_quantity_flag(handover: Handover, row: Observation, now: datetime) -> None:
    if row.quantity_text and re.search(r"\bone or two\b|\bek ya do\b|एक या दो", row.quantity_text, re.IGNORECASE):
        return
    for ambiguity in handover.ambiguities:
        ids = ambiguity.observation_ids or []
        if ambiguity.kind == "ambiguous_quantity" and ambiguity.status == "unresolved" and row.id in ids:
            ambiguity.status = "resolved"
            ambiguity.resolved_at = now


def _ensure_quantity_ambiguity(handover: Handover, row: Observation, quantity: str | None, now: datetime) -> None:
    if not quantity:
        return
    for ambiguity in handover.ambiguities:
        ids = ambiguity.observation_ids or []
        if ambiguity.kind == "ambiguous_quantity" and ambiguity.status == "unresolved" and row.id in ids:
            return
    handover.ambiguities.append(
        Ambiguity(
            id=new_id(),
            handover_id=handover.id,
            kind="ambiguous_quantity",
            category=row.category,
            description=f'The {CATEGORY_LABELS[row.category].lower()} amount "{quantity}" was not a single amount.',
            status="unresolved",
            observation_ids=[row.id],
            created_at=now,
        )
    )


def _refresh_contradictions(db: Session, handover: Handover, now: datetime) -> None:
    for ambiguity in list(handover.ambiguities):
        if ambiguity.kind == "contradiction" and ambiguity.status == "unresolved":
            handover.ambiguities.remove(ambiguity)
            db.delete(ambiguity)
    groups: dict[tuple[str, str], list[Observation]] = {}
    for row in handover.observations:
        groups.setdefault((row.category, row.canonical_item or ""), []).append(row)
    for (category, _item), rows in groups.items():
        states = {row.record_state for row in rows}
        if "recorded" not in states or "explicitly_did_not_happen" not in states:
            continue
        if any(
            item.kind == "contradiction" and item.category == category and item.status == "acknowledged_unknown"
            for item in handover.ambiguities
        ):
            continue
        handover.ambiguities.append(
            Ambiguity(
                id=new_id(),
                handover_id=handover.id,
                kind="contradiction",
                category=category,
                description=(
                    f"The {CATEGORY_LABELS[category].lower()} notes disagree, and neither one was chosen."
                ),
                status="unresolved",
                observation_ids=[row.id for row in rows],
                created_at=now,
            )
        )


def _close_satisfied(handover: Handover, now: datetime) -> None:
    present = {item.category for item in handover.observations}
    for item in handover.clarifications:
        if item.status != "pending":
            continue
        if item.kind == "missing_category" and item.category in present:
            item.status = "answered"
            item.response_text = item.response_text or "Provided in a correction."
            item.resolved_at = now
        if item.kind == "material_ambiguity":
            ambiguity = next(
                (candidate for candidate in handover.ambiguities if candidate.id == item.ambiguity_id),
                None,
            )
            if ambiguity is None or ambiguity.status != "unresolved":
                item.status = "answered"
                item.resolved_at = now


def _detach(db: Session, handover: Handover, row: Observation) -> None:
    for ambiguity in list(handover.ambiguities):
        ids = [item for item in (ambiguity.observation_ids or []) if item != row.id]
        if ambiguity.observation_ids and not ids:
            handover.ambiguities.remove(ambiguity)
            db.delete(ambiguity)
        elif list(ambiguity.observation_ids or []) != ids:
            ambiguity.observation_ids = ids
    handover.observations.remove(row)
    db.delete(row)


def _linked(handover: Handover, ambiguity: Ambiguity) -> list[Observation]:
    ids = set(ambiguity.observation_ids or [])
    return [row for row in handover.observations if row.id in ids]


def _ambiguity_by_id(handover: Handover, ambiguity_id: str | None) -> Ambiguity:
    for item in handover.ambiguities:
        if item.id == ambiguity_id:
            return item
    raise AppError(
        409,
        "unresolved_ambiguity",
        "The clarification no longer matches an open detail.",
        speak_text="That question no longer matches an open detail.",
    )


def _pending(handover: Handover) -> Clarification | None:
    pending = [item for item in handover.clarifications if item.status == "pending"]
    if not pending:
        return None
    pending.sort(key=lambda item: item.created_at)
    return pending[0]


def _normalize_wording(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _ensure_editable(handover: Handover, expected_revision: int) -> None:
    if handover.status != STATUS_DRAFT:
        raise AppError(
            409,
            "confirmed_immutable",
            "This handover is confirmed and can no longer be edited.",
            speak_text="This handover is already confirmed and cannot be changed.",
        )
    if handover.revision != expected_revision:
        raise AppError(
            409,
            "revision_conflict",
            f"The handover is at revision {handover.revision}. Repeat the change against that revision.",
            speak_text=f"This handover changed. Review revision {handover.revision} and try again.",
            details={"current_revision": handover.revision, "provided_revision": expected_revision},
        )


def _raise_ambiguous(matches: list[Observation]) -> None:
    raise AppError(
        409,
        "ambiguous_correction",
        "That matches more than one observation. Choose one and repeat the correction.",
        speak_text="That matches more than one observation. Say which one should change.",
        details={
            "candidates": [
                {
                    "id": row.id,
                    "category": row.category,
                    "source_wording": row.source_wording,
                    "quantity_text": row.quantity_text,
                }
                for row in matches
            ]
        },
    )


def _classify_reply(text: str) -> str:
    norm = re.sub(r"[.!?।]+", "", text.lower()).strip()
    norm = re.sub(r"\s+", " ", norm)
    if norm in SKIP_REPLIES:
        return "skip"
    if norm in UNKNOWN_REPLIES or norm.startswith("don't know") or norm.startswith("dont know"):
        return "unknown"
    return "content"


def _clean_target(phrase: str) -> str:
    text = phrase.strip(" .\"'")
    text = re.sub(r"^(?:the|a|an)\s+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(?:observation|note|entry|record)$", "", text, flags=re.IGNORECASE)
    return text.strip()


def _material_prompt(ambiguity: Ambiguity) -> str:
    return (
        f"{ambiguity.description} Say the amount or fact to keep, or say don't know. "
        "Skipping is not enough for this detail."
    )


def _snapshot(handover: Handover) -> dict:
    return {
        "revision": handover.revision,
        "observations": [
            {
                "id": row.id,
                "category": row.category,
                "record_state": row.record_state,
                "source_wording": row.source_wording,
                "quantity_text": row.quantity_text,
                "item_text": row.item_text,
                "detail_status": row.detail_status,
            }
            for row in sorted(handover.observations, key=lambda item: item.position)
        ],
    }


def _diff(before: dict, after: dict) -> str:
    previous = {item["id"]: item for item in before["observations"]}
    current = {item["id"]: item for item in after["observations"]}
    notes: list[str] = []
    for row_id, row in current.items():
        if row_id not in previous:
            notes.append(f"Added {row['category']}.")
        elif row != previous[row_id]:
            notes.append(f"Updated {row['category']}.")
    for row_id, row in previous.items():
        if row_id not in current:
            notes.append(f"Removed {row['category']}.")
    if not notes:
        notes.append("Updated the draft.")
    return " ".join(notes)


def _event(handover, before, after, transcript, summary, revision_before, now) -> CorrectionEvent:
    return CorrectionEvent(
        id=new_id(),
        handover_id=handover.id,
        revision_before=revision_before,
        revision_after=handover.revision,
        transcript=transcript,
        summary=summary,
        snapshot_before=before,
        snapshot_after=after,
        created_at=now,
    )
