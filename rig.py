#!/usr/bin/env python3
"""Print what to enter on the F48: port, start channel, pixels, props (from props.toml).
The loader itself is core/rig.py."""
import sys
from core import rig

props = rig.load()[1]
table = rig.port_table(props)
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
