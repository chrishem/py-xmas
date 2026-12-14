#!/usr/bin/env python3
"""Draw an xLights model's grid: every cell, with pixel numbers where pixels sit.

./tools/xmodel_viewer.py models/coro_cane.xml              write coro_cane.svg and open it
                                                           (ImageMagick display, if DISPLAY is set)
./tools/xmodel_viewer.py models/coro_cane.xml --text       print a text grid instead
./tools/xmodel_viewer.py models/joy.xml -o joy.svg --cell 18 --no-path --no-show
./tools/xmodel_viewer.py models/joy.xml --csv > joy_pixels.csv     index,node,row,col,u,v

./tools/xmodel_viewer.py models/coro_cane.xml --browser    open it in a web browser instead

Numbers are wiring order, 1 = first pixel after the controller; the gray line
joins consecutive pixels. In a browser, hovering a pixel enlarges it and shows
its row/col, and clicking pins it (click again to unpin). ImageMagick's display
draws a still image, so none of that works there."""
import argparse, os, webbrowser, shutil, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # the repo root
from core.xmodel2csv import convert, nodes


def load(path):
    root = ET.parse(path).getroot()
    for el in root.iter():
        found = nodes(el)
        if found:
            return el, found
    raise SystemExit(f"{path}: no pixels found")


def size(el, found):
    """Grid size: the file's own parm1 x parm2 if present, else the pixels' extent."""
    cols = int(el.get("parm1") or 0) or max(c for r, c in found.values()) + 1
    rows = int(el.get("parm2") or 0) or max(r for r, c in found.values()) + 1
    return rows, cols


def text(found, rows, cols):
    grid = {pos: n for n, pos in found.items()}
    used = sorted({r for r, c in found.values()})
    lines = []
    for r in range(rows):
        if r in grid_rows(grid):
            lines.append(f"{r:>4} " + "".join(f"{grid[(r, c)]:>4}" if (r, c) in grid else "   ." for c in range(cols)))
    return "\n".join(lines)


def grid_rows(grid):
    return {r for r, c in grid}


# Hover/click behaviour, all inside the SVG. Only a browser runs it; still-image viewers ignore it.
STYLE = """
.px { cursor: pointer; transform-box: fill-box; transform-origin: center; transition: transform .12s; }
.px:hover, .px.pin { transform: scale(3); }
.px:hover circle, .px.pin circle { fill: #ffd; stroke: #000; stroke-width: .4; }
.px.pin circle { fill: #ff6; }
"""
# SVG has no z-index, so move the hovered/pinned pixel to the end to draw it on top.
SCRIPT = """<![CDATA[
addEventListener('mouseover', e => { const g = e.target.closest('.px'); if (g && g.nextElementSibling) g.parentNode.appendChild(g); });
addEventListener('click', e => { const g = e.target.closest('.px'); if (g) g.classList.toggle('pin'); });
]]>"""


def svg(found, rows, cols, cell, path_line, font=1.0):
    margin = 40
    w, h = cols * cell + 2 * margin, rows * cell + 2 * margin
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
           f'font-family="monospace"><style>{STYLE}</style><script>{SCRIPT}</script>'
           f'<rect width="100%" height="100%" fill="#fff"/>']
    # light grid lines, with a darker line and label every 10 cells
    for c in range(cols + 1):
        x, major = margin + c * cell, c % 10 == 0
        out.append(f'<line x1="{x}" y1="{margin}" x2="{x}" y2="{margin + rows * cell}" '
                   f'stroke="{"#bbb" if major else "#eee"}" stroke-width="1"/>')
        if major:
            out.append(f'<text x="{x}" y="{margin - 8}" font-size="11" text-anchor="middle" fill="#666">{c}</text>')
    for r in range(rows + 1):
        y, major = margin + r * cell, r % 10 == 0
        out.append(f'<line x1="{margin}" y1="{y}" x2="{margin + cols * cell}" y2="{y}" '
                   f'stroke="{"#bbb" if major else "#eee"}" stroke-width="1"/>')
        if major:
            out.append(f'<text x="{margin - 8}" y="{y + 4}" font-size="11" text-anchor="end" fill="#666">{r}</text>')
    centre = lambda r, c: (margin + (c + .5) * cell, margin + (r + .5) * cell)
    if path_line:
        pts = " ".join("%.1f,%.1f" % centre(*found[i]) for i in sorted(found))
        out.append(f'<polyline points="{pts}" fill="none" stroke="#999" stroke-width="1" stroke-opacity=".6"/>')
    for i in sorted(found):
        r, c = found[i]
        x, y = centre(r, c)
        out.append(f'<g class="px"><title>pixel {i}  (row {r}, col {c})</title>'
                   f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{cell * .46:.1f}" fill="#fff" stroke="#333" stroke-width=".6"/>')
        # largest size whose digits still fit inside the circle (monospace ~.6em wide), times --font
        size = font * cell * min(.62, .88 / (.6 * len(str(i))))
        out.append(f'<text x="{x:.1f}" y="{y + size * .35:.1f}" font-size="{size:.1f}" font-weight="bold" '
                   f'text-anchor="middle" fill="#000">{i}</text></g>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model")
    ap.add_argument("-o", "--output")
    ap.add_argument("--cell", type=int, default=24, help="cell size in pixels (default 24)")
    ap.add_argument("--font", type=float, default=1.0,
                    help="scale pixel-number labels (default 1.0 = as big as fits the circle)")
    ap.add_argument("--csv", action="store_true",
                    help="print index,node,row,col,u,v for every pixel (rig.py can read it)")
    ap.add_argument("--text", action="store_true", help="print a text grid instead of an SVG")
    ap.add_argument("--no-path", action="store_true", help="omit the line joining consecutive pixels")
    ap.add_argument("--browser", action="store_true",
                    help="open it in a web browser (hover/click to enlarge pixels) instead of display")
    ap.add_argument("--no-show", action="store_true", help="just write the SVG; don't open it")
    a = ap.parse_args()
    el, found = load(a.model)
    rows, cols = size(el, found)
    if a.text:
        print(text(found, rows, cols))
        return
    if a.csv:
        # u, v come from xmodel2csv.convert, so they match what rig.py uses
        uv = {i: (u, v) for i, u, v in convert(ET.parse(a.model).getroot())}
        print("index,node,row,col,u,v")
        for node in sorted(found):
            r, c = found[node]
            u, v = uv[node - 1]
            print(f"{node - 1},{node},{r},{c},{u:.4f},{v:.4f}")
        return
    out = Path(a.output or Path(a.model).with_suffix(".svg").name)
    out.write_text(svg(found, rows, cols, a.cell, not a.no_path, a.font))
    print(f"{len(found)} pixels on a {rows} x {cols} grid -> {out}")
    if a.no_show:
        return
    if a.browser:
        if not webbrowser.open(out.resolve().as_uri()):
            print(f"No browser found; open {out.resolve()} in one.")
        return
    if os.environ.get("DISPLAY") and shutil.which("display"):
        # own session, so the window stays open after this script exits
        subprocess.Popen(["display", str(out)], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        print("Not opening it: needs DISPLAY set (ssh -X) and ImageMagick's display.")
        return
    print("display shows a still image; open the SVG in a browser (or use --browser) to hover/click pixels.")


if __name__ == "__main__":
    main()
