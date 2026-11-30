"""Map parser output onto handover rows."""

from datetime import datetime

from app.models import (
    CATEGORY_LABELS,
    DETAIL_KNOWN,
    Ambiguity,
    Handover,
    Observation,
    UnclassifiedSegment,
    new_id,
)
from app.parser import ParseResult


def append_parse_result(handover: Handover, parsed: ParseResult, now: datetime) -> list[Observation]:
    created: list[Observation] = []
    next_position = _next_position(handover)
    for item in parsed.observations:
        row = Observation(
            id=new_id(),
            handover_id=handover.id,
            category=item.category,
            record_state=item.record_state,
            source_wording=item.source_wording,
            extracted_wording=item.source_wording,
            quantity_text=item.quantity_text,
            item_text=item.item_text,
            canonical_item=item.canonical_item,
            detail_status=DETAIL_KNOWN,
            attributes=dict(item.attributes),
            position=next_position,
            created_at=now,
            updated_at=now,
        )
        next_position += 1
        handover.observations.append(row)
        created.append(row)
        if item.ambiguous_quantity and item.quantity_text:
            handover.ambiguities.append(
                Ambiguity(
                    id=new_id(),
                    handover_id=handover.id,
                    kind="ambiguous_quantity",
                    category=item.category,
                    description=(
                        f'The {CATEGORY_LABELS[item.category].lower()} amount '
                        f'"{item.quantity_text}" was not a single amount.'
                    ),
                    status="unresolved",
                    observation_ids=[row.id],
                    created_at=now,
                )
            )
    for segment in parsed.unclassified:
        handover.unclassified_segments.append(
            UnclassifiedSegment(
                id=new_id(),
                handover_id=handover.id,
                position=next_position,
                source_wording=segment.source_wording,
                reason=segment.reason,
            )
        )
        next_position += 1
    return created


def _next_position(handover: Handover) -> int:
    positions = [item.position for item in handover.observations]
    positions.extend(item.position for item in handover.unclassified_segments)
    if not positions:
        return 0
    return max(positions) + 1
