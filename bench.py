#!/usr/bin/env python3
"""Test one or more props (default InsideTree, rig.DEFAULT_PROP); everything else stays dark.

./bench.py                       cycle red, green, blue, white
./bench.py flood2                same, on the prop named flood2
./bench.py flood2 red            hold one color (any name in core/colors.py)
./bench.py flood1 flood2 wheel   color wheel, 10 s per turn
./bench.py 'flood*' wheel        patterns work; quote them so the shell leaves them alone
./bench.py chase                 walk one white pixel down the string
./bench.py sparkle               run any effect from core/effects.py or core/classic.py
./bench.py joy gradfill ltr green white red    gradient fill
./bench.py Eaves larson           Larson scanner: 5 full-color pixels, 3-pixel fades, red
./bench.py Eaves larson_1_4      ready-made scanners are named larson_CENTER_FADE
./bench.py Eaves larson 3 4 2 blue  center, fade, then optional seconds per pass (2) and color (red)
./bench.py N_Cane/Inside white N_Cane/Outside sparkle_flip
                                 each mode applies to the props before it
./bench.py sparkle_flip:count=6,max_wait=2,colors=blue+white
                                 override an effect's settings (see README)
"""
import inspect, sys
from core import classic, effects, rig, tune
from core.colors import COLORS as C

CYCLE = [C.RED, C.GREEN, C.BLUE, C.WHITE]   # 2 s each
EFFECTS = {name: f for module in (effects, classic)
           for name, f in inspect.getmembers(module, inspect.isfunction)
           if not name.startswith("_") and f.__module__ == module.__name__
           and name not in ("gradfill", "delay", "freeze", "solid", "larson")}   # these build effects


def pixels(mode, t, points):
    """RGB tuples (0..1) for one prop at time t. mode is a name or a callable."""
    if callable(mode):
        return mode(t, points)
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


def parse(args, modes):
    """[prop ...] mode [prop ...] mode ... -> [(patterns, mode)].
    Each mode applies to the props since the previous mode; props with no
    mode after them get "cycle", and a mode with no props gets the bench."""
    runs, pats = [], []
    args = list(args)
    while args:
        a = args.pop(0)
        if a == "gradfill":         # gradfill direction color color ...
            n = 0
            while n < len(args) and (n == 0 or args[n] in C):
                n += 1
            if n < 3:
                raise SystemExit("usage: ./bench.py [prop ...] gradfill "
                                 "up|down|ltr|rtl color color [color ...]")
            try:
                mode = effects.gradfill(args[0], args[1:n])
            except ValueError as e:
                raise SystemExit(str(e))
            del args[:n]
        elif a == "larson":         # larson [centerpix fadepix [seconds]] [color]
            numbers = []
            while args and len(numbers) < 3:
                try:
                    numbers.append(float(args[0]))
                except ValueError:
                    break
                args.pop(0)
            options = {"color": args.pop(0)} if args and args[0] in C else {}
            if len(numbers) == 1:
                raise SystemExit("usage: ./bench.py [prop ...] larson "
                                 "[centerpix fadepix [seconds]] [color]")
            sizes = [int(x) for x in numbers[:2]]
            mode = effects.larson(*sizes, *numbers[2:], **options)
        elif a.partition(":")[0] in EFFECTS and ":" in a:   # effect:setting=value,...
            name, _, text = a.partition(":")
            try:
                mode = tune.parse(EFFECTS[name], text)
            except (TypeError, ValueError) as e:
                raise SystemExit(str(e))
        elif a in modes:
            mode = a
        else:
            pats.append(a)
            continue
        runs.append((pats or [rig.DEFAULT_PROP], mode))
        pats = []
    if pats or not runs:
        runs.append((pats or [rig.DEFAULT_PROP], "cycle"))
    return runs


def main():
    animated = ("cycle", "chase", "wheel", *EFFECTS)
    modes = (*C, *animated)
    runs = parse(sys.argv[1:], modes)
    if any(pats == [rig.DEFAULT_PROP] for pats, _ in runs) and rig.DEFAULT_PROP not in sys.argv:
        print(f"No prop named; using {rig.DEFAULT_PROP}.")
    ip, props, virtual = rig.load()
    targets, mode_of, unknown = [], {}, []
    for pats, mode in runs:
        hits, missed = rig.select(props + virtual, pats)
        unknown += missed
        for p in hits:
            if p.name not in mode_of:
                targets.append(p)
            mode_of[p.name] = mode
    if unknown:
        raise SystemExit(f"No prop or mode {unknown}.\n"
                         + rig.listing(props, virtual)
                         + "\nColors: " + ", ".join(C)
                         + "\nEffects: " + ", ".join(animated))
    rig.play(ip, props, targets,
             lambda t, p: pixels(mode_of[p.name], t, p.points))


if __name__ == "__main__":
    main()
