"""Drift of an inspection that runs with a fixed threshold: is it still as it was, since when not, in what, and what
that does to the threshold's false rejects and misses.

``drift_baseline(streams, threshold)`` learns a period that was accepted as good: for every stream (the inspection's
score, and any others such as the image brightness or a focus measure) its centre (median), its spread (1.4826 MAD)
and its lag-1 autocorrelation, the reject rate at the threshold and the scores themselves. ``drift_monitor(baseline,
streams)`` follows new values and says, per stream and as a whole, ``stable``, ``drifting`` or ``stop``:

* each stream is standardised by the baseline and followed by an EWMA (``lam``, default 0.1). Values that follow each
  other on a line are not independent: with a lag-1 autocorrelation ``phi`` the EWMA of an AR(1) series has the
  variance ``lam / (2 - lam) * (1 + phi (1 - lam)) / (1 - phi (1 - lam))`` of the white-noise one, and the limits
  are widened by it (``autocorrelation=False`` keeps the limits of independent values, for comparison). ``drifting``
  is beyond ``warn`` (default 3.5) of those sigmas, ``stop`` beyond ``stop`` (default 4.0): with 500 baseline values
  a stable stream reaches 3.5 in about 1 run of 5 and 4.0 in about 1 run of 20 over 1000 values (the baseline's own
  centre and spread are estimates too);
* the reject rate at the threshold: rejects come in runs on a line, so the runs of rejects started among the last
  ``window`` parts are counted against the baseline rate of such starts, by the Poisson upper tail of the count;
  ``drifting`` below p = 0.001, ``stop`` below p = 0.0001 (tested at every part, so these are far from the false
  rates over a run);
* since when: the one-sided CUSUM (slack 0.5 sigma) in the direction of the alarm; the start is the last sample
  before the alarm at which it was 0 (Page's estimate of the change point);
* what the threshold now does: if the good parts' scores moved like the recent window (``window`` values) moved from
  the baseline (its median and spread), the threshold now cuts the baseline at ``c0 + (t - m) s0 / s``: the reject
  rate of the baseline there is the false-reject rate to expect, and with ``defect_scores`` (scores of known
  defective parts from the baseline time) the miss rate. That is an assumption, and the result says it is one.

What the scores alone cannot tell: whether more parts are defective or the imaging changed. Both move the score.
Streams of the imaging itself (brightness, focus) point at the imaging; a reference part shot now and then (a golden
sample, ``golden=``) settles it (moved = the mean of its shots more than 3 standard errors from the baseline, the
standard error widened for shots that follow each other): if its values stay as at baseline while the score moved,
the parts changed; if its values moved, the imaging changed. Without either, the result says it cannot tell.

Every call returns an audit record as one JSON line to append: the time given, the version and the threshold, a
SHA-256 fingerprint of the input and of the baseline, the state and the streams in alarm, and the hash of the line
before it (``audit_prev``), so a log of such lines shows if a line was changed or left out.
"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np

_MIN_BASELINE = 30
_MIN_GOLDEN = 5
_SCORE = "score"
_GOLDEN_SIGMAS = 3.0     # the mean of the golden shots moved by more than this many of its standard errors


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
    """Lag-1 autocorrelation, kept in [0, 0.95] (a negative one would narrow the limits)."""
    if u.size < 3 or not np.std(u) > 0:
        return 0.0
    v = u - u.mean()
    r = float(np.dot(v[:-1], v[1:]) / np.dot(v, v))
    return float(min(max(r, 0.0), 0.95))


def _learn(x, op, name):
    c, s = _robust(x)
    if not s > 0:
        raise ValueError("%s: stream %r does not vary in the baseline; it cannot be standardised" % (op, name))
    return {"centre": c, "scale": s, "phi": _phi((x - c) / s), "n": int(x.size)}


def _fingerprint(streams):
    h = hashlib.sha256()
    for k in sorted(streams):
        h.update(k.encode("utf-8"))
        h.update(np.ascontiguousarray(streams[k], dtype=np.float64).tobytes())
    return h.hexdigest()


def drift_baseline(streams, threshold, *, version="", golden=None, defect_scores=None):
    """Learn a period accepted as good -> dict for ``drift_monitor``.

    ``streams``: dict of name -> 1-D values of one length (30 or more), with ``"score"`` (higher = more defective,
    a part is rejected at ``score >= threshold``) and any others (``"brightness"``, ``"focus"``...). ``golden``: the
    same kind of dict for a reference part shot during the period (5 or more shots; any stream names).
    ``defect_scores``: scores of parts known to be defective, from the same time and setup (for the miss rate).
    ``version``: text to keep in the audit record (the model or recipe version).
    """
    op = "drift_baseline"
    st = _streams(streams, op, _MIN_BASELINE)
    t = float(threshold)
    if not math.isfinite(t):
        raise ValueError("%s: threshold must be finite (got %r)" % (op, threshold))
    if not isinstance(version, str):
        raise ValueError("%s: version must be text (got %r)" % (op, version))
    learnt = {k: _learn(v, op, k) for k, v in st.items()}
    rej = (st[_SCORE] >= t).astype(np.float64)
    n = rej.size
    p0 = float(rej.mean())
    gold = None
    if golden is not None:
        g = _streams(golden, op, _MIN_GOLDEN, need_score=False)
        gold = {k: _learn(v, op, "golden %s" % k) for k, v in g.items()}
    defects = None
    if defect_scores is not None:
        defects = np.sort(_series(defect_scores, "defect_scores", op, 1))
    return {"kind": "drift_baseline", "threshold": t, "version": version, "n": n, "streams": learnt,
            "reject": {"rate": p0, "series": rej.astype(bool)},
            "scores": np.sort(st[_SCORE]), "defects": defects, "golden": gold,
            "fingerprint": _fingerprint(st)}


def _ewma_alarms(u, phi, lam, warn, stop, corr):
    """EWMA of standardised values; limits with the AR(1) factor; per sample 0 / 1 / 2."""
    z = np.empty(u.size)
    acc = 0.0
    for i, x in enumerate(u):
        acc = lam * x + (1.0 - lam) * acc
        z[i] = acc
    i1 = np.arange(1, u.size + 1)
    var = lam / (2.0 - lam) * (1.0 - (1.0 - lam) ** (2 * i1))
    if corr and phi > 0:
        a = phi * (1.0 - lam)
        var = var * (1.0 + a) / (1.0 - a)
    sd = np.sqrt(var)
    level = np.where(np.abs(z) > stop * sd, 2, np.where(np.abs(z) > warn * sd, 1, 0))
    return z, sd, level


def _poisson_sf(k, mu):
    """P(K >= k) for K ~ Poisson(mu)."""
    if k <= 0:
        return 1.0
    term = math.exp(-mu)
    cdf = term
    for j in range(1, k):
        term *= mu / j
        cdf += term
    return max(0.0, 1.0 - cdf)


def _starts(rej):
    """1 where a run of rejects starts (a reject after a pass): rejects that come in runs count once."""
    r = np.asarray(rej, dtype=bool)
    return (r & ~np.concatenate([[False], r[:-1]])).astype(np.float64)


def _rate_alarms(rej, e0, window, p_warn, p_stop):
    """Runs of rejects started in the last *window* parts against the baseline rate *e0* of such starts: the Poisson
    upper tail of their count; per sample 0 / 1 / 2 and the p value."""
    cs = np.concatenate([[0.0], np.cumsum(_starts(rej))])
    level = np.zeros(rej.size, int)
    pv = np.ones(rej.size)
    cache = {}
    for i in range(rej.size):
        w = min(window, i + 1)
        k = int(round(cs[i + 1] - cs[i + 1 - w]))
        key = (w, k)
        if key not in cache:
            cache[key] = _poisson_sf(k, w * e0)
        pv[i] = cache[key]
        level[i] = 2 if pv[i] < p_stop else (1 if pv[i] < p_warn else 0)
    return level, pv


def _start(u, first, up, k=0.5):
    """Page's change point: the last sample before *first* where the one-sided CUSUM was 0, plus one."""
    c = 0.0
    last0 = -1
    for i in range(first + 1):
        c = max(0.0, c + ((u[i] if up else -u[i]) - k))
        if c == 0.0:
            last0 = i
    return last0 + 1


_NAMES = ("stable", "drifting", "stop")


def drift_monitor(baseline, streams, *, golden=None, lam=0.1, warn=3.5, stop=4.0, window=50, at=None,
                  audit_prev=None, autocorrelation=True):
    """Follow new values against ``drift_baseline`` -> dict (see the module text).

    ``streams``: dict of name -> 1-D values in time order (one length), with ``"score"``; names the baseline does not
    know are refused. ``golden``: values of the reference part shot during this time (5 or more, names as at
    baseline). ``window``: the recent values used for what the threshold now does. ``at``: the time or batch to put
    in the audit record (text or a number). ``audit_prev``: the ``hash`` of the previous audit record ("" for the
    first).

    Returns ``state`` (now, ``stable`` / ``drifting`` / ``stop``), ``states`` (int per sample: 0 / 1 / 2), ``since``
    (the first sample of the earliest change found, or None), ``streams`` (per name: ``state``, ``first_drifting``,
    ``first_stop``, ``since``, ``direction``, ``ewma`` and ``limit_stop`` per sample, ``now_sigmas``), ``threshold``
    (``reject_rate_baseline``, ``reject_rate_recent``, ``reject_rate_if_imaging_moved``, ``miss_rate_baseline``,
    ``miss_rate_if_imaging_moved`` (NaN without ``defect_scores``), ``score_shift_sigmas``, ``assumption``),
    ``golden`` (per name: ``sigmas``, ``moved``), ``cause`` (``none`` / ``imaging`` / ``parts`` / ``unknown``),
    ``can_say`` and ``cannot_say`` (sentences), ``audit`` (the record) and ``audit_line`` (it as one JSON line).
    """
    op = "drift_monitor"
    if not (isinstance(baseline, dict) and baseline.get("kind") == "drift_baseline"):
        raise ValueError("%s: baseline must be the dict drift_baseline returns" % op)
    st = _streams(streams, op, 1)
    unknown = sorted(set(st) - set(baseline["streams"]))
    if unknown:
        raise ValueError("%s: streams %s were not in the baseline (it has %s)"
                         % (op, unknown, sorted(baseline["streams"])))
    for nm, v, lo, hi in (("lam", lam, 0.0, 1.0), ("warn", warn, 0.0, 50.0), ("stop", stop, 0.0, 50.0)):
        if not (isinstance(v, (int, float)) and lo < float(v) <= hi):
            raise ValueError("%s: %s must be in (%g, %g] (got %r)" % (op, nm, lo, hi, v))
    if not warn < stop:
        raise ValueError("%s: warn must be below stop (got %r and %r)" % (op, warn, stop))
    if not (isinstance(window, int) and window >= 5):
        raise ValueError("%s: window must be an integer >= 5 (got %r)" % (op, window))
    if at is not None and not isinstance(at, (str, int, float)):
        raise ValueError("%s: at must be text or a number (got %r)" % (op, at))
    if audit_prev is not None and not isinstance(audit_prev, str):
        raise ValueError("%s: audit_prev must be the hash text of the previous record (got %r)" % (op, audit_prev))
    t = baseline["threshold"]
    n = next(iter(st.values())).size
    rej = (st[_SCORE] >= t).astype(np.float64)
    p0 = baseline["reject"]["rate"]
    series = {k: ((v - baseline["streams"][k]["centre"]) / baseline["streams"][k]["scale"],
                  baseline["streams"][k]["phi"]) for k, v in st.items()}
    per = {}
    states = np.zeros(n, int)
    for k, (u, phi) in series.items():
        z, sd, level = _ewma_alarms(u, phi, float(lam), float(warn), float(stop), autocorrelation)
        states = np.maximum(states, level)
        fw = np.flatnonzero(level >= 1)
        fs = np.flatnonzero(level >= 2)
        first = int(fw[0]) if fw.size else None
        up = bool(z[first] > 0) if first is not None else None
        per[k] = {"state": _NAMES[int(level[-1])], "first_drifting": first,
                  "first_stop": int(fs[0]) if fs.size else None,
                  "since": _start(u, first, up) if first is not None else None,
                  "direction": None if up is None else ("up" if up else "down"),
                  "ewma": z, "limit_stop": float(stop) * sd, "now_sigmas": float(z[-1] / sd[-1])}
    e0 = max(float(_starts(baseline["reject"]["series"]).mean()), 0.5 / baseline["n"])
    level, pv = _rate_alarms(rej, e0, window, 1e-3, 1e-4)
    states = np.maximum(states, level)
    fw = np.flatnonzero(level >= 1)
    fs = np.flatnonzero(level >= 2)
    r_since = None
    if fw.size:
        w0 = max(0, int(fw[0]) - window + 1)                 # the first reject in the window that raised it
        r_since = w0 + int(np.argmax(rej[w0:int(fw[0]) + 1] > 0))
    per["reject_rate"] = {"state": _NAMES[int(level[-1])], "first_drifting": int(fw[0]) if fw.size else None,
                          "first_stop": int(fs[0]) if fs.size else None, "since": r_since,
                          "direction": "up" if fw.size else None, "p_value": pv, "now_p_value": float(pv[-1])}
    alarmed = [k for k in per if per[k]["first_drifting"] is not None]
    alarmed.sort(key=lambda k: per[k]["first_drifting"])
    since = min((per[k]["since"] for k in alarmed), default=None)
    # what the threshold now does, if the good parts moved like the recent window
    rec = st[_SCORE][-min(window, n):]
    m, s = _robust(rec)
    c0, s0 = baseline["streams"][_SCORE]["centre"], baseline["streams"][_SCORE]["scale"]
    tb = c0 + (t - m) * s0 / s if s > 0 else t
    base_scores = baseline["scores"]
    thr = {"reject_rate_baseline": p0, "reject_rate_recent": float((rec >= t).mean()),
           "reject_rate_if_imaging_moved": float((base_scores >= tb).mean()),
           "score_shift_sigmas": float((m - c0) / s0), "score_spread_ratio": float(s / s0),
           "miss_rate_baseline": float("nan"), "miss_rate_if_imaging_moved": float("nan"),
           "assumption": ("the scores of the recent %d parts moved from the baseline only because the imaging moved "
                          "(the same parts, scored differently); if the parts themselves changed, these rates do not "
                          "hold" % rec.size)}
    if baseline["defects"] is not None:
        d = baseline["defects"]
        thr["miss_rate_baseline"] = float((d < t).mean())
        thr["miss_rate_if_imaging_moved"] = float((d < tb).mean())
    gres = None
    if golden is not None:
        if baseline["golden"] is None:
            raise ValueError("%s: golden given, but the baseline has no golden shots" % op)
        g = _streams(golden, op, _MIN_GOLDEN, need_score=False)
        unk = sorted(set(g) - set(baseline["golden"]))
        if unk:
            raise ValueError("%s: golden streams %s were not in the baseline's golden shots" % (op, unk))
        gres = {}
        for k, v in g.items():
            b = baseline["golden"][k]
            neff = v.size * (1 - b["phi"]) / (1 + b["phi"])
            sig = (float(np.mean(v)) - b["centre"]) / (b["scale"] / math.sqrt(max(neff, 1.0)))
            gres[k] = {"sigmas": sig, "moved": bool(abs(sig) > _GOLDEN_SIGMAS)}
    imaging = [k for k in alarmed if k not in (_SCORE, "reject_rate")]
    gold_moved = [k for k, v in (gres or {}).items() if v["moved"]]
    can, cannot = [], []
    if not alarmed and not gold_moved:
        cause = "none"
        can.append("every stream is within its limits: nothing has moved enough to tell from chance")
    elif imaging or gold_moved:
        cause = "imaging"
        what = imaging + ["golden " + k for k in gold_moved]
        can.append("the imaging changed (%s moved): the score and the threshold no longer mean what they meant at "
                   "the baseline; fix the imaging, or learn a new baseline, before trusting them" % ", ".join(what))
        if any(k in alarmed for k in (_SCORE, "reject_rate")):
            cannot.append("whether the parts changed as well: the imaging change hides it")
    elif gres is not None:
        cause = "parts"
        can.append("the golden part reads as at the baseline while the score moved: the parts changed (more "
                   "defects, another lot or material), not the imaging")
    else:
        cause = "unknown"
        cannot.append("whether more parts are defective or the imaging drifted: both move the score; shoot the "
                      "golden part (golden=) or follow brightness and focus to tell them apart")
    if cause != "none":
        cannot.append("the true false-reject and miss rates now: without labels they are estimates under the "
                      "assumption given with them")
    record = {"at": at, "version": baseline["version"], "threshold": t, "n": n,
              "input_sha256": _fingerprint(st), "baseline_sha256": baseline["fingerprint"],
              "state": _NAMES[int(states[-1])], "since": since, "streams_alarmed": alarmed, "cause": cause,
              "prev": audit_prev or ""}
    line = json.dumps(record, sort_keys=True, ensure_ascii=True)
    record["hash"] = hashlib.sha256(line.encode("ascii")).hexdigest()
    return {"state": _NAMES[int(states[-1])], "states": states, "since": since, "streams": per, "threshold": thr,
            "golden": gres, "cause": cause, "can_say": can, "cannot_say": cannot, "audit": record,
            "audit_line": json.dumps(record, sort_keys=True, ensure_ascii=True)}
