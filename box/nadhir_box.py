"""NADHIR box: the on-site program that connects the sensors to the dashboard.

Every few seconds it:
  1. grabs an image (camera, or a photo / folder of photos when no camera is installed),
  2. reads the dials and lamps with the vision module (vision/src/nadhir_reader.py),
  3. adds the siren state from the microphone (alarm-listener/live_alarm.py),
  4. decides NORMAL / WATCH / INTERVENE_NOW with the dashboard rules (dashboard/backend/rules.py),
  5. queues the reading (and an alert when the state gets worse) in box/outbox.db; a background
     sender delivers them to the dashboard API, so nothing is lost while the internet is down.

Run it instead of the simulator: both write to the same API.
"""

import argparse
import json
import os
import sys
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / "vision" / "src"), str(ROOT / "alarm-listener"), str(ROOT / "dashboard" / "backend")]

import rules                                  # dashboard/backend/rules.py (no extra dependencies)

DEFAULT_CONFIG = Path(__file__).with_name("box_config.json")
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SEVERITY = {"NORMAL": 0, "SYSTEM_OFFLINE": 0, "WATCH": 1, "INTERVENE_NOW": 2}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(msg):
    print(f"[{now_iso()}] {msg}", flush=True)


# ── images ───────────────────────────────────────────────────────────────
class ImageSource:
    """A camera index ("0"), "picam" (Raspberry Pi camera module), one image file,
    or a folder of images (cycled in name order)."""

    def __init__(self, spec):
        import cv2
        self.cv2, self.cap, self.picam, self.files, self.i = cv2, None, None, [], 0
        path = Path(spec).expanduser()
        if spec == "picam":
            try:
                from picamera2 import Picamera2  # apt install python3-picamera2 (venv with --system-site-packages)
            except ImportError:
                raise ValueError("picamera2 is not installed: sudo apt install python3-picamera2, and create "
                                 "the venv with --system-site-packages (see RASPBERRY_PI.md)")
            self.picam = Picamera2()
            # "RGB888" is stored B, G, R in memory, which is the order OpenCV expects
            self.picam.configure(self.picam.create_still_configuration(
                main={"size": (1640, 1232), "format": "RGB888"}, buffer_count=2))
            self.picam.start()
            time.sleep(2)                         # auto exposure / white balance settle
            self.label = "Raspberry Pi camera"
        elif spec.isdigit():
            from check_devices import open_camera
            self.cap = open_camera(cv2, int(spec))
            if not self.cap.isOpened():
                raise ValueError(f"camera {spec} could not be opened (run box/check_devices.py)")
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            for _ in range(30):                   # let exposure settle (~1 s) before the first reading
                self.cap.read()
            self.label = f"camera {spec}"
        elif path.is_dir():
            self.files = sorted(p for p in path.iterdir() if p.suffix.lower() in IMAGE_TYPES)
            if not self.files:
                raise ValueError(f"no images in {path}")
            self.label = f"{len(self.files)} images in {path}"
        elif path.is_file():
            self.files, self.label = [path], str(path)
        else:
            raise ValueError(f"{spec} is not a camera index, an image or a folder")

    def grab(self):
        if self.picam is not None:
            try:
                return self.picam.capture_array("main")
            except Exception as e:
                log(f"Pi camera capture failed: {e}")
                return None
        if self.cap is not None:
            for _ in range(4):                    # drop frames buffered since the last reading
                self.cap.grab()
            ok, frame = self.cap.read()
            return frame if ok else None
        frame = self.cv2.imread(str(self.files[self.i % len(self.files)]))
        self.i += 1
        return frame


# ── siren ────────────────────────────────────────────────────────────────
class SirenMonitor:
    """Listens on the microphone in the background with the alarm-listener fingerprint matcher.
    It can match several alarm sounds (the site's sounds from the dashboard); the siren counts as
    detected for `hold` seconds after any of them scores above the threshold. It can also record
    a new reference with this microphone (the dashboard's "Record from the box")."""

    def __init__(self, references, device, threshold, hold):
        import numpy as np
        import sounddevice as sd
        import live_alarm
        self.np, self.sd, self.la = np, sd, live_alarm
        self.device, self.threshold, self.hold = device, threshold, hold
        self.last_hit, self.score, self.error = -float("inf"), 0.0, None
        self.refs, self.samples = [], live_alarm.RATE * 2
        self.recording = None                     # {"needed": samples, "chunks": [], "done": Event}
        self.set_references(references)
        threading.Thread(target=self._run, daemon=True).start()

    def set_references(self, paths):
        refs = []
        for path in paths:
            try:
                peaks, n = self.la.load_reference(str(path))
                refs.append((Path(path).stem, peaks, n))
            except Exception as e:
                log(f"Alarm sound {Path(path).name} ignored: {e}")
        self.refs = refs                          # swapped at once: the listening thread picks it up
        self.samples = max([n for *_, n in refs], default=self.la.RATE * 2)
        log(f"Listening for {len(refs)} alarm sound(s)" if refs else "No alarm sound yet: the siren can't be detected")

    def record(self, seconds):
        """Record `seconds` from the microphone; returns 44.1 kHz mono 16-bit WAV bytes."""
        import io
        import soundfile as sf
        rec = {"needed": int(seconds * self.la.RATE), "chunks": [], "done": threading.Event()}
        self.recording = rec
        if not rec["done"].wait(timeout=seconds + 10):
            self.recording = None
            raise RuntimeError(self.error or "the microphone gave no sound")
        buf = io.BytesIO()
        sf.write(buf, self.np.concatenate(rec["chunks"])[:rec["needed"]], self.la.RATE, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def _run(self):
        np, la = self.np, self.la
        history = np.empty(0, dtype=np.float32)
        try:
            with self.sd.InputStream(samplerate=la.RATE, channels=1, dtype="float32",
                                     blocksize=la.RATE // 4, device=self.device) as stream:
                while True:
                    block, _ = stream.read(la.RATE // 4)
                    rec = self.recording
                    if rec is not None:
                        rec["chunks"].append(block[:, 0].copy())
                        if sum(len(c) for c in rec["chunks"]) >= rec["needed"]:
                            self.recording = None
                            rec["done"].set()
                    refs = self.refs
                    history = np.concatenate((history, block[:, 0]))[-self.samples:]
                    if not refs or len(history) < min(n for *_, n in refs):
                        continue
                    loud = np.sqrt(np.mean(history ** 2)) >= 0.002
                    self.score = max((la.match(peaks, history[-n:]) for _, peaks, n in refs
                                      if len(history) >= n), default=0.0) if loud else 0.0
                    if self.score >= self.threshold:
                        self.last_hit = time.monotonic()
        except Exception as e:                    # microphone unplugged, busy, ...
            self.error = str(e)
            log(f"Microphone stopped: {e}")

    def state(self):
        if self.error or not self.refs:           # no audio or nothing to match: zero confidence
            return {"detected": False, "confidence": 0.0}
        detected = time.monotonic() - self.last_hit <= self.hold
        margin = abs(self.score - self.threshold) / self.threshold
        return {"detected": detected, "confidence": round(min(1.0, 0.5 + margin / 2), 2)}


# ── local lights and buzzer (Raspberry Pi GPIO, optional) ───────────────
class Indicator:
    """Shows the state on the box itself, so it works even when the network is down.
    NORMAL: green on. WATCH: orange on. INTERVENE_NOW: red blinking + buzzer beeping.
    No image / API down: orange blinking slowly. Pins (BCM numbers) come from box_config.json "gpio"."""

    def __init__(self, pins):
        from gpiozero import LED, Buzzer         # preinstalled on Raspberry Pi OS
        self.green, self.orange, self.red = LED(pins["green"]), LED(pins["orange"]), LED(pins["red"])
        self.buzzer = Buzzer(pins["buzzer"]) if pins.get("buzzer") is not None else None
        self.shown = None

    def show(self, state):
        if state == self.shown:
            return
        self.shown = state
        for out in (self.green, self.orange, self.red, self.buzzer):
            if out is not None:
                out.off()
        if state == "NORMAL":
            self.green.on()
        elif state == "WATCH":
            self.orange.on()
        elif state == "INTERVENE_NOW":
            self.red.blink(on_time=0.3, off_time=0.3)
            if self.buzzer:
                self.buzzer.beep(on_time=0.3, off_time=0.7)
        else:                                     # "FAULT": no image or dashboard unreachable
            self.orange.blink(on_time=0.2, off_time=1.8)

    def close(self):
        for out in (self.green, self.orange, self.red, self.buzzer):
            if out is not None:
                out.close()


# ── vision → dashboard format ────────────────────────────────────────────
def to_dashboard(vision, lamp_colors):
    """Adapt the vision output to the exact format the dashboard API validates."""
    dials = []
    for d in vision["dials"]:
        d = dict(d, confidence=round(min(1.0, max(0.0, float(d["confidence"]))), 2))
        if d["status"] == "REJECTED" or d["value"] is None:          # never an invented value
            d.update(value=None, status="REJECTED", message="check needed")
        else:
            d["value"] = round(float(d["value"]), 2)
        dials.append(d)
    lamps = []
    for lamp in vision["lamps"]:
        color = lamp_colors.get(lamp["lamp_id"])
        if color is None:                         # the API needs a colour for a lit lamp
            log(f"Ignoring unconfigured lamp {lamp['lamp_id']} (add it to box_config.json)")
            continue
        unreadable = lamp["status"] == "REJECTED" or lamp["state"] is None
        on = lamp["state"] == "on" and not unreadable
        lamps.append({"lamp_id": lamp["lamp_id"], "state": "on" if on else "off",
                      "color": color if on else None,
                      "confidence": round(min(1.0, max(0.0, float(lamp["confidence"]))), 2),
                      "status": "REJECTED" if unreadable else lamp["status"]})
    return dials, lamps


# ── dashboard API ────────────────────────────────────────────────────────
class Dashboard:
    def __init__(self, url, dry_run, token):
        self.url, self.dry_run = url.rstrip("/"), dry_run
        self.headers = {"X-Device-Token": token}

    def thresholds(self):
        """Watch / limit thresholds from the Settings screen, so the dashboard stays the source of truth."""
        try:
            items = requests.get(self.url + "/api/config", headers=self.headers, timeout=3).json()["instruments"]
            found = {i["instrument_id"]: {"watch": i["watch_threshold"], "limit": i["limit_threshold"],
                                          "max_rise_per_min": i["max_rise_per_min"]}
                     for i in items if i["kind"] == "dial" and i["watch_threshold"] is not None}
            if found:
                return found
        except (requests.RequestException, ValueError, KeyError) as e:
            log(f"Could not load thresholds from the API ({e.__class__.__name__}); using defaults")
        return rules.DEFAULT_THRESHOLDS

    def post(self, path, payload):
        if self.dry_run:
            print(json.dumps(payload, indent=2, ensure_ascii=False), flush=True)
            return True
        try:
            r = requests.post(self.url + path, json=payload, headers=self.headers, timeout=5)
        except requests.RequestException as e:
            log(f"API unreachable ({e.__class__.__name__}): is dashboard/backend/api.py running on {self.url}?")
            return False
        if r.status_code == 401:
            log("API refused the device token: set NADHIR_DEVICE_TOKEN to the value in "
                "dashboard/backend/.device_token (or run the box on the same machine as the API)")
            return False
        if r.status_code >= 300:
            log(f"API {path} -> HTTP {r.status_code}: {r.text.strip()[:300]}")
            return False
        return True


def save_snapshot(frame, vision, debug, path):
    """Draw what the vision module found: green = read OK, orange = uncertain, red = rejected."""
    import cv2
    img = frame.copy()
    colors = {"OK": (60, 160, 40), "UNCERTAIN": (0, 150, 230), "REJECTED": (40, 40, 210)}
    items = [(d, b["box"], f"{d['dial_id']}: {d['value'] if d['value'] is not None else 'check needed'} {d['unit']}")
             for d, b in zip(vision["dials"], debug["dials"])]
    items += [(l, b["box"], f"{l['lamp_id']}: {l['state'] or 'not seen'}")
              for l, b in zip(vision["lamps"], debug["lamps"])]
    for item, box, label in items:
        if not box:
            continue
        x1, y1, x2, y2 = map(int, box)
        color = colors.get(item["status"], (200, 200, 200))
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3)
        cv2.putText(img, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    cv2.imwrite(str(path), img)


# ── main loop ────────────────────────────────────────────────────────────
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", default="0",
                   help='camera index (default 0), "picam" (Raspberry Pi camera), an image file or a folder of images')
    p.add_argument("--api", default=os.environ.get("API_URL", "http://127.0.0.1:8080"), help="dashboard API URL")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="dial calibration and lamp colours")
    p.add_argument("--interval", type=float, default=5, help="seconds between readings")
    p.add_argument("--once", action="store_true", help="send one reading and stop")
    p.add_argument("--dry-run", action="store_true", help="print the JSON instead of sending it")
    p.add_argument("--snapshot", type=Path, default=None,
                   help="save each image with the detected dials/lamps drawn on it (to aim the camera)")
    p.add_argument("--no-audio", action="store_true", help="do not use the microphone")
    p.add_argument("--audio-reference", type=Path, default=ROOT / "alarm-listener" / "alarm_reference.wav")
    p.add_argument("--audio-device", type=int, default=None)
    p.add_argument("--siren-threshold", type=float, default=0.23)
    p.add_argument("--siren-hold", type=float, default=10, help="seconds a siren match stays 'detected'")
    p.add_argument("--gpio", action="store_true",
                   help='Raspberry Pi: show the state on LEDs and a buzzer (pins in box_config.json "gpio")')
    args = p.parse_args()
    import updater
    updater.on_start(log)                          # rolls back a fresh update that keeps failing

    config = json.loads(args.config.read_text(encoding="utf-8"))
    os.environ.setdefault("NADHIR_MODELS", str(ROOT / "vision" / "models"))
    import nadhir_reader as nr                     # loads OpenCV; YOLO models load on the first image
    nr.MODELS_DIR = Path(os.environ["NADHIR_MODELS"])
    nr.SITE_ID = config.get("site_id", "site-01")
    nr.DIALS = config.get("dials", [])
    nr.LAMPS = [{"lamp_id": l["lamp_id"], "roi": l.get("roi")} for l in config.get("lamps", [])]
    lamp_colors = {l["lamp_id"]: l["color"] for l in config.get("lamps", [])}

    try:
        source = ImageSource(args.source)
    except ValueError as e:
        sys.exit(f"Image source: {e}")
    siren = None
    if args.no_audio:
        log("Audio off: siren reported as not detected")
    else:
        # The site's alarm sounds come from the dashboard (Settings → Alarm sounds); until they are
        # downloaded, or if the site has none, the local alarm-listener/alarm_reference.wav is used.
        local = [args.audio_reference] if args.audio_reference.exists() else []
        try:
            siren = SirenMonitor(local, args.audio_device, args.siren_threshold, args.siren_hold)
            log(f"Microphone on (match threshold {args.siren_threshold})")
        except Exception as e:
            log(f"Audio off: {e}")

    indicator = None
    if args.gpio:
        try:
            indicator = Indicator(config["gpio"])
            log(f"GPIO lights on: {config['gpio']}")
        except Exception as e:
            log(f"GPIO off: {e}")

    token_file = ROOT / "dashboard" / "backend" / ".device_token"
    token = os.environ.get("NADHIR_DEVICE_TOKEN", "").strip() or (
        token_file.read_text().strip() if token_file.exists() else "")
    api = Dashboard(args.api, args.dry_run, token)
    outbox = None
    if not args.dry_run:
        from outbox import Outbox
        outbox = Outbox(Path(__file__).with_name("outbox.db"), api.url, api.headers, log,
                        on_sent=lambda: updater.mark_good(log)).start()
    health = None
    if not args.dry_run:
        from health import Health
        health = Health(api.url, api.headers, log, outbox, siren, source.label,
                        fallback_sound=args.audio_reference).start()
        log(f"Software version {health.version}")
    thresholds = api.thresholds()
    thresholds_at = time.monotonic()               # re-read every minute: the customer edits them in the dashboard
    history = {}                                   # dial_id -> recent (time, value), for the rise-rate rule
    previous = "NORMAL"
    log(f"Reading {source.label} every {args.interval:g} s -> {'stdout (dry run)' if args.dry_run else api.url}")

    while True:
        started = time.monotonic()
        if not args.dry_run and started - thresholds_at > 60:
            thresholds, thresholds_at = api.thresholds(), started
        frame = source.grab()
        if health:
            health.frame(frame is not None, time.monotonic() - started)
        if frame is None:
            log("No image from the source; nothing sent (the dashboard will go SYSTEM_OFFLINE)")
            if indicator:
                indicator.show("FAULT")
        else:
            vision, debug = nr.read_image_debug(frame)
            if args.snapshot:
                save_snapshot(frame, vision, debug, args.snapshot)
            dials, lamps = to_dashboard(vision, lamp_colors)
            siren_state = siren.state() if siren else {"detected": False, "confidence": 0.0}
            ts = now_iso()
            now = rules.parse_ts(ts)
            result = rules.evaluate(dials, lamps, siren_state, ts, now=now,
                                    thresholds=thresholds, history=history)
            for d in dials:
                if d["value"] is not None:
                    h = history.setdefault(d["dial_id"], deque(maxlen=200))
                    h.append((now, d["value"]))
            reading = {"timestamp": ts, "site_id": vision["site_id"], "dials": dials, "lamps": lamps,
                       "siren": siren_state, "system_state": result.state}
            if outbox:
                outbox.put("/api/readings", reading)
            else:
                api.post("/api/readings", reading)                    # dry run: print it
            online = outbox.online if outbox else True
            summary = ", ".join(f"{d['dial_id']}={d['value']}" if d["value"] is not None
                                else f"{d['dial_id']}=check needed" for d in dials) or "no dials"
            waiting = outbox.pending() if outbox else 0
            log(f"{result.state:<13} {summary} | siren {'ON' if siren_state['detected'] else 'quiet'}"
                + ("" if online and waiting <= 1 else f"  (offline: {waiting} waiting on the box)"))

            if SEVERITY[result.state] > SEVERITY[previous]:                # state got worse -> alert
                alert = {"alert_id": f"B-{ts[:19].replace('-', '').replace(':', '')}-{uuid.uuid4().hex[:8]}",
                         "level": result.state, "created_at": ts, "trigger": result.trigger,
                         "recipients": [],   # the dashboard API notifies the contacts (Telegram)
                         "responses": [], "outcome": None}
                if outbox:
                    outbox.put("/api/alerts", alert)
                else:
                    api.post("/api/alerts", alert)
                log(f"Alert {alert['alert_id']} ({result.state}): {result.trigger}")
            previous = result.state
            if indicator:                         # local lights follow the state even if the API is down
                indicator.show(result.state if online else
                               ("INTERVENE_NOW" if result.state == "INTERVENE_NOW" else "FAULT"))
        if args.once:
            return
        time.sleep(max(0.0, args.interval - (time.monotonic() - started)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
