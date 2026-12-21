"""製作図の非球面に a2・odd を含める回帰試験(1.3.1 の公開前レビュー REV131C の B2)。

Regression tests for REV131C B2: an element drawing treats ``a2`` and ``odd`` sag terms as aspheric,
so its outline, its ISO 10110-12 sag table and the printed equation describe the same surface, and
the Monte-Carlo single lens keeps the surface shape (a paraboloid with |R| < aperture draws).
"""
import numpy as np
import pytest

import optdraw as OD
import raytrace as RT


def _system(front, R=51.68, t=5.0, ap=12.5):
    s0 = dict({"R": R, "t": t, "n": "BK7", "ap": ap}, **front)
    return RT.lens_system([s0, {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=1.0)


@pytest.mark.parametrize("front", [{"a2": 0.001}, {"odd": [0.01]}, {"a2": 0.001, "asph": [1e-6]},
                                   {"k": -0.5, "asph": [1e-6]}])
def test_sag_table_matches_the_prescribed_surface(front):
    """表の最終行(有効半径)が処方の sag と一致する / the last row equals the prescribed sag."""
    system = _system(front)
    d = OD.lens_element_drawing(system)
    tab = d["values"]["sag_tables"][1]
    assert len(tab) == OD.SAG_TABLE_ROWS
    true = float(OD._sag_profile(system["surfaces"][0], [tab[-1][0]])[0])
    assert tab[-1][1] == pytest.approx(true, abs=1e-9)
    assert abs(true - OD._sag_exact(51.68, tab[-1][0])) > 1e-3      # 球面とは違う面 / not the sphere


def test_printed_equation_names_every_term_in_the_table():
    """式と係数の行が a2・odd を落とさない / the equation and coefficients keep a2 and odd."""
    svg = OD.drawing_svg(OD.lens_element_drawing(_system({"a2": 0.001, "asph": [1e-6], "odd": [0.0, 0.0, 1e-5]})))
    assert "+ A2 h^2" in svg and "SUM Bj h^j" in svg
    assert "A2 1.000000e-03" in svg and "A4 1.000000e-06" in svg and "B3 1.000000e-05" in svg
    plain = OD.drawing_svg(OD.lens_element_drawing(_system({"k": -0.5, "asph": [1e-6]})))
    assert "A2 h^2" not in plain and "SUM Bj" not in plain                   # 従来の面の印字は不変


def test_spherical_element_has_no_sag_table():
    """球面だけの製作図に sag の表は付かない / a spherical element gets no sag table."""
    assert OD.lens_element_drawing(_system({}))["values"]["sag_tables"] == {}


def test_paraboloid_wider_than_its_radius_draws():
    """|R| < 有効半径の放物面も製作図になる(以前は math domain error)/ draws instead of a domain error."""
    d = OD.lens_element_drawing(_system({"k": -1.0}, R=10.0, t=20.0, ap=12.0))
    assert np.isfinite(d["values"]["efl"]) and 1 in d["values"]["sag_tables"]
