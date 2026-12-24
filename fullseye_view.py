# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Show a picture to the person at the screen: ``fullseye.show``, ``fullseye.windows``, ``fullseye show FILE``.

The windows belong to a small process of their own (``fullseye_view_service``), so a script, a command or a tool
call returns at once and the picture stays. Without a word about windows there is one, "main": the next result
replaces the picture in it. More windows have names. All windows close by themselves when the conversation (the AI
client or the terminal from which the calls came) is over.

This module is light on purpose (standard library; NumPy and Pillow only when a picture is sent; never Qt), so that
``fullseye show out.png`` answers quickly.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import unicodedata

PROTOCOL = 1
#: kind of content -> (module with ``pack(value, **options)``, module with ``pane_class(QtWidgets, QtGui, QtCore)``).
KINDS = {"picture": ("fullseye_view_source", "fullseye_view_widget")}
ACTIONS = ("list", "place", "front", "tile", "zoom", "copy", "save", "rename", "close")
START_SECONDS = 60.0                                             # a busy PC that starts it for the first time
ANSWER_SECONDS = 45.0                                            # longer than a first window may take (FIRST_SECONDS of the service)
MESSAGE_BYTES = 1 << 30                                          # the largest picture that goes to a window
_ROOT = os.path.dirname(os.path.abspath(__file__))


class ViewError(RuntimeError):
    """The viewer process cannot be reached or did not answer."""


class Answer(dict):
    """What the viewer said: facts as a dict, ``str(answer)`` as one or two sentences, true when it worked."""

    def __bool__(self):
        return bool(self.get("shown", "error" not in self))

    def __str__(self):
        return sentence(self)

    __repr__ = __str__


# --------------------------------------------------------------------------- #
# how a window is called: W2, or its name. No bare number where a person reads: "W2:" is a window, "step 2:" a step.
# --------------------------------------------------------------------------- #
_WINDOW = r"(?:window|win|fenster|w|no\.?|nr\.?|窓|ウィンドウ|ウインドウ|窗口|窗|視窗|창|विंडो)"
_NUMBER = re.compile(_WINDOW + r"?[\s:#-]*(\d{1,6})\s*(?:番|号窗口|号|번)?\s*[:=]?$")
_TITLE = re.compile(_WINDOW + r"[\s:#-]*(\d{1,6})\s*[:=].")           # copied from the screen or the list: "W1: before - scene.png"
_STEP = re.compile(r"(?:step|schritt|ステップ|手順|段|步骤|步驟|단계|चरण)\s*\d")


def plain(text):
    """Upper and lower case, full and half width and blanks at the ends make no difference."""
    return unicodedata.normalize("NFKC", str(text)).strip().casefold()


def window_number(text):
    """The number in W2, W2:, #2, 2, "window 2", "窓2" or "W2: before - scene.png"; ``None`` when *text* is not called like a window."""
    if isinstance(text, bool) or text is None:
        return None
    if isinstance(text, int):
        return text
    found = _NUMBER.match(plain(text)) or _TITLE.match(plain(text))
    return int(found.group(1)) if found else None


def good_name(name):
    """A name for a window, checked: it must not look like a number, or it would stand for two windows. A colon at its end is dropped."""
    text = " ".join(str(name).split())
    if window_number(text) is not None:
        raise ValueError("%s cannot be a name: it looks like the number of a window (W1, W2, ...); give a word such as before" % text)
    text = text.rstrip(":： ")
    if not text:
        raise ValueError("a window needs a name, for example before")
    if _STEP.match(plain(text)):
        raise ValueError("%s cannot be the name of a window: it looks like a step of the processing; give a word such as before" % text)
    if plain(text) in ("all", "*", "every", "everything", *CLIENT_WORDS):
        raise ValueError("%s cannot be the name of a window: it stands for %s" % (
            text, "the conversation" if plain(text) in CLIENT_WORDS else "every window"))
    if re.search(r"\sw\d+$", plain(text)):
        raise ValueError("%s cannot be a name: it ends like the number of a window" % text)
    if len(text) > 40:
        raise ValueError("the name of a window has at most 40 characters; use title for a longer text")
    return text


#: What stands for the conversation itself where a window is asked for: ``windows("rename", "client", name="inspection A")``.
CLIENT_WORDS = ("client", "conversation", "chat", "session", "会話", "クライアント")


#: Names that a conversation cannot have: they are sections of the list of windows, or special for programs that read ini files.
RESERVED = frozenset(("screens", "default", "fullseye"))


def good_client(name):
    """A name for a conversation (it stands in front of the number: "[Qwen] W1"), checked."""
    text = " ".join(re.sub(r"[\[\]]", " ", str(name)).split()).rstrip(":： ")
    text = re.sub(r"\s+(\d+)$", r"\1", text)                    # "inspection 2" would look like the number of the window
    if not text or not any(c.isalpha() for c in text):
        raise ValueError("a conversation needs a name with letters, for example inspection A")
    if plain(text) in RESERVED:
        raise ValueError("%s cannot be the name of a conversation: the list of the windows uses this word itself" % text)
    if re.search(r"(?:^|\s)[w#]\d+$", plain(text)):
        raise ValueError("%s cannot be the name of a conversation: it ends like the number of a window" % text)
    if len(text) > 24:
        raise ValueError("the name of a conversation has at most 24 characters")
    return text


def window_word(text):
    """*text* as it may be sent for a window: a number, "Qwen W1", a name, or copied from a title ("[Qwen] W1: before - scene.png",
    "before - scene.png"). ``ValueError`` when it can be none of them."""
    if window_number(text) is not None or re.search(r"\s[w#]?\d+\s*(?:[:=].*)?$|^\[.*\]| - ", plain(text)):
        return str(text)                                         # the viewer knows the windows
    return good_name(text)


_program = None


def this_program(name):
    """For a program with a user interface of its own, called once at its start: ``this_program("Studio")``.

    What this process shows is then a conversation of its own: its windows are called ``[Studio] W1`` and close when the program ends,
    whoever has started it.
    """
    global _program
    from fullseye_view_owner import myself
    me = dict(myself(), client=good_client(name))
    _program = {"key": "%s-%s" % (me["pid"], me["start"]), "name": me["name"], "client": me["client"], "watch": [me]}


def _owner():
    """Whose call this is: the program itself when it has given its name, else the AI client or terminal it was started from.
    With ``inside`` the viewer finds the window in which the person types; a program with a user interface of its own has none."""
    from fullseye_view_owner import chain, inside, owner
    if _program:
        return _program
    entries = chain()
    return dict(owner(entries), inside=inside(entries))


def source_window(value):
    """``"before"`` for ``"window:before"`` (a window as the source of a picture); ``None`` for everything else."""
    if isinstance(value, str) and plain(value[:8]).startswith("window:"):
        return value[7:].strip() or "main"
    return None


# --------------------------------------------------------------------------- #
# is there a screen?
# --------------------------------------------------------------------------- #
def why_not():
    """Why no window can open here, as a half sentence; ``""`` when one can."""
    env = os.environ
    if env.get("FULLSEYE_SHOW", "").strip().lower() in ("0", "off", "no", "false", "never"):
        return "windows are switched off (FULLSEYE_SHOW=%s)" % env["FULLSEYE_SHOW"]
    offscreen = env.get("QT_QPA_PLATFORM", "").split(":")[0].strip().lower() in ("offscreen", "minimal", "minimalegl")
    if offscreen and env.get("FULLSEYE_VIEW_OFFSCREEN") == "1":   # the tests of the viewer itself
        return _no_qt()
    if env.get("PYTEST_CURRENT_TEST"):
        return "a test is running"
    if env.get("CI", "").strip().lower() not in ("", "0", "false", "no"):
        return "this is an automatic run (CI=%s)" % env["CI"]
    if offscreen:
        return "QT_QPA_PLATFORM=%s says that there is no screen" % env["QT_QPA_PLATFORM"]
    if os.name == "nt":
        if not _visible_station():
            return "this process has no desktop (a service, a scheduled task or a remote shell)"
    elif sys.platform == "darwin":
        if env.get("SSH_CONNECTION") and not env.get("DISPLAY"):
            return "this is a remote shell without a screen"
    elif not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
        return "there is no screen (neither DISPLAY nor WAYLAND_DISPLAY is set)"
    return _no_qt()


def _no_qt():
    from importlib.util import find_spec
    try:
        if find_spec("PySide6") is not None and find_spec("PySide6.QtWidgets") is not None:
            return ""
    except (ImportError, ValueError):
        pass
    return "the package PySide6-Essentials is missing or broken (pip install --force-reinstall PySide6-Essentials)"


def _visible_station():
    import ctypes
    from ctypes import wintypes as w
    try:
        user = ctypes.WinDLL("user32")
        user.GetProcessWindowStation.restype = w.HANDLE

        class Flags(ctypes.Structure):
            _fields_ = [("inherit", w.BOOL), ("reserved", w.BOOL), ("flags", w.DWORD)]
        flags = Flags()
        user.GetUserObjectInformationW.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD))
        good = user.GetUserObjectInformationW(user.GetProcessWindowStation(), 1, ctypes.byref(flags), ctypes.sizeof(flags), None)
        return not good or bool(flags.flags & 1)
    except (OSError, AttributeError):
        return True


# --------------------------------------------------------------------------- #
# the way to the viewer process
# --------------------------------------------------------------------------- #
def endpoint():
    """Name of the pipe (Windows) or path of the socket: one per person, desktop and protocol."""
    import getpass
    import hashlib
    import tempfile
    try:
        person = getpass.getuser()
    except (OSError, KeyError, ImportError):
        person = str(getattr(os, "getuid", lambda: "")())
    parts = [str(PROTOCOL), person, os.path.normcase(tempfile.gettempdir()), str(os.environ.get("FULLSEYE_VIEW_OFFSCREEN") == "1")]
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as w
        session = w.DWORD(0)
        ctypes.WinDLL("kernel32").ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
        user = ctypes.WinDLL("user32")
        user.GetThreadDesktop.restype = w.HANDLE
        user.GetUserObjectInformationW.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD))
        name = ctypes.create_unicode_buffer(256)
        user.GetUserObjectInformationW(user.GetThreadDesktop(ctypes.WinDLL("kernel32").GetCurrentThreadId()), 2, name, 512, None)
        parts += [str(session.value), name.value]
    else:
        parts += [os.environ.get("DISPLAY", ""), os.environ.get("WAYLAND_DISPLAY", "")]
    short = "fullseye-view-" + hashlib.sha256("\n".join(parts).encode("utf-8", "replace")).hexdigest()[:20]
    return short if os.name == "nt" else os.path.join(tempfile.gettempdir(), short)


class _Pipe:
    """A named pipe of Windows with time limits (without them a stuck viewer would hold the caller for ever)."""

    def __init__(self, name):
        import _winapi
        self.api = _winapi
        path = "\\\\.\\pipe\\" + name
        end = time.monotonic() + 5
        while True:
            try:                                                 # 0x40110000: overlapped, the other side may not act in our name
                self.handle = _winapi.CreateFile(path, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL,
                                                 _winapi.OPEN_EXISTING, 0x40110000, _winapi.NULL)
                return
            except OSError as exc:
                if getattr(exc, "winerror", 0) != 231 or time.monotonic() > end:   # 231: all instances are busy
                    raise
            try:
                _winapi.WaitNamedPipe(path, 200)
            except OSError:
                time.sleep(0.02)

    def _finish(self, operation, error, seconds):
        if error == 997:                                         # pending
            if self.api.WaitForMultipleObjects([operation.event], False, int(seconds * 1000)) != 0:
                operation.cancel()
                try:
                    operation.GetOverlappedResult(True)
                except OSError:
                    pass
                raise TimeoutError("the viewer does not answer")
        count, _error = operation.GetOverlappedResult(True)
        return count

    def send(self, data, seconds):
        view = memoryview(data).cast("B")
        at = 0
        while at < len(view):
            operation, error = self.api.WriteFile(self.handle, view[at:at + (1 << 20)], overlapped=True)
            at += self._finish(operation, error, seconds)

    def receive(self, seconds):
        operation, error = self.api.ReadFile(self.handle, 1 << 16, overlapped=True)
        count = self._finish(operation, error, seconds)
        return bytes(operation.getbuffer()[:count])

    def server(self):
        import ctypes
        number = ctypes.c_ulong(0)
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetNamedPipeServerProcessId.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
        return number.value if kernel.GetNamedPipeServerProcessId(self.handle, ctypes.byref(number)) else 0

    def close(self):
        self.api.CloseHandle(self.handle)


class _Socket:
    """The same over a socket file (Linux, macOS)."""

    def __init__(self, path):
        import socket
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.socket.settimeout(5)
            self.socket.connect(path)
            if os.stat(path).st_uid != os.getuid():
                raise PermissionError("the socket %s belongs to somebody else" % path)
        except OSError:
            self.socket.close()
            raise

    def send(self, data, seconds):
        self.socket.settimeout(seconds)
        view = memoryview(data).cast("B")
        for at in range(0, len(view), 1 << 20):
            self.socket.sendall(view[at:at + (1 << 20)])

    def receive(self, seconds):
        self.socket.settimeout(seconds)
        return self.socket.recv(1 << 16)

    def server(self):
        import socket
        import struct
        try:
            return struct.unpack("3i", self.socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
        except (OSError, AttributeError):
            return 0

    def close(self):
        self.socket.close()


def _python():
    """The interpreter for the viewer process, without a console window where possible."""
    program = sys.executable or ""
    if not os.path.basename(program).lower().startswith(("python", "pypy")):
        for folder, name in ((os.path.join(sys.prefix, "Scripts"), "python.exe"), (sys.prefix, "python.exe"),
                             (os.path.join(sys.prefix, "bin"), "python3")):
            if os.path.isfile(os.path.join(folder, name)):
                program = os.path.join(folder, name)
                break
        else:
            raise ViewError("no Python interpreter was found beside %s" % (sys.executable or "this program"))
    if os.name == "nt":
        quiet = os.path.join(os.path.dirname(program), os.path.basename(program).lower().replace("python", "pythonw", 1))
        if os.path.isfile(quiet):
            return quiet
    return program


def _environment():
    """The variables for the viewer process: those of other Qt programs would lead it to foreign plugins."""
    from fullseye_view_service import KEEP_ENVIRONMENT
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QT_", "QML")) or k in KEEP_ENVIRONMENT}
    env["PYTHONPATH"] = os.pathsep.join([_ROOT] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p and p != _ROOT])
    env.pop("PYTHONSTARTUP", None)
    env.pop("PYTHONINSPECT", None)
    env.update(dict.fromkeys(("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"), "1"))   # it computes nothing: no memory per core
    return env


def _start(name):
    """Start the viewer process: no handle, no folder and no console of the caller goes with it."""
    import subprocess
    command = [_python(), "-P", "-m", "fullseye_view_service", name]
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True,
               "env": _environment(), "cwd": os.path.expanduser("~") if os.path.isdir(os.path.expanduser("~")) else _ROOT}
    if os.name != "nt":
        return subprocess.Popen(command, start_new_session=True, **options)
    flags = 0x08000000 | 0x00000200                              # no console window, own process group
    try:
        return subprocess.Popen(command, creationflags=flags | 0x01000000, **options)      # out of the job of the caller
    except OSError:
        return subprocess.Popen(command, creationflags=flags, **options)


def _reason(name):
    """Why does the viewer process not start? Asked only after a failure."""
    import subprocess
    code = "import sys\nfrom PySide6 import QtCore, QtGui, QtNetwork, QtWidgets\nQtWidgets.QApplication(['x'])\nimport fullseye_view_widget"
    try:
        flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
        done = subprocess.run([sys.executable, "-P", "-c", code], env=_environment(), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, errors="replace", timeout=20, **flags)
    except (OSError, subprocess.SubprocessError) as exc:
        return "%s: %s" % (type(exc).__name__, exc)
    lines = [line.strip() for line in done.stderr.splitlines() if line.strip()]
    if done.returncode == 0:
        return "it was started but did not answer in %d seconds" % START_SECONDS
    return (lines[-1] if lines else "exit code %d" % done.returncode)[:300]


_starting = threading.Lock()                                     # prepare() and a first show at the same time start one process


def _connect(start):
    """An open connection; starts the viewer when *start* and it does not run. ``None`` when it does not run."""
    name = endpoint()
    opener = _Pipe if os.name == "nt" else _Socket
    try:
        return opener(name)
    except OSError:
        if not start:
            return None
    with _starting:
        return _started(name, opener)


def _started(name, opener):
    """Start the viewer and connect to it."""
    try:
        return opener(name)                                      # another thread was quicker
    except OSError:
        pass
    process, end = _start(name), time.monotonic() + START_SECONDS
    again = time.monotonic() + 6
    while time.monotonic() < end:
        time.sleep(0.03)
        try:
            return opener(name)
        except OSError:
            pass
        code = process.poll()
        if code is not None and code != 3 and time.monotonic() < again - 1:
            break                                                # it ended at once; 3 = another viewer was just closing or starting
        if code == 3 and time.monotonic() > again:
            process, again = _start(name), time.monotonic() + 6
    raise ViewError("the viewer process does not start: %s" % _reason(name))


def request(header, arrays=(), start=True):
    """Send one message and wait for the answer. ``None`` when the viewer does not run and *start* is false."""
    from fullseye_view_owner import processor_seconds

    size = sum(a.nbytes for a in arrays)
    if size > MESSAGE_BYTES:
        raise ValueError("the picture has %.1f GB, a window takes 1 GB: show a part of it, or every second pixel" % (size / 2 ** 30))
    bodies = [memoryview(a).cast("B") if a.size else b"" for a in arrays]
    header = dict(header, v=PROTOCOL, bytes=size)
    line = json.dumps(header, ensure_ascii=True).encode("ascii") + b"\n"
    for last in (False, False, True):
        connection = _connect(start)
        if connection is None:
            return None
        server = connection.server()
        worked = processor_seconds(server) if server else None
        try:
            connection.send(line, ANSWER_SECONDS)
            for body in bodies:
                connection.send(body, ANSWER_SECONDS)
            parts, need = [], None
            while need is None or sum(map(len, parts)) < need:
                part = connection.receive(ANSWER_SECONDS)
                if not part:
                    raise ConnectionError("the viewer closed the connection")
                parts.append(part)
                if need is None and b"\n" in part:
                    first, rest = b"".join(parts).split(b"\n", 1)
                    result, parts = json.loads(first), [rest]
                    need = int(result.get("bytes", 0))
            if need:
                result["body"] = b"".join(parts)
        except TimeoutError:
            now = processor_seconds(server) if server else None
            if None not in (worked, now) and now - worked > 0.02 * ANSWER_SECONDS:
                raise ViewError("the viewer is busy and has not answered yet; try again in a moment") from None
            _end_hung(server)                                    # it does nothing at all: it hangs, and the windows with it
            if last:
                raise ViewError("the viewer does not answer") from None
        except OSError as exc:                                   # it was just closing: once more with a new one
            if last:
                raise ViewError("the connection to the viewer was lost: %s" % exc) from None
            time.sleep(0.05)
        else:
            if "error" in result:
                raise ValueError(result["error"])
            return result
        finally:
            connection.close()
    return None


def _end_hung(number):
    """End a viewer process that does not answer any more, so that the next one can start."""
    from fullseye_view_owner import chain, process
    if not number or number in [e["pid"] for e in chain()]:
        return
    entry = process(number)
    if entry and entry["name"].startswith(("python", "pypy")):
        try:
            os.kill(number, 9)
        except OSError:
            return
        time.sleep(0.3)


# --------------------------------------------------------------------------- #
# show
# --------------------------------------------------------------------------- #
class Item(dict):
    """Something made ready for a window by :func:`pack`: kind, label, meta, arrays. :func:`show` takes it as it is."""


def pack(value, kind=None, **options):
    """The message for *value*: asks the kinds of content in turn. ``TypeError`` when none can show it."""
    if isinstance(value, Item):
        return value
    if kind is not None and kind not in KINDS:
        raise ValueError("unknown kind %r: use %s" % (kind, ", ".join(KINDS)))
    for name in [kind] if kind else list(KINDS):
        item = __import__(KINDS[name][0]).pack(value, **options)
        if item is not None:
            return Item(item)
    raise TypeError("there is no picture in this %s: give a file name, an array or a result that holds a picture" % type(value).__name__)


def _title_of(item, value):
    path = item["meta"].get("path")
    return os.path.basename(path) if path else ""


def show(x, title=None, *, window=None, place=None, screen=None, zoom=None, at=None, area=None, labels=False, kind=None,
         label=None, source=None, server=None, run=None):
    """Show a picture to the person: in a window that stays open while you go on.

    ``fullseye.show(img)`` shows an array, ``fullseye.show("out.png")`` a file, ``fullseye.show(result)`` the picture inside a
    result (dict, tuple, object, Pillow image, matplotlib figure). The call returns at once. The next picture replaces this one in the
    same window; the arrow keys go back to the last 20.

    Parameters
    ----------
    x : path, array or result
        8 bit, 16 bit, bool or float; grey, RGB or RGBA; float 0..1 is shown as it is, other ranges are stretched (the window says so).
    title : str, optional
        Text for the title of the window.
    window : str, optional
        Name of the window, "main" when left out. Every name is a window of its own: ``show(a, window="before", place="left")``,
        ``show(b, window="after", place="right")``. The title bar shows number and name ("W2: before"); both work here.
    place : str or four numbers, optional
        left, right, top, bottom, top-left, top-right, bottom-left, bottom-right, center, full, or x, y, width, height in pixels of
        the desktop or as fractions 0..1 of the free area. Left out: where it covers no other window.
    screen : int, optional
        Number of the screen (see ``fullseye.windows()``).
    zoom, at, area : optional
        "fit", "1:1" or a factor; the position (x, y) that comes to the middle; or the part (x, y, width, height) of the picture to show.
    labels : bool
        Whole numbers are names of objects: each gets its own colour.

    Returns
    -------
    Answer
        True when the picture is really on the screen; ``str()`` says it in a sentence, with the windows that are open now.
    """
    if isinstance(x, Answer):
        raise TypeError("this is the answer of an earlier show, not a picture")
    if window is not None:
        window = window_word(window)
    if source_window(x) is not None:
        x, facts = window_data(source_window(x))
        title, source = title or facts["shows"], source or "window:W%s" % facts["window"][1:]
    item = pack(x, kind=kind, labels=labels)
    path = item["meta"].get("path", "")
    if not title and path:
        title = os.path.basename(path)
    item["label"] = str(label or "")
    if source or path:
        item["meta"]["source"] = str(source or path)
    if zoom is not None or at is not None or area is not None:
        from fullseye_view_widget import _zoom
        if zoom is not None:
            _zoom(zoom)
    if place is not None:
        from fullseye_view_place import parse
        parse(place)
    height, width = item["arrays"][0].shape[:2] if item["kind"] == "picture" else (0, 0)
    facts = {"title": title or item["label"], "type": item["meta"].get("type"), "note": item["meta"].get("note")}
    if width:
        facts["picture"] = [width, height]
    if path:
        facts["file"] = path
    reason = why_not()
    if reason:
        return Answer(facts, shown=False, reason=reason)
    header = {"do": "show", "owner": _owner(), "window": window or "main", "title": title, "place": _plain(place),
              "screen": screen, "zoom": zoom, "at": _plain(at), "area": _plain(area), "server": server, "run": run,
              "item": {"kind": item["kind"], "label": item["label"], "meta": item["meta"],
                       "arrays": [{"dtype": a.dtype.str, "shape": list(a.shape)} for a in item["arrays"]]}}
    try:
        answer = request(header, item["arrays"])
    except ViewError as exc:
        return Answer(facts, shown=False, reason=str(exc))
    return Answer(facts, **answer)


def _plain(value):
    """Numbers of any kind (NumPy too) as plain ones for the message."""
    if value is None or isinstance(value, (str, int, float)):
        return value
    if isinstance(value, dict):
        return {k: float(v) for k, v in value.items()}
    return [float(v) for v in value]


def show_image(image, title=None, window=None, place=None):
    """画像を画面の窓に表示して人に見せ、同じ画像をそのまま返す(結果を見る・PNG を開いて見る)。 / Show a picture in a window (display, view, imshow) and hand it on unchanged.

    The person sees the picture at once; the next one replaces it in the same window, see :func:`show`. As a step of a
    pipeline it shows the picture at that point. Without a screen (server, CI, test) nothing opens: the picture is handed on and one
    line on ``stderr`` says so. Example: ``fullseye.show_image(img)``; files and results of any kind: ``fullseye.show("out.png")``.

    Parameters
    ----------
    image : ndarray
        Grey (H, W), RGB (H, W, 3) or RGBA (H, W, 4); 8 bit, 16 bit, bool or float.
    title : str, optional
        Text for the title of the window.
    window : str, optional
        Name of the window; "main" when left out.
    place : str, optional
        left, right, top, bottom, top-left, top-right, bottom-left, bottom-right, center or full.

    Returns
    -------
    ndarray
        The same picture, unchanged.
    """
    if hasattr(image, "shape") and 0 in image.shape:             # like every op: with a screen and without
        raise ValueError("show_image: the image is empty (%s)" % " x ".join(map(str, image.shape)))
    try:
        answer = show(image, title, window=window, place=place, label=title)
    except (TypeError, ValueError, OSError) as exc:
        if place is not None:
            from fullseye_view_place import parse
            parse(place)                                         # a wrong word for the place is a mistake of the caller
        answer = Answer(shown=False, reason=str(exc))
    say(answer)
    return image


def say(answer):
    """One line for the agent or the person on ``stderr`` (the result on ``stdout`` stays clean)."""
    try:
        if sys.stderr is not None:
            print("fullseye: %s" % answer, file=sys.stderr, flush=True)
    except (OSError, ValueError, UnicodeError):
        pass


def picture_rank(value):
    """2: *value* holds a picture; 1: numbers that could be one but look more like points or boxes (N x 2, N x 4); 0: no picture."""
    if isinstance(value, (str, os.PathLike, Item)):
        return 2
    from fullseye_view_source import find_picture, looks_like_picture
    found = find_picture(value)
    return 0 if found is None else 2 if looks_like_picture(found, 5) else int(looks_like_picture(found, 1))


class Steps:
    """What the person sees of a processing: only its result (*show* true) or every step (*show* "steps"), in one window.

    ``add`` takes the value after every step, ``done`` gives the answer. Asked for the result, ``add`` only remembers the last picture
    and ``done`` shows it: when the last step gives a number, the person sees what was measured. A value that cannot be shown is left
    out and named in the answer; nothing here ever stops the processing or changes a value.
    """

    PAUSE = 0.12                                                 # seconds that a step can at least be seen

    def __init__(self, show=True, title=None, window=None, place=None, screen=None, server=None, speak=False):
        word = plain(show) if isinstance(show, str) else "result" if show else ""
        if word not in ("steps", "step", "all", "result", "true", "yes", "on", "1", "last"):
            raise ValueError('show is true (the result) or "steps" (every step in the same window), not %r' % (show,))
        self.every, self.speak = word in ("steps", "step", "all"), speak
        self.options = {"title": title, "window": window, "place": place, "screen": screen, "server": server,
                        "run": "%d-%d" % (os.getpid(), time.time_ns()) if self.every else None}
        self.count, self.seen, self.missing, self.answer, self.last = 0, 0, [], None, 0.0
        self.names, self.result, self.rank = [], None, 0
        self.asked = True                                        # False: only the steps show_image are shown, not the result

    def add(self, value, label, **options):
        """*value* after the next step; *label* is the name of the op with its values ("input" for what goes in: it has no number)."""
        first = label.startswith("input")
        self.count += not first
        text = "step %d: %s" % (self.count, label) if self.every and not first else label
        self.names += [] if first else [label]
        rank = picture_rank(value)
        if not rank or rank < self.rank:                         # a number, or points after a picture
            self.missing.append("%s gives %s, no picture" % (text, _called(value)))
        elif self.every:
            self.rank = rank
            self._show(value, text, options)
        else:
            self.rank, self.missing = rank, []
            self.result = (value, " > ".join([n.split(" ")[0] for n in self.names[:-1]] + [label]), options)

    def now(self, value=None, label="", **options):
        """Show the last picture so far at once, also when only the result is wanted (the step ``show_image``).

        *value* with its *label*: the picture that this step was given, when that is another one than the last (steps that are
        no simple chain)."""
        if value is not None and not self.every and (self.result is None or self.result[0] is not value):
            self._show(value, label, options)
        elif self.result is not None:
            value, label, options = self.result
            self.result, missing = None, self.missing
            self._show(value, label, options)
            self.missing = missing + [m for m in self.missing if m not in missing]

    def _show(self, value, text, options):
        if self.answer is not None and self.answer.get("shown") is False:
            return                                               # no screen: do not try again for every step
        wait = self.last + self.PAUSE - time.monotonic()
        if self.answer is not None and wait > 0:
            time.sleep(wait)
        try:
            answer = show(value, label=text, **dict(self.options, **options))
        except TypeError:
            self.missing.append("%s gives %s, no picture" % (text, _called(value)))
            return
        except Exception as exc:                                 # noqa: BLE001 - the processing goes on without this picture
            self.missing.append("%s: %s" % (text, exc))
            return
        self.options["place"] = None                             # the place is asked for once
        gone = [*(self.answer or {}).get("closed_by_person", ()), *answer.get("closed_by_person", ())]
        if gone:                                                 # said once, with the answer for the whole processing
            answer["closed_by_person"] = gone
        self.last, self.answer = time.monotonic(), answer
        self.seen += text.startswith("step ")

    def done(self):
        """The answer for the whole processing."""
        if self.asked:
            self.now()
        if self.answer is None:
            answer = Answer(shown=False, reason="; ".join(self.missing[:3]) or "nothing was computed")
        else:
            answer = Answer(self.answer)
            if self.every:
                answer["steps"] = self.seen
            if self.missing:
                answer["steps_without_picture"] = self.missing
        if self.speak:
            say(answer)
        return answer


def _called(value):
    """The kind of *value* in plain words: "a number", "a dict", "3 values"."""
    if hasattr(value, "shape") and getattr(value, "ndim", 0):
        return "an array of %s" % "x".join(map(str, value.shape))
    if isinstance(value, (int, float)) or hasattr(value, "dtype"):
        return "a number"
    if isinstance(value, (list, tuple)):
        return "%d values" % len(value)
    return "nothing" if value is None else "a %s" % type(value).__name__


# --------------------------------------------------------------------------- #
# windows
# --------------------------------------------------------------------------- #
def window_data(window=None):
    """``(array, facts)``: the numbers that were given to a window, at full depth (not the drawn pixels)."""
    import numpy as np

    reason = why_not()
    answer = None if reason else request({"do": "data", "owner": _owner(), "window": window}, start=False)
    if answer is None:
        raise ValueError("no window is open" + (": " + reason if reason else ""))
    array = np.frombuffer(answer.pop("body", b""), np.dtype(answer["dtype"])).reshape(answer["shape"]).copy()
    return (array.astype(bool) if answer.get("bool") else array), answer


def action_word(text):
    """The action meant by *text*: "move" is place, "arrange" is tile, "remove" is close; an unknown word comes back as it is."""
    word = plain(text).replace("_", "-").replace(" ", "-")
    return {"move": "place", "resize": "place", "position": "place", "arrange": "tile", "side-by-side": "tile", "layout": "tile",
            "ls": "list", "get": "list", "info": "list", "status": "list", "clear": "close", "remove": "close", "delete": "close",
            "hide": "close", "quit": "close", "destroy": "close", "close-all": "close", "fit": "zoom", "name": "rename",
            "raise": "front", "to-front": "front", "bring-to-front": "front", "foreground": "front", "focus": "front", "activate": "front",
            "export": "save", "write": "save"}.get(word, word)


def windows(action=None, window=None, place=None, *, screen=None, zoom=None, at=None, area=None, name=None, path=None, what=None,
            everyone=False, server=None):
    """List, move, arrange, zoom, rename and close the windows that ``show`` has opened in this conversation.

    ``windows()`` lists them with place, size and zoom, and the screens. ``windows("close", "before")`` closes one,
    ``windows("close", "all")`` all; ``windows("tile")`` puts all side by side; ``windows("place", "before", "left")`` moves one,
    ``windows("place", "before", (0, 0, 800, 600))`` with numbers; ``windows("front")`` brings a covered one to the front;
    ``windows("zoom", "main", zoom=4, at=(x, y))`` zooms.
    ``windows("before")`` gives the picture that the window shows, as an array.

    Parameters
    ----------
    action : str, optional
        list, place, front, tile, zoom, copy (to the clipboard, only when the person asks for it), save, rename or close; or the
        number or name of a window: then its picture is returned.
    window : str, optional
        Number (W2), name or a part of the title of a window, a place ("left") or "all". Not needed when only one is open.
    place, screen, zoom, at, area : optional
        As in :func:`show`.
    name : str, optional
        New name for ``rename``. ``windows("rename", "client", name="inspection A")`` names the whole conversation, in front of every number.
    path : str, optional
        File for ``save``: a picture, or a name with ``.ini`` for the list of the windows.
    everyone : bool, optional
        List the windows of the other conversations, too. They can be looked at in the list, never changed.

    Returns
    -------
    Answer
        ``answer["windows"]`` lists the windows that are open now. ``str()`` of the list is an ini text with one section for the
        conversation (``W1=before - scene.png``, ``W1.place=0,0,1920,2064`` ...) and one for the screens.
    """
    if action is not None:
        asked, action = action, action_word(action)
        if action not in ACTIONS:
            if window is None and place is None:
                try:
                    return window_data(source_window(asked) or asked)[0]
                except ValueError as exc:
                    raise ValueError("%r is no action (%s) and no window: %s" % (asked, ", ".join(ACTIONS), exc)) from None
            raise ValueError("unknown action %r: use %s" % (action, ", ".join(ACTIONS)))
        if action == "rename":
            name = (good_client if isinstance(window, str) and plain(window) in CLIENT_WORDS else good_name)(name if name is not None else "")
    if place is not None:
        from fullseye_view_place import parse
        parse(place)
    if action == "save":
        if not path:
            raise ValueError('save needs a file name, for example path="result.png"')
        path = os.path.abspath(os.path.expanduser(os.fspath(path)))
        if path.lower().endswith(".ini"):
            return _save_list(path, windows("list", window, everyone=everyone, server=server))
    header = {"do": "windows", "owner": _owner(), "action": action, "window": window, "place": _plain(place), "screen": screen,
              "zoom": zoom, "at": _plain(at), "area": _plain(area), "name": name, "path": path, "what": what, "server": server,
              "everyone": bool(everyone)}
    reason = why_not()
    if reason:
        return Answer(windows=[], reason=reason)
    asks = action == "list" or all(v is None for v in (action, window, place, screen, zoom, at, area))
    try:                                                         # the list tells the size of the screens, also before the first window
        answer = request(header, start=asks)
    except ViewError as exc:
        if not asks:
            raise
        return Answer(windows=[], reason=str(exc))
    if answer is None:                                           # the viewer does not run: nothing is open
        if action not in (None, "list", "close"):
            raise ValueError("no window is open")
        return Answer(windows=[], **({"done": "no window was open"} if action == "close" else {}))
    return Answer(answer)


def _save_list(path, answer):
    """The list of the windows as a file. The mark at its beginning lets Notepad and Excel read Japanese."""
    if answer.get("reason"):
        raise ValueError("no windows: %s" % answer["reason"])
    with open(path, "w", encoding="utf-8-sig") as file:
        file.write(str(answer) + "\n")
    return Answer(done="saved the list of the windows: %s" % path, windows=answer["windows"], client=answer["client"])


def prepare(server):
    """Get the viewer ready without showing anything, so that the first picture of a conversation comes as quickly as the second.

    The MCP server calls it in the background at its first tool call. Whatever goes wrong here is told by the first :func:`show`.
    """
    if why_not():
        return
    import numpy as np
    pack(np.zeros((2, 2), np.uint8))                             # loads what a show needs in this process
    try:
        request({"do": "ready", "owner": _owner(), "server": server})
    except (ViewError, ValueError, OSError):
        pass


def bye(server):
    """The MCP server ends: its windows close at once (the viewer would notice it a second later)."""
    try:
        request({"do": "bye", "owner": {"key": "bye"}, "server": server}, start=False)
    except (ViewError, ValueError, OSError):
        pass


# --------------------------------------------------------------------------- #
# sentences
# --------------------------------------------------------------------------- #
def one_line(text):
    return " ".join(str(text).split())


def window_words(facts):
    """What the title of a window says after its number, and the value of ``W1`` in the list: ``before - scene.png``."""
    return one_line(" - ".join(str(facts[k]) for k in ("name", "title", "shows") if facts.get(k)))[:160]


def window_lines(facts, full=True):
    """One window as lines of an ini text. Not *full*: only its title, and what the person has done to it."""
    numbers = {"place": ",".join(map(str, facts["place"])), "screen": facts.get("screen")}
    zoom = {"zoom": facts.get("mode") if facts.get("mode") not in (None, "free") else "%g" % facts["zoom"]} if facts.get("zoom") else {}
    if facts.get("mode") == "free" and facts.get("area"):
        zoom["area"] = ",".join(map(str, facts["area"]))
    state = [text for key, text in (("minimized", "minimized"), ("moved_by_person", "moved by the person")) if facts.get(key)]
    if full:
        state += ["clicked last by the person"] if facts.get("clicked_last") else []
        rest = {**numbers, **zoom, "data": " ".join(filter(None, ("x".join(map(str, facts.get("picture") or ())), facts.get("type")))),
                "note": facts.get("note"), "source": facts.get("source"), "result": facts.get("result")}
        mark = facts.get("marked") or {}
        rest.update(marked=",".join(map(str, mark.get("area") or mark.get("point") or ())), value=mark.get("value"))
    else:
        rest = {**(numbers if facts.get("changed") or state else {}), **(zoom if facts.get("changed") else {})}
    rest["state"] = ", ".join(state)
    number = facts["window"]
    return ["%s=%s" % (number, window_words(facts))] + ["%s.%s=%s" % (number, k, one_line(v)) for k, v in rest.items() if v not in (None, "")]


def list_text(answer):
    """The list of the windows as an ini text: a section for the conversation (or for each of them) and one for the screens.

    ``configparser.ConfigParser(interpolation=None, delimiters=("=",))`` with ``optionxform = str`` reads it back.
    """
    lines = ["; closed by the person: %s" % one_line(", ".join(answer["closed_by_person"]))] if answer.get("closed_by_person") else []
    clients = answer["clients"] if "clients" in answer else [answer]
    for client in clients:
        lines += ["[%s]" % client["client"]] + [line for facts in client["windows"] for line in window_lines(facts)]
    if not any(client["windows"] for client in clients):
        lines.append("; no window is open")
    lines.append("[screens]")
    for screen in answer["screens"]:
        number = "screen%d" % screen["number"]
        lines += ["%s=%d,%d,%d,%d" % (number, screen["x"], screen["y"], screen["width"], screen["height"]),
                  "%s.free=%s" % (number, ",".join(map(str, screen["free"]))), "%s.scaling=%g %%" % (number, screen["scaling"] * 100)]
        lines += ["%s.main=yes" % number] if screen["main"] else []
    return "\n".join(lines)


def sentence(answer):
    """The answer in words: shown or not, why, where the file is. Below it the windows that are open now, as in the list."""
    if "screens" in answer:
        return list_text(answer)
    text = []
    size = " (%d x %d, %s)" % (*answer["picture"], answer["type"]) if answer.get("picture") else ""
    if "shown" in answer:
        if answer["shown"]:
            text.append(("shown in window %s: %s%s." if answer["shown"] is True else "window %s: %s%s is opening, the picture comes in a moment.")
                        % (answer.get("window", ""), window_words({"name": answer.get("name"), "title": answer.get("title")}), size))
            if answer.get("steps"):
                text.append("%d step%s; the arrow keys and the strip in the window go through the pictures."
                            % (answer["steps"], "" if answer["steps"] == 1 else "s"))
        else:
            where = ("; %s" % answer["hint"] if answer.get("hint") else "; the file is %s" % answer["file"] if answer.get("file")
                     else '; save it with fullseye.write_image("result.png", image)' if answer.get("picture") else "")
            text.append("not shown: %s%s." % (answer.get("reason"), where))
        if answer.get("covered"):
            text.append('Another window covers it; the action "front" of the window tool brings it to the front.')
        if answer.get("note"):
            text.append(answer["note"][:1].upper() + answer["note"][1:] + ".")
        if answer.get("remark"):
            text.append("Not done: %s." % answer["remark"])
        if answer.get("left_out"):
            text.append("The first %d steps are no longer kept (a window keeps 20 pictures, at most 512 MB)." % answer["left_out"])
        if answer.get("steps_without_picture"):
            text.append("Without a picture: %s." % "; ".join(answer["steps_without_picture"][:5]))
    elif answer.get("reason"):
        text.append("no windows: %s." % answer["reason"])
    elif answer.get("done"):
        text.append(answer["done"] + ".")
    if answer.get("placed_by_system"):
        text.append("Under Wayland the system decides where a window goes.")
    if answer.get("closed_by_person"):
        text.append("Closed by the person: %s." % ", ".join(answer["closed_by_person"]))
    open_now = answer.get("windows")
    if open_now == [] and not answer.get("reason"):
        text.append("No window is open now.")
    lines = [" ".join(text)]
    if open_now:
        lines += ["[%s]" % answer.get("client", "windows")] + [line for facts in open_now for line in window_lines(facts, full=False)]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# command line
# --------------------------------------------------------------------------- #
PLACE_HELP = "left, right, top, bottom, top-left, top-right, bottom-left, bottom-right, center, full, or x,y,width,height"


def add_show_options(parser):
    """Options of ``fullseye show``, also for commands that take ``--show``."""
    parser.add_argument("--window", metavar="NAME", help='name of the window (default "main"; every name is a window of its own)')
    parser.add_argument("--place", metavar="PLACE", help=PLACE_HELP + " (pixels, or fractions 0..1 of the free area)")
    parser.add_argument("--screen", type=int, metavar="N", help="number of the screen")


def show_parser(prog="fullseye show"):
    import argparse
    parser = argparse.ArgumentParser(prog=prog, description="Show a picture file in a window. The command returns at once; the window stays, "
                                     "and closes by itself when the terminal or the AI client is closed.",
                                     epilog="More windows: fullseye windows (list, place, front, tile, zoom, copy, save, rename, close).")
    parser.add_argument("files", nargs="+", metavar="FILE", help="PNG, JPEG, BMP, TIFF, WebP, GIF, NPY; several files: side by side")
    parser.add_argument("--title", help="title of the window")
    add_show_options(parser)
    parser.add_argument("--zoom", help="fit, 1:1 or a factor such as 4")
    parser.add_argument("--at", metavar="X,Y", help="position in the picture that comes to the middle")
    parser.add_argument("--area", metavar="X,Y,W,H", help="part of the picture to show")
    parser.add_argument("--labels", action="store_true", help="whole numbers are names of objects: one colour each")
    parser.add_argument("--json", action="store_true", help="answer as JSON")
    return parser


def _print(answer, as_json):
    text = json.dumps(answer, ensure_ascii=False) if as_json else str(answer)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    print(text, flush=True)


def _fail(prog, exc):
    if sys.stderr is not None and hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(errors="backslashreplace")
    print("%s: error: %s" % (prog, exc), file=sys.stderr, flush=True)
    return 2


def _name_of(file, taken):
    """The name of the window for one of several files: the name of the file, unless it looks like the number of a window."""
    if source_window(file) is not None:
        return source_window(file)
    base = os.path.basename(file)
    for name in (os.path.splitext(base)[0][:40], base[:40], "file " + base[:35]):
        try:
            good_name(name)
        except ValueError:
            continue
        return name if name not in taken else "%s %s" % (name[:36], chr(ord("a") + len(taken) % 26))
    return "picture %s" % chr(ord("a") + len(taken) % 26)


def cli_show(argv, prog="fullseye show"):
    """``fullseye show FILE``: exit code 0 = on the screen, 1 = not shown (the reason is printed), 2 = wrong file or option."""
    args = show_parser(prog).parse_args(argv)
    several = len(args.files) > 1
    answer, names, good = None, [], True
    try:
        for file in args.files:
            name = args.window
            if several:
                name = _name_of(file, names)
                names.append(name)
            answer = show(file, args.title, window=name, place=None if several else args.place, screen=args.screen, zoom=args.zoom, at=args.at,
                          area=args.area, labels=args.labels)
            good = good and bool(answer)
        if several and good:
            answer = Answer(answer, **{k: v for k, v in windows("tile", names, screen=args.screen).items() if k != "done"})
    except (OSError, ValueError, TypeError) as exc:
        return _fail(prog, exc)
    _print(answer, args.json)
    return 0 if good else 1


def windows_parser(prog="fullseye windows"):
    import argparse
    parser = argparse.ArgumentParser(
        prog=prog, description="List, move, arrange, zoom and close the windows of this conversation.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n  fullseye windows                       list the windows and the screens\n"
               "  fullseye windows place before left     move one (also: x,y,width,height)\n"
               "  fullseye windows front before          bring one to the front\n"
               "  fullseye windows tile                  all side by side\n"
               "  fullseye windows zoom main 4 --at 120,80\n"
               "  fullseye windows save main out.png\n"
               "  fullseye windows save list.ini         the list of the windows as a file\n"
               "  fullseye windows rename W2 result\n"
               "  fullseye windows close before          or: close all")
    parser.add_argument("action", nargs="?", metavar="ACTION", help=", ".join(ACTIONS))
    parser.add_argument("words", nargs="*", metavar="NAME", help='number (W2) or name of the window, "all" for every one; then the place, zoom, file or new name')
    parser.add_argument("--place", metavar="PLACE", help=PLACE_HELP)
    parser.add_argument("--screen", type=int, metavar="N", help="number of the screen")
    parser.add_argument("--zoom", help="fit, 1:1 or a factor such as 4")
    parser.add_argument("--at", metavar="X,Y", help="position in the picture that comes to the middle")
    parser.add_argument("--area", metavar="X,Y,W,H", help="part of the picture to show")
    parser.add_argument("--all", action="store_true", help="list the windows of the other conversations, too")
    parser.add_argument("--json", action="store_true", help="answer as JSON")
    return parser


def cli_windows(argv, prog="fullseye windows"):
    """``fullseye windows [ACTION] [NAME] ...``."""
    args = windows_parser(prog).parse_args(argv)
    words, action = list(args.words), (args.action or "list").lower()
    name = path = new = None
    place, zoom = args.place, args.zoom
    try:
        if action in ("place", "move", "resize"):
            name = words.pop(0) if len(words) > 1 or (words and place) else None
            place = place or (",".join(words) if words else None)
        elif action == "zoom":
            name = words.pop(0) if len(words) > 1 or (words and (zoom or args.at or args.area)) else None
            zoom = zoom or (words[0] if words else None)
        elif action == "save":
            path = words.pop() if words else None
            name = words[0] if words else None
        elif action == "rename":
            new = " ".join(words[1:]) if len(words) > 1 else "".join(words)
            name = words[0] if len(words) > 1 else None
        elif action in ("tile", "arrange"):
            name = words or None
        else:
            name = words[0] if words else None
            if len(words) > 1:
                raise ValueError("one name or all, not %d names" % len(words))
        if action_word(action) not in ACTIONS:
            raise ValueError("unknown action %r: use %s" % (action, ", ".join(ACTIONS)))
        answer = windows(action, name, place, screen=args.screen, zoom=zoom, at=args.at, area=args.area, name=new, path=path, everyone=args.all)
    except (OSError, ValueError, TypeError, ViewError) as exc:
        return _fail(prog, exc)
    _print(answer, args.json)
    return 1 if answer.get("reason") else 0


def cli(argv):
    """The commands of this module: ``show``, ``view`` (a second name) and ``windows``. ``None`` when *argv* is another command."""
    if argv[:1] in (["show"], ["view"]):
        return cli_show(argv[1:], "fullseye " + argv[0])
    if argv[:1] == ["windows"]:
        return cli_windows(argv[1:])
    return None


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:] or ["show", "--help"]) or 0)
