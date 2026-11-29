# VoiceLedger — Speak. Track. Grow.

```sh
git clone https://github.com/Dinesh-2007/VoiceLedger.git
cd VoiceLedger
docker compose up --build
```

Open **http://localhost:3000**. No `.env`, API key, account, or signup is required. Choose **Try Demo Shop**, select a language, and continue with manual entry. If 3000 is occupied, use `VOICELEDGER_PORT=3300 docker compose up --build` and open port 3300 instead.

VoiceLedger helps Indian kirana shopkeepers replace disconnected notebooks for inventory, customer credit, supplier payments, and expenses. Speak or type a command, review the proposed changes, then confirm. The same transaction engine handles manual and voice entry.

| Mobile-width dashboard | Transaction review |
| --- | --- |
| ![VoiceLedger dashboard](docs/screenshots/dashboard.png) | ![VoiceLedger showing a credit-sale preview and its stock and Khata effects](docs/screenshots/transaction-review.png) |

## What you can try

- **Home:** live sales, estimated operating profit, balances, collections, expenses, and recent activity.
- **Inventory and Khata:** products and stock movements, customers and suppliers, opening balances, ledger statements, and payments.
- **Transactions:** sales, purchases, expenses, adjustments, and supported reversals. Prices and totals are checked on the server. Stock and account changes commit together. UPI payments are recorded as reported, not bank-verified.
- **Voice:** Groq Whisper and structured intent extraction when configured; a local text parser when they are not. The local parser runs on the backend and still needs a connection to VoiceLedger.
- **Reports:** date filters, sales and profit trends, cash and UPI flows, current balances, inventory cost, and deterministic insights. Reported operating profit is not statutory accounting.
- **Offline:** previously loaded catalog, parties, recent activity, and dashboard are cached in native Expo SQLite or web IndexedDB. When preview fails for lack of connectivity, choose **Keep as offline draft**. In **Alerts**, review the fresh server preview after reconnecting before confirming. Pending and conflicting entries are labelled; they do not count in totals. The web shell does not support an offline cold start or refresh.

### Demo commands

From a fresh **Anand Kirana Store** installation, try these in order:

1. `Ramesh-ku 2 kilo sugar, oru tea packet, credit-la podu.`
2. `Bought 20 oil packets at 100 rupees each from Kumar Traders. Paid 1000 by UPI.`
3. `Sold 5 oil packets for 150 each, cash.`
4. `Paid 500 rupees electricity bill in cash.`
5. `Ramesh paid 50 rupees through UPI.`

Expected: **₹848 sales, ₹579 COGS, ₹269 gross profit, ₹500 expenses, −₹231 operating profit, ₹48 receivable, and ₹1,000 payable**. Cash: ₹750 in, ₹500 out. UPI: ₹50 in, ₹1,000 out. Sugar, Tea, and Oil finish at 18 kg, 9 packets, and 25 packets.

Other examples: `How much sugar is available?`, `Show low-stock products.`, `रमेश को दो किलो चीनी उधार दी।`, `ரமேஷுக்கு இரண்டு கிலோ சர்க்கரை கடனாக விற்றேன்.`, `రమేష్‌కు రెండు కిలోల చక్కెర అప్పుగా అమ్మాను.`

Demo data is seeded once; restarts do not reset it. Use a separate Compose project name, e.g. `docker compose -p voiceledger-fresh up --build`, for a fresh demo volume. Do not overwrite a database you want to keep. The old pre-v2 schema is detected but not imported automatically; back it up and use a fresh database.

## Optional Groq configuration

Copy `.env.example` to `.env`, set a **server-only** `GROQ_API_KEY` from [Groq Console](https://console.groq.com/keys), and rerun Compose so it picks up the environment. Never put keys in an `EXPO_PUBLIC_*` variable, source control, or a screenshot.

| Variable | Default |
| --- | --- |
| `GROQ_API_KEY` | empty; transcription unavailable, local text parser enabled |
| `GROQ_STT_MODEL` | `whisper-large-v3-turbo` |
| `GROQ_LLM_MODEL` | `openai/gpt-oss-20b`; override if needed |
| `DEMO_MODE` | `true`; set `false` on a fresh database for an empty shop setup |
| `VOICELEDGER_PORT` | `3000` |
| `EXPO_PUBLIC_API_URL` | `/api/v1` for Docker Web; set explicitly for devices |

Web microphone access requires localhost or HTTPS. Expo Audio uses MediaRecorder on web and the native recorder on iOS/Android. Transcripts are editable before interpretation. Recordings are sent to Groq when enabled; use synthetic demo records only. A microphone permission denial does not block text or manual entry.

## Local development and testing

**Backend** (Python 3.12 recommended):

```sh
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The API starts with Alembic migrations and persists records in SQLite. Swagger: [Docker](http://localhost:3000/api/docs) or [local backend](http://localhost:8000/api/docs). `DATABASE_URL`, `APP_TIMEZONE`, and `CORS_ORIGINS` are backend settings. See [Architecture](docs/ARCHITECTURE.md) and [API](docs/API.md).

**Expo** (Node 22 or compatible):

```sh
npm ci --legacy-peer-deps
npm run typecheck
npm run build:web
EXPO_PUBLIC_API_URL=http://localhost:8000/api/v1 npm run web
```

**Pixel / Android:** Put the phone and computer on the same LAN. Run `EXPO_PUBLIC_API_URL=http://<computer-lan-ip>:8000/api/v1 npm start`, then open the QR code in a compatible Expo Go build. Do not use `localhost` on the phone for a backend on the computer. For USB testing, enable USB debugging, unlock the device, accept the authorization dialog, and verify `adb devices -l`. See [Testing](docs/TESTING.md).

**Browser integration tests** (resets the demo shop before each test, so it is repeatable on a persistent volume):

```sh
npx playwright install chromium
VOICELEDGER_TEST_URL=http://localhost:3300 npm run test:web
```

The same reset is available in the app: **Settings → "Reset demo data"** restores the seeded opening stock and zero balances.

## Architecture and limits

`app/` and `components/` are Expo Router screens and React Native UI; `lib/` handles transport, local storage, sync, and translations. `backend/app/` contains FastAPI routes, provider adapters, SQLite models, and the transaction engine. `backend/migrations/` holds database revisions. `deploy/` and Compose serve the Expo web build and proxy requests; `docs/` contains submission and testing material.

This is an unauthenticated single-shop hackathon prototype. Do not put it on the open internet with real customer data or an unrestricted provider key. Regional text parsing covers representative commands; UI translation is partial; native microphone, regional speech accuracy, and native offline behavior require physical-device QA. Some screens use shared forms and overlays rather than separate routes. The UI uses React Native StyleSheet and accessible bar views rather than NativeWind or Gifted Charts. See the [submission checklist](docs/HACKATHON_CHECKLIST.md) for remaining work.

## Demo and submission

- [Three-minute demo script](docs/DEMO_SCRIPT.md) · [Pitch outline](docs/PITCH_DECK_OUTLINE.md) · [Pitch deck](docs/VOICELEDGER_PITCH.pdf)
- The public repository and Docker launch are separate from submitting the project. A team member still needs to push/review the final commit, record and upload the video, and submit the links.
- Suggested team contributions: collect real speaker test clips with consent, verify multilingual recognition on the Pixel, review test cases, and document original contributions accurately.
