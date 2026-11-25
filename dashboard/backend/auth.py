"""Login for the NADHIR dashboard.

- Passwords are never stored: only a salted scrypt hash (werkzeug), checked in constant time.
- A successful login sets a signed, HttpOnly session cookie (expires after SESSION_HOURS).
- Each box authenticates with its own token (X-Device-Token header). Only a hash is stored,
  and the token decides which site the box writes to. A box can only call the box endpoints.
- Each user belongs to one customer (or to the vendor, customer_id NULL) and is admin or viewer.
- Repeated failed logins from one address are blocked for a while.

Users and boxes are created with the commands in `python api.py --help`.
"""

import os
import secrets
import time
from datetime import timedelta
from pathlib import Path

from flask import g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

HERE = Path(__file__).resolve().parent
SESSION_HOURS = 12
MAX_FAILURES, BLOCK_SECONDS = 5, 300
PUBLIC = {"/api/login", "/api/logout", "/api/health"}   # plus the built dashboard files (endpoint "frontend")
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
    """The original shared token, kept as the Demo site's box (simulator, first prototype)."""
    return secret_from("NADHIR_DEVICE_TOKEN", ".device_token")


def init_app(app, get_db, device_endpoints):
    import tenancy
    app.secret_key = secret_from("NADHIR_SECRET_KEY", ".secret_key")
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      SESSION_COOKIE_SECURE=os.getenv("NADHIR_HTTPS") == "1",
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=SESSION_HOURS))

    @app.before_request
    def require_login():
        g.user = g.device = None
        if request.method == "OPTIONS" or request.path in PUBLIC or request.endpoint == "frontend":
            return None
        db = get_db()
        if session.get("user"):
            g.user = db.execute("SELECT * FROM users WHERE username = ?", (session["user"],)).fetchone()
            if g.user is not None:
                return None
            session.clear()                            # user deleted since login
        given = request.headers.get("X-Device-Token", "")
        if given:
            g.device = tenancy.device_for_token(db, given)
            if g.device is None:
                return jsonify(error="unknown device token"), 401
            if request.endpoint not in device_endpoints:
                return jsonify(error="a box token can't use this endpoint"), 403
            db.execute("UPDATE devices SET last_seen_at = ? WHERE device_id = ?",
                       (tenancy.now_iso(), g.device["device_id"]))
            db.commit()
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


def set_user(db, username, password, customer_id=None, role="admin"):
    """Create a user, or change an existing user's password (customer and role are kept)."""
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    if role not in ("admin", "viewer"):
        raise ValueError("role must be admin or viewer")
    db.execute("INSERT INTO users (username, password_hash, customer_id, role) VALUES (?,?,?,?) "
               "ON CONFLICT(username) DO UPDATE SET password_hash = excluded.password_hash",
               (username, generate_password_hash(password), customer_id, role))
    db.commit()
