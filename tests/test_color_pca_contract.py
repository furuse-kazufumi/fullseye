"""Contracts for the public ``convert_map_type`` facade implementation."""
from __future__ import annotations

import numpy as np

import color_pca as C


def test_integer_byte_conversion_saturates_instead_of_wrapping():
    assert np.array_equal(
        C.convert_map_type(np.array([-1, 0, 255, 256, 300], dtype=np.int16), "byte"),
        [0, 0, 255, 255, 255],
    )
    assert np.array_equal(
        C.convert_map_type(np.array([1000, 65535], dtype=np.uint16), "byte"),
        [255, 255],
    )
    assert np.array_equal(
        C.convert_map_type(np.array([-129, 511], dtype=np.int64), "byte"),
        [0, 255],
    )
    assert np.array_equal(
        C.convert_map_type(np.array([0, 2**64 - 1], dtype=np.uint64), "byte"),
        [0, 255],
    )


def test_byte_conversion_preserves_the_existing_dtype_contracts():
    assert np.array_equal(C.convert_map_type(np.array([0, 255], dtype=np.uint8), "byte"), [0, 255])
    assert np.array_equal(C.convert_map_type(np.array([0, 127, 255], dtype=np.int32), "byte"), [0, 127, 255])
    assert np.array_equal(C.convert_map_type(np.array([0.0, 0.5, 1.0]), "byte"), [0, 127, 255])
    assert np.array_equal(C.convert_map_type(np.array([False, True]), "byte"), [0, 1])
    assert np.array_equal(C.convert_map_type(np.array([-1.0, 2.0]), "byte"), [0, 255])
    values = np.array([0.25, 1.5])
    assert np.array_equal(C.convert_map_type(values, "float"), values.astype(np.float64))
    assert np.array_equal(C.convert_map_type(values, "int"), values.astype(np.int32))
