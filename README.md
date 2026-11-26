# NADHIR

NADHIR is a non-invasive monitoring system for transformer substations. It watches the existing equipment instead of wiring into it: a camera reads the analog dials and alarm lamps, a microphone recognises the alarm siren, and the right people are alerted on their phone, with escalation if nobody answers.

It is sold to many customers: one server hosts every customer, and each customer has its own substations, boxes, thresholds and contacts, never seeing anyone else's data.

| | Address |
|---|---|
| Dashboard (customers and vendor) | **https://dashboard.nadhir-app.tech** |
| Landing page | **https://nadhir-app.tech** |
| Test bench (no login) | **https://dashboard.nadhir-app.tech/bench.html** |
| Telegram alert bot | **@nadhiralert_bot** |
| Boxes send to | `API_URL=https://dashboard.nadhir-app.tech` |

```
 Substation (customer site)                          Server (AWS eu-north-1, one for all customers)
 ┌──────────── Raspberry Pi box ────────────┐        ┌──────────────────────────────────────────┐
 camera ─► vision (YOLO) ─┐                  │        │ Caddy (HTTPS, Let's Encrypt)             │
 USB mic ─► alarm match ──┼► rules ─► outbox ├─HTTPS──► Flask API ─► SQLite ─► nightly S3 copy   │
 LEDs + buzzer ◄──────────┘  (state)         │        │     └► notifier ─► Telegram ─► phones     │
 └───────────────────────────────────────────┘        │ dashboard (React) ◄── browsers           │
                                                      └──────────────────────────────────────────┘
```

---

## Features

### 1. Reading the dials and lamps (vision)

`vision/src/nadhir_reader.py`, used by the box on every image.

- **Three YOLOv8n models:** **G** finds each gauge, **K** finds its key points (centre, needle tip, start and end of the scale), **B** finds indicator lamps (on / off).
- **Value from geometry:** the needle angle between the scale's start and end points, mapped onto the gauge's range (`vmin`→`vmax` in `box/box_config.json`; defaults oil 0–120 °C, winding 0–150 °C, pressure 0–3 bar).
- **Each reading has a status:** `OK`, `UNCERTAIN` or `REJECTED`, with a confidence. A rejected or missing gauge is sent as **"check needed"**: a value is **never invented**.
- **Gauges are assigned left to right**, or by a fixed region (`roi`) per gauge. Lamp detections that fall inside a gauge are discarded (a gauge face is not a lamp).
- **Lamp colours** come from the configuration (the model only sees on/off). A red or orange lamp lit counts as an alarm; a green one lit means "running".
- **An annotated snapshot** (green = read, orange = uncertain, red = rejected) is saved on the box (`box/snapshot.jpg`) to aim the camera.
- **Measured:** test bench gauges read within **0.2 %** of the true value. Lamp model: real lamps only (drawn lamps are not recognised), not yet validated on real panels. Details: [vision/README.md](vision/README.md).

### 2. Recognising the alarm (audio)

`alarm-listener/live_alarm.py`, used by the box continuously.

- **Fingerprint matching:** the live sound's spectrogram peaks are compared with each reference recording of the site's alarm; a score above **0.23** counts as the alarm and stays "detected" for **10 s**.
- **Several sounds per site** (several alarm units, a horn and a bell…), managed in the dashboard, downloaded by the box automatically.
- **Measured:** the recorded site alarm is detected about **2 s** after it starts, through a small speaker with room noise; a different synthetic siren stays "quiet" (no false alarm). It only recognises the sounds it was given: the same alarm model pitched 3 % differently was missed, so each site's own unit must be recorded. Details: [alarm-listener/README.md](alarm-listener/README.md).

### 3. Deciding the state (rules)

`dashboard/backend/rules.py`, run on the box (and checked in the tests).

| State | When |
|---|---|
| **NORMAL** | Nothing above |
| **WATCH** | One signal: a gauge above its *watch* level, a gauge rising faster than its *max rise per minute* (over a 2-minute window), an alarm lamp lit, **or** the siren |
| **INTERVENE NOW** | A gauge at or above its *limit*, **or** two different signals together (e.g. oil at watch level + siren) |
| **SYSTEM OFFLINE** | No reading for 30 s (site setting): the data can't be trusted |

Thresholds are per site and per gauge, set by the customer. An alert is created each time the state **gets worse** (NORMAL → WATCH → INTERVENE NOW), with the trigger written out ("oil_temp above limit + siren detected").

### 4. The box (Raspberry Pi 4)

`box/`, installed as the `nadhir-box` service by `box/pi/install.sh` with the site's box token.

- **Reading loop:** camera image (USB webcam or camera module) every 10 s → vision → siren state → rules → reading sent with the values, statuses, snapshot and state.
- **Local display:** green / orange / red LEDs and a buzzer follow the box's own decision, so they **work without internet**. Orange short blink = no camera image or server unreachable.
- **No lost data:** every reading and alert goes into `box/outbox.db` first and is sent in order, exactly once (`X-Client-Ref`), when the server answers. About a week of readings (60 000) can wait; beyond that the oldest readings are dropped, alerts never. An alert delivered late reaches phones marked "delayed by a network cut".
- **Health report every minute:** software version, CPU temperature, free disk and memory, under-voltage, camera and microphone status, readings waiting.
- **Server orders** in the health reply: new alarm sounds to download, "record the alarm now" (10 s from the box's own microphone, the most accurate reference), software update.
- **Over-the-air updates with rollback:** the box downloads the server's version of its code, checks the sha256, compiles and smoke-tests it, keeps a backup, swaps the files and restarts. If the new version fails to start 3 times it restores the backup by itself. Configuration, alarm sounds, queued readings and models are never touched. Verified live on the Pi.
- **Thresholds** are refreshed from the server every 60 s.
- **Connection:** Wi-Fi, Ethernet, or the USB-C cable as a network link (setup and maintenance). Guide: [RASPBERRY_PI.md](RASPBERRY_PI.md) · program details: [box/README.md](box/README.md).

### 5. Customers, substations and boxes (multi-tenant server)

`dashboard/backend/api.py`, `tenancy.py`.

- **Model:** customer → substations (sites) → boxes, gauges, thresholds, contacts, alarm sounds, readings, alerts. Every request is scoped to one site; tests prove a customer can't read or change another's data.
- **Logins:** customer **admin** (can change settings) or **viewer** (can only look), each with their language. **Vendor staff** (logins without a customer) see every customer.
- **Box tokens:** one per box, shown once, stored only as a hash. The token decides which site the readings belong to and only allows the box's own endpoints (readings, alerts, config, health, sounds, update), never the dashboard.
- **SYSTEM OFFLINE on the server:** when a box stays silent for 2 minutes (site setting), the server raises the alert itself, so a dead or stolen Pi is still reported. "Back online" follows when it returns.

### 6. Alerts and escalation (Telegram)

`dashboard/backend/notifier.py`, `messages.py`, following the Phase 3 flowchart. Full rules: [ALERTS.md](ALERTS.md).

| Level | Who is told |
|---|---|
| **WATCH** | Contact order 1 (on-call electrician) only. Silent at night (22:00–06:00 site time) |
| **INTERVENE NOW** | **Guards and order 1 at once.** No acknowledgement after the escalation delay (5 min) → urgent second message to order 1 → order 2 → order 3… |
| **SYSTEM OFFLINE** | Escalates like INTERVENE NOW; "back online" when the box returns |

- **Guard buttons:** **2** = smoke, smell or noise → instruction to clear the area and call **198** (civil protection); **1** = nothing visible (shared with the others, doesn't stop escalation).
- **Electrician buttons:** **1** = acknowledge (stops escalation), then the decision **COMING**, **WATCH** or **FALSE ALARM**. Replies can also be typed, in English or French.
- **Everyone in the chain** is told who answered and what was decided, each in their own language (French or English per contact).
- **Linking a phone:** the contact is added in the dashboard, which gives a one-time link `t.me/nadhiralert_bot?start=…`; pressing *Start* connects that Telegram account to that contact.
- **Vendor alerts:** the vendor's Telegram gets a message when any box goes silent 10 min, runs hot (CPU ≥ 75 °C), lacks power, runs out of disk (< 500 MB), loses its camera or mic, or has more than 100 readings waiting.
- **Measured:** first real alert from the Pi reached the phone in seconds; FALSE ALARM pressed, escalation stopped, 70 s first response recorded.

### 7. The dashboard

`dashboard/frontend/` (React), at https://dashboard.nadhir-app.tech. Pages:

| Page | What it shows / does |
|---|---|
| **Overview** | The current state (NORMAL / WATCH / INTERVENE NOW / SYSTEM OFFLINE), one card per gauge with value, watch and limit, lamps, siren, last alert, Live indicator |
| **Instrument Detail** | History chart of one gauge (gaps where the reading was rejected or the box silent), quality and confidence, thresholds |
| **Alert Log / Alert Detail** | Every alert filtered by level; the detail shows the values at alert time, the trigger, the timeline (created → who was told → who answered → decision), first response time, and the **outcome** |
| **Settings** | Thresholds (watch, limit, max rise per minute), substation name and time zone, alert timing (escalation delay, offline delays), escalation contacts with Telegram link, boxes with live health, alarm sounds, branding |
| **Morning Review** | Last 24 hours for the morning meeting: alerts, responses, outcomes, what is still open |
| **Monthly Report** | Per month: box online %, alerts by level, answered within the delay and average first response, false alarms, each gauge's daily maximum and average against its limit, every alert with decision and outcome. **Download PDF** |
| **Setup** (first login) | Four steps for a new customer's admin: substation, thresholds, contacts, box connected. The dashboard shows "setup not finished" until done |
| **Customers** (vendor only) | Every customer, substation and box with health and version: create customers, sites, boxes and logins, reset passwords, turn automatic updates on/off per site |

- **Outcome recording:** after an alert, what was really found — real problem fixed / needs follow-up, false alarm from the camera, false alarm from another sound, test or planned maintenance, nothing found. Feeds the review and the report, to measure false alarms honestly.
- **Alarm sounds:** upload a recording (converted to WAV in the browser) or *Record from the box*; play or delete.
- **Branding:** each customer's logo (PNG / JPEG / WebP, ≤ 300 KB) and colour replace NADHIR's in their dashboard.
- **Languages:** English and French, chosen per user (login page or sidebar) and remembered.
- **Several substations:** a picker in the sidebar switches between a customer's sites.

### 8. Test bench

https://dashboard.nadhir-app.tech/bench.html, on a tablet or laptop in front of the box camera, speaker near the mic.

- Three animated gauges (oil, winding, pressure) and the recorded site alarm.
- Scenarios with the expected dashboard result: **Normal**, **Slow drift** → WATCH, **Over the limit** → INTERVENE NOW, **Two signals** (watch level + siren) → INTERVENE NOW, **Unreadable gauge** → "check needed". **Fast ×4**, **H** = camera-only view.
- Fixed values from the address: `bench.html?oil=108&winding=95&pressure=1.4&camera=1`. Screenshots of it also work as test images on a box without a camera.

### 9. Landing page

https://nadhir-app.tech — static page with an interactive 3D substation model (`website/`). Currently hidden from search engines until the team, partners and contact content are final. Guide: [website/README.md](website/README.md).

### 10. Hosting and operations

Guide: [deploy/README.md](deploy/README.md).

- **Server:** AWS EC2 t4g.micro (Ubuntu 24.04, ARM), eu-north-1, Elastic IP `16.192.100.31`. Services `nadhir-api` (API + notifier) and Caddy (HTTPS for the dashboard, the landing page and the old `*.sslip.io` aliases).
- **Domain:** `nadhir-app.tech` → landing page, `dashboard.nadhir-app.tech` → dashboard and box API.
- **Access:** SSH only through **AWS Session Manager** (`ssh nadhir-server`); only ports 80 and 443 are open to the internet.
- **Backups:** nightly database copy, checked for integrity, 14 kept on the server and a copy in a private, encrypted S3 bucket (90 days). The server's role can **only upload**: it can't read, list or delete them. Restore tested.
- **Deploy:** code copied from the laptop, `deploy/server-setup.sh` re-run (always with `BACKUP_BUCKET` and `LANDING`). New box code reaches every box within a minute.

### 11. Automated tests

`tests/`, run on every push by GitHub Actions. Guide: [tests/README.md](tests/README.md).

- **Isolation (11 tests):** a customer sees only their own data, a forged site header is ignored, contacts of another customer can't be touched, a box always writes to its own site whatever it claims, box tokens are limited to box endpoints, viewers can't change anything, customers can't use vendor routes, an old single-site database is upgraded without loss.
- **Alert flow (11):** WATCH goes to the electrician only, INTERVENE NOW to guard and electrician at once, a guard's reply is shared and doesn't stop escalation, acknowledge then decide, the full chain when nobody answers, typed replies, another site is never contacted, forged buttons are refused, late alerts are marked delayed, a silent box raises one offline alert then "back online", link codes work once.
- **Features and rules (16):** every rule (levels, two signals, green lamp, unreadable value never used, silence first, rising too fast), outcomes, report uptime, alarm sounds, branding, languages, box health and vendor alerts, vendor API, update offers, a resent reading stored once.
- **Offline queue (4):** nothing lost during a cut, a malformed message doesn't block the queue, a refused token keeps the messages, the queue ceiling drops old readings but keeps alerts.
- **Translations:** every dashboard text has its French version.

---

## Guides

| Guide | For |
|---|---|
| [deploy/README.md](deploy/README.md) | The server: connecting (Session Manager), deploying, **adding a customer**, backups, box updates |
| [RASPBERRY_PI.md](RASPBERRY_PI.md) | Installing a box at a customer's site: SD card, connecting to the Pi, install with the box token, wiring, camera and mic, calibration, test bench |
| [ALERTS.md](ALERTS.md) | Who gets which alert and when, Telegram bot, replies, languages |
| [dashboard/README.md](dashboard/README.md) · [dashboard/frontend/README.md](dashboard/frontend/README.md) | Dashboard pages, logins and security, translations, source files |
| [box/README.md](box/README.md) | The box program: offline queue, health, updates, service options, calibration |
| [vision/README.md](vision/README.md) · [alarm-listener/README.md](alarm-listener/README.md) | How gauges, lamps and the alarm are recognised; training, accuracy and limits |
| [website/README.md](website/README.md) | Editing and publishing the landing page |
| [tests/README.md](tests/README.md) | What each automated test proves |

## Repository layout

```
nadhir/
├── vision/            Dial and lamp reader (3 YOLOv8n models + geometry)
├── alarm-listener/    Alarm fingerprint matcher
├── box/               Raspberry Pi program: readings, offline queue, health, updates; pi/install.sh
├── dashboard/
│   ├── backend/       Flask API, customers/sites/boxes, SQLite, Telegram notifier, rules
│   └── frontend/      React dashboard (English/French), test bench
├── deploy/            Server setup, backups
├── website/           Landing page
└── tests/             Automated tests
```

## Status and open items

Working end to end on real hardware: Raspberry Pi 4 → server → Telegram, with test images. Next: camera, microphone and real gauges on the Pi; recording each site's own alarm. Main open item: alerts use **Telegram** while the design calls for **SMS and a voice call** for people without a smartphone or data — the contacts already hold their phone numbers, only the sending provider is missing. Also open: a GSM modem on the box so alerts get out when the site's internet is down, the lamp model on real panel lamps, and a production web server and database for many customers.
