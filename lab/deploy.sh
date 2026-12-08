#!/bin/bash
# Install / update the live lab on its VM: systemd service for the API, Caddy for HTTPS.
# usage (on the VM, inside the repo): bash lab/deploy.sh <hostname>     e.g. 34-14-149-63.sslip.io
set -euo pipefail
HOST="$1"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
USER_NAME="$(id -un)"

sudo tee /etc/systemd/system/tf-lab.service >/dev/null <<EOF
[Unit]
Description=taskfactory live lab API
After=network-online.target docker.service

[Service]
User=${USER_NAME}
WorkingDirectory=${REPO}
EnvironmentFile=-${REPO}/.env
Environment=PYTHONUTF8=1 LAB_CAP_USD=50 LAB_RUN_CAP_USD=3
ExecStart=${REPO}/.venv/bin/uvicorn lab.server:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
${HOST} {
	encode gzip
	reverse_proxy 127.0.0.1:8000
}
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now tf-lab
sudo systemctl restart tf-lab
sudo systemctl reload caddy || sudo systemctl restart caddy
sleep 3
curl -s localhost:8000/api/status | head -c 200; echo
