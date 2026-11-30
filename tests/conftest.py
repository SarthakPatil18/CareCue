import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ENGLISH = (
    "She ate half a bowl of khichdi, drank one glass of water, "
    "did not sleep in the afternoon, and needed support walking to the bathroom."
)


def make_settings(database_url: str, *, demo_reset_enabled: bool = False) -> Settings:
    return Settings(
        database_url=database_url,
        cors_origins="http://localhost:3000",
        demo_reset_enabled=demo_reset_enabled,
        log_level="INFO",
        max_transcript_chars=4000,
        max_correction_chars=1000,
        max_question_chars=500,
        max_clarification_chars=1000,
        max_body_bytes=65536,
    )


@pytest.fixture
def settings(tmp_path):
    return make_settings(f"sqlite:///{tmp_path / 'saathnote.db'}")


@pytest.fixture
def client(settings):
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture
def seed_ids(client):
    caregivers = client.get("/api/v1/caregivers").json()["caregivers"]
    recipients = client.get("/api/v1/care-recipients").json()["care_recipients"]
    asha = next(item for item in recipients if item["name"] == "Asha tai")
    return {
        "caregiver_id": caregivers[0]["id"],
        "care_recipient_id": asha["id"],
        "caregivers": caregivers,
        "asha": asha,
    }


def draft(client, seed_ids, transcript: str):
    response = client.post(
        "/api/v1/handovers/drafts",
        json={
            "caregiver_id": seed_ids["caregiver_id"],
            "care_recipient_id": seed_ids["care_recipient_id"],
            "transcript": transcript,
        },
    )
    return response
