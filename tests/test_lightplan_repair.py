"""高さマップ照明の回帰試験。 / Regression tests for finite-groove lighting and height rendering."""

import math
import tomllib
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
import illumdesign
import lightplan


SURFACE = dict(albedo=0.68, roughness=1.0, f0=0.0)
CUT = dict(width_mm=0.32, depth_mm=0.08, length_mm=0.9, angle_deg=0.0)


def side_lights():
    return {"across": illumdesign.light_source("point", position=(0, 30, 21)),
            "along": illumdesign.light_source("point", position=(30, 0, 21))}


def test_facade_and_wheel_manifest():
    assert fs.lightplan is lightplan
    for name in ("light_plan", "height_render", "groove", "turn_light"):
        assert getattr(fs, name) is getattr(lightplan, name)
        assert name in fs.__all__
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as handle:
        assert "lightplan" in tomllib.load(handle)["tool"]["setuptools"]["py-modules"]


def test_bilinear_height_and_signed_slopes_continue_through_the_rim():
    shape, pitch, ss = (10, 17), 0.2, 4
    x, y = lightplan._grid(shape, pitch)
    a, b, c = 0.17, -0.32, 0.024
    h, sx, sy = lightplan._background(a * x + b * y + c * x * y, pitch, ss)
    xf, yf = lightplan._grid(h.shape, pitch / ss)
    np.testing.assert_allclose(h, a * xf + b * yf + c * xf * yf, rtol=0, atol=3e-16)
    np.testing.assert_allclose(sx, a + c * yf, rtol=0, atol=2e-15)
    np.testing.assert_allclose(sy, b + c * xf, rtol=0, atol=2e-15)


def test_plain_and_cut_share_the_original_height_datum():
    shape, pitch = (19, 24), 0.08
    x, y = lightplan._grid(shape, pitch)
    height = 0.14 * np.sin(10 * x + 0.2) - 0.04 * np.cos(6 * y + 0.5) + 0.06 * x**2
    kwargs = dict(surface="brushed_metal", noise=0.002, pairs=False)
    lights = {"point": illumdesign.light_source("point", position=(0.5, 0.7, 2.4))}
    scores = [fs.light_plan(height, pitch, dict(CUT, depth_mm=d), lights, **kwargs)["table"][0]["score"]
              for d in (2e-8, 2e-10)]
    assert 0 < scores[0] < 1e-5
    assert scores[1] == pytest.approx(scores[0] * 0.01, rel=1e-5, abs=0)


def test_direction_normalized_and_coincident_emitter_refused():
    height = np.zeros((9, 9))
    lt = illumdesign.light_source("custom", emitters=[[0, 0, 8]], directions=[[0.2, 0.1, -1]],
                                  cos_exponent=2)
    original = fs.height_render(height, 0.1, lt)["image"]
    for factor in (7, 1e200, 1e-200):
        scaled = dict(lt, directions=np.asarray(lt["directions"]) * factor)
        np.testing.assert_allclose(fs.height_render(height, 0.1, scaled)["image"], original, rtol=2e-15)
    height[4, 4] = 0.125
    collision = dict(lt, emitters=[[0, 0, 0.125]])
    with pytest.raises(ValueError, match="emitter coincides"):
        fs.height_render(height, 0.1, collision)
    with pytest.raises(ValueError, match="emitter coincides"):
        fs.light_plan(height, 0.1, dict(CUT, length_mm=0.32), {"point": collision})


def test_only_camera_facing_samples_return_radiance():
    h = np.zeros((9, 9))
    h[:, 6], h[:, 8] = 0.22, -0.22
    x = 0.3
    camera = 0.24
    assert camera > h.max()
    assert -2.2 * x + camera < 0
    point = illumdesign.light_source("point", position=(2, 0, 1))
    img = fs.height_render(h, 0.1, point, surface="matte", camera_z_mm=camera)["image"]
    assert img[4, 7] == 0.0
    assert img[4, 4] > 0


def test_shadows_cover_the_first_cell_but_stop_at_the_emitter():
    saddle = np.zeros((9, 9))
    saddle[3, 4] = saddle[4, 5] = saddle[5, 4] = saddle[4, 3] = 0.8
    saddle[3, 5] = -0.8
    point = illumdesign.light_source("point", position=(1, 1, 0.3))
    # 最初のセルの両端では遮蔽がなく、内部で地表が光線を越える。
    # The ray clears the cell endpoints and crosses below the interior of the saddle.
    assert saddle[3, 5] < 0.3
    assert 2 * 0.8 * 0.25 * 0.75 - 0.8 * 0.25**2 > 0.3 * 0.25
    assert fs.height_render(saddle, 1, point)["image"][4, 4] > 0
    assert fs.height_render(saddle, 1, point, shadows=True)["image"][4, 4] == 0.0
    beyond = np.zeros((9, 9))
    beyond[:, 6] = 1.2
    close = illumdesign.light_source("point", position=(0.6, 0, 0.1))
    lit = fs.height_render(beyond, 1, close)["image"][4, 4]
    assert lit > 0
    assert fs.height_render(beyond, 1, close, shadows=True)["image"][4, 4] == lit


def test_detector_clipping_changes_the_signed_signal_and_noise():
    exposure = lightplan._Exposure(np.array([[0.5, 0.5], [0.5, 2.0]]))
    raw = np.array([[0.5, 0.25], [0.5, 16.0]])
    detector = exposure.measure(raw, np.s_[:, :], np.ones((2, 2)), 4, 0, 1)
    assert detector.saturated == 0.25
    assert detector.rms == 0.125
    assert detector.mean == -0.0625
    assert detector.sd == pytest.approx(math.sqrt(3) / 8)
    assert detector.score(0.04) == pytest.approx(0.125 / math.sqrt(3 / 64 + 0.04**2))


def test_footprint_uses_physical_field_and_reports_off_image_share():
    h, p = np.zeros((20, 40)), 0.05
    lights = side_lights()
    long_cut = dict(CUT, length_mm=1.6)
    assert fs.light_plan(h, p, long_cut, lights, check_size=False)["table"]
    with pytest.raises(ValueError, match="does not fit at 90 degrees"):
        fs.light_plan(h, p, dict(long_cut, angle_deg=90), lights)
    with pytest.raises(ValueError, match="does not fit at 90 degrees"):
        fs.light_plan(h, p, dict(long_cut, angle_deg=None), lights, n_angles=1)
    with pytest.raises(ValueError, match=r"50\.000000%"):
        fs.light_plan(h, p, dict(CUT, length_mm=0.5, angle_deg=90, center_mm=(1, 0)), lights)
    with pytest.raises(ValueError, match=r"100\.000000%"):
        fs.light_plan(h, p, dict(CUT, center_mm=(11, 9)), lights)
    with pytest.raises(ValueError, match="non-square pixels"):
        fs.light_plan(h, (p, p / 2), CUT, lights)
    with pytest.raises(ValueError, match="non-square pixels"):
        fs.height_render(h, (p, p / 2), lights["along"])


def test_settled_checks_the_lead_and_refuses_ties_and_unchecked_widths():
    h, p = np.zeros((24, 28)), 0.08
    lights = side_lights()
    plan = fs.light_plan(h, p, CUT, lights, surface=SURFACE, pairs=False)
    assert plan["best"] == "across" and plan["settled"] and plan["decided"]
    assert plan["margin"] == pytest.approx(plan["table"][0]["score"] - plan["table"][1]["score"])
    assert plan["margin"] > plan["score_error"] > 0
    assert plan["stability"]["double_noise"] == {"best": "across", "holds": True}
    assert plan["stability"]["finer_picture"]["supersample"] > 3
    assert {trial["case"] for trial in plan["size_check"] if trial["holds"]} == {
        f"{dimension} x{factor}" for dimension in ("width", "depth", "length", "all") for factor in (0.9, 1.1)
    }

    single = fs.light_plan(h, p, CUT, {"across": lights["across"]})
    assert not single["settled"] and single["margin"] is None and single["score_error"] is None
    assert "only one candidate" in single["settled_reasons"][0]
    tie = fs.light_plan(h, p, CUT, dict.fromkeys(("b", "a"), lights["across"]))
    assert not tie["settled"] and not tie["decided"] and tie["margin"] == 0
    assert "tie" in tie["settled_reasons"][0]
    narrow = fs.light_plan(h, p, dict(CUT, width_mm=2.05 * p), lights, surface=SURFACE, pairs=False)
    assert not narrow["settled"]
    width_down = next(row for row in narrow["size_check"] if row["case"] == "width x0.9")
    assert not width_down["holds"] and "2 pixels" in width_down["reason"]
    unchecked = fs.light_plan(h, p, CUT, lights, check_size=False)
    assert not unchecked["settled"] and "check_size=False" in unchecked["settled_reasons"][0]


def test_unknown_angles_include_the_midpoints_in_the_stability_trial():
    h, p = np.zeros((23, 29)), 0.07
    lamps = side_lights()
    lamps["top"] = illumdesign.light_source("point", height_mm=31)
    plan = fs.light_plan(h, p, dict(CUT, angle_deg=None), lamps, surface=SURFACE, n_angles=3, pairs=False)
    assert plan["angles_deg"] == [0, 60, 120]
    trial = plan["stability"]["interleaved_angles"]
    assert trial["angles_deg"] == [30, 90, 150]
    merged = fs.light_plan(h, p, dict(CUT, angle_deg=None), lamps, surface=SURFACE, n_angles=6,
                           pairs=False, check_size=False)
    assert trial["best"] == merged["best"]


def test_a_highlight_between_the_subpixels_does_not_settle_the_wrong_light():
    # 3 分割と 6 分割の両方が C の細い反射を見落とす。細かい格子では C が首位(2.67 対 2.30)。
    # Both 3 and 6 subpixels miss the narrow highlight of C, which wins on fine grids (2.67 against 2.30).
    lights = {"B": illumdesign.light_source("point", position=(-1.63, -2.2, 2.75)),
              "C": illumdesign.light_source("point", position=(-0.47, -0.04, 0.94))}
    cut = dict(width_mm=0.135, depth_mm=0.0172, length_mm=0.106, angle_deg=115.0)
    shiny = dict(albedo=0.3, roughness=0.03, f0=0.5)
    plan = fs.light_plan(np.zeros((8, 8)), 0.05, cut, lights, surface=shiny, noise=0.005, pairs=False)
    assert plan["best"] == "B" and not plan["settled"]
    assert any("too narrow to decide for C" in reason for reason in plan["settled_reasons"])
    finer = plan["stability"]["finer_picture"]
    assert finer["finest_supersample"] > finer["supersample"]
    # つや消しでは細分せず、確定する。 / A dull surface needs no extra division and settles.
    dull = fs.light_plan(np.zeros((24, 28)), 0.08, CUT, side_lights(), surface=SURFACE, pairs=False)
    finer = dull["stability"]["finer_picture"]
    assert dull["settled"] and finer["finest_supersample"] == finer["supersample"] and finer["too_narrow"] == []


def test_every_candidate_is_recomputed_finely():
    lights = side_lights()
    lights["third"] = illumdesign.light_source("point", position=(20, 20, 30))
    plan = fs.light_plan(np.zeros((24, 28)), 0.08, CUT, lights, surface=SURFACE, pairs=False)
    assert set(plan["stability"]["finer_picture"]["scores"]) == set(lights)


def test_equal_rings_keep_their_published_order():
    # 丸めの差で同点が決まる入力。df63b9c5fb の公開版の答えを固定する。
    # Rounding decides these ties, so pin the answers of the published version (df63b9c5fb).
    tied = illumdesign.illumination_design(
        surface=dict(albedo=0.6936763954827434, f0=0.5163166571688936, roughness=1e-05),
        defect="pigment", slope_deg=11.119225853158092, part_size_mm=12.79215265828611,
        camera_height_mm=250.39714081097702)
    assert tied["best_ring_elevation_deg"] == 50.0


def test_extreme_direction_lengths_are_normalized():
    base = np.array([[0.2, 0.1, -1.0]])
    expected = illumdesign.irradiance_map(illumdesign.light_source("custom", emitters=[[0, 0, 8]], directions=base))
    for factor in (1e-300, 1e-170, 1e170, 1e300):
        light = illumdesign.light_source("custom", emitters=[[0, 0, 8]], directions=base * factor)
        np.testing.assert_allclose(illumdesign.irradiance_map(light), expected, rtol=1e-14)
