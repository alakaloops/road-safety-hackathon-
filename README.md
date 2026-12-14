# FirstSignal

> "Your phone may not survive the crash. Your alert will."

Road Safety Hackathon 2027 (IIT Madras CoERS) prototype. A two-wheeler crash alert system:
Android app + Python server + dashboard. **All emergency services are simulated. Not for real use.**

Spec: [docs/FirstSignal-PRD-v0.2.pdf](docs/FirstSignal-PRD-v0.2.pdf) (text: [docs/FirstSignal-PRD-v0.2.txt](docs/FirstSignal-PRD-v0.2.txt)). Deadline: 20 Dec 2026.

## Layout
| Path | Purpose |
|---|---|
| `config/thresholds.json` | Every threshold (FR-30) |
| `server/` | Python stdlib + SQLite + Fernet: incidents, severity, security, dashboard |
| `model/` | Severity model training (synthetic data), exported to JSON |
| `tools/` | Crash replay + `run_demo.sh` |
| `app-android/` | Kotlin app: detector, alarm, voice companion |
| `docs/` | PRD |

## Status
Scaffold only. See the build order in CLAUDE.md.
