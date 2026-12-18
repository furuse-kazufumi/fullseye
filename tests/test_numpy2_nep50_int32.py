# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""NumPy 2 / NEP 50 で int32 の index 演算を折り返さない退行試験。"""
from types import SimpleNamespace

import numpy as np

import blob2d
from fullseye import abi_bridge
import geocam
import normals_orient
import volregion


def test_region_run_flat_endpoints_widen_before_python_width_arithmetic():
    runs = np.array([[50_000, 7, 11]], dtype=np.int32)

    starts, ends = abi_bridge._run_flat_endpoints(runs, 50_000)

    assert starts.dtype == np.int64
    assert ends.dtype == np.int64
    assert starts.tolist() == [2_500_000_007]
    assert ends.tolist() == [2_500_000_011]


def test_blob_split_does_not_wrap_an_int32_max_seed_when_adding_a_component():
    labels = np.array([[1, 0, 2]], dtype=np.int32)
    seeds = np.array([[np.iinfo(np.int32).max, 0, 0]], dtype=np.int32)
    distance = np.zeros(labels.shape, dtype=np.float64)

    actual = blob2d.blob_split(labels, seeds, distance)

    assert actual.dtype == np.int32
    assert actual.tolist() == [[1, 0, 2]]


def test_csr_traversal_endpoints_and_indices_are_widened_to_int64():
    matrix = SimpleNamespace(
        indptr=np.array([0, 2, 3], dtype=np.int32),
        indices=np.array([1, 2, 0], dtype=np.int32),
    )

    indptr, indices = normals_orient._csr_traversal_indices(matrix)

    assert indptr.dtype == np.int64
    assert indices.dtype == np.int64
    assert indptr.tolist() == [0, 2, 3]
    assert indices.tolist() == [1, 2, 0]


def test_volume_run_indices_widen_before_row_stride_arithmetic():
    rows = np.array([50_000], dtype=np.int32)
    starts = np.array([7], dtype=np.int32)
    ends = np.array([11], dtype=np.int32)

    flat_starts, flat_ends = volregion._global_run_endpoints(
        rows, starts, ends, 50_000)

    assert flat_starts.dtype == np.int64
    assert flat_ends.dtype == np.int64
    assert flat_starts.tolist() == [2_500_000_007]
    assert flat_ends.tolist() == [2_500_000_011]


def test_skyline_huge_python_jump_is_bounded_before_offset_storage():
    image = np.zeros((5, 2), dtype=np.float64)
    image[:2] = 1.0

    path = geocam.skyline_extract(
        image, smooth=0, max_jump=np.iinfo(np.int32).max + 1)

    assert path.tolist() == [1.0, 1.0]
