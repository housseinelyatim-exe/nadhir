-- Nadhir dashboard — SQLite schema (simplified)
-- Load with:  sqlite3 nadhir.db < schema.sql   (or db.executescript() from Python)
-- In Python, run db.execute("PRAGMA foreign_keys = ON") on every connection.
-- Timestamps are ISO-8601 UTC text ("2026-11-20T02:14:05Z"): they sort correctly
-- as text and match the API format exactly.

PRAGMA foreign_keys = ON;

-- ── Customers, sites, boxes (one server, many customers) ─────────────────
-- Every customer sees only its own sites; every row below hangs off a site.

CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    brand_color TEXT,                             -- branding: main colour (#rrggbb), NULL = NADHIR blue
    logo        BLOB,                             -- branding: PNG/JPEG/WebP logo, NULL = NADHIR logo
    logo_type   TEXT
);

-- One substation. Thresholds, contacts, settings, readings and alerts are per site.
CREATE TABLE IF NOT EXISTS sites (
    site_id     TEXT PRIMARY KEY,                 -- "site-01", "s-7f3a9c2e"
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    name        TEXT NOT NULL,
    timezone    TEXT NOT NULL DEFAULT 'Africa/Tunis',
    setup_done  INTEGER NOT NULL DEFAULT 0,       -- 0 = the first-login setup screen is shown
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sites_customer ON sites (customer_id);

-- One box (Raspberry Pi). Its token decides which site its readings belong to.
CREATE TABLE IF NOT EXISTS devices (
    device_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id      TEXT NOT NULL REFERENCES sites(site_id),
    name         TEXT NOT NULL,
    token_hash   TEXT NOT NULL UNIQUE,            -- sha256 of the token; the token is shown once
    created_at   TEXT NOT NULL,
    last_seen_at TEXT,
    version      TEXT,                            -- software version the box reported
    health       TEXT,                            -- last health report (JSON: cpu temp, disk, camera, ...)
    health_at    TEXT,
    vendor_alert TEXT                             -- problems the vendor was last told about ("" = none)
);

-- Per-site settings: escalation_delay_s (300), offline_timeout_s (30), offline_alert_s (120)
CREATE TABLE IF NOT EXISTS site_settings (
    site_id TEXT NOT NULL REFERENCES sites(site_id) ON DELETE CASCADE,
    key     TEXT NOT NULL,
    value   TEXT NOT NULL,
    PRIMARY KEY (site_id, key)
);

-- Alarm sounds the box listens for (several per site). 44.1 kHz mono 16-bit WAV, 1–30 s.
CREATE TABLE IF NOT EXISTS alarm_sounds (
    sound_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id    TEXT NOT NULL REFERENCES sites(site_id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    audio      BLOB NOT NULL,
    duration_s REAL NOT NULL,
    source     TEXT NOT NULL,                     -- 'upload' (dashboard) or 'box' (recorded by the box's microphone)
    created_at TEXT NOT NULL
);

-- ── Configuration (Settings screen) ─────────────────────────────────────

-- One row per dial or lamp; dials carry the thresholds used by rules.py.
CREATE TABLE IF NOT EXISTS instruments (
    site_id          TEXT NOT NULL REFERENCES sites(site_id) ON DELETE CASCADE,
    instrument_id    TEXT NOT NULL,               -- "oil_temp", "alarm_red"
    kind             TEXT NOT NULL CHECK (kind IN ('dial','lamp')),
    label            TEXT NOT NULL,               -- display name
    unit             TEXT,                        -- dials only
    watch_threshold  REAL,                        -- dials: WATCH level
    limit_threshold  REAL,                        -- dials: limit level
    max_rise_per_min REAL,                         -- dials: drift-rate rule, NULL = none
    PRIMARY KEY (site_id, instrument_id)
);

CREATE TABLE IF NOT EXISTS contacts (
    contact_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id          TEXT NOT NULL REFERENCES sites(site_id) ON DELETE CASCADE,
    name             TEXT NOT NULL,
    role             TEXT NOT NULL CHECK (role IN
                     ('electrician','guard','maintenance_manager','plant_manager')),
    phone            TEXT NOT NULL,
    escalation_order INTEGER,                      -- 1 = first called, NULL = not in chain
    telegram_chat_id TEXT,                         -- Telegram alerts (until SMS); NULL = not linked
    language         TEXT NOT NULL DEFAULT 'fr'    -- language of this person's alerts: fr, en
);

CREATE INDEX IF NOT EXISTS idx_contacts_site ON contacts (site_id, escalation_order);

-- Server-wide key/value (telegram_bot_username). Site settings are in site_settings.
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- ── Measurements (Overview + instrument detail) ─────────────────────────

-- One row per received reading (= one POST). Siren lives here: 1:1 with a reading.
CREATE TABLE IF NOT EXISTS readings (
    reading_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id          TEXT NOT NULL,
    ts               TEXT NOT NULL,               -- device timestamp
    received_at      TEXT NOT NULL,               -- server clock; MAX(received_at) drives SYSTEM_OFFLINE
    system_state     TEXT NOT NULL CHECK (system_state IN
                     ('NORMAL','WATCH','INTERVENE_NOW','SYSTEM_OFFLINE')),
    siren_detected   INTEGER NOT NULL CHECK (siren_detected IN (0,1)),
    siren_confidence REAL,
    client_ref       TEXT                          -- the box's id for this message: a resend is stored once
);
CREATE INDEX IF NOT EXISTS idx_readings_site_ts ON readings (site_id, ts);
CREATE UNIQUE INDEX IF NOT EXISTS idx_readings_ref ON readings (site_id, client_ref);

-- One row per dial or lamp value inside a reading. Dials fill value/unit/message,
-- lamps fill state/color; the other side stays NULL. No FK on instrument_id so a
-- reading can never be rejected just because its instrument is not configured yet.
CREATE TABLE IF NOT EXISTS instrument_readings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    reading_id    INTEGER NOT NULL REFERENCES readings(reading_id) ON DELETE CASCADE,
    instrument_id TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('OK','UNCERTAIN','REJECTED')),
    confidence    REAL CHECK (confidence BETWEEN 0 AND 1),
    value         REAL,                           -- dials; NULL when REJECTED, never invented
    unit          TEXT,
    message       TEXT NOT NULL DEFAULT '',       -- "check needed" when REJECTED
    state         TEXT CHECK (state IN ('on','off')),            -- lamps
    color         TEXT CHECK (color IN ('red','orange','green')) -- lamps; NULL when off
);
CREATE INDEX IF NOT EXISTS idx_inst_readings_instrument ON instrument_readings (instrument_id, reading_id);  -- curves
CREATE INDEX IF NOT EXISTS idx_inst_readings_status     ON instrument_readings (status, instrument_id);      -- "latest unreadable"

-- Every state change is recorded with its time.
CREATE TABLE IF NOT EXISTS state_changes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id    TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    old_state  TEXT,                              -- NULL for the very first state
    new_state  TEXT NOT NULL,
    reason     TEXT                               -- trigger string from rules.py
);

-- ── Alerts (alert log, alert detail, morning review) ────────────────────

CREATE TABLE IF NOT EXISTS alerts (
    alert_id            TEXT PRIMARY KEY,         -- "A-0007"
    site_id             TEXT NOT NULL,
    level               TEXT NOT NULL CHECK (level IN ('WATCH','INTERVENE_NOW','SYSTEM_OFFLINE')),
    created_at          TEXT NOT NULL,
    trigger             TEXT NOT NULL,
    outcome             TEXT,                     -- filled in the next morning: label + note, readable
    outcome_category    TEXT,                     -- real_fixed, real_followup, false_vision, false_sound, false_test, nothing_found
    outcome_by          TEXT,                     -- username who recorded it
    outcome_at          TEXT,
    snapshot_reading_id INTEGER REFERENCES readings(reading_id)  -- values/lamps/siren at alert time
);
CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts (created_at);
CREATE INDEX IF NOT EXISTS idx_alerts_site    ON alerts (site_id, created_at);
CREATE INDEX IF NOT EXISTS idx_alerts_level   ON alerts (level, created_at);

-- Who was notified; escalation steps are extra rows, ordered by notified_at.
CREATE TABLE IF NOT EXISTS alert_recipients (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id    TEXT NOT NULL REFERENCES alerts(alert_id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    role        TEXT NOT NULL,
    notified_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recipients_alert ON alert_recipients (alert_id);

CREATE TABLE IF NOT EXISTS alert_responses (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id   TEXT NOT NULL REFERENCES alerts(alert_id) ON DELETE CASCADE,
    role       TEXT NOT NULL,
    reply      TEXT NOT NULL,                     -- guard '1'/'2'; others '1' (ack) then 'COMING','WATCH','FALSE ALARM'
    replied_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_responses_alert ON alert_responses (alert_id);

-- Telegram notifier (notifier.py): escalation progress, one row per notified alert.
CREATE TABLE IF NOT EXISTS alert_escalations (
    alert_id  TEXT PRIMARY KEY REFERENCES alerts(alert_id) ON DELETE CASCADE,
    next_step INTEGER NOT NULL DEFAULT 0,          -- index in the escalation chain
    next_at   TEXT NOT NULL,                       -- when that contact is notified
    done      INTEGER NOT NULL DEFAULT 0           -- 1 = answered, chain finished or resolved
);
CREATE INDEX IF NOT EXISTS idx_escalations_due ON alert_escalations (done, next_at);

-- One-time links made on the Settings page; /start <code> links the chat to the contact.
CREATE TABLE IF NOT EXISTS telegram_link_codes (
    code       TEXT PRIMARY KEY,
    contact_id INTEGER NOT NULL REFERENCES contacts(contact_id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);

-- One row per Telegram alert message; its id goes in the reply buttons.
CREATE TABLE IF NOT EXISTS telegram_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id   TEXT NOT NULL REFERENCES alerts(alert_id) ON DELETE CASCADE,
    contact_id INTEGER NOT NULL REFERENCES contacts(contact_id) ON DELETE CASCADE,
    chat_id    TEXT NOT NULL,
    message_id INTEGER,                            -- NULL until Telegram accepted it
    sent_at    TEXT NOT NULL,
    acked      INTEGER NOT NULL DEFAULT 0,        -- replied "1" (acknowledged), decision still to come
    answered   INTEGER NOT NULL DEFAULT 0         -- final answer given (guard 1/2, or a decision)
);
CREATE INDEX IF NOT EXISTS idx_telegram_alert ON telegram_messages (alert_id);
CREATE INDEX IF NOT EXISTS idx_telegram_chat  ON telegram_messages (chat_id, answered);

-- ── Handy queries ───────────────────────────────────────────────────────
-- Last signal received (offline check):  SELECT MAX(received_at) FROM readings;
-- Response time of the first responder, per alert:
--   SELECT a.alert_id,
--          MIN(strftime('%s', r.replied_at)) - strftime('%s', a.created_at) AS first_response_s
--   FROM alerts a JOIN alert_responses r USING (alert_id) GROUP BY a.alert_id;
-- Nightly false alarms:
--   SELECT COUNT(*) FROM alert_responses WHERE reply = 'FALSE ALARM' AND replied_at >= :since;
-- ── Dashboard users (login) ─────────────────────────────────────────────
-- Only a salted scrypt hash of each password is stored, never the password.
-- customer_id NULL = vendor staff (sees every customer). role: admin edits, viewer only looks.
CREATE TABLE IF NOT EXISTS users (
    username      TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    customer_id   INTEGER REFERENCES customers(customer_id),
    role          TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('admin','viewer')),
    language      TEXT NOT NULL DEFAULT 'en'      -- dashboard language: en, fr
);
