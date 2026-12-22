"""The animations from the original Arduino eaves sketch. Same effect(t, points)
form as effects.py. They follow wiring order and apply no gamma, as the sketch did.
t is seconds since the scene started."""
import random
from .colors import COLORS as C
from .tune import tunable, rgb, rgbs

_SEED = random.randrange(1 << 30)   # different patterns on each run
_memory = {}                        # effects that build on earlier frames


def _rng(*key):
    return random.Random(f"{_SEED}:{key}")


def _random_color(rng):
    return (rng.random(), rng.random(), rng.random())


def _remember(key, t, new, settings=()):
    """State for one effect and prop length; starts over when t goes backwards.
    The random numbers depend on key; settings keep differently tuned copies
    of an effect apart."""
    state = _memory.get((key, settings))
    if state is None or t < state["t"]:
        state = _memory[(key, settings)] = {"rng": _rng(*key), "steps": 0, **new()}
    state["t"] = t
    return state


def blackout(t, points):                         # ANIM_0
    return [C.OFF] * len(points)


@tunable
def wipe_inward(t, points, *, step=0.025, hold=0.5):    # ANIM_4
    """A random color wipes in from both ends, one pixel per `step` seconds,
    holds for `hold` seconds, then the next one."""
    n = len(points)
    period = (n // 2 + 1) * step + hold
    wipe, into = divmod(t, period)
    new = _random_color(_rng("wipe", int(wipe)))
    old = _random_color(_rng("wipe", int(wipe) - 1)) if wipe else C.OFF
    reach = int(into / step)
    return [new if min(i, n - i) <= reach else old for i in range(n)]


@tunable
def confetti(t, points, *, interval=0.005):     # ANIM_5
    """A random pixel gets a random color every `interval` seconds (200 a second)."""
    n = len(points)
    s = _remember(("confetti", n), t, lambda: {"px": [C.OFF] * n}, (interval,))
    while s["steps"] < int(t / interval):
        s["px"][s["rng"].randrange(n)] = _random_color(s["rng"])
        s["steps"] += 1
    return list(s["px"])


def _sparkles(t, out, count=8, max_wait=1.0, numblinks=5, blink=0.05,
              color=C.WHITE):
    """Overlay flickering sparkles on a frame.
    count: most sparkles at once.  max_wait: longest pause before one, seconds.
    numblinks: each sparkle blinks a random 0..numblinks times.
    blink: seconds on, then the same off (50 ms)."""
    n = len(out)
    on = off = blink
    color = rgb(color)

    def spark(rng, now):
        start = now + rng.random() * max_wait
        stop = start + rng.randint(0, numblinks) * (on + off)
        return (rng.randrange(n), start, stop)

    s = _remember(("sparkle", n, count, max_wait, numblinks), t,
                  lambda: {"sparks": None}, (blink,))
    if s["sparks"] is None:
        s["sparks"] = [spark(s["rng"], t) for _ in range(count)]
    for k, (px, start, stop) in enumerate(s["sparks"]):
        if t >= stop:
            s["sparks"][k] = spark(s["rng"], t)
        elif t >= start and (t - start) % (on + off) < on:
            out[px] = color
    return out


@tunable
def sparkle(t, points, *, swap=2.5, count=8, max_wait=1.0, numblinks=5,
            blink=0.05, colors=(C.RED, C.GREEN), sparkle_color=C.WHITE):   # ANIM_7, flicker fixed
    """The whole prop cycles through `colors` every `swap` seconds (red/green),
    with sparkles (see _sparkles for count, max_wait, numblinks, blink)."""
    colors = rgbs(colors)
    return _sparkles(t, [colors[int(t / swap) % len(colors)]] * len(points),
                     count, max_wait, numblinks, blink, sparkle_color)


@tunable
def sparkle_rainbow(t, points, *, count=3, max_wait=2.5, numblinks=5,
                    blink=0.05, step=0.024, sparkle_color=C.WHITE):
    """Sparkles over the moving rainbow_chase (`step` as there)."""
    return _sparkles(t, rainbow_chase(t, points, step=step), count, max_wait,
                     numblinks, blink, sparkle_color)


@tunable
def holiday_colors(t, points, *, colors=(C.RED, C.BLUE, C.ARDUINO_ORANGE,
                                         C.GREEN, C.WHITE)):   # ANIM_8
    """Steady repeating colors, one per pixel."""
    colors = rgbs(colors)
    return [colors[i % len(colors)] for i in range(len(points))]


@tunable
def rainbow_chase(t, points, *, step=0.024):    # ANIM_10
    """The sketch's linear color wheel, moving one of 256 steps every `step`
    seconds: one turn in about 6 s."""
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

    n, j = len(points), int(t / step)
    return [wheel((i * 256 // n + j) & 255) for i in range(n)]


@tunable
def random_fade(t, points, *, fade=1.4, hold=0.25):     # ANIM_12
    """All pixels fade to a random color over `fade` seconds, hold for `hold`, repeat."""
    step, into = divmod(t, fade + hold)
    new = _random_color(_rng("fade", int(step)))
    old = _random_color(_rng("fade", int(step) - 1)) if step else C.OFF
    mix = min(into / fade, 1)
    return [tuple(a + (b - a) * mix for a, b in zip(old, new))] * len(points)


@tunable
def red_green_flip(t, points, *, interval=0.025, colors=(C.RED, C.GREEN)):  # ANIM_13
    """Starts all the first color; every `interval` seconds (40 a second) a
    random pixel flips to the next color (red/green), wrapping around."""
    colors = rgbs(colors)
    n = len(points)
    s = _remember(("flip", n), t, lambda: {"px": [colors[0]] * n},
                  (interval, *colors))
    while s["steps"] < int(t / interval):
        i = s["rng"].randrange(n)
        s["px"][i] = colors[(colors.index(s["px"][i]) + 1) % len(colors)]
        s["steps"] += 1
    return list(s["px"])


@tunable
def sparkle_flip(t, points, *, count=2, max_wait=5, numblinks=4, blink=0.05,
                 interval=0.025, colors=(C.RED, C.GREEN), sparkle_color=C.WHITE):
    """Sparkles over red_green_flip (`interval` and `colors` as there)."""
    return _sparkles(t, red_green_flip(t, points, interval=interval, colors=colors),
                     count, max_wait, numblinks, blink, sparkle_color)

@tunable
def sparkle_fade(t, points, *, count=3, max_wait=2.5, numblinks=5, blink=0.05,
                 fade=1.4, hold=0.25, sparkle_color=C.WHITE):
    """Sparkles over random_fade (`fade` and `hold` as there)."""
    return _sparkles(t, random_fade(t, points, fade=fade, hold=hold),
                     count, max_wait, numblinks, blink, sparkle_color)
