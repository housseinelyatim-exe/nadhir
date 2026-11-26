#!/usr/bin/env bash
# NADHIR dashboard server (API + database + Telegram alerts) on Ubuntu 22.04/24.04, e.g. AWS EC2.
# The Raspberry Pi only reads the instruments and posts to this server.
#
#   DOMAIN=nadhir-demo.duckdns.org EMAIL=you@example.com bash deploy/server-setup.sh
#
# The landing page (website/) is served at LANDING (default www.$DOMAIN). Until it holds the final
# content it asks search engines not to index it; set LANDING_PUBLIC=1 to allow indexing.
# DOMAIN_ALIASES and LANDING may list several names (space-separated), e.g. to keep an old address
# working while boxes move to a new domain:
#   DOMAIN=dashboard.nadhir-app.tech DOMAIN_ALIASES=16-192-100-31.sslip.io \
#   LANDING="nadhir-app.tech www.nadhir-app.tech www.16-192-100-31.sslip.io" bash deploy/server-setup.sh
#
# Installs Flask + the built dashboard, Caddy (automatic HTTPS from Let's Encrypt),
# a service that starts on boot and a nightly database backup. Run it again after a git pull to update.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOMAIN="${DOMAIN:?set DOMAIN to the domain name of this server, e.g. DOMAIN=nadhir-demo.duckdns.org}"
EMAIL="${EMAIL:-}"
DOMAIN_ALIASES="${DOMAIN_ALIASES:-}"
LANDING="${LANDING:-www.$DOMAIN}"
DASHBOARD_HOSTS="$(echo $DOMAIN $DOMAIN_ALIASES | sed 's/ \+/, /g')"   # Caddy wants "a, b"
LANDING_HOSTS="$(echo $LANDING | sed 's/ \+/, /g')"
LANDING_PUBLIC="${LANDING_PUBLIC:-0}"
BACKUP_BUCKET="${BACKUP_BUCKET:-}"          # S3 bucket for off-server backups (the server's IAM role uploads)
USER_NAME="$(id -un)"
BACKUP_DIR="$HOME/nadhir-backups"

echo "== System packages"
sudo apt-get update
sudo apt-get install -y python3-venv sqlite3 git curl debian-keyring debian-archive-keyring apt-transport-https

if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  sudo apt-get update && sudo apt-get install -y caddy
fi

# 1 GB servers (t3.micro / t4g.micro) need swap to build the dashboard
if [ "$(free -m | awk '/Mem:/ {print $2}')" -lt 1800 ] && [ ! -f /swapfile ]; then
  echo "== Adding 2 GB swap"
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 18 ]; then
  echo "== Node.js 20 (build only)"
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

echo "== Dashboard API (dashboard/backend/.venv)"
cd "$ROOT/dashboard/backend"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "== Dashboard web page (built once, served by the API)"
cd "$ROOT/dashboard/frontend"
npm install --no-audit --no-fund
VITE_DATA_SOURCE="Live" npm run build

echo "== Service nadhir-api (starts on boot, only reachable through Caddy)"
sudo tee /etc/systemd/system/nadhir-api.service >/dev/null <<UNIT
[Unit]
Description=NADHIR dashboard API + Telegram alerts
After=network-online.target
Wants=network-online.target

[Service]
User=$USER_NAME
WorkingDirectory=$ROOT/dashboard/backend
Environment=PYTHONUNBUFFERED=1
Environment=API_HOST=127.0.0.1
Environment=NADHIR_HTTPS=1
Environment=NADHIR_BEHIND_PROXY=1
Environment=NADHIR_PUBLIC_URL=https://$DOMAIN
ExecStart=$ROOT/dashboard/backend/.venv/bin/python api.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

echo "== Landing page (website/) → /var/www/nadhir, served at $LANDING"
sudo mkdir -p /var/www/nadhir
sudo rsync -a --delete --exclude README.md "$ROOT/website/" /var/www/nadhir/
sudo chmod -R a+rX /var/www/nadhir
ROBOTS=""
[ "$LANDING_PUBLIC" = "1" ] || ROBOTS='header X-Robots-Tag "noindex, nofollow"'

echo "== HTTPS with Caddy for $DASHBOARD_HOSTS and $LANDING_HOSTS"
sudo tee /etc/caddy/Caddyfile >/dev/null <<CADDY
{
	${EMAIL:+email $EMAIL}
}
$DASHBOARD_HOSTS {
	encode gzip
	reverse_proxy 127.0.0.1:8080
	header Strict-Transport-Security "max-age=31536000"
}
$LANDING_HOSTS {
	encode gzip
	root * /var/www/nadhir
	file_server
	header Strict-Transport-Security "max-age=31536000"
	$ROBOTS
}
CADDY

echo "== Nightly database backup (03:00 UTC, 14 days kept in $BACKUP_DIR${BACKUP_BUCKET:+, copied to s3://$BACKUP_BUCKET})"
mkdir -p "$BACKUP_DIR"
if [ -n "$BACKUP_BUCKET" ] && ! command -v aws >/dev/null; then
  echo "== AWS CLI (uploads backups to S3)"
  sudo apt-get install -y unzip
  arch="$(uname -m)"; tmp="$(mktemp -d)"
  curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-$arch.zip" -o "$tmp/awscli.zip"
  unzip -q "$tmp/awscli.zip" -d "$tmp" && sudo "$tmp/aws/install" --update && rm -rf "$tmp"
fi
sudo tee /etc/systemd/system/nadhir-backup.service >/dev/null <<UNIT
[Unit]
Description=NADHIR database backup

[Service]
Type=oneshot
User=$USER_NAME
Environment=BACKUP_DIR=$BACKUP_DIR
Environment=BACKUP_BUCKET=$BACKUP_BUCKET
ExecStart=$ROOT/deploy/backup.sh nightly
UNIT
sudo tee /etc/systemd/system/nadhir-backup.timer >/dev/null <<UNIT
[Unit]
Description=NADHIR nightly database backup

[Timer]
OnCalendar=*-*-* 03:00:00 UTC
Persistent=true

[Install]
WantedBy=timers.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable --now nadhir-api.service nadhir-backup.timer
sudo systemctl restart nadhir-api.service
sudo systemctl reload-or-restart caddy
sleep 3                                       # the API creates .device_token on first start

cat <<DONE

Done. Dashboard: https://$DOMAIN   Landing page: https://${LANDING%% *}
(the HTTPS certificates can take a minute the first time)

Next, in $ROOT/dashboard/backend:
  1. Login:            .venv/bin/python api.py create-user admin
  2. Telegram alerts:  .venv/bin/python api.py telegram-setup && sudo systemctl restart nadhir-api
                       then dashboard → Settings → Escalation contacts, and api.py test-alert (see $ROOT/ALERTS.md)
  3. Pi:               API_URL=https://$DOMAIN NADHIR_DEVICE_TOKEN=$(cat "$ROOT/dashboard/backend/.device_token" 2>/dev/null || echo '<see .device_token>') bash box/pi/install.sh
                       (keep that token private: it lets a device write readings)
Logs: journalctl -u nadhir-api -f      Backups: ls $BACKUP_DIR${BACKUP_BUCKET:+ and s3://$BACKUP_BUCKET/nadhir/}
DONE
