"""sk_rolling_ball: an object narrower than the ball is not background"""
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


def scene():
    yy, xx = np.mgrid[:96, :96]
    return np.where((yy - 48) ** 2 + (xx - 48) ** 2 <= 100, 0.8, 0.2)


def test_disc_stays():
    # ball of 25 levels under a flat disc of radius 10: it rises by at most 25 - sqrt(25^2 - 11^2) = 2.6 levels of 255
    r = ap(scene(), "sk_rolling_ball", 1.0)
    rise = (25 - np.sqrt(25.0 ** 2 - 11.0 ** 2)) / 255
    assert 0.6 - rise - 1e-9 <= r[48, 48] <= 0.6
    assert np.all(r[:20] == 0)                                              # flat background is removed completely


def test_shipped_scratch_recipe_still_finds_the_scratch_only():
    # recipe tuned on the needle-shaped ball: its threshold moves with the corrected background
    import recipes
    import sample_images
    from scipy import ndimage as nd
    rec = next(r for r in recipes.RECIPES if r.get("image") == "metal_hairline_scratch")
    found = np.asarray(fs.run_pipeline(sample_images.load("metal_hairline_scratch"), rec["stages"])) > 0.5
    # ground truth shipped with the picture: every detected spot touches the scratch, and most of it is covered
    import os
    import imageio.v3 as iio
    png = os.path.join(os.path.dirname(sample_images.__file__), "studio_assets", "sample_images",
                       "metal_hairline_scratch.truth.png")
    true = np.asarray(iio.imread(png)).reshape(found.shape + (-1,))[..., 0] > 127
    near = nd.binary_dilation(true, np.ones((3, 3)), iterations=2)
    lab, n = nd.label(found, np.ones((3, 3)))
    assert n > 0 and set(np.unique(lab[near & found])) == set(range(1, n + 1))          # no false detection
    assert (nd.binary_dilation(found, np.ones((3, 3)), iterations=2) & true).sum() > 0.8 * true.sum()


def test_not_offered_for_tiles_with_a_short_halo():
    import ops
    import scale
    name = "sk_rolling_ball"
    img = np.random.default_rng(139).random((51, 53))
    fn = ops.RT[name]
    assert scale.scale_class(name)["tile_safe"]
    with pytest.warns(UserWarning, match="can need a halo of 25 pixels"):
        scale.process_tiled(fn, img, a=1.0, tile=23)
    halo = fs.tile_info(name)["reach"]
    np.testing.assert_array_equal(scale.process_tiled(fn, img, a=1.0, tile=23, halo=halo), fn(img, 1.0, 0.5))


def test_gpu_twin_agrees():
    torch = pytest.importorskip("torch")
    import accel
    out = accel._rolling_ball(torch.as_tensor(scene())[None, None], 1.0, 0.5, "cpu")[0, 0].numpy()
    assert np.abs(out - ap(scene(), "sk_rolling_ball", 1.0)).max() < 1e-9
