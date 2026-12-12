"""Waiting on events, for tests/integration/run.py.

The harness itself never waits on a clock for something to be ready, and
most runs take the browser's steps live, sent when what each must follow
has been seen (run.py's docstring lists the few runs still paced by the
browser's own clock, and why). Each wait names a condition and the sources that can
change it, blocks until one of them reports something (select(2) on their
file descriptors), and then checks the condition again. The sources are
what the system already reports:

- `Files`: inotify on files and folders. A browser's test log, the test
  server's log, navigator.toml, a PID file and a marker file are all files
  some process writes; the kernel reports each write, create and rename.
- `Exit`: a process's pidfd (pidfd_open(2)), which becomes readable when
  the process ends. It works for any process, not only our children.
- `X`: one connection to the run's X server. Its root window reports every
  top-level window created, mapped, unmapped or destroyed
  (SubstructureNotify), the Damage extension reports every drawing on the
  screen, with the rectangle drawn, so a wait for something to show is
  woken by each redraw, and the XFixes extension reports each new owner of
  the clipboard.

A wait still has a deadline, but the deadline only ends a wait whose
condition never came true: `wait` returns None, and the caller reports a
failed check naming what it waited for. A condition that comes true ends
the wait at once, however early.

Only the Python standard library is used: inotify and Xlib (libX11,
libXdamage, libXfixes, already on the system for Xvfb and GTK) through
ctypes.
"""
import ctypes
import os
import select
import time
from ctypes import POINTER, byref, c_char_p, c_int, c_long, c_uint, c_ulong, c_void_p

_libc = ctypes.CDLL(None, use_errno=True)

IN_MODIFY, IN_ATTRIB, IN_CLOSE_WRITE, IN_OPEN = 0x2, 0x4, 0x8, 0x20
IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x40, 0x80, 0x100, 0x200
CHANGES = IN_MODIFY | IN_ATTRIB | IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE


class Files:
    """inotify on `paths` (files or folders; a folder reports changes to the
    files directly in it). `mask` picks the kinds of change; the default is
    every change to a file's contents or name."""

    def __init__(self, *paths, mask=CHANGES):
        self.reports = 0  # how many reads found reports: grows with each change seen
        self.fd = _libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        for p in paths:
            if _libc.inotify_add_watch(self.fd, os.fsencode(str(p)), mask) < 0:
                err = ctypes.get_errno()
                os.close(self.fd)
                raise OSError(err, f"inotify_add_watch {p}")

    def fileno(self):
        return self.fd

    def drain(self):
        try:
            while os.read(self.fd, 65536):
                self.reports += 1
        except BlockingIOError:
            pass
        return True

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Exit:
    """A process's end, through its pidfd. A process already gone counts as
    ended."""

    def __init__(self, pid):
        try:
            self.fd = os.pidfd_open(pid)
        except ProcessLookupError:
            self.fd = None

    def ended(self):
        if self.fd is None:
            return True
        return bool(select.select([self.fd], [], [], 0)[0])

    def fileno(self):
        return self.fd

    def drain(self):
        return False  # stays readable once ended: wait no longer selects on it

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def wait(cond, timeout, sources):
    """Checks `cond()`; while it is false, blocks until one of `sources` has
    something to report, drains it, and checks again. Returns cond's value
    once true, or None if `timeout` seconds pass first. A source that has
    ended (drain returns False) is not waited on again.

    A source may already hold reports it has read but not handed over:
    `cond` may talk to the X server (read pixels, ask for the clipboard's
    owner), and Xlib then reads the events that came before the reply into
    its own queue, where select() can't see them. So before each select,
    a source that says it holds some (`pending`) is drained instead, and
    the condition checked again."""
    deadline = time.monotonic() + timeout
    live = [s for s in sources if s.fileno() is not None]
    while True:
        v = cond()
        if v:
            return v
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        held = [s for s in live if getattr(s, "pending", lambda: False)()]
        if held:
            for s in held:
                s.drain()
            continue
        ready, _, _ = select.select(live, [], [], left)
        for s in ready:
            if not s.drain():
                live.remove(s)


# ---------------------------------------------------------------- X

class _XImage(ctypes.Structure):
    _fields_ = [("width", c_int), ("height", c_int), ("xoffset", c_int), ("format", c_int),
                ("data", c_void_p), ("byte_order", c_int), ("bitmap_unit", c_int), ("bitmap_bit_order", c_int),
                ("bitmap_pad", c_int), ("depth", c_int), ("bytes_per_line", c_int), ("bits_per_pixel", c_int),
                ("red_mask", c_ulong), ("green_mask", c_ulong), ("blue_mask", c_ulong), ("obdata", c_void_p),
                ("create_image", c_void_p), ("destroy_image", ctypes.CFUNCTYPE(c_int, c_void_p)),
                ("get_pixel", ctypes.CFUNCTYPE(c_ulong, c_void_p, c_int, c_int))]


class _XEvent(ctypes.Union):
    _fields_ = [("type", c_int), ("pad", c_long * 24)]


_ERROR_HANDLER = ctypes.CFUNCTYPE(c_int, c_void_p, c_void_p)(lambda d, e: 0)
SUBSTRUCTURE_NOTIFY = 1 << 19
WINDOW_EVENTS = {16: "created", 17: "destroyed", 18: "unmapped", 19: "mapped"}
CONFIGURE_NOTIFY = 22
DAMAGE_REPORT_DELTA_RECTANGLES = 1


class X:
    """One connection to the display `name`, watching the root window: its
    top-level windows (created, mapped, unmapped, destroyed, and each new
    geometry the server gives one: `configured`), through the
    Damage extension every drawing on the screen, and through the XFixes
    extension every change of the CLIPBOARD and PRIMARY selections' owners.
    Any of these wakes a wait that has this connection among its sources.
    It also reads pixels (`rgb`), from the same screen contents a
    screenshot reads, and the selections' owners (`clipboard_owner`)."""

    def __init__(self, name):
        x = self.x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = c_void_p, [c_char_p]
        x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = c_ulong, [c_void_p]
        x.XSelectInput.argtypes = [c_void_p, c_ulong, c_long]
        x.XConnectionNumber.argtypes = [c_void_p]
        x.XPending.argtypes = [c_void_p]
        x.XEventsQueued.argtypes = [c_void_p, c_int]
        x.XNextEvent.argtypes = [c_void_p, c_void_p]
        x.XFlush.argtypes = [c_void_p]
        x.XSync.argtypes = [c_void_p, c_int]
        x.XGetImage.restype = POINTER(_XImage)
        x.XGetImage.argtypes = [c_void_p, c_ulong, c_int, c_int, c_uint, c_uint, c_ulong, c_int]
        x.XSetErrorHandler(_ERROR_HANDLER)
        d = self.d = x.XOpenDisplay(name.encode())
        if not d:
            raise OSError(f"cannot open display {name}")
        self.root = x.XDefaultRootWindow(d)
        x.XSelectInput(d, self.root, SUBSTRUCTURE_NOTIFY)
        dmg = self.dmg = ctypes.CDLL("libXdamage.so.1")
        dmg.XDamageQueryExtension.argtypes = [c_void_p, POINTER(c_int), POINTER(c_int)]
        dmg.XDamageCreate.restype, dmg.XDamageCreate.argtypes = c_ulong, [c_void_p, c_ulong, c_int]
        dmg.XDamageSubtract.argtypes = [c_void_p, c_ulong, c_ulong, c_ulong]
        ev, err = c_int(), c_int()
        if not dmg.XDamageQueryExtension(d, byref(ev), byref(err)):
            raise OSError("no Damage extension on the display")
        self.damage_event = ev.value  # XDamageNotify is the extension's first event
        self.damage = dmg.XDamageCreate(d, self.root, DAMAGE_REPORT_DELTA_RECTANGLES)
        x.XInternAtom.restype, x.XInternAtom.argtypes = c_ulong, [c_void_p, c_char_p, c_int]
        x.XGetSelectionOwner.restype, x.XGetSelectionOwner.argtypes = c_ulong, [c_void_p, c_ulong]
        self.clipboard = x.XInternAtom(d, b"CLIPBOARD", 0)
        self.primary = x.XInternAtom(d, b"PRIMARY", 0)
        fx = ctypes.CDLL("libXfixes.so.3")
        fx.XFixesQueryExtension.argtypes = [c_void_p, POINTER(c_int), POINTER(c_int)]
        fx.XFixesQueryVersion.argtypes = [c_void_p, POINTER(c_int), POINTER(c_int)]
        fx.XFixesSelectSelectionInput.argtypes = [c_void_p, c_ulong, c_ulong, c_ulong]
        if not fx.XFixesQueryExtension(d, byref(ev), byref(err)):
            raise OSError("no XFixes extension on the display")
        major, minor = c_int(5), c_int(0)
        fx.XFixesQueryVersion(d, byref(major), byref(minor))
        fx.XFixesSelectSelectionInput(d, self.root, self.clipboard, 7)  # owner set, window destroyed, client gone
        fx.XFixesSelectSelectionInput(d, self.root, self.primary, 7)
        x.XSync(d, 0)
        # (time, kind, window) for each top-level window
        # created, mapped, unmapped or destroyed.
        self.windows = []
        # The rectangles drawn, (x, y, width, height) on the screen: the
        # latest ones, and how many there have been in all.
        import collections
        self.drawn, self.drawn_count = collections.deque(maxlen=100000), 0
        # (time, window, (x, y, width, height)) for each geometry the X
        # server gave a top-level window (ConfigureNotify), as it reports it:
        # one that lasted only until the next is kept.
        self.configured = collections.deque(maxlen=100000)

    def fileno(self):
        return self.x.XConnectionNumber(self.d)

    def pending(self):
        """Whether Xlib already holds events read from the connection."""
        return self.x.XEventsQueued(self.d, 0) > 0  # QueuedAlready

    def drain(self):
        """Takes every event the connection has. Each damage report is
        recorded (its rectangle) and acknowledged (subtracted), so the next
        drawing reports again."""
        ev = _XEvent()
        while self.x.XPending(self.d):
            self.x.XNextEvent(self.d, byref(ev))
            if ev.type in WINDOW_EVENTS:
                words = ctypes.cast(byref(ev), POINTER(c_ulong))
                # .window is the sixth word.
                self.windows.append((time.time(), WINDOW_EVENTS[ev.type], words[5]))
            if ev.type == CONFIGURE_NOTIFY:
                words = ctypes.cast(byref(ev), POINTER(c_ulong))
                ints = ctypes.cast(byref(ev), POINTER(c_int))
                # .window is the sixth word; x, y, width and height follow it.
                self.configured.append((time.time(), words[5], (ints[12], ints[13], ints[14], ints[15])))
            if ev.type == self.damage_event:
                shorts = ctypes.cast(byref(ev), POINTER(ctypes.c_short))
                self.drawn.append((shorts[32], shorts[33], shorts[34] & 0xFFFF, shorts[35] & 0xFFFF))
                self.drawn_count += 1
                self.dmg.XDamageSubtract(self.d, self.damage, 0, 0)
        self.x.XFlush(self.d)
        return True

    def drawn_in(self, since, area):
        """Whether a rectangle drawn after the first `since` (a past
        drawn_count) meets `area`, (x, y, width, height) on the screen."""
        ax, ay, aw, ah = area
        new = min(self.drawn_count - since, len(self.drawn))
        return any(rx < ax + aw and ax < rx + w and ry < ay + ah and ay < ry + h
                   for rx, ry, w, h in list(self.drawn)[len(self.drawn) - new:])

    def clipboard_owner(self, primary=False):
        """The window that owns the CLIPBOARD selection now, or with
        `primary` the PRIMARY selection (0 for none)."""
        return self.x.XGetSelectionOwner(self.d, self.primary if primary else self.clipboard)

    def rgb(self, wid, points):
        """The (r, g, b) at each of `points` (window coordinates) in window
        `wid` as the screen shows it now, or None for a point that can't be
        read (outside the window, or the window gone)."""
        out = []
        for px, py in points:
            img = self.x.XGetImage(self.d, int(wid), int(px), int(py), 1, 1, 0xFFFFFFFF, 2)  # ZPixmap
            if not img:
                out.append(None)
                continue
            i = img.contents
            p = i.get_pixel(img, 0, 0)

            def part(mask):
                return (p & mask) >> ((mask & -mask).bit_length() - 1) if mask else 0
            out.append((part(i.red_mask), part(i.green_mask), part(i.blue_mask)))
            i.destroy_image(img)
        return out
