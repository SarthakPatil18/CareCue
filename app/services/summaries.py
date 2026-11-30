"""Confirmation summaries built only from the stored draft."""

from app.models import (
    CATEGORIES,
    CATEGORY_LABELS,
    DETAIL_UNKNOWN,
    RECORD_ABSENT,
    RECORD_RECORDED,
    STATUS_CONFIRMED,
    Handover,
)


def render_facts(handover: Handover) -> str:
    recipient = handover.care_recipient.name
    caregiver = handover.caregiver.name
    lines = [
        (
            f"Handover for {recipient}, recorded by {caregiver}. "
            f"Status {handover.status}, revision {handover.revision}."
        )
    ]
    for category in CATEGORIES:
        lines.append(_category_line(handover, category))
    if handover.unclassified_segments:
        quoted = "; ".join(f'"{item.source_wording}"' for item in _sorted_segments(handover))
        lines.append(f"Unclassified: {quoted}.")
    else:
        lines.append("Unclassified: none.")
    unresolved = [item for item in handover.ambiguities if item.status == "unresolved"]
    if unresolved:
        described = "; ".join(item.description for item in unresolved)
        lines.append(f"Unresolved ambiguities: {described}.")
    else:
        lines.append("Unresolved ambiguities: none.")
    return " ".join(lines)


def confirmation_gate(handover: Handover) -> tuple[bool, list[str]]:
    if handover.status == STATUS_CONFIRMED:
        return False, ["already_confirmed"]
    unresolved = [item for item in handover.ambiguities if item.status == "unresolved"]
    if unresolved:
        return False, ["unresolved_ambiguity"]
    return True, []


def _category_line(handover: Handover, category: str) -> str:
    label = CATEGORY_LABELS[category]
    observations = [item for item in handover.observations if item.category == category]
    observations.sort(key=lambda item: item.position)
    if not observations:
        unknown = any(
            item.kind == "missing_category" and item.category == category and item.status == "unknown"
            for item in handover.clarifications
        )
        if unknown:
            return f"{label}: unknown. The attendant said this was not known."
        return f"{label}: not recorded."
    bits: list[str] = []
    for item in observations:
        if item.detail_status == DETAIL_UNKNOWN:
            bits.append(f'unknown, original words "{item.source_wording}"')
            continue
        if item.record_state == RECORD_ABSENT:
            bits.append(f'explicitly did not happen, words "{item.source_wording}"')
            continue
        if item.record_state != RECORD_RECORDED:
            bits.append(f'words "{item.source_wording}"')
            continue
        extras: list[str] = []
        if item.quantity_text:
            extras.append(f"quantity {item.quantity_text}")
        if item.item_text:
            extras.append(f"item {item.item_text}")
        suffix = f" ({', '.join(extras)})" if extras else ""
        bits.append(f'recorded, words "{item.source_wording}"{suffix}')
    return f"{label}: " + "; ".join(bits) + "."


def _sorted_segments(handover: Handover):
    return sorted(handover.unclassified_segments, key=lambda item: item.position)
