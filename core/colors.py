"""Named colors, in one place. Every script takes its colors from here.

    from core.colors import COLORS as C    # the scripts use the short name C
    C.RED                   -> (1, 0, 0)
    C["red"]                -> the same; names are case-insensitive
    "orange" in C           -> True
    C.names()               -> ["off", "white", "red", ...]

Colors are (r, g, b) with each channel 0..1, the form every effect returns.
To add a color, add one line to the class body; it is then usable by name
everywhere, including gradfill and bench.py on the command line.
"""


class Colors:
    OFF = (0, 0, 0)
    WHITE = (1, 1, 1)
    RED = (1, 0, 0)
    GREEN = (0, 1, 0)
    BLUE = (0, 0, 1)
    YELLOW = (1, 1, 0)
    ORANGE = (0.3, 0.15, 0)
    PURPLE = (0.5, 0, 1)

    # More common colors. Pixels show green and blue stronger than a screen
    # does, so warm colors here use less green than their web/CSS values.
    # Not yet checked on the props; tune by eye and edit here.
    CYAN = (0, 1, 1)
    MAGENTA = (1, 0, 1)
    PINK = (1, 0.15, 0.3)
    HOT_PINK = (1, 0, 0.4)
    CRIMSON = (1, 0, 0.08)
    AMBER = (1, 0.35, 0)
    GOLD = (1, 0.5, 0)
    LIME = (0.5, 1, 0)
    MINT = (0.2, 1, 0.4)
    TEAL = (0, 0.5, 0.4)
    SKY_BLUE = (0.2, 0.5, 1)
    ICE_BLUE = (0.4, 0.7, 1)
    NAVY = (0, 0, 0.3)
    VIOLET = (0.6, 0, 1)
    LAVENDER = (0.5, 0.3, 1)
    WARM_WHITE = (1, 0.6, 0.25)     # incandescent-like
    COOL_WHITE = (0.8, 0.9, 1)

    # Half brightness, for theater_chase (strandtest's 127 of 255)
    DIM_WHITE = (0.5, 0.5, 0.5)
    DIM_RED = (0.5, 0, 0)
    DIM_BLUE = (0, 0, 0.5)

    # The Arduino eaves sketch's orange, 0x4D2600; one step brighter than ORANGE
    ARDUINO_ORANGE = (0x4D / 255, 0x26 / 255, 0)

    def names(self):
        """Lowercase names, in the order defined above."""
        return [k.lower() for k in vars(Colors) if k.isupper()]

    def __getitem__(self, name):
        if name not in self:
            raise KeyError(f"no color {name!r}; known: {', '.join(self.names())}")
        return getattr(Colors, name.upper())

    def __contains__(self, name):
        return isinstance(name, str) and name.lower() in self.names()

    def __iter__(self):
        return iter(self.names())

    def __setattr__(self, name, value):
        raise AttributeError("colors are fixed; add new ones in colors.py")


COLORS = Colors()
