#!/usr/bin/env python3
"""Test strands and floods on the "bench" prop; everything else stays dark.

python3 bench.py          cycle red, green, blue, white
python3 bench.py red      hold one color (red, green, blue, white)
python3 bench.py chase    walk one white pixel down the string
"""
import signal, sys, time
import lights, rig

PROP = "bench"
COLORS = {"red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1), "white": (1, 1, 1)}


def pixels(mode, t, count):
    """RGB tuples (0..1) for the bench string at time t."""
    if mode == "chase":
        head = int(t * 10) % count          # 10 pixels per second
        return [COLORS["white"] if i == head else (0, 0, 0) for i in range(count)]
    if mode == "cycle":
        mode = list(COLORS)[int(t / 2) % len(COLORS)]
    return [COLORS[mode]] * count


def stop(signum, frame):
    raise KeyboardInterrupt


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "cycle"
    if mode not in (*COLORS, "cycle", "chase"):
        raise SystemExit(__doc__)
    ip, props = rig.load()
    bench = next((p for p in props if p.name == PROP), None)
    if bench is None:
        raise SystemExit(f'No prop named "{PROP}" in props.toml')
    out = lights.DDP(ip)
    buf = bytearray(sum(len(p.points) for p in props) * 3)
    start, count = bench.start * 3, len(bench.points)
    t0 = time.monotonic()
    # kill and a closed terminal / dropped SSH session must black out too
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        while True:
            buf[start:start + count * 3] = bytes(
                int(c * lights.BRIGHTNESS * 255)
                for rgb in pixels(mode, time.monotonic() - t0, count) for c in rgb)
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
