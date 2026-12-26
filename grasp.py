"""Grasp synthesis from geometry — ranked parallel-jaw grasps (numpy + scipy).

The *payoff* of the 3-D import side of the perception stack: once an object is a
point cloud (from :mod:`stereo`, :mod:`mesh` surface sampling, or a scan) with
surface normals (:func:`pointcloud.estimate_normals`), this proposes **where to
grasp it** — candidate two-finger parallel-jaw grasps, each scored and ranked, so
a manipulation project can pick one and close the gripper:

    import fullseye as fs
    V, F   = fs.read_mesh("part.stl")
    grasps = fs.grasps_from_mesh(V, F, n_surface=2000, mu=0.5, width_max=0.08)
    best   = grasps[0]                 # highest Ferrari-Canny quality
    T      = best.pose                 # 4x4 gripper frame to move the hand to

This closes the loop that :mod:`registration` opened (object *pose*) with object
*grasp*: pose says where the thing is, grasp says how to pick it up.

What this is, precisely (honest scope):

  * A **two-finger parallel-jaw** antipodal model. The gripper has two flat jaws
    that close along one line; a grasp is a pair of surface contacts whose
    connecting line lies inside both contacts' friction cones (the antipodal /
    force-closure condition, Nguyen 1988). Candidate pairs are sampled from the
    surface geometry (ten Pas et al. 2017).
  * The quality is the **approximate Ferrari-Canny epsilon** (Ferrari & Canny
    1992): the radius of the largest origin-centred ball inside the convex hull
    of the contact **wrench** set, built from a *linearised* friction cone
    (``n_cone`` edges per contact). It is approximate for two reasons documented
    on :func:`ferrari_canny_quality`: the cone is polygonised, and a two-finger
    point-contact grasp cannot resist a pure twist about the line through its
    contacts, so the wrench set is only 5-dimensional — the epsilon is measured
    within that controllable 5-D subspace, the standard hard-finger two-contact
    treatment, not a full 6-D value.

  * Normals from a point cloud are **sign-ambiguous** unless a viewpoint oriented
    them. The antipodal / force-closure test here therefore treats each normal as
    an undirected *line* (it uses ``|n . L|``), which is robust to that sign flip
    and correct for genuinely antipodal geometry. Pass oriented normals if you
    have them; they are not required.

  * There is **no gripper kinematics, no reachability, and no learned grasping**
    here — that (a GG-CNN / Dex-Net style learned branch) is deliberately
    deferred to an optional ``[onnx]`` extra. :func:`collision_free` is a coarse
    finger-sweep occupancy check, not a full collision model.

Nothing below claims a capability its test does not demonstrate.

Fail-closed on untrusted input, in the style of :mod:`mesh` / :mod:`pointcloud`:
shapes and finiteness are validated, ``mu`` must be > 0, ``n_samples`` is capped
(``MAX_SAMPLES``), an empty or degenerate cloud yields an **empty** grasp list
rather than a crash, and a candidate pair with (near) zero separation or normals
parallel to the closing line is skipped. Malformed input raises ``ValueError``.

References (public):
  * V-D. Nguyen, "Constructing Force-Closure Grasps", IJRR 1988.
  * C. Ferrari & J. Canny, "Planning Optimal Grasps", ICRA 1992.
  * A. ten Pas, M. Gualtieri, K. Saenko, R. Platt, "Grasp Pose Detection in
    Point Clouds", IJRR 2017 (geometric antipodal grasp sampling).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

__all__ = [
    "Grasp",
    "sample_antipodal_grasps",
    "grasps_from_mesh",
    "force_closure",
    "ferrari_canny_quality",
    "approach_vector_from_normals",
    "rank_grasps",
    "grasp_pose",
    "collision_free",
    "MAX_SAMPLES",
    "MAX_GRASPS",
    "CONE_EDGES_DEFAULT",
    "MIN_SEPARATION",
    "DEFAULT_N_SAMPLES",
]

#: Hard cap on ``n_samples`` (seed points) — an untrusted / accidental DoS guard.
MAX_SAMPLES = 200_000
#: Hard cap on the number of grasps returned (one best partner is kept per seed,
#: so this also bounds the seed loop's output).
MAX_GRASPS = 50_000
#: Default friction-cone linearisation resolution for the quality metric.
CONE_EDGES_DEFAULT = 8
#: Contact pairs closer than this (in cloud units) are degenerate and skipped —
#: their connecting line, and hence the closing axis, is undefined.
MIN_SEPARATION = 1e-9
#: Default number of seed contacts sampled when the caller gives none.
DEFAULT_N_SAMPLES = 500

_EPS = 1e-12


# --------------------------------------------------------------------------- #
# result type                                                                 #
# --------------------------------------------------------------------------- #
@dataclass
class Grasp:
    """One ranked parallel-jaw grasp proposal.

    Attributes
    ----------
    center : (3,) float64
        Midpoint of the two contacts — the grasp frame origin.
    axis : (3,) float64, unit
        The **closing direction**: the line joining the two contacts,
        ``unit(contacts[1] - contacts[0])``. The jaws travel along this line.
    approach : (3,) float64, unit
        Gripper **approach direction**, perpendicular to ``axis`` (see
        :func:`approach_vector_from_normals`).
    width : float
        Jaw opening = distance between the two contacts.
    quality : float
        Approximate Ferrari-Canny epsilon (>= 0; larger is better). 0 means the
        pair is not force-closure under the linearised model.
    contacts : (2, 3) float64
        The two surface contact points.
    pose : (4, 4) float64
        Rigid gripper frame ``[[R | center], [0 0 0 1]]`` with columns of ``R``
        = ``(approach, axis, approach x axis)``. See :func:`grasp_pose`.
    """

    center: np.ndarray
    axis: np.ndarray
    approach: np.ndarray
    width: float
    quality: float
    contacts: np.ndarray
    pose: np.ndarray = field(default=None)

    def __post_init__(self):
        if self.pose is None:
            self.pose = grasp_pose(self)


# --------------------------------------------------------------------------- #
# fail-closed guards                                                          #
# --------------------------------------------------------------------------- #
def _points(P, what: str = "points") -> np.ndarray:
    """Coerce to (N, 3) float64 and reject NaN/Inf (a poisoned coordinate would
    corrupt every grasp computation) — mirrors mesh._finite_points."""
    A = np.asarray(P, np.float64)
    if A.ndim != 2 or A.shape[1] != 3:
        raise ValueError("%s must be (N, 3), got shape %r" % (what, (A.shape,)))
    if A.size and not np.isfinite(A).all():
        raise ValueError("%s contain non-finite (NaN/Inf) values" % what)
    return A


def _check_mu(mu) -> float:
    mu = float(mu)
    if not np.isfinite(mu) or mu <= 0.0:
        raise ValueError("mu (friction coefficient) must be finite and > 0, got %r" % (mu,))
    return mu


def _unit(v):
    """Unit vector, or ``None`` if the input has (near) zero length."""
    v = np.asarray(v, np.float64)
    n = float(np.linalg.norm(v))
    if not np.isfinite(n) or n < _EPS:            # NaN row = normal undefined
        return None
    return v / n


def _perp(axis: np.ndarray) -> np.ndarray:
    """A deterministic unit vector perpendicular to *axis* (unit)."""
    e = np.zeros(3)
    e[int(np.argmin(np.abs(axis)))] = 1.0          # the world axis least aligned
    t = e - float(e @ axis) * axis
    u = _unit(t)
    return u if u is not None else np.array([1.0, 0.0, 0.0])


def _cos_cone(mu: float) -> float:
    """cos(atan(mu)) — the friction-cone half-angle cosine."""
    return 1.0 / np.sqrt(1.0 + mu * mu)


# --------------------------------------------------------------------------- #
# force closure (Nguyen 1988)                                                 #
# --------------------------------------------------------------------------- #
def force_closure(contacts, normals, mu) -> bool:
    """Two-finger antipodal force-closure test (Nguyen 1988).

    The pair is force-closure when the line joining the two contacts lies inside
    **both** friction cones: the angle between the contact-to-contact line and
    each contact normal is <= ``atan(mu)``. Equivalently ``|n_i . L| >= cos(atan
    mu)`` for both contacts, where ``L`` is the unit line direction.

    *contacts* is (2, 3) and *normals* is (2, 3). The test uses the **unsigned**
    normal direction (each normal as an undirected line), so it is correct
    whether the cloud's normals were oriented (via a viewpoint) or not — the
    genuine antipodal geometry is what matters, not the arbitrary eigenvector
    sign :func:`pointcloud.estimate_normals` assigns.

    Returns ``False`` (rather than raising) for anything that is simply not a
    two-finger grasp — a single contact, a wrong contact count, coincident
    contacts, or a zero-length normal. Raises ``ValueError`` only for genuinely
    malformed input: a non-(k, 3) array, non-finite values, or ``mu <= 0``.
    """
    C = _points(contacts, "contacts")
    N = _points(normals, "normals")
    mu = _check_mu(mu)
    if C.shape[0] != 2 or N.shape[0] != 2:
        return False                                # not a two-finger grasp
    L = _unit(C[1] - C[0])
    if L is None:                                   # coincident contacts
        return False
    n0, n1 = _unit(N[0]), _unit(N[1])
    if n0 is None or n1 is None:                    # a degenerate (zero) normal
        return False
    cos_fc = _cos_cone(mu)
    return bool(abs(float(n0 @ L)) >= cos_fc and abs(float(n1 @ L)) >= cos_fc)


# --------------------------------------------------------------------------- #
# Ferrari-Canny epsilon quality (Ferrari & Canny 1992)                        #
# --------------------------------------------------------------------------- #
def _cone_edges(n_inward: np.ndarray, mu: float, n_cone: int) -> np.ndarray:
    """``n_cone`` unit force vectors on the friction cone about *n_inward*.

    Each edge is ``normalize(n + mu*(cos t * u + sin t * v))`` for a tangent
    basis ``(u, v)`` of the contact normal — the polygonised (linearised)
    boundary of the cone the contact can push through.
    """
    u = _perp(n_inward)
    v = np.cross(n_inward, u)
    ang = np.linspace(0.0, 2.0 * np.pi, n_cone, endpoint=False)
    dirs = n_inward[None, :] + mu * (np.cos(ang)[:, None] * u[None, :]
                                     + np.sin(ang)[:, None] * v[None, :])
    nrm = np.linalg.norm(dirs, axis=1, keepdims=True)
    return dirs / np.maximum(nrm, _EPS)


def _inscribed_ball_radius(W: np.ndarray) -> float:
    """Radius of the largest origin-centred ball inside ``conv(W)``.

    *W* is (m, 6) wrench generators. Because a two-finger point-contact wrench
    set is rank-deficient in 6-D (it cannot produce a moment about the line
    through the contacts), the ball is measured within the affine subspace the
    wrenches actually span (via an SVD projection). Returns 0 when the origin is
    outside that hull, when the origin is off the spanned subspace (so no wrench
    combination reaches it), or when the set is too degenerate to hull.
    """
    from scipy.spatial import ConvexHull, QhullError

    if W.shape[0] < 2:
        return 0.0
    scale = float(np.max(np.abs(W)))
    if not np.isfinite(scale) or scale < _EPS:
        return 0.0
    mean = W.mean(axis=0)
    Wc = W - mean
    # SVD -> orthonormal basis of the spanned subspace + its dimension.
    U, s, Vt = np.linalg.svd(Wc, full_matrices=False)
    tol = s[0] * 1e-9 if s.size and s[0] > 0 else 0.0
    rank = int(np.count_nonzero(s > tol))
    if rank < 1:
        return 0.0
    basis = Vt[:rank]                               # (rank, 6), orthonormal rows
    # The origin, relative to the point mean, in subspace coordinates.
    rel = -mean
    origin_sub = rel @ basis.T                      # (rank,)
    residual = float(np.linalg.norm(rel - origin_sub @ basis))
    if residual > 1e-6 * scale:                     # origin is off the subspace
        return 0.0
    pts = Wc @ basis.T                              # (m, rank), full-dim in subspace
    if rank == 1:                                   # a segment: ball = nearer end
        lo, hi = float(pts.min()), float(pts.max())
        o = float(origin_sub[0])
        return float(min(o - lo, hi - o)) if lo <= o <= hi else 0.0
    try:
        hull = ConvexHull(pts)
    except (QhullError, ValueError):
        return 0.0
    A = hull.equations[:, :-1]                       # unit facet normals
    b = hull.equations[:, -1]                        # offsets: A.x + b <= 0 inside
    sd = A @ origin_sub + b                          # signed distance origin->facet
    if sd.size == 0 or float(sd.max()) > 0.0:        # origin outside the hull
        return 0.0
    return float(-sd.max())


def ferrari_canny_quality(contacts, normals, mu, n_cone: int = CONE_EDGES_DEFAULT) -> float:
    """Approximate Ferrari-Canny epsilon grasp quality (Ferrari & Canny 1992).

    Each contact's friction cone is linearised into *n_cone* unit force edges.
    Every edge force ``f`` at contact position ``r`` (relative to the grasp
    centroid) contributes a 6-D **wrench** ``[f, (r x f) / L]`` where ``L`` is the
    largest moment arm (so the force and torque parts are comparably scaled). The
    epsilon is the radius of the largest ball centred on the wrench-space origin
    that fits inside the convex hull of those wrenches: the magnitude of the
    smallest disturbance wrench the grasp can *just* resist. It is > 0 only when
    the origin is inside the hull (force closure) and grows as the grasp gets more
    balanced, so a well-centred antipodal grasp scores above a skewed one.

    Normals are oriented **inward** (toward the grasp centroid) before the cones
    are built, so the metric is independent of the cloud normals' arbitrary sign.

    Approximate, honestly, for two reasons:

      * the friction cone is polygonised into ``n_cone`` edges (a finer ``n_cone``
        tightens the estimate toward the true circular cone);
      * a two-finger point-contact grasp cannot resist a pure moment about the
        line through its two contacts, so the wrench set is only 5-dimensional in
        6-D wrench space. This returns the epsilon **within that controllable 5-D
        subspace** (the standard hard-finger two-contact treatment) — not a full
        6-D value, which would be 0 for *any* such grasp. Treat it as a relative
        score for ranking, not an absolute Newton-metre disturbance bound.

    Returns 0.0 for a non-force-closure pair, a single/zero contact, coincident
    contacts, or a degenerate wrench set. Raises ``ValueError`` on non-finite
    input or ``mu <= 0``.
    """
    C = _points(contacts, "contacts")
    N = _points(normals, "normals")
    mu = _check_mu(mu)
    n_cone = int(n_cone)
    if n_cone < 3:
        raise ValueError("n_cone must be >= 3 (a cone needs >= 3 edges), got %r" % (n_cone,))
    if C.shape[0] < 2 or N.shape[0] != C.shape[0]:
        return 0.0
    centroid = C.mean(axis=0)
    r = C - centroid
    l_char = float(np.max(np.linalg.norm(r, axis=1)))
    if l_char < MIN_SEPARATION:                     # contacts coincide
        return 0.0
    wrenches = []
    for i in range(C.shape[0]):
        n_in = _unit(N[i])
        if n_in is None:
            return 0.0
        # orient inward: point the normal toward the grasp centroid
        if float(n_in @ (centroid - C[i])) < 0.0:
            n_in = -n_in
        edges = _cone_edges(n_in, mu, n_cone)       # (n_cone, 3) unit forces
        torque = np.cross(r[i][None, :], edges) / l_char
        wrenches.append(np.concatenate([edges, torque], axis=1))
    W = np.concatenate(wrenches, axis=0)            # (k*n_cone, 6)
    return _inscribed_ball_radius(W)


# --------------------------------------------------------------------------- #
# grasp frame                                                                 #
# --------------------------------------------------------------------------- #
def approach_vector_from_normals(contacts, normals) -> np.ndarray:
    """A gripper approach direction perpendicular to the grasp axis (unit (3,)).

    The jaws close along the contact-to-contact ``axis``; the gripper *approaches*
    along a direction orthogonal to it. This takes the average **inward** contact
    normal (each oriented toward the grasp centroid) and projects out the ``axis``
    component. For a symmetric antipodal grasp the two inward normals are nearly
    anti-parallel and cancel, leaving the approach under-determined — a
    deterministic perpendicular to ``axis`` is returned in that case. The result
    is always a unit vector orthogonal to ``axis``.
    """
    C = _points(contacts, "contacts")
    N = _points(normals, "normals")
    if C.shape[0] != 2 or N.shape[0] != 2:
        raise ValueError("approach_vector_from_normals needs exactly 2 contacts and 2 normals")
    axis = _unit(C[1] - C[0])
    if axis is None:
        raise ValueError("contacts coincide — the grasp axis is undefined")
    center = 0.5 * (C[0] + C[1])
    nin = []
    for i in range(2):
        u = _unit(N[i])
        if u is None:
            continue
        if float(u @ (center - C[i])) < 0.0:
            u = -u
        nin.append(u)
    a = None
    if nin:
        avg = np.mean(nin, axis=0)
        a = _unit(avg - float(avg @ axis) * axis)   # project off the axis
    if a is None:                                   # normals cancelled / absent
        a = _perp(axis)
    return a


def grasp_pose(g: Grasp) -> np.ndarray:
    """Rigid 4x4 gripper frame for a grasp.

    Columns of the rotation are ``x = approach``, ``y = axis``,
    ``z = approach x axis`` (a right-handed orthonormal frame), and the
    translation is the grasp ``center``. Move the gripper so its tool frame
    equals this transform and the jaws straddle the two contacts.
    """
    axis = _unit(g.axis)
    approach = g.approach
    if axis is None:
        raise ValueError("grasp axis is degenerate")
    # re-orthogonalise approach against axis so the frame is exactly orthonormal
    ap = _unit(approach - float(approach @ axis) * axis)
    if ap is None:
        ap = _perp(axis)
    z = _unit(np.cross(ap, axis))
    if z is None:
        z = _perp(axis)
    R = np.column_stack([ap, axis, z])
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = np.asarray(g.center, np.float64)
    return T


def rank_grasps(grasps) -> list:
    """Return the grasps sorted by ``quality`` descending (best first)."""
    return sorted(grasps, key=lambda g: g.quality, reverse=True)


def _make_grasp(c0, c1, n0, n1, mu, n_cone) -> Grasp:
    """Assemble + score a Grasp from two contacts and their normals."""
    contacts = np.array([c0, c1], np.float64)
    normals = np.array([n0, n1], np.float64)
    axis = _unit(c1 - c0)
    center = 0.5 * (c0 + c1)
    width = float(np.linalg.norm(c1 - c0))
    approach = approach_vector_from_normals(contacts, normals)
    quality = ferrari_canny_quality(contacts, normals, mu, n_cone=n_cone)
    return Grasp(center=center, axis=axis, approach=approach,
                 width=width, quality=quality, contacts=contacts)


def _square_pair(ci, ni, j, P, Nrm, tree, cos_fc, wmax, support):
    """選んだ相手 ``j`` から、軸が両方の面に垂直になる接点の組を作る(作れなければ ``None``)。

    点群の中の 2 点を結ぶ線は、真向かいに点が無い分だけ面の法線から傾く。その軸で閉じると、広い面は
    接点より外へ張り出し、指が物の自分の面に当たる事になる。ここでは軸を 2 つの面の法線の平均に取り、
    相手の接点を、その軸と相手の接平面の交点に置き直す。``support`` 以内に点の無い所には接点を作らない。

    Square up a sampled pair: close along the mean of the two face normals and move the partner contact to
    where that line meets the partner's tangent plane, provided the cloud has a point within ``support``.
    """
    for _ in range(4):
        nj = _unit(Nrm[j])
        L = _unit(P[j] - ci)
        if nj is None or L is None:
            return None
        a = _unit((ni if ni @ L >= 0.0 else -ni) + (nj if nj @ L >= 0.0 else -nj))
        if a is None or abs(float(a @ nj)) < cos_fc or abs(float(a @ ni)) < cos_fc:
            return None
        t = float((P[j] - ci) @ nj) / float(a @ nj)
        if not MIN_SEPARATION < t <= wmax:
            return None
        c1 = ci + t * a
        dist, k = tree.query(c1)
        if dist > support:
            return None
        if int(k) == j:
            break
        j = int(k)
    return c1, nj


# --------------------------------------------------------------------------- #
# antipodal grasp sampling (ten Pas et al. 2017)                              #
# --------------------------------------------------------------------------- #
def sample_antipodal_grasps(points, normals=None, n_samples: int = DEFAULT_N_SAMPLES,
                            mu: float = 0.5, width_max=None, n_cone: int = CONE_EDGES_DEFAULT,
                            seed: int = 0) -> list:
    """Propose ranked two-finger antipodal grasps from a point cloud.

    Samples up to *n_samples* seed contacts; for each, searches the surface for a
    partner contact within *width_max* whose connecting line lies inside **both**
    friction cones (the antipodal condition, Nguyen 1988; geometric sampling after
    ten Pas et al. 2017), keeps the best-aligned partner, scores the pair with
    :func:`ferrari_canny_quality`, and returns the grasps sorted best-first.

    The partner contact is then moved to the point straight across: the closing axis is the mean of the two face
    normals and the contact is where it meets the partner's tangent plane, so it need not be a row of *points*
    (it always has one within 3 point spacings). A line through two sampled points is tilted against the faces,
    and the part's own face would be in the way of the fingers. Estimated normals are poor within a few point
    spacings of an edge; give the scan enough points, or pass normals.

    Parameters
    ----------
    points : (N, 3)
        The object surface cloud (metric units).
    normals : (N, 3), optional
        Per-point surface normals. Computed with
        :func:`pointcloud.estimate_normals` (unoriented — no viewpoint) when
        omitted; the antipodal test is sign-robust, so orientation is not
        required (pass oriented normals if you have them).
    n_samples : int
        Number of seed contacts to try (capped at ``MAX_SAMPLES``). If it is >=
        the cloud size every point is used once; otherwise a deterministic random
        subset is drawn.
    mu : float
        Coulomb friction coefficient (> 0). A larger ``mu`` widens the friction
        cones and admits more grasps.
    width_max : float, optional
        Maximum jaw opening. Pairs farther apart than this are rejected. Defaults
        to the cloud's bounding-box diagonal (effectively unlimited).
    n_cone : int
        Friction-cone linearisation for the quality metric (>= 3).
    seed : int
        Seed for the (deterministic) seed-contact sampling.

    Returns an empty list for an empty, single-point, or degenerate cloud — never
    raises on those. Raises ``ValueError`` for non-finite input, ``mu <= 0``,
    ``n_samples <= 0``, or a non-positive ``width_max``.
    """
    from scipy.spatial import cKDTree

    P = _points(points, "points")
    mu = _check_mu(mu)
    n_samples = int(n_samples)
    if n_samples <= 0:
        raise ValueError("n_samples must be > 0, got %r" % (n_samples,))
    n_samples = min(n_samples, MAX_SAMPLES)
    n_cone = int(n_cone)
    if n_cone < 3:
        raise ValueError("n_cone must be >= 3, got %r" % (n_cone,))
    if width_max is not None:                        # 引数の検査は退化の判定より前
        wmax_arg = float(width_max)
        if not np.isfinite(wmax_arg) or wmax_arg <= 0.0:
            raise ValueError("width_max must be finite and > 0, got %r" % (width_max,))
    N = P.shape[0]
    if N < 2:                                        # nothing to pair
        return []

    # 退化した雲(全点が一致・全点が一直線)は法線が定まらず挟めない -> 空。
    # 法線の推定より先に判定する(推定は全点が共線だと ValueError を上げる)。
    # Degenerate clouds (all coincident / all collinear) define no surface
    # normal and admit no antipodal grasp -> []. Checked before estimating
    # normals, which raises when no point has a non-collinear neighbourhood.
    bbox = P.max(axis=0) - P.min(axis=0)
    diag = float(np.linalg.norm(bbox))
    if diag < MIN_SEPARATION:                        # all points coincident
        return []
    if normals is None:
        sv = np.linalg.svd(P - P.mean(axis=0), compute_uv=False)
        if sv.size < 2 or sv[1] <= sv[0] * 1e-9:     # all points on one line
            return []
        import pointcloud
        Nrm = pointcloud.estimate_normals(P, k=16)
    else:
        Nrm = _points(normals, "normals")
        if Nrm.shape[0] != N:
            raise ValueError("normals has %d rows for %d points" % (Nrm.shape[0], N))
    wmax = diag if width_max is None else wmax_arg

    cos_fc = _cos_cone(mu)
    tree = cKDTree(P)
    # 真向かいの接点を置いてよい範囲 = 点の間隔の 3 倍(点の無い所に接点を作らない)
    support = 3.0 * float(np.median(tree.query(P, k=2)[0][:, 1]))
    rng = np.random.default_rng(seed)
    if n_samples >= N:
        seeds = np.arange(N)
    else:
        seeds = rng.choice(N, size=n_samples, replace=False)

    grasps = []
    seen = set()
    for i in seeds:
        ci, ni = P[i], Nrm[i]
        nu = _unit(ni)
        if nu is None:
            continue
        neigh = tree.query_ball_point(ci, r=wmax)    # candidate opposite jaw
        if not neigh:
            continue
        J = np.fromiter((j for j in neigh if j != i), dtype=np.int64)
        if J.size == 0:
            continue
        Lv = P[J] - ci
        d = np.linalg.norm(Lv, axis=1)
        ok = (d > MIN_SEPARATION) & (d <= wmax)
        if not ok.any():
            continue
        J, Lv, d = J[ok], Lv[ok], d[ok]
        Lh = Lv / d[:, None]
        ai = np.abs(Lh @ nu)                         # |n_i . L|  (seed cone)
        # partner normals, unit-normalised (robust to un-normalised input)
        NJ = Nrm[J]
        njn = np.linalg.norm(NJ, axis=1)
        good = njn > _EPS
        if not good.any():
            continue
        aj = np.zeros(J.shape[0])
        aj[good] = np.abs(np.einsum("ij,ij->i", Lh[good], NJ[good] / njn[good, None]))
        passing = good & (ai >= cos_fc) & (aj >= cos_fc)
        if not passing.any():
            continue
        # keep the most "square" antipodal partner (line closest to both normals)
        score = ai * aj
        score[~passing] = -1.0
        jbest = int(J[int(np.argmax(score))])
        key = (int(i), jbest) if i < jbest else (jbest, int(i))
        if key in seen:
            continue
        seen.add(key)
        square = _square_pair(ci, nu, jbest, P, Nrm, tree, cos_fc, wmax, support)
        cj, nj = (P[jbest], Nrm[jbest]) if square is None else square
        g = _make_grasp(ci, cj, Nrm[i], nj, mu, n_cone)
        grasps.append(g)
        if len(grasps) >= MAX_GRASPS:
            break

    return rank_grasps(grasps)


def grasps_from_mesh(V, F, n_surface: int = 2000, mu: float = 0.5, width_max=None,
                     n_cone: int = CONE_EDGES_DEFAULT, seed: int = 0) -> list:
    """Convenience: sample a mesh surface into a cloud, then propose grasps.

    Draws *n_surface* points over the mesh with :func:`mesh.sample_surface`,
    estimates their normals with :func:`pointcloud.estimate_normals`, and forwards
    to :func:`sample_antipodal_grasps`. Same return contract (ranked list, empty
    on a degenerate mesh via the underlying guards).
    """
    import mesh
    import pointcloud

    pts = mesh.sample_surface(V, F, int(n_surface), seed=seed)
    if pts.shape[0] < 2:
        return []
    nrm = pointcloud.estimate_normals(pts, k=16)
    return sample_antipodal_grasps(pts, normals=nrm, n_samples=pts.shape[0], mu=mu,
                                   width_max=width_max, n_cone=n_cone, seed=seed)


# --------------------------------------------------------------------------- #
# optional coarse collision check                                             #
# --------------------------------------------------------------------------- #
#: 点の雑音の何倍まで、接点からの張り出しを「接点の一部」とみなすか。接点の点も、張り出す側の点も揺れる。
NOISE_MARGIN = 5.0
_NOISE_SEEN: dict = {}


def _cloud_noise(P):
    """点群の雑音(面に垂直な向きの標準偏差)と点の間隔。言えない時は ``(None, 間隔か None)``。

    点を最大 400 個選び、近くの点に 2 次の面を当て、残りから標準偏差を出す。2 次なので曲がった面は雑音に
    数えない。角や薄い板の裏が混ざった所は残りが大きく出るので、小さい側の 1/4 の所の値を使う。点が込んで
    いて近くの点が雑音に埋もれる時は、面が見えるまで範囲を広げる。それでも面が見えなければ言わない。
    雑音は点ごとに独立とみなす(となりの画素と一緒に揺れる雑音は小さめに出る)。

    Noise of a cloud along its surface normal, from quadratic fits to the neighbours of up to 400 points.
    """
    import hashlib

    from scipy.spatial import cKDTree
    from scipy.stats import chi2

    if P.shape[0] < 50:
        return None, None
    key = (P.shape, hashlib.blake2b(np.ascontiguousarray(P), digest_size=16).digest())
    if key in _NOISE_SEEN:
        return _NOISE_SEEN[key]
    tree = cKDTree(P)
    pick = np.random.default_rng(0).choice(P.shape[0], size=min(400, P.shape[0]), replace=False)
    spacing = float(np.median(tree.query(P[pick], k=2)[0][:, 1]))
    out = (None, spacing)
    for k in (12, 24, 48, 96, 192, 384, 768, 1536):
        if k > P.shape[0] // 4:
            break
        dist, near = tree.query(P[pick], k=k)
        Q = P[near] - P[near].mean(axis=1, keepdims=True)
        _, _, Vt = np.linalg.svd(Q, full_matrices=False)
        x, y, z = np.moveaxis(np.einsum("nij,nkj->nki", Vt, Q), 2, 0)
        reach = dist[:, -1:]
        use = reach[:, 0] > 0.0
        if not use.any():
            break
        x, y, z, reach = x[use] / reach[use], y[use] / reach[use], z[use], reach[use]
        A = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=2)
        left = z - np.einsum("nij,nj->ni", A, np.einsum("nij,nj->ni", np.linalg.pinv(A), z))
        sd = float(np.sqrt(np.quantile((left ** 2).sum(axis=1), 0.25) / chi2.ppf(0.25, k - 6)))
        if sd <= 0.15 * float(np.median(reach)):
            out = (sd, spacing)
            break
    if len(_NOISE_SEEN) >= 8:
        _NOISE_SEEN.clear()
    _NOISE_SEEN[key] = out
    return out


def collision_free(grasp: Grasp, points, gripper_width=None, finger_len=None, *, finger_width=None,
                   finger_thickness: float = 0.0, tip_len=None, contact_tol=None, details: bool = False):
    """Coarse finger-sweep collision check (approximate).

    Models the two jaws as slabs that start ``gripper_width/2`` from the grasp centre on each side of the
    closing ``axis`` and close onto the contacts, and reports whether a point of the cloud is in their way:
    farther out than the grasp's own contacts (``|v| > width/2 + contact_tol``) but inside the jaw envelope
    (``|v| <= gripper_width/2 + finger_thickness``), within the reach of the finger along the approach axis.

    *points* may hold the grasped object, its neighbours and the table together. The object's own surface next
    to a contact always sticks out a little (noise, curvature, a normal that is slightly off); the jaw then
    simply touches there first. ``contact_tol`` is how far a point may stick out and still count as that
    contact. By default it is 2 % of ``grasp.width``, or 5 times the noise of the cloud when that is more. The
    noise is measured on the cloud itself (scatter about a smooth surface through neighbouring points), so a
    clean cloud keeps the 2 %. Nothing nearer to the contact than ``contact_tol`` can be told from noise: a wire
    that thin beside the part is missed. When the noise cannot be measured, or the tolerance would reach half the
    width of the part or two thirds of the room up to the open finger, the grasp is not free and ``reason`` says
    so.

    Parameters (lengths in the unit of the cloud)
    ----------
    gripper_width : float, optional
        Opening before closing. Default ``1.2 * grasp.width``; pass the opening of the real gripper.
    finger_len : float, optional
        Reach of the finger from the grasp centre back towards the hand (against ``approach``).
        Default ``grasp.width``.
    tip_len : float, optional
        How far the finger goes past the grasp centre along ``approach``. Default: the same as ``finger_len``
        (cautious: a table just below the part then counts as a hit).
    finger_width : float, optional
        Size of the finger along ``approach x axis``. Default: unlimited, so a point far to the side counts.
    finger_thickness : float
        Size of the open finger outwards. The default 0 does not see a neighbour that stands just outside the
        opening.
    details : bool
        ``False`` returns ``True``/``False``. ``True`` returns a dict: ``free``, ``reason`` (empty when free),
        ``n_hits``, ``hits`` (row numbers of the points), ``overhang`` (the largest distance of a hit beyond
        its contact), ``contact_tol`` (the tolerance used), ``noise`` (standard deviation of the cloud along its
        surface normal; ``None`` when it was not needed or could not be measured).

    This is an occupancy test in the grasp frame, **not** a full swept-volume collision model (no palm, no
    arm, no gripper CAD, and only points that were measured). Use it to prune obviously blocked grasps, not to
    certify reachability or safety.
    """
    P = _points(points, "points")
    width = float(grasp.width)

    def length(value, default, name, zero):
        x = default if value is None else float(value)
        if np.isnan(x) or x < 0.0 or (x == 0.0 and not zero):
            raise ValueError("%s must be %s 0, got %r" % (name, ">=" if zero else ">", value))
        return x

    gw = length(gripper_width, 1.2 * width, "gripper_width", False)
    fl = length(finger_len, width, "finger_len", False)
    tip = length(tip_len, fl, "tip_len", True)
    fw = length(finger_width, np.inf, "finger_width", False)
    ft = length(finger_thickness, 0.0, "finger_thickness", True)
    tol = length(contact_tol, 0.02 * width, "contact_tol", True)
    room = 0.5 * (gw - width)                        # 物と開いた指の間(片側)
    noise = None

    def answer(rows, why=""):
        if not details:
            return not (why or rows.size)
        out = float(v[rows].max() - 0.5 * width) if rows.size else 0.0
        if rows.size and not why:
            inside = int(np.count_nonzero(v[rows] <= 0.5 * gw))
            why = ("%d points are in the way of the fingers: %d between a contact and the open finger, %d where "
                   "the open finger itself stands; the farthest is %.4g beyond the contact (contact_tol %.4g)"
                   % (rows.size, inside, rows.size - inside, out, tol))
        return {"free": not why, "reason": why, "n_hits": int(rows.size), "hits": rows, "overhang": out,
                "contact_tol": tol, "noise": noise}

    T = grasp_pose(grasp)
    local = (P - T[:3, 3]) @ T[:3, :3]               # columns: u=approach, v=axis, w=z
    u, v, w = local[:, 0], np.abs(local[:, 1]), np.abs(local[:, 2])
    reach = (u >= -fl) & (u <= tip) & (w <= 0.5 * fw) & (v <= 0.5 * gw + ft)

    def in_the_way():
        return np.flatnonzero(reach & (v > 0.5 * width + tol + MIN_SEPARATION))

    if room < tol:                                   # 開いた指が物をまたげない(調べる隙間も無い)
        return answer(np.zeros(0, np.int64),
                      "the opening %.4g is too small for the width %.4g and contact_tol %.4g on both sides"
                      % (gw, width, tol))
    rows = in_the_way()
    if contact_tol is not None or rows.size == 0:
        return answer(rows)

    # 当たった点が、雑音で張り出した自分の面かもしれない: 点群の雑音を測って許しを決め直す
    noise, _ = _cloud_noise(P)
    if noise is None:
        if P.shape[0] < 50:                          # 点が少なくて雑音を言えない: 2 % のまま
            return answer(rows)
        return answer(rows, "%d points stick out beyond the contacts, and the noise of the cloud cannot be measured "
                            "(it is as large as the shape); pass contact_tol" % rows.size)
    if NOISE_MARGIN * noise > tol:
        tol = NOISE_MARGIN * noise
        # 許しの内側は調べられない。指までのすき間の 1/3 は残す(残りが僅かだと、隣の物を見逃す)
        if 1.5 * tol > room or tol >= 0.5 * width:
            return answer(rows, "the noise of the cloud, %.4g, is too large for this grasp: %.4g on each side is "
                                "needed to tell the part from an obstacle, and there is %.4g up to the open finger "
                                "and half the width is %.4g" % (noise, tol, room, 0.5 * width))
        rows = in_the_way()
    return answer(rows)
