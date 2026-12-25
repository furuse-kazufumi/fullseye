"""Pins for what lens_file_drawing passes on and writes (review 078, R120_LENSDRAW-9)."""
import os
import struct
import zlib

import numpy as np
import pytest

import lensfile as LF
import lensfiledraw as L

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lensfile")


def _p(name):
    return os.path.join(DATA, name)


def test_a_small_spread_out_of_the_plane_is_reported():
    """M04: a threshold of 0.1 x the extent instead of 1e-6 hid a 0.05 mm spread in a 100 mm layout."""
    d = {"values": {"surfaces": [{"vertex": [0.0, 0.0, 0.0]}, {"vertex": [0.05, 0.0, 50.0]}],
                    "image_center": [0.0, 0.0, 100.0]}}
    assert L._out_of_plane(d, "yz") == pytest.approx(0.05)
    d["values"]["surfaces"][1]["vertex"][0] = 0.0
    assert L._out_of_plane(d, "yz") is None


def test_the_frame_polyline_grows_with_the_notes():
    """M06: the frame polyline was left at its old size while the frame grew."""
    d = L.lens_file_drawing(_p("cb_fold_two_axis.zmx"))["drawing"]
    fx0, fy0, fx1, fy1 = d["frame"]
    poly = [e for e in d["entities"] if e.get("tag") == "frame" and e["type"] == "polyline"]
    assert poly and all(min(q[1] for q in e["points"]) == pytest.approx(fy0) for e in poly)


def test_the_wavelength_index_reaches_the_system():
    """M08."""
    a = L.lens_file_drawing(_p("double_gauss_const.zmx"), wavelength_index=0)
    b = L.lens_file_drawing(_p("double_gauss_const.zmx"), wavelength_index=2)
    assert a["wavelength_um"] == pytest.approx(0.48613) and b["wavelength_um"] == pytest.approx(0.65627)
    assert a["system"]["wavelength_um"] == pytest.approx(0.48613)
    assert b["system"]["wavelength_um"] == pytest.approx(0.65627)


@pytest.mark.parametrize("name", ["lens.ZAR", "lens.Zar", "lens.ZOS"])
def test_an_archive_is_refused_in_any_case(name):
    """M13."""
    with pytest.raises(ValueError):
        L.lens_file_drawing(name)


def test_the_png_is_rgb_with_valid_chunks():
    """M14, M15: a wrong CRC or colour type 6 passed."""
    data = L._png_bytes(np.zeros((3, 4, 3), np.uint8))
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        tag, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        assert struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0] == zlib.crc32(tag + body) & 0xFFFFFFFF
        if tag == b"IHDR":
            w, h, depth, colour = struct.unpack(">IIBB", body[:10])
            assert (w, h, depth, colour) == (4, 3, 8, 2)
        pos += 12 + n


def test_the_dpi_reaches_the_raster(tmp_path):
    """M16."""
    pytest.importorskip("matplotlib")
    sizes = []
    for dpi in (60, 120):
        out = tmp_path / ("x%d.png" % dpi)
        L.lens_file_drawing(_p("triplet_const.zmx"), path=str(out), dpi=dpi)
        sizes.append(struct.unpack(">II", out.read_bytes()[16:24]))
    assert sizes[1][0] == pytest.approx(2 * sizes[0][0], abs=2)


def test_rays_and_scale_reach_the_drawing():
    """M17, M18."""
    rays = lambda r: sum(1 for e in r["drawing"]["entities"] if str(e.get("tag", "")).startswith("ray:"))
    assert rays(L.lens_file_drawing(_p("triplet_const.zmx"), rays=1)) < rays(L.lens_file_drawing(_p("triplet_const.zmx"), rays=3))
    assert L.lens_file_drawing(_p("cb_fold_two_axis.zmx"), scale=0.5)["drawing"]["scale"] == 0.5


def test_allow_partial_and_glass_dir_reach_the_reader(monkeypatch):
    """M19."""
    seen = {}
    real = LF.lens_file_read

    def spy(source, allow_partial=False, glass_dir=None):
        seen.update(allow_partial=allow_partial, glass_dir=glass_dir)
        return real(source, allow_partial=allow_partial, glass_dir=None)
    monkeypatch.setattr(LF, "lens_file_read", spy)
    L.lens_file_drawing(_p("triplet_const.zmx"), allow_partial=True, glass_dir="somewhere")
    assert seen == {"allow_partial": True, "glass_dir": "somewhere"}
