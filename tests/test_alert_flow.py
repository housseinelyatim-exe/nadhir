"""Telegram alerts follow the Phase 3 flowchart: who gets what, replies, escalation, languages, sites."""

import unittest
from datetime import timedelta

from _env import auth, db, notifier, notifier_with_fake_bot, tenancy


def contact(d, site, name, role, order, chat, lang="fr"):
    d.execute("INSERT INTO contacts (site_id, name, role, phone, escalation_order, telegram_chat_id, language) "
              "VALUES (?,?,?,?,?,?,?)", (site, name, role, "+21612345678", order, chat, lang))


class Flow(unittest.TestCase):
    def setUp(self):
        d = db()
        self.site = tenancy.create_site(d, tenancy.create_customer(d, "Flow Co"), "Bizerte")
        self.other = tenancy.create_site(d, tenancy.create_customer(d, "Other Co"), "Other plant")
        d.execute("INSERT OR REPLACE INTO site_settings VALUES (?, 'escalation_delay_s', '0')", (self.site,))
        Flow.n_setup = getattr(Flow, "n_setup", 0) + 1
        p = str(100 + Flow.n_setup)                          # unique numeric chat ids per test
        self.chat = {k: f"{p}{v}" for k, v in dict(ali="1", sami="2", nour="3", guard="4", other="9").items()}
        contact(d, self.site, "Ali", "electrician", 1, self.chat["ali"], "fr")
        contact(d, self.site, "Sami", "maintenance_manager", 2, self.chat["sami"], "en")
        contact(d, self.site, "Nour", "plant_manager", 3, self.chat["nour"], "fr")
        contact(d, self.site, "Karim", "guard", None, self.chat["guard"], "fr")
        contact(d, self.other, "Somebody", "electrician", 1, self.chat["other"], "fr")
        d.commit()
        self.n = notifier_with_fake_bot()

    def new_alert(self, alert_id, level, created_at=None, site=None):
        d = self.n.db
        d.execute("INSERT INTO alerts (alert_id, site_id, level, created_at, trigger) VALUES (?,?,?,?,?)",
                  (alert_id, site or self.site, level, created_at or tenancy.now_iso(), "oil_temp above limit"))
        notifier.queue(d, alert_id)
        d.commit()
        return alert_id

    def recipients(self, alert_id):
        return [r[0] for r in self.n.db.execute("SELECT name FROM alert_recipients WHERE alert_id = ? ORDER BY id", (alert_id,))]

    def responses(self, alert_id):
        return [tuple(r) for r in self.n.db.execute("SELECT role, reply FROM alert_responses WHERE alert_id = ? ORDER BY id", (alert_id,))]

    def press(self, msg, code):
        btn = next(b for b in msg["buttons"] if b["callback_data"].endswith(":" + code))
        self.n.handle({"update_id": 1, "callback_query": {"id": "q", "data": btn["callback_data"], "from": {},
                       "message": {"chat": {"id": int(msg["chat"])}, "message_id": msg["id"], "text": msg["text"]}}})

    def type(self, chat, text):
        self.n.handle({"update_id": 2, "message": {"chat": {"id": int(chat)}, "text": text}})

    def test_watch_goes_to_the_electrician_only_without_escalation(self):
        a = self.new_alert(f"W-{self.site}", "WATCH")
        for _ in range(4):
            self.n.escalate()
        self.assertEqual(self.recipients(a), ["Ali"])
        self.assertIn("SURVEILLANCE", self.n.bot.to(self.chat["ali"])[0]["text"])      # Ali gets French

    def test_intervene_now_guard_and_electrician_at_once(self):
        a = self.new_alert(f"I-{self.site}", "INTERVENE_NOW")
        self.n.escalate()
        self.assertEqual(sorted(self.recipients(a)), ["Ali", "Karim"])
        guard = self.n.bot.to(self.chat["guard"])[0]
        self.assertIn("N'entrez PAS", guard["text"])
        self.assertEqual([b["callback_data"][-1] for b in guard["buttons"]], ["2", "1"])

    def test_guard_reply_is_shared_and_does_not_stop_escalation(self):
        a = self.new_alert(f"G-{self.site}", "INTERVENE_NOW")
        self.n.escalate()
        self.press(self.n.bot.to(self.chat["guard"])[0], "2")
        self.assertIn("198", self.n.bot.to(self.chat["ali"])[-1]["text"])               # Ali told
        self.n.escalate()                                                              # still escalates
        self.assertIn("Ali", self.recipients(a)[2:])                                   # 2nd attempt to Ali

    def test_acknowledge_then_decide(self):
        a = self.new_alert(f"A-{self.site}", "INTERVENE_NOW")
        self.n.escalate()
        ali = self.n.bot.to(self.chat["ali"])[0]
        self.press(ali, "A")
        self.n.escalate()
        self.assertEqual(sorted(self.recipients(a)), ["Ali", "Karim"])                 # escalation stopped
        decisions = self.n.bot.calls[-2][1]["reply_markup"]["inline_keyboard"]       # buttons swapped for decisions
        self.press({**ali, "buttons": [row[0] for row in decisions]}, "C")
        self.assertEqual(self.responses(a), [("electrician", "1"), ("electrician", "COMING")])

    def test_full_chain_when_nobody_answers(self):
        a = self.new_alert(f"C-{self.site}", "INTERVENE_NOW")
        for _ in range(5):
            self.n.escalate()
        self.assertEqual(self.recipients(a), ["Karim", "Ali", "Ali", "Sami", "Nour"])
        self.assertIn("2e tentative", self.n.bot.to(self.chat["ali"])[-1]["text"])
        self.assertIn("Escalated to you", self.n.bot.to(self.chat["sami"])[0]["text"])  # Sami gets English

    def test_first_to_answer_takes_over_with_typed_words(self):
        a = self.new_alert(f"T-{self.site}", "INTERVENE_NOW")
        self.n.escalate(); self.n.escalate(); self.n.escalate()                     # up to Sami
        self.type(self.chat["sami"], "1")
        self.n.escalate()
        self.assertNotIn("Nour", self.recipients(a))
        self.type(self.chat["sami"], "fausse alerte")                                # French word, English contact
        self.assertEqual(self.responses(a), [("maintenance_manager", "1"), ("maintenance_manager", "FALSE ALARM")])

    def test_other_site_is_never_contacted(self):
        self.new_alert(f"O-{self.site}", "INTERVENE_NOW")
        for _ in range(5):
            self.n.escalate()
        self.assertEqual(self.n.bot.to(self.chat["other"]), [])

    def test_forged_button_from_another_chat_is_refused(self):
        self.new_alert(f"F-{self.site}", "INTERVENE_NOW")
        self.n.escalate()
        ali = self.n.bot.to(self.chat["ali"])[0]
        self.press({**ali, "chat": "999999"}, "A")
        self.assertEqual(self.n.bot.calls[-1][0], "answerCallbackQuery")
        self.assertEqual(self.responses(f"F-{self.site}"), [])

    def test_late_alert_is_marked_delayed(self):
        old = notifier.iso(notifier.now_utc() - timedelta(minutes=40))
        self.new_alert(f"L-{self.site}", "INTERVENE_NOW", created_at=old)
        self.n.escalate()
        self.assertIn("Retardé par une coupure réseau", self.n.bot.to(self.chat["ali"])[0]["text"])

    def test_silent_box_raises_offline_alert_once_and_back_online(self):
        d = self.n.db
        ten_min_ago = notifier.iso(notifier.now_utc() - timedelta(minutes=10))
        d.execute("INSERT INTO readings (site_id, ts, received_at, system_state, siren_detected) VALUES (?,?,?,?,0)",
                  (self.site, ten_min_ago, ten_min_ago, "NORMAL"))
        d.commit()
        self.n.check_site_offline(self.site, ten_min_ago)
        self.n.check_site_offline(self.site, ten_min_ago)
        n_off = d.execute("SELECT COUNT(*) FROM alerts WHERE site_id = ? AND level = 'SYSTEM_OFFLINE'", (self.site,)).fetchone()[0]
        self.assertEqual(n_off, 1)
        self.n.escalate()
        self.n.check_site_offline(self.site, tenancy.now_iso())
        self.assertIn("de nouveau en ligne", self.n.bot.to(self.chat["ali"])[-1]["text"])

    def test_one_time_link_works_once(self):
        d = self.n.db
        cid = d.execute("SELECT contact_id FROM contacts WHERE name = 'Nour' AND site_id = ?", (self.site,)).fetchone()[0]
        d.execute("INSERT INTO telegram_link_codes VALUES ('code-' || ?, ?, '2099-01-01T00:00:00Z')", (self.site, cid))
        d.commit()
        self.type("777001", f"/start code-{self.site}")
        self.assertIn("Lié", self.n.bot.to("777001")[-1]["text"])
        self.type("777002", f"/start code-{self.site}")
        self.assertIn("expired", self.n.bot.to("777002")[-1]["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
