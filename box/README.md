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
| Thresholds | the dashboard's Settings (`GET /api/config`) |
| Store readings and alerts | `POST /api/readings`, `POST /api/alerts` |

An alert is created when the state gets worse (NORMAL → WATCH → INTERVENE_NOW). The box sends no messages itself: the dashboard API notifies the escalation contacts on Telegram (see `../ALERTS.md`).

## Setup

The box reuses the vision environment and adds the audio packages:

```bash
cd vision
python3.12 -m venv .venv                       # skip if it already exists
.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.txt -r ../alarm-listener/requirements.txt
```

For the siren, record the alarm once (saved to `alarm-listener/alarm_reference.wav`, which the box finds automatically):

```bash
cd alarm-listener
../vision/.venv/bin/python live_alarm.py record
```

## Run

Start the dashboard (see `dashboard/README.md`) **without the simulator**, then from the repository root:

```bash
vision/.venv/bin/python box/nadhir_box.py                       # camera 0
vision/.venv/bin/python box/nadhir_box.py --source photo.jpg    # one photo, read again every 5 s
vision/.venv/bin/python box/nadhir_box.py --source photos/      # a folder of photos, cycled
```

| Option | Default | Use |
|---|---|---|
| `--source` | `0` | Camera index, `picam` (Raspberry Pi camera module), image file or folder |
| `--interval` | `5` | Seconds between readings |
| `--api` | `http://127.0.0.1:8080` | Dashboard API |
| `--no-audio` | off | Run without the microphone |
| `--audio-device` | system default | Microphone index (`live_alarm.py devices`) |
| `--siren-threshold` | `0.23` | Match score that counts as the alarm |
| `--once` | off | Send one reading and stop |
| `--dry-run` | off | Print the JSON instead of sending it |
| `--snapshot FILE` | off | Save each image with the detected dials/lamps drawn on it, to aim the camera |
| `--gpio` | off | Raspberry Pi: show the state on LEDs and a buzzer (pins in `box_config.json` → `gpio`) |

On a Raspberry Pi, `box/pi/install.sh` installs everything and runs the box as a service. See [`RASPBERRY_PI.md`](../RASPBERRY_PI.md).

If the box stops sending, the dashboard switches to SYSTEM_OFFLINE after 30 s.

## Check the camera and microphone

```bash
vision/.venv/bin/python box/check_devices.py --listen 5     # lists devices, saves box/camera_N.jpg, shows mic level
vision/.venv/bin/python box/make_test_dial.py 62 dial.jpg   # draws a test gauge (needle at 62 %)
```

## Calibration (`box_config.json`)

- **Dials** are matched to detections from left to right (or by `roi`, `[x1, y1, x2, y2]` in pixels). `vmin`/`vmax` are the scale values at the start and end of the needle's travel; see the Calibration section of `vision/README.md`. The defaults match the dashboard cards (oil 0–120 °C, winding 0–150 °C, pressure 0–3 bar). Change them to the real gauges.
- **Lamps**: the vision model only sees on/off, so the colour of each lamp comes from this file. Lamps it detects that are not listed here are ignored.
- A configured dial or lamp that is not seen in the image is sent as **"check needed"**. Values are never invented.
