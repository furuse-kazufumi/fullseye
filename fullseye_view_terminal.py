# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""In which window does the person type? New pictures leave it readable (``fullseye_view_place.with_terminal``).

For the viewer process only, which has no console of its own to lose. It only looks: nothing here moves, resizes or activates a window.
Windows and X11; everywhere else, and when the window cannot be found, the answer is ``None`` and pictures go where there is room.
"""
from __future__ import annotations

import ctypes
import os

#: Windows of the desktop itself (Windows).
_DESKTOP = frozenset(("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"))
_LEAST = (120, 80)                                               # smaller ones are helpers of a program, not a place to type


def find(inside, platform):
    """``(x, y, width, height)`` of the window in which the conversation runs, in pixels of the desktop, or ``None``.

    *inside* comes with the call (:func:`fullseye_view_owner.inside`): the processes around it, nearest first, as
    ``{"pid": number, "window": bool}``. The window of the console of each of them counts, and with ``window`` (an AI client, a
    terminal) its own windows, too. ``{"x11": number}`` is a window of X11, ``{"rect": [x, y, width, height]}`` one that is known.
    """
    known = next((entry["rect"] for entry in inside if entry.get("rect")), None)
    if known is not None:
        return tuple(int(v) for v in known)
    try:
        if platform == "windows":
            return _windows(inside)
        if platform == "xcb":
            return next(filter(None, (_x11(entry["x11"]) for entry in inside if entry.get("x11"))), None)
    except Exception:                                            # noqa: BLE001 - without it a picture may cover a part of the terminal
        pass
    return None


# --------------------------------------------------------------------------- #
# Windows
# --------------------------------------------------------------------------- #
def _windows(inside):
    from ctypes import wintypes as w
    user, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
    kernel = ctypes.WinDLL("kernel32")
    each = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.EnumWindows.argtypes = (each, w.LPARAM)
    user.GetWindowThreadProcessId.argtypes = (w.HWND, ctypes.POINTER(w.DWORD))
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = (w.HWND,)
    user.GetAncestor.argtypes, user.GetAncestor.restype = (w.HWND, w.UINT), w.HWND
    user.GetClassNameW.argtypes = (w.HWND, w.LPWSTR, ctypes.c_int)
    user.GetWindowRect.argtypes = (w.HWND, ctypes.POINTER(w.RECT))
    dwm.DwmGetWindowAttribute.argtypes = (w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD)
    kernel.GetConsoleWindow.restype = w.HWND
    seen = {}                                                    # the visible windows of this desktop, front first: {handle: process}

    def one(handle, _):
        if user.IsWindowVisible(handle):
            number = w.DWORD()
            user.GetWindowThreadProcessId(handle, ctypes.byref(number))
            seen[handle] = number.value
        return True

    def rect(handle):
        """The visible frame; ``None`` for a window that is no place to type or that is not on the screen now."""
        name, hidden, frame = ctypes.create_unicode_buffer(128), w.DWORD(0), w.RECT()
        user.GetClassNameW(handle, name, 127)
        dwm.DwmGetWindowAttribute(handle, 14, ctypes.byref(hidden), 4)        # on another virtual desktop
        if name.value in _DESKTOP or hidden.value or user.IsIconic(handle):
            return None
        if dwm.DwmGetWindowAttribute(handle, 9, ctypes.byref(frame), ctypes.sizeof(frame)) != 0 or frame.right <= frame.left:
            user.GetWindowRect(handle, ctypes.byref(frame))
        size = frame.right - frame.left, frame.bottom - frame.top
        return (frame.left, frame.top, *size) if size[0] > _LEAST[0] and size[1] > _LEAST[1] else None

    user.EnumWindows(each(one), 0)
    kernel.SetConsoleCtrlHandler(None, True)                     # Ctrl+C in the terminal is not meant for this process
    kernel.FreeConsole()
    for entry in inside:
        number = int(entry.get("pid") or 0)
        if number in (0, os.getpid()):
            continue
        if kernel.AttachConsole(w.DWORD(number)):
            console = kernel.GetConsoleWindow()
            kernel.FreeConsole()
            for handle in (user.GetAncestor(console, 3), console) if console else ():     # 3 = the owner: Windows Terminal
                if handle in seen:
                    return rect(handle)
        if entry.get("window"):
            found = next(filter(None, (rect(handle) for handle, owner in seen.items() if owner == number)), None)
            if found:
                return found
    return None


# --------------------------------------------------------------------------- #
# X11
# --------------------------------------------------------------------------- #
def _x11(number):
    """The frame of the window *number* (``WINDOWID``, set by xterm, konsole, kitty, alacritty and others)."""
    from ctypes.util import find_library
    x = ctypes.CDLL(find_library("X11") or "libX11.so.6")
    window, pointer = ctypes.c_ulong, ctypes.c_void_p
    x.XOpenDisplay.argtypes, x.XOpenDisplay.restype = (ctypes.c_char_p,), pointer
    x.XDefaultRootWindow.argtypes, x.XDefaultRootWindow.restype = (pointer,), window
    x.XQueryTree.argtypes = (pointer, window, ctypes.POINTER(window), ctypes.POINTER(window), ctypes.POINTER(pointer),
                             ctypes.POINTER(ctypes.c_uint))
    x.XGetGeometry.argtypes = (pointer, window, ctypes.POINTER(window), *[ctypes.POINTER(ctypes.c_int)] * 2,
                               *[ctypes.POINTER(ctypes.c_uint)] * 4)
    x.XFree.argtypes = x.XCloseDisplay.argtypes = (pointer,)
    calm = ctypes.CFUNCTYPE(ctypes.c_int, pointer, pointer)(lambda _display, _event: 0)       # a window that is gone ends no process
    x.XSetErrorHandler.argtypes, x.XSetErrorHandler.restype = (pointer,), pointer
    display = x.XOpenDisplay(None)
    if not display:
        return None
    before = x.XSetErrorHandler(ctypes.cast(calm, pointer))
    try:
        root, parent, one = x.XDefaultRootWindow(display), window(), window(number)
        for _ in range(16):                                      # up to the frame that the window manager has put around it
            other, rows, count = window(), pointer(), ctypes.c_uint()
            if not x.XQueryTree(display, one, ctypes.byref(other), ctypes.byref(parent), ctypes.byref(rows), ctypes.byref(count)):
                return None
            if rows:
                x.XFree(rows)
            if parent.value in (0, root):
                break
            one = window(parent.value)
        at, size = [ctypes.c_int(), ctypes.c_int()], [ctypes.c_uint() for _ in range(4)]
        if not x.XGetGeometry(display, one, ctypes.byref(window()), *map(ctypes.byref, at), *map(ctypes.byref, size)):
            return None
        found = at[0].value, at[1].value, size[0].value, size[1].value
        return found if found[2] > _LEAST[0] and found[3] > _LEAST[1] else None
    finally:
        x.XSetErrorHandler(before)
        x.XCloseDisplay(display)
