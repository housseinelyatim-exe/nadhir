"""Test setup: a throwaway database per test file, the backend and box on the import path.

Import this first in every test file (before api): it points NADHIR_DB at a temporary file,
so tests never touch dashboard/backend/nadhir.db.
"""

import atexit
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "dashboard" / "backend"
TMP = Path(tempfile.mkdtemp(prefix="nadhir-test-"))
atexit.register(shutil.rmtree, TMP, ignore_errors=True)

os.environ["NADHIR_DB"] = str(TMP / "test.db")
os.environ.setdefault("NADHIR_DEVICE_TOKEN", "legacy-demo-token-for-tests")
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
sys.path[:0] = [str(BACKEND), str(ROOT / "box")]

import api       # noqa: E402  (creates and migrates the test database)
import auth      # noqa: E402
import notifier  # noqa: E402
import tenancy   # noqa: E402


def db():
    conn = sqlite3.connect(os.environ["NADHIR_DB"])
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def login(username, password):
    """A test client signed in as this user."""
    client = api.app.test_client()
    r = client.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, (username, r.get_json())
    return client


def box(token):
    """Headers of a box."""
    return {"X-Device-Token": token}


def reading(value=70.0, dial="oil_temp", ts=None, state="NORMAL"):
    return {"timestamp": ts or tenancy.now_iso(), "site_id": "whatever-the-box-claims",
            "dials": [{"dial_id": dial, "value": value, "unit": "°C", "confidence": 0.9, "status": "OK", "message": ""}],
            "lamps": [], "siren": {"detected": False, "confidence": 0.0}, "system_state": state}


def alert(alert_id, level="WATCH", trigger="oil_temp above watch threshold", created_at=None):
    return {"alert_id": alert_id, "level": level, "created_at": created_at or tenancy.now_iso(),
            "trigger": trigger, "recipients": [], "responses": [], "outcome": None}


class FakeBot:
    """Stands in for Telegram: records what would be sent."""

    def __init__(self):
        self.sent, self.calls, self.n = [], [], 0

    def call(self, method, http_timeout=15, **data):
        self.calls.append((method, data))
        return {"username": "nadhir_test_bot"} if method == "getMe" else True

    def send(self, chat_id, text, buttons=None, silent=False):
        self.n += 1
        self.sent.append({"chat": str(chat_id), "text": text, "buttons": buttons or [], "silent": silent, "id": self.n})
        return {"message_id": self.n}

    def to(self, chat):
        return [m for m in self.sent if m["chat"] == str(chat)]


def notifier_with_fake_bot():
    n = notifier.Notifier(os.environ["NADHIR_DB"], "test-token")
    n.bot = FakeBot()
    n.db = db()
    return n
