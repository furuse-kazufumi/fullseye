"""Real-frame resemblance gates; absent local datasets are an explicit skip."""

import numpy as np
import pytest

from examples.tof_camera_physical import render_scene
from examples import tof_realdata as real


def _require(value):
    if value is None:
        pytest.skip("local read-only iToF data or h5py is unavailable")
    return value


def test_amplitude_histogram_is_within_real_scene_spread_gate():
    got = _require(real.amplitude_spread_statistics(render_scene()["amplitude"]))
    assert got["real_real_w1"] > 0
    assert got["synthetic_real_w1"] <= got["threshold"]
    assert got["threshold"] == pytest.approx(1.5 * got["real_real_w1"])


def test_flat_region_noise_follows_inverse_amplitude_law():
    frames = [render_scene(80, 108, seed=seed) for seed in range(10)]
    got = _require(real.noise_exponents(frames))
    assert abs(got["real_exponent"] + 1) < .2
    assert abs(got["synthetic_exponent"] + 1) < .2


def test_flying_pixel_fraction_matches_real_edges_within_factor_two():
    scene = render_scene()
    got = _require(real.flying_pixel_fractions(scene["depth"], scene["depth_truth"]))
    ratio = got["synthetic_fraction"] / got["real_fraction"]
    assert .5 <= ratio <= 2.0


def test_real_and_synthetic_corner_bias_have_the_same_scale():
    observed = _require(real.wall_corner_bias_mm())
    full = render_scene(noisy=False, multipath=True)
    direct = render_scene(noisy=False, multipath=False)
    corner = full["mpi_ratio"] > .10
    synthetic = 1000 * float(np.median((full["depth"] - direct["depth"])[corner]))
    # A second bounce makes the path longer, so the synthetic corner reads too far (R087 item 11). The real number is
    # the junction strip against the wall: the step of the scene plus the bias, so its sign follows where the mesh
    # stands and says nothing about the bias (see test_wall_corner_bias_mm_is_the_step_plus_the_bias). Only the
    # scales are compared.
    assert synthetic > 0
    assert 10 <= abs(observed) <= 1000
    assert 5 <= abs(synthetic) <= 500


def _made_up_capture(junction_m, wall_m, bias_mm, f_led=20e6):
    """240 x 240: a mesh (rows 0-119), then the wall; the bias is added in rows 100-139, across the junction."""
    d = np.full((240, 240), wall_m)
    d[:120] = junction_m
    d[100:140] += bias_mm / 1000
    ph = np.repeat((d * 2 * f_led / real.C * 30000)[:, :, None], 13, 2)
    return {"phase": ph, "amplitude": ph, "f_led": np.full(13, f_led)}


@pytest.mark.parametrize("junction_m, bias_mm", [(1.7, 0.0), (1.7, 40.0), (1.9, -40.0), (2.1, 40.0)])
def test_wall_corner_bias_mm_is_the_step_plus_the_bias(monkeypatch, junction_m, bias_mm):
    # R087 item 11: the old test asserted opposite signs under the name "same sign"; this pins what the number is.
    monkeypatch.setattr(real, "read_wall_capture", lambda: _made_up_capture(junction_m, 2.0, bias_mm))
    assert real.wall_corner_bias_mm() == pytest.approx(1000 * (junction_m - 2.0) + bias_mm, abs=1e-6)


def test_rendered_four_phase_data_has_positive_corner_tail():
    got = _require(real.rendered_mpi_statistic())
    assert got["corner_sign"] > 0
    assert abs(got["median_error_mm"]) < 1000
