"""MariMapper backend. Maps the prop named below, using props.toml."""
import os, sys
sys.path.insert(0, os.getcwd())
import lights, rig

PROP = "cane_right"   # change to the prop you are mapping
LEVEL = 128


class Backend:
    def __init__(self):
        ip, self.props, _ = rig.load()
        self.prop = next(p for p in self.props if p.name == PROP)
        self.out = lights.DDP(ip)

    def get_led_count(self) -> int:
        return len(self.prop.points)

    def set_led(self, led_index: int, on: bool) -> None:
        buf = bytearray(sum(p.size for p in self.props) * 3)
        if on:
            p = (self.prop.start + self.prop.null_start + led_index) * 3
            buf[p:p + 3] = bytes([min(LEVEL, int(self.prop.maxbrite * 255))] * 3)
        self.out.send(bytes(buf))
