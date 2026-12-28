# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The 3-D window names the place that was pointed at, and keeps the numbers of the data.

The truth is a ray through the middle of a pixel, cut with every triangle by the formula of Moeller and Trumbore: written here, from the
definition of the camera, without any function of the viewer. In parallel and in perspective, near 0 and at coordinates of a million."""
from __future__ import annotations

import math
import os

import numpy as np
import pytest

import fullseye_view3d as v3

W, H = 90, 70
FAR = np.array([1.0e6, -2.0e6, 5.0e5])


def axes(yaw, pitch, roll=0.0):
    """Right, down, away for a camera that is turned by *yaw* and looks up by *pitch* degrees, from three plain rotations."""
    a, b, c = np.radians([yaw, pitch, roll])
    away = np.array([math.sin(a) * math.cos(b), math.cos(a) * math.cos(b), math.sin(b)])
    right = np.array([math.cos(a), -math.sin(a), 0.0])
    down = np.cross(away, right)
    return math.cos(c) * right - math.sin(c) * down, math.sin(c) * right + math.cos(c) * down, away


def ray(cam, origin, col, row, w=W, h=H):
    """``(start, direction, nearest)`` in the numbers of the data; a step of 1 along the direction goes 1 away from the viewer."""
    right, down, away = axes(cam.yaw, cam.pitch, cam.roll)
    x, y = col + 0.5 - w / 2, row + 0.5 - h / 2
    if cam.eye is None:
        pixels = 0.45 * min(w, h) * cam.zoom / cam.radius
        return origin + cam.center + (x - cam.pan[0]) / pixels * right + (y - cam.pan[1]) / pixels * down, away, -math.inf
    focal = 0.5 * min(w, h) / math.tan(math.radians(cam.fov / 2))
    return origin + cam.eye, x / focal * right + y / focal * down + away, 1e-3 * cam.radius


def meet(corners, start, way):
    """Distance along the ray to every triangle (inf: not met) and how far inside of it the ray goes through."""
    a, u, v = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    p = np.cross(way, v)
    det = np.einsum("ij,ij->i", u, p)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = start - a
        b = np.einsum("ij,ij->i", s, p) / det
        q = np.cross(s, u)
        c, t = q @ way / det, np.einsum("ij,ij->i", v, q) / det
    inside = np.minimum(np.minimum(b, c), 1 - b - c)
    return np.where(inside >= 0, t, np.inf), inside


def soup(seed, n=40, middle=10, size=6):
    rng = np.random.default_rng(seed)
    corners = rng.uniform(-middle, middle, (n, 1, 3)) + rng.uniform(-size, size, (n, 3, 3))
    return corners.reshape(-1, 3), np.arange(3 * n).reshape(-1, 3)


def cameras(scene):
    r = scene.radius
    yield v3.Camera(33.0, -21.0, np.array([1.0, 2.0, -0.5]), r, 1.3, (3.0, -4.0), roll=20.0)
    yield v3.Camera(0.0, 0.0, np.zeros(3), r, 1.0, (0.0, 0.0))
    yield v3.Camera(20.0, 10.0, np.zeros(3), r, 1.0, (0.0, 0.0), np.array([-0.4 * r, -1.1 * r, 0.3]))      # all of it before the eye
    yield v3.Camera(140.0, -15.0, np.zeros(3), r, 1.0, (0.0, 0.0), np.array([0.5, -1.0, 0.7]))        # in the middle of it


@pytest.mark.parametrize("shift", [np.zeros(3), FAR], ids=["near 0", "at a million"])
@pytest.mark.parametrize("number", range(4))
def test_every_pixel_shows_and_names_what_the_ray_meets_first(number, shift):
    V, F = soup(number) if number < 3 else soup(number, 14, 5, 15)      # large ones around the eye
    V = V + shift
    scene = v3.Scene(v3.pack((V, F), kind="mesh"))
    cam = list(cameras(scene))[number]
    _, index = scene.draw(cam, W, H)
    corners, checked, behind = V[F], 0, 0
    _, _, away = axes(cam.yaw, cam.pitch)
    for row in range(0, H, 2):
        for col in range(0, W, 2):
            start, way, near = ray(cam, scene.origin, col, row)
            t, inside = meet(corners, start, way)
            t = np.where(t > near, t, np.inf)
            order = np.argsort(t)
            if np.nanmin(abs(inside)) < 1e-4 or t[order[1]] < t[order[0]] + 1e-3 or abs(t[order[0]] - near) < 1e-3:
                continue                                         # on an edge, or two at one depth: rounding decides
            if not np.isfinite(t[order[0]]):
                assert index[row, col] == -1 and scene.under(index, cam, W, H, 1.0, col, row) is None
                continue
            assert index[row, col] == order[0]
            hit = scene.under(index, cam, W, H, 1.0, col, row)
            np.testing.assert_allclose(hit["at"], start + t[order[0]] * way, atol=2e-4, rtol=0)      # 32-bit corners: 1e-6 of 20
            checked += 1
            behind += cam.eye is not None and ((corners[order[0]] - scene.origin - cam.eye) @ away).min() < 0
    assert checked > 200
    assert (behind > 100) == (number == 3)


def test_a_mesh_of_a_million_units_is_named_as_exactly():
    V, F = soup(7)
    scene = v3.Scene(v3.pack((V * 1e5, F), kind="mesh"))
    for cam in list(cameras(scene))[:3:2]:
        _, index = scene.draw(cam, W, H)
        rows, cols = np.nonzero(index >= 0)
        asked = 0
        for row, col in list(zip(rows, cols))[::37]:
            start, way, _ = ray(cam, scene.origin, col, row)
            t, inside = meet((V * 1e5)[F[index[row, col]]][None], start, way)
            if inside[0] > 1e-3:
                asked += 1
                np.testing.assert_allclose(scene.under(index, cam, W, H, 1.0, col, row)["at"], start + t[0] * way, atol=20, rtol=0)
        assert asked > 20


def test_the_part_before_the_eye_of_a_triangle_is_drawn_with_its_colours_and_lines():
    V = np.array([[-1.0, -1.0, -1.0], [1.0, 4.0, -1.0], [0.0, 4.0, 2.0]])
    scene = v3.Scene(v3.pack((V, [[0, 1, 2]]), colors=np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255]], np.uint8), kind="mesh"))
    cam = v3.Camera(0.0, 0.0, np.zeros(3), scene.radius, 1.0, (0.0, 0.0), scene.place(np.zeros(3)))
    rgb, index = scene.draw(cam, 200, 200)
    start, way, _ = ray(cam, scene.origin, 100, 100, 200, 200)
    t, _ = meet(V[None], start, way)
    weights = np.linalg.solve(V.T, start + t[0] * way)
    assert index[100, 100] == 0 and weights.min() > 0.3
    np.testing.assert_allclose(rgb[100, 100] / rgb[100, 100].sum(), weights, atol=0.01)
    lined, _ = scene.draw(cam, 200, 200, wire=True)
    changed = (lined != rgb).any(axis=2)
    assert 0 < changed.sum() < 0.1 * (index >= 0).sum()          # the edges, not the cut and not the seam between the two pieces
    off = []
    for row, col in np.argwhere(changed):
        start, way, _ = ray(cam, scene.origin, col, row, 200, 200)
        planes = [np.cross(V[i], V[j]) for i, j in ((0, 1), (1, 2), (2, 0))]
        off.append(min(abs(way @ n) / math.hypot(n[0], n[2]) for n in planes) * 100 / math.tan(math.radians(35)))
    assert max(off) < 0.56


def test_colours_between_corners_are_right_in_perspective():
    V = np.array([[-2.0, 2.0, -1.0], [2.0, 9.0, -1.0], [0.0, 4.0, 2.0]])
    scene = v3.Scene(v3.pack((V, [[0, 1, 2]]), colors=np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255]], np.uint8), kind="mesh"))
    cam = v3.Camera(0.0, 0.0, np.zeros(3), scene.radius, 1.0, (0.0, 0.0), scene.place(np.zeros(3)))
    rgb, _ = scene.draw(cam, 200, 200)
    start, way, _ = ray(cam, scene.origin, 100, 100, 200, 200)
    t, _ = meet(V[None], start, way)
    np.testing.assert_allclose(rgb[100, 100] / rgb[100, 100].sum(), np.linalg.solve(V.T, t[0] * way), atol=0.01)


@pytest.mark.parametrize("third, depth", [((0.0, 2.0, 0.0), 0.0), ((0.0, -2.0, 0.0), -1.0)], ids=["corner behind", "corner in front"])
@pytest.mark.parametrize("roll", [0.0, 30.0, 90.0])
def test_a_plate_seen_from_the_side_is_named_where_the_mouse_is(third, depth, roll):
    V = np.array([[-2.0, 0.0, 0.0], [2.0, 0.0, 0.0], third]) + FAR
    scene = v3.Scene(v3.pack((V, [[0, 1, 2]]), kind="mesh"))
    cam = v3.Camera(0.0, 0.0, scene.place(FAR), scene.radius, 1.0, (0.0, 0.0), roll=roll)
    _, index = scene.draw(cam, 400, 400)
    x, y, _, _ = cam.project(scene.place(FAR + [1.0, 0, 0])[None], 400, 400)
    col, row = int(x[0]), int(y[0])
    assert index[row, col] == 0
    at = scene.under(index, cam, 400, 400, 1.0, col, row)["at"] - FAR
    start, _, _ = ray(cam, scene.origin, col, row, 400, 400)
    pixel = scene.radius / (0.45 * 400)
    assert abs(at[0] - (start - FAR)[0]) < 1.01 * pixel and abs(at[0] - 1) < 1.5 * pixel      # the line is a pixel wide
    assert at[1] == pytest.approx(depth * (2 - at[0]) if depth else 0.0, abs=1e-6) and at[2] == pytest.approx(0, abs=1e-6)
    if not roll:
        assert at[0] == pytest.approx((start - FAR)[0], abs=1e-6)


def test_of_two_points_the_nearer_one_is_seen_however_wide_the_scan_is():
    cloud = np.array([[0, 1, 0], [0, 0, 0], [0, 1, 0], [-500000, -1000, 0], [500000, 1000000, 0]], float)
    scene = v3.Scene(v3.pack(cloud, kind="points", values=np.arange(5), dot=5))
    for order in (scene, v3.Scene(v3.pack(cloud[[1, 0, 2, 3, 4]], kind="points", values=[1, 0, 2, 3, 4], dot=5))):
        cam = v3.Camera(0.0, 0.0, order.place([0, 500000, 0]), order.radius, 1.0, (0.0, 0.0))
        _, index = order.draw(cam, 400, 400)
        assert order.under(index, cam, 400, 400, 1.0, 200, 200)["value"] == 1
    P = np.random.default_rng(3).uniform(-1, 1, (4000, 3)) * (1, 1, 1e-5)                         # all in 1 of 65536 parts of the depth
    x, y, z = 20 * (P[:, 0] + 1), 20 * (P[:, 1] + 1), np.append(P[:-1, 2], 5.0)
    for dot in (1, 2, 3, 5):
        index, best = v3.raster_points(x, y, z, 40, 40, dot), np.full((40, 40), -1)
        r = np.arange(dot) - 0.5 * (dot - 1)
        for i in np.argsort(-z, kind="stable"):
            for a, b in np.argwhere(r[:, None] ** 2 + r ** 2 <= 0.25 * dot * dot):
                row, col = math.floor(y[i] - 0.5 * dot + 0.5) + a, math.floor(x[i] - 0.5 * dot + 0.5) + b
                if 0 <= row < 40 and 0 <= col < 40:
                    best[row, col] = i
        assert (index == best).all()


def plates(*depths, wide=1.0):
    V = np.concatenate([np.array([[-wide, d, -wide], [wide, d, -wide], [0, d, wide]], float) for d in depths])
    return V, np.arange(len(V)).reshape(-1, 3)


def test_of_two_plates_the_nearer_one_is_seen_and_two_in_one_place_are_not_speckled():
    for depths, first in (((0, 1, 1e6), 0), ((1, 0, 1e6), 1), ((0.25, 1e6, 0.5, 0), 3)):
        scene = v3.Scene(v3.pack(plates(*depths, wide=2e3), kind="mesh"))
        cam = v3.Camera(0.0, 0.0, scene.place([0, 0, 0]), scene.radius, 400.0, (0.0, 0.0))
        _, index = scene.draw(cam, 200, 200)
        assert set(np.unique(index[index >= 0])) <= {first, int(np.argmax(depths))} and index[100, 100] == first
    V, F = soup(5, 1)
    scene = v3.Scene(v3.pack((V, np.array([[0, 1, 2], [2, 1, 0]])), kind="mesh"))
    pictures = [scene.draw(cam, W, H)[1] for cam in list(cameras(scene))[:3]]
    assert [len(np.unique(index[index >= 0])) for index in pictures] == [1, 1, 1]


# --------------------------------------------------------------------------- #
# numbers                                                                      #
# --------------------------------------------------------------------------- #
def test_values_and_numbers_of_groups_stay_what_they_are():
    P = np.eye(3)
    big = [1e8, 1e8 + 1, 1e8 + 2]
    scene = v3.Scene(v3.pack(P, kind="points", values=big, limits=[big[0], big[2]], cmap="gray"))
    assert scene.arrays["values"].tolist() == big and scene.rgb[:, 0].tolist() == [0, 127, 255]
    for ids in ([2 ** 31, 2 ** 31 + 1, 2 ** 31 + 2], [-5, 0, 7], [2 ** 62, 2 ** 62 + 1, 5], [2 ** 63, 2 ** 64 - 1, 0], [-2 ** 63, 1, 2]):
        kind = np.uint64 if max(ids) >= 2 ** 63 else np.int64
        scene = v3.Scene(v3.pack(P, kind="points", values=np.array(ids, kind), labels=True))
        assert [int(v) for v in scene.arrays["values"]] == ids and scene.meta["groups"] == sum(i >= 0 for i in ids)
        assert (scene.rgb == [v3._NONE if i < 0 else v3._GROUPS[i % 10] for i in ids]).all()
    assert v3.pack(P, kind="points", values=np.array([1, 2, 3], np.uint8))["arrays"][1].dtype == np.int32
    assert v3.pack(P, kind="points", values=np.array([1, 2, 3], np.float32))["arrays"][1].dtype == np.float32
    counts = np.array([2 ** 53 + 1, 2 ** 53 + 2, 2 ** 53 + 4])
    assert v3.pack(P, kind="points", values=counts, cmap="gray")["arrays"][1].tolist() == counts.tolist()
    with pytest.raises(ValueError, match="64 bits"):
        v3.pack(P, kind="points", values=[1e30, 1, 2], labels=True)


def test_labels_beside_each_other_have_different_words_on_the_scale():
    for low, high in ((1e8, 1e8 + 2), (1e6, 1e6 + 1), (0, 1), (-3e9, 3e9), (1e-7, 3e-7)):
        words = [v3._between(low + (high - low) * i / 4, low, high) for i in range(5)]
        assert len(set(words)) == 5
        np.testing.assert_allclose([float(w) for w in words], np.linspace(low, high, 5), atol=0.06 * (high - low))
    assert "1000000 to 1000002" in v3.pack(np.array([[1e6, 1e6 + 1], [1e6 + 2, 1e6]]), kind="height")["meta"]["data"]


@pytest.fixture(scope="module")
def qt():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([]), QtCore, QtGui, QtWidgets, QtTest


@pytest.fixture
def pane(qt):
    _, QtCore, QtGui, QtWidgets, _ = qt
    made = v3.pane_class(QtWidgets, QtGui, QtCore)()
    made.resize(400, 400)
    yield made
    made.release()
    made.deleteLater()


def click(qt, pane, point):
    _, QtCore, _, _, QtTest = qt
    pane._now()
    x, y, _, _ = pane.camera().project(pane.scene.place(point)[None], pane.width(), pane.height())
    QtTest.QTest.mouseClick(pane, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(round(x[0]), round(y[0])))
    return pane.marked()


POINTS = np.array([[1000000.375, 0, 0], [1000002.375, 0, 0], [1000001.375, 0, 1]])


def test_a_mark_has_all_digits_and_its_words_only_the_known_ones(qt, pane):
    pane.set_content(v3.pack(POINTS, kind="points", values=[10, 20, 30], view="front"), 1)
    assert click(qt, pane, POINTS[0]) == {"point": POINTS[0].tolist(), "value": 10}
    assert pane.mark_words() == ["1000000.375", "0", "0"]
    pane.set_view(at=(1000001.125, 0, 0.5), zoom=3)
    assert pane.view()["at"] == [1000001.125, 0, 0.5]
    small = np.array([[12.3, 0, 0], [0.1, 0, 0], [3, 0, 5]])
    pane.set_content(v3.pack(small, kind="points", view="front"), 2, keep=False)
    np.testing.assert_allclose(click(qt, pane, small[0])["point"], small[0], atol=1e-6)
    assert pane.mark_words() == ["12.3", "0", "0"]


def test_a_mark_tells_what_lies_there_now(qt, pane):
    def show(value, serial, **more):
        pane.set_content(v3.pack(value, view="front", **more), serial, keep=True)
        return pane.marked()
    show(POINTS, 1, kind="points", values=[10, 20, 30])
    click(qt, pane, POINTS[0])
    assert show(POINTS, 2, kind="points", values=[110, 120, 130])["value"] == 110
    assert show(POINTS[::-1], 3, kind="points", values=[7.5, 8.5, 9.5])["value"] == 9.5           # another order of the rows
    moved = show(POINTS + [[0.25, 0, 0], [0, 0, 0], [0, 0, 0]], 4, kind="points", values=[1, 2, 3])
    assert moved == {"point": POINTS[0].tolist()}                # no point is there any more: the place without a value
    assert show(POINTS, 5, kind="points")["point"] == POINTS[0].tolist()
    assert show(POINTS, 6, kind="points", values=[4, 5, 6])["value"] == 4


def test_a_mark_on_a_mesh_and_on_a_height_map_follows_too(qt, pane):
    V = np.array([[0, 0, 0], [4, 0, 0], [4, 0, 4], [0, 0, 4]], float)
    F = np.array([[0, 1, 2], [0, 2, 3]])
    pane.set_content(v3.pack((V, F), kind="mesh", values=[1.5, 2.5], view="front"), 1)
    assert click(qt, pane, np.array([3.0, 0, 1.0]))["value"] == 1.5
    pane.set_content(v3.pack((V, F[::-1]), kind="mesh", values=[20.0, 10.0], view="front"), 2)
    assert pane.marked()["value"] == 10.0
    z = np.add.outer(np.arange(5.0), 2 * np.arange(6.0))
    options = {"kind": "height", "spacing": (1, 1, 1), "exaggerate": 1, "view": "top"}
    pane.set_content(v3.pack(z, **options), 3, keep=False)
    before = click(qt, pane, np.array([3.2, 1.6, 8.0]))
    x, y, height = before["point"]
    assert height == pytest.approx(y + 2 * x, abs=1e-5) and (before["column"], before["row"]) == (3, 2)
    pane.set_content(v3.pack(z + 3 * np.arange(6), **options), 4)
    after = pane.marked()
    assert after["point"] == [x, y, pytest.approx(y + 5 * x, abs=1e-5)] and (after["column"], after["row"]) == (3, 2)
    z[1:3, 3:5] = np.nan
    pane.set_content(v3.pack(z, **options), 5)
    assert pane.marked() is None


def test_a_value_is_written_with_the_digits_that_tell_it_apart(qt, pane):
    pane.set_content(v3.pack(POINTS, kind="points", values=[1e8, 1e8 + 1, 1e8 + 2], view="front"), 1)
    assert click(qt, pane, POINTS[1])["value"] == 1e8 + 1
    assert pane._where(pane.mark).endswith(": 100000001") and pane.describe()["scale"] == [1e8, 1e8 + 2]
    pane.set_content(v3.pack(POINTS, kind="points", values=[2 ** 31, 2 ** 31 + 1, 2 ** 31 + 2], labels=True, view="front"), 2)
    assert pane._where(pane.mark).endswith(": 2147483649")


def test_every_side_has_its_own_word_in_every_language(monkeypatch):
    """"Top" is also the short name of the switch "Always in front": the cube once took that word (手前 for 上)."""
    import fullseye_view3d as d3
    import fullseye_view_widget as widget
    sides = {"ja": "正面 背面 左 右 上 下", "zh": "前 后 左 右 上 下", "tw": "前 後 左 右 上 下", "ko": "앞 뒤 왼쪽 오른쪽 위 아래", "de": "Vorne Hinten Links Rechts Oben Unten",
             "hi": "सामने|पीछे से|बाएँ|दाएँ|ऊपर|नीचे", "en": "Front Rear Left Right Top Bottom"}
    for code, words in sides.items():
        monkeypatch.setattr(widget, "_language", code)
        assert widget.language() == code
        _icon, word = d3._looks()
        assert [word(d3._BUTTONS[n]) for n in ("front", "back", "left", "right", "top", "bottom")] == words.split("|" if "|" in words else " ")
    monkeypatch.setattr(widget, "_language", "ja")
    assert widget.tr("Top") == "手前"                             # the switch keeps its word
