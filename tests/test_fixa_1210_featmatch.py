# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""featmatch の画像尺度を 1.2.9 と照合する回帰試験 / 1.2.9 image-scale regression gates."""

import hashlib

import numpy as np
import pytest

import featmatch as fm


def _xy_fingerprint(table):
    """座標の完全一致を短い固定値で照合する / Fingerprint exact feature coordinates."""
    return hashlib.sha256(table["xy"].tobytes()).hexdigest()


def _table_fingerprint(table):
    """特徴表をビット単位で照合する / Fingerprint a complete feature table."""
    return hashlib.sha256(table["xy"].tobytes() + table["descriptors"].tobytes()).hexdigest()


@pytest.mark.parametrize(
    ("detector", "expected_count", "expected_xy_fingerprints"),
    [
        (
            fm.features_sift,
            206,
            (
                "4f6cbada4e14e142430a861a3f1f209a6a3b4626953e3c8634b2dfc4c816a89e",
                "39fb80768d5157c6bc1ed5a9e26c4825db01d19796a1886a7918489351417e12",
            ),
        ),
        (
            fm.features_orb,
            243,
            ("ee3a1d287e8e0a8a9e49659cd0d691d64e1ee7e1356000ad324ca3f399e96c6c",),
        ),
    ],
    ids=("sift", "orb"),
)
def test_same_0255_values_match_129_for_all_integer_and_float_dtypes(
    detector, expected_count, expected_xy_fingerprints
):
    """同じ 0..255 値は型によらず 1.2.9 と一致する / Match 1.2.9 across dtypes."""
    scene = fm.synthetic_scene((128, 128), seed=3)
    uint8_image = (scene * 255).astype(np.uint8)
    tables = [
        detector(uint8_image.astype(dtype))
        for dtype in (np.uint8, np.uint16, np.int64, np.float64)
    ]

    reference_xy = tables[0]["xy"]
    for table in tables:
        assert len(table["xy"]) == expected_count
        assert _xy_fingerprint(table) in expected_xy_fingerprints
        assert np.array_equal(table["xy"], reference_xy)


def test_float_featmatch_output_remains_bit_stable():
    """SPD1 後の float 結果を保つ / Preserve the post-SPD1 float result bit for bit."""
    scene = fm.synthetic_scene((256, 256), seed=3)
    assert len(fm.features_sift(scene)["xy"]) == 139
    assert _table_fingerprint(fm.features_sift(scene)) in {
        "18ae80865520df3af75752ce930c20ce7b20ecc607812214785c495be46012ad",
        "03ce7f149959857f0880142699c51249f00481bc23104a3494f9c669a8d70f60",
    }


def test_bool_image_handling_matches_129():
    """bool は 1.2.9 と同じ 0/1 float にする / Keep the 1.2.9 bool conversion."""
    image = np.zeros((32, 32), dtype=bool)
    image[8:24, 8:24] = True
    converted = fm._image(image, "image", "test")
    assert converted.dtype == np.float64
    assert np.array_equal(converted, image.astype(np.float64))


@pytest.mark.parametrize(
    ("image", "message"),
    [
        pytest.param(
            np.zeros((32, 32)),
            "test: image is constant — a flat image has no features",
            id="constant",
        ),
        pytest.param(
            np.empty((0, 0)),
            "test: image must be at least 16 px on each side, got (0, 0)",
            id="empty",
        ),
    ],
)
def test_constant_and_empty_image_errors_match_129(image, message):
    """定数・空画像の失敗も 1.2.9 と合わせる / Keep 1.2.9 constant and empty failures."""
    with pytest.raises(ValueError) as caught:
        fm._image(image, "image", "test")
    assert str(caught.value) == message
