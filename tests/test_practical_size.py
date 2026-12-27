"""Practical series 2 (fullseye/practical/size.py): known sizes, and no OK or NG that the measurement cannot carry."""
import numpy as np
import pytest
from scipy import ndimage

from fullseye.practical import size

SCALE = {"mm_per_px": 0.1, "u": 0.0, "lens": 0.0, "tilt": 0.3}


def plate(blur=0.8, noise=0.004, squeeze=1.0):
    """A bright plate, 50 mm high, with holes of 8 and 5 mm, 40 mm apart; 0.1 mm per px. ``squeeze`` shortens x."""
    a = np.zeros((640, 900))
    y, x = np.mgrid[:640, :900].astype(float)
    for dy in (-0.375, -0.125, 0.125, 0.375):
        for dx in (-0.375, -0.125, 0.125, 0.375):
            u, v = (x + dx - 450.3) / squeeze, y + dy - 320.2
            m = (np.abs(u) < 400) & (np.abs(v) < 250) & (np.hypot(u + 200, v) > 40) & (np.hypot(u - 200, v) > 25)
            a += m / 16
    return ndimage.gaussian_filter(0.15 + 0.6 * a, blur) + np.random.default_rng(1).normal(0, noise, a.shape)


def items(squeeze=1.0, tol=0.05, **nominal):
    want = {"A": 8.0, "B": 5.0, "width": 50.0, "pitch": 40.0, **nominal}
    return [{"name": "A", "circle": [450 - 200 * squeeze + 3, 318, 42], "nominal": want["A"], "tol": tol},
            {"name": "B", "circle": [450 + 200 * squeeze - 3, 322, 23], "nominal": want["B"], "tol": tol},
            {"name": "width", "across": [450, 72, 450, 568], "nominal": want["width"], "tol": tol},
            {"name": "pitch", "between": ["A", "B"], "nominal": want["pitch"], "tol": tol}]


@pytest.mark.parametrize("blur", [0.8, 2.0])
def test_known_sizes_lie_inside_of_the_uncertainty(blur):
    r = size.run(plate(blur), items(), SCALE)
    for name, true in {"A": 8.0, "B": 5.0, "width": 50.0, "pitch": 40.0}.items():
        c = r["items"][name]
        assert abs(c["value"] - true) < c["U"] < 0.04 and c["verdict"] == "OK"
    assert r["verdict"] == "OK"


def test_near_a_limit_is_unknown_and_beyond_it_is_ng():
    photo = plate()
    assert size.run(photo, items(A=8.05), SCALE)["items"]["A"]["verdict"] == "unknown"
    far = size.run(photo, items(A=8.2), SCALE)
    assert far["items"]["A"]["verdict"] == "NG" and far["verdict"] == "NG"


def test_a_tolerance_narrower_than_the_measurement_is_never_judged():
    for nominal in (8.0, 8.012, 8.3):
        c = size.run(plate(), items(tol=0.002, A=nominal), SCALE)["items"]["A"]
        assert c["verdict"] == "unknown" and "narrower" in c["reason"]


@pytest.mark.parametrize("scale, word", [(None, "scale is not known"), ({"mm_per_px": 0.1, "u": 0.0}, "bend of the lens")])
def test_without_scale_or_lens_nothing_is_judged(scale, word):
    r = size.run(plate(), items(), scale)
    assert {c["verdict"] for c in r["items"].values()} == {"unknown"} and word in r["items"]["A"]["reason"]


def test_a_tilt_and_a_blur_are_told():
    tilted = size.run(plate(squeeze=0.97), items(squeeze=0.97), SCALE)
    assert {c["verdict"] for c in tilted["items"].values()} == {"unknown"} and "tilted" in tilted["items"]["A"]["reason"]
    soft = size.run(plate(blur=5.0), items(), SCALE)
    assert "blurred" in soft["items"]["A"]["reason"] and soft["verdict"] == "unknown"


def test_a_missing_hole_is_unknown_and_so_is_what_needs_it():
    want = items()
    want[1]["circle"] = [450, 200, 20]
    r = size.run(plate(), want, SCALE)
    assert r["items"]["B"]["value"] is None and r["items"]["pitch"]["verdict"] == "unknown" and r["verdict"] == "unknown"


def test_a_known_circle_gives_the_scale():
    r = size.run(plate(), items()[1:3], {"circle": [250, 320, 40], "diameter": 8.0, "lens": 0.0, "tilt": 0.3})
    assert r["items"]["B"]["value"] == pytest.approx(5.0, abs=r["items"]["B"]["U"])
    assert r["items"]["width"]["value"] == pytest.approx(50.0, abs=r["items"]["width"]["U"])


def _seen(discs, tilt=0.0, size=(600, 1200), focal=900.0, rings=False):
    """Discs (x, y, r in px of the flat plane) seen by a camera tilted about the short axis of the photo; 3 x 3 samples in a pixel."""
    n = 3
    y, x = (np.mgrid[0:size[0] * n, 0:size[1] * n] + 0.5) / n - 0.5
    u, v = x - size[1] / 2, y - size[0] / 2
    a = np.radians(tilt)
    d = np.cos(a) - u / focal * np.sin(a)                             # where the ray meets the tilted plane
    px, py = u / d + size[1] / 2, v / d + size[0] / 2                 # along the slope u / d, across it v / d, both in px of the plane
    im = np.full(px.shape, 0.2)
    for cx, cy, r in discs:
        q = np.hypot(px - cx, py - cy)
        im[q < r] = 0.6
        if rings:                                                     # a pattern whose edges are stronger than the rim
            wave = np.sin(24 * np.arctan2(py - cy, px - cx)) > 0
            im[(q < 0.86 * r) & (q > 0.76 * r) & wave] = 1.0
            im[(q < 0.70 * r) & (q > 0.60 * r) & ~wave] = 0.0
    im = im.reshape(size[0], n, size[1], n).mean((1, 3))
    return np.clip(ndimage.gaussian_filter(im, 0.8) + np.random.default_rng(0).normal(0, 0.004, im.shape), 0, 1)


def test_u_covers_the_near_side_of_a_tilted_camera():
    """Real coins showed it: a tilt of 5 degrees hardly makes a circle oval (0.4 %), but the same coin is 5 % larger on the near side."""
    im = _seen([(150, 300, 60), (1050, 300, 60)], tilt=5.0)
    scale = {"circle": [150, 300, 58], "diameter": 20.0, "lens": 0.0}
    r = size.run(im, [{"name": "far", "circle": [1050, 300, 62], "nominal": 20.0, "tol": 0.3}], scale)["items"]["far"]
    assert abs(r["value"] - 20.0) > 0.5 and abs(r["value"] - 20.0) < r["U"] and r["verdict"] != "NG"
    flat = {**scale, "tilt": 0.05, "distance": float("inf")}           # a fixture and a telecentric lens: U is small again
    r = size.run(_seen([(150, 300, 60), (1050, 300, 60)]), [{"name": "far", "circle": [1050, 300, 62], "nominal": 20.0, "tol": 0.3}], flat)["items"]["far"]
    assert r["verdict"] == "OK" and abs(r["value"] - 20.0) < r["U"] < 0.1


def test_outer_takes_the_rim_and_not_the_pattern():
    im = _seen([(300, 300, 100), (800, 300, 80)], rings=True)
    r = size.run(im, [{"name": "coin", "circle": [805, 296, 76], "outer": True}], {"circle": [296, 303, 104], "outer": True, "diameter": 25.0, "lens": 0.0})["items"]["coin"]
    assert abs(r["value"] - 20.0) < min(0.1, r["U"])


def test_outer_says_when_the_rim_is_not_clear():
    im = _seen([(300, 300, 100)])
    im = np.clip(im + 1.5 * ndimage.gaussian_filter(np.random.default_rng(1).normal(0, 1, im.shape), 1.2), 0, 1)      # a coarse cloth
    r = size.run(im, [{"name": "coin", "circle": [300, 300, 100], "outer": True}], {"mm_per_px": 0.1, "u": 0.0, "lens": 0.0})["items"]["coin"]
    assert r["value"] is None and "rim is not clear" in r["reason"] and r["verdict"] == "unknown"


def test_what_is_not_known_is_not_ok():
    im = _seen([(300, 300, 100), (800, 300, 80)])
    items = [{"name": "a", "circle": [800, 300, 80], "nominal": 16.0, "tol": 2.0}, {"name": "b", "circle": [300, 300, 100]}]
    fixed = {"mm_per_px": 0.1, "lens": 0.0, "tilt": 0.05}
    r = size.run(im, items, fixed)
    assert r["verdict"] == "unknown" and "how sure" in r["items"]["a"]["reason"] and r["unit"] == "mm"
    r = size.run(im, items, {**fixed, "u": 0.0})
    assert r["verdict"] == "OK" and any("not part of the verdict: b" in n for n in r["notes"])
