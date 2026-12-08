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
