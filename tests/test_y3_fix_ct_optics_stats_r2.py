import numpy as np
import pytest
from scipy import stats

import anomeval
import dsp
import events
import lighttransport
import measuring1d
import photometric
import pod
import signal1d
import spc
import tomography
import videops
import volgray
import volops


def test_vol_local_std_rejects_nonfinite_volume_before_calculation():
    volume = np.ones((3, 3, 3), dtype=np.float64)
    volume[1, 1, 1] = np.nan

    with pytest.raises(ValueError, match="non-finite"):
        volops.vol_local_std(volume, size=3)


@pytest.mark.parametrize("label", [1.5, np.nan, np.inf])
def test_vol_region_props_rejects_non_integer_or_nonfinite_labels(label):
    labels = np.zeros((2, 2, 2), dtype=np.float64)
    labels[0, 0, 0] = label

    with pytest.raises(ValueError):
        volops.vol_region_props(labels, surface="faces")


@pytest.mark.parametrize("marker", [1.5, np.nan])
def test_vol_watershed_rejects_invalid_markers(marker):
    landscape = np.zeros((2, 2, 2), dtype=np.float64)
    markers = np.zeros_like(landscape)
    markers[0, 0, 0] = marker

    with pytest.raises(ValueError):
        volops.vol_watershed(landscape, markers)


def test_beam_hardening_polynomial_rejects_negative_sinogram():
    sinogram = np.full((2, 4), -1.0, dtype=np.float64)

    with pytest.raises(ValueError, match="negative"):
        tomography.beam_hardening_correct(sinogram, poly_coeffs=[1.0])


def test_vol_local_maxima_rejects_fractional_min_distance():
    volume = np.zeros((5, 5, 5), dtype=np.float64)
    volume[2, 2, 2] = 1.0

    with pytest.raises(ValueError, match="integer"):
        volops.vol_local_maxima(volume, min_distance=1.5)


def test_vol_equalize_rejects_fractional_nbins():
    volume = np.arange(8, dtype=np.float64).reshape(2, 2, 2)

    with pytest.raises(ValueError, match="integer"):
        volgray.vol_equalize(volume, nbins=2.5)


def test_multipath_phase_rejects_zero_resultant_phasors():
    with pytest.raises(ValueError, match="phase is undefined"):
        lighttransport.fringe_multipath_phase_error(1.0, 0.7, 1.0, 0.7 + np.pi)

    half_wavelength = lighttransport.C_LIGHT / (2.0 * 20e6)
    with pytest.raises(ValueError, match="phase is undefined"):
        lighttransport.tof_multipath_phase(
            np.array([1.0, 1.0]),
            np.array([4.0, 4.0 + half_wavelength]),
            20e6,
        )


def test_photometric_stereo_rejects_rank_deficient_lights():
    lights = np.array(
        [[1.0, 0.0, 1.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0]],
        dtype=float,
    )
    unit_lights = lights / np.linalg.norm(lights, axis=1, keepdims=True)
    images = np.array([[[float(np.array([0.0, 0.0, 1.0]) @ unit_lights[k])]]
                       for k in range(len(lights))])

    with pytest.raises(ValueError, match="rank deficient"):
        photometric.photometric_stereo(images, lights, lit_only=True)


def test_photometric_stereo_rejects_nonfinite_images():
    lights = np.array(
        [[1.0, 0.0, 1.0], [-1.0, 0.0, 1.0], [0.0, 1.0, 1.0]],
        dtype=float,
    )
    images = np.ones((3, 2, 2), dtype=float)
    images[0, 0, 0] = np.nan

    with pytest.raises(ValueError, match="finite"):
        photometric.photometric_stereo(images, lights, lit_only=True)


@pytest.mark.parametrize("k, n", [(0, 20), (20, 20)])
def test_jeffreys_interval_uses_beta_endpoints(k, n):
    got = pod.proportion_interval(
        k, n, confidence=0.95, sides="two", method="jeffreys"
    )
    expected = (
        float(stats.beta.ppf(0.025, k + 0.5, n - k + 0.5)),
        float(stats.beta.ppf(0.975, k + 0.5, n - k + 0.5)),
    )
    assert got["lower"] == pytest.approx(expected[0])
    assert got["upper"] == pytest.approx(expected[1])


def test_anomaly_region_overlap_rejects_all_defect_masks():
    mask = np.ones((1, 2, 2), dtype=bool)
    predicted = np.zeros_like(mask)

    with pytest.raises(ValueError, match="good pixel"):
        anomeval.anomaly_region_overlap(predicted, mask)


@pytest.mark.parametrize("estimate", [np.nan, np.inf, -np.inf])
def test_gum_expanded_rejects_nonfinite_estimate(estimate):
    table = {"u": [1.0], "sensitivity": [1.0], "dof": [4.0]}

    with pytest.raises(ValueError, match="estimate"):
        spc.gum_expanded(table, estimate=estimate)


def test_gum_optional_columns_must_match_component_count():
    base = {"u": np.array([1.0, 2.0]), "sensitivity": np.array([1.0, 1.0])}

    with pytest.raises(ValueError, match="optional column"):
        spc.gum_expanded({**base, "dof": np.array([4.0])})
    with pytest.raises(ValueError, match="optional column"):
        spc.gum_monte_carlo({**base, "distribution": np.array(["normal"])},
                            n=1000, distribution="distribution")
    with pytest.raises(ValueError, match="optional column"):
        spc.gum_monte_carlo({**base, "value": np.array([10.0])},
                            n=1000, value="value")
    with pytest.raises(ValueError, match="optional column"):
        spc.gum_monte_carlo({**base, "power": np.array([1.0])},
                            n=1000, power="power")


def test_sampling_rates_and_spacing_must_be_positive_finite():
    with pytest.raises(ValueError, match="rate"):
        dsp.spectrum([0.0, 1.0, 0.0, -1.0], -10.0)
    with pytest.raises(ValueError, match="rate"):
        dsp.spectrogram([0.0, 1.0, 0.0, -1.0], -10.0, win=2)
    with pytest.raises(ValueError, match="rate"):
        dsp.signal_features([0.0, 1.0, 0.0, -1.0], -10.0)
    with pytest.raises(ValueError, match="sample_spacing"):
        signal1d.fft_spectrum([0.0, 1.0, 0.0, -1.0], -0.5)
    with pytest.raises(ValueError, match="new_rate"):
        dsp.resample([0.0, 1.0], 10.0, -1.0)


def test_videops_rejects_integer_and_complex_video_dtypes():
    uint8_video = np.array([[[0, 255]], [[0, 255]]], dtype=np.uint8)
    complex_video = np.array([[[1.0 + 2.0j]], [[1.0 + 2.0j]]])

    with pytest.raises(ValueError, match="floating-point"):
        videops.temporal_mean(uint8_video)
    with pytest.raises(ValueError, match="complex"):
        videops.temporal_mean(complex_video)


def test_measuring1d_rejects_complex_images_before_profile_cast():
    measure = measuring1d.gen_measure_rectangle2(
        row=20, col=15, phi=0.0, length1=10.0, length2=3, shape=(41, 41)
    )
    edge = np.clip(np.arange(41, dtype=np.float64) + 0.5 - 10.37, 0.0, 1.0)
    real = np.tile(edge[None, :], (41, 1))
    complex_image = real.astype(np.complex128) + 1.0j * np.tile(
        np.linspace(0.0, 100.0, 41)[None, :], (41, 1)
    )

    with pytest.raises(ValueError, match="complex"):
        measuring1d.measure_pos(complex_image, measure, sigma=0.0, threshold=0.1)


def test_events_stack_rejects_integer_dtype_before_clipping():
    float_frames = np.array([[[100.0 / 255.0]], [[128.0 / 255.0]]], dtype=np.float64)
    uint8_frames = np.array([[[100]], [[128]]], dtype=np.uint8)

    assert events.time_surface(float_frames, tau=2.0, thr=0.1).tolist() == [[1.0]]
    with pytest.raises(ValueError, match="floating-point"):
        events.time_surface(uint8_frames, tau=2.0, thr=0.1)
    with pytest.raises(ValueError, match="floating-point"):
        events.contrast_maximization(uint8_frames, max_v=1, thr=0.1)
