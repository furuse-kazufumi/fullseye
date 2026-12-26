"""polar_trans_image: the text must state the layout that the package (and its ring recipe) relies on"""
import warnings

import numpy as np
import pytest

pytest.importorskip("cv2")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_layout_and_text():
    # a bright spot 16 px to the right (angle 0) and one 16 px below the centre (quarter turn, clockwise)
    yy, xx = np.mgrid[:64, :64]
    for (cy, cx), row in (((31.5, 47.5), 0), ((47.5, 31.5), 16)):
        p = ap(np.exp(-((yy - cy) ** 2 + (xx - cx) ** 2) / 4.0), "polar_trans_image")
        r, c = np.unravel_index(p.argmax(), p.shape)
        assert r == row and abs(c - 32) <= 1                              # radius 16 of 32 over 64 columns
    for n in ("polar_trans_image", "polar_trans_image_ext"):
        assert "行 = 角度" in doc(n) and "列 = 半径" in doc(n)
    assert "横長の展開図" not in doc("polar_trans_image")
    assert "行 = 角度" in doc("polar_trans_image_inv") and "行 = 角度" in doc("xcv2_warp_logpolar")
