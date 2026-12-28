# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""画像のハンドル(``fullseye://img/<sha16>``)とサンドボックス。

LLM は**バイト列を見ない**。配列はここに置き、ハンドルだけがプロトコルを行き来する
(MCP-Universe: 歩数とともに入力トークンが急増する —— 画像を本文に載せると 1 枚で直撃)。

fail-closed:
- 読めるのは**根の下**だけ。既定の根は wheel に同梱されるサンプル 12 枚
  (``studio_assets/sample_images``、来歴とライセンス付き)。``FULLSEYE_MCP_ROOT`` で
  足す(``os.pathsep`` 区切り)。``..`` もシンボリックリンクも ``realpath`` で潰してから
  根と比べる。
- 未知のハンドル・追い出されたハンドルは理由つきで拒否する。
- ハンドルは内容と型(sort)の sha256 なので、同じ配列・同じ型は同じ名前になる(重複して持たない)。
  型を混ぜないのは、二値画像に threshold を掛けた region が入力の image と同じバイト列になり、
  同じハンドル(sort=image)が返って次段の region op が型の不一致で拒否されていたから(2026-10-11)。
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from collections import OrderedDict

import numpy as np

from . import files
from .catalog import ROOT

SAMPLE_DIR = os.path.join(ROOT, "studio_assets", "sample_images")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".npy")
PREFIX = "fullseye://img/"

#: 追い出したハンドルの名前を覚えておく数の下限(実際は ``max(この数, 4 × max_items)``)。これより古い物は
#: 「知らないハンドル」として断る(断る事は同じで、理由の文が違うだけ)。
EVICTED_HISTORY_MIN = 1024
#: ``fullseye_write_viewer`` が書いた HTML を置き場に持つ上限(枚数とバイト)。超えたら古い物から消す。
MAX_VIEWER_FILES = 64
MAX_VIEWER_BYTES = 512 * 1024 * 1024


def _opened_path(stream) -> str | None:
    """Where an open file really is, or None if the system cannot tell / 開いたファイルの実際の場所。分からなければ None。"""
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        api = ctypes.WinDLL("kernel32").GetFinalPathNameByHandleW
        api.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        api.restype = wintypes.DWORD
        buffer = ctypes.create_unicode_buffer(32768)
        if not 0 < api(msvcrt.get_osfhandle(stream.fileno()), buffer, len(buffer), 0) < len(buffer):
            return None
        path = buffer.value
        if path.startswith("\\\\?\\UNC\\"):
            return "\\\\" + path[8:]
        return path[4:] if path.startswith("\\\\?\\") else path
    if os.path.isdir("/proc/self/fd"):
        return os.readlink("/proc/self/fd/%d" % stream.fileno())
    try:
        import fcntl
        return os.fsdecode(fcntl.fcntl(stream.fileno(), getattr(fcntl, "F_GETPATH", 50), bytes(1024)).split(b"\0", 1)[0])
    except (ImportError, OSError):
        return None


def drive_hint(path: str) -> str:
    """What to write instead of ``C:p.png``, a name that hangs on the current folder of a drive / ドライブの今のフォルダ次第の名前の直し方。"""
    drive, name = os.path.splitdrive(path)
    if len(drive) != 2 or not name or os.path.isabs(path):
        return ""
    return ". %s depends on the current folder of the drive: write %s for a file in the open folder, or the whole name from %s\\ on" % (
        path, name, drive)


class HandleError(ValueError):
    """ハンドル/パスの拒否。JSON-RPC の -32602 に写す。"""


def default_roots() -> list[str]:
    roots = [SAMPLE_DIR]
    extra = os.environ.get("FULLSEYE_MCP_ROOT", "")
    roots += [p for p in extra.split(os.pathsep) if p.strip()]
    return roots


def _npy_header(path: str) -> tuple[tuple[int, ...], np.dtype]:
    """``.npy`` の見出し(形と dtype)だけを読む。中身は読まない(pickle も使わない)。読めなければ ValueError。"""
    from numpy.lib import format as npformat
    with open(path, "rb") as fh:
        version = npformat.read_magic(fh)
        if version == (1, 0):
            shape, _fortran, dtype = npformat.read_array_header_1_0(fh)
        elif version in ((2, 0), (3, 0)):
            shape, _fortran, dtype = npformat.read_array_header_2_0(fh)
        else:
            raise ValueError("知らない .npy の版 %r" % (version,))
    return tuple(int(n) for n in shape), np.dtype(dtype)


def _declared_pixels(path: str) -> int | None:
    """画像ファイルの見出しが宣言する画素数(高さ × 幅)。読めなければ None(その時は復号の後の上限が効く)。"""
    import struct
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".npy":
            shape, _dtype = _npy_header(path)
            return math.prod(shape[:2]) if len(shape) >= 2 else math.prod(shape)
        with open(path, "rb") as fh:
            head = fh.read(33)
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            width, height = struct.unpack(">II", head[16:24])
            return int(width) * int(height)
        try:
            from PIL import Image
        except ImportError:
            return None
        with Image.open(path) as im:                     # 遅延: 見出しだけを読む
            return int(im.size[0]) * int(im.size[1])
    except Exception:                                    # noqa: BLE001 - 見出しが読めない物は復号の側の検査に任せる
        return None


def _tree_arrays(value) -> tuple[dict[int, np.ndarray], int]:
    """値の中の配列(``id`` → 配列)と、配列でない部分の大きさ(バイト)。dict・list・tuple の入れ子を全部たどる。

    ★2026-11-15(独立レビュー、PR #318): 以前は dict・list を ``len(repr(...))`` で数えていた。repr は大きい配列を
    「...」で省くので、128 MB の配列を入れた表が 271 バイトになり、上限 128 MiB の置き場に 6 つ入れても追い出しが
    起きなかった(実際は 768 MB を持ったまま)。配列は ``nbytes``、文字列は UTF-8 の長さ、他の葉は 8 バイトで数える。
    同じ配列(同じ物)は 1 回だけ。再帰しない(深い入れ子でも RecursionError にならない)。"""
    arrays: dict[int, np.ndarray] = {}
    other = 0
    seen: set[int] = set()
    todo = [value]
    while todo:
        item = todo.pop()
        if isinstance(item, np.ndarray):
            arrays[id(item)] = item
        elif isinstance(item, (dict, list, tuple)):
            if id(item) in seen:
                continue
            seen.add(id(item))
            if isinstance(item, dict):
                for key, sub in item.items():
                    other += len(str(key).encode("utf-8", "replace"))
                    todo.append(sub)
            else:
                todo.extend(item)
        elif isinstance(item, str):
            other += len(item.encode("utf-8", "replace"))
        elif isinstance(item, (bytes, bytearray)):
            other += len(item)
        else:
            other += 8
    return arrays, other


def value_nbytes(value) -> int:
    """値の大きさ(バイト): 入れ子の中の配列の ``nbytes`` の和(同じ配列は 1 回)+ 配列でない部分。

    ハンドル置き場の上限と、pipeline の中間の上限(``server._value_nbytes``)が同じ数え方を使う。"""
    arrays, other = _tree_arrays(value)
    return sum(int(a.nbytes) for a in arrays.values()) + other


class _Key:
    """:func:`_hash_tree` の作業の列で、dict の鍵を値と区別する印。"""
    __slots__ = ("key",)

    def __init__(self, key):
        self.key = key


def _hash_tree(h, value) -> None:
    """値の中身をハッシュに入れる。配列は dtype・形・バイト列ごと(repr で省かない)。dict は鍵の順に依らない。

    ★2026-11-15(独立レビュー、PR #318): 以前は ``json.dumps(..., default=repr)`` で、repr は 1000 要素を超える
    配列を「...」で省く。zeros(5000) と、[2500] だけ 1 にした配列の表が同じハンドルになり(dedup)、2 回目の
    読み出しで前の値(0.0)が返った。型の名前も入れる(list と tuple、1 と 1.0、int の鍵と str の鍵を分ける)。"""
    seen: set[int] = set()
    todo = [value]
    while todo:
        item = todo.pop()
        if isinstance(item, _Key):
            key = item.key
            h.update(("K%s:%r|" % (type(key).__name__, key)).encode("utf-8", "replace"))
        elif isinstance(item, np.ndarray):
            arr = np.asarray(item, order="C")               # shape () stays (): np.ascontiguousarray gives (1,), the same name
            h.update(("A%s|%s|" % (arr.dtype.str, arr.shape)).encode())
            if arr.dtype.kind == "O":
                h.update(repr(arr.tolist()).encode("utf-8", "replace"))      # tolist の repr は省かない
            else:
                h.update(arr.tobytes())
        elif isinstance(item, (dict, list, tuple)):
            if id(item) in seen:
                h.update(b"R|")                                           # 同じ物の 2 回目(循環も止める)
                continue
            seen.add(id(item))
            if isinstance(item, dict):
                h.update(("D%d|" % len(item)).encode())
                for key in sorted(item, key=lambda k: (type(k).__name__, str(k)), reverse=True):
                    todo.append(item[key])
                    todo.append(_Key(key))                                # 列の後ろから取るので、鍵 → 値の順に入る
            else:
                h.update(("%s%d|" % ("L" if isinstance(item, list) else "T", len(item))).encode())
                todo.extend(reversed(item))
        elif isinstance(item, str):
            raw = item.encode("utf-8", "surrogatepass")
            h.update(b"S%d|" % len(raw))
            h.update(raw)
        elif isinstance(item, (bytes, bytearray)):
            h.update(b"B%d|" % len(item))
            h.update(bytes(item))
        else:
            h.update(("V%s:%r|" % (type(item).__name__, item)).encode("utf-8", "replace"))


class HandleStore:
    def __init__(self, roots: list[str] | None = None, *, max_items: int = 256,
                 max_bytes: int | None = None, thumb_dir: str | None = None,
                 max_viewer_files: int = MAX_VIEWER_FILES, max_viewer_bytes: int = MAX_VIEWER_BYTES):
        from fssystem import get_system
        given = list(roots if roots is not None else default_roots())
        self.roots = [os.path.realpath(r) for r in given]
        self._spelled = [(os.path.abspath(r), real) for r, real in zip(given, self.roots)]   # 根の、利用者が書いた綴り
        self._holds: list[list] = []                       # holding() の入れ子ごとの (パス, 開いたファイル)
        self.max_items = int(max_items)
        self.max_bytes = int(max_bytes if max_bytes is not None else get_system("mcp_handle_max_bytes"))
        # ★thumb_dir を渡されたときに作っていなかった(mkdtemp のときだけ存在する)。
        #   小図の保存が FileNotFoundError で落ち、テスト 4 件で発覚(2026-09-15)。
        self.thumb_dir = thumb_dir or tempfile.mkdtemp(prefix="fullseye-mcp-")
        os.makedirs(self.thumb_dir, exist_ok=True)
        if thumb_dir is None:
            # ★2026-11-13(報告 10 / S7): 自分で作った一時フォルダはサーバの終了後も残っていた。
            #   この置き場が捨てられる時(終了時を含む)に消す。渡されたフォルダは消さない。
            import shutil
            import weakref
            self._cleanup = weakref.finalize(self, shutil.rmtree, self.thumb_dir, True)
        self._meta: OrderedDict[str, dict] = OrderedDict()
        self._arr: dict[str, object] = {}
        # ★2026-11-15(外部レビュー、Codex): 追い出したハンドルの名前を集合に足し続けていた(max_items=4 で 5,000 回
        #   入れると 4,996 件)。新しい物から max_evicted 件だけ覚える。追い出した時に、そのハンドルの小図も消す
        #   (以前は残り続けた)。名前(sha256 の先頭 64 bit)が同じでも中身の digest が違えば、dedup と答えずに断る。
        self._evicted: OrderedDict[str, str] = OrderedDict()           # 追い出した名前 → 中身の sha256(全桁)
        self.max_evicted = max(EVICTED_HISTORY_MIN, 4 * self.max_items)
        self._digests: dict[str, str] = {}                              # ハンドル → 中身の sha256(全桁)
        self._files: dict[str, set[str]] = {}                           # ハンドル → そのハンドルの小図
        self._viewers: OrderedDict[str, tuple[str, int]] = OrderedDict() # normcase(HTML) → (実際のパス, バイト)(古い順)
        self.saved: set[str] = set()                                    # fullseye_windows(save) が書いたファイル(normcase)
        self.max_viewer_files = int(max_viewer_files)
        self.max_viewer_bytes = int(max_viewer_bytes)
        self._seq = 0
        # ★2026-11-15: 上限は「実際に持っているバイト」で数える。pipeline は表を入れた後、表の中の 2-D の配列を
        #   image のハンドルにも入れる(同じ配列)。ハンドルごとに足すと 2 回数え、上限の半分を超える配列の表は、
        #   自分の欄のハンドルを入れた時に追い出される。配列は物ごとに 1 回だけ数える(参照の数を持つ)。
        self._parts: dict[str, tuple[tuple[int, ...], int]] = {}       # ハンドル → (配列の id, 配列でない大きさ)
        self._array_refs: dict[int, list] = {}                         # 配列の id → [配列, 持っているハンドルの数]
        self._held = 0
        self._defer_evictions = 0
        self._sources: dict[str, tuple] = {}                           # ハンドル → 読み直せるファイル (path, color, force_color)
        self._lost: dict[str, int | None] = {}                         # 追い出したハンドル → バイトの上限が理由ならその大きさ
        self._deferred_deletions: set[str] = set()

    def checkpoint(self) -> dict:
        """Capture mutable handle state for a transaction / 変更を取り消すための状態を保存する。"""
        return {
            "meta": self._meta.copy(),
            "arr": self._arr.copy(),
            "evicted": self._evicted.copy(),
            "digests": self._digests.copy(),
            "files": {key: set(paths) for key, paths in self._files.items()},
            "viewers": self._viewers.copy(),
            "parts": self._parts.copy(),
            "array_refs": {key: [row[0], row[1]] for key, row in self._array_refs.items()},
            "held": self._held,
            "seq": self._seq,
            "defer_evictions": self._defer_evictions,
            "deferred_deletions": set(self._deferred_deletions),
        }

    def begin_transaction(self) -> dict:
        """Begin a store transaction whose evicted files remain until commit."""
        checkpoint = self.checkpoint()
        self._defer_evictions += 1
        return checkpoint

    def commit(self, checkpoint: dict) -> None:
        """Commit a transaction and remove deferred evicted files."""
        previous_depth = checkpoint.get("defer_evictions", 0)
        self._defer_evictions = previous_depth
        if previous_depth:
            return
        live = {path for paths in self._files.values() for path in paths}
        pending = self._deferred_deletions
        self._deferred_deletions = set()
        for path in pending - live:
            try:
                os.remove(path)
            except OSError:
                pass

    @contextmanager
    def transaction(self):
        """Run store mutations atomically, including their files."""
        checkpoint = self.begin_transaction()
        try:
            yield
        except BaseException:
            self.restore(checkpoint)
            raise
        else:
            self.commit(checkpoint)

    def restore(self, checkpoint: dict) -> None:
        """Restore a checkpoint and discard newly created files / 状態と一時ファイルを復元する。"""
        keep = {path for paths in checkpoint["files"].values() for path in paths}
        keep.update(row[0] for row in checkpoint["viewers"].values())
        current = {path for paths in self._files.values() for path in paths}
        current.update(row[0] for row in self._viewers.values())
        checkpoint_deferred = set(checkpoint.get("deferred_deletions", ()))
        newly_deferred = self._deferred_deletions - checkpoint_deferred
        for path in (current - keep) | (newly_deferred - keep):
            try:
                os.remove(path)
            except OSError:
                pass
        self._meta = checkpoint["meta"].copy()
        self._arr = checkpoint["arr"].copy()
        self._evicted = checkpoint["evicted"].copy()
        self._digests = checkpoint["digests"].copy()
        self._files = {key: set(paths) for key, paths in checkpoint["files"].items()}
        self._viewers = checkpoint["viewers"].copy()
        self._parts = checkpoint["parts"].copy()
        self._array_refs = {key: [row[0], row[1]] for key, row in checkpoint["array_refs"].items()}
        self._held = checkpoint["held"]
        self._seq = checkpoint["seq"]
        self._defer_evictions = checkpoint.get("defer_evictions", 0)
        self._deferred_deletions = set(checkpoint.get("deferred_deletions", ()))

    # ---------------------------------------------------------------- paths
    @contextmanager
    def holding(self):
        """Keep every file that :meth:`_check_path` accepts open until the end of the block.

        The name of a file can point elsewhere between the check and the reader. On Windows an open file and its folders cannot be
        renamed or replaced; elsewhere the name is compared with the open file once more at the end.
        確かめたファイルを、読み終わるまで開いたまま持つ(名前の指す先が途中で変わった物を受け取らない)。"""
        held: list = []
        self._holds.append(held)
        try:
            yield held
            if os.name != "nt":
                for path, stream in held:
                    try:
                        same = os.path.samestat(os.stat(path), os.fstat(stream.fileno()))
                    except OSError:
                        same = False
                    if not same:
                        raise HandleError("the file changed while it was being read: %s" % self._label(path))
        finally:
            self._holds.pop()
            for _path, stream in held:
                stream.close()

    def _label(self, path: str) -> str:
        """``<root>/...`` of an accepted path, without looking at the disk / 受け入れたパスの表示名。"""
        root = next((r for r in self.roots if files.within(path, r)), None)
        return "<root>/" + os.path.relpath(path, root).replace(os.sep, "/") if root else "<root>"

    def _hold(self, real: str) -> None:
        """Open *real* and check where the opened file is / 開いてから、開いた物の場所を確かめる。"""
        if any(path == real for path, _stream in self._holds[-1]):
            return
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            stream = os.fdopen(os.open(real, flags), "rb")
        except OSError:
            raise HandleError("the file cannot be opened: %s" % self._label(real)) from None
        try:
            opened = _opened_path(stream) or os.path.realpath(real)
            where = os.path.normcase(opened)
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or not any(
                    where.startswith(os.path.normcase(r).rstrip(os.sep) + os.sep) for r in self.roots):
                raise HandleError("the file changed while it was being opened: %s" % self._label(real))
        except BaseException:
            stream.close()
            raise
        self._holds[-1].append((real, stream))

    @contextmanager
    def _same_file(self, real: str):
        """A name for path-based readers that leads to the file held open / 開いて持っている物そのものに届く名前。"""
        stream = next((s for path, s in self._holds[-1] if path == real), None)
        if os.name == "nt" or stream is None or not os.path.isdir("/proc/self/fd"):
            yield real
            return
        with tempfile.TemporaryDirectory(prefix="fullseye-read-") as folder:
            name = os.path.join(folder, os.path.basename(real))
            os.symlink("/proc/self/fd/%d" % stream.fileno(), name)
            try:
                yield name
            except Exception as exc:                    # the reason must name the user's file, not the link
                if folder not in str(exc):
                    raise
                raise ValueError(str(exc).replace(name, real)) from None

    def check_gltf_buffers(self, real: str) -> None:
        """Accept only buffers under the roots for a glTF file; a ``.bin`` beside it stays usable / 根の外のバッファを断る。"""
        from urllib.parse import unquote
        from meshio_opt import _gltf_raw_document
        bad = "the glTF file has no valid description of its buffers: %s" % self._label(real)
        try:
            uris = [buffer.get("uri") for buffer in _gltf_raw_document(real, "glTF file").get("buffers") or []]
        except (ValueError, AttributeError, TypeError, RecursionError):
            raise HandleError(bad) from None
        for uri in uris:
            if not uri or isinstance(uri, str) and uri.startswith("data:"):
                continue
            if not isinstance(uri, str):
                raise HandleError(bad)
            path = os.path.normpath(os.path.join(os.path.dirname(real), unquote(uri)))
            # Compare the spelling first: a network name must not be looked at / 先に字面で比べる(ネットワークの名前を見に行かない)
            if not any(os.path.normcase(path).startswith(os.path.normcase(r).rstrip(os.sep) + os.sep) for r in self.roots):
                raise HandleError("a buffer of the glTF file is outside the open folders: %s. Put the .bin beside it, or save one "
                                  "self-contained .glb" % self._label(real))
            self._check_path(path, ("",))

    def display_path(self, path: str) -> str:
        """Return an MCP-safe path label without exposing host roots or home dirs."""
        try:
            real = os.path.abspath(path)
            # A name under a root needs no look at the disk, and a network name must not get one
            # 根の下の名前は見に行くまでもなく、ネットワークの名前は見に行ってはいけない
            if not files.is_network(real) and not any(files.within(real, root) for root in self.roots):
                try:                                             # a link on the way may lead to a server: read it, do not follow it
                    real = files.locate(real, self.roots, self._spelled)
                except files.Refused:
                    pass
            for root in self.roots:
                if files.within(real, root):
                    return "<root>" if os.path.normcase(real) == os.path.normcase(root) else self._label(real)
        except (ValueError, OSError):
            # ★2026-11-13(報告 10 / S7): path=NUL などの装置名で relpath が ValueError を投げ、-32603 になっていた
            real = str(path)
        return "<outside>/" + (os.path.basename(real.replace("\\", "/").rstrip("/")) or "?")

    def safe_exception_detail(self, exc: BaseException) -> str:
        """Return exception detail with host paths removed before truncation.

        Keep decoder reasons when safe; if an unknown absolute path remains,
        fail closed with a fixed marker instead of guessing that it is safe.
        """
        return safe_exception_detail(exc, roots=self.roots)

    def _inside_roots(self, path: str) -> bool:
        try:
            files.locate(path, self.roots, self._spelled)
        except (files.Refused, ValueError, OSError):
            return False
        return True

    def _folder(self, folder: str) -> list[tuple[str, str, bool]]:
        """``(name, real path, is a folder)`` in *folder*; a link is listed only if it stays under the roots / リンクの先は字面で確かめる。"""
        rows = []
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            return rows
        for entry in entries:
            real = entry.path
            try:
                info = entry.stat(follow_symlinks=False)
                if files.is_link(info):
                    real = files.locate(real, self.roots, self._spelled)
                    info = os.lstat(real)
            except (files.Refused, OSError):
                continue
            rows.append((entry.name, real, stat.S_ISDIR(info.st_mode)))
        return rows

    def _check_path(self, path: str, endings: tuple[str, ...] = IMAGE_EXT) -> str:
        """The real path of a file under the roots with one of the *endings* (those of pictures, or for showing only others)."""
        if not isinstance(path, str) or not path.strip():
            raise HandleError("path が空")
        try:
            # The spelling decides before the system sees the name, and a link is read, not followed (files.locate)
            # 名前は OS に渡す前に字面で決め、リンクはたどらずに読む
            real = self._locate(path)
        except files.Refused as exc:
            raise HandleError("%s: %s(読めるのは <root> の下だけ。FULLSEYE_MCP_ROOT で根を足せる)" % (
                {"invalid": "根の外のパスは読まない。読めないパス", "network": "根の外のパスは読まない。UNC paths are refused"}.get(
                    exc.reason, "根の外のパスは読まない"), self.display_path(path)) + drive_hint(path)) from None
        except (ValueError, OSError):
            raise HandleError("読めないパス: %s(読めるのは <root> の下だけ)" % self.display_path(path)) from None
        if not real.lower().endswith(tuple(endings)):
            raise HandleError("読める拡張子は %s: %s%s" % (endings, self.display_path(real), self._nearby(path)))
        if not os.path.isfile(real):
            raise HandleError("ファイルが無い: %s%s" % (self.display_path(real), self._nearby(path) if endings is IMAGE_EXT else ""))
        if self._holds:
            self._hold(real)
        return real

    def _locate(self, path: str) -> str:
        """The real name of *path* under a root; a relative name is tried below each root / 根の下の実際の名前。相対名は根ごとに試す。"""
        first, refused = None, files.Refused("outside")
        for name in files._names(path, self.roots):
            try:
                real = files.locate(name, self.roots, self._spelled)
            except files.Refused as exc:
                if exc.reason != "outside":
                    raise
                refused = exc
                continue
            if os.path.isfile(real):
                return real
            first = first or real
        if first is None:
            raise refused
        return first

    def root_files(self, limit: int = 200) -> list[str]:
        """同梱サンプル以外の根(``FULLSEYE_MCP_ROOT``)にある読めるファイルの名前(根からの相対、最大 200 件)。

        並べるのは根の直下と、その 1 段下のディレクトリの中まで(根 + 1 段)。名前が ``.`` で始まるファイルと
        ディレクトリは出さない。

        ★2026-11-08(AI が組んだ検査の PoC、作者と独立の検証): ``list_samples`` が同梱サンプルしか返さず、
        課題で渡された開発用画像は名前を推測するしかなかった(32B の模型が load_image を 20 回推測で外した回がある)。
        Readable files under the non-sample roots, relative to their root (never a host path).
        """
        sample = os.path.realpath(SAMPLE_DIR)
        out: list[str] = []
        for root in self.roots:
            if root == sample or not os.path.isdir(root):
                continue
            # ★2026-11-13(報告 10 / S4): 根の中のジャンクション・リンクの先(根の外)の名前を並べていた
            #   (中身は _check_path が断るが、名前が漏れる)。実体が根の外の物は辿らず、並べない(_folder)。
            top = self._folder(root)
            folders = [("", top)] + [(name + "/", self._folder(real)) for name, real, is_folder in top
                                     if is_folder and not name.startswith(".")]
            for prefix, rows in folders:
                for name, _real, is_folder in rows:
                    if not is_folder and not name.startswith(".") and os.path.splitext(name)[1].lower() in IMAGE_EXT:
                        out.append(prefix + name)
                        if len(out) >= limit:
                            return out
        return out

    def _nearby(self, path) -> str:
        """拒否の文に添える「読める名前」(近い順に 8 件まで)。根の外の名前やホストのパスは出さない。"""
        import difflib
        names = self.root_files() + [r["name"] for r in self.samples() if r.get("name")]
        if not names:
            return ""
        key = os.path.basename(str(path))
        near = difflib.get_close_matches(key, names, n=8, cutoff=0.0)
        return "。読める名前(近い順): %s" % ", ".join(near)

    def samples(self) -> list[dict]:
        """同梱サンプルの一覧(manifest の来歴つき)。"""
        import json
        man = os.path.join(SAMPLE_DIR, "manifest.json")
        rows = []
        if os.path.exists(man):
            with open(man, encoding="utf-8") as f:
                m = json.load(f)
            items = m if isinstance(m, list) else next(iter(m.values()))
            for it in items:
                p = os.path.join(SAMPLE_DIR, it.get("file", ""))
                if os.path.isfile(p):
                    rows.append({"name": it.get("name"), "path": p,
                                 "source": it.get("source"), "licence": it.get("licence"),
                                 "description": it.get("description"),
                                 "description_ja": it.get("description_ja"),
                                 "has_truth": bool(it.get("truth_mask"))})
        return rows

    # ---------------------------------------------------------------- store
    @staticmethod
    def _digest(arr, sort: str = "") -> str:
        """中身と型(sort)の sha256(全桁)。ハンドルの名前はこの先頭 16 桁。"""
        h = hashlib.sha256()
        if isinstance(arr, np.ndarray):
            h.update(np.ascontiguousarray(arr).tobytes())
            h.update(("%s|%s|%s" % (arr.shape, arr.dtype, sort)).encode())
        else:
            h.update((type(arr).__name__ + "|" + sort + "|").encode("utf-8"))
            _hash_tree(h, arr)
        return h.hexdigest()

    @staticmethod
    def _hid(arr, sort: str = "") -> str:
        return PREFIX + HandleStore._digest(arr, sort)[:16]

    def _drop(self, handle: str) -> None:
        """ハンドルを追い出す(参照の無くなった配列のバイトを、持っているバイトから引く)。"""
        digest = self._digests.get(handle)
        self._meta.pop(handle, None)
        self._arr.pop(handle, None)
        self._digests.pop(handle, None)
        if digest is not None:
            self._evicted[handle] = digest
        self._evicted.move_to_end(handle)
        while len(self._evicted) > self.max_evicted:
            old = self._evicted.popitem(last=False)[0]
            self._sources.pop(old, None)
            self._lost.pop(old, None)
        # そのハンドルの小図と、生きていないハンドルに書かれた小図(書いた時には追い出されていた物)を消す
        for owner in [handle] + [h for h in self._files if h not in self._meta and h != handle]:
            for path in self._files.pop(owner, ()):
                if self._defer_evictions:
                    self._deferred_deletions.add(path)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ids, other = self._parts.pop(handle, ((), 0))
        self._held -= other
        for aid in ids:
            ref = self._array_refs.get(aid)
            if ref is None:
                continue
            ref[1] -= 1
            if ref[1] <= 0:
                self._held -= int(ref[0].nbytes)
                del self._array_refs[aid]

    def _new_bytes(self, arrays: dict, other: int) -> int:
        """この値を足すと増えるバイト(置き場がもう持っている配列は数えない)。"""
        return other + sum(int(a.nbytes) for aid, a in arrays.items() if aid not in self._array_refs)

    def put(self, arr, *, sort: str, provenance: list) -> dict:
        if isinstance(arr, (list, tuple)) and sort in {"image","images","seq<image>","points","volume"}:
            arr = np.asarray(arr)
        arrays, other = _tree_arrays(arr)
        size = sum(int(a.nbytes) for a in arrays.values()) + other
        if size > self.max_bytes:                                     # 上限を超える値はハッシュも取らない
            raise HandleError("handle requires %d bytes, above byte limit %d" % (size,self.max_bytes))
        digest = self._digest(arr, sort)
        hid = PREFIX + digest[:16]
        if hid in self._meta:
            if self._digests.get(hid) != digest:
                raise HandleError("ハンドルの名前の衝突: %s に別の中身が既にある(中身の sha256 が違う)。"
                                  "取り違えないよう、入れずに断る" % hid)
            self._meta.move_to_end(hid)
            return dict(self._meta[hid], dedup=True)
        # ★2026-11-22(独立レビュー): 追い出し時に digest を捨てたため、同じ先頭 64 bit の名前を別の中身に使い回せた。
        if hid in self._evicted and self._evicted[hid] != digest:
            raise HandleError("ハンドルの名前の衝突: %s に別の中身が既にある(中身の sha256 が違う)。"
                              "取り違えないよう、入れずに断る" % hid)
        self._evicted.pop(hid, None)        # 作り直したハンドルは生きている(追い出し印を消す)
        while self._meta and self._held + self._new_bytes(arrays, other) > self.max_bytes:
            first = next(iter(self._meta))
            self._lost[first] = int(self._meta[first]["bytes"])
            self._drop(first)
        self._seq += 1
        meta = {"handle": hid, "sort": sort,
                "shape": list(arr.shape) if isinstance(arr, np.ndarray) else None,
                "dtype": str(arr.dtype) if isinstance(arr, np.ndarray) else type(arr).__name__,
                "array": isinstance(arr, np.ndarray),
                "bytes": size,
                "provenance": list(provenance), "seq": self._seq}
        self._meta[hid] = meta
        self._arr[hid] = arr
        self._digests[hid] = digest
        self._held += other
        for aid, item in arrays.items():
            ref = self._array_refs.get(aid)
            if ref is None:
                self._array_refs[aid] = [item, 1]                  # 配列を持つので、生きている間 id は使い回されない
                self._held += int(item.nbytes)
            else:
                ref[1] += 1
        self._parts[hid] = (tuple(arrays), other)
        while len(self._meta) > self.max_items:
            first = next(iter(self._meta))
            self._lost[first] = None
            self._drop(first)
        return dict(meta)

    def load(self, path: str, *, color: bool = False, force_color: bool = False,
             _register: bool = True) -> dict:
        """Read one file, optionally delaying handle registration / 1 件を読み、登録を遅延できる。"""
        with self.holding():
            return self._load_held(path, color, force_color, _register)

    def _load_held(self, path: str, color: bool, force_color: bool, _register: bool) -> dict:
        named=next((r["path"] for r in self.samples() if r["name"]==path),None)
        if named is not None: path=named
        real = self._check_path(path)
        note = None
        # ★2026-11-13(報告 10 / S3): 20,000×20,000 の PNG を全部復号(4 秒・1.2 GB)してから画素の上限で断っていた。
        #   見出し(PNG の IHDR、Pillow の遅延の open、npy の見出し)で画素数を先に見る。
        from fssystem import get_system
        max_pixels = int(get_system("mcp_stack_max_pixels"))
        with self._same_file(real) as name:
            declared = _declared_pixels(name)
        if declared is not None and declared > max_pixels:
            raise HandleError("画素が多すぎる: %s は %d 画素で、上限 mcp_stack_max_pixels=%d を超える(復号しない)"
                              % (self.display_path(real), declared, max_pixels))
        if real.lower().endswith(".npy"):
            # ★2026-11-15(外部レビュー、Codex の疑い 1): 画素数(shape[:2])しか見ず、(1, 1, N) の配列は「1 画素」として
            #   全部復号してから置き場の上限で断った(数でない dtype も全部読んでから断った)。見出しの dtype と全体の
            #   バイト(要素の数 × itemsize)を、復号する前に見る。
            try:
                with self._same_file(real) as name:
                    shape, dtype = _npy_header(name)
            except Exception as exc:                            # noqa: BLE001 - 中身は untrusted
                raise HandleError("読めない画像: %s(.npy の見出しが読めない: %s)"
                                  % (self.display_path(real), self.safe_exception_detail(exc))) from None
            if dtype.kind not in "biufc":
                raise HandleError("読めない画像: %s(数値の配列でない .npy、dtype=%s。復号しない)"
                                  % (self.display_path(real), dtype))
            nbytes = math.prod(shape) * dtype.itemsize
            if nbytes > self.max_bytes:
                raise HandleError("配列が大きすぎる: %s は %d バイトで、置き場の上限 %d バイトを超える(復号しない)"
                                  % (self.display_path(real), nbytes, self.max_bytes))
        # ★2026-10-11: 根の中の壊れた png・object 配列の npy は ValueError 等を HandleError に
        # 写さず投げ、dispatch を抜けてサーバのループが死んでいた。読めない中身は理由つきで断る
        # (-32602)。npy は pickle を決して許さない。
        try:
            if real.lower().endswith(".npy"):
                with self._same_file(real) as name:
                    arr = np.load(name, allow_pickle=False)
                if not isinstance(arr, np.ndarray) or arr.dtype.kind not in "biufc":
                    raise ValueError("数値の配列でない(dtype=%s)"
                                     % getattr(arr, "dtype", type(arr).__name__))
                if force_color and arr.ndim in (2, 3) and arr.shape[2:] in ((), (1,)):
                    if 3 * arr.nbytes > self.max_bytes:
                        raise HandleError("配列が大きすぎる: %s は 3 チャンネルにすると %d バイトで、置き場の上限 %d バイトを超える"
                                          % (self.display_path(real), 3 * arr.nbytes, self.max_bytes))
                    arr = np.repeat(arr.reshape(arr.shape[:2] + (1,)), 3, axis=2)
                elif force_color and not (arr.ndim == 3 and arr.shape[-1] == 3):
                    raise HandleError("force_color=true は (H,W)、(H,W,1)、(H,W,3) の配列だけ: %s の形は %s。"
                                      "そのままの形で使うなら force_color を付けずに読む / force_color takes a grey or an RGB "
                                      "array; load it without force_color to keep its shape" % (self.display_path(real), arr.shape))
                sort = "image" if arr.ndim == 2 else "color" if arr.ndim == 3 and arr.shape[-1] == 3 else "any"
                if color and not force_color and sort == "image":
                    note = "ファイルは灰色なので image で読んだ"
            else:
                import imgio
                with self._same_file(real) as name:
                    arr = imgio.load(name, color=(color or force_color))
                is_gray = (arr.ndim == 2 or
                           (arr.ndim == 3 and arr.shape[-1] == 3 and
                            np.array_equal(arr[..., 0], arr[..., 1]) and
                            np.array_equal(arr[..., 1], arr[..., 2])))
                if is_gray and not force_color:
                    if arr.ndim == 3:
                        arr = arr[..., 0]
                    sort = "image"
                    note = "ファイルは灰色なので image で読んだ"
                else:
                    sort = "color" if arr.ndim == 3 and arr.shape[-1] == 3 else "image"
                    note = None
        except HandleError:
            raise
        except Exception as exc:                                # noqa: BLE001 - 中身は untrusted
            raise HandleError("読めない画像: %s(%s: %s)"
                              % (self.display_path(real),
                                 *self.safe_exception_detail(exc).split(": ", 1))) from None
        loaded = {"sort": sort, "shape": list(arr.shape), "dtype": str(arr.dtype),
                  "array": True, "bytes": int(arr.nbytes),
                  "provenance": [{"load": self.display_path(real)}], "_value": arr, "_source": (path, color, force_color)}
        if note:
            loaded["note"] = note
        if not _register:
            return loaded
        meta = self.put(arr, sort=sort, provenance=loaded["provenance"])
        self.remember_source(meta["handle"], loaded)
        if note:
            meta["note"] = note
            self._meta[meta["handle"]]["note"] = note
        return meta

    def remember_source(self, handle: str, loaded: dict) -> None:
        """このハンドルはファイルをそのまま読んだ物: 追い出しても、同じファイルから戻せる。"""
        self._sources[handle] = loaded["_source"]

    def _reread(self, handle: str) -> bool:
        """追い出したハンドルを、読んだファイルから戻す。中身の sha256 が前と同じ時だけ。

        大きな写真では、1 つの処理の結果が元の絵を上限から押し出す。元の絵はファイルにあるので、上限を上げずに使い続けられる。"""
        source, digest = self._sources.get(handle), self._evicted.get(handle)
        if source is None or digest is None:
            return False
        path, color, force_color = source
        try:
            loaded = self.load(path, color=color, force_color=force_color, _register=False)
        except HandleError:
            return False
        if self._digest(loaded["_value"], loaded["sort"]) != digest:
            return False                                         # 別の絵に書き換わった
        meta = self.put(loaded["_value"], sort=loaded["sort"], provenance=loaded["provenance"])
        if loaded.get("note"):
            self._meta[meta["handle"]]["note"] = loaded["note"]
        return True

    def _why_gone(self, handle: str) -> str:
        """追い出した理由(どの上限か)と、できること。"""
        size = self._lost.get(handle)
        if size is None:
            return ("追い出されたハンドル(保持上限 %d): %s —— 読み直すか作り直す" % (self.max_items, handle))
        return ("追い出されたハンドル: %s —— 計算用の絵は合わせて %.0f MiB まで(mcp_handle_max_bytes)で、この絵は %.0f MiB。"
                "新しい結果を置くために外した。%s窓に出ている絵なら handle=\"window:名前\"、続けて処理するなら 1 回の fullseye_pipeline、"
                "それ以外は読み直すか作り直す / dropped to make room: the pictures for computing may hold %.0f MiB together, this one has "
                "%.0f MiB; use handle=\"window:NAME\" for a picture that a window shows, one fullseye_pipeline for several steps, or read the "
                "file again"
                % (handle, self.max_bytes / 2 ** 20, size / 2 ** 20, "元のファイルは変わったか、もう読めない。" if handle in self._sources else "",
                   self.max_bytes / 2 ** 20, size / 2 ** 20))

    def get(self, handle: str) -> tuple[dict, object]:
        if not isinstance(handle, str) or not handle.startswith(PREFIX):
            raise HandleError("ハンドルは %s<16 hex> の形: %r" % (PREFIX, handle))
        if handle in self._evicted and not self._reread(handle):
            raise HandleError(self._why_gone(handle))
        meta = self._meta.get(handle)
        if meta is None:
            raise HandleError("知らないハンドル: %s(生きているのは %d 個)" % (handle, len(self._meta)))
        self._meta.move_to_end(handle)
        return dict(meta), self._arr[handle]

    def write_thumb(self, handle: str, rgb: np.ndarray, tag: str) -> str:
        import imgio
        name = "%s.%s.png" % (handle[len(PREFIX):], tag)
        path = os.path.join(self.thumb_dir, name)
        imgio.save(path, rgb)
        self._files.setdefault(handle, set()).add(path)                # 追い出す時に消す
        return path

    def write_viewer(self, name: str, text: str) -> str:
        """``<name>.html`` を作業ディレクトリに書く(名前の検査は呼び出し側)。

        新しい物から :attr:`max_viewer_files` 枚・:attr:`max_viewer_bytes` バイトまでを持ち、超えたら古い物から消す。
        同じ名前は書き換え。1 枚で枠を超える物は書かずに断る(HandleError → -32602)。"""
        data = text.encode("utf-8")
        if len(data) > self.max_viewer_bytes:
            raise HandleError("ビューアが %d バイトで、置き場の枠 %d バイトを超える(書かない)"
                              % (len(data), self.max_viewer_bytes))
        path = os.path.join(self.thumb_dir, name + ".html")
        # ★2026-11-22(独立レビュー): Windows で大文字小文字だけ違う名前を別の台帳行にし、
        #   古い行を追い出す時に新しい行と同じ実体を消した。normcase した鍵で書き換えにする。
        key = os.path.normcase(path)
        fd, temporary = tempfile.mkstemp(prefix=".%s-" % name, suffix=".tmp", dir=self.thumb_dir)
        os.close(fd)
        try:
            with open(temporary, "wb") as fh:
                fh.write(data)
            os.replace(temporary, path)
        except BaseException:
            try:
                os.remove(temporary)
            except OSError:
                pass
            raise

        viewers = self._viewers.copy()
        previous = viewers.pop(key, None)
        self._viewers = viewers
        # ★2026-12-07(PR #394 の CI、Linux): 大文字小文字だけ違う古い名前(A.html → a.html)は、
        #   大文字小文字を区別するファイルシステムでは別の実体として残り、上限の外で溜まった。
        #   新しい実体を書いた後に消すので、同じ実体(Windows)を消さないよう samefile で確かめる。
        if previous is not None and previous[0] != path:
            try:
                same = os.path.samefile(previous[0], path)
            except OSError:
                same = False
            if not same:
                try:
                    os.remove(previous[0])
                except OSError:
                    pass
        self._viewers[key] = (path, len(data))
        while self._viewers and (len(self._viewers) > self.max_viewer_files
                                 or sum(row[1] for row in self._viewers.values()) > self.max_viewer_bytes):
            _old_key, (old, _size) = self._viewers.popitem(last=False)
            if old != path:
                try:
                    os.remove(old)
                except OSError:
                    pass
        return path

    def stats(self) -> dict:
        return {"alive": len(self._meta), "evicted": len(self._evicted),
                "bytes":self._held,"max_bytes":self.max_bytes,
                "max_items": self.max_items, "roots": self.roots, "thumb_dir": self.thumb_dir}


_WINDOWS_ABSOLUTE_PATH = re.compile(
    r"(?<![A-Za-z0-9_>])(?:[A-Za-z]:[\\/]|\\\\[A-Za-z0-9._~-]+[\\/])[^\s'\"`()\[\]{}<>]+"
)
_POSIX_ABSOLUTE_PATH = re.compile(
    r"(?<![A-Za-z0-9_>])/(?:[A-Za-z0-9._~-]+/)+(?:[A-Za-z0-9._~-]+)?"
)
_RELATIVE_PATH = re.compile(
    r"(?<![A-Za-z0-9_.>])(?:(?:\.\./)+|\./)(?:[A-Za-z0-9._~-]+/)+(?:[A-Za-z0-9._~-]+)?"
)
_HTTP_URL_PATH = re.compile(
    r"(?<![A-Za-z0-9_.])https?://(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+)"
    r"(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~!$&'()*+;=@%~-]+)*"
    r"(?=$|[\s\"'`()\[\]{}<>?,#])",
    re.IGNORECASE,
)


def _path_forms(path: str) -> set[str]:
    """Return raw, resolved, slash, and repr-escaped forms of a path."""
    forms: set[str] = set()
    candidates = [str(path)]
    try:
        candidates.extend((os.path.abspath(path), os.path.realpath(path), os.path.normpath(path)))
    except (OSError, ValueError, TypeError):
        pass
    if os.name == "nt":
        try:
            import ctypes
            for api_name in ("GetLongPathNameW", "GetShortPathNameW"):
                api = getattr(ctypes.windll.kernel32, api_name)
                api.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
                api.restype = ctypes.c_uint32
                for candidate in tuple(candidates):
                    buffer = ctypes.create_unicode_buffer(32768)
                    size = api(candidate, buffer, len(buffer))
                    if 0 < size < len(buffer):
                        candidates.append(buffer.value)
        except (AttributeError, OSError, TypeError, ValueError):
            pass
    for candidate in candidates:
        if not candidate:
            continue
        forms.update((candidate, candidate.replace("\\", "/"), candidate.replace("/", "\\"),
                      candidate.replace("\\", "\\\\"), repr(candidate),
                      repr(candidate)[1:-1] if len(repr(candidate)) >= 2 else repr(candidate)))
    return {form for form in forms if form}


def _contains_absolute_path(text: str) -> bool:
    """Detect an absolute path left after known roots were redacted."""
    if _WINDOWS_ABSOLUTE_PATH.search(text):
        return True
    # http(s) URL のパスは URL text として残し、query/fragment の絶対パスは検出する。
    # Keep URL paths in the probe as URL text, while scanning query/fragment paths.
    probe = _HTTP_URL_PATH.sub("@", text)
    relative_spans = tuple((match.start(), match.end()) for match in _RELATIVE_PATH.finditer(probe))
    for match in _POSIX_ABSOLUTE_PATH.finditer(probe):
        if not any(start <= match.start() < end for start, end in relative_spans):
            return True
    return False


def safe_exception_detail(exc: BaseException, *, roots=(), include_type: bool = True,
                          max_chars: int = 200) -> str:
    """Return a bounded exception detail with all known host paths redacted.

    ``roots`` is shared by the in-process handle store and the isolated worker.
    Raw, slash-normalized, repr-escaped, and home-directory forms are replaced
    before truncation.  An absolute path that is not known is fail-closed.
    ``include_type=False`` returns only the sanitized reason when the caller
    already carries the exception type in a separate field.
    """
    try:
        text = str(exc)
    except Exception:                                           # noqa: BLE001 - untrusted exception text
        text = "<unavailable exception detail>"
    replacements: list[tuple[str, str]] = []
    for root in roots:
        if root:
            replacements.extend((form, "<root>") for form in _path_forms(root))
    home_paths = {
        os.path.expanduser("~"),
        os.environ.get("USERPROFILE", ""),
        os.environ.get("HOME", ""),
    }
    for home in home_paths:
        if home:
            replacements.extend((form, "<home>") for form in _path_forms(home))
    # Longest first keeps a configured child root more specific than home.
    for form, label in sorted(set(replacements), key=lambda row: len(row[0]), reverse=True):
        text = re.sub(re.escape(form), label,
                      text, flags=re.IGNORECASE if os.name == "nt" else 0)
    if _contains_absolute_path(text):
        text = "details omitted"
    detail = text[:max(0, int(max_chars))]
    return ("%s: %s" % (type(exc).__name__, detail)) if include_type else detail
