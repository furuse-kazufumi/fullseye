# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""Regression gates for featmatch image-scale handling."""

import hashlib

import numpy as np
import pytest

import featmatch as fm


def _fingerprint(table):
    return hashlib.sha256(table["xy"].tobytes() + table["descriptors"].tobytes()).hexdigest()


@pytest.mark.parametrize(
    ("dtype", "expected"),
    [
        (np.uint8, (110, 129)),
        (np.uint16, ValueError),
        (np.int64, ValueError),
        (np.float64, (195, 225)),
    ],
)
def test_review_dtype_matrix_never_silently_returns_empty(dtype, expected):
    """Keep valid scales, reject ambiguous ones / 正しい尺度を保ち、曖昧な整数を断る。"""
    scene = fm.synthetic_scene((128, 128), seed=3)
    image = (scene * 255).astype(dtype)
    detectors = (fm.features_sift, fm.features_orb)
    if expected is ValueError:
        for detector in detectors:
            with pytest.raises(ValueError, match=r"astype\(np\.uint8\).*/ 65535\.0"):
                detector(image)
        return
    assert tuple(len(detector(image)["xy"]) for detector in detectors) == expected


def test_uint8_matches_an_explicit_255_float_scale_for_sift_and_orb():
    """The documented uint8 conversion stays exact / uint8 の既存変換を厳密に保つ。"""
    scene = fm.synthetic_scene((256, 256), seed=3)
    integer = (scene * 255).astype(np.uint8)
    equivalent = integer.astype(np.float64) / 255.0
    for detector in (fm.features_sift, fm.features_orb):
        integer_table = detector(integer)
        equivalent_table = detector(equivalent)
        assert np.array_equal(integer_table["xy"], equivalent_table["xy"])
        assert np.array_equal(integer_table["descriptors"], equivalent_table["descriptors"])


@pytest.mark.parametrize(
    ("dtype", "rejected"),
    [(np.uint8, False), (np.float64, False), (np.uint16, True), (np.int64, True)],
)
def test_accuracy_table_uses_the_same_integer_scale_contract(dtype, rejected):
    """Accuracy entry shares the dtype gate / 精度表の入口も同じ dtype 契約を使う。"""
    scene = fm.synthetic_scene((64, 64), seed=3)
    image = (scene * 255).astype(dtype)
    if rejected:
        with pytest.raises(ValueError, match="ambiguous integer dtype"):
            fm.features_accuracy_table(image, detector="orb", conditions=["identity"])
        return
    table = fm.features_accuracy_table(
        image,
        detector="orb",
        conditions=["identity"],
        detector_kwargs={"n_features": 30},
    )
    assert table["kind"] == "feature_accuracy" and table["n_conditions"] == 1


def test_float_featmatch_output_remains_bit_stable():
    scene = fm.synthetic_scene((256, 256), seed=3)
    assert len(fm.features_sift(scene)["xy"]) == 139
    assert _fingerprint(fm.features_sift(scene)) == (
        "18ae80865520df3af75752ce930c20ce7b20ecc607812214785c495be46012ad"
    )


def test_bool_featmatch_image_is_explicitly_zero_one():
    image = np.zeros((32, 32), dtype=bool)
    image[8:24, 8:24] = True
    converted = fm._image(image, "image", "test")
    assert converted.dtype == np.float64
    assert set(np.unique(converted)) == {0.0, 1.0}
