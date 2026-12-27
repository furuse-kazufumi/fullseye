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

import warnings
from dataclasses import dataclass, field, replace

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
    where that line meets the partner's tangent plane, provided the cloud has a point within ``support`` of it
    (one length per point: the spacing of the cloud there).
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
        if dist > support[k]:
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

    Rows that repeat a point are used once. On a noisy cloud two points of one face can look like two faces a hair
    apart; a grasp narrower than 6 times the noise of the cloud gets the quality 0 and comes last.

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
        P = P[np.sort(np.unique(P, axis=0, return_index=True)[1])]
        N = P.shape[0]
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
    _, first = np.unique(P, axis=0, return_index=True)
    if first.size < N:                               # 同じ点は 1 つに(間隔が 0 に見えて、面に垂直に直せなくなる)。向きの違う法線があれば最初の 1 つ
        first.sort()
        P, Nrm, N = P[first], Nrm[first], first.size

    cos_fc = _cos_cone(mu)
    tree = cKDTree(P)
    # 真向かいの接点を置いてよい範囲 = 点の間隔の 3 倍(点の無い所に接点を作らない)
    # 込み方は場所で違うので、点ごとに 6 番目に近い点までの距離で量る(一様なら間隔の中央値の 3 倍に当たる)
    support = 1.1 * tree.query(P, k=min(7, N))[0][:, -1]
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

    # 雑音で浮いた同じ面の 2 点は、向かい合う面に見えて点数も高い。幅が雑音に近い候補は末尾へ
    noise = _cloud_noise(P)[0] if grasps else None
    if noise:
        grasps = [replace(g, quality=0.0) if g.width < NARROW * noise else g for g in grasps]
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
#: 幅が点の雑音のこの倍に届かない候補は、同じ面の 2 点と見分けられない。
NARROW = 6.0
#: 接点の横の点の散りが、雑音のこの倍までなら同じ 1 枚の面とみなす(点の数による揺れは別に足す)。
SAME_NOISE = 1.15
#: 接点から見た面の高さは、雑音のこの倍まで。接点も雑音のある 1 点なので 1 倍ほどはずれる(作った候補の 9 割が 1.2 倍まで)。
OFF_CENTRE = 1.2
#: 点群から測った雑音で広げてよい許しの幅(つかむ幅に対する割合)。これを超えると、雑音と、重なって見える薄い板とを
#: 点群だけでは分けられない(幅 40 mm・板厚とすき間 0.3〜1 mm・雑音 0.5 mm で見逃した)。
WIDEST_GUESS = 0.055
_NOISE_SEEN: dict = {}


def _one_sheet(Q, rng):
    """近くの点の組 ``Q`` (n, k, 3) ごとに、1 枚の面だけを選んで 2 次の面を当てる。

    薄い板の表と裏のように、近くに面が 2 枚以上あっても、その 1 枚のまわりのずれを返す。平面を 3 点から何度も
    作り、近い側の 1/8 の点に一番よく合う物から始めて、内側の点だけで詰め直す。
    返り値: 標準偏差 (n,)、内側の点の割合 (n,)、ずれの尖度 (n,)(1 山の雑音は 3、離れた 2 山は 1 に近い)。
    """
    from scipy.stats import norm

    n, k = Q.shape[:2]
    few = max(8, k // 8)                             # 面が 4〜5 枚あっても、1 枚の点だけで足りる数
    best, normal, level = np.full(n, np.inf), np.zeros((n, 3)), np.zeros(n)
    rows = np.arange(n)
    for _ in range(60):
        i = rng.integers(0, k, (n, 3))
        a, b, c = (Q[rows, i[:, j]] for j in range(3))
        v = np.cross(b - a, c - a)
        size = np.linalg.norm(v, axis=1)
        ok = size > 1e-3 * np.linalg.norm(b - a, axis=1) * np.linalg.norm(c - a, axis=1)
        v = v / np.where(ok, size, 1.0)[:, None]
        at = np.einsum("nj,nj->n", a, v)
        near = np.partition(np.abs(np.einsum("nkj,nj->nk", Q, v) - at[:, None]), few, axis=1)[:, few]
        better = ok & (near < best)
        best[better], normal[better], level[better] = near[better], v[better], at[better]
    keep = np.isfinite(best)
    Q, normal, level, sd = Q[keep], normal[keep], level[keep], best[keep] / norm.ppf(0.5 + 0.5 * few / k)
    z = np.einsum("nkj,nj->nk", Q, normal) - level[:, None]
    u = np.cross(normal, np.eye(3)[np.argmin(np.abs(normal), axis=1)])
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    x, y = np.einsum("nkj,nj->nk", Q, u), np.einsum("nkj,nj->nk", Q, np.cross(normal, u))
    reach = np.maximum(np.abs(x).max(axis=1), np.abs(y).max(axis=1))[:, None]
    x, y = x / reach, y / reach
    A = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=2)
    left = z
    for _ in range(8):
        use = np.abs(left) <= 3.0 * np.maximum(sd, 1e-9 * reach[:, 0])[:, None]
        B = A * use[..., None]
        c = np.linalg.solve(np.einsum("nki,nkj->nij", B, A) + 1e-12 * np.eye(6), np.einsum("nki,nk->ni", B, z)[..., None])
        left = z - np.einsum("nki,ni->nk", A, c[..., 0])
        count = use.sum(axis=1)
        sd = np.sqrt((left ** 2 * use).sum(axis=1) / np.maximum(count - 6, 1)) / 0.9866          # 3σ で切った分
        sd = np.where(count >= 10, sd, np.inf)
    m2 = (left ** 2 * use).sum(axis=1) / np.maximum(count, 1)
    peak = (left ** 4 * use).sum(axis=1) / np.maximum(count, 1) / np.maximum(m2 ** 2, 1e-300)
    good = np.isfinite(sd)
    return sd[good], (count / k)[good], peak[good]


def _cloud_noise(P):
    """点群の雑音(面に垂直な向きの標準偏差)と、言えない理由。``(雑音か None, 理由)``。

    点を最大 400 個選び、近くの点に 2 次の面を当て、残りから標準偏差を出す。2 次なので曲がった面は雑音に
    数えない。角が混ざった所は残りが大きく出るので、小さい側の 1/4 と 1/20 の所の値の小さい方を使う。点が込んで
    いて近くの点が雑音に埋もれる時は、面が見えるまで範囲を広げる。それでも面が見えなければ言わない。

    薄い板の表と裏のように近くに面が 2 枚以上あると、板の厚みが雑音に見える。1 枚だけに当てた値がずっと小さければ
    そちらを使い、分けられないほど近ければ(ずれの分布が 2 山)、言わない。

    雑音は点ごとに独立とみなす(となりの画素と一緒に揺れる雑音は小さめに出る)。

    Noise of a cloud along its surface normal, from quadratic fits to the neighbours of up to 400 points.
    """
    import hashlib

    from scipy.spatial import cKDTree
    from scipy.stats import chi2

    if P.shape[0] < 50:
        return None, "the cloud has fewer than 50 points"
    key = (P.shape, hashlib.blake2b(np.ascontiguousarray(P), digest_size=16).digest())
    if key in _NOISE_SEEN:
        return _NOISE_SEEN[key]
    tree = cKDTree(P)
    rng = np.random.default_rng(0)
    # 点の濃い所に偏らないよう、面積に合わせて選ぶ(薄い板が濃く写っていると、その板の厚みを雑音と読む)
    apart = tree.query(P, k=min(9, P.shape[0]))[0][:, -1]
    size = min(400, P.shape[0], int(np.count_nonzero(apart)))
    if size < 20:
        return None, "nearly all its points coincide"
    pick = rng.choice(P.shape[0], size=size, replace=False, p=apart ** 2 / (apart ** 2).sum())
    sd = None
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
        # 小さい側の 1/20 の値も見る: 点の多い薄い板がそばにあると、1/4 の所までその板の厚みで大きくなる
        value = min(float(np.sqrt(np.quantile((left ** 2).sum(axis=1), q) / chi2.ppf(q, k - 6))) for q in (0.25, 0.05))
        if value <= 0.15 * float(np.median(reach)):
            sd = value
            break
    out = (sd, "" if sd is not None else "it is as large as the shape")
    if sd is not None and sd > 1e-6 * float(np.median(reach)):
        k = min(max(k, 48), P.shape[0] // 2)
        near = tree.query(P[pick], k=k)[1]
        one, share, peak = _one_sheet(P[near] - P[near].mean(axis=1, keepdims=True), rng)
        single = 1.1 * float(np.quantile(one, 0.25)) if one.size else np.inf      # 1/4 の所は 1 割ほど小さく出る
        if single < 0.5 * sd:                                  # 面が 2 枚以上: 1 枚のまわりのずれを使う
            out = (single, "")
        elif one.size and np.median(share) > 0.8 and np.median(peak) < 2.42:
            out = (None, "it has surfaces so close together that noise and thickness cannot be told apart")
    if len(_NOISE_SEEN) >= 8:
        _NOISE_SEEN.clear()
    _NOISE_SEEN[key] = out
    return out


def _face_scatter(u, w, over, limit, inner):
    """接点の面に当てた面 ``(標準偏差, 点の数, 面からのずれ, 接点の所の高さ, その標準誤差)``。点が 12 個無ければ ``None``。

    ``over``: 接点からの張り出し(外が正)。外へ ``limit``、内へ ``inner`` までの点に 2 次の面を当てる。面の端の先に
    ある横の面や、曲がって逃げる所は内側へ遠く離れるので、内側だけは 3 倍の標準偏差で外す。外側は外さない(隣の面かも
    しれない)。
    """
    use = (over <= limit) & (over >= -inner)
    if np.count_nonzero(use) < 12:
        return None
    size = max(float(np.ptp(u[use])), float(np.ptp(w[use])), 1e-300)
    x, y = u / size, w / size
    A = np.column_stack([np.ones_like(x), x, y, x * x, x * y, y * y])
    out = None
    for _ in range(6):
        n = int(np.count_nonzero(use))
        if n < 12:
            break
        c = np.linalg.lstsq(A[use], over[use], rcond=None)[0]
        left = over - A @ c
        sd = float(np.sqrt((left[use] ** 2).sum() / (n - A.shape[1])))
        spread = float(np.sqrt(max(np.linalg.pinv(A[use].T @ A[use])[0, 0], 0.0)))
        out = sd, n, left[use], float(c[0]), sd * spread
        use = (over <= limit) & (over >= -inner) & (left > -3.0 * sd)
    return out


def _second_surface(over, tol, noise):
    """接点の面より外、許しの内側に、別の面があるか: その面までの距離(無ければ ``None``)。

    ``over``: 接点からの張り出し(外が正)。1 枚の面の点は、雑音の幅で切れ目なく並ぶ。
    """
    o = np.sort(over[(over > -tol) & (over <= tol)])
    if o.size < 8:
        return None
    empty = np.diff(o)
    wide = np.flatnonzero((empty > max(0.3 * tol, 4.0 * noise)) & (o[1:] > 0.0))
    for i in wide:
        if o.size - (i + 1) >= 3 and i + 1 >= 3:
            return float(o[i + 1])
    # もっと近い面: 点の並びの平均の間隔の 10 倍の空きは、1 枚の面ではまず起きない(100 点で 0.5 %)
    near = np.flatnonzero((empty > max(10.0 * (o[-1] - o[0]) / o.size, 4.0 * noise, 1e-6 * tol)) & (o[1:] > 0.0))
    for i in near:
        if o.size - (i + 1) >= 8 and i + 1 >= 8:
            return float(o[i + 1])
    return None


# view の点群のうち、深さの画像の面に載る(深さの 2 % 以内)割合の下限。LM-O の実物 80 場面で、正しい時は全部 1.00。
# 姿勢を逆にすると 160 回中 7 回だけ 0.5 を超え(最大 0.76)、半分の大きさの画像用の K では最大 0.37。
# 正しくても、ほかの向きの点群を合わせると下がる: 2 枚で中央 0.6〜0.8、6 枚で 0.4〜0.55。
MIN_VIEW_MATCH = 0.5


def _camera_view(view, op):
    """``view`` を ``見る関数(点 (n,3)) -> (その点までの深さ, 同じ向きに見えた面の深さ, 許し)`` にする。面が無ければ深さは NaN。

    ``view`` は、カメラの位置 (3,)(見えた面は点群そのものから作る)か、辞書 ``{"depth", "K", "pose"}``。
    """
    if not isinstance(view, dict):
        eye = np.asarray(view, dtype=np.float64)
        if eye.shape != (3,) or not np.all(np.isfinite(eye)):
            raise ValueError("%s: view must be the position (x, y, z) of the camera in the frame of the cloud, or a dict with "
                             "depth and K" % op)

        def make(P):
            from scipy.spatial import cKDTree

            ray = P - eye
            far = np.linalg.norm(ray, axis=1)
            ray, far = ray[far > 0] / far[far > 0][:, None], far[far > 0]
            if far.size < 8:
                raise ValueError("%s: the cloud has too few points to tell what the camera at view saw" % op)
            tree = cKDTree(ray)
            some = ray[np.linspace(0, far.size - 1, min(far.size, 2000)).astype(int)]
            # 6 番目に近い点までの角の 1.5 倍に点が無ければ、そこは測れていない
            step = 1.5 * float(np.median(tree.query(some, k=min(7, far.size))[0][:, -1]))

            def look(X):
                d = X - eye
                r = np.linalg.norm(d, axis=1)
                gap, near = tree.query(d / np.maximum(r, 1e-300)[:, None], k=min(4, far.size), distance_upper_bound=step)
                seen = np.where(np.isfinite(gap), np.append(far, np.inf)[near], np.inf).min(axis=1)
                return r, np.where(np.isfinite(seen), seen, np.nan)
            return look
        return make

    extra = set(view) - {"depth", "K", "pose", "min_match"}
    if extra or "depth" not in view or "K" not in view:
        raise ValueError("%s: a view dict has depth, K and optionally pose and min_match%s" % (op, "; not %s" % sorted(extra) if extra else ""))
    Z, K = np.asarray(view["depth"], dtype=np.float64), np.asarray(view["K"], dtype=np.float64)
    pose = np.eye(4) if view.get("pose") is None else np.asarray(view["pose"], dtype=np.float64)
    least = float(view.get("min_match", MIN_VIEW_MATCH))
    if not 0.0 <= least <= 1.0:
        raise ValueError("%s: view['min_match'] must be a share from 0 to 1, got %r" % (op, view["min_match"]))
    if Z.ndim != 2 or K.shape != (3, 3) or not np.all(np.isfinite(K)):
        raise ValueError("%s: view needs a 2-D depth image and a 3x3 K" % op)
    if (pose.shape != (4, 4) or not np.all(np.isfinite(pose)) or not np.allclose(pose[3], [0, 0, 0, 1])
            or not np.allclose(pose[:3, :3] @ pose[:3, :3].T, np.eye(3), atol=1e-6) or np.linalg.det(pose[:3, :3]) < 0):
        raise ValueError("%s: view['pose'] must be the 4x4 pose of the camera in the frame of the cloud" % op)

    def make(P):
        def look(X):
            C = (X - pose[:3, 3]) @ pose[:3, :3]
            seen = np.full(len(X), np.nan)
            ahead = C[:, 2] > 0
            h = C[ahead] @ K.T
            col, row = np.floor(h[:, 0] / h[:, 2] + 0.5), np.floor(h[:, 1] / h[:, 2] + 0.5)
            ok = (col >= 0) & (col < Z.shape[1]) & (row >= 0) & (row < Z.shape[0])
            z = Z[row[ok].astype(int), col[ok].astype(int)]
            seen[np.flatnonzero(ahead)[ok]] = np.where(np.isfinite(z) & (z > 0), z, np.nan)
            return C[:, 2], seen

        # 単位・姿勢の向き・K の大きさの取り違えを、点群のうち画像の面に載る割合で見つける
        some = P[np.linspace(0, len(P) - 1, min(len(P), 2000)).astype(int)]
        z, seen = look(some)
        look.match = float(np.mean(np.abs(z - seen) <= 0.02 * np.abs(z)))
        if look.match < least or look.match == 0.0:
            raise ValueError("%s: only %.0f %% of the cloud lies on the surface in view['depth'] (at least %.0f %% is needed). "
                             "Check: view['pose'] is the pose of the camera in the frame of the cloud, not its inverse; K "
                             "belongs to an image of this size; the units are the same; the image is free of lens distortion. For a cloud merged from several views "
                             "a lower share is normal: then pass view['min_match']"
                             % (op, 100 * look.match, 100 * least))
        return look
    return make


def _path_seen(look, T, width, gw, ft, fl, tip, fw, start):
    """2 本の指の通り道を格子に分け、カメラから見て「空・物がある・見えない」の割合を返す。``[指 +axis, 指 -axis]``"""
    out_to = 0.5 * gw + ft
    half = 0.5 * min(fw, 2.0 * width)
    size = np.array([fl + tip, out_to - 0.5 * width - start, 2.0 * half])
    n = np.clip(np.ceil(size / (size.max() / 16.0)), 4, 16).astype(int)       # ほぼ立方体のます
    u = -fl + (np.arange(n[0]) + 0.5) * (fl + tip) / n[0]
    v = 0.5 * width + start + (np.arange(n[1]) + 0.5) * (out_to - 0.5 * width - start) / n[1]
    w = -half + (np.arange(n[2]) + 0.5) * 2 * half / n[2]
    slack = 0.5 * float((size / n).max())            # ますの中に面があれば「物がある」
    A = np.stack(np.meshgrid(u, v, w, indexing="ij"), axis=-1).reshape(-1, 3)
    fingers = []
    for side in (1.0, -1.0):
        depth, seen = look(T[:3, 3] + (A * [1.0, side, 1.0]) @ T[:3, :3].T)
        free = seen > depth + slack
        there = np.abs(seen - depth) <= slack
        fingers.append({"seen_empty": float(free.mean()), "occupied": float(there.mean()),
                        "unseen": float(1.0 - (free | there).mean())})
    return fingers


def collision_free(grasp: Grasp, points, gripper_width=None, finger_len=None, *, finger_width=None,
                   finger_thickness: float = 0.0, tip_len=None, contact_tol=None, noise=None,
                   nothing_there=None, view=None, max_unseen=None, details: bool = False):
    """Coarse finger-sweep collision check (approximate).

    Models the two jaws as slabs that start ``gripper_width/2`` from the grasp centre on each side of the
    closing ``axis`` and close onto the contacts, and reports whether a point of the cloud is in their way:
    farther out than the grasp's own contacts (``|v| > width/2 + contact_tol``) but inside the jaw envelope
    (``|v| <= gripper_width/2 + finger_thickness``), within the reach of the finger along the approach axis.

    ``True`` means only that the fingers hit none of the points **that were measured**. A place the camera could not
    see (behind the part, in a shadow, a hole in the depth) holds no points and is not checked. On real depth images,
    one view each, this many of the grasps that hit something were answered ``True``: 66 of 1393 (4.7 %) in the ITODD
    dataset, all of them with a part of the finger path out of sight, and 148 of 1327 (11 %) in LM-O (a Kinect over a
    cluttered table), 2 of them with the whole path seen empty.

    *points* may hold the grasped object, its neighbours and the table together. The object's own surface next
    to a contact always sticks out a little (noise, curvature, a normal that is slightly off); the jaw then
    simply touches there first. By default that is allowed only as far as the noise of the cloud explains it: 5
    times its standard deviation, measured on the cloud (scatter about a smooth surface through neighbouring
    points) unless you pass ``noise``. Points farther out, up to 2 % of ``grasp.width``, count as the part only when
    they lie on one smooth surface with the contact. With ``contact_tol`` you decide yourself: nothing inside it is a
    hit, and ``details`` says in ``note`` what it holds.

    The answer is ``None`` with a ``reason`` when the points beside a contact could belong to another surface: they
    scatter more than the noise, their middle lies farther out than the contact, there are too few of them, the noise
    cannot be measured, or 5 times the noise is more than 5.5 % of ``grasp.width``. A step such as a name plate gives
    ``None`` too.

    What it cannot notice: a thin neighbour whose middle (gap + half its thickness) is nearer to the contact than
    2.2 times ``details["noise"]`` can look the same as the noisy part; ``details["blind_within"]`` is that length. In 4608
    trials (part 40 to 300 mm wide, sheet 0.5 to 3 mm, gap 0.3 to 2 mm) 50 were answered ``True``, all of them inside
    it: 0 of 2304 with a noise of 0.1 mm or less, 2 of 768 with 0.2 mm, 8 with 0.3 mm and 40 with 0.6 mm, and never a sheet
    of 2 mm or more. A part that is itself a sheet not much thicker than the noise makes the measured noise, and so this
    length, larger. 
    A rod or wire of 1 mm or less can be missed farther out too, even with many points on it (up to 54 in the
    trials): with its middle 2.25 to 5 times the noise away, 55 of 312 rods of 0.5 mm and 2 of 192 of 1 mm were
    missed, none of 120 of 2 or 3 mm. Do not rely on this check for thin wires.

    Pass ``noise`` for thin parts and noisy clouds. Without it the answer is nearly always ``None`` once the noise is more
    than about 1.1 % of the grasp width (0.033 mm on a plate of 3 mm). With the true noise passed, the same 4608 trials
    gave 25 wrong ``True``: none with a noise of 0.3 mm or less, 25 of 768 with 0.6 mm.

    When no point of the cloud lies in the space of the hand, nothing was checked, and the answer is ``None``
    (unknown), not ``True``: a wrong unit or frame looks the same as a cloud without the part. Pass
    ``nothing_there=True`` when you took the part out of the cloud yourself. A cloud
    coarser than the finger lets a finger through between its points: compare ``n_points`` with what you expect.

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
    noise : float, optional
        Standard deviation of the points along the surface normal. Default: measured on the cloud.
    nothing_there : bool, optional
        The answer when no point lies in the space of the hand. Default ``None``.
    view : (3,) or dict, optional
        Where the cloud was seen from, to say how much of the finger path the camera saw. Either the position of the
        camera in the frame of the cloud (what it saw is then rebuilt from the cloud, so pass the whole view and not a
        cut-out), or ``{"depth": (H, W) image of Z, "K": 3x3, "pose": 4x4 pose of the camera in the frame of the cloud}``
        (without ``pose`` the cloud is in the frame of the camera; 0 and NaN in the depth are holes). Prefer the depth
        image: the position alone calls more places seen (by 0.1 of the path at the median on ITODD).
        The position is not the ``t`` of an extrinsic matrix that maps the cloud into the camera; that is ``-R.T @ t``.
        A wrong position is not noticed. The depth image must be free of lens distortion: only ``K`` is used, and a
        distorted image is not always refused (17 of 60 with ``k1`` = -0.3).
        A wrong ``pose``, ``K`` or unit is found by the share of the cloud that lies on the surface in the image, within 2 %
        of the depth. It was 1.00 in all of 80 LM-O scenes, and below 0.5 the view is refused. An inverted ``pose`` stayed
        above 0.5 in 7 of 160 trials, a missing one in 9 of 80 when it was close to the identity; ``details["view_match"]``
        and a note or warning below 0.9 tell. A cloud merged from several views has a lower share when all is right (0.41
        to 0.78 at the median for 2 to 6 views): set ``"min_match"`` in the dict to accept it.
    max_unseen : float, optional
        With ``view``: answer ``None`` instead of ``True`` when more than this share (0 to 1) of the path of either finger was
        not seen. Default: the answer does not depend on ``view``; read ``details["path"]``. There is no good value for a
        single view, because the far side of a part is nearly always hidden. Real ITODD depth, 1780 grasps:

        ==========================  ====  ====  ====  ====  ====  ====
        max_unseen                  none  0.9   0.5   0.3   0.2   0.1
        ==========================  ====  ====  ====  ====  ====  ====
        wrong ``True`` (of 1393)    66    44    23    13    10    4
        right ``True`` (of 387)     233   196   140   94    55    24
        ==========================  ====  ====  ====  ====  ====  ====

        LM-O, 1637 grasps, the same columns: wrong ``True`` (of 1327) 148, 27, 11, 7, 4, 3; right ``True`` (of 310) 100, 28,
        15, 15, 14, 12.
    details : bool
        ``False`` returns ``True``/``False``/``None``. ``True`` returns a dict: ``free`` (no measured point is in the
        way), ``reason`` (empty when
        free), ``n_points`` (points of the cloud in the space of the hand, the part between the fingers
        included), ``n_hits``, ``hits`` (row numbers of the points), ``overhang`` (the largest distance of a hit beyond
        its contact), ``contact_tol`` (the tolerance used: yours, or 5 times the noise), ``n_within`` (points farther out
        than a contact that were not counted as hits), ``note``, ``blind_within`` (see above; ``None`` when unknown), ``noise`` (standard deviation of the cloud along its
        surface normal; ``None`` when it was not needed or could not be measured), ``path`` (the shares ``seen_empty``,
        ``occupied`` and ``unseen`` of the space the finger sweeps, within ``grasp.width`` of the centre when
        ``finger_width`` is not given, for the finger with more of it unseen; ``None`` without
        ``view``), ``path_fingers`` (the same for the finger on the ``+axis`` and the ``-axis`` side), ``view_match`` (the share of the
        cloud on the surface in ``view["depth"]``; ``None`` without a depth image) and ``view_note``.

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
    if nothing_there not in (None, True, False):
        raise ValueError("nothing_there must be True, False or None, got %r" % (nothing_there,))
    given = None if noise is None else length(noise, 0.0, "noise", True)
    look = None if view is None else _camera_view(view, "collision_free")
    if max_unseen is not None:
        if view is None:
            raise ValueError("max_unseen needs view: without it nobody knows what the camera could not see")
        if not 0.0 <= float(max_unseen) <= 1.0:
            raise ValueError("max_unseen must be a share from 0 to 1, got %r" % (max_unseen,))
    noise = given
    most = tol                                       # 自分の面かどうかを調べる範囲

    def answer(rows, why="", unsure=False):
        free = None if unsure else not (why or rows.size)
        if free and not n_points:
            free, why = nothing_there, ("" if nothing_there else
                                        "0 points are in the way, but no point of the cloud lies in the space of the hand at "
                                        "all: the cloud may be in another unit or frame, or the part was taken out of it (then "
                                        "pass nothing_there=True)")
        elif free and small:
            free, why = None, ("the whole cloud is %.3g long and the grasp is %.3g wide, so nothing was checked; compare "
                               "their units" % (small, width))
        path = None
        match = None
        if look is not None and (details or (free and max_unseen is not None)) and P.shape[0]:
            seen_from = look(P)
            match = getattr(seen_from, "match", None)
            if match is not None and match < 0.9 and not details and "min_match" not in view:
                warnings.warn("collision_free: only %.0f %% of the cloud lies on the surface in view['depth']; from one view it is "
                              "100 %%, so view['pose'] or K may be wrong (pass view['min_match'] for a cloud merged from several "
                              "views)" % (100 * match), stacklevel=3)
            fingers = _path_seen(seen_from, T, width, gw, ft, fl, tip, fw, min(max(tol, 0.02 * width), 0.5 * room))
            path = max(fingers, key=lambda f: f["unseen"])
            if free and max_unseen is not None and path["unseen"] > float(max_unseen):
                free, why = None, ("no measured point is in the way, but the camera did not see %.0f %% of the path of a finger "
                                   "(max_unseen %.0f %%)" % (100 * path["unseen"], 100 * float(max_unseen)))
        if not details:
            return free
        out = float(v[rows].max() - 0.5 * width) if rows.size else 0.0
        if rows.size and not why:
            inside = int(np.count_nonzero(v[rows] <= 0.5 * gw))
            why = ("%d points are in the way of the fingers: %d between a contact and the open finger, %d where "
                   "the open finger itself stands; the farthest is %.4g beyond the contact (contact_tol %.4g)"
                   % (rows.size, inside, rows.size - inside, out, tol))
        within = np.zeros(0) if free is None and not n_points else v[reach] - 0.5 * width
        within = within[(within > 1e-6 * width) & (within <= tol if contact_tol is not None else within <= most)]
        note = ""
        if contact_tol is not None and within.size:
            apart = _second_surface(v[reach] - 0.5 * width, tol, given or 0.0)
            note = ("%d points lie beyond a contact but inside the contact_tol you gave, up to %.4g out" % (within.size, within.max())
                    + ("" if apart is None else "; they look like another surface %.4g away" % apart))
        return {"n_within": int(within.size), "note": note, "blind_within": None if noise is None else 2.2 * noise,
                "free": free, "reason": why, "n_points": n_points, "n_hits": int(rows.size), "hits": rows, "overhang": out,
                "contact_tol": tol, "noise": noise, "path": path, "path_fingers": None if path is None else fingers,
                "view_match": match,
                "view_note": ("places the camera could not see are not checked, and without view nobody knows how much of the "
                              "finger path that is" if path is None else
                              "the camera did not see %.0f %% of the path of a finger; what stands there is unknown"
                              % (100 * path["unseen"])
                              + ("" if match is None or match >= 0.9 else
                                 "; only %.0f %% of the cloud lies on the surface in view['depth']: unless the cloud was merged from "
                                 "several views, view['pose'] or K is wrong" % (100 * match)))}

    T = grasp_pose(grasp)
    local = (P - T[:3, 3]) @ T[:3, :3]               # columns: u=approach, v=axis, w=z
    u, v, w = local[:, 0], np.abs(local[:, 1]), local[:, 2]
    reach = (u >= -fl) & (u <= tip) & (np.abs(w) <= 0.5 * fw) & (v <= 0.5 * gw + ft)

    n_points = int(np.count_nonzero(reach))
    size = float(np.ptp(P, axis=0).max()) if P.shape[0] > 1 else np.inf
    small = size if size < 0.05 * width else 0.0

    def in_the_way(limit):
        return np.flatnonzero(reach & (v > 0.5 * width + limit + MIN_SEPARATION))

    if room < tol:                                   # 開いた指が物をまたげない(調べる隙間も無い)
        return answer(np.zeros(0, np.int64),
                      "the opening %.4g is too small for the width %.4g and contact_tol %.4g on both sides"
                      % (gw, width, tol))
    none = np.zeros(0, np.int64)
    if contact_tol is not None:                      # 自分で決めた許しは、そのまま使う
        return answer(in_the_way(tol))
    over = v[reach] - 0.5 * width
    if not np.any(over > 1e-6 * width):              # 接点より外に、点が 1 つも無い
        return answer(none)

    rows = in_the_way(tol)
    if given is None:
        noise, unsaid = _cloud_noise(P)
        if noise is None:
            if P.shape[0] < 50:                      # 点が少なくて雑音を言えない: 2 % のまま
                return answer(rows)
            return answer(rows, "points stick out beyond the contacts, and the noise of the cloud cannot be measured (%s); "
                                "pass noise or contact_tol" % unsaid, True)
    own = NOISE_MARGIN * noise                       # 雑音だけで張り出せる長さ
    most = max(tol, own)
    rows = in_the_way(most)
    if rows.size:
        tol = most
        return answer(rows)                          # 雑音でも面の傾きでも届かない所に点がある
    # 許しの内側は調べられない。指までのすき間の 1/3 は残す(残りが僅かだと、隣の物を見逃す)
    if own > tol and (1.5 * own > room or own >= 0.5 * width):
        rows = in_the_way(tol)
        return answer(rows, "the noise of the cloud, %.4g, is too large for this grasp: %.4g on each side is "
                            "needed to tell the part from an obstacle, and there is %.4g up to the open finger "
                            "and half the width is %.4g" % (noise, own, room, 0.5 * width), True)
    if given is None and own > WIDEST_GUESS * width:
        rows = in_the_way(tol)
        return answer(rows, "%d points stick out by no more than the noise of the cloud, %.4g, would explain, but surfaces "
                            "that close together look the same as noise; pass noise (what the sensor is known to give) or "
                            "contact_tol" % (rows.size, noise), True)

    # 許しは雑音の分だけ。それより外(幅の 2 % まで)の点は、接点の面の続きだと示せた時だけ自分の面とみなす
    apart = _second_surface(over, most, noise)
    tol = own
    beyond = in_the_way(tol)
    if apart is not None:                            # 銘板のような段かもしれないほど近ければ「分からない」
        return answer(beyond, "another surface stands only %.4g beyond a contact; it may be a neighbour or a step of the "
                              "part" % apart, apart <= max(0.3 * most, own))
    noisy = noise > 2e-5 * width                     # これより小さい値は、曲がった面の当てはめの残りかもしれない
    inner = max(own, 0.1 * most)                     # 上の面や横の面の、縁に近い点を入れない
    for side in (local[:, 1] > 0, local[:, 1] <= 0):
        s = reach & side
        out = v[s] - 0.5 * width
        deep = inner                                 # 点の疎な曲面では、面が決まるまで内側へ広げる
        while deep < 0.1 * width and np.count_nonzero((out <= most) & (out >= -deep)) < 12:
            deep *= 2.0
        if not np.any(out > 3.0 * noise + 1e-6 * width):
            face = _face_scatter(u[s], w[s], out, most, deep)
        else:
            face = _face_scatter(u[s], w[s], out, most, deep)
            if face is None:
                return answer(beyond, "points stick out beyond a contact by up to %.4g, and there are too few points beside "
                                      "it to tell the part from another surface; pass contact_tol" % out.max(), True)
        if face is None:
            continue
        sd, n, left, height, unsure = face
        if (sd > max(noise * (SAME_NOISE + 1.5 / np.sqrt(2.0 * (n - 6))), 0.0 if noisy else 5e-4 * width)
                or noisy and np.count_nonzero(left > 3.0 * noise) > 3 + 0.01 * n):
            return answer(beyond, "the points beside a contact scatter by %.4g, more than the noise %.4g: another surface may "
                                  "stand within %.4g of the contact, too near to tell; pass noise or contact_tol if you know "
                                  "better" % (sd, noise, most), True)
        if height > OFF_CENTRE * noise + 1.5 * unsure + (0.0 if noisy else 0.001 * width):
            return answer(beyond, "the surface beside a contact lies %.4g farther out than the contact, more than the noise "
                                  "%.4g explains: it may be a neighbour that touches the part; pass contact_tol if you know "
                                  "better" % (height, noise), True)
    return answer(np.zeros(0, np.int64))
