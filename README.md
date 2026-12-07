# py-xmas

Holiday pixel shows in Python: effects render to a frame, sent over DDP to a Falcon F48 (original v3, firmware 2.59). No sequencer. Needs Python 3.11+, standard library only.

## Usage

```bash
python3 rig.py              # show port / start channel / pixel table
python3 push_f48.py         # dry run, changes nothing
python3 push_f48.py --push  # back up to backups/, configure F48, verify
python3 show.py             # run the show; Ctrl-C blacks out
python3 bench.py [red|green|blue|white|chase]   # test InsideTree only (the default prop; rig.DEFAULT_PROP)
python3 bench.py N_Cane/Inside white N_Cane/Outside sparkle_flip   # a mode per prop/sub
python3 demo.py -t 15 joy 'cane*'               # every effect, 15 s each, on matching props
```

Only one of `show.py`, `bench.py`, `demo.py` (or anything else that opens `lights.DDP`) can send at a time: the first holds a lock on `/tmp/py-xmas.lock`, and a second one exits at once naming the first, e.g. `show.py (PID 1234) is already sending to the F48`. `cat /tmp/py-xmas.lock` shows who holds it; the file is emptied when that script exits (except after `kill -9`, which leaves the last name, but the lock itself goes away when the process ends, however it ends, so it never goes stale). Listings, `--help` and `push_f48.py` don't take it. After changing ports, order or pixel counts in `props.toml`, push again.

## props.toml

```toml
f48_ip = "10.35.9.10"      # the F48's existing address; not set by push_f48.py

[[prop]]
name = "cane_left"         # unique
port = 1                   # 1-48
model = "models/cane50.xml"
mirror = true              # optional: flip left/right

[[prop]]
name = "bench"
port = 45
pixels = 100               # no model: straight string
```

Props sharing a port are daisy-chained in file order, nearest the controller first.

Null pixels take up a slot in the string but stay dark, and effects never see them: an f-amp, pixels you skip, or a gap between chained props. `nulls` is a list of `[start, count]` runs, any number, anywhere; `start` is the 0-based pixel in the prop's own string, counting the nulls themselves. The string is the lit pixels (`pixels` or the model) plus all the nulls. A `[[prop.null]]` table under a prop adds `count` dark pixels after its last lit one, the usual way to span the distance to the next prop on the port.

```toml
[[prop]]
name = "joy"
port = 7
model = "models/joy.xml"
nulls = [[0, 1], [40, 2]]  # optional: f-amp first; pixels 40-41 dark

[[prop.null]]              # 2 dark pixels after joy's last lit one
count = 2
```

A sub is part of a prop, targeted as `"prop/sub"` in show, demo and bench. Effects see only its pixels, rescaled to fill 0..1, and the rest of the prop is left alone, so two subs of one prop can run different effects. It uses the prop's `maxbrite` and `balance`. Ranges use xLights syntax (1-based, `"1-10,15,30-20"`; a backwards range runs backwards). A model's own `<subModel type="ranges">` entries are read automatically; `subs` adds to or replaces them. In show.py a named sub is drawn after its prop, so the prop (or `"*"`) covers the rest.

```toml
[[prop]]
name = "S_Cane"
port = 1
model = "models/coro_cane.xml"
subs = {Inside = "1-66", Outside = "67-132"}
```

A group plays several props as one, so an effect runs across all of them. Members sit side by side, left to right in `members` order, bottoms lined up, one pixel spacing apart, and are scaled together like one model. A modeled member keeps its shape (with its own `mirror`); a straight string is a horizontal line. Each model is scaled to its own size first, so members come out about the same size whatever their real size. Index-based effects run in `members` order. `reverse` flips a member's pixel order; a straight string's line follows that order, and a model keeps its shape (use `mirror` to flip it). Each member keeps its own `maxbrite` and `balance`, and still works on its own by name.

```toml
[[group]]
name = "Eaves"
members = ["N_Eaves", "S_Eaves"]   # in order along the line
reverse = ["N_Eaves"]                  # members wired the other way
```

## Models

xLights `.xmodel` files, saved in `models/` as `.xml`. A `.csv` of `index,u,v` also works.

## Effects and scenes

An effect is `f(t, points) -> [(r, g, b), ...]`, one per point, values 0..1. `points` are `(u, v)` in wiring order, per prop or group, lit pixels only, with `v` pointing down; an entry can be `None`.

Add effects to `effects.py`, then list scenes in `show.py`:

```python
SHOW = [
    (20, {"*": effects.stripes}),                        # (seconds, {prop or "*": effect})
    (10, {"joy": effects.fill, "*": effects.rainbow}),
    (60, {"N_Cane/Outside": effects.rainbow, "N_Cane/Inside": C.WHITE}),
]
```

A plain color in place of an effect holds steady: `C.WHITE`, `"white"` or `(1, 0.5, 0)`. In code, `effects.solid(C.WHITE)` builds the same effect.

Available: `stripes`, `fill`, `solid(color)`, `gradfill(...)`, `color_wipe`, `theater_chase`, `rainbow`, `theater_chase_rainbow`, `larson(centerpix=5, fadepix=3, seconds=2, color="red")` (Larson/Knight Rider scanner: `centerpix` full-color pixels, `fadepix` fading to black on each side, bouncing when the center's midpoint sits on the end pixel; e.g. `{"S_Eaves": effects.larson(1, 4)}` or `effects.larson(3, 4, 1.5, "blue")`; ready-made `larson_5_3` (the defaults), `larson_1_4`, `larson_3_4`, `larson_1_8`).

### Effect settings

Most effects have settings you can override from `show.py`. Name the effect bare for its defaults, or call it with keywords to change some:

```python
(60, {"InsideTree": classic.sparkle_flip}),                          # defaults
(60, {"InsideTree": classic.sparkle_flip(count=6, max_wait=2)}),     # 6 sparkles, shorter waits
(60, {"joy": effects.fill_up(seconds=2, color="gold")}),
(60, {"S_Eaves": effects.stripes(colors=["red", "white", "green"])}),
```

Settings are keyword-only. A setting ending in `color` takes a name from `colors.py` or `(r, g, b)`; one ending in `colors` takes a list of them. A misspelled setting, unknown color or non-number fails when `show.py` starts. On the command line: `./bench.py sparkle_flip:count=6,max_wait=2.5,colors=blue+white`.

To make a new effect tunable, decorate it with `@tunable` (from `tune.py`) and put its settings after `*`, numbers first, colors last: `def f(t, points, *, seconds=4, color=C.RED)`. Times are in seconds.

| Effect | Settings (defaults) |
|---|---|
| `effects.stripes` | `width=0.12` (of the prop's 0..1 span), `speed=0.15`, `colors=["red", "white"]` |
| `effects.fill_up`, `fill_down`, `fill_ltr`, `fill_rtl` (`fill` = `fill_up`) | `seconds=4`, `color="red"` |
| `effects.color_wipe` | `step=0.05` (per pixel), `colors=["red", "green", "blue"]` |
| `effects.theater_chase` | `step=0.05`, `spacing=3`, `steps_per_color=30`, `colors=["dim_white", "dim_red", "dim_blue"]` |
| `effects.rainbow` | `seconds=2.56` (per turn), `wheels=1` (along the prop) |
| `effects.theater_chase_rainbow` | `step=0.05`, `spacing=3`, `drift_steps=90` |
| `classic.wipe_inward` | `step=0.025`, `hold=0.5` |
| `classic.confetti` | `interval=0.005` |
| `classic.sparkle` | `swap=2.5`, `count=8`, `max_wait=1.0`, `numblinks=5`, `blink=0.05`, `colors=["red", "green"]`, `sparkle_color="white"` |
| `classic.sparkle_rainbow` | `count=3`, `max_wait=2.5`, `numblinks=5`, `blink=0.05`, `step=0.024`, `sparkle_color="white"` |
| `classic.holiday_colors` | `colors=["red", "blue", "arduino_orange", "green", "white"]` |
| `classic.rainbow_chase` | `step=0.024` (one turn is 256 steps) |
| `classic.random_fade` | `fade=1.4`, `hold=0.25` |
| `classic.red_green_flip` | `interval=0.025`, `colors=["red", "green"]` |
| `classic.sparkle_flip` | `count=2`, `max_wait=5`, `numblinks=4`, `blink=0.05`, `interval=0.025`, `colors=["red", "green"]`, `sparkle_color="white"` |

Sparkle settings: `count` is the most sparkles at once, `max_wait` the longest pause before one starts, `numblinks` the most blinks per sparkle (0..numblinks), `blink` seconds on and then off. `larson`, `gradfill`, `solid`, `delay` and `freeze` already take their settings as arguments; `blackout` has none.

Named colors live in `colors.py`: `from colors import COLORS as C`, then `C.RED` in code, or the name `"red"` where a string is handy (gradfill, `bench.py`). Add a color there and it works everywhere.

## Brightness and gamma

- `BRIGHTNESS` in `lights.py` is the default `maxbrite` for props that don't set one.
- F48 ports are set to 100% brightness, gamma 1.0, on its Output Settings page. `push_f48.py` keeps those values.
- Only the two rainbow effects apply gamma (2.6).

## Other files

| File | Purpose |
|---|---|
| `lights.py` | DDP sender, sender lock, `FPS`, `BRIGHTNESS` (a library; nothing to run) |
| `colors.py` | Named colors (`COLORS.RED`, `COLORS["red"]`) |
| `tune.py` | `@tunable`: effect settings overridable from `show.py` |
| `rig.py` | Loads `props.toml` and models |
| `xmodel2csv.py` | xmodel parser; also a CLI converter |
| `mm_f48.py` | MariMapper camera-mapping backend (untested on hardware) |

## Version 2

- Per-prop placement and real size in yard coordinates.
