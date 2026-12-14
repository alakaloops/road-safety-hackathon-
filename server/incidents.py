"""Incident engine: first signal, confirmation, escalation, cancel, outcome (PRD section 6).
All dispatch is SIMULATED: it only writes to the dispatch log."""
import math
import uuid

from . import severity as sev
from .config import load

OPEN = ("opened", "confirmed", "escalated")
FIRST_AID = [
    "Breathe slowly and stay calm. Help is coming.",
    "If something is bleeding, press on it firmly with a clean cloth.",
    "Stay still. Do not try to get up.",
    "Keep your helmet on. Do not remove it.",
    "If your neck or back hurts, do not move at all.",
    "Do not drink water or eat anything.",
]  # FR-26: fixed steps only. Helpers get the first five (FR-21).


def haversine_km(a_lat, a_lon, b_lat, b_lon):
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


class Conflict(Exception):
    """State/rule problem (maps to HTTP 409/429)."""
    def __init__(self, msg, status=409):
        super().__init__(msg)
        self.status = status


class Engine:
    def __init__(self, store, clock, cfg=None, hospitals=None):
        self.store, self.clock = store, clock
        self.cfg = cfg or load()
        self.hosp = hospitals or load("hospitals.json")

    # ---- helpers -------------------------------------------------------
    def _log(self, inc, event, **extra):
        inc["timeline"].append({"t": self.clock(), "event": event, **extra})

    def _dispatch_log(self, inc_id, target, msg):
        self.store.append("dispatch", {"t": self.clock(), "incident": inc_id, "target": target,
                                       "simulated": True, "msg": "[SIMULATED] " + msg})

    def _get(self, inc_id, device_id):
        inc = self.store.get("incidents", inc_id)
        if not inc or inc["device_id"] != device_id:
            raise Conflict("incident not found", 404)
        return inc

    def _save(self, inc):
        self.store.put("incidents", inc["id"], inc)

    # ---- Step 2: first signal -----------------------------------------
    def first_signal(self, device_id, lat, lon, trace, peak_g, peak_rot):
        c = self.cfg["impact"]
        # FR-08 spirit: re-check the impact rule on the server
        if not (peak_g >= c["force_g"] or (peak_rot > c["rotation_dps"] and peak_g >= c["rotation_min_g"])):
            raise Conflict("below impact threshold", 422)
        now = self.clock()
        mine = [i for i in self.store.all("incidents") if i["device_id"] == device_id]
        if any(i["status"] in OPEN for i in mine):
            raise Conflict("device already has an open incident", 429)
        lim = self.cfg["limits"]["incidents_per_hour"]
        if sum(1 for i in mine if now - i["opened_at"] < 3600) >= lim:
            raise Conflict("hourly incident limit reached", 429)
        inc = {"id": uuid.uuid4().hex[:12], "device_id": device_id, "status": "opened",
               "opened_at": now, "last_contact": now, "lat": lat, "lon": lon, "trace": trace,
               "peak_g": peak_g, "peak_rot": peak_rot, "confirmed_at": None, "last_heartbeat": None,
               "severity": None, "severity_probs": None, "escalated_at": None, "escalation_reason": None,
               "unverified": False, "not_confirmed_reasons": [], "rider_ok_after_escalation": False,
               "crew_confirm_requested": False, "not_responding_since": None, "arrived_at": None,
               "outcome": None, "ambulance": None, "hospital": None, "eta_min": None,
               "trauma_team": False, "helpers_notified": 0, "timeline": [], "simulated": True}
        self._log(inc, "first_signal", peak_g=peak_g, peak_rot=peak_rot)
        self._save(inc)
        return inc

    # ---- Step 3/4: confirmation + severity ----------------------------
    def confirm(self, device_id, inc_id, speed_kmh, stopped_for_s, still_or_tipped):
        inc = self._get(inc_id, device_id)
        if inc["status"] != "opened":
            raise Conflict("incident not awaiting confirmation")
        c, now = self.cfg["confirmation"], self.clock()
        inc["last_contact"] = now
        reasons = []
        # FR-08: server re-checks every threshold; it does not take the phone's verdict
        if now - inc["opened_at"] > c["window_s"] + self.cfg["first_signal"]["target_latency_s"]:
            reasons.append("confirm_window_exceeded")
        if max([p["speed_kmh"] for p in inc["trace"]] or [0]) < c["min_prior_speed_kmh"]:
            reasons.append("prior_speed_below_20")
        if not (speed_kmh <= c["max_stopped_speed_kmh"] and stopped_for_s >= c["stopped_duration_s"]):
            reasons.append("not_stopped_for_5s")
        if not still_or_tipped:
            reasons.append("phone_moving")
        if reasons:
            inc["status"], inc["not_confirmed_reasons"] = "not_confirmed", reasons
            self._log(inc, "not_confirmed", reasons=reasons)  # FR-07: no escalation
            self._save(inc)
            return inc
        inc["status"], inc["confirmed_at"], inc["last_heartbeat"] = "confirmed", now, now
        inc["severity"], inc["severity_probs"] = sev.classify(inc["peak_g"], inc["peak_rot"], inc["trace"])
        self._log(inc, "confirmed", severity=inc["severity"])
        if inc["severity"] == "Critical":
            self._escalate(inc, "critical")  # at once (FR-14)
        self._save(inc)
        return inc

    # ---- Step 5: rider response ---------------------------------------
    def heartbeat(self, device_id, inc_id):
        inc = self._get(inc_id, device_id)
        if inc["status"] not in ("confirmed", "escalated"):
            raise Conflict("no active alarm")
        inc["last_heartbeat"] = inc["last_contact"] = self.clock()
        self._save(inc)
        return {"stop_companion": inc["arrived_at"] is not None, "status": inc["status"]}

    def cancel(self, device_id, inc_id, reason):
        inc = self._get(inc_id, device_id)
        if inc["status"] not in OPEN:
            raise Conflict("incident already closed")
        if reason == "not_confirmed":
            if inc["status"] != "opened":
                raise Conflict("cannot unconfirm")
            inc["status"], inc["not_confirmed_reasons"] = "not_confirmed", ["phone_cancelled"]
            self._log(inc, "not_confirmed", reasons=["phone_cancelled"])
        elif inc["status"] == "escalated":
            # FR-17: recorded, crew asked to confirm, help NOT cancelled
            inc["rider_ok_after_escalation"] = inc["crew_confirm_requested"] = True
            self._log(inc, "rider_ok_after_escalation", via=reason)
            self._dispatch_log(inc["id"], "help_centre", "Rider says I'm OK after escalation. Crew please confirm on arrival.")
        else:
            inc["status"] = "cancelled"  # FR-16: nothing was sent
            self._log(inc, "cancelled", via=reason)
        self._save(inc)
        return inc

    # ---- FR-28: victim unresponsive -----------------------------------
    def unresponsive(self, device_id, inc_id):
        inc = self._get(inc_id, device_id)
        if inc["status"] not in ("confirmed", "escalated"):
            raise Conflict("no active alarm")
        now = self.clock()
        if inc["not_responding_since"] is None:
            inc["not_responding_since"] = now - self.cfg["companion"]["unresponsive_report_s"]
        inc["severity"] = sev.raise_one(inc["severity"])
        self._log(inc, "unresponsive_class_raised", severity=inc["severity"])
        if inc["status"] == "confirmed" and inc["severity"] == "Critical":
            self._escalate(inc, "unresponsive_critical")
        elif inc["status"] == "escalated":
            self._plan(inc)
            self._dispatch_log(inc["id"], "help_centre", f"Victim not responding. Class raised to {inc['severity']}.")
        self._save(inc)
        return inc

    # ---- Step 6: escalation -------------------------------------------
    def tick(self):
        now, a, esc = self.clock(), self.cfg["alarm"], self.cfg["escalation"]
        for inc in self.store.all("incidents"):
            if inc["status"] == "opened" and now - inc["last_contact"] >= esc["unverified_silent_s"]:
                inc["unverified"] = True   # FR-15: distinct reason so the crew sees it is unverified
                inc["severity"], inc["severity_probs"] = sev.classify(inc["peak_g"], inc["peak_rot"], inc["trace"])
                self._escalate(inc, "unverified_silent")
            elif inc["status"] == "confirmed":
                if now - inc["last_heartbeat"] >= a["heartbeat_loss_s"]:
                    self._escalate(inc, "heartbeat_lost")
                elif now - inc["confirmed_at"] >= a["ring_duration_s"]:
                    self._escalate(inc, "countdown_ended")
            else:
                continue
            self._save(inc)

    def purge(self):
        """Retention (NFR-06): drop stale helper locations, old nonces, old closed incidents. Returns counts."""
        now, r = self.clock(), self.cfg["retention"]
        out = {"helpers": 0, "incidents": 0}
        for h in self.store.all("helpers"):
            if now - h["updated_at"] > self.cfg["dispatch"]["helper_location_max_age_s"]:
                self.store.delete("helpers", h["id"]); out["helpers"] += 1
        for i in self.store.all("incidents"):
            if i["status"] not in OPEN and now - i["opened_at"] > r["closed_incident_days"] * 86400:
                self.store.delete("incidents", i["id"]); out["incidents"] += 1
        out["nonces"] = self.store.purge_nonces(now - r["nonce_s"])
        return out

    def _plan(self, inc):
        s = inc["severity"]
        inc["ambulance"] = {"Low": "BLS (basic life support)", "High": "ALS (advanced life support)",
                            "Critical": "ALS + trauma team"}[s]
        inc["trauma_team"] = s == "Critical"
        hs = sorted(self.hosp["hospitals"], key=lambda h: haversine_km(inc["lat"], inc["lon"], h["lat"], h["lon"]))
        if inc["trauma_team"]:
            hs = [h for h in hs if h["trauma"]] or hs
        h = hs[0]
        km = haversine_km(inc["lat"], inc["lon"], h["lat"], h["lon"])
        inc["hospital"] = {"id": h["id"], "name": h["name"], "lat": h["lat"], "lon": h["lon"], "km": round(km, 1)}
        inc["eta_min"] = round(self.hosp["dispatch_delay_min"] + km / self.hosp["ambulance_speed_kmh"] * 60, 1)

    def _escalate(self, inc, reason):
        inc["status"], inc["escalated_at"], inc["escalation_reason"] = "escalated", self.clock(), reason
        self._plan(inc)
        self._log(inc, "escalated", reason=reason)
        i = inc["id"]
        tag = " (UNVERIFIED: phone went silent)" if inc["unverified"] else ""
        self._dispatch_log(i, "help_centre", f"{inc['severity']} crash{tag} at {inc['lat']:.4f},{inc['lon']:.4f}. Send {inc['ambulance']}. Reason: {reason}.")
        self._dispatch_log(i, "police", f"Crash{tag} at {inc['lat']:.4f},{inc['lon']:.4f}. Severity {inc['severity']}.")
        self._dispatch_log(i, "hospital", f"Pre-alert to {inc['hospital']['name']}: arrival ~{inc['eta_min']} min, trauma team {'YES' if inc['trauma_team'] else 'no'}.")
        inc["helpers_notified"] = len(self.helpers_for(inc))
        self._dispatch_log(i, "helpers", f"{inc['helpers_notified']} opted-in helper(s) within {self.cfg['dispatch']['helper_radius_km']} km notified.")

    # ---- Helpers (FR-21, CON-02/03) -----------------------------------
    def helper_update(self, device_id, lat, lon):
        self.store.put("helpers", device_id, {"id": device_id, "lat": lat, "lon": lon, "updated_at": self.clock()})

    def helper_optout(self, device_id):
        self.store.delete("helpers", device_id)  # CON-03: opt-out clears location

    def helpers_for(self, inc):
        d, now = self.cfg["dispatch"], self.clock()
        return [h for h in self.store.all("helpers") if h["id"] != inc["device_id"]
                and now - h["updated_at"] <= d["helper_location_max_age_s"]
                and haversine_km(inc["lat"], inc["lon"], h["lat"], h["lon"]) <= d["helper_radius_km"]]

    def helper_alerts(self, device_id):
        h = self.store.get("helpers", device_id)
        if not h or self.clock() - h["updated_at"] > self.cfg["dispatch"]["helper_location_max_age_s"]:
            return []
        out = []
        for inc in self.store.all("incidents"):
            if inc["status"] == "escalated" and inc["arrived_at"] is None and any(x["id"] == device_id for x in self.helpers_for(inc)):
                out.append({"incident": inc["id"], "lat": inc["lat"], "lon": inc["lon"],
                            "steps": FIRST_AID[: self.cfg["dispatch"]["helper_steps"]]})
        return out

    # ---- Operator actions (FR-22, FR-23) ------------------------------
    def arrive(self, inc_id):
        inc = self.store.get("incidents", inc_id)
        if not inc or inc["status"] != "escalated":
            raise Conflict("incident not escalated", 409)
        inc["arrived_at"] = self.clock()
        self._log(inc, "crew_arrived")
        self._save(inc)
        return inc

    def outcome(self, inc_id, value):
        inc = self.store.get("incidents", inc_id)
        if not inc or inc["status"] != "escalated":
            raise Conflict("incident not escalated", 409)
        inc["outcome"], inc["status"] = value, "closed"
        self._log(inc, "outcome", value=value)
        self._save(inc)
        return inc

    # ---- Dashboard view (FR-18, FR-19) --------------------------------
    def card(self, inc):
        now = self.clock()
        ns = inc["not_responding_since"]
        mmss = lambda s: "%02d:%02d" % divmod(int(max(s, 0)), 60)
        ring_left = None
        if inc["status"] == "confirmed":
            ring_left = max(self.cfg["alarm"]["ring_duration_s"] - (now - inc["confirmed_at"]), 0)
        return {"id": inc["id"], "status": inc["status"], "simulated": True, "lat": inc["lat"], "lon": inc["lon"],
                "severity": inc["severity"], "ambulance": inc["ambulance"], "hospital": inc["hospital"],
                "eta_min": inc["eta_min"], "trauma_team": inc["trauma_team"],
                "heartbeat_age_s": None if inc["last_heartbeat"] is None else round(now - inc["last_heartbeat"], 1),
                "escalation_reason": inc["escalation_reason"], "unverified": inc["unverified"],
                "not_responding": None if ns is None else "not responding since " + mmss(now - ns),
                "rider_ok_after_escalation": inc["rider_ok_after_escalation"],
                "crew_confirm_requested": inc["crew_confirm_requested"], "arrived_at": inc["arrived_at"],
                "outcome": inc["outcome"], "countdown_left_s": ring_left, "helpers_notified": inc["helpers_notified"],
                "not_confirmed_reasons": inc["not_confirmed_reasons"], "timeline": inc["timeline"]}
