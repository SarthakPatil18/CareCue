"""Turn stored rows into the public response shape."""

from app.models import CATEGORIES, CATEGORY_LABELS, Clarification, Handover
from app.services.summaries import render_facts


def present_handover(handover: Handover) -> dict:
    facts = render_facts(handover)
    pending = _pending(handover)
    speak_text = facts
    if pending is not None and handover.status == "draft":
        speak_text = f"{facts} Next question: {pending.prompt}"
    return {
        "id": handover.id,
        "care_recipient_id": handover.care_recipient_id,
        "caregiver_id": handover.caregiver_id,
        "care_recipient_name": handover.care_recipient.name,
        "caregiver_name": handover.caregiver.name,
        "status": handover.status,
        "original_transcript": handover.original_transcript,
        "revision": handover.revision,
        "created_at": handover.created_at,
        "updated_at": handover.updated_at,
        "confirmed_at": handover.confirmed_at,
        "observations": [_observation(item) for item in _observations(handover)],
        "categories": [_category(handover, category) for category in CATEGORIES],
        "unclassified": [
            {
                "id": item.id,
                "position": item.position,
                "source_wording": item.source_wording,
                "reason": item.reason,
            }
            for item in sorted(handover.unclassified_segments, key=lambda row: row.position)
        ],
        "ambiguities": [_ambiguity(item) for item in handover.ambiguities],
        "clarifications": [_clarification(item) for item in handover.clarifications],
        "corrections": [_correction(item) for item in handover.corrections],
        "pending_clarification": _clarification(pending) if pending is not None else None,
        "speak_text": speak_text,
    }


def present_summary(handover: Handover, can_confirm: bool, blockers: list[str]) -> dict:
    facts = render_facts(handover)
    body = present_handover(handover)
    return {
        "handover_id": handover.id,
        "revision": handover.revision,
        "status": handover.status,
        "summary_text": facts,
        "speak_text": facts,
        "categories": body["categories"],
        "unclassified": body["unclassified"],
        "unresolved_ambiguities": [
            item for item in body["ambiguities"] if item["status"] == "unresolved"
        ],
        "can_confirm": can_confirm,
        "confirm_blockers": blockers,
    }


def _pending(handover: Handover) -> Clarification | None:
    pending = [item for item in handover.clarifications if item.status == "pending"]
    if not pending:
        return None
    pending.sort(key=lambda item: item.created_at)
    return pending[0]


def _observations(handover: Handover):
    return sorted(handover.observations, key=lambda item: (item.position, item.created_at))


def _category(handover: Handover, category: str) -> dict:
    from app.services.summaries import _category_line

    observations = [item for item in _observations(handover) if item.category == category]
    state = _category_state(handover, category, observations)
    return {
        "category": category,
        "label": CATEGORY_LABELS[category],
        "state": state,
        "summary": _category_line(handover, category),
        "observations": [_observation(item) for item in observations],
    }


def _category_state(handover: Handover, category: str, observations) -> str:
    from app.models import DETAIL_UNKNOWN, RECORD_ABSENT, RECORD_RECORDED

    if not observations:
        unknown = any(
            item.kind == "missing_category" and item.category == category and item.status == "unknown"
            for item in handover.clarifications
        )
        return "unknown" if unknown else "not_recorded"
    if any(item.detail_status == DETAIL_UNKNOWN for item in observations):
        return "unknown"
    states = {item.record_state for item in observations}
    if states == {RECORD_RECORDED}:
        return "recorded"
    if states == {RECORD_ABSENT}:
        return "explicitly_did_not_happen"
    return "mixed"


def _observation(item) -> dict:
    return {
        "id": item.id,
        "category": item.category,
        "record_state": item.record_state,
        "source_wording": item.source_wording,
        "extracted_wording": item.extracted_wording,
        "quantity_text": item.quantity_text,
        "item_text": item.item_text,
        "canonical_item": item.canonical_item,
        "detail_status": item.detail_status,
        "attributes": item.attributes or {},
        "position": item.position,
    }


def _ambiguity(item) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "category": item.category,
        "description": item.description,
        "status": item.status,
        "observation_ids": list(item.observation_ids or []),
    }


def _clarification(item) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "category": item.category,
        "prompt": item.prompt,
        "speak_text": item.prompt,
        "status": item.status,
        "response_text": item.response_text,
    }


def _correction(item) -> dict:
    return {
        "id": item.id,
        "revision_before": item.revision_before,
        "revision_after": item.revision_after,
        "transcript": item.transcript,
        "summary": item.summary,
        "snapshot_before": item.snapshot_before,
        "snapshot_after": item.snapshot_after,
        "created_at": item.created_at,
    }
