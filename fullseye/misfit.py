"""形の合わない入力で計算できなかった時の知らせ。What to tell when an operator could not use its input.

A colour picture for an operator that works on grey ones, or a picture where contours are expected, is answered in 1.x with
a stand-in: 0, an all-zero picture, no contours, or the input itself. A 0 reads like "no defect", so it is said every time.
The stand-in stays as it is; ``api._run_told`` finds the case, this module writes the sentence and warns.
"""
import atexit
import hashlib
import os
import sys
import threading
import time
import warnings
from types import SimpleNamespace

import numpy as np

import backend_safe as _bs

#: These give 0 for a colour picture without any error: the colour axis is read as a third direction of the picture.
#: Checked against ``channel_mode="split"``, where all of them find something (tests/test_misfit_notices.py).
SILENT_ZERO = frozenset(("reg_erode", "reg_open", "sk_clear_border", "erosion_seq", "r3_eliminate_runs",
                         "alife_reaction_bz", "r3_runlength_distribution", "hx_estimate_tilt_zc"))

_SHOWN = {     # what came back instead of an answer
    "number": ("0", "0"),
    "numbers": ("zeros only", "全部 0"),
    "zeros": ("a picture of zeros", "全部 0 の画像"),
    "none": ("no contours", "輪郭なし"),
    "same": ("the input itself, not processed", "入力そのまま(処理していない画像)"),
    "other": ("a stand-in value", "代わりの値"),
}
_NEEDS = {     # what the operator wants, for the kinds without a one-line remedy
    "points": ("an (N, 3) list of points", "(N, 3) の点の列"), "keypoints": ("an (N, 2) list of points", "(N, 2) の点の列"),
    "signal": ("a 1-D signal", "1 次元の信号"), "volume": ("a volume (Z, H, W)", "立体 (Z, H, W)"),
    "video": ("a video (T, H, W)", "動画 (T, H, W)"), "color": ("a colour picture (H, W, 3)", "カラー画像 (H, W, 3)"),
    "rgbimage": ("a colour picture (H, W, 3)", "カラー画像 (H, W, 3)"),
    "qimage": ("a quaternion picture (H, W, 4)", "四元数の画像 (H, W, 4)"),
    "lightfield": ("a light field (U, V, H, W)", "ライトフィールド (U, V, H, W)"),
    "beatcube": ("a radar cube with 3 axes", "3 軸のレーダーのデータ"), "counts": ("a photon histogram", "光子の数の分布"),
    "matrix": ("a matrix", "行列"), "cimage": ("a complex picture", "複素数の画像"),
}
_FIX_COLOUR = "fullseye.apply(fullseye.apply(image, 'rgb1_to_gray'), %r)"
_FIX_ALPHA = "fullseye.apply(fullseye.apply(image[..., :3], 'rgb1_to_gray'), %r)"
_FIX_MASK = "fullseye.run_pipeline(%s, ['rgb1_to_gray', 'otsu', %r])"
_FIX_CONTOUR = "fullseye.run_pipeline(image, ['edges_sub_pix', %r])"


def _came_back(out, v):
    if isinstance(out, dict):
        return "other" if out.get("cs") else "none"
    a = np.asarray(out)
    if a.ndim == 0 or a.size == 1:
        return "number" if not a.any() else "other"
    if not a.any():
        return "zeros" if a.ndim > 1 else "numbers"
    if isinstance(v, np.ndarray) and a.shape == v.shape and np.array_equal(a, np.clip(np.nan_to_num(v), 0.0, 1.0)):
        return "same"
    return "other"


def _explain(e, notice, name) -> None:
    """Put the sentence *notice* in front of the text of *e*, when that text does not name the operator.

    With ``on_error="raise"`` the user otherwise read "tuple index out of range" or "structure and input must have equal rank".
    The exception object, its type and its own text (now in brackets) stay. / 例外の型と元の文は残し、何をすればよいかを先に言う。
    """
    was, args = str(e), e.args
    if was.startswith(notice["en"]):            # the operator said it itself (see explain_colour)
        return
    if name in was:
        done = False
    else:
        text = notice["en"] + (" (%s)" % was if was else "")
        try:
            e.args = (text,)
            done = str(e) == text
        except Exception:                       # noqa: BLE001 - an exception with rules of its own keeps its text
            done = False
        if not done:
            e.args = args
    if not done and hasattr(e, "add_note"):
        e.add_note("fullseye: " + notice["en"])


def explain_colour(e, v, name) -> None:
    """For an operator on grey pictures called without ``apply``: put the sentence about a colour picture in front of *e*.

    Nothing happens when *v* is not a colour picture. / apply を通さない呼び方でも、カラー画像には同じ案内の文を出す。
    """
    if np.ndim(v) == 3 and np.shape(v)[-1] in (3, 4):
        op = SimpleNamespace(name=name, diagnostic_name=name, in_kind="image")
        _explain(e, sentence(op, v, refused=True), name)


def sentence(op, v, out=None, *, refused=False):
    """The notice for *op* given *v*, as ``{"en": ..., "ja": ...}``. *refused*: nothing came back, the call raised."""
    name = op.diagnostic_name
    colour = op.in_kind in ("image", "region")
    if colour:
        rgba = v.shape[-1] == 4
        fix = (_FIX_MASK % ("image[..., :3]" if rgba else "image", name) if op.in_kind == "region"
               else (_FIX_ALPHA if rgba else _FIX_COLOUR) % name)
        why = ("this is a colour picture and %r works on %s" % (name, "masks" if op.in_kind == "region" else "grey ones"),
               "カラー画像なので %r は計算できません" % name)
        do = ("Make it grey first, e.g. %s." % fix, "先に白黒にしてください(例: %s)。" % fix)
        then = ("fullseye 2.0.0 will refuse a colour picture here.", "2.0.0 では、ここでカラー画像を断ります。")
    else:
        if op.in_kind == "contour":
            need, fix = ("contours", "輪郭"), _FIX_CONTOUR % name
            do = ("Find the contours first, e.g. %s." % fix, "先に輪郭を取り出してください(例: %s)。" % fix)
        else:
            need = _NEEDS.get(op.in_kind, ("another kind of data (%s)" % op.in_kind, "別の種類のデータ(%s)" % op.in_kind))
            do = ("See fullseye.op_find(%r)." % name, "使い方は fullseye.op_find(%r) にあります。" % name)
        shape = tuple(np.shape(v))
        why = ("%r needs %s and got an array of shape %s" % (name, need[0], shape),
               "%r に要るのは%sですが、形 %s の配列が渡されたので計算できません" % (name, need[1], shape))
        then = ("fullseye 2.0.0 will raise an error here.", "2.0.0 では、ここでエラーになります。")
    if refused:
        return {"en": "Not computed: %s. %s" % (why[0], do[0]), "ja": "%s。%s" % (why[1], do[1])}
    shown = _SHOWN[_came_back(out, v)]
    return {"en": "Not computed: %s, so the answer is %s. %s %s" % (why[0], shown[0], do[0], then[0]),
            "ja": "%s。答えの代わりに%sを返しました。%s%s" % (why[1], shown[1], do[1], then[1])}


def notes(events, lang="ja"):
    """The sentences in *events* (``backend_safe.events_since``), each once, in Japanese or else in English."""
    return list(dict.fromkeys(e["notice"]["ja" if lang == "ja" else "en"] for e in events if e.get("notice")))


# ---- one warning per call, but not hundreds from one loop ------------------------------------------------ #
_BURST = 2.0                       # seconds: calls from the same line closer than this belong together
_LOCK = threading.Lock()
_LINES: dict = {}                  # (file, line, (op, channels)) -> [calls, time of the last call, calls already reported, text]
_PICTURE_LIMIT = 3
# 演算子と通知種別ごとの指紋。案内後は None。 / Fingerprints by operator and kind, or None after the summary.
_PICTURES = {}
_LIBRARY = os.path.normcase(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_OWN = frozenset(("api.py", "engine.py", "backend_safe.py", "fslib.py", "backends.py", "unified.py", "tiled.py", "studio.py", "fullseye_time.py",
                  "misfit.py", "opassist.py", "ops.py", "backends_auto.py", "backends_xldgeom.py",
                  "backends_halcon_ext.py", "accel_label.py", "match3d.py", "objmodel3d.py", "regionprops3d.py",
                  "measure3d.py", "objtable.py", "contourfeat.py", "backends_regions2.py", "backends_regions3.py",
                  "shapestats.py", "image_gray.py", "blob2d.py"))


def _caller():
    """The first frame outside the library's entry points."""
    frame = sys._getframe(2)
    while frame.f_back is not None:
        folder, name = os.path.split(frame.f_code.co_filename)
        folder = os.path.normcase(folder)
        if not (name in _OWN and folder in (_LIBRARY, os.path.join(_LIBRARY, "fullseye"))
                or name == "__init__.py" and folder == os.path.join(_LIBRARY, "fullseye")
                or name == "contextlib.py"):
            break
        frame = frame.f_back
    return frame


def tell(name, text, form=None):
    """Warn at the caller's line. In a loop: the 1st, 10th, 100th, ... call, and the total at the end."""
    if not _bs._WARN_ONCE:                                   # FULLSEYE_QUIET_FALLBACK
        return
    frame, now = _caller(), time.monotonic()
    key = (frame.f_code.co_filename, frame.f_lineno, (name, form))
    with _LOCK:
        if not _LINES:
            atexit.register(_totals)
        elif len(_LINES) > 4096 and key not in _LINES:       # generated code: do not grow without end
            _LINES.pop(next(iter(_LINES)))
        row = _LINES.setdefault(key, [0, -_BURST, 0, text])
        burst = now - row[1] < _BURST
        row[0], row[1], row[3] = row[0] + 1, now, text
        count = row[0]
        if burst and str(count).strip("0") != "1":
            return
        since, row[2] = count - row[2], count
    more = "" if count == 1 else " (call %d of this line%s)" % (count, ", %d since the last notice" % since if since > 1 else "")
    warnings.warn_explicit("fullseye: %s%s" % (text, more), _bs.FullseyeFallbackWarning, key[0], key[1],
                           module=frame.f_globals.get("__name__"), registry=frame.f_globals.setdefault("__warningregistry__", {}))


def _totals():
    for (file, line, _), (count, _, said, text) in list(_LINES.items()):
        if count > said:
            try:
                warnings.warn_explicit("fullseye: %s (%d calls of this line in all)" % (text, count),
                                       _bs.FullseyeFallbackWarning, file, line)
            except Exception:                                # noqa: BLE001 - a filter "error" must not break the exit
                pass


def _reset_warning_counts():
    """通知の回数制限を初期化する。 / Re-arm warnings with counts."""
    with _LOCK:
        _LINES.clear()
        _PICTURES.clear()


def _reset_after_fork():
    """子プロセスでは画像の通知枠を初期化する。 / Start a fresh picture allowance in the child."""
    global _LOCK
    _LOCK = threading.Lock()
    _PICTURES.clear()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_after_fork)


def _tell_picture(name, kind, text, picture):
    """通知の種類ごとに異なる先頭の画像を知らせる。 / Warn for the first distinct pictures of each kind."""
    if not _bs._WARN_ONCE:
        return
    with _LOCK:
        seen = _PICTURES.setdefault((name, kind), set())
        if seen is None:
            return
        pixels = np.ascontiguousarray(picture)
        if pixels.dtype.hasobject:
            pixels = pixels.astype(np.float64)
        fingerprint = (pixels.shape, pixels.dtype, hashlib.blake2b(pixels, digest_size=16).digest())
        if fingerprint in seen:
            return
        if len(seen) == _PICTURE_LIMIT:
            _PICTURES[name, kind] = None
            text = f"{name} ({kind}): more pictures of this kind follow. They give no further warning."
        else:
            seen.add(fingerprint)
    frame = _caller()
    # 同じ文面でも規定回数は表示する。 / Apply warning filters with no earlier message in the registry.
    warnings.warn_explicit(f"fullseye: {text}", _bs.FullseyeFallbackWarning, frame.f_code.co_filename,
                           frame.f_lineno, module=frame.f_globals.get("__name__"), registry={})


def advise(name, why, why_ja, *, returned, recovery, picture=None, kind):
    """Warn about a measurement that was computed as asked; nothing goes into the ledger. / 注意だけ。台帳には入れない。"""
    name = getattr(_bs._TL, "op", None) or name
    notice = {"en": f"{name}: {why}. {returned[0]} {recovery[0]}", "ja": f"{name}: {why_ja}。{returned[1]}{recovery[1]}"}
    _bs.advise(name, kind, notice)
    if picture is not None:
        tell_advice(name, kind, [notice], picture)
    return notice


def tell_advice(name, kind, notices, picture):
    """One warning for all *notices* of a call. / 1 回の呼び出しの注意を、1 つの警告にまとめる。"""
    if notices:
        _tell_picture(getattr(_bs._TL, "op", None) or name, kind, " ".join(n["en"] for n in notices), picture)
