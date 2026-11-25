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

| Event | Telegram |
|---|---|
| New **WATCH** alert | Sent to contact **1** of the escalation chain |
| New **INTERVENE NOW** alert | Sent to contact **1** and to **every guard** at the same time |
| No answer from the chain after `escalation_delay_s` (default 300 s) | Sent to the **next** contact ("Escalated to you: no answer from Ali after 5 min") |
| Someone in the chain answers | Escalation stops. The others are told who answered |
| A guard answers `1` / `2` | Recorded and passed on to the others. Escalation **continues** (a guard can't fix the transformer) |
| No reading from the box for `offline_alert_s` (default 120 s) | A **SYSTEM OFFLINE** alert, escalated the same way. "Back online" when readings come back |

Replies (buttons under each message, or type them as in an SMS reply):

| Role | Replies |
|---|---|
| Electrician, maintenance manager, plant manager | `COMING` (on my way) · `WATCH` (keep watching) · `FALSE ALARM` |
| Guard | `1` (problem visible on site) · `2` (all looks normal) |

Every message sent goes in the alert's **Recipients** and every reply goes in **Responses**. The dashboard timeline, *first response* time and Morning Review (false alarms) therefore use real data.

Only chats registered as contacts can answer. A button pressed from another chat is refused.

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

The same can be done from the server's command line (`api.py add-contact`, `contacts`, `link-telegram`, `remove-contact`), for example to script a setup.

**6. Test it:**

```bash
.venv/bin/python api.py test-alert                       # WATCH: contact 1 only
.venv/bin/python api.py test-alert --level INTERVENE_NOW # contact 1 + guards
```

Within about 10 s contact 1 gets the message. Press **On my way**. The message now shows "✓ You replied", and the alert's detail page in the dashboard lists the recipient and the reply. To watch escalation quickly, run `sqlite3 nadhir.db "UPDATE settings SET value='60' WHERE key='escalation_delay_s'"`, create a test alert and don't answer it. Set the value back to `300` afterwards.

## Settings

| Setting (`settings` table) | Default | Meaning |
|---|---|---|
| `escalation_delay_s` | 300 | Wait before notifying the next contact |
| `offline_alert_s` | 120 | Silence from the box before a SYSTEM OFFLINE alert |

Change one with `sqlite3 nadhir.db "UPDATE settings SET value='180' WHERE key='escalation_delay_s'"`. No restart is needed.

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
