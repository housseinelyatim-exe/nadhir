"""Customers, sites and boxes: one server, many customers.

    customer ─┬─ users        (admin edits, viewer only looks; customer_id NULL = vendor staff)
              └─ sites ─┬─ devices        (each box has its own token → its readings land in its site)
                        ├─ instruments    (thresholds per gauge)
                        ├─ contacts       (the site's own escalation chain)
                        ├─ site_settings  (escalation delay, offline alert, ...)
                        └─ readings, alerts, replies

`migrate()` brings any older single-site database to this layout. Its data becomes the
"Demo" customer's site "site-01", and the old shared device token keeps working for it.
"""

import hashlib
import secrets
import uuid
from datetime import datetime, timezone

SCHEMA_VERSION = 5
DEMO_SITE = "site-01"
LANGUAGES = ("fr", "en")
SITE_DEFAULTS = {"escalation_delay_s": "300", "offline_timeout_s": "30", "offline_alert_s": "120"}
TIMEZONES = ("Africa/Tunis", "Africa/Algiers", "Africa/Casablanca", "Africa/Cairo", "Africa/Tripoli",
             "Europe/Paris", "Europe/London", "Asia/Riyadh", "Asia/Dubai", "UTC")
# Default instruments of a new site (the same gauges as box/box_config.json); thresholds are
# then set by the customer on the first-login setup screen.
SEED_INSTRUMENTS = [
    ("oil_temp", "dial", "Oil temperature", "°C", 85, 100, 2.0),
    ("winding_temp", "dial", "Winding temperature", "°C", 105, 120, 2.0),
    ("pressure", "dial", "Pressure", "bar", 2.0, 2.5, None),
    ("alarm_red", "lamp", "Red alarm lamp", None, None, None, None),
    ("alarm_orange", "lamp", "Orange alarm lamp", None, None, None, None),
    ("run_green", "lamp", "Green run lamp", None, None, None, None),
]


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _cols(db, table):
    return [c[1] for c in db.execute(f"PRAGMA table_info({table})")]


def _has(db, table):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


# ── creating things ──────────────────────────────────────────────────────
def create_customer(db, name):
    return db.execute("INSERT INTO customers (name, created_at) VALUES (?, ?)", (name.strip(), now_iso())).lastrowid


def create_site(db, customer_id, name, site_id=None, timezone_name="Africa/Tunis"):
    site_id = site_id or f"s-{uuid.uuid4().hex[:8]}"
    db.execute("INSERT INTO sites (site_id, customer_id, name, timezone, created_at) VALUES (?,?,?,?,?)",
               (site_id, customer_id, name.strip(), timezone_name, now_iso()))
    db.executemany("INSERT OR IGNORE INTO site_settings (site_id, key, value) VALUES (?,?,?)",
                   [(site_id, k, v) for k, v in SITE_DEFAULTS.items()])
    db.executemany("INSERT OR IGNORE INTO instruments VALUES (?,?,?,?,?,?,?,?)",
                   [(site_id, *row) for row in SEED_INSTRUMENTS])
    return site_id


def create_device(db, site_id, name, token=None):
    """Returns the box's token. Only its hash is stored, so it is shown once."""
    token = token or secrets.token_urlsafe(32)
    db.execute("INSERT INTO devices (site_id, name, token_hash, created_at) VALUES (?,?,?,?)",
               (site_id, name.strip(), token_hash(token), now_iso()))
    return token


def onboard(db, customer_name, site_name, admin, password, set_user):
    """New customer: customer + first site + first box + admin login. Returns the one-time secrets."""
    if db.execute("SELECT 1 FROM users WHERE username = ?", (admin,)).fetchone():
        raise ValueError(f"the username {admin} is already taken")
    if len(password) < 8:
        raise ValueError("the password must be at least 8 characters")
    customer = create_customer(db, customer_name)
    site = create_site(db, customer, site_name)
    token = create_device(db, site, "Box 1")
    set_user(db, admin, password, customer_id=customer, role="admin")      # commits
    return {"customer_id": customer, "site_id": site, "token": token}


def temp_password():
    return secrets.token_urlsafe(9)


# ── lookups ──────────────────────────────────────────────────────────────
def device_for_token(db, token):
    if not token:
        return None
    return db.execute("SELECT * FROM devices WHERE token_hash = ?", (token_hash(token),)).fetchone()


def sites_for(db, user):
    """Sites a user may open: their customer's, or every site for vendor staff."""
    if user["customer_id"] is None:
        return db.execute("SELECT s.*, c.name AS customer_name FROM sites s JOIN customers c USING (customer_id) "
                          "ORDER BY c.name, s.name").fetchall()
    return db.execute("SELECT s.*, c.name AS customer_name FROM sites s JOIN customers c USING (customer_id) "
                      "WHERE s.customer_id = ? ORDER BY s.name", (user["customer_id"],)).fetchall()


def site_setting(db, site_id, key):
    row = db.execute("SELECT value FROM site_settings WHERE site_id = ? AND key = ?", (site_id, key)).fetchone()
    return row[0] if row else SITE_DEFAULTS.get(key)


def int_site_setting(db, site_id, key):
    try:
        return int(site_setting(db, site_id, key))
    except (TypeError, ValueError):
        return int(SITE_DEFAULTS[key])


# ── box health ───────────────────────────────────────────────────────────
SILENT_S = 600                 # a box not heard from for 10 min is "silent" (vendor alert)


def health_problems(device, now=None):
    """[(code, text)] for a device row: what the vendor should know about."""
    import json
    if not device["last_seen_at"]:
        return []                                   # never connected: not installed yet
    now = now or datetime.now(timezone.utc)
    last = datetime.strptime(device["last_seen_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    silent = (now - last).total_seconds()
    if silent > SILENT_S:
        return [("silent", f"silent for {int(silent // 60)} min")]
    try:
        h = json.loads(device["health"] or "{}")
    except ValueError:
        h = {}
    out = []
    if (h.get("cpu_temp_c") or 0) >= 75:
        out.append(("hot", f"CPU at {h['cpu_temp_c']} °C"))
    if h.get("throttled"):
        out.append(("power", "under-voltage or throttling"))
    if h.get("disk_free_mb") is not None and h["disk_free_mb"] < 500:
        out.append(("disk", f"only {h['disk_free_mb']} MB of disk left"))
    if h.get("camera_ok") is False:
        out.append(("camera", "no image from the camera"))
    if h.get("mic_ok") is False:
        out.append(("mic", "microphone not working"))
    if (h.get("outbox_waiting") or 0) > 100:
        out.append(("backlog", f"{h['outbox_waiting']} readings waiting to be sent"))
    return out


# ── migration ────────────────────────────────────────────────────────────
def migrate(db, schema_sql, legacy_token):
    """Create or upgrade the database. Safe to run at every start."""
    version = db.execute("PRAGMA user_version").fetchone()[0]
    old = version < 1 and _has(db, "contacts")                     # a single-site database (before v1)
    old_settings = {}
    if old:
        if "telegram_chat_id" not in _cols(db, "contacts"):
            db.execute("ALTER TABLE contacts ADD COLUMN telegram_chat_id TEXT")
        if _has(db, "telegram_messages") and "acked" not in _cols(db, "telegram_messages"):
            db.execute("ALTER TABLE telegram_messages ADD COLUMN acked INTEGER NOT NULL DEFAULT 0")
        if "site_id" not in _cols(db, "contacts"):
            db.execute(f"ALTER TABLE contacts ADD COLUMN site_id TEXT NOT NULL DEFAULT '{DEMO_SITE}'")
        if "customer_id" not in _cols(db, "users"):
            db.execute("ALTER TABLE users ADD COLUMN customer_id INTEGER")      # existing users = vendor staff
            db.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'")
        if "site_id" not in _cols(db, "instruments"):                           # new primary key: rebuild
            db.execute("ALTER TABLE instruments RENAME TO instruments_v0")
        old_settings = {k: v for k, v in db.execute("SELECT key, value FROM settings") if k in SITE_DEFAULTS}
        db.commit()

    if _has(db, "readings") and "client_ref" not in _cols(db, "readings"):       # v2: box store-and-forward
        db.execute("ALTER TABLE readings ADD COLUMN client_ref TEXT")
        db.commit()
    # v5: branding + languages (each table checked on its own: very old databases lack some tables)
    for table, col, decl in (("customers", "brand_color", "TEXT"), ("customers", "logo", "BLOB"),
                             ("customers", "logo_type", "TEXT"),
                             ("contacts", "language", "TEXT NOT NULL DEFAULT 'fr'"),
                             ("users", "language", "TEXT NOT NULL DEFAULT 'en'")):
        if _has(db, table) and col not in _cols(db, table):
            db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    db.commit()
    if _has(db, "devices") and "health" not in _cols(db, "devices"):             # v4: box health
        for col in ("version", "health", "health_at", "vendor_alert"):
            db.execute(f"ALTER TABLE devices ADD COLUMN {col} TEXT")
        db.commit()
    if _has(db, "alerts") and "outcome_category" not in _cols(db, "alerts"):     # v3: structured outcomes
        for col in ("outcome_category", "outcome_by", "outcome_at"):
            db.execute(f"ALTER TABLE alerts ADD COLUMN {col} TEXT")
        db.commit()
    db.executescript(schema_sql)                                       # creates whatever is missing

    if not db.execute("SELECT 1 FROM sites WHERE site_id = ?", (DEMO_SITE,)).fetchone():
        customer = create_customer(db, "Demo")
        create_site(db, customer, "Demo substation", site_id=DEMO_SITE)
    if old:
        if _has(db, "instruments_v0"):
            db.execute("DELETE FROM instruments WHERE site_id = ?", (DEMO_SITE,))
            db.execute("INSERT INTO instruments SELECT ?, * FROM instruments_v0", (DEMO_SITE,))
            db.execute("DROP TABLE instruments_v0")
        for k, v in old_settings.items():
            db.execute("INSERT OR REPLACE INTO site_settings (site_id, key, value) VALUES (?,?,?)", (DEMO_SITE, k, v))
            db.execute("DELETE FROM settings WHERE key = ?", (k,))
    if legacy_token and not device_for_token(db, legacy_token):      # the simulator / first box keep working
        create_device(db, DEMO_SITE, "Demo box (shared token)", token=legacy_token)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    db.commit()
