# FirstSignal (road safety hackathon prototype)

Spec of record: `docs/FirstSignal-PRD-v0.2.txt` (FR-xx / NFR-xx / CON-xx ids). Cite FR ids in code and tests.
Deadline 20 Dec 2026. All dispatch is SIMULATED; label it so in UI and logs (NFR-08).

## Rules
- Free/open-source only; no paid keys. Server = Python stdlib + SQLite + `cryptography` (Fernet) only. Dashboard = plain HTML/JS, no CDN.
- Never hardcode thresholds: read `config/thresholds.json` (FR-30). Kotlin constants must mirror it.
- Server never trusts the phone's verdict: re-check every confirmation threshold (FR-08).
- Synthetic data only; document model limits honestly (FR-10).

## Layout
config/ server/ model/ tools/ app-android/ docs/  (see README)

## Commands (fill in as built)
- Test: `python -m unittest discover -s server -p "test_*.py"`
- Demo: `bash tools/run_demo.sh` (7 replay scenarios, PRD section 14)

## Build order
1. server: config, store (Fernet), security (HMAC, nonce), incidents (confirm/tick/escalate/cancel), severity
2. tools/replay.py + 7 scenarios (crash_critical_no_answer, crash_high_countdown, phone_destroyed_heartbeat_lost, false_alarm_pothole, unverified_phone_silent, rider_ok_voice_cancel, fake_alert_replayed_capture)
3. model/train_severity.py -> JSON export
4. dashboard.html
5. app-android (CrashDetector.kt, alarm, companion)
6. README results, demo video, deck

## Gotchas
- PRD says server/model/replay "exist" but the repo started empty; they are built here.
- Windows: use `python`, bash scripts via Git Bash. Smart App Control blocks unsigned exes.
- Odia: on-screen steps, no speech (R-05).
