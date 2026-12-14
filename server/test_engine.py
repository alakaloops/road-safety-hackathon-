import unittest

from server import security as sec
from server.api import Api
from server.store import Store


class T(unittest.TestCase):
    def setUp(self):
        self.t = 1000.0
        self.api = Api(Store(), lambda: self.t, operator_digest=sec.digest_token("x"))

    def test_enroll_requires_consent(self):  # CON-01
        self.assertEqual(self.api.handle("POST", "/v1/enroll", {}, b'{}')[0], 400)

    def test_validation_rejects_bad_types(self):
        st, r = self.api.handle("POST", "/v1/enroll", {}, b'{"consent_version":"1"}')
        d, s = r["device_id"], r["secret"]
        body = b'{"lat":"x"}'
        h = {"X-Device": d, "X-Timestamp": "1000.0", "X-Nonce": "a", "X-Signature": sec.sign(s, "POST", "/v1/first-signal", "1000.0", "a", body)}
        self.assertEqual(self.api.handle("POST", "/v1/first-signal", h, body)[0], 400)

    def test_oversize_body(self):
        self.assertEqual(self.api.handle("POST", "/v1/enroll", {}, b"x" * 20000)[0], 413)

    def test_data_encrypted_at_rest(self):
        self.api.handle("POST", "/v1/enroll", {}, b'{"consent_version":"1"}')
        raw = self.api.store.db.execute("SELECT data FROM records").fetchone()[0]
        self.assertNotIn(b"consent_version", raw)

    def test_haversine_and_severity_monotonic(self):
        from server import severity as sv
        lo = sv.classify(4.2, 100, [{"speed_kmh": 25}])[0]
        hi = sv.classify(11, 600, [{"speed_kmh": 85}])[0]
        self.assertEqual((lo, hi), ("Low", "Critical"))

    def test_retention_purges_stale_data(self):  # NFR-06
        e = self.api.engine
        e.helper_update("h1", 1.0, 1.0)
        self.api.store.use_nonce("d:n", self.t)
        self.t += 700   # helper stale (>600 s), nonce old (>300 s)
        out = e.purge()
        self.assertEqual((out["helpers"], out["nonces"]), (1, 1))
        self.assertEqual(e.store.all("helpers"), [])

    def test_closed_incident_deleted_after_retention(self):
        e = self.api.engine
        trace = [{"t": -1, "speed_kmh": 5}]
        inc = e.first_signal("d1", 1.0, 1.0, trace, 9, 400)
        e.cancel("d1", inc["id"], "not_confirmed")
        self.t += 31 * 86400
        self.assertEqual(e.purge()["incidents"], 1)


if __name__ == "__main__":
    unittest.main()
