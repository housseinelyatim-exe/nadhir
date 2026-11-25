"""Telegram alerts and escalation: the SMS flow of the design, sent on Telegram until SMS is set up.

Who receives what (design flowchart, Phase 3):

  WATCH (slow drift, limit not reached)
      Electrician only (contact 1 of the chain). No escalation: nobody is woken up at
      night, so at night the message arrives silently. He checks the trend and plans a visit.

  INTERVENE_NOW (limit reached, or two signals agree)    -- also SYSTEM_OFFLINE
      At once, to the guard(s) and the electrician:
        guard        "Alarm at the substation. Do NOT enter the room. Check from the outside."
                     replies 2 = smoke, smell or noise (clears the area, calls Civil Protection 198)
                             1 = nothing visible from outside
                     The reply is added to the alert and passed on to everyone notified.
        electrician  value, trend and time to limit; replies 1 to acknowledge, then decides
                     COMING (on site, lockout + PPE) / WATCH (keeps watching remotely) / FALSE ALARM.
      Not acknowledged within escalation_delay_s (5 min): a second, urgent message to the
      electrician (the design's voice call), then the maintenance manager, then the plant
      manager (escalation order 2, 3, ...). The first one to answer takes over.

Every message is stored in alert_recipients and every reply in alert_responses, so the
dashboard shows who was alerted, when they acknowledged, the decision and the outcome.
When no reading arrives for offline_alert_s, the server raises a SYSTEM_OFFLINE alert
itself, because a dead box cannot report its own outage.

All state lives in the database: escalation survives a restart, and an alert written by
another process (`api.py test-alert`) is picked up by the running API.
"""

import os
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import tenancy

HERE = Path(__file__).resolve().parent
TOKEN_FILE = HERE / ".telegram_token"

# (button code, value stored in alert_responses, button label)
GUARD_REPLIES = (("2", "2", "2 · Smoke, smell or noise → clear the area, call 198"),
                 ("1", "1", "1 · Nothing visible from outside"))
ACK = ("A", "1", "1 · Acknowledge")
DECISIONS = (("C", "COMING", "COMING · on site (lockout + PPE)"),
             ("W", "WATCH", "WATCH · keep watching remotely"),
             ("F", "FALSE ALARM", "FALSE ALARM · helps recalibrate"))
LEVEL_ICON = {"WATCH": "🟠", "INTERVENE_NOW": "🔴", "SYSTEM_OFFLINE": "⚫"}
POLL_S = 10                        # Telegram long-poll; also how often escalation is checked
STALE_H = 12                       # alerts older than this are no longer sent
TREND_MIN = 10                     # minutes of history used for the trend
NIGHT = (22, 6)                    # WATCH messages are silent from 22:00 to 06:00 site time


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


def options(role, acked=False):
    """Reply buttons for a message: guards answer 1/2, the others acknowledge then decide."""
    if role == "guard":
        return GUARD_REPLIES
    return DECISIONS if acked else (ACK,) + DECISIONS


def queue(db, alert_id):
    """Mark a new alert for notification (called inside the alert's INSERT transaction)."""
    db.execute("INSERT OR IGNORE INTO alert_escalations (alert_id, next_step, next_at) VALUES (?, 0, ?)",
               (alert_id, iso(now_utc())))


def site_hour(tz):
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(tz)).hour
    except Exception:                                 # no tz database (e.g. Windows without tzdata)
        return 12


def fmt(v):
    return (f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}").rstrip("0").rstrip(".")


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

    def send(self, chat_id, text, buttons=None, silent=False):
        data = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
        if silent:
            data["disable_notification"] = True
        if buttons:
            data["reply_markup"] = {"inline_keyboard": [[b] for b in buttons]}
        return self.call("sendMessage", **data)


class Notifier:
    def __init__(self, db_file, token):
        self.db_file = db_file
        self.bot = Bot(token)
        self.offset = None
        self.offline_alerts = {}           # site_id -> SYSTEM_OFFLINE alert raised here, until readings resume
        self.warned_no_contacts = set()    # sites already warned about
        self.connected = False
        self.public_url = os.getenv("NADHIR_PUBLIC_URL", "").rstrip("/")

    # ── main loop ────────────────────────────────────────────────────────
    def run(self):
        self.db = sqlite3.connect(self.db_file, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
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

    # ── who gets what, and when ──────────────────────────────────────────
    def chain(self, site):
        return self.db.execute("SELECT * FROM contacts WHERE site_id = ? AND escalation_order IS NOT NULL "
                               "AND telegram_chat_id IS NOT NULL ORDER BY escalation_order, contact_id",
                               (site,)).fetchall()

    def steps(self, level, chain, site):
        """Escalation steps: lists of (contact, kind). Step 0 is sent at once."""
        first = [(chain[0], "alert")] if chain else []
        if level == "WATCH":
            return [first]                            # electrician only, no escalation
        guards = self.db.execute("SELECT * FROM contacts WHERE site_id = ? AND role = 'guard' "
                                 "AND telegram_chat_id IS NOT NULL ORDER BY contact_id", (site,)).fetchall()
        steps = [[(g, "guard") for g in guards] + first]
        if chain:
            steps.append([(chain[0], "reminder")])    # the design's voice call to the electrician
            steps += [[(c, "alert")] for c in chain[1:]]
        return steps

    def escalate(self):
        now = now_utc()
        due = self.db.execute("SELECT e.*, a.level, a.trigger, a.site_id, a.created_at, a.snapshot_reading_id, "
                              "s.name AS site_name, s.timezone FROM alert_escalations e JOIN alerts a USING (alert_id) "
                              "JOIN sites s ON s.site_id = a.site_id "
                              "WHERE e.done = 0 AND e.next_at <= ?", (iso(now),)).fetchall()
        for e in due:
            chain = self.chain(e["site_id"])
            delay = tenancy.int_site_setting(self.db, e["site_id"], "escalation_delay_s")
            if now - parse(e["created_at"]) > timedelta(hours=STALE_H):   # e.g. waited days for a contact
                self.close(e["alert_id"])
                continue
            steps = self.steps(e["level"], chain, e["site_id"])
            if not any(steps):
                if e["site_id"] not in self.warned_no_contacts:
                    log(f"{e['alert_id']} not sent: no contact of {e['site_id']} is linked to Telegram")
                    self.warned_no_contacts.add(e["site_id"])
                continue                              # kept pending until someone is linked
            self.warned_no_contacts.discard(e["site_id"])
            step = e["next_step"]
            for contact, kind in (steps[step] if step < len(steps) else []):
                self.notify(e, contact, kind, step)   # raises -> the step is retried next loop
            if step + 1 < len(steps):
                self.db.execute("UPDATE alert_escalations SET next_step = ?, next_at = ? WHERE alert_id = ?",
                                (step + 1, iso(now + timedelta(seconds=delay)), e["alert_id"]))
            else:
                self.close(e["alert_id"])
            self.db.commit()

    def close(self, alert_id):
        self.db.execute("UPDATE alert_escalations SET done = 1 WHERE alert_id = ?", (alert_id,))
        self.db.commit()

    # ── messages ─────────────────────────────────────────────────────────
    def notify(self, alert, contact, kind, step):
        sent_before = self.db.execute("SELECT 1 FROM telegram_messages WHERE alert_id = ? AND contact_id = ?",
                                      (alert["alert_id"], contact["contact_id"])).fetchone()
        if sent_before and kind != "reminder":
            return                                    # e.g. retried step, or a guard also in the chain
        level = alert["level"]
        head = f"{LEVEL_ICON.get(level, '')} NADHIR · {level.replace('_', ' ')} · {alert['site_name']}"
        if kind == "guard":
            text = (f"{head}\nAlarm at the substation.\nDo NOT enter the room. Check from the outside.\n\n"
                    "Smoke, smell or noise?\n"
                    "2 = YES: clear the area and call Civil Protection (198)\n"
                    "1 = nothing visible from outside")
        else:
            lines = [head]
            if kind == "reminder":
                lines.insert(0, f"⏰ URGENT, 2nd attempt: no acknowledgment after "
                                f"{round((now_utc() - parse(alert['created_at'])).total_seconds() / 60)} min.")
            elif step > 0:
                lines.append(f"Escalated to you: the on-call electrician has not acknowledged.")
            lines.append(alert["trigger"])
            lines += self.readings_text(alert)
            if level == "WATCH":
                lines.append("No emergency: check the trend and time to limit, and plan a daytime visit.")
            lines.append(f"Alert {alert['alert_id']} · {alert['created_at'][11:16]} UTC")
            if self.public_url:
                lines.append(f"Live dials: {self.public_url}/#alert-detail?id={alert['alert_id']}")
            lines.append("Reply 1 to acknowledge, then decide:")
            text = "\n".join(lines)
        hour = site_hour(alert["timezone"])
        silent = level == "WATCH" and (hour >= NIGHT[0] or hour < NIGHT[1])
        # Row first, so its id can go in the buttons (Telegram limits callback data to 64 bytes).
        cur = self.db.execute("INSERT INTO telegram_messages (alert_id, contact_id, chat_id, sent_at) VALUES (?,?,?,?)",
                              (alert["alert_id"], contact["contact_id"], contact["telegram_chat_id"], iso(now_utc())))
        row_id = cur.lastrowid
        buttons = [{"text": label, "callback_data": f"r:{row_id}:{code}"} for code, _, label in options(contact["role"])]
        try:
            msg = self.bot.send(contact["telegram_chat_id"], text, buttons, silent=silent)
        except RuntimeError:
            self.db.rollback()
            raise
        sent_at = iso(now_utc())
        self.db.execute("UPDATE telegram_messages SET message_id = ?, sent_at = ? WHERE id = ?",
                        (msg["message_id"], sent_at, row_id))
        self.db.execute("INSERT INTO alert_recipients (alert_id, name, role, notified_at) VALUES (?,?,?,?)",
                        (alert["alert_id"], contact["name"], contact["role"], sent_at))
        self.db.commit()
        log(f"{alert['alert_id']}: {kind} sent to {contact['name']} ({contact['role']})"
            + (" silently (night)" if silent else ""))

    def readings_text(self, alert):
        """Value, trend and time to limit for each dial, from the reading stored with the alert."""
        reading = alert["snapshot_reading_id"]
        if not reading:
            return []
        snap = self.db.execute("SELECT ts, siren_detected, site_id FROM readings WHERE reading_id = ?", (reading,)).fetchone()
        if snap is None:
            return []
        rows = self.db.execute("SELECT ir.*, i.label, i.limit_threshold FROM instrument_readings ir "
                               "LEFT JOIN instruments i ON i.instrument_id = ir.instrument_id AND i.site_id = ? "
                               "WHERE ir.reading_id = ? ORDER BY ir.id", (snap["site_id"], reading)).fetchall()
        since = iso(parse(snap["ts"]) - timedelta(minutes=TREND_MIN))
        out = []
        for r in rows:
            name = r["label"] or r["instrument_id"].replace("_", " ")
            if r["state"] is not None:                # lamp
                if r["state"] == "on" and r["color"] in ("red", "orange"):
                    out.append(f"• {name}: ON")
                continue
            if r["value"] is None:
                out.append(f"• {name}: unreadable (check needed)")
                continue
            unit, value, limit = r["unit"] or "", r["value"], r["limit_threshold"]
            line = f"• {name}: {fmt(value)} {unit}".rstrip()
            history = self.db.execute("SELECT rd.ts, ir.value FROM instrument_readings ir JOIN readings rd USING (reading_id) "
                                      "WHERE rd.site_id = ? AND ir.instrument_id = ? AND ir.value IS NOT NULL "
                                      "AND rd.ts BETWEEN ? AND ? ORDER BY rd.ts",
                                      (snap["site_id"], r["instrument_id"], since, snap["ts"])).fetchall()
            rate = None
            if len(history) >= 2:
                minutes = (parse(history[-1]["ts"]) - parse(history[0]["ts"])).total_seconds() / 60
                if minutes >= 1:
                    rate = (history[-1]["value"] - history[0]["value"]) / minutes
                    line += f", {'+' if rate >= 0 else '−'}{fmt(abs(rate))} {unit}/min"
            if limit is not None:
                if value >= limit:
                    line += f", ABOVE the {fmt(limit)} {unit} limit"
                elif rate and rate > 0:
                    line += f", limit {fmt(limit)} {unit} in ~{max(1, round((limit - value) / rate))} min"
                else:
                    line += f" (limit {fmt(limit)} {unit})"
            out.append(line)
        if snap["siren_detected"]:
            out.append("• Siren: detected")
        return out

    def tell_others(self, alert_id, except_chat, text):
        for row in self.db.execute("SELECT DISTINCT chat_id FROM telegram_messages WHERE alert_id = ? "
                                   "AND message_id IS NOT NULL AND chat_id != ?", (alert_id, except_chat)).fetchall():
            self.safe_send(row["chat_id"], text)

    def safe_send(self, chat_id, text):
        try:
            self.bot.send(chat_id, text)
        except RuntimeError as e:
            log(str(e))

    # ── SYSTEM_OFFLINE ───────────────────────────────────────────────────
    def check_offline(self):
        """Per site: no reading for offline_alert_s → one SYSTEM_OFFLINE alert, "back online" when it returns."""
        for site in self.db.execute("SELECT site_id, MAX(received_at) AS last FROM readings GROUP BY site_id").fetchall():
            self.check_site_offline(site["site_id"], site["last"])

    def check_site_offline(self, site_id, last):
        limit = tenancy.int_site_setting(self.db, site_id, "offline_alert_s")
        silent = (now_utc() - parse(last)).total_seconds()
        if silent > limit:
            if site_id in self.offline_alerts:
                return
            raised = self.db.execute("SELECT alert_id FROM alerts WHERE site_id = ? AND level = 'SYSTEM_OFFLINE' "
                                     "AND created_at > ? ORDER BY created_at DESC LIMIT 1", (site_id, last)).fetchone()
            if raised:                                # already raised before a restart
                self.offline_alerts[site_id] = raised["alert_id"]
                return
            now = now_utc()
            alert_id = f"S-{now.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"
            snap = self.db.execute("SELECT reading_id FROM readings WHERE site_id = ? ORDER BY reading_id DESC LIMIT 1",
                                   (site_id,)).fetchone()
            self.db.execute("INSERT INTO alerts (alert_id, site_id, level, created_at, trigger, outcome, "
                            "snapshot_reading_id) VALUES (?,?, 'SYSTEM_OFFLINE', ?, ?, NULL, ?)",
                            (alert_id, site_id, iso(now),
                             f"no reading from the box for {int(silent // 60)} min {int(silent % 60)} s: "
                             "the substation is not being watched", snap["reading_id"]))
            queue(self.db, alert_id)
            self.db.commit()
            self.offline_alerts[site_id] = alert_id
            log(f"{alert_id}: {site_id} silent for {int(silent)} s, SYSTEM_OFFLINE alert raised")
        elif site_id in self.offline_alerts:
            alert_id = self.offline_alerts.pop(site_id)
            self.close(alert_id)
            self.tell_others(alert_id, "", f"✅ NADHIR back online: readings received again (alert {alert_id}).")
            log(f"{alert_id}: {site_id} readings resumed")

    # ── incoming replies ─────────────────────────────────────────────────
    def handle(self, update):
        if "callback_query" in update:
            q = update["callback_query"]
            text = self.button_reply(q)
            try:
                self.bot.call("answerCallbackQuery", callback_query_id=q["id"], text=text[:190])
            except RuntimeError as e:
                log(str(e))
        elif "message" in update and "text" in update["message"]:
            self.text_reply(update["message"])

    def message_row(self, where, args):
        return self.db.execute("SELECT m.*, c.name, c.role FROM telegram_messages m JOIN contacts c USING (contact_id) "
                               f"WHERE {where}", args).fetchone()

    def button_reply(self, q):
        try:
            _, row_id, code = q.get("data", "").split(":")
            row_id = int(row_id)
        except ValueError:
            return "Unknown button."
        msg = self.message_row("m.id = ? AND m.chat_id = ?", (row_id, str(q["message"]["chat"]["id"])))
        if msg is None:
            return "This alert is not linked to your contact."
        choice = next((o for o in options(msg["role"], msg["acked"]) if o[0] == code), None)
        if choice is None:
            return "Already recorded." if msg["answered"] or msg["acked"] else "Unknown button."
        return self.record(msg, choice, original_text=q["message"].get("text", ""))

    def text_reply(self, m):
        chat_id = str(m["chat"]["id"])
        text = m["text"].strip()
        if text.startswith("/start ") and self.link(chat_id, text.split(None, 1)[1].strip()):
            return
        contacts = self.db.execute("SELECT c.*, s.name AS site_name FROM contacts c JOIN sites s USING (site_id) "
                                   "WHERE c.telegram_chat_id = ?", (chat_id,)).fetchall()
        if not contacts:
            self.safe_send(chat_id, "This chat is not linked to a NADHIR contact.\n"
                                    "Ask the administrator for your link: dashboard → Settings → "
                                    "Escalation contacts → Link Telegram. Open it on this phone and press Start.")
            return
        msg = self.message_row("m.chat_id = ? AND m.answered = 0 AND m.message_id IS NOT NULL "
                               "ORDER BY m.id DESC LIMIT 1", (chat_id,))
        if msg:                                       # typed answer, as with an SMS
            choice = next((o for o in options(msg["role"], msg["acked"]) if o[1] == text.upper()), None)
            if choice:
                self.safe_send(chat_id, self.record(msg, choice))
                return
        contact = contacts[0]
        answers = " / ".join(o[1] for o in options(msg["role"] if msg else contact["role"], msg["acked"] if msg else False))
        where = ", ".join(f"{c['site_name']} ({c['role'].replace('_', ' ')})" for c in contacts)
        self.safe_send(chat_id, f"You are {contact['name']}, alert contact for: {where}. "
                                "NADHIR alerts arrive in this chat."
                       + (f"\nTo answer alert {msg['alert_id']}, use its buttons or type {answers}." if msg
                          else "\nNo alert is waiting for your answer."))

    def link(self, chat_id, code):
        row = self.db.execute("SELECT l.contact_id, l.expires_at, c.name, c.role, s.name AS site_name "
                              "FROM telegram_link_codes l JOIN contacts c USING (contact_id) "
                              "JOIN sites s ON s.site_id = c.site_id WHERE l.code = ?", (code,)).fetchone()
        if row is None or row["expires_at"] < iso(now_utc()):
            self.safe_send(chat_id, "This link has expired or was already used. "
                                    "Ask the administrator for a new one on the dashboard's Settings page.")
            return True
        self.db.execute("UPDATE contacts SET telegram_chat_id = ? WHERE contact_id = ?", (chat_id, row["contact_id"]))
        self.db.execute("DELETE FROM telegram_link_codes WHERE code = ?", (code,))
        self.db.commit()
        log(f"chat linked to {row['name']} ({row['role']})")
        self.safe_send(chat_id, f"✅ Linked: you are {row['name']} ({row['role'].replace('_', ' ')}) "
                                f"for {row['site_name']}.\n"
                                "Alerts will arrive in this chat. Answer them with the buttons under each message.")
        return True

    def record(self, msg, choice, original_text=None):
        code, reply, label = choice
        now = iso(now_utc())
        role, alert_id = msg["role"], msg["alert_id"]
        self.db.execute("INSERT INTO alert_responses (alert_id, role, reply, replied_at) VALUES (?,?,?,?)",
                        (alert_id, role, reply, now))
        same = "alert_id = ? AND contact_id = ?"      # the reminder and the first message count as one
        if choice is ACK:
            self.db.execute(f"UPDATE telegram_messages SET acked = 1 WHERE {same}", (alert_id, msg["contact_id"]))
        else:
            self.db.execute(f"UPDATE telegram_messages SET answered = 1, acked = 1 WHERE {same}",
                            (alert_id, msg["contact_id"]))
        if role != "guard":                           # acknowledged: stop escalating
            self.db.execute("UPDATE alert_escalations SET done = 1 WHERE alert_id = ?", (alert_id,))
        self.db.commit()
        log(f"{alert_id}: {msg['name']} ({role}) replied {reply}")

        if original_text is not None:                 # show the answer; after "1", the decision buttons
            remaining = [{"text": l, "callback_data": f"r:{msg['id']}:{c}"} for c, _, l in DECISIONS] \
                if choice is ACK else []
            try:
                self.bot.call("editMessageText", chat_id=msg["chat_id"], message_id=msg["message_id"],
                              text=f"{original_text}\n\n✓ {label} ({now[11:16]} UTC)"
                                   + ("\nNow decide:" if remaining else ""),
                              reply_markup={"inline_keyboard": [[b] for b in remaining]},
                              disable_web_page_preview=True)
            except RuntimeError as e:
                log(str(e))

        who = f"{msg['name']} ({role.replace('_', ' ')})"
        if role == "guard" and reply == "2":
            news = f"⚠️ Alert {alert_id}: guard {msg['name']} reports SMOKE, SMELL OR NOISE. Area being cleared, Civil Protection (198) called."
            answer = "Recorded. Clear the area now and call Civil Protection: 198. Do NOT enter the room."
        elif role == "guard":
            news = f"Alert {alert_id}: guard {msg['name']} sees nothing from outside (reply 1)."
            answer = "Recorded: nothing visible from outside. Stay out of the room."
        elif choice is ACK:
            news = f"Alert {alert_id}: {who} acknowledged and is deciding."
            answer = "Acknowledged. Escalation stopped. Now choose COMING, WATCH or FALSE ALARM."
        else:
            news = f"Alert {alert_id}: {who} decided {reply}."
            answer = f"Recorded: {reply}."
        self.tell_others(alert_id, msg["chat_id"], news)
        return answer


def start(db_file):
    """Start the notifier thread when a bot token is configured. Returns True if started."""
    token = bot_token()
    if not token:
        print("Telegram alerts off (run `python api.py telegram-setup` to turn them on)", flush=True)
        return False
    threading.Thread(target=Notifier(db_file, token).run, name="telegram", daemon=True).start()
    return True
