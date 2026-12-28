"""R087 ZMX-RIM: a stop behind a lens does not cut the outer ring of the declared beam.

The stop radius comes from the entrance-pupil diameter through the paraxial pupil. Behind a lens the real marginal
ray of that beam meets the stop farther out, so the outer ring was cut: a singlet with ENPD 20 gave a spot RMS of
0.235 mm with 91 of 127 rays when the stop was on its flat back, and 0.455 mm with all 127 when it was on the front.
"""
import pytest

import lensfile as LF
import raytrace as RT


def _singlet(stop_on, stop_curv=0.0, stop_clap=None):
    s = ["VERS 0", "MODE SEQ", "UNIT MM X W X CM MR CPMM", "ENPD 20", "FTYP 0 0 1 1 0 0 0", "XFLN 0", "YFLN 0", "FWGN 1",
         "WAVM 1 0.58756 1", "PWAV 1", "SURF 0", "  TYPE STANDARD", "  CURV 0", "  DISZ INFINITY"]
    s += ["SURF 1"] + (["  STOP"] if stop_on == 1 else []) + [
        "  TYPE STANDARD", "  CURV 0.05", "  DISZ 5", "  GLAS ___BLANK 1 0 1.5168 64.17 0 0 0 0 0 0"]
    s += ["SURF 2"] + (["  STOP"] if stop_on == 2 else []) + ["  TYPE STANDARD", "  CURV %r" % stop_curv, "  DISZ 35"]
    if stop_clap is not None:
        s += ["  CLAP 0 %r 0" % stop_clap]
    s += ["SURF 3", "  TYPE STANDARD", "  CURV 0", "  DISZ 0"]
    return "\n".join(s) + "\n"


def _read(text):
    pr = LF.lens_file_read(text)
    return pr, LF.lens_file_system(pr)


def _spot(system):
    return RT.spot_stats(system, field=0.0, rings=6)


def test_the_spot_is_the_same_wherever_the_stop_is():
    front = _spot(_read(_singlet(1))[1])
    _, back_sys = _read(_singlet(2))
    back = _spot(back_sys)
    assert front["n_vignetted"] == 0 and back["n_vignetted"] == 0 and back["n_rays"] == 127
    assert back["rms_radius"] == pytest.approx(front["rms_radius"], rel=1e-9)
    assert back["rms_radius"] == pytest.approx(0.454625, abs=2e-6)
    stop = back_sys["surfaces"][back_sys["stop"]]
    assert stop["ap"] == pytest.approx(9.14821, abs=1e-5)                 # the beam keeps its paraxial size
    assert stop["ap"] * stop["clip_scale"] == pytest.approx(9.55931, abs=1e-5)   # the stop cuts at the real marginal height


def test_the_reader_says_what_it_did():
    pr, _ = _read(_singlet(2))
    assert any("real marginal ray meets the stop" in n for n in pr["report"]["notes"])


def test_a_stop_with_its_own_aperture_in_the_file_is_not_widened():
    _, s = _read(_singlet(2, stop_clap=9.0))
    assert "clip_scale" not in s["surfaces"][s["stop"]]


def test_a_marginal_ray_that_misses_the_stop_widens_nothing_and_says_why():
    pr, s = _read(_singlet(2, stop_curv=1.0 / 9.3))                        # R 9.3 mm: the 9.56 mm ray misses the sphere
    assert "clip_scale" not in s["surfaces"][s["stop"]]
    assert any("does not reach the stop" in n for n in pr["report"]["notes"])


def test_writing_and_reading_back_keeps_the_beam_and_the_spot():
    pr, s = _read(_singlet(2))
    text = LF.lens_file_write(pr)
    text = text if isinstance(text, str) else text["text"]
    pr2, s2 = _read(text)
    assert pr2["aperture"]["type"] == "ENPD" and pr2["aperture"]["value"] == pytest.approx(20.0, rel=1e-12)
    assert s2["surfaces"][s2["stop"]]["clip_scale"] == pytest.approx(s["surfaces"][s["stop"]]["clip_scale"], rel=1e-12)
    assert _spot(s2)["rms_radius"] == pytest.approx(_spot(s)["rms_radius"], rel=1e-12)


def test_the_bundled_example_keeps_every_axial_ray():
    _, s = _read(LF.ZMX_EXAMPLE)
    assert _spot(s)["n_vignetted"] == 0


def test_a_lens_without_clip_scale_has_no_such_key_and_a_narrower_clip_is_refused():
    s = RT.lens_system([{"R": 20.0, "t": 5.0, "n": 1.5168}, {"R": RT.INF, "t": 35.0, "n": 1.0, "ap": 9.0}], stop=1)
    assert len(s["surfaces"]) == 2
    assert all("clip_scale" not in sf for sf in s["surfaces"])
    with pytest.raises(ValueError, match="clip_scale"):
        RT.lens_system([{"R": 20.0, "t": 5.0, "n": 1.5168}, {"R": RT.INF, "t": 35.0, "n": 1.0, "ap": 9.0, "clip_scale": 0.9}],
                       stop=1)
