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

import native_kernels
import numpy as np
from lazy_scipy import lazy_attribute, ndimage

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


def _edge_amplitudes(smooth, grad, mag, rows, peaks, limits=None):
    """勾配ローブの灰色差。 / Signed grey-level differences across the gradient lobes."""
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
    return np.where(hi > lo, smooth[rows, hi] - smooth[rows, lo], top)


def _border_profiles(start, end, shape):
    """画素の範囲を出るプロファイル。 / Profiles whose support crosses the sensor border."""
    last = np.asarray(shape)[:, None] - 1
    return ((np.minimum(start, end) < 0) | (np.maximum(start, end) > last)).any(axis=0)


def _edges_on_profiles(img, refs, normals, half, sigma):
    """探索幅と微分の支持幅を分ける。 / Search positions inside the window using full derivative support."""
    batch = 256
    if len(refs) > batch:
        return np.concatenate([_edges_on_profiles(img, refs[i:i + batch], normals[i:i + batch], half, sigma)
                               for i in range(0, len(refs), batch)])
    k = int(np.ceil(half))
    if k <= 0:
        return np.full((len(refs), 3), np.nan)
    radius = int(4.0 * sigma + 0.5) if sigma > 0 else 0
    pad = radius + 2
    ts = np.arange(-k - pad, k + pad + 1, dtype=float)
    rc = (refs[:, :, None] + ts * normals[:, :, None]).transpose(1, 0, 2)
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
        first_real = np.zeros(len(refs), dtype=int)
        last_real = np.full(len(refs), len(ts) - 1)
        first_real[clipped], last_real[clipped] = first, last
        limits = first_real, last_real
    legacy = profiles[:, pad:-pad]
    if sigma > 0:
        smooth = gaussian_filter1d(profiles, sigma, axis=1, mode="nearest")
        legacy = gaussian_filter1d(legacy, sigma, axis=1, mode="nearest")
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
        level = top[clipped]
        left_drop, right_drop = level - before[clipped], level - after[clipped]
        tol = 8 * np.finfo(float).eps * np.abs(profiles[clipped]).max(axis=1, keepdims=True)
        stop = len(ts) - pad
        left_bend = (left_drop > tol) | ((np.abs(left_drop) <= tol) & (right_drop > tol)
                                        & (level - mag[clipped, pad - 2:stop - 2] > tol))
        right_bend = (right_drop > tol) | ((np.abs(right_drop) <= tol) & (left_drop > tol)
                                          & (level - mag[clipped, pad + 2:stop + 2] > tol))
        index = np.arange(pad, stop)
        valid[clipped] &= left_bend & right_bend & (index > first[:, None]) & (index < last[:, None])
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
    strength = np.where(valid, top, 0.0)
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


def _fit(t, pts, ref, side):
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
        # 幾何 RMS(代数残差でなく、楕円中心からの半径方向距離)
        ca, sa = np.cos(phi), np.sin(phi)
        d = pts - np.array([f["cy"], f["cx"]])
        x = d[:, 1] * ca + d[:, 0] * sa
        y = -d[:, 1] * sa + d[:, 0] * ca
        ang = np.arctan2(y / f["rb"], x / f["ra"])
        ex, ey = f["ra"] * np.cos(ang), f["rb"] * np.sin(ang)
        rms = float(np.sqrt(np.mean((x - ex) ** 2 + (y - ey) ** 2)))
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
        if len(pts) >= 20:
            f = me.fit_rectangle2_lsq(pts, init=f)
        # rms は他の形状と同じく **全エッジ点** の残差(外れ値を隠さない)。
        th = np.radians(f["angle_deg"])
        rms = me._rectangle_rms(pts[:, ::-1], np.array([f["cx"], f["cy"]]),
                                np.array([np.cos(th), np.sin(th)]), f["l1"], f["l2"])
        return {"row": f["cy"], "col": f["cx"], "phi": float(th),
                "l1": f["l1"], "l2": f["l2"]}, rms
    raise ValueError(f"unknown metrology object type {t!r}")


def apply_metrology_model(model, image, measure_length=6.0, sigma=1.0, threshold=0.05) -> list:
    """各計測オブジェクトの参照形状の法線に沿ってサブピクセルエッジを測り、形状を
    再フィットして結果を返す(apply_metrology_model)。

    ``measure_length`` = 法線方向の探索半幅 [px]、``sigma`` = プロファイル平滑化、
    ``threshold`` = 採用するエッジの最小グレー差(画像のグレー単位)。
    エッジは窓の中の標本で選び、窓の端のピークと灰色差は窓外の画素も使って確かめる。
    The window alone selects the edge. Samples beyond it resolve a peak at its end and complete the contrast.
    窓の端のエッジは、窓内に 4 割以上の強さの別のエッジがあれば採らない。
    An edge at the window end is refused beside another edge of at least 40 % of its strength.
    窓が画像の外へ出る所では、勾配のピークの両側に実際の画素の標本が必要。
    Where the window leaves the image, a gradient peak needs real samples on both sides.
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
        res = {"type": t, "edge_points": pts, "amplitudes": amps,
               "score": float(np.mean(np.abs(amps))) if len(amps) else 0.0,
               "centroid": pts.mean(0) if len(pts) else np.zeros(2),
               "params": None, "rms": float("inf")}
        try:
            res["params"], res["rms"] = _fit(t, pts, p, side)
        except ValueError as ex:
            res["error"] = str(ex)
        results.append(res)
    return results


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
