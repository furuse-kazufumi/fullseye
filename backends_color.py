"""Multichannel (color) sort — HALCON color operators as a first-class sort.

Introduces `color` (H x W x 3 float64, RGB in [0,1]) into the typed pipeline so
the registry can host genuine HALCON color operators. The evolution reaches the
color sort through the bridge op `cfa_to_rgb` (image -> color, a real Bayer
demosaic); color -> image ops (rgb1_to_gray, access_channel, edges_color) bring
the sort back to gray. Grayscale tasks are unaffected: sorts are threaded, so a
gray-only op never receives a color array, and a color-ending pipeline is coerced
to a constant by `apply_genome` (poor fitness, no crash).

HALCON's Python binding types color ops with three separate R/G/B HObjects; the
multichannel-sort representation (one H x W x 3 array) is the faithful analog of
the same operation. Every op is a real cv2/numpy/skimage implementation; the
color functional gate (`verify()`) counts only those that run and return the
declared data kind. Fake names are dropped fail-closed.

The typed color boundary also accepts grayscale `(H, W, 1)` and RGBA
`(H, W, 4)` arrays.  A one-channel input is read as R=G=B and the fourth
channel of RGBA is ignored by the historical backend coercion.  Ambiguous
three-dimensional shapes are diagnosed by the API boundary; `_to_color` keeps
this compatibility coercion for callers that intentionally use the default
fallback policy.

    py -3.11 backends_color.py         # self-report: ops, coverage, verify
"""
from __future__ import annotations

import json
import os

import numpy as np
from lazy_scipy import ndimage
import tilestat as _tilestat
from backend_safe import opencv_fallback_raster
from lazy_optional import lazy_module, module_available

# OpenCV is optional for this backend. / この backend の OpenCV は任意依存。
OPTIONAL_DEPENDENCIES = ("cv2",)

_HAS_CV = module_available("cv2")
cv2 = lazy_module("cv2") if _HAS_CV else None

HERE = os.path.dirname(os.path.abspath(__file__))
COLOR = "color"


def _to_color(v):
    """Coerce a compatible grayscale/RGB/RGBA value to H x W x 3 float64.

    The API boundary documents which channel layouts are accepted.  This
    helper preserves the historical fallback: `(H, W, 1)` is replicated and
    the fourth RGBA channel is ignored; other channel counts are trimmed or
    replicated only when the caller has chosen the non-strict fallback path.
    """
    v = np.asarray(v, np.float64)
    if v.ndim == 2:
        v = np.stack([v, v, v], -1)
    elif v.ndim == 3 and v.shape[-1] != 3:
        v = v[..., :3] if v.shape[-1] > 3 else np.repeat(v[..., :1], 3, -1)
    return np.clip(v, 0, 1)


def _gray(v):
    return np.clip(np.asarray(v, np.float64), 0, 1)


def _rgb_u8(v):
    """Quantise RGB exactly like the historical OpenCV path / 従来経路と同じ 8 bit 化。"""
    return (_to_color(v) * 255).astype(np.uint8)


_HSV_SHIFT = 12
_HSV_SDIV = np.zeros(256, dtype=np.int64)
_HSV_HDIV = np.zeros(256, dtype=np.int64)
_HSV_DENOM = np.arange(1, 256, dtype=np.float64)
_HSV_SDIV[1:] = np.rint((255 << _HSV_SHIFT) / _HSV_DENOM).astype(np.int64)
_HSV_HDIV[1:] = np.rint((180 << _HSV_SHIFT) / (6.0 * _HSV_DENOM)).astype(np.int64)


def _rgb_to_hsv_u8_numpy(rgb_u8):
    """OpenCV-compatible 8-bit RGB -> HSV using only NumPy / NumPy だけの HSV 変換。"""
    c = np.asarray(rgb_u8, dtype=np.uint8)
    r, g, b = (c[..., k].astype(np.int64) for k in range(3))
    value = np.maximum(np.maximum(r, g), b)
    minimum = np.minimum(np.minimum(r, g), b)
    diff = value - minimum
    sat = ((diff * _HSV_SDIV[value] + (1 << (_HSV_SHIFT - 1))) >> _HSV_SHIFT)
    hue_base = np.where(value == r, g - b,
                        np.where(value == g, b - r + 2 * diff, r - g + 4 * diff))
    hue = ((hue_base * _HSV_HDIV[diff] + (1 << (_HSV_SHIFT - 1))) >> _HSV_SHIFT)
    hue = np.where(hue < 0, hue + 180, hue)
    hue = np.where(diff == 0, 0, hue)
    return np.stack([hue, sat, value], axis=-1).astype(np.uint8)


def _hsv_u8_to_rgb_numpy(hsv_u8):
    """OpenCV-compatible 8-bit HSV -> RGB using only NumPy / NumPy だけの逆変換。"""
    c = np.asarray(hsv_u8, dtype=np.uint8)
    hue = c[..., 0].astype(np.float32) * np.float32(6.0 / 180.0)
    sat = c[..., 1].astype(np.float32) * np.float32(1.0 / 255.0)
    val = c[..., 2].astype(np.float32) * np.float32(1.0 / 255.0)
    sector = np.trunc(hue).astype(np.int32)
    frac = hue - sector.astype(np.float32)
    sector %= 6
    one = np.float32(1.0)
    table = np.stack([val, val * (one - sat), val * (one - sat * frac),
                      val * (one - sat * (one - frac))], axis=-1)
    # OpenCV's RGB order is the reverse of its internal BGR sector table. / RGB 順へ戻す。
    rgb_indices = np.array([[0, 3, 1], [2, 0, 1], [1, 0, 3],
                            [1, 2, 0], [3, 1, 0], [0, 1, 2]], dtype=np.intp)
    raw = np.take_along_axis(table, rgb_indices[sector], axis=-1) * np.float32(255.0)

    # OpenCV 4.8+ wheels process 4 x 8 float lanes at a time: SIMD lanes use
    # truncation while the remaining pixels use saturate_cast/cvRound.  Preserve
    # that observable 8-bit contract, including a row whose width is not a
    # multiple of 32. / SIMD 本体と行末で異なる丸めまで再現する。
    out = np.rint(raw)
    vector_width = (c.shape[-2] // 32) * 32
    out[..., :vector_width, :] = np.trunc(raw[..., :vector_width, :])
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def _norm(x):
    x = np.asarray(x, np.float64)
    mx = _tilestat.absmax(x)
    return x / mx if mx > 1e-8 else x


def _safe(fn, out_sort=None):
    """Fail-soft wrapper -> the shared, RECORDING guard (backend_safe.guard).

    A failure degrades to a sort-valid fallback exactly as before, but the event
    is now written to the fallback ledger and strict mode re-raises, so a
    permanently broken op can no longer masquerade as a working identity.
    """
    from backend_safe import guard
    return guard(fn, out_sort)


# --------------------------------------------------------------------------- #
# color operator implementations                                              #
# --------------------------------------------------------------------------- #
def _cfa_to_rgb(v, a, b):                         # image -> color : Bayer demosaic (the bridge)
    """Bayer 生画像を双線形補間で RGB に変換する。 / Bilinearly demosaic a Bayer frame to RGB.

    a で左上から BGGR / GBRG / RGGB / GRBG を選ぶ。b は未使用。両経路とも 8 bit に
    量子化し、外周は直近の内側画素を複製する。高さか幅が 3 未満なら黒を返す。
    OpenCV が無い場合は Fullseye の双線形補間を使う。位相が違うと色が入れ替わり、
    正しい位相でも強い色の境界では色にじみが出る。

    a selects BGGR / GBRG / RGGB / GRBG in order. b is unused. Both paths
    quantise to 8 bits and copy the nearest interior pixel to the border.
    Frames shorter or narrower than three pixels return black. Fullseye's
    bilinear implementation runs without OpenCV. A wrong Bayer phase changes
    the colours, and abrupt colour edges can bleed even with the correct phase.

    線形 RGB 面の Bayer 標本からは、4 位相すべてで両経路が 8 bit の真値を厳密に復元した。
    Both paths reconstructed the exact 8-bit affine RGB reference for all four Bayer phases.
    """
    phase = min(3, int(a * 4))
    if not _HAS_CV:
        from gfx2d import raw_demosaic_bilinear

        raw = opencv_fallback_raster(np.asarray(v, dtype=np.float64), channels=(1,), op="cfa_to_rgb")
        raw = (_gray(raw) * 255).astype(np.uint8)
        h, w = raw.shape
        if min(h, w) < 3:
            return np.zeros((h, w, 3), dtype=np.float64)
        # 2 のべき乗で割ると 8 bit の平均と半整数の丸めが正確。
        # Scale by a power of two to keep the byte averages and half ties exact.
        raw = raw / 256.0
        even = np.pad(raw, ((0, h % 2), (0, w % 2)), mode="reflect")
        rgb = raw_demosaic_bilinear(even, ("BGGR", "GBRG", "RGGB", "GRBG")[phase])
        interior = np.floor(rgb[1:h - 1, 1:w - 1] * 256 + 0.5) / 255.0
        return np.pad(interior, ((1, 1), (1, 1), (0, 0)), mode="edge")
    u = (_gray(v) * 255).astype(np.uint8)
    # OpenCV's Bayer conversion aliases name the colour at the second row/column
    # convention used internally, which makes the superficially matching ``2RGB``
    # constants return BGR for the BGGR/GBRG/RGGB/GRBG mosaics documented above.
    # The Fullseye ``color`` data kind is RGB, so select the constants by measured
    # output channel order (checked against ``raw_demosaic_bilinear``), not by the
    # misleading suffix. / Fullseye の color sort は RGB なので、定数名の末尾で
    # なく実測した出力順に合わせる。
    code = (cv2.COLOR_BayerBG2BGR, cv2.COLOR_BayerGB2BGR,
            cv2.COLOR_BayerRG2BGR, cv2.COLOR_BayerGR2BGR)[phase]
    return cv2.cvtColor(u, code).astype(np.float64) / 255.0


def _trans_from_rgb(v, a, b):                     # color -> color : RGB -> {HSV,Lab,YUV,XYZ}
    """RGB 画像を別の色空間（HSV / Lab / YUV / XYZ）へ変換する。HALCON の
    ``trans_from_rgb``（RGB 色空間から任意の色空間への変換）に相当。

    OpenCV があれば ``cv2.cvtColor`` を使う。無い環境で NumPy 実装を使うのは、
    OpenCV の 8bit 出力と全画素が一致する HSV だけ。Lab / YUV / XYZ は丸めが
    1--2 LSB 異なる近似を返さず、``MissingBackendError`` で
    ``fullseye[opencv]`` を案内して断る。
    Without OpenCV, only the bit-exact HSV conversion uses NumPy; Lab, YUV and
    XYZ raise ``MissingBackendError`` instead of returning a 1--2 LSB approximation.

    a は変換先を 4 通り（HSV, Lab, YUV, XYZ の順）から選ぶ
    （``min(3, int(a * 4))``）。b は未使用。

    **HSV の H は OpenCV の 0〜179（2 度刻み）を 255 で割った値**で、色相環の 1 周が
    0〜180/255（約 0.706）に当たる。0〜1 の色相が要るときは ``H * 255 / 180``
    （青 = 240 度は 0.4706、``colorsys`` では 0.6667）。S と V は 0〜1。
    8bit 量子化を経由するため、
    逆変換（``trans_to_rgb``）と組み合わせても厳密には可逆でない。
    """
    c = _rgb_u8(v)
    which = min(3, int(a * 4))
    if _HAS_CV:
        code = (cv2.COLOR_RGB2HSV, cv2.COLOR_RGB2Lab,
                cv2.COLOR_RGB2YUV, cv2.COLOR_RGB2XYZ)[which]
        out = cv2.cvtColor(c, code)
    else:
        if which != 0:
            from api import MissingBackendError

            space = ("HSV", "Lab", "YUV", "XYZ")[which]
            raise MissingBackendError(
                "trans_from_rgb %s mode: needs the optional dependency 'cv2' (opencv-python) "
                "which is not installed — pip install \"fullseye[opencv]\" / pip install "
                "opencv-python. There is no numpy-only path that gives exactly the same "
                "OpenCV 8-bit result, so this mode refuses rather than return a different "
                "value (fail-closed)." % space)
        out = _rgb_to_hsv_u8_numpy(c)
    return out.astype(np.float64) / 255.0


def _trans_to_rgb(v, a, b):                       # color -> color : HSV -> RGB (inverse transform)
    """色空間から RGB へ戻す逆変換。HALCON の ``trans_to_rgb``（任意の色空間から
    RGB 色空間への変換）に相当するとされるが、**実装は HSV→RGB の 1 方向だけ**
    しか持たない。

    ``trans_from_rgb`` は a で 4 色空間（HSV/Lab/YUV/XYZ）を選べるのに対し、
    この逆変換は常に入力を HSV とみなして ``cv2.COLOR_HSV2RGB`` を掛ける。
    Lab/YUV/XYZ から呼んだ場合は色空間の解釈を誤ったまま変換するため、
    出力は破綻した色になる。H は ``trans_from_rgb`` と同じ尺度（度 / 2 / 255）で渡す。
    ``colorsys`` や skimage の 0〜1 の色相は ``H * 180 / 255`` にしてから渡さないと
    **別の色になる**（青 2/3 をそのまま渡すと赤）。a, b は未使用。OpenCV が無い環境では
    NumPy 実装を使う。OpenCV の答えは CPU と画像の幅によって 8bit の 1 段だけ変わることがあり、
    NumPy 実装との差もその 1 段まで。
    Without OpenCV, NumPy computes the HSV inverse. The answer of OpenCV itself can move by one 8-bit
    level with the processor and the width of the picture; NumPy stays within that level of it.
    """
    c = _rgb_u8(v)
    out = cv2.cvtColor(c, cv2.COLOR_HSV2RGB) if _HAS_CV else _hsv_u8_to_rgb_numpy(c)
    return out.astype(np.float64) / 255.0


_cfa_to_rgb.opencv_fallback = True
_trans_from_rgb.opencv_fallback = True
_trans_to_rgb.opencv_fallback = True


def _linear_trans_color(v, a, b):                 # color -> color : 3x3 channel mixing matrix
    """3x3 の混合行列でチャンネル間を線形変換する（アフィン色変換）。HALCON の
    ``linear_trans_color``（多チャンネル画像の色値のアフィン変換を計算する）
    に相当（本実装はオフセット項なしの純粋な線形変換）。

    対角成分 0.6 + 非対角 0.2 を基本形とし、a で位相 ``theta = pi * a`` を
    振って対角成分の一部を ``cos(theta)``/``sin(theta)`` で回転的に変化させた
    行列を作り、各行を合計 1 に正規化してから ``c @ M.T`` を掛ける。
    a が 0→1 で R/G 寄りの重みづけが周期的に入れ替わる。b は未使用。
    """
    c = _to_color(v)
    th = np.pi * a
    M = np.array([[0.6 + 0.4 * np.cos(th), 0.2, 0.2],
                  [0.2, 0.6 + 0.4 * np.sin(th), 0.2],
                  [0.2, 0.2, 0.6]], np.float64)
    M = M / M.sum(1, keepdims=True)
    return np.clip(c @ M.T, 0, 1)


def _principal_comp(v, a, b):                     # color -> color : PCA over the 3 channels
    """3 チャンネルの主成分分析（PCA）を行い、色空間を分散の大きい順に並べ替える。
    HALCON の ``principal_comp``（多チャンネル画像の主成分を計算する）に相当。

    画素を (H*W, 3) の行列とみなして平均を引き、共分散行列の固有値分解
    （``np.linalg.eigh``）で固有ベクトルを求め、固有値の降順に射影する。
    各成分は画像内で min-max により個別に [0,1] へ正規化するため、
    出力の明るさは元画像のスケールと無関係になる（正規化後は毎回フルレンジ）。
    a, b は未使用。
    """
    c = _to_color(v)
    H, W, _ = c.shape
    X = c.reshape(-1, 3)
    Xm = X - X.mean(0)
    # ``np.cov`` has no degrees of freedom for a 1-pixel image.  The typed
    # color contract still permits the smallest valid image, so use its zero
    # population covariance rather than turning a valid input into NaNs.
    cov = np.zeros((3, 3), dtype=np.float64) if X.shape[0] < 2 else np.cov(Xm.T)
    w, vec = np.linalg.eigh(cov)
    order = np.argsort(w)[::-1]
    proj = Xm @ vec[:, order]
    proj = (proj - proj.min(0)) / (np.ptp(proj, axis=0) + 1e-8)
    return proj.reshape(H, W, 3)


def _rgb_to_gray(v, a, b, *, method=None, weights=None):
    """RGB 画像を輝度（グレースケール）に変換する。HALCON の ``rgb1_to_gray`` /
    ``rgb3_to_gray``（RGB 画像をグレースケール画像に変換する）の両方が、
    このひとつの実装に割り当てられている。

    既定の濃淡変換は BT.601: 0.299 R + 0.587 G + 0.114 B。
    ``fullseye.apply(rgb, name, method="bt709")`` は RGB 順に (0.2126, 0.7152, 0.0722)、
    ``method="mean"`` は各 1/3。RGB 係数 ``weights`` を指定するときは非負で合計 1。
    Set ``method="bt709"`` for (0.2126, 0.7152, 0.0722), ``method="mean"`` for
    1/3 each, or pass three nonnegative RGB ``weights`` summing to 1. a and b are unused.
    """
    c = _to_color(v)
    if method is not None or weights is not None:
        from imgio import ensure_gray

        return ensure_gray(c, method=method, weights=weights)
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114


def _access_channel(v, a, b):                     # color -> image : pick one channel
    """多チャンネル画像から 1 チャンネルを取り出す。HALCON の ``access_channel``
    （多チャンネル画像の 1 チャンネルにアクセスする）に相当。

    a でチャンネル番号を 0(R)/1(G)/2(B) の 3 通りから選ぶ
    （``min(2, int(a * 3))``）。b は未使用。
    """
    return _to_color(v)[..., min(2, int(a * 3))]


def _color_gradient_tensor(c):
    """Sobel のチャネル勾配テンソル。 / Sobel channel structure tensor."""
    gxx, gyy, gxy = (np.zeros(c.shape[:2], np.float64) for _ in range(3))
    # RGB 順に加算し、チャネルの勾配画像を一度に一組だけ持つ。
    # Sum in RGB order and keep one channel's gradient fields at a time.
    for channel in np.moveaxis(c, -1, 0):
        gx, gy = ndimage.sobel(channel, 1), ndimage.sobel(channel, 0)
        gxy += gx * gy
        gxx += np.square(gx, out=gx)
        gyy += np.square(gy, out=gy)
    return gxx, gyy, gxy


def _edges_color(v, a, b):                        # color -> image : Di Zenzo color-gradient amplitude
    """カラーエッジの強度を検出する。HALCON の ``edges_color``（Canny/Deriche/Shen
    フィルタでカラーエッジを抽出する）に相当するとされるが、**実装はフィルタ
    選択式ではなく Di Zenzo のマルチチャンネル勾配法に固定**されている。

    各チャンネルに Sobel 勾配 (gx, gy) をかけ、勾配テンソル
    ``[[gxx, gxy], [gxy, gyy]]``（gxx=Σgx², gyy=Σgy², gxy=Σgx·gy）の最大
    固有値を画素ごとに求め、その平方根をエッジ強度として最大値で正規化する。
    a, b は未使用（HALCON 側にあるフィルタ種別・しきい値の選択はできない）。
    """
    gxx, gyy, gxy = _color_gradient_tensor(_to_color(v))
    lam = 0.5 * (gxx + gyy + np.sqrt(np.maximum((gxx - gyy) ** 2 + 4 * gxy * gxy, 0)))
    return _norm(np.sqrt(np.maximum(lam, 0)))


def _edges_color_sub_pix(v, a, b):                # color -> contour
    """カラーエッジ上の連結成分を輪郭（contour）として取り出す。HALCON の
    ``edges_color_sub_pix``（Deriche/Shen/Canny でサブピクセル精度のカラー
    エッジを抽出する）に相当するとされるが、**実装はサブピクセル精度では
    ない**——``_edges_color`` の勾配強度をしきい値二値化し、8 連結の
    ラベリング（``scipy.ndimage.label``）でつないだ画素座標をそのまま
    輪郭点として返す（座標はすべて整数格子上）。3 画素未満の成分は捨てる。

    a はしきい値 ``0.15 + 0.5 * a`` を振る（大きいほど輪郭が減る）。b は
    未使用。戻り値は ``{"shape":..., "cs": [輪郭ごとの (N,2) 座標配列]}``。
    """
    amp = _edges_color(v, a, b)
    lab, n = ndimage.label(amp > (0.15 + 0.5 * a), structure=np.ones((3, 3)))
    cs = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) >= 3:
            cs.append(np.stack([ys, xs], 1).astype(np.float64))
    return {"shape": amp.shape, "cs": cs}


class _ColorEdgeInputError(ValueError):
    """不正な入力は常に拒否。 / Reject malformed input under every error policy."""

    _fullseye_fail_closed = True


def _edges_color_sub_pix_dizenzo(v, a, b):
    """等輝度の色境界も、RGB の勾配テンソルからサブピクセル輪郭として検出する。

    入力は有限な非負のグレー、1 チャネル、RGB、RGBA。α は使わない。
    一様な正のゲインに対して強度以外は不変。全チャネルの勾配がそれぞれ画像全体で一定なら空を返す。
    非線形の滑らかな勾配は検出されることがある。
    ``a`` は最大強度に対するしきい値 ``0.15 + 0.5*a`` を決める。``b`` は未使用。
    局所の接線に沿う複数の走査線から、ぼけた段差の法線と位置を推定する。
    曲がりが大きい箇所では窓を短くする。近接する境界や交差、飽和が疑われる窓では
    Sobel 強度の放物線補間に戻る。端値に触れる窓には段差の両側の裾が観測できることを求める。
    飽和していない直線でも、急峻な段差や量子化で裾が見えない場合や、ぼけと雑音で
    単一の段差と融合した段差を区別できない場合は放物線補間を使う。短い輪郭や画像枠で
    切れた窓などで有効な走査線が足りない場合も同様。孤立した直線段差に直線モデルを
    採用した場合は、走査線ごとに一つの交点を返す。
    弱い境界はしきい値で消えうる。

    両側が滑らかでコントラストが高い、単独の境界に向く。飽和していない逆光の
    シルエットや加工品の直線端が例。模様のある普通の保留写真では、サブピクセルの
    移動再現性は改善しなかった。

    戻り値は XLD の ``shape`` と ``cs`` (行, 列) と、点ごとの ``direction``、
    ``strength``、``snr``、``refined``、``standard_error`` を含む。
    ``refined`` は段差モデルを採用した点で真、放物線補間の点で偽。
    ``standard_error`` は法線方向の位置誤差の概算値 [px]。標本化、量子化、
    モデルのずれを含む。飽和や段差の融合などで位置の誤差を推定できない点では NaN。
    法線角は列軸から行軸へのラジアンで、符号は区別しない。
    強度はチャネル平均テンソルの最大固有値の平方根。SNR は強度を画像の推定雑音
    (Sobel 単位) で割った値で、雑音がゼロの場合は相対丸め誤差を分母に使う。

    Detect ordered subpixel edges in finite nonnegative gray, single-channel, RGB or
    RGBA arrays, ignoring alpha. The principal normal and strength come from
    the Sobel channel tensor (Di Zenzo, 1986). Set ``a`` to vary the threshold
    ``0.15 + 0.5*a`` relative to the image maximum. Responses at the level of
    input roundoff and pixels with no unique normal are omitted. ``b`` is unused.
    Fallback and warn policies clamp finite out-of-range knobs.
    For resolved images, uniform gains from 1e-12 to 1e12 preserve the geometry
    and uncertainty within floating-point roundoff. Strength uses input units.
    Extreme gains can lose contrast to floating-point underflow or overflow.
    A spatially affine field in every channel yields empty contours.
    Smooth nonlinear gradients can still produce detections.

    Estimate each edge's normal and location from a blurred step fitted across
    nearby scans along its tangent. The tangent window shortens on bends.
    Crowded edges, junctions, suspect saturation and large residuals relative to
    noise keep the Sobel parabola. Windows that reach a rail need visible tapered
    shoulders to establish the plateaus. Even an unclipped straight edge can use
    the parabola when sharp sampling or quantisation hides a shoulder, or when
    blur and noise make a single step indistinguishable from merged steps. A short
    chain or a window cut by the frame can leave too few supported scans. A fitted
    straight line yields one point per scan crossing.
    The relative threshold can hide weak edges. High noise can yield spurious contours.

    Use on isolated, high-contrast edges with smooth surroundings, such as
    unclipped backlit silhouettes and straight machined edges. The held-out photos
    were ordinary textured photographs and showed no improvement in fractional-shift
    repeatability.

    Returns XLD ``shape`` and ordered ``cs`` (row, column) with point-aligned lists
    ``direction``, ``strength``, ``snr``, ``refined``, and ``standard_error``.
    ``refined`` is true for a step-model position and false for the parabola.
    ``standard_error`` estimates normal-direction location error in pixels with
    allowances for sampling, quantisation and model error. It is conditional on
    detecting the intended edge. A point with unidentifiable uncertainty has
    ``NaN`` in this field, for example when clipping or a merged step makes the
    edge location ambiguous. Directions are axial normals in
    radians from +column toward +row, in [-π/2, π/2). Strength is the square
    root of the largest eigenvalue of the mean channel tensor at the chosen
    pixel. SNR divides this strength by the image noise estimate in Sobel
    units (channel RMS of robust 2×2 contrast estimates, with a relative
    roundoff floor). Textures and correlated noise can bias the estimate.
    Chains shorter than three points are omitted.

    ``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
    ``reasons`` lists why an answer is undecided and is empty when nothing is left open.
    ``fullseye.explain_result(result, lang="en")`` puts it into words.

    Raises:
        ValueError: Empty, invalid-shape, nonfinite or out-of-range input.
            空、形状不正、非有限、範囲外の画像。
    """
    return _step_contours(v, a, "edges_color_sub_pix_dizenzo")


def _step_contours(v, a, name):
    """入力を検証して勾配場を作る。 / Validate the input and build the gradient field."""
    from backend_safe import gradient_normals
    from backends_auto import _trace_subpixel_steps

    img = np.asarray(v)
    if not img.size or not (img.ndim == 2 or img.ndim == 3 and img.shape[-1] in (1, 3, 4)):
        raise _ColorEdgeInputError(f"{name}: expected a nonempty gray, RGB or RGBA image")
    if img.dtype.kind not in "fbiu" or not (0 <= img.min() <= img.max() <= np.finfo(float).max / 8):
        raise _ColorEdgeInputError(f"{name}: expected finite nonnegative samples with representable Sobel strength")

    # グレーの入力形式を揃え、フォールバックで符号付き法線を保つ。
    # Unify gray layouts and preserve the signed normal for fallback.
    has_normal = True
    if img.ndim == 2 or img.shape[-1] == 1:
        samples = img.reshape(img.shape[:2])
    elif np.array_equal(img[..., 0], img[..., 1]) and np.array_equal(img[..., 0], img[..., 2]):
        samples = img[..., 0]
    else:
        samples = img[..., :3]
    # 2 のべき乗で作業画像を拡大縮小し、入力単位の強度は最後に復元する。
    # Work at a power-of-two scale and restore strength in input units at the end.
    maximum = float(samples.max())
    _, exponent = np.frexp(maximum)
    samples = np.ldexp(np.asarray(samples, np.float64), -exponent)
    if samples.ndim == 2:
        mag, ny, nx = gradient_normals(samples)
    else:
        gxx, gyy, gxy = _color_gradient_tensor(samples)
        delta, cross = gxx - gyy, 2.0 * gxy
        gap = np.hypot(delta, cross)
        mag = np.sqrt((gxx + gyy + gap) / 6.0)
        angle = 0.5 * np.arctan2(cross, delta)
        # 等方テンソルには一意な法線がない。 / Equal eigenvalues have no unique normal.
        has_normal = gap > 0
        nx, ny = np.cos(angle), np.sin(angle)

    contours = _trace_subpixel_steps(samples, mag, ny, nx, a, has_normal)
    contours["strength"] = [np.ldexp(strength, exponent) for strength in contours["strength"]]
    return contours


def _edges_sub_pix_step(v, a, b):
    """グレー画像の段差を局所の法線方向にサブピクセル精度で測る。

    画像全体の勾配が一定なら空を返す。非線形の滑らかな勾配は検出されることがある。
    A globally affine intensity field returns no contours. Smooth nonlinear gradients can still produce detections.

    有限な非負の 2 次元グレー画像から XLD を返す。``a`` は最大強度に
    対するしきい値 ``0.15 + 0.5*a`` を決める。``b`` は未使用。接線に沿う走査線を
    まとめて段差を推定し、段差を支持できない場合は Sobel 強度の放物線補間を使う。
    飽和していない直線でも、急峻な段差や量子化で裾が見えない場合、ぼけと雑音で段差の
    融合と区別できない場合、画像枠付近などで有効な走査線が足りない場合は放物線補間を使う。
    ``direction``、``strength``、``snr``、``refined``、``standard_error`` と
    適する画像とゲインの条件は ``edges_color_sub_pix_dizenzo`` と同じ。
    飽和していない逆光のシルエットや加工品の直線端に向く。模様のある普通の保留写真では
    サブピクセルの移動再現性は改善しなかった。

    Extract XLD contours from a finite nonnegative two-dimensional gray image.
    ``a`` sets the relative Sobel threshold ``0.15 + 0.5*a`` and ``b`` is unused.
    The shared local fit pools neighboring scans along the tangent to estimate
    the normal and step location. Profiles with competing edges or insufficient
    support can fall back to the Sobel parabola. An unclipped straight edge can
    also fall back when sharp sampling or quantisation hides a shoulder, when a
    broad noisy profile could be a merged step, or when too few scans support the
    fit, such as near the frame. The gain range, point metadata and image suitability
    follow ``edges_color_sub_pix_dizenzo``. The standard error is in pixels along
    the normal. It is NaN when the data cannot support an estimate.

    Suitable for unclipped backlit silhouettes and straight machined edges.
    Held-out ordinary textured photographs showed no improvement in fractional-shift
    repeatability.

    どちらを使うか: 物の形をたどる時や模様のある写真は ``edges_sub_pix``(速い)。飽和していない段差の位置を
    点ごとの標準誤差つきで求める時はこの op。
    Which to use: take ``edges_sub_pix`` (faster) to trace shapes and for textured photographs, and this
    operator for the position of an unclipped step with a standard error at each point.

    ``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
    ``reasons`` lists why an answer is undecided and is empty when nothing is left open.
    ``fullseye.explain_result(result, lang="en")`` puts it into words.

    Raises:
        ValueError: Empty, invalid-shape, nonfinite or out-of-range input.
            空、形状不正、非有限、範囲外の画像。
    """
    img = np.asarray(v)
    if img.ndim != 2:
        raise _ColorEdgeInputError("edges_sub_pix_step: expected a two-dimensional gray image")
    return _step_contours(img, a, "edges_sub_pix_step")


def _lines_color(v, a, b):                        # color -> contour : ridges on luminance
    """カラー画像の線（リッジ）を検出する。HALCON の ``lines_color``（カラーの
    線とその幅を検出する）に相当するとされるが、**線幅は推定しない**——輝度
    画像上のガウシアン・ラプラシアン応答をしきい値二値化して連結成分を
    輪郭として返すだけで、線幅（HALCON 側が返す値）に相当する出力は持たない。

    ``_rgb_to_gray`` で輝度化した後、``scipy.ndimage.gaussian_laplace`` を
    シグマ ``0.5 + 2.5 * a`` でかけて絶対値を最大値正規化し、
    ``0.2 + 0.4 * b`` でしきい値二値化して 8 連結ラベリングする。
    a はリッジの太さ（LoG のスケール）、b は検出しきい値を振る。
    3 画素未満の成分は捨てる。

    輝度幅が最大絶対輝度の ``1e-9`` 以下なら空。応答が全面を選ぶ場合は輝度の直流分を引いて再計算する。
    Return no lines if the luminance span is at most ``1e-9`` times its maximum absolute value.
    Recompute without the luminance offset when the response covers the entire frame or is too weak for the initial normalization.
    """
    from backend_safe import is_plain

    g = _rgb_to_gray(v, a, b)
    if is_plain(g):
        return {"shape": g.shape, "cs": []}
    sigma, threshold = 0.5 + 2.5 * a, 0.2 + 0.4 * b
    r = _norm(np.abs(ndimage.gaussian_laplace(g, sigma)))
    band = r > threshold
    if band.all() or not band.any():
        r = np.abs(ndimage.gaussian_laplace(g - g.flat[0], sigma))
        band = r > threshold * r.max()
    lab, n = ndimage.label(band, structure=np.ones((3, 3)))
    cs = [np.stack(np.where(lab == i), 1).astype(np.float64) for i in range(1, n + 1)]
    return {"shape": g.shape, "cs": [c for c in cs if len(c) >= 3]}


def _count_channels(v, a, b):                     # color -> feature
    """画像のチャンネル数を数える。HALCON の ``count_channels``（画像のチャンネル
    数を数える）に相当。

    ``ndim == 3`` ならその最後の軸の長さ（チャンネル数）、そうでなければ
    （グレースケール扱いで）1 を返す。a, b は未使用。出力は `feature`
    （スカラー 1 個）。
    """
    c = np.asarray(v)
    return np.float64(c.shape[-1] if c.ndim == 3 else 1)


IMG = "image"
# (halcon, category, in_sort, out_sort, fn)
_DEFS = [
    ("cfa_to_rgb", "color", IMG, COLOR, _cfa_to_rgb),            # bridge image -> color
    ("trans_from_rgb", "color", COLOR, COLOR, _trans_from_rgb),
    ("trans_to_rgb", "color", COLOR, COLOR, _trans_to_rgb),
    ("linear_trans_color", "color", COLOR, COLOR, _linear_trans_color),
    ("principal_comp", "color", COLOR, COLOR, _principal_comp),
    ("rgb1_to_gray", "color", COLOR, IMG, _rgb_to_gray),
    ("rgb3_to_gray", "color", COLOR, IMG, _rgb_to_gray),
    ("access_channel", "color", COLOR, IMG, _access_channel),
    ("edges_color", "edges", COLOR, IMG, _edges_color),
    ("edges_color_sub_pix", "contour", COLOR, "contour", _edges_color_sub_pix),
    ("lines_color", "contour", COLOR, "contour", _lines_color),
    ("count_channels", "features", COLOR, "feature", _count_channels),
]

def _real_ops() -> set:
    """実在する HALCON 名。出荷される ``halcon_names_data`` を先に、checkout の JSON を次に読む。

    ★2026-09-19: JSON しか読んでおらず、wheel(data/ 無し)では空集合 → ``build`` の
    ``if real and n not in real`` が**全部通す no-op** になっていた(backends_auto が 0.1 系で潰した
    fail-open と同じ形)。名前の門は配布物側でも立っていなければならない。
    """
    try:
        from halcon_names_data import HALCON_NAMES
        if HALCON_NAMES:
            return set(HALCON_NAMES)
    except Exception:  # noqa: BLE001 - 生成物が無い checkout: JSON へ
        pass
    p = os.path.join(HERE, "data", "halcon_operators.json")
    if not os.path.exists(p):
        return set()
    return {o["name"] for o in json.load(open(p, encoding="utf-8"))["operators"]}


def build(Op, IMAGE, REGION, FEATURE, CONTOUR, norm, binm):
    """Return the registered colour ops. / 登録するカラー演算を返す。"""
    real = _real_ops()
    out, dropped = [], []
    for (n, cat, i, o, fn) in _DEFS:
        if real and n not in real:
            dropped.append(n)
            continue
        out.append(Op(n, cat, n, i, o, _safe(fn, o)))
    out.append(Op("edges_color_sub_pix_dizenzo", "contour", "", COLOR, CONTOUR,
                  _safe(_edges_color_sub_pix_dizenzo, CONTOUR)))
    out.append(Op("edges_sub_pix_step", "contour", "", IMAGE, CONTOUR,
                  _safe(_edges_sub_pix_step, CONTOUR)))
    build.dropped = dropped
    return out


build.dropped = []


def coverage() -> dict:
    real = _real_ops()
    names = sorted({n for n, *_ in _DEFS if not real or n in real})
    return {"n_ops": len(names), "halcon_names": names, "has_cv2": _HAS_CV}


def verify() -> dict:
    """Color functional gate: run each op, check it returns the declared data kind."""
    n = 48
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float64)
    gray = np.clip(xx / n + 0.1 * np.random.default_rng(0).random((n, n)), 0, 1)
    col = np.clip(np.stack([xx / n, yy / n, (xx + yy) / (2 * n)], -1)
                  + 0.05 * np.random.default_rng(1).random((n, n, 3)), 0, 1)
    passed, failed = [], []
    for (name, cat, i, o, fn) in _DEFS:
        base = gray if i == IMG else col
        try:
            knob_a = 0.0 if (not _HAS_CV and name == "trans_from_rgb") else 0.5
            out = fn(base.copy(), knob_a, 0.4)
            if o == COLOR:
                ok = isinstance(out, np.ndarray) and out.ndim == 3 and out.shape[-1] == 3
            elif o == IMG:
                ok = isinstance(out, np.ndarray) and out.ndim == 2
            elif o == "feature":
                ok = np.isfinite(float(np.asarray(out).reshape(-1)[0]))
            elif o == "contour":
                ok = isinstance(out, dict) and "cs" in out
            else:
                ok = False
            (passed if ok else failed).append(name)
        except Exception as e:  # noqa: BLE001
            failed.append("%s:%r" % (name, e))
    return {"n": len(passed) + len(failed), "pass": len(passed), "fail": failed, "passing": passed}


if __name__ == "__main__":
    cov = coverage()
    v = verify()
    print("color sort tier: %d ops (cv2=%s, dropped %s)" % (cov["n_ops"], cov["has_cv2"], build.dropped))
    print("  functional gate: %d/%d pass" % (v["pass"], v["n"]))
    if v["fail"]:
        print("  FAIL:", v["fail"])
    print("  HALCON names:", ", ".join(cov["halcon_names"]))
