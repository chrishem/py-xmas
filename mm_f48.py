"""MariMapper custom backend: light one pixel at a time on the F48 via DDP."""
import os, sys
sys.path.insert(0, os.getcwd())
from lights import DDP, F48_IP

START, COUNT = 0, 100   # buffer slice for the prop being mapped
LEVEL = 128


class Backend:
    def __init__(self):
        self.out = DDP(F48_IP)

    def get_led_count(self) -> int:
        return COUNT

    def set_led(self, led_index: int, on: bool) -> None:
        buf = bytearray((START + COUNT) * 3)
        if on:
            p = (START + led_index) * 3
            buf[p:p + 3] = bytes([LEVEL] * 3)
        self.out.send(bytes(buf))
