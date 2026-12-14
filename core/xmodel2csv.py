#!/usr/bin/env python3
"""Convert an xLights custom .xmodel into index,u,v pixel positions.
usage: python3 -m core.xmodel2csv prop.xmodel > prop.csv
index is wiring order (0-based); u goes right, v goes DOWN."""
import sys
import xml.etree.ElementTree as ET


def nodes(el):
    """Return {node number: (row, col)} from either xLights encoding."""
    found = {}
    packed = el.get("CustomModelCompressed")
    if packed:
        for item in filter(None, packed.split(";")):
            node, row, col = map(int, item.split(",")[:3])
            found.setdefault(node, (row, col))
    else:
        for layer in el.get("CustomModel", "").split("|"):
            for r, line in enumerate(layer.split(";")):
                for c, cell in enumerate(line.split(",")):
                    if cell.strip() not in ("", "0"):
                        found.setdefault(int(cell), (r, c))
    return found


def convert(root):
    for el in root.iter():
        found = nodes(el)
        if found:
            break
    else:
        raise SystemExit("No custom model grid found in this file")
    rows = [r for r, _ in found.values()]
    cols = [c for _, c in found.values()]
    # one scale for both axes, so the shape isn't stretched
    scale = max(max(rows) - min(rows), max(cols) - min(cols)) or 1
    missing = set(range(1, max(found) + 1)) - set(found)
    if missing:
        print(f"warning: missing nodes {sorted(missing)}", file=sys.stderr)
    return [(n - 1, (c - min(cols)) / scale, (r - min(rows)) / scale)
            for n, (r, c) in sorted(found.items())]


if __name__ == "__main__":
    print("index,u,v")
    for i, u, v in convert(ET.parse(sys.argv[1]).getroot()):
        print(f"{i},{u:.4f},{v:.4f}")
