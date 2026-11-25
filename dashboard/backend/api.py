"""NADHIR dashboard API: one server, many customers.

Every request works on one site (substation):
  - a box (X-Device-Token) always works on its own site;
  - a person works on a site of their customer, chosen in the dashboard (X-Site header).
Admins can change settings; viewers can only look. Vendor staff (no customer) see every site.
"""

import os
import re
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

from flask import Flask, g, jsonify, request, send_from_directory

import auth
import notifier
import tenancy

DB_FILE = os.getenv("NADHIR_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "nadhir.db"))
SCHEMA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
PORT = int(os.getenv("API_PORT", "8080"))
HOST = os.getenv("API_HOST", "0.0.0.0")                  # 127.0.0.1 on a server behind a proxy
# Built dashboard (npm run build). When it exists the API also serves the dashboard, so one
# process on one port is enough (used on the Raspberry Pi; Vite is only needed for development).
FRONTEND_DIST = os.getenv("NADHIR_FRONTEND", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                          "..", "frontend", "dist"))

if not os.path.exists(SCHEMA_FILE):
    sys.exit("schema.sql must sit next to api.py — take it from the team repository")

STATES = ("NORMAL", "WATCH", "INTERVENE_NOW", "SYSTEM_OFFLINE")
STATUSES = ("OK", "UNCERTAIN", "REJECTED")
LEVELS = ("WATCH", "INTERVENE_NOW", "SYSTEM_OFFLINE")
ROLES = ("electrician", "guard", "maintenance_manager", "plant_manager")
# guard: 1 = nothing visible from outside, 2 = smoke/smell/noise (area cleared, 198 called)
# electrician: 1 = acknowledged, then the decision
REPLIES = {"guard": ("1", "2"), "electrician": ("1", "COMING", "WATCH", "FALSE ALARM")}

# section-5 shapes: every key required, no extra keys, values checked by rule
READING_SPEC = {"timestamp": "iso", "site_id": "str", "dials": "list", "lamps": "list",
                "siren": "obj", "system_state": ("enum", STATES)}
DIAL_SPEC = {"dial_id": "str", "value": "num?", "unit": "str", "confidence": "conf",
             "status": ("enum", STATUSES), "message": "text"}
LAMP_SPEC = {"lamp_id": "str", "state": ("enum", ("on", "off")),
             "color": ("enum", ("red", "orange", "green", None)),
             "confidence": "conf", "status": ("enum", STATUSES)}
SIREN_SPEC = {"detected": "bool", "confidence": "conf"}
ALERT_SPEC = {"alert_id": "str", "level": ("enum", LEVELS), "created_at": "iso", "trigger": "str",
              "recipients": "list", "responses": "list", "outcome": "null"}
RECIPIENT_SPEC = {"name": "str", "role": ("enum", ROLES), "notified_at": "iso"}
RESPONSE_SPEC = {"role": ("enum", tuple(REPLIES)), "reply": "text", "replied_at": "iso"}

# What a box token may call. Everything else needs a signed-in person.
DEVICE_ENDPOINTS = {"receive_reading", "create_alert", "add_response", "get_config"}
# Limits for the settings people can change (seconds)
SETTING_LIMITS = {"escalation_delay_s": (60, 3600), "offline_alert_s": (60, 3600), "offline_timeout_s": (10, 600)}

app = Flask(__name__)
if os.getenv("NADHIR_BEHIND_PROXY") == "1":            # behind Caddy/nginx: real client IP for the login lockout
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
TELEGRAM_ON = False                                     # set at start when a bot token is configured


# ── database ─────────────────────────────────────────────────────────────
def init_db():
    db = sqlite3.connect(DB_FILE)
    try:
        tenancy.migrate(db, open(SCHEMA_FILE).read(), auth.device_token())
    finally:
        db.close()


init_db()


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_FILE, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


auth.init_app(app, get_db, DEVICE_ENDPOINTS)           # login or box token required on every /api route


@app.before_request
def pick_site():
    """g.site: the site this request works on (after auth has set g.user or g.device)."""
    g.site = None
    if g.get("device") is not None:
        g.site = g.device["site_id"]
    elif g.get("user") is not None:
        allowed = [s["site_id"] for s in tenancy.sites_for(get_db(), g.user)]
        wanted = request.headers.get("X-Site") or request.args.get("site")
        g.site = wanted if wanted in allowed else (allowed[0] if allowed else None)
        if g.site is None and request.endpoint not in ("me", "logout"):
            return fail(403, "your account has no substation yet: ask your NADHIR supplier")
    return None


def can_edit():
    return g.get("user") is not None and g.user["role"] == "admin"


def editor_only():
    return None if can_edit() else fail(403, "only an administrator can change this")


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ── validation ("follow the format to the letter") ───────────────────────
def is_iso(v):
    if not isinstance(v, str) or not v.endswith("Z"):
        return False
    try:
        datetime.fromisoformat(v.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def bad(obj, spec, path):
    """Error string when obj doesn't match spec exactly, else None. Rules:
    'iso' timestamp · 'conf' 0..1 · 'num'/'num?' number · 'bool' · 'str' non-empty ·
    'text' any string · 'list' · 'obj' · 'null' · ('enum', allowed values)."""
    if not isinstance(obj, dict):
        return f"{path} must be an object"
    if set(obj) != set(spec):
        return (f"{path}: missing {sorted(set(spec) - set(obj))} / "
                f"unexpected {sorted(set(obj) - set(spec))}")
    for k, rule in spec.items():
        v = obj[k]
        if rule == "iso":
            ok = is_iso(v)
        elif rule == "conf":
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1
        elif rule == "num":
            ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        elif rule == "num?":
            ok = v is None or (isinstance(v, (int, float)) and not isinstance(v, bool))
        elif rule == "bool":
            ok = isinstance(v, bool)
        elif rule == "str":
            ok = isinstance(v, str) and bool(v)
        elif rule == "text":
            ok = isinstance(v, str)
        elif rule == "list":
            ok = isinstance(v, list)
        elif rule == "obj":
            ok = isinstance(v, dict)
        elif rule == "null":
            ok = v is None
        else:                                          # ('enum', allowed values)
            ok = v in rule[1]
        if not ok:
            return f"{path}.{k}: invalid value (rule: {rule})"
    return None


def reading_problems(r):
    e = bad(r, READING_SPEC, "reading")
    if e:
        return [e]
    problems = []
    for i, d in enumerate(r["dials"]):
        e = bad(d, DIAL_SPEC, f"dials[{i}]")
        if e:
            problems.append(e)
        elif d["status"] == "REJECTED" and (d["value"] is not None or d["message"] != "check needed"):
            problems.append(f"dials[{i}]: a REJECTED dial must carry value null and message "
                            f"'check needed' — never an invented value")
        elif d["status"] != "REJECTED" and d["value"] is None:
            problems.append(f"dials[{i}]: value must be a number unless the dial is REJECTED")
    for i, lamp in enumerate(r["lamps"]):
        e = bad(lamp, LAMP_SPEC, f"lamps[{i}]")
        if e:
            problems.append(e)
        elif (lamp["color"] is None) != (lamp["state"] == "off"):
            problems.append(f"lamps[{i}]: color must be null exactly when the lamp is off")
    e = bad(r["siren"], SIREN_SPEC, "siren")
    if e:
        problems.append(e)
    return problems


def response_problems(x, path="response"):
    e = bad(x, RESPONSE_SPEC, path)
    if e:
        return [e]
    if x["reply"] not in REPLIES[x["role"]]:
        return [f"{path}.reply: role '{x['role']}' must reply one of {REPLIES[x['role']]}"]
    return []


def alert_problems(a):
    e = bad(a, ALERT_SPEC, "alert")
    if e:
        return [e]
    problems = []
    for i, rec in enumerate(a["recipients"]):
        e = bad(rec, RECIPIENT_SPEC, f"recipients[{i}]")
        if e:
            problems.append(e)
    for i, x in enumerate(a["responses"]):
        problems.extend(response_problems(x, f"responses[{i}]"))
    return problems


# ── small helpers ────────────────────────────────────────────────────────
def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fail(status, msg):
    return jsonify(error=msg), status


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def to_reading(row, children):
    """Rebuild the exact section-5 JSON from normalized rows."""
    dials, lamps = [], []
    for c in children:
        if c["state"] is not None:                     # lamp row
            lamps.append({"lamp_id": c["instrument_id"], "state": c["state"], "color": c["color"],
                          "confidence": c["confidence"], "status": c["status"]})
        else:                                          # dial row
            dials.append({"dial_id": c["instrument_id"], "value": c["value"], "unit": c["unit"],
                          "confidence": c["confidence"], "status": c["status"], "message": c["message"]})
    return {"timestamp": row["ts"], "site_id": row["site_id"], "dials": dials, "lamps": lamps,
            "siren": {"detected": bool(row["siren_detected"]), "confidence": row["siren_confidence"]},
            "system_state": row["system_state"]}


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"  # the dashboard calls us from a browser
    return resp



# ── who am I, which sites (dashboard start) ─────────────────────────────
@app.get("/api/me")
def me():
    db = get_db()
    sites = tenancy.sites_for(db, g.user)
    customer = None
    if g.user["customer_id"] is not None:
        row = db.execute("SELECT name FROM customers WHERE customer_id = ?", (g.user["customer_id"],)).fetchone()
        customer = row["name"] if row else None
    return jsonify(user=g.user["username"], role=g.user["role"], vendor=g.user["customer_id"] is None,
                   customer=customer, can_edit=can_edit(), site=g.site,
                   sites=[{"site_id": s["site_id"], "name": s["name"], "customer": s["customer_name"],
                           "setup_done": bool(s["setup_done"])} for s in sites])


# ── readings ─────────────────────────────────────────────────────────────
@app.post("/api/readings")
@app.post("/readings")
def receive_reading():
    r = body()
    if r is None:
        return fail(400, "expected a JSON body")
    problems = reading_problems(r)
    if problems:
        return jsonify(errors=problems), 400
    db = get_db()
    site = g.site                                      # the box's own site, whatever site_id it sent
    cur = db.execute(
        "INSERT INTO readings (site_id, ts, received_at, system_state, siren_detected, siren_confidence) "
        "VALUES (?,?,?,?,?,?)",
        (site, r["timestamp"], now_iso(), r["system_state"], int(r["siren"]["detected"]), r["siren"]["confidence"]))
    reading_id = cur.lastrowid
    for d in r["dials"]:
        db.execute("INSERT INTO instrument_readings (reading_id, instrument_id, status, confidence, "
                   "value, unit, message) VALUES (?,?,?,?,?,?,?)",
                   (reading_id, d["dial_id"], d["status"], d["confidence"], d["value"], d["unit"], d["message"]))
    for lamp in r["lamps"]:
        db.execute("INSERT INTO instrument_readings (reading_id, instrument_id, status, confidence, "
                   "value, unit, message, state, color) VALUES (?,?,?,?,?,?,?,?,?)",
                   (reading_id, lamp["lamp_id"], lamp["status"], lamp["confidence"],
                    None, None, "", lamp["state"], lamp["color"]))
    prev = db.execute("SELECT system_state FROM readings WHERE site_id = ? AND reading_id < ? "
                      "ORDER BY reading_id DESC LIMIT 1", (site, reading_id)).fetchone()
    if prev is None or prev["system_state"] != r["system_state"]:   # record every state change
        db.execute("INSERT INTO state_changes (site_id, changed_at, old_state, new_state) VALUES (?,?,?,?)",
                   (site, now_iso(), prev["system_state"] if prev else None, r["system_state"]))
    db.commit()
    return jsonify(ok=True, reading_id=reading_id, site_id=site), 201


@app.get("/api/readings")
@app.get("/readings")
def list_readings():
    limit = clamp(request.args.get("limit", 20, type=int) or 20, 1, 500)
    db = get_db()
    dial, status = request.args.get("dial"), request.args.get("status")
    if dial:                                          # curve for the instrument-detail screen
        pts = db.execute("SELECT r.ts, i.value, i.status, i.confidence, i.state, i.color "
                         "FROM instrument_readings i JOIN readings r USING (reading_id) "
                         "WHERE r.site_id = ? AND i.instrument_id = ? ORDER BY r.reading_id DESC LIMIT ?",
                         (g.site, dial, limit)).fetchall()
        points = [{"ts": p["ts"], "value": p["value"], "status": p["status"],
                   "confidence": p["confidence"], "state": p["state"], "color": p["color"]}
                  for p in reversed(pts)]
        return jsonify(dial=dial, points=points)
    if status:                                        # e.g. REJECTED → "latest unreadable readings"
        rows = db.execute("SELECT r.ts, i.instrument_id, i.status, i.message "
                          "FROM instrument_readings i JOIN readings r USING (reading_id) "
                          "WHERE r.site_id = ? AND i.status = ? ORDER BY r.reading_id DESC LIMIT ?",
                          (g.site, status, limit)).fetchall()
        return jsonify(unreadable=[dict(x) for x in rows])
    latest = db.execute("SELECT * FROM readings WHERE site_id = ? ORDER BY reading_id DESC LIMIT ?",
                        (g.site, limit)).fetchall()
    ids = [row["reading_id"] for row in latest]
    children = {}
    if ids:
        marks = ",".join("?" * len(ids))
        for c in db.execute(f"SELECT * FROM instrument_readings WHERE reading_id IN ({marks}) ORDER BY id", ids):
            children.setdefault(c["reading_id"], []).append(c)
    return jsonify(readings=[to_reading(row, children.get(row["reading_id"], [])) for row in latest])


@app.get("/api/state")
@app.get("/state")
def overall_state():
    """Last reported state, or SYSTEM_OFFLINE when no signal arrived within the timeout."""
    db = get_db()
    row = db.execute("SELECT site_id, received_at, system_state FROM readings WHERE site_id = ? "
                     "ORDER BY reading_id DESC LIMIT 1", (g.site,)).fetchone()
    timeout = tenancy.int_site_setting(db, g.site, "offline_timeout_s")
    if row is None:
        return jsonify(site_id=g.site, system_state=None, last_reported_state=None, last_signal_at=None,
                       offline_timeout_s=timeout)
    age = datetime.now(timezone.utc) - datetime.fromisoformat(row["received_at"].replace("Z", "+00:00"))
    offline = age.total_seconds() > timeout
    return jsonify(site_id=row["site_id"], last_reported_state=row["system_state"],
                   system_state="SYSTEM_OFFLINE" if offline else row["system_state"],
                   last_signal_at=row["received_at"], offline_timeout_s=timeout,
                   seconds_since_signal=round(age.total_seconds(), 1))


# ── alerts ───────────────────────────────────────────────────────────────
def site_alert(db, alert_id):
    return db.execute("SELECT * FROM alerts WHERE alert_id = ? AND site_id = ?", (alert_id, g.site)).fetchone()


@app.post("/api/alerts")
def create_alert():
    a = body()
    if a is None:
        return fail(400, "expected a JSON body")
    problems = alert_problems(a)
    if problems:
        return jsonify(errors=problems), 400
    db = get_db()
    if db.execute("SELECT 1 FROM alerts WHERE alert_id = ?", (a["alert_id"],)).fetchone():
        return fail(409, f"alert {a['alert_id']} already exists")
    last = db.execute("SELECT reading_id FROM readings WHERE site_id = ? ORDER BY reading_id DESC LIMIT 1",
                      (g.site,)).fetchone()
    snapshot = last["reading_id"] if last else None   # values/lamps/siren at alert time
    db.execute("INSERT INTO alerts (alert_id, site_id, level, created_at, trigger, outcome, snapshot_reading_id) "
               "VALUES (?,?,?,?,?,NULL,?)", (a["alert_id"], g.site, a["level"], a["created_at"], a["trigger"], snapshot))
    for rec in a["recipients"]:
        db.execute("INSERT INTO alert_recipients (alert_id, name, role, notified_at) VALUES (?,?,?,?)",
                   (a["alert_id"], rec["name"], rec["role"], rec["notified_at"]))
    for x in a["responses"]:                           # only used when replaying an alert
        db.execute("INSERT INTO alert_responses (alert_id, role, reply, replied_at) VALUES (?,?,?,?)",
                   (a["alert_id"], x["role"], x["reply"], x["replied_at"]))
    # The API notifies people (Telegram for now). An alert that already lists recipients or
    # responses was notified by its sender (the simulator) or is a replay, so it is not sent again.
    if TELEGRAM_ON and not a["recipients"] and not a["responses"]:
        notifier.queue(db, a["alert_id"])
    db.commit()
    return jsonify(ok=True, snapshot_reading_id=snapshot), 201


@app.get("/api/alerts")
def list_alerts():
    db = get_db()
    where, args = ["a.site_id = ?"], [g.site]
    for param, op in (("level", "="), ("since", ">="), ("until", "<=")):
        value = request.args.get(param)
        if not value:
            continue
        if param == "level" and value not in LEVELS:
            return fail(400, f"level must be one of {LEVELS}")
        if param != "level" and not is_iso(value):
            return fail(400, f"{param} must be ISO-8601 UTC (…Z)")
        column = "a.level" if param == "level" else "a.created_at"
        where.append(f"{column} {op} ?")
        args.append(value)
    limit = clamp(request.args.get("limit", 100, type=int) or 100, 1, 500)
    rows = db.execute(
        "SELECT a.*, "
        "(SELECT role FROM alert_responses r WHERE r.alert_id = a.alert_id ORDER BY replied_at LIMIT 1) AS first_responder, "
        "(SELECT MIN(strftime('%s', r.replied_at)) - strftime('%s', a.created_at) FROM alert_responses r "
        " WHERE r.alert_id = a.alert_id) AS first_response_s, "
        "(SELECT COUNT(*) FROM alert_responses r WHERE r.alert_id = a.alert_id) AS reply_count "
        f"FROM alerts a WHERE {' AND '.join(where)} ORDER BY a.created_at DESC LIMIT ?", (*args, limit)).fetchall()
    return jsonify(alerts=[dict(x) for x in rows])


@app.get("/api/alerts/<alert_id>")
def alert_detail(alert_id):
    db = get_db()
    a = site_alert(db, alert_id)
    if a is None:
        return fail(404, f"alert {alert_id} not found")
    recipients = [dict(x) for x in db.execute("SELECT name, role, notified_at FROM alert_recipients "
                                              "WHERE alert_id = ? ORDER BY notified_at", (alert_id,))]
    responses = [dict(x) for x in db.execute("SELECT role, reply, replied_at FROM alert_responses "
                                             "WHERE alert_id = ? ORDER BY replied_at", (alert_id,))]
    snapshot = None
    if a["snapshot_reading_id"]:
        srow = db.execute("SELECT * FROM readings WHERE reading_id = ?", (a["snapshot_reading_id"],)).fetchone()
        if srow:
            children = db.execute("SELECT * FROM instrument_readings WHERE reading_id = ? ORDER BY id",
                                  (a["snapshot_reading_id"],)).fetchall()
            snapshot = to_reading(srow, children)
    first = db.execute("SELECT MIN(strftime('%s', replied_at)) - strftime('%s', ?) FROM alert_responses "
                       "WHERE alert_id = ?", (a["created_at"], alert_id)).fetchone()[0]
    return jsonify(**dict(a), recipients=recipients, responses=responses,
                   snapshot=snapshot, first_response_s=first)


@app.post("/api/alerts/<alert_id>/responses")
def add_response(alert_id):
    x = body()
    if x is None:
        return fail(400, "expected a JSON body")
    problems = response_problems(x)
    if problems:
        return jsonify(errors=problems), 400
    db = get_db()
    if site_alert(db, alert_id) is None:
        return fail(404, f"alert {alert_id} not found")
    db.execute("INSERT INTO alert_responses (alert_id, role, reply, replied_at) VALUES (?,?,?,?)",
               (alert_id, x["role"], x["reply"], x["replied_at"]))
    db.commit()
    return jsonify(ok=True), 201


@app.patch("/api/alerts/<alert_id>")
def set_outcome(alert_id):
    if (denied := editor_only()):
        return denied
    x = body()
    if x is None or not isinstance(x.get("outcome"), str):
        return fail(400, 'expected {"outcome": "…"}')
    db = get_db()
    cur = db.execute("UPDATE alerts SET outcome = ? WHERE alert_id = ? AND site_id = ?", (x["outcome"], alert_id, g.site))
    db.commit()
    if cur.rowcount == 0:
        return fail(404, f"alert {alert_id} not found")
    return jsonify(ok=True)


@app.get("/api/review")
def morning_review():
    db = get_db()
    since = request.args.get("since")
    if since and not is_iso(since):
        return fail(400, "since must be ISO-8601 UTC (…Z)")
    if not since:
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    by_level = {row["level"]: row["n"] for row in db.execute(
        "SELECT level, COUNT(*) AS n FROM alerts WHERE site_id = ? AND created_at >= ? GROUP BY level", (g.site, since))}
    avg = db.execute("SELECT AVG(t) FROM (SELECT MIN(strftime('%s', r.replied_at)) - strftime('%s', a.created_at) AS t "
                     "FROM alerts a JOIN alert_responses r ON r.alert_id = a.alert_id "
                     "WHERE a.site_id = ? AND a.created_at >= ? GROUP BY a.alert_id)", (g.site, since)).fetchone()[0]
    false_alarms = db.execute("SELECT COUNT(*) FROM alert_responses r JOIN alerts a USING (alert_id) "
                              "WHERE a.site_id = ? AND r.reply = 'FALSE ALARM' AND r.replied_at >= ?",
                              (g.site, since)).fetchone()[0]
    return jsonify(since=since, alerts_total=sum(by_level.values()), by_level=by_level,
                   avg_first_response_s=round(avg, 1) if avg is not None else None,
                   false_alarms=false_alarms)


# ── configuration: site, thresholds, settings (Settings screen + first-login setup) ──
def site_settings(db, site):
    return {k: tenancy.site_setting(db, site, k) for k in tenancy.SITE_DEFAULTS}


@app.get("/api/config")
def get_config():
    db = get_db()
    site = db.execute("SELECT site_id, name, timezone, setup_done FROM sites WHERE site_id = ?", (g.site,)).fetchone()
    return jsonify(
        site=dict(site), timezones=tenancy.TIMEZONES,
        instruments=[dict(x) for x in db.execute("SELECT * FROM instruments WHERE site_id = ? "
                                                 "ORDER BY kind, rowid", (g.site,))],
        contacts=[contact_out(x) for x in db.execute("SELECT * FROM contacts WHERE site_id = ? "
                                                     "ORDER BY escalation_order", (g.site,))],
        settings=site_settings(db, g.site))


@app.put("/api/site")
def edit_site():
    """Substation name, timezone and alert timings."""
    if (denied := editor_only()):
        return denied
    x = body()
    if x is None:
        return fail(400, "expected a JSON body")
    name, tz = x.get("name"), x.get("timezone")
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        return fail(400, "name is required (max 80 characters)")
    if tz not in tenancy.TIMEZONES:
        return fail(400, f"timezone must be one of {tenancy.TIMEZONES}")
    settings = x.get("settings") or {}
    for key, value in settings.items():
        lo, hi = SETTING_LIMITS.get(key, (None, None))
        if lo is None:
            return fail(400, f"unknown setting {key}")
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            return fail(400, f"{key} must be a whole number of seconds from {lo} to {hi}")
    db = get_db()
    db.execute("UPDATE sites SET name = ?, timezone = ? WHERE site_id = ?", (name.strip(), tz, g.site))
    for key, value in settings.items():
        db.execute("INSERT OR REPLACE INTO site_settings (site_id, key, value) VALUES (?,?,?)", (g.site, key, str(value)))
    db.commit()
    return jsonify(ok=True)


@app.put("/api/instruments")
def edit_thresholds():
    """[{instrument_id, watch_threshold, limit_threshold, max_rise_per_min}] for the site's dials."""
    if (denied := editor_only()):
        return denied
    x = request.get_json(silent=True)
    if not isinstance(x, list) or not x:
        return fail(400, "expected a list of dials")
    db = get_db()
    dials = {r["instrument_id"]: r for r in db.execute("SELECT * FROM instruments WHERE site_id = ? AND kind = 'dial'",
                                                       (g.site,))}
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    for d in x:
        row = dials.get(d.get("instrument_id")) if isinstance(d, dict) else None
        if row is None:
            return fail(400, f"unknown dial {d.get('instrument_id') if isinstance(d, dict) else d}")
        watch, limit, rise = d.get("watch_threshold"), d.get("limit_threshold"), d.get("max_rise_per_min")
        if not (num(watch) and num(limit)):
            return fail(400, f"{row['label']}: watch and limit must be numbers")
        if watch >= limit:
            return fail(400, f"{row['label']}: the watch level must be below the limit")
        if rise is not None and not (num(rise) and rise > 0):
            return fail(400, f"{row['label']}: the rise rate must be a positive number, or empty (no rise rule)")
    for d in x:
        db.execute("UPDATE instruments SET watch_threshold = ?, limit_threshold = ?, max_rise_per_min = ? "
                   "WHERE site_id = ? AND instrument_id = ?",
                   (d["watch_threshold"], d["limit_threshold"], d.get("max_rise_per_min"), g.site, d["instrument_id"]))
    db.commit()
    return jsonify(ok=True)


@app.post("/api/setup/complete")
def complete_setup():
    if (denied := editor_only()):
        return denied
    db = get_db()
    db.execute("UPDATE sites SET setup_done = 1 WHERE site_id = ?", (g.site,))
    db.commit()
    return jsonify(ok=True)


# ── boxes (one token per Raspberry Pi) ───────────────────────────────────
@app.get("/api/devices")
def list_devices():
    rows = get_db().execute("SELECT device_id, name, created_at, last_seen_at FROM devices WHERE site_id = ? "
                            "ORDER BY device_id", (g.site,)).fetchall()
    return jsonify(devices=[dict(r) for r in rows], api_url=request.host_url.rstrip("/"))


@app.post("/api/devices")
def add_device():
    """Creates a box token for this site. It is returned once and never shown again."""
    if (denied := editor_only()):
        return denied
    x = body() or {}
    name = x.get("name") if isinstance(x.get("name"), str) and x["name"].strip() else "Box"
    db = get_db()
    token = tenancy.create_device(db, g.site, name[:60])
    db.commit()
    return jsonify(token=token, name=name[:60]), 201


@app.delete("/api/devices/<int:device_id>")
def delete_device(device_id):
    if (denied := editor_only()):
        return denied
    db = get_db()
    cur = db.execute("DELETE FROM devices WHERE device_id = ? AND site_id = ?", (device_id, g.site))
    db.commit()
    return jsonify(ok=True) if cur.rowcount else fail(404, f"box {device_id} not found")


# ── escalation contacts (per site) ───────────────────────────────────────
PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")           # E.164, ready for SMS later
LINK_MINUTES = 30


def contact_problems(x):
    if not isinstance(x.get("name"), str) or not x["name"].strip() or len(x["name"]) > 80:
        return "name is required (max 80 characters)"
    if x.get("role") not in ROLES:
        return f"role must be one of {ROLES}"
    phone = x.get("phone")
    if not isinstance(phone, str) or not PHONE_RE.match(phone.replace(" ", "")):
        return "phone must be in international format, e.g. +21698123456"
    order = x.get("escalation_order")
    if order is not None and (not isinstance(order, int) or isinstance(order, bool) or not 1 <= order <= 99):
        return "escalation_order must be a whole number from 1 to 99, or empty (not in the chain)"
    return None


def contact_out(row):
    c = dict(row)
    c["telegram_linked"] = c.pop("telegram_chat_id") is not None   # the chat ID itself stays on the server
    return c


def site_contact(db, contact_id):
    return db.execute("SELECT * FROM contacts WHERE contact_id = ? AND site_id = ?", (contact_id, g.site)).fetchone()


@app.get("/api/contacts")
def list_contacts():
    db = get_db()
    rows = db.execute("SELECT * FROM contacts WHERE site_id = ? "
                      "ORDER BY escalation_order IS NULL, escalation_order, contact_id", (g.site,))
    bot = db.execute("SELECT value FROM settings WHERE key = 'telegram_bot_username'").fetchone()
    return jsonify(contacts=[contact_out(r) for r in rows], roles=ROLES, can_edit=can_edit(),
                   telegram={"enabled": TELEGRAM_ON, "bot": bot["value"] if bot else None})


@app.post("/api/contacts")
def add_contact():
    if (denied := editor_only()):
        return denied
    x = body()
    if x is None:
        return fail(400, "expected a JSON body")
    if (problem := contact_problems(x)):
        return fail(400, problem)
    db = get_db()
    cur = db.execute("INSERT INTO contacts (site_id, name, role, phone, escalation_order) VALUES (?,?,?,?,?)",
                     (g.site, x["name"].strip(), x["role"], x["phone"].replace(" ", ""), x.get("escalation_order")))
    db.commit()
    return jsonify(contact_out(site_contact(db, cur.lastrowid))), 201


@app.put("/api/contacts/<int:contact_id>")
def edit_contact(contact_id):
    if (denied := editor_only()):
        return denied
    x = body()
    if x is None:
        return fail(400, "expected a JSON body")
    if (problem := contact_problems(x)):
        return fail(400, problem)
    db = get_db()
    cur = db.execute("UPDATE contacts SET name = ?, role = ?, phone = ?, escalation_order = ? "
                     "WHERE contact_id = ? AND site_id = ?",
                     (x["name"].strip(), x["role"], x["phone"].replace(" ", ""), x.get("escalation_order"),
                      contact_id, g.site))
    db.commit()
    if cur.rowcount == 0:
        return fail(404, f"contact {contact_id} not found")
    return jsonify(contact_out(site_contact(db, contact_id)))


@app.delete("/api/contacts/<int:contact_id>")
def delete_contact(contact_id):
    if (denied := editor_only()):
        return denied
    db = get_db()
    cur = db.execute("DELETE FROM contacts WHERE contact_id = ? AND site_id = ?", (contact_id, g.site))
    db.commit()
    return jsonify(ok=True) if cur.rowcount else fail(404, f"contact {contact_id} not found")


@app.post("/api/contacts/<int:contact_id>/telegram-link")
def telegram_link(contact_id):
    """One-time link: the contact opens it on their phone, presses Start, and the bot links the chat."""
    if (denied := editor_only()):
        return denied
    db = get_db()
    if site_contact(db, contact_id) is None:
        return fail(404, f"contact {contact_id} not found")
    bot = db.execute("SELECT value FROM settings WHERE key = 'telegram_bot_username'").fetchone()
    if not TELEGRAM_ON or not bot:
        return fail(409, "Telegram is not set up on the server (api.py telegram-setup, then restart the API)")
    code = secrets.token_urlsafe(16)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=LINK_MINUTES)).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.execute("DELETE FROM telegram_link_codes WHERE contact_id = ? OR expires_at < ?", (contact_id, now_iso()))
    db.execute("INSERT INTO telegram_link_codes (code, contact_id, expires_at) VALUES (?,?,?)", (code, contact_id, expires))
    db.commit()
    return jsonify(url=f"https://t.me/{bot['value']}?start={code}", expires_at=expires, minutes=LINK_MINUTES)


@app.delete("/api/contacts/<int:contact_id>/telegram")
def telegram_unlink(contact_id):
    if (denied := editor_only()):
        return denied
    db = get_db()
    cur = db.execute("UPDATE contacts SET telegram_chat_id = NULL WHERE contact_id = ? AND site_id = ?",
                     (contact_id, g.site))
    db.commit()
    return jsonify(ok=True) if cur.rowcount else fail(404, f"contact {contact_id} not found")


# ── built dashboard (optional) ───────────────────────────────────────────
@app.get("/", defaults={"path": ""})
@app.get("/<path:path>")
def frontend(path):
    if path.startswith("api/") or not os.path.isdir(FRONTEND_DIST):
        return jsonify(error="not found"), 404
    if path and os.path.isfile(os.path.join(FRONTEND_DIST, path)):
        return send_from_directory(FRONTEND_DIST, path)
    return send_from_directory(FRONTEND_DIST, "index.html")


# ── vendor commands ──────────────────────────────────────────────────────
def cli(argv):
    """Vendor commands. They write to the database, so they work while the API is running."""
    import argparse
    import getpass
    p = argparse.ArgumentParser(prog="api.py", description="NADHIR API. No command = start the server.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("new-customer", help="new customer: customer + first site + admin login + box token")
    a.add_argument("name", help='customer name, e.g. "ACME Plastics"')
    a.add_argument("--site", required=True, help='first substation, e.g. "Ben Arous substation"')
    a.add_argument("--admin", required=True, help="username of the customer's administrator (e.g. an email)")
    a = sub.add_parser("add-site", help="another substation for a customer, with its own box token")
    a.add_argument("customer_id", type=int)
    a.add_argument("name")
    a = sub.add_parser("add-box", help="another box (Raspberry Pi) for a site; prints its token")
    a.add_argument("site_id")
    a.add_argument("--name", default="Box")
    a = sub.add_parser("create-user", help="create a login or change its password")
    a.add_argument("username")
    a.add_argument("--customer", type=int, help="customer id (omit for vendor staff, who see every customer)")
    a.add_argument("--role", choices=("admin", "viewer"), default="admin")
    sub.add_parser("customers", help="list customers, sites, boxes and setup status")
    sub.add_parser("telegram-setup", help="save the Telegram bot token from @BotFather")
    a = sub.add_parser("test-alert", help="create a test alert; the running API sends it on Telegram")
    a.add_argument("--site", default=tenancy.DEMO_SITE)
    a.add_argument("--level", choices=LEVELS, default="WATCH")
    args = p.parse_args(argv)

    db = sqlite3.connect(DB_FILE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")

    def password_for(username):
        pw = os.getenv("NADHIR_PASSWORD")
        if pw:
            return pw, False
        if args.cmd == "new-customer":                 # generated, to hand to the customer
            return secrets.token_urlsafe(9), True
        return getpass.getpass(f"Password for {username}: "), False

    try:
        if args.cmd == "new-customer":
            if db.execute("SELECT 1 FROM users WHERE username = ?", (args.admin,)).fetchone():
                sys.exit(f"Not created: the username {args.admin} is already taken")
            customer = tenancy.create_customer(db, args.name)
            site = tenancy.create_site(db, customer, args.site)
            token = tenancy.create_device(db, site, "Box 1")
            password, generated = password_for(args.admin)
            auth.set_user(db, args.admin, password, customer_id=customer, role="admin")   # commits
            print(f"Customer {customer} '{args.name}' created, site {site} '{args.site}'.\n"
                  f"  Dashboard login : {args.admin}" + (f" / {password}   (temporary, give it privately)" if generated else "") +
                  f"\n  Box token       : {token}\n"
                  "  (shown once: put it on the Pi as NADHIR_DEVICE_TOKEN. More boxes: api.py add-box)\n"
                  "On first login the customer sets thresholds and contacts.")
        elif args.cmd == "add-site":
            if not db.execute("SELECT 1 FROM customers WHERE customer_id = ?", (args.customer_id,)).fetchone():
                sys.exit(f"No customer {args.customer_id} (see api.py customers)")
            site = tenancy.create_site(db, args.customer_id, args.name)
            token = tenancy.create_device(db, site, "Box 1")
            db.commit()
            print(f"Site {site} '{args.name}' created.\n  Box token: {token}   (shown once)")
        elif args.cmd == "add-box":
            if not db.execute("SELECT 1 FROM sites WHERE site_id = ?", (args.site_id,)).fetchone():
                sys.exit(f"No site {args.site_id} (see api.py customers)")
            token = tenancy.create_device(db, args.site_id, args.name)
            db.commit()
            print(f"Box '{args.name}' added to {args.site_id}.\n  Token: {token}   (shown once)")
        elif args.cmd == "create-user":
            if args.customer is not None and not db.execute("SELECT 1 FROM customers WHERE customer_id = ?",
                                                            (args.customer,)).fetchone():
                sys.exit(f"No customer {args.customer} (see api.py customers)")
            try:
                auth.set_user(db, args.username, password_for(args.username)[0], args.customer, args.role)
            except ValueError as e:
                sys.exit(f"Not saved: {e}")
            who = "vendor staff (all customers)" if args.customer is None else f"customer {args.customer}, {args.role}"
            print(f"User '{args.username}' saved ({who}; password stored as a salted scrypt hash).")
        elif args.cmd == "customers":
            for c in db.execute("SELECT * FROM customers ORDER BY customer_id"):
                users = [u["username"] + ("" if u["role"] == "admin" else " (viewer)") for u in
                         db.execute("SELECT username, role FROM users WHERE customer_id = ?", (c["customer_id"],))]
                print(f"{c['customer_id']:>3}  {c['name']}   users: {', '.join(users) or '-'}")
                for s in db.execute("SELECT * FROM sites WHERE customer_id = ?", (c["customer_id"],)):
                    boxes = db.execute("SELECT name, last_seen_at FROM devices WHERE site_id = ?", (s["site_id"],)).fetchall()
                    print(f"       {s['site_id']:<12} {s['name']:<30} setup {'done' if s['setup_done'] else 'NOT done'}"
                          f"   boxes: " + (", ".join(f"{b['name']} (last seen {b['last_seen_at'] or 'never'})" for b in boxes) or "-"))
            staff = [u[0] for u in db.execute("SELECT username FROM users WHERE customer_id IS NULL")]
            print(f"Vendor staff: {', '.join(staff) or '-'}")
        elif args.cmd == "telegram-setup":
            token = getpass.getpass("Bot token from @BotFather (input hidden): ").strip()
            try:
                bot = notifier.Bot(token).call("getMe")
            except RuntimeError as e:
                sys.exit(f"Not saved: {e}")
            notifier.save_token(token)
            print(f"Saved for @{bot['username']} in {notifier.TOKEN_FILE.name} (keep it private).\n"
                  "Next: restart the API. Customers link their contacts in the dashboard.")
        elif args.cmd == "test-alert":
            import uuid
            if not db.execute("SELECT 1 FROM sites WHERE site_id = ?", (args.site,)).fetchone():
                sys.exit(f"No site {args.site} (see api.py customers)")
            alert_id = f"T-{now_iso()[:19].replace('-', '').replace(':', '')}-{uuid.uuid4().hex[:6]}"
            last = db.execute("SELECT reading_id FROM readings WHERE site_id = ? ORDER BY reading_id DESC LIMIT 1",
                              (args.site,)).fetchone()
            db.execute("INSERT INTO alerts (alert_id, site_id, level, created_at, trigger, snapshot_reading_id) "
                       "VALUES (?,?,?,?,?,?)", (alert_id, args.site, args.level, now_iso(),
                                                "TEST alert from api.py test-alert", last[0] if last else None))
            notifier.queue(db, alert_id)
            db.commit()
            print(f"Test alert {alert_id} created for {args.site}. The running API sends it within ~{notifier.POLL_S} s.")
    finally:
        db.close()


if __name__ == "__main__":
    if sys.argv[1:]:
        cli(sys.argv[1:])
        sys.exit()
    print(f"Nadhir API · http://localhost:{PORT} · db: {DB_FILE}", flush=True)
    TELEGRAM_ON = notifier.start(DB_FILE)
    app.run(host=HOST, port=PORT, debug=False, use_reloader=False)
