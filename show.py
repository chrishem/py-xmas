#!/usr/bin/env python3
"""Play scenes on the props defined in props.toml."""
import time
import effects, lights, rig, classic

# (seconds, {prop name or "*" for everything else: effect})
SHOW = [
    (10, {"bench": effects.rainbow}),   # rainbow
    (10, {"bench": classic.wipe_inward}),   # wipe_inward
    (10, {"bench": classic.confetti}),   # confetti
    (10, {"bench": classic.sparkle_rainbow}),   # sparkle_rainbow
    (10, {"bench": classic.rainbow_chase}),   # rainbow_chase
    (10, {"bench": classic.random_fade}),   # random_fade
    (10, {"bench": classic.sparkle_flip}),   # sparkle_flip
    (10, {"bench": effects.gradfill("down", ["red", "orange", "yellow", "green", "blue", "purple"])}),   # gradfill down red,orange,yellow,green,blue,purple
]


def render(props, scene, t):
    buf = bytearray(sum(len(p.points) for p in props) * 3)
    for p in props:
        effect = scene.get(p.name, scene.get("*"))
        if effect:
            data = bytes(int(c * lights.BRIGHTNESS * 255)
                         for rgb in effect(t, p.points) for c in rgb)
            buf[p.start * 3:p.start * 3 + len(data)] = data
    return bytes(buf)


def main():
    ip, props = rig.load()
    names = {p.name for p in props} | {"*"}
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
                    out.send(render(props, scene, time.monotonic() - start))
                    next_frame = max(next_frame + 1 / lights.FPS, time.monotonic())
                    time.sleep(max(0, next_frame - time.monotonic()))
    except KeyboardInterrupt:
        pass
    finally:
        out.send(render(props, {}, 0))   # blackout


if __name__ == "__main__":
    main()
