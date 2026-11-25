#!/usr/bin/env bash
# NADHIR on a Raspberry Pi 4 (Raspberry Pi OS 64-bit, Bookworm or newer).
# Installs everything, builds the dashboard and starts it on boot.
#
#   bash box/pi/install.sh                    # USB webcam (camera 0)
#   SOURCE=picam bash box/pi/install.sh       # Raspberry Pi camera module
#   GPIO=0 AUDIO=0 bash box/pi/install.sh     # no LEDs/buzzer, no microphone
#
# Sensor box only (dashboard + alerts on a server, see deploy/server-setup.sh):
#   API_URL=https://nadhir-demo.duckdns.org NADHIR_DEVICE_TOKEN=<server .device_token> bash box/pi/install.sh
#
# Run it again after a git pull to update.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SOURCE="${SOURCE:-0}"
INTERVAL="${INTERVAL:-10}"
GPIO="${GPIO:-1}"
AUDIO="${AUDIO:-1}"
USER_NAME="$(id -un)"
API_URL="${API_URL:-}"                      # set = sensor box only, the dashboard runs on that server
if [ -n "$API_URL" ] && [ -z "${NADHIR_DEVICE_TOKEN:-}" ]; then
  echo "Set NADHIR_DEVICE_TOKEN to the contents of dashboard/backend/.device_token on the server." >&2
  exit 1
fi

if [ "$(uname -m)" != "aarch64" ]; then
  echo "This needs the 64-bit Raspberry Pi OS (uname -m says $(uname -m)). PyTorch has no 32-bit build." >&2
  exit 1
fi

echo "== System packages"
sudo apt-get update
sudo apt-get install -y python3-venv python3-dev python3-picamera2 python3-gpiozero python3-lgpio \
  libportaudio2 libgl1 nodejs npm git

echo "== Vision + box environment (vision/.venv)"
cd "$ROOT/vision"
# --system-site-packages: picamera2 and gpiozero come from apt, not pip
[ -d .venv ] || python3 -m venv --system-site-packages .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.txt -r ../alarm-listener/requirements.txt

if [ -z "$API_URL" ]; then
echo "== Dashboard API (dashboard/backend/.venv)"
cd "$ROOT/dashboard/backend"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

echo "== Dashboard web page (built once, then served by the API)"
cd "$ROOT/dashboard/frontend"
npm install --no-audit --no-fund
VITE_DATA_SOURCE="Live" npm run build
fi

echo "== Services (start on boot)"
BOX_ARGS="--source $SOURCE --interval $INTERVAL --snapshot $ROOT/box/snapshot.jpg"
[ "$GPIO" = "1" ] && BOX_ARGS="$BOX_ARGS --gpio"
[ "$AUDIO" = "1" ] || BOX_ARGS="$BOX_ARGS --no-audio"
GROUPS_LINE="SupplementaryGroups=video audio gpio"

if [ -n "$API_URL" ]; then
  echo "== Sensor box only: readings go to $API_URL"
  umask 077
  printf 'API_URL=%s\nNADHIR_DEVICE_TOKEN=%s\n' "$API_URL" "$NADHIR_DEVICE_TOKEN" > "$ROOT/box/pi/box.env"
  umask 022
  sudo systemctl disable --now nadhir-api.service 2>/dev/null || true
  AFTER="network-online.target sound.target"
else
  AFTER="nadhir-api.service sound.target"
sudo tee /etc/systemd/system/nadhir-api.service >/dev/null <<UNIT
[Unit]
Description=NADHIR dashboard (API + web page on port 8080)
After=network.target

[Service]
User=$USER_NAME
WorkingDirectory=$ROOT/dashboard/backend
Environment=PYTHONUNBUFFERED=1
ExecStart=$ROOT/dashboard/backend/.venv/bin/python api.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
fi

sudo tee /etc/systemd/system/nadhir-box.service >/dev/null <<UNIT
[Unit]
Description=NADHIR box (camera + microphone -> dashboard)
After=$AFTER
Wants=$AFTER

[Service]
User=$USER_NAME
$GROUPS_LINE
WorkingDirectory=$ROOT
Environment=PYTHONUNBUFFERED=1
EnvironmentFile=-$ROOT/box/pi/box.env
ExecStart=$ROOT/vision/.venv/bin/python box/nadhir_box.py $BOX_ARGS
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
if [ -z "$API_URL" ]; then
  sudo systemctl enable --now nadhir-api.service
  sleep 3                                   # the API creates .device_token on first start
fi
sudo systemctl enable --now nadhir-box.service
sudo systemctl restart nadhir-box.service   # pick up a changed box.env on re-runs

if [ -n "$API_URL" ]; then
  cat <<DONE

Done. This Pi is the sensor box. Dashboard and alerts: $API_URL
  Box log (live):  journalctl -u nadhir-box -f   (look for "API unreachable" or "refused the device token")
  Camera view:     $ROOT/box/snapshot.jpg
DONE
  exit 0
fi

IP="$(hostname -I | awk '{print $1}')"
cat <<DONE

Done. Dashboard: http://$IP:8080   (or http://$(hostname).local:8080)

Next:
  1. Create the login:   cd $ROOT/dashboard/backend && .venv/bin/python api.py create-user admin
  2. Box log (live):     journalctl -u nadhir-box -f
  3. Camera view:        $ROOT/box/snapshot.jpg (detections drawn on it)
  4. Telegram alerts:    see $ROOT/ALERTS.md (api.py telegram-setup, add-contact, test-alert)
DONE
