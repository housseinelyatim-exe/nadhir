# Alarm Listener

A microphone listens for an acoustic fingerprint of an alarm and reports when the sound matches. Detection depends on the alarm, microphone placement and background noise.

> **In the product, the box uses this module** (`box/nadhir_box.py` imports the matcher, with every alarm sound of the site from the dashboard) and the **server** sends the alerts. The standalone listener and its Telegram script below are the original prototype, useful to test a microphone or a reference on its own.

## Windows setup

Install Python 3.11 or newer, open a PowerShell terminal in this folder, and run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Record your own alarm reference. Play the alarm near the microphone throughout the recording.

```powershell
.\.venv\Scripts\python.exe live_alarm.py record
```

Try the detector without sending notifications:

```powershell
.\.venv\Scripts\python.exe live_alarm.py listen --dry-run
```

## Telegram alerts

Create a bot using [BotFather](https://t.me/BotFather). Open the new bot, press Start and send it a message. Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start_telegram_alarm.ps1
```

Copy the bot token when asked and press Enter. Select the chat ID printed by the script. It sends a test message and then listens until Ctrl+C is pressed. Keep the token private. Telegram notifications require an internet connection.

The listener defaults to a match threshold of 0.23. Test it with your alarm and background sounds and adjust with the `--threshold` option when running `live_alarm.py listen`. The score is a similarity measure, not a probability. The system has not been validated for factory safety use.
