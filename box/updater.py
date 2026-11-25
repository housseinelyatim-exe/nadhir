"""Over-the-air update of the box's code, with automatic rollback.

  1. The server announces a newer bundle (version + sha256) in its reply to the health report.
  2. The box downloads it, checks the sha256 and the version, compiles every file and runs the new
     program's --help in a scratch folder. Any failure: nothing is changed.
  3. Current files are saved to box/.update_backup.tar.gz, the new ones are swapped in, and the
     program restarts itself.
  4. The new version must deliver one reading to the server. If it fails to within 3 starts, the
     backup is restored automatically and the server is told (so it doesn't offer it again).
"""

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import requests

import bundle

ROOT = bundle.ROOT
STATE = ROOT / "box" / ".update_state.json"
BACKUP = ROOT / "box" / ".update_backup.tar.gz"
MAX_ATTEMPTS = 3


def state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _save(st):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st))
    os.replace(tmp, STATE)


def restart():
    """Start the box program again in this same process (works with or without systemd)."""
    os.execv(sys.executable, [sys.executable] + sys.argv)


def _extract(raw, dest):
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or m.name not in bundle.FILES:      # nothing outside the known code files
                raise RuntimeError(f"unexpected file in bundle: {m.name}")
            target = Path(dest) / m.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(m).read())
            target.chmod(m.mode & 0o755)


def apply(url, headers, order, log):
    """Install the announced bundle. Returns True when the files were replaced (caller restarts)."""
    r = requests.get(url + "/api/box/bundle", headers=headers, timeout=120)
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != order["sha256"]:
        raise RuntimeError("downloaded bundle is damaged (sha256 mismatch)")
    with tempfile.TemporaryDirectory() as tmp:
        _extract(r.content, tmp)
        got = bundle.version(tmp)
        if got != order["version"]:
            raise RuntimeError(f"bundle is {got}, expected {order['version']}")
        for f in bundle.files(tmp):
            if f.endswith(".py"):
                compile((Path(tmp) / f).read_text(encoding="utf-8"), f, "exec")
        check = subprocess.run([sys.executable, str(Path(tmp) / "box" / "nadhir_box.py"), "--help"],
                               capture_output=True, text=True, timeout=120, cwd=tmp)
        if check.returncode != 0:
            raise RuntimeError("new version doesn't start: " + (check.stderr.strip().splitlines() or ["?"])[-1])
        old = bundle.version()
        with tarfile.open(BACKUP, "w:gz") as tar:                  # what we have now, for rollback
            for f in bundle.files():
                tar.add(ROOT / f, arcname=f)
        for f in bundle.files(tmp):
            target = ROOT / f
            target.parent.mkdir(parents=True, exist_ok=True)
            staged = target.with_name(target.name + ".new")
            staged.write_bytes((Path(tmp) / f).read_bytes())
            staged.chmod((Path(tmp) / f).stat().st_mode & 0o755)
            os.replace(staged, target)                             # atomic per file
    _save({"version": order["version"], "previous": old, "attempts": 0, "good": False})
    log(f"Updated {old} → {order['version']}; restarting")
    return True


def on_start(log):
    """Call first thing at start: counts attempts of a fresh update and rolls back if it keeps failing."""
    st = state()
    if not st or st.get("good"):
        return
    st["attempts"] = st.get("attempts", 0) + 1
    if st["attempts"] > MAX_ATTEMPTS and BACKUP.exists():
        with tarfile.open(BACKUP, "r:gz") as tar:
            _extract_backup(tar)
        _save({"good": True, "version": st.get("previous"), "rolled_back_from": st.get("version")})
        log(f"Update {st.get('version')} failed {MAX_ATTEMPTS} times: rolled back to {st.get('previous')}")
        restart()
    _save(st)
    log(f"Running freshly updated version {st.get('version')} (start {st['attempts']} of {MAX_ATTEMPTS})")


def _extract_backup(tar):
    for m in tar.getmembers():
        if m.isfile() and m.name in bundle.FILES:
            target = ROOT / m.name
            staged = target.with_name(target.name + ".new")
            staged.write_bytes(tar.extractfile(m).read())
            os.replace(staged, target)


def mark_good(log):
    """The new version delivered a reading: keep it."""
    st = state()
    if st and not st.get("good"):
        st["good"] = True
        _save(st)
        log(f"Update {st.get('version')} confirmed")
