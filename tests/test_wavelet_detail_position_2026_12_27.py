"""xwt_directional_detail: the response lies on the edge"""
import warnings

import numpy as np
import pytest

pytest.importorskip("pywt")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_edges_at_all_positions():
    err = []
    for c in range(16, 48):
        e = np.full((64, 64), 0.2); e[:, c:] = 0.8                          # the edge lies at c - 0.5
        for im, b, ax in ((e, 0.5, 0), (e.T, 0.0, 1)):
            p = ap(im, "xwt_directional_detail", 0.5, b).sum(ax)
            err.append((p * np.arange(64)).sum() / p.sum() - (c - 0.5))
    assert np.sqrt(np.mean(np.square(err))) < 0.5 and np.abs(err).max() < 0.6   # half resolution: < 1 px


def test_middle_edge_is_exact():
    e = np.full((64, 64), 0.2); e[:, 32:] = 0.8
    p = ap(e, "xwt_directional_detail", 0.5, 0.5).sum(0)
    assert abs((p * np.arange(64)).sum() / p.sum() - 31.5) < 1e-9
