"""高密度パッチの学習と採点を調べる。 / Check dense patch fitting and scoring."""
import numpy as np
import pytest

import anomaly_patch as ap


@pytest.mark.parametrize("shape,groups,n_dims", [
    ((25, 33), ("gradient", "gabor", "lbp"), None),
    ((24, 32), ("intensity", "fourier", "color"), 6),
])
def test_dense_global_fit_and_score_above_old_feature_limit(monkeypatch, shape, groups, n_dims):
    rng = np.random.default_rng(139)
    size = (*shape, 3) if "color" in groups else shape
    train = rng.uniform(.1, .9, (3, *size))
    query = train[0].copy()
    query[8:16, 7:15] += .2
    kw = dict(stride=2, scales=(1.0, 2.0), groups=groups, n_dims=n_dims, pool="global")

    reference = ap.patchdist_fit(train, **kw)
    if "fourier" in groups:
        assert any(name.startswith("fourier_") for name in reference["names"])
    want = ap.patchdist_score(query, reference)
    monkeypatch.setattr(ap, "_MAX_FEATURES", train.shape[0] * np.prod(reference["grid"]) * reference["dim"] - 1)
    monkeypatch.setattr(ap, "_PATCH_BLOCK_VALUES", 300, raising=False)
    model = ap.patchdist_fit(train, **kw)
    score = ap.patchdist_score(query, model)
    for key in ("mean", "precision", "shrinkage_map", "dims"):
        np.testing.assert_array_equal(model[key], reference[key])
    assert model["names"] == reference["names"]
    assert score["image_score"] == want["image_score"] > 0
    assert score["scale_checked"] == want["scale_checked"]
    np.testing.assert_array_equal(score["grid"], want["grid"])
    np.testing.assert_array_equal(score["map"], want["map"])


@pytest.mark.parametrize("shape,shrinkage", [((23, 39), "auto"), ((32, 28), 0.2)])
def test_position_precision_refusal_explains_what_fits(monkeypatch, shape, shrinkage):
    train = np.random.default_rng(139).random((3, *shape))
    opts = dict(stride=2, scales=(1.0,), groups=("gradient", "gabor"), shrinkage=shrinkage)
    reference = ap.patchdist_fit(train, n_dims=2, **opts)
    want = ap.patchdist_score(train[-1], reference)
    monkeypatch.setattr(ap, "_MAX_FEATURES", 2000)
    monkeypatch.setattr(ap, "_PATCH_BLOCK_VALUES", 40)
    with pytest.raises(ValueError, match="precision.*n_dims.*larger stride.*pool='global'"):
        ap.patchdist_fit(train, **opts)
    reduced = ap.patchdist_fit(train, n_dims=2, **opts)
    for key in ("precision", "mean", "shrinkage_map"):
        np.testing.assert_array_equal(reduced[key], reference[key])
    score = ap.patchdist_score(train[-1], reduced)
    assert score["image_score"] == want["image_score"] > 0
    np.testing.assert_array_equal(score["grid"], want["grid"])
    np.testing.assert_array_equal(score["map"], want["map"])
