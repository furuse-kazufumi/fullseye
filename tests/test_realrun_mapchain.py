"""map_chain: several translate / mirror / zoom moves in one pass, same as one call each."""
import numpy as np
import pytest

import realrun as R
from realrun import RunSet

Q = 2.0 ** -8


def _rand_set(rng, ndim, extent):
    n = int(rng.integers(0, 40))
    lead = extent[:-1] if extent is not False else [(0, 10)] * (ndim - 1)
    rows = np.stack([rng.integers(lo - 2, hi + 2, n) for lo, hi in lead], axis=1) \
        if n else np.zeros((0, ndim - 1), np.int64)
    s = rng.integers(-40, 400, n) / 16.0
    e = s + rng.integers(1, 120, n) / 32.0
    X = RunSet.from_rows(rows if ndim > 2 else rows[:, 0], s, e, ndim=ndim)
    return X if extent is False else X.with_extent(extent)


def _rand_stage(rng, ndim, exact=True):
    k = rng.integers(0, 3)
    if k == 0:
        off = tuple(int(v) for v in rng.integers(-6, 7, ndim - 1)) \
            + (float(rng.integers(-200, 200)) / 37.0,)
        return ("translate", off)
    if k == 1:
        ax = int(rng.integers(0, ndim))
        c = float(rng.integers(-6, 20)) / 2.0 if ax < ndim - 1 \
            else float(rng.integers(-100, 400)) / 13.0
        return ("mirror", ax, c)
    lead = tuple(int(v) for v in rng.integers(1, 4, ndim - 1))
    fx = float(2 ** int(rng.integers(0, 3))) if exact else float(rng.choice([0.5, 0.75, 3.0]))
    return ("zoom", lead + (fx,))


def _steps(X, stages):
    for st in stages:
        if st[0] == "translate":
            X = R.translate(X, st[1])
        elif st[0] == "mirror":
            X = R.mirror(X, *st[1:])
        else:
            X = R.zoom(X, st[1])
    return X


def _same(a, b):
    assert a.extent == b.extent
    assert a.equals(b), (a.rows(), a.starts, a.ends, b.rows(), b.starts, b.ends)


EXTENTS = {
    2: [((0, 12), (0, 20)), ((-3, 9), (-2.5, 17.25)), False],
    3: [((0, 6), (1, 8), (0, 15)), False],
}


@pytest.mark.parametrize("ndim", [2, 3])
@pytest.mark.parametrize("seed", range(60))
def test_exact_chain_matches_steps(ndim, seed):
    rng = np.random.default_rng(1000 * ndim + seed)
    for ext in EXTENTS[ndim]:
        X = _rand_set(rng, ndim, ext)
        stages = [_rand_stage(rng, ndim) for _ in range(int(rng.integers(1, 6)))]
        info = {}
        Y = R.map_chain(X, stages, info=info)
        _same(Y, _steps(X, stages))
        assert info["groups"] == [("folded", len(stages))]


@pytest.mark.parametrize("seed", range(40))
def test_mixed_chain_matches_steps(seed):
    rng = np.random.default_rng(seed)
    for ext in EXTENTS[2]:
        X = _rand_set(rng, 2, ext)
        stages = [_rand_stage(rng, 2, exact=bool(rng.integers(0, 2))) for _ in range(5)]
        info = {}
        _same(R.map_chain(X, stages, info=info), _steps(X, stages))
        assert sum(n for _, n in info["groups"]) == 5


def test_groups_split_at_rounding_zoom():
    X = RunSet.from_rows([0, 1], [0.5, 1.0], [3.0, 4.0], ndim=2)
    info = {}
    R.map_chain(X, [("translate", (1, 0.5)), ("zoom", (1, 0.75)), ("mirror", 0, 2),
                    ("zoom", (2, 4.0))], info=info)
    assert info["groups"] == [("folded", 1), ("single", 1), ("folded", 2)]


def test_clip_in_the_middle_is_kept():
    # the first move pushes rows out of the extent; moving back must not restore them
    X = RunSet.from_rows([0, 1, 2], [0.0, 0.0, 0.0], [5.0, 5.0, 5.0], ndim=2,
                         extent=((0, 4), (0, 8)))
    st = [("translate", (3, 4.0)), ("translate", (-3, -4.0))]
    Y = R.map_chain(X, st)
    _same(Y, _steps(X, st))
    assert Y.rows().ravel().tolist() == [0]
    assert Y.ends.tolist() == [4.0]


def test_empty_and_identity():
    X = RunSet.empty(2, extent=((0, 4), (0, 8)), quantum=Q)
    _same(R.map_chain(X, [("zoom", (2, 2.0))]), _steps(X, [("zoom", (2, 2.0))]))
    Y = RunSet.from_rows([0, 3], [0.25, 1.0], [2.0, 6.5], ndim=2)
    _same(R.map_chain(Y, []), Y)


def test_family_needs_a_mode_and_each_maps_every_element():
    a = RunSet.from_rows([0], [0.0], [2.0], ndim=2, extent=((0, 6), (0, 10)))
    b = RunSet.from_rows([3], [4.0], [7.0], ndim=2, extent=((0, 6), (0, 10)))
    F = R.RunFamily.from_runsets([a, b], ndim=2, extent=a.extent)
    st = [("mirror", 1, 5.0), ("translate", (1, 0.0))]
    with pytest.raises(TypeError, match="family"):
        R.map_chain(F, st)
    G = R.map_chain(F, st, family="each")
    for x, y in zip(F, G):
        _same(y, _steps(x, st))


@pytest.mark.parametrize("stage, msg", [
    (("rotate", 1), "each stage"),
    (("translate", (0.5, 1.0)), "integers"),
    (("translate", (1,)), "entries"),
    (("mirror", 2, 0.0), "axis"),
    (("mirror", 0, 0.3), "half-integer"),
    (("zoom", (0, 1.0)), "positive integers"),
    (("zoom", (1, -1.0)), "positive"),
])
def test_bad_stages(stage, msg):
    X = RunSet.from_rows([0], [0.0], [1.0], ndim=2)
    with pytest.raises(ValueError, match=msg):
        R.map_chain(X, [stage])
