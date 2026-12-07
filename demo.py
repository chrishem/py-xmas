#!/usr/bin/env python3
"""Cycle through every effect in effects.py and classic.py on one or more props
(default InsideTree, rig.DEFAULT_PROP); everything else stays dark. Runs through them once.

./demo.py                        10 s per effect on InsideTree
./demo.py -t 15 joy 'cane*'      15 s each; quote patterns so the shell leaves them alone

Keys while it runs (no Enter needed):
  f  favorite the current effect (press again to undo)
  n  skip to the next effect
  p  go back to the previous effect
  q  stop (Ctrl-C works too)
At the end it lists the favorites as a SHOW list to paste into show.py.
"""
import argparse, json, select, sys, termios, tty
import classic, effects, lights, rig

SKIP = {"blackout", "gradfill", "delay", "freeze", "solid", "larson"}   # dark, or need arguments

# gradfill needs a direction and colors, so it runs with these presets
GRADFILLS = [("up", ["red", "white"]),
             ("ltr", ["red", "white", "green"]),
             ("down", ["red", "orange", "yellow", "green", "blue", "purple"])]


def demo_effects():
    """[(name, effect, code for show.py)] in file order; aliases such as
    fill = fill_up appear once."""
    found, seen = [], set()
    for module in (effects, classic):
        for name, f in vars(module).items():
            if (callable(f) and getattr(f, "__module__", None) == module.__name__
                    and not name.startswith("_") and name not in SKIP
                    and f not in seen):
                seen.add(f)
                found.append((name, f, f"{module.__name__}.{name}"))
    for direction, colors in GRADFILLS:
        found.append((f"gradfill {direction} {','.join(colors)}",
                      effects.gradfill(direction, colors),
                      f"effects.gradfill({json.dumps(direction)}, {json.dumps(colors)})"))
    return found


class Keys:
    """Single keypresses from the terminal without waiting for Enter.
    Does nothing when stdin is not a terminal (piped, or run from cron)."""
    def __enter__(self):
        self.saved = None
        if sys.stdin.isatty():
            self.saved = termios.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin)        # Ctrl-C still interrupts
        return self

    def read(self):
        if self.saved is None:
            return ""
        keys = ""
        while select.select([sys.stdin], [], [], 0)[0]:
            keys += sys.stdin.read(1)
        return keys

    def __exit__(self, *exc):
        if self.saved is not None:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.saved)


def show_list(faves, seconds, names):
    """SHOW lines for show.py; names are the prop names, or ["*"] for all."""
    lines = ["SHOW = ["]
    for name, code in faves:
        scene = ", ".join(f"{json.dumps(n)}: {code}" for n in names)
        lines.append(f"    ({seconds:g}, {{{scene}}}),   # {name}")
    return "\n".join(lines + ["]"])


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 2)[2],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-t", "--seconds", type=float, default=10,
                    help="seconds per effect (default 10)")
    ap.add_argument("props", nargs="*",
                    help=f"prop names or shell-style patterns (default {rig.DEFAULT_PROP})")
    args = ap.parse_args()
    if not args.props:
        args.props = [rig.DEFAULT_PROP]
        print(f"No prop named; using {rig.DEFAULT_PROP}.")
    if args.seconds <= 0:
        ap.error("-t must be more than 0")
    ip, props, virtual = rig.load()
    targets, unknown = rig.select(props + virtual, args.props)
    if unknown:
        ap.error(f"no prop matches {unknown}.\n" + rig.listing(props, virtual))
    playlist = demo_effects()
    lights.lock()                           # before printing, if another sender has it
    print(f"{len(playlist)} effects, {args.seconds:g} s each, on "
          + ", ".join(p.name for p in targets)
          + ".  f = favorite, n = next, p = previous, q = quit")
    step, began, faves = -1, 0.0, {}

    def frame(t, prop):
        nonlocal step, began
        if prop is targets[0]:              # once per frame, not once per prop
            keys = keys_in.read()
            if "q" in keys:
                raise StopIteration
            if "f" in keys and step >= 0:
                name, _, code = playlist[step]
                if faves.pop(step, None):
                    print(f"      unfavorited {name}", flush=True)
                else:
                    faves[step] = (name, code)
                    print(f"    * favorited {name}", flush=True)
            if "p" in keys and step >= 0:
                step, began = max(step - 1, 0), t
                print(f"[{step + 1}/{len(playlist)}] {playlist[step][0]}", flush=True)
            elif step < 0 or "n" in keys or t - began >= args.seconds:
                step, began = step + 1, t
                if step == len(playlist):
                    raise StopIteration
                print(f"[{step + 1}/{len(playlist)}] {playlist[step][0]}", flush=True)
        return playlist[step][1](t - began, prop.points)   # each starts at t=0

    with Keys() as keys_in:
        rig.play(ip, props, targets, frame)

    if not faves:
        print("No favorites.")
        return
    everything = {p.name for p in targets} == {p.name for p in props}
    names = ["*"] if everything else [p.name for p in targets]
    print(f"\nFavorites ({len(faves)}). For show.py"
          + (", which also needs 'import classic'" if any(
              c.startswith("classic.") for _, c in faves.values()) else "") + ":\n")
    print(show_list([faves[i] for i in sorted(faves)], args.seconds, names))


if __name__ == "__main__":
    main()
