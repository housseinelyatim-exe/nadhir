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

## Install

The box runs on a Raspberry Pi as the `nadhir-box` service, installed by `box/pi/install.sh` with the site's box token and the server address:

```bash
API_URL=https://dashboard.nadhir-app.tech NADHIR_DEVICE_TOKEN=<box token> bash box/pi/install.sh
```

The installer writes `box/pi/box.env` and starts the service with the options below (`SOURCE`, `INTERVAL`, `GPIO`, `AUDIO`). Full guide: [`RASPBERRY_PI.md`](../RASPBERRY_PI.md).

**The alarm sound** is managed in the dashboard (**Settings → Alarm sounds**: upload a recording, or *Record from the box*); the box downloads every sound into `box/alarm_refs/` and listens for all of them.

## Service options

| Option | Default | Use |
|---|---|---|
| `--source` | `0` | Camera index, `picam` (Raspberry Pi camera module), image file or folder (test images instead of a camera) |
| `--interval` | `10` on the Pi | Seconds between readings |
| `--api` | `$API_URL` | Server address (`https://dashboard.nadhir-app.tech`) |
| `--config` | `box/box_config.json` | Dial calibration and lamp colours |
| `--no-audio` | off | Run without the microphone |
| `--audio-device` | system default | Microphone index (`live_alarm.py devices`) |
| `--siren-threshold` | `0.23` | Match score that counts as the alarm |
| `--siren-hold` | `10` | Seconds a match stays "detected" |
| `--snapshot FILE` | `box/snapshot.jpg` on the Pi | Image with the detected dials/lamps drawn on it, to aim the camera |
| `--gpio` | on the Pi | Show the state on LEDs and a buzzer (pins in `box_config.json` → `gpio`) |
| `--once`, `--dry-run` | off | One reading only / print instead of sending (checks on the Pi) |

## On its own

- **Offline queue.** Readings and alerts go into `box/outbox.db` first and are sent in order, once (each has an `X-Client-Ref`), when the server answers. About a week of readings can wait; late alerts are marked as delayed.
- **Health** every 60 s: version, CPU temperature, disk, memory, camera and mic status, queue size. The server answers with orders: new alarm sounds, a recording request, an update.
- **Over-the-air updates.** `bundle.py` lists the files that make up the box program; the server publishes them as a bundle with a version (`v-<hash>`). A box with a different version downloads it, checks the sha256, compiles and smoke-tests it, backs up the old files, swaps them and restarts. If the new version fails to start 3 times, `updater.py` restores the backup. The server's version always wins, even if older.
- If the box stops sending, the dashboard shows SYSTEM_OFFLINE after 30 s (site setting), and contacts are alerted after 2 minutes.

## Check the camera and microphone (on the Pi)

Stop the service first (`sudo systemctl stop nadhir-box`), then from `~/nadhir`:

```bash
vision/.venv/bin/python box/check_devices.py --listen 5     # lists devices, saves box/camera_N.jpg, shows mic level
vision/.venv/bin/python box/make_test_dial.py 62 dial.jpg   # draws a test gauge (needle at 62 %)
```

## Calibration (`box_config.json`)

- **Dials** are matched to detections from left to right (or by `roi`, `[x1, y1, x2, y2]` in pixels). `vmin`/`vmax` are the scale values at the start and end of the needle's travel; see the Calibration section of `vision/README.md`. The defaults match the dashboard cards (oil 0–120 °C, winding 0–150 °C, pressure 0–3 bar). Change them to the real gauges.
- **Lamps**: the vision model only sees on/off, so the colour of each lamp comes from this file. Lamps it detects that are not listed here are ignored.
- A configured dial or lamp that is not seen in the image is sent as **"check needed"**. Values are never invented.
