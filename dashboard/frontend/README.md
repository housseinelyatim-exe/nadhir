# NADHIR dashboard (web page)

React + Vite. It talks only to the Flask API (`/api/...`, same origin, session cookie). Logins and customers: see [`../README.md`](../README.md).

Live at **https://dashboard.nadhir-app.tech**. The server builds it (`npm run build` in `deploy/server-setup.sh`) and the API serves it behind Caddy (HTTPS).

## Pages (`src/pages/`)

| File | Page |
|---|---|
| `Overview.jsx` | Live state, dial cards, lamps, siren, last alert |
| `Instrument.jsx` | One instrument: history chart, quality, thresholds |
| `Alerts.jsx` | Alert log and alert detail: snapshot, timeline of who was told and who answered, **outcome** |
| `Summaries.jsx` | Morning review (last 24 h, outcomes) and the Settings layout |
| `SiteConfig.jsx` | Settings: thresholds, substation and alert timing, boxes with health, branding |
| `Contacts.jsx` | Escalation contacts: order, role, phone, language, Telegram link |
| `AlarmSounds.jsx` | The site's alarm sounds: upload (converted to WAV in the browser), record from the box |
| `Setup.jsx` | First-login setup for a new customer (4 steps) |
| `Report.jsx` | Monthly report, *Download PDF* through the browser's print |
| `Vendor.jsx` | Customers page, vendor staff only |

Other files: `App.jsx` (login, current user, substation, setup gating, branding colour, navigation), `Sidebar.jsx` (pages, substation picker, language), `Login.jsx`, `api.js` (requests; adds the `X-Site` header for the chosen substation), `ui.jsx` (formatting, dial ranges, shared components), `HistoryChart.jsx`, `styles.css` (`--accent` = customer colour; print styles for the report). `LivePages.jsx` and `InstrumentDetail.jsx` are old and unused.

## Languages

English and French. Write texts in English inside `t('…')` (from `src/i18n.js`), with `{name}` placeholders for values, and add the French in `src/i18n/fr.json`. Trigger and health texts coming from the server are translated in `src/triggers.js`. `python3 tests/check_translations.py` (repo root) lists any text missing a French version.

## Static pages (`public/`)

- `bench.html`: the test bench (three gauges, scenarios, siren), see [`../../RASPBERRY_PI.md`](../../RASPBERRY_PI.md#the-test-bench).
- `sounds/site-alarm.mp3`: the recorded site alarm used by the bench.
