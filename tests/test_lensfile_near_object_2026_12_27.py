# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 3. Truth: where a real ray close to the axis, bent by hand with Snell's law, crosses the axis."""
import math
import pytest
import lensfile as LF
import raytrace as RT

INF = math.inf


def crossing(obj, R1, R2, t, n, h=1e-3):
    """Meridional ray from the axis point -obj through height h; plain Snell and circle geometry."""
    z, y, a = -obj, 0.0, math.atan2(h, obj)
    for vertex, R, n1, n2 in ((0.0, R1, 1.0, n), (t, R2, n, 1.0)):
        for _ in range(50):                                   # point on the circle by fixed-point iteration
            yy = y + (vertex + (R - math.copysign(math.sqrt(R * R - y * y), R)) - z) * math.tan(a)
            z, y = vertex + (R - math.copysign(math.sqrt(R * R - yy * yy), R)), yy
        nrm = -math.asin(y / R)                               # direction of the normal
        a = nrm + math.asin(n1 / n2 * math.sin(a - nrm))
    return z - y / math.tan(a) - t


@pytest.mark.parametrize("obj", [130.0, 200.0, 1000.0])
def test_image_distance_of_a_finite_object(obj):
    n = RT.refractive_index("N-BK7")
    s = RT.lens_system([{"R": 60.0, "t": 5.0, "n": "N-BK7", "ap": 5.0}, {"R": -60.0, "t": None, "n": 1.0}],
                       stop=0, object_mm=obj)
    q = LF.lens_file_read(LF.lens_file_write(system=s)["text"])["system"]
    assert q["surfaces"][-1]["t"] == pytest.approx(crossing(obj, 60.0, -60.0, 5.0, n), abs=1e-4)
    assert RT.spot_stats(q)["rms_radius"] == pytest.approx(RT.spot_stats(s)["rms_radius"], abs=1e-9)


def test_afocal_system_can_be_read_back():
    s = RT.lens_system([{"R": math.inf, "t": 5.0, "n": "N-BK7", "ap": 5.0}, {"R": math.inf, "t": None, "n": 1.0}], afocal=True)
    assert LF.lens_file_read(LF.lens_file_write(system=s)["text"])["system"]["afocal"] is True


def test_03_collimated_exit_is_refused_when_writing():
    s = RT.lens_system([{"R": INF, "t": 2.0, "n": 1.5, "ap": 3.0}, {"R": -20.0, "t": None, "n": 1.0}], stop=0, object_mm=40.0 - 2.0 / 1.5)
    assert math.isinf(RT.paraxial_trace(s)["image_mm"])
    with pytest.raises(ValueError, match="front focal plane"):
        LF.lens_file_write(system=s)
