"""製作図の非球面の項と縞の公差の回帰試験(1.3.1 の公開前レビュー REV131C / REV131D)。

Regression tests for the release reviews REV131C / REV131D of ``lens_element_drawing``:

* a surface with an ``a2`` term or the ``odd`` power series is refused (``ValueError``) instead of being
  drawn as a sphere — the manufacturing drawing of such terms is planned for the next patch release;
* the radius-tolerance fringes need every perturbed sag to exist (no finite callout from one endpoint);
* the Monte-Carlo single lens keeps ``k`` and ``asph``, so a paraboloid wider than its radius draws.
"""
import numpy as np
import pytest

import optdraw as OD
import raytrace as RT


def _system(front=None, rear=None, R=(51.68, float("inf")), t=5.0, ap=12.5):
    return RT.lens_system([dict({"R": R[0], "t": t, "n": "BK7", "ap": ap}, **(front or {})),
                           dict({"R": R[1], "t": None, "n": 1.0, "ap": ap}, **(rear or {}))], stop=0, field=1.0)


@pytest.mark.parametrize("front,rear", [({"a2": 0.001}, None), ({"odd": [0.01]}, None),
                                        ({"a2": 0.001, "asph": [1e-6]}, None), (None, {"odd": [0.0, -0.002]})])
def test_a2_and_odd_surfaces_are_refused_not_drawn_as_spheres(front, rear):
    """a2・odd の面は球面として黙って描かず断る / refused rather than silently drawn as a sphere."""
    with pytest.raises(ValueError, match="a2 or odd sag term"):
        OD.lens_element_drawing(_system(front, rear))


def test_a2_in_a_cemented_group_is_refused():
    """接合群の面に a2 があっても断る / a cemented group with an a2 surface is refused too."""
    s = RT.lens_system([{"R": 64.0, "t": 9.0, "n": "N-BK7", "ap": 12.5},
                        {"R": -72.0, "t": 6.0, "n": "N-SF5", "ap": 12.5, "a2": 0.001},
                        {"R": -140.0, "t": None, "n": 1.0, "ap": 12.5}], stop=0)
    with pytest.raises(ValueError, match="surface 1 has an a2 or odd sag term"):
        OD.lens_element_drawing(s)


def test_the_section_still_draws_a2_surfaces():
    """断面図は a2・odd の面を描く(断るのは製作図だけ)/ the section is unaffected."""
    d = OD.lens_section_drawing(_system({"a2": 0.001}))
    assert d["kind"] == "optdraw" and len(d["values"]["surfaces"]) == 2


def test_conic_and_even_asphere_table_is_unchanged():
    """円錐 + 偶数次の sag の表は処方の sag どおり / the k + asph table equals the prescribed sag."""
    s = _system({"k": -0.5, "asph": [1e-6]})
    tab = OD.lens_element_drawing(s)["values"]["sag_tables"][1]
    assert tab[-1][1] == pytest.approx(float(OD._sag_profile(s["surfaces"][0], [tab[-1][0]])[0]), abs=1e-12)


def test_spherical_element_has_no_sag_table():
    """球面だけの製作図に sag の表は付かない / a spherical element gets no sag table."""
    assert OD.lens_element_drawing(_system())["values"]["sag_tables"] == {}


def test_paraboloid_wider_than_its_radius_draws():
    """|R| < 有効半径の放物面も製作図になる(以前は math domain error)/ draws instead of a domain error."""
    d = OD.lens_element_drawing(_system({"k": -1.0}, R=(10.0, float("inf")), t=20.0, ap=12.0))
    assert np.isfinite(d["values"]["efl"]) and 1 in d["values"]["sag_tables"]


def test_radius_tolerance_needs_both_endpoints():
    """R を縮めた側で円錐が有効径に届かないなら断る(片側だけの縞を書かない)/ no one-sided fringe callout."""
    # (1 + k)(y / R)^2: R 12 → 0.92(届く)、R 10.8(−10 %)→ 1.14(届かない)/ reaches at R, not at R(1 − p)
    s = _system({"k": 0.5}, R=(12.0, float("inf")), t=20.0, ap=9.4)
    OD.lens_element_drawing(s, clear_aperture_mm=18.8, outer_diameter_mm=19.0, trials=8)        # 既定 0.5 % は描く
    with pytest.raises(ValueError, match="radius tolerance"):
        OD.lens_element_drawing(s, tolerances={"radius_pct": 10.0}, clear_aperture_mm=18.8,
                                outer_diameter_mm=19.0, trials=8)
    with pytest.raises(ValueError, match="through zero"):
        OD.lens_element_drawing(_system({"k": -1.0}, R=(10.0, float("inf")), t=20.0, ap=12.0),
                                tolerances={"radius_pct": 100.0}, trials=8)


def test_mc_note_counts_failed_trials_instead_of_printing_inf():
    """光線が像面に届かない試行は数を書く(p5 inf を書かない)/ failed Monte-Carlo trials are counted (REV131E)."""
    front = {"R": 20.0, "t": 60.0, "n": "N-BK7", "ap": 1.0}
    rear = {"R": -5.0, "k": 20.0, "asph": [1e-4], "t": None, "n": 1.0, "ap": 1.0}
    d = OD.lens_element_drawing(RT.lens_system([front, rear], stop=0), outer_diameter_mm=2.08, chamfer_mm=0,
                                tolerances={"tilt_deg": 6.0}, trials=8, seed=5)
    note = next(e["text"] for e in d["entities"] if e.get("tag") == "note:3")
    assert "ALL FAILED" in note and "inf" not in note
    ok = next(e["text"] for e in OD.lens_element_drawing(_system(), trials=8)["entities"] if e.get("tag") == "note:3")
    assert "p5 " in ok and "FAILED" not in ok
