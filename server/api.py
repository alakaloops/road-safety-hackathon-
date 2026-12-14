"""HTTP-independent API: handle(method, path, headers, body) -> (status, dict).
Used by app.py (real server) and tools/replay.py (in-process, fake clock)."""
import json
import secrets

from . import security as sec
from .incidents import Conflict, Engine

SIGNED_PATHS = {"/v1/first-signal", "/v1/confirm", "/v1/heartbeat", "/v1/cancel", "/v1/unresponsive",
                "/v1/helper/update", "/v1/helper/optout", "/v1/helper/alerts"}


class Api:
    def __init__(self, store, clock, cfg=None, operator_digest=None, consent_version="1"):
        self.store, self.clock = store, clock
        self.engine = Engine(store, clock, cfg)
        self.cfg = self.engine.cfg
        self.operator_digest = operator_digest
        self.consent_version = consent_version

    def handle(self, method, path, headers, body=b""):
        try:
            if len(body) > self.cfg["limits"]["max_body_bytes"]:
                return 413, {"error": "body too large"}
            h = {k.lower(): v for k, v in headers.items()}
            if path == "/v1/enroll" and method == "POST":
                return self._enroll(self._json(body))
            if path in SIGNED_PATHS:
                device = self._auth_device(method, path, h, body)
                data = self._json(body) if body else {}
                return self._device(method, path, device, data)
            if path.startswith("/api/"):
                if not self._auth_operator(h):
                    return 401, {"error": "operator token required"}
                return self._operator(method, path, body)
            return 404, {"error": "not found"}
        except sec.ValidationError as e:
            return 400, {"error": str(e)}
        except Conflict as e:
            return e.status, {"error": str(e)}
        except _Auth as e:
            return 401, {"error": str(e)}
        except Exception:  # no stack traces to clients (ASVS)
            return 500, {"error": "internal error"}

    @staticmethod
    def _json(body):
        try:
            d = json.loads(body or b"{}")
        except ValueError:
            raise sec.ValidationError("invalid JSON")
        if not isinstance(d, dict):
            raise sec.ValidationError("object required")
        return d

    def _enroll(self, d):
        if d.get("consent_version") != self.consent_version:  # CON-01
            raise sec.ValidationError("rider consent required")
        did, secret = "dev-" + secrets.token_hex(6), secrets.token_hex(32)
        self.store.put("devices", did, {"id": did, "secret": secret, "consent_version": self.consent_version})
        return 201, {"device_id": did, "secret": secret}

    def _auth_device(self, method, path, h, body):
        did, ts, nonce, sig = h.get("x-device"), h.get("x-timestamp"), h.get("x-nonce"), h.get("x-signature")
        if not all([did, ts, nonce, sig]) or len(nonce) > 64:
            raise _Auth("missing auth headers")
        dev = self.store.get("devices", did)
        try:
            ts_f = float(ts)
        except ValueError:
            raise _Auth("bad timestamp")
        if not dev or not sec.verify(dev["secret"], method, path, ts, nonce, body, sig):
            raise _Auth("bad signature")
        if abs(self.clock() - ts_f) > self.cfg["limits"]["request_window_s"]:
            raise _Auth("stale request")
        if not self.store.use_nonce(did + ":" + nonce, ts_f):
            raise _Auth("replayed request")
        return did

    def _auth_operator(self, h):
        auth = h.get("authorization", "")
        return bool(self.operator_digest) and auth.startswith("Bearer ") and \
            secrets.compare_digest(sec.digest_token(auth[7:]), self.operator_digest)

    def _device(self, method, path, dev, d):
        e = self.engine
        if path == "/v1/first-signal":
            lat, lon = sec.num(d, "lat", -90, 90), sec.num(d, "lon", -180, 180)
            tr = d.get("trace")
            if not isinstance(tr, list) or not (1 <= len(tr) <= 30):
                raise sec.ValidationError("trace: list of 1-30 samples required")
            trace = [{"t": sec.num(p, "t", -20, 0), "speed_kmh": sec.num(p, "speed_kmh", 0, 300)}
                     for p in tr if isinstance(p, dict)]
            if len(trace) != len(tr):
                raise sec.ValidationError("trace: objects required")
            inc = e.first_signal(dev, lat, lon, trace, sec.num(d, "peak_g", 0, 100), sec.num(d, "peak_rot_dps", 0, 5000))
            return 201, {"incident_id": inc["id"]}
        if path == "/v1/helper/update":
            e.helper_update(dev, sec.num(d, "lat", -90, 90), sec.num(d, "lon", -180, 180))
            return 200, {"ok": True}
        if path == "/v1/helper/optout":
            e.helper_optout(dev)
            return 200, {"ok": True}
        if path == "/v1/helper/alerts":
            return 200, {"alerts": e.helper_alerts(dev)}
        iid = sec.ident(d, "incident_id")
        if path == "/v1/confirm":
            inc = e.confirm(dev, iid, sec.num(d, "speed_kmh", 0, 300), sec.num(d, "stopped_for_s", 0, 600),
                            sec.boolean(d, "still_or_tipped"))
            return 200, {"status": inc["status"], "reasons": inc["not_confirmed_reasons"]}
        if path == "/v1/heartbeat":
            return 200, e.heartbeat(dev, iid)
        if path == "/v1/cancel":
            inc = e.cancel(dev, iid, sec.choice(d, "reason", {"rider_ok_voice", "rider_ok_button", "not_confirmed"}))
            return 200, {"status": inc["status"], "crew_confirm_requested": inc["crew_confirm_requested"]}
        if path == "/v1/unresponsive":
            inc = e.unresponsive(dev, iid)
            return 200, {"severity": inc["severity"], "status": inc["status"]}
        return 404, {"error": "not found"}

    def _operator(self, method, path, body):
        e = self.engine
        parts = path.strip("/").split("/")  # api/incidents[/id[/action]]
        if parts == ["api", "incidents"] and method == "GET":
            return 200, {"incidents": [e.card(i) for i in reversed(e.store.all("incidents"))], "now": self.clock(), "simulated": True}
        if parts == ["api", "dispatch-log"] and method == "GET":
            return 200, {"log": e.store.all("dispatch")}
        if len(parts) == 4 and parts[1] == "incidents" and method == "POST":
            iid = sec.ident({"i": parts[2]}, "i")
            if parts[3] == "arrive":
                return 200, e.card(e.arrive(iid))
            if parts[3] == "outcome":
                v = sec.choice(self._json(body), "outcome", {"helped", "false_alarm", "no_one_found"})
                return 200, e.card(e.outcome(iid, v))
        return 404, {"error": "not found"}


class _Auth(Exception):
    pass
