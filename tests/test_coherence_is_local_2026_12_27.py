"""xsk_struct_coherence: (l1-l2)/(l1+l2), not divided by the maximum of the picture"""
import warnings

import numpy as np
import pytest

pytest.importorskip("skimage")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_crossed_gratings():
    yy, xx = np.mgrid[:96, :96]
    w = 0.5 + 0.2 * np.sin(2 * np.pi * xx / 6) + 0.12 * np.sin(2 * np.pi * yy / 6)
    true = (0.2 ** 2 - 0.12 ** 2) / (0.2 ** 2 + 0.12 ** 2)
    c = (slice(20, -20),) * 2
    assert abs(np.median(ap(w, "xsk_struct_coherence", 1.0)[c]) - true) < 0.01


def test_tiles_give_the_whole_picture():
    import ops
    import scale
    op = next(o for o in ops.REGISTRY if o.name == "xsk_struct_coherence")
    x = np.random.default_rng(0).random((90, 90))
    assert scale.scale_class(op)["tile_safe"]
    assert max(scale.tiling_error(op.fn, x, a, 0.5, tile=40) for a in (0.0, 0.5, 1.0)) < 1e-9
