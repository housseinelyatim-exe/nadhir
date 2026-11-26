# Alarm Listener

Recognises a substation's alarm sound by its acoustic fingerprint. **The box uses this module** (`box/nadhir_box.py` imports the matcher from `live_alarm.py`) and the **server** sends the alerts.

## How it works

- A reference recording of the alarm is turned into a fingerprint: the strongest peaks of its spectrogram.
- The microphone is listened to continuously; each few seconds of sound are compared with every reference of the site. The score is a similarity, not a probability.
- A score above **0.23** (`--siren-threshold`) counts as the alarm; it stays "detected" for **10 s** (`--siren-hold`) so a pulsing alarm doesn't flicker.
- A site can have **several alarm sounds** (several units, a horn and a bell…), managed in the dashboard (**Settings → Alarm sounds**): upload a recording, or **Record from the box**, which records 10 s with the box's own microphone (the most accurate reference). The box downloads them into `box/alarm_refs/`.

## Results and limits

- The recorded site alarm is detected about **2 s** after it starts, through a small speaker with room noise; a different synthetic siren stays "quiet".
- It only recognises the sounds it was given: the same alarm model pitched 3 % differently was missed. **Record each site's own alarm.**
- Detection depends on microphone placement and background noise. If it gives false alarms, record a cleaner reference or raise the threshold (e.g. 0.3).
- Not validated for factory safety use.

`start_telegram_alarm.ps1` and the `listen` command are the original stand-alone prototype (before the box and server existed) and are not used by the product.
