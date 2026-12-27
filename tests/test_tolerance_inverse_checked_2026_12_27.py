# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Allowed tolerances near best focus. Truth: the spot of the lens that really has the returned tolerance."""
import math
import pytest
import lenstol as LT
import raytrace as RT

INF = math.inf
RMS = LT.tolerance_criteria(rms_spot=True)


def spot(s, i, **change):
    surf = [dict(q) for q in s["surfaces"]]
    surf[i].update(change)
    return RT.spot_stats(RT.lens_system(surf, stop=0), rings=6, pupil_fill=0.99)["rms_radius"]


def allowed(s, kind, surface, tolerance, limit, criteria=RMS):
    return LT.tolerance_sensitivity(s, [{"id": "a", "kind": kind, "surface": surface, "tolerance": tolerance}],
                                    criteria, allowed_degradation=limit)["rows"][0]


def asphere():
    n = RT.refractive_index("N-BK7")
    return RT.lens_system([{"R": INF, "t": 5.0, "n": "N-BK7", "ap": 12.5},
                           {"R": -(n - 1.0) * 100.0, "t": 100.0, "n": 1.0, "k": -n * n}], stop=0)


@pytest.mark.parametrize("tolerance", [0.01, 0.1, 0.5])
def test_allowed_radius_error_of_a_stigmatic_lens_at_focus(tolerance):
    """The spot grows as |T|; the quadratic law from T = 0.5 % gave 0.102 % where 0.0215 % is right."""
    s = asphere()
    r = allowed(s, "radius_pct", 1, tolerance, {"rms_spot": 0.002})
    T, R = r["inverse_sensitivity"]["rms_spot"], s["surfaces"][1]["R"]
    worst = max(spot(s, 1, R=R * (1 + v * T / 100)) for v in (-1, 1))
    assert 0.00199 < worst <= 0.002 and r["inverse_note"] == {} and not r["inverse_is_linear_estimate"]


def test_allowed_defocus_of_a_corrected_doublet_at_best_focus():
    base = [{"R": 61.47, "t": 6.0, "n": 1.5168, "ap": 5.0}, {"R": -44.64, "t": 2.5, "n": 1.6477},
            {"R": -129.94, "t": 90.0, "n": 1.0}]
    def at(t):
        return RT.lens_system(base[:2] + [dict(base[2], t=t)], stop=0)
    ts = [85.0 + 0.01 * i for i in range(1500)]
    s = at(min(ts, key=lambda t: spot(at(t), 0)))
    r0 = spot(s, 0)
    T = allowed(s, "radius_pct", 0, 0.5, {"rms_spot": 0.0005})["inverse_sensitivity"]["rms_spot"]
    growth = max(spot(s, 0, R=61.47 * (1 + v * T / 100)) for v in (-1, 1)) - r0
    assert 0.00049 < growth <= 0.0005


def test_a_linear_row_keeps_its_answer():
    s = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 8.0}, {"R": INF, "t": 90.0, "n": 1.0}], stop=0)
    r = allowed(s, "radius_pct", 0, 0.1, {"rms_spot": 0.002})
    assert r["inverse_sensitivity"]["rms_spot"] == abs(0.002 / r["derivative"]["rms_spot"])
    assert r["inverse_is_linear_estimate"] and r["inverse_note"] == {}


def test_lost_rays_are_named_and_do_not_shrink_the_answer():
    """A decentred stop cuts the outermost rays long before the spot grows: the estimate stays, with the reason."""
    s = RT.lens_system([{"R": 80.0, "t": 6.0, "n": 1.6, "ap": 8.0}, {"R": -60.0, "t": 120.0, "n": 1.0}], stop=0,
                       object_mm=150.0)
    r = allowed(s, "decenter_mm", 0, 0.05, {"rms_spot": 0.002})
    assert r["inverse_sensitivity"]["rms_spot"] == pytest.approx(1.1, rel=0.01)      # own ray trace without the cut: 1.100
    assert "rays are lost" in r["inverse_note"]["rms_spot"]


def test_nothing_allowed_is_zero():
    assert allowed(asphere(), "radius_pct", 1, 0.1, {"rms_spot": 0.0})["inverse_sensitivity"]["rms_spot"] == 0.0


def test_search_that_finds_no_value_says_so():
    T, note = LT._checked_inverse(lambda x: 1.0, (1.0, 1.0), 0.5, 0.1, lambda x, y: x)
    assert T == 0.0 and "no tolerance" in note
