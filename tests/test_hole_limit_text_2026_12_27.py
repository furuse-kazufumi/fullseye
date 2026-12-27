"""sk_remove_holes: a hole of exactly the limit is filled, as the text now says"""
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


def test_limit_and_text():
    from skimage.morphology import remove_small_holes
    def left(area):
        h = np.ones((20, 20)); h[5, 5:5 + area] = 0
        return ap(h, "sk_remove_holes", 0.0)[5, 5] == 0                     # limit 8 at a = 0
    probe = np.ones((5, 5), bool); probe[2, 2] = False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        inclusive = bool(remove_small_holes(probe, area_threshold=1)[2, 2])   # library 0.26: yes, 0.25: no
    assert not left(7) and left(9) and left(8) == (not inclusive)
    assert "以下" in doc("sk_remove_holes") and "未満" not in doc("sk_remove_holes")
