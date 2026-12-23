# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import math

import numpy as np
import pytest

import lensimage as li
import raytrace as rt


def _immersed_lens(n_obj, n_img):
    return rt.lens_system([(math.inf, 10., n_obj, 0, 3.), (60., 4., (1.5168, 64.17)), (-200., None, n_img)],
                          stop=0, index_object=n_obj)


@pytest.mark.parametrize("n_obj,n_img", [
    pytest.param(1.33, 1.33, id="equal-water"),
    pytest.param(1.47, 1.47, id="equal-oil"),
    pytest.param(1.33, 1.5, id="unequal-immersion"),
    pytest.param(1., 1.33, id="immersed-image-only"),
    pytest.param(1., 1., id="air"),
    pytest.param(1.33, 1., id="immersed-object-only"),
])
@pytest.mark.parametrize("automatic", [False, True], ids=["explicit-fields", "automatic-fields"])
def test_distortion_uses_both_endpoint_indices(n_obj, n_img, automatic):
    # 厚肉レンズの合成屈折力。 / Thick-lens power from the two surface powers.
    nd = 1.5168
    phi1, phi2 = (nd - n_obj) / 60., (n_img - nd) / -200.
    scale = n_obj / (phi1 + phi2 - 4. * phi1 * phi2 / nd)
    system = _immersed_lens(n_obj, n_img)
    if automatic:
        result = li.distortion_map(system, image_size=(64, 64))
        corner = math.hypot(64, 64) * 5.5e-3 / 2.
        fields = np.linspace(0., math.degrees(math.atan(corner / scale)), 9)
    else:
        fields = [0., 0.1, 0.2]
        result = li.distortion_map(system, fields=fields, order=1)
    np.testing.assert_allclose(result["fields"], fields, rtol=1e-12)
    np.testing.assert_allclose(result["r_ideal_mm"], scale * np.tan(np.deg2rad(fields)), rtol=1e-12)
    assert max(abs(np.asarray(result["distortion_pct"]))) < 0.001


@pytest.mark.parametrize("index,mean", [(1.33, 0.4584), (1., 0.4108510551)])
def test_equal_endpoint_index_render(index, mean):
    # v4.py の正常なベース版の平均値。 / Reviewer v4.py's pre-regression render means.
    image = np.random.default_rng(1).random((24, 24))
    result = li.render_through_lens(image, _immersed_lens(index, index), pixel_pitch_um=20.)
    assert result.shape == image.shape
    assert result.mean() == pytest.approx(mean, abs=5e-5)


@pytest.fixture
def lg():
    pytest.importorskip("torch")
    import lens_gpu

    return lens_gpu


@pytest.mark.parametrize("obj", [200., 400., math.inf], ids=["pupil-behind", "pupil-ahead", "infinity"])
def test_tensor_bundle_ideal_lens_forward_launch(lg, obj):
    system = rt.lens_system([{"f": 50., "t": 60.}, (math.inf, None, 1., 0, 2.)],
                            stop=1, object_mm=obj, field=3.)
    bundle = lg.bundle_batch(lg.compile_lens(system, device="cpu"), rings=3, points=True)
    assert bundle["valid"].numel() == 37 and bundle["valid"].all()
    assert (bundle["dirs"][..., 0, 2] > 0.).all()
    # 薄レンズの像高と倍率。 / Thin-lens image height and transverse magnification.
    expected = 50. * math.tan(math.radians(3.)) if obj == math.inf else -3. * 50. / (obj - 50.)
    assert bundle["chief_y"].item() == pytest.approx(expected, abs=1e-12)
    assert lg.spot_stats_batch(bundle)["rms_radius"].item() == pytest.approx(0., abs=1e-12)


def test_tensor_bundle_real_lens_with_pupil_behind_object(lg):
    system = rt.lens_system([(60., 4., (1.5168, 64.17), 0, 14.), (-200., 100., 1.), (math.inf, None, 1., 0, 1.5)],
                            stop=2, object_mm=300., field=1.)
    stats = lg.spot_stats_batch(lg.bundle_batch(lg.compile_lens(system, device="cpu"), rings=3))
    # v4.py の独立な CPU 追跡。 / Independent CPU ray trace from reviewer v4.py.
    assert stats["n_rays"].item() == 37
    assert stats["n_vignetted"].item() == 0
    assert stats["rms_radius"].item() == pytest.approx(0.068055, abs=1e-6)


def _chromatic_lens(obj, final_t=None, image_mm=None):
    return rt.lens_system([(40., 6., (1.6727, 32.25), 0, 4.), (-55., final_t, 1.)],
                          object_mm=obj, field=2. if obj == math.inf else 4., image_mm=image_mm)


@pytest.mark.parametrize("entry", ["batch", "sweep"])
@pytest.mark.parametrize("obj,final_t,rms", [
    pytest.param(120., None, [0.10523, 0.02737, 0.01123], id="finite-auto"),
    pytest.param(120., 35., [0.58869, 0.64725, 0.67248], id="explicit-thickness"),
    pytest.param(math.inf, None, [0.09297, 0.03477, 0.01482], id="infinity"),
])
def test_tensor_chromatic_reference_plane(lg, entry, obj, final_t, rms):
    system = _chromatic_lens(obj, final_t)
    wavelengths = [rt.WL_F, rt.WL_D, rt.WL_C]
    if entry == "batch":
        lens = lg.compile_lens(system, wavelengths, device="cpu")
        result = lg.chromatic_batch(lens)
        # 縮約角による近軸追跡で像距離を求める。 / Trace a paraxial ray using reduced slopes to find the image distance.
        nd = 1.6727
        slope = 1. / obj - (nd - 1.) / 40.
        height = 1. + 6. * slope / nd
        slope -= height * (1. - nd) / -55.
        plane = -height / slope if final_t is None else final_t
        assert result["reference_image_mm"].item() == pytest.approx(plane, abs=1e-12)
        if obj == 120. and final_t is None:
            assert result["rms_polychromatic"].item() == pytest.approx(0.0631, abs=5e-5)
    else:
        result = lg.chromatic_sweep(system, wavelengths, device="cpu", chunk=2)
    # v5.py と v6.py の独立な CPU 追跡。 / Independent CPU ray traces from reviewer v5.py and v6.py.
    np.testing.assert_allclose(np.asarray(result["rms_spot"]).ravel(), rms, atol=5e-6, rtol=0)


def test_tensor_chromatic_explicit_image_overrides(lg):
    system = _chromatic_lens(120., final_t=35., image_mm=37.)
    lens = lg.compile_lens(system, [rt.WL_F, rt.WL_D, rt.WL_C], device="cpu")
    batch = lg.chromatic_batch(lens)
    assert batch["reference_image_mm"].item() == 37.
    override = lg.chromatic_batch(lens, image_mm=39.)
    assert override["reference_image_mm"].item() == 39.
    np.testing.assert_array_equal(np.asarray(batch["rms_spot"]).ravel(),
                                  lg.chromatic_sweep(system, [rt.WL_F, rt.WL_D, rt.WL_C],
                                                     device="cpu")["rms_spot"])
