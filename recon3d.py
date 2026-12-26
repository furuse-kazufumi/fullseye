# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""recon3d — 点群(point cloud)から**直接**の表面再構成(surface reconstruction)。

差別化点: match3d.py の marching cubes は **voxel 入力**(すでに密度場がある前提)なのに対し、
ここは **生の点群 (N,3) から直接** メッシュ/境界を起こす。橋渡しは 2 系統:

1. ``poisson_lite`` — スクリーンド Poisson(screened Poisson)の**軽量近似**。点群を voxel 格子へ
   splat し、占有(occupancy)か、法線があれば向き付き点からの内外指標(winding number、
   Barill+2018)をガウス平滑して等値面場を作り、marching cubes で等値面メッシュ化する。
   厳密な Poisson 方程式(Kazhdan+2013)は解かない(重い線形系)ため、あくまで近似である。
2. ``alpha_shape_*`` — alpha shapes(Edelsbrunner+1983)。Delaunay 四面体分割の外接球半径が
   1/alpha 未満の四面体だけ残す(alpha-complex)ことで、凸包を「削って」実形状の境界を得る。
   テンプレート不要・穴/凹みを表現でき、疎な点群の**境界抽出**に向く。

いずれも numpy in / numpy out。scipy(spatial/ndimage/signal)と skimage.measure に依存。
エラー処理は省略しない(点数不足・縮退・薄い占有を明示メッセージで graceful に扱う)。
"""
from __future__ import annotations

import numpy as np
from lazy_scipy import lazy_attribute, ndimage
irfftn = lazy_attribute("scipy.fft", "irfftn")
next_fast_len = lazy_attribute("scipy.fft", "next_fast_len")
rfftn = lazy_attribute("scipy.fft", "rfftn")
from lazy_optional import module_available

binary_fill_holes = lazy_attribute("scipy.ndimage", "binary_fill_holes")
gaussian_filter = lazy_attribute("scipy.ndimage", "gaussian_filter")
fftconvolve = lazy_attribute("scipy.signal", "fftconvolve")
Delaunay = lazy_attribute("scipy.spatial", "Delaunay")
cKDTree = lazy_attribute("scipy.spatial", "cKDTree")
from backend_safe import require_positive_finite

try:
    if not module_available("skimage"):
        raise ImportError("skimage is not installed")
    marching_cubes = lazy_attribute("skimage.measure", "marching_cubes")
except ImportError:                       # scikit-image は optional(skimage/threed extra)
    # import 自体は成功させ(3D レジストリを殺さない)、使用時に明確に拒否する。
    # Keep this module importable without scikit-image; fail clearly on use.
    def marching_cubes(*a, **k):
        raise ImportError(
            "this operator needs the optional 'scikit-image' backend — "
            "install with: pip install \"fullseye[skimage]\"")


# ═══════════════════════════════════════════════════════════════════════════
# 共通ヘルパ: 点群 → voxel 格子座標(padding つき、等値面が境界で切れないように)
# ═══════════════════════════════════════════════════════════════════════════
def _as_points(points):
    """入力を (N,3) float64 に正規化。形が違えば明示エラー。"""
    P = np.asarray(points, dtype=np.float64)
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError(f"points must be a (N,3) point cloud (got shape={P.shape})")
    if not np.isfinite(P).all():
        raise ValueError("points contain NaN/Inf")
    return P


def _grid_coords(P, size, pad_vox):
    """点群 (N,3) を [pad_vox, size-1-pad_vox]³ の連続格子座標へ写す。

    padding を挟むことで、平滑された等値面が格子端で切れず閉じる。縮退軸(span≈0)は
    定数座標に落とし、ゼロ割を避ける。返り値 (gp(N,3), lo(3,), span(3,), inner)。
    span は**元の**幅(逆写像に使う。縮退軸は 0 のまま=座標を lo に固定)。
    """
    lo = P.min(0)
    hi = P.max(0)
    span = hi - lo                                  # 元の幅(逆写像用、縮退軸は 0)
    span_safe = np.where(span > 1e-12, span, 1.0)   # 正規化用(ゼロ割回避)
    inner = (size - 1) - 2 * pad_vox
    if inner <= 0:
        raise ValueError(
            f"size={size} is too small relative to pad_vox={pad_vox} (approx. 3 sigma). "
            "Increase size, or decrease sigma.")
    gp = pad_vox + (P - lo) / span_safe * inner
    return gp, lo, span, inner


# ═══════════════════════════════════════════════════════════════════════════
# 1. poisson_lite: 点群 → 等値面メッシュ(スクリーンド Poisson の軽量近似)
# ═══════════════════════════════════════════════════════════════════════════
def _winding_indicator(gp, normals, size, sigma, idx, method="exact"):
    """向き付き点(oriented points)→ 内外指標場 [0,1]。generalized winding number の格子版。

    winding number w(x) = (1/4π) Σ_i n_i·(p_i − x)/|p_i − x|³ は、閉じた向き付き曲面の
    **内側で ≈1、外側で ≈0** を返す(Barill+2018 "Fast Winding Numbers")。これは畳み込み
    w = Σ_ch (splat(n_ch) ∗ K_ch) で書ける(K(u) = −u/|u|³)。表面のみサンプルされた点群でも
    内部を正しく埋められる(占有 splat では内部が空になり内外を分けられない)ためここで使う。

    軽量近似ゆえ: 単位法線を面積重みなしで splat するので内側の値は 1 ちょうどではなく
    サンプル密度依存の定数になる。よって winding 場をパーセンタイルで [0,1] へ正規化してから
    iso 抜きする。
    """
    n = np.asarray(normals, dtype=np.float64)
    if n.shape != gp.shape:
        raise ValueError(
            f"normals must have the same shape (N,3) as points (points={gp.shape}, normals={n.shape})")
    if not np.isfinite(n).all():
        raise ValueError(
            "normals contain NaN/Inf. Drop undefined rows first with "
            "mask = np.isfinite(n).all(1), then pass points[mask] and n[mask].")
    nn = n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)   # 単位化

    ijk = (idx[:, 0], idx[:, 1], idx[:, 2])

    # winding カーネル K(u) = −u/|u|³(中心=原点は特異点 → 0)
    # 'same' は full の (size-1)//2 番目から切り出すので、核の中心もそこに置く
    # (size//2 だと偶数の size で面が全軸 +1 voxel ずれる)。
    c0 = (size - 1) // 2
    ax = np.arange(size) - c0
    vz, vy, vx = np.meshgrid(ax, ax, ax, indexing="ij")
    r3 = np.power((vz * vz + vy * vy + vx * vx).astype(np.float64), 1.5)
    r3[c0, c0, c0] = np.inf
    Kz, Ky, Kx = -vz / r3, -vy / r3, -vx / r3

    # ベクトル場3成分を同時に保持せず、1成分ずつ voxel 化して加える。
    w = np.zeros((size, size, size), dtype=np.float64)
    if method == "exact":
        for component, kernel in zip(range(3), (Kz, Ky, Kx)):
            splat = np.zeros_like(w)
            np.add.at(splat, ijk, nn[:, component])
            w += fftconvolve(splat, kernel, mode="same")
    elif method == "fast":
        fft_shape = tuple(next_fast_len(2 * size - 1, real=True) for _ in range(3))
        spectrum = None
        for component, kernel in zip(range(3), (Kz, Ky, Kx)):
            splat = np.zeros_like(w)
            np.add.at(splat, ijk, nn[:, component])
            term = rfftn(splat, fft_shape) * rfftn(kernel, fft_shape)
            spectrum = term if spectrum is None else spectrum + term
        full = irfftn(spectrum, fft_shape)
        start = (size - 1) // 2
        w = full[start:start + size, start:start + size, start:start + size].copy()
    else:
        raise ValueError("method must be 'exact' or 'fast', got %r" % (method,))
    w /= 4.0 * np.pi
    w = ndimage.gaussian_filter(w, sigma)

    lo_ref = np.percentile(w, 5.0)
    hi_ref = np.percentile(w, 95.0)
    if hi_ref - lo_ref < 1e-12:
        raise ValueError("normal-based indicator field is degenerate (no valid inside/outside contrast)")
    field = np.clip((w - lo_ref) / (hi_ref - lo_ref), 0.0, 1.0)

    # 自動向き付け: 格子中心(通常は物体内部)が端(通常は外部)より高くなるよう反転
    if field[c0, c0, c0] < field[0, 0, 0]:
        field = 1.0 - field
    return field


def poisson_lite(points, size=64, sigma=1.0, iso=0.5, normals=None,
                 method="exact"):
    """点群 (N,3) → (vertices(V,3), faces(F,3)) の表面メッシュ(スクリーンド Poisson 軽量近似)。

    点群を size³ の voxel 格子へ splat し、等値面場を作って marching cubes で三角形メッシュ化する。
    出力頂点は入力点群と同じ**世界座標**(bbox から逆写像)。bounds は点群 bbox(+σ 依存の padding)。

    2 モード:
      * ``normals is None``: **占有(occupancy)** をガウス平滑・[0,1] 正規化し、``iso`` で二値化した
        表面バンドの内部を ``binary_fill_holes`` で充填してから再平滑し、単一の外殻を ``iso`` で抜く。
        占有(unsigned)場は内外対称で、平滑した薄殻の等値面は内スロープ・外スロープの二か所を通り
        **同心二重殻**になってしまう。内部充填で内外対称性を破ることで、**閉じた**表面サンプルからは
        (格子/σ に対し十分密なら)単一殻が得られる。開いた曲面は充填されず薄い面のまま。疎すぎる/σ が
        小さいと隙間から充填が漏れ二重殻へ縮退しうる(厳密な内外判定が要るなら ``normals`` 指定を使う)。
      * ``normals`` 指定: 向き付き点の **winding number** で内外指標場を作りガウス平滑、``iso``
        (既定 0.5)で表面抜き。表面のみサンプルでも内部を埋めて閉曲面を得られる。

    Parameters
    ----------
    points : array_like (N,3)
        入力点群。
    size : int
        voxel 格子の一辺(既定 64)。大きいほど精細だが O(size³)。
    sigma : float
        ガウス平滑の標準偏差(voxel 単位、既定 1.0)。padding は ⌈3σ⌉+2 voxel を自動確保。
    iso : float
        等値面レベル。正規化場 [0,1] 上の値(既定 0.5)。
    normals : array_like (N,3) or None
        点法線。与えると winding number モード、None なら占有モード。
    method : {"exact", "fast"}
        ``"exact"`` keeps the historical three convolutions. ``"fast"``
        accumulates them in frequency space; rounding differs, so it is opt-in.

    Returns
    -------
    vertices : numpy.ndarray (V,3) float64
        世界座標の頂点。
    faces : numpy.ndarray (F,3) int64
        三角形の頂点インデックス(vertices を参照)。

    Raises
    ------
    ValueError
        点数不足(<4)、size が小さすぎる、占有/指標場が薄く iso が場の値域外、など。
    """
    P = _as_points(points)
    if len(P) < 4:
        raise ValueError(f"too few points (surface reconstruction needs >=4, got {len(P)})")
    if size < 8:
        raise ValueError(f"size={size} is too small (>=8 recommended)")
    if sigma <= 0:
        raise ValueError("sigma must be positive")
    if method not in ("exact", "fast"):
        raise ValueError("method must be 'exact' or 'fast', got %r" % (method,))

    pad_vox = int(np.ceil(3.0 * sigma)) + 2
    gp, lo, span, inner = _grid_coords(P, size, pad_vox)
    idx = np.clip(np.rint(gp).astype(np.int64), 0, size - 1)      # 最近傍 voxel

    if normals is None:
        grid = np.zeros((size, size, size), dtype=np.float64)
        np.add.at(grid, (idx[:, 0], idx[:, 1], idx[:, 2]), 1.0)   # 占有 splat
        grid = ndimage.gaussian_filter(grid, sigma)
        mx = float(grid.max())
        if mx <= 0.0:
            raise ValueError("occupancy field is empty (no points landed on the grid)")
        occ = grid / mx

        # 占有(unsigned)場は内外対称なので、薄い表面サンプルでは任意の等値面が内・外スロープの
        # 二か所を通り同心二重殻になる。内部を充填して内外対称性を破り、単一の外殻を得る:
        #   1) occ を iso で二値化して表面バンドを得る(平滑がボクセル化の隙間を橋渡しし watertight 化)
        #   2) binary_fill_holes で内部空洞を充填 → 中実インジケータ(閉曲面のみ充填/開曲面は不変)
        #   3) 再平滑・正規化して単一の境界場にする
        # 充填が実際に内部を埋めた(バンドと中実で差が出た=閉曲面が watertight だった)時のみ採用。
        # 埋まらなければ(開曲面/疎すぎ)occ のまま返す — その場合の二重殻性は honest な縮退。
        level = float(iso)
        solid = ndimage.binary_fill_holes(occ >= level)
        if solid.any() and int(solid.sum()) > int((occ >= level).sum()):
            filled = ndimage.gaussian_filter(solid.astype(np.float64), sigma)
            fmx = float(filled.max())
            if fmx > 0.0:
                occ = filled / fmx
        field = occ
    else:
        field = _winding_indicator(gp, normals, size, sigma, idx, method=method)

    level = float(iso)
    fmin, fmax = float(field.min()), float(field.max())
    if not (fmin < level < fmax):
        raise ValueError(
            f"iso={level} is outside the field's value range ({fmin:.4g}, {fmax:.4g}). "
            "The occupancy/indicator field may be too thin, or iso is unsuitable. "
            "Adjust iso to fall within the range.")

    try:
        verts, faces, _, _ = marching_cubes(field, level=level)
    except (RuntimeError, ValueError) as e:              # 等値面が見つからない等
        raise ValueError(f"marching cubes isosurface extraction failed: {e}")

    # 格子座標 → 世界座標(縮退軸は span=0 で lo に固定)
    world = lo[None, :] + (verts - pad_vox) / inner * span[None, :]
    return world.astype(np.float64), faces.astype(np.int64)


# ═══════════════════════════════════════════════════════════════════════════
# 2-3. alpha shapes: Delaunay 四面体分割 → 外接球半径で剪定 → 境界三角形
# ═══════════════════════════════════════════════════════════════════════════
def _circumradii(P, simplices):
    """各四面体の外接球半径(circumradius)。中心は等距離条件の 3x3 線形系で解く。

    2·(p_i − p_0)·c = |p_i|² − |p_0|²(i=1,2,3)を解いて中心 c、R=|c − p_0|。
    退化(共面 → 係数行列が特異)四面体は R=+∞ とし、alpha 剪定で自然に除外する。
    退化判定は |det(A)| を四面体自身のエッジ長の積で正規化した**無次元**量で行うため、座標
    スケールに依存しない(相似な点群は同じ判定・同数の境界点を返す)。絶対しきい値だと
    det ∝ L³ が小座標(L≲1e-4)で閾値を下回り、正常な四面体まで特異扱いになって境界/メッシュが
    黙って空になる(スケール依存バグ)。返り値 R(M,)。
    """
    if len(simplices) > 65536:
        # 四面体配列・係数行列・右辺を全件同時に持たない。
        return np.concatenate([_circumradii(P, simplices[i:i + 65536])
                               for i in range(0, len(simplices), 65536)])
    T = P[simplices]                                    # (M,4,3)
    p0 = T[:, 0]
    A = 2.0 * (T[:, 1:] - p0[:, None, :])               # (M,3,3); 各行 = 2·(p_i − p_0)
    rhs = (T[:, 1:] ** 2).sum(2) - (p0 ** 2).sum(1)[:, None]   # (M,3)
    det = np.linalg.det(A)

    # スケール不変の退化判定。rel = |det(A)| / Π|A_row| = |det(edges)| / (|e1||e2||e3|)
    #     = |単位エッジベクトルの三重積| ∈ [0,1](無次元)。共面で潰れた四面体でのみ ≈0 になり、
    # uniform scale で不変(A = 2·edge のため係数 8 は分子分母で相殺)。
    edge_norm_prod = np.prod(np.linalg.norm(A, axis=2), axis=1)   # (M,) = 8·|e1||e2||e3|
    rel = np.divide(np.abs(det), edge_norm_prod,
                    out=np.zeros_like(det), where=edge_norm_prod > 0)
    R = np.full(len(T), np.inf, dtype=np.float64)
    good = rel > 1e-9                                    # 無次元しきい値(座標スケール非依存)
    if good.any():
        # numpy>=2.0 は 2D の b を「行列」とみなすため、列ベクトル (K,3,1) にして解く
        centers = np.linalg.solve(A[good], rhs[good][..., None])[..., 0]
        R[good] = np.linalg.norm(centers - p0[good], axis=1)
    return R


def _alpha_boundary_faces(P, alpha, oriented=False):
    """alpha-complex の**境界三角形**(ちょうど 1 個の残存四面体に属す面)を points index で返す。

    Delaunay 四面体のうち外接球半径 < 1/alpha を残し、その 4 面を数え上げて出現回数 1 の面
    (= 内部で共有されない外皮)を境界とする。返り値 (B,3) の頂点 index(points を参照)。
    番号は面ごとに昇順(向きは持たない)。``oriented=True`` なら同じ行の順のまま、巻き順を外向き
    (残した四面体の反対側)にする。
    """
    alpha = require_positive_finite(alpha, "alpha", "alpha_shape")
    if len(P) < 4:
        raise ValueError(f"Delaunay tetrahedralization needs >=4 points (got {len(P)})")
    try:
        tri = Delaunay(P)
    except Exception as e:                              # 共面/共線などの縮退
        raise ValueError(f"Delaunay tetrahedralization failed (degenerate point cloud?): {e}")

    simp = tri.simplices                                # (M,4)
    if len(simp) == 0:
        return np.zeros((0, 3), dtype=np.int64)

    R = _circumradii(P, simp)
    keep = np.isfinite(R) & (R < 1.0 / alpha)
    kept = simp[keep]
    if len(kept) == 0:                                  # alpha 大きすぎて全除外
        return np.zeros((0, 3), dtype=np.int64)

    # neighbors[:, j] は頂点 j の反対面を共有する四面体。隣が無いか、
    # 隣の四面体が alpha 閾値で落ちた面だけが境界になる。
    kept_ids = np.flatnonzero(keep)
    boundary, inner_vertex = [], []
    for opposite, cols in enumerate(((1, 2, 3), (0, 2, 3), (0, 1, 3), (0, 1, 2))):
        neigh = tri.neighbors[kept_ids, opposite]
        exposed = (neigh < 0) | ~keep[np.maximum(neigh, 0)]
        if exposed.any():
            boundary.append(np.sort(simp[kept_ids[exposed]][:, cols], axis=1))
            inner_vertex.append(simp[kept_ids[exposed], opposite])
    if not boundary:
        return np.zeros((0, 3), dtype=np.int64)
    # 従来の np.unique と同じ正準化・辞書順を保つ。
    faces, first = np.unique(np.concatenate(boundary), axis=0, return_index=True)
    faces = faces.astype(np.int64)
    if not oriented:
        return faces
    # 昇順に並べると面の向きが失われるので、四面体の残りの頂点の側を向く面を裏返す。
    a, b, c = P[faces[:, 0]], P[faces[:, 1]], P[faces[:, 2]]
    inward = np.einsum("ij,ij->i", np.cross(b - a, c - a),
                       P[np.concatenate(inner_vertex)[first]] - a) > 0
    faces[inward] = faces[inward][:, [0, 2, 1]]
    return faces


def alpha_shape_boundary(points, alpha):
    """alpha shapes による**境界点インデックス**を返す(点群 → 境界点)。

    Delaunay 四面体分割の外接球半径 < 1/alpha の四面体の表面三角形(境界面)を集め、その頂点
    集合を境界点とする。中実(表面+内部)の点群から表面殻の点だけを抜き出す用途に向く。
    alpha を大きくすると許す半径 1/alpha が小さくなり、より密着した(細部を拾う)境界になる。

    Parameters
    ----------
    points : array_like (N,3)
    alpha : float
        正の実数。半径しきい値は 1/alpha。``estimate_alpha`` で目安を得られる。

    Returns
    -------
    boundary_point_indices : numpy.ndarray (K,) int64
        points に対する境界点の index(昇順・重複なし)。境界が無ければ空配列。
    """
    P = _as_points(points)
    boundary = _alpha_boundary_faces(P, alpha)
    if len(boundary) == 0:
        return np.zeros((0,), dtype=np.int64)
    return np.unique(boundary).astype(np.int64)


def alpha_shape_mesh(points, alpha):
    """alpha shapes による**表面三角形メッシュ**(点群 → (vertices, faces))。

    ``alpha_shape_boundary`` と同じ境界三角形を、使用頂点だけに詰め直したメッシュとして返す。
    voxel を介さず点群から直接張る表面。凹み/穴を保持できるのが marching cubes 系との差別化。

    Parameters
    ----------
    points : array_like (N,3)
    alpha : float
        正の実数(半径しきい値 1/alpha)。

    Returns
    -------
    vertices : numpy.ndarray (V,3) float64
        境界に使われた入力点(詰め直し済み)。
    faces : numpy.ndarray (F,3) int64
        vertices を参照する三角形インデックス。境界が無ければ (0,3)/(0,3)。巻き順は外向き
        (閉じた面の符号つき体積は正)。
    """
    P = _as_points(points)
    boundary = _alpha_boundary_faces(P, alpha, oriented=True)
    if len(boundary) == 0:
        return np.zeros((0, 3), dtype=np.float64), np.zeros((0, 3), dtype=np.int64)
    used = np.unique(boundary)
    remap = -np.ones(len(P), dtype=np.int64)
    remap[used] = np.arange(len(used))
    verts = P[used]
    faces = remap[boundary]
    return verts.astype(np.float64), faces.astype(np.int64)


# ═══════════════════════════════════════════════════════════════════════════
# 4. estimate_alpha: 最近傍距離中央値ベースの推奨 alpha
# ═══════════════════════════════════════════════════════════════════════════
def estimate_alpha(points):
    """点群のスケールから推奨 alpha を返す(最近傍距離の中央値ベース)。

    各点の最近傍距離の中央値 ``m`` を求め、半径しきい値 1/alpha ≈ 2m(隣接間隔の約 2 倍まで
    許す)となるよう ``alpha = 1/(2m)`` を返す。これで表面付近の素性の良い四面体は残しつつ、
    大きく間延びした四面体(=凹み・外側)を切り落とせる。重複点は最近傍 0 になるため正の距離のみ使う。

    Parameters
    ----------
    points : array_like (N,3)

    Returns
    -------
    alpha : float
        正の有限値。
    """
    P = _as_points(points)
    if len(P) < 2:
        raise ValueError(f"nearest-neighbor distance estimation needs >=2 points (got {len(P)})")
    tree = cKDTree(P)
    d, _ = tree.query(P, k=2)                           # (N,2): 自分自身と最近傍
    nn = d[:, 1]
    nn = nn[nn > 0]                                     # 重複点(距離 0)を除外
    if len(nn) == 0:
        raise ValueError("no valid nearest-neighbor distances (points may all be duplicates)")
    med = float(np.median(nn))
    return 1.0 / (2.0 * med)
