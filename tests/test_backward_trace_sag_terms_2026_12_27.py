# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 12. Truth: the same lens turned round (surfaces reversed, every sag negated) and traced forwards."""
import math
import numpy as np
import pytest
import lensmerit as LM
import lensrender as LR
import raytrace as RT

TERMS = [{}, {"asph": (1e-6,)}, {"a2": 1e-3}, {"odd": (0.0, 1e-4, 2e-5)}, {"zernike_sag": (1e-3, -5e-4)},
         {"a2": 5e-4, "odd": (1e-3,), "zernike_sag": (0.0, 1e-3), "k": -0.5}]


def lens(term):
    return RT.lens_system([dict({"R": 50.0, "t": 5.0, "n": "N-BK7", "ap": 8.0}, **term), {"R": -50.0, "t": 46.0, "n": 1.0}], stop=0)


def reversed_lens(term):
    neg = {k: v if k == "k" else -v if k == "a2" else tuple(-x for x in v) for k, v in term.items()}
    return RT.lens_system([{"R": 50.0, "t": 5.0, "n": "N-BK7"}, dict({"R": -50.0, "t": 10.0, "n": 1.0, "ap": 8.0}, **neg)], stop=1)


@pytest.mark.parametrize("term", TERMS)
def test_backward_trace_is_the_forward_trace_of_the_reversed_lens(term):
    s = lens(term)
    px, pu = np.array([[0.0, 0.0], [0.7, -1.3]]), np.array([[0.0, 0.0], [2.0, 3.0], [-4.0, 1.0]])
    t = LR.trace_sensor_rays(s, px, pu)
    start = np.array([[x, y, 51.0] for x, y in px for _ in pu])
    d = np.array([[u, v, t["z_pupil_mm"]] for _ in px for u, v in pu]) - start
    flip = np.array([1.0, 1.0, -1.0])                         # z -> 5 - z: the last vertex becomes the first
    tr = RT.trace_rays(reversed_lens(term), start * flip + [0, 0, 5.0], d * flip)
    assert np.allclose(t["origin"].reshape(-1, 3), tr["points"][:, 2] * flip + [0, 0, 5.0], atol=1e-9, rtol=0)
    assert np.allclose(t["direction"].reshape(-1, 3), tr["dirs"][:, 2] * flip, atol=1e-12, rtol=0)


def test_telecentric_lens_with_irregularity_still_traces():
    """The stop sits in the back focus, so the paraxial entrance pupil is infinitely far away."""
    s = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.0, "zernike_sag": (1e-4, 0.0)}, {"R": math.inf, "t": 50.0, "n": 1.0},
                        {"R": math.inf, "t": 50.0, "n": 1.0, "ap": 3.0}], stop=2, object_mm=150.0)
    s["surfaces"][1]["t"] = 1.0 / (0.5168 / 51.68) - 5.0 / 1.5168
    para = RT.paraxial_trace(s)
    assert not abs(para["ep_position"]) < 1e8
    P, D, _, ok = RT._launch_stop_aimed(s, [0.0, 0.5], [0.0, 0.5], 0.0, para)
    hit = RT.trace_rays(s, P, D)["points"][:, 3, :2]
    assert np.all(ok) and np.allclose(hit, [[0.0, 0.0], [1.5, 1.5]], atol=2e-3)


def test_incidence_angle_operand_sees_the_irregularity():
    a, ap = 2e-2, 8.0                                         # flat face: the slope at (0, y) is -2 a y / ap^2
    s = RT.lens_system([{"R": math.inf, "t": 5.0, "n": 1.5, "ap": ap, "zernike_sag": (a, 0.0)}, {"R": -50.0, "t": 90.0, "n": 1.0}], stop=0)
    row = {"op": "RAID", "surf": 0, "px": 0.0, "py": 0.5, "target": 0.0, "weight": 1.0}
    got = LM.merit_evaluate(s, [row])["table"][0]["value"]
    assert got == pytest.approx(math.degrees(math.atan(2 * a * 4.0 / ap ** 2)), rel=1e-6)

