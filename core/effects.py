"""Effects: (time, points) -> one (r, g, b) per point. Add new ones here."""
import colorsys
from typing import Literal
from .colors import COLORS as C
from .tune import tunable, rgb, rgbs


@tunable
def stripes(t, points, *, width=0.12, speed=0.15, colors=(C.RED, C.WHITE),
            direction: Literal["diagonal", "horizontal", "vertical"] = "diagonal"):
    """Stripes, each `width` wide (the prop spans 0..1), drifting `speed` per
    second, cycling through `colors`. `direction` "horizontal" gives bands by
    height (rows), "vertical" bands left to right, "diagonal" both."""
    colors = rgbs(colors)
    period = width * len(colors)
    pos = {"diagonal": lambda p: p[0] + p[1],
           "horizontal": lambda p: p[1],
           "vertical": lambda p: p[0]}[direction]
    return [C.OFF if p is None else
            colors[min(int((pos(p) + t * speed) % period / width), len(colors) - 1)]
            for p in points]


def _flat_fallback(points, axis):
    """A straight string (no model) has every v at 0, so a fill along v would
    light everything at once; use the other axis when this one has no spread."""
    values = [p[axis] for p in points if p]
    return 1 - axis if values and min(values) == max(values) else axis


def _fill(t, points, axis, backwards, seconds, color):
    """Fill each prop with color over `seconds` along axis 0 (u) or 1 (v), repeating."""
    axis = _flat_fallback(points, axis)
    values = [p[axis] for p in points if p]
    low, high = min(values), max(values)
    span = (high - low) or 1
    done = (t % seconds) / seconds
    color = rgb(color)
    return [color if p and ((high - p[axis]) if backwards
                            else (p[axis] - low)) / span <= done else C.OFF
            for p in points]


@tunable
def fill_up(t, points, *, seconds=4, color=C.RED):
    return _fill(t, points, 1, True, seconds, color)        # v points down


@tunable
def fill_down(t, points, *, seconds=4, color=C.RED):
    return _fill(t, points, 1, False, seconds, color)


@tunable
def fill_ltr(t, points, *, seconds=4, color=C.RED):
    return _fill(t, points, 0, False, seconds, color)


@tunable
def fill_rtl(t, points, *, seconds=4, color=C.RED):
    return _fill(t, points, 0, True, seconds, color)


fill = fill_up      # old name, still works


def solid(color):
    """Build a steady single-color effect. color: a name from colors.py
    ("white") or an (r, g, b) tuple, e.g. solid(C.WHITE)."""
    color = rgb(color)

    def effect(t, points):
        return [C.OFF if p is None else color for p in points]
    return effect


DIRECTIONS = {"up": (1, True), "down": (1, False),
              "ltr": (0, False), "rtl": (0, True)}


def gradfill(direction, colors, seconds=4, hold=1):
    """Build a gradient fill. direction: up, down, ltr or rtl. colors: two or
    more color names (see colors.py) or (r, g, b) tuples, spread evenly, first color at
    the starting edge. Fills over `seconds`, holds for `hold`, repeats."""
    if direction not in DIRECTIONS:
        raise ValueError(f"direction must be one of {', '.join(DIRECTIONS)}")
    unknown = [c for c in colors if isinstance(c, str) and c not in C]
    if unknown or len(colors) < 2:
        raise ValueError("give two or more colors from: " + ", ".join(C))
    stops = [C[c] if isinstance(c, str) else c for c in colors]
    axis, backwards = DIRECTIONS[direction]

    def blend(x):                    # x: 0 at the starting edge, 1 at the far one
        i = min(int(x * (len(stops) - 1)), len(stops) - 2)
        mix = x * (len(stops) - 1) - i
        return tuple(a + (b - a) * mix for a, b in zip(stops[i], stops[i + 1]))

    def effect(t, points, axis=axis):
        axis = _flat_fallback(points, axis)
        values = [p[axis] for p in points if p]
        low, high = min(values), max(values)
        span = (high - low) or 1
        done = (t % (seconds + hold)) / seconds
        out = []
        for p in points:
            x = ((high - p[axis]) if backwards else (p[axis] - low)) / span if p else None
            out.append(blend(min(max(x, 0), 1)) if p and x <= done else C.OFF)
        return out

    return effect


def delay(seconds, fx):
    """Stay dark for `seconds` into the scene, then start fx from its beginning."""
    def effect(t, points):
        return [C.OFF] * len(points) if t < seconds else fx(t - seconds, points)
    return effect


def freeze(seconds, fx):
    """Run fx for `seconds`, then keep showing that last frame."""
    def effect(t, points):
        return fx(min(t, seconds), points)
    return effect


# Ported from the strandtest sketch in Adafruit_NeoPixel, same timing and colors.
# These follow wiring order (pixel index), not the prop's shape.
STEP = 0.05  # seconds per wipe pixel / chase step


def _hue(h):
    """Hue 0..1 (wraps) to RGB, gamma 2.6 like the library's gamma32()."""
    return tuple(c ** 2.6 for c in colorsys.hsv_to_rgb(h % 1, 1, 1))


@tunable
def color_wipe(t, points, *, step=STEP, colors=(C.RED, C.GREEN, C.BLUE)):
    """Each color in turn wipes over the last, one pixel per `step` seconds."""
    colors = rgbs(colors)
    n = len(points)
    wipe, done = divmod(int(t / step), n)
    new = colors[wipe % len(colors)]
    old = colors[(wipe - 1) % len(colors)] if wipe else C.OFF
    return [new if i <= done else old for i in range(n)]


@tunable
def theater_chase(t, points, *, step=STEP, spacing=3, steps_per_color=30,
                  colors=(C.DIM_WHITE, C.DIM_RED, C.DIM_BLUE)):
    """Marquee: every `spacing`th pixel lit, moving one pixel per `step`
    seconds; the color changes every `steps_per_color` steps (1.5 s)."""
    step = int(t / step)
    colors = rgbs(colors)
    color = colors[step // steps_per_color % len(colors)]
    return [color if i % spacing == step % spacing else C.OFF
            for i in range(len(points))]


@tunable
def rainbow(t, points, *, seconds=2.56, wheels=1):
    """`wheels` color wheels along the prop, rotating once per `seconds`."""
    n = len(points)
    return [_hue(t / seconds + i * wheels / n) for i in range(n)]


@tunable
def theater_chase_rainbow(t, points, *, step=STEP, spacing=3, drift_steps=90):
    """Marquee whose colors drift around the wheel (once per `drift_steps` steps)."""
    step, n = int(t / step), len(points)
    return [_hue(step / drift_steps + i / n) if i % spacing == step % spacing
            else C.OFF for i in range(n)]


def larson(centerpix=5, fadepix=3, seconds=2, color="red"):
    """Build a Larson (Knight Rider) scanner: `centerpix` full-color pixels with
    `fadepix` pixels fading to black on each side. color: a name from colors.py
    or an (r, g, b) tuple. The center's midpoint runs from the first pixel to
    the last and back, one pass per `seconds`, bouncing when it sits on the end
    pixel (the rest is clipped off the end; the end pixel stays full). It moves
    between pixels smoothly, so it suits any length. Follows wiring order (pixel index).
    In a show file: S_Eaves = { effect = "larson", centerpix = 1, fadepix = 4 }."""
    color = rgb(color)
    half = (centerpix - 1) / 2       # center pixels each side of the midpoint
    reach = fadepix + 1              # the first dark pixel, counted from the center's edge

    def effect(t, points):
        n = len(points)
        phase = (t / seconds) % 2
        mid = (n - 1) * (phase if phase <= 1 else 2 - phase)
        out = []
        for i, p in enumerate(points):
            past = max(0.0, abs(i - mid) - half)
            level = max(0.0, 1 - past / reach) ** 2
            out.append(C.OFF if p is None or not level
                       else tuple(c * level for c in color))
        return out
    return effect


# Ready-made scanners (red), for bench.py and demo.py: larson_CENTER_FADE
larson_5_3 = larson()            # the defaults
larson_1_4 = larson(1, 4)
larson_3_4 = larson(3, 4)
larson_1_8 = larson(1, 8)
