#!/usr/bin/env python3
"""Load props.toml, build the pixel layout, print what to enter on the F48."""
import csv, sys, tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from xmodel2csv import convert

HERE = Path(__file__).resolve().parent


@dataclass
class Prop:
    name: str
    port: int
    points: list      # [(u, v) or None] in wiring order; 0..1, v is DOWN
    start: int = 0    # first pixel in the DDP buffer


def normalize(raw, count):
    """{index: (u, v)} -> list scaled to 0..1, keeping the aspect ratio."""
    u0 = min(u for u, v in raw.values())
    v0 = min(v for u, v in raw.values())
    span = max(max(u - u0, v - v0) for u, v in raw.values()) or 1
    return [((raw[i][0] - u0) / span, (raw[i][1] - v0) / span)
            if i in raw else None for i in range(count)]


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
    props, names = [], set()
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
        props.append(Prop(name, port, points))
    props.sort(key=lambda p: p.port)     # stable: keeps chain order
    offset = 0
    for p in props:
        p.start, offset = offset, offset + len(p.points)
    return cfg["f48_ip"], props


def port_table(props):
    """{port: (start channel, pixel count, prop names)}"""
    table = {}
    for p in props:
        ch, n, names = table.get(p.port, (p.start * 3 + 1, 0, []))
        table[p.port] = (ch, n + len(p.points), names + [p.name])
    return table


if __name__ == "__main__":
    table = port_table(load()[1])
    print("port  start_ch  pixels  props")
    for port, (ch, n, names) in table.items():
        print(f"{port:>4}  {ch:>8}  {n:>6}  {' -> '.join(names)}")
    # original F48: the three 16-port banks share a 1024-pixel budget
    longest = [max((n for p, (_, n, _) in table.items() if (p - 1) // 16 == b),
                   default=0) for b in range(3)]
    if sum(longest) > 1024 or max(n for _, n, _ in table.values()) > 680:
        print(f"WARNING: check F48 limits; longest port per bank = {longest}",
              file=sys.stderr)
