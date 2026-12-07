import numpy as np

import volregion


def test_rle_decode_keeps_a_voxel_covered_by_128_duplicate_runs():
    n_overlap = 128
    region = volregion.VolRLE(
        rows=np.zeros(n_overlap, dtype=np.int32),
        starts=np.zeros(n_overlap, dtype=np.int32),
        ends=np.ones(n_overlap, dtype=np.int32),
        shape=(1, 1, 1),
    )
    decoded = volregion.vol_rle_decode(region)
    assert decoded[0, 0, 0] == 1.0
    assert decoded.sum() == 1.0


def test_direct_queries_use_union_semantics_for_overlap_adjacent_and_nested_runs():
    region = volregion.VolRLE(
        rows=np.array([0, 0, 0, 0], dtype=np.int32),
        starts=np.array([4, 1, 0, 3], dtype=np.int32),
        ends=np.array([6, 5, 3, 4], dtype=np.int32),
        shape=(1, 1, 7),
    )
    dense = volregion.vol_rle_decode(region)
    assert np.array_equal(dense, np.array([[[1, 1, 1, 1, 1, 1, 0]]], dtype=np.float64))
    assert volregion.vol_rle_volume(region) == int(dense.sum()) == 6
    assert volregion.vol_rle_bbox(region) == (0, 0, 0, 1, 1, 6)
    assert volregion.vol_rle_centroid(region) == (0.0, 0.0, 2.5)
