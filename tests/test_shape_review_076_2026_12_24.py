"""形の作図の寸法が、手で直した多角形の頂点に従う(独立レビューの SHAPE-06)。"""
import copy
import math

import numpy as np
import pytest

import shapedraw as D
import shapefeat as F
from shapescene import Scene, odd_scene


@pytest.fixture(scope="module")
def hexagon():
    s = Scene(320, 320, 0.2)
    s.polygon([(160 + 50 * math.cos(math.radians(60 * k)), 160 + 50 * math.sin(math.radians(60 * k)))
               for k in range(6)], 0.9)
    t = F.detect_shapes(np.clip(s.image(blur=0.7, noise=0.005), 0, 1))
    assert [x for x in t["shapes"] if x["type"] == "polygon"][0]["regular"]
    return t


def _poly(t):
    return [x for x in t["shapes"] if x["type"] == "polygon"][0]


def _scaled(t, k):
    t = copy.deepcopy(t)
    p = _poly(t)
    V = np.array(p["vertices"])
    m = V.mean(0)
    p["vertices"] = (m + k * (V - m)).tolist()
    return t


def _texts(d):
    return [e["text"] for e in d["entities"] if e["type"] == "text"]


def test_the_drawing_follows_scaled_vertices(hexagon):
    # SHAPE-06: 一辺 50 の六角形の頂点を中心から 1.5 倍にしても、作図の寸法は元の 86.6・100.0 のままだった
    texts = _texts(D.shapes_drawing(_scaled(hexagon, 1.5)))
    assert "6 sides, across flats 129.9" in texts and "150.0" in texts
    assert "6 sides, across flats 86.6" not in texts and "100.0" not in texts


def test_relations_refresh_the_sizes_of_edited_vertices(hexagon):
    p = _poly(F.shapes_relations(_scaled(hexagon, 1.5)))
    assert p["size"]["across_flats"] == pytest.approx(1.5 * _poly(hexagon)["size"]["across_flats"], rel=1e-4)
    assert p["size"]["extent_x"] == pytest.approx(1.5 * _poly(hexagon)["size"]["extent_x"], rel=1e-4)
    assert p["size_sd"].get("across_flats") is None


def test_an_edit_that_breaks_the_symmetry_drops_the_regular_sizes(hexagon):
    t = copy.deepcopy(hexagon)
    p = _poly(t)
    V = np.array(p["vertices"])
    m = V.mean(0)
    V[0] = m + 1.4 * (V[0] - m)
    p["vertices"] = V.tolist()
    q = _poly(F.shapes_relations(t))
    assert q["regular"] is False and "across_flats" not in q["size"] and "side" not in q["size"]


def test_unedited_tables_keep_their_sizes():
    t = F.detect_shapes(np.clip(odd_scene().image(blur=0.7, noise=0.005), 0, 1))
    rows = t["shapes"]
    assert rows
    for s in rows:
        assert F._fresh_sizes(s, 1.0)["size"] == s["size"], s["id"]
