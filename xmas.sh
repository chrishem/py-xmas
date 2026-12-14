#!/bin/sh
# Send show.py a command over MQTT, using the broker in secrets.toml:
#   ./xmas.sh play christmas    ./xmas.sh stop    (also next, scene N, status, quit)
[ -n "$1" ] || { echo "usage: $0 play NAME | stop | next | scene N | status | quit" >&2; exit 2; }
cd "$(dirname "$0")" && eval "$(python3 -c '
import shlex, show
m = show.mqtt_settings() or exit("no [mqtt] in secrets.toml / props.toml")
for k in ("host", "port", "username", "password", "topic", "status_topic"):
    print(f"{k}={shlex.quote(str(m[k]))}")')" || exit 1
mq() { "$@" -h "$host" -p "$port" ${username:+-u "$username"} ${password:+-P "$password"}; }
[ "$1" = status ] && { mq mosquitto_sub -R -C 1 -W 5 -t "$status_topic" 2>/dev/null & sleep 0.5; }
cmd=$1; shift
mq mosquitto_pub -q 1 -t "$topic/$cmd" -m "$*" || exit 1
[ "$cmd" != status ] || wait $! || { echo "show.py didn't answer in 5 s (not running?)" >&2; exit 1; }
