"""cloudio / cloudsel: a point cloud that carries its values, files with every column, and selecting points and groups."""
import struct
import warnings

import numpy as np
import pytest

import cloudio as C
import cloudsel as S

REL = 2.3e-10


def full(n=200, seed=0, **kw):
    r = np.random.default_rng(seed)
    p = r.normal(size=(n, 3)) * 10
    nrm = r.normal(size=(n, 3))
    return C.cloud_make(p, normals=nrm / np.linalg.norm(nrm, axis=1)[:, None],
                        colors=r.integers(0, 256, (n, 3)).astype(np.uint8),
                        attributes={"label": r.integers(0, 5, n), "intensity": r.random(n),
                                    "time": 1.7e9 + r.random(n), "class_": r.integers(0, 9, n).astype(np.uint8),
                                    "gain": r.random(n).astype(np.float32)}, **kw)


def same(a, b, but=()):
    assert set(a["attributes"]) == set(b["attributes"])
    for k in ("points", "normals", "colors", "index"):
        assert (k in a) == (k in b), k
        if k in a and k not in but:
            assert np.array_equal(a[k], b[k], equal_nan=True), k
    for k, v in a["attributes"].items():
        assert np.array_equal(v, b["attributes"][k], equal_nan=v.dtype.kind == "f"), k


# --------------------------------------------------------------------------- the form
def test_make_from_what_other_functions_return():
    import objmodel3d
    p = np.random.default_rng(0).random((30, 3))
    c = C.cloud_make(objmodel3d.prepare_object_model_3d(p))
    assert np.array_equal(c["points"], p) and c["normals"].shape == (30, 3)
    m = {"vertices": p, "faces": [[0, 1, 2]], "normals": p, "colors": p, "attributes": {"q": np.arange(30)}}
    c = C.cloud_make(m)
    assert c["attributes"]["q"].tolist() == list(range(30)) and "1 faces were left out" in c["notes"][0]
    assert "notes" not in C.cloud_make({**m, "faces": np.zeros((0, 3), int)})
    c = C.cloud_make((p, {"rgb": p, "intensity": np.arange(30)}))
    assert np.array_equal(c["colors"], p) and list(c["attributes"]) == ["intensity"]
    c = C.cloud_make({"points": p, "intensity": p[:, 0], "colors": np.full((30, 3), 255, np.uint8)})
    assert c["colors"].max() == 1 and np.array_equal(c["attributes"]["intensity"], p[:, 0])
    assert C.cloud_make([])["points"].shape == (0, 3)


def test_index_is_the_row_in_the_first_cloud():
    c = full(100)
    assert "index" not in c
    a = C.cloud_take(c, c["points"][:, 0] > 0)
    b = C.cloud_take(a, np.arange(len(a["points"]))[::-3])
    assert np.array_equal(c["points"][b["index"]], b["points"])
    assert len(c["attributes"]) >= 2
    for k, v in c["attributes"].items():
        assert np.array_equal(v[b["index"]], b["attributes"][k])
    again = S.cloud_select(b, "z > 0")
    assert np.array_equal(c["points"][again["index"]], again["points"])
    assert C.cloud_take(c, [])["points"].shape == (0, 3)


def test_merge_keeps_where_a_point_came_from():
    a, b = full(50, 1), C.cloud_take(full(40, 2), np.arange(5, 40, 2))
    m = C.cloud_merge([a, b])
    for k, c in enumerate((full(50, 1), full(40, 2))):
        at = m["attributes"]["source"] == k
        assert np.array_equal(m["points"][at], c["points"][m["index"][at]])
        assert np.array_equal(m["attributes"]["time"][at], c["attributes"]["time"][m["index"][at]])
    s = S.cloud_select(m, "source == 1 and z > 0")
    assert np.array_equal(s["points"], full(40, 2)["points"][s["index"]])
    # merged again: the parts stay apart
    t = C.cloud_merge([m, full(10, 3), m])
    assert np.unique(t["attributes"]["source"]).tolist() == [0, 1, 2, 3, 4]
    pairs = set(zip(t["attributes"]["source"].tolist(), t["index"].tolist()))
    assert len(pairs) == len(t["points"]) and any("source 3 to 4 is cloud 2" in n for n in t["notes"])


def test_merge_does_not_invent_values():
    p = np.zeros((2, 3))
    m = C.cloud_merge([C.cloud_make(p, attributes={"q": [1.5, 2]}), p])
    assert np.isnan(m["attributes"]["q"][2:]).all() and "no q in cloud 1" in " ".join(m["notes"])
    m = C.cloud_merge([p, C.cloud_make(p, normals=p + 1, colors=p + 1)])
    assert np.isnan(m["normals"][:2]).all() and np.isnan(m["colors"][:2]).all()
    with pytest.raises(ValueError, match="no attribute 'n', and a missing value"):
        C.cloud_merge([p, C.cloud_make(p, attributes={"n": [1, 2]})])
    with pytest.raises(ValueError, match="different units"):
        C.cloud_merge([C.cloud_make(p, unit="m"), C.cloud_make(p, unit="mm")])
    with pytest.raises(ValueError, match="different poses"):
        C.cloud_merge([p, C.cloud_make(p, pose={"rotation": np.eye(3), "translation": (1, 0, 0)})])
    with pytest.raises(ValueError, match="2\\^53"):
        C.cloud_merge([C.cloud_make(p, attributes={"q": [2 ** 60, 1]}), C.cloud_make(p, attributes={"q": [.5, 1]})])
    assert C.cloud_merge([])["points"].shape == (0, 3)
    assert C.cloud_merge(p, p + 1)["attributes"]["source"].tolist() == [0, 0, 1, 1]


@pytest.mark.parametrize("call, words", [
    (lambda: C.cloud_make(np.zeros((3, 2))), r"\(N, 3\)"), (lambda: C.cloud_make([(0, 0, np.nan)]), "not finite"),
    (lambda: C.cloud_make([(0, 0, 0)], attributes={"q": [1, 2]}), "each of the 1 points"),
    (lambda: C.cloud_make([(0, 0, 0)], attributes={"index": [1]}), "is taken"),
    (lambda: C.cloud_make([(0, 0, 0)], colors=[(0, 0, 2.0)]), "0..1"),
    (lambda: C.cloud_make([(0, 0, 0)], colors=np.array([(0, 0, 300)])), "0..255"),
    (lambda: C.cloud_make([(0, 0, 0)], normals=[(0, 0)]), "normals"), (lambda: C.cloud_make({"a": 1}), "'points'"),
    (lambda: C.cloud_make([(0, 0, 0)], pose={"rotation": 2 * np.eye(3), "translation": (0, 0, 0)}), "rotation"),
    (lambda: C.cloud_take(np.zeros((3, 3)), [3]), r"0\.\.2"), (lambda: C.cloud_take(np.zeros((3, 3)), [True]), "yes/no"),
    (lambda: C.cloud_take(np.zeros((3, 3)), [0.5]), "row numbers"), (lambda: C.cloud_read("a.xyzzy"), "formats"),
    (lambda: C.cloud_write(np.zeros((1, 3)), "a.las"), "formats"),
    (lambda: C.cloud_write("a.ply", np.zeros((1, 3))), "the order is"),
    (lambda: C.cloud_write(C.cloud_make([(0, 0, 0)], attributes={"t": ["a"]}), "a.ply"), "text"),
    (lambda: C.cloud_write(C.cloud_make([(0, 0, 0)], attributes={"a b": [1]}), "a.pcd"), "without blanks"),
    (lambda: C.cloud_write(C.cloud_make([(0, 0, 0)], attributes={"rgb": [1]}), "a.pcd"), "another meaning"),
    (lambda: C.cloud_write(C.cloud_make([(0, 0, 0)], attributes={"t": [2 ** 40]}), "a.ply"), "beyond 32 bits"),
    (lambda: C.cloud_write(C.cloud_make([(0, 0, 0)], colors=[(np.nan, 0, 0)]), "a.ply"), "no colour"),
])
def test_refusals_of_the_form(call, words, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match=words):
        call()
    assert not list(tmp_path.iterdir())


# --------------------------------------------------------------------------- files
@pytest.mark.parametrize("ext", ["ply", "pcd", "npz"])
def test_select_merge_write_read_loses_no_column(ext, tmp_path):
    pose = {"rotation": C._quat_to_rot([.5, .5, -.5, .5]), "translation": np.array([1, 2, 3.5])}
    c = full(300, unit="mm", pose=pose)
    c["normals"] = c["normals"].copy()
    c["normals"][5] = np.nan
    m = C.cloud_merge([S.cloud_select(c, "label != 2"), S.cloud_select(c, "intensity > 0.5")])
    p = str(tmp_path / ("a." + ext))
    r = C.cloud_write(m, p, double=True)
    b = C.cloud_read(p)
    same(m, b)
    assert r["points"] == len(m["points"]) and set(r["columns"]) >= {"index", "source", "time", "normals"}
    assert b["unit"] == "mm" and np.array_equal(b["pose"]["rotation"], pose["rotation"])
    assert np.array_equal(b["pose"]["translation"], pose["translation"])
    assert b["attributes"]["class_"].dtype == np.uint8 and b["attributes"]["gain"].dtype == np.float32
    # an empty one
    C.cloud_write(C.cloud_take(c, []), p)
    e = C.cloud_read(p)
    assert e["points"].shape == (0, 3) and set(e["attributes"]) == set(c["attributes"])


@pytest.mark.parametrize("ext", ["ply", "pcd", "npz"])
def test_every_8_bit_colour_comes_back(ext, tmp_path):
    v = np.arange(256, dtype=np.uint8)
    rgb = np.column_stack([v, v[::-1], np.roll(v, 77)])
    p = str(tmp_path / ("a." + ext))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        C.cloud_write(C.cloud_make(np.zeros((256, 3)), colors=rgb), p)
        c = C.cloud_read(p)
        C.cloud_write(c, p)
    assert np.array_equal(np.rint(C.cloud_read(p)["colors"] * 255).astype(np.uint8), rgb)
    assert np.array_equal(C.cloud_read(p)["colors"], c["colors"])


def test_16_bit_and_finer_colours(tmp_path):
    v = np.arange(65536, dtype=np.uint16)
    c = C.cloud_make(np.zeros((65536, 3)), colors=np.column_stack([v, v[::-1], v]))
    p = str(tmp_path / "a.ply")
    assert "16 bits" in C.cloud_write(c, p)["notes"][0]
    assert np.array_equal(C.cloud_read(p)["colors"], c["colors"])
    with pytest.warns(UserWarning, match="rounded to 8"):
        assert "rounded to 8" in C.cloud_write(c, str(tmp_path / "a.pcd"))["notes"][0]
    fine = C.cloud_make([(0, 0, 0)], colors=[(0.123456, 0.5, 1 / 3)])
    with pytest.warns(UserWarning, match="rounded to 8 bits"):
        C.cloud_write(fine, p)
    C.cloud_write(fine, str(tmp_path / "a.npz"))
    assert np.array_equal(C.cloud_read(str(tmp_path / "a.npz"))["colors"], fine["colors"])
    # a dark picture of 16 bits is not one of 8
    dark = C.cloud_make(np.zeros((2, 3)), colors=np.array([(1, 2, 3), (200, 100, 7)], np.uint16))
    C.cloud_write(dark, p)
    assert np.array_equal(C.cloud_read(p)["colors"], dark["colors"])


def test_far_from_the_origin_is_told(tmp_path):
    r = np.random.default_rng(0)
    p = r.random((500, 3)) * 100 + [4.5e5, 3.9e6, 0]
    f = str(tmp_path / "a.pcd")
    with pytest.warns(UserWarning, match="float32.*double=True"):
        out = C.cloud_write(p, f)
    assert "rounded to float32, by up to 0.12" in out["notes"][0] or "by up to 0.1" in out["notes"][0]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        C.cloud_write(p, f, double=True)
        assert np.array_equal(C.cloud_read(f)["points"], p)
        C.cloud_write(p - p.mean(0), f)                # near the origin nothing worth a warning is lost
        C.cloud_write(p, str(tmp_path / "a.ply"))
    assert np.array_equal(C.cloud_read(str(tmp_path / "a.ply"))["points"], p)
    d2 = S.cloud_features(p, ["neighbor_distance", "curvature"])
    d1 = S.cloud_features(p - [4.5e5, 3.9e6, 0], ["neighbor_distance", "curvature"])
    assert np.abs(d1["neighbor_distance"] - d2["neighbor_distance"]).max() < 1e-8
    assert np.abs(d1["curvature"] - d2["curvature"]).max() < 1e-8


def pcd(fields, sizes, types, counts, n, data, body, more=""):
    return ("# .PCD v0.7\nVERSION 0.7\nFIELDS %s\nSIZE %s\nTYPE %s\nCOUNT %s\nWIDTH %d\nHEIGHT 1\n%sPOINTS %d\nDATA %s\n"
            % (fields, sizes, types, counts, n, more, n, data)).encode() + body


def lzf_literals(b):
    return b"".join(bytes([len(b[k:k + 32]) - 1]) + b[k:k + 32] for k in range(0, len(b), 32))


def test_pcd_the_three_encodings_agree(tmp_path):
    n = 40
    r = np.random.default_rng(0)
    x = r.random((n, 3)).astype("<f4")
    rgb, sig = r.integers(0, 2 ** 24, n).astype("<u4"), r.random((n, 3)).astype("<f4")
    tag = r.integers(0, 2 ** 40, n).astype("<u8")
    head = ("x y z rgb _ sig tag", "4 4 4 4 1 4 8", "F F F F U F U", "1 1 1 1 5 3 1", n)
    rec = np.zeros(n, [("x", "<f4", 3), ("rgb", "<u4"), ("_", "u1", 5), ("sig", "<f4", 3), ("tag", "<u8")])
    rec["x"], rec["rgb"], rec["sig"], rec["tag"] = x, rgb, sig, tag
    soa = x.T.tobytes() + rgb.tobytes() + bytes(5 * n) + sig.tobytes() + tag.tobytes()
    packed = lzf_literals(soa)
    text = "\n".join(" ".join(["%.9g" % v for v in x[k]] + ["%.9g" % rgb[k:k + 1].view("<f4")[0]] + ["0"] * 5
                              + ["%.9g" % v for v in sig[k]] + [str(tag[k])]) for k in range(n))
    got = []
    for name, body in (("ascii", text.encode()), ("binary", rec.tobytes()),
                       ("binary_compressed", struct.pack("<II", len(packed), len(soa)) + packed)):
        f = tmp_path / (name + ".pcd")
        f.write_bytes(pcd(*head, name, body, "VIEWPOINT 1 2 3 1 0 0 0\n"))
        got.append(C.cloud_read(str(f)))
        same(got[0], got[-1])
    c = got[1]
    assert list(c["attributes"]) == ["sig_0", "sig_1", "sig_2", "tag"] and np.array_equal(c["points"], x)
    assert np.array_equal(c["attributes"]["tag"], tag) and c["pose"]["translation"].tolist() == [1, 2, 3]
    assert np.array_equal(np.rint(c["colors"] * 255) @ [65536, 256, 1], rgb)
    f = tmp_path / "cut.pcd"
    f.write_bytes(pcd(*head, "binary", rec.tobytes()[:-1]))
    with pytest.raises(ValueError, match="bytes follow"):
        C.cloud_read(str(f))
    f.write_bytes(pcd(*head, "ascii", text.encode()[:-60]))
    with pytest.raises(ValueError, match="values each|declares"):
        C.cloud_read(str(f))


def test_lzf_references_that_run_into_themselves():
    import mesh
    # 3 literals, then 20 bytes from 3 back, then 9 bytes from 23 back
    data = bytes([2]) + b"abc" + bytes([7 << 5, 11, 2]) + bytes([7 << 5, 0, 22])
    want = (b"abc" * 9)[:23]
    want += want[:9]
    assert mesh._lzf_decompress(data, 32, "t") == want


def test_points_without_coordinates_and_the_grid(tmp_path):
    f = tmp_path / "a.pcd"
    f.write_bytes(b"VERSION .7\nFIELDS x y z q\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\nWIDTH 2\nHEIGHT 2\nPOINTS 4\n"
                  b"DATA ascii\n0 0 1 5\nnan nan nan nan\n0 1 1 7\n1 1 1 nan\n")
    c = C.cloud_read(str(f))
    assert c["index"].tolist() == [0, 2, 3] and c["attributes"]["q"][:2].tolist() == [5, 7]
    assert "1 of the 4 points" in " ".join(c["notes"]) and "2 rows and 2 columns" in " ".join(c["notes"])
    with pytest.raises(ValueError, match="1 of the 4"):
        C.cloud_read(str(f), missing="error")


def test_a_mesh_file_says_that_faces_are_left_out(tmp_path):
    import mesh
    f = str(tmp_path / "a.ply")
    mesh.write_mesh(f, np.eye(3), [[0, 1, 2]])
    assert "1 faces were left out" in C.cloud_read(f)["notes"][0]


def test_old_readers_tell_once_what_they_leave_out(tmp_path):
    import mesh
    mesh._TOLD_LEFT_OUT.clear()
    c = full(5)
    f = [str(tmp_path / n) for n in ("a.pcd", "b.ply", "c.ply")]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        C.cloud_write(c, f[0])
    C.cloud_write(c, f[1])
    C.cloud_write(C.cloud_make(c["points"], colors=c["colors"]), f[2])
    with pytest.warns(UserWarning, match="normal_x.*label.*cloud_read"):
        p, rgb = mesh.read_points(f[0], with_colors=True)
    assert p.shape == rgb.shape == (5, 3)
    with pytest.warns(UserWarning, match="nx.*label.*cloud_read"):
        mesh.read_points(f[1])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for k in range(3):
            mesh.read_points(f[k])
    pytest.importorskip("pypcd4")
    import meshio_opt
    with pytest.warns(UserWarning, match="read_pcd.*cloud_read"):
        assert set(meshio_opt.read_pcd(f[0])[1]) == {"rgb"}


# --------------------------------------------------------------------------- the values of a point
def test_values_by_hand():
    c = C.cloud_make([(0, 0, 0), (0, 0, 5), (3, 4, 0)], normals=[(0, 0, 2), (1, 0, 0), (0, 0, 0)],
                     colors=[(1, 0, 0), (0, 0, .5), (.2, .2, .2)])
    t = S.cloud_features(c, reference={"plane": (0, 0, 2, -4), "point": (0, 0, 1), "line": (0, 0, 9, 0, 0, 3),
                                       "sphere": (0, 0, 0, 2), "cylinder": (0, 0, 0, 0, 0, 1, 1), "cloud": [(0, 0, 0)],
                                       "mesh": ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)])}, radius=5.0)
    assert set(t) == set(S.CLOUD_ITEMS)
    want = {"height": [-2, 3, -2], "plane_distance": [2, 3, 2], "point_distance": [1, 4, np.sqrt(26)],
            "line_distance": [0, 0, 5], "sphere_distance": [-2, 3, 3], "cylinder_distance": [-1, -1, 4],
            "cloud_distance": [0, 5, 5], "mesh_distance": [0, 5, np.sqrt(9 + 9)], "neighbors": [2, 1, 1],
            "nearest_distance": [5, 5, 5], "neighbor_distance": [5, (5 + np.sqrt(50)) / 2] * 1 + [(5 + np.sqrt(50)) / 2],
            "slope_deg": [0, 90, np.nan], "nz": [1, 0, np.nan], "hue_deg": [0, 240, np.nan], "saturation": [1, 1, 0],
            "brightness": [.299, .057, .2], "curvature": [np.nan] * 3}
    for k, v in want.items():
        assert t[k] == pytest.approx(v, abs=1e-12, nan_ok=True), k


def test_shape_values_against_known_shapes():
    r = np.random.default_rng(0)
    q = np.column_stack([r.random((4000, 2)), np.zeros(4000)])
    tilt = np.radians(30)
    turn = np.array([[1, 0, 0], [0, np.cos(tilt), -np.sin(tilt)], [0, np.sin(tilt), np.cos(tilt)]])
    t = S.cloud_features(q @ turn.T + 7, ["curvature", "planarity", "slope_deg"])
    assert t["curvature"].max() < 1e-12 and np.median(t["planarity"]) > 0.4
    assert t["slope_deg"] == pytest.approx(30, abs=1e-5)
    wire = np.column_stack([np.linspace(0, 9, 500), np.zeros((500, 2))])
    t = S.cloud_features(wire, ["linearity", "slope_deg"])
    assert t["linearity"] == pytest.approx(1, abs=1e-9) and np.isnan(t["slope_deg"]).all()
    import pcseg
    p = r.normal(size=(500, 3))
    assert S.cloud_features(p, "curvature", k=12)["curvature"] == pytest.approx(pcseg.curvature(p, 13), rel=1e-9)


def test_order_and_range():
    c, o = full(400), np.random.default_rng(3).permutation(400)
    ref = {"plane": (1, 2, 3, 4), "point": (1, 2, 3), "line": (0, 1, 2, 1, 1, 1), "sphere": (0, 0, 0, 3),
           "cylinder": (0, 0, 0, 1, 1, 0, 2), "cloud": np.random.default_rng(5).normal(size=(50, 3)),
           "mesh": (np.random.default_rng(6).normal(size=(9, 3)), np.arange(9).reshape(3, 3))}
    a, b = (S.cloud_features(x, reference=ref, radius=6.0) for x in (c, C.cloud_take(c, o)))
    for k, i in S.CLOUD_ITEMS.items():
        assert a[k][o] == pytest.approx(b[k], rel=1e-9, abs=1e-12, nan_ok=True), k
        v = a[k][~np.isnan(a[k].astype(float))]
        assert v.min() >= i["min"] - 1e-12 and v.max() <= i["max"] + 1e-12, k


def test_mesh_distance_against_every_triangle():
    r = np.random.default_rng(1)
    v = r.normal(size=(60, 3)) * [5, 5, .3]
    f = r.integers(0, 60, (80, 3))                     # some are only a line or a single place
    f[0] = 3
    p = np.vstack([r.normal(size=(600, 3)) * 6, v[:5], [(500, 0, 0)]])
    want = np.min([S._to_triangles(p, *(np.broadcast_to(x, p.shape) for x in (v[a], v[b] - v[a], v[c] - v[a])))
                   for a, b, c in f], 0)
    got = S.cloud_features(p, "mesh_distance", reference={"mesh": (v, f)})["mesh_distance"]
    assert got == pytest.approx(want, abs=1e-12)
    # the formula itself against a fine grid on one triangle
    a, b, c = v[:3]
    s, t = np.meshgrid(np.linspace(0, 1, 400), np.linspace(0, 1, 400))
    k = s + t <= 1
    grid = a + s[k][:, None] * (b - a) + t[k][:, None] * (c - a)
    near = np.array([np.linalg.norm(grid - q, axis=1).min() for q in p[:60]])
    one = S.cloud_features(p[:60], "mesh_distance", reference={"mesh": (v[:3], [(0, 1, 2)])})["mesh_distance"]
    assert (one <= near + 1e-12).all() and (near - one).max() < 0.03
    # all triangles equally far
    import render3d  # noqa: F401  (the sphere below is built here)
    u, w = np.meshgrid(np.linspace(0, np.pi, 40), np.linspace(0, 2 * np.pi, 80), indexing="ij")
    ball = np.column_stack([(np.sin(u) * np.cos(w)).ravel(), (np.sin(u) * np.sin(w)).ravel(), np.cos(u).ravel()])
    q = np.arange(39 * 80).reshape(39, 80)[:, :-1].ravel()
    f = np.vstack([np.c_[q, q + 1, q + 80], np.c_[q + 1, q + 81, q + 80]])
    d = S.cloud_features(np.zeros((3, 3)), "mesh_distance", reference={"mesh": (ball, f)})["mesh_distance"]
    assert d == pytest.approx(1, abs=2e-3)


def test_a_carried_value_goes_first_and_is_told():
    c = C.cloud_make(np.random.default_rng(0).random((9, 3)), attributes={"curvature": np.arange(9.0)})
    r = S.cloud_select(c, "curvature > 6")
    assert r["index"].tolist() == [7, 8] and "curvature is the value the cloud carries" in r["notes"][0]


# --------------------------------------------------------------------------- selecting
def test_select_reports_everything():
    c = full(500)
    r = S.cloud_select(c, "label == 3 and intensity > 0.5")
    want = (c["attributes"]["label"] == 3) & (c["attributes"]["intensity"] > .5)
    assert np.array_equal(r["keep"], want) and np.array_equal(r["index"], np.flatnonzero(want))
    assert len(r["dropped"]) + len(r["index"]) == 500 and r["dropped_share"] == pytest.approx(1 - want.mean())
    assert len(r["reasons"]) == len(r["dropped"]) and "asked" in r["reasons"][0]
    same(C.cloud_take(c, want), r)
    # a selection of a selection
    r2 = S.cloud_select(r, "z > 0")
    assert np.array_equal(r2["index"], np.flatnonzero(want & (c["points"][:, 2] > 0)))
    assert len(r2["keep"]) == len(r["index"])


def scene(seed=0):
    r = np.random.default_rng(seed)
    floor = np.column_stack([r.random((20000, 2)) * 2, r.normal(0, .001, 20000)])
    stray = np.column_stack([r.random((200, 2)) * 2, r.uniform(.1, 1, 200)])
    return np.vstack([floor, stray])


def test_stray_points_are_found():
    p = scene()
    r = S.cloud_remove_outliers(p, 10)
    lost = ~r["keep"]
    assert lost[20000:].mean() > 0.97 and lost[:20000].mean() < 0.005
    r = S.cloud_remove_outliers(p, 6, measure="plane_distance", reference={"plane": (0, 0, 1, 0)})
    assert lost[20000:].all() or r["keep"][20000:].sum() == 0
    assert r["dropped_share"] == pytest.approx(200 / 20200, abs=2e-3)


def test_outliers_by_group():
    r = np.random.default_rng(0)
    dense, thin = r.random((3000, 3)) * .1, r.random((300, 3)) * 2 + 5
    c = C.cloud_make(np.vstack([dense, thin]), attributes={"label": np.r_[np.zeros(3000, int), np.ones(300, int)]})
    whole, each = S.cloud_remove_outliers(c, 8), S.cloud_remove_outliers(c, 8, group="label")
    assert (~whole["keep"])[3000:].all()               # by one median the thin object is a stray as a whole
    assert each["keep"][3000:].mean() > 0.97 and each["groups"]["rows"].tolist() == [3000, 300]
    few = S.cloud_remove_outliers(np.zeros((9, 3)), 5)
    assert few["keep"].all() and "MAD" in " ".join(few["notes"])


def test_places():
    c = full(3000)
    p = c["points"]
    keep = lambda **kw: S.cloud_select_in(c, **kw)["keep"]  # noqa: E731
    assert np.array_equal(keep(box=(-5, -6, -7, 5, 6, np.inf)),
                          (abs(p[:, 0]) <= 5) & (abs(p[:, 1]) <= 6) & (p[:, 2] >= -7))
    assert np.array_equal(keep(sphere=(1, 2, 3, 9)), np.linalg.norm(p - [1, 2, 3], axis=1) <= 9)
    assert np.array_equal(keep(cylinder=(0, 0, -5, 0, 0, 8, 6)),
                          (np.hypot(p[:, 0], p[:, 1]) <= 6) & (p[:, 2] >= -5) & (p[:, 2] <= 8))
    assert np.array_equal(keep(plane=(0, 0, -2, 4)), p[:, 2] <= 2)
    square = [(-5, -6), (5, -6), (5, 6), (-5, 6)]
    for poly in (square, square[::-1]):
        assert np.array_equal(keep(polygon=poly, z_range=(-3, 3)),
                              (abs(p[:, 0]) <= 5) & (abs(p[:, 1]) <= 6) & (abs(p[:, 2]) <= 3))
    assert np.array_equal(keep(polygon=square, outside=True), ~keep(polygon=square))
    # a dent, and the border
    dent = [(0, 0), (4, 0), (4, 4), (2, 1), (0, 4)]
    q = [(2, .5, 0), (2, 2, 0), (.5, 2, 0), (3.5, 2, 9), (2, 0, 0), (0, 0, 0), (4, 2, 0), (2, 1, 0), (5, 0, 0), (-1, 4, 0)]
    assert S.cloud_select_in(q, polygon=dent)["index"].tolist() == [0, 2, 3, 4, 5, 6, 7]


def test_tilted_box_takes_both_forms():
    import measure3d
    import pcseg
    r = np.random.default_rng(0)
    turn = C._quat_to_rot([.9, .1, -.3, .2])
    part = (r.random((800, 3)) * [4, 2, 1]) @ turn.T + [5, 6, 7]
    around = r.random((4000, 3)) * 12
    c = np.vstack([part, around])
    for box in (pcseg.obb(part), measure3d.smallest_box3(part)):
        keep = S.cloud_select_in(c, tilted_box=box)["keep"]
        assert keep[:800].all() and 0 < keep[800:].sum() < 60
    q = (around - [5, 6, 7]) @ turn
    box = {"center": turn @ [2, 1, .5] + [5, 6, 7], "axes": turn, "extents": (2, 1, .5)}
    assert np.array_equal(S.cloud_select_in(around, tilted_box=box)["keep"],
                          ((q >= 0) & (q <= [4, 2, 1])).all(1))


def test_near():
    c = full(1000)
    p = c["points"]
    d = np.linalg.norm(p - [1, 2, 3], axis=1)
    r = S.cloud_select_near(c, (1, 2, 3), count=20)
    assert set(r["index"]) == set(np.argsort(d)[:20]) and r["distance"] == pytest.approx(d[r["index"]], rel=REL)
    assert np.array_equal(S.cloud_select_near(c, (1, 2, 3), distance=8)["keep"], d <= 8)
    assert np.array_equal(S.cloud_select_near(c, (1, 2, 3), distance=8, outside=True)["keep"], d > 8)
    q = np.random.default_rng(9).normal(size=(30, 3)) * 5
    d = np.linalg.norm(p[:, None] - q[None], axis=2).min(1)
    assert np.array_equal(S.cloud_select_near(c, q, distance=3)["keep"], d <= 3)
    assert np.array_equal(S.cloud_select_near(c, C.cloud_make(q), distance=3)["keep"], d <= 3)
    r = S.cloud_select_near(c, ([(-50, -50, 0), (50, -50, 0), (0, 90, 0)], [(0, 1, 2)]), distance=2)
    inner = (abs(p[:, :2]) < 10).all(1)
    assert np.array_equal(r["keep"][inner], abs(p[inner, 2]) <= 2)
    assert S.cloud_select_near([(1, 0, 0), (-1, 0, 0), (0, 1, 0)], (0, 0, 0), count=2)["index"].tolist() == [0, 1]


# --------------------------------------------------------------------------- groups
def parts():
    r = np.random.default_rng(0)
    turn = C._quat_to_rot([.9, .1, -.3, .2])
    plate = (r.random((3000, 3)) - .5) * [40, 30, .5] @ turn.T + [100, 0, 0]
    rod = (r.random((900, 3)) - .5) * [60, 2, 2] @ turn.T + [0, 100, 0]
    ball = r.normal(size=(1500, 3))
    ball = ball / np.linalg.norm(ball, axis=1)[:, None] * 10
    c = C.cloud_make(np.vstack([plate, rod, ball, r.random((50, 3)) * 100]),
                     attributes={"label": np.repeat([12, 4, 7, -1], [3000, 900, 1500, 50]),
                                 "heat": np.repeat([1.0, 2, 3, 4], [3000, 900, 1500, 50])})
    return c, turn


def test_group_table():
    c, turn = parts()
    t = S.cloud_groups(c)
    assert set(t) == {n for n, i in S.GROUP_ITEMS.items() if i["group"] != "color"}
    assert t["label"].tolist() == [4, 7, 12] and t["points"].tolist() == [900, 1500, 3000]
    for g, label in enumerate((4, 7, 12)):
        p = c["points"][c["attributes"]["label"] == label]
        assert [t[a][g] for a in "xyz"] == pytest.approx(p.mean(0).tolist(), abs=1e-9)
        assert [t["size_" + a][g] for a in "xyz"] == pytest.approx(np.ptp(p, 0).tolist(), rel=REL)
        assert t["radius"][g] == pytest.approx(np.linalg.norm(p - p.mean(0), axis=1).max(), rel=1e-9)
        for k, i in S.GROUP_ITEMS.items():
            v = t.get(k, np.array([np.nan] * 3))[g]
            assert np.isnan(v) or i["min"] - 1e-12 <= v <= i["max"] + 1e-12, k
    assert (t["length"][2], t["breadth"][2], t["thickness"][2]) == pytest.approx((40, 30, .5), rel=.05)
    assert t["hull_volume"][1] == pytest.approx(4 / 3 * np.pi * 1000, rel=.02)
    axis, normal = (np.array([t[n + a] for a in "xyz"]).T for n in ("axis_", "normal_"))
    assert abs(axis[0] @ turn[:, 0]) > .9999 and abs(normal[2] @ turn[:, 2]) > .9999
    assert t["linearity"][0] > .99 and t["planarity"][2] == pytest.approx(9 / 16, abs=.03) and t["scattering"][1] > .8
    assert S.cloud_groups(c, "mean_heat")["mean_heat"] == pytest.approx([2, 3, 1])
    # any order of the points
    o = np.random.default_rng(1).permutation(len(c["points"]))
    u = S.cloud_groups(C.cloud_take(c, o))
    assert len(t) >= 5
    for k in t:
        assert u[k] == pytest.approx(t[k], rel=1e-7, abs=1e-9, nan_ok=True), k


def test_select_groups():
    c, _ = parts()
    r = S.cloud_select_groups(c, "top(points, 2)")
    assert r["groups"].tolist() == [7, 12] and r["dropped_groups"].tolist() == [4] and len(r["reasons"]) == 1
    assert np.unique(r["attributes"]["label"]).tolist() == [7, 12] and "50 points are in no group" in r["notes"]
    assert np.array_equal(r["points"], c["points"][r["index"]]) and len(r["points"]) == 4500
    assert S.cloud_select_groups(c, "linearity > 0.9 and length in [50, 70]")["groups"].tolist() == [4]
    assert S.cloud_select_groups(c, at=(101, 1, 0))["groups"].tolist() == [12]
    assert S.cloud_select_groups(c, "points > 1000", at=[(101, 1, 0), (0, 99, 0)])["groups"].tolist() == [12]
    # numbers in like and nearest are group numbers
    assert S.cloud_select_groups(c, "like(7, 10%, length)")["groups"].tolist() == [7]
    assert S.cloud_select_groups(c, "nearest(12, 1, points)")["groups"].tolist() == [12]
    with pytest.raises(ValueError, match="names group 2"):
        S.cloud_select_groups(c, "like(2, 10%, length)")
    with pytest.raises(ValueError, match="group by"):
        S.cloud_groups(c, group="nobody")
    e = S.cloud_select_groups(C.cloud_take(c, []), "points > 3")
    assert e["points"].shape == (0, 3) and e["groups"].size == 0


def test_which_number_means_no_group():
    def cloud(numbers):
        return C.cloud_make(np.eye(3)[[0, 1, 2, 0]], attributes={"label": numbers})
    # from 1, nothing to ask; the numbers stay those of the input
    assert S.cloud_groups(cloud([1, 1, 3, 3]))["label"].tolist() == [1, 3]
    # a negative number: groups from 0, and it is told
    r = S.cloud_select_groups(cloud([0, 0, 2, -1]), "points >= 1")
    assert r["groups"].tolist() == [0, 2] and r["index"].tolist() == [0, 1, 2] and "groups from 0" in " ".join(r["notes"])
    # 0 without a negative number can mean either
    for call in (lambda: S.cloud_groups(cloud([0, 0, 1, 1])), lambda: S.cloud_select_groups(cloud([0, 0, 1, 1]), "points > 1"),
                 lambda: S.cloud_groups(cloud([0.0, np.nan, 1, 1]))):
        with pytest.raises(ValueError, match="none=0 .*none=-1 .*group_label_convert"):
            call()
    assert S.cloud_groups(cloud([0, 0, 1, 1]), none=0)["label"].tolist() == [1]
    assert S.cloud_groups(cloud([0, 0, 1, 1]), none=-1)["label"].tolist() == [0, 1]
    r = S.cloud_select_groups(cloud([0, 0, 1, 1]), "points > 1", none=0)
    assert r["groups"].tolist() == [1] and r["index"].tolist() == [2, 3] and "2 points are in no group" in r["notes"]
    assert S.cloud_groups(cloud([0, -1, 1, 1]), none=-1)["label"].tolist() == [0, 1]
    with pytest.raises(ValueError, match="negative numbers"):
        S.cloud_groups(cloud([0, -1, 1, 1]), none=0)
    with pytest.raises(ValueError, match="none must be"):
        S.cloud_groups(cloud([1, 1, 1, 1]), none=1)
    assert S.cloud_groups(cloud(["a", "b", "b", "b"]), "points")["points"].tolist() == [1, 3]


def test_empty_clouds():
    e = C.cloud_make(np.zeros((0, 3)), attributes={"label": np.zeros(0, int)})
    ref = {"plane": (0, 0, 1, 0), "cloud": [(0, 0, 0)], "mesh": (np.eye(3), [(0, 1, 2)])}
    t = S.cloud_features(e, reference=ref, radius=1.0)
    assert t["mesh_distance"].shape == t["neighbors"].shape == t["planarity"].shape == (0,)
    assert S.cloud_remove_outliers(e)["keep"].shape == (0,) and S.cloud_select(e, "z > 1")["dropped_share"] == 0
    assert S.cloud_select_near(e, (0, 0, 0), count=3)["distance"].shape == (0,)
    assert S.cloud_select_in(e, polygon=[(0, 0), (1, 0), (0, 1)])["keep"].shape == (0,)
    assert S.cloud_groups(e)["points"].shape == (0,)
    one = S.cloud_features([(1, 2, 3)], radius=1.0)
    assert np.isnan(one["neighbor_distance"][0]) and one["neighbors"][0] == 0


@pytest.mark.parametrize("call, words", [
    (lambda p: S.cloud_select(p, "hight > 1"), "height"), (lambda p: S.cloud_select(p, "height > 1"), "reference"),
    (lambda p: S.cloud_select(p, "nx > 1"), "estimate_normals"), (lambda p: S.cloud_select(p, "red > 1"), "no colours"),
    (lambda p: S.cloud_select(p, "neighbors > 1"), "radius"),
    (lambda p: S.cloud_features(p, reference={"plain": 1}), "unknown reference"),
    (lambda p: S.cloud_features(p, "height", reference={"plane": (0, 0, 0, 1)}), "no direction"),
    (lambda p: S.cloud_features(p, "mesh_distance", reference={"mesh": (p, [(0, 1, 9)])}), "no vertex"),
    (lambda p: S.cloud_features(p, k=0), "at least 1"), (lambda p: S.cloud_features(p, up=(0, 0, 0)), "length 0"),
    (lambda p: S.cloud_select_in(p), "exactly one"), (lambda p: S.cloud_select_in(p, box=(0, 0, 0, -1, 1, 1)), "min <= max"),
    (lambda p: S.cloud_select_in(p, sphere=(0, 0, 0, 1), z_range=(0, 1)), "polygon only"),
    (lambda p: S.cloud_select_in(p, tilted_box={"center": (0, 0, 0)}), "obb"),
    (lambda p: S.cloud_select_near(p, (0, 0, 0)), "distance"), (lambda p: S.cloud_select_near(p, [], count=1), "nothing"),
    (lambda p: S.cloud_select_near(p, (0, 0, 0), count=1, outside=True), "distance only"),
    (lambda p: S.cloud_remove_outliers(p, group="label"), "group by"),
    (lambda p: S.cloud_select_groups(C.cloud_make(p, attributes={"label": [1, 1, 2]})), "condition, or places"),
    (lambda p: S.cloud_groups(C.cloud_make(p, attributes={"label": [1, .5, 1]})), "decimals"),
])
def test_refusals_of_selecting(call, words):
    with pytest.raises(ValueError, match=words):
        call(np.eye(3))
