import numpy as np
import pytest

import caltab
from test_caltab import _pose


@pytest.mark.parametrize("rows,cols,angles", [(3, 9, (0.15, 0.52, 0.77)),
                                            (4, 8, (-0.29, -0.5, -0.76))])
def test_tilted_dot_grid_keeps_all_marks_and_their_indices(rows, cols, angles):
    K = {"fx": 580., "fy": 610., "cx": 178., "cy": 160.}
    T = _pose(*angles, t=(0, 0, 420))
    plate = caltab.create_caltab(rows, cols, 17)
    sim = caltab.sim_caltab(plate, K, T, 360, mark_radius=4)
    fit = caltab.find_marks_and_pose(sim["image"], K, plate)
    print("pairs, RMS", len(fit["marks"]), fit["reproj_rms"])
    np.testing.assert_array_equal(fit["ideal_index"], np.arange(rows * cols))
    np.testing.assert_allclose(fit["marks"], sim["marks"], atol=0.22, rtol=0)
    assert fit["reproj_rms"] < 0.22
    np.testing.assert_allclose(fit["pose"][:3, 3], T[:3, 3], atol=1.0, rtol=0)
