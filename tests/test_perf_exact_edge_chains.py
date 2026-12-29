"""旧版との照合。 / Comparison with the previous implementation."""

import warnings

import numpy as np
import pytest

import backends_auto
import fullseye
from backends_auto import _N4, _ND


def _previous_link_chains(mask, min_len=3):
    H, W = mask.shape
    on = set(zip(*[a.tolist() for a in np.nonzero(mask)]))
    if not on:
        return []

    def nbrs(p):
        y, x = p
        for dy, dx in _N4 + _ND:  # 4 近傍を先に。 / Visit orthogonal neighbors first.
            q = (y + dy, x + dx)
            if q in on:
                yield q

    deg = {p: sum(1 for _ in nbrs(p)) for p in on}
    starts = sorted(p for p in on if deg[p] <= 1) + sorted(p for p in on if deg[p] > 1)
    seen = set()

    def walk(p):
        out = []
        cur = p
        while True:
            nxt = next((q for q in nbrs(cur) if q not in seen), None)
            if nxt is None:
                return out
            seen.add(nxt)
            out.append(nxt)
            cur = nxt

    chains = []
    for s in starts:
        if s in seen:
            continue
        seen.add(s)
        fwd = walk(s)
        bwd = walk(s)
        pts = bwd[::-1] + [s] + fwd
        if len(pts) >= 4 and not bwd and max(abs(pts[-1][0] - s[0]), abs(pts[-1][1] - s[1])) <= 1:
            pts.append(s)  # 始点で閉じる。 / Close the loop at its starting point.
        if len(pts) >= min_len:
            chains.append(np.asarray(pts, np.float64))
    return chains


@pytest.mark.parametrize("seed", range(28))
def test_edges_sub_pix_keeps_order_and_subpixel_coordinates(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    image = rng.random((68, 132))[:, ::2] * .03
    for row, col in rng.integers(0, 58, size=(8, 2)):
        image[row:row + 7, col:col + 8] += .8
    kind = seed % 14
    if kind == 0:
        image[4:13, -2:] = 1.0
        image[13:25, :2] = 1.0
    elif kind == 1:
        image.fill(.5)
    elif kind == 2:
        image = image[::-1].astype(">f8")
    elif kind == 3:
        image = image[:1, :1]
    elif kind == 4:
        image = image[:0]
    elif kind == 5:
        image[0, 0] = np.nan
    elif kind == 6:
        image = np.ma.array(image, mask=(image > .5))
    elif kind == 7:
        image *= 1e-310
    elif kind == 8:
        image[:] = rng.random(image.shape)
    elif kind == 13:
        image = image.view(np.recarray)
    image.setflags(write=False)

    def observe():
        with warnings.catch_warnings(record=True) as logged:
            warnings.simplefilter("always")
            try:
                result = fullseye.apply(image, "edges_sub_pix", a=.5, on_error="raise", device="cpu")
            except (ValueError, TypeError) as exc:
                result = type(exc), str(exc)
        return result, [(warning.category, str(warning.message)) for warning in logged]

    with monkeypatch.context() as old:
        old.setattr(backends_auto, "_link_chains", _previous_link_chains)
        expected, expected_warnings = observe()
    actual, actual_warnings = observe()
    assert actual_warnings == expected_warnings
    np.testing.assert_equal(actual, expected)


@pytest.mark.parametrize("seed", range(28))
def test_edge_chain_graph_preserves_raster_ties_at_borders(seed):
    rng = np.random.default_rng(seed)
    mask = rng.random((14, (1, 2, 17)[seed % 3])) > seed / 28
    np.testing.assert_equal(backends_auto._link_chains(mask), _previous_link_chains(mask))
