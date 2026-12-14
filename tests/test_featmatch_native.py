# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0.
"""Optional native feature gates / optional ネイティブ特徴の一致・失敗条件の門。"""

import numpy as np
import pytest

import featmatch as fm


pytestmark = pytest.mark.skipif(fm._native is None, reason="fullseye-native wheel is optional")


def test_native_feature_shapes_and_signed_match_ground_truth():
    """A worked scene gives non-empty, typed features and exact zero self distances."""
    image = fm.synthetic_scene((96, 96), seed=17)
    sift = fm.features_sift_fast(image, max_features=80)
    orb = fm.features_orb_fast(image, n_features=80)
    assert len(sift["xy"]) > 0 and sift["descriptors"].shape[1] == 128
    assert len(orb["xy"]) > 0 and orb["descriptors"].shape[1:] == (32,)
    sm = fm.features_match_fast(sift, sift, ratio=0.8, mutual=True)
    om = fm.features_match_fast(orb, orb, ratio=0.8, mutual=True)
    assert len(sm["idx"]) > 0 and np.all(sm["distance"] == 0.0)
    assert len(om["idx"]) > 0 and np.all(om["distance"] == 0.0)


def test_native_sift_orb_match_python_stage_contract():
    """Native stages keep signed coordinates and exact descriptor bytes."""
    scene = fm.synthetic_scene((256, 256), seed=4)
    for detector in ("sift", "orb"):
        if detector == "sift":
            py = fm._features_sift_python(scene, max_features=2000)
            native = fm.features_sift_fast(scene, max_features=2000)
            assert np.array_equal(py["descriptors"], native["descriptors"])
            assert np.allclose(py["xy"], native["xy"], rtol=0.0, atol=2e-9)
            assert np.allclose(py["scale"], native["scale"], rtol=0.0, atol=2e-9)
            assert np.allclose(py["angle"], native["angle"], rtol=0.0, atol=2e-9)
            assert np.allclose(py["response"], native["response"], rtol=0.0, atol=2e-12)
        else:
            py = fm._features_orb_python(scene, n_features=2000)
            native = fm.features_orb_fast(scene, n_features=2000)
            for key in ("xy", "scale", "angle", "response"):
                assert np.allclose(py[key], native[key], rtol=0.0, atol=2e-9)
            assert np.array_equal(py["descriptors"], native["descriptors"])


def test_native_integer_dtypes_keep_the_129_sample_value_contract():
    """Explicit native paths retain the 1.2.9 0..255 contract across dtypes."""
    uint8_scene = np.rint(fm.synthetic_scene((160, 160), seed=23) * 255.0).astype(np.uint8)
    for dtype in (np.uint8, np.uint16, np.int64, np.float64):
        scene = uint8_scene.astype(dtype)
        py_sift = fm._features_sift_python(scene, max_features=160)
        native_sift = fm.features_sift_fast(scene, max_features=160)
        assert np.array_equal(py_sift["descriptors"], native_sift["descriptors"])
        assert np.allclose(py_sift["xy"], native_sift["xy"], rtol=0.0, atol=2e-9)
        py_orb = fm._features_orb_python(scene, n_features=160)
        native_orb = fm.features_orb_fast(scene, n_features=160)
        assert np.array_equal(py_orb["descriptors"], native_orb["descriptors"])
        assert np.allclose(py_orb["xy"], native_orb["xy"], rtol=0.0, atol=2e-9)


def test_native_match_keeps_the_python_descriptor_count_gate(monkeypatch):
    """The explicit Rust route must not bypass the 1.2.11 linear-allocation bound."""
    monkeypatch.setattr(fm, "_MAX_DESCRIPTOR_COUNT", 1)
    table = {
        "kind": "features",
        "xy": np.zeros((2, 2)),
        "descriptors": np.zeros((2, 1), dtype=np.float64),
        "descriptor_kind": "float",
        "image_shape": (32, 32),
    }
    with pytest.raises(ValueError, match="descriptor counts .* exceed the safe per-set limit"):
        fm.features_match_fast(table, table, mutual=False)


def test_native_feature_hash_is_thread_count_invariant(monkeypatch):
    """Rayon 1 and 4 produce identical serialized feature tables."""
    import hashlib
    scene = fm.synthetic_scene((256, 256), seed=4)

    def digest(table):
        h = hashlib.sha256()
        for key in ("xy", "scale", "angle", "response", "octave", "descriptors"):
            h.update(np.ascontiguousarray(table[key]).tobytes())
        return h.digest()

    for detector in ("sift", "orb"):
        monkeypatch.setenv("RAYON_NUM_THREADS", "1")
        one = fm.features_sift_fast(scene, max_features=2000) if detector == "sift" else fm.features_orb_fast(scene, n_features=2000)
        monkeypatch.setenv("RAYON_NUM_THREADS", "4")
        many = fm.features_sift_fast(scene, max_features=2000) if detector == "sift" else fm.features_orb_fast(scene, n_features=2000)
        assert digest(one) == digest(many)
def test_native_hamming_signed_bit_count_and_empty_shape():
    """A known bit flip is counted, while tied all-zero descriptors fail ratio."""
    a = np.zeros((2, 32), dtype=np.uint8)
    a[1] = 255
    b = a.copy()
    b[0, 0] = 0b10101100
    f1 = {"kind": "features", "xy": np.zeros((2, 2)), "descriptors": a,
          "descriptor_kind": "binary", "image_shape": (32, 32)}
    f2 = {"kind": "features", "xy": np.zeros((2, 2)), "descriptors": b,
          "descriptor_kind": "binary", "image_shape": (32, 32)}
    got = fm.features_match_fast(f1, f2, ratio=1.0, mutual=False)
    assert got["idx"].shape[1] == 2
    assert np.any(got["distance"] == 4.0)
    zero = dict(f1, descriptors=np.zeros((2, 32), dtype=np.uint8))
    tie = fm.features_match_fast(zero, zero, ratio=0.8, mutual=True)
    assert tie["idx"].shape == (0, 2)


def test_native_explicit_route_fails_closed_on_bad_image():
    with pytest.raises(ValueError, match="constant"):
        fm.features_sift_fast(np.zeros((32, 32), dtype=np.float64))


def test_native_orb_pattern_and_matcher_boundaries_fail_closed():
    """ORB coordinates and matcher descriptors reject the review reproducers."""
    import fullseye_native as native

    image = fm.synthetic_scene((128, 128), seed=3)
    bad_pattern = np.full((256, 4), 100.0, dtype=np.float64)
    with pytest.raises(ValueError, match="pattern coordinates"):
        native.features_orb_raw(image, bad_pattern, 80, 8, 1.2, 0.08, 0.04)
    nan_desc = {"kind": "features", "xy": np.zeros((1, 2)),
                "descriptors": np.array([[np.nan]], dtype=np.float64),
                "descriptor_kind": "float", "image_shape": (32, 32)}
    with pytest.raises(ValueError, match="finite"):
        fm.features_match_fast(nan_desc, nan_desc)


def test_native_float64_matcher_preserves_signed_ratio_case():
    """The native L2 path keeps float64 distinctions used by the public table."""
    f1 = {"kind": "features", "xy": np.zeros((1, 2)),
          "descriptors": np.array([[0.0]], dtype=np.float64),
          "descriptor_kind": "float", "image_shape": (32, 32)}
    f2 = {"kind": "features", "xy": np.zeros((2, 2)),
          "descriptors": np.array([[1.00000001], [1.0]], dtype=np.float64),
          "descriptor_kind": "float", "image_shape": (32, 32)}
    got = fm.features_match_fast(f1, f2, ratio=1.0, mutual=False)
    np.testing.assert_array_equal(got["idx"], np.array([[0, 1]]))
    np.testing.assert_array_equal(got["distance"], np.array([1.0]))


def test_native_version_contract_is_exposed_and_matches():
    """The extension exposes the release and native contract identifiers."""
    native = pytest.importorskip("fullseye_native")
    assert native.__version__ == "1.3.0"
    assert native.CONTRACT_VERSION == "1"


def test_native_feature_compute_releases_gil():
    """A Python worker makes progress while Rust owns copied feature buffers."""
    import threading

    native = pytest.importorskip("fullseye_native")
    image = fm.synthetic_scene((256, 256), seed=8)
    started = threading.Event()
    stop = threading.Event()
    counter = [0]

    def worker():
        started.set()
        while not stop.is_set():
            counter[0] += 1

    thread = threading.Thread(target=worker)
    thread.start()
    assert started.wait(2.0)
    try:
        native.features_sift_raw(image, None, 3, 1.6, 0.04, 10.0, 200, True)
    finally:
        stop.set()
        thread.join(timeout=2.0)
    assert counter[0] > 100
