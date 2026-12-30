"""3D object model 演算(HALCON "3D Object Model" chapter の genuine 実装, numpy/scipy).

evis の把持/地形知覚(pcseg/ppf/registration)を補完する 3D 点群オブジェクト演算。
各関数は実 HALCON operator の機能を本物のアルゴリズムで実装する(推測マッピング禁止)。
点群は (N,3) float64。halcon_facade_map.json 経由でカバレッジ計上。
"""
from __future__ import annotations

import numpy as np


def _pts(p):
    return np.asarray(p, dtype=np.float64).reshape(-1, 3)


# ── プリミティブ 3D モデル生成 ──────────────────────────────────────────────── #
def gen_plane_object_model_3d(size: float = 1.0, n: int = 20) -> np.ndarray:
    """z=0 平面上の格子点群(gen_plane_object_model_3d)。"""
    u = np.linspace(-size, size, n)
    x, y = np.meshgrid(u, u)
    return np.column_stack([x.ravel(), y.ravel(), np.zeros(x.size)])


def gen_sphere_object_model_3d(radius: float = 1.0, n: int = 400) -> np.ndarray:
    """球面上の準一様点群(黄金螺旋、gen_sphere_object_model_3d)。"""
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    theta = np.pi * (1 + 5 ** 0.5) * i
    return radius * np.column_stack([np.sin(phi) * np.cos(theta),
                                     np.sin(phi) * np.sin(theta), np.cos(phi)])


def gen_box_object_model_3d(size=(1.0, 1.0, 1.0), n: int = 10) -> np.ndarray:
    """箱の 6 面の点群(gen_box_object_model_3d)。"""
    hx, hy, hz = (s / 2 for s in size)
    u = np.linspace(-1, 1, n)
    a, b = np.meshgrid(u, u)
    a, b, o = a.ravel(), b.ravel(), np.ones(n * n)
    faces = [np.column_stack([a * hx, b * hy, o * hz]), np.column_stack([a * hx, b * hy, -o * hz]),
             np.column_stack([a * hx, o * hy, b * hz]), np.column_stack([a * hx, -o * hy, b * hz]),
             np.column_stack([o * hx, a * hy, b * hz]), np.column_stack([-o * hx, a * hy, b * hz])]
    return np.unique(np.vstack(faces), axis=0)


def gen_cylinder_object_model_3d(radius: float = 1.0, height: float = 2.0, n: int = 30) -> np.ndarray:
    """円柱側面の点群(gen_cylinder_object_model_3d)。"""
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    z = np.linspace(-height / 2, height / 2, n)
    T, Z = np.meshgrid(th, z)
    return np.column_stack([radius * np.cos(T).ravel(), radius * np.sin(T).ravel(), Z.ravel()])


# ── 3D モデル解析 ───────────────────────────────────────────────────────────── #
def convex_hull_object_model_3d(points) -> np.ndarray:
    """3D 凸包の頂点を返す(convex_hull_object_model_3d)。
    返すのは頂点だけ。面も要るときは ``meshrepair.convex_hull``。
    """
    from scipy.spatial import ConvexHull
    p = _pts(points)
    if len(p) < 4:
        return p
    return p[ConvexHull(p).vertices]


def moments_object_model_3d(points):
    """3D 点群の重心と共分散(2 次中心モーメント)を返す。NaN・inf の点は ValueError。

    Two points are needed for sample covariance. Fewer points trigger a warning and
    leave the undefined entries as NaN. Centroid units follow the coordinates.
    共分散は座標単位の二乗。二点未満では知らせを出し、未定義の値は NaN。
    """
    p = _finite_pts(points, "moments_object_model_3d")
    if len(p) < 2:
        from fullseye.misfit import measurement

        if not len(p):
            measurement("moments_object_model_3d", "an empty point set has no centroid or sample covariance",
                        "空の点群には重心も標本共分散もありません")
            return {"centroid": np.full(3, np.nan), "covariance": np.full((3, 3), np.nan)}
        measurement("moments_object_model_3d", "one point has no sample covariance",
                    "一点では標本共分散を求められません")
        return {"centroid": p.mean(0), "covariance": np.full((3, 3), np.nan)}
    c = p.mean(0)
    cov = np.cov((p - c).T)
    return {"centroid": c, "covariance": cov}


def _farthest_pair(p) -> float:
    """最遠の 2 点の距離(厳密)。メモリは点の数に比例し、組の数では増えない。

    全部の点を含む球の中心を原点、半径を r とする。距離 L 以上の相手 b は ``|a + b|^2 <= 4 r^2 - L^2`` を
    満たすので、点 a の真向かい ``-a`` の近くだけを調べればよい。
    """
    from scipy.spatial import cKDTree
    from measure3d import smallest_sphere3
    ball = smallest_sphere3(p)
    q = p - ball["center"]
    radius = float(np.linalg.norm(q, axis=1).max())
    tree = cKDTree(q)
    best = float(np.linalg.norm(q - q[tree.query(-q)[1]], axis=1).max())
    for start in np.random.default_rng(0).integers(len(q), size=4):   # 遠い点をたどって下限を上げる
        a = q[int(np.linalg.norm(q - q[start], axis=1).argmax())]
        best = max(best, float(np.linalg.norm(q - a, axis=1).max()))
    near = np.sqrt(max(4.0 * radius ** 2 - best ** 2, 0.0)) + 1e-9 * radius
    for a in np.array_split(q[tree.indices], len(q) // 32 + 1):   # 木の順 = 近い点どうしの組
        a = a[np.linalg.norm(a, axis=1) >= best - radius * (1 + 1e-9)]
        if len(a) == 0:
            continue
        mid = a.mean(0)                                       # この組の相手は -mid のまわりにいる
        b = q[tree.query_ball_point(-mid, near + float(np.linalg.norm(a - mid, axis=1).max()))]
        for part in np.array_split(b, len(b) // 4096 + 1):
            if len(part):
                best = max(best, float(np.sqrt(((a[:, None] - part[None]) ** 2).sum(2).max())))
    return best


def max_diameter_object_model_3d(points) -> float:
    """点群の最大差し渡し径(convex 包上で最遠 2 点、max_diameter_object_model_3d)。

    厳密。2 点未満は 0、空の点群なら知らせを出す。NaN・inf の点は ValueError。
    The diameter uses the input coordinate units. An empty point set returns zero with a warning.
    """
    p = _finite_pts(points, "max_diameter_object_model_3d")
    if len(p) < 2:
        if len(p) == 0:
            from fullseye.misfit import measurement

            measurement("max_diameter_object_model_3d", "the point set is empty", "点の集合が空です")
        return 0.0
    try:
        from scipy.spatial import ConvexHull
        p = p[ConvexHull(p).vertices]
    except Exception:
        pass
    if len(p) > 3000:
        return _farthest_pair(p)
    from scipy.spatial.distance import pdist
    return float(pdist(p).max())


def smallest_sphere_object_model_3d(points):
    """全部の点を含む最小の球(smallest_sphere_object_model_3d)。``{"center", "radius"}``。

    厳密解(``measure3d.smallest_sphere3``)。空の点群は知らせを出して中心 NaN・半径 0。NaN・inf の点は ValueError。
    Radius and centre use input coordinate units. An empty point set triggers a warning.
    """
    p = _finite_pts(points, "smallest_sphere_object_model_3d")
    if len(p) == 0:
        from fullseye.misfit import measurement

        measurement("smallest_sphere_object_model_3d", "the point set is empty", "点の集合が空です")
        return {"center": np.full(3, np.nan), "radius": 0.0}
    from measure3d import smallest_sphere3
    ball = smallest_sphere3(p)
    return {"center": ball["center"], "radius": ball["r"]}


def distance_object_model_3d(points_a, points_b) -> float:
    """2 つの 3D モデル間の最小点間距離(入力座標単位)。空の点群との距離は知らせを出して ``inf``。

    The minimum distance uses input coordinate units. An empty set returns infinity with a warning.
    """
    from scipy.spatial import cKDTree
    a, b = _pts(points_a), _pts(points_b)
    if len(a) == 0 or len(b) == 0:          # 0 は「接触」の意味になるので返さない
        from fullseye.misfit import measurement

        measurement("distance_object_model_3d", "at least one point set is empty", "少なくとも一方の点の集合が空です")
        return float("inf")
    return float(cKDTree(b).query(a, k=1)[0].min())


def select_points_object_model_3d(points, axis: int = 2, lo: float = -np.inf, hi: float = np.inf) -> np.ndarray:
    """指定軸の値域で点を選ぶ(select_points_object_model_3d)。"""
    p = _pts(points)
    m = (p[:, axis] >= lo) & (p[:, axis] <= hi)
    return p[m]


def union_object_model_3d(points_a, points_b) -> np.ndarray:
    """2 つの 3D モデルを結合(union_object_model_3d)。"""
    return np.vstack([_pts(points_a), _pts(points_b)])


def smooth_object_model_3d(points, k: int = 8) -> np.ndarray:
    """各点を k 近傍の重心へ移動して平滑化(smooth_object_model_3d)。
    近傍の平均なので、曲がった面は内側へ縮む。縮みを抑えるには ``pcl_filter.mls_smooth``。
    """
    from scipy.spatial import cKDTree
    p = _pts(points)
    if len(p) <= k:
        return p
    _, idx = cKDTree(p).query(p, k=k)
    return p[idx].mean(axis=1)


def _plane_normal_norm(nrm, op):
    """平面 (a, b, c, d) の法線 (a, b, c) の長さ。0・非有限なら ValueError。

    ★1.0 前の修正 2026-11-05 abs-floor: 以前は ``norm + 1e-12`` で割っていた。平面の係数は定数倍しても同じ平面なのに、
    係数を 1e-9 倍すると距離が 0.1 % 変わり、法線が 0 の「平面」は黙って全点/0 点を返した。
    """
    n = float(np.linalg.norm(nrm))
    if not (np.isfinite(n) and n > 0.0):
        raise ValueError("%s: the plane normal (a, b, c) is zero or non-finite — no plane is defined"
                         % op)
    return n


def edges_object_model_3d(points, k: int = 12, thresh: float = 0.08) -> np.ndarray:
    """局所曲率が高い点=3D エッジを抽出(edges_object_model_3d)。近傍 PCA の平面性で判定。

    点が ``k`` 個より少なければ全点を近傍に使う。3 点以下は必ず 1 つの平面に載るのでエッジ無し。"""
    from scipy.spatial import cKDTree
    p = _pts(points)
    if len(p) < 4:
        return np.zeros((0, 3))
    k = min(k, len(p))
    _, idx = cKDTree(p).query(p, k=k)
    # ★1.0 前の修正 2026-11-05 abs-floor: 以前は ``w[0] / (w.sum() + 1e-12)``。w は長さ² なので、座標 1e-6 の点群では
    #   床が本体と同じ桁になりエッジ点が 1 個も出なかった。床は座標の大きさ² に対する相対量。
    floor = (1e-12 * float(np.abs(p).max())) ** 2
    out = []
    for i, nb in enumerate(idx):
        d = p[nb] - p[nb].mean(0)
        w = np.linalg.eigvalsh(np.cov(d.T))
        w = np.clip(w, 0, None)
        tot = float(w.sum())
        curv = w[0] / tot if tot > floor else 0.0       # 表面変動率(大=エッジ/角)
        if curv > thresh:
            out.append(p[i])
    return np.asarray(out) if out else np.zeros((0, 3))


def intersect_plane_object_model_3d(points, plane=(0.0, 0.0, 1.0, 0.0), tol: float = 0.05) -> np.ndarray:
    """平面(a,b,c,d)の近傍(距離<tol)の点=断面を返す(intersect_plane_object_model_3d)。"""
    p = _pts(points)
    a, b, c, d = plane
    nrm = np.array([a, b, c], float)
    dist = np.abs(p @ nrm + d) / _plane_normal_norm(nrm, "intersect_plane_object_model_3d")
    return p[dist < tol]


def triangulate_object_model_3d(points):
    """主平面へ投影して Delaunay 三角形分割(triangulate_object_model_3d)。三角形頂点 index を返す。
    1 枚の面(地形・板の片面)向け。球や箱のような閉じた物は上下が重なって正しい面にならないので、
    法線を付けて ``recon3d.poisson_lite`` を使う。
    """
    from scipy.spatial import Delaunay
    p = _pts(points)
    if len(p) < 4:
        return {"points": p, "triangles": np.zeros((0, 3), int)}
    d = p - p.mean(0)
    _, V = np.linalg.eigh(np.cov(d.T))
    proj = d @ V[:, 1:]                                  # 分散最大の 2 主軸へ投影
    tri = Delaunay(proj).simplices
    return {"points": p, "triangles": tri}


def projective_trans_object_model_3d(points, H=None) -> np.ndarray:
    """4x4 射影変換を適用(projective_trans_object_model_3d)。既定は恒等。"""
    p = _pts(points)
    H = np.eye(4) if H is None else np.asarray(H, float)
    hom = np.column_stack([p, np.ones(len(p))]) @ H.T
    w = hom[:, 3:4]
    return hom[:, :3] / np.where(np.abs(w) < 1e-12, 1.0, w)


def _finite_pts(points, op):
    p = _pts(points)
    if not np.isfinite(p).all():
        raise ValueError("%s: %d of %d points have NaN or inf; remove them first"
                         % (op, int((~np.isfinite(p).all(1)).sum()), len(p)))
    return p


def _model_faces(obj):
    """面を持つ入力(``(vertices, faces)`` の tuple か ``{"points", "triangles"}``)なら検証した (V, F)、点だけなら None。"""
    if isinstance(obj, dict):
        obj = (obj["points"], obj["triangles"])
    elif not (isinstance(obj, tuple) and len(obj) == 2 and np.ndim(obj[0]) == 2
              and np.asarray(obj[1]).dtype.kind in "iu"):
        return None
    from mesh_props import _as_mesh
    return _as_mesh(obj)


def _some(a, n):
    """多くても ``n`` 行を、いつも同じ乱数で選ぶ(行の順は保つ)。"""
    return a if len(a) <= n else a[np.sort(np.random.default_rng(0).choice(len(a), n, replace=False))]


def _one_layer(p, q, h) -> bool:
    """点が 1 枚の開いた面か(``q`` = 面内 2 座標、``h`` = 高さ)。閉じた物は同じ所に上下 2 つの面がある。"""
    from scipy.spatial import ConvexHull, cKDTree
    p, q, h = (_some(a, 20000) for a in (p, q, h))            # 判定だけなら 2 万点で足りる
    span = float(np.ptp(p, axis=0).max())
    if float(np.ptp(h)) <= 1e-9 * span:
        return True
    k = min(8, len(p) - 1)
    dist, near = cKDTree(q).query(q, k + 1)
    jump = np.abs(h[near] - h[:, None])
    if ((dist <= 1e-9 * span) & (jump > 1e-6 * span)).any():
        return False                                          # 真上と真下に点がある
    # 隣どうしの高さが小さな平面からどれだけ外れるか、点の間隔に比べる
    A = np.concatenate([q[near] - q[:, None], np.ones(near.shape + (1,))], 2)
    y = h[near] - h[:, None]
    fit = np.einsum("nij,nj->ni", A, np.einsum("nij,nj->ni", np.linalg.pinv(A), y))
    spacing = cKDTree(p).query(p, k + 1)[0][:, -1]
    if np.median(np.sqrt(((fit - y) ** 2).mean(1)) / np.maximum(spacing, 1e-300)) > 0.15:
        return False
    # 薄い板: 全部の点が凸包の上にあり、輪郭の内側の点が上の面にも下の面にもある
    try:
        planes, rim = ConvexHull(p).equations, ConvexHull(q).equations
    except Exception:
        return True
    tol = 1e-7 * span
    frame = np.linalg.lstsq(p - p.mean(0), h - h.mean(), rcond=None)[0]
    on = {1: np.zeros(len(p), bool), -1: np.zeros(len(p), bool)}
    for e in np.unique(np.round(planes, 9), axis=0) if len(planes) < 2000 else planes[:0]:
        up = float(e[:3] @ frame)
        if abs(up) > 1e-6:
            on[1 if up > 0 else -1] |= p @ e[:3] + e[3] > -tol
    inside = np.full(len(q), -np.inf)
    for e in rim:
        np.maximum(inside, q @ e[:2] + e[2], out=inside)
    inner = inside < -tol
    return not (inner.any() and (on[1] | on[-1])[inner].all()
                and (on[1] & inner).any() and (on[-1] & inner).any())


def _layer_triangles(p, q):
    """面内座標 ``q`` の Delaunay。輪郭のへこみを埋めた、外につながる長い三角形は、合わせて 2 % を超えれば除く。"""
    from scipy.spatial import Delaunay, cKDTree
    d = Delaunay(q)
    T = d.simplices
    spacing = cKDTree(q).query(q, min(4, len(q)))[0][:, -1]
    edge = np.stack([np.linalg.norm(q[T[:, i]] - q[T[:, i - 1]], axis=1) for i in range(3)]).max(0)
    long_ = edge > 8.0 * spacing[T].max(1)
    size = np.linalg.norm(np.cross(p[T[:, 1]] - p[T[:, 0]], p[T[:, 2]] - p[T[:, 0]]), axis=1)
    out = long_ & (d.neighbors < 0).any(1)
    while True:
        more = long_ & ~out & np.where(d.neighbors >= 0, out[d.neighbors], False).any(1)
        if not more.any():
            return T[~out] if size[out].sum() > 0.02 * size.sum() else T
        out |= more


def area_object_model_3d(points) -> float:
    """面を持つ物は三角形の面積の和、点群は表面積の推定を返す(area_object_model_3d)。

    面のある入力は ``(vertices, faces)`` の tuple か ``{"points", "triangles"}``(三角形化の返り値)で、答えは
    正確。点だけでは面が決まらないので、次のどちらかで推定する。

    - 1 枚の開いた面(平らな板の片面、地形など): 主平面へ写して張った三角形の面積の和。輪郭のへこみは埋めない。
      点の間隔より大きい雑音は面積を増やすので、先に ``simplify_object_model_3d`` などで間引く。
    - 閉じた物(球・箱など、同じ所に上下 2 つの面がある点): 凸包の表面積。凸でない物では小さすぎるので、
      凸包から離れた点が多ければ ``UserWarning`` で知らせる。正確な値には面を渡すこと。

    閉じた薄い物は、厚さが差し渡しの約 1e-6 倍以下になると 1 枚の面とみなされ、答えが表裏の和から片面へ半分になる。
    そのような物は面のある入力で渡すこと。

    単位は座標の単位の 2 乗。3 点未満と一直線の点は 0。NaN・inf の点は ValueError。
    """
    mesh = _model_faces(points)
    if mesh is not None:
        from mesh_props import mesh_area
        return mesh_area(mesh)
    p = _finite_pts(points, "area_object_model_3d")
    if len(p) < 3:
        return 0.0
    d = p - p.mean(0)
    size = float(np.abs(d).max())
    if size == 0:
        return 0.0                                            # 全部同じ点
    w, V = np.linalg.eigh(np.cov((d / size).T))
    if w[1] <= 1e-14 * w[2]:
        return 0.0                                            # 一直線
    q = d / size @ V
    from mesh_props import mesh_area
    sample = np.unique(_some(np.c_[d / size, q], 20000), axis=0)
    if len(sample) <= 3 or _one_layer(sample[:, :3], sample[:, 4:], sample[:, 3]):
        first = np.unique(d, axis=0, return_index=True)[1]    # 同じ点が 2 つあると点の間隔が 0 になる
        d, q = d[first], q[first]
        return mesh_area((d, _layer_triangles(d / size, q[:, 1:])))
    from scipy.spatial import ConvexHull
    hull = ConvexHull(d / size)
    some = _some(d / size, 500)
    depth = np.full(len(some), -np.inf)
    if len(hull.vertices) < 0.9 * len(p):                     # ほとんどが凸包の頂点なら調べるまでもない
        for i in range(0, len(hull.equations), 4096):
            e = hull.equations[i:i + 4096]
            np.maximum(depth, (some @ e[:, :3].T + e[:, 3]).max(1), out=depth)
    else:
        depth[:] = 0.0
    if np.mean(depth < -0.02) > 0.1:                          # 大きさの約 1 % より深い点が 1 割を超える
        import warnings
        warnings.warn("area_object_model_3d: %.0f %% of the points lie inside the convex hull, so the body is "
                      "not convex and the returned hull area is not its surface. Pass (vertices, faces) for "
                      "the exact area." % (100 * np.mean(depth < -0.02)), UserWarning, stacklevel=2)
    return float(hull.area * size * size)


def get_bounding_box_object_model_3d(points):
    """軸並行外接箱の (min, max, extent) を返す(get_bounding_box_object_model_3d)。"""
    p = _pts(points)
    lo, hi = p.min(0), p.max(0)
    return {"min": lo, "max": hi, "extent": hi - lo}


def reduce_object_model_3d_by_view(points, axis: int = 2, keep: float = 0.5):
    """指定軸で手前 keep 割合の点のみ残す(視点による簡易間引き、reduce_object_model_3d_by_view)。"""
    p = _pts(points)
    if len(p) == 0:
        return p
    thr = np.quantile(p[:, axis], keep)
    return p[p[:, axis] <= thr]


# ── 点群 I/O 変換・剛体変換・体積・簡約・分割 ────────────────────────────────── #
def gen_object_model_3d_from_points(x, y, z):
    """x,y,z 配列から 3D 点群モデルを作る(gen_object_model_3d_from_points)。"""
    return np.column_stack([np.ravel(x), np.ravel(y), np.ravel(z)]).astype(np.float64)


def xyz_to_object_model_3d(image_x, image_y, image_z, region=None):
    """X/Y/Z 画像(各 2D)から 3D 点群モデルへ(xyz_to_object_model_3d)。"""
    X = np.asarray(image_x, float); Y = np.asarray(image_y, float); Z = np.asarray(image_z, float)
    m = np.ones(X.shape, bool) if region is None else np.asarray(region, bool)
    return np.column_stack([X[m], Y[m], Z[m]])


def object_model_3d_to_xyz(points, shape=None):
    """3D 点群を X/Y/Z 画像へ(格子順、object_model_3d_to_xyz)。"""
    p = _pts(points)
    if shape is None:
        n = int(np.ceil(np.sqrt(len(p)))); shape = (n, n)
    H, W = shape; out = np.full((3, H * W), np.nan)
    out[:, :len(p)] = p.T
    return {"x": out[0].reshape(H, W), "y": out[1].reshape(H, W), "z": out[2].reshape(H, W)}


def gen_empty_object_model_3d():
    """空の 3D モデル(gen_empty_object_model_3d)。"""
    return np.zeros((0, 3))


def gen_sphere_object_model_3d_center(center, radius=1.0, n=400):
    """中心指定の球面点群(gen_sphere_object_model_3d_center)。"""
    return gen_sphere_object_model_3d(radius, n) + np.asarray(center, float)


def rigid_trans_object_model_3d(points, hom_mat3d):
    """4x4 剛体/相似変換を点群へ適用(rigid_trans_object_model_3d)。"""
    p = _pts(points); Hm = np.asarray(hom_mat3d, float)
    if Hm.shape == (4, 4):
        return p @ Hm[:3, :3].T + Hm[:3, 3]
    return p @ Hm[:3, :3].T


def fuse_object_model_3d(models):
    """複数 3D モデルを 1 つに統合(fuse_object_model_3d)。"""
    return np.vstack([_pts(m) for m in models]) if models else np.zeros((0, 3))


def select_object_model_3d(points, axis=2, lo=-np.inf, hi=np.inf):
    """属性値域で点を選択(select_object_model_3d)。"""
    return select_points_object_model_3d(points, axis, lo, hi)


def simplify_object_model_3d(points, voxel=0.05):
    """ボクセルグリッド平均で点群を簡約(simplify_object_model_3d)。
    点を間引くだけ。形を保って面を減らすには ``meshrepair.decimate_qem``。
    """
    if not float(voxel) > 0:
        raise ValueError("simplify_object_model_3d: voxel must be greater than 0, got %r" % (voxel,))
    p = _finite_pts(points, "simplify_object_model_3d")
    if len(p) == 0:
        return p
    from feat_fpfh import voxel_downsample
    return voxel_downsample(p, voxel)


def _hull_volume(p) -> float:
    """凸包の体積。4 点未満・平らな点群は 0。"""
    from scipy.spatial import ConvexHull
    if len(p) < 4:
        return 0.0
    try:
        return float(ConvexHull(p).volume)
    except Exception:
        return 0.0


def _cut_hull_volume(p, signed) -> float:
    """点群全体の凸包を平面(``signed`` = 0)で切った、上側の体積。"""
    from scipy.spatial import ConvexHull
    try:
        s = ConvexHull(p).simplices
    except Exception:
        return 0.0
    e = np.vstack([s[:, [0, 1]], s[:, [1, 2]], s[:, [2, 0]]])
    e = np.vstack([e, e[:, ::-1]])
    e = e[(signed[e[:, 0]] > 0) & (signed[e[:, 1]] < 0)]      # 平面をまたぐ辺(上の端が先)
    a, b = signed[e[:, 0], None], signed[e[:, 1], None]
    cut = p[e[:, 0]] + (p[e[:, 1]] - p[e[:, 0]]) * (a / (a - b))
    return _hull_volume(np.vstack([p[signed >= 0], cut]))


def _all_on_outline(q, nrm, tol) -> bool:
    """平面内の点 ``q`` がすべて自分たちの凸な輪郭の上にある(内側に点が無い)か。"""
    from scipy.spatial import ConvexHull
    q = (q - q.mean(0)) @ np.linalg.svd(nrm[None])[2][1:].T
    try:
        edges = ConvexHull(q).equations
    except Exception:
        return True
    d = np.full(len(q), -np.inf)
    for e in edges:                                           # 辺ごと: 大きな地面でもメモリを使わない
        np.maximum(d, q @ e[:2] + e[2], out=d)
    return bool(d.min() >= -max(4 * tol, 1e-9 * float(np.ptp(q))))


def _volume_under(V, F, height, nrm) -> float:
    """三角形と平面(``height`` = 0)の間の、平面より上の体積の符号つきの和。``nrm`` は単位法線。"""
    P, h = V[F] - V.mean(0), height[F]
    base = 0.5 * np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]) @ nrm
    up = np.where(h > 0, h, 0.0)
    mean = up.sum(1) / 3.0                                    # 3 点とも上か下ならこれで正確
    n_up = (h > 0).sum(1)
    for m in (1, 2):                                          # 平面をまたぐ三角形: 角を切り落とした分
        k = np.flatnonzero((n_up == m) & (h < 0).any(1))
        s = np.sort(h[k], axis=1)
        lone, a, b = (s[:, 2], s[:, 0], s[:, 1]) if m == 1 else (s[:, 0], s[:, 1], s[:, 2])
        corner = lone ** 3 / (3.0 * (lone - a) * (lone - b))
        mean[k] = corner if m == 1 else s.sum(1) / 3.0 - corner
    return float((base * mean).sum())


def _volume_below_layer(p, height, nrm) -> float:
    """点が 1 枚の面なら、面と平面の間の体積。そうでなければ 0。"""
    d = p - p.mean(0)
    size = float(np.abs(d).max())
    if size == 0:
        return 0.0
    q = d / size @ np.linalg.svd(nrm[None])[2][1:].T
    if np.linalg.matrix_rank(q, tol=1e-9 * len(q) ** 0.5) < 2:
        return 0.0                                            # 平面へ写すと線になる
    q, first = np.unique(q, axis=0, return_index=True)
    if len(q) < len(p) or not _one_layer(d / size, d / size @ np.linalg.svd(nrm[None])[2][1:].T, d @ nrm / size):
        return 0.0
    T = _layer_triangles(d[first] / size, q)
    P = d[first]
    base = 0.5 * np.abs(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) @ nrm)
    return float((base * height[first][T].mean(1)).sum())


def volume_object_model_3d_relative_to_plane(points, plane=(0, 0, 1, 0)):
    """平面 (a,b,c,d) より上の点群体積を凸包で近似(volume_object_model_3d_relative_to_plane)。

    平面の上と**平面に載った点**(入力の型の丸め誤差の範囲を含む)の凸包の体積。平面に載った点が物体の真下より
    大きく広がり、その輪郭の内側にも点があるとき(周りの地面の点など)は、それを除いた値を返し ``UserWarning``
    を出す。輪郭の角だけなら(角錐台の頂点など)物体の底面として数える。平面の下にも点がある場合、
    平面と最も低い上側の点の間は含まれない。物体全体の凸包を平面で切った体積と 1 % を超えて違うときは、
    両方の値を ``UserWarning`` で知らせる(返り値は上側の点の凸包のまま)。

    平面上の判定には、点の座標・法線の係数・平面のオフセットの入力精度を法線方向に伝播した丸め幅を使う。
    Plane membership uses the signed-height rounding bound from the supplied point, normal and offset precisions.
    各積に座標と係数の単位丸め誤差を、各項に倍精度の機械イプシロンの 4 倍を見込む。
    Each product contributes its coordinate and coefficient unit roundoffs, and each term allows four double epsilons.

    面のある入力(``(vertices, faces)`` の tuple か ``{"points", "triangles"}``)では凸包を使わず、面と平面の間の、
    平面より上の体積を返す。面の向きはそろっていること(閉じた面なら、へこみや穴も正しく引かれる)。

    平面から浮いた薄い 1 枚の面(箱の天面だけを測った点など)は、点の凸包が面と平面の間の体積の 1 割に満たないとき、
    面の下から平面までの体積を返し、``UserWarning`` で両方の値を知らせる。NaN・inf の点は ValueError。
    """
    a, b, c, d = plane
    nrm = np.array([a, b, c], float)
    n = _plane_normal_norm(nrm, "volume_object_model_3d_relative_to_plane")
    offset = float(d)
    if not np.isfinite(offset):
        raise ValueError("volume_object_model_3d_relative_to_plane: the plane offset must be finite")
    mesh = _model_faces(points)
    if mesh is not None:
        return abs(_volume_under(*mesh, (mesh[0] @ nrm + offset) / n, nrm / n))
    p = _finite_pts(points, "volume_object_model_3d_relative_to_plane")
    signed = (p @ nrm + offset) / n
    # 入力の単位丸め誤差を法線方向に伝播し、倍精度での投影誤差も加える。
    # Propagate the input unit roundoffs along the normal and include double-precision projection error.
    dt = np.asarray(points).dtype
    rel = max(1e-12, 4 * float(np.finfo(dt).eps)) if dt.kind == "f" else 1e-12
    magnitudes = np.abs(nrm) / n
    eps = np.finfo(float).eps
    input_roundoff = np.finfo(dt).eps / 2 if dt.kind == "f" else 0.0
    a_error, b_error, c_error, d_error = (
        float(np.finfo(type(value)).eps) / 2 if isinstance(value, np.floating) else 0.0
        for value in (a, b, c, d)
    )
    coordinate_errors = magnitudes * (input_roundoff + 4 * eps + np.array([a_error, b_error, c_error]))
    offset_error = (d_error + 4 * eps) * abs(offset) / n
    global_error = sum(w * float(np.abs(p[:, i]).max(initial=0.0))
                       for i, w in enumerate(coordinate_errors) if w)
    near_plane = np.abs(signed) <= global_error + offset_error
    if near_plane.any():
        local_error = np.abs(p[near_plane]) @ coordinate_errors + offset_error
        signed[near_plane] = np.where(
            np.abs(signed[near_plane]) <= local_error, 0.0, signed[near_plane])
    import warnings
    up = signed > 0
    volume = _hull_volume(p[signed >= 0])
    if len(p) >= 3 and up.all():
        under = _volume_below_layer(p, signed, nrm / n)
        if volume < 0.1 * under:
            warnings.warn("volume_object_model_3d_relative_to_plane: the points are one thin surface above the "
                          "plane. Returned: volume between it and the plane = %g; the convex hull of the points "
                          "alone has %g." % (under, volume), UserWarning, stacklevel=2)
            return under
    if up.any() and (signed == 0).any():
        # 平面に載った点が物体の底面か、周りの地面かは点だけでは決まらない: 真下の柱より大きく
        # はみ出すときは地面の疑いがあるので数えず、両方の値を知らせる
        column = _hull_volume(np.vstack([p[up], p[up] - signed[up, None] * nrm / n]))
        if volume > 1.5 * column and not _all_on_outline(
            p[signed == 0], nrm / n, rel * max(float(np.abs(p).max()), abs(offset) / n),
        ):
            above = _hull_volume(p[up])
            warnings.warn("volume_object_model_3d_relative_to_plane: points in the plane reach far beyond "
                          "the points above it (ground around the object?). Returned: volume without them "
                          "= %g; with them it is %g." % (above, volume), UserWarning, stacklevel=2)
            volume = above
    if up.any() and (signed < 0).any():
        cut = _cut_hull_volume(p, signed)
        if abs(cut - volume) > 0.01 * cut:
            warnings.warn("volume_object_model_3d_relative_to_plane: the cloud crosses the plane. "
                          "Returned: hull of the points above it = %g. The convex body of all points, "
                          "cut at the plane, has %g." % (volume, cut), UserWarning, stacklevel=2)
    return volume


def segment_object_model_3d(points, max_distance=0.1):
    """近傍距離で点群を連結成分に分割(segment_object_model_3d)。ラベル配列を返す。"""
    from scipy.spatial import cKDTree
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components
    p = _pts(points)
    if len(p) == 0:
        return np.zeros(0, int)
    tree = cKDTree(p)
    pairs = tree.query_pairs(max_distance, output_type="ndarray")
    n = len(p)
    if len(pairs) == 0:
        return np.arange(n)
    data = np.ones(len(pairs))
    M = csr_matrix((data, (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    _, labels = connected_components(M, directed=False)
    return labels


def prepare_object_model_3d(points, k=8):
    """法線推定つきモデル前処理(近傍 PCA、prepare_object_model_3d)。

    点が ``k`` 個より少なければ全点を近傍に使う。1〜2 点では法線が決まらないので ``ValueError``。"""
    from scipy.spatial import cKDTree
    p = _pts(points)
    if len(p) == 0:
        return {"points": p, "normals": np.zeros((0, 3))}
    if len(p) < 3:
        raise ValueError("prepare_object_model_3d: a normal needs at least 3 points, got %d" % len(p))
    k = min(k, len(p))
    _, idx = cKDTree(p).query(p, k=k)
    normals = np.zeros((len(p), 3))
    for i, nb in enumerate(idx):
        d = p[nb] - p[nb].mean(0)
        w, V = np.linalg.eigh(np.cov(d.T))
        normals[i] = V[:, 0]
    return {"points": p, "normals": normals}


# ── 3D 姿勢適用 / 投影 / 検出 / 描画 ────────────────────────────────────────── #
def trans_pose_shape_model_3d(points, pose):
    """3D モデルに姿勢(4x4)を適用(trans_pose_shape_model_3d)。"""
    return rigid_trans_object_model_3d(points, pose)


def project_shape_model_3d(points, cam_par, pose=None, shape=(256, 256)):
    """3D モデルをカメラへ投影しエッジ画像を生成(project_shape_model_3d)。

    画像の外に写る点と、カメラの後ろ(z <= 0)の点は描かない。``projected`` には全点の (row, col) が入る。
    """
    from calib import project_3d_point
    px = project_3d_point(points, cam_par, pose)
    H, W = shape; img = np.zeros((H, W))
    z = _pts(points)[:, 2] if pose is None else rigid_trans_object_model_3d(points, pose)[:, 2]
    r, c = px[:, 0].round(), px[:, 1].round()
    seen = (z > 0) & (r >= 0) & (r < H) & (c >= 0) & (c < W)
    img[r[seen].astype(int), c[seen].astype(int)] = 1.0
    return {"image": img, "projected": px}


def find_box_3d(points, min_size=0.05):
    """[部分対応] 点群**全体**の PCA 向きの境界箱を 1 つ返す(find_box_3d)。

    する: 点群の主成分の向きの箱(中心・軸・辺の長さ・体積)。
    しない: シーンの中から箱を探さない(切り出し・辺の長さとの照合・スコアが無い)。HALCON 対応の
    数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] One PCA box of the whole cloud; no box search in a scene.
    With similar variances, the axes of the box can depend on point placement.
    分散が近い場合、点の配置で箱の向きが変わりうる。
    """
    p = _pts(points)
    if len(p) < 4:
        return None
    c = p.mean(0); d = p - c
    w, V = np.linalg.eigh(np.cov(d.T))
    proj = d @ V
    lo = proj.min(0); hi = proj.max(0)
    extent = hi - lo
    center = c + V @ ((lo + hi) / 2)
    return {"center": center, "axes": V, "extent": extent,
            "volume": float(np.prod(np.maximum(extent, min_size)))}


def render_object_model_3d(points, cam_par, pose=None, shape=(256, 256), point_size=1):
    """3D モデルを画像へレンダリング(深度で明暗、render_object_model_3d)。"""
    from calib import project_3d_point
    p = _pts(points)
    cam = p if pose is None else (p @ np.asarray(pose, float)[:3, :3].T + np.asarray(pose, float)[:3, 3])
    px = project_3d_point(p, cam_par, pose)
    H, W = shape; img = np.zeros((H, W)); zbuf = np.full((H, W), np.inf)
    z = cam[:, 2]
    front = z[z > 0]                                         # 見えない点は明暗の範囲にも入れない
    if len(front) == 0:
        return img
    zn = (z - front.min()) / (np.ptp(front) + 1e-9)
    for (row, col), depth, shade in zip(px, z, 1 - zn):
        if not depth > 0:                                # カメラの後ろの点は写らない
            continue
        r = int(round(row)); cc = int(round(col))
        for dr in range(-point_size, point_size + 1):
            for dc in range(-point_size, point_size + 1):
                rr = r + dr; ci = cc + dc
                if 0 <= rr < H and 0 <= ci < W and depth < zbuf[rr, ci]:
                    zbuf[rr, ci] = depth; img[rr, ci] = shade
    return img
