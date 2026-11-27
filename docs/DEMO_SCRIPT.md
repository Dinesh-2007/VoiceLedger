# Three-minute demo script

1. **0:00–0:25 — The problem:** Show the shop dashboard and explain that stock, customer credit and daily totals are often kept in separate notebooks.
2. **0:25–0:55 — Voice entry:** Open Voice command and enter “Sold 2 kg sugar and 1 tea to Ramesh on credit.” The local parser identifies a multi-item draft; no records have changed yet.
3. **0:55–1:25 — Review:** Open the draft, inspect Sugar at ₹44/kg and Tea at ₹10/packet, Ramesh account and ₹98 total. Confirm the transaction.
4. **1:25–1:55 — Connected records:** Show inventory reduced by 2 kg, Ramesh's Khata increased by ₹88, and the transaction in recent activity. Explain that the backend performs the calculation and confirmation is required.
5. **1:55–2:20 — Collection and costs:** From Khata, receive ₹50 from Ramesh by UPI, review the balance change and confirm. Then add an expense and show it in reports.
6. **2:20–2:45 — Reports and resilience:** Show data-derived totals. Explain that Groq transcription/AI needs a key, while the app and manual entry start without one.
7. **2:45–3:00 — Close:** VoiceLedger connects one shopkeeper instruction to inventory, transaction and customer ledger updates.

For the no-key demo, type the command because Groq transcription needs a server API key. Audio capture is implemented; transcription reports the missing key clearly. The backend local parser still understands the typed English command.
