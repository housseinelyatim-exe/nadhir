"""Telegram alerts and escalation (stands in for the planned SMS escalation).

Uses the same data as the SMS design: the `contacts` escalation chain, the
`escalation_delay_s` setting, and the guard / electrician replies of the API spec.

  1. A new alert goes to the first contact of the chain (INTERVENE_NOW: all guards too).
  2. Each message has reply buttons (typing the reply also works, like an SMS answer).
     A reply is stored in `alert_responses`; the other recipients are told who answered.
  3. When no one in the chain answers within `escalation_delay_s`, the next contact is
     notified. Every notification is stored in `alert_recipients`, so the dashboard
     timeline shows the escalation. A guard's reply is passed on but does not stop it.
  4. When no reading arrives for `offline_alert_s`, a SYSTEM_OFFLINE alert is created
     (the box cannot report its own outage) and contacts are told when readings resume.

All state lives in the database, so escalation survives a restart and an alert written
by another process (`api.py test-alert`) is picked up by the running API.
"""

import os
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
TOKEN_FILE = HERE / ".telegram_token"

# (stored reply, button label). Stored values are the ones the API accepts for each role.
ELECTRICIAN_REPLIES = (("COMING", "On my way"), ("WATCH", "Keep watching"), ("FALSE ALARM", "False alarm"))
GUARD_REPLIES = (("1", "1 · Problem visible on site"), ("2", "2 · All looks normal"))
LEVEL_ICON = {"WATCH": "🟠", "INTERVENE_NOW": "🔴", "SYSTEM_OFFLINE": "⚫"}
POLL_S = 10                        # Telegram long-poll; also how often escalation is checked
STALE_H = 12                       # alerts older than this are no longer sent


def log(msg):
    print(f"[telegram] {msg}", flush=True)


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def bot_token():
    """TELEGRAM_BOT_TOKEN, else the file written by `api.py telegram-setup`."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token and TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text().strip()
    return token or None


def save_token(token):
    TOKEN_FILE.write_text(token.strip())
    TOKEN_FILE.chmod(0o600)


def replies_for(role):
    return GUARD_REPLIES if role == "guard" else ELECTRICIAN_REPLIES


def queue(db, alert_id):
    """Mark a new alert for notification (called inside the alert's INSERT transaction)."""
    db.execute("INSERT OR IGNORE INTO alert_escalations (alert_id, next_step, next_at) VALUES (?, 0, ?)",
               (alert_id, iso(now_utc())))


def int_setting(db, key, default):
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    try:
        return int(row[0]) if row else default
    except ValueError:
        return default


class Bot:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}/"

    def call(self, method, http_timeout=15, **data):
        try:
            r = requests.post(self.base + method, json=data, timeout=http_timeout)
            body = r.json()
        except (requests.RequestException, ValueError) as e:
            raise RuntimeError(f"Telegram unreachable ({e.__class__.__name__}), retrying") from None
        if not body.get("ok"):
            raise RuntimeError(f"Telegram {method} failed: {body.get('description', r.status_code)}")
        return body["result"]

    def send(self, chat_id, text, buttons=None):
        data = {"chat_id": chat_id, "text": text}
        if buttons:
            data["reply_markup"] = {"inline_keyboard": [[b] for b in buttons]}
        return self.call("sendMessage", **data)


class Notifier:
    def __init__(self, db_file, token):
        self.db_file = db_file
        self.bot = Bot(token)
        self.offset = None
        self.offline_alert = None          # SYSTEM_OFFLINE alert raised here, until readings resume
        self.warned_no_contacts = False

    # ── main loop ────────────────────────────────────────────────────────
    def run(self):
        self.db = sqlite3.connect(self.db_file, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.connected = False
        while True:
            if not self.connected:
                self.connect()
            try:
                updates = self.bot.call("getUpdates", http_timeout=POLL_S + 10, offset=self.offset,
                                        timeout=POLL_S, allowed_updates=["message", "callback_query"])
                for update in updates:
                    self.offset = update["update_id"] + 1
                    self.handle(update)
            except RuntimeError as e:
                log(str(e))
                time.sleep(5)
            try:
                self.check_offline()
                self.escalate()
            except RuntimeError as e:
                log(str(e))
            except Exception as e:                       # never let one bad row stop alerting
                log(f"error: {e!r}")
                self.db.rollback()
                time.sleep(5)

    def connect(self):
        """Remember the bot's username: the Settings page builds t.me/<bot>?start=<code> links with it."""
        try:
            username = self.bot.call("getMe")["username"]
        except RuntimeError as e:
            log(str(e))
            return
        self.db.execute("INSERT INTO settings (key, value) VALUES ('telegram_bot_username', ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (username,))
        self.db.commit()
        self.connected = True
        log(f"connected as @{username}")

    # ── sending and escalation ───────────────────────────────────────────
    def chain(self):
        return self.db.execute("SELECT * FROM contacts WHERE escalation_order IS NOT NULL "
                               "AND telegram_chat_id IS NOT NULL ORDER BY escalation_order, contact_id").fetchall()

    def escalate(self):
        now = now_utc()
        due = self.db.execute("SELECT e.*, a.level, a.trigger, a.site_id, a.created_at FROM alert_escalations e "
                              "JOIN alerts a USING (alert_id) WHERE e.done = 0 AND e.next_at <= ?",
                              (iso(now),)).fetchall()
        if not due:
            return
        chain = self.chain()
        if not chain:
            if not self.warned_no_contacts:
                log("alert not sent: no contact has a Telegram chat linked (see `api.py add-contact`)")
                self.warned_no_contacts = True
            return                                        # kept pending until a contact is linked
        self.warned_no_contacts = False
        delay = int_setting(self.db, "escalation_delay_s", 300)
        for e in due:
            if now - parse(e["created_at"]) > timedelta(hours=STALE_H):   # e.g. waited days for a contact
                self.db.execute("UPDATE alert_escalations SET done = 1 WHERE alert_id = ?", (e["alert_id"],))
                self.db.commit()
                continue
            step = e["next_step"]
            targets = [chain[step]] if step < len(chain) else []
            if step == 0 and e["level"] == "INTERVENE_NOW":
                targets += self.db.execute("SELECT * FROM contacts WHERE role = 'guard' "
                                           "AND telegram_chat_id IS NOT NULL").fetchall()
            previous = chain[step - 1] if 0 < step <= len(chain) else None
            for contact in targets:
                self.notify(e, contact, step, len(chain), previous)  # raises -> retried next loop
            if step + 1 < len(chain):
                self.db.execute("UPDATE alert_escalations SET next_step = ?, next_at = ? WHERE alert_id = ?",
                                (step + 1, iso(now + timedelta(seconds=delay)), e["alert_id"]))
            else:
                self.db.execute("UPDATE alert_escalations SET done = 1 WHERE alert_id = ?", (e["alert_id"],))
            self.db.commit()

    def notify(self, alert, contact, step, chain_len, previous):
        already = self.db.execute("SELECT 1 FROM telegram_messages WHERE alert_id = ? AND contact_id = ?",
                                  (alert["alert_id"], contact["contact_id"])).fetchone()
        if already:
            return
        lines = [f"{LEVEL_ICON.get(alert['level'], '')} NADHIR · {alert['level'].replace('_', ' ')}",
                 alert["trigger"],
                 f"{alert['site_id']} · {alert['created_at'][11:16]} UTC · alert {alert['alert_id']}"]
        if previous is not None:
            minutes = round((now_utc() - parse(alert["created_at"])).total_seconds() / 60)
            lines.append(f"Escalated to you: no answer from {previous['name']} after {minutes} min.")
        if contact["role"] != "guard" and contact["escalation_order"] is not None:
            lines.append(f"You are contact {step + 1} of {chain_len}.")
        lines.append("Reply with a button below:")
        # Row first, so its id can go in the buttons (Telegram limits callback data to 64 bytes).
        cur = self.db.execute("INSERT INTO telegram_messages (alert_id, contact_id, chat_id, sent_at) "
                              "VALUES (?,?,?,?)", (alert["alert_id"], contact["contact_id"],
                                                   contact["telegram_chat_id"], iso(now_utc())))
        row_id = cur.lastrowid
        buttons = [{"text": label, "callback_data": f"r:{row_id}:{i}"}
                   for i, (_, label) in enumerate(replies_for(contact["role"]))]
        try:
            msg = self.bot.send(contact["telegram_chat_id"], "\n".join(lines), buttons)
        except RuntimeError:
            self.db.rollback()
            raise
        sent_at = iso(now_utc())
        self.db.execute("UPDATE telegram_messages SET message_id = ?, sent_at = ? WHERE id = ?",
                        (msg["message_id"], sent_at, row_id))
        self.db.execute("INSERT INTO alert_recipients (alert_id, name, role, notified_at) VALUES (?,?,?,?)",
                        (alert["alert_id"], contact["name"], contact["role"], sent_at))
        self.db.commit()
        log(f"{alert['alert_id']}: sent to {contact['name']} ({contact['role']})")

    def tell_others(self, alert_id, except_chat, text):
        for row in self.db.execute("SELECT DISTINCT chat_id FROM telegram_messages WHERE alert_id = ? "
                                   "AND message_id IS NOT NULL AND chat_id != ?", (alert_id, except_chat)).fetchall():
            try:
                self.bot.send(row["chat_id"], text)
            except RuntimeError as e:
                log(str(e))

    # ── SYSTEM_OFFLINE ───────────────────────────────────────────────────
    def check_offline(self):
        last = self.db.execute("SELECT MAX(received_at) FROM readings").fetchone()[0]
        if last is None:
            return                                        # nothing ever reported: nothing to lose
        limit = int_setting(self.db, "offline_alert_s", 120)
        silent = (now_utc() - parse(last)).total_seconds()
        if silent > limit:
            if self.offline_alert:
                return
            raised = self.db.execute("SELECT alert_id FROM alerts WHERE level = 'SYSTEM_OFFLINE' "
                                     "AND created_at > ? ORDER BY created_at DESC LIMIT 1", (last,)).fetchone()
            if raised:                                    # already raised before a restart
                self.offline_alert = raised["alert_id"]
                return
            now = now_utc()
            alert_id = f"S-{now.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"
            snap = self.db.execute("SELECT site_id, reading_id FROM readings ORDER BY reading_id DESC LIMIT 1").fetchone()
            self.db.execute("INSERT INTO alerts (alert_id, site_id, level, created_at, trigger, outcome, "
                            "snapshot_reading_id) VALUES (?,?, 'SYSTEM_OFFLINE', ?, ?, NULL, ?)",
                            (alert_id, snap["site_id"], iso(now),
                             f"no reading from the box for {int(silent // 60)} min {int(silent % 60)} s",
                             snap["reading_id"]))
            queue(self.db, alert_id)
            self.db.commit()
            self.offline_alert = alert_id
            log(f"{alert_id}: box silent for {int(silent)} s, SYSTEM_OFFLINE alert raised")
        elif self.offline_alert:
            alert_id, self.offline_alert = self.offline_alert, None
            self.db.execute("UPDATE alert_escalations SET done = 1 WHERE alert_id = ?", (alert_id,))
            self.db.commit()
            self.tell_others(alert_id, "", f"✅ NADHIR back online: readings received again (alert {alert_id}).")
            log(f"{alert_id}: readings resumed")

    # ── incoming replies ─────────────────────────────────────────────────
    def handle(self, update):
        if "callback_query" in update:
            q = update["callback_query"]
            text = self.button_reply(q)
            try:
                self.bot.call("answerCallbackQuery", callback_query_id=q["id"], text=text)
            except RuntimeError as e:
                log(str(e))
        elif "message" in update and "text" in update["message"]:
            self.text_reply(update["message"])

    def button_reply(self, q):
        try:
            _, row_id, index = q.get("data", "").split(":")
            row_id, index = int(row_id), int(index)
        except ValueError:
            return "Unknown button."
        chat_id = str(q["message"]["chat"]["id"])
        msg = self.db.execute("SELECT m.*, c.name, c.role FROM telegram_messages m JOIN contacts c USING (contact_id) "
                              "WHERE m.id = ? AND m.chat_id = ?", (row_id, chat_id)).fetchone()
        if msg is None:
            return "This alert is not linked to your contact."
        options = replies_for(msg["role"])
        if not 0 <= index < len(options):
            return "Unknown button."
        return self.record(msg, *options[index], original_text=q["message"].get("text", ""))

    def text_reply(self, m):
        chat_id = str(m["chat"]["id"])
        text = m["text"].strip()
        if text.startswith("/start ") and self.link(chat_id, text.split(None, 1)[1].strip()):
            return
        contact = self.db.execute("SELECT * FROM contacts WHERE telegram_chat_id = ?", (chat_id,)).fetchone()
        if contact is None:
            self.safe_send(chat_id, "This chat is not linked to a NADHIR contact.\n"
                                    "Ask the administrator for your link: dashboard → Settings → "
                                    "Escalation contacts → Link Telegram. Open it on this phone and press Start.")
            return
        options = replies_for(contact["role"])
        match = next((o for o in options if o[0] == text.upper()), None)
        msg = self.db.execute("SELECT m.*, c.name, c.role FROM telegram_messages m JOIN contacts c USING (contact_id) "
                              "WHERE m.chat_id = ? AND m.answered = 0 AND m.message_id IS NOT NULL "
                              "ORDER BY m.id DESC LIMIT 1", (chat_id,)).fetchone()
        if match and msg:
            self.safe_send(chat_id, self.record(msg, *match))
            return
        replies = " / ".join(o[0] for o in options)
        self.safe_send(chat_id, f"Registered as {contact['name']} ({contact['role'].replace('_', ' ')}). "
                                f"Alerts arrive here.\nTo answer an alert, use its buttons or type {replies}."
                       + ("" if msg else "\nNo alert is waiting for your answer."))

    def link(self, chat_id, code):
        row = self.db.execute("SELECT l.contact_id, l.expires_at, c.name, c.role FROM telegram_link_codes l "
                              "JOIN contacts c USING (contact_id) WHERE l.code = ?", (code,)).fetchone()
        if row is None or row["expires_at"] < iso(now_utc()):
            self.safe_send(chat_id, "This link has expired or was already used. "
                                    "Ask the administrator for a new one on the dashboard's Settings page.")
            return True
        self.db.execute("UPDATE contacts SET telegram_chat_id = NULL WHERE telegram_chat_id = ?", (chat_id,))
        self.db.execute("UPDATE contacts SET telegram_chat_id = ? WHERE contact_id = ?", (chat_id, row["contact_id"]))
        self.db.execute("DELETE FROM telegram_link_codes WHERE code = ?", (code,))
        self.db.commit()
        log(f"chat linked to {row['name']} ({row['role']})")
        self.safe_send(chat_id, f"✅ Linked: you are {row['name']} ({row['role'].replace('_', ' ')}) for NADHIR.\n"
                                "Alerts will arrive in this chat. Answer them with the buttons under each message.")
        return True

    def record(self, msg, reply, label, original_text=None):
        if msg["answered"]:
            return "Your reply was already recorded."
        now = iso(now_utc())
        role = msg["role"]
        self.db.execute("INSERT INTO alert_responses (alert_id, role, reply, replied_at) VALUES (?,?,?,?)",
                        (msg["alert_id"], role, reply, now))
        self.db.execute("UPDATE telegram_messages SET answered = 1 WHERE id = ?", (msg["id"],))
        if role != "guard":                               # someone in charge answered: stop escalating
            self.db.execute("UPDATE alert_escalations SET done = 1 WHERE alert_id = ?", (msg["alert_id"],))
        self.db.commit()
        log(f"{msg['alert_id']}: {msg['name']} ({role}) replied {reply}")
        if original_text is not None:                     # replace the buttons with the answer
            try:
                self.bot.call("editMessageText", chat_id=msg["chat_id"], message_id=msg["message_id"],
                              text=f"{original_text}\n\n✓ You replied: {label} ({now[11:16]} UTC)")
            except RuntimeError as e:
                log(str(e))
        self.tell_others(msg["alert_id"], msg["chat_id"],
                         f"Alert {msg['alert_id']}: {msg['name']} ({role.replace('_', ' ')}) replied: {label}.")
        return f"Recorded: {label}"

    def safe_send(self, chat_id, text):
        try:
            self.bot.send(chat_id, text)
        except RuntimeError as e:
            log(str(e))


def start(db_file):
    """Start the notifier thread when a bot token is configured. Returns True if started."""
    token = bot_token()
    if not token:
        print("Telegram alerts off (run `python api.py telegram-setup` to turn them on)", flush=True)
        return False
    threading.Thread(target=Notifier(db_file, token).run, name="telegram", daemon=True).start()
    return True
