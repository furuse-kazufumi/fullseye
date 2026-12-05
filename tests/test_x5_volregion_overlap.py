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
