# -*- coding: utf-8 -*-
"""partlearn — learn to tell good parts from bad ones by their features, and say how far that can be trusted.

* :func:`object_learn` — from samples of both kinds to a model: everything is decided inside the samples, and tried on parts that were held back.
* :func:`object_judge` — the model on a table of new parts: ``good``, ``bad`` or ``unknown``.

Which way to take:

* Only good parts: :func:`mtmethod.mt_space` and :func:`mtmethod.mt_limit`. Several kinds of good parts: :func:`grouping.group_mixture` finds them.
* Good and bad parts, a condition a person can read and move: :func:`mtmethod.mt_ranges`.
* Good and bad parts, fewest errors: :func:`object_learn`. The Mahalanobis-Taguchi method looks only at how far a part is from the good ones; this looks
  at the direction in which the bad ones lie as well.

``method="normal"`` is discriminant analysis: a normal distribution for each kind, with covariances between a common one (linear, Fisher) and
one for each kind (quadratic), drawn towards independence as far as the samples ask for it (Friedman 1989). It is computed directly, there is nothing to converge
and no starting point. ``method="few"`` is logistic regression on the items and their squares with an absolute penalty, which leaves only some items in use.
It has a single best solution whatever the start; ``convergence`` says how exactly it was reached, and an unfinished one is refused.

The densities are those of :func:`mvclass.train_class_gmm`, the choice of the limit that of :mod:`mtmethod`. :func:`cropweed.fisher_lda_fit` is the linear case
with a fixed ridge and without any trial. The names are provisional: they may change before 2.0.0.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Optional

import numpy as np

from mtmethod import _least_loss, _positive, _share, _Table
from mtmethod import _as_mapping, _middle_angle, _said_of_suspects, _same_units, _suspects, _unwrap, _wide
from mvclass import _log_gauss
from objitems import ITEMS

__all__ = ["object_learn", "object_judge"]

_LEAST = 10                       # parts of each kind
_FAR = 30.0                       # standard deviations: farther values count as this far when learning
_OWN = (0.0, 0.25, 0.5, 0.75, 1.0)
_SHRINK = (0.9, 0.5, 0.2, 0.05, 0.01, 0.0)
_PENALTY = (0.6, 0.35, 0.2, 0.12, 0.07, 0.04, 0.025, 0.015, 0.008, 0.004, 0.002, 0.001)   # of the smallest one that leaves no item
_STEPS = 100
_EXACT = 1e-6
_MOST_ITEMS = {"normal": 400, "few": 200}
_RIDGE = 1e-4                     # variance (of standardised items) taken where the samples have none within either kind
_UNUSED = (4.0, 1.25)             # an item that is not in use: unknown beyond so many spreads, and so many times as far as the farthest sample
_SERIES = 0.65                    # AUC from which early and late good parts count as different


# --------------------------------------------------------------------------------------------------------------------- #
# The two ways of learning, on standardised items                                                                       #
# --------------------------------------------------------------------------------------------------------------------- #
def _no_scatter(common: np.ndarray) -> bool:
    return bool(np.trace(common) <= 1e-12 * len(common))


def _normal_fit(z: np.ndarray, y: np.ndarray, own: float, shrink: float) -> list:
    """(mean, covariance) for good and bad. *own* 0: one common covariance, 1: one for each kind. Unbiased (divisor n - 1)."""
    mean = [z[y == k].mean(0) for k in (0, 1)]
    dev = [z[y == k] - mean[k] for k in (0, 1)]
    each = [d.T @ d for d in dev]
    common = (each[0] + each[1]) / (len(z) - 2)
    if _no_scatter(common):                                                # every item is the same within each kind, as with a yes-no gauge
        common, each = _RIDGE * np.eye(len(common)), [_RIDGE * np.eye(len(common)) * (len(d) - 1) for d in dev]
    out = []
    for k in (0, 1):
        c = (1 - own) * common + own * each[k] / (len(dev[k]) - 1)
        out.append((mean[k], (1 - shrink) * c + shrink * np.trace(c) / len(c) * np.eye(len(c))))
    return out


def _normal_score(model: list, z: np.ndarray) -> np.ndarray:
    """Logarithm of how much better the bad parts explain a row than the good ones."""
    return _log_gauss(z, *model[1]) - _log_gauss(z, *model[0])


def _nearest(model: list, z: np.ndarray) -> np.ndarray:
    """Squared distance / items to the nearer kind."""
    return np.min([np.einsum("ij,ij->i", z - m, np.linalg.solve(c, (z - m).T).T) for m, c in model], axis=0) / z.shape[1]


def _with_squares(z: np.ndarray, scale: Optional[tuple] = None) -> tuple:
    q = np.hstack([z, np.minimum(z * z, 100.0)])
    if scale is None:
        sd = q.std(0)
        scale = q.mean(0), np.where(sd > 1e-9, sd, 1.0)
    return (q - scale[0]) / scale[1], scale


def _weights(y: np.ndarray) -> np.ndarray:
    """Both kinds weigh the same in the fit; what an error costs decides the limit afterwards."""
    w = np.where(y == 1, 0.5 / max((y == 1).sum(), 1), 0.5 / max((y == 0).sum(), 1))
    return w / w.sum()


def _first_penalty(q: np.ndarray, y: np.ndarray) -> float:
    """The smallest penalty at which no item is used."""
    w = _weights(y)
    return float(np.abs(q.T @ (w * (y - w @ y))).max())


def _logistic_fit(q: np.ndarray, y: np.ndarray, penalty: float, start: Optional[np.ndarray] = None) -> tuple:
    """Weighted logistic regression with an absolute penalty: Newton steps, each solved item by item on those that can move.

    Returns the coefficients (constant first) and ``iterations``, ``residual`` (largest breach of the conditions of the optimum) and ``converged``.
    """
    x, w = np.hstack([np.ones((len(q), 1)), q]), _weights(y)
    r = np.full(x.shape[1], penalty)
    r[0] = 0.0
    b = np.zeros(x.shape[1]) if start is None else start.copy()

    def loss(b):
        e = x @ b
        return float((w * (np.logaddexp(0, e) - y * e)).sum() + (r * np.abs(b)).sum())
    now = loss(b)
    for step in range(_STEPS + 1):
        p = 1 / (1 + np.exp(-np.clip(x @ b, -500, 500)))
        g = x.T @ (w * (p - y))
        breach = np.where(b != 0, np.abs(g + r * np.sign(b)), np.maximum(np.abs(g) - r, 0))
        if breach.max() < _EXACT or step == _STEPS:
            break
        at = np.flatnonzero((b != 0) | (breach > 0))
        if len(at) > 300:
            at = np.sort(at[np.argsort(-breach[at] - 1e3 * (b[at] != 0), kind="stable")[:300]])
        xa = x[:, at]
        h = (xa * (w * p * (1 - p))[:, None]).T @ xa
        own = np.maximum(np.diag(h), 1e-12)
        d, hd = np.zeros(len(at)), np.zeros(len(at))
        for _ in range(200):
            largest = 0.0
            for j in range(len(at)):
                u = b[at[j]] + d[j] - (g[at[j]] + hd[j]) / own[j]
                move = math.copysign(max(abs(u) - r[at[j]] / own[j], 0.0), u) - b[at[j]] - d[j]
                if move:
                    d[j] += move
                    hd += move * h[:, j]
                    largest = max(largest, abs(move) * math.sqrt(own[j]))
            if largest < 1e-9:
                break
        slope = float(g[at] @ d + (r[at] * (np.abs(b[at] + d) - np.abs(b[at]))).sum())
        t = 1.0
        while True:
            new = b.copy()
            new[at] += t * d
            then = loss(new)
            if then <= now + 1e-4 * t * slope + 1e-15 or t < 1e-10:
                break
            t /= 2
        b, now = new, then
    return b, {"iterations": step, "residual": float(breach.max()), "converged": bool(breach.max() < _EXACT)}


# --------------------------------------------------------------------------------------------------------------------- #
# One learning set: items, setting, limit                                                                               #
# --------------------------------------------------------------------------------------------------------------------- #
def _folds(y: np.ndarray, k: int, seed: int, same=None) -> np.ndarray:
    """Number of the share each row is in; both kinds spread evenly, rows with the same number in *same* stay together."""
    rng, f = np.random.default_rng(seed), np.empty(len(y), np.int64)
    if same is not None:
        one, at = np.unique(same, return_inverse=True)
        bad = np.bincount(at, y, len(one)) * 2 > np.bincount(at, minlength=len(one))
        return _folds(bad.astype(np.int64), k, seed)[at]
    for kind in (0, 1):
        rows = rng.permutation(np.flatnonzero(y == kind))
        f[rows] = np.arange(len(rows)) % k
    return f


class _Learned:
    """A model from the rows *x* (nan = missing) with y 0 good, 1 bad. Nothing outside these rows is looked at."""

    def __init__(self, x, y, names, periods, method, cost, most_missing, op, seed=0, steps=(), same=None):
        self.op, self.method, self.left_out = op, method, {}
        n = len(x)
        gone = np.isnan(x).sum(0)
        centre, keep, self.watch = np.zeros(len(names)), [], {}
        for j, name in enumerate(names):
            v = x[np.isfinite(x[:, j]), j]
            if len(v) < 2 or gone[j] > max(1, most_missing * n):
                self.left_out[name] = "%d of %d parts (%.1f %%) have no value" % (gone[j], n, 100 * gone[j] / n)
                continue
            if periods[name]:
                centre[j], agree = _middle_angle(v, periods[name])
                if agree < 0.5:
                    self.left_out[name] = "the parts lie in every direction: the angle has no middle"
                    continue
            straight = _unwrap(v, centre[j], periods[name]) if periods[name] else v
            low, high = _wide(straight, name in steps, *_UNUSED)
            if not (periods[name] and high - low >= periods[name]):
                self.watch[name] = {"low": low, "high": high, "period": float(periods[name])}
            if not periods[name] and np.ptp(v) <= 1e-9 * max(np.abs(v).max(), 1e-300):
                self.left_out[name] = "the same in all parts"
                continue
            keep.append(j)
        if not keep:
            raise ValueError("%s: no item is left: %s" % (op, "; ".join("%s (%s)" % i for i in self.left_out.items())))
        self.at_all = list(names)
        self.at, self.names = np.array(keep), [names[j] for j in keep]
        self.centre, self.period = centre[keep], np.array([periods[k] for k in self.names])
        s = self._straight(x)
        whole = np.isfinite(s).all(1)
        s, y, same = s[whole], y[whole], None if same is None else same[whole]
        if min((y == 0).sum(), (y == 1).sum()) < 4:
            raise ValueError("%s: too few parts have a value for every item (%d good, %d bad)" % (op, (y == 0).sum(), (y == 1).sum()))
        self.mean, sd = s.mean(0), s.std(0)
        self.std = np.where(sd > 1e-12 * np.maximum(np.abs(self.mean), 1e-300), sd, 1.0)
        z = np.clip((s - self.mean) / self.std, -_FAR, _FAR)
        inner = _folds(y, min(5, int((y == 0).sum()), int((y == 1).sum())), seed, same)
        getattr(self, "_learn_" + method)(z, y, inner, cost)
        self.reach = self._learn_reach(z, y, inner)
        used = {self.names[j] for j in self.used}
        self.watch = {n: w for n, w in self.watch.items() if n not in used}

    def _straight(self, x):
        s = np.array(x[:, self.at], np.float64)
        for j, p in enumerate(self.period):
            if p:
                s[:, j] = _unwrap(s[:, j], self.centre[j], p)
        return s

    def _settle(self, trials, settings, y, cost):
        """Setting and limit with the least loss on the inner held-back parts; of equal ones the simpler, which comes first."""
        best = None
        for one, s in zip(settings, trials):
            if np.isfinite(s).all():
                limit, loss = _least_loss(s[y == 0], s[y == 1], cost, positive=False)
                if best is None or loss < best[0] - 1e-9:
                    best = loss, one, limit
        if best is None:
            raise ValueError("%s: no setting could be computed for all parts of the samples" % self.op)
        s = trials[settings.index(best[1])]
        kept = s[(y == 0) & (s < best[2])]                                  # as far on the other side as no good part went: not good, unknown
        self.lowest = float(min(kept.min(), kept.mean() - 3 * kept.std()) - best[2]) if len(kept) > 1 else -math.inf
        if len(kept) > 1 and np.ptp(kept) <= 1e-9 * np.abs(kept).max():     # all the same but for rounding: leave room for rounding
            self.lowest -= 1e-6 * (1 + float(np.abs(kept).max()))
        return best[1], float(best[2])

    def _learn_normal(self, z, y, inner, cost):
        settings = [(own, shrink) for own in _OWN for shrink in _SHRINK]
        trials = np.full((len(settings), len(y)), np.nan)
        for k in np.unique(inner):
            a, b = inner != k, inner == k
            for i, (own, shrink) in enumerate(settings):
                try:
                    trials[i, b] = _normal_score(_normal_fit(z[a], y[a], own, shrink), z[b])
                except (ValueError, np.linalg.LinAlgError):                # singular without shrinking: that setting is out
                    pass
        (own, shrink), self.limit = self._settle(trials, settings, y, cost)
        self.model, self.used = _normal_fit(z, y, own, shrink), np.arange(z.shape[1])
        self.setting = {"own_covariance": own, "shrink": shrink}
        self.convergence = {"iterations": 0, "residual": 0.0, "converged": True}

    def _learn_few(self, z, y, inner, cost):
        q, self.scale = _with_squares(z)
        trials = np.full((len(_PENALTY), len(y)), np.nan)
        for k in np.unique(inner):
            a, b = inner != k, inner == k
            first, c = _first_penalty(q[a], y[a]), None
            for i, share in enumerate(_PENALTY):
                c, info = _logistic_fit(q[a], y[a], share * first, c)
                if info["converged"]:
                    trials[i, b] = c[0] + q[b] @ c[1:]
        share, self.limit = self._settle(trials, _PENALTY, y, cost)
        first, c = _first_penalty(q, y), None
        for s in _PENALTY[:_PENALTY.index(share) + 1]:
            c, info = _logistic_fit(q, y, s * first, c)
        if not info["converged"]:
            raise ValueError("%s: the regression did not converge in %d steps (residual %.2g, %g is asked for); fewer items or method='normal'" % (
                self.op, info["iterations"], info["residual"], _EXACT))
        p = z.shape[1]
        self.model, self.convergence = c, info
        self.used = np.flatnonzero((c[1:p + 1] != 0) | (c[p + 1:] != 0))
        self.setting = {"penalty": share * first, "penalty_share": share}

    def _learn_reach(self, z, y, inner):
        """How far from the nearer kind the parts lie that were not used to compute it; beyond the farthest nothing was learned."""
        if not len(self.used):
            self.kinds = None
            return math.inf
        u = z[:, self.used]
        own, shrink = (self.setting["own_covariance"], max(self.setting["shrink"], 0.01)) if self.method == "normal" else (0.0, 0.1)
        far = np.empty(len(y))
        for k in np.unique(inner):
            far[inner == k] = _nearest(_normal_fit(u[inner != k], y[inner != k], own, shrink), u[inner == k])
        self.kinds = _normal_fit(u, y, own, shrink)
        still = np.concatenate([u[y == k] - u[y == k].mean(0) for k in (0, 1)])
        return max(float(far.max()), 1.0 if _no_scatter(still.T @ still / (len(y) - 2)) else 0.0)

    def _learn_usual(self, x, y):
        """Middle and spread, item by item, of the samples that the model calls good: what the good parts of a later table should look like."""
        s = self.judge(x)[0]
        z = self.rows(x)[s < 0]
        ok = np.isfinite(z).sum(0) > 2
        self.usual = np.zeros((2, z.shape[1])) if len(z) < 3 else np.array([
            [np.nanmean(z[:, j]) if ok[j] else 0.0 for j in range(z.shape[1])], [np.nanstd(z[:, j]) if ok[j] else 0.0 for j in range(z.shape[1])]])

    def rows(self, x) -> np.ndarray:
        return (self._straight(x) - self.mean) / self.std

    def score(self, z) -> np.ndarray:
        """Above 0: bad."""
        z = np.clip(z, -_FAR, _FAR)
        if self.method == "normal":
            return _normal_score(self.model, z) - self.limit
        return self.model[0] + _with_squares(z, self.scale)[0] @ self.model[1:] - self.limit

    def judge(self, x) -> tuple:
        """Score (nan where unknown) and reach (above 1: outside what was learned; nan: a value is missing)."""
        z = self.rows(x)
        need = np.isfinite(z[:, self.used]).all(1)
        self.why = np.where(need, "", "a value is missing").astype(object)
        z = np.where(np.isfinite(z), z, 0.0)                               # items that are not in use may be missing
        score, reach = np.full(len(z), np.nan), np.full(len(z), np.nan)
        if need.any():
            reach[need] = _nearest(self.kinds, z[need][:, self.used]) / self.reach if self.kinds is not None else 0.0
            inside = need & (np.nan_to_num(reach, nan=np.inf) <= 1)
            self.why[need & ~inside] = "unlike all samples"
            for n, w in self.watch.items():                                # items the model does not use: nobody else would look
                v = x[:, self.at_all.index(n)]
                v = _unwrap(v, (w["low"] + w["high"]) / 2, w["period"]) if w["period"] else v
                with np.errstate(invalid="ignore"):
                    far = inside & ((v < w["low"]) | (v > w["high"]))
                self.why[far] = "%s is far from all samples, and the model does not use it" % n
                inside &= ~far
            if inside.any():
                score[inside] = self.score(z[inside])
                beyond = score < self.lowest
                self.why[beyond] = "farther from the bad samples than any good one: unlike all samples"
                score[beyond] = np.nan
        return score, reach


# --------------------------------------------------------------------------------------------------------------------- #
# Trials on parts that were held back                                                                                   #
# --------------------------------------------------------------------------------------------------------------------- #
def _auc(score, y) -> float:
    """Percentage of the pairs of a good and a bad part that the score puts in the right order."""
    from scipy.stats import rankdata
    ok = np.isfinite(score)
    score, y = score[ok], y[ok]
    n, m = int((y == 0).sum()), int((y == 1).sum())
    if not n or not m:
        return math.nan
    return float((rankdata(score)[y == 1].sum() - m * (m + 1) / 2) / (n * m))


def _try(x, y, names, periods, method, cost, most_missing, op, folds, repeats, order=False, steps=(), same=None) -> dict:
    """Everything learned again without a part of the samples and tried on that part, *repeats* times over."""
    from scipy import stats
    one = np.arange(len(y)) if same is None else np.unique(same, return_inverse=True)[1]
    scores, errors, aucs = np.full((repeats, len(y)), np.nan), [], []
    fall, used, settings = np.zeros(len(names)), np.zeros(len(names)), []
    for r in range(repeats):
        f = _folds(y, folds, 100 + r, same)
        for k in range(folds):
            a, b = f != k, f == k
            m = _Learned(x[a], y[a], names, periods, method, cost, most_missing, op, seed=r, steps=steps, same=None if same is None else same[a])
            s = scores[r, b] = m.judge(x[b])[0]
            settings.append(m.setting)
            g, h = s[y[b] == 0], s[y[b] == 1]
            errors.append(50 * (np.mean(~(g < 0)) + np.mean(h < 0)))
            aucs.append(_auc(s, y[b]))
            used[m.at[m.used]] += 1
            if order:
                z = m.rows(x[b])
                z = z[np.isfinite(s)]
                z = np.where(np.isfinite(z), z, 0.0)
                yb, rng = y[b][np.isfinite(s)], np.random.default_rng(k)
                whole = _auc(m.score(z), yb)
                for j in m.used:
                    mixed = z.copy()
                    mixed[:, j] = rng.permutation(mixed[:, j])
                    fall[m.at[j]] += np.nan_to_num(whole - _auc(m.score(mixed), yb))
    count = folds * repeats

    def width(v):                                                          # corrected for the shared samples: Nadeau and Bengio 2003
        return float(stats.t.ppf(0.975, count - 1) * math.sqrt(np.nanvar(v, ddof=1) * (1 / count + 1 / (folds - 1))))

    def by_part(what, kind):                                               # a part counts once, with the share of its pictures
        at = np.unique(one[y == kind], return_inverse=True)[1]
        views = np.bincount(at)
        return np.array([np.bincount(at, w) / views for w in what[:, y == kind].astype(float)])

    def at_most(share):                                                    # exact binomial bound: no error among 30 parts still allows 10 %
        n, k = share.shape[1], math.ceil(share.sum(1).mean() - 1e-9)
        return 100.0 if k >= n else float(100 * stats.beta.ppf(0.95, k + 1, n - k))
    dropped, missed = by_part(scores >= 0, 0), by_part(scores < 0, 1)
    lost, blank = by_part(np.isnan(scores), 0), by_part(np.isnan(scores), 1)
    return {"dropped": float(100 * dropped.mean()), "missed": float(100 * missed.mean()), "dropped_at_most": at_most(dropped),
            "missed_at_most": at_most(missed), "unknown_good": float(100 * lost.mean()), "unknown_bad": float(100 * blank.mean()),
            "good_parts": dropped.shape[1], "bad_parts": missed.shape[1],
            "error": float(50 * (dropped.mean() + lost.mean() + missed.mean())), "width": width(errors), "auc": float(np.nanmean(aucs)), "auc_width": width(aucs),
            "folds": folds, "repeats": repeats, "settings": settings, "_scores": scores, "_fall": fall / count, "_used": used / count}


def _series(x, y, names, periods, most_missing, op, place, same=None) -> Optional[dict]:
    """Can the first half of the good parts be told from the second half? They should be alike."""
    g = np.flatnonzero(y == 0)
    g = g[np.argsort(place[g], kind="stable")]
    one = np.arange(len(g)) if same is None else np.unique(same[g], return_inverse=True)[1]
    if one.max() + 1 < 4 * _LEAST:                                         # parts, not pictures
        return None
    turn = np.empty(one.max() + 1, np.int64)                               # the parts in the order of their middle picture; one part lies in one half
    turn[np.argsort(np.bincount(one, np.arange(len(g))) / np.bincount(one), kind="stable")] = np.arange(len(turn))
    half = (turn[one] >= len(turn) // 2).astype(np.int64)
    try:
        t = _try(x[g], half, names, periods, "normal", 1.0, most_missing, op, 5, 1, same=None if same is None else one)
    except ValueError:
        return None
    from scipy import stats
    s = t["_scores"][0]
    if same is not None:                                                   # one value for each part: pictures of one part are no evidence of their own
        seen = np.isfinite(s)
        with np.errstate(invalid="ignore"):
            s = np.bincount(one[seen], s[seen], len(turn)) / np.bincount(one[seen], minlength=len(turn))
        half = (turn >= len(turn) // 2).astype(np.int64)
    ok = np.isfinite(s)
    p = float(stats.mannwhitneyu(s[ok & (half == 1)], s[ok & (half == 0)], alternative="greater").pvalue)
    return {"auc": t["auc"], "p_value": p, "differ": bool(t["auc"] >= _SERIES and p < 0.01)}


# --------------------------------------------------------------------------------------------------------------------- #
# The two operators                                                                                                     #
# --------------------------------------------------------------------------------------------------------------------- #
def object_learn(table: dict, good: list[int], bad: list[int], items: str | list[str] | None = None, method: str = "normal", miss_cost: float = 1.0,
                 taken: str | list | None = None, part: str | list | None = None, tone: str | list[str] | None = None, turned: bool | None = None, periods: dict | None = None,
                 folds: int = 5, repeats: int = 2, most_missing: float = 0.05, most_items: int | None = None) -> dict:
    """Learn from good and bad samples to judge parts by their features, with the errors to expect on new parts.

    All settings and the limit are chosen inside the samples, by the loss ``dropped good parts + miss_cost x missed bad parts`` on parts that were
    held back there; the errors told are from an outer round of parts that had no say in any choice.

    Parameters
    ----------
    table : dict
        One row per part, as :func:`object_table` gives it, or any mapping of names to columns of numbers.
    good, bad : list of int
        Numbers (``label``) of the samples, at least 10 of each kind.
    items : str, list or dict, optional
        Items to use, or the answer of :func:`mt_items`. Default: all numbers of the table without places and angles.
    method : str
        ``"normal"``: discriminant analysis with all items, for most cases. ``"few"``: logistic regression that keeps only the items it needs.
    miss_cost : float
        What a missed bad part costs, when a good part dropped costs 1.
    taken : str or list, optional
        When the parts were pictured: a column of the table, or one number for each row. Default: the order of the rows. See ``series``.
    part : str or list, optional
        Which rows show the same part (a column, or one number for each row), when parts were pictured more than once. They are held back together;
        otherwise the errors told are far too good. Numbers or names. Neither this column nor *taken* is used as an item.
    tone : str or list, optional
        Items that depend on the light, for the second trial without them. Default: the grey and colour items of :func:`object_table`.
    turned, periods
        As in :func:`mt_space`.
    folds, repeats : int
        The samples are divided into *folds* parts, each held back once, and that *repeats* times over.
    most_missing : float
        An item that a larger share of the samples lacks is left out.
    most_items : int, optional
        With more items than this ``ValueError`` before the work begins. Default 400, for ``"few"`` 200.

    Returns
    -------
    dict
        ``model`` (for :func:`object_judge`), ``items`` (in use), ``order`` (all items tried, the most useful first: ``item``, ``fall`` = by how much the AUC falls
        on held-back parts when its values are mixed up, ``steady`` = share of the trials that used it), ``setting`` (what was chosen inside),
        ``held_back``: ``dropped`` and ``missed`` in percent, ``dropped_at_most`` and ``missed_at_most`` (what so few samples allow at most, at 95 %: no miss
        among 30 bad parts still allows 10 %; with *part* these are parts, not pictures: each part counts once, with the share of its pictures judged
        wrong, in all rates and limits here; ``good_parts`` and ``bad_parts`` say how many there were), ``unknown_good`` and ``unknown_bad`` in percent, ``error`` (mean of the good parts
        that do not pass, unknown ones included, and the bad ones that do) with its ``width`` (95 % of the cases lie within ± that; two ways differ only when
        their difference is wider; near 0 without errors, then read ``missed_at_most``), ``auc`` with ``auc_width``, ``settings`` (of each trial), ``dropped_good`` and ``missed_bad`` (numbers of the parts judged wrong in at least half of the repeats); ``without_tone`` (the same without
        the items in *tone*, or None), ``series`` (``auc`` with which the first half of the good parts can be told from the second, ``p_value``,
        ``differ``), ``convergence`` (``iterations``, ``residual``, ``converged``), ``suspects`` (``good``,
        ``bad``: samples far from the others of their kind, as in :func:`mt_space`; none is removed), ``left_out`` and ``notes``. An empty input raises ``ValueError``.

    Notes
    -----
    Bad samples are often pictured on another day than good ones. A model can then learn the light instead of the fault, and the trials cannot see it,
    because the parts held back come from the same pictures. ``series`` is the warning: good parts should not differ by when they were taken. Take good and
    bad parts in turn, and trust ``without_tone`` more when it warns.

    Examples
    --------
    >>> import numpy as np
    >>> r = np.random.default_rng(0); x = r.normal(size=(90, 3)); x[60:, 0] += 3; x[60:, 1] -= 1
    >>> m = object_learn(dict(zip(["length", "weight", "other"], x.T)), good=range(1, 61), bad=range(61, 91))
    >>> m["order"]["item"][0], m["held_back"]["error"] < 12
    ('length', True)
    >>> object_judge(m, {"length": [0.0, 3.1, 90.0], "weight": [0.1, -1.0, 0.0], "other": [0.0, 0.0, 0.0]})["verdict"].tolist()
    ['good', 'bad', 'unknown']
    """
    op = "object_learn"
    table = _as_mapping(table, op)
    if method not in _MOST_ITEMS:
        raise ValueError("%s: method must be 'normal' or 'few', got %r" % (op, method))
    for name, v, low, high in (("folds", folds, 2, 20), ("repeats", repeats, 1, 50)):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or not low <= v <= high:
            raise ValueError("%s: %s must be a whole number from %d to %d, got %r" % (op, name, low, high, v))
    t = _Table(op, table, items, periods, turned)
    g, b = t.groups(good, bad)
    cost, most_missing = _positive(miss_cost, "miss_cost", op), _share(most_missing, op)
    if min(len(g), len(b)) < _LEAST:
        raise ValueError("%s: at least %d good and %d bad parts are needed, got %d and %d; with fewer use object_suggest, with good ones only mt_space" % (
            op, _LEAST, _LEAST, len(g), len(b)))
    most = _MOST_ITEMS[method] if most_items is None else most_items
    if isinstance(most, bool) or not isinstance(most, (int, np.integer)) or most < 1:
        raise ValueError("%s: most_items must be a whole number from 1, got %r" % (op, most_items))
    if len(t.names) > most:
        raise ValueError("%s: %d items are more than %d (most_items); leave out what cannot matter, choose with samples of their own (items=mt_items(table, "
                         "good[::2], bad[::2]), then the others here), or raise most_items and wait" % (op, len(t.names), most))
    place = _places(taken, table, len(t.x), op)
    left = _not_items(t, table, {"part": part, "taken": taken}, np.concatenate([g, b]))
    rows = np.concatenate([g, b])
    same = None if part is None else _places(part, table, len(t.x), op, "part")[rows]
    x, y = t.x[rows], np.r_[np.zeros(len(g), np.int64), np.ones(len(b), np.int64)]
    notes = t.notes + t.choice_note(g, b)
    notes += left
    if part is None:
        notes.append("tried as if each row were a part of its own; if parts were pictured more than once, say which rows show the same part (part=...)")
    if taken is None:
        notes.append("whether good and bad samples were pictured on different days was not looked at (taken=...)")
    folds = int(min(folds, len(g), len(b)))
    if same is not None:
        many = [len(np.unique(same[k])) for k in (slice(len(g)), slice(len(g), None))]
        if min(many) < 5:
            raise ValueError("%s: %d different good and %d different bad parts are too few, 5 of each are needed" % (op, *many))
        folds = min(folds, *many)
    args = method, cost, most_missing, op
    m = _Learned(x, y, t.names, t.periods, *args, steps=t.whole, same=same)
    m._learn_usual(x, y)
    held = _try(x, y, t.names, t.periods, *args, folds, int(repeats), order=True, steps=t.whole, same=same)
    scores, fall, used = held.pop("_scores"), held.pop("_fall"), held.pop("_used")
    for key, kind, wrong in (("dropped_good", 0, scores >= 0), ("missed_bad", 1, scores < 0)):
        held[key] = t.labels[rows[(y == kind) & (wrong.mean(0) >= 0.5)]]
    series = _series(x, y, t.names, t.periods, most_missing, op, place[rows], same)
    plain, light = None, _tone(tone, t, op)
    rest = [j for j, n in enumerate(t.names) if n not in light]
    if light and rest:
        try:
            plain = _try(x[:, rest], y, [t.names[j] for j in rest], t.periods, *args, folds, int(repeats), steps=t.whole, same=same)
            plain = {k: v for k, v in plain.items() if not k.startswith("_") and k != "settings"}
        except ValueError:
            notes.append("the items that do not depend on the light are too few or too poor for a trial of their own")
    who = {}
    for kind, r in (("good", g), ("bad", b)):
        z = m.rows(t.x[r])
        full = np.isfinite(z).all(1)
        who[kind] = _suspects(z[full], t.labels[r][full], m.names)
        if kind == "good":
            notes += _said_of_suspects(who[kind], len(r))
        elif len(who[kind]["label"]):
            notes.append("%d of the %d bad samples lie far from the other bad ones (%s): another kind of fault, or not bad at all; look at them"
                         % (len(who[kind]["label"]), len(r), ", ".join(map(str, who[kind]["label"][:12].tolist()))))
    unseen = [n for n in m.watch if n not in m.left_out]
    if unseen:
        notes.append("the model does not use %s: a fault that shows only there is noticed only when the value is far from all samples (then unknown)"
                     % ", ".join(unseen))
    if m.left_out:
        notes.append("left out: " + "; ".join("%s: %s" % i for i in m.left_out.items()))
    if not held["auc"] - held["auc_width"] > 0.5:
        notes.append("on parts held back this is not surely better than guessing (AUC %.2f ± %.2f, guessing has 0.5): these features do not tell the samples apart"
                     % (held["auc"], held["auc_width"]))
    if series is None:
        notes.append("whether the pictures changed in the course of time was not looked at: that takes %d good parts" % (4 * _LEAST))
    elif series["differ"]:
        notes.append("the first half of the good parts%s can be told from the second half (AUC %.2f, 0.5 would be right): the features also tell how the "
                     "pictures were taken, and the model may have learned that instead of the fault. Take good and bad parts in turn%s" % (
                         "" if taken is not None else " in the order of the table", series["auc"],
                         "; without grey and colour items the error is %.0f instead of %.0f %%" % (plain["error"], held["error"]) if plain else ""))
    if taken is not None and _auc(place[rows], y) in (0.0, 1.0):
        notes.append("all bad samples were taken %s all good ones: the model may tell the day and not the fault, and no trial with these samples can show it; take "
                     "both kinds in turn" % ("after" if _auc(place[rows], y) == 1 else "before"))
    if plain and plain["error"] > max(1.5 * held["error"], held["error"] + 5):
        notes.append("without grey and colour items the error grows from %.0f to %.0f %%: the model lives on the light; if good and bad parts were not pictured under "
                     "the same light, do not believe it" % (held["error"], plain["error"]))
    if part is None and (_alike(m.rows(t.x[g])) or _alike(m.rows(t.x[b]))):
        notes.append("many samples are nearly the same: if parts were pictured more than once, say which rows show the same part (part=...); without it the errors "
                     "told are too good")
    if held["unknown_good"] + held["unknown_bad"] > 0:
        notes.append("%.1f %% of the good and %.1f %% of the bad parts held back are unknown: a value is missing, or they lie outside what was learned"
                     % (held["unknown_good"], held["unknown_bad"]))
    if not len(m.used):
        notes.append("no item is in use: the model gives every part the same answer")
    ranked = np.argsort(-fall, kind="stable")
    model = {"kind": "object_learn", "method": method, "names": m.names, "at_mean": m.centre, "periods": m.period, "mean": m.mean, "std": m.std,
             "used": m.used, "limit": m.limit, "reach": m.reach, "kinds": m.kinds, "fit": m.model, "scale": getattr(m, "scale", None),
             "lowest": m.lowest, "usual": m.usual, "watch": m.watch, "units": dict(t.units)}
    return {"model": model, "items": [m.names[j] for j in m.used], "order": {"item": [t.names[j] for j in ranked], "fall": fall[ranked], "steady": used[ranked]},
            "setting": m.setting, "held_back": held, "without_tone": plain, "series": series, "convergence": m.convergence, "suspects": who, "left_out": m.left_out,
            "notes": list(dict.fromkeys(notes + t.direction_note(g, [m.names[j] for j in m.used], turned)))}


def _alike(z: np.ndarray) -> bool:
    """Do rows lie much closer together in pairs than different parts would (drawn with the same covariance)?"""
    from scipy.spatial import cKDTree
    z = z[np.isfinite(z).all(1)]
    if len(z) < 20 or z.shape[1] < 2:
        return False
    drawn = np.random.default_rng(0).multivariate_normal(z.mean(0), np.cov(z, rowvar=False), len(z), method="eigh")
    near = [np.median(cKDTree(q).query(q, 2)[0][:, 1]) for q in (z, drawn)]
    return bool(near[0] < 0.4 * near[1])


def _not_items(t: _Table, table: Mapping, given: Mapping, rows: np.ndarray) -> list:
    """Takes the columns that say which part or when out of the items: they tell good from bad by how the samples were gathered. Returns the notes."""
    notes, out = [], []
    for what, v in given.items():
        if v is None:
            continue
        name = v if isinstance(v, str) else None
        code = _places(v, table, len(t.x), t.op, what)
        code = np.unique(code, return_inverse=True)[1]
        many, r = len(np.unique(code[rows])), code[rows]
        for j, n in enumerate(t.names):
            x = t.x[rows, j]
            if n == name or (name is None and not isinstance(v, str) and np.asarray(v).dtype.kind in "iuf" and np.array_equal(t.x[:, j], np.asarray(v, float))):
                out.append(j)
                notes.append("%s says %s and is not used as an item" % (n, "which part it is" if what == "part" else "when it was pictured"))
            elif np.isfinite(x).all() and many > 2:
                own = np.unique(x, return_inverse=True)[1]
                line = own.std() > 0 and abs(np.corrcoef(own, r)[0, 1]) > 0.999
                if line or (many < len(rows) and own.max() + 1 == many == len(np.unique(own * many + r))):
                    notes.append("%s goes along with %s, value for value: it may tell which sample it is and not what is wrong with it; leave it out (items=...)" % (n, what))
    keep = [j for j in range(len(t.names)) if j not in out]
    for j in keep:
        step = np.diff(t.x[np.sort(rows), j])
        if len(step) >= 19 and np.isfinite(step).all() and step.any() and ((step >= 0).all() or (step <= 0).all()):
            notes.append("%s only grows or only falls from row to row, like a number or a time: then it tells which sample it is and not what is wrong with it; leave it "
                         "out (items=...) or give it as part or taken" % t.names[j])
    if not keep:
        raise ValueError("%s: there is no item left besides part and taken" % t.op)
    t.x, t.names = t.x[:, keep], [t.names[j] for j in keep]
    return notes


def _moved(m: _Learned, x: np.ndarray, score: np.ndarray) -> list:
    """Items in which the parts called good lie to one side of the good samples: more than half a spread, and more than chance moves a mean."""
    z = m.rows(x)[score < 0]
    if len(z) < 10:
        return []
    out = []
    for j, n in enumerate(m.names):
        v = z[np.isfinite(z[:, j]), j]
        mid, sd = m.usual[:, j]
        if sd > 0 and len(v) >= 10:
            by = (v.mean() - mid) / sd
            if abs(by) > max(0.5, 4 / math.sqrt(len(v))):
                out.append("%s by %+.1f standard deviations" % (n, by))
    return out


def _places(taken, table, n, op, what="taken") -> np.ndarray:
    if taken is None:
        return np.arange(n)
    if isinstance(taken, str):
        if taken not in table:
            raise ValueError("%s: the table has no column %r (%s)" % (op, taken, what))
        taken = table[taken]
    v = np.asarray(taken)
    if what == "part" and v.shape == (n,) and v.dtype.kind in "OUS" and None not in v.tolist():
        v = np.unique(v.astype(str), return_inverse=True)[1]               # names of parts
    if what == "taken" and v.shape == (n,) and v.dtype.kind in "OUS":
        try:
            v = v.astype("datetime64[s]")                                  # dates as text
        except (TypeError, ValueError):
            pass
        if v.dtype.kind == "M" and np.isnat(v).any():
            raise ValueError("%s: taken has no time for some rows" % op)
    if v.shape != (n,) or v.dtype.kind not in "iufbM" or (v.dtype.kind == "f" and np.isnan(v).any()):
        raise ValueError("%s: %s needs one number or time for each of the %d rows" % (op, what, n))
    return v


def _tone(tone, t, op) -> set:
    if tone is None:
        return {n for n in t.names if n in ITEMS and ITEMS[n].group in ("gray", "color")}
    names = set(tone.replace(",", " ").split() if isinstance(tone, str) else tone)
    strange = sorted(names - set(t.names))
    if strange:
        raise ValueError("%s: tone names %s, not among the items in use" % (op, ", ".join(map(repr, strange))))
    return names


def object_judge(model: dict, table: dict) -> dict:
    """Judge the parts of a table with what :func:`object_learn` has learned: good, bad, or unknown.

    Parameters
    ----------
    model : dict
        The answer of :func:`object_learn`, or its ``model``.
    table : dict
        One row per part, with the items the model uses.

    Returns
    -------
    dict
        The table with the columns ``verdict`` (``"good"``, ``"bad"``, ``"unknown"``), ``bad_score`` (below 0 good, from 0 bad, ``nan`` when unknown, so that
        ``select_rows(answer, "bad_score < 0")`` keeps the good ones only) and ``reach`` (distance from the nearer kind as a share of the farthest one seen
        while learning; above 1 the part is unlike all samples and therefore unknown, ``nan``: a value is missing) and ``why`` (the reason for an unknown, else empty). ``notes`` tells when 10 or more parts called good are shifted as a whole
        against the good samples; a shift below half a standard deviation (more with few parts) is not told, and with fewer than 10 nothing is looked at. An empty input raises ``ValueError``.

    Examples
    --------
    >>> import numpy as np
    >>> x = np.random.default_rng(1).normal(size=(60, 2)); x[30:] += 3
    >>> m = object_learn({"a": x[:, 0], "b": x[:, 1]}, good=range(1, 31), bad=range(31, 61))
    >>> object_judge(m, {"a": [0.2, 3.0, float("nan")], "b": [0.1, 3.0, 0.0]})["verdict"].tolist()
    ['good', 'bad', 'unknown']
    """
    op = "object_judge"
    d = model.get("model", model) if isinstance(model, Mapping) else None
    if not isinstance(d, Mapping) or d.get("kind") != "object_learn":
        raise ValueError("%s: the first argument must be the answer of object_learn" % op)
    m = object.__new__(_Learned)
    try:
        m.op, m.method, m.names, m.used = op, d["method"], list(d["names"]), np.asarray(d["used"], np.int64)
        m.centre, m.period, m.mean, m.std = (np.asarray(d[k], np.float64) for k in ("at_mean", "periods", "mean", "std"))
        m.limit, m.reach, m.kinds, m.model, m.scale = float(d["limit"]), float(d["reach"]), d["kinds"], d["fit"], d["scale"]
        m.lowest, m.usual = float(d["lowest"]), np.asarray(d["usual"], np.float64)
        m.watch, learned = {n: {k: float(w[k]) for k in ("low", "high", "period")} for n, w in d["watch"].items()}, dict(d["units"])
        sizes = {len(m.names), len(m.centre), len(m.period), len(m.mean), len(m.std)}
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("%s: the model is damaged" % op) from None
    if len(sizes) != 1 or not (m.std > 0).all() or (len(m.used) and not 0 <= m.used.min() <= m.used.max() < len(m.names)):
        raise ValueError("%s: the model is damaged: its parts do not fit together" % op)
    table = _as_mapping(table, op)
    needed = [m.names[j] for j in m.used]
    lacking = [n for n in needed if n not in table]
    if lacking:
        raise ValueError("%s: the table has no column %s, which the model uses" % (op, ", ".join(map(repr, lacking))))
    m.at_all = m.names + [n for n in m.watch if n not in m.names]
    present = [n for n in m.at_all if n in table]
    period = {**{n: w["period"] for n, w in m.watch.items()}, **dict(zip(m.names, m.period))}
    if present:
        t = _Table(op, table, present, {n: period[n] for n in present if period[n]}, exact=True)
        _same_units(op, learned, t.units)
        rows = len(t.x)
    else:                                                                  # a model that uses nothing
        rows = max((len(v) for v in table.values() if np.ndim(v) == 1), default=0)
    x = np.full((rows, len(m.at_all)), np.nan)
    for k, n in enumerate(m.at_all):
        if n in present:
            x[:, k] = t.x[:, t.names.index(n)]
    m.at = np.arange(len(m.names))
    score, reach = m.judge(x)
    verdict = np.where(np.isnan(score), "unknown", np.where(score < 0, "good", "bad"))
    out = {k: v for k, v in table.items() if k not in ("verdict", "bad_score", "reach", "why")}
    if "columns" in out:
        out["columns"] = [c for c in out["columns"] if c not in ("verdict", "bad_score", "reach", "why")] + ["verdict", "bad_score", "reach", "why"]
    out.update(verdict=verdict, bad_score=score, reach=reach, why=m.why)
    moved = _moved(m, x, score)
    if (score < 0).sum() < 10:
        out["notes"] = [*out.get("notes", ()), "%d parts called good are too few (10 are needed): whether the whole table is shifted against the samples was not looked "
                        "at" % (score < 0).sum()]
    elif not moved:
        out["notes"] = [*out.get("notes", ()), "no shift of the whole table against the samples is seen; one below %.1f standard deviations would not be told"
                        % max(0.5, 4 / math.sqrt((score < 0).sum()))]
    one = [n for n in m.at_all if n in present and (n in learned) != (n in t.units)]
    if one:
        out["notes"] = [*out.get("notes", ()), "only %s says the units of %s: whether they are the same was not checked"
                        % ("the samples' table" if one[0] in learned else "this table", ", ".join(one))]
    if moved:
        out["notes"] = [*out.get("notes", ()), "the parts called good are shifted as a whole against the good samples: %s. Another light, scale or batch? Then more bad "
                        "parts may pass than told; check the set-up, or learn again" % ", ".join(moved)]
    blind = [n for n in m.watch if n not in table]
    if blind:
        out["notes"] = [*out.get("notes", ()), "not in this table, so nobody looks whether they are far off: %s" % ", ".join(blind)]
    return out
