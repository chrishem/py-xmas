#!/bin/sh
# Install show.py as the systemd service py-xmas: starts at boot, restarts
# if it crashes, blacks out on systemctl stop. Run as root from this folder
# with the venv active (it uses that python):
#   ./install-service.sh christmas     # play shows/christmas.toml at boot
#   ./install-service.sh --stopped     # start dark, wait for MQTT "play NAME"
# Run it again to change the show; ./install-service.sh --remove to uninstall.
set -e
UNIT=/etc/systemd/system/py-xmas.service
if [ "$1" = "--remove" ]; then
    systemctl disable --now py-xmas 2>/dev/null || true
    rm -f "$UNIT" && systemctl daemon-reload && echo "removed $UNIT"
    exit 0
fi
[ -n "$1" ] || { echo "usage: $0 SHOW | --stopped | --remove" >&2; exit 2; }
DIR=$(cd "$(dirname "$0")" && pwd)
PY=${VIRTUAL_ENV:+$VIRTUAL_ENV/bin/python3}
PY=${PY:-$(command -v python3)}
SECRETS=${XMAS_SECRETS:-$DIR/secrets.toml}
[ -f "$SECRETS" ] || { echo "no $SECRETS: the service would run without MQTT" >&2; SECRETS=; }
XMAS_SECRETS=$SECRETS "$PY" "$DIR/show.py" $([ "$1" = "--stopped" ] || echo "$1") --check   # fail before installing
cat > "$UNIT" <<UNIT
[Unit]
Description=py-xmas show player (DDP to the F48, MQTT control)
Wants=network-online.target
After=network-online.target

[Service]
WorkingDirectory=$DIR
${SECRETS:+Environment=XMAS_SECRETS=$SECRETS
}Environment=PYTHONUNBUFFERED=1
ExecStart=$PY $DIR/show.py $1
# MQTT "quit" exits 0 and stays down; a crash restarts after 5 s.
Restart=on-failure
RestartSec=5
# SIGTERM blacks out and sends after_stop before exiting.
TimeoutStopSec=15

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable py-xmas
systemctl restart py-xmas
echo "installed $UNIT: $PY show.py $1"
echo "logs: journalctl -u py-xmas -f    status: systemctl status py-xmas"
