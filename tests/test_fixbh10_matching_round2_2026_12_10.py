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


def _dense_feature_matches(a, b, ratio, mutual):
    """1.2.9 の全距離行列による答え / Dense 1.2.9 matching answer."""
    d = (a ** 2).sum(1)[:, None] + (b ** 2).sum(1)[None, :] - 2.0 * a @ b.T
    d = np.maximum(d, 0.0)
    nn = np.argsort(d, axis=1)[:, :2]
    best = nn[:, 0]
    back = np.argmin(d, axis=0)
    matches = []
    for i in range(a.shape[0]):
        second = d[i, nn[i, 1]] if b.shape[0] > 1 else np.inf
        passes = d[i, best[i]] < float(ratio) ** 2 * second if np.isfinite(second) else True
        if passes and (not mutual or back[best[i]] == i):
            matches.append((i, best[i]))
    return np.asarray(matches, dtype=int).reshape(-1, 2)


def _dense_featmatch_answer(a, b, kind, ratio, mutual):
    """FIXBH10 前の全距離行列による答え / Dense pre-FIXBH10 matching answer."""
    d = featmatch._distances(a, b, kind)
    if b.shape[0] >= 2:
        nn = np.argpartition(d, 1, axis=1)[:, :2]
        rows = np.arange(a.shape[0])
        d0, d1 = d[rows, nn[:, 0]], d[rows, nn[:, 1]]
        swap = d1 < d0
        best = np.where(swap, nn[:, 1], nn[:, 0])
        best_distance, second_distance = np.minimum(d0, d1), np.maximum(d0, d1)
    else:
        best = np.zeros(a.shape[0], dtype=int)
        best_distance = d[:, 0]
        second_distance = np.full(a.shape[0], np.inf)
    tie = best_distance == d.min(axis=1)
    best = np.where(tie, np.argmin(d, axis=1), best)
    factor = float(ratio) if kind == "binary" else float(ratio) ** 2
    passes = np.where(np.isfinite(second_distance),
                      best_distance < factor * second_distance, True)
    if mutual:
        passes &= np.argmin(d, axis=0)[best] == np.arange(a.shape[0])
    i = np.flatnonzero(passes)
    distance = best_distance[i] if kind == "binary" else np.sqrt(best_distance[i])
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio_value = np.where(
            np.isfinite(second_distance[i]) & (second_distance[i] > 0),
            (best_distance[i] / second_distance[i] if kind == "binary"
             else np.sqrt(best_distance[i] / second_distance[i])),
            0.0,
        )
    return np.column_stack([i, best[i]]).astype(int), distance, ratio_value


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


@pytest.mark.parametrize("module", [featmatch, features])
def test_feature_matchers_plan_supported_large_counts_without_a_dense_matrix(module):
    module._check_descriptor_counts(100_000, 100_000, "test")
    rows = module._distance_chunk_rows(5_000)
    assert 0 < rows < 5_000
    assert rows * 5_000 * np.dtype(np.float64).itemsize <= module._MAX_DISTANCE_CHUNK_BYTES
    with pytest.raises(ValueError, match="descriptor counts .* exceed the safe per-set limit"):
        module._check_descriptor_counts(module._MAX_DESCRIPTOR_COUNT + 1, 1, "test")


@pytest.mark.parametrize("shape", [(1, 1), (7, 1), (1, 9), (7, 11), (11, 7)])
@pytest.mark.parametrize("ratio, mutual", [(0.8, True), (0.95, False), (1.0, True)])
def test_chunked_float_matcher_equals_dense_129_for_row_and_column_counts(
    monkeypatch, shape, ratio, mutual
):
    rng = np.random.default_rng(7301 + 17 * shape[0] + shape[1])
    a = rng.normal(size=(shape[0], 5))
    b = rng.normal(size=(shape[1], 5))
    expected = _dense_feature_matches(a, b, ratio, mutual)
    chunk_bytes = max(8 * shape[1], 3 * 8 * shape[1])
    seen = []
    original = features._squared_distances

    def recorded(x, y):
        result = original(x, y)
        seen.append(result.nbytes)
        return result

    monkeypatch.setattr(features, "_MAX_DISTANCE_CHUNK_BYTES", chunk_bytes)
    monkeypatch.setattr(features, "_squared_distances", recorded)
    actual = features.match_descriptors(a, b, ratio=ratio, mutual=mutual)
    np.testing.assert_array_equal(actual, expected)
    assert max(seen) <= chunk_bytes
    if shape[0] > 3:
        assert len(seen) > 1


@pytest.mark.parametrize("shape", [(1, 1), (7, 1), (1, 9), (7, 11), (11, 7)])
@pytest.mark.parametrize("kind, two_value", [("float", False), ("float", True), ("binary", True)])
@pytest.mark.parametrize("ratio, mutual", [(0.8, True), (1.0, False), (1.0, True)])
def test_chunked_featmatch_equals_dense_answer_with_random_tables_and_ties(
    monkeypatch, shape, kind, two_value, ratio, mutual
):
    rng = np.random.default_rng(9107 + 13 * shape[0] + shape[1])
    dtype = np.float64 if kind == "float" else np.uint8
    if two_value:
        a = rng.integers(0, 2, size=(shape[0], 6)).astype(dtype)
        b = rng.integers(0, 2, size=(shape[1], 6)).astype(dtype)
    else:
        a = rng.normal(size=(shape[0], 6)).astype(dtype)
        b = rng.normal(size=(shape[1], 6)).astype(dtype)
    expected_idx, expected_distance, expected_ratio = _dense_featmatch_answer(
        a, b, kind, ratio, mutual
    )
    chunk_bytes = 3 * b.shape[0] * np.dtype(np.float64).itemsize
    seen = []
    original = featmatch._distances

    def recorded(x, y, descriptor_kind):
        result = original(x, y, descriptor_kind)
        seen.append(result.nbytes)
        return result

    monkeypatch.setattr(featmatch, "_MAX_DISTANCE_CHUNK_BYTES", chunk_bytes)
    monkeypatch.setattr(featmatch, "_distances", recorded)
    got = featmatch.features_match(
        _feature_table(a, kind), _feature_table(b, kind), ratio=ratio, mutual=mutual
    )
    np.testing.assert_array_equal(got["idx"], expected_idx)
    np.testing.assert_array_equal(got["distance"], expected_distance)
    np.testing.assert_array_equal(got["ratio_value"], expected_ratio)
    assert max(seen) <= chunk_bytes
    if shape[0] > 3:
        assert len(seen) > 1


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
