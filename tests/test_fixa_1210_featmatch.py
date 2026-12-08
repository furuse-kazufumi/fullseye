# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""Regression gates for featmatch image-scale handling."""

import hashlib

import numpy as np

import featmatch as fm


def _fingerprint(table):
    return hashlib.sha256(table["xy"].tobytes() + table["descriptors"].tobytes()).hexdigest()


def test_integer_images_use_the_declared_float_scale_for_sift_and_orb():
    scene = fm.synthetic_scene((256, 256), seed=3)
    for detector in (fm.features_sift, fm.features_orb):
        float_table = detector(scene)
        for dtype, maximum in ((np.uint8, 255), (np.uint16, 65535)):
            integer = (scene * maximum).astype(dtype)
            equivalent = integer.astype(np.float64) / maximum
            integer_table = detector(integer)
            equivalent_table = detector(equivalent)
            assert len(integer_table["xy"]) == len(equivalent_table["xy"])
            assert np.array_equal(integer_table["xy"], equivalent_table["xy"])
            assert np.array_equal(integer_table["descriptors"], equivalent_table["descriptors"])
        assert len(float_table["xy"]) > 0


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
