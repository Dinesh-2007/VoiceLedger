# Testing

## Automated

- `cd backend && python -m pytest -q` runs the API on isolated temporary SQLite databases. The acceptance scenario sends the five exact commands through the keyless text fallback, previews each, confirms each, and verifies the financial and inventory outcomes. No network calls are required.
- `npm run typecheck` and `npx expo install --check` check TypeScript and Expo SDK dependencies.
- `npm run test:web` uses Playwright against a running Docker demo. The suite asserts whichever parser is active, so the same tests pass against a no-key build (local text parser) and a keyed build (Groq interpretation). Override `VOICELEDGER_TEST_URL` if needed. Each test calls `POST /api/v1/demo/reset` first, so the suite is repeatable against a persistent Docker volume instead of consuming the demo stock; the same reset is available in the app under Settings → "Reset demo data".

## Pixel 10 Pro test plan

1. Enable USB debugging, unlock the phone, plug in a data-capable USB cable, and accept the authorization dialog. Confirm `adb devices -l` lists an authorized device. At implementation time ADB listed none.
2. Run Expo Go against the LAN-accessible API URL from the README. Verify onboarding and the manual sale/credit/payment screens.
3. With a fresh server key, record the ₹98 command. Check denial/retry, transcript correction, stock and balance preview, and success speech. Test separate English, Tamil, Hindi, Telugu and code-mixed samples with consent.
4. After loading catalog and Khata online, disconnect, save a local draft, reconnect, inspect the new server preview and confirm. Verify duplicate retry does not create a second entry.

## Docker checks

Run from the repository root without `.env` or a key. Check `/`, `/api/v1/health`, `/api/docs`, a transaction detail URL after browser refresh, then recreate the API container and check saved data. The default is 3000; the development host has Dokploy listening there, so its QA instance uses 3300.

## Recorded QA

- 68 backend tests passed, including all five acceptance commands and exact paise values.
- Seven Chromium flows passed against both the keyed and the no-key build: a small-viewport typed Tanglish credit sale and detail refresh, a manual desktop-width cash sale, a persistent offline draft round-trip, an inventory viewport check, a Settings-driven demo reset, the home voice card's microphone guard, and a recent-activity row with its payment method. The suite was run four times against the same Docker volume to confirm it is repeatable.
- Live Groq through the Docker build resolved `Bought 20 kg rice from Kumar supplier` to the seeded supplier **Kumar Traders**, `Sold 2 kg sugar to Ramesh on credit` to the customer **Ramesh**, and `I paid Ramesh 50 rupees cash` to a customer payment — all three as complete drafts with no clarification.
- No-key build confirmed: `/voice/transcribe` returns `503 STT_NOT_CONFIGURED` with an actionable message, `/voice/interpret` still returns a correct ₹98 draft from the deterministic local parser, and the app shows "Voice transcription is not set up on the server yet" instead of failing.
- Confirmed transaction count was unchanged after replacement of the Docker API container with the same SQLite volume.
- Expo Web and Android bundles exported.

## Native Android verification (Pixel_10_Pro AVD, Android API 37, Expo Go 54.0.8)

- Onboarding, all five tabs, Alerts, Settings, the manual sale sheet, the transaction-history route, the account route and the transaction-detail route all render and work.
- Microphone permission denial shows a recovery message and manual onboarding continues.
- **Voice works end to end.** A synthetic English command was played into the emulator microphone, recorded by the app, uploaded to the server, transcribed by Groq Whisper and understood by Groq intent extraction. The preview showed `2 kg Sugar × ₹44 = ₹88`, and after confirmation the API returned one `source: "voice"` sale, 18 kg sugar remaining, and ₹88 collected in cash. [Voice preview](screenshots/pixel-10-pro-voice-preview.png) · [Voice confirmed](screenshots/pixel-10-pro-voice-confirmed.png)
- Spoken feedback was measured at the emulator's audio output: digital silence at −91 dB baseline versus −37 dB peak while the app read back a draft preview.
- The typed Tanglish command showed a ₹98 credit sale with no writes until confirmation; after confirmation the API showed one sale, 18 kg sugar, 9 tea packets and ₹98 due. [Native review](screenshots/pixel-10-pro-review.png)

## Voice defects found and fixed

Eight defects were found while testing voice on the emulator and in the browser.

1. **The permission prompt was hidden behind the voice sheet.** The microphone permission was requested after the sheet opened, so the Android dialog rendered underneath it and the button looked dead. The permission is now requested before the sheet opens, with an "Opening the microphone…" state and an "Open phone settings" action when access is denied.
2. **Groq silently rejected most intent calls.** `openai/gpt-oss-20b` is a reasoning model; its hidden reasoning tokens consumed the 700-token budget, so Groq answered `400 json_validate_failed` and every command quietly fell back to the local parser. The request now uses `max_tokens: 2048` and `reasoning_effort: "low"`, retries once on 429/5xx, and reports provider failures in `provider_note` instead of pretending nothing happened.
3. **The app required an extra tap after speaking.** The transcript is now understood automatically, and the transcript stays in the box so it can be corrected.
4. **One error message covered three different faults.** "Groq API key not configured, or server unavailable" now distinguishes an unreachable server from a server without a key.
5. **A missing server key blocked recording entirely.** The key is read only on the server; `.env` is git-ignored, and the no-key path is covered by the backend and Playwright suites.
6. **The model was only shown one customer or supplier.** The prompt listed just the party already detected in the transcript, so the model invented names it could not have known — "Bought 20 kg rice from Kumar supplier" became a supplier called "Kumar Supplier" instead of the seeded "Kumar Traders", and the command dead-ended in a clarification. The complete party lists are now sent, the prompt asks for an exact listed name, and a unique first-word match ("Kumar" → "Kumar Traders") resolves a shortened name to the saved account.
7. **The browser suite was not repeatable.** Repeated runs consumed the demo stock until the seeded Tea and Sugar reached zero and later runs failed for the wrong reason. `POST /api/v1/demo/reset` now restores the opening state, the Playwright suite resets before every test, and Settings exposes the same action for a demo.
8. **A stale browser bundle hid the error banner.** The no-key container had been built before the shared error banner was added, so the Home voice card set the "not set up on the server yet" message in state but never rendered it, and the guard test failed against that image only. Rebuilding the stack (`docker compose up --build`) fixed it; the suite now passes on both builds.

## Still unverified

- Real regional speech (Tamil, Hindi, Telugu and code-mixed) has not been recorded on a physical phone; only synthetic English clips have been transcribed end to end.
- Regional spoken replies are not implemented; responses are read out in English only.
- Physical-device microphone, speaker and offline reconnect behaviour are unverified.
