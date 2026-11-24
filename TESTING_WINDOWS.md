# Testing NADHIR on a Windows PC with an NVIDIA GPU

This guide runs the whole system on one Windows 10/11 PC: the dashboard (API + web page), the box (camera/photos + microphone → vision + audio → dashboard) and the website. The vision models run on the **NVIDIA GPU**.

All commands are for **PowerShell**. Open it with *Start → Terminal* (or VS Code → *Terminal → New Terminal*). Commands call the Python inside each virtual environment directly, so you never need to "activate" one, and Windows script restrictions don't get in the way.

---

## 1. Install the tools (once)

| Tool | Get it | Check in PowerShell |
|---|---|---|
| NVIDIA driver (recent) | [nvidia.com/drivers](https://www.nvidia.com/Download/index.aspx) or GeForce Experience | `nvidia-smi` shows your GPU |
| Python **3.12** | [python.org/downloads](https://www.python.org/downloads/): tick **"Add python.exe to PATH"** | `py -3.12 --version` |
| Node.js **22 LTS** | [nodejs.org](https://nodejs.org) | `node --version` |
| Git | [git-scm.com](https://git-scm.com/download/win) | `git --version` |

You do **not** need to install the CUDA Toolkit: the PyTorch GPU package brings its own CUDA libraries. Only the driver is required.

Use Python 3.12. Newer versions may not have PyTorch packages yet.

## 2. Get the code

```powershell
cd $HOME\Desktop
git clone https://github.com/housseinelyatim-exe/nadhir.git
cd nadhir
```

If the dashboard/box work is still in an open pull request and not on `main` yet:

```powershell
git checkout connect-dashboard
```

Every command below starts from this `nadhir` folder unless it says `cd`.

---

## 3. Vision with the GPU (once, about 3 GB download)

```powershell
cd vision
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
.venv\Scripts\python -m pip install -r requirements.txt -r ..\alarm-listener\requirements.txt
cd ..
```

> Install **torch first, from the `cu128` index**. If you run `pip install -r requirements.txt` first, pip may install a CPU-only torch.
> `cu128` (CUDA 12.8) works with current NVIDIA drivers. If PyTorch's site recommends another CUDA version for your card, use the command from [pytorch.org/get-started/locally](https://pytorch.org/get-started/locally/) (Windows · Pip · Python · CUDA).

**Check that the GPU is used:**

```powershell
vision\.venv\Scripts\python -c "import torch; print('CUDA:', torch.cuda.is_available(), '|', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'no GPU')"
```

Expected: `CUDA: True | NVIDIA GeForce ...`. If it prints `False`, see [Troubleshooting](#troubleshooting).

**Read a test dial:**

```powershell
vision\.venv\Scripts\python box\make_test_dial.py 62 test_dial.jpg
$env:NADHIR_MODELS = "vision\models"
vision\.venv\Scripts\python vision\src\nadhir_reader.py test_dial.jpg
```

Expected: one dial with `"value": 62.0` (approx.), `"unit": "%"`, `"status": "OK"`. The models run on the GPU automatically when CUDA is available.

---

## 4. Dashboard API (terminal 1)

```powershell
cd dashboard\backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python api.py create-user admin
.venv\Scripts\python api.py
```

- `create-user` asks for a password (at least 8 characters; nothing is shown while you type). Run it again to change the password or add users.
- Keep this terminal open. It should print `Nadhir API · http://localhost:8080`.
- Check it in the browser: **http://127.0.0.1:8080/api/health** must show `{"app":"nadhir","login":true}`. If you get a 404 or another page, another program is using port 8080 (see *Troubleshooting*).
- If Windows Firewall asks, allow **Private networks** only.

## 5. Dashboard web page (terminal 2)

```powershell
cd dashboard\frontend
npm.cmd install
$env:VITE_DATA_SOURCE = "Live"
npm.cmd run dev
```

Open **http://localhost:5173** and sign in with the user from step 4.

(Use `npm.cmd`, not `npm`: PowerShell may block `npm.ps1`.)

## 6. Data source (terminal 3): pick ONE

**A. The box: real pipeline with the GPU**

```powershell
vision\.venv\Scripts\python box\nadhir_box.py --source test_dial.jpg --no-audio
```

Sources you can use:

```powershell
... box\nadhir_box.py --source 0                 # webcam 0 (try 1 for a USB camera)
... box\nadhir_box.py --source C:\path\photo.jpg  # one photo, read every 5 s
... box\nadhir_box.py --source C:\path\photos     # folder of photos, cycled
```

**B. The simulator: fake data for demos**

```powershell
cd dashboard\backend
$env:API_URL = "http://127.0.0.1:8080"
.venv\Scripts\python simulator.py
```

Scenario controls: **http://localhost:5001** (tick *Send to API*).

Don't run the box and the simulator at the same time: they write to the same dashboard.

## 7. Website (optional, terminal 4)

```powershell
cd website
py -3.12 -m http.server 8000 --bind 127.0.0.1
```

Open **http://127.0.0.1:8000**: the landing page with the 3D model.

---

## 8. Test checklist

Run these with the API, the web page and the box (6A) running.

| # | Do | Expected |
|---|---|---|
| 1 | Open http://localhost:5173 | **Sign in** page, no data visible |
| 2 | Wrong password | "Wrong username or password." |
| 3 | Correct password | Overview, label **Live**, state **NORMAL** |
| 4 | Look at Oil temperature | **≈ 74 °C** (62 % of the 0–120 °C scale in `box\box_config.json`) |
| 5 | Winding, Pressure, lamps | **Check needed**: the test image has only one dial and no lamps. This is correct: values are never invented |
| 6 | Stop the box (Ctrl+C), then run it with a hot dial: `vision\.venv\Scripts\python box\make_test_dial.py 90 test_hot.jpg` then `vision\.venv\Scripts\python box\nadhir_box.py --source test_hot.jpg --no-audio` | Oil **≈108 °C**, state **INTERVENE NOW**, new alert in **Alert Log** |
| 7 | Stop the box and wait 30 s | State **SYSTEM OFFLINE** |
| 8 | Restart the box | Back to live readings |
| 9 | Click **Log out** (bottom of the sidebar) | Back to the Sign in page |
| 10 | Open http://localhost:8080/api/state in a new private window | `{"error": "login required"}` |
| 11 | Try 6 wrong passwords | "Too many failed attempts…" for 5 minutes (restart the API to clear it) |
| 12 | Resize the browser / laptop screen | Pages fit without scrolling |

---

## 9. Test with a real camera and microphone

The checklist above uses a drawn test image. This part tests the real hardware: a webcam (built-in or USB) and a microphone.

### 9.1 Check the devices

```powershell
vision\.venv\Scripts\python box\check_devices.py --listen 5
```

- **Cameras:** each working camera is listed with its brightness and sharpness, and a snapshot is saved as `box\camera_0.jpg`, `box\camera_1.jpg`, … Open them. `WARNING: too dark` usually means the **privacy shutter** is closed, the camera is covered, or the room is too dark.
- **Microphones:** all inputs are listed, then the default mic level is shown for 5 s. Talk or clap: the peak must go **above 0.002**. If it stays silent, try another one: `--listen 5 --audio-device <index>`.

Note the camera index and the microphone index that work.

If no camera is found: close Teams, Zoom, the Camera app and any browser tab using the camera; check *Settings → Privacy & security → Camera → Let desktop apps access your camera*. Same for the microphone under *Microphone*.

### 9.2 Something for the camera to read

Any of these works:

- a real pressure gauge or thermometer with a needle,
- a **picture of a gauge** shown on a phone screen or printed on paper (search "analog pressure gauge"),
- the test dial: `vision\.venv\Scripts\python box\make_test_dial.py 40 dial.jpg`, opened full screen on a phone or a second monitor.

Put it **20–50 cm** in front of the camera, facing it, filling roughly a third of the image, with good light and no strong reflection on the glass.

### 9.3 Aim the camera with the snapshot

Stop any other box or simulator, then:

```powershell
vision\.venv\Scripts\python box\nadhir_box.py --source 0 --no-audio --snapshot box\snapshot.jpg
```

Every 5 s the terminal prints the reading and `box\snapshot.jpg` is updated with what the vision module found:

- **green box:** dial read OK, with its value,
- **orange:** uncertain (move closer, improve light, face the dial straight on),
- **red / no box:** not readable or not found.

Open `snapshot.jpg` in the Photos app (it refreshes when the file changes, or reopen it) and move the camera until the dial has a green box. Check the GPU is being used: in another terminal, `nvidia-smi` lists a `python.exe` process.

### 9.4 Calibrate

Edit `box\box_config.json` so it matches what the camera sees, **left to right**:

```json
"dials": [
  {"dial_id": "pressure", "vmin": 0, "vmax": 10, "unit": "bar", "roi": null}
],
"lamps": []
```

- `vmin` / `vmax`: the values printed at the **start and end of the needle's travel** on your gauge.
- Use the dashboard ids (`oil_temp`, `winding_temp`, `pressure`) so the reading shows on the Overview cards, and set the matching watch/limit in mind: Settings shows oil 85/100 °C, winding 105/120 °C, pressure 2.0/2.5 bar.
- Remove dials and lamps that are not in view, otherwise they always show "Check needed".
- Restart the box after editing.

### 9.5 Record the real alarm

```powershell
cd alarm-listener
..\vision\.venv\Scripts\python live_alarm.py record --device <mic index>
..\vision\.venv\Scripts\python live_alarm.py listen --dry-run --device <mic index>
cd ..
```

Play the **real alarm** (or a recording of it from a phone) near the microphone during the 10 s recording. Then, while `listen` runs, play it again: the `Match` score should go **above 0.23** and print `TEST ALERT`. Talk and play music: it should stay well below 0.23. If it's too sensitive or not sensitive enough, adjust with `--threshold` (for example `0.30` or `0.18`) and use the same value for the box below.

Only use a recording of the **real** alarm: a generic beep matches everyday noise and gives false alarms.

### 9.6 Run everything live

API (terminal 1) and web page (terminal 2) running as in steps 4–5, then:

```powershell
vision\.venv\Scripts\python box\nadhir_box.py --source 0 --audio-device <mic index> --snapshot box\snapshot.jpg
```

(Leave out `--audio-device` if the default microphone works.) The terminal should print `Listening for the alarm` and a reading every 5 s.

### 9.7 Real hardware checklist

| # | Do | Expected on the dashboard |
|---|---|---|
| R1 | Gauge in view, needle in the normal range | Value on its card (≈ what you read by eye), state **NORMAL** |
| R2 | Move the needle, or show another gauge picture at a higher value | Card follows within ~5 s; Instrument Detail chart updates |
| R3 | Needle above the **watch** threshold | **WATCH** + alert in Alert Log |
| R4 | Needle above the **limit** | **INTERVENE NOW** + alert |
| R5 | Cover the camera / turn the gauge away | That dial shows **Check needed** (never a guessed value) |
| R6 | Play the real alarm | Siren **Detected**, state **WATCH** + alert "siren detected" |
| R7 | Alarm **and** needle above watch | **INTERVENE NOW** (two independent signals agree) |
| R8 | Talk, music, door slam for 1 minute | Siren stays **Quiet**, no alert |
| R9 | Unplug the USB camera (or close the box) | After 30 s: **SYSTEM OFFLINE** |
| R10 | Plug it back and restart the box | Live readings again |
| R11 | *(optional)* Indicator lamp or LED in view, listed in `lamps` with its colour | **On / Off** in Signal status; a red/orange lamp on → **WATCH** |

Compare a few dashboard values with what you read by eye on the gauge and note the difference: that is the real-world accuracy for your setup.

Limits to keep in mind: the lamp model was trained on small LEDs and may miss large warning beacons; oblique views and small dials are harder to read (see `vision\README.md` → *Known limitations*).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `CUDA: False` | Check `nvidia-smi` works. Then reinstall torch: `vision\.venv\Scripts\python -m pip install --force-reinstall torch torchvision --index-url https://download.pytorch.org/whl/cu128` |
| `py` not found | Reinstall Python 3.12 with "Add to PATH" ticked, or use the full path `C:\Users\<you>\AppData\Local\Programs\Python\Python312\python.exe` |
| `npm` script blocked | Use `npm.cmd` instead of `npm` |
| Dashboard says *API unavailable* | Terminal 1 must be running `api.py` on port 8080 |
| Port already in use | `netstat -ano \| findstr :8080` shows the PID; stop it with `taskkill /PID <pid> /F` |
| Box: "API refused the device token" | Run the box on the same PC as the API, or set `$env:NADHIR_DEVICE_TOKEN` to the content of `dashboard\backend\.device_token` |
| Camera not opening | Run `box\check_devices.py`; try `--source 1`; close other apps using the camera; *Settings → Privacy → Camera* → allow desktop apps |
| Camera image black or very dark | Open the privacy shutter / camera switch (some laptops have a key for it); add light |
| Dial never gets a green box | Move closer, face it straight on, more light, less glare; check `box\snapshot.jpg` |
| Microphone silent | *Settings → Privacy → Microphone* → allow desktop apps; find a working one with `box\check_devices.py --listen 5 --audio-device N` |
| Siren false alarms | Re-record the reference with the real alarm; raise `--siren-threshold` (box) / `--threshold` (listener) |
| Login says **Request failed (404)** or *The NADHIR API did not answer* | The login request didn't reach `api.py`. Check these in order: **1.** http://127.0.0.1:8080/api/health shows `{"app":"nadhir",...}`. If not, another program owns port 8080: run `netstat -ano \| findstr :8080`, then stop it with `taskkill /PID <pid> /F`, or run the API on another port (`$env:API_PORT = "8081"` in terminal 1 and `$env:API_TARGET = "http://127.0.0.1:8081"` in terminal 2). **2.** http://localhost:5173/api/health shows the same. If not, Vite was not started from `dashboard\frontend`, or it is an old Vite: press Ctrl+C and run `npm.cmd run dev` again in that folder. **3.** After `git pull`, restart both terminals: an `api.py` started before the pull has no login |
| Locked out after wrong passwords | Wait 5 minutes or restart the API |
| Forgot the password | `dashboard\backend\.venv\Scripts\python dashboard\backend\api.py create-user admin` sets a new one |

## Stopping

Press **Ctrl+C** in each terminal. Data is kept in `dashboard\backend\nadhir.db`; delete that file to start with an empty dashboard (then create the user again).
