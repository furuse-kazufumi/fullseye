"""fullseye size with marks on the fixture when the camera and the part both lean: no size outside its drawing is passed.

The pictures come from rays through a pinhole that meet two planes; nothing of the code under test is used to draw them."""
import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

from fullseye.practical import size

H, W, PX = 258, 373, 0.104                                             # mm per px at the fixture
MARKS = [(-17.3, -11.2), (-17.5, 11.1), (17.4, -11.2), (17.3, 11.0)]
HOLE, SLOT = 6.74, 3.92


def _turn(deg, toward):
    q, a = np.radians((deg, toward))
    k = np.array([-np.sin(a), np.cos(a), 0.0])
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(q) * K + (1 - np.cos(q)) * K @ K


def _photo(seed, d, part=(0, 0), camera=(0, 0), shift=(0, 0), slot=SLOT):
    """The part rests on its lowest corner; the camera goes round the middle of the fixture."""
    P, C = _turn(*part), _turn(*camera)
    rest = max((P @ [x, y, 0])[2] for x in (-15.6, 15.6) for y in (-9.4, 9.4))
    out = np.zeros((H, W))
    for dv in (-0.4, -0.2, 0, 0.2, 0.4):
        for du in (-0.4, -0.2, 0, 0.2, 0.4):
            v, u = np.indices((H, W), float)
            ray = np.stack([(u + du - (W - 1) / 2) * PX / d, (v + dv - (H - 1) / 2) * PX / d, np.ones((H, W))], -1) @ C      # in the frame of the fixture
            eye = -np.array([0, 0, d]) @ C
            X = eye + ray * (-eye[2] / ray[..., 2])[..., None]
            o, n = np.array([*shift, -rest]), P[:, 2]
            Y = (eye + ray * (((o - eye) @ n) / (ray @ n))[..., None] - o) @ P
            g = np.full((H, W), 0.16)
            for a, b in MARKS:
                g[np.hypot(X[..., 0] - a, X[..., 1] - b) <= 0.72] = 0.5
            x, y = Y[..., 0], Y[..., 1]
            on = (abs(x) <= 15.6) & (abs(y) <= 9.4) & (np.hypot(x + 6.825, y - 1.8) >= HOLE / 2) & (np.hypot(x - 6.825, y - 1.8) >= 2.2)
            g[on & ((abs(x) >= slot / 2) | (abs(y + 5.8) >= 2.6))] = 0.79
            out += g / 25
    return gaussian_filter(out, 0.75) + np.random.default_rng(seed).normal(0, 0.0008, out.shape)


@pytest.fixture(scope="module")
def masters():
    return [_photo(330 + i, 71, shift=s) for i, s in enumerate([(0, 0), (.035, -.043), (-.057, .016), (.022, .065), (-.028, -.045)])]


def _measure(photo, masters, low):
    cx, cy = (W - 1) / 2, (H - 1) / 2
    items = [{"name": "hole", "circle": [cx - 6.825 / PX, cy + 1.8 / PX, HOLE / 2 / PX], "master": HOLE, "u_master": .001},
             {"name": "small", "circle": [cx + 6.825 / PX, cy + 1.8 / PX, 2.2 / PX], "master": 4.4, "u_master": .001},
             {"name": "slot", "across": [cx - SLOT / 2 / PX, cy - 5.8 / PX, cx + SLOT / 2 / PX, cy - 5.8 / PX], "master": SLOT, "u_master": .001, "min": low}]
    return size.run(photo, items, master=masters, edge_tol=.002, anchor=[[cx + x / PX, cy + y / PX, .72 / PX] for x, y in MARKS],
                    lens=0, height_tol=0, distance=71)["items"]["slot"]


@pytest.mark.parametrize("part, camera", [((2.5, 9), (-3.3, 2)), ((2.5, 0), (-3.6, 0))])
def test_a_slot_that_is_too_narrow_does_not_pass_when_part_and_camera_lean(masters, part, camera):
    true = 3.842
    c = _measure(_photo(102, 71, part, camera, slot=true), masters, true + 0.002)
    assert abs(c["value"] - true) <= c["U"]
    assert c["verdict"] != "OK"


@pytest.mark.parametrize("part, camera", [((0, 0), (0, 0)), ((0, 0), (-3.3, 2))])
def test_a_part_that_lies_flat_is_still_judged(masters, part, camera):
    good = _measure(_photo(7, 71, part, camera), masters, SLOT - 0.05)
    assert good["verdict"] == "OK" and good["U"] < 0.04 and abs(good["value"] - SLOT) <= good["U"]
    assert _measure(_photo(8, 71, part, camera, slot=SLOT - 0.1), masters, SLOT - 0.05)["verdict"] == "NG"
