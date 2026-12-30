"""3-D content of the viewer windows (``fullseye_view3d``): what is taken, how it goes over, and that the right thing is drawn.

The drawing is compared with two things that know nothing of it: Studio's projection and the z-buffer of ``render3d.render_mesh``.
Everything runs offscreen; no window appears and the clipboard of the desktop is not touched.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

import fullseye_view3d as v3

ROOT = Path(__file__).resolve().parents[1]
RED, GREEN, BLUE = (230, 60, 60), (60, 190, 90), (70, 120, 240)


def corner():
    """A corner of three bars that looks different from everywhere: red 5 long in x, green 4 in y, blue 3 in z."""
    unit = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    faces = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4],
                      [1, 5, 7], [1, 7, 3]])
    bars = (((0, 0, 0), (5, 1, 1), RED), ((0, 1, 0), (1, 4, 1), GREEN), ((0, 0, 1), (1, 1, 3), BLUE))
    V = np.concatenate([unit * np.subtract(hi, lo) + lo for lo, hi, _ in bars])
    return V, np.concatenate([faces + 8 * i for i in range(3)]), np.repeat(np.array([c for *_, c in bars], np.uint8), 12, axis=0)


def camera(scene, yaw, pitch, w, h):
    pixels, middle = scene.fit(yaw, -pitch, w, h, (10, 10, 10, 10))
    return v3.Camera(yaw, -pitch, middle, scene.radius, pixels * scene.radius / (0.45 * min(w, h)), (0.0, 0.0))


# --------------------------------------------------------------------------- #
# content and handover
# --------------------------------------------------------------------------- #
def test_only_what_is_3d_or_said_to_be_3d_is_taken():
    V, F, C = corner()
    P = np.random.default_rng(0).normal(size=(50, 3))
    z = P.reshape(10, 15)
    for picture in (P, z, np.zeros((4, 5, 3)), (P, P), "scene.png", None, 3.0, {"points": P[:, :2]}, "a text"):
        assert v3.pack(picture) is None
    assert v3.pack(z, sort="depth") is None and v3.pack(P[:, :2], sort="points") is None and v3.pack((V, F), kind="picture") is None
    for value, options, what, colour in (
            (P, {"kind": "3d"}, "points", "height"), (P, {"sort": "points"}, "points", "height"),
            ((P, np.arange(50) % 3 - 1), {"kind": "points"}, "points", "groups"), ((P, P[:, 0]), {"kind": "3d"}, "points", "values"),
            (np.c_[P, np.ones(50)], {"kind": "3d"}, "points", "height"), (np.c_[P, abs(P)], {"kind": "3d"}, "points", "given"),
            ({"xyz": P, "rgb": abs(P)}, {}, "points", "given"), ((V, F), {}, "mesh", "plain"), ((V, F, C), {}, "mesh", "given"),
            ({"vertices": V, "faces": F}, {"colors": "orange"}, "mesh", "one"), (z, {"kind": "height"}, "height", "height"),
            (z, {"kind": "surface", "colors": np.zeros((10, 15, 3))}, "height", "given"),
            (np.pad(np.ones((3, 4, 5)), 2), {"kind": "volume"}, "mesh", "plain")):
        meta = v3.pack(value, labels=False, **options)["meta"]
        assert (meta["what"], meta["colour"]) == (what, colour), (options, meta)
    for value, options, words in (
            (P.T, {"kind": "points"}, "turn it with .T"), (P, {"kind": "mesh"}, "(vertices, faces)"), ((V, F + 9), {}, "names corner"),
            (P, {"kind": "3d", "colors": C[:7]}, "50 points"), (z, {"kind": "height", "pitch": (1, 1)}, "spacing"),
            ((V, F), {"view": "north"}, "oblique, front, back"), (P * np.nan, {"kind": "3d"}, "no point"),
            (np.zeros((9, 9, 3), np.uint8), {"kind": "3d"}, "colour picture"), ("nothing.ply", {}, "no file")):
        with pytest.raises(ValueError) as error:
            v3.pack(value, **options)
        assert words in str(error.value) and "\n" not in str(error.value)


def test_colours_are_not_taken_for_triangles_and_do_not_turn_black():
    rng = np.random.default_rng(6)
    P, C = rng.normal(size=(3000, 3)), rng.integers(0, 256, (3000, 3))      # int64, as numpy gives it
    assert v3.pack((P, C)) is None and v3.pack((P, C.astype(np.uint16) * 257)) is None      # was a mesh of 3,000 wild triangles
    for kind in ("points", "3d"):
        for colours in (C, C.astype(np.uint16) * 257, C / 255.0, np.where(C == 0, -1e-9, C / 255.0), np.where(C == 255, 1.0000002, C / 255.0)):
            item = v3.pack((P, colours), kind=kind)
            assert item["meta"]["what"] == "points" and np.abs(v3.unpack(item)[1].astype(int) - C).max() <= 1
    few = v3.pack((P[:8], C[:8]), kind="3d")
    assert few["meta"]["what"] == "points" and few["meta"]["colour"] == "given"
    V, F = np.array([[0, 0, 0], [4, 0, 0], [0, 3, 0], [0, 0, 2.0]]), np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    assert v3.pack((V, F))["meta"]["what"] == "mesh"                        # as many triangles as corners
    loose = np.concatenate([V, V[:1] + 9])                                  # a corner that no triangle uses: said to be a mesh, so it is one
    assert v3.pack((loose, F[[0, 1, 2, 3, 0]]), kind="mesh")["meta"]["triangles"] == 5
    normals = np.where(P[:, 2:] > 0, 1.0, -1.0) * (0.0, 0.0, 1.0)
    assert v3.pack((P, normals), kind="points")["meta"]["colour"] == "height"


def test_files_and_colours_of_real_scans():
    car = v3.pack(str(ROOT / "studio_assets/sample_3d/kenney/car-kit/sedan.obj"))
    assert car["meta"]["what"] == "mesh" and car["meta"]["colour"] == "given"
    scan = v3.pack(ROOT / "tests/data/tless_subset/models_reconst/obj_000005.ply", unit="mm")
    assert scan["meta"]["points"] == 1000 and scan["meta"]["colour"] == "given"
    from mesh import read_points
    P, _ = read_points(str(ROOT / "tests/data/tless_subset/models_reconst/obj_000005.ply"), with_colors=True)
    np.testing.assert_allclose(v3.unpack(scan)[0], P, atol=1e-4)


def test_files_with_holes_or_damage_say_so(tmp_path):
    P = np.random.default_rng(7).normal(size=(40, 3))
    Q = np.where(np.arange(40)[:, None] % 10 == 3, np.nan, P)               # as depth cameras write clouds
    rows = "".join("%g %g %g\n" % tuple(p) for p in Q)
    ply = "ply\nformat ascii 1.0\nelement vertex 40\nproperty float x\nproperty float y\nproperty float z\n"
    pcd = "FIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\nWIDTH 10\nHEIGHT 4\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS 40\nDATA ascii\n"
    for name, text in (("a.ply", ply + "end_header\n" + rows), ("a.pcd", "VERSION .7\n" + pcd + rows), ("a.xyz", rows)):
        (tmp_path / name).write_text(text)
        meta = v3.pack(tmp_path / name)["meta"]
        assert (meta["points"], meta["left_out"]) == (36, 4) and meta["note"] == "4 without a number are left out", name
    V, F, _ = corner()
    body = "".join("v %g %g %g\n" % tuple(p) for p in V) + "".join("f %d %d %d\n" % tuple(f + 1) for f in F)
    (tmp_path / "b.obj").write_text(body + "f 1 2 999\n")
    meta = v3.pack(tmp_path / "b.obj")["meta"]                              # was 24 dots without a word
    assert meta["what"] == "points" and "triangles in the file cannot be read" in meta["note"] and "out of range" in meta["note"]
    (tmp_path / "c.npz").write_bytes(b"PK\x03\x04 cut")
    las = bytearray(b"LASF" + bytes(400))
    las[24:26], las[94:96], las[100:104] = b"\x01\x02", (227).to_bytes(2, "little"), b"\xff\xff\xff\xff"
    (tmp_path / "d.las").write_bytes(las)                                   # laspy counts to 4 billion and never comes back
    (tmp_path / "e.pcd").write_text("VERSION .7\n" + pcd.replace("40", "0").replace("WIDTH 10", "WIDTH 0").replace("HEIGHT 4", "HEIGHT 0"))
    for name, words in (("c.npz", "cannot be read"), ("d.las", "damaged"), ("e.pcd", "no points")):
        with pytest.raises(ValueError, match=words):
            v3.pack(tmp_path / name, kind="3d")


def test_the_item_goes_over_as_json_and_bytes_and_keeps_the_numbers():
    rng = np.random.default_rng(1)
    P = rng.normal(size=(300, 3)) + (512_345.0, 5_403_210.0, 431.0)        # map coordinates in metres
    C = rng.integers(0, 256, (300, 3)).astype(np.uint8)
    P[7, 2], P[8, 0] = np.nan, np.inf
    item = v3.pack((P, C), kind="3d", unit="m")
    head = json.dumps({**item, "arrays": [(a.dtype.str, a.shape) for a in item["arrays"]]})
    body = b"".join(a.tobytes() for a in item["arrays"])
    assert len(json.dumps(item["meta"])) < 32_768
    got, at = json.loads(head), 0
    for i, (kind, shape) in enumerate(got["arrays"]):
        n = int(np.prod(shape))
        got["arrays"][i] = np.frombuffer(body, kind, n, at).reshape(shape)
        at += got["arrays"][i].nbytes
    good = np.isfinite(P).all(axis=1)
    points, colours = v3.unpack(got)
    np.testing.assert_allclose(points, P[good], rtol=0, atol=1e-6)
    assert (colours == C[good]).all() and got["meta"]["left_out"] == 2
    v3.Scene(got)
    got["meta"]["arrays"] = ["xyz"]
    with pytest.raises(ValueError, match="not a 3-D item"):
        v3.check(got)


def test_too_much_is_thinned_and_the_answer_says_so(monkeypatch):
    monkeypatch.setattr(v3, "MAX_POINTS", 100)
    monkeypatch.setattr(v3, "MAX_FACES", 30)
    monkeypatch.setattr(v3, "MAX_SAMPLES", 100)
    P = np.random.default_rng(2).normal(size=(1000, 3))
    item = v3.pack((P, np.arange(1000.0)), kind="3d")
    points, values = v3.unpack(item)
    assert item["meta"]["of"] == 1000 and len(points) == 100
    np.testing.assert_allclose(points, P[values.astype(int)], atol=1e-6)    # every point keeps its own value
    V, F, C = corner()                                                      # 36 triangles: too many here, its corners are shown
    for value, colour in (((V, F), "height"), ((V, F, C), "given"), ({"vertices": V, "faces": F, "colors": "orange"}, "height")):
        meta = v3.pack(value)["meta"]
        assert (meta["what"], meta["points"], meta["colour"]) == ("points", 24, colour) and "36 triangles are too many" in meta["note"]
    red = v3.unpack(v3.pack((V, F, C)))[1][:8]
    assert (red == RED).all()                                               # every corner has the colour of its triangles
    assert v3.pack((V, F), colors="orange")["meta"]["colour"] == "one"
    y, x = np.mgrid[0:40, 0:60]
    item = v3.pack(100.0 * y + x, kind="height")
    k = item["meta"]["every"]
    assert k > 1
    np.testing.assert_allclose(v3.unpack(item), (100.0 * y + x)[::k, ::k], atol=1e-3)


def test_the_callers_side_needs_neither_qt_nor_studio():
    code = ("import sys, numpy as np, fullseye_view3d as v\nassert v.pack(np.eye(3), kind='3d')\n"
            "assert not {'PySide6', 'studio', 'cv2', 'matplotlib'} & set(sys.modules)")
    subprocess.run([sys.executable, "-c", code], check=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=60)


# --------------------------------------------------------------------------- #
# the right picture
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("view", list(v3.VIEWS))
def test_every_view_agrees_with_an_independent_renderer(view):
    """Outline and visible triangle, against the z-buffer of render3d with a pinhole camera very far away."""
    import studio
    from render3d import render_mesh
    V, F, C = corner()
    scene = v3.Scene(v3.pack((V, F, C)))
    w, h, (yaw, pitch) = 320, 240, v3.VIEWS[view]
    cam = camera(scene, yaw, pitch, w, h)
    _, index = scene.draw(cam, w, h)
    R = studio.viewer3d_camera(cam.yaw, cam.pitch)
    away = 1e5
    pose = np.eye(4)
    pose[:3, :3] = np.stack([R[0], -R[1], -R[2]])                           # object -> camera, which looks along -z with y up
    pose[:3, 3] = (0, 0, -away) - pose[:3, :3] @ scene.data(cam.center)
    f = cam.scale(w, h) * away
    truth = render_mesh(V, F, pose, np.array([[f, 0, w / 2 - 0.5], [0, f, h / 2 - 0.5], [0, 0, 1]]), w, h, attributes=True)
    face = np.asarray(truth["face"])
    seen = np.asarray(truth["silhouette"]) > 0
    assert seen.sum() > 5000 and abs(int(seen.sum()) - int((index >= 0).sum())) <= 0.01 * seen.sum()
    both = seen & (index >= 0)
    same = np.asarray(C)[index[both]] == np.asarray(C)[face[both]]          # two bars touch: their common wall may be either
    assert same.all(axis=1).mean() > 0.985, view


def test_words_mean_what_they_say_and_nothing_is_mirrored():
    """Where the ends of the three bars are seen. x goes to the right from the front, y to the right from the right side."""
    V, F, C = corner()
    item = v3.pack((V, F, C))

    def colour_at(view, x, y):                                              # fractions of the picture
        rgb = v3.picture(item, 200, 200, view=view).astype(int)
        r, c = np.nonzero(abs(rgb - (26, 29, 34)).sum(axis=2) > 30)
        p = rgb[int(r.min() + y * (r.max() - r.min())), int(c.min() + x * (c.max() - c.min()))]
        return ["red", "green", "blue"][int(np.argmax(p))] if p.max() - p.min() > 60 else "nothing"
    for view, right_end, left_end, top_left, top_right in (
            ("front", "red", "red", "blue", "nothing"), ("back", "green", "red", "nothing", "blue"),
            ("right", "green", "red", "blue", "nothing"), ("left", "red", "green", "nothing", "blue"),
            ("top", "red", "blue", "green", "nothing"), ("bottom", "nothing", "green", "red", "red")):
        assert colour_at(view, 0.97, 0.97) == right_end, view
        assert colour_at(view, 0.03, 0.97) == left_end, view
        assert colour_at(view, 0.03, 0.03) == top_left, view
        assert colour_at(view, 0.97, 0.03) == top_right, view


def test_points_are_drawn_where_studios_projection_says_and_the_nearest_wins():
    import studio
    rng = np.random.default_rng(3)
    P, C = rng.normal(size=(400, 3)) * (3, 2, 1), rng.integers(40, 256, (400, 3)).astype(np.uint8)
    scene = v3.Scene(v3.pack((P, C), kind="3d", dot=3))
    cam = camera(scene, 35, 30, 400, 400)
    rgb, index = scene.draw(cam, 400, 400)
    xy, depth = studio.viewer3d_project(scene.P, studio.viewer3d_camera(cam.yaw, cam.pitch), cam.center, cam.radius, cam.zoom, (0, 0), 400)
    hit = index[xy[:, 1].astype(int), xy[:, 0].astype(int)]
    assert (hit >= 0).all() and (hit == np.arange(400)).mean() > 0.9
    behind = depth[hit] - depth
    assert behind.max() < 1e-3 * scene.radius                               # what covers a point is in front of it
    assert (rgb[index >= 0] == C[index[index >= 0]]).all()                  # colours exactly as given
    np.testing.assert_allclose(scene.data(scene.P), P, atol=1e-5)


def test_a_height_map_lies_like_the_picture_with_true_proportions_and_a_stated_exaggeration():
    z = np.zeros((40, 60))
    z[5:10, 45:55] = 7.0                                                    # high at the top right of the picture
    item = v3.pack(z, kind="height", spacing=(0.5, 0.5, 1.0), unit="mm")
    assert item["meta"]["exaggerate"] == 1.0 and not item["meta"]["auto"] and item["meta"]["size"] == [29.5, 19.5, 7.0]
    scene = v3.Scene(item)
    cam = camera(scene, 0, 90, 300, 200)
    rgb, index = scene.draw(cam, 300, 200)
    bright = np.argwhere(rgb.astype(int).sum(axis=2) > 400)
    row, col = (bright.mean(axis=0) - (100, 150)) / cam.scale(300, 200) + (19.5 / 2, 29.5 / 2)
    assert abs(row - 3.5) < 0.3 and abs(col - 24.75) < 0.3                  # millimetres from the first sample
    hit = scene.under(index, cam, 300, 200, 1.0, int(150 + (25 - 14.75) * cam.scale(300, 200)), int(100 + (3.5 - 9.75) * cam.scale(300, 200)))
    assert hit["column"] == 50 and hit["row"] == 7 and abs(hit["at"][2] - 7.0) < 1e-4
    r, c = np.nonzero(scene.draw(camera(scene, 0, 0, 300, 200), 300, 200)[1] >= 0)
    assert abs((np.ptp(c) + 1) / (np.ptp(r) + 1) - 29.5 / 7.0) < 0.08       # the ground, seen exactly from the side, is a line
    auto = v3.pack(z, kind="height")["meta"]
    assert auto["auto"] and auto["exaggerate"] == 2.0                       # 2 x 7 is about a quarter of 59
    depth = v3.Scene(v3.pack(np.where(z > 0, 500.0, 900.0), kind="depth"))
    assert depth.P[:, 2].max() == depth.P[z.ravel() > 0, 2].min()           # what is near to the camera is high


def test_the_grid_of_a_cloud_is_not_mirrored_against_the_cloud():
    from terrain import elevation_map
    x, y = np.random.default_rng(0).uniform((0, 0), (60, 40), (40_000, 2)).T
    P = np.stack([x, y, 9.0 * ((x > 45) & (y > 30)) + 0.1 * x], 1)          # high at the right, far away
    grid = elevation_map(P, cell=1.0)[0]                                    # its rows go up with y
    where = []
    for item in (v3.pack(P, kind="points"), v3.pack(grid, kind="height", spacing=(1, 1, 1), origin="lower")):
        scene = v3.Scene(item)
        cam = camera(scene, 0, 90, 300, 200)
        bright = np.argwhere(scene.draw(cam, 300, 200)[0].astype(int).sum(axis=2) > 400)
        where.append((bright.mean(axis=0) - (100, 150)) / cam.scale(300, 200))
    assert np.abs(where[0] - where[1]).max() < 1.0 and where[0][0] < -10 and where[0][1] > 15
    a, b, c = (scene.P[scene.F[:, i]] for i in range(3))
    n = np.cross(b - a, c - a)
    assert np.abs(np.einsum("ij,ij->i", n / np.linalg.norm(n, axis=1)[:, None], scene.N)).min() > 0.999      # the light falls on the same slopes
    with pytest.raises(ValueError, match="upper .* or lower"):
        v3.pack(grid, kind="height", origin="left")


def test_a_medical_volume_is_not_mirrored_however_it_is_stored(tmp_path, monkeypatch):
    """The same body, stored from right to left and from left to right, is the same body."""
    sitk = pytest.importorskip("SimpleITK")
    pytest.importorskip("skimage")
    body = np.zeros((20, 30, 40), np.float32)                               # slices (up), rows (to the back), columns (to the left)
    body[5:15, 5:25, 5:35] = 1
    body[14:19, 5:12, 28:35] = 1                                            # high at the front left
    for points in (False, True):                                            # as a surface, and as points without scikit-image
        if points:
            monkeypatch.setitem(sys.modules, "render3d", None)
        for x, y in ((1, 1), (-1, 1), (-1, -1)):
            image = sitk.GetImageFromArray(body[:, ::y, ::x])
            image.SetSpacing((1.0, 2.0, 3.0))
            image.SetDirection((x, 0, 0, 0, y, 0, 0, 0, 1))
            sitk.WriteImage(image, str(tmp_path / "body.nii.gz"))
            item = v3.pack(tmp_path / "body.nii.gz")
            P = v3.unpack(item)
            P = P[0] if isinstance(P, tuple) else P
            high = P[P[:, 2] > P[:, 2].max() - 2].mean(axis=0) - 0.5 * (P.min(axis=0) + P.max(axis=0))
            assert item["meta"]["unit"] == "mm" and high[0] > 9 and high[1] < -9, (x, y, high)
            assert item["meta"]["what"] == ("points" if points else "mesh")
            if not points:
                a, b, c = (P[v3.unpack(item)[1][:, i]] for i in range(3))
                assert np.einsum("ij,ij->i", a, np.cross(b, c)).sum() > 0   # the outside stays outside (volume by its triangles)
    two = np.where(body > 0, 100.0, 0.0)
    two[8:12, 10:20, 10:30] = 200.0                                         # something dense inside: seen only with a higher level
    size = [v3.pack(two, kind="volume", level=level)["meta"]["size"] for level in (50, 150)]
    assert size[0][0] > 25 and size[1][0] < 22


def test_a_large_or_noisy_volume_is_a_coarser_surface_and_not_refused(monkeypatch):
    pytest.importorskip("skimage")
    z, y, x = np.mgrid[-1:1:80j, -1:1:100j, -1:1:120j]
    ball = (0.8 - np.sqrt(x * x + y * y + z * z)).astype(np.float32)
    whole = v3.pack(ball, kind="volume", level=0.0)["meta"]
    assert "step" not in whole and whole["note"] == ""
    monkeypatch.setattr(v3, "MAX_CUBES", 200_000)
    small = v3.pack(ball, kind="volume", level=0.0)["meta"]
    assert small["step"] == [2, 2, 2] and "1 of 2 x 2 x 2" in small["note"]
    np.testing.assert_allclose(small["size"], whole["size"], rtol=0.02)     # the same body at the same scale
    monkeypatch.undo()
    monkeypatch.setattr(v3, "MAX_FACES", 500_000)
    noise = v3.pack(np.random.default_rng(0).normal(size=(90, 100, 110)), kind="volume")["meta"]
    assert 100_000 < noise["triangles"] <= 500_000 and noise["step"] == [2, 2, 2]      # was refused with advice for meshes


# --------------------------------------------------------------------------- #
# the widget
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def qt():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return app, QtCore, QtGui, v3.pane_class(QtWidgets, QtGui, QtCore)


@pytest.fixture
def pane(qt):
    app, _, _, Pane = qt
    pane = Pane(None)
    pane.drawn = []
    pane.painted.connect(pane.drawn.append)
    pane.resize(600, 420)
    pane.show()
    yield pane
    pane.release()
    pane.close()
    app.processEvents()


def test_the_pane_answers_what_it_shows_and_from_where(qt, pane):
    app = qt[0]
    V, F, C = corner()
    pane.set_content(v3.pack((V, F, C), unit="cm", view="front"), 5)
    assert pane.drawn == []
    app.processEvents()
    assert pane.drawn[-1] == 5
    facts, view = pane.describe(), pane.view()
    assert (facts["content"], facts["triangles"], facts["extent"], facts["unit"], facts["colour"]) == ("mesh", 36, [5, 4, 3], "cm", "as given")
    assert (view["view"], view["zoom"], view["mode"]) == ("front", 1.0, "fit")
    json.dumps([facts, view])
    pane.set_view(view="top", zoom=2, at=(0.5, 0.5, 3))
    assert pane.view() == {"mode": "free", "view": "top", "yaw": 0.0, "pitch": 90.0, "at": [0.5, 0.5, 3.0], "zoom": 2.0}
    pane.set_view(yaw=20)
    assert (pane.view()["view"], pane.view()["zoom"]) == ("20,90", 2.0)      # this can be given back as view="20,90"
    for wrong, words in (({"view": "up there"}, "oblique, front"), ({"zoom": "1:1"}, '"fit"'), ({"at": (1, 2)}, "x, y, z"), ({"area": (0, 0, 1, 1)}, "at=")):
        with pytest.raises(ValueError) as error:
            pane.set_view(**wrong)
        assert words in str(error.value)
    data = pane.data()
    np.testing.assert_allclose(data[0], V, atol=1e-6)
    assert (data[1] == F).all()
    small = pane.thumbnail(v3.pack((V, F, C)), 76, 46)
    assert small.width() <= 76 and small.height() <= 46


def test_the_steps_of_a_processing_keep_the_view(pane):
    rng = np.random.default_rng(4)
    P = np.concatenate([rng.normal(size=(3000, 3)) * (30, 20, 5), rng.uniform(-90, 90, (60, 3))])
    pane.set_content(v3.pack(P, kind="3d", unit="mm"), 1)
    pane.set_view(view="left", zoom=1.5)
    before, pixels, drawn = pane.view(), pane._pixels(), []
    inside = np.abs(P).max(axis=1) < 80
    for step in ((P[inside], P[inside, 0]), (P[inside], np.zeros(inside.sum(), int)), (P[inside], P[inside, 2])):
        pane.set_content(v3.pack(step, kind="3d", unit="mm"), 2)
        after = pane.view()
        assert after == {**before, "at": after["at"]} and abs(pane._pixels() / pixels - 1) < 1e-6
        np.testing.assert_allclose(after["at"], before["at"], atol=1e-3)
        drawn.append((pane.scene.scale is None, pane.draw(1.0)[1]))
    assert [d[0] for d in drawn] == [False, True, False]                    # numbers have a colour scale beside them, groups have none ...
    assert (drawn[0][1] == drawn[1][1]).all() and (drawn[0][1] == drawn[2][1]).all()      # ... and yet nothing moves
    pane.set_content(v3.pack(P / 1000 + 5, kind="3d", unit="m"), 3)         # other numbers: everything is shown, from the same side
    assert pane.view()["view"] == "left" and pane.view()["mode"] == "fit"


def test_the_mouse_turns_zooms_and_marks_like_the_hand_expects(qt, pane):
    app, QtCore, QtGui, _ = qt
    Qt, Kind = QtCore.Qt, QtCore.QEvent.Type
    V, F, C = corner()
    pane.set_content(v3.pack((V, F, C)), 1)
    app.processEvents()

    def mouse(kind, x, y, button=Qt.MouseButton.LeftButton, held=Qt.MouseButton.LeftButton):
        at = QtCore.QPointF(x, y)
        app.sendEvent(pane, QtGui.QMouseEvent(kind, at, pane.mapToGlobal(at), button, held, Qt.KeyboardModifier.NoModifier))

    def on_screen(point):
        x, y, _, _ = pane.camera().project(pane.scene.place(point)[None], pane.width(), pane.height())
        return np.array([x[0], y[0]])
    x, y = on_screen((0.5, 0.0, 2.0))                                       # on the front of the blue bar
    mouse(Kind.MouseButtonPress, x, y)
    mouse(Kind.MouseButtonRelease, x, y, held=Qt.MouseButton.NoButton)
    np.testing.assert_allclose(pane.marked()["point"], (0.5, 0.0, 2.0), atol=0.02)
    at, pixels = QtCore.QPointF(x, y), pane._pixels()
    app.sendEvent(pane, QtGui.QWheelEvent(at, pane.mapToGlobal(at), QtCore.QPoint(), QtCore.QPoint(0, 360), Qt.MouseButton.NoButton,
                                          Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert abs(pane._pixels() / pixels - 1.25 ** 3) < 1e-6
    np.testing.assert_allclose(on_screen((0.5, 0.0, 2.0)), (x, y), atol=0.01)      # what is under the mouse stays there
    pane._end_wheel()
    near = pane.scene.data(pane._center)                                    # turned is around what is seen in the middle
    before = on_screen((0.5, 0.0, 2.0)) - on_screen(near)
    pane.set_view(zoom="fit", at=None)
    pane.set_view(view="front")
    start = on_screen((0.5, 0.0, 3.0))
    mouse(Kind.MouseButtonPress, 300, 200)
    mouse(Kind.MouseMove, 320, 230, Qt.MouseButton.NoButton)
    moved = on_screen((0.5, 0.0, 3.0)) - start
    mouse(Kind.MouseButtonRelease, 320, 230, held=Qt.MouseButton.NoButton)
    assert np.isfinite(before).all() and moved[0] > 0 and moved[1] > 0      # to the right and down, as the mouse went
    assert (pane.view()["yaw"], pane.view()["pitch"]) == (10.0, 15.0)
    mouse(Kind.MouseButtonDblClick, 300, 200)
    assert pane.view()["mode"] == "fit"


def test_the_hint_for_the_mouse_stays_clear_of_the_axes(qt, pane):
    app, QtCore, QtGui, _ = qt
    pane.set_content(v3.pack(corner()), 1)
    seen = 0
    for wide in range(340, 1300, 80):                                       # letters differ in width: some of these are nearly too narrow
        pane.resize(wide, 300)
        app.processEvents()
        both = []
        for under in (False, True):
            pane.setAttribute(QtCore.Qt.WidgetAttribute.WA_UnderMouse, under)
            q = pane.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
            both.append(np.frombuffer(q.constBits(), np.uint32).reshape(q.height(), -1).copy())
        x = np.nonzero((both[0] != both[1]).any(axis=0))[0]
        seen += len(x) > 0
        assert not len(x) or 84 <= x.min() < x.max() < wide - 4, wide
    assert seen


def test_copy_and_save(qt, pane, tmp_path):
    app, QtCore, QtGui, _ = qt
    assert app.platformName() == "offscreen", "the clipboard of the desktop belongs to the person"
    V, F, C = corner()
    pane.set_content(v3.pack((V, F, C)), 1)
    app.processEvents()
    try:
        pane.copy()
        got = app.clipboard().image()
        assert (got.width(), got.height()) == (1200, 840)                   # twice as sharp as the screen, no buttons
        pane.copy("light")
        assert app.clipboard().image().pixelColor(5, 5).name() == "#ffffff"
        with pytest.raises(ValueError, match="click a point"):
            pane.copy("value")
    finally:
        app.clipboard().clear()                                             # PySide 6.11 crashes at its end when the offscreen clipboard is full
    pane.save(tmp_path / "view.png")
    assert QtGui.QImage(str(tmp_path / "view.png")).width() == 1200
    assert (tmp_path / "view.png").stat().st_size < 1200 * 840 * 3 / 10     # packed, not three bytes for every pixel
    from mesh import read_mesh, read_points
    pane.save(tmp_path / "part.stl")
    assert len(read_mesh(str(tmp_path / "part.stl"))[1]) == 36
    with pytest.raises(ValueError, match=".ply, .obj"):
        pane.save(tmp_path / "part.xyz")
    pane.set_content(v3.pack((V, C[:24]), kind="3d"), 2)
    pane.save(tmp_path / "points.ply")
    P, colours = read_points(str(tmp_path / "points.ply"), with_colors=True)
    np.testing.assert_allclose(P, V, atol=1e-5)
    np.testing.assert_allclose(colours * 255, C[:24], atol=0.51)


def test_every_word_of_the_window_exists_in_all_languages():
    for text, words in v3._WORDS.items():
        assert len(words) == 6 and all(words) and all(w.count("%s") == text.count("%s") for w in words), text
    assert set(v3._BUTTONS) == set(v3.VIEWS) and all(w in v3._WORDS for w in v3._BUTTONS.values())


@pytest.mark.parametrize("wire", [False, True])
@pytest.mark.parametrize("colours", ["one", "corner", "face"])
def test_a_plate_from_its_side_is_a_line_in_its_own_colour(colours, wire):
    """The place in a triangle without area was made up: colours at the corners came out black (1.4.1)."""
    V, F = np.array([[0, 0, 0], [4, 0, 0], [4, 0, 3], [0, 0, 3.0]]), np.array([[0, 1, 2], [0, 2, 3]])
    red = np.tile(np.array(RED, np.uint8), (4, 1))
    scene = v3.scene_of(v3.pack({"one": (V, F), "corner": (V, F, red), "face": (V, F, red[:2])}[colours], kind="mesh"))
    want = (199, 209, 224) if colours == "one" else RED
    for view in ("left", "right", "top", "bottom"):
        yaw, pitch = v3.direction(view, None, None)
        s, middle = scene.fit(yaw, -pitch, 200, 150, (4, 4, 4, 4))
        cam = v3.Camera(yaw, -pitch, middle, scene.radius, s * scene.radius / (0.45 * 150), (0.0, 0.0))
        rgb, index = scene.draw(cam, 200, 150, wire=wire)[:2]
        seen = rgb[np.asarray(index) >= 0].astype(int)
        assert len(seen) > 100 and np.abs(seen - want).max() <= 1, (view, seen.min(axis=0), seen.max(axis=0))


def test_the_colours_run_along_the_line():
    """Red at one end of the plate and blue at the other: from its side, too."""
    V, F = np.array([[0, 0, 0], [4, 0, 0], [4, 0, 3], [0, 0, 3.0]]), np.array([[0, 1, 2], [0, 2, 3]])
    scene = v3.scene_of(v3.pack((V, F, np.array([RED, BLUE, BLUE, RED], np.uint8)), kind="mesh"))
    yaw, pitch = v3.direction("top", None, None)
    s, middle = scene.fit(yaw, -pitch, 200, 150, (4, 4, 4, 4))
    rgb, index = scene.draw(v3.Camera(yaw, -pitch, middle, scene.radius, s * scene.radius / (0.45 * 150), (0.0, 0.0)), 200, 150)[:2]
    row = np.flatnonzero((np.asarray(index) >= 0).any(axis=1))[0]
    line = rgb[row, np.flatnonzero(np.asarray(index)[row] >= 0)].astype(int)
    line = line if line[0, 0] > line[-1, 0] else line[::-1]
    assert np.abs(line[0] - RED).max() <= 4 and np.abs(line[-1] - BLUE).max() <= 4
    assert (np.diff(line[:, 0]) <= 1).all() and (np.diff(line[:, 2]) >= -1).all()
