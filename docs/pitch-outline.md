# Pitch deck outline (10 slides max)
1. Title + line: "Your phone may not survive the crash. Your alert will."
2. Problem: three delays (unknown crash, rider can't call, no plan).
3. Idea: send first, confirm after (first signal with last 10 s).
4. Flow: ride mode, impact, confirm, severity, alarm, escalate, dispatch (diagram from README).
5. Escalation rules: countdown, heartbeat lost, Critical at once, silent = UNVERIFIED.
6. Dashboard card (screenshot: severity, hospital ETA, "not responding since mm:ss").
7. Voice companion: fixed first-aid steps, offline, English/Hindi, Odia on screen.
8. Fake-alert and false-alarm protection: HMAC + nonce, server re-check, pothole/brake replay.
9. Results incl. failures: 7/7 replay, synthetic-only model, what is not measured/built.
10. Next steps + team + licence (MIT, free tools only).

# Demo video (< 2 min) plan
Terminal: `bash tools/run_demo.sh` (30 s) -> dashboard with a replayed crash (45 s, run `python -m server.app`, then POST a replay or show the card) -> phone clip once the app builds (30 s).
