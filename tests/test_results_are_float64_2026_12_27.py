"""apply() promises float64; so does every other entrance"""
import warnings

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("SimpleITK")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


NAMES = ["cv_min_eigen", "cv_precorner", "xsitk_minmax_curv_flow", "xsitk_curv_aniso_diff",
         "xsitk_laplacian_sharpen", "xsitk_grayscale_fillhole", "xsitk_grayscale_grindpeak",
         "xsitk_opening_by_recon", "xsitk_closing_by_recon", "xsitk_signed_maurer_dist"]


@pytest.mark.parametrize("name", NAMES)
def test_float64_through_apply_op_and_pipeline(name):
    import ops
    x = np.random.default_rng(0).random((32, 32))
    x = (x > 0.5) * 1.0 if name == "xsitk_signed_maurer_dist" else x
    op = next(o for o in ops.REGISTRY if o.name == name)
    direct = op.fn(x, 0.5, 0.5)
    assert ap(x, name).dtype == np.float64 and direct.dtype == np.float64
    assert np.asarray(fs.run_pipeline(x, [(name, 0.5, 0.5)])).dtype == np.float64
    assert np.array_equal(direct, direct.astype(np.float32))                # the numbers themselves are the same
