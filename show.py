#!/usr/bin/env python3
"""Play a show file's scenes on the props in props.toml.

./show.py default              play shows/default.toml (a name in shows/, or a path)
./show.py default --check      check the show file and exit; lights nothing
./show.py --check              check every show in shows/
./show.py default --no-mqtt    ignore [mqtt] in props.toml / secrets.toml
./show.py                      with [mqtt]: start dark, wait for MQTT "play NAME"
                               (what the systemd service runs)

Ctrl-C, kill or systemctl stop blacks out, frees the sender lock and exits
(status 0). MQTT commands: play [NAME], stop, next, scene N, status, quit;
see README, "MQTT". Show files: see shows/example.toml.
"""
import argparse, logging, queue, random, signal, sys, time, tomllib
from core import classic, lights, localcfg, remote, rig, showfile

log = logging.getLogger("show")


class Quit(Exception):
    pass


class Player:
    """What is playing, and the MQTT commands that change it. Stopped means
    dark with the sender lock free (bench.py can run); play takes it back."""

    def __init__(self, ip, props, virtual, link):
        self.props, self.virtual, self.link = props, virtual, link
        self.names = [p.name for p in props + virtual]
        self.out = None                     # lights.DDP once we first play
        self.ip, self.name, self.path, self.show = ip, None, None, []
        self.playing, self.scene, self.error = False, 0, None

    # --- state -----------------------------------------------------------
    def info(self):
        info = {"state": "running" if self.playing else "stopped", "show": self.name}
        if self.show:
            info.update(scene=self.scene + 1, scenes=len(self.show))
        if self.error:
            info["error"] = self.error
        info["shows"] = showfile.names()
        return info

    def report(self):
        if self.link:
            self.link.status(self.info())

    def load(self, name, names_only=False):
        """Read a show file afresh (so edits count). False, logged, if it's bad.
        names_only: name must be in shows/ (MQTT can't name any path)."""
        try:
            path = showfile.find(name, names_only)
            self.show = showfile.load(path, self.names)
        except SystemExit as e:
            self.error = str(e)
            log.warning(f"can't play {name!r}: {e}")
            return False
        self.name, self.path, self.error = path.stem, path, None
        log.info(f"Loaded {path} ({len(self.show)} scenes, "
                 f"{sum(s for s, _ in self.show):g} s per loop)")
        return True

    def play(self, name=None, scene=0):
        """Play from `scene`: shows/NAME.toml, else the current show reread."""
        ok = (self.load(name, names_only=True) if name
              else self.path is None or self.load(str(self.path)))
        if not ok:
            self.report()
            return
        self.begin(scene)

    def begin(self, scene=0):
        """Light the loaded show from `scene`, taking the sender lock."""
        if not self.show:
            self.error = "nothing to play: say play NAME"
            log.warning(self.error)
            self.report()
            return
        try:
            if self.out is None:
                self.out = lights.DDP(self.ip)  # takes the sender lock
            else:
                lights.lock()
        except SystemExit as e:             # bench.py or demo.py has the F48
            self.error = str(e)
            log.warning(self.error)
            self.report()
            return
        if not self.playing and self.link and self.link.send("before_play"):  # outlets on
            time.sleep(self.link.cfg["power_wait"])
        self.playing, self.error = True, None
        self.goto(scene)

    def goto(self, scene):
        self.scene = scene % len(self.show)
        self.start = time.monotonic()
        classic._SEED = random.randrange(1<<30)
        log.info(f"{self.name}: scene {self.scene + 1} of {len(self.show)}")
        self.report()

    def blackout(self):
        blank = render(self.props, self.virtual, {}, 0)
        for _ in range(3):                  # repeated in case a packet drops
            self.out.send(blank)
            time.sleep(0.05)

    def stop(self):
        """Black out, free the lock, then the after_stop messages (outlets off)."""
        if self.playing:
            self.blackout()
            lights.unlock()                 # another sender may start now
            self.playing = False
            log.info("Stopped (dark, sender lock free)")
            if self.link:
                self.link.send("after_stop")
        self.report()

    def frame(self):
        seconds, scene = self.show[self.scene]
        t = time.monotonic() - self.start
        if t >= seconds:
            self.goto(self.scene + 1)
            seconds, scene = self.show[self.scene]
            t = 0
        self.out.send(render(self.props, self.virtual, scene, t))

    # --- MQTT commands ----------------------------------------------------
    def cmd_play(self, arg):
        """play NAME: play shows/NAME.toml from the top (bare play: the last show again)."""
        self.play(arg or None)

    def cmd_stop(self, arg):
        """stop: black out and free the F48 for bench.py etc.; stay listening."""
        self.stop()

    def cmd_next(self, arg):
        """next: skip to the next scene."""
        if self.playing:
            self.goto(self.scene + 1)

    def cmd_scene(self, arg):
        """scene N: jump to scene N (from 1) of the current show, playing it."""
        try:
            n = int(arg)
        except ValueError:
            log.warning(f"scene wants a number, not {arg!r}")
            return
        if self.playing:
            self.goto(n - 1)
        else:
            self.play(scene=n - 1)

    def cmd_status(self, arg):
        """status: publish the status again."""
        self.report()

    def cmd_quit(self, arg):
        """quit: black out and exit (a systemd service stays down until started)."""
        raise Quit


# MQTT commands: the first word of the message (any case) -> Player method,
# given the rest of the message. Add one: a cmd_ method, and a line here.
COMMANDS = {"play": Player.cmd_play, "start": Player.cmd_play,
            "stop": Player.cmd_stop, "next": Player.cmd_next,
            "scene": Player.cmd_scene, "status": Player.cmd_status,
            "quit": Player.cmd_quit}


def handle(player, text):
    word, _, rest = text.partition(" ")
    word = word.lower()
    if word not in COMMANDS:
        log.info(f"MQTT: ignoring unknown command {text!r} (known: {', '.join(COMMANDS)})")
        return
    log.info(f"MQTT: {text}")
    COMMANDS[word](player, rest.strip())


def render(props, virtual, scene, t):
    """Props (named or "*") first, then named groups, then named subs, so a
    sub overrides its prop and "*" never covers a named group's members."""
    buf = bytearray(sum(p.size for p in props) * 3)
    named = [v for v in virtual if v.name in scene]
    groups = [v for v in named if isinstance(v, rig.Group)]
    covered = {m.name for g in groups for m, _ in g.members}
    subs = [v for v in named if isinstance(v, rig.Sub)]
    for target in [p for p in props if p.name not in covered] + groups + subs:
        effect = scene.get(target.name, scene.get("*"))
        if effect:
            target.write(buf, effect(t, target.points))   # maxbrite + balance
    return bytes(buf)


def mqtt_settings():
    """[mqtt] from props.toml merged with secrets.toml, checked; None if neither has it."""
    with open(rig.HERE / "props.toml", "rb") as f:
        cfg = localcfg.table("mqtt", tomllib.load(f).get("mqtt"))
    return None if cfg is None else remote.settings(cfg)


def interrupt(signum, frame):
    raise KeyboardInterrupt


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("show", nargs="?", help="show file: a name in shows/ or a path")
    ap.add_argument("--check", action="store_true", help="check the show file, then exit")
    ap.add_argument("--no-mqtt", action="store_true", help="don't connect to MQTT")
    args = ap.parse_args()
    logging.basicConfig(format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        level=logging.INFO)
    ip, props, virtual = rig.load()
    mqtt = None if args.no_mqtt else mqtt_settings()
    if not args.show and not args.check and mqtt is None:
        ap.print_usage(sys.stderr)
        print("With no show, show.py waits for MQTT play NAME, but there's no [mqtt]"
              + (" (--no-mqtt)" if args.no_mqtt else "") + ".\n" + showfile.listing(),
              file=sys.stderr)
        sys.exit(2)
    if args.check:
        names = [p.name for p in props + virtual]
        paths = ([showfile.find(args.show)] if args.show
                 else sorted(showfile.SHOWS.glob("*.toml")))
        for path in paths:
            show = showfile.load(path, names)
            print(f"{path.name}: {len(show)} scenes, {sum(s for s, _ in show):g} s per loop, OK")
        if mqtt:
            print(f"MQTT {mqtt['host']}:{mqtt['port']}, commands on {mqtt['topic']}"
                  + (f", status on {mqtt['status_topic']}" if mqtt["status_topic"] else ""))
        return

    for sig in (signal.SIGTERM, signal.SIGHUP):  # systemctl stop / kill: black out
        signal.signal(sig, interrupt)
    link = mqtt and remote.Remote(mqtt)
    player = Player(ip, props, virtual, link)
    if args.show:
        if not player.load(args.show):
            raise SystemExit(1)
        player.begin()
        if not player.playing:              # the F48 is busy
            raise SystemExit(player.error)
        log.info("Playing; Ctrl-C to stop" + (", or MQTT stop/quit" if link else ""))
    else:
        player.report()
        log.info(f"Dark; waiting for MQTT: play NAME on {mqtt['topic']} "
                 f"or {mqtt['topic']}/play")
    next_frame = time.monotonic()
    try:
        while True:
            if not player.playing and link:
                try:                        # idle: wait for a command
                    handle(player, link.commands.get(timeout=0.5))
                except queue.Empty:
                    pass
                next_frame = time.monotonic()
                continue
            while link:
                try:
                    handle(player, link.commands.get_nowait())
                except queue.Empty:
                    break
            if player.playing:
                player.frame()
            next_frame = max(next_frame + 1 / lights.FPS, time.monotonic())
            time.sleep(max(0, next_frame - time.monotonic()))
    except (KeyboardInterrupt, Quit):
        pass
    finally:
        player.stop()                       # black out, lock free, after_stop
        if link:
            link.close(player.info())       # status: stopped
        log.info("Stopped")


if __name__ == "__main__":
    main()
