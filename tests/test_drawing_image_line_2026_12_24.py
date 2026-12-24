"""The image line of a non-coaxial drawing covers the light that lands there, not the whole figure (review 077)."""
import os

import numpy as np
import pytest

import lensfile as LF
import optdraw as OD
import raytrace3d as R3

DATA = os.path.join(os.path.dirname(__file__), "data", "lensfile")


def _image_and_landings(d):
    img = np.array([e for e in d["entities"] if e.get("tag") == "image"][0]["points"], float)
    ends = np.array([e["points"][-1] for e in d["entities"] if str(e.get("layer", "")).startswith("RAY")], float)
    return img, ends


def _along(img, pts):
    """Positions of *pts* along the image line, in units of its length (0 .. 1 is on the line)."""
    a, b = img
    u = b - a
    return (pts - a) @ u / float(u @ u)


def test_a_folded_file_draws_the_image_line_where_the_light_lands():
    """cb_fold_two_axis: the light lands about 40 mm from the decentred image vertex. The line was drawn round the
    vertex, 113 mm long against 12 mm of landings; it now spans the landings with a margin."""
    s = LF.lens_file_system(LF.lens_file_read(os.path.join(DATA, "cb_fold_two_axis.zmx")))
    d = OD.noncoaxial_drawing(s, fields=[(0.0, 0.0), (1.0, 2.0), (-2.0, 0.5)])
    img, ends = _image_and_landings(d)
    t = _along(img, ends)
    assert t.min() > 0.0 and t.max() < 1.0                       # every landing is on the line
    length = float(np.hypot(*(img[1] - img[0])))
    spread = float(np.max(np.linalg.norm(ends - ends.mean(axis=0), axis=1))) * 2.0
    assert length < 3.0 * spread                                 # was 113 mm against about 12 mm
    assert length < 0.5 * (d["frame"][3] - d["frame"][1])        # no longer the height of the figure


def test_an_image_line_round_its_vertex_is_unchanged():
    """A plate shifts the landings about 2 mm off the vertex, inside the line's own minimum length: the line stays
    centred on the vertex, as before."""
    s = R3.noncoaxial_system([{"type": "plate", "thickness": 8.0, "n": "BK7", "tilt": (-30.0, 0.0), "ap": 30.0,
                               "beamsplitter": 0.5, "branch": "transmit", "t": 30.0, "label": "BS"},
                              {"R": 61.47, "t": 6.0, "n": "BK7", "ap": 12.5, "label": "L1"},
                              {"R": -44.64, "t": 2.5, "n": "SF2", "label": "L2"}, {"R": -129.94, "t": None, "n": 1.0}],
                             stop="L1", object_mm=150.0, field=(0.0, 0.0))
    img, ends = _image_and_landings(OD.noncoaxial_drawing(s))
    assert abs(float(img[:, 1].mean())) < 1e-9                   # centred on the vertex, at y = 0
    t = _along(img, ends)
    assert t.min() > 0.0 and t.max() < 1.0


# --------------------------------------------------------------------------- #
# review 078: the line moves only where the axis ray lands off the vertex, smoothly, in both views
# --------------------------------------------------------------------------- #
INF = float("inf")


def _line_params(d):
    """Parameters of every drawn ray end and of the axis end along the image line (0 .. 1 is on the line)."""
    img, ends = _image_and_landings(d)
    ax = np.array([e for e in d["entities"] if e.get("tag") == "axis"][0]["points"][-1], float)
    return _along(img, np.vstack([ends, ax[None]])), float(np.hypot(*(img[1] - img[0])))


def test_a_centred_singlet_with_an_off_axis_field_keeps_its_line_through_the_axis():
    """R126_IMGLINE-1: one field on one side moved the line off the axis (6.25 mm stub at y 5.57 .. 11.82)."""
    s = R3.noncoaxial_system([{"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 12.5, "label": "L1"},
                              {"R": INF, "t": None, "n": 1.0}])
    d = OD.noncoaxial_drawing(s, fields=5.0)
    img, _ends = _image_and_landings(d)
    assert np.allclose(img[:, 1], [-10.91, 10.91], atol=0.01)
    assert d["values"]["image_line"]["through_vertex"] is True
    d = OD.noncoaxial_drawing(R3.noncoaxial_system(), fields=[(0.0, 5.0)])
    img, _ends = _image_and_landings(d)
    assert np.allclose(sorted(img[:, 0]), [34.09, 55.91], atol=0.01)


def test_the_line_moves_smoothly_with_the_decentre():
    """R126_IMGLINE-2: a 1e-12 mm change of decentre moved the line by 7.7 mm; now nearby systems give nearby lines."""
    def el(dec):
        return [{"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 12.5, "label": "L1"}, {"R": INF, "t": 40.0, "n": 1.0},
                {"type": "fold_mirror", "tilt": (45.0, 0.0), "ap": 30.0, "t": 10.0, "label": "M1"},
                {"type": "break", "decenter": (0.0, dec), "t": 0.0}, {"R": INF, "t": 25.0, "n": 1.0, "label": "D"}]
    prev = None
    for dec in np.linspace(0.0, 20.0, 81):
        img, _ = _image_and_landings(OD.noncoaxial_drawing(R3.noncoaxial_system(el(dec)), fields=[(0.0, 0.0)]))
        if prev is not None:
            assert np.max(np.abs(img - prev)) < 2.0
        prev = img
    a = _image_and_landings(OD.noncoaxial_drawing(R3.noncoaxial_system(el(7.7024)), fields=[(0.0, 0.0)]))[0]
    b = _image_and_landings(OD.noncoaxial_drawing(R3.noncoaxial_system(el(7.7025)), fields=[(0.0, 0.0)]))[0]
    assert np.max(np.abs(a - b)) < 0.01


@pytest.mark.parametrize("view", ["yz", "zx"])
@pytest.mark.parametrize("fields,rays", [([(0.0, 0.0), (1.0, 2.0), (-2.0, 0.5)], 3), ([(1.0, 2.0)], 1),
                                         ([(1.0, 2.0), (-2.0, 0.5)], 1), ([(-2.0, 0.5)], 1), ([(-2.0, 0.5)], 3)])
def test_every_ray_end_and_the_axis_end_lie_on_the_folded_image_line(view, fields, rays):
    """R126_IMGLINE-3/-5 and the missed axis end: in both views, with any field subset."""
    s = LF.lens_file_system(LF.lens_file_read(os.path.join(DATA, "cb_fold_two_axis.zmx")))
    d = OD.noncoaxial_drawing(s, fields=fields, rays=rays, view=view)
    t, length = _line_params(d)
    assert t.min() >= 0.0 and t.max() <= 1.0
    assert length < 40.0
    assert d["values"]["image_line"]["through_vertex"] is False
