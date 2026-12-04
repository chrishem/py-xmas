"""The animations from the original Arduino eaves sketch. Same effect(t, points)
form as effects.py. They follow wiring order and apply no gamma, as the sketch did.
t is seconds since the scene started."""
import random
from colors import COLORS

_SEED = random.randrange(1 << 30)   # different patterns on each run
_memory = {}                        # effects that build on earlier frames


def _rng(*key):
    return random.Random(f"{_SEED}:{key}")


def _random_color(rng):
    return (rng.random(), rng.random(), rng.random())


def _remember(key, t, new):
    """State for one effect and prop length; starts over when t goes backwards."""
    state = _memory.get(key)
    if state is None or t < state["t"]:
        state = _memory[key] = {"rng": _rng(*key), "steps": 0, **new()}
    state["t"] = t
    return state


def blackout(t, points):                         # ANIM_0
    return [COLORS.OFF] * len(points)


def wipe_inward(t, points):                      # ANIM_4
    """A random color wipes in from both ends, holds, then the next one."""
    n = len(points)
    period = (n // 2 + 1) * 0.025 + 0.5
    wipe, into = divmod(t, period)
    new = _random_color(_rng("wipe", int(wipe)))
    old = _random_color(_rng("wipe", int(wipe) - 1)) if wipe else COLORS.OFF
    reach = int(into / 0.025)
    return [new if min(i, n - i) <= reach else old for i in range(n)]


def confetti(t, points):                         # ANIM_5
    """A random pixel gets a random color, 200 times a second."""
    n = len(points)
    s = _remember(("confetti", n), t, lambda: {"px": [COLORS.OFF] * n})
    while s["steps"] < int(t / 0.005):
        s["px"][s["rng"].randrange(n)] = _random_color(s["rng"])
        s["steps"] += 1
    return list(s["px"])


def _sparkles(t, out, count=8, max_wait=1.0, numblinks=5):
    """Overlay flickering white sparkles on a frame.
    count: most sparkles at once.  max_wait: longest pause before one, seconds.
    numblinks: each sparkle blinks a random 0..numblinks times."""
    n = len(out)
    on = off = 0.05                              # 50 ms on, 50 ms off

    def spark(rng, now):
        start = now + rng.random() * max_wait
        stop = start + rng.randint(0, numblinks) * (on + off)
        return (rng.randrange(n), start, stop)

    s = _remember(("sparkle", n, count, max_wait, numblinks), t,
                  lambda: {"sparks": None})
    if s["sparks"] is None:
        s["sparks"] = [spark(s["rng"], t) for _ in range(count)]
    for k, (px, start, stop) in enumerate(s["sparks"]):
        if t >= stop:
            s["sparks"][k] = spark(s["rng"], t)
        elif t >= start and (t - start) % (on + off) < on:
            out[px] = COLORS.WHITE
    return out


def sparkle(t, points):                          # ANIM_7, flicker fixed
    """Red/green swapping every 2.5 s, with white sparkles."""
    return _sparkles(t, [(COLORS.RED, COLORS.GREEN)[int(t / 2.5) % 2]] * len(points))


def sparkle_rainbow(t, points):
    """White sparkles over the moving rainbow."""
    return _sparkles(t, rainbow_chase(t, points), count=3, max_wait=2.5, numblinks=5)


def holiday_colors(t, points):                   # ANIM_8
    colors = [COLORS.RED, COLORS.BLUE, COLORS.ARDUINO_ORANGE, COLORS.GREEN, COLORS.WHITE]
    return [colors[i % 5] for i in range(len(points))]


def rainbow_chase(t, points):                    # ANIM_10
    """The sketch's linear color wheel, one turn in about 6 s."""
    def wheel(pos):
        pos = 255 - pos
        if pos < 85:
            r, g, b = 255 - pos * 3, 0, pos * 3
        elif pos < 170:
            pos -= 85
            r, g, b = 0, pos * 3, 255 - pos * 3
        else:
            pos -= 170
            r, g, b = pos * 3, 255 - pos * 3, 0
        return (r / 255, g / 255, b / 255)

    n, j = len(points), int(t / 0.024)
    return [wheel((i * 256 // n + j) & 255) for i in range(n)]


def random_fade(t, points):                      # ANIM_12
    """All pixels fade to a random color (1.4 s), hold 0.25 s, repeat."""
    step, into = divmod(t, 1.65)
    new = _random_color(_rng("fade", int(step)))
    old = _random_color(_rng("fade", int(step) - 1)) if step else COLORS.OFF
    mix = min(into / 1.4, 1)
    return [tuple(a + (b - a) * mix for a, b in zip(old, new))] * len(points)


def red_green_flip(t, points):                   # ANIM_13
    """Starts all red; a random pixel flips red/green 40 times a second."""
    n = len(points)
    s = _remember(("flip", n), t, lambda: {"px": [COLORS.RED] * n})
    while s["steps"] < int(t / 0.025):
        i = s["rng"].randrange(n)
        s["px"][i] = COLORS.GREEN if s["px"][i] == COLORS.RED else COLORS.RED
        s["steps"] += 1
    return list(s["px"])

def sparkle_flip(t, points):
    """White sparkles over red_green_flip"""
    return _sparkles(t, red_green_flip(t, points), count=2, max_wait=5, numblinks=4)
