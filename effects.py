"""Effects: (time, points) -> one (r, g, b) per point. Add new ones here."""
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
