#!/usr/bin/python3 -I
"""A stand-in for systemd-logind on a private bus, for the logind-wake
scenario (tests/integration/run.py). It speaks only the one signal the
browser listens for: org.freedesktop.login1.Manager.PrepareForSleep(b),
sent from /org/freedesktop/login1 by the connection that owns the name
org.freedesktop.login1, as logind sends it (true before sleeping, false on
waking).

Usage: fake-logind.py BUS_ADDRESS STATUS_FILE [--impostor]

It connects to BUS_ADDRESS (the private bus the scenario starts and gives
the browser as its system bus, DBUS_SYSTEM_BUS_ADDRESS) and, unless
--impostor, takes the name org.freedesktop.login1. It then reads commands
from standard input, one per line, and appends one line to STATUS_FILE for
each thing it has done, so the harness can wait on the file (inotify)
rather than on a clock:

  ready            the name is owned (or, as the impostor, it is connected)
  sleep            -> emits PrepareForSleep(true), then writes "sent sleep"
  wake             -> emits PrepareForSleep(false), then writes "sent wake"

"sent ..." is written once the signal has been flushed to the bus. It ends
at the end of its input. The impostor sends the same signal from the same
path and interface without owning the name: a browser that listens to
logind, and not to whoever sends that signal, must ignore it.

It needs PyGObject (python3-gi, tests/support/setup-linux.sh), which only
the system's Python has; the harness runs it with that one (gi_python in
run.py).
"""
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

NAME = "org.freedesktop.login1"
PATH = "/org/freedesktop/login1"
IFACE = "org.freedesktop.login1.Manager"


def status(path, line):
    with open(path, "a") as f:
        f.write(line + "\n")


def main():
    address, status_path = sys.argv[1], sys.argv[2]
    impostor = "--impostor" in sys.argv[3:]
    flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    bus = Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
    if not impostor:
        reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                              "RequestName", GLib.Variant("(su)", (NAME, 4)),  # DO_NOT_QUEUE
                              GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, -1, None)
        if reply.unpack()[0] != 1:  # PRIMARY_OWNER
            status(status_path, f"name not owned: {reply.unpack()[0]}")
            return 1
    status(status_path, "ready")
    for line in sys.stdin:
        cmd = line.strip()
        if cmd in ("sleep", "wake"):
            bus.emit_signal(None, PATH, IFACE, "PrepareForSleep", GLib.Variant("(b)", (cmd == "sleep",)))
            bus.flush_sync(None)
            status(status_path, f"sent {cmd}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
