# Round 2 checklist

| Phase | Status |
| --- | --- |
| Foundation | Expo SDK 54, TypeScript, FastAPI, SQLite, Alembic, Compose and a seeded demo implemented. Public repository visibility verified. |
| Financial engine | Backend integration suite covers all five acceptance events, exact totals, stock, ledger, rollback, idempotency, and reversals. |
| Manual app | Catalog, sales, purchases, Khata, payments, expenses, stock adjustment, history, and reports are connected to `/api/v1`. |
| Voice and AI | Voice verified end to end on the Pixel 10 Pro emulator: device microphone → Groq Whisper → Groq intent → preview → confirmed sale, with spoken feedback measured on the audio output. Seven voice defects fixed (permission prompt hidden behind the sheet, Groq `json_validate_failed` from an exhausted reasoning-token budget, no auto-understand after speaking, one error message for three faults, a missing key blocking recording, an incomplete party list that made the model invent supplier names, and a non-repeatable browser suite that consumed the demo stock), plus a stale browser bundle that hid the shared error banner until the stack was rebuilt. Real multilingual audio and regional TTS are still unverified. |
| Offline | Native SQLite and IndexedDB cache/outbox implemented. Queued operations always need a fresh server preview before their first confirmation. Browser reload while offline is out of scope. Native offline QA remains. |
| UI parity | Five primary positions plus secondary navigation and deep-linked detail/history routes. Not all 26 surfaces have their own route. Localization is partial. NativeWind and Gifted Charts are not used. |
| Submission | Compose startup, reproducible demo, text-readable pitch deck and documentation. Team still needs to review and push final sources, record/upload the ≤3 minute video, and submit. No deployment claimed. |

## Before submission

- [ ] Rotate the Groq key shared in chat. Configure the replacement as a server secret only.
- [x] Launch the native app in the Pixel 10 Pro emulator; verify permission denial recovery and the typed ₹98 sale through confirmation.
- [x] Verify the live voice path on the emulator: microphone → Whisper → intent → preview → confirmed sale, plus spoken feedback.
- [ ] Verify audio capture, regional speech and offline reconnect on real hardware.
- [x] Rehearse the five transactions on a fresh demo volume. No-key startup and display verified on a separate stack, and `POST /api/v1/demo/reset` (Settings → "Reset demo data") returns the shop to its opening state between rehearsals.
- [ ] Have real speakers try Tamil, Hindi, Telugu, English and mixed commands; record misrecognitions and correctable transcripts.
- [ ] Confirm public GitHub code is the build being judged, document team-authored contributions, attach the PDF and public/unlisted video, and submit once.

Not complete: full UI translations and regional spoken responses, independent route for every surface, editing/replacing conflicted offline drafts, manual backdated payments, Jest/React Native Testing Library device-component coverage (Playwright covers the browser workflows), production security, and optional deployment.
