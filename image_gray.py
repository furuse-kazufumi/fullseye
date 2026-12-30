"""グレー値統計/特徴/ヒストグラム(HALCON "Image" chapter の genuine 実装, numpy).

領域(mask, bool 2D)内のグレー値統計を本物のアルゴリズムで実装。
image = 2D float64 [0,1]、region = bool 2D(省略時は全域)。
"""
from __future__ import annotations

import native_kernels
import numpy as np
from backend_safe import empty_region_notice, measurement_notice, require_int_param
from operator_options import rail


# 合成部品の平均の偏り / Mean bias on the synthetic part: 2% × 25% overshoot = 0.5% full scale.
_CLIPPED_FRACTION_DENOMINATOR = 50


def _check_full_scale(raw, mask, scale, name, statistic, *, selected=None):
    """選択画素の上限を確認する。 / Check the upper rail of the selected samples."""
    ceiling, stored_scale, explicit = scale
    if ceiling is None:
        return
    if not explicit:
        # 飽和のない画像ではマスクを作らない。 / Skip the mask allocation for an unsaturated image.
        if selected is None and raw.max() < ceiling:
            return
        # 64 bit 整数の上限は元の型で比較する。 / Compare the rail in the original integer type.
        if selected is not None and raw.dtype.itemsize < 8:
            at_rail = np.count_nonzero(selected == ceiling)
        else:
            hits = raw == ceiling
            hits &= mask
            at_rail = np.count_nonzero(hits)
        above = 0
    else:
        pixels = raw[mask]
        at_rail = np.count_nonzero(pixels == ceiling)
        above = np.count_nonzero(pixels > ceiling)
    if not (at_rail or above):
        return
    size = selected.size if selected is not None else np.count_nonzero(mask)
    _report_full_scale(name, statistic, stored_scale, at_rail, size, above, picture=raw)


def _report_full_scale(name, statistic, full_scale, at_rail, size, above, *, picture, part_count=None):
    """画素数を知らせ、呼び出しごとに記録する。 / Report the facts and record them for each call."""
    from fullseye.misfit import measurement

    reading = {"sum": ("sum", "合計"), "mean": ("mean", "平均"), "both": ("mean and sum", "平均と合計")}[statistic]
    where = "" if part_count is None else f" across {part_count} part(s)"
    where_ja = "" if part_count is None else f"部品 {part_count} 個の"
    recovery = ("Check the sensor range and exposure.", "センサーの範囲と露光を確認してください。")
    if above:
        over_notice = measurement(name, f"{above} of {size} selected pixels{where} exceed the declared full_scale {full_scale}",
                    f"{where_ja}選択画素 {size} 個中 {above} 個が指定上限 {full_scale} を超えています",
                    picture=picture, kind="above full scale",
                    returned=("The reading uses the stored samples.", "測定値には保存された画素値を使います。"),
                    recovery=recovery)
    if at_rail and _CLIPPED_FRACTION_DENOMINATOR * at_rail >= size:
        conclusion = ("are clipped and are lower bounds" if statistic == "both" else "is clipped and is a lower bound")
        return measurement(name, f"{at_rail} of {size} selected pixels{where} are at full scale {full_scale}",
                    f"{where_ja}選択画素 {size} 個中 {at_rail} 個が上限 {full_scale} に達しています",
                    picture=picture, kind="saturation",
                    returned=(f"The {reading[0]} {conclusion} if the samples hit the sensor limit.",
                              f"センサーが飽和している場合、{reading[1]}はクリップされており、真値の下限です。"),
                    recovery=recovery)
    return over_notice if above else None


def _img(a):
    return np.asarray(a, dtype=np.float64)


def _checked(image, region, op):
    """台帳の入口の検査: 空・非 2-D・非有限・形の違う領域は ValueError。"""
    im = _img(image)
    if im.size == 0:
        raise ValueError("%s: image is empty — pass at least one pixel" % op)
    if im.ndim != 2:
        raise ValueError(
            "%s: image must be a 2-D grayscale array; RGB/RGBA images are not accepted" % op
        )
    if not np.isfinite(im).all():
        raise ValueError("%s: image must contain only finite grayscale values" % op)
    if region is not None and np.shape(region) != im.shape:
        raise ValueError("%s: region shape %r differs from the image %r"
                         % (op, np.shape(region), im.shape))
    return im


def _mask(region, shape):
    if region is None:
        return np.ones(shape, bool)
    return np.asarray(region, bool)


def _require_unit_range(vals, op, slack=0.0):
    """[0, 1] に固定した表へ入れる画素の検査。外の値は捨てられるか端の階級に集まり、別の像の表になる。"""
    if vals.size and (vals.min() < -slack or vals.max() > 1.0 + slack):
        raise ValueError("%s: gray values must lie in [0, 1], got %.6g .. %.6g"
                         % (op, vals.min(), vals.max()))


def area_center_gray(image, region=None, *, full_scale=None):
    """灰色値を重みとした質量と重心 ``(row, col)`` を返す(area_center_gray)。

    ``region`` を渡すとその画素だけを数える。質量が 0 なら ``area`` が 0.0 で重心は原点を返す
    とともに知らせを出す。空の入力(``image`` が 0 要素)は ValueError。
    The centroid is in pixels. A zero or negligible total weight triggers a warning.
    指定上限または整数型の最大値に達した画素が領域の 2% 以上なら、合計の飽和を知らせる。
    At 2% or more at the upper rail, warn that the grey sum may be clipped. On a synthetic part
    with each saturated sample 25% of full scale over the rail, this is a 0.5%-of-full-scale
    bias in the mean. Actual bias depends on the unknown values above the rail.
    Set ``full_scale`` in stored sample units for a sensor with a smaller range. Values
    above it also trigger a warning. Floating-point arrays without stored integer
    sample information need an explicit full scale.
    """
    im = _checked(image, region, "area_center_gray"); m = _mask(region, im.shape)
    raw = np.asarray(image)
    _check_full_scale(raw, m, rail(raw, full_scale, "area_center_gray"), "area_center_gray", "sum")
    g = np.where(m, im, 0.0)
    total = g.sum()
    if total <= 1e-12:
        if m.any():
            from fullseye.misfit import measurement

            measurement("area_center_gray", f"total grey weight {total:g} is too small to define a centroid",
                        f"灰色値の重みの合計 {total:g} は重心を求めるには小さすぎます",
                        picture=raw, kind="zero grey weight",
                        returned=("Returned the origin with zero weight.", "重み 0 と原点を返しました。"),
                        recovery=("Check the selection and pass foreground pixels with positive total intensity.",
                                  "選択範囲を確認し、灰色値の合計が正の前景画素を渡してください。"))
        else:
            empty_region_notice("area_center_gray", picture=raw)
        return {"area": 0.0, "row": 0.0, "column": 0.0}
    rows = np.arange(im.shape[0])[:, None]
    columns = np.arange(im.shape[1])
    return {"area": float(total), "row": float((g * rows).sum() / total),
            "column": float((g * columns).sum() / total)}


def moments_gray_plane(image, region=None):
    """1 次グレーモーメント(平面近似係数 alpha,beta,mean)(moments_gray_plane)。

    平面を一意に決められない画素配置では知らせを出す。傾きは階調/px。
    Slopes are grey levels per pixel. A rank-deficient arrangement triggers a warning.
    """
    im = _checked(image, region, "moments_gray_plane"); m = _mask(region, im.shape)
    rr, cc = np.mgrid[0:im.shape[0], 0:im.shape[1]]
    r = rr[m].astype(float); c = cc[m].astype(float); g = im[m]
    if not g.size:
        empty_region_notice("moments_gray_plane", "the selected pixels do not determine a plane because the region is empty",
                            "領域が空なので平面を決められません")
        return {"alpha": 0.0, "beta": 0.0, "mean": float("nan")}
    A = np.column_stack([c - c.mean(), r - r.mean(), np.ones_like(c)])
    coef, _, rank, _ = np.linalg.lstsq(A, g, rcond=None)
    if rank < 3:
        measurement_notice("moments_gray_plane", "the selected pixels do not determine a plane",
                           "選んだ画素では平面を決められません")
    # Mean = 領域の平均グレー値(重心での値), alpha/beta = 列/行方向の勾配
    return {"alpha": float(coef[0]), "beta": float(coef[1]), "mean": float(g.mean())}


def elliptic_axis_gray(image, region=None):
    """グレー値重み 2 次モーメントの等価楕円 (ra, rb, phi)(elliptic_axis_gray)。

    固有値がほぼ等しい場合、画素化や丸めで phi が変わる。
    Equal or nearly equal weighted moments leave phi sensitive to sampling and roundoff.
    重み不足や区別できない主軸では知らせを出す。半軸は px、角度は rad。
    Semi-axes are in pixels and the angle is in radians. Negligible mass or an unresolved axis triggers a warning.
    """
    im = _checked(image, region, "elliptic_axis_gray"); m = _mask(region, im.shape)
    g = np.where(m, im, 0.0); s = g.sum()
    rr, cc = np.mgrid[0:im.shape[0], 0:im.shape[1]]
    if s <= 1e-12:
        if m.any():
            measurement_notice("elliptic_axis_gray", "the total grey weight is too small to define an ellipse",
                               "灰色値の重みの合計が小さすぎて楕円を決められません")
        else:
            empty_region_notice("elliptic_axis_gray")
        return {"ra": 0.0, "rb": 0.0, "phi": 0.0}
    r0 = (g * rr).sum() / s; c0 = (g * cc).sum() / s
    m20 = (g * (cc - c0) ** 2).sum() / s
    m02 = (g * (rr - r0) ** 2).sum() / s
    m11 = (g * (cc - c0) * (rr - r0)).sum() / s
    cov = np.array([[m20, m11], [m11, m02]])
    w, v = np.linalg.eigh(cov)
    w = np.clip(w, 0, None)
    ra = float(2 * np.sqrt(w[1])); rb = float(2 * np.sqrt(w[0]))
    phi = float(np.arctan2(v[1, 1], v[0, 1]))
    if w[1] - w[0] <= 8 * np.finfo(w.dtype).eps * w[1]:
        from fullseye.misfit import uncertain_axis

        uncertain_axis("elliptic_axis_gray", "weighted region", "灰色値で重み付けした領域", phi,
                       radians=True, placeholder=w[1] == 0)
    return {"ra": ra, "rb": rb, "phi": phi}


def gray_histo(image, region=None, bins=256):
    """灰色値のヒストグラムを絶対度数と相対度数で返す(gray_histo)。

    範囲は ``[0, 1]`` に固定する。範囲の外の画素があると ValueError(``np.histogram`` は外の値を
    黙って捨て、8 bit の画像を渡すとほぼ空の表が返るため)。
    空の入力(``image`` が 0 要素)は ValueError。
    空の領域では相対度数を求められないため知らせを出す。
    An empty region triggers a warning for the undefined relative frequencies.
    """
    im = _checked(image, region, "gray_histo"); m = _mask(region, im.shape)
    vals = im[m]
    _require_unit_range(vals, "gray_histo")
    bins = require_int_param(bins, "bins", "gray_histo", minimum=1)
    hist, edges = native_kernels.histogram(vals, bins, 0.0, 1.0)
    if vals.size == 0:
        empty_region_notice("gray_histo")
    rel = hist / max(1, hist.sum())
    return {"absolute": hist, "relative": rel, "edges": edges}


def gray_histo_range(image, region=None, minv=0.0, maxv=1.0, bins=256):
    """指定レンジのグレーヒストグラム(gray_histo_range)。"""
    im = _checked(image, region, "gray_histo_range"); m = _mask(region, im.shape)
    hist, edges = native_kernels.histogram(im[m], int(bins), float(minv), float(maxv))
    return {"absolute": hist, "edges": edges, "min": float(minv), "max": float(maxv)}


def gray_features(image, region=None, *, full_scale=None):
    """領域のグレー特徴(mean/deviation/min/max/median/area)(gray_features)。

    面積は画素数。空の領域では知らせを出して全て 0 を返す。
    Area is the pixel count. An empty region returns zeros with a warning.
    指定上限または整数型の最大値に達した画素が領域の 2% 以上なら、平均の飽和を知らせる。
    At 2% or more at the upper rail, warn that the mean may be clipped. See
    :func:`area_center_gray` for the synthetic bias behind this threshold.
    Set ``full_scale`` in stored sample units for a sensor with a smaller range. Values
    above it also trigger a warning. Floating-point arrays without stored integer
    sample information need an explicit full scale.
    部品ごとの表には ``object_table(..., features="gray")`` を使う。
    For multiple labeled parts, use ``object_table(..., features="gray")``.

    Examples
    --------
    >>> result = gray_features([[0, 2], [4, 6]], [[False, True], [True, False]])
    >>> assert result["mean"] == 3.0 and result["area"] == 2.0
    """
    im = _checked(image, region, "gray_features"); m = _mask(region, im.shape)
    v = im[m]
    raw = np.asarray(image)
    scale = rail(raw, full_scale, "gray_features")
    if v.size == 0:
        empty_region_notice("gray_features", picture=raw)
        return {k: 0.0 for k in ("mean", "deviation", "min", "max", "median", "area")}
    maximum = float(v.max())
    if scale[0] is not None and maximum >= scale[0]:
        _check_full_scale(raw, m, scale, "gray_features", "mean", selected=v)
    return {"mean": float(v.mean()), "deviation": float(v.std()), "min": float(v.min()),
            "max": maximum, "median": float(np.median(v)), "area": float(v.size)}


def gray_projections(image, region=None):
    """灰色値の行ごとと列ごとの平均を返す(gray_projections)。

    ``horizontal`` は長さ H(各行の平均)、``vertical`` は長さ W(各列の平均)。``region`` の
    画素だけで平均し、領域の画素が 1 つも無い行と列は 0.0 を返す(理由: 平均する画素が無い)。
    空の入力(``image`` が 0 要素)は ValueError。
    該当する行や列があれば知らせを出す。 Rows or columns with no selected pixels trigger a warning.
    """
    im = _checked(image, region, "gray_projections"); m = _mask(region, im.shape)
    g = np.where(m, im, 0.0)
    rows, cols = m.sum(axis=1), m.sum(axis=0)
    if not rows.any():
        empty_region_notice("gray_projections")
    elif not rows.all() or not cols.all():
        measurement_notice("gray_projections", "some rows or columns have no selected pixels to average",
                           "平均を求める画素が無い行または列があります")
    return {"horizontal": g.sum(axis=1) / np.maximum(rows, 1),
            "vertical": g.sum(axis=0) / np.maximum(cols, 1)}


def histo_2dim(image1, image2, region=None, bins=64):
    """2 チャネルの 2 次元ヒストグラム(histo_2dim)。範囲は ``[0, 1]``、外の画素があれば ValueError。"""
    a = _checked(image1, region, "histo_2dim")
    b = _checked(image2, None, "histo_2dim")
    if b.shape != a.shape:
        raise ValueError(
            "histo_2dim: image1 and image2 must have the same shape, got %r and %r"
            % (a.shape, b.shape)
        )
    m = _mask(region, a.shape)
    _require_unit_range(a[m], "histo_2dim", 1e-9); _require_unit_range(b[m], "histo_2dim", 1e-9)
    a, b = np.clip(a, 0.0, 1.0), np.clip(b, 0.0, 1.0)          # rounding only
    H, _, _ = np.histogram2d(a[m], b[m], bins=int(bins), range=[[0, 1], [0, 1]])
    return H


def gen_cooc_matrix(image, region=None, ldgray=8, direction=0):
    """グレー共起行列 (GLCM)(gen_cooc_matrix)。direction=0/45/90/135 度。

    画素は ``[0, 1]``。外の画素は端の階級に数え、RuntimeWarning を出す(1e-9 以内の丸めは黙って端に寄せる)。
    有効な画素対が無いと知らせを出す。 A region with no valid pixel pairs triggers a warning.
    """
    im = _checked(image, region, "gen_cooc_matrix"); m = _mask(region, im.shape)
    v = im[m]
    if v.size and (v.min() < -1e-9 or v.max() > 1.0 + 1e-9):
        import warnings
        warnings.warn("gen_cooc_matrix: gray values must lie in [0, 1], got %.6g .. %.6g; those outside are counted "
                      "in the first or last class" % (v.min(), v.max()), RuntimeWarning, stacklevel=2)
    L = int(ldgray)
    q = np.clip((im * (L - 1)).round().astype(int), 0, L - 1)
    dr, dc = {0: (0, 1), 45: (-1, 1), 90: (-1, 0), 135: (-1, -1)}[int(direction)]
    # Keep temporary pair arrays below roughly one million pixels per row block.
    counts = np.zeros(L * L, dtype=np.int64)
    H, W = q.shape
    r0, r1 = max(0, -dr), min(H, H - dr)
    c0, c1 = max(0, -dc), min(W, W - dc)
    block_rows = max(1, 1_000_000 // max(1, c1 - c0))
    for start in range(r0, r1, block_rows):
        stop = min(r1, start + block_rows)
        a = q[start:stop, c0:c1]
        b = q[start + dr:stop + dr, c0 + dc:c1 + dc]
        valid = m[start:stop, c0:c1] & m[start + dr:stop + dr, c0 + dc:c1 + dc]
        counts += np.bincount(a[valid] * L + b[valid], minlength=L * L)
    P = counts.reshape(L, L).astype(float)
    s = P.sum()
    if not v.size:
        empty_region_notice("gen_cooc_matrix")
    elif s == 0:
        measurement_notice("gen_cooc_matrix", "there are no valid pixel pairs to normalize",
                           "正規化できる有効な画素対がありません")
    return P / s if s > 0 else P


def cooc_feature_matrix(cooc):
    """GLCM から Haralick 特徴(energy/contrast/correlation/homogeneity)(cooc_feature_matrix)。

    階調軸の分散がゼロなら相関が未定義なので知らせを出す。
    Zero variance on either grey axis triggers a warning for the undefined correlation.
    """
    P = np.asarray(cooc, float); L = P.shape[0]
    i, j = np.mgrid[0:L, 0:L]
    mu_i = (i * P).sum(); mu_j = (j * P).sum()
    si = np.sqrt(((i - mu_i) ** 2 * P).sum()); sj = np.sqrt(((j - mu_j) ** 2 * P).sum())
    if si == 0 or sj == 0:
        measurement_notice("cooc_feature_matrix", "zero grey-level variance leaves correlation undefined",
                           "階調の分散がゼロで相関を決められません")
    corr = (((i - mu_i) * (j - mu_j) * P).sum() / (si * sj + 1e-12))
    return {"energy": float((P ** 2).sum()), "contrast": float(((i - j) ** 2 * P).sum()),
            "correlation": float(corr), "homogeneity": float((P / (1 + np.abs(i - j))).sum())}


def fuzzy_entropy(image, region=None, bins=256):
    """領域グレー分布の Shannon エントロピー(fuzzy_entropy)。

    単位は bit。空の領域ではヒストグラムから知らせが出て 0 を返す。
    An empty region returns zero in bits and reports the undefined histogram.
    """
    h = gray_histo(image, region, bins)["relative"]
    p = h[h > 0]
    return float(-(p * np.log2(p)).sum())


def fuzzy_perimeter(image, region=None):
    """グレー勾配総和による fuzzy 周長(fuzzy_perimeter)。

    灰色値が無次元なら単位は px。 With dimensionless grey levels the unit is pixels.
    """
    im = _checked(image, region, "fuzzy_perimeter"); m = _mask(region, im.shape)
    gy, gx = np.gradient(np.where(m, im, 0.0))
    return float(np.hypot(gx, gy)[m].sum())


def get_grayval(image, row, col):
    """(row,col) のグレー値を返す(最近傍)(get_grayval)。"""
    im = _checked(image, None, "get_grayval")
    r = int(np.clip(round(row), 0, im.shape[0] - 1))
    c = int(np.clip(round(col), 0, im.shape[1] - 1))
    return float(im[r, c])


def get_grayval_interpolated(image, row, col):
    """(row,col) の双一次補間グレー値(get_grayval_interpolated)。"""
    im = _checked(image, None, "get_grayval_interpolated")
    r = np.clip(row, 0, im.shape[0] - 1.0); c = np.clip(col, 0, im.shape[1] - 1.0)
    r0, c0 = int(np.floor(r)), int(np.floor(c))
    r1 = min(r0 + 1, im.shape[0] - 1); c1 = min(c0 + 1, im.shape[1] - 1)
    fr, fc = r - r0, c - c0
    top = im[r0, c0] * (1 - fc) + im[r0, c1] * fc
    bot = im[r1, c0] * (1 - fc) + im[r1, c1] * fc
    return float(top * (1 - fr) + bot * fr)


def select_gray(image, regions, feature="mean", minv=0.0, maxv=1.0):
    """グレー特徴が [minv,maxv] に入る領域だけ選ぶ(select_gray)。regions=bool mask のリスト。"""
    out = []
    for reg in regions:
        f = gray_features(image, reg)[feature]
        if minv <= f <= maxv:
            out.append(reg)
    return out
