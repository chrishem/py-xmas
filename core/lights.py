"""DDP sender for the F48, plus the frame rate and default brightness.
The F48's address is f48_ip in props.toml; show.py, bench.py and demo.py
send through DDP here. Run one sender at a time (see lock)."""
import atexit, fcntl, os, signal, socket, struct, sys

FPS = 40
BRIGHTNESS = 0.33   # default maxbrite for props that don't set one


LOCK_FILE = "/tmp/py-xmas.lock"
_registered = []
_lock = None


def lock():
    """Make this the only py-xmas script sending to the F48, or exit naming
    the one that is. Held until the process ends, however it ends (the OS
    drops it), so a crash or kill never leaves a stale lock."""
    global _lock
    if _lock:
        return
    f = open(LOCK_FILE, "a+")
    try:
        os.chmod(LOCK_FILE, 0o666)          # so another user can take it later
    except OSError:
        pass
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.seek(0)
        holder = f.read().strip() or "another process"
        raise SystemExit(f"{holder} is already sending to the F48; stop it first "
                         f"(lock: {LOCK_FILE}).")
    f.seek(0)
    f.truncate()
    f.write(f"{os.path.basename(sys.argv[0]) or 'python'} (PID {os.getpid()})\n")
    f.flush()
    _lock = f                               # keep it open: closing would unlock
    if _unlock not in _registered:          # show.py locks again after each stop
        atexit.register(_unlock)
        _registered.append(_unlock)
    for sig in (signal.SIGTERM, signal.SIGHUP):   # kill / closed terminal: exit
        if signal.getsignal(sig) is signal.SIG_DFL:   # normally, so blackout and
            signal.signal(sig, _interrupt)            # _unlock still run


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def _unlock():
    """Empty the lock file on the way out, still holding the lock, so it names
    nobody once we're gone. A kill -9 skips this; the lock is freed anyway."""
    if _lock:
        _lock.seek(0)
        _lock.truncate()
        _lock.flush()


def unlock():
    """Let another sender start now, before this process exits (show.py does
    this on an MQTT stop, so Node-RED can start the next show at once)."""
    global _lock
    if _lock:
        _unlock()
        fcntl.flock(_lock, fcntl.LOCK_UN)
        _lock.close()
        _lock = None


class DDP:
    def __init__(self, ip, port=4048):
        lock()                              # one sender at a time
        self.addr, self.seq = (ip, port), 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, data):
        for off in range(0, len(data), 1440):
            chunk = data[off:off + 1440]
            push = 1 if off + 1440 >= len(data) else 0
            self.seq = self.seq % 15 + 1
            header = struct.pack("!BBBBIH", 0x40 | push, self.seq, 0x0B, 1,
                                 off, len(chunk))
            self.sock.sendto(header + chunk, self.addr)
