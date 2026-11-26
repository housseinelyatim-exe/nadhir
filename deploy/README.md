# Deploying NADHIR: server + Raspberry Pi

```
 Raspberry Pi (on site)                       Server (AWS EC2, always on)
 camera + mic ─► box ─► LEDs/buzzer  ──HTTPS──►  Caddy ─► api.py ─► SQLite (nightly backup)
                                                              └──► Telegram alerts ─► phones
                                         browsers ──HTTPS──► dashboard
```

The Pi only reads the instruments. The server keeps the dashboard, the database and the alerts. If the Pi dies, the server still runs and sends a **SYSTEM OFFLINE** alert after 2 minutes.

## 1. Launch the server (AWS console)

1. **Billing first:** *Billing → Budgets → Create budget*, with a monthly cost budget of $5 and an email alert. You'll know if anything starts costing money.
2. **EC2 → Launch instance:**
   - Name `nadhir`. Image **Ubuntu Server 24.04 LTS**.
   - Instance type **t4g.micro** (ARM) or **t3.micro**. Either is enough, because the heavy vision work runs on the Pi.
   - Key pair: create one and download the `.pem` file. You need it to connect.
   - Network: allow **HTTPS** and **HTTP** from anywhere (HTTP is only used to get the certificate). **No SSH port**: you connect through AWS Session Manager (below).
   - Storage: 20 GB gp3.
   - Region: **eu-west-3 (Paris)** or **eu-south-1 (Milan)** is closest to Tunisia.
3. **Elastic IP:** *EC2 → Elastic IPs → Allocate → Associate* with the instance, so the address never changes.

Rough cost: about $7–10 per month (instance + disk + public IP), so the $100 credit lasts many months. Check the remaining credit under *Billing → Credits*.

## 1b. Connecting to the server (Session Manager, no open port)

Port 22 is closed. SSH goes through **AWS Session Manager**, authenticated by your AWS sign-in, so it works from any network and IP changes don't matter.

1. Server side (done once): the instance role `nadhir-server` has the AWS policy `AmazonSSMManagedInstanceCore`; Ubuntu's `amazon-ssm-agent` registers it.
2. Laptop (done once): install the AWS CLI and the [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html), then add to `~/.ssh/config`:
   ```
   Host nadhir-server
       HostName i-03d08d02bfbad826c
       User ubuntu
       IdentityFile ~/.ssh/nadhir-aws.pem
       IdentitiesOnly yes
       ProxyCommand aws ssm start-session --target %h --document-name AWS-StartSSHSession --parameters portNumber=%p --profile nadhir --region eu-north-1
   ```
3. Every few hours the AWS sign-in expires: `aws login --profile nadhir --region eu-north-1`.

Then `ssh nadhir-server`, `rsync … nadhir-server:…` and `scp` work as usual. Emergency only (Session Manager broken): temporarily allow your IP on port 22 in the security group, and remove it afterwards.

## 2. Domain name (needed for HTTPS)

Current setup: **`nadhir-app.tech`** (free with the GitHub Student Pack, managed at namify.get.tech → Manage domain → DNS). Three A records point to the Elastic IP:

| Host | Value | Serves |
|---|---|---|
| `@` | 16.192.100.31 | landing page `nadhir-app.tech` |
| `www` | 16.192.100.31 | landing page |
| `dashboard` | 16.192.100.31 | dashboard + box API `dashboard.nadhir-app.tech` |

Without a domain, `<ip-with-dashes>.sslip.io` works too (free hostname pointing to the IP); the old `16-192-100-31.sslip.io` addresses are kept as aliases so earlier boxes and links keep working.

## 3. Install on the server

```bash
ssh nadhir-server                    # section 1b; on a brand-new server before Session Manager works: ssh -i nadhir.pem ubuntu@<elastic-ip>
git clone https://github.com/housseinelyatim-exe/nadhir.git     # private repo: GitHub username + personal access token
cd nadhir
DOMAIN=dashboard.nadhir-app.tech DOMAIN_ALIASES=16-192-100-31.sslip.io \
  LANDING="nadhir-app.tech www.nadhir-app.tech www.16-192-100-31.sslip.io" \
  BACKUP_BUCKET=nadhir-backups-627511992193 bash deploy/server-setup.sh
```

It takes about 5 minutes. It installs the API, the built dashboard, Caddy (automatic HTTPS), a service that starts on boot and a nightly backup to `~/nadhir-backups`. Then:

```bash
cd ~/nadhir/dashboard/backend
.venv/bin/python api.py create-user admin       # you, the vendor: sees every customer
.venv/bin/python api.py telegram-setup && sudo systemctl restart nadhir-api
# then add your customers: see "Adding a customer" below
```

Open `https://dashboard.nadhir-app.tech` and sign in.

## Adding a customer

Every customer gets its own login, substations, boxes, thresholds and contacts on the same server, and never sees another customer's data.

```bash
cd ~/nadhir/dashboard/backend
.venv/bin/python api.py new-customer "ACME Plastics" --site "Ben Arous substation" --admin ali@acme.tn
```

It prints the administrator's **temporary password** and the **box token** for their first Raspberry Pi. Both are shown once, so give them to the customer privately. Then:

1. **Prepare the box**: on its Pi, run the installer with that token (step 4 below).
2. **Customer's first login** at `https://<your-domain>`: a setup screen asks for the substation name, the alarm thresholds of each gauge, the people to alert (with Telegram linking), and shows whether the box is connected. Until it's finished, the dashboard shows a "setup not finished" banner.
3. **Everything stays editable** afterwards in **Settings**. Admins can also connect more boxes there.

More:

Most of this is also on the dashboard's **Customers** page (vendor staff only): create customers, add substations, boxes and logins, reset passwords, see every box's health and software version, and switch automatic updates per substation.

| Need | Command |
|---|---|
| See all customers, sites, boxes, setup status | `api.py customers` |
| Another substation for a customer | `api.py add-site <customer id> "Sfax plant"` (prints its box token) |
| Another box for a site | `api.py add-box <site id> --name "Box 2"` (or the customer does it in Settings → Boxes) |
| Another login for a customer | `api.py create-user nour@acme.tn --customer <id> --role viewer` (viewer = can look, can't change) |
| Change a password | `api.py create-user <username>` |
| Test the alerts of a site | `api.py test-alert --site <site id>` |

## 4. Point the Pi at the server

On the Pi (in `~/nadhir`):

```bash
API_URL=https://dashboard.nadhir-app.tech NADHIR_DEVICE_TOKEN=<that customer's box token> bash box/pi/install.sh
```

Add `SOURCE=picam`, `GPIO=0` and so on as before. This installs only the sensor box, writes `box/pi/box.env`, and turns off the Pi's own dashboard. Check it with `journalctl -u nadhir-box -f`: readings should be stored, and the dashboard shows them.

**Test the failure case:** unplug the Pi. Within about 2 minutes contact 1 gets a SYSTEM OFFLINE message on Telegram. Plug it back in, and "back online" follows.

## Box software updates

Boxes update themselves from this server: after you deploy new box code (`box/`, `vision/src/nadhir_reader.py`, `alarm-listener/live_alarm.py`, `dashboard/backend/rules.py`), every box with automatic updates installs it within a minute, after checking it, and rolls back on its own if it keeps failing. Turn updates off per substation on the Customers page to hold a site at its current version. Get a Telegram message about boxes needing attention with `api.py vendor-telegram`.

## Everyday

### Deploy new code (from the laptop, repo root)

The server has no Git copy: the code is copied from your laptop, then the setup is re-run (safe to repeat; the database, secrets and Telegram setup are kept).

```bash
ssh nadhir-server 'bash ~/nadhir/deploy/backup.sh before-deploy'          # optional safety copy
rsync -az --exclude .git --exclude node_modules --exclude .venv --exclude dist --exclude .vite \
  --exclude '*.db*' --exclude .device_token --exclude .secret_key --exclude .telegram_token --exclude box/pi/box.env \
  --exclude vision/models --exclude vision/notebooks --exclude '*.wav' --exclude __pycache__ --exclude .impeccable \
  --exclude box/alarm_refs --exclude 'box/.update*' ./ nadhir-server:nadhir/
ssh nadhir-server 'cd nadhir && DOMAIN=dashboard.nadhir-app.tech DOMAIN_ALIASES=16-192-100-31.sslip.io \
  LANDING="nadhir-app.tech www.nadhir-app.tech www.16-192-100-31.sslip.io" \
  BACKUP_BUCKET=nadhir-backups-627511992193 bash deploy/server-setup.sh'
```

Always pass the **same variables**: leaving out `BACKUP_BUCKET` turns the S3 copies off, leaving out `LANDING` removes the landing page. New box code reaches every box within a minute.

| What | Command (on the server) |
|---|---|
| API / alert log | `journalctl -u nadhir-api -f` |
| Backups | `ls ~/nadhir-backups` (one file per night, 14 kept on the server) · S3 copies: `aws s3 ls s3://nadhir-backups-627511992193/nadhir/` (from your laptop, kept 90 days) |
| Backup now | `bash ~/nadhir/deploy/backup.sh before-change` (also uploads to S3) |
| Restore a backup | `sudo systemctl stop nadhir-api && cp ~/nadhir-backups/nadhir-2026-11-25.db ~/nadhir/dashboard/backend/nadhir.db && sudo systemctl start nadhir-api` |

**Off-server copies.** Every backup is also uploaded to the private S3 bucket `nadhir-backups-627511992193` (encrypted, public access blocked, deleted after 90 days). The server uses the IAM role `nadhir-server`, which may **only upload** to `nadhir/`: it can't list, read or delete, so a break-in on the server can't destroy the backups, and no AWS keys sit on the server. Deploy with `BACKUP_BUCKET=nadhir-backups-627511992193` to keep this on.

**Restore from S3** (server lost): on your laptop `aws s3 cp s3://nadhir-backups-627511992193/nadhir/<file>.db nadhir.db --profile nadhir`, copy it to the new server as `~/nadhir/dashboard/backend/nadhir.db`, run the setup, then `api.py telegram-setup` again (the bot token and session key are not in the database; everyone simply signs in again).

## Limits

- If the site's internet goes down, the server raises SYSTEM OFFLINE (correct: nobody can be told otherwise). The box keeps its readings and sends them when the link returns, but **alerts during the cut only reach people through the box's LEDs and buzzer**. A GSM modem on the box would close this gap.
- The API uses Flask's built-in server behind Caddy, with SQLite. Fine for tens of customers; a larger deployment needs a production WSGI server (and the Telegram notifier in its own process) and probably PostgreSQL.
- Alerts go through Telegram only; SMS and voice calls are not built yet.
