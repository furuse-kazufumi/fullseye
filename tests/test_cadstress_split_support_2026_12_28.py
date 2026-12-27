"""A support that selects two separate places holds both, also when one lies between the nodes of a piece whose other end is held."""
import numpy as np
import pytest

import cadstress as S

FORCE = 87.3


def _solve(L, w, supports, edge):
    outline = {"outline_mm": [(0, 0), (L, 0), (L, w), (0, w)], "thickness_mm": 1.2}
    return S.cad_solve_stress(outline, young_mpa=2.1e5, poisson=0.3, supports=supports, edge_mm=edge,
                              loads=[{"where": {"low_mm": (L - 1e-6, None, None)}, "force_n": (FORCE, 0, 0)}])


CORNER = {"where": {"high_mm": (0, 0, None)}, "move_mm": (0, 0, None)}


@pytest.mark.parametrize("L, w, at, edge", [(18.1, 7.7, 1.54, 5.3), (21.1, 8.3, 2.53, 6.7), (16.4, 6.8, 1.81, 5.6)])
def test_one_condition_for_two_places_is_the_same_as_two_supports(L, w, at, edge):
    strip = lambda P: (P[:, 0] <= 1e-8) & (abs(P[:, 1] - at) <= 0.057)                                       # noqa: E731
    both = lambda P: strip(P) | ((P[:, 0] <= 1e-8) & (P[:, 1] <= 1e-8))                                      # noqa: E731
    box = {"low_mm": (None, at - 0.057, None), "high_mm": (0, at + 0.057, None)}
    one, two = (_solve(L, w, [CORNER, {"where": q, "move_mm": (0, None, None)}], edge) for q in (both, box))
    assert one["reactions_n"][:, 0].sum() == pytest.approx(-FORCE, rel=1e-6)
    np.testing.assert_allclose(one["reactions_n"], two["reactions_n"], atol=1e-6)
    left = one["nodes_mm"][abs(one["nodes_mm"][:, 0]) < 1e-9, 1]                                # moments about the corner
    arm = left[np.argmin(abs(left - at))]
    assert one["reactions_n"][1, 0] == pytest.approx(-FORCE * (w / 2) / arm, rel=1e-6)


def test_one_place_that_reaches_a_node_holds_no_more_than_before():
    """A strip that goes from the corner to beyond the middle of an element is one place: its nodes and no others."""
    X = np.array([[[0, 0, 0], [0, 4, 0], [0, 2, 0]], [[0, 4, 0], [0, 8, 0], [0, 6, 0.0]]], float)
    skin = S._Skin(X, 8.0, np.array([[0, 0, 0], [0, 8, 1.0]]), np.array([0, 0, 1.0]), True)
    nodes, y = np.array([[0, 1, 2], [1, 3, 4]]), np.array([0, 4, 2, 8, 6.0])
    for lo, hi, want in ((-1, 2.9, []), (-1, 1.1, []), (3.2, 5.1, []), (0.7, 1.2, [0, 2]), (4.7, 5.2, [1, 4])):
        f = lambda P: (P[:, 1] >= lo) & (P[:, 1] <= hi)                                                      # noqa: E731, B023
        got = set(S._missed(skin, f, "t", nodes, (y >= lo) & (y <= hi))[0].tolist())
        assert got <= set(want) and bool(got) == bool(want)
    two = lambda P: (P[:, 1] <= 0.4) | (abs(P[:, 1] - 1.5) <= 0.1) | (abs(P[:, 1] - 6.6) <= 0.1)             # noqa: E731
    assert S._missed(skin, two, "t", nodes, y <= 0.4)[0].tolist() == [2, 4]


def test_a_triangle_of_the_surface_with_two_places():
    X = np.array([[[0, 0, 0], [6, 0, 0], [0, 6, 0], [3, 0, 0], [3, 3, 0], [0, 3, 0.0]]])
    skin, nodes = S._Skin(X, 6.0, np.array([[0, 0, 0], [6, 6, 0.0]])), np.arange(6)[None]
    near = lambda c, r: (lambda P: np.hypot(P[:, 0] - c[0], P[:, 1] - c[1]) <= r)                            # noqa: E731
    corner, spot = near((0, 0), 0.8), near((1.9, 1.8), 0.5)
    on = np.arange(6) == 0
    assert S._missed(skin, corner, "t", nodes, on)[0].size == 0
    got = set(S._missed(skin, lambda P: corner(P) | spot(P), "t", nodes, on)[0].tolist())
    assert got and got == set(S._missed(skin, spot, "t", nodes, on & False)[0].tolist())
