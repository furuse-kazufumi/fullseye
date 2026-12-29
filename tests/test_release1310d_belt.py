import numpy as np
import pytest

import lightsection as L


@pytest.mark.parametrize("blank,step", [(0, (0., 3.2, 0.)), (2, (0.2, -2.4, 0.))])
@pytest.mark.parametrize("method", ["gauss", "centroid", "steger"])
def test_dark_frame_keeps_belt_index_and_height_map_row(blank, step, method):
    rig = L.light_section_rig(35., 190., 450., (120, 146))
    x = np.linspace(-18, 19, 150)
    images = [L.light_section_render(rig, np.column_stack([x, np.full(len(x), k + 3.25)]))
              for k in range(4)]
    full = L.light_section_height_map(images, rig, method=method)
    excluded = np.zeros(len(images), bool)
    excluded[blank] = True
    images[blank] = np.zeros_like(images[blank])
    points = L.light_section_scan(images, rig, step_mm=step, method=method)
    heights = L.light_section_height_map(images, rig, method=method)
    print("point count, missing row", len(points), np.isnan(heights[blank]).all())
    np.testing.assert_array_equal(heights[~excluded], full[~excluded])
    assert np.isnan(heights[blank]).all()
    assert len(points) == np.isfinite(heights).sum()
    kept = np.flatnonzero(~excluded)
    assert len(kept) > 0
    for k in kept:
        frame_points = points[np.abs(points[:, 1] + k * step[1]) < 1e-8]
        assert len(frame_points) == np.isfinite(heights[k]).sum() > 12
        np.testing.assert_array_equal(frame_points[:, 2], full[k, np.isfinite(full[k])])
        np.testing.assert_allclose(frame_points[5:-5, 2], k + 3.25, atol=0.03, rtol=0)
    bad = np.full_like(images[0], np.nan)
    with pytest.raises(ValueError, match="non-finite"):
        L.light_section_scan([bad, *images], rig, method=method)
    with pytest.raises(ValueError, match="no frame had a valid line centre"):
        L.light_section_scan([images[blank]], rig, method=method)
