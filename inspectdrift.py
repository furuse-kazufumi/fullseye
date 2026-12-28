"""Drift of an inspection that runs with a fixed threshold: is it still as it was, since when not, in what, and what
that does to the threshold's false rejects and misses.

``drift_baseline(streams, threshold)`` learns a period that was accepted as good, for the inspection's score and any
other streams (image brightness, a focus measure). ``drift_monitor(baseline, streams)`` follows new values and says,
per part, ``stable``, ``drifting`` or ``stop``. How often it may be wrong is asked for directly:
``false_alarm_every=100000`` allows about one false ``stop`` in 100 000 parts, shared among everything that is watched.

* level and spread: every value is replaced by the normal score of its rank in the baseline, so skewed, heavy-tailed
  or partly constant scores need no normal distribution, and followed by an EWMA (``lam``, default 0.1); a second
  EWMA follows the distance from the baseline's median (``"<name>:spread"``). The limit comes from the asked interval:
  lines that do not change are simulated from the baseline's own values, their autocorrelation and that of their
  distance from the median (calm and restless stretches), with a fixed seed. It is widened for the finite baseline and
  for slow swings seen inside it. Near ``lam=1`` the EWMA has no memory and cannot stop at a rare interval: ``notes``;
* the reject rate: runs of rejects started among the last ``window`` parts, against the baseline's rate of them
  (negative binomial: the baseline rate is itself only an estimate);
* a frozen signal: the same value repeated for longer than the baseline makes believable;
* since when: Page's estimate, the last part at which the one-sided CUSUM (slack 0.5 sigma) was 0: right for a step,
  late for a slow drift (it dates the time the drift reached about half a sigma).

A slow swing the baseline did not contain (time of day, shifts, lots) IS a change to this monitor and stops it: learn
whole cycles. With an autocorrelation of 0.8 or more the baseline's ``notes`` say that the interval is less sure.

Calls that go on from each other (``previous=``) give the answer one call with all the parts would give, wherever the
series is cut, also from the plain text of ``carry`` and ``audit`` in another process: the state, since when, the cause
and the threshold's rates are about the series, only ``states``, ``worst`` and ``first_*`` are about the call. Alarms
less than 1000 parts apart (or 20 windows, if that is more) are told as one change, and it is told until another one
comes; begin afresh, without ``previous``, once it was dealt with, and with a new threshold or version (refused).

What the scores alone cannot tell is whether the parts changed or the imaging did. Brightness and focus measured on
the parts do not settle it either (another material is brighter too). Reference parts shot now and then (``golden=``,
with their ``"score"``) can: ``imaging`` where they moved the way the scores did, by at least half as much; ``parts``
only where they stayed although an imaging change that explains the scores would have moved them (the baseline's score
of the same rank tells by how much), one of them scores near the threshold, and the scores are still off. So shoot
two, a usual part and one near the threshold. Otherwise the cause is ``unknown``: a gain about the golden part's own
score, for one, leaves that score alone and moves all others.

The audit record is one JSON line per call, chained by hashes; ``drift_audit_check`` finds lines that were changed,
left out or swapped. Lines cut off at the END leave a valid chain, and so does a log rewritten as a whole: keep the
last hash somewhere else, and give it to the check.

See also ``spc_ewma`` and ``spc_cusum`` (one independent normal series, limits in sigmas), ``spc_hotelling_t2``
(several quantities as one) and ``anomaly_operating_point`` (choosing the threshold, with labels).
"""
from __future__ import annotations

import hashlib
import json
import math
from statistics import NormalDist

import numpy as np

_MIN_BASELINE = 30
_MIN_GOLDEN = 5
_SCORE = "score"
_GOLDEN_P = 0.0027       # two-sided: the golden shots moved
_BLOCKS = 10             # the baseline is cut into this many blocks to see slow swings
_CHI2_BLOCKS = 27.88     # chi-square, 9 degrees of freedom, upper 0.001
_NAMES = ("stable", "drifting", "stop")


def _series(x, name, op, n_min=1):
    a = np.asarray(x, dtype=np.float64)
    if a.ndim != 1 or a.size < n_min:
        raise ValueError("%s: %s must be 1-D with at least %d values (got shape %s)"
                         % (op, name, n_min, getattr(a, "shape", None)))
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: %s has NaN or infinite values" % (op, name))
    return a


def _streams(streams, op, n_min, need_score=True):
    if not isinstance(streams, dict) or not streams:
        raise ValueError("%s: streams must be a dict of name -> 1-D values" % op)
    out = {}
    for k, v in streams.items():
        if not isinstance(k, str) or not k:
            raise ValueError("%s: stream names must be text (got %r)" % (op, k))
        if k == "reject_rate" or k.endswith(":spread"):
            raise ValueError("%s: the stream name %r is taken by the result; use another" % (op, k))
        out[k] = _series(v, "stream %r" % k, op, n_min)
    if need_score and _SCORE not in out:
        raise ValueError("%s: streams must hold %r, the inspection's score" % (op, _SCORE))
    sizes = {v.size for v in out.values()}
    if len(sizes) != 1:
        raise ValueError("%s: all streams must have the same length (got %s)" % (op, sorted(sizes)))
    return out


def _robust(x):
    c = float(np.median(x))
    s = 1.4826 * float(np.median(np.abs(x - c)))
    if not s > 0:
        s = float(np.std(x))
    return c, s


def _phi(u):
    """Lag-1 autocorrelation, kept in [0, 0.99] (a negative one would narrow the limits)."""
    if u.size < 3 or not np.std(u) > 0:
        return 0.0
    v = u - u.mean()
    return float(min(max(float(np.dot(v[:-1], v[1:]) / np.dot(v, v)), 0.0), 0.99))


def _fingerprint(streams):
    """SHA-256 of names, lengths and values (little-endian float64, -0.0 as 0.0): the same on every machine."""
    h = hashlib.sha256()
    for k in sorted(streams):
        name = k.encode("utf-8")
        v = np.asarray(streams[k], dtype=np.float64) + 0.0
        h.update(b"%d:%d:" % (len(name), v.size) + name)
        if v.ndim == 2:                                      # reference parts x shots
            h.update(b":%d" % v.shape[0])
        h.update(v.astype("<f8").tobytes())
    return h.hexdigest()


# ---- one chart: normal scores of the ranks in the baseline, followed by an EWMA -------------------------------------
def _score_table(n):
    """Normal score for left + right insertion index 0 .. 2n in a sorted baseline of n values."""
    nd = NormalDist()
    return np.array([nd.inv_cdf((i / 2.0 + 0.5) / (n + 1.0)) for i in range(2 * n + 1)])


def _to_z(x, ch):
    ref = ch["ref"]
    idx = np.searchsorted(ref, x, "left") + np.searchsorted(ref, x, "right")
    return (ch["table"][idx] - ch["mean"]) / ch["sd"]


def _learn_chart(x):
    """What the baseline says about one series, or None where it does not vary."""
    n = x.size
    ch = {"ref": np.sort(x), "table": _score_table(n), "mean": 0.0, "sd": 1.0, "n": n}
    z = _to_z(x, ch)
    if not float(z.std()) > 1e-9:
        return None
    ch["mean"], ch["sd"] = float(z.mean()), float(z.std())
    z = (z - ch["mean"]) / ch["sd"]
    r = _phi(z)
    # the estimate is low on average by (1 + 3 r) / n; one standard error more, for limits that must hold
    phi = min(r + (1 + 3 * r) / n + math.sqrt((1 - r * r) / n), 0.99) if r > 2.0 / math.sqrt(n) else 0.0
    ch["phi"], ch["phi_limit"] = r, phi
    lags = min(n // 4, 100)
    ch["acf"] = [float(np.dot(z[:-k], z[k:])) / n for k in range(1, lags + 1)]
    longrun = (1 + phi) / (1 - phi)
    ch["n_eff"] = n / longrun
    m = n // _BLOCKS
    means = z[:m * _BLOCKS].reshape(_BLOCKS, m).mean(axis=1)
    ratio = float(np.var(means, ddof=1)) / (longrun / m)
    ch["slow"] = bool(ratio * (_BLOCKS - 1) > _CHI2_BLOCKS)
    ch["slow_var"] = float(np.var(means, ddof=1) - longrun / m) if ch["slow"] else 0.0
    return ch


_SIM = {}                # calibrations of this process, by everything they are computed from


def _phi_used(ch, part, lam, corr):
    """The autocorrelation the limits of a chart are made for. Calm and restless stretches of a line last longer than
    neighbouring values show (each value is noisy), so for the spread it is the one that gives the EWMA the variance
    the baseline's autocorrelations over the EWMA's whole memory give it, where these are more than chance."""
    if not corr:
        return 0.0
    phi = ch["phi_limit"]
    if part == "spread" and lam < 1:
        w = (1.0 - lam) ** np.arange(1, len(ch["acf"]) + 1)
        extra = 2 * float(np.dot(w, ch["acf"]))
        se = 2 * math.sqrt(float(np.dot(w, w)) / ch["n"])
        if extra > 2 * se:
            v = 1 + extra + se
            phi = max(phi, min((v - 1) / (v + 1) / (1 - lam), 0.99))
    return phi


def _calibrate(base, threshold, lam, window, corr):
    """How an unchanged line behaves: 4000 lines of 2000 parts drawn from the baseline's own values with its
    autocorrelation (a Gaussian AR(1) mapped to the baseline's quantiles; fixed seed, so the answer is the same every
    time) -> per chart fits (l2, p, slope) with log P(largest |EWMA| of a block of 200 parts > L sigmas) = p - slope
    (L^2 - l2), and the variance over the mean of the count of reject runs in a window.

    Both charts are drawn twice, with the autocorrelation of the values and with that of their distance from the
    centre (values of independent sign can still come in calm and restless stretches); the wider limit counts."""
    ref = base["level"]["ref"]
    n, lines, block, blocks, burn = ref.size, 4000, 200, 10, 100
    # with so little memory one value nearly decides: count in that one lies beyond the baseline's range, on either
    # side, once in about n parts
    beyond = lam > 0.5

    def standard(ch, order):
        if not beyond:
            return _to_z(order, ch)
        ends = (ch["table"][[0, -1]] - ch["mean"]) / ch["sd"]
        z = _to_z(order, ch)
        return np.concatenate([[ends[0]], z, [ends[1]]])
    phi = _phi_used(base["level"], "level", lam, corr)
    draws = [(phi, [("level", phi, standard(base["level"], ref))])]
    if base["spread"]:
        sp = base["spread"]
        own = _phi_used(sp, "spread", lam, corr)
        along = standard(sp, np.abs(ref - base["centre"]))
        if beyond:
            along[0] = along[-1]                             # beyond the range on either side is far from the centre
        draws[0][1].append(("spread", own, along))
        draws.append((own, [("spread", own, standard(sp, sp["ref"]))]))
        if own > 0:
            # in a restless stretch the level swings more too: the same values, drawn by their distance from the centre
            far = np.abs(ref - base["centre"])
            by = np.lexsort((np.random.default_rng(20261228).random(n), far))
            draws[1][1].append(("level", phi, standard(base["level"], ref[by])))
    # the key holds every input of what follows, so that no earlier call can change an answer
    inputs = {"%d %s %r" % (i, name, q): z for i, (_, cs) in enumerate(draws) for name, q, z in cs}
    key = (_fingerprint(dict(inputs, ref=ref)), tuple(d[0] for d in draws), threshold, float(lam), window)
    if key in _SIM:
        return _SIM[key]
    nd = NormalDist()
    cells = n + 2 if beyond else n
    cuts = np.array([nd.inv_cdf(i / cells) for i in range(1, cells)])
    steps = 1024                                             # which value a normal number stands for, by table
    where = np.searchsorted(cuts, (np.arange(12 * steps) + 0.5) / steps - 6.0)
    out = {"block": block, "level": [], "spread": []}
    counts, c, nw, was = [], np.zeros(lines), 0, np.zeros(lines, bool)
    rejects = None if threshold is None else (np.concatenate([ref[:1], ref, ref[-1:]]) if beyond else ref) >= threshold
    ps = np.array([0.03, 0.02, 0.01, 0.005, 0.002])
    for phi, charts in draws:
        rng = np.random.default_rng(20261227)
        y = rng.normal(size=lines)
        e = [np.zeros(lines) for _ in charts]
        top = [np.zeros((blocks, lines)) for _ in charts]
        for i in range(-burn, block * blocks):
            y = phi * y + math.sqrt(1 - phi * phi) * rng.normal(size=lines)
            idx = where[np.clip((y + 6.0) * steps, 0, where.size - 1).astype(np.int64)]
            for j, (_, _, z) in enumerate(charts):
                e[j] = lam * z[idx] + (1 - lam) * e[j]
                if i >= 0:
                    np.maximum(top[j][i // block], np.abs(e[j]), out=top[j][i // block])
            if rejects is not None and charts is draws[0][1]:
                r = rejects[idx]
                if i >= 0:
                    c += r & ~was
                    nw += 1
                    if nw == window:
                        counts.append(c)
                        c, nw = np.zeros(lines), 0
                was = r
        for j, (name, used, _) in enumerate(charts):
            q = used * (1 - lam)
            m = np.sort(top[j].ravel() / math.sqrt(lam / (2 - lam) * (1 + q) / (1 - q)))[::-1]
            l2 = m[(ps * m.size).astype(int)] ** 2
            d = l2 - l2.mean()
            if np.ptp(l2) > 1e-6 * l2.mean():
                slope = -float(np.dot(d, np.log(ps)) / np.dot(d, d))
                out[name].append((float(l2.mean()), float(np.log(ps).mean()), slope))
            else:
                # hardly any memory (lam near 1): the largest value there is turns up in block after block, so none
                # is rare enough to stop on
                out[name].append(None)
    if counts:
        k = np.concatenate(counts)
        out["dispersion"] = float(k.var() / k.mean()) if k.mean() > 0 else 1.0
    if len(_SIM) >= 64:
        _SIM.clear()
    _SIM[key] = out
    return out


def _limit(cal, name, every):
    """The limit in sigmas; infinite where no single value is rare enough and the chart has no memory to add them."""
    if None in cal[name]:
        return math.inf
    return max(math.sqrt(max(l2 + (p - math.log(cal["block"] / every)) / slope, 1.0)) for l2, p, slope in cal[name])


def _run_chart(z, ch, phi, lam, l_warn, l_stop, corr, carry):
    """EWMA with its sigma per value, level 0 / 1 / 2, and Page's one-sided CUSUM starts in both directions."""
    n = z.size
    e = np.empty(n)
    up0, dn0 = np.empty(n, np.int64), np.empty(n, np.int64)
    acc, count, cu, cd, su, sd_ = carry or (0.0, 0, 0.0, 0.0, 0, 0)
    for i, x in enumerate(z.tolist()):
        acc = lam * x + (1.0 - lam) * acc
        e[i] = acc
        cu = max(0.0, cu + x - 0.5)
        cd = max(0.0, cd - x - 0.5)
        if cu == 0.0:
            su = i + 1
        if cd == 0.0:
            sd_ = i + 1
        up0[i], dn0[i] = su, sd_
    i1 = np.arange(count + 1, count + n + 1, dtype=np.float64)
    var = lam / (2.0 - lam) * (1.0 - (1.0 - lam) ** (2 * i1))
    a = phi * (1.0 - lam)
    var = var * (1.0 + a) / (1.0 - a)
    # the baseline's own centre and spread are estimates too, and its slow swings are part of what is normal
    n_eff = ch["n_eff"] if corr else ch["n"]
    var = (var + (1.0 / n_eff + ch["slow_var"]) * (1.0 - (1.0 - lam) ** i1) ** 2) * (1 + 1 / math.sqrt(2 * n_eff)) ** 2
    sd = np.sqrt(var)
    level = np.where(np.abs(e) > l_stop * sd, 2, np.where(np.abs(e) > l_warn * sd, 1, 0))
    # starts are counted from the first value of this call; the next call begins n later
    return e, sd, level, up0, dn0, [acc, count + n, cu, cd, int(su) - n, int(sd_) - n]


# ---- runs of rejects, and runs of one repeated value -----------------------------------------------------------------
def _starts(rej, before=False):
    """1 where a run of rejects starts (a reject after a pass): rejects that come in runs count once."""
    r = np.asarray(rej, dtype=bool)
    return (r & ~np.concatenate([[before], r[:-1]])).astype(np.float64)


def _count_sf(k, mean, shape):
    """P(K >= k) for a negative binomial count (a Poisson count whose rate is known only from the baseline)."""
    if k <= 0:
        return 1.0
    f = mean / (mean + shape)
    term = (1.0 - f) ** shape
    cdf = term
    for j in range(1, k):
        term *= (shape + j - 1) / j * f
        cdf += term
    return max(0.0, 1.0 - cdf)


def _reject_model(starts, window, dispersion):
    """Rate of starts of reject runs, and the shape of the count in a window (small = less sure or more uneven)."""
    n = starts.size
    x = float(starts.sum())
    shape = x + 0.5
    nb = n // window
    if nb >= 8 and x > 0:
        c = starts[:nb * window].reshape(nb, window).sum(axis=1)
        ratio = float(np.var(c, ddof=1) / max(c.mean(), 1e-12))
        if ratio > 1 + 2 * math.sqrt(2.0 / (nb - 1)):
            shape = min(shape, float(c.mean()) / (ratio - 1))
    if dispersion > 1.02:                                    # what the autocorrelation alone makes uneven
        shape = min(shape, (x + 0.5) / n * window / (dispersion - 1))
    return (x + 0.5) / n, shape


def _reject_limit(rate, shape, window, every):
    """Smallest count k with less than one false alarm in *every* parts: an alarm needs a start at that part and
    k - 1 others in the window before it."""
    k = 2
    while rate * _count_sf(k - 1, window * rate, shape) > 1.0 / every and k <= window:
        k += 1
    return k


def _runs(x, last=None, length=0):
    """Length of the run of identical values that ends at each value."""
    out = np.empty(x.size, np.int64)
    for i, v in enumerate(x.tolist()):
        length = length + 1 if v == last else 1
        last = v
        out[i] = length
    return out


def _repeat_model(x):
    """How believable a run of one value is -> chance that a value repeats, for each value common in the baseline (a
    score that is often exactly 0 repeats 0, not 0.37), and for all the others together; two standard errors up."""
    same = x[1:] == x[:-1]
    vals, inv, cnt = np.unique(x[:-1], return_inverse=True, return_counts=True)
    hits = np.bincount(inv, weights=same)
    common = cnt >= max(5, 0.01 * x.size)

    def upper(h, c):
        q = (h + 1.0) / (c + 2.0)
        return float(min(q + 2 * math.sqrt(q * (1 - q) / (c + 2.0)), 1.0))
    rest = upper(float(hits[~common].sum()), float(cnt[~common].sum())) if (~common).any() else 0.5
    return {"rest": min(rest, 0.5), "common": {float(v): upper(h, c) for v, h, c
                                               in zip(vals[common], hits[common], cnt[common])}}


def _frozen(x, run, model, every):
    """Where a run is longer than an unchanged line shows once in *every* parts; values that nearly always repeat in
    the baseline (over 0.98) are never called frozen."""
    def need(q):
        return max(5, 1 + math.ceil(math.log(every) / -math.log(q)))
    limit = np.full(x.size, float(need(model["rest"])))
    for v, q in model["common"].items():
        limit[x == v] = need(q) if q <= 0.98 else np.inf
    return run >= limit


# ---- golden part -----------------------------------------------------------------------------------------------------
def _t_quantile(p_two, df):
    """|t| exceeded with probability *p_two* (Student, by the integral of cos^(df - 1))."""
    th = np.linspace(0.0, math.pi / 2, 20001)
    c = np.cumsum(np.concatenate([[0.0], np.cos(0.5 * (th[1:] + th[:-1])) ** (df - 1)]))
    return math.sqrt(df) * math.tan(float(np.interp(1.0 - p_two, c / c[-1], th)))


def _golden_shots(golden, op):
    """name -> 2-D array, one row per reference part."""
    if not isinstance(golden, dict) or not golden:
        raise ValueError("%s: golden must be a dict of name -> values" % op)
    out = {}
    for k, v in golden.items():
        a = np.asarray(v, dtype=np.float64)
        rows = a if a.ndim == 2 and a.shape[0] >= 1 else [a]
        out[k] = [_streams({k: r}, op + " (golden)", _MIN_GOLDEN, need_score=False)[k] for r in rows]
    sizes = {r.size for v in out.values() for r in v}
    if len(sizes) != 1:
        raise ValueError("%s: all golden streams must have the same number of shots (got %s)" % (op, sorted(sizes)))
    return out


def _golden_learn(v):
    r = _phi(v)                                              # a few shots cannot show a small autocorrelation
    return {"mean": float(np.mean(v)), "std": float(np.std(v, ddof=1)), "n": int(v.size),
            "phi": r if r > 2.0 / math.sqrt(v.size) else 0.0, "values": np.sort(v)}


def _golden_test(v, base, p):
    n1, n2 = base["n"] * (1 - base["phi"]) / (1 + base["phi"]), v.size * (1 - base["phi"]) / (1 + base["phi"])
    n1, n2 = max(n1, 2.0), max(n2, 2.0)
    a, b = base["std"] ** 2 / n1, float(np.var(v, ddof=1)) / n2
    se = math.sqrt(a + b)
    df = max((a + b) ** 2 / (a * a / (n1 - 1) + b * b / (n2 - 1)), 1.0)
    shift = float(np.mean(v)) - base["mean"]
    margin = _t_quantile(p, df) * se
    return {"shift": shift, "margin": margin, "sigmas": shift / se, "moved": bool(abs(shift) > margin)}


def _golden_result(rows, learnt):
    """All reference parts of one stream -> the one that moved most, with ``parts`` if there are several."""
    usable = sum(b is not None for b in learnt)
    none = {"shift": None, "margin": None, "sigmas": None, "moved": None}
    each = [dict(none) if b is None else _golden_test(v, b, _GOLDEN_P / usable) for v, b in zip(rows, learnt)]
    top = dict(max((g for g in each if g["moved"] is not None), key=lambda g: abs(g["sigmas"]), default=none))
    if len(each) > 1:
        top["parts"] = each
    return top


def _needed_shift(shots, base_scores, recent, share):
    """The shift an imaging change alone would have given a reference part with these baseline scores, had it turned
    the baseline's scores into the recent ones -> (low, high). An imaging change that keeps the order of the scores
    maps each to the recent score of the same rank. *share*: independent values per value."""
    n0, n1 = base_scores.size, recent.size
    rec = np.sort(recent)
    lo = np.searchsorted(base_scores, shots, "left") / n0
    hi = np.searchsorted(base_scores, shots, "right") / n0
    mid = np.clip((lo + hi) / 2, 0.5 / n0, 1 - 0.5 / n0)
    d = 2.58 * np.sqrt(mid * (1 - mid) * (1.0 / n0 + 1.0 / n1) / share) + 0.5 / n0 + 0.5 / n1
    lo, hi = lo - d, hi + d
    a = np.where(lo > 0, rec[np.clip((lo * n1).astype(int), 0, n1 - 1)], -np.inf)
    b = np.where(hi < 1, rec[np.clip(np.ceil(hi * n1).astype(int) - 1, 0, n1 - 1)], np.inf)
    return float(np.mean(a - shots)), float(np.mean(b - shots))


def drift_baseline(streams, threshold, *, version="", golden=None, defect_scores=None):
    """Learn a period of an inspection that was accepted as good, as the baseline for ``drift_monitor``.

    ``streams``: dict of name -> 1-D values of one length (30 or more; 500 or more for the promised false-alarm
    interval, and whole days or shifts if the line swings with them), with ``"score"`` (higher = more defective, a
    part is rejected at ``score >= threshold``) and any others (``"brightness"``, ``"focus"``...). ``golden``: the
    same kind of dict for a reference part shot during the period (5 or more shots, 20 are better; ``"score"`` among
    them lets the cause be told), or for several of them: a 2-D array, one row per part, the same order later. Take
    one that scores like the usual parts and one that scores near the threshold: with none near the threshold,
    ``drift_monitor`` never says that the parts changed. ``defect_scores``: scores of parts known to be
    defective, from the same time and setup (for the miss rate). ``version``: text to keep in the audit record (the
    model or recipe version).

    A stream other than the score that does not vary at all has no scale to judge changes by: it is kept, named in
    ``notes`` and not watched. A score that does not vary is refused. ``notes`` also says where the baseline is weak:
    strong autocorrelation, few independent values, slow swings within it.
    """
    op = "drift_baseline"
    st = _streams(streams, op, _MIN_BASELINE)
    t = float(threshold)
    if not math.isfinite(t):
        raise ValueError("%s: threshold must be finite (got %r)" % (op, threshold))
    if not isinstance(version, str):
        raise ValueError("%s: version must be text (got %r)" % (op, version))
    learnt, notes = {}, []
    for k, v in st.items():
        c, s = _robust(v)
        ch = _learn_chart(v)
        if ch is None or not s > 0:
            if k == _SCORE:
                raise ValueError("%s: stream %r does not vary in the baseline; it cannot be standardised" % (op, k))
            learnt[k] = {"centre": c, "scale": 0.0, "phi": 0.0, "n": int(v.size), "level": None, "spread": None,
                         "repeat": None}
            notes.append("stream %r: always %g in the baseline, so there is no scale to judge changes by; it is not "
                         "watched" % (k, c))
            continue
        learnt[k] = {"centre": c, "scale": s, "phi": ch["phi"], "n": int(v.size), "level": ch,
                     "spread": _learn_chart(np.abs(v - c)),
                     "repeat": _repeat_model(v)}
        if ch["phi"] >= 0.8:
            notes.append("stream %r: lag-1 autocorrelation %.2f; the limits are widened for it, so changes are found "
                         "late, and the promised false-alarm interval is less sure" % (k, ch["phi"]))
        if ch["n_eff"] < 100:
            notes.append("stream %r: the %d baseline values are worth only about %d independent ones; false alarms "
                         "can be more frequent than asked: learn a longer period" % (k, v.size, int(ch["n_eff"])))
        if ch["slow"]:
            notes.append("stream %r: parts of the baseline differ from each other more than its autocorrelation "
                         "explains (shifts, lots, time of day, or a drift already there); the limits are widened by "
                         "it, which holds only if the baseline covers several whole cycles" % k)
        stuck = [u for u, q in learnt[k]["repeat"]["common"].items() if q > 0.98]
        if stuck:
            notes.append("stream %r: the value %g nearly always repeats in the baseline; a signal frozen there cannot "
                         "be told from it" % (k, stuck[0]))
    rej = st[_SCORE] >= t
    gold = None
    if golden is not None:
        gold = {}
        for k, rows in _golden_shots(golden, op).items():
            gold[k] = [_golden_learn(v) if float(np.std(v)) > 0 else None for v in rows]
            still = [str(i + 1) for i, g in enumerate(gold[k]) if g is None]
            if still:
                notes.append("golden stream %r does not vary between the shots%s: it cannot tell a shift from chance and "
                             "is not used" % (k, "" if len(still) == len(gold[k]) else " of part " + ", ".join(still)))
    defects = None
    if defect_scores is not None:
        defects = np.sort(_series(defect_scores, "defect_scores", op, 1))
    return {"kind": "drift_baseline", "threshold": t, "version": version, "n": int(rej.size), "streams": learnt,
            "reject": {"rate": float(rej.mean()), "series": rej, "phi": _phi(rej.astype(np.float64))},
            "scores": np.sort(st[_SCORE]), "defects": defects, "golden": gold, "notes": notes,
            "fingerprint": _fingerprint(st)}


def _cause(baseline, incident, gres, recent, frozen):
    """-> cause, what can be said, what cannot. *incident*: name -> direction, for what went beyond its limits;
    *recent*: the latest scores; *frozen*: the score repeats one value."""
    can, cannot = [], []
    score_keys = {_SCORE, _SCORE + ":spread", "reject_rate"}
    imaging = sorted({k.split(":spread")[0] for k in incident if k not in score_keys})
    on_score = any(k in score_keys for k in incident)
    moved = sorted(k for k, v in (gres or {}).items() if v["moved"])
    gs = (gres or {}).get(_SCORE)
    if gs is not None and gs["moved"] is None:
        gs = None
    others = [k for k in moved if k != _SCORE]
    if imaging:
        can.append("%s moved: look at the lighting, lens and camera first; but measured on the parts it also moves "
                   "with their material or colour" % ", ".join(imaging))
    if not incident and not moved:
        can.append("no stream is beyond its limits: nothing has moved enough to tell from chance")
        return "none", can, cannot
    if others:
        can.append("the imaging changed: %s of the golden part moved" % ", ".join(others))
    if gs is None and others:
        cannot.append("what the imaging change does to the score and the threshold: the golden shots carry no usable "
                      "'score'")
    each, needs = [], []
    if gs is not None:
        # a part whose shots never varied has nothing to test a shift by; the others are judged without it
        learnt = [g for g in baseline["golden"][_SCORE] if g is not None]
        each = [g for g in gs.get("parts", [gs]) if g["moved"] is not None]
        share = baseline["streams"][_SCORE]["level"]["n_eff"] / baseline["n"]
        needs = [_needed_shift(g["values"], baseline["scores"], recent, share) for g in learnt]
    if gs is not None and gs["moved"]:
        shots = [(g, b, w) for g, b, w in zip(each, learnt, needs) if g["moved"]]
        can.append("the imaging changed: %s, so the score and the threshold no longer mean what they meant at the "
                   "baseline; fix the imaging, or learn a new baseline"
                   % ", ".join("a golden part that scored %.4g now scores %.4g" % (b["mean"], b["mean"] + g["shift"])
                               for g, b, _ in shots))
        if not on_score:
            return "imaging", can, cannot
        for g, _, (lo, hi) in shots:
            size = abs(g["shift"]) + g["margin"]
            if g["shift"] < 0:
                lo, hi = -hi, -lo
            if hi < 0:
                cannot.append("the cause: the golden part's score moved the other way than the parts' scores")
                return "unknown", can, cannot
            if lo > 2 * size:
                cannot.append("the cause: the golden part's score moved by %.3g, less than half of what the parts' "
                              "scores moved there; the parts may have changed as well" % g["shift"])
                return "unknown", can, cannot
        cannot.append("whether the parts changed as well: the imaging change hides it")
        return "imaging", can, cannot
    if not on_score:
        same = [k for k in others if not incident or any(
            i.split(":spread")[0] == k and (":spread" in i or d == ("up" if gres[k]["shift"] > 0 else "down"))
            for i, d in incident.items())]
        if same:
            return "imaging", can, cannot
        cannot.append("whether the parts or the imaging changed: no golden shots show %s moving" % ", ".join(imaging))
        return "unknown", can, cannot
    if gs is None:
        cannot.append("whether the parts or the imaging changed: %s"
                      % ("the golden shots carry no usable 'score'" if gres else
                         "both move the score; shoot a golden part (golden=) to tell them apart"))
        return "unknown", can, cannot
    if frozen:
        cannot.append("whether the parts changed: the score repeats one value, which says nothing about them")
        return "unknown", can, cannot
    # the golden part did not move. That speaks for the parts only where an imaging change would have moved it
    t, base = baseline["threshold"], baseline["streams"][_SCORE]
    near = max(base["scale"], abs(t - base["centre"]) / 4)
    shots = [float(q) for g in learnt for q in np.quantile(g["values"], (0.05, 0.95))]
    covered = min(shots) - near <= t <= max(shots) + near
    out = [min(w[0] - g["shift"], w[0]) > g["margin"] or min(g["shift"] - w[1], -w[1]) > g["margin"]
           for g, w in zip(each, needs)]
    if any(out) and covered:
        can.append("the golden part scores as at the baseline, where an imaging change that explains the parts' scores "
                   "would have moved it: the parts changed (more defects, another lot or material)")
        return "parts", can, cannot
    if not covered:
        cannot.append("whether the parts or the imaging changed: the golden shots score %.3g to %.3g and the threshold "
                      "is %.3g; an imaging change can leave those scores alone and move the ones that decide. Shoot a "
                      "part that scores near the threshold as well" % (min(shots), max(shots), t))
    if not any(out):
        cannot.append("whether the parts or the imaging changed: at the golden part's score the parts' scores moved "
                      "too little to tell (its shots bound the shift to +-%.3g); shoot the golden part more often, or "
                      "another one" % max(abs(g["shift"]) + g["margin"] for g in each))
    return "unknown", can, cannot


def drift_monitor(baseline, streams, *, golden=None, lam=0.1, false_alarm_every=100000, warn_every=None, window=50,
                  at=None, audit_prev=None, previous=None, allow_missing=False, autocorrelation=True):
    """Watch a running inspection with a fixed threshold against its baseline: whether it drifts, since when and in which
    quantity.

    ``streams``: dict of name -> 1-D values in time order (one length), with ``"score"``. A name the baseline does
    not know is refused, and so is a missing one unless ``allow_missing`` (it is then listed in ``missing`` and in
    ``cannot_say``). ``golden``: shots of the reference parts from now, after these values (5 or more of each,
    shaped as in the baseline). ``false_alarm_every``: one false ``stop`` in about this many parts on a line that
    has not changed; ``warn_every`` the same for ``drifting`` (default a tenth of it). Larger is quieter and slower.
    ``window``: the recent parts for the reject rate. ``previous``: the result of the call before (or a dict of its
    ``carry`` and ``audit``), to go on from it; without it every call starts afresh, and a slow drift fed in small
    lots is found late or not at all. ``at``: time or batch for the audit record (text, best with the time zone, or
    a finite number). ``audit_prev``: the ``hash`` of the previous record (default: that of ``previous``, or "").

    Returns ``state`` (after the last part), ``worst`` (the worst in this call), ``states`` (0 / 1 / 2 per part),
    ``since`` (first part of the change that is told about, negative = before this call; None), ``streams`` (per
    name, ``"<name>:spread"`` and ``"reject_rate"``: ``state``, ``first_drifting``, ``first_stop``, ``since``,
    ``direction``, for level and spread also ``ewma``, ``limit_stop``, ``now_sigmas``; ``state`` None = constant in
    the baseline, not watched), ``threshold`` (``reject_rate_recent`` is COUNTED on the last ``n_recent`` parts,
    those since the change but at least ``window`` and at most 1000 or 20 windows, over the calls, with
    ``reject_rate_if_imaging_moved`` and ``miss_rate_if_imaging_moved`` ESTIMATED under ``assumption``, NaN where the
    baseline has no ``defect_scores`` or no spread to estimate them from;
    ``estimate_agrees`` False = the count contradicts the estimate, None = too few parts to say), ``golden`` (per
    name ``shift``, ``margin``, ``sigmas``, ``moved``, of several reference parts the one that moved most, with all
    in ``parts``; None = no spread to judge by, and of several the others are judged), ``cause`` (``none`` / ``imaging`` / ``parts`` / ``unknown``),
    ``can_say``, ``cannot_say``, ``notes``, ``missing``, ``audit``, ``audit_line`` and ``carry`` (for ``previous``).
    """
    op = "drift_monitor"
    if not (isinstance(baseline, dict) and baseline.get("kind") == "drift_baseline"):
        raise ValueError("%s: baseline must be the dict drift_baseline returns" % op)
    st = _streams(streams, op, 1)
    unknown = sorted(set(st) - set(baseline["streams"]))
    if unknown:
        raise ValueError("%s: streams %s were not in the baseline (it has %s)"
                         % (op, unknown, sorted(baseline["streams"])))
    missing = sorted(set(baseline["streams"]) - set(st))
    if missing and not allow_missing:
        raise ValueError("%s: streams %s of the baseline are missing; a stream that is not there is not watched "
                         "(allow_missing=True goes on without it)" % (op, missing))
    if not (isinstance(lam, (int, float)) and 0.0 < float(lam) <= 1.0):
        raise ValueError("%s: lam must be in (0, 1] (got %r)" % (op, lam))
    if warn_every is None and isinstance(false_alarm_every, (int, float)):
        warn_every = false_alarm_every / 10.0
    for nm, v in (("false_alarm_every", false_alarm_every), ("warn_every", warn_every)):
        if isinstance(v, bool) or not (isinstance(v, (int, float)) and 10 <= v <= 1e8):
            raise ValueError("%s: %s must be a number of parts from 10 to 1e8 (got %r)" % (op, nm, v))
    if warn_every > false_alarm_every:
        raise ValueError("%s: warn_every must not be above false_alarm_every (got %r and %r)"
                         % (op, warn_every, false_alarm_every))
    if isinstance(window, bool) or not (isinstance(window, int) and window >= 5):
        raise ValueError("%s: window must be an integer >= 5 (got %r)" % (op, window))
    if at is not None and (isinstance(at, bool) or not isinstance(at, (str, int, float))
                           or (isinstance(at, float) and not math.isfinite(at))):
        raise ValueError("%s: at must be text or a finite number (got %r)" % (op, at))
    if audit_prev is not None and not isinstance(audit_prev, str):
        raise ValueError("%s: audit_prev must be the hash text of the previous record (got %r)" % (op, audit_prev))
    autocorrelation = bool(autocorrelation)
    settings = {"lam": float(lam), "false_alarm_every": float(false_alarm_every), "warn_every": float(warn_every),
                "window": window, "autocorrelation": autocorrelation, "streams": sorted(st)}
    carry = None
    if previous is not None:
        carry = previous.get("carry") if isinstance(previous, dict) else None
        if not isinstance(carry, dict):
            raise ValueError("%s: previous must be the result of the call before" % op)
        for key, now, what in (("baseline", baseline["fingerprint"], "another baseline"),
                               ("threshold", baseline["threshold"], "another threshold"),
                               ("version", baseline["version"], "another version"),
                               ("settings", settings, "other streams or other settings")):
            if carry.get(key) != now:
                raise ValueError("%s: previous was made with %s; its history does not hold here. Begin afresh without "
                                 "previous (audit_prev=previous['audit']['hash'] keeps the log in one chain)"
                                 % (op, what))
        if audit_prev is None:
            audit_prev = (previous.get("audit") or {}).get("hash")
            if not isinstance(audit_prev, str):
                raise ValueError("%s: previous has no audit record; pass audit_prev" % op)
    t = baseline["threshold"]
    n = next(iter(st.values())).size
    rej = st[_SCORE] >= t
    flat = sorted(k for k in st if baseline["streams"][k]["level"] is None)
    watched = [k for k in sorted(st) if k not in flat]
    spreads = [k for k in watched if baseline["streams"][k]["spread"] is not None]
    share = len(watched) + len(spreads) + 1 + len(watched)   # level, spread, reject rate, frozen
    e_stop, e_warn = false_alarm_every * share, warn_every * share
    per, new, begins, blind = {}, {}, {}, []
    states = np.zeros(n, int)
    for k in watched:
        base = baseline["streams"][k]
        cal = _calibrate(base, t if k == _SCORE else None, float(lam), window, autocorrelation)
        if k == _SCORE:
            dispersion = cal.get("dispersion", 1.0)
        for name, part, x in ((k, "level", st[k]), (k + ":spread", "spread", np.abs(st[k] - base["centre"]))):
            ch = base[part]
            if ch is None:
                continue
            l_stop, l_warn = _limit(cal, part, e_stop), _limit(cal, part, e_warn)
            if math.isinf(l_stop):
                blind.append(name)
            e, sd, level, up0, dn0, new[name] = _run_chart(_to_z(x, ch), ch,
                                                           _phi_used(ch, part, float(lam), autocorrelation),
                                                           float(lam), l_warn, l_stop, autocorrelation,
                                                           carry and carry["charts"][name])
            ice, run = np.zeros(n, bool), None
            if name == k:
                run = _runs(x, *(carry["repeat"][k] if carry else (None, 0)))
                new["repeat " + k] = [float(x[-1]), int(run[-1])]
                ice = _frozen(x, run, base["repeat"], e_stop)
                level = np.where(ice, 2, level)

            def begin(first, e=e, ice=ice, run=run, up0=up0, dn0=dn0):
                """Since when and which way, for a change first seen at part *first*."""
                up = bool(e[first] > 0)
                return int((up0 if up else dn0)[first]), "up" if up else "down"

            def frozen(first, ice=ice, run=run):
                i = np.flatnonzero(ice[first:])
                return None if not i.size else int(first + i[0] - run[first + i[0]] + 1)
            states = np.maximum(states, level)
            begins[name] = (level, begin, frozen)
            per[name] = {"state": _NAMES[int(level[-1])], "ewma": e, "limit_stop": l_stop * sd,
                         "now_sigmas": float(e[-1] / sd[-1])}
    # the reject rate
    last_rej, tail = (carry["reject"] if carry else (False, []))
    s = _starts(rej, last_rej)
    full = np.concatenate([np.asarray(tail, dtype=np.float64), s])
    rate, shape = _reject_model(_starts(baseline["reject"]["series"]), window, dispersion)
    k_stop, k_warn = (_reject_limit(rate, shape, window, e) for e in (e_stop, e_warn))
    cs = np.concatenate([[0.0], np.cumsum(full)])
    i1 = np.arange(len(tail) + 1, full.size + 1)
    count = np.rint(cs[i1] - cs[np.maximum(i1 - window, 0)]).astype(int)
    level = np.where(count >= k_stop, 2, np.where(count >= k_warn, 1, 0))
    states = np.maximum(states, level)

    def rejects_begin(first):                                # the first reject in the window that raised it
        j = first + len(tail)
        w0 = max(0, j - window + 1)
        return w0 + int(np.argmax(full[w0:j + 1] > 0)) - len(tail), "up"
    begins["reject_rate"] = (level, rejects_begin, lambda first: None)
    per["reject_rate"] = {"state": _NAMES[int(level[-1])], "count": count, "count_stop": k_stop, "count_warn": k_warn}
    # what is said about the change is kept from call to call, so that it does not depend on where the calls were cut
    span = max(1000, 20 * window)
    incident, last = _incident(carry["incident"] if carry else {}, carry["last_alarm"] if carry else None, states,
                               begins, span)
    for name, (level, _, _) in begins.items():
        fw, fs = np.flatnonzero(level >= 1), np.flatnonzero(level >= 2)
        _, since, way, ice = incident.get(name, (None, None, None, None))
        per[name].update(first_drifting=int(fw[0]) if fw.size else None, first_stop=int(fs[0]) if fs.size else None,
                         since=since, direction=way, frozen_since=ice)
    for k in flat:
        per[k] = {"state": None, "first_drifting": None, "first_stop": None, "since": None, "direction": None,
                  "frozen_since": None}
    alarmed = sorted(incident, key=lambda k: (incident[k][0], k))
    since = min((v[1] for v in incident.values()), default=None)
    # what the threshold now does: counted, and estimated as if the good parts moved like the recent window
    held = np.concatenate([np.asarray(carry["scores"] if carry else [], dtype=np.float64), st[_SCORE]])[-span:]
    n_rec = min(held.size, max(window, n - since if since is not None else window))
    rec = held[-n_rec:]
    m, sp = _robust(rec)
    c0, s0 = baseline["streams"][_SCORE]["centre"], baseline["streams"][_SCORE]["scale"]
    p0, base_scores = baseline["reject"]["rate"], baseline["scores"]
    counted = float((rec >= t).mean())
    tb = c0 + (t - m) * s0 / sp if sp > 0 else float("nan")
    est = float((base_scores >= tb).mean()) if sp > 0 else float("nan")
    agrees = None
    if n_rec >= 50 and sp > 0:
        q = max(est, 0.5 / baseline["n"])
        r = baseline["reject"]["phi"]
        agrees = bool(abs(counted - est) <= 2.58 * math.sqrt(q * (1 - q) * (1 + r) / (1 - r)
                                                            * (1.0 / n_rec + 1.0 / baseline["n"])) + 0.5 / n_rec)
    thr = {"reject_rate_baseline": p0, "reject_rate_recent": counted, "n_recent": int(n_rec),
           "reject_rate_if_imaging_moved": est, "estimate_agrees": agrees,
           "score_shift_sigmas": float((m - c0) / s0), "score_spread_ratio": float(sp / s0),
           "miss_rate_baseline": float("nan"), "miss_rate_if_imaging_moved": float("nan"),
           "assumption": ("the scores of the recent %d parts moved from the baseline only because the imaging moved "
                          "(the same parts, scored differently); if the parts themselves changed, the *_if_imaging_"
                          "moved rates do not hold" % n_rec)}
    if baseline["defects"] is not None:
        d = baseline["defects"]
        thr["miss_rate_baseline"] = float((d < t).mean())
        thr["miss_rate_if_imaging_moved"] = float((d < tb).mean()) if sp > 0 else float("nan")
    gres = None
    if golden is not None:
        if baseline["golden"] is None:
            raise ValueError("%s: golden given, but the baseline has no golden shots" % op)
        g = _golden_shots(golden, op)
        unk = sorted(set(g) - set(baseline["golden"]))
        if unk:
            raise ValueError("%s: golden streams %s were not in the baseline's golden shots" % (op, unk))
        for k, rows in g.items():
            if len(rows) != len(baseline["golden"][k]):
                raise ValueError("%s: golden %r has %d reference parts, the baseline has %d"
                                 % (op, k, len(rows), len(baseline["golden"][k])))
        gres = {k: _golden_result(rows, baseline["golden"][k]) for k, rows in g.items()}
    # the golden part speaks for the time it was shot: compare it with the later half of the recent scores
    late = held[-min(held.size, max(window, (n_rec + 1) // 2)):]
    score_ice = incident.get(_SCORE, (None,) * 4)[3] is not None
    cause, can, cannot = _cause(baseline, {k: v[2] for k, v in incident.items()}, gres, late, score_ice)
    notes = list(baseline["notes"])
    for k in alarmed:
        if per[k]["frozen_since"] is not None:
            can.append("%s repeats one value since part %d: a frozen camera, a stopped line or a broken sensor"
                       % (k, per[k]["frozen_since"]))
    if agrees is False:
        cannot.append("the rates under the imaging assumption: %.3g of the last %d parts were rejected and the "
                      "assumption gives %.3g, so it does not hold; use the counted rate"
                      % (counted, n_rec, est))
    if flat:
        cannot.append("anything about %s: constant in the baseline, so no scale was learnt; not watched"
                      % ", ".join(flat))
    if blind:
        notes.append("%s cannot stop with lam=%g: the EWMA has hardly any memory, and no single value is rare enough "
                     "for one false alarm in %g parts; use a smaller lam" % (", ".join(blind), lam, false_alarm_every))
    if missing:
        cannot.append("anything about %s: missing from these values, not watched" % ", ".join(missing))
    if cause != "none":
        cannot.append("the true false-reject and miss rates now: that needs labels")
    now, worst = int(states[-1]), int(states.max())
    quiet = -last - 1 if last is not None else 0             # parts since the last one beyond a limit
    if quiet >= window:
        notes.append("the change described here is over or too small to see now: every stream has been within its "
                     "limits for the last %d parts" % quiet)
    if worst > now:
        notes.append("the state was %s in this call and is %s after its last part" % (_NAMES[worst], _NAMES[now]))
    record = {"at": at, "version": baseline["version"], "threshold": t, "n": n, "settings": settings,
              "input_sha256": _fingerprint(st), "baseline_sha256": baseline["fingerprint"],
              "golden_sha256": None if golden is None else
              _fingerprint({k: v[0] if len(v) == 1 else np.array(v) for k, v in g.items()}), "missing": missing,
              "continued": carry is not None, "state": _NAMES[now], "worst": _NAMES[worst], "since": since,
              "streams_alarmed": alarmed, "cause": cause, "prev": audit_prev or ""}
    record["hash"] = _line_hash(record)
    keep = full[-(window - 1):]
    return {"state": _NAMES[now], "worst": _NAMES[worst], "states": states, "since": since, "streams": per,
            "threshold": thr, "golden": gres, "cause": cause, "can_say": can, "cannot_say": cannot, "notes": notes,
            "missing": missing, "audit": record,
            "audit_line": json.dumps(record, sort_keys=True, ensure_ascii=True, allow_nan=False),
            "carry": {"baseline": baseline["fingerprint"], "threshold": t, "version": baseline["version"],
                      "settings": settings, "scores": [float(v) for v in held],
                      "incident": {k: [u if u is None or isinstance(u, str) else u - n for u in v]
                                   for k, v in incident.items()}, "last_alarm": last,
                      "charts": {k: v for k, v in new.items() if not k.startswith("repeat ")},
                      "repeat": {k: new["repeat " + k] for k in watched},
                      "reject": [bool(rej[-1]), [float(v) for v in keep]]}}


def _incident(kept, last, states, begins, span):
    """The change that is being told about -> (name -> (first part beyond a limit, since, direction, frozen since),
    the last part beyond any limit, counted back from the end of the call).

    Alarms less than *span* parts apart are one change. After a longer quiet stretch the next alarm begins a new one;
    until then the old one is kept, also when it is over."""
    n = states.size
    hits = np.flatnonzero(states >= 1)
    if not hits.size:
        return {k: tuple(v) for k, v in kept.items()}, None if last is None else last - n
    before = np.concatenate([[last if last is not None else hits[0]], hits[:-1]])
    new = np.flatnonzero(hits - before > span)
    start = int(hits[new[-1]]) if new.size else 0
    out = {} if new.size else {k: tuple(v) for k, v in kept.items()}
    for name, (level, begin, frozen) in begins.items():
        own = np.flatnonzero(level[start:] >= 1)
        if not own.size:
            continue
        first = start + int(own[0])
        if name not in out:
            out[name] = (first, *begin(first), None)
        if out[name][3] is None:
            ice = frozen(first)
            if ice is not None:
                out[name] = (out[name][0], min(out[name][1], ice), out[name][2], ice)
    return out, int(hits[-1]) - n


def _line_hash(record):
    body = {k: v for k, v in record.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=True, allow_nan=False)
                          .encode("ascii")).hexdigest()


def drift_audit_check(lines, *, last_hash=None):
    """Check the log of ``drift_monitor`` for lines that were changed, left out, added or swapped.

    ``lines``: the ``audit_line`` texts. Returns a dict with ``ok`` (True / False), ``first_bad`` (index or None), ``n``,
    ``last_hash`` and ``says``.

    Finds a line that was changed, left out, added or swapped. A log cut off at its end is still a valid chain: that
    is found only with ``last_hash``, the hash of the last record kept somewhere else. The hashes have no key, so
    somebody who rewrites every line from one on is found only by ``last_hash`` too.
    """
    op = "drift_audit_check"
    if isinstance(lines, str):
        lines = lines.splitlines()
    lines = [x for x in lines if x.strip()]
    if not lines:
        raise ValueError("%s: the log is empty; there is no line whose place in the chain could be checked" % op)
    prev, bad, why = "", None, ""
    for i, text in enumerate(lines):
        try:
            rec = json.loads(text)
            good = isinstance(rec, dict) and rec.get("hash") == _line_hash(rec)
        except ValueError:
            rec, good = {}, False
        if not good:
            bad, why = i, "line %d was changed (its hash does not fit its content)" % i
        elif rec.get("prev") != prev:
            bad, why = i, "line %d does not follow the line before it (a line left out, added or swapped)" % i
        if bad is not None:
            break
        prev = rec["hash"]
    if last_hash is not None and not isinstance(last_hash, str):
        raise ValueError("%s: last_hash must be text (got %r)" % (op, last_hash))
    if bad is None and last_hash is not None and prev != last_hash:
        bad, why = len(lines), "the log does not end with the given last hash (cut off, or rewritten)"
    if bad is None:
        why = ("the chain is whole and ends with the given hash" if last_hash is not None else
               "the chain is whole; whether lines are missing at its end cannot be told without last_hash")
    return {"ok": bad is None, "first_bad": bad, "n": len(lines), "last_hash": prev, "says": why}
