#!/usr/bin/env python3
"""Play a show file's scenes on the props in props.toml.

./show.py default              play shows/default.toml (a name in shows/, or a path)
./show.py default --check      check the show file and exit; lights nothing
./show.py default --no-mqtt    ignore [mqtt] in props.toml / secrets.toml

Ctrl-C, kill, or "stop" on the MQTT command topic blacks out, frees the
sender lock and exits (status 0). Show files: see shows/example.toml.
"""
import argparse, logging, queue, sys, time, tomllib
import lights, localcfg, remote, rig, showfile

log = logging.getLogger("show")


class Stop(Exception):
    pass


def stop(arg):
    raise Stop


# MQTT commands: the first word of the message -> handler(rest of the message).
# Add more here, e.g. "scene": a function that jumps to scene int(arg).
COMMANDS = {"stop": stop}


def handle(text):
    word, _, rest = text.partition(" ")
    if word not in COMMANDS:
        log.info(f"MQTT: ignoring unknown command {text!r} (known: {', '.join(COMMANDS)})")
        return
    log.info(f"MQTT: {text}")
    COMMANDS[word](rest.strip())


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


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("show", nargs="?", help="show file: a name in shows/ or a path")
    ap.add_argument("--check", action="store_true", help="check the show file, then exit")
    ap.add_argument("--no-mqtt", action="store_true", help="don't connect to MQTT")
    args = ap.parse_args()
    if not args.show:
        ap.print_usage(sys.stderr)
        print(showfile.listing(), file=sys.stderr)
        sys.exit(2)
    logging.basicConfig(format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        level=logging.INFO)
    path = showfile.find(args.show)
    ip, props, virtual = rig.load()
    show = showfile.load(path, [p.name for p in props + virtual])
    mqtt = None if args.no_mqtt else mqtt_settings()
    if args.check:
        print(f"{path.name}: {len(show)} scenes, {sum(s for s, _ in show):g} s per loop, OK"
              + ("" if mqtt is None else f"; MQTT {mqtt['host']} {mqtt['topic']}"))
        return

    out = lights.DDP(ip)                    # the sender lock: exits if another has it
    link = mqtt and remote.Remote(mqtt, path.stem)
    log.info(f"Playing {path} ({len(show)} scenes); Ctrl-C to stop")
    next_frame = time.monotonic()
    try:
        while True:
            for seconds, scene in show:
                start = time.monotonic()
                end = start + seconds
                while time.monotonic() < end:
                    while link:
                        try:
                            handle(link.commands.get_nowait())
                        except queue.Empty:
                            break
                    out.send(render(props, virtual, scene, time.monotonic() - start))
                    next_frame = max(next_frame + 1 / lights.FPS, time.monotonic())
                    time.sleep(max(0, next_frame - time.monotonic()))
    except (KeyboardInterrupt, Stop):
        pass
    finally:
        blank = render(props, virtual, {}, 0)
        for _ in range(3):                  # blackout; repeated in case a packet drops
            out.send(blank)
            time.sleep(0.05)
        lights.unlock()                     # the next show can start now
        if link:
            link.close()                    # status: stopped
        log.info("Stopped")


if __name__ == "__main__":
    main()
