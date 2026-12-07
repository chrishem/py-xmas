#!/usr/bin/env python3
"""Play scenes on the props defined in props.toml."""
import time
import effects, lights, rig, classic
from colors import COLORS as C

# (seconds, {prop, group or "prop/sub" name, or "*" for everything else: effect})
# An effect can also be a plain color, which holds steady: "white", C.WHITE or
# (1, 0.5, 0). Example, rainbow outside and white inside one cane:
#   (60, {"N_Cane/Outside": effects.rainbow, "N_Cane/Inside": C.WHITE}),
SHOW = [
    (300, {
        "InsideTree":       classic.sparkle_rainbow,
        "Eaves":            classic.sparkle_flip,
        "N_Cane":           effects.gradfill("up", ["red", "white", "green"]),
        "S_Cane":           effects.gradfill("up", ["red", "white", "green"]),
        "N_FHB":            C.RED,
        "S_FHB":            C.GREEN,
    }),
    (60, {
        "InsideTree":       classic.sparkle_flip,
        "Eaves":            effects.larson(seconds=10),
        "N_Cane/Outside":   classic.red_green_flip,
        "N_Cane/Inside":    classic.confetti,
        "S_Cane/Outside":   classic.red_green_flip,
        "S_Cane/Inside":    classic.confetti,
        "N_FHB":            C.RED,
        "S_FHB":            C.GREEN,
    }),

    (10, {"InsideTree": effects.stripes}),   # stripes
    (10, {"InsideTree": effects.rainbow}),   # rainbow
    (10, {"InsideTree": classic.wipe_inward}),   # wipe_inward
    (10, {"InsideTree": classic.sparkle_rainbow}),   # sparkle_rainbow
    (10, {"InsideTree": classic.holiday_colors}),   # holiday_colors
    (10, {"InsideTree": classic.random_fade}),   # random_fade
    (10, {"InsideTree": classic.sparkle_flip}),   # sparkle_flip
    (10, {"InsideTree": effects.gradfill("up", ["red", "white"])}),   # gradfill up red,white

]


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


def main():
    ip, props, virtual = rig.load()
    names = {p.name for p in props + virtual} | {"*"}
    for _, scene in SHOW:
        if set(scene) - names:
            raise SystemExit(f"SHOW names unknown props: {set(scene) - names}")
        for name, effect in scene.items():      # a bare color: hold it steady
            if not callable(effect):
                scene[name] = effects.solid(effect)
    out, t0 = lights.DDP(ip), time.monotonic()
    next_frame = t0
    try:
        while True:
            for seconds, scene in SHOW:
                start = time.monotonic()
                end = start + seconds
                while time.monotonic() < end:
                    out.send(render(props, virtual, scene, time.monotonic() - start))
                    next_frame = max(next_frame + 1 / lights.FPS, time.monotonic())
                    time.sleep(max(0, next_frame - time.monotonic()))
    except KeyboardInterrupt:
        pass
    finally:
        out.send(render(props, virtual, {}, 0))   # blackout


if __name__ == "__main__":
    main()
