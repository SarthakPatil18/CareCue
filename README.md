# SaathNote

SaathNote is a voice-first shift-handover service for home-care attendants. An outgoing attendant speaks observations about an elderly person. This API turns that recognised text into a structured draft, asks a few clarification questions, and saves the handover only after an explicit confirmation of the current revision. An incoming attendant can then ask about the latest confirmed handover.

The people in the seed data are fictional. This is a demo backend, not a production healthcare system, and it does not give medical advice.

## Voice boundary

The browser is responsible for the microphone, speech recognition, and text-to-speech.

This API accepts text. It does not accept audio, it does not transcribe speech, and it does not invent a speech-recognition confidence score. Responses that the interface should read aloud include `speak_text`. There is no audio-processing endpoint.

Spoken answers are English sentences that quote the attendant's words. The service does not translate a fact into another language.

The browser UI lives in `web/`. It captures speech with the Web Speech API when the browser provides it, shows the transcript, and posts that text here. Playback uses `speechSynthesis` on `speak_text`. There is still no audio upload.

## Run the interface and the API

Start the API:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
mkdir -p data
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8077
```

In another terminal, start the interface. It proxies `/api` and `/health` to the API, so the browser never calls a localhost backend URL:

```bash
cd web
npm install
npm run dev
```

Open `http://127.0.0.1:4178`. Enter SaathNote, pick a caregiver, and record or type a handover. `npm run build` typechecks and writes `web/dist`. `npm run preview` serves that build on the same port, with the same proxy.

`SAATHNOTE_SERVE_UI=true` makes the API serve `web/dist` on the same origin. Leave it false while the Vite dev server is running. Direct `/app` refresh works in both setups.

## Run with Docker

Docker builds the interface and serves it with the API.

From the repository root:

```bash
docker compose up --build
```

The service listens on `0.0.0.0:8077`. With the image build, that same origin opens the interface. SQLite is stored in the `saathnote-data` volume at `/data/saathnote.db`. Compose does not require a `.env` file. Demo reset stays off.

- Interface: `http://127.0.0.1:8077`
- Health: `http://127.0.0.1:8077/health`
- Interactive docs: `http://127.0.0.1:8077/docs`
- ReDoc: `http://127.0.0.1:8077/redoc`

`python3 -m app` starts the API using `SAATHNOTE_HOST` and `SAATHNOTE_PORT` (defaults `0.0.0.0` and `8077`). It does not build the interface. Configuration is read from the environment and, when present, `.env`. See `.env.example`. No API key is required.

## Tests

```bash
python3 -m pytest
python3 scripts/smoke_test.py
cd web && npm run lint && npm run build
```

Start the API before the smoke test. The script reads caregiver and recipient ids from the API, creates a draft, changes "one glass" to "two glasses", confirms that revision, reads the saved handover, and checks a water question plus a question about something the handover does not mention.

Override the target with `SAATHNOTE_BASE_URL` if the API is not on `http://127.0.0.1:8077`.

## Seed data

A fresh database contains:

| Record | Initial id |
| --- | --- |
| Care recipient Asha tai | `11111111-1111-4111-8111-111111111111` |
| Caregiver Meena Deshmukh, day shift | `22222222-2222-4222-8222-222222222222` |
| Caregiver Imran Shaikh, evening shift | `33333333-3333-4333-8333-333333333333` |
| One confirmed handover by Meena, for Asha tai | `44444444-4444-4444-8444-444444444444` |
| Patient Ramesh kaka, he/him, evening, assigned to Imran | `55555555-5555-4555-8555-555555555555` |
| Patient Lata bai, she/her, assigned to Meena, no confirmed handover | `66666666-6666-4666-8666-666666666666` |
| One confirmed handover by Imran, for Ramesh kaka | `77777777-7777-4777-8777-777777777777` |

Seeding runs once, at process startup, and is recorded in `app_meta`. A second marker, `demo_directory_v2`, adds Ramesh kaka, Lata bai, and the caregiver assignments on the next startup of an older database, then does not insert them again. Deleting a patient and restarting does not recreate that patient. `POST /api/v1/demo/reset` rebuilds the directory only when `SAATHNOTE_DEMO_RESET_ENABLED=true`.

Meena is assigned to Asha tai and Lata bai. Imran is assigned to Asha tai and Ramesh kaka. Ramesh kaka's saved handover says he drank two cups of tea and needed help walking. Lata bai has no confirmed handover.

The previous handover says Asha tai ate a small bowl of dal rice, drank one glass of water, and rested for one hour in the afternoon. It does not mention bathroom visits.

Clients should still call the list endpoints. Do not assume an id exists after a reset or a deletion.

## API outline

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Process and database health |
| GET | `/api/v1/caregivers` | Fictional caregivers and assigned patients |
| GET | `/api/v1/caregivers/{id}` | One caregiver |
| GET | `/api/v1/care-recipients` | Fictional patients and assigned caregivers |
| GET | `/api/v1/care-recipients/{id}` | One patient |
| POST | `/api/v1/handovers/drafts` | Parse a transcript into a draft |
| POST | `/api/v1/handovers/{id}/utterances` | Append one finished phrase without confirming |
| DELETE | `/api/v1/handovers/{id}` | Discard a draft |
| GET | `/api/v1/handovers/{id}` | Read a draft or confirmed handover |
| POST | `/api/v1/handovers/{id}/corrections` | Apply one correction |
| POST | `/api/v1/handovers/{id}/clarifications` | Answer the pending question |
| GET | `/api/v1/handovers/{id}/summary` | Read the confirmation summary |
| POST | `/api/v1/handovers/{id}/confirm` | Save the current revision |
| GET | `/api/v1/care-recipients/{id}/handovers/latest` | Latest confirmed handover |
| POST | `/api/v1/care-recipients/{id}/questions` | Ask about that handover |
| POST | `/api/v1/demo/reset` | Rebuild seed data when enabled |

Request and response examples, voice states, and error handling are in [docs/frontend-contract.md](docs/frontend-contract.md). Parser coverage and its limits are in [docs/parser-limitations.md](docs/parser-limitations.md).

## What a handover stores

A handover has an id, caregiver, care recipient, status (`draft` or `confirmed`), the original transcript, a revision number, structured observations, unclassified wording, ambiguities, clarification history, correction history, and created, updated, and confirmed timestamps. Timestamps are UTC and are returned as timezone-aware ISO 8601 with a `+00:00` offset.

Observation categories are meals (shown as Food / Meals), fluids, rest/sleep (shown as Rest / Sleep), bathroom, mobility, and other observations. Each category shown to the client is one of: not recorded, explicitly did not happen, recorded, unknown, or mixed. Amounts stay in the attendant's words. "One glass" is never rewritten as millilitres. A finished phrase is categorised by the parser on the server. Placing it updates the draft and does not confirm the handover.

## Security

- Selecting a caregiver is not authentication. A real deployment needs authentication, per-recipient authorisation, consent, encryption in transit and at rest, and a retention policy.
- There is no audio storage and no credential in the repository.
- CORS origins come from `SAATHNOTE_CORS_ORIGINS`. A wildcard is not enabled.
- Request bodies are size-limited. Text fields have their own limits. The defaults are 4000 characters for a transcript, 1000 for a correction or clarification, 500 for a question, and 65536 bytes for the body.
- Database access goes through SQLAlchemy. Client errors do not include stack traces or filesystem paths.
- Routine logs record ids, revisions, status codes, and character counts. They do not record transcript, correction, or question text.
- Confirmed handovers cannot be edited.
- Demo reset returns 403 unless `SAATHNOTE_DEMO_RESET_ENABLED=true`.

## Parser limits

The extractor is a deterministic word and phrase matcher for a bounded set of English, Romanised Hindi, Romanised Marathi, and Devanagari fixture phrases. It is not a general multilingual model. Unrecognised wording is kept on the handover and is not dropped. See [docs/parser-limitations.md](docs/parser-limitations.md).
