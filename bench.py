#!/usr/bin/env python3
"""Test one or more props (default "bench"); everything else stays dark.

./bench.py                       cycle red, green, blue, white
./bench.py flood2                same, on the prop named flood2
./bench.py flood2 red            hold one color (red, green, blue, white)
./bench.py flood1 flood2 wheel   color wheel, 10 s per turn
./bench.py 'flood*' wheel        patterns work; quote them so the shell leaves them alone
./bench.py chase                 walk one white pixel down the string
./bench.py sparkle               run any effect from effects.py or classic.py
./bench.py joy gradfill ltr green white red    gradient fill
"""
import fnmatch, inspect, signal, sys, time
import classic, effects, lights, rig

DEFAULT_PROP = "bench"
COLORS = {"red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1), "white": (1, 1, 1)}
EFFECTS = {name: f for module in (effects, classic)
           for name, f in inspect.getmembers(module, inspect.isfunction)
           if not name.startswith("_") and f.__module__ == module.__name__
           and name not in ("gradfill", "delay", "freeze")}   # these build effects


def pixels(mode, t, points):
    """RGB tuples (0..1) for one prop at time t."""
    if mode in EFFECTS:
        return EFFECTS[mode](t, points)
    count = len(points)
    if mode == "wheel":
        return [effects._hue(t / 10 + i / count) for i in range(count)]
    if mode == "chase":
        head = int(t * 10) % count          # 10 pixels per second
        return [COLORS["white"] if i == head else (0, 0, 0) for i in range(count)]
    if mode == "cycle":
        mode = list(COLORS)[int(t / 2) % len(COLORS)]
    return [COLORS[mode]] * count


def stop(signum, frame):
    raise KeyboardInterrupt


def main():
    modes = (*COLORS, "cycle", "chase", "wheel", *EFFECTS)
    args = sys.argv[1:]
    if "gradfill" in args:          # [prop ...] gradfill direction color color ...
        i = args.index("gradfill")
        if len(args) < i + 4:
            raise SystemExit("usage: ./bench.py [prop ...] gradfill "
                             "up|down|ltr|rtl color color [color ...]")
        try:
            EFFECTS["gradfill"] = effects.gradfill(args[i + 1], args[i + 2:])
        except ValueError as e:
            raise SystemExit(str(e))
        mode, args = "gradfill", args[:i]
    else:
        mode = args.pop() if args and args[-1] in modes else "cycle"
    names = args or [DEFAULT_PROP]
    ip, props = rig.load()
    known = {p.name: p for p in props}
    matched, unknown = [], []
    for n in names:
        hits = [k for k in known if fnmatch.fnmatchcase(k, n)]
        (matched if hits else unknown).extend(hits or [n])
    names = list(dict.fromkeys(matched))        # drop repeats, keep order
    if unknown:
        raise SystemExit(f"No prop or mode {unknown}.\nProps: " + ", ".join(known)
                         + "\nModes: " + ", ".join(modes))
    targets = [known[n] for n in names]
    out = lights.DDP(ip)
    buf = bytearray(sum(len(p.points) for p in props) * 3)
    t0 = time.monotonic()
    # kill and a closed terminal / dropped SSH session must black out too
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        while True:
            t = time.monotonic() - t0
            for p in targets:
                data = p.encode(pixels(mode, t, p.points))
                buf[p.start * 3:p.start * 3 + len(data)] = data
            out.send(bytes(buf))
            time.sleep(1 / lights.FPS)
    except KeyboardInterrupt:
        pass
    finally:
        for _ in range(3):          # blackout; repeated in case a UDP packet drops
            out.send(bytes(len(buf)))
            time.sleep(0.05)


if __name__ == "__main__":
    main()
