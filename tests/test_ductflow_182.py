"""Slow flow along a duct: closed forms, walls from a picture and from an outline, and the cases where the answer would be wrong."""
import math
import warnings

import numpy as np
import pytest
from scipy import ndimage

from ductflow import duct_flow

ONE = {"viscosity_pa_s": 1e-3, "pressure_gradient_pa_m": 1e-3}


def circle(r, row, col, n=720):
    t = np.arange(n) * 2 * math.pi / n
    return np.c_[row + r * np.sin(t), col + r * np.cos(t)]


def disk(r, row, col, shape):
    y, x = np.mgrid[:shape[0], :shape[1]]
    return (y - row) ** 2 + (x - col) ** 2 < r * r


def rectangle_flow(a, b):
    m, n = np.meshgrid(*[np.arange(1, 400, 2.0)] * 2)
    return float((64 * a * b / math.pi ** 6 / (m * m * n * n * (m * m / a ** 2 + n * n / b ** 2))).sum())


def eccentric_flow(a, b, c):
    """A pipe of radius a round a rod of radius b, the middles c apart (Piercy, Hooper and Winny 1933), G / mu = 1."""
    f = (a * a - b * b + c * c) / (2 * c)
    m = math.sqrt(f * f - a * a)
    al, be = 0.5 * math.log((f + m) / (f - m)), 0.5 * math.log((f - c + m) / (f - c - m))
    n = np.arange(1, 60.0)
    s = float(np.sum(n * np.exp(-n * (be + al)) / np.sinh(n * (be - al))))
    return math.pi / 8 * (a ** 4 - b ** 4 - 4 * c * c * m * m / (be - al) - 8 * c * c * m * m * s)


SHAPES = {
    "round pipe": ([circle(20, 23.37, 23.61)], math.pi * 20 ** 4 / 8),
    "ellipse": ([circle(1, 0, 0) * [8, 24] + [10.3, 27.8]], math.pi / 4 * (8 * 24) ** 3 / (8 ** 2 + 24 ** 2)),
    "rectangle": ([np.array([[2.4, 3.3], [2.4, 43.3], [22.4, 43.3], [22.4, 3.3]])], rectangle_flow(40, 20)),
    "triangle": ([np.array([[2.2, 3.4], [2.2, 51.4], [2.2 + 24 * 3 ** 0.5, 27.4]])], 3 ** 0.5 * 48 ** 4 / 320),
    "rod off the middle": ([circle(24, 27.4, 27.7), circle(12, 27.4, 34.7)], eccentric_flow(24, 12, 7)),
}


@pytest.mark.parametrize("name", SHAPES)
def test_closed_forms_from_the_outline(name):
    outline, q = SHAPES[name]
    r = duct_flow(None, 1e-3, outline=outline, **ONE)
    assert r["flow_rate_m3_s"] == pytest.approx(q * 1e-12, rel=3e-3)
    assert r["hydraulic_resistance_pa_s_m4"] * r["flow_rate_m3_s"] == pytest.approx(1e-3, rel=1e-9)
    if name == "round pipe":
        assert r["poiseuille_number"] == pytest.approx(64, rel=1e-3)
        assert r["wall_shear_max_pa"] == pytest.approx(1e-3 * 0.02 / 2, rel=5e-3)
        assert r["max_velocity_m_s"] == pytest.approx(2 * r["mean_velocity_m_s"], rel=2e-3)


def test_a_thin_slot_across_the_pixels_is_told():
    y, x = np.mgrid[:40, :40]
    r = duct_flow((abs(y - x) < 2.2) & (abs(y + x - 39) < 25), 1e-3, **ONE)            # 3 pixels wide, at 45 degrees
    assert "6 or fewer pixels" in " ".join(r["notes"])


@pytest.mark.parametrize("scale", [1, 255])
def test_a_picture_says_what_its_pixels_hide(scale):
    m = np.zeros((28, 48), np.uint8)
    m[4:24, 4:44] = scale                                               # 40 x 20 whole pixels: the true walls
    r = duct_flow(m, 1e-3, **ONE)
    assert r["flow_rate_m3_s"] == pytest.approx(rectangle_flow(40, 20) * 1e-12, rel=0.01)
    assert r["wall_shear_max_pa"] is None and r["wall_shear_pa"] is None
    for rad in (6, 12, 24):
        r = duct_flow(disk(rad, 27.4, 27.7, (56, 56)), 1e-3, **ONE)
        off = abs(r["flow_rate_m3_s"] / (math.pi * rad ** 4 / 8 * 1e-12) - 1)
        assert off < r["wall_half_pixel_sensitivity"] and "half a pixel" in " ".join(r["notes"])


def test_the_contours_of_a_grey_picture_are_an_outline():
    fs = pytest.importorskip("fullseye")
    y, x = np.mgrid[:16, :60]
    # a slot 40 x 4.6 pixels: a mask makes 4 or 5 pixels of its width
    cover = np.clip(np.minimum(y - 5.2, 9.8 - y) + 0.5, 0, 1) * np.clip(np.minimum(x - 9.7, 49.7 - x) + 0.5, 0, 1)
    cover = ndimage.gaussian_filter(cover, 0.8)                         # a real lens is never sharper than this
    q = rectangle_flow(40, 4.6) * 1e-12
    mask = duct_flow(cover > 0.5, 1e-3, **ONE)["flow_rate_m3_s"] / q - 1
    line = duct_flow(None, 1e-3, outline=fs.apply(cover, "threshold_sub_pix", 0.6, 0.5, device="cpu"), **ONE)["flow_rate_m3_s"] / q - 1
    assert abs(mask) > 0.2 and abs(line) < 0.07                          # the blur rounds the ends of the slot


def test_flow_given_turned_round_and_two_channels():
    m = np.zeros((30, 60), bool)
    m[5:25, 5:25] = m[5:25, 35:45] = True
    a = duct_flow(m, 1e-3, viscosity_pa_s=2e-3, pressure_gradient_pa_m=-0.5)
    assert a["flow_rate_m3_s"] < 0 and a["max_velocity_m_s"] < 0 and np.isnan(a["axial_velocity_m_s"][0, 0])
    b = duct_flow(m, 1e-3, viscosity_pa_s=2e-3, flow_rate_m3_s=a["flow_rate_m3_s"])
    assert b["pressure_gradient_pa_m"] == pytest.approx(-0.5, rel=1e-9)
    assert a["n_regions"] == 2 and a["region_flow_m3_s"].sum() == pytest.approx(a["flow_rate_m3_s"], rel=1e-9)
    assert a["region_flow_m3_s"][a["regions"][10, 10] - 1] / a["region_flow_m3_s"][a["regions"][10, 40] - 1] > 4


def test_a_flow_that_is_not_laminar_is_told_with_and_without_the_density():
    m = disk(24, 27.4, 27.7, (56, 56))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        slow = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=2e-6, density_kg_m3=1000)
        assert slow["laminar"] is True and slow["reynolds_number"] == pytest.approx(53, abs=1)
        unknown = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=2e-4)
    assert unknown["laminar"] is None and unknown["density_limit_kg_m3"] < 1000
    assert "a liquid this result does not hold" in " ".join(unknown["notes"])
    with pytest.warns(RuntimeWarning, match="not laminar"):
        fast = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=2e-4, density_kg_m3=1000)
    assert fast["laminar"] is False and fast["reynolds_number"] == pytest.approx(2000 * 1000 / unknown["density_limit_kg_m3"])
    with pytest.warns(RuntimeWarning, match="too fast"):
        duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=1.0)


def test_units_mixed_up_are_told():
    m = disk(24, 27.4, 27.7, (56, 56))
    r = duct_flow(m, 0.05, viscosity_pa_s=1e-3, pressure_gradient_pa_m=1e-9)     # 0.05 mm given as 0.05
    assert "in metres" in " ".join(r["notes"])
    r = duct_flow(m, 5e-5, viscosity_pa_s=1e-6, pressure_gradient_pa_m=1e-3)
    assert "kinematic" in " ".join(r["notes"])


def test_outlines_that_would_give_a_wrong_number_are_refused():
    ring = circle(20, 30.3, 30.6)
    turn = np.arange(400) * 2 * math.pi / 400
    for outline, section, words in (
            (ring, np.zeros((40, 40), bool), "reaches past"), ([ring, circle(20, 30.3, 50.6)], None, "cross"), (ring[:540], None, "open"),
            (np.c_[30 + 20 * np.sin(2 * turn), 30 + 20 * np.sin(turn)], None, "inside and outside"), (ring - 15, None, "0 or more"),
            ([[0, 0], [1, 1]], None, "k >= 3"), (5, None, "closed curve")):
        with pytest.raises(ValueError, match=words):
            duct_flow(section, 1e-3, outline=outline, **ONE)


def test_refusals():
    m = np.zeros((9, 9), bool)
    m[1:8, 1:8] = True
    good = {"section": m, "pixel_size_m": 1e-3, **ONE}
    duct_flow(**good)
    for change in ({"section": m & False}, {"section": np.ones((3, 3, 3), bool)}, {"section": m * 0.4}, {"section": None}, {"flow_rate_m3_s": 1.0},
                   {"pressure_gradient_pa_m": None}, {"viscosity_pa_s": 0}, {"viscosity_pa_s": "water"}, {"pixel_size_m": -1}, {"pixel_size_m": None},
                   {"density_kg_m3": 0}, {"pressure_gradient_pa_m": math.nan}):
        with pytest.raises(ValueError, match="duct_flow"):
            duct_flow(**{**good, **change})
    m[:] = True
    assert "edge of the picture" in " ".join(duct_flow(**good)["notes"])


def box(h, w, row, col, angle=0.0):
    p = np.array([[-h, -w], [-h, w], [h, w], [h, -w]]) / 2
    c, s = math.cos(angle), math.sin(angle)
    return p @ np.array([[c, s], [-s, c]]) + [row, col]


@pytest.mark.parametrize("wide, narrow, count", [(14, 5, 9), (11, 4, 16)])
@pytest.mark.parametrize("picture", [False, True])
def test_one_turbulent_channel_among_slow_ones_is_told(wide, narrow, count, picture):
    places = [(wide + 2.3, wide + 2.4, wide)] + [(8.3 + 13 * (k // 4), 2 * wide + 13.4 + 13 * (k % 4), narrow) for k in range(count)]
    mu, h = 1e-3, 1e-3
    G = 3000 * 4 * mu ** 2 / (1000 * (wide * h) ** 3)                      # Reynolds number 3000 in the wide pipe
    how = {"outline": [circle(r, y, x, 200) for y, x, r in places]}
    if picture:
        how = {"section": np.any([disk(r, y, x, (70, 90)) for y, x, r in places], axis=0)}
    with pytest.warns(RuntimeWarning, match="in channel 1 of"):
        r = duct_flow(pixel_size_m=h, viscosity_pa_s=mu, pressure_gradient_pa_m=G, density_kg_m3=1000, **how)
    assert r["laminar"] is False and r["reynolds_number"] == pytest.approx(3000, rel=0.06 if picture else 0.01)
    assert r["region_reynolds_number"].shape == (count + 1,) and np.sort(r["region_reynolds_number"])[-2] < 1000
    assert duct_flow(pixel_size_m=h, viscosity_pa_s=mu, pressure_gradient_pa_m=G, **how)["density_limit_kg_m3"] == pytest.approx(2000 / 3, rel=0.06)


@pytest.mark.parametrize("radius, row, turn", [(5.0, 2.2, False), (7.0, 3.6, True)])
def test_an_opening_cut_off_by_the_picture_is_not_closed_with_a_straight_wall(radius, row, turn):
    fs = pytest.importorskip("fullseye")
    y, x = np.mgrid[:26, :30]
    photo = np.clip(radius - np.hypot(y - row, x - 14.4) + 0.5, 0, 1)
    photo = photo[::-1].copy() if turn else photo
    contours = fs.apply(photo, "threshold_sub_pix", 0.6, 0.5, device="cpu")
    for outline in (contours, contours["cs"], contours["cs"][0]):
        with pytest.raises(ValueError, match="open: its ends"):
            duct_flow(None, 1e-3, outline=outline, **ONE)
    half = duct_flow(None, 1e-3, outline=np.r_[contours["cs"][0], contours["cs"][0][:1]], **ONE)     # closed by hand: a real straight wall
    assert half["flow_rate_m3_s"] > 0


@pytest.mark.parametrize("h, w", [(20, 40), (12, 30)])
def test_a_closed_outline_is_taken_from_any_first_point(h, w):
    c = box(h, w, h / 2 + 2.25, w / 2 + 2.75)
    p = np.concatenate([np.linspace(a, b, 21, endpoint=False) if k < 3 else [a] for k, (a, b) in enumerate(zip(c, np.roll(c, -1, axis=0)))])
    q = [duct_flow(None, 1e-3, outline=np.r_[p, p[:1]][::way] if k == 0 else np.r_[np.roll(p, k, 0), np.roll(p, k, 0)[:1]][::way], **ONE)["flow_rate_m3_s"]
         for k in (0, 1, 30) for way in (1, -1)]
    assert q == pytest.approx([rectangle_flow(h, w) * 1e-12] * 6, rel=2e-3)
    # a slot with round ends whose last straight side is left out is a polygon like any other
    t = np.linspace(-math.pi / 2, math.pi / 2, 15)
    slot = np.r_[np.c_[12 + 6 * np.sin(t), 40 + 6 * np.cos(t)], np.c_[12 - 6 * np.sin(t), 10 - 6 * np.cos(t)]]
    assert duct_flow(None, 1e-3, outline=slot, **ONE)["area_m2"] == pytest.approx((30 * 12 + math.pi * 36) * 1e-6, rel=0.01)


@pytest.mark.parametrize("thin, long, count", [(0.8, 160, 8), (0.45, 90, 5)])
def test_channels_thinner_than_a_pixel_keep_their_flow(thin, long, count):
    L = [box(8, 8, 6.25, 6.25)] + [box(thin, long, 15.5 + 2 * k, long / 2 + 2.25) for k in range(count)]
    r = duct_flow(None, 1e-3, outline=L, **ONE)
    q = np.array([rectangle_flow(8, 8)] + [rectangle_flow(thin, long)] * count) * 1e-12
    assert r["n_regions"] == count + 1 and r["region_flow_m3_s"] == pytest.approx(q, rel=0.01)
    assert r["flow_rate_m3_s"] == pytest.approx(q.sum(), rel=0.01) and not [t for t in r["notes"] if "channels" in t]


@pytest.mark.parametrize("w1, w2, wall", [(20, 24, 0.5), (15, 9, 0.2)])
def test_a_wall_thinner_than_a_pixel_still_parts_two_channels(w1, w2, wall):
    L = [box(24, w1, 14.25, 2.25 + w1 / 2), box(24, w2, 14.25, 2.25 + w1 + wall + w2 / 2)]
    r = duct_flow(None, 1e-3, outline=L, **ONE)
    assert r["n_regions"] == 2 and r["regions"][10, 5] == 1 and r["regions"][10, int(4 + w1 + wall)] == 2
    assert r["region_flow_m3_s"] == pytest.approx([rectangle_flow(24, w) * 1e-12 for w in (w1, w2)], rel=5e-3)


@pytest.mark.parametrize("thin, long, angle", [(0.6, 30, 0.0), (1.7, 24, 0.6), (3.0, 40, math.pi / 4)])
def test_a_thin_slot_from_its_outline_and_what_half_a_pixel_does(thin, long, angle):
    r = duct_flow(None, 1e-3, outline=box(thin, long, 25.3, 25.4, angle), **ONE)
    assert r["flow_rate_m3_s"] == pytest.approx(rectangle_flow(thin, long) * 1e-12, rel=6e-3)
    wider = rectangle_flow(thin + 1, long + 1) / rectangle_flow(thin, long) - 1
    assert r["wall_half_pixel_sensitivity"] == pytest.approx(wider, rel=0.1)


@pytest.mark.parametrize("n", [4, 7])
def test_half_a_pixel_across_a_diagonal_slot_in_a_mask(n):
    y, x = np.mgrid[-60:61, -60:61]
    w = 2 * (n + 0.5) / math.sqrt(2)
    r = duct_flow((abs(y + x) / math.sqrt(2) < w / 2) & (abs(y - x) / math.sqrt(2) < 30), 1e-3, **ONE)
    assert r["wall_half_pixel_sensitivity"] > 0.98 * (rectangle_flow(w + 1, 61) / rectangle_flow(w, 60) - 1)


@pytest.mark.parametrize("a, b", [(64, 16), (30, 14)])
def test_the_largest_wall_shear_does_not_depend_on_how_the_duct_lies(a, b):
    true = 1e-6 * a * a * b / (a * a + b * b)                              # at the ends of the short axis
    for angle in (0.0, 0.3, math.pi / 4, 1.2):
        t = np.arange(720) * math.pi / 360
        e = np.c_[b * np.sin(t), a * np.cos(t)] @ np.array([[math.cos(angle), math.sin(angle)], [-math.sin(angle), math.cos(angle)]])
        assert duct_flow(None, 1e-3, outline=e + a + 5.4, **ONE)["wall_shear_max_pa"] == pytest.approx(true, rel=0.01)


@pytest.mark.parametrize("h, w", [(16, 32), (40, 20)])
def test_the_wall_shear_of_walls_on_the_pixel_centres(h, w):
    r = [duct_flow(None, 1e-3, outline=box(h, w, h / 2 + 3 + d, w / 2 + 3 + d), **ONE) for d in (0, 0.25)]
    assert r[0]["wall_shear_max_pa"] == pytest.approx(r[1]["wall_shear_max_pa"], rel=5e-3)
    assert np.isfinite(r[0]["wall_shear_pa"]).sum() == 2 * (h - 1 + w - 1) - 4
    mean = r[0]["wall_shear_mean_pa"]
    assert mean < r[0]["wall_shear_max_pa"] < 2 * mean


def test_outlines_on_each_other_are_refused_and_walls_that_only_touch_are_not():
    a = box(20, 20, 12.25, 12.25)
    diamond = np.array([[2.0, 12], [12, 22], [22, 12], [12, 2]])
    for two in ([a, np.roll(box(20, 20, 12.25, 31.75), -1, 0)], [a, box(20, 8, 12.25, 22.25)], [a, np.roll(a, 1, 0)], [diamond, diamond[::-1]],
                [np.array([[2.0, 2], [12, 12], [22, 22], [22, 2], [12, 12], [2, 30]])]):
        with pytest.raises(ValueError, match="inside and outside"):
            duct_flow(None, 1e-3, outline=two, **ONE)
    side = duct_flow(None, 1e-3, outline=[a, box(20, 20, 12.25, 32.25)], **ONE)                 # a common wall without thickness
    assert side["n_regions"] == 2 and side["region_flow_m3_s"] == pytest.approx([rectangle_flow(20, 20) * 1e-12] * 2, rel=5e-3)
    ring = np.array([[2, 2], [2, 12], [8, 12], [8, 8], [16, 8], [16, 16], [8, 16], [8, 12], [2, 12], [2, 22], [22, 22], [22, 2]]) + 0.3
    assert "there and back" in " ".join(duct_flow(None, 1e-3, outline=ring, **ONE)["notes"])    # a body joined to the wall by a line
    assert "there and back" not in " ".join(side["notes"])
    block = duct_flow(None, 1e-3, outline=[a, box(6, 20, 5.25, 12.25)], **ONE)                  # a deposit along one whole wall
    assert block["area_m2"] == pytest.approx(280e-6) and block["flow_rate_m3_s"] == pytest.approx(rectangle_flow(14, 20) * 1e-12, rel=5e-3)

@pytest.mark.parametrize("height, wide, narrow, bar", [(20.4, 21.7, 2.9, 4.1), (28.3, 17.2, 4.4, 2.3)])
@pytest.mark.parametrize("turned", [False, True])
def test_a_body_from_wall_to_wall_makes_two_channels(height, wide, narrow, bar, turned):
    whole = wide + bar + narrow
    L = [box(height, whole, height / 2 + 3.3, whole / 2 + 3.6), box(height, bar, height / 2 + 3.3, wide + bar / 2 + 3.6)]
    L = [P[:, ::-1] for P in L] if turned else L
    q = np.array([rectangle_flow(height, w) for w in (wide, narrow)]) * 1e-12 / 1e-3
    G = 2600 * 1e-3 * 2 * (height + wide) * 1e-3 / (4 * 1000 * q[0])          # Reynolds number 2600 in the wide one
    with pytest.warns(RuntimeWarning, match="in channel 1 of 2"):
        r = duct_flow(None, 1e-3, outline=L, viscosity_pa_s=1e-3, pressure_gradient_pa_m=G, density_kg_m3=1000)
    assert r["n_regions"] == 2 and r["region_flow_m3_s"] == pytest.approx(q * G, rel=5e-3) and r["reynolds_number"] == pytest.approx(2600, rel=5e-3)
    assert r["wetted_perimeter_m"] == pytest.approx(2e-3 * (2 * height + wide + narrow)) and r["area_m2"] == pytest.approx(height * (wide + narrow) * 1e-6)
    spot = [(10, 10), (10, int(wide + bar + narrow / 2 + 3.6))]
    assert [r["regions"][p[::-1] if turned else p] for p in spot] == [1, 2]


@pytest.mark.parametrize("angle", [0.0, 1e-13, 1e-7, 33.0, 45.0, 90.0, 201.7])
@pytest.mark.parametrize("sizes, skew", [((14.2, 9.1, 2.3, 5.2), 1.7), ((9.6, 3.4, 0.4, 12.5), -0.8)])
def test_a_slanted_partition_at_any_angle_is_two_channels(angle, sizes, skew):
    h, a, b, c = sizes
    t = np.deg2rad(angle)
    turn = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
    frame, bar, left, right = [(np.array(p) - [h / 2, (a + b + c) / 2]) @ turn.T + [23.3, 24.6] for p in (
        [[0, 0], [0, a + b + c], [h, a + b + c], [h, 0]], [[0, a], [0, a + b], [h, a + b + skew], [h, a + skew]],
        [[0, 0], [0, a], [h, a + skew], [h, 0]], [[0, a + b], [0, a + b + c], [h, a + b + c], [h, a + b + skew]])]
    one = duct_flow(None, 1e-3, outline=[frame, bar], **ONE)
    two = duct_flow(None, 1e-3, outline=[left, right], **ONE)
    assert sorted(one["region_flow_m3_s"]) == pytest.approx(sorted(two["region_flow_m3_s"]), rel=1e-6)
    assert one["wetted_perimeter_m"] == pytest.approx(two["wetted_perimeter_m"]) and one["reynolds_number"] == two["reynolds_number"]


@pytest.mark.parametrize("bar", [box(20, 4, 12.3, 14.3), box(4, 24, 12.3, 14.3)])
def test_a_body_on_one_wall_only_keeps_one_channel(bar):
    body = bar.copy()
    k = 0 if np.ptp(bar[:, 0]) > np.ptp(bar[:, 1]) else 1
    body[bar[:, k] == bar[:, k].max(), k] -= 6                                # stops 6 pixels before the far wall
    r = duct_flow(None, 1e-3, outline=[box(20, 24, 12.3, 14.3), body], **ONE)
    side = [20, 24]
    assert r["n_regions"] == 1 and r["wetted_perimeter_m"] == pytest.approx(1e-3 * (2 * 44 + 2 * (side[k] - 6)))


@pytest.mark.parametrize("radius, inside", [((15.5, 7.2), 0.03), ((11.0, 9.4), 0.05)])
@pytest.mark.parametrize("edge", ["top", "bottom", "left"])
def test_an_opening_just_touching_the_border_of_the_photo_is_cut_off(radius, inside, edge):
    fs = pytest.importorskip("fullseye")
    y, x = np.mgrid[:44, :52]
    photo = np.clip((1 - np.hypot((y - radius[0] + inside) / radius[0], (x - 24.3) / radius[1])) * 7 + 0.5, 0, 1)
    photo = {"top": photo, "bottom": photo[::-1], "left": photo.T}[edge].copy()
    c = fs.apply(photo, "threshold_sub_pix", 0.6, 0.5, device="cpu")
    assert 0 < np.linalg.norm(c["cs"][0][0] - c["cs"][0][-1]) < 2.5
    with pytest.raises(ValueError, match="open: its ends"):
        duct_flow(None, 1e-3, outline=c, **ONE)


@pytest.mark.parametrize("move", [(0, 30), (25, 0)])
def test_contours_outside_their_own_photo_are_refused(move):
    c = {"shape": (42, 49), "cs": [np.r_[circle(9, 20.2, 24.4, 60), circle(9, 20.2, 24.4, 60)[:1]] + move]}
    with pytest.raises(ValueError, match="outside their own"):
        duct_flow(None, 1e-3, outline=c, **ONE)
    c["cs"][0] = c["cs"][0] - move
    assert duct_flow(None, 1e-3, outline=c, **ONE)["flow_rate_m3_s"] > 0


@pytest.mark.parametrize("h, w, rows", [(0.82, 0.92, 38), (0.6, 0.7, 31)])
def test_every_one_of_many_small_channels_has_its_flow(h, w, rows):
    L = [box(h, w, 2.5 + 1.4 * i, 2.5 + 1.4 * j) for i in range(rows) for j in range(22)]
    r = duct_flow(None, 1e-3, outline=L, **ONE)
    assert r["region_flow_m3_s"] == pytest.approx([rectangle_flow(h, w) * 1e-12] * len(L), rel=0.03)


@pytest.mark.parametrize("long, thin", [(9000.0, 0.02), (900.0, 0.004)])
def test_a_slit_thinner_than_any_cell_is_not_without_flow(long, thin):
    r = duct_flow(None, 1e-3, outline=box(thin, long, 3.503, long / 2 + 3.3), **ONE)
    assert r["flow_rate_m3_s"] == pytest.approx(rectangle_flow(thin, long) * 1e-12, rel=0.01) and "very thin" in " ".join(r["notes"])


@pytest.mark.parametrize("at, gap", [(10.84, 0.12), (9.4, 0.08)])
def test_a_throat_that_the_grid_can_not_show_is_told(at, gap):
    r, a, b, s = 4.2, at, at + gap, 18.7
    c, u, v, d = 4.1, 16.8, 24.2, 37.4
    rooms = np.array([[r, c], [r, u], [a, u], [a, v], [r, v], [r, d], [s, d], [s, v], [b, v], [b, u], [s, u], [s, c]])
    ans = duct_flow(None, 1e-3, outline=rooms, **ONE)
    assert ans["n_regions"] == 1 and "throat" in " ".join(ans["notes"])
    wide = rooms.copy()
    wide[rooms[:, 0] == b, 0] += 3
    assert "throat" not in " ".join(duct_flow(None, 1e-3, outline=wide, **ONE)["notes"])


@pytest.mark.parametrize("h, w", [(17, 31), (12, 24)])
def test_walls_on_the_pixel_centres_do_not_divide_by_zero(h, w):
    with np.errstate(all="raise"), warnings.catch_warnings():
        warnings.simplefilter("error")
        duct_flow(None, 1e-3, outline=box(h, w, h / 2 + 3, w / 2 + 4), **ONE)


@pytest.mark.parametrize("h, w, over", [(12, 20, 0.0015), (9, 14, 0.0008)])
def test_a_very_small_overlap_is_refused_also_among_large_channels(h, w, over):
    L = [box(h, w, 12.5, 14.5), box(h, w, 12.5, 14.5 + w - over), box(300, 300, 200, 200)]
    with pytest.raises(ValueError, match="inside and outside"):
        duct_flow(None, 1e-3, outline=L, **ONE)
    L[1] = box(h, w, 12.5, 14.5 + w)
    assert duct_flow(None, 1e-3, outline=L, **ONE)["n_regions"] == 3
