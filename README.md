# py-xmas

Holiday pixel shows in Python: effects render to a frame, sent over DDP to a Falcon F48 (original v3, firmware 2.59). No sequencer. Needs Python 3.11+. The standard library covers everything except MQTT, which needs `paho-mqtt` (`pip install -r requirements.txt`).

## Usage

```bash
python3 rig.py              # show port / start channel / pixel table
python3 push_f48.py         # dry run, changes nothing
python3 push_f48.py --push  # back up to backups/, configure F48, verify
python3 show.py default     # play shows/default.toml; Ctrl-C blacks out
python3 show.py default --check   # check a show file without lighting anything
python3 show.py --check     # check every show in shows/
python3 show.py             # with [mqtt]: dark, waits for MQTT "play NAME"
./install-service.sh        # run that as a systemd service (see "Running as a service")
./xmas.sh play christmas    # send it a command (stop, next, ...) via mosquitto_pub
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
subs = {Outside = "1-66", Inside = "67-132"}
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

Add effects to `core/effects.py` or `core/classic.py`; they are then usable by name in show files.

### Show files

`show.py` is only the player: the scenes live in a show file in `shows/`, run as `./show.py NAME` (a name in `shows/`, with or without `.toml`) or `./show.py path/to/file.toml` (relative to the current directory). With no argument it lists the shows. `shows/default.toml` is the show that used to be `SHOW` in `show.py`; `shows/example.toml` explains every kind of entry. `shows/christmas.toml` is the nightly show for the service: tree first, canes at 2.5 s, eaves at 7.273 s (using `delay`).

A show file is TOML, like `props.toml`: a list of `[[scene]]` tables, each with `seconds` and one line per prop, group or sub (`"prop/sub"` and `"*"` in quotes; `"*"` is every prop not named):

```toml
[[scene]]
seconds = 60
"*" = "rainbow"                                          # an effect, its defaults
InsideTree = { effect = "sparkle_flip", count = 6 }      # an effect with settings
"N_Cane/Inside" = "white"                                # a color, held steady
N_FHB = [1, 0.5, 0]                                      # (r, g, b)
Eaves = { effect = "larson", centerpix = 1, fadepix = 4 }
S_Cane = { effect = "gradfill", direction = "up", colors = ["red", "white", "green"] }
```

Scenes play in order, then repeat. An unknown prop, effect, setting or color fails at startup with the scene and line it's in, before anything lights; `--check` does just that check. `demo.py` prints its favorites as `[[scene]]` tables to paste in.

Available: `stripes`, `fill`, `solid(color)`, `gradfill(...)`, `color_wipe`, `theater_chase`, `rainbow`, `theater_chase_rainbow`, `larson(centerpix=5, fadepix=3, seconds=2, color="red")` (Larson/Knight Rider scanner: `centerpix` full-color pixels, `fadepix` fading to black on each side, bouncing when the center's midpoint sits on the end pixel; e.g. `{"S_Eaves": effects.larson(1, 4)}` or `effects.larson(3, 4, 1.5, "blue")`; ready-made `larson_5_3` (the defaults), `larson_1_4`, `larson_3_4`, `larson_1_8`).

### Effect settings

Most effects have settings you can override in a show file. Name the effect for its defaults, or give a table to change some:

```toml
InsideTree = "sparkle_flip"                                       # defaults
InsideTree = { effect = "sparkle_flip", count = 6, max_wait = 2 } # 6 sparkles, shorter waits
joy = { effect = "fill_up", seconds = 2, color = "gold" }
S_Eaves = { effect = "stripes", colors = ["red", "white", "green"] }
```

Settings are keyword-only. A setting ending in `color` takes a name from `core/colors.py` or `[r, g, b]`; one ending in `colors` takes a list of them. A misspelled setting, unknown color or non-number fails when `show.py` starts. In Python the same is `classic.sparkle_flip(count=6)`. On the command line: `./bench.py sparkle_flip:count=6,max_wait=2.5,colors=blue+white`.

To make a new effect tunable, decorate it with `@tunable` (from `core/tune.py`) and put its settings after `*`, numbers first, colors last: `def f(t, points, *, seconds=4, color=C.RED)`. Times are in seconds.

| Effect | Settings (defaults) |
|---|---|
| `effects.stripes` | `width=0.12` (of the prop's 0..1 span), `speed=0.15`, `colors=["red", "white"]`, `direction="diagonal"` (or `"horizontal"`: bands by height, one cane shaft row is 0.0446; or `"vertical"`) |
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

Sparkle settings: `count` is the most sparkles at once, `max_wait` the longest pause before one starts, `numblinks` the most blinks per sparkle (0..numblinks), `blink` seconds on and then off. `larson` (`centerpix`, `fadepix`, `seconds`, `color`), `gradfill` (`direction`, `colors`, `seconds`, `hold`) and `solid` (`color`) take their settings the same way; `delay` and `freeze` take `seconds` and `fx`, the entry they wrap; `blackout` has none.

Named colors live in `core/colors.py`: `from core.colors import COLORS as C` (or `from .colors import COLORS as C` inside `core/`), then `C.RED` in code, or the name `"red"` where a string is handy (gradfill, `bench.py`). Add a color there and it works everywhere.

## MQTT (Node-RED)

`show.py` listens for commands on MQTT when there is an `[mqtt]` table (leave it out, or run `--no-mqtt`, for none). The broker and any credentials go in `secrets.toml`, which is gitignored:

```sh
cp secrets.example.toml secrets.toml && chmod 600 secrets.toml   # then edit it
```

```toml
[mqtt]
host = "localhost"                 # the broker
port = 1883
username = "xmas"                  # if the broker wants one; "" for none
password = "..."
# client_id = "py-xmas"              # MQTT client ID; default py-xmas-show-<pid>
# topic = "cmnd/show"        # commands to show.py (default)
# status_topic = "stat/show"  # show.py's state, retained; "" for none
# before_play / after_stop / power_wait: see "Switching the XMAS outlets"
```

`[mqtt]` may also appear in `props.toml` for the shareable keys (topics); `secrets.toml` wins key by key, and `username`/`password` in `props.toml` are refused. `XMAS_SECRETS=/path/to/file` reads another file instead of `./secrets.toml` (for a systemd service, say).

### Switching the XMAS outlets

`before_play` messages go out before a show lights from dark (then `show.py` waits `power_wait` seconds for the supplies to come up); `after_stop` messages go out after it blacks out, on `stop`, `quit`, Ctrl-C or `systemctl stop`. Not sent when `play` switches from one show to another. Put them in `[mqtt]` in `secrets.toml` (or `props.toml`, they hold no credentials):

```toml
before_play = [
  { topic = "cmnd/xmas1/POWER", payload = "ON" },
  { topic = "cmnd/xmas2/POWER", payload = "ON" },
]
after_stop = [
  { topic = "cmnd/xmas1/POWER", payload = "OFF" },
  { topic = "cmnd/xmas2/POWER", payload = "OFF" },
]
power_wait = 2        # seconds; the default
```

Each is QoS 1, not retained (add `retain = true` to one if your device wants it).

### Commands

Two ways to send one, use either: the whole command as the payload on `topic` (default `cmnd/show`), e.g. `play christmas`, or the command word as a subtopic with the rest as the payload, e.g. `christmas` on `cmnd/show/play` (an empty payload for `stop`, `next`, `quit`). The command word may be any case.

| Command | Does |
|---|---|
| `play NAME` (or `start NAME`) | play `shows/NAME.toml` from scene 1, rereading the file; switches show if one is playing |
| `play` | the last show again, from scene 1 (rereads the file); an error if none has played |
| `stop` | black out, free the sender lock (so `bench.py` can run), `after_stop`; keeps listening |
| `next` | the next scene |
| `scene N` | jump to scene N (from 1); starts playing if stopped |
| `status` | publish the status again |
| `quit` | black out, `after_stop`, exit 0 (a systemd service stays down) |

Over MQTT, `play` takes only names in `shows/`, not paths. A bad name or a broken show file is logged and reported in the status (`"error"`), and whatever was playing keeps playing. Unknown commands are logged and ignored, and so is a retained message (an old command left on the broker). New commands: a `cmd_` method on `Player` and a line in `COMMANDS`, in `show.py`.

### Status

JSON on `status_topic` (default `stat/show`), retained, published at every change of state, show or scene:

```json
{"state": "running", "show": "christmas", "scene": 1, "scenes": 3,
 "shows": ["christmas", "default", "example"], "pid": 1234}
```

`state` is `starting`, `running`, `stopped` (dark, lock free) or `offline` (the process died without saying; the broker's will). `error` appears when the last `play` failed. `shows` lists `shows/`, handy for a Node-RED dropdown.

If the broker is down at startup or drops later, the show plays on and `show.py` retries in the background (every 1 to 30 s), logging the outage once.

## Running as a service (systemd)

`install-service.sh` writes `/etc/systemd/system/py-xmas.service`, which runs `show.py` with no show: it starts dark at boot and plays whatever MQTT `play NAME` asks for. It uses the python of the active venv, enables the service at boot and starts it. It checks every show and the `[mqtt]` settings first, and refuses to install if a show is broken or there is no MQTT. As root, in the repo folder, with the venv active:

```sh
./install-service.sh               # install and start
./install-service.sh --remove      # stop and uninstall
```

It points `XMAS_SECRETS` at `./secrets.toml` (or at `$XMAS_SECRETS` if you set it when installing). Then:

```sh
systemctl status py-xmas           # running? last log lines
journalctl -u py-xmas -f           # follow the log
systemctl stop py-xmas             # black out, outlets off (after_stop), exit
systemctl start py-xmas            # dark, listening
systemctl restart py-xmas          # after editing show.py, props.toml or secrets.toml
systemctl disable py-xmas          # don't start at boot
```

Editing a show file needs no restart: MQTT `play NAME` rereads it. A crash restarts the service after 5 s; `quit` over MQTT exits cleanly and it stays down until `systemctl start`. While the service is stopped over MQTT (`stop`), `bench.py` and `demo.py` can use the F48; while it is playing they say it is busy. Run the install again after moving the repo or the venv.

## Brightness and gamma

- `BRIGHTNESS` in `core/lights.py` is the default `maxbrite` for props that don't set one.
- F48 ports are set to 100% brightness, gamma 1.0, on its Output Settings page. `push_f48.py` keeps those values.
- Only the two rainbow effects apply gamma (2.6).

## Other files

Scripts you run are in the top folder (`show.py`, `bench.py`, `demo.py`, `push_f48.py`, `rig.py`, `xmas.sh`, `install-service.sh`); the library they share is `core/`, which you never run directly.

| File | Purpose |
|---|---|
| `rig.py` | Prints the port / start channel / pixel table to enter on the F48 |
| `xmas.sh` | `./xmas.sh play NAME`, `./xmas.sh stop`: MQTT commands via `mosquitto_pub`, broker from `secrets.toml` |
| `install-service.sh` | Installs `show.py` as the systemd service `py-xmas` |
| `core/effects.py`, `core/classic.py` | The effects (see "Effects and scenes") |
| `core/lights.py` | DDP sender, sender lock, `FPS`, `BRIGHTNESS` |
| `core/colors.py` | Named colors (`COLORS.RED`, `COLORS["red"]`) |
| `core/tune.py` | `@tunable`: effect settings overridable from show files |
| `core/showfile.py` | Loads and checks show files |
| `core/remote.py` | MQTT for `show.py` |
| `core/localcfg.py` | Reads `secrets.toml` (gitignored; template `secrets.example.toml`) |
| `core/rig.py` | Loads `props.toml` and models |
| `core/xmodel2csv.py` | xmodel parser; also `python3 -m core.xmodel2csv models/joy.xml` |
| `tools/xmodel_viewer.py` | Draws a model's grid with pixel numbers (`./tools/xmodel_viewer.py models/joy.xml`) |
| `docs/` | `ddp-spec.html` (saved copy of the DDP spec) and `ddp-notes.md` (how `core/lights.py` uses it) |

## Version 2

- Per-prop placement and real size in yard coordinates.
