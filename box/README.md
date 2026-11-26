# NADHIR box

The on-site program that connects the sensors to the dashboard. It replaces the simulator with real data:

```
camera / photos ──► vision reader ──┐
                                    ├──► rules (NORMAL / WATCH / INTERVENE_NOW) ──► dashboard API ──► dashboard
microphone ──► alarm fingerprint ───┘                                     └──► alert ──► API sends it on Telegram
```

| Step | Code it reuses |
|---|---|
| Read dials and lamps from an image | `vision/src/nadhir_reader.py` |
| Detect the siren | `alarm-listener/live_alarm.py` (fingerprint matcher) |
| Decide the system state | `dashboard/backend/rules.py` |
| Thresholds | the site's Settings in the dashboard (`GET /api/config`, refreshed every 60 s) |
| Store readings and alerts | `POST /api/readings`, `POST /api/alerts`, through the offline queue (`outbox.py`) |
| Health, alarm sounds, updates | `POST /api/devices/health` every 60 s (`health.py`, `updater.py`) |

An alert is created when the state gets worse (NORMAL → WATCH → INTERVENE_NOW). The box sends no messages itself: the server notifies the site's escalation contacts on Telegram (see `../ALERTS.md`).

**Which site?** Each box has its own token (`NADHIR_DEVICE_TOKEN`, from the dashboard's Settings → Boxes or `api.py add-box`). The server files every reading under the site that token belongs to. On a Raspberry Pi the token and server address live in `box/pi/box.env`.

## Setup

The box reuses the vision environment and adds the audio packages:

```bash
cd vision
python3.12 -m venv .venv                       # skip if it already exists
.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.txt -r ../alarm-listener/requirements.txt
```

**The alarm sound.** On a real site, manage it in the dashboard (**Settings → Alarm sounds**: upload a recording, or *Record from the box*); the box downloads every sound into `box/alarm_refs/` and listens for all of them. For a local test without the dashboard, record one reference (`alarm-listener/alarm_reference.wav`, used when the site has no sound):

```bash
cd alarm-listener
../vision/.venv/bin/python live_alarm.py record
```

## Run

Start the dashboard (see `dashboard/README.md`) **without the simulator**, then from the repository root. Locally, without a token, the box uses the Demo site's token (`dashboard/backend/.device_token`):

```bash
API_URL=https://dashboard.nadhir-app.tech NADHIR_DEVICE_TOKEN=<box token> vision/.venv/bin/python box/nadhir_box.py   # a real site
vision/.venv/bin/python box/nadhir_box.py                       # camera 0
vision/.venv/bin/python box/nadhir_box.py --source photo.jpg    # one photo, read again every 5 s
vision/.venv/bin/python box/nadhir_box.py --source photos/      # a folder of photos, cycled
```

| Option | Default | Use |
|---|---|---|
| `--source` | `0` | Camera index, `picam` (Raspberry Pi camera module), image file or folder |
| `--interval` | `5` | Seconds between readings |
| `--api` | `$API_URL`, else `http://127.0.0.1:8080` | Server address |
| `--config` | `box/box_config.json` | Dial calibration and lamp colours |
| `--no-audio` | off | Run without the microphone |
| `--audio-device` | system default | Microphone index (`live_alarm.py devices`) |
| `--siren-threshold` | `0.23` | Match score that counts as the alarm |
| `--siren-hold` | `10` | Seconds a match stays "detected" |
| `--once` | off | Send one reading and stop |
| `--dry-run` | off | Print the JSON instead of sending it |
| `--snapshot FILE` | off | Save each image with the detected dials/lamps drawn on it, to aim the camera |
| `--gpio` | off | Raspberry Pi: show the state on LEDs and a buzzer (pins in `box_config.json` → `gpio`) |

On a Raspberry Pi, `box/pi/install.sh` installs everything and runs the box as a service. See [`RASPBERRY_PI.md`](../RASPBERRY_PI.md).

## On its own

- **Offline queue.** Readings and alerts go into `box/outbox.db` first and are sent in order, once (each has an `X-Client-Ref`), when the server answers. About a week of readings can wait; late alerts are marked as delayed.
- **Health** every 60 s: version, CPU temperature, disk, memory, camera and mic status, queue size. The server answers with orders: new alarm sounds, a recording request, an update.
- **Over-the-air updates.** `bundle.py` lists the files that make up the box program; the server publishes them as a bundle with a version (`v-<hash>`). A box with a different version downloads it, checks the sha256, compiles and smoke-tests it, backs up the old files, swaps them and restarts. If the new version fails to start 3 times, `updater.py` restores the backup. The server's version always wins, even if older.
- If the box stops sending, the dashboard shows SYSTEM_OFFLINE after 30 s (site setting), and contacts are alerted after 2 minutes.

## Check the camera and microphone

```bash
vision/.venv/bin/python box/check_devices.py --listen 5     # lists devices, saves box/camera_N.jpg, shows mic level
vision/.venv/bin/python box/make_test_dial.py 62 dial.jpg   # draws a test gauge (needle at 62 %)
```

## Calibration (`box_config.json`)

- **Dials** are matched to detections from left to right (or by `roi`, `[x1, y1, x2, y2]` in pixels). `vmin`/`vmax` are the scale values at the start and end of the needle's travel; see the Calibration section of `vision/README.md`. The defaults match the dashboard cards (oil 0–120 °C, winding 0–150 °C, pressure 0–3 bar). Change them to the real gauges.
- **Lamps**: the vision model only sees on/off, so the colour of each lamp comes from this file. Lamps it detects that are not listed here are ignored.
- A configured dial or lamp that is not seen in the image is sent as **"check needed"**. Values are never invented.
