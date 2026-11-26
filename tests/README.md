# Tests

```bash
bash tests/run_all.sh          # everything (about 5 s); exit code 1 if anything fails
```

Each test file uses its own throwaway database (`_env.py`), never `dashboard/backend/nadhir.db`. Telegram is replaced by a fake bot, so no message is sent. Only the Python standard library and the backend requirements (Flask, requests) are needed. GitHub Actions runs the same script on every push (`.github/workflows/tests.yml`).

| File | What it proves |
|---|---|
| `test_isolation.py` | Customers never see or change each other's data (even with a forged `X-Site`); box tokens and viewers are limited; vendor routes are vendor-only; thresholds are per site; an old single-site database migrates without losing data |
| `test_alert_flow.py` | The Phase 3 flowchart: WATCH → electrician only; INTERVENE NOW → guard + electrician; guard's reply shared but escalation continues; acknowledge then decide; full chain electrician → 2nd attempt → maintenance → plant; typed replies in French/English; other sites never contacted; forged buttons refused; late alerts marked; offline alert once + back online; one-time link works once |
| `test_features.py` | Outcomes; monthly report counts outages; alarm sounds (format checks, box download, record from the box); branding (SVG refused, not shared between customers); languages; box health problems + vendor told once and "OK again"; vendor API; over-the-air update offers; resent reading stored once; decision rules |
| `test_outbox.py` | The box's queue against the real API: nothing lost during a cut, delivered in order without duplicates, malformed messages dropped, refused token keeps messages, ceiling keeps alerts |
| `check_translations.py` | Every dashboard text has a French translation with the same `{placeholders}` |

Not covered (needs hardware): vision on real gauges, microphone detection, Raspberry Pi GPIO/camera, real Telegram delivery, OTA install on a Pi (tested manually on 2026-11-25).
