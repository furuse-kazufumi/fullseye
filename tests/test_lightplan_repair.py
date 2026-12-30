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
        fs.light_plan(height, 0.1, dict(CUT, length_mm=0.32), {"point": collision}, surface="satin")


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
    assert fs.light_plan(h, p, long_cut, lights, check_size=False, surface="satin")["table"]
    with pytest.raises(ValueError, match="does not fit at 90 degrees"):
        fs.light_plan(h, p, dict(long_cut, angle_deg=90), lights, surface="satin")
    with pytest.raises(ValueError, match="does not fit at 90 degrees"):
        fs.light_plan(h, p, dict(long_cut, angle_deg=None), lights, n_angles=1, surface="satin")
    with pytest.raises(ValueError, match=r"50\.000000%"):
        fs.light_plan(h, p, dict(CUT, length_mm=0.5, angle_deg=90, center_mm=(1, 0)), lights, surface="satin")
    with pytest.raises(ValueError, match=r"100\.000000%"):
        fs.light_plan(h, p, dict(CUT, center_mm=(11, 9)), lights, surface="satin")
    with pytest.raises(ValueError, match="non-square pixels"):
        fs.light_plan(h, (p, p / 2), CUT, lights, surface="satin")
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

    single = fs.light_plan(h, p, CUT, {"across": lights["across"]}, surface=SURFACE)
    assert single["visible"] is True and single["settled"] and single["best_group"] == ["across"]
    assert single["margin"] is None and single["score_error"] is None
    tie = fs.light_plan(h, p, CUT, dict.fromkeys(("b", "a"), lights["across"]), surface="satin")
    assert not tie["settled"] and not tie["decided"] and tie["margin"] == 0
    assert "tie" in tie["settled_reasons"][0]
    narrow = fs.light_plan(h, p, dict(CUT, width_mm=2.05 * p), lights, surface=SURFACE, pairs=False)
    assert not narrow["settled"] and narrow["visible"] is None
    width_down = next(row for row in narrow["size_check"] if row["case"] == "width x0.9")
    assert not width_down["holds"] and "2 pixels" in width_down["reason"]
    unchecked = fs.light_plan(h, p, CUT, lights, check_size=False, surface="satin")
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


def test_an_individual_direction_can_put_a_light_in_the_group():
    # 方向別の首位は最悪角で負けても候補に残す。 / Keep a direction's winner even if its worst angle loses.
    h, p = np.zeros((24, 24)), 0.08
    lights = {"shallow": fs.light_source("point", position=(0, 40, 40)),
              "oblique": fs.light_source("point", position=(15, 15, 60))}
    plan = fs.light_plan(h, p, dict(CUT, angle_deg=None), lights, surface=SURFACE, n_angles=2, pairs=False,
                         min_lead=0, noise=0.006)
    rows = {row["light"]: row["score_by_angle"] for row in plan["table"]}
    assert rows["shallow"][0] > rows["oblique"][0] > rows["shallow"][1]
    assert rows["oblique"][1] > rows["shallow"][1]
    bounds = plan["stability"]["score_bounds"]
    assert bounds["shallow"]["upper"] < bounds["oblique"]["lower"]
    assert plan["best"] == "oblique" and set(plan["best_group"]) == set(lights)
    assert plan["visible"] is True and not plan["settled"]


def test_a_highlight_between_the_subpixels_does_not_settle_the_wrong_light():
    # 3 分割と 6 分割の両方が C の細い反射を見落とす。細かい格子では C が首位(2.67 対 2.30)。
    # Both 3 and 6 subpixels miss the narrow highlight of C, which wins on fine grids (2.67 against 2.30).
    lights = {"B": illumdesign.light_source("point", position=(-1.63, -2.2, 2.75)),
              "C": illumdesign.light_source("point", position=(-0.47, -0.04, 0.94))}
    cut = dict(width_mm=0.135, depth_mm=0.0172, length_mm=0.106, angle_deg=115.0)
    shiny = dict(albedo=0.3, roughness=0.03, f0=0.5)
    plan = fs.light_plan(np.zeros((8, 8)), 0.05, cut, lights, surface=shiny, noise=0.005, pairs=False)
    assert plan["best"] == "B" and not plan["settled"]
    assert len(plan["settled_reasons"]) > 0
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


def dent(shape, pitch, radius, depth):
    x, y = lightplan._grid(shape, pitch)
    q = np.clip(1 - (x**2 + y**2) / radius**2, 0, None)
    return {"mask": q > 0, "height_mm": -depth * q**2}


def test_moving_the_points_of_a_dome_unsettles_a_lead_that_depends_on_them():
    # 半球の点を回すだけで首位が入れ替わる(28.2 対 26.2 が 27.1 対 27.3 になる)。
    # Turning the points of the domes alone swaps first place (28.2 to 26.2 becomes 27.1 to 27.3).
    shape, p = (14, 14), 0.05
    cut = dent(shape, p, 0.15, 0.012)
    domes = {name: illumdesign.light_source("dome", n=16, radius_mm=r) for name, r in (("near", 33), ("far", 36))}
    options = dict(surface=dict(albedo=0.7, roughness=0.3, f0=0.3), noise=0.002, pairs=False, min_lead=0)
    firsts = set()
    for a in (0, 60, 120):
        for b in (0, 60, 120):
            turned = {"near": fs.turn_light(domes["near"], a), "far": fs.turn_light(domes["far"], b)}
            plan = fs.light_plan(np.zeros(shape), p, cut, turned, **options)
            firsts.add(plan["best"])
            assert not plan["settled"]
    assert firsts == {"near", "far"}


@pytest.mark.parametrize("kind", ["ring", "bar", "dome", "coaxial"])
def test_rearranged_points_keep_the_shape_and_the_power(kind):
    source = fs.turn_light(illumdesign.light_source(kind, n=20, radius_mm=30, height_mm=40), 25)
    light = illumdesign._check_light(source)
    limit = illumdesign.irradiance_map(illumdesign.light_source(kind, n=2000, radius_mm=30, height_mm=40,
                                                                intensity=20 / 2000), size_mm=(1, 1), shape=(2, 2))
    for factor, turn in ((1, 0), (1, 1), (1, 2), (8, 0)):
        e, d, intensity, exponent = lightplan._rearranged(light, source, factor * len(light[0]), turn)
        assert len(e) == factor * len(light[0])
        assert intensity * len(e) == pytest.approx(20)
        assert np.linalg.norm(d, axis=1) == pytest.approx(np.ones(len(d)))
        same = dict(emitters=e, directions=d, intensity=intensity, cos_exponent=exponent)
        got = illumdesign.irradiance_map(same, size_mm=(1, 1), shape=(2, 2))
        assert got.mean() == pytest.approx(limit.mean(), rel=0.02 if factor == 8 else 0.06)


def test_separate_lamps_are_taken_as_given():
    pair = illumdesign.light_source("custom", emitters=[[30, 0, 20], [-30, 0, 20]], directions=[[-3, 0, -2], [3, 0, -2]])
    assert not lightplan._spread_out(illumdesign._check_light(pair), pair)
    row = illumdesign.light_source("custom", emitters=[[k, 30, 20] for k in range(4)], directions=[[0, -3, -2]] * 4)
    assert lightplan._spread_out(illumdesign._check_light(row), row)


@pytest.mark.parametrize("shape", ["rectangle", "rings", "dome sector", "disc", "separate bars"])
def test_custom_resampling_keeps_the_emitting_region(shape):
    if shape == "rectangle":
        u, v = np.meshgrid(np.linspace(-8, 8, 5), np.linspace(9, 15, 3))
        emitters = np.column_stack((u.ravel(), v.ravel(), np.full(u.size, 23)))
    elif shape == "rings":
        angle = np.arange(8) * math.tau / 8
        emitters = np.concatenate([np.column_stack((r * np.cos(angle), r * np.sin(angle), np.full(8, 23)))
                                   for r in (8, 17)])
    elif shape == "dome sector":
        a, z = np.meshgrid(np.linspace(0.7, 1.9, 5), np.linspace(0.4, 0.8, 4))
        u = np.sqrt(1 - z.ravel()**2)
        emitters = 23 * np.column_stack((u * np.cos(a.ravel()), u * np.sin(a.ravel()), z.ravel()))
    elif shape == "disc":
        emitters = fs.light_source("coaxial", radius_mm=13, height_mm=23, n=20)["emitters"] + [2, 3, 0]
    else:
        u = np.linspace(-8, 8, 5)
        emitters = np.concatenate([np.column_stack((u, np.full(len(u), y), np.full(len(u), z)))
                                   for y, z in ((10, 21), (-18, 35))])

    raw = fs.light_source("custom", emitters=emitters, directions=np.broadcast_to([0, 0, -1], emitters.shape))
    light = illumdesign._check_light(raw)
    e, d, intensity, _ = lightplan._rearranged(light, raw, 4 * len(emitters))
    assert intensity * len(e) == pytest.approx(len(emitters))
    np.testing.assert_allclose(d, np.broadcast_to([0, 0, -1], d.shape))
    if shape == "rectangle":
        assert np.all((e[:, 0] >= -8) & (e[:, 0] <= 8) & (e[:, 1] >= 9) & (e[:, 1] <= 15))
    elif shape == "rings":
        radius = np.hypot(*e[:, :2].T)
        assert np.count_nonzero(np.isclose(radius, 8)) == np.count_nonzero(np.isclose(radius, 17)) == len(e) // 2
    elif shape == "dome sector":
        np.testing.assert_allclose(np.linalg.norm(e, axis=1), 23)
        a = np.arctan2(e[:, 1], e[:, 0])
        assert np.all((a >= 0.7) & (a <= 1.9) & (e[:, 2] >= 0.4 * 23) & (e[:, 2] <= 0.8 * 23))
    elif shape == "disc":
        assert np.all(np.hypot(e[:, 0] - 2, e[:, 1] - 3) < 13) and np.all(e[:, 2] == 23)
    else:
        np.testing.assert_allclose(e[:, 2], np.where(e[:, 1] > 0, 21, 35))
        assert np.count_nonzero(e[:, 1] > 0) == len(e) // 2


def test_scattered_light_and_its_pair_can_be_visible():
    emitters = [[-3, 29, 20], [2, 27, 22], [4, 31, 23], [-5, 33, 21], [0, 30, 24], [6, 32, 20]]
    light = fs.light_source("custom", emitters=emitters, directions=[[0, -30, -22]] * len(emitters))
    along = side_lights()["along"]
    found = fs.light_plan(np.zeros((24, 28)), 0.08, CUT, {"cloud": light, "along": along}, surface=SURFACE)
    assert found["best"] == "cloud" and found["settled"] and found["best_group"] == ["cloud"]
    assert found["stability"]["light_points"]["methods"]["cloud"] == "neighbour_halves"
    pair = found["pairs"][0]
    assert pair["combined_visible"] is True
    assert 3 < pair["combined_bounds"]["lower"] < pair["combined"] < pair["combined_bounds"]["upper"]


def test_albedo_at_a_subpixel_boundary_turns_with_the_detector():
    shape, pitch = (14, 16), 0.08
    x, y = lightplan._grid(shape, pitch)
    background = 0.001 * np.sin(9 * x + 11 * y)
    x, y = lightplan._grid((28, 32), pitch / 2)
    mask = ((x - 0.04) / 0.22)**2 + ((y + 0.06) / 0.19)**2 < 1
    defect = {"mask": mask, "albedo": np.where(x < 0, 0.55, 0.22)}
    lights = side_lights()
    upright = fs.light_plan(background, pitch, defect, lights, surface=SURFACE)
    turned = fs.light_plan(np.rot90(background), pitch, {key: np.rot90(value) for key, value in defect.items()},
                           {name: fs.turn_light(light, 90) for name, light in lights.items()}, surface=SURFACE)
    for key in ("best", "settled", "visible", "best_group"):
        assert upright[key] == turned[key]
    assert len(upright["table"]) == len(turned["table"]) == len(lights)
    for first, second in zip(upright["table"], turned["table"]):
        assert first["mean_contrast"] < 0
        assert first["mean_contrast"] == pytest.approx(second["mean_contrast"], abs=1e-12)
    assert upright["pairs"][0]["combined_bounds"] == pytest.approx(turned["pairs"][0]["combined_bounds"], abs=1e-12)


def test_map_reading_matches_a_smooth_surface():
    p, shape = 0.05, (40, 44)
    spot = dent(shape, p, 0.6, 0.05)
    defect = lightplan._map_defect(spot, shape, p)
    x, y = lightplan._grid((160, 176), p / 4)
    q = np.clip(1 - (x**2 + y**2) / 0.36, 0, None)
    z, zx, zy = defect.sample(x, y, 0)
    np.testing.assert_allclose(z, -0.05 * q**2, atol=2e-4)
    np.testing.assert_allclose(zx, 0.2 * q * x / 0.36, atol=1e-2)
    np.testing.assert_allclose(zy, 0.2 * q * y / 0.36, atol=1e-2)


@pytest.mark.parametrize("angle, fine, core, dtype", [(0, 1, False, np.float64), (31, 2, True, np.float64),
                                                     (113, 3, False, np.float32)])
def test_sampled_v_groove_uses_the_same_walls_as_its_dimensions(angle, fine, core, dtype):
    # 芯と溝全体のマスクのどちらでも同じ壁を使う。 / Use the same walls for a core mask or the entire groove.
    p, shape = 0.05, (24, 28)
    x, y = lightplan._grid(shape, p)
    h = 0.001 * np.sin(4 * x + 11 * y)
    dims = dict(width_mm=0.25, depth_mm=0.023, length_mm=0.425, angle_deg=angle, center_mm=(0.02, -0.03))
    height = fs.groove(tuple(n * fine for n in shape), p / fine, **dims).astype(dtype)
    maps = {"mask": height < (-0.1 * dims["depth_mm"] if core else 0), "height_mm": height}
    lights = side_lights()
    given = fs.light_plan(h, p, dims, lights, surface="satin")
    sampled = fs.light_plan(h, p, maps, lights, surface="satin")
    for key in ("best", "settled", "visible", "best_group"):
        assert sampled[key] == given[key]
    assert len(sampled["table"]) == len(given["table"]) == len(lights)
    for a, b in zip(sampled["table"], given["table"]):
        assert a["score"] == pytest.approx(b["score"], rel=1e-6)
        assert a["mean_contrast"] == pytest.approx(b["mean_contrast"], abs=1e-7)


def test_undersampled_v_groove_map_names_the_resolution_limit():
    p, shape = 0.05, (24, 28)
    dims = dict(width_mm=0.16, depth_mm=0.023, length_mm=0.43, angle_deg=27, center_mm=(0.01, -0.03))
    height = fs.groove(shape, p, **dims)
    with pytest.raises(ValueError, match="height map resolution is too coarse to resolve the V-groove walls"):
        fs.light_plan(np.zeros(shape), p, {"mask": height < 0, "height_mm": height}, side_lights(), surface=SURFACE)


def test_a_dent_a_bump_and_a_stain_are_ranked():
    shape, p = (24, 24), 0.05
    lights = {"low": illumdesign.light_source("point", position=(0, 40, 9)),
              "top": illumdesign.light_source("point", position=(0, 0, 60))}
    spot = dent(shape, p, 0.3, 0.02)
    options = dict(surface=SURFACE, pairs=False)
    down = fs.light_plan(np.zeros(shape), p, spot, lights, **options)
    up = fs.light_plan(np.zeros(shape), p, dict(spot, height_mm=-spot["height_mm"]), lights, **options)
    for plan in (down, up):
        assert plan["best"] == "low" and plan["settled"]
        assert "straight reading of the height map" in {trial["case"] for trial in plan["size_check"]}
    # 真上の光は素地を一様に照らすので、色だけの違いの得点は明るさの比で決まる。低い光は素地の明暗の分だけ下がる。
    # Light from the top is even, so a stain scores the albedo ratio. The low light loses to its own gradient.
    stain = fs.light_plan(np.zeros(shape), p, {"mask": spot["mask"], "albedo": 0.34}, lights, **options)
    expected = 0.25 / (0.01 / math.sqrt(12))
    assert stain["best"] == "top" and stain["settled"]
    assert stain["table"][0]["score"] == pytest.approx(expected, rel=0.02)
    # 細かい地図も同じ場所に置かれる。 / A finer map lands in the same place.
    fine = fs.light_plan(np.zeros(shape), p, dent((72, 72), p / 3, 0.3, 0.02), lights, **options)
    assert fine["table"][0]["score"] == pytest.approx(down["table"][0]["score"], rel=0.05)


def test_unusable_defect_maps_are_refused():
    shape, p = (24, 24), 0.05
    lights = side_lights()
    spot = dent(shape, p, 0.3, 0.02)
    for change, message in ((dict(mask=np.zeros(shape, bool)), "empty"), (dict(mask=np.ones((23, 24), bool)), "shape"),
                            (dict(height_mm=np.full(shape, np.nan)), "finite"), (dict(albedo=1.2), "0..1"),
                            (dict(height_mm=None), "not all zero"), (dict(width_mm=1), "takes height_mm and albedo"),
                            (dict(mask=np.full(shape, 0.5)), "True and False")):
        with pytest.raises(ValueError, match=message):
            fs.light_plan(np.zeros(shape), p, dict(spot, **change), lights, surface="satin")


def brushed_dent():
    # 縦すじの素地に丸いへこみ。平均の向きで素地のばらつきが大きく変わる。
    # A round dent on a surface with stripes, where the averaging direction matters.
    shape, p = (24, 24), 0.05
    x, _ = lightplan._grid(shape, p)
    return 0.0012 * np.sin(x / p * 1.1), p, dent(shape, p, 0.13, 0.02)


def test_a_round_region_does_not_depend_on_one_pixel():
    bg, p, spot = brushed_dent()
    lights = side_lights()
    options = dict(surface=SURFACE, pairs=False)
    plan = fs.light_plan(bg, p, spot, lights, **options)
    old = {row["light"]: row["score"] for row in plan["table"]}
    rows, cols = np.nonzero(spot["mask"])
    for r, c in ((rows.min() - 1, 12), (12, cols.max() + 1), (rows.min() - 1, cols.max() + 1)):
        mask = spot["mask"].copy()
        mask[r, c] = True
        other = fs.light_plan(bg, p, dict(spot, mask=mask), lights, **options)
        assert {row["light"]: row["score"] for row in other["table"]} == pytest.approx(old, rel=0.08)
        assert other["best"] == plan["best"] or not (other["settled"] and plan["settled"])
    trials = plan["stability"]["averaging"]["trials"]
    assert {"interleaved averaging directions", *(f"averaging along {turn} degrees" for turn in range(0, 180, 15))} == {
        trial["case"] for trial in trials}
    assert len(plan["size_check"]) > 0
    assert any("one pixel added" in trial["case"] for trial in plan["size_check"])


def test_an_invisible_defect_is_reported():
    shape, p = (24, 24), 0.05
    lights = side_lights()
    faint = fs.light_plan(np.zeros(shape), p, dent(shape, p, 0.3, 1e-5), lights, surface=SURFACE, pairs=False)
    assert faint["visible"] is False and not faint["settled"] and set(faint["best_group"]) == set(lights)
    assert faint["table"][0]["score"] < 3 and "no light shows this defect" in " ".join(faint["notes"])
    loose = fs.light_plan(np.zeros(shape), p, dent(shape, p, 0.3, 1e-5), lights, surface=SURFACE, pairs=False,
                          min_score=0)
    assert loose["visible"] is True


def test_an_invisible_extended_light_is_checked_at_doubled_counts():
    shape, pitch = (18, 18), 0.05
    spot = dent(shape, pitch, 0.25, 1e-5)
    lights = {"area": fs.light_source("coaxial", radius_mm=20, height_mm=55, n=8), **side_lights()}
    plan = fs.light_plan(np.zeros(shape), pitch, spot, lights, surface=SURFACE, pairs=False)
    assert plan["visible"] is False and not plan["settled"]
    trials = plan["stability"]["light_points"]["trials"]["area"]
    assert trials[0]["points"] == 16 and trials[-1]["phase_upper"] < 3
    assert all(current["points"] == 2 * previous["points"] for previous, current in zip(trials, trials[1:]))
    assert 0 < max(trial["upper"] for trial in trials) < 3


def test_doubling_a_sparse_area_light_can_overturn_an_invisible_score():
    shape, pitch = (18, 20), 0.075
    x, y = lightplan._grid(shape, pitch)
    s, c = math.sin(math.radians(1.55)), math.cos(math.radians(1.55))
    u = ((x + 0.033) * c + (y + 0.007) * s) / 0.298
    v = (-(x + 0.033) * s + (y + 0.007) * c) / 0.212
    q = np.maximum(1 - (u*u + v*v) * (1 + 0.31 * np.tanh(u) * np.cos(0.3 * v)), 0)
    spot = {"mask": q > 0, "height_mm": 0.0061 * q**2}

    def measure(count):
        area = fs.turn_light(fs.light_source("coaxial", radius_mm=56, height_mm=41, n=count), 258)
        return fs.light_plan(np.zeros(shape), pitch, spot, {"area": area}, surface="glossy", noise=0.015)

    sparse, doubled = measure(16), measure(32)
    assert sparse["table"][0]["score"] < 3 < doubled["table"][0]["score"]
    assert sparse["visible"] is None and doubled["visible"] is None
    observed = sparse["stability"]["light_points"]["trials"]["area"][0]
    assert observed["points"] == 32 and 3 < observed["lower"] <= doubled["table"][0]["score"] <= observed["upper"]
    assert any("visibility limit when the points are doubled" in reason for reason in sparse["settled_reasons"])


def test_array_albedo_is_read_cell_by_cell_with_signed_contrast():
    shape, pitch = (20, 20), 0.05
    mask = np.zeros(shape, dtype=bool)
    mask[6:14, 6:14] = True
    dye = np.full(shape, SURFACE["albedo"])
    dye[6:14, 6:12] -= 0.20
    dye[6:14, 12:14] += 0.10
    top = {"top": fs.light_source("point", position=(0, 0, 80))}

    def measure(albedo):
        return fs.light_plan(np.zeros(shape), pitch, {"mask": mask, "albedo": albedo},
                             top, surface=SURFACE, pairs=False)["table"][0]

    dark, light = measure(dye), measure(2 * SURFACE["albedo"] - dye)
    assert dark["mean_contrast"] < 0 < light["mean_contrast"]
    assert light["mean_contrast"] == pytest.approx(-dark["mean_contrast"])
    assert light["score"] == pytest.approx(dark["score"])
    assert measure(np.where(mask, dye, 0.0)) == dark
    with pytest.raises(ValueError, match="map of the mask shape"):
        measure(dye[:-1])


@pytest.mark.parametrize("where", ["background", "height map", "groove"])
def test_inconsistent_height_and_pixel_units_are_refused(where):
    shape, pitch = (24, 24), 0.05
    background = np.zeros(shape)
    spot = dent(shape, pitch, 0.30, 0.020)
    if where == "background":
        background = 1000 * spot["height_mm"]
    elif where == "height map":
        spot["height_mm"] *= 1000
    else:
        spot = dict(width_mm=0.30, depth_mm=20.0, length_mm=0.6, angle_deg=0)
    with pytest.raises(ValueError, match="convert heights from micrometres to millimetres"):
        fs.light_plan(background, pitch, spot, side_lights(), surface=SURFACE)


@pytest.mark.parametrize("noise, settled", [(0.006, True), (0.15, False)])
@pytest.mark.parametrize("n", [24, 48])
def test_irregular_spot_decision_survives_turn_mirror_and_detector_size(noise, settled, n):
    pitch = 1.2 / n
    x, y = lightplan._grid((n, n), pitch)
    given = {"low": fs.light_source("point", position=(0, 40, 9)),
             "top": fs.light_source("point", position=(0, 0, 60))}
    for angle, mirror in [(0, False), (37, False), (90, False), (37, True)]:
        s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        ym = -y if mirror else y
        xf, yf = x * c + ym * s, -x * s + ym * c
        s, c = math.sin(math.radians(21)), math.cos(math.radians(21))
        u = ((xf - 0.04) * c + (yf + 0.018) * s) / 0.23
        v = (-(xf - 0.04) * s + (yf + 0.018) * c) / 0.20
        q = np.maximum(1 - (u*u + v*v) * (1 + 0.31 * np.tanh(u) * np.cos(0.3 * v)), 0)
        spot = {"mask": q > 0, "height_mm": -0.020 * q**2}
        background = 0.0003 * np.sin(15 * xf - 6 * yf + 0.8)
        lights = {name: fs.turn_light(light, angle) for name, light in given.items()}
        if mirror:
            for light in lights.values():
                light["emitters"][:, 1] *= -1
                light["directions"][:, 1] *= -1
        plan = fs.light_plan(background, pitch, spot, lights, surface=SURFACE, pairs=False, noise=noise)
        assert plan["best"] == "low" and plan["settled"] is settled
        assert plan["table"][0]["score"] > 3
        assert plan["visible"] is (True if settled else None)


def test_nearly_equal_lights_come_back_as_a_group():
    shape, p = (24, 24), 0.05
    low, top = (illumdesign.light_source("point", position=at) for at in ((0, 40, 9), (0, 0, 60)))
    near = dict(low, emitters=low["emitters"] * [1, 1, 1.005])
    options = dict(surface=SURFACE, pairs=False)
    plan = fs.light_plan(np.zeros(shape), p, dent(shape, p, 0.3, 0.02), dict(low=low, near=near, top=top), **options)
    assert not plan["settled"] and set(plan["best_group"]) == {"low", "near"} and plan["visible"] is True
    distant = dict(low, emitters=low["emitters"] * [1, 1, 1.02])
    plan = fs.light_plan(np.zeros(shape), p, dent(shape, p, 0.3, 0.02), dict(low=low, near=distant, top=top), **options)
    assert not plan["settled"] and plan["visible"] is True and plan["best_group"] == ["low", "near"]
    narrowed = fs.light_plan(np.zeros(shape), p, dent(shape, p, 0.3, 0.02), dict(low=low, near=distant, top=top),
                             min_lead=0, **options)
    assert narrowed["settled"] and narrowed["best_group"] == ["low"]
    alone = fs.light_plan(np.zeros(shape), p, dent(shape, p, 0.3, 0.02), dict(low=low, top=top), **options)
    assert alone["settled"] and alone["best_group"] == ["low"]


def test_the_surface_must_be_given():
    shape, p = (24, 24), 0.05
    spot, lights = dent(shape, p, 0.3, 0.02), side_lights()
    for options in ({}, dict(surface=None)):
        with pytest.raises(ValueError, match="surface decides which light wins"):
            fs.light_plan(np.zeros(shape), p, spot, lights, **options)
    plan = fs.light_plan(np.zeros(shape), p, spot, lights, surface=dict(roughness=0.4), pairs=False)
    assert not plan["settled"] and "the surface lacks albedo (taken as 0.5), f0" in " ".join(plan["settled_reasons"])


def test_the_exposure_rule_and_the_saturation_limit():
    raw = np.linspace(1, 9, 100).reshape(10, 10)
    default = lightplan._Exposure(raw)
    assert np.median(default.image) == pytest.approx(0.5) and default.reference == np.median(raw)
    assert np.median(lightplan._Exposure(raw, ("median", 0.25, None)).image) == pytest.approx(0.25)
    assert lightplan._Exposure(raw, ("peak", 0.8, None)).image.max() == pytest.approx(0.8)
    bright = lightplan._Exposure(raw, ("median", 0.9, None))
    assert bright.saturated > 5
    assert 0 < lightplan._Exposure(raw, ("median", 0.9, 0.05)).saturated <= 5
    assert lightplan._Exposure(raw, ("median", 0.9, 0.0)).saturated == 0
    for bad, message in ((dict(exposure="mean"), "median"), (dict(exposure_level=1.5), "exposure_level"),
                         (dict(max_saturated=2), "max_saturated"), (dict(min_lead=1), "min_lead")):
        with pytest.raises(ValueError, match=message):
            fs.light_plan(np.zeros((24, 24)), 0.05, dent((24, 24), 0.05, 0.3, 0.02), side_lights(), surface=SURFACE,
                          **bad)
