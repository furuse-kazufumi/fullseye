# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Descriptions that did not match the function, and correct input that was refused, found by an outside review
of 1.3.3 (2026-12-25). No result that existed before changes here."""
from __future__ import annotations

import math

import numpy as np
import pytest

import api


def _doc(name):
    import ops
    op = [o for o in ops.REGISTRY if o.name == name][-1]
    return op.doc or op.fn.__doc__


# --- an image-space telecentric lens has a wavefront too --------------------------------------------------- #
INF = float("inf")


def _stop_before_ideal_lens(distance):
    """Stop *distance* in front of an ideal f = 50 lens; at 50 the exit pupil is at infinity."""
    import raytrace as RT
    return RT.lens_system([dict(R=INF, t=distance, n=1.0, ap=3.0), dict(f=50.0, t=None, ap=30.0)], stop=0)


def test_the_mtf_of_a_telecentric_ideal_lens_is_the_diffraction_limit():
    import lensimage
    nu = 50.0
    x = nu * 0.58756e-3 * 50.0 / 6.0                                   # frequency over cut-off, lambda * f-number
    want = 2.0 / math.pi * (math.acos(x) - x * math.sqrt(1.0 - x * x))
    got = lensimage.through_focus_mtf(_stop_before_ideal_lens(50.0), frequency_cpmm=[nu], defocus_mm=[0.0])
    assert float(got["tangential"][0, 0]) == pytest.approx(want, abs=1e-3)


def test_the_wavefront_at_the_telecentric_stop_is_the_limit_of_its_neighbours():
    """The stop is moved a little to both sides, where the exit pupil is finite but far away."""
    import raytrace as RT
    at = RT.opd_samples(_stop_before_ideal_lens(50.0), field=3.0, size=16)
    near = [RT.opd_samples(_stop_before_ideal_lens(50.0 + d), field=3.0, size=16) for d in (-1e-3, 1e-3)]
    ok = at[3]
    assert ok.sum() > 100 and all(np.array_equal(n[3], ok) for n in near)
    assert at[2][ok] == pytest.approx(0.5 * (near[0][2] + near[1][2])[ok], abs=1e-3)


def test_the_other_two_wavefront_routines_accept_it_as_well():
    import lensmerit
    import raytrace as RT
    s = _stop_before_ideal_lens(50.0)
    px, py, want, ok = RT.opd_samples(s, field=3.0, size=16)
    got, valid = lensmerit._opd_points(s, 3.0, s["wavelength_um"], px[ok], py[ok])
    assert valid.all() and got == pytest.approx(want[ok], abs=1e-6)
    pytest.importorskip("torch")
    import lens_gpu
    b = lens_gpu.opd_batch(lens_gpu.compile_lens(s), field=3.0, size=16)
    assert not bool(np.asarray(b["degenerate"]).any())
    assert np.asarray(b["opd"]).ravel()[ok] == pytest.approx(want[ok], abs=1e-6)


# --- the glass catalogue: each glass over its own published range -------------------------------------------- #
#: Range of the Sellmeier fit in µm, from the makers' data sheets as listed on refractiveindex.info.
_PUBLISHED = {"N-SF11": (0.37, 2.5), "N-SF57": (0.37, 2.5), "N-SF10": (0.38, 2.5), "N-BK7": (0.3, 2.5),
              "SILICA": (0.21, 6.7)}


@pytest.mark.parametrize("name", sorted(_PUBLISHED))
def test_a_glass_is_accepted_over_its_published_range_only(name):
    import raytrace as RT
    lo, hi = _PUBLISHED[name]
    calls = [lambda wl: float(RT.refractive_index(name, wl))]
    try:
        import lens_gpu
        calls.append(lambda wl: float(np.ravel(lens_gpu.index_array(name, [wl]))[0]))
    except ImportError:
        pass
    assert len(calls) >= 1
    for f in calls:
        assert 1.1 < f(hi) < f(lo) < 2.2                               # normal dispersion between the ends
        for wl in (lo * 0.98, hi * 1.02):
            with pytest.raises(ValueError):
                f(wl)


def test_constants_from_elsewhere_keep_the_general_range():
    import raytrace as RT
    own = RT.sellmeier(1.03961212, 0.231792344, 1.01046945, 0.00600069867, 0.0200179144, 103.560653, name="mine")
    assert RT.refractive_index(own, 2.3) == pytest.approx(RT.refractive_index("N-BK7", 2.3), abs=1e-12)
    with pytest.raises(ValueError):
        RT.refractive_index(own, 2.4)


# --- r3_region_features, a = 1: what a disc really gives ------------------------------------------------------- #
def test_the_text_states_the_compactness_of_a_disc():
    yy, xx = np.mgrid[:401, :401]
    seen = 0
    for r in (30, 60, 150):
        disc = ((yy - 200) ** 2 + (xx - 200) ** 2 <= r * r).astype(float)
        assert float(api.apply(disc, "r3_region_features", 1.0, 0.5, on_error="raise")) == pytest.approx(16 / math.pi ** 2, abs=0.07)
        assert 1.0 < float(api.apply(disc, "compactness", 0.5, 0.5, on_error="raise")) < 1.2
        seen += 1
    assert seen == 3 and "1.62" in _doc("r3_region_features") and "円で 1、" not in _doc("r3_region_features")


# --- local_thickness: bars of odd width ---------------------------------------------------------------------------- #
def test_the_text_states_the_reading_of_odd_widths():
    got = {}
    for w in range(1, 11):
        x = np.zeros((61, 81))
        x[20:20 + w, 10:70] = 1.0
        got[w] = float(np.asarray(api.apply(x, "local_thickness", 1.0, 0.5, on_error="raise"))[20 + w // 2, 40]) * 24.0
    assert got == pytest.approx({w: w + w % 2 for w in range(1, 11)}, abs=1e-9)
    assert "奇数の帯は 1 画素太く" in _doc("local_thickness")


# --- xsp_cspline_smooth: small pictures ------------------------------------------------------------------------------ #
@pytest.mark.parametrize("shape", [(1, 9), (4, 4), (16, 16), (24, 24), (40, 27), (40, 40)])
def test_a_small_picture_is_smoothed(shape):
    """A mirrored picture smooths to the mirrored result, so tiling it to a size that always worked is the truth."""
    x = np.random.default_rng(7).random(shape)
    ny, nx = (2 * int(math.ceil(130 / n / 2)) for n in shape)
    big = np.pad(x, ((0, (ny - 1) * shape[0]), (0, (nx - 1) * shape[1])), mode="symmetric")
    for a in (0.0, 0.5, 1.0):
        got = np.asarray(api.apply(x, "xsp_cspline_smooth", a, 0.5, on_error="raise"))
        want = np.asarray(api.apply(big, "xsp_cspline_smooth", a, 0.5, on_error="raise"))[:shape[0], :shape[1]]
        assert got.shape == shape and got == pytest.approx(want, abs=0.01)


def test_a_large_picture_gives_the_values_of_the_spline():
    sig = pytest.importorskip("scipy.signal")
    x = np.random.default_rng(8).random((120, 130))
    got = api.apply(x, "xsp_cspline_smooth", 0.5, 0.5, on_error="raise")
    c = np.pad(sig.cspline2d(x, 6.0), 1, mode="symmetric")               # coefficients; the values are [1 4 1]/6 of them
    c = (c[:-2] + 4 * c[1:-1] + c[2:]) / 6
    c = (c[:, :-2] + 4 * c[:, 1:-1] + c[:, 2:]) / 6
    assert got == pytest.approx(np.clip(c, 0, 1), rel=2.3e-10, abs=1e-12)


# --- xsk_orb_count: nothing found is 0 ----------------------------------------------------------------------------------- #
def test_no_keypoints_count_as_zero():
    pytest.importorskip("skimage")
    for x in (np.zeros((64, 64)), np.full((40, 50), 0.5), np.tile(np.linspace(0, 1, 64), (64, 1)), np.eye(4)):
        assert float(api.apply(x, "xsk_orb_count", 0.5, 0.5, on_error="raise")) == 0.0
    x = np.zeros((96, 96))
    x[30:60, 30:60] = 1.0
    assert float(api.apply(x, "xsk_orb_count", 0.5, 0.5, on_error="raise")) > 0


# --- acos_image, asin_image, atan_image: the curves as described ------------------------------------------------------------ #
def test_the_inverse_curves_are_described_as_they_are():
    x = np.linspace(0.0, 1.0, 101)[None, :]
    asin, acos, atan = (np.asarray(api.apply(x, n, 0.5, 0.5, on_error="raise"))[0] for n in ("asin_image", "acos_image", "atan_image"))
    assert (asin[0], asin[-1], acos[0], acos[-1], atan[0], atan[-1]) == pytest.approx((0, 1, 0.5, 0, 0, 0.5), abs=1e-9)
    assert np.argmin(np.diff(asin)) == 0 and np.argmax(np.diff(atan)) == 0
    assert "[0,0.5]" in _doc("acos_image") and "[0,0.5]" in _doc("atan_image") and "x=0 で最小" in _doc("asin_image")


# --- hx_radial_distort_contour: the corners, and where it folds ---------------------------------------------------------------- #
def test_the_text_states_the_factor_at_the_corner_and_the_fold():
    def radius(r, a):
        """Distance from the centre, over 50, of a point *r* * 50 px from it along the diagonal of a 100 x 100 picture."""
        p = 49.5 + r * 50 / math.sqrt(2) * np.ones((1, 2))
        q = api.apply({"shape": (100, 100), "cs": [p]}, "hx_radial_distort_contour", a, 0.5, on_error="raise")["cs"][0][0]
        return float((q[0] - 49.5) * math.sqrt(2) / 50)
    corner = math.sqrt(2)
    assert (radius(corner, 1.0) / corner, radius(corner, 0.0) / corner) == pytest.approx((2.5, -0.5), abs=1e-9)
    r = np.linspace(0.01, corner, 600)
    curve = np.array([radius(x, 0.0) for x in r])
    assert r[np.argmax(curve)] == pytest.approx(2 / 3, abs=0.01)
    assert np.all(np.diff([radius(x, 0.39) for x in r]) > 0) and not np.all(np.diff([radius(x, 0.38) for x in r]) > 0)
    assert all(s in _doc("hx_radial_distort_contour") for s in ("2.5 倍", "0.67", "0.39"))


# --- tan_image: scaled by the picture ---------------------------------------------------------------------------------------------- #
def test_the_text_says_that_the_scale_depends_on_the_picture():
    y = [np.asarray(api.apply(np.array([[0.3, top]]), "tan_image", 0.5, 0.5, on_error="raise"))[0, 0] for top in (0.5, 1.0)]
    assert abs(y[0] - y[1]) > 0.1
    assert "逐点変換ではない" in _doc("tan_image")


def test_cspline_smooth_refuses_colour_and_keeps_the_shape():
    """The border for small pictures was laid around the colour axis, too: (36, 36, 3) came back as (36, 36, 67)."""
    import numpy as np
    import pytest
    pytest.importorskip("scipy")
    import fullseye as fs
    rng = np.random.default_rng(0)
    for shape in ((36, 36), (2, 36), (5, 7)):
        assert np.shape(fs.apply(rng.random(shape), "xsp_cspline_smooth", on_error="raise")) == shape
    with pytest.raises(Exception, match="did not converge"):
        fs.apply(rng.random((36, 36, 3)), "xsp_cspline_smooth", on_error="raise")
