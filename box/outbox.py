"""Store-and-forward queue: no reading or alert is lost when the internet or the server is down.

Every message is written to a small SQLite file on the box first (box/outbox.db), then a
background thread sends the queue in order and deletes each message only once the server
has confirmed it. A unique id goes with every message (X-Client-Ref header), so a message
resent after a lost reply is stored only once.

  - network down / server error (5xx) → kept, retried with a growing pause (up to 1 min)
  - token refused (401/403)           → kept: the token can be fixed, nothing is lost
  - message refused as malformed (400/404/409) → dropped and logged (it would block the queue)
  - more than MAX_READINGS waiting    → the oldest readings are dropped; alerts never are
"""

import json
import sqlite3
import threading
import time
import uuid

import requests

MAX_READINGS = 60000          # about a week at one reading every 10 s (~60 MB at most)
BATCH = 200                   # messages sent per pass, so a long backlog never blocks for long


class Outbox:
    def __init__(self, path, url, headers, log, on_sent=None):
        self.path, self.url, self.headers, self.log = str(path), url.rstrip("/"), headers, log
        self.on_sent = on_sent                 # called once something was delivered (confirms an update)
        self.wake = threading.Event()
        self.online = True                     # last attempt reached the server
        self.lock = threading.Lock()
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                       "ref TEXT NOT NULL, path TEXT NOT NULL, payload TEXT NOT NULL, queued_at REAL NOT NULL)")
        waiting = self.pending()
        if waiting:
            log(f"Outbox: {waiting} message(s) from before the restart will be sent")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")  # safe on power loss, and the sender can read while we write
        return db

    def put(self, path, payload):
        """Queue a message. Returns at once; the sender thread delivers it."""
        with self.lock, self._db() as db:
            db.execute("INSERT INTO outbox (ref, path, payload, queued_at) VALUES (?,?,?,?)",
                       (uuid.uuid4().hex, path, json.dumps(payload, ensure_ascii=False), time.time()))
            n = db.execute("SELECT COUNT(*) FROM outbox WHERE path = '/api/readings'").fetchone()[0]
            if n > MAX_READINGS:
                db.execute("DELETE FROM outbox WHERE id IN (SELECT id FROM outbox WHERE path = '/api/readings' "
                           "ORDER BY id LIMIT ?)", (n - MAX_READINGS,))
                self.log(f"Outbox full: dropped the {n - MAX_READINGS} oldest reading(s)")
        self.wake.set()

    def pending(self):
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def start(self):
        threading.Thread(target=self._run, name="outbox", daemon=True).start()
        return self

    # ── sender ───────────────────────────────────────────────────────────
    def _run(self):
        pause = 2.0
        while True:
            self.wake.wait(timeout=pause)
            self.wake.clear()
            sent, ok = self.flush()
            if sent and self.on_sent:
                self.on_sent()
                self.on_sent = None
            if ok:
                pause = 2.0
                if not self.online:
                    self.online = True
                    self.log(f"Outbox: server reachable again, sent {sent} queued message(s)")
            else:
                pause = min(60.0, pause * 2)   # 2, 4, 8 ... 60 s
            if ok and self.pending():          # more backlog: keep going without waiting
                self.wake.set()

    def flush(self):
        """Send queued messages in order. Returns (number sent, True unless the server was unreachable)."""
        with self._db() as db:
            rows = db.execute("SELECT id, ref, path, payload, queued_at FROM outbox ORDER BY id LIMIT ?",
                              (BATCH,)).fetchall()
        sent = 0
        for row_id, ref, path, payload, queued_at in rows:
            outcome = self._send(ref, path, payload)
            if outcome == "retry":
                return sent, False
            with self._db() as db:
                db.execute("DELETE FROM outbox WHERE id = ?", (row_id,))
            if outcome == "sent":
                sent += 1
        return sent, True

    def _send(self, ref, path, payload):
        try:
            r = requests.post(self.url + path, data=payload.encode(), timeout=10,
                              headers={**self.headers, "Content-Type": "application/json", "X-Client-Ref": ref})
        except requests.RequestException as e:
            if self.online:
                self.online = False
                self.log(f"Outbox: server unreachable ({e.__class__.__name__}); readings are kept on the box")
            return "retry"
        if r.status_code < 300:
            return "sent"
        if r.status_code in (401, 403) or r.status_code >= 500:
            if self.online:
                self.online = False
                hint = (" — check NADHIR_DEVICE_TOKEN for this box" if r.status_code in (401, 403) else "")
                self.log(f"Outbox: server answered HTTP {r.status_code}{hint}; readings are kept on the box")
            return "retry"
        self.log(f"Outbox: {path} refused (HTTP {r.status_code}: {r.text.strip()[:200]}); message dropped")
        return "dropped"
