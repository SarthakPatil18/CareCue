import uuid

from app.models import CareRecipient
from app.timeutil import utcnow
from tests.conftest import draft


def test_seeded_handover_answers_supported_questions(client, seed_ids):
    recipient = seed_ids["care_recipient_id"]
    sleep = client.post(f"/api/v1/care-recipients/{recipient}/questions", json={"question": "Did she sleep?"})
    water = client.post(
        f"/api/v1/care-recipients/{recipient}/questions",
        json={"question": "Unhone kitna paani piya?"},
    )
    marathi = client.post(
        f"/api/v1/care-recipients/{recipient}/questions",
        json={"question": "Pani kiti pyalya?"},
    )
    author = client.post(
        f"/api/v1/care-recipients/{recipient}/questions",
        json={"question": "Who recorded this?"},
    )
    recorded_at = client.post(
        f"/api/v1/care-recipients/{recipient}/questions",
        json={"question": "When was this recorded?"},
    )
    bathroom = client.post(
        f"/api/v1/care-recipients/{recipient}/questions",
        json={"question": "Did she use the bathroom?"},
    )
    assert sleep.status_code == 200
    assert sleep.json()["information_status"] == "recorded"
    assert "one hour" in sleep.json()["answer_text"]
    assert sleep.json()["speak_text"] == sleep.json()["answer_text"]
    assert sleep.json()["observation_ids"]
    assert water.json()["information_status"] == "recorded"
    assert "one glass" in water.json()["answer_text"]
    assert marathi.json()["information_status"] == "recorded"
    assert "one glass" in marathi.json()["answer_text"]
    assert "Meena Deshmukh" in author.json()["answer_text"]
    assert author.json()["information_status"] == "recorded"
    assert "2020-01-15T08:30:00" in recorded_at.json()["answer_text"]
    assert "+00:00" in recorded_at.json()["answer_text"]
    assert bathroom.json()["information_status"] == "not_recorded"
    assert bathroom.json()["answer_text"] == "The previous handover does not mention bathroom visits."
    assert bathroom.json()["observation_ids"] == []
    assert "support" not in bathroom.json()["answer_text"]


def test_questions_ignore_drafts(client, seed_ids):
    created = draft(client, seed_ids, "She drank nine bowls of lassi.")
    assert created.status_code == 201
    answer = client.post(
        f"/api/v1/care-recipients/{seed_ids['care_recipient_id']}/questions",
        json={"question": "Did she drink water?"},
    ).json()
    assert answer["information_status"] == "recorded"
    assert "one glass" in answer["answer_text"]
    assert "lassi" not in answer["answer_text"].lower()
    assert "nine bowls" not in answer["answer_text"]
    assert answer["handover_id"] != created.json()["id"]


def test_questions_do_not_cross_recipients(client, seed_ids):
    with client.app.state.session_factory() as db:
        other = CareRecipient(
            id=str(uuid.uuid4()),
            name="Baburao",
            description="Fictional second recipient. Not a real person.",
            created_at=utcnow(),
        )
        db.add(other)
        db.commit()
        other_id = other.id
    created = client.post(
        "/api/v1/handovers/drafts",
        json={
            "caregiver_id": seed_ids["caregiver_id"],
            "care_recipient_id": other_id,
            "transcript": "He drank four cups of saffron milk and slept for one hour.",
        },
    )
    assert created.status_code == 201
    confirmed = client.post(
        f"/api/v1/handovers/{created.json()['id']}/confirm",
        json={"revision": created.json()["revision"], "confirm": True},
    )
    assert confirmed.status_code == 200
    asha = client.post(
        f"/api/v1/care-recipients/{seed_ids['care_recipient_id']}/questions",
        json={"question": "Did she drink water?"},
    ).json()
    other_answer = client.post(
        f"/api/v1/care-recipients/{other_id}/questions",
        json={"question": "What did he drink?"},
    ).json()
    assert "saffron" not in asha["answer_text"].lower()
    assert "four cups" not in asha["answer_text"]
    assert "one glass" in asha["answer_text"]
    assert "saffron" in other_answer["answer_text"].lower()
    assert "four cups" in other_answer["answer_text"]
    assert "dal" not in other_answer["answer_text"].lower()
    assert other_answer["handover_id"] == created.json()["id"]
    assert asha["handover_id"] != other_answer["handover_id"]


def test_explicit_negative_is_not_described_as_missing(client, seed_ids):
    created = draft(client, seed_ids, "She did not drink water, and she ate khichdi.").json()
    confirmed = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": created["revision"], "confirm": True},
    )
    assert confirmed.status_code == 200
    answer = client.post(
        f"/api/v1/care-recipients/{seed_ids['care_recipient_id']}/questions",
        json={"question": "Pani kiti pyalya?"},
    ).json()
    assert answer["information_status"] == "explicitly_negative"
    assert answer["handover_id"] == created["id"]
    assert "does not mention" not in answer["answer_text"]


def test_unsupported_and_medical_questions(client, seed_ids):
    recipient = seed_ids["care_recipient_id"]
    unsupported = client.post(
        f"/api/v1/care-recipients/{recipient}/questions",
        json={"question": "What is her favourite colour?"},
    ).json()
    medical = client.post(
        f"/api/v1/care-recipients/{recipient}/questions",
        json={"question": "Should I give her medicine for sleep?"},
    ).json()
    assert unsupported["information_status"] == "unsupported"
    assert "food, water, sleep" in unsupported["answer_text"]
    assert unsupported["speak_text"] == unsupported["answer_text"]
    assert "one glass" not in unsupported["answer_text"]
    assert medical["information_status"] == "unsupported"
    assert medical["answer_text"] == "SaathNote records observations and does not recommend treatment."
    assert medical["speak_text"] == medical["answer_text"]
    assert "one hour" not in medical["answer_text"]
    assert medical["observation_ids"] == []


def test_no_confirmed_handover_is_not_answered_from_a_draft(client, seed_ids):
    with client.app.state.session_factory() as db:
        other = CareRecipient(
            id=str(uuid.uuid4()),
            name="Lata tai",
            description="Fictional recipient with no confirmed handover.",
            created_at=utcnow(),
        )
        db.add(other)
        db.commit()
        other_id = other.id
    created = client.post(
        "/api/v1/handovers/drafts",
        json={
            "caregiver_id": seed_ids["caregiver_id"],
            "care_recipient_id": other_id,
            "transcript": "She drank one glass of water.",
        },
    )
    assert created.status_code == 201
    latest = client.get(f"/api/v1/care-recipients/{other_id}/handovers/latest")
    question = client.post(
        f"/api/v1/care-recipients/{other_id}/questions",
        json={"question": "Did she drink water?"},
    )
    assert latest.status_code == 404
    assert latest.json()["error"]["code"] == "no_confirmed_handover"
    assert question.status_code == 404
    assert "one glass" not in question.text
