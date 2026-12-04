#!/usr/bin/env python3
"""Cycle through every effect in effects.py and classic.py on one or more props
(default "bench"); everything else stays dark. Runs through them once;
Ctrl-C stops early.

./demo.py                        10 s per effect on the bench prop
./demo.py -t 15 joy 'cane*'      15 s each; quote patterns so the shell leaves them alone
"""
import argparse
import classic, effects, rig

DEFAULT_PROP = "bench"
SKIP = {"blackout", "gradfill", "delay", "freeze"}   # dark, or need arguments

# gradfill needs a direction and colors, so it runs with these presets
GRADFILLS = {
    "gradfill up red,white": ("up", ["red", "white"]),
    "gradfill ltr red,white,green": ("ltr", ["red", "white", "green"]),
    "gradfill down rainbow": ("down", ["red", "orange", "yellow", "green",
                                       "blue", "purple"]),
}


def demo_effects():
    """[(name, effect)] in file order; aliases such as fill = fill_up once."""
    found, seen = [], set()
    for module in (effects, classic):
        for name, f in vars(module).items():
            if (callable(f) and getattr(f, "__module__", None) == module.__name__
                    and not name.startswith("_") and name not in SKIP
                    and f not in seen):
                seen.add(f)
                found.append((name, f))
    found += [(name, effects.gradfill(*args)) for name, args in GRADFILLS.items()]
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-t", "--seconds", type=float, default=10,
                    help="seconds per effect (default 10)")
    ap.add_argument("props", nargs="*", default=[DEFAULT_PROP],
                    help="prop names or shell-style patterns (default bench)")
    args = ap.parse_args()
    if args.seconds <= 0:
        ap.error("-t must be more than 0")
    ip, props = rig.load()
    targets, unknown = rig.select(props, args.props)
    if unknown:
        ap.error(f"no prop matches {unknown}. Props: "
                 + ", ".join(p.name for p in props))
    playlist = demo_effects()
    print(f"{len(playlist)} effects, {args.seconds:g} s each, on "
          + ", ".join(p.name for p in targets) + ". Ctrl-C stops early.")
    shown = None

    def frame(t, prop):
        nonlocal shown
        step = min(int(t // args.seconds), len(playlist) - 1)
        name, effect = playlist[step]
        if step != shown:
            shown = step
            print(f"[{step + 1}/{len(playlist)}] {name}", flush=True)
        return effect(t - step * args.seconds, prop.points)   # each starts at t=0

    rig.play(ip, props, targets, frame, duration=len(playlist) * args.seconds)


if __name__ == "__main__":
    main()
