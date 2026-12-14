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

## Commands
- Venv: `.venv/Scripts/python` (cryptography, scikit-learn, numpy)
- All checks: `bash tools/run_demo.sh` (7 replay scenarios + unittest)
- Server: `.venv/Scripts/python -m server.app --port 8080`
- Live demo: start server, then `python tools/live_demo.py critical|high|destroyed|cancel|pothole` (use `python -u` to see the operator token)
- Retrain: `.venv/Scripts/python model/train_severity.py` (then re-check scenario severities: HIGH/CRIT constants in tools/replay.py)

## Status
DONE: server, model, replay (7/7), dashboard, retention purge, live demo driver (checked over real HTTP). DRAFT, never compiled: app-android (no Android SDK here).
TODO: build/test app in Android Studio, demo video, deck, README links/team.

## Gotchas
- PRD says server/model/replay "exist"; the repo started empty so they were built here.
- `data/` (db, Fernet key, operator digest) is gitignored. Server stdout is buffered: operator token may not show until flush.
- Windows: use `python`, bash scripts via Git Bash. Smart App Control blocks unsigned exes.
- Odia: on-screen steps, no speech (R-05).
