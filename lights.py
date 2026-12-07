#!/usr/bin/env python3
"""Tiny pixel show engine: effects -> frame buffer -> DDP -> F48."""
import colorsys, fcntl, math, os, random, socket, struct, sys, time
from colors import COLORS as C

F48_IP = "10.35.9.10"   # change me
FPS = 40
BRIGHTNESS = 0.33

# name: (first pixel, pixel count). Must match the F48 port setup.
PROPS = {"eaves": (0, 100), "star": (100, 50)}


LOCK_FILE = "/tmp/py-xmas.lock"
_lock = None


def lock():
    """Make this the only py-xmas script sending to the F48, or exit naming
    the one that is. Held until the process ends, however it ends (the OS
    drops it), so a crash or kill never leaves a stale lock."""
    global _lock
    if _lock:
        return
    f = open(LOCK_FILE, "a+")
    try:
        os.chmod(LOCK_FILE, 0o666)          # so another user can take it later
    except OSError:
        pass
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.seek(0)
        holder = f.read().strip() or "another process"
        raise SystemExit(f"{holder} is already sending to the F48; stop it first "
                         f"(lock: {LOCK_FILE}).")
    f.seek(0)
    f.truncate()
    f.write(f"{os.path.basename(sys.argv[0]) or 'python'} (PID {os.getpid()})\n")
    f.flush()
    _lock = f                               # keep it open: closing would unlock


class DDP:
    def __init__(self, ip, port=4048):
        lock()                              # one sender at a time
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
    return [C.RED if int(i + t * 10) % 10 < 5 else C.WHITE for i in range(n)]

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
