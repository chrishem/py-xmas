#!/usr/bin/env python3
"""Configure a Falcon F48 (v3) from props.toml: DDP mode + string ports.

python3 push_f48.py          dry run: reads the F48, changes nothing
python3 push_f48.py --push   backs up, writes, then reads back to verify

HTTP requests follow xLights' Falcon.cpp.
"""
import re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
import rig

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


def build_ports(table, current):
    """One entry per port, keeping its pixel type, color order, etc."""
    old = {}
    for e in current:
        old.setdefault(int(e.get("p")), e)
    if not old:
        raise SystemExit("F48 returned no string ports")
    ports = []
    for i in range(PORTS):
        e = old.get(i, next(iter(old.values())))
        ch, count, names = table.get(i + 1, (1, 1, []))
        desc = "".join(c for c in " ".join(names) if c.isalnum() or c == "_" or c == " ")
        ports.append(dict(
            p=i, x=0, t=e.get("t", "0"), u=1, s=ch, c=count,
            y=desc[:25].replace(" ", "+"), b=e.get("b", "11"), n=0,
            G=e.get("ga", "0"), o=e.get("o", "0"), d=0, g=1,
            w=e.get("sr", e.get("x", "0")), z=0))
    return ports


def requests_for(ports, banks):
    """The web UI takes at most 40 strings per POST; r=1 marks the last."""
    out = []
    for q in range(0, len(ports), 40):
        last = int(q + 40 >= len(ports))
        body = (f"r={last}&m=2&S={len(ports)}"
                f"&k0={banks[0]}&k1={banks[1]}&k2={banks[2]}&q={q // 40}")
        for i, port in enumerate(ports[q:q + 40], start=q):
            body += "".join(f"&{k}{i}={v}" for k, v in port.items())
        out.append(body)
    return out


def verify(ip, table):
    root = ET.fromstring(http(ip, "/strings.xml"))
    got = {int(e.get("p")) + 1: (int(e.get("s")) + 1, int(e.get("c")))
           for e in root}
    bad = [f"port {p}: wanted {(ch, n)}, got {got.get(p)}"
           for p, (ch, n, _) in table.items() if got.get(p) != (ch, n)]
    if not in_ddp_mode(ip):
        bad.append("controller is not in DDP mode")
    return bad


def main():
    ip, props = rig.load()
    table = rig.port_table(props)
    banks = bank_sizes(table)
    info = status(ip)
    was_ddp = in_ddp_mode(ip)
    print(f"F48 at {ip}: firmware {info.get('fv')}, DDP mode: {'yes' if was_ddp else 'no'}")
    if info.get("p") != str(F48V3):
        raise SystemExit(f"Not an original F48 (product code {info.get('p')})")

    strings = http(ip, "/strings.xml")
    print("Will set DDP mode, start channel 1, and:")
    for port, (ch, n, names) in table.items():
        print(f"  port {port}: channel {ch}, {n} pixels ({' -> '.join(names)})")
    print(f"All other ports: 1 pixel. Bank sizes: {banks}")
    if "--push" not in sys.argv:
        print("Dry run. Add --push to apply.")
        return

    stamp = time.strftime("%Y%m%d-%H%M%S")
    BACKUPS.mkdir(exist_ok=True)
    (BACKUPS / f"f48-backup-{stamp}-strings.xml").write_text(strings)
    (BACKUPS / f"f48-backup-{stamp}-status.xml").write_text(http(ip, "/status.xml"))

    http(ip, "/index.htm", f"c={DDP_MODE}&d=1")
    if not was_ddp:
        print("Waiting for the F48 to reboot...")
        time.sleep(20)

    ports = build_ports(table, ET.fromstring(http(ip, "/strings.xml")))
    for body in requests_for(ports, banks):
        http(ip, "/StringPorts.htm", body)
    time.sleep(3)

    bad = verify(ip, table)
    if bad:
        raise SystemExit("VERIFY FAILED:\n  " + "\n  ".join(bad))
    print("Done. Read-back matches props.toml.")


if __name__ == "__main__":
    main()
