# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""motionio — 動きのデータを読む: BVH(モーションキャプチャ)とイベントカメラの (x, y, t, p)。

Studio のドラッグ・アンド・ドロップ(2026-10-03、ユーザー「Physical AI で使われるデータ形式も読んで表示」)の読み手。
stdlib + numpy だけ。

* **BVH**(Biovision Hierarchy)—— 骨格の階層(ROOT / JOINT / End Site、OFFSET、CHANNELS)と各コマの値。
  ``read_bvh`` は順運動学までやって、各コマの関節の世界座標 ``(T, J, 3)`` を返す。回転の CHANNELS は書かれた順に
  **内因的**に掛ける(``Zrotation Xrotation Yrotation`` なら R = Rz·Rx·Ry、度)。
  門: 手で計算できる骨格(根を Z まわりに 90° 回すと (0, 1, 0) の子は (−1, 0, 0))。
* **イベントカメラ** —— 1 行 1 イベントの (x, y, t, p)。列の順は形式でばらばら(N-MNIST の txt は x y t p、
  機種によっては csv が x, y, p, t の順 …)なので、見出しがあれば名前で、無ければ**中身で**決める: 時刻 = 単調非減少で
  幅が最大の列、極性 = 2 値({0, 1} か {−1, 1})の列、残り 2 つが x, y(整数)。
  ``events_to_frames`` が極性つきのコマ (T, H, W)(ON = +1、OFF = −1 の和)に積む = 動画として見られる。
"""
from __future__ import annotations

import io
import math
import os
import operator
import zipfile

import numpy as np

__all__ = [
    "read_bvh", "read_events", "events_to_frames",
    "MAX_EVENT_DIMENSION", "MAX_EVENT_FRAME_BYTES", "MAX_EVENT_ARRAY_BYTES",
]

# 画像の一辺とフレーム化バッファの上限。/ Explicit bounds for untrusted event files.
MAX_EVENT_DIMENSION = 1 << 16
MAX_EVENT_FRAME_BYTES = 512 * 1024 * 1024
# NPY/NPZ event arrays have the same explicit 512 MiB budget as frame output.
# 入力配列も frame 出力と同じ 512 MiB を超えたら、確保前に拒否する。
MAX_EVENT_ARRAY_BYTES = MAX_EVENT_FRAME_BYTES
_MAX_EVENT_NPY_HEADER_BYTES = 10_000


# ── BVH ──────────────────────────────────────────────────────────────────────────── #
def _rot(axis: str, deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    if axis == "X":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == "Y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    if axis == "Z":
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    raise ValueError("read_bvh: unknown rotation axis %r" % axis)


def read_bvh(path) -> dict:
    """BVH を読み、骨格と全コマの関節の世界座標を返す。

    Returns:
        ``names`` 関節名(End Site は ``<親>_end``)、``parents``(根は −1)、``offsets`` (J, 3)、
        ``positions`` (T, J, 3) 世界座標、``frame_time`` [s]、``channels``(関節ごとの CHANNELS の名前)、
        ``motion`` (T, C) の生の値。

    Raises:
        ValueError: HIERARCHY / MOTION が無い、括弧の対応が崩れている、未知の
        CHANNELS 名がある、コマの値の数が CHANNELS の合計と違う、または順運動学の
        結果が有限でない。
    """
    with open(os.fspath(path), "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    try:
        return _bvh_from_text(text)
    except (IndexError, ValueError) as exc:
        reason = str(exc)
        if reason.startswith("read_bvh: "):
            raise
        raise ValueError("read_bvh: %s is damaged or cut off (%s)" % (os.fspath(path), reason)) from exc


def _bvh_from_text(text: str) -> dict:
    """:func:`read_bvh` for the text of the file."""
    head, sep, motion = text.partition("MOTION")
    if "HIERARCHY" not in head or not sep:
        raise ValueError("read_bvh: HIERARCHY と MOTION の両方が要る")
    tok = head.split()
    names, parents, offsets, channels, channel_specs = [], [], [], [], []
    stack: list[int] = []
    i = tok.index("HIERARCHY") + 1
    while i < len(tok):
        t = tok[i]
        if t in ("{", "End", "OFFSET", "CHANNELS") and not names or t in ("OFFSET", "CHANNELS") and not stack:
            raise ValueError("read_bvh: %r before the first ROOT or outside of its braces" % t)
        if t in ("ROOT", "JOINT"):
            names.append(tok[i + 1]); parents.append(stack[-1] if stack else -1)
            offsets.append(np.zeros(3)); channels.append([]); channel_specs.append([])
            i += 2
        elif t == "End":                                             # End Site
            names.append(names[stack[-1]] + "_end"); parents.append(stack[-1])
            offsets.append(np.zeros(3)); channels.append([]); channel_specs.append([])
            i += 2
        elif t == "{":
            stack.append(len(names) - 1); i += 1
        elif t == "}":
            if not stack:
                raise ValueError("read_bvh: '}' が多い(括弧の対応が崩れている)")
            stack.pop(); i += 1
        elif t == "OFFSET":
            offset = np.array([float(v) for v in tok[i + 1:i + 4]])
            if offset.size != 3:
                raise ValueError("read_bvh: OFFSET of joint %r has %d numbers, not 3" % (names[stack[-1]], offset.size))
            offsets[stack[-1]] = offset                              # 開いている節(End Site も)
            i += 4
        elif t == "CHANNELS":
            joint = names[stack[-1]]
            try:
                n = int(tok[i + 1])
            except (IndexError, TypeError, ValueError):
                raise ValueError("read_bvh: joint %r has an invalid CHANNELS count %r"
                                 % (joint, tok[i + 1] if i + 1 < len(tok) else None)) from None
            if n < 0:
                raise ValueError("read_bvh: joint %r has a negative CHANNELS count %d" % (joint, n))
            written = tok[i + 2:i + 2 + n]
            if len(written) != n:
                raise ValueError("read_bvh: joint %r declares %d CHANNELS but only %d names remain"
                                 % (joint, n, len(written)))
            specs = []
            for name in written:
                lower = name.lower()
                if lower not in {"xposition", "yposition", "zposition",
                                 "xrotation", "yrotation", "zrotation"}:
                    raise ValueError("read_bvh: joint %r has unknown CHANNELS name %r"
                                     % (joint, name))
                kind = "position" if lower.endswith("position") else "rotation"
                specs.append((kind, lower[0].upper()))
            channels[stack[-1]] = written
            channel_specs[stack[-1]] = specs
            i += 2 + n
        else:
            i += 1
    if stack:
        raise ValueError("read_bvh: '{' が閉じていない")
    mt = motion.split()
    try:
        n_frames = int(mt[mt.index("Frames:") + 1])
        k = mt.index("Time:")
        frame_time = float(mt[k + 1])
    except (ValueError, IndexError):
        raise ValueError("read_bvh: MOTION に 'Frames:' と 'Frame Time:' が要る") from None
    if not math.isfinite(frame_time):
        raise ValueError("read_bvh: frame time must be finite")
    vals = np.array([float(v) for v in mt[k + 2:]], dtype=np.float64)
    if not np.isfinite(vals).all():
        raise ValueError("read_bvh: motion values must be finite")
    n_ch = sum(len(c) for c in channels)
    if n_ch == 0 or vals.size != n_frames * n_ch:
        raise ValueError("read_bvh: 値が %d 個(コマ %d × CHANNELS %d = %d のはず)"
                         % (vals.size, n_frames, n_ch, n_frames * n_ch))
    M = vals.reshape(n_frames, n_ch)
    J = len(names)
    off = np.array(offsets)
    if not np.isfinite(off).all():
        raise ValueError("read_bvh: offsets must be finite")
    pos = np.zeros((n_frames, J, 3))
    with np.errstate(over="ignore", invalid="ignore"):
        for fr in range(n_frames):
            c = 0
            R_w = [None] * J
            for j in range(J):
                R = np.eye(3)
                tr = off[j].copy()
                for kind, axis in channel_specs[j]:
                    v = M[fr, c]; c += 1
                    if kind == "position":                         # 平行移動 = OFFSET + 値(根の位置もこれ)
                        tr["XYZ".index(axis)] += v
                    else:
                        R = R @ _rot(axis, v)
                p = parents[j]
                if p < 0:
                    R_w[j] = R
                    pos[fr, j] = tr
                else:
                    R_w[j] = R_w[p] @ R
                    pos[fr, j] = pos[fr, p] + R_w[p] @ tr
    if not np.isfinite(pos).all():
        raise ValueError("read_bvh: joint positions must be finite (forward kinematics overflowed)")
    return {"names": names, "parents": np.array(parents), "offsets": off, "positions": pos,
            "frame_time": frame_time, "channels": channels, "motion": M}


# ── イベントカメラ ─────────────────────────────────────────────────────────────────── #
_ALIASES = {"x": ("x", "col", "u"), "y": ("y", "row", "v"), "t": ("t", "ts", "time", "timestamp"),
            "p": ("p", "pol", "polarity", "on")}


def _guess_columns(A: np.ndarray) -> dict:
    """見出しの無い (N, 4) の列を中身で x, y, t, p に割り当てる。"""
    cols = list(range(A.shape[1]))
    binary = [c for c in cols if set(np.unique(A[:, c][:4096]).tolist()) <= {0.0, 1.0, -1.0}]
    if not binary:
        raise ValueError("read_events: 極性の列(値が 0/1 か −1/1)が無い")
    pcol = binary[-1]
    rest = [c for c in cols if c != pcol]
    mono = [c for c in rest if np.all(np.diff(A[:, c]) >= 0)]
    if not mono:
        raise ValueError("read_events: 時刻の列(単調非減少)が無い —— 時刻順に並んでいない?")
    # ★ 値域(ptp)最大の単調列を時刻にすると、左→右に掃く縁の x(0..239 px)が
    #   秒単位の t(0..0.1)に勝って x と t が入れ替わった(2026-10-07)。
    #   x・y は画素座標なので整数値。時刻は「整数でない単調列」を優先し、
    #   決まらなければ推測せず拒否する(見出しを付ければ名前で読める)。
    integral = {c: bool(np.all(A[:, c] == np.round(A[:, c]))) for c in rest}
    frac_mono = [c for c in mono if not integral[c]]
    if len(frac_mono) == 1:
        tcol = frac_mono[0]
    elif not frac_mono and len(mono) == 1:
        tcol = mono[0]
    else:
        raise ValueError("read_events: 時刻の列を一意に決められない(単調な列 %s、うち整数でない列 %s)"
                         " —— 見出し行 'x y t p' を付けてください" % (mono, frac_mono))
    xy = [c for c in rest if c != tcol]
    if not all(integral[c] for c in xy):
        raise ValueError("read_events: x・y の候補 %s が整数値でない(画素座標でない)"
                         " —— 見出し行 'x y t p' を付けてください" % xy)
    return {"x": xy[0], "y": xy[1], "t": tcol, "p": pcol}


def _event_npy_header(stream, src: str) -> int:
    """Read only an event NPY header / event NPY の見出しだけを上限付きで読む。"""
    try:
        version = np.lib.format.read_magic(stream)
    except (EOFError, ValueError) as exc:
        raise ValueError("read_events: %s has an invalid NPY header (%s)" % (src, exc)) from None
    if version == (1, 0):
        length_size = 2
        read_header = np.lib.format.read_array_header_1_0
    elif version in ((2, 0), (3, 0)):
        length_size = 4
        read_header = np.lib.format.read_array_header_2_0
    else:
        raise ValueError("read_events: %s has an unsupported NPY version %r" % (src, version))
    length_raw = stream.read(length_size)
    if len(length_raw) != length_size:
        raise ValueError("read_events: %s has a truncated NPY header length" % src)
    header_size = int.from_bytes(length_raw, "little")
    if header_size > _MAX_EVENT_NPY_HEADER_BYTES:
        raise ValueError("read_events: %s declares a %d-byte NPY header, over the %d-byte limit"
                         % (src, header_size, _MAX_EVENT_NPY_HEADER_BYTES))
    header = stream.read(header_size)
    if len(header) != header_size:
        raise ValueError("read_events: %s has a truncated NPY header" % src)
    try:
        shape, _fortran, dtype = read_header(io.BytesIO(length_raw + header),
                                              max_header_size=_MAX_EVENT_NPY_HEADER_BYTES)
    except (EOFError, SyntaxError, TypeError, ValueError) as exc:
        raise ValueError("read_events: %s has an invalid NPY header (%s)" % (src, exc)) from None
    if dtype.hasobject:
        raise ValueError("read_events: %s has an object NPY dtype; refusing before allocation" % src)
    try:
        dims = tuple(operator.index(dim) for dim in shape)
    except TypeError:
        raise ValueError("read_events: %s has non-integer NPY dimensions %r" % (src, shape)) from None
    if any(dim < 0 for dim in dims):
        raise ValueError("read_events: %s has a negative NPY dimension %r" % (src, dims))
    raw_bytes = math.prod(dims) * dtype.itemsize
    if raw_bytes > MAX_EVENT_ARRAY_BYTES:
        raise ValueError("read_events: %s declares %d raw bytes, over the %d-byte limit; "
                         "refusing before allocation"
                         % (src, raw_bytes, MAX_EVENT_ARRAY_BYTES))
    return raw_bytes


def _check_event_npy(path: str) -> None:
    """Validate NPY size before NumPy materialises it / NPY を確保前に検査する。"""
    with open(path, "rb") as stream:
        raw_bytes = _event_npy_header(stream, path)
        payload_bytes = os.fstat(stream.fileno()).st_size - stream.tell()
    if payload_bytes != raw_bytes:
        raise ValueError("read_events: %s declares %d raw bytes but contains %d bytes"
                         % (path, raw_bytes, payload_bytes))


def _check_event_npz(path: str) -> None:
    """Validate selected NPZ members before they are decompressed / NPZ を展開前に検査する。"""
    try:
        with zipfile.ZipFile(path, "r") as archive:
            members = [(info.filename[:-4], info) for info in archive.infolist()
                       if not info.is_dir() and info.filename.endswith(".npy")]
            if not members:
                raise ValueError("read_events: %s contains no NPY arrays" % path)
            keys = [key for key, _info in members]
            if len(set(keys)) != len(keys):
                raise ValueError("read_events: %s contains duplicate NPY member names" % path)
            if all(any(alias in keys for alias in aliases) for aliases in _ALIASES.values()):
                selected = [next((key, info) for key, info in members if key in aliases)
                            for aliases in _ALIASES.values()]
            else:
                selected = members[:1]
            total_raw_bytes = 0
            for key, info in selected:
                with archive.open(info, "r") as stream:
                    raw_bytes = _event_npy_header(stream, "%s:%s" % (path, key))
                    payload_bytes = info.file_size - stream.tell()
                if payload_bytes != raw_bytes:
                    raise ValueError("read_events: %s:%s declares %d raw bytes but ZipInfo.file_size "
                                     "contains %d bytes" % (path, key, raw_bytes, payload_bytes))
                total_raw_bytes += raw_bytes
                if total_raw_bytes > MAX_EVENT_ARRAY_BYTES:
                    raise ValueError("read_events: %s declares %d raw bytes across selected arrays, over "
                                     "the %d-byte limit; refusing before allocation"
                                     % (path, total_raw_bytes, MAX_EVENT_ARRAY_BYTES))
    except zipfile.BadZipFile as exc:
        raise ValueError("read_events: %s is not a valid NPZ archive (%s)" % (path, exc)) from None


def read_events(path) -> dict:
    """イベントカメラのイベント列を読む(.txt / .csv / .npy / .npz)。

    Returns:
        ``x``・``y``(int64)、``t``(float64、ファイルの単位のまま)、``p``(int8、+1 / −1)、``columns``
        (どの列をどれと読んだか —— 推定したなら ``guessed=True``)、``shape``(x・y の最大 + 1)。
        座標は ``0 <= x,y < MAX_EVENT_DIMENSION`` に制限する(画像の一辺の上限)。
    """
    p_ = os.fspath(path)
    ext = os.path.splitext(p_)[1].lower()
    named = None
    if ext in (".npy", ".npz"):
        if ext == ".npy":
            _check_event_npy(p_)
        else:
            _check_event_npz(p_)
        obj = np.load(p_, allow_pickle=False)
        try:
            if isinstance(obj, np.lib.npyio.NpzFile):
                keys = list(obj.keys())
                if all(any(a in keys for a in al) for al in _ALIASES.values()):
                    named = {k: np.asarray(obj[next(a for a in al if a in keys)]) for k, al in _ALIASES.items()}
                    A = None
                else:
                    A = np.asarray(obj[keys[0]])
            else:
                A = obj
        finally:
            if isinstance(obj, np.lib.npyio.NpzFile):
                obj.close()
        if named is None and A.dtype.names:
            nm = A.dtype.names
            named = {k: np.asarray(A[next(a for a in al if a in nm)]) for k, al in _ALIASES.items()}
    else:
        with open(p_, "r", encoding="utf-8", errors="replace") as f:
            first = f.readline()
        delim = "," if "," in first else None
        has_head = any(ch.isalpha() for ch in first.replace("e-", "").replace("e+", ""))
        try:
            A = np.loadtxt(p_, delimiter=delim, skiprows=1 if has_head else 0, ndmin=2)
        except ValueError as exc:
            raise ValueError("read_events: %s: %s" % (p_, exc)) from None
        if has_head:
            hdr = [h.strip().lower() for h in (first.split(",") if delim else first.split())]
            if A.shape[1] < len(hdr):
                raise ValueError("read_events: %s: the header names %d columns, but the rows have %d; the file is damaged or cut off"
                                 % (p_, len(hdr), A.shape[1]))
            try:
                named = {k: A[:, next(hdr.index(a) for a in al if a in hdr)] for k, al in _ALIASES.items()}
            except StopIteration:
                raise ValueError("read_events: 見出し %s に x, y, t, p が揃っていない" % hdr) from None
    guessed = False
    if named is None:
        A = np.asarray(A, np.float64)
        if A.ndim != 2 or A.shape[1] != 4 or A.shape[0] < 1:
            raise ValueError("read_events: (N, 4) の x, y, t, p が要る(形 %s)" % (A.shape,))
        cols = _guess_columns(A)
        named = {k: A[:, c] for k, c in cols.items()}
        guessed = True
        colmap = cols
    else:
        colmap = "by name"
    try:
        raw_cols = {k: np.asarray(named[k]) for k in ("x", "y", "t", "p")}
    except (TypeError, ValueError):
        raise ValueError("read_events: named x, y, t, p must be numeric 1-D arrays") from None
    sizes = {a.size for a in raw_cols.values()}
    if any(a.ndim != 1 for a in raw_cols.values()) or len(sizes) != 1:
        raise ValueError("read_events: named x, y, t, p must be 1-D arrays of equal length")
    try:
        cols = {k: np.asarray(v, np.float64) for k, v in raw_cols.items()}
    except (TypeError, ValueError, OverflowError):
        raise ValueError("read_events: named x, y, t, p must be numeric 1-D arrays") from None
    x_raw, y_raw, t, p_raw = (cols[k] for k in ("x", "y", "t", "p"))
    if (not np.isfinite(x_raw).all() or not np.isfinite(y_raw).all()
            or not np.array_equal(x_raw, np.rint(x_raw))
            or not np.array_equal(y_raw, np.rint(y_raw))):
        raise ValueError("read_events: named x and y coordinates must be finite integers")
    if (x_raw.size and (x_raw.min() < 0 or y_raw.min() < 0
                        or x_raw.max() >= MAX_EVENT_DIMENSION
                        or y_raw.max() >= MAX_EVENT_DIMENSION)):
        raise ValueError("read_events: coordinates must be in [0, %d)" % MAX_EVENT_DIMENSION)
    x = x_raw.astype(np.int64)
    y = y_raw.astype(np.int64)
    if not np.isfinite(t).all():
        raise ValueError("read_events: event times must be finite")
    if not np.isfinite(p_raw).all():
        raise ValueError("read_events: polarity must contain only finite values")
    pol = np.where(p_raw > 0, 1, -1).astype(np.int8)
    return {"x": x, "y": y, "t": t, "p": pol, "columns": colmap, "guessed": guessed,
            "shape": (int(y.max()) + 1 if y.size else 0, int(x.max()) + 1 if x.size else 0)}


def events_to_frames(events: dict, n_frames: int = 32, shape=None) -> np.ndarray:
    """イベントを時間で n_frames に等分し、画素ごとに極性を足したコマ (T, H, W) にする(ON = +1、OFF = −1)。

    全イベントの極性の和はコマの総和と一致する(既定の ``shape`` では落とすイベントは無い。``shape`` を明示すると、
    その外に落ちるイベントは捨てるので、その分だけ和は合わない)。

    空の入力(``events`` が空の dict)は ValueError。
    The output allocation is refused when ``T*H*W*itemsize`` exceeds
    ``MAX_EVENT_FRAME_BYTES``; this check runs before ``numpy.zeros``.
    """
    if isinstance(events, dict) and len(events) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("events_to_frames: events is empty — pass a non-empty dict")
    try:
        x, y, t, p = (np.asarray(events[k]) for k in ("x", "y", "t", "p"))
        H_raw, W_raw = shape if shape is not None else events["shape"]
        T_raw = n_frames
        H, W, T = int(H_raw), int(W_raw), int(T_raw)
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError("events_to_frames: n_frames and shape must be positive integers") from None
    if (isinstance(T_raw, (bool, np.bool_)) or isinstance(H_raw, (bool, np.bool_))
            or isinstance(W_raw, (bool, np.bool_))
            or T != T_raw or H != H_raw or W != W_raw
            or T < 1 or H < 1 or W < 1):
        raise ValueError("events_to_frames: n_frames と shape は正")
    sizes = {a.size for a in (x, y, t, p)}
    if any(a.ndim != 1 for a in (x, y, t, p)) or len(sizes) != 1:
        raise ValueError("events_to_frames: x, y, t, p must be 1-D arrays of equal length")
    frame_bytes = T * H * W * np.dtype(np.float64).itemsize
    if frame_bytes > MAX_EVENT_FRAME_BYTES:
        raise ValueError("events_to_frames: requested %d bytes exceeds the %d-byte limit"
                         % (frame_bytes, MAX_EVENT_FRAME_BYTES))
    out = np.zeros((T, H, W), np.float64)
    if t.size == 0:
        return out
    if not np.isfinite(t).all():
        raise ValueError("events_to_frames: event times must be finite")
    span = float(t.max() - t.min())
    k = np.zeros(t.size, np.int64) if span <= 0 else np.minimum(((t - t.min()) / span * T).astype(np.int64), T - 1)
    ok = (x >= 0) & (x < W) & (y >= 0) & (y < H)
    np.add.at(out, (k[ok], y[ok], x[ok]), p[ok].astype(np.float64))
    return out
