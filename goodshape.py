"""A model of how good parts vary in shape, and inspection against it: where and by how much a new part goes beyond
the good variation, at a false-alarm rate that is stated and can be measured on other good parts.

``good_shape_model(shapes, *, n_components="cv", ...)``: ``shapes`` are N good parts, ``(N, M, 2)`` outlines or
``(N, M, 3)`` point sets with the points in correspondence. They are aligned (rotation and translation, not size,
so a part that is only larger stays visible) and described as a mean plus principal components; their number is
chosen by leave-one-out cross-validation (the fewest that predict a good part the model has not seen within one standard
error, or 1 %, of the best). The
spread of what is left at each point is taken from the other parts only (each part left out in turn), pooled
towards the typical spread (``prior_df`` parts' worth), so with few good parts one lucky point does not get a
narrow band.

The threshold. Per point the rest over its spread, ``q = |r|^2 / (d s^2)`` (for a closed outline only the part across
it, ``(r . n)^2 / s^2``, so points that slide along the outline do not count), is taken as following an F
distribution (d, nu) (Gaussian rest, spread estimated with nu degrees of freedom), and the largest q of a part as
the largest of ``M_eff`` independent such values; ``M_eff`` is set so that the left-out good parts' largest q come
out as they did (their median). The threshold for ``false_alarm`` per part follows. Below 20 good parts the result
says that the rate is a model's (with 10 parts the rate on other good parts ranged from 0 to 20 % for 1 % asked,
because a component's direction and size are learnt from too few); below 5 it is refused. :func:`good_shape_calibrate` measures the rate on good
parts the model was not made from and refits ``M_eff`` with them.

``good_shape_inspect(model, shape, *, false_alarm=0.01)``: the part is aligned and fitted robustly (Tukey weights,
so a defect does not pull the fit to itself) and split into what the good variation explains and the rest. Returns
the rest per point (signed along the outward normal for a closed outline, or along ``normals`` given for points),
``q`` per point, each component's score in standard deviations, the points beyond the threshold, and ``decision``
ok / unsure / defect with ``kind``: ``local`` (some points beyond), ``size`` (the part differs only in size: a
change of scale fitted with the components takes it under the unsure threshold, or under the defect threshold
while halving its largest q; with the ratio), ``variation`` (a component far outside the
good parts' range). Points given as NaN are not measured and are left out. With components, half of ``false_alarm`` goes to the points and half
to the components (each component's score against an F(1, N - 1), the components shared by Bonferroni).

``good_shape_drift(model, recent_shapes)``: whether a batch of recent parts varies more than the good parts did (the
process changed), even when each part passes on its own.

Not the same as ``shapestats`` (its model, without the left-out spread, the threshold or the decision), ``varmodel``
(images, pixel by pixel) or the Mahalanobis-Taguchi ops (a table of features).
"""
from __future__ import annotations

import math

import numpy as np


def _family(shapes, op):
    x = np.asarray(shapes, dtype=np.float64)
    if x.ndim != 3 or x.shape[2] not in (2, 3) or x.shape[1] < 3:
        raise ValueError("%s: shapes must be (N, M, 2) outlines or (N, M, 3) point sets, M 3 or more (got %s)"
                         % (op, x.shape))
    if not np.all(np.isfinite(x)):
        raise ValueError("%s: the good shapes must be finite" % op)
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
    ref = x[0]
    w = np.ones(x.shape[1])
    for _ in range(100):
        cur = np.stack([_wprocrustes(s, ref, w) for s in x])
        new = _wprocrustes(cur.mean(0), x[0], w)
        done = np.sqrt(np.mean(np.sum((new - ref) ** 2, axis=1))) < 1e-12 * (1 + np.abs(ref).max())
        ref = new
        if done:
            break
    return np.stack([_wprocrustes(s, ref, w) for s in x])


def _pca(flat, k):
    mean = flat.mean(0)
    _, s, vt = np.linalg.svd(flat - mean, full_matrices=False)
    return mean, vt[:k], (s ** 2 / max(flat.shape[0] - 1, 1))[:k]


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


def _m_eff(qmax, d, nu, m_points):
    """Independent points that make the median largest q what it was: (1 - sf(median))^M = 1/2."""
    p = _f_sf(float(np.median(qmax)), d, nu)
    if not 0 < p < 1:
        return float(m_points)
    return float(min(max(math.log(0.5) / math.log1p(-p), 1.0), m_points))


def _threshold(model, f, frac=1.0):
    """q with P(the largest of M_eff * frac values > q) = f."""
    m = max(model["m_eff"] * frac, 1.0)
    p = -math.expm1(math.log1p(-f) / m)
    return _f_isf(p, model["dims"], model["nu"])


def _normals_outline(shape):
    """Outward unit normals of a closed outline (M, 2), ordered either way."""
    nxt, prv = np.roll(shape, -1, axis=0), np.roll(shape, 1, axis=0)
    t = nxt - prv
    n = np.column_stack([t[:, 1], -t[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-300)
    area2 = np.sum(shape[:, 0] * nxt[:, 1] - nxt[:, 0] * shape[:, 1])
    return n if area2 > 0 else -n


def _q_raw(rest, nrm):
    """(..., M, d) rest -> per point the mean square to compare with the spread: across the outline (along the
    normal) for a closed outline, so sliding along it does not count; per axis otherwise."""
    if nrm is not None:
        return np.sum(rest * nrm, axis=-1) ** 2
    return np.sum(rest ** 2, axis=-1) / rest.shape[-1]


def _fit_scores(dev, comps, nrm, w):
    """Weighted least-squares scores of *comps* (k, M, d) for *dev* (M, d): across the outline only when *nrm*."""
    k = comps.shape[0]
    if nrm is not None:
        A = np.einsum("kmd,md->mk", comps, nrm)
        y = np.sum(dev * nrm, axis=1)
        sw = np.sqrt(w)
    else:
        A = comps.reshape(k, -1).T
        y = dev.ravel()
        sw = np.repeat(np.sqrt(w), dev.shape[1])
    x, *_ = np.linalg.lstsq(A * sw[:, None], y * sw, rcond=None)
    return x


def _refine_across(yal, target, nrm, w, iters=5):
    """Small turn and shift of an aligned outline that bring it onto *target* across the outline (point to line),
    so points sliding along the outline do not turn it."""
    ok = w > 0
    out = yal.copy()
    for _ in range(iters):
        c = out[ok].mean(0)
        p = out[ok] - c
        e = np.sum((out[ok] - target[ok]) * nrm[ok], axis=1)
        J = np.column_stack([-p[:, 1] * nrm[ok, 0] + p[:, 0] * nrm[ok, 1], nrm[ok]])
        sw = np.sqrt(w[ok])
        x, *_ = np.linalg.lstsq(J * sw[:, None], -e * sw, rcond=None)
        th = float(x[0])
        R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
        out[ok] = (out[ok] - c) @ R.T + c + x[1:]
        if abs(th) < 1e-12 and np.linalg.norm(x[1:]) < 1e-12:
            break
    return out


def good_shape_model(shapes, *, n_components="cv", max_components=None, prior_df=5, closed=None):
    """Learn the good variation of *shapes* -> dict for :func:`good_shape_inspect` (see the module).

    ``n_components``: ``"cv"`` (default, leave-one-out) or a number. ``max_components``: the most ``"cv"`` tries
    (default N - 3). ``prior_df``: how many parts' worth the typical spread counts at each point (default 5).
    ``closed``: an outline (``(N, M, 2)``) is a closed curve, so its rest can be signed outwards (default True for
    outlines). Returns ``mean``, ``components``, ``variance``, ``n_components``, ``cv_rms`` (left-out RMS of the
    rest per number of components, scaled by D / (D - k) for the k values that fitting the scores takes; D = M, or
    M d for points), ``point_sd`` (the spread per point and axis), ``loo_max_q`` (each good part's
    largest q, left out), ``m_eff``, ``nu``, ``dims``, ``closed``, ``n_parts``, ``notes`` and ``checked``.
    """
    op = "good_shape_model"
    x = _family(shapes, op)
    N, M, d = x.shape
    if N < 10:
        raise ValueError("%s: %d good parts are too few to tell their variation from noise (10 at least, 20 or more "
                         "advised)" % (op, N))
    d0 = float(prior_df)
    if not d0 >= 0:
        raise ValueError("%s: prior_df must be 0 or more (got %r)" % (op, prior_df))
    if closed is None:
        closed = d == 2
    al = _gpa(x)
    flat = al.reshape(N, -1)
    kmax = N - 3 if max_components is None else int(max_components)
    kmax = max(0, min(kmax, N - 3, flat.shape[1]))
    across = bool(closed) and d == 2
    nrm = _normals_outline(al.mean(0)) if across else None
    dq = 1 if across else d                                              # values per point in q
    loo = np.zeros((kmax + 1, N, M * d))
    ones = np.ones(M)
    for i in range(N):
        mean_i, comps_i, _ = _pca(np.delete(flat, i, axis=0), kmax)
        y = flat[i] - mean_i
        for k in range(kmax + 1):
            c = comps_i[:k]
            if k == 0:
                loo[k, i] = y
            elif across:                                                 # scores fitted as inspection fits them
                bk = _fit_scores(y.reshape(M, d), c.reshape(k, M, d), nrm, ones)
                loo[k, i] = y - bk @ c
            else:
                loo[k, i] = y - (c @ y) @ c
    # fitting a left-out part's scores takes k of its values: correct for it (else noise components always seem
    # to help)
    D = M * dq
    corr = D / np.maximum(D - np.arange(kmax + 1), 1)
    per = np.array([_q_raw(loo[k].reshape(N, M, d), nrm).mean(axis=1) for k in range(kmax + 1)]) * corr[:, None]
    cv = np.sqrt(per.mean(axis=1))
    if n_components == "cv":
        # the fewest components within one standard error of the best (past the real variation the curve is flat
        # noise), and within 1 % of it
        kb = int(np.argmin(cv))
        se = float(np.std(per[kb], ddof=1) / math.sqrt(N))
        lim = max(cv[kb] ** 2 + se, (cv[kb] * 1.01) ** 2)
        k = int(np.nonzero(cv ** 2 <= lim)[0][0])
    else:
        k = int(n_components)
        if not 0 <= k <= kmax:
            raise ValueError("%s: n_components must be from 0 to %d, or 'cv' (got %r)" % (op, kmax, n_components))
    mean, comps, var = _pca(flat, k)
    rest = loo[k].reshape(N, M, d)
    r2 = _q_raw(rest, nrm)                                               # (N, M)
    typical = float(np.median(r2.mean(0)))
    # each part's q against the spread of the other parts only
    tot = r2.sum(0)
    qmax = np.empty(N)
    for i in range(N):
        v_i = ((tot - r2[i]) + d0 * typical) / ((N - 1) + d0)
        qmax[i] = float(np.max(r2[i] / np.maximum(v_i, 1e-300)))
    v = (tot + d0 * typical) / (N + d0)
    med_q = float(np.median([np.median(r2[i] / np.maximum(((tot - r2[i]) + d0 * typical) / ((N - 1) + d0), 1e-300))
                             for i in range(N)]))
    nu = float((N - 1 - k) * dq + d0 * dq)
    m_eff = _m_eff(qmax, dq, nu, M)
    notes = []
    # the good parts' largest rests against what the model expects of them: heavier tails mean more false alarms
    pred_hi = _f_isf(-math.expm1(math.log(1 - 1 / (N + 1)) / m_eff), dq, nu)
    pred_med = _f_isf(-math.expm1(math.log(0.5) / m_eff), dq, nu)
    obs = float(np.max(qmax)) / max(float(np.median(qmax)), 1e-300)
    if obs > 1.5 * pred_hi / pred_med:
        notes.append("the good parts' largest rests spread more than Gaussian noise allows (largest over median %.2g, "
                     "expected about %.2g): heavy tails, outliers or a part unlike the others; expect more false "
                     "alarms than asked" % (obs, pred_hi / pred_med))
    if N < 20:
        notes.append("%d good parts: the false-alarm rate rests on a model (F distribution, %.0f independent points) "
                     "fitted to %d values; measure it on other good parts with good_shape_calibrate" % (N, m_eff, N))
    if k == 0:
        notes.append("no component predicts a part left out better than the mean: the good parts differ only by "
                     "noise, or by too little to learn from %d of them" % N)
    return {"mean": mean.reshape(M, d), "components": comps, "variance": var, "n_components": k, "cv_rms": cv,
            "point_sd": np.sqrt(v), "loo_max_q": qmax, "m_eff": m_eff, "nu": nu, "dims": dq, "closed": bool(closed),
            "normals": nrm, "loo_median_q": med_q,
            "n_parts": N, "notes": notes, "calibrated_on": 0,
            "checked": ["%d good parts, %d points in %d-D, %d components by %s, prior %g parts"
                        % (N, M, d, k, "leave-one-out" if n_components == "cv" else "choice", d0)]}


def _model(model, op):
    need = ("mean", "components", "variance", "point_sd", "m_eff", "nu", "dims")
    if not isinstance(model, dict) or any(k not in model for k in need):
        raise ValueError("%s: model must come from good_shape_model" % op)


def good_shape_inspect(model, shape, *, false_alarm=0.01, normals=None, robust=True):
    """Inspect *shape* against the good variation in *model* -> dict (see the module).

    Returns ``rest`` (M, d) and ``rest_mm`` (signed along the outward normal or ``normals``; the length otherwise;
    NaN where not measured), ``q`` per point, ``max_q``, ``thresholds`` (``defect``, ``unsure``), ``beyond`` (points
    above the defect threshold), ``scores_sd``, ``decision``, ``kind``, ``size_ratio`` (when ``kind`` is ``size``),
    ``why``, ``weights``, ``notes`` and ``checked``.
    """
    op = "good_shape_inspect"
    _model(model, op)
    mean = np.asarray(model["mean"])
    y = np.asarray(shape, dtype=np.float64)
    if y.shape != mean.shape:
        raise ValueError("%s: shape must be %s like the model's (got %s)" % (op, mean.shape, y.shape))
    f = float(false_alarm)
    if not 1e-6 <= f <= 0.1:
        raise ValueError("%s: false_alarm must be from 1e-6 to 0.1 per part (got %r)" % (op, false_alarm))
    meas = np.all(np.isfinite(y), axis=1)
    M, d = mean.shape
    if meas.sum() < max(3, d + 1):
        raise ValueError("%s: fewer than %d measured points" % (op, max(3, d + 1)))
    comps = np.asarray(model["components"]).reshape(-1, M, d)
    nrm = model.get("normals")
    var = np.asarray(model["variance"])
    sd = np.asarray(model["point_sd"])
    w = meas.astype(float)
    yi = np.where(meas[:, None], y, 0.0)
    nv = len(var)
    b = np.zeros(nv)
    for it in range(12 if robust else 1):
        target = mean + np.tensordot(b, comps, axes=1) if nv else mean
        yal = np.full_like(y, np.nan)
        yal[meas] = _wprocrustes(yi[meas], target[meas], np.maximum(w[meas], 1e-6))
        if nrm is not None:
            yal = _refine_across(yal, target, nrm, np.where(meas, w, 0.0))
        dev = np.where(meas[:, None], yal - mean, 0.0)
        if nv:
            b = _fit_scores(dev, comps, nrm, w)
        rest = dev - (np.tensordot(b, comps, axes=1) if nv else 0.0)
        q = _q_raw(rest[None], nrm)[0] / np.maximum(sd ** 2, 1e-300)
        if not robust:
            break
        u = np.sqrt(q) / 4.685
        w_new = np.where(meas, np.where(u < 1, (1 - u * u) ** 2, 0.0), 0.0)
        if np.allclose(w_new, w, atol=1e-6):
            break
        w = np.where(meas, np.maximum(w_new, 1e-6), 0.0)
    q = np.where(meas, q, np.nan)
    frac = float(meas.mean())
    nv = len(var)
    f_pt = f / 2 if nv else f                     # half for the points, half for the components (when any)
    t_def = _threshold(model, f_pt, frac)
    t_uns = _threshold(model, min(10 * f_pt, 0.5), frac)
    qmax = float(np.nanmax(q))
    scores = b / np.sqrt(np.maximum(var, 1e-300)) if len(var) else np.zeros(0)
    t_mode = math.sqrt(_f_isf(-math.expm1(math.log1p(-f / 2) / max(nv, 1)), 1, max(model["n_parts"] - 1, 1))) \
        if nv else float("inf")
    # signed rest
    if normals is not None:
        n = np.asarray(normals, dtype=np.float64)
        if n.shape != mean.shape:
            raise ValueError("%s: normals must be %s like the shape" % (op, mean.shape))
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-300)
        signed = np.sum(rest * n, axis=1)
    elif d == 2 and model.get("closed", True):
        signed = np.sum(rest * _normals_outline(mean), axis=1)
    else:
        signed = np.linalg.norm(rest, axis=1)
    signed = np.where(meas, signed, np.nan)
    why, kind, ratio = [], None, None
    beyond = np.nonzero(np.where(meas, q, -1) > t_def)[0]
    if qmax > t_def:
        kind = "local"
        why.append("%d points beyond the band (largest q %.3g, threshold %.3g)" % (len(beyond), qmax, t_def))
    if nv and np.max(np.abs(scores)) > t_mode:
        j = int(np.argmax(np.abs(scores)))
        why.append("component %d is %.1f standard deviations out (threshold %.1f)" % (j + 1, abs(scores[j]), t_mode))
        kind = kind or "variation"
    if kind is not None:
        # only the size? fit a change of scale about the mean's centre together with the components, and look again
        dev = np.where(meas[:, None], yal - mean, 0.0)
        size_dir = mean - mean[meas].mean(0)
        both = np.concatenate([comps, size_dir[None]], axis=0) if nv else size_dir[None]
        w2 = meas.astype(float)
        tgt = mean
        for _ in range(8):                         # its own robust fit: the first one set the size change aside
            yal2 = np.full_like(y, np.nan)
            yal2[meas] = _wprocrustes(yi[meas], tgt[meas], np.maximum(w2[meas], 1e-6))
            if nrm is not None:
                yal2 = _refine_across(yal2, tgt, nrm, np.where(meas, w2, 0.0))
            dev2 = np.where(meas[:, None], yal2 - mean, 0.0)
            x2 = _fit_scores(dev2, both, nrm, w2)
            b2_, c2_ = x2[:nv], float(x2[nv])
            tgt = mean + c2_ * size_dir + (np.tensordot(b2_, comps, axes=1) if nv else 0.0)
            rest2 = dev2 - (np.tensordot(b2_, comps, axes=1) if nv else 0.0) - c2_ * size_dir
            q2a = _q_raw(rest2[None], nrm)[0] / np.maximum(sd ** 2, 1e-300)
            u2 = np.sqrt(q2a) / 4.685
            w2 = np.where(meas, np.maximum(np.where(u2 < 1, (1 - u2 * u2) ** 2, 0.0), 1e-6), 0.0)
        b2, c2 = b2_, c2_
        q2 = q2a[meas]
        s2 = b2 / np.sqrt(np.maximum(var, 1e-300)) if nv else np.zeros(0)
        q2m = float(np.max(q2))
        if (q2m <= t_uns or (q2m <= t_def and q2m <= 0.5 * qmax)) and (not nv or np.max(np.abs(s2)) <= t_mode):
            kind, ratio = "size", 1.0 + c2
            why = ["the part is %.5g times the good size; at the good size it is no defect (largest q %.3g)"
                   % (ratio, float(np.max(q2)))]
    if why:
        decision = "defect"
    elif qmax > t_uns:
        decision = "unsure"
        why.append("largest q %.3g, between %.3g and %.3g" % (qmax, t_uns, t_def))
    else:
        decision = "ok"
    notes = list(model.get("notes", []))
    if decision == "defect" and kind == "variation":
        notes.append("a part beyond the good range in its overall shape: if several parts are, the process may have "
                     "changed; check a batch with good_shape_drift")
    if frac < 1:
        notes.append("%d of %d points not measured; the threshold counts only the measured ones"
                     % (int((~meas).sum()), M))
    if robust and float(np.mean(w[meas] < 0.1)) > 0.3:
        notes.append("the robust fit set aside %.0f %% of the points: the part differs nearly everywhere"
                     % (100 * float(np.mean(w[meas] < 0.1))))
    return {"rest": np.where(meas[:, None], rest, np.nan), "rest_mm": signed, "q": q, "max_q": qmax,
            "thresholds": {"defect": t_def, "unsure": t_uns}, "beyond": beyond, "scores_sd": scores,
            "decision": decision, "kind": kind if decision == "defect" else None, "size_ratio": ratio,
            "why": why, "weights": np.where(meas, w, np.nan), "notes": notes,
            "checked": ["%s fit, %d components, threshold for %g false alarms per part (M_eff %.1f%s)"
                        % ("robust" if robust else "least-squares", len(var), f, model["m_eff"],
                           ", calibrated on %d good parts" % model["calibrated_on"] if model.get("calibrated_on")
                           else "")]}


def good_shape_calibrate(model, good_shapes, *, false_alarm=0.01):
    """Measure the false-alarm rate on good parts the model was not made from, and refit ``M_eff`` with them ->
    ``(model, report)``. ``report``: ``false_alarms`` and ``n`` at the model's threshold before, the rate with a
    95 % interval (Wilson), ``m_eff`` before and after, and ``rate_after`` on the same parts (not an independent
    check: use other good parts for that)."""
    op = "good_shape_calibrate"
    _model(model, op)
    g = np.asarray(good_shapes, dtype=np.float64)
    if g.ndim != 3 or g.shape[1:] != np.shape(model["mean"]) or len(g) < 5:
        raise ValueError("%s: good_shapes must be 5 or more shapes like the model's" % op)
    qm = np.array([good_shape_inspect(model, s, false_alarm=false_alarm)["max_q"] for s in g])
    t = _threshold(model, false_alarm)
    k, n = int(np.sum(qm > t)), len(qm)
    z = 1.959963984540054
    ph = k / n
    centre = (ph + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    new = dict(model)
    allq = np.concatenate([np.asarray(model["loo_max_q"]), qm])
    new["m_eff"] = _m_eff(allq, model["dims"], model["nu"], np.shape(model["mean"])[0])
    new["calibrated_on"] = int(model.get("calibrated_on", 0)) + n
    new["notes"] = [t_ for t_ in model.get("notes", []) if "rests on a model" not in t_]
    t2 = _threshold(new, false_alarm)
    return new, {"false_alarms": k, "n": n, "rate": ph, "rate_95": (max(0.0, centre - half), min(1.0, centre + half)),
                 "m_eff_before": model["m_eff"], "m_eff_after": new["m_eff"],
                 "rate_after": float(np.mean(qm > t2))}


def good_shape_drift(model, recent_shapes, *, false_alarm=0.01):
    """Has the process changed? Compare how a batch of recent parts varies with how the good parts did -> dict.

    Each recent part is inspected; for each component the mean of its squared score (in the good parts' standard
    deviations) is tested against an F distribution (n recent, N - 1 good), and the parts' typical rest (median q)
    against the good parts' (left out). ``false_alarm`` is shared among the tests. Returns ``changed`` (bool),
    ``component_ratio`` (variance now over then, per component) with ``component_p``, ``rest_ratio`` with
    ``rest_p`` (a sign test of the parts' median q against the good parts' median), ``defects`` (how many recent
    parts were defects) and ``notes``. Single parts beyond the good range are found by :func:`good_shape_inspect`;
    this finds a batch that is wider than the good parts though each part may pass.
    """
    op = "good_shape_drift"
    _model(model, op)
    g = np.asarray(recent_shapes, dtype=np.float64)
    if g.ndim != 3 or g.shape[1:] != np.shape(model["mean"]) or len(g) < 5:
        raise ValueError("%s: recent_shapes must be 5 or more shapes like the model's" % op)
    f = float(false_alarm)
    if not 1e-6 <= f <= 0.1:
        raise ValueError("%s: false_alarm must be from 1e-6 to 0.1 (got %r)" % (op, false_alarm))
    res = [good_shape_inspect(model, s_, false_alarm=f) for s_ in g]
    n = len(res)
    N = int(model["n_parts"])
    nv = len(model["variance"])
    tests = nv + 1
    f_each = f / tests
    ratios, ps, notes = [], [], []
    for j in range(nv):
        r = float(np.mean([x["scores_sd"][j] ** 2 for x in res]))
        p = _f_sf(r, n, max(N - 1, 1))
        ratios.append(r)
        ps.append(p)
    med = np.array([np.nanmedian(x["q"]) for x in res])
    base = float(model.get("loo_median_q", np.nan))
    above = int(np.sum(med > base))
    # one-sided sign test: P(at least `above` of n above the median) for a fair coin
    rest_p = float(sum(math.comb(n, k) for k in range(above, n + 1)) / 2 ** n)
    rest_ratio = float(np.median(med) / base) if base > 0 else float("nan")
    changed_c = [j for j in range(nv) if ps[j] < f_each]
    changed = bool(changed_c) or rest_p < f_each
    for j in changed_c:
        notes.append("component %d varies %.2g times as much (variance) as in the good parts (p %.2g)"
                     % (j + 1, ratios[j], ps[j]))
    if rest_p < f_each:
        notes.append("what the components leave is %.2g times the good parts' (typical q; %d of %d parts above their "
                     "median, p %.2g)" % (rest_ratio, above, n, rest_p))
    if changed:
        notes.append("the process seems to have changed: relearn from new good parts only once the change is "
                     "understood and accepted")
    return {"changed": changed, "component_ratio": ratios, "component_p": ps, "rest_ratio": rest_ratio,
            "rest_p": rest_p, "defects": int(sum(x["decision"] == "defect" for x in res)), "n": n, "notes": notes}
