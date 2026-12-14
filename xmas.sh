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
# status: listen first; the old retained status arrives at once, the answer after it
[ "$1" = status ] && { f=$(mktemp); mq exec mosquitto_sub -W 6 -t "$status_topic" >"$f" 2>/dev/null & sleep 1; n=$(wc -l <"$f"); }
cmd=$1; shift; mq mosquitto_pub -q 1 -t "$topic/$cmd" -m "$*" || exit 1
[ "$cmd" = status ] || exit 0
for i in 1 2 3 4 5 6 7 8 9 10; do sleep 0.5; [ "$(wc -l <"$f")" -gt "$n" ] && break; done
kill $! 2>/dev/null; tail -n +$((n + 1)) "$f" | head -1 | grep .; rc=$?; rm -f "$f"
[ $rc = 0 ] || { echo "show.py didn't answer in 5 s (not running?)" >&2; exit 1; }
