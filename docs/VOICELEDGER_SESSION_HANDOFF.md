# VoiceLedger — Session handoff

**Last updated:** 28 November 2026 · Asia/Kolkata

## Current state

VoiceLedger is a working single-shop hackathon prototype, not complete specification parity. The original 16-surface prototype was migrated to the versioned `/api/v1` backend and a shared preview/confirmation transaction engine.

- **Backend:** FastAPI, SQLite and Alembic; inventory, customer/supplier balances, expenses, cash and UPI, idempotency, stale preview handling, and linked reversals.
- **Interface:** Expo React Native, five primary navigation positions, manual forms, typed/recorded commands, transaction review and success, and deep-linked party/history/detail pages.
- **Offline:** Native SQLite and web IndexedDB cache and outbox. Confirm a fresh server review after reconnecting; local drafts are not posted totals.
- **Providers:** Groq Whisper Turbo and a configurable JSON LLM. The tested default is `openai/gpt-oss-20b`. An unconfigured installation can still use manual entry and the local text parser. Do not restore or reuse the key shared in chat; rotate it.

## Verified

- 68 backend tests passed, including the exact five-command scenario: ₹848 sales, ₹579 COGS, ₹269 gross profit, ₹500 expenses, −₹231 estimated operating profit, ₹48 customer due and ₹1,000 supplier payable.
- Seven Chromium integration tests passed against both the no-key and the keyed Docker build, four times in a row against the same volume. This workstation uses 3300 for VoiceLedger because Dokploy already occupies the documented default port 3000. Confirmed transactions survived API container replacement.
- TypeScript, Expo dependency compatibility, Web export, and Android bundle export passed.
- The native app runs on the `Pixel_10_Pro` Android emulator in Expo Go 54.0.8. Onboarding, all five tabs, Alerts, Settings, the manual sale sheet and the history/account/detail routes work, and microphone permission denial recovers cleanly.
- **The live voice path works.** Speech played into the emulator microphone was recorded by the app, transcribed by Groq Whisper and understood by Groq intent extraction; the preview showed ₹88 for 2 kg sugar and confirmation posted one `source: "voice"` sale with sugar at 18 kg. Spoken feedback was measured at −37 dB peak against a −91 dB silence baseline. See `docs/TESTING.md` for details.
- Eight defects were found and fixed: the permission prompt was hidden behind the voice sheet, Groq's `json_validate_failed` (an exhausted reasoning-token budget) silently downgraded every command to the local parser, the app needed an extra tap after speaking, one error message covered three different faults, a missing server key blocked recording outright, an incomplete party list let the model invent supplier names, the browser suite consumed the demo stock until it could no longer pass, and a stale browser bundle hid the shared error banner so the microphone guard failed against one image only.
- `POST /api/v1/demo/reset` (Settings → "Reset demo data") returns the shop to its opening stock and zero balances, so a demo or a test run always starts from the same numbers.
- Real multilingual audio on physical hardware is not yet verified.

## Resume here

1. Read `README.md`, `docs/TESTING.md`, and `docs/HACKATHON_CHECKLIST.md`. Work is in the current Git workspace; review changes before committing.
2. On a physical Android device, use a compatible Expo Go build and verify microphone capture, Tamil/Hindi/Telugu and mixed speech, corrections, offline reconnect, and spoken replies.
3. Review known gaps: complete UI translations, native test coverage, standalone routes for every surface, backdated payments, and editing conflicted drafts.
4. Record and upload the ≤3 minute demo using `docs/DEMO_SCRIPT.md`. Review the text-readable `docs/VOICELEDGER_PITCH.pdf`, verify the committed public GitHub revision, and submit once.
5. Update this Markdown and regenerate `docs/VOICELEDGER_SESSION_HANDOFF.docx` with `scripts/update_handoff_docx.py` at the end of the next session.
