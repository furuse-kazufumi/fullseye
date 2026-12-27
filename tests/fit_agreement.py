"""Is the answer of a fit the same as that of the reference? One rule for the tests and for independent measurements.

The author's rule (2026-12-27): the same when the difference is at most 1/1024 of the spread that the noise of the data gives the
answer (its standard deviation; not 1/1024 of the value). Where the spread is almost 0, the looser of 2.3e-10 of the value and
2.3e-10 of the size of its group decides. The residual must not grow, and a refusal must stay the same refusal.
"""
import numpy as np

SHARE = 1.0 / 1024.0
ROUNDING = 2.3e-10
COST = 1e-9


def spread_of_runs(runs):
    """Spread of each answer over fits (rows) of the same problem with other noise.

    The smaller of the standard deviation and 1.4826 times the median distance from the median: one fit in twenty that ended
    somewhere else makes the standard deviation 200 times as large, and then any answer would be the same.
    """
    runs = np.asarray(runs, float)
    if runs.ndim != 2 or len(runs) < 3 or not runs.shape[1]:
        raise ValueError("runs must be a table with at least 3 fits and 1 answer, got shape %r" % (runs.shape,))
    robust = 1.4826 * np.median(np.abs(runs - np.median(runs, axis=0)), axis=0)
    return np.minimum(np.std(runs, axis=0, ddof=1), robust)


def spread_from_jacobian(jacobian, residual):
    """The same from one fit: noise estimated from the residual, sent through the Jacobian. nan: the data do not decide the answer."""
    jacobian, residual = np.asarray(jacobian, float), np.asarray(residual, float).ravel()
    m, n = jacobian.shape
    if m < n:
        return np.full(n, np.nan)
    length = np.linalg.norm(jacobian, axis=0)
    if not (length > 0).all():
        return np.full(n, np.nan)
    _, s, vt = np.linalg.svd(jacobian / length, full_matrices=False)
    if s[-1] <= s[0] * max(m, n) * np.finfo(float).eps:
        return np.full(n, np.nan)
    noise = np.sqrt(residual @ residual / (m - n)) if m > n else 0.0
    return noise * np.sqrt(((vt / s[:, None]) ** 2).sum(axis=0)) / length


def compare_fits(reference, other, spread, *, size, cost_reference, cost_other, cost_floor):
    """``dict(same, share, answer_ok, cost_ok)``.

    ``spread`` has one value for each answer; ``size``: how large the values of the group of each answer are (1 for a unit vector, the
    extent of the data for a place), one value for each answer or one for all. ``cost_floor``: a sum of squares below this is 0 within
    rounding; it counts only when both costs are below it, and it may not be larger than the squares of 2.3e-10 of the sizes together.
    ``share``: largest difference as a part of the spread, over the answers whose spread is what decides (nan: none). No answers,
    answers of another shape and an answer without a finite spread are never the same.
    """
    reference, other, spread, size = (np.asarray(x, float) for x in (reference, other, spread, size))
    if reference.shape != other.shape or not reference.size:
        return {"same": False, "share": float("nan"), "answer_ok": False, "cost_ok": False}
    if spread.shape != reference.shape or size.shape not in ((), reference.shape):
        raise ValueError("spread %r and size %r do not fit answers of shape %r" % (spread.shape, size.shape, reference.shape))
    size = np.broadcast_to(size, reference.shape)
    limit = float(((ROUNDING * size) ** 2).sum())
    if not 0.0 <= cost_floor <= limit:
        raise ValueError("cost_floor %g is above what rounding explains, %g" % (cost_floor, limit))
    difference = np.abs(other - reference)
    floor = ROUNDING * np.maximum(np.abs(reference), np.abs(size))
    known = np.isfinite(spread)
    answer_ok = bool(known.all() and (difference <= np.maximum(SHARE * np.where(known, spread, 0.0), floor)).all())
    judged = known & (SHARE * np.where(known, spread, 0.0) > floor)
    share = float((difference[judged] / spread[judged]).max()) if judged.any() else float("nan")
    cost_ok = bool(np.isfinite(cost_reference) and (cost_other <= cost_reference * (1.0 + COST)
                                                    or max(cost_reference, cost_other) <= cost_floor))
    return {"same": answer_ok and cost_ok, "share": share, "answer_ok": answer_ok, "cost_ok": cost_ok}
