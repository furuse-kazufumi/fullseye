# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The viewer process: owns the windows that ``fullseye.show`` opens. Started by ``fullseye_view`` when needed.

One small Qt process per person and desktop. It listens on a local pipe, keeps the windows of every conversation
apart, remembers the last results of each window, puts windows where they are asked to be, and closes them when the
conversation they belong to is over. It ends itself when no conversation is left that has used it. No file is written.

What is *inside* a window is a pane, see :data:`PANE`; the window knows nothing else about it.
"""
from __future__ import annotations

import html
import json
import math
import os
import sys
import time

import fullseye_view_owner as owners
import fullseye_view_place as places
import fullseye_view_terminal as terminals

PANE = """What a window needs from the part inside it (a QWidget class made by ``pane_class(QtWidgets, QtGui, QtCore)``).

kind                                  name of the kind of content ("picture")
painted = Signal(int)                 the content with this serial has really been drawn; emitted while drawing
status = Signal(str)                  text for the line at the bottom of the window
view_changed = Signal()               zoom or visible part changed, by the person or by set_view
said = Signal(str)                    a short note for the person ("copied"), shown for two seconds
set_content(item, serial, keep=True)  show an item {"kind", "label", "meta", "arrays"}; with keep the zoom and the position stay when
                                      the new content fits the old one; ValueError with one plain sentence when it cannot be shown
describe() -> dict                    short facts for the list of windows, plain JSON: {"size": [w, h], "type": "uint8", "note": ...}
view() -> dict                        {"zoom": 2.0, "mode": "fit" | "1:1" | "free", "area": [x, y, width, height]}
set_view(zoom=None, at=None, area=None)   ValueError names the right words
thumbnail(item, width, height)        static; a small QImage for the strip of results
tool_actions() -> [QAction]           buttons at the top left; menu_actions() -> [QAction or None] the right-click menu (None = line)
copy(what=None) -> str                write the clipboard, return the note for the person ("copied"); only called when somebody asks for it.
                                      ``COPIES`` (class attribute) lists the words for *what*, the usual one first: ("picture", "visible",
                                      "value"); a table has ("cells", "tsv", "picture"), a text ("text", "picture")
save(path)                            write what is shown
data() -> [array, ...]                what was given to the window, at full depth (``window:NAME`` as a source hands on the first one)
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
STAY_SECONDS = 1                                                 # the process waits this long after the last conversation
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

    def front(self, window):
        window.raise_()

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
        window.hide()
        window.show()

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
        for after in (-1, -2):                                   # topmost and back again: on top, the keyboard stays where it is
            self.user.SetWindowPos(handle, self.w.HWND(after), 0, 0, 0, 0, 0x0013)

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

    def restore(self, window):
        self.user.ShowWindow(int(window.winId()), 4)

    def here(self, window):
        cloaked = self.w.DWORD(0)
        if self.dwm.DwmGetWindowAttribute(int(window.winId()), 14, self.c.byref(cloaked), 4) != 0 or not cloaked.value:
            return False
        window.hide()                                            # a window that is shown again comes up on the desktop in use
        window.show()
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
def same_item(one, other):
    """The same picture with the same words."""
    import numpy as np
    return (one["kind"] == other["kind"] and one["label"] == other["label"] and len(one["arrays"]) == len(other["arrays"])
            and all(a.dtype == b.dtype and a.shape == b.shape and np.array_equal(np.frombuffer(a, np.uint8), np.frombuffer(b, np.uint8))
                    for a, b in zip(one["arrays"], other["arrays"])))


class Keepers:
    """Who keeps a window open: the MCP servers that have used it, and the client or terminal of the last call from a command line."""

    def __init__(self):
        self.servers, self.call, self.used = {}, None, time.monotonic()

    @staticmethod
    def _key(server):
        return "%s-%s" % (server["pid"], server["start"])

    def add(self, header):
        self.used = time.monotonic()
        server = header.get("server")
        if server:
            self.servers[self._key(server)] = server
        else:
            self.call = {"watch": list(header["owner"].get("watch") or []), "last": time.monotonic()}

    def drop(self, server):
        if self.servers.pop(self._key(server), None) is not None and not self.servers and self.call is None:
            self.used = -math.inf                                # it was the only one

    def left(self, known=False):
        """Is somebody left? Where nobody can be watched the answer is yes for :data:`IDLE_SECONDS` after the last use.
        *known* (no window is open): only while an MCP server runs, or for that time while the client of a command line runs."""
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
        return now - self.used <= IDLE_SECONDS and (not known or call is not None and bool(call["watch"]))


def serve(endpoint):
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
    picture = os.path.join(os.path.dirname(os.path.abspath(__file__)), "studio_assets", "fullseye.ico")
    if os.path.isfile(picture):
        app.setWindowIcon(QtGui.QIcon(picture))
    pane_classes = {}

    def pane_class(kind):
        if kind not in pane_classes:
            if kind not in fullseye_view.KINDS:
                raise ValueError("this viewer does not know content of the kind %r" % (kind,))
            module = __import__(fullseye_view.KINDS[kind][1])
            pane_classes[kind] = module.pane_class(QtWidgets, QtGui, QtCore)
        return pane_classes[kind]

    class Strip(QtWidgets.QListWidget):
        """The last results as small pictures: click one, or use the arrow keys."""

        chosen = QtCore.Signal(int)
        SIZE = QtCore.QSize(76, 46)

        def __init__(self, parent):
            super().__init__(parent)
            self.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
            self.setFlow(QtWidgets.QListView.Flow.LeftToRight)
            self.setMovement(QtWidgets.QListView.Movement.Static)
            self.setWrapping(False)
            self.setIconSize(self.SIZE)
            self.ensurePolished()
            metrics = self.fontMetrics()                         # two lines: "median a=0.2 b=0.5" and "median a=0.8 b=0.5" differ inside
            grid = QtCore.QSize(max(112, metrics.horizontalAdvance("step 10: median") + 18), self.SIZE.height() + 2 * metrics.lineSpacing() + 14)
            self.setGridSize(grid)
            self.setUniformItemSizes(True)
            self.setWordWrap(False)
            self.setTextElideMode(Qt.TextElideMode.ElideNone)
            self.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setFixedHeight(grid.height() + 4)
            self.setStyleSheet(studio_theme.fill(
                "QListWidget {{ background: {chrome}; border: none; border-top: 1px solid {line}; border-radius: 0; padding: 0; }}"
                "QListWidget::item {{ height: @px; padding: 2px; color: {muted}; }}"
                "QListWidget::item:selected {{ background: {hover}; color: {text}; border: 1px solid {accent}; }}").replace("@", str(grid.height() - 4)))
            self.itemClicked.connect(lambda item: self.chosen.emit(self.row(item)))

        def add_result(self, icon, label):
            """One more small picture with its label on at most two lines. What does not fit is cut in the middle: steps differ at the end."""
            metrics, width = self.fontMetrics(), self.gridSize().width() - 14
            first, rest = "", label
            if metrics.horizontalAdvance(label) > width:
                pieces, glue = (label.split(" "), " ") if " " in label.strip() else (list(label), "")
                fits = [n for n in range(1, len(pieces)) if metrics.horizontalAdvance(glue.join(pieces[:n])) <= width]
                if fits:
                    first, rest = glue.join(pieces[:fits[-1]]) + "\n", glue.join(pieces[fits[-1]:])
            entry = QtWidgets.QListWidgetItem(icon, first + metrics.elidedText(rest, Qt.TextElideMode.ElideMiddle, width))
            entry.setToolTip(label)
            entry.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            entry.setSizeHint(self.gridSize() - QtCore.QSize(4, 2))
            self.addItem(entry)

        def wheelEvent(self, event):
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - (event.angleDelta().y() or event.angleDelta().x()) // 2)
            event.accept()

    class Window(QtWidgets.QMainWindow):
        """One named window of a conversation."""

        def __init__(self, conversation, name, number):
            super().__init__(None, Qt.WindowType.Window)
            self.conversation, self.name, self.number = conversation, name, number
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.results, self.index, self.run, self.left_out = [], -1, None, 0
            self.pane, self.tools = None, None
            self.serial_shown = 0                                # last serial that has really been drawn
            self.asked, self.aim = None, None                    # rectangle after the last change made by a call; the one it aims at
            self.wish = (None, None)                             # place (parsed) and screen that the last call asked for
            self.word, self.fixed = None, False                  # word for the place it was given; was it given in pixels?
            self.keepers = Keepers()
            self.what = ""
            self.by_call = False                                 # closed by a call, not by the person
            body = QtWidgets.QWidget(self)
            self.box = QtWidgets.QVBoxLayout(body)
            self.box.setContentsMargins(0, 0, 0, 0)
            self.box.setSpacing(0)
            self.strip = Strip(body)
            self.strip.chosen.connect(self.turn_to)
            self.line = QtWidgets.QLabel(body)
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
            self.box.addWidget(self.strip)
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
                    QtGui.QShortcut(QtGui.QKeySequence(key), self, lambda s=step: self.turn_to(self.index + s))
            QtGui.QShortcut(QtGui.QKeySequence("Ctrl+W"), self, self.close)

        # -- content -------------------------------------------------------------------- #
        def use_pane(self, kind):
            if self.pane is not None and self.pane.kind == kind:
                return
            pane = pane_class(kind)(self.centralWidget())        # a parent from the start: a pane that was hidden once stays dark
            if self.pane is not None:
                self.pane.release()
                self.pane.setParent(None)
                self.pane.deleteLater()
            self.pane = pane
            self.box.insertWidget(0, pane, 1)
            pane.painted.connect(self.painted)
            pane.status.connect(self.line.setText)
            pane.said.connect(self.say)
            pane.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            pane.customContextMenuRequested.connect(self.menu_at)
            for child in pane.findChildren(QtWidgets.QWidget):
                child.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            pane.show()
            self.tools = QtWidgets.QWidget(pane)
            self.tools.setObjectName("view_tools")
            self.tools.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self.tools.setStyleSheet(studio_theme.fill("#view_tools {{ background: {chrome_rgba}; border-radius: 6px; }}"))
            row = QtWidgets.QHBoxLayout(self.tools)
            row.setContentsMargins(3, 3, 3, 3)
            row.setSpacing(2)
            for action in pane.tool_actions():
                button = QtWidgets.QToolButton(self.tools)
                button.setDefaultAction(action)
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setIconSize(QtCore.QSize(16, 16))
                button.setFixedSize(24, 24)
                button.setProperty("iconOnly", True)
                button.setAccessibleName(action.text())
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                row.addWidget(button)
            self.tools.adjustSize()
            self.tools.move(6, 6)
            self.tools.show()
            self.tools.raise_()

        def painted(self, serial):
            self.serial_shown = serial
            QtCore.QTimer.singleShot(0, service.answer_waiting)

        def add(self, item, serial, title, run):
            """Show one more result. The old one stays when the new one cannot be shown (``ValueError``)."""
            old = self.pane
            self.use_pane(item["kind"])
            try:
                self.pane.set_content(item, serial, keep=old is self.pane)
            except Exception:
                if self.results:
                    self.turn_to(self.index)
                raise
            size = sum(a.nbytes for a in item["arrays"])
            for index, old in enumerate(self.results):           # the same picture with the same title stays one: it moves to the end
                if old["title"] == title and same_item(old["item"], item):
                    del self.results[index]
                    self.strip.takeItem(index)
                    break
            self.results.append({"item": item, "title": title, "bytes": size, "run": run, "serial": serial})
            picture = self.pane.thumbnail(item, self.strip.SIZE.width(), self.strip.SIZE.height())
            small = QtGui.QPixmap.fromImage(picture)
            look = QtGui.QIcon(small)
            look.addPixmap(small, QtGui.QIcon.Mode.Selected)     # the chosen one keeps its own colours
            self.strip.add_result(look, item["label"] or title or "")
            if run != self.run:
                self.run, self.left_out = run, 0
            while len(self.results) > KEEP or (len(self.results) > 1 and sum(r["bytes"] for r in self.results) > KEEP_BYTES):
                old = self.results.pop(0)
                self.strip.takeItem(0)
                if run and old["run"] == run:                    # steps of the run that is just shown
                    self.left_out += 1
            self._now(len(self.results) - 1)

        def _now(self, index):
            self.index = index
            result = self.results[index]
            self.strip.setCurrentRow(index)
            self.strip.scrollToItem(self.strip.item(index))
            label = result["item"]["label"] or result["title"] or ""
            if hasattr(self.pane, "file_name"):
                stem = os.path.splitext(os.path.basename(label))[0]
                self.pane.file_name = "".join(c if c not in '<>:"/\\|?*' else "_" for c in stem)[:80].strip(" .") + ".png"
            self.what = result["title"] or label
            if result["title"] and label and label != result["title"]:
                self.what = "%s - %s" % (result["title"], label)
            self.name_it(self.name)

        def name_it(self, name):
            """The title begins with what the person can say to the agent: the client, the number and the name."""
            self.name = name
            self.setWindowTitle(self.called().replace("[*]", "[*][*]"))   # "[*]" alone is a sign of its own for Qt
            words = "[%s] W%d: %s" % (self.conversation.name, self.number, name if len(name) <= 24 else name[:23] + "…")
            self.badge.setText('<span style="color:%s">&#9679;</span> %s' % (self.conversation.color, html.escape(words)))

        def words(self):
            """What the title says after the number: "before - scene.png"."""
            return window_words({"name": self.name, "shows": self.what})

        def called(self):
            return "[%s] W%d: %s" % (self.conversation.name, self.number, self.words())

        def turn_to(self, index):
            """Back and forth through the last results; zoom and position stay."""
            if not 0 <= index < len(self.results):
                return
            result = self.results[index]
            self.use_pane(result["item"]["kind"])
            self.pane.set_content(result["item"], result["serial"], keep=True)
            self._now(index)

        # -- person --------------------------------------------------------------------- #
        def seen(self):
            """Number, name and the picture that is in the window now, for an answer about it (the person may have gone back)."""
            text = "W%d: %s" % (self.number, self.words())
            return text if self.index == len(self.results) - 1 else "%s, result %d of %d" % (text, self.index + 1, len(self.results))

        def say(self, text):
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
            for action in self.pane.menu_actions():
                menu.addSeparator() if action is None else menu.addAction(action)
            menu.addSeparator()
            menu.addAction(tr("Rename"), self.rename_dialog)
            menu.addAction(tr("Rename the conversation"), lambda: self.rename_dialog(True))
            menu.addAction(tr("Close"), self.close)
            if len(self.conversation.windows) > 1:
                menu.addAction(tr("Close all windows"), lambda: [w.close() for w in list(self.conversation.windows.values())])
            self.menu = menu
            menu.popup(self.pane.mapToGlobal(position))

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
                    service.rename_client(self.conversation, text) if client else self.conversation.rename(self, text)
                except ValueError as exc:
                    self.say(str(exc))
            dialog.textValueSelected.connect(take)
            self.dialog = dialog
            dialog.open()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.strip.setVisible(self.height() >= 330)

        def closeEvent(self, event):
            event.accept()
            if self.conversation.clicked is self:
                self.conversation.clicked = None
            if self.conversation.windows.pop(self.number, None) is not None:
                if not self.by_call:
                    self.conversation.closed.append("W%d: %s" % (self.number, self.name))
                if self.pane is not None:
                    self.pane.release()
                self.results.clear()

        # -- facts ---------------------------------------------------------------------- #
        def size_seen(self):
            """Width and height of what it shows, for a window in which that is seen large."""
            return self.pane.describe().get("size")

        def moved(self):
            """Has the person moved or resized the window since the last call that placed it? (*asked* is ``None`` while it settles.)"""
            if self.asked is None or self.isMinimized():
                return False
            return any(abs(a - b) > 2 for a, b in zip(desktop.rect(self), self.asked))

        def facts(self, screens):
            rect = desktop.rect(self) if self.asked or not self.aim else self.aim
            screen = places.screen_of(rect, screens)
            facts = {"window": "W%d" % self.number, "name": self.name}
            if self.results:
                result = self.results[self.index]
                facts["shows"] = result["item"]["label"] or result["title"]
                if result["title"] and result["title"] != facts["shows"]:
                    facts["title"] = result["title"]
                if len(self.results) > 1:
                    facts["result"] = "%d of %d" % (self.index + 1, len(self.results))
                if result["item"]["meta"].get("source"):
                    facts["source"] = result["item"]["meta"]["source"]
                facts.update(("picture" if k == "size" else k, v) for k, v in self.pane.describe().items())
                facts.update(self.pane.view())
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
            self.count, self.clicked, self.keepers = 0, None, Keepers()   # a number is not used again in the same conversation
            self.name, self.color, self.known = name, color, known        # known: the client has told its name, or somebody has given it
            sign = app.windowIcon().pixmap(64, 64)
            if not sign.isNull():
                pen = QtGui.QPainter(sign)
                pen.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                pen.setPen(QtGui.QPen(QtGui.QColor("white"), 3))
                pen.setBrush(QtGui.QColor(color))
                side = sign.width() / sign.devicePixelRatio()
                pen.drawEllipse(QtCore.QRectF(side * 0.56, side * 0.56, side * 0.4, side * 0.4))
                pen.end()
            self.icon = QtGui.QIcon(sign)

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

        def rename(self, window, name):
            name = good_name(name)
            other = self.named(name)
            if other is not None and other is not window:
                raise ValueError("the name %s belongs to W%d already" % (name, other.number))
            window.name_it(name)

        def titles(self, windows=None):
            return ", ".join("W%d: %s" % (w.number, w.name) for w in (self.windows.values() if windows is None else windows)) or "none"

    class Service(QtCore.QObject):
        def __init__(self):
            super().__init__()
            self.conversations, self.waiting = {}, []
            self.serial, self.used, self.warm = 0, False, False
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
            for signal in (app.screenAdded, app.screenRemoved):  # Windows moves the windows of a screen that is gone: look afterwards
                signal.connect(lambda _screen: QtCore.QTimer.singleShot(1500, self.screens_changed))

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
                    try:
                        result = self.handle(header, body, socket)
                    except (ValueError, OSError, MemoryError) as exc:
                        result = {"error": str(exc) or type(exc).__name__}
                    except Exception as exc:                     # noqa: BLE001 - one bad call must not end the windows of others
                        result = {"error": "%s: %s" % (type(exc).__name__, exc)}
                    if result is not None:
                        self.reply(socket, result)

        def refuse(self, socket, state, reason):
            state.update(refused=True, parts=[], size=0)
            self.reply(socket, {"error": reason})

        def reply(self, socket, result):
            if socket.state() == QtNetwork.QLocalSocket.LocalSocketState.ConnectedState:
                body = result.pop("body", b"")
                socket.write(json.dumps(result, ensure_ascii=False).encode("utf-8") + b"\n")
                if body:
                    socket.write(body)
                socket.flush()

        def handle(self, header, body, socket):
            self.quit_timer.start(20000)                         # look() decides
            conversation = self.conversation(header)
            action, self.used = header.get("do"), True
            if action == "show":
                return self.show(conversation, header, body, socket)
            if action == "windows":
                return self.change(conversation, header)
            if action == "data":
                window = self.pick(conversation, header.get("window"), single=True)[0]
                array = window.pane.data()[0]
                meta = window.results[window.index]["item"]["meta"]
                return {"dtype": array.dtype.str, "shape": list(array.shape), "bytes": array.nbytes, "bool": bool(meta.get("bool")),
                        "window": "W%d" % window.number, "name": window.name, "shows": window.what, "source": meta.get("source"),
                        "labels": bool(meta.get("labels")), "body": array.tobytes()}
            if action == "ready":
                conversation.keepers.add(header)
                QtCore.QTimer.singleShot(0, self.warm_up)
                return {"ok": True}
            if action == "bye":
                self.bye(header["server"])
                return {"ok": True}
            if action == "grab" and offscreen:
                return self.grab(conversation, header)
            raise ValueError("unknown request %r" % (action,))

        # -- conversations -------------------------------------------------------------- #
        def conversation(self, header):
            """The conversation of the caller. A new one gets a name and a colour that no other one has."""
            key, told = header["owner"]["key"], (header.get("server") or {}).get("client")
            name = told or header["owner"].get("client") or "Python"
            one = self.conversations.get(key)
            if one is None:
                used = [c.color for c in self.conversations.values()]
                color = next((c for c in COLORS if c not in used), COLORS[len(used) % len(COLORS)])
                one = self.conversations[key] = Conversation(key, self.free_client(name), color, bool(told))
            elif told and not one.known:                         # so far only the name of the program was known
                one.call_it(self.free_client(name, one))
            return one

        def clients(self, but=None):
            return {plain(c.name) for c in self.conversations.values() if c is not but} | RESERVED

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
            if not name or conversation.named(name) is not None:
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
            import numpy as np
            one, arrays, at = header["item"], [], 0
            for spec in one["arrays"]:
                kind = np.dtype(spec["dtype"])
                if kind.kind not in "biuf":
                    raise ValueError("numbers of the type %s are not accepted" % spec["dtype"])
                count = 1
                for side in spec["shape"]:
                    count *= int(side)
                if count <= 0 or at + count * kind.itemsize > len(body):
                    raise ValueError("the picture does not have the announced size")
                arrays.append(np.frombuffer(body, kind, count, at).reshape(spec["shape"]))
                at += count * kind.itemsize
            return {"kind": one["kind"], "label": str(one.get("label") or "")[:200], "meta": one.get("meta") or {}, "arrays": arrays}

        def show(self, conversation, header, body, socket):
            name = self.own(conversation, header.get("window") or "main")
            window = conversation.named(name)
            if window is None:
                if window_number(name) is not None:
                    raise ValueError("there is no window %s; open are: %s" % (name, conversation.titles()))
                name = good_name(name)
            place = places.parse(header.get("place"))
            screens = desktop.screens()
            if header.get("screen") is not None:
                places.screen_by_number(screens, header["screen"])
            item = self.item(header, body)
            fresh = window is None
            if fresh:
                conversation.count += 1
                window = Window(conversation, name, conversation.count)
            self.serial += 1
            job = {"socket": socket, "window": window, "start": time.monotonic(), "serial": self.serial, "fresh": fresh}
            job["changed"] = [window] if fresh or any(header.get(k) is not None for k in ("place", "screen", "zoom", "at", "area")) else []
            try:
                window.add(item, self.serial, str(header.get("title") or "")[:200], header.get("run"))
                for thing in (window, conversation):
                    thing.keepers.add(header)
                front = fresh                                    # a new picture in an open window changes neither its place nor its order
                if fresh:
                    conversation.windows[window.number] = window
                    job["changed"] += self.open(window, place, header, screens)
                elif (place, header.get("screen")) not in (window.wish, (None, None)):
                    job["changed"] += self.place(window, place, header, screens)
                    front = True
                if window.isMinimized():
                    desktop.restore(window)
                    front = True
                if desktop.here(window) or front:
                    desktop.front(window)
            except Exception:
                if fresh:
                    conversation.windows.pop(window.number, None)
                    window.by_call = True
                    window.close()
                raise
            try:
                if any(header.get(k) is not None for k in ("zoom", "at", "area")):
                    window.pane.set_view(header.get("zoom"), header.get("at"), header.get("area"))
            except ValueError as exc:
                job["remark"] = str(exc)
            self.waiting.append(job)
            window.pane.update()
            QtCore.QTimer.singleShot(0, self.answer_waiting)
            for pause in (100, 400):
                QtCore.QTimer.singleShot(pause, lambda: job in self.waiting and desktop.redraw(window))
            return None                                          # answered when the picture has been drawn (look() asks again every second)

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
                if "error" not in answer:
                    answer.update(window="W%d" % window.number, name=window.name, new_window=job["fresh"])
                    if job.get("remark"):
                        answer["remark"] = job["remark"]
                    if window.left_out:
                        answer["left_out"] = window.left_out
                    answer.update(self.short(window.conversation, job["changed"]))
                self.reply(job["socket"], answer)

        def room(self, header, screens, windows, content=None):
            """The *screens*, with what the terminal of the caller leaves free; the side of it where *windows* stand comes first."""
            terminal = desktop.terminal(header["owner"].get("inside") or ())
            if terminal is None:
                return screens
            return places.with_terminal(screens, terminal, content, [desktop.rect(w) for w in windows])

        def taken(self, window):
            """The other windows on the screens, with their rectangles."""
            return [(w, desktop.rect(w)) for c in self.conversations.values() for w in c.windows.values()
                    if w is not window and w.isVisible() and not w.isMinimized()]

        def open(self, window, place, header, screens):
            """Give a new window its place, then make it visible without taking the keyboard. Returns the windows that made room for it."""
            taken = self.taken(window)
            screens = self.room(header, screens, [w for w, _ in taken if w.conversation is window.conversation], window.size_seen())
            return self.settle(window, place, header, screens, taken)

        def place(self, window, place, header, screens):
            """Give an open window another place, or only another screen. Returns the windows that made room for it."""
            if window.isMinimized():
                desktop.restore(window)
            if place is None and window.word:
                place = "word", window.word                      # the same place on another screen
            return self.settle(window, place, header, self.room(header, screens, [window], window.size_seen()), self.taken(window))

        def settle(self, window, place, header, screens, taken):
            own = [(w, rect) for w, rect in taken if w.conversation is window.conversation]
            number, others = header.get("screen"), []
            if place is not None:
                rect = places.resolve(place, screens, number, desktop.rect(window) if window.isVisible() else None)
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
            if not window.isVisible():
                desktop.move(window, rect)
                window.show()
            self.put(window, rect)                               # now with the real frame
            window.wish = places.parse(header.get("place")), number
            window.word = place[1] if place is not None and place[0] == "word" else None
            window.fixed = place is not None and place[0] == "pixels"
            return others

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
            mine = sorted((w for w, rect in own if not w.fixed and not w.moved() and places.mostly(rect, area)),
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
                window = conversation.named(name)
                if window is not None:
                    return [window]
                if window_number(name) is not None:
                    raise ValueError("there is no window %s; open are: %s" % (name, conversation.titles()))
                part = [w for w in windows.values() if plain(name) in plain(w.called())]
                if len(part) == 1:
                    return part
                if part:
                    raise ValueError("%d windows fit %r: %s; say the number" % (len(part), name, conversation.titles(part)))
                screens = desktop.screens()
                word = places.SAME.get(plain(name), plain(name))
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
            view = {k: header.get(k) for k in ("zoom", "at", "area")}
            place = places.parse(header.get("place"))
            if not action:
                action = ("place" if place is not None or name and header.get("screen") is not None
                          else "zoom" if any(v is not None for v in view.values()) else "list")
            if action == "rename" and isinstance(name, str) and plain(name) in CLIENT_WORDS:
                self.rename_client(conversation, header.get("name") or "")
                conversation.keepers.add(header)
                return {"done": "this conversation is now called %s" % conversation.name, **self.short(conversation)}
            if action == "list" or not conversation.windows:
                if action not in ("list", "close"):
                    raise ValueError("no window is open")
                if action == "close":
                    return {"done": "no window was open", **self.short(conversation)}
                return self.long(conversation, name, header.get("everyone"))
            screens = desktop.screens()
            if action == "close":
                chosen = self.pick(conversation, name, single=True)
                for window in chosen:
                    window.by_call = True
                    window.close()
                return {"done": "closed %s" % conversation.titles(chosen), **self.short(conversation)}
            if action == "tile":
                chosen = [w for n in (name if isinstance(name, list) else [name or "all"]) for w in self.pick(conversation, n)]
                screens = self.room(header, screens, chosen)
                base = (places.screen_by_number(screens, header["screen"]) if header.get("screen") is not None
                        else places.screen_of(desktop.rect(chosen[0]), screens))
                for window, rect in zip(chosen, places.tiles(len(chosen), base)):
                    if window.isMinimized():
                        desktop.restore(window)
                    self.put(window, rect)
                    desktop.front(window)
                    window.wish = ("pixels", rect), None
                    window.word, window.fixed = places.word_for(rect, screens), False
                return {"done": "%d windows side by side" % len(chosen), **self.short(conversation, chosen)}
            chosen = self.pick(conversation, name, single=True)
            done = []
            if action == "rename":
                if len(chosen) != 1:
                    raise ValueError("one name for one window")
                conversation.rename(chosen[0], header.get("name") or "")
                return {"done": "W%d is now called %s" % (chosen[0].number, chosen[0].name), **self.short(conversation)}
            if action == "front":
                for window in chosen:
                    if window.isMinimized():
                        desktop.restore(window)
                    desktop.here(window)
                    desktop.front(window)
                done.append("brought %s to the front" % conversation.titles(chosen))
            elif place is not None or action == "place" and header.get("screen") is not None:
                if len(chosen) > 1:
                    raise ValueError("one place for one window; to arrange all of them use tile")
                chosen += self.place(chosen[0], place, header, screens)
                desktop.front(chosen[0])
                done.append("placed %s" % conversation.titles(chosen[:1]))
            elif action == "place":
                raise ValueError("where? %s" % places.HELP)
            if any(v is not None for v in view.values()):
                for window in chosen:
                    window.pane.set_view(**view)
                done.append("changed the zoom of %s" % conversation.titles(chosen))
            elif action == "zoom":
                raise ValueError('zoom is "fit", "1:1" or a factor such as 4; at is x, y; area is x, y, width, height in pixels of the picture')
            if action == "copy":
                note = chosen[0].pane.copy(header.get("what"))
                chosen[0].say(note)
                value = note.partition(": ")[2]
                done.append("copied %s%s to the clipboard" % (value and value + " of ", chosen[0].seen()))
            if action == "save":
                chosen[0].pane.save(header["path"])
                done.append("saved %s (%s)" % (header["path"], chosen[0].seen()))
            if action not in ("place", "front", "zoom", "copy", "save"):
                raise ValueError("unknown action %r: use %s" % (action, ", ".join(fullseye_view.ACTIONS)))
            app.processEvents()
            return {"done": "; ".join(done), **self.short(conversation, chosen if action in ("place", "zoom") else ())}

        def news(self, conversation, result):
            if conversation.closed:
                result["closed_by_person"], conversation.closed = conversation.closed, []
            return result

        def short(self, conversation, changed=()):
            """The windows that are open now, for the end of every answer; *changed*: those whose place or zoom this call has set."""
            screens = desktop.screens()
            keep = ("window", "name", "title", "shows", "place", "word", "screen", "zoom", "mode", "area", "minimized", "moved_by_person",
                    "clicked_last", "marked")
            facts = [{**{k: v for k, v in w.facts(screens).items() if k in keep}, **({"changed": True} if w in changed else {})}
                     for w in conversation.windows.values()]
            if len(screens) == 1:
                for one in facts:
                    one.pop("screen", None)
            itself = {"placed_by_system": True} if changed and app.platformName().startswith("wayland") else {}
            return self.news(conversation, {"windows": facts, "client": conversation.name, **itself})

        def long(self, conversation, name=None, everyone=False):
            """The list. *everyone*: a section for each conversation that has windows; the others can only be looked at."""
            screens = desktop.screens()
            chosen = self.pick(conversation, name) if name else conversation.windows.values()
            answer = {"client": conversation.name, "windows": [w.facts(screens) for w in chosen],
                      "screens": [{k: v for k, v in s.items() if k != "handle"} for s in screens]}
            if everyone:
                answer["clients"] = [{"client": c.name, "windows": [w.facts(screens) for w in c.windows.values()]}
                                     for c in self.conversations.values() if c.windows]
            return self.news(conversation, answer)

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
            window.grab(part).toImage().save(space, "PNG")
            return {"png": bytes(space.data().toBase64()).decode("ascii"), "facts": window.facts(desktop.screens()),
                    "strip": [window.strip.item(i).toolTip() for i in range(window.strip.count())]}

        def warm_up(self):
            """Lay out and draw one window that nobody ever sees: what Qt loads for the first window (fonts, icons, styles) is then
            there when the first picture comes."""
            if self.warm or any(c.windows for c in self.conversations.values()):
                return
            self.warm = True
            import numpy as np
            from PIL import PngImagePlugin  # noqa: F401 - for save and copy
            window = Window(Conversation("", "Fullseye", COLORS[0]), "main", 0)
            try:
                window.add({"kind": "picture", "label": "step 1: Aa あ漢字 한 हि", "arrays": [np.zeros((48, 64), np.uint8)],
                            "meta": {"type": "uint8", "low": 0, "high": 255, "note": "あ"}}, 0, "", None)
                window.resize(640, 640)
                window.winId()
                window.grab()
            finally:
                window.by_call = True
                if window.pane is not None:
                    window.pane.release()
                window.deleteLater()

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
                        window.by_call = True
                        window.close()
                if not conversation.windows and not conversation.keepers.left(known=True):
                    del self.conversations[key]
            if self.conversations:
                self.quit_timer.stop()
            elif self.used and self.quit_timer.remainingTime() not in range(STAY_SECONDS * 1000 + 1):
                self.quit_timer.start(STAY_SECONDS * 1000)

        def eventFilter(self, thing, event):
            if event.type() in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.Wheel):
                window = thing.window() if isinstance(thing, QtWidgets.QWidget) else None
                if isinstance(window, Window):
                    window.keepers.used = time.monotonic()
                    window.conversation.clicked = window
            return False

        def leave(self):
            if not any(c.windows for c in self.conversations.values()):
                self.server.close()
                app.quit()

    del icon
    service = Service()

    def trouble(kind, value, where):
        """An error while drawing has no caller: keep it for the answer to the one who waits for the picture."""
        text = str(value).rsplit("Error calling Python override of ", 1)[-1].partition("(): ")     # Qt repeats this for every level
        text = " ".join((text[2] or text[0]).split())[:200]
        service.trouble = time.monotonic(), "%s: %s" % (kind.__name__, text) if text else kind.__name__
        sys.__excepthook__(kind, value, where)
    sys.excepthook = trouble
    app.installEventFilter(service)
    code = app.exec()
    release(lock)
    return code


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
    fh = open(endpoint + ".lock", "a")                            # noqa: SIM115 - held as long as the process lives
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.path.exists(fh.name) and os.path.samestat(os.fstat(fh.fileno()), os.stat(fh.name)):
                return fh
            fh.close()                                           # the viewer before has just removed this file: take the new one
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


def main():
    try:
        return serve(sys.argv[1])
    except Exception:                                            # noqa: BLE001 - the reason goes where the caller can read it
        import traceback
        text = traceback.format_exc()
        if sys.stderr is not None:
            sys.stderr.write(text)
        return 4


if __name__ == "__main__":
    sys.exit(main())
