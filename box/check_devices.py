"""Check the camera(s) and microphone(s) before running the box.

    python check_devices.py              # list cameras + microphones, save one snapshot per camera
    python check_devices.py --listen 3   # also show the microphone level for 3 s (default mic)
    python check_devices.py --listen 3 --audio-device 5
    python check_devices.py --picam      # Raspberry Pi camera module (saves camera_picam.jpg)

Snapshots are saved next to this script as camera_<index>.jpg. Open them to check
the gauges and lamps are in view, sharp and well lit. Then run the box with
--source <index> (and --audio-device <index> if the default mic is not the right one).
"""
import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def open_camera(cv2, index):
    """DirectShow opens faster and more reliably than the default backend on Windows."""
    if sys.platform == "win32":
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if cap.isOpened():
            return cap
        cap.release()
    return cv2.VideoCapture(index)


def check_cameras(max_index):
    import cv2
    print("Cameras")
    found = 0
    for i in range(max_index):
        cap = open_camera(cv2, i)
        if not cap.isOpened():
            cap.release()
            continue
        frame = None
        for _ in range(30):                      # first ~1 s of frames is dark while exposure adjusts
            ok, f = cap.read()
            if ok:
                frame = f
            time.sleep(0.05)
        cap.release()
        if frame is None:
            print(f"  {i}: opens but gives no image (in use by another app?)")
            continue
        found += 1
        path = HERE / f"camera_{i}.jpg"
        cv2.imwrite(str(path), frame)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        bright, sharp = gray.mean(), cv2.Laplacian(gray, cv2.CV_64F).var()
        notes = []
        if bright < 35:
            notes.append("too dark")
        if bright > 240:
            notes.append("too bright")
        if sharp < 15:
            notes.append("blurry")
        print(f"  {i}: {frame.shape[1]}x{frame.shape[0]}  brightness {bright:.0f}  sharpness {sharp:.0f}"
              f"  {'OK' if not notes else 'WARNING: ' + ', '.join(notes)}  -> {path.name}")
    if not found:
        print("  none found (check the cable, privacy settings, or close apps using the camera)")


def check_picam():
    import cv2
    print("Raspberry Pi camera")
    try:
        from picamera2 import Picamera2
        cam = Picamera2()
        cam.configure(cam.create_still_configuration(main={"size": (1640, 1232), "format": "RGB888"}))
        cam.start()
        time.sleep(2)
        frame = cam.capture_array("main")
        cam.close()
    except Exception as e:
        print(f"  not available: {e}  (cable, 'rpicam-hello --list-cameras', python3-picamera2 installed?)")
        return
    path = HERE / "camera_picam.jpg"
    cv2.imwrite(str(path), frame)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    print(f"  {frame.shape[1]}x{frame.shape[0]}  brightness {gray.mean():.0f}  "
          f"sharpness {cv2.Laplacian(gray, cv2.CV_64F).var():.0f}  -> {path.name}")


def check_microphones(listen, device):
    import numpy as np
    import sounddevice as sd
    print("\nMicrophones")
    default_in = sd.default.device[0]
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            print(f"  {i}: {d['name']}{'   <- default' if i == default_in else ''}")
    if not listen:
        return
    print(f"\nLevel on {'default' if device is None else device} for {listen:g} s "
          "(talk or play the alarm; above 0.002 counts as sound):")
    levels = []

    def cb(indata, frames, t, status):
        levels.append(float(np.sqrt(np.mean(indata[:, 0] ** 2))))
    with sd.InputStream(samplerate=44100, channels=1, dtype="float32", blocksize=11025, device=device, callback=cb):
        end = time.time() + listen
        while time.time() < end:
            time.sleep(0.25)
            if levels:
                bar = "#" * min(40, int(levels[-1] * 400))
                print(f"\r  {levels[-1]:.4f} {bar:<40}", end="", flush=True)
    peak = max(levels or [0])
    print(f"\n  peak {peak:.4f}  {'OK: sound heard' if peak >= 0.002 else 'WARNING: silent, wrong device or muted?'}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cameras", type=int, default=5, help="camera indexes to try (default 0-4)")
    p.add_argument("--listen", type=float, default=0, help="seconds to show the microphone level")
    p.add_argument("--audio-device", type=int, default=None)
    p.add_argument("--picam", action="store_true", help="also test the Raspberry Pi camera module")
    a = p.parse_args()
    check_cameras(a.cameras)
    if a.picam:
        check_picam()
    check_microphones(a.listen, a.audio_device)
