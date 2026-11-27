# Hackathon checklist

- [x] Root Docker Compose file; web published on port 3000.
- [x] Starts without `.env` and without AI credentials; `.env.example` included.
- [x] Database persisted in a named Docker volume; demo records seed only when products are absent.
- [x] Working API and Expo Router web/mobile source.
- [x] Product management, manual sale/purchase preview and confirmation, customer/supplier balances, expenses, history and summary reports.
- [x] Typed command parsing creates a draft; AI transcription reports missing-key state.
- [x] Confirmation key prevents duplicate transaction commits; stock check is repeated before commit.
- [x] Backend tests and pitch/demo documents.
- [x] Expo Audio recording UI and Groq transcription endpoint; test actual microphone/transcription on Android.
- [ ] Regional language recognition evaluation and tested manual translation strings.
- [x] Customer collection and supplier payment confirmation workflows.
- [ ] Test Expo Audio microphone permission and transcription on Android and web.
- [ ] Offline persistent outbox and synchronization.
- [x] UI flow represented for the 16 screens in the supplied reference image.
- [ ] Manually click through onboarding and all 16 reference flows in browser and on Android.
- [ ] Remaining screens and workflows from the larger master prompt.
- [ ] Integrate NativeWind/Reanimated if retaining the requested styling/animation stack.
- [ ] Expo device/web/browser run and clean-clone Docker verification.
- [ ] Team to capture real product screenshots, record a <=3 minute YouTube demo, create text-readable pitch PDF and publish public GitHub repository.
- [x] Session handoff source and DOCX; update it at every AI session end.

Original implementation code is in `backend/app/main.py`, `app/index.tsx`, `lib/api.ts`, and deployment/config files. Team members should review and make their own documented contributions; generated packages and lockfiles are not original code.
