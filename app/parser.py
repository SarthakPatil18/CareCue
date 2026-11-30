"""Deterministic handover parser.

This is a bounded vocabulary matcher, not a language model. Supported words and
the limitations are documented in docs/parser-limitations.md. Quantities are
copied as written. Nothing here converts a glass, bowl, or hour into another unit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

REASON_UNRECOGNISED = "unrecognised_wording"
REASON_CLINICAL = "clinical_language_not_interpreted"
REASON_CONDITIONAL = "conditional_not_recorded"
REASON_QUESTION = "question_not_recorded"
REASON_INSTRUCTION = "instruction_not_recorded"

FOOD_ITEMS: list[tuple[str, list[str]]] = [
    ("khichdi", ["khichdi", "khichadi", "khichri", "खिचड़ी", "खिचडी"]),
    ("dal", ["daal", "dal", "दाल"]),
    ("rice", ["rice", "bhat", "भात"]),
    ("roti", ["chapati", "roti", "चपाती", "रोटी"]),
    ("banana", ["banana", "kela", "केळी"]),
    ("upma", ["upma"]),
    ("lunch", ["lunch", "jevan", "जेवण"]),
    ("breakfast", ["breakfast", "nashta", "नाश्ता"]),
    ("dinner", ["dinner"]),
    ("food", ["food", "khana", "खाना"]),
]

FLUID_ITEMS: list[tuple[str, list[str]]] = [
    ("water", ["water", "paanee", "paani", "pani", "पाणी", "पानी"]),
    ("juice", ["juice"]),
    ("milk", ["milk", "doodh", "dudh", "दूध"]),
    ("tea", ["chai", "chaha", "tea", "चहा", "चाय"]),
    ("coffee", ["coffee"]),
    ("lassi", ["lassi"]),
]

MEAL_VERBS = [
    "eaten",
    "eating",
    "ate",
    "eat",
    "khaaya",
    "khaye",
    "khayi",
    "khaya",
    "khalle",
    "khalli",
    "khalla",
    "khala",
    "खाल्ली",
    "खाल्ले",
    "खाल्ला",
    "खायी",
    "खाई",
    "खाया",
]
COMPLETION_VERBS = ["finished", "finish", "completed", "complete", "had"]
DRINK_VERBS = [
    "drinking",
    "drunk",
    "drank",
    "drink",
    "sipped",
    "pyalya",
    "pyale",
    "pyali",
    "pyala",
    "piyaa",
    "pila",
    "pili",
    "piya",
    "प्यायली",
    "प्यायले",
    "प्यायला",
    "पिया",
]
REST_WORDS = [
    "sleeping",
    "slept",
    "sleep",
    "resting",
    "rested",
    "rest",
    "neend",
    "nind",
    "nidra",
    "zopali",
    "zopala",
    "soyi",
    "soya",
    "soye",
    "nap",
    "zop",
    "नींद",
    "झोपली",
    "झोपला",
    "झोप",
]
MOBILITY_WORDS = [
    "wheelchair",
    "walking",
    "walked",
    "walk",
    "support",
    "limped",
    "limp",
    "chalnyat",
    "chalte",
    "chalti",
    "madad",
    "jaate waqt",
    "jate waqt",
    "सपोर्ट",
    "मदत",
    "आधार",
    "जाते वक्त",
    "जाताना",
]
OTHER_WORDS = [
    "exhausted",
    "restless",
    "crying",
    "tired",
    "upset",
    "happy",
    "dizzy",
    "pain",
    "ache",
    "thakleli",
    "thaki",
    "thak",
    "थक",
]

QUANTITY_PATTERNS = [
    r"\bone or two glasses\b",
    r"\bone or two glass\b",
    r"\bek ya do glass(?:es)?\b",
    r"\bhalf an hour\b",
    r"\bhalf a bowl\b",
    r"\ba small bowl\b",
    r"\bsmall bowl\b",
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|a|an|half)\s+(?:small\s+|large\s+)?(?:glasses|glass|cups|cup|bowls|bowl|hours|hour|katori|vati)\b",
    r"\b(?:aadhi|aadha|adhi|adha|ardhi|ardha)\s+(?:katori|katora|vati|vat)\b",
    r"\b(?:ek|do|don)\s+(?:glass|glasses|katori|katora|vati|ghanta|ghante|tas)\b",
    r"आधी कटोरी",
    r"आधा कटोरा",
    r"अर्धी वाटी",
    r"एक या दो गिलास",
    r"एक गिलास",
    r"एक ग्लास",
    r"दो गिलास",
    r"दोन ग्लास",
    r"एक घंटा",
    r"एक तास",
]

AMBIGUOUS_RE = re.compile(
    r"\bone or two\b|\bek ya do\b|\bek athva don\b|\bek kinva don\b|एक या दो|एक अथवा दोन",
    re.IGNORECASE,
)
NEGATION_RE = re.compile(
    r"\b(?:did not|didn't|does not|doesn't|do not|don't|has not|hasn't|was not|wasn't|were not|weren't|without|never|not|no|nahin|naahi|nahi)\b|नहीं|नाही|नही",
    re.IGNORECASE,
)
NOT_ONLY_RE = re.compile(r"\bnot only\b", re.IGNORECASE)
CONDITIONAL_RE = re.compile(r"^\s*(?:if|agar|yadi|jar|अगर|जर)\b", re.IGNORECASE)
QUESTION_RE = re.compile(
    r"^(?:did|does|do|has|have|is|are|was|were|what|when|where|why|how|which|who|can|could|should|would|kya|kaay|kay)\b",
    re.IGNORECASE,
)
NEGATED_AUX_RE = re.compile(
    r"^(?:did|does|do|has|have|is|are|was|were)\s+not\b",
    re.IGNORECASE,
)
PLAN_RE = re.compile(
    r"\b(?:later|afterwards|afterward|will|going to|baad mein|baad me|nantar)\b|बाद में|नंतर",
    re.IGNORECASE,
)
LEADING_PLAN_RE = re.compile(r"^(?:tomorrow|tonight|later)\b", re.IGNORECASE)
IMPERATIVE_RE = re.compile(
    r"^(?:please\s+)?(?:give|offer|serve|feed|remind|do not|don't|never)\b",
    re.IGNORECASE,
)
VISIT_COUNT_RE = re.compile(
    r"\b(?:once|twice|thrice|(?:one|two|three|four)\s+times)\b",
    re.IGNORECASE,
)
CLINICAL_RE = re.compile(
    r"\b(?:tablet|tablets|medicine|medication|dose|dosage|dawai|davai|dava|goli|insulin|diagnosis|bp|sugar)\b|blood pressure|औषध|गोळी|दवाई|टेबलेट",
    re.IGNORECASE,
)
BATHROOM_VISIT_RE = re.compile(
    r"\b(?:used|use|visited|went|goes|going|gone|go)\b.{0,40}\b(?:bathroom|toilet|washroom|latrine)\b"
    r"|\b(?:bathroom|toilet|washroom)\b.{0,30}\b(?:gaya|gayi|gaye|gela|geli|gele|kiya|kela|keli)\b"
    r"|\b(?:urine|stool|motion|potty|pee|poop|latrine|susu|peshab|mutra|shauch|shauc)\b"
    r"|बाथरूम\s*(?:गई|गया|गेली|गेला|केला)|मूत्र|शौच|लघवी|पॉटी",
    re.IGNORECASE,
)
MOBILITY_DESTINATION_RE = re.compile(
    r"(?:support|help|madad|मदत|सपोर्ट|आधार).{0,48}(?:walk|walking|chalte|chal|जाते|जाताना|bathroom|toilet|बाथरूम)"
    r"|(?:walk|walking|chalte|chalnyat|जाते वक्त|जाताना).{0,40}(?:bathroom|toilet|बाथरूम)"
    r"|bathroom\s+jaate|बाथरूम\s+जाते",
    re.IGNORECASE,
)
TIME_PATTERNS = [
    ("afternoon", re.compile(r"\bafternoon\b", re.IGNORECASE)),
    ("morning", re.compile(r"\bmorning\b", re.IGNORECASE)),
    ("evening", re.compile(r"\bevening\b", re.IGNORECASE)),
    ("night", re.compile(r"\bnight\b", re.IGNORECASE)),
    ("dopahar", re.compile(r"\b(?:dopahar|dopehar|dophar)\b", re.IGNORECASE)),
    ("dupari", re.compile(r"\bdupari\b", re.IGNORECASE)),
    ("दोपहर", re.compile("दोपहर")),
    ("दुपारी", re.compile("दुपारी")),
    ("सकाळी", re.compile("सकाळी")),
    ("रात्री", re.compile("रात्री")),
    ("सुबह", re.compile("सुबह")),
]
SPLIT_RE = re.compile(
    r"(?:[.!?;।]+)|(?:\s*,\s*)|(?:\s+\b(?:and|but|aur|aani|ani|par|pan)\b\s+)|(?:\s*(?:और|आणि|पण|परंतु|लेकिन)\s+)",
    re.IGNORECASE,
)
LEADING_CONJUNCTION_RE = re.compile(
    r"^(?:and|but|aur|aani|ani|par|pan|और|आणि|पण|परंतु|लेकिन)\s+",
    re.IGNORECASE,
)
FILLER_RE = re.compile(
    r"^(?:she|he|they|her|him|asha tai|asha|tai|and|aur|the)$",
    re.IGNORECASE,
)

_QUANTITY_RES = [re.compile(pattern, re.IGNORECASE) for pattern in QUANTITY_PATTERNS]


def _alternation(words: list[str]) -> re.Pattern[str]:
    ordered = sorted(set(words), key=len, reverse=True)
    parts = []
    for word in ordered:
        if re.search(r"[A-Za-z]", word):
            parts.append(rf"\b{re.escape(word)}\b")
        else:
            parts.append(re.escape(word))
    return re.compile("|".join(parts), re.IGNORECASE)


MEAL_VERB_RE = _alternation(MEAL_VERBS)
COMPLETION_RE = _alternation(COMPLETION_VERBS)
DRINK_VERB_RE = _alternation(DRINK_VERBS)
REST_RE = _alternation(REST_WORDS)
MOBILITY_RE = _alternation(MOBILITY_WORDS)
OTHER_RE = _alternation(OTHER_WORDS)


@dataclass
class ParsedObservation:
    category: str
    record_state: str
    source_wording: str
    quantity_text: str | None
    item_text: str | None
    canonical_item: str | None
    attributes: dict
    ambiguous_quantity: bool = False
    position: int = 0


@dataclass
class ParsedSegment:
    source_wording: str
    reason: str
    position: int


@dataclass
class ParseResult:
    observations: list[ParsedObservation] = field(default_factory=list)
    unclassified: list[ParsedSegment] = field(default_factory=list)

    def to_public_dict(self) -> dict:
        return {
            "observations": [
                {
                    "category": item.category,
                    "record_state": item.record_state,
                    "source_wording": item.source_wording,
                    "quantity_text": item.quantity_text,
                    "item_text": item.item_text,
                    "canonical_item": item.canonical_item,
                    "attributes": item.attributes,
                    "ambiguous_quantity": item.ambiguous_quantity,
                    "position": item.position,
                }
                for item in self.observations
            ],
            "unclassified": [
                {
                    "source_wording": item.source_wording,
                    "reason": item.reason,
                    "position": item.position,
                }
                for item in self.unclassified
            ],
        }


def parse_transcript(transcript: str) -> ParseResult:
    result = ParseResult()
    position = 0
    for clause in split_clauses(transcript):
        observations, segment = classify_clause(clause)
        if observations:
            for observation in observations:
                observation.position = position
                position += 1
                result.observations.append(observation)
        if segment is not None:
            segment.position = position
            position += 1
            result.unclassified.append(segment)
    return result


def split_clauses(transcript: str) -> list[str]:
    pieces = SPLIT_RE.split(transcript)
    clauses: list[str] = []
    for piece in pieces:
        cleaned = LEADING_CONJUNCTION_RE.sub("", piece.strip(" \t\"'"))
        cleaned = cleaned.strip(" \t-")
        if not cleaned or FILLER_RE.match(cleaned):
            continue
        clauses.append(cleaned)
    return clauses


def _is_question(clause: str) -> bool:
    if NEGATED_AUX_RE.search(clause):
        return False
    return QUESTION_RE.search(clause) is not None


def classify_clause(
    clause: str,
) -> tuple[list[ParsedObservation], ParsedSegment | None]:
    if CONDITIONAL_RE.search(clause):
        return [], ParsedSegment(clause, REASON_CONDITIONAL, 0)
    if _is_question(clause):
        return [], ParsedSegment(clause, REASON_QUESTION, 0)
    if PLAN_RE.search(clause) or LEADING_PLAN_RE.search(clause) or IMPERATIVE_RE.search(clause):
        return [], ParsedSegment(clause, REASON_INSTRUCTION, 0)

    clinical = CLINICAL_RE.search(clause) is not None
    observations = _category_observations(clause)
    segment = None
    if clinical:
        segment = ParsedSegment(clause, REASON_CLINICAL, 0)
    elif not observations:
        if OTHER_RE.search(clause):
            observations = [
                _make_observation(clause, "other", _is_negative(clause), None, None)
            ]
        else:
            segment = ParsedSegment(clause, REASON_UNRECOGNISED, 0)
    return observations, segment


def _category_observations(clause: str) -> list[ParsedObservation]:
    negative = _is_negative(clause)
    food_surface, food_canonical = _find_items(clause, FOOD_ITEMS)
    fluid_surface, fluid_canonical = _find_items(clause, FLUID_ITEMS)
    quantity = find_quantity(clause)
    completion = COMPLETION_RE.search(clause) is not None
    meal_verb = MEAL_VERB_RE.search(clause) is not None or (completion and food_surface is not None)
    drink_verb = DRINK_VERB_RE.search(clause) is not None or (completion and fluid_surface is not None)
    rest = REST_RE.search(clause) is not None
    mobility = MOBILITY_RE.search(clause) is not None or MOBILITY_DESTINATION_RE.search(clause) is not None
    bathroom = BATHROOM_VISIT_RE.search(clause) is not None
    if bathroom and mobility and MOBILITY_DESTINATION_RE.search(clause) and not _explicit_toileting(clause):
        bathroom = False

    # A bare food or drink noun is not enough. A verb, or a noun plus an amount, is.
    meals = meal_verb or (food_surface is not None and quantity is not None)
    fluids = drink_verb or (fluid_surface is not None and quantity is not None)
    if meals and fluids:
        if not (meal_verb or food_surface):
            meals = False
        if not (drink_verb or fluid_surface):
            fluids = False

    found: list[ParsedObservation] = []
    if meals:
        found.append(_make_observation(clause, "meals", negative, quantity if food_surface or meal_verb else quantity, food_surface, food_canonical))
    if fluids:
        found.append(
            _make_observation(
                clause,
                "fluids",
                negative,
                quantity,
                fluid_surface,
                fluid_canonical,
            )
        )
    if rest:
        found.append(_make_observation(clause, "rest_sleep", negative, _rest_quantity(quantity), None, None))
    if bathroom:
        visit_count = VISIT_COUNT_RE.search(clause)
        found.append(
            _make_observation(
                clause,
                "bathroom",
                negative,
                None if negative or visit_count is None else visit_count.group(0),
                None,
                None,
            )
        )
    if mobility:
        found.append(_make_observation(clause, "mobility", negative, None, None, None))
    return found


def _explicit_toileting(clause: str) -> bool:
    """True when the clause records a toilet function, not only travel toward one."""
    return (
        re.search(
            r"\b(?:urine|stool|motion|potty|pee|poop|latrine|susu|peshab|mutra|shauch|shauc|used|visited)\b",
            clause,
            re.IGNORECASE,
        )
        is not None
        or re.search("मूत्र|शौच|लघवी|पॉटी", clause) is not None
    )


def _rest_quantity(quantity: str | None) -> str | None:
    if quantity is None:
        return None
    if re.search(r"hour|घंटा|तास|ghanta|tas", quantity, re.IGNORECASE):
        return quantity
    return None


def _make_observation(
    clause: str,
    category: str,
    negative: bool,
    quantity: str | None,
    item_text: str | None,
    canonical_item: str | None = None,
) -> ParsedObservation:
    attributes: dict = {}
    time_context = _time_context(clause)
    if time_context:
        attributes["time_context"] = time_context
    ambiguous = bool(quantity and AMBIGUOUS_RE.search(quantity)) or bool(AMBIGUOUS_RE.search(clause) and category in {"fluids", "meals"})
    if category not in {"fluids", "meals"}:
        ambiguous = False
    return ParsedObservation(
        category=category,
        record_state="explicitly_did_not_happen" if negative else "recorded",
        source_wording=clause,
        quantity_text=None if negative else quantity,
        item_text=item_text,
        canonical_item=canonical_item,
        attributes=attributes,
        ambiguous_quantity=ambiguous and not negative,
    )


def _is_negative(clause: str) -> bool:
    if NOT_ONLY_RE.search(clause):
        return False
    return NEGATION_RE.search(clause) is not None


def find_quantity(text: str) -> str | None:
    best: re.Match[str] | None = None
    for pattern in _QUANTITY_RES:
        match = pattern.search(text)
        if match and (best is None or len(match.group(0)) > len(best.group(0))):
            best = match
    if best is None:
        return None
    return best.group(0)


def _find_items(text: str, groups: list[tuple[str, list[str]]]) -> tuple[str | None, str | None]:
    found: list[tuple[int, str, str]] = []
    for canonical, forms in groups:
        for form in sorted(forms, key=len, reverse=True):
            match = re.search(re.escape(form), text, re.IGNORECASE)
            if match:
                found.append((match.start(), match.group(0), canonical))
                break
    if not found:
        return None, None
    found.sort(key=lambda item: item[0])
    surface = " ".join(item[1] for item in found)
    canonicals: list[str] = []
    for _, _, canonical in found:
        if canonical not in canonicals:
            canonicals.append(canonical)
    return surface, "+".join(canonicals)


def _time_context(text: str) -> str | None:
    for _label, pattern in TIME_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(0)
    return None


def canonical_item_of(text: str) -> str | None:
    """Map a short correction target such as 'water' or 'paani' to a canonical item."""
    _surface, canonical = _find_items(text, FOOD_ITEMS + FLUID_ITEMS)
    return canonical
