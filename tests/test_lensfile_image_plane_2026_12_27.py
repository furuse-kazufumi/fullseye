# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 6. Truth: the plane where two rays of the original trace really end (z of the traced points)."""
import math
import numpy as np
import pytest
import lensfile as LF
import raytrace as RT

INF = math.inf


def lens(t, image_mm, **last):
    return RT.lens_system([{"R": 60.0, "t": 5.0, "n": "N-BK7", "ap": 5.0}, dict({"R": -60.0, "t": t, "n": 1.0}, **last)],
                          stop=0, image_mm=image_mm)


def end_z(s):
    return RT.trace_rays(s, [[0, 1.0, -5.0], [0, 2.0, -5.0]], [[0, 0, 1.0]] * 2)["points"][:, -1, 2]


@pytest.mark.parametrize("t,img", [(50.0, 58.0), (50.0, 40.0), (None, 58.0), (50.0, None), (50.0, 50.0)])
def test_image_plane_survives(t, img):
    s = lens(t, img)
    q = LF.lens_file_read(LF.lens_file_write(system=s)["text"])["system"]
    assert end_z(q) == pytest.approx(end_z(s), abs=1e-12)
    assert end_z(s)[0] == pytest.approx(5.0 + (t if img is None else img))
    assert RT.spot_stats(q)["rms_radius"] == pytest.approx(RT.spot_stats(s)["rms_radius"], rel=1e-9)


def test_contradicting_solve_is_refused():
    s = lens(None, 58.0, solve={"kind": "paraxial_image"})
    assert s["surfaces"][-1]["t"] != 58.0
    with pytest.raises(ValueError, match="two image planes"):
        LF.lens_file_write(system=s)


def test_06_rounding_is_no_contradiction():
    s = RT.lens_system([{"R": 50.0, "t": 3.0, "n": 1.5, "ap": 3.0}, {"R": -50.0, "t": None, "n": 1.0, "solve": {"kind": "paraxial_image"}}], stop=0)
    im = np.nextafter(s["surfaces"][-1]["t"], INF)
    q = LF.lens_file_read(LF.lens_file_write(system=RT.lens_system([dict(x) for x in s["surfaces"]], stop=0, image_mm=float(im)))["text"])["system"]
    assert q["surfaces"][-1]["t"] == pytest.approx(im, abs=1e-12)


def test_06_image_plane_survives_over_a_template_file():
    def lens(img):
        return RT.lens_system([{"R": 60.0, "t": 5.0, "n": 1.5, "ap": 5.0}, {"R": -60.0, "t": 50.0, "n": 1.0}], stop=0, image_mm=img)
    p = LF.lens_file_read(LF.lens_file_write(system=lens(None))["text"])
    assert LF.lens_file_read(LF.lens_file_write(p, system=lens(58.0))["text"])["system"]["surfaces"][-1]["t"] == 58.0
