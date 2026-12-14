"""MQTT for show.py: commands in (play, stop, ... from Node-RED), status out.

Settings are the [mqtt] table: broker and credentials in secrets.toml
(gitignored), optionally topics in props.toml; leave it out of both to run
without MQTT.
The connection runs in a background thread and keeps retrying, so the show
plays on whether or not the broker is up. Needs paho-mqtt (pip install paho-mqtt).
"""
import json, logging, os, queue, threading, time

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
    "topic": "cmnd/show",       # commands to show.py; not under a Tasmota GroupTopic
    "status_topic": "stat/show", # show.py's state, retained; "" for none
    # Sent before a show lights (from dark) and after it goes dark, e.g. to
    # switch the XMAS outlets: [{topic = "...", payload = "ON"}, ...]
    "before_play": [],
    "after_stop": [],
    "power_wait": 2,                    # seconds after before_play, for supplies to come up
}


def _messages(cfg, key):
    msgs = cfg[key]
    if not isinstance(msgs, list) or not all(
            isinstance(m, dict) and isinstance(m.get("topic"), str) and m["topic"]
            and isinstance(m.get("payload", ""), str)
            and set(m) <= {"topic", "payload", "retain"} for m in msgs):
        raise SystemExit(f"[mqtt] {key}: a list of {{topic = \"...\", payload = \"...\"}} "
                         f"(retain = true optional), not {msgs!r}")


def settings(cfg):
    """The merged [mqtt] table, checked, with defaults filled in."""
    unknown = set(cfg) - set(DEFAULTS)
    if unknown:
        raise SystemExit(f"[mqtt]: unknown {', '.join(sorted(unknown))}; "
                         f"settings are: {', '.join(DEFAULTS)}")
    if not cfg.get("host"):
        raise SystemExit("[mqtt]: no host; set it in secrets.toml (see secrets.example.toml)")
    cfg = {**DEFAULTS, **cfg}
    _messages(cfg, "before_play")
    _messages(cfg, "after_stop")
    if not isinstance(cfg["power_wait"], (int, float)) or cfg["power_wait"] < 0:
        raise SystemExit(f"[mqtt] power_wait: seconds, 0 or more, not {cfg['power_wait']!r}")
    return cfg


class Remote:
    """Connects in the background; commands arrive on .commands as text,
    stripped: "play christmas" on topic, or "christmas" on topic/play, both
    arrive as "play christmas". status(info) publishes show.py's state (retained), and again
    after every reconnect."""

    def __init__(self, cfg):
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            raise SystemExit("[mqtt] is set but paho-mqtt isn't installed: "
                             "pip install paho-mqtt (or run show.py --no-mqtt)")
        self.cfg, self.commands = settings(cfg), queue.Queue()
        self.info = {"state": "starting"}
        c = self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                      client_id=self.cfg["client_id"]
                                      or f"py-xmas-show-{os.getpid()}")
        if self.cfg["username"]:
            c.username_pw_set(self.cfg["username"], self.cfg["password"] or None)
        if self.cfg["status_topic"]:        # the broker says so if we vanish
            c.will_set(self.cfg["status_topic"], self._json({"state": "offline"}),
                       qos=1, retain=True)
        c.reconnect_delay_set(1, 30)
        c.on_connect, c.on_connect_fail = self._connected, self._failed
        c.on_disconnect, c.on_message = self._disconnected, self._message
        self.where = f"{self.cfg['host']}:{self.cfg['port']}"
        self.up = self.failing = False
        self.connected = threading.Event()
        c.connect_async(self.cfg["host"], int(self.cfg["port"]), keepalive=30)
        c.loop_start()                      # connects, and reconnects, in a thread

    def _json(self, info):
        return json.dumps({**info, "pid": os.getpid()})

    def _connected(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            self._failed(client, userdata, reason)
            return
        self.up, self.failing = True, False
        self.connected.set()
        log.info(f"MQTT connected to {self.where}; listening on {self.cfg['topic']} "
                 f"and {self.cfg['topic']}/+")
        client.subscribe([(self.cfg["topic"], 1), (self.cfg["topic"] + "/+", 1)])
        self.status(self.info)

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
        if msg.topic == self.cfg["status_topic"]:   # our own, if it sits under topic
            return
        text = msg.payload.decode("utf-8", "replace").strip()
        if msg.topic != self.cfg["topic"]:  # topic/play with payload NAME
            text = f"{msg.topic.rsplit('/', 1)[1]} {text}".strip()
        if msg.retain:                      # an old command left on the broker
            log.info(f"MQTT ignoring retained {text!r} on {msg.topic}")
            return
        self.commands.put(text)

    def status(self, info, wait=0):
        """Publish info, a dict with at least "state" (retained), to status_topic;
        wait up to `wait` seconds for it to go. Kept for the next reconnect."""
        self.info = dict(info)
        if not self.cfg["status_topic"] or not self.up:
            return
        sent = self.client.publish(self.cfg["status_topic"], self._json(self.info),
                                   qos=1, retain=True)
        if wait:
            try:
                sent.wait_for_publish(wait)
            except (RuntimeError, ValueError):
                pass

    def send(self, key, wait=5):
        """Publish the before_play or after_stop messages, waiting up to `wait`
        seconds for the broker (at startup) and for them to go. True if any."""
        msgs = self.cfg[key]
        if not msgs:
            return False
        if not self.connected.wait(wait):
            log.warning(f"MQTT {key}: no broker at {self.where}; sending when it's back")
        sent = []
        for m in msgs:
            log.info(f"MQTT {key}: {m['topic']} {m.get('payload', '')}")
            sent.append(self.client.publish(m["topic"], m.get("payload", ""), qos=1,
                                            retain=bool(m.get("retain"))))
        deadline = time.monotonic() + wait
        for info in sent:
            try:
                info.wait_for_publish(max(0.01, deadline - time.monotonic()))
            except (RuntimeError, ValueError):
                pass
        return True

    def close(self, info):
        self.status(info, wait=2)
        self.up = False                     # no "lost" warning for our own goodbye
        self.client.disconnect()
        self.client.loop_stop()
