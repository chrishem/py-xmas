#!/usr/bin/env python3
"""Tiny pixel show engine: effects -> frame buffer -> DDP -> F48."""
import colorsys, math, random, socket, struct, time
from colors import COLORS

F48_IP = "10.35.9.10"   # change me
FPS = 40
BRIGHTNESS = 0.33

# name: (first pixel, pixel count). Must match the F48 port setup.
PROPS = {"eaves": (0, 100), "star": (100, 50)}


class DDP:
    def __init__(self, ip, port=4048):
        self.addr, self.seq = (ip, port), 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, data):
        for off in range(0, len(data), 1440):
            chunk = data[off:off + 1440]
            push = 1 if off + 1440 >= len(data) else 0
            self.seq = self.seq % 15 + 1
            header = struct.pack("!BBBBIH", 0x40 | push, self.seq, 0x0B, 1,
                                 off, len(chunk))
            self.sock.sendto(header + chunk, self.addr)


# An effect takes (time, pixel count) and returns a list of (r, g, b), 0..1
def rainbow(t, n):
    return [colorsys.hsv_to_rgb((i / n + t * 0.2) % 1, 1, 1) for i in range(n)]

def candy_cane(t, n):
    return [COLORS.RED if int(i + t * 10) % 10 < 5 else COLORS.WHITE for i in range(n)]

def twinkle(t, n):
    out = []
    for i in range(n):
        phase = random.Random(i).random() * math.tau
        v = max(0.0, math.sin(t * 2 + phase)) ** 4
        out.append((v, v * 0.8, v * 0.5))
    return out


# Scenes: (seconds, {prop: effect}). This is the whole "sequencer".
SHOW = [
    (30, {"eaves": candy_cane, "star": twinkle}),
    (30, {"eaves": twinkle, "star": rainbow}),
]


def render(scene, t):
    total = max(start + n for start, n in PROPS.values())
    buf = bytearray(total * 3)
    for name, effect in scene.items():
        start, n = PROPS[name]
        for i, rgb in enumerate(effect(t, n)):
            p = (start + i) * 3
            buf[p:p + 3] = bytes(int(c * BRIGHTNESS * 255) for c in rgb)
    return bytes(buf)


def main():
    out, t0 = DDP(F48_IP), time.monotonic()
    next_frame = t0
    try:
        while True:
            for seconds, scene in SHOW:
                end = time.monotonic() + seconds
                while time.monotonic() < end:
                    out.send(render(scene, time.monotonic() - t0))
                    next_frame = max(next_frame + 1 / FPS, time.monotonic())
                    time.sleep(max(0, next_frame - time.monotonic()))
    except KeyboardInterrupt:
        pass
    finally:
        out.send(render({}, 0))   # blackout


if __name__ == "__main__":
    main()
