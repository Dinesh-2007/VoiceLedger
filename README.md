# VoiceLedger — Speak. Track. Grow.

VoiceLedger is a voice-first shop ledger prototype for small retailers. The Expo app is shared across Android, iOS and web, with a FastAPI + SQLite backend. Financial amounts are calculated by deterministic backend code; every sale and purchase is previewed and explicitly confirmed before it changes records.

## Start with Docker

```sh
git clone REPOSITORY_URL
cd VoiceLedger
docker compose up --build
```

Open [http://localhost:3000](http://localhost:3000). No `.env` or API key is needed. The database is stored in the `voiceledger-data` volume and receives a small, idempotent demo shop on first start. API docs are at [http://localhost:3000/api/docs](http://localhost:3000/api/docs).

## What works

- Dashboard with sales, estimated gross profit, customer/supplier balances and low-stock count, calculated from SQLite records.
- Product inventory, product creation, manual sale and purchase drafts, transaction history, customer Khata, expenses and reports.
- Sale/purchase preview followed by an explicit confirmation request. Stock and balance updates run atomically; insufficient stock and duplicate idempotency keys are rejected.
- Customer collections and supplier payments also have preview/confirmation steps and update the matching Khata balance.
- Local command parser for a useful subset of English sale, purchase and inventory requests. It creates a draft and asks the user to review it; it never writes a transaction directly.
- Cross-platform audio recording through Expo Audio. Audio transcription and structured intent extraction use optional Groq services; set `GROQ_API_KEY` on the backend to enable them. Without it, transcription returns a clear configuration error while manual workflows remain usable.
- English, Hindi, Tamil, Telugu and mixed-language command examples; UI copy currently defaults to English.

## Architecture

```text
Expo Router app ── REST /api ── FastAPI ── SQLAlchemy ── SQLite volume
       │                           │
       └─ local command parser     └─ optional Groq speech/intent providers
```

The AI layer only returns validated structured intent. It has no database write path. `POST /api/transactions/preview` validates a draft and computes totals; `POST /api/transactions/{id}/confirm` is the only transaction commit path. A confirm idempotency key prevents accidental repeated submissions.

## Local development

Backend:

```sh
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Expo (from repository root):

```sh
npm install
npm run start       # Expo Go / device
npm run web         # web dev server
```

For a physical phone, set `EXPO_PUBLIC_API_URL` to the computer's LAN address, such as `http://192.168.1.20:8000/api`. Docker web uses relative `/api` requests through Nginx.

## Voice provider configuration

Copy `.env.example` if desired. `GROQ_API_KEY` is server-only. `GROQ_TRANSCRIPTION_MODEL` and `GROQ_INTENT_MODEL` can override defaults. Groq is an optional replaceable provider; it is not represented as the official Wispr Flow API. The parser fallback handles a limited English command subset and clearly marks unsupported phrases for manual entry.

## Tests

```sh
cd backend && python -m pytest
npm run typecheck
```

The backend tests cover no-key startup, seeded data, the ₹98 multi-item credit sale, collection confirmation, inventory updates, duplicate confirmations and insufficient stock. Native microphone behavior, offline synchronization, regional speech recognition quality and device permission behavior still need device testing. This is a hackathon prototype, not production accounting software: it has no authentication, tenant isolation, cloud sync, GST compliance or verified payment integration. Do not enter real customer data into a publicly exposed instance.

## Demo and submission assets

- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md): three-minute ₹98 credit sale walkthrough.
- [`docs/PITCH_DECK_OUTLINE.md`](docs/PITCH_DECK_OUTLINE.md): required pitch sections and market research placeholders.
- [`docs/HACKATHON_CHECKLIST.md`](docs/HACKATHON_CHECKLIST.md): current readiness and outstanding team work.
- [`docs/VOICELEDGER_SESSION_HANDOFF.docx`](docs/VOICELEDGER_SESSION_HANDOFF.docx): current state and next-session instructions. Its maintained source is `docs/VOICELEDGER_SESSION_HANDOFF.md`.

## Session handoff rule

Before ending each AI development session, append its date, changes, verification results, blockers, and the exact next step to `docs/VOICELEDGER_SESSION_HANDOFF.md`, then regenerate the DOCX:

```sh
cd backend
. .venv/bin/activate
pip install -r ../docs/requirements.txt
cd ..
python scripts/update_handoff_docx.py
```

Keep prior dated entries in the session log so a later AI session can resume without losing project history.

## Known gaps

- All 16 screens in the supplied image now have a connected UI flow, including first-run onboarding, editable shop profile, language selection, permission choice, voice command, confirmation/success, product detail/edit, alerts and settings. Expo export and TypeScript checks pass, but the click-through flow still needs manual browser/device verification.
- The larger master prompt's remaining screens and deeper workflows, regional UI translations, offline write queue/synchronization, charts, and production audit/reversal flows remain future work.
- Styling currently uses React Native `StyleSheet`; NativeWind and Reanimated are not wired in. Zustand and TanStack Query are used for client state and server cache.
- `npm audit` still reports 17 transitive Expo toolchain advisories (12 moderate, 5 high) after compatible fixes. Clearing all requires a major SDK/router upgrade; the current lockfile stays on SDK 54 and the Expo web export passes.
- The project is a local Git repository with no public GitHub remote. Add the team's repository URL, publish the source, record the demo video, and create the pitch PDF before submission.

## Stack

Expo SDK 54, Expo Router, TypeScript, React Native, Zustand, TanStack Query, Expo Audio, FastAPI, Pydantic, SQLAlchemy and SQLite. SDK 54 retains iOS Expo Go compatibility; Expo docs list SDK 55+ as unavailable in the App Store version of Expo Go. Recheck SDK compatibility before a release build.
