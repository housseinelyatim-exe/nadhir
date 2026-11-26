# NADHIR

NADHIR is a non-invasive monitoring prototype for transformer substations. It watches existing equipment instead of wiring into it: a camera reads analog dials and alarm lamps, a microphone listens for alarm sirens, and alerts are sent to the people responsible.

## Repository layout

```
nadhir/
├── vision/            Computer vision: reads analog dials and alarm lamps from images (YOLOv8)
├── alarm-listener/    Audio: detects an alarm sound from a microphone
├── box/               On-site program: camera + microphone -> vision + audio -> rules -> dashboard
├── dashboard/         Flask API + SQLite + React dashboard + Telegram alerts (and a simulator for demos)
└── website/           Landing page with an interactive 3D substation model (static HTML/JS)
```

How the parts connect:

```
camera ──► vision ──┐
                    ├──► box (rules) ──► dashboard API ──► dashboard (http://localhost:5173)
microphone ► alarm ─┘                         ▲
                       simulator (demo data) ─┘     └──► Telegram alerts + escalation ──► contacts
```

Each folder has its own README.

## Quick start

**Vision reader**

```bash
cd vision
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
NADHIR_MODELS=models .venv/bin/python src/nadhir_reader.py photo.jpg
```

**Alarm listener** (Linux needs `libportaudio2`)

```bash
cd alarm-listener
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python live_alarm.py record
.venv/bin/python live_alarm.py listen --dry-run
```

**Dashboard + box** (see `dashboard/README.md` and `box/README.md`)

```bash
cd dashboard/backend && .venv/bin/python api.py            # terminal 1: API
vision/.venv/bin/python box/nadhir_box.py --source 0        # terminal 2 (repo root): real sensors
cd dashboard/frontend && npm run dev                        # terminal 3: http://localhost:5173
```

**Website**

```bash
cd website
python3 -m http.server 8000 --bind 127.0.0.1
# open http://127.0.0.1:8000/
```

See each module's README for details, calibration and limitations.

**Testing on Windows with an NVIDIA GPU** (camera, microphone, dashboard, login): see [TESTING_WINDOWS.md](TESTING_WINDOWS.md).

**Alerts on Telegram** (stand-in for SMS: escalation chain, reply buttons, offline alert): see [ALERTS.md](ALERTS.md).

**Deployment** (dashboard, database and alerts on an AWS server; the Pi as the sensor box): see [deploy/README.md](deploy/README.md).

**Physical prototype on a Raspberry Pi 4** (camera, USB mic, LEDs + buzzer, dashboard on the Pi, start on boot): see [RASPBERRY_PI.md](RASPBERRY_PI.md).
