# NADHIR dashboard

Flask API + SQLite (`backend/`) and a React dashboard (`frontend/`).

| Page | Shows |
|---|---|
| Overview | Latest dial readings, lamps, siren and recent alerts |
| Instrument Detail | History chart, latest samples and thresholds for one dial |
| Alert Log / Alert Detail | Alerts by level, snapshot and response timeline |
| Settings | Thresholds and escalation contacts (read only) |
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

## Files

- `backend/api.py`: receives readings and alerts, validates the exact JSON format, serves the dashboard.
- `backend/rules.py`: decides NORMAL / WATCH / INTERVENE_NOW / SYSTEM_OFFLINE (used by the box).
- `backend/simulator.py`: generates fake readings and scenarios for demos.
- `backend/schema.sql`: database tables.
- `frontend/src/pages/`: the dashboard screens; `frontend/src/styles.css`: layout and look.
