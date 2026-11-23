# NADHIR dashboard

Overview opens first. Select an instrument card to see its latest 50 samples, quality, confidence and configured thresholds. Alert Log filters events by level. Open a row to see its snapshot and response timeline. Settings reads instrument limits and escalation contacts from Flask. Morning Review uses the API’s rolling 24-hour summary.

## Update an existing NADHIR project in VS Code

Copy the contents of this frontend/src folder into the existing frontend/src folder, including the pages subfolder. Keep the existing database in backend. With the API and simulator running, save your files and refresh the Vite URL. If Vite is stopped, open a PowerShell terminal in frontend and run npm.cmd run dev.

## Run a fresh copy

Open the extracted project folder containing backend and frontend in VS Code. Start three PowerShell terminals from this folder.

Terminal 1 (API)

    cd backend
    python -m pip install -r requirements.txt
    python api.py

Terminal 2 (simulator)

    cd backend
    $env:API_URL="http://127.0.0.1:8080"
    python simulator.py

Terminal 3 (dashboard)

    cd frontend
    npm.cmd install
    npm.cmd run dev

Open the Local URL printed by Vite. The simulator controls are at http://localhost:5001. API status is at http://localhost:8080/api/state.

## Source

src/App.jsx handles navigation. src/pages contains the six screens. src/HistoryChart.jsx plots timestamped values and leaves gaps for rejected readings or long signal interruptions. src/ui.jsx provides formatting, dial display ranges and shared components. src/api.js reads JSON and refreshes data. The visual styles are in src/styles.css.

The overview's scale endpoints are display ranges selected to match the preview. The watch and limit thresholds come from /api/config. The morning review and alert tables show the records available in the connected database.

Build with npm run build. For local preview use npm run preview. A deployed static frontend needs its host to forward /api to Flask.
