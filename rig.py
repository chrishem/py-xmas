#!/usr/bin/env python3
"""Load props.toml, build the pixel layout, print what to enter on the F48."""
import csv, fnmatch, signal, sys, time, tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
import lights
from xmodel2csv import convert

HERE = Path(__file__).resolve().parent
DEFAULT_PROP = "InsideTree"   # bench.py and demo.py, when no prop is named


@dataclass
class Prop:
    name: str
    port: int
    points: list      # [(u, v) or None] in wiring order; 0..1, v is DOWN
    start: int = 0    # first pixel in the DDP buffer
    maxbrite: float = lights.BRIGHTNESS   # ceiling, 0..1 of full output
    balance: tuple = (1, 1, 1)   # per-channel R, G, B scale, for white balance
    nulls: tuple = ()     # ((start, count), ...) dark pixels; start is the
                          # 0-based pixel in the prop's string, nulls counted
    modeled: bool = False # points come from a model, not a straight string

    @property
    def size(self):
        """Pixels this prop takes in the string, nulls included."""
        return len(self.points) + sum(n for _, n in self.nulls)

    def slot(self, i):
        """Pixel in the prop's string of lit pixel (point) i."""
        for start, count in self.nulls:
            if start <= i:
                i += count
        return i

    def scale(self, colors):
        """Effect colors (0..1) -> bytes, never above maxbrite, balanced."""
        return bytes(int(min(max(c, 0), 1) * k * self.maxbrite * 255)
                     for rgb in colors for c, k in zip(rgb, self.balance))

    def encode(self, colors):
        """Effect colors (0..1), one per point -> bytes for the whole prop,
        nulls dark."""
        data = self.scale(colors)
        for start, count in self.nulls:      # ascending, so starts line up
            data = data[:start * 3] + bytes(count * 3) + data[start * 3:]
        return data

    def write(self, buf, colors):
        data = self.encode(colors)
        buf[self.start * 3:self.start * 3 + len(data)] = data


@dataclass
class Group:
    """Several props played as one prop, side by side in a row (see row()).
    Effects see one point per lit pixel, in members order; each member keeps
    its own maxbrite and balance."""
    name: str
    members: list     # [(Prop, reversed)] in line order
    points: list

    def write(self, buf, colors):
        i = 0
        for prop, backwards in self.members:
            part = list(colors[i:i + len(prop.points)])
            i += len(prop.points)
            prop.write(buf, part[::-1] if backwards else part)


def normalize(raw, count):
    """{index: (u, v)} -> list scaled to 0..1, keeping the aspect ratio."""
    u0 = min(u for u, v in raw.values())
    v0 = min(v for u, v in raw.values())
    span = max(max(u - u0, v - v0) for u, v in raw.values()) or 1
    return [((raw[i][0] - u0) / span, (raw[i][1] - v0) / span)
            if i in raw else None for i in range(count)]


@dataclass
class Sub:
    """Part of a prop (xLights-style submodel), targeted as "prop/sub".
    Effects see only its pixels, rescaled to fill 0..1; the rest of the
    prop is left as it is. Uses the prop's maxbrite and balance."""
    name: str
    prop: Prop
    indices: list     # 0-based points of the prop, in sub order
    points: list

    def write(self, buf, colors):
        p = self.prop
        for i, data in zip(self.indices, (p.scale([c]) for c in colors)):
            at = (p.start + p.slot(i)) * 3
            buf[at:at + 3] = data


def parse_ranges(text):
    """xLights ranges "1-3,7,10-8" (1-based nodes) -> 0-based indices."""
    out = []
    for part in filter(None, (x.strip() for x in text.split(","))):
        a, _, b = part.partition("-")
        a, b = int(a), int(b or a)
        out += range(a - 1, b - 2 if b < a else b, -1 if b < a else 1)
    return out


def model_subs(spec):
    """{sub name: ranges} from the model's <subModel type="ranges"> entries."""
    path = HERE / spec.get("model", "")
    if path.suffix != ".xml":
        return {}
    subs = {}
    for el in ET.parse(path).getroot().iter():
        if el.tag.lower() == "submodel" and el.get("type", "ranges") == "ranges":
            lines = sorted((k for k in el.attrib if k.startswith("line")),
                           key=lambda k: int(k[4:] or 0))
            subs[el.get("name")] = ",".join(el.get(k) for k in lines)
    return subs


def load_subs(prop, spec):
    """Model subModels, then props.toml subs={name="ranges"} (which win)."""
    subs = model_subs(spec) | spec.get("subs", {})
    out = []
    for sub, text in subs.items():
        try:
            idx = list(dict.fromkeys(parse_ranges(text)))
        except ValueError:
            raise SystemExit(f"{prop.name}/{sub}: bad ranges {text!r}")
        bad = [i + 1 for i in idx if not 0 <= i < len(prop.points)]
        if bad or not idx:
            raise SystemExit(f"{prop.name}/{sub}: pixels {bad or 'none'} not in "
                             f"1-{len(prop.points)}")
        pts = [prop.points[i] for i in idx]
        out.append(Sub(f"{prop.name}/{sub}", prop, idx,
                       normalize({j: p for j, p in enumerate(pts) if p}, len(pts))
                       if any(pts) else pts))
    return out


def load_points(spec):
    if "model" not in spec:
        n = spec["pixels"]
        return [(i / max(n - 1, 1), 0.0) for i in range(n)]
    path = HERE / spec["model"]
    if path.suffix == ".csv":
        with open(path) as f:
            raw = {int(r["index"]): (float(r["u"]), float(r["v"]))
                   for r in csv.DictReader(f)}
    else:
        raw = {i: (u, v) for i, u, v in convert(ET.parse(path).getroot())}
    # a camera map can miss pixels, so "pixels" can state the true count
    return normalize(raw, spec.get("pixels", max(raw) + 1))


def load(config=HERE / "props.toml"):
    with open(config, "rb") as f:
        cfg = tomllib.load(f)
    props, names, subs = [], set(), []
    for spec in cfg["prop"]:
        name, port = spec["name"], spec["port"]
        if name in names:
            raise ValueError(f"duplicate prop name: {name}")
        if not 1 <= port <= 48:
            raise ValueError(f"{name}: port must be 1-48")
        names.add(name)
        points = load_points(spec)
        if spec.get("mirror"):
            right = max(p[0] for p in points if p)
            points = [p and (right - p[0], p[1]) for p in points]
        maxbrite = spec.get("maxbrite", lights.BRIGHTNESS)
        if not 0 <= maxbrite <= 1:
            raise SystemExit(f"{name}: maxbrite must be 0 to 1, got {maxbrite}")
        balance = tuple(spec.get("balance", (1, 1, 1)))
        if len(balance) != 3 or not all(0 <= k <= 1 for k in balance):
            raise SystemExit(f"{name}: balance must be three values from 0 to 1")
        nulls = load_nulls(name, spec.get("nulls", []), spec.get("null", []),
                           len(points))
        props.append(Prop(name, port, points, maxbrite=maxbrite, balance=balance,
                          nulls=nulls,
                          modeled="model" in spec))
        subs += load_subs(props[-1], spec)
    props.sort(key=lambda p: p.port)     # stable: keeps chain order
    offset = 0
    for p in props:
        p.start, offset = offset, offset + p.size
    # virtual targets: groups, then subs ("prop/sub")
    return cfg["f48_ip"], props, load_groups(cfg, props) + subs


def load_nulls(name, spec, after, lit):
    """nulls=[[start, count], ...] plus [[prop.null]] count=N entries (dark
    pixels after the prop) -> sorted tuple, checked to fit the string."""
    try:
        nulls = sorted((int(s), int(n)) for s, n in spec)
        tail = sum(int(n["count"]) for n in after)
    except (TypeError, ValueError, KeyError):
        raise SystemExit(f"{name}: nulls must be [[start, count], ...] and "
                         "each [[prop.null]] needs count")
    if after:
        if tail < 1:
            raise SystemExit(f"{name}: [[prop.null]] count must be 1 or more")
        nulls.append((lit + sum(n for _, n in nulls), tail))
    end = 0                      # first pixel after the previous run
    for start, count in nulls:
        if count < 1 or start < end:
            raise SystemExit(f"{name}: nulls {[start, count]} overlaps another"
                             " run or has a count under 1")
        end = start + count
    size = lit + sum(n for _, n in nulls)
    if nulls and nulls[-1][0] + nulls[-1][1] > size:
        raise SystemExit(f"{name}: nulls run past the end of its "
                         f"{size}-pixel string")
    return tuple(nulls)


def load_groups(cfg, props):
    known = {p.name: p for p in props}
    groups = []
    for spec in cfg.get("group", []):
        name, members = spec["name"], spec["members"]
        reverse = set(spec.get("reverse", []))
        if name in known or name in (g.name for g in groups):
            raise SystemExit(f"group {name}: name already used")
        missing = [m for m in members + list(reverse) if m not in known]
        if missing:
            raise SystemExit(f"group {name}: no prop named {missing}")
        if extra := reverse - set(members):
            raise SystemExit(f"group {name}: reverse names non-members {sorted(extra)}")
        parts = [(known[m], m in reverse) for m in members]
        groups.append(Group(name, parts, row(parts)))
    return groups


def _pitch(points):
    """Typical spacing between wired neighbours (median), 0 if unknown."""
    steps = sorted(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
                   for a, b in zip(points, points[1:]) if a and b)
    return steps[len(steps) // 2] if steps else 0


def row(parts):
    """Members left to right, bottoms lined up, one pixel spacing apart, each
    in its own shape (a model as loaded, mirror included; a straight string
    as a horizontal line). Then scaled as one, like a model.
    reverse flips a member's pixel order; a straight string's line follows
    that order, a model keeps its shape (use mirror to flip one)."""
    placed, x, last_pitch = [], 0.0, None
    for prop, backwards in parts:
        pts = prop.points[::-1] if backwards else list(prop.points)
        if backwards and not prop.modeled:
            n = len(pts)
            pts = [(i / max(n - 1, 1), 0.0) for i in range(n)]
        lit = [p for p in pts if p]
        if not lit:
            placed += pts
            continue
        pitch = _pitch(pts)
        if last_pitch is not None:
            x += (last_pitch + pitch) / 2
        left = min(u for u, v in lit)
        bottom = max(v for u, v in lit)        # v points down
        placed += [p and (p[0] - left + x, p[1] - bottom) for p in pts]
        x += max(u for u, v in lit) - left
        last_pitch = pitch
    return normalize({i: p for i, p in enumerate(placed) if p}, len(placed))


def select(props, patterns):
    """Props whose names match any of the shell-style patterns, in pattern
    order, no repeats. Returns (matched props, patterns that matched nothing)."""
    known = {p.name: p for p in props}
    matched, unknown = [], []
    for pat in patterns:
        hits = [k for k in known if fnmatch.fnmatchcase(k, pat)]
        matched.extend(hits) if hits else unknown.append(pat)
    return [known[n] for n in dict.fromkeys(matched)], unknown


def listing(props, virtual):
    """Text listing of targets: props with pixel counts and their subs
    (targeted as "prop/sub"), then groups with their members."""
    subs = {}
    for v in virtual:
        if isinstance(v, Sub):
            subs.setdefault(v.prop.name, []).append(v.name.split("/", 1)[1])
    groups = [v for v in virtual if isinstance(v, Group)]
    width = max(len(p.name) for p in props + groups)
    lines = ["Props (pixels; subs as prop/sub):"]
    for p in props:
        line = f"  {p.name:<{width}}  {len(p.points):>4}"
        if p.name in subs:
            line += "  subs: " + ", ".join(subs[p.name])
        lines.append(line)
    if groups:
        lines.append("Groups:")
        for g in groups:
            members = ", ".join(m.name + (" (reversed)" if back else "")
                                for m, back in g.members)
            lines.append(f"  {g.name:<{width}}  {len(g.points):>4}  {members}")
    return "\n".join(lines)


def _stop(signum, frame):
    raise KeyboardInterrupt


def play(ip, props, targets, frame, duration=None):
    """Send frames for `duration` seconds (None: forever), until Ctrl-C, kill
    or hangup, or until frame raises StopIteration; then black out everything.
    frame(t, target) -> colors for one target (prop or group); t is seconds
    since start. Props not in targets stay dark."""
    out = lights.DDP(ip)
    buf = bytearray(sum(p.size for p in props) * 3)
    # kill and a closed terminal / dropped SSH session must black out too
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGHUP, _stop)
    t0 = next_frame = time.monotonic()
    try:
        while True:
            t = time.monotonic() - t0
            if duration is not None and t >= duration:
                break
            for p in targets:
                p.write(buf, frame(t, p))
            out.send(bytes(buf))
            next_frame = max(next_frame + 1 / lights.FPS, time.monotonic())
            time.sleep(max(0, next_frame - time.monotonic()))
    except (KeyboardInterrupt, StopIteration):
        pass
    finally:
        for _ in range(3):          # blackout; repeated in case a UDP packet drops
            out.send(bytes(len(buf)))
            time.sleep(0.05)


def port_table(props):
    """{port: (start channel, pixel count, prop names)}"""
    table = {}
    for p in props:
        ch, n, names = table.get(p.port, (p.start * 3 + 1, 0, []))
        table[p.port] = (ch, n + p.size, names + [p.name])
    return table


if __name__ == "__main__":
    props = load()[1]
    table = port_table(props)
    brite = {p.name: p.maxbrite for p in props}
    print("port  start_ch  pixels  props")
    for port, (ch, n, names) in table.items():
        print(f"{port:>4}  {ch:>8}  {n:>6}  {' -> '.join(f'{x} ({brite[x]:.0%})' for x in names)}")
    # original F48: the three 16-port banks share a 1024-pixel budget
    longest = [max((n for p, (_, n, _) in table.items() if (p - 1) // 16 == b),
                   default=0) for b in range(3)]
    if sum(longest) > 1024 or max(n for _, n, _ in table.values()) > 680:
        print(f"WARNING: check F48 limits; longest port per bank = {longest}",
              file=sys.stderr)
