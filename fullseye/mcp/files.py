# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Open files only inside the open folders (roots) / 開けてあるフォルダ(根)の中のファイルだけを開く。

Every file that the MCP server reads by a name from outside goes through :func:`open_inside`. Three rules hold:

1. A name is compared with the roots as text before the system sees it. A network name (``//server/share``) outside the roots is
   therefore never looked up, whether it comes from the caller or from a link.
2. A link is read, never followed by the system. Its target is checked like a new name. On Windows one call opens the file relative
   to the folder and fails at any link (``OBJ_DONT_REPARSE``), so a name that turns into a link in between is not followed either.
3. The opened file itself must be under a root.

名前は OS に渡す前に字面で根と比べる。リンクは OS にたどらせず、読んだ先を新しい名前として検査する。最後に、開いた物の場所を確かめる。

Limits: a root on a network drive, and POSIX, use an ordinary open. The opened file is still checked before anything is read.
ネットワークドライブ上の根と POSIX では普通に開き、読む前に開いた物の場所を確かめる。
"""
from __future__ import annotations

import os
import stat
import struct
import sys

_MAX_LINKS = 40
_NAME_SURROGATE = 0x20000000                       # the tag bit of links; cloud files do not have it / リンクの札だけが持つ印


class Refused(ValueError):
    """Why a file is not opened / 開かない理由。

    ``reason``: invalid, network, outside, link_outside, link_kind, links, missing, unreadable, not_file, moved."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _Reparse(Exception):
    """A component of the name is a link or carries another tag / 途中にリンクなどの札がある。"""


def is_network(path: str) -> bool:
    """``//server/share`` in any spelling, device names included / ネットワークの名前(装置の名前も含む)か。"""
    return path.replace("\\", "/").startswith("//")


def within(path: str, root: str) -> bool:
    """Compare as text only / 字面だけで比べる。"""
    root, path = os.path.normcase(root), os.path.normcase(path)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def _plain(path: str) -> str:
    r"""``\\?\C:\x`` and ``\??\C:\x`` as ``C:\x``, the UNC form as ``\\server\share`` / 拡張の書き方を普通の書き方に。"""
    if os.name == "nt" and path[:4] in ("\\\\?\\", "\\??\\"):
        if path[4:8].upper() == "UNC\\":
            return "\\\\" + path[8:]
        if path[5:7] == ":\\":
            return path[4:]
        return "\\\\?\\" + path[4:]
    return path


def _root_of(path: str, roots) -> str | None:
    return next((root for root in roots if within(path, root)), None)


def _respell(path: str, roots, spelled) -> str:
    """Rewrite a path under a root as the user spelled it / 利用者が書いた根の綴りを実体の根に直す。"""
    if _root_of(path, roots) is None:
        for name, real in spelled:
            if within(path, name):
                return os.path.normpath(os.path.join(real, os.path.relpath(path, name)))
    return path


# ---- Windows ------------------------------------------------------------------------------------------------------------------ #
_MISSING = {0xC0000033, 0xC0000034, 0xC000003A, 0xC0000039, 0xC000003B, 0xC0000103, 0xC00000BA}
_REPARSE = {0xC000050B, 0xC0000279}
_LINK, _FOLDER, _FILE, _THROUGH = "link", "folder", "file", "through"


def _api():
    import ctypes
    from ctypes import wintypes

    kernel, ntdll = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll")
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                   wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    kernel.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    kernel.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    kernel.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID,
                                       wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    ntdll.NtCreateFile.argtypes = [wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID,
                                   wintypes.ULONG, wintypes.ULONG, wintypes.ULONG, wintypes.ULONG, wintypes.LPVOID, wintypes.ULONG]
    ntdll.NtCreateFile.restype = wintypes.ULONG
    return ctypes, wintypes, kernel, ntdll


class _Handles:
    """The Windows handles of one look-up, closed together / 1 回の探索で開いたハンドル。まとめて閉じる。"""

    def __init__(self):
        self.ctypes, self.types, self.kernel, self.ntdll = _api()
        self.open: list[int] = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        for handle in self.open:
            self.kernel.CloseHandle(handle)

    def folder(self, path: str) -> int:
        """Open a folder that is a root or a drive / 根かドライブを開く。"""
        handle = self.kernel.CreateFileW("\\\\?\\" + path, 0x80, 7, None, 3, 0x02000000, None)
        if handle in (None, self.types.HANDLE(-1).value):
            raise Refused("missing")
        self.open.append(handle)
        return handle

    def under(self, folder: int, parts: list[str], how: str) -> int:
        """Open ``parts`` below an open folder without following a link / 開いたフォルダの下を、リンクをたどらずに開く。"""
        c, t = self.ctypes, self.types

        class Text(c.Structure):
            _fields_ = [("length", t.USHORT), ("maximum", t.USHORT), ("buffer", c.c_void_p)]

        class Attributes(c.Structure):
            _fields_ = [("length", t.ULONG), ("folder", t.HANDLE), ("name", c.POINTER(Text)), ("flags", t.ULONG),
                        ("security", c.c_void_p), ("quality", c.c_void_p)]

        name = "\\".join(parts)
        buffer = c.create_unicode_buffer(name)
        size = 2 * (len(buffer) - 1)
        if size > 65532:
            raise Refused("invalid")
        text = Text(size, size, c.addressof(buffer))
        # 0x40 = ignore case, 0x1000 = OBJ_DONT_REPARSE
        attributes = Attributes(c.sizeof(Attributes), folder, c.pointer(text), 0x40 | (0 if how == _THROUGH else 0x1000), None, None)
        handle, status_block = t.HANDLE(), (c.c_size_t * 2)()
        # Reading shares with readers and writers, not with a rename / 読む間は、名前を替えたり消したりさせない
        access = 0x80000000 | 0x100000 if how == _FILE else 0x80 | 0x100000
        options = 0x20 | {_LINK: 0x200000, _FOLDER: 0x1, _FILE: 0x40, _THROUGH: 0}[how]
        status = self.ntdll.NtCreateFile(c.byref(handle), access, c.byref(attributes), c.byref(status_block), None, 0,
                                         3 if how == _FILE else 7, 1, options, None, 0)
        if status in _REPARSE:
            raise _Reparse
        if status:
            raise Refused("missing" if status in _MISSING else "unreadable")
        self.open.append(handle.value)
        return handle.value

    def location(self, handle: int) -> str | None:
        buffer = self.ctypes.create_unicode_buffer(32768)
        size = self.kernel.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 0)
        return _plain(buffer.value) if 0 < size < len(buffer) else None

    def tag(self, handle: int) -> int:
        """The reparse tag, or 0 / 札。無ければ 0。"""
        values = (self.types.DWORD * 2)()
        if not self.kernel.GetFileInformationByHandleEx(handle, 9, values, 8):
            raise Refused("unreadable")
        return values[1] if values[0] & stat.FILE_ATTRIBUTE_REPARSE_POINT else 0

    def target(self, handle: int) -> str | None:
        """Where a link leads, or None for a disk mounted in a folder / リンクの先。フォルダに付けたディスクなら None。"""
        raw, size = self.ctypes.create_string_buffer(16384), self.types.DWORD()
        if not self.kernel.DeviceIoControl(handle, 0x900A8, None, 0, raw, len(raw), self.ctypes.byref(size), None):
            raise Refused("unreadable")
        kind, _length, _reserved, offset, length = struct.unpack_from("<IHHHH", raw.raw)
        if kind not in (0xA000000C, 0xA0000003):                       # symbolic link, junction
            raise Refused("link_kind")
        start = offset + (20 if kind == 0xA000000C else 16)
        name = raw.raw[start:start + length].decode("utf-16-le", "surrogatepass")
        return None if name.startswith("\\??\\Volume{") else _plain(name)

    def first_link(self, folder: int, parts: list[str]):
        """``(index, target)`` of the first link, or ``(None, (folder, rest))`` to open from / 最初のリンク。無ければ開く起点。"""
        done = 0
        for i in range(len(parts)):
            try:
                handle = self.under(folder, parts[done:i + 1], _LINK)
            except Refused as exc:
                if exc.reason == "missing":                            # the rest does not exist, so it holds no link
                    break
                raise
            tag = self.tag(handle)
            target = self.target(handle) if tag & _NAME_SURROGATE else None
            if target is not None:
                return i, target
            if tag:                                                    # a cloud file or a mounted disk: the system must open it
                folder, done = self.under(folder, parts[done:i + 1], _THROUGH), i + 1
        return None, (folder, parts[done:])


# ---- one step of the look-up --------------------------------------------------------------------------------------------------- #
def _handle_relative(root: str) -> bool:
    """Whether the strict Windows open applies / Windows の厳しい開き方を使えるか(Windows 10 1607 以降、手元のディスク)。"""
    return os.name == "nt" and not is_network(root) and sys.getwindowsversion().build >= 14393


def _first_link(root: str, parts: list[str]):
    """``(index, target)`` of the first link below *root*, or None / 根の下の最初のリンク。"""
    if _handle_relative(root):
        with _Handles() as handles:
            index, target = handles.first_link(handles.folder(root), parts)
        return None if index is None else (index, target)
    current = root
    for i, part in enumerate(parts):
        current = os.path.join(current, part)
        try:
            info = os.lstat(current)
            if is_link(info):
                return i, _plain(os.readlink(current))
        except ValueError:
            raise Refused("link_kind") from None
        except OSError:
            return None
    return None


def is_link(info) -> bool:
    """Tell links from other reparse points, such as cloud files / リンクとクラウド同期などの札を分ける。"""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT and getattr(info, "st_reparse_tag", 0) & _NAME_SURROGATE)


def _real_folder(path: str) -> str:
    """The same file with the real location of its folder: a link or a short name that leads into a root / 入れ物の実際の場所で書き直す。"""
    folder, name = os.path.split(path)
    if os.name != "nt" or sys.getwindowsversion().build < 14393:
        return os.path.join(os.path.realpath(folder), name)
    for _ in range(_MAX_LINKS):
        if is_network(folder):
            raise Refused("network")
        drive, tail = os.path.splitdrive(folder)
        parts = [part for part in tail.split("\\") if part]
        with _Handles() as handles:
            base = handles.folder(drive + "\\")
            try:
                location = handles.location(handles.under(base, parts, _FOLDER) if parts else base)
                return os.path.join(location or folder, name)
            except _Reparse:
                index, target = handles.first_link(base, parts)
                if index is None:
                    start, rest = target
                    location = handles.location(handles.under(start, rest, _FOLDER) if rest else start)
                    return os.path.join(location or folder, name)
        folder = os.path.abspath(os.path.join(drive + "\\", *parts[:index], target, *parts[index + 1:]))
    raise Refused("links")


def _names(path: str, roots) -> list[str]:
    """Absolute spellings to try, checked as text / 試す絶対パス。字面の検査つき。"""
    path = _plain(path)
    drive, tail = os.path.splitdrive(path)
    if not path.strip() or "\0" in path or len(path) > 32000 or os.name == "nt" and (
            drive and not os.path.isabs(path) or not is_network(path) and ":" in tail):
        raise Refused("invalid")
    if is_network(path) and os.name != "nt":
        path = "/" + path.lstrip("/") if _root_of("/" + path.lstrip("/"), roots) else path
        if is_network(path):
            raise Refused("network")
    return [os.path.abspath(path)] if os.path.isabs(path) else [os.path.abspath(os.path.join(root, path)) for root in roots]


def _under_root(path: str, roots, spelled) -> tuple[str, str]:
    """``(path, root)`` of a name under a root / 根の下の名前とその根。"""
    path = _respell(path, roots, spelled)
    root = _root_of(path, roots)
    if root is None:
        if is_network(path):
            raise Refused("invalid" if path.startswith("\\\\.\\") else "network")
        try:
            path = _respell(_real_folder(path), roots, spelled)
        except (Refused, OSError, ValueError) as exc:
            raise Refused("network" if getattr(exc, "reason", "") == "network" else "outside") from None
        root = _root_of(path, roots)
        if root is None:
            raise Refused("outside")
    return path, root


def _follow(path: str, root: str, found, roots, spelled) -> tuple[str, str]:
    """The name after one link, which must stay under a root / リンク 1 つの先の名前。根の下でなければ断る。"""
    index, target = found
    parts = os.path.relpath(path, root).split(os.sep)
    path = os.path.join(root, *parts[:index], target, *parts[index + 1:])
    if is_network(target) and _root_of(os.path.normpath(path), roots) is None:
        raise Refused("network")
    path = _respell(os.path.abspath(path), roots, spelled)
    root = _root_of(path, roots)
    if root is None:
        raise Refused("link_outside")
    return path, root


def locate(path: str, roots, spelled=()) -> str:
    """The link-free name of *path* under a root; the file need not exist / リンクを含まない、根の下の名前。無いファイルでもよい。"""
    path, root = _under_root(_names(path, roots)[0], roots, spelled)
    for _ in range(_MAX_LINKS):
        parts = os.path.relpath(path, root).split(os.sep)
        found = _first_link(root, parts) if parts != [os.curdir] else None
        if found is None:
            return path
        path, root = _follow(path, root, found, roots, spelled)
    raise Refused("links")


# ---- open ---------------------------------------------------------------------------------------------------------------------- #
def _open_strict(path: str, root: str):
    """``(stream, None)``, or ``(None, link)`` / 開いた物か、途中のリンク。"""
    import msvcrt

    parts = os.path.relpath(path, root).split(os.sep)
    with _Handles() as handles:
        base = handles.folder(root)
        try:
            handle = handles.under(base, parts, _FILE)
        except _Reparse:
            index, found = handles.first_link(base, parts)
            if index is not None:
                return None, (index, found)
            base, rest = found
            try:                                                       # an empty name opens the same file again, now for reading
                handle = handles.under(base, rest or [""], _FILE)
            except _Reparse:
                raise Refused("moved") from None
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        handles.open.remove(handle)                                    # the descriptor owns it now
    return os.fdopen(descriptor, "rb"), None


def _open_plain(path: str, root: str):
    """The same with an ordinary open / 普通の開き方。"""
    found = _first_link(root, os.path.relpath(path, root).split(os.sep))
    if found is not None:
        return None, found
    flags = os.O_RDONLY
    for name in ("O_BINARY", "O_NONBLOCK", "O_CLOEXEC", "O_NOFOLLOW"):
        flags |= getattr(os, name, 0)
    try:
        return os.fdopen(os.open(path, flags), "rb"), None
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        raise Refused("missing") from None
    except OSError:
        raise Refused("missing" if os.path.isdir(path) else "unreadable") from None


def opened_path(stream) -> str | None:
    """Where an open file really is, or None if the system cannot tell / 開いたファイルの実際の場所。分からなければ None。"""
    if os.name == "nt":
        import msvcrt

        with _Handles() as handles:
            return handles.location(msvcrt.get_osfhandle(stream.fileno()))
    if os.path.isdir("/proc/self/fd"):
        return os.readlink("/proc/self/fd/%d" % stream.fileno())
    try:
        import fcntl

        raw = fcntl.fcntl(stream.fileno(), getattr(fcntl, "F_GETPATH", 50), bytes(1024))
        return os.fsdecode(raw.split(b"\0", 1)[0])
    except (ImportError, OSError):
        return None


def _open_one(path: str, roots, spelled):
    path, root = _under_root(path, roots, spelled)
    for _ in range(_MAX_LINKS):
        if path == root:
            raise Refused("missing")
        strict = _handle_relative(root)
        stream, found = (_open_strict if strict else _open_plain)(path, root)
        if stream is not None:
            break
        path, root = _follow(path, root, found, roots, spelled)
    else:
        raise Refused("links")
    try:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise Refused("not_file")
        location = opened_path(stream)
        if location is None:                                           # some RAM disks: the strict open already vouches for the name
            location = path if strict else os.path.realpath(path)
        if _root_of(location, roots) is None:
            raise Refused("moved")
    except BaseException:
        stream.close()
        raise
    return stream, location


def open_inside(path: str, roots, spelled=()):
    """Open a regular file under one of the *roots* for reading: ``(stream, real path)``, or :class:`Refused`.

    根の中の普通のファイルを読むために開く。

    ``roots`` holds real paths, ``spelled`` pairs ``(as the user wrote it, real path)``. A relative *path* is tried below each root.
    Close the stream when the reading is done; until then Windows keeps the file and its folders in place."""
    worst = Refused("outside")
    for name in _names(path, roots):
        try:
            return _open_one(name, roots, spelled)
        except Refused as exc:
            if exc.reason not in ("missing", "outside"):
                raise
            if exc.reason == "missing":
                worst = exc
    raise worst
