#!/usr/bin/env python3
"""Play scenes on the props defined in props.toml."""
import time
import effects, lights, rig, classic

# (seconds, {prop or group name, or "*" for everything else: effect})
SHOW = [
    (60, {"bench": effects.rainbow}),   # rainbow
    (60, {"bench": classic.wipe_inward}),   # wipe_inward
    (60, {"bench": classic.confetti}),   # confetti
    (60, {"bench": classic.sparkle_rainbow}),   # sparkle_rainbow
    (60, {"bench": classic.rainbow_chase}),   # rainbow_chase
    (60, {"bench": classic.random_fade}),   # random_fade
    (60, {"bench": classic.sparkle_flip}),   # sparkle_flip
    (60, {"bench": effects.gradfill("down", ["red", "orange", "yellow", "green", "blue", "purple"])}),   # gradfill down red,orange,yellow,green,blue,purple
]


def render(props, groups, scene, t):
    buf = bytearray(sum(p.size for p in props) * 3)
    named = [g for g in groups if g.name in scene]
    covered = {m.name for g in named for m, _ in g.members}
    for target in named + [p for p in props if p.name not in covered]:
        effect = scene.get(target.name, scene.get("*"))
        if effect:
            target.write(buf, effect(t, target.points))   # maxbrite + balance
    return bytes(buf)


def main():
    ip, props, groups = rig.load()
    names = {p.name for p in props + groups} | {"*"}
    for _, scene in SHOW:
        if set(scene) - names:
            raise SystemExit(f"SHOW names unknown props: {set(scene) - names}")
    out, t0 = lights.DDP(ip), time.monotonic()
    next_frame = t0
    try:
        while True:
            for seconds, scene in SHOW:
                start = time.monotonic()
                end = start + seconds
                while time.monotonic() < end:
                    out.send(render(props, groups, scene, time.monotonic() - start))
                    next_frame = max(next_frame + 1 / lights.FPS, time.monotonic())
                    time.sleep(max(0, next_frame - time.monotonic()))
    except KeyboardInterrupt:
        pass
    finally:
        out.send(render(props, groups, {}, 0))   # blackout


if __name__ == "__main__":
    main()
