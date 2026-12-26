"""xsk3_diameter_closing: longest side of the bounding box, as the text now says"""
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


def test_longest_side_and_text():
    for h, w, filled in ((3, 3, True), (1, 3, True), (4, 1, False), (4, 4, False)):   # threshold 4 at a = 0
        x = np.full((40, 40), 0.5); x[10:10 + h, 10:10 + w] = 0.2
        assert (ap(x, "xsk3_diameter_closing", 0.0)[10, 10] == 0.5) == filled
    assert "対角線" not in doc("xsk3_diameter_closing") and "長い方の辺" in doc("xsk3_diameter_closing")
