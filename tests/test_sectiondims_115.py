"""Bores and bends checked against closed forms. / 丸穴と曲げ寸法を閉形式で確かめる。"""
import json
import math

import numpy as np
import pytest

import sectiondims as S


def circle(c, r, n=360):
    a = 2 * np.pi * np.arange(n) / n
    return np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], 1)


def test_holes():
    plate = np.array([[-40, -20], [40, -20], [40, 20], [-40, 20]], float)
    h1, h2, h3 = circle((-20, 0), 5)[::-1], circle((15, 5), 4)[::-1], circle((30, -10), 3, n=12)[::-1]
    r = S.section_holes([plate, h1, h2, h3])
    d = sorted(h["diameter_mm"] for h in r["holes"])
    assert [h["roundness_resolved"] for h in r["holes"]] == [True, True, False]
    assert d == pytest.approx([6, 8, 10], rel=1e-9)
    cd = np.array(r["centre_distance_mm"])
    assert cd[0, 1] == pytest.approx(math.hypot(35, 5), rel=1e-9)
    lig = np.array(r["ligament_mm"])
    assert lig[0, 1] == pytest.approx(math.hypot(35, 5) - 9, rel=1e-9)
    assert sorted(r["edge_distance_mm"]) == pytest.approx([7, 11, 15], rel=1e-9)
    json.loads(json.dumps(r))
    with pytest.raises(ValueError, match="no round hole"):
        S.section_holes([plate])
