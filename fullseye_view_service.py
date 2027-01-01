# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The viewer process: owns the windows that ``fullseye.show`` opens. Started by ``fullseye_view`` when needed.

One small Qt process per person and desktop. It listens on a local pipe, keeps the windows of every conversation
apart, remembers the last results of each window, puts windows where they are asked to be, and closes them when the
conversation they belong to is over. It ends itself when no conversation is left that has used it. No picture is written to a file; the
numbers and names of the windows are noted (``fullseye_view.state_file``) as long as it runs, so that a new viewer can go on with them
and say what is gone when this one ends unexpectedly.

What is *inside* a window is a pane, see :data:`PANE`; the window knows nothing else about it.
"""
from __future__ import annotations

import contextlib
import html
import json
import math
import os
import struct
import sys
import threading
import time
import types
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

import fullseye_suggest_icon
import fullseye_view_guide as guide
import fullseye_view_tips as tips
import fullseye_view_overlays as overlays
import fullseye_view_kinds
import fullseye_view_owner as owners
from fullseye_view_paint import _grab_picture, _paint_error_reporter
import fullseye_view_place as places
import fullseye_view_terminal as terminals
import fullseye_view_tools as rows
import fullseye_view_tour as tours

PANE = """What a window needs from the part inside it (a QWidget class made by ``pane_class(QtWidgets, QtGui, QtCore)``).

kind                                  name of the kind of content ("picture")
painted = Signal(int)                 the content with this serial has really been drawn; emitted while drawing
status = Signal(str)                  text for the line at the bottom of the window
view_changed = Signal()               zoom or visible part changed, by the person or by set_view
said = Signal(str)                    a short note for the person ("copied"), shown for two seconds
set_content(item, serial, keep=True)  show an item {"kind", "label", "meta", "arrays"}; with keep the zoom and the position stay when
                                      the new content fits the old one; ValueError with one plain sentence when it cannot be shown
describe() -> dict                    short facts for the list of windows, plain JSON: {"size": [w, h], "type": "uint8", "note": ...};
                                      content without a size in pixels says itself what it holds, in one line: {"data": "2,032 triangles, ..."}
view() -> dict                        {"zoom": 2.0, "mode": "fit" | "1:1" | "free", "area": [x, y, width, height]}
set_view(zoom=None, at=None, area=None)   ValueError names the right words; 3-D also takes view, yaw and pitch
thumbnail(item, width, height)        static; a small QImage for the strip of results
tool_actions() -> [QAction]           buttons at the top left; menu_actions() -> [QAction or None] the right-click menu (None = line)
copy(what=None) -> str                write the clipboard, return the note for the person ("copied"); only called when somebody asks for it.
                                      ``COPIES`` (class attribute) lists the words for *what*, the usual one first: ("picture", "visible",
                                      "value"); a table has ("cells", "tsv", "picture"), a text ("text", "picture")
save(path)                            write what is shown
command(words) -> str or dict         optional: a text, or a list of words, does what the mouse can do; the answer is one sentence, or facts with
                                      the sentence in "done". ValueError says what was expected. It must not read or write files.
                                      ``COMMANDS`` (class attribute or of the pane): the text that "help" gives
shown() -> (width, height, beside, below)   optional, for a kind that decides by its picture in ``fullseye_view_tools.RULES``: the size of the picture
                                      and the pixels beside and below it that the pane needs itself; the buttons then stand where it is seen larger
wish() -> (width, height)             optional: the size in which the content is seen well, for a new window
overlays, hidden, tidy                 every pane has ``fullseye_view_overlays.Overlays`` as a second base: ``present()`` names what it lays over the content now,
                                      ``name in self.hidden`` is asked where that is painted (also for a copy), ``tidy`` is on while the window is made ready
                                      for a screenshot; ``overlays_changed()`` paints again
follow(pane or None)                  optional: the content was made from the window with this pane (a chart of a picture); link the two
data() -> [array, ...]                what was given to the window, at full depth (``window:NAME`` as a source hands on all of them);
                                      ``sort`` (optional attribute) is the type that Fullseye's operations have for it
marked() -> dict or None              what the person has marked: {"point": [x, y], "value": ...} or {"area": [x, y, width, height]}
release()                             the window closes: free memory, stop timers

Optional, for later kinds: ``set_time(t)`` and the signal ``time_changed(float)`` (panes and windows that share one time cursor).
A window has one pane today. The messages name the window and not the pane, so that a window with several panes can come later;
``set_content`` with the next value or frame must therefore be quick and must not build anything again.
"""

KEEP = 20                                                        # results per window
KEEP_BYTES = 512 << 20                                           # memory for the results of one window
HEADER_BYTES = 1 << 20
IDLE_SECONDS = 60 * 60
WRAPPER_SECONDS = 20                                             # an unknown program that ends this soon after a call was only a wrapper
GRACE_SECONDS = 10 * 60                                          # an MCP server has ended, its AI client goes on: it may start the server again
EMPTY_SECONDS = 20                                               # no window is open: a next picture soon meets a running process
STAY_SECONDS = 1                                                 # the process waits this long after the last conversation
#: The menu of a window, by the names of the actions of its pane: (title, names). Names that start with copy or save stand under "Copy and save", all
#: others under the word for the kind of window. A new action of a pane is in the menu by itself.
MENU = (("View", ("fit", "actual_size", "actual", "zoom_in", "zoom_out", "larger", "smaller", "wrap", "numbers", "regions", "below", "wireframe", "first_person")),
        ("Select", ("mark_area", "mark_line", "clear_mark", "tool_move", "tool_pick", "tool_frame", "rule", "select", "unselect")))
OWN = {"features": "Table", "table": "Table", "chart": "Chart", "3d": "3-D view", "text": "Text", "graph": "Chart", "plot": "Chart", "video": "Film", "lens": "Lens"}
#: Not in the row of buttons: the wheel does it, or it is used seldom. They are in the menu.
SELDOM = ("zoom_in", "zoom_out", "unselect", "log", "cumulative", "threshold")
TELLING = 15000                                                  # ms that a window tells its most useful action
BAR = 30                                                         # height of the row with the buttons, above the picture
FIRST_SECONDS = 30                                               # a window may take this long to draw (busy PC, first start, fonts)
HIDDEN_SECONDS = 4                                               # it has drawn, but Windows does not show it: then the answer says so
MEND_SECONDS = 3                                                 # it has not drawn although it was asked: then it is shown anew
#: Marks of the clients, always beside their names (told apart by people who do not see red and green, too).
COLORS = ("#56B4E9", "#E69F00", "#009E73", "#CC79A7", "#F0E442", "#D55E00", "#0072B2", "#BBBBBB")


# --------------------------------------------------------------------------- #
# desktop: screens and places in real pixels
# --------------------------------------------------------------------------- #
class QtDesktop:
    """Screens and window places through Qt (every system but Windows, and the platform "offscreen")."""

    def __init__(self, QtGui, widget):
        self.QtGui, self.widget = QtGui, widget

    def screens(self):
        main = self.QtGui.QGuiApplication.primaryScreen()
        result = []
        for number, screen in enumerate(self.QtGui.QGuiApplication.screens(), 1):
            ratio, whole, free = screen.devicePixelRatio(), screen.geometry(), screen.availableGeometry()
            x, y = whole.x(), whole.y()
            result.append({"number": number, "main": screen is main or screen == main, "x": x, "y": y,
                           "width": round(whole.width() * ratio), "height": round(whole.height() * ratio),
                           "free": [round(x + (free.x() - x) * ratio), round(y + (free.y() - y) * ratio),
                                    round(free.width() * ratio), round(free.height() * ratio)], "scaling": round(ratio, 3)})
        return result

    def _ratio(self, window):
        screen = window.screen()
        return screen.devicePixelRatio(), screen.geometry().x(), screen.geometry().y()

    def rect(self, window):
        ratio, x0, y0 = self._ratio(window)
        frame = window.frameGeometry()
        return (round(x0 + (frame.x() - x0) * ratio), round(y0 + (frame.y() - y0) * ratio),
                round(frame.width() * ratio), round(frame.height() * ratio))

    def move(self, window, rect):
        screens = self.screens()
        target = places.screen_of(rect, screens)
        ratio = target["scaling"]
        frame, inner = window.frameGeometry(), window.geometry()
        extra = frame.width() - inner.width(), frame.height() - inner.height()
        window.resize(max(1, round(rect[2] / ratio) - extra[0]), max(1, round(rect[3] / ratio) - extra[1]))
        window.move(round(target["x"] + (rect[0] - target["x"]) / ratio), round(target["y"] + (rect[1] - target["y"]) / ratio))

    def foreign(self, pids):
        """The rectangles of the windows of other viewers (their process numbers). Only Windows tells."""
        return []

    def front(self, window):
        window.raise_()

    def keep_front(self, window, on):
        """Always in front of other windows, or no longer. The window itself is told, not the widget: Qt would make that one anew."""
        window.windowHandle().setFlag(type(window.windowType()).WindowStaysOnTopHint, on)

    def title_changes(self, message):
        """Does this message of the system mean that buttons in the title bar have to follow? Only on Windows."""
        return False

    def title_room(self, window, wide):
        """Where *wide* pixels (at 100 %) of buttons fit into the title bar, left of the buttons of the system; ``None`` = nowhere."""
        return None

    def lay(self, window, rect, below):
        """Put the buttons of the title bar at *rect*, directly in front of the window *below*. Only on Windows."""

    def covered(self, window):
        """Do other windows cover (nearly) all of it? Only Windows tells."""
        return False

    def terminal(self, inside):
        """The rectangle of the window in which the conversation runs, or ``None`` (see ``fullseye_view_terminal``)."""
        return terminals.find(inside, self.QtGui.QGuiApplication.platformName())

    def restore(self, window):
        window.setWindowState(window.windowState() & ~window.windowState().WindowMinimized)

    def here(self, window):
        """Bring the window to the virtual desktop on which the person is (Windows only). ``True`` when it had to come."""
        return False

    def mend(self, window):
        """Show a window anew that does not draw although it was asked several times."""
        self.again(window)

    def again(self, window):
        """Hide and show. Qt then takes the size that it remembers, not the one that the window had: so it is put back."""
        rect = self.rect(window)
        window.hide()
        window.show()
        self.move(window, rect)

    def redraw(self, window):
        window.repaint()
        for part in window.pane.findChildren(self.widget):
            part.update()

    def hidden_reason(self, window):
        return "" if window.isVisible() and not window.isMinimized() else "the window is minimized or hidden"

    def work_screen(self, screens):
        return places.main_screen(screens)


class WindowsDesktop(QtDesktop):
    """The same through the Windows interface: real pixels on every screen, whatever its scaling."""

    def __init__(self, QtGui, widget):
        super().__init__(QtGui, widget)
        import ctypes
        from ctypes import wintypes as w
        self.c, self.w = ctypes, w
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.dwm = ctypes.WinDLL("dwmapi")
        self.user.SetWindowPos.argtypes = (w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT)
        self.user.GetWindowRect.argtypes = (w.HWND, ctypes.POINTER(w.RECT))
        self.user.IsWindowVisible.argtypes = self.user.IsIconic.argtypes = (w.HWND,)
        self.user.ShowWindow.argtypes = (w.HWND, ctypes.c_int)
        self.user.GetForegroundWindow.restype = w.HWND
        self.dwm.DwmGetWindowAttribute.argtypes = (w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD)
        self.user.MonitorFromWindow.argtypes, self.user.MonitorFromWindow.restype = (w.HWND, w.DWORD), w.HANDLE
        self.each = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        self.user.EnumWindows.argtypes = (self.each, w.LPARAM)
        self.user.GetWindowLongW.argtypes = (w.HWND, ctypes.c_int)

    def screens(self):
        c, w, found = self.c, self.w, []

        class Info(c.Structure):
            _fields_ = [("size", w.DWORD), ("whole", w.RECT), ("free", w.RECT), ("flags", w.DWORD)]

        def one(monitor, _dc, _rect, _data):
            info = Info(c.sizeof(Info))
            if self.user.GetMonitorInfoW(w.HANDLE(monitor), c.byref(info)):
                x, y = w.UINT(96), w.UINT(96)
                try:
                    c.WinDLL("shcore").GetDpiForMonitor(w.HANDLE(monitor), 0, c.byref(x), c.byref(y))
                except OSError:
                    pass
                a, b = info.whole, info.free
                found.append({"number": 0, "main": bool(info.flags & 1), "x": a.left, "y": a.top, "width": a.right - a.left,
                              "height": a.bottom - a.top, "free": [b.left, b.top, b.right - b.left, b.bottom - b.top],
                              "scaling": round(x.value / 96, 3), "handle": monitor})
            return 1
        kind = c.WINFUNCTYPE(c.c_int, w.HANDLE, w.HDC, c.POINTER(w.RECT), w.LPARAM)
        self.user.EnumDisplayMonitors(None, None, kind(one), 0)
        if not found:
            return super().screens()
        found.sort(key=lambda s: (not s["main"], s["x"], s["y"]))
        for number, screen in enumerate(found, 1):
            screen["number"] = number
        return found

    def _frame(self, handle):
        """``(window rectangle, visible frame)``: Windows adds an invisible border for the mouse."""
        whole, seen = self.w.RECT(), self.w.RECT()
        self.user.GetWindowRect(handle, self.c.byref(whole))
        if self.dwm.DwmGetWindowAttribute(handle, 9, self.c.byref(seen), self.c.sizeof(seen)) != 0 or seen.right <= seen.left:
            seen = whole
        return whole, seen

    def rect(self, window):
        seen = self._frame(int(window.winId()))[1]
        return seen.left, seen.top, seen.right - seen.left, seen.bottom - seen.top

    def move(self, window, rect):
        handle = int(window.winId())
        if window.isMaximized() or window.isFullScreen():
            self.user.ShowWindow(handle, 4)                      # back to a normal window, without focus
        for _ in range(2):                                       # the second time after a change of the scaling
            whole, seen = self._frame(handle)
            left, top = seen.left - whole.left, seen.top - whole.top
            right, bottom = whole.right - seen.right, whole.bottom - seen.bottom
            if not all(0 <= v <= 40 for v in (left, top, right, bottom)):
                left = top = right = bottom = 0
            self.user.SetWindowPos(handle, None, rect[0] - left, rect[1] - top, rect[2] + left + right, rect[3] + top + bottom, 0x0014)

    def front(self, window):
        handle = int(window.winId())
        for after in (-1,) if window.always_front.isChecked() else (-1, -2):    # topmost and back again: on top, the keyboard stays where it is
            self.user.SetWindowPos(handle, self.w.HWND(after), 0, 0, 0, 0, 0x0013)

    def keep_front(self, window, on):
        self.user.SetWindowPos(int(window.winId()), self.w.HWND(-1 if on else -2), 0, 0, 0, 0, 0x0013)      # without activating it

    def title_changes(self, message):
        return self.w.MSG.from_address(int(message)).message in (0x0047, 0x001A, 0x031A, 0x02E0)     # placed; settings; theme; scaling

    def title_room(self, window, wide):
        """The title bar stays that of Windows. It gets the colour of the row below it; where that is refused (Windows 10) or not wanted
        (high contrast) the buttons stay in the row."""
        import studio_theme
        c, handle = self.c, self.w.HWND(int(window.winId()))
        contrast = (c.c_void_p * 2)()                            # HIGHCONTRASTW: size, flags, name of the scheme
        head = c.cast(contrast, c.POINTER(c.c_uint32))
        head[0] = c.sizeof(contrast)
        self.user.SystemParametersInfoW(0x0042, c.sizeof(contrast), contrast, 0)
        if head[1] & 1 or not self.user.IsWindowVisible(handle) or self.user.IsIconic(handle):
            return None
        for number, name in ((35, "chrome"), (36, "text")):
            red, green, blue = self.QtGui.QColor(studio_theme.colour(name)).getRgb()[:3]
            if self.dwm.DwmSetWindowAttribute(handle, self.w.DWORD(number), c.byref(self.w.DWORD(red | green << 8 | blue << 16)), 4) != 0:
                return None
        own, whole = self.w.RECT(), self._frame(handle)[0]
        if self.dwm.DwmGetWindowAttribute(handle, 5, c.byref(own), c.sizeof(own)) != 0 or own.right <= own.left:
            return None
        dpi = self.user.GetDpiForWindow(handle)
        width = round(wide * dpi / 96)
        if own.left - width < 120 * dpi / 96:                    # the title keeps some room
            return None
        edge = sum(self.user.GetSystemMetricsForDpi(n, dpi) for n in (33, 92)) if self.user.IsZoomed(handle) else 0     # off the screen
        return whole.left + own.left - width, whole.top + own.top + edge, width, own.bottom - own.top - edge

    def lay(self, window, rect, below):
        """Directly in front of the window *below*, without activating it and without changing the order of the others."""
        own, base = int(window.winId()), self.w.HWND(int(below.winId()))
        self.user.GetWindow.argtypes, self.user.GetWindow.restype = (self.w.HWND, self.w.UINT), self.w.HWND
        before = self.user.GetWindow(base, 3)
        after = before or (-1 if self.user.GetWindowLongW(base, -20) & 8 else 0)
        self.user.SetWindowPos(own, None if before == own else self.w.HWND(after), *rect, 0x0214 if before == own else 0x0210)

    def covered(self, window):
        """Looks at 25 points of the window. Whoever has clicked on a maximized terminal has it in front of the pictures."""
        own, (x, y, width, height) = int(window.winId()), self.rect(window)
        points = [(x + width * i // 10, y + height * j // 10) for i in range(1, 10, 2) for j in range(1, 10, 2)]

        def one(handle, _):                                      # from the front to this window
            if handle == own:
                return False
            hidden = self.w.DWORD(0)
            if (self.user.IsWindowVisible(handle) and not self.user.IsIconic(handle)
                    and not self.user.GetWindowLongW(handle, -20) & 0x08000020             # an overlay: click-through, never active
                    and not (self.dwm.DwmGetWindowAttribute(handle, 14, self.c.byref(hidden), 4) == 0 and hidden.value)):
                frame = self._frame(handle)[1]
                points[:] = [p for p in points if not (frame.left <= p[0] < frame.right and frame.top <= p[1] < frame.bottom)]
            return True
        self.user.EnumWindows(self.each(one), 0)
        return len(points) < 5

    def foreign(self, pids):
        found, number = [], self.w.DWORD(0)

        def one(handle, _):
            self.user.GetWindowThreadProcessId(self.w.HWND(handle), self.c.byref(number))
            if number.value in pids and self.user.IsWindowVisible(handle) and not self.user.IsIconic(handle):
                seen = self._frame(handle)[1]
                if seen.right - seen.left > 60 and seen.bottom - seen.top > 60:
                    found.append((seen.left, seen.top, seen.right - seen.left, seen.bottom - seen.top))
            return True
        if pids:
            self.user.EnumWindows(self.each(one), 0)
        return found

    def restore(self, window):
        self.user.ShowWindow(int(window.winId()), 4)

    def here(self, window):
        cloaked = self.w.DWORD(0)
        if self.dwm.DwmGetWindowAttribute(int(window.winId()), 14, self.c.byref(cloaked), 4) != 0 or not cloaked.value:
            return False
        self.again(window)                                       # a window that is shown again comes up on the desktop in use
        return True

    def redraw(self, window):
        """Draw now: a desktop that is not on the screen at the moment sends no request to draw."""
        self.user.RedrawWindow(self.w.HWND(int(window.winId())), None, None, 0x0181)
        super().redraw(window)

    def hidden_reason(self, window):
        handle = int(window.winId())
        if not self.user.IsWindowVisible(handle):
            return "Windows does not show the window"
        if self.user.IsIconic(handle):
            return "the window is minimized"
        cloaked = self.w.DWORD(0)
        if self.dwm.DwmGetWindowAttribute(handle, 14, self.c.byref(cloaked), 4) == 0 and cloaked.value:
            return "the window is on another virtual desktop"
        return ""

    def work_screen(self, screens):
        """The screen on which the person works: the one with the window that has the keyboard."""
        front = self.user.GetForegroundWindow()
        if front:
            handle = self.user.MonitorFromWindow(front, 2)
            for screen in screens:
                if screen.get("handle") == handle:
                    return screen
        return places.main_screen(screens)


# --------------------------------------------------------------------------- #
# the service
# --------------------------------------------------------------------------- #
def shortened(text, end):
    """The first *end* characters of a line and "...", never half of a number: "column: 18" for 186.5 would be wrong."""
    start = text.rfind(" ", 0, max(end, 0)) + 1                  # the word in which it ends
    word = text[start:].split(" ")[0]
    if start < end < start + len(word):                          # inside of it
        if not any(c.isdigit() for c in word):
            return text[:end] + "\u2026"
        end = start
    return text[:max(end, 0)].rstrip(" \u00b7") + " \u2026"


def same_item(one, other):
    """The same picture with the same words."""
    import numpy as np
    return (one["kind"] == other["kind"] and one["label"] == other["label"] and len(one["arrays"]) == len(other["arrays"])
            and all(a.dtype == b.dtype and a.shape == b.shape and np.array_equal(np.frombuffer(a, np.uint8), np.frombuffer(b, np.uint8))
                    for a, b in zip(one["arrays"], other["arrays"])))


def _viewer_worker(name):
    """最初の要求でスレッド起動を待たない。 / Start the worker before the GUI handles its first request."""
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)
    worker.submit(threading.get_ident).result()
    return worker


class _StateNotes:
    """最後の状態だけを GUI の外で書く。 / Write the latest snapshot off the GUI thread."""

    def __init__(self, path):
        self.path = path
        self.worker = _viewer_worker("viewer-state")
        self.lock = threading.Lock()
        self.pending, self.running, self.warning = None, False, None

    def write(self, state):
        with self.lock:
            self.pending = json.dumps(state)
            if not self.running:
                self.running = True
                self.worker.submit(self._write)

    def take_warning(self):
        with self.lock:
            warning, self.warning = self.warning, None
            return warning

    def _write(self):
        while True:
            with self.lock:
                text, self.pending = self.pending, None
                if text is None:
                    self.running = False
                    break
            try:
                handle = os.open(self.path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    file.write(text)
                os.replace(self.path + ".new", self.path)
            except BaseException as exc:                        # noqa: BLE001 - ワーカーを生かす / Keep the writer available after any failed write.
                with self.lock:
                    self.warning = "viewer state could not be saved (%s)" % type(exc).__name__

    def close(self, remove):
        self.worker.shutdown()
        if remove:
            for name in (self.path, self.path + ".new"):
                try:
                    os.unlink(name)
                except OSError:
                    pass


class Keepers:
    """Who keeps a window open: the MCP servers that have used it, and the client or terminal of the last call from a command line."""

    def __init__(self):
        self.servers, self.call, self.used = {}, None, time.monotonic()
        self.owner, self.stay, self.after = [], False, None      # after: when the last MCP server ended while its AI client went on

    @staticmethod
    def _key(server):
        return "%s-%s" % (server["pid"], server["start"])

    def add(self, header):
        self.used = time.monotonic()
        server = header.get("server")
        if server:
            self.servers[self._key(server)] = server
            self.owner, self.stay, self.after = list(header["owner"].get("watch") or []), bool(header["owner"].get("stay")), None
        else:
            self.call = {"watch": list(header["owner"].get("watch") or []), "last": time.monotonic()}

    def drop(self, server):
        if self.servers.pop(self._key(server), None) is None or self.servers or self.call is not None:
            return
        first = self.owner[0] if self.owner else None            # it was the only one
        if first and self.stay:                                  # an AI that answers one question: the windows stay with the terminal
            self.call = {"watch": list(self.owner), "last": -math.inf}
        elif first and first.get("kind") in ("agent", "unknown") and owners.alive(first):
            self.after = time.monotonic()
        else:
            self.used = -math.inf

    def state(self):
        """What a new viewer needs to go on watching."""
        return {"servers": list(self.servers.values()), "call": self.call["watch"] if self.call else None, "owner": self.owner,
                "stay": self.stay, "after": self.after is not None}

    def known(self):
        """Is there a program that still runs and may show pictures again?"""
        return any(map(owners.alive, [*self.servers.values(), *((self.call or {}).get("watch") or ()), *self.owner[:1]]))

    @classmethod
    def restore(cls, state):
        """From :meth:`state`; ``None`` when nobody of them runs any more."""
        one = cls()
        one.servers = {cls._key(s): s for s in state.get("servers") or () if owners.alive(s)}
        call = [e for e in state.get("call") or () if owners.alive(e)]
        one.call = {"watch": call, "last": -math.inf} if call else None
        one.owner, one.stay = list(state.get("owner") or ()), bool(state.get("stay"))
        if not one.servers and not call:
            if not one.owner or not owners.alive(one.owner[0]):
                return None if one.owner or state.get("servers") or state.get("call") else one
            one.after = time.monotonic()
        return one

    def left(self, known=False):
        """Is somebody left? Where nobody can be watched the answer is yes for :data:`IDLE_SECONDS` after the last use.
        *known* (no window is open): while an MCP server runs, else only for :data:`EMPTY_SECONDS`; the numbers of the windows go on from
        the notes when the process has ended."""
        for key in [k for k, entry in self.servers.items() if not owners.alive(entry)]:
            self.drop(self.servers[key])
        call, now = self.call, time.monotonic()
        while call is not None and call["watch"] and not owners.alive(call["watch"][0]):
            entry = call["watch"].pop(0)
            if entry.get("kind") != "unknown" or now - call["last"] > WRAPPER_SECONDS:
                call = self.call = None                          # the client or the terminal itself has ended
                self.used = self.used if self.servers else -math.inf
        if self.servers or call is not None and call["watch"] and not known:
            return True
        if known:
            return now - self.used <= EMPTY_SECONDS and call is not None and bool(call["watch"])
        if self.after is not None and call is None:
            return now - self.after <= GRACE_SECONDS and owners.alive(self.owner[0])
        return now - self.used <= IDLE_SECONDS


def serve(endpoint, instance=None):
    """Run the viewer until its last window is closed. Returns the exit code of the process."""
    lock = single(endpoint)
    if lock is None:
        return 3
    for name in list(os.environ):                                # variables of other Qt programs lead to foreign plugins
        if name.startswith(("QT_", "QML")) and name not in KEEP_ENVIRONMENT:
            del os.environ[name]
    if os.environ.get("DISPLAY") and os.environ.get("WAYLAND_DISPLAY") and os.environ.get("QT_QPA_PLATFORM", "wayland").startswith("wayland"):
        os.environ["QT_QPA_PLATFORM"] = "xcb;wayland"            # only through XWayland can a program say where its windows go
    from PySide6 import QtCore, QtGui, QtNetwork, QtWidgets
    from shiboken6 import isValid

    import fullseye_time_widget
    import fullseye_view
    import studio_theme
    from fullseye_view import CLIENT_WORDS, RESERVED, good_client, good_name, plain, window_number, window_words
    from fullseye_view_widget import icon, tr

    Qt = QtCore.Qt
    app = QtWidgets.QApplication(["Fullseye"])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Fullseye")                           # no display name: Qt would write it behind every title
    offscreen = app.platformName() in ("offscreen", "minimal")
    if os.name == "nt" and not offscreen:
        import ctypes
        try:
            ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID("Fullseye.Viewer")
        except (OSError, AttributeError):
            pass
        desktop = WindowsDesktop(QtGui, QtWidgets.QWidget)
    else:
        desktop = QtDesktop(QtGui, QtWidgets.QWidget)
    try:
        from studio_settings import open_settings
        studio_theme.set_current(str(open_settings().value("ui/theme", studio_theme.DEFAULT_THEME)))
    except Exception:                                            # noqa: BLE001 - the default colours are fine
        pass
    from fullseye_view_widget import language
    app.setStyleSheet(studio_theme.build_qss(lang=language(), text_px=QtGui.QFontMetrics(app.font()).height()))
    app.setWindowIcon(program_icon(QtGui, QtCore))
    pane_classes = {}

    def connected(socket):
        return isValid(socket) and socket.state() == QtNetwork.QLocalSocket.LocalSocketState.ConnectedState

    def load_pane(kind):
        """ペインの依存を読み込む。Qt のクラスと部品は GUI 側で作る。 / Import dependencies, leaving Qt object creation on the GUI thread."""
        module = import_module(fullseye_view.KINDS[kind].pane)
        import_module("native_kernels" if kind == "picture" else "studio_panels")
        if kind == "3d":
            import_module("fullseye_view_cube")._faces_for_paint()
            import_module("fullseye_view_nook")
        return module

    def pane_class(kind):
        if kind not in pane_classes:
            if kind not in fullseye_view.KINDS:
                raise ValueError("this viewer does not know content of the kind %r" % (kind,))
            future = modules.get(kind)
            try:
                module = future.result() if future is not None else load_pane(kind)
            except Exception:
                modules.pop(kind, None)                          # 次の表示で再試行 / Retry on the next show.
                raise
            make = getattr(module, kind + "_pane", None) or module.pane_class      # a module with several kinds has text_pane, table_pane ...
            pane_classes[kind] = make(QtWidgets, QtGui, QtCore)
        return pane_classes[kind]

    class Line(QtWidgets.QLabel):
        """The line at the bottom of a window; when it is too long, the end is left out and the whole is in the tooltip."""
        whole = ""

        def setText(self, text):
            self.whole = text
            self.fit()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.fit()

        def fit(self):
            text, room, metrics = self.whole, max(1, self.width() - 16), self.fontMetrics()
            if metrics.horizontalAdvance(text) > room:
                text = shortened(text, len(metrics.elidedText(text, Qt.TextElideMode.ElideRight, room)) - 1)
            self.setToolTip(tips.tip(text, self.whole))
            self.setAccessibleName(self.whole)                   # a screen reader reads all of it
            super().setText(text)

    class Strip(QtWidgets.QListWidget):
        """The last results as small pictures: click one, or use the arrow keys."""

        chosen = QtCore.Signal(int)
        SIZE = QtCore.QSize(76, 46)

        def __init__(self, parent):
            super().__init__(parent)
            self.lines = 0                                       # of the longest label that has been here
            self.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
            self.down = False                                    # a column beside the picture instead of a row
            self.setMovement(QtWidgets.QListView.Movement.Static)
            self.setWrapping(False)
            self.setIconSize(self.SIZE)
            self.ensurePolished()
            metrics = self.fontMetrics()
            grid = QtCore.QSize(max(112, metrics.horizontalAdvance("step 10: median") + 18), self.high(0))
            self.setGridSize(grid)
            self.setUniformItemSizes(True)
            self.setWordWrap(False)
            self.setTextElideMode(Qt.TextElideMode.ElideNone)
            self.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.lie(False)
            self.setStyleSheet(studio_theme.fill(
                "QListWidget {{ background: {chrome}; border: none; border-radius: 0; padding: 0; }}"
                "QListWidget::item {{ height: @px; padding: 2px; color: {muted}; }}"
                "QListWidget::item:hover {{ background: {chrome}; color: {text}; }}"          # filled is only the one that is shown
                "QListWidget::item:selected {{ background: {hover}; color: {text}; border: 1px solid {accent}; }}").replace("@", str(grid.height() - 4)))
            self.itemClicked.connect(lambda item: self.chosen.emit(self.row(item)))

        def lie(self, down):
            """A row, or a column that is scrolled up and down."""
            self.down = down
            self.setFlow(QtWidgets.QListView.Flow.TopToBottom if down else QtWidgets.QListView.Flow.LeftToRight)
            self.setMinimumSize(0, 0)
            self.setMaximumSize(16777215, 16777215)
            self.setFixedWidth(self.across(down)) if down else self.setFixedHeight(self.across(down))

        def across(self, down):
            return (self.gridSize().width() if down else self.gridSize().height()) + 4

        def high(self, lines):
            """The height of one small picture with so many lines below it."""
            return self.SIZE.height() + lines * self.fontMetrics().lineSpacing() + 14

        def hold(self, lines):
            """Room for so many lines below every picture."""
            old, self.lines = self.gridSize().height(), lines
            if self.high(lines) == old:
                return
            self.setGridSize(QtCore.QSize(self.gridSize().width(), self.high(lines)))
            self.lie(self.down)
            self.setStyleSheet(self.styleSheet().replace("height: %dpx" % (old - 4), "height: %dpx" % (self.high(lines) - 4)))
            for index in range(self.count()):
                self.item(index).setSizeHint(self.gridSize() - QtCore.QSize(4, 2))

        def add_result(self, icon, label, time=""):
            """One more small picture with its label on at most two lines. What does not fit is cut in the middle: steps differ at the end.
            *time*: how long this step took, on a line of its own. The strip is as high as the longest label needs: it grows with one, and becomes low
            again only when it is empty, so that the picture above does not jump with every result."""
            metrics, width = self.fontMetrics(), self.gridSize().width() - 14
            first, rest = "", label
            if metrics.horizontalAdvance(label) > width:
                pieces, glue = (label.split(" "), " ") if " " in label.strip() else (list(label), "")
                fits = [n for n in range(1, len(pieces)) if metrics.horizontalAdvance(glue.join(pieces[:n])) <= width]
                if fits:
                    first, rest = glue.join(pieces[:fits[-1]]) + "\n", glue.join(pieces[fits[-1]:])
            seen = metrics.elidedText(rest, Qt.TextElideMode.ElideMiddle, width)
            text = first + seen + (time and "\n" + time)
            text = text.strip("\n")                              # only a time, without a label
            needed = text.count("\n") + 1 if text else 0
            self.hold(max(needed, self.lines) if self.count() else needed)
            entry = QtWidgets.QListWidgetItem(icon, text)
            entry.setToolTip(tips.tip(seen, rest) and tips.plain(label))
            entry.setData(Qt.ItemDataRole.UserRole, label)
            entry.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            entry.setSizeHint(self.gridSize() - QtCore.QSize(4, 2))
            self.addItem(entry)

        def wheelEvent(self, event):
            bar = self.verticalScrollBar() if self.down else self.horizontalScrollBar()
            bar.setValue(bar.value() - (event.angleDelta().y() or event.angleDelta().x()) // 2)
            event.accept()

    class Slide(QtCore.QObject):
        """What stands at an edge of the window and can hide there like the task bar of Windows: the buttons, the small pictures. Hidden, it leaves a
        line at its edge. It comes out over the content, so that nothing moves: for the mouse at the edge, for the keyboard, for a touch."""

        def __init__(self, window, body, thing, box, name):
            super().__init__(window)
            self.window, self.body, self.thing, self.box = window, body, thing, box      # body: the part of the window at whose edge it stands
            self.side, self.hides, self.near, self.keyed, self.popped, self.until = "top", False, False, False, False, 0.0
            self.trace = QtWidgets.QWidget(body)                 # the line, beside the content and never over it
            self.trace.setObjectName("trace")
            self.trace.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self.trace.setToolTip(name)
            self.trace.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.trace.hide()
            self.coming = QtCore.QTimer(self, singleShot=True, interval=rows.WAIT)      # not for a mouse that only passes, or that clicks at once
            self.coming.timeout.connect(self.come)
            self.leaving = QtCore.QTimer(self, singleShot=True, interval=rows.LEAVE)
            self.leaving.timeout.connect(self.leave)
            self.dark = QtCore.QTimer(self, singleShot=True, interval=rows.NEWS)
            self.dark.timeout.connect(self.dim)
            self.dim()

        def dim(self):
            self.trace.setStyleSheet(studio_theme.fill("#trace {{ background: {line}; border: 1px solid {muted}; }}"))

        def shine(self):
            """Something new has come to what is hidden: the line says so, nothing opens."""
            if self.hides and self.thing.isHidden():
                self.trace.setStyleSheet(studio_theme.fill("#trace {{ background: {accent_hi}; }}"))
                self.dark.start()

        def stand(self, side, hides, widths):
            """Put it on this side of its body, in a place of its own or hidden. *widths*: how thick it is as a row and as a column."""
            Way, one, down = QtWidgets.QBoxLayout.Direction, self.thing, side in ("left", "right")
            began, self.side, self.hides = hides and not self.hides, side, hides
            self.box.removeWidget(one)
            self.box.setDirection({"top": Way.TopToBottom, "bottom": Way.BottomToTop, "left": Way.LeftToRight, "right": Way.RightToLeft}[side])
            self.box.setContentsMargins(*(rows.LINE if hides and side == edge and not self.window.tidy else 0 for edge in ("left", "top", "right", "bottom")))
            one.setMinimumSize(0, 0)
            one.setMaximumSize(16777215, 16777215)
            one.setFixedWidth(widths[1]) if down else one.setFixedHeight(widths[0])
            self.thick = widths[down]
            self.trace.setVisible(hides and not self.window.tidy)
            if not hides:
                self.box.insertWidget(0, one)
                self.leaving.stop()
            return began

        def out(self):
            return self.hides and not self.thing.isHidden()

        def come(self, stay=0):
            """It comes out and stays at least *stay* ms."""
            if not self.hides or self.window.tidy:
                return
            self.until = max(self.until, time.monotonic() + stay / 1000)
            if self.thing.isHidden():
                self.window.lay_over()
                self.thing.show()
                self.thing.raise_()
                self.window.help.raise_()
                self.window.show_signs()
            self.leaving.start(max(rows.LEAVE, stay))

        def go(self):
            self.near, self.until = False, 0.0
            self.coming.stop()
            if self.hides:
                self.thing.hide()
                self.window.show_signs()

        def leave(self):
            """It goes again, unless the mouse, the keyboard or a menu of this window is at it."""
            if not self.out():
                return
            popup, left = app.activePopupWidget(), self.until - time.monotonic()
            while popup is not None and popup is not self.window:            # the menu, a menu in it, a list of a button
                popup = popup.parentWidget()
            if popup is not None:
                self.popped = True
            elif self.popped:                                    # the menu had the mouse: where is it now?
                self.popped = False
                self.window.point(self.window.mapFromGlobal(QtGui.QCursor.pos()))
            elif self.near or self.keyed:
                return                                           # the mouse or the keyboard says when it goes
            elif left <= 0:
                self.go()
                return
            self.leaving.start(max(rows.LEAVE, round(left * 1000)))

        def edge(self, spot):
            """Is this place of the window at the edge? Beside buttons that stand at the same edge only the line counts."""
            room = QtCore.QRect(self.body.mapTo(self.window, QtCore.QPoint(0, 0)), self.body.size())
            gap = {"top": spot.y() - room.top(), "bottom": room.bottom() - spot.y(), "left": spot.x() - room.left(), "right": room.right() - spot.x()}[self.side]
            along = room.left() <= spot.x() <= room.right() if self.side in ("top", "bottom") else room.top() <= spot.y() <= room.bottom()
            beside = any(o is not self and o.side == self.side and not o.hides and not o.thing.isHidden() and self.body.isAncestorOf(o.body)
                         for o in self.window.slides)
            return along and -rows.LINE - 2 <= gap < (rows.LINE + 2 if beside else rows.EDGE)

    class Window(QtWidgets.QMainWindow):
        """One named window of a conversation."""

        def __init__(self, conversation, name, number):
            super().__init__(None, Qt.WindowType.Window)
            self.conversation, self.name, self.number = conversation, name, number
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.results, self.index = [], -1
            self.former = []                                     # names that the person has replaced: the AI still says them
            self.pane, self.tools, self.selectors, self.told_mark = None, None, None, None
            self.serial_shown = 0                                # last serial that has really been drawn
            self.asked, self.aim = None, None                    # rectangle after the last change made by a call; the one it aims at
            self.wish = (None, None)                             # place (parsed) and screen that the last call asked for
            self.word, self.fixed = None, False                  # word for the place it was given; was it given in pixels?
            self.keepers = Keepers()
            self.what = ""
            self.by_call = False                                 # closed by a call, not by the person
            self.alone = 0.0                                     # since when it is
            self.outlived = False                                # its conversation has ended while it was pinned: only the person closes it
            self.pin = self.switch("Pin: it stays here until you close it", "pin", "Pin")
            self.pin.toggled.connect(lambda _on: self.sign())
            self.always_front = self.switch("Always in front", "front", "Top")
            self.always_front.toggled.connect(lambda on: desktop.keep_front(self, on))
            body = QtWidgets.QWidget(self)
            self.box = QtWidgets.QVBoxLayout(body)
            self.box.setContentsMargins(0, 0, 0, 0)
            self.box.setSpacing(0)
            self.menu = None
            self.tidy, self.kept = False, frozenset()            # ready for a screenshot; what was hidden before that
            self.before, self.carried, self.heeded = None, frozenset(), None       # hidden before "hide all"; from the last pane; what the eye shows
            self.make_eye()
            self.hall = QtWidgets.QWidget(body)                  # the small pictures at the outer side, and all the rest but the line at the foot
            self.wings = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.BottomToTop, self.hall)
            self.core = QtWidgets.QWidget(self.hall)
            self.stack = QtWidgets.QVBoxLayout(self.core)
            self.stage = QtWidgets.QWidget(self.core)            # the buttons and the pane, on whichever side the buttons are
            self.halves = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.TopToBottom, self.stage)
            for layout in (self.wings, self.stack, self.halves):
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(0)
            self.side, self.hides, self.decided = "top", False, None      # where the buttons are; do they hide; for what that was decided
            # A picture that gets its new size says so in the middle of the layout. The buttons turned at once, and the layout then went on with the
            # places from before: the column stayed as short as a row is high, and the picture as wide as without a column. So: when that is done.
            self.turning = QtCore.QTimer(self, singleShot=True, interval=0)
            self.turning.timeout.connect(self.turn)
            self.needs = 0, 0                                    # the length of a row and of a column with all buttons
            self.picking = False                                 # a click in the content at an edge: what hides there does not come
            self.pressed = None                                  # where a button of the mouse went down in the content
            self.bar = QtWidgets.QWidget(self.stage)             # a row of its own: buttons cover nothing that is drawn in the picture
            self.bar.setObjectName("view_bar")
            self.bar.setFixedHeight(BAR)
            self.bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self.bar.setStyleSheet(studio_theme.fill(
                "#view_bar {{ background: {chrome}; }}"
                " QToolButton[iconOnly=\"false\"] {{ padding: 0 2px; font-size: 11px; font-weight: 700; color: {muted}; }}"
                " QToolButton:checked {{ background: {accent}; border-color: {accent}; color: {chrome}; }}"
                " QToolButton:checked:hover {{ background: {accent_hi}; border-color: {accent_hi}; color: {chrome}; }}"
                " QToolButton:focus {{ border: 2px solid {accent_hi}; }}"))
            probe = QtWidgets.QToolButton(self.bar)              # measured in the letters that the style really gives to such a button
            probe.setProperty("iconOnly", False)
            probe.ensurePolished()
            letters = probe.fontMetrics()
            self.word_size = max(24, max(letters.horizontalAdvance(tr(w)) for w in ("Pin", "Top")) + 10), 16 + letters.height() + 5      # in a column ON and OFF stand below the drawing
            self.column = max(BAR, self.word_size[0] + 4)
            probe.setParent(None)
            probe.deleteLater()
            self.bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.bar.customContextMenuRequested.connect(lambda at: self.row_menu(self.bar.mapToGlobal(at)))
            self.row = Slide(self, self.stage, self.bar, self.halves, tr("Buttons"))
            self.row.trace.customContextMenuRequested.connect(lambda at: self.row_menu(self.row.trace.mapToGlobal(at)))
            self.signs = QtWidgets.QLabel(self.stage)            # hidden buttons: that the pin or "always in front" is on is still seen
            self.signs.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.signs.setStyleSheet(studio_theme.fill("QLabel {{ background: {accent}; border-radius: 3px; padding: 1px 2px; }}"))
            self.signs.hide()
            self.make_choices()
            self.menu_action = QtGui.QAction(icon(QtGui, QtCore, "menu"), tr("Menu"), self)
            self.menu_action.setToolTip("%s (F10)\n%s" % (tr("Menu"), tr("Everything that this window can do, with names and keys")))
            self.menu_action.setShortcut(QtGui.QKeySequence("F10"))
            self.menu_action.triggered.connect(self.open_menu)
            self.addAction(self.menu_action)
            self.help_action = QtGui.QAction(icon(QtGui, QtCore, "help"), guide.word("title"), self)
            self.help_action.setToolTip("%s (F1)" % guide.word("title"))
            self.help_action.setShortcut(QtGui.QKeySequence("F1"))
            self.help_action.triggered.connect(lambda _checked=False: self.show_tour())
            self.addAction(self.help_action)
            self.ask_action = QtGui.QAction(tr("Ask an AI…"), self)
            self.ask_action.triggered.connect(lambda _checked=False: self.ask_ai())
            self.suggest_action = QtGui.QAction(tr("Suggestion box…"), self)
            self.suggest_action.setIcon(fullseye_suggest_icon._icon())
            self.suggest_action.setObjectName("suggest")
            self.suggest_action.triggered.connect(lambda _checked=False: self.open_suggest())
            self.help = QtWidgets.QToolButton(self.stage)        # always at the top right, whatever the other buttons do
            self.help.setDefaultAction(self.help_action)
            self.help.setObjectName("help")
            self.help.installEventFilter(self)
            self.help.setAccessibleName(guide.word("title"))
            self.help.setIconSize(QtCore.QSize(18, 18))
            self.help.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.help.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.help.setStyleSheet(studio_theme.fill("QToolButton {{ background: {chrome}; color: {text}; border: 1px solid {chrome}; border-radius: 4px; padding: 0 3px; }}"
                                                      " QToolButton:hover {{ background: {hover}; }} QToolButton:focus {{ border: 2px solid {accent_hi}; }}"))
            self.has_told = False                                # has this window told, or tried to
            self.teller = QtWidgets.QFrame(body)
            self.teller.setObjectName("teller")
            self.teller.setStyleSheet(studio_theme.fill("#teller {{ background: {chrome}; border: 1px solid {accent}; border-radius: 5px; }} QLabel {{ background: transparent; color: {text}; }}"))
            line = QtWidgets.QHBoxLayout(self.teller)
            line.setContentsMargins(8, 3, 4, 3)
            self.telling_words = QtWidgets.QLabel(self.teller)
            self.telling_words.setTextFormat(Qt.TextFormat.PlainText)
            self.telling_words.setWordWrap(True)
            line.addWidget(self.telling_words, 1)
            self.no_more = QtWidgets.QToolButton(self.teller)
            self.no_more.setText("×")
            self.no_more.setToolTip(guide.word("never"))
            self.no_more.setAccessibleName(guide.word("never"))
            self.no_more.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.no_more.clicked.connect(lambda: self.end_telling(True))
            line.addWidget(self.no_more, 0, Qt.AlignmentFlag.AlignTop)
            self.teller.hide()
            self.main = self.group([self.menu_action])
            self.main.move(3, 3)
            self.keeper = self.group([self.keep_row])
            self.show_keeper()
            self.switches = self.group([self.veil, self.pin, self.always_front], 58)      # room for a short name: no change of width when switched
            self.eye = self.switches.findChildren(QtWidgets.QToolButton)[0]        # it goes first when there is little room
            self.busy = False
            self.over = QtWidgets.QWidget(self, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
                                          | Qt.WindowType.WindowDoesNotAcceptFocus)          # the same switches in the title bar
            self.over.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.over.setObjectName("view_bar")
            self.over.setStyleSheet(self.bar.styleSheet())
            line = QtWidgets.QHBoxLayout(self.over)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(self.group([self.veil, self.pin, self.always_front], 58, 22), 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.over_eye = self.over.findChildren(QtWidgets.QToolButton)[0]
            for button in self.over.findChildren(QtWidgets.QToolButton):
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            for switch in (self.pin, self.always_front):
                switch.toggled.connect(self.show_signs)
            self.bar.installEventFilter(self)
            self.stage.installEventFilter(self)
            self.halves.addWidget(self.bar)
            self.stack.addWidget(self.stage, 1)
            self.box.addWidget(self.hall, 1)
            self.number_line = QtWidgets.QLabel(body)            # what was counted or measured in the picture that is shown
            self.number_line.setTextFormat(Qt.TextFormat.PlainText)
            self.number_line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.number_line.setMinimumWidth(1)
            self.number_line.setStyleSheet(studio_theme.fill("QLabel {{ background: {chrome}; color: {text}; font-size: @px; font-weight: 700;"
                                                             " padding: 4px 10px; }}").replace("@", str(round(self.fontMetrics().height() * 1.3))))
            self.number_line.hide()
            self.stack.addWidget(self.number_line)
            self.mark_line = QtWidgets.QLabel(body)              # over the lower edge of the picture: it must not move it under the mouse
            self.mark_line.setTextFormat(Qt.TextFormat.PlainText)
            self.mark_line.setWordWrap(True)
            self.mark_line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.mark_line.setStyleSheet(studio_theme.fill(
                "QLabel {{ background: {chrome_rgba}; color: {text}; border: 1px solid {annot}; border-radius: 5px; padding: 3px 8px; }}"))
            self.mark_line.hide()
            self.shelf = QtWidgets.QWidget(self.hall)            # the last results as small pictures, with a button of their own
            self.shelf.setObjectName("shelf")
            self.shelf.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self.shelf.setStyleSheet(studio_theme.fill("#shelf {{ background: {chrome}; border: 1px solid {line}; }}"))
            self.shelf_box = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight, self.shelf)
            self.shelf_box.setContentsMargins(1, 1, 1, 1)
            self.shelf_box.setSpacing(0)
            self.strip = Strip(self.shelf)
            self.strip.chosen.connect(self.turn_to)
            self.shelf_box.addWidget(self.strip, 1)
            self.keep_list.setParent(self.shelf)
            self.shelf_box.addWidget(self.keep_list, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
            self.shelf.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.shelf.customContextMenuRequested.connect(lambda at: self.row_menu(self.shelf.mapToGlobal(at), "list"))
            self.wings.addWidget(self.shelf)
            self.wings.addWidget(self.core, 1)
            self.list = Slide(self, self.hall, self.shelf, self.wings, tr("Small pictures"))
            self.list.trace.customContextMenuRequested.connect(lambda at: self.row_menu(self.list.trace.mapToGlobal(at), "list"))
            self.slides = (self.list, self.row)                  # from the outside: at the same edge the buttons come inside of the small pictures
            self.listed = self.cubed = None
            self.line = Line(body)
            self.line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.line.setMinimumWidth(1)
            self.badge = QtWidgets.QLabel(body)
            self.badge.setTextFormat(Qt.TextFormat.RichText)
            self.setWindowIcon(conversation.icon)
            foot = QtWidgets.QWidget(body)
            foot.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            foot.setStyleSheet(studio_theme.fill("QWidget {{ background: {chrome}; }} QLabel {{ color: {muted}; padding: 3px 6px; }}"))
            self.badge.setStyleSheet(studio_theme.fill("QLabel {{ color: {accent_hi}; font-weight: 700; padding: 3px 4px 3px 8px; }}"))
            row = QtWidgets.QHBoxLayout(foot)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            row.addWidget(self.badge)
            row.addWidget(self.line, 1)
            self.suggest = QtWidgets.QPushButton(tr("Suggestion box…"), foot)      # beside the line, only after something could not be done
            self.suggest.setObjectName("suggest")
            self.suggest.setFlat(True)
            self.suggest.setIcon(fullseye_suggest_icon._icon())
            self.suggest.setAccessibleName(tr("Suggestion box…"))
            self.suggest.setMinimumWidth(1)                      # it never keeps the window from being made small: then the words go, see place_suggest
            self.suggest.setStyleSheet(studio_theme.fill("QPushButton {{ color: {accent_hi}; background: transparent; border: 1px solid {line}; border-radius: 4px; padding: 1px 8px; min-width: 0; }}"
                                                         " QPushButton:hover {{ background: {hover}; }} QPushButton:focus {{ border: 1px solid {accent_hi}; }}"))
            self.suggest.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.suggest.clicked.connect(lambda _checked=False: self.open_suggest())
            self.suggest.hide()
            row.addWidget(self.suggest)
            self.times = fullseye_time_widget.row_class(QtWidgets, QtGui, QtCore)(body)
            self.times.chosen.connect(self.turn_to_step)
            self.stack.addWidget(self.times)
            self.box.addWidget(foot)
            self.setCentralWidget(body)
            self.note = QtWidgets.QLabel(body)
            self.note.setStyleSheet(studio_theme.fill(
                "QLabel {{ background: {chrome}; color: {text}; border: 1px solid {accent}; border-radius: 5px; padding: 5px 12px; }}"))
            self.note.hide()
            self.note_timer = QtCore.QTimer(self, singleShot=True, interval=2000)
            self.note_timer.timeout.connect(self.note.hide)
            for keys, step in ((("Left", "Alt+Left"), -1), (("Right", "Alt+Right"), 1)):
                for key in keys:
                    QtGui.QShortcut(QtGui.QKeySequence(key), self, lambda s=step: self.step(s))
            QtGui.QShortcut(QtGui.QKeySequence("Ctrl+W"), self, self.close)

        # -- the switches: a call may set both, but only the person takes the pin out --------- #
        def switch(self, text, picture, short):
            """A switch with its name: two buttons that only say OFF do not tell which is which. On: filled, and another drawing."""
            action = QtGui.QAction(tr(text), self, checkable=True)
            action.setToolTip(tr(text))
            look = icon(QtGui, QtCore, picture + "_off")         # another drawing when it is on, dark on a filled button, and the word
            chosen = icon(QtGui, QtCore, picture, studio_theme.colour("chrome")).pixmap(40, 40)
            look.addPixmap(chosen, QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
            action.setIcon(look)
            action.setIconVisibleInMenu(False)                   # there it has a check mark
            action.setIconText(tr(short))
            return action

        # -- what lies over the content --------------------------------------------------- #
        def make_eye(self):
            """The eye hides all that is laid over the content, and brings back what was seen before; the same action on the buttons, in the menus, on H."""
            self.veil, self.tidy_action = QtGui.QAction(self), QtGui.QAction(self)
            for action, name, key, run in ((self.veil, "veil", "H", self.turn_eye), (self.tidy_action, "tidy", "Shift+H", lambda: self.set_tidy(not self.tidy))):
                action.setObjectName(name)
                action.setShortcut(QtGui.QKeySequence(key))
                action.setIconVisibleInMenu(False)
                action.triggered.connect(lambda _checked=False, r=run: r())
                self.addAction(action)
            self.layers = {}
            for name, text in overlays.NAMES.items():
                action = self.layers[name] = QtGui.QAction(tr(text), self, checkable=True)
                action.setObjectName("overlay_" + name)
                action.triggered.connect(lambda on, n=name: self.hide_overlays(self.pane.hidden - {n} if on else self.pane.hidden | {n}))
            self.heeding = QtCore.QTimer(self, singleShot=True, interval=0)      # a paint, a click, a zoom: is there something else now?
            self.heeding.timeout.connect(self.heed)

        def heed(self):
            """The eye says whether anything is seen over the content; pale: there is nothing."""
            if self.pane is None:
                return
            there = self.pane.overlays()
            now = bool(there), any(there.values()), self.tidy
            if now == self.heeded:
                return
            self.heeded = now
            hidden = self.tidy or bool(there) and not any(there.values())
            eye, pale = icon(QtGui, QtCore, "eye_off" if hidden else "eye"), QtGui.QColor(studio_theme.colour("muted"))
            pale.setAlpha(110)                                   # the style alone hardly makes a light drawing paler
            eye.addPixmap(icon(QtGui, QtCore, "eye", pale).pixmap(40, 40), QtGui.QIcon.Mode.Disabled)
            self.veil.setIcon(eye)
            self.veil.setEnabled(bool(there) or self.tidy)
            self.veil.setText(tr("Bring everything back (Esc)" if self.tidy else "Show it again" if hidden else "Hide all that is laid over the content"))
            self.veil.setToolTip(self.veil.text() + " (H)" if self.veil.isEnabled() else tr("Nothing is laid over this content"))
            self.tidy_action.setText(tr("Bring everything back (Esc)" if self.tidy else "Tidy for a screenshot"))
            for button in (self.eye, self.over_eye):
                button.setAccessibleName(self.veil.text())

        def hide_overlays(self, names):
            self.pane.hidden = names
            self.tell_mark()
            self.heed()

        def turn_eye(self):
            """Hide all of it, or bring back what was seen before."""
            there = self.pane.overlays()
            if self.tidy:
                self.set_tidy(False)
            elif any(there.values()):
                self.before = self.pane.hidden
                self.hide_overlays(overlays.ALL)
            else:
                before = self.before or frozenset()
                self.hide_overlays(before if set(there) - before else frozenset())

        def set_tidy(self, on):
            """Ready for a screenshot: only the content. Esc, the right mouse button and the eye in the title bar bring everything back."""
            if on == self.tidy or self.pane is None:
                return
            if on:
                self.kept = self.pane.hidden
            self.tidy = on
            self.end_telling()
            self.pane.set_tidy(on)
            self.pane.hidden = overlays.ALL if on else self.kept
            self.listed = self.cubed = None
            self.put_row(self.side, on or service.edges["buttons"]["show"] == "near")
            self.fit_strip()
            self.set_cube()
            for slide in self.slides if on else ():
                slide.go()
            self.show_signs()
            self.tell_mark()
            self.heed()
            if not on:
                self.note.hide()                                 # it says how to come back
                self.turn()
            else:
                self.say(tr("Esc or the right mouse button brings everything back"))

        def overlay_words(self, words=None):
            """What a call asks for, in the words of ``fullseye_view_overlays.read``; the answer says what is seen now."""
            if words:
                wish = overlays.read(words, self.pane.hidden)
                if wish == "tidy":
                    self.set_tidy(True)
                elif wish == "back":
                    if self.tidy or not any(self.pane.overlays().values()):
                        self.turn_eye()
                else:
                    if wish == overlays.ALL and any(self.pane.overlays().values()):
                        self.before = self.pane.hidden
                    self.hide_overlays(wish)
            there = self.pane.overlays()
            parts = ["%s: %s" % (word, ", ".join(names)) for word, names in (
                ("shown", [n for n, seen in there.items() if seen]), ("hidden", [n for n, seen in there.items() if not seen])) if names]
            return ("tidy for a screenshot, " if self.tidy else "") + ("; ".join(parts) or "nothing is laid over the content now")

        lines = None

        def line_of(self, part):
            """The separator in this part of the menus: one for all the times that they are opened."""
            self.lines = self.lines or {}
            if part not in self.lines:
                self.lines[part] = QtGui.QAction(self)
                self.lines[part].setSeparator(True)
            return self.lines[part]

        def overlay_actions(self):
            """For the menus: all of it, then each thing that there is now with a check, then the screenshot."""
            self.heed()
            line = self.line_of("overlays")
            there = self.pane.overlays()
            for name, seen in there.items():
                self.layers[name].setChecked(seen)
            each = self.pane.each_inset() if "insets" in there and hasattr(self.pane, "each_inset") else None
            return [self.veil, *(a for name in there for a in [self.layers[name], *([each.menuAction()] if each and name == "insets" else [])]), line, self.tidy_action]

        def carry(self):
            """Another kind of content has come into the window: what is hidden stays hidden."""
            carried, self.carried = self.carried, frozenset()
            if carried:
                self.pane.hidden = self.pane.hidden | carried
            self.heed()

        def sign(self):
            """The icon in the title bar and the task bar: with an arrow in the target while the window is pinned."""
            talk = self.conversation
            if talk is not None:
                self.setWindowIcon(talk.pinned_icon() if self.pinned() else talk.icon)

        def pinned(self):
            return self.pin.isChecked()

        def movable(self):
            """May the program give it another place to make room? Not when the person or a call by pixels has chosen its place."""
            return not (self.pinned() or self.fixed or self.moved())

        def tell_mark(self):
            """The line that says what the cross is for. It gives way when the mark is where it stands."""
            mark = self.pane.marked() if self.pane is not None else None
            told, where = self.told_mark, mark and (mark.get("area") or mark.get("point"))
            self.told_mark = where
            if not where or "labels" in mark or "mark" in self.pane.hidden:      # a chart and a table say themselves what is selected
                self.mark_line.hide()
                if where and where != told and "labels" not in mark and "mark" in self.pane.present():
                    self.say(tr("the mark is set, but marks are hidden"))
                return
            self.mark_line.setText(tr('mark: %s. The AI knows it as "here" (Esc removes it)') % ", ".join(
                self.pane.mark_words() if hasattr(self.pane, "mark_words") else map(str, where)))
            line, body = self.mark_line, self.centralWidget()
            most = max(1, body.width() - 12)
            width = min(most, line.fontMetrics().horizontalAdvance(line.text()) + 40)
            line.resize(width, line.heightForWidth(width))
            left, top = self.pane.mapTo(body, QtCore.QPoint(6, 0)).toTuple()
            line.move(left, top + self.pane.height() - line.height() - 6)
            canvas = getattr(self.pane, "canvas", None)
            if hasattr(canvas, "mapFromScene"):                  # a picture; other kinds mark in their own way
                x, y = where[0] + (where[2] if len(where) == 4 else 1) / 2, where[1] + (where[3] if len(where) == 4 else 1) / 2
                spot = canvas.viewport().mapTo(body, canvas.mapFromScene(QtCore.QPointF(x, y)))
                if line.geometry().adjusted(-14, -14, 14, 14).contains(spot):
                    line.move(left, top + 6)
            line.show()
            line.raise_()

        def eventFilter(self, thing, event):
            sort, Type = event.type(), QtCore.QEvent.Type
            if sort == Type.Resize:
                if thing is self.bar:
                    self.arrange_bar()
                elif thing is self.stage:                        # before its parts get their new places: they get them once
                    self.turn()
                    self.arrange_bar()
                    QtCore.QTimer.singleShot(0, self, self.lay_over)
                elif thing is self.pane:
                    self.tell_mark()
                    QtCore.QTimer.singleShot(0, self, self.turn)
            elif thing is self.windowHandle():
                self.mouse(sort, event)
            elif sort in (Type.FocusIn, Type.FocusOut) and thing is self.help:
                return sort == Type.FocusIn and event.reason() == Qt.FocusReason.ActiveWindowFocusReason and self.keys(True, event.reason())
            elif sort in (Type.FocusIn, Type.FocusOut) and thing.parentWidget() in (self.main, self.tools, self.selectors, self.switches, self.keeper):
                return self.keys(sort == Type.FocusIn, event.reason())
            elif sort == Type.KeyPress and event.key() == Qt.Key.Key_Escape and isinstance(thing, QtWidgets.QToolButton):
                self.pane.setFocus(Qt.FocusReason.OtherFocusReason)
                return True
            return False

        # -- the buttons: on which side, and hidden or not ------------------------------- #
        def make_choices(self):
            """One set of actions for the menu, for the right mouse button on the buttons and in the picture. The choice holds for all windows."""
            self.choices = {}
            for part, key, values, texts in (
                    ("buttons", "side", rows.SIDES, ("Buttons: automatic side", "Buttons: on top", "Buttons: at the bottom", "Buttons: at the left", "Buttons: at the right")),
                    ("buttons", "show", rows.SHOWS, ("Always show the buttons", "Hide the buttons (they come at the edge)")),
                    ("list", "side", rows.LIST_SIDES, ("Small pictures: at the bottom", "Small pictures: on top", "Small pictures: at the left", "Small pictures: at the right")),
                    ("list", "show", rows.LIST_SHOWS, ("Show the small pictures from two on", "Always show the small pictures", "Hide the small pictures (they come at the edge)")),
                    ("cube", "side", rows.CORNERS, ("Cube: top right", "Cube: top left", "Cube: bottom right", "Cube: bottom left")),
                    ("cube", "show", rows.SHOWS, ("Always show the cube", "Hide the cube (it comes in its corner)"))):
                group = QtGui.QActionGroup(self)
                for value, text in zip(values, texts):
                    action = self.choices[part, value] = QtGui.QAction(tr(text), self, checkable=True)
                    action.setObjectName("%s_%s" % (part, value))
                    group.addAction(action)
                    action.triggered.connect(lambda _checked=False, p=part, k=key, v=value: service.choose(p, k, v))
            self.keep_row = QtGui.QAction(self)                  # its own small button: another drawing than the pin of the window, and no ON or OFF
            self.keep_row.triggered.connect(lambda _checked=False: service.choose("buttons", "show", "always" if self.hides else "near"))
            self.keep_list = QtWidgets.QToolButton()
            self.keep_list.setProperty("iconOnly", True)
            self.keep_list.setIconSize(QtCore.QSize(16, 16))
            self.keep_list.setFixedSize(24, 24)
            self.keep_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.keep_list.clicked.connect(lambda _checked=False: service.choose("list", "show", service.unhidden if self.list.hides else "near"))

        def row_actions(self, part="buttons"):
            """The choices for the buttons, the small pictures ("list") or the cube of a 3-D window, with a check at those that hold."""
            for value in service.edges[part].values():
                self.choices[part, value].setChecked(True)
            line = self.line_of(part)
            sides, shows = {"buttons": (rows.SIDES, rows.SHOWS), "list": (rows.LIST_SIDES, rows.LIST_SHOWS), "cube": (rows.CORNERS, rows.SHOWS)}[part]
            return [*(self.choices[part, v] for v in sides), line, *(self.choices[part, v] for v in shows)]

        def row_menu(self, place, part="buttons"):
            """The right mouse button (or the key for it) on the buttons or the small pictures, or on the line that is left of them."""
            self.menu = QtWidgets.QMenu(self)
            self.menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.menu.addActions(self.row_actions(part))
            self.menu.popup(place)

        def turn(self):
            """Put the buttons where they belong. A picture that somebody looks at closely stays where it is: then only a choice counts."""
            if self.pane is None or self.tidy:                   # they are away, and come back where they were
                return
            room, choice = (self.stage.width(), self.stage.height()), dict(service.edges["buttons"])
            seen = self.pane.shown() if hasattr(self.pane, "shown") else None
            now = room, choice, seen, self.pane.kind, self.needs
            if now == self.decided:
                return
            chosen = self.decided is None or self.decided[1] != choice
            close = self.pane.view().get("mode", "fit") != "fit"
            if close and not chosen:
                return
            later = close and choice["side"] == "auto"           # decided when the whole picture is seen again
            self.decided = (None, *now[1:]) if later else now
            side = rows.side(self.side if later else choice["side"], self.pane.kind, room, seen, BAR, self.column, self.side)
            if side == "left" and choice["side"] == "auto" and not later and room[1] < self.needs[1] + (0 if self.side == "left" else rows.GAIN) and (
                    room[0] >= self.needs[0]):
                side = "top"                                     # the column would fold buttons away that have room in a row
            hides = choice["show"] == "near"
            if (side, hides) != (self.side, self.hides):
                self.put_row(side, hides)

        @contextlib.contextmanager
        def still(self):
            """The same pixel stays at the same place of the screen while parts of the window move: for a picture that somebody looks at closely."""
            canvas, spot = getattr(self.pane, "canvas", None), None
            if isinstance(canvas, QtWidgets.QGraphicsView) and self.isVisible() and self.pane.view().get("mode", "fit") != "fit":
                middle = canvas.viewport().rect().center()
                spot, place = canvas.mapToScene(middle), canvas.viewport().mapToGlobal(middle)
            yield
            if spot is not None:
                for layout in (self.box, self.wings, self.stack, self.halves):
                    layout.activate()
                gap = canvas.mapFromScene(spot) - canvas.viewport().mapFromGlobal(place)
                for one, step in ((canvas.horizontalScrollBar(), gap.x()), (canvas.verticalScrollBar(), gap.y())):
                    one.setValue(one.value() + step)

        def put_row(self, side, hides):
            with self.still():
                began, self.side, self.hides = self.row.stand(side, hides, (BAR, self.column)), side, hides
                for plate in (self.main, self.tools, self.selectors, self.switches, self.keeper):
                    self.turn_group(plate, side in ("left", "right"))
                self.selectors_long = self.long(self.selectors)
                self.show_keeper()
                self.bar.setVisible(not hides or self.row.out())
                self.halves.activate()
            self.moved_parts(self.row, began)
            self.arrange_bar()

        def set_cube(self):
            """The cube of a 3-D window where the person wants it, beside the place in which hidden buttons come out."""
            if hasattr(self.pane, "set_cube"):
                look = service.edges["cube"]
                aside = [self.row.thick if self.row.hides and self.row.side == edge else 0 for edge in ("left", "top", "right", "bottom")]
                now = look["side"], look["show"] == "near", aside, id(self.pane)
                if now != self.cubed:
                    self.cubed = now
                    self.pane.set_cube(*now[:3])

        def moved_parts(self, slide, began):
            self.set_cube()
            self.lay_over()
            if slide.hides:
                slide.come(rows.PEEK if began else 0)            # seen for a moment, so that one knows where it went
            self.watch_mouse()
            self.show_signs()

        def fit_strip(self):
            """The small pictures: where the person wants them, and by themselves only when there are two. They need a large window."""
            look, down = service.edges["list"], service.edges["list"]["side"] in ("left", "right")
            hides, room = look["show"] == "near", self.width() >= 420 if down else self.height() >= 330 + BAR
            seen = not self.tidy and room and (look["show"] != "auto" or len(self.results) > 1)
            now = look["side"], hides, seen, self.strip.across(down)
            if now == self.listed:
                return
            self.listed = now
            with self.still():
                self.strip.lie(down)
                Way = QtWidgets.QBoxLayout.Direction
                self.shelf_box.setDirection(Way.TopToBottom if down else Way.LeftToRight)
                began = self.list.stand(look["side"], hides and seen, (self.strip.across(False) + 2, self.strip.across(True) + 2))
                self.keep_list.setIcon(icon(QtGui, QtCore, "list_%s%s" % (look["side"], "_off" if hides else "")))
                self.keep_list.setToolTip(tr("Always show the small pictures" if hides else "Hide the small pictures (they come at the edge)"))
                self.keep_list.setAccessibleName(self.keep_list.toolTip())
                self.shelf.setVisible(seen and (not hides or self.list.out()))
                self.wings.activate()
            self.moved_parts(self.list, began)
            if self.index >= 0:
                self.strip.scrollToItem(self.strip.item(self.index))

        def step(self, by):
            """The keys for the result before and after: hidden small pictures show themselves for a moment."""
            self.turn_to(self.index + by)
            self.list.come(rows.PEEK)

        def show_keeper(self):
            name = "row_%s%s" % (self.side, "_off" if self.hides else "")
            self.keep_row.setIcon(icon(QtGui, QtCore, name))
            self.keep_row.setText(tr("Always show the buttons" if self.hides else "Hide the buttons (they come at the edge)"))
            self.keep_row.setToolTip(self.keep_row.text())
            for button in self.keeper.findChildren(QtWidgets.QToolButton):
                button.setAccessibleName(self.keep_row.text())

        def free_room(self):
            """Where hidden buttons come out: beside the bars that the pane has at its own edges (to scroll, to search, to play), never over them."""
            room, pane = self.pane.geometry(), self.pane
            own = [w for w in (getattr(pane, name, None) for name in ("bar", "axis", "strip")) if isinstance(w, QtWidgets.QWidget)]
            parts = [QtCore.QRect(w.mapTo(self.stage, QtCore.QPoint(0, 0)), w.size()) for w in (*own, *pane.findChildren(QtWidgets.QScrollBar)) if w.isVisibleTo(pane)]
            for _ in range(3):                                   # one may stand beside another
                for part in parts:
                    if not room.intersects(part):
                        continue
                    if part.width() > part.height():
                        if part.top() <= room.top() + 2:
                            room.setTop(part.bottom() + 1)
                        elif part.bottom() >= room.bottom() - 2:
                            room.setBottom(part.top() - 1)
                    elif part.left() <= room.left() + 2:
                        room.setLeft(part.right() + 1)
                    elif part.right() >= room.right() - 2:
                        room.setRight(part.left() - 1)
            return room if room.width() >= 60 and room.height() >= 60 else self.pane.geometry()

        def lay_over(self):
            """The places of what is hidden, of the lines at the edges and of the signs. At the same edge the small pictures come outside, the buttons
            inside of them; both stay beside buttons that do not hide."""
            if self.pane is None or not any(slide.hides for slide in self.slides):
                return
            free, taken = self.free_room(), 0
            for slide in self.slides:
                if not slide.hides:
                    continue
                shift = taken if slide is self.row and self.list.hides and self.list.side == slide.side else 0
                taken = slide.thick
                side, body = slide.side, slide.body
                room = free.translated(self.stage.mapTo(body, QtCore.QPoint(0, 0)))
                for thing, whole, size, off in ((slide.thing, room, slide.thick, shift), (slide.trace, body.rect(), rows.LINE, 0)):
                    part = QtCore.QRect(whole)
                    if side in ("left", "right"):
                        part.setWidth(size)
                        part.moveLeft(whole.left() + off) if side == "left" else part.moveRight(whole.right() - off)
                    else:
                        part.setHeight(size)
                        part.moveTop(whole.top() + off) if side == "top" else part.moveBottom(whole.bottom() - off)
                    thing.setGeometry(part)
                    thing.raise_()
            self.signs.move(free.topLeft() + QtCore.QPoint(5, 5))
            self.arrange_bar()

        def show_signs(self, _on=None):
            """Hidden buttons and no room in the title bar: small signs say that the window is pinned or always in front."""
            on = [name for name, action in (("pin", self.pin), ("front", self.always_front)) if action.isChecked()]
            seen = bool(on) and not self.tidy and self.hides and self.bar.isHidden() and self.over.isHidden()
            if seen:
                ratio, side = self.devicePixelRatioF(), 14
                look = QtGui.QPixmap(round(side * len(on) * ratio), round(side * ratio))
                look.setDevicePixelRatio(ratio)
                look.fill(Qt.GlobalColor.transparent)
                with QtGui.QPainter(look) as pen:
                    for number, name in enumerate(on):
                        icon(QtGui, QtCore, name, studio_theme.colour("chrome")).paint(pen, QtCore.QRect(number * side, 0, side, side))
                self.signs.setPixmap(look)
                self.signs.adjustSize()
                self.signs.raise_()
            self.signs.setVisible(seen)

        def point(self, spot, busy=False):
            """The mouse is at this place of the window. What stands at the same edge comes and stays together. *busy*: with Ctrl or Shift the
            person picks something in the content; that goes on beside the edge too, and after a click there until the mouse has left the edge."""
            for side in {slide.side for slide in self.slides if slide.hides}:
                both = [slide for slide in self.slides if slide.hides and slide.side == side]
                near = any(slide.edge(spot) or slide.out() and self.place_of(slide).adjusted(-rows.AWAY, -rows.AWAY, rows.AWAY, rows.AWAY).contains(spot) for slide in both)
                for slide in both:
                    slide.near = near
                    if not near or busy or self.picking:
                        slide.coming.stop()
                    elif not slide.out() and not slide.coming.isActive():
                        slide.coming.start()
                    if near and slide.out():
                        slide.come()
                    elif slide.out() and not slide.leaving.isActive():
                        slide.leaving.start(rows.LEAVE)
            self.picking = self.picking and any(slide.near for slide in self.slides)

        def place_of(self, slide):
            return QtCore.QRect(slide.thing.mapTo(self, QtCore.QPoint(0, 0)), slide.thing.size())

        def mouse(self, sort, event):
            """The mouse or a finger in a window in which something hides. Nothing comes out while a button of the mouse is held."""
            Type = QtCore.QEvent.Type
            if sort == Type.Leave:
                self.point(QtCore.QPoint(-1000, -1000))
            elif sort in (Type.TouchBegin, Type.TouchEnd):
                spot = event.points()[0].position() if event.points() else None
                if sort == Type.TouchBegin:
                    self.pressed = spot
                elif spot is not None and self.pressed is not None and (spot - self.pressed).manhattanLength() <= 12:
                    for slide in self.slides:
                        slide.come(rows.TOUCH)
            elif sort in (Type.MouseMove, Type.MouseButtonPress, Type.MouseButtonRelease):
                if event.device() is not None and event.device().type() == QtGui.QInputDevice.DeviceType.TouchScreen:
                    return                                       # made from a touch
                spot = event.position().toPoint()
                if sort == Type.MouseButtonPress:
                    self.pressed = None if any(s.out() and self.place_of(s).contains(spot) for s in self.slides) else event.position()
                    self.picking = self.pressed is not None and self.pane.rect().contains(self.pane.mapFrom(self, spot))
                    for slide in self.slides:
                        slide.coming.stop()
                elif sort == Type.MouseMove and event.buttons() != Qt.MouseButton.NoButton:
                    if self.pressed is not None and (event.position() - self.pressed).manhattanLength() > 4:
                        for slide in self.slides:                # a rectangle or a picture is being drawn along
                            if slide.out():
                                slide.go()
                else:
                    self.point(spot, bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)))

        def watch_mouse(self):
            """The window of the system sees every movement, also over parts that ask for none. Only while something hides."""
            if self.windowHandle() is not None:
                self.windowHandle().removeEventFilter(self)
                if any(slide.hides for slide in self.slides):
                    self.windowHandle().installEventFilter(self)

        def keys(self, there, reason):
            """The keyboard comes to a button, or leaves it. A window that only becomes active gives the keys to its content, not to a button."""
            Reason = Qt.FocusReason
            if there and reason == Reason.ActiveWindowFocusReason and not self.row.keyed:
                one = self.nextInFocusChain()
                while one is not self:
                    if one is not self.help and not self.bar.isAncestorOf(one) and one.focusPolicy() & Qt.FocusPolicy.TabFocus and one.isVisible() and one.isEnabled():
                        one.setFocus(reason)
                        return True
                    one = one.nextInFocusChain()
                self.focusWidget().clearFocus()
                return True
            if there:
                self.row.keyed = True
                self.row.come()
            elif reason not in (Reason.ActiveWindowFocusReason, Reason.PopupFocusReason):
                self.row.keyed = False
                self.row.leaving.start(rows.LEAVE)
            return False

        def focusNextPrevChild(self, forward):
            self.row.come()                                      # Tab reaches only what is there
            return super().focusNextPrevChild(forward)

        def contextMenuEvent(self, event):
            """The key for the menu while no part of the window has the keyboard."""
            if self.pane is not None:
                self.menu_at(self.pane.rect().center())
            event.accept()

        # -- content -------------------------------------------------------------------- #
        def use_pane(self, kind):
            if self.pane is not None and self.pane.kind == kind:
                return
            if self.tour is not None:
                self.tour.end()
            if self.pane is not None:
                self.carried |= self.pane.hidden
            pane = pane_class(kind)(self.stage)                  # a parent from the start: a pane that was hidden once stays dark
            if self.pane is not None:
                self.pane.release()
                self.pane.setParent(None)
                self.pane.deleteLater()
            self.pane, self.told_mark = pane, None
            if self.tidy:
                pane.tidy = True
                if getattr(pane, "bar", None) is not None:
                    pane.bar.hide()
            self.halves.addWidget(pane, 1)
            pane.lower()                                         # hidden buttons come out over it
            if hasattr(pane, "set_cube"):
                self.cubed = None
                self.set_cube()
                pane.cube_kept.connect(lambda on: service.choose("cube", "show", "always" if on else "near"))
                pane._cube.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                pane._cube.customContextMenuRequested.connect(lambda at: self.row_menu(self.pane._cube.mapToGlobal(at), "cube"))
            pane.painted.connect(self.painted)
            pane.status.connect(self.line.setText)
            pane.said.connect(self.say)
            pane.view_changed.connect(self.tell_mark)
            for news in (pane.view_changed, pane.status):        # a film says so when it has been read
                news.connect(self.turning.start)
            for news in (pane.painted, pane.view_changed, pane.status):
                news.connect(lambda *_: self.heeding.start())
            if hasattr(pane, "recoloured"):                      # the title says that the colours are assigned
                pane.recoloured.connect(lambda: self.name_it(self.name))
            if hasattr(pane, "actions_changed"):
                pane.actions_changed.connect(self.build_row)
            if hasattr(pane, "inset_wanted"):
                pane.inset_wanted.connect(lambda number: service.open_inset(self, number))
                pane.inset_news.connect(self.inset_news)
            pane.installEventFilter(self)
            pane.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            pane.customContextMenuRequested.connect(self.menu_at)
            for child in pane.findChildren(QtWidgets.QWidget):
                child.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            pane.show()
            self.build_row()

        def inset_news(self):
            """The small window that this one shows large has another title, or it or its picture has gone."""
            if self.results and self.pane.detail is not None:
                title = self.pane.layer.only["title"]
                self.results[self.index]["title"] = self.results[self.index]["item"]["label"] = self.what = title
                self.name_it(self.name)

        def check_row(self):
            """Has a link with a table of regions begun or ended?"""
            if self.pane is not None:
                wanted = bool(self.pane.select_actions()) if hasattr(self.pane, "select_actions") else False
                if wanted != bool(self.selectors.findChildren(QtWidgets.QToolButton)):
                    self.build_row()

        def build_row(self):
            """The buttons for what is in the window now. A picture that is linked with a table of its regions gets the tools for them, too."""
            pane = self.pane
            if self.tools is not None:
                self.tools.deleteLater()
                self.selectors.deleteLater()
            choices = pane.select_actions() if hasattr(pane, "select_actions") else []       # only where there are regions
            self.tools = self.group([a for a in pane.tool_actions() if self.name_of(a) not in SELDOM])
            self.selectors = self.group([a for a in choices if self.name_of(a) not in SELDOM], line=True)
            for plate in (self.tools, self.selectors):
                self.turn_group(plate, self.side in ("left", "right"))
            self.selectors_long = self.long(self.selectors)
            self.count_needs()
            buttons = [b for plate in (self.main, self.tools, self.selectors, self.switches, self.keeper) for b in plate.findChildren(QtWidgets.QToolButton)]
            buttons.append(self.help)
            for one, other in zip(buttons, buttons[1:]):         # Tab goes along them as the eye does
                QtWidgets.QWidget.setTabOrder(one, other)
            for action in choices:
                if action.actionGroup() is not None:             # a narrow window shows only the tool in use
                    action.toggled.connect(self.arrange_bar)
            self.arrange_bar()

        def group(self, actions, width=24, height=24, line=False):
            """Buttons in the row beside the picture. One that is on is filled. *line*: a thin line before the first one."""
            plate = QtWidgets.QWidget(self.bar)
            row = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight, plate)
            row.setSpacing(2)
            plate.rule, plate.size_of = None, (width, height)
            if line:
                plate.rule = QtWidgets.QFrame(plate)
                plate.rule.setStyleSheet(studio_theme.fill("background: {muted};"))
                row.addWidget(plate.rule)
            for action in actions:
                button = QtWidgets.QToolButton(plate)
                button.setDefaultAction(action)
                button.setIconSize(QtCore.QSize(16, 16))
                button.setAccessibleName(action.text())
                button.setFocusPolicy(Qt.FocusPolicy.TabFocus)   # a click leaves the keyboard where it is
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
                button.installEventFilter(self)
                row.addWidget(button)
            self.turn_group(plate, False)
            plate.show()
            return plate

        def turn_group(self, plate, down):
            """Lay the buttons of one group in a row, or in a column. There ON and OFF stand below the drawing, and the words of the tools, which are
            wider than the column in some languages, only in their tooltips."""
            row, (width, height), Way = plate.layout(), plate.size_of, QtWidgets.QBoxLayout.Direction
            row.setDirection(Way.TopToBottom if down else Way.LeftToRight)
            row.setContentsMargins(*((0, 1, 0, 1) if down else (1, 0, 1, 0)))
            if plate.rule is not None:
                plate.rule.setFixedSize(*((height - 6, 1) if down else (1, height - 6)))
                row.setAlignment(plate.rule, Qt.AlignmentFlag.AlignCenter)
            for button in plate.findChildren(QtWidgets.QToolButton):
                action, Style = button.defaultAction(), Qt.ToolButtonStyle
                switch = action.isCheckable() and action.actionGroup() is None and not action.property("once")         # ON or OFF at the drawing
                words = switch or bool(action.property("words")) and not down
                button.setToolButtonStyle(Style.ToolButtonIconOnly if not words else Style.ToolButtonTextUnderIcon if down else Style.ToolButtonTextBesideIcon)
                if down:
                    button.setFixedSize(*(self.word_size if switch else (24, 24)))
                elif action.property("words"):                   # its word changes: room for the longest one
                    button.setFixedSize(button.fontMetrics().horizontalAdvance(action.property("words")) + 36, height)
                else:                                            # the eye has no word beside it
                    button.setFixedSize(width if switch else 24, height)
                row.setAlignment(button, Qt.AlignmentFlag.AlignCenter)
                if button.property("iconOnly") is not (not words):
                    button.setProperty("iconOnly", not words)
                    button.style().unpolish(button)
                    button.style().polish(button)
            row.activate()
            plate.adjustSize()

        def count_needs(self):
            if self.tools is None:
                return
            plates = [self.main, self.tools, self.selectors, self.keeper, *([] if self.switches.isHidden() else [self.switches])]
            down, long = self.side in ("left", "right"), []
            for way in (not down, down):                         # the way it stands now comes last, so that it stays
                for plate in plates:
                    self.turn_group(plate, way)
                long.append(sum(self.long(plate, way) for plate in plates) + 14)
            self.needs = tuple(long if down else long[::-1])

        def long(self, plate, down=None):
            """How much of the row a group needs with all of its buttons. The eye does not count: it is there where there is room."""
            down = self.side in ("left", "right") if down is None else down
            parts = [(b.height() if down else b.width()) for b in plate.findChildren(QtWidgets.QToolButton) if b is not self.eye] + ([1] if plate.rule is not None else [])
            return sum(parts) + 2 * max(0, len(parts) - 1) + 2

        def nativeEvent(self, kind, message):
            if getattr(self, "over", None) is not None and self.isVisible() and not self.busy and desktop.title_changes(message):
                self.busy = True                                 # what is done here sends such messages, too
                try:
                    self.use_title()
                finally:
                    self.busy = False
            return False, 0

        def use_title(self):
            """The switches stand in the title bar where the system lets them, else in the row. In a narrow window the eye goes first."""
            room = desktop.title_room(self, 2 * 58 + 4 + 26)
            self.over_eye.setVisible(room is not None)
            room = room or desktop.title_room(self, 2 * 58 + 4)
            if self.over.isHidden() != (room is None):
                self.over.setVisible(room is not None)
                self.switches.setVisible(room is None)
                self.count_needs()
                self.turn()
                self.arrange_bar()
                self.show_signs()
            if room is not None:
                desktop.lay(self.over, room, self)

        help_room = 0

        def place_help(self):
            """The question mark at the top right of every window: with its words in a row that has room for them, else alone. Returns where a column
            at the right begins. It lies over the content only when the buttons are elsewhere or hidden."""
            row = self.side == "top" and not self.hides
            words = self.help.fontMetrics().horizontalAdvance(guide.word("title")) + 36
            long = row and self.bar.width() >= self.needs[0] + 26 + words + 4
            self.help.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if long else Qt.ToolButtonStyle.ToolButtonIconOnly)
            self.help.setFixedSize(words if long else 26, 24)
            self.help.move(self.stage.width() - self.help.width() - 3, 3)
            self.help.setVisible(not self.tidy)
            self.help.raise_()
            on_row, on_column = self.side == "top", self.side == "right"
            self.help_room = 0 if self.tidy else self.help.width() + 2 if on_row else 26 if on_column else 0
            if hasattr(self.pane, "leave_corner"):               # a pane with a row of its own at the top: nothing of it stands below the question mark
                self.pane.leave_corner(0 if self.tidy or not self.hides and (on_row or on_column) else self.help.width() + 3)
            return self.help_room if on_column else 0

        def arrange_bar(self, _on=None):
            """The menu first, in every window; then what acts on the picture; at the other end what acts on the window: the pin and "always in
            front", and last the small button of the row itself. What has no room in a small window is in the menu. The tool that dragging uses
            now is seen as long as anything is. A column does the same from top to bottom."""
            if self.tools is None:
                return
            down = self.side in ("left", "right")
            whole_length, across = (self.bar.height(), self.column) if down else (self.bar.width(), BAR)
            start = self.place_help()                            # a column at the right begins below it
            whole_length -= self.help_room

            def put(plate, at, length):
                thick = plate.sizeHint().width() if down else 24
                plate.setGeometry(*(((across - thick) // 2, at + start, thick, length) if down else (at, 3, length, 24)))
            eye = whole_length >= self.needs[down] + 26          # it goes before any other button
            self.eye.setVisible(eye)
            switches = 0 if self.switches.isHidden() else self.long(self.switches) + 26 * eye
            keeper = 26 if whole_length >= switches + 26 + 30 else 0
            left = max(0, whole_length - switches - keeper - (3 if keeper else 0))
            put(self.switches, left, self.long(self.switches) + 26 * eye)
            put(self.keeper, whole_length - keeper - 3, 26)
            self.keeper.setVisible(keeper > 0)
            put(self.main, 3, 26)
            self.main.setVisible(left >= 30)
            free, x = left - 34, 31
            chosen = self.selectors.findChildren(QtWidgets.QToolButton)
            buttons = self.tools.findChildren(QtWidgets.QToolButton)
            whole = bool(chosen) and self.selectors_long + 26 * len(buttons) + 2 <= free
            now = [b for b in chosen if b.isChecked() and b.defaultAction().actionGroup() is not None]
            rest = 32 if now and not whole and free >= 32 else 0
            room = max(0, min(len(buttons), (free - rest - (self.selectors_long if whole else 0)) // 26))      # one is 24 long, with 2 between two of them
            for number, button in enumerate(buttons):
                button.setVisible(number < room)
            put(self.tools, x, 26 * room)
            self.tools.setVisible(room > 0)
            for button in chosen:
                button.setVisible(whole or bool(rest) and button in now)
            put(self.selectors, x + 2 + 26 * room, self.selectors_long if whole else 34)
            self.selectors.setVisible(whole or bool(rest))

        def painted(self, serial):
            self.serial_shown = serial
            QtCore.QTimer.singleShot(0, service.answer_waiting)

        def add(self, item, serial, title, run, *, keep=None):
            """Show one more result. The old one stays when the new one cannot be shown (``ValueError``). Returns how many old pictures
            had to go for it, and why."""
            old = self.pane
            self.use_pane(item["kind"])
            grows = bool(item["meta"].get("append") and self.results and self.results[-1]["item"]["kind"] == item["kind"])
            if grows:                                            # added to the last result, which stays one result
                item = self.pane.join(self.results[-1]["item"], item)
            self.pane.called = item["label"] or title or ""
            try:
                self.pane.set_content(item, serial, keep=old is self.pane if keep is None else keep)
                self.pane.describe(), self.pane.view(), self.pane.overlays(), self.pane.marked()      # every list asks for these: refuse now or never
                picture = self.pane.thumbnail(item, self.strip.SIZE.width(), self.strip.SIZE.height())
            except Exception as exc:
                if self.results:
                    self.turn_to(self.index)
                if isinstance(exc, KeyError):
                    raise ValueError("the content cannot be read: meta has no %s" % exc) from exc
                raise
            self.carry()
            size = sum(a.nbytes for a in item["arrays"])
            if grows:
                last = self.results.pop()
                title = title or last["title"]
                self.strip.takeItem(len(self.results))
            for index, old in enumerate(self.results):           # the same picture with the same title stays one: it moves to the end
                if old["title"] == title and same_item(old["item"], item):
                    if old["item"].get("insets") and item.get("insets") and "detail" not in item and "detail" not in old["item"]:
                        old["item"]["insets"].renew(item["insets"])                      # the same picture again keeps its small windows, and theirs
                        item["insets"] = old["item"]["insets"]
                        self.pane.use_insets(item)
                    del self.results[index]
                    self.strip.takeItem(index)
                    break
            else:                                                # the same picture under another title: the person goes on with the same small windows
                old = next((r["item"] for r in reversed(self.results) if r["item"].get("insets") and item.get("insets") and "detail" not in item and "detail" not in r["item"]
                            and same_item(dict(r["item"], label=""), dict(item, label=""))), None)
                if old is not None:
                    old["insets"].renew(item["insets"])
                    item["insets"] = old["insets"]
                    self.pane.use_insets(item)
            self.results.append({"item": item, "title": title, "bytes": size, "run": run, "serial": serial})
            small = QtGui.QPixmap.fromImage(picture)
            look = QtGui.QIcon(small)
            look.addPixmap(small, QtGui.QIcon.Mode.Selected)     # the chosen one keeps its own colours
            self.list.shine()
            self.strip.add_result(look, item["label"] or title or "", fullseye_time_widget.step_text(item["meta"].get("timing")))
            self.fit_strip()
            dropped, why = 0, ""
            while len(self.results) > 1 and (len(self.results) > KEEP or sum(r["bytes"] for r in self.results) > KEEP_BYTES):
                why = ("a window keeps the last %d pictures" % KEEP if len(self.results) > KEEP
                       else "a window keeps pictures up to %d MB" % (KEEP_BYTES >> 20))
                self.leave(self.results.pop(0))
                self.strip.takeItem(0)
                dropped += 1
            self._now(len(self.results) - 1)
            return dropped, why

        def leave(self, result):
            """A result that is in this window no more: the large windows of its small ones say so."""
            if result["item"].get("insets") and "detail" not in result["item"]:
                result["item"]["insets"].close()

        def _now(self, index):
            self.index = index
            result = self.results[index]
            self.strip.setCurrentRow(index)
            self.strip.scrollToItem(self.strip.item(index))
            label = result["item"]["label"] or result["title"] or ""
            if hasattr(self.pane, "file_name"):
                stem = os.path.splitext(os.path.basename(label))[0]
                self.pane.file_name = "".join(c if c not in '<>:"/\\|?*' else "_" for c in stem)[:80].strip(" .") + ".png"
            self.number_line.setText(self.measured())
            self.number_line.setToolTip(self.measured())
            self.number_line.setVisible(bool(self.measured()))
            self.turn()
            self.what = result["title"] or label
            if result["title"] and label and label != result["title"]:
                self.what = "%s - %s" % (result["title"], label)
            self.name_it(self.name)
            timing = result["item"]["meta"].get("timing") or {}  # the last picture of a run knows the times of all its steps
            last = next((r for r in reversed(self.results) if r["run"] and r["run"] == result["run"]), result)
            self.times.set(last["item"]["meta"].get("timing"), timing.get("step"))

        def turn_to_step(self, step):
            """A click on the bar of the times: the picture of this step, when the window still has it."""
            run = self.results[self.index]["run"] if self.results else None
            for index, result in enumerate(self.results):
                if run and result["run"] == run and (result["item"]["meta"].get("timing") or {}).get("step") == step:
                    self.turn_to(index)

        def measured(self):
            """The number that was counted in the picture in the window ("blob_count = 17"), or ``""``."""
            return " ".join(str(self.results[self.index]["item"]["meta"].get("number") or "").split())[:200] if self.results else ""

        def name_it(self, name):
            """The title begins with what the person can say to the agent: the client, the number and the name."""
            self.name = name
            self.setWindowTitle(self.called().replace("[*]", "[*][*]"))   # "[*]" alone is a sign of its own for Qt
            if getattr(self.pane, "detail", None) is not None:   # "inset 1" alone says little: with the title of the small window
                name = window_words({"name": name, "shows": self.what})
            most = 24 if name == self.name else 48
            words = "[%s] W%d: %s" % (self.conversation.name, self.number, name if len(name) <= most else name[:most - 1] + "…")
            self.badge.setText('<span style="color:%s">&#9679;</span> %s' % (self.conversation.color, html.escape(words)))

        def words(self):
            """What the title says after the number: "before - scene.png"."""
            words, note = window_words({"name": self.name, "shows": self.what}), getattr(self.pane, "title_note", None)
            return "%s (%s)" % (words, note()) if note is not None and note() else words

        def called(self):
            return "[%s] W%d: %s" % (self.conversation.name, self.number, self.words())

        def turn_to(self, index):
            """Back and forth through the last results; zoom and position stay."""
            if not 0 <= index < len(self.results):
                return
            result = self.results[index]
            self.use_pane(result["item"]["kind"])
            self.pane.called = result["item"]["label"] or result["title"] or ""
            self.pane.set_content(result["item"], result["serial"], keep=True)
            self.carry()
            self._now(index)

        # -- person --------------------------------------------------------------------- #
        def seen(self):
            """Number, name and the picture that is in the window now, for an answer about it (the person may have gone back)."""
            text = "W%d: %s" % (self.number, self.words())
            return text if self.index == len(self.results) - 1 else "%s, result %d of %d" % (text, self.index + 1, len(self.results))

        trouble = None

        def place_suggest(self):
            """Beside the line when something could not be done. Without its words, which are its tooltip then, when the line would keep too little room."""
            self.suggest.setText(tr("Suggestion box…"))
            long = self.width() >= 2 * self.suggest.sizeHint().width() + self.badge.sizeHint().width()
            self.suggest.setToolTip("" if long else self.suggest.text())
            self.suggest.setText(self.suggest.text() if long else "")
            self.suggest.setMinimumWidth(1 if long else self.suggest.sizeHint().width())
            self.suggest.setVisible(self.trouble is not None)

        def open_suggest(self):
            """The suggestion box. Opening it sends nothing."""
            import fullseye_suggest_qt
            from fullseye_view_widget import language
            fullseye_suggest_qt._open_dialog(self, self._suggest_about, language)

        def _suggest_about(self):
            """What the draft gets of this window: the operator and the last thing that could not be done. No name, no value, no picture."""
            import fullseye_view_ask
            result = self.results[self.index] if self.results else None
            meta = result["item"]["meta"] if result else {}
            names = [str(v) for v in (self.name, *((result["title"], result["item"]["label"], meta.get("path"), meta.get("file"), meta.get("source")) if result else ())) if v]
            operator = fullseye_view_ask._operator(meta.get("source"))
            names += [os.path.basename(n.replace("\\", "/")) for n in names]
            names += [os.path.splitext(n)[0] for n in names]
            return {"operator": operator.partition(":")[0], "message": self.trouble, "private": [n for n in names if n != operator]}

        def say(self, text):
            # A pane says an error from where it caught it, or marks it when it comes from another thread.
            self.trouble = text if sys.exc_info()[1] is not None or getattr(self.pane, "failing", False) else None
            self.place_suggest()
            self.note.setText(text)
            self.note.adjustSize()
            self.note.move((self.centralWidget().width() - self.note.width()) // 2, 14)
            self.note.show()
            self.note.raise_()
            self.note_timer.start()

        def menu_at(self, position):
            menu, canvas = QtWidgets.QMenu(self), getattr(self.pane, "canvas", None)
            if hasattr(canvas, "point_at"):
                canvas.point_at(canvas.viewport().mapFrom(self.pane, position))
                canvas.meant = canvas.cursor                     # the menu takes the mouse away from the picture
                menu.aboutToHide.connect(lambda: QtCore.QTimer.singleShot(0, lambda: setattr(canvas, "meant", None)))
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            if self.tidy:                                        # first of all: the way back
                menu.addAction(self.tidy_action)
                menu.addSeparator()
            for action in self.pane.menu_actions():
                menu.addSeparator() if action is None else menu.addAction(action)
            menu.addSeparator()
            self.window_menu(menu)
            menu.addMenu(tr("Laid over the content")).addActions(self.overlay_actions())
            menu.addMenu(tr("Buttons")).addActions(self.row_actions())
            menu.addMenu(tr("Small pictures")).addActions(self.row_actions("list"))
            if hasattr(self.pane, "set_cube"):
                menu.addMenu(tr("Cube")).addActions(self.row_actions("cube"))
            self.menu = menu
            menu.popup(self.pane.mapToGlobal(position))

        def name_of(self, action):
            """The name under which a pane knows its action, or ""."""
            for table in (getattr(self.pane, "actions_by_name", None), getattr(self.pane, "actions", None)):
                for name, one in table.items() if isinstance(table, dict) else ():
                    if one is action:
                        return name
            return action.objectName()                           # a tool that belongs to a linked window

        def sections(self):
            """``[(title, [action or None])]``: all that the pane offers in its row, its tools and the menu of the right mouse button, each once."""
            pane, seen = self.pane, set()
            own, groups, saving = OWN.get(pane.kind, "More"), {title: [] for title, _ in MENU}, []
            groups[own] = []
            given = [*pane.tool_actions(), None, *(pane.select_actions() if hasattr(pane, "select_actions") else ()), None, *pane.menu_actions()]
            for action in given:
                if action is None:
                    if groups[own] and groups[own][-1] is not None:
                        groups[own].append(None)
                    continue
                if id(action) in seen or action.isSeparator():
                    continue
                seen.add(id(action))
                name = self.name_of(action)
                title = next((t for t, names in MENU if name in names), own)
                (saving if name.startswith(("copy", "save")) else groups[title]).append(action)
            groups["View"] += [None] * bool(groups["View"]) + [a if not a.isSeparator() else None for a in self.overlay_actions()]
            for part in ("buttons", "list", *["cube"] * hasattr(pane, "set_cube")):
                groups["View"] += [None] * bool(groups["View"]) + [a if not a.isSeparator() else None for a in self.row_actions(part)]
            found = [(title, actions) for title, actions in (*groups.items(), ("Copy and save", saving))]
            return [(t, a[:-1] if a and a[-1] is None else a) for t, a in found if any(x is not None for x in a)]

        def window_menu(self, menu):
            """What every window can do with itself."""
            menu.addAction(self.pin)
            menu.addAction(self.always_front)
            if len(self.conversation.windows) > 1:
                menu.addAction(tr("Arrange the windows side by side"), self.side_by_side)
            menu.addSeparator()
            menu.addAction(tr("Rename"), self.rename_dialog)
            menu.addAction(tr("Rename the conversation"), lambda: self.rename_dialog(True))
            hints = menu.addAction(tr("Hints for the mouse"))
            hints.setObjectName("hints")
            hints.setCheckable(True)
            hints.setChecked(tips.hints_on())
            hints.triggered.connect(tips.set_hints)
            menu.addAction(tr("Close"), self.close)
            if len(self.conversation.windows) > 1 or service.showing is not None and service.showing[0] is self.conversation:
                menu.addAction(tr("Close all windows"), self.close_all)

        def close_all(self):
            """準備中の表示も取り消す。 / Close this conversation's windows and cancel pending displays."""
            service.cancel_preparing(self.conversation, None)
            for window in list(self.conversation.windows.values()):
                window.close()

        def side_by_side(self):
            """What the AI model gets with "tile". What it has not been told yet about closed windows stays for its next call."""
            told = self.conversation.closed
            self.conversation.closed = []
            try:
                service.change(self.conversation, {"action": "tile", "window": "all"})
            except ValueError as exc:
                self.say(str(exc))
            self.conversation.closed = told

        def open_menu(self):
            """The menu behind the three lines: the same actions as the buttons and the right mouse button, with names, keys and checks."""
            if self.pane is None:
                return
            menu = QtWidgets.QMenu(self)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            menu.setAccessibleName(tr("Menu"))
            menu.setStyleSheet(studio_theme.fill("QMenu::icon:checked {{ background: {accent}; border-radius: 3px; }}"))      # on: as on the button
            deep = []
            for title, actions in self.sections():
                part = menu.addMenu(tr(title))
                for action in actions:
                    if action is None:
                        part.addSeparator()
                    elif action.menu() is not None:              # not a third level: it stands in the menu itself
                        deep.append(action)
                    else:
                        part.addAction(action)
                if part.isEmpty():
                    menu.removeAction(part.menuAction())
            menu.addActions(deep)
            menu.addSeparator()
            self.window_menu(menu.addMenu(tr("Window")))
            menu.addAction(self.help_action.icon(), self.help_action.text(), self.show_keys)
            menu.addAction(self.ask_action)
            menu.addAction(self.suggest_action)
            self.row.come()
            size = menu.sizeHint()
            menu.popup(self.main.mapToGlobal(QtCore.QPoint(*{"top": (0, self.main.height() + 2), "bottom": (0, -size.height() - 2),
                                                             "left": (self.main.width() + 2, 0), "right": (-size.width() - 2, 0)}[self.side])))
            menu.setActiveAction(menu.actions()[0])
            self.menu = menu

        def show_keys(self):
            """The list of all that this window can do, with the mouse, with names and with keys. Esc closes it."""
            self.end_telling()
            sheet = self.sheet = guide.sheet_class(QtWidgets, QtGui, QtCore)(self, self.guide_entries())
            room, corner = self.screen().availableGeometry(), self.help.mapToGlobal(QtCore.QPoint(self.help.width() - sheet.width(), self.help.height() + 2))
            sheet.move(min(max(corner.x(), room.left()), room.right() - sheet.width()), min(max(corner.y(), room.top()), room.bottom() - sheet.height()))
            sheet.show()
            sheet.field.setFocus(Qt.FocusReason.PopupFocusReason)

        ask_dialog = None

        def ask_ai(self):
            """A question about this window for the AI of the person. Opening the dialog sends nothing."""
            if self.ask_dialog is None:
                import fullseye_view_ask
                self.ask_dialog = fullseye_view_ask.dialog_class()(self)
            self.ask_dialog.open_for()

        tour = None

        def show_tour(self, what=None):
            """The question mark: what one can do, shown at its place in the window. A window for which there is nothing to show has the list."""
            self.end_telling()
            if self.tour is not None:
                self.tour.end()
                return
            offered = tours.steps(self.pane)
            if not offered or self.tidy or (what is not None and all(row[0] != what for row in offered)):
                self.show_keys()
            else:
                self.tour = tours.tour_class(QtWidgets, QtGui, QtCore)(self, offered, what)
                self.tour.gone.connect(lambda: setattr(self, "tour", None))

        shows = None

        def showing(self, what):
            """An action that shows this one thing in the window."""
            self.shows = self.shows or {}
            if what not in self.shows:                           # one for all the times that the list is opened
                self.shows[what] = QtGui.QAction(self.help)
                self.shows[what].triggered.connect(lambda: self.show_tour(what))
            return self.shows[what]

        def guide_entries(self):
            """``[(group, what, how, action or None)]``: the mouse first, then every action of the window with its key."""
            pane, own = self.pane, getattr(self.pane, "actions_by_name", {})

            def key_of(action):
                return action.shortcut().toString(QtGui.QKeySequence.SequenceFormat.NativeText)
            insets, strip = getattr(pane, "insets", None), getattr(pane, "strip", None) if pane.kind == "picture" else None
            available = {s[0] for s in tours.steps(pane)}
            detail = getattr(pane, "detail", None) is not None or getattr(getattr(pane, "layer", None), "within", False)
            table = guide.table("" if detail else pane.kind, getattr(pane, "lined", False),
                                bool(insets is not None and insets.all), strip is not None and strip.isVisibleTo(pane))
            chart = getattr(getattr(pane, "model", None), "view", "histogram") if pane.kind == "chart" else "histogram"
            done = []
            for what, how, place, name in table:
                if (pane.kind, what) in tours.PLACES and what not in available:
                    continue
                ways, action = guide.way(how, place), own.get(name)
                if what in available and not self.tidy:
                    ways += "   ▶ " + guide.word("show me")
                    action = self.showing(what)
                done.append((guide.word("mouse"), guide.title(what, chart), ways, action))
            sides = {id(a) for part in ("buttons", "list", "cube") for a in (self.row_actions(part) if part != "cube" or hasattr(pane, "set_cube") else ())}
            last = []                                            # where the buttons stand: seldom, so at the end
            for title, actions in self.sections():
                for action in actions:
                    if action is not None and action.menu() is not None and action.isVisible() and action.isEnabled():               # what stands one level deeper
                        action.menu().aboutToShow.emit()
                        done += [(tr(title), "%s: %s" % (action.text().replace("&&", "&").rstrip("…"), one.text().replace("&&", "&")), key_of(one), one)
                                 for one in action.menu().actions() if one.isVisible() and one.isEnabled() and not one.isSeparator() and one.menu() is None and one.text()]
                    elif action is not None and not action.isSeparator() and action.isVisible() and action.isEnabled() and not (
                            action.shortcut().isEmpty() and any(action is row[3] for row in done)):           # the mouse has said it already
                        (last if id(action) in sides else done).append((guide.word("window") if id(action) in sides else tr(title), action.text().replace("&&", "&"), key_of(action), action))
            for action, key in ((self.ask_action, ""), (self.suggest_action, ""), (self.menu_action, "F10"), (None, "Tab"), (self.pin, ""), (self.always_front, "")):
                done.append((guide.word("window"), tr("Go to the buttons") if action is None else action.text(), key, action))
            if self.guide_menu is not None:
                self.guide_menu.deleteLater()
            self.guide_menu = QtWidgets.QMenu(self)              # what the window can do with itself, from the menu that has it
            self.window_menu(self.guide_menu)
            done += [(guide.word("window"), a.text(), key_of(a), a) for a in self.guide_menu.actions() if not a.isSeparator() and a.isEnabled() and a not in (self.pin, self.always_front)]
            return done + last

        guide_menu = None

        # -- the first few times a window says one thing by itself ------------------------ #
        def touched(self):
            """The person has begun to work in this window. One window at a time tells its most useful action, a few times in all."""
            if self.has_told or self.tidy or self.pane is None or service.telling is not None or getattr(self.pane, "detail", None) is not None or not guide.ROWS.get(self.pane.kind) or not guide.claim():
                return
            self.has_told, service.telling = True, self
            QtCore.QTimer.singleShot(700, self, self.tell)

        def tell(self):
            if service.telling is not self or self.tidy or self.pane is None or not guide.ROWS.get(self.pane.kind):
                return self.end_telling()
            what, how, _action = guide.rows(self.pane.kind, view=self.pane.model.view if self.pane.kind == "chart" and self.pane.model is not None else "histogram")[0]
            self.telling_words.setText("%s: %s   ·   %s" % (how, what, guide.word("rest") % guide.word("title")))
            room, wide = self.stage.geometry(), self.telling_words.fontMetrics().horizontalAdvance(self.telling_words.text()) + self.no_more.sizeHint().width() + 30
            self.teller.setFixedWidth(min(room.width() - 8, wide))
            self.teller.adjustSize()
            up = self.mark_line.height() + 6 if self.mark_line.isVisible() else 0
            self.teller.move(self.stage.mapTo(self.centralWidget(), QtCore.QPoint((room.width() - self.teller.width()) // 2, room.height() - self.teller.height() - 6 - up)))
            self.teller.show()
            self.teller.raise_()
            QtCore.QTimer.singleShot(TELLING, self, self.end_telling)

        def end_telling(self, off=False):
            self.teller.hide()
            if off:
                guide.told(off=True)
            if service.telling is self:
                service.telling = None

        def rename_dialog(self, client=False):
            """The person gives the window (*client*: the whole conversation) another name. No nested event loop: the agent may close
            the window meanwhile."""
            dialog = QtWidgets.QInputDialog(self)
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.setWindowTitle(tr("Rename the conversation") if client else tr("Rename"))
            dialog.setLabelText("[%s]" % self.conversation.name + ("" if client else " W%d:" % self.number))
            dialog.setTextValue(self.conversation.name if client else self.name)

            def take(text):
                try:
                    service.rename_client(self.conversation, text) if client else self.conversation.rename(self, text, person=True)
                    service.note()
                except ValueError as exc:
                    self.say(str(exc))
            dialog.textValueSelected.connect(take)
            self.dialog = dialog
            dialog.open()

        def changeEvent(self, event):
            super().changeEvent(event)
            if event.type() == QtCore.QEvent.Type.WindowStateChange:           # back from the task bar: Windows has not finished here
                for pause in (0, 200):
                    QtCore.QTimer.singleShot(pause, self, self.use_title)

        def showEvent(self, event):
            service.windows_changed()
            super().showEvent(event)
            QtCore.QTimer.singleShot(0, self, self.use_title)
            self.watch_mouse()
            if self.serial_shown == 0:
                for slide in self.slides:
                    slide.come(rows.PEEK)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.fit_strip()
            self.place_suggest()

        def closeEvent(self, event):
            event.accept()
            if self.tour is not None:
                self.tour.end()
            self.end_telling()
            if self.conversation.clicked is self:
                self.conversation.clicked = None
            if self.conversation.windows.pop(self.number, None) is not None:
                service.windows_changed()
                self.conversation.remember(self.number, self.name, self.words(),
                                           "was closed" if self.by_call else "was closed by the person", self.former)
                if not self.by_call:
                    self.conversation.closed.append("W%d: %s" % (self.number, self.name))
                if self.pane is not None:
                    self.pane.release()
                for result in self.results:
                    self.leave(result)
                self.results.clear()
                for other in self.conversation.windows.values():
                    other.check_row()

        # -- facts ---------------------------------------------------------------------- #
        def size_seen(self):
            """Width and height of what it shows, for a window in which that is seen large."""
            return self.pane.wish() if hasattr(self.pane, "wish") else self.pane.describe().get("size")

        def moved(self):
            """Has the person moved or resized the window since the last call that placed it? (*asked* is ``None`` while it settles.)"""
            if self.asked is None or self.isMinimized():
                return False
            return any(abs(a - b) > 2 for a, b in zip(desktop.rect(self), self.asked))

        def facts(self, screens):
            rect = desktop.rect(self) if self.asked or not self.aim else self.aim
            screen = places.screen_of(rect, screens)
            facts = {"window": "W%d" % self.number, "name": self.name}
            if self.pane is not None:
                facts["kind"] = self.pane.kind
            facts.update({key: True for key, on in (("pinned", self.pin), ("front", self.always_front)) if on.isChecked()})
            if self.measured():
                facts["number"] = self.measured()
            if self.results:
                result = self.results[self.index]
                facts["shows"] = result["item"]["label"] or result["title"]
                if result["title"] and result["title"] != facts["shows"]:
                    facts["title"] = result["title"]
                if len(self.results) > 1:
                    facts["result"] = "%d of %d" % (self.index + 1, len(self.results))
                meta = result["item"]["meta"]
                if meta.get("source"):
                    facts["source"] = meta["source"]
                if meta.get("path") or meta.get("file"):
                    facts["file"] = meta.get("path") or meta["file"]
                facts.update(("picture" if k == "size" else k, v) for k, v in self.pane.describe().items())
                facts.update(self.pane.view())
                there = self.pane.overlays()
                facts.update((key, names) for key, names in (("overlays", [n for n, seen in there.items() if seen]),
                                                             ("hidden", [n for n, seen in there.items() if not seen])) if names)
                facts.update({"tidy": True} if self.tidy else {})
            facts["place"] = list(rect)
            word = self.word if self.word and not self.moved() else places.word_for(rect, screens)
            if word:
                facts["word"] = word
            facts["screen"] = screen["number"]
            if self.isMinimized():
                facts["minimized"] = True
            if self.moved():
                facts["moved_by_person"] = True
            if self.conversation.clicked is self:
                facts["clicked_last"] = True
            marked = self.pane.marked() if self.pane is not None else None
            if marked:
                facts["marked"] = marked
            return facts

    class Conversation:
        """The windows of one conversation, by their numbers. It goes on when all of them are closed: the next picture comes at
        once, and the next answer says what the person has closed."""

        def __init__(self, key, name, color, known=False):
            self.key, self.windows, self.closed = key, {}, []
            self.gone, self.lost = [], []                        # windows that were closed; those that ended with another viewer process
            self.count, self.clicked, self.keepers = 0, None, Keepers()   # a number is not used again in the same conversation
            self.callers = set()                                 # what its client is called, without a number: the next one takes over
            self.name, self.color, self.known = name, color, known        # known: the client has told its name, or somebody has given it
            self.icon, self._pinned_icon = QtGui.QIcon(), None
            for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):  # each size from its own drawing
                sign = app.windowIcon().pixmap(QtCore.QSize(size, size), 1.0)
                if sign.isNull():
                    continue
                with QtGui.QPainter(sign) as pen:
                    pen.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                    side = sign.width() / sign.devicePixelRatio()
                    pen.setPen(QtGui.QPen(QtGui.QColor("white"), max(1.0, side * 0.047)))
                    pen.setBrush(QtGui.QColor(color))
                    pen.drawEllipse(QtCore.QRectF(side * 0.56, side * 0.56, side * 0.4, side * 0.4))
                self.icon.addPixmap(sign)

        def pinned_icon(self):
            if self._pinned_icon is None:                        # drawn when the first window is pinned
                from fullseye_view_arrow import pinned_icon
                self._pinned_icon = pinned_icon(QtGui, QtCore, self.icon)
            return self._pinned_icon

        def call_it(self, name):
            self.name, self.known = name, True
            for window in self.windows.values():
                window.name_it(window.name)

        def named(self, name):
            """The window with this number or exactly this name (or all of its title after the number), or ``None``."""
            number = window_number(name)
            if number is not None:
                return self.windows.get(number)
            name = plain(name).rstrip(": ")
            return next((w for form in (lambda w: w.name, Window.words) for w in self.windows.values() if plain(form(w)) == name), None)

        def find(self, name):
            """:meth:`named`, and the window that had this name until the person gave it another one."""
            return self.named(name) or next((w for w in self.windows.values() if plain(name).rstrip(": ") in w.former), None)

        def remember(self, number, name, title, why, former=()):
            """A window is gone: whoever asks for it later is told so, and never gets another one."""
            self.gone.append({"number": number, "name": name, "title": title, "why": why, "former": list(former)})
            del self.gone[:-200]

        def missing(self, name):
            """Why there is no window *name* any more, or ``""`` when there was none."""
            number, text = window_number(name), plain(name).rstrip(": ")
            for one in reversed(self.gone):
                if one["number"] == number if number is not None else text in (plain(one["name"]), plain(one["title"]), *one["former"]):
                    return "W%d: %s %s" % (one["number"], one["name"], one["why"])
            return ""

        def none(self, name):
            """The error for a window that is not there."""
            why = self.missing(name)
            return ValueError("%s; open are: %s" % (why or "there is no window %s" % name, self.titles()))

        def state(self):
            return {"key": self.key, "name": self.name, "known": self.known, "color": self.color, "count": self.count,
                    "open": [[w.number, w.name, w.words(), w.former] for w in self.windows.values()], "gone": self.gone, "lost": self.lost,
                    "keep": self.keepers.state()}

        def restore(self, state):
            """Go on with the numbers and the name that another viewer process has noted for this conversation."""
            self.count, self.gone, self.lost = int(state.get("count") or 0), list(state.get("gone") or ()), list(state.get("lost") or ())
            for number, name, title, former in state.get("open") or ():
                self.lost.append("W%d: %s" % (number, name))
                self.remember(number, name, title, "ended unexpectedly together with the program that held the windows", former)

        def rename(self, window, name, person=False):
            name = good_name(name)
            other = self.named(name)
            if other is not None and other is not window:
                raise ValueError("the name %s belongs to W%d already" % (name, other.number))
            if person and plain(name) != plain(window.name):
                window.former.append(plain(window.name))
            window.name_it(name)

        def titles(self, windows=None):
            return ", ".join("W%d: %s" % (w.number, w.name) for w in (self.windows.values() if windows is None else windows)) or "none"

    NO_WORK = [getattr(Qt.Key, "Key_" + name) for name in "Shift Control Alt AltGr Meta CapsLock Tab Backtab Escape F1 F10 Menu Print".split()]          # only the way to something

    class Service(QtCore.QObject):
        warmed = QtCore.Signal(str)

        def __init__(self):
            super().__init__()
            self.conversations, self.waiting = {}, []
            self.deferred = deque()
            self.showing, self.preparing = None, None
            self.warming = None
            self.warmed.connect(self.warm_next, Qt.ConnectionType.QueuedConnection)
            self.serial, self.used = 0, False
            self.telling = None                                  # the window that says one thing by itself now
            self.edges = rows.chosen()                           # where the buttons and the small pictures are and whether they hide, in every window
            self.unhidden = self.edges["list"]["show"] if self.edges["list"]["show"] != "near" else "auto"
            self.past, self.noted, self.started = {}, None, time.monotonic()     # past: conversations that go on, but have no window
            self.identity = owners._viewer_identity(instance)
            self.heartbeat = fullseye_view._heartbeat_map(instance, write=True, windows=True)
            self.window_epoch = 0                               # 窓がまだ一度も表示されていない / No window has been shown yet.
            self.notes = _StateNotes(fullseye_view.state_file(endpoint))
            self.remove_notes = False
            self.take_over(fullseye_view.read_state(endpoint))
            self.trouble = None                                  # (time, text) of the last error that Python could give to nobody
            self.server = QtNetwork.QLocalServer(self)
            self.server.setSocketOptions(QtNetwork.QLocalServer.SocketOption.UserAccessOption)
            if os.name != "nt":
                QtNetwork.QLocalServer.removeServer(endpoint)
            self.server.newConnection.connect(self.accept)
            if not self.server.listen(endpoint):
                raise OSError("the viewer cannot listen: %s" % self.server.errorString())
            self.accept()                                        # a call that came in before the signal was connected
            self.watch = QtCore.QTimer(self, interval=1000)
            self.watch.timeout.connect(self.look)
            self.watch.start()
            self.quit_timer = QtCore.QTimer(self, singleShot=True, interval=STAY_SECONDS * 1000)
            self.quit_timer.timeout.connect(self.leave)
            self.quit_timer.start(20000)                         # started, but nobody asked for a window
            for changed in (app.screenAdded, app.screenRemoved):  # Windows moves the windows of a screen that is gone: look afterwards
                changed.connect(lambda _screen: QtCore.QTimer.singleShot(1500, self.screens_changed))

        # -- what stays when this process ends unexpectedly ------------------------------- #
        def take_over(self, state):
            """The viewer before has ended without saying so: its conversations go on, and each is told once what it has lost."""
            for talk in state.get("talks") or ():
                try:
                    keepers = Keepers.restore(talk.get("keep") or {})
                    if keepers is None:
                        continue
                    if talk.get("open") or talk.get("lost"):
                        self.revive(talk).keepers = keepers
                        self.used = True
                    else:
                        self.past[str(talk["key"])] = talk
                except (KeyError, TypeError, ValueError):
                    continue

        def revive(self, talk):
            one = self.conversations[talk["key"]] = Conversation(talk["key"], str(talk["name"]), str(talk["color"]), bool(talk["known"]))
            one.restore(talk)
            return one

        def windows_changed(self):
            """ディスクへの記録より先に窓の変更を伝える。 / Invalidate the recovery snapshot when the open windows or their owners change."""
            self.window_epoch += 1
            if self.heartbeat is not None:
                struct.pack_into("<Q", self.heartbeat, 8, self.window_epoch)

        def note(self, heartbeat=False):
            """Write down numbers and names when they have changed. Never a reason to fail: without notes only a crash is not explained."""
            now = time.monotonic()
            if self.heartbeat is not None:
                struct.pack_into("<d", self.heartbeat, 0, now)
            pending = self.preparing
            state = {"pid": os.getpid(), **self.identity, "v": 1, "window_epoch": self.window_epoch,
                     "preparing": pending.conversation.key if pending is not None and isValid(pending) else None,
                     "talks": [c.state() for c in self.conversations.values()] + list(self.past.values())}
            snapshot = json.dumps(state)
            if not heartbeat and snapshot == self.noted:
                return
            self.noted = snapshot
            state["heartbeat"] = now
            self.notes.write(state)

        def forget(self):
            """The regular end: no notes are left behind, except numbers that a conversation without windows still counts on."""
            self.conversations.clear()
            self.past = {key: talk for key, talk in self.past.items() if Keepers.restore(talk.get("keep") or {}) is not None}
            if self.past:
                self.note()
                return
            self.remove_notes = True

        def others(self):
            """The notes of other viewers on this desktop that run now (see ``fullseye_view.own_endpoint``)."""
            folder, own = os.path.split(fullseye_view.state_file(endpoint))
            stem = "-".join(own.split(".")[0].split("-")[:3])
            try:
                names = [n[:-6] for n in os.listdir(folder) if n.startswith(stem) and n.endswith(".state") and n != own]
            except OSError:
                return []
            states = [fullseye_view.read_state(n if os.name == "nt" else os.path.join(folder, n)) for n in names]
            return [s for s in states if s.get("pid") and owners.alive(s)]

        # -- messages ------------------------------------------------------------------- #
        def accept(self):
            while self.server.hasPendingConnections():
                socket = self.server.nextPendingConnection()
                state = {"parts": [], "size": 0, "need": None, "header": None, "refused": False}
                socket.readyRead.connect(lambda s=socket, st=state: self.read(s, st))
                socket.disconnected.connect(socket.deleteLater)
                self.read(socket, state)

        def read(self, socket, state):
            while socket.bytesAvailable():
                data = socket.readAll().data()
                if state["refused"]:                             # the answer is out; the rest of this message is not kept
                    continue
                state["parts"].append(data)
                state["size"] += len(data)
                if state["header"] is None:
                    if b"\n" not in data:
                        if state["size"] > HEADER_BYTES:
                            self.refuse(socket, state, "the message is too long")
                        continue
                    whole = b"".join(state["parts"])
                    line, rest = whole.split(b"\n", 1)
                    try:
                        state["header"] = json.loads(line)
                        state["need"] = int(state["header"].get("bytes", 0))
                    except (ValueError, AttributeError, TypeError):
                        self.refuse(socket, state, "the message cannot be read")
                        continue
                    state["parts"], state["size"] = [rest], len(rest)
                    if not 0 <= state["need"] <= fullseye_view.MESSAGE_BYTES:
                        self.refuse(socket, state, "the picture is too large")
                        continue
                if state["size"] >= state["need"]:
                    header, body = state["header"], b"".join(state["parts"])
                    state.update(parts=[], size=0, need=None, header=None)
                    if header.get("do") == "show":
                        self.used = True
                        self.dispatch(socket, lambda: self.enqueue(header, body, socket))
                    else:
                        self.dispatch(socket, lambda: self.handle(header, body, socket))

        def enqueue(self, header, body, socket):
            self.deferred.append((self.conversation(header), header, body, socket))
            self.show_loaded()

        def show_loaded(self):
            """表示要求の順序を保ち、読み込み中も一覧などに答える。 / Keep show requests ordered while serving lists during imports."""
            if self.showing is not None:
                return
            while self.deferred:
                conversation, header, body, socket = self.deferred.popleft()
                if not connected(socket):
                    continue
                self.showing = conversation, header, socket, self.show_request(conversation, header, body, socket)
                self.advance_show()
                return

        def show_request(self, conversation, header, body, socket):
            """初回表示を別々の GUI イベントで進める。 / Stage the first display across GUI event turns."""
            self.quit_timer.start(20000)
            try:
                yield from self.show(conversation, header, body, socket)
            finally:
                self.showing = None
                self.note()
                if self.deferred:
                    QtCore.QTimer.singleShot(1, self.show_loaded)

        def advance_show(self):
            """次の表示段階まで進む。 / Advance a display by one stage."""
            job = self.showing
            if job is None:
                return
            _, _, socket, steps = job
            if (not connected(socket)
                    or self.preparing is not None and (not isValid(self.preparing) or self.preparing.isHidden())):
                self.cancel_show(job)
                return
            pause = None

            def step():
                nonlocal pause
                pause = next(steps, None)

            self.dispatch(socket, step)
            if self.showing is job:
                QtCore.QTimer.singleShot(pause or 1, lambda: self.showing is job and self.advance_show())

        def cancel_show(self, job):
            """作成前の表示を終了して呼び出し元に知らせる。 / Cancel a pending display and tell its caller."""
            _, _, socket, steps = job
            steps.close()
            self.reply(socket, {"shown": False, "reason": "the show was cancelled while preparing"})

        def load(self, kind):
            """依存の読み込みを共有する。 / Share a pane's pending or successful import."""
            if kind not in modules:
                modules[kind] = loader.submit(load_pane, kind)
            return modules[kind]

        def warm_next(self, previous=""):
            """読み込みはワーカーで一つずつ、クラスは Qt のスレッドで作る。 / Warm one import at a time, building classes on the Qt thread."""
            if previous in modules and modules[previous].done():
                try:
                    pane_class(previous)
                except Exception:                               # noqa: BLE001 - 次の表示で再試行 / Leave the failed kind retryable on the next show.
                    sys.__excepthook__(*sys.exc_info())
            if self.warming:
                kind = self.warming.popleft()
                self.load(kind).add_done_callback(lambda _: self.warmed.emit(kind))
            else:
                self.warming = None

        def dispatch(self, socket, act):
            """要求の結果を返す。 / Reply to a request."""
            try:
                result = act()
            except (ValueError, OSError, MemoryError) as exc:
                result = {"error": str(exc) or type(exc).__name__}
            except Exception as exc:                             # noqa: BLE001 - one bad call must not end the other windows / 他の窓は残す
                result = {"error": "%s: %s" % (type(exc).__name__, exc)}
            if result is not None:
                self.reply(socket, result)

        def refuse(self, socket, state, reason):
            state.update(refused=True, parts=[], size=0)
            self.reply(socket, {"error": reason})

        def reply(self, socket, result):
            if connected(socket):
                body = result.pop("body", b"")
                socket.write(json.dumps(result, ensure_ascii=False).encode("utf-8") + b"\n")
                if body:
                    socket.write(body)
                socket.flush()

        def handle(self, header, body, socket):
            self.quit_timer.start(20000)                         # look() decides
            if header.get("do") == "bye":
                self.bye(header["server"])
                return {"ok": True}
            try:
                return self.act(header, body, socket)
            finally:
                self.note()

        def act(self, header, body, socket):
            conversation = self.conversation(header)
            action, self.used = header.get("do"), True
            if action == "windows":
                return self.change(conversation, header)
            if action == "data":
                name = header.get("window")
                if header.get("exact") and not any(plain(w.name) == plain(name) for w in conversation.windows.values()):
                    raise ValueError("no window is called %s" % name)
                window = conversation.named(name) if header.get("exact") else self.pick(conversation, name, single=True)[0]
                arrays, sort = window.pane.data(), getattr(window.pane, "sort", None)      # a method of this name is not a type
                meta = window.results[window.index]["item"]["meta"]
                return {"arrays": [[a.dtype.str, list(a.shape)] for a in arrays], "bytes": sum(a.nbytes for a in arrays),
                        "bool": bool(meta.get("bool")), "sort": sort if isinstance(sort, str) else None,
                        "window": "W%d" % window.number, "name": window.name, "shows": window.what, "source": meta.get("source"),
                        "file": meta.get("path"), "stamp": meta.get("stamp"), "kind": window.pane.kind,
                        "labels": bool(meta.get("labels")), "body": b"".join(a.tobytes() for a in arrays)}
            if action == "busy":                                 # long work of the caller: its time runs in the open window
                window, worker = conversation.find(header.get("window") or "main"), header.get("worker")
                if window is not None:
                    window.times.busy(header.get("work") or {}, (lambda: owners.alive(worker)) if worker else None)
                return {"ok": window is not None}
            if action == "ready":
                conversation.keepers.add(header)
                if self.warming is None:
                    self.warming = deque(kind for kind in dict.fromkeys(("3d", "picture", *fullseye_view.KINDS)) if kind not in pane_classes)
                    self.warm_next()
                return {"ok": True}
            if action == "grab" and offscreen:
                return self.grab(conversation, header)
            raise ValueError("unknown request %r" % (action,))

        # -- conversations -------------------------------------------------------------- #
        def conversation(self, header):
            """The conversation of the caller. A new one gets a name and a colour that no other one has.

            An AI client that runs two MCP servers at the same time holds two talks: the second server gets a conversation of its own.
            A server that comes after the first has ended goes on with its windows."""
            key, server = header["owner"]["key"], header.get("server")
            told = (server or {}).get("client")
            if server:
                mine, first = Keepers._key(server), self.conversations.get(key)
                apart = "%s/%s" % (key, mine)
                if apart in self.conversations or apart in self.past or first is not None and any(
                        number != mine and owners.alive(entry) for number, entry in first.keepers.servers.items()):
                    key = apart
            name = told or header["owner"].get("client") or "Python"
            one = self.conversations.get(key)
            if one is None and key in self.past:
                one = self.revive(self.past.pop(key))
            callers = {plain(n) for n in (told, header["owner"].get("client")) if n} or {"python"}
            if one is None:                                      # the same client comes again: it goes on with the pinned windows and the numbers
                one = next((c for c in reversed(list(self.conversations.values())) if c.windows and c.callers & callers and not any(
                    thing.keepers.left() for thing in (c, *c.windows.values()))), None)
                if one is not None:
                    self.windows_changed()
                    del self.conversations[one.key]
                    one.key, one.keepers = key, Keepers()
                    self.conversations[key] = one
            if one is None:
                used = [c.color for c in self.conversations.values()] + [t.get("color") for s in self.others() for t in s["talks"]]
                color = next((c for c in COLORS if c not in used), COLORS[len(used) % len(COLORS)])
                one = self.conversations[key] = Conversation(key, self.free_client(name), color, bool(told))
            elif told and not one.known:                         # so far only the name of the program was known
                one.call_it(self.free_client(name, one))
            one.callers |= callers
            if server:
                if self.window_epoch and mine not in one.keepers.servers:
                    self.windows_changed()
                one.keepers.add(header)
            return one

        def clients(self, but=None):
            elsewhere = {plain(str(t.get("name"))) for s in self.others() for t in s["talks"]}
            return {plain(c.name) for c in self.conversations.values() if c is not but} | {plain(str(t["name"])) for t in self.past.values()} | (
                elsewhere | RESERVED)

        def free_client(self, name, but=None):
            """*name*, or with a number at its end when another client has it: Qwen, Qwen2, Qwen3."""
            taken = self.clients(but)
            return next(n for n in (name if i == 1 else "%s%d" % (name, i) for i in range(1, len(taken) + 2)) if plain(n) not in taken)

        def rename_client(self, conversation, name):
            name = good_client(name)
            if plain(name) in self.clients(conversation):
                raise ValueError("the name %s belongs to another client already" % name)
            conversation.call_it(name)

        def own(self, conversation, name):
            """What *name* means among the own windows: "[Qwen] W1" is W1 for Qwen. A window of another client is refused."""
            if not name or conversation.find(name) is not None:
                return name
            text = plain(name).lstrip("[")
            for one in self.conversations.values():
                client = plain(one.name)
                rest = text[len(client):].lstrip(" /:]")
                if text.startswith(client) and rest and rest != text[len(client):]:
                    if one is conversation and (one.named(rest) is not None or window_number(rest) is not None):
                        return rest
                    if one is not conversation and one.named(rest) is not None:
                        raise ValueError("%s belongs to %s. A conversation sees and changes only its own windows; open in this one: %s"
                                         % (name, one.name, conversation.titles()))
            return name

        # -- show ----------------------------------------------------------------------- #
        def item(self, header, body):
            from fullseye_view_source import _received
            return _received(header.get("item"), body, header.get("bytes", 0), fullseye_view.KINDS)

        def show(self, conversation, header, body, socket):
            name = self.own(conversation, header.get("window") or "main")
            window = conversation.find(name)
            if window is None:
                if window_number(name) is not None:
                    raise conversation.none(name)
                name = good_name(name)
            place = places.parse(header.get("place"))
            screens = desktop.screens()
            if header.get("screen") is not None:
                places.screen_by_number(screens, header["screen"])
            item = self.item(header, body)
            future = self.load(item["kind"])
            fresh = window is None
            if fresh:
                if not conversation.windows:
                    self.note()
                window = Window(conversation, name, conversation.count + 1)
                conversation.count = window.number
            self.serial += 1
            job = {"socket": socket, "window": window, "window_number": window.number, "start": time.monotonic(),
                   "serial": self.serial, "fresh": fresh, "left": {}}
            job["changed"] = [window] if fresh or any(header.get(k) is not None for k in ("place", "screen", "zoom", "at", "area")) else []
            label, opened = None, False
            try:
                if fresh and item["kind"] == "3d":
                    self.preparing = window
                    label = QtWidgets.QLabel(tr("Preparing…"), window.stage, alignment=Qt.AlignmentFlag.AlignCenter)
                    window.halves.addWidget(label, 1)
                    window.centralWidget().setEnabled(False)
                    base = (places.screen_by_number(screens, header["screen"]) if header.get("screen") is not None else desktop.work_screen(screens))
                    rect = places.resolve(place, screens, header.get("screen")) if place is not None else places.free_spot(
                        None, [base], [r for _, r in self.taken(window)], base)
                    desktop.move(window, rect)
                    window.show()
                while not future.done():
                    yield 10
                if future.exception() is not None:
                    if modules.get(item["kind"]) is future:
                        del modules[item["kind"]]
                    future.result()
                if fresh:
                    yield
                    window.use_pane(item["kind"])
                    if label is not None:
                        window.pane.hide()
                    yield
                job["dropped"] = window.add(item, job["serial"], str(header.get("title") or "")[:200], header.get("run"),
                                            keep=False if fresh else None)
                if fresh:
                    yield
                for thing in (window, conversation):
                    thing.keepers.add(header)
                window.outlived = False                          # it belongs to a conversation that goes on
                front = fresh                                    # a new picture in an open window changes neither its place nor its order
                if fresh:
                    if label is not None:
                        self.preparing = None
                        window.centralWidget().setEnabled(True)
                        window.halves.removeWidget(label)
                        label.hide()
                        label.deleteLater()
                        window.pane.show()
                    conversation.windows[window.number] = window
                    job["changed"] += self.open(window, place, header, screens)
                elif (place, header.get("screen")) not in (window.wish, (None, None)):
                    free, job["left"] = self.free([window])      # a pinned one takes the picture, but stays where it is
                    if free:
                        job["changed"] += self.place(window, place, header, screens)
                        front = True
                if window.isMinimized():
                    desktop.restore(window)
                    front = True
                if desktop.here(window) or front:
                    desktop.front(window)
                opened = True
            finally:
                if fresh and not opened:                         # nothing stays of it, not even its number
                    self.preparing = None
                    number = job["window_number"]
                    if isValid(window):
                        conversation.windows.pop(number, None)
                        window.by_call = True
                        if window.pane is not None:
                            window.pane.release()
                        window.close()
                    if conversation.count == number:
                        conversation.count -= 1
            try:
                if any(header.get(k) is not None for k in ("zoom", "at", "area")):
                    window.pane.set_view(header.get("zoom"), header.get("at"), header.get("area"))
                if header.get("overlays"):
                    window.overlay_words(header["overlays"])
                source = fullseye_view.source_window(item["meta"].get("link") or item["meta"].get("source"))
                if source and hasattr(window.pane, "follow"):
                    window.pane.follow(getattr(conversation.find(source), "pane", None))
                elif item["kind"] == "features" and item["meta"].get("image_path"):      # the window that shows the same file
                    wanted = os.path.normcase(item["meta"]["image_path"])
                    for other in conversation.windows.values():
                        shown = getattr(getattr(other.pane, "canvas", None), "picture", None) if other is not window else None
                        if shown is not None and os.path.normcase(str(getattr(shown, "meta", {}).get("path") or "")) == wanted:
                            window.pane.follow(other.pane)
                for other in conversation.windows.values():
                    other.check_row()
            except ValueError as exc:
                job["remark"] = str(exc)
            self.waiting.append(job)
            window.pane.update()
            QtCore.QTimer.singleShot(0, self.answer_waiting)
            for pause in (100, 400):
                QtCore.QTimer.singleShot(pause, lambda: job in self.waiting and desktop.redraw(window))
            return None                                          # answered when the picture has been drawn (look() asks again every second)

        def open_inset(self, window, number):
            """A small window of a picture gets a large one, which is a window like any other; when it has one, that comes to the front."""
            pane, talk = window.pane, window.conversation
            there = next((w for w in talk.windows.values() if w.pane is pane.insets.views.get(number) is not None), None)
            if there is None:
                item = pane.large(number)
                names, name = {fullseye_view.plain(w.name) for w in talk.windows.values()}, "inset %d" % number
                for more in range(2, 1000):
                    if name not in names:
                        break
                    name = "inset %d (%d)" % (number, more)
                talk.count += 1
                self.serial += 1
                there = Window(talk, name, talk.count)
                there.keepers = Keepers.restore(window.keepers.state()) or Keepers()
                try:
                    there.add(item, self.serial, item["label"], None)
                except Exception:
                    there.by_call = True
                    there.close()
                    talk.count -= 1
                    raise
                talk.windows[there.number] = there
                self.open(there, None, {"owner": {}}, desktop.screens())
                there.pane.look_like(pane, number)
            elif there.isMinimized():
                desktop.restore(there)
            desktop.front(there)

        def answer_waiting(self):
            for job in list(self.waiting):
                window, answer = job["window"], None
                if window.conversation.windows.get(window.number) is not window:
                    answer = {"error": "the window was closed"}
                else:
                    drawn = window.serial_shown >= job["serial"] and window.pane.isVisible()
                    reason, late = desktop.hidden_reason(window) if drawn else "", time.monotonic() - job["start"]
                    if drawn and not reason:
                        answer = {"shown": True, **({"covered": True} if desktop.covered(window) else {})}
                    elif drawn and late > HIDDEN_SECONDS:
                        answer = {"shown": False, "reason": reason}
                    elif late > HIDDEN_SECONDS and self.trouble and self.trouble[0] >= job["start"]:
                        answer = {"shown": False, "reason": "the picture could not be drawn (%s)" % self.trouble[1]}
                    elif late > FIRST_SECONDS:                   # it works on it: the picture comes, so never "not shown"
                        answer = {"shown": "opening"}
                if answer is None:
                    continue
                self.waiting.remove(job)
                try:
                    self.complete(job, window, answer)
                except Exception as exc:                         # noqa: BLE001 - whoever waits must hear something, and the others wait, too
                    sys.excepthook(*sys.exc_info())
                    answer = {"error": "the content cannot be described (%s: %s)" % (type(exc).__name__, exc)}
                warning = self.notes.take_warning() if connected(job["socket"]) else None
                if warning:
                    answer["state_warning"] = warning
                self.reply(job["socket"], answer)

        def complete(self, job, window, answer):
            """What the answer to ``show`` says besides ``shown``."""
            if "error" not in answer:
                answer.update(window="W%d" % window.number, name=window.name, new_window=job["fresh"])
                if answer.get("shown") and window.pane is not None and window.pane.describe().get("content"):
                    answer["content"] = window.pane.describe()["content"]      # after append=True: the whole, not the piece that came
                if job.get("remark"):
                    answer["remark"] = job["remark"]
                answer.update(job["left"])
                if job["dropped"][0]:
                    answer.update(dropped=job["dropped"][0], dropped_why=job["dropped"][1])
                answer.update(self.short(window.conversation, job["changed"]))

        def room(self, header, screens, windows, content=None):
            """The *screens*, with what the terminal of the caller leaves free; the side of it where *windows* stand comes first."""
            terminal = desktop.terminal(header["owner"].get("inside") or ())
            if terminal is None:
                return screens
            return places.with_terminal(screens, terminal, content, [desktop.rect(w) for w in windows])

        def taken(self, window):
            """The other windows on the screens, with their rectangles; also those of other viewers."""
            strange = types.SimpleNamespace(conversation=None)
            return [(w, w.aim if w.asked is None and w.aim else desktop.rect(w)) for c in self.conversations.values() for w in c.windows.values()
                    if w is not window and w.isVisible() and not w.isMinimized()] + [
                        (strange, rect) for rect in desktop.foreign({int(s["pid"]) for s in self.others()})]

        def open(self, window, place, header, screens):
            """Give a new window its place, then make it visible without taking the keyboard. Returns the windows that made room for it."""
            taken = self.taken(window)
            screens = self.room(header, screens, [w for w, _ in taken if w.conversation is window.conversation], window.size_seen())
            return self.settle(window, place, header, screens, taken, fresh=True)

        def place(self, window, place, header, screens):
            """Give an open window another place, or only another screen. Returns the windows that made room for it."""
            if window.isMinimized():
                desktop.restore(window)
            if place is None and window.word:
                place = "word", window.word                      # the same place on another screen
            return self.settle(window, place, header, self.room(header, screens, [window], window.size_seen()), self.taken(window))

        def settle(self, window, place, header, screens, taken, *, fresh=False):
            own = [(w, rect) for w, rect in taken if w.conversation is window.conversation]
            number, others = header.get("screen"), []
            if place is not None:
                rect = places.resolve(place, screens, number, desktop.rect(window) if window.isVisible() and not fresh else None)
            else:
                if number is not None:
                    base = places.screen_by_number(screens, number)
                elif own:
                    base = places.screen_of(own[-1][1], screens)
                else:
                    base = next((s for s in screens if s.get("prefer")), None) or desktop.work_screen(screens)
                if "alone" in base:
                    rect, others = self.share(window, base, own, taken)
                else:                                            # another screen than that of the terminal, or no terminal at all
                    rect = places.free_spot(window.size_seen(), [s for s in screens if "alone" not in s], [r for _, r in taken], base)
            wanted = rect
            rect, others = self._apart(window, rect, place, screens, others)
            if not window.isVisible():
                desktop.move(window, rect)
                window.show()
            self.put(window, rect)                               # now with the real frame
            window.wish = places.parse(header.get("place")), number
            window.word = place[1] if place is not None and place[0] == "word" and rect == wanted else None
            window.fixed = place is not None and place[0] == "pixels"
            return others

        def _apart(self, window, rect, place, screens, others):
            """No window covers another one of this conversation: where *rect* would, the windows make room. One with a *place* that was
            asked for gets it, and those below it go beside it; else all share the room. A window stays where the person has put it.
            A word for a place ("right") gives way to a pinned window, a place in pixels does not.
            Returns the rectangle and the windows that were moved. Without room for all of them everything stays as it was."""
            screen = places.screen_of(rect, screens)
            taken = [(w, r) for w, r in self.taken(window) if places._overlap(r, (screen["x"], screen["y"], screen["width"], screen["height"]))]
            hit = [w for w, r in taken if places._overlap(rect, r)]
            if not hit:
                return rect, others
            asked = place is not None and not (place[0] == "word" and any(w.conversation is not None and w.pinned() for w in hit))
            going = [w for w, _ in taken if w.conversation is window.conversation and w.movable() and (w in hit or not asked)]
            keep = [r for w, r in taken if w not in going] + ([rect] if asked else [])
            areas = [screen["alone"], screen["words"], screen["spare"]] if "alone" in screen else [screen["free"]]
            found = places._beside(len(going) + (not asked), areas, keep, screen["scaling"]) if going or not asked else None
            if found is None:
                return rect, others
            for one, part in zip(going, found):
                self.put(one, part)
                one.word = None
            return rect if asked else found[-1], [*others, *(w for w in going if w not in others)]

        def put(self, window, rect):
            """Move it. X11 adds the frame, and may change the place, a moment later: then once more, and what came out of it counts."""
            desktop.move(window, rect)
            window.asked, window.aim = desktop.rect(window), tuple(rect)
            if app.platformName().startswith("wayland"):         # the system places it: nobody knows who has moved it
                window.asked = window.aim = None
            if app.platformName() != "xcb":
                return
            window.asked, aim = None, window.aim

            def again(last):
                if window.conversation.windows.get(window.number) is window and window.aim is aim:
                    if last:
                        window.asked = desktop.rect(window)
                    else:
                        desktop.move(window, aim)
            for pause, last in ((60, False), (250, False), (700, True)):
                QtCore.QTimer.singleShot(pause, lambda end=last: again(end))

        def share(self, window, screen, own, taken):
            """A place for *window* in the area that a terminal leaves to pictures without a place, and the own windows that became
            smaller for it. A window stays where the person has moved it, or where a call has put it by pixels."""
            area, scale, content = screen["alone"], screen["scaling"], window.size_seen()
            mine = sorted((w for w, rect in own if w.movable() and places.mostly(rect, area)),
                          key=lambda w: desktop.rect(w)[1::-1])
            gap = places.empty_part(area, [rect for _, rect in taken], content, scale)
            rest = [rect for w, rect in taken if w not in mine]
            free = places.empty_part(area, rest, content, scale) or places.stepped(area, rest, scale)
            parts = places.shares(len(mine) + 1, free, screen["side"], scale)
            if gap and places.seen(content, gap[2:], scale) >= 0.95 * places.seen(content, parts[-1][2:], scale):
                return gap, []                                   # one was closed: nobody has to move
            for one, part in zip(mine, parts):
                self.put(one, part)
                one.word = None
            return parts[-1], mine

        # -- the window tool ------------------------------------------------------------ #
        def pick(self, conversation, name, single=False):
            """The windows meant by *name*: number, name, part of the title, a word for a place ("left"), or "all"."""
            windows, name = conversation.windows, self.own(conversation, name)
            if name and plain(name) in ("all", "*", "every", "everything"):
                return list(windows.values())
            if name:
                if self.preparing_window(conversation, name):
                    raise ValueError("the window %s is being prepared" % name)
                screens, there = desktop.screens(), []
                word = places.SAME.get(plain(name), plain(name))
                window = conversation.find(name)
                if window is not None:
                    if word in places.WORDS and word != places.word_for(desktop.rect(window), screens):
                        there = [w for w in windows.values() if w is not window and places.word_for(desktop.rect(w), screens) == word]
                    if there:                                    # the window "left" stands at the right, and another one at the left
                        raise ValueError("%r is the name of W%d, and %s stands there; say the number" % (
                            name, window.number, conversation.titles(there)))
                    return [window]
                if window_number(name) is not None or conversation.missing(name):
                    raise conversation.none(name)
                part = [w for w in windows.values() if plain(name) in plain(w.called())]
                closed = [g for g in conversation.gone if plain(name) in plain("W%d: %s" % (g["number"], g["title"]))]
                if len(part) == 1 and not closed:
                    return part
                if part and closed:
                    raise ValueError("%r fits %s, but also W%d: %s, which %s; say the number" % (
                        name, conversation.titles(part), closed[-1]["number"], closed[-1]["title"], closed[-1]["why"]))
                if part:
                    raise ValueError("%d windows fit %r: %s; say the number" % (len(part), name, conversation.titles(part)))
                if word in places.WORDS:
                    there = [w for w in windows.values() if word in (places.word_for(desktop.rect(w), screens), w.word)]
                    if not there and word in ("left", "right", "top", "bottom") and len(windows) > 1:
                        axis, last = (0 if word in ("left", "right") else 1), word in ("right", "bottom")
                        order = sorted(windows.values(), key=lambda w: desktop.rect(w)[axis] + desktop.rect(w)[axis + 2] / 2)
                        there = [order[-1 if last else 0]]
                    if len(there) == 1:
                        return there
                raise ValueError("no window %r; open are: %s" % (name, conversation.titles()))
            if not windows:
                raise ValueError("no window is open")
            if len(windows) == 1 or not single:
                return list(windows.values())
            raise ValueError("which window? open are: %s; or all (a # is a comment in a command line: write W2, not #2)" % conversation.titles())

        def change(self, conversation, header):
            action, name = header.get("action") or "", header.get("window")
            view = {k: header[k] for k in ("zoom", "at", "area", "view", "yaw", "pitch", "pivot") if header.get(k) is not None}
            place = places.parse(header.get("place"))
            if not action:
                action = "place" if place is not None or name and header.get("screen") is not None else "zoom" if view else "list"
            if action == "rename" and isinstance(name, str) and plain(name) in CLIENT_WORDS:
                self.rename_client(conversation, header.get("name") or "")
                conversation.keepers.add(header)
                return {"done": "this conversation is now called %s" % conversation.name, **self.short(conversation)}
            named = isinstance(name, str) and plain(name) not in ("", "all", "*", "every", "everything")
            if action == "close" and (name or not conversation.windows):
                cancelled = self.cancel_preparing(conversation, name if named else None)
                if cancelled and (not conversation.windows or named and conversation.find(name) is None):
                    return {"done": "cancelled the preparing show", **self.short(conversation)}
            if action == "list" or not conversation.windows:
                if action != "list" and named:
                    if self.preparing_window(conversation, name):
                        raise ValueError("the window %s is being prepared" % name)
                    raise conversation.none(name)
                if action not in ("list", "close"):
                    raise ValueError("no window is open")
                if action == "close":
                    return {"done": "no window was open", **self.short(conversation)}
                return self.long(conversation, name, header.get("everyone"))
            screens = desktop.screens()
            if action == "close":
                chosen, left = self.free(self.pick(conversation, name, single=True))
                for window in chosen:
                    window.by_call = True
                    window.close()
                return {"done": "closed %s" % conversation.titles(chosen) if chosen else "nothing was closed", **left, **self.short(conversation)}
            if action == "tile":
                chosen = [w for n in (name if isinstance(name, list) else [name or "all"]) for w in self.pick(conversation, n)]
                if header.get("join"):                           # new ones of a command: with those that stood there before
                    chosen = [w for w, _ in self.taken(None) if w.conversation is conversation and w not in chosen and w.movable()] + chosen
                chosen, left = self.free(chosen)
                if not chosen:
                    return {"done": "nothing was moved", **left, **self.short(conversation)}
                screens = self.room(header, screens, chosen)
                base = (places.screen_by_number(screens, header["screen"]) if header.get("screen") is not None
                        else places.screen_of(desktop.rect(chosen[0]), screens))
                area = base.get("words") or base["free"]         # beside the windows that stay where they are, when there is room for all
                keep = [rect for w, rect in self.taken(None) if w not in chosen and places._overlap(rect, area) and (
                    w.conversation is not None and w.pinned() or w.conversation is conversation and not w.movable())]
                for window, rect in zip(chosen, keep and places._beside(len(chosen), [area, base.get("spare", area)], keep, base["scaling"]) or places.tiles(len(chosen), base)):
                    if window.isMinimized():
                        desktop.restore(window)
                    self.put(window, rect)
                    desktop.front(window)
                    window.wish = ("pixels", rect), None
                    window.word, window.fixed = places.word_for(rect, screens), False
                return {"done": "%d window%s side by side" % (len(chosen), "" if len(chosen) == 1 else "s"), **left,
                        **self.short(conversation, chosen)}
            chosen = self.pick(conversation, name, single=True)
            done, left, moved = [], {}, []
            if action == "rename":
                if len(chosen) != 1:
                    raise ValueError("one name for one window")
                conversation.rename(chosen[0], header.get("name") or "")
                return {"done": "W%d is now called %s" % (chosen[0].number, chosen[0].name), **self.short(conversation)}
            if action == "pin":
                if header.get("on") is False:
                    raise ValueError("only the person can take the pin out, with the button in the window")
                for window in chosen:
                    window.pin.setChecked(True)
                done.append("pinned %s; only the person can unpin or close it" % conversation.titles(chosen))
            if action == "front" and header.get("on") is not None:
                for window in chosen:
                    window.always_front.setChecked(bool(header["on"]))
                done.append("%s %s in front" % (conversation.titles(chosen), "stays always" if header["on"] else "is no longer always"))
            if action == "front" and header.get("on") is not False:
                for window in chosen:
                    if window.isMinimized():
                        desktop.restore(window)
                    desktop.here(window)
                    desktop.front(window)
                if header.get("on") is None:
                    done.append("brought %s to the front" % conversation.titles(chosen))
            elif place is not None or action == "place" and header.get("screen") is not None:
                if len(chosen) > 1:
                    raise ValueError("one place for one window; to arrange all of them use tile")
                free, left = self.free(chosen)
                if free:
                    moved = self.place(chosen[0], place, header, screens)
                    desktop.front(chosen[0])
                done.append("placed %s" % conversation.titles(chosen) if free else "nothing was moved")
            elif action == "place":
                raise ValueError("where? %s" % places.HELP)
            if view:
                for window in chosen:
                    if window.pane.kind != "3d" and set(view) & {"view", "yaw", "pitch", "pivot"}:
                        raise ValueError("%s shows a %s; view, yaw, pitch and pivot are for 3-D" % (conversation.titles([window]), window.pane.kind))
                    window.pane.set_view(**view)
                done.append("changed the %s of %s" % ("view" if set(view) & {"view", "yaw", "pitch", "pivot"} else "zoom", conversation.titles(chosen)))
            elif action == "zoom":
                raise ValueError('zoom is "fit", "1:1" or a factor such as 4; at is x, y; area is x, y, width, height in pixels of the picture')
            if action == "copy":
                pane = chosen[0].pane
                note, missed = pane.copy(header.get("what")), pane.without("")
                chosen[0].say(note)
                missed = missed if missed and missed in note else ""
                value = (note.replace(missed, "") if missed else note).partition(": ")[2].strip()
                done.append("copied %s%s to the clipboard%s" % (value and value + " of ", chosen[0].seen(), pane.missed() if missed else ""))
            if action == "save":
                chosen[0].pane.save(header["path"])
                pane = chosen[0].pane
                done.append("saved %s (%s)%s" % (header["path"], chosen[0].seen(), pane.missed() if pane.saved("", header["path"]) else ""))
            if action == "overlays":
                for window in chosen:
                    done.append("%s: %s" % (window.seen(), window.overlay_words(header.get("what"))))
            if action == "do":
                window = chosen[0]
                if not hasattr(window.pane, "command"):
                    raise ValueError("%s shows a %s, which has no commands of its own" % (conversation.titles([window]), window.pane.kind))
                words = header.get("what")
                if (words if isinstance(words, str) else " ".join(words)).strip().lower() in ("help", "?"):
                    known = window.pane.COMMANDS
                    answer = {"commands": known if isinstance(known, (str, dict)) else ", ".join(known), "done": "the commands of a %s" % window.pane.kind}
                elif "files" in header or header.get("server"):   # from the MCP server: it has checked the names, no other file is opened
                    with fullseye_view_kinds._only_from(header.get("files")):
                        answer = window.pane.command(words)
                else:
                    answer = window.pane.command(words)
                answer = dict(answer) if isinstance(answer, dict) else {"done": str(answer or "").rstrip(".")}
                done.append("%s: %s" % (window.seen(), str(answer.pop("done", "") or "done").rstrip(".")))
                if answer:
                    left["answer"] = answer
            if action not in ("place", "front", "pin", "zoom", "copy", "save", "do", "overlays"):
                raise ValueError("unknown action %r: use %s" % (action, ", ".join(fullseye_view.ACTIONS)))
            app.processEvents()
            return {"done": "; ".join(done), **left, **self.short(conversation, chosen + moved if action in ("place", "zoom") else ())}

        def free(self, chosen):
            """*chosen* without the pinned windows, and those as a part of the answer."""
            held = [w for w in chosen if w.pinned()]
            return [w for w in chosen if w not in held], {"left_pinned": ["W%d: %s" % (w.number, w.name) for w in held]} if held else {}

        def news(self, conversation, result):
            if conversation.closed:
                result["closed_by_person"], conversation.closed = conversation.closed, []
            if conversation.lost:
                result["lost"], conversation.lost = conversation.lost, []
            result["viewer"] = {"version": fullseye_view.version(), "kinds": list(fullseye_view.KINDS), "can": list(fullseye_view.CAN)}
            return result

        def short(self, conversation, changed=()):
            """The windows that are open now, for the end of every answer; *changed*: those whose place or zoom this call has set."""
            screens = desktop.screens()
            keep = ("window", "name", "title", "shows", "place", "word", "screen", "zoom", "mode", "area", "minimized", "moved_by_person",
                    "clicked_last", "marked", "pinned", "front", "hidden", "tidy", "number", "data", "view", "at", "pivot")
            facts = [{**{k: v for k, v in w.facts(screens).items() if k in keep}, **({"changed": True} if w in changed else {})}
                     for w in conversation.windows.values()]
            if len(screens) == 1:
                for one in facts:
                    one.pop("screen", None)
            itself = {"placed_by_system": True} if changed and app.platformName().startswith("wayland") else {}
            return self.news(conversation, {"windows": facts, "client": conversation.name, **itself})

        def cancel_preparing(self, conversation, name):
            """この会話の保留中の表示を取り消す。 / Cancel pending shows in this conversation."""
            def matches(job):
                return job[0] is conversation and (name is None or plain(job[1].get("window") or "main") == plain(name))

            cancelled = [job for job in self.deferred if matches(job)]
            self.deferred = deque(job for job in self.deferred if not matches(job))
            for _, _, _, socket in cancelled:
                self.reply(socket, {"shown": False, "reason": "the show was cancelled while preparing"})
            pending = self.preparing
            if self.showing and (matches(self.showing) or self.showing[0] is conversation and pending is not None
                                 and isValid(pending) and window_number(name) == pending.number):
                self.cancel_show(self.showing)
                return len(cancelled) + 1
            return len(cancelled)

        def long(self, conversation, name=None, everyone=False):
            """The list. *everyone*: a section for each conversation that has windows; the others can only be looked at."""
            screens = desktop.screens()
            def listed(talk, name=None):
                if name and plain(name) in ("all", "*", "every", "everything"):
                    name = None
                pending = self.preparing_window(talk, name)
                if pending is not None:
                    facts = {**pending.facts(screens), "preparing": True}
                    return [facts] if name else [w.facts(screens) for w in talk.windows.values()] + [facts]
                return [w.facts(screens) for w in (self.pick(talk, name) if name else talk.windows.values())]

            answer = {"client": conversation.name, "windows": listed(conversation, name),
                      "screens": [{k: v for k, v in s.items() if k != "handle"} for s in screens]}
            if everyone:
                answer["clients"] = [{"client": c.name, "windows": facts} for c in self.conversations.values() if (facts := listed(c))]
            return self.news(conversation, answer)

        def preparing_window(self, conversation, name):
            """一覧に出る準備中の窓を探す。 / Find the preparing window shown in the list."""
            pending = self.preparing
            if pending is not None and isValid(pending) and pending.conversation is conversation:
                if not name or plain(name) == plain(pending.name) or window_number(name) == pending.number:
                    return pending
            return None

        def grab(self, conversation, header):
            """For tests on the platform "offscreen": what the window shows (its drawing area, or the *whole* window), as a PNG in base64.

            The window is photographed, not the drawing area alone: that one would also draw itself while it is hidden in the window."""
            window = self.pick(conversation, header.get("window") or "main")[0]
            part = window.rect()
            if not header.get("whole"):
                canvas = window.pane.canvas.viewport()
                part = QtCore.QRect(canvas.mapTo(window, QtCore.QPoint(0, 0)), canvas.size())
            space = QtCore.QBuffer()
            space.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
            _grab_picture(window, part).toImage().save(space, "PNG")
            return {"png": bytes(space.data().toBase64()).decode("ascii"), "facts": window.facts(desktop.screens()),
                    "strip": [window.strip.item(i).data(Qt.ItemDataRole.UserRole) for i in range(window.strip.count())]}

        def choose(self, part, key, value):
            """The person has chosen where the buttons or the small pictures ("list") are, or whether they hide: for all windows, also for later ones."""
            self.edges[part][key] = value
            if part == "list" and key == "show" and value != "near":
                self.unhidden = value
            rows.write_part(part, self.edges[part])
            for conversation in self.conversations.values():
                for window in conversation.windows.values():
                    window.fit_strip()
                    window.turn()
                    window.set_cube()

        def screens_changed(self):
            """A screen was plugged in or out: every window is on one that is there. The person has not moved them."""
            screens = desktop.screens()
            for conversation in self.conversations.values():
                for window in conversation.windows.values():
                    if window.isVisible() and not window.isMinimized() and not window.isMaximized():
                        rect = desktop.rect(window)
                        self.put(window, places.clamp(rect, places.screen_of(rect, screens)))

        # -- the end -------------------------------------------------------------------- #
        def bye(self, server):
            """An MCP server ends: windows that only it has used close with it."""
            for conversation in list(self.conversations.values()):
                for thing in [*conversation.windows.values(), conversation]:
                    thing.keepers.drop(server)
            self.look()

        def look(self):
            """Close every window that nobody keeps open any more; end the process when no conversation goes on."""
            for job in self.waiting:
                window, late = job["window"], time.monotonic() - job["start"]
                if window.serial_shown < job["serial"] and late > job.get("mend", MEND_SECONDS):
                    job["mend"] = late + 2 * MEND_SECONDS
                    desktop.mend(window)
                try:
                    desktop.redraw(window)
                except Exception:                                # noqa: BLE001 - this window cannot be drawn; the others go on
                    sys.excepthook(*sys.exc_info())
            self.answer_waiting()
            for key, conversation in list(self.conversations.items()):
                for window in list(conversation.windows.values()):
                    if not window.keepers.left():
                        if window.pinned() and not window.outlived:                             # it stays, also when the person takes the pin out later
                            window.outlived, window.alone = True, time.monotonic()
                        if window.outlived and not (offscreen and time.monotonic() - window.alone > IDLE_SECONDS):
                            continue                             # without a screen nobody can ever close it: it ends some time after its conversation
                        window.by_call = True
                        window.close()
                if conversation.lost and time.monotonic() - self.started < GRACE_SECONDS:
                    continue                                     # it has not yet been told that its windows are gone
                if self.showing is None and not conversation.windows and not conversation.keepers.left(known=True):
                    if conversation.count and conversation.keepers.known():
                        self.past[key] = conversation.state()    # the numbers go on when it shows a picture again
                    del self.conversations[key]
            for key, talk in list(self.past.items()):
                if Keepers.restore(talk.get("keep") or {}) is None:
                    del self.past[key]
            self.note(heartbeat=bool(self.conversations))
            if self.conversations:
                self.quit_timer.stop()
            elif self.used and self.quit_timer.remainingTime() not in range(STAY_SECONDS * 1000 + 1):
                self.quit_timer.start(STAY_SECONDS * 1000)

        def eventFilter(self, thing, event):
            if event.type() in (QtCore.QEvent.Type.ShortcutOverride, QtCore.QEvent.Type.KeyPress):
                window = thing.window() if isinstance(thing, QtWidgets.QWidget) else None
                if isinstance(window, Window) and window.tour is not None and window.tour.take_key(event):
                    return True
                if isinstance(window, Window) and window.tidy and event.key() == Qt.Key.Key_Escape:
                    if event.type() == QtCore.QEvent.Type.KeyPress:
                        window.set_tidy(False)
                    event.accept()
                    return True
            if event.type() == QtCore.QEvent.Type.Shortcut and isinstance(thing, QtGui.QAction) and isinstance(thing.parent(), QtWidgets.QWidget):
                window = thing.parent().window()                 # a key of the pane is work in the window too
                if isinstance(window, Window) and thing not in (window.help_action, window.menu_action):
                    window.touched()
            if event.type() in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.Wheel):
                window = thing.window() if isinstance(thing, QtWidgets.QWidget) else None
                if window is not None and window.objectName() == "view_bar":       # the switches in the title bar
                    window = window.parent()
                if isinstance(window, Window):
                    window.keepers.used = time.monotonic()
                    window.conversation.clicked = window
                    if thing is not window.help and (event.type() != QtCore.QEvent.Type.KeyPress or window.pane is not None and window.pane.isAncestorOf(thing)
                                                     and event.key() not in NO_WORK):
                        window.touched()
            return False

        def leave(self):
            if self.showing is None and not self.deferred and not any(c.windows for c in self.conversations.values()):
                self.server.close()
                self.forget()
                app.quit()

    modules = {}
    loader = _viewer_worker("viewer-import")
    service = Service()

    def trouble(kind, value, where, *, report=True):
        """待っている表示要求には毎回エラーを記録する。 / Record every failure for the pending show request."""
        text = str(value).rsplit("Error calling Python override of ", 1)[-1].partition("(): ")     # Qt repeats this for every level
        text = " ".join((text[2] or text[0]).split())[:200]
        service.trouble = time.monotonic(), "%s: %s" % (kind.__name__, text) if text else kind.__name__
        if report:
            sys.__excepthook__(kind, value, where)
    sys.excepthook = trouble
    app.installEventFilter(service)
    if os.name != "nt":                                          # the system ends or somebody ends this program: leave no socket and no lock
        import signal
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(number, lambda *_: (service.note(), service.server.close(), app.quit()))
    with _paint_error_reporter(trouble):
        code = app.exec()
    loader.shutdown()
    service.notes.close(service.remove_notes)
    if service.heartbeat is not None:
        service.heartbeat.close()
    if offscreen:                                                # this clipboard belongs to the process alone, and Qt deletes its content only after
        QtGui.QGuiApplication.clipboard().clear()                # the end of Python: a QMimeData made in Python crashes there. Never on a real desktop
    release(lock)
    return code


def program_icon(QtGui, QtCore, folder=None):
    """The icon of Fullseye: from its files, else drawn (a window without an icon looks like a stray program in the task bar)."""
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "studio_assets") if folder is None else folder
    for name in ("fullseye.ico", "fullseye_256.png", "fullseye.png"):
        found = QtGui.QIcon(os.path.join(folder, name)) if os.path.isfile(os.path.join(folder, name)) else None
        if found is not None and not found.pixmap(64, 64).isNull():
            return found
    drawn = QtGui.QPixmap(256, 256)
    drawn.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(drawn) as pen:
        pen.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen.setPen(QtCore.Qt.PenStyle.NoPen)
        dark = "#0F203C"                                             # the sign of Fullseye: two rings around a point, cut by a cross
        for color, radius in ((dark, 128), ("#17B8A6", 119), (dark, 88), ("#F5A623", 73), (dark, 41)):
            pen.setBrush(QtGui.QColor(color))
            pen.drawEllipse(QtCore.QPointF(128, 128), radius, radius)
        pen.fillRect(QtCore.QRectF(123, 6, 10, 244), QtGui.QColor(dark))
        pen.fillRect(QtCore.QRectF(6, 123, 244, 10), QtGui.QColor(dark))
        pen.setBrush(QtGui.QColor("#FFF3D6"))
        pen.drawEllipse(QtCore.QPointF(128, 128), 30, 30)
    return QtGui.QIcon(drawn)


#: Qt variables of the person that concern the look or the platform and lead to no foreign plugin.
KEEP_ENVIRONMENT = frozenset(("QT_QPA_PLATFORM", "QT_SCALE_FACTOR", "QT_FONT_DPI", "QT_ENABLE_HIGHDPI_SCALING", "QT_SCREEN_SCALE_FACTORS",
                              "QT_AUTO_SCREEN_SCALE_FACTOR", "QT_SCALE_FACTOR_ROUNDING_POLICY", "QT_IM_MODULE", "QT_XCB_GL_INTEGRATION"))


# --------------------------------------------------------------------------- #
# only one viewer
# --------------------------------------------------------------------------- #
def single(endpoint, wait=4.0):
    """Hold the name of this viewer; ``None`` when another one has it. The system frees it when the process ends."""
    end = time.monotonic() + wait
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        while True:
            handle = kernel.CreateMutexW(None, False, "Local\\" + endpoint)
            if handle and ctypes.get_last_error() != 183:         # already exists
                return handle
            if handle:
                kernel.CloseHandle(handle)
            if time.monotonic() > end:
                return None
            time.sleep(0.05)
    import fcntl

    import fullseye_view
    fullseye_view.private_folder(endpoint, make=True)
    fh = open(endpoint + ".lock", "a")                            # noqa: SIM115 - held as long as the process lives
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.path.exists(fh.name) and os.path.samestat(os.fstat(fh.fileno()), os.stat(fh.name)):
                return fh
            fh.close()                                           # the viewer before has just removed this file: take the new one
            fullseye_view.private_folder(endpoint, make=True)
            fh = open(endpoint + ".lock", "a")                   # noqa: SIM115
        except OSError:
            if time.monotonic() > end:
                fh.close()
                return None
            time.sleep(0.05)


def release(lock):
    if os.name != "nt":
        try:
            os.unlink(lock.name)
        except OSError:
            pass
        lock.close()
        try:
            os.rmdir(os.path.dirname(lock.name))                 # only when it is empty
        except OSError:
            pass


def main():
    try:
        instance = sys.argv[3] if len(sys.argv) == 4 and sys.argv[2] == "--instance" else None
        return serve(sys.argv[1], instance)
    except Exception:                                            # noqa: BLE001 - the reason goes where the caller can read it
        import traceback
        text = traceback.format_exc()
        if sys.stderr is not None:
            sys.stderr.write(text)
        return 4


if __name__ == "__main__":
    sys.exit(main())
