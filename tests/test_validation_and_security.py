import logging
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import create_app
from app.models import Base, CareRecipient, Handover
from app.seed import seed_if_needed
from tests.conftest import draft, make_settings


def _walk(value):
    if isinstance(value, dict):
        for key, item in value.items():
            assert key != "confidence"
            assert "audio" not in key
            _walk(item)
    elif isinstance(value, list):
        for item in value:
            _walk(item)


def test_health_docs_and_seed_directory(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "ok", "service": "SaathNote"}
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/").json()["docs"] == "/docs"
    caregivers = client.get("/api/v1/caregivers").json()["caregivers"]
    recipients = client.get("/api/v1/care-recipients").json()["care_recipients"]
    assert {item["name"] for item in caregivers} == {"Imran Shaikh", "Meena Deshmukh"}
    assert [item["name"] for item in recipients] == ["Asha tai", "Lata bai", "Ramesh kaka"]
    latest = client.get(f"/api/v1/care-recipients/{recipients[0]['id']}/handovers/latest")
    assert latest.status_code == 200
    assert latest.json()["status"] == "confirmed"
    assert latest.json()["confirmed_at"].endswith("+00:00")


def test_empty_excessive_and_invalid_ids(client, seed_ids):
    empty = client.post(
        "/api/v1/handovers/drafts",
        json={**_ids(seed_ids), "transcript": "   "},
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "empty_transcript"
    long_text = "She ate khichdi. " + ("a" * 4000)
    too_long = client.post(
        "/api/v1/handovers/drafts",
        json={**_ids(seed_ids), "transcript": long_text},
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "input_too_long"
    assert long_text not in too_long.text
    invalid = client.get("/api/v1/handovers/not-a-uuid")
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"
    missing = client.get("/api/v1/handovers/00000000-0000-4000-8000-000000000099")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    bad_question = client.post(
        f"/api/v1/care-recipients/{seed_ids['care_recipient_id']}/questions",
        json={"question": " "},
    )
    assert bad_question.status_code == 422
    unknown_person = client.get(f"/api/v1/care-recipients/{uuid.uuid4()}/handovers/latest")
    assert unknown_person.status_code == 404
    missing_route = client.get("/api/v1/does-not-exist")
    assert missing_route.status_code == 404
    assert missing_route.json()["error"]["code"] == "not_found"
    assert "Traceback" not in missing_route.text


def test_payload_limit_and_sql_looking_text(client, seed_ids):
    huge = "x" * 70000
    limited = client.post(
        "/api/v1/handovers/drafts",
        json={**_ids(seed_ids), "transcript": huge},
    )
    assert limited.status_code == 413
    assert limited.json()["error"]["code"] == "payload_too_large"
    hostile = "She ate khichdi. '); DROP TABLE handovers;--"
    created = draft(client, seed_ids, hostile)
    assert created.status_code == 201
    assert client.get("/health").status_code == 200
    assert len(client.get("/api/v1/caregivers").json()["caregivers"]) == 2
    saved = client.get(f"/api/v1/handovers/{created.json()['id']}")
    assert saved.status_code == 200
    assert "DROP TABLE" in saved.json()["original_transcript"]


def test_responses_have_no_confidence_or_audio_and_schema_has_neither():
    for table in Base.metadata.tables.values():
        for column in table.columns:
            name = column.name.lower()
            assert "audio" not in name
            assert "password" not in name
            assert "secret" not in name
            assert "confidence" not in name


def test_draft_response_has_no_confidence_field(client, seed_ids):
    body = draft(client, seed_ids, "She ate khichdi.").json()
    _walk(body)


def test_transcripts_are_not_written_to_logs(client, seed_ids, caplog):
    caplog.set_level(logging.INFO, logger="saathnote")
    token = "UNIQUE_TRANSCRIPT_PHRASE_zqx_991"
    created = draft(client, seed_ids, f"She ate khichdi, and {token} waited outside.")
    assert created.status_code == 201
    question = f"UNIQUE_QUESTION_zqx did she sleep?"
    client.post(
        f"/api/v1/care-recipients/{seed_ids['care_recipient_id']}/questions",
        json={"question": question},
    )
    assert token not in caplog.text
    assert "UNIQUE_QUESTION_zqx" not in caplog.text
    assert "transcript_chars=" in caplog.text


def test_cors_uses_the_configured_origin_only(client):
    allowed = client.get("/api/v1/caregivers", headers={"Origin": "http://localhost:3000"})
    rejected = client.get("/api/v1/caregivers", headers={"Origin": "http://evil.example"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert rejected.headers.get("access-control-allow-origin") is None


def test_internal_errors_hide_paths(client):
    def boom(*_args, **_kwargs):
        raise RuntimeError("secret path /opt/internal/db")

    client.app.dependency_overrides.clear()
    import app.api.routes as routes

    original = routes.list_caregivers
    routes.list_caregivers = boom
    try:
        with TestClient(client.app, raise_server_exceptions=False) as quiet:
            response = quiet.get("/api/v1/caregivers")
    finally:
        routes.list_caregivers = original
    assert response.status_code == 500
    assert "Traceback" not in response.text
    assert "/opt/internal" not in response.text
    assert "secret path" not in response.text
    assert response.json()["error"]["code"] == "internal_error"


def test_seed_does_not_resurrect_deleted_rows_or_duplicate(tmp_path):
    settings = make_settings(f"sqlite:///{tmp_path / 'seed.db'}")
    application = create_app(settings)
    with application.state.session_factory() as db:
        seed_if_needed(db)
        assert db.scalar(select(func.count()).select_from(CareRecipient)) == 3
        for recipient in list(db.scalars(select(CareRecipient))):
            db.delete(recipient)
        db.commit()
        seed_if_needed(db)
        assert db.scalar(select(func.count()).select_from(CareRecipient)) == 0
    reopened = create_app(settings)
    with TestClient(reopened) as client:
        assert client.get("/api/v1/care-recipients").json()["care_recipients"] == []
        assert len(client.get("/api/v1/caregivers").json()["caregivers"]) == 2


def test_persistence_after_reopen(tmp_path):
    settings = make_settings(f"sqlite:///{tmp_path / 'persist.db'}")
    first = create_app(settings)
    with TestClient(first) as client:
        caregivers = client.get("/api/v1/caregivers").json()["caregivers"]
        recipient = client.get("/api/v1/care-recipients").json()["care_recipients"][0]
        created = client.post(
            "/api/v1/handovers/drafts",
            json={
                "caregiver_id": caregivers[0]["id"],
                "care_recipient_id": recipient["id"],
                "transcript": "She ate khichdi and drank one glass of water.",
            },
        )
        assert created.status_code == 201
        handover_id = created.json()["id"]
        transcript = created.json()["original_transcript"]
    second = create_app(settings)
    with TestClient(second) as client:
        saved = client.get(f"/api/v1/handovers/{handover_id}")
        assert saved.status_code == 200
        assert saved.json()["original_transcript"] == transcript
        assert len(client.get("/api/v1/care-recipients").json()["care_recipients"]) == 3
        with second.state.session_factory() as db:
            assert db.scalar(select(func.count()).select_from(Handover)) == 3


def test_demo_reset_is_disabled_unless_configured(client, seed_ids, tmp_path):
    created = draft(client, seed_ids, "She ate khichdi.")
    assert created.status_code == 201
    blocked = client.post("/api/v1/demo/reset")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "demo_reset_disabled"
    assert client.get(f"/api/v1/handovers/{created.json()['id']}").status_code == 200

    enabled = create_app(make_settings(f"sqlite:///{tmp_path / 'reset.db'}", demo_reset_enabled=True))
    with TestClient(enabled) as reset_client:
        recipient = reset_client.get("/api/v1/care-recipients").json()["care_recipients"][0]
        caregiver = reset_client.get("/api/v1/caregivers").json()["caregivers"][0]
        extra = reset_client.post(
            "/api/v1/handovers/drafts",
            json={
                "caregiver_id": caregiver["id"],
                "care_recipient_id": recipient["id"],
                "transcript": "She ate khichdi.",
            },
        )
        assert extra.status_code == 201
        first = reset_client.post("/api/v1/demo/reset")
        assert first.status_code == 200
        body = first.json()
        assert body["care_recipients"] == 3
        assert body["caregivers"] == 2
        assert body["confirmed_handovers"] == 2
        assert reset_client.get(f"/api/v1/handovers/{extra.json()['id']}").status_code == 404
        second = reset_client.post("/api/v1/demo/reset")
        assert second.status_code == 200
        assert second.json()["care_recipients"] == 3
        assert len(reset_client.get("/api/v1/care-recipients").json()["care_recipients"]) == 3


def _ids(seed_ids):
    return {
        "caregiver_id": seed_ids["caregiver_id"],
        "care_recipient_id": seed_ids["care_recipient_id"],
    }
