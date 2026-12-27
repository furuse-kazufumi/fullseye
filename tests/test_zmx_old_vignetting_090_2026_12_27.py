"""R087 R03: older lens files write the vignetting factors as ZVDX / ZVDY / ZVCX / ZVCY / ZVAN.

They used to be listed as an unknown top-level setting and dropped, so the off-axis beam was traced
unvignetted. They now mean the same as VDXN / VDYN / VCXN / VCYN / VANN.
"""
import pytest

import lensfile as LF
import raytrace as RT


def _with(rows):
    lines = LF.ZMX_EXAMPLE.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("FWGN"))
    return "\n".join(lines[:i + 1] + rows + lines[i + 1:]) + "\n"


OLD = _with(["ZVDY 0 -0.1 -0.2", "ZVCY 0 0.1 0.3"])
NEW = _with(["VDYN 0 -0.1 -0.2 0 0 0 0 0 0 0 0 0", "VCYN 0 0.1 0.3 0 0 0 0 0 0 0 0 0"])


def _spot(text, field):
    s = LF.lens_file_system(LF.lens_file_read(text))
    return RT.spot_stats(s, field=field, rings=6)["rms_radius"]


def test_old_vignetting_rows_give_the_same_beam_as_the_new_ones():
    for f in (14.0, 20.0):
        assert _spot(OLD, f) == pytest.approx(_spot(NEW, f), rel=1e-12)
    assert _spot(OLD, 20.0) != pytest.approx(_spot(LF.ZMX_EXAMPLE, 20.0), rel=1e-3)   # the rows are not dropped


def test_old_vignetting_rows_are_counted_as_read_not_as_unknown():
    p = LF.lens_file_read(OLD)
    rep = p["report"]
    assert rep["read"].get("ZVDY") == 1 and rep["read"].get("ZVCY") == 1
    assert "ZVDY" not in repr(rep["ignored"]) and "ZVCY" not in repr(rep["ignored"])
    assert LF.lens_file_read(NEW)["system"]["vignetting"] == p["system"]["vignetting"]
