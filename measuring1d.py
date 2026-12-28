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

import numpy as np
from lazy_scipy import lazy_attribute, ndimage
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


def _width_stations(path, step, closed, automatic):
    """折れ線の等間隔点と右法線 / Polyline stations and right-facing normals."""
    dr, dc = np.diff(path, axis=0).T
    lengths = np.hypot(dr, dc)
    if (lengths == 0).any():
        raise ValueError("measure_curved_width: consecutive centerline points must be distinct")
    arc = np.r_[0., np.cumsum(lengths)]
    total = arc[-1]
    if not np.isfinite(total) or not np.isfinite(total / step) or total / step > 1_000_000:
        raise ValueError("measure_curved_width: centerline and step must describe at most one million intervals")
    distance = step * np.arange(max(1, int(np.ceil(total / step))))
    distance = np.r_[distance[distance < total], total]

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
    return distance, points_at(distance), normals


def _half_height_edge(x, signal, peak, sign, ground):
    """局所半値でエッジを精密化 / Refine a resolved edge at its local half height."""
    u = (x - peak) * sign
    inside = (u >= 1.25) & (u <= 2.5)
    if not inside.any():
        return peak
    level = (np.mean(signal[inside]) + ground) / 2
    y = (signal - level) * sign
    cross = np.flatnonzero((y[:-1] <= 0) & (y[1:] > 0) & (np.abs(u[:-1]) <= 1))
    if not len(cross):
        return peak
    i = cross[np.argmin(np.abs(u[cross]))]
    return x[i] - 0.25 * y[i] / (y[i + 1] - y[i])


class _WidthReason(IntEnum):
    VALID = 0
    NO_EDGE = 1
    AMBIGUOUS = 2
    HIDDEN = 3
    BORDER = 4
    DIRECTION = 5
    OUTLIER = 6


def _width_pairs(profile, offsets, missing, polarity, min_contrast):
    """中心を挟む上位二対 / Find the two strongest admissible pairs bracketing the centre."""
    mid = len(offsets) // 2
    if missing[mid]:
        return [], missing[mid]
    # 欠測をまたがず、見えている中央区間だけで検出 / Use only the connected readable interval.
    hidden = np.flatnonzero(missing)
    boundary = np.searchsorted(hidden, mid)
    start = hidden[boundary - 1] + 1 if boundary else 0
    stop = hidden[boundary] if boundary < len(hidden) else len(offsets)
    left_limit = missing[start - 1] if start else _WidthReason.NO_EDGE
    right_limit = missing[stop] if stop < len(offsets) else _WidthReason.NO_EDGE
    if stop - start < 3:
        return [], max(left_limit, right_limit)
    x = offsets[start:stop]
    sm = ndimage.gaussian_filter1d(profile[start:stop], 0.65 / 0.25, mode="nearest")
    peaks = [(x[0] + p * 0.25, abs(amp), up)
             for p, amp, up in _edge_peaks(sm, 0.25, min_contrast, floor=0)]
    split = np.searchsorted([p[0] for p in peaks], 0.0)
    reason = _WidthReason.NO_EDGE
    candidates = []
    for left, l_amp, rising in peaks[:split]:
        if polarity != "auto" and rising != (polarity == "bright"):
            continue
        if left - x[0] < 1.5 or x[-1] < abs(left) / 3 + 1.5:
            reason = max(reason, left_limit if left - x[0] < 1.5 else right_limit)
        for right, r_amp, falling in peaks[split:]:
            width = right - left
            if rising == falling or abs(right + left) > max(0.85, 0.50 * width):
                continue
            # 両縁の外側に観測された地を要求 / Require observed background beyond each edge.
            if left - x[0] < 1.5 or x[-1] - right < 1.5:
                reason = max(reason, left_limit if left - x[0] < 1.5 else right_limit)
                continue
            sign = 1 if rising else -1
            ground_left = np.mean(sm[(x >= left - 2.5) & (x <= left - 1.25)])
            ground_right = np.mean(sm[(x >= right + 1.25) & (x <= right + 2.5)])
            local = sign * sm
            middle = (x >= left + 0.5) & (x <= right - 0.5)
            contrast = local[mid - start] - max(sign * ground_left, sign * ground_right)
            if contrast < min_contrast:
                continue

            # 溝や弱い縁のすぐ先の立ち上がりは別の帯の手がかり / Inspect shallow gaps
            # and a rapid return to the foreground just beyond a weak edge.
            raw = sign * profile[start:stop][middle]
            crest = np.minimum(np.maximum.accumulate(raw), np.maximum.accumulate(raw[::-1])[::-1])
            weak, strong = sorted((l_amp, r_amp))
            extra = np.any(crest - raw > 0.08 * strong)
            if weak < 0.55 * strong:
                outside = (x - right) if r_amp < l_amp else (left - x)
                beyond = local[(outside >= 0.5) & (outside <= 3.0)]
                if l_amp <= r_amp:
                    beyond = beyond[::-1]
                extra |= np.any(beyond[1:] - np.minimum.accumulate(beyond)[:-1] > 0.15 * strong)
            lo, hi = left, right
            if width >= 4.5:
                lo = _half_height_edge(x, local, left, 1, sign * ground_left)
                hi = _half_height_edge(x, local, right, -1, sign * ground_right)
            score = weak / strong / (1 + min_contrast / contrast)
            candidates.append((lo, hi, score, extra))
    for right, _, falling in peaks[split:]:
        if polarity == "auto" or falling != (polarity == "bright"):
            if x[-1] - right < 1.5 or -x[0] < right / 3 + 1.5:
                reason = max(reason, right_limit if x[-1] - right < 1.5 else left_limit)
    candidates.sort(key=lambda pair: -pair[2])
    return candidates[:2], reason


def _scan_width(im, shape, point, normal, offsets, polarity, min_contrast):
    """画像端とマスクを区別して法線を走査 / Scan the normal, distinguishing border and mask."""
    coords = point + offsets[:, None] * normal
    tangent = np.array([-normal[1], normal[0]])
    taps = coords[:, None, :] + np.array([-0.75, 0., 0.75])[None, :, None] * tangent
    scan = ndimage.map_coordinates(im, taps.transpose(2, 0, 1), order=1, mode="constant", cval=np.nan)
    profile = scan @ np.array([0.25, 0.5, 0.25])
    # 接線側のタップが欠けても法線上に証拠があれば使う / Fall back to the visible normal.
    profile = np.where(np.isfinite(profile), profile, scan[:, 1])
    outside = np.any((coords < 0) | (coords > shape - 1), axis=1)
    missing = np.where(np.isfinite(profile), 0, np.where(outside, _WidthReason.BORDER, _WidthReason.HIDDEN))
    return _width_pairs(profile, offsets, missing, polarity, min_contrast)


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


def _width_path_bends(distance, normals, closed, i, width):
    """幅と同じ尺度で接線の変化を見る / Check whether the path turns over the scale of the width."""
    d = distance[i] + width * np.array([-0.5, -0.25, 0.25, 0.5])
    if closed:
        d %= distance[-1]
    d = d.clip(0, distance[-1])
    after = np.searchsorted(distance, d, side="right").clip(1, len(distance) - 1)
    before = after - 1
    fraction = (d - distance[before]) / (distance[after] - distance[before])
    neighbours = normals[before] + fraction[:, None] * (normals[after] - normals[before])
    return np.any(neighbours @ normals[i] < 0.985)


def _width_neighbours(distance, closed, reach):
    """周回経路では端点の重複を除いて近傍を回す / Wrap neighbourhoods without double-counting the seam."""
    count = len(distance) - int(closed)
    indices = np.arange(count)
    arc = distance[:count]
    if closed:
        arc = np.concatenate((arc - distance[-1], arc, arc + distance[-1]))
        indices = np.tile(indices, 3)
        reach = np.minimum(reach, 0.49 * distance[-1])
    lo = np.searchsorted(arc, distance[:count] - reach)
    hi = np.searchsorted(arc, distance[:count] + reach, side="right")
    for i, (a, b) in enumerate(zip(lo, hi)):
        yield indices[a:b], arc[a:b] - distance[i]


def _resolve_width_pairs(distance, closed, best, second, reason):
    """拮抗する候補は近隣の一意な縁で照合 / Resolve tied pairs using uniquely supported neighbouring edges."""
    uncertain = second[:, 2] >= 0.76 * best[:, 2]
    clear = (reason == _WidthReason.VALID) & ~uncertain & ~best[:, 3].astype(bool)
    for i, (near, delta) in enumerate(_width_neighbours(distance, closed, 4.0)):
        if reason[i] != _WidthReason.VALID:
            continue
        if uncertain[i]:
            support = near[clear[near]]
            allowance = 1.15 + 0.6 * np.abs(delta[clear[near]])
            primary = np.any(np.max(np.abs(best[support, :2] - best[i, :2]), axis=1) <= allowance)
            runner = np.any(np.max(np.abs(best[support, :2] - second[i, :2]), axis=1) <= allowance)
            if runner and not primary:
                best[i] = second[i]
            elif primary == runner:
                reason[i] = _WidthReason.AMBIGUOUS
        if best[i, 3]:
            reason[i] = _WidthReason.AMBIGUOUS


def _extend_width_crossings(tilt, reason, closed):
    """片縁が同じ向きへ続く交差部 / Follow a crossing into adjoining stations with one tilted edge."""
    ambiguous = reason == _WidthReason.AMBIGUOUS
    valid = reason == _WidthReason.VALID
    for sign in (-1, 1):
        seeds = ambiguous & (tilt == 2 * sign)
        if not seeds.any():
            continue
        labels, _ = ndimage.label(seeds | (valid & (tilt == sign)))
        runs = np.unique(labels[seeds])
        if closed and labels[0] and labels[-2] and np.isin([labels[0], labels[-2]], runs).any():
            runs = np.r_[runs, labels[0], labels[-2]]
        reason[valid & np.isin(labels, runs)] = _WidthReason.AMBIGUOUS


def _width_discontinuities(distance, closed, edges, reason):
    """急変を伴う局所的な幅の逸脱 / Find width excursions accompanied by edge discontinuities."""
    widths = edges[:, 1] - edges[:, 0]
    valid = reason == _WidthReason.VALID
    jumps = np.zeros(len(distance), bool)
    nearest = np.flatnonzero(valid[:len(distance) - int(closed)])
    following = nearest[1:]
    previous = nearest[:-1]
    spacing = distance[following] - distance[previous]
    if closed and len(nearest):
        following = np.r_[following, nearest[0]]
        previous = np.r_[previous, nearest[-1]]
        spacing = np.r_[spacing, distance[-1] - distance[nearest[-1]] + distance[nearest[0]]]
    change = edges[following] - edges[previous]
    diff = np.abs(change)
    large = np.max(diff, axis=1) > 1.0 + 0.8 * spacing
    jumps[following[large]] = True
    jumps[previous[large]] = True
    # 片縁の飛びと復帰で挟まれた区間 / Opposite jumps of the same edge bracket a suspect run.
    one_side = large & (np.min(diff, axis=1) < 0.65) & (spacing <= 4.0)
    boundaries = np.flatnonzero(one_side)
    if closed and len(boundaries) > 1:
        boundaries = np.r_[boundaries, boundaries[0]]
    for a, b in zip(boundaries[:-1], boundaries[1:]):
        if np.min(change[a] * change[b]) >= 0 or np.max(np.abs(change[a] + change[b])) > 1.0:
            continue
        lo, hi = following[a], previous[b]
        span = slice(lo, hi + 1)
        if closed and lo > hi:
            span = np.r_[np.arange(lo, len(distance) - 1), np.arange(hi + 1)]
        stations = reason[span]
        reason[span] = np.where(stations == _WidthReason.VALID, _WidthReason.AMBIGUOUS, stations)
    reach = 0.9 * np.maximum(8.0, widths[:len(distance) - int(closed)])
    for i, (near, delta) in enumerate(_width_neighbours(distance, closed, reach)):
        if reason[i] != _WidthReason.VALID or not jumps[near].any():
            continue
        outside = max(2.0, 0.25 * widths[i])
        before = near[(delta < -outside) & valid[near]]
        after = near[(delta > outside) & valid[near]]
        if before.size and after.size:
            reference = np.array([np.median(widths[before]), np.median(widths[after])])
            error = widths[i] - reference
            if (error[0] * error[1] > 0 and np.all(np.abs(error) > np.maximum(2.0, 0.16 * reference))):
                reason[i] = _WidthReason.OUTLIER
        if jumps[i] and reason[i] == _WidthReason.VALID:
            # 片縁だけの飛び / A jump of just one side is evidence of another structure.
            other = near[valid[near] & (np.abs(delta) <= 2.0)]
            changes = np.sort(np.abs(edges[other] - edges[i]), axis=1)
            if np.any((changes[:, 0] < 0.65) & (changes[:, 1] > 2.0)):
                reason[i] = _WidthReason.AMBIGUOUS


def measure_curved_width(image, centerline=None, *, step=1.0, search_radius=40.0,
                         polarity="auto", min_contrast=0.10, mask=None):
    """曲線の法線ごとに両縁、幅、品質、最小値と最大値を返す。

    Measure both edges and the width normal to an ordered centre line, in pixels.

    image: 実数の 2×2 以上の画像。Real 2-D greyscale array, at least 2×2, finite at readable pixels.
    centerline: (row, col) の点列または None。Finite N×2 (row, col) array with N ≥ 2 and distinct consecutive points.
    step: 有限で正の標本間隔 [px]。Finite, strictly positive arc-length spacing in pixels (at most one million intervals).
    search_radius: 有限で正の探索半径 [px]。Finite, strictly positive search radius per side, including background support.
    polarity: 帯の極性。Expected polarity: auto, bright or dark.
    min_contrast: 入力の輝度単位で有限かつ正。Finite, strictly positive minimum edge and centre-to-background contrast.
    mask: 画像と同形の真偽値配列または None。Optional Boolean array with the image shape and True at readable pixels.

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
    ``width`` in pixels, ``quality`` (0–1, contrast and edge balance, not a
    probability), ``valid`` and ``reason`` (uint8). 欠測の両縁と幅は NaN、品質は 0。
    A missing pair has NaN edges and width, zero quality and False validity.
    理由 / Reason codes:
    0 valid (有効), 1 no edge (縁なし), 2 ambiguous (複数候補・交差),
    3 hidden (マスクで欠測), 4 border (画面端), 5 direction (方向・端面),
    6 outlier (縁の不連続を伴う局所逸脱).
    ``narrowest`` and ``widest`` contain index, distance, center and width of
    the first valid extremum, or None. 自動追跡に失敗すると空の表を返す。
    Automatic tracing returns an empty table if there is no single usable path.

    両縁とその外側の地が必要。既知の遮蔽には mask を使い、複数の帯では
    極性と中心線を指定する。Both edges and exterior background must be visible.
    Use a mask for known occlusions, and supply the polarity and centre line
    for multiple bands. Competing pairs need support from nearby sections or
    are marked ambiguous. 自動追跡では端面付近を欠測にする。Automatic tracing
    flags tips where end caps can mimic side edges.

    実測された限界 / Measured limits on pixel-integrated pictures:
    a touching 7.6 px neighbour gave 17.00 px for a 9.4 px target, and a 0.10 px
    gap gave 17.10 px at one pixel phase. Without a resolvable gap, an edge
    jump, or an incompatible edge direction, a union can look like one band.
    On a short path within a shallow crossing, a 19.2 px band at slope 0.10
    gave 19.30 px for an 11.3 px target. A 14.2 px target with 3.8 px hidden
    gave 10.36 px when the path covered only the occluded section.
    A 3.00 px band with Gaussian blur of sigma 2.35 px gave 5.39 px.
    接触部・浅い交差・遮蔽・ぼけでは、画像から区別できないと幅の偏りが残る。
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
    distance, center, normals = _width_stations(path, step, closed, automatic) if len(path) else (np.empty(0), path, path)
    count = len(center)
    best = np.full((count, 4), np.nan)
    second = best.copy()
    reason = np.full(count, _WidthReason.DIRECTION, dtype=np.uint8)
    tilt = np.zeros(count, dtype=np.int8)
    # 画面外を外挿しない / Cap the search by the image diagonal and never extrapolate pixels.
    intervals = int(4 * min(reach, np.hypot(*im.shape)))
    offsets = np.arange(-intervals, intervals + 1) * 0.25
    shape = np.array(im.shape)
    if count:
        # 同じ画素尺度で両縁の向きを比較 / Compare directions at the same image scale.
        if mask is None:
            smooth = ndimage.gaussian_filter(im, 1.15)
        else:
            weight = ndimage.gaussian_filter(mask.astype(float), 1.15)
            smooth = ndimage.gaussian_filter(np.where(mask, im, 0.0), 1.15) / np.where(weight > 0, weight, 1)
        gradients = np.gradient(smooth)
    for i, (point, normal) in enumerate(zip(center[:count - int(closed)], normals)):
        if not normal.any():
            continue
        pairs, failure = _scan_width(im, shape, point, normal, offsets, polarity, min_contrast)
        if not pairs:
            reason[i] = failure
            continue
        tangent = np.array([-normal[1], normal[0]])
        if automatic:
            correction = _width_normal_correction(gradients, point, normal, tangent, pairs[0])
            if abs(correction) > 0.025:
                corrected = np.cos(correction) * normal + np.sin(correction) * tangent
                pairs, failure = _scan_width(im, shape, point, corrected, offsets, polarity, min_contrast)
                if not pairs:
                    reason[i] = failure if failure != _WidthReason.NO_EDGE else _WidthReason.DIRECTION
                    continue
                normals[i] = corrected
                tangent = np.array([-corrected[1], corrected[0]])
        admissible = []
        for pair in pairs:
            edge_coords = point + np.asarray(pair[:2])[:, None] * normals[i]
            slopes = _edge_slopes(gradients, edge_coords, normals[i], tangent)
            # 幅が広いほど斜めに測る誤差が増える / Obliquity has a bigger effect on wider bands.
            limit = min(0.9, np.sqrt(2.8 / (pair[1] - pair[0]))) if automatic else 1.1
            if np.any(np.abs(slopes) > limit):
                continue
            lean = int(np.sum(np.sign(slopes[np.abs(slopes) > 0.18])))
            # 曲がった帯の両縁が傾く場合を許す / On a bend, side edges may legitimately lean.
            if lean and not automatic and _width_path_bends(distance, normals, closed, i, pair[1] - pair[0]):
                lean = 0
            if abs(lean) == 2:
                reason[i] = _WidthReason.DIRECTION if automatic else _WidthReason.AMBIGUOUS
                tilt[i] = lean
                continue
            admissible.append((pair, lean))
        if admissible:
            best[i], tilt[i] = admissible[0]
            if len(admissible) == 2:
                second[i] = admissible[1][0]
            reason[i] = _WidthReason.VALID

    _resolve_width_pairs(distance, closed, best, second, reason)
    if not automatic:
        _extend_width_crossings(tilt, reason, closed)
    _width_discontinuities(distance, closed, best[:, :2], reason)
    width = best[:, 1] - best[:, 0]
    measured = width[reason == _WidthReason.VALID]
    if automatic and measured.size and not closed:
        # 端面の勾配が側面に見える区間 / Invalidate the tip zone where a cap can mimic a side edge.
        tip = np.minimum(distance, distance[-1] - distance)
        reason[(reason == _WidthReason.VALID) & (tip < 0.75 * np.median(measured))] = _WidthReason.DIRECTION
    if closed:
        best[-1], normals[-1], width[-1], reason[-1] = best[0], normals[0], width[0], reason[0]
    valid = reason == _WidthReason.VALID
    left = center + best[:, :1] * normals
    right = center + best[:, 1:2] * normals
    left[~valid] = right[~valid] = width[~valid] = np.nan
    quality = np.where(valid, best[:, 2], 0.0)
    indices = np.flatnonzero(valid)

    def extremum(choose):
        if not indices.size:
            return None
        i = int(indices[choose(width[indices])])
        return {"index": i, "distance": float(distance[i]), "center": center[i].copy(), "width": float(width[i])}

    return {"distance": distance, "center": center, "left": left, "right": right,
            "width": width, "quality": quality, "valid": valid, "reason": reason,
            "narrowest": extremum(np.argmin), "widest": extremum(np.argmax)}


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
