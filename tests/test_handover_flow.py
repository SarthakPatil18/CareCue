from sqlalchemy import func, select

from app.models import Handover
from tests.conftest import ENGLISH, draft


def _category(body, name):
    return next(item for item in body["categories"] if item["category"] == name)


def test_english_draft_preserves_structure_and_asks_one_missing_category(client, seed_ids):
    response = draft(client, seed_ids, ENGLISH)
    assert response.status_code == 201
    body = response.json()
    assert body["revision"] == 1
    assert body["status"] == "draft"
    assert body["original_transcript"] == ENGLISH
    assert _category(body, "fluids")["observations"][0]["quantity_text"] == "one glass"
    assert _category(body, "rest_sleep")["state"] == "explicitly_did_not_happen"
    assert _category(body, "bathroom")["state"] == "not_recorded"
    assert _category(body, "mobility")["state"] == "recorded"
    assert body["pending_clarification"]["kind"] == "missing_category"
    assert body["pending_clarification"]["category"] == "bathroom"
    assert "speak_text" in body
    assert "ml" not in response.text.lower()
    assert "millilit" not in response.text.lower()


def test_summary_is_built_from_the_draft_and_changes_when_the_draft_changes(client, seed_ids):
    created = draft(client, seed_ids, ENGLISH).json()
    summary = client.get(f"/api/v1/handovers/{created['id']}/summary")
    assert summary.status_code == 200
    text = summary.json()["summary_text"]
    assert summary.json()["speak_text"] == text
    assert "half a bowl" in text
    assert "one glass" in text
    assert "did not sleep" in text
    assert summary.json()["can_confirm"] is True
    assert "unresolved_ambiguity" not in summary.json()["confirm_blockers"]

    corrected = client.post(
        f"/api/v1/handovers/{created['id']}/corrections",
        json={"transcript": "She slept for one hour.", "expected_revision": 1},
    )
    assert corrected.status_code == 200
    body = corrected.json()["handover"]
    assert body["revision"] == 2
    assert body["original_transcript"] == ENGLISH
    sleep = _category(body, "rest_sleep")
    assert sleep["state"] == "recorded"
    assert sleep["observations"][0]["quantity_text"] == "one hour"
    assert sleep["observations"][0]["extracted_wording"].startswith("did not sleep")
    assert _category(body, "meals")["observations"][0]["item_text"]
    assert "khichdi" in _category(body, "meals")["observations"][0]["source_wording"]
    revised = client.get(f"/api/v1/handovers/{created['id']}/summary").json()["summary_text"]
    assert "one hour" in revised
    assert "did not sleep" not in revised
    assert "khichdi" in revised


def test_change_one_glass_does_not_touch_unrelated_observations(client, seed_ids):
    created = draft(client, seed_ids, ENGLISH).json()
    response = client.post(
        f"/api/v1/handovers/{created['id']}/corrections",
        json={"transcript": "Change one glass to two glasses.", "expected_revision": 1},
    )
    assert response.status_code == 200
    body = response.json()["handover"]
    assert body["revision"] == 2
    fluid = _category(body, "fluids")["observations"][0]
    assert fluid["quantity_text"] == "two glasses"
    assert "two glasses" in fluid["source_wording"]
    assert "one glass" in fluid["extracted_wording"]
    assert "khichdi" in _category(body, "meals")["observations"][0]["source_wording"]
    assert body["corrections"][0]["revision_before"] == 1
    assert body["corrections"][0]["revision_after"] == 2
    assert "one glass" in str(body["corrections"][0]["snapshot_before"])


def test_remove_water_keeps_the_meal(client, seed_ids):
    created = draft(client, seed_ids, "She ate khichdi, and drank one glass of water.").json()
    response = client.post(
        f"/api/v1/handovers/{created['id']}/corrections",
        json={"transcript": "Remove the water observation.", "expected_revision": created["revision"]},
    )
    assert response.status_code == 200
    body = response.json()["handover"]
    assert _category(body, "fluids")["state"] == "not_recorded"
    assert "khichdi" in _category(body, "meals")["observations"][0]["source_wording"]


def test_ambiguous_correction_does_not_guess(client, seed_ids):
    created = draft(
        client,
        seed_ids,
        "She drank one glass of water and drank one glass of juice.",
    ).json()
    response = client.post(
        f"/api/v1/handovers/{created['id']}/corrections",
        json={"transcript": "Change one glass to two glasses.", "expected_revision": 1},
    )
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "ambiguous_correction"
    assert len(error["details"]["candidates"]) == 2
    assert error["speak_text"]
    unchanged = client.get(f"/api/v1/handovers/{created['id']}").json()
    assert unchanged["revision"] == 1
    quantities = [item["quantity_text"] for item in unchanged["observations"]]
    assert quantities.count("one glass") == 2

    water_id = next(item["id"] for item in unchanged["observations"] if item["canonical_item"] == "water")
    chosen = client.post(
        f"/api/v1/handovers/{created['id']}/corrections",
        json={
            "transcript": "Change one glass to two glasses.",
            "expected_revision": 1,
            "observation_id": water_id,
        },
    )
    assert chosen.status_code == 200
    observations = chosen.json()["handover"]["observations"]
    water = next(item for item in observations if item["id"] == water_id)
    juice = next(item for item in observations if item["canonical_item"] == "juice")
    assert water["quantity_text"] == "two glasses"
    assert juice["quantity_text"] == "one glass"


def test_skip_and_dont_know_and_the_two_prompt_cap(client, seed_ids):
    created = draft(client, seed_ids, "She ate khichdi.").json()
    assert created["pending_clarification"]["category"] == "fluids"
    skipped = client.post(
        f"/api/v1/handovers/{created['id']}/clarifications",
        json={"response": "skip", "expected_revision": 1},
    )
    assert skipped.status_code == 200
    body = skipped.json()
    assert body["revision"] == 1
    assert body["pending_clarification"]["category"] == "rest_sleep"
    unknown = client.post(
        f"/api/v1/handovers/{created['id']}/clarifications",
        json={"response": "don't know", "expected_revision": 1},
    )
    assert unknown.status_code == 200
    body = unknown.json()
    assert _category(body, "rest_sleep")["state"] == "unknown"
    assert body["pending_clarification"] is None
    assert _category(body, "bathroom")["state"] == "not_recorded"
    confirmed = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": body["revision"], "confirm": True},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"


def test_material_ambiguity_blocks_confirmation_until_it_is_unknown(client, seed_ids):
    created = draft(client, seed_ids, "She drank one or two glasses of water.").json()
    assert created["pending_clarification"]["kind"] == "material_ambiguity"
    blocked = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": created["revision"], "confirm": True},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "unresolved_ambiguity"
    skipped = client.post(
        f"/api/v1/handovers/{created['id']}/clarifications",
        json={"response": "skip", "expected_revision": created["revision"]},
    )
    assert skipped.status_code == 422
    assert skipped.json()["error"]["code"] == "material_detail_required"
    acknowledged = client.post(
        f"/api/v1/handovers/{created['id']}/clarifications",
        json={"response": "don't know", "expected_revision": created["revision"]},
    )
    assert acknowledged.status_code == 200
    body = acknowledged.json()
    fluid = _category(body, "fluids")
    assert fluid["state"] == "unknown"
    assert fluid["observations"][0]["quantity_text"] == "one or two glasses"
    confirmed = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": body["revision"], "confirm": True},
    )
    assert confirmed.status_code == 200
    question = client.post(
        f"/api/v1/care-recipients/{seed_ids['care_recipient_id']}/questions",
        json={"question": "Unhone kitna paani piya?"},
    )
    assert question.status_code == 200
    answer = question.json()
    assert answer["information_status"] == "unknown"
    assert "unknown" in answer["answer_text"].lower()
    assert "millilit" not in answer["answer_text"].lower()
    assert answer["handover_id"] == confirmed.json()["id"]


def test_stale_revision_repeated_confirm_and_immutability(client, seed_ids):
    created = draft(client, seed_ids, ENGLISH).json()
    corrected = client.post(
        f"/api/v1/handovers/{created['id']}/corrections",
        json={"transcript": "Change one glass to two glasses.", "expected_revision": 1},
    ).json()["handover"]
    stale = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": 1, "confirm": True},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "revision_conflict"
    assert stale.json()["error"]["details"]["current_revision"] == 2
    assert client.get(f"/api/v1/handovers/{created['id']}").json()["status"] == "draft"

    missing_flag = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": corrected["revision"], "confirm": False},
    )
    assert missing_flag.status_code == 422
    assert missing_flag.json()["error"]["code"] == "confirmation_required"

    first = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": corrected["revision"], "confirm": True},
    )
    assert first.status_code == 200
    second = client.post(
        f"/api/v1/handovers/{created['id']}/confirm",
        json={"revision": corrected["revision"], "confirm": True},
    )
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["confirmed_at"] == second.json()["confirmed_at"]
    assert first.json()["updated_at"] == second.json()["updated_at"]
    assert "+00:00" in first.json()["confirmed_at"] or first.json()["confirmed_at"].endswith("Z")

    with client.app.state.session_factory() as db:
        count = db.scalar(
            select(func.count()).select_from(Handover).where(
                Handover.care_recipient_id == seed_ids["care_recipient_id"],
                Handover.status == "confirmed",
            )
        )
    assert count == 2

    edited = client.post(
        f"/api/v1/handovers/{created['id']}/corrections",
        json={"transcript": "She slept for one hour.", "expected_revision": corrected["revision"]},
    )
    assert edited.status_code == 409
    assert edited.json()["error"]["code"] == "confirmed_immutable"
    saved = client.get(f"/api/v1/handovers/{created['id']}").json()
    assert saved["revision"] == corrected["revision"]
    assert _category(saved, "fluids")["observations"][0]["quantity_text"] == "two glasses"
