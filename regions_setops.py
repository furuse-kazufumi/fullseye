"""領域(region)集合演算・述語・空間関係(HALCON "Regions" chapter genuine, numpy).

region = bool 2D mask。集合代数・包含判定・Hamming 距離・空間関係・生成・アクセスを
本物の配列/幾何演算で実装。歩行 Physical AI の踏み場領域処理を支える。
"""
from __future__ import annotations

import numpy as np

from backend_safe import require_int_param
from regions_gen import _clip_inclusive


def _r(x):
    return np.asarray(x, dtype=bool)


def _same_shape(op, *regions):
    """Validate numpy-broadcastable masks for elementwise region operations."""
    masks = tuple(_r(region) for region in regions)
    shapes = tuple(mask.shape for mask in masks)
    try:
        np.broadcast_shapes(*shapes)
    except ValueError:
        raise ValueError(
            f"{op!r}: its region inputs must have broadcast-compatible shapes, got {shapes}"
        ) from None
    return masks


# ── 集合代数 ─────────────────────────────────────────────────────────────────── #
def difference(region, sub):
    """領域差 region \\ sub(difference)。"""
    region, sub = _same_shape("difference", region, sub)
    return region & ~sub


def intersection(region1, region2):
    """領域積(intersection)。"""
    region1, region2 = _same_shape("intersection", region1, region2)
    return region1 & region2


def union2(region1, region2):
    """領域和(union2)。"""
    region1, region2 = _same_shape("union2", region1, region2)
    return region1 | region2


def symm_difference(region1, region2):
    """対称差(symm_difference)。"""
    region1, region2 = _same_shape("symm_difference", region1, region2)
    return region1 ^ region2


# ── 述語 ─────────────────────────────────────────────────────────────────────── #
def test_equal_region(region1, region2):
    """2 領域が等しいか(test_equal_region)。"""
    return bool(np.array_equal(_r(region1), _r(region2)))


def test_subset_region(region1, region2):
    """region1 ⊆ region2 か(test_subset_region)。"""
    r1, r2 = _same_shape("test_subset_region", region1, region2)
    return bool((r1 & ~r2).sum() == 0)


def hamming_distance(region1, region2):
    """2 領域の Hamming 距離(異なる画素数)(hamming_distance)。"""
    r1, r2 = _same_shape("hamming_distance", region1, region2)
    return int((r1 ^ r2).sum())


def hamming_distance_norm(region1, region2):
    """正規化 Hamming 距離(差分画素 / 和集合画素)(hamming_distance_norm)。"""
    r1, r2 = _same_shape("hamming_distance_norm", region1, region2)
    uni = (r1 | r2).sum()
    return float((r1 ^ r2).sum() / uni) if uni else 0.0


# ── 空間関係 ─────────────────────────────────────────────────────────────────── #
def _bbox(region):
    r = _r(region)
    rows = np.flatnonzero(r.any(axis=1))
    if rows.size == 0:
        return None
    cols = np.flatnonzero(r.any(axis=0))
    return rows[0], cols[0], rows[-1], cols[-1]


def find_neighbors(regions, max_distance=1):
    """領域リストの隣接ペア index を返す(膨張して交差判定)(find_neighbors)。

    max_distance=0 は膨張せず、重なりだけを調べる。
    """
    from scipy.ndimage import binary_dilation
    masks = list(_same_shape("find_neighbors", *regions))
    if masks and any(mask.shape != masks[0].shape for mask in masks[1:]):
        common_shape = np.broadcast_shapes(*(mask.shape for mask in masks))
        masks = [np.broadcast_to(mask, common_shape) for mask in masks]
    distance = require_int_param(max_distance, "max_distance", "find_neighbors", minimum=0)
    dil = masks if distance == 0 else [binary_dilation(m, iterations=distance) for m in masks]
    boxes = [_bbox(m) for m in masks]
    out = []
    for i in range(len(masks)):
        for j in range(i + 1, len(masks)):
            # distance=0 は膨張せず、領域そのものの重なりだけを隣接とする。
            if distance > 0:
                bi, bj = boxes[i], boxes[j]
                if bi is None or bj is None:
                    continue
                if (bi[2] + distance < bj[0] or bj[2] < bi[0] - distance or
                        bi[3] + distance < bj[1] or bj[3] < bi[1] - distance):
                    continue
            if (dil[i] & masks[j]).any():
                out.append((i, j))
    return out


def spatial_relation(region1, region2):
    """2 領域の重心方向に基づく空間関係(above/below/left/right)(spatial_relation)。"""
    b1 = _bbox(region1); b2 = _bbox(region2)
    if b1 is None or b2 is None:
        return None
    r1 = _r(region1); r2 = _r(region2)
    c1r = np.mean(np.where(r1)[0]); c1c = np.mean(np.where(r1)[1])
    c2r = np.mean(np.where(r2)[0]); c2c = np.mean(np.where(r2)[1])
    rels = []
    if c1r < c2r: rels.append("above")
    elif c1r > c2r: rels.append("below")
    if c1c < c2c: rels.append("left")
    elif c1c > c2c: rels.append("right")
    return {"relations": rels, "angle": float(np.arctan2(c2r - c1r, c2c - c1c))}


def select_region_spatial(regions, ref_region, relation="above"):
    """基準領域に対し指定空間関係を満たす領域を選ぶ(select_region_spatial)。"""
    ref = _r(ref_region)
    ref_rows, ref_cols = np.nonzero(ref)
    if ref_rows.size == 0:
        return []
    ref_row, ref_col = ref_rows.mean(), ref_cols.mean()
    out = []
    for reg in regions:
        rows, cols = np.nonzero(_r(reg))
        if rows.size == 0:
            continue
        row, col = rows.mean(), cols.mean()
        matches = ((relation == "above" and row < ref_row) or
                   (relation == "below" and row > ref_row) or
                   (relation == "left" and col < ref_col) or
                   (relation == "right" and col > ref_col))
        if matches:
            out.append(reg)
    return out


# ── 生成 ─────────────────────────────────────────────────────────────────────── #
def gen_rectangle1(shape, row1, col1, row2, col2):
    """軸並行矩形領域を生成(gen_rectangle1)。"""
    m = np.zeros(shape, bool)
    rows = _clip_inclusive(row1, row2, m.shape[0])
    cols = _clip_inclusive(col1, col2, m.shape[1])
    if rows is not None and cols is not None:
        m[rows[0]:rows[1] + 1, cols[0]:cols[1] + 1] = True
    return m


def gen_region_hline(shape, rows):
    """水平線分の領域を生成(gen_region_hline)。rows: 行 index の列。"""
    m = np.zeros(shape, bool)
    for r in np.atleast_1d(rows):
        r = int(r)
        if 0 <= r < m.shape[0]:
            m[r, :] = True
    return m


def gen_region_histo(hist, shape=None, scale=1.0):
    """1D ヒストグラムを棒グラフ領域として描く(gen_region_histo)。"""
    h = np.asarray(hist, float)
    N = len(h); H = int(h.max() * scale) + 1 if shape is None else shape[0]
    m = np.zeros((H, N), bool)
    for c, val in enumerate(h):
        bar = int(np.clip(val * scale, 0, H))
        m[H - bar:H, c] = True
    return m


# ── アクセス ─────────────────────────────────────────────────────────────────── #
def get_region_points(region):
    """領域画素の (row, col) 座標配列(get_region_points)。"""
    rs, cs = np.where(_r(region))
    return np.column_stack([rs, cs])


def get_region_runs(region):
    """領域のランレングス表現 [(row, col_start, col_end), ...](get_region_runs)。"""
    r = _r(region); runs = []
    for row in range(r.shape[0]):
        cols = np.where(r[row])[0]
        if cols.size == 0:
            continue
        breaks = np.where(np.diff(cols) > 1)[0]
        start = 0
        for b in list(breaks) + [len(cols) - 1]:
            runs.append((row, int(cols[start]), int(cols[b])))
            start = b + 1
    return runs


def get_region_polygon(region, tolerance=1.5):
    """領域外形の多角形近似頂点を返す(get_region_polygon)。

    外側の境界の画素を順にたどり、もとの境界から ``tolerance`` 画素より離れない範囲で頂点を減らす。
    差し渡しが ``tolerance`` の 2 倍以下の領域と、減らすと面が半分より小さくなる領域では、頂点を減らさない(2 x 2 画素なら 4 点)。
    返り値は ``(N, 2)`` の ``(行, 列)``(画素の中心、画面で時計回り、始点は繰り返さない)。空の領域は ``(0, 2)``。

    返せる線は 1 本なので、離れた部分があればいちばん大きい部分だけを使い、穴は表さない。どちらも
    ``UserWarning`` で知らせる。部分ごとに要るときは先に連結成分へ分け、穴も要るときは
    ``gen_contour_region_xld`` を使うこと。
    """
    import warnings
    from scipy.ndimage import binary_fill_holes, label
    from backends_auto import _moore_boundaries
    from backends_halcon_ext import _rdp
    tolerance = float(tolerance)
    if not tolerance >= 0:
        raise ValueError("get_region_polygon: tolerance must be 0 or more, got %r" % (tolerance,))
    r = _r(region)
    if not r.any():
        return np.zeros((0, 2))
    parts, n = label(r, structure=np.ones((3, 3), int))
    lost = []
    if n > 1:
        size = np.bincount(parts.ravel())[1:]
        r = parts == int(size.argmax()) + 1
        lost.append("%d smaller separate part%s (%d pixels)" % (n - 1, "s" * (n > 2), size.sum() - size.max()))
    hole = int((binary_fill_holes(r) & ~r).sum())
    if hole:
        lost.append("the holes (%d pixels)" % hole)
    if lost:
        warnings.warn("get_region_polygon: one outline cannot show %s" % " and ".join(lost),
                      UserWarning, stacklevel=2)
    loop = _moore_boundaries(r)[0]
    if len(loop) <= 3:
        return loop[:-1]
    far = int(np.argmax(((loop - loop[0]) ** 2).sum(1)))          # 閉じた線: いちばん遠い点で 2 つに分ける

    def thinned(tol):
        a, b = _rdp(loop[:far + 1], tol), _rdp(loop[far:], tol)
        return loop[a[:-1] + [k + far for k in b[:-1]]]

    def area(p):
        y, x = p.T
        return abs(float(np.dot(y, np.roll(x, -1)) - np.dot(x, np.roll(y, -1)))) / 2

    corners = thinned(tolerance)
    # tolerance と同じくらい小さい領域では面が消える。その時は間引かずに輪郭の角を全部返す(線の領域は面が無いので別)。
    small = np.ptp(loop, axis=0).max() <= 2 * tolerance
    return thinned(0.0) if small or area(corners) < 0.5 * area(loop[:-1]) else corners
