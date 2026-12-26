# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 4. Truth: the published N-BK7 Sellmeier formula plus the offset, evaluated here."""
import math
import pytest
import lensfile as LF
import raytrace as RT

B, C = (1.03961212, 0.231792344, 1.01046945), (0.00600069867, 0.0200179144, 103.560653)


def bk7(wl):
    return math.sqrt(1 + sum(b * wl ** 2 / (wl ** 2 - c) for b, c in zip(B, C)))


def lens(n, wl=0.58756):
    return RT.lens_system([{"R": 60.0, "t": 5.0, "n": n, "ap": 5.0}, {"R": -60.0, "t": None, "n": 1.0}], stop=0, wavelength_um=wl)


def back(s, p=None):
    return LF.lens_file_read(LF.lens_file_write(p, system=s)["text"])["system"]["surfaces"][0]


@pytest.mark.parametrize("dn", [0.002, -0.0003, 0.00002])
def test_offset_survives(dn):
    assert back(lens(RT._index_offset("N-BK7", dn)))["n_value"] == pytest.approx(bk7(0.58756) + dn, abs=1e-9)
    assert back(lens(RT._index_offset("N-BK7", dn), 0.48613))["n_value"] == pytest.approx(bk7(0.48613) + dn, abs=1e-4)


def test_other_constants_under_a_catalogue_name_survive():
    g = RT.sellmeier(1.2, 0.231792344, 1.01046945, 0.006, 0.02, 103.56, name="N-BK7")
    assert back(lens(g))["n_value"] == pytest.approx(g["nd"], abs=1e-9)


def test_refused_when_a_model_glass_would_be_wrong():
    with pytest.raises(ValueError, match="model"):
        LF.lens_file_write(system=lens(RT._index_offset("N-SF11", 0.0005), 0.48613))     # model off by 4e-4
    with pytest.raises(ValueError, match="model"):
        LF.lens_file_write(system=lens(RT._index_offset("N-BK7", 0.001), 1.55))          # model undefined


def test_edited_model_glass_replaces_the_one_of_the_file():
    p = LF.lens_file_read(LF.lens_file_write(system=lens((1.5168, 64.17)))["text"])
    assert back(lens((1.5171, 64.17)), p)["n"] == (1.5171, 64.17)
    assert back(lens((1.5168, 50.0)), p)["n"] == (1.5168, 50.0)


def test_offset_on_a_cauchy_glass():
    assert back(lens(RT._index_offset(RT.glass(1.6, 50.0), 0.001)))["n_value"] == pytest.approx(1.601, abs=1e-9)


def test_catalogue_glass_keeps_its_name():
    text = LF.lens_file_write(system=lens(RT.glass_catalog("N-BK7")))["text"]
    assert text == LF.lens_file_write(system=lens("N-BK7"))["text"] and "GLAS N-BK7 " in text


@pytest.mark.parametrize("wl", [0.48613, 1.0642])
def test_04_a_tiny_melt_offset_can_still_be_written(wl):
    def lens(dn):
        return RT.lens_system([{"R": 60.0, "t": 5.0, "n": RT._index_offset("N-SF11", dn), "ap": 5.0}, {"R": -60.0, "t": 50.0, "n": 1.0}], stop=0, wavelength_um=wl)
    s = lens(2e-5)
    q = LF.lens_file_read(LF.lens_file_write(system=s)["text"])["system"]
    assert abs(q["surfaces"][0]["n_value"] - s["surfaces"][0]["n_value"]) <= 1e-4
    with pytest.raises(ValueError, match="model"):
        LF.lens_file_write(system=lens(5e-4))


def test_altered_object_medium_survives():
    s = RT.lens_system([{"R": 60.0, "t": 5.0, "n": "N-SF11", "ap": 5.0}, {"R": -60.0, "t": 50.0, "n": 1.0}], stop=0,
                       object_mm=300.0, index_object=RT._index_offset("N-BK7", 0.002))
    q = LF.lens_file_read(LF.lens_file_write(system=s)["text"])["system"]
    assert RT.refractive_index(q["index_object"], 0.58756) == pytest.approx(bk7(0.58756) + 0.002, abs=1e-9)


def test_catalogue_constants_keep_the_name_in_the_infrared():
    g = RT.sellmeier(*B, C[0], C[1], C[2], name="N-BK7")
    assert "GLAS N-BK7 " in LF.lens_file_write(system=lens(g, 1.55))["text"]      # the catalogue constants: by name
