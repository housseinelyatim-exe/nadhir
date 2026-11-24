"""Login for the NADHIR dashboard.

- Passwords are never stored: only a salted scrypt hash (werkzeug), checked in constant time.
- A successful login sets a signed, HttpOnly session cookie (expires after SESSION_HOURS).
- Devices (box, simulator) authenticate with a shared token in the X-Device-Token header.
- Repeated failed logins from one address are blocked for a while.

Create or update a user:   python api.py create-user <username>
"""

import hmac
import os
import secrets
import time
from datetime import timedelta
from pathlib import Path

from flask import jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

HERE = Path(__file__).resolve().parent
SESSION_HOURS = 12
MAX_FAILURES, BLOCK_SECONDS = 5, 300
PUBLIC = {"/api/login", "/api/logout", "/api/me", "/api/health"}   # plus the built dashboard files (endpoint "frontend")
# Spent on unknown usernames too, so response time doesn't reveal which usernames exist.
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))

_failures = {}                                     # address -> [count, first failure time]


def secret_from(env, filename):
    """Secret from an environment variable, else from a local file created on first use (gitignored)."""
    value = os.getenv(env, "").strip()
    if value:
        return value
    path = HERE / filename
    if not path.exists():
        path.write_text(secrets.token_urlsafe(32))
        path.chmod(0o600)
    return path.read_text().strip()


def device_token():
    return secret_from("NADHIR_DEVICE_TOKEN", ".device_token")


def init_app(app, get_db):
    app.secret_key = secret_from("NADHIR_SECRET_KEY", ".secret_key")
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      SESSION_COOKIE_SECURE=os.getenv("NADHIR_HTTPS") == "1",
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=SESSION_HOURS))
    token = device_token()

    def is_device():
        given = request.headers.get("X-Device-Token", "")
        return bool(given) and hmac.compare_digest(given, token)

    @app.before_request
    def require_login():
        if request.method == "OPTIONS" or request.path in PUBLIC or request.endpoint == "frontend":
            return None
        if session.get("user") or is_device():
            return None
        return jsonify(error="login required"), 401

    @app.post("/api/login")
    def login():
        addr = request.remote_addr or "?"
        count, since = _failures.get(addr, (0, 0))
        if count >= MAX_FAILURES and time.time() - since < BLOCK_SECONDS:
            wait = int(BLOCK_SECONDS - (time.time() - since))
            return jsonify(error=f"Too many failed attempts. Try again in {wait // 60 + 1} min."), 429
        data = request.get_json(silent=True) or {}
        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))
        row = get_db().execute("SELECT password_hash FROM users WHERE username = ?", (username,)).fetchone()
        ok = check_password_hash(row["password_hash"] if row else DUMMY_HASH, password) and row is not None
        if not ok:
            if time.time() - since >= BLOCK_SECONDS:
                count, since = 0, time.time()
            _failures[addr] = (count + 1, since)
            return jsonify(error="Wrong username or password."), 401
        _failures.pop(addr, None)
        session.clear()
        session.permanent = True
        session["user"] = username
        return jsonify(user=username)

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify(ok=True)

    @app.get("/api/health")
    def health():
        """Lets you (and the login page) check that this is the NADHIR API, with login support."""
        return jsonify(app="nadhir", login=True)

    @app.get("/api/me")
    def me():
        if session.get("user"):
            return jsonify(user=session["user"])
        return jsonify(error="login required"), 401


def set_user(db, username, password):
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?) "
               "ON CONFLICT(username) DO UPDATE SET password_hash = excluded.password_hash",
               (username, generate_password_hash(password)))
    db.commit()
