# NADHIR

NADHIR is a non-invasive monitoring system for transformer substations. It watches existing equipment instead of wiring into it: a camera reads the analog dials and alarm lamps, a microphone recognises the alarm siren, and the right people are alerted on their phone, with escalation if nobody answers.

It is built to be sold to many customers: one server hosts every customer, each customer has its own substations, boxes, thresholds and contacts, and never sees anyone else's data.

**Live:** dashboard https://dashboard.nadhir-app.tech · landing page https://nadhir-app.tech · test bench https://dashboard.nadhir-app.tech/bench.html

## How it fits together

```
 Substation (customer site)                        Server (AWS, one for all customers)
 ┌──────────── Raspberry Pi box ────────────┐      ┌─────────────────────────────────────┐
 camera ─► vision (YOLO) ─┐                  │      │ Caddy (HTTPS)                        │
 USB mic ─► alarm match ──┼► rules ─► outbox ├─HTTPS─► Flask API ─► SQLite ─► S3 backups │
 LEDs + buzzer ◄──────────┘  (state)         │      │     │                               │
 └───────────────────────────────────────────┘      │     └► notifier ─► Telegram ─► phones
                                                    │ dashboard (React) ◄── browsers      │
                                                    │ landing page (static)               │
                                                    └─────────────────────────────────────┘
```

1. The **box** reads the gauges, lamps and siren every few seconds and decides **NORMAL / WATCH / INTERVENE NOW** with the customer's thresholds. Readings wait on the box when the internet is down.
2. The **server** stores everything per customer and site, raises **SYSTEM OFFLINE** when a box goes silent, and sends alerts following the escalation flowchart: guard and on-call electrician, reply buttons, escalation to managers.
3. The **dashboard** shows live readings, alerts and replies, the morning review and monthly reports, and lets each customer set thresholds, contacts, branding and alarm sounds. A first-login setup screen walks a new customer through it.

## Repository layout

```
nadhir/
├── vision/            Reads analog dials and alarm lamps from an image (3 YOLOv8n models + geometry)
├── alarm-listener/    Recognises a site's alarm sound by fingerprint matching (also a standalone listener)
├── box/               The on-site program (Raspberry Pi): vision + audio → rules → offline queue → server;
│                      health reports, over-the-air updates; box/pi/install.sh installs it as a service
├── dashboard/
│   ├── backend/       Flask API, customers/sites/boxes, SQLite, Telegram notifier, rules, simulator
│   └── frontend/      React dashboard (English/French), test bench page
├── deploy/            Server install script (HTTPS, services, backups to S3) and its guide
├── website/           Landing page with an interactive 3D model (static)
└── tests/             Automated tests (run on every push)
```

## Documentation

| Read this | For |
|---|---|
| [deploy/README.md](deploy/README.md) | The server: install, domain, connecting (Session Manager), **adding a customer**, backups, updates |
| [RASPBERRY_PI.md](RASPBERRY_PI.md) | The box: preparing the SD card, connecting to the Pi, installing it for a customer, wiring, camera and mic, calibration, test bench |
| [ALERTS.md](ALERTS.md) | Who gets which alert and when, Telegram setup, replies, languages |
| [dashboard/README.md](dashboard/README.md) | Dashboard pages, running it locally, logins, customers, languages and branding |
| [box/README.md](box/README.md) | The box program: options, offline queue, health, updates, alarm sounds, calibration |
| [vision/README.md](vision/README.md) · [alarm-listener/README.md](alarm-listener/README.md) | How dials, lamps and the alarm are recognised, accuracy and limits |
| [TESTING_WINDOWS.md](TESTING_WINDOWS.md) | Running everything on a Windows PC with an NVIDIA GPU, with a real camera and microphone |
| [tests/README.md](tests/README.md) | The automated tests and what each one proves |
| [website/README.md](website/README.md) | Editing and publishing the landing page |

## Quick start (on your own computer)

```bash
# 1. API (creates dashboard/backend/nadhir.db with a "Demo" customer)
cd dashboard/backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python api.py create-user admin          # vendor login: sees every customer
.venv/bin/python api.py                            # http://localhost:8080

# 2. Dashboard (second terminal)
cd dashboard/frontend && npm install && npm run dev # http://localhost:5173

# 3. Data (third terminal): fake data from the simulator, or the real box
cd dashboard/backend && API_URL=http://127.0.0.1:8080 .venv/bin/python simulator.py          # control page :5001
vision/.venv/bin/python box/nadhir_box.py --source photo.jpg --no-audio                      # from the repo root
```

The vision environment for the box: `cd vision && python3 -m venv .venv && .venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu && .venv/bin/pip install -r requirements.txt -r ../alarm-listener/requirements.txt`.

Run the tests: `bash tests/run_all.sh`.

## Status

Working end to end on real hardware (Raspberry Pi 4 → server → Telegram) with test images; camera, microphone and real gauges are the next tests. Alerts use **Telegram** while the design calls for **SMS + voice call**: choosing an SMS provider is the main open item. See the roadmap in the project notes.
