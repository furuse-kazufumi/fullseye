# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 15. Truth: the help text - an override of the same kind / target / axis replaces the generated row."""
import math
import lenstol as LT
import raytrace as RT

S = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 5.0}, {"R": -200.0, "t": 90.0, "n": 1.0}], stop=0)


def ids(defaults, *over):
    return [(r["id"], r["tolerance"]) for r in LT.tolerance_table(S, defaults, list(over))]


def test_own_id_replaces_the_generated_row():
    o = {"id": "mine", "kind": "radius_pct", "surface": 0, "tolerance": 0.1}
    assert ids({"radius_pct": 1.0}, o) == [("radius_pct:1:y", 1.0), ("mine", 0.1)]
    assert ids({"radius_pct": 1.0}, dict(o, axis="x")) == [("radius_pct:1:y", 1.0), ("mine", 0.1)]     # a radius has no axis
    g = {"id": "g", "kind": "group_tilt_deg", "surfaces": [0, 1], "tolerance": 0.2}
    assert ids({"group_tilt_deg": {"tolerance": 1.0, "groups": [[0, 1]]}}, g) == [("g", 0.2)]


def test_other_targets_stay():
    d = {"tilt_deg": 1.0}
    assert len(ids(d, {"id": "m", "kind": "tilt_deg", "surface": 0, "tolerance": 0.1, "axis": "x"})) == 3
    assert len(ids(d, {"id": "m", "kind": "wedge_arcmin", "surface": 0, "tolerance": 0.1})) == 3
    two = [{"id": k, "kind": "radius_pct", "surface": 0, "tolerance": t} for k, t in (("tool", 0.1), ("wear", 0.2))]
    assert ids({}, *two) == [("tool", 0.1), ("wear", 0.2)]          # two rows of the user's own are both kept


def test_the_spread_is_that_of_the_override():
    t = LT.tolerance_table(S, {"radius_pct": 1.0}, [{"id": "mine", "kind": "radius_pct", "surface": 0, "tolerance": 0.1},
                                                     {"id": "two", "kind": "radius_pct", "surface": 1, "tolerance": 0.1}])
    r = LT.tolerance_sensitivity(S, t, LT.tolerance_criteria(efl=True))
    f = lambda a, b: 1 / (0.5168 * (1 / a - 1 / b + 0.5168 * 5 / (1.5168 * a * b)))
    want = math.hypot((f(51.68 * 1.001, -200) - f(51.68 * 0.999, -200)) / 2, (f(51.68, -200.2) - f(51.68, -199.8)) / 2) / math.sqrt(3)
    assert abs(r["rss_std"]["efl"] / want - 1) < 1e-6

