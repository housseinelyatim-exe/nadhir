# Alerts on Telegram (stand-in for SMS)

The design sends alerts by **SMS**, then escalates if nobody answers. Until an SMS provider is set up, NADHIR uses a **Telegram bot** with the same rules, contacts and replies. Moving to SMS later only replaces how messages are sent. Contacts keep their phone numbers for that.

```
Raspberry Pi (box) ──readings + alerts──► dashboard API ──► Telegram bot ──► contacts' phones
                                                │  ▲                          │
                                                │  └──── replies (buttons) ───┘
                                                └──► dashboard: recipients, replies, response time
```

The **API** sends the alerts, not the Pi. That is how a silent Pi can still be reported (see *Where to run the API*).

## What happens

This follows the design's alert flowchart (Phase 3): who receives what, and when.

| Situation | Who gets a message | What they do |
|---|---|---|
| **WATCH** (slow drift, limit not reached) | The **electrician** only (order 1). No escalation. At night (22:00–06:00, Tunis time) it arrives **silently**: nobody is woken up | Check the trend and time to limit, plan a daytime visit |
| **INTERVENE NOW** (limit reached, or 2 signals agree) | The **guard(s)** and the **electrician**, at the same time | See below |
| Guard | *"Alarm at the substation. Do NOT enter the room. Check from the outside."* | **2** = smoke, smell or noise: clear the area, call Civil Protection (**198**). **1** = nothing visible from outside. The reply is added to the alert and sent to everyone notified |
| Electrician | The value, trend and time to limit for each dial, the lamps and siren, and a link to the live dials | **1** = acknowledge (stops escalation), then decide: **COMING** (on site, lockout + PPE), **WATCH** (keep watching remotely), **FALSE ALARM** (helps recalibrate) |
| Not acknowledged within 5 min (`escalation_delay_s`) | An **urgent second message** to the electrician (the design's voice call; Telegram can't call), then the **maintenance manager** (order 2), then the **plant manager** (order 3), 5 min apart | The first to acknowledge takes over |
| **SYSTEM OFFLINE**: no reading from the box for 2 min (`offline_alert_s`) | Same as INTERVENE NOW. "Back online" when readings resume | Check the box |

Answers work with the buttons under each message, or by typing them as with an SMS reply: `1`, `2`, `COMING` / `J'ARRIVE`, `WATCH` / `SURVEILLER`, `FALSE ALARM` / `FAUSSE ALERTE`.

**Languages.** Each contact has an alert language (French by default, or English), set in their contact form. Messages, buttons, safety instructions and "who answered" notices are sent in that person's language, so a French-speaking guard and an English-speaking manager can share one alert. Replies are stored the same way whatever the language, so the dashboard statistics don't change. The French texts are in `dashboard/backend/messages.py`: have them checked before a customer goes live.

Everything is stored. **Recipients** shows who was alerted and when (the second attempt and each escalation show as new rows), and **Responses** shows the acknowledgment, the decision and the guard's answer. The dashboard timeline, *first response* time and Morning Review (false alarms) use this data. Record the outcome the next morning.

Only chats linked to a contact can answer. A button pressed from another chat is refused.

## Setup (once, about 10 minutes)

All commands run in `dashboard/backend` on the machine that runs the API (on Windows use `.venv\Scripts\python` instead of `.venv/bin/python`).

**1. Create the bot.** In Telegram open [@BotFather](https://t.me/BotFather), send `/newbot`, and pick a name and a username ending in `bot`. Copy the token it gives you.

**2. Save the token** (hidden input, checked with Telegram, stored in `.telegram_token`, which is gitignored):

```bash
.venv/bin/python api.py telegram-setup
```

You can set `TELEGRAM_BOT_TOKEN` in the environment instead. Keep the token private: anyone who has it can send messages as the bot.

**3. Restart the API.** The log shows `[telegram] connected as @your_bot`.

**4. Add the contacts in the dashboard:** go to **Settings → Escalation contacts → + Add contact** and enter the name, role, phone (international format, kept for SMS later) and order (1 = alerted first; leave it empty for a guard). You can edit, reorder or delete contacts there at any time. Changes apply to the next alert, with no restart.

**5. Link each contact to Telegram:** press **Link Telegram** next to the contact and send them the link it shows (WhatsApp, email…). They open it on their phone and press **Start**. The bot confirms "✅ Linked" and the dashboard shows **✓ Telegram linked**. A link works once, for 30 minutes. **Relink** moves a contact to a new phone, and **Unlink** stops their alerts.

Contacts belong to one substation: a customer with several sites keeps a separate chain for each. A person who covers two sites (e.g. a plant manager) is added in both and links the same phone twice. A customer's administrator sets this up on the first-login setup screen.

**6. Test it:**

```bash
.venv/bin/python api.py customers                                        # find the site id
.venv/bin/python api.py test-alert --site <site id>                        # WATCH: contact 1 only
.venv/bin/python api.py test-alert --site <site id> --level INTERVENE_NOW  # contact 1 + guards
```

Within about 10 s contact 1 gets the message. Press **On my way**. The message now shows "✓ You replied", and the alert's detail page in the dashboard lists the recipient and the reply. To watch escalation quickly, run `sqlite3 nadhir.db "UPDATE settings SET value='60' WHERE key='escalation_delay_s'"`, create a test alert and don't answer it. Set the value back to `300` afterwards.

## Settings

Per substation, in **Settings → Substation and alert timing** (or on the setup screen): how long before escalating (default 5 min), how long the box may stay silent before a SYSTEM OFFLINE alert (default 2 min), and the time zone used for night-time quiet hours.

## Where to run the API

The Raspberry Pi reads the instruments and posts to the API. The API sends the alerts and must reach `api.telegram.org`, so it needs internet access.

- **API on the Pi** (the default from `box/pi/install.sh`) works for alerts from readings. But if the Pi loses power, crashes or loses its network, **no one is told**, because the machine that should send the SYSTEM OFFLINE alert is the one that is down.
- **API on a separate always-on machine** (a server or a cloud VM), with the Pi as the sensor box only (`deploy/README.md`): a dead Pi or a cut network produces a SYSTEM OFFLINE alert after 2 minutes. **Use this for a deployment.**

## Limits

- Telegram needs internet at the API and on the phones. SMS would not, which is why the design specifies it.
- Telegram is free but offers no delivery guarantee. The dashboard records when a message was *sent*, not when it was read.
- Run only **one** API per bot token. Two programs reading the same bot's updates conflict. The alarm listener's `listen` command only sends messages, so it can share the bot.
- The simulator writes its own made-up recipients, so its alerts are **not** sent on Telegram. Use `api.py test-alert` to try the bot.
- Alerts older than 12 hours are never sent. This happens, for example, if the contacts were linked long after the alert was raised.
