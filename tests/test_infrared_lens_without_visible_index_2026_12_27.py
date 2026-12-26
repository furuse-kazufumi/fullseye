# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 17. Truth: the published index of ZnSe at 10.6 um, 2.4028, in the lensmaker's formula."""
import math
import pytest
import lensfile as LF
import optdraw as OD
import raytrace as RT


def lens(glass="ZNSE", wl=10.6, last=None):
    return RT.lens_system([{"R": 100.0, "t": 5.0, "n": glass, "ap": 5.0}, {"R": -100.0, "t": last, "n": 1.0}], stop=0, wavelength_um=wl)


def test_focal_length():
    n = 2.4028
    want = 1 / ((n - 1) * (2 / 100.0 - (n - 1) * 5.0 / (n * 100.0 ** 2)))
    assert RT.paraxial_trace(lens())["efl"] == pytest.approx(want, rel=2e-4)


def test_lens_file_round_trip():
    s = lens()
    q = LF.lens_file_read(LF.lens_file_write(system=s)["text"])["system"]
    assert q["surfaces"][0]["n_value"] == s["surfaces"][0]["n_value"]
    assert RT.spot_stats(q)["rms_radius"] == pytest.approx(RT.spot_stats(s)["rms_radius"], rel=1e-9)


def test_colour_is_undefined_but_not_the_rest():
    r = RT.seidel_coefficients(lens(), field=2.0)["total"]
    same = RT.seidel_coefficients(lens(RT.refractive_index("ZNSE", 10.6)), field=2.0)["total"]
    assert math.isnan(r["C_L"]) and math.isnan(r["C_T"])
    assert all(r[k] == pytest.approx(same[k], rel=1e-12) for k in ("S_I", "S_II", "S_III", "S_IV", "S_V"))


def test_drawing_has_no_abbe_number():
    assert math.isnan(OD._nd_vd("ZNSE")[1]) and OD._nd_vd(1.5)[1] == math.inf


def test_visible_glass_keeps_its_dispersion():
    assert lens("N-BK7", 0.58756)["surfaces"][0]["dn"] == RT.refractive_index("N-BK7", RT.WL_F) - RT.refractive_index("N-BK7", RT.WL_C)


def test_17_infrared_glass_of_a_users_catalogue(tmp_path):
    (tmp_path / "ir.agf").write_text("CC test\nNM IRG 2 000000 4.0 1000 0\nCD 15.0 0 1.0 0.2 0 0 0 0 0 0\nLD 2.0 14.0\n")
    text = "\n".join(["MODE SEQ", "UNIT MM X W X CM MR CPMM", "ENPD 10", "FTYP 0 0 1 1 0 0 0", "XFLN 0", "YFLN 0", "WAVM 1 10.6 1", "PWAV 1", "SURF 0", "  TYPE STANDARD",
                      "  DISZ INFINITY", "SURF 1", "  STOP", "  TYPE STANDARD", "  CURV 0.01 0 0 0 0 \"\"", "  DISZ 5", "  GLAS IRG 0 0 0 0", "SURF 2", "  TYPE STANDARD",
                      "  CURV 0 0 0 0 0 \"\"", "  DISZ 30", "SURF 3", "  TYPE STANDARD", "  DISZ 0"])
    p = LF.lens_file_read(text, glass_dir=str(tmp_path))
    n = math.sqrt(1 + 15.0 + 10.6 ** 2 / (10.6 ** 2 - 0.2))              # .agf formula 2 (Sellmeier 1) with K1 = 15, L1 = 0, K2 = 1, L2 = 0.2
    assert RT.paraxial_trace(p["system"])["efl"] == pytest.approx(100.0 / (n - 1), rel=1e-12)
    q = LF.lens_file_read(LF.lens_file_write(p, system=p["system"])["text"], glass_dir=str(tmp_path))
    assert q["system"]["surfaces"][0]["n_value"] == p["system"]["surfaces"][0]["n_value"]
    notes = p["report"]["notes"]
    assert len(notes) > 0 and any("not checked" in x for x in notes)
