# Architecture

**Expo → same-origin Nginx proxy (web) or configured LAN URL (native) → FastAPI → SQLite.**

1. Manual forms and optional audio produce a proposed operation. Groq receives audio or limited text/catalog context, never database credentials. A local parser handles a defined subset of commands.
2. The backend resolves entities, validates values, calculates integer paise and creates an expiring draft. Draft metadata may be stored; no financial records are posted. A hash ties review to the relevant stock, pricing and ledger state.
3. Explicit confirmation enters the single-writer transaction engine. Stock, transaction items, inventory cost, account entries, payments, expense records and audit entries are committed together. Moving weighted-average costs are stored at sale time. A stale preview returns a new draft if the request is still valid. Reversals are linked audit records with their own review and stale-state checks.
4. Reports use completed ledger data and Asia/Kolkata boundaries. Sales are distinct from collections; purchases are not operating expenses; cash and UPI are separate. UPI is not bank-verified.
5. Native Expo SQLite and web IndexedDB cache selected reads and hold local drafts. Synchronization validates a fresh server preview and uses a stable client operation ID. A conflict is kept visible rather than silently modifying the operation.

Alembic owns the schema. An existing compatible unversioned v2 database is baselined, and older prototype tables are rejected rather than overwritten. The Compose volume is persistent. Run Uvicorn with one worker for this prototype; locking coordinates financial mutations within that process.

**Privacy boundary:** Local demo only, no auth or tenant isolation. Use synthetic data when sharing. Groq receives commands only when configured. Keep its key server-side. The web application does not cache a service-worker app shell.
