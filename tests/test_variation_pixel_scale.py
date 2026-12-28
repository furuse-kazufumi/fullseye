"""画素尺度の取り違えと露光の違いを区別する。 / Distinguish pixel-scale errors from exposure changes."""
import warnings

import numpy as np
import pytest

import inspection
import varmodel


@pytest.fixture(params=["score", "compare"])
def variation(request):
    if request.param == "score":
        def fit(stack):
            model = varmodel.varmodel_fit(stack, spread="std", spread_floor=1e-6)
            # 位置合わせは別の試験で検証する。 / Alignment is covered separately.
            model["alignment"]["observable"] = False
            return model

        def score(image, model):
            return varmodel.varmodel_score(image, model)["z"]
    else:
        fit = inspection.create_variation_model
        score = inspection.compare_variation_model
    return fit, score


@pytest.fixture(params=[86, 151])
def pictures(request):
    yy, xx = np.indices((24, 32))
    part = request.param + (xx % 8) * 4 + (yy % 4) * 3
    noise = np.random.default_rng(request.param).integers(-2, 3, (12, *part.shape))
    return part + noise, part


SCALES = {
    "byte": lambda x: x.astype(np.uint8),
    "word": lambda x: (x * 257).astype(np.uint16),
    "unit": lambda x: x / 255,
    "float-byte": lambda x: x.astype(float),
    "float-word": lambda x: (x * 257).astype(float),
}


@pytest.mark.parametrize("trained,used", [
    ("unit", "byte"), ("unit", "word"), ("unit", "float-byte"), ("unit", "float-word"),
    ("byte", "unit"), ("byte", "word"), ("byte", "float-word"),
    ("word", "unit"), ("word", "byte"), ("word", "float-byte"),
    ("float-byte", "unit"), ("float-byte", "word"), ("float-byte", "float-word"),
    ("float-word", "unit"), ("float-word", "byte"), ("float-word", "float-byte"),
])
def test_wrong_pixel_scale_has_an_action(variation, pictures, trained, used):
    fit, score = variation
    stack, part = pictures
    model = fit(SCALES[trained](stack))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(ValueError, match="pixel scale.*rescale the image to the training scale"):
            score(SCALES[used](part), model)


@pytest.mark.parametrize("trained,used", [
    ("byte", "float-byte"), ("float-byte", "byte"),
    ("word", "float-word"), ("float-word", "word"),
])
def test_dtype_cast_at_same_scale_is_bit_exact(variation, pictures, trained, used):
    fit, score = variation
    stack, part = pictures
    model = fit(SCALES[trained](stack))
    part = part.copy()
    part[8:12, 12:16] += 25
    actual = score(SCALES[used](part), model)
    want = score(SCALES[trained](part), model)
    assert actual[9, 13] > 0
    np.testing.assert_array_equal(actual, want)


@pytest.mark.parametrize("train_full_range", [False, True])
def test_uint16_container_can_hold_either_scale(variation, pictures, train_full_range):
    fit, score = variation
    stack, part = pictures
    wide = SCALES["word"]
    narrow = np.uint16
    trained, used = (wide, narrow) if train_full_range else (narrow, wide)
    model = fit(trained(stack))
    with pytest.raises(ValueError, match="pixel scale"):
        score(used(part), model)


@pytest.mark.parametrize("scale", SCALES)
def test_exposure_defects_and_old_models_keep_their_values(variation, pictures, scale):
    fit, score = variation
    stack, part = pictures
    model = fit(SCALES[scale](stack))
    legacy = {k: v for k, v in model.items() if not k.startswith("input_")}
    defect = part.copy()
    defect[:16] = 250
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for image in (part * .5, part * .8, part * 1.25, part * 2, defect, part / 10000,
                      part * 0, part * 0 + 1, part * 0 + 255):
            img = SCALES[scale](np.clip(image, 0, 255))
            np.testing.assert_array_equal(score(img, model), score(img, legacy))
        # 旧モデルの保存データには尺度がない。 / Saved legacy models contain no scale.
        assert np.count_nonzero(score(part * 1000.0, legacy)) == part.size


@pytest.mark.parametrize("level", [105, 155])
def test_inspection_checks_scale_over_readable_pixels(level):
    rng = np.random.default_rng(level)
    stack = level + rng.uniform(-3, 3, (12, 24, 32))
    stack[0, 2, 4] = np.nan
    with pytest.warns(RuntimeWarning, match="unreadable"):
        model = inspection.create_variation_model(im / 255 for im in stack)
    photo = np.full(stack.shape[1:], level + .25)
    photo[2, 5] = np.inf
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(ValueError, match="pixel scale"):
            inspection.compare_variation_model(photo, model)
    with pytest.warns(RuntimeWarning, match="2 of 768 pixels were not inspected"):
        result = inspection.compare_variation_model(photo / 255, model)
    assert np.count_nonzero(result) == 2
