"""1D 測定(エッジ抽出)(HALCON "1D Measuring" chapter genuine, numpy).

測定線/測定弧に沿ってグレープロファイルを取り、微分でエッジ・エッジ対を抽出。
キャリパー計測の中核。image = 2D float(グレー値の単位は入力のまま: [0,1] でも
0..255 でもよく、``amplitude``/``threshold`` はその単位)。measure = プロファイル取得の
設定 dict(``gen_measure_rectangle2`` / ``gen_measure_arc`` が作る)。

規約(2026-09-02 改訂):
  * プロファイルのサンプル間隔は **1 px**(矩形は厳密に 1、弧は弧長を整数分割した
    ≈1 px、``measure["spacing"]``)。``pos`` はサンプル index(= 測定開始点からの
    距離 / spacing)、``dist`` = 開始点からの距離 [px]、``row``/``col`` = 画像座標。
  * ``amplitude`` は **エッジ両側のグレー差**(符号つき: 測定方向に明るくなる
    立ち上がりが正)。HALCON の Amplitude と同じ意味で、平滑化 ``sigma`` に依存
    しない(以前は平滑化勾配のピーク値=グレー差の ~0.3 倍・sigma 依存だった)。
    ``threshold`` はこの |グレー差| に対する下限。
  * 測定矩形の端にかかるエッジも落とさない(内部で測定線を両端に延長して
    サンプルし、矩形内 [-0.5, n-0.5] のエッジだけ返す)。
"""
from __future__ import annotations

from enum import IntEnum
from typing import NamedTuple

import numpy as np
from lazy_scipy import lazy_attribute, ndimage, special
from backend_safe import require_positive_finite

gaussian_filter1d = lazy_attribute("scipy.ndimage", "gaussian_filter1d")
map_coordinates = lazy_attribute("scipy.ndimage", "map_coordinates")


def gen_measure_rectangle2(row, col, phi, length1, length2, shape):
    """回転測定矩形(長軸 ``phi`` 方向に 1 px 間隔でプロファイルを取る)を定義
    (gen_measure_rectangle2)。サンプル数 n = max(2, round(2*length1)+1)、始点は
    中心から -(n-1)/2 px の位置。``length2`` は幅方向の平均化幅 [px]。

    ★長さの意味(2026-11-09 に実装へ合わせて明記。値は変えていない):
      * ``length1`` は**半長**(プロファイルは中心 ± length1)。HALCON の Length1 と同じ。
      * ``length2`` は**全幅**: ``measure_pos`` は法線方向の ``np.linspace(-w/2, w/2, max(2, w))``
        (``w = int(length2)``)の w 本を平均し、``w ≤ 1`` なら平均しない。HALCON の Length2 は
        **半高**(Half height of the rectangle、HALCON の reference)で、同じライブラリの
        ``gen_rectangle2_contour_xld`` も length2 を半幅(角が ±length2)として描く —— 同じ
        数字を渡すと、ここでは半分の幅しか平均しない。★HALCON の整数 offset −L2..+L2(2·L2+1 本)を
        そのまま作る length2 は無い: ``length2 = 2·L2 + 1`` を渡すと本数は 2·L2+1 だが、offset は
        ±(L2 + 0.5) の範囲に間隔 (2·L2+1)/(2·L2) で並ぶ(L2=2 → w=5 で −2.5, −1.25, 0, 1.25, 2.5)——
        整数でなく幅も 1 画素広い。辺が測定線に直交していれば平均の結果は近いが、幅方向に構造が
        あると別の矩形を測る。
      * w が偶数のとき標本は中心の行を通らない(w=2 は offset ±1 の 2 本だけ、w=4 は
        ±2, ±0.67)。中心を含めたいなら奇数の w。
    ★角の向き: プロファイルは ``(row + t·sin φ, col + t·cos φ)`` に進む。行が下向きの
    画像座標で φ を時計回りに数える(φ = +π/2 は画面の下向き)。HALCON の Phi は水平からの
    「数学的に正」の角(gen_rectangle2 の reference)で、行が下向きの画像では反時計回り
    (φ = π/2 は上向き)と読める —— 符号が逆。HALCON の Phi を移すなら ``phi = −Phi``
    (極性 positive/negative と並び順が HALCON と揃う)。★HALCON の実機での照合はしていない
    (reference の文言からの読み)。ライブラリ内では ``gen_rectangle2_contour_xld`` も同じ +sin
    で一貫している。
    """
    n = max(2, int(round(2.0 * float(length1))) + 1)
    t = np.arange(n, dtype=float) - (n - 1) / 2.0
    ca, sa = np.cos(phi), np.sin(phi)
    rows = row + t * sa
    cols = col + t * ca
    return {"type": "rect", "rows": rows, "cols": cols, "width": length2,
            "phi": phi, "shape": shape, "spacing": 1.0,
            "origin": (float(row), float(col)), "dir": (float(sa), float(ca)), "t": t}


def gen_measure_arc(center_row, center_col, radius, angle_start, angle_extent, width, shape):
    """測定弧(円周方向に ≈1 px 間隔でプロファイルを取る)を定義(gen_measure_arc)。
    サンプル数 n = round(|angle_extent|*radius)+1、``spacing`` = 弧長/(n-1)。

    弧上のサンプル点は ``row = center_row + radius sin(θ)``、
    ``col = center_col + radius cos(θ)``、``θ = angle_start + linspace(0, angle_extent, n)``。
    角度は **ラジアン**で、col 軸(x)から row 軸(画像下向き)へ回る向きが正。
    ``angle_extent`` が負なら逆回りに進み、``measure_pos`` の ``pos`` / ``dist`` は
    その進行方向に沿って数える。

    - ``radius``: [px]。``n = max(2, round(|angle_extent| * radius) + 1)`` なので、
      半径や角度幅が小さすぎるとサンプル 2 点・``spacing`` が弧長そのものになる。
      ``radius = 0`` は ``spacing = 0`` を返す(ここでは検証しない)。後段で微分する
      caller はこの退化ケースを自分で扱う。
    - ``width``: 幅方向(法線)の平均化幅 [px]。``int`` に切られ、1 以下なら平均なし。
    - ``shape``: 画像の ``(H, W)``。dict に保存されるだけで、範囲外は
      ``measure_pos`` 側が最近傍で外挿する(例外は出ない)。
    - 返り値: ``{"type": "arc", "rows", "cols", "width", "shape", "spacing", "center",
      "radius", "angles"}`` の dict(``measurehandle`` 型)。

    ``measure_pos`` / ``measure_pairs`` / ``fuzzy_measure_pairing`` に渡す。直線なら
    ``gen_measure_rectangle2``。位置決め後は ``translate_measure`` で動かす。
    """
    radius = require_positive_finite(radius, "radius", "gen_measure_arc", allow_zero=True)
    angle_extent = float(angle_extent)
    if not np.isfinite(angle_extent) or angle_extent == 0:
        raise ValueError("gen_measure_arc: angle_extent must be finite and non-zero")
    arclen = abs(angle_extent) * radius
    n = max(2, int(round(arclen)) + 1)
    ang = angle_start + np.linspace(0.0, angle_extent, n)
    rows = center_row + radius * np.sin(ang)
    cols = center_col + radius * np.cos(ang)
    return {"type": "arc", "rows": rows, "cols": cols, "width": width, "shape": shape,
            "spacing": arclen / (n - 1), "center": (float(center_row), float(center_col)),
            "radius": float(radius), "angles": ang}


def _extended_coords(measure, k):
    """測定線を両端に k サンプル延長した (rows, cols)。矩形/弧は幾何定義から、
    それ以外は端点の接線で線形外挿。"""
    rows = np.asarray(measure["rows"], float); cols = np.asarray(measure["cols"], float)
    if k <= 0:
        return rows, cols
    if measure.get("type") == "rect" and "origin" in measure:
        t = np.asarray(measure["t"], float)
        te = np.concatenate([t[0] - np.arange(k, 0, -1), t, t[-1] + np.arange(1, k + 1)])
        r0, c0 = measure["origin"]; sa, ca = measure["dir"]
        return r0 + te * sa, c0 + te * ca
    if measure.get("type") == "arc" and "center" in measure:
        ang = np.asarray(measure["angles"], float)
        d = ang[1] - ang[0]
        ae = np.concatenate([ang[0] - d * np.arange(k, 0, -1), ang, ang[-1] + d * np.arange(1, k + 1)])
        r0, c0 = measure["center"]; rad = measure["radius"]
        return r0 + rad * np.sin(ae), c0 + rad * np.cos(ae)
    d0 = np.array([rows[1] - rows[0], cols[1] - cols[0]])
    d1 = np.array([rows[-1] - rows[-2], cols[-1] - cols[-2]])
    pre = np.array([[rows[0], cols[0]] - d0 * j for j in range(k, 0, -1)])
    post = np.array([[rows[-1], cols[-1]] + d1 * j for j in range(1, k + 1)])
    ext = np.vstack([pre, np.column_stack([rows, cols]), post])
    return ext[:, 0], ext[:, 1]


def _profile(image, measure, pad=0):
    """測定線(両端を ``pad`` サンプル延長)に沿った幅方向平均つきグレープロファイル。"""
    im = np.asarray(image, float)
    if im.ndim != 2:
        raise ValueError(f"image must be 2-D, got shape {im.shape}")
    rows, cols = _extended_coords(measure, int(pad))
    w = int(measure.get("width", 1))
    if w <= 1:
        return ndimage.map_coordinates(im, [rows, cols], order=1, mode="nearest")
    # 幅方向(測定線の法線)に w サンプル平均
    dr = np.gradient(rows); dc = np.gradient(cols)
    norm = np.hypot(dr, dc) + 1e-12
    nr = -dc / norm; nc = dr / norm
    acc = np.zeros(len(rows))
    offs = np.linspace(-w / 2, w / 2, max(2, w))
    for o in offs:
        acc += ndimage.map_coordinates(im, [rows + nr * o, cols + nc * o], order=1, mode="nearest")
    return acc / len(offs)


def _lobe_amplitude(sm, ag, lo, hi):
    """勾配ローブ両端の差 / Grey difference across the lobe, including the peak plateau."""
    floor = 0.01 * ag[hi]
    while lo > 0 and floor < ag[lo - 1] < ag[lo]:
        lo -= 1
    while hi < len(ag) - 1 and floor < ag[hi + 1] < ag[hi]:
        hi += 1
    return float(sm[hi] - sm[lo])


def _edge_peaks(sm, spacing, threshold, *, floor=1e-12):
    """符号付き勾配ピークの補間 / Interpolate signed gradient peaks."""
    g = np.gradient(sm, spacing)
    ag = np.abs(g)
    peaks = np.flatnonzero((ag[1:-1] >= ag[:-2]) & (ag[1:-1] > ag[2:])
                           & (ag[1:-1] > floor)) + 1
    for i in peaks:
        lo = i
        while lo > 0 and g[lo - 1] == g[i]:
            lo -= 1
        amp = _lobe_amplitude(sm, ag, lo, i)
        if abs(amp) < threshold:
            continue
        if lo == i:
            den = ag[i - 1] - 2.0 * ag[i] + ag[i + 1]
            delta = 0.5 * (ag[i - 1] - ag[i + 1]) / den if abs(den) > floor else 0.0
            peak = i + float(np.clip(delta, -1.0, 1.0))
        else:
            peak = (lo + i) / 2.0
        yield peak, amp, g[i] > 0


def _check_measure_input(image, measure, sigma, op):
    """measure_pos 族の入力の門: 非有限の画素・負の sigma は拒否、画像の外の測定線は警告/拒否。"""
    im = np.asarray(image)
    if np.iscomplexobj(im):
        raise ValueError("%s: image must be real-valued; complex images are not supported" % op)
    if im.dtype.kind in "fc" and not np.isfinite(im).all():
        raise ValueError("%s: image has %d non-finite value(s) (nan/inf) — an edge next to one "
                         "vanishes without a sign; fill or mask them first"
                         % (op, int(np.count_nonzero(~np.isfinite(im)))))
    s = float(sigma)
    if not np.isfinite(s) or s < 0:
        raise ValueError("%s: sigma must be a finite number >= 0 (0 = no smoothing), got %r" % (op, sigma))
    if im.ndim == 2:
        H, W = im.shape
        r = np.asarray(measure["rows"], float)
        c = np.asarray(measure["cols"], float)
        out = (r < -0.5) | (r > H - 0.5) | (c < -0.5) | (c > W - 0.5)
        if out.all():
            raise ValueError("%s: the whole measure line lies outside the %dx%d image — nothing to "
                             "measure (the profile would be extrapolated)" % (op, H, W))
        if out.any():
            import warnings  # noqa: PLC0415
            warnings.warn("%s: %d of %d measure point(s) lie outside the %dx%d image; the profile "
                          "there is extrapolated from the nearest pixel" % (op, int(out.sum()), out.size, H, W),
                          RuntimeWarning, stacklevel=3)


def _measure_has_zero_extent(measure):
    """行列座標が同じ一点だけかを返す / Return whether all measure coordinates are one point."""
    rows = np.asarray(measure["rows"], dtype=float)
    cols = np.asarray(measure["cols"], dtype=float)
    return (
        rows.ndim == cols.ndim == 1
        and rows.size == cols.size
        and rows.size > 0
        and bool(np.isfinite(rows).all())
        and bool(np.isfinite(cols).all())
        and bool(np.all(rows == rows[0]))
        and bool(np.all(cols == cols[0]))
    )


def measure_pos(image, measure, sigma=1.0, threshold=0.1, transition="all"):
    """測定線上のエッジ位置(サブピクセル)と振幅を抽出(measure_pos)。

    各エッジ: ``pos``(サンプル index、矩形は始点からの px)/ ``dist``(始点からの
    距離 [px])/ ``row``, ``col`` / ``amplitude``(符号つきグレー差)/ ``polarity``
    ("positive" = 測定方向に明るくなる)。``threshold`` は |amplitude| の下限、
    ``transition`` は "all" / "positive" / "negative"。

    空の入力(``image`` が 0 要素)は ValueError。
    ★入力の門(2026-11-09): 非有限の画素(NaN/inf)を含む画像は ValueError(エッジの 1 画素先の
    NaN でエッジが黙って消え、遠くなら黙って通っていた)。``sigma < 0`` も ValueError
    (``sigma = 0`` は平滑化なし、負の値は黙って 0 と同じになっていた)。測定線の点
    (``rows``/``cols``)が画像の外 ``[-0.5, H-0.5] × [-0.5, W-0.5]`` に出ると RuntimeWarning
    (外は最近傍の外挿で、見えていない所を測っている)、全部が外なら ValueError(戻り値が
    list なので印は返せない)。負・非有限の ``spacing`` と、長さがあるのに ``spacing = 0``
    の測定線も ValueError。半径 0 の円弧のように座標が一点へ退化した ``spacing = 0`` の
    測定線は 1.2.9 互換で空 list を返す。
    同じ勾配の頂部が続く場合はその中央で測る / A flat gradient peak is located at its midpoint.
    """
    if (len(image) if isinstance(image, (list, tuple)) else np.asarray(image).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("measure_pos: image is empty — pass at least one element")
    _check_measure_input(image, measure, sigma, "measure_pos")
    n = len(measure["rows"])
    try:
        spacing = float(measure.get("spacing", 1.0))
    except (TypeError, ValueError) as exc:
        raise ValueError("measure_pos: measure spacing must be a positive finite number") from exc
    if spacing == 0.0 and _measure_has_zero_extent(measure):
        return []
    if not np.isfinite(spacing) or spacing <= 0.0:
        raise ValueError(
            f"measure_pos: measure spacing must be a positive finite number, got {spacing!r}"
        )
    k = int(np.ceil(3.0 * max(float(sigma), 0.0))) + 2
    prof = _profile(image, measure, pad=k)
    sm = ndimage.gaussian_filter1d(prof, sigma, mode="nearest") if sigma > 0 else prof
    rows_e, cols_e = _extended_coords(measure, k)
    idx_e = np.arange(len(rows_e), dtype=float)
    edges = []
    for pe, amp, rising in _edge_peaks(sm, spacing, threshold):
        pol = "positive" if rising else "negative"
        if transition != "all" and transition != pol:
            continue
        pos = pe - k
        if pos < -0.5 or pos > n - 0.5:                 # 測定範囲の外
            continue
        row = float(np.interp(pe, idx_e, rows_e)); col = float(np.interp(pe, idx_e, cols_e))
        edges.append({"pos": float(pos), "dist": float(pos * spacing), "row": row, "col": col,
                      "amplitude": amp, "polarity": pol})
    return edges


def measure_pairs(image, measure, sigma=1.0, threshold=0.1):
    """立ち上がり/立ち下がりエッジのペア(構造の幅)を抽出(measure_pairs)。
    ``first``/``second`` = 各エッジの ``pos``、``width`` = 幅 [px]、
    ``first_point``/``second_point`` = (row, col)。

    **失敗と信頼度は返さない**(対が無ければ空 list、危険域でも対を返す)。
    エッジ間距離 / PSF 幅が 3.09 を切ると幅は必ず大きい側へ偏り(2.06 で +2.43 px)、
    1.58 まで「対が見つかった」と答え続ける —— 実測と見張り方は
    ``docs/ops/measure1d/guides/subpixel_measuring.md`` の「落とし穴 2」。極性の
    順序も問わない(暗い構造の幅が返ることがある。同 §4)。単位は px なので、
    mm が要るときは ``table_px_to_mm`` / ``pixel_to_world`` に渡す。

    空の入力(``image`` が 0 要素)は ValueError。
    """
    if (len(image) if isinstance(image, (list, tuple)) else np.asarray(image).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("measure_pairs: image is empty — pass at least one element")
    edges = measure_pos(image, measure, sigma, threshold)
    spacing = float(measure.get("spacing", 1.0))
    pairs = []
    i = 0
    while i < len(edges) - 1:
        a = edges[i]; b = edges[i + 1]
        if a["polarity"] != b["polarity"]:
            pairs.append({"first": a["pos"], "second": b["pos"],
                          "width": (b["pos"] - a["pos"]) * spacing,
                          "first_point": (a["row"], a["col"]), "second_point": (b["row"], b["col"]),
                          "first_amplitude": a["amplitude"], "second_amplitude": b["amplitude"]})
            i += 2
        else:
            i += 1
    return pairs


def fuzzy_measure_pairing(image, measure, sigma=1.0, threshold=0.1, pair_size=None):
    """ファジィ基準(想定幅 pair_size)に最も合うエッジ対を選ぶ(fuzzy_measure_pairing)。

    手順: ``measure_pairs(image, measure, sigma, threshold)`` で極性の異なる隣接
    エッジの対を取り、各対に ``fuzzy_score = exp(-((width - pair_size) /
    (0.5 pair_size))^2)`` を付けて **スコア降順に並べ替える**。想定幅ちょうどで 1、
    幅が ``±0.5 pair_size`` ずれると ``e^-1`` ≈ 0.37。先頭要素が最も合う対。

    - ``image``: 2-D float(グレー値の単位は入力のまま)。
    - ``measure``: ``gen_measure_rectangle2`` / ``gen_measure_arc`` の dict。
    - ``sigma``: プロファイルの平滑化 σ [サンプル]。``threshold``: 採用するエッジの
      最小 |グレー差|(画像の単位)。
    - ``pair_size``: 想定幅 [px]。``None`` なら並べ替えもスコア付けもせず
      ``measure_pairs`` の結果(測定線に沿った順)をそのまま返す。0 や負は検証
      しない(0 だと分母が 1e-9 になり全対のスコアがほぼ 0 か 1 に潰れる)。
    - 返り値: 対の dict の list(``table`` 型)。各 dict は ``first`` / ``second``
      (サンプル index)、``width`` [px]、``first_point`` / ``second_point``
      (``(row, col)``)、``first_amplitude`` / ``second_amplitude``、``fuzzy_score``。
      対が 1 つも無ければ空 list(例外にはしない)。

    幅の下限・上限で切りたい場合はこの結果を ``width`` で自分でフィルタする
    (この op は順位付けだけで、閾での除外はしない)。

    空の入力(``image`` が 0 要素)は ValueError。
    """
    if (len(image) if isinstance(image, (list, tuple)) else np.asarray(image).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("fuzzy_measure_pairing: image is empty — pass at least one element")
    pairs = measure_pairs(image, measure, sigma, threshold)
    if pair_size is None or not pairs:
        return pairs
    for p in pairs:
        p["fuzzy_score"] = float(np.exp(-((p["width"] - pair_size) / (0.5 * pair_size + 1e-9)) ** 2))
    pairs.sort(key=lambda p: -p["fuzzy_score"])
    return pairs


def translate_measure(measure, drow, dcol):
    """測定オブジェクトを平行移動(translate_measure)。

    ``rows`` / ``cols`` に ``(drow, dcol)`` [px] を足した **浅い複製** を返す(入力の
    dict は変えない)。``gen_measure_rectangle2`` の ``origin`` と ``gen_measure_arc``
    の ``center`` も同じだけ動かすので、両端延長(``_extended_coords``)の幾何が
    ずれない。``phi`` / ``dir`` / ``angles`` / ``radius`` / ``width`` / ``spacing`` は
    そのまま ―― **回転や半径変更はしない**。

    - ``measure``: ``gen_measure_rectangle2`` / ``gen_measure_arc`` の dict。
      ``rows`` / ``cols`` を持つ任意の dict でも動く(他キーは素通し)。
    - ``drow``, ``dcol``: 変位 [px]。小数可。
    - ``shape``(画像サイズ)は再検査しないので、画像外へ出しても例外は出ず、
      ``measure_pos`` が端の値で外挿するだけになる。
    - 返り値: 同じ構造の dict(``measurehandle`` 型)。

    典型: 位置合わせで得たワークのずれを測定線に反映してから ``measure_pos`` /
    ``measure_pairs`` を掛ける。傾きが変わる場合は ``gen_measure_rectangle2`` を
    新しい ``phi`` で作り直す。

    空の入力(``measure`` が空の dict)は ValueError。
    """
    if isinstance(measure, dict) and len(measure) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("translate_measure: measure is empty — pass a non-empty dict")
    m = dict(measure)
    m["rows"] = np.asarray(measure["rows"], float) + drow
    m["cols"] = np.asarray(measure["cols"], float) + dcol
    if "origin" in m:
        m["origin"] = (m["origin"][0] + drow, m["origin"][1] + dcol)
    if "center" in m:
        m["center"] = (m["center"][0] + drow, m["center"][1] + dcol)
    return m


# --------------------------------------------------------------------------- #
# 画素 → 実寸(2026-09-15)                                                      #
# --------------------------------------------------------------------------- #
# なぜ要るか: 文書だけを渡した AI が内径を測る導線を辿ると、``measure_pairs`` /
# ``apply_metrology_model`` で **px のまま終わっていた**。``op_find`` で calib /
# pixel_size / mm を当たっても該当が無く、4 層(fs. / fs.ledger. / fs.op. / op_find)
# 全部で「画素を mm にする op」は 0 本だった(annotate_scale_bar は描くだけ、
# sensor_diagonal_mm はセンサの物理寸法)。換算は 1 行の掛け算だが、**校正の取り方
# (既知寸法の的から mm/px を出す)とセットで op にしておく**ことに意味がある ——
# 「mm/px は必ず実測で決める」(``poc_crack_width`` の注記)を型連鎖の中に置ける。

def _real_scalar(x, name, op):
    """有限 float に落とす。文字列・bool・配列は受けない(表の列を取り違えた印なので)。"""
    if isinstance(x, (str, bytes, bool)) or np.ndim(x) != 0:
        raise ValueError("%s: %s must be a real scalar, got %r" % (op, name, type(x).__name__))
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a real scalar, got %r" % (op, name, type(x).__name__)) from None
    if not np.isfinite(v):
        raise ValueError("%s: %s must be finite, got %r" % (op, name, x))
    return v


def _finite_positive(x, name, op):
    v = _real_scalar(x, name, op)
    if v <= 0.0:
        raise ValueError("%s: %s must be > 0, got %r" % (op, name, x))
    return v


def _trim_width_skeleton(skeleton, band):
    """端の角への短い枝を刈る / Trim short spurs towards the corners of a band."""
    pixels = set(zip(*np.nonzero(skeleton)))
    graph = {p: set() for p in pixels}
    for r, c in pixels:
        for dr, dc in ((0, 1), (1, -1), (1, 0), (1, 1)):
            q = (r + dr, c + dc)
            if q not in pixels:
                continue
            # 角の斜め近道を除く / Omit diagonal shortcuts around an occupied corner.
            if dr and dc and ((r, c + dc) in pixels or (r + dr, c) in pixels):
                continue
            graph[r, c].add(q)
            graph[q].add((r, c))
    if any(len(neighbours) > 3 for neighbours in graph.values()):
        return np.zeros_like(skeleton)
    junctions = [p for p, neighbours in graph.items() if len(neighbours) == 3]
    if not junctions:
        return skeleton
    local_radius = ndimage.distance_transform_edt(np.pad(band, 1))[1:-1, 1:-1]
    remove = set()
    for end, neighbours in graph.items():
        if len(neighbours) != 1:
            continue
        branch = [end]
        p = next(iter(neighbours))
        while len(graph[p]) == 2:
            following = next(iter(graph[p] - {branch[-1]}))
            branch.append(p)
            p = following
        if len(graph[p]) == 3 and len(branch) <= 1.3 * local_radius[p]:
            remove.update(branch)
    if any(len(graph[p] - remove) > 2 for p in junctions):
        return np.zeros_like(skeleton)
    for p in remove:
        skeleton[p] = False
    return skeleton


def _find_width_path(im, polarity, min_contrast):
    """単一の帯の骨格をたどる / Trace the skeleton of a single segmented band."""
    from backends_auto import _link_chains, _skeletonize
    from numpy_twins import threshold_otsu

    empty = np.empty((0, 2))
    readable = np.isfinite(im)
    if not readable.any():
        return empty
    # マスクへのぼけを除く / Normalize smoothing by readable pixel weights.
    weight = ndimage.gaussian_filter(readable.astype(float), 0.8)
    sm = ndimage.gaussian_filter(np.where(readable, im, 0.0), 0.8) / np.where(weight > 0, weight, 1)
    values = sm[readable]
    if np.ptp(values) < min_contrast:
        return empty
    bright = sm > threshold_otsu(values)
    if polarity == "dark" or (polarity == "auto" and bright[readable].mean() > 0.5):
        bright = ~bright
    band = bright & readable
    _, count = ndimage.label(band, structure=np.ones((3, 3), bool))
    if count != 1:
        return empty
    skeleton = _trim_width_skeleton(_skeletonize(band), band)
    chains = _link_chains(skeleton, min_len=1)
    if len(chains) != 1 or len(chains[0]) < 3:
        return empty
    path = chains[0]
    if np.array_equal(path[0], path[-1]):
        smoothed = ndimage.gaussian_filter1d(path[:-1], 1.5, axis=0, mode="wrap")
        return np.vstack([smoothed, smoothed[0]])
    return ndimage.gaussian_filter1d(path, 1.5, axis=0, mode="nearest")


def _width_arc(path):
    """折れ線の弧長 / Arc length along the polyline."""
    dr, dc = np.diff(path, axis=0).T
    lengths = np.hypot(dr, dc)
    if (lengths == 0).any():
        raise ValueError("measure_curved_width: consecutive centerline points must be distinct")
    return np.r_[0., np.cumsum(lengths)]


def _width_distances(total, step):
    """出力の標本位置 / Output station distances."""
    if not np.isfinite(total) or not np.isfinite(total / step) or total / step > 1_000_000:
        raise ValueError("measure_curved_width: centerline and step must describe at most one million intervals")
    distance = step * np.arange(max(1, int(np.ceil(total / step))))
    return np.r_[distance[distance < total], total]


def _width_sections(path, arc, distance, closed, automatic):
    """折れ線上の評価点と右法線 / Polyline points and right-facing normals."""
    total = arc[-1]

    def points_at(d):
        return np.column_stack([np.interp(d, arc, axis) for axis in path.T])

    # 点間隔とは独立した接線窓 / The tangent window is independent of the output step.
    span = min(1.0, total / 4)
    if automatic:
        # 弧長で重み付き直線を当てはめる / Fit a local line to equally spaced arc samples.
        spread = min(8.0, total / 4)
        locations = distance[:, None] + spread * np.linspace(-1, 1, 9)
        sample = points_at((locations % total if closed else locations.clip(0, total)).ravel())
        sample = sample.reshape(len(distance), -1, 2)
        delta = np.einsum("j,ijk->ik", np.arange(-4., 5.), sample)
    else:
        before, after = distance - span, distance + span
        if closed:
            before, after = before % total, after % total
        delta = points_at(after) - points_at(before)
    norm = np.hypot(*delta.T)
    normals = np.column_stack([delta[:, 1], -delta[:, 0]]) / np.where(norm > 0, norm, 1)[:, None]
    return points_at(distance), normals


def _width_stations(path, step, closed, automatic):
    """折れ線の等間隔点と右法線 / Polyline stations and right-facing normals."""
    arc = _width_arc(path)
    distance = _width_distances(arc[-1], step)
    return distance, *_width_sections(path, arc, distance, closed, automatic)


class _WidthReason(IntEnum):
    VALID = 0
    NO_EDGE = 1
    AMBIGUOUS = 2
    HIDDEN = 3
    BORDER = 4
    DIRECTION = 5
    EDGE_DISCONTINUITY = 6
    BLUR = 7
    DIP = 8
    SHADING = 9
    CROSSING = 10
    TIGHT_BEND = 11


_WIDTH_SAMPLE = 0.25
_WIDTH_TRACK_STEP = 1.25
_WIDTH_EDGE_SMOOTH = 0.65
_WIDTH_BLUR_RATIO = 3.2
_WIDTH_LOCALIZATION_LIMIT = 1.0
_WIDTH_POOL_SIGMA = 3.3
_WIDTH_POOL_NOISE_REDUCTION = 0.58
_WIDTH_POWER_Z = float(special.ndtri(0.95))


def _width_noise(im):
    """平面照明を消す混合差分の MAD / Use mixed differences to cancel planar lighting in the noise estimate."""
    stride = max(1, int(np.ceil(np.sqrt(im.size / 65536))))
    diff = ((im[1::stride, 1::stride] - im[1::stride, :-1:stride])
            - (im[:-1:stride, 1::stride] - im[:-1:stride, :-1:stride]))
    readable = diff[np.isfinite(diff)]
    # 独立した4画素の差分の標準偏差は2倍 / Four independent pixels double the noise SD.
    return float(np.median(np.abs(readable)) / (2 * 0.67448975)) if readable.size else 0.


def _width_profiles(im, points, normals, offsets):
    """法線の輝度と画面端・マスクの区別 / Read the normal and distinguish border from mask."""
    coords = points.T[:, :, None] + normals.T[:, :, None] * offsets
    raw = ndimage.map_coordinates(im, coords, order=1, mode="constant", cval=np.nan)
    outside = ((coords[0] < 0) | (coords[0] > im.shape[0] - 1)
               | (coords[1] < 0) | (coords[1] > im.shape[1] - 1))
    missing = np.where(np.isfinite(raw), 0, np.where(outside, _WidthReason.BORDER, _WidthReason.HIDDEN))
    missing[~np.any(normals, axis=1)] = _WidthReason.DIRECTION
    return raw, missing


def _width_readable(raw, missing):
    """中心に連結した観測区間 / Keep the readable interval connected to the centre."""
    mid = raw.shape[1] // 2
    k = np.arange(raw.shape[1])
    first = np.max(np.where(missing[:, :mid], k[:mid], -1), axis=1, initial=-1) + 1
    last = np.min(np.where(missing[:, mid + 1:], k[mid + 1:], len(k)), axis=1, initial=len(k)) - 1
    inside = (k >= first[:, None]) & (k <= last[:, None]) & (missing[:, mid, None] == 0)
    return first, last, inside


def _width_candidates(raw, missing, offsets, polarity, min_contrast, noise, *, anchor=None):
    """外側の地と符号付きエッジで帯を選ぶ / Rank signed edge pairs by their transitions and outside levels."""
    n, size = raw.shape
    row = np.arange(n)
    k = np.arange(size)
    mid = size // 2
    if size < 13:
        reason = np.where(missing[:, mid], missing[:, mid], _WidthReason.NO_EDGE).astype(np.uint8)
        return np.full((n, 2), np.nan), np.full(n, np.nan), np.zeros(n), np.zeros(n), reason
    first, last, inside = _width_readable(raw, missing)
    positions = k.clip(first[:, None], last[:, None])
    filled = np.take_along_axis(np.where(np.isfinite(raw), raw, 0.), positions, axis=1)
    sm = ndimage.gaussian_filter1d(filled, _WIDTH_EDGE_SMOOTH / _WIDTH_SAMPLE, axis=1, mode="nearest")
    g = (sm[:, 2:] - sm[:, :-2]) / (2 * _WIDTH_SAMPLE)
    g = np.pad(g, ((0, 0), (1, 1)))
    # 段差の両側に台地を取る / Measure the shoulders on either side of each transition.
    shoulders = ndimage.uniform_filter1d(sm, 7, axis=1, mode="nearest")
    lower = np.take_along_axis(shoulders, np.maximum(positions - 8, first[:, None]), axis=1)
    upper = np.take_along_axis(shoulders, np.minimum(positions + 8, last[:, None]), axis=1)
    jump = upper - lower
    available = inside & (k >= first[:, None] + 6) & (k <= last[:, None] - 6)
    strength = np.full(n, -np.inf)
    reachable = np.full(n, 3.)
    blocked_left = np.zeros(n, bool)
    blocked_right = np.zeros(n, bool)
    pair = np.full((n, 2), np.nan)
    sigma = np.full(n, np.nan)
    quality = np.zeros(n)
    signs = np.zeros(n)
    # 輝度差の閾値は測った雑音と浮動小数点の精度 / Compare step evidence to noise and roundoff in intensity units.
    floor = np.maximum(1.7 * noise, np.max(np.abs(sm), axis=1) * (32 * np.finfo(float).eps))
    for sign in ((1, -1) if polarity == "auto" else (1 if polarity == "bright" else -1,)):
        signed = sign * g
        ups = (signed[:, 1:-1] >= signed[:, :-2]) & (signed[:, 1:-1] > signed[:, 2:])
        downs = (signed[:, 1:-1] <= signed[:, :-2]) & (signed[:, 1:-1] < signed[:, 2:])
        step = sign * jump
        lg = sign * (sm[:, mid, None] - lower)
        rg = sign * (sm[:, mid, None] - upper)
        left_ok = (available[:, 1:-1] & (k[1:-1] < mid) & ups & (signed[:, 1:-1] > 0)
                   & (step[:, 1:-1] > floor[:, None]) & (lg[:, 1:-1] >= min_contrast))
        right_ok = (available[:, 1:-1] & (k[1:-1] > mid) & downs & (signed[:, 1:-1] < 0)
                    & (-step[:, 1:-1] > floor[:, None]) & (rg[:, 1:-1] >= min_contrast))
        if anchor is not None:
            left_ok &= np.abs(offsets[1:-1] - anchor[:, :1]) <= 1.25
            right_ok &= np.abs(offsets[1:-1] - anchor[:, 1:]) <= 1.25
        has_left, has_right = left_ok.any(axis=1), right_ok.any(axis=1)
        blocked_left |= has_right & ~has_left
        blocked_right |= has_left & ~has_right
        scale = np.maximum(np.ptp(sm, axis=1), min_contrast)[:, None]
        left_score = np.where(left_ok, (lg / scale * step)[:, 1:-1], -np.inf)
        right_score = np.where(right_ok, (-rg / scale * step)[:, 1:-1], -np.inf)
        far = np.max(np.where(left_ok | right_ok, np.abs(offsets[1:-1]), 0.), axis=1)
        reachable = np.maximum(reachable, 1.5 + far / 3)
        take = min(3, size - 2)
        li = np.argpartition(left_score, -take, axis=1)[:, -take:] + 1
        ri = np.argpartition(right_score, -take, axis=1)[:, -take:] + 1
        widths = (ri[:, None, :] - li[:, :, None]) * _WIDTH_SAMPLE
        offset = (ri[:, None, :] + li[:, :, None] - 2 * mid) * _WIDTH_SAMPLE
        rank = left_score[row[:, None], li - 1][:, :, None] + right_score[row[:, None], ri - 1][:, None, :]
        # 緩い中心ずれは許容し、中心から大きく外れた対を除く / Allow a modest offset from the furnished centreline.
        rank /= 1. + 0.9 * np.abs(offset) / np.maximum(_WIDTH_SAMPLE, widths)
        rank[np.abs(offset) > np.maximum(1., 0.64 * widths)] = -np.inf
        best = rank.reshape(n, take * take).argmax(axis=1)
        value = rank.reshape(n, take * take)[row, best]
        use = value > strength
        ii = row[use]
        if not len(ii):
            continue
        lk, rk = li[ii, best[use] // take], ri[ii, best[use] % take]
        edge = np.column_stack((lk, rk))
        slopes = np.abs(g[ii[:, None], edge])
        contrast = np.column_stack((lg[ii, lk], rg[ii, rk]))
        # ガウス段差では勾配頂点が A/(sqrt(2*pi)*sigma) / Gaussian step slope gives a starting blur scale.
        spread = np.min(contrast / (np.sqrt(2 * np.pi) * slopes), axis=1)
        sigma[ii] = np.sqrt(np.maximum(0.38**2, spread**2 - _WIDTH_EDGE_SMOOTH**2))
        # 外側の勾配の裾は帯の中央の光沢の影響を受けにくい / The outer slope shoulders are less affected by an internal highlight.
        wings = np.abs(g[ii[:, None], edge + np.array([-4, 4])]) / slopes
        wing_sigma = np.sqrt(np.maximum(0.38**2, -0.5 / np.log(wings.clip(0.01, 0.99)) - _WIDTH_EDGE_SMOOTH**2))
        sharp_pair = (wing_sigma.max(axis=1) < 1.05) & (offsets[rk] - offsets[lk] > 6.)
        sigma[ii[sharp_pair]] = np.minimum(sigma[ii[sharp_pair]], wing_sigma[sharp_pair].max(axis=1))
        previous, following = np.abs(g[ii[:, None], edge - 1]), np.abs(g[ii[:, None], edge + 1])
        denom = previous - 2 * slopes + following
        fraction = np.divide(0.5 * (previous - following), denom, out=np.zeros_like(denom), where=denom != 0)
        peaks = offsets[edge] + _WIDTH_SAMPLE * fraction.clip(-1., 1.)

        # 分離した縁は局所半値で補間 / Refine resolved edges at their local half height.
        ground = np.column_stack((lower[ii, lk], upper[ii, rk]))
        inner = np.column_stack((upper[ii, lk], lower[ii, rk]))
        indices = edge[:, :, None] + np.arange(-4, 5)
        orientation = np.array([sign, -sign])[None, :, None]
        level = 0.5 * (ground + inner)
        y = orientation * (sm[ii[:, None, None], indices] - level[:, :, None])
        crossings = (y[:, :, :-1] <= 0) & (y[:, :, 1:] > 0)
        nearest = np.argmin(np.where(crossings, np.abs(np.arange(-4, 4) + 0.5), np.inf), axis=2)
        j = nearest[:, :, None]
        a = np.take_along_axis(y, j, axis=2)[:, :, 0]
        b = np.take_along_axis(y, j + 1, axis=2)[:, :, 0]
        fraction = np.divide(a, b - a, out=np.zeros_like(a), where=b != a)
        half = offsets[edge + nearest - 4] - _WIDTH_SAMPLE * fraction
        resolved = crossings.any(axis=2) & ((peaks[:, 1] - peaks[:, 0]) >= 4.5)[:, None]
        pair[ii] = np.where(resolved, half, peaks)
        strength[ii] = value[use]
        signs[ii] = sign
        weak, strong = np.sort(np.abs(jump[ii[:, None], edge]), axis=1).T
        contrast = contrast.min(axis=1)
        quality[ii] = (weak / strong) * (contrast / (contrast + min_contrast))

    reason = np.full(n, _WidthReason.NO_EDGE, dtype=np.uint8)
    bad = ~np.isfinite(strength)
    # 観測範囲が片方で途切れたときはその理由を使う / Carry through the reason for a truncated section.
    missing_left = np.where(blocked_left | (-offsets[first] < reachable),
                            missing[row, np.maximum(first - 1, 0)], 0)
    missing_right = np.where(blocked_right | (offsets[last] < reachable),
                             missing[row, np.minimum(last + 1, size - 1)], 0)
    incomplete = np.maximum(missing_left, missing_right)
    reason[bad & (incomplete > 0)] = incomplete[bad & (incomplete > 0)]
    reason[~bad] = _WidthReason.VALID
    reason[missing[:, mid] > 0] = missing[missing[:, mid] > 0, mid]
    return pair, sigma, quality, signs, reason


def _width_band_model(x, slope_axis, params, exterior):
    """帯のぼけと局所照明の畳み込み / Convolve the band and optional localized illumination with a Gaussian."""
    base, slope, a, left, right, sigma = params[:, :6].T[:, :, None]
    z_l, z_r = (x - left) / sigma, (x - right) / sigma
    band = special.ndtr(z_l) - special.ndtr(z_r)
    prediction = base + slope * slope_axis + a * band
    p_l, p_r = np.exp(-0.5 * z_l**2) / np.sqrt(2 * np.pi), np.exp(-0.5 * z_r**2) / np.sqrt(2 * np.pi)
    j = [np.ones_like(x), slope_axis, band, -a * p_l / sigma, a * p_r / sigma,
         a * (z_r * p_r - z_l * p_l) / sigma]
    if params.shape[1] > 6:
        h, mu, spread = params[:, 6:].T[:, :, None]
        displacement = x - mu
        if exterior:
            # 外側の影は帯の境界で切れない / Model an exterior shadow as a smooth image-space lobe.
            z = displacement / spread
            illumination = np.exp(-0.5 * z**2)
            j.extend((illumination, h * illumination * z / spread, h * illumination * z**2 / spread))
        else:
            # ガウスの積を帯の内側で積分 / Integrate the product of the optical PSF and illumination over the band.
            s2, t2 = sigma**2, spread**2
            variance = s2 + t2
            z2 = displacement**2 / variance
            g = spread / np.sqrt(variance) * np.exp(-0.5 * z2)
            m = mu + displacement * t2 / variance
            v = sigma * spread / np.sqrt(variance)
            a_l, a_r = (m - left) / v, (m - right) / v
            cut = special.ndtr(a_l) - special.ndtr(a_r)
            illumination = g * cut
            q_l = np.exp(-0.5 * a_l**2) / np.sqrt(2 * np.pi)
            q_r = np.exp(-0.5 * a_r**2) / np.sqrt(2 * np.pi)
            dmu = (q_l - q_r) / v
            dv = a_r * q_r - a_l * q_l
            mix = 2 * displacement / variance**2
            j[3] -= h * g * q_l / v
            j[4] += h * g * q_r / v
            j[5] += h * g * (cut * (z2 - 1) * sigma / variance - dmu * mix * sigma * t2
                             + dv * (1 / sigma - sigma / variance))
            j.extend((illumination, h * g * (cut * displacement + dmu * s2) / variance,
                      h * g * (cut * (1 / spread + (z2 - 1) * spread / variance)
                               + dmu * mix * spread * s2 + dv * (1 / spread - spread / variance))))
        prediction += h * illumination
    return prediction, np.stack(j, axis=2)


def _fit_width_model(x, axis, y, present, params, lower, upper, iterations, *, exterior=False):
    """小さな減衰付き最小二乗問題をまとめて解く / Solve the small damped least-squares fits in a batch."""
    prediction, jac = _width_band_model(x, axis, params, exterior)
    residual = np.where(present, y - prediction, 0.)
    cost = np.sum(residual**2, axis=1)
    damping = np.full(len(x), 0.002)
    diagonal = np.arange(params.shape[1])
    for _ in range(iterations):
        transpose = (jac * present[:, :, None]).transpose(0, 2, 1)
        hessian = transpose @ jac
        hessian[:, diagonal, diagonal] *= 1. + damping[:, None]
        hessian[:, diagonal, diagonal] += 1e-6
        step = np.linalg.solve(hessian, transpose @ residual[:, :, None])[:, :, 0]
        magnitude = np.max(np.abs(step), axis=1)
        trial = (params + step / np.maximum(1., magnitude / 1.4)[:, None]).clip(lower, upper)
        fitted, trial_jac = _width_band_model(x, axis, trial, exterior)
        error = np.where(present, y - fitted, 0.)
        trial_cost = np.sum(error**2, axis=1)
        better = trial_cost < cost
        params[better] = trial[better]
        cost[better] = trial_cost[better]
        residual[better] = error[better]
        jac[better] = trial_jac[better]
        damping *= np.where(better, 0.5, 5.)
        if (magnitude < 0.001).all():
            break
    return params, residual, cost


def _fit_width_lighting(x, axis, y, present, p, residual, cost, lower, upper,
                         half, noise, roundoff, initial):
    """光沢、溝の片壁、外側の影を比較 / Compare localized highlights, recess walls and exterior shadows."""
    best, best_cost = p.copy(), cost.copy()
    alternative_width = p[:, 4] - p[:, 3]
    n = len(x)
    ambiguous = np.zeros(n, bool)
    r = ndimage.gaussian_filter1d(residual, 1.4, axis=1)
    k = np.arange(n)
    inside = np.abs(x) <= half[:, None] + 0.3
    beyond = (np.abs(x) >= half[:, None] + 0.8 * initial[:, None]) & present
    samples = present.sum(axis=1)
    for sign, exterior in ((1, False), (-1, False), (-1, True)):
        area = beyond if exterior else inside
        peak = np.argmax(np.where(area, sign * r, -np.inf), axis=1)
        spot = x[k, peak]
        # 複数の横断画素にわたる残差にだけ追加の自由度を使う / Reserve the extra parameters for residuals that span pixels.
        evidence = np.sum(np.where(area, np.maximum(0., sign * r)**2, 0.), axis=1)
        i = np.flatnonzero((sign * r[k, peak] > 0) & (evidence > 3 * noise**2 + samples * (0.2 * roundoff)**2))
        if not len(i):
            continue
        if exterior:
            side = np.sign(spot[i])
            l_mu = np.where(side < 0, np.min(x[i], axis=1), half[i])
            r_mu = np.where(side > 0, np.max(x[i], axis=1), -half[i])
            spread = np.maximum(2., 1.6 * initial[i])
            min_spread = 1.4 * initial[i]
            max_spread = np.maximum(4., 4. * initial[i])
        else:
            l_mu, r_mu = -half[i] - 1., half[i] + 1.
            spread = (half[i] / 2.8).clip(0.8, 3.2)
            min_spread = np.full(len(i), 0.5)
            max_spread = np.maximum(1., half[i] * 0.8)
        lo = np.column_stack((lower[i], np.full(len(i), -1. if sign < 0 else 0.), l_mu, min_spread))
        hi = np.column_stack((upper[i], np.full(len(i), 2. if sign > 0 else 0.), r_mu, max_spread))
        start = np.column_stack((p[i], 2. * r[i, peak[i]], spot[i], spread)).clip(lo, hi)
        fitted, _, error = _fit_width_model(x[i], axis[i], y[i], present[i], start, lo, hi, 23, exterior=exterior)
        improvement = 11 * noise[i]**2 + samples[i] * (0.2 * roundoff[i])**2
        wins = (cost[i] - error > improvement) & (error < best_cost[i])
        best[i[wins]] = fitted[wins, :6]
        best_cost[i[wins]] = error[wins]
        if not exterior:
            nearly_tied = (np.abs(error - cost[i]) <= improvement) & (np.abs(fitted[:, 6]) > 2 * noise[i])
            different = np.abs(fitted[:, 4] - fitted[:, 3] - alternative_width[i]) > 0.85
            ambiguous[i] |= nearly_tied & different
    return best, best_cost, ambiguous


def _width_band_fit(raw, offsets, edges, sigma, signs, noise):
    """ぼけで移動した縁を補正 / Correct edge locations where a blurred-band model explains the profile."""
    width = edges[:, 1] - edges[:, 0]
    narrow = width < 6.5
    use = np.flatnonzero(np.isfinite(width) & ((sigma > 1.05) | narrow | (width < 4.5 * sigma)))
    shading = np.zeros(len(raw), bool)
    unresolved = np.zeros(len(raw), bool)
    if not len(use):
        return shading, unresolved
    # 半画素標本で縁の周囲を解く / Fit the neighbourhood of the band at half-pixel spacing.
    mid = edges[use].mean(axis=1)
    half = 0.5 * width[use]
    initial = np.maximum(sigma[use], np.where(narrow[use], half * 0.55, 0.))
    margin = (4. * initial).clip(4., 12.)
    step = 2 * _WIDTH_SAMPLE
    reach = int(np.ceil(np.max(half + margin) / step))
    sample_indices = np.rint((mid - offsets[0]) / step).astype(int)[:, None] + np.arange(-reach, reach + 1)
    x = offsets[0] + step * sample_indices - mid[:, None]
    samples = signs[use, None] * raw[use[:, None], (2 * sample_indices).clip(0, len(offsets) - 1)]
    support = (np.abs(x) <= (half + margin)[:, None]) & np.isfinite(samples)
    support &= (sample_indices >= 0) & (2 * sample_indices < len(offsets))
    base = np.min(np.where(support, samples, np.inf), axis=1)
    amplitude = np.max(np.where(support, samples, -np.inf), axis=1) - base
    y = np.where(support, (samples - base[:, None]) / amplitude[:, None], 0.)
    axis = x / (half + 1)[:, None]
    movement = np.maximum(2.5, 1.65 * initial)
    lower = np.column_stack((-np.ones(len(use)), -np.ones(len(use)), np.full(len(use), 0.10),
                             -half - movement, np.maximum(0.15, half - movement), np.full(len(use), 0.30)))
    upper = np.column_stack((np.ones(len(use)), np.ones(len(use)), np.full(len(use), 6.),
                             np.minimum(-0.15, movement - half), half + movement, np.maximum(2., 2.5 * initial)))
    params = np.column_stack((np.zeros(len(use)), np.zeros(len(use)), np.ones(len(use)), -half, half, initial))
    params, residual, cost = _fit_width_model(x, axis, y, support, params, lower, upper, 12)
    count = support.sum(axis=1)
    rms = amplitude * np.sqrt(cost / count)
    # 線形補間の残差は局所曲率に比例 / The linear-interpolation remainder depends on local curvature.
    interpolation = amplitude * params[:, 2] / (32 * params[:, 5]**2)
    z = noise[use]
    structured = rms > np.hypot(0.72 * z, 0.4 * interpolation)
    # 狭い台地では照明と幅が競合しやすい / A short plateau can leave lighting and width confounded.
    plateau = (half < 2.45 * params[:, 5]) & (params[:, 5] > 1.15)
    nonuniform = np.flatnonzero((structured | plateau) & (half > 1.30 * initial) & (half >= 3.))
    changed = np.zeros(len(use), bool)
    if len(nonuniform):
        i = nonuniform
        fitted, least_cost, ambiguous = _fit_width_lighting(x[i], axis[i], y[i], support[i], params[i], residual[i], cost[i],
                                                           lower[i], upper[i], half[i], z[i] / amplitude[i],
                                                           interpolation[i] / amplitude[i], initial[i])
        changed[i] = ambiguous | (np.max(np.abs(params[i, 3:5] - fitted[:, 3:5]), axis=1) > 0.6)
        params[i] = fitted
        rms[i] = amplitude[i] * np.sqrt(least_cost / count[i])
        interpolation[i] = amplitude[i] * params[i, 2] / (32 * params[i, 5]**2)

    fit_sigma = params[:, 5]
    fit_edges = params[:, 3:5] + mid[:, None]
    good_fit = ((rms <= 1.35 * z + interpolation) & (fit_sigma >= 0.55)
                & (fit_edges[:, 0] < 0) & (fit_edges[:, 1] > 0))
    sharp = good_fit & (fit_sigma <= 1.12) & (np.max(np.abs(fit_edges - edges[use]), axis=1) < 0.7)
    edges[use[good_fit]] = fit_edges[good_fit]
    sigma[use[good_fit]] = fit_sigma[good_fit]
    # 縁を補正できなくても、分離の弱さが読み取れる場合がある / A fit can reveal poor separation even when its edges are uncertain.
    at_risk = ~good_fit & narrow[use] & (rms <= 2.5 * (z + interpolation))
    sigma[use[at_risk]] = np.maximum(sigma[use[at_risk]], fit_sigma[at_risk])
    fitted_slope = amplitude * params[:, 2] / (np.sqrt(2 * np.pi) * fit_sigma)
    tight = (fit_sigma > 1.35) & ((fit_edges[:, 1] - fit_edges[:, 0]) < 3.85 * fit_sigma)
    unstable_profile = rms > np.hypot(0.64 * z, 0.14 * fitted_slope)
    shading[use] = (changed & ~sharp) | (tight & unstable_profile) | (rms > np.hypot(0.82 * z, 0.17 * fitted_slope))
    # 幅とぼけの相関を含めて幅の位置誤差を見積もる / Include width/blur confounding in the localization estimate.
    i = np.flatnonzero((z > 0) & ((fit_edges[:, 1] - fit_edges[:, 0] < 4.7 * fit_sigma) | narrow[use]))
    if len(i):
        _, jac = _width_band_model(x[i], axis[i], params[i], False)
        jac *= support[i, :, None]
        information = jac.transpose(0, 2, 1) @ jac + 1e-8 * np.eye(6)
        direction = np.broadcast_to(np.array([0., 0., 0., -1., 1., 0.])[None, :, None], (len(i), 6, 1))
        projection = np.linalg.solve(information, direction)
        variance = np.sum(direction * projection, axis=(1, 2))
        # 半画素刻みの標本間には相関がある / Account for correlation between half-pixel samples.
        bound = 1.96 * z[i] * np.sqrt(2 * np.maximum(variance, 0.)) / amplitude[i]
        unresolved[use[i]] = bound > _WIDTH_LOCALIZATION_LIMIT
    return shading, unresolved


def _width_pooled(raw, sigma):
    """欠測に重みを与えず弧長方向に平滑化 / Pool neighbouring sections without giving weight to unreadable samples."""
    present = np.isfinite(raw)
    smoothed = ndimage.gaussian_filter1d(np.where(present, raw, 0.), sigma, axis=0, mode="nearest")
    weights = ndimage.gaussian_filter1d(present.astype(float), sigma, axis=0, mode="nearest")
    return np.divide(smoothed, weights, out=np.full_like(raw, np.nan), where=weights > 0)


def _width_noise_along(raw, noise):
    """局所の高周波雑音も測る / Also estimate local noise from second differences along the line."""
    if len(raw) < 3:
        return np.full(len(raw), noise)
    innovation = np.abs(raw[:-2] - 2 * raw[1:-1] + raw[2:])
    # 行ごとに広い法線区間の中央値 / The median over the normal rejects edge motion and sparse defects.
    finite = np.isfinite(innovation).sum(axis=1)
    sorted_values = np.sort(np.where(np.isfinite(innovation), innovation, np.inf), axis=1)
    local = sorted_values[np.arange(len(innovation)), finite // 2] / (0.67448975 * np.sqrt(6.))
    local[finite == 0] = noise
    local = np.r_[local[0], local, local[-1]]
    return np.maximum(noise, ndimage.median_filter(local, size=5, mode="nearest"))


def _width_profile(raw, pooled, noise):
    """縁の位置雑音の大きさに応じてプール / Pool more when noise would move the edge appreciably."""
    if pooled is None:
        return raw, noise.copy()
    delta = np.abs(raw[:, 4:] - raw[:, :-4])
    gradient = np.max(np.where(np.isfinite(delta), delta, 0.), axis=1, initial=0.)
    # 1画素の差と画像の雑音から位置の揺れを見積もる / One-pixel differences estimate positional jitter.
    fraction = np.divide(noise, 0.15 * gradient, out=np.zeros_like(noise), where=gradient > 0).clip(0., 1.)
    profile = raw + fraction[:, None] * np.where(np.isfinite(pooled), pooled - raw, 0.)
    return profile, noise * (1. - _WIDTH_POOL_NOISE_REDUCTION * fraction)


def _width_dips(raw, offsets, edges, signs, sigma, noise, min_contrast):
    """別々の近傍で同じ場所に現れる谷と再上昇 / Look for dips and rebounds in disjoint sets of nearby sections."""
    n = len(raw)
    ix = np.arange(n)
    interior = ((offsets > edges[:, :1] + (0.9 + 0.5 * sigma[:, None]))
                & (offsets < edges[:, 1:] - (0.9 + 0.5 * sigma[:, None])))
    samples = []
    for direction in (-1, 1):
        total = np.zeros_like(raw)
        weight = np.zeros_like(raw, dtype=np.int8)
        for k in range(1, 5):
            i = ix + direction * k
            # 端では別の片側区間を使う / Use disjoint one-sided groups at the ends.
            i = np.where((ix < 2) & (direction < 0), ix + 4 + k, i)
            i = np.where((ix >= n - 2) & (direction > 0), ix - 4 - k, i)
            neighbour = raw[i.clip(0, n - 1)]
            available = np.isfinite(neighbour) & (i[:, None] >= 0) & (i[:, None] < n)
            total += np.where(available, neighbour, 0.)
            weight += available
        level = np.divide(signs[:, None] * total, weight, out=np.full_like(raw, np.nan), where=weight >= 2)
        samples.append(level)

    dips, rebounds, peaks, illumination, localization = [], [], [], [], []
    width = edges[:, 1] - edges[:, 0]
    inward = np.minimum(0.32 * width, np.maximum(1.75, 1.85 * sigma))
    beyond = np.minimum(9., 2.8 * sigma + 1.5)
    probe = np.column_stack((edges[:, 0] - beyond, edges[:, 0] + inward, edges.mean(axis=1),
                             edges[:, 1] - inward, edges[:, 1] + beyond,
                             edges[:, 0] - sigma, edges[:, 0] + sigma, edges[:, 1] - sigma, edges[:, 1] + sigma))
    k = (np.nan_to_num(probe, nan=0.) - offsets[0]) / _WIDTH_SAMPLE
    a = np.floor(k).astype(int).clip(0, len(offsets) - 1)
    b = np.minimum(a + 1, len(offsets) - 1)
    fraction = (k - a).clip(0, 1)
    for level in samples:
        high = np.where(interior & np.isfinite(level), level, -np.inf)
        crest = np.minimum(np.maximum.accumulate(high, axis=1), np.maximum.accumulate(high[:, ::-1], axis=1)[:, ::-1])
        dips.append(np.where(interior, crest - level, np.nan))
        for values, u in ((level[:, ::-1], edges[:, :1] - offsets[::-1]), (level, offsets - edges[:, 1:])):
            outside = (u >= 0.5) & (u <= 2.75) & np.isfinite(values)
            bottom = np.minimum.accumulate(np.where(outside, values, np.inf), axis=1)
            rebounds.append(np.where(outside, values - bottom, -np.inf))
        # 強い鏡面反射・照明は両側の肩から持ち上がる / Strong central lighting rises above both inner shoulders.
        left = (offsets >= edges[:, :1] + 1.5) & (offsets <= edges[:, :1] + 3.5)
        right = (offsets <= edges[:, 1:] - 1.5) & (offsets >= edges[:, 1:] - 3.5)
        lower = np.max(np.where(left, high, -np.inf), axis=1)
        upper = np.max(np.where(right, high, -np.inf), axis=1)
        crest = np.max(high, axis=1)
        readable = np.isfinite(lower) & np.isfinite(upper)
        peak = np.subtract(crest, np.maximum(lower, upper), out=np.zeros(n), where=readable)
        # 両縁の内側を比較し、外側の線形照明を差し引く / Compare inner shoulders after removing linear background lighting.
        probes = (level[ix[:, None], a] * (1 - fraction) + level[ix[:, None], b] * fraction).T
        outer_l, inner_l, middle, inner_r, outer_r, left_out, left_in, right_in, right_out = probes
        contrast = middle - 0.5 * (outer_l + outer_r)
        lighting_slope = (outer_r - outer_l) / (width + 2 * beyond)
        imbalance = inner_r - inner_l - lighting_slope * (width - 2 * inward)
        band_centre = 2 * special.ndtr(0.5 * width / sigma) - 1
        band_shoulder = special.ndtr(inward / sigma) - special.ndtr((inward - width) / sigma)
        expected = contrast * (1 - band_shoulder / band_centre)
        # 均一帯のぼけで生じる山を引く / Subtract the crest expected from blur on a uniform band.
        shoulder = np.minimum(0.5 * width, 3.5 - _WIDTH_SAMPLE)
        blurred = special.ndtr(shoulder / sigma) - special.ndtr((shoulder - width) / sigma)
        peaks.append(peak - np.maximum(0., contrast * (1 - blurred / band_centre)))
        excess = middle - 0.5 * (inner_l + inner_r) - expected
        uncertainty = 1.25 * noise + 0.32 * contrast / (np.sqrt(2 * np.pi) * sigma)
        emission = contrast >= min_contrast
        illumination.append(emission & ((excess > uncertainty) | (imbalance > uncertainty)))
        illumination.append(emission & (imbalance < -uncertainty))
        # 勾配で測光雑音を位置誤差に換算 / Convert intensity noise to localization error using the observed edge slopes.
        left_step, right_step = left_in - left_out, right_in - right_out
        independent = 1.96 * 0.6 * noise * 2 * sigma
        with np.errstate(divide="ignore", invalid="ignore"):
            error = np.hypot(independent / left_step, independent / right_step)
        overlap = np.maximum(0., 4.4 - width / sigma)
        visible = np.isfinite(left_step) & np.isfinite(right_step)
        weak = np.minimum(left_step, right_step) <= 1.4 * noise
        localization.append(visible & (noise > 0) & (weak | (error * (1 + 0.8 * overlap) > _WIDTH_LOCALIZATION_LIMIT)))

    finite = np.max(np.where(np.isfinite(raw), np.abs(raw), 0.), axis=1)
    floor = np.maximum(2.8 * noise, 64 * np.finfo(float).eps * finite)
    dip = (np.minimum(*dips) > floor[:, None]).any(axis=1)
    # 短い谷は長いプールで薄まるため、同位置の個々の断面も数える / Count spatially aligned detections when a short dip is diluted by pooling.
    single = np.where(interior & np.isfinite(raw), signs[:, None] * raw, -np.inf)
    crest = np.minimum(np.maximum.accumulate(single, axis=1), np.maximum.accumulate(single[:, ::-1], axis=1)[:, ::-1])
    depth = np.subtract(crest, single, out=np.zeros_like(raw), where=np.isfinite(single))
    votes = ndimage.convolve1d((depth > floor[:, None]).astype(np.int8), np.ones(5, np.int8), axis=0, mode="constant")
    dip |= (interior & (votes >= 3)).any(axis=1)
    rebound_floor = np.maximum(floor, min_contrast)
    neighbour = ((np.minimum(rebounds[0], rebounds[2]) > rebound_floor[:, None]).any(axis=1)
                 | (np.minimum(rebounds[1], rebounds[3]) > rebound_floor[:, None]).any(axis=1))
    asymmetric = (illumination[0] & illumination[2]) | (illumination[1] & illumination[3])
    soft = localization[0] & localization[1]
    return dip, neighbour, np.minimum(*peaks), asymmetric & (sigma > 1.15), soft


def _edge_slopes(gradients, coords, normal, tangent):
    """両縁の法線からの偏差 / Signed tangential-to-normal gradient ratios at both edges."""
    gradient = np.stack([ndimage.map_coordinates(g, coords.T, order=1, mode="nearest") for g in gradients], axis=1)
    across = gradient @ normal
    along = gradient @ tangent
    return np.divide(along, across, out=np.full(2, np.inf), where=across != 0)


def _width_normal_correction(gradients, point, normal, tangent, pair):
    """両縁の向きのずれを一度補正 / Compute one rotation to align with both edge normals."""
    offsets = np.asarray(pair[:2])
    coords = point + offsets[:, None] * normal
    slopes = _edge_slopes(gradients, coords, normal, tangent)
    if np.any(np.abs(slopes) > 1.5):
        return 0.0
    angles = np.arctan(slopes)
    if np.max(np.abs(angles)) <= 0.045:
        return 0.0
    if abs(angles[0] - angles[1]) < 0.07:
        return float(angles.mean())
    # 回転すると交点が縁に沿って動く / Rotating the scan moves each intersection along its edge.
    edge_direction = tangent - slopes[:, None] * normal
    before = np.arctan(_edge_slopes(gradients, coords - 2 * edge_direction, normal, tangent))
    after = np.arctan(_edge_slopes(gradients, coords + 2 * edge_direction, normal, tangent))
    rotation = offsets * (after - before) / 4 - 1
    return float(np.clip(-(angles @ rotation) / max(rotation @ rotation, 0.5), -0.5, 0.5))


def _width_jump_positions(d, track, jitter):
    """各縁の急変位置 / Locate rapid motion on either edge of the fixed track."""
    edges = track.initial
    motion = np.abs(np.diff(edges, axis=0))
    jumps = np.zeros(len(motion), bool)
    for span in range(1, min(6, len(d))):
        before = np.arange(len(d) - span)
        after = before + span
        past = np.maximum(before - span, 0)
        future = np.minimum(after + span, len(d) - 1)
        change = np.abs(edges[after] - edges[before])
        shoulder = np.fmax(np.abs(edges[before] - edges[past]), np.abs(edges[future] - edges[after]))
        slack = np.maximum(jitter[before], jitter[after])[:, None]
        span_px = d[after] - d[before]
        spread = np.fmax(track.sigma[before], track.sigma[after])
        floor = 1.13 + np.minimum(0.34 * span_px, 0.87)
        optical = span_px <= 1.5 + 3 * spread
        abrupt = optical[:, None] & (change > floor[:, None] + 2 * slack) & (change > 1.35 * shoulder + 0.2)
        starts, side = np.nonzero(abrupt)
        if not len(starts):
            continue
        # 複数区間に広がった変化は最も大きく動いた位置に置く / Centre a spread-out jump on the largest motion.
        positions = starts[:, None] + np.arange(span)
        observed = motion[positions, side[:, None]]
        complete = np.isfinite(observed).all(axis=1)
        peak = np.argmax(observed[complete], axis=1)
        jumps[starts[complete] + peak] = True
    return np.flatnonzero(jumps)


def _width_jump_centers(d, i, offsets, raw, track):
    """跳びの途中の輝度で縦位置を測る / Centre a jump on the longitudinal intensity transition."""
    centers = (d[i] + d[i + 1]) / 2
    confirmed = np.zeros(len(i), bool)
    for j, at in enumerate(i):
        # 縁の選択が切り替わる位置は、段差の真上とは限らない / Edge selection can switch off-centre in blur.
        pair = track.initial[at:at + 2]
        motion = pair[1] - pair[0]
        side = np.argmax(np.abs(motion))
        spread = np.fmax(track.sigma[at], track.sigma[at + 1])
        # 短い往復で肩が混じっても、大きな縁の移動は残す / Keep resolved motion even when a short excursion blends the shoulders.
        confirmed[j] = abs(motion[side]) >= 2 * spread
        sample = (pair[:, side].mean() - offsets[0]) / _WIDTH_SAMPLE
        k = int(sample)
        reach = 1.5 + 2.5 * spread
        lo, hi = np.searchsorted(d, [centers[j] - reach, centers[j] + reach])
        values = raw[lo:hi, k] + (sample - k) * (raw[lo:hi, k + 1] - raw[lo:hi, k])
        if len(values) < 3 or not np.isfinite(values[[0, -1]]).all():
            continue
        direction = np.sign(motion[side]) * (2 * side - 1) * track.signs[at]
        change = direction * (values[-1] - values[0])
        scale = np.ptp(track.profile[at][np.isfinite(track.profile[at])])
        if change <= max(0.25 * scale, 5 * max(track.noise[at], track.noise[at + 1])):
            continue
        confirmed[j] = True
        signed = (values - (values[0] + values[-1]) / 2) * direction
        crossings = np.flatnonzero((signed[:-1] <= 0) & (signed[1:] > 0))
        if crossings.size:
            k = crossings[np.argmax(signed[crossings + 1] - signed[crossings])]
            fraction = -signed[k] / (signed[k + 1] - signed[k])
            centers[j] = d[lo + k] + fraction * (d[lo + k + 1] - d[lo + k])
    return centers, confirmed


def _width_excursion_evidence(offsets, track, i, lag, direction):
    """縁の変位を局所コントラストで裏付ける / Corroborate edge motion with local image contrast."""
    edge = track.edges[i]
    shoulder = (track.edges[i - lag] + track.edges[i + lag]) / 2
    middle = (edge + shoulder) / 2
    outside = np.array([-1, 1])
    spread = track.sigma[i, None]
    inward = np.minimum(2.4 * spread, 0.36 * (edge[:, 1:] - edge[:, :1]))
    probe = np.stack((middle + outside * (1.2 + 2.4 * spread), middle, middle - outside * inward), axis=-1)
    columns = np.broadcast_to((probe - offsets[0]) / _WIDTH_SAMPLE, (3,) + probe.shape)
    rows = i + np.arange(-1, 2)[:, None] * lag
    rows = np.broadcast_to(rows[..., None, None], columns.shape)
    values = ndimage.map_coordinates(track.profile, [rows, columns], order=1)
    ground, at_edge, inside = np.moveaxis(values, -1, 0)
    contrast = inside - ground
    noise = track.noise[i, None]
    normalized = np.divide(at_edge - ground, contrast, out=np.full_like(contrast, np.nan),
                           where=contrast * track.signs[i, None] > 4 * noise)
    before, during, after = normalized
    evidence = ((before + after) / 2 - during) * direction * -outside
    weakest = np.abs(contrast).min(axis=0)
    uncertainty = np.divide(2.2 * noise, weakest, out=np.full_like(weakest, np.inf), where=weakest > 4 * noise)
    return evidence, np.maximum(0.05, uncertainty)


def _width_short_excursions(d, offsets, track, jitter):
    """ぼけで重なる二つの急変 / Find short excursions whose two steps have blended."""
    if len(d) < 5:
        return np.empty(0, dtype=int)
    i = np.arange(len(d))
    reach = 1.0 + 1.8 * np.nan_to_num(track.sigma, nan=0.)
    lag = np.minimum(len(d), np.ceil(reach / (d[1] - d[0]))).astype(int)
    interior = (i >= 2 * lag) & (i + 2 * lag < len(d))
    i, lag = i[interior], lag[interior]
    far_l, near_l, mid, near_r, far_r = track.edges[i + lag * np.arange(-2, 3)[:, None]]
    left, right = mid - near_l, mid - near_r
    motion = np.where(left * right > 0, np.minimum(np.abs(left), np.abs(right)), 0.)
    drift = np.maximum(np.abs(near_l - far_l), np.abs(near_r - far_r))
    slack = jitter[i, None]
    settled = (drift <= 0.25 + 0.55 * motion + slack)
    signal = np.where(settled, motion, 0.)
    both = ((left[:, 0] * left[:, 1] < 0) & np.all(signal > 0.28, axis=1)
            & (signal.sum(axis=1) > 0.85 + 2.1 * jitter[i]))
    one = signal > 0.68 + 2.2 * slack
    j = np.flatnonzero(both | one.any(axis=1))
    if not j.size:
        return i[j]
    evidence, uncertainty = _width_excursion_evidence(offsets, track, i[j], lag[j], np.sign(left[j]))
    paired = both[j] & (evidence > uncertainty).all(axis=1)
    single = (one[j] & (evidence > np.maximum(0.085, 1.25 * uncertainty))).any(axis=1)
    return i[j[paired | single]]


def _width_discontinuities(d, offsets, raw, track, jitter):
    """両縁の急変の影響区間 / Return the optical footprint of each jump along the line."""
    i = _width_jump_positions(d, track, jitter)
    optical_center, confirmed = _width_jump_centers(d, i, offsets, raw, track)
    i, optical_center = i[confirmed], optical_center[confirmed]
    midpoint = (d[i] + d[i + 1]) / 2
    # 画素補間と固定間隔の位置誤差も含める / Include interpolation and fixed-pitch location uncertainty.
    reach = (d[i + 1] - d[i]) / 2 + np.maximum(1.65, 2 * np.fmax(track.sigma[i], track.sigma[i + 1]))
    reach += np.fmax(jitter[i], jitter[i + 1])
    start, stop = optical_center - reach, optical_center + reach
    if i.size > 1:
        # 大きな拡幅が短区間で戻る場合は重なりを疑う / A large, short expansion can be an overlap.
        width = track.edges[:, 1] - track.edges[:, 0]
        mid = (i[:-1] + i[1:] + 1) // 2
        shoulder = np.maximum(width[i[:-1]], width[i[1:] + 1])
        overlap = (width[mid] > 1.55 * shoulder) & (np.diff(midpoint) < 0.45 * width[mid])
        j = np.flatnonzero(overlap)
        stop[j] = np.maximum(stop[j], start[j + 1])
    short = _width_short_excursions(d, offsets, track, jitter)
    reach = np.maximum(1.65, 2.2 * track.sigma[short]) + jitter[short]
    return np.r_[start, d[short] - reach], np.r_[stop, d[short] + reach]


def _width_intervals(stations, start, stop):
    """警戒区間に入る評価点 / Stations covered by any warning interval."""
    enters = np.searchsorted(stations, start)
    leaves = np.searchsorted(stations, stop, side="right")
    active = np.bincount(enters, minlength=len(stations) + 1) - np.bincount(leaves, minlength=len(stations) + 1)
    return active.cumsum()[:-1] > 0


def _width_segment_in_bounds(start, end, lower, upper):
    """測線に届きうる線分を絞る / Cull path segments whose bounds cannot reach the scan."""
    lo, hi = np.minimum(start, end), np.maximum(start, end)
    return ((lower[:, 0] <= hi[0]) & (lower[:, 1] <= hi[1])
            & (upper[:, 0] >= lo[0]) & (upper[:, 1] >= lo[1]))


def _width_tight_bend(path, arc, d, points, normals, edges, sigma, automatic):
    """閉路の法線が折り返す箇所 / Locate closed-band scans that fold or meet another branch."""
    span = min(6. if automatic else 3., arc[-1] / 8)
    where = (d[:, None] + [-span, span]) % arc[-1]
    adjacent = np.stack([np.interp(where, arc, axis) for axis in path.T], axis=-1)
    a, b = points - adjacent[:, 0], adjacent[:, 1] - points
    turn = 2 * (a[:, 1] * b[:, 0] - a[:, 0] * b[:, 1])
    length = np.hypot(*a.T) * np.hypot(*b.T) * np.hypot(*(a + b).T)
    inner = np.where(turn > 0, edges[:, 1], -edges[:, 0])
    clearance = np.maximum(1.35, 1.6 * sigma)
    tight = (length > 0) & (np.abs(turn) * (inner + clearance) >= length)

    # 法線が縁より先に閉路へ再入する場合、対岸を拾っている / Flag a scan re-entering the loop before its edge.
    stations = np.flatnonzero(np.isfinite(inner) & ~tight)
    if not len(stations):
        return tight
    extent = np.max(np.abs(edges[stations]), axis=1)[:, None] + _WIDTH_SAMPLE
    lower, upper = points[stations] - extent, points[stations] + extent
    for start, end in zip(path[:-1], path[1:]):
        test = stations[_width_segment_in_bounds(start, end, lower, upper) & ~tight[stations]]
        if not len(test):
            continue
        normal = normals[test]
        a, b = start - points[test], end - points[test]
        go = a[:, 0] * normal[:, 1] - a[:, 1] * normal[:, 0]
        stop = b[:, 0] * normal[:, 1] - b[:, 1] * normal[:, 0]
        crosses = ((go >= 0) & (stop < 0)) | ((go < 0) & (stop >= 0))
        fraction = go[crosses] / (go[crosses] - stop[crosses])
        offset = np.sum((a[crosses] + fraction[:, None] * (end - start)) * normal[crosses], axis=1)
        i = test[crosses]
        tight[i] = (np.abs(offset) > 1.) & (edges[i, 0] < offset) & (offset < edges[i, 1])
    return tight


def _width_crossing_path(path, arc, closed, d, points, edges):
    """帯の中に別の経路区間が入るか / Find a nonlocal centreline segment within the measured band."""
    crossing = np.zeros(len(d), bool)
    segments = np.diff(path, axis=0)
    lengths = np.diff(arc)
    chord = path[-1] - path[0]
    chord_length = np.hypot(*chord)
    if chord_length and np.all(segments @ (chord / chord_length) >= 0.65 * lengths):
        return crossing
    width = edges[:, 1] - edges[:, 0]
    radius = np.max(np.abs(edges), axis=1) + 0.75
    indices = np.flatnonzero(np.isfinite(width))
    if not len(indices):
        return crossing
    extent = radius[indices, None] + _WIDTH_SAMPLE
    lower, upper = points[indices] - extent, points[indices] + extent
    for start, end, vector, length, at in zip(path[:-1], path[1:], segments, lengths, arc):
        nearby = indices[_width_segment_in_bounds(start, end, lower, upper) & ~crossing[indices]]
        if not len(nearby) or length <= 0:
            continue
        # 経路上でも離れている区間だけを比較 / Compare branches separated in arc length as well as in direction.
        span = np.abs(d[nearby] - (at + 0.5 * length))
        if closed:
            span %= arc[-1]
            span = np.minimum(span, arc[-1] - span)
        test = nearby[span + 0.5 * length > 2 * radius[nearby]]
        if not len(test):
            continue
        axis = vector / length
        delta = points[test] - start
        foot = (delta @ axis).clip(0, length)
        gap = delta - foot[:, None] * axis
        separation = np.abs(d[test] - (at + foot))
        if closed:
            separation %= arc[-1]
            separation = np.minimum(separation, arc[-1] - separation)
        hit = (np.hypot(*gap.T) < radius[test]) & (separation > 2.2 * radius[test])
        crossing[test[hit]] = True
    return crossing


class _WidthProfiles(NamedTuple):
    """断面の観測と推定 / Section observations and estimates."""

    edges: np.ndarray
    sigma: np.ndarray
    quality: np.ndarray
    signs: np.ndarray
    reason: np.ndarray
    shading: np.ndarray
    unresolved: np.ndarray
    initial: np.ndarray
    profile: np.ndarray
    noise: np.ndarray


def _measure_width_profiles(im, points, normals, offsets, raw, missing, pooled, noise,
                            polarity, min_contrast, gradients, *, model=True):
    """法線上の縁の推定 / Estimate edges along each output normal."""
    profile, uncertainty = _width_profile(raw, pooled, noise)
    edges, sigma, quality, signs, reason = _width_candidates(profile, missing, offsets, polarity,
                                                             min_contrast, uncertainty)
    if gradients is not None:
        # 自動の接線は骨格の量子化を含む / Correct automatically traced, pixel-quantized tangents.
        selected = np.flatnonzero(quality)
        tangents = np.column_stack((-normals[selected, 1], normals[selected, 0]))
        angles = np.array([_width_normal_correction(gradients, points[i], normals[i], t, edges[i])
                           for i, t in zip(selected, tangents)])
        change = np.abs(angles) > 0.025
        i, t, angle = selected[change], tangents[change], angles[change, None]
        if len(i):
            if pooled is None:
                profile = profile.copy()
            normals[i] = np.cos(angle) * normals[i] + np.sin(angle) * t
            reread, hidden = _width_profiles(im, points[i], normals[i], offsets)
            edges[i], sigma[i], quality[i], signs[i], reason[i] = _width_candidates(
                reread, hidden, offsets, polarity, min_contrast, noise[i])
            profile[i] = reread
            uncertainty[i] = noise[i]
        selected = np.flatnonzero(quality)
        coords = points[selected, None, :] + edges[selected, :, None] * normals[selected, None, :]
        tangent = np.column_stack((-normals[selected, 1], normals[selected, 0]))
        g = np.stack([ndimage.map_coordinates(g, coords.transpose(2, 0, 1), order=1) for g in gradients], axis=-1)
        along = np.sum(g * tangent[:, None], axis=2)
        across = np.sum(g * normals[selected, None], axis=2)
        limit = np.minimum(0.9, np.sqrt(2.8 / (edges[selected, 1] - edges[selected, 0])))
        with np.errstate(divide="ignore", invalid="ignore"):
            slopes = along / across
        slopes[~np.isfinite(slopes)] = np.nan
        # 幅が滑らかに変わる帯では両縁が逆方向を向く / A taper has opposing edge inclinations.
        taper = (slopes[:, 0] * slopes[:, 1] < 0) & (np.max(np.abs(slopes), axis=1) < 1.3)
        taper &= np.abs(np.sum(slopes, axis=1)) < 0.45
        bad = selected[np.any(np.abs(along) > limit[:, None] * np.abs(across), axis=1) & ~taper]
        edges[bad] = np.nan
        quality[bad] = 0.
        reason[bad] = _WidthReason.DIRECTION
    initial_edges = edges.copy()
    if model:
        shading, unresolved = _width_band_fit(profile, offsets, edges, sigma, signs, uncertainty)
    else:
        shading, unresolved = np.zeros(len(raw), bool), np.zeros(len(raw), bool)
    return _WidthProfiles(edges, sigma, quality, signs, reason, shading, unresolved, initial_edges, profile, uncertainty)


def _width_track_reason(d, normals, raw, offsets, track, noise, min_contrast):
    """形状と輝度を隣接断面で照合 / Verify geometry and photometry across neighbouring sections."""
    edges, sigma, signs, reason = track.edges, track.sigma, track.signs, track.reason
    width = edges[:, 1] - edges[:, 0]
    dip, rebound, peak, lighting, soft = _width_dips(raw, offsets, edges, signs, sigma, noise, min_contrast)
    # 強い内側照明で外縁の位置が不確かになる / A strong internal crest can obscure the location of the outside edges.
    centre_level = np.abs(raw[:, len(offsets) // 2])
    unit = np.maximum(3 * noise, 64 * np.finfo(float).eps * centre_level)
    crest = (peak > unit + min_contrast) & (width < 5 * sigma)
    lighting |= track.shading | crest
    # 同じ照明の区間では断面ごとのモデル選択の揺れをならす / Carry coherent illumination evidence across the run.
    neighbours = ndimage.convolve1d(lighting.astype(np.int8), np.ones(9, np.int8), mode="nearest")
    warning = np.where(lighting | (neighbours >= 4), _WidthReason.SHADING, _WidthReason.VALID).astype(np.uint8)
    blur = soft | track.unresolved | (width < _WIDTH_BLUR_RATIO * sigma)
    # ぼけの続く区間では単独の有利な当てはめに頼らない / Require local agreement before trusting an isolated favourable blur fit.
    kernel = np.ones(7, np.int8)
    blurred = ndimage.convolve1d(blur.astype(np.int8), kernel, mode="constant")
    observed = ndimage.convolve1d(np.isfinite(width).astype(np.int8), kernel, mode="constant")
    warning[blur | (blurred >= np.maximum(2, 0.6 * observed))] = _WidthReason.BLUR
    warning[dip] = _WidthReason.DIP
    # 非対称が複数の断面に残る場合は、併合や片側の遮蔽を疑う / Persistent off-centering can indicate a merged or hidden side.
    displaced = np.abs(edges.sum(axis=1)) > np.maximum(5.5, 0.41 * width)
    displaced = ndimage.convolve1d(displaced.astype(np.int8), np.ones(3, np.int8), mode="nearest") >= 2
    warning[rebound | displaced] = _WidthReason.AMBIGUOUS
    # 直線上の同方向の傾きと近隣からの拡幅を照合 / Check common drift against widening relative to nearby sections.
    i = np.arange(len(d))
    before, after = np.maximum(i - 3, 0), np.minimum(i + 3, len(d) - 1)
    span = np.maximum(d[after] - d[before], 1.)
    slope = (edges[after] - edges[before]) / span[:, None]
    contrast = (np.max(np.where(np.isfinite(raw), raw, -np.inf), axis=1)
                - np.min(np.where(np.isfinite(raw), raw, np.inf), axis=1))
    jitter = 2.5 * noise * sigma / np.maximum(contrast, min_contrast)
    bend_at = np.maximum(3, (np.nan_to_num(width, nan=0.) / (2 * _WIDTH_TRACK_STEP)).astype(int))
    past = normals[np.maximum(i - bend_at, 0)]
    future = normals[np.minimum(i + bend_at, len(d) - 1)]
    bends = ((past * normals).sum(axis=1) < 0.99) | ((future * normals).sum(axis=1) < 0.99)
    drift = (slope[:, 0] * slope[:, 1] > 0) & (np.min(np.abs(slope), axis=1) > 0.075 + 2 * jitter / span)
    candidates = np.flatnonzero(drift & ~bends & np.isfinite(width))
    for j in candidates:
        lo, hi = np.searchsorted(d, [d[j] - 2.5 * width[j], d[j] + 2.5 * width[j]])
        narrow = np.min(np.where(np.isfinite(width[lo:hi]), width[lo:hi], np.inf), initial=np.inf)
        if width[j] - narrow > max(1.5, 0.18 * width[j]) + 2 * jitter[j]:
            warning[j] = _WidthReason.CROSSING
    warning[reason != 0] = reason[reason != 0]
    return warning, jitter


def _width_probe(profiles, offsets, positions):
    """断面ごとの線形補間 / Interpolate each section without mixing stations."""
    col = (positions - offsets[0]) / _WIDTH_SAMPLE
    inside = (col >= 0) & (col <= len(offsets) - 1)
    low = np.where(inside, col, 0.).astype(np.intp)
    high = np.minimum(low + 1, len(offsets) - 1)
    row = np.arange(len(profiles))[:, None, None]
    a, b = profiles[row, low], profiles[row, high]
    fraction = np.where(inside, col - low, 0.)
    return np.where(inside, np.where(fraction > 0, a + fraction * (b - a), a), np.nan)


def _width_standard_error(profile, offsets, edges, sigma, signs, noise):
    """測光雑音と縁の重なりから幅の標準誤差を推定 / Estimate width error from noise and overlapping edges."""
    span = np.maximum(1., sigma)[:, None, None]
    levels = _width_probe(profile, offsets, edges[:, :, None] + span * np.array([-1., 1.]))
    slope = (levels[:, :, 1] - levels[:, :, 0]) * (signs[:, None] * [1., -1.]) / (2 * span[:, :, 0])
    edge_error = np.divide(noise[:, None], slope, out=np.full_like(slope, np.nan), where=slope > 0)
    overlap = np.maximum(0., 4.7 - (edges[:, 1] - edges[:, 0]) / sigma)
    # 標本化による誤差の床も残す / Keep a sampling error floor even in a noiseless image.
    error = np.hypot(_WIDTH_SAMPLE / 2, np.hypot(*edge_error.T) * (1 + overlap))
    return error, slope


def _width_axial_blur(d, points, normals, track, noise):
    """法線方向のぼけを中心線の弧長尺度へ換算 / Express blur and pooling in centreline arc-length units."""
    advance = np.diff(points, axis=0)
    direction = advance / np.maximum(np.hypot(*advance.T), np.finfo(float).tiny)[:, None]
    rotation = np.sum(np.diff(normals, axis=0) * direction, axis=1)
    edge_offset = (track.edges[1:] + track.edges[:-1]) / 2
    stretch = (np.hypot(*advance.T) + np.min(rotation[:, None] * edge_offset, axis=1)) / np.diff(d)
    stretch = np.minimum(1., np.fmin(np.r_[stretch[0], stretch], np.r_[stretch, stretch[-1]]))
    optical = np.divide(track.sigma, stretch, out=np.full_like(stretch, np.nan), where=stretch > 0)
    pooled = np.divide(noise - track.noise, _WIDTH_POOL_NOISE_REDUCTION * noise,
                       out=np.zeros_like(noise), where=noise > 0).clip(0., 1.)
    return np.hypot(optical, _WIDTH_POOL_SIGMA * np.sqrt(pooled))


def _width_track_extrema(raw, offsets, track, error, slope):
    """プールで弱まった幅変化を生の輝度と照合 / Check for width changes attenuated by pooling."""
    positions = track.edges[:, :, None] + 0.5 * track.sigma[:, None, None] * np.array([-1., 0., 1.])
    residual = (_width_probe(raw, offsets, positions) - _width_probe(track.profile, offsets, positions))
    residual = residual.mean(axis=2) * track.signs[:, None]
    motion = np.divide(residual, slope, out=np.zeros_like(slope), where=slope > 0).sum(axis=1)
    motion = ndimage.median_filter(np.where(np.isfinite(motion), motion, 0.), size=3, mode="nearest")
    width = track.edges[:, 1] - track.edges[:, 0] + motion
    margin = np.maximum(2 * _WIDTH_SAMPLE, _WIDTH_POWER_Z * error)
    return width + margin, width - margin


class _WidthCoverage(NamedTuple):
    """内部断面で見えた限界 / Coverage and limits from the internal stations."""

    complete: bool
    narrowest_bound: float
    widest_bound: float
    blur: float
    error: float


def _curved_width_tables(im, path, arc, distance, center, normals, closed, polarity, min_contrast,
                         offsets, gradients, mask_clearance):
    """固定ピッチのトラックから出力断面を検証 / Use a fixed-pitch track to verify the output sections."""
    n = len(center) - int(closed)
    edges = np.full((len(center), 2), np.nan)
    sigma = np.full(len(center), np.nan)
    standard_error = np.full(len(center), np.nan)
    axial_blur = np.full(len(center), np.nan)
    quality = np.zeros(len(center))
    reason = np.full(len(center), _WidthReason.DIRECTION, dtype=np.uint8)
    covered, checked = True, 0
    track_low, track_high = np.inf, -np.inf
    track_blur = track_error = 0.
    total = arc[-1]
    intervals = max(1, int(np.ceil(total / _WIDTH_TRACK_STEP)))
    pitch = total / intervals
    # 遠く離れた出力を同じ配列に入れない / Bound the working set even on long or sparsely sampled paths.
    capacity = max(96, 1_250_000 // len(offsets))
    halo = min(capacity // 4, int(np.ceil(1.8 * offsets[-1] / max(pitch, _WIDTH_TRACK_STEP))) + 8)
    noise = _width_noise(im)
    start = 0
    while start < n:
        index = int(distance[start] / pitch)
        end = max(start + 1, int(np.searchsorted(distance[:n], (index + capacity - 2 * halo - 2) * pitch)))
        stop = int(distance[end - 1] / pitch) + halo + 1
        first = index - halo
        if not closed:
            first, stop = max(0, first), min(intervals, stop)
        d = (np.arange(stop - first + 1, dtype=float) + first) * pitch
        locations = d % total if closed else np.minimum(d, total)
        points, right = _width_sections(path, arc, locations, closed, gradients is not None)
        raw, missing = _width_profiles(im, points, right, offsets)
        raw[~_width_readable(raw, missing)[2]] = np.nan
        local_noise = _width_noise_along(raw, noise)
        pooled = _width_pooled(raw, _WIDTH_POOL_SIGMA / max(pitch, 0.5 * _WIDTH_TRACK_STEP)) if local_noise.any() else None
        track = _measure_width_profiles(im, points, right, offsets, raw, missing, pooled, local_noise,
                                        polarity, min_contrast, gradients)
        support, jitter = _width_track_reason(d, right, raw, offsets, track, local_noise, min_contrast)
        selected = slice(start, end)
        after = np.searchsorted(d, distance[selected], side="right").clip(1, len(d) - 1)
        before = after - 1
        separation = d[after] - d[before]
        fraction = np.divide(distance[selected] - d[before], separation, out=np.zeros_like(separation), where=separation > 0)
        nearest = np.where(fraction > 0.5, after, before)
        exact, hidden = _width_profiles(im, center[selected], normals[selected], offsets)
        exact[~_width_readable(exact, hidden)[2]] = np.nan
        context = None
        if pooled is not None:
            previous, following = pooled[before], pooled[after]
            context = np.where(np.isfinite(previous) & np.isfinite(following),
                               (1. - fraction[:, None]) * previous + fraction[:, None] * following, pooled[nearest])
        result = _measure_width_profiles(im, center[selected], normals[selected], offsets, exact, hidden,
                                         context, local_noise[nearest], polarity, min_contrast, gradients, model=False)
        e, s, q, sign, r, shade, unresolved, _, profile, uncertainty = result
        # 片断面に強い反射があっても、その両側と一致する実際の縁を優先 / Prefer visible edges supported on both sides of a local highlight.
        earlier = np.maximum(nearest - 4, 0)
        later = np.minimum(nearest + 4, len(d) - 1)
        a, b = track.initial[earlier], track.initial[later]
        anchor = (a + b) / 2
        recover = ((np.max(np.abs(a - b), axis=1) < 0.85) & ((d[later] - d[earlier]) >= 5.)
                   & (track.signs[earlier] == track.signs[later]) & (r == _WidthReason.VALID)
                   & (np.max(np.abs(e - anchor), axis=1) > 1.3))
        try_edge = np.flatnonzero(recover)
        reference = nearest.copy()
        if len(try_edge):
            fresh, blur, confidence, p, failure = _width_candidates(profile[try_edge], hidden[try_edge], offsets,
                                                                    polarity, min_contrast, uncertainty[try_edge],
                                                                    anchor=anchor[try_edge])
            found = (failure == _WidthReason.VALID) & (p == track.signs[earlier[try_edge]])
            ix = try_edge[found]
            e[ix], s[ix], q[ix], sign[ix] = fresh[found], blur[found], confidence[found], p[found]
            result.initial[ix] = e[ix]
            reference[ix] = earlier[ix]
        # 固定間隔で求めた補正を、同じ対が見えている断面に移す / Transfer the track's correction when the same edges are visible.
        correction = track.edges - track.initial
        agrees = (np.max(np.abs(e - track.initial[reference]), axis=1) <= 0.8)
        agrees &= (sign == track.signs[reference]) & np.all(np.isfinite(correction[reference]), axis=1)
        e[agrees] += correction[reference[agrees]]
        s[agrees] = track.sigma[reference[agrees]]
        shade[agrees] = track.shading[reference[agrees]]
        unresolved[agrees] = track.unresolved[reference[agrees]]
        independent = np.flatnonzero(~agrees & (q > 0))
        if len(independent):
            edge = e[independent].copy()
            spread = s[independent].copy()
            shade[independent], unresolved[independent] = _width_band_fit(profile[independent], offsets, edge, spread,
                                                                        sign[independent], uncertainty[independent])
            e[independent], s[independent] = edge, spread
        straddles = (e[:, 0] < 0) & (e[:, 1] > 0)
        e[~straddles] = result.initial[~straddles]
        bad = (e[:, 0] >= 0) | (e[:, 1] <= 0)
        r[bad] = _WidthReason.NO_EDGE
        q[bad] = 0.
        measured = r == _WidthReason.VALID
        inherited = support[nearest]
        warning = np.where(shade, _WidthReason.SHADING, _WidthReason.VALID).astype(np.uint8)
        warning[unresolved | (e[:, 1] - e[:, 0] < _WIDTH_BLUR_RATIO * s)] = _WidthReason.BLUR
        known = (inherited == _WidthReason.AMBIGUOUS) | (inherited >= _WidthReason.EDGE_DISCONTINUITY)
        warning[known] = inherited[known]
        jumps = _width_discontinuities(d, offsets, raw, track, jitter)
        warning[_width_intervals(distance[selected], *jumps)] = _WidthReason.EDGE_DISCONTINUITY
        if gradients is None:
            crossing = _width_crossing_path(path, arc, closed, distance[selected], center[selected], e)
            warning[crossing] = _WidthReason.CROSSING
        if closed:
            tight = _width_tight_bend(path, arc, distance[selected], center[selected], normals[selected], e, s,
                                      gradients is not None)
            warning[tight] = _WidthReason.TIGHT_BEND
        edges[selected], sigma[selected], quality[selected] = e, s, q
        reason[selected] = np.where(measured, warning, r)

        # 薄い帯の一時的な過小ぼけ推定を抑える / Use nearby PSF estimates to guard against spuriously sharp fits.
        nearby_blur = ndimage.maximum_filter1d(np.nan_to_num(track.sigma, nan=0.), 9, mode="nearest")
        section_error, _ = _width_standard_error(profile, offsets, e, np.fmax(s, nearby_blur[nearest]),
                                                  sign, local_noise[nearest])
        standard_error[selected] = section_error
        optical = _width_axial_blur(d, points, right, track, local_noise)
        axial_blur[selected] = np.fmax(s, optical[nearest])

        # 隣のチャンクまで固定ピッチの断面を調べる / Check fixed-pitch coverage up to the next chunk, including the seam.
        limit = int(np.ceil(distance[end] / pitch)) if end < n else intervals + int(not closed)
        core = slice(max(0, checked - first), limit - first)
        covered &= (first <= checked and stop + 1 >= limit and (reason[selected] == _WidthReason.VALID).all()
                    and (support[core] == _WidthReason.VALID).all()
                    and np.isfinite(optical[core]).all() and not _width_intervals(d[core], *jumps).any())
        checked = limit
        if covered and mask_clearance is not None:
            clearance = ndimage.map_coordinates(mask_clearance, points[core].T, order=0, cval=0.)
            footprint = np.max(np.abs(track.edges[core]), axis=1) + 2 * optical[core] + pitch + np.sqrt(2.)
            covered = bool((clearance > footprint).all())
        if covered and gradients is None:
            covered = not _width_crossing_path(path, arc, closed, d[core], points[core], track.edges[core]).any()
        if covered and closed:
            covered = not _width_tight_bend(path, arc, d[core], points[core], right[core], track.edges[core],
                                            track.sigma[core], gradients is not None).any()
        if covered:
            error, slope = _width_standard_error(track.profile, offsets, track.edges, nearby_blur, track.signs, local_noise)
            low, high = _width_track_extrema(raw, offsets, track, error, slope)
            covered = bool(np.isfinite(low[core]).all() and np.isfinite(high[core]).all())
            track_low = min(track_low, np.min(low[core], initial=np.inf))
            track_high = max(track_high, np.max(high[core], initial=-np.inf))
            track_blur = max(track_blur, np.max(optical[core], initial=0.))
            track_error = max(track_error, np.max(error[core], initial=0.))
        start = end
    coverage = _WidthCoverage(covered, track_low, track_high, track_blur, track_error)
    return edges, sigma, quality, reason, standard_error, axial_blur, coverage


def _width_visibility(axial_blur, standard_error, good, coverage, step):
    """最も不利な良好断面で解像限界を推定 / Estimate visibility at the least favourable good station."""
    if not good.any() or not (np.isfinite(axial_blur[good]) & np.isfinite(standard_error[good])).all():
        return None
    blur, error = np.max(axial_blur[good]), np.max(standard_error[good])
    if coverage.complete:
        blur, error = max(blur, coverage.blur), max(error, coverage.error)
    length = max(2 * _WIDTH_TRACK_STEP, 4 * blur)
    # 余弦形状の下限を三つの矩形で積分 / Integrate three rectangles below a raised-cosine excursion.
    radii = np.arange(1, 4) / 8
    heights = (1 + np.cos(2 * np.pi * radii)) / 2
    phase = min(step, length) / 2
    gain = np.dot(heights - np.r_[heights[1:], 0.],
                  special.ndtr((length * radii - phase) / blur) - special.ndtr((-length * radii - phase) / blur))
    # 片側95%点と二つの幅の誤差 / Use the one-sided 95% point and allow for error in both widths.
    depth = (_WIDTH_SAMPLE + 2 * _WIDTH_POWER_Z * error) / gain
    if not np.isfinite((length, depth)).all() or depth <= 0:
        return None
    return {"length_px": float(length), "width_change_px": float(depth)}


def measure_curved_width(image, centerline=None, *, step=1.0, search_radius=40.0,
                         polarity="auto", min_contrast=0.10, mask=None, include_suspect: bool = False):
    """曲線に沿って幅を測り、良好な断面の最小・最大幅を返す。

    幅は中心線の法線方向の画素数。extrema_confirmed と smallest_visible は極値を確認できた解像限界を表す。
    Measure width along a curve and find the narrowest and widest good stations.
    extrema_confirmed says whether coverage supports each extremum at the stated resolution.
    smallest_visible gives the shortest length and smallest width change the picture can show together.

    image: 実数の 2×2 以上の画像。Real 2-D greyscale array, at least 2×2, finite at readable pixels.
    centerline: (row, col) の点列または None。Finite N×2 (row, col) array with N ≥ 2 and distinct consecutive points.
    step: 有限で正の標本間隔 [px]。Finite, strictly positive arc-length spacing in pixels (at most one million intervals).
    search_radius: 有限で正の探索半径 [px]。Finite, strictly positive search radius per side, including background support.
    polarity: 帯の極性。Expected polarity: auto, bright or dark.
    min_contrast: 入力の輝度単位で有限かつ正。Finite, strictly positive minimum centre-to-background contrast.
    mask: 画像と同形の真偽値配列または None。Optional Boolean array with the image shape and True at readable pixels.
    include_suspect: 要確認の幅の極値も参考として返す。Return separate diagnostic suspect extrema (default False).

    輝度は全 dtype で入力単位。All dtypes use their original intensity units.
    For the previous normalized uint8 threshold, multiply it by 255 when passing raw bytes.
    曲がりでは密な点列を使う。Supply a dense polyline on bends. With None,
    trace a single thresholded band (auto polarity chooses the minority class)
    and verify the fitted direction against both edges. 左右は進行方向基準。
    An eastbound path has its left edge above it. Open paths include the last
    point. 閉路の始点は画像で最上・最左の頂点に固定し、末尾でも繰り返す。
    A closed path starts at its topmost, then leftmost vertex and repeats that
    station at the end. Neighbourhoods wrap at the seam.

    戻り値 / Returns a table dict of arrays: ``distance`` (arc length from
    the start), ``center``, ``left``, ``right`` (N×2, in traversal direction),
    ``width`` in pixels, ``quality`` (0–1, contrast and edge balance),
    ``blur_sigma`` (effective Gaussian spread in pixels), ``status``
    (``good``, ``suspect`` or ``missing``), ``valid`` (a width is available)
    and ``reason`` (uint8). ``standard_error`` estimates one standard deviation
    of width error in pixels, including sampling and the loss of precision
    when two blurred edges overlap. It is NaN when it cannot be estimated.
    standard_error は標本化と縁の重なりを含む幅の標準誤差 [px]。推定不能なら NaN。
    要確認の幅と両縁も返し、欠測では NaN、品質は 0。
    Suspect rows retain both edges and the width. Missing rows have NaN edges,
    width and blur, zero quality and False validity.
    理由 / Reason codes:
    0 good (良好), 1 no edge (縁なし), 2 near neighbour or hidden side (近接・片側遮蔽),
    3 hidden (マスクで欠測), 4 border (画面端), 5 direction (方向・端面),
    6 edge discontinuity (縁の不連続), 7 blur-limited (ぼけと雑音で縁が不確か),
    8 persistent interior dip (内部の谷), 9 shading (照明むら), 10 crossing (交差),
    11 tight closed bend (閉路の急曲がり).
    ``narrowest`` and ``widest`` contain index, distance, center and width of
    the first occurrence of each extreme among good stations, or None.
    By default only good widths are eligible. 良好な断面の最小・最大幅を返す。
    With ``include_suspect=True``, ``suspect_extrema`` gives the raw extrema of
    suspect rows for inspection. 要確認行の参考極値は別に返す。

    ``extrema_confirmed`` defaults to False for ``narrowest`` and ``widest``.
    True means the image supports that extremum up to the paired detection limit
    in ``smallest_visible``. A narrower or wider change of at least that length
    and depth would be expected to show with at least 95% probability under
    the measurement model. Smaller features can be missed even when confirmed.
    確認済みでも、長さと深さの検出限界に満たない変化は見落としうる。
    Confirmation requires full good coverage, including between stations and
    across a closed seam, with no affected mask, skipped stretch or suspect
    station. The requested step must be at most the shortest visible length.
    閉路の継ぎ目を含む全区間に良好な断面が必要。標本間隔が検出限界の長さを超えると確認しない。

    ``smallest_visible`` gives ``length_px`` along the line and ``width_change_px``
    across it, as a pair estimated from image noise, blur, step and the least
    favourable good station. With a coarser step the pair describes the limit
    at a resolving step and ``op_run`` reports the coarse spacing. It is None
    if the good stations cannot supply a finite estimate. The estimate uses
    Gaussian blur and image noise, with a raised-cosine width change as the
    reference shape. 標本化を含むガウスぼけと雑音を仮定し、余弦形の
    幅変化について長さと幅の差 [px] を組で返す。推定できない場合は None。
    自動追跡に失敗すると空の表を返す。
    Automatic tracing returns an empty table if there is no single usable path.

    両縁とその外側の地が必要。既知の遮蔽には mask を使い、複数の帯では
    極性と中心線を指定する。Both edges and exterior background must be visible.
    Use a mask for known occlusions, and supply the polarity and centre line
    for multiple bands. 画像の雑音と固定間隔の近隣断面から証拠を比較する。
    Evidence is compared to image noise across fixed-pitch neighbouring sections.
    急変の周囲には画素補間、ぼけ、雑音に応じた警戒区間を設ける。
    Edge jumps mark nearby scans as suspect over a footprint set by sampling,
    blur and noise. A normal that folds or enters the opposite side of a
    closed band makes the section suspect. 閉路の対岸を横切る断面は要確認とする。
    A Gaussian band fit can correct widths where the profile supports the model.
    ぼけの推定には画素の標本化も含む。The effective blur estimate includes sampling.
    自動追跡では端面付近を欠測にする。Automatic tracing
    flags tips where end caps can mimic side edges.

    接触・遮蔽・照明が単独の帯に見える場合は幅に偏りが残る。
    Touching bands, occlusions and lighting can produce the same profile as
    one band. Use a centreline close to the middle of the target. Widths
    below about three effective blur sigmas are suspect even after correction.
    Blur and noise can also leave a wider band's edges uncertain.
    """
    op = "measure_curved_width"
    im = np.asarray(image)
    if im.ndim != 2 or min(im.shape) < 2 or im.dtype.kind not in "buif":
        raise ValueError(f"{op}: image must be a real 2-D greyscale array of at least 2 by 2 pixels")
    if mask is not None:
        mask = np.asarray(mask)
        if mask.shape != im.shape or mask.dtype.kind != "b":
            raise ValueError(f"{op}: mask must be a boolean array with the image shape")
    if not np.isfinite(im if mask is None else im[mask]).all():
        raise ValueError(f"{op}: image must be finite at every readable pixel")
    im = im.astype(float)
    if mask is not None:
        im[~mask] = np.nan
    for name, value in (("step", step), ("search_radius", search_radius), ("min_contrast", min_contrast)):
        if np.asarray(value).dtype.kind not in "uif":
            raise ValueError(f"{op}: {name} must be a real scalar")
    step = _finite_positive(step, "step", op)
    reach = _finite_positive(search_radius, "search_radius", op)
    min_contrast = _finite_positive(min_contrast, "min_contrast", op)
    if not isinstance(polarity, str) or polarity not in ("auto", "bright", "dark"):
        raise ValueError(f"{op}: polarity must be 'auto', 'bright' or 'dark'")
    if not isinstance(include_suspect, (bool, np.bool_)):
        raise ValueError(f"{op}: include_suspect must be a boolean")
    automatic = centerline is None
    if automatic:
        path = _find_width_path(im, polarity, min_contrast)
    else:
        path = np.asarray(centerline)
        if (path.ndim != 2 or path.shape[1] != 2 or len(path) < 2 or path.dtype.kind not in "uif"
                or not np.isfinite(path).all()):
            raise ValueError(f"{op}: centerline must be a finite array of at least two (row, col) points")
        path = path.astype(float)

    closed = len(path) > 2 and np.array_equal(path[0], path[-1])
    if closed:
        # 周回の標本位相を固定 / Anchor the sampling phase to the topmost, then leftmost vertex.
        anchor = np.lexsort((path[:-1, 1], path[:-1, 0]))[0]
        path = np.r_[path[anchor:-1], path[:anchor + 1]]
    gradients = None
    if len(path) and automatic:
        # 同じ画素尺度で両縁の向きを比較 / Compare directions at the same image scale.
        if mask is None:
            smooth = ndimage.gaussian_filter(im, 1.15)
        else:
            weight = ndimage.gaussian_filter(mask.astype(float), 1.15)
            smooth = ndimage.gaussian_filter(np.where(mask, im, 0.0), 1.15) / np.where(weight > 0, weight, 1)
        gradients = np.gradient(smooth)
    if len(path):
        arc = _width_arc(path)
        distance = _width_distances(arc[-1], step)
        center, normals = _width_sections(path, arc, distance, closed, automatic)
        # 画面外を外挿しない / Bound the search by the image diagonal and never extrapolate pixels.
        intervals = int(min(reach, np.hypot(*im.shape)) / _WIDTH_SAMPLE)
        offsets = np.arange(-intervals, intervals + 1) * _WIDTH_SAMPLE
        clearance = ndimage.distance_transform_edt(mask) if mask is not None and not mask.all() else None
        edges, sigma, quality, reason, standard_error, axial_blur, coverage = _curved_width_tables(
            im, path, arc, distance, center, normals, closed, polarity, min_contrast, offsets, gradients, clearance)
    else:
        center = normals = edges = path
        distance = sigma = quality = standard_error = axial_blur = np.empty(0)
        reason = np.empty(0, dtype=np.uint8)
        coverage = _WidthCoverage(False, np.inf, -np.inf, 0., 0.)
    if closed:
        # 急曲がりの影響を光学的な近傍にも伝える / Include the optical neighbourhood of a tight bend.
        bend = reason == _WidthReason.TIGHT_BEND
        where = distance[bend]
        where = np.r_[where - distance[-1], where, where + distance[-1]]
        spread = np.tile(np.maximum(1., sigma[bend]), 3)
        near_bend = _width_intervals(distance, where - spread, where + spread)
        reason[near_bend & (quality > 0)] = _WidthReason.TIGHT_BEND
        edges[-1], normals[-1], sigma[-1], quality[-1], reason[-1] = edges[0], normals[0], sigma[0], quality[0], reason[0]
        standard_error[-1], axial_blur[-1] = standard_error[0], axial_blur[0]
    width = edges[:, 1] - edges[:, 0]
    if automatic and distance.size and not closed:
        # 骨格の端はすでに端面から後退している / Skeleton tips already sit inboard of the physical caps.
        tip = np.minimum(distance, distance[-1] - distance)
        cap = tip < np.fmax(1.25, 2 * sigma)
        reason[cap & (quality > 0)] = _WidthReason.DIRECTION
        quality[cap] = 0.
    valid = quality > 0.
    good = valid & (reason == _WidthReason.VALID)
    status = np.where(good, "good", np.where(valid, "suspect", "missing"))
    left = center + edges[:, :1] * normals
    right = center + edges[:, 1:2] * normals
    left[~valid] = right[~valid] = width[~valid] = np.nan
    sigma[~valid] = standard_error[~valid] = np.nan

    def extremum(indices, choose):
        if not indices.size:
            return None
        i = int(indices[choose(width[indices])])
        return {"index": i, "distance": float(distance[i]), "center": center[i].copy(), "width": float(width[i])}

    indices = np.flatnonzero(good)
    extrema = {"narrowest": extremum(indices, np.argmin), "widest": extremum(indices, np.argmax)}
    smallest = _width_visibility(axial_blur, standard_error, good, coverage, step)
    full = coverage.complete and good.all() and smallest is not None and step <= smallest["length_px"] <= distance[-1]
    confirmed = {"narrowest": bool(full and extrema["narrowest"]["width"] <= coverage.narrowest_bound),
                 "widest": bool(full and extrema["widest"]["width"] >= coverage.widest_bound)}
    if include_suspect:
        candidates = np.flatnonzero(valid & ~good)
        extrema["suspect_extrema"] = {"narrowest": extremum(candidates, np.argmin),
                                      "widest": extremum(candidates, np.argmax)}
    return {"distance": distance, "center": center, "left": left, "right": right,
            "width": width, "quality": quality, "blur_sigma": sigma, "standard_error": standard_error,
            "status": status, "valid": valid, "reason": reason, **extrema,
            "extrema_confirmed": confirmed, "smallest_visible": smallest}


def mm_per_px_from_reference(measured_px, known_mm):
    """既知寸法の的(スケールバー・基準穴・ゲージ)から画素ピッチ mm/px を出す(校正)。

    ``mm_per_px = known_mm / measured_px``。``measured_px`` は同じ光学系・同じ
    作動距離で **この族の op が実際に測った**値(``measure_pairs`` の ``width``、
    ``apply_metrology_model`` の ``radius`` の 2 倍など)を渡す。図面値や公称の
    倍率から置くと、作動距離が 10 % ずれれば全部の寸法が 10 % ずれる。

    - ``measured_px``, ``known_mm``: 有限で正のスカラ(それ以外は ``ValueError``)。
    - 返り値: mm/px(float、``measurement`` 型)。``pixel_to_world`` /
      ``table_px_to_mm`` に渡す。
    - 透視の効く斜め撮影では場所ごとに mm/px が変わる。この op は**平面視・一定
      倍率**の前提で 1 個の値を返すだけで、それを検証はしない。
    """
    op = "mm_per_px_from_reference"
    px = _finite_positive(measured_px, "measured_px", op)
    mm = _finite_positive(known_mm, "known_mm", op)
    return mm / px


def pixel_to_world(value_px, mm_per_px):
    """画素で測った長さ 1 個を実寸 mm にする(``value_px * mm_per_px``)。

    ``mm_per_px`` は ``mm_per_px_from_reference`` で**実測**したものを渡す。
    ``value_px`` は 0 や負でもよい(差分・偏りをそのまま換算できる)が、有限で
    あること。``mm_per_px`` は有限で正。どちらも違えば ``ValueError``。
    返り値は float(``measurement`` 型)。面積は mm/px を 2 乗して自分で掛ける
    (この op は長さだけ)。
    """
    op = "pixel_to_world"
    v = _real_scalar(value_px, "value_px", op)
    k = _finite_positive(mm_per_px, "mm_per_px", op)
    return v * k


#: ``table_px_to_mm`` が既定で換算する列。この族の結果表に現れる **長さ [px]** だけ
#: (位置 ``pos`` / ``row`` / ``col`` / 角度 ``phi`` は換算しない)。
PX_LENGTH_KEYS = ("width", "radius", "dist", "rms", "ra", "rb", "l1", "l2")


def table_px_to_mm(table, mm_per_px, keys=PX_LENGTH_KEYS):
    """計測結果の表(``measure_pairs`` / ``apply_metrology_model`` の返り)に mm 列を足す。

    ``keys`` にある数値の列 ``k`` ごとに ``k_mm = k * mm_per_px`` を **追加**する
    (px の列は残す。消すと来歴が切れる)。``apply_metrology_model`` の各行は
    ``params`` dict の中に ``radius`` / ``l1`` … を持つので、そこも見る。
    入力は list[dict] か dict 1 個。**浅い複製**を返し、入力は変えない。

    - 数値でない列・無い列は黙って飛ばす(換算できたかは ``k_mm`` の有無で分かる)。
    - ``mm_per_px`` は有限で正(``mm_per_px_from_reference`` の値)。
    - ``rms`` は当てはめ残差 [px] なので mm にしておくと公差と直接比べられる。
    - 空の表(``[]`` / ``{}``)は ``ValueError``(行が 1 件も無いことを換算の後ろへ隠さない)。
    """
    op = "table_px_to_mm"
    k = _finite_positive(mm_per_px, "mm_per_px", op)
    keys = tuple(keys)

    def _conv(d):
        if not isinstance(d, dict):
            raise ValueError("%s: each row must be a dict, got %r" % (op, type(d).__name__))
        out = dict(d)
        for key in keys:
            v = d.get(key)
            if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
                out[key + "_mm"] = float(v) * k
        p = d.get("params")
        if isinstance(p, dict):
            out["params"] = _conv(p)
        return out

    # ★空の表は名指しで拒否する(2026-10-12 の空入力の方針 A)。空 list を空 list で返すと、
    #   測定が 1 件も取れなかったことが mm 換算の後ろで見えなくなる。
    if isinstance(table, dict):
        if not table:
            raise ValueError("%s: table is empty — pass a non-empty dict or list of dicts" % op)
        return _conv(table)
    if isinstance(table, (list, tuple)):
        if len(table) == 0:
            raise ValueError("%s: table is empty — pass at least one row" % op)
        return [_conv(d) for d in table]
    raise ValueError("%s: table must be a dict or a list of dicts, got %r"
                     % (op, type(table).__name__))
