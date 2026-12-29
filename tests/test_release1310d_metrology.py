import numpy as np
import pytest
from scipy.special import erf

import illusion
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


def _line_on(image, row, width, sigma=1.0, threshold=0.1, n=61):
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_line_measure(model, row, 20.0, row, image.shape[1] - 20.0, n=n)
    return metrology.apply_metrology_model(
        model, image, measure_length=width, sigma=sigma, threshold=threshold)[0]


def _blurred_step(distance, blur=0.6):
    return 0.5 * (1.0 + erf(distance / (np.sqrt(2.0) * blur)))


def test_metrology_refuses_two_equal_edges_with_one_at_the_window_end():
    """線の両側のエッジを混ぜない。 / Do not mix the two sides of a line (Zollner figure, true tilt 0)."""
    image = illusion.illusion_zollner(lines=7, gap=56.0, hatch_deg=38.0)
    image = np.asarray(image, float)
    image = image.mean(axis=2) if image.ndim == 3 else image
    counts = []
    for i in range(1, 8):
        fit = _line_on(image, 56.0 * i - 1.5, 4.0)
        counts.append(len(fit["edge_points"]))
        assert abs(fit["params"]["angle_deg"]) < 1e-3
        assert fit["rms"] < 0.02
    assert set(counts) == {13, 19}


@pytest.mark.parametrize("neighbour", [-2.0, 2.0])
@pytest.mark.parametrize("flip", [False, True])
def test_metrology_stronger_edge_outside_does_not_hide_edge_inside(neighbour, flip):
    """窓のすぐ外の強いエッジ。 / A stronger edge just outside a narrow window (chamfered pin)."""
    r = np.indices((90, 130))[0].astype(float)
    image = _blurred_step(r - 40.0) + neighbour * _blurred_step(r - 43.5)
    fit = _line_on(image[::-1] if flip else image, 49.0 if flip else 40.0, 2.0)
    assert len(fit["edge_points"]) == 61
    np.testing.assert_allclose(fit["edge_points"][:, 0], 49.0 if flip else 40.0, rtol=0, atol=0.15)


@pytest.mark.parametrize("contrast", [-1.0, 0.9])
def test_metrology_keeps_inner_edge_beside_similar_edge_near_window_end(contrast):
    """隣の同じくらいの強さのエッジへ飛ばない。 / Points stay on the inner edge beside a similar one."""
    r = np.indices((90, 130))[0].astype(float)
    image = (_blurred_step(r - 40.0) + contrast * _blurred_step(r - 36.0)
             + np.random.default_rng(5).normal(0, 0.02, r.shape))
    fit = _line_on(image, 41.0, 6.0)
    assert np.sum(np.abs(fit["edge_points"][:, 0] - 40.0) < 0.5) >= 0.75 * 61


@pytest.mark.parametrize("offset", [5.25, 5.5, 5.75])
def test_metrology_finds_noisy_edge_at_the_window_end(offset):
    r = np.indices((90, 130))[0].astype(float)
    image = _blurred_step(r - 40.0) + np.random.default_rng(7).normal(0, 0.02, r.shape)
    fit = _line_on(image, 40.0 - offset, 6.0)
    assert len(fit["edge_points"]) >= 0.9 * 61
    assert abs(np.median(fit["edge_points"][:, 0]) - 40.0) < 0.06


def test_metrology_long_ramp_does_not_add_up_to_a_step():
    """窓内で 12 しか変わらない斜面は 20 の段差ではない。 / 12 grey levels across the window is no step of 20."""
    r = np.indices((90, 130))[0].astype(float)
    image = 2.0 * r + np.random.default_rng(3).normal(0, 1.0, r.shape)
    fit = _line_on(image, 45.0, 3.0, sigma=2.0, threshold=20.0)
    assert len(fit["edge_points"]) == 0


def test_metrology_reads_the_edge_when_the_window_is_inside_the_sensor():
    """平滑化だけが画像の外へ出る。 / Only the smoothing support leaves the sensor."""
    r = np.indices((80, 130))[0].astype(float)
    image = 130.0 * _blurred_step(r - 1.5, 0.5)
    fit = _line_on(image, 3.0, 3.0, sigma=2.0, threshold=20.0)
    assert len(fit["edge_points"]) == 61
    np.testing.assert_allclose(fit["edge_points"][:, 0], 1.5, rtol=0, atol=0.1)
