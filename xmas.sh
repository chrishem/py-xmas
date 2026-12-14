#!/bin/sh
# Send show.py a command over MQTT, using the broker in secrets.toml:
#   ./xmas.sh play christmas    ./xmas.sh stop    (also next, scene N, status, quit)
[ -n "$1" ] || { echo "usage: $0 play NAME | stop | next | scene N | status | quit" >&2; exit 2; }
cd "$(dirname "$0")" && eval "$(python3 -c '
import shlex, show
m = show.mqtt_settings() or exit("no [mqtt] in secrets.toml / props.toml")
for k in ("host", "port", "username", "password", "topic"):
    print(f"{k}={shlex.quote(str(m[k]))}")')" || exit 1
cmd=$1; shift
exec mosquitto_pub -h "$host" -p "$port" ${username:+-u "$username"} ${password:+-P "$password"} \
    -q 1 -t "$topic/$cmd" -m "$*"
