import re
from pathlib import Path

from app.parser import parse_transcript

ENGLISH = (
    "She ate half a bowl of khichdi, drank one glass of water, "
    "did not sleep in the afternoon, and needed support walking to the bathroom."
)
HINDI = (
    "Asha tai ne aadhi katori khichdi khayi, paani ek glass piya, "
    "dopahar ko neend nahi hui, aur bathroom jaate waqt support laga."
)
MARATHI = "Asha tai ni ardhi vati khichdi khalli, ek glass pani pyalya, dupari zop nahi zali."
HINDI_DEVANAGARI = (
    "आशा ताई ने आधी कटोरी खिचड़ी खाई, पानी एक गिलास पिया, "
    "दोपहर को नींद नहीं हुई, और बाथरूम जाते वक्त सपोर्ट लगा।"
)
MARATHI_DEVANAGARI = (
    "आशा ताईंनी अर्धी वाटी खिचडी खाल्ली, एक ग्लास पाणी प्यायला, दुपारी झोप नाही झाली."
)


def _by_category(result):
    grouped: dict[str, list] = {}
    for item in result.observations:
        grouped.setdefault(item.category, []).append(item)
    return grouped


def test_english_fixture_keeps_units_and_does_not_invent_a_bathroom_visit():
    result = parse_transcript(ENGLISH)
    grouped = _by_category(result)
    assert set(grouped) == {"meals", "fluids", "rest_sleep", "mobility"}
    assert grouped["meals"][0].quantity_text == "half a bowl"
    assert grouped["meals"][0].record_state == "recorded"
    assert "khichdi" in (grouped["meals"][0].item_text or "")
    assert grouped["fluids"][0].quantity_text == "one glass"
    assert grouped["fluids"][0].canonical_item == "water"
    assert grouped["rest_sleep"][0].record_state == "explicitly_did_not_happen"
    assert grouped["mobility"][0].record_state == "recorded"
    assert "bathroom" not in {item.category for item in result.observations}
    blob = repr(result.to_public_dict()).lower()
    assert "ml" not in blob
    assert "millilit" not in blob


def test_romanised_hindi_and_marathi_fixtures():
    hindi = _by_category(parse_transcript(HINDI))
    marathi = _by_category(parse_transcript(MARATHI))
    assert set(hindi) == {"meals", "fluids", "rest_sleep", "mobility"}
    assert hindi["meals"][0].quantity_text == "aadhi katori"
    assert hindi["fluids"][0].quantity_text == "ek glass"
    assert hindi["fluids"][0].canonical_item == "water"
    assert hindi["rest_sleep"][0].record_state == "explicitly_did_not_happen"
    assert "bathroom" not in hindi
    assert set(marathi) == {"meals", "fluids", "rest_sleep"}
    assert marathi["meals"][0].quantity_text == "ardhi vati"
    assert marathi["fluids"][0].quantity_text == "ek glass"
    assert marathi["rest_sleep"][0].record_state == "explicitly_did_not_happen"


def test_devanagari_hindi_and_marathi_fixtures():
    hindi = _by_category(parse_transcript(HINDI_DEVANAGARI))
    marathi = _by_category(parse_transcript(MARATHI_DEVANAGARI))
    assert hindi["meals"][0].quantity_text == "आधी कटोरी"
    assert hindi["fluids"][0].quantity_text == "एक गिलास"
    assert hindi["rest_sleep"][0].record_state == "explicitly_did_not_happen"
    assert "bathroom" not in hindi
    assert hindi["mobility"][0].record_state == "recorded"
    assert marathi["meals"][0].quantity_text == "अर्धी वाटी"
    assert marathi["fluids"][0].quantity_text == "एक ग्लास"
    assert marathi["rest_sleep"][0].record_state == "explicitly_did_not_happen"
    assert "mobility" not in marathi
    assert "bathroom" not in marathi


def test_clause_level_negation_does_not_flip_the_whole_utterance():
    result = parse_transcript("She ate half a bowl of khichdi and did not drink water.")
    grouped = _by_category(result)
    assert grouped["meals"][0].record_state == "recorded"
    assert grouped["fluids"][0].record_state == "explicitly_did_not_happen"
    opposite = parse_transcript("She did not eat, but she drank one glass of water.")
    grouped = _by_category(opposite)
    assert grouped["meals"][0].record_state == "explicitly_did_not_happen"
    assert grouped["fluids"][0].record_state == "recorded"
    assert grouped["fluids"][0].quantity_text == "one glass"


def test_help_walking_to_the_bathroom_is_mobility_only():
    result = parse_transcript("She needed help walking to the bathroom.")
    assert [item.category for item in result.observations] == ["mobility"]


def test_explicit_bathroom_visit_is_recorded_and_a_negative_visit_stays_negative():
    positive = parse_transcript("She went to the bathroom twice.")
    assert positive.observations[0].category == "bathroom"
    assert positive.observations[0].record_state == "recorded"
    negative = parse_transcript("She did not use the bathroom.")
    assert negative.observations[0].category == "bathroom"
    assert negative.observations[0].record_state == "explicitly_did_not_happen"


def test_missing_category_is_not_an_explicit_negative():
    result = parse_transcript("She drank one glass of water.")
    assert [item.category for item in result.observations] == ["fluids"]
    assert "rest_sleep" not in {item.category for item in result.observations}


def test_unrecognised_clause_is_kept():
    result = parse_transcript("She ate khichdi, and the neighbour brought flowers.")
    assert result.observations[0].category == "meals"
    assert result.unclassified
    assert "neighbour" in result.unclassified[0].source_wording
    assert result.unclassified[0].reason == "unrecognised_wording"


def test_clinical_language_is_not_turned_into_a_medication_event():
    result = parse_transcript("She took a tablet, and she ate khichdi.")
    assert [item.category for item in result.observations] == ["meals"]
    assert result.unclassified[0].reason == "clinical_language_not_interpreted"
    assert "tablet" in result.unclassified[0].source_wording


def test_conditional_wording_is_not_recorded_as_fact():
    result = parse_transcript("If she drank water, tell the family.")
    assert result.observations == []
    assert result.unclassified[0].reason == "conditional_not_recorded"
    assert "drank water" in result.unclassified[0].source_wording


def test_ambiguous_amount_is_preserved_not_collapsed():
    result = parse_transcript("She drank one or two glasses of water.")
    fluid = result.observations[0]
    assert fluid.quantity_text == "one or two glasses"
    assert fluid.ambiguous_quantity is True
    assert "ml" not in (fluid.quantity_text or "")


def test_mixed_language_clauses():
    result = parse_transcript("Asha tai ne half bowl khichdi khayi and drank ek glass pani.")
    grouped = _by_category(result)
    assert grouped["meals"][0].record_state == "recorded"
    assert grouped["fluids"][0].canonical_item == "water"
    assert grouped["fluids"][0].quantity_text == "ek glass"


def test_spoken_examples_land_in_the_documented_categories():
    cases = {
        "He drank water.": ("fluids", None),
        "She drank two glasses of water.": ("fluids", "two glasses"),
        "He ate his food.": ("meals", None),
        "She ate half a bowl of khichdi.": ("meals", "half a bowl"),
        "She finished her lunch.": ("meals", None),
        "He slept for an hour.": ("rest_sleep", "an hour"),
        "She needed help walking.": ("mobility", None),
        "He went to the bathroom twice.": ("bathroom", "twice"),
    }
    for text, (category, quantity) in cases.items():
        result = parse_transcript(text)
        assert [item.category for item in result.observations] == [category], text
        assert result.observations[0].quantity_text == quantity, text
        assert result.observations[0].record_state == "recorded"
        assert result.unclassified == []


def test_one_sentence_can_fill_meals_fluids_and_rest():
    result = parse_transcript("She ate lunch, drank one glass of water and slept for an hour.")
    grouped = _by_category(result)
    assert set(grouped) == {"meals", "fluids", "rest_sleep"}
    assert grouped["fluids"][0].quantity_text == "one glass"
    assert grouped["rest_sleep"][0].quantity_text == "an hour"
    assert grouped["meals"][0].quantity_text is None


def test_pronouns_do_not_change_what_was_said():
    result = parse_transcript("They drank water. She ate lunch. He slept for an hour.")
    assert [item.category for item in result.observations] == ["fluids", "meals", "rest_sleep"]
    assert result.observations[0].quantity_text is None


def test_negation_is_not_a_completed_meal():
    result = parse_transcript("She did not eat.")
    assert len(result.observations) == 1
    assert result.observations[0].category == "meals"
    assert result.observations[0].record_state == "explicitly_did_not_happen"
    assert result.observations[0].quantity_text is None


def test_questions_and_future_instructions_are_not_intake():
    question = parse_transcript("Did she drink water?")
    assert question.observations == []
    assert question.unclassified[0].reason == "question_not_recorded"
    later = parse_transcript("Give her water later.")
    assert later.observations == []
    assert later.unclassified[0].reason == "instruction_not_recorded"


def test_walking_toward_a_bathroom_is_not_a_visit():
    result = parse_transcript("She was walking towards the bathroom.")
    assert [item.category for item in result.observations] == ["mobility"]
    assert result.unclassified == []


def test_plain_water_does_not_invent_an_amount():
    result = parse_transcript("He drank water.")
    fluid = result.observations[0]
    assert fluid.quantity_text is None
    assert fluid.item_text == "water"
    assert "ml" not in fluid.source_wording


def test_parser_source_has_no_unit_conversion_table():
    source = Path("app/parser.py").read_text(encoding="utf-8")
    assert "millilitre" not in source.lower()
    assert "milliliter" not in source.lower()
    assert re.search(r"\bml\b", source) is None
    assert "confidence" not in source
