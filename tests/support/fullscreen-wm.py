#!/usr/bin/env python3
"""Stands in for a window manager's full-screen handling, for the
fullscreen scenarios: Xvfb has no window manager, so a window's request to
go full screen would otherwise change nothing.

It grants each _NET_WM_STATE request to add, remove or toggle
_NET_WM_STATE_FULLSCREEN as an EWMH window manager does: going full screen,
it keeps the window's geometry, moves and resizes it to cover the screen
and sets _NET_WM_STATE; leaving, it puts both back. Nothing else is done.
It prints "ready" once it is listening.

Usage: fullscreen-wm.py DISPLAY
"""
import ctypes
import sys
from ctypes import POINTER, byref, c_char_p, c_int, c_long, c_uint, c_ulong, c_void_p

X = ctypes.cdll.LoadLibrary("libX11.so.6")
X.XOpenDisplay.restype, X.XOpenDisplay.argtypes = c_void_p, [c_char_p]
X.XDefaultRootWindow.restype, X.XDefaultRootWindow.argtypes = c_ulong, [c_void_p]
X.XInternAtom.restype, X.XInternAtom.argtypes = c_ulong, [c_void_p, c_char_p, c_int]
X.XSelectInput.argtypes = [c_void_p, c_ulong, c_long]
X.XNextEvent.argtypes = [c_void_p, c_void_p]
X.XGetGeometry.argtypes = [c_void_p, c_ulong, POINTER(c_ulong), POINTER(c_int), POINTER(c_int),
                           POINTER(c_uint), POINTER(c_uint), POINTER(c_uint), POINTER(c_uint)]
X.XMoveResizeWindow.argtypes = [c_void_p, c_ulong, c_int, c_int, c_uint, c_uint]
X.XChangeProperty.argtypes = [c_void_p, c_ulong, c_ulong, c_ulong, c_int, c_int, c_void_p, c_int]
X.XDisplayWidth.argtypes = X.XDisplayHeight.argtypes = [c_void_p, c_int]
X.XFlush.argtypes = [c_void_p]


class XClientMessageEvent(ctypes.Structure):
    _fields_ = [("type", c_int), ("serial", c_ulong), ("send_event", c_int), ("display", c_void_p),
                ("window", c_ulong), ("message_type", c_ulong), ("format", c_int), ("data", c_long * 5)]


class XEvent(ctypes.Union):
    _fields_ = [("type", c_int), ("xclient", XClientMessageEvent), ("pad", c_long * 24)]


CLIENT_MESSAGE, SUBSTRUCTURE_NOTIFY, XA_ATOM = 33, 1 << 19, 4

d = X.XOpenDisplay(sys.argv[1].encode())
root = X.XDefaultRootWindow(d)
net_wm_state = X.XInternAtom(d, b"_NET_WM_STATE", 0)
fullscreen = X.XInternAtom(d, b"_NET_WM_STATE_FULLSCREEN", 0)
X.XSelectInput(d, root, SUBSTRUCTURE_NOTIFY)
X.XFlush(d)
kept = {}  # window -> its geometry before full screen
print("ready", flush=True)
ev = XEvent()
while True:
    X.XNextEvent(d, byref(ev))
    m = ev.xclient
    if ev.type != CLIENT_MESSAGE or m.message_type != net_wm_state or fullscreen not in (m.data[1], m.data[2]):
        continue
    w = m.window
    on = {0: False, 1: True}.get(m.data[0], w not in kept)
    if on and w not in kept:
        r, gx, gy, gw, gh, bw, depth = c_ulong(), c_int(), c_int(), c_uint(), c_uint(), c_uint(), c_uint()
        X.XGetGeometry(d, w, byref(r), byref(gx), byref(gy), byref(gw), byref(gh), byref(bw), byref(depth))
        kept[w] = (gx.value, gy.value, gw.value, gh.value)
        X.XMoveResizeWindow(d, w, 0, 0, X.XDisplayWidth(d, 0), X.XDisplayHeight(d, 0))
        atoms = (c_ulong * 1)(fullscreen)
        X.XChangeProperty(d, w, net_wm_state, XA_ATOM, 32, 0, atoms, 1)
    elif not on and w in kept:
        X.XMoveResizeWindow(d, w, *kept.pop(w))
        X.XChangeProperty(d, w, net_wm_state, XA_ATOM, 32, 0, (c_ulong * 1)(), 0)
    X.XFlush(d)
