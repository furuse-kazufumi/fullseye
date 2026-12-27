# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 2. Truth: the overlap area of two circles (two thin stops in air), and 1 when nothing can vignette."""
import math
import numpy as np
import pytest
import lensimage as LI
import lensrender as LR
import raytrace as RT

INF = math.inf


def two_stops(gap=20.0, r=3.0, f=50.0):
    return RT.lens_system([{"R": INF, "t": gap, "n": 1.0, "ap": r}, {"f": f, "R": INF, "t": None, "n": 1.0, "ap": r}], stop=0)


def singlet(ap=3.0):
    return RT.lens_system([{"R": 50.0, "t": 3.0, "n": "N-BK7", "ap": ap}, {"R": -50.0, "t": None, "n": 1.0}], stop=0)


def overlap(d, r):
    return (2 * r * r * math.acos(d / (2 * r)) - 0.5 * d * math.sqrt(4 * r * r - d * d)) / (math.pi * r * r)


def test_vignetting_is_the_overlap_of_the_two_circles():
    s = two_stops()
    fields = [0.0, 1.0, 3.0, 5.0, 8.0]
    got = LI._relative_illumination(s, RT.paraxial_trace(s), fields, True)
    assert len(got) == len(fields) == 5
    for f, g in zip(fields, got):
        t = math.radians(f)
        assert g == pytest.approx(overlap(20.0 * math.tan(t), 3.0) * math.cos(t) ** 4, abs=0.02)


def test_unvignetted_lens_follows_cos4():
    s = singlet()
    img = LI.render_through_lens(np.ones((31, 31)), s, pixel_pitch_um=200.0, zones=1, illumination="traced")
    want = math.cos(math.atan(13 * 0.2 / RT.paraxial_trace(s)["efl"])) ** 4
    assert img[15, 2] / img[15, 15] == pytest.approx(want, abs=0.003)


def test_point_source_keeps_its_whole_pupil():
    s = singlet()
    geo = LR._geometry(s, 0.58756)
    for y in (0.0, 1.0, 20.0):
        q = LR._source_forward(s, geo, np.array([0.0, y, -1000.0]), 0.58756, 12)
        assert q["share"][q["valid"]].sum() == pytest.approx(1.0, abs=1e-12)


def test_bokeh_of_an_unvignetted_lens():
    b = LR.bokeh_shape(singlet(), (0.0, 0.5), 1.0, 300)
    assert b["vignetting_factor"] == pytest.approx(1.0, abs=1e-12)
    assert b["area_ratio"] == pytest.approx(1.0, abs=0.03)


def test_02_point_source_flux_of_a_clipped_pupil():
    """The light of a point through a lens whose rear element cuts the beam: solid angle of the rays that pass, summed over 40 000 equal pupil patches."""
    s = RT.lens_system([{"R": 30.0, "t": 3.0, "n": 1.5168, "ap": 7.7}, {"R": INF, "t": 15.0, "n": 1.0}, {"R": INF, "t": 6.0, "n": 1.0, "ap": 7.0},
                        {"R": 40.0, "t": 4.0, "n": 1.6, "ap": 8.4}, {"R": -60.0, "t": None, "n": 1.0}], stop=2)
    pos = np.array([0.0, 0.0, -80.0])
    q = LR._source_forward(s, LR._geometry(s, 0.58756), pos, 0.58756, 24)
    p = RT.paraxial_trace(s)
    k = np.arange(40000); rr = p["ep_radius"] * np.sqrt((k + 0.5) / len(k)); a = k * math.pi * (3 - math.sqrt(5))
    v = np.stack([rr * np.cos(a), rr * np.sin(a), np.full(len(k), p["ep_position"])], 1) - pos
    ok = RT.trace_rays(s, np.tile(pos, (len(k), 1)), v)["valid"]
    want = (ok * v[:, 2] / np.linalg.norm(v, axis=1) ** 3).mean() * math.pi * p["ep_radius"] ** 2
    assert q["omega_sr"] * q["share"][q["valid"]].sum() == pytest.approx(want, rel=0.02)


def test_02_gpu_clipped_transmission():
    pytest.importorskip("torch")
    import lens_gpu as LG
    r, g, f = 3.0, 20.0, 6.0
    s = RT.lens_system([{"R": INF, "t": g, "n": 1.0, "ap": r}, {"R": INF, "t": 1.0, "n": 1.0, "ap": r}, {"R": 50.0, "t": 3.0, "n": 1.5}, {"R": INF, "t": None, "n": 1.0}], stop=0)
    d = g * math.tan(math.radians(f))
    want = (2 * r * r * math.acos(d / (2 * r)) - 0.5 * d * math.sqrt(4 * r * r - d * d)) / (math.pi * r * r)
    got = LG.spectral_transmission(LG.compile_lens(s, device="cpu"), field=f, rings=12, fresnel=False)["valid_fraction"][0, 0]
    assert float(got) == pytest.approx(want, abs=0.015)
