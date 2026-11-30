# Frontend contract

SaathNote's browser UI captures speech, shows the recognised text, and reads `speak_text` aloud. This document is the contract for that UI. Base URL in local development is `http://127.0.0.1:8077`. Interactive docs are at `/docs`.

The API never receives audio. Do not add an upload, a recording blob, or a transcription request. If recognition fails, the UI retries in the browser and submits text only after the attendant can see it.

`speak_text` is an English sentence. It may quote the attendant's original words inside that sentence. The UI should pass `speak_text` to speech synthesis as-is. Do not translate it on the client in a way that changes a quantity or a negation.

## Voice states

The server does not store these states. The UI moves through them.

| State | UI behaviour | API |
| --- | --- | --- |
| `select_participants` | Load both lists. Speak each response's `speak_text`. The attendant picks one caregiver and Asha tai, or another recipient. This pick is not a login. | `GET /api/v1/caregivers`, `GET /api/v1/care-recipients` |
| `capture_handover` | Listen. Interim words stay separate from a finished phrase. Each finished phrase is sent at once and placed into the open draft. The draft is not confirmed by that request. | `POST /api/v1/handovers/drafts` for the first phrase, then `POST /api/v1/handovers/{id}/utterances` |
| `review_draft` | Render `categories`, unclassified lines, and ambiguities. Speak `speak_text`. | `POST /api/v1/handovers/drafts` |
| `clarify` | If `pending_clarification` is set, speak its `speak_text` and listen for one reply. | `POST /api/v1/handovers/{id}/clarifications` |
| `correct` | The attendant speaks a change. Send the current `revision` as `expected_revision`. | `POST /api/v1/handovers/{id}/corrections` |
| `read_summary` | Speak `speak_text` from the summary. This text is only the structured facts. | `GET /api/v1/handovers/{id}/summary` |
| `confirm` | Ask for an explicit yes. Send `confirm: true` and the revision just read. If `can_confirm` is false, do not send a confirmation. | `POST /api/v1/handovers/{id}/confirm` |
| `saved` | Show the confirmed handover. Speak its `speak_text`. | the confirm response, then `GET /api/v1/handovers/{id}` |
| `ask` | The incoming attendant speaks a question. Speak `speak_text`. | `POST /api/v1/care-recipients/{id}/questions` |
| `conflict` | Speak `error.speak_text`. Refetch the handover. Do not resend the old revision. | usually HTTP 409 |
| `error` | Speak `error.speak_text`. Leave the draft unchanged unless the response says a new revision. | 4xx or 5xx |

After every successful correction or clarification that changes the draft, replace the local revision with the revision in the response. A skipped missing-category question does not change the revision. Saying "don't know" does, because the summary now shows that the detail is unknown.

## Errors

Domain errors use one shape. Validation errors do not echo the submitted transcript.

```json
{
  "error": {
    "code": "revision_conflict",
    "message": "The handover is at revision 2. Confirm that revision.",
    "speak_text": "This handover changed. Review revision 2 before confirming.",
    "details": {"current_revision": 2, "provided_revision": 1}
  }
}
```

| HTTP | `error.code` | When it happens | What the UI does |
| --- | --- | --- | --- |
| 422 | `validation_error` | Malformed JSON, a bad UUID, or a field that fails schema checks | Speak `speak_text`. Ask for the field again. |
| 422 | `empty_transcript` | Blank transcript, correction, clarification, or question | Ask them to speak again. |
| 422 | `input_too_long` | Over the configured text limit | Ask for a shorter utterance. Defaults: transcript 4000, correction 1000, clarification 1000, question 500. |
| 413 | `payload_too_large` | Body larger than `SAATHNOTE_MAX_BODY_BYTES` (65536) | Do not retry the same body. |
| 404 | `not_found` | Unknown handover, caregiver, or recipient, or unknown path | Return to the participant list. |
| 404 | `no_confirmed_handover` | A question or latest-handover read before any confirmation | Say there is nothing confirmed yet. Do not answer from a draft. |
| 409 | `revision_conflict` | `expected_revision` or `revision` is stale | Refetch. Show `details.current_revision`. |
| 409 | `confirmed_immutable` | Edit or a mismatched confirm after confirmation | Speak the error. Offer to start a new draft. |
| 409 | `ambiguous_correction` | The change matches more than one observation | Speak the error. Show `details.candidates`. Retry with `observation_id`. |
| 409 | `unresolved_ambiguity` | Confirm while a material detail is still open | Speak the pending question. Do not invent an answer. |
| 409 | `no_pending_clarification` | Clarification posted when nothing is pending | Return to review. |
| 409 | `wrong_clarification` | `clarification_id` is not the pending one | Use `pending_clarification.id`. |
| 422 | `confirmation_required` | `confirm` is false | The attendant has not agreed. Do not save. |
| 422 | `material_detail_required` | "skip" on an ambiguous amount or contradiction | Ask again, or accept "don't know". |
| 422 | `correction_not_understood` | Correction was not a change, a removal, or a recognised fact | Offer the three forms below. |
| 422 | `clarification_not_understood` | Reply was neither a fact, an amount, skip, nor don't know | Ask again. |
| 422 | `target_not_found` | Change or removal did not match an observation | Say it was not found. Leave the draft as it is. |
| 403 | `demo_reset_disabled` | Reset called while the flag is false | Do not show reset in the normal attendant flow. |
| 500 | `internal_error` | Unexpected failure | Speak the generic line. Do not display a stack trace. |
| 503 | `database_unavailable` | Health check cannot query SQLite | The body is an `error` object, not the usual health object. |

Unknown routes also use this `error` object with code `not_found`.

## Lists

`GET /api/v1/caregivers`

```json
{
  "caregivers": [
    {
      "id": "33333333-3333-4333-8333-333333333333",
      "name": "Imran Shaikh",
      "shift_label": "Evening shift",
      "languages": ["hi", "mr"]
    },
    {
      "id": "22222222-2222-4222-8222-222222222222",
      "name": "Meena Deshmukh",
      "shift_label": "Day shift",
      "languages": ["en", "hi", "mr"]
    }
  ],
  "speak_text": "2 caregivers are available: Imran Shaikh, Meena Deshmukh."
}
```

`GET /api/v1/care-recipients` returns `care_recipients` with `id`, `name`, `description`, and `speak_text`. On a fresh database the only recipient is Asha tai, `11111111-1111-4111-8111-111111111111`.

## Create a draft

`POST /api/v1/handovers/drafts` returns 201 and the handover object.

```json
{
  "caregiver_id": "22222222-2222-4222-8222-222222222222",
  "care_recipient_id": "11111111-1111-4111-8111-111111111111",
  "transcript": "She ate half a bowl of khichdi, drank one glass of water, did not sleep in the afternoon, and needed support walking to the bathroom."
}
```

The handover object includes:

- `id`, `care_recipient_id`, `caregiver_id`, `care_recipient_name`, `caregiver_name`
- `status`: `draft` or `confirmed`
- `original_transcript`: the submitted text, unchanged by later corrections
- `revision`: starts at 1
- `created_at`, `updated_at`, `confirmed_at` (null until saved), all UTC ISO 8601
- `observations`: one row per extracted clause
- `categories`: all six categories, in a stable order, including those not recorded
- `unclassified`: clauses that were kept but not classified
- `ambiguities`: open or resolved material details
- `clarifications`: questions already asked
- `corrections`: audit events
- `pending_clarification`: the one question to ask now, or null
- `speak_text`: the fact summary, plus the pending question while the handover is a draft

An observation looks like this:

```json
{
  "id": "generated-uuid",
  "category": "fluids",
  "record_state": "recorded",
  "source_wording": "drank one glass of water",
  "extracted_wording": "drank one glass of water",
  "quantity_text": "one glass",
  "item_text": "water",
  "canonical_item": "water",
  "detail_status": "known",
  "attributes": {},
  "position": 1
}
```

`record_state` is `recorded` or `explicitly_did_not_happen`. `detail_status` is `known` or `unknown`. `extracted_wording` stays as first heard. `source_wording` is the current wording and is what summaries speak. `quantity_text` is omitted or null when the attendant did not give an amount. It is never a converted unit.

Category `state` is one of `not_recorded`, `recorded`, `explicitly_did_not_happen`, `unknown`, or `mixed`. For the English sentence above, bathroom is `not_recorded` even though mobility says the attendant needed support walking to the bathroom.

`attributes.time_context` is present when the clause named a part of the day, using the attendant's word (`afternoon`, `dopahar`, `dupari`, `दोपहर`, `दुपारी`).

## Clarifications

At most two missing-category questions are asked, one at a time, in this order: fluids, meals, rest/sleep, bathroom, mobility. "Other observations" is never prompted. A category that was stated, including an explicit "did not happen", is not prompted.

Missing-category replies:

- `skip`, `chhodo`, `rehne do`, `छोड़ो` — the category stays not recorded. Revision does not change.
- `don't know`, `nahi pata`, `mahit nahi`, `नहीं पता`, `माहित नाही` — the category is shown as unknown. Revision increments.
- A recognised observation — it is added. Revision increments.

A material ambiguity (an amount such as "one or two glasses", or two clauses that contradict) is asked before missing-category questions. It blocks confirmation. `skip` returns 422 `material_detail_required`. `don't know` keeps the original words and marks the detail unknown. A restated fact or a reply that is only an amount, such as "two glasses", updates that observation and does not convert the unit.

```json
{
  "response": "skip",
  "expected_revision": 1,
  "clarification_id": "optional-uuid-of-the-pending-question"
}
```

The success response is the handover. Speak its `speak_text`.

## Corrections

Send one of these shapes, with the revision currently on screen:

```json
{"transcript": "Change one glass to two glasses.", "expected_revision": 1}
```

```json
{"transcript": "Remove the water observation.", "expected_revision": 1}
```

```json
{"transcript": "She slept for one hour.", "expected_revision": 1}
```

If several observations match, the response is 409 `ambiguous_correction` and nothing changes. Retry with the chosen id:

```json
{
  "transcript": "Change one glass to two glasses.",
  "expected_revision": 1,
  "observation_id": "uuid-from-details-candidates"
}
```

A successful response:

```json
{
  "applied": true,
  "speak_text": "Handover for Asha tai ...",
  "handover": { "revision": 2, "status": "draft" }
}
```

`handover.original_transcript` is still the first transcript. `corrections` contains `revision_before`, `revision_after`, the correction text, a short summary such as "Updated fluids.", and `snapshot_before` / `snapshot_after`. Replacing sleep does not remove the meal. "Change one glass to two glasses" does not rewrite any other amount.

Confirmed handovers reject corrections with 409 `confirmed_immutable`.

## Summary and confirmation

`GET /api/v1/handovers/{id}/summary`

```json
{
  "handover_id": "uuid",
  "revision": 2,
  "status": "draft",
  "summary_text": "Handover for Asha tai, recorded by Imran Shaikh. Status draft, revision 2. Meals: recorded, words \"She ate half a bowl of khichdi\" (quantity half a bowl, item khichdi). ...",
  "speak_text": "the same text as summary_text",
  "categories": [],
  "unclassified": [],
  "unresolved_ambiguities": [],
  "can_confirm": true,
  "confirm_blockers": []
}
```

`summary_text` is built from the stored observations, not from a second invented paragraph. A missing category is the words "not recorded". An explicit negative quotes the clause and says "explicitly did not happen". Unknown details say "unknown" and quote the original words. Unclassified clauses are included so they are not dropped at confirmation.

`can_confirm` is false when `confirm_blockers` contains `unresolved_ambiguity` or `already_confirmed`. A missing category is not a blocker.

`POST /api/v1/handovers/{id}/confirm`

```json
{"revision": 2, "confirm": true}
```

The response is the confirmed handover. `confirmed_at` is set. `status` is `confirmed`. Repeating that same request returns the same id, the same `confirmed_at`, and the same `updated_at`. It does not create a second row. Sending a different revision after confirmation returns 409 `confirmed_immutable`. Sending an older revision while the draft has moved on returns 409 `revision_conflict`.

A pending missing-category question does not stop confirmation. On save it is marked `unanswered` and the category remains not recorded.

## Latest handover and questions

`GET /api/v1/care-recipients/{id}/handovers/latest` returns the confirmed handover with the latest `confirmed_at` for that recipient only. Drafts are invisible here. Another recipient's handovers are invisible here.

`POST /api/v1/care-recipients/{id}/questions`

```json
{"question": "Unhone kitna paani piya?"}
```

```json
{
  "answer_text": "The latest confirmed handover records water intake: words \"drank two glasses of water\", quantity two glasses, item water.",
  "speak_text": "The latest confirmed handover records water intake: words \"drank two glasses of water\", quantity two glasses, item water.",
  "handover_id": "uuid-of-the-latest-confirmed-handover",
  "care_recipient_id": "11111111-1111-4111-8111-111111111111",
  "observation_ids": ["uuid-of-the-fluids-observation"],
  "information_status": "recorded",
  "category": "fluids"
}
```

Supported questions are food, water, sleep, bathroom, mobility, who recorded the handover, and when it was confirmed. These match the English, Romanised Hindi, and Romanised Marathi examples "Did she sleep?", "Unhone kitna paani piya?", "Pani kiti pyalya?", and "Who recorded this?".

`information_status`:

| Value | Meaning |
| --- | --- |
| `recorded` | The confirmed handover states it. `observation_ids` point at those rows. Author and time use this status with an empty `observation_ids` list. |
| `explicitly_negative` | The handover says it did not happen. |
| `not_recorded` | The handover does not mention it. Water uses this sentence: "The previous handover does not mention water intake." Bathroom uses "The previous handover does not mention bathroom visits." |
| `unknown` | The attendant left the detail unknown, or the notes disagree. The answer quotes the words and does not choose a value. |
| `unsupported` | The question is outside the list above, or it asks for treatment. |

Medical example, for "Should I give her medicine?":

```json
{
  "answer_text": "SaathNote records observations and does not recommend treatment.",
  "speak_text": "SaathNote records observations and does not recommend treatment.",
  "information_status": "unsupported",
  "category": "medical_advice",
  "observation_ids": []
}
```

An unsupported non-medical question explains the supported scope and does not quote observations. `category` is null in that case.

Questions never read a draft and never read a different recipient, even if that other handover was confirmed more recently.

## Desk

The desk has two navigation items, Caregivers and Patients. `GET /api/v1/caregivers` includes `assigned_patients`. `GET /api/v1/care-recipients` includes `assigned_caregivers`. `GET /api/v1/caregivers/{id}` and `GET /api/v1/care-recipients/{id}` return one record in the same shape.

Opening a patient loads that patient's latest confirmed handover and, if this browser still has a draft for that same patient, the draft. A draft is never moved onto a different patient. If the attendant switches patient while a draft or unsent text exists, the desk asks them to keep or discard it. Discard calls `DELETE /api/v1/handovers/{id}` and only succeeds for a draft. A confirmed handover returns 409 `confirmed_immutable`.

## Spoken phrases

`POST /api/v1/handovers/{id}/utterances`

```json
{"transcript": "She ate lunch, drank one glass of water and slept for an hour.", "expected_revision": 1}
```

```json
{"duplicate": false, "handover": {}, "speak_text": ""}
```

`handover` is the full handover object. The revision increments when the phrase adds an observation or an unclassified line. A repeated phrase whose wording is already on the draft returns `duplicate: true` and the same revision, so a second speech-recognition result does not create a second observation. A stale `expected_revision` returns 409 `revision_conflict`. The response does not confirm the handover.

Questions, instructions, and conditionals come back in `unclassified` with a reason. The desk shows those under Needs clarification. Other unmatched lines stay under Unclassified. Both keep `source_wording`.

## Health

`GET /health`

```json
{"status": "ok", "database": "ok", "service": "SaathNote"}
```

## Demo reset

`POST /api/v1/demo/reset` has no body. It returns 403 unless the server was started with `SAATHNOTE_DEMO_RESET_ENABLED=true`. When it runs, it deletes the database contents and inserts the seed directory again. The attendant UI should not call it.

## Example session

Ids below are read from the list endpoints. The seed ids are only the initial ones.

```bash
curl -s http://127.0.0.1:8077/health
curl -s http://127.0.0.1:8077/api/v1/caregivers
curl -s http://127.0.0.1:8077/api/v1/care-recipients

curl -s -X POST http://127.0.0.1:8077/api/v1/handovers/drafts \
  -H 'content-type: application/json' \
  -d '{"caregiver_id":"'"$CAREGIVER_ID"'","care_recipient_id":"'"$RECIPIENT_ID"'","transcript":"She ate half a bowl of khichdi, drank one glass of water, did not sleep in the afternoon, and needed support walking to the bathroom."}'

curl -s -X POST http://127.0.0.1:8077/api/v1/handovers/$HANDOVER_ID/corrections \
  -H 'content-type: application/json' \
  -d '{"transcript":"Change one glass to two glasses.","expected_revision":1}'

curl -s http://127.0.0.1:8077/api/v1/handovers/$HANDOVER_ID/summary

curl -s -X POST http://127.0.0.1:8077/api/v1/handovers/$HANDOVER_ID/confirm \
  -H 'content-type: application/json' \
  -d '{"revision":2,"confirm":true}'

curl -s http://127.0.0.1:8077/api/v1/care-recipients/$RECIPIENT_ID/handovers/latest

curl -s -X POST http://127.0.0.1:8077/api/v1/care-recipients/$RECIPIENT_ID/questions \
  -H 'content-type: application/json' \
  -d '{"question":"Unhone kitna paani piya?"}'

curl -s -X POST http://127.0.0.1:8077/api/v1/care-recipients/$RECIPIENT_ID/questions \
  -H 'content-type: application/json' \
  -d '{"question":"Did she use the bathroom?"}'
```

`scripts/smoke_test.py` runs this session and checks the water answer says "two glasses" and the bathroom answer says the handover does not mention bathroom visits.

## What the frontend implements next

1. Microphone capture and browser speech recognition, with the transcript visible before submit.
2. Speech synthesis of `speak_text` and of `error.speak_text`.
3. The state machine above, including a single pending clarification and a hard stop on 409 until the handover is refetched.
4. Rendering of not recorded, explicitly did not happen, recorded, and unknown without filling gaps.
5. No audio upload, no treatment advice, and no use of a draft or of another recipient when answering questions.
6. Real authentication and recipient-level access before any real care data is used. Caregiver selection in this demo is only a label on the handover.
