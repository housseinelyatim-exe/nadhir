# NADHIR dashboard

**https://dashboard.nadhir-app.tech** — Flask API + SQLite (`backend/`) and a React dashboard (`frontend/`), hosted on the NADHIR server (see [`../deploy/README.md`](../deploy/README.md)). Boxes send to the same address (`API_URL=https://dashboard.nadhir-app.tech`).

## Pages

| Page | Shows |
|---|---|
| Overview | Current state, each gauge with value, watch and limit, lamps, siren, last alert |
| Instrument Detail | History chart, quality, confidence and thresholds for one gauge |
| Alert Log / Alert Detail | Alerts by level; values at alert time, response timeline, and the **outcome** (what was actually found) |
| Settings | Thresholds, substation and alert timing, contacts (Telegram link, alert language), boxes (with health), alarm sounds, branding — editable by admins |
| Morning Review | Summary of the last 24 hours |
| Monthly Report | Box uptime, alerts, response times, false alarms, daily trends; **Download PDF** |
| Setup (first login) | A new customer's administrator names the substation, sets thresholds and contacts, and connects the box |
| Customers (vendor staff only) | Every customer's sites, boxes, health, software version and logins: create customers, boxes and logins, reset passwords, switch automatic updates |

## Logins and security

Every page and API route needs a login. Logins are created by the vendor (Customers page, or `api.py new-customer` / `create-user` on the server: see *Adding a customer* in the deploy guide).

- Passwords are stored only as salted **scrypt** hashes, never in plain text.
- After login the browser gets a **signed, HttpOnly, SameSite=Strict, Secure** session cookie, valid 12 hours. Everything is served over HTTPS.
- 5 wrong passwords block logins from that address for 5 minutes.
- **Many customers on one server.** Each customer has users (**admin** or **viewer**) and sites (substations). Each site has its own boxes, thresholds, contacts, settings, readings and alerts, and a customer only ever sees its own sites. Vendor staff (users without a customer) see every site and pick one in the sidebar.
- Each box has its **own token** (`X-Device-Token` header). The server stores only its hash, the token decides which site the readings belong to, and it can only use the box's endpoints (readings, alerts, config, health, sounds, updates), never the dashboard.

## Languages and branding

English or French: each user picks it in the sidebar (or on the login page) and it is remembered. Texts are wrapped in `t()` (`frontend/src/i18n.js`) and translated in `frontend/src/i18n/fr.json`; English is the fallback. Each customer can set a **logo and main colour** (Settings → Branding), shown on their dashboard and monthly reports.

## Files

- `backend/api.py`: every API route, site scoping, server commands (`new-customer`, `add-site`, `add-box`, `create-user`, `customers`, `telegram-setup`, `vendor-telegram`, `test-alert`).
- `backend/tenancy.py`: customers, sites, boxes, site settings, box health checks, database upgrades.
- `backend/auth.py`: login, password hashing, sessions, box tokens.
- `backend/notifier.py`, `backend/messages.py`: Telegram alerts, reply buttons, escalation, SYSTEM OFFLINE, alert texts in French and English (see [`../ALERTS.md`](../ALERTS.md)).
- `backend/rules.py`: decides NORMAL / WATCH / INTERVENE_NOW / SYSTEM_OFFLINE (used by the box).
- `backend/schema.sql`: database tables.
- `backend/simulator.py`: fake readings for demos.
- `frontend/`: the dashboard pages (see [`frontend/README.md`](frontend/README.md)).
