# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""lens_design_start: hand-computed cases, published worked examples, a real ray trace, limits and refusals."""
import json
import math

import numpy as np
import pytest

import lensstart as L
import opsoptics
import optics
import optscene
import raytrace as RT
import visiondesign

CAMERA = dict(sensor_px=(2448, 2048), pixel_um=3.45)


def go(**kw):
    r = L.lens_design_start(**kw)
    order = [("impossible", "outside", "special", "attention", "unknown", "ok").index(q["status"]) for q in r["reasons"]]
    assert order == sorted(order)
    json.dumps(r, allow_nan=False)                                    # an MCP answer: plain values, nothing infinite
    assert r["verdict"] in L.VERDICTS and r["summary"]
    assert {q["status"] for q in r["reasons"]} <= {"ok", "attention", "special", "outside", "impossible", "unknown"}
    return r


def why(r, check):
    return next(q for q in r["reasons"] if q["check"] == check)


# ---- numbers -------------------------------------------------------------------------------------------------------
def test_the_example_request_by_hand():
    r = go(sensor_mm=(8.8, 6.6), pixel_um=4.4, field_mm=88.0, working_distance_mm=330.0, detail_mm=0.1,
           distance_from="principal_plane")
    p = r["paraxial"]
    assert p["magnification"] == pytest.approx(0.1)
    assert p["focal_mm"] == pytest.approx(30.0)                       # 330 * 0.1 / 1.1
    assert p["image_distance_mm"] == pytest.approx(33.0)
    assert p["object_to_sensor_mm"] == pytest.approx(363.0)
    assert p["field_mm"] == pytest.approx([88.0, 66.0])
    assert p["image_circle_mm"] == pytest.approx(11.0)
    assert p["um_per_pixel"] == pytest.approx(44.0)
    assert p["angle_diagonal_deg"] == pytest.approx(2 * math.degrees(math.atan(5.5 / 33.0)))
    assert why(r, "pixels_per_detail")["value"] == pytest.approx(0.1 / 0.044)
    assert p["f_number"] == 5.6                                       # 2 * 4.4 / (2.44 * 0.55 * 1.1) = 5.96
    assert p["working_f_number"] == pytest.approx(6.16)
    assert p["airy_diameter_um"] == pytest.approx(2.44 * 0.55 * 6.16)
    assert p["focal_range_mm"] == [p["focal_mm"], p["focal_mm"]]


def test_published_example_imaging_source_120_mm_from_500_mm():
    """'How to Choose a Lens for Machine Vision': 7.2 mm sensor, 120 mm object, 500 mm -> 30 mm; nearest 25 and 35 mm.

    That page uses f = sensor x distance / field, which is the image distance; the focal length is that over 1 + m.
    """
    r = go(sensor_mm=(7.2, 5.4), field_mm=120.0, working_distance_mm=500.0)
    p = r["paraxial"]
    assert p["image_distance_mm"] == pytest.approx(30.0)
    assert p["focal_mm"] == pytest.approx(30.0 / 1.06)
    around = [q["focal_mm"] for q in r["stock"]["focal_lengths"]]
    assert around[1:3] == [25.0, 35.0]


def test_published_example_edmund_field_angle_and_magnification():
    """'Understanding Focal Length and Field of View': 50 mm field at 200 mm -> 14.25 deg; 6.4 mm / 25 mm -> 0.256x."""
    r = go(sensor_mm=(6.4, 4.8), field_mm=50.0, working_distance_mm=200.0, distance_from="principal_plane")
    assert r["paraxial"]["angle_horizontal_deg"] == pytest.approx(14.25, abs=0.005)
    assert go(sensor_mm=(6.4, 4.8), field_mm=25.0, working_distance_mm=200.0)["paraxial"]["magnification"] == pytest.approx(0.256)


def test_published_example_thin_lens_u50_v75():
    """A textbook conjugate: object 50 cm and image 75 cm from the lens -> f = 30 cm, 1.5 times magnified."""
    p = go(sensor_mm=(8.8, 6.6), magnification=1.5, working_distance_mm=500.0)["paraxial"]
    assert p["focal_mm"] == pytest.approx(300.0) and p["image_distance_mm"] == pytest.approx(750.0)


def test_published_rule_national_instruments_two_pixels():
    """'Calculating Camera Sensor Resolution ...': 100 mm field, 1 mm feature -> 200 pixels; 500 x 600 mm, 2 mm -> 500 x 600."""
    assert "at least 200 x" in why(go(sensor_mm=(6.4, 4.8), field_mm=100.0, working_distance_mm=500.0, detail_mm=1.0),
                                   "pixels_per_detail")["text"]
    q = why(go(sensor_mm=(6.0, 5.0), field_mm=(600.0, 500.0), working_distance_mm=2000.0, detail_mm=2.0), "pixels_per_detail")
    assert q["status"] == "unknown" and "at least 600 x 500 pixels" in q["text"]


def test_front_distance_range_holds_a_published_lens():
    """Close-up ring article: a 12 mm lens gives 0.111x at 100 mm; a principal plane 20 mm behind the front explains it."""
    lo, hi = go(sensor_mm=(7.2, 5.4), magnification=0.111, working_distance_mm=100.0)["paraxial"]["focal_range_mm"]
    assert lo < 12.0 < hi


@pytest.mark.parametrize("f,field_half", [(23.4, 50.0), (50.0, 20.0), (75.0, 30.0)])
def test_a_traced_doublet_of_the_computed_focal_length_puts_the_edge_on_the_sensor_edge(f, field_half):
    r = go(sensor_mm=(8.4, 7.0), field_mm=2 * field_half, focal_mm=f, distance_from="principal_plane")
    p = r["paraxial"]
    unit = RT.example_system("doublet")
    k = f / RT.paraxial_trace(unit)["efl"]
    surf = []
    for s, n in zip(unit["surfaces"], ((1.5168, 64.17), (1.6477, 33.85), 1.0)):
        surf.append({"R": s["R"] * k, "t": None if n == 1.0 else s["t"] * k, "n": n, "ap": 2.0 * k})
    lens = RT.lens_system(surf, stop=0)
    para = RT.paraxial_trace(lens)
    assert para["efl"] == pytest.approx(f, rel=1e-9)
    lens = RT.lens_system(surf, stop=0, object_mm=p["working_distance_mm"] - para["pp_front"], field=field_half)
    para = RT.paraxial_trace(lens)
    assert abs(para["magnification"]) == pytest.approx(p["magnification"], rel=1e-9)
    assert para["image_mm"] - para["pp_rear"] == pytest.approx(p["image_distance_mm"], rel=1e-9)
    assert abs(RT.chief_ray(lens)["image_y"]) == pytest.approx(4.2, rel=0.01)


def test_same_numbers_as_the_existing_ops():
    r = go(**CAMERA, field_mm=100.0, working_distance_mm=300.0, f_number=4.0, detail_mm=0.1)
    p = r["paraxial"]
    b = optscene.optical_budget(focal_mm=p["focal_mm"], working_distance_mm=300.0, f_number=4.0, pixel_um=3.45)
    assert p["depth_of_field_mm"] == pytest.approx(b["dof_geometric_um"] * 1e-3)
    assert p["resolution_object_mm"] == pytest.approx(b["limit_um"] * 1e-3)
    g = visiondesign.system_geometry(p["focal_mm"], 300.0, 3.45, 2448, 2048)
    assert p["field_mm"] == pytest.approx([g["fov_w_mm"], g["fov_h_mm"]])


def test_edge_contrast_is_the_defocused_pupil_of_optics():
    n, lam, depth, m = 8.0, 0.55, 6.0, 0.2
    assert L._edge_contrast(80.0, n, lam, 1e-9, m) == pytest.approx(L._contrast(80.0, n, lam), abs=1e-6)
    y, x = np.mgrid[-1:1:129j, -1:1:129j]
    waves = optics.defocus_from_shift(0.5 * depth * m * m * 1e3, lam, n)
    psf = optics.pupil_psf((x * x + y * y <= 1.0).astype(float), defocus_waves=waves, wavelength_um=lam, f_number=n)
    psf = psf["psf"] if isinstance(psf, dict) else psf
    pitch = lam * n / 4.0                                              # oversample=4
    k = np.arange(psf.shape[1]) - psf.shape[1] // 2
    for freq in (15.0, 30.0, 45.0):
        direct = abs((psf.sum(axis=0) * np.exp(-2j * np.pi * freq * 1e-3 * k * pitch)).sum()) / psf.sum()
        assert L._edge_contrast(freq, n, lam, depth, m) == pytest.approx(direct, abs=0.03)


# ---- limits --------------------------------------------------------------------------------------------------------
def test_one_to_one_is_two_focal_lengths_and_a_macro_lens():
    r = go(**CAMERA, magnification=1.0, working_distance_mm=100.0)
    assert r["paraxial"]["focal_mm"] == pytest.approx(50.0) and r["paraxial"]["image_distance_mm"] == pytest.approx(100.0)
    assert r["paraxial"]["working_f_number"] == pytest.approx(2 * r["paraxial"]["f_number"])
    assert r["verdict"] == "special_stock_lens" and r["stock"]["ordered_by"] == "magnification" and "macro" in r["summary"]


def test_very_far_object():
    r = go(**CAMERA, field_mm=(20000.0, 15000.0), working_distance_mm=50000.0)
    p = r["paraxial"]
    assert p["focal_mm"] == pytest.approx(p["image_distance_mm"], rel=1e-3)
    assert p["depth_of_field_mm"] is None and p["depth_far_mm"] is None and p["depth_near_mm"] > 0
    assert r["verdict"].startswith("stock_lens")


def test_very_small_sensor_and_pixel_below_the_diffraction_spot():
    r = go(sensor_px=(1280, 960), pixel_um=1.12, field_mm=50.0, working_distance_mm=100.0, f_number=5.6)
    assert r["paraxial"]["limited_by"] == "diffraction" and r["paraxial"]["airy_over_pixel"] > 2
    q = why(r, "diffraction_against_pixel")
    assert q["status"] == "attention" and "more pixels would not help" in q["text"]
    assert "focal length" not in r["summary"] or r["verdict"] == "special_stock_lens"


def test_too_few_pixels_is_no_question_of_the_lens():
    r = go(**CAMERA, field_mm=1000.0, working_distance_mm=1000.0, detail_mm=0.1)
    assert r["verdict"] == "change_requirements" and r["design_needed"] is False and r["stock"]["recommended"] is None
    assert "20000 x" in why(r, "pixels_per_detail")["text"]


def test_depth_against_detail():
    asked = dict(sensor_px=(4096, 3000), pixel_um=3.45, field_mm=(40.0, 30.0), working_distance_mm=150.0, detail_mm=0.02)
    assert go(**asked, depth_mm=5.0)["verdict"].startswith("stock_lens")          # hard, but a perfect lens can
    r = go(**asked, depth_mm=30.0)
    q = why(r, "depth_against_detail")
    assert r["verdict"] == "change_requirements" and q["status"] == "impossible" and q["value"] < 0.1
    again = float(q["text"].split("Accept a depth of about ")[1].split(" mm")[0])   # following the advice helps
    assert go(**asked, depth_mm=again)["verdict"] != "change_requirements"


def test_a_detail_below_the_wavelength_limit():
    r = go(sensor_px=(2448, 2048), pixel_um=3.45, magnification=50.0, working_distance_mm=5.0, detail_mm=0.0001)
    assert r["verdict"] == "change_requirements" and why(r, "diffraction")["status"] == "impossible"


@pytest.mark.parametrize("band,verdict", [((400.0, 700.0), "stock_lens"), (850.0, "stock_lens"), (365.0, "special_stock_lens"),
                                          ((900.0, 1700.0), "special_stock_lens"), (10000.0, "cannot_tell")])
def test_wavelength_classes(band, verdict):
    r = go(sensor_mm=(8.8, 6.6), field_mm=100.0, focal_mm=25.0, wavelength_nm=band)
    assert r["verdict"] == verdict
    assert r["design_needed"] is (None if verdict == "cannot_tell" else False)


def test_special_needs_telecentric_large_sensor_and_both():
    base = dict(field_mm=60.0, working_distance_mm=200.0)
    r = go(sensor_mm=(8.8, 6.6), telecentric=True, **base)
    assert r["verdict"] == "special_stock_lens" and r["stock"]["focal_lengths"] == [] and "telecentric" in r["summary"]
    assert why(r, "telecentric")["value"] == pytest.approx(75.0)
    # catalogues hold telecentric lenses for the 35 mm format, but none as wide as half a metre
    assert go(sensor_mm=(36.0, 24.0), telecentric=True, **base)["verdict"] == "special_stock_lens"
    r = go(sensor_mm=(36.0, 24.0), telecentric=True, field_mm=500.0, working_distance_mm=800.0)
    assert why(r, "telecentric_field")["status"] == "outside"
    assert r["verdict"] == "custom_design_likely" and r["design_needed"] is True
    ops = [s["op"] for s in r["next_steps"]]
    assert {"example_system", "optimize_lens", "lens_global_search"} <= set(ops)


def test_length_and_mount():
    base = dict(**CAMERA, field_mm=100.0, working_distance_mm=300.0)
    assert why(go(**base, max_length_mm=340.0), "length")["status"] == "ok"
    assert why(go(**base, max_length_mm=310.0, mount="C"), "length")["status"] == "impossible"
    r = go(**base, max_length_mm=318.5, mount="C-mount")
    assert why(r, "length")["status"] == "outside" and r["verdict"] == "custom_design_likely"
    assert why(go(**base, mount="M12"), "mount")["status"] == "special"


# ---- consistent, contradictory, missing, wrong -----------------------------------------------------------------------
def test_more_values_than_needed_are_fine_when_they_agree():
    r = go(sensor_mm=(8.4456, 7.0656), sensor_px=(2448, 2048), pixel_um=3.45, sensor_format='2/3"', field_mm=100.0,
           magnification=0.084456, working_distance_mm=321.0, focal_mm=25.0)
    assert r["paraxial"]["magnification"] == pytest.approx(0.084456) and r["verdict"] == "stock_lens"
    assert r["stock"]["recommended"]["focal_mm"] == 25.0


def test_a_given_lens_a_little_too_long_for_the_distance():
    r = go(**CAMERA, field_mm=100.0, working_distance_mm=300.0, focal_mm=25.0)
    rec = r["stock"]["recommended"]
    assert r["verdict"] == "stock_lens_other_distance" and rec["within_uncertainty"] is True
    assert r["requirements"]["working_distance_mm"] == 300.0 and rec["move_mm"] == pytest.approx(21.0, abs=0.1)
    # counted from the principal plane there is no such room: the two values exclude each other
    with pytest.raises(ValueError, match="contradict field_mm"):
        go(**CAMERA, field_mm=100.0, working_distance_mm=300.0, focal_mm=25.0, distance_from="principal_plane")


def test_the_format_names_are_those_of_the_table():
    names = {k.rstrip('"') for k in optscene._FORMATS}
    assert set(L.SENSOR_FORMATS) == names
    for name in L.SENSOR_FORMATS:
        for text in (name, name + '"', name + " inch"):
            r = go(sensor_format=text, field_mm=100.0, working_distance_mm=300.0)
            table = {k.rstrip('"'): v for k, v in optscene._FORMATS.items()}[name]
            # Python 3.12 rounds sum() another way: 43.300000000000004 for the 43.3 of the table
            assert r["paraxial"]["image_circle_mm"] == pytest.approx(table, rel=1e-12)


def test_a_client_can_send_the_format_and_pairs_through_mcp(tmp_path):
    pytest.importorskip("fullseye.mcp.server")
    from fullseye.mcp import server
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.opworker import close_worker
    try:
        call = dict(sensor_format="2/3", sensor_px=[2448, 2048], field_mm=[100, 60], working_distance_mm=300, detail_mm=0.1,
                    wavelength_nm=[400, 700], mount="C")
        r = server.call_tool("fullseye_pipeline", {"stages": [{"op": "lens_design_start", "params": call}]},
                             Catalog.load(), HandleStore(thumb_dir=str(tmp_path)))
        assert not r["isError"], r["content"][0]["text"]
        assert "stock_lens" in json.dumps(r["structuredContent"])
    finally:
        close_worker()


def test_field_from_detail_and_from_focal_length():
    r = go(**CAMERA, detail_mm=0.1, pixels_per_detail=4, working_distance_mm=300.0)
    assert r["paraxial"]["magnification"] == pytest.approx(4 * 3.45e-3 / 0.1)
    assert why(r, "pixels_per_detail")["status"] == "ok"
    assert r["verdict"] == "stock_lens" and r["stock"]["recommended"]["focal_mm"] == 50.0    # shows the detail, no field asked
    assert r["stock"]["recommended"]["pixels_per_detail"] >= 4
    r = go(**CAMERA, focal_mm=25.0, working_distance_mm=275.0)
    assert r["paraxial"]["magnification"] == pytest.approx(0.1)


GOOD = dict(sensor_mm=(8.8, 6.6), field_mm=100.0, working_distance_mm=300.0)


@pytest.mark.parametrize("change,words", [
    (dict(sensor_mm=None), ("sensor size is missing", "sensor_mm", "sensor_format")),
    (dict(sensor_mm=None, sensor_px=(2448, 2048)), ("sensor_px alone", "pixel_um")),
    (dict(field_mm=None), ("missing", "field_mm")),
    (dict(working_distance_mm=None), ("missing", "working_distance_mm")),
    (dict(field_mm=None, working_distance_mm=None), ("field_mm", "working_distance_mm")),
    (dict(focal_mm=50.0), ("focal_mm 50", "working_distance_mm 300", "contradict field_mm", "drop")),
    (dict(focal_mm=300.0), ("focal_mm", "working_distance_mm", "contradict")),
    (dict(magnification=0.5), ("magnification", "field_mm", "contradict")),
    (dict(sensor_px=(2448, 2048), pixel_um=5.0), ("sensor_mm", "contradicts", "pixel_um")),
    (dict(sensor_px=(2048, 2448)), ("sensor_mm and sensor_px contradict",)),
    (dict(sensor_format="1/2"), ("sensor_format", "drop")),
    (dict(sensor_mm=None, sensor_format="7/8"), ("7/8", "sensor_mm")),
    (dict(pixel_um=4.4, f_number=1.4, depth_mm=80.0), ("f_number 1.4", "depth_mm 80", "contradict")),
    (dict(depth_mm=700.0), ("depth_mm", "working_distance_mm")),
    (dict(max_length_mm=250.0), ("max_length_mm", "working distance")),
    (dict(detail_mm=150.0), ("detail_mm", "field_mm")),
    (dict(wavelength_nm=0.55), ("wavelength_nm", "nanometres")),
    (dict(pixel_um=0.00345), ("pixel_um", "micrometres")),
    (dict(wavelength_nm=(700.0, 400.0)), ("shortest",)),
    (dict(pixels_per_detail=1.0), ("at least 2",)),
    (dict(mount="PL"), ("mount", "C")),
    (dict(distance_from="flange"), ("distance_from",)),
    (dict(telecentric="yes"), ("telecentric",)),
])
def test_refusals_name_the_values_and_the_way_out(change, words):
    with pytest.raises(ValueError) as e:
        L.lens_design_start(**{**GOOD, **change})
    for w in ("lens_design_start",) + words:
        assert w in str(e.value), (w, str(e.value))


@pytest.mark.parametrize("name", ["working_distance_mm", "field_mm", "focal_mm", "magnification", "detail_mm", "depth_mm",
                                  "f_number", "pixel_um", "wavelength_nm", "max_length_mm", "pixels_per_detail"])
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, 0.0, "50", True, 1j])
def test_bad_numbers_are_refused_by_name(name, bad):
    with pytest.raises(ValueError, match=name):
        L.lens_design_start(**{**GOOD, name: bad})


@pytest.mark.parametrize("name", ["sensor_mm", "sensor_px", "field_mm"])
@pytest.mark.parametrize("bad", [(1.0, float("nan")), (1.0, -2.0), (1.0, 2.0, 3.0), ("8", "6")])
def test_bad_pairs_are_refused_by_name(name, bad):
    with pytest.raises(ValueError, match=name):
        L.lens_design_start(**{**GOOD, name: bad})


# ---- the way on ----------------------------------------------------------------------------------------------------
def test_next_steps_name_ops_that_exist_and_run():
    seen = set()
    for kw in (dict(**CAMERA, field_mm=100.0, working_distance_mm=300.0, detail_mm=0.1),
               dict(**CAMERA, magnification=1.0, working_distance_mm=100.0)):
        for s in go(**kw)["next_steps"]:
            if s["op"] is None:
                continue
            assert s["op"] in opsoptics.OPSOPTICS
            if s["args"] is not None:
                opsoptics.get(s["op"])(**s["args"])
                seen.add(s["op"])
    assert {"optical_budget", "illumination_design", "example_system"} <= seen


def test_stock_rows_agree_with_the_thin_lens():
    r = go(**CAMERA, field_mm=100.0, working_distance_mm=300.0, detail_mm=0.1)
    rows = r["stock"]["focal_lengths"]
    assert [q["focal_mm"] for q in rows] == [12.0, 16.0, 25.0, 35.0]
    for q in rows:
        t = optics.thin_lens(q["focal_mm"], q["for_this_field"]["working_distance_mm"])
        assert abs(t["magnification"]) == pytest.approx(r["paraxial"]["magnification"])
    assert rows[1]["at_this_distance"]["whole_field_visible"] and not rows[1]["at_this_distance"]["detail_sampled"]
    assert not rows[2]["at_this_distance"]["whole_field_visible"]
    rec = r["stock"]["recommended"]
    assert r["verdict"] == "stock_lens_other_distance" and rec["focal_mm"] == 25.0
    assert rec["working_distance_mm"] == pytest.approx(25.0 * (1 + 1 / r["paraxial"]["magnification"]))
    assert rec["within_uncertainty"] is True


# ---- review of 2026-12-25: confident wrong verdicts ----------------------------------------------------------------
@pytest.mark.parametrize("kw", [
    dict(**CAMERA, magnification=1.0, working_distance_mm=65.0, telecentric=True),                 # 1x telecentric, C-mount
    dict(**CAMERA, magnification=4.0, working_distance_mm=65.0, telecentric=True),
    dict(sensor_px=(16384, 1), pixel_um=5.0, magnification=1.0, working_distance_mm=200.0),        # line-scan close-up
    dict(sensor_px=(8192, 1), pixel_um=7.0, field_mm=400.0, working_distance_mm=1000.0)])          # line scan, 125 mm
def test_one_class_of_lenses_is_not_counted_as_two_special_needs(kw):
    r = go(**kw)
    assert r["verdict"] == "special_stock_lens" and r["design_needed"] is False


@pytest.mark.parametrize("kw,check", [
    (dict(**CAMERA, field_mm=100.0, working_distance_mm=0.3), "field_angle"),                      # metres for mm
    (dict(**CAMERA, field_mm=100.0, working_distance_mm=300000.0), "focal_length"),                # micrometres for mm
    (dict(**CAMERA, field_mm=0.1, working_distance_mm=300.0), "focal_length"),
    (dict(sensor_px=(4096, 3000), pixel_um=3.45, field_mm=1000.0, working_distance_mm=287.0), "field_angle"),   # 130 deg
    (dict(**CAMERA, magnification=0.5, working_distance_mm=3000.0), "focal_length"),               # 1 m macro lens
    (dict(**CAMERA, magnification=0.5, working_distance_mm=3.0), "field_angle"),
    (dict(**CAMERA, field_mm=1000.0, working_distance_mm=1500.0, telecentric=True), "telecentric_field"),
    (dict(sensor_px=(4000, 3000), pixel_um=1.2, magnification=5.0, working_distance_mm=34.0, detail_mm=0.0005), "diffraction"),
    (dict(**CAMERA, field_mm=100.0, working_distance_mm=321.0, f_number=0.5), "f_number")])
def test_no_usual_lens_is_promised_where_none_exists(kw, check):
    r = go(**kw)
    assert r["verdict"] == "custom_design_likely" and why(r, check)["status"] == "outside"
    assert why(r, check)["text"] in r["summary"]


def test_the_widest_lens_of_the_cited_series_is_ordinary():
    """3.5 mm on a 2/3 inch sensor spans 115 degrees and is in the catalogue series behind the 3.5 .. 100 mm range."""
    assert go(sensor_mm=(8.8, 6.6), focal_mm=3.5, working_distance_mm=500.0)["verdict"] == "stock_lens"


def test_a_given_stop_that_hides_the_detail_is_refused_as_a_requirement():
    kw = dict(sensor_px=(4000, 3000), pixel_um=1.5, field_mm=60.0, working_distance_mm=300.0, detail_mm=0.031)
    r = go(**kw, f_number=16.0)                                       # cutoff 103 line pairs/mm, the detail has 161
    assert r["verdict"] == "change_requirements" and "Open the lens" in r["summary"]
    assert not r["summary"].startswith("No lens can") and r["next_steps"]
    assert go(**kw, f_number=4.0)["verdict"].startswith("stock_lens")


def test_lines_of_300_nm_are_visible_to_a_dry_objective():
    """Line pair 0.6 um at 550 nm needs NA 0.46 (cutoff 2 NA / wavelength); 0.95 is sold, so it is not impossible."""
    r = go(**CAMERA, magnification=50.0, working_distance_mm=5.0, detail_mm=0.0003)
    assert r["verdict"] == "special_stock_lens" and "f/" not in r["summary"].split("Note")[0]


def test_the_recommended_lens_respects_the_length_limit():
    kw = dict(**CAMERA, field_mm=100.0, working_distance_mm=300.0, detail_mm=0.1)
    assert go(**kw)["stock"]["recommended"]["focal_mm"] == 25.0       # 25 mm needs 348 mm from object to sensor
    rec = go(**kw, max_length_mm=330.0)["stock"]["recommended"]
    m = rec["magnification"]
    assert rec["focal_mm"] == 16.0 and rec["focal_mm"] * (2 + m + 1 / m) <= 330.0


def test_too_few_pixels_names_the_way_out_that_exists():
    r = go(**CAMERA, field_mm=(80.0, 100.0), working_distance_mm=300.0, detail_mm=0.09)
    assert r["verdict"] == "change_requirements" and "Turn the camera by 90 degrees" in r["summary"]
    turned = dict(sensor_px=(2048, 2448), pixel_um=3.45)
    assert go(**turned, field_mm=(80.0, 100.0), working_distance_mm=300.0, detail_mm=0.09)["verdict"].startswith("stock_lens")
    r = go(**CAMERA, focal_mm=12.0, working_distance_mm=1000.0, detail_mm=0.2)       # no field was asked
    assert not r["summary"].startswith("No lens can") and "focal length of about 33.35 mm" in r["summary"]
    assert go(**CAMERA, focal_mm=33.4, working_distance_mm=1000.0, detail_mm=0.2)["verdict"] == "stock_lens"


def test_missing_depth_and_own_limits_are_said():
    r = go(**CAMERA, field_mm=30.0, working_distance_mm=150.0, depth_mm=100.0)
    assert "100 mm of depth are asked" in r["summary"] and r["verdict"] == "change_requirements"
    assert "rule of this function" in why(go(**CAMERA, magnification=1.0, working_distance_mm=100.0), "magnification")["text"]
    r = go(sensor_px=(4096, 3000), pixel_um=3.45, field_mm=40.0, working_distance_mm=150.0, detail_mm=0.02, depth_mm=30.0)
    assert "0.1 contrast is a rule of this function" in why(r, "depth_against_detail")["text"]


def test_full_frame_on_m42_is_no_mount_problem():
    r = go(sensor_mm=(36.0, 24.0), field_mm=360.0, working_distance_mm=600.0, mount="M42")
    assert not [q for q in r["reasons"] if q["check"] == "mount"]


def test_a_depth_out_of_reach_is_never_a_stock_lens():
    base = dict(**CAMERA, field_mm=30.0, working_distance_mm=150.0)
    for kw in (dict(depth_mm=100.0), dict(depth_mm=100.0, detail_mm=0.1)):
        r = go(**base, **kw)
        assert r["verdict"] == "change_requirements" and r["stock"]["recommended"] is None
        for words in ("several pictures", "smaller magnification", "f/22", "telecentric lens does not add depth"):
            assert words in r["summary"]
    advice = float(go(**base, depth_mm=100.0)["summary"].split("smaller magnification (about ")[1].split("x")[0])
    small = go(**CAMERA, magnification=advice, working_distance_mm=1000.0, depth_mm=100.0)    # following it works
    assert small["verdict"] == "stock_lens" and small["paraxial"]["depth_of_field_mm"] >= 100.0
    near = go(**base, depth_mm=2.0)                                   # reached at f/22, though diffraction softens it
    assert near["verdict"] == "stock_lens" and near["paraxial"]["depth_of_field_mm"] >= 2.0
    r = go(sensor_mm=(8.8, 6.6), field_mm=100.0, working_distance_mm=300.0, depth_mm=20.0)    # nothing to judge it by
    assert r["verdict"] == "cannot_tell" and r["design_needed"] is None and "give detail_mm" in r["summary"]


@pytest.mark.parametrize("band", [365.0, 1550.0])
def test_close_up_in_ultraviolet_or_infrared_looks_for_a_stock_lens_first(band):
    r = go(**CAMERA, magnification=1.0, working_distance_mm=100.0, wavelength_nm=band)
    assert r["verdict"] == "special_stock_lens" and "macro lens made for this light" in r["summary"]
    assert "rule of this function" in why(r, "wavelength_close_up")["text"]


def test_every_rule_has_a_unit_and_a_reason():
    assert len(L.RULES) >= 16
    assert [k for k, (v, unit, reason) in L.RULES.items() if not (v > 0 and unit and len(reason) > 20)] == []


@pytest.mark.parametrize("band", [365.0, 1550.0])
@pytest.mark.parametrize("m", [0.2, 1.0])
def test_telecentric_in_ultraviolet_or_infrared_looks_for_a_stock_lens_first(band, m):
    kw = dict(**CAMERA, magnification=m, working_distance_mm=100.0, telecentric=True, wavelength_nm=band)
    r = go(**kw)
    assert r["verdict"] == "special_stock_lens" and "a telecentric lens made for this light" in r["summary"]
    text = why(r, "wavelength_telecentric")["text"]
    assert "design only if none fits" in text and "rule of this function" in text
    assert go(**{**kw, "magnification": 0.01, "working_distance_mm": 1500.0})["verdict"] == "custom_design_likely"   # 1.1 m field
