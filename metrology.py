"""2D 計測(HALCON "2D Metrology" chapter の genuine core, numpy).

計測モデル(dict handle)に幾何オブジェクト(線/円/矩形/楕円)を登録し、apply で
**参照形状の法線方向**に短い測定線を張ってサブピクセルのエッジ位置を測り、
得られたエッジ点に形状を再フィット(``measure.fit_line`` / ``fit_circle`` /
``fit_ellipse`` / ``fit_rectangle2_lsq``)して幾何パラメータと RMS 残差を返す。

画像は 2D float64(グレー値の単位は任意。振幅 ``score`` はその単位のエッジ両側の
グレー差)、点は (row, col)。

角度規約(``gen_ellipse_contour_xld`` / ``gen_rectangle2_contour_xld`` と同じ):
``phi`` は col 軸(x)から row 軸(y, 画像下向き)へ測ったラジアン。楕円の ``ra`` は
``phi`` 方向の半径、``rb`` はその直交方向。矩形の ``l1`` は ``phi`` 方向の半辺長、
``l2`` は直交方向の半辺長。

2026-09-02 以前は楕円・矩形が「半径 max(axis) の円」として測られ再フィットも
無かった(40×15 の楕円が ra=36 rb=33 と出る)。現在は各形状の法線に沿って測る。
"""
from __future__ import annotations

from numbers import Integral

import native_kernels
import numpy as np
from lazy_scipy import lazy_attribute, ndimage
from measuring1d import _real_scalar
from reasons import reason as _reason

gaussian_filter1d = lazy_attribute("scipy.ndimage", "gaussian_filter1d")
map_coordinates = lazy_attribute("scipy.ndimage", "map_coordinates")


def create_metrology_model() -> dict:
    """空の計測モデルを作る(create_metrology_model)。

    返り値は ``{"objects": []}`` の dict(``metrologymodel`` 型)。ここに
    ``add_metrology_object_line_measure`` / ``..._circle_measure`` /
    ``..._rectangle2_measure`` / ``..._ellipse_measure`` / ``..._generic`` で
    参照形状を積み、``apply_metrology_model(model, image)`` で一括計測する。

    - 引数は無い。画像サイズや座標系はモデルに持たず、``apply`` 時の画像で決まる。
    - 各 ``add_*`` は **この dict をその場で書き換え**、追加した位置(0 始まり)を
      返す。``apply_metrology_model`` の結果 list はこの順に並ぶ。
    - ``align_metrology_model`` は書き換えず、平行移動した新しいモデルを返す。

    座標は (row, col) [px]、角度 ``phi`` は col 軸から row 軸(画像下向き)へ測った
    ラジアン。この規約はモデル全体で共通。
    """
    return {"objects": []}


def add_metrology_object_line_measure(model, row1, col1, row2, col2, n: int = 25) -> int:
    """直線計測オブジェクトを追加(add_metrology_object_line_measure)。index を返す。

    参照線分 ``(row1, col1) → (row2, col2)`` [px] を ``model["objects"]`` に積む
    (dict をその場で更新)。``apply_metrology_model`` はこの線分上に ``n`` 点を
    等間隔(両端を含む)に置き、各点から **線分の法線方向** に短い測定線を張って
    サブピクセルのエッジを探し、得た点に直線を最小二乗で当て直す。

    - ``n``: サンプル点数(既定 25)。多いほどフィットは安定するが計測時間は比例。
    - 端点が一致する(長さ ``< 1e-9``)線分は積めるが、``apply`` 時にサンプル 0 個
      → フィット失敗として ``params=None``、``rms=inf`` で返る(例外にはならない)。
    - 引数の型・範囲はここでは検証しない(画像外の座標も積める。``apply`` 時に
      最近傍で外挿されるだけで例外は出ない)。
    - 返り値: 追加したオブジェクトの index(0 始まり)。``apply`` の結果 list の
      同じ位置に ``type="line"`` の結果(``row1/col1/row2/col2/angle_deg``)が入る。

    ``align_metrology_model`` で平行移動するときは両端点が一緒に動く。

    空の入力(``model`` が空の dict)は ValueError。
    """
    if isinstance(model, dict) and len(model) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("add_metrology_object_line_measure: model is empty — pass a non-empty dict")
    model["objects"].append({"type": "line", "p": (row1, col1, row2, col2), "n": n})
    return len(model["objects"]) - 1


def add_metrology_object_circle_measure(model, row, col, radius, n: int = 40) -> int:
    """円計測オブジェクトを追加(add_metrology_object_circle_measure)。

    参照円(中心 ``(row, col)``、半径 ``radius`` [px])を ``model["objects"]`` に積む
    (dict をその場で更新)。``apply_metrology_model`` は円周を ``n`` 等分した角度に
    点を置き、各点で **半径方向**(外向き法線)に測定線を張ってサブピクセルの
    エッジを取り、最小二乗の円フィットで中心と半径を出し直す。

    - ``radius``: 参照半径 [px]。実物とのずれは ``apply`` の ``measure_length``
      (既定 ±6 px)以内に収まっている必要がある ―― それより外のエッジは見つからない。
    - ``n``: 円周のサンプル数(既定 40)。半径が大きい円ほど増やす。
    - 引数はここでは検証しない(0 以下の半径も積めるが意味を持たない)。
    - 返り値: 追加位置の index(0 始まり)。``apply`` 結果の ``params`` は
      ``row / col / radius``、``rms`` は円からの半径方向残差 [px]。

    穴径・ピン径の検査、円形部品の中心出しに使う。

    **``n`` の目安(2026-09-15 実測、ぼけ σ=1 px の合成円板)**: 偏りは n に依らない
    (R=8〜128 px、n=6〜240 で ±0.005 px 以内で一定。偏り自体は縁の丸みで −0.09 →
    −0.006 px と R に依る)。効くのは散らばりで、雑音 σ=0.03 のとき std·√n は
    円周の標本間隔 2πR/n が **約 3 px 以上**なら一定(= 標本が独立、std ∝ 1/√n)、
    それより密にしても下がらない(R=16: n=40 で 0.0174、n=240 で 0.0164 px)。
    つまり ``n ≈ 2πR / 3``(R=20 で 40 = 既定、R=64 で 130、R=128 で 270)より
    多くしても時間が増えるだけ(n=1000 で 22 ms)。円周の 25 % が欠けていると
    n を増やしても偏りは直らない(−0.005 → −0.020 px)。欠けた側で縁が見つからない
    だけなら ``rms`` はむしろ下がり(0.051 → 0.018)、欠けの境界で偽の縁を拾えば
    rms が跳ねる —— **欠けは rms だけでは見えない**ので ``edge_points`` の本数も
    門にする(``examples/example_inner_diameter_mm.py``)。参照半径のずれは
    ``measure_length``(既定 ±6 px)が上限で、+5.5 px は通り +6.5 px で
    ``params=None``。

    空の入力(``model`` が空の dict)は ValueError。
    """
    if isinstance(model, dict) and len(model) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("add_metrology_object_circle_measure: model is empty — pass a non-empty dict")
    model["objects"].append({"type": "circle", "p": (row, col, radius), "n": n})
    return len(model["objects"]) - 1


def add_metrology_object_rectangle2_measure(model, row, col, phi, l1, l2, n: int = 40) -> int:
    """矩形計測オブジェクトを追加(add_metrology_object_rectangle2_measure)。
    ``phi`` = ``l1`` 辺の向き(col 軸から、ラジアン)、``l1``/``l2`` = 半辺長。

    参照矩形(中心 ``(row, col)`` [px]、``phi`` 方向の半辺長 ``l1``、直交方向の
    半辺長 ``l2``)を ``model["objects"]`` に積む(dict をその場で更新)。
    ``apply_metrology_model`` は 4 辺それぞれに ``max(2, n // 4)`` 点を **角を避けて**
    等間隔に置き、各辺の外向き法線に沿ってエッジを測り、矩形フィットで
    中心・向き・半辺長を出し直す。

    - ``phi``: col 軸(x)から row 軸(画像下向き)へ測ったラジアン
      (``gen_measure_rectangle2`` と同じ規約)。
    - ``l1``, ``l2``: 半辺長 [px](全長ではない)。
    - ``n``: 総サンプル数の目安(既定 40 → 各辺 10 点)。4 未満でも各辺 2 点は置く。
    - 引数は検証しない。返り値は追加位置の index(0 始まり)。
    - ``apply`` 結果の ``params`` は ``row / col / phi / l1 / l2`` で、再フィット後は
      **``l1 >= l2``(長辺が ``l1``)に並び替えられる** ―― 参照で ``l1 < l2`` と与えても
      結果の ``phi`` は長辺の向きになる。

    空の入力(``model`` が空の dict)は ValueError。
    """
    if isinstance(model, dict) and len(model) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("add_metrology_object_rectangle2_measure: model is empty — pass a non-empty dict")
    model["objects"].append({"type": "rect", "p": (row, col, phi, l1, l2), "n": n})
    return len(model["objects"]) - 1


def add_metrology_object_ellipse_measure(model, row, col, phi, ra, rb, n: int = 40) -> int:
    """楕円計測オブジェクトを追加(add_metrology_object_ellipse_measure)。
    ``phi`` = ``ra`` 軸の向き(col 軸から、ラジアン)。

    参照楕円(中心 ``(row, col)`` [px]、``phi`` 方向の半径 ``ra``、直交方向の半径
    ``rb``)を ``model["objects"]`` に積む(dict をその場で更新)。
    ``apply_metrology_model`` はパラメータ角 ``t`` を ``n`` 等分した点を置き
    (弧長等分ではないので、扁平な楕円では長軸端が密になる)、各点で楕円の
    外向き法線 ``∇F`` に沿ってエッジを測り、楕円フィットで出し直す。

    - ``phi``: col 軸(x)から row 軸(画像下向き)へ測ったラジアン
      (矩形の ``phi`` と同じ規約)。
    - ``ra``, ``rb``: 半径 [px]。0 を入れると法線計算で 0 除算になるので避ける
      (ここでは検証しない)。
    - ``n``: サンプル数(既定 40)。
    - 返り値: 追加位置の index(0 始まり)。
    - ``apply`` 結果の ``params`` は ``row / col / phi / ra / rb`` で **``ra >= rb``
      (長軸が ``ra``)** に正規化され、``rms`` は代数残差ではなく中心からの
      半径方向の幾何残差 [px]。

    空の入力(``model`` が空の dict)は ValueError。
    """
    if isinstance(model, dict) and len(model) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("add_metrology_object_ellipse_measure: model is empty — pass a non-empty dict")
    model["objects"].append({"type": "ellipse", "p": (row, col, phi, ra, rb), "n": n})
    return len(model["objects"]) - 1


def add_metrology_object_generic(model, otype, params, n: int = 40) -> int:
    """汎用計測オブジェクトを追加(add_metrology_object_generic)。

    形状の種類を文字列で指定する入口。``otype`` と ``params`` の組は専用 op と
    同じ並びでなければならない:

    - ``"line"``: ``(row1, col1, row2, col2)``
    - ``"circle"``: ``(row, col, radius)``
    - ``"rect"``: ``(row, col, phi, l1, l2)``(``phi`` ラジアン、``l1``/``l2`` 半辺長)
    - ``"ellipse"``: ``(row, col, phi, ra, rb)``

    ``params`` は ``tuple`` にして積むだけで、**ここでは ``otype`` も要素数も検証
    しない**。未知の ``otype`` は ``apply_metrology_model`` が ``ValueError`` で拒否し、
    要素数が違えば同じく ``apply`` 時に展開で失敗する。設定ファイルから形状を
    読み込むときは、積む前に上の表で確認すること。

    - ``n``: サンプル数(既定 40。矩形は 4 辺に分配)。
    - 返り値: 追加位置の index(0 始まり)。
    - ``align_metrology_model`` は ``params[0]``/``params[1]`` を row/col として
      動かす(``"line"`` のみ ``[2]``/``[3]`` も)。

    空の入力(``model`` が空の dict)は ValueError。
    """
    if isinstance(model, dict) and len(model) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("add_metrology_object_generic: model is empty — pass a non-empty dict")
    model["objects"].append({"type": otype, "p": tuple(params), "n": n})
    return len(model["objects"]) - 1


# ── 参照形状のサンプル点と法線 ──────────────────────────────────────────────── #
def _samples_line(p, n):
    r1, c1, r2, c2 = p
    ln = np.hypot(r2 - r1, c2 - c1)
    if ln < 1e-9:
        return np.zeros((0, 2)), np.zeros((0, 2))
    nr, nc = -(c2 - c1) / ln, (r2 - r1) / ln                 # 法線(単位)
    s = np.linspace(0.0, 1.0, int(n))
    pts = np.column_stack([r1 + s * (r2 - r1), c1 + s * (c2 - c1)])
    nrm = np.tile([nr, nc], (len(s), 1))
    return pts, nrm


def _samples_circle(p, n):
    row, col, rad = p
    a = np.linspace(0.0, 2 * np.pi, int(n), endpoint=False)
    nrm = np.column_stack([np.sin(a), np.cos(a)])
    return np.column_stack([row + rad * nrm[:, 0], col + rad * nrm[:, 1]]), nrm


def _samples_ellipse(p, n):
    row, col, phi, ra, rb = p
    t = np.linspace(0.0, 2 * np.pi, int(n), endpoint=False)
    x, y = ra * np.cos(t), rb * np.sin(t)                    # 局所 (x, y)
    ca, sa = np.cos(phi), np.sin(phi)
    pts = np.column_stack([row + x * sa + y * ca, col + x * ca - y * sa])
    nx, ny = np.cos(t) / ra, np.sin(t) / rb                  # 楕円の外向き法線 ∝ ∇F
    nrm = np.column_stack([nx * sa + ny * ca, nx * ca - ny * sa])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
    return pts, nrm


def _samples_rect(p, n):
    row, col, phi, l1, l2 = p
    ca, sa = np.cos(phi), np.sin(phi)
    u = np.array([sa, ca])                                   # l1 軸 (row, col)
    v = np.array([ca, -sa])                                  # l2 軸 (row, col)
    c = np.array([row, col], float)
    per = max(2, int(n) // 4)
    pts, nrm = [], []
    # 長辺(±l2 オフセット、法線 ±v)と短辺(±l1 オフセット、法線 ±u)。角は避ける。
    s1 = np.linspace(-l1, l1, per + 2)[1:-1]
    s2 = np.linspace(-l2, l2, per + 2)[1:-1]
    for sign in (+1.0, -1.0):
        for s in s1:
            pts.append(c + u * s + v * (sign * l2)); nrm.append(v * sign)
        for s in s2:
            pts.append(c + u * (sign * l1) + v * s); nrm.append(u * sign)
    return np.asarray(pts), np.asarray(nrm)


_SAMPLERS = {"line": _samples_line, "circle": _samples_circle,
             "ellipse": _samples_ellipse, "rect": _samples_rect}


# ── 法線方向の 1D エッジ測定(サブピクセル) ─────────────────────────────────── #
#: 窓の端のエッジを採る時に、窓内のほかのピークに許す強さの比。
#: Largest relative strength of another peak in the window when the edge at its end is accepted.
RIVAL_EDGE = 0.4


def _peak_offset(before, top, after):
    """勾配極大の放物線補間。 / Interpolate gradient peaks with a parabola."""
    den = before - 2.0 * top + after
    delta = np.zeros_like(den)
    np.divide(0.5 * (before - after), den, out=delta, where=np.abs(den) > 1e-12)
    return np.clip(delta, -1.0, 1.0)


def _edge_lobes(smooth, grad, mag, rows, peaks, limits):
    """勾配ローブの両端。 / Find both ends of each gradient lobe."""
    top = grad[rows, peaks]
    floor = 0.01 * np.abs(top[:, None])
    tolerance = 8 * np.finfo(float).eps * np.maximum(np.abs(smooth[rows, peaks]), np.abs(top))
    flat_top = np.abs(grad[rows] - top[:, None]) <= tolerance[:, None]
    tied = flat_top[:, :-1] & flat_top[:, 1:]
    strength = mag[rows]
    left, right = strength[:, :-1], strength[:, 1:]
    before = tied | ((left < right) & (left > floor))
    after = tied | ((right < left) & (right > floor))
    link = np.arange(1, smooth.shape[1])
    # 各方向で最初にローブが途切れる箇所を探す。 / Find the first break in the lobe on each side.
    lo = np.where((link <= peaks[:, None]) & ~before, link, 0).max(axis=1)
    hi = np.where((link > peaks[:, None]) & ~after, link - 1, smooth.shape[1] - 1).min(axis=1)
    if limits is not None:
        lo = np.maximum(lo, limits[0][rows])
        hi = np.minimum(hi, limits[1][rows])
    return lo, hi


def _edge_amplitudes(smooth, grad, mag, rows, peaks, limits=None):
    """勾配ローブの灰色差。 / Signed grey-level differences across the gradient lobes."""
    lo, hi = _edge_lobes(smooth, grad, mag, rows, peaks, limits)
    return np.where(hi > lo, smooth[rows, hi] - smooth[rows, lo], grad[rows, peaks])


def _border_profiles(start, end, shape):
    """画素の範囲を出るプロファイル。 / Profiles whose support crosses the sensor border."""
    last = np.asarray(shape)[:, None] - 1
    return ((np.minimum(start, end) < 0) | (np.maximum(start, end) > last)).any(axis=0)


_PROFILE_BATCH = 256


def _sample_wide_integer_profiles(img, rc, ts, valid):
    """補間前に局所オフセットを整数で引く。 / Subtract a local integer offset before interpolation."""
    clipped = np.clip(rc, 0, (np.asarray(img.shape) - 1)[:, None, None])
    row, col = clipped.astype(np.intp)
    y, x = clipped - (row, col)
    r1, c1 = np.minimum(row + 1, img.shape[0] - 1), np.minimum(col + 1, img.shape[1] - 1)
    anchor = len(ts) // 2 if valid is None else np.argmin(np.where(valid, np.abs(ts), np.inf), axis=1)
    probes = np.arange(len(row))
    base = img[row[probes, anchor], col[probes, anchor]][:, None]
    base_bits = base.astype(np.uint64, copy=False)

    def relative(r, c):
        values = img[r, c]
        bits = values.astype(np.uint64, copy=False)
        return np.where(values >= base, (bits - base_bits).astype(float), -(base_bits - bits).astype(float))

    return ((1 - y) * ((1 - x) * relative(row, col) + x * relative(row, c1))
            + y * ((1 - x) * relative(r1, col) + x * relative(r1, c1)))


def _sample_edge_profiles(img, refs, normals, half, sigma, mask=None):
    """探索窓と周辺の標本を読む。 / Sample the search window and its padding."""
    k = int(np.ceil(half))
    radius = int(4.0 * sigma + 0.5) if sigma > 0 else 0
    pad = radius + 2
    ts = np.arange(-k - pad, k + pad + 1, dtype=float)
    rc = (refs[:, :, None] + ts * normals[:, :, None]).transpose(1, 0, 2)
    # 正の補間重みを持つ画素をすべて確認。 / Check every pixel with positive bilinear weight.
    valid = None if mask is None else (
        ndimage.map_coordinates(mask, rc, output=np.float64, order=1, mode="nearest") == 0)
    if img.dtype.kind in "iu":
        profiles = _sample_wide_integer_profiles(img, rc, ts, valid)
    else:
        profiles = ndimage.map_coordinates(img, rc, order=1, mode="nearest")
    clipped = _border_profiles(rc[:, :, 0], rc[:, :, -1], img.shape)
    limits = None
    if clipped.any():
        real = ((rc[:, clipped] >= 0) & (rc[:, clipped] <= (np.asarray(img.shape) - 1)[:, None, None])).all(axis=0)
        first = real.argmax(axis=1)
        last = real.shape[1] - 1 - real[:, ::-1].argmax(axis=1)
        last = np.where(real.any(axis=1), last, 0)
        border = profiles[clipped]
        r = np.arange(len(border))
        lo, hi = border[r, first], border[r, last]
        # 端の勾配を連続に保ち、端での固定値延長から生じる偽の極大を防ぐ。
        # Continue the first and last real slopes so a sensor-clipped ramp cannot create a peak.
        slope_lo = border[r, np.minimum(first + 1, last)] - lo
        slope_hi = hi - border[r, np.maximum(last - 1, first)]
        sample = np.arange(len(ts))
        left_distance = np.minimum(sample - first[:, None], 0)
        right_distance = np.maximum(sample - last[:, None], 0)
        profiles[clipped] = border + left_distance * slope_lo[:, None] + right_distance * slope_hi[:, None]
        if valid is not None:
            supported = valid[clipped]
            left_valid = supported[r, first] & supported[r, np.minimum(first + 1, last)]
            right_valid = supported[r, last] & supported[r, np.maximum(last - 1, first)]
            valid[clipped] = (supported & ((left_distance == 0) | left_valid[:, None])
                              & ((right_distance == 0) | right_valid[:, None]))
        first_real = np.zeros(len(refs), dtype=int)
        last_real = np.full(len(refs), len(ts) - 1)
        first_real[clipped], last_real[clipped] = first, last
        limits = first_real, last_real
    return ts, pad, profiles, limits, valid


def _profile_peaks(img, refs, normals, half, sigma, *, legacy):
    """窓内のピークと窓外を含む支持幅。 / Find in-window peaks with support beyond the window."""
    ts, pad, profiles, limits, _ = _sample_edge_profiles(img, refs, normals, half, sigma)
    window = profiles[:, pad:-pad] if legacy else None
    if sigma > 0:
        smooth = gaussian_filter1d(profiles, sigma, axis=1, mode="nearest")
        if legacy:
            window = gaussian_filter1d(window, sigma, axis=1, mode="nearest")
    else:
        smooth = profiles
    grad = np.gradient(smooth, axis=1)
    mag = np.abs(grad)
    before, top, after = mag[:, pad - 1:-pad - 1], mag[:, pad:-pad], mag[:, pad + 1:1 - pad]
    positions = ts[pad:-pad] + _peak_offset(before, top, after)
    valid = ((top >= before) & (top >= after) & ((top > before) | (top > after))
             & (top >= 1e-12) & (np.abs(positions) <= half))
    if limits is not None:
        # 両側で勾配が下がることを確認する。2 標本で同じ高さの頂点も許す。
        # Require falling shoulders on both sides, allowing a peak shared by two samples.
        first, last = limits
        clipped = (first > 0) | (last < len(ts) - 1)
        level = top[clipped]
        left_drop, right_drop = level - before[clipped], level - after[clipped]
        tol = 8 * np.finfo(float).eps * np.abs(profiles[clipped]).max(axis=1, keepdims=True)
        stop = len(ts) - pad
        left_bend = (left_drop > tol) | ((np.abs(left_drop) <= tol) & (right_drop > tol)
                                        & (level - mag[clipped, pad - 2:stop - 2] > tol))
        right_bend = (right_drop > tol) | ((np.abs(right_drop) <= tol) & (left_drop > tol)
                                          & (level - mag[clipped, pad + 2:stop + 2] > tol))
        index = np.arange(pad, stop)
        valid[clipped] &= (left_bend & right_bend & (index > first[clipped, None])
                           & (index < last[clipped, None]))
    return ts, pad, smooth, grad, mag, positions, valid, limits, window


def _edges_on_profiles(img, refs, normals, half, sigma):
    """既存の窓内の最大エッジを探す。 / Keep the legacy window-based peak selection."""
    batch = _PROFILE_BATCH
    if len(refs) > batch:
        return np.concatenate([_edges_on_profiles(img, refs[i:i + batch], normals[i:i + batch], half, sigma)
                               for i in range(0, len(refs), batch)])
    k = int(np.ceil(half))
    if k <= 0:
        return np.full((len(refs), 3), np.nan)
    ts, pad, smooth, grad, mag, positions, valid, limits, legacy = _profile_peaks(
        img, refs, normals, half, sigma, legacy=True)
    # 候補は窓の中の標本だけで選ぶ。窓外の標本で選ぶと、すぐ外の強いエッジが窓内のエッジを隠す。
    # Choose from samples in the window only: a stronger edge just outside must not hide the edge inside.
    lg = np.gradient(legacy, axis=1)
    lm = np.abs(lg)
    old = lm.argmax(axis=1)
    rows = np.arange(len(refs))
    old_t = ts[pad + old] + _peak_offset(lm[rows, np.maximum(0, old - 1)], lm[rows, old],
                                         lm[rows, np.minimum(2 * k, old + 1)])
    inside = (old > 0) & (old < 2 * k)
    use_old = inside & (lm[rows, old] >= 1e-12) & (np.abs(old_t) <= half)
    # 窓の端が最大なら、窓外の標本で端のピークを確かめる。同程度の別のピークがあれば採らない。
    # When the window end is strongest, resolve that peak with outside samples. Refuse a comparable rival.
    strength = np.where(valid, mag[:, pad:-pad], 0.0)
    peak = strength.argmax(axis=1)
    index = np.arange(2 * k + 1)
    rival = np.where(np.abs(index - peak[:, None]) > 1, strength, 0.0).max(axis=1)
    near = valid[rows, peak] & (np.abs(peak - old) <= 1)
    if limits is not None:
        # 窓が画素の範囲を出る所では、実際の標本で確かめたピークだけを使う。
        # Where the window itself leaves the sensor, real samples must confirm the peak.
        use_old &= ((limits[0] <= pad) & (limits[1] >= pad + 2 * k)) | valid[rows, old] | near
    near &= ~inside & (rival < RIVAL_EDGE * strength[rows, peak])
    pick = np.where(use_old, old, peak)
    offsets = np.where(use_old, old_t, positions[rows, peak])
    out = np.column_stack([refs + offsets[:, None] * normals, np.full(len(refs), np.nan)])
    # 窓外まで続くローブは全体の灰色差、窓外のエッジに埋もれるローブは窓内の灰色差。
    # Full contrast when the outside samples confirm the peak, otherwise the contrast inside the window.
    # 窓外へは、エッジから半幅ぶんまで。長い勾配を足し込んで段差と取り違えない。
    # Outside the window it reaches half a window from the edge, so a long ramp does not add up to a step.
    whole = (use_old | near) & valid[rows, pick] & (near | (grad[rows, pad + pick] * lg[rows, pick] > 0))
    found = rows[whole]
    lo, hi = np.minimum(pad, pad + pick - k), np.maximum(pad + 2 * k, pad + pick + k)
    if limits is not None:
        lo, hi = np.maximum(lo, limits[0]), np.minimum(hi, limits[1])
    out[found, 2] = _edge_amplitudes(smooth, grad, mag, found, pad + pick[found], (lo, hi))
    found = rows[use_old & ~whole]
    out[found, 2] = _edge_amplitudes(legacy, lg, lm, found, old[found])
    return out


def _measure_edges(img, refs, normals, half, sigma, threshold):
    """窓端と同点は Python で評価する。 / Evaluate boundary cases and ties in Python."""
    found = native_kernels.try_line_edges(img, refs, normals, half, sigma, window=True) if half > 0 else None
    if found is None:
        return _edges_on_profiles(img, refs, normals, half, sigma)
    amplitude = found[:, 2]
    recompute = np.isinf(amplitude) | (np.abs(np.abs(amplitude) - threshold) <= 2.3e-10 * abs(threshold))
    reach = np.ceil(half) + 2 + (int(4.0 * sigma + 0.5) if sigma > 0 else 0)
    span = reach * normals.T
    recompute |= _border_profiles(refs.T - span, refs.T + span, img.shape)
    if np.any(recompute):
        found[recompute] = _edges_on_profiles(img, refs[recompute], normals[recompute], half, sigma)
    return found


def _ellipse_distance2(pts, row, col, phi, ra, rb):
    """楕円中心からの半径方向距離の二乗。 / Squared radial distance to the ellipse."""
    ca, sa = np.cos(phi), np.sin(phi)
    d = pts - np.array([row, col])
    x = d[:, 1] * ca + d[:, 0] * sa
    y = -d[:, 1] * sa + d[:, 0] * ca
    ang = np.arctan2(y / rb, x / ra)
    ex, ey = ra * np.cos(ang), rb * np.sin(ang)
    return (x - ex) ** 2 + (y - ey) ** 2


def _fit(t, pts, ref, side, *, rectangle_tukey=True):
    """エッジ点に参照形状をフィットし (params dict, rms) を返す。失敗は ValueError。

    ``ref`` = 参照形状のパラメータ、``side`` = 各エッジ点が属する矩形の辺の番号 0..3
    (矩形のときだけ使う)。"""
    import measure as me
    if t == "line":
        f = me.fit_line(pts)
        d = np.array([f["dy"], f["dx"]])
        rel = (pts - np.array([f["cy"], f["cx"]])) @ d
        p0 = np.array([f["cy"], f["cx"]]) + d * rel.min()
        p1 = np.array([f["cy"], f["cx"]]) + d * rel.max()
        return {"row1": float(p0[0]), "col1": float(p0[1]), "row2": float(p1[0]),
                "col2": float(p1[1]), "angle_deg": f["angle_deg"]}, f["rms"]
    if t == "circle":
        import measure3d
        f = me.fit_circle(pts)
        # R080 ARC-FIT: the algebraic circle is too small on a partly seen, noisy edge; refine to the geometric fit
        (cx, cy), r = measure3d._sphere_refine(pts[:, ::-1], np.array([f["cx"], f["cy"]]), f["r"])
        rms = float(np.sqrt(np.mean((np.hypot(pts[:, 1] - cx, pts[:, 0] - cy) - r) ** 2)))
        return {"row": float(cy), "col": float(cx), "radius": float(r)}, rms
    if t == "ellipse":
        f = me.fit_ellipse(pts)
        phi = float(np.radians(f["angle_deg"]))
        rms = float(np.sqrt(np.mean(_ellipse_distance2(pts, f["cy"], f["cx"], phi, f["ra"], f["rb"]))))
        return {"row": f["cy"], "col": f["cx"], "phi": phi, "ra": f["ra"], "rb": f["rb"]}, rms
    if t == "rect":
        # 最小面積の外接矩形(fit_rectangle2)は全点を包むので、雑音のぶん必ず外へ広がる。
        # 点の少ない正方形では 45 度回った矩形も全点を通る。各点の属する辺は分かっているので、
        # 参照矩形から始める最小二乗で解く。
        if len(pts) < 5 or np.any(np.bincount(side, minlength=4) == 0):
            raise ValueError("rectangle needs >= 5 edge points and at least one on each of its 4 "
                             f"sides; got {np.bincount(side, minlength=4).tolist()} per side")
        row, col, phi, l1, l2 = ref
        start = {"cy": row, "cx": col, "l1": l1, "l2": l2, "angle_deg": np.degrees(phi)}
        # 1 回目は重みなし(tukey_c を事実上無限大に): 参照から平行にずれた辺を外れ値と
        # 間違えて捨てないため。2 回目で既定の Tukey 重みを掛け、本物の外れ値を落とす。
        f = me.fit_rectangle2_lsq(pts, tukey_c=1e12, init=start)
        # 1 辺 5 点に満たないうちは残差から外れ値を見分けられないので 1 回目のまま。
        if rectangle_tukey and len(pts) >= 20:
            f = me.fit_rectangle2_lsq(pts, init=f)
        # rms は他の形状と同じく **全エッジ点** の残差(外れ値を隠さない)。
        th = np.radians(f["angle_deg"])
        rms = me._rectangle_rms(pts[:, ::-1], np.array([f["cx"], f["cy"]]),
                                np.array([np.cos(th), np.sin(th)]), f["l1"], f["l2"])
        return {"row": f["cy"], "col": f["cx"], "phi": float(th),
                "l1": f["l1"], "l2": f["l2"]}, rms
    raise ValueError(f"unknown metrology object type {t!r}")


def _result(t, pts, amps):
    """計測点と集計値。 / Measured points and summary statistics."""
    return {"type": t, "edge_points": pts, "amplitudes": amps,
            "score": float(np.mean(np.abs(amps))) if len(amps) else 0.0,
            "centroid": pts.mean(0) if len(pts) else np.zeros(2),
            "params": None, "rms": float("inf")}


def apply_metrology_model(model, image, measure_length=6.0, sigma=1.0, threshold=0.05) -> list:
    """各計測オブジェクトの参照形状の法線に沿ってサブピクセルエッジを測り、形状を
    再フィットして結果を返す(apply_metrology_model)。

    ``measure_length`` = 法線方向の探索半幅 [px]、``sigma`` = プロファイル平滑化、
    ``threshold`` = 採用するエッジの最小グレー差(画像のグレー単位)。
    探索幅は補間した位置に適用し、微分には窓外の画素も使う。
    The search half-width limits fitted positions. The derivative can use samples beyond it.
    画像端では、勾配のピークの両側に実際の画素の標本が必要。
    At the sensor border, a resolved gradient peak needs real samples on both sides.
    窓の端のエッジは、窓の中に強さがその 4 割以上の別のエッジがあれば採らない。
    An edge at the end of the window is refused when another edge inside has at least 40 % of its strength.
    各結果 dict: ``type`` / ``edge_points`` (M,2) / ``amplitudes`` (M,) 符号つきグレー差 /
    ``score`` = 平均 |振幅| / ``centroid`` / ``params``(再フィット形状; 直線は
    row1,col1,row2,col2,angle_deg / 円は row,col,radius / 楕円は row,col,phi,ra>=rb /
    矩形は row,col,phi,l1>=l2)/ ``rms`` = フィット残差 [px]。矩形は参照矩形から始める
    最小二乗(``fit_rectangle2_lsq``)で、4 辺すべてにエッジ点が要る。エッジ点が足りず
    フィットできない場合は ``params=None``, ``rms=inf``, ``error`` に理由を入れる
    (他オブジェクトの計測は続行)。楕円・矩形の ``phi`` は長軸(ra / l1)の向き。

    空の入力(``model`` が空の dict)は ValueError。
    """
    if isinstance(model, dict) and len(model) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("apply_metrology_model: model is empty — pass a non-empty dict")
    img = np.asarray(image, dtype=np.float64)
    if img.ndim != 2:
        raise ValueError(f"image must be 2-D, got shape {img.shape}")
    results = []
    for obj in model["objects"]:
        t, p, n = obj["type"], obj["p"], obj["n"]
        if t not in _SAMPLERS:
            raise ValueError(f"unknown metrology object type {t!r}")
        ref, nrm = _SAMPLERS[t](p, n)
        found = _measure_edges(img, ref, nrm, measure_length, sigma, threshold)
        keep = np.isfinite(found[:, 2]) & (np.abs(found[:, 2]) >= threshold)
        pts, amps = found[keep, :2], found[keep, 2]
        # 矩形の標本は辺ごとに並ぶ。 / Rectangle samples are grouped by side.
        side = 4 * np.flatnonzero(keep) // len(ref)
        res = _result(t, pts, amps)
        try:
            res["params"], res["rms"] = _fit(t, pts, p, side)
        except ValueError as ex:
            res["error"] = str(ex)
        results.append(res)
    return results


_MIN_MASK_SUPPORT = 0.9
_EDGE_NOISE_FLOOR_PX = 0.1


def _candidate_edges(img, refs, normals, half, sigma, mask):
    """各測定線の候補を法線方向順に返す。 / Yield resolved candidates for each probe in normal order."""
    for start in range(0, len(refs), _PROFILE_BATCH):
        ref = refs[start:start + _PROFILE_BATCH]
        nrm = normals[start:start + _PROFILE_BATCH]
        ts, _, profiles, limits, valid = _sample_edge_profiles(img, ref, nrm, half, sigma, mask)
        mask_distances = np.full(len(ref), np.inf)
        if valid is not None:
            # 無効域の仮値を参照付近の有効標本に合わせる。
            # Use a valid sample near the reference as the fill level in wholly invalid regions.
            anchor = np.argmin(np.where(valid, np.abs(ts), np.inf), axis=1)
            profiles = np.where(valid, profiles - profiles[np.arange(len(ref)), anchor, None], 0.)
            mask_distances = np.where(valid, np.inf, np.abs(ts)).min(axis=1)
        smooth = gaussian_filter1d(profiles, sigma, axis=1, mode="nearest") if sigma > 0 else profiles
        if valid is not None:
            weight = valid.astype(float)
            if sigma > 0:
                weight = gaussian_filter1d(weight, sigma, axis=1, mode="nearest")
                np.divide(smooth, weight, out=smooth, where=weight > 0)
        grad = np.gradient(smooth, axis=1)
        mag = np.abs(grad)
        tol = 8 * np.finfo(float).eps * np.abs(smooth).max(axis=1)
        # 平坦な頂部は右端から辿って中央を測る。 / Trace each flat top from its right end and use its midpoint.
        top = mag[:, 1:-1]
        rows, ends = np.nonzero((top >= mag[:, :-2] - tol[:, None])
                                & (top > mag[:, 2:] + tol[:, None]) & (top >= 1e-12))
        ends += 1
        starts = ends.copy()
        while len(starts):
            tied = (starts > 0) & (np.abs(grad[rows, np.maximum(0, starts - 1)] - grad[rows, ends]) <= tol[rows])
            if not tied.any():
                break
            starts[tied] -= 1
        offsets = np.where(starts == ends,
                           ts[ends] + _peak_offset(mag[rows, ends - 1], mag[rows, ends], mag[rows, ends + 1]),
                           (ts[starts] + ts[ends]) / 2)
        keep = ((starts > 0) & (mag[rows, starts] > mag[rows, starts - 1] + tol[rows])
                & (np.abs(offsets) <= half))
        if limits is not None:
            keep &= (starts > limits[0][rows]) & (ends < limits[1][rows])
        rows, starts, ends, offsets = rows[keep], starts[keep], ends[keep], offsets[keep]
        lo, hi = _edge_lobes(smooth, grad, mag, rows, ends, limits)
        amps = np.where(hi > lo, smooth[rows, hi] - smooth[rows, lo], grad[rows, ends])
        low_support = np.zeros(len(rows), dtype=bool)
        if valid is not None:
            # 位置補間に使う勾配の標本で、有効な平滑化重みの割合を調べる。
            # Check retained smoothing mass at the samples used to interpolate the peak.
            left = np.maximum(0, starts - 2)
            right = np.minimum(len(ts) - 1, ends + 2)
            insufficient = np.pad(np.cumsum(weight < _MIN_MASK_SUPPORT, axis=1), ((0, 0), (1, 0)))
            low_support = insufficient[rows, right + 1] != insufficient[rows, left]
            # 振幅はマスク領域をまたがない。 / Keep the contrast lobe within supported samples.
            samples = np.arange(len(ts))
            unsupported = weight[rows] < _MIN_MASK_SUPPORT
            lo = np.maximum(lo, 1 + np.where(unsupported & (samples < starts[:, None]), samples, -1).max(axis=1))
            hi = np.minimum(hi, np.where(unsupported & (samples > ends[:, None]), samples, len(ts)).min(axis=1) - 1)
            amps = np.where(~low_support & (hi > lo), smooth[rows, hi] - smooth[rows, lo], amps)
        points = ref[rows] + offsets[:, None] * nrm[rows]
        candidates = np.column_stack([points, amps, offsets, low_support])
        bounds = np.r_[0, np.cumsum(np.bincount(rows, minlength=len(ref)))]
        for lo, hi, mask_distance in zip(bounds[:-1], bounds[1:], mask_distances):
            yield candidates[lo:hi], mask_distance


def _mask_hit(mask, point):
    """画素中心へ丸めてマスクを調べる。 / Look up the nearest pixel centre inside the mask."""
    if mask is None:
        return False
    row, col = np.floor(point + 0.5)
    return 0 <= row < mask.shape[0] and 0 <= col < mask.shape[1] and mask[int(row), int(col)]


def _pick_candidate(edges, threshold, transition, select, mask, mask_distance, drop):
    """条件を通った候補を比較する。 / Rank candidates that pass the filters."""
    eligible = []
    masked_offsets = [mask_distance]
    for edge in edges:
        amp = edge[2]
        above_threshold = np.isfinite(amp) and abs(amp) >= threshold and amp != 0.0
        wrong_transition = (transition == "positive" and amp < 0) or (transition == "negative" and amp > 0)
        if edge[4] or _mask_hit(mask, edge[:2]):
            drop("excluded_mask", edge)
            if above_threshold and not wrong_transition:
                masked_offsets.append(abs(edge[3]))
        elif not above_threshold:
            drop("below_threshold", edge)
        elif wrong_transition:
            drop("wrong_transition", edge)
        else:
            eligible.append(edge)
    if not eligible:
        return None, None, None, None
    if select == "last":
        chosen = len(eligible) - 1
    elif select == "strongest":
        chosen = max(range(len(eligible)), key=lambda i: abs(eligible[i][2]))
    elif select == "nearest":
        chosen = min(range(len(eligible)), key=lambda i: abs(eligible[i][3]))
    else:
        chosen = 0
    # マスクに隠れた手前の縁を飛び越えない。 / A mask can hide a closer rim.
    blocked = select == "nearest" and min(masked_offsets, default=np.inf) < abs(eligible[chosen][3])
    for i, edge in enumerate(eligible):
        if i != chosen:
            drop("not_selected", edge)
        elif blocked:
            drop("masked_nearer_edge", edge)
    picked = None if blocked else eligible[chosen]
    if len(eligible) == 1:
        return picked, None, None, None
    offsets = np.array([edge[3] for edge in eligible])
    strength = np.abs([edge[2] for edge in eligible])
    separation = float(np.diff(offsets).min())
    # 同程度は強い方の半分以上。採用点に近い代替候補を優先する。
    # Similar means at least half the stronger contrast. Prefer the closest rival to the pick.
    comparable = np.minimum(strength, strength[chosen]) >= 0.5 * np.maximum(strength, strength[chosen])
    comparable[chosen] = False
    distance = None
    challenger = None
    if comparable.any():
        distance = float(np.abs(offsets[comparable] - offsets[chosen]).min())
        if picked is not None and select == "nearest":
            other = int(np.argmin(np.where(comparable, np.abs(offsets), np.inf)))
            margin = abs(offsets[other]) - abs(offsets[chosen])
            challenger = (float(margin), eligible[other][:2])
    else:
        order = np.argsort(-strength, kind="stable")
        pairs = strength[order[1:]] >= 0.5 * strength[order[:-1]]
        if pairs.any():
            rank = np.flatnonzero(pairs)[0]
            distance = float(abs(offsets[order[rank]] - offsets[order[rank + 1]]))
    return picked, distance, separation, challenger


def _fit_distances(t, pts, fit):
    """仮フィットへの距離 [px]。 / Distances to the provisional fit in pixels."""
    if t == "line":
        angle = np.radians(fit["angle_deg"])
        return np.abs((pts - [fit["row1"], fit["col1"]]) @ [np.cos(angle), -np.sin(angle)])
    row, col = fit["row"], fit["col"]
    if t == "circle":
        return np.abs(np.hypot(pts[:, 0] - row, pts[:, 1] - col) - fit["radius"])
    phi = fit["phi"]
    if t == "ellipse":
        return np.sqrt(_ellipse_distance2(pts, row, col, phi, fit["ra"], fit["rb"]))
    from measure import _rectangle_distances
    return np.abs(_rectangle_distances(pts[:, ::-1], [col, row], [np.cos(phi), np.sin(phi)],
                                       fit["l1"], fit["l2"]))


def _fit_linearization(t, pts, fit):
    """符号付き法線残差と形状変化のヤコビアン。 / Signed normal residuals and shape Jacobian."""
    if t == "line":
        direction = np.array([fit["row2"] - fit["row1"], fit["col2"] - fit["col1"]])
        direction /= np.linalg.norm(direction)
        normal = direction[::-1] * [1, -1]
        centred = pts - pts.mean(axis=0)
        along, residual = centred @ direction, centred @ normal
        ends = [along.argmin(), along.argmax()]
        # 当てはめの法線位置と角度から射影された端点へ伝播する。
        # Propagate the normal intercept and rotation to the projected endpoints.
        endpoint_rotation = along[ends, None] * normal + residual[ends, None] * direction
        report = np.column_stack([np.tile(normal, 2), endpoint_rotation.ravel()])
        report = np.vstack([report, [0., 1.]])
        jac = -np.column_stack([np.ones(len(pts)), along])
        return residual, jac, report, ("row1", "col1", "row2", "col2", "angle_rad"), {"angle_rad"}

    centred = pts - [fit["row"], fit["col"]]
    if t == "circle":
        radius = np.hypot(*centred.T)
        normal = np.divide(centred, radius[:, None], out=np.zeros_like(centred), where=radius[:, None] > 0)
        return radius - fit["radius"], -np.column_stack([normal, np.ones(len(pts))]), np.eye(3), fit, set()

    phi = fit["phi"]
    sa, ca = np.sin(phi), np.cos(phi)
    x = centred @ [sa, ca]
    y = centred @ [ca, -sa]
    if t == "ellipse":
        a, b = fit["ra"], fit["rb"]
        angle = np.arctan2(y / b, x / a)
        u, v = np.cos(angle), np.sin(angle)
        length = np.hypot(u / a, v / b)
        nx, ny = (u / a) / length, (v / b) / length
        # 対応する輪郭点での法線方向への変位。 / Normal displacement at the corresponding contour point.
        residual = (x - a * u) * nx + (y - b * v) * ny
        rotation = a * u * ny - b * v * nx
        size_x, size_y = nx * u, ny * v
    else:
        from measure import _rectangle_boundary_distance
        qx, qy = np.abs(x) - fit["l1"], np.abs(y) - fit["l2"]
        outside_x, outside_y = np.maximum(qx, 0.), np.maximum(qy, 0.)
        length = np.hypot(outside_x, outside_y)
        size_x = np.divide(outside_x, length, out=(qx >= qy).astype(float), where=length > 0.)
        size_y = np.divide(outside_y, length, out=(qx < qy).astype(float), where=length > 0.)
        nx, ny = size_x * np.sign(x), size_y * np.sign(y)
        residual = _rectangle_boundary_distance(qx, qy)
        rotation = x * ny - y * nx
    jac = -np.column_stack([nx * sa + ny * ca, nx * ca - ny * sa, rotation, size_x, size_y])
    return residual, jac, np.eye(5), fit, {"phi"}


def _fit_uncertainty(t, pts, fit, limit_px, limit_rad, *, noise=None):
    """残差の自由度で雑音を推定して伝播。 / Estimate and propagate degrees-of-freedom corrected noise."""
    residual, jac, report, keys, angles = _fit_linearization(t, pts, fit)
    # 角度の列を形状の大きさで無次元化してから階数を判定。
    # Scale angular derivatives by the object size before checking numerical rank.
    scales = np.ones(jac.shape[1])
    if angles:
        angle_col = 1 if t == "line" else 2
        scales[angle_col] = max(1., np.linalg.norm(pts - pts.mean(axis=0), axis=1).max())
        if t != "line":
            scales[angle_col] = max(scales[angle_col], fit["ra" if t == "ellipse" else "l1"])
    _, singular, vectors = np.linalg.svd(jac / scales, full_matrices=False)
    resolved = singular > np.finfo(float).eps * max(jac.shape) * singular[0]
    dof = len(pts) - jac.shape[1]
    if noise is None:
        noise = max(_EDGE_NOISE_FLOOR_PX, float(np.linalg.norm(residual) / np.sqrt(dof)) if dof > 0 else 0.)
    projected = (report / scales) @ vectors.T
    values = noise * np.linalg.norm(projected[:, resolved] / singular[resolved], axis=1)
    unobservable = np.linalg.norm(projected[:, ~resolved], axis=1) > (
        np.sqrt(np.finfo(float).eps) * np.linalg.norm(report / scales, axis=1))
    values[unobservable] = np.inf
    uncertainty = dict(zip(keys, map(float, values)))
    exceeded = [key for key in uncertainty if uncertainty[key] > (limit_rad if key in angles else limit_px)]
    reason = None
    if not resolved.all():
        reason = "rank-deficient fit Jacobian"
    elif exceeded:
        reason = "uncertainty exceeds limit for " + ", ".join(exceeded)
    return uncertainty, noise, reason


def _used_coverage(t, used, count):
    """採用測定線の角度または辺の内訳。 / Angular or side coverage of accepted probes."""
    if t in ("circle", "ellipse"):
        # 最大欠落区間を除く。 / Remove the largest circular gap.
        span = (count - np.diff(used, append=used[0] + count).max()) * (2 * np.pi / count) if len(used) else 0.
        return {"angular_span_rad": float(span)}
    if t == "rect":
        return {"side_point_counts": np.bincount(4 * used // count, minlength=4).tolist()}
    return {}


def _near_ties(challengers, noise):
    """雑音の範囲で並ぶ別の縁。 / Rival edges tied within the noise."""
    return [(i, point) for i, (margin, point) in challengers.items() if margin <= 2 * np.sqrt(2.) * noise]


def _ambiguity_warning(t, p, pts, sides, fit, challengers, noise, limit_px, limit_rad, rectangle_tukey):
    """同程度の近接候補で寸法が変わるか検査。 / Test if near-tied rivals materially change the fit."""
    # 独立な二つの位置誤差の差に対して標準偏差二つ分。
    # Use two standard deviations of the difference between two independent edge positions.
    near_ties = _near_ties(challengers, noise)
    if not near_ties:
        return False
    alternative = pts.copy()
    for i, point in near_ties:
        alternative[i] = point
    try:
        other, _ = _fit(t, alternative, p, sides, rectangle_tukey=rectangle_tukey)
    except (ValueError, np.linalg.LinAlgError):
        return False
    if t == "line":
        # 点の順番に依存しないよう端点を対応させる。 / Match endpoints regardless of their ordering.
        ends = np.array([fit[k] for k in ("row1", "col1", "row2", "col2")]).reshape(2, 2)
        other_ends = np.array([other[k] for k in ("row1", "col1", "row2", "col2")]).reshape(2, 2)
        displacement = min(np.abs(ends - other_ends).max(), np.abs(ends - other_ends[::-1]).max())
        angle = np.radians(other["angle_deg"] - fit["angle_deg"])
    else:
        displacement = max(abs(other[k] - fit[k]) for k in fit if k != "phi")
        angle = other.get("phi", 0.) - fit.get("phi", 0.)
    return bool(displacement > limit_px or abs((angle + np.pi / 2) % np.pi - np.pi / 2) > limit_rad)


def _selected_model_objects(model):
    """モデルの形状と標本数を検証。 / Validate model geometry and probe counts."""
    if not isinstance(model, dict) or not isinstance(model.get("objects"), list):
        raise ValueError("model must be a metrology model with an objects list")
    for i, obj in enumerate(model["objects"]):
        kind = obj.get("type") if isinstance(obj, dict) else None
        if not isinstance(kind, str) or kind not in _SAMPLERS:
            raise ValueError(f"model object {i} has an unknown type: {kind!r}")
        n = obj.get("n")
        if isinstance(n, bool) or not isinstance(n, Integral) or n <= 0:
            raise ValueError(f"model object {i} n must be a positive integer")
        p = np.asarray(obj.get("p"))
        size = {"line": 4, "circle": 3, "ellipse": 5, "rect": 5}[kind]
        if p.shape != (size,) or p.dtype.kind not in "iuf" or not np.isfinite(p).all():
            raise ValueError(f"model object {i} must have {size} finite real parameters")
        if (kind == "circle" and p[2] <= 0) or (kind in ("ellipse", "rect") and np.any(p[3:] <= 0)):
            raise ValueError(f"model object {i} must have positive radii or half-lengths")
        yield kind, tuple(float(value) for value in p), int(n)


def _selection_scalar(value, name, *, positive=False):
    """有限の数値オプションを検証。 / Validate a finite real numeric option."""
    op = "apply_metrology_model_select"
    if isinstance(value, np.bool_) or np.iscomplexobj(value):
        raise ValueError(f"{op}: {name} must be a real scalar")
    try:
        result = _real_scalar(value, name, op)
    except OverflowError as exc:
        raise ValueError(f"{op}: {name} must be finite") from exc
    if positive and result <= 0:
        raise ValueError(f"{op}: {name} must be positive")
    return result


def apply_metrology_model_select(model, image, measure_length=6.0, sigma=1.0, threshold=0.05, *,
                                 transition="all", select="nearest", angle_range=None, exclude_mask=None,
                                 outlier_tolerance=None, max_uncertainty_px=1.0, max_uncertainty_rad=0.05) -> list:
    """極性・位置・可視範囲で計測エッジを選び、採否の根拠を返す。

    Select metrology edges by polarity, position and visibility, and report the decisions.

    - ``model``: 計測モデル。 ``image``: 有限の実数グレー画像。
      A metrology model and a nonempty, finite, real 2-D grey image.
    - ``measure_length``: 正の探索半幅 [px]。 ``sigma``: 平滑化 σ [px]、0 は平滑化なし。
      ``threshold``: 最小絶対振幅 [グレー値]。 Positive search half-width, nonnegative
      Gaussian sigma (zero disables smoothing), and nonnegative absolute grey contrast.
    - ``transition``: ``all`` / ``positive``（暗から明）/ ``negative``（明から暗）。
      Positive means dark to light along the outward normal, or along
      ``(-Δcol, Δrow)`` for a line in (row, col) order. Reversing endpoints flips polarity.
    - ``select``: ``first`` / ``last`` は法線上の順、``strongest`` は絶対振幅、
      ``nearest``（既定、``None`` も同じ）は参照点からの絶対距離。同点は先頭。
      First/last order runs from negative to positive normal offset. Strongest uses
      absolute amplitude and nearest uses absolute offset. Ties go to the first.
      The default is nearest, and None also selects nearest.
    - ``angle_range``: (開始角, 正の角度幅) [rad]。全周まで指定可能。各円・楕円に適用。
      A (start, positive extent up to 2π) pair in radians, applied to each circle and ellipse.
      Lines and rectangles in the same model use their full probe sets. A nonempty model
      with no circle or ellipse cannot use this option.
      同じモデルの直線と矩形では全測定線を使う。非空モデルに円も楕円もなければ指定不可。
      Start inclusive, end exclusive, wraps across zero. Angles follow the
      circle from +col towards +row, or the ellipse's local parametric angle from +ra towards +rb.
    - ``exclude_mask``: 画像と同じ形の真偽値配列。True の参照点と候補を除外。
      補間にマスク画素を含む標本を除外し、残りで平滑化を正規化する。
      位置の計算に使う標本は平滑化重みの 90% 以上が必要。除外分による平滑値の変化は局所値域の 10% 以下。
      Image-shaped boolean mask. True excludes a probe by its reference pixel
      or an edge by its candidate pixel (nearest pixel, halves rounded up).
      A profile sample is invalid if any of its bilinear weight comes from a masked pixel.
      Smoothing is normalized over valid samples. Each sample used for peak localization must
      retain at least 90% of its smoothing weight, bounding the change of the smoothed value
      due to omission to 10% of its local intensity range. Position bias also depends on peak shape.
      Nearest skips a probe if a masked sample or a masked peak that passes the contrast
      and polarity filters is closer than the selected edge.
      採用候補より近い位置に無効標本、または振幅・極性条件を満たすマスク上のピークがあれば
      nearest はその測定線を捨てる。
    - ``outlier_tolerance``: 正の許容距離 [px]、省略時は除外なし。
      Positive pixel distance to the first fit. Drop points beyond it and refit once.
      Uses radial distance for an ellipse, perpendicular distance to the line,
      and distance to the circle or finite rectangle outline. A biased first fit
      can reject real edges. A rectangle needs points on all sides after clipping.
    - ``max_uncertainty_px``, ``max_uncertainty_rad``: 標準不確かさの正の上限、既定は 1 px と 0.05 rad。
      Positive standard uncertainty limits, defaulting to 1 px and 0.05 rad.

    各結果の ``params`` はフィット形状。座標・半径・半軸長・半辺長は px。
    In each result, ``params`` describes the fitted geometry. Coordinates, radii, semiaxes
    and half-side lengths are in px.

    - Line / 直線: ``row1,col1,row2,col2,angle_deg``。端点は採用点の射影範囲、角度は度。
      Endpoints are the extreme projections of the accepted points and angle_deg is in degrees.
      ``visible_span_px`` (result field / 結果のフィールド) is their separation, or None on failure.
      It describes visible coverage and can be shorter than the part. 隠れた端は復元しない。
    - Circle / 円: ``row,col,radius``。中心と半径。 Centre and radius.
    - Ellipse / 楕円: ``row,col,phi,ra,rb``。中心、長軸の向き、半軸長 (ra >= rb)。
      Centre, major-axis orientation and semiaxes (ra >= rb).
    - Rectangle / 矩形: ``row,col,phi,l1,l2``。中心、長辺の向き、半辺長 (l1 >= l2)。
      Centre, long-side orientation and half-side lengths (l1 >= l2). Each side needs support.

    角度は +col から +row へ増加し、phi は rad。rms はフィット残差 [px]。
    Angles increase from +col towards +row, with phi in rad. RMS is the fit residual in px.
    ``edge_points`` and ``centroid`` are in (row, col) px. ``amplitudes`` are signed and
    ``score`` is their mean absolute value, both in raw grey levels.
    採用点と重心は (行, 列) [px]、振幅と平均絶対振幅 score は生のグレー値。

    ``standard_uncertainty`` は各パラメータの局所的な標準不確かさ [px, rad]。
    直線の角度は ``angle_rad`` に格納。採用点の独立な法線方向誤差を仮定し、ヤコビアンで伝播する。
    ``point_noise_px`` は自由度補正した残差散布と 0.1 px の大きい方。自由度がゼロなら 0.1 px。
    ``standard_uncertainty`` gives one standard deviation per fitted parameter in px or rad,
    with ``angle_rad`` for the line angle. The local fit Jacobian propagates independent
    normal position noise. ``point_noise_px`` is the larger of 0.1 px and the norm of
    signed normal residuals divided by the square root of the residual degrees of freedom.
    At zero residual degrees of freedom it uses the floor alone. Line endpoint uncertainties
    describe the fitted projections conditional on the observed points and visible span.
    ``point_count`` counts final points. ``angular_span_rad`` is the smallest taught probe arc
    containing those points. ``side_point_counts`` gives the four taught rectangle side counts
    in probe order. ``well_determined`` requires full rank and uncertainties within the limits.
    For arcs, the same probes must also constrain the taught curve at the estimated noise.
    An arc fit can shrink to a small curve whose local Jacobian overstates the leverage.
    ``determination_reason`` gives the reason when false, including on a finite fit. A failed fit
    has no uncertainty or point noise. Rank-deficient parameter uncertainties can be infinite.
    ``point_count`` は最終採用点数、``angular_span_rad`` は採用測定線を含む最小の参照円弧、
    ``side_point_counts`` は参照矩形の測定順の辺別点数。フルランクで不確かさが上限内なら
    ``well_determined`` は True。False の理由は ``determination_reason`` に入る。
    円弧では同じ採用測定線と雑音で参照形状も検査し、縮んだフィットによる過信を防ぐ。
    フィット失敗時の不確かさと雑音は None。階数不足で決まらない成分の不確かさは無限大。

    ``used_sample_indices`` は採用点の標本番号、``dropped_points`` は棄却記録。
    ``used_sample_indices`` indexes the accepted probes. Each ``dropped_points`` record has
    ``sample_index``, ``reference``, ``point``, ``amplitude`` and ``reason``. An unmeasured
    probe has None for point and amplitude. Reasons are ``outside_angle_range``,
    ``excluded_mask``, ``masked_nearer_edge``, ``no_edge``, ``below_threshold``, ``wrong_transition``,
    ``not_selected`` and ``outlier`` (includes ``residual`` in px).

    ``ambiguity_share`` は走査した測定線のうち、閾値・極性を満たし振幅が同程度の候補対がある割合。
    ``second_candidate_distance_px`` はその間隔の中央値 [px]。該当なしは None。
    ``ambiguity_share`` is the fraction of scanned probes with a pair of eligible candidates
    whose weaker contrast is at least half the stronger one. A probe rejected by angle or
    reference mask is outside the denominator. An empty scan has share zero.
    ``second_candidate_distance_px`` is the median separation in px, or None. It uses the
    closest similar rival to the selected edge when present, otherwise the strongest similar pair.
    ``ambiguity_warning`` is for nearest selection. Among the final probes, replace the selected
    peak by the comparable rival closest to the reference when their absolute reference distances
    differ by at most twice sqrt(2) times point_noise_px. Warn if refitting those replacements
    changes a reported dimension by more than the corresponding px or rad limit.
    ``ambiguity_warning`` は nearest 用。採用点について、参照点までの距離の差が
    点雑音の 2√2 倍以内の同程度の候補に替えて再フィットし、寸法差が上限を超えれば True。
    A small RMS measures agreement with the chosen edge and can occur on the wrong rim.
    RMS が小さくても別の縁を選んでいる場合がある。

    エッジ間隔が平滑化 sigma の約4倍未満では、ピークがずれたり融合したりする。
    Edges closer than about four times the smoothing sigma can bias or merge peaks.
    ``edge_resolution`` reports sigma_px, caution_below_sigma_ratio, and the closest resolved
    candidate gap in px (closest_candidate_gap_px, or None). A merged edge can hide a rival.
    Blended or confidently selected wrong rims can bias the result without triggering either flag.
    融合した縁や明瞭な別の縁によるバイアスは、両方のフラグをすり抜けることがある。
    Optical blur, sampling and contrast also affect resolution, including at sigma=0.
    分離できない候補は報告できず、sigma=0 でも光学ぼけ・標本間隔・コントラストの影響を受ける。
    Very large local intensity ranges can exceed float64 contrast precision after integer centring.
    整数の局所オフセットを除去しても、局所ダイナミックレンジが大きい場合は float64 の精度に制約される。
    不正入力は ValueError、フィット失敗は params=None と error。
    Invalid inputs raise ValueError. Fit failures return params=None, rms=inf and error.
    If the first fit fails, no residual clipping is attempted.

    例 / Example:
        See ``examples/example_metrology_select.py`` for a circle with a hidden arc.

    ``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
    ``reasons`` lists why an answer is undecided and is empty when nothing is left open.
    ``fullseye.explain_result(result, lang="en")`` puts it into words.
    """
    half = _selection_scalar(measure_length, "measure_length", positive=True)
    sigma = _selection_scalar(sigma, "sigma")
    threshold = _selection_scalar(threshold, "threshold")
    if sigma < 0 or threshold < 0:
        raise ValueError("sigma and threshold must be nonnegative")
    if not isinstance(transition, str) or transition not in ("all", "positive", "negative"):
        raise ValueError("transition must be 'all', 'positive' or 'negative'")
    if select is not None and (not isinstance(select, str) or select not in ("first", "last", "strongest", "nearest")):
        raise ValueError("select must be None, 'first', 'last', 'strongest' or 'nearest'")
    if select is None:
        select = "nearest"
    if angle_range is not None:
        if not isinstance(angle_range, (tuple, list, np.ndarray)) or np.shape(angle_range) != (2,):
            raise ValueError("angle_range must be a (start, extent) pair in radians")
        start = _selection_scalar(angle_range[0], "angle_range start")
        extent = _selection_scalar(angle_range[1], "angle_range extent", positive=True)
        raw_extent = angle_range[1]
        if isinstance(raw_extent, np.floating) and raw_extent == type(raw_extent)(2 * np.pi):
            extent = 2 * np.pi
        if extent > 2 * np.pi:
            raise ValueError("angle_range extent must be at most 2*pi")
        angle_range = (start % (2 * np.pi), extent)
    if outlier_tolerance is not None:
        outlier_tolerance = _selection_scalar(outlier_tolerance, "outlier_tolerance", positive=True)
    limit_px = _selection_scalar(max_uncertainty_px, "max_uncertainty_px", positive=True)
    limit_rad = _selection_scalar(max_uncertainty_rad, "max_uncertainty_rad", positive=True)
    img = np.asarray(image)
    if img.ndim != 2 or not img.size or img.dtype.kind not in "biuf":
        raise ValueError("image must be a nonempty real 2-D array")
    if img.dtype.kind not in "iu" or img.dtype.itemsize < 8:
        img = img.astype(np.float64, copy=False)
    if not np.isfinite(img).all():
        raise ValueError("image must contain only finite values")
    if exclude_mask is not None:
        exclude_mask = np.asarray(exclude_mask)
        if exclude_mask.shape != img.shape or exclude_mask.dtype != bool:
            raise ValueError("exclude_mask must be a boolean array with the image shape")
        if not exclude_mask.any():
            exclude_mask = None
    objects = list(_selected_model_objects(model))
    if angle_range is not None and objects and not any(t in ("circle", "ellipse") for t, _, _ in objects):
        raise ValueError("angle_range requires at least one circle or ellipse in the model")
    return [_select_object(t, p, n, img, half, sigma, threshold, transition, select,
                           angle_range, exclude_mask, outlier_tolerance, limit_px, limit_rad) for t, p, n in objects]


_DROP_CODES = {"no_edge": "no_edge", "below_threshold": "low_contrast", "wrong_transition": "wrong_direction",
               "excluded_mask": "masked", "masked_nearer_edge": "masked"}
_LEAST_POINTS = {"line": 2, "circle": 3, "ellipse": 5, "rect": 5}


def _selection_reasons(t, result, probes, short_reference, limits, threshold):
    """決まらなかった寸法と縁の選び方の理由。 / Reasons for an undecided size or choice of edge."""
    found = []
    if not result["well_determined"]:
        about = "well_determined"
        have = result["point_count"]
        if result["params"] is None:
            need = _LEAST_POINTS[t]
            if 0 < have < need:
                found.append(_reason("too_few_points", about, have=have, need=need))
            elif have or not any(row["reason"] in _DROP_CODES for row in result["dropped_points"]):
                found.append(_reason("fit_failed", about, have=have))
        elif short_reference:
            found.append(_reason("short_arc", about))
        else:
            uncertainty = result["standard_uncertainty"]
            exceeded = [(k, v, limits[k in ("phi", "angle_rad")]) for k, v in uncertainty.items()]
            exceeded = [(k, v, limit) for k, v, limit in exceeded if not v <= limit]
            fit = result["params"]
            if t == "ellipse" and [k for k, _, _ in exceeded] == ["phi"] and (
                    abs(fit["ra"] - fit["rb"]) <= 2 * (uncertainty["ra"] + uncertainty["rb"])):
                found.append(_reason("nearly_round", about, ra=float(fit["ra"]), rb=float(fit["rb"])))
            elif all(np.isfinite(v) for _, v, _ in exceeded):
                # 一周が見えていれば、範囲を広げても良くならない。 / A longer part cannot help once all sides are seen.
                seen = (min(result["side_point_counts"]) > 0 if t == "rect" else
                        result.get("angular_span_rad", 0.0) > 1.5 * np.pi)
                found += [_reason("uncertainty_from_noise" if seen else "uncertainty_too_large", about,
                                  name=k, measured=v, limit=float(limit)) for k, v, limit in exceeded]
            if not found:
                found.append(_reason("fit_failed", about, have=have))
        lost = {}
        for row in result["dropped_points"]:
            if row["reason"] in _DROP_CODES:
                lost.setdefault(_DROP_CODES[row["reason"]], []).append(row)
        extra = {"no_edge": {"total": probes}, "low_contrast": {"limit": float(threshold)}}
        found += [_reason(code, about, count=len(rows), where=rows[0]["reference"], **extra.get(code, {}))
                  for code, rows in lost.items()]
    if result["ambiguity_warning"]:
        found.append(_reason("rival_edge", "ambiguity_warning", count=result.pop("_near_ties")))
    result.pop("_near_ties", None)
    return found


def _select_object(t, p, n, img, half, sigma, threshold, transition, select, angle_range, mask, tolerance,
                   limit_px, limit_rad):
    """生きた測定線を走査して再フィット。 / Refit after scanning eligible probes."""
    ref, nrm = _SAMPLERS[t](p, n)
    if not (np.isfinite(ref).all() and np.isfinite(nrm).all()):
        raise ValueError("model geometry must produce finite probe coordinates and normals")
    eligible = np.ones(len(ref), dtype=bool)
    dropped = []

    def drop(i, why, edge=None, **extra):
        dropped.append({"sample_index": int(i), "reference": tuple(ref[i]),
                        "point": None if edge is None else tuple(edge[:2]),
                        "amplitude": None if edge is None else float(edge[2]), "reason": why, **extra})

    if angle_range is not None and t in ("circle", "ellipse"):
        start, extent = angle_range
        if extent < 2 * np.pi:
            angles = np.linspace(0., 2 * np.pi, n, endpoint=False)
            offsets = (angles - start) % (2 * np.pi)
            roundoff = min(4 * np.spacing(2 * np.pi), extent / 4)
            offsets = np.where(2 * np.pi - offsets <= roundoff, 0., offsets)
            eligible = offsets < extent - roundoff
            for i in np.flatnonzero(~eligible):
                drop(i, "outside_angle_range")
    if mask is not None:
        for i in np.flatnonzero(eligible):
            if _mask_hit(mask, ref[i]):
                eligible[i] = False
                drop(i, "excluded_mask")

    edges_per_probe = _candidate_edges(img, ref[eligible], nrm[eligible], half, sigma, mask)
    used, found = [], []
    rivals, separations = [], []
    challengers = {}
    for i, (edges, mask_distance) in zip(np.flatnonzero(eligible), edges_per_probe):
        if not len(edges):
            drop(i, "no_edge")
            continue
        edge, rival, separation, challenger = _pick_candidate(
            edges, threshold, transition, select, mask, mask_distance, lambda why, candidate: drop(i, why, candidate))
        if rival is not None:
            rivals.append(rival)
        if separation is not None:
            separations.append(separation)
        if edge is not None:
            used.append(i)
            found.append(edge[:3])
        if challenger is not None:
            challengers[i] = challenger

    used = np.asarray(used, dtype=int)
    found = np.asarray(found).reshape(-1, 3)
    pts, amps = found[:, :2].copy(), found[:, 2].copy()
    side = 4 * used // len(ref) if len(ref) else used
    params, rms = None, float("inf")
    error = None
    try:
        params, rms = _fit(t, pts, p, side, rectangle_tukey=tolerance is None)
        if tolerance is not None:
            distances = _fit_distances(t, pts, params)
            keep = distances <= tolerance
            for j in np.flatnonzero(~keep):
                drop(used[j], "outlier", found[j], residual=float(distances[j]))
            if not keep.all():
                pts, amps, used, side = pts[keep], amps[keep], used[keep], side[keep]
                params, rms = _fit(t, pts, p, side, rectangle_tukey=False)
        if not (np.isfinite(rms) and all(np.isfinite(v) for v in params.values())):
            raise ValueError("fit returned non-finite parameters or residuals")
    except (ValueError, np.linalg.LinAlgError) as exc:
        params, rms, error = None, float("inf"), str(exc)
    result = _result(t, pts, amps)
    result.update(params=params, rms=rms, used_sample_indices=used, dropped_points=dropped)
    result["ambiguity_share"] = len(rivals) / max(1, np.count_nonzero(eligible))
    result["second_candidate_distance_px"] = float(np.median(rivals)) if rivals else None
    result["edge_resolution"] = {"sigma_px": sigma, "caution_below_sigma_ratio": 4.0,
                                 "closest_candidate_gap_px": min(separations, default=None)}
    uncertainty, noise, reason, warning = None, None, "fit failed", False
    short_reference = False
    if params is not None:
        try:
            uncertainty, noise, reason = _fit_uncertainty(t, pts, params, limit_px, limit_rad)
            if reason is None and t in ("circle", "ellipse"):
                # 短い円弧が小さな曲線に縮むと、局所のヤコビアンだけでは過信が生じる。
                # A short arc can collapse to a small curve with an overconfident local Jacobian.
                _, _, reference_reason = _fit_uncertainty(t, ref[used], dict(zip(params, p)), limit_px,
                                                          limit_rad, noise=noise)
                if reference_reason:
                    reason = "limited taught arc support: " + reference_reason
                    short_reference = True
        except np.linalg.LinAlgError:
            reason = "could not evaluate fit Jacobian"
            uncertainty = dict.fromkeys(("angle_rad" if k == "angle_deg" else k for k in params), float("inf"))
        if challengers and noise is not None:
            accepted = {j: challengers[i] for j, i in enumerate(used) if i in challengers}
            warning = _ambiguity_warning(t, p, pts, side, params, accepted, noise, limit_px, limit_rad, tolerance is None)
            result["_near_ties"] = len(_near_ties(accepted, noise))
    result.update(standard_uncertainty=uncertainty, point_noise_px=noise, point_count=len(pts),
                  well_determined=reason is None, determination_reason=reason, ambiguity_warning=warning,
                  **_used_coverage(t, used, len(ref)))
    if t == "line":
        result["visible_span_px"] = None if params is None else float(
            np.hypot(params["row2"] - params["row1"], params["col2"] - params["col1"]))
    if error is not None:
        result["error"] = error
    result["reasons"] = _selection_reasons(t, result, len(ref), short_reference, (limit_px, limit_rad), threshold)
    return result


def align_metrology_model(model, drow=0.0, dcol=0.0) -> dict:
    """計測モデルの全オブジェクトを平行移動して整列(align_metrology_model)。

    全オブジェクトの位置に ``(drow, dcol)`` [px] を足した **新しいモデル** を返す
    (入力の dict は書き換えない)。``line`` は両端点 ``(row1, col1)``・``(row2, col2)``
    が動き、``circle`` / ``rect`` / ``ellipse`` は中心 ``(row, col)`` が動く。半径・
    半辺長・``phi``・``n`` は変えない ―― **回転とスケールは扱わない**。

    - ``drow``, ``dcol``: 変位 [px]。既定 0(写しを作るだけになる)。
    - 型は検証しない。``add_metrology_object_generic`` で積んだ未知型は
      ``params[0]``/``params[1]`` を row/col とみなして動かす。
    - 返り値: ``{"objects": [...]}``(``metrologymodel`` 型)。

    典型例: 形状マッチングや基準マークの検出で得た位置ずれをここで
    モデルに反映し、``apply_metrology_model`` を掛ける。傾いたワークには使えない
    (参照形状の法線が実物の法線からずれ、探索半幅 ``measure_length`` の外に出る)。

    空の入力(``model`` が空の dict)は ValueError。
    """
    if isinstance(model, dict) and len(model) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("align_metrology_model: model is empty — pass a non-empty dict")
    out = {"objects": []}
    for obj in model["objects"]:
        p = list(obj["p"])
        p[0] += drow
        p[1] += dcol
        if obj["type"] == "line":                            # 両端点を動かす
            p[2] += drow
            p[3] += dcol
        out["objects"].append({**obj, "p": tuple(p)})
    return out
