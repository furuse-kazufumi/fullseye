# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""非構造点群の法線を大域一貫に向き付け(Hoppe の MST 伝播)。

各点の PCA 法線(近傍共分散の最小固有ベクトル)は**符号未定**で、隣接点どうしの向きが
バラバラになる。ここでは Hoppe et al. (SIGGRAPH 1992) の Riemannian graph 法で
kNN グラフ上に重み ``1 - |n_i·n_j|`` の最小全域木(MST)を張り、最外点(または
``seed_dir`` で与えた基準)を種として木を辿りながら隣接法線の符号を揃える。重みは
「接平面がよく揃った辺ほど安く」なるため、薄い構造や鋭いエッジを跨がずに滑らかな面を
たどって伝播する。

**既存法線モジュールとの違い(固有価値, honest)**:
  - ``pointcloud.estimate_normals`` / ``match3d.estimate_point_normals`` … *viewpoint*
    (カメラ位置 or 重心)基準の向き付け。単一視点から全点が見える 2.5D や凸形状には効くが、
    全周をサンプルした閉曲面(球・トーラス・非凸)では 1 視点では裏面が見えず破綻する。
  - ``curvature3d.estimate_normals`` … 近傍重心から離れる向きヒューリスティクス。開いた面や
    平面では実質**向き未定**(平面では重心方向が面内 → 符号が定まらない)。
  - ``range_image.normals_from_depth`` … organized 深度専用(カメラ由来の向きが最初からある)。
  - **本モジュール** … *視点に依存しない* 大域伝播。閉曲面や非凸でも局所的な面の滑らかさだけを
    頼りに全点の向きを揃える。得た向き付き法線を ``curvature3d.shape_index`` に渡すと凹/凸符号が
    正しく出る(凸球=cap → +1・凹球=cup → −1。wave7 監査 [2] の実ギャップを埋める)。

限界: MST 伝播はグラフが連結な範囲でしか一貫させられない(分断されたクラスタは各成分ごとに
独立に種を取り向き付ける — 成分間の相対向きは保証しない)。薄板を挟んで表裏が近接する(kNN が
裏面に漏れる)ような病的形状では伝播が裏へ飛ぶことがあり、これは近傍数 k とサンプル密度に依存する。

Reference (public): H. Hoppe, T. DeRose, T. Duchamp, J. McDonald, W. Stuetzle,
"Surface Reconstruction from Unorganized Points", SIGGRAPH 1992.
"""
from __future__ import annotations

import numpy as np
from backend_safe import (_mark_undefined_normals, require_finite,
                          require_int_param)
from lazy_optional import lazy_attribute

cKDTree = lazy_attribute("scipy.spatial", "cKDTree")
from lazy_scipy import lazy_attribute
coo_matrix = lazy_attribute("scipy.sparse", "coo_matrix")
minimum_spanning_tree = lazy_attribute("scipy.sparse.csgraph", "minimum_spanning_tree")
connected_components = lazy_attribute("scipy.sparse.csgraph", "connected_components")

__all__ = ["estimate_normals", "orient_normals", "estimate_oriented_normals"]


def _csr_traversal_indices(matrix) -> tuple[np.ndarray, np.ndarray]:
    """CSR の走査用端点を int64 にする / Return int64 CSR traversal arrays."""
    return (np.asarray(matrix.indptr, dtype=np.int64),
            np.asarray(matrix.indices, dtype=np.int64))

# 種の向き付けで「基準方向と法線が(ほぼ)直交=向きが原理的に定まらない」と判定する
# コサインしきい値。単位法線どうしの内積は無次元(コサイン)なのでスケール不変。
_PERP_COS = 0.1

# 連結成分の大域符号を seed_dir で決めるときの「一貫度」しきい値。成分全法線の
# seed_dir 射影について ``|mean(proj)| / mean(|proj|)`` を測り、これ以上なら「単一の
# 大域符号が定義できる面(平面・開いた面, あるいは seed_dir に沿った向き)」とみなして
# bulk の符号で一括整合する。未満なら閉曲面(球など)で符号が一意でないと判断する。
# 平面=1.0 / 球≈0 と大きく分離するので 0.5 で頑健に弁別できる(単位法線ゆえスケール不変)。
_COHERENCE = 0.5


def _as_points(points) -> np.ndarray:
    """入力を (N,3) の float 配列へ検証。fail-closed(形状不正/非有限は ValueError)。"""
    if np.iscomplexobj(points):
        raise ValueError("points must be real-valued")
    require_finite(points, "normals_orient: points")
    P = np.asarray(points, np.float64)
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError(f"points must be (N, 3), got shape {P.shape}")
    if not np.all(np.isfinite(P)):
        raise ValueError("points contains non-finite values")
    return P


def _as_normals(normals, n: int) -> tuple[np.ndarray, np.ndarray]:
    """法線を単位化し、未定義行を NaN のまま残す。 / Normalise defined rows only."""
    N = np.asarray(normals, np.float64)
    if N.shape != (n, 3):
        raise ValueError(f"normals must be ({n}, 3), got shape {N.shape}")
    valid = np.isfinite(N).all(axis=1)
    if not np.any(valid):
        raise ValueError("normals has no finite row to orient")
    mag = np.linalg.norm(N[valid], axis=1, keepdims=True)
    if np.any(mag < 1e-12):
        raise ValueError("normals contains a zero-length vector (undefined direction)")
    out = np.full((n, 3), np.nan, np.float64)
    out[valid] = N[valid] / mag
    return out, valid


def _knn(P: np.ndarray, k: int):
    """(N,3) → 各点の近傍 index (自身を含む k+1 まで, 端数は N で頭打ち)。→ (N, kq) int。"""
    kq = min(k + 1, len(P))
    import native_kernels
    _, idx = native_kernels.near_points(P, kq)
    return np.atleast_2d(idx)


def estimate_normals(points, k: int = 20) -> np.ndarray:
    """PCA(近傍共分散の最小固有ベクトル)による**向き未定**の単位法線。→ (N,3)。

    各点の k 近傍(自身含む)の共分散行列の最小固有値方向が局所面の法線。符号は
    未定(``eigh`` 依存)なので、大域一貫させるには :func:`orient_normals` を続けて掛ける。
    局所共分散が rank 2 未満の点はその行だけ NaN。全点または 50% 超が未定義なら
    fail-closed(ValueError)し、重複点・無効点を除くか k を上げるよう案内する。

    Args:
        points: (N,3) の点群。
        k: 近傍数(自身を除く目安)。
    Returns:
        (N,3) の単位法線(向き未定)。
    """
    k = require_int_param(k, "k", "estimate_normals", minimum=1)
    P = _as_points(points)
    n = len(P)
    if n < k:
        raise ValueError(f"need at least k={k} points for normal estimation, got {n}; "
                         "add more points or lower k")
    idx = _knn(P, k)
    return _estimate_normals_from_idx(P, idx, "estimate_normals")


def _estimate_normals_from_idx(P: np.ndarray, idx: np.ndarray, op: str) -> np.ndarray:
    nb = P[idx]                                   # (N, kq, 3)
    c = nb - nb.mean(1, keepdims=True)
    cov = np.einsum("nki,nkj->nij", c, c)         # 各点の近傍共分散 (N,3,3)
    values, V = np.linalg.eigh(cov)               # 昇順固有値
    normals = V[:, :, 0]                          # 最小固有値方向 = 法線
    mag = np.linalg.norm(normals, axis=1, keepdims=True)
    normals /= np.maximum(mag, 1e-12)
    return _mark_undefined_normals(normals, values, op)[0]


def _orient_seed(N: np.ndarray, seed: int, refdir) -> None:
    """種点の法線を基準方向 refdir に整合(in-place)。直交/未定は最大成分を正に(決定的)。"""
    ns = N[seed]
    if refdir is not None:
        proj = float(np.dot(ns, refdir))
        if abs(proj) > _PERP_COS:                 # 非直交: 基準向きへ揃える
            if proj < 0.0:
                N[seed] = -ns
            return
    # 縮退(平面など基準⊥法線)or 基準なし: 最大成分の符号を正にして決定的に固定
    j = int(np.argmax(np.abs(ns)))
    if ns[j] < 0.0:
        N[seed] = -ns


def _align_component_sign(N: np.ndarray, members: np.ndarray, ref: np.ndarray) -> None:
    """伝播で内部一貫にした 1 連結成分の大域符号を基準方向 ``ref`` に合わせる(in-place)。

    成分は BFS 伝播で内部一貫(全体の符号だけが未定)になっている前提。単一 seed の
    ``|cos|`` に頼ると、seed 点の法線が ``ref`` と近直交のとき符号情報が捨てられ、
    ``ref`` と ``-ref`` が同じ大域符号を返してしまう(finding [5] の根本原因)。そこで
    成分**全点**の ``ref`` 射影を集約して符号を決める。集約の一貫度で場合分け:

      - **coherent** (``|mean|/mean|.| >= _COHERENCE``): 単一の大域符号が定義できる面
        (平面・開いた面や、``ref`` に沿った seed_dir)。総和が負なら成分全体を反転し、
        法線群を ``ref`` と正の向きへ揃える。seed の ``|cos|`` が ``_PERP_COS`` 未満でも
        射影の符号は多数点の集約で確実に決まる。
      - **balanced** (coherent でなく ``mean|.| >= _PERP_COS``): 閉曲面(球など)で
        ``ref`` が全法線と平均的に直交=大域符号が一意でない。seed(最突出点)基準の
        外向き向き付けをそのまま残す(反転しない)。
      - **degenerate** (``mean|.| < _PERP_COS``): ``ref`` が成分の全法線と(ほぼ)直交し
        射影に情報が無い(例: 面内の seed_dir)。fail-closed で ``ValueError``。
    """
    proj = N[members] @ ref
    info = float(np.mean(np.abs(proj)))       # ref の平均的な情報量(単位法線ゆえ無次元)
    net = float(np.mean(proj))                # 符号つき集約
    coherence = abs(net) / info if info > 1e-12 else 0.0
    if coherence >= _COHERENCE:               # 大域符号が定義できる → bulk で確実に整合
        if net < 0.0:
            N[members] = -N[members]
    elif info < _PERP_COS:                    # ref ⊥ 全法線: 情報が無い → fail-closed
        raise ValueError(
            "seed_dir is (near) orthogonal to all surface normals in a connected "
            "component; the global sign cannot be controlled by seed_dir"
        )
    # balanced(閉曲面): seed 基準の向き付けを保持(反転しない)


def orient_normals(points, normals, k: int = 20, seed_dir=None) -> np.ndarray:
    """Hoppe 法で法線を**大域一貫**に向き付け(MST 伝播)。→ (N,3)。

    kNN グラフ上に重み ``1 - |n_i·n_j|``(接平面が揃うほど安い)の最小全域木を張り、
    種から木を BFS しながら親と符号が逆の子を反転させて成分を内部一貫にする。種は
    ``seed_dir`` 指定時はその向きに最も突き出た点、未指定時は**最外点**(重心から最遠)。
    グラフが分断されていれば連結成分ごとに独立に種を取り伝播する(成分間の相対向きは未保証)。

    ``seed_dir`` を渡した場合、伝播で内部一貫化した後に**成分全点の射影を集約**して大域符号を
    ``seed_dir`` に整合する(単一 seed の ``|cos|`` に依存しないので、seed 点の法線が
    ``seed_dir`` と近直交でも符号は確実に決まる — finding [5])。``seed_dir`` が成分の
    全法線と(ほぼ)直交して符号を決められない真の退化は fail-closed(``ValueError``)。
    閉曲面(球など)で ``seed_dir`` が平均的に法線と直交する場合は大域符号が一意でないため、
    最突出点(=外向き)基準の向き付けを保持する。``seed_dir`` 未指定時は重心から外向き。

    Args:
        points: (N,3) の点群。
        normals: (N,3) の向き未定法線(内部で単位化)。
        k: kNN グラフの近傍数。
        seed_dir: 大域基準向き (3,)。None なら重心から外向きを基準にする。
    Returns:
        符号を大域一貫にそろえた (N,3) 単位法線。
    Raises:
        ValueError: ``seed_dir`` がゼロ、または(ある連結成分で)全法線と直交して
            大域符号を制御できないとき(fail-closed)。
    """
    P = _as_points(points)
    n = len(P)
    if n < k:
        raise ValueError(f"need at least k={k} points for orientation, got {n}")
    N, valid = _as_normals(normals, n)

    idx = _knn(P, k)
    return _orient_normals_from_idx(P, N, idx, seed_dir, valid=valid)


def _orient_normals_from_idx(P: np.ndarray, N: np.ndarray, idx: np.ndarray,
                             seed_dir=None, valid=None) -> np.ndarray:
    n = len(P)
    valid = np.ones(n, bool) if valid is None else np.asarray(valid, bool)
    if valid.shape != (n,):
        raise ValueError("valid normal mask must have shape (%d,)" % n)
    neigh = idx[:, 1:]                            # 自身を除く近傍 (N, m)
    m = neigh.shape[1]
    if m == 0:                                    # 近傍が取れない(N==1 等)→ 種のみ
        rows = np.empty(0, int)
        cols = np.empty(0, int)
        weights = np.empty(0, float)
    else:
        rows = np.repeat(np.arange(n), m)
        cols = neigh.ravel()
        keep = valid[rows] & valid[cols]
        rows, cols = rows[keep], cols[keep]
        dots = np.abs(np.einsum("ij,ij->i", N[rows], N[cols]))
        weights = 1.0 - dots + 1e-6              # 厳密に正(疎行列の暗黙ゼロを避ける)
    W = coo_matrix((weights, (rows, cols)), shape=(n, n)).tocsr()
    W = W.maximum(W.T)                            # 無向グラフへ対称化
    mst = minimum_spanning_tree(W)                # 分断時は最小全域森
    M = (mst + mst.T).tocsr()                     # 無向隣接
    # SciPy often stores CSR offsets as int32. Traverse through int64 copies so
    # Python-int endpoint arithmetic cannot wrap under NumPy 2 / NEP 50.
    # SciPy の CSR 端点を int64 化し、Python 整数との演算での折り返しを防ぐ。
    indptr, indices = _csr_traversal_indices(M)

    ncomp, labels = connected_components(M, directed=False)
    centroid = P[valid].mean(0)
    ref = None
    if seed_dir is not None:
        r = np.asarray(seed_dir, np.float64).reshape(3)
        rn = np.linalg.norm(r)
        if rn < 1e-12:
            raise ValueError("seed_dir must be a non-zero vector")
        ref = r / rn

    visited = np.zeros(n, bool)
    for comp in range(ncomp):
        members = np.where((labels == comp) & valid)[0]
        if not len(members):
            continue
        if ref is not None:
            seed = int(members[np.argmax(P[members] @ ref)])   # 基準向きの最突出点
            refdir = ref
        else:
            d = P[members] - centroid
            seed = int(members[np.argmax(np.einsum("ij,ij->i", d, d))])  # 最外点
            v = P[seed] - centroid
            nv = np.linalg.norm(v)
            refdir = v / nv if nv > 1e-12 else None                # 重心から外向き
        _orient_seed(N, seed, refdir)
        # 木を BFS/DFS で辿り、親と逆向きの子を反転(成分を内部一貫にする)
        stack = [seed]
        visited[seed] = True
        while stack:
            u = stack.pop()
            for w in indices[indptr[u]:indptr[u + 1]]:
                if not visited[w]:
                    visited[w] = True
                    if np.dot(N[u], N[w]) < 0.0:
                        N[w] = -N[w]
                    stack.append(int(w))
        # seed_dir 指定時は、内部一貫化した成分の大域符号を bulk で seed_dir に整合。
        # 単一 seed が seed_dir と近直交でも堅牢(finding [5] の根本原因を除去)。
        if ref is not None:
            _align_component_sign(N, members, ref)
    return N


def estimate_oriented_normals(points, k: int = 20, seed_dir=None) -> np.ndarray:
    """PCA 法線推定 + Hoppe 大域向き付けの合成。→ (N,3) の向き付き単位法線。

    :func:`estimate_normals`(向き未定)→ :func:`orient_normals`(MST 伝播)を通す。
    閉曲面なら全点外向き、平面なら全点同一半球にそろう。得た法線を
    ``curvature3d.shape_index`` に渡すと凹/凸符号が正しく出る。

    局所共分散の固有値比 ``lambda1/lambda2 <= 1e-12``(尺度不変)なら、その点の
    法線は定義できないため行を ``NaN`` にする。``~np.isfinite(result).all(1)`` が
    どの点かを示す mask で、理由は rank 2 未満(共線または同一点)。未定義が全点、
    または既定上限 50% を超えるときだけ ``ValueError``。その場合は重複点・無効点を
    除くか、走査線を跨ぐまで ``k`` を上げる。戻り値の形を変えず既存 op 契約を保つため、
    この 50% は登録 op の固定既定である。

    既知の限界: ``lambda1/lambda2 <= 1e-12`` は数値的に厳密な rank 落ちだけを検出する。
    雑音で比がしきい値を超える準共線近傍では、有限でも信頼できない法線を返し得る。
    全長 10、走査線間隔 1、雑音 sigma=1e-6〜1e-3 のラインプロファイラ(k=5/20)では
    1600/1600 行が有限のまま、真値との角度誤差中央値を 43〜44 度と実測した。

    Args:
        points: (N,3) の点群。
        k: PCA 近傍数と kNN グラフ近傍数(共通)。
        seed_dir: 大域基準向き (3,)。None なら重心から外向き。
    Returns:
        (N,3) の大域一貫・向き付き単位法線。
    """
    k = require_int_param(k, "k", "estimate_oriented_normals", minimum=1)
    P = _as_points(points)
    if len(P) < k:
        raise ValueError(f"need at least k={k} points for normal estimation, got {len(P)}; "
                         "add more points or lower k")
    idx = _knn(P, k)
    N = _estimate_normals_from_idx(P, idx, "estimate_oriented_normals")
    N, valid = _as_normals(N, len(P))
    return _orient_normals_from_idx(P, N, idx, seed_dir, valid=valid)
