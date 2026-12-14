"""Load a show file: the scenes show.py plays, in TOML. See shows/example.toml.

    [[scene]]
    seconds = 60
    InsideTree = "sparkle_flip"                            # an effect, its defaults
    Eaves = { effect = "larson", seconds = 10 }            # an effect with settings
    "N_Cane/Outside" = "red"                               # a color, held steady
    N_FHB = [1, 0.5, 0]                                    # (r, g, b)

load() checks every name, effect, setting and color, so a mistake fails
before anything lights.
"""
import inspect, tomllib
from pathlib import Path
from . import classic, effects
from .colors import COLORS as C

HERE = Path(__file__).resolve().parent.parent   # the repo root
SHOWS = HERE / "shows"


def _effects():
    """{name: effect} for effects.py and classic.py, by bare and module.name."""
    found = {}
    for module in (effects, classic):
        for name, f in vars(module).items():
            if (callable(f) and not name.startswith("_")
                    and getattr(f, "__module__", None) == module.__name__):
                if name in C:
                    raise RuntimeError(f"effect {name!r} has a color's name")
                found.setdefault(name, f)
                found[f"{module.__name__.rpartition('.')[2]}.{name}"] = f   # classic.x, not core.classic.x
    return found


EFFECTS = _effects()


def find(arg, names_only=False):
    """A show file named on the command line: a path (relative to the current
    directory), or a name in shows/ with or without .toml. names_only: only
    a name in shows/ (for names arriving over MQTT)."""
    if names_only:
        stem = arg.removesuffix(".toml")
        for path in sorted(SHOWS.glob("*.toml")):
            if stem.lower() == path.stem.lower():       # MQTT names, any case
                return path.resolve()
        raise SystemExit(f"no show {arg!r} in shows/. " + listing())
    path = Path(arg).expanduser()
    for candidate in (path, SHOWS / path, SHOWS / f"{arg}.toml"):
        if candidate.is_file():
            return candidate.resolve()
    raise SystemExit(f"no show file {arg!r}.\n" + listing())


def names():
    return [p.stem for p in sorted(SHOWS.glob("*.toml"))]


def listing():
    shows = sorted(SHOWS.glob("*.toml"))
    return ("Shows in shows/: " + ", ".join(p.stem for p in shows)
            if shows else "No shows in shows/ yet.")


def _frozen(value):
    """TOML lists -> tuples, so settings stay hashable (classic keys state on them)."""
    if isinstance(value, list):
        return tuple(_frozen(v) for v in value)
    return value


def _is_effect(fx):
    """True for f(t, points); False for a builder like gradfill(direction, colors)."""
    params = list(inspect.signature(fx).parameters)
    return params[:2] == ["t", "points"]


def build(spec):
    """One target's entry -> an effect(t, points). Raises ValueError/TypeError."""
    if isinstance(spec, str):
        if spec in EFFECTS:
            return EFFECTS[spec]
        if spec in C:
            return effects.solid(spec)
        raise ValueError(f"{spec!r} is neither an effect nor a color. Effects: "
                         + ", ".join(n for n in EFFECTS if "." not in n)
                         + ". Colors: " + ", ".join(C))
    if isinstance(spec, list):
        return effects.solid(_frozen(spec))         # (r, g, b)
    if not isinstance(spec, dict):
        raise ValueError(f"an entry is an effect name, a color or a table, not {spec!r}")
    settings = dict(spec)
    name = settings.pop("effect", None)
    if name not in EFFECTS:
        raise ValueError(f"a table needs effect = one of: "
                         + ", ".join(n for n in EFFECTS if "." not in n)
                         + (f" (not {name!r})" if name else ""))
    fx = EFFECTS[name]
    settings = {k: (build(v) if k == "fx" else _frozen(v)) for k, v in settings.items()}
    if hasattr(fx, "chosen"):                       # @tunable: fx(count=6)
        return fx(**settings) if settings else fx
    if _is_effect(fx):
        if settings:
            raise TypeError(f"{name} has no settings")
        return fx
    try:                                            # a builder: gradfill(direction=...)
        inspect.signature(fx).bind(**settings)
    except TypeError as e:
        params = ", ".join(inspect.signature(fx).parameters)
        raise TypeError(f"{name}: {e}; it takes: {params}") from None
    return fx(**settings)


def load(path, names):
    """[(seconds, {target: effect})] from a show file. names: the prop, group
    and sub names from props.toml; "*" is everything not named."""
    with open(path, "rb") as f:
        try:
            cfg = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise SystemExit(f"{path}: {e}")
    extra = set(cfg) - {"scene"}
    if extra:
        raise SystemExit(f"{path}: unknown top-level {', '.join(sorted(extra))}; "
                         "scenes go in [[scene]] tables")
    if not cfg.get("scene"):
        raise SystemExit(f"{path}: no [[scene]] tables")
    names = set(names) | {"*"}
    show, errors = [], []
    for i, table in enumerate(cfg["scene"], 1):
        where = f"{path.name}, scene {i}"
        table = dict(table)
        seconds = table.pop("seconds", None)
        if not isinstance(seconds, (int, float)) or seconds <= 0:
            errors.append(f"{where}: seconds = a number above 0 (got {seconds!r})")
        unknown = set(table) - names
        if unknown:
            errors.append(f"{where}: no prop, group or sub named "
                          + ", ".join(sorted(unknown)))
        scene = {}
        for target, spec in table.items():
            try:
                scene[target] = build(spec)
            except (ValueError, TypeError) as e:
                errors.append(f"{where}, {target}: {e}")
        show.append((seconds, scene))
    if errors:
        raise SystemExit("\n".join(errors))
    return show
