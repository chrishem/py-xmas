"""MQTT for show.py: commands in (e.g. "stop" from Node-RED), status out.

Settings are the [mqtt] table: broker and credentials in secrets.toml
(gitignored), optionally topics in props.toml; leave it out of both to run
without MQTT.
The connection runs in a background thread and keeps retrying, so the show
plays on whether or not the broker is up. Needs paho-mqtt (pip install paho-mqtt).
"""
import json, logging, os, queue

log = logging.getLogger("mqtt")

# The keys [mqtt] accepts, and what a key you leave out means. Not settings:
# don't edit these. Your values go in secrets.toml's [mqtt] (gitignored).
# host has no default: it must be in secrets.toml.
DEFAULTS = {
    "host": None,
    "port": 1883,
    # "" = the broker takes anonymous clients
    "username": "",
    "password": "",
    "client_id": "",                    # "" = py-xmas-show-<pid>
    "topic": "xmas/show/command",       # commands to show.py
    "status_topic": "xmas/show/status", # show.py's state, retained; "" for none
}


def settings(cfg):
    """The merged [mqtt] table, checked, with defaults filled in."""
    unknown = set(cfg) - set(DEFAULTS)
    if unknown:
        raise SystemExit(f"[mqtt]: unknown {', '.join(sorted(unknown))}; "
                         f"settings are: {', '.join(DEFAULTS)}")
    if not cfg.get("host"):
        raise SystemExit("[mqtt]: no host; set it in secrets.toml (see secrets.example.toml)")
    return {**DEFAULTS, **cfg}


class Remote:
    """Connects in the background; commands arrive on .commands as text,
    stripped and lowercased."""

    def __init__(self, cfg, show):
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            raise SystemExit("[mqtt] is set but paho-mqtt isn't installed: "
                             "pip install paho-mqtt (or run show.py --no-mqtt)")
        self.cfg, self.show, self.commands = settings(cfg), show, queue.Queue()
        c = self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                      client_id=self.cfg["client_id"]
                                      or f"py-xmas-show-{os.getpid()}")
        if self.cfg["username"]:
            c.username_pw_set(self.cfg["username"], self.cfg["password"] or None)
        if self.cfg["status_topic"]:        # the broker says so if we vanish
            c.will_set(self.cfg["status_topic"], self._status("offline"), qos=1, retain=True)
        c.reconnect_delay_set(1, 30)
        c.on_connect, c.on_connect_fail = self._connected, self._failed
        c.on_disconnect, c.on_message = self._disconnected, self._message
        self.where = f"{self.cfg['host']}:{self.cfg['port']}"
        self.up = self.failing = False
        c.connect_async(self.cfg["host"], int(self.cfg["port"]), keepalive=30)
        c.loop_start()                      # connects, and reconnects, in a thread

    def _status(self, state):
        return json.dumps({"state": state, "show": self.show, "pid": os.getpid()})

    def _connected(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            self._failed(client, userdata, reason)
            return
        self.up, self.failing = True, False
        log.info(f"MQTT connected to {self.where}; listening on {self.cfg['topic']}")
        client.subscribe(self.cfg["topic"], qos=1)
        self.status("running")

    def _failed(self, client, userdata, reason=None):
        if not self.failing:                # say it once, not every retry
            log.warning(f"MQTT can't reach {self.where}"
                        + (f" ({reason})" if reason else "") + "; retrying")
        self.failing = True

    def _disconnected(self, client, userdata, flags, reason, properties):
        if self.up:
            log.warning(f"MQTT lost {self.where} ({reason}); retrying")
        self.up = False

    def _message(self, client, userdata, msg):
        text = msg.payload.decode("utf-8", "replace").strip().lower()
        if msg.retain:                      # an old command left on the broker
            log.info(f"MQTT ignoring retained {text!r} on {msg.topic}")
            return
        self.commands.put(text)

    def status(self, state, wait=0):
        """Publish state (retained) to status_topic; wait up to `wait` seconds for it to go."""
        if not self.cfg["status_topic"] or not self.up:
            return
        info = self.client.publish(self.cfg["status_topic"], self._status(state),
                                   qos=1, retain=True)
        if wait:
            try:
                info.wait_for_publish(wait)
            except (RuntimeError, ValueError):
                pass

    def close(self):
        self.status("stopped", wait=2)
        self.up = False                     # no "lost" warning for our own goodbye
        self.client.disconnect()
        self.client.loop_stop()
