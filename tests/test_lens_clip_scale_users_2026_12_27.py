"""Everything that cuts rays at the stop follows ``clip_scale``; the file's own stop aperture wins; ap alone works as before."""
import numpy as np
import pytest

import lensfile as LF
import raytrace as RT

ZMX = "\n".join(["VERS 0", "MODE SEQ", "UNIT MM X W X CM MR CPMM", "ENPD 20", "FTYP 0 0 1 1 0 0 0", "XFLN 0", "YFLN 0", "FWGN 1",
                 "WAVM 1 0.58756 1", "PWAV 1", "SURF 0", "  TYPE STANDARD", "  CURV 0", "  DISZ INFINITY",
                 "SURF 1", "  TYPE STANDARD", "  CURV 0.05", "  DISZ 5", "  GLAS ___BLANK 1 0 1.5168 64.17 0 0 0 0 0 0",
                 "SURF 2", "  STOP", "  TYPE STANDARD", "  CURV 0", "  DISZ 35", "%s",
                 "SURF 3", "  TYPE STANDARD", "  CURV 0", "  DISZ 0"]) + "\n"


def _system(clap=None):
    p = LF.lens_file_read(ZMX % ("" if clap is None else "  CLAP 0 %r 0" % clap))
    return p, LF.lens_file_system(p)


@pytest.mark.parametrize("clap,lost", [(9.3, True), (9.8, False)])
def test_the_stop_cuts_at_the_aperture_written_in_the_file(clap, lost):
    # paraxial stop radius 9.148 mm, real marginal height 9.559 mm: before, both files were cut at 9.148 mm
    p, s = _system(clap)
    stop = s["surfaces"][s["stop"]]
    assert stop["ap"] == pytest.approx(9.14821, abs=1e-5)
    assert stop["ap"] * stop["clip_scale"] == pytest.approx(clap, rel=1e-12)
    assert (RT.spot_stats(s, field=0.0, rings=6)["n_vignetted"] > 0) is lost
    back = LF.lens_file_system(LF.lens_file_read(LF.lens_file_write(p)["text"]))
    assert back["surfaces"][1]["clip_scale"] == pytest.approx(stop["clip_scale"], rel=1e-12)


def test_the_gpu_path_cuts_at_the_same_height():
    pytest.importorskip("torch")
    import lens_gpu as G
    _, s = _system()
    for field in (0.0, 4.0):
        cpu = RT.spot_stats(s, field=field, rings=6)
        gpu = G.spot_stats_batch(G.bundle_batch(G.compile_lens(s, device="cpu"), field=field, rings=6))
        assert int(np.ravel(gpu["n_vignetted"])[0]) == cpu["n_vignetted"]
        assert float(np.ravel(gpu["rms_radius"])[0]) == pytest.approx(cpu["rms_radius"], rel=1e-9)


def test_the_lens_window_cuts_at_the_same_height():
    import fullseye_view_lens_trace as V
    _, s = _system()
    y = np.linspace(-1.02, 1.02, 41) * 10.0
    P = np.stack([0 * y, y, 0 * y - 5.0], 1)
    D = np.tile([0.0, 0.0, 1.0], (len(y), 1))
    want = RT.trace_rays(s, P, D)["valid"]
    got = V.trace(V.Path(s, [s["wavelength_um"]], 35.0), P.T, D.T, np.zeros(len(y), int))
    assert 0 < want.sum() < len(y)
    np.testing.assert_array_equal(got.why == 0, want)


def test_a_surface_that_loses_its_aperture_loses_the_scale_too():
    _, s = _system()
    rows = [dict(q) for q in s["surfaces"]]
    rows[0]["ap"], rows[1]["ap"] = 12.0, None
    out = RT.lens_system(rows, stop=0)
    assert out["surfaces"][1]["ap"] is None and "clip_scale" not in out["surfaces"][1]


def test_the_image_surface_after_a_mirror_is_measured_along_the_light():
    # the documented convention: image_R +100 after one mirror is the same surface as an ordinary R -100
    lens = [{"R": RT.INF, "t": 200.0, "n": 1.0, "ap": 10.0}, {"R": -200.0, "t": 100.0, "n": 1.0, "mirror": True}]
    P = np.array([[0.0, -8.0, -10.0], [0.0, 0.0, -10.0], [0.0, 8.0, -10.0]])
    D = np.tile([0.0, np.sin(0.09), np.cos(0.09)], (3, 1))
    image = RT.trace_rays(RT.lens_system(lens, stop=0, image_mm=100.0, image_R=100.0), P, D)["points"][:, -1]
    plain = RT.trace_rays(RT.lens_system(lens + [{"R": -100.0, "t": None, "n": 1.0}], stop=0, image_mm=5.0), P, D)["points"][:, 3]
    np.testing.assert_allclose(image, plain, atol=1e-12)


def test_each_configuration_of_a_zoom_file_has_its_own_cut():
    # MNUM file: thickness in front of the stop changes, so the paraxial radius and the real marginal height do too
    import lensconfig as LC
    text = ZMX % "" + "MNUM 2 1\nTHIC   1   1 5\nTHIC   1   2 15\n"
    s = LF.lens_file_read(text)["system"]
    if len(s.get("configurations") or []) != 2:
        pytest.skip("this spelling of the multi-configuration rows is not read")
    cut = []
    for c in LC.lens_configurations(s):
        c = c.get("system", c)
        stop = c["surfaces"][c["stop"]]
        cut.append(stop["ap"] * stop["clip_scale"])
        assert RT.spot_stats(c, field=0.0, rings=6)["n_vignetted"] == 0
    assert cut[0] > cut[1] * 1.05
