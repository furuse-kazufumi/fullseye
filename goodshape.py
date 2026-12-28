"""How good parts vary in shape, learnt from good parts only, and whether a new part goes beyond it: where, by how
much, and how far the asked false-alarm rate can be relied on.

From pictures to a verdict (``threshold_sub_pix`` gives finer contours than a region)::

    contours = [fullseye.apply(img, "threshold_sub_pix", 0.6) for img in good_pictures]
    first = good_shape_outline(contours[0], n_points=120)
    model = good_shape_model([good_shape_outline(c, first) for c in contours])        # 10 or more good parts
    r = good_shape_inspect(model, good_shape_outline(new_contour, model))
    r["verdict"], r["ok"], r["why"], r["notes"]

**The verdict** is ``ok``, ``unsure`` or ``defect``; ``ok`` (bool) is True for the first only. ``score`` is 1 at the limit
of a defect. Looked at are

* each point of the outline, and the mean over 3, 7, 15 and 31 neighbours: a wide shallow dent shows in the mean long
  before it shows in one point (point sets have no neighbours: points only);
* the size of each component of the good variation, against the spread the good parts had.

**What the limits rest on.** Every good part is left out once, inspected with a model of the others, and the limits
are set from these results: the spread per point, the weight of the tails (a Student distribution fitted to all rests,
so noise with outliers gets wider limits), how many independent points there are, the spread of the components.

**What can be promised.** Counting N good parts supports a false-alarm rate of 1 / (N + 1) and no less: 9 % with 10
parts, 4.8 % with 20, 1 % with 99. Below that the asked rate is an extrapolation by the model, and every result says so
(``false_alarm["promised"]`` False, and a sentence in ``notes``). From 1 / false_alarm - 1 parts on, counted together
with those given to :func:`good_shape_calibrate`, the limit is also at least the counted one. It then holds on the average
over sets of good parts; for one set of 99 parts and 1 % asked the rate can be up to 3 % (``one_set_95``). All of it is for parts
made and measured like the good ones.

Measured for 1 % asked, on other good parts, 9 to 12 models each: Gaussian noise 0.1 to 1.1 % on average for 10 to 200 parts,
3.5 % with the worst model; noise with outliers (Student, 3 degrees of freedom) 12 % (worst 20 %) with 10 parts, 4 % (7 %) with 20,
1.4 % (3.5 %) with 50, 1.1 % (2.5 %) with 99. 5 to 10 % of the good parts are ``unsure``.

**Bad parts among the good ones.** A good part that the others do not explain is named in ``suspects`` and set aside.
A new part that only passes when the suspects count as good is ``unsure``. If they are good, say so: ``suspects="keep"``.

**Which one to use.** ``shape_pca`` / ``shape_mahalanobis``: 3-D landmarks, one distance, no limit and no place.
``varmodel_fit`` / ``varmodel_score``: brightness pixel by pixel, for prints and surfaces, not the outline.
``mt_space`` / ``mt_distance``: a table of measured features. Here: the outline or point set itself, with the place.
"""
from __future__ import annotations

import math
from functools import lru_cache
from itertools import combinations

import numpy as np

_WIDTHS = (1, 3, 7, 15, 31)      # neighbours averaged along a closed outline
_SWAPS = 100000                  # deals of a permutation test
_ALONE = 0.01                    # chance that a set of good parts gets a suspect though all are alike


def _family(shapes, op):
    x = np.asarray(shapes, dtype=np.float64)
    if x.ndim != 3 or x.shape[2] not in (2, 3) or x.shape[1] < 3:
        raise ValueError("%s: shapes must be (N, M, 2) outlines or (N, M, 3) point sets, M 3 or more (got %s)"
                         % (op, x.shape))
    if not np.all(np.isfinite(x)):
        raise ValueError("%s: the good shapes must be finite" % op)
    if np.abs(x).max() > 1e100:
        raise ValueError("%s: coordinates beyond 1e100 cannot be squared" % op)
    return x


def _wprocrustes(src, dst, w):
    """Weighted rotation and translation of *src* (M, d) onto *dst* -> src moved."""
    w = w / w.sum()
    cs, cd = (w[:, None] * src).sum(0), (w[:, None] * dst).sum(0)
    a, b = src - cs, dst - cd
    u, _, vt = np.linalg.svd((a * w[:, None]).T @ b)
    sign = np.ones(src.shape[1])
    sign[-1] = -1.0 if np.linalg.det(u @ vt) < 0 else 1.0
    return (a @ ((u * sign) @ vt)) + cd


def _gpa(x):
    """All parts laid on their mean, at the place of the first (rotation and translation, not size)."""
    x = x - x[0].mean(0)
    first = x[0]
    w = np.ones(x.shape[1])
    a = x - x.mean(1, keepdims=True)

    def onto(ref):
        cd = ref.mean(0)
        u, _, vt = np.linalg.svd(np.swapaxes(a, 1, 2) @ (ref - cd))
        sign = np.ones((len(x), x.shape[2]))
        sign[:, -1] = np.where(np.linalg.det(u @ vt) < 0, -1.0, 1.0)
        return a @ ((u * sign[:, None]) @ vt) + cd

    ref, near = first, 1e-12 * float(np.max(np.ptp(first, axis=0)))
    for _ in range(100):
        new = _wprocrustes(onto(ref).mean(0), first, w)
        done = np.sqrt(np.mean(np.sum((new - ref) ** 2, axis=1))) < near
        ref = new
        if done:
            break
    return onto(ref)


def _floor(x):
    """The smallest variance that counts: the numbers cannot tell less (1e-9 of the size of the parts, and the steps of
    the coordinates)."""
    size = float(np.max(np.ptp(x, axis=1)))
    return (1e-9 * size) ** 2 + (4 * np.finfo(float).eps * float(np.abs(x).max())) ** 2


def _pca(flat, k):
    mean = flat.mean(0)
    n, m = flat.shape
    if _wide(flat):
        z = flat - mean
        return _pca_products(z, z @ z.T, mean, k)[:3]
    _, s, vt = np.linalg.svd(flat - mean, full_matrices=False)
    return mean, vt[:k], (s ** 2 / max(flat.shape[0] - 1, 1))[:k]


def _wide(flat):
    return flat.shape[1] > 1000 and flat.shape[1] > 4 * flat.shape[0]


def _pca_products(z, gram, mean, k, known=None):
    """Principal components of many points and few parts *z*, from the products of the parts."""
    if known is None or known[1].shape[1] < k:
        ev, u = np.linalg.eigh(gram)
        known = np.maximum(ev[::-1], 0.0), u[:, ::-1][:, :max(k, 30)].copy()
    ev, u = known[0], known[1][:, :k]
    q, r = np.linalg.qr(z.T @ (u - u.mean(0)))
    return mean, (q * np.where(np.diag(r) < 0, -1.0, 1.0)).T, (ev / max(len(z) - 1, 1))[:k], known


def _pca_without(flat, k, known):
    """_pca of all rows but one, for each row. *known*: a dict that keeps what the next call for the same rows needs."""
    n = len(flat)
    if not _wide(flat):
        for i in range(n):
            yield _pca(np.delete(flat, i, axis=0), k)
        return
    middle = flat.mean(0)
    z = flat - middle
    gram = z @ z.T
    for i in range(n):
        keep = np.delete(np.arange(n), i)
        g = gram[np.ix_(keep, keep)]
        side = g.mean(0)
        *got, known[i] = _pca_products(z[keep], g - side - side[:, None] + side.mean(), middle - z[i] / (n - 1), k, known.get(i))
        yield got


def _betacf(a, b, x):
    """Continued fraction for the regularised incomplete beta function (modified Lentz)."""
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((a + m2 - 1) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (a + b + m) * x / ((a + m2) * (a + m2 + 1))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        dl = d * c
        h *= dl
        if abs(dl - 1.0) < 1e-14:
            break
    return h


def _ibeta(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lb) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lb) * _betacf(b, a, 1 - x) / b


def _f_sf(t, d1, d2):
    """P(F(d1, d2) > t)."""
    if t <= 0:
        return 1.0
    return _ibeta(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * t))


@lru_cache(maxsize=65536)
def _f_isf(p, d1, d2):
    lo, hi = 0.0, 1.0
    while _f_sf(hi, d1, d2) > p:
        hi *= 2
        if hi > 1e12:
            return hi
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _f_sf(mid, d1, d2) > p:
            lo = mid
        else:
            hi = mid
    return hi


def _normals_outline(shape):
    """Outward unit normals of a closed outline (M, 2), ordered either way."""
    nxt, prv = np.roll(shape, -1, axis=0), np.roll(shape, 1, axis=0)
    t = nxt - prv
    n = np.column_stack([t[:, 1], -t[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-300)
    return n if _area(shape) > 0 else -n


_TURN = math.radians(20)         # an outline that turns by this much at a point has a corner there


def _geometry(shape):
    """What is needed to measure distances to a closed outline: per point the 8 stretches around it, and how much it turns."""
    M = len(shape)
    e = np.roll(shape, -1, axis=0) - shape
    ln = np.maximum(np.linalg.norm(e, axis=1), 1e-300)
    before = np.roll(e, 1, axis=0)
    turn = np.arctan2(before[:, 0] * e[:, 1] - before[:, 1] * e[:, 0], np.sum(before * e, axis=1))
    after = np.roll(turn, -1)
    return {"shape": shape, "e": e, "len": ln, "right": np.column_stack([e[:, 1], -e[:, 0]]) / ln[:, None], "turn": np.abs(turn),
            "seg": (np.arange(M)[:, None] + np.arange(-4, 4)) % M,
            "sag": ln * (turn + after) / 16, "smooth": (np.abs(turn) < _TURN) & (np.abs(after) < _TURN)}


def _off(rest, nrm, geo, slide=None, learning=False):
    """Signed distance across a closed outline per point. Where a point also moved along it, across alone is wrong: round a bend it
    sees a point that only slid, and at a corner it does not see one that moved along the diagonal. There the distance to
    the outline near it counts, as large as the same distance straight across would be. The outline between two points is the
    straight line, on smooth stretches anything up to the arc through them. *slide*: how far the points of a part that changed
    as a whole may have slid; near a corner the outline may go on by twice that past the point, and be an arc."""
    n = np.sum(rest * nrm, axis=-1)
    along = np.abs(rest[:, 1] * nrm[:, 0] - rest[:, 0] * nrm[:, 1])
    corner = geo["turn"] >= _TURN
    # the good parts are measured straight across on smooth stretches: what is excused there only for some would bend their law
    at = np.nonzero(corner if learning else corner | (along * np.sin(np.minimum(geo["turn"], 1.0) / 2) > 0.25 * np.abs(n)))[0]
    at = at[np.isfinite(n[at])]
    if not len(at):
        return n
    seg = geo["seg"][at]
    e, ln = geo["e"][seg], geo["len"][seg]
    p = (geo["shape"][at] + rest[at])[:, None] - geo["shape"][seg]
    lo, hi, arc = np.zeros(seg.shape), np.ones(seg.shape), geo["smooth"][seg]
    u = np.sum(p * e, axis=2) / ln ** 2
    if slide is not None:
        far = np.where(corner[at], 2.0 * slide[at], 0.0)
        hi[:, 3] += far / ln[:, 3]
        lo[:, 4] -= far / ln[:, 4]
        arc = arc.copy()
        arc[:, 3] |= (1 - u[:, 3]) * ln[:, 3] <= far
        arc[:, 4] |= u[:, 4] * ln[:, 4] <= far
    v = np.clip(u, lo, hi)
    q = p - v[..., None] * e
    h = np.sum(q * geo["right"][seg], axis=2)
    top = np.where(arc & (v > 0) & (v < 1), 4 * geo["sag"][seg] * v * (1 - v), 0.0)
    left = h - np.clip(h, np.minimum(top, 0), np.maximum(top, 0))
    d = np.sqrt(np.min(np.maximum(np.sum(q * q, axis=2) - h * h, 0.0) + left * left, axis=1))
    straight, flat = np.abs(n[at]), d / np.maximum(np.cos(geo["turn"][at] / 2), 0.3)
    d = np.where(corner[at] & (flat >= 0.5 * straight), np.maximum(straight, d),
                 np.where(~corner[at] & (slide is None) & (along[at] > 0.1 * geo["len"][at]), flat, np.minimum(flat, straight)))
    n[at] = np.where(n[at] < 0, -1.0, 1.0) * d
    return n


def _fit_scores(dev, comps, nrm, w, prior=None):
    """Weighted least-squares scores of *comps* (k, M, d) for *dev* (M, d): across the outline only when *nrm*. *prior* (k):
    noise variance over the variance of the scores, 0 for a score that may be anything."""
    k = comps.shape[0]
    if nrm is not None:
        A = np.einsum("kmd,md->mk", comps, nrm)
        y = np.sum(dev * nrm, axis=1)
        sw = np.sqrt(w)
    else:
        A = comps.reshape(k, -1).T
        y = dev.ravel()
        sw = np.repeat(np.sqrt(w), dev.shape[1])
    A, y = A * sw[:, None], y * sw
    if prior is not None:
        A, y = np.concatenate([A, np.diag(np.sqrt(prior))]), np.concatenate([y, np.zeros(k)])
    return _least_squares(A, y)


def _least_squares(A, y):
    if len(A) > 1000:                                                               # many rows for few unknowns: from the products
        A, y = A.T @ A, A.T @ y
    return np.linalg.lstsq(A, y, rcond=None)[0]


def _refine_across(yal, target, nrm, w, iters=5):
    """Small turn and shift of an aligned outline that bring it onto *target* across the outline (point to line),
    so points sliding along the outline do not turn it."""
    ok = w > 0
    out = yal.copy()
    near = 1e-12 * float(np.max(np.ptp(target, axis=0)))
    for _ in range(iters):
        c = out[ok].mean(0)
        p = out[ok] - c
        e = np.sum((out[ok] - target[ok]) * nrm[ok], axis=1)
        J = np.column_stack([-p[:, 1] * nrm[ok, 0] + p[:, 0] * nrm[ok, 1], nrm[ok]])
        sw = np.sqrt(w[ok])
        x = _least_squares(J * sw[:, None], -e * sw)
        th = float(x[0])
        R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
        out[ok] = (out[ok] - c) @ R.T + c + x[1:]
        if abs(th) < 1e-12 and np.linalg.norm(x[1:]) < near:
            break
    return out


# ---- limits from the left-out good parts ----------------------------------------------------------------------------
def _tail(x, d, nu_max):
    """Scale and degrees of freedom of x = |r|^2 / d for Student rests (maximum likelihood) -> (s2, nu)."""
    x = np.asarray(x, dtype=np.float64).ravel()
    x = x[np.isfinite(x)]
    if x.size > 50000:                                                              # quantiles say the same, sooner
        x = np.sort(x)[((np.arange(20000) + 0.5) * x.size / 20000).astype(int)]
    best = (-math.inf, 1.0, float(nu_max))
    for nu in [v for v in (2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 14.0, 20.0, 30.0, 50.0, 100.0) if v < nu_max] + [nu_max]:
        s2 = max(float(np.median(x)), 1e-300)
        for _ in range(60):
            new = max(float(np.mean((nu + d) * x / (nu + d * x / s2))), 1e-300)
            done = abs(new - s2) <= 1e-6 * s2
            s2 = new
            if done:
                break
        ll = x.size * (math.lgamma((nu + d) / 2) - math.lgamma(nu / 2) - d / 2 * math.log(nu * s2)) \
            - (nu + d) / 2 * float(np.sum(np.log1p(d * x / (nu * s2))))
        if ll > best[0]:
            best = (ll, s2, float(nu))
    return best[1], best[2]


def _smooth(z, meas, w):
    """Sum over *w* neighbours of a closed outline over the root of their number (NaN where under half are measured)."""
    if w == 1:
        return np.where(meas, z, np.nan)
    h = w // 2
    v, n = np.where(meas, z, 0.0), meas.astype(float)
    M = v.shape[-1]
    idx = (np.arange(M)[:, None] + np.arange(-h, h + 1)) % M
    a, c = v[..., idx].sum(-1), n[..., idx].sum(-1)
    return np.where(c >= w / 2.0, a / np.sqrt(np.maximum(c, 1.0)), np.nan)


def _level(limit, f, frac, d):
    """The value that the largest of the limit's independent values exceeds with probability f."""
    m = max(limit["m_eff"] * frac, 1.0)
    return limit["s2"] * _f_isf(-math.expm1(math.log1p(-f) / m), d, limit["nu"])


def _fit(par, y, meas, robust, settle=0):
    """Align *y* and fit the components -> (aligned, rest (M, d), scores, weights). The first *settle* rounds have equal
    weights: a change that moves every point must be fitted before points can be told to be off."""
    mean, comps, sd, nrm = par["mean"], par["comps"], par["sd"], par["nrm"]
    y = y - y[int(np.argmax(meas))]                                                 # a far origin costs digits
    yi = np.where(meas[:, None], y, 0.0)
    w = meas.astype(float)
    nv = len(comps)
    b = np.zeros(nv)
    for turn in range(12 + settle if robust else 1):
        target = mean + np.tensordot(b, comps, axes=1) if nv else mean
        yal = np.full_like(y, np.nan)
        yal[meas] = _wprocrustes(yi[meas], target[meas], np.maximum(w[meas], 1e-6))
        if nrm is not None:
            yal = _refine_across(yal, target, nrm, np.where(meas, w, 0.0))
        dev = np.where(meas[:, None], yal - mean, 0.0)
        if nv:
            b = _fit_scores(dev, comps, nrm, w, par.get("prior"))
        rest = dev - (np.tensordot(b, comps, axes=1) if nv else 0.0)
        if not robust:
            break
        if turn < settle:
            continue
        u = np.sqrt(_across(rest, nrm)) / sd / 4.685
        w_new = np.where(meas, np.maximum(np.where(u < 1, (1 - u * u) ** 2, 0.0), 1e-6), 0.0)
        if np.allclose(w_new, w, atol=1e-6):
            break
        w = w_new
    return yal, rest, b, w


def _across(rest, nrm, geo=None):
    """Per point the squared rest: across a closed outline (sliding along it does not count), else the mean per axis."""
    if nrm is not None:
        return _off(rest, nrm, geo, learning=True) ** 2 if geo is not None else np.sum(rest * nrm, axis=-1) ** 2
    return np.sum(rest ** 2, axis=-1) / rest.shape[-1]


def _standard(rest, nrm, sd, meas, widths, geo, slide=None, learning=False):
    """(W, M) squared standardised rests per width."""
    if nrm is None:
        return np.where(meas, _across(rest, None) / sd ** 2, np.nan)[None]
    z = _off(rest, nrm, geo, slide, learning) / sd
    return np.stack([_smooth(z, meas, w) ** 2 for w in widths])


def _lever(b, var, n):
    """How much wider the rest is than the noise, for a mean and components learnt from *n* parts: their error grows with
    the part's own scores."""
    return 1.0 + 1.0 / n + float(np.sum(b ** 2 / np.maximum(var, 1e-300))) / max(n - 1, 1)


def _choose_k(flat, nrm, M, d, kmax, known):
    """Number of components: parts AND stretches of points left out, so that a component counts only if the rest of the
    outline tells where the left-out stretch lies (one standard error rule) -> (k, rms per k)."""
    N = len(flat)
    if kmax == 0:
        return 0, np.zeros(0)
    blocks = np.arange(M) * 8 // M if nrm is not None else np.arange(M) % 8
    err = np.zeros((kmax + 1, N))
    G = np.zeros((N, 8, kmax, kmax))
    h = np.zeros((N, 8, kmax))
    As, ys = [], []
    for i, (mean, comps, _) in enumerate(_pca_without(flat, kmax, known)):
        y = (flat[i] - mean).reshape(M, d)
        c = comps.reshape(-1, M, d)
        if nrm is not None:
            A, v, bl = np.einsum("kmd,md->mk", c, nrm), np.sum(y * nrm, axis=1), blocks
        else:
            A, v, bl = c.reshape(len(c), -1).T, y.ravel(), np.repeat(blocks, d)
        for g in range(8):
            out = bl == g
            G[i, g] = A[out].T @ A[out]
            h[i, g] = A[out].T @ v[out]
        G[i], h[i] = A.T @ A - G[i], A.T @ v - h[i]                                 # all but the stretch
        As.append(A)
        ys.append(v)
    err[0] = [np.mean(v ** 2) for v in ys]
    for k in range(1, kmax + 1):
        g_k = G[:, :, :k, :k]
        ridge = 1e-9 * np.trace(g_k, axis1=2, axis2=3)[..., None, None] / k * np.eye(k)
        b = np.linalg.solve(g_k + ridge + 1e-300 * np.eye(k), h[:, :, :k, None])[..., 0]
        for i in range(N):
            err[k, i] = np.mean((ys[i] - np.sum(As[i][:, :k] * b[i][bl], axis=1)) ** 2)
    cv = err.mean(axis=1)
    kb = int(np.argmin(cv))
    lim = max(cv[kb] + float(np.std(err[kb], ddof=1)) / math.sqrt(N), cv[kb] * 1.02)
    return int(np.nonzero(cv <= lim)[0][0]), np.sqrt(cv)


def _learn(x, n_components, kmax, d0, closed):
    """The model of the parts *x*, without looking for suspects."""
    N, M, d = x.shape
    al = _gpa(x)
    flat = al.reshape(N, -1)
    across = bool(closed) and d == 2
    nrm = _normals_outline(al.mean(0)) if across else None
    geo = _geometry(al.mean(0)) if across else None
    dq = 1 if across else d
    cap = max(0, min(N - 3, N // 2, 30, M * dq // 4))
    known = {}
    kmax = cap if kmax is None else max(0, min(int(kmax), cap))
    if n_components == "cv":
        k, cv = _choose_k(flat, nrm, M, d, kmax, known)
    else:
        k, cv = int(n_components), np.zeros(0)
        if not 0 <= k <= cap:
            raise ValueError("good_shape_model: n_components must be from 0 to %d, or 'cv' (got %r)" % (cap, n_components))
    widths = tuple(w for w in _WIDTHS if w == 1 or w <= M // 4) if across else (1,)
    meas = np.ones(M, dtype=bool)
    left = []
    for mean, comps, var in _pca_without(flat, k, known):
        left.append((mean.reshape(M, d), comps.reshape(-1, M, d), var))
    # the good parts have no size smaller than the numbers can tell
    floor = _floor(x)
    sd = np.full(M, math.inf)
    for robust in (False, True):
        fit_sd = sd                                                                 # what the fits below were weighted with
        fits = [_fit({"mean": m_, "comps": c_, "sd": sd, "nrm": nrm}, al[i], meas, robust) for i, (m_, c_, _) in enumerate(left)]
        r2 = np.array([_across(f[1], nrm, geo) for f in fits])
        typical = max(float(np.median(r2.mean(0))), floor)
        sd = np.sqrt(np.maximum((r2.sum(0) + d0 * typical) / (N + d0), floor))
    var_out = np.maximum((r2.sum(0) - r2 + d0 * typical) / (N - 1 + d0), floor)    # each part: spread of the others
    tiny = floor / typical                                                          # the same floor for what follows
    nu = float(max(N - 1 - k, 2) + d0)
    limits, tops = [], np.zeros((N, len(widths)))
    lever = [_lever(f[2], v_, N - 1) for f, (_, _, v_) in zip(fits, left)]
    z2 = np.stack([_standard(f[1], nrm, np.sqrt(var_out[i] * lever[i]), meas, widths, geo, learning=True)
                   for i, f in enumerate(fits)], axis=1)                                                  # (W, N, M)
    for j, w in enumerate(widths):
        q, scale = z2[j], np.ones(M)
        if w > 1:                                                                   # neighbours move together: own spread
            typ = float(np.median(q.mean(0)))
            scale = np.maximum((q.sum(0) + d0 * typ) / (N + d0), tiny)
            q = q / np.maximum((q.sum(0) - q + d0 * typ) / (N - 1 + d0), tiny)
        s2, nu_w = _tail(q, dq, nu)
        s2 = max(s2, tiny)
        tops[:, j] = q.max(axis=1)
        # the largest of a part: its median tells how many independent values there are; where parts differ more from each
        # other than independent values do, the scale is raised until the upper tenth agrees as well
        for up in np.geomspace(1.0, 8.0, 25):
            p = _f_sf(float(np.median(tops[:, j])) / (s2 * up), dq, nu_w)
            m_eff = min(max(math.log(0.5) / math.log1p(-p), 1.0), float(M)) if 0 < p < 1 else float(M)
            if _level({"m_eff": m_eff, "s2": s2 * up, "nu": nu_w}, 0.1, 1.0, dq) >= float(np.quantile(tops[:, j], 0.9)):
                break
        s2 *= float(up)
        limits.append({"width": w, "s2": s2, "nu": nu_w, "m_eff": m_eff, "scale": scale})
    b = np.array([f[2] for f in fits]).reshape(N, k)
    lv = np.maximum(np.array([v for _, _, v in left]).reshape(N, k), floor)
    zb2 = b ** 2 / np.maximum(lv, 1e-300)
    mode = {"s2": np.ones(0), "nu": float(N - 1), "m_eff": float(max(k, 1))}
    if k:
        s2 = np.maximum(zb2.mean(0), 1.0)                                           # left-out parts lie wider than those learnt from
        mode = {"s2": s2, "nu": max(_tail(zb2 / s2, 1, float(N - 1))[1], 2.0), "m_eff": float(k)}
    mean, comps, var = _pca(flat, k)
    var = np.maximum(var, floor)
    local = mean.reshape(M, d)
    return {"mean": local + x[0].mean(0), "local": local - local.mean(0), "components": comps, "variance": var, "n_components": k, "cv_rms": cv,
            "point_sd": sd, "fit_sd": fit_sd, "limits": limits, "mode_limit": mode, "loo_tops": tops,
            "loo_modes": (zb2 / mode["s2"]).max(axis=1) if k else np.zeros(N), "loo_scores2": zb2,
            "loo_typical": z2[0].mean(axis=1), "held_tops": np.zeros((0, len(widths))), "held_modes": np.zeros(0),
            "dims": dq, "closed": bool(closed), "normals": nrm, "n_parts": N, "same": bool(np.mean((flat - flat.mean(0)) ** 2) <= floor),
            "suspects": [], "loo_score": np.zeros(0)}


def _share_of(model, f):
    """How *f* is split: half to the components (when there are any), the rest among the widths."""
    f_pt = f / 2 if model["n_components"] else f
    return f_pt / len(model["limits"]), f / 2


def _levels(model, f, frac=1.0):
    f_w, f_m = _share_of(model, f)
    lv = np.array([_level(li, f_w, frac, model["dims"]) for li in model["limits"]])
    mo = _level(dict(model["mode_limit"], s2=1.0), f_m, 1.0, 1) if model["n_components"] else math.inf
    return lv, mo


def _count(model, f):
    """What the good parts that were left out or held back say about the limits -> (factor, promised, n, alarms)."""
    lv, mo = _levels(model, f)
    s = np.concatenate([np.maximum((model["loo_tops"] / lv).max(1), model["loo_modes"] / mo),
                        np.maximum((model["held_tops"] / lv).max(1), model["held_modes"] / mo)])
    n, alarms = len(s), int(np.sum(s > 1))
    rank = math.ceil((1 - f) * (n + 1) * (1 - 1e-13))
    if rank <= n:                                                                   # parts set aside were good parts too, perhaps
        return max(1.0, float(np.sort(s)[rank - 1])), f * (n + 1) >= 1 - 1e-12 and not model["suspects"] and not model["same"], n, alarms
    return 1.0, False, n, alarms


def _one_set(f, n):
    """The rate that a limit counted on one set of *n* good parts keeps to with 95 % (a Beta distribution; the asked rate
    holds on the average over sets)."""
    k = n + 1 - math.ceil((1 - f) * (n + 1) * (1 - 1e-13))
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if _ibeta(k, n + 1 - k, mid) < 0.95 else (lo, mid)
    return hi


def _binom_sf(k, n, p):
    """P(at least k of n)."""
    return 1.0 if k <= 0 else 0.0 if k > n else _ibeta(k, n - k + 1, p)


def _hidden(model, meas):
    """How far the scores can be off because points are missing (variance per component). The fit moves by what the missing
    points' rests would have added; whether these rests go together is not known, so the most they can do is taken."""
    par, k = _par(model), model["n_components"]
    if not k or meas.all():
        return np.zeros(k)
    if par["nrm"] is not None:
        A = np.einsum("kmd,md->mk", par["comps"], par["nrm"])[:, None]
    else:
        A = np.moveaxis(par["comps"], 0, 2)                                         # (M, d, k)
    pull = (np.abs(A) * model["point_sd"][:, None, None]).sum(1)
    G = np.einsum("mdk,mdl->kl", A[meas], A[meas])
    ev, u = np.linalg.eigh(G)
    inv = np.abs((u / np.maximum(ev, 1e-12 * max(float(ev[-1]), 1e-300))) @ u.T)
    return (inv @ np.minimum(pull[meas].sum(0), pull[~meas].sum(0))) ** 2


def _wider(model, b):
    """How much wider than the spread the rest of a part with the scores *b* may be."""
    # a score far beyond the good range is judged as one; it does not widen the band without end
    b_in = np.clip(b, -3 * np.sqrt(model["variance"]), 3 * np.sqrt(model["variance"])) if model["n_components"] else b
    return math.sqrt(_lever(b_in, model["variance"], model["n_parts"]))


def _score(model, rest, b, meas, lv, mo, slide=None):
    """Everything looked at, as shares of its limit -> (score, per width largest, per width q, component z2)."""
    q = _standard(rest, model["normals"], model["point_sd"] * _wider(model, b), meas, [li["width"] for li in model["limits"]],
                  None if model["normals"] is None else _geometry(model["local"]), slide)
    q = np.stack([q[j] / li["scale"] for j, li in enumerate(model["limits"])])
    top = np.array([np.nanmax(v) if not np.all(np.isnan(v)) else 0.0 for v in q])
    z2 = b ** 2 / np.maximum(model["variance"] * model["mode_limit"]["s2"] + _hidden(model, meas), 1e-300) if model["n_components"] else np.zeros(0)
    score = max(float((top / lv).max()), float(z2.max()) / mo if z2.size else 0.0)
    return score if score == score else math.inf, top, q, z2                        # what cannot be computed is not ok


def _par(model):
    M, d = model["mean"].shape                                                      # about its middle: a far origin costs digits
    return {"mean": model["local"], "comps": model["components"].reshape(-1, M, d), "sd": model["fit_sd"],
            "nrm": model["normals"]}


def _part_score(model, y, f):
    meas = np.all(np.isfinite(y), axis=1)
    _, rest, b, _ = _fit(_par(model), y, meas, True)
    lv, mo = _levels(model, f, float(meas.mean()))
    return _score(model, rest, b, meas, lv, mo)


def _suspects(x, model, learn):
    """Good parts that the others do not explain -> (indices, the model without them or None)."""
    N, M, d = x.shape
    f = _ALONE / N
    lv, mo = _levels(model, f)
    cand = set(np.nonzero(np.maximum((model["loo_tops"] / lv).max(1), model["loo_modes"] / mo) > 1)[0].tolist())
    # two bad parts of one kind explain each other when one is left out: look for scores far from all others
    al = _gpa(x).reshape(N, -1)
    mean, comps, _ = _pca(al, min(model["n_components"] + 4, N // 2))
    s = (al - mean) @ comps.T
    c = np.median(s, axis=0)
    mad = np.maximum(1.4826 * np.median(np.abs(s - c), axis=0), 1e-300)
    far = np.abs(s - c) / mad
    cand |= set(np.nonzero(far.max(axis=1) > 5.0)[0].tolist())
    nk, most = model["n_components"], max(2, N // 10)
    if model["normals"] is not None:
        z = np.einsum("nmd,md->nm", al.reshape(N, M, d) - np.median(al, axis=0).reshape(M, d), model["normals"])
    else:
        z = al - np.median(al, axis=0)
    tries = [sorted(cand, key=lambda i: -float(far[i].max()))[:most]]
    tries += [_unlike(z, k, most) for k in sorted({nk, max(nk - 1, 0), max(nk - 2, 0)})]
    sure = 1.0 + 10.0 / N                                                            # they were picked as the worst of all: ask for more
    best, clean = [], None
    for order in {tuple(sorted(t)) for t in tries if t}:
        if N - len(order) < 8 or set(order) <= set(best):
            continue
        without = learn(np.delete(x, order, axis=0))
        bad = [i for i in order if _part_score(without, x[i], f)[0] > sure]
        if len(bad) > len(best):
            best, clean = bad, without if len(bad) == len(order) else learn(np.delete(x, bad, axis=0))
    return sorted(int(i) for i in best), clean


def _unlike(z, k, most):
    """Up to *most* rows of *z* that a subspace of *k* components of the other rows does not hold (least trimmed squares:
    from many small starts, the rows kept are those that agree best), so that bad parts cannot vouch for each other."""
    N = len(z)
    rng = np.random.default_rng(0)
    gram = z @ z.T                                                                   # all that follows needs only products
    found = (math.inf, None)
    for _ in range(60):
        keep = rng.choice(N, size=min(max(k + 2, N // 3), N - most), replace=False)
        for _ in range(8):
            g = gram - gram[:, keep].mean(1)[:, None] - gram[:, keep].mean(1)[None] + gram[np.ix_(keep, keep)].mean()
            ev, u = np.linalg.eigh(g[np.ix_(keep, keep)])
            ev, u = ev[::-1][:k], u[:, ::-1][:, :k]
            left = np.diag(g) - np.sum((g[:, keep] @ u) ** 2 / np.maximum(ev, 1e-300 + 1e-12 * abs(g).max()), axis=1)
            new = np.argsort(left, kind="stable")[:N - most]
            if set(new) == set(keep):
                break
            keep = new
        total = float(np.sum(np.sort(left)[:N - most]))
        if total < found[0]:
            found = (total, left)
    left = np.maximum(found[1], 0.0)
    order = np.argsort(left, kind="stable")[::-1][:most]
    return [int(i) for i in order if left[i] > 2.0 * np.median(left)]


def _orders(y, ref):
    """Squared distance of *y* to *ref* as it is, the best with another first point, direction or mirror image, the name of
    that order, and how far *ref* itself moves in it (nearly nothing for a symmetric part, where it is no mistake)."""
    a = y - y.mean(0)
    b = ref - ref.mean(0)
    a, b = a[:, 0] + 1j * a[:, 1], b[:, 0] + 1j * b[:, 1]
    ea, eb = float(np.sum(np.abs(a) ** 2)), float(np.sum(np.abs(b) ** 2))
    fb = np.conj(np.fft.fft(b))
    found = []
    for name, turn in (("start", lambda v: v), ("direction", lambda v: v[::-1]), ("mirrored", np.conj),
                       ("mirrored", lambda v: np.conj(v)[::-1])):
        c = np.abs(np.fft.ifft(np.fft.fft(turn(a)) * fb))
        j = int(np.argmax(c))
        itself = eb - abs(np.vdot(b, np.roll(turn(b), -j)))
        found.append((max(ea + eb - 2 * float(c[j]), 0.0), name, max(2 * itself, 0.0)))
    best = min(found, key=lambda v: v[0])
    return (max(ea + eb - 2 * abs(np.vdot(b, a)), 0.0),) + best


def _other_order(orders, usual):
    """The name of another order that fits much better, or None."""
    now, best, name, itself = orders
    return name if best < 0.25 * now and best < 4 * usual and itself > 8 * usual and now > 0.4 * itself else None


# ---- the operators --------------------------------------------------------------------------------------------------
def good_shape_outline(contour, reference=None, *, n_points=120):
    """Bring a closed contour to points that correspond to those of a reference: same number, first point, direction.

    ``contour`` is ``(K, 2)``, in order along the outline, first point anywhere, in either direction, or the contours of
    ``threshold_sub_pix`` / ``gen_contour_region_xld`` as they are (the one around the largest area is taken; refused when the edge
    of the picture cuts it). With one gap far longer than all others it is refused as open, unless the first point is repeated
    at the end. ``reference`` is the outline of the first good part, as this
    function returned it, or a model of :func:`good_shape_model`; without it ``n_points`` points are taken at equal
    distances. With it, each point is where the contour crosses the normal of the reference's point, so that a notch does not
    shift the points after it. Where no crossing is near, the nearest point of the contour is taken. Returns
    ``(M, 2)`` in the contour's own position and size. A mirrored part stays mirrored. A defect narrower than the distance
    of two points can fall between them: take ``n_points`` so that the smallest defect to be found covers two or more.
    """
    op = "good_shape_outline"
    if isinstance(contour, dict):
        rows = [np.asarray(v, dtype=np.float64) for v in contour.get("cs", ())]
        rows = [v for v in rows if v.ndim == 2 and v.shape[1] == 2 and len(v) >= 3]
        if not rows:
            raise ValueError("%s: there is no contour in it" % op)
        rows = [v for v in rows if np.all(np.isfinite(v))] or rows
        best = max(rows, key=lambda v: abs(_area(v)))
        size = np.asarray(contour.get("shape", ()), dtype=np.float64).ravel()[:2]
        # these operators repeat the first point of a closed contour; one that ends at the edge of the picture is open
        if np.any(best[0] != best[-1]) or (size.size == 2 and (best.min() <= 0 or np.any(best.max(0) >= size - 1))):
            raise ValueError("%s: the part is cut by the edge of the picture, or its contour is open; only a whole outline can be "
                             "compared" % op)
        contour = best
    c = np.asarray(contour, dtype=np.float64)
    if c.ndim != 2 or c.shape[1] != 2 or not np.all(np.isfinite(c)):
        raise ValueError("%s: contour must be (K, 2) finite points (got %s)" % (op, c.shape))
    c = c[np.r_[True, np.any(np.diff(c, axis=0) != 0, axis=1)]] if len(c) else c
    said = len(c) > 1 and bool(np.all(c[0] == c[-1]))                               # the first point repeated: closed, whatever the gaps
    if said:
        c = c[:-1]
    if len(c) < 8:
        raise ValueError("%s: contour needs 8 different points or more (got %d)" % (op, len(c)))
    step = np.linalg.norm(np.diff(np.vstack([c, c[:1]]), axis=0), axis=1)
    # points of an open curve, or of a contour cut by the edge of the picture, are not an outline; wherever they start
    gap = np.sort(step)
    if not said and gap[-1] > 5 * gap[-2] and gap[-1] > 0.02 * gap.sum():
        raise ValueError("%s: the contour is open (a gap of %.4g); only a closed outline has corresponding points. If it is "
                         "closed there by a straight line, repeat the first point at the end" % (op, gap[-1]))
    place = c[0].copy()
    c = c - place                                                                   # far from the origin digits would be lost
    area = _area(c)
    if not abs(area) > 1e-9 * step.sum() ** 2:
        raise ValueError("%s: the contour encloses no area" % op)
    if reference is None:
        M = int(n_points)
        if M < 16:
            raise ValueError("%s: n_points must be 16 or more (got %r)" % (op, n_points))
        return _along(c, M) + place
    ref = np.asarray(reference["mean"] if isinstance(reference, dict) and "mean" in reference else reference, dtype=np.float64)
    if ref.ndim != 2 or ref.shape[1] != 2 or len(ref) < (3 if isinstance(reference, dict) else 16) or not np.all(np.isfinite(ref)):
        raise ValueError("%s: reference must be an outline of this function or a model of outlines" % op)
    M = len(ref)
    ref = ref - ref[0]
    if (_area(ref) > 0) != (area > 0):
        c = c[::-1]
    fine = _along(c, 8 * M)                                                         # to find the place; the points come from *c*
    a, b = fine - fine.mean(0), ref - ref.mean(0)
    a, b = a[:, 0] + 1j * a[:, 1], b[:, 0] + 1j * b[:, 1]
    fit = [np.abs(np.fft.ifft(np.fft.fft(a[o::8]) * np.conj(np.fft.fft(b)))) for o in range(8)]
    o = int(np.argmax([v.max() for v in fit]))
    pts = np.roll(fine[o::8], -int(np.argmax(fit[o])), axis=0)
    ones = np.ones(M)
    p0, p1 = c, np.roll(c, -1, axis=0)
    size = math.sqrt(abs(area))
    for _ in range(10):
        at = _wprocrustes(ref, pts, ones)                                           # the reference laid on the contour
        last = pts
        pts = _crossed(at, _normals_outline(at), p0, p1, 0.2 * size)
        if np.abs(pts - last).max() < 1e-10 * size:
            break
    return pts + place


def _crossed(at, n, p0, p1, most):
    """Where the stretches p0 -> p1 cross the normals *n* of the points *at*, the nearest; beyond *most*, the nearest place on them."""
    out = np.empty_like(at)
    t = np.column_stack([-n[:, 1], n[:, 0]])
    step = max(1, 4000000 // len(p0))
    for i in range(0, len(at), step):
        a, m, k = at[i:i + step], n[i:i + step], t[i:i + step]
        s0, s1 = k @ p0.T - np.sum(k * a, axis=1)[:, None], k @ p1.T - np.sum(k * a, axis=1)[:, None]
        h0, h1 = m @ p0.T - np.sum(m * a, axis=1)[:, None], m @ p1.T - np.sum(m * a, axis=1)[:, None]
        cross = (s0 <= 0) != (s1 <= 0)
        u = np.where(cross, s0 / np.where(cross, s0 - s1, 1.0), 0.0)
        hit = np.where(cross, h0 + u * (h1 - h0), np.inf)
        far = hit[np.arange(len(a)), np.argmin(np.abs(hit), axis=1)]
        got = a + np.where(np.isfinite(far), far, 0.0)[:, None] * m
        for j in np.nonzero(~(np.abs(far) < most))[0]:
            e = p1 - p0
            v = np.clip(np.sum((a[j] - p0) * e, axis=1) / np.maximum(np.sum(e * e, axis=1), 1e-300), 0, 1)
            on = p0 + v[:, None] * e
            got[j] = on[int(np.argmin(np.sum((on - a[j]) ** 2, axis=1)))]
        out[i:i + step] = got
    return out


def _area(c):
    c = c - c[0]                                                                    # far from the origin the products lose it
    n = np.roll(c, -1, axis=0)
    return 0.5 * float(np.sum(c[:, 0] * n[:, 1] - n[:, 0] * c[:, 1]))


def _along(c, m):
    """*m* points at equal distances along the closed contour."""
    q = np.vstack([c, c[:1]])
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    u = np.arange(m) * s[-1] / m
    return np.column_stack([np.interp(u, s, q[:, 0]), np.interp(u, s, q[:, 1])])


def good_shape_model(shapes, *, n_components="cv", max_components=None, prior_df=5, closed=None, suspects="set_aside"):
    """Learn how good parts vary in shape from 10 or more of them (outlines or point sets, the points in correspondence).

    ``shapes`` is ``(N, M, 2)`` outlines or ``(N, M, 3)`` point sets; :func:`good_shape_outline` makes points correspond.
    Parts are aligned by rotation and translation, not size, so a part that is only larger stays visible.
    ``n_components``: ``"cv"`` (the fewest that predict what was left out within one standard error of the best) or a
    number. ``max_components``: the most to try. ``prior_df``: how many parts' worth the typical spread counts at each
    point. ``closed``: an outline is a closed curve (default True in 2-D); then only the difference across it counts.
    ``suspects``: ``"set_aside"`` leaves out good parts that the others do not explain and names them; ``"keep"`` says that they
    are good. Refused: fewer than 10 parts, outlines whose first point or direction differs.

    Returns a table: ``mean``, ``components``, ``variance``, ``n_components``, ``point_sd``, ``suspects`` (indices),
    ``n_parts`` (used), ``loo_score`` (each part, left out, as a share of the limit at 1 %), ``limits``, ``notes``.
    """
    op = "good_shape_model"
    x = _family(shapes, op)
    N, M, d = x.shape
    if N < 10:
        raise ValueError("%s: %d good parts are too few to tell their variation from noise (10 at least, 20 or more "
                         "advised)" % (op, N))
    d0 = float(prior_df)
    if not (d0 >= 0 and math.isfinite(d0)):
        raise ValueError("%s: prior_df must be 0 or more (got %r)" % (op, prior_df))
    if suspects not in ("set_aside", "keep"):
        raise ValueError("%s: suspects must be 'set_aside' or 'keep' (got %r)" % (op, suspects))
    closed = d == 2 if closed is None else bool(closed)
    if float(np.min(np.ptp(x, axis=1).max(axis=1))) <= 0:
        raise ValueError("%s: a shape has all its points in one place" % op)
    if closed and d == 2:
        ref = np.median(_gpa(x), axis=0)
        ref = min(x, key=lambda s: float(np.sum((_wprocrustes(s, ref, np.ones(M)) - ref) ** 2)))
        orders = [_orders(s, ref) for s in x]
        usual = float(np.median([min(o[0], o[1]) for o in orders]))
        odd = [(i, w) for i, w in ((i, _other_order(o, usual)) for i, o in enumerate(orders)) if w]
        if odd:
            raise ValueError("%s: shapes %s do not correspond point by point (%s); bring them to one reference with "
                             "good_shape_outline" % (op, [i for i, _ in odd][:10], ", ".join(sorted({w for _, w in odd}))))

    def learn(z):
        return _learn(z, n_components, max_components, d0, closed)

    model, bad, everything = learn(x), [], None
    if suspects == "set_aside":
        bad, clean = _suspects(x, model, learn)
        if bad:
            everything, model = model, clean
    notes = []
    if bad:
        notes.append("good parts %s are unlike the others and were set aside: look at them. A part that passes only if they "
                     "count as good is unsure; suspects='keep' says that they are good" % bad)
    if model["n_components"] == 0:
        notes.append("no component predicts a part left out better than the mean: the good parts differ only by noise, or by "
                     "too little to learn from %d of them" % model["n_parts"])
    nu = min(li["nu"] for li in model["limits"])
    if nu <= 6 and not model["same"] and nu < 0.5 * (model["n_parts"] - 1):
        notes.append("the noise has outliers (tails like a Student distribution with %.3g degrees of freedom): the limits "
                     "are wider for it, small defects are missed, and with few good parts the false alarms can still be several "
                     "times those asked for" % nu)
    lv, mo = _levels(model, 0.01)
    model["usual"] = float(np.median([_orders(s, model["mean"])[0] for s in x])) if model["normals"] is not None else 0.0
    model.update(suspects=bad, with_suspects=everything, notes=notes, calibrated_on=0,
                 loo_score=np.maximum((model["loo_tops"] / lv).max(1), model["loo_modes"] / mo))
    return model


def _model(model, op):
    need = ("mean", "components", "variance", "point_sd", "fit_sd", "limits", "mode_limit", "loo_tops", "held_tops", "suspects")
    if not isinstance(model, dict) or any(k not in model for k in need):
        raise ValueError("%s: model must come from good_shape_model" % op)
    # saved as JSON and loaded, its arrays are lists
    out = dict(model)
    try:
        for k in ("mean", "local", "components", "variance", "cv_rms", "point_sd", "fit_sd", "loo_tops", "loo_modes", "loo_scores2",
                  "loo_typical", "held_tops", "held_modes", "loo_score"):
            out[k] = np.asarray(model[k], dtype=np.float64)
        out["normals"] = None if model["normals"] is None else np.asarray(model["normals"], dtype=np.float64)
        out["limits"] = [dict(li, scale=np.asarray(li["scale"], dtype=np.float64)) for li in model["limits"]]
        out["suspects"] = [int(i) for i in np.asarray(model["suspects"]).ravel()]     # handed on by a tool, the list may be an array
        out["mode_limit"] = dict(model["mode_limit"], s2=np.asarray(model["mode_limit"]["s2"], dtype=np.float64))
        N, (M, d), k = int(model["n_parts"]), out["mean"].shape, int(model["n_components"])
        out["components"] = out["components"].reshape(k, M * d)
        out["loo_scores2"] = out["loo_scores2"].reshape(N, k)
        out["held_tops"] = out["held_tops"].reshape(-1, len(out["limits"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("%s: model is damaged (%s); it must come from good_shape_model" % (op, exc)) from exc
    if model.get("with_suspects") is not None:
        out["with_suspects"] = _model(model["with_suspects"], op)
    return out


def _rate(false_alarm, op):
    f = float(false_alarm)
    if not 1e-6 <= f <= 0.1:
        raise ValueError("%s: false_alarm must be from 1e-6 to 0.1 (got %r)" % (op, false_alarm))
    return f


def _promise(model, f):
    """How far the asked false-alarm rate can be relied on -> (factor on the limits, dict, sentence)."""
    factor, promised, n, alarms = _count(model, f)
    say = {"asked": f, "promised": promised, "counted_on": n, "counted_alarms": alarms, "counted_limit": 1.0 / (n + 1),
           "one_set_95": _one_set(f, n) if promised else None}
    if promised:
        text = ("the false-alarm rate of %.3g %% is counted on %d good parts: it holds on the average over such sets, and "
                "with 95 %% it is below %.2g %% for this one, for parts made and measured as those were" % (100 * f, n, 100 * say["one_set_95"]))
    elif model["same"]:
        text = ("a false-alarm rate of %.3g %% is not promised: the good parts are the same to the last digits, so they do not "
                "show how good parts vary, and any difference at all is a defect; measure each part by itself" % (100 * f))
    elif model["suspects"] and n >= math.ceil(1 / f * (1 - 1e-13)) - 1:
        text = ("a false-alarm rate of %.3g %% is not promised: %d good parts were set aside, and if they are good the rate is higher"
                % (100 * f, len(model["suspects"])))
    else:
        text = ("a false-alarm rate of %.3g %% is not promised: %d good parts support %.2g %% by counting, below that it is an "
                "extrapolation; %d good parts would do (good_shape_calibrate)" % (100 * f, n, 100.0 / (n + 1), math.ceil(1 / f * (1 - 1e-13)) - 1))
    if not promised and _binom_sf(alarms, n, f) < 0.02:
        text += (". It is higher here: %d of the %d good parts were beyond the limit" % (alarms, n))
    return factor, say, text


def good_shape_inspect(model, shape, *, false_alarm=0.01, normals=None, robust=True, max_unmeasured=0.0):
    """Inspect a shape against how good parts vary: ok, unsure or defect, where, by how much, and how sure the rate is.

    ``shape`` is ``(M, d)``, corresponding to the model's points (:func:`good_shape_outline`); a point that was not measured is
    NaN. ``false_alarm``: how many good parts may be called a defect; ``unsure`` is what lies beyond the limit for ten
    times as many; that is not a promise (74 % of the good parts were unsure at 5 % asked where they varied evenly, not like a bell). ``normals``:
    directions for the sign of the rest of point sets. ``robust``: a defect does not pull the fit to itself.
    ``max_unmeasured``: the share of points that may be missing in a part called ok.

    Returns a table: ``verdict``, ``ok`` (True for the verdict ok only), ``score`` (1 at the limit of a defect), ``kind`` of a defect
    (``local``; ``size``, with ``size_ratio``; ``global``, the whole part
    evenly stretched or sheared, with the matrix ``affine``; ``variation``, a component beyond the good range; ``mirrored``), ``kinds``
    (all of them, when a defect has more than one), ``why``,
    ``beyond`` (points beyond their limit, and the middles of stretches that are only together), ``rest`` (M, d), ``rest_across`` (signed outwards for an outline, in the unit of the shape), ``q``
    (squared rest over spread), ``max_q``, ``thresholds``, ``scores_sd``, ``visible_depth`` (M, how far off
    a single point must be, after the fit, to be a defect in this part: more where the good parts vary more), ``false_alarm`` (``asked``, ``promised``, ``counted_on``,
    ``counted_limit``), ``weights`` and ``notes``.
    """
    op = "good_shape_inspect"
    model = _model(model, op)
    mean = model["mean"]
    y = np.asarray(shape, dtype=np.float64)
    if y.shape != mean.shape:
        raise ValueError("%s: shape must be %s like the model's (got %s)" % (op, mean.shape, y.shape))
    f = _rate(false_alarm, op)
    share = float(max_unmeasured)
    if not 0 <= share < 1:
        raise ValueError("%s: max_unmeasured must be from 0 to below 1 (got %r)" % (op, max_unmeasured))
    M, d = mean.shape
    n = None
    if normals is not None:
        n = np.asarray(normals, dtype=np.float64)
        if n.shape != mean.shape or not np.all(np.isfinite(n)):
            raise ValueError("%s: normals must be %s finite, like the shape" % (op, mean.shape))
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-300)
    meas = np.all(np.isfinite(y), axis=1)
    if np.any(np.abs(y[meas]) > 1e100):
        raise ValueError("%s: coordinates beyond 1e100 cannot be squared" % op)
    nv = model["n_components"]
    need = min(M, max(d + 1, 2 * nv + 3))                                            # all points are always enough: so it was learnt
    if meas.sum() < need:
        raise ValueError("%s: only %d measured points, %d needed" % (op, int(meas.sum()), need))
    frac = float(meas.mean())
    yal, rest, b, w = _fit(_par(model), y, meas, robust)
    factor, promise, text = _promise(model, f)
    lv, mo = _levels(model, f, frac)
    lv, mo = lv * factor, mo * factor
    lu, mu = _levels(model, min(10 * f, 0.5), frac)
    score, top, q, z2 = _score(model, rest, b, meas, lv, mo)
    doubt = _score(model, rest, b, meas, np.minimum(lu, lv), min(mu, mo))[0]
    beyond = _marks(model, q, lv)
    scores = b / np.sqrt(np.maximum(model["variance"], 1e-300)) if nv else np.zeros(0)
    if n is not None:
        signed = np.sum(rest * n, axis=1)
    elif model["normals"] is not None:
        signed = np.sum(rest * model["normals"], axis=1)
    else:
        signed = np.linalg.norm(rest, axis=1)
    signed = np.where(meas, signed, np.nan)
    why, kind, ratio, affine, also, verdict, notes = [], None, None, None, [], "ok", list(model["notes"])
    if score > 1:
        verdict = "defect"
        j = int(np.argmax(top / lv))
        if top[j] > lv[j]:
            kind = "local"
            at = int(np.nanargmax(q[j]))
            wide = model["limits"][j]["width"]
            why.append("%d points beyond the good variation, most at point %d%s (%.3g times the limit)"
                       % (len(beyond), at, " over %d neighbours" % wide if wide > 1 else "", top[j] / lv[j]))
        if nv and z2.max() > mo:
            j = int(np.argmax(z2))
            why.append("component %d is %.1f standard deviations out" % (j + 1, abs(scores[j])))
            also += ["variation"] if kind else []
            kind = kind or "variation"
        other = _other_order(_orders(y, mean), model["usual"]) if model["normals"] is not None and frac == 1 else None
        if other == "mirrored":
            kind, why = "mirrored", ["the part is a mirror image of the good ones (turned over?)"]
        elif other:
            verdict, kind = "unsure", None
            why = ["the points do not correspond to the model's: another %s fits far better; use good_shape_outline"
                   % {"start": "first point", "direction": "direction"}[other]]
        else:
            size = _whole(model, y, meas, lv, mo, score, "size")
            even = None if size and size[0] else _whole(model, y, meas, lv, mo, score, "global")
            whole = (size and size[0]) or (even and even[0])
            if whole and _one_place(model, q, lv, beyond):
                why.append("an even change of the whole part would explain it too, but only this place is off")
            elif size and size[0]:
                kind, ratio = "size", float(size[1][0, 0])
                why = ["the part is %.5g times the good size; at the good size it is no defect" % ratio]
            elif even and even[0]:
                kind, affine = "global", even[1]
                why = ["the whole part is stretched or sheared evenly, by up to %.3g %%, as no good part was; without that it is no "
                       "defect (affine)" % (100 * float(np.max(np.abs(np.linalg.eigvalsh(affine) - 1))))]
            elif size or even:                                                      # and something else besides
                if size and even and size[3] < 2 * even[3]:                          # the simpler one says as much
                    even = None
                left = _marks(model, (even or size)[2], lv)
                if len(left):
                    kind, beyond = "local", left
                    why = ["%d points beyond the good variation, though the whole part has changed too" % len(left)] + why[1:]
                if even:
                    affine = even[1]
                    also.append("global")
                    why.append("the whole part is stretched, sheared or of another size, by up to %.3g %% (affine); beyond has the points "
                               "without that" % (100 * float(np.max(np.abs(np.linalg.eigvalsh(affine) - 1)))))
                else:
                    ratio = float(size[1][0, 0])
                    also.append("size")
                    why.append("the part is %.5g times the good size as well; beyond has the points without that" % ratio)
    elif doubt > 1:
        verdict = "unsure"
        why.append("between the limit of doubt and the limit of a defect (%.3g of it)" % score)
    if frac < 1:
        blind = np.nonzero(_hidden(model, meas) > model["variance"])[0] + 1
        promise["promised"], promise["one_set_95"] = False, None
        text = ("a false-alarm rate of %.3g %% is not promised for a part with points missing: the good parts were counted with "
                "all points" % (100 * f))
        if len(blind):
            text += "; the points measured do not tell the size of component %s" % ", ".join(str(i) for i in blind)
    if model["suspects"] and verdict == "defect" and kind != "mirrored":
        r_all = _part_score(model["with_suspects"], y, f)[0]
        if r_all <= 1:
            verdict, kind, ratio, affine = "unsure", None, None, None
            why.append("it passes only if the set-aside good parts %s are good" % model["suspects"])
    if frac < 1:
        text2 = "%d of %d points were not measured" % (int((~meas).sum()), M)
        notes.append(text2)
        if verdict == "ok" and int((~meas).sum()) > share * M * (1 + 1e-12):
            verdict = "unsure"
            why.append(text2 + " (max_unmeasured allows %.3g)" % share)
    notes.append(text)
    depth = math.sqrt(lv[0]) * _wider(model, b) * model["point_sd"] * (1.0 if model["normals"] is not None else math.sqrt(d))
    if model["normals"] is not None:
        notes.append("only the distance across the outline is judged, at corners in both directions: a point that slid along a "
                     "smooth stretch is not reported")
    if depth.max() > 3 * np.median(depth):
        notes.append("not every place is seen equally well, because the good parts vary more at some: at point %d a single point "
                     "must be off by %.3g to be a defect, at the middle one of all points by %.3g (visible_depth)"
                     % (int(np.argmax(depth)), depth.max(), np.median(depth)))
    if kind == "variation":
        notes.append("if several parts are beyond the good range, the process may have changed: good_shape_drift")
    if robust and float(np.mean(w[meas] < 0.1)) > 0.3:
        notes.append("the fit set aside %.0f %% of the points: the part differs nearly everywhere"
                     % (100 * float(np.mean(w[meas] < 0.1))))
    return {"verdict": verdict, "ok": verdict == "ok", "score": score, "kind": kind,
            "kinds": ([kind] + [a for a in also if a != kind and kind in ("local", "variation")]) if kind else [], "size_ratio": ratio,
            "affine": affine, "why": why,
            "beyond": beyond, "rest": np.where(meas[:, None], rest, np.nan), "rest_across": signed, "q": q[0],
            "max_q": float(top[0]), "thresholds": {"defect": float(lv[0]), "unsure": float(min(lu[0], lv[0]))},
            "visible_depth": depth, "scores_sd": scores, "false_alarm": promise, "weights": np.where(meas, w, np.nan), "notes": notes}


def _whole(model, y, meas, lv, mo, score, kind):
    """Is the whole part changed in *kind* ("size", or "global": stretched and sheared evenly)?

    -> None, or (alone, matrix, q, score): alone is True when the part is no defect without the change, False when the change is a defect by
    itself but not the only one; q is what remains per width without it. The matrix is in the model's position."""
    par = _par(model)
    M, d = par["mean"].shape
    base = par["mean"] - par["mean"][meas].mean(0)
    if kind == "size":
        moves = [np.eye(d)]
    else:                                                                            # symmetric: a turn is no change
        moves = [np.eye(d)[[i]].T @ np.eye(d)[[j]] for i in range(d) for j in range(i, d)]
        moves = [m + m.T for m in moves]
        free = int(meas.sum()) * model["dims"] - d * (d + 1) // 2 - model["n_components"] - len(moves)
        if 2 * free < int(meas.sum()) * model["dims"]:                               # so few points fit any such change
            return None
    moves = [m for m in moves if np.linalg.norm(base @ m) > 1e-6 * np.linalg.norm(base)]  # a flat part cannot tell the rest
    size = [float(np.linalg.norm(base @ m)) for m in moves]                          # directions of length 1 like the components
    par["comps"] = np.concatenate([par["comps"]] + [(base @ m)[None] / s for m, s in zip(moves, size)], axis=0)
    # a component may itself be nearly the size: what both explain counts as size, as only that may be anything
    par["prior"] = np.append(float(np.median(model["point_sd"])) ** 2 / model["variance"], np.zeros(len(moves)))
    k, found = model["n_components"], None
    for settle in (0, 30):
        yal, _, b, w = _fit(par, y, meas, True, settle)
        change = np.eye(d) + sum(v / s * m for v, s, m in zip(b[k:], size, moves))
        if np.min(np.linalg.eigvalsh(change)) <= 0.1:
            continue
        good = yal @ np.linalg.inv(change)                                           # the part without the change
        _, rest, bg, _ = _fit(_par(model), good, meas, True, settle)
        # the points may have been taken where the unchanged part would have them: then they slid along the changed one
        slide = None
        if model["normals"] is not None:
            moved, nrm = base @ (change - np.eye(d)), model["normals"]
            slide = np.abs(moved[:, 1] * nrm[:, 0] - moved[:, 0] * nrm[:, 1])
        s, _, q, _ = _score(model, rest, bg, meas, lv, mo, slide)
        if s <= 1 and s <= 0.5 * score:
            return True, change, q, s
        clean = (par["mean"] + np.tensordot(bg, _par(model)["comps"], axes=1)) @ change
        _, rest, bc, _ = _fit(_par(model), np.where(meas[:, None], clean, np.nan), meas, True, settle)
        if _score(model, rest, bc, meas, lv, mo)[0] > 1 and float(np.mean(w[meas] < 0.1)) < 0.3 and (found is None or s < found[0]):
            found = s, change, q
    return None if found is None else (False,) + found[1:] + (found[0],)


def _one_place(model, q, lv, beyond):
    """Do all points beyond their limit lie in one short stretch of an outline, and is all the rest well within it?"""
    M = q.shape[1]
    if model["normals"] is None or not len(beyond):
        return False
    gaps = np.diff(np.r_[beyond, beyond[0] + M])
    if M - int(gaps.max()) > M // 6:
        return False
    away = np.ones(M, dtype=bool)
    away[(np.arange(-(M // 12), M - int(gaps.max()) + M // 12 + 1) + beyond[(int(np.argmax(gaps)) + 1) % len(beyond)]) % M] = False
    share = np.where(np.isnan(q), 0.0, q)[:, away] / lv[:, None]
    return bool(share.max() < 0.35)


def _marks(model, q, lv):
    """The points beyond their limit; a mean over neighbours says something new only where no point stands out."""
    over = np.where(np.isnan(q), 0.0, q) > lv[:, None]
    marked = over[0].copy()
    for j in range(1, len(over)):
        h = model["limits"][j]["width"] // 2
        near = np.any([np.roll(marked, k) for k in range(-h, h + 1)], axis=0)
        marked |= over[j] & ~near
    return np.nonzero(marked)[0]


def good_shape_calibrate(model, good_shapes, *, false_alarm=0.01):
    """Measure the false-alarm rate on good parts the model was not made from, and let them count for the limits.

    Returns the model with these parts added to what the limits are counted on, and ``calibration``: ``n``, ``false_alarms``
    (parts called a defect by the model as it was), ``unsure``, ``over_limit`` (score over 1, a defect or not), ``rate``, ``rate_95`` (Wilson interval), ``agrees`` (False when there were more than the asked
    rate explains; the limits are then raised to the level these parts support). The new model's rate is not
    measured by the same parts: use others for that.
    """
    op = "good_shape_calibrate"
    model = _model(model, op)
    f = _rate(false_alarm, op)
    g = np.asarray(good_shapes, dtype=np.float64)
    if g.ndim != 3 or g.shape[1:] != model["mean"].shape or len(g) < 5 or not np.all(np.isfinite(g)):
        raise ValueError("%s: good_shapes must be 5 or more complete shapes like the model's" % op)
    got = [good_shape_inspect(model, s, false_alarm=f) for s in g]
    wrong = [i for i, r in enumerate(got) if any("do not correspond" in t for t in r["why"]) or r["kind"] == "mirrored"]
    if wrong:
        raise ValueError("%s: shapes %s do not correspond to the model; use good_shape_outline" % (op, wrong[:10]))
    k, n = sum(r["verdict"] == "defect" for r in got), len(got)
    beyond = sum(r["score"] > 1 for r in got)
    lv, mo = _levels(model, f)
    rows = [_part_score(model, s, f) for s in g]
    new = dict(model)
    new["held_tops"] = np.concatenate([model["held_tops"], np.array([r[1] for r in rows])])
    new["held_modes"] = np.concatenate([model["held_modes"], np.array([r[3].max() if r[3].size else 0.0 for r in rows])])
    new["calibrated_on"] = int(model["calibrated_on"]) + n
    agrees = _binom_sf(k, n, f) >= 0.02
    notes = [t for t in model["notes"] if not t.startswith("calibration:")]
    if not agrees:
        # raise all limits so that no more of these parts are beyond them than the asked rate explains
        s = np.sort([r[0] for r in rows])
        allowed = next(j for j in range(n + 1) if _binom_sf(j + 1, n, f) < 0.5)
        up = max(float(s[n - 1 - allowed]), 1.0)
        new["limits"] = [dict(li, s2=li["s2"] * up) for li in model["limits"]]
        new["mode_limit"] = dict(model["mode_limit"], s2=model["mode_limit"]["s2"] * up)
        new["held_modes"], new["loo_modes"] = new["held_modes"] / up, model["loo_modes"] / up
        notes.append("calibration: %d of %d good parts were beyond the limit, more than the asked %.3g %% explains; the "
                     "limits were raised by %.3g (in squares)" % (k, n, 100 * f, up))
    new["notes"] = notes
    z = 1.959963984540054
    ph = k / n
    centre, half = (ph + z * z / (2 * n)) / (1 + z * z / n), \
        z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    if beyond > k:
        notes.append("calibration: %d of %d good parts were beyond the limit of the model without the set-aside good parts and so "
                     "unsure, not a defect; if they are good, learn again with suspects='keep'" % (beyond - k, n))
    new["calibration"] = {"n": n, "false_alarms": k, "unsure": sum(r["verdict"] == "unsure" for r in got), "over_limit": beyond, "rate": ph, "rate_95": (max(0.0, centre - half), min(1.0, centre + half)),
                          "asked": f, "agrees": agrees}
    return new


def _swapped(pairs):
    """For each (new, old): how often a mean as large as that of *new* comes from *n* parts drawn from both together."""
    n, N = len(pairs[0][0]), len(pairs[0][1])
    pool = np.stack([np.concatenate(p) for p in pairs], axis=1)
    seen = pool[:n].sum(0) * (1 - 1e-12)
    if math.comb(N + n, n) <= _SWAPS:
        idx = np.array(list(combinations(range(N + n), n)))
        return [float(v) for v in np.mean(pool[idx].sum(1) >= seen, axis=0)]
    rng, hits, step = np.random.default_rng(0), np.ones(len(pairs)), 10000
    for _ in range(_SWAPS // step):
        idx = np.argpartition(rng.random((step, N + n)), n, axis=1)[:, :n]
        hits += np.sum(pool[idx].sum(1) >= seen, axis=0)
    return [float(v) for v in hits / (_SWAPS + 1)]


def good_shape_drift(model, recent_shapes, *, false_alarm=0.01, looks=1):
    """Has the process changed? Whether a batch of recent parts varies more than the good parts did, though each may pass.

    Pass a batch of shapes with points in the same correspondence as the model's training shapes.
    モデルの学習形状と点の対応が揃った形状をまとめて渡す。

    For each component the mean of the squared scores is compared with that of the left-out good parts, and what the
    components leave with theirs (by ranks). The chance is counted by dealing the parts of both groups anew (permutation test), so
    it holds for any distribution, rare variation included. ``false_alarm`` holds for ``looks`` batches together: with
    ``looks=1`` every batch looked at has its own chance, and after 100 batches at 1 % a false alarm is likelier than not
    (63 %). To watch part after part without end, give the ``score`` of :func:`good_shape_inspect` to ``drift_baseline`` and
    ``drift_monitor``, which are asked for the number of parts between false alarms.

    Returns a table: ``changed``, ``component_ratio`` (variance now over then, about their own means), ``component_shift`` (of the
    mean, in standard deviations of the good parts), ``component_moment`` (mean square now over then: shift and spread), ``component_p`` (of that), ``rest_ratio``, ``rest_p``,
    ``p`` (of the batch, all tests together), ``false_alarm`` (``asked``, ``looks``, ``promised``, ``why`` not), ``defects``, ``n``, ``notes``.
    """
    op = "good_shape_drift"
    model = _model(model, op)
    f = _rate(false_alarm, op)
    if int(looks) != looks or looks < 1:
        raise ValueError("%s: looks must be a whole number, 1 or more (got %r)" % (op, looks))
    g = np.asarray(recent_shapes, dtype=np.float64)
    if g.ndim != 3 or g.shape[1:] != model["mean"].shape or len(g) < 5:
        raise ValueError("%s: recent_shapes must be 5 or more shapes like the model's" % op)
    res = [good_shape_inspect(model, s, false_alarm=f, max_unmeasured=0.5) for s in g]
    n, N, nv = len(res), model["n_parts"], model["n_components"]
    ratio, shift, moment, pairs, notes = [], [], [], [], []
    for j in range(nv):
        then = max(float(np.mean(model["loo_scores2"][:, j])), 1.0)              # under 1 by chance only
        s = np.array([x["scores_sd"][j] for x in res])
        moment.append(float(np.mean(s ** 2)) / then)                                    # what is tested: shift and spread together
        ratio.append(float(np.var(s, ddof=1)) / then)
        shift.append(float(np.mean(s)) / math.sqrt(then))
        old = model["loo_scores2"][:, j] * then / max(float(np.mean(model["loo_scores2"][:, j])), 1e-300)
        pairs.append((np.array([x["scores_sd"][j] ** 2 for x in res]), old))
    now, then = np.array([np.nanmean(x["q"]) for x in res]), model["loo_typical"]
    both = np.concatenate([now, then])
    rank = np.sum(both[:, None] > both[None], axis=1) + 0.5 * np.sum(both[:, None] == both[None], axis=1)
    *ps, rest_p = _swapped(pairs + [(rank[:n], rank[n:])])
    rest_ratio = float(np.median(now) / max(float(np.median(then)), 1e-300))
    p = min(1.0, (nv + 1) * min(ps + [rest_p]))
    changed = p < f / looks
    if changed:
        for j in range(nv):
            if (nv + 1) * ps[j] < f / looks:
                notes.append("component %d: the mean has moved by %.2g standard deviations of the good parts, and the variance about it is "
                             "%.2g times theirs; the two together are %.2g times what they were (p %.2g)"
                             % (j + 1, shift[j], ratio[j], moment[j], ps[j]))
        if (nv + 1) * rest_p < f / looks:
            notes.append("what the components leave is %.2g times that of the good parts (p %.2g)" % (rest_ratio, rest_p))
        notes.append("the process seems to have changed: learn again only when the change is understood and accepted")
    elif (nv + 1) / min(math.comb(N + n, n), _SWAPS + 1) >= f / looks:
        notes.append("so few parts and so many looks cannot show a change at this rate, however large it is: take larger batches")
    why = ("good parts were set aside" if model["suspects"] else "the good parts are the same to the last digits" if model["same"]
           else "points are missing" if not np.all(np.isfinite(g)) else None)
    if why:
        notes.append("the false-alarm rate is not promised: %s" % why)
    elif looks == 1:
        notes.append("%.3g %% is the chance of a false alarm in this one batch; batch after batch it adds up (looks=)" % (100 * f))
    return {"changed": bool(changed), "component_ratio": ratio, "component_shift": shift, "component_moment": moment,
            "component_p": ps, "rest_ratio": rest_ratio, "rest_p": rest_p,
            "p": p, "false_alarm": {"asked": f, "looks": int(looks), "promised": why is None, "why": why}, "defects": int(sum(x["verdict"] == "defect" for x in res)), "n": n, "notes": notes}
