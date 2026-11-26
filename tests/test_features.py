"""Outcomes, monthly report, alarm sounds, branding, box health + vendor alerts, vendor API, OTA offers, languages."""

import io
import json
import unittest
import wave
from datetime import datetime, timedelta, timezone

from _env import ROOT, api, auth, box, db, login, alert, notifier, notifier_with_fake_bot, reading, tenancy

import bundle  # box/bundle.py


def wav(seconds=2.0, rate=44100, channels=1):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"\x00\x01" * int(seconds * rate) * channels)
    return buf.getvalue()


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class Features(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = db()
        cls.a = tenancy.onboard(d, "Feature Co", "Gabes", "f@f", "password-feat-1", auth.set_user)
        cls.other = tenancy.onboard(d, "Other Co", "Nabeul", "o@o", "password-oth-1", auth.set_user)
        auth.set_user(d, "v@f", "password-view-1", cls.a["customer_id"], "viewer")
        auth.set_user(d, "staff", "password-staff-1")
        cls.A, cls.O = login("f@f", "password-feat-1"), login("o@o", "password-oth-1")
        cls.V, cls.S = login("v@f", "password-view-1"), login("staff", "password-staff-1")
        cls.c = api.app.test_client()
        cls.h = box(cls.a["token"])

    # ── outcomes (flowchart step 6) ──
    def test_outcome_recording(self):
        self.c.post("/api/alerts", json=alert("OUT-1"), headers=self.h)
        r = self.A.patch("/api/alerts/OUT-1", json={"category": "false_vision", "note": "glare"})
        self.assertEqual(r.get_json()["outcome"], "False alarm: camera or reading error: glare")
        self.assertEqual(self.A.patch("/api/alerts/OUT-1", json={"category": "oops"}).status_code, 400)
        self.assertEqual(self.V.patch("/api/alerts/OUT-1", json={"category": "real_fixed"}).status_code, 403)
        self.assertEqual(self.O.patch("/api/alerts/OUT-1", json={"category": "real_fixed"}).status_code, 404)
        detail = self.A.get("/api/alerts/OUT-1").get_json()
        self.assertEqual((detail["outcome_category"], detail["outcome_by"]), ("false_vision", "f@f"))
        self.assertGreaterEqual(self.A.get("/api/review").get_json()["outcomes"].get("false_vision", 0), 1)

    # ── monthly report ──
    def test_report_uptime_counts_silences(self):
        d = db()
        start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        t = start
        while t < start + timedelta(hours=10):
            if not (start + timedelta(hours=4) <= t < start + timedelta(hours=6)):       # 2-hour outage
                d.execute("INSERT INTO readings (site_id, ts, received_at, system_state, siren_detected) VALUES (?,?,?,?,0)",
                          (self.other["site_id"], iso(t), iso(t), "NORMAL"))
            t += timedelta(seconds=60)
        d.commit()
        r = self.O.get("/api/report?month=" + start.strftime("%Y-%m")).get_json()
        self.assertGreaterEqual(r["offline_s"], 2 * 3600)                                # the outage is counted
        self.assertLess(r["uptime_pct"], 100)
        self.assertEqual(self.O.get("/api/report?month=2026-13").status_code, 400)

    # ── alarm sounds ──
    def test_alarm_sounds(self):
        up = lambda client, data, **kw: client.post("/api/alarm-sounds?name=Siren", data=data,
                                                     headers={"Content-Type": "audio/wav", **kw})
        r = up(self.A, wav())
        self.assertEqual(r.status_code, 201, r.get_json())
        sid = r.get_json()["sound_id"]
        self.assertIn("44.1 kHz mono", up(self.A, wav(rate=48000, channels=2)).get_json()["error"])
        self.assertEqual(up(self.A, b"not audio").get_json()["error"], "not a WAV file")
        self.assertEqual(up(self.V, wav()).status_code, 403)
        self.assertEqual(self.c.get(f"/api/alarm-sounds/{sid}/audio", headers=self.h).data[:4], b"RIFF")   # box downloads
        self.assertEqual(self.O.get(f"/api/alarm-sounds/{sid}/audio").status_code, 404)                 # other customer
        self.A.post("/api/alarm-sounds/record", json={"name": "From the box"})
        orders = self.c.post("/api/devices/health", json={"version": "v-x"}, headers=self.h).get_json()
        self.assertEqual(orders["record"]["name"], "From the box")
        self.assertIn(str(sid), orders["sounds"])
        self.assertEqual(self.c.post("/api/alarm-sounds?name=Rec", data=wav(), headers={**self.h, "Content-Type": "audio/wav"}).status_code, 201)
        self.assertIsNone(self.c.post("/api/devices/health", json={"version": "v-x"}, headers=self.h).get_json()["record"])

    # ── branding ──
    def test_branding(self):
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
        self.assertEqual(self.A.post("/api/branding/logo", data=png, headers={"Content-Type": "image/png"}).status_code, 200)
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        self.assertEqual(self.A.post("/api/branding/logo", data=svg).status_code, 400)
        self.assertEqual(self.A.put("/api/branding", json={"color": "#b3261e"}).status_code, 200)
        self.assertEqual(self.A.put("/api/branding", json={"color": "red; x"}).status_code, 400)
        brand = self.A.get("/api/me").get_json()["brand"]
        self.assertEqual((brand["color"], brand["logo"]), ("#b3261e", True))
        self.assertFalse(self.O.get("/api/me").get_json()["brand"]["logo"])                          # not shared

    # ── languages ──
    def test_languages(self):
        self.assertEqual(self.A.put("/api/me/language", json={"language": "fr"}).status_code, 200)
        self.assertEqual(self.A.get("/api/me").get_json()["language"], "fr")
        self.assertEqual(self.A.put("/api/me/language", json={"language": "ar"}).status_code, 400)
        r = self.A.post("/api/contacts", json={"name": "G", "role": "guard", "phone": "+21612345678", "language": "en"})
        self.assertEqual(r.get_json()["language"], "en")

    # ── box health + vendor alerts ──
    def test_health_problems_and_vendor_alerts(self):
        token = tenancy.create_device(db_ := db(), self.a["site_id"], "Health box"); db_.commit()
        h = box(token)
        self.c.post("/api/devices/health", json={"version": "v-1", "cpu_temp_c": 81.0, "camera_ok": False}, headers=h)
        dev = next(x for x in self.A.get("/api/devices").get_json()["devices"] if x["name"] == "Health box")
        self.assertIn("CPU at 81.0 °C", dev["problems"])
        self.assertIn("no image from the camera", dev["problems"])
        n = notifier_with_fake_bot()
        n.set_setting("vendor_chats", json.dumps(["555"])); n.db.commit()
        n.check_fleet(); n.check_fleet()
        msgs = [m["text"] for m in n.bot.to("555") if "Health box" in m["text"]]
        self.assertEqual(len(msgs), 1)                                                              # told once
        self.c.post("/api/devices/health", json={"version": "v-1", "cpu_temp_c": 55.0, "camera_ok": True}, headers=h)
        n.check_fleet()
        self.assertIn("OK again", [m["text"] for m in n.bot.to("555") if "Health box" in m["text"]][-1])

    # ── vendor API ──
    def test_vendor_api(self):
        r = self.S.post("/api/vendor/customers", json={"name": "New Co", "site": "Sousse", "admin": "n@n"}).get_json()
        self.assertTrue(r["password"] and r["token"])
        new_admin = login("n@n", r["password"])
        self.assertEqual(self.S.post("/api/vendor/customers", json={"name": "X", "site": "Y", "admin": "n@n"}).status_code, 400)
        pw = self.S.post("/api/vendor/users/n@n/password").get_json()["password"]
        login("n@n", pw)
        self.assertEqual(api.app.test_client().post("/api/login", json={"username": "n@n", "password": r["password"]}).status_code, 401)
        self.assertEqual(self.S.post("/api/vendor/users/staff/password").status_code, 404)                 # not vendor staff
        self.assertEqual(new_admin.get("/api/vendor/overview").status_code, 403)
        names = [c["name"] for c in self.S.get("/api/vendor/overview").get_json()["customers"]]
        self.assertIn("New Co", names)

    # ── over-the-air updates ──
    def test_ota_offer(self):
        version, raw, sha = api.current_bundle()
        self.assertEqual(version, bundle.version(ROOT))
        self.assertEqual(self.c.get("/api/box/bundle", headers=self.h).data, raw)
        offer = lambda report: self.c.post("/api/devices/health", json=report, headers=self.h).get_json()["update"]
        self.assertEqual(offer({"version": "v-old"}), {"version": version, "sha256": sha})
        self.assertIsNone(offer({"version": version}))                                             # up to date
        self.assertIsNone(offer({"version": "v-old", "rolled_back_from": version}))                # failed there
        self.S.put(f"/api/vendor/sites/{self.a['site_id']}/updates", json={"auto": False})
        self.assertIsNone(offer({"version": "v-old"}))                                             # updates off
        self.S.put(f"/api/vendor/sites/{self.a['site_id']}/updates", json={"auto": True})

    # ── store-and-forward: a resend is stored once ──
    def test_resent_reading_is_stored_once(self):
        h = {**self.h, "X-Client-Ref": "same-ref"}
        self.assertEqual(self.c.post("/api/readings", json=reading(), headers=h).status_code, 201)
        second = self.c.post("/api/readings", json=reading(), headers=h)
        self.assertEqual((second.status_code, second.get_json()["duplicate"]), (200, True))


class Rules(unittest.TestCase):
    """dashboard/backend/rules.py: NORMAL / WATCH / INTERVENE_NOW / SYSTEM_OFFLINE."""
    NOW = datetime(2026, 11, 20, 2, 0, 0, tzinfo=timezone.utc)
    FRESH = "2026-11-20T01:59:58Z"

    def state(self, dials=(), lamps=(), siren=False, last=FRESH, history=None):
        import rules
        return rules.evaluate(list(dials), list(lamps), {"detected": siren}, last, now=self.NOW, history=history).state

    dial = staticmethod(lambda v, s="OK", i="oil_temp": {"dial_id": i, "value": v, "status": s})
    red = {"lamp_id": "alarm_red", "state": "on", "color": "red", "status": "OK"}
    green = {"lamp_id": "run_green", "state": "on", "color": "green", "status": "OK"}

    def test_levels(self):
        self.assertEqual(self.state([self.dial(70)]), "NORMAL")
        self.assertEqual(self.state([self.dial(88)]), "WATCH")
        self.assertEqual(self.state([self.dial(105)]), "INTERVENE_NOW")

    def test_two_signals_together_mean_intervene(self):
        self.assertEqual(self.state([self.dial(88)], [self.red]), "INTERVENE_NOW")
        self.assertEqual(self.state([self.dial(88)], siren=True), "INTERVENE_NOW")
        self.assertEqual(self.state([], [self.red], siren=True), "INTERVENE_NOW")
        self.assertEqual(self.state([], [self.red]), "WATCH")
        self.assertEqual(self.state([], siren=True), "WATCH")

    def test_green_lamp_is_not_an_alarm(self):
        self.assertEqual(self.state([self.dial(70)], [self.green]), "NORMAL")

    def test_never_uses_an_unreadable_value(self):
        self.assertEqual(self.state([self.dial(None, "REJECTED")]), "NORMAL")

    def test_silence_beats_everything(self):
        self.assertEqual(self.state([self.dial(105)], last="2026-11-20T01:59:00Z"), "SYSTEM_OFFLINE")
        self.assertEqual(self.state([], last=None), "SYSTEM_OFFLINE")

    def test_rising_too_fast_is_a_drift(self):
        history = {"oil_temp": [(self.NOW - timedelta(seconds=60), 60.0)]}         # +10 °C in 1 min, limit 3/min
        self.assertEqual(self.state([self.dial(70)], history=history), "WATCH")
        slow = {"oil_temp": [(self.NOW - timedelta(seconds=60), 69.0)]}
        self.assertEqual(self.state([self.dial(70)], history=slow), "NORMAL")

    def test_self_test_passes(self):
        import subprocess, sys
        r = subprocess.run([sys.executable, str(ROOT / "dashboard" / "backend" / "rules.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
