#!/usr/bin/env python3
"""Configure a Falcon F48 (v3) from props.toml: DDP mode + string ports.

python3 push_f48.py          dry run: reads the F48, changes nothing
python3 push_f48.py --push   backs up, writes, then reads back to verify

Props sharing a port become virtual strings, in props.toml order.
HTTP requests follow xLights' Falcon.cpp.
"""
import re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from core import rig

F48V3, DDP_MODE, PORTS, TOTAL = 7, 64, 48, 1024
BACKUPS = Path(__file__).resolve().parent / "backups"


def http(ip, path, body=None):
    data = None if body is None else body.encode()
    with urllib.request.urlopen(f"http://{ip}{path}", data, timeout=10) as r:
        return r.read().decode("utf-8", "replace")


def status(ip):
    return {e.tag: (e.text or "").strip()
            for e in ET.fromstring(http(ip, "/status.xml"))}


def in_ddp_mode(ip):
    """Read the home page's hidden mode field; status.xml <m> is not it."""
    found = re.search(r'id="m"\s+value="(\d+)"', http(ip, "/"))
    return bool(found) and int(found.group(1)) & 0xFE == DDP_MODE


def bank_sizes(table):
    """Pixels reserved per 16-port bank; the three must total 1024."""
    need = [max([table[p][1] for p in table if (p - 1) // 16 == b] + [1])
            for b in range(3)]
    if sum(need) > TOTAL:
        raise SystemExit(f"Too many pixels per bank: {need}, limit {TOTAL}")
    return need[0], need[1], TOTAL - need[0] - need[1]


def virtual_strings(props):
    """{port: [(start channel, pixels, name), ...]}, one per prop, chain order."""
    ports = {}
    for p in props:
        ports.setdefault(p.port, []).append((p.start * 3 + 1, p.size, p.name))
    return ports


def build_strings(chains, current):
    """One entry per virtual string (unused ports get one), keeping each
    string's pixel type, color order, brightness and gamma."""
    old = {(int(e.get("p")), int(e.get("si", "0"))): e for e in current}
    if not old:
        raise SystemExit("F48 returned no string ports")
    out = []
    for port in range(PORTS):
        for vs, (ch, count, name) in enumerate(chains.get(port + 1, [(1, 1, "")])):
            e = old.get((port, vs), old.get((port, 0), next(iter(old.values()))))
            desc = "".join(c for c in name if c.isalnum() or c in "_ ")
            out.append(dict(
                p=port, x=vs, t=e.get("t", "0"), u=1, s=ch, c=count,
                y=desc[:25].replace(" ", "+"), b=e.get("b", "11"), n=0,
                G=e.get("ga", "0"), o=e.get("o", "0"), d=0, g=1,
                w=e.get("sr", "0"), z=0))
    return out


def requests_for(ports, banks):
    """The web UI takes at most 40 strings per POST; r=1 marks the last.
    x is the virtual string index on its port; S counts every entry."""
    out = []
    for q in range(0, len(ports), 40):
        last = int(q + 40 >= len(ports))
        body = (f"r={last}&m=2&S={len(ports)}"
                f"&k0={banks[0]}&k1={banks[1]}&k2={banks[2]}&q={q // 40}")
        for i, port in enumerate(ports[q:q + 40], start=q):
            body += "".join(f"&{k}{i}={v}" for k, v in port.items())
        out.append(body)
    return out


def verify(ip, wanted):
    root = ET.fromstring(http(ip, "/strings.xml"))
    got = {(int(e.get("p")), int(e.get("si", "0"))):
           (int(e.get("s")) + 1, int(e.get("c"))) for e in root}
    want = {(w["p"], w["x"]): (w["s"], w["c"]) for w in wanted}
    bad = [f"port {p + 1} string {vs + 1}: wanted {want.get((p, vs))}, got {got.get((p, vs))}"
           for p, vs in sorted(want.keys() | got.keys())
           if want.get((p, vs)) != got.get((p, vs))]
    if not in_ddp_mode(ip):
        bad.append("controller is not in DDP mode")
    return bad


def main():
    ip, props, _ = rig.load()
    table = rig.port_table(props)
    banks = bank_sizes(table)
    info = status(ip)
    was_ddp = in_ddp_mode(ip)
    print(f"\nF48 at {ip}: firmware {info.get('fv')}, DDP mode: {'yes' if was_ddp else 'no'}")
    if info.get("p") != str(F48V3):
        raise SystemExit(f"Not an original F48 (product code {info.get('p')})")

    strings = http(ip, "/strings.xml")
    print("\nWill set DDP mode, start channel 1, and:")
    chains = virtual_strings(props)
    for port, chain in chains.items():
        for vs, (ch, n, name) in enumerate(chain, 1):
            label = f"port {port:02d}" + (f" string {vs}" if len(chain) > 1 else "")
            print(f"  {label}: channel {ch:5d}, {n:4d} pixels ({name})")
    print(f"\nAll other ports: 1 pixel. Bank sizes: {banks}")
    if "--push" not in sys.argv:
        print("\nDry run. Add --push to apply.\n")
        return

    stamp = time.strftime("%Y%m%d-%H%M%S")
    BACKUPS.mkdir(exist_ok=True)
    (BACKUPS / f"f48-backup-{stamp}-strings.xml").write_text(strings)
    (BACKUPS / f"f48-backup-{stamp}-status.xml").write_text(http(ip, "/status.xml"))

    http(ip, "/index.htm", f"c={DDP_MODE}&d=1")
    if not was_ddp:
        print("Waiting for the F48 to reboot...")
        time.sleep(20)

    wanted = build_strings(chains, ET.fromstring(http(ip, "/strings.xml")))
    for body in requests_for(wanted, banks):
        http(ip, "/StringPorts.htm", body)
    time.sleep(3)

    bad = verify(ip, wanted)
    if bad:
        raise SystemExit("VERIFY FAILED:\n  " + "\n  ".join(bad))
    print("\nDone. \nRead-back matches props.toml.\n")


if __name__ == "__main__":
    main()
