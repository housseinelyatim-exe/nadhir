# NADHIR box on a Raspberry Pi 4

The Pi is the **sensor box** installed at a customer's substation. It watches the gauges with a camera, listens for the alarm with a USB microphone, decides NORMAL / WATCH / INTERVENE NOW, shows it on LEDs and a buzzer, and sends everything to the NADHIR server, which runs the dashboard and sends the alerts.

```
                ┌──────────────── Raspberry Pi 4 ─────────────────┐
 camera ───────►│ box/nadhir_box.py ── vision (YOLO) ──┐           │
 USB mic ──────►│                   ── alarm match ────┼─ rules ───┼──► LEDs + buzzer (GPIO)
                │      box/outbox.db (readings wait here offline) ◄┘ │
                └──────────────────────────┬────────────────────────┘
                                           │ Wi-Fi / Ethernet, HTTPS + box token
                              https://dashboard.nadhir-app.tech  (server: deploy/README.md)
```

One service starts on boot: `nadhir-box`. The box updates its own software from the server (section 7).

> A demo mode where the Pi also runs the dashboard exists (section 10), but for real sites the dashboard belongs on the server: if the Pi dies, the server still raises a SYSTEM OFFLINE alert.

---

## 1. Shopping list

| Part | Notes |
|---|---|
| Raspberry Pi 4, 4 GB | |
| Official 5 V / 3 A USB-C power supply | A laptop USB port is enough for setup, not for running the camera and AI. Phone chargers cause random reboots |
| microSD card, 32 GB or more, class A1/A2 | |
| **Heatsink + fan** (or a fan case) | Required: YOLO runs the CPU at 100 %. Without cooling it throttles |
| Camera: **USB webcam** *or* **Raspberry Pi Camera Module 3** | A webcam is easiest. The Camera Module needs the ribbon cable in the CSI port |
| **USB microphone** | The Pi has **no** microphone input. Any USB mic, or a USB sound card + mic |
| 3 LEDs (green, orange, red) + 3 × 220–330 Ω resistors, active buzzer | Optional local display |
| Breadboard, jumper wires, a stand or clamp for the camera | The camera must not move once aimed |

---

## 2. Prepare the SD card (Raspberry Pi Imager)

1. Open **Raspberry Pi Imager** → **Raspberry Pi 4** → **Raspberry Pi OS (64-bit)**. It **must be 64-bit** (PyTorch has no 32-bit build). *Lite* is enough. Both Bookworm and Trixie (Debian 13) work.
2. **Edit settings** before writing:
   - **Hostname** (e.g. `nadhir`), **username** (e.g. `nadhir`) and a password
   - **Wi-Fi**: the network(s) the box will use, country **TN**. The Pi only joins networks it knows: add the site's Wi-Fi *and* the one you test with
   - **Services → Enable SSH → "Allow public-key authentication only"**, and paste your laptop's public key (`cat ~/.ssh/nadhir-pi.pub`, see below). No password is then needed to log in
3. Write the card, put it in the Pi, power it, wait about 2 minutes.

A key just for the boxes, without a passphrase (create it once on your laptop):

```bash
ssh-keygen -t ed25519 -N '' -C "nadhir boxes" -f ~/.ssh/nadhir-pi
```

> A passphrase-protected key used through the desktop key agent can **hang** at login, waiting for an unlock window you may not see. A dedicated key with `IdentityAgent none` (below) avoids it.

Already flashed without SSH? Put the card in your laptop and create an empty file named `ssh` in the `bootfs` partition: SSH is enabled at the next boot. You can also append your public key to `/home/<user>/.ssh/authorized_keys` on the `rootfs` partition.

---

## 3. Connect to the Pi

Add to your laptop's `~/.ssh/config` (then `ssh nadhir-pi` just works):

```
Host nadhir-pi
    HostName 10.42.0.11            # USB-C link (section 3b), or the Pi's Wi-Fi address
    User nadhir
    IdentityFile ~/.ssh/nadhir-pi
    IdentitiesOnly yes
    IdentityAgent none
```

### 3a. Over Wi-Fi or Ethernet (normal case)

The laptop and the Pi must be on the **same network**. Find the Pi with `getent hosts raspberrypi.local` (or the hostname you chose), the router's device list, or `hostname -I` on the Pi itself. An Ethernet cable to the router needs no Wi-Fi setup at all.

Add another Wi-Fi later (you type its password, on the Pi):

```bash
ssh -t nadhir-pi "sudo nmcli dev wifi connect '<network name>' --ask"
```

Shared networks (schools, offices) often block devices from reaching each other: use a phone hotspot or the USB-C link.

### 3b. Over the USB-C cable (no network needed)

The Pi 4's USB-C port can act as a network card ("gadget mode"); the laptop then shares its internet with the Pi. Done once, with the SD card in the laptop:

1. `bootfs/config.txt`, at the end under `[all]`: `dtoverlay=dwc2,dr_mode=peripheral`
2. `bootfs/cmdline.txt` (it must stay **one line**), right after `rootwait` add:
   `modules-load=dwc2,g_ether g_ether.dev_addr=02:4e:41:44:48:01 g_ether.host_addr=02:4e:41:44:48:02`
3. On `rootfs`, as root (`sudo`), so the Pi brings the link up (NetworkManager **ignores USB gadget devices by default**):
   - `/etc/udev/rules.d/99-usb0-managed.rules` (mode 644):
     `ACTION=="add|change", SUBSYSTEM=="net", KERNEL=="usb0", ENV{NM_UNMANAGED}="0"`
   - `/etc/NetworkManager/system-connections/usb-laptop.nmconnection` (mode 600, owner root):
     ```
     [connection]
     id=usb-laptop
     type=ethernet
     interface-name=usb0
     autoconnect=true
     [ipv4]
     method=auto
     route-metric=900
     [ipv6]
     method=link-local
     ```
4. On the laptop, once: `nmcli connection add type ethernet con-name nadhir-pi-usb ifname enx024e41444802 ipv4.method shared ipv6.method ignore`

Plug the Pi's USB-C port into the laptop (a **data** cable): the Pi gets `10.42.0.11` and internet through the laptop. When Wi-Fi also works, the Pi prefers Wi-Fi (metric 600 < 900) and keeps USB as a backup.

### 3c. Let the installer use `sudo` without a password (optional)

Raspberry Pi OS often asks the user's password for `sudo`. To let the installer and remote fixes run unattended (you type the password once):

```bash
ssh -t nadhir-pi 'echo "nadhir ALL=(ALL) NOPASSWD:ALL" | sudo tee /etc/sudoers.d/010_nadhir-nopasswd && sudo chmod 440 /etc/sudoers.d/010_nadhir-nopasswd'
```

---

## 4. Install the box for a customer

You need the customer's **box token** (shown once): from `api.py new-customer` / `add-box` on the server, the vendor **Customers** page, or the customer's **Settings → Boxes → + Connect a box**.

Get the code on the Pi, either with `git clone https://github.com/housseinelyatim-exe/nadhir.git` (private repo: GitHub username + personal access token) or copied from your laptop:

```bash
rsync -az --exclude .git --exclude node_modules --exclude .venv --exclude '*.db*' --exclude vision/notebooks \
  --exclude website ~/Desktop/nadhir/ nadhir-pi:nadhir/          # includes the vision models
```

Then on the Pi:

```bash
cd ~/nadhir
API_URL=https://dashboard.nadhir-app.tech NADHIR_DEVICE_TOKEN=<box token> bash box/pi/install.sh
```

About 10–30 minutes the first time (≈400 MB, mostly PyTorch; slower through a phone or laptop connection). It installs the system packages, PyTorch (CPU), the vision and audio libraries, writes `box/pi/box.env`, and starts the `nadhir-box` service. Within a minute the customer's **Settings → Boxes** shows **● Connected**.

Options (`NAME=value bash box/pi/install.sh`):

| Variable | Default | Meaning |
|---|---|---|
| `SOURCE` | `0` | `0` = first USB webcam, `picam` = camera module, or a photo / folder path to run **without a camera** |
| `INTERVAL` | `10` | Seconds between readings (the Pi needs 2–5 s per reading) |
| `GPIO` | `1` | `0` if no LEDs or buzzer are wired |
| `AUDIO` | `1` | `0` if no microphone yet |

**No camera yet?** Put test images in a folder and point `SOURCE` at it. 3-gauge images from the test bench (section 6) are read like a real panel:

```bash
mkdir -p ~/nadhir/box/test-images     # copy bench screenshots here, or draw one:
vision/.venv/bin/python box/make_test_dial.py 62 box/test-images/dial.jpg
API_URL=… NADHIR_DEVICE_TOKEN=… SOURCE=$HOME/nadhir/box/test-images GPIO=0 AUDIO=0 bash box/pi/install.sh
```

Swapping the image for a hot one (e.g. `bench.html?oil=108`) triggers a real INTERVENE NOW alert on the customer's phones: an end-to-end test without hardware. Re-run the installer with `SOURCE=0` (or `picam`) once the camera is plugged in.

> **Deploy the server before expecting box changes.** Boxes install the server's version of the box code, even if it is older than what you copied to the Pi.

---

## 5. Wiring the LEDs and buzzer

Pin numbers are **BCM (GPIO) numbers**, not physical pin positions. Change them in `box/box_config.json` → `"gpio"`.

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

| State | Lights |
|---|---|
| NORMAL | green on |
| WATCH | orange on |
| INTERVENE NOW | red blinking + buzzer beeping |
| No camera image, or server not reachable | orange short blink every 2 s (red still shows a real INTERVENE NOW) |

The lights follow the box's own decision, so they keep working when the internet is down. A buzzer drawing more than ~15 mA needs an NPN transistor (2N2222 + 1 kΩ base resistor).

**Test the wiring:**

```bash
cd ~/nadhir && sudo systemctl stop nadhir-box
vision/.venv/bin/python -c "
from gpiozero import LED, Buzzer; from time import sleep
for n,p in [('green',17),('orange',27),('red',22)]:
    print(n); l=LED(p); l.on(); sleep(1); l.off()
print('buzzer'); b=Buzzer(23); b.on(); sleep(0.5); b.off()"
sudo systemctl start nadhir-box
```

---

## 6. Camera, microphone, calibration and the test bench

```bash
cd ~/nadhir && sudo systemctl stop nadhir-box                # free the camera and mic
vision/.venv/bin/python box/check_devices.py --listen 5      # USB webcam(s) + mics, saves box/camera_0.jpg
vision/.venv/bin/python box/check_devices.py --picam         # camera module, saves box/camera_picam.jpg
rpicam-hello --list-cameras                                  # is the camera module seen at all?
```

`/dev/video10…31` always exist on a Pi: they are its internal video chips, not cameras. A USB webcam shows up as `/dev/video0`. Camera module not found: check the ribbon (blue side towards the USB/Ethernet ports), power off before plugging.

**The alarm sound.** The box listens for the substation's own alarm, managed in the dashboard: **Settings → Alarm sounds → 🎙 Record from the box** (sound the alarm while it records 10 s with the box's microphone, the most accurate reference), or upload a recording. Until then the box uses `alarm-listener/alarm_reference.wav` if present. The mic must be the default input, or add `--audio-device N` to the service (`live_alarm.py devices` lists them).

**Aim and calibrate:**
1. Camera 30–80 cm from the gauges, no glare on the glass.
2. Watch the readings live: `journalctl -u nadhir-box -f`, and the annotated image `box/snapshot.jpg` (green = read OK, orange = uncertain, red = rejected).
3. In `box/box_config.json` (never overwritten by updates): dials **left to right** with each one's real `vmin`/`vmax`/unit; with several gauges, set each `roi` (`[x1, y1, x2, y2]` in snapshot pixels).
4. `sudo systemctl restart nadhir-box`.

### The test bench

Open **https://dashboard.nadhir-app.tech/bench.html** on a tablet, laptop or old phone in front of the camera, speaker near the mic (no login needed).

- Three gauges (oil, winding, pressure, left to right) and the recorded site alarm as siren.
- Scenarios: **Normal**, **Slow drift** (→ WATCH), **Over the limit** (→ INTERVENE NOW), **Two signals** (oil at watch level + siren → INTERVENE NOW), **Unreadable gauge** (→ "check needed"); the panel says what the dashboard should show. **Fast ×4**, **H** = camera view.
- Exact values from the address: `bench.html?oil=92&winding=80&pressure=1.2&camera=1`.
- Measured: gauges read within 0.2 % of the true value; the site alarm detected ~2 s after it starts. **Screen lamps are for people only** (the lamp model only recognises real lamps): put a real LED next to the screen. The *Synthetic two-tone* siren is a different alarm and must stay "Quiet" (false-alarm test).

Printed gauges also work (`box/make_test_dial.py 62 dial.jpg`), and a kitchen dial thermometer in hot water gives a real, slowly moving needle.

---

## 7. What the box does on its own

- **No lost readings.** Every reading and alert is stored first in `box/outbox.db` and sent in order, once, when the server is reachable (about a week of readings can wait). Late alerts reach phones marked "delayed by a network cut".
- **Health report every minute**: software version, CPU temperature, free disk and memory, camera and mic status, readings waiting. Shown in Settings → Boxes; the vendor gets a Telegram message when a box goes silent 10 min or reports a problem.
- **Alarm sounds** are downloaded from the dashboard and all listened for.
- **Over-the-air updates.** When the server has different box code, the box downloads it, checks it, keeps a backup, installs it and restarts; if the new version fails 3 times it rolls back by itself. Only program files: never `box_config.json`, alarm sounds, queued readings or the models. New Python packages or models still need the installer. Before a manual `git pull` on an updated box: `git checkout -- box vision/src alarm-listener/live_alarm.py dashboard/backend/rules.py`.

## 8. Everyday commands

| What | Command |
|---|---|
| Box log, live | `journalctl -u nadhir-box -f` |
| Restart after a config change | `sudo systemctl restart nadhir-box` |
| Stop / start | `sudo systemctl stop nadhir-box` / `start` |
| Readings waiting to be sent | `python3 -c "import sqlite3; print(sqlite3.connect('box/outbox.db').execute('select count(*) from outbox').fetchone()[0])"` |
| Re-install (new packages, other SOURCE) | `bash box/pi/install.sh` with the same `API_URL` and token |
| CPU temperature / throttling | `vcgencmd measure_temp` (keep < 80 °C) · `vcgencmd get_throttled` (`0x0` = fine) |
| Shut down safely | `sudo poweroff` (never pull the plug: SD card corruption) |

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| Can't find the Pi on the network | Not the same network, or the Pi doesn't know this Wi-Fi (`sudo ls /etc/NetworkManager/system-connections/` on the card). Use Ethernet, a phone hotspot it knows, or the USB-C link (3b) |
| `Connection refused` on port 22 | SSH not enabled: empty `ssh` file in `bootfs` (section 2) |
| SSH connects then hangs after "Server accepts key" | The laptop's key agent waits for a passphrase window: use the dedicated key with `IdentityAgent none` (section 3) |
| USB-C link shows `NO-CARRIER` | The udev rule of 3b is missing (NetworkManager ignores gadget devices), or a charge-only cable |
| `pip install` gets *Killed* | Out of memory: add swap (`/etc/dphys-swapfile`, `CONF_SWAPSIZE=2048`) and re-run the installer |
| Installer: "needs the 64-bit Raspberry Pi OS" | Re-flash with the 64-bit OS |
| Log: `API refused the device token` / dashboard never shows the box | Wrong token in `box/pi/box.env`: get a new one (Settings → Boxes) and re-run the installer |
| Dashboard shows SYSTEM OFFLINE | Box not sending: `journalctl -u nadhir-box -n 50`; check internet on the Pi |
| `camera 0 could not be opened` | Webcam unplugged or wrong `SOURCE` (`ls /dev/video0`) |
| Red light / random reboots, `get_throttled` ≠ `0x0` | Not enough power (laptop port, phone charger): use the official 5 V / 3 A supply |
| Readings slow | Normal with several gauges: raise `INTERVAL`; check cooling |
| `GPIO off: ...` | Wrong pins in `box_config.json`, or user not in the `gpio` group (`sudo usermod -aG gpio $USER`, reboot) |
| `Microphone stopped` | USB mic unplugged, or wrong `--audio-device` |
| Siren false alarms | Record a cleaner reference from the box, or raise `--siren-threshold` (e.g. 0.3) |
| The box went back to older code | The server has older box code: deploy the server (section 4) |

## 10. Demo mode: everything on the Pi

For a stand-alone demo without a server, run the installer **without** `API_URL`: it also installs the dashboard on the Pi (`nadhir-api` service, port 8080, built web page) and the box sends to it.

```bash
bash box/pi/install.sh                                         # or SOURCE=picam …
cd ~/nadhir/dashboard/backend && .venv/bin/python api.py create-user admin
```

Open `http://<pi-address>:8080` on the same network. Telegram alerts then need `api.py telegram-setup` on the Pi ([ALERTS.md](ALERTS.md)), and nobody is told if the Pi itself fails: don't use this on a real site.
