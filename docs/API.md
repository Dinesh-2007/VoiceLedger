# REST API

Base URL `/api/v1`; interactive reference at `/api/docs`, OpenAPI at `/api/openapi.json`.

- System: `/health`, `/capabilities`, `/dashboard`, `/alerts`, `/insights`.
- Shop/setup: `/shops` and `/shops/current`.
- Catalog/accounts: `/products`, `/products/{id}/movements`, `/customers`, `/suppliers`, party details and ledgers.
- Workflow: `POST /transactions/preview`, then `POST /transactions/confirm` with `draft_id`, `idempotency_key`, `confirmed: true`, and `expected_preview_hash`. A `STALE_PREVIEW` requires a new review. History and details are exposed under `/transactions`. Reversals similarly require `/transactions/{id}/reversal-preview` followed by `/transactions/{id}/reverse`.
- Voice: multipart `POST /voice/transcribe` (`audio`, optional `language`), `POST /voice/interpret` (`text`, optional `language`), and `POST /voice/clarify`. These return an answer, clarification or reviewable draft, not a posted transaction.
- Reports/exports: `/expenses`, `/reports/{sales,profit,cash-flow,inventory,expenses,receivables,payables}`, and `/export/{transactions,inventory,customer-ledger/{id}}`. CSV defaults to download; use `?format=json` for JSON.
- Offline: `/sync/push` and `/sync/status`; a commit requires explicit confirmation and a matching current review hash.
- Demo: `POST /demo/reset` restores the seeded shop to its opening stock and zero balances. It is refused with `403 DEMO_MODE_OFF` unless `DEMO_MODE` is on, and the Settings screen exposes it as "Reset demo data".

Amounts ending `_paise` are integer minor units. Dates in daily reports are shop-local. Errors use `detail.code` and `detail.message`, with additional fields when applicable.
