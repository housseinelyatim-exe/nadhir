# NADHIR

NADHIR is a non-invasive monitoring prototype for transformer substations. It watches existing equipment instead of wiring into it: a camera reads analog dials and alarm lamps, a microphone listens for alarm sirens, and alerts are sent to the people responsible.

## Repository layout

```
nadhir/
├── vision/            Computer vision: reads analog dials and alarm lamps from images (YOLOv8)
├── alarm-listener/    Audio: detects an alarm sound from a microphone and sends a Telegram alert
└── website/           Landing page with an interactive 3D substation model (static HTML/JS)
```

Each folder is independent and has its own README and dependencies.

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

**Website**

```bash
cd website
python3 -m http.server 8000 --bind 127.0.0.1
# open http://127.0.0.1:8000/
```

See each module's README for details, calibration and limitations.
