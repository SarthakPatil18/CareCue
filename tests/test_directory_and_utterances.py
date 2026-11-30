"""Directory assignments, phrase append, and draft discard."""

from tests.conftest import ENGLISH, draft


def test_caregivers_list_their_assigned_patients(client):
    caregivers = client.get("/api/v1/caregivers").json()["caregivers"]
    by_name = {item["name"]: item for item in caregivers}
    meena = by_name["Meena Deshmukh"]
    imran = by_name["Imran Shaikh"]
    assert [item["name"] for item in meena["assigned_patients"]] == ["Asha tai", "Lata bai"]
    assert [item["name"] for item in imran["assigned_patients"]] == ["Asha tai", "Ramesh kaka"]
    detail = client.get(f"/api/v1/caregivers/{meena['id']}")
    assert detail.status_code == 200
    assert detail.json()["shift_label"] == "Day shift"


def test_patients_keep_separate_confirmed_handovers(client):
    recipients = client.get("/api/v1/care-recipients").json()["care_recipients"]
    by_name = {item["name"]: item for item in recipients}
    asha = client.get(f"/api/v1/care-recipients/{by_name['Asha tai']['id']}/handovers/latest")
    ramesh = client.get(f"/api/v1/care-recipients/{by_name['Ramesh kaka']['id']}/handovers/latest")
    lata = client.get(f"/api/v1/care-recipients/{by_name['Lata bai']['id']}/handovers/latest")
    assert asha.status_code == 200
    assert "dal rice" in asha.json()["original_transcript"]
    assert ramesh.status_code == 200
    assert "tea" in ramesh.json()["original_transcript"]
    assert "dal rice" not in ramesh.json()["original_transcript"]
    assert lata.status_code == 404
    assert lata.json()["error"]["code"] == "no_confirmed_handover"
    assert [item["name"] for item in by_name["Lata bai"]["assigned_caregivers"]] == ["Meena Deshmukh"]


def test_repeated_phrase_does_not_duplicate_observations(client, seed_ids):
    created = draft(client, seed_ids, "He drank water.")
    assert created.status_code == 201
    body = created.json()
    assert [item["category"] for item in body["observations"]] == ["fluids"]
    assert body["observations"][0]["quantity_text"] is None
    first_ids = [item["id"] for item in body["observations"]]
    again = client.post(
        f"/api/v1/handovers/{body['id']}/utterances",
        json={"transcript": "He drank water.", "expected_revision": body["revision"]},
    )
    assert again.status_code == 200
    repeated = again.json()
    assert repeated["duplicate"] is True
    assert repeated["handover"]["revision"] == body["revision"]
    assert [item["id"] for item in repeated["handover"]["observations"]] == first_ids


def test_a_later_phrase_keeps_earlier_observations_and_splits_categories(client, seed_ids):
    created = draft(client, seed_ids, "He drank water.")
    body = created.json()
    added = client.post(
        f"/api/v1/handovers/{body['id']}/utterances",
        json={
            "transcript": "She ate lunch, drank one glass of water and slept for an hour.",
            "expected_revision": body["revision"],
        },
    )
    assert added.status_code == 200
    handover = added.json()["handover"]
    assert added.json()["duplicate"] is False
    assert handover["revision"] == body["revision"] + 1
    categories = [item["category"] for item in handover["observations"]]
    assert categories[0] == "fluids"
    assert "meals" in categories
    assert "rest_sleep" in categories
    assert handover["observations"][0]["quantity_text"] is None
    fluids = [item for item in handover["observations"] if item["category"] == "fluids"]
    assert len(fluids) == 2
    assert fluids[1]["quantity_text"] == "one glass"
    assert "He drank water." in handover["original_transcript"]
    assert handover["status"] == "draft"


def test_question_and_instruction_are_kept_and_not_confirmed_automatically(client, seed_ids):
    created = draft(client, seed_ids, "Did she drink water?")
    body = created.json()
    assert body["observations"] == []
    assert body["unclassified"][0]["reason"] == "question_not_recorded"
    assert body["status"] == "draft"
    added = client.post(
        f"/api/v1/handovers/{body['id']}/utterances",
        json={"transcript": "Give her water later.", "expected_revision": body["revision"]},
    )
    assert added.status_code == 200
    handover = added.json()["handover"]
    assert handover["observations"] == []
    reasons = {item["reason"] for item in handover["unclassified"]}
    assert reasons == {"question_not_recorded", "instruction_not_recorded"}
    confirmed = client.post(
        f"/api/v1/handovers/{body['id']}/confirm",
        json={"revision": handover["revision"], "confirm": True},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["observations"] == []


def test_stale_utterance_is_rejected_and_a_draft_can_be_discarded(client, seed_ids):
    created = draft(client, seed_ids, "She ate lunch.")
    body = created.json()
    stale = client.post(
        f"/api/v1/handovers/{body['id']}/utterances",
        json={"transcript": "He slept for an hour.", "expected_revision": body["revision"] + 3},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "revision_conflict"
    discarded = client.delete(f"/api/v1/handovers/{body['id']}")
    assert discarded.status_code == 204
    assert client.get(f"/api/v1/handovers/{body['id']}").status_code == 404


def test_confirmed_handover_rejects_another_phrase(client):
    recipients = client.get("/api/v1/care-recipients").json()["care_recipients"]
    asha = next(item for item in recipients if item["name"] == "Asha tai")
    latest = client.get(f"/api/v1/care-recipients/{asha['id']}/handovers/latest").json()
    rejected = client.post(
        f"/api/v1/handovers/{latest['id']}/utterances",
        json={"transcript": "He drank water.", "expected_revision": latest["revision"]},
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "confirmed_immutable"


def test_negative_meal_stays_negative_for_the_selected_patient(client, seed_ids):
    created = draft(client, seed_ids, "She did not eat.")
    assert created.status_code == 201
    meal = created.json()["observations"][0]
    assert meal["category"] == "meals"
    assert meal["record_state"] == "explicitly_did_not_happen"
    assert created.json()["care_recipient_id"] == seed_ids["care_recipient_id"]
