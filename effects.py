"""Effects: (time, points) -> one (r, g, b) per point. Add new ones here."""
import colorsys

RED, WHITE, OFF = (1, 0, 0), (1, 1, 1), (0, 0, 0)


def stripes(t, points):
    return [OFF if p is None else
            RED if (p[0] + p[1] + t * 0.15) % 0.24 < 0.12 else WHITE
            for p in points]


def fill(t, points):
    """Fill from the bottom of each prop over 4 seconds."""
    low = max(p[1] for p in points if p)
    high = min(p[1] for p in points if p)
    level = low - (t % 4) / 4 * (low - high)
    return [RED if p and p[1] >= level else OFF for p in points]


# Ported from the strandtest sketch in Adafruit_NeoPixel, same timing and colors.
# These follow wiring order (pixel index), not the prop's shape.
STEP = 0.05  # seconds per wipe pixel / chase step


def _hue(h):
    """Hue 0..1 (wraps) to RGB, gamma 2.6 like the library's gamma32()."""
    return tuple(c ** 2.6 for c in colorsys.hsv_to_rgb(h % 1, 1, 1))


def color_wipe(t, points):
    """Red, then green, then blue, each wiping over the last."""
    colors = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
    n = len(points)
    wipe, done = divmod(int(t / STEP), n)
    new = colors[wipe % 3]
    old = colors[(wipe - 1) % 3] if wipe else OFF
    return [new if i <= done else old for i in range(n)]


def theater_chase(t, points):
    """Marquee: every third pixel; half-bright white, red, blue (1.5 s each)."""
    step = int(t / STEP)
    color = [(0.5, 0.5, 0.5), (0.5, 0, 0), (0, 0, 0.5)][step // 30 % 3]
    return [color if i % 3 == step % 3 else OFF for i in range(len(points))]


def rainbow(t, points):
    """One color wheel along the prop, rotating every 2.56 s."""
    n = len(points)
    return [_hue(t / 2.56 + i / n) for i in range(n)]


def theater_chase_rainbow(t, points):
    """Marquee whose colors drift around the wheel (once per 90 steps)."""
    step, n = int(t / STEP), len(points)
    return [_hue(step / 90 + i / n) if i % 3 == step % 3 else OFF
            for i in range(n)]
