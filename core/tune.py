"""Effects whose settings show files (and bench.py) can override.

    @tunable
    def sparkle_flip(t, points, *, count=2, max_wait=5, color=C.WHITE): ...

    classic.sparkle_flip                 # a plain effect, the defaults
    classic.sparkle_flip(count=6)        # the same effect with count=6
    classic.sparkle_flip(count=6)(max_wait=2)   # overrides stack

Settings are the keyword-only parameters after `*`; their defaults are the
effect's normal behavior. A setting named *color takes a color name or
(r, g, b); one named *colors takes a list of them. Call with keywords only to get a new effect;
call with (t, points) to render a frame, as with any effect. A misspelled
setting fails when show.py starts, not halfway through the show.
"""
import functools, inspect, typing
from .colors import COLORS as C


def rgb(color):
    """A color name from colors.py ("white") or an (r, g, b) tuple -> (r, g, b)."""
    if isinstance(color, str):
        if color not in C:
            raise ValueError(f"unknown color {color!r}; pick from: " + ", ".join(C))
        return C[color]
    rgb = tuple(color)
    if len(rgb) != 3:
        raise ValueError(f"a color is a name or (r, g, b), not {color!r}")
    return rgb


def rgbs(colors):
    """A list of color names or (r, g, b) tuples -> list of (r, g, b)."""
    if isinstance(colors, str):
        raise ValueError(f"give a list of colors, e.g. ({colors!r}, ...)")
    return [rgb(c) for c in colors]


def settings(fx):
    """{name: default} for an effect's settings ({} if it has none)."""
    fx = getattr(fx, "__wrapped__", fx)
    return {k: p.default for k, p in inspect.signature(fx).parameters.items()
            if p.kind is p.KEYWORD_ONLY}


def choices(fx):
    """{name: allowed values} for settings annotated Literal["a", "b", ...]."""
    fx = getattr(fx, "__wrapped__", fx)
    return {k: typing.get_args(p.annotation)
            for k, p in inspect.signature(fx).parameters.items()
            if typing.get_origin(p.annotation) is typing.Literal}


def tunable(fx):
    defaults = settings(fx)
    allowed = choices(fx)

    def make(chosen):
        @functools.wraps(fx)
        def effect(*args, **overrides):
            unknown = set(overrides) - set(defaults)
            if unknown:
                raise TypeError(f"{fx.__name__} has no setting {', '.join(sorted(unknown))}; "
                                f"it has: {', '.join(defaults) or 'none'}")
            if not args:                        # effect(count=6): a new effect
                for k, v in overrides.items():  # a bad value fails now, not mid-show
                    try:
                        if k.endswith("colors"):
                            rgbs(v)
                        elif k.endswith("color"):
                            rgb(v)
                    except ValueError as e:
                        raise ValueError(f"{fx.__name__}: {k}: {e}") from None
                    if (isinstance(defaults[k], (int, float))
                          and not isinstance(v, (int, float))):
                        raise TypeError(f"{fx.__name__}: {k} must be a number, not {v!r}")
                    if k in allowed and v not in allowed[k]:
                        raise ValueError(f"{fx.__name__}: {k} must be one of "
                                         f"{', '.join(map(repr, allowed[k]))}, not {v!r}")
                return make({**chosen, **overrides})
            return fx(*args, **{**chosen, **overrides})     # effect(t, points)
        effect.chosen = dict(chosen)            # the overrides, for display
        return effect
    return make({})


def parse(effect, text):
    """bench.py's "count=6,colors=blue+white" -> effect(count=6, colors=("blue", "white"))."""
    overrides = {}
    for item in filter(None, text.split(",")):
        key, eq, value = item.partition("=")
        if not eq:
            raise ValueError(f"{effect.__name__}: {item!r}: write setting=value")
        if key.endswith("colors"):
            value = tuple(value.split("+"))
        else:
            for kind in (int, float):
                try:
                    value = kind(value)
                    break
                except ValueError:
                    pass
        overrides[key] = value
    return effect(**overrides)
