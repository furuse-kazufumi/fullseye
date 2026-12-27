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
    assert not ok[180 - 31, 250] and ok[180 - 32, 250] and not ok[39, 100] and ok[40, 100]
    with pytest.raises(ValueError, match="at least 3"):
        Q.cad_compare_photo(a, b, field(TRUE), **KW, still_photos=stills[:2])
    with pytest.raises(ValueError, match="no place is left"):
        Q.cad_compare_photo(a, b, field(TRUE), mm_per_px=MM, origin_px=(5000, 0))
    with pytest.raises(ValueError, match="has the size"):
        Q.cad_compare_photo(a, b[:-1], field(TRUE), **KW)
    assert ndi.label(ok)[1] == 1
