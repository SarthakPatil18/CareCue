#!/usr/bin/env python3
"""Exercise the handover flow against a running SaathNote API.

IDs are read from the API. Nothing in this script is a generated primary key.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("SAATHNOTE_BASE_URL", "http://127.0.0.1:8077").rstrip("/")
TRANSCRIPT = (
    "She ate half a bowl of khichdi, drank one glass of water, "
    "did not sleep in the afternoon, and needed support walking to the bathroom."
)


def request(method: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"{method} {path} failed with HTTP {exc.code}: {detail}") from exc


def main() -> None:
    try:
        health = request("GET", "/health")
    except urllib.error.URLError as exc:
        raise SystemExit(
            f"Could not reach {BASE_URL}. Start the API, then run this script again. ({exc.reason})"
        ) from exc
    if health.get("status") != "ok":
        raise SystemExit(f"Health check was not ok: {health}")

    caregivers = request("GET", "/api/v1/caregivers")["caregivers"]
    recipients = request("GET", "/api/v1/care-recipients")["care_recipients"]
    if not caregivers or not recipients:
        raise SystemExit("Seed data is missing. Refusing to invent ids.")
    asha = next((item for item in recipients if item["name"] == "Asha tai"), None)
    if asha is None:
        raise SystemExit("Asha tai was not in the care-recipient list.")
    caregiver = caregivers[0]

    draft = request(
        "POST",
        "/api/v1/handovers/drafts",
        {
            "caregiver_id": caregiver["id"],
            "care_recipient_id": asha["id"],
            "transcript": TRANSCRIPT,
        },
    )
    fluids = _observation(draft, "fluids")
    if fluids.get("quantity_text") != "one glass":
        raise SystemExit(f"Draft did not keep one glass: {fluids}")
    if _state(draft, "bathroom") != "not_recorded":
        raise SystemExit("Walking support was recorded as a bathroom visit.")

    corrected = request(
        "POST",
        f"/api/v1/handovers/{draft['id']}/corrections",
        {"transcript": "Change one glass to two glasses.", "expected_revision": draft["revision"]},
    )
    handover = corrected["handover"]
    if not corrected.get("applied"):
        raise SystemExit("Correction was not applied.")
    updated = _observation(handover, "fluids")
    if updated.get("quantity_text") != "two glasses":
        raise SystemExit(f"Water quantity was not updated: {updated}")
    if "khichdi" not in _observation(handover, "meals").get("source_wording", ""):
        raise SystemExit("The meal was lost during the water correction.")

    confirmed = request(
        "POST",
        f"/api/v1/handovers/{handover['id']}/confirm",
        {"revision": handover["revision"], "confirm": True},
    )
    if confirmed["status"] != "confirmed" or confirmed["id"] != draft["id"]:
        raise SystemExit(f"Confirmation did not save the same handover: {confirmed['id']}")

    saved = request("GET", f"/api/v1/handovers/{confirmed['id']}")
    if saved["status"] != "confirmed":
        raise SystemExit("Saved handover is not confirmed.")
    if _observation(saved, "fluids").get("quantity_text") != "two glasses":
        raise SystemExit("Saved handover does not contain two glasses.")

    latest = request("GET", f"/api/v1/care-recipients/{asha['id']}/handovers/latest")
    if latest["id"] != saved["id"]:
        raise SystemExit("Latest confirmed handover is not the one just saved.")

    water = request(
        "POST",
        f"/api/v1/care-recipients/{asha['id']}/questions",
        {"question": "Unhone kitna paani piya?"},
    )
    bathroom = request(
        "POST",
        f"/api/v1/care-recipients/{asha['id']}/questions",
        {"question": "Did she use the bathroom?"},
    )
    if water.get("information_status") != "recorded" or "two glasses" not in water.get("answer_text", ""):
        raise SystemExit(f"Water answer was not grounded in the saved handover: {water}")
    if water.get("handover_id") != saved["id"] or not water.get("observation_ids"):
        raise SystemExit(f"Water answer was not tied to the saved handover: {water}")
    if "one glass" in water.get("answer_text", ""):
        raise SystemExit("Water answer still reports one glass.")
    if bathroom.get("information_status") != "not_recorded" or "does not mention" not in bathroom.get("answer_text", ""):
        raise SystemExit(f"Unrecorded bathroom answer was wrong: {bathroom}")
    if "support" in bathroom.get("answer_text", ""):
        raise SystemExit("Bathroom answer used the walking-support observation.")
    print("Smoke test passed.")
    print(f"handover_id={saved['id']} revision={saved['revision']}")
    print(f"water={water['answer_text']}")
    print(f"bathroom={bathroom['answer_text']}")


def _observation(handover: dict, category: str) -> dict:
    for item in handover["categories"]:
        if item["category"] == category and item["observations"]:
            return item["observations"][0]
    return {}


def _state(handover: dict, category: str) -> str:
    for item in handover["categories"]:
        if item["category"] == category:
            return item["state"]
    return ""


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - operator-facing failure
        raise SystemExit(f"Smoke test failed: {exc.__class__.__name__}: {exc}") from exc
