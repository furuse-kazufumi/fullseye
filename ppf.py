"""6-DoF surface matching by Point Pair Features (numpy + scipy).

The step that lets a robot answer "*where is this known object?*": given a CAD /
reference point cloud (the model) and a scene cloud from :mod:`stereo` /
:mod:`camera`, recover the rigid pose ``(R, t)`` that places the model into the
scene — the 6-DoF pose a manipulator needs before it plans a grasp. Global,
initialisation-free matching by the Point Pair Feature voting scheme, refined with
the local ICP in :mod:`registration`.

The complement to :mod:`registration`: ICP needs a rough initial pose and finds
the *nearest* alignment, whereas this votes over the whole model to find the pose
from scratch (then hands off to ICP for the fine fit).

Frame convention: clouds are (N, 3) in metric units; normals are unit (N, 3).
``(R, t)`` maps the model into the scene: ``scene ~ model @ R.T + t``.

Reference (public literature — reimplemented, not derived from any product):
Drost, Ulrich, Navab & Ilic, "Model Globally, Match Locally: Efficient and Robust
3D Object Recognition", CVPR 2010 (Point Pair Features + Hough-style voting).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import warnings

import numpy as np

__all__ = [
    "PoseHypothesis",
    "ppf_model",
    "surface_match",
    "find_surface_pose",
    "ppf_pose_hypotheses",
    "pose_nms_symmetry",
]


_PAIR_BLOCK = 32768
_VOTE_BLOCK = 1000000
_POSE_ATOL = 1e-7
_BOP_SYMMETRY_ATOL = 2e-5  # public models_info transforms are rounded to ~6 decimals.
_HYPOTHESIS_REFINEMENT_MULTIPLIER = 8
_ACCUMULATOR_PEAK_MULTIPLIER = 8
_DEFAULT_INLIER_DISTANCE_STEPS = 2.0
_VOTE_POINTS = 1000         # find_surface_pose: 点がこれより多い側は、投票の前に間引く
_VOTE_POINTS_KEPT = 500     # 間引いた後のモデルの点の下限(薄い形で点が足りなくならないように)
_MAX_REFS = 700             # 投票の基準にする場面の点の上限
_PARTNERS = 300             # 基準の点 1 つが組む相手の点の上限
_PEAKS_PER_REF = 2          # 基準の点 1 つから取る候補の数
_KEEP = 40                  # 粗い採点の後で詰める、互いに違う候補の数
_SCORE_POWERS = (0.2, 0.0, 5.0)       # 見えている割合・向こう側が見えている割合・面の続きの割合の重み(視点なし)
_SCORE_POWERS_VIEW = (0.1, 1.5, 8.0)  # 同じ(視点あり)
_EXPLAINED_POWER = 0.3      # 順位に入れる、説明できた場面の点の多さの重み
_FOUND_SCORE = 0.88          # これ以上の点数を「見つかった」とする(視点なし)
_FOUND_SCORE_VIEW = 0.82     # 同じ(視点あり)
_REFINE_POINTS = 2000       # 最後の ICP に使うモデルの点の上限


def _validated_rotation(value, name="R"):
    """Finite proper rotation copy. / 有限な正回転の複製。"""
    rotation = np.asarray(value, np.float64)
    if rotation.shape != (3, 3):
        raise ValueError(f"{name} must be (3, 3)")
    if not np.isfinite(rotation).all():
        raise ValueError(f"{name} contains NaN or infinity")
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=_POSE_ATOL, rtol=0.0):
        raise ValueError(f"{name} is not orthonormal")
    determinant = float(np.linalg.det(rotation))
    if not math.isclose(determinant, 1.0, abs_tol=_POSE_ATOL, rel_tol=0.0):
        raise ValueError(f"{name} is not a proper rotation: det(R)={determinant!r}")
    return rotation.copy()


@dataclass(frozen=True, eq=False)
class PoseHypothesis:
    """A scored PPF pose mapping model points into a scene. / PPF 姿勢候補。

    ``scene ~= model @ R.T + t``. ``votes`` is the raw integer PPF peak;
    ``score`` and ``inlier_fraction`` are finite values in ``[0, 1]``. ``rmse``
    is the ICP nearest-neighbour RMSE in the cloud's own length unit.  A valid
    proper rotation is required; reflection, scale and non-finite values fail
    closed.

    ``scene ~= model @ R.T + t`` の規約。票は PPF 累積器の整数ピーク、score と
    inlier_fraction は [0,1]、rmse は入力点群と同じ長さ単位。反射、拡大縮小、
    非有限値は ``ValueError`` で拒否する。
    """

    R: np.ndarray
    t: np.ndarray
    votes: int
    score: float
    inlier_fraction: float
    rmse: float

    def __post_init__(self):
        rotation = _validated_rotation(self.R)
        translation = np.asarray(self.t, np.float64)
        if translation.shape != (3,) or not np.isfinite(translation).all():
            raise ValueError("t must be a finite (3,) vector")
        if isinstance(self.votes, (bool, np.bool_)) or int(self.votes) != self.votes or int(self.votes) <= 0:
            raise ValueError("votes must be a positive integer")
        score = float(self.score)
        inlier = float(self.inlier_fraction)
        rmse = float(self.rmse)
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            raise ValueError("score must be finite and in [0, 1]")
        if not math.isfinite(inlier) or not 0.0 <= inlier <= 1.0:
            raise ValueError("inlier_fraction must be finite and in [0, 1]")
        if not math.isfinite(rmse) or rmse < 0.0:
            raise ValueError("rmse must be finite and non-negative")
        rotation.setflags(write=False)
        translation = translation.copy()
        translation.setflags(write=False)
        object.__setattr__(self, "R", rotation)
        object.__setattr__(self, "t", translation)
        object.__setattr__(self, "votes", int(self.votes))
        object.__setattr__(self, "score", score)
        object.__setattr__(self, "inlier_fraction", inlier)
        object.__setattr__(self, "rmse", rmse)


class _PPFTable:
    """Sorted PPF buckets without a Python hash map. / Python 辞書を使わない整列済み PPF バケット。"""

    __slots__ = ("keys", "offsets", "model_indices", "alphas")

    def __init__(self, keys, offsets, model_indices, alphas):
        self.keys = keys
        self.offsets = offsets
        self.model_indices = model_indices
        self.alphas = alphas

    def __len__(self):
        return len(self.keys)

    # dict だった頃の読み手(set(model["table"]) で鍵を集める回転不変の門、PoC)を壊さない。
    # Keep the mapping-like reads the old dict table supported (iteration = keys, membership).
    def __iter__(self):
        return iter(np.asarray(self.keys).tolist())

    def __contains__(self, key):
        keys = np.asarray(self.keys)
        i = int(np.searchsorted(keys, key))
        return i < len(keys) and keys[i] == key


def _unit(v, axis=-1):
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.maximum(n, 1e-12)


def _normalise_ppf_normals(normals, shape, name):
    """Validate and unit-normalise PPF normals; zero vectors fail closed.

    PPFの法線は有限かつ各行の長さが正でなければならない。零ベクトルを
    epsilonで割って通すと、意味のないdescriptorが生成されるため拒否する。
    """
    N = np.asarray(normals, np.float64)
    if N.shape != shape:
        raise ValueError(f"{name} must have the same shape as points")
    if not np.isfinite(N).all():
        raise ValueError(f"{name} must contain only finite values")
    lengths = np.linalg.norm(N, axis=1)
    if np.any(lengths <= 0.0):
        raise ValueError(f"{name} contains a zero vector")
    return N / lengths[:, None]


def _drop_undefined_ppf_normals(points, normals, name):
    """PPF の NaN 法線行を対応点ごと除外。 / Drop unassigned normal rows with points."""
    P = np.asarray(points, np.float64)
    N = np.asarray(normals, np.float64)
    if N.shape != P.shape:
        raise ValueError(f"{name} must have the same shape as points")
    # 3 法線推定器が返す NaN 行だけを「未割当」として受ける。inf は計算事故なので
    # 従来どおり fail-closed。 / Only estimator NaNs are masks; infinities stay errors.
    if np.isinf(N).any():
        raise ValueError(f"{name} must contain only finite values")
    keep = np.isfinite(N).all(axis=1)
    dropped = int(np.count_nonzero(~keep))
    if not np.any(keep):
        raise ValueError(f"{name} has no finite row for PPF")
    P = P[keep]
    N = _normalise_ppf_normals(N[keep], P.shape, name)
    return P, N, dropped


def _rot_align(a, b):
    """Rotation matrix taking unit vector ``a`` onto unit vector ``b``."""
    a = _unit(np.asarray(a, np.float64))
    b = _unit(np.asarray(b, np.float64))
    v = np.cross(a, b)
    c = float(a @ b)
    s = np.linalg.norm(v)
    if s < 1e-12:
        if c > 0:
            return np.eye(3)                        # a == b
        # a == -b: a proper 180 deg rotation about ANY axis perpendicular to a maps
        # a onto b. (diag([1,-1,-1]) only works when a is along +x — it left a normal
        # of -x pointing at -x, so _align_to_x mis-aligned it.)
        p = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        p = p - (p @ a) * a
        p = p / np.linalg.norm(p)
        return 2.0 * np.outer(p, p) - np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * ((1.0 - c) / (s * s))


def _align_to_x(p, n):
    """4x4 transform sending point ``p`` to the origin and normal ``n`` to +x."""
    R = _rot_align(n, np.array([1.0, 0.0, 0.0]))
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = -R @ np.asarray(p, np.float64)
    return T


def _alpha_of(pg):
    """Angle about +x that rotates transformed point(s) ``pg`` into the y>=0 plane."""
    return np.arctan2(-pg[..., 2], pg[..., 1])


def _rot_x(a):
    ca, sa = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])


def _angle(u, v):
    """Unsigned angle in [0, pi] between rows of u and v (both (..,3))."""
    d = np.clip((u * v).sum(-1), -1.0, 1.0)
    return np.arccos(d)


def _quantized_keys(distance, angle_1, angle_2, angle_3, dist_step, angle_bins):
    """Pack quantized PPF rows into sortable integers. / 量子化 PPF 行を整列可能な整数へ詰める。"""
    astep = np.pi / angle_bins
    base = angle_bins + 1
    qd = np.floor(distance / dist_step).astype(np.int64)
    q1 = np.floor(angle_1 / astep).astype(np.int64)
    q2 = np.floor(angle_2 / astep).astype(np.int64)
    q3 = np.floor(angle_3 / astep).astype(np.int64)
    return ((qd * base + q1) * base + q2) * base + q3


def _pair_table(P, N, dist_step, angle_bins):
    """Vectorize ordered model pairs in bounded blocks. / モデル順序対を上限付きブロックでベクトル化する。"""
    count_max = P.shape[0] * (P.shape[0] - 1)
    keys = np.empty(count_max, dtype=np.int64)
    model_indices = np.empty(count_max, dtype=np.int32)
    alphas = np.empty(count_max, dtype=np.float64)
    write = 0
    total = P.shape[0] * P.shape[0]
    x_axis = np.array([1.0, 0.0, 0.0])
    for first in range(0, total, _PAIR_BLOCK):
        pair = np.arange(first, min(first + _PAIR_BLOCK, total), dtype=np.int64)
        i, j = pair // P.shape[0], pair % P.shape[0]
        keep = i != j
        i, j = i[keep], j[keep]
        d = P[j] - P[i]
        distance = np.linalg.norm(d, axis=1)
        # Exact duplicates have no pair direction; non-zero distances remain valid at any scale.
        # 完全重複は方向を持たないので除外し、非零距離には絶対値の床を置かない。
        keep = distance > 0.0
        if not np.any(keep):
            continue
        i, j, d, distance = i[keep], j[keep], d[keep], distance[keep]
        direction = d / distance[:, None]
        packed = _quantized_keys(
            distance,
            _angle(N[i], direction),
            _angle(N[j], direction),
            _angle(N[i], N[j]),
            dist_step,
            angle_bins,
        )
        refs, inverse = np.unique(i, return_inverse=True)
        rotations = np.stack([_rot_align(N[index], x_axis) for index in refs])
        rotations = rotations[inverse]
        translations = -np.einsum("nij,nj->ni", rotations, P[i])
        local = np.einsum("nij,nj->ni", rotations, P[j]) + translations
        alpha = _alpha_of(local)
        stop = write + len(i)
        keys[write:stop] = packed
        model_indices[write:stop] = i
        alphas[write:stop] = alpha
        write = stop
    keys = keys[:write]
    model_indices = model_indices[:write]
    alphas = alphas[:write]
    order = np.argsort(keys, kind="stable")
    keys = keys[order]
    model_indices = model_indices[order]
    alphas = alphas[order]
    unique_keys, starts = np.unique(keys, return_index=True)
    offsets = np.append(starts, len(keys)).astype(np.int64, copy=False)
    return _PPFTable(unique_keys, offsets, model_indices, alphas)


def _vote(table, scene_keys, scene_alphas, model_size, angle_bins):
    """Accumulate matching buckets with bounded bincount blocks. / 一致バケットを上限付き bincount で投票する。"""
    positions = np.searchsorted(table.keys, scene_keys)
    found = positions < len(table.keys)
    found[found] &= table.keys[positions[found]] == scene_keys[found]
    positions = positions[found]
    scene_alphas = scene_alphas[found]
    if positions.size == 0:
        return np.zeros((model_size, angle_bins), dtype=np.int64)
    starts = table.offsets[positions]
    counts = table.offsets[positions + 1] - starts
    accumulator = np.zeros(model_size * angle_bins, dtype=np.int64)
    cumulative = np.cumsum(counts, dtype=np.int64)
    cursor = 0
    two_pi = 2.0 * np.pi
    while cursor < len(counts):
        before = 0 if cursor == 0 else cumulative[cursor - 1]
        end = int(np.searchsorted(cumulative, before + _VOTE_BLOCK, side="right"))
        if end == cursor:
            # One exceptionally large model bucket. / モデル側の単一巨大バケット。
            for entry_first in range(int(starts[cursor]),
                                     int(starts[cursor] + counts[cursor]), _VOTE_BLOCK):
                entry_last = min(entry_first + _VOTE_BLOCK,
                                 int(starts[cursor] + counts[cursor]))
                model_rows = np.arange(entry_first, entry_last, dtype=np.int64)
                bins = np.rint(((table.alphas[model_rows] - scene_alphas[cursor]) % two_pi)
                               / (two_pi / angle_bins)).astype(np.int64) % angle_bins
                flat = table.model_indices[model_rows].astype(np.int64) * angle_bins + bins
                accumulator += np.bincount(flat, minlength=accumulator.size)
            cursor += 1
            continue
        block_counts = counts[cursor:end]
        repeated = np.repeat(np.arange(end - cursor), block_counts)
        block_offsets = np.repeat(
            np.cumsum(block_counts, dtype=np.int64) - block_counts, block_counts)
        model_rows = starts[cursor:end][repeated] + np.arange(repeated.size) - block_offsets
        bins = np.rint(((table.alphas[model_rows] - scene_alphas[cursor:end][repeated]) % two_pi)
                       / (two_pi / angle_bins)).astype(np.int64) % angle_bins
        flat = table.model_indices[model_rows].astype(np.int64) * angle_bins + bins
        accumulator += np.bincount(flat, minlength=accumulator.size)
        cursor = end
    return accumulator.reshape(model_size, angle_bins)


def _invariant_diameter(P) -> float:
    """点群の直径。**回転で変わらない**量として測る。

    2026-09-06 まで、既定の ``dist_step`` は**軸平行境界箱の対角 / 20** だった。
    その対角は向きで変わる —— 同じ 800 点の箱を z 軸まわりに回すと 1.2333
    (0 度、90 度)と 1.5735(143 度)で **28 % 動く**。``dist_step`` は距離を
    量子化する幅なので、動けばハッシュ鍵が変わる。実測でモデルと場面の鍵の
    一致率が 58 % まで落ちた。PPF は「モデルを 1 度作って多くの場面に使い回す」
    設計なので、**別の向きで撮った場面だけ当たらない**という、再現しにくい
    壊れ方になる。

    ここでは凸包の頂点どうしの最大距離(= 真の直径)を返す。上の箱では回転角に
    依らず 1.1784 で一定。50000 点でも凸包の頂点は 174 個しかなく **7.1 ms**。

    凸包が作れない配置(同一平面・同一直線・4 点未満)では ``2 * max|p - c|`` に
    落とす。**こちらも回転不変**なので、落ちても今回の不具合は戻らない
    (値は 1-5 % 大きめに出る。球殻で 2.0927 対 2.0000)。
    """
    P = np.asarray(P, np.float64)
    if P.shape[0] < 2:
        return 0.0
    try:
        from scipy.spatial import ConvexHull
        h = P[ConvexHull(P).vertices]
        return float(np.linalg.norm(h[:, None, :] - h[None, :, :], axis=-1).max())
    except Exception:                            # noqa: BLE001 — 退化配置
        c = P.mean(0)
        return float(2.0 * np.linalg.norm(P - c, axis=1).max())


def ppf_model(points, normals=None, dist_step: float = None, angle_bins: int = 30,
              k_normals: int = 16) -> dict:
    """Build the Point Pair Feature descriptor (hash table) of a model cloud.

    Precomputes, for every ordered pair of model points, the 4-D feature
    ``F = (||d||, ang(n1,d), ang(n2,d), ang(n1,n2))`` discretised into a hash key,
    and the aligning angle ``alpha`` — the model half of Drost 2010. Reuse the
    returned descriptor across many scenes (build once, match many). ``dist_step``
    defaults to 1/20 of the model diameter; ``angle_bins`` sets the angular
    resolution. If *normals* is None they are estimated. Points, supplied normals,
    and scalar parameters must be finite; invalid inputs raise ``ValueError``.
    The model diameter must be finite and positive, and every supplied normal
    must have positive length; degenerate inputs raise ``ValueError``.
    JSON の ``table`` として保存・再利用できる。古いタプルキーの保存表は元の幾何から再構築する。
    Save and reload the model as a JSON ``table``. For legacy tuple-key archives, rebuild
    with the saved points, normals, dist_step and angle_bins and save the resulting model."""
    P = np.asarray(points, np.float64)
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError("points must be (N, 3)")
    if not np.isfinite(P).all():
        raise ValueError("points must contain only finite values")
    if normals is None:
        # ★ 素の PCA 法線は**符号が任意**で、回転すると 4 割の点で裏返る。PPF の
        #   特徴は法線どうしの角度なので、裏返れば鍵が変わる。実測(400 点、
        #   z 軸まわり): 素の法線だと鍵の一致率が 0/37/90/143 度で
        #   100 / 73.6 / 69.4 / 67.2 %、向き付き法線なら **すべて 100 %**。
        #   ``pointcloud.fpfh`` が踏んでいたのと同じ穴で、同じ日に一緒に直した。
        from normals_orient import estimate_oriented_normals
        N = estimate_oriented_normals(P, k=k_normals)
    else:
        N = np.asarray(normals, np.float64)
    P, N, dropped_normal_rows = _drop_undefined_ppf_normals(P, N, "normals")
    M = P.shape[0]
    if M < 5:
        raise ValueError("need >= 5 model points with finite normals")
    diam = _invariant_diameter(P)
    if not np.isfinite(diam) or diam <= 0.0:
        raise ValueError("model diameter must be finite and positive")
    if dist_step is None:
        dist_step = diam / 20.0
    try:
        step = float(dist_step)
    except (TypeError, ValueError):
        raise ValueError("dist_step must be a positive finite number") from None
    if not np.isfinite(step) or step <= 0.0:
        raise ValueError("dist_step must be a positive finite number")
    if (isinstance(angle_bins, (bool, np.bool_)) or
            int(angle_bins) != angle_bins or int(angle_bins) < 2):
        raise ValueError("angle_bins must be an integer >= 2")
    bins = int(angle_bins)
    table = _pair_table(P, N, step, bins)
    return {"points": P, "normals": N, "table": table,
            "dist_step": step, "angle_bins": bins,
            "diameter": diam, "dropped_normal_rows": dropped_normal_rows}


def _default_scene_normals(S, k_normals):
    """Scene normals when the caller passes none: the same oriented estimator
    as :func:`ppf_model` uses for the model (``estimate_oriented_normals``).

    ★2026-11-09 敵対的点検: 以前は場面側だけ素の ``pointcloud.estimate_normals``
    (符号が任意)だった。PPF の鍵は法線どうしの角度なので、場面とモデルで符号の
    決め方が違うと鍵が半分ずれる。実測(当て金 250/325 点・回転 30-180 度・48 試行):
    場面法線とモデル法線(真値で写したもの)の符号一致率 0.50 → 1.00、
    ``find_surface_pose`` の成功率(回転 < 5 度かつ重心 < 3 % 直径)54 % → 79〜83 %
    (探針と回帰テストで間引き関数が違う)。
    非有限の点は ``ValueError``(fail-closed、``estimate_oriented_normals`` と同じ)。"""
    from normals_orient import estimate_oriented_normals
    return estimate_oriented_normals(S, k=k_normals)


def _pose_from(sr_p, sr_n, model, mi, alpha):
    """Rigid transform (R, t) mapping the model into the scene for a matched
    reference pair (scene ref sr, model point mi) and aligning angle ``alpha``."""
    Ts = _align_to_x(sr_p, sr_n)
    Tm = _align_to_x(model["points"][mi], model["normals"][mi])
    Rx = np.eye(4)
    Rx[:3, :3] = _rot_x(alpha)
    T = np.linalg.inv(Ts) @ Rx @ Tm                    # model -> scene
    return T[:3, :3], T[:3, 3]


def _visible_rows(P, N, spacing, eye):
    """カメラ ``eye`` から見えるモデル点の行。

    同じ向きに、その点の接平面よりカメラ側にある別の点があれば、隠れているとみなす。法線の表裏は使わない(薄い殻の形では、
    推定した法線の表裏が場所ごとに混ざる)。薄い板の裏の点も、表の点に隠れる。
    """
    from scipy.spatial import cKDTree

    ray = eye - P
    far = np.linalg.norm(ray, axis=1)
    ray = ray / np.maximum(far, 1e-300)[:, None]
    slant = np.einsum("ij,ij->i", ray, N)
    toward = N * np.where(slant < 0, -1.0, 1.0)[:, None]
    gap, near = cKDTree(ray).query(ray, k=min(24, len(P)), distance_upper_bound=2.5 * spacing / float(np.median(far)))
    found = np.isfinite(gap)
    near = np.where(found, near, np.arange(len(P))[:, None])
    rise = np.einsum("ijk,ik->ij", P[near] - P[:, None], toward)       # 接平面からカメラ側への高さ
    hidden = found & (far[near] < far[:, None]) & (rise > 0.3 * spacing + 0.15 * gap * far[:, None])
    return np.flatnonzero(~hidden.any(axis=1) & (np.abs(slant) > 0.1))


def _polish_visible(P, N, S, tree, R, t, eye, tol, steps=40):
    """見えるモデル点と場面の点を両方向に対応させ、姿勢を詰める。``(R, t, 見えるモデル点の外れ, 近くに点がある割合)``。

    外れ = 一番近い場面の点までの距離(``tol`` で頭打ち)の 2 乗平均の根。詰められなければ inf。

    全部のモデル点を場面へ合わせると、見えない裏側の点が手前の面へ引かれ、答えがカメラの側へずれる。
    """
    from scipy.spatial import cKDTree
    from scipy.spatial.transform import Rotation

    spacing = float(np.median(cKDTree(P).query(P, k=2)[0][:, 1]))
    floor = max(1.5 * spacing, 0.25 * tol)
    for i in range(steps + 1):
        X, nx = P @ R.T + t, N @ R.T
        see = _visible_rows(X, nx, spacing, eye)
        if see.size < 10:
            return R, t, np.inf, 0.0
        out, a = tree.query(X[see])
        if i == steps:
            return R, t, float(np.sqrt(np.mean(np.minimum(out, tol) ** 2))), float((out <= tol).mean())
        gate = max(tol * 0.93 ** i, floor)
        back, b = cKDTree(X[see]).query(S)
        ok, ko = out <= gate, back <= gate
        p = np.vstack([X[see][ok], X[see][b[ko]]])
        q = np.vstack([S[a[ok]], S[ko]])
        n = np.vstack([nx[see][ok], nx[see][b[ko]]])
        if len(p) < 10:
            return R, t, np.inf, 0.0
        w = np.r_[np.full(int(ok.sum()), 1.0 / max(int(ok.sum()), 1)), np.full(int(ko.sum()), 1.0 / max(int(ko.sum()), 1))]
        c = p.mean(axis=0)
        # 面に垂直なずれを主に、面に沿うずれは弱く(点の間隔だけ揺れるので)
        J = np.hstack([np.cross(p - c, n), n])
        r = np.einsum("ij,ij->i", q - p, n)
        H, g = (J * w[:, None]).T @ J, (J * w[:, None]).T @ r
        for k in range(3):
            e = np.zeros((len(p), 3))
            e[:, k] = 1.0
            Jk = np.hstack([np.cross(p - c, e), e])
            H += 0.05 * (Jk * w[:, None]).T @ Jk
            g += 0.05 * (Jk * w[:, None]).T @ (q - p)[:, k]
        x = np.linalg.lstsq(H, g, rcond=None)[0]
        dR = Rotation.from_rotvec(x[:3]).as_matrix()
        R, t = dR @ R, dR @ (t - c) + c + x[3:]
        if np.linalg.norm(x[3:]) < 1e-6 * tol and np.linalg.norm(x[:3]) < 1e-7 and gate == floor:
            steps = i + 1
    return R, t, np.inf, 0.0


# カメラの位置が違うと見なす差: 別の向きから見たとした方が、見えるモデル点の外れ(許し 2*dist_step に対する比)がこれより小さい時。
# 実物の LM-O 80 件 x 2 と ITODD 54 件 x 2 で、正しい位置の誤警報は 268 件中 4 件、反対側は 165 件、真横は 181 件で知らせた。
VIEW_DOUBT = 0.16


def _better_view(P, N, S, tree, R, t, eye, tol):
    """``eye`` の反対側と真横 4 つから見たとして詰め直し、``(eye での外れ, 一番良い別の向きの外れ)``(``tol`` に対する比)。

    推定した法線の符号には頼らない(:func:`_visible_rows`)。
    """
    c = S.mean(axis=0)
    back = eye - c
    far = float(np.linalg.norm(back))
    if far == 0.0:
        return np.inf, 0.0
    a = np.cross(back, np.eye(3)[int(np.argmin(np.abs(back)))])
    a *= far / np.linalg.norm(a)
    b = np.cross(back, a) / far
    off = [_polish_visible(P, N, S, tree, R, t, c + d, tol)[2] / tol for d in (back, -back, a, -a, b, -b)]
    return off[0], min(off[1:])


def surface_match(model: dict, scene_points, scene_normals=None,
                  ref_fraction: float = 0.3, topk: int = 5, refine: bool = True,
                  k_normals: int = 16, seed: int = 0, viewpoint=None) -> dict:
    """Find the model's 6-DoF pose in a scene cloud by PPF voting + ICP refine.

    Votes each sampled scene reference point against the precomputed *model*
    descriptor (Drost 2010), takes the top-``topk`` pose hypotheses by vote count,
    refines each with :func:`registration.icp`, and returns the best.
    Returns ``{R, t, rmse, votes, inlier_fraction}`` where ``(R, t)`` maps the model
    into the scene. ``ref_fraction`` sets how many scene points seed a vote.
    With ``refine=True`` ``rmse`` is the trimmed ICP residual; with
    ``refine=False`` it is the all-model-point nearest-neighbour RMSE measured
    from the voted pose. These definitions differ and should not be compared
    with one common threshold. / ``refine`` により RMSE の定義が異なるため、
    同じ閾値で比較しない。
    If *scene_normals* is None they are estimated with the same oriented
    estimator as the model side (``normals_orient.estimate_oriented_normals``,
    ``k_normals`` neighbours) so that model and scene normals agree in sign;
    if you pass your own, orient them consistently with ``model["normals"]``
    (an arbitrary-sign PCA normal halves the key agreement).

    ``viewpoint``: the camera position (3,) in the frame of the scene. Pass it when the scene is seen from one side
    (a depth camera). Without it every model point is pulled to the scene, the hidden back too, and the pose comes
    out nearer to the camera than it is. With it only the model points the camera can see are used for the last
    refinement and for the choice between hypotheses. ``rmse`` and ``inlier_fraction`` keep their meaning (all model
    points); four fields are added: ``rmse_visible`` and ``inlier_fraction_visible`` over the model points the camera can
    see (distances above twice ``dist_step`` count as that), ``fitted_on`` (``"visible"``, or ``"all"`` when too few points
    were visible and the answer is the one without ``viewpoint``) and ``viewpoint_note`` (empty when nothing is wrong).
    The position is in the frame of the scene, (0, 0, 0) for a cloud in the frame of the camera. It is not the ``t`` of an
    extrinsic matrix that maps the scene into the camera; that is ``-R.T @ t``.
    ``rmse`` over all model points is usually larger with ``viewpoint`` though the pose is better, because the hidden
    back is no longer pulled to the front (median 10.4 -> 13.7 mm on LM-O, 4.8 -> 5.7 mm on ITODD): judge the fit by
    ``rmse_visible``.
    A wrong position is worse than none: on 80 LM-O cut-outs 55 answers were within 5 % of the diameter without
    ``viewpoint``, 71 with the right one, 40 with one turned by 90 degrees about the part and 4 with the opposite one. So the
    fit is repeated as if seen from the opposite side and from four sides at right angles, and a warning is given when one
    of them fits clearly better. Not all are found. Warned of 268 real scenes (LM-O and ITODD): right position 4, off by
    20 degrees 6, 45 degrees 21, 90 degrees 181, opposite 165. Thin and symmetric parts look alike from both sides.
    Share of the answers within 2 % of the model diameter of the true pose (mean distance to the nearest point), 600
    model and 1000 scene points: real ITODD depth cut out to the part 14 -> 37 of 54, cut out as a box with
    other things in it 9 -> 19 of 54, one-sided clouds rendered from the CAD models 26 -> 73 of 84. The median shift
    to the camera went from 3.5 to 0.2 mm on the real cut-outs. A wrong pose stays wrong, and in the box cut-outs it is
    often farther off, so cut the part out first. On LM-O (80 cut-outs) 8 -> 24 of 80 within 2 % and 55 -> 71 within 5 %.
    Time about 1.6 to 1.8 times.

    前提と限界(★2026-11-09 独立レビュー): 既定の場面法線は **場面の重心から外向き** に
    伝播して符号を決める。場面に床や他の物体が入ると、物体の法線が **物体ごと裏返る** ことが
    ある(片側視 + 床の場面で試行の 20 % が全体逆符号)。そのため既定の法線のときは
    **両方の符号で投票** し(各符号の上位 ``topk`` 仮説を ICP で詰める)、当てはまり
    (``inlier_fraction``、同点は ``rmse``)の良い方を返す。法線を自分で渡すと渡した
    符号だけを使う。

    両符号の代償(2026-11-09 実測): 時間は 1.84〜2.05 倍(投票と ICP がそれぞれ 2 回ぶん)。
    向きが正しい場面(当て金 325 点・全周)では、片符号で渡したときより成功率がわずかに
    下がる —— 種 7 本 × 48 試行の平均 0.842 → 0.827(種 7 では 0.83 → 0.79)。裏返った
    場面では片符号 0.33 → 両符号 0.7 以上。

    限界: **片側だけ見えた物体 + 床** の場面では、既定でも、カメラ位置で向けた法線
    (``estimate_normals(S, viewpoint=cam)``)を渡しても、成功はほぼ 0(30 試行で 1 回)。
    法線の向きではなく、片側視で点対特徴の表が合わないことが効いている。床は事前に
    ``remove_ground`` 等で除くこと。"""
    return _surface_match(model, scene_points, scene_normals, ref_fraction, topk, refine, k_normals, seed, viewpoint=viewpoint)


def _surface_match(model, scene_points, scene_normals=None, ref_fraction=0.3, topk=5, refine=True,
                   k_normals=16, seed=0, both_signs=False, viewpoint=None):
    """:func:`surface_match` の中身。``both_signs`` は渡した法線を裏返した組でも投票する。"""
    from registration import _checked_trim, icp, apply_transform
    from scipy.spatial import cKDTree

    if viewpoint is not None:
        viewpoint = np.asarray(viewpoint, np.float64)
        if viewpoint.shape != (3,) or not np.isfinite(viewpoint).all():
            raise ValueError("viewpoint must be the position (x, y, z) of the camera in the frame of the scene")
        if not refine:
            raise ValueError("viewpoint is used by the refinement; it needs refine=True")
    unseen = {} if viewpoint is None else {
        "rmse_visible": float("inf"), "inlier_fraction_visible": 0.0, "fitted_on": "all",
        "viewpoint_note": "too few model points are visible from viewpoint near the scene; this is the answer without viewpoint"}
    model, diameter = _validated_ppf_model(model)
    model_points, model_normals = model["points"], model["normals"]
    S = np.asarray(scene_points, np.float64)
    if S.ndim != 2 or S.shape[1] != 3:
        raise ValueError("scene_points must be (N, 3)")
    if not np.isfinite(S).all():
        raise ValueError("scene_points must contain only finite values")
    if scene_normals is None:
        SN = _default_scene_normals(S, k_normals)
        # ★2026-11-09 独立レビュー: 向き付き法線の符号は「場面の重心から外向き」に決まる。
        #   床や他の物体を含む場面では物体ごと裏返ることがある(片側視+床で試行の 20 % が
        #   物体全体の符号がモデルと逆)。既定の法線のときは両方の符号で投票し、ICP 後の
        #   当てはまりで選ぶ(符号を渡されたときは渡された向きを信じる)。
        sign_choices = (1.0, -1.0)
    else:
        SN = np.asarray(scene_normals, np.float64)
        sign_choices = (1.0, -1.0) if both_signs else (1.0,)
    S, SN, dropped_scene_normal_rows = _drop_undefined_ppf_normals(
        S, SN, "scene_normals")
    dropped_model_normal_rows = int(model.get("dropped_normal_rows", 0))
    ns = S.shape[0]
    M = model_points.shape[0]
    dist_step = model["dist_step"]
    ab = model["angle_bins"]
    two_pi = 2.0 * np.pi
    rng = np.random.default_rng(seed)
    n_ref = max(1, int(round(ref_fraction * ns)))
    refs = rng.choice(ns, min(n_ref, ns), replace=False)

    tree = cKDTree(S)
    hypotheses = []
    for sgn in sign_choices:
        hypotheses.extend(_vote_hypotheses(S, sgn * SN, refs, tree, diameter, model,
                                           dist_step, ab, M, two_pi, sgn))

    if not hypotheses:
        return {"R": np.eye(3), "t": np.zeros(3), "rmse": float("inf"),
                "votes": 0.0, "inlier_fraction": 0.0,
                "dropped_model_normal_rows": dropped_model_normal_rows,
                "dropped_scene_normal_rows": dropped_scene_normal_rows, **unseen}

    hypotheses.sort(key=lambda h: -h[0])
    tol = 2.0 * dist_step
    best = None
    seen_best = None
    # 符号ごとに上位 topk を詰める(片方の符号の仮説だけで枠が埋まらないように)
    chosen = []
    for sgn in sign_choices:
        chosen.extend([h for h in hypotheses if h[3] == sgn][:max(1, int(topk))])
    for votes, R0, t0, _sgn in chosen:
        if refine:
            R, t, _aln, rmse = icp(model["points"], S, init=(R0, t0), trim=0.2)
        else:
            R, t = R0, t0
        moved = apply_transform(model["points"], R, t)
        dist, _ = tree.query(moved, k=1)
        if not refine:
            rmse = float(np.sqrt(np.mean(dist * dist)))
        inlier = float((dist <= tol).mean())
        score = (inlier, -(rmse if np.isfinite(rmse) else 1e9))
        if best is None or score > best[0]:
            best = (score, R, t, rmse, votes, inlier)
        if viewpoint is not None:
            R, t, off, share = _polish_visible(model_points, model_normals, S, tree, R, t, viewpoint, tol)
            if np.isfinite(off) and (seen_best is None or off < seen_best[0]):
                seen_best = (off, R, t, off, votes, share)
    _, R, t, rmse, votes, inlier = best
    if seen_best is not None:
        here, other = _better_view(model_points, model_normals, S, tree, R, t, viewpoint, tol)
        _, R, t, off, votes, share = seen_best
        dist = tree.query(apply_transform(model["points"], R, t), k=1)[0]      # 全部のモデル点。icp(trim=0.2) と同じ測り方
        inlier = float((dist <= tol).mean())
        rmse = float(np.sqrt(np.mean(np.partition(dist, (keep := _checked_trim(0.2, M)) - 1)[:keep] ** 2)))
        unseen = {"rmse_visible": off, "inlier_fraction_visible": share, "fitted_on": "visible", "viewpoint_note": ""}
        if here - other > VIEW_DOUBT:
            unseen["viewpoint_note"] = ("the scene fits the model better when seen from another side; check that viewpoint is the "
                                        "position of the camera in the frame of the scene (not the t of an extrinsic matrix)")
    if unseen.get("viewpoint_note"):
        warnings.warn("surface_match: " + unseen["viewpoint_note"], stacklevel=3)
    return {"R": R, "t": t, "rmse": float(rmse), "votes": float(votes),
            "inlier_fraction": float(inlier), **unseen,
            "dropped_model_normal_rows": dropped_model_normal_rows,
            "dropped_scene_normal_rows": dropped_scene_normal_rows}


def _accumulator_local_peaks(accumulator, maximum: int):
    """Return strongest circular-alpha local maxima from one PPF accumulator."""
    if maximum <= 0:
        raise ValueError("maximum must be positive")
    accumulator = np.asarray(accumulator)
    if accumulator.ndim != 2 or accumulator.shape[1] < 2:
        raise ValueError("accumulator must be a 2-D array with at least two angle bins")
    previous = np.roll(accumulator, 1, axis=1)
    following = np.roll(accumulator, -1, axis=1)
    peaks = (accumulator > 0) & (accumulator >= previous) & (accumulator > following)
    indices = np.argwhere(peaks)
    if not len(indices):
        return []
    if len(indices) > maximum:                    # 上位に入り得る物だけを並べ替える(答えは同じ)
        height = accumulator[peaks]
        indices = indices[height >= np.partition(height, len(height) - maximum)[len(height) - maximum]]
    ranked = sorted(((int(accumulator[model_index, angle_bin]), int(model_index), int(angle_bin))
                     for model_index, angle_bin in indices),
                    key=lambda item: (-item[0], item[1], item[2]))
    return ranked[:maximum]


def _vote_hypotheses(S, SN, refs, tree, diameter, model, dist_step, ab, M, two_pi, sgn,
                     peaks_per_accumulator=1, partners=None):
    """PPF voting for every reference point; returns ranked local accumulator peaks."""
    hypotheses = []
    # partners: 1 点が組む相手の数の上限。点の細かい場面で時間が点の数の 2 乗で伸びないように、決まった抽選で選ぶ
    lot = None if partners is None else np.random.default_rng(0).permutation(len(S))
    for r in refs:
        Ts = _align_to_x(S[r], SN[r])
        neighbours = np.asarray(tree.query_ball_point(S[r], r=diameter,
                                                      return_sorted=True), dtype=np.int64)
        neighbours = neighbours[neighbours != r]
        if partners is not None and len(neighbours) > partners:
            neighbours = np.sort(neighbours[np.argpartition(lot[neighbours], partners)[:partners]])
        d = S[neighbours] - S[r]
        dn = np.linalg.norm(d, axis=1)
        keep = dn >= 1e-9
        neighbours, d, dn = neighbours[keep], d[keep], dn[keep]
        if neighbours.size == 0:
            continue
        du = d / dn[:, None]
        keys = _quantized_keys(
            dn,
            _angle(np.broadcast_to(SN[r], du.shape), du),
            _angle(SN[neighbours], du),
            _angle(np.broadcast_to(SN[r], (len(neighbours), 3)), SN[neighbours]),
            dist_step,
            ab,
        )
        pg = (S[neighbours] @ Ts[:3, :3].T) + Ts[:3, 3]
        alpha_s = _alpha_of(pg)
        acc = _vote(model["table"], keys, alpha_s, M, ab)
        if acc.max() <= 0:
            continue
        for votes, model_index, angle_bin in _accumulator_local_peaks(
                acc, peaks_per_accumulator):
            alpha = angle_bin * (two_pi / ab)
            R, t = _pose_from(S[r], SN[r], model, model_index, alpha)
            hypotheses.append((float(votes), R, t, sgn))
    return hypotheses


def _thin_with_normals(P, N, cell):
    """一辺 ``cell`` のマスごとに、平均にいちばん近い点を 1 つ残す(点も法線も平均しない: 角の法線を壊さない)。"""
    _, group = np.unique(np.floor((P - P.min(axis=0)) / cell).astype(np.int64), axis=0, return_inverse=True)
    group = np.asarray(group).ravel()
    count = np.bincount(group)
    mean = np.stack([np.bincount(group, weights=P[:, k]) for k in range(3)], axis=1) / count[:, None]
    order = np.lexsort((((P - mean[group]) ** 2).sum(axis=1), group))
    keep = np.sort(order[np.r_[0, np.cumsum(count)[:-1]]])
    return P[keep], N[keep]


def _match_dense(model_points, scene_points, model_normals, scene_normals, dist_step, angle_bins,
                 k_normals, **kw):
    """点の多い組: 法線は全部の点で求め、投票は間引いた点で行い、最後の ICP と当てはまりは元の点で測る。"""
    from normals_orient import estimate_oriented_normals
    from registration import apply_transform, icp
    from scipy.spatial import cKDTree

    clouds = []
    for name, points, normals in (("points", model_points, model_normals), ("scene_points", scene_points, scene_normals)):
        P = np.asarray(points, np.float64)
        if P.ndim != 2 or P.shape[1] != 3:
            raise ValueError("%s must be (N, 3)" % name)
        if not np.isfinite(P).all():
            raise ValueError("%s must contain only finite values" % name)
        N = estimate_oriented_normals(P, k=k_normals) if normals is None else np.asarray(normals, np.float64)
        clouds.append(_drop_undefined_ppf_normals(P, N, name + " normals"))
    (M, MN, model_dropped), (S, SN, scene_dropped) = clouds
    step = _invariant_diameter(M) / 20.0 if dist_step is None else dist_step
    if not (np.isfinite(step) and step > 0):
        raise ValueError("dist_step must be a positive finite number")
    # 間引くマスは距離の刻みから始め、モデルに十分な点が残るまで細かくする。場面も同じマスで間引く
    cell, few_m = float(step), (M, MN)
    enough = min(_VOTE_POINTS_KEPT, len(M))
    for _ in range(12):
        few_m = _thin_with_normals(M, MN, cell)
        if len(few_m[0]) >= enough:
            break
        cell *= 0.8
    else:
        few_m = (M, MN)
    if len(M) <= _VOTE_POINTS:
        few_m = (M, MN)
    few_s = _thin_with_normals(S, SN, cell) if len(S) > _VOTE_POINTS else (S, SN)
    model = ppf_model(few_m[0], few_m[1], dist_step=step, angle_bins=angle_bins, k_normals=k_normals)
    # 票の少ない投票は順位が入れ替わりやすいので、詰める仮説を 2 倍にする(実測 72 組: 70 → 72 組が正解)
    kw = {**kw, "topk": 2 * max(1, int(kw.get("topk", 5)))}
    out = _surface_match(model, few_s[0], few_s[1], k_normals=k_normals, both_signs=scene_normals is None, **kw)
    out["dropped_model_normal_rows"], out["dropped_scene_normal_rows"] = model_dropped, scene_dropped
    if not np.isfinite(out["rmse"]):
        return out
    # 元の点で詰め直す。モデルは決まった乱数で 2000 点まで(姿勢の精度には足り、時間が点の数で伸びない)
    some = M if len(M) <= _REFINE_POINTS else M[np.random.default_rng(0).choice(len(M), _REFINE_POINTS, replace=False)]
    if kw.get("refine", True):
        out["R"], out["t"], _, out["rmse"] = icp(some, S, init=(out["R"], out["t"]), trim=0.2)
    d = cKDTree(S).query(apply_transform(some, out["R"], out["t"]))[0]
    if not kw.get("refine", True):
        out["rmse"] = float(np.sqrt(np.mean(d * d)))
    out["rmse"], out["inlier_fraction"] = float(out["rmse"]), float((d <= 2.0 * step).mean())
    return out


def _light_table(table, cap):
    """``cap`` 個より多くの点対が入ったバケットを外した表。

    同じ平面の上の点対は、床でも箱の面でも同じ鍵に集まる。姿勢を決める力がほとんど無いのに票の
    大半を占め、時間のほとんどを使う。全部が外れる形(平らな板など)では元の表を返す。
    """
    counts = np.diff(table.offsets)
    keep = counts <= cap
    if not np.any(keep) or counts[keep].sum() < 0.05 * counts.sum():
        return table
    return _PPFTable(table.keys[keep], np.r_[0, np.cumsum(counts[keep])].astype(np.int64),
                     table.model_indices[np.repeat(keep, counts)], table.alphas[np.repeat(keep, counts)])


def _outward_model_normals(P, k_normals):
    """物の全周の点群の法線を、外から見える向きで外向きにそろえる。

    隣へ伝えて符号を決める方法は、薄い板や角で物の一部が裏返る事がある。いろいろな向きから見て、
    手前に見える点の法線は見ている側を向く、という決まりで多数決を取る。
    """
    from normals_orient import estimate_oriented_normals
    N = estimate_oriented_normals(P, k=k_normals)
    ok = np.isfinite(N).all(axis=1)
    if np.count_nonzero(ok) < 50:
        return N
    k = np.arange(60) + 0.5
    z, a = 1.0 - 2.0 * k / 60.0, np.pi * (1.0 + math.sqrt(5.0)) * k
    views = np.stack([np.sqrt(1.0 - z * z) * np.cos(a), np.sqrt(1.0 - z * z) * np.sin(a), z], axis=1)
    size = _invariant_diameter(P)
    if not size > 0:
        return N
    from scipy.spatial import cKDTree
    cell = 3.0 * float(np.median(cKDTree(P).query(P, k=2)[0][:, 1]))
    if not cell > 0:
        return N
    vote = np.zeros(len(P))
    for v in views:
        e = np.cross(v, [1.0, 0.0, 0.0] if abs(v[0]) < 0.8 else [0.0, 1.0, 0.0])
        e /= np.linalg.norm(e)
        q = np.floor(np.stack([P @ e, P @ np.cross(v, e)], axis=1) / cell).astype(np.int64)
        q -= q.min(axis=0)
        flat = q[:, 0] * (q[:, 1].max() + 1) + q[:, 1]
        depth = P @ v
        top = np.full(int(flat.max()) + 1, -np.inf)
        np.maximum.at(top, flat, depth)
        c = N @ v
        vote += np.where((top[flat] - depth < 0.5 * cell) & (np.abs(c) > 0.5), c, 0.0)
    flip = vote < 0.0
    N[flip] = -N[flip]
    return N


class _PoseCheck:
    """姿勢の候補を、片側しか見えない場面でも公平に詰めて採点する。

    対応は **場面の点 → モデル** の向きに取る。場面に見えている点には必ずモデルの面があるが、逆は成り立たない
    (裏側や隠れた所のモデルの点には相手が無く、近くの別の点へ引かれて姿勢がずれる)。
    """

    def __init__(self, M, MN, S, SN, step, diameter, viewpoint, signed):
        from scipy.spatial import cKDTree
        self.M, self.MN, self.S, self.SN = M, MN, S, SN
        self.step, self.diameter, self.view, self.signed = step, diameter, viewpoint, signed
        self.model_tree, self.scene_tree = cKDTree(M), cKDTree(S)
        self.face_tree = cKDTree(np.concatenate([M, 4.0 * step * MN], axis=1))
        self.centre = 0.5 * (M.min(axis=0) + M.max(axis=0))
        self.radius = float(np.linalg.norm(M - self.centre, axis=1).max())
        spacing = np.median(self.model_tree.query(M, k=2)[0][:, 1]) if len(M) > 1 else 0.0
        self.reach = max(1.5 * step, 3.0 * float(spacing))      # 面に沿った向きに許す、相手の点までの距離
        if viewpoint is not None:
            ray = S - viewpoint
            self.range = np.maximum(np.linalg.norm(ray, axis=1), 1e-12)
            self.ray_tree = cKDTree(ray / self.range[:, None])
            some = np.random.default_rng(0).choice(len(S), min(len(S), 2000), replace=False)
            self.ray_gap = 2.5 * float(np.median(self.ray_tree.query((ray / self.range[:, None])[some], k=2)[0][:, 1]))

    def near(self, R, t, margin=0.0):
        """モデルを囲む球に入る場面の点を、モデルの座標で返す。"""
        idx = self.scene_tree.query_ball_point(R @ self.centre + t, self.radius + margin)
        idx = np.asarray(idx, dtype=np.int64)
        return (self.S[idx] - t) @ R, self.SN[idx] @ R

    def agree(self, a, b, limit, among=None):
        """法線がそろう点。場面の法線の符号が決まらない時は、``among`` の中で多い側の符号に合わせる。"""
        c = (a * b).sum(axis=1)
        if not self.signed:
            strong = c if among is None else c[among]
            if np.count_nonzero(strong < -limit) > np.count_nonzero(strong > limit):
                c = -c
        return c > limit

    def refine(self, R, t, gates, rounds):
        """場面の点をモデルの面へ寄せる ICP。離れた点と、法線の合わない点は使わない。"""
        P, N = self.near(R, t, gates[0])
        if len(P) < 6:
            return R, t
        Ri, ti = np.eye(3), np.zeros(3)                       # モデルの座標で、場面の点を動かす分
        for gate in gates:
            for _ in range(rounds):
                X, XN = P @ Ri.T + ti, N @ Ri.T
                d, j = self.model_tree.query(X, distance_upper_bound=gate + self.reach)
                ok = np.flatnonzero(np.isfinite(d))
                Q, QN = self.M[j[ok]], self.MN[j[ok]]
                off = ((X[ok] - Q) * QN).sum(axis=1)
                use = (np.abs(off) < gate) & self.agree(XN[ok], QN, 0.7, np.abs(off) < gate)
                if np.count_nonzero(use) < 6:
                    break
                x, n, r = X[ok][use], QN[use], off[use]
                w = (1.0 - (r / gate) ** 2) ** 2
                c = x.mean(axis=0)
                A = np.concatenate([np.cross(x - c, n) / self.radius, n], axis=1)
                H = (A * w[:, None]).T @ A
                H[np.diag_indices(6)] += 1e-3 * np.trace(H) / 6.0  # 面だけで決まらない向き(円柱の軸回り)は動かさない
                s = -np.linalg.solve(H, A.T @ (w * r))
                turn = s[:3] / self.radius
                angle = float(np.linalg.norm(turn))
                k = turn / max(angle, 1e-15)
                K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
                dR = np.eye(3) + math.sin(angle) * K + (1.0 - math.cos(angle)) * K @ K
                Ri, ti = dR @ Ri, dR @ (ti - c) + c + s[3:]
                if angle * self.radius + np.linalg.norm(s[3:]) < 1e-3 * self.step:
                    break
        U, _, Vt = np.linalg.svd(Ri)
        Ri = U @ Vt
        # モデルの座標での x' = Ri x + ti を、モデル → 場面の姿勢に直す
        Rn = R @ Ri.T
        return Rn, t - Rn @ ti

    def score(self, R, t, tol, rows=None):
        """(点数, 見えるはずの所のうち見えている割合, 合った場面の点の数, 食い違いの割合)。"""
        seen, against, buried, n_on = self.parts(R, t, tol, rows)
        a, b, c = _SCORE_POWERS if self.view is None else _SCORE_POWERS_VIEW
        # 1 方向から見える面は多くても全体の半分ほど。順位を決められるよう、ここでは 1 で頭打ちにしない
        full = 2.0 * seen if self.view is None else seen
        return full ** a * (1.0 - against) ** b * (1.0 - buried) ** c, seen, n_on, max(against, buried)

    def parts(self, R, t, tol, rows=None):
        """(見えている割合, 物の向こうが見えている割合, 面の続き・埋まりの割合, 合った場面の点の数)。"""
        P, N = self.near(R, t, self.reach + 2.0 * self.step)
        if len(P) == 0:
            return 0.0, 0.0, 0.0, 0
        d, j = self.model_tree.query(P)
        off = ((P - self.M[j]) * self.MN[j]).sum(axis=1)
        flat = np.abs(off) < tol
        # 視点が無いと、場面の法線は物の一部(細い突起など)だけ裏返る事がある。合った点は符号を問わずに数える
        c = (N * self.MN[j]).sum(axis=1)
        on = flat & (d < self.reach) & ((c if self.signed else np.abs(c)) > 0.7)
        # モデルの縁を越えて同じ面が続いている: 床や大きな面に、物の平らな面を重ねただけの姿勢
        # (縁の点の法線は 2 つの面の間でなまるので、位置と法線の両方が近いモデルの点と比べる)
        rest = np.flatnonzero(~on)
        turn = 1.0 if self.signed or (N[on] * self.MN[j[on]]).sum() >= 0.0 else -1.0
        side = self.face_tree.query(np.concatenate([P[rest], 4.0 * self.step * turn * N[rest]], axis=1))[1]
        gap = P[rest] - self.M[side]
        lift = (gap * turn * N[rest]).sum(axis=1)
        along = np.linalg.norm(gap - lift[:, None] * turn * N[rest], axis=1)
        beyond = ((np.abs(lift) < tol) & ((turn * N[rest] * self.MN[side]).sum(axis=1) > 0.9)
                  & (along >= self.reach) & (along < self.reach + 2.0 * self.step))
        # 見えている面の点がモデルの中身に埋まる事は無い(法線が最寄りの向きとそろう点だけを数える)
        inside = (off < -2.0 * tol) & (-off > 0.8 * d)
        n_on = int(np.count_nonzero(on))
        if n_on < 6:
            return 0.0, 0.0, 0.0, n_on
        against_on = np.count_nonzero(inside) + np.count_nonzero(beyond)
        buried = float(against_on) / (n_on + against_on)
        M, MN = (self.M, self.MN) if rows is None else (self.M[rows], self.MN[rows])
        X, XN = M @ R.T + t, MN @ R.T
        if self.view is None:
            ds, js = self.scene_tree.query(X)
            hit = (np.abs(((X - self.S[js]) * XN).sum(axis=1)) < tol) & (ds < self.scene_reach()) & (np.abs((self.SN[js] * XN).sum(axis=1)) > 0.7)
            return float(hit.mean()), 0.0, buried, n_on
        ray = X - self.view
        depth = np.maximum(np.linalg.norm(ray, axis=1), 1e-12)
        u = ray / depth[:, None]
        facing = -(u * XN).sum(axis=1) > 0.15
        # 自分の手前の面に隠れる所を外す: 視線の向きで近い自分の点が、ずっと手前にある
        from scipy.spatial import cKDTree
        width = 0.6 * self.reach / float(np.median(depth))
        if np.count_nonzero(facing) < 3:
            return 0.0, 0.0, buried, n_on
        front = np.flatnonzero(facing)
        gap, who = cKDTree(u[front]).query(u[front], k=min(8, len(front)), distance_upper_bound=width)
        near = np.where(np.isfinite(gap), np.r_[depth[front], np.inf][np.minimum(who, len(front))], np.inf).min(axis=1)
        front = front[depth[front] - near < 1.5 * self.reach]
        g, k = self.ray_tree.query(u[front])
        slope = np.clip(-(u[front] * XN[front]).sum(axis=1), 0.15, 1.0)
        diff = (self.range[k] - depth[front]) * slope          # 面に垂直な向きのずれに直す
        seen = g < max(self.ray_gap, width)
        match = seen & (np.abs(diff) < 2.0 * tol)
        through = seen & (diff > 3.0 * tol)                     # 物があるはずの所の向こう側が見えている
        blank = ~seen                                         # 何も返っていない(吸う面・板で消した所もある)
        total = float(len(front))
        bad = (np.count_nonzero(through) + 0.2 * np.count_nonzero(blank)) / total
        good = np.count_nonzero(match) / total
        against = bad / max(bad + good, 1e-12)
        return float(good), float(against), buried, n_on

    def scene_reach(self):
        if not hasattr(self, "_scene_reach"):
            some = np.random.default_rng(0).choice(len(self.S), min(len(self.S), 2000), replace=False)
            self._scene_reach = max(self.reach, 2.0 * float(np.median(self.scene_tree.query(self.S[some], k=2)[0][:, 1])))
        return self._scene_reach


def _match_partial(model_points, scene_points, model_normals, scene_normals, dist_step, angle_bins,
                   k_normals, viewpoint=None, ref_fraction=0.3, topk=5, seed=0, start=None, debug=None):
    """:func:`find_surface_pose` の中身。投票 → 全候補の粗い採点 → 上位を詰める → 見える所だけで採点。

    ``start`` は先に求めてある答え(:func:`surface_match` の dict)。十分に合っていればそのまま返す。"""
    from normals_orient import estimate_oriented_normals
    from pointcloud import estimate_normals
    from scipy.spatial import cKDTree

    if viewpoint is not None:
        viewpoint = np.asarray(viewpoint, np.float64)
        if viewpoint.shape != (3,) or not np.isfinite(viewpoint).all():
            raise ValueError("viewpoint must be 3 finite numbers: the camera centre in scene coordinates")
    fraction, topk = float(ref_fraction), max(1, int(topk))
    clouds = []
    for name, points, normals, view in (("points", model_points, model_normals, None),
                                        ("scene_points", scene_points, scene_normals, viewpoint)):
        P = np.asarray(points, np.float64)
        if P.ndim != 2 or P.shape[1] != 3:
            raise ValueError("%s must be (N, 3)" % name)
        if not np.isfinite(P).all():
            raise ValueError("%s must contain only finite values" % name)
        if normals is not None:
            N = np.asarray(normals, np.float64)
        elif view is not None:
            N = estimate_normals(P, k=k_normals, viewpoint=view)
        else:
            N = (_outward_model_normals if name == "points" else estimate_oriented_normals)(P, k_normals)
        clouds.append(_drop_undefined_ppf_normals(P, N, name + " normals"))
    (M, MN, model_dropped), (S, SN, scene_dropped) = clouds
    diameter = _invariant_diameter(M)
    step = diameter / 20.0 if dist_step is None else dist_step
    if not (np.isfinite(step) and step > 0):
        raise ValueError("dist_step must be a positive finite number")
    step = float(step)
    signed = scene_normals is not None or viewpoint is not None
    limit = _FOUND_SCORE if viewpoint is None else _FOUND_SCORE_VIEW
    check = _PoseCheck(M, MN, S, SN, step, diameter, viewpoint, signed)
    if start is not None:
        s = check.score(start["R"], start["t"], 0.3 * step)
        if s[0] >= limit and s[2] >= 30:
            return {**start, "found": True, "score": float(min(s[0], 1.0)), "visible_fraction": float(s[1]), "reason": ""}
    cell, few_m = step, (M, MN)
    if len(M) > _VOTE_POINTS_KEPT:
        for _ in range(12):
            few_m = _thin_with_normals(M, MN, cell)
            if len(few_m[0]) >= _VOTE_POINTS_KEPT:
                break
            cell *= 0.8
        else:
            few_m = (M, MN)
    few_s = _thin_with_normals(S, SN, cell) if len(S) > _VOTE_POINTS_KEPT else (S, SN)
    model = ppf_model(few_m[0], few_m[1], dist_step=step, angle_bins=angle_bins, k_normals=k_normals)
    voting = {**model, "table": _light_table(model["table"], 2 * len(few_m[0]))}
    out = {"R": np.eye(3), "t": np.zeros(3), "rmse": float("inf"), "votes": 0.0, "inlier_fraction": 0.0,
           "dropped_model_normal_rows": model_dropped, "dropped_scene_normal_rows": scene_dropped,
           "found": False, "score": 0.0, "visible_fraction": 0.0, "reason": "no votes"}
    P, N = few_s
    count = max(1, min(int(round(fraction * len(P))), _MAX_REFS if signed else _MAX_REFS // 2))
    refs = np.random.default_rng(seed).choice(len(P), min(count, len(P)), replace=False)
    tree = cKDTree(P)
    found = []
    for sign in ((1.0,) if signed else (1.0, -1.0)):
        found.extend(_vote_hypotheses(P, sign * N, refs, tree, model["diameter"], voting, step, int(angle_bins),
                                      len(few_m[0]), 2.0 * np.pi, sign, _PEAKS_PER_REF, _PARTNERS))
    if not found:
        return out
    # 粗い採点は候補の全部に: 票の順位は床や大きな面で入れ替わるので、上位だけに絞らない
    votes = np.array([h[0] for h in found])
    Rs, ts = np.stack([h[1] for h in found]), np.stack([h[2] for h in found])
    pick = np.random.default_rng(1).choice(len(few_m[0]), min(len(few_m[0]), 150), replace=False)
    X = np.einsum("hij,nj->hni", Rs, few_m[0][pick]) + ts[:, None]
    XN = np.einsum("hij,nj->hni", Rs, few_m[1][pick])
    d, j = tree.query(X.reshape(-1, 3))
    c = (N[j] * XN.reshape(-1, 3)).sum(axis=1)
    hit = ((d < 2.0 * step) & ((c if signed else np.abs(c)) > 0.8)).reshape(len(found), -1)
    if viewpoint is None:
        coarse = hit.mean(axis=1)
    else:
        w = viewpoint - X
        w = (w * XN).sum(axis=2) > 0.0
        coarse = (hit & w).sum(axis=1) / np.maximum(w.sum(axis=1), 10)
    order = np.lexsort((-votes, -coarse))
    # 同じ姿勢の候補をまとめ、違う物を _KEEP 個まで残す
    probe = few_m[0][pick[:12]]
    moved = np.einsum("hij,nj->hni", Rs, probe) + ts[:, None]
    kept = []
    for h in order:
        if all(np.linalg.norm(moved[h] - moved[k], axis=1).mean() > 2.0 * step for k in kept):
            kept.append(h)
            if len(kept) >= max(3 * _KEEP, topk):
                break
    rows = np.random.default_rng(2).choice(len(M), min(len(M), 600), replace=False)
    small = _PoseCheck(M, MN, P, N, step, diameter, viewpoint, signed)
    # 詰める前に、床や大きな面に重なっただけの候補を落とす(ずれを見込んで甘い幅で見る)
    first = np.array([small.score(Rs[h], ts[h], step, rows[:200])[0] for h in kept])
    kept = [kept[k] for k in np.argsort(-first, kind="stable")[:max(_KEEP, topk)]]
    trial = []
    for h in kept:
        R, t = small.refine(Rs[h], ts[h], (2.0 * step, step), 6)
        trial.append((small.score(R, t, 0.5 * step, rows)[0], R, t, votes[h]))
    trial.sort(key=lambda q: -q[0])
    last, spots = [], []
    for _s, R, t, v in trial:
        spot = probe @ R.T + t                              # 詰めた結果が同じ姿勢になった候補は 1 つだけ
        if any(np.linalg.norm(spot - q, axis=1).mean() < 0.5 * step for q in spots):
            continue
        spots.append(spot)
        if len(spots) > 3 * topk:
            break
        R, t = check.refine(R, t, (step, 0.5 * step, 0.25 * step), 8)
        last.append((check.score(R, t, 0.3 * step), R, t, v))
    if start is not None and np.isfinite(start["rmse"]):
        last.append((check.score(start["R"], start["t"], 0.3 * step), start["R"], start["t"], start["votes"]))
    # 順位には、説明できた場面の点の多さも入れる: 物の一部(ピンなど)が合っていない姿勢は、
    # 見える割合ではほとんど負けないが、場面の点が余る
    most = max(max(q[0][2] for q in last), 1)
    best = max(last, key=lambda q: q[0][0] * (q[0][2] / most) ** _EXPLAINED_POWER)
    if debug is not None:
        debug.update(Rs=Rs, ts=ts, order=order, kept=kept, trial=trial, check=check, last=last)
    (score, share, n_on, against), R, t, v = best
    some = M if len(M) <= _REFINE_POINTS else M[np.random.default_rng(0).choice(len(M), _REFINE_POINTS, replace=False)]
    d = np.sort(check.scene_tree.query(some @ R.T + t)[0])
    if n_on < 30:
        reason = "too few scene points on the model (%d)" % n_on
    elif score < limit:
        a, _b, _c = _SCORE_POWERS if viewpoint is None else _SCORE_POWERS_VIEW
        alone = (2.0 * share if viewpoint is None else share) ** a      # 食い違いが無かった時の点数
        reason = ("the scene contradicts the pose (%.0f %% of the evidence)" % (100 * against) if score < 0.95 * alone
                  else "too little of the model is seen (%.0f %%)" % (100 * share))
    else:
        reason = ""
    keep = max(1, int(round(0.8 * len(d))))                  # icp(trim=0.2) と同じ数え方
    out.update(R=R, t=t, rmse=float(np.sqrt(np.mean(d[:keep] ** 2))), votes=float(v),
               inlier_fraction=float((d <= 2.0 * step).mean()), score=float(min(score, 1.0)),
               visible_fraction=float(share), found=not reason, reason=reason)
    return out


def find_surface_pose(model_points, scene_points, model_normals=None,
                      scene_normals=None, dist_step: float = None,
                      angle_bins: int = 30, k_normals: int = 16, viewpoint=None, **kw) -> dict:
    """既知の物体(モデル点群)が場面の点群のどこにあるかを、点対特徴(PPF)の投票と ICP で求める(``pose``)。

    HALCON ``find_surface_model`` にあたる初期値の要らない 6-DoF 照合(Drost et al., CVPR 2010):
    :func:`ppf_model` でモデルの点対特徴を表にし、:func:`surface_match` で場面の参照点ごとに
    投票して上位の仮説を ICP で詰める。同じモデルを多くの場面へ当てるときは 2 段の形を使う。
    素の関数(``fullseye.find_surface_pose``)は ``{R, t, rmse, votes, inlier_fraction}`` の
    dict を返し、台帳 ``fullseye.ledger.find_surface_pose`` は ``pose`` の正典 ``(R, t)`` を返す
    (残りは ``.raw``)。``(R, t)`` はモデルを場面へ写す: ``scene ≈ model @ R.T + t``(点は
    (N, 3)、単位はそのまま)。法線を渡さなければ ``k_normals`` 近傍で向きつき法線を推定する。
    ``dist_step`` の既定はモデルの直径の 1/20、``angle_bins`` は角度の分割数。
    ``refine=True`` の RMSE は trimmed ICP 残差、``refine=False`` は投票姿勢から
    測ったモデル全点の最近傍 RMSE で、定義が異なるため同じ閾値で比較しない。

    片側しか見えない場面: カメラで写した点群では、物の裏側と隠れた所の点が無い。**カメラの位置が
    分かる時は ``viewpoint``** (場面の座標で 3 つの数。カメラ座標の点群なら ``(0, 0, 0)``)**を渡す**。
    法線をカメラの側にそろえ、見えるはずの所だけで採点し、物があるはずの所の向こう側が見えている姿勢を
    落とす。渡さなくても動くが、当たりは減る。

    答えには次の 4 つも入る。物が無い場面でも ``R`` と ``t`` は一番ましな姿勢なので、**使う前に
    ``found`` を見る**こと。

    - ``found``: 見つかったと言えるか。``False`` の時は ``reason`` に理由(英語の短い文)
    - ``score``: 0〜1 の点数。確率ではない
    - ``visible_fraction``: その姿勢で場面の点と合った所の割合。``viewpoint`` を渡した時はカメラから
      見えるはずの面のうち、渡さない時はモデルの全部の点のうち(片側だけなら多くて半分ほど)

    ``found`` は間違う事がある: 同じ太さの円柱や同じ大きさの箱など、見える所がよく似た別の物は
    見分けられない。``refine=False`` では 4 つとも入らない(投票だけの前からの答え)。

    ★回転対称な物体(球・円柱・平板)は姿勢が一意に決まらない —— 対称の分だけ別の答えが
    同じ票を取る。照合が外れたとき(仮説が 1 つも立たない)は ``rmse`` が inf、``votes`` が 0。

    ``viewpoint`` は場面の座標でのカメラの位置で、外部パラメータの t ではない。:func:`ppf_model` の答えを渡す 2 段の形
    (``find_surface_pose(scene, model, viewpoint=...)``)では :func:`surface_match` の ``viewpoint`` として効き、答えに入る物もそちらの説明による。

    空の入力(``model_points`` が 0 要素)は ``ValueError``。
    拒否(``ValueError``): 点群が (N, 3) でない、モデル点が 5 個未満、場面の点群が空。
    """
    if isinstance(scene_points, dict):
        # 再現台本の二段呼び出し ``find_surface_pose(scene, ppf_model)`` も受ける。
        # descriptor を再構築せず、場面側の未定義法線だけを surface_match
        # で除外する。 / Compatibility form: (scene cloud, reusable descriptor).
        if np.asarray(model_points).size == 0:
            raise ValueError("find_surface_pose: scene_points is empty — pass the scene cloud")
        supplied_scene_normals = scene_normals if scene_normals is not None else model_normals
        return surface_match(scene_points, model_points, supplied_scene_normals,
                             k_normals=k_normals, viewpoint=viewpoint, **kw)
    if np.asarray(model_points).size == 0:
        raise ValueError("find_surface_pose: model_points is empty — pass at least 5 (x, y, z) points")
    if np.asarray(scene_points).size == 0:
        raise ValueError("find_surface_pose: scene_points is empty — pass the scene cloud")
    if kw.pop("refine", True):
        if viewpoint is None and max(len(model_points), len(scene_points)) <= _VOTE_POINTS:
            kw["start"] = surface_match(
                ppf_model(model_points, model_normals, dist_step=dist_step, angle_bins=angle_bins, k_normals=k_normals),
                scene_points, scene_normals, k_normals=k_normals, **kw)
        return _match_partial(model_points, scene_points, model_normals, scene_normals, dist_step,
                              angle_bins, k_normals, viewpoint=viewpoint, **kw)
    kw["refine"] = False
    if max(len(model_points), len(scene_points)) > _VOTE_POINTS:
        return _match_dense(model_points, scene_points, model_normals, scene_normals, dist_step,
                            angle_bins, k_normals, **kw)
    model = ppf_model(model_points, model_normals, dist_step=dist_step,
                      angle_bins=angle_bins, k_normals=k_normals)
    return surface_match(model, scene_points, scene_normals, k_normals=k_normals, **kw)


def _restore_ppf_table(table, size):
    """保存された投票表を検査して配列に戻す。 / Validate and restore a saved voting index."""
    error = "model PPF table has invalid keys, offsets, indices or vote angles"
    if isinstance(table, dict) and table:
        key = next(iter(table))
        if isinstance(key, tuple) or (isinstance(key, str) and key.startswith("(")):
            raise ValueError("legacy tuple-key PPF table; rebuild with "
                             "ppf_model(model['points'], model['normals'], "
                             "dist_step=model['dist_step'], angle_bins=model['angle_bins']) "
                             "and save the returned model")
    if not isinstance(table, dict) or not {"keys", "offsets", "model_indices", "alphas"} <= table.keys():
        raise ValueError(error)

    def numbers(name):
        source = table[name]
        if isinstance(source, (list, tuple)) and any(isinstance(v, (bool, np.bool_)) for v in source):
            raise ValueError(error)
        return np.asarray(source)

    def integers(name, upper):
        values = numbers(name)
        if (values.ndim != 1 or (values.size and values.dtype.kind not in "iu")
                or np.any(values < 0) or np.any(values > upper)):
            raise ValueError(error)
        return values.astype(np.int64, copy=False)

    try:
        keys = integers("keys", np.iinfo(np.int64).max)
        offsets = integers("offsets", size * (size - 1))
        indices = integers("model_indices", size - 1)
        alphas = numbers("alphas")
        if alphas.dtype.kind not in "iuf":
            raise ValueError(error)
        alphas = alphas.astype(np.float64, copy=False)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(error) from None
    if (len(offsets) != len(keys) + 1 or offsets[0] != 0 or offsets[-1] != len(indices)
            or np.any(keys[1:] <= keys[:-1]) or np.any(offsets[1:] <= offsets[:-1])
            or alphas.shape != indices.shape or not np.isfinite(alphas).all()
            or np.any(np.abs(alphas) > np.pi)):
        raise ValueError(error)
    return _PPFTable(keys, offsets, indices.astype(np.int32, copy=False), alphas)


def _validated_ppf_model(model):
    """Validate a reusable PPF descriptor before any consumer uses it."""
    required = {"points", "normals", "table", "dist_step", "angle_bins"}
    if not isinstance(model, dict) or not required.issubset(model):
        raise ValueError("model must be a descriptor returned by ppf_model")
    points = np.asarray(model["points"], np.float64)
    normals = np.asarray(model["normals"], np.float64)
    if points.ndim != 2 or points.shape[1:] != (3,) or points.shape[0] < 5:
        raise ValueError("model points must be (N, 3) with N >= 5")
    if normals.shape != points.shape:
        raise ValueError("model normals must match model points")
    if not np.isfinite(points).all() or not np.isfinite(normals).all():
        raise ValueError("model points and normals must be finite")
    _normalise_ppf_normals(normals, points.shape, "model normals")
    diameter = float(model["diameter"]) if "diameter" in model else _invariant_diameter(points)
    if not np.isfinite(diameter) or diameter <= 0.0:
        raise ValueError("model diameter must be finite and positive")
    table = model["table"]
    if not isinstance(table, _PPFTable):
        table = _restore_ppf_table(table, len(points))
    if points is not model["points"] or normals is not model["normals"] or table is not model["table"]:
        model = {**model, "points": points, "normals": normals, "table": table}
    return model, diameter


def _validated_ppf_scene(scene_points, scene_normals, k_normals):
    """Validate the scene for PPF voting. / PPF 投票用の場面を検査。"""
    scene = np.asarray(scene_points, np.float64)
    if scene.ndim != 2 or scene.shape[1:] != (3,) or scene.shape[0] == 0:
        raise ValueError("scene_points must be a non-empty (N, 3) array")
    if not np.isfinite(scene).all():
        raise ValueError("scene_points contains NaN or infinity")
    if scene_normals is None:
        scene_normals_array = _default_scene_normals(scene, k_normals)
        sign_choices = (1.0, -1.0)
    else:
        scene_normals_array = np.asarray(scene_normals, np.float64)
        if scene_normals_array.shape != scene.shape:
            raise ValueError("scene_normals must match scene_points")
        if not np.isfinite(scene_normals_array).all():
            raise ValueError("scene_normals contains NaN or infinity")
        lengths = np.linalg.norm(scene_normals_array, axis=1)
        if np.any(lengths <= 0.0):
            raise ValueError("scene_normals contains a zero vector")
        scene_normals_array = scene_normals_array / lengths[:, None]
        sign_choices = (1.0,)
    return scene, scene_normals_array, sign_choices


def ppf_pose_hypotheses(model: dict, scene_points, scene_normals=None,
                        top_n: int = 5, ref_fraction: float = 0.3,
                        refine: bool = True, k_normals: int = 16,
                        seed: int = 0) -> list[PoseHypothesis]:
    """Return the top-N PPF poses instead of collapsing the vote to one pose.

    ``model`` is the reusable descriptor from :func:`ppf_model`.  Each result is
    a :class:`PoseHypothesis` containing ``R``, ``t``, raw votes, a bounded score,
    inlier fraction and ICP RMSE.  The score is
    ``inlier_fraction / (1 + rmse / model_diameter)``; it is used only for
    ranking and is not a calibrated probability.  The inlier distance is two
    PPF distance steps.  With ``refine=False`` RMSE is measured from the voted
    pose rather than reported as NaN.

    Empty/non-finite input, bad normals, invalid ``top_n``/``ref_fraction`` and
    an accumulator with no votes raise ``ValueError``.  The returned list can
    contain symmetry-equivalent or same-instance poses; pass it to
    :func:`pose_nms_symmetry` when those should be merged.

    既存 PPF 表から最良1件へ潰さず上位 N 姿勢を返す。返りは R、t、票、順位用
    score、インライア率、ICP RMSE を持つ。空、非有限値、法線不正、無投票は
    fail-closed。対称で等価な候補の統合は :func:`pose_nms_symmetry` が担う。

    Examples
    --------
    >>> import numpy as np
    >>> x = np.linspace(-1.0, 1.0, 6)
    >>> model_points = np.array([(a, b, 0.2*a*b) for a in x for b in x])
    >>> normals = np.tile([0.0, 0.0, 1.0], (len(model_points), 1))
    >>> descriptor = ppf_model(model_points, normals, angle_bins=24)
    >>> t_true = np.array([0.3, -0.2, 1.4])
    >>> scene = model_points + t_true
    >>> poses = ppf_pose_hypotheses(descriptor, scene, normals, top_n=2, seed=3)
    >>> bool(np.linalg.norm(poses[0].t - t_true) < 1e-6)
    True
    """
    from registration import apply_transform, icp
    from scipy.spatial import cKDTree

    if isinstance(top_n, (bool, np.bool_)) or int(top_n) != top_n or int(top_n) <= 0:
        raise ValueError("top_n must be a positive integer")
    top_n = int(top_n)
    fraction = float(ref_fraction)
    if not math.isfinite(fraction) or not 0.0 < fraction <= 1.0:
        raise ValueError("ref_fraction must be finite and in (0, 1]")
    model, diameter = _validated_ppf_model(model)
    scene, normals, sign_choices = _validated_ppf_scene(scene_points, scene_normals, int(k_normals))
    model_points = model["points"]
    model_size = model_points.shape[0]
    dist_step = float(model["dist_step"])
    angle_bins = int(model["angle_bins"])
    if not math.isfinite(dist_step) or dist_step <= 0.0 or angle_bins < 2:
        raise ValueError("model has invalid dist_step or angle_bins")
    tree = cKDTree(scene)
    rng = np.random.default_rng(seed)
    reference_count = max(1, int(round(fraction * len(scene))))
    references = rng.choice(len(scene), min(reference_count, len(scene)), replace=False)
    raw = []
    peaks_per_accumulator = max(
        top_n, _ACCUMULATOR_PEAK_MULTIPLIER * top_n)
    for sign in sign_choices:
        raw.extend(_vote_hypotheses(
            scene, sign * normals, references, tree, diameter, model, dist_step,
            angle_bins, model_size, 2.0 * np.pi, sign, peaks_per_accumulator))
    if not raw:
        raise ValueError("PPF voting produced no votes")
    raw.sort(key=lambda item: -item[0])
    # Refining every scene-reference maximum is needlessly unbounded.  Keep a
    # named multiple of the requested output from each normal-sign branch.
    refinement_count = max(top_n, _HYPOTHESIS_REFINEMENT_MULTIPLIER * top_n)
    selected = []
    for sign in sign_choices:
        selected.extend([item for item in raw if item[3] == sign][:refinement_count])
    tolerance = _DEFAULT_INLIER_DISTANCE_STEPS * dist_step
    hypotheses = []
    for votes, initial_rotation, initial_translation, _sign in selected:
        if refine:
            rotation, translation, _aligned, _reported_rmse = icp(
                model_points, scene, init=(initial_rotation, initial_translation), trim=0.2)
        else:
            rotation, translation = initial_rotation, initial_translation
        moved = apply_transform(model_points, rotation, translation)
        distances, _indices = tree.query(moved, k=1)
        rmse = float(np.sqrt(np.mean(distances * distances)))
        inlier = float(np.mean(distances <= tolerance))
        score = float(inlier / (1.0 + rmse / diameter))
        hypotheses.append(PoseHypothesis(
            R=rotation, t=translation, votes=int(votes), score=score,
            inlier_fraction=inlier, rmse=rmse))
    hypotheses.sort(key=lambda item: (-item.score, -item.votes, item.rmse,
                                      tuple(item.t.tolist())))
    return hypotheses[:top_n]


def _hypothesis(value, index: int) -> PoseHypothesis:
    if isinstance(value, PoseHypothesis):
        return value
    if isinstance(value, dict):
        try:
            return PoseHypothesis(
                R=value["R"], t=value["t"], votes=value["votes"], score=value["score"],
                inlier_fraction=value["inlier_fraction"], rmse=value.get("rmse", 0.0))
        except KeyError as exc:
            raise ValueError(f"hypotheses[{index}] is missing {exc.args[0]!r}") from exc
    raise ValueError(f"hypotheses[{index}] must be PoseHypothesis or a mapping")


def _symmetry_matrix(value, index: int):
    transform = np.asarray(value, np.float64)
    if transform.shape != (4, 4) or not np.isfinite(transform).all():
        raise ValueError(f"symmetries[{index}] must be a finite (4, 4) matrix")
    rotation = transform[:3, :3]
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=_BOP_SYMMETRY_ATOL,
                       rtol=0.0):
        raise ValueError(f"symmetries[{index}] rotation is not orthonormal")
    if not math.isclose(float(np.linalg.det(rotation)), 1.0,
                        abs_tol=_BOP_SYMMETRY_ATOL, rel_tol=0.0):
        raise ValueError(f"symmetries[{index}] rotation is not proper")
    if not np.allclose(transform[3], (0.0, 0.0, 0.0, 1.0), atol=_POSE_ATOL, rtol=0.0):
        raise ValueError(f"symmetries[{index}] has an invalid homogeneous last row")
    return transform


def _symmetry_pose_distance(first, second, points, symmetries):
    moved_first = points @ first.R.T + first.t
    best = float("inf")
    for transform in symmetries:
        symmetric = points @ transform[:3, :3].T + transform[:3, 3]
        moved_second = symmetric @ second.R.T + second.t
        distance = float(np.linalg.norm(moved_first - moved_second, axis=1).max())
        best = min(best, distance)
    return best


def pose_nms_symmetry(hypotheses, model_points, symmetries=(),
                      distance_threshold: float = 1.0,
                      top_n: int | None = None) -> list[PoseHypothesis]:
    """Suppress only symmetry-equivalent poses within a model-space distance.

    Candidates are processed by descending ``score`` (then votes).  A candidate
    is removed only if the maximum transformed-model-point distance to a kept
    pose, minimized over the supplied BOP 4x4 symmetries, is at most
    ``distance_threshold``.  Consequently a symmetry-equivalent orientation is
    merged, while a non-equivalent orientation or another object instance whose
    translation is farther away remains.  Identity is inserted automatically.

    This is an exact point-set test over the supplied points, not a bounding-box
    proxy.  The threshold uses the same unit as ``model_points`` and ``t``.
    Empty, non-finite or malformed inputs fail closed.

    score と票の順に候補を見て、BOP 4x4 対称変換のどれかを介したモデル点の最大距離が
    閾値以下の時だけ抑制する。したがって対称で同じ向きはまとまり、非対称な向きと、
    並進の離れた別個体は残る。箱・球の代用ではなく指定モデル点を直接測る。

    Examples
    --------
    >>> points = np.array([[1., 0., 0.], [-1., 0., 0.], [0., .3, .2]])
    >>> a = PoseHypothesis(np.eye(3), np.zeros(3), 9, .9, .9, .1)
    >>> b = PoseHypothesis(np.eye(3), np.array([5., 0., 0.]), 8, .8, .8, .2)
    >>> len(pose_nms_symmetry([a, b], points, distance_threshold=.5))
    2
    """
    points = np.asarray(model_points, np.float64)
    if points.ndim != 2 or points.shape[1:] != (3,) or points.shape[0] == 0:
        raise ValueError("model_points must be a non-empty (N, 3) array")
    if not np.isfinite(points).all():
        raise ValueError("model_points contains NaN or infinity")
    threshold = float(distance_threshold)
    if not math.isfinite(threshold) or threshold < 0.0:
        raise ValueError("distance_threshold must be finite and non-negative")
    candidates = [_hypothesis(value, index) for index, value in enumerate(hypotheses)]
    if not candidates:
        raise ValueError("hypotheses must not be empty")
    if top_n is not None:
        if isinstance(top_n, (bool, np.bool_)) or int(top_n) != top_n or int(top_n) <= 0:
            raise ValueError("top_n must be a positive integer or None")
        top_n = int(top_n)
    transforms = [np.eye(4)]
    transforms.extend(_symmetry_matrix(value, index) for index, value in enumerate(symmetries))
    candidates.sort(key=lambda item: (-item.score, -item.votes, item.rmse,
                                      tuple(item.t.tolist())))
    kept = []
    for candidate in candidates:
        duplicate = any(
            _symmetry_pose_distance(candidate, old, points, transforms) <= threshold
            for old in kept)
        if not duplicate:
            kept.append(candidate)
            if top_n is not None and len(kept) >= top_n:
                break
    return kept
