# FirstSignal

> "Your phone may not survive the crash. Your alert will."

Road Safety Hackathon 2027 (IIT Madras CoERS), theme: emergency care for crash victims.
A free Android app + Python server that turns a two-wheeler crash into a ready rescue plan.
**All emergency services (108, police, hospitals) are SIMULATED. Not for real use.**

Spec: [docs/FirstSignal-PRD-v0.2.pdf](docs/FirstSignal-PRD-v0.2.pdf)

## Problem
Help is delayed when nobody knows about the crash, the rider cannot call, and the rescue has no location, severity or hospital plan. The phone often breaks, so the alert must go out first.

## How it works
1. **Ride mode** arms after 30 s above 15 km/h.
2. **First signal**: on a hard impact (>= 4 g for 30 ms, or > 300 deg/s with >= 2.5 g) the phone immediately sends the last 10 s of speed, location, peak force and rotation. The server opens an incident and starts its own timer.
3. **Confirmation** (10 s): fast before, stopped 5 s, phone still. The server re-checks every threshold itself.
4. **Severity** (Low/High/Critical) from a model trained on synthetic data.
5. **Rider response**: 2-minute alarm, "I'm OK" cancels, heartbeat every 10 s.
6. **Escalation** to the mock help centre/police: countdown ends, heartbeat lost 30 s, Critical (at once), or phone silent 30 s (flagged UNVERIFIED).
7. **Dispatch**: dashboard card, hospital pre-alert, helpers within 2 km get location + 5 first-aid steps.
8. **Voice companion** with fixed first-aid steps (English, Hindi; Odia on screen only).
9. **Outcome** recorded by the operator (helped / false alarm / no one found).

## Run it
Needs Python 3.10+.
```bash
python -m venv .venv && .venv/Scripts/python -m pip install cryptography scikit-learn numpy   # Linux/macOS: .venv/bin/pip
bash tools/run_demo.sh          # 7 replay scenarios + unit tests
python -m server.app            # dashboard at http://127.0.0.1:8080, prints operator token once
python tools/live_demo.py critical   # (second terminal) drive the live server: critical|high|destroyed|cancel|pothole
python model/train_severity.py  # retrain model -> model/severity_model.json, metrics.json
```
The server itself only needs `cryptography` (Fernet). scikit-learn/numpy are for training only.

## Layout
| Path | Purpose |
|---|---|
| `config/thresholds.json` | Every threshold (FR-30) |
| `server/` | api, incidents (engine), security (HMAC), store (Fernet), severity, dashboard.html |
| `model/` | training script, exported JSON model, metrics |
| `tools/` | `replay.py` (7 scenarios), `run_demo.sh` |
| `app-android/` | Kotlin app draft (**never compiled**, see its README) |

## Results (honest)
- **7/7 replay scenarios pass** (`tools/run_demo.sh`): critical no answer, high countdown, phone destroyed (heartbeat lost), pothole false alarm (+ hard brake rejected), unverified silent phone, rider "I'm OK" cancel, fake/replayed alert.
- **Severity model**: ~83% accuracy on a *held-out synthetic* set, Critical recall ~83% (94 of 566 Critical cases scored High). Labels come from a hand-written rule, so this measures fit to our own assumptions, not injury outcomes. See `model/metrics.json`.
- **Not measured**: on-device latency (NFR-01 target 3 s), real rider data, real false-alarm rate.
- **Not built / known gaps**: Android app compiled and tested on a phone, offline alert queue, Keystore, certificate pinning, TLS, key management, Play Integrity, Vosk wiring for voice cancel, per-mount calibration, Odia speech (no offline model found), external ASVS/MASVS review.
- Hospitals in `config/hospitals.json` are fictional samples.

## Data and privacy
Synthetic data only. Server stores incidents, audit trail, dispatch log, helper location and device secrets encrypted at rest (Fernet). Helper locations count only if updated within 10 minutes; opt-out deletes them. An hourly purge job drops stale helper locations, old nonces and closed incidents older than 30 days (`retention` in the config; an assumption).

## Links and team
Demo video: _TODO_ · Pitch deck: _TODO_ ([outline](docs/pitch-outline.md)) · Team roles: _TODO_

Licence: MIT. Map data: OpenStreetMap contributors (ODbL) when real data is used.
