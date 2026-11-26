"""Box health report, sent to the server every minute (POST /api/devices/health).

Shown to the customer in Settings → Boxes and to the vendor in the fleet view; the server
warns the vendor on Telegram when a box goes silent or reports a problem. Health is a
snapshot, so it is sent directly and never queued: an old report is worth nothing.
"""

import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import requests

import bundle
import updater

ROOT = Path(__file__).resolve().parent.parent
INTERVAL_S = 60


def software_version():
    """Git commit of the code the box runs (what over-the-air updates compare against)."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h %cs"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def system_health():
    h = {}
    t = _read("/sys/class/thermal/thermal_zone0/temp")          # Raspberry Pi and most Linux boards
    if t and t.lstrip("-").isdigit():
        h["cpu_temp_c"] = round(int(t) / 1000, 1)
    up = _read("/proc/uptime")
    if up:
        h["uptime_s"] = int(float(up.split()[0]))
    mem = _read("/proc/meminfo")
    if mem:
        info = {line.split(":")[0]: int(line.split()[1]) for line in mem.splitlines() if line.split()[1:2]}
        if "MemAvailable" in info:
            h["mem_free_mb"] = info["MemAvailable"] // 1024
    disk = shutil.disk_usage(ROOT)
    h["disk_free_mb"] = disk.free // (1024 * 1024)
    try:
        h["load"] = round(os.getloadavg()[0], 2)
    except OSError:
        pass
    try:                                                        # Raspberry Pi: under-voltage / throttling
        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3).stdout
        if "=" in out:
            h["throttled"] = out.strip().split("=")[1] != "0x0"
    except (OSError, subprocess.SubprocessError):
        pass
    return h


class Health:
    """The main loop updates `status`; a thread sends the report every minute."""

    def __init__(self, url, headers, log, outbox=None, siren=None, source_label="", fallback_sound=None):
        self.url, self.headers, self.log = url.rstrip("/"), headers, log
        self.fallback_sound = Path(fallback_sound) if fallback_sound else None
        self.sounds_tag = None                     # which of the site's alarm sounds the box has
        self.outbox, self.siren, self.source_label = outbox, siren, source_label
        self.version = software_version()
        self.code_version = bundle.version()       # compared with the server's bundle for updates
        self.status = {"camera_ok": None, "last_frame_at": None, "loop_s": None}
        self.started = time.time()

    def frame(self, ok, loop_s=None):
        self.status["camera_ok"] = ok
        if ok:
            self.status["last_frame_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if loop_s is not None:
            self.status["loop_s"] = round(loop_s, 2)

    def report(self):
        mic = None if self.siren is None else (self.siren.error is None)
        st = updater.state()
        return {"version": self.code_version, "git": self.version, **system_health(), **self.status,
                "rolled_back_from": st.get("rolled_back_from"),
                "camera": self.source_label, "mic_ok": mic,
                "outbox_waiting": self.outbox.pending() if self.outbox else 0,
                "program_uptime_s": int(time.time() - self.started)}

    # ── alarm sounds of the site ─────────────────────────────────────────
    def sync_sounds(self, tag):
        """Download the site's alarm sounds (box/alarm_refs/<id>.wav) and listen for all of them."""
        folder = ROOT / "box" / "alarm_refs"
        folder.mkdir(exist_ok=True)
        ids = [x for x in tag.split(",") if x]
        for sid in ids:
            path = folder / f"{sid}.wav"
            if not path.exists():
                r = requests.get(f"{self.url}/api/alarm-sounds/{sid}/audio", headers=self.headers, timeout=30)
                r.raise_for_status()
                path.write_bytes(r.content)
        for old in folder.glob("*.wav"):
            if old.stem not in ids:
                old.unlink()
        paths = [folder / f"{sid}.wav" for sid in ids]
        if not paths and self.fallback_sound and self.fallback_sound.exists():
            paths = [self.fallback_sound]          # the site has no sound yet: keep the local one
        self.siren.set_references(paths)
        self.sounds_tag = tag

    def record(self, order):
        """The dashboard asked for a recording: record with this microphone and upload it."""
        seconds = min(30, max(3, int(order.get("seconds", 10))))
        self.log(f"Recording the alarm for {seconds} s (requested from the dashboard)")
        try:
            wav = self.siren.record(seconds)
        except Exception as e:
            self.log(f"Recording failed: {e}")
            return
        r = requests.post(self.url + "/api/alarm-sounds", params={"name": order.get("name", "Alarm")}, data=wav,
                          headers={**self.headers, "Content-Type": "audio/wav"}, timeout=60)
        self.log("Recording uploaded" if r.ok else f"Recording refused: HTTP {r.status_code} {r.text[:150]}")

    def start(self):
        threading.Thread(target=self._run, name="health", daemon=True).start()
        return self

    def _run(self):
        time.sleep(5)                                           # let the first frame arrive
        while True:
            try:
                r = requests.post(self.url + "/api/devices/health", json=self.report(), headers=self.headers, timeout=10)
                orders = r.json() if r.ok else {}
                if self.siren is not None and orders.get("sounds") is not None and orders["sounds"] != self.sounds_tag:
                    self.sync_sounds(orders["sounds"])
                if self.siren is not None and orders.get("record"):
                    self.record(orders["record"])
                if orders.get("update"):
                    try:
                        if updater.apply(self.url, self.headers, orders["update"], self.log):
                            updater.restart()
                    except Exception as e:
                        self.log(f"Update to {orders['update'].get('version')} not installed: {e}")
            except requests.RequestException:
                pass                                            # offline: the outbox already says so
            except Exception as e:                              # never let health reporting stop the box
                self.log(f"Health report failed: {e!r}")
            time.sleep(INTERVAL_S)
