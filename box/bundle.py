"""The box's program code as one bundle, for over-the-air updates.

The server builds the bundle from its copy of the repository; the box computes the same
version from its own files. When they differ, the box downloads the bundle and installs it
(box/updater.py). Only program code is in it: never the site's calibration
(box/box_config.json), alarm sounds, queued readings, secrets or the vision models.
"""

import hashlib
import io
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# What the box runs. Paths are relative to the repository root.
FILES = [
    "box/nadhir_box.py", "box/outbox.py", "box/health.py", "box/updater.py", "box/bundle.py",
    "box/check_devices.py", "box/make_test_dial.py", "box/pi/install.sh",
    "vision/src/nadhir_reader.py",
    "alarm-listener/live_alarm.py",
    "dashboard/backend/rules.py",
]


def files(root=ROOT):
    return [f for f in FILES if (Path(root) / f).is_file()]


def version(root=ROOT):
    """Content hash of the bundle files: the same code gives the same version everywhere."""
    h = hashlib.sha256()
    for f in files(root):
        h.update(f.encode() + b"\0" + (Path(root) / f).read_bytes() + b"\0")
    return "v-" + h.hexdigest()[:10]


def build(root=ROOT):
    """(version, tar.gz bytes, sha256 of the bytes). Deterministic for the same files."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", compresslevel=6) as tar:
        for f in files(root):
            data = (Path(root) / f).read_bytes()
            info = tarfile.TarInfo(f)
            info.size, info.mode, info.mtime = len(data), 0o755 if f.endswith(".sh") else 0o644, 0
            tar.addfile(info, io.BytesIO(data))
    raw = buf.getvalue()
    return version(root), raw, hashlib.sha256(raw).hexdigest()
