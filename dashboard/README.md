# NADHIR dashboard

Flask API + SQLite (`backend/`) and a React dashboard (`frontend/`).

| Page | Shows |
|---|---|
| Overview | Latest dial readings, lamps, siren and recent alerts |
| Instrument Detail | History chart, latest samples and thresholds for one dial |
| Alert Log / Alert Detail | Alerts by level, snapshot and response timeline |
| Settings | Thresholds (read only); escalation contacts: add, edit, delete, link to Telegram |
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
cd backend && .venv/bin/python api.py create-user admin
```

Run the same command again to change a password.

- Passwords are stored only as salted **scrypt** hashes (`users` table), never in plain text.
- After login the browser gets a **signed, HttpOnly, SameSite=Strict** session cookie, valid 12 hours.
- 5 wrong passwords block logins from that address for 5 minutes.
- The box and the simulator use a **device token** (`X-Device-Token` header) instead of a password. On first start the API writes the session key and the token to `backend/.secret_key` and `backend/.device_token` (gitignored, readable only by you). Programs on the same machine find the token automatically; on another machine, set `NADHIR_DEVICE_TOKEN` to its value.
- For a deployment, serve the dashboard over **HTTPS** so passwords and cookies are encrypted in transit, and set `NADHIR_HTTPS=1` so the cookie is only sent over HTTPS.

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
