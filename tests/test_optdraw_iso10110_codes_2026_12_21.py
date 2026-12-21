# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""単レンズの製作図の、ISO 10110 の残りの欄(2026-12-21)。

``6/``(-17、レーザ照射の損傷閾値)、面の質感(-8)、``13/``(-14、透過波面の変形)、書いていない公差の注記(-11)。
真値は公開の解説の書き方(``6/ Xth; λ; τ``、``P3 Rq … 上限/下限``、``13/ A(B/C) RMSx < D; λ = E``)を手で書いた文字列で、
図は**書いた SVG / DXF から読み戻して**採点する。どれも既定では書かない(前と同じ図)ことも見る。
"""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import optdraw as OD  # noqa: E402
import raytrace as RT  # noqa: E402


def _singlet():
    return RT.lens_system([{"R": 51.68, "t": 5.0, "n": "N-BK7", "ap": 12.5},
                           {"R": math.inf, "t": None, "n": 1.0}], stop=0)


def _texts(d):
    """DXF と SVG の両方から読み戻した文字(両方に同じ物がある事も確かめる)。"""
    dx = [e["text"] for e in OD.dxf_entities(OD.drawing_dxf(d))["entities"] if e["type"] == "text"]
    sv = [e["text"] for e in OD.svg_entities(OD.drawing_svg(d))["entities"] if e["type"] == "text"]
    return dx, sv


def _both(d, text):
    dx, sv = _texts(d)
    return dx.count(text), sv.count(text)


def test_laser_damage_writes_6_slash_on_both_surfaces_and_reads_back():
    d = OD.lens_element_drawing(_singlet(), trials=5,
                                laser_damage={"H_th": 10, "wavelength_nm": 1064, "pulse_ns": 10})
    assert _both(d, "6/ 10 J/cm²; λ = 1064 nm; τ = 10 ns") == (2, 2)
    assert _both(d, "6/ -") == (0, 0)
    cw = OD.lens_element_drawing(_singlet(), trials=5, laser_damage=({"E_th": 500, "wavelength_nm": 532}, None))
    assert _both(cw, "6/ 500 W/cm²; λ = 532 nm") == (1, 1)
    assert _both(cw, "6/ -") == (1, 1)                       # 第 2 面は指定なし
    line = OD.lens_element_drawing(_singlet(), trials=5, laser_damage={"F_th": 20, "wavelength_nm": 10600})
    assert _both(line, "6/ 20 W/cm; λ = 10600 nm") == (2, 2)


def test_dxf_writes_lambda_tau_and_squared_as_unicode_escapes():
    d = OD.lens_element_drawing(_singlet(), trials=5,
                                laser_damage={"H_th": 2.5, "wavelength_nm": 355, "pulse_ns": 5})
    raw = OD.drawing_dxf(d)
    raw.encode("ascii")                                       # DXF R12 は ASCII のまま
    assert "6/ 2.5 J/cm\\U+00B2; \\U+03BB = 355 nm; \\U+03C4 = 5 ns" in raw.splitlines()


def test_surface_texture_per_surface():
    d = OD.lens_element_drawing(_singlet(), trials=5,
                                surface_texture=("P3", {"grade": "P4", "rq_um": 0.002, "band_mm": (1.0, 0.0025)}))
    assert _both(d, "P3") == (1, 1)
    assert _both(d, "P4 Rq 0.002 1/0.0025") == (1, 1)
    assert d["values"]["iso_codes"]["texture"] == ["P3", "P4 Rq 0.002 1/0.0025"]


def test_wavefront_13_slash_in_the_material_column():
    d = OD.lens_element_drawing(_singlet(), trials=5,
                                wavefront={"A": None, "rms": ("t", 0.04), "wavelength_nm": 632.8})
    assert _both(d, "13/ - RMSt < 0.04; λ = 632.8 nm") == (1, 1)
    d2 = OD.lens_element_drawing(_singlet(), trials=5,
                                 wavefront={"A": 0.5, "B": 0.25, "C": 0.125, "wavelength_nm": 632.8})
    assert _both(d2, "13/ 0.5(0.25/0.125); λ = 632.8 nm") == (1, 1)


def test_general_note_names_iso_10110_11():
    d = OD.lens_element_drawing(_singlet(), trials=5, general_note=True)
    note = "6. UNLESS STATED: TOLERANCES PER ISO 10110-11, TEMPERATURE 20°C, DIMENSIONS IN mm"
    assert _both(d, note) == (1, 1)


def test_defaults_write_none_of_the_new_fields():
    d = OD.lens_element_drawing(_singlet(), trials=5)
    dx, sv = _texts(d)
    assert dx.count("6/ -") == 2 and sv.count("6/ -") == 2
    assert not any(t.startswith(("13/", "P1", "P2", "P3", "P4")) or "ISO 10110-11" in t for t in dx + sv)
    assert d["values"]["iso_codes"] == {"6/": ["6/ -", "6/ -"], "texture": [None, None], "13/": None,
                                        "general_note": False}


@pytest.mark.parametrize("kw", [
    {"laser_damage": {"H_th": 10, "wavelength_nm": 1064}},                      # パルスは幅が要る
    {"laser_damage": {"E_th": 10, "wavelength_nm": 1064, "pulse_ns": 5}},       # 連続光に幅は無い
    {"laser_damage": {"H_th": 10, "E_th": 1, "wavelength_nm": 1064, "pulse_ns": 5}},
    {"laser_damage": {"H_th": -1, "wavelength_nm": 1064, "pulse_ns": 5}},
    {"laser_damage": {"H_th": 10, "pulse_ns": 5}},
    {"laser_damage": "10 J/cm2"},
    {"surface_texture": "P5"},
    {"surface_texture": {"grade": "P3", "band_mm": (1.0, 0.0025)}},             # 帯だけで Rq が無い
    {"surface_texture": {"grade": "P3", "rq_um": 0.002, "band_mm": (0.0025, 1.0)}},
    {"surface_texture": ("P3",)},
    {"wavefront": {"A": None, "wavelength_nm": 632.8}},                          # 何も縛らない
    {"wavefront": {"A": 1, "C": 0.5, "wavelength_nm": 632.8}},                   # C は B と一緒
    {"wavefront": {"A": 1}},                                                     # 波長が要る
    {"wavefront": {"A": 1, "rms": ("x", 0.1), "wavelength_nm": 632.8}},
    {"general_note": "yes"},
])
def test_bad_codes_are_refused(kw):
    with pytest.raises(ValueError):
        OD.lens_element_drawing(_singlet(), trials=5, **kw)


def test_a_cemented_group_refuses_the_single_element_codes():
    with pytest.raises(ValueError, match="single-element"):
        OD.lens_element_drawing(RT.example_system("doublet"), surface_texture="P3")
