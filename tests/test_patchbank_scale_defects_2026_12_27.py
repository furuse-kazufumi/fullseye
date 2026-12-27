"""patchbank_score takes a picture with a defect of any contrast and refuses one on another pixel scale."""
import numpy as np
import pytest

import anomaly_patch as A

N = 96


def _ground(seed, level=128.0, sd=3.0):
    return np.clip(np.round(level + np.random.default_rng(seed).normal(0, sd, (N, N))), 0, 255)


def _model(level=128.0, dtype=np.float64, k=1.0, **kw):
    return A.patchbank_fit(np.stack([(_ground(i, level) * k).astype(dtype) for i in range(3)]), coreset=0.05, **kw)


@pytest.fixture(scope="module")
def models():
    return {lv: _model(lv) for lv in (8.0, 40.0, 128.0, 230.0)}


@pytest.mark.parametrize("level", [8.0, 40.0, 128.0, 230.0])
@pytest.mark.parametrize("area", [0.0001, 0.001, 0.01, 0.1, 0.3])
@pytest.mark.parametrize("value", [0.0, 60.0, 180.0, 255.0])
def test_a_defect_is_scored(models, level, area, value):
    im = _ground(50, level)
    im.ravel()[:max(1, int(round(area * im.size)))] = value
    assert np.isfinite(A.patchbank_score(im, models[level])["image_score"])


def test_a_bright_scratch_is_the_highest_place(models):
    im = _ground(51)
    im[40:43, 20:80] = 255.0
    m = A.patchbank_score(im, models[128.0])["map"]
    r, c = np.unravel_index(m.argmax(), m.shape)
    assert 32 <= r <= 50 and 12 <= c <= 88


@pytest.mark.parametrize("level", [8.0, 40.0, 128.0, 230.0])
@pytest.mark.parametrize("factor", [255.0, 257.0, 16.0, 1 / 255.0, 1 / 257.0])
@pytest.mark.parametrize("defect", [False, True])
def test_another_scale_is_refused(models, level, factor, defect):
    im = _ground(52, level)
    if defect:
        im[:20] = 255.0
    with pytest.raises(ValueError, match="pixel scale"):
        A.patchbank_score(im * factor, models[level])


def test_16_bit_against_8_bit_integers():
    m8, m16 = _model(dtype=np.uint8), _model(dtype=np.uint16, k=257)
    im = _ground(53)
    with pytest.raises(ValueError, match="pixel scale"):
        A.patchbank_score((im * 257).astype(np.uint16), m8)
    with pytest.raises(ValueError, match="pixel scale"):
        A.patchbank_score(im.astype(np.uint8), m16)
    dark = np.random.default_rng(0).integers(0, 3, (N, N)).astype(np.uint8)      # the light is off: an anomaly, no mix-up
    assert A.patchbank_score(dark, m8)["image_score"] > A.patchbank_score(im.astype(np.uint8), m8)["image_score"]


def test_mostly_black_pictures():
    """A dark field: 85 % exact zeros. The bright part tells the scale."""
    def pic(seed):
        x = np.random.default_rng(seed).normal(0, 2, (N, N)).clip(0)
        x[:, 40:54] = _ground(seed, 100.0)[:, 40:54]
        x[:, :36] = 0
        x[:, 58:] = 0
        return x
    m = A.patchbank_fit(np.stack([pic(i) for i in range(3)]), coreset=0.05, groups=("gradient", "gabor"))
    im = pic(9)
    im[60:64, 5:30] = 255.0
    A.patchbank_score(im, m)
    for f in (255.0, 1 / 255.0):
        with pytest.raises(ValueError, match="pixel scale"):
            A.patchbank_score(pic(9) * f, m)


def test_a_model_from_before_the_quantiles():
    m = _model()
    del m["input_quantiles"]
    im = _ground(54)
    im[40:43] = 255.0
    A.patchbank_score(im, m)
    with pytest.raises(ValueError, match="pixel scale"):
        A.patchbank_score(im * 255.0, m)
