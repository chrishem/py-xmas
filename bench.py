#!/usr/bin/env python3
"""Test one or more props (default "bench"); everything else stays dark.

./bench.py                       cycle red, green, blue, white
./bench.py flood2                same, on the prop named flood2
./bench.py flood2 red            hold one color (any name in colors.py)
./bench.py flood1 flood2 wheel   color wheel, 10 s per turn
./bench.py 'flood*' wheel        patterns work; quote them so the shell leaves them alone
./bench.py chase                 walk one white pixel down the string
./bench.py sparkle               run any effect from effects.py or classic.py
./bench.py joy gradfill ltr green white red    gradient fill
./bench.py Eaves larson_1_4      Larson scanner, ready-made (larson_CENTER_FADE)
./bench.py Eaves larson 3 4 blue  any center and fade size, optional color (default red)
"""
import inspect, sys
import classic, effects, rig
from colors import COLORS as C

DEFAULT_PROP = "bench"
CYCLE = [C.RED, C.GREEN, C.BLUE, C.WHITE]   # 2 s each
EFFECTS = {name: f for module in (effects, classic)
           for name, f in inspect.getmembers(module, inspect.isfunction)
           if not name.startswith("_") and f.__module__ == module.__name__
           and name not in ("gradfill", "delay", "freeze", "solid", "larson")}   # these build effects


def pixels(mode, t, points):
    """RGB tuples (0..1) for one prop at time t."""
    if mode in EFFECTS:
        return EFFECTS[mode](t, points)
    count = len(points)
    if mode == "wheel":
        return [effects._hue(t / 10 + i / count) for i in range(count)]
    if mode == "chase":
        head = int(t * 10) % count          # 10 pixels per second
        return [C.WHITE if i == head else C.OFF for i in range(count)]
    if mode == "cycle":
        return [CYCLE[int(t / 2) % len(CYCLE)]] * count
    return [C[mode]] * count


def main():
    modes = (*C, "cycle", "chase", "wheel", *EFFECTS)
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
    elif "larson" in args:          # [prop ...] larson centerpix fadepix [color]
        i = args.index("larson")
        try:
            EFFECTS["larson"] = effects.larson(int(args[i + 1]), int(args[i + 2]),
                                               *args[i + 3:i + 4])
        except (IndexError, ValueError, KeyError):
            raise SystemExit("usage: ./bench.py [prop ...] larson centerpix fadepix [color]")
        mode, args = "larson", args[:i]
    else:
        mode = args.pop() if args and args[-1] in modes else "cycle"
    ip, props, virtual = rig.load()
    targets, unknown = rig.select(props + virtual, args or [DEFAULT_PROP])
    if unknown:
        raise SystemExit(f"No prop or mode {unknown}.\nProps: "
                         + ", ".join(p.name for p in props + virtual)
                         + "\nModes: " + ", ".join(modes))
    rig.play(ip, props, targets, lambda t, p: pixels(mode, t, p.points))


if __name__ == "__main__":
    main()
