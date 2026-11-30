"""Answer questions from one confirmed handover.

The caller must pass the latest confirmed handover for the selected care
recipient. This module does not query drafts or any other recipient.
"""

import re

from app.models import DETAIL_UNKNOWN, RECORD_ABSENT, RECORD_RECORDED, Handover

MEDICAL_RE = re.compile(
    r"\b(?:medicine|medication|dose|dosage|tablet|treatment|diagnose|diagnosis|prescribe|dawai|davai|dava|aushadh|ausadh)\b"
    r"|\bshould i\b|\bwhat should\b|\bkya (?:du|dun|karu|den)\b|औषध|दवाई|गोळी",
    re.IGNORECASE,
)
AUTHOR_RE = re.compile(
    r"\bwho\b.{0,32}\b(?:recorded|wrote|logged|submitted|handover|note)\b"
    r"|\bwhich caregiver\b|\brecorded by\b|\bkisne\b|\bkoni\b|किसने|कोणी",
    re.IGNORECASE,
)
RECORDED_AT_RE = re.compile(
    r"\bwhen was this recorded\b|\bwhat time was this\b|\bwhen was the handover\b"
    r"|\bwhat time was the handover\b|\bwhen was it recorded\b|\bkab record\b|\bkab likha\b"
    r"|\bkevha\b|केव्हा",
    re.IGNORECASE,
)
TOPIC_RES: list[tuple[str, re.Pattern[str]]] = [
    (
        "fluids",
        re.compile(
            r"\b(?:water|paani|paanee|pani|fluid|fluids|drink|drank|drinking|juice|milk|piya|pyalya|pyala|glass|glasses)\b|पानी|पाणी",
            re.IGNORECASE,
        ),
    ),
    (
        "meals",
        re.compile(
            r"\b(?:food|meal|meals|eat|ate|eaten|khana|khaana|khichdi|jevan|bhojan|nashta|breakfast|lunch|dinner|khayi|khalli)\b|खाना|जेवण",
            re.IGNORECASE,
        ),
    ),
    (
        "rest_sleep",
        re.compile(
            r"\b(?:sleep|slept|sleeping|neend|nind|zop|nidra|nap)\b|\brest(?:ed|ing)?\b|नींद|झोप",
            re.IGNORECASE,
        ),
    ),
    (
        "bathroom",
        re.compile(
            r"\b(?:bathroom|toilet|washroom|latrine|potty|urine|stool|susu|peshab)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "mobility",
        re.compile(
            r"\b(?:walk|walked|walking|mobility|support|wheelchair|madad)\b",
            re.IGNORECASE,
        ),
    ),
]
TOPIC_NAME = {
    "fluids": "water intake",
    "meals": "food intake",
    "rest_sleep": "sleep",
    "bathroom": "bathroom visits",
    "mobility": "mobility",
}
TREATMENT_SENTENCE = "SaathNote records observations and does not recommend treatment."
UNSUPPORTED_SENTENCE = (
    "SaathNote can answer from the confirmed handover about food, water, sleep, "
    "bathroom visits, mobility, who recorded it, and when it was recorded."
)


def answer_question(handover: Handover, question: str) -> dict:
    text = question.strip()
    topics = [name for name, pattern in TOPIC_RES if pattern.search(text)]
    if MEDICAL_RE.search(text):
        return _response(handover, TREATMENT_SENTENCE, [], "unsupported", "medical_advice")
    if AUTHOR_RE.search(text) and not topics:
        sentence = f"This handover was recorded by {handover.caregiver.name}."
        return _response(handover, sentence, [], "recorded", "author")
    if topics:
        return _answer_topics(handover, topics)
    if AUTHOR_RE.search(text):
        sentence = f"This handover was recorded by {handover.caregiver.name}."
        return _response(handover, sentence, [], "recorded", "author")
    if RECORDED_AT_RE.search(text):
        confirmed = handover.confirmed_at.isoformat() if handover.confirmed_at else "an unknown time"
        sentence = f"This handover was confirmed at {confirmed}."
        return _response(handover, sentence, [], "recorded", "recorded_at")
    return _response(handover, UNSUPPORTED_SENTENCE, [], "unsupported", None)


def _answer_topics(handover: Handover, topics: list[str]) -> dict:
    parts: list[str] = []
    observation_ids: list[str] = []
    statuses: list[str] = []
    for topic in topics:
        sentence, status, ids = _one_topic(handover, topic)
        parts.append(sentence)
        statuses.append(status)
        observation_ids.extend(ids)
    return _response(
        handover,
        " ".join(parts),
        observation_ids,
        _combine_status(statuses),
        ",".join(topics),
    )


def _one_topic(handover: Handover, category: str) -> tuple[str, str, list[str]]:
    name = TOPIC_NAME[category]
    observations = [item for item in handover.observations if item.category == category]
    observations.sort(key=lambda item: item.position)
    unknown_reply = any(
        item.kind == "missing_category" and item.category == category and item.status == "unknown"
        for item in handover.clarifications
    )
    if not observations and unknown_reply:
        return (
            f"The previous handover does not establish {name}. The attendant said this detail is unknown.",
            "unknown",
            [],
        )
    if not observations:
        return (f"The previous handover does not mention {name}.", "not_recorded", [])
    if any(item.detail_status == DETAIL_UNKNOWN for item in observations) or _conflicts(observations):
        quoted = "; ".join(f'"{item.source_wording}"' for item in observations)
        return (
            f"The latest confirmed handover leaves {name} unknown. It quotes {quoted} and does not choose a value.",
            "unknown",
            [item.id for item in observations],
        )
    if all(item.record_state == RECORD_ABSENT for item in observations):
        quoted = "; ".join(f'"{item.source_wording}"' for item in observations)
        return (
            f"The latest confirmed handover says this did not happen: {quoted}.",
            "explicitly_negative",
            [item.id for item in observations],
        )
    recorded = [item for item in observations if item.record_state == RECORD_RECORDED]
    bits = []
    for item in recorded:
        detail = [f'words "{item.source_wording}"']
        if item.quantity_text:
            detail.append(f"quantity {item.quantity_text}")
        if item.item_text:
            detail.append(f"item {item.item_text}")
        bits.append(", ".join(detail))
    sentence = (
        f"The latest confirmed handover records {name}: " + "; ".join(bits) + "."
    )
    return sentence, "recorded", [item.id for item in recorded]


def _conflicts(observations) -> bool:
    states = {item.record_state for item in observations}
    return RECORD_RECORDED in states and RECORD_ABSENT in states


def _combine_status(statuses: list[str]) -> str:
    if "unknown" in statuses:
        return "unknown"
    if "recorded" in statuses:
        return "recorded"
    if "explicitly_negative" in statuses:
        return "explicitly_negative"
    return "not_recorded"


def _response(handover: Handover, answer: str, observation_ids: list[str], status: str, category: str | None) -> dict:
    return {
        "answer_text": answer,
        "speak_text": answer,
        "handover_id": handover.id,
        "care_recipient_id": handover.care_recipient_id,
        "observation_ids": observation_ids,
        "information_status": status,
        "category": category,
    }
