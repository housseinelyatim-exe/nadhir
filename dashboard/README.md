# NADHIR dashboard

Flask API + SQLite (`backend/`) and a React dashboard (`frontend/`).

| Page | Shows |
|---|---|
| Overview | Latest dial readings, lamps, siren and recent alerts |
| Instrument Detail | History chart, latest samples and thresholds for one dial |
| Alert Log / Alert Detail | Alerts by level, snapshot and response timeline |
| Setup (first login) | A customer's administrator names the substation, sets thresholds and contacts, and connects the box |
| Settings | Thresholds, alert timing, branding, contacts (with Telegram link and alert language), boxes (with health), alarm sounds, editable by admins |
| Alert Detail | Snapshot, response timeline, and the **outcome** (what was actually found, flowchart step 6) |
| Monthly Report | Alerts, response times, false alarms, box uptime and daily trends for a month; **Download PDF** prints it |
| Customers (vendor staff only) | Every customer's sites, boxes, health, software version and logins: create customers, add boxes and logins, reset passwords, switch automatic updates |
| Morning Review | Summary of the last 24 hours |

## Run

Three terminals, from this `dashboard/` folder (Node.js 18+ and Python 3 needed).

**1. API** (port 8080, creates `backend/nadhir.db` on first start)

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python api.py
```

**2. Data**: real sensors **or** the simulator, not both.

```bash
# real sensors: see ../box/README.md
../vision/.venv/bin/python ../box/nadhir_box.py --source 0

# or simulated data (control page at http://localhost:5001)
cd backend && API_URL=http://127.0.0.1:8080 .venv/bin/python simulator.py
```

**3. Dashboard** (http://localhost:5173)

```bash
cd frontend
npm install
npm run dev                                   # header label: "Simulator"
VITE_DATA_SOURCE="Live" npm run dev           # header label: "Live" (when the box is running)
```

API check: http://localhost:8080/api/state

## Login

Every page and API route needs a login. Create a user once (asks for the password, minimum 8 characters):

```bash
cd backend && .venv/bin/python api.py create-user admin             # vendor staff: sees every customer
cd backend && .venv/bin/python api.py new-customer "ACME" --site "Plant 1" --admin ali@acme   # a customer
```

Run the same command again to change a password.

- Passwords are stored only as salted **scrypt** hashes (`users` table), never in plain text.
- After login the browser gets a **signed, HttpOnly, SameSite=Strict** session cookie, valid 12 hours.
- 5 wrong passwords block logins from that address for 5 minutes.
- **Many customers on one server.** Each customer has users (admin or viewer) and sites (substations). Each site has its own boxes, thresholds, contacts, settings, readings and alerts, and a customer only ever sees its own sites. Vendor staff (users without a customer) see every site and pick one in the sidebar. See `../deploy/README.md` → *Adding a customer*.
- Each box has its **own token** (`X-Device-Token` header). The server stores only its hash, the token decides which site the readings belong to, and it can only send readings and alerts (it can't read the dashboard). The first start also writes `backend/.device_token`: that shared token is the **Demo** site's box, used by the simulator and for local testing.
- For a deployment, serve the dashboard over **HTTPS** so passwords and cookies are encrypted in transit, and set `NADHIR_HTTPS=1` so the cookie is only sent over HTTPS.

## Languages and branding

The dashboard is in **English or French**: each user picks it in the sidebar (or on the login page) and it is remembered. Texts are wrapped in `t()` (`frontend/src/i18n.js`) and translated in `frontend/src/i18n/fr.json`; English is the fallback. Each customer can set a **logo and main colour** (Settings → Branding) shown on their dashboard and monthly reports.

## Files

- `backend/auth.py`: login, password hashing, sessions and device token.
- `backend/api.py`: receives readings and alerts, validates the exact JSON format, serves the dashboard.
- `backend/notifier.py`: Telegram alerts, reply buttons, escalation and SYSTEM_OFFLINE alerts (see `../ALERTS.md`).
- `backend/rules.py`: decides NORMAL / WATCH / INTERVENE_NOW / SYSTEM_OFFLINE (used by the box).
- `backend/simulator.py`: generates fake readings and scenarios for demos.
- `backend/schema.sql`: database tables.
- `frontend/src/pages/`: the dashboard screens; `frontend/src/styles.css`: layout and look.

## Serve the built dashboard from the API

`npm run build` (in `frontend/`) creates `frontend/dist/`. When that folder exists, `api.py` also serves the dashboard on its own port (http://localhost:8080), so Vite is not needed. The Raspberry Pi setup uses this.
