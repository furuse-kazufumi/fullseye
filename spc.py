# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Statistical process control — control charts, capability, multivariate T² (numpy + scipy only).

Machine vision earns its keep on a production line by *measuring*: a dimension, a
defect count, an intensity, a registration error. This library has a deep bench of
operators that produce such measurements (:mod:`measure1d` / :mod:`shapestat` /
:mod:`imgmetrics` / :mod:`blob`), but nothing that answers the question the line
actually asks of them — *is this process in control, and is it capable?* That is
statistical process control, and it is a small set of closed-form operators, each
with an exact identity to check it against rather than a fitted model.

Four operators, in the order a line uses them:

  * **chart** — :func:`spc_xbar_r`: the Shewhart Xbar-R chart. Given subgroups of
    ``n`` measurements each (``2 <= n <= 10``), the centre lines are the grand mean
    and the mean range, and the limits are ``Xbarbar +- A2*Rbar`` and
    ``(D3*Rbar, D4*Rbar)`` with the ISO 8258 / ASTM constants for that ``n``. Range
    estimates spread without assuming a model for it, which is why the classical
    chart uses it for small subgroups.
  * **change** — :func:`spc_cusum`: the tabular CUSUM for individual measurements.
    ``C+_i = max(0, C+_{i-1} + (x_i - target) - k)`` and the mirror ``C-``, alarming
    when either exceeds ``h``. It detects a sustained small shift far sooner than a
    Shewhart chart, at the cost of reacting slowly to a large spike — the explicit
    trade the reference model makes.
  * **capability** — :func:`spc_capability`: ``Cp = (USL-LSL)/(6 sigma)`` and
    ``Cpk = min(USL-mu, mu-LSL)/(3 sigma)``. Cp is what the spread *could* deliver
    if centred; Cpk is what the current centring *does* deliver. Reporting Cp alone
    hides an off-centre process, so both are returned and ``Cpk <= Cp`` always.
  * **multivariate** — :func:`spc_hotelling_t2`: when several measurements move
    together, charting them one at a time both misses joint drift and inflates the
    false-alarm rate. Hotelling's ``T^2 = (x-mu)' S^-1 (x-mu)`` charts them jointly
    against the control limit of its phase (Beta in phase I, chi-square for known
    parameters), so correlated features are judged as one.

Measured — the closed-form identities the tests are built on
(``tests/test_spc.py``):

    quantity                                  analytic / measured
    Xbar-R constants, n=5                     A2=0.577, D3=0.000, D4=2.115 (ISO 8258)
    in-control subgroups                      no out-of-control points reported
    CUSUM on a constant-at-target series      C+ == C- == 0 for all i
    CUSUM slope after a step of size d        accumulates at rate (d - k) per sample
    Cpk of a centred process (mu at midpoint) Cpk == Cp exactly
    Cpk == Cp*(1 - 2k) for off-centre k       k = (mu-midpoint)/(USL-LSL)
    Hotelling T² of the mean row              0 (x == mu); phase-I UCL from Beta

Provenance — textbook and standards only (see ``docs/PROVENANCE.md``; the naming
rule forbids any product or company name):

  * W. A. Shewhart, *Economic Control of Quality of Manufactured Product*, 1931 —
    the control chart and 3-sigma limits.
  * ISO 8258:1991 / ASTM Manual 7 — the A2, D3, D4 subgroup constants.
  * E. S. Page, "Continuous inspection schemes", *Biometrika* 41:100, 1954 — CUSUM.
  * V. E. Kane, "Process capability indices", *J. Quality Technology* 18:41, 1986 —
    Cp and Cpk.
  * H. Hotelling, "Multivariate quality control", in *Techniques of Statistical
    Analysis*, 1947 — the T² statistic.
  * N. D. Tracy, J. C. Young, R. L. Mason, "Multivariate control charts for
    individual observations", *J. Quality Technology* 24:88, 1992 — the phase-I
    Beta limit for individual observations.
"""
from __future__ import annotations

import numpy as np
from backend_safe import require_int_param, require_positive_finite

#: The largest measurement series / matrix we coerce, before float64 promotion.
MAX_SPC_POINTS = 1 << 22

#: Shewhart Xbar-R constants (ISO 8258:1991 / ASTM Manual 7), keyed by subgroup
#: size n -> (A2, D3, D4). D3 is 0 for n <= 6 (the lower range limit is clamped to
#: zero there because the range cannot be negative and D3 would be < 0).
_XBAR_R_CONSTANTS: dict[int, tuple[float, float, float]] = {
    2:  (1.880, 0.000, 3.267),
    3:  (1.023, 0.000, 2.575),
    4:  (0.729, 0.000, 2.282),
    5:  (0.577, 0.000, 2.115),
    6:  (0.483, 0.000, 2.004),
    7:  (0.419, 0.076, 1.924),
    8:  (0.373, 0.136, 1.864),
    9:  (0.337, 0.184, 1.816),
    10: (0.308, 0.223, 1.777),
}


def _as_float_array(a, name: str, op: str) -> np.ndarray:
    """Coerce to float64 — after the size cap, refusing the silent-truncation traps
    (masked arrays, complex, non-finite, string/object/bool dtypes) the same way the
    other entity modules do, so a mislabelled input fails loudly, never plausibly."""
    if np.ma.is_masked(a):
        raise ValueError("%s: %s is a masked array with masked (invalid) entries — "
                         "fill or drop them explicitly" % (op, name))
    if isinstance(a, (str, bytes)):
        raise ValueError("%s: %s is a string — expected an array of numbers"
                         % (op, name))
    n = int(np.size(a))
    if n > MAX_SPC_POINTS:
        raise ValueError("%s: %s has %d elements, over the %d cap — refusing before "
                         "the float64 promotion" % (op, name, n, MAX_SPC_POINTS))
    if np.iscomplexobj(a):
        raise ValueError("%s: %s is complex — coercion to float64 would silently "
                         "discard the imaginary part; take .real explicitly if that "
                         "is what you mean" % (op, name))
    kind = getattr(getattr(a, "dtype", None), "kind", None)
    if kind is None and not isinstance(a, np.ndarray):
        kind = np.asarray(a).dtype.kind
    if kind in ("U", "S", "O", "V", "b"):
        raise ValueError("%s: %s has dtype '%s' — an unparsed string or object array "
                         "would parse into meaningless float64; convert it "
                         "explicitly" % (op, name, kind))
    arr = np.asarray(a, dtype=np.float64)
    if not np.isfinite(arr).all():
        raise ValueError("%s: %s has non-finite values (nan/inf) — control limits "
                         "computed from them would be meaningless" % (op, name))
    return arr


def _as_1d(a, name: str, op: str) -> np.ndarray:
    arr = _as_float_array(a, name, op)
    if arr.ndim != 1:
        raise ValueError("%s: %s must be 1-D, got a %d-D array of shape %r"
                         % (op, name, arr.ndim, arr.shape))
    if arr.size == 0:
        raise ValueError("%s: %s is empty" % (op, name))
    return arr


def spc_xbar_r(subgroups):
    """Shewhart Xbar-R control chart from subgroup measurements.

    ``subgroups`` is a 2-D array of shape ``(m, n)`` — ``m`` subgroups of ``n``
    measurements each, ``2 <= n <= 10`` (the range chart is only calibrated for
    small subgroups). For each subgroup ``j`` the plotted statistics are the mean
    ``Xbar_j`` and the range ``R_j = max - min``. The centre lines are the grand
    mean ``Xbarbar`` and the mean range ``Rbar``, and with the ISO 8258 constants
    ``(A2, D3, D4)`` for that ``n``::

        xbar_ucl = Xbarbar + A2*Rbar   xbar_lcl = Xbarbar - A2*Rbar
        r_ucl    = D4*Rbar             r_lcl    = D3*Rbar

    Returns a dict (a "table") with the per-subgroup ``xbar`` / ``r`` arrays, the
    six limits and three centre lines, the integer indices ``out_of_control`` of
    subgroups outside either chart, and ``in_control`` (True when that list is
    empty). The constants are fixed by ``n``: for ``n=5`` they are exactly
    ``A2=0.577, D3=0.000, D4=2.115`` (pinned in the tests).

    **Raises** ``ValueError``: a non-2-D / empty *subgroups*, a subgroup size
    outside ``[2, 10]``, or non-finite / mislabelled input.
    """
    op = "spc_xbar_r"
    arr = _as_float_array(subgroups, "subgroups", op)
    if arr.ndim != 2:
        raise ValueError("%s: subgroups must be 2-D (m subgroups x n measurements), "
                         "got a %d-D array of shape %r" % (op, arr.ndim, arr.shape))
    m, n = arr.shape
    if m == 0:
        raise ValueError("%s: no subgroups" % op)
    if not (2 <= n <= 10):
        raise ValueError("%s: subgroup size n must be 2..10 (the range chart is only "
                         "calibrated there), got n=%d" % (op, n))
    a2, d3, d4 = _XBAR_R_CONSTANTS[n]
    xbar = arr.mean(axis=1)
    rng = arr.max(axis=1) - arr.min(axis=1)
    xbarbar = float(xbar.mean())
    rbar = float(rng.mean())
    xbar_ucl = xbarbar + a2 * rbar
    xbar_lcl = xbarbar - a2 * rbar
    r_ucl = d4 * rbar
    r_lcl = d3 * rbar
    ooc = np.nonzero((xbar > xbar_ucl) | (xbar < xbar_lcl)
                     | (rng > r_ucl) | (rng < r_lcl))[0]
    return {"xbar": xbar, "r": rng,
            "xbar_cl": xbarbar, "xbar_ucl": xbar_ucl, "xbar_lcl": xbar_lcl,
            "r_cl": rbar, "r_ucl": r_ucl, "r_lcl": r_lcl,
            "n": n, "a2": a2, "d3": d3, "d4": d4,
            "out_of_control": ooc.tolist(), "in_control": bool(ooc.size == 0)}


def spc_cusum(signal, target, k=0.5, h=5.0):
    """Tabular CUSUM chart for individual measurements.

    ``signal`` is a 1-D series of individual measurements. With a reference value
    ``target``, a slack ``k`` (in the same units as the measurements — commonly half
    the shift you want to catch) and a decision interval ``h``::

        C+_i = max(0, C+_{i-1} + (x_i - target) - k)
        C-_i = max(0, C-_{i-1} - (x_i - target) - k)

    starting from ``C+_0 = C-_0 = 0``, alarming at index ``i`` when ``C+_i > h`` or
    ``C-_i > h``. Returns a dict with the ``c_plus`` / ``c_minus`` arrays, the
    integer ``alarms`` indices, the first alarm index (or ``-1``), and the echoed
    ``target`` / ``k`` / ``h``.

    Ground truth (pinned in the tests): a series constant at ``target`` keeps
    ``C+ == C- == 0``; after a sustained upward step of size ``d > k`` the upper sum
    grows at exactly ``d - k`` per sample.

    **Raises** ``ValueError``: a non-1-D / empty *signal*, a non-finite
    *target* / *k* / *h*, a negative *k*, or a non-positive *h*.
    """
    op = "spc_cusum"
    x = _as_1d(signal, "signal", op)
    for nm, v in (("target", target), ("k", k), ("h", h)):
        if not np.isfinite(v):
            raise ValueError("%s: %s must be finite, got %r" % (op, nm, v))
    if k < 0:
        raise ValueError("%s: k (slack) must be >= 0, got %r" % (op, k))
    if h <= 0:
        raise ValueError("%s: h (decision interval) must be > 0, got %r" % (op, h))
    dev = x - float(target)
    cp = np.empty(x.size, dtype=np.float64)
    cm = np.empty(x.size, dtype=np.float64)
    p = m = 0.0
    for i in range(x.size):
        p = max(0.0, p + dev[i] - k)
        m = max(0.0, m - dev[i] - k)
        cp[i] = p
        cm[i] = m
    alarms = np.nonzero((cp > h) | (cm > h))[0]
    first = int(alarms[0]) if alarms.size else -1
    return {"c_plus": cp, "c_minus": cm, "alarms": alarms.tolist(),
            "first_alarm": first, "target": float(target), "k": float(k),
            "h": float(h), "in_control": bool(alarms.size == 0)}


def spc_ewma(signal, target, lam=0.2, L=3.0, sigma=None):
    """EWMA control chart for individual measurements (Roberts 1959).

    ``signal`` is a 1-D series of individual measurements. With a reference value
    ``target`` (the in-control mean), a smoothing constant ``lam`` in ``(0, 1]`` and
    a control-limit width ``L`` (in sigmas), the exponentially weighted moving
    average and its time-varying limits are::

        z_i  = lam * x_i + (1 - lam) * z_{i-1},          z_0 = target
        var_i = sigma^2 * (lam / (2 - lam)) * (1 - (1 - lam) ** (2 (i + 1)))
        UCL_i / LCL_i = target +/- L * sqrt(var_i)

    ``sigma`` is the process standard deviation; if ``None`` it is estimated from the
    series as the sample std (``ddof=1``). The limits widen from the first sample to
    the asymptote ``target +/- L * sigma * sqrt(lam / (2 - lam))``. EWMA, like CUSUM,
    catches small sustained shifts that a single-point Shewhart chart misses; ``lam``
    trades memory (small = long memory, sensitive to small shifts) against speed.

    Returns a dict with the ``z`` / ``ucl`` / ``lcl`` arrays, the integer ``alarms``
    indices (``z_i`` outside its limits), those of them above the upper limit
    (``alarms_above``; the others are below the lower one), the first alarm index (or ``-1``), the
    asymptotic ``ucl_inf`` / ``lcl_inf``, and the echoed ``target`` / ``lam`` / ``L``
    / ``sigma`` / ``in_control``.

    Ground truth (pinned in the tests): a series constant at ``target`` keeps
    ``z == target`` with no alarm; ``z`` is exactly the recursion above; ``ucl``
    increases monotonically toward ``ucl_inf``; with ``lam = 1`` the chart reduces to
    a Shewhart individuals chart (``z == x``, limits constant at ``target +/- L
    sigma``).

    **Raises** ``ValueError``: a non-1-D / empty *signal*, a non-finite
    *target* / *lam* / *L*, ``lam`` outside ``(0, 1]``, a non-positive *L*, a
    non-finite or non-positive *sigma*, or (when estimating) a constant series whose
    sample std is zero.
    """
    op = "spc_ewma"
    x = _as_1d(signal, "signal", op)
    for nm, v in (("target", target), ("lam", lam), ("L", L)):
        if not np.isfinite(v):
            raise ValueError("%s: %s must be finite, got %r" % (op, nm, v))
    if not (0.0 < lam <= 1.0):
        raise ValueError("%s: lam (smoothing) must be in (0, 1], got %r" % (op, lam))
    if L <= 0:
        raise ValueError("%s: L (limit width) must be > 0, got %r" % (op, L))
    if sigma is None:
        if x.size < 2:
            raise ValueError("%s: need at least 2 measurements to estimate sigma, got "
                             "%d (or pass sigma explicitly)" % (op, x.size))
        sd = float(x.std(ddof=1))
        if sd <= 0:
            raise ValueError("%s: estimated sigma is %r — a constant series has no "
                             "spread; pass sigma explicitly" % (op, sd))
    else:
        if not np.isfinite(sigma):
            raise ValueError("%s: sigma must be finite, got %r" % (op, sigma))
        sd = float(sigma)
        if sd <= 0:
            raise ValueError("%s: sigma must be > 0, got %r" % (op, sd))
    tgt = float(target)
    # around 1e9 one step of a double is 1.2e-7: with a small spread the recursion runs on the distances from the target
    near = tgt if np.abs(x - tgt).max() < _NEAR * abs(tgt) else 0.0
    from scipy.signal import lfilter
    # y[0] = lam*x[0] + zi[0] なので、zi=(1-lam)*target とすれば
    # 文書の再帰式にある初期値 z_0=target を厳密に与えられる。
    z, _ = lfilter([lam], [1.0, -(1.0 - lam)], x - near,
                   zi=[(1.0 - lam) * (tgt - near)])
    i1 = np.arange(1, x.size + 1, dtype=np.float64)
    # 1 - (1 - lam)^(2i) without the cancellation that made the limits 0 for a tiny lam
    grown = np.ones(x.size) if lam == 1.0 else -np.expm1(2.0 * i1 * np.log1p(-lam))
    share = lam / (2.0 - lam)
    half = L * sd * (np.sqrt(share * grown) if share > 1e-150 else np.sqrt(share) * np.sqrt(grown))        # the product of two tiny numbers is 0
    half[0] = L * (sd * lam)                                    # the first value counts lam
    ucl = tgt + half
    lcl = tgt - half
    # a value on the limit is inside, whatever the last bit of the recursion says; but no more than a millionth of the width is forgiven.
    # With lam = 1 nothing is recursive (z is the measurement): there the comparison is strict, as it always was
    slack = 0.0 if lam == 1.0 else np.minimum(4 * np.finfo(np.float64).eps * np.maximum(np.abs(z + near), abs(tgt) + half), 1e-6 * half)
    above = z - ((tgt - near) + half) > slack
    alarms = np.nonzero(above | (((tgt - near) - half) - z > slack))[0]
    z = z + near
    first = int(alarms[0]) if alarms.size else -1
    inf = L * sd * np.sqrt(lam / (2.0 - lam))
    return {"z": z, "ucl": ucl, "lcl": lcl, "alarms": alarms.tolist(), "alarms_above": np.nonzero(above)[0].tolist(),
            "first_alarm": first, "target": tgt, "lam": float(lam), "L": float(L),
            "sigma": sd, "ucl_inf": tgt + inf, "lcl_inf": tgt - inf,
            "in_control": bool(alarms.size == 0)}


#: Values that differ by less than this share of their size are taken relative to one of them. All others keep the plain formulas, bit for bit:
#: there the rounding of a mean is below 1e-11 of the spread.
_NEAR = 1e-4


_ROUNDING_SPAN = 16 * np.finfo(np.float64).eps


def _around(x):
    """How the values of *x* lie together: ``(only rounding?, a number to subtract before means and spreads are computed)``.

    Values that differ by nothing but the rounding of the arithmetic (16 steps of a double) have no spread to speak of. The number is 0 when the
    values are not close together. / 値の差が丸めだけか、平均とばらつきの前に引く数。"""
    if not x.size:
        return False, 0.0
    span, size = np.ptp(x), np.abs(x).max()
    return bool(span <= _ROUNDING_SPAN * size), float(x[0]) if span < _NEAR * size else 0.0


def _spread_data(x):
    """群内のばらつきだけを使う時の値。 / The values where only their spread counts: a common large part is taken off, mere rounding is 0."""
    same, near = _around(x)
    return np.zeros(x.size) if same else x - near if near else x


def _mean_std(x):
    """``(mean, sample standard deviation, what was subtracted, mean of the rest)``. Mere rounding stays in the deviation."""
    near = _around(x)[1]
    rest = x - near
    mean = float(rest.mean())
    return near + mean, float(rest.std(ddof=1)) if x.size > 1 else float("nan"), near, mean


def _mean_range_factor(n):
    """d2: the expected range of *n* independent values of the standard normal distribution."""
    from scipy.special import ndtr
    x = np.linspace(-12.0, 12.0, 4801)
    f = ndtr(x)
    return float(np.sum(1.0 - f ** n - (1.0 - f) ** n) * (x[1] - x[0]))


def _within_sigma(x, subgroup, within, op):
    """The standard deviation inside the subgroups of *x*, and how it was found."""
    if within not in ("rbar", "pooled"):
        raise ValueError("%s: within must be 'rbar' or 'pooled', got %r" % (op, within))
    label = np.asarray(subgroup)
    if label.ndim == 0:
        n = require_int_param(subgroup, "subgroup", op, minimum=1)
        if n == 1:
            if within == "pooled":
                raise ValueError("%s: subgroup=1 has no spread inside a subgroup to pool; use within='rbar' (the moving range)" % op)
            return 0.0 if _around(x)[0] else float(np.abs(np.diff(x)).mean()) / _mean_range_factor(2), "moving_range"
        if x.size % n:
            raise ValueError("%s: %d measurements do not divide into subgroups of %d; pass one label per measurement for subgroups of different sizes" % (op, x.size, n))
        groups = list(x.reshape(-1, n))
    else:
        if label.shape != x.shape:
            raise ValueError("%s: subgroup is the number of measurements in a subgroup, or one label per measurement (%d), got shape %r" % (op, x.size, label.shape))
        if label.dtype.kind == "f" and not np.all(np.isfinite(label)):
            raise ValueError("%s: a subgroup label is not finite" % op)
        names, which = np.unique(label.astype(str) if label.dtype.kind == "O" else label, return_inverse=True)
        groups = [x[which.ravel() == k] for k in range(len(names))]
    sizes = [g.size for g in groups]
    groups = [_spread_data(g) for g in groups]                   # only the spread inside is used from here on
    if within == "pooled":
        dof = x.size - len(groups)
        if dof < 1:
            raise ValueError("%s: every subgroup has one measurement, so there is no spread inside a subgroup" % op)
        return float(np.sqrt(sum(float(np.sum((g - g.mean()) ** 2)) for g in groups) / dof)), "pooled"
    if min(sizes) < 2:
        raise ValueError("%s: a subgroup with one measurement has no range; use within='pooled', or subgroup=1 for the moving range" % op)
    if max(sizes) > 25:
        raise ValueError("%s: the range is a poor measure of spread for %d measurements in a subgroup (at most 25); use within='pooled'" % (op, max(sizes)))
    factor = {n: _mean_range_factor(n) for n in set(sizes)}
    return float(np.mean([float(np.ptp(g)) / factor[g.size] for g in groups])), "rbar"


def spc_capability(signal, lsl, usl, sigma=None, subgroup=None, within="rbar"):
    """Process capability indices Cp and Cpk from measurements and spec limits.

    ``signal`` is a 1-D series of individual measurements; ``lsl`` / ``usl`` are the
    lower / upper specification limits (``lsl < usl``). Pass ``None`` for the one that a
    one-sided specification does not have: ``cpk`` and ``ppk`` then use the distance to the
    other limit, and ``cp``, ``pp`` and ``midpoint`` are None, because there is no width. With the sample mean ``mu``::

        cp  = (USL - LSL) / (6 std)            cpk = min(USL - mu, mu - LSL) / (3 std)
        pp  = (USL - LSL) / (6 std_overall)    ppk = min(USL - mu, mu - LSL) / (3 std_overall)

    ``std_overall`` is the sample standard deviation of all measurements
    (``ddof=1``). Which ``std`` stands under ``cp`` and ``cpk`` is in ``sigma_kind``:

    * ``"overall"`` — neither *sigma* nor *subgroup* was given. ``std`` is
      ``std_overall``, so **the value named ``cpk`` is what AIAG and Minitab call
      Ppk** (and ``cp`` is Pp): one column without subgroups does not say how much
      of the spread is short-term. ``note`` says so. (The NIST handbook calls this
      value Cpk, so say which one a customer asks for.)
    * ``"within"`` — *subgroup* was given: ``std`` is the spread inside the
      subgroups, and ``cpk`` is the Cpk of AIAG.
    * ``"given"`` — ``std`` is the *sigma* that was passed.

    *subgroup* is the number of consecutive measurements in a subgroup, or one label
    per measurement. ``within="rbar"`` takes the mean of ``range / d2`` over the
    subgroups (sizes 2 to 25; d2 is not rounded to the three digits of the tables); ``within="pooled"`` takes
    ``sqrt(sum((x - subgroup mean)^2) / (N - subgroups))``, without the factor c4 that
    Minitab applies by default. ``subgroup=1`` takes the mean moving range of two
    neighbours over ``d2 = 1.128``, so there the order of the measurements matters.
    A Cpk well above the Ppk means that the process moves between the subgroups.

    Returns a dict with ``mean`` / ``std`` / ``cp`` / ``cpk``, ``pp`` / ``ppk``,
    ``sigma_kind``, ``sigma_method`` (``"sample_std"``, ``"rbar"``, ``"pooled"``,
    ``"moving_range"``, ``"given"``), ``std_within`` (None when it cannot be known),
    ``std_overall``, ``note`` and the echoed spec
    limits and midpoint. ``Cpk <= Cp`` always, with equality exactly when the
    process is centred (``mu`` at the spec midpoint) — pinned in the tests.
    ``pp`` and ``ppk`` are None when all measurements are equal and *sigma* is given.
    Measurements that differ only by the rounding of the arithmetic (16 steps of a double) count as equal.
    Near a specification limit, average the signed distances before rounding the reported mean.
    規格限界の近くでは、平均の丸め前に符号付きの距離を平均する。

    **Raises** ``ValueError``: a non-1-D / empty *signal*, fewer than two points
    (no spread to estimate), ``lsl >= usl``, no limit at all, non-finite limits, a non-positive
    standard deviation (a constant series has no capability to report), both *sigma*
    and *subgroup*, or subgroups from which no spread follows.
    """
    op = "spc_capability"
    x = _as_1d(signal, "signal", op)
    if x.size < 2:
        raise ValueError("%s: need at least 2 measurements to estimate spread, got "
                         "%d" % (op, x.size))
    if lsl is None and usl is None:
        raise ValueError("%s: give at least one specification limit, lsl or usl" % op)
    for nm, v in (("lsl", lsl), ("usl", usl)):
        if v is not None and not np.isfinite(v):
            raise ValueError("%s: %s must be finite, or None when there is no such limit, got %r" % (op, nm, v))
    both = lsl is not None and usl is not None
    if both and not (lsl < usl):
        raise ValueError("%s: need lsl < usl, got lsl=%r usl=%r" % (op, lsl, usl))
    mu, overall, _near, _middle = _mean_std(x)
    overall, inside = 0.0 if _around(x)[0] else overall, None
    if sigma is not None and subgroup is not None:
        raise ValueError("%s: pass sigma or subgroup, not both" % op)
    if subgroup is not None:
        inside, method = _within_sigma(x, subgroup, within, op)
        sd, kind = inside, "within"
        note = "cp and cpk use the spread inside the subgroups; pp and ppk use the spread of all measurements"
    elif sigma is None:
        sd, kind, method = overall, "overall", "sample_std"
        note = ("cpk here is what AIAG and Minitab call Ppk: without subgroups the spread inside a subgroup is not known, "
                "so the spread of all measurements is used; pass subgroup= for Cpk")
    else:
        if not np.isfinite(sigma):
            raise ValueError("%s: sigma must be finite, got %r" % (op, sigma))
        sd, kind, method = float(sigma), "given", "given"
        note = "cp and cpk use the sigma that was passed; pp and ppk use the spread of all measurements"
    if sd <= 0:
        raise ValueError("%s: standard deviation is %r — a constant process has no "
                         "capability to report (Cp/Cpk would divide by zero)"
                         % (op, sd))
    room = min(([] if usl is None else [usl - mu]) + ([] if lsl is None else [mu - lsl]))
    # 限界と平均が近いときは符号付きの差を先に取る。
    # Near a limit, take signed differences before rounding the sample mean.
    if abs(room) <= 1e-5 * max(abs(mu), np.ptp(x)):
        room = min(float((usl - x).mean()) if usl is not None else np.inf,
                   float((x - lsl).mean()) if lsl is not None else np.inf)
    return {"mean": mu, "std": sd, "cp": (usl - lsl) / (6.0 * sd) if both else None, "cpk": room / (3.0 * sd),
            "lsl": None if lsl is None else float(lsl), "usl": None if usl is None else float(usl),
            "midpoint": 0.5 * (float(lsl) + float(usl)) if both else None,
            "pp": (usl - lsl) / (6.0 * overall) if both and overall > 0 else None,
            "ppk": room / (3.0 * overall) if overall > 0 else None,
            "sigma_kind": kind, "sigma_method": method, "std_within": inside, "std_overall": overall, "note": note}


def spc_hotelling_t2(data, alpha=0.0027, mean=None, cov=None):
    """Multivariate SPC by Hotelling's T² with the control limit of the phase being charted.

    ``data`` is a 2-D array of shape ``(m, p)`` — ``m`` observations of ``p``
    correlated features. Each row's statistic is::

        T^2_i = (x_i - mu)' S^-1 (x_i - mu)

    The control limit depends on where ``mu`` and ``S`` come from, and the op
    picks it from what you pass:

    * **Phase I (default, neither ``mean`` nor ``cov``)** — ``mu`` and ``S`` are
      the sample mean and ``ddof=1`` covariance of the *same* rows. Then
      ``m T^2_i / (m-1)^2`` follows ``Beta(p/2, (m-p-1)/2)`` exactly (Gnanadesikan
      & Kettenring 1972; Tracy, Young & Mason 1992), so::

          UCL = (m-1)^2 / m * Beta_{1-alpha}(p/2, (m-p-1)/2)

      In phase I ``T^2_i <= (m-1)^2/m`` holds for every row whatever the data, so
      the phase-II F limit (which exceeds that bound for small ``m``) can never
      alarm there. Needs ``m >= p + 2``.
    * **Known parameters (both ``mean`` and ``cov``)** — the in-control mean and
      covariance are taken as known (a specification, or estimates from a very
      large reference). Then ``T^2 ~ chi^2_p`` and ``UCL = chi^2_{p, 1-alpha}``,
      independent of how many rows are charted (one row is enough).
    * **Phase II with estimated parameters** — if ``mean`` / ``cov`` were estimated
      from a separate in-control reference of ``n`` rows and new rows are charted
      against them, the exact limit is
      ``p (n+1)(n-1) / (n (n-p)) * F_{1-alpha}(p, n-p)`` with ``n`` the size of the
      *reference*, not of the charted data. This op treats passed parameters as
      known (chi-square limit, the ``n -> inf`` limit of that F form); for a small
      reference compute the F limit with your ``n`` and compare ``t2`` against it.

    Passing only one of ``mean`` / ``cov`` is refused: no standard control limit
    exists for a half-known parameter set.

    At false-alarm rate ``alpha`` (default 0.0027, the 3-sigma-equivalent). Returns
    a dict with the per-row ``t2`` array, the ``ucl``, the ``phase`` used
    (``"phase_I"`` / ``"known"``), the integer indices ``out_of_control``, and
    boolean ``in_control``. The mean row (``x == mu``) has ``T^2 == 0`` (pinned in
    the tests).

    **Raises** ``ValueError``: a non-2-D / empty *data*, zero features, fewer than ``p+2``
    observations in phase I, only one of ``mean`` / ``cov``, ``alpha`` outside
    ``(0, 1)``, a non-symmetric or non-positive-definite covariance, or
    non-finite / mislabelled input. Covariance validation uses a relative
    eigenvalue floor; degenerate matrices are rejected rather than pseudo-inverted,
    so a negative ``T^2`` can never be returned.
    """
    op = "spc_hotelling_t2"
    arr = _as_float_array(data, "data", op)
    if arr.ndim != 2:
        raise ValueError("%s: data must be 2-D (m observations x p features), got a "
                         "%d-D array of shape %r" % (op, arr.ndim, arr.shape))
    m, p = arr.shape
    if p < 1:
        raise ValueError("%s: need at least 1 feature, got p=%d" % (op, p))
    if m < 1:
        raise ValueError("%s: need at least 1 observation, got m=%d" % (op, m))
    if not (0.0 < alpha < 1.0):
        raise ValueError("%s: alpha must be in (0, 1), got %r" % (op, alpha))
    if (mean is None) != (cov is None):
        raise ValueError("%s: pass both mean and cov (known in-control parameters, "
                         "chi-square limit) or neither (phase I, estimated from the "
                         "data, Beta limit) — there is no standard limit for only one"
                         % op)
    known = mean is not None
    if not known and m < p + 2:
        raise ValueError("%s: phase I needs at least p+2=%d observations (an "
                         "invertible covariance and a Beta limit with (m-p-1)/2 > 0), "
                         "got m=%d" % (op, p + 2, m))
    mu = arr.mean(axis=0) if not known else _as_1d(mean, "mean", op)
    if mu.size != p:
        raise ValueError("%s: mean has %d entries but data has p=%d features"
                         % (op, mu.size, p))
    if not known:
        s = np.cov(arr, rowvar=False, ddof=1)
        s = np.atleast_2d(s)
    else:
        s = _as_float_array(cov, "cov", op)
        s = np.atleast_2d(s)
        if s.shape != (p, p):
            raise ValueError("%s: cov must be (p, p)=(%d, %d), got %r"
                             % (op, p, p, s.shape))
    # Validate positive-definiteness in standardized coordinates.  A floor on
    # raw covariance eigenvalues rejects the same data when features use Pa, m,
    # and degC instead of kPa, um, and degC.
    # 標準化座標で正定値性を検査し、生の共分散固有値床による単位依存を避ける。
    diag = np.diag(s)
    if np.any(diag <= 0.0):
        raise ValueError("%s: covariance must have positive diagonal" % op)
    std = np.sqrt(diag)
    corr = s / (std[:, None] * std[None, :])
    eig = _validate_symmetric_eigenvalues(corr, op, "standardized covariance")
    scale = max(float(np.max(np.abs(eig))), np.finfo(np.float64).tiny)
    eig_floor = 1e-12 * scale
    if float(eig.min()) <= eig_floor:
        raise ValueError("%s: covariance is singular or not positive definite "
                         "(smallest eigenvalue %.3e; relative floor %.3e) — "
                         "features are collinear or the covariance is invalid"
                         % (op, float(eig.min()), eig_floor))
    s = 0.5 * (s + s.T)
    try:
        chol = np.linalg.cholesky(s)
    except np.linalg.LinAlgError:
        raise ValueError("%s: covariance is not positive definite — T² is undefined"
                         % op) from None
    d = arr - mu
    whitened = np.linalg.solve(chol, d.T).T
    # The Cholesky form is a sum of squares, so an invalid negative T² cannot
    # leak into the chart through an indefinite covariance matrix.
    t2 = np.einsum("ij,ij->i", whitened, whitened)
    _st = _scipy_stats()
    if known:
        # ★母数既知なら T² ~ chi2_p。以前は charted rows の m から phase-II の F 式を
        #   作っていて、m <= p で UCL = inf(1 行の 50σ 外れを素通し)だった。
        ucl = float(_st.chi2.ppf(1.0 - alpha, p))
        phase = "known"
    else:
        # ★同じデータから推定した phase I は Beta 限界。phase-II の F 式を当てると
        #   T² <= (m-1)^2/m の恒等的上限より UCL が大きくなり(m=10, p=2 で 33.5 > 8.1)、
        #   どんな外れ値でも警報が出なかった(敵対的検証 2026-11-05 S2)。
        ucl = float((m - 1.0) ** 2 / m
                    * _st.beta.ppf(1.0 - alpha, 0.5 * p, 0.5 * (m - p - 1.0)))
        phase = "phase_I"
    ooc = np.nonzero(t2 > ucl)[0]
    return {"t2": t2, "ucl": ucl, "p": p, "m": m, "alpha": float(alpha),
            "phase": phase,
            "out_of_control": ooc.tolist(), "in_control": bool(ooc.size == 0)}


#: The op family, mirrored by :mod:`opsspc` (name -> callable).
def _registry():
    """Name -> function for every operator this module publishes.

    ★Built by looking at this module, not by hand. The hand-written version listed
    four operators and was never updated when ewma / msa / gum arrived, so it was
    stale by thirteen — and the test that pinned it to those four *enforced* the
    staleness. A registry that answers "what does this module publish?" must be
    derived from the module, and ``tests/test_spc.py`` checks it agrees with the
    ``opsspc`` catalogue, which is the other surface that answers the same
    question.
    """
    return {name: obj for name, obj in sorted(globals().items())
            if name.startswith(("spc_", "msa_", "gum_")) and callable(obj)}


# =========================================================================== #
# 測定システム解析(MSA)と測定の不確かさ(GUM)
#
# ★管理図と工程能力は「工程のばらつき」を見るが、その数字は**測定のばらつきを
#   含んだまま**である。ゲージ R&R は総変動を「部品差」と「測る行為の差」に分け、
#   後者が前者を食っていないかを見る —— 工程能力の前に来るべき検査で、ここが
#   抜けていると「工程が暴れている」と読んだものが実は測定器だったという取り違えが
#   起きる。GUM は同じ問いを 1 回の測定について立て、成分ごとの不確かさを
#   合成する。どちらも閉形式で、照合できる恒等式を持つ。
# =========================================================================== #


def _scipy_stats():
    """scipy.stats を**関数内で**取る(spc.py の既存の作法に合わせる)。

    ★module 先頭で import すると、scipy を持たない環境で ``import spc`` 自体が
    落ちる —— この repo は「numpy だけでも動く」を保っているので、分布の分位点が
    要る op だけがその場で取りに行く。
    """
    from scipy import stats as _st             # noqa: PLC0415 — 遅延 import は意図
    return _st


# --------------------------------------------------------------------------- #
# 入力の検証(表 = 列名 -> 1-D 配列。fail-closed)
# --------------------------------------------------------------------------- #
def _cols(table, op: str, needed: tuple[str, ...]) -> dict[str, np.ndarray]:
    """表から必要な列だけを取り出す。長さが揃っていなければ拒む。"""
    if not isinstance(table, dict):
        raise ValueError(
            "%s: expected a table (a dict of column name -> 1-D array), got %s"
            % (op, type(table).__name__))
    missing = [c for c in needed if c not in table]
    if missing:
        raise ValueError("%s: the table lacks column(s) %s — it has %s"
                         % (op, missing, sorted(table)))
    out, n = {}, None
    for c in needed:
        a = np.asarray(table[c]).reshape(-1)
        if n is None:
            n = a.shape[0]
        elif a.shape[0] != n:
            raise ValueError("%s: column %r has %d rows but %r has %d — "
                             "the columns of one table must line up"
                             % (op, c, a.shape[0], needed[0], n))
        out[c] = a
    if not n:
        raise ValueError("%s: the table is empty" % op)
    return out


def _component_col(table, op: str, name: str, n: int) -> np.ndarray:
    """GUM の optional 列を読み、成分ごとに 1 行あることを要求する。

    Read an optional GUM column and require one row per uncertainty component.
    """
    col = _cols(table, op, (name,))[name]
    if col.size != n:
        raise ValueError("%s: optional column %r has %d rows but the uncertainty budget "
                         "has %d components" % (op, name, col.size, n))
    return col


def _numeric(a: np.ndarray, col: str, op: str) -> np.ndarray:
    v = np.asarray(a, dtype=np.float64)
    if not np.isfinite(v).all():
        raise ValueError("%s: column %r must be finite" % (op, col))
    return v


def _balanced_cells(part, oper, value, op):
    """(部品 x 測定者)の升目に値を並べる。**釣り合っていない設計は拒む**。

    ★分散分析法の分散成分は釣り合った設計の期待平均平方から導く。欠測のある表を
    黙って受けると、式は動くが**別の量**を返す(重み付けの違いが分散成分に化ける)。
    規格(AIAG MSA / ISO 5725)も釣り合い型を前提にしているので、ここは拒む。
    """
    parts = np.unique(part)
    opers = np.unique(oper)
    p, o = len(parts), len(opers)
    if p < 2:
        raise ValueError("%s: need at least 2 parts, got %d — with one part the "
                         "part-to-part variance is not estimable" % (op, p))
    if o < 1:
        raise ValueError("%s: need at least 1 operator" % op)
    counts = np.zeros((p, o), dtype=np.int64)
    idx_p = {v: i for i, v in enumerate(parts)}
    idx_o = {v: j for j, v in enumerate(opers)}
    for a, b in zip(part, oper):
        counts[idx_p[a], idx_o[b]] += 1
    r = int(counts.flat[0])
    if r < 2:
        raise ValueError("%s: need at least 2 replicates per part x operator cell, "
                         "got %d — repeatability is the within-cell spread, so one "
                         "measurement per cell leaves nothing to estimate it with"
                         % (op, r))
    if not (counts == r).all():
        raise ValueError(
            "%s: the design is unbalanced (cell counts %d..%d, expected %d "
            "everywhere). The ANOVA variance components come from the expected mean "
            "squares of a balanced crossed design; an unbalanced table would return a "
            "different quantity rather than fail, so it is refused."
            % (op, int(counts.min()), int(counts.max()), r))
    cells = np.empty((p, o, r), dtype=np.float64)
    fill = np.zeros((p, o), dtype=np.int64)
    for a, b, v in zip(part, oper, value):
        i, j = idx_p[a], idx_o[b]
        cells[i, j, fill[i, j]] = v
        fill[i, j] += 1
    return parts, opers, cells


def _crossed_anova(cells: np.ndarray):
    """交差 2 元配置(繰り返しあり)の平方和。**恒等式が門**になる形で返す。

    ``SS_total == SS_part + SS_oper + SS_inter + SS_error`` は代数的な恒等式なので
    丸め誤差の範囲で必ず成り立つ —— 分散成分の出し方とは独立に検算できる。
    """
    p, o, r = cells.shape
    # 升目内と升目間の差には別の原点を使う。 / Centre the within- and between-cell effects separately.
    datum = cells.flat[0]
    anchors = cells[:, :, 0]
    residual = cells - anchors[:, :, None]
    local_mean = residual.mean(axis=2)
    m_po = (anchors - datum) + local_mean
    grand = m_po.mean()
    m_p = m_po.mean(axis=1)

    ss_part = o * r * float(((m_p - grand) ** 2).sum())
    # 部品の大きさを消してから測定者間の差を集計する。
    # Remove the part datum before estimating operator contrasts.
    by_operator = (anchors - anchors[:, :1]) + (local_mean - local_mean[:, :1])
    m_o = by_operator.mean(axis=0)
    ss_oper = p * r * float(((m_o - m_o.mean()) ** 2).sum())
    inter = by_operator - m_o
    inter -= inter.mean(axis=1, keepdims=True)
    ss_inter = r * float((inter ** 2).sum())
    ss_err = float(((residual - local_mean[:, :, None]) ** 2).sum())
    ss_tot = r * float(((m_po - grand) ** 2).sum()) + ss_err

    df = {"part": p - 1, "operator": o - 1, "interaction": (p - 1) * (o - 1),
          "repeatability": p * o * (r - 1), "total": p * o * r - 1}
    ss = {"part": ss_part, "operator": ss_oper, "interaction": ss_inter,
          "repeatability": ss_err, "total": ss_tot}
    return ss, df, (p, o, r), grand + datum


# --------------------------------------------------------------------------- #
# MSA
# --------------------------------------------------------------------------- #
def msa_anova_table(table, part="part", operator="operator", value="value"):
    """交差 2 元配置(部品 x 測定者 x 繰り返し)の分散分析表(``table``)。

    *table* は列 *part* / *operator* / *value* を持つ表。設計は**釣り合っている**
    こと(升目ごとの繰り返し数が同じ)——釣り合っていなければ拒む。

    返りは source / ss / df / ms / f / p の 6 列と ``n_parts`` / ``n_operators`` /
    ``n_replicates``。``f`` と ``p`` は部品と測定者を
    交互作用平均平方で、交互作用を誤差平均平方で検定した値(規格の慣行)。

    ★門にできる厳密な恒等式: ``ss_total == ss_part + ss_oper + ss_inter + ss_err``。
    これは代数的な分解なので、分散成分をどう出そうと必ず成り立つ —— 片方が壊れれば
    一致しない。自由度も ``df_total == 和`` で閉じる。
    """
    op = "msa_anova_table"
    c = _cols(table, op, (part, operator, value))
    v = _numeric(c[value], value, op)
    parts, opers, cells = _balanced_cells(c[part], c[operator], v, op)
    ss, df, (p, o, r), _ = _crossed_anova(cells)

    ms = {k: (ss[k] / df[k] if df[k] > 0 else float("nan"))
          for k in ("part", "operator", "interaction", "repeatability")}
    # F 比。交互作用が自由度 0(測定者 1 人)のときは検定できない → nan を返す。
    def _f_ratio(numerator, denominator, d1, d2):
        """Return a defined zero-denominator F statistic / 分母ゼロの F 値を表の約束どおり返す。"""
        if d1 <= 0 or d2 <= 0:
            return float("nan")
        if denominator == 0.0:
            return float("inf") if numerator > 0.0 else float("nan")
        return numerator / denominator

    f_part = _f_ratio(ms["part"], ms["interaction"], df["part"], df["interaction"])
    f_oper = _f_ratio(ms["operator"], ms["interaction"], df["operator"], df["interaction"])
    f_int = _f_ratio(ms["interaction"], ms["repeatability"], df["interaction"], df["repeatability"])

    def _p(fv, d1, d2):
        if d1 <= 0 or d2 <= 0:
            return float("nan")
        if np.isposinf(fv):
            return 0.0
        if not np.isfinite(fv):
            return float("nan")
        return float(_scipy_stats().f.sf(fv, d1, d2))

    src = ["part", "operator", "interaction", "repeatability", "total"]
    return {
        "source": np.array(src, dtype=object),
        "ss": np.array([ss[s] for s in src], dtype=np.float64),
        "df": np.array([df[s] for s in src], dtype=np.int64),
        "ms": np.array([ms.get(s, float("nan")) for s in src[:-1]] + [float("nan")]),
        "f": np.array([f_part, f_oper, f_int, float("nan"), float("nan")]),
        "p": np.array([_p(f_part, df["part"], df["interaction"]),
                       _p(f_oper, df["operator"], df["interaction"]),
                       _p(f_int, df["interaction"], df["repeatability"]),
                       float("nan"), float("nan")]),
        "n_parts": np.array([p], dtype=np.int64),
        "n_operators": np.array([o], dtype=np.int64),
        "n_replicates": np.array([r], dtype=np.int64),
    }


def msa_gauge_rr(table, part="part", operator="operator", value="value",
                 tolerance=None, pool_interaction="auto", pool_alpha=0.25):
    """分散分析法によるゲージ R&R(``table``)。

    繰り返し性 EV(同じ人が同じ物を測り直したときの散らばり)、再現性 AV(人が
    変わったときの散らばり。交互作用を含む)、その合成 GRR、部品間 PV、総変動 TV、
    ``%GRR = 100 GRR/TV``、区別できる階級数 ``ndc = 1.41 PV/GRR``。

    *tolerance*(公差の全幅 = 上限 - 下限)を渡すと、測定の広がり 6 GRR の公差に対する比
    ``%tolerance = 100 * 6 GRR/tolerance`` も返す(GRR は標準偏差)。目安の 10 % / 30 % は
    この値に対するもの。★1.3.4 までは 6 が抜けていて、6 分の 1 の値だった。

    ★分散成分は**釣り合った交差計画の期待平均平方**から出す:

        var_repeat = MS_err
        var_inter  = (MS_inter - MS_err) / r
        var_oper   = (MS_oper - MS_inter) / (p r)
        var_part   = (MS_part - MS_inter) / (o r)

    ★★**負の分散成分は 0 に丸めるが、丸めたことを隠さない**(``clamped`` 列)。
    期待平均平方の差は推定量なので、真の成分が 0 に近いと負になりうる。黙って 0 に
    すると「測定者差は無い」と読めてしまうが、正しくは「**推定できなかった**」。
    しかもこれは稀な端ではない —— 部品 60 x 測定者 4 x 繰り返し 5 で測定者差を
    **厳密に 0** にした合成データを種 40 本で回すと、**31 本**で再現性成分が負に出る
    (実測 2026-09-23)。丸めを申告しない実装は、この 31 本すべてで「差が無い」と
    言い切ってしまう。

    ★推定量の揺れも隠さない。同じ 60x4x5 で真値 0.4 の繰り返し性は種 40 本で
    平均 0.39710・標準偏差 0.00788 に出る —— 理論の ``sigma/sqrt(2 df)``
    (df = 960 で 0.00913)と同じ桁で、**1 本の種を 1 % の精度で信じてはいけない**。
    再現性はもっと悪く、測定者 4 人(自由度 3)からの推定なので真値 0.5 に対して
    標準偏差 0.159 —— 桁が合えば上等という量である。

    ★★**交互作用を残すか、誤差にプールするかで答えが変わる**。規格の手順は
    「交互作用の F 検定が有意でなければ交互作用項を落として再計算する」で、
    *pool_interaction* がその選択:

      * ``"auto"``(既定)—— 交互作用の p 値が *pool_alpha*(既定 0.25)を**超えたら**
        プールする。

    ★★**0.25 は規格が明記した数ではない**。参考マニュアル本文が言うのは
    「交互作用を見落とす危険を下げるため**高い有意水準を選べ**」という定性的な指示
    だけで、数値は書かれていない。0.25 はソフトウェア側の慣行の多数派で、
    別の実装は 0.05 を既定にしている。α を**大きく**すると `p > alpha` が成りにくく
    なる = **交互作用を残しやすい**ので、0.25 は本文の方針に忠実な(保守的な)側。
    一方で規格の worked example の表は脚注に「α = 0.05 で判定」と書いてあるので、
    **その表を再現すると名乗る検査は `pool_alpha=0.05` を明示して通すべき**である
    (既定値の話と、公表例題の再現条件の話は別)。この例題では F = 0.434 が
    どちらの α でも非有意なので結果は変わらないが、境界付近のデータでは既定の違いが
    EV / AV を数 % 動かす —— 実測でモデル切替は EV を 7.3 % 動かした。
      * ``False`` —— 常に交互作用を残す。
      * ``True`` —— 常にプールする。

    返りの ``interaction_pooled`` / ``interaction_p`` / ``pool_alpha`` に**どちらを
    使ったかを必ず載せる**。黙って切り替えると、同じ道具が同じ工程について別の数字を
    返し、その理由が出力のどこにも残らない。

    ★実測(規格の例題、10 部品 x 3 測定者 x 3 回の 90 点): 交互作用を残すと
    EV = 0.214435、プールすると EV = 0.199933 —— **7.3 % 違う**。選択は p 値の
    閾値で決まるので、データがわずかに動けばモデルが飛ぶ。この例題では
    ``F = 0.4337 / p = 0.9741`` と交互作用がまったく効いていないため、規格は
    プールした側を公表値にしている(その値をこの実装は 3e-7 で再現する)。

    ★門にできる厳密な関係: ``TV^2 == GRR^2 + PV^2`` と ``GRR^2 == EV^2 + AV^2``
    (定義そのもの)、寄与率の合計 100 %、そして**測定者が 1 人のときの EV は
    升目ごとの標本分散の平均に厳密に一致する**(numpy が真値になる)。
    """
    op = "msa_gauge_rr"
    c = _cols(table, op, (part, operator, value))
    v = _numeric(c[value], value, op)
    parts, opers, cells = _balanced_cells(c[part], c[operator], v, op)
    ss, df, (p, o, r), _ = _crossed_anova(cells)

    if pool_interaction not in (True, False, "auto"):
        raise ValueError("%s: pool_interaction must be True, False or \"auto\", got %r"
                         % (op, pool_interaction))
    if not (0.0 < float(pool_alpha) < 1.0):
        raise ValueError("%s: pool_alpha must lie strictly between 0 and 1, got %r"
                         % (op, pool_alpha))

    if o == 1:
        from backend_safe import _notice
        _notice(op, "there is only one operator, so the differences between operators (reproducibility) cannot be measured; it is "
                    "given as 0 and %GRR holds the repeatability alone")
    ms_err = ss["repeatability"] / df["repeatability"]
    ms_int = ss["interaction"] / df["interaction"] if df["interaction"] > 0 else ms_err
    ms_opr = ss["operator"] / df["operator"] if df["operator"] > 0 else 0.0
    ms_prt = ss["part"] / df["part"]

    # 交互作用の F 検定(誤差平均平方で検定する)。自由度が無ければ検定できない。
    p_int = float("nan")
    if df["interaction"] > 0 and df["repeatability"] > 0 and ms_err > 0:
        p_int = float(_scipy_stats().f.sf(ms_int / ms_err, df["interaction"],
                                          df["repeatability"]))
    if pool_interaction == "auto":
        pooled = bool(df["interaction"] > 0 and np.isfinite(p_int)
                      and p_int > float(pool_alpha))
    else:
        pooled = bool(pool_interaction) and df["interaction"] > 0

    if pooled:
        # 交互作用の平方和と自由度を誤差へ畳み込み、交互作用項を 0 にする。
        ms_err = ((ss["interaction"] + ss["repeatability"])
                  / (df["interaction"] + df["repeatability"]))
        ms_int = ms_err

    raw = {
        "repeatability": ms_err,
        "interaction": 0.0 if pooled else ((ms_int - ms_err) / r if df["interaction"] > 0 else 0.0),
        "operator": (ms_opr - ms_int) / (p * r) if df["operator"] > 0 else 0.0,
        "part": (ms_prt - ms_int) / (o * r),
    }
    clamped = {k: bool(val < 0.0) for k, val in raw.items()}
    var = {k: max(float(val), 0.0) for k, val in raw.items()}

    ev = float(np.sqrt(var["repeatability"]))
    av = float(np.sqrt(var["operator"] + var["interaction"]))
    grr = float(np.hypot(ev, av))
    pv = float(np.sqrt(var["part"]))
    tv = float(np.hypot(grr, pv))

    pct_grr = 100.0 * grr / tv if tv > 0 else float("nan")
    ndc = 1.41 * pv / grr if grr > 0 else float("inf")

    out = {
        "component": np.array(["repeatability", "reproducibility", "gauge_rr",
                               "part", "total"], dtype=object),
        "variance": np.array([ev ** 2, av ** 2, grr ** 2, pv ** 2, tv ** 2]),
        "sigma": np.array([ev, av, grr, pv, tv]),
        "pct_study": np.array([100.0 * x / tv if tv > 0 else float("nan")
                               for x in (ev, av, grr, pv, tv)]),
        "pct_contribution": np.array([100.0 * x ** 2 / tv ** 2 if tv > 0 else float("nan")
                                      for x in (ev, av, grr, pv, tv)]),
        "clamped": np.array([clamped["repeatability"],
                             clamped["operator"] or clamped["interaction"],
                             False, clamped["part"], False]),
        "pct_grr": np.array([pct_grr]),
        "ndc": np.array([ndc]),
        # ★どのモデルで出した数字かを必ず載せる(黙って切り替えない)
        "interaction_pooled": np.array([pooled]),
        "interaction_p": np.array([p_int]),
        "pool_alpha": np.array([float(pool_alpha)]),
        "n_parts": np.array([p], dtype=np.int64),
        "n_operators": np.array([o], dtype=np.int64),
        "n_replicates": np.array([r], dtype=np.int64),
    }
    if tolerance is not None:
        tol = float(tolerance)
        if not np.isfinite(tol) or tol <= 0:
            raise ValueError("%s: tolerance must be a positive finite width, got %r"
                             % (op, tolerance))
        out["pct_tolerance"] = np.array([600.0 * grr / tol])     # 6 sigma の幅 / 公差の幅
    return out


def msa_bias_linearity(table, reference="reference", measured="measured"):
    """基準値に対する偏りと、その基準値依存(直線性)(``table``)。

    偏り ``bias = measured - reference`` を基準値に回帰する
    (``bias = intercept + slope * reference``)。傾きが 0 でなければ、測定系は
    測定範囲の**場所によって違う量だけずれている** = 直線性の問題。

    返りは基準値ごとの平均偏り(``ref`` / ``bias_mean`` / ``n``)と、回帰の
    ``intercept`` / ``slope`` / それぞれの標準誤差・t 値・p 値、全体平均偏り。

    ★門にできる厳密な性質: 雑音の無い ``bias = a + b*ref`` を渡すと最小二乗は
    a と b を**厳密に**返す(残差 0)。そのとき標準誤差は 0 なので t は ``inf`` /
    p は 0 —— これは欠陥ではなく完全適合の正しい報告なので、そのまま返す。
    """
    op = "msa_bias_linearity"
    c = _cols(table, op, (reference, measured))
    ref = _numeric(c[reference], reference, op)
    mea = _numeric(c[measured], measured, op)
    if ref.size < 3:
        raise ValueError("%s: need at least 3 measurements to fit a line, got %d"
                         % (op, ref.size))
    if np.ptp(ref) <= 0:
        raise ValueError("%s: every reference value is %g — with a single reference "
                         "the slope is not estimable, so this is a bias study, not a "
                         "linearity study" % (op, float(ref[0])))

    bias = mea - ref
    X = np.column_stack([np.ones_like(ref), ref])
    coef, *_ = np.linalg.lstsq(X, bias, rcond=None)
    resid = bias - X @ coef
    dof = ref.size - 2
    sse = float((resid ** 2).sum())
    mse = sse / dof
    xtx_inv = np.linalg.inv(X.T @ X)
    se = np.sqrt(np.maximum(np.diag(xtx_inv) * mse, 0.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        tval = np.where(se > 0, coef / np.where(se > 0, se, 1.0),
                        np.where(coef == 0.0, 0.0, np.inf * np.sign(coef)))
    _st = _scipy_stats()
    pval = np.array([float(2.0 * _st.t.sf(abs(t), dof)) if np.isfinite(t)
                     else (0.0 if t != 0.0 else 1.0) for t in tval])

    refs = np.unique(ref)
    means = np.array([float(bias[ref == rv].mean()) for rv in refs])
    ns = np.array([int((ref == rv).sum()) for rv in refs], dtype=np.int64)
    return {
        "ref": refs,
        "bias_mean": means,
        "n": ns,
        "term": np.array(["intercept", "slope"], dtype=object),
        "coef": coef.astype(np.float64),
        "se": se.astype(np.float64),
        "t": np.asarray(tval, dtype=np.float64),
        "p": pval.astype(np.float64),
        "bias_overall": np.array([float(bias.mean())]),
        "residual_sd": np.array([float(np.sqrt(mse))]),
        "dof": np.array([dof], dtype=np.int64),
    }


def _cohen_kappa(a, b):
    """2 人分の評価から Cohen のカッパ。``(p_o - p_e)/(1 - p_e)``。"""
    aa = np.asarray(a)
    bb = np.asarray(b)
    n = min(aa.size, bb.size)
    _, mapped = np.unique(np.concatenate([aa, bb]), return_inverse=True)
    ids_a = mapped[:aa.size][:n]
    ids_b = mapped[aa.size:][:n]
    k = int(mapped.max()) + 1 if mapped.size else 0
    count_a = np.bincount(ids_a, minlength=k).astype(np.float64, copy=False)
    count_b = np.bincount(ids_b, minlength=k).astype(np.float64, copy=False)
    p_o = float(np.mean(aa[:n] == bb[:n]))
    p_e = float((count_a @ count_b) / (np.float64(n) * np.float64(n)))
    if p_e >= 1.0:                               # 全員が同じ 1 カテゴリしか使っていない
        return (1.0 if p_o >= 1.0 else float("nan")), p_o, p_e
    return (p_o - p_e) / (1.0 - p_e), p_o, p_e


def msa_attribute_agreement(table, appraiser="appraiser", part="part",
                            rating="rating"):
    """計数値(合否)検査の一致度(``table``)。

    同じ部品を複数の検査員が判定した表から、**検査員の対ごとの Cohen のカッパ**と
    全体の **Fleiss のカッパ**、および素の一致率を返す。

    ★カッパは一致率そのものではない。``kappa = (p_o - p_e)/(1 - p_e)`` で、
    **偶然でも起きる一致 p_e を割り引いた**残りを測る —— 合格率 95 % の工程では
    でたらめに判を押しても素の一致率は 90 % を超えるので、一致率だけ見ると
    「よく合っている」と読めてしまう。

    ★門にできる厳密な値: 全員が同じ判定 → ``kappa = 1``(厳密)。2 人 x 2 カテゴリの
    Cohen のカッパは ``2(ad-bc)/((a+b)(b+d)+(a+c)(c+d))`` という閉形式と一致する。
    独立でたらめな判定では期待値 0(こちらは標本ごとに揺れるので区間で見る)。
    """
    op = "msa_attribute_agreement"
    c = _cols(table, op, (appraiser, part, rating))
    app, prt, rat = c[appraiser], c[part], c[rating]
    apprs = np.unique(app)
    if len(apprs) < 2:
        raise ValueError("%s: need at least 2 appraisers to measure agreement, got %d"
                         % (op, len(apprs)))
    parts = np.unique(prt)
    # 検査員 x 部品 の判定表。1 人が同じ部品を 2 回以上見ている表は拒む(その場合は
    # どの回を使うかで答えが変わる —— 黙って最初の 1 回を採らない)。
    grid = {}
    for a, p_, r_ in zip(app, prt, rat):
        if (a, p_) in grid:
            raise ValueError(
                "%s: appraiser %r rated part %r more than once. Repeated appraisals "
                "measure a different thing (within-appraiser repeatability); pick the "
                "trial you mean instead of letting this op choose one." % (op, a, p_))
        grid[(a, p_)] = r_
    missing = [(a, p_) for a in apprs for p_ in parts if (a, p_) not in grid]
    if missing:
        raise ValueError("%s: %d appraiser/part combination(s) are missing (e.g. %r) — "
                         "agreement is only defined on the parts everyone saw"
                         % (op, len(missing), missing[0]))

    mat = np.array([[grid[(a, p_)] for p_ in parts] for a in apprs], dtype=object)
    pairs, kappas, obs = [], [], []
    for i in range(len(apprs)):
        for j in range(i + 1, len(apprs)):
            k, p_o, _ = _cohen_kappa(mat[i], mat[j])
            pairs.append("%s|%s" % (apprs[i], apprs[j]))
            kappas.append(k)
            obs.append(p_o)

    # Fleiss のカッパ(同じ部品を n 人が見た形)
    cats = np.unique(mat.reshape(-1))
    n_r = len(apprs)
    counts = np.zeros((len(parts), len(cats)), dtype=np.float64)
    cidx = {v: i for i, v in enumerate(cats)}
    for i in range(len(parts)):
        for a in range(n_r):
            counts[i, cidx[mat[a, i]]] += 1.0
    if n_r < 2 or len(cats) < 2:
        fleiss = 1.0 if len(cats) < 2 else float("nan")
        p_bar = 1.0
    else:
        p_i = (np.square(counts).sum(axis=1) - n_r) / (n_r * (n_r - 1))
        p_bar = float(p_i.mean())
        p_j = counts.sum(axis=0) / (len(parts) * n_r)
        p_e = float((p_j ** 2).sum())
        fleiss = (p_bar - p_e) / (1.0 - p_e) if p_e < 1.0 else (
            1.0 if p_bar >= 1.0 else float("nan"))

    all_agree = np.array([len(set(mat[:, i])) == 1 for i in range(len(parts))])
    return {
        "pair": np.array(pairs, dtype=object),
        "kappa": np.array(kappas, dtype=np.float64),
        "observed_agreement": np.array(obs, dtype=np.float64),
        "fleiss_kappa": np.array([float(fleiss)]),
        "overall_agreement": np.array([float(all_agree.mean())]),
        "n_appraisers": np.array([n_r], dtype=np.int64),
        "n_parts": np.array([len(parts)], dtype=np.int64),
        "n_categories": np.array([len(cats)], dtype=np.int64),
    }


# --------------------------------------------------------------------------- #
# GUM(測定の不確かさ)
# --------------------------------------------------------------------------- #
#: 分布の形 -> 半幅を割る数。いずれも分散の定義から出る厳密な値。
_GUM_DIVISOR = {
    "rectangular": np.sqrt(3.0),   # 一様分布 [-a, a] の標準偏差 = a/sqrt(3)
    "uniform": np.sqrt(3.0),
    "triangular": np.sqrt(6.0),    # 三角分布(半幅 a)の標準偏差 = a/sqrt(6)
    "u_shaped": np.sqrt(2.0),      # 逆正弦分布(半幅 a)の標準偏差 = a/sqrt(2)
    "arcsine": np.sqrt(2.0),
    "normal_95": 1.959963984540054,   # 半幅が 95 % 区間として与えられた場合
    "normal_99": 2.5758293035489004,
    "normal_k1": 1.0,              # 半幅が既に標準不確かさ
}


def gum_standard_uncertainty(table, halfwidth="halfwidth", distribution="distribution"):
    """不確かさの成分を**分布の形**から標準不確かさへ直す(``table``)。

    校正証明書や規格が与えるのは「半幅 a」「95 % で ±U」のような形であって標準偏差
    ではない。伝播則が食えるのは標準不確かさだけなので、ここで揃える:

        矩形(一様)  u = a / sqrt(3)      三角      u = a / sqrt(6)
        U 字(逆正弦) u = a / sqrt(2)      normal_95 u = a / 1.959964

    ★どれも分布の分散の定義から出る**厳密**な値で、モンテカルロで標本標準偏差を
    取れば同じ数に収束する(``gum_monte_carlo`` が独立に確かめる)。

    ★★**既定の分布を置かない**。一番よく使うからといって矩形を既定にすると、
    形を書き忘れた成分が黙って a/sqrt(3) になる —— 三角のつもりなら 1.41 倍、
    95 % 区間のつもりなら 1.13 倍ずれた不確かさが、例外を出さずに下流へ流れる。
    """
    op = "gum_standard_uncertainty"
    c = _cols(table, op, (halfwidth, distribution))
    a = _numeric(c[halfwidth], halfwidth, op)
    if (a < 0).any():
        raise ValueError("%s: a half-width cannot be negative" % op)
    kinds = [str(k).lower() for k in c[distribution]]
    bad = sorted({k for k in kinds if k not in _GUM_DIVISOR})
    if bad:
        raise ValueError("%s: unknown distribution(s) %s — known: %s"
                         % (op, bad, sorted(_GUM_DIVISOR)))
    div = np.array([_GUM_DIVISOR[k] for k in kinds], dtype=np.float64)
    return {
        "distribution": np.array(kinds, dtype=object),
        "halfwidth": a,
        "divisor": div,
        "u": a / div,
    }


def _uncertainty_terms(table, op, u, sensitivity):
    c = _cols(table, op, (u, sensitivity))
    uu = _numeric(c[u], u, op)
    cc = _numeric(c[sensitivity], sensitivity, op)
    if (uu < 0).any():
        raise ValueError("%s: a standard uncertainty cannot be negative" % op)
    return uu, cc


def _validate_symmetric_eigenvalues(matrix, op, name):
    """Validate a finite symmetric matrix and return its eigenvalues.

    The covariance and correlation gates use the same symmetric eigensystem
    check.  Looking at the matrix eigenvalues, rather than one projected
    quadratic form, catches an indefinite input before it can produce a
    misleading statistic.
    """
    a = np.asarray(matrix, dtype=np.float64)
    if not np.isfinite(a).all():
        raise ValueError("%s: %s contains NaN or inf" % (op, name))
    if not np.allclose(a, a.T, rtol=0.0, atol=1e-12):
        raise ValueError("%s: %s is not symmetric" % (op, name))
    return np.linalg.eigvalsh(0.5 * (a + a.T))


def _validate_correlation(correlation, n, op):
    """相関行列そのものを検査して (n, n) の float 配列で返す(fail-closed)。

    有限・正方・対称(1e-12)・対角 1・``|r| <= 1``・**半正定値**(最小固有値
    ``>= -1e-12``)。★射影した分散 ``w' R w`` が負でないことは半正定値の証拠に
    ならない(``w`` によっては非半正定値の行列でも正になる)ので、行列自体を見る。
    """
    R = np.asarray(correlation, dtype=np.float64)
    if R.shape != (n, n):
        raise ValueError("%s: correlation must be (%d, %d), got %s" % (op, n, n, R.shape))
    eig = _validate_symmetric_eigenvalues(R, op, "correlation matrix")
    if not np.allclose(np.diag(R), 1.0, rtol=0.0, atol=1e-12):
        raise ValueError("%s: correlation matrix must have 1 on the diagonal" % op)
    if (np.abs(R) > 1.0 + 1e-12).any():
        raise ValueError("%s: correlation coefficients must lie in [-1, 1]" % op)
    lam_min = float(eig.min()) if n else 0.0
    scale = max(float(np.max(np.abs(eig))), np.finfo(np.float64).tiny) if n else 1.0
    if lam_min < -1e-12 * scale:
        raise ValueError(
            "%s: the correlation matrix is not positive semi-definite (smallest "
            "eigenvalue %.3e) — it is not a possible set of correlations, so no "
            "combined uncertainty follows from it." % (op, lam_min))
    return R


def gum_propagate(table, u="u", sensitivity="sensitivity", correlation=None):
    """不確かさの伝播則(GUM 5.2、相関つき)(``table``)。

        u_c^2 = sum_i (c_i u_i)^2 + 2 sum_{i<j} c_i c_j u_i u_j r_ij

    *table* は列 *u*(標準不確かさ)と *sensitivity*(感度係数 ``c_i = df/dx_i``)を
    持つ表。*correlation* に (n, n) の相関行列を渡すと相関項を含める。

    ★門にできる閉形式: ``f = x y`` なら ``c_x = y`` / ``c_y = x`` なので
    ``u_c/|f| = sqrt((u_x/x)^2 + (u_y/y)^2)`` —— 相対不確かさの二乗和。
    相関 ``r = +1`` の 2 成分では ``u_c = |c1 u1 + c2 u2||`` に**厳密に**一致し、
    ``r = -1`` では ``|c1 u1 - c2 u2|``(打ち消し)。無相関なら寄与の合計が
    ``u_c^2`` にぴったり閉じる。

    ★★**相関を無視した誤りの向きは一定ではない**。「独立として扱うと過小評価になる」
    はよく言われるが、**偽である**。規格の worked example(電圧・電流・位相差から
    抵抗とリアクタンスを同時に出す例、3 量すべてに相関がある)で相関を落として測ると:

        u_c(R)  0.0702 -> 0.1945   **2.8 倍の過大**
        u_c(X)  0.2961 -> 0.2009   過小
        u_c(Z)  0.2367 -> 0.2041   過小

    同じ 1 つのデータで、量によって向きが逆に出る —— 感度係数の符号と相関の符号の
    積で決まるので、当たり前といえば当たり前だが、「安全側に外れる」と思って相関を
    省くと **R では 3 倍近く過大な不確かさを報告**することになる。
    """
    op = "gum_propagate"
    uu, cc = _uncertainty_terms(table, op, u, sensitivity)
    n = uu.size
    contrib = (cc * uu) ** 2
    cov_total = 0.0
    if correlation is not None:
        R = _validate_correlation(correlation, n, op)
        w = cc * uu
        cov_total = float(w @ R @ w - (w ** 2).sum())
    uc2 = float(contrib.sum() + cov_total)
    # 行列は上で半正定値と確認済みなので、ここで負になるのは丸めだけ。項の大きさに
    # 対する相対許容で 0 に倒し、それを超えて負なら(あり得ないが)拒否する。
    scale = float(contrib.sum() + abs(cov_total))
    tol0 = 1e-12 * scale
    if uc2 < -tol0:
        raise ValueError("%s: the propagated variance came out negative (%.3e) from a "
                         "positive semi-definite matrix — numerical breakdown" % (op, uc2))
    if abs(uc2) <= tol0:
        uc2 = 0.0
    uc = float(np.sqrt(uc2))
    # ★★**破綻は警告でなく構造で返す**。感度係数がすべて 0 になると、入力に
    #   不確かさがあるのに合成不確かさが 0 になる —— 規格の比較損失の例
    #   (``dY = X1^2 + X2^2`` を ``x_i = 0`` で評価)がまさにこれで、
    #   ``c_i = 2 x_i = 0`` だから 1 次近似は「不確かさゼロ」と答える。数式としては
    #   正しいが**測定の主張としては嘘**で、モンテカルロは同じ状況で ``u = 50e-6``
    #   を返す。0 を返すこと自体は止めない(それが伝播則の答えなので)が、
    #   ``guf_valid=False`` と ``invalid_reasons=["stationary_point"]`` を**結果に
    #   同伴させる**。警告にすると握りつぶされ、呼んだ側は「測定が完璧だった」と読む。
    #
    #   ★**この検出条件そのものは本実装の判断であって、規格が列挙したものではない**。
    #   規格が定めるのは線形モデルの 3 条件(Welch-Satterthwaite の適用可否 /
    #   有限自由度の入力が独立であること / 出力分布が正規または t で近似できること)と
    #   非線形モデルの 5 条件(最良推定値の近傍で連続微分可能 / 適切な次数の全微分で
    #   成立 / 高次項に関わる入力が独立 / その分布が正規 / 落とした高次項が無視できる)
    #   で、「感度が全部 0」「区間が定義域を出る」という**判定手順は書かれていない**。
    #   ここで実装したのは、その条件が破れたときに**観測される形**のほうである
    #   —— 停留点は高次項が支配する特殊例、負側への張り出しは正規近似の破綻の現れ。
    reasons = []
    notes = []
    if uc2 == 0.0 and (uu > 0).any():
        # ★停留点 = 不確かさのある入力の 1 次感度が**すべて**0(高次項が支配する)。
        #   感度が非 0 なのに分散が 0 なのは、相関による**厳密な打ち消し**
        #   (X1 = X2 で Y = X1 - X2)で、u = 0 が正しい答え —— 妥当として note を付ける。
        if np.all(cc[uu > 0] == 0.0):
            reasons.append("stationary_point")
        else:
            notes.append("exact_cancellation")
    return {
        "u": uu,
        "sensitivity": cc,
        "contribution": contrib,
        # ★破綻は**警告でなく構造**で返す(警告は握りつぶされる/ログに消える)
        "guf_valid": np.array([not reasons]),
        "invalid_reasons": np.array(reasons, dtype=object),
        "note": np.array(notes, dtype=object),
        "pct_contribution": 100.0 * contrib / uc2 if uc2 > 0 else np.full(n, float("nan")),
        "covariance_term": np.array([cov_total]),
        "u_combined": np.array([uc]),
    }


def _ws_groups(base, nu, correlation, op):
    """Welch-Satterthwaite に渡す (分散の項, 自由度) の組。

    相関なし: 成分ごとに ``((c_i u_i)^2, nu_i)``(従来どおり)。相関あり: 非零の相関で
    つながった成分の群ごとに ``(w_g' R_g w_g, min nu_g)``(:func:`gum_expanded` の ★★)。
    """
    terms = np.asarray(base["contribution"], dtype=np.float64)       # (c_i u_i)^2
    if correlation is None:
        return terms, nu
    n = terms.size
    R = _validate_correlation(correlation, n, op)
    linked = (R != 0.0)
    np.fill_diagonal(linked, False)
    if not linked.any():
        return terms, nu
    w = np.asarray(base["sensitivity"], dtype=np.float64) * np.asarray(base["u"], dtype=np.float64)
    group = -np.ones(n, dtype=np.int64)
    g = 0
    for i in range(n):                      # 連結成分(非零の相関でつながった成分)
        if group[i] >= 0:
            continue
        stack = [i]
        group[i] = g
        while stack:
            j = stack.pop()
            for k in np.nonzero(linked[j])[0]:
                if group[k] < 0:
                    group[k] = g
                    stack.append(int(k))
        g += 1
    var_g = np.empty(g)
    nu_g = np.empty(g)
    for k in range(g):
        idx = np.nonzero(group == k)[0]
        wg = w[idx]
        var_g[k] = max(float(wg @ R[np.ix_(idx, idx)] @ wg), 0.0)
        nu_g[k] = float(np.min(nu[idx]))
    return var_g, nu_g


def gum_expanded(table, u="u", sensitivity="sensitivity", dof="dof", level=0.95,
                 correlation=None, estimate=None, lower_bound=None, upper_bound=None):
    """Welch-Satterthwaite の有効自由度と包含係数 k、拡張不確かさ U(``table``)。

        nu_eff = u_c^4 / sum_i (c_i u_i)^4 / nu_i        U = k u_c,  k = t_{p}(floor(nu_eff))

    ★門にできる厳密な性質が 3 つある:

      * 成分が 1 つだけなら ``nu_eff == nu``(厳密)。
      * ``nu_eff >= min_i nu_i`` が**常に**成り立つ。証明は
        ``sum u_i^4/nu_i <= (1/nu_min) sum u_i^4 <= (1/nu_min)(sum u_i^2)^2``。
        有効自由度が最小の成分より小さくなったら計算が壊れている。
      * すべての自由度が無限大なら ``k`` は正規分布の分位点へ収束する
        (95 % で 1.959964)。

    無限自由度(既知の定数など)は ``numpy.inf`` を入れる。

    ★★**相関があるときの自由度**。Welch-Satterthwaite(GUM G.4.1)は入力が**独立**で
    あることを前提にした式で、相関項を含む ``u_c`` にそのまま当てると自由度を水増し
    する(等しい 2 成分・各 nu=4・r=+1 で nu_eff=32 —— 予算の自由度の総和 8 を超える)。
    負の相関では逆に 1 未満へ潰れる。そこで *correlation* に非零の非対角があるときは、
    非零の相関でつながった成分を 1 つの群にまとめ、群の分散 ``w_g' R_g w_g``
    (``w = c u``)と群の自由度 ``min_{i in g} nu_i`` で Welch-Satterthwaite を組む::

        nu_eff = u_c^4 / sum_g (w_g' R_g w_g)^2 / min_{i in g} nu_i

    根拠: 同じ測定から推定した相関する成分(共分散行列が Wishart、自由度 nu 共通)では、
    合成分散の推定量は厳密に ``sigma^2 chi^2_nu / nu`` で、有効自由度は ``r`` に依らず
    ``nu`` そのもの(Willink, *Metrologia* 44:340, 2007 の一般化 Welch-Satterthwaite で
    r=+1 の等しい 2 成分が nu になるのと一致)。自由度の違う成分が相関する場合は最小値を
    取る —— 安全側(k を大きく)に倒す本実装の規則であって、規格の式ではない。
    相関がすべて 0(または単位行列)なら群は全部 1 成分で、従来の式と同じ値になる。
    """
    op = "gum_expanded"
    base = gum_propagate(table, u=u, sensitivity=sensitivity, correlation=correlation)
    nu = np.asarray(_component_col(table, op, dof, base["u"].size), dtype=np.float64)
    # ★ NaN は ``nu <= 0`` をすり抜け、下の isfinite で「無限大」扱いになっていた
    #   (dof=[4, nan] で nu_eff 16 = 自由度を水増しし k を小さく)。欠測は拒否する。
    if np.isnan(nu).any():
        raise ValueError("%s: degrees of freedom contain NaN (a missing value is not "
                         "infinite — use numpy.inf only for a component known exactly)" % op)
    if (nu <= 0).any():
        raise ValueError("%s: degrees of freedom must be positive (use numpy.inf for "
                         "a component known exactly)" % op)
    if not (0.0 < float(level) < 1.0):
        raise ValueError("%s: level must lie strictly between 0 and 1, got %r"
                         % (op, level))
    uc = float(base["u_combined"][0])
    terms, nu_terms = _ws_groups(base, nu, correlation, op)
    with np.errstate(divide="ignore", invalid="ignore"):
        denom = float(np.nansum(np.where(np.isfinite(nu_terms), terms ** 2 / nu_terms, 0.0)))
    # 分子は群の分散の和の 2 乗(= u_c^4)。sqrt を経た u_c を 4 乗すると丸めで
    # 4.0 が 3.9999999 になり、下の切り捨てで自由度が 1 落ちる(r=0.5 の 2 成分で実測)。
    nu_eff = float("inf") if denom <= 0 else float(np.sum(terms)) ** 2 / denom
    _st = _scipy_stats()
    # ★規格は「nu_eff が整数でなければ**次に小さい整数へ切り捨ててから** t を引く」
    #   ことを要求する(安全側に倒すため)。16.64 のまま引くと k = 2.1132、
    #   切り捨てて 16 で引くと 2.1199 —— 公表例題の 2.12 は後者。0.3 % の差だが、
    #   拡張不確かさは報告書に載る数字なので規格どおりに倒す。切り捨て前の値も
    #   ``dof_effective`` に残す(どこで丸めたかが見えないと追えない)。
    if not np.isfinite(nu_eff):
        nu_used = float("inf")
        k = float(_st.norm.ppf(0.5 * (1.0 + level)))
    else:
        # 整数になるはずの nu_eff が丸めで 14.999999999999998 になることがある。
        # 相対 1e-12 以内に整数があればその整数、無ければ切り捨て(1e-12 を足してから
        # 切り捨てると、1e12 を超える自由度が元の値より大きくなる)。
        nearest = float(np.rint(nu_eff))
        nu_used = nearest if abs(nu_eff - nearest) <= 1e-12 * nu_eff else float(np.floor(nu_eff))
        if nu_used < 1.0:
            raise ValueError(
                "%s: the effective degrees of freedom came out below 1 (%.3f). No "
                "coverage factor follows from that — the uncertainty budget is "
                "dominated by a component with almost no degrees of freedom." % (op, nu_eff))
        k = float(_st.t.ppf(0.5 * (1.0 + level), nu_used))
    reasons = list(base["invalid_reasons"])
    out = {
        "u_combined": np.array([uc]),
        "dof_effective": np.array([nu_eff]),
        "dof_used": np.array([nu_used]),
        "coverage_factor": np.array([k]),
        "level": np.array([float(level)]),
        "expanded": np.array([k * uc]),
    }
    if estimate is not None:
        try:
            y = float(estimate)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("%s: estimate must be a finite real number, got %r" % (op, estimate)) from None
        if not np.isfinite(y):
            raise ValueError("%s: estimate must be a finite real number, got %r" % (op, estimate))
        bounds = {}
        for name, bound in (("lower_bound", lower_bound), ("upper_bound", upper_bound)):
            if bound is None:
                continue
            try:
                value = float(bound)
            except (TypeError, ValueError, OverflowError):
                raise ValueError("%s: %s must be a finite real number, got %r" %
                                 (op, name, bound)) from None
            if not np.isfinite(value):
                raise ValueError("%s: %s must be a finite real number, got %r" %
                                 (op, name, bound))
            bounds[name] = value
        if ("lower_bound" in bounds and "upper_bound" in bounds and
                bounds["lower_bound"] > bounds["upper_bound"]):
            raise ValueError("%s: lower_bound must not exceed upper_bound" % op)
        lo, hi = y - k * uc, y + k * uc
        out["low"] = np.array([lo])
        out["high"] = np.array([hi])
        # ★**区間が定義域を出たら、それは測定の主張でなく近似の破綻**。
        #   比較損失(二乗の和)は構成上非負なのに、規格の例題では伝播則の 95 %
        #   区間が [-96, +296]e-6 と負側へ張り出す。伝播則は出力を正規と見なすので
        #   境界を知らない —— 知っているのは呼ぶ側だけなので、境界を渡されたときに
        #   限って検査する(既定で勝手に 0 を下限と仮定はしない)。
        if (("lower_bound" in bounds and lo < bounds["lower_bound"] - 1e-15) or
                ("upper_bound" in bounds and hi > bounds["upper_bound"] + 1e-15)):
            reasons.append("infeasible_interval")
    out["guf_valid"] = np.array([not reasons])
    out["invalid_reasons"] = np.array(reasons, dtype=object)
    return out


def _std_inverse_cdf(kind, p):
    """平均 0・標準偏差 1 に標準化した分布の逆累積分布関数(``p`` は (0, 1))。"""
    if kind in ("rectangular", "uniform"):
        return (2.0 * p - 1.0) * np.sqrt(3.0)
    if kind == "triangular":
        x = np.where(p < 0.5, -1.0 + np.sqrt(2.0 * p), 1.0 - np.sqrt(2.0 * (1.0 - p)))
        return x * np.sqrt(6.0)
    if kind in ("u_shaped", "arcsine"):
        return np.cos(np.pi * (1.0 - p)) * np.sqrt(2.0)
    raise ValueError("unknown distribution %r" % kind)          # pragma: no cover


def _legacy_draw(rng, kind, n):
    """相関なしの従来の引き方(乱数列を変えないために残す)。"""
    if kind in ("rectangular", "uniform"):
        return rng.uniform(-1.0, 1.0, n) * np.sqrt(3.0)
    if kind == "triangular":
        return rng.triangular(-1.0, 0.0, 1.0, n) * np.sqrt(6.0)
    if kind in ("u_shaped", "arcsine"):
        return np.cos(rng.uniform(0.0, np.pi, n)) * np.sqrt(2.0)
    raise ValueError("unknown distribution %r" % kind)          # pragma: no cover


def _mixing_matrix(R):
    """``A A' = R`` となる A。正定値は Cholesky、特異な半正定値は固有分解(負の丸めは落とす)。"""
    try:
        return np.linalg.cholesky(R)
    except np.linalg.LinAlgError:
        lam, V = np.linalg.eigh(0.5 * (R + R.T))
        return V * np.sqrt(np.clip(lam, 0.0, None))


def _mc_standardised(kinds, correlation, n, seed, op):
    """標準化(平均 0・標準偏差 1)した入力標本 (n, m) を作る。

    相関なし: 従来どおり成分ごとに独立に引く。相関あり: 正規成分だけなら多変量正規。
    正規でない成分を含むなら **ガウス copula** —— 相関行列で多変量正規 ``g`` を作り、
    ``u = Phi(g)`` で一様にしてから各成分の逆累積分布関数に通す。線形に混ぜると
    矩形が台形になって指定した周辺分布が壊れる(95 % 半幅 1.645 が 1.885)が、
    copula なら周辺分布は厳密に保たれる。ただし指定した相関係数は**正規スコアの
    相関**で、出力の Pearson 相関とは(非正規成分では)わずかに違う。
    特異(完全相関)な半正定値行列は固有分解で扱う(退化した正規分布は存在する)。
    """
    m = len(kinds)
    rng = np.random.default_rng(int(seed))
    R = None if correlation is None else _validate_correlation(correlation, m, op)
    z = np.empty((n, m), dtype=np.float64)
    is_normal = [k == "normal" or k.startswith("normal_") for k in kinds]
    if R is None or all(is_normal):
        for i, kind in enumerate(kinds):
            z[:, i] = rng.standard_normal(n) if is_normal[i] else _legacy_draw(rng, kind, n)
        if R is not None:
            z = z @ _mixing_matrix(R).T
        return z
    from scipy.special import ndtr
    g = rng.standard_normal((n, m)) @ _mixing_matrix(R).T
    p = np.clip(ndtr(g), 1e-16, 1.0 - 1e-16)
    for i, kind in enumerate(kinds):
        z[:, i] = g[:, i] if is_normal[i] else _std_inverse_cdf(kind, p[:, i])
    return z


def _mc_samples(table, correlation, n, seed, distribution="dist"):
    """入力標本そのもの(標準化、(n, m))—— 周辺分布と相関の検査用。"""
    kinds = [str(k).lower() for k in table[distribution]]
    return _mc_standardised(kinds, correlation, int(n), seed, "gum_monte_carlo")


def _mc_standardised_blocks(kinds, correlation, n, seed, op):
    """標準化した入力を、64 MiB 以下の行ブロックとして順に返す。"""
    from scipy.special import ndtr

    m = len(kinds)
    rng = np.random.default_rng(int(seed))
    R = None if correlation is None else _validate_correlation(correlation, m, op)
    mixing = None if R is None else _mixing_matrix(R)
    is_normal = [k == "normal" or k.startswith("normal_") for k in kinds]
    # g・p・z が同時に存在する最悪時にも、標準化行列用の一時領域を 64 MiB に抑える。
    block_rows = max(1, min(32_768,
                            (64 * 1024 ** 2) // (3 * np.dtype(np.float64).itemsize * m)))
    for start in range(0, n, block_rows):
        rows = min(block_rows, n - start)
        if R is not None:
            g = rng.standard_normal((rows, m)) @ mixing.T
            if all(is_normal):
                yield g
                continue
            p = np.clip(ndtr(g), 1e-16, 1.0 - 1e-16)
            z = np.empty_like(g)
            for i, kind in enumerate(kinds):
                z[:, i] = g[:, i] if is_normal[i] else _std_inverse_cdf(kind, p[:, i])
            yield z
            continue
        z = np.empty((rows, m), dtype=np.float64)
        for i, kind in enumerate(kinds):
            z[:, i] = (rng.standard_normal(rows) if is_normal[i]
                       else _legacy_draw(rng, kind, rows))
        yield z


def gum_monte_carlo(table, u="u", sensitivity="sensitivity", n=200_000, seed=0,
                    level=0.95, correlation=None, distribution=None,
                    value=None, power=None, stream=False):
    """GUM 補遺 1(JCGM 101)のモンテカルロ伝播(``table``)。

    各入力量を分布から引いて ``y = sum_i c_i x_i`` を作り、標本から標準不確かさと
    最短の包含区間を返す。既定は正規分布で、*distribution* に列名を渡すと
    ``gum_standard_uncertainty`` と同じ形の名前(rectangular / triangular / ...)を
    成分ごとに指定できる(半幅ではなく**標準不確かさ**を持つ分布を作る)。

    *value* と *power* に列名を渡すと **冪モデル** を回す:

        y = sum_i c_i (x_i + e_i)^{p_i}

    (``e_i`` が分布から引いた揺らぎ。既定は ``x_i = 0`` / ``p_i = 1`` = 線形。)
    冪までに絞ったのは、台帳に載る op は**宣言的**でなければならず、任意の関数を
    受け取れないため —— それでも規格の非線形の例(二乗の和)はこれで表現でき、
    伝播則が破綻する場面を再現できる。

    ★これは ``gum_propagate`` の**独立な検算**である。伝播則は偏微分と分散の代数、
    こちらは乱数の標本 —— 導出も実装も別なので、線形モデルでは
    ``u_mc -> u_c``(1/sqrt(n) の速さ)に近づくはずで、近づかなければどちらかが
    壊れている。相関は Cholesky(特異な半正定値は固有分解)で入れるので、伝播則の相関項とは別の経路を通る。
    ★正規でない入力に相関を与えるときは**ガウス copula**(``_mc_standardised``)で
    入れるので、各入力の周辺分布は指定した形のまま(矩形は矩形)で、*correlation* は
    正規スコアの相関として働く。完全相関(特異)の行列も退化した正規分布として扱う。

    ★★**非線形では両者が食い違うのが正しい**。規格の例(比較損失
    ``dY = X1^2 + X2^2``、各 ``u = 0.005``)を ``x1 = x2 = 0`` で回すと:

        伝播則   感度 ``c_i = 2 x_i`` が**両方 0** になるので ``u_c = 0``、区間 [0, 0]
        モンテカルロ  ``dy = 50e-6``、``u = 50e-6``、区間 ``[0, 150e-6]``

    伝播則は「不確かさゼロ」と答える —— これは実装の誤りではなく、**1 次近似が
    極値で情報を失う**という手法そのものの限界。こういう場面があるから補遺 1 の
    モンテカルロが要る。``x1 = 0.010`` では伝播則の区間が ``[-96, +296]e-6`` と
    **負の損失**を含み(物理的にありえない)、``x1 = 0.050`` まで離れると
    ``[1520, 3480]`` 対 ``[1590, 3543]`` と近づく。

    ★★**正規分布でない入力では、包含区間は ``k u_c`` と一致しない**。矩形分布を
    足し合わせると中心極限定理で正規に近づくが、成分が 1 つだけなら最短 95 % 区間の
    半幅は **``0.95 a``**(支持の端 ``a`` ではない —— 95 % ぶんの幅しか要らない)で、
    ``k u = 1.96 a/sqrt(3) = 1.1316 a`` より**狭い**。比は
    ``1.959964/(sqrt(3) x 0.95) = 1.1911`` という閉形式で、実測 1.1914。
    これは欠陥ではなく**伝播則が分布の形を捨てている**ことの現れなので、両方返して
    読み手に見せる(この 0.95 を最初 ``a`` と思い込んで門を誤らせた)。

    Args:
        stream: 独立な線形モデルでは成分ごと、それ以外では行ブロックごとに計算する。
            後者の標準化行列用一時領域は 64 MiB 以下。乱数と行列積の区切りが既定経路と
            異なるため、同じ seed でも結果はビット一致せず、既定は従来経路のまま。
    """
    op = "gum_monte_carlo"
    uu, cc = _uncertainty_terms(table, op, u, sensitivity)
    m = uu.size
    n = require_int_param(n, "n", op, minimum=1000)
    kinds = ["normal"] * m
    if distribution is not None:
        col = _component_col(table, op, distribution, m)
        kinds = [str(k).lower() for k in col]
        known = set(_GUM_DIVISOR) | {"normal"}
        bad = sorted({k for k in kinds if k not in known})
        if bad:
            raise ValueError("%s: unknown distribution(s) %s" % (op, bad))

    xs = np.zeros(m, dtype=np.float64)
    if value is not None:
        xs = _numeric(_component_col(table, op, value, m), value, op)
    ps = np.ones(m, dtype=np.float64)
    if power is not None:
        ps = _numeric(_component_col(table, op, power, m), power, op)
        if (ps <= 0).any() or not np.equal(ps, np.floor(ps)).all():
            raise ValueError("%s: power must be a positive whole number per component "
                             "(fractional powers of a negative sample are undefined)" % op)
    if stream and correlation is None and value is None and power is None:
        rng = np.random.default_rng(int(seed))
        y = np.zeros(n, dtype=np.float64)
        for kind, weight in zip(kinds, cc * uu):
            normal = kind == "normal" or kind.startswith("normal_")
            draw = rng.standard_normal(n) if normal else _legacy_draw(rng, kind, n)
            y += draw * weight
    elif stream:
        y = np.empty(n, dtype=np.float64)
        start = 0
        for z in _mc_standardised_blocks(kinds, correlation, n, seed, op):
            stop = start + z.shape[0]
            if value is None and power is None:
                y[start:stop] = z @ (cc * uu)
            else:
                y[start:stop] = ((xs + z * uu) ** ps) @ cc
            start = stop
    elif value is None and power is None:
        z = _mc_standardised(kinds, correlation, n, seed, op)
        y = z @ (cc * uu)                    # 線形(既定)—— 従来と同じ経路
    else:
        z = _mc_standardised(kinds, correlation, n, seed, op)
        y = ((xs + z * uu) ** ps) @ cc

    u_mc = float(y.std(ddof=1))
    lo, hi = _shortest_interval(y, float(level))
    return {
        "u_monte_carlo": np.array([u_mc]),
        "mean": np.array([float(y.mean())]),
        "low": np.array([lo]),
        "high": np.array([hi]),
        "half_width": np.array([0.5 * (hi - lo)]),
        "level": np.array([float(level)]),
        "n": np.array([n], dtype=np.int64),
    }


def gum_validate(guf, mcm, ndig=2):
    """モンテカルロの結果で伝播則の結果を**検証**する(``table``)。

    *guf* は ``gum_expanded``(``estimate`` を渡して区間を出したもの)、*mcm* は
    ``gum_monte_carlo`` の返り。手続きは規格 8.1.3 のとおり:

      1. ``u(y)`` に対応する**数値許容差** ``delta`` を作る。``z`` を
         ``c x 10^l``(``c`` は *ndig* 桁の整数)の形に書いたとき ``delta = 0.5 x 10^l``。
      2. ``dlow = |y - U - y_low|`` と ``dhigh = |y + U - y_high|`` を求める
         —— 比べるのは**カバレッジ区間の端点**であって ``U`` そのものではない。
      3. 両方が ``delta`` 以下なら、そのインスタンスで伝播則は検証されたとする。

    ★**「一致した」と「一致すべきだった」を混同しない**。この op が返すのは
    *ndig* 桁で見たときの一致であって、真偽ではない。*ndig* を上げれば同じ数字でも
    不一致になる —— 実測(加法モデル、矩形入力、端点差 0.04):

        ndig=1 -> delta 0.5    一致
        ndig=2 -> delta 0.05   一致(きわどい)
        ndig=3 -> delta 0.005  **不一致**

    つまり ndig は「どこまでの桁を主張するか」であり、**主張を強くすれば伝播則は
    検証に落ちる**。既定の 2 は規格が典型と述べる値(1 か 2)の上側。

    ★★**出力が対称なとき**、端点で比べるのは幅で比べるより本質的に厳しい。最短区間の
    幅 ``W(a) = F(a+w) - F(a)`` は対称分布の中央で ``W' = 0`` かつ曲率が小さい
    **平らな谷**になるので、幅は精度よく決まるのに ``argmin``(位置)が定まらない。
    4 成分の加法モデル(正規)で種 12 本ずつ測った実測:

        n           半幅の標準偏差      区間の中心の標準偏差   比
        200,000     0.0054              0.0284                 5.2
        1,000,000   0.0035              0.0146                 4.1
        5,000,000   0.0011              0.0114                10.0

    ★**これは対称(または近対称)の出力に限った話**である。歪んだ出力では最適点が
    一意に強く決まるので位置も普通に ``1/sqrt(n)`` で収束する —— 同じ測り方で
    二乗の和(強い歪み)を測ると **位置 sd / 幅 sd の比は 1.0**(n=200,000 でも
    n=1,000,000 でも)。規格の比較損失の例でモンテカルロが公表値に素直に乗るのは
    そのため。

    したがって ``dlow`` / ``dhigh`` が大きいとき、**出力が対称なら**それは伝播則の
    誤りではなくモンテカルロの位置決めの揺れであることが多い。理論上は厳密に
    一致するはずの正規入力でも ``ndig=3``(``delta=0.005``)は n=5,000,000 で
    5 本中 2 本しか通らない。

    ★区間の推定器そのものに偏りは無い。1 成分・正規の厳密解(半幅 1.959964)に対し
    実測の偏りは n=50,000 で −0.0060、n=5,000,000 で **−0.000008** まで縮み、
    標準偏差も ``1/sqrt(n)`` に従う(0.0086 → 0.0009)。

    ★検証用のモンテカルロは ``delta/5`` の精度まで回すことが規格の推奨で、試行数の
    目安は ``M >= 10^4 / (1 - p)``(95 % なら 2 x 10^5)。
    """
    op = "gum_validate"
    for name, tb in (("guf", guf), ("mcm", mcm)):
        if not isinstance(tb, dict):
            raise ValueError("%s: %s must be a table (a dict of columns), got %s"
                             % (op, name, type(tb).__name__))
    need_guf = ("u_combined", "expanded", "low", "high")
    missing = [c for c in need_guf if c not in guf]
    if missing:
        raise ValueError(
            "%s: the guf table lacks %s — call gum_expanded with estimate=... so that "
            "it produces a coverage interval to compare (this procedure compares "
            "interval endpoints, not the expanded uncertainty)" % (op, missing))
    missing = [c for c in ("low", "high") if c not in mcm]
    if missing:
        raise ValueError("%s: the mcm table lacks %s" % (op, missing))

    ndig = int(ndig)
    if ndig < 1:
        raise ValueError("%s: ndig must be at least 1, got %r" % (op, ndig))
    uy = float(guf["u_combined"][0])
    if not np.isfinite(uy) or uy <= 0.0:
        raise ValueError(
            "%s: the numerical tolerance is built from u(y), which is %r here. With no "
            "spread there is no tolerance to compare against — this is exactly the "
            "stationary-point case the propagation law cannot describe." % (op, uy))
    # JCGM 101 8.1.3: u(y) を *ndig* 桁に**丸めてから** c x 10^l(c は ndig 桁の整数)と
    # 書き、delta = 0.5 x 10^l。丸めで桁が繰り上がる(ndig=2 で 0.0996 -> 0.10 = 10 x 10^-2)
    # と l も 1 つ上がる。以前は floor(log10 u) だけで作り、0.0996 で delta 0.0005
    # (正しくは 0.005)と 10 倍厳しくなっていた(敵対的検証 2026-11-05 S4)。
    lo_e = int(np.floor(np.log10(abs(uy)))) - (ndig - 1)
    if round(abs(uy) / 10.0 ** lo_e) >= 10 ** ndig:
        lo_e += 1
    delta = 0.5 * 10.0 ** lo_e

    dlow = abs(float(guf["low"][0]) - float(mcm["low"][0]))
    dhigh = abs(float(guf["high"][0]) - float(mcm["high"][0]))
    return {
        "agree": np.array([bool(dlow <= delta and dhigh <= delta)]),
        "dlow": np.array([dlow]),
        "dhigh": np.array([dhigh]),
        "delta": np.array([delta]),
        "ndig": np.array([ndig], dtype=np.int64),
        "u_y": np.array([uy]),
    }


def _shortest_interval(y: np.ndarray, level: float):
    """標本の最短包含区間(GUM 補遺 1 の推奨。非対称な分布でこれが効く)。"""
    if not (0.0 < level < 1.0):
        raise ValueError("gum_monte_carlo: level must lie strictly between 0 and 1")
    s = np.sort(y)
    n = s.size
    # JCGM 101 7.7.2: q = pM if pM is an integer, otherwise the integer part of
    # pM + 1/2 (round half up). floor(pM) undercovered by one order statistic when the
    # fractional part was >= 1/2 (red-team 2026-11-05, checked against the standard).
    q = int(np.floor(level * n + 0.5))
    if q < 1:
        raise ValueError("gum_monte_carlo: level too small for n=%d" % n)
    if q >= n:
        raise ValueError("gum_monte_carlo: level %r too large for n=%d (q=%d leaves no "
                         "interval to choose)" % (level, n, q))
    widths = s[q:] - s[:n - q]
    i = int(np.argmin(widths))
    return float(s[i]), float(s[i + q])


# --------------------------------------------------------------------------
# MT-method (Mahalanobis-Taguchi)
# --------------------------------------------------------------------------
# Why this sits next to `spc_hotelling_t2` rather than replacing it: both chart
# several correlated measurements jointly, but they answer different questions and
# are scaled differently. Hotelling asks "is this observation outside the control
# region of the sample I estimated from?" and its limit comes from a Beta / F /
# chi-square distribution depending on the phase. The MT-method asks "how far is this observation from a *unit space*
# of known-good product, in units where the unit space itself averages one?" — the
# scale is the reference population, not a distributional tail. That reference
# framing is what lets a line set a single threshold (commonly 3) and keep it
# across products, and it is why the method is standard practice in quality
# engineering. Provenance: Taguchi & Jugulum, *The Mahalanobis-Taguchi Strategy*
# (2002); Taguchi, Chowdhury & Wu, *The Mahalanobis-Taguchi System* (2001).
#
# The exact identity that makes these operators checkable (derived, not fitted):
# standardise with the ddof=1 standard deviation, so ``z_i = (x_i - m)/s``, and let
# ``R`` be the correlation matrix of the same data. Then
#
#     (1/N) sum_i z_i' R^-1 z_i = tr(R^-1 (1/N) sum_i z_i z_i')
#                              = tr(R^-1 ((N-1)/N) R) = ((N-1)/N) p
#
# because ``(1/N) sum_i z_i z_i' = ((N-1)/N) R`` exactly (the ddof=1 divisor in the
# standardisation is N-1 while the outer average divides by N). Dividing by ``p``,
#
#     mean of MD^2 over the unit space == (N-1)/N        <- exact, to float error
#
# which is the quantitative form of the textbook statement "the unit space has an
# average Mahalanobis distance of 1": it is 1 only in the limit, and the deficit is
# exactly 1/N. A test that pins 1.0 would be wrong for every finite sample; a test
# that pins (N-1)/N is right for all of them.


def _mt_unit_space(arr: np.ndarray, op: str):
    """Mean, ddof=1 standard deviation and inverse correlation of *arr*.

    A feature with zero spread carries no information. Rather than dividing by
    zero (or refusing the whole matrix), its standard deviation is set to 1 and
    its correlation row/column to the identity contribution (so the matrix stays
    invertible), and its row/column of the *inverse* correlation is zeroed, so
    the feature contributes exactly nothing to the distance of any observation.
    The count of such features is reported, because silently ignoring a dead
    sensor is how a unit space starts lying.
    """
    mean = arr.mean(axis=0)
    std = arr.std(axis=0, ddof=1)
    # ★"no spread" is not "std == 0.0". A column holding one repeated value leaves
    #   rounding dust behind: 4.2 stored 200 times gives std = 1.3e-14, not zero
    #   (measured). Dividing by that dust amplifies it into a distance of nonsense,
    #   and the absolute test never fires. Put the floor at the *relative* scale of
    #   the column, below which a spread cannot be represented in the data itself.
    #   ★The scale is the column's own largest magnitude — never an absolute 1. With
    #   max(|mean|, 1) the floor was absolute below |mean| = 1, so the same parts in
    #   farads (1 pF +- 0.01 pF) were declared flat and an 8-sigma part scored MD 0.05
    #   while in pF it scored 4.8 (red-team 2026-11-05 S5). MD is unit-free; so is this.
    floor = np.finfo(float).eps * 64.0 * np.abs(arr).max(axis=0)
    flat = np.asarray(std <= floor).reshape(-1)
    n_flat = int(flat.sum())
    if n_flat:
        std = std.copy()
        std[flat] = 1.0
    z = (arr - mean) / std
    p = arr.shape[1]
    if p == 1:
        corr = np.ones((1, 1), dtype=float)
    else:
        with np.errstate(divide="ignore", invalid="ignore"):
            corr = np.atleast_2d(np.corrcoef(z, rowvar=False))
        if not np.all(np.isfinite(corr)):
            corr = np.nan_to_num(corr, nan=0.0, posinf=0.0, neginf=0.0)
            np.fill_diagonal(corr, 1.0)
    try:
        inv_corr = np.linalg.inv(corr)
    except np.linalg.LinAlgError:
        # Perfectly collinear features make the correlation matrix singular. The
        # pseudo-inverse keeps the distance defined (the collinear directions add
        # nothing) instead of failing a whole production run; the caller is told.
        inv_corr = np.linalg.pinv(corr)
        singular = True
    else:
        singular = False
    # A numerical inverse of a symmetric correlation matrix can differ from its
    # transpose by several ulps when the features are strongly correlated.  The
    # public round trip validates symmetry, so return the mathematical symmetric
    # representative here. / 強相関でも公開 round trip が拒否しない対称表現に戻す。
    inv_corr = 0.5 * (inv_corr + inv_corr.T)
    if n_flat:
        # ★ std = 1 alone does NOT make a flat feature "contribute nothing": a new
        #   observation that leaves the flat value is scored in raw units, so the
        #   same physical data in mm vs um gave MD 1.73 vs 1732 (2026-10-07 review).
        #   Zero its row and column of the inverse correlation instead — then its
        #   z drops out of z' R^-1 z whatever the new value is.
        inv_corr = np.array(inv_corr, dtype=float, copy=True)
        inv_corr[flat, :] = 0.0
        inv_corr[:, flat] = 0.0
    return mean, std, corr, inv_corr, n_flat, singular


def _mt_md(arr: np.ndarray, mean, std, inv_corr) -> np.ndarray:
    """Row-wise Mahalanobis-Taguchi distance ``sqrt(z' R^-1 z / p)``."""
    z = (arr - mean) / std
    quad = np.einsum("ij,jk,ik->i", z, inv_corr, z)
    return np.sqrt(np.maximum(quad / arr.shape[1], 0.0))


def _validate_external_inv_corr(inv: np.ndarray, op: str) -> None:
    """Validate a caller-supplied inverse correlation matrix / 外部の逆相関行列を検査する。

    A genuine inverse correlation matrix is symmetric positive definite.  Unit
    spaces produced here may additionally contain exact all-zero rows/columns
    for features that were measured as flat; validate the remaining active
    principal submatrix so that this documented round trip keeps working.
    """
    scale = max(1.0, float(np.max(np.abs(inv))))
    symmetry_limit = 64.0 * np.finfo(float).eps * scale
    asymmetry = float(np.max(np.abs(inv - inv.T)))
    if asymmetry > symmetry_limit:
        raise ValueError(
            "%s: inv_corr must be symmetric; maximum |A-A.T|=%g exceeds %g"
            % (op, asymmetry, symmetry_limit))

    # ``spc_mt_unit_space`` represents a truly flat feature by an exact zero
    # row and column.  It is the only permitted semidefinite exception: an
    # arbitrary singular matrix must not silently erase a measured direction.
    inactive = np.max(np.abs(inv), axis=0) == 0.0
    if np.any(inactive):
        rows_inactive = np.max(np.abs(inv), axis=1) == 0.0
        if not np.array_equal(inactive, rows_inactive):
            raise ValueError("%s: inv_corr has a zero column without the matching zero row" % op)
    active = ~inactive
    if not np.any(active):
        raise ValueError("%s: inv_corr must have at least one positive-definite active feature" % op)

    active_inv = 0.5 * (inv[np.ix_(active, active)] + inv[np.ix_(active, active)].T)
    eigenvalues = np.linalg.eigvalsh(active_inv)
    eig_scale = max(1.0, float(np.max(np.abs(eigenvalues))))
    eigenvalue_floor = 64.0 * np.finfo(float).eps * max(1, active_inv.shape[0]) * eig_scale
    minimum = float(eigenvalues[0])
    if minimum <= eigenvalue_floor:
        raise ValueError(
            "%s: inv_corr must be positive definite; minimum eigenvalue %g must exceed %g"
            % (op, minimum, eigenvalue_floor))


def spc_mt_unit_space(data):
    """Build an MT-method unit space from known-good observations.

    ``data`` is a 2-D array of shape ``(n, p)`` — ``n`` observations of ``p``
    features, **all of which must be normal product**. The unit space is the
    triple ``(mean, std, inv_corr)``: per-feature mean and ddof=1 standard
    deviation, and the inverse of the correlation matrix of the standardised
    data. Feed it to :func:`spc_mt_distance` to score new observations.

    Returns a dict with ``mean``, ``std``, ``corr`` and ``inv_corr`` arrays, the
    unit space's own ``md`` per row, ``md_sq_mean``, the exact expected value
    ``md_sq_mean_exact = (n-1)/n`` for a full-rank non-flat unit space (degenerate
    features can make the measured mean smaller), the counts ``n`` and ``p``, how many features
    had no spread (``flat_features``), and whether the correlation matrix was
    singular enough to need a pseudo-inverse (``pseudo_inverse``).

    The mean of ``md**2`` over the unit space equals ``(n-1)/n`` exactly — the
    quantitative form of "a unit space averages a distance of one". It reaches 1
    only as ``n`` grows; the deficit is exactly ``1/n``.

    **Raises** ``ValueError``: a non-2-D / empty *data*, fewer than two
    observations (no spread to standardise by), zero features, or non-finite
    input.
    """
    op = "spc_mt_unit_space"
    arr = _as_float_array(data, "data", op)
    if arr.ndim != 2:
        raise ValueError("%s: data must be 2-D (n observations x p features), got a "
                         "%d-D array of shape %r" % (op, arr.ndim, arr.shape))
    n, p = arr.shape
    if n < 2:
        raise ValueError("%s: need at least 2 observations to measure spread, got "
                         "n=%d" % (op, n))
    if p < 1:
        raise ValueError("%s: need at least 1 feature, got p=%d" % (op, p))
    mean, std, corr, inv_corr, n_flat, singular = _mt_unit_space(arr, op)
    md = _mt_md(arr, mean, std, inv_corr)
    return {
        "mean": mean,
        "std": std,
        "corr": corr,
        "inv_corr": inv_corr,
        "md": md,
        "md_sq_mean": float(np.mean(md ** 2)),
        "md_sq_mean_exact": float(n - 1) / float(n),
        "n": int(n),
        "p": int(p),
        "flat_features": n_flat,
        "pseudo_inverse": bool(singular),
    }


def spc_mt_distance(data, mean=None, std=None, inv_corr=None, threshold=3.0):
    """Score observations against an MT-method unit space.

    ``data`` is a 2-D array of shape ``(m, p)``. Pass the ``mean``, ``std`` and
    ``inv_corr`` from :func:`spc_mt_unit_space` to score new product against a
    stored unit space; omit all three and the unit space is built from ``data``
    itself, which is the training case and makes ``md_sq_mean`` land on
    ``(m-1)/m``.

    Each row's distance is ``MD_i = sqrt(z_i' R^-1 z_i / p)`` with
    ``z_i = (x_i - mean) / std``. Rows with ``MD > threshold`` are reported in
    ``flagged``; the rest in ``inside``. Dividing the quadratic form by ``p`` is
    what puts the unit space at 1 regardless of how many features are used, so a
    threshold carries over when features are added or removed.

    Returns a dict with the per-row ``md`` and ``md_sq`` arrays, ``flagged``,
    ``inside``, the ``threshold``, ``md_sq_mean``, and ``n``/``p``.

    Relationship to :func:`spc_hotelling_t2` (used as the oracle in the tests):
    on the standardised matrix the covariance *is* the correlation, so
    ``md**2 == t2 / p`` exactly for the same data.

    **Raises** ``ValueError``: a non-2-D / empty *data*, a non-positive
    ``threshold``, a unit space given only in part, a ``mean`` / ``std`` /
    ``inv_corr`` whose shape disagrees with ``p`` or which is not symmetric
    positive definite (apart from exact zero rows/columns emitted for flat
    features), a non-positive entry in ``std``, or non-finite input.
    """
    op = "spc_mt_distance"
    arr = _as_float_array(data, "data", op)
    if arr.ndim != 2:
        raise ValueError("%s: data must be 2-D (m observations x p features), got a "
                         "%d-D array of shape %r" % (op, arr.ndim, arr.shape))
    m, p = arr.shape
    if m < 1:
        raise ValueError(op + ": data must not be empty")
    if p < 1:
        raise ValueError("%s: need at least 1 feature, got p=%d" % (op, p))
    threshold = require_positive_finite(threshold, "threshold", op)
    given = [x is not None for x in (mean, std, inv_corr)]
    if any(given) and not all(given):
        # ★A unit space given in part is the dangerous case: the missing piece
        #   would be silently estimated from the very data under test, so a drifted
        #   batch would score itself as normal. Refuse instead.
        raise ValueError("%s: pass all of mean, std and inv_corr together (a unit "
                         "space estimated partly from the data under test would "
                         "score that data as normal), got mean=%s std=%s inv_corr=%s"
                         % (op, *["given" if g else "missing" for g in given]))
    if all(given):
        mu = _as_1d(mean, "mean", op)
        sd = _as_1d(std, "std", op)
        inv = _as_float_array(inv_corr, "inv_corr", op)
        inv = np.atleast_2d(inv)
        if mu.size != p or sd.size != p:
            raise ValueError("%s: mean has %d and std has %d entries but data has "
                             "p=%d features" % (op, mu.size, sd.size, p))
        if inv.shape != (p, p):
            raise ValueError("%s: inv_corr must be (p, p)=(%d, %d), got %r"
                             % (op, p, p, inv.shape))
        if np.any(sd <= 0.0):
            raise ValueError("%s: std must be positive everywhere (a zero entry "
                             "means that feature had no spread in the unit space; "
                             "spc_mt_unit_space reports it as flat_features and "
                              "substitutes 1.0)" % op)
        _validate_external_inv_corr(inv, op)
    else:
        if m < 2:
            raise ValueError("%s: need at least 2 observations to build a unit space "
                             "from the data itself, got m=%d (or pass mean/std/"
                             "inv_corr)" % (op, m))
        mu, sd, _corr, inv, _flat, _sing = _mt_unit_space(arr, op)
    md = _mt_md(arr, mu, sd, inv)
    over = md > threshold
    return {
        "md": md,
        "md_sq": md ** 2,
        "flagged": np.flatnonzero(over).astype(int),
        "inside": np.flatnonzero(~over).astype(int),
        "threshold": threshold,
        "md_sq_mean": float(np.mean(md ** 2)),
        "n": int(m),
        "p": int(p),
    }


def spc_mt_sn_ratio(md):
    """Larger-the-better SN ratio of abnormal-sample distances, in decibels.

    MT-method item selection asks which features earn their place: run the unit
    space with a subset of features, score the *abnormal* samples, and keep the
    subset whose distances are largest. The figure of merit is the
    larger-the-better signal-to-noise ratio

        eta = -10 log10( (1/n) sum_i 1 / MD_i^2 )

    an inverse-square average, so one abnormal sample that the subset fails to
    separate drags the whole score down — which is the behaviour wanted when the
    cost of a miss dominates. The caller drives the subsets (classically by an
    orthogonal array); this operator is the closed-form score for one subset.

    ``md`` is a 1-D array of distances for the abnormal samples. Returns a dict
    with ``sn_ratio_db``, the ``harmonic_mean_md_sq`` it came from, and ``n``.

    For a constant ``MD == d`` the sum collapses and ``eta == 20 log10(d)``
    exactly — pinned in the tests, and the reason a subset that puts every
    abnormal sample at distance 10 scores exactly 20 dB.

    **Raises** ``ValueError``: an empty or non-1-D *md*, a non-positive entry (a
    zero distance would divide by zero: an abnormal sample sitting exactly on the
    unit-space centre means the subset separates nothing), or non-finite input.
    """
    op = "spc_mt_sn_ratio"
    arr = _as_1d(md, "md", op)
    scale = float(np.min(arr))
    if scale <= 0.0:
        bad = int(np.flatnonzero(arr <= 0.0)[0])
        raise ValueError("%s: md must be positive everywhere, got %r at index %d "
                         "(a zero distance means that abnormal sample sits on the "
                         "unit-space centre, so the subset separates nothing)"
                         % (op, float(arr[bad]), bad))
    # Scale by the smallest distance before squaring: ``scale / arr`` is in
    # (0, 1], so neither it nor its square can overflow.  This is the same
    # inverse-square mean with the dangerous reciprocal factored out.
    mean_scaled_inverse_sq = float(np.mean(np.square(scale / arr)))
    log_mean_inverse_sq = (float(np.log(mean_scaled_inverse_sq))
                           - 2.0 * float(np.log(scale)))
    log_float_max = float(np.log(np.finfo(float).max))
    hm = (float(np.exp(log_mean_inverse_sq))
          if log_mean_inverse_sq <= log_float_max else float("inf"))
    return {
        "sn_ratio_db": float(-10.0 / np.log(10.0) * log_mean_inverse_sq),
        "harmonic_mean_md_sq": hm,
        "n": int(arr.size),
    }


SPC = _registry()


if __name__ == "__main__":                                # pragma: no cover
    rng = np.random.default_rng(0)
    sg = rng.normal(10.0, 1.0, size=(20, 5))
    print("spc: %d ops" % len(SPC))
    print("  xbar_r in_control:", spc_xbar_r(sg)["in_control"])
    print("  cusum first_alarm:", spc_cusum(rng.normal(0, 1, 50), target=0.0)["first_alarm"])
    print("  cpk:", round(spc_capability(rng.normal(10, 1, 200), 6.0, 14.0)["cpk"], 3))
