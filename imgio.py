"""Input/output enrichment for fullseye — coercion, colormap visualisation, and
export helpers so other projects can *feed* varied inputs and *see / save* the
results without pulling in matplotlib.

Core (coercion + colormaps + overlays + PLY) is numpy-only. File save/load uses
opencv-python if present, else Pillow, else raises a clear error.
"""
from __future__ import annotations

import warnings

import numpy as np

_IMAGE_READ_KINDS = ("image", "color", "colorimage", "region")


def _image_read_kind(kind, caller):
    """画像を読む入口の種をそろえる。Normalize kinds at image-reading entry points."""
    if isinstance(kind, str):
        if kind in _IMAGE_READ_KINDS:
            return "color" if kind == "colorimage" else kind
        from difflib import get_close_matches

        folded = kind.lower()
        matches = ["colorimage"] if folded == "rgb" else get_close_matches(folded, _IMAGE_READ_KINDS, n=1)
    else:
        matches = []
    from backend_safe import _notice

    suggestion = f" Did you mean {matches[0]!r}?" if matches else ""
    _notice(caller, f"unknown data_kind {kind!r}. Reading grayscale. "
            f"Use 'image', 'color', 'colorimage', or 'region'.{suggestion}", slot="data_kind")
    return None


__all__ = [
    "to_float01", "to_uint8", "ensure_gray", "ensure_color", "normalize",
    "apply_cmap", "colorize_depth", "colorize_disparity", "colorize_labels",
    "colorize_height", "colorize_flow", "shaded_relief", "overlay_mask",
    "save", "load", "save_ply", "COLORMAPS",
    # 2026-09-08: 疑似カラーの「種類」を増やした回(ユーザー指摘)
    "colorize_categorical", "colorize_bivariate", "colorize_significance",
    "NORMS", "QUALITATIVE", "PERCEPTUAL_SAFE", "CVD_SAFE", "CYCLIC",
]

# A library of false-colour palettes (HDevelop-style pseudo-colour). Sequential
# ones are control-point ramps; a few are analytic. All are approximations of the
# well-known public-domain maps, chosen to read as distinct, legible palettes.
_LUTS = {
    "viridis": [[0.267, 0.005, 0.329], [0.283, 0.141, 0.458], [0.254, 0.265, 0.530],
                [0.207, 0.372, 0.553], [0.164, 0.471, 0.558], [0.128, 0.567, 0.551],
                [0.135, 0.659, 0.518], [0.267, 0.749, 0.441], [0.478, 0.821, 0.318],
                [0.741, 0.873, 0.150], [0.993, 0.906, 0.144]],
    "turbo": [[0.19, 0.07, 0.23], [0.27, 0.31, 0.84], [0.11, 0.56, 0.99],
              [0.07, 0.79, 0.75], [0.30, 0.92, 0.44], [0.71, 0.96, 0.22],
              [0.95, 0.76, 0.16], [0.98, 0.47, 0.12], [0.85, 0.20, 0.05], [0.63, 0.07, 0.02]],
    "magma": [[0.0, 0.0, 0.02], [0.1, 0.06, 0.2], [0.28, 0.06, 0.4], [0.5, 0.12, 0.42],
              [0.72, 0.2, 0.33], [0.9, 0.36, 0.24], [0.98, 0.6, 0.35], [0.99, 0.8, 0.55],
              [0.99, 0.99, 0.75]],
    "plasma": [[0.05, 0.03, 0.53], [0.35, 0.0, 0.65], [0.6, 0.13, 0.6], [0.8, 0.3, 0.47],
               [0.93, 0.47, 0.33], [0.99, 0.65, 0.2], [0.96, 0.83, 0.14], [0.94, 0.98, 0.13]],
    "inferno": [[0.0, 0.0, 0.02], [0.15, 0.04, 0.24], [0.4, 0.07, 0.35], [0.65, 0.17, 0.28],
                [0.87, 0.35, 0.14], [0.98, 0.6, 0.06], [0.99, 0.85, 0.35], [0.99, 1.0, 0.9]],
    "cividis": [[0.0, 0.13, 0.3], [0.0, 0.3, 0.5], [0.3, 0.45, 0.55], [0.55, 0.58, 0.55],
                [0.78, 0.72, 0.45], [1.0, 0.9, 0.2]],
    "terrain": [[0.2, 0.2, 0.6], [0.0, 0.6, 1.0], [0.0, 0.8, 0.4], [0.9, 0.9, 0.5],
                [0.6, 0.45, 0.35], [1.0, 1.0, 1.0]],
    "ocean": [[0.0, 0.0, 0.0], [0.0, 0.15, 0.35], [0.0, 0.4, 0.55], [0.3, 0.7, 0.8],
              [0.75, 0.95, 1.0]],
    "coolwarm": [[0.23, 0.30, 0.75], [0.55, 0.6, 0.85], [0.87, 0.87, 0.87],
                 [0.9, 0.6, 0.5], [0.71, 0.02, 0.15]],       # diverging (blue-white-red)
}
# --------------------------------------------------------------------------- #
# 2026-09-08 に足したパレット —— 「種類が少なくないか」(ユーザー)への答え        #
# --------------------------------------------------------------------------- #
# 数えると 16 あったが、**足りないのは枚数ではなく種類**だった。実測した内訳:
#
#   * **巡回**(位相・向き)は ``hsv`` の 1 枚だけ。しかも明度が 5 回行き来する
#     (同じ尺度で viridis は 0 回)。干渉計・モノジェニック位相・四元数と、
#     この repo は位相を扱う op を多く持つのに、位相用の素直なマップが無い。
#   * **質的**(ラベル・分類)は ``colorize_labels`` の乱数 RGB だけ。隣り合う
#     ラベルが似た色になることがあり、色覚特性への配慮も無い。
#   * **等輝度**(構造の上に色だけ重ねる)が無い。明度が動くマップを重ねると、
#     下の陰影と混ざって「明るい = 値が大きい」なのか「明るい = 山の南斜面」なのか
#     読者に区別できない。
#
# 明度の実測(CIE L*、256 段、折返し = 明度の増減が反転した回数):
#   hsv 5 / jet 3 / terrain 2 / turbo 1 / viridis 0 / cividis 0 / gray 0
_LUTS.update({
    # 巡回(端と端が同じ色。位相・方位・時刻に使う)
    "twilight": [[0.886, 0.850, 0.887], [0.606, 0.720, 0.858], [0.325, 0.545, 0.767],
                 [0.208, 0.373, 0.596], [0.180, 0.212, 0.376], [0.180, 0.110, 0.196],
                 [0.373, 0.129, 0.196], [0.596, 0.208, 0.212], [0.767, 0.373, 0.325],
                 [0.858, 0.606, 0.545], [0.886, 0.850, 0.887]],
    # 干渉縞・位相マップの慣用色(赤→黄→緑→青→紫→赤)。twilight より彩度が高い
    "phase": [[0.850, 0.180, 0.180], [0.910, 0.560, 0.130], [0.800, 0.800, 0.150],
              [0.300, 0.750, 0.300], [0.150, 0.700, 0.700], [0.180, 0.400, 0.850],
              [0.480, 0.220, 0.780], [0.780, 0.220, 0.560], [0.850, 0.180, 0.180]],
    # 等輝度(L* をほぼ一定に保つ。陰影つきの図に色だけ重ねる用)
    "isolum": [[0.60, 0.52, 0.78], [0.44, 0.60, 0.83], [0.34, 0.66, 0.70],
               [0.42, 0.66, 0.47], [0.62, 0.61, 0.36], [0.78, 0.53, 0.44],
               [0.76, 0.49, 0.66]],
})

#: 質的(カテゴリ)パレット。**順序の無い量**に使う —— 連続マップを離散ラベルに
#: 使うと、番号の大小が「近さ」に見えてしまう(ラベル 3 とラベル 4 は隣ではない)。
QUALITATIVE = {
    # 10 色。色覚特性(P/D 型)でも隣り合わないように明度差を付けてある
    "tab10": [[0.121, 0.466, 0.705], [1.000, 0.498, 0.054], [0.172, 0.627, 0.172],
              [0.839, 0.152, 0.156], [0.580, 0.403, 0.741], [0.549, 0.337, 0.294],
              [0.890, 0.466, 0.760], [0.498, 0.498, 0.498], [0.737, 0.741, 0.133],
              [0.090, 0.745, 0.811]],
    # 8 色。Wong (2011) "Points of view: Color blindness", Nature Methods 8, 441.
    # 公開されている色覚安全パレット
    "wong": [[0.000, 0.447, 0.698], [0.902, 0.624, 0.000], [0.000, 0.620, 0.451],
             [0.941, 0.894, 0.259], [0.337, 0.706, 0.914], [0.835, 0.369, 0.000],
             [0.800, 0.475, 0.655], [0.000, 0.000, 0.000]],
}

#: 順序を素直に見せるマップ。「どれを選べばよいか」を道具の側が持つ ——
#: 19 個並べて選ばせるのは案内ではない。
#:
#: ★**判定は 2 つ**(2026-09-08、同日中に直した)。最初は「CIE L* の折返しが 0 回」
#: だけで選んでいたが、``poc_colormap_readability`` が **``cividis`` は折返し 0 回
#: なのに色差の尾根を立てる**ことを実測した。明度が単調でも、色差の刻みが不均一なら
#: なめらかな場に**無い境目**が見える —— 片側の基準で「安全」と名乗っていた。
#:
#: 実測(512 段、隣接色差の max / median と、中央値の 1.6 倍を超える局所最大の数):
#:
#: ==========  ==========  ==============  ==========
#: マップ      L* 折返し   ΔE max/median   尾根の本数
#: ==========  ==========  ==============  ==========
#: ``gray``             0            1.33           0
#: ``viridis``          0            1.38           0
#: ``plasma``           0            1.38           0
#: ``magma``            0            1.48           0
#: ``inferno``          0            1.50           0
#: ``cividis``          0            **2.23**       **1**
#: ``turbo``            1            1.78           1
#: ==========  ==========  ==============  ==========
#:
#: ``cividis`` を外したのは**この repo の近似 LUT が粗いから**で、公開されている
#: cividis そのものの問題ではない(制御点 6 個は逐次マップの中で最少)。
#: 色覚特性への配慮で選びたい向きには :data:`CVD_SAFE` を用意した。
#: ``tests/test_pseudocolour_family.py`` が両方の基準を毎回測る。
PERCEPTUAL_SAFE = ("viridis", "plasma", "magma", "inferno", "gray")

#: 色覚特性(P/D 型)でも順序が読めるとされるマップ。★``cividis`` の近似 LUT は
#: 制御点が 6 個で色差の刻みが粗く、:data:`PERCEPTUAL_SAFE` の基準は満たさない
#: (実測 ΔE max/median 2.23)。制御点を増やせば両方に入れられる ——
#: 一次情報の値を手で写すと誤記の前科があるので、出典を確認できるまで保留。
CVD_SAFE = ("viridis", "cividis")

#: 端と端が同じ色のマップ(位相・方位に使ってよいもの)。
CYCLIC = ("twilight", "phase", "hsv")

COLORMAPS = ("gray", "jet", "viridis", "turbo", "magma", "plasma", "inferno",
             "cividis", "hot", "cool", "hsv", "terrain", "ocean", "coolwarm", "spring", "bone",
             # 2026-09-08 追加
             "twilight", "phase", "isolum")


# ---- input coercion -------------------------------------------------------- #
def to_float01(x):
    """Coerce an image-like to float64 in [0, 1].

    Handles bool (0/1), unsigned ints (divide by the dtype max: uint8 -> /255,
    uint16 -> /65535), signed ints and float (passed through — assumed already
    normalised). PIL images and file paths are read if the optional backend is
    available.

    **Signed integers** map the *full dtype range* affinely onto [0, 1]:
    ``int16 -32768 -> 0.0``, ``0 -> 0.5``, ``32767 -> 1.0`` (before 2026-09-03
    they were divided by the dtype max, which put a signed image in [-1, 1] and
    broke the [0, 1] contract every operator relies on). A signed array that is
    known to hold only non-negative values and should scale like its unsigned
    twin must be cast first (``a.astype(np.uint16)``).
    """
    if isinstance(x, str):
        return load(x)
    if type(x).__module__.startswith("PIL"):
        x = np.asarray(x)
    a = np.asarray(x)
    if a.dtype == bool:
        return a.astype(np.float64)
    if a.dtype.kind == "u":
        return np.divide(a, float(np.iinfo(a.dtype).max), dtype=np.float64)    # one new array, not two
    if a.dtype.kind == "i":
        info = np.iinfo(a.dtype)
        lo, hi = float(info.min), float(info.max)
        return np.subtract(a, lo, dtype=np.float64) / (hi - lo)
    return a.astype(np.float64)


def to_uint8(x):
    """Clip a [0, 1] array to uint8 [0, 255], **rounding** to the nearest level.

    ★2026-09-20(GenSpark 第 18 報 N75): ``astype`` は切り捨てなので 0.999 が 254 になり、往復誤差が
    1/255 だった。四捨五入で 1/510 に(0.5 は偶数へ = numpy の round)。
    """
    return np.clip(np.round(np.asarray(x, np.float64) * 255.0), 0, 255).astype(np.uint8)


def normalize(x, vmin=None, vmax=None):
    """Linearly rescale finite values to [0, 1] over [vmin, vmax] (auto if None).
    Non-finite entries are left as-is (callers usually mask them).

    退化ケース(``hi <= lo``、定数配列や 1 要素配列)では ``hi = lo + 1`` に倒すので
    **出力は一様 0** になる。値の大小は失われるが例外は出ない —— 尺度を固定したい
    呼び出し側は ``vmin`` / ``vmax`` を明示すること(:func:`apply_cmap` の注記)。"""
    a = np.asarray(x, np.float64)
    fin = np.isfinite(a)
    if not fin.any():
        return np.zeros_like(a)
    lo = float(a[fin].min()) if vmin is None else float(vmin)
    hi = float(a[fin].max()) if vmax is None else float(vmax)
    if hi <= lo:
        hi = lo + 1.0
    return (a - lo) / (hi - lo)


_GREY_WEIGHTS = {"bt601": (0.299, 0.587, 0.114), "bt709": (0.2126, 0.7152, 0.0722),
                 "mean": (1 / 3,) * 3}
_BT601 = np.asarray(_GREY_WEIGHTS["bt601"])
_BT601.flags.writeable = False


def _grey_weights(method, weights):
    """RGB 係数を検証する。 / Validate the RGB coefficients."""
    if method is None:
        method = "bt601" if weights is None else "custom"
    if not isinstance(method, str) or (method not in _GREY_WEIGHTS and method != "custom"):
        raise ValueError("grey method must be 'bt601', 'bt709', 'mean' or 'custom'")
    if method != "custom":
        if weights is not None:
            raise ValueError("grey weights require method='custom'")
        return _GREY_WEIGHTS[method]
    w = np.asarray(weights)
    if (w.dtype.kind not in "iuf" or (isinstance(weights, (tuple, list))
                                    and any(isinstance(x, (bool, np.bool_)) for x in weights))):
        raise ValueError("grey weights must be three real, finite, nonnegative RGB coefficients summing to 1")
    w = w.astype(np.float64, copy=False)
    if w.shape != (3,) or not np.isfinite(w).all() or (w < 0).any() or not np.isclose(
            w.sum(), 1.0, rtol=0.0, atol=1e-12):
        raise ValueError("grey weights must be three real, finite, nonnegative RGB coefficients summing to 1")
    return w


def ensure_gray(x, *, method=None, weights=None):
    """Collapse an ``(H, W, 3)`` RGB array to one channel (Rec.601 weights); anything else passes through.

    **Channels only — no rescaling**: a ``uint8`` image comes back as float64 in 0..255, a ``uint16``
    one in 0..65535. Bring the *values* onto [0, 1] with :func:`to_float01` (dtype-aware) or
    :func:`normalize` (min/max) — the two are different contracts on purpose (2026-09-20,
    GenSpark 第 34 報 N121: the three names looked interchangeable and were not).

    RGB 順の実数係数を選べる。Select RGB coefficients: ``bt601`` (default: .299, .587, .114),
    ``bt709`` (.2126, .7152, .0722), ``mean`` (1/3 each), or ``custom`` with three nonnegative
    real ``weights`` summing to 1. Supplying only ``weights`` selects the custom formula.
    """
    w = _BT601 if method is None and weights is None else np.asarray(_grey_weights(method, weights))
    a = np.asarray(x, np.float64)
    if a.ndim == 3 and a.shape[-1] == 3:
        return a @ w
    return a


def ensure_color(x):
    """(H, W, 3) の float64 にそろえる(灰色は 3 チャネルへ複製、1 チャネルも同様、RGBA はアルファを捨てる)。

    ★2026-10-02: 以前は 2-D だけを複製し、RGBA は 4 チャネルのまま返していた(呼び出し側は 3 色で上描きする)。
    """
    a = np.asarray(x, np.float64)
    if a.ndim == 2:
        return np.repeat(a[:, :, None], 3, axis=2)
    if a.ndim == 3 and a.shape[2] == 1:
        return np.repeat(a, 3, axis=2)
    if a.ndim == 3 and a.shape[2] == 4:
        return a[:, :, :3].copy()
    return a


# ---- colormaps (numpy-only) ------------------------------------------------ #
def _lut(t, ctrl):
    ctrl = np.asarray(ctrl, np.float64)
    k = len(ctrl)
    pos = np.clip(t, 0, 1) * (k - 1)
    i0 = np.clip(np.floor(pos).astype(int), 0, k - 1)
    i1 = np.clip(i0 + 1, 0, k - 1)
    f = (pos - i0)[..., None]
    return ctrl[i0] * (1 - f) + ctrl[i1] * f


def _jet(t):
    t = np.clip(t, 0, 1)
    r = np.clip(1.5 - np.abs(4 * t - 3), 0, 1)
    g = np.clip(1.5 - np.abs(4 * t - 2), 0, 1)
    b = np.clip(1.5 - np.abs(4 * t - 1), 0, 1)
    return np.stack([r, g, b], axis=-1)


def _hsv(t):
    h = np.clip(t, 0, 1) * 6.0
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    v = np.ones_like(t); p = np.zeros_like(t); q = 1 - f
    cond = [i == 0, i == 1, i == 2, i == 3, i == 4, i == 5]
    r = np.select(cond, [v, q, p, p, f, v])
    g = np.select(cond, [f, v, v, q, p, p])
    b = np.select(cond, [p, p, f, v, v, q])
    return np.stack([r, g, b], axis=-1)


_LUTS["bone"] = [[0.0, 0.0, 0.0], [0.33, 0.33, 0.46], [0.66, 0.78, 0.78], [1.0, 1.0, 1.0]]

_ANALYTIC = {
    "gray": lambda t: np.repeat(t[..., None], 3, axis=-1),
    "jet": _jet,
    "hot": lambda t: np.stack([np.clip(3 * t, 0, 1), np.clip(3 * t - 1, 0, 1),
                               np.clip(3 * t - 2, 0, 1)], axis=-1),
    "cool": lambda t: np.stack([t, 1 - t, np.ones_like(t)], axis=-1),
    "spring": lambda t: np.stack([np.ones_like(t), t, 1 - t], axis=-1),
    "hsv": _hsv,
}


#: 値 → [0,1] の**写し方**。パレットと直交する軸で、実務ではこちらのほうが効く
#: (2026-09-08: それまで線形しか無かった)。``percentile`` / ``rank`` は配列全体を
#: 見るので、複数枚を比べるときは ``vmin`` / ``vmax`` を明示すること。
NORMS = ("linear", "log", "symlog", "sqrt", "power", "percentile", "rank", "symmetric")


def _scale(a, fin, vmin, vmax, norm, gamma, percentile):
    """有限セルを [0,1] へ写す。``norm`` ごとに写し方を変える。"""
    v = a[fin] if fin.any() else np.zeros(1)
    if norm == "percentile":
        lo_p, hi_p = percentile
        lo = float(np.percentile(v, lo_p)) if vmin is None else float(vmin)
        hi = float(np.percentile(v, hi_p)) if vmax is None else float(vmax)
        return np.clip(normalize(a, lo, hi), 0.0, 1.0)
    if norm == "rank":
        # 分位(ヒストグラム平坦化)。外れ値が 1 個あっても中身が潰れない
        out = np.zeros_like(a)
        order = np.argsort(v, kind="stable")
        ranks = np.empty(v.size)
        ranks[order] = np.linspace(0.0, 1.0, v.size) if v.size > 1 else 0.0
        out[fin] = ranks
        return out
    if norm == "symmetric":
        m = float(np.max(np.abs(v))) if vmax is None else float(vmax)
        m = m if m > 0 else 1.0
        return np.clip((a / m) * 0.5 + 0.5, 0.0, 1.0)     # 0 が必ず中央
    lo = float(v.min()) if vmin is None else float(vmin)
    hi = float(v.max()) if vmax is None else float(vmax)
    if norm == "log":
        # 正の量(強度・計数)専用。負や 0 があると対数が定義できないので
        # **黙って持ち上げず**、最小の正の値を下端にする(そう書いてあること)
        pos = v[v > 0]
        lo = float(pos.min()) if (vmin is None and pos.size) else max(lo, 1e-300)
        hi = max(hi, lo * (1.0 + 1e-12))
        t = (np.log10(np.maximum(a, lo)) - np.log10(lo)) / (np.log10(hi) - np.log10(lo))
        return np.clip(t, 0.0, 1.0)
    if norm == "symlog":
        m = float(np.max(np.abs(v))) if vmax is None else float(vmax)
        m = m if m > 0 else 1.0
        s = np.sign(a) * np.log10(1.0 + np.abs(a) / (m * 1e-3)) / np.log10(1.0 + 1e3)
        return np.clip(s * 0.5 + 0.5, 0.0, 1.0)
    t = normalize(a, lo, hi)
    if norm == "sqrt":
        return np.sqrt(np.clip(t, 0.0, 1.0))
    if norm == "power":
        return np.clip(t, 0.0, 1.0) ** float(gamma)
    return t                                              # linear(clip は呼び手側)


def apply_cmap(x, name: str = "viridis", vmin=None, vmax=None, invalid=(0, 0, 0),
               norm: str = "linear", gamma: float = 2.2, percentile=(2.0, 98.0),
               levels: int | None = None, under=None, over=None):
    """Map a scalar field to an (H, W, 3) RGB image in [0, 1] using a false-colour
    palette (see ``COLORMAPS``).

    Values are normalised over [vmin, vmax] (auto from finite data if None).
    Non-finite cells (e.g. ``inf`` in a depth map) are painted *invalid*.

    ★★ 正規化は「渡した配列の中だけ」で行う(2026-09-02 に明文化)★★
        ``vmin`` / ``vmax`` を省くと **その呼び出しで渡された配列の min/max** が
        両端になる。したがって

        * **1 点ずつ呼ぶと必ず同じ色になる**。要素が 1 つなら min==max なので
          ``normalize`` が ``hi = lo + 1`` に倒し、``t = 0`` = カラーマップの下端に
          なる(実測: ``apply_cmap([[0.0]])`` / ``[[0.3]]`` / ``[[0.9]]`` はどれも
          viridis の (0.267, 0.005, 0.329))。**警告も例外も出ない**ので、
          値が色に効いていないことに気づけない。
        * 同じ理由で、**複数の画像を別々に呼ぶと色スケールが揃わない**
          (各画像が自分の min/max で伸ばされる)。

        値と色の対応を固定したい / 複数枚を比較したいときは **必ず ``vmin`` と
        ``vmax`` を明示**すること::

            rgb = apply_cmap(depth, "viridis", vmin=0.0, vmax=5.0)   # 常に同じ尺度

        1 点だけ色にしたい場合も同じ(``apply_cmap([[v]], vmin=lo, vmax=hi)``)。

    ★**写し方(``norm``)はパレットと直交する軸**で、実務ではこちらのほうが効く
    (2026-09-08 に追加。それまで線形しか無かった):

    ==============  =======================================================
    ``norm``        いつ使うか
    ==============  =======================================================
    ``linear``      既定。物理量をそのまま比べる
    ``log``         強度・計数など**正の量で桁が広い**もの。負や 0 は
                    下端へ寄せる(黙って持ち上げない)
    ``symlog``      符号があって桁も広い(残差・流れの発散)
    ``sqrt``        暗部を持ち上げる。``power`` は ``gamma`` で任意
    ``percentile``  外れ値 1 個で全体が潰れるのを防ぐ(既定 2–98 %)
    ``rank``        分位。**分布の形を捨てて順序だけ見せる**ので、
                    「どこが高いか」は分かるが「どれだけ高いか」は分からない
    ``symmetric``   0 を必ず中央に置く(発散マップと組で使う)
    ==============  =======================================================

    ``levels`` を与えると **n 段に量子化**する(計測の等高線・干渉縞のように
    段を数えたいとき。連続で塗ると 1 段の差が読めない)。

    ★``under`` / ``over`` を与えると、``[vmin, vmax]`` の**外側を別の色**にする。
    既定(``None``)は今までどおり端の色へ丸める —— つまり**範囲外と正当な最小値が
    同じ色になる**。実測(2026-09-08): ``vmin`` 省略でも ``-5`` は viridis の下端
    ``(0.267, 0.005, 0.329)`` になり、区別する手段が無かった。図で「振り切れた」と
    「ちょうど下端」を見分けたいときは必ず指定すること。

    Args:
        norm: 上の表。``NORMS`` のいずれか。
        gamma: ``norm="power"`` の指数(既定 2.2)。
        percentile: ``norm="percentile"`` の下端・上端 [%](既定 (2, 98))。
        levels: 段数(``None`` で連続)。
        under, over: 範囲外の色 ``(r, g, b)``。``None`` で丸める(従来どおり)。
    Raises:
        ValueError: 未知の ``name`` / ``norm``、``levels < 2``。
    """
    a = np.asarray(x, np.float64)
    fin = np.isfinite(a)
    if norm not in NORMS:
        raise ValueError("unknown norm %r (have %s)" % (norm, NORMS))
    safe = np.where(fin, a, 0.0)
    t = _scale(safe, fin, vmin, vmax, norm, gamma, percentile)
    if levels is not None:
        n = int(levels)
        if n < 2:
            raise ValueError("levels must be >= 2 (got %r) — one band is not a map" % (levels,))
        t = np.clip(np.floor(np.clip(t, 0, 1) * n), 0, n - 1) / (n - 1)
    if name in _ANALYTIC:
        rgb = _ANALYTIC[name](t)
    elif name in _LUTS:
        rgb = _lut(t, _LUTS[name])
    else:
        raise ValueError("unknown colormap %r (have %s)" % (name, COLORMAPS))
    rgb = np.clip(rgb, 0, 1).copy()
    if under is not None or over is not None:
        v = a[fin] if fin.any() else np.zeros(1)
        lo = float(v.min()) if vmin is None else float(vmin)
        hi = float(v.max()) if vmax is None else float(vmax)
        if under is not None:
            rgb[fin & (a < lo)] = np.asarray(under, np.float64)
        if over is not None:
            rgb[fin & (a > hi)] = np.asarray(over, np.float64)
    rgb[~fin] = np.asarray(invalid, np.float64)
    return rgb


def colorize_depth(depth, name="turbo", **kw):
    """Colourise a depth map; ``inf``/unknown -> black.

    ★2026-09-08: ``vmin`` / ``vmax`` / ``norm`` / ``levels`` / ``under`` / ``over``
    をそのまま :func:`apply_cmap` へ渡すようにした。それまでこの薄い包みは
    **``name`` しか受けず**、下の層に在る値域指定と番兵色を落としていた
    (族の中で契約が片側だけ、という形。KNOWN_ISSUES §42)。
    """
    return apply_cmap(depth, name=name, **kw)


def colorize_disparity(disp, name="turbo", **kw):
    """視差マップをカラーマップで RGB に塗る(既定のマップは ``turbo``)。

    ★**既定を ``jet`` から ``turbo`` に変えた**(2026-09-08)。虹色という見た目は
    現場の慣習として残しつつ、``jet`` は明度が行ったり来たりするので**無い境目を
    作る**。CIE L* を 256 段で測った折返しの回数(増減が反転した回数):

    ====================  ==========  ==================
    マップ                折返し      刻みの変動係数
    ====================  ==========  ==================
    ``hsv``                        5                0.97
    ``jet``(旧既定)              3                0.60
    ``turbo``(新既定)            1                0.42
    ``viridis``                    0                0.08
    ====================  ==========  ==================

    順序をいちばん正直に見せたいなら ``viridis``(``PERCEPTUAL_SAFE`` の一覧)。
    ``name="jet"`` と明示すれば従来の色に戻せる。
    """
    return apply_cmap(disp, name=name, **kw)


def colorize_categorical(labels, palette="tab10", background=(0.0, 0.0, 0.0), cycle=False):
    """ラベル(**順序の無い量**)を質的パレットで塗る。→ ``(H, W, 3)``。

    :func:`colorize_labels` は乱数 RGB を割り当てるので、隣り合うラベルが似た色に
    なることがあり、色覚特性への配慮も無い。こちらは公開されている質的パレットを
    順に割り当てる(``QUALITATIVE`` = ``tab10`` / ``wong``)。

    ★連続マップ(viridis 等)をラベルに使ってはいけない —— 番号の大小が「近さ」に
    見え、ラベル 3 とラベル 4 が隣の領域だと**読者が誤解する**。

    ★**色数を超えたら既定で拒否する**(2026-09-08、``poc_colormap_readability`` の
    指摘で fail-closed にした)。最初の版は黙って循環していたので、24 領域を
    ``tab10`` で塗ると**隣り合う領域が同じ色**になり(実測: 隣接色差の最小 0.0 が
    3 組)、しかもそれを呼び手が知る手段が無かった。循環してよいなら
    ``cycle=True`` と明示する —— 明示していれば図の読み方も変わる。

    Args:
        labels: 整数ラベル(0 = 背景)。
        palette: ``QUALITATIVE`` のキー。
        background: ラベル 0 の色。
        cycle: True なら色数を超えたラベルを循環させる(既定 False = 拒否)。
    Raises:
        ValueError: 未知の ``palette``。
        ValueError: ``cycle=False`` でラベルの最大値がパレットの色数を超えるとき。
    """
    if palette not in QUALITATIVE:
        raise ValueError("unknown qualitative palette %r (have %s)"
                         % (palette, tuple(QUALITATIVE)))
    lab = np.asarray(labels)
    pal = np.asarray(QUALITATIVE[palette], np.float64)
    out = np.zeros(lab.shape + (3,), np.float64)
    out[...] = np.asarray(background, np.float64)
    pos = lab > 0
    if pos.any():
        hi = int(lab[pos].max())
        if hi > len(pal) and not cycle:
            raise ValueError(
                "colorize_categorical: label %d exceeds the %d colours of palette %r, "
                "so two regions would get the same colour with nothing in the result to "
                "say so (measured: 24 regions on 'tab10' put 3 adjacent pairs below the "
                "just-noticeable difference). Pass cycle=True to accept that, or use "
                "colorize_labels for many labels" % (hi, len(pal), palette))
        idx = (lab[pos].astype(np.int64) - 1) % len(pal)
        out[pos] = pal[idx]
    return out


def colorize_bivariate(value, weight, name="viridis", vmin=None, vmax=None,
                       wmin=None, wmax=None, floor=0.15, norm="linear"):
    """**2 つの量を 1 枚に**塗る: 色 = ``value``、明るさ = ``weight``。

    「どこがどれだけか」と「その値をどれだけ信じてよいか」は別の量なのに、
    図では 1 枚に畳まれがちで、**疎な領域の外れ値が濃い色で目立つ**という
    決まった嘘が出る。重み(点数・信頼度・SN 比)で明度を落とすと、
    薄いところは薄く見える。

    実例: 沈下量(``value``)× 有意性の余裕(``weight`` = |d| / LoD)。
    光学なら位相 × 変調度、写真なら深度 × マッチングコスト。

    Args:
        value: 色にする量。
        weight: 明るさにする量(同形)。``[wmin, wmax]`` で [0,1] に写す。
        floor: 重み 0 のときの明るさ(0 だと真っ黒になり、形が読めない)。
    Returns:
        ``(H, W, 3)`` float [0,1]。
    Raises:
        ValueError: 形が違う。
    """
    v = np.asarray(value, np.float64)
    w = np.asarray(weight, np.float64)
    if v.shape != w.shape:
        raise ValueError("colorize_bivariate: value %r and weight %r must have the "
                         "same shape" % (v.shape, w.shape))
    rgb = apply_cmap(v, name=name, vmin=vmin, vmax=vmax, norm=norm)
    fw = np.isfinite(w)
    k = normalize(np.where(fw, w, 0.0), wmin, wmax)
    k = np.clip(k, 0.0, 1.0) * (1.0 - float(floor)) + float(floor)
    k = np.where(fw, k, float(floor))
    return np.clip(rgb * k[..., None], 0.0, 1.0)


def colorize_significance(value, significant, name="coolwarm", vmin=None, vmax=None,
                          norm="symmetric", dim=0.25):
    """有意でないところを**灰色に落として**塗る。→ ``(H, W, 3)``。

    「平均は -2.43 mm 沈んだ」と「有意に沈んだのは 49.9 % で、その平均は
    -4.34 mm」は別の話で、1 枚の色地図に全部を濃く塗ると前者しか読めない
    (``poc_settlement_significance`` の実測)。判定を通らなかったセルは彩度を
    落とし、**在るけれど言い切れない**ことを図の上で表す。

    Args:
        significant: bool 配列(同形)。True のセルだけ元の色で塗る。
        dim: 有意でないセルに残す彩度(0 = 完全な灰、1 = そのまま)。
    Raises:
        ValueError: 形が違う。
    """
    v = np.asarray(value, np.float64)
    s = np.asarray(significant, bool)
    if v.shape != s.shape:
        raise ValueError("colorize_significance: value %r and significant %r must "
                         "have the same shape" % (v.shape, s.shape))
    rgb = apply_cmap(v, name=name, vmin=vmin, vmax=vmax, norm=norm)
    gray = rgb @ np.array([0.299, 0.587, 0.114])
    d = float(dim)
    mixed = gray[..., None] * (1.0 - d) + rgb * d
    return np.where(s[..., None], rgb, mixed)


def shaded_relief(heightmap, azimuth: float = 315.0, altitude: float = 45.0, z: float = 1.0):
    """Hillshade of a height map -> gray [0,1] shaded surface (a pseudo-3-D view of
    a height/depth image). *azimuth*/*altitude* are the light direction in degrees;
    the azimuth is measured from north (row 0 is north) towards east, as in
    :func:`demops.dem_hillshade`, so the default 315 lights the north-west slopes."""
    h = np.asarray(heightmap, np.float64)
    if not np.isfinite(h).all():
        fill = float(np.nanmin(h[np.isfinite(h)])) if np.isfinite(h).any() else 0.0
        h = np.where(np.isfinite(h), h, fill)
    gy, gx = np.gradient(h * float(z))
    slope = np.pi / 2 - np.arctan(np.hypot(gx, gy))
    # R080 SHADE-DIR: gy grows towards south (rows go down); the aspect angle is counted from east towards
    # north like az below. arctan2(-gx, gy) lit the slopes facing away from the light
    aspect = np.arctan2(gy, -gx)
    az = np.deg2rad(360.0 - azimuth + 90.0)
    alt = np.deg2rad(altitude)
    shade = (np.sin(alt) * np.sin(slope)
             + np.cos(alt) * np.cos(slope) * np.cos(az - aspect))
    return np.clip(shade, 0, 1)


def colorize_height(heightmap, name="terrain", relief=True, azimuth=315.0, altitude=45.0):
    """False-colour a height map and (optionally) modulate it by hillshade so the
    surface reads as 2.5-D. Returns an (H, W, 3) RGB image."""
    rgb = apply_cmap(heightmap, name=name)
    if relief:
        sh = shaded_relief(heightmap, azimuth, altitude)[..., None]
        rgb = np.clip(rgb * (0.4 + 0.6 * sh), 0, 1)
    return rgb


def colorize_flow(u, v, max_mag=None):
    """Middlebury-style colour wheel for an optical-flow field: hue = motion
    direction, brightness = speed. Zero motion -> black. Returns (H, W, 3) in
    [0, 1]. *max_mag* fixes the speed that saturates to full brightness (auto =
    the field's max), so several frames can share one scale."""
    u = np.asarray(u, np.float64)
    v = np.asarray(v, np.float64)
    ang = (np.arctan2(v, u) / (2.0 * np.pi)) % 1.0     # direction -> hue in [0,1)
    mag = np.hypot(u, v)
    m = float(max_mag) if max_mag else (float(mag.max()) if mag.size and mag.max() > 0 else 1.0)
    val = np.clip(mag / m, 0.0, 1.0)                   # speed -> brightness
    rgb = _hsv(ang) * val[..., None]
    return np.clip(rgb, 0.0, 1.0)


def colorize_labels(labels, seed: int = 0):
    """Distinct random colour per positive label; label 0 (background) -> black.

    *labels* must hold integers (an integer dtype, or a float array of whole numbers — the
    fullseye label contract). ★2026-09-20 (GenSpark 第 27 報 N100): a float image in [0, 1] was
    silently truncated to all-zero labels and came back as a black image; now ``ValueError``.
    """
    lab0 = np.asarray(labels)
    if lab0.dtype.kind == "f":
        if lab0.size and (not np.isfinite(lab0).all() or not np.array_equal(lab0, np.round(lab0))):
            raise ValueError("colorize_labels: labels must be whole numbers (a label map), got float values "
                             "in [%.3g, %.3g] — threshold or label the image first (e.g. connection / label)"
                             % (float(np.nanmin(lab0)), float(np.nanmax(lab0))))
    elif lab0.dtype.kind not in "iub":
        raise ValueError("colorize_labels: labels must be an integer array, got dtype %s" % lab0.dtype)
    lab = lab0.astype(int)
    n = int(lab.max())
    rng = np.random.default_rng(seed)
    cols = rng.random((n + 1, 3))
    cols[0] = 0.0
    return cols[np.clip(lab, 0, n)]


def overlay_mask(image, mask, color=(1.0, 0.0, 0.0), alpha: float = 0.5,
                 mode: str = "fill", line_width: int = 1):
    """Blend *color* onto *image* on the region *mask* (mask > 0.5).

    ``mode='fill'`` (default) paints the whole region; ``mode='margin'`` paints only
    its boundary, ``line_width`` px thick — HDevelop ``dev_set_draw('margin')``."""
    import backend_safe
    image = backend_safe._picture_0_1(image)
    backend_safe._warn_if_0_255("drawing on a picture", image)
    img = ensure_color(image).copy()
    m = np.asarray(mask) > 0.5
    if mode == "margin" and m.any():
        from scipy import ndimage
        er = ndimage.binary_erosion(m, iterations=max(1, int(line_width)))
        m = m & ~er                               # a boundary band of the requested width
    col = np.asarray(color, np.float64)
    img[m] = (1 - alpha) * img[m] + alpha * col
    return np.clip(img, 0, 1)


# ---- file save / load ------------------------------------------------------ #
def _cv2():
    try:
        import cv2
        return cv2
    except Exception:
        return None


#: cv2 が書ける拡張子の候補(実際に書けるかは ``cv2.haveImageWriter`` で確かめる)。
_WRITE_EXT_CANDIDATES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".pfm", ".ppm", ".pgm", ".pbm", ".hdr", ".exr")
#: 16 bit / float を無損失に持てる拡張子。
_EXT_16BIT = (".png", ".tif", ".tiff")
_EXT_FLOAT = (".pfm", ".tif", ".tiff")


def writable_extensions() -> list[str]:
    """この環境の OpenCV が書ける画像拡張子(``save`` のエラー文が案内する一覧)。"""
    cv2 = _cv2()
    if cv2 is None or not hasattr(cv2, "haveImageWriter"):
        return list(_WRITE_EXT_CANDIDATES)
    return [e for e in _WRITE_EXT_CANDIDATES if cv2.haveImageWriter("x" + e)]


def _check_write_target(path, ext: str, function="save") -> None:
    """Reject impossible output paths before encoding / 符号化前に書き込めないパスを拒む。"""
    import os
    if os.name == "nt" and os.path.basename(path).endswith((".", " ")):
        raise ValueError(f"{function}: the file name must end with its extension, without a trailing dot or space")
    if not ext:
        raise ValueError("%s: %r has no extension — the image format is chosen by the extension; "
                         "writable here: %s" % (function, path, ", ".join(writable_extensions())))
    cv2 = _cv2()
    if cv2 is not None and hasattr(cv2, "haveImageWriter") and not cv2.haveImageWriter("x" + ext.lower()):
        raise OSError("%s: %r is not a writable image extension; writable here: %s"
                      % (function, ext, ", ".join(writable_extensions())))
    parent = os.path.dirname(os.fspath(path)) or "."
    if not os.path.isdir(parent):
        raise FileNotFoundError("%s: directory does not exist: %r (save does not create directories — "
                                "os.makedirs it first)" % (function, parent))


class ImageSaveWarning(UserWarning):
    """A saved picture was rendered with false colour or clipped / 保存時に疑似カラー化またはクリップされた。"""


def _save_tolerance(dtype):
    """Allow a few rounding steps at unit scale / 1 付近の丸め数回分を許容する。"""
    if dtype.kind == "f" and dtype.itemsize in (2, 4):
        return 4.0 * float(np.finfo(dtype).eps)
    return 1e-9


def _save_range_notice(a, tolerance, *, false_colour):
    """Describe affected pixels and the finite input range / 対象画素数と入力の有限値範囲。"""
    lo, hi = float(a.min()), float(a.max())
    if lo >= -tolerance and hi <= 1 + tolerance:
        return None
    finite = np.isfinite(a)
    outside = (a < -tolerance) | (a > 1 + tolerance)
    affected = outside | ~finite
    if a.ndim == 3:
        affected = affected.any(axis=-1)
    count = np.count_nonzero(affected)
    nonfinite = np.count_nonzero(~(finite.all(axis=-1) if a.ndim == 3 else finite))
    if nonfinite and finite.any():
        lo = float(a.min(where=finite, initial=np.inf))
        hi = float(a.max(where=finite, initial=-np.inf))
    value_range = f"finite range [{lo:.12g}, {hi:.12g}]" if finite.any() else "no finite values"
    action = ("the file was saved in false colour (viridis)" if false_colour
              else "the file was saved with values clipped to [0, 1]")
    return (f"{count} pixel{'s' if count != 1 else ''} outside [0, 1] or non-finite "
            f"({nonfinite} with non-finite values, {value_range}). {action.capitalize()}. "
            "Use np.clip(image, 0, 1) first for display and replace NaN explicitly.")


def _warn_image_save(path, message):
    """Emit each save notice, even on repeated saves / 同じ場所からの保存でも毎回通知する。"""
    if message:
        warnings.warn_explicit(f"{path}: {message}", ImageSaveWarning, "<image save>", 1, registry={})


def save(path: str, arr, depth=None, *, _report=None, _caller="save") -> None:
    """Save an image/region/color array (or a colourised scalar field) to *path*.

    **Bit depth** (``depth``, 2026-09-20, GenSpark 第 18 報 N75): ``None`` honours the input dtype —
    ``uint16`` is written as 16-bit (PNG / TIFF; it used to be crushed to 8 bits although :func:`load`
    reads 16-bit losslessly), everything else as 8-bit. A ``float`` array in [0, 1] is therefore
    **quantised to 256 levels by default** (max round-trip error 1/510 ≈ 0.002); pass ``depth=16``
    (PNG / TIFF, error 1/131070) or ``depth="float"`` (PFM / TIFF, float32) to
    keep more. Any other extension with 16 / "float" raises ``ValueError`` naming the ones that can.

    The input **dtype is honoured first**: bool -> 0/1 and unsigned integers are
    scaled by their dtype max (uint8 -> /255, uint16 -> /65535, via
    :func:`to_float01`), so a uint8 grey image saves as that grey image and a
    uint8 RGB image saves as that RGB image — they are *not* colourised or
    saturated to white (a 2026-09-03 fix; before, every array was taken as raw
    float values). Signed-integer and float arrays are taken as raw values.

    At integer output depths, grey values outside [0, 1] or non-finite values
    trigger viridis false colour. RGB(A) output clips to [0, 1]. Each such save
    reports the affected pixel count and finite range. For display, use
    ``np.clip(image, 0, 1)`` first and replace NaN explicitly. The rounding
    margin is four machine epsilons at 1 for float16/float32 to allow rounding in
    preceding filters. For float64 the margin is 1e-9.
    A float output stores float32 samples, including out-of-range values,
    NaN and infinity, at the original channel count. PFM defaults to float.

    ``(H, W, 3)`` saves as RGB, ``(H, W, 4)`` as RGBA with the
    alpha channel kept (R/G/B/A land in the file's R/G/B/A — the cv2 path used to
    reverse *all four* channels and write R into alpha), ``(H, W, 1)`` as
    grayscale. Any other channel count raises ``ValueError``.

    Non-ASCII paths (a Japanese file name on Windows) work: the image is encoded
    in memory (``cv2.imencode``) and the bytes are written by numpy, so the
    ``cv2.imwrite`` code-page limitation never applies. An unwritable extension raises ``OSError``
    naming the writable ones, a missing parent directory raises ``FileNotFoundError`` (directories are
    never created silently), and ``.ppm`` (a colour format) replicates a grey image to three channels
    instead of failing inside OpenCV.

    整数深度では範囲外・非有限の濃淡画像は疑似カラー、RGB(A) はクリップし、画素数と有限値範囲を毎回通知する。
    表示用は先に ``np.clip(image, 0, 1)`` で範囲を揃え、NaN を置き換える。
    float16 / float32 は 1 付近の丸め誤差 4 eps、float64 は 1e-9 まで許容する。
    float 出力は範囲外の値や NaN・inf を含む標本を float32 で保存する。
    """
    import os
    from argcheck import argument_repr, check_path, check_path_order, describe_argument

    check_path_order(_caller, path, arr, "image")
    if isinstance(arr, (str, bytes, os.PathLike)):
        raise TypeError(f"{_caller}: expected a numeric image array, got {describe_argument(arr)}")
    path = check_path(path, _caller)
    ext = os.path.splitext(path)[1].lower()
    _check_write_target(path, ext, _caller)
    try:
        a0 = np.asarray(arr)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{_caller}: expected a rectangular numeric image array, got {describe_argument(arr)}") from exc
    if depth is None:
        # ★2026-09-20(GenSpark 第 34 報 N120): PFM は float 専用の形式なのに、既定の 8 bit 経路が 0..255 の
        # 値を float32 として書き、読むと 0..1 に clip されて別画像になっていた(往復 max|Δ| 0.98)。
        # PFM の既定は float(無損失)。
        depth = "float" if ext == ".pfm" else (16 if a0.dtype == np.uint16 else 8)
    if isinstance(depth, (np.ndarray, list, tuple, dict)) or depth not in (8, 16, "float"):
        raise ValueError(f"{_caller}: depth must be 8, 16 or 'float', got {argument_repr(depth)}")
    if depth == 16 and ext not in _EXT_16BIT:
        raise ValueError(f"{_caller}: 16-bit output needs {' / '.join(_EXT_16BIT)}, got {ext!r}")
    if depth == "float" and ext not in _EXT_FLOAT:
        raise ValueError(f"{_caller}: float output needs {' / '.join(_EXT_FLOAT)}, got {ext!r}")
    if _caller == "write_image" and np.issubdtype(a0.dtype, np.integer) and a0.dtype not in (np.uint8, np.uint16):
        a0 = np.clip(a0, 0, 255).astype(np.uint8)
    try:
        if a0.dtype == bool or a0.dtype.kind == "u":
            a = to_float01(a0)
        else:
            a = np.asarray(a0, np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{_caller}: expected a numeric image array, got {describe_argument(a0)}") from exc
    if a.ndim == 3 and a.shape[-1] == 1:
        a = a[:, :, 0]
    if not a.size or a.ndim not in (2, 3) or (a.ndim == 3 and a.shape[-1] not in (3, 4)):
        raise ValueError(f"{_caller} expects (H, W), (H, W, 1), (H, W, 3) or (H, W, 4), got shape {a.shape!r}")
    notice = None
    raw_float = False
    if depth == "float":
        # OpenCV versions may use LogLuv for RGB TIFF. Preserve exceptional samples
        # with the raw TIFF writer while retaining the established in-range encoding.
        # 範囲外・非有限の RGB TIFF は LogLuv を避けて標本を保持する。
        raw_float = (ext in (".tif", ".tiff") and a.ndim == 3
                     and not (a.min() >= 0 and a.max() <= 1))
    else:
        notice = _save_range_notice(a, _save_tolerance(a0.dtype), false_colour=a.ndim == 2)
        if notice and a.ndim == 2:
            a = apply_cmap(a)
    if depth == 16:
        with np.errstate(invalid="ignore"):
            u8 = np.round(np.clip(a, 0.0, 1.0) * 65535.0).astype(np.uint16)
    elif depth == "float":
        u8 = np.asarray(a, np.float32)
    else:
        with np.errstate(invalid="ignore"):
            u8 = to_uint8(a)
    if ext == ".ppm" and u8.ndim == 2:
        u8 = np.stack([u8] * 3, axis=-1)            # ppm は色の形式: 灰は 3 ch に複製
    if ext in (".pgm", ".pbm") and u8.ndim == 3:
        raise ValueError(f"{_caller}: {ext!r} is a grey format; pass a 2-D image or use .ppm / .png")
    _write_pixels(path, u8, ext, raw_float=raw_float)
    if notice:
        if _report is None:
            _warn_image_save(path, notice)
        else:
            _report(notice)


def _write_pixels(path, pixels, ext, *, raw_float=False):
    """Write encoded pixels through a Python file / 符号化した画素を Python のファイルへ保存。"""
    from io import BytesIO
    import os

    if ext in (".tif", ".tiff") and _cv2() is None and pixels.ndim == 3 and pixels.dtype != np.uint8:
        try:
            import tifffile
        except ImportError as exc:
            raise RuntimeError('save: this TIFF needs OpenCV or tifffile: pip install "fullseye[opencv]"') from exc
        with open(path, "wb") as stream:
            tifffile.imwrite(stream, pixels, photometric="rgb")
        return
    data = _encode_pixels(pixels, ext, raw_float=raw_float)
    with open(os.fspath(path), "wb") as stream:
        stream.write(data.getbuffer() if isinstance(data, BytesIO) else data)


def _encode_deep_colour(pixels, ext):
    """PNG of 16-bit RGB(A) or PFM of float32 RGB, which Pillow cannot write / Pillow に無い 16 bit カラー PNG と PFM。"""
    import struct
    import zlib

    height, width, channels = pixels.shape
    if ext == ".png" and pixels.dtype == np.uint16:
        rows = np.zeros((height, 1 + 2 * width * channels), np.uint8)       # the first byte of a row: no filter
        rows[:, 1:] = np.ascontiguousarray(pixels.astype(">u2")).view(np.uint8).reshape(height, -1)
        chunks = ((b"IHDR", struct.pack(">IIBBBBB", width, height, 16, 2 if channels == 3 else 6, 0, 0, 0)),
                  (b"IDAT", zlib.compress(rows.tobytes(), 6)), (b"IEND", b""))
        return b"\x89PNG\r\n\x1a\n" + b"".join(
            struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body)) for name, body in chunks)
    if ext == ".pfm" and channels == 3:
        return b"PF\n%d %d\n-1\n" % (width, height) + pixels[::-1].astype("<f4").tobytes()
    if ext == ".pfm":
        raise OSError("could not encode %s (%s): the format has no alpha channel; pass RGB" % (ext, pixels.dtype))
    raise RuntimeError('save: 16-bit or float colour needs OpenCV for %s: pip install "fullseye[opencv]"' % ext)


def _encode_pixels(pixels, ext, *, raw_float=False):
    """Encode already-typed RGB(A) or grey pixels / 型付きの画素をメモリ内で符号化する。"""
    cv2 = _cv2()
    if cv2 is not None:
        if pixels.ndim == 3:
            order = [2, 1, 0, 3] if pixels.shape[-1] == 4 else [2, 1, 0]
            pixels = pixels[..., order]
        try:
            params = [cv2.IMWRITE_TIFF_COMPRESSION, 1] if raw_float else []
            ok, buf = cv2.imencode(ext, np.ascontiguousarray(pixels), params)
        except cv2.error as exc:
            raise OSError("could not encode %s (%s): %s"
                          % (ext, pixels.dtype, str(exc).strip().splitlines()[-1][:160])) from exc
        if not ok:
            raise OSError("could not encode %s (%s)" % (ext, pixels.dtype))
        return memoryview(buf)

    if pixels.ndim == 3 and pixels.dtype != np.uint8:
        return _encode_deep_colour(pixels, ext)
    from io import BytesIO
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("save needs OpenCV or Pillow") from exc
    stream = BytesIO()
    Image.init()
    image_format = Image.registered_extensions().get(ext)
    if image_format is None:
        raise OSError("cannot encode image format %s with Pillow" % ext)
    Image.fromarray(pixels).save(stream, format=image_format)
    return stream


def _read_pixels(path, *, camera=False):
    """Read native pixel values from a Python file / Python で開き画素値をそのまま読む。"""
    from io import BytesIO

    with open(path, "rb") as stream:
        data = stream.read()
    if data[:2] in (b"II", b"MM"):
        import raster
        planar = raster._deep_planar_tiff(data, str(path), normalize=False)
        if planar is not None:
            return planar[..., :3] if camera else planar
    cv2 = _cv2()
    if cv2 is not None:
        image = _decode_cv(data, cv2.IMREAD_UNCHANGED, cv2)
        if image is not None:
            if image.ndim == 3 and image.shape[-1] in (3, 4):
                order = [2, 1, 0, 3] if image.shape[-1] == 4 and not camera else [2, 1, 0]
                return np.ascontiguousarray(image[..., order])
            return image
        return None
    samples = None if data[:2] in (b"II", b"MM") else _float_pixels(data, str(path))
    if samples is None:
        from PIL import Image
        try:
            with Image.open(BytesIO(data)) as image:
                return np.asarray(image)
        except OSError:
            samples = _float_pixels(data, str(path))
            if samples is None:
                raise
    return samples[..., :3] if camera and samples.ndim == 3 else samples


def _save_cli(path, value, depth, *, report=_warn_image_save):
    """Save the CLI result and report clipping / CLI の結果を保存しクリップを通知する。"""
    import os
    from defs_io import atomic_write

    ext = os.path.splitext(os.fspath(path))[1].lower()
    v = np.asarray(value)
    if ext == ".npy":
        if depth is not None:
            raise ValueError(".npy already preserves the exact array; omit --output-depth")
        atomic_write(path, lambda target: np.save(target, v, allow_pickle=False), suffix=ext)
        return
    if v.ndim == 3 and v.shape[-1] == 1:
        v = v[..., 0]
    if not v.size or v.ndim not in (2, 3) or (v.ndim == 3 and v.shape[-1] not in (3, 4)):
        raise ValueError("output must be a grey, RGB or RGBA image; use .npy for other shapes")
    _check_write_target(path, ext)
    notice = None
    if depth == "float":
        if ext not in (".tif", ".tiff"):
            raise ValueError("--output-depth float needs .tif or .tiff; use .npy for exact values")
        with np.errstate(over="ignore"):
            out = v.astype(np.float32)
        if np.any(np.isfinite(v) & ~np.isfinite(out)):
            raise ValueError("values overflow float32 TIFF; use .npy for exact values")
    elif depth == "16":
        if ext not in _EXT_16BIT:
            raise ValueError("--output-depth 16 needs PNG or TIFF")
        if v.dtype == np.uint16:
            out = v
        else:
            if not np.all(np.isfinite(v) & (v >= 0) & (v <= 1)):
                raise ValueError("--output-depth 16 needs values in [0, 1]; use float TIFF or .npy")
            out = np.rint(v * 65535.0).astype(np.uint16)
    else:
        notice = _save_range_notice(v, _save_tolerance(v.dtype), false_colour=False)
        if v.ndim != 3 or v.shape[-1] != 3 or _cv2() is None:
            v = v.astype(np.float64, copy=False)
        with np.errstate(invalid="ignore", over="ignore"):
            scaled = v * 255
            # With a clean float64 range even the tolerated rounding margin truncates to a valid code.
            # 許容誤差内の float64 では切り捨て後の画素値が有効範囲に収まる。
            if notice is not None or v.dtype != np.float64:
                np.clip(scaled, 0, 255, out=scaled)
            out = scaled.astype(np.uint8)
    atomic_write(path, lambda target: _write_pixels(target, out, ext, raw_float=depth == "float"),
                 suffix=ext, durable=False, follow_symlinks=False)
    if notice:
        report(path, notice + " For measurements, use --output-depth float with TIFF or .npy for exact values.")


_JPEG_MAGIC = b"\xff\xd8\xff"
#: 切れた JPEG の EOI を探す末尾 byte 数。Tail size used for the JPEG EOI fallback check.
_JPEG_TAIL_BYTES = 4096


def _as_gray_or_color(f, color: bool):
    """Coerce an already-normalised [0, 1] float array to the load() shape:
    grayscale (H, W) by default, RGB (H, W, 3) when *color*."""
    a = np.asarray(f, np.float64)
    if color:
        if a.ndim == 2:
            return np.repeat(a[:, :, None], 3, axis=2)
        if a.shape[-1] >= 3:
            return a[..., :3]
        return np.repeat(a[..., :1], 3, axis=2)
    if a.ndim == 2:
        return a
    if a.shape[-1] >= 3:
        return a[..., :3] @ np.array([0.299, 0.587, 0.114])
    return a[..., 0]


def _to01_by_depth(im):
    """Normalise a decoded raster to float64 [0, 1] by its *true* max level
    (uint8 -> /255, uint16 -> /65535), so a 16-bit read keeps its 65536 levels.
    Float samples are assumed already normalised and merely clipped — the same
    rule :func:`raster.to01` applies, so both read paths agree."""
    a = np.asarray(im)
    if a.dtype.kind == "u":
        return np.divide(a, float(np.iinfo(a.dtype).max), dtype=np.float64)    # one new array, not two
    if a.dtype.kind == "i":
        # signed: full dtype range -> [0, 1], the rule of to_float01 (/iinfo.max gave [-1, 1])
        info = np.iinfo(a.dtype)
        lo, hi = float(info.min), float(info.max)
        return np.subtract(a, lo, dtype=np.float64) / (hi - lo)
    return np.clip(a.astype(np.float64), 0.0, 1.0)


def _note_raster_scale(a, report, bits=None):
    """Explain file normalization before the dtype is lost / ファイル読み込み時の整数尺度を伝える。"""
    if report is None or a.dtype.kind != "u" or a.dtype.itemsize < 2 or not a.size:
        return
    divisor = (2 ** bits - 1) if isinstance(bits, int) else int(np.iinfo(a.dtype).max)
    hi = int(a.max())
    from backend_safe import _possible_sensor_ceiling

    if hi > divisor / 8 or not _possible_sensor_ceiling(a, hi):
        return
    report(a.dtype.name, {
        "en": f"The largest value is {hi} in this {a.dtype.name} picture. Fullseye divides by {divisor}. "
              f"If {hi} is the sensor's full scale, use raw, _ = fullseye.read_raster(path) "
              f"and raw.astype(np.float64) / {hi}.0.",
        "ja": f"この {a.dtype.name} 画像の最大値は {hi} です。Fullseye は {divisor} で割ります。"
              f"センサーのフルスケールが {hi} なら raw, _ = fullseye.read_raster(path) で読み、"
              f"raw.astype(np.float64) / {hi}.0 で正規化してください。",
    })


def _remember_sample_format(info, dtype):
    if info is not None:
        from operator_options import sample_format

        info.update(sample_format(dtype, normalized=True))


def _pil_read01(source, color: bool, scale_notice=None, sample_info=None):
    """Open *source* (a path or a binary file) with Pillow, honour the EXIF orientation, return float64 [0, 1]."""
    from PIL import Image, ImageOps
    with Image.open(source) as im:
        tags = getattr(im, "tag_v2", None) or {}
        bits, kind = (int((*np.ravel(tags.get(tag, default)), 0)[0]) for tag, default in ((258, 0), (339, 1)))
        return _pil_to01(ImageOps.exif_transpose(im), color,
                         {(32, 1): np.uint32, (16, 2): np.int16}.get((bits, kind)), scale_notice, sample_info)


def _pil_to01(im, color: bool, stored=None, scale_notice=None, sample_info=None):
    """A picture opened by Pillow as float64 [0, 1], with the rules of the OpenCV path.

    ``convert("L")`` and ``convert("RGB")`` clip samples above 255, so without OpenCV a 16-bit picture was read as solid white.
    OpenCV が無い環境で 16 bit の絵が真っ白に読まれていた。標本の深さを保って最大値で割る。
    *stored* is the type of the samples in the file where Pillow's signed 32-bit mode ``"I"`` hides it (TIFF).
    """
    if im.mode == "I" or im.mode == "F" or im.mode.startswith("I;16"):
        a = np.asarray(im)
        if im.mode == "I" and stored is not None:
            a = a.astype(np.int32).view(np.uint32) if stored is np.uint32 else a.astype(stored)
        elif a.dtype.kind == "i" and a.size and a.min() >= 0 and a.max() <= 65535:
            a = a.astype(np.uint16)                 # 16-bit samples in a 32-bit box (mode "I" of older Pillow)
        _note_raster_scale(a, scale_notice)
        _remember_sample_format(sample_info, a.dtype)
        grey = _to01_by_depth(a)
        return np.repeat(grey[:, :, None], 3, axis=2) if color else grey
    _remember_sample_format(sample_info, np.uint8)
    if sample_info is not None and not color and im.mode not in ("L", "1"):
        sample_info["grey_method"] = "bt601_pillow"
    return np.asarray(im.convert("RGB") if color else im.convert("L"), np.float64) / 255.0


def _float_pixels(data, source):
    """Samples (RGB order) of a PFM or a float TIFF in more than one channel, which Pillow cannot open; None for another file."""
    import io

    import raster
    if data[:2] in (b"PF", b"Pf"):
        samples, scale = raster._parse_pfm(data, source)
        return samples if scale == 1.0 else samples / np.float32(scale)              # as OpenCV reads it
    if data[:2] in (b"II", b"MM") and raster._tiff_first_page(data).get(339) == 3:
        return raster._read_tiff(io.BytesIO(data))[0]
    return None


def _load_bytes(data: bytes, color: bool = False, source: str = "<confirmed input>", *,
                _legacy_float=False, _scale_notice=None, _exact_float=False, _sample_info=None):
    """同じ byte 列を再度ファイルへ触れず画像へ復号する。Decode in-memory image bytes.

    This is the consent path used by Studio: the caller hashes and passes the
    very same immutable bytes, closing the hash-then-reopen TOCTOU window. Common
    PNG/JPEG/BMP/TIFF data is decoded by OpenCV, with Pillow as the fallback.
    """
    import io

    if not isinstance(data, bytes):
        raise TypeError("_load_bytes: data must be bytes, got %r" % (type(data).__name__,))
    if data.startswith(_JPEG_MAGIC):
        try:
            from PIL import Image
        except Exception:  # pragma: no cover - Pillow absent
            if b"\xff\xd9" not in data[-_JPEG_TAIL_BYTES:]:
                raise ValueError("cannot decode image: %s (truncated JPEG: no EOI marker)" % source)
        else:
            try:
                with Image.open(io.BytesIO(data)) as check:
                    check.draft(None, (max(1, check.width // 8), max(1, check.height // 8)))
                    check.load()
            except OSError as exc:
                raise ValueError("cannot decode image: %s (truncated or corrupt JPEG: %s)"
                                 % (source, exc)) from exc
    float_tiff = False
    if data[:2] in (b"II", b"MM"):
        import raster
        float_tiff = _exact_float and raster._tiff_first_page(data).get(339) == 3
        planar = raster._deep_planar_tiff(data, source, report=(
            None if _scale_notice is None else lambda a, bits: _note_raster_scale(a, _scale_notice, bits)),
            normalize=not float_tiff, sample_info=_sample_info)
        if planar is not None:
            if _sample_info is not None and not color:
                _sample_info["grey_method"] = "bt601"
            return _as_gray_or_color(planar, color)
    cv2 = _cv2()
    if cv2 is not None:
        flag = (cv2.IMREAD_COLOR if color else cv2.IMREAD_GRAYSCALE) | cv2.IMREAD_ANYDEPTH
        im = _decode_cv(data, flag, cv2)
        if im is not None and (not float_tiff or im.dtype.kind == "f"):
            # The PFM decoder takes no notice of the flag: a grey file stays grey and a colour file stays BGR.
            ignored = im.ndim == 2 if color else im.ndim == 3
            if im.ndim == 3:
                im = im[:, :, ::-1]
            if _sample_info is not None:
                _remember_sample_format(_sample_info, im.dtype)
                if not color:
                    _sample_info["grey_method"] = "decoder_luma" if data.startswith(_JPEG_MAGIC) else (
                        "bt601" if ignored else "bt601_opencv")
            if (_legacy_float or float_tiff) and im.dtype.kind == "f":
                out = im.astype(np.float64)
            else:
                _note_raster_scale(im, _scale_notice)
                out = _to01_by_depth(im)
            return _as_gray_or_color(out, color) if ignored else out
    if float_tiff:
        # Pillow can expose float TIFF as 8-bit RGB. Read the stored samples first.
        # Pillow が 8 bit に変換する RGB float TIFF は格納された標本を直接読む。
        samples, _ = raster._read_tiff(io.BytesIO(data))
        return _as_gray_or_color(samples.astype(np.float64), color)
    try:
        if data[:2] not in (b"PF", b"Pf"):
            return _pil_read01(io.BytesIO(data), color, _scale_notice, _sample_info)
    except Exception as exc:
        failed = exc
    else:
        failed = None
    try:
        samples = _float_pixels(data, source)
        if samples is None:
            raise failed
        _remember_sample_format(_sample_info, samples.dtype)
        if _sample_info is not None and not color and samples.ndim == 3:
            _sample_info["grey_method"] = "bt601"
        return _as_gray_or_color(samples.astype(np.float64) if _legacy_float else _to01_by_depth(samples), color)
    except Exception as exc:
        raise ValueError("cannot decode image bytes: %s (%s)" % (source, exc)) from exc


def _decode_cv(data, flags, cv2):
    """Decode an already-opened byte buffer / 読み込んだバイト列を復号する。"""
    return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), flags) if data else None


def _load_via_fallback(path: str, color: bool, scale_notice=None, sample_info=None):
    """Decode a file OpenCV could *see* but not decode (a 16-bit / float TIFF, a
    PFM, ...) via the bit-depth-preserving `raster` reader, then Pillow. Returns
    float64 [0, 1]. Raises a clear ValueError if no backend can decode it."""
    f = None
    try:
        import raster
        arr, meta = raster.read_raster(path, keep_dtype=True)
        _note_raster_scale(arr, scale_notice)
        f = raster.to01(arr, meta)
        _remember_sample_format(sample_info, arr.dtype)
    except PermissionError as exc:
        raise PermissionError("load: permission denied for %r; check file permissions and "
                              "run `fullseye doctor`" % path) from exc
    except (FileNotFoundError, IsADirectoryError):
        raise
    except Exception:
        f = None
    if f is None:
        try:
            from PIL import Image, ImageOps
            return _pil_read01(path, color, scale_notice, sample_info)   # honour EXIF orientation / EXIF の向きを適用
        except FileNotFoundError:
            raise
        except Exception:
            f = None
    if f is None:
        raise ValueError("load: cannot decode image %s: unsupported or corrupt image format "
                         "(tried OpenCV, raster and Pillow); supported formats include PNG, "
                         "JPEG, BMP and TIFF. Check the file and run `fullseye doctor`." % path)
    return _as_gray_or_color(f, color)


def _file_is_color(path: str) -> bool:
    """``True`` for a colour image file, ``False`` for a grey one; ``ValueError`` for one with alpha.

    :func:`load` returns what it was asked for: grey is repeated to RGB, colour averaged to grey, and **alpha
    dropped without a word**. ``channel_mode="split"`` has to know before it reads the file.
    """
    try:
        from PIL import Image
        with Image.open(path) as im:
            bands = {"P": ("R", "G", "B"), "PA": ("R", "G", "B", "A")}.get(im.mode, im.getbands())
            alpha = "A" in bands or "a" in bands or "transparency" in im.info
            channels = len(bands)
    except PermissionError as exc:
        raise PermissionError("load: permission denied for %r; check file permissions and "
                              "run `fullseye doctor`" % path) from exc
    except (FileNotFoundError, IsADirectoryError):
        raise
    except Exception:  # noqa: BLE001 - no Pillow, or not one of its formats: ask OpenCV
        from pathlib import Path
        cv2 = _cv2()
        data = Path(path).read_bytes()
        im = _float_pixels(data, str(path)) if cv2 is None else _decode_cv(data, cv2.IMREAD_UNCHANGED, cv2)
        if im is None:
            raise ValueError("cannot tell whether %s is in colour; read it in Python and pass the array" % path) from None
        channels = 1 if im.ndim == 2 else im.shape[2]
        alpha = channels in (2, 4)
    if alpha:
        raise ValueError("%s has an alpha (transparency) channel, and the file reader would drop it. Save it without alpha, "
                         "or pass the (H, W, 4) array to fullseye.apply(..., channel_mode='split')" % path)
    return channels >= 3


def load(path: str, color: bool = False, *, method=None, weights=None, _sample_info=None, _legacy_float=False, _scale_notice=None, _caller="load",
         _exact_float=False):
    """Load *path* as float64 [0, 1] (grayscale by default).

    8-bit PNG/JPG go through OpenCV (or Pillow) divided by 255 — the contract the
    whole operator suite depends on, unchanged. A 16-bit raster OpenCV *can*
    decode keeps its depth (``IMREAD_ANYDEPTH``) and is divided by its own max
    level (65535), not crushed to 8 bits first. When OpenCV cannot decode a file
    it can nevertheless *see* (a float TIFF, a PFM, ...), the read falls back to
    the bit-depth-preserving :mod:`raster` reader (then Pillow) instead of
    reporting the failure as a missing file. A file that genuinely does not exist
    raises ``FileNotFoundError``; a file that exists but no backend can decode
    raises a clear ``ValueError`` — and so does a **truncated JPEG** (libjpeg
    would otherwise hand back a partial image padded with grey).

    The bytes are read by Python and decoded with ``cv2.imdecode`` (not
    ``cv2.imread``), so non-ASCII paths work on Windows too. EXIF orientation is
    honoured on every path (``imdecode`` applies it like ``imread``; the Pillow
    branches use ``ImageOps.exif_transpose``).

    8-bit RGB PNG の既定の灰色化は OpenCV で切り捨て、Pillow で丸める。
    For 8-bit RGB PNG, the default OpenCV conversion truncates, and Pillow
    rounds to the nearest level. They can differ by one level (1/255).
    YCbCr の JPEG は Y の直接復号と RGB 経由で差が出る（飽和色の合成画像で 42 階調）。
    For YCbCr JPEG, direct Y decoding with OpenCV and RGB-to-grey after chroma
    reconstruction and RGB clipping with Pillow differed by 25 levels on RGB
    noise and 42 on a synthetic saturated palette.
    An explicit ``method`` or ``weights`` uses :func:`ensure_gray` on the decoded
    RGB data in floating point. Choose ``bt601`` (.299, .587, .114), ``bt709``
    (.2126, .7152, .0722), ``mean`` (1/3 each) or supply custom RGB weights.
    """
    import os
    from argcheck import check_path

    path = check_path(path, _caller)
    if method is not None or weights is not None:
        if color:
            raise ValueError("load: grey method and weights require a grayscale result")
        w = _grey_weights(method, weights)
        result = ensure_gray(load(path, color=True, _sample_info=_sample_info, _caller=_caller), weights=w)
        if _sample_info is not None:
            _sample_info["grey_method"] = method or ("custom" if weights is not None else "bt601")
            _sample_info["grey_weights"] = list(w)
        return result
    if os.path.isdir(path):
        raise IsADirectoryError(f"{_caller}: {path!r} is a directory, not an image file")
    if not os.path.exists(path):
        raise FileNotFoundError(f"{_caller}: no such image file: {path!r}; check the path and current directory, "
                                "then run `fullseye doctor`")
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except PermissionError as exc:
        raise PermissionError(f"{_caller}: permission denied for {path!r}; check file permissions and run `fullseye doctor`") from exc
    options = {"_scale_notice": _scale_notice} if _scale_notice is not None else {}
    if _exact_float:
        options["_exact_float"] = True
    try:
        return _load_bytes(data, color, path, _legacy_float=_legacy_float, _sample_info=_sample_info, **options)
    except ValueError:
        if (_exact_float and data[:2] in (b"II", b"MM")) or data.startswith(_JPEG_MAGIC) or _cv2() is None:
            raise
        return _load_via_fallback(path, color, _scale_notice, _sample_info)


def save_ply(path: str, points, colors=None) -> None:
    """Write an ASCII PLY point cloud. *points* (N,3); *colors* optional (N,3) in [0,1].

    Coordinates are ``double`` properties written with 17 significant digits, so a float64
    point cloud reads back bit-exact (the same as :func:`mesh.write_points`).
    """
    # ★2026-11-05 redteam I23: coordinates were "%g" (6 significant digits) under
    # "property float": a UTM easting 352145.12 came back 352145 (errors of metres).
    from argcheck import check_path_order

    check_path_order("save_ply", path, points, "points", error=ValueError)
    P = np.asarray(points, np.float64)
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError("points must be (N, 3)")
    if not np.isfinite(P).all():
        raise ValueError("points must contain only finite values")
    n = len(P)
    lines = ["ply", "format ascii 1.0", "element vertex %d" % n,
             "property double x", "property double y", "property double z"]
    C = None
    if colors is not None:
        # PLY colour channels are integers.  Round to nearest instead of truncating:
        # 0.5 is the midpoint and must become 128, not 127.
        colors = np.asarray(colors, np.float64)
        if colors.shape != P.shape:
            raise ValueError("colors must have shape (N, 3) matching points")
        if not np.isfinite(colors).all() or np.any(colors < 0.0) or np.any(colors > 1.0):
            raise ValueError("colors must contain finite values in [0, 1]")
        C = np.rint(colors * 255).astype(int)
        lines += ["property uchar red", "property uchar green", "property uchar blue"]
    lines.append("end_header")
    body = []
    for i in range(n):
        if C is not None:
            body.append("%.17g %.17g %.17g %d %d %d" % (P[i, 0], P[i, 1], P[i, 2],
                                                     C[i, 0], C[i, 1], C[i, 2]))
        else:
            body.append("%.17g %.17g %.17g" % (P[i, 0], P[i, 1], P[i, 2]))
    with open(path, "w", encoding="ascii") as f:
        f.write("\n".join(lines + body) + "\n")
