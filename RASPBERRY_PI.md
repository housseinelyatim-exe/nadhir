# NADHIR physical prototype on a Raspberry Pi 4 (4 GB)

The Pi runs the whole system on its own: it watches the gauges with a camera, listens for the siren, and shows the state on LEDs and a buzzer. It also hosts the dashboard, which any phone or laptop on the same Wi-Fi can open.

```
                      ┌──────────────── Raspberry Pi 4 ────────────────┐
 camera ─────────────►│ box/nadhir_box.py ── vision (YOLO) ──┐         │
 USB microphone ─────►│                   ── siren matcher ──┼─ rules ─┼──► LEDs + buzzer (GPIO)
                      │                                       ▼         │
                      │        dashboard/backend/api.py  (port 8080)    │
                      │        API + login + dashboard web page         │
                      └───────────────────────┬─────────────────────────┘
                                              │ Wi-Fi
                                  phone / laptop browser  http://nadhir.local:8080
```

Two services start on boot: `nadhir-api` (dashboard) and `nadhir-box` (sensors).

---

## 1. Shopping list

| Part | Notes |
|---|---|
| Raspberry Pi 4, 4 GB | ✔ you have it |
| Official 5 V / 3 A USB-C power supply | Phone chargers cause random reboots under load |
| microSD card, 32 GB or more, class A1/A2 | |
| **Heatsink + fan** (or a fan case) | Required: YOLO runs the CPU at 100 %. Without cooling it throttles and slows down |
| Camera: **USB webcam** *or* **Raspberry Pi Camera Module 3** | A webcam is easiest. The Camera Module needs the ribbon cable in the CSI port |
| **USB microphone** | The Pi has **no** microphone input. Any USB mic or a USB sound card plus mic works |
| 3 LEDs (green, orange/yellow, red) + 3 × 220–330 Ω resistors | Optional local display |
| Active buzzer, 5 V or 3.3 V, **active** type (beeps with plain DC) | Optional. Not a passive one |
| Breadboard + female-to-male jumper wires | |
| Stand or clamp for the camera | The camera must not move once it's aimed |

---

## 2. Install Raspberry Pi OS

1. On your laptop, open **Raspberry Pi Imager**.
2. Choose **Raspberry Pi 4**, then **Raspberry Pi OS (64-bit)**. It must be the **64-bit** version, because PyTorch has no 32-bit build. *Lite* (no desktop) is fine and leaves more RAM free.
3. Press **Edit settings** before writing:
   - hostname: `nadhir`
   - username and password: your choice
   - Wi-Fi name and password, plus your country
   - Services tab: **Enable SSH**
4. Write the card, put it in the Pi and power it on. Wait about 2 minutes.
5. From your laptop:

   ```bash
   ssh <username>@nadhir.local
   uname -m          # must print aarch64
   ```

Optional: give the Pi more swap so the first `pip install` doesn't run out of memory:

```bash
sudo sed -i 's/^CONF_SWAPSIZE=.*/CONF_SWAPSIZE=2048/' /etc/dphys-swapfile && sudo systemctl restart dphys-swapfile
```

(If the file doesn't exist, your OS uses zram and you can skip this.)

---

## 3. Get the project and install everything

On the Pi:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/housseinelyatim-exe/nadhir.git
cd nadhir
```

The repository is private, so `git clone` asks for your GitHub username and a **personal access token** as the password. Or copy the folder from your laptop: `scp -r ~/Desktop/nadhir <username>@nadhir.local:~` (delete `node_modules` and `.venv` folders before copying).

Then run the installer that matches your camera:

```bash
bash box/pi/install.sh                    # USB webcam
SOURCE=picam bash box/pi/install.sh       # Raspberry Pi Camera Module
```

It takes 15–30 minutes and:
- installs system packages, PyTorch (CPU), the vision and audio packages, and Flask;
- builds the dashboard web page once, so the API serves it and Node is not needed while running;
- creates and starts the `nadhir-api` and `nadhir-box` services.

Other options, used the same way (`NAME=value bash box/pi/install.sh`):

| Variable | Default | Meaning |
|---|---|---|
| `SOURCE` | `0` | `0` = first USB webcam, `picam` = camera module, or a photo/folder path to test without a camera |
| `INTERVAL` | `10` | Seconds between readings. The Pi needs about 2–5 s per reading |
| `GPIO` | `1` | `0` if you have no LEDs or buzzer |
| `AUDIO` | `1` | `0` if you have no microphone yet |

Then create your login:

```bash
cd ~/nadhir/dashboard/backend && .venv/bin/python api.py create-user admin
```

Open **http://nadhir.local:8080** on your phone or laptop (same Wi-Fi) and sign in. If `.local` names don't work on your network, use the IP address the installer printed.

---

## 4. Wiring the LEDs and buzzer

Pin numbers are **BCM (GPIO) numbers**, not physical pin positions. You can change them in `box/box_config.json` → `"gpio"`.

| Part | GPIO | Physical pin | Wiring |
|---|---|---|---|
| Green LED (NORMAL) | GPIO 17 | 11 | pin 11 → 220 Ω → LED long leg; short leg → GND |
| Orange LED (WATCH) | GPIO 27 | 13 | pin 13 → 220 Ω → LED long leg; short leg → GND |
| Red LED (INTERVENE NOW) | GPIO 22 | 15 | pin 15 → 220 Ω → LED long leg; short leg → GND |
| Active buzzer | GPIO 23 | 16 | pin 16 → buzzer **+**; buzzer **–** → GND |
| Ground | GND | 9, 14 or 20 | shared by all four |

```
 Pi header (top view, USB ports at the bottom)
            3V3 (1) (2)  5V
          GPIO2 (3) (4)  5V
          GPIO3 (5) (6)  GND
          GPIO4 (7) (8)  GPIO14
            GND (9) (10) GPIO15
  green ◄ GPIO17 (11) (12) GPIO18
 orange ◄ GPIO27 (13) (14) GND
    red ◄ GPIO22 (15) (16) GPIO23 ► buzzer +
```

What they show:

| Dashboard state | Lights |
|---|---|
| NORMAL | green on |
| WATCH | orange on |
| INTERVENE_NOW | red blinking + buzzer beeping |
| No camera image, or dashboard API not reachable | orange short blink every 2 s |

The lights follow the box's own decision, so they keep working if Wi-Fi or the dashboard goes down.

If a buzzer draws more than about 15 mA, drive it through an NPN transistor (2N2222 + 1 kΩ base resistor) instead of straight from the pin.

**Test the wiring** without the camera:

```bash
cd ~/nadhir
sudo systemctl stop nadhir-box
vision/.venv/bin/python -c "
from gpiozero import LED, Buzzer; from time import sleep
for n,p in [('green',17),('orange',27),('red',22)]:
    print(n); l=LED(p); l.on(); sleep(1); l.off()
print('buzzer'); b=Buzzer(23); b.on(); sleep(0.5); b.off()"
sudo systemctl start nadhir-box
```

---

## 5. Camera and microphone

```bash
cd ~/nadhir
sudo systemctl stop nadhir-box                               # free the camera and mic
vision/.venv/bin/python box/check_devices.py --listen 5      # USB webcam(s) + mics, saves box/camera_0.jpg
vision/.venv/bin/python box/check_devices.py --picam         # camera module, saves box/camera_picam.jpg
```

View a snapshot on your laptop: `scp <username>@nadhir.local:~/nadhir/box/camera_0.jpg .`

**Camera module not found?**
- Check the ribbon cable. The blue side faces the USB/Ethernet ports on a Pi 4. Power the Pi off before plugging it.
- Run `rpicam-hello --list-cameras` (`libcamera-hello` on older OS versions).

**Record the siren** once, with the real alarm (or a recording played from a speaker):

```bash
cd ~/nadhir/alarm-listener
../vision/.venv/bin/python live_alarm.py devices        # find the USB mic's number
../vision/.venv/bin/python live_alarm.py record          # saves alarm_reference.wav
sudo systemctl restart nadhir-box
```

If the USB mic is not the default device, set it in the service. Re-run the installer, or edit `/etc/systemd/system/nadhir-box.service`, add `--audio-device N` to `ExecStart`, then run `sudo systemctl daemon-reload && sudo systemctl restart nadhir-box`.

---

## 6. Aim and calibrate

1. Mount the camera facing the gauges, about 30–80 cm away, with no glare on the glass.
2. Watch the readings live: `journalctl -u nadhir-box -f`
3. Open the annotated image (`box/snapshot.jpg`, refreshed every reading). Green box = read OK, orange = uncertain, red = rejected.
4. In `box/box_config.json`:
   - put the dials **left to right** in the order they appear, with each one's real `vmin`/`vmax`/unit;
   - with more than one gauge, set each `roi` (`[x1, y1, x2, y2]` pixels in the snapshot) so each dial is always matched to the right gauge.
5. Run `sudo systemctl restart nadhir-box`.

### Testing without real gauges: the test bench

Open **`https://<your-server>/bench.html`** (or `http://nadhir.local:8080/bench.html`) on a tablet, laptop or old phone and place it in front of the Pi camera, with its speaker near the microphone. No login is needed: the page holds no data.

- It shows the three gauges (oil, winding, pressure: left to right, as in `box/box_config.json`) and plays a two-tone industrial siren.
- Scenarios: **Normal**, **Slow drift** (→ WATCH), **Over the limit** (→ INTERVENE NOW), **Two signals** (oil at watch level + siren → INTERVENE NOW), **Unreadable gauge** (→ "check needed"). The panel says what the dashboard should show. **Fast ×4** speeds them up.
- Press **H** (or *Camera view*) so only the instruments are on screen. Use a matte screen at medium brightness, slightly angled, to avoid glare.
- **Siren:** the bench plays the recorded site alarm (`dashboard/frontend/public/sounds/site-alarm.mp3`). Give the Pi the same sound as its reference once (`.wav` files are not stored in Git):

  ```bash
  sudo apt-get install -y ffmpeg
  ffmpeg -i dashboard/frontend/public/sounds/site-alarm.mp3 -ar 44100 -ac 1 alarm-listener/alarm_reference.wav
  sudo systemctl restart nadhir-box
  ```

  Tested offline: detected about 2 s after the alarm starts, even through a small speaker with room noise, and held as "Detected" while it sounds. The bench's *Synthetic two-tone* is a different alarm and must stay "Quiet", which makes it a false-alarm test. The listener only recognises the alarm it was given (the same model pitched 3 % differently was missed), so on a real site, record that site's own alarm with `live_alarm.py record`.
- Exact values for repeatable tests go in the address: `bench.html?oil=92&winding=80&pressure=1.2&camera=1`.

Tested: the vision models read the bench gauges within 0.2 % of the true value. **The screen lamps are for people only:** the lamp model was trained on real indicator lamps and doesn't recognise drawn ones. To test lamps, put a real lamp (LED, 22 mm pilot light) next to the screen.

You can also print gauges: `vision/.venv/bin/python box/make_test_dial.py 62 dial.jpg`. A cheap kitchen dial thermometer in a cup of hot water gives a real, slowly moving needle.

---

## 6b. What the box does on its own

- **No lost readings.** Every reading and alert is stored on the Pi first (`box/outbox.db`) and sent when the server is reachable, in order and only once. During an internet cut the readings wait (up to about a week); the local LEDs and buzzer keep working, and a late alert arrives marked "delayed by a network cut".
- **Health report every minute**: software version, CPU temperature, free disk and memory, camera and microphone status, readings waiting. The customer sees it in Settings → Boxes; the vendor gets a Telegram message when a box goes silent for 10 minutes or reports a problem (`api.py vendor-telegram` on the server links your phone).
- **Alarm sounds from the dashboard.** The box downloads the site's sounds (Settings → Alarm sounds) and listens for all of them. *Record from the box* makes it record 10 s with its own microphone, the most accurate reference.
- **Over-the-air updates.** When the server has newer box code, the box downloads it, checks it, keeps a backup, installs it and restarts; if the new version fails 3 times it rolls back by itself. Only program files are updated: never `box/box_config.json`, alarm sounds, queued readings or the vision models. New Python packages or models still need the installer. A box updated this way has local changes for Git: before a manual `git pull`, run `git checkout -- box vision/src alarm-listener/live_alarm.py dashboard/backend/rules.py`.

## 7. Everyday commands

| What | Command |
|---|---|
| Box log, live | `journalctl -u nadhir-box -f` |
| API log | `journalctl -u nadhir-api -f` |
| Restart after a config change | `sudo systemctl restart nadhir-box` |
| Stop / start everything | `sudo systemctl stop nadhir-box nadhir-api` / `start` |
| Don't start on boot | `sudo systemctl disable nadhir-box nadhir-api` |
| Update after `git pull` | `bash box/pi/install.sh` (same options as before) |
| CPU temperature | `vcgencmd measure_temp` (keep it under 80 °C) |
| Throttling? | `vcgencmd get_throttled` (`0x0` = fine) |
| Shut down safely | `sudo poweroff` (never just pull the plug: it can corrupt the SD card) |

---

## 8. Dashboard on another computer instead (recommended for a deployment)

**On a server (recommended):** follow [deploy/README.md](deploy/README.md). Each box has its own token, from `api.py new-customer` / `add-box` or the customer's Settings → Boxes. Then run the installer in sensor-box-only mode:

```bash
API_URL=https://<your-domain> NADHIR_DEVICE_TOKEN=<this box's token> bash box/pi/install.sh
```

**On a laptop on the same network** (testing), use the Pi only as the sensor box:

1. On the laptop, run the dashboard as usual (`dashboard/README.md`). The API already listens on the network (port 8080).
2. On the Pi, create `box/pi/box.env` (start from `box/pi/box.env.example`):

   ```
   API_URL=http://<laptop-ip>:8080
   NADHIR_DEVICE_TOKEN=<contents of dashboard/backend/.device_token on the laptop>
   ```

3. On the Pi: `sudo systemctl disable --now nadhir-api && sudo systemctl restart nadhir-box`.
4. Allow port 8080 through the laptop's firewall.

Telegram alerts are sent by the API, so set them up on the machine that runs it (see [ALERTS.md](ALERTS.md)). Running the API off the Pi is the recommended deployment, because then a dead Pi still triggers a SYSTEM OFFLINE alert.

---

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `pip install` gets *Killed* | Out of memory. Add swap (section 2) and re-run the installer |
| Installer says "needs the 64-bit Raspberry Pi OS" | Re-flash with **Raspberry Pi OS (64-bit)** |
| Dashboard shows SYSTEM_OFFLINE | Box not sending. Check `journalctl -u nadhir-box -n 50` |
| Log says `camera 0 could not be opened` | Webcam unplugged, or the wrong `SOURCE`. Run `ls /dev/video*` |
| Readings slow, or log time between readings > INTERVAL | Normal on a Pi with several gauges. Raise `INTERVAL`. Check cooling with `vcgencmd measure_temp` |
| `GPIO off: ...` in the log | Wrong pins in `box_config.json`, or the user is not in the `gpio` group (`sudo usermod -aG gpio $USER`, then reboot) |
| `Microphone stopped` | USB mic unplugged, or wrong `--audio-device` |
| Siren false alarms | Record a cleaner reference, or raise `--siren-threshold` (e.g. 0.3) |
| Can't open `nadhir.local` | Use the Pi's IP (`hostname -I`). Some phones and networks don't support `.local` |
| Dashboard says login required on every refresh | Use `http://`, not `https://`, unless `NADHIR_HTTPS=1` is set behind an HTTPS proxy |
