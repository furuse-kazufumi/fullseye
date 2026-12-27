# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Calculation against photographs: a right one is not blamed, a wrong one is seen, and what cannot be told is said."""
import numpy as np
import pytest
from scipy import ndimage as ndi

import cadphoto as Q

H, W, MM = 400, 500, 0.1


def photos(strain, seed=0, noise=0.01, stills=0):
    """Pattern drawn before and after a displacement u = strain * x (+ a shift), not by warping the first photograph."""
    rng = np.random.default_rng(seed)
    spots = rng.random((14000, 2)) * [W + 40, H + 40] - 20
    size, dark = rng.uniform(1.2, 2.2, len(spots)), rng.uniform(0.3, 1.0, len(spots))

    def draw(P):
        img = np.zeros((H, W))
        for (x, y), s, d in zip(P, size, dark):
            a, b, c, e = max(int(y) - 7, 0), min(int(y) + 8, H), max(int(x) - 7, 0), min(int(x) + 8, W)
            if a < b and c < e:
                img[a:b, c:e] += d * np.outer(np.exp(-0.5 * ((np.arange(a, b) - y) / s) ** 2), np.exp(-0.5 * ((np.arange(c, e) - x) / s) ** 2))
        return np.tanh(img)
    n = lambda: noise * rng.standard_normal((H, W))        # noqa: E731
    first = draw(spots)
    exx, eyy, exy = strain
    move = np.column_stack([exx * spots[:, 0] + exy * spots[:, 1] + 0.3, exy * spots[:, 0] + eyy * spots[:, 1] - 0.2])
    return first + n(), draw(spots + move) + n(), [first + n() for _ in range(stills)]


def field(strain):
    x, y = np.meshgrid(np.linspace(-2, 52, 15), np.linspace(-2, 42, 12))
    P = np.column_stack([x.ravel(), y.ravel()])
    e = np.array([[strain[0], strain[2]], [strain[2], strain[1]]])
    return {"nodes_mm": P, "displacement_mm": P @ e}


TRUE = (1.4e-3, -0.45e-3, 0.0)
KW = dict(mm_per_px=MM, origin_px=(0, 0), noise_pairs=4)


@pytest.fixture(scope="module")
def pair():
    return photos(TRUE, stills=3)


def test_right_and_wrong_calculation(pair):
    a, b, stills = pair
    r = Q.cad_compare_photo(a, b, field(TRUE), **KW)
    assert not r["difference_seen"] and r["strain_ratio"] == pytest.approx(1, abs=0.02)
    assert r["shift_px"] != (0, 0) and "repetitions" in r["limit_from"]
    wrong = Q.cad_compare_photo(a, b, field((1.7e-3, -0.55e-3, 0)), **KW)
    assert wrong["difference_seen"] and wrong["largest_difference"] > 2 * wrong["limit"]
    assert wrong["limit"] == pytest.approx(r["limit"], rel=0.35)           # the limit does not follow the result
    sheared = Q.cad_compare_photo(a, b, field((1.4e-3, -0.45e-3, 0.3e-3)), **KW, still_photos=stills)
    assert sheared["difference_seen"] and "3 photographs" in sheared["limit_from"] and np.nanmax(abs(sheared["squares"][2])) == sheared["largest_difference"]


def test_photographs_without_load_can_only_widen_what_counts_as_noise(pair):
    """Pictures of a part that did not move lack the error of reading between the pixels; 1 of 5 right calculations was blamed (2026-12-28)."""
    a, b, stills = pair
    plain = Q.cad_compare_photo(a, b, field(TRUE), **KW)
    quiet = Q.cad_compare_photo(a, b, field(TRUE), **KW, still_photos=stills)
    rng = np.random.default_rng(5)
    loud = Q.cad_compare_photo(a, b, field(TRUE), **KW, still_photos=[s + 0.04 * rng.standard_normal(s.shape) for s in stills])
    for r in (quiet, loud):
        assert (r["smallest_strain"] / r["limit"] >= plain["smallest_strain"] / plain["limit"] * (1 - 2.3e-10)).all()
        assert (abs(r["squares"]) <= abs(plain["squares"]) * (1 + 2.3e-10))[np.isfinite(plain["squares"])].all()
    assert (loud["smallest_strain"] > 1.5 * plain["smallest_strain"]).all()             # noisy pictures without load do count


def test_size_of_the_stress_needs_the_load(pair):
    a, b, _ = pair
    calc = dict(field(TRUE), young_mpa=70e3, poisson=0.33, load_n=np.array([1000.0, 0, 0]))
    r = Q.cad_compare_photo(a, b, calc, **KW)
    assert not r["stress_size_checked"] and "no measured load" in r["stress_size_reason"]
    assert np.nanmean(r["stress_photo_mpa"]) == pytest.approx(98.0, rel=0.03)               # 70000 / (1 - 0.33 ** 2) * (1.4 - 0.33 * 0.45) e-3
    r = Q.cad_compare_photo(a, b, calc, **KW, measured_load_n=1005)
    assert r["stress_size_checked"] and r["load_ratio"] == pytest.approx(1.005)
    r = Q.cad_compare_photo(a, b, calc, **KW, measured_load_n=1100)
    assert not r["stress_size_checked"] and "1.100 times" in r["stress_size_reason"]


def test_csv_of_another_program(pair, tmp_path):
    a, b, _ = pair
    f = field(TRUE)
    P, U = f["nodes_mm"], f["displacement_mm"]
    file = tmp_path / "other.csv"
    n = len(P)
    rows = np.vstack([np.column_stack([np.arange(n), P, np.zeros(n), 9 * U]), np.column_stack([np.arange(n), P, np.full(n, 4.0), U])])        # the hidden face moves differently
    np.savetxt(file, rows, delimiter=",", header="Node,X,Y,Z,Ux,Uy", comments="")
    r = Q.cad_compare_photo(a, b, str(file), **KW)
    assert not r["difference_seen"] and r["stress_photo_mpa"] is None and r["strain_ratio"] == pytest.approx(1, abs=0.02)
    file.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="must name the columns"):
        Q.cad_compare_photo(a, b, str(file), **KW)


def test_region_and_refusals(pair):
    a, b, stills = pair
    region = np.ones((H, W), bool)
    region[180:220, 230:270] = False
    ok = Q._usable(region)
    assert not ok[180 - 20, 250] and ok[180 - 21, 250] and not ok[19, 100] and ok[20, 100]          # the band that stress_from_strain marks
    with pytest.raises(ValueError, match="at least 3"):
        Q.cad_compare_photo(a, b, field(TRUE), **KW, still_photos=stills[:2])
    with pytest.raises(ValueError, match="no place is left"):
        Q.cad_compare_photo(a, b, field(TRUE), mm_per_px=MM, origin_px=(5000, 0))
    with pytest.raises(ValueError, match="has the size"):
        Q.cad_compare_photo(a, b[:-1], field(TRUE), **KW)
    assert ndi.label(ok)[1] == 1


# --------------------------------------------------------------------------- #
# movement, light, places without a value
# --------------------------------------------------------------------------- #
N = 280


def pattern(seed=67):
    t = ndi.gaussian_filter(np.random.default_rng(seed).standard_normal((N, N)), 1.6)
    return 0.45 + 0.3 * np.tanh(1.5 * t / t.std())


def affine(img, M, shift=(0.0, 0.0)):
    """The picture moved by position -> M position + shift about its middle; looked up, not measured."""
    y, x = np.indices(img.shape, dtype=float) - (N - 1) / 2
    q = np.stack([x - shift[0], y - shift[1]], -1) @ np.linalg.inv(M).T + (N - 1) / 2
    return ndi.map_coordinates(img, [q[..., 1], q[..., 0]], order=5, mode="mirror")


def even(gradient):
    x, y = np.meshgrid(np.linspace(-16, 16, 9), np.linspace(-16, 16, 9))
    P = np.column_stack([x.ravel(), y.ravel()])
    return {"nodes_mm": P, "displacement_mm": P @ np.asarray(gradient).T}


def noisy(img, seed, size=0.002):
    return img + size * np.random.default_rng(seed).standard_normal(img.shape)


MID = dict(mm_per_px=0.1, origin_px=((N - 1) / 2,) * 2, noise_pairs=4)


@pytest.mark.parametrize("degrees", (-5.0, 1.0, 2.5))
def test_a_turned_part_is_not_a_strained_one(degrees):
    """A turn has no strain; a stretch of cos(turn) - 1, which adding a small turn needs to look right, is wrong and is seen (review REV138A, 5)."""
    a = np.radians(degrees)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    img = pattern()
    first, second = noisy(img, 1), noisy(affine(img, R, (3.0, -2.0)), 2)
    r = Q.cad_compare_photo(first, second, even(np.zeros((2, 2))), **MID)
    assert not r["difference_seen"] and r["turn_deg"] == pytest.approx(degrees, abs=0.005) and r["shift_px"] == pytest.approx((3, -2), abs=0.03)
    assert np.nanmedian(r["strain_photo"], axis=(1, 2)) == pytest.approx([0, 0, 0], abs=3e-5)
    assert Q.cad_compare_photo(first, second, even((np.cos(a) - 1) * np.eye(2)), **MID)["difference_seen"]


def test_other_light_is_not_a_strain_and_other_strain_is_seen():
    G = np.array([[1.4e-3, 0], [0, -0.45e-3]])
    img = pattern()
    x = np.linspace(-0.5, 0.5, N)
    first = np.uint8(np.rint(255 * noisy(img, 1)))
    second = np.uint8(np.rint(255 * noisy(0.8 * (1 + 0.2 * x) * affine(img, np.eye(2) + G, (2, 1)) + 0.05, 2)))
    calc = dict(even(G), young_mpa=70e3, poisson=0.33, load_n=np.array([1000.0, 0, 0]))
    r = Q.cad_compare_photo(first, second, calc, **MID, measured_load_n=1000)
    assert not r["difference_seen"] and r["measured_share"] > 0.98 and r["strain_ratio"] == pytest.approx(1, abs=0.03)
    assert r["stress_size_checked"] and "thickness" in r["stress_size_reason"]
    text = " ".join(r["notes"])
    assert "factors that cancel" in text and "far from the picture" in text and "microstrain" in text and "times the calculated" not in text
    assert (r["smallest_strain"] > 1e-6).all() and (r["smallest_strain"] < 0.3 * 1.4e-3).all()                                     # below the error of the wrong one
    wrong = Q.cad_compare_photo(first, second, dict(calc, displacement_mm=1.3 * calc["displacement_mm"]), **MID, measured_load_n=1000)
    text = " ".join(wrong["notes"])
    assert wrong["difference_seen"] and "times the calculated" in text and "warmer" in text
    assert not wrong["stress_size_checked"] and "another strain" in wrong["stress_size_reason"]


def test_what_could_not_be_measured_is_said():
    img = pattern()
    second = noisy(affine(img, np.eye(2), (0.4, 0.3)), 2)
    second[95:200, 90:190] = noisy(pattern(5), 3)[95:200, 90:190]          # the pattern came off there
    r = Q.cad_compare_photo(noisy(img, 1), second, even(np.zeros((2, 2))), **MID)
    assert r["measured_share"] < 0.9 and not r["usable"][120:175, 115:165].any()
    text = " ".join(r["notes"])
    assert "could not be measured" in text and "not ruled out" in text
    with pytest.raises(ValueError, match="same part"):
        Q.cad_compare_photo(noisy(img, 1), noisy(pattern(6), 2), even(np.zeros((2, 2))), **MID)


# --------------------------------------------------------------------------- #
# where nothing was compared, differences between two squares, factors that cannot be told (review REV138C, 2, 6, 10)
# --------------------------------------------------------------------------- #
def sheared(img, shift_of_row):
    """Every row moved along x by a given number of pixels."""
    y, x = np.indices(img.shape, dtype=float)
    return ndi.map_coordinates(img, [y, x - shift_of_row(y)], order=5, mode="mirror")


def rows_only(last_row):
    """A calculation without strain that ends at a row of the picture."""
    x, y = np.meshgrid(np.linspace(-16, 16, 9), np.linspace(-16, (last_row - (N - 1) / 2) * 0.1, 9))
    return {"nodes_mm": np.column_stack([x.ravel(), y.ravel()]), "displacement_mm": np.zeros((x.size, 2))}


def test_a_part_beyond_the_calculation_is_said_not_to_be_compared():
    img = pattern()
    first, second = noisy(img, 1), noisy(sheared(img, lambda y: 0.008 * np.maximum(y - 175, 0)), 2)      # +4000 microstrain below row 175
    whole = np.ones((N, N), bool)
    r = Q.cad_compare_photo(first, second, rows_only(172), **MID, region=whole)
    assert r["measured_share"] == pytest.approx((172 - 40) / (N - 40), abs=0.03) and r["outside_share"] == pytest.approx(1 - r["measured_share"], abs=0.02)
    assert r["not_compared"][200:250, 50:200].all() and not r["difference_seen"] and "nothing can be said about the rest" in r["answer"]
    text = " ".join(r["notes"])
    assert "no calculation" in text and "nothing is known" in text
    r = Q.cad_compare_photo(first, second, rows_only(172), **MID)
    assert "covers 62 % of the picture and no region was given" in " ".join(r["notes"])
    r = Q.cad_compare_photo(first, second, rows_only(300), **MID, region=whole)
    assert r["difference_seen"] and r["outside_share"] == 0 and "no calculation" not in " ".join(r["notes"])


def test_a_hole_of_the_calculation_is_not_filled():
    """The nodes go round a hole; the elements say that nothing was calculated in it, although the photograph shows material there."""
    img = pattern()
    x, y = np.meshgrid(np.linspace(-16, 16, 17), np.linspace(-16, 16, 17))
    T = np.array([t for k in range(16) for i in range(16) for a in [17 * k + i] if not (5 <= k < 11 and 5 <= i < 11) for t in ((a, a + 1, a + 18), (a, a + 18, a + 17))])
    calc = {"nodes_mm": np.column_stack([x.ravel(), y.ravel()]), "displacement_mm": np.zeros((x.size, 2)), "elements": T}
    r = Q.cad_compare_photo(noisy(img, 1), noisy(img, 2), calc, **MID, region=np.ones((N, N), bool))
    assert not r["usable"][100:180, 100:180].any() and r["outside_share"] == pytest.approx(160 ** 2 / 240 ** 2, abs=0.04)


def test_a_difference_across_the_border_of_two_squares():
    img = pattern()
    first = noisy(img, 1)
    half = (N - 40) / 2
    for turn in (0.0, 0.25, 0.5, 0.75):                    # the squares are laid over rows 20 to 259; at 0 a wave of shear has its nodes in the middle of the first ones
        second = noisy(sheared(img, lambda y: 0.03 * np.sin(np.pi * ((y - 20) / half + turn))), 2)
        r = Q.cad_compare_photo(first, second, even(np.zeros((2, 2))), **MID)
        assert r["difference_seen"] and r["largest_difference"] > 5 * r["limit"]
    n = np.array(r["squares"].shape[1:])
    assert (n % 2 == 1).all() and (n >= 3).all()


def test_no_factor_without_a_calculated_strain():
    a = np.radians(2)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    img = pattern()
    still = dict(even(np.zeros((2, 2))), young_mpa=70e3, poisson=0.33, load_n=np.array([100.0, 0, 0]))
    r = Q.cad_compare_photo(noisy(img, 1), noisy(affine(img, R, (2, -1)), 2), still, **MID, measured_load_n=100)
    text = " ".join(r["notes"])
    assert np.isnan(r["strain_ratio"]) and "times the calculated" not in text and "no factor" in text
    assert not r["stress_size_checked"] and "too small" in r["stress_size_reason"]
