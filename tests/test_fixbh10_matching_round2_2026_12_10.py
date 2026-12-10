"""FIXBH10 の資源上限と shape metric の回帰 / resource and metric regressions."""

from __future__ import annotations

import math

import numpy as np
import pytest

import featmatch
import features
import intensityreg
import shapematch


def _image(shape=(32, 32)):
    return featmatch.synthetic_scene(shape, seed=17)


def _feature_table(descriptors, kind):
    descriptors = np.asarray(descriptors)
    n = descriptors.shape[0]
    return {
        "kind": "features",
        "detector": "test",
        "xy": np.column_stack([np.arange(n), np.zeros(n)]).astype(np.float64),
        "scale": np.ones(n),
        "angle": np.zeros(n),
        "response": np.ones(n),
        "octave": np.zeros(n, dtype=int),
        "descriptors": descriptors,
        "descriptor_kind": kind,
        "image_shape": (32, 32),
    }


def test_sift_rejects_scale_count_before_building_the_pyramid(monkeypatch):
    image = _image((32, 48))
    calls = []

    def forbidden(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("the SIFT pyramid must not be built")

    monkeypatch.setattr(featmatch, "_gaussian_octaves", forbidden)
    safe = max(3, math.ceil(math.log2(min(2 * n - 1 for n in image.shape))))
    with pytest.raises(ValueError, match=rf"n_scales={safe + 1} exceeds the safe limit {safe}"):
        featmatch.features_sift(image, n_scales=safe + 1)
    assert calls == []


def test_sift_keeps_a_supported_129_scale_count():
    result = featmatch.features_sift(
        _image(), n_octaves=1, n_scales=1, max_features=20
    )
    assert result["detector"] == "sift"
    assert result["descriptors"].shape[1] == 128


def test_feature_matchers_reject_dense_distance_matrix_before_calculation(monkeypatch):
    n = 3_000
    binary = _feature_table(np.zeros((n, 1), dtype=np.uint8), "binary")
    calls = []

    def forbidden(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("distance calculation must not start")

    monkeypatch.setattr(featmatch, "_distances", forbidden)
    with pytest.raises(ValueError, match="9000000 descriptor pairs exceed the safe limit"):
        featmatch.features_match(binary, binary)
    assert calls == []

    floats = np.zeros((n, 1), dtype=np.float64)
    with pytest.raises(ValueError, match="9000000 descriptor pairs exceed the safe limit"):
        features.match_descriptors(floats, floats)


def test_feature_matchers_keep_129_nearest_neighbour_results():
    a_binary = _feature_table(np.array([[0], [255]], dtype=np.uint8), "binary")
    b_binary = _feature_table(np.array([[0], [1], [255]], dtype=np.uint8), "binary")
    got = featmatch.features_match(a_binary, b_binary, ratio=0.8, mutual=True)
    np.testing.assert_array_equal(got["idx"], [[0, 0], [1, 2]])
    np.testing.assert_array_equal(got["distance"], [0.0, 0.0])

    a_float = np.array([[0.0], [10.0]])
    b_float = np.array([[0.0], [1.0], [10.0]])
    np.testing.assert_array_equal(
        features.match_descriptors(a_float, b_float, ratio=0.8, mutual=True),
        [[0, 0], [1, 2]],
    )


def test_capture_range_rejects_trial_count_before_grid_allocation(monkeypatch):
    calls = []

    def forbidden(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("the trial grid must not be allocated")

    monkeypatch.setattr(intensityreg, "_grid", forbidden)
    with pytest.raises(ValueError, match="361 trials .* exceed the safe limit 360"):
        intensityreg.register_capture_range(
            _image(), method="phase", offsets_px=(1,), n_directions=361
        )
    assert calls == []


def test_capture_range_keeps_a_supported_129_call():
    result = intensityreg.register_capture_range(
        _image(), method="phase", offsets_px=(1,), n_directions=4, margin=2
    )
    assert result["n_directions"] == 4
    assert result["rows"][0]["n_trials"] == 4


@pytest.mark.parametrize(
    "call, parameter",
    [
        (lambda image: intensityreg.register_ecc(image, image, n_iter=10_001), "n_iter"),
        (lambda image: intensityreg.register_mi(image, image, max_iter=10_001), "max_iter"),
        (lambda image: intensityreg.register_ffd(image, image, max_iter=10_001), "max_iter"),
    ],
)
def test_registration_iteration_siblings_are_bounded(call, parameter):
    with pytest.raises(ValueError, match=rf"{parameter}=10001 exceeds the safe limit 10000"):
        call(_image())


def test_ransac_iteration_sibling_is_bounded():
    pts = np.column_stack([np.arange(8, dtype=float), np.arange(8, dtype=float) ** 2])
    matches = {
        "kind": "feature_matches",
        "pts1": pts,
        "pts2": pts.copy(),
        "idx": np.column_stack([np.arange(8), np.arange(8)]),
        "distance": np.zeros(8),
        "ratio_value": np.zeros(8),
        "metric": "l2",
        "n1": 8,
        "n2": 8,
        "image_shape1": (32, 32),
        "image_shape2": (32, 32),
    }
    with pytest.raises(ValueError, match="max_iters=10001 exceeds the safe limit 10000"):
        featmatch.ransac_homography(matches, max_iters=10_001)


@pytest.mark.parametrize(
    "factory",
    [
        shapematch.create_shape_model,
        shapematch.create_generic_shape_model,
        shapematch.create_aniso_shape_model,
        shapematch.create_scaled_shape_model,
    ],
)
def test_shape_model_factories_name_unknown_metric(factory):
    with pytest.raises(ValueError, match="metric must be one of .* got 'misspelled'"):
        factory(_image(), metric="misspelled")


@pytest.mark.parametrize(
    "metric",
    ["use_polarity", "ignore_global_polarity", "ignore_local_polarity"],
)
def test_shape_model_keeps_all_129_halcon_metrics(metric):
    model = shapematch.create_shape_model(_image(), metric=metric)
    assert model["metric"] == metric


def test_shape_model_scoring_rejects_a_mutated_unknown_metric():
    template = _image((16, 16))
    model = shapematch.create_shape_model(template)
    model["metric"] = "misspelled"
    image = np.pad(template, 2)
    with pytest.raises(ValueError, match="shape model scoring: metric must be one of"):
        shapematch.find_shape_model(model, image, min_score=0.0, num_levels=0, step=1)
