"""Record an alarm fingerprint, listen on a microphone and send an SMS."""

import argparse
import os
from pathlib import Path
import queue
import sys
import threading
import time

import numpy as np
import requests
import sounddevice as sd
import soundfile as sf
from scipy.signal import stft

RATE = 44100
WINDOW = 2048
HOP = 512
REFERENCE = Path(__file__).with_name("alarm_reference.wav")


def peaks(audio):
    _, _, spectrum = stft(audio, RATE, nperseg=WINDOW, noverlap=WINDOW-HOP,
                           boundary=None, padded=False)
    magnitude = np.abs(spectrum)
    result = (magnitude[1:-1] > magnitude[:-2]) & (magnitude[1:-1] > magnitude[2:])
    result &= magnitude[1:-1] > magnitude.max(axis=0, keepdims=True) * 0.18
    return result


def match(reference, audio):
    query = peaks(audio)
    width = reference.shape[1]
    if query.shape[1] < width:
        return 0.0
    total = int(reference.sum())
    if total == 0:
        return 0.0
    return max(np.count_nonzero(reference & query[:, i:i+width]) / total
               for i in range(query.shape[1] - width + 1))


def load_reference(path):
    audio, rate = sf.read(path, dtype="float32", always_2d=True)
    if rate != RATE or len(audio) < RATE:
        raise ValueError("Reference must be at least one second and sampled at 44100 Hz.")
    audio = audio.mean(axis=1)
    if np.sqrt(np.mean(audio ** 2)) < 0.002:
        raise ValueError("Reference is too quiet. Record it again while the alarm is sounding.")
    # Select the loudest two-second section from a longer recording.
    if len(audio) > 2 * RATE:
        length = 2 * RATE
        starts = range(0, len(audio) - length + 1, RATE // 4)
        start = max(starts, key=lambda i: np.mean((audio[i:i + length] - audio[i:i + length].mean()) ** 2))
        audio = audio[start:start + length]
        print(f"Using reference section {start / RATE:.2f}–{(start + length) / RATE:.2f}s.", flush=True)
    return peaks(audio), len(audio)


def send_sms():
    names = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER", "ALERT_TO_NUMBER")
    values = [os.environ.get(name, "").strip() for name in names]
    missing = [name for name, value in zip(names, values) if not value]
    if missing:
        raise ValueError("Set these environment variables first: " + ", ".join(missing))
    account, token, sender, recipient = values
    if not account.startswith("AC") or not sender.startswith("+") or not recipient.startswith("+"):
        raise ValueError("Use a valid Twilio account SID and phone numbers in international format.")
    response = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages.json",
        auth=(account, token),
        data={"From": sender, "To": recipient, "Body": "Alarm detected by the laptop microphone."},
        timeout=15,
    )
    if not response.ok:
        raise RuntimeError(f"SMS service rejected the request (HTTP {response.status_code}).")
    print("SMS accepted by Twilio. Check the recipient phone for delivery.", flush=True)


def telegram_request(method, data=None):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or ":" not in token:
        raise ValueError("Set TELEGRAM_BOT_TOKEN to your Telegram bot token.")
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/{method}",
            json=data or {},
            timeout=15,
        )
    except requests.RequestException:
        raise RuntimeError("Could not reach Telegram. Check your internet connection.") from None
    try:
        result = response.json()
    except ValueError:
        raise RuntimeError(f"Telegram returned an invalid response (HTTP {response.status_code}).") from None
    if not response.ok or not result.get("ok"):
        raise RuntimeError(f"Telegram request failed (HTTP {response.status_code}). Check your token and chat ID.")
    return result["result"]


def telegram_chats():
    updates = telegram_request("getUpdates", {"allowed_updates": ["message"], "limit": 100})
    chats = {}
    for update in updates:
        chat = update.get("message", {}).get("chat", {})
        if chat.get("id") is not None:
            chats[chat["id"]] = chat.get("title") or chat.get("first_name") or "Chat"
    if not chats:
        print("No messages found. Open your bot in Telegram, press Start, and send it a message.")
    for chat_id, name in chats.items():
        print(f"{name}: {chat_id}")


def send_telegram():
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not chat_id:
        raise ValueError("Set TELEGRAM_CHAT_ID to the recipient chat ID.")
    telegram_request("sendMessage", {"chat_id": chat_id, "text": "Alarm detected by the laptop microphone."})
    print("Telegram accepted the message. Check the recipient chat.", flush=True)


def record_reference(path, device, duration):
    print(f"Play the alarm continuously. Recording {duration:g} seconds starts in 3 seconds...", flush=True)
    time.sleep(3)
    audio = sd.rec(int(duration * RATE), samplerate=RATE, channels=1, dtype="float32", device=device)
    sd.wait()
    if np.sqrt(np.mean(audio ** 2)) < 0.002:
        raise ValueError("Recording is too quiet. Check your microphone and try again.")
    sf.write(path, audio, RATE, subtype="PCM_16")
    print(f"Reference saved to {path}", flush=True)


def listen(path, device, threshold, cooldown, dry_run, notification="telegram"):
    reference, samples_needed = load_reference(path)
    if not dry_run:
        # Validate configuration before starting the microphone.
        required = (("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if notification == "telegram" else
                    ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER", "ALERT_TO_NUMBER"))
        missing = [name for name in required if not os.environ.get(name, "").strip()]
        if missing:
            raise ValueError("Set these environment variables first: " + ", ".join(missing))

    chunks = queue.Queue(maxsize=40)
    notices = queue.Queue(maxsize=1)
    block = RATE // 4
    dropped = threading.Event()

    def callback(indata, frames, timing, status):
        if status:
            dropped.set()
        try:
            chunks.put_nowait(indata[:, 0].copy())
        except queue.Full:
            dropped.set()

    def notifier():
        while True:
            notices.get()
            try:
                if dry_run:
                    print("TEST ALERT: alarm detected (notifications disabled).", flush=True)
                elif notification == "telegram":
                    send_telegram()
                else:
                    send_sms()
            except (requests.RequestException, RuntimeError, ValueError) as error:
                print(f"Notification failed: {error}. Check settings and connection.", flush=True)
            finally:
                notices.task_done()

    threading.Thread(target=notifier, daemon=True).start()
    history = np.empty(0, dtype=np.float32)
    last_alert = -float("inf")
    print(f"Listening. Match threshold {threshold:.2f}. Press Ctrl+C to stop.", flush=True)
    with sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                        blocksize=block, device=device, callback=callback):
        while True:
            history = np.concatenate((history, chunks.get()))[-samples_needed:]
            if dropped.is_set():
                print("Audio data was dropped. Detection may be incomplete.", flush=True)
                dropped.clear()
            if len(history) < samples_needed:
                continue
            level = np.sqrt(np.mean(history ** 2))
            current = match(reference, history) if level >= 0.002 else 0.0
            print(f"Match {current:.3f}  audio level {level:.4f}", flush=True)
            if current >= threshold and time.monotonic() - last_alert >= cooldown:
                try:
                    notices.put_nowait(True)
                    last_alert = time.monotonic()
                except queue.Full:
                    print("Previous notification is still pending.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("devices", "record", "listen", "test-sms", "telegram-chats", "test-telegram"))
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--device", type=int, default=None)
    parser.add_argument("--threshold", type=float, default=0.23)
    parser.add_argument("--cooldown", type=float, default=60)
    parser.add_argument("--duration", type=float, default=10, help="Reference recording duration in seconds")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--notification", choices=("sms", "telegram"), default="telegram")
    args = parser.parse_args()
    if not 0 < args.threshold <= 1 or args.cooldown < 0 or args.duration < 2:
        parser.error("Threshold must be in (0, 1] and cooldown must be nonnegative.")
    try:
        if args.action == "devices":
            print(sd.query_devices())
        elif args.action == "record":
            record_reference(args.reference, args.device, args.duration)
        elif args.action == "test-sms":
            send_sms()
        elif args.action == "telegram-chats":
            telegram_chats()
        elif args.action == "test-telegram":
            send_telegram()
        else:
            listen(args.reference, args.device, args.threshold, args.cooldown, args.dry_run, args.notification)
    except KeyboardInterrupt:
        print("\nStopped.")
    except (ValueError, OSError, RuntimeError, requests.RequestException) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
