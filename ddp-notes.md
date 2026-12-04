# DDP notes for this project

`ddp-spec.html` is a saved copy of http://www.3waylabs.com/ddp/ (page dated
2022-09-05), unmodified, saved 2026-12-02. 3waylabs owns the original; check the
live page for updates.

- `lights.py` sends version 1 (`0x40`), push on the last packet (`0x01`), sequence 1-15, data type `0x0B` (RGB, 8 bits per element: `0 0 001 011`), ID 1, port 4048, at most 1440 data bytes per packet.
- The spec allows data type 0 (undefined); xLights sends 0, and the F48 accepts both.
- Blocks carry an offset and can arrive in any order, and the receiver keeps its buffer between frames, so sending only changed regions is allowed (not used here).
- Overhead used for data-rate figures: 66 bytes Ethernet+IP+UDP plus the 10-byte DDP header per packet.
