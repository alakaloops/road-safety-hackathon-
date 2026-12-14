"""Drive a RUNNING server over real HTTP so the dashboard shows a live card (for the demo video).
  python tools/live_demo.py critical|high|destroyed|cancel|pothole [--url http://127.0.0.1:8080]
Everything it triggers is SIMULATED dispatch. Watch the dashboard while it runs."""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server import security as sec  # noqa: E402

LAT, LON = 12.9916, 80.2336
CRASH = {"critical": (11.0, 600, 85), "high": (7.5, 300, 55), "destroyed": (7.5, 300, 55),
         "cancel": (7.5, 300, 55), "pothole": (4.5, 60, 40)}


class Dev:
    def __init__(self, url):
        self.url = url
        r = self.raw("/v1/enroll", {"consent_version": "1"})[1]
        self.id, self.secret = r["device_id"], r["secret"]

    def raw(self, path, data, headers=None):
        body = json.dumps(data).encode()
        req = urllib.request.Request(self.url + path, body, headers or {}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def post(self, path, data):
        body = json.dumps(data).encode()
        ts, nonce = str(time.time()), uuid.uuid4().hex
        h = {"X-Device": self.id, "X-Timestamp": ts, "X-Nonce": nonce,
             "X-Signature": sec.sign(self.secret, "POST", path, ts, nonce, body)}
        return self.raw(path, data, h)


def say(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", choices=CRASH)
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    a = ap.parse_args()
    g, rot, v = CRASH[a.scenario]
    d = Dev(a.url)
    say(f"device {d.id} riding at {v} km/h")
    st, r = d.post("/v1/first-signal", {"lat": LAT, "lon": LON, "peak_g": g, "peak_rot_dps": rot,
                                        "trace": [{"t": -10 + i, "speed_kmh": v} for i in range(10)]})
    say(f"FIRST SIGNAL -> {st}")
    iid = r["incident_id"]
    time.sleep(3)
    if a.scenario == "pothole":
        say("confirm (rider still moving) -> " + str(d.post("/v1/confirm", {"incident_id": iid, "speed_kmh": 38, "stopped_for_s": 0, "still_or_tipped": False})[1]))
        return
    say("confirm -> " + str(d.post("/v1/confirm", {"incident_id": iid, "speed_kmh": 0, "stopped_for_s": 6, "still_or_tipped": True})[1]))
    beats = 20 if a.scenario == "destroyed" else 14
    for i in range(beats):
        time.sleep(10)
        if a.scenario == "cancel" and i == 3:
            say("rider says I'm OK -> " + str(d.post("/v1/cancel", {"incident_id": iid, "reason": "rider_ok_voice"})[1]))
            return
        if a.scenario == "destroyed" and i == 2:
            say("PHONE DESTROYED: heartbeats stop. Server should escalate in ~30 s.")
            return
        st, r = d.post("/v1/heartbeat", {"incident_id": iid})
        say(f"heartbeat -> {r.get('status')}")
        if r.get("status") == "escalated" and i % 6 == 5:
            say("victim unresponsive -> " + str(d.post("/v1/unresponsive", {"incident_id": iid})[1]))


if __name__ == "__main__":
    main()
