#!/bin/sh
# Install show.py as the systemd service py-xmas: starts at boot, dark, and
# waits for MQTT commands (play NAME, stop, ...; README, "MQTT"). Restarts if
# it crashes; blacks out on systemctl stop. Run as root from this folder with
# the venv active (it uses that python):
#   ./install-service.sh            # install (again, after moving things), start
#   ./install-service.sh --remove   # stop and uninstall
set -e
UNIT=/etc/systemd/system/py-xmas.service
if [ "$1" = "--remove" ]; then
    systemctl disable --now py-xmas 2>/dev/null || true
    rm -f "$UNIT" && systemctl daemon-reload && echo "removed $UNIT"
    exit 0
fi
[ -z "$1" ] || { echo "usage: $0 [--remove]" >&2; exit 2; }
DIR=$(cd "$(dirname "$0")" && pwd)
PY=${VIRTUAL_ENV:+$VIRTUAL_ENV/bin/python3}
PY=${PY:-$(command -v python3)}
SECRETS=${XMAS_SECRETS:-$DIR/secrets.toml}
[ -f "$SECRETS" ] || { echo "no $SECRETS: the service needs [mqtt] there (see secrets.example.toml)" >&2; exit 1; }
# Fail before installing: every show must load, and [mqtt] must be set.
XMAS_SECRETS=$SECRETS "$PY" "$DIR/show.py" --check | tee /dev/stderr | grep -q '^MQTT ' \
    || { echo "no [mqtt] in $SECRETS or props.toml" >&2; exit 1; }
cat > "$UNIT" <<UNIT
[Unit]
Description=py-xmas show player (DDP to the F48, MQTT control)
Wants=network-online.target
After=network-online.target

[Service]
WorkingDirectory=$DIR
Environment=XMAS_SECRETS=$SECRETS
Environment=PYTHONUNBUFFERED=1
ExecStart=$PY $DIR/show.py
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
echo "installed $UNIT: $PY show.py (dark, waiting for MQTT play NAME)"
echo "logs: journalctl -u py-xmas -f    status: systemctl status py-xmas"
