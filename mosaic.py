"""画像モザイク・点対応 RANSAC・整流グリッド(HALCON "Tools" chapter genuine, numpy).

ホモグラフィによる画像スティッチング、RANSAC ホモグラフィ推定、歪み補正グリッド。
点は (row, col)。image = 2D float64。
"""
from __future__ import annotations

import numpy as np
from geometry_validation import _notice_flat_homography


def _homography_dlt(src, dst):
    src = np.asarray(src, float).reshape(-1, 2); dst = np.asarray(dst, float).reshape(-1, 2)
    A = []
    for (y, x), (v, u) in zip(src, dst):
        A.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        A.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    A = np.asarray(A)
    _, _, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    H = Vt[-1].reshape(3, 3)
    return H / H[2, 2]


def _apply_h(H, pts):
    p = np.asarray(pts, float).reshape(-1, 2)
    hom = np.column_stack([p[:, 1], p[:, 0], np.ones(len(p))]) @ H.T
    xy = hom[:, :2] / hom[:, 2:3]
    return np.column_stack([xy[:, 1], xy[:, 0]])           # back to (row,col)


def proj_match_points_ransac(points1, points2, thresh=2.0, iters=500, seed=0):
    """点対応から RANSAC で射影変換(ホモグラフィ)を推定(proj_match_points_ransac)。

    返す ``inliers`` / ``num_inliers`` は返す ``H`` で数え直した内れ値(当てはめ直す前の仮説の
    ものではない。2026-11-05 敵対的検証 G1b)。合意が取れない(4 点未満)ときは
    ``H`` = 単位行列・``num_inliers`` = 0 を返す(呼び出し側は ``num_inliers`` で判定すること)。

    ★点は ``(row, col)`` で渡し、``H`` は ``(x, y) = (col, row)`` 用で返る: ``[x', y', w] = H @ [col, row, 1]``。
    ``transforms.projective_trans_point_2d(H, col, row)`` の順で渡す(``(H, row, col)`` では行と列が入れ替わる)。
    The points go in as ``(row, col)``; the matrix that comes back is for ``(x, y) = (col, row)``.
    """
    p1 = np.asarray(points1, float).reshape(-1, 2)
    p2 = np.asarray(points2, float).reshape(-1, 2)
    n = len(p1)
    if n < 4:
        return {"H": np.eye(3), "inliers": np.zeros(n, bool), "num_inliers": 0}
    rng = np.random.default_rng(seed)
    best_in = np.zeros(n, bool)
    most = 0
    best_H = None

    xy1 = np.column_stack([p1[:, 1], p1[:, 0], np.ones(n)])
    rows, cols = p2[:, 0], p2[:, 1]

    def inliers_of(H):
        with np.errstate(divide="ignore", invalid="ignore"):
            x, y, w = (xy1 @ H.T).T
            err = np.hypot(y / w - rows, x / w - cols)
        return err < thresh                      # NaN (点が無限遠へ) は内れ値にしない

    for _ in range(int(iters)):
        idx = rng.choice(n, 4, replace=False)
        try:
            H = _homography_dlt(p1[idx], p2[idx])
        except Exception:
            continue
        if not np.isfinite(H).all():
            continue
        inl = inliers_of(H)
        count = np.count_nonzero(inl)
        if count > most:
            best_in, best_H, most = inl, H, count
    # ★2026-11-05(敵対的検証 G1b): 以前は内れ値で当てはめ直した H を返しながら、inliers は
    # 当てはめ直す前の 4 点仮説のものを返していた(返した H で数え直すと 186 → 196 点)。
    # featmatch._refit_keeping_consensus と同じ規則: 返す inliers は常に返す H の内れ値。
    # 当てはめ直しで合意が仮説より減るなら(この DLT は正規化なしで、星 13 個の当てはめ直しが
    # 倍率 1.33 の H・内れ値 8 個になった例がある)、合意の多い仮説の H を返す(RANSAC の目的)。
    if best_H is None or most < 4:
        return {"H": np.eye(3), "inliers": np.zeros(n, bool), "num_inliers": 0}
    H, inl = best_H, best_in
    try:
        H2 = _homography_dlt(p1[best_in], p2[best_in])
    except Exception:
        H2 = None
    if H2 is not None and np.isfinite(H2).all():
        inl2 = inliers_of(H2)
        if inl2.sum() >= most:
            H, inl = H2, inl2
    _notice_flat_homography("proj_match_points_ransac", H, p1[inl], p2[inl])
    return {"H": H, "inliers": inl, "num_inliers": int(inl.sum())}


def proj_match_points_ransac_guided(points1, points2, guide_H, thresh=2.0, iters=200, seed=0):
    """初期ホモグラフィ誘導つき RANSAC(近傍対応のみ使用)(proj_match_points_ransac_guided)。"""
    p1 = np.asarray(points1, float).reshape(-1, 2); p2 = np.asarray(points2, float).reshape(-1, 2)
    proj = _apply_h(np.asarray(guide_H, float), p1)
    keep = np.hypot(proj[:, 0] - p2[:, 0], proj[:, 1] - p2[:, 1]) < 5 * thresh
    if keep.sum() < 4:
        return proj_match_points_ransac(points1, points2, thresh, iters, seed)
    return proj_match_points_ransac(p1[keep], p2[keep], thresh, iters, seed)


def proj_match_points_distortion_ransac(points1, points2, thresh=2.0, iters=500, seed=0):
    """歪み込み点対応の RANSAC ホモグラフィ(歪みは小と仮定)
    (proj_match_points_distortion_ransac)。"""
    r = proj_match_points_ransac(points1, points2, thresh, iters, seed)
    r["kappa"] = 0.0
    return r


def proj_match_points_distortion_ransac_guided(points1, points2, guide_H, thresh=2.0, iters=200, seed=0):
    """誘導つき歪み込み RANSAC(proj_match_points_distortion_ransac_guided)。"""
    r = proj_match_points_ransac_guided(points1, points2, guide_H, thresh, iters, seed)
    r["kappa"] = 0.0
    return r


def _warp_into(canvas, image, H, offset):
    """image を H で canvas へ逆マッピング合成。"""
    from scipy.ndimage import map_coordinates
    Hc, Wc = canvas.shape
    rr, cc = np.mgrid[0:Hc, 0:Wc]
    dst = np.column_stack([(rr - offset[0]).ravel(), (cc - offset[1]).ravel()])
    Hinv = np.linalg.inv(H)
    src = _apply_h(Hinv, dst)
    vals = map_coordinates(image, [src[:, 0], src[:, 1]], order=1, mode="constant", cval=np.nan)
    vals = vals.reshape(Hc, Wc)
    mask = ~np.isnan(vals)
    canvas[mask] = vals[mask]
    return canvas


def gen_projective_mosaic(images, homographies, out_shape=None):
    """複数画像をホモグラフィで 1 枚のモザイクへ合成(gen_projective_mosaic)。"""
    imgs = [np.asarray(im, float) for im in images]
    Hs = [np.asarray(h, float) for h in homographies]
    if out_shape is None:
        out_shape = (max(im.shape[0] for im in imgs) * 2, max(im.shape[1] for im in imgs) * 2)
    canvas = np.full(out_shape, np.nan)
    off = (out_shape[0] // 4, out_shape[1] // 4)
    for im, H in zip(imgs, Hs):
        _warp_into(canvas, im, H, off)
    return np.nan_to_num(canvas)


def adjust_mosaic_images(images, homographies):
    """モザイク画像間の輝度差を平均に合わせて調整(adjust_mosaic_images)。"""
    imgs = [np.asarray(im, float) for im in images]
    means = [im.mean() for im in imgs]
    target = np.mean(means)
    return [im + (target - m) for im, m in zip(imgs, means)]


def bundle_adjust_mosaic(images, matches, seed=0):
    """画像対の対応から、基準画像 0 に対するホモグラフィ群を求める(bundle_adjust_mosaic)。
    matches: {(i,j): (pts_i, pts_j)}。

    画像 0 と直接の対応がある画像はその対で求める。無い画像は、すでに位置の決まった画像との対のうち
    RANSAC の合意点が最も多いものから順に H を掛けてつなぐ。**同時最適化はしない**(閉ループの誤差は
    配り直さない)。画像 0 へつながらない画像があれば ValueError(以前は黙って単位行列 = 画像 0 と
    同じ位置を返した)。

    つないだ H は ``|H[2, 2]| = 1`` に揃える。符号は変えない: 画像 0 から 90 度を超えて回った画像では
    負になり、「画像 0 の後ろ側を見ている」ことを表す。"""
    n = len(images)
    Hs = [np.eye(3)][:n] + [None] * (n - 1)
    links = {}                                     # (決まった i, 未決の j) -> (合意点の数, H: j -> i)

    def add_links(i):
        for j in range(1, n):
            if Hs[j] is not None:
                continue
            if (i, j) in matches:
                pi, pj = matches[(i, j)]
            elif (j, i) in matches:
                pj, pi = matches[(j, i)]
            else:
                continue
            fit = proj_match_points_ransac(pj, pi, seed=seed)
            if fit["num_inliers"] > 0:             # 合意なしの H は単位行列の代用値で、つなぎに使えない
                links[(i, j)] = (fit["num_inliers"], fit["H"])

    if n:
        add_links(0)
        for (_, j), (_, H) in links.items():
            Hs[j] = H
        links.clear()
        for i in [j for j in range(1, n) if Hs[j] is not None]:
            add_links(i)
    while links:
        i, j = max(links, key=lambda k: links[k][0])
        H = Hs[i] @ links[(i, j)][1]
        Hs[j] = H / (abs(H[2, 2]) or 1.0)
        links = {k: v for k, v in links.items() if k[1] != j}
        add_links(j)
    lost = [j for j in range(n) if Hs[j] is None]
    if lost:
        raise ValueError("bundle_adjust_mosaic: images %r have no usable chain of matches to image 0"
                         % (lost,))
    return Hs


def gen_bundle_adjusted_mosaic(images, matches, out_shape=None):
    """バンドル調整したホモグラフィでモザイク生成(gen_bundle_adjusted_mosaic)。"""
    Hs = bundle_adjust_mosaic(images, matches)
    return gen_projective_mosaic(images, Hs, out_shape)


def gen_spherical_mosaic(images, homographies, out_shape=None):
    """**平面の** モザイク合成(gen_spherical_mosaic)。球面・円筒への投影は未実装で、RuntimeWarning を出す。

    球面へ張るにはカメラの内部行列と回転が要り、ホモグラフィだけからは決まらない。結果は
    :func:`gen_projective_mosaic` と同じ。"""
    import warnings
    warnings.warn("gen_spherical_mosaic: no spherical or cylindrical projection is done; the result is the "
                  "planar mosaic of gen_projective_mosaic", RuntimeWarning, stacklevel=2)
    return gen_projective_mosaic(images, homographies, out_shape)


def gen_cube_map_mosaic(images, out_shape=None):
    """6 面をキューブマップ配置でタイル(gen_cube_map_mosaic)。``out_shape`` は使わない(大きさは面の 3 x 4 倍)。"""
    imgs = [np.asarray(im, float) for im in images][:6]
    h, w = imgs[0].shape
    canvas = np.zeros((3 * h, 4 * w))
    slots = [(1, 2), (1, 0), (0, 1), (2, 1), (1, 1), (1, 3)]   # +x,-x,+y,-y,+z,-z
    for im, (r, c) in zip(imgs, slots):
        canvas[r * h:(r + 1) * h, c * w:(c + 1) * w] = im
    return canvas


def gen_grid_rectification_map(grid_points_row, grid_points_col, shape):
    """観測格子点(歪み)から整流(逆歪み)マップを補間生成(gen_grid_rectification_map)。

    格子は n x n、行優先の並び。出力 ``shape`` の四隅が格子の四隅の点に対応する(最初の点 = 画素 0、
    最後の点 = 画素 ``shape - 1``、点の間隔 ``(shape - 1) / (n - 1)``)。観測点が NaN の所のマップは NaN。"""
    from scipy.interpolate import griddata
    gr = np.asarray(grid_points_row, float).ravel()
    gc = np.asarray(grid_points_col, float).ravel()
    # 理想格子: 行/列の順序位置
    n = int(np.sqrt(len(gr)))
    H, W = shape
    ideal_r, ideal_c = (g.ravel() for g in np.meshgrid(
        np.linspace(0, H - 1, n), np.linspace(0, W - 1, n), indexing="ij"))
    RR, CC = np.mgrid[0:H, 0:W]
    q = np.column_stack([RR.ravel(), CC.ravel()])
    row_map = griddata(np.column_stack([ideal_r, ideal_c]), gr, q, method="linear")
    col_map = griddata(np.column_stack([ideal_r, ideal_c]), gc, q, method="linear")
    # NaN(格子の外)を 0 にしない: 0 は「画像の左上を読め」という別の意味になる
    return {"row_map": row_map.reshape(H, W), "col_map": col_map.reshape(H, W)}


def gen_arbitrary_distortion_map(map_row, map_col, shape):
    """任意の変位場から歪みマップを構成(gen_arbitrary_distortion_map)。"""
    return {"row_map": np.asarray(map_row, float).reshape(shape),
            "col_map": np.asarray(map_col, float).reshape(shape)}


def connect_grid_points(points, max_dist=None):
    """格子点を最近傍で行/列に連結し隣接関係を返す(connect_grid_points)。"""
    from scipy.spatial import cKDTree
    p = np.asarray(points, float).reshape(-1, 2)
    tree = cKDTree(p)
    if max_dist is None:
        d, _ = tree.query(p, k=2)
        max_dist = 1.6 * np.median(d[:, 1])
    edges = tree.query_pairs(max_dist, output_type="ndarray")
    return {"points": p, "edges": edges, "max_dist": float(max_dist)}


def distance_rr_min_dil(region1, region2):
    """2 領域間の最小距離を距離変換で計算(distance_rr_min_dil)。"""
    from scipy.ndimage import distance_transform_edt
    r1 = np.asarray(region1, bool); r2 = np.asarray(region2, bool)
    if not r1.any() or not r2.any():
        return np.inf
    dt = distance_transform_edt(~r1)
    return float(dt[r2].min())


def select_matching_lines(lines1, lines2, max_angle=0.1, max_dist=10.0):
    """向きと位置が近い直線対を対応づける(select_matching_lines)。
    lines: [(r1,c1,r2,c2), ...]。対応 index のリストを返す。向きは 180 度で一周する。"""
    def feat(L):
        r1, c1, r2, c2 = L
        ang = np.arctan2(r2 - r1, c2 - c1) % np.pi
        mid = np.array([(r1 + r2) / 2, (c1 + c2) / 2])
        return ang, mid
    out = []
    for i, L1 in enumerate(lines1):
        a1, m1 = feat(L1)
        for j, L2 in enumerate(lines2):
            a2, m2 = feat(L2)
            d = abs(a1 - a2)
            if min(d, np.pi - d) < max_angle and np.linalg.norm(m1 - m2) < max_dist:
                out.append((i, j))
    return out
