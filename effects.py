"""Effects: (time, points) -> one (r, g, b) per point. Add new ones here."""
import colorsys
from colors import COLORS as C


def stripes(t, points):
    return [C.OFF if p is None else
            C.RED if (p[0] + p[1] + t * 0.15) % 0.24 < 0.12 else C.WHITE
            for p in points]


def _flat_fallback(points, axis):
    """A straight string (no model) has every v at 0, so a fill along v would
    light everything at once; use the other axis when this one has no spread."""
    values = [p[axis] for p in points if p]
    return 1 - axis if values and min(values) == max(values) else axis


def _fill(t, points, axis, backwards):
    """Fill each prop with red over 4 seconds along axis 0 (u) or 1 (v)."""
    axis = _flat_fallback(points, axis)
    values = [p[axis] for p in points if p]
    low, high = min(values), max(values)
    span = (high - low) or 1
    done = (t % 4) / 4
    return [C.RED if p and ((high - p[axis]) if backwards
                          else (p[axis] - low)) / span <= done else C.OFF
            for p in points]


def fill_up(t, points):
    return _fill(t, points, 1, True)        # v points down


def fill_down(t, points):
    return _fill(t, points, 1, False)


def fill_ltr(t, points):
    return _fill(t, points, 0, False)


def fill_rtl(t, points):
    return _fill(t, points, 0, True)


fill = fill_up      # old name, still works


def solid(color):
    """Build a steady single-color effect. color: a name from colors.py
    ("white") or an (r, g, b) tuple, e.g. solid(C.WHITE)."""
    rgb = C[color] if isinstance(color, str) else tuple(color)
    if len(rgb) != 3:
        raise ValueError(f"solid needs a color name or (r, g, b), not {color!r}")

    def effect(t, points):
        return [C.OFF if p is None else rgb for p in points]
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


def color_wipe(t, points):
    """Red, then green, then blue, each wiping over the last."""
    colors = [C.RED, C.GREEN, C.BLUE]
    n = len(points)
    wipe, done = divmod(int(t / STEP), n)
    new = colors[wipe % 3]
    old = colors[(wipe - 1) % 3] if wipe else C.OFF
    return [new if i <= done else old for i in range(n)]


def theater_chase(t, points):
    """Marquee: every third pixel; half-bright white, red, blue (1.5 s each)."""
    step = int(t / STEP)
    color = [C.DIM_WHITE, C.DIM_RED, C.DIM_BLUE][step // 30 % 3]
    return [color if i % 3 == step % 3 else C.OFF for i in range(len(points))]


def rainbow(t, points):
    """One color wheel along the prop, rotating every 2.56 s."""
    n = len(points)
    return [_hue(t / 2.56 + i / n) for i in range(n)]


def theater_chase_rainbow(t, points):
    """Marquee whose colors drift around the wheel (once per 90 steps)."""
    step, n = int(t / STEP), len(points)
    return [_hue(step / 90 + i / n) if i % 3 == step % 3 else C.OFF
            for i in range(n)]


def larson(centerpix=5, fadepix=3, seconds=2, color="red"):
    """Build a Larson (Knight Rider) scanner: `centerpix` full-color pixels with
    `fadepix` pixels fading to black on each side. color: a name from colors.py
    or an (r, g, b) tuple. The center runs end to end and back, one pass per
    `seconds`, bouncing when its outer edge lands on the end pixel, so the
    whole center stays on the string. It moves between pixels smoothly, so it
    suits any length; a prop shorter than the center just stays lit. Follows wiring order (pixel index).
    In show.py: {"S_Eaves": effects.larson(1, 4)}."""
    rgb = C[color] if isinstance(color, str) else tuple(color)
    half = (centerpix - 1) / 2       # center pixels each side of the midpoint
    reach = fadepix + 1              # the first dark pixel, counted from the center's edge

    def effect(t, points):
        n = len(points)
        phase = (t / seconds) % 2
        low = min(half, (n - 1) / 2)                 # the midpoint's travel
        mid = low + (n - 1 - 2 * low) * (phase if phase <= 1 else 2 - phase)
        out = []
        for i, p in enumerate(points):
            past = max(0.0, abs(i - mid) - half)
            level = max(0.0, 1 - past / reach) ** 2
            out.append(C.OFF if p is None or not level
                       else tuple(c * level for c in rgb))
        return out
    return effect


# Ready-made scanners (red), for bench.py and demo.py: larson_CENTER_FADE
larson_5_3 = larson()            # the defaults
larson_1_4 = larson(1, 4)
larson_3_4 = larson(3, 4)
larson_1_8 = larson(1, 8)
