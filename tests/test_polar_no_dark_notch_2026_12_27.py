"""polar_trans_image / tf_log_polar: a uniform picture stays uniform"""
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


@pytest.mark.parametrize("name", ["polar_trans_image", "polar_trans_image_ext", "tf_log_polar"])
@pytest.mark.parametrize("shape", [(48, 96), (96, 48), (65, 65), (20, 300)])
def test_uniform(name, shape):
    assert np.abs(ap(np.full(shape, 0.5), name, 1.0) - 0.5).max() < 1e-12


def test_other_pixels_are_bit_identical_to_cv2():
    import cv2
    h, w = 48, 96
    x = np.random.default_rng(0).random((h, w))
    ref = cv2.warpPolar(x.astype(np.float32), (w, h), ((w - 1) / 2, (h - 1) / 2), h / 2,
                        cv2.WARP_POLAR_LINEAR + cv2.INTER_LINEAR, np.zeros((h, w), np.float32))
    y = np.arange(w) * (h / 2 / w) * np.sin(np.arange(h) * 2 * np.pi / h)[:, None]
    inside = np.abs(y) <= (h - 1) / 2
    got = ap(x, "polar_trans_image")
    assert np.array_equal(got[inside], ref.astype(np.float64)[inside]) and 0 < (~inside).sum() < 20
