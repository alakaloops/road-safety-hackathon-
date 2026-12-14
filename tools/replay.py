"""Replay recorded crashes through the whole chain (signed API, fake clock). No bike needed.
Usage: python tools/replay.py [scenario ...]    (no args = all 7)"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server import security as sec  # noqa: E402
from server.api import Api  # noqa: E402
from server.store import Store  # noqa: E402

LAT, LON = 12.9916, 80.2336  # IIT Madras
TOKEN = "demo-operator-token"
CRIT = dict(peak_g=11.0, peak_rot_dps=600, speed=85)
HIGH = dict(peak_g=7.5, peak_rot_dps=300, speed=55)


class Sim:
    def __init__(self, name):
        self.name, self.t, self.n = name, 1_000_000.0, 0
        self.api = Api(Store(), lambda: self.t, operator_digest=sec.digest_token(TOKEN))
        self.log = []
        self.dev, self.secret = self.enroll()
        self.inc = None

    def say(self, msg):
        self.log.append(f"  t+{self.t - 1_000_000:6.1f}s  {msg}")

    def enroll(self):
        st, r = self.api.handle("POST", "/v1/enroll", {}, b'{"consent_version":"1"}')
        assert st == 201, r
        return r["device_id"], r["secret"]

    def req(self, path, data=None, method="POST", dev=None, secret=None, ts=None, nonce=None, body=None):
        body = body if body is not None else json.dumps(data or {}).encode()
        self.n += 1
        ts, nonce = str(self.t if ts is None else ts), nonce or f"n{self.n}"
        sig = sec.sign(secret or self.secret, method, path, ts, nonce, body)
        h = {"X-Device": dev or self.dev, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": sig}
        return self.api.handle(method, path, h, body), (h, body)

    def call(self, path, data=None, **kw):
        (st, r), _ = self.req(path, data, **kw)
        return st, r

    def op(self, method, path, data=None):
        return self.api.handle(method, path, {"Authorization": "Bearer " + TOKEN}, json.dumps(data or {}).encode())

    def crash(self, c, trace_speed=None, lat=LAT, lon=LON):
        v = trace_speed or c["speed"]
        trace = [{"t": -10 + i, "speed_kmh": v} for i in range(10)]
        st, r = self.call("/v1/first-signal", {"lat": lat, "lon": lon, "trace": trace,
                                               "peak_g": c["peak_g"], "peak_rot_dps": c["peak_rot_dps"]})
        assert st == 201, (st, r)
        self.inc = r["incident_id"]
        self.say(f"FIRST SIGNAL sent (peak {c['peak_g']} g, {c['peak_rot_dps']} deg/s, {v} km/h)")

    def confirm(self, speed=0, stopped=6, still=True):
        st, r = self.call("/v1/confirm", {"incident_id": self.inc, "speed_kmh": speed,
                                          "stopped_for_s": stopped, "still_or_tipped": still})
        self.say(f"confirm -> {r}")
        return r

    def run(self, secs, heartbeat=True, step=10):
        """Advance time; phone sends a heartbeat every 10 s while alive."""
        end = self.t + secs
        while self.t < end:
            self.t += min(step, end - self.t)
            if heartbeat:
                self.call("/v1/heartbeat", {"incident_id": self.inc})
            self.api.engine.tick()

    def view(self):
        st, r = self.op("GET", "/api/incidents")
        return next(c for c in r["incidents"] if c["id"] == self.inc)

    def dispatch_targets(self):
        return [d["target"] for d in self.op("GET", "/api/dispatch-log")[1]["log"] if d["incident"] == self.inc]


def check(sim, cond, msg):
    sim.say(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        raise AssertionError(f"{sim.name}: {msg}")


def finish(sim):
    """Crew arrival + outcome (Steps 8-9, FR-22, FR-23)."""
    sim.t += 300
    sim.api.engine.tick()
    st, c = sim.op("POST", f"/api/incidents/{sim.inc}/arrive")
    sim.say("crew marks arrival -> companion stops")
    check(sim, sim.call("/v1/heartbeat", {"incident_id": sim.inc})[1]["stop_companion"], "heartbeat reply stops companion (FR-29)")
    st, c = sim.op("POST", f"/api/incidents/{sim.inc}/outcome", {"outcome": "helped"})
    check(sim, c["outcome"] == "helped", "operator outcome recorded: helped")


def crash_critical_no_answer(s):
    hd, hsec = s.enroll()                       # opted-in helper ~0.5 km away
    far, fsec = s.enroll()                      # opted-in helper ~11 km away
    s.call("/v1/helper/update", {"lat": LAT + 0.005, "lon": LON}, dev=hd, secret=hsec)
    s.call("/v1/helper/update", {"lat": LAT + 0.1, "lon": LON}, dev=far, secret=fsec)
    s.crash(CRIT)
    s.run(3)
    s.confirm()
    c = s.view()
    check(s, c["status"] == "escalated" and c["escalation_reason"] == "critical", "Critical escalates at once, not after countdown")
    check(s, {"help_centre", "police", "hospital", "helpers"} <= set(s.dispatch_targets()), "help centre, police, hospital, helpers all notified (simulated)")
    check(s, c["trauma_team"] and c["hospital"]["name"].startswith("Sim"), f"trauma pre-alert to {c['hospital']['name']}, ETA {c['eta_min']} min")
    check(s, c["helpers_notified"] == 1, "only the helper within 2 km notified")
    st, r = s.call("/v1/helper/alerts", dev=hd, secret=hsec)
    check(s, len(r["alerts"]) == 1 and len(r["alerts"][0]["steps"]) == 5, "nearby helper sees location + 5 first aid steps (FR-21)")
    check(s, s.call("/v1/helper/alerts", dev=far, secret=fsec)[1]["alerts"] == [], "far helper sees nothing")
    s.call("/v1/helper/optout", dev=hd, secret=hsec)
    check(s, s.call("/v1/helper/alerts", dev=hd, secret=hsec)[1]["alerts"] == [], "opt-out clears helper location (CON-03)")
    s.run(70)
    s.call("/v1/unresponsive", {"incident_id": s.inc})
    check(s, "not responding since" in (s.view()["not_responding"] or ""), "card shows 'not responding since mm:ss' (FR-19)")
    finish(s)


def crash_high_countdown(s):
    s.crash(HIGH)
    s.run(3)
    s.confirm()
    check(s, s.view()["severity"] == "High" and s.view()["status"] == "confirmed", "High crash waits for the 2-minute countdown")
    s.run(110)
    check(s, s.view()["status"] == "confirmed", "no escalation before 120 s")
    s.run(15)
    c = s.view()
    check(s, c["status"] == "escalated" and c["escalation_reason"] == "countdown_ended", "escalates when countdown ends with no cancel")
    s.call("/v1/cancel", {"incident_id": s.inc, "reason": "rider_ok_voice"})
    c = s.view()
    check(s, c["status"] == "escalated" and c["rider_ok_after_escalation"] and c["crew_confirm_requested"], "I'm OK after escalation is recorded, help NOT cancelled (FR-17)")
    s.call("/v1/unresponsive", {"incident_id": s.inc})
    check(s, s.view()["severity"] == "Critical", "unresponsive report raises class High -> Critical (FR-28)")
    finish(s)


def phone_destroyed_heartbeat_lost(s):
    s.crash(HIGH)
    s.run(3)
    s.confirm()
    s.run(20)
    s.run(35, heartbeat=False)
    c = s.view()
    check(s, c["status"] == "escalated" and c["escalation_reason"] == "heartbeat_lost", "heartbeat silent 30 s -> escalates (phone destroyed)")
    check(s, c["heartbeat_age_s"] >= 30, f"card shows heartbeat age {c['heartbeat_age_s']} s")


def false_alarm_pothole(s):
    s.crash(dict(peak_g=4.5, peak_rot_dps=60, speed=40))
    r = s.confirm(speed=38, stopped=0, still=False)  # rider rode on
    check(s, r["status"] == "not_confirmed", f"pothole not confirmed: {r['reasons']}")
    s.run(300, heartbeat=False)
    check(s, s.view()["status"] == "not_confirmed" and not s.dispatch_targets(), "no escalation, nothing dispatched (FR-07)")
    st, r = s.call("/v1/first-signal", {"lat": LAT, "lon": LON, "trace": [{"t": -1, "speed_kmh": 30}], "peak_g": 1.4, "peak_rot_dps": 20})
    check(s, st == 422, "hard-brake (1.4 g) is below impact threshold, rejected")


def unverified_phone_silent(s):
    s.crash(HIGH)
    s.t += 29
    s.api.engine.tick()
    check(s, s.view()["status"] == "opened", "no escalation at 29 s of silence")
    s.t += 2
    s.api.engine.tick()
    c = s.view()
    check(s, c["status"] == "escalated" and c["escalation_reason"] == "unverified_silent" and c["unverified"], "30 s silence -> escalates, flagged UNVERIFIED (FR-15)")


def rider_ok_voice_cancel(s):
    s.crash(HIGH)
    s.run(3)
    s.confirm()
    s.run(40)
    st, r = s.call("/v1/cancel", {"incident_id": s.inc, "reason": "rider_ok_voice"})
    check(s, r["status"] == "cancelled", "voice 'I'm OK' cancels before escalation (FR-16)")
    s.run(200, heartbeat=False)
    check(s, s.view()["status"] == "cancelled" and not s.dispatch_targets(), "nothing sent, ever")


def fake_alert_replayed_capture(s):
    (st, r), (h, body) = s.req("/v1/first-signal", {"lat": LAT, "lon": LON, "trace": [{"t": -1, "speed_kmh": 60}],
                                                    "peak_g": 9, "peak_rot_dps": 400})
    check(s, st == 201, "genuine signed request accepted")
    st, r = s.api.handle("POST", "/v1/first-signal", h, body)
    check(s, st == 401 and "replayed" in r["error"], "captured request replayed -> rejected (single-use nonce)")
    (st, r), _ = s.req("/v1/first-signal", None, body=b'{"lat":1}', secret="wrong-secret")
    check(s, st == 401, "wrong secret -> rejected")
    old = s.t - 300
    (st, r), _ = s.req("/v1/heartbeat", {"incident_id": "x"}, ts=old)
    check(s, st == 401 and "stale" in r["error"], "stale timestamp -> rejected")
    h2 = dict(h, **{"X-Nonce": "fresh"})
    st, r = s.api.handle("POST", "/v1/first-signal", h2, body)
    check(s, st == 401, "reused signature with new nonce -> rejected")
    st, r = s.api.handle("GET", "/api/incidents", {}, b"")
    check(s, st == 401, "dashboard API without operator token -> 401")
    check(s, len(s.op("GET", "/api/incidents")[1]["incidents"]) == 1, "only one incident exists")


SCENARIOS = [crash_critical_no_answer, crash_high_countdown, phone_destroyed_heartbeat_lost,
             false_alarm_pothole, unverified_phone_silent, rider_ok_voice_cancel, fake_alert_replayed_capture]


def main(names):
    todo = [f for f in SCENARIOS if not names or f.__name__ in names]
    failed = 0
    print("FirstSignal replay. ALL DISPATCH IS SIMULATED.\n")
    for fn in todo:
        sim = Sim(fn.__name__)
        try:
            fn(sim)
            ok = True
        except AssertionError as e:
            ok = False
            failed += 1
            sim.say(f"ASSERTION: {e}")
        print(("[PASS] " if ok else "[FAIL] ") + fn.__name__)
        print("\n".join(sim.log), "\n")
    print(f"{len(todo) - failed}/{len(todo)} scenarios passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
