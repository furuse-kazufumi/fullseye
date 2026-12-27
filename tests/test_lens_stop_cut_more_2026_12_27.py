"""The stop's cut after an optimisation, for a near object with an F-number, and for float by stop size with ray aiming on;
the active configuration of a zoom file after writing."""
import numpy as np
import pytest

import lensconfig as LC
import lensfile as LF
import lensmerit as LM
import lensopt as LO
import raytrace as RT


def _zmx(aperture, distance="INFINITY", raim=0, diam="", extra=""):
    lines = ["VERS 0", "MODE SEQ", "UNIT MM X W X CM MR CPMM", aperture, "RAIM 0 %d 1 1 0 0 0 0 0" % raim, "FTYP 0 0 1 1 0 0 0"
             if distance == "INFINITY" else "FTYP 1 0 1 1 0 0 0", "XFLN 0", "YFLN 0", "FWGN 1", "WAVM 1 0.58756 1", "PWAV 1",
             "SURF 0", "  TYPE STANDARD", "  CURV 0", "  DISZ " + distance,
             "SURF 1", "  TYPE STANDARD", "  CURV 0.05", "  DISZ 5", "  GLAS ___BLANK 1 0 1.5168 64.17 0 0 0 0 0 0",
             "SURF 2", "  STOP", "  TYPE STANDARD", "  CURV 0", "  DISZ 35"] + ([diam] if diam else []) + [
             "SURF 3", "  TYPE STANDARD", "  CURV 0", "  DISZ 0"]
    return "\n".join(lines) + "\n" + extra


def _read(*a, **k):
    p = LF.lens_file_read(_zmx(*a, **k))
    return p, LF.lens_file_system(p)


def _lost(s):
    return RT.spot_stats(s, field=0.0, rings=6)["n_vignetted"]


def _edge(s):
    """Height at the stop of the outermost ray of the axial beam, as a multiple of ap."""
    stop = s["surfaces"][s["stop"]]
    P, D, _, ok, _ = RT._launch_pupil(s, [0.0], [1.0], 0.0, RT.paraxial_trace(s), 1.0, None, s.get("aim", "paraxial"))
    assert ok.all()
    return abs(RT.trace_rays(s, P, D)["points"][0, s["stop"] + 1, 1]) / stop["ap"]


@pytest.mark.parametrize("optimize", [LO.optimize_lens, LM.optimize_lens_operands])
def test_the_cut_is_found_again_after_an_optimisation(optimize):
    s = LF.lens_file_system(LF.lens_file_read(None))
    assert _lost(s) == 0
    r = optimize(s)
    assert _lost(r["system"]) == 0                       # 36 of 127 before
    new = r["system"]["surfaces"][s["stop"]]["clip_scale"]
    assert new != s["surfaces"][s["stop"]]["clip_scale"]


def test_a_cut_from_the_file_is_kept_by_an_optimisation():
    s = LF.lens_file_system(LF.lens_file_read(None))
    rows = [dict(q) for q in s["surfaces"]]
    rows[s["stop"]]["clip_scale"] = 1.2                  # not the marginal height: an aperture of its own
    r = LM.optimize_lens_operands(dict(s, surfaces=rows))
    assert r["system"]["surfaces"][s["stop"]]["clip_scale"] == 1.2


def test_a_near_object_with_an_f_number_keeps_its_outer_ring():
    p, s = _read("FNUM 2.5 0", distance="80")
    stop = s["surfaces"][s["stop"]]
    assert stop["clip_scale"] > 1.0 and _lost(s) == 0
    del stop["clip_scale"]
    assert _lost(s) > 0                                  # as it was read before


@pytest.mark.parametrize("distance", ["INFINITY", "80"])
def test_float_by_stop_size_with_ray_aiming_fills_the_stop(distance):
    p, s = _read("FLOA", distance=distance, raim=2, diam="  DIAM 9 1 0 0 1 \"\"")
    stop = s["surfaces"][s["stop"]]
    assert stop["ap"] == 9.0 and "clip_scale" not in stop          # the stop keeps the size the file gives
    assert s["aim"] == "stop" and _lost(s) == 0
    assert _edge(s) == pytest.approx(1.0, abs=1e-10)
    assert _lost(dict(s, aim="paraxial")) > 0                      # the outer ring of the paraxial pupil misses the stop
    back = LF.lens_file_system(LF.lens_file_read(LF.lens_file_write(p)["text"]))
    assert back["aim"] == "stop" and back["surfaces"][s["stop"]]["ap"] == pytest.approx(9.0)


def test_float_by_stop_size_without_ray_aiming_is_unchanged():
    _, s = _read("FLOA", raim=0, diam="  DIAM 9 1 0 0 1 \"\"")
    assert s.get("aim", "paraxial") == "paraxial" and "clip_scale" not in s["surfaces"][s["stop"]]


@pytest.mark.parametrize("active", [1, 2])
def test_the_active_configuration_survives_writing(active):
    text = _zmx("ENPD 20", extra="MNUM 2 %d\nTHIC   1   1 5\nTHIC   1   2 15\n" % active)
    p = LF.lens_file_read(text)
    out = LF.lens_file_write(p)["text"]
    q = LF.lens_file_read(out)
    assert "MNUM 2 %d" % active in out and q["active_configuration"] == active - 1
    assert q["system"]["surfaces"][0]["t"] == p["system"]["surfaces"][0]["t"] == [5.0, 15.0][active - 1]

    def spots(z):
        return [RT.spot_stats(c.get("system", c), field=0.0)["rms_radius"] for c in LC.lens_configurations(z["system"])]
    np.testing.assert_allclose(spots(q), spots(p), rtol=1e-9)


@pytest.mark.parametrize("object_mm", [RT.INF, 130.0])
def test_a_lens_that_cuts_at_its_stop_is_the_same_after_writing(object_mm):
    # the reader lets the real beam through a stop without an aperture of its own, so the writer has to say that this one cuts
    s = RT.lens_system([{"R": 20.0, "t": 5.0, "n": 1.5168}, {"R": RT.INF, "t": 35.0, "n": 1.0, "ap": 9.0},
                        {"R": RT.INF, "t": None, "n": 1.0}], stop=1, object_mm=object_mm)
    a = RT.spot_stats(s, field=0.0, rings=6)
    assert a["n_vignetted"] > 0
    back = LF.lens_file_read(LF.lens_file_write(system=s)["text"])["system"]
    b = RT.spot_stats(back, field=0.0, rings=6)
    assert b["n_vignetted"] == a["n_vignetted"] and b["rms_radius"] == pytest.approx(a["rms_radius"], rel=1e-9)
