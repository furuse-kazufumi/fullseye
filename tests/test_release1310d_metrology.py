import numpy as np
import pytest

import metrology


@pytest.mark.parametrize("row,taught,contrast", [(38, 36, 81), (61, 64, -127)])
def test_metrology_full_signed_contrast_at_both_window_widths(row, taught, contrast):
    r = np.indices((88, 79))[0]
    image = 139 + contrast * (r > row)
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_line_measure(model, taught, 11, taught, 66, n=21)
    for width in (abs(row + 0.5 - taught) + 0.25, 7.5):
        fit = metrology.apply_metrology_model(
            model, image, measure_length=width, sigma=0, threshold=0.75 * abs(contrast))[0]
        assert len(fit["edge_points"]) == 21
        np.testing.assert_array_equal(fit["edge_points"][:, 0], row + 0.5)
        np.testing.assert_array_equal(fit["amplitudes"], -contrast)


@pytest.mark.parametrize("row,taught,polarity", [(33.5, 31, 1), (52.5, 55, -1)])
def test_metrology_search_limits_edge_position_not_derivative_support(row, taught, polarity):
    r, c = np.indices((82, 75))
    image = polarity * (r > row)
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_line_measure(model, taught, 13, taught, 62, n=17)
    fit = metrology.apply_metrology_model(model, image, measure_length=2.75)[0]
    outside = metrology.apply_metrology_model(model, image, measure_length=2.25)[0]
    print("inside and outside edge counts", len(fit["edge_points"]), len(outside["edge_points"]))
    assert len(fit["edge_points"]) == 17
    assert fit["params"]["row1"] == pytest.approx(row, abs=1e-12)
    assert fit["params"]["row2"] == pytest.approx(row, abs=1e-12)
    assert fit["rms"] < 1e-12
    assert np.all(polarity * fit["amplitudes"] < -0.8)
    assert len(outside["edge_points"]) == 0 and outside["params"] is None
