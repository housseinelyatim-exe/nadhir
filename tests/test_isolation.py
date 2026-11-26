"""Customers never see each other's data; box tokens and viewers are limited; old databases migrate."""

import sqlite3
from pathlib import Path
import unittest

from _env import TMP, api, auth, box, db, login, reading, alert, tenancy


class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = db()
        a = tenancy.onboard(d, "ACME", "Ben Arous", "ali@acme", "password-ali-1", auth.set_user)
        b = tenancy.onboard(d, "Beta", "Sfax", "sana@beta", "password-sana-1", auth.set_user)
        auth.set_user(d, "nour@acme", "password-nour-1", a["customer_id"], "viewer")
        auth.set_user(d, "boss", "password-boss-1")                       # vendor staff
        cls.a, cls.b = a, b
        cls.A, cls.B = login("ali@acme", "password-ali-1"), login("sana@beta", "password-sana-1")
        cls.V, cls.STAFF = login("nour@acme", "password-nour-1"), login("boss", "password-boss-1")
        cls.c = api.app.test_client()
        r = cls.c.post("/api/readings", json=reading(71.0), headers=box(a["token"]))
        assert r.status_code == 201, r.get_json()
        cls.c.post("/api/alerts", json=alert("ACME-1"), headers=box(a["token"]))
        cls.contact = cls.A.post("/api/contacts", json={"name": "Ali", "role": "electrician",
                                                        "phone": "+21698000009", "escalation_order": 1}).get_json()

    def test_box_writes_to_its_own_site_whatever_it_claims(self):
        r = self.c.post("/api/readings", json=reading(72.0), headers=box(self.a["token"]))
        self.assertEqual(r.get_json()["site_id"], self.a["site_id"])

    def test_customer_sees_own_data(self):
        self.assertTrue(self.A.get("/api/readings").get_json()["readings"])
        self.assertIn("ACME-1", [x["alert_id"] for x in self.A.get("/api/alerts").get_json()["alerts"]])

    def test_other_customer_sees_nothing(self):
        self.assertEqual(self.B.get("/api/readings").get_json()["readings"], [])
        self.assertEqual(self.B.get("/api/alerts").get_json()["alerts"], [])
        self.assertEqual(self.B.get("/api/alerts/ACME-1").status_code, 404)

    def test_forged_site_header_is_ignored(self):
        h = {"X-Site": self.a["site_id"]}
        self.assertEqual(self.B.get("/api/readings", headers=h).get_json()["readings"], [])
        self.assertEqual(self.B.get(f"/api/alerts?site={self.a['site_id']}").get_json()["alerts"], [])

    def test_other_customer_cannot_touch_contacts(self):
        cid = self.contact["contact_id"]
        self.assertEqual(self.B.put(f"/api/contacts/{cid}", json={"name": "X", "role": "guard", "phone": "+21612345678"}).status_code, 404)
        self.assertEqual(self.B.delete(f"/api/contacts/{cid}").status_code, 404)

    def test_box_token_limits(self):
        h = box(self.a["token"])
        self.assertEqual(self.c.get("/api/alerts", headers=h).status_code, 403)
        self.assertEqual(self.c.post("/api/contacts", json={}, headers=h).status_code, 403)
        self.assertEqual(self.c.get("/api/config", headers=box("not-a-token")).status_code, 401)
        self.assertEqual(self.c.get("/api/config", headers=box(self.b["token"])).get_json()["site"]["name"], "Sfax")

    def test_viewer_can_look_not_change(self):
        self.assertTrue(self.V.get("/api/alerts").get_json()["alerts"])
        self.assertEqual(self.V.put("/api/instruments", json=[{"instrument_id": "oil_temp", "watch_threshold": 1,
                                                               "limit_threshold": 2}]).status_code, 403)
        self.assertEqual(self.V.post("/api/contacts", json={"name": "x", "role": "guard", "phone": "+21612345678"}).status_code, 403)

    def test_customers_cannot_use_vendor_routes(self):
        self.assertEqual(self.A.get("/api/vendor/overview").status_code, 403)
        self.assertEqual(self.A.post("/api/vendor/customers", json={"name": "a", "site": "b", "admin": "c"}).status_code, 403)

    def test_vendor_sees_every_site(self):
        names = {s["name"] for s in self.STAFF.get("/api/me").get_json()["sites"]}
        self.assertTrue({"Ben Arous", "Sfax"} <= names)
        self.assertEqual(self.STAFF.get("/api/config", headers={"X-Site": self.b["site_id"]}).get_json()["site"]["name"], "Sfax")

    def test_thresholds_are_per_site(self):
        r = self.A.put("/api/instruments", json=[{"instrument_id": "oil_temp", "watch_threshold": 78,
                                                  "limit_threshold": 92, "max_rise_per_min": 1.5}])
        self.assertEqual(r.status_code, 200)
        cfg = lambda token: {i["instrument_id"]: i for i in self.c.get("/api/config", headers=box(token)).get_json()["instruments"]}
        self.assertEqual(cfg(self.a["token"])["oil_temp"]["watch_threshold"], 78)
        self.assertEqual(cfg(self.b["token"])["oil_temp"]["watch_threshold"], 85)
        bad = self.A.put("/api/instruments", json=[{"instrument_id": "oil_temp", "watch_threshold": 100, "limit_threshold": 90}])
        self.assertEqual(bad.status_code, 400)


OLD_SCHEMA = """
CREATE TABLE instruments (instrument_id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL, unit TEXT,
    watch_threshold REAL, limit_threshold REAL, max_rise_per_min REAL);
CREATE TABLE contacts (contact_id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, role TEXT NOT NULL,
    phone TEXT NOT NULL, escalation_order INTEGER);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL);
CREATE TABLE readings (reading_id INTEGER PRIMARY KEY AUTOINCREMENT, site_id TEXT NOT NULL, ts TEXT NOT NULL,
    received_at TEXT NOT NULL, system_state TEXT NOT NULL, siren_detected INTEGER NOT NULL, siren_confidence REAL);
CREATE TABLE alerts (alert_id TEXT PRIMARY KEY, site_id TEXT NOT NULL, level TEXT NOT NULL, created_at TEXT NOT NULL,
    trigger TEXT NOT NULL, outcome TEXT, snapshot_reading_id INTEGER);
INSERT INTO instruments VALUES ('oil_temp','dial','Oil temperature','°C',80,95,2.0);
INSERT INTO contacts (name, role, phone, escalation_order) VALUES ('Ali','electrician','+21698000001',1);
INSERT INTO settings VALUES ('escalation_delay_s','240');
INSERT INTO users VALUES ('admin','x');
INSERT INTO readings (site_id,ts,received_at,system_state,siren_detected) VALUES ('site-01','2026-11-25T10:00:00Z','2026-11-25T10:00:00Z','NORMAL',0);
"""


class Migration(unittest.TestCase):
    def test_single_site_database_is_upgraded_without_losing_data(self):
        path = TMP / "old.db"
        d = sqlite3.connect(path)
        d.executescript(OLD_SCHEMA)
        d.row_factory = sqlite3.Row
        schema = Path(api.SCHEMA_FILE).read_text()
        tenancy.migrate(d, schema, "legacy-token")
        tenancy.migrate(d, schema, "legacy-token")                     # running twice is harmless
        self.assertEqual(d.execute("PRAGMA user_version").fetchone()[0], tenancy.SCHEMA_VERSION)
        self.assertEqual(tuple(d.execute("SELECT watch_threshold, limit_threshold FROM instruments "
                                         "WHERE site_id = 'site-01' AND instrument_id = 'oil_temp'").fetchone()), (80, 95))
        c = d.execute("SELECT site_id, language FROM contacts").fetchone()
        self.assertEqual((c["site_id"], c["language"]), ("site-01", "fr"))
        self.assertEqual(tenancy.site_setting(d, "site-01", "escalation_delay_s"), "240")
        self.assertIsNone(d.execute("SELECT customer_id FROM users").fetchone()[0])        # becomes vendor staff
        self.assertEqual(tenancy.device_for_token(d, "legacy-token")["site_id"], "site-01")
        self.assertEqual(d.execute("SELECT COUNT(*) FROM sites").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
