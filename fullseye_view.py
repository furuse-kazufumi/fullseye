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

from _data_kind import _kind_keywords

import json
import math
import numbers
import os
import re
import sys
import threading
import time
import unicodedata

PROTOCOL = 1
#: What the process with the windows can do beyond version 1.3.10, told in every answer. "files": it opens only the files of the table that comes with a command.
CAN = ("files",)
#: kind of content -> (module with ``pack(value, **options)``, module with ``pane_class(QtWidgets, QtGui, QtCore)``).
from fullseye_view_kinds import KINDS  # noqa: E402 - the table of the kinds of content, for everybody who asks here
ACTIONS = ("list", "place", "front", "pin", "tile", "zoom", "copy", "save", "rename", "close", "do", "overlays", "force-close")
START_SECONDS = 60.0                                             # a busy PC that starts it for the first time
ANSWER_SECONDS = 45.0                                            # longer than a first window may take (FIRST_SECONDS of the service)
CHANGE_SECONDS = 15.0                                            # an open window is changed, saved or read
LIST_SECONDS = 4.0                                               # the list: the AI must not wait for it
UNRESPONSIVE_SECONDS = 10.0                                      # 操作を待つ猶予 / grace period for the GUI heartbeat
NO_ACTIVITY = "no answer (stopped or waiting)"
MESSAGE_BYTES = 1 << 30                                          # the largest picture that goes to a window
_ROOT = os.path.dirname(os.path.abspath(__file__))


class ViewError(RuntimeError):
    """The viewer process cannot be reached or did not answer."""


class _Busy(OSError):
    """Somebody listens at the pipe, but takes no more calls at the moment."""


_version = None


def version():
    """The version of Fullseye without loading the package: from ``pyproject.toml`` beside this file, else from the installation."""
    global _version
    if _version is None:
        try:
            import tomllib
            with open(os.path.join(_ROOT, "pyproject.toml"), "rb") as file:
                _version = str(tomllib.load(file)["project"]["version"])
        except (OSError, ValueError, KeyError):
            from importlib.metadata import PackageNotFoundError, version as installed
            try:
                _version = installed("fullseye")
            except PackageNotFoundError:
                _version = "unknown"
    return _version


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
_DOTTED = re.compile(_WINDOW + r"?[\s:#-]*\d+(?:\.\d+)+$")               # W1.2: reads like a part of the list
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
    if window_number(text) is not None or _DOTTED.match(plain(text)):
        raise ValueError("%s cannot be a name: it looks like the number of a window (W1, W2, ...); give a word such as before" % text)
    text = text.rstrip(":： ")
    if not text:
        raise ValueError("a window needs a name, for example before")
    no_size(text)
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
    "before - scene.png"); "window:W1" means the same. ``ValueError`` when it can be none of them."""
    text = source_window(text) or text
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
        hidden = "" if env.get("FULLSEYE_VIEW_OFFSCREEN") == "1" else _hidden_desktop()
        if hidden:
            return "this process runs on the desktop %s, which the person does not see" % hidden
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


def _hidden_desktop():
    """The name of the desktop (Windows) of this program when it is not the one in front of the person, else ``""``."""
    import ctypes
    from ctypes import wintypes as w
    try:
        user = ctypes.WinDLL("user32")
        user.GetThreadDesktop.restype = user.OpenInputDesktop.restype = w.HANDLE
        user.OpenInputDesktop.argtypes, user.CloseDesktop.argtypes = (w.DWORD, w.BOOL, w.DWORD), (w.HANDLE,)
        user.GetUserObjectInformationW.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD))

        def name(desktop):
            text = ctypes.create_unicode_buffer(256)
            return text.value if user.GetUserObjectInformationW(desktop, 2, text, 512, None) else ""
        own = name(user.GetThreadDesktop(ctypes.WinDLL("kernel32").GetCurrentThreadId()))
        front = user.OpenInputDesktop(0, False, 1)
        seen = name(front) if front else ""
        if front:
            user.CloseDesktop(front)
        return "" if not own or own.lower() == "default" or own == seen else own     # "Default" is behind the lock screen at times
    except (OSError, AttributeError):
        return ""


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
    return short if os.name == "nt" else _socket_path(tempfile.gettempdir(), os.getuid(), short)


SOCKET_BYTES = 100                                               # the system takes 107 bytes (Linux) or 103 (macOS) for the path of a socket


def _socket_path(folder, uid, name):
    """The socket in the temporary folder, or in ``/tmp`` when that path would be too long for a socket: with a long ``TMPDIR`` no viewer
    could start. The name holds a hash of the temporary folder, and :func:`private_folder` refuses a folder of somebody else in both."""
    import posixpath
    path = posixpath.join(folder, "fullseye-%d" % uid, name)
    return path if len(os.fsencode(path)) <= SOCKET_BYTES else posixpath.join("/tmp", "fullseye-%d" % uid, name)


def own_endpoint(key):
    """The endpoint of a viewer for one conversation only. It is used where the caller runs in a job that ends all its programs with
    it and lets none out: a common viewer started there would take the windows of all other conversations with it."""
    import hashlib
    return "%s-%s" % (endpoint(), hashlib.sha256(str(key).encode("utf-8", "replace")).hexdigest()[:8])


def private_folder(path, make=False):
    """Linux, macOS: the folder of the socket belongs to this person, and nobody else may look into it. ``ViewError`` when it does not.
    ``False`` when it is not there (and *make* is false)."""
    import stat
    folder = os.path.dirname(path)
    if make:
        try:
            os.mkdir(folder, 0o700)
        except FileExistsError:
            pass
    try:
        facts = os.lstat(folder)
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(facts.st_mode) or facts.st_uid != os.getuid() or facts.st_mode & 0o077:
        raise ViewError("the folder %s is not private (owner %d, mode %o): no picture is sent; remove it or set another TMPDIR"
                        % (folder, facts.st_uid, facts.st_mode & 0o7777))
    return True


def state_file(name):
    """Where the viewer *name* notes numbers and names of the windows (never a picture), so that a new one can go on after a crash."""
    import tempfile
    return (os.path.join(tempfile.gettempdir(), name) if os.name == "nt" else name) + ".state"


def read_state(name):
    """The notes of the viewer *name*; ``{}`` when there are none or they cannot be read."""
    try:
        with open(state_file(name), "rb") as file:
            state = json.loads(file.read(1 << 22))
        return state if isinstance(state, dict) and isinstance(state.get("talks"), list) else {}
    except (OSError, ValueError):
        return {}


def left_behind(name, key):
    """Did the viewer *name* have windows of the conversation *key* when it was last heard of?"""
    return any(isinstance(t, dict) and str(t.get("key", "")).split("/")[0] == key and t.get("open") for t in read_state(name).get("talks", ()))


class _Pipe:
    """A named pipe of Windows with time limits (without them a stuck viewer would hold the caller for ever)."""

    recover_if_stalled = None

    def __init__(self, name, wait=5.0):
        import _winapi
        self.api = _winapi
        path = "\\\\.\\pipe\\" + name
        end = time.monotonic() + wait
        while True:
            try:                                                 # 0x40110000: overlapped, the other side may not act in our name
                self.handle = _winapi.CreateFile(path, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL,
                                                 _winapi.OPEN_EXISTING, 0x40110000, _winapi.NULL)
                return
            except OSError as exc:
                if getattr(exc, "winerror", 0) != 231:           # 231: all instances are busy
                    raise
                if time.monotonic() > end:
                    raise _Busy("the viewer takes no calls at the moment") from None
            try:
                _winapi.WaitNamedPipe(path, 200)
            except OSError:
                time.sleep(0.02)

    def foreign(self):
        """Why this pipe is not the one of this person, or ``""``. Anybody on this PC can make a pipe with a known name first."""
        try:
            mine, pipe = _own_sid(), _owner_sid(self.handle)
            if pipe == mine:
                return ""
            if pipe == _ADMINISTRATORS and _process_sid(self.server()) == mine:
                return ""                                        # started "as administrator" by the same person
            return "its owner is %s" % pipe
        except (OSError, AttributeError) as exc:
            return "its owner cannot be found out (%s)" % exc

    def _finish(self, operation, error, seconds):
        if error == 997:                                         # pending
            end = time.monotonic() + seconds
            while True:
                wait = max(0, end - time.monotonic())
                if self.recover_if_stalled is not None:
                    wait = min(wait, 1.0)
                if self.api.WaitForMultipleObjects([operation.event], False, math.ceil(wait * 1000)) == 0:
                    break
                recovered = self.recover_if_stalled is not None and self.recover_if_stalled()
                if not recovered and time.monotonic() < end:
                    continue
                operation.cancel()
                try:
                    count, status = operation.GetOverlappedResult(True)
                    if not recovered and (count or status == 0):  # 完了と取り消しが重なった / The I/O completed before cancellation.
                        return count
                except OSError:
                    pass
                if recovered:
                    raise _Recovered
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


_ADMINISTRATORS = "S-1-5-32-544"


def _security():
    import ctypes
    from ctypes import wintypes as w
    a, k = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    a.GetSecurityInfo.argtypes = (w.HANDLE, ctypes.c_int, w.DWORD, *(ctypes.POINTER(ctypes.c_void_p),) * 5)
    a.GetSecurityInfo.restype = w.DWORD
    a.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(w.LPWSTR))
    a.OpenProcessToken.argtypes = (w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE))
    a.GetTokenInformation.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD))
    k.LocalFree.argtypes = (ctypes.c_void_p,)
    k.CloseHandle.argtypes = (w.HANDLE,)
    k.OpenProcess.argtypes, k.OpenProcess.restype = (w.DWORD, w.BOOL, w.DWORD), w.HANDLE
    return ctypes, w, a, k


def _sid_text(sid):
    ctypes, w, a, k = _security()
    text = w.LPWSTR()
    if not a.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return text.value
    finally:
        k.LocalFree(text)


def _owner_sid(handle):
    """Who owns the thing behind this handle (Windows), as text: ``S-1-5-21-...``."""
    ctypes, w, a, k = _security()
    owner, whole = ctypes.c_void_p(), ctypes.c_void_p()
    error = a.GetSecurityInfo(handle, 6, 1, ctypes.byref(owner), None, None, None, ctypes.byref(whole))      # a kernel object; its owner
    if error or not owner:
        raise ctypes.WinError(error or 5)
    try:
        return _sid_text(owner)
    finally:
        k.LocalFree(whole)


def _process_sid(number):
    """The person for whom a process runs (Windows)."""
    ctypes, w, a, k = _security()
    process, token = k.OpenProcess(0x1000, False, number), w.HANDLE()
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not a.OpenProcessToken(process, 8, ctypes.byref(token)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            space, need = ctypes.create_string_buffer(256), w.DWORD(0)
            if not a.GetTokenInformation(token, 1, space, 256, ctypes.byref(need)):
                raise ctypes.WinError(ctypes.get_last_error())
            return _sid_text(ctypes.cast(space, ctypes.POINTER(ctypes.c_void_p))[0])
        finally:
            k.CloseHandle(token)
    finally:
        k.CloseHandle(process)


def _own_sid():
    return _process_sid(os.getpid())


class _Socket:
    """The same over a socket file (Linux, macOS)."""

    def __init__(self, path, wait=5.0):
        import socket
        if not private_folder(path):
            raise FileNotFoundError(path)
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.socket.settimeout(wait)
            self.socket.connect(path)
        except TimeoutError:
            self.socket.close()
            raise _Busy("the viewer takes no calls at the moment") from None
        except OSError:
            self.socket.close()
            raise

    def foreign(self):
        """Why the program behind this socket is not one of this person, or ``""``."""
        import socket
        import struct
        if not hasattr(socket, "SO_PEERCRED"):
            return ""                                            # macOS: the private folder says it
        try:
            person = struct.unpack("3i", self.socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
        except (OSError, struct.error) as exc:
            return "its owner cannot be found out (%s)" % exc
        return "" if person == os.getuid() else "its owner is the user %d" % person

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


def _held():
    """Would a program started here end together with the one that has started this one (Windows)? True for a job that ends its programs
    when it is closed and lets none out."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes as w
    kernel, inside = ctypes.WinDLL("kernel32"), w.BOOL(0)
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.IsProcessInJob.argtypes = (w.HANDLE, w.HANDLE, ctypes.POINTER(w.BOOL))
    kernel.QueryInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD))
    if not kernel.IsProcessInJob(kernel.GetCurrentProcess(), None, ctypes.byref(inside)) or not inside.value:
        return False
    space = ctypes.create_string_buffer(256)                     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION: the flags are at byte 16
    size = 144 if ctypes.sizeof(ctypes.c_void_p) == 8 else 112
    if not kernel.QueryInformationJobObject(None, 9, space, size, None):
        return True
    flags = int.from_bytes(space.raw[16:20], "little")
    return bool(flags & 0x2000) and not flags & 0x1800           # KILL_ON_JOB_CLOSE; BREAKAWAY_OK, SILENT_BREAKAWAY_OK


def _start(name):
    """Start the viewer process: no handle, no folder and no console of the caller goes with it."""
    import subprocess
    import uuid
    command = [_python(), "-P", "-m", "fullseye_view_service", name, "--instance", uuid.uuid4().hex]
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True,
               "env": _environment(), "cwd": os.path.expanduser("~") if os.path.isdir(os.path.expanduser("~")) else _ROOT}
    if os.name != "nt":
        return subprocess.Popen(command, start_new_session=True, **options)
    flags = 0x08000000 | 0x00000200                              # no console window, own process group
    try:
        return subprocess.Popen(command, creationflags=flags | 0x01000000, **options)      # out of the job of the caller
    except OSError:
        return subprocess.Popen(command, creationflags=flags, **options)


def _reason(name, code=None, seconds=START_SECONDS):
    """Why does the viewer process not start? Asked only after a failure."""
    import subprocess
    probe = "import sys\nfrom PySide6 import QtCore, QtGui, QtNetwork, QtWidgets\nQtWidgets.QApplication(['x'])\nimport fullseye_view_widget"
    try:
        flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
        done = subprocess.run([sys.executable, "-P", "-c", probe], env=_environment(), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, errors="replace", timeout=20, **flags)
    except (OSError, subprocess.SubprocessError) as exc:
        return "%s: %s" % (type(exc).__name__, exc)
    lines = [line.strip() for line in done.stderr.splitlines() if line.strip()]
    if done.returncode == 0:
        return ("it ended after %.1f s with exit code %s" % (seconds, code) if code is not None else "it was started but did not answer in %d seconds" % seconds)
    return (lines[-1] if lines else "exit code %d" % done.returncode)[:300]


_starting = threading.Lock()                                     # prepare() and a first show at the same time start one process


def _open(name, wait=5.0):
    """A connection to the viewer *name* that runs for this person. ``ViewError``, and nothing sent, when it is somebody else's."""
    try:
        connection = (_Pipe if os.name == "nt" else _Socket)(name, wait)
    except _Busy as exc:
        exc.name = name
        raise
    reason = connection.foreign()
    if reason:
        connection.close()
        raise ViewError("the viewer that answers here does not belong to you (%s): nothing was sent" % reason)
    connection.name = name
    return connection


def _connect(start, key=None, wait=5.0):
    """An open connection; starts the viewer when *start* and it does not run. ``None`` when it does not run. *key* names the
    conversation: it may have a viewer of its own (:func:`own_endpoint`), and one that has crashed is started again to say so."""
    name, own = endpoint(), own_endpoint(key) if key and os.name == "nt" else None
    for one in filter(None, (own, name)):
        try:
            return _open(one, wait)
        except _Busy:
            raise
        except OSError:
            pass
    if own and left_behind(own, key):
        name, start = own, True
    elif key and left_behind(name, key):
        start = True
    if not start:
        return None
    if own and _held():
        name = own
    with _starting:
        return _started(name, _open)


def _started(name, opener):
    """Start the viewer and connect to it."""
    try:
        return opener(name)                                      # another thread was quicker
    except _Busy:
        raise
    except OSError:
        pass
    process, begun, code = _start(name), time.monotonic(), None
    end = begun + START_SECONDS
    again = time.monotonic() + 6
    while time.monotonic() < end:
        time.sleep(0.03)
        try:
            return opener(name)
        except _Busy:
            raise
        except OSError:
            pass
        code = process.poll()
        if code is not None and code != 3 and time.monotonic() < again - 1:
            break                                                # it ended at once; 3 = another viewer was just closing or starting
        if code == 3 and time.monotonic() > again:
            process, again = _start(name), time.monotonic() + 6
    raise ViewError("the viewer process does not start: %s" % _reason(name, code, time.monotonic() - begun))


NO_ANSWER = "the program that holds the windows does not answer at the moment; the windows are left as they are"


class _Recovered(Exception):
    """停止中のビューアーは終了した。 / The verified stalled viewer has been closed."""


def request(header, arrays=(), start=True, seconds=None):
    """Send one message and wait for the answer. ``None`` when the viewer does not run and *start* is false.

    各操作は指定時間まで待ち、表示要求だけが自分の窓を自動復旧します。
    Each operation waits up to *seconds*. Only a show with the default timeout can recover a viewer whose windows belong to the caller.
    """
    from fullseye_view_owner import processor_seconds

    size = sum(a.nbytes for a in arrays)
    if size > MESSAGE_BYTES:
        raise ValueError("the picture has %.1f GB, a window takes 1 GB: show a part of it, or every second pixel" % (size / 2 ** 30))
    bodies = [memoryview(a).cast("B") if a.size else b"" for a in arrays]
    header = dict(header, v=PROTOCOL, bytes=size)
    line = json.dumps(header, ensure_ascii=True).encode("ascii") + b"\n"
    patient, seconds = seconds is None, seconds or ANSWER_SECONDS
    showing = patient and header.get("do") == "show"
    key = (header.get("owner") or {}).get("key")
    for last in (False, False, True):
        try:
            connection = _connect(start, key, min(4.0 if showing else 5.0, seconds))
        except _Busy as exc:
            if not patient:
                raise ViewError(NO_ANSWER) from None
            name = getattr(exc, "name", None)
            state = read_state(name) if name else {}
            if last or not showing or not _end_idle(name, state, header):
                raise _viewer_no_answer(state) from None
            continue
        if connection is None:
            return None
        server = connection.server() if patient else None
        worked = processor_seconds(server) if server else None
        name = getattr(connection, "name", None)
        if showing and server and name and isinstance(connection, _Pipe):
            began = idle_since = time.monotonic()
            last_cpu = worked

            def recover():
                nonlocal last_cpu, idle_since
                now, sampled = processor_seconds(server), time.monotonic()
                if now is None or now != last_cpu:
                    idle_since = sampled
                last_cpu = now
                if now is None or sampled - idle_since < 1.0 or sampled - began < UNRESPONSIVE_SECONDS:
                    return False
                state = read_state(name)
                return state.get("pid") == server and _end_hung(name, state, header, first=True)

            connection.recover_if_stalled = recover
        try:
            connection.send(line, seconds)
            for body in bodies:
                connection.send(body, seconds)
            parts, need = [], None
            while need is None or sum(map(len, parts)) < need:
                part = connection.receive(seconds)
                if not part:
                    raise ConnectionError("the viewer closed the connection")
                parts.append(part)
                if need is None and b"\n" in part:
                    first, rest = b"".join(parts).split(b"\n", 1)
                    result, parts = json.loads(first), [rest]
                    need = int(result.get("bytes", 0))
            if need:
                result["body"] = b"".join(parts)
        except _Recovered:
            if last:
                raise ViewError("the viewer stalled again and was closed") from None
            continue
        except TimeoutError:
            if not patient:
                raise ViewError(NO_ANSWER) from None
            now = processor_seconds(server) if server else None
            state = read_state(name) if name else {}
            if None not in (worked, now) and now - worked > 0.02 * ANSWER_SECONDS:
                raise _viewer_no_answer(state, busy=True) from None
            if showing and not last and worked is not None and now is not None and now >= worked and state.get("pid") == server:
                if _end_hung(name, state, header):
                    continue
            raise _viewer_no_answer(state) from None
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


def _viewer_no_answer(state, *, busy=False):
    """終了を選ぶためのコマンドを伝える。 / Give the command for choosing whether to close a viewer."""
    if state.get("instance") and type(state.get("pid")) is int:
        return ViewError("%s. Preview with fullseye windows force-close %d, then repeat with --confirm TOKEN"
                         % (NO_ANSWER, state["pid"]))
    return ViewError("the viewer is busy and has not answered yet; try again in a moment" if busy else NO_ANSWER)


def _end_idle(name, state, header):
    """接続できない場合も通常の猶予を設ける。 / Give an unreachable viewer the normal grace period too."""
    from fullseye_view_owner import processor_seconds
    if not name or not _can_recover(state, header, waiting=True):
        return False
    before = processor_seconds(state["pid"])
    if before is None:
        return False
    time.sleep(ANSWER_SECONDS)
    now = processor_seconds(state["pid"])
    return now is not None and 0 <= now - before <= 0.02 * ANSWER_SECONDS and _end_hung(name, state, header)


def _end_hung(name, state, header, *, first=False):
    """同じビューアーの自分の窓だけを復旧する。 / Recover only the same viewer when its windows belong to the caller."""
    from fullseye_view_owner import _viewer_target
    if not _can_recover(state, header, first=first):
        return False
    with _viewer_target(name, state) as terminate:
        return bool(terminate and read_state(name) == state and _can_recover(state, header, first=first) and terminate())


def _can_recover(state, header, *, first=False, waiting=False):
    """窓の記録が現在のものか照合する。 / Verify that the window ownership snapshot is current."""
    epoch = state.get("window_epoch")
    if type(epoch) is not int or first and epoch != 0:
        return False
    key = (header.get("owner") or {}).get("key")
    server = header.get("server")
    talks = state.get("talks", ())
    if any(not isinstance(t, dict) for t in talks):
        return False
    if server:
        process = server.get("pid"), server.get("start")
        apart = "%s/%s-%s" % (key, *process)
        if any(t.get("key") == apart for t in talks):
            key = apart
        else:
            keep = next((t.get("keep") or {} for t in talks if t.get("key") == key), {})
            if not isinstance(keep, dict) or any(not isinstance(s, dict) or (s.get("pid"), s.get("start")) != process
                                                 for s in keep.get("servers") or ()):
                return False
    if not key or state.get("preparing") not in (None, key) or any(t.get("open") and t.get("key") != key for t in talks):
        return False
    beat, current = _window_clock(state)
    return current == epoch and 0 < beat and (waiting or beat <= time.monotonic() - UNRESPONSIVE_SECONDS)


def _window_clock(state):
    """GUI の生存時刻と窓の世代を読む。 / Read the live GUI heartbeat and window revision."""
    import struct

    clock = _heartbeat_map(state.get("instance"), windows=True)
    if clock is None:
        return 0, None
    with clock:
        return struct.unpack_from("<dQ", clock)


def _viewer_endpoints(key, everyone=False):
    """このデスクトップのビューアーの記録名。 / Viewer state names on this desktop."""
    shared = endpoint()
    if key and os.name == "nt":
        yield own_endpoint(key)
    yield shared
    if everyone and os.name == "nt":
        folder = os.path.dirname(state_file(shared))
        try:
            names = os.listdir(folder)
        except OSError:
            return
        for name in names:
            if re.fullmatch(re.escape(shared) + r"-[0-9a-f]{8}\.state", name) and name[:-6] != own_endpoint(key):
                yield name[:-6]


def _missed_since(state, *, current=False):
    """GUI が止まった時の単調時計の値。 / Last monotonic GUI timestamp if the viewer is stalled."""
    beat = state.get("heartbeat")
    if os.name == "nt":
        if current and "window_epoch" in state:
            beat, epoch = _window_clock(state)
            if epoch != state["window_epoch"]:
                return None
        else:
            import struct
            clock = _heartbeat_map(state.get("instance"))
            if clock is None:
                return None
            with clock:
                beat = struct.unpack_from("<d", clock)[0]
    if type(beat) in (int, float) and 0 < beat <= time.monotonic() - UNRESPONSIVE_SECONDS:
        return beat
    return None


def _stalled(state):
    """GUI が最後に応答した時刻からの秒数。 / Seconds since the GUI last serviced its timer."""
    beat = _missed_since(state)
    return None if beat is None else int(time.monotonic() - beat)


def _heartbeat_map(instance, *, write=False, windows=False):
    """Windows の GUI 生存時刻をディスクやパイプから独立させる。 / Use a Windows GUI clock independent of disk and pipes."""
    if os.name == "nt" and isinstance(instance, str) and re.fullmatch(r"[0-9a-f]{32}", instance):
        import mmap
        try:
            return mmap.mmap(-1, 16 if windows else 8, tagname="Local\\Fullseye.View." + instance,
                             access=mmap.ACCESS_WRITE if write else mmap.ACCESS_READ)
        except OSError:
            pass
    return None


def _remembered_talks(state, key=None, *, include_empty=False):
    """停止したビューアーが最後に記録した会話と窓。 / Last recorded conversations and windows in a stalled viewer."""
    clients = []
    for talk in state.get("talks", ()):
        if not isinstance(talk, dict) or not isinstance(talk.get("name"), str) or not isinstance(talk.get("open"), list):
            continue
        if key is not None and str(talk.get("key", "")).partition("/")[0] != key:
            continue
        windows = [{"window": "W%d" % row[0], "name": row[1]} for row in talk["open"]
                   if isinstance(row, list) and len(row) == 4 and type(row[0]) is int and isinstance(row[1], str)]
        if windows or include_empty:
            clients.append({"client": talk["name"], "windows": windows})
    return clients


def _unresponsive(key, everyone=False):
    """接続せずに応答のない窓を探す。 / Find unresponsive windows without opening a connection."""
    from fullseye_view_owner import _viewer_target, processor_seconds
    pending = []
    for name in _viewer_endpoints(key, everyone):
        state = read_state(name)
        since = _missed_since(state)
        if since is None:
            continue
        clients = _remembered_talks(state, None if everyone else key, include_empty=True)
        if not clients:
            continue
        with _viewer_target(name, state) as terminate:
            if terminate is not None and read_state(name) == state:
                pending.append((name, state, since, clients, processor_seconds(state["pid"])))
    if any(before is not None for *_, before in pending):
        time.sleep(0.25)
    for name, state, since, clients, before in pending:
        pid = state["pid"]
        with _viewer_target(name, state) as terminate:
            if terminate is None or _missed_since(state) != since or read_state(name) != state:
                continue
            now = processor_seconds(pid) if before is not None else None
            status = "busy" if before is not None and now is not None and now > before else NO_ACTIVITY
            yield {"pid": pid, "seconds": int(time.monotonic() - since), "clients": clients, "status": status}


def _force_close(pid, confirm, owner, server):
    """IPC を使わず影響を確認し、同じ停止中のプロセスを明示的に終了する。 / Preview or explicitly end the same stalled process without IPC."""
    import hashlib
    import hmac

    from fullseye_view_owner import _viewer_target

    if type(pid) is not int or not 0 < pid < 2**32:
        raise ValueError("force-close needs a viewer PID from the window list")
    key = owner["key"]
    for name in _viewer_endpoints(key, everyone=server is None):
        state = read_state(name)
        if state.get("pid") != pid:
            continue
        if server is not None and not _remembered_talks(state, key, include_empty=True):
            continue
        with _viewer_target(name, state) as terminate:
            if terminate is None:
                continue
            since = _missed_since(state, current=True)
            if since is None or read_state(name) != state:
                continue
            clients = _remembered_talks(state)
            token = hashlib.sha256(json.dumps([state, since], sort_keys=True).encode("ascii")).hexdigest()
            if confirm is not None:
                if not isinstance(confirm, str) or re.fullmatch(r"[0-9a-f]{64}", confirm) is None or not hmac.compare_digest(token, confirm):
                    raise ViewError("the viewer or its windows changed. Preview force-close again")
                if read_state(name) != state or _missed_since(state, current=True) != since or not terminate():
                    raise ViewError("the viewer could not be closed. List the windows again")
            return Answer(force_close={"pid": pid, "clients": clients, "closed": confirm is not None,
                                       **({"confirm": token} if confirm is None else {})})
    raise ViewError("no verified unresponsive viewer with PID %d was found" % pid)


# --------------------------------------------------------------------------- #
# show
# --------------------------------------------------------------------------- #
class Item(dict):
    """Something made ready for a window by :func:`pack`: kind, label, meta, arrays. :func:`show` takes it as it is."""


_MISSING = object()


@_kind_keywords(sort="data_kind")
def pack(value=_MISSING, /, kind=None, *, data_kind=None, **options):
    """The message for *value*: asks the kinds of content in turn (``fullseye_view_kinds``). ``TypeError`` when none can show it.

    *kind* is a name of ``KINDS``, or points, mesh, height, depth, volume for 3-D; *data_kind* is the type that Fullseye gave the value;
    the other *options* are those of the kind."""
    if value is _MISSING:                                        # pack(value=picture); beside a value it is an option of a chart
        if "value" not in options:
            raise TypeError("pack() needs a value")
        value = options.pop("value")
    if isinstance(value, Item):
        return value
    import fullseye_view_kinds
    item = fullseye_view_kinds.pack(value, kind, data_kind=data_kind, **options)
    if item is None:
        raise TypeError("there is nothing to show in this %s: give a file name, an array or a result that holds a picture, a table or 3-D data"
                        % type(value).__name__)
    return Item(item)


def _title_of(item, value):
    path = item["meta"].get("path")
    return os.path.basename(path) if path else ""


@_kind_keywords(sort="data_kind")
def show(x=None, title=None, *, window=None, place=None, screen=None, zoom=None, at=None, area=None, labels=False, kind=None,
         label=None, source=None, file=None, server=None, run=None, text=None, table=None, number=None, graph=None, append=False,
         data_kind=None, options=None, timing=None, **words):
    """Show a picture, a text, a table, a number, a graph or 3-D content to the person: in a window that stays open while you go on.


    ``fullseye.show(img)`` shows an array, ``fullseye.show("out.png")`` a file, ``fullseye.show(result)`` the picture inside a
    result (dict, tuple, object, Pillow image, matplotlib figure). The call returns at once. The next picture replaces this one in the
    same window; the arrow keys go back to the last 20.

    ``show(text="## Result\\n**5** of 37 are too large")``, ``show(table=[{"grain": 1, "area": 812.4}, ...], limits={"area": [0, 800]})``,
    ``show(number=3.02, name="Width", unit="mm", limits=[2.95, 3.05])`` and ``show(graph={"before": [3, 5, 4], "after": [2, 2, 1]})``
    show something else than a picture, with the same words for the window.

    Parameters
    ----------
    x : path, array or result
        8 bit, 16 bit, bool or float; grey, RGB or RGBA; float 0..1 is shown as it is, other ranges are stretched (the window says so).
    title : str, optional
        Text for the title of the window.
    window : str, optional
        Name of the window. Left out it is "main" for a picture and 3-D, and the name of the kind ("table", "diagram", ...) for the others, so that a
        table stands beside its picture. Every name is a window of its own: ``show(a, window="before", place="left")``,
        ``show(b, window="after", place="right")``. The title bar shows number and name ("W2: before"); both work here.
    place : str or four numbers, optional
        left, right, top, bottom, top-left, top-right, bottom-left, bottom-right, center, full, or x, y, width, height in pixels of
        the desktop or as fractions 0..1 of the free area. Left out: where it covers no other window.
    screen : int, optional
        Number of the screen (see ``fullseye.windows()``).
    zoom, at, area : optional
        "fit", "1:1" or a factor; the position (x, y) that comes to the middle ("here": the mark that the person has set); or the part (x, y, width, height) of the picture to show.
    labels : bool
        Whole numbers are names of objects: each gets its own colour.
    timing : number, dict, Report or Cycles, optional
        How long the computation took (milliseconds, or what ``fullseye_time`` has measured), for the status line.
    text : str, optional
        Markdown (headings, **bold**, lists, code, small tables), ``<span style="color:red">``, ANSI colours or plain text; also a
        ``.md``, ``.txt`` or ``.log`` file. ``format`` = "markdown", "plain" or "ansi" when it is taken wrongly.
    table : list of dicts, dict of columns, array, DataFrame or ``.csv`` file, optional
        With ``columns`` (which, in this order), ``units={"area": "px"}``, ``limits={"area": [0, 800]}`` (rows outside are marked as not OK),
        ``marks`` (one word per row: "ok", "ng", "warning") and ``digits={"area": 1}``. How a file is read, when it is taken wrongly (also for
        ``graph`` and the charts of :func:`fullseye.plot`): ``encoding="cp1252"``, ``delimiter=";"``, ``decimal=","``, ``header`` (the line with the
        names, from 1, or ``False``), ``skip_footer`` (how many last lines are no rows). The line below the table says how it was read.
    number : number, dict or list, optional
        One or a few values in large figures, with ``name``, ``unit``, ``limits=[low, high]``, ``state`` ("ok", "ng", "warning").
    graph : list, dict of lists, ``{"x": [...], "y": [...]}``, optional
        With ``style`` = "line", "steps", "bars", "histogram" or "points", ``x``, ``names``, ``xlabel``, ``ylabel``, ``limits``, ``log``, ``bins``.
    append : bool
        Add to what the window shows instead of replacing it: text at the end (a running log), rows below, points at the end of a line.
    kind : str, optional
        "3d" shows an N x 3 array as points and a 2-D array as heights; more exactly points, mesh, height, depth or volume. A mesh
        ``(vertices, faces)`` and files such as PLY, OBJ, STL are shown in 3-D without a word.
    data_kind : str, optional
        The data kind supplied by the operator, such as ``points`` or ``region``.
        演算子が返した値のデータ種。例として ``points`` や ``region`` を指定できる。
    view, unit, up, spacing, exaggerate, colors, values, ... : optional
        For 3-D: ``view="top"`` (oblique, front, back, left, right, top, bottom, or "30,20": turned by 30, looking down by 20 degrees),
        ``unit="mm"``; the others are listed in ``fullseye_view3d.OPTIONS``. ``at`` is x, y, z here.
    overlays : str or list, optional
        What the window lays over the content (mark, numbers and colours of regions, colour bar, legend, scale bar, names ...): "none", "all", names
        ("legend scale": only these; "legend off"), "tidy" (nothing but the content, for a screenshot) or "back". Only the drawing changes, never a number.
    insets : list of dicts, optional
        Small windows over a picture, each with a line to the place it is about: ``insets=[{"target": [x, y, width, height], "title": "Scratch",
        "blocks": [{"zoom": {}}, {"table": [["length", 0.42, "mm", "ng"]]}], "source": "object_table: length"}]``. The line stays at the same pixels when
        the person zooms or moves the picture. Later changes: ``windows("do", "main", what="inset list")``. A block is also ``{"scene": plot}`` (a chart, or
        ``fullseye.plot(..., image=, regions=)``: a click on a point shows its region in the picture), ``{"image": array}`` or ``{"zoom": {"of": array, "name": "after"}}``, the same place in another picture of the same size.
        ``windows("save", "main", path="part.insets.json")`` keeps them, and ``insets="part.insets.json"`` brings them back. For a picture with other
        pixels that is refused, unless it is written as ``insets={"file": "part.insets.json", "anyway": True}``: then each says what it was made for.
    options : dict, optional
        The options of the kind in a dict, the same as writing them as arguments: ``options={"unit": "mm"}`` is ``unit="mm"``.

    Returns
    -------
    Answer
        True when the picture is really on the screen; ``str()`` says it in a sentence, with the windows that are open now.
    """
    if number is None and kind in (None, "number") and isinstance(x, numbers.Real) and not isinstance(x, bool):
        x, number = None, x                                      # show(3.02) is show(number=3.02)
    if isinstance(x, Answer):
        raise TypeError("this is the answer of an earlier show, not a picture")
    if window is not None:
        window = window_word(window)
        window = source_window(window) or window
    if source_window(x) is not None:
        x, facts = window_data(source_window(x))
        title, source = title or facts["shows"], source or "window:W%s" % facts["window"][1:]
    words = {k: v for k, v in {**(options or {}), **words}.items() if v is not None}      # an option that was left out on the command line
    overlays, insets = _overlay_words(words.pop("overlays", None)), words.pop("insets", None)
    if x is None or any(v is not None for v in (text, table, number, graph)):
        from fullseye_view_text import ready
        item, title = ready(x, title, kind, append, text=text, table=table, number=number, graph=graph, **words)
    else:
        item = pack(x, kind=kind, data_kind=data_kind, labels=labels, append=append, title=title or "", **words)
        if item["kind"] in ("text", "table", "number", "graph"):
            from fullseye_view_text import headline
            title = title or (None if append else headline(item))   # the newest line of a log is no title
    path = item["meta"].get("path", "")
    if not title and path and str(label or "") != os.path.basename(path):
        title = os.path.basename(path)
    item["label"] = str(label or "")
    if source or path:
        item["meta"]["source"] = str(source or path)
    if file and not path:
        item["meta"]["file"] = str(file)
    if insets:
        if item["kind"] != "picture":
            raise ValueError("insets belong to a picture, not to %s" % item["kind"])
        item["arrays"] = [item["arrays"][0], _inset_words(insets, item["arrays"][0])]
        item["meta"]["insets_follow"] = True
    if timing is not None and item["kind"] == "picture":
        from fullseye_time import wire
        item["meta"]["timing"] = wire(timing)
    if zoom is not None or at is not None or area is not None:
        from fullseye_view_widget import _zoom
        if zoom is not None and item["kind"] == "picture":
            _zoom(zoom)
    if place is not None:
        from fullseye_view_place import parse
        parse(place)
    height, width = item["arrays"][0].shape[:2] if item["kind"] == "picture" else (0, 0)
    facts = {"title": title or item["label"], "type": item["meta"].get("type"), "note": item["meta"].get("note"), "content": item["meta"].get("content")}
    if width:
        facts["picture"] = [width, height]
    if item["meta"].get("data"):
        facts["data"] = item["meta"]["data"]
    if path:
        facts["file"] = path
    reason = why_not()
    if reason:
        return Answer(facts, shown=False, reason=reason)
    if not window and item["kind"] not in ("picture", "3d"):
        window = item["kind"]                                    # a table does not push the picture away that it was measured on
    header = {"do": "show", "owner": _owner(), "window": window or "main", "title": title, "place": _plain(place),
              "screen": screen, "zoom": zoom, "at": _plain(at), "area": _plain(area), "server": server, "run": run, "overlays": overlays,
              "item": {"kind": item["kind"], "label": item["label"], "meta": item["meta"],
                       "arrays": [{"dtype": a.dtype.str, "shape": list(a.shape)} for a in item["arrays"]]}}
    try:
        answer = request(header, item["arrays"])
    except ViewError as exc:
        return Answer(facts, shown=False, reason=str(exc))
    return Answer(facts, **answer)


def _overlay_words(words):
    """The words for the overlays as one text, checked here: a wrong one is a mistake of the caller."""
    if words is None:
        return None
    from fullseye_view_overlays import read
    read({True: "all", False: "none"}.get(words, words) if isinstance(words, bool) else words)
    return ("all" if words else "none") if isinstance(words, bool) else words if isinstance(words, str) else " ".join(map(str, words))


def _inset_words(insets, array):
    """The small windows in their full form, as the bytes of a JSON text, checked here: a wrong one is a mistake of the caller."""
    from fullseye_view_insets_files import is_document, listed, plain, read_file
    from fullseye_view_insets_model import read_all
    anyway = False
    if isinstance(insets, dict) and "file" in insets:
        if set(insets) - {"file", "anyway"}:
            raise ValueError('insets from a file: {"file": "part.insets.json", "anyway": true}, not %s' % ", ".join(map(str, insets)))
        insets, anyway = insets["file"], insets.get("anyway", False)
        if not isinstance(anyway, bool):                         # "false" and 0 would else open what they refuse
            raise ValueError("anyway is true or false, not %r" % (anyway,))
    if isinstance(insets, (str, os.PathLike)):
        insets = read_file(os.path.expanduser(os.fspath(insets)))
    if is_document(insets):
        insets = listed(insets, array, anyway)
    import numpy as np
    return np.frombuffer(json.dumps(plain(read_all(insets, array.shape[1::-1]))).encode("utf-8"), np.uint8)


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


@_kind_keywords(sort="data_kind")
def picture_rank(value, data_kind=None):
    """2: *value* can be shown; 1: numbers that could be a picture but look more like points or boxes (N x 2, N x 4); 0: nothing to see.
    *data_kind* is the type that Fullseye gave it: points, a mesh and a volume are shown in 3-D."""
    if isinstance(value, (str, os.PathLike, Item)):
        return 2
    if isinstance(value, dict):
        from fullseye_view_kinds import _audio_view_kind
        if _audio_view_kind(value) is not None:
            return 2
    from fullseye_view3d import wanted
    if wanted(value, data_kind=data_kind) is not None:
        return 2
    from fullseye_view_source import find_picture, looks_like_picture
    found = find_picture(value)
    return 0 if found is None else 2 if looks_like_picture(found, 5) else int(looks_like_picture(found, 1))


def _number_text(value):
    """A single number as the person reads it ("17", "0.12346"); ``""`` when *value* is anything else."""
    if getattr(value, "size", 1) != 1 or not (isinstance(value, (int, float)) or hasattr(value, "dtype")):
        return ""
    value = value.item() if hasattr(value, "item") else value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return ""
    return "%d" % value if abs(value) < 1e15 and value == int(value) else "%.5g" % value


class Steps:
    """What the person sees of a processing: only its result (*show* true) or every step (*show* "steps"), in one window.

    ``add`` takes the value after every step, ``done`` gives the answer. Asked for the result, ``add`` only remembers the last picture
    and ``done`` shows it: when the last step gives a number, the person sees what was measured, and the number below it. A value that cannot be shown is left
    out and named in the answer; nothing here ever stops the processing or changes a value.
    """

    PAUSE = 0.12                                                 # seconds that a step can at least be seen

    def __init__(self, show=True, title=None, window=None, place=None, screen=None, server=None, speak=False, colours=None):
        word = plain(show) if isinstance(show, str) else "result" if show else ""
        if word not in ("steps", "step", "all", "result", "true", "yes", "on", "1", "last"):
            raise ValueError('show is true (the result) or "steps" (every step in the same window), not %r' % (show,))
        self.every, self.speak = word in ("steps", "step", "all"), speak
        self.options = {"title": title, "window": window, "place": place, "screen": screen, "server": server,
                        "run": "%d-%d" % (os.getpid(), time.time_ns()) if self.every else None}
        self.colours = {k: v for k, v in (colours or {}).items() if v is not None}      # false colours for every picture with one number per pixel
        self.count, self.seen, self.missing, self.answer, self.last, self.other = 0, 0, [], None, 0.0, None
        self.names, self.result, self.rank = [], None, 0
        self.numbers, self.former = [], None                     # numbers measured in the last picture; that picture as it was shown
        self.asked = True                                        # False: only the steps show_image are shown, not the result

    @_kind_keywords(sort="data_kind")
    def add(self, value, label, *, data_kind=None, **options):
        """*value* after the next step; *label* is the name of the op with its values ("input" for what goes in: it has no number)."""
        first = label.startswith("input")
        self.count += not first
        text = "step %d: %s" % (self.count, label) if self.every and not first else label
        self.names += [] if first else [label]
        options["data_kind"] = data_kind
        rank = picture_rank(value, data_kind)
        self.other = None if rank else (value, text)
        if not rank or rank < self.rank:                         # a number, or points after a picture
            self.missing.append("%s gives %s, no picture" % (text, _called(value)))
            if _number_text(value):
                self.numbers.append("%s = %s" % (label.split(" ")[0], _number_text(value)))
                if self.former is not None:                      # the picture stands in the window already: the number comes to it
                    self._show(*self.former, again=True)
        elif self.every:
            self.rank, self.numbers = rank, []
            self._show(value, text, options)
        else:
            self.rank, self.missing, self.numbers, self.former = rank, [], [], None
            self.result = (value, " > ".join([n.split(" ")[0] for n in self.names[:-1]] + [label]), options)

    @_kind_keywords(sort="data_kind")
    def now(self, value=None, label="", *, data_kind=None, **options):
        """Show the last picture so far at once, also when only the result is wanted (the step ``show_image``).

        *value* with its *label*: the picture that this step was given, when that is another one than the last (steps that are
        no simple chain)."""
        if value is not None and not self.every and (self.result is None or self.result[0] is not value):
            self._show(value, label, dict(options, data_kind=data_kind))
        elif self.result is not None:
            value, label, options = self.result
            self.result, missing = None, self.missing
            self._show(value, label, options)
            self.missing = missing + [m for m in self.missing if m not in missing]

    def _show(self, value, text, options, again=False):
        if self.answer is not None and self.answer.get("shown") is False:
            return                                               # no screen: do not try again for every step
        wait = self.last + self.PAUSE - time.monotonic()
        if self.answer is not None and wait > 0:
            time.sleep(wait)
        self.former = value, text, options
        try:
            if self.numbers:
                value = pack(value, labels=options.get("labels", False))
                value["meta"]["number"] = ", ".join(self.numbers)
            one = picture_rank(value, options.get("data_kind")) and getattr(value, "ndim", 0) == 2
            answer = show(value, label=text, options=self.colours if one and self.colours else None, **dict(self.options, **options))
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
        if self.answer and self.answer.get("lost"):
            answer["lost"] = self.answer["lost"]
        if self.answer and self.answer.get("dropped"):
            answer.update(dropped=self.answer["dropped"] + answer.get("dropped", 0),
                          dropped_why=answer.get("dropped_why") or self.answer["dropped_why"])
        self.last, self.answer = time.monotonic(), answer
        self.seen += text.startswith("step ") and not again

    def _show_other(self):
        """The last result when it is no picture: a table, a number or a graph in a window of its own beside the picture."""
        if self.other is None or self.answer is not None and self.answer.get("shown") is False:
            return None
        from fullseye_view_text import of_result
        (value, label), window = self.other, self.options["window"]
        kind = of_result(value)
        if kind is None:
            return None
        if window and self.answer is not None:
            window = "%s %s" % (str(self.answer.get("name") or window)[:32], kind)
        try:
            other = show(**{kind: value}, title=label, window=window, place=self.options["place"], screen=self.options["screen"], server=self.options["server"])
        except Exception:                                        # noqa: BLE001 - the numbers are in the answer of the processing
            return None
        self.missing = self.missing[:-1]
        return other

    def done(self):
        """The answer for the whole processing."""
        other = None
        if self.asked:
            self.now()
            other = self._show_other()
            if self.answer is not None and other and other.get("shown"):
                self.answer = Answer(self.answer, windows=other["windows"], result="%s: %s (%s)" % (other["window"], window_words(other), other["content"]))
        if self.answer is None:
            answer = other or Answer(shown=False, reason="; ".join(self.missing[:3]) or "nothing was computed")
        else:
            answer = Answer(self.answer)
            if self.every:
                answer["steps"] = self.seen
            if self.missing:
                there = answer.get("shown") and self.numbers
                answer["steps_without_picture"] = [m.replace("gives a number, no picture", "gives a number, it stands in the window")
                                                   if there else m for m in self.missing]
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
def window_data(window=None, server=None, exact=False):
    """``(value, facts)``: the numbers that were given to a window, at full depth (not the drawn pixels). A picture, points or a height
    map is an array; with colours or values, and for a mesh, it is a tuple: ``(vertices, faces)``, ``(points, colours)``. *exact*: only a
    window that is called precisely so."""
    import numpy as np

    reason = why_not()
    answer = None if reason else request({"do": "data", "owner": _owner(), "window": source_window(window) or window, "server": server,
                                          "exact": exact}, start=False, seconds=CHANGE_SECONDS)
    if answer is None:
        raise ValueError(("there is no window %s: no window is open" % window if window else "no window is open") + (": " + reason if reason else ""))
    arrays, body, at = [], answer.pop("body", b""), 0
    for dtype, shape in answer.pop("arrays"):
        arrays.append(np.frombuffer(body, np.dtype(dtype), math.prod(shape), at).reshape(shape).copy())
        at += arrays[-1].nbytes
    if len(arrays) > 1:
        return tuple(arrays), answer
    return (arrays[0].astype(bool) if answer.get("bool") else arrays[0]), answer


@_kind_keywords(sort="data_kind")
def window_image(window, data_kind="image", server=None, readable=os.path.isfile):
    """``(array, facts)``: the picture of a window as an input for an op: the same numbers as from the file that it was read from.

    *data_kind*: "image" (grey), "color" or "colorimage" (RGB), or "region".
    An unknown kind warns and falls back to grayscale. 未知の種は警告して濃淡画像を返す。
    ``facts["grey_from_colour"]`` is true when the window holds colour and grey was asked
    for. *readable* says whether the file may be read again; when it may not, or has changed, the numbers of the window are taken."""
    if type(data_kind) is not str or data_kind not in ("color", "image", "region"):
        import imgio

        data_kind = imgio._image_read_kind(data_kind, "window_image")
    array, facts = window_data(window, server)
    if array.ndim < 2:
        raise ValueError("the window %s holds no picture" % facts.get("window", window))
    path, colour, value = facts.get("file"), data_kind == "color", None
    if path and facts.get("stamp") and not path.lower().endswith(".npy") and readable(path):
        try:
            now = os.stat(path)
            if [now.st_size, now.st_mtime_ns] == facts["stamp"]:
                import imgio

                value = imgio.load(path, color=colour)
        except (OSError, ValueError):
            value = None
    if value is None:
        from fullseye_view_source import as_loaded
        value = as_loaded(array, colour)
    facts["grey_from_colour"] = array.ndim == 3 and not colour
    if data_kind == "region":
        import api
        api._warn_if_labels_are_lost(value, "window:%s" % (facts.get("window") or window))
        return (value > 0.5).astype(value.dtype), facts
    return value, facts


_SIZE = re.compile(r"[\d.,]+\s*(?:x\s*[\d.]+\s*)?(?:px|pixels?|pix|%|percent|mm|µm|um|nm|deg|°|ピクセル|画素|像素|픽셀)$|[\d.]+\s*x\s*[\d.]+$")


def no_size(text):
    """``ValueError`` when *text* is a size ("9 px", "3x3") that was meant for the op and not for a window."""
    if isinstance(text, str) and _SIZE.match(plain(text)):
        raise ValueError("window=%s reads like a size, not like a window. window names the window for the result (W2, or a word such as "
                         "after); a size belongs in the parameters of the op, for example size_px or a" % text)


def target(window, server=None, must=False):
    """Checks *window*, where a processing is asked to show its result, **before** anything is computed. ``ValueError`` when it is no
    window: a bare number, a size, or the number of a window that is not open (with *must* any window that is not open). Returns what to
    send."""
    if window is None:
        return None
    text = source_window(window) or window
    if isinstance(text, (int, float)) or plain(text).replace(".", "", 1).isdigit():
        raise ValueError("window=%s is only a number. For the window with this number write W%s; a size belongs in the parameters of the "
                         "op, for example size_px or a. Nothing was computed" % (text, plain(text).split(".")[0]))
    no_size(text)
    word = window_word(text)
    try:
        if must:
            raise ValueError
        good_name(word)
    except ValueError:                                           # it is called like a window that must be open
        if not why_not():
            try:
                found = request({"do": "windows", "owner": _owner(), "action": "list", "window": word, "server": server}, start=False,
                                seconds=LIST_SECONDS)
            except ViewError:
                return word                                      # it does not answer now: the result will say so
            except ValueError as exc:
                raise ValueError("%s. Nothing was computed" % exc) from None
            if found is None:
                raise ValueError("there is no window %s: no window is open. Nothing was computed" % word) from None
            if len(found["windows"]) == 1:
                return found["windows"][0]["window"]
    return word


def action_word(text):
    """The action meant by *text*: "move" is place, "arrange" is tile, "remove" is close; an unknown word comes back as it is ("hide" is
    unknown on purpose: whoever wants a window out of the way does not want to lose it)."""
    word = plain(text).replace("_", "-").replace(" ", "-")
    return {"move": "place", "resize": "place", "position": "place", "arrange": "tile", "side-by-side": "tile", "layout": "tile",
            "ls": "list", "get": "list", "info": "list", "status": "list", "remove": "close", "delete": "close",
            "quit": "close", "destroy": "close", "close-all": "close", "fit": "zoom", "turn": "zoom", "rotate": "zoom", "view": "zoom", "name": "rename",
            "raise": "front", "to-front": "front", "bring-to-front": "front", "foreground": "front", "focus": "front", "activate": "front",
            "export": "save", "write": "save", "command": "do", "tell": "do", "overlay": "overlays", "annotations": "overlays"}.get(word, word)


def windows(action=None, window=None, place=None, *, screen=None, zoom=None, at=None, area=None, view=None, yaw=None, pitch=None, pivot=None,
            name=None, path=None, what=None, on=None, everyone=False, server=None, pid=None, confirm=None):
    """List, move, arrange, zoom, rename and close the windows that ``show`` has opened in this conversation.

    ``windows()`` lists them with place, size and zoom, and the screens. ``windows("close", "before")`` closes one,
    ``windows("close", "all")`` all; ``windows("tile")`` puts all side by side; ``windows("place", "before", "left")`` moves one,
    ``windows("place", "before", (0, 0, 800, 600))`` with numbers; ``windows("front")`` brings a covered one to the front;
    ``windows("zoom", "main", zoom=4, at=(x, y))`` zooms.
    ``windows("zoom", "main", view="top")`` turns 3-D content. ``windows("before")`` gives the picture that the window shows, as an array.

    ``windows("pin", "W1")`` pins a window, when the person asks for it: new pictures still come into it, but it keeps its place and stays
    open, whatever is asked for here or with :func:`show`, also when the conversation ends. Only the person can unpin or close it
    (``W1.pinned=yes``). ``windows("front", "W1", on=True)`` keeps a window always in front of the others, ``on=False`` ends that
    (``W1.front=yes``). ``W1.marked`` is the point on which the person has
    clicked: that is what "here" means, also as ``at="here"``.

    ``windows("do", "features", what="where area > 200")`` does in the window what the person can do there with the mouse. Every kind has
    words of its own; a wrong one is answered with the list. Such a command never reads or writes a file: that is what ``save`` is for.

    ``windows("overlays", "W1", what="none")`` hides what the window lays over its content (mark, legend, scale bar ...), ``what="back"`` brings it back,
    ``what="legend off"`` hides one thing, ``what="tidy"`` leaves nothing but the content for a screenshot; without *what* it says what there is.

    Parameters
    ----------
    action : str, optional
        list, place, front, pin, tile, zoom, copy (to the clipboard, only when the person asks for it), save, rename, close, do or overlays; or the
        number or name of a window: then its picture is returned.
    window : str, optional
        Number (W2), name or a part of the title of a window, a place ("left") or "all". Not needed when only one is open.
    place, screen, zoom, at, area, view, pivot : optional
        As in :func:`show`; for 3-D also ``yaw`` and ``pitch`` in degrees.
    name : str, optional
        New name for ``rename``. ``windows("rename", "client", name="inspection A")`` names the whole conversation, in front of every number.
    path : str, optional
        File for ``save``: .png, .tif, .jpg for a picture; .csv, .tsv, .md or .png for a table; .txt, .md or .png for a text;
        a name with ``.ini`` for the list of the windows. ``result.seen.png`` is a picture as the window shows it, ``result.png`` only the original picture.
        A picture with its small windows (``insets`` of :func:`show`): ``.svg`` as seen, ``.html``, ``.docx`` and ``.pptx`` as a report with tables that
        can be changed, ``part.insets.json`` only the small windows, to be opened again on this picture.
    what : str, optional
        For ``copy``. Picture: "picture", "visible" (as seen in the window, with what is laid over it), "original" (without false colours) or "value"
        (of the marked pixel). Table: "cells" (Excel),
        "tsv", "table" (Word, PowerPoint), "markdown" or "csv". Text: "text" (with its colours), "plain" or "markdown". All of them:
        "picture", or "light" for a picture in light colours. For ``do``: the command, as text or as a list of words. For ``overlays``: see above.
    on : bool, optional
        For ``front``: always in front from now on, or no longer.
    everyone : bool, optional
        List the windows of the other conversations, too. They can be looked at in the list, never changed.
    pid, confirm : optional
        ``force-close`` previews the windows of a stalled viewer by PID. Ending the viewer requires the preview's confirmation token.
        停止中の PID を指定して窓を確認し、終了には確認結果のトークンを渡す。

    Returns
    -------
    Answer
        ``answer["windows"]`` lists the windows that are open now. ``str()`` of the list is an ini text with one section for the
        conversation (``W1=before - scene.png``, ``W1.place=0,0,1920,2064`` ...) and one for the screens.
    """
    if action is not None and action_word(action) == "force-close":
        if everyone or any(v is not None for v in (window, place, screen, zoom, at, area, view, yaw, pitch, pivot, name, path, what, on)):
            raise ValueError("force-close accepts only a PID and a confirmation token")
        return _force_close(pid, confirm, _owner(), server)
    if pid is not None or confirm is not None:
        raise ValueError("pid and confirm belong to force-close")
    window = [source_window(w) or w for w in window] if isinstance(window, (list, tuple)) else source_window(window) or window
    if action is not None:
        asked, action = action, action_word(action)
        alone = all(v is None for v in (window, place, screen, zoom, at, area, name, path, what, on)) and not everyone
        if alone and action in ACTIONS and action != "list" and not why_not():
            try:                                                 # a window that is really called "copy" or "front"
                return window_data(asked, exact=True)[0]
            except (ValueError, ViewError):
                pass
        if action == "unpin":                                    # the viewer says that only the person can do it
            action, on = "pin", False
        if action not in ACTIONS:
            if window is None and place is None:
                try:
                    return window_data(source_window(asked) or asked)[0]
                except ValueError as exc:
                    raise ValueError("%r is no action (%s) and no window: %s" % (asked, ", ".join(ACTIONS), exc)) from None
            raise ValueError("unknown action %r: use %s" % (action, ", ".join(ACTIONS)))
        if action == "rename":
            name = (good_client if isinstance(window, str) and plain(window) in CLIENT_WORDS else good_name)(name if name is not None else "")
    if on is not None and action not in ("front", "pin"):
        raise ValueError('on belongs to the action "front": windows("front", "W1", on=True)')
    if action == "do":
        if isinstance(what, (list, tuple)):
            what = [str(w) for w in what]
        if not what or not isinstance(what, (str, list)):
            raise ValueError('do needs a command for the window, for example what="find camera"; what="help" lists them')
        if sum(map(len, what)) > 20000:
            raise ValueError("this command is longer than 20,000 characters")
    if action == "overlays":
        what = _overlay_words(what)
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
              "zoom": zoom, "at": _plain(at), "area": _plain(area), "view": _plain(view), "yaw": yaw, "pitch": pitch, "pivot": _plain(pivot), "name": name,
              "path": path, "what": what, "server": server,
              "on": None if on is None else bool(on), "everyone": bool(everyone)}
    if action == "do":
        import fullseye_view_kinds as kinds
        if kinds._guarded():                                     # from the MCP server: the windows open the files of this table and no other
            header["files"] = kinds._file_table(what)
    reason = why_not()
    if reason:
        return Answer(windows=[], reason=reason)
    news = {}
    if "files" in header and kinds._may_name(what):              # an older process would open the names without the table: it is asked first
        viewer = request({"do": "windows", "owner": header["owner"], "action": "list", "server": server}, start=False, seconds=LIST_SECONDS)
        news = {k: viewer[k] for k in ("closed_by_person", "lost") if viewer and viewer.get(k)}               # told only once
        if viewer is not None and "files" not in ((viewer.get("viewer") or {}).get("can") or ()):
            raise ValueError("the open windows belong to an older version of Fullseye, which does not check the names of files in a command. Ask the person to "
                             "close them, then show the picture again%s" % (". News: %s" % news if news else ""))
    asks = action == "list" or all(v is None for v in (action, window, place, screen, zoom, at, area, view, yaw, pitch, pivot))
    key = header["owner"].get("key")                             # without a key no window can be told as the one of this caller
    stalled = list(_unresponsive(key, everyone)) if asks and key else []
    if stalled and not everyone:
        return Answer(windows=[], unknown=True, reason=NO_ANSWER, unresponsive=stalled)
    try:                                                         # the list tells the size of the screens, also before the first window
        answer = request(header, start=asks and not stalled, seconds=LIST_SECONDS if asks else CHANGE_SECONDS)
    except ViewError as exc:
        if not asks:
            raise
        return Answer(windows=[], unknown=True, reason=str(exc),
                      unresponsive=stalled or (list(_unresponsive(key, everyone)) if key else []))
    if answer is None:                                           # the viewer does not run: nothing is open
        named = window if isinstance(window, str) and plain(window) not in ("all", "*", "every", "everything") else None
        if named or action not in (None, "list", "close"):
            raise ValueError("there is no window %s: no window is open" % named if named else "no window is open")
        return Answer(windows=[], **({"unresponsive": stalled} if stalled else {}), **({"done": "no window was open"} if action == "close" else {}))
    return Answer({**news, **answer, **({"unresponsive": stalled} if stalled else {})})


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
    """The MCP server ends. Its windows stay for a while when the AI client goes on (it may start the server again), else they close at
    once (the viewer would notice it a second later)."""
    try:
        request({"do": "bye", "owner": _owner(), "server": server}, start=False, seconds=LIST_SECONDS)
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
    if facts.get("view"):                                        # 3-D: from where, and the point in the middle when it is not all of it
        zoom.update(view=facts["view"], at=",".join("%.15g" % v for v in facts["at"]) if facts.get("mode") == "free" and facts.get("at") else None, pivot=facts.get("pivot"))
    held = {key: "yes" for key in ("pinned", "front") if facts.get(key)}
    state = [text for key, text in (("preparing", "preparing"), ("minimized", "minimized"), ("moved_by_person", "moved by the person")) if facts.get(key)]
    if full:
        state += ["clicked last by the person"] if facts.get("clicked_last") else []
        rest = {"name": facts.get("name"), **held, "number": facts.get("number"), "file": facts.get("file"), "kind": facts.get("kind"), **numbers, **zoom, "data": facts.get("data") or facts.get("content") or " ".join(filter(None, ("x".join(map(str, facts.get("picture") or ())), facts.get("type")))),
                "note": facts.get("note"),
                "source": facts.get("source") if facts.get("source") != facts.get("file") else None, "result": facts.get("result")}
        rest["sort"] = facts.get("sort")
        rest.update(overlays=",".join(facts.get("overlays", ())), hidden=",".join(facts.get("hidden", ())), tidy="yes" if facts.get("tidy") else None)
        mark = facts.get("marked") or {}
        rest.update(marked=",".join(map(str, mark.get("area") or mark.get("point") or ())), value=mark.get("value"), selected=mark.get("words"),
                    **{"labels": ",".join(map(str, mark.get("labels", ()))), "labels_by": mark.get("by"),
                       "frame": ",".join(map(str, mark.get("frame", ()))), "frame_rule": mark.get("frame_rule"),
                       "clicked": ",".join(map(str, mark["clicked"]["point"])) if mark.get("clicked") else None,
                       "clicked_labels": ",".join(map(str, mark["clicked"]["labels"])) if mark.get("clicked") else None})
    else:
        rest = {**held, "number": facts.get("number"), **(numbers if facts.get("changed") or state else {}),
                **(zoom if facts.get("changed") else {})}
    rest["state"] = ", ".join(state)
    number = facts["window"]
    return ["%s=%s" % (number, window_words(facts))] + ["%s.%s=%s" % (number, k, one_line(v)) for k, v in rest.items() if v not in (None, "")]


def list_text(answer):
    """The list of the windows as an ini text: a section for the conversation (or for each of them), one for the screens and one for Fullseye.

    ``configparser.ConfigParser(interpolation=None, delimiters=("=",))`` with ``optionxform = str`` reads it back.
    """
    lines = ["; closed by the person: %s" % one_line(", ".join(answer["closed_by_person"]))] if answer.get("closed_by_person") else []
    lines += ["; " + one_line(lost_text(answer))] if answer.get("lost") else []
    clients = answer["clients"] if "clients" in answer else [answer]
    for client in clients:
        lines += ["[%s]" % client["client"]] + [line for facts in client["windows"] for line in window_lines(facts)]
    if not any(client["windows"] for client in clients) and not answer.get("unresponsive"):
        lines.append("; no window is open")
    lines.append("[screens]")
    for screen in answer["screens"]:
        number = "screen%d" % screen["number"]
        lines += ["%s=%d,%d,%d,%d" % (number, screen["x"], screen["y"], screen["width"], screen["height"]),
                  "%s.free=%s" % (number, ",".join(map(str, screen["free"]))), "%s.scaling_percent=%g" % (number, screen["scaling"] * 100)]
        lines += ["%s.main=yes" % number] if screen["main"] else []
    viewer = answer.get("viewer") or {}
    lines += ["[fullseye]", "version=%s" % viewer.get("version", version()), "kinds=%s" % ",".join(viewer.get("kinds") or KINDS)]
    lines.extend("; " + line for line in _unresponsive_lines(answer))
    return "\n".join(lines)


def lost_text(answer):
    """What is said once to every conversation after the viewer process has ended unexpectedly."""
    return ("The program that held the windows has ended unexpectedly. These windows are gone: %s. Show the pictures again; "
            "the numbers go on, and no old number stands for a new picture" % ", ".join(answer["lost"]))


def _talk_lines(clients):
    """会話ごとに影響を受ける窓。 / Affected windows grouped by conversation."""
    return ["%s: %s" % (one_line(client["client"]), ", ".join("%s: %s" % (w["window"], one_line(w["name"])) for w in client["windows"])
                        or "no windows recorded")
            for client in clients]


def _unresponsive_lines(answer):
    """一覧に停止時刻と確認方法を表示する。 / Show the stalled time and how to preview recovery."""
    lines = []
    for viewer in answer.get("unresponsive", ()):
        pid = viewer["pid"]
        lines.append("Viewer PID %d does not answer since %d s (%s)." % (pid, viewer["seconds"], viewer.get("status", NO_ACTIVITY)))
        lines.append("Preview with fullseye windows force-close %d" % pid)
        lines.extend(_talk_lines(viewer["clients"]))
    return lines


_RAW = re.compile(r"(?<![\w(])[ab]=(?!0\.50*(?!\d))\d")        # "canny a=0.6", but not "median 9 px (a=0.8)" nor a value nobody chose (0.5)


def sentence(answer):
    """The answer in words: shown or not, why, where the file is. Below it the windows that are open now, as in the list."""
    if "screens" in answer:
        return list_text(answer)
    if "force_close" in answer:
        result = answer["force_close"]
        lines = ["Closed viewer PID %d and the windows listed below." % result["pid"] if result["closed"]
                 else "Force-closing viewer PID %d will close the windows listed below." % result["pid"]]
        lines.extend(_talk_lines(result["clients"]) or ["No windows were recorded."])
        if not result["closed"]:
            lines.append("Confirm on request with fullseye windows force-close %d --confirm %s" % (result["pid"], result["confirm"]))
        return "\n".join(lines)
    text = [lost_text(answer) + "."] if answer.get("lost") else []
    size = " (%d x %d, %s)" % (*answer["picture"], answer["type"]) if answer.get("picture") else " (%s)" % answer["content"] if answer.get("content") else ""
    size = " (%s)" % answer["data"] if answer.get("data") else size
    if "shown" in answer:
        if answer["shown"]:
            text.append(("shown in window %s: %s%s." if answer["shown"] is True else "window %s: %s%s is opening, the picture comes in a moment.")
                        % (answer.get("window", ""), window_words({"name": answer.get("name"), "title": answer.get("title")}), size))
            if answer.get("steps"):
                text.append("%d step%s; the arrow keys and the strip in the window go through the pictures."
                            % (answer["steps"], "" if answer["steps"] == 1 else "s"))
        else:
            where = ("; %s" % answer["hint"] if answer.get("hint") else "; the file is %s" % answer["file"] if answer.get("file")
                     else '; save it with fullseye.write_image("result.png", image)' if answer.get("picture")
                     else "; write it into the conversation instead" if answer.get("content") else "")
            text.append("not shown: %s%s." % (answer.get("reason"), where))
        if answer.get("covered"):
            text.append('Another window covers it; the action "front" of the window tool brings it to the front.')
        if answer.get("note"):
            text.append(answer["note"][:1].upper() + answer["note"][1:] + ".")
        if answer.get("remark"):
            text.append("Not done: %s." % answer["remark"])
        if answer.get("state_warning"):
            text.append(answer["state_warning"] + ".")
        if answer.get("dropped"):
            text.append("%s no longer in this window: %s." % (
                "The oldest picture is" if answer["dropped"] == 1 else "The oldest %d pictures are" % answer["dropped"], answer["dropped_why"]))
        if _RAW.search(str(answer.get("title") or "") + " " + str(answer.get("label") or "")):
            text.append("a and b are settings from 0 to 1 here; their value in real units is not known for this op.")
        if answer.get("result"):
            text.append("The result is in window %s." % answer["result"])
        if answer.get("steps_without_picture"):
            text.append("Without a picture: %s." % "; ".join(answer["steps_without_picture"][:5]))
    elif answer.get("reason"):
        text.append("%s: %s." % ("the list cannot be read now" if answer.get("unknown") else "no windows", answer["reason"]))
    elif answer.get("done"):
        text.append(answer["done"] + ".")
    if answer.get("left_pinned"):
        text.append("Neither moved nor closed, because it is pinned: %s. Only the person can unpin or close it."
                    % ", ".join(answer["left_pinned"]))
    if answer.get("placed_by_system"):
        text.append("Under Wayland the system decides where a window goes.")
    if answer.get("closed_by_person"):
        text.append("Closed by the person: %s." % ", ".join(answer["closed_by_person"]))
    open_now = answer.get("windows")
    if open_now == [] and not (answer.get("reason") or answer.get("unresponsive")):
        text.append("No window is open now.")
    lines = [" ".join(text)]
    if open_now:
        lines += ["[%s]" % answer.get("client", "windows")] + [line for facts in open_now for line in window_lines(facts, full=False)]
    lines.extend(_unresponsive_lines(answer))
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


def add_colour_options(parser):
    """``--lut`` and ``--range``: false colours with a bar beside the picture. The numbers stay as they are."""
    parser.add_argument("--lut", metavar="NAME", help="false colours: viridis, cividis, inferno, gray (even steps), turbo (vivid), coolwarm (around zero), "
                        "twilight (angles) or auto")
    parser.add_argument("--range", metavar="LOW,HIGH", help="values at the two ends of the colours: 0,2.5 or percentiles 2%%,98%%")


def show_parser(prog="fullseye show"):
    import argparse
    parser = argparse.ArgumentParser(prog=prog, description="Show a picture, a text, a table, a number or a graph in a window. The command returns at once; the window stays, "
                                     "and closes by itself when the terminal or the AI client is closed.",
                                     epilog="More windows: fullseye windows (list, place, front, pin, tile, zoom, copy, save, rename, close).")
    parser.add_argument("files", nargs="*", metavar="FILE", help="PNG, JPEG, BMP, TIFF, WebP, GIF, NPY; CSV; MD, TXT, LOG; in 3-D: "
                        "PLY, OBJ, STL, OFF, XYZ, PCD, LAS, GLB ...; several files: side by side")
    parser.add_argument("--title", help="title of the window")
    add_show_options(parser)
    parser.add_argument("--zoom", help="fit, 1:1 or a factor such as 4")
    parser.add_argument("--at", metavar="X,Y", help="position in the picture that comes to the middle")
    parser.add_argument("--area", metavar="X,Y,W,H", help="part of the picture to show")
    parser.add_argument("--labels", nargs="?", type=lambda text: text or True, const=True, default=False, metavar="3,7",
                        help="whole numbers are names of objects: one colour each; with numbers: the table of features, with these regions only")
    parser.add_argument("--kind", metavar="KIND", help="what it is, when the value or the file does not say it: %s; 3-D also as points, mesh, "
                        "height, depth, volume" % ", ".join(KINDS))
    parser.add_argument("--features", metavar="NAMES", help="table of features: which ones, area,circularity,mean or a set: overview, shape, position, grey, moments, all")
    parser.add_argument("--numbers", choices=("auto", "on", "off"), help="table of features: the numbers of the regions in the picture")
    parser.add_argument("--sort", metavar="COLUMN:desc", help="table of features: the order of the rows, area:desc or area:desc,rect_length:asc")
    parser.add_argument("--overlays", metavar="WORDS", help='what is laid over the content (legend, scale bar, mark, numbers ...): none, all, tidy (for a screenshot) '
                        'or names such as "legend off"')
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="an option of this kind; may be repeated")
    from fullseye_view3d import OPTIONS
    add_colour_options(parser)
    for name in ("view", "up", "spacing", "exaggerate", "origin"):
        parser.add_argument("--" + name, metavar="...", help="3-D: " + OPTIONS[name])
    parser.add_argument("--json", action="store_true", help="answer as JSON")
    from fullseye_view_text import add_arguments
    add_arguments(parser)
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


def _side_by_side(names, screen=None):
    """Arrange the windows *names* that a command has just opened together with those that stood there before, so that none is covered."""
    return request({"do": "windows", "owner": _owner(), "action": "tile", "window": names, "screen": screen, "join": True}, start=False,
                   seconds=CHANGE_SECONDS) or {}


def _labels_apart(argv):
    """``--labels`` stands alone or before numbers (3,7): a file name after it does not belong to it."""
    out = []
    for word in argv:
        if out and out[-1] == "--labels=" and re.fullmatch(r"\d+(,\d+)*", word):
            out[-1] += word
        else:
            out.append("--labels=" if word == "--labels" else word)
    return out


def cli_show(argv, prog="fullseye show"):
    """``fullseye show FILE``: exit code 0 = on the screen, 1 = not shown (the reason is printed), 2 = wrong file or option."""
    args = show_parser(prog).parse_args(_labels_apart(argv))
    several = len(args.files) > 1
    answer, names, good = None, [], True
    try:
        from fullseye_view_text import from_arguments
        from fullseye_view_kinds import settings
        words = from_arguments(args)
        if not words and not args.files:
            raise ValueError("show what? fullseye show FILE, or --text, --table, --number, --graph (see fullseye show --help)")
        x = words.pop("x", None)                                 # the column for the horizontal axis of a graph
        for file in args.files or [x]:
            name = args.window
            if several:
                name = _name_of(file, names)
                names.append(name)
            answer = show(file, args.title, window=name, place=None if several else args.place, screen=args.screen, zoom=args.zoom, at=args.at,
                          area=args.area, labels=args.labels, kind=args.kind or ("features" if args.features else None),
                          **{**{k: getattr(args, k) for k in ("view", "up", "spacing", "exaggerate", "origin", "lut", "range")}, "order": args.sort, "numbers": args.numbers, "overlays": args.overlays, **({"columns": args.features} if args.features else {}), **settings(args.set), **words})
            good = good and bool(answer)
        if several and good:
            answer = Answer(answer, **{k: v for k, v in _side_by_side(names, args.screen).items() if k != "done"})
    except (OSError, ValueError, TypeError) as exc:
        return _fail(prog, exc)
    _print(answer, args.json)
    return 0 if good else 1


def windows_parser(prog="fullseye windows"):
    import argparse

    from fsi18n import get_language
    from fullseye_view_words import ABOUT

    help_words = ABOUT["windows"][3]
    parser = argparse.ArgumentParser(
        prog=prog, description=help_words.get(get_language(), help_words["en"]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples\n  fullseye windows                       list the windows and the screens\n"
               "  fullseye windows place before left     move one (also: x,y,width,height)\n"
               "  fullseye windows front before          bring one to the front\n"
               "  fullseye windows front before on       keep it always in front (off: no longer)\n"
               "  fullseye windows pin before            it keeps its place and stays open; only the person can unpin or close it\n"
               "  fullseye windows tile                  all side by side\n"
               "  fullseye windows zoom main 4 --at 120,80\n"
               "  fullseye windows zoom main --view top  turn 3-D content (oblique, front, left ..., or 30,20)\n"
               "  fullseye windows save main out.png     a table also as .csv, a text as .md or .txt\n"
               "  fullseye windows save list.ini         the list of the windows as a file\n"
               "  fullseye windows copy table tsv        or: cells (Excel), table (Word), text, plain, picture, light\n"
               "  fullseye windows do plan find camera   what the mouse can do in a diagram, a chart, a lens ... (do plan help lists it)\n"
               "  fullseye windows overlays W1 none      hide what is laid over the content (back, all, tidy, legend off ...)\n"
               "  fullseye windows rename W2 result\n"
               "  fullseye windows close before          or: close all (pinned windows stay)\n"
               "  fullseye windows force-close PID       preview the windows of an unresponsive viewer\n"
               "  fullseye windows force-close PID --confirm TOKEN   end that viewer when requested")
    parser.add_argument("action", nargs="?", metavar="ACTION", help=", ".join(ACTIONS))
    parser.add_argument("words", nargs="*", metavar="NAME", help='number (W2) or name of the window, "all" for every one; then the place, zoom, file or new name')
    parser.add_argument("--place", metavar="PLACE", help=PLACE_HELP)
    parser.add_argument("--screen", type=int, metavar="N", help="number of the screen")
    parser.add_argument("--zoom", help="fit, 1:1 or a factor such as 4")
    parser.add_argument("--at", metavar="X,Y", help="position in the picture that comes to the middle; here = the mark of the person")
    parser.add_argument("--area", metavar="X,Y,W,H", help="part of the picture to show")
    parser.add_argument("--view", metavar="VIEW", help="3-D: oblique, front, back, left, right, top, bottom, or yaw,pitch[,roll] in degrees")
    parser.add_argument("--pivot", metavar="POINT", help="3-D: turn around view (what is seen in the middle), object, origin, mark or x,y,z")
    parser.add_argument("--all", action="store_true", help="list the windows of the other conversations, too")
    parser.add_argument("--confirm", metavar="TOKEN", help="confirmation token from a force-close preview")
    parser.add_argument("--json", action="store_true", help="answer as JSON")
    return parser


def cli_windows(argv, prog="fullseye windows"):
    """``fullseye windows [ACTION] [NAME] ...``."""
    args = windows_parser(prog).parse_args(argv)
    words, action = list(args.words), (args.action or "list").lower()
    name = path = new = on = what = None
    place, zoom = args.place, args.zoom
    pid = None
    try:
        if action == "force-close":
            if len(words) != 1 or re.fullmatch(r"[0-9]{1,10}", words[0]) is None:
                raise ValueError("use force-close PID to preview, then force-close PID --confirm TOKEN")
            pid = int(words[0])
        elif action in ("place", "move", "resize"):
            name = words.pop(0) if len(words) > 1 or (words and place) else None
            place = place or (",".join(words) if words else None)
        elif action == "zoom":
            name = words.pop(0) if len(words) > 1 or (words and (zoom or args.at or args.area or args.view)) else None
            zoom = zoom or (words[0] if words else None)
        elif action == "save":
            path = words.pop() if words else None
            name = words[0] if words else None
        elif action == "rename":
            new = " ".join(words[1:]) if len(words) > 1 else "".join(words)
            name = words[0] if len(words) > 1 else None
        elif action in ("do", "command", "tell"):                # do NAME WORDS...; one word: the only window
            name = words.pop(0) if len(words) > 1 else None
            what = words[0] if len(words) == 1 else words        # in quotation marks it comes as one piece
        elif action_word(action) == "overlays":                  # overlays NAME WORDS...; without a name: the only window
            from fullseye_view_overlays import read
            try:
                read(words[:1])
            except ValueError:
                name = words.pop(0) if words else None
            what = " ".join(words) or None
        elif action == "copy" and len(words) > 1:                # copy NAME cells
            name, what = words[0], " ".join(words[1:])
        elif action in ("tile", "arrange"):
            name = words or None
        else:
            if action_word(action) == "front" and words and words[-1].lower() in ("on", "off"):
                on = words.pop().lower() == "on"
            name = words[0] if words else None
            if len(words) > 1:
                raise ValueError("one name or all, not %d names" % len(words))
        if action_word(action) not in (*ACTIONS, "unpin"):
            raise ValueError("unknown action %r: use %s" % (action, ", ".join(ACTIONS)))
        answer = windows(action, name, place, screen=args.screen, zoom=zoom, at=args.at, area=args.area, view=args.view, pivot=args.pivot, name=new, path=path, on=on, what=what,
                         everyone=args.all, pid=pid, confirm=args.confirm)
    except (OSError, ValueError, TypeError, ViewError) as exc:
        return _fail(prog, exc)
    _print(answer, args.json)
    return 1 if answer.get("reason") else 0


def cli(argv):
    """The commands of this module: ``show``, ``view`` (a second name), ``windows`` and ``chart``. ``None`` when *argv* is another command."""
    if argv[:1] in (["show"], ["view"]):
        return cli_show(argv[1:], "fullseye " + argv[0])
    if argv[:1] == ["windows"]:
        return cli_windows(argv[1:])
    if argv[:1] == ["chart"]:
        import fullseye_view_chart_model
        return fullseye_view_chart_model.cli(argv[1:])
    return None


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:] or ["show", "--help"]) or 0)
