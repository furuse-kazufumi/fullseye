"""Shared safety net for library-backed operators.

Every backend wraps its op functions with an exception guard. The old fallback
was `return v` (the input), which had two defects the 2026-08-12 audit found:

  * it does NOT strip NaN/Inf that libraries emit on degenerate inputs (e.g.
    scipy.signal.wiener / skimage.denoise_wavelet / SimpleITK.LaplacianSharpening
    on a constant image) — np.clip does not remove NaN, so the whole pipeline
    score becomes NaN;
  * it returns the *input* even when the declared out_sort is region / feature /
    contour, so a failed segmentation returns a continuous grayscale image where
    a binary region is required (a type-contract violation).

`sanitize` centralises a finite-safe, sort-aware fallback: a failed or non-finite
op degrades to a valid, benign value of the DECLARED sort, derived from the input.
"""
from __future__ import annotations

import numpy as np

import os
import sys
import threading
import warnings
from collections import deque
from contextlib import contextmanager

import tilestat as _tilestat

# --------------------------------------------------------------------------- #
# Fallback ledger — the ONE mediator every fail-soft wrapper reports to.
#
# 2026-09-02 audit: 23 backend files each carried a private ``_safe`` that swallowed
# ``Exception`` and recorded nothing, so the strict mode / error ring that lived in
# ``backends.py`` covered exactly one of 24 wrapper families.  A permanently broken
# op (an API that raises on every input) was indistinguishable from a working
# identity op — for evolution, difftest, coverage and the user alike.
#
# The contradiction is real (TRIZ: reliability #27 / ease of use #33 vs measurement
# accuracy #28 / detectability #37): the facade must not crash a user's pipeline,
# yet every degradation must be visible.  It is resolved by SEPARATION, not by
# picking a side:
#   * in SPACE   — inner wrappers may degrade but must report here (``guard``);
#                  the OUTER layer (``api.apply``) decides what to do about it;
#   * by CONDITION — the caller chooses ``on_error="fallback" | "warn" | "raise"``
#                  (or the env var FULLSEYE_ON_ERROR / IMGEVOLVE_STRICT_BACKENDS);
#   * in TIME    — the default path warns ONCE per op (``FullseyeFallbackWarning``)
#                  so a notebook user sees it and a long batch is not spammed;
#   * feedback   — ``fallbacks()`` / ``fallback_counts()`` expose the ledger so CI can
#                  assert "no op fell back on the structured probe set".
# See docs/design/TRIZ_DESIGN_PATTERN_MATRIX.md for the pattern mapping.
# --------------------------------------------------------------------------- #

class FullseyeFallbackWarning(RuntimeWarning):
    """An operator failed and a sort-valid fallback value was returned instead.

    Emitted once per op name on the default (``on_error="fallback"``) path.  Silence
    with ``warnings.filterwarnings("ignore", category=FullseyeFallbackWarning)``;
    turn it into an exception with ``on_error="raise"``.
    """


class MissingDependencyError(ImportError):
    """An op needs an optional library (scikit-image / OpenCV / …) that is not installed here.

    **Fail-closed, whatever the policy.** :func:`guard`, the per-backend wrapper families and
    ``api.apply`` (``on_error="fallback"`` / ``"warn"``) all let this exception propagate instead
    of degrading to a sort-valid fallback, because the alternative was worse than a crash: on
    2026-10-25 a probe ran every image/region op in a numpy+scipy-only build and **89 ops ran
    without any exception and returned a different answer** (23 region features all returned
    the area ratio, ``*_circle`` morphology used a square, ``skeleton`` was the identity, …).
    The message names the op, the missing import, the pip package and the ``fullseye[<extra>]``
    line, so ``studio_errors`` can show the user what to install.

    Where a numpy-only path with the *same* answer exists it is used instead
    (``numpy_twins``); this error is for the ops that have no such twin.
    """

    def __init__(self, op, module, why="", pip=None, extra=None):
        self.op, self.module, self.why, self.pip, self.extra = op, module, why, pip, extra
        want = []
        if extra:
            want.append('pip install "fullseye[%s]"' % extra)
        want.append("pip install %s" % (pip or module))
        msg = ("%s: needs the optional dependency %r (%s) which is not installed — %s. "
               "There is no numpy-only path that gives the same answer%s, so this op refuses "
               "rather than return a different value (fail-closed)."
               % (op, module, pip or module, " / ".join(want), (" (%s)" % why) if why else ""))
        super().__init__(msg)


def which_outside_cwd(name):
    """PATH から外部コマンド *name* を探す。**作業フォルダは暗黙には探さない**。見つからなければ ``None``。

    ``shutil.which`` は Windows で作業フォルダを PATH の先頭に足す(Python 3.11 は常に。3.12 以降は
    ``NeedCurrentDirectoryForExePath`` に従う)。書庫を開くフォルダや信頼できないフォルダに
    ``7z.bat`` / ``gcc.cmd`` が置いてあると、Fullseye がそれを実行してしまう(2026-11-12、インストーラの
    レビューで ``powershell`` について見つかり、同じ形を一掃した)。

    * 名前にフォルダが付いている(``tools\\7z.exe`` など)ときは、呼び出し側が場所を指定しているので
      ``shutil.which`` に任せる。
    * Windows の裸の名前は、PATH の**絶対パスの項目だけ**を順に見る(空・``.``・相対の項目は飛ばす)。
      作業フォルダを PATH に絶対パスで入れている利用者の指定は尊重する。
    * Windows 以外の ``shutil.which`` は作業フォルダを足さないので、そのまま使う。
    """
    import shutil
    if not isinstance(name, str) or not name.strip():
        return None
    if os.name != "nt" or os.path.dirname(name):
        return shutil.which(name)
    exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
    names = [name] if os.path.splitext(name)[1].lower() in {e.lower() for e in exts} else [name + e for e in exts]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip().strip('"')
        if not folder or not os.path.isabs(folder):
            continue
        for candidate in names:
            full = os.path.join(folder, candidate)
            if os.path.isfile(full):
                return full
    return None


def missing_dependency(module, why="", op=None):
    """Build a :class:`MissingDependencyError` for the op the facade is currently running.

    *module* is the import name (``"skimage"``, ``"cv2"``, …); the pip name and the
    ``fullseye[<extra>]`` extra come from ``ops.OPTIONAL_DEPS`` (the one table the usability
    tests check against ``pyproject.toml``) when it is importable, else the import name is
    used as the pip name.  *op* defaults to the op recorded by :func:`current_op`.
    """
    name = op or getattr(_TL, "op", None) or "op"
    pip, extra = None, None
    try:
        from ops import OPTIONAL_DEPS
        pip, extra = OPTIONAL_DEPS.get(module, (None, None))
    except Exception:                        # noqa: BLE001 - ops not importable (unit test of this module alone)
        pass
    return MissingDependencyError(name, module, why, pip, extra)


def require_dependency(have, module, why="", op=None):
    """``if not have: raise missing_dependency(...)`` — the one-liner the backends use at a guarded branch."""
    if not have:
        raise missing_dependency(module, why, op)


def _dependency_install_hint(operation, *modules):
    """Describe which optional packages an operation needs. / 演算に必要な任意依存と導入方法を示す。"""
    from ops import OPTIONAL_DEPS

    packages = []
    extras = []
    for module in modules:
        package, extra = OPTIONAL_DEPS[module]
        packages.append(package)
        if extra and extra not in extras:
            extras.append(extra)
    command = 'pip install "fullseye[%s]"' % ",".join(extras) if extras else 'pip install "fullseye"'
    return f"{operation} needs {', '.join(packages)}. Install with {command}."


_LEDGER_LOCK = threading.Lock()
_EVENT_MAX = 256
_EVENTS = deque(maxlen=_EVENT_MAX)  # bounded ring, oldest first (O(1) append, drops the oldest)
_COUNTS: dict = {}                  # name -> number of fallbacks since clear
_WARNED: set = set()                # names that already emitted their one warning
_NOTICED: set = set()               # names that already emitted their one notice (see ``_notice``)
_SEQ = 0                            # monotonically increasing event counter (never reset)
_DROPPED = 0                        # events evicted from the ring since the last clear (N158)
_TL = threading.local()             # .op = name the facade is currently running


def _env_flag(*names):
    for n in names:
        if os.environ.get(n, "") not in ("", "0", "false", "False"):
            return True
    return False


_STRICT = _env_flag("IMGEVOLVE_STRICT_BACKENDS", "FULLSEYE_STRICT")
_WARN_ONCE = not _env_flag("FULLSEYE_QUIET_FALLBACK")


def is_strict() -> bool:
    """True when guarded ops re-raise instead of degrading to a fallback.

    A thread-local override (``strict_mode``) wins over the process default
    (``set_strict`` / env), so two threads running different ``on_error`` policies
    cannot flip each other's behaviour.
    """
    ov = getattr(_TL, "strict", None)
    return _STRICT if ov is None else ov


def set_strict(on: bool = True) -> bool:
    """Turn strict mode on/off; returns the PREVIOUS value so callers can restore it."""
    global _STRICT
    prev, _STRICT = _STRICT, bool(on)
    return prev


@contextmanager
def strict_mode(on: bool = True):
    """Scoped, THREAD-LOCAL strict mode — a verifier wraps a probe call in this to
    tell a dead op (raises) from an op that genuinely returns its input (does not)."""
    prev = getattr(_TL, "strict", None)
    _TL.strict = bool(on)
    try:
        yield
    finally:
        _TL.strict = prev


@contextmanager
def quiet_warnings():
    """Suppress the once-per-op warning of :func:`record` inside the block (the caller
    emits its own, e.g. ``api.apply(on_error="warn")`` warns per call instead)."""
    prev = getattr(_TL, "quiet", False)
    _TL.quiet = True
    try:
        yield
    finally:
        _TL.quiet = prev


@contextmanager
def _misfit_scope():
    """Record without the raw once-per-op warning, and without using it up (``api._run_told`` says it itself)."""
    prev = getattr(_TL, "slot", "")
    _TL.slot = "misfit"
    try:
        with quiet_warnings():
            yield
    finally:
        _TL.slot = prev


def _drop_text(name) -> None:
    """Take back the collected raw warning of *name*: the user's sentence was given instead."""
    texts = _held_warnings()
    if texts:
        texts[:] = [t for t in texts if not t.startswith("fullseye: %r degraded" % (name,))]


def _set_notice(m, notice) -> None:
    """Attach the user's sentence to this thread's events after mark *m* (the ledger keeps the raw error beside it)."""
    tid = threading.get_ident()
    with _LEDGER_LOCK:
        for e in _EVENTS:
            if e["seq"] > m and e["thread"] == tid and e["source"] in ("op", "input"):
                e["notice"] = notice


def _held_warnings():
    """この糸の呼び出しが警告を集めている list。その場で出すなら None。

    The list in which the running call of this thread holds its warnings (``api._with_2_0_notice``), or None where a policy
    was chosen and they are given on the spot. The environment is read only here, when there is something to say.
    """
    texts = getattr(_TL, "texts", None)
    return None if texts is None or os.environ.get("FULLSEYE_ON_ERROR") else texts


def _fmt_exc(exc) -> str:
    """``"Type: message"`` — never raises, even for an exception whose ``__str__`` is broken."""
    try:
        return "%s: %s" % (type(exc).__name__, exc)
    except Exception:                        # noqa: BLE001 - the ledger must never be the thing that fails
        return "%s: <unprintable>" % type(exc).__name__


@contextmanager
def current_op(name):
    """Attribute every fallback recorded inside the block to op *name* (thread-local)."""
    prev = getattr(_TL, "op", None)
    _TL.op = name
    try:
        yield
    finally:
        _TL.op = prev


def record(name, exc, out_sort=None, source: str = "op", slot: str = "", *, notice=None,
           conditions=()) -> dict:
    """Append one fallback event to the ledger and emit the once-per-name warning.

    *name* may be None: then the op the facade is currently running (``current_op``)
    is used.  *source* tags where the degradation happened: ``"op"`` (the op body
    raised), ``"gpu"`` (an accelerated path failed and the CPU op ran instead),
    ``"import"`` (a whole backend module failed to import at registry build),
    ``"input"`` (the facade was handed an array that does not match the op's
    declared input data kind).  *slot* gives a kind of event its own once-per-name warning,
    so that it neither hides nor is hidden by the warning of another kind.
    A new condition within a slot (e.g. negative pixels) warrants its own first notice.
    同じ型でも、負の画素など初めて現れた条件は通知する。
    """
    global _SEQ
    key = str(name if name is not None else getattr(_TL, "op", None) or "?")
    slot = slot or getattr(_TL, "slot", "")
    ev = {"name": key, "source": source, "out_sort": out_sort,
          "error": _fmt_exc(exc), "thread": threading.get_ident()}
    conversion = _is_dtype_conversion(ev["error"])
    with _LEDGER_LOCK:
        _SEQ += 1
        ev["seq"] = _SEQ
        # ★2026-09-20(GenSpark 第 44 報 N158): 環状バッファは黙って古い方を捨てる。捨てた数を数えないと、
        #   `fallbacks()` が 256 件しか返さない理由が利用者から見えない(counts と件数が合わない)。
        global _DROPPED
        if len(_EVENTS) == _EVENT_MAX:
            _DROPPED += 1
        once = (key, slot) if slot else key
        condition_keys = [(key, slot, condition) for condition in conditions]
        first = once not in _WARNED or any(k not in _WARNED for k in condition_keys)
        if notice is not None and (first or not conversion):
            ev["notice"] = notice
        _EVENTS.append(ev)
        _COUNTS[key] = _COUNTS.get(key, 0) + 1
        if first:
            _WARNED.add(once)
            _WARNED.update(condition_keys)
    if (notice is None or conversion) and first and _WARN_ONCE and not getattr(_TL, "quiet", False):
        if conversion:
            # ★2026-11-11(外部ユーザー指摘): uint8 を渡す(最も普通の入力)だけで「degraded to a fallback」と
            #   出て、通常の型変換が劣化に読めた。結果は契約どおりで、劣化ではない —— 中立な文面にする。
            #   記録(fallbacks() / fallback_counts())は据え置き。本当の劣化の文面は下のまま。
            text = ("fullseye: %r input converted (%s). Repeated conversions under the same conditions "
                          "are counted silently - see fullseye.fallbacks(); pass float64 in [0,1] "
                          "or use fullseye.apply(img, %r, on_error='raise') to refuse integer input."
                          % (key, ev["error"].split("dtype_converted:", 1)[1].strip(), key))
        else:
            text = ("fullseye: %r degraded to a fallback (%s; %s). Further fallbacks "
                          "of this op are counted silently - see fullseye.fallbacks() or "
                          "pass on_error='raise'." % (key, source, ev["error"]))
        texts = _held_warnings()
        if texts is None:
            warnings.warn(text, FullseyeFallbackWarning, stacklevel=3)
        else:
            # カラー画像の軸(slot)は 2.0.0 の形がまだ決まっていないので、予告を付けない。
            # No announcement for colour axes (a slot of their own): their 2.0.0 form is not settled.
            if not slot and not conversion:
                text += " fullseye 2.0.0 will raise an error here; on_error='fallback' keeps today's result."
            texts.append(text)
    return ev


_CLIP_ROUNDOFF = 4 * np.finfo(np.float64).eps


def _clipping_details(x, limits, *, lo=0.0, hi=1.0, channel_axis=None):
    """Count material clips only if the known limits require it / 既知の値域から必要な場合にだけ数える。"""
    low, high = limits
    tol = _CLIP_ROUNDOFF * max(1.0, abs(lo), abs(hi))
    if not (low < lo - tol or high > hi + tol):
        return None
    changed = (x < lo - tol) | (x > hi + tol)
    if channel_axis is not None:
        changed = changed.any(axis=channel_axis)
    count = np.count_nonzero(changed)
    return (count, float(low), float(high)) if count else None


def _warn_clipping(op, remedy, entries, *, lo=0.0, hi=1.0, stacklevel=3):
    """Report all clipped inputs together / クリップされた入力を一度に通知する。"""
    parts = []
    for name, details in entries:
        if details is not None:
            count, low, high = details
            parts.append(f"{name}: clipped {count} pixel(s) to [{lo:g}, {hi:g}] (input range [{low!r}, {high!r}])")
    if parts:
        warnings.warn(f"{op}: {', '.join(parts)}. {remedy}", RuntimeWarning, stacklevel=stacklevel)


def _warn_clipped(x, op, remedy, *, channel_axis=None, limits):
    """Report material input clipping for a single array / 単一配列のクリップを通知する。"""
    details = _clipping_details(x, limits, channel_axis=channel_axis)
    if details is not None:
        count, low, high = details
        warnings.warn(f"{op}: clipped {count} pixel(s) to [0, 1] (input range [{low!r}, {high!r}]). {remedy}",
                      RuntimeWarning, stacklevel=3)


#: Advice about a measurement that was computed as asked (clipped samples, connectivity). Not a fallback, so not in the
#: ledger: ``fallbacks()``, ``fallback_counts()`` and strict calls never see it. / 劣化ではない注意。台帳には入れない。
_ADVICE = deque(maxlen=256)
_ADVICE_SEQ = 0


def advice_mark() -> int:
    """Position in the list of advice, for :func:`advice_since`. / 注意の一覧の現在位置。"""
    return _ADVICE_SEQ


def advice_since(mark: int) -> list:
    """Advice of this thread after *mark*, as ``{"name", "kind", "notice"}``. / 印の後にこの糸で出た注意。"""
    me = threading.get_ident()
    with _LEDGER_LOCK:
        return [dict(row) for seq, thread, row in _ADVICE if seq > mark and thread == me]


def advise(name, kind, notice) -> None:
    """Keep one advice row outside the ledger. / 注意を 1 件、台帳の外に残す。"""
    global _ADVICE_SEQ
    with _LEDGER_LOCK:
        _ADVICE_SEQ += 1
        _ADVICE.append((_ADVICE_SEQ, threading.get_ident(), {"name": name, "kind": kind, "notice": notice}))


_COUNT_OPS = frozenset(("blob_count", "connect_and_holes", "count_obj", "cv_cc_count"))
_CONNECTIVITY_8 = np.ones((3, 3), dtype=bool)
_CONNECTIVITY_8.flags.writeable = False
_CHECK_CONNECTIVITY_DOC = (
    "既定では連結性の差を調べない。``fullseye.apply(..., check_connectivity=True)`` を指定すると、"
    "4 連結と 8 連結の個数が異なる場合に両方を知らせる。"
    " The default counts with 8-connectivity alone. Pass ``check_connectivity=True`` to"
    " ``fullseye.apply`` to report both counts when 4- and 8-connectivity disagree."
)


@contextmanager
def component_count_record(min_area=0):
    """連結性の比較結果を受け取る。 / Collect both counts with an optional minimum area for notices."""
    previous = getattr(_TL, "component_check", None)
    counts = {}
    _TL.component_check = (counts, min_area)
    try:
        yield counts
    finally:
        _TL.component_check = previous


def _has_corner_contact(mask):
    """辺でつながらない角接触を探す。 / Find opposing run ends that touch only at a corner."""
    # 行の帯を順に調べ、最初の接触で止める。 / Scan successive row strips and stop at the first hit.
    rows = mask.shape[0]
    for start in range(0, rows - 1, 16):
        end = min(start + 16, rows - 1)
        upper, lower = mask[start:end], mask[start + 1:end + 1]
        top_only, bottom_only = upper & ~lower, lower & ~upper
        if ((top_only[:, :-1] & bottom_only[:, 1:]).any()
                or (bottom_only[:, :-1] & top_only[:, 1:]).any()):
            return True
    return False


def _check_component_count(mask, count, connectivity, name, *, labels=None):
    """必要な場合だけ別の連結性で数える。 / Label with the other connectivity only if a corner can change the count."""
    capture = getattr(_TL, "component_check", None)
    if not _has_corner_contact(mask):
        if capture is not None:
            capture[0].update(count4=count, count8=count)
        return
    from scipy.ndimage import label

    other_labels, other = label(mask, structure=None if connectivity == 8 else _CONNECTIVITY_8)
    count4, count8 = (other, count) if connectivity == 8 else (count, other)
    if capture is not None:
        counts, min_area = capture
        counts.update(count4=count4, count8=count8)
    else:
        min_area = 0
    if count4 == count8:
        return
    if min_area:
        other_kept = np.count_nonzero(np.bincount(other_labels.ravel())[1:] >= min_area)
        del other_labels
        if labels is None:
            labels = label(mask, structure=_CONNECTIVITY_8 if connectivity == 8 else None)[0]
        if np.count_nonzero(np.bincount(labels.ravel())[1:] >= min_area) == other_kept:
            return
    from fullseye.misfit import advise

    advise(name, f"4-connected count is {count4}, 8-connected count is {count8}",
                f"4 連結は {count4} 個、8 連結は {count8} 個です",
                picture=mask, kind="connectivity",
                returned=("The result uses the selected connectivity.", "指定の連結性で計測しています。"),
                recovery=("Check how corner-touching parts should be counted.", "角で接する部品の数え方を確認してください。"))


def _notice(name, text, *, slot="") -> None:
    """Warn once per *name* about an input whose result is NOT a fallback.

    Nothing goes into the ledger: ``fallbacks()``, ``events_since`` and everything that
    reads them (MCP ``degraded`` / ``escalate``, the Studio FALLBACK mark, the stage cache)
    mean "the op did not compute its answer", which is not the case here. The warning has
    its own once-per-name slot, so it never uses up the one of :func:`record`.
    ``FULLSEYE_QUIET_FALLBACK`` silences it; ``clear_fallbacks(reset_warnings=True)`` re-arms it.
    """
    label = str(name)
    key = (label, slot) if slot else label
    with _LEDGER_LOCK:
        first = key not in _NOTICED
        _NOTICED.add(key)
    if first and _WARN_ONCE:
        warnings.warn("fullseye: %r: %s" % (label, text), FullseyeFallbackWarning, stacklevel=3)


def _picture_0_1(img):
    """An 8-bit or 16-bit picture on the scale 0..1 (float64); any other array as it is.

    For functions that draw on a picture: a camera picture of 0..255 was clipped to white. A picture of zeros and ones is a mask and
    keeps its values.
    """
    a = np.asarray(img)
    if a.dtype in (np.uint8, np.uint16) and a.size and int(a.max()) > 1:
        return a.astype(np.float64) / float(np.iinfo(a.dtype).max)
    return img


def _possible_sensor_ceiling(array, peak):
    """Look for a sensor-shaped range, beyond darkness alone / 暗さだけでなくセンサーらしい値域を調べる。"""
    if array is None or peak not in (1023, 4095, 8191):
        return False
    sample = array.flat[::max(1, array.size // 4096)]
    return np.unique(sample).size >= 16


def integer_picture_notice(dtype, lo, hi, divisor, *, offset=0):
    """Describe a narrow integer range or remaining negative pixels / 狭い整数範囲や残る負画素を通知する。"""
    peak = max(abs(lo), hi) if offset else hi
    small = 0 < peak <= divisor / 8 and divisor > 1 and dtype.itemsize > 1
    negative = lo < 0 and offset == 0
    if not small and not negative:
        return None, ()
    division = f"divides by {divisor}" if offset == 0 else f"subtracts {offset} and divides by {divisor}"
    en = [f"The largest value is {hi} in this {dtype.name} picture. Fullseye {division}."]
    method = f"{offset} を引いて " if offset else ""
    ja = [f"この {dtype.name} 画像の最大値は {hi} です。Fullseye は {method}{divisor} で割ります。"]
    conditions = []
    if small:
        en.append("The picture uses very little of its type's range.")
        if lo >= 0:
            en.append("Divide by the real full scale first, "
                      "for example image.astype(np.float64) / 4095.0 for a 12-bit sensor.")
            ja.append("型が表せる範囲のごく一部です。実際のフルスケール（12 ビットなら 4095）で先に割ってください。")
        else:
            en.append("Use the real sensor limits to map the samples to [0, 1].")
            ja.append("型が表せる範囲のごく一部です。実際のセンサー範囲を使って [0, 1] に写してください。")
        conditions.append("small")
    if negative:
        en.append(f"The conversion leaves negative pixels (smallest input value {lo}). "
                  "Map the signed sensor range explicitly into [0, 1] before calling this operator.")
        ja.append(f"変換後も負の画素が残ります（変換前の最小値 {lo}）。先に符号つきの値を [0, 1] に写してください。")
        conditions.append("negative")
    return {"en": " ".join(en), "ja": " ".join(ja)}, tuple(conditions)


def _warn_if_0_255(name, a) -> None:
    """Warn once per *name* when a picture is clearly not on the 0..1 scale; the values stay as they are.

    A picture of 0..255 is computed without an error, but every fixed limit (a threshold, a clip to white) then means something else.
    A sample of about 4,000 values decides whether to look closer, so the check costs microseconds on a good picture. Not meant: values
    a little above 1, negative values, and maps such as a depth in millimetres with fractions up to 64.
    0..255 の絵は止まらずに計算されるが、固定のしきい値や白の上限の意味が変わる。直し方を 1 回だけ言い、値は変えない。
    """
    a = np.asarray(a)
    if a.dtype.kind not in "fiu" or a.size == 0 or not _WARN_ONCE or str(name) in _NOTICED:
        return
    sample = a.reshape(-1)[::max(1, a.size // 4096)]
    if not float(sample.max()) > 2.0:                       # also False for NaN, which other checks report
        return
    low, top = float(a.min()), float(a.max())
    whole = bool(np.all(sample == np.floor(sample)))
    if low < 0.0 or not (top <= 255.5 and (whole or top > 64.0) or whole and top <= 65535.0):
        return
    full = 255 if top <= 255.5 else 65535
    _notice(name, "the values of this picture go up to %g, but Fullseye expects 0 to 1, so the result is probably not what you want. "
                  "If these are grey or colour values, divide by %d first: image / %d.0. Nothing was rescaled." % (top, full, full))


def _is_dtype_conversion(error) -> bool:
    """True for the ledger text of a lossless-by-contract input dtype conversion (``api._contract_dtype``).

    Warning policy (one place, so it stays consistent): the **first** time an op name records any event in
    the process, one :class:`FullseyeFallbackWarning` is emitted; later events of the same name are only
    counted (``fallbacks()`` / ``fallback_counts()``). An integer/bool input conversion gets a neutral
    "input converted" text; every other event (the op body raised, a GPU path failed, a backend failed to
    import, a sort mismatch) keeps the "degraded to a fallback" text. ``FULLSEYE_QUIET_FALLBACK`` silences
    both; ``on_error='raise'`` refuses integer input instead of converting it.
    """
    return "dtype_converted:" in str(error)


def fallbacks() -> list:
    """Copy of the recorded fallback events (oldest first, bounded ring)."""
    with _LEDGER_LOCK:
        return [dict(e) for e in _EVENTS]


def fallback_overflow() -> int:
    """How many fallback events the bounded ring (256 newest) has evicted since the last
    :func:`clear_fallbacks`. ``fallbacks()`` returns only the newest 256 events; when this is
    non-zero, ``sum(fallback_counts().values()) == len(fallbacks()) + fallback_overflow()``.

    >>> fullseye.clear_fallbacks(); ...; fullseye.fallback_overflow()
    0
    """
    with _LEDGER_LOCK:
        return _DROPPED


def fallback_counts() -> dict:
    """``{name: n}`` - how many times each op fell back since the last ``clear_fallbacks``."""
    with _LEDGER_LOCK:
        return dict(_COUNTS)


def last_fallback():
    """The most recent fallback event as a dict, or None."""
    with _LEDGER_LOCK:
        return dict(_EVENTS[-1]) if _EVENTS else None


def clear_fallbacks(reset_warnings: bool = False) -> None:
    """台帳を空にし、指定時は警告回数も初期化する。

    Drop the ledger. ``reset_warnings=True`` also re-arms fallback and picture warnings.
    """
    global _DROPPED
    with _LEDGER_LOCK:
        _EVENTS.clear()
        _COUNTS.clear()
        _DROPPED = 0
        if reset_warnings:
            _WARNED.clear()
            _NOTICED.clear()
    if reset_warnings:
        misfit = sys.modules.get("fullseye.misfit")
        if misfit is not None:
            misfit._reset_warning_counts()


def mark() -> int:
    """Opaque position in the ledger; pair with :func:`events_since`."""
    with _LEDGER_LOCK:
        return _SEQ


def events_since(m: int, this_thread: bool = True) -> list:
    """Events recorded after :func:`mark` value *m* (still in the ring).

    ``this_thread=True`` (default) keeps only events recorded on the calling thread,
    so a per-call inspection is not polluted by concurrent work elsewhere.
    """
    tid = threading.get_ident()
    with _LEDGER_LOCK:
        return [dict(e) for e in _EVENTS if e["seq"] > m and (not this_thread or e.get("thread") == tid)]


def guard(fn, out_sort=None, *, name=None, on_fail=None, finish=None):
    """Wrap an op ``fn(v, a, b)`` so a failure degrades to a sort-valid value - RECORDED.

    This is the single exception guard every backend should use (``backends._safe``
    and the per-backend ``_safe`` helpers delegate here).  Behaviour:

    * ``fn`` raises  -> in strict mode the exception propagates unchanged; otherwise
      the event is recorded via :func:`record` and the result is ``on_fail(v)`` when
      given, else the sort fallback from :func:`sanitize`.
    * ``fn`` returns -> ``finish(out, v)`` when given (a backend's own post-processing,
      e.g. nan_to_num + clip), else :func:`sanitize` (finite, sort-valid).

    The recorded name is *name* if given, else the op the facade is running
    (``current_op``), else the function's qualname.
    """
    def w(v, a, b, **options):
        try:
            out = fn(v, a, b, **options)
        except MissingDependencyError:   # fail-closed: no sort-valid stand-in for a missing library
            raise
        except Exception as e:           # noqa: BLE001 - the whole point is to record it
            if getattr(e, "_fullseye_fail_closed", False):
                raise
            if is_strict():
                raise
            record(name or getattr(_TL, "op", None) or getattr(fn, "__qualname__", repr(fn)),
                   e, out_sort)
            out = None
        if out is None and on_fail is not None:
            return on_fail(v)
        if finish is not None:
            return finish(out, v)
        if out is not None:                 # 例外の経路は既に記録済み
            _note_nonfinite(out, v, out_sort,
                            name or getattr(_TL, "op", None) or getattr(fn, "__qualname__", repr(fn)))
        return sanitize(out, v, out_sort)
    w.__wrapped__ = fn
    w.__name__ = getattr(fn, "__name__", "op")
    # ガードは**振る舞いの装飾**であって説明の差し替えではない。``__doc__`` を
    # 転記しないと、実装がちゃんと書いた説明が「説明なし」に化ける —— 2026-09-05
    # 実測で 82 op がこれで消えていた(`tools/opdocs.py` は `fn.__doc__` を読む)。
    w.__doc__ = getattr(fn, "__doc__", None)
    # Keep "_safe" in the qualname: the registry-integrity tests identify a guarded
    # op that way, and `__fullseye_guarded__` is the structured form of the same fact.
    w.__qualname__ = "_safe(%s)" % getattr(fn, "__qualname__", w.__name__)
    w.__fullseye_guarded__ = True
    # 別名のガードも計算本体と出力契約を共有する。 / Alias guards share the body and output contract.
    w.__fullseye_bind_name__ = lambda alias: guard(fn, out_sort, name=alias, on_fail=on_fail, finish=finish)
    return w


def opencv_fallback_raster(v, *, channels=None, finite=False, op=None):
    """Match OpenCV's raster layout / OpenCV と同じ画像の軸構成に揃える。

    OpenCV presents an H×W×1 raster as H×W. Refuse inputs outside the
    verified fallback domain. / 1 チャンネル軸を取り除く。互換性を確認した
    入力の範囲外では依存エラーを返す。
    """
    if not v.size or (finite and not np.isfinite(v).all()):
        raise missing_dependency("cv2", "the fallback requires a nonempty raster"
                                 + (" with finite samples" if finite else ""), op)
    if v.ndim == 2:
        return v
    if v.ndim == 3 and v.shape[-1] == 1:
        return v[..., 0]
    # The OpenCV 5 Python raster adapter accepts at most 128 channels.
    # OpenCV 5 の Python 画像変換は最大 128 チャネルを受け付ける。
    if v.ndim != 3 or v.shape[-1] > 128 or (channels and v.shape[-1] not in channels):
        expected = f"an image with channel count in {channels}" if channels else "an HxW or HxWxC image"
        raise missing_dependency("cv2", f"the fallback expects {expected}, got shape {v.shape}", op)
    return v


def opencv_spatial_filter(v, fn, *args, **kwargs):
    """Apply a spatial kernel to each channel / 空間フィルターをチャンネルごとに適用する。"""
    if v.ndim == 2:
        return fn(v, *args, **kwargs)
    return np.stack([fn(plane, *args, **kwargs) for plane in np.moveaxis(v, -1, 0)], axis=-1)


def _inpaint_u8(image, mask, method):
    """``cv2.inpaint`` (半径 3) の入口。1 画素幅の画像は 3 本に並べて真ん中を返す。

    OpenCV reads outside of an image that is one pixel wide or high, so that the answer changed from call to call.
    """
    import cv2
    rows, cols = image.shape
    pad = (int(rows == 1), int(cols == 1))
    if not any(pad):
        return cv2.inpaint(image, mask, 3, method)
    width = [(pad[0],) * 2, (pad[1],) * 2]
    out = cv2.inpaint(np.pad(image, width, mode="edge"), np.pad(mask, width, mode="edge"), 3, method)
    return out[pad[0]:pad[0] + rows, pad[1]:pad[1] + cols]


def _at_least_3(fn, v, closing=False):
    """Run the opening (or closing) *fn* on *v*; a side of 1 or 2 is filled up to 3 pixels and cut off again.

    The max-tree operators of scikit-image (area and diameter opening / closing) fail on a side below 3 ("invalid entry in coordinates
    array", "index 201 is out of bounds"). The added pixels are darker than the whole picture (brighter for a closing), so they belong to
    none of its components. A picture that is too small as a whole becomes 0 (1 for a closing), as scikit-image does it for larger sides.
    Other pictures go to *fn* as they are.
    """
    v = np.asarray(v)
    if v.ndim != 2 or v.size == 0 or min(v.shape) >= 3:
        return fn(v)
    h, w = v.shape
    low, high = v.min(), v.max()
    out = fn(np.pad(v, ((0, max(0, 3 - h)), (0, max(0, 3 - w))), constant_values=high + 1 if closing else low - 1))[:h, :w]
    return np.where(out > high, 1.0, out) if closing else np.where(out < low, 0.0, out)


def require_finite(x, what):
    """非有限(NaN / Inf)を含む入力を**入口で拒否**する。

    ネイティブ実装のいくつかは NaN を渡されると比較がすべて偽になり、
    境界の外へ書き込む。Python の例外にならないので `guard` でも捕まらず、
    **プロセスごと死ぬ**(2026-09-05 実測: `skimage.morphology.reconstruction`
    と `h_maxima` を NaN 画像で交互に呼ぶと SIGSEGV。単独では落ちず、
    交互に呼んだときだけ落ちるのでヒープ破壊と見られる)。

    ここで `ValueError` にしておけば `guard` が台帳に記録して sort に合う値へ
    落とす —— **落ちない**という約束を守れる。NaN を 0 に読み替えて計算を
    続けることはしない: 「測れなかった点」を「値 0 の点」に化けさせると、
    数字を見ても気づけない。
    """
    a = np.asarray(x)
    if a.dtype.kind in "fc" and not np.all(np.isfinite(a)):
        raise ValueError("%s: 非有限(NaN/Inf)を含む入力は扱えない" % what)
    return x


def _reflect_padded(fn, x, sigma=1.0, extra=3):
    """*fn* を鏡映の余白で包んだ 2-D 画像に当て、元の窓に切り戻す。

    skimage の ``structure_tensor`` / ``hessian_matrix`` / ``shape_index`` / ``corner_kitchen_rosenfeld`` は
    既定が ``mode='constant', cval=0``(画像の外を 0 で埋める)で、``corner_harris`` / ``corner_foerstner`` /
    ``hessian_matrix_det`` には mode の引数が無い。一様な画像でも枠に明るさの段差が生まれ、その偽の応答が
    最大になって ``signed01`` / ``_norm`` の正規化を支配し、内側の値まで背景の明るさで変わっていた
    (敵対的検証 2026-11-05 第 2 巡 P6)。余白は scipy の ``mode='reflect'``(= numpy の ``symmetric``)と同じ
    鏡映で ``ceil(4·sigma) + extra`` 画素(ガウスの打ち切り 4σ + 微分の核)。

    2-D でない入力はそのまま *fn* に渡す。*fn* が tuple / list を返すときは各成分を切り戻す。
    """
    x = np.asarray(x, np.float64)
    if x.ndim != 2 or x.size == 0:
        return fn(x)
    p = int(np.ceil(4.0 * float(sigma))) + int(extra)
    out = fn(np.pad(x, p, mode="symmetric"))
    crop = (slice(p, p + x.shape[0]), slice(p, p + x.shape[1]))
    if isinstance(out, (tuple, list)):
        return type(out)(np.asarray(o)[crop] for o in out)
    return np.asarray(out)[crop]


#: 「平ら」とみなす幅。**画像の最大の絶対値に対する割合**(絶対値で決めると電流 [A] や高さ [m] の画像が消える)。
#: 16-bit の 1 階調 (1.5e-5) より 4 桁小さく、丸め (1e-16) より 7 桁大きい。
PLAIN_RANGE = 1e-9


def is_plain(x):
    """画像の幅が丸めの大きさしか無いか。画像を定数倍しても答えは変わらない。"""
    x = np.asarray(x, np.float64)
    if not x.size:
        return True
    import tilestat                       # the whole picture, also while it is worked on in tiles
    lo, hi = tilestat.minmax(x)
    return hi - lo <= PLAIN_RANGE * max(abs(lo), abs(hi))


def _zero_if_plain(fn, x):
    """平らな画像には 0 を返し、それ以外は ``fn(x)``。

    skimage の frangi / meijering は応答を内部で最大値で割るので、丸めだけの画像でも応答が 1 に
    なる。出力を見ても区別できないため、入力の幅で判定する。"""
    x = np.asarray(x, np.float64)
    if is_plain(x):
        return np.zeros_like(x)
    return fn(x)


def signed01(x):
    """Map a SIGNED filter response to [0,1] with the zero-crossing at 0.5.

    Signed responses (Harris R, Laplacian-of-Gaussian, morphological Laplace,
    high/band-pass, phase) carry information in their sign. `_norm(x)=x/max|x|`
    yields [-1,1]; the pipeline's [0,1] clip then discards the entire negative
    half. This preserves it: 0 -> 0.5, ±max -> 0/1.
    """
    x = np.asarray(x, np.float64)
    m = _tilestat.absmax(x) if x.size else 0.0
    return np.clip(x / (2 * m) + 0.5, 0, 1) if m > 1e-8 else np.full_like(x, 0.5)


def subpixel_refine_edges(pts, mag, ny, nx):
    """Move edge points onto the gradient-magnitude ridge with sub-pixel accuracy.

    勾配の**法線方向**に 1 px 離れた 3 点 (p-n, p, p+n) の勾配強度に放物線を当て、
    その頂点まで点をずらす(古典的なサブピクセル・エッジ位置決め。Devernay 1995 /
    HALCON ``edges_sub_pix`` と同じ考え方)。オフセットは ±1 px に制限する
    (3 点補間の外挿は当てにならない)。

    引数はすべて (row, col) 規約: ``pts`` (N,2)、``mag`` 勾配強度画像、
    ``ny``/``nx`` 単位勾配ベクトルの行/列成分(``mag`` と同 shape)。

    ★``ops._edges_sub_pix`` と ``backends_auto._sh_xld(kind="edges_sub_pix")`` の
    **両方**がこれを使う。以前は 2 つが別々に「``np.where`` の整数座標をそのまま
    返す」実装を持っており(レジストリは同名の **後勝ち** なので実際に走るのは
    backends_auto 側)、``sub_pix`` を名乗りながら画素精度しか無かった。

    既知の限界(2026-10-02 実測、直していない): 3 点の放物線補間は、真の端が画素の中点(x.5)に在れば
    厳密だが、そこから外れると系統的に偏る(棚卸しの探針で最大およそ 0.11 px)。Devernay の補正や
    より広い窓のガウス当てはめで減らせる。
    """
    from scipy import ndimage as _nd

    pts = np.asarray(pts, np.float64)
    if pts.size == 0:
        return pts
    r, c = pts[:, 0], pts[:, 1]
    ri = np.clip(r.astype(int), 0, mag.shape[0] - 1)
    ci = np.clip(c.astype(int), 0, mag.shape[1] - 1)
    nyv, nxv = ny[ri, ci], nx[ri, ci]

    def _s(rr, cc):
        return _nd.map_coordinates(mag, [rr, cc], order=1, mode="nearest")

    m0, mm, mp = _s(r, c), _s(r - nyv, c - nxv), _s(r + nyv, c + nxv)
    den = mm - 2.0 * m0 + mp
    ok = np.abs(den) > 1e-12
    t = np.zeros_like(m0)
    t[ok] = 0.5 * (mm[ok] - mp[ok]) / den[ok]
    t = np.clip(np.nan_to_num(t), -1.0, 1.0)
    out = np.stack([r + t * nyv, c + t * nxv], 1)
    return np.where(np.isfinite(out), out, pts)


def gradient_normals(x):
    """Sobel gradient magnitude and the UNIT gradient (= edge normal), (mag, ny, nx)."""
    from scipy import ndimage as _nd

    x = np.asarray(x, np.float64)
    gy, gx = _nd.sobel(x, 0), _nd.sobel(x, 1)
    g = np.hypot(gx, gy)
    gs = np.maximum(g, 1e-12)
    return g, gy / gs, gx / gs


def _gradient_2d(image):
    """A singleton axis has zero slope. / 長さ 1 の軸の勾配はゼロとする。"""
    if image.ndim != 2 or 1 not in image.shape:
        return np.gradient(image)
    return tuple(np.gradient(image, axis=axis) if length > 1 else np.zeros_like(image)
                 for axis, length in enumerate(image.shape))


_AFFINE_RTOL = 16 * np.finfo(float).eps


def _affine_image(image):
    """Check a gray plane to floating-point accuracy. / グレー画像の平面性を丸め精度で調べる。"""
    h, w = image.shape
    base, east, south, corner = (float(image[0, 0]), float(image[0, -1]),
                                  float(image[-1, 0]), float(image[-1, -1]))
    dy, dx = south - base, east - base
    tol = _AFFINE_RTOL * max(abs(base), abs(east), abs(south), abs(corner))
    if abs((corner - base) - (dy + dx)) > tol:
        return False
    cy, cx = h // 2, w // 2
    if abs((image[cy, cx] - base) - (dy * (cy / max(h - 1, 1)) + dx * (cx / max(w - 1, 1)))) > tol:
        return False
    plane = base + np.linspace(0, dy, h)[:, None] + np.linspace(0, dx, w)
    return bool(np.all(np.abs(image - plane) <= tol))


def _as_arr(v):
    return v if isinstance(v, np.ndarray) else None


def _clip01_finite(arr):
    """``np.clip(arr, 0, 1)`` の**非有限を残さない**版。

    ★`np.clip` は NaN を通す —— `np.clip(np.nan, 0, 1)` は `nan`。
    入力そのものが非有限のとき(空配列の 0/0、センサの欠測、NaN を弾いた op が
    投げた例外)、`fallback` は「入力を切り詰めたもの」を返すので、
    **非有限がそのまま外へ出ていた**。「返り値は有限」という `guard` の約束は
    そこだけ守られていなかった(2026-09-05、`require_finite` を入れて発覚)。
    `_finite` と同じ換算(NaN→0 / +Inf→1 / -Inf→0)で潰してから切り詰める。
    """
    a = np.asarray(arr)
    if a.dtype.kind in "fc":
        a = np.nan_to_num(a.real if a.dtype.kind == "c" else a,
                          nan=0.0, posinf=1.0, neginf=0.0)
    return np.clip(a, 0, 1)


def fallback(v, out_sort):
    """A valid, benign value of `out_sort`, derived from the input `v`."""
    vv = _as_arr(v)
    if out_sort == "feature":
        return np.float64(0.0)
    if out_sort == "contour":
        shape = tuple(vv.shape[:2]) if vv is not None and vv.ndim >= 2 else (1, 1)
        return {"shape": shape, "cs": []}
    if out_sort == "region":
        return np.zeros(vv.shape[:2], np.float64) if vv is not None and vv.ndim >= 2 else np.zeros((1, 1))
    if out_sort == "color":
        if vv is not None and vv.ndim == 3 and vv.shape[-1] == 3:
            return _clip01_finite(vv)
        if vv is not None and vv.ndim == 2:
            return _clip01_finite(np.stack([vv] * 3, -1))
        return np.zeros((1, 1, 3))
    if out_sort == "match":
        return np.array([0.0, 0.0, 0.0])
    # image / volume / any / unknown -> the clipped input if it is an array
    return _clip01_finite(vv) if vv is not None else v


def region01(out):
    """Coerce a `region` result to the declared {0,1} contract.

    ★`sanitize` guaranteed FINITENESS but never RANGE: on the success path a
    finite float region whose values fell outside {0,1} — or an int/bool one —
    was returned untouched, so the "sort-valid" half of its promise held only by
    convention.  Every current region producer `astype`s from a bool mask, so
    this is an identity for all of them; it closes the contract for any future
    producer (a label map, a soft mask) that is not already binary.

    Out-of-range values are binarised at 0.5, the same rule `api._coerce_input`
    applies on the INPUT side.  Non-array / non-numeric outputs are left alone:
    a region op returning those is a sort bug, not a range one.
    """
    if not isinstance(out, np.ndarray) or not out.size or out.dtype.kind not in "biufc":
        return out
    r = out.real if out.dtype.kind == "c" else out
    if out.dtype.kind == "f" and np.all((r == 0) | (r == 1)):
        return out                              # already {0,1} float -> unchanged
    return (r > 0.5).astype(np.float64)


#: 出力の NaN を**仕様として文書化している** op。``_note_nonfinite`` はこれらを記録しない。
#: ★2026-09-19 の門(tests/test_op_probe_ledger)が最初に捕まえたのがこれ: ``fly_tau_from_expansion`` は
#: 「膨張していない標本の time-to-contact は NaN(数を発明すると plausible-wrong)」と docstring に書き、
#: レジストリの ``tb_fly_tau_from_expansion`` はそれを signal の既定値で埋めて有限契約を守る。
#: 関数を直接呼べば NaN の意味が保たれる(flyvision の docstring 参照)。ここに足すときは、その op の
#: docstring に「NaN を返す理由」が書いてあることを確かめること。
NONFINITE_BY_DESIGN: frozenset = frozenset({"tb_fly_tau_from_expansion"})


def _keep_complex(out, v, out_sort, name):
    """複素の sort(cimage / beatcube)用の ``finish``: 虚部を残したまま、非有限だけは記録して 0 で埋める。

    ★2026-10-07: ``sanitize`` は実 sort 向けの規約で**実部だけ**を返すので、複素の op を通すと位相が
    黙って消えていた。素通しにすると今度は NaN / Inf がそのまま出る(全体スイートの非有限入力の門が
    捕まえた)。ここでは「記録し、黙らない」(``_note_nonfinite``)を守ったうえで、複素のまま返す。
    """
    if out is None:
        return fallback(v, out_sort)
    _note_nonfinite(out, v, out_sort, name)
    a = np.asarray(out)
    # ★2026-10-18(0.7.0 の preflight の退化スイープ): 複素の sort を名乗る op でも、入力が実数の NaN / Inf
    #   だと実数の配列を返すことがある(3 op とも float64 の NaN を返した)。複素の時だけ埋めていたので、
    #   その実数の非有限がそのまま外へ出ていた。実数でも複素数でも、非有限は記録したうえで 0 で埋める。
    if a.dtype.kind in "fc" and a.size and not np.isfinite(a).all():
        return np.where(np.isfinite(a), a, np.zeros((), a.dtype))
    return out


def _note_nonfinite(out, v, out_sort, name) -> None:
    """``sanitize`` が NaN/Inf を置き換える**前に**、その事実を台帳に残す(strict では例外)。

    ★2026-09-19(GenSpark #14): 中央 1 画素だけ NaN の画像を gaussian / median_image / mean_image /
    sobel_amp に通すと、出力は**全画素が有限**で、警告も台帳の記録も無かった。``_finite`` が
    非有限の画素を sort の既定値で埋めて返していたから —— 「有限で sort として妥当」の約束は
    守っていたが、**「記録し、黙らない」の約束を破っていた**(``on_error="raise"`` でも止まらない)。
    センサ欠損・0 除算・マスク由来の NaN が「正常な有限値」に化けるのは、検査では見逃しに直結する。
    ここでは値を変えず(置き換えは従来どおり ``sanitize``)、件数を数えて記録するだけ。
    """
    bad = None
    if isinstance(out, np.ndarray) and out.size and out.dtype.kind in "fc":
        real = out.real if out.dtype.kind == "c" else out
        finite = np.isfinite(real)
        if not finite.all():
            bad = (int(real.size - np.count_nonzero(finite)), int(real.size))
    elif isinstance(out, (float, int, np.floating, np.integer, np.complexfloating, complex)):
        if not np.isfinite(float(np.real(out))):
            bad = (1, 1)
    if bad is None or name in NONFINITE_BY_DESIGN:
        return
    vin = v if isinstance(v, np.ndarray) else None
    nin = 0
    if vin is not None and vin.dtype.kind in "fc" and vin.size:
        nin = int(vin.size - np.count_nonzero(np.isfinite(vin.real if vin.dtype.kind == "c" else vin)))
    err = ValueError(
        "non_finite_output: %d of %d values are NaN/Inf%s; they are replaced by the sort fallback — the "
        "contract is finite float64 in [0,1]. Mask or fill non-finite input first (np.isfinite / np.nan_to_num)"
        % (bad[0], bad[1], " (the input itself has %d non-finite values)" % nin if nin else ""))
    if is_strict():
        raise err
    record(name, err, out_sort, source="output")


def sanitize(out, v, out_sort=None):
    """Return a finite, sort-valid result.

    Finiteness is handled by `_finite`; for out_sort=="region" the result is
    additionally forced onto the {0,1} contract by `region01`.
    """
    out = _finite(out, v, out_sort)
    # float32 で計算するライブラリ(SimpleITK / cv2)の画像を、約束の float64 に揃える(値は変わらない)。
    if out_sort in ("image", "region") and isinstance(out, np.ndarray) and out.dtype == np.float32:
        out = out.astype(np.float64)
    return region01(out) if out_sort == "region" else out


def _finite(out, v, out_sort=None):
    """Return a finite result of the declared data kind.

    * out is None (op raised)                 -> sort fallback
    * out is a float/complex array w/ NaN/Inf -> keep finite pixels, patch the
      rest from the sort fallback (or nan_to_num when shapes differ)
    * complex output for a real sort          -> take the real part
    otherwise the op's own output is returned unchanged.
    """
    if out is None:
        return fallback(v, out_sort)
    if isinstance(out, np.ndarray) and out.size and out.dtype.kind in "fc":
        real = out.real if out.dtype.kind == "c" else out
        if np.all(np.isfinite(real)):
            return real if out.dtype.kind == "c" else out
        fb = fallback(v, out_sort)
        if isinstance(fb, np.ndarray) and fb.shape == real.shape:
            return np.where(np.isfinite(real), real, fb)
        return np.nan_to_num(real, nan=0.0, posinf=1.0, neginf=0.0)
    # ★A feature op returns a numpy SCALAR, not an ndarray, so the branch above
    # never saw it: a NaN/Inf measurement (e.g. a 0/0 inside sk_blur_effect on a
    # degenerate frame) used to flow straight out of api.apply.  Scrub non-finite
    # scalars to the sort fallback so the declared "finite, sort-valid" guarantee
    # actually holds for feature/contour scalars too.
    if isinstance(out, (float, int, np.floating, np.integer, np.complexfloating, complex)):
        if not np.isfinite(float(np.real(out))):
            return fallback(v, out_sort)
    return out


# 法線を定義する局所面には独立な 2 方向が要る。固有値を昇順 λ0 <= λ1 <= λ2
# としたとき λ1/λ2 は点群の単位や一様拡大に依らず、0 なら近傍は線以下である。
# A normal needs two independent tangent directions.  The ascending-eigenvalue
# ratio lambda1/lambda2 is invariant to units and uniform scaling.
_NORMAL_EIGENVALUE_RATIO = 1e-12
_NORMAL_MAX_DEGENERATE_FRACTION = 0.5
_NORMAL_DEGENERACY_REASON = (
    "neighborhood covariance has rank < 2 "
    "(lambda1/lambda2 <= %.0e)" % _NORMAL_EIGENVALUE_RATIO
)


def _normal_degeneracy(eigenvalues, *, relative_tolerance=_NORMAL_EIGENVALUE_RATIO):
    """近傍共分散の固有値 ``(N,3)`` → ``(退化 mask, λ1/λ2)``。 / Scale-free test."""
    values = np.asarray(eigenvalues, np.float64)
    if values.ndim != 2 or values.shape[1] != 3:
        raise ValueError("normal degeneracy: eigenvalues must have shape (N, 3), got %r"
                         % (values.shape,))
    if not np.isfinite(values).all():
        raise ValueError("normal degeneracy: eigenvalues must be finite")
    try:
        tolerance = float(relative_tolerance)
    except (TypeError, ValueError):
        raise ValueError("normal degeneracy: relative_tolerance must be a finite number") from None
    if not np.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("normal degeneracy: relative_tolerance must be finite and >= 0")
    largest = values[:, 2]
    ratio = np.divide(np.maximum(values[:, 1], 0.0), largest,
                      out=np.zeros(len(values), np.float64), where=largest > 0.0)
    return (largest <= 0.0) | (ratio <= tolerance), ratio


def _mark_undefined_normals(normals, eigenvalues, op,
                            *, max_degenerate_fraction=_NORMAL_MAX_DEGENERATE_FRACTION):
    """未定義行を NaN にし、多すぎるときだけ説明つきで拒否。 / Mark rows; reject excess."""
    out = np.asarray(normals, np.float64)
    values = np.asarray(eigenvalues, np.float64)
    if out.ndim != 2 or out.shape[1] != 3 or values.shape != out.shape:
        raise ValueError("%s: normals and covariance eigenvalues must both have shape (N, 3)"
                         % op)
    try:
        limit = float(max_degenerate_fraction)
    except (TypeError, ValueError):
        raise ValueError("%s: max_degenerate_fraction must be a finite number in [0, 1]" % op) from None
    if not np.isfinite(limit) or not 0.0 <= limit <= 1.0:
        raise ValueError("%s: max_degenerate_fraction must be a finite number in [0, 1]" % op)
    bad, _ratio = _normal_degeneracy(values)
    count = int(np.count_nonzero(bad))
    total = len(out)
    fraction = count / total if total else 0.0
    if count and (count == total or fraction > limit):
        first = ", ".join(map(str, np.flatnonzero(bad)[:8]))
        raise ValueError(
            "%s: a non-collinear neighborhood is required; normal is undefined at "
            "%d/%d points (%.1f%%; allowed %.1f%%) because %s; "
            "first point indices: [%s]. Remove duplicate/invalid points or increase k."
            % (op, count, total, 100.0 * fraction, 100.0 * limit,
               _NORMAL_DEGENERACY_REASON, first)
        )
    if count:
        out = out.copy()
        out[bad] = np.nan
    return out, bad, _NORMAL_DEGENERACY_REASON


def require_int_param(value, name, op, *, minimum=None):
    """整数であるべき引数(個数・窓・bins・index・shape)を検査して int で返す。

    2.5 のような小数・bool・NaN/inf を黙って切り捨てずに ValueError で断る。
    2.0 のような整数値の float と numpy の整数は受ける(既存の呼び出しを壊さない)。
    """
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("%s: %s must be an integer, got a bool" % (op, name))
    if isinstance(value, (int, np.integer)):
        iv = int(value)
    else:
        try:
            f = float(value)
        except (TypeError, ValueError):
            raise ValueError("%s: %s must be an integer, got %r" % (op, name, value)) from None
        if not np.isfinite(f) or not f.is_integer():
            raise ValueError("%s: %s must be a finite integer, got %r" % (op, name, value))
        iv = int(f)
    if minimum is not None and iv < minimum:
        raise ValueError("%s: %s must be >= %d, got %d" % (op, name, minimum, iv))
    return iv


def require_positive_finite(value, name, op, *, allow_zero=False):
    """正(allow_zero なら 0 以上)で有限であるべき物理量(率・間隔・距離・sigma)を検査して float で返す。"""
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a real number, got %r" % (op, name, value)) from None
    if not np.isfinite(f) or f < 0.0 or (f == 0.0 and not allow_zero):
        raise ValueError("%s: %s must be %s and finite, got %r"
                         % (op, name, ">= 0" if allow_zero else "> 0", value))
    return f


def shift_edge(x, dy, dx):
    """Shift like ``np.roll`` but REPLICATE the border instead of wrapping around
    (``np.roll`` is circular, so the last row/col would leak into the first)."""
    x = np.asarray(x, np.float64)
    H, W = x.shape[0], x.shape[1]
    py0, py1, px0, px1 = max(dy, 0), max(-dy, 0), max(dx, 0), max(-dx, 0)
    p = np.pad(x, ((py0, py1), (px0, px1)), mode="edge")
    return p[py1:py1 + H, px1:px1 + W]
