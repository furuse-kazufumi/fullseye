"""gssel: 3-D Gaussian Splatting with every column — read, measured, selected, cleaned, drawn and written."""
import numpy as np
import pytest

import cloudsel
import gsplatnp
import gssel as G
import gsviewer


def make(n=300, seed=0):
    r = np.random.default_rng(seed)
    q = r.normal(size=(n, 4))
    return {"xyz": r.random((n, 3)) * 4, "scale": r.uniform(.01, .2, (n, 3)), "rot": q / np.linalg.norm(q, axis=1)[:, None],
            "rgb": r.random((n, 3)), "opacity": r.uniform(.05, .95, n)}


def trained(path, n=300, seed=0):
    """A PLY as the training programs write it: degree 3, normals of 0, and a column of another program."""
    r = np.random.default_rng(seed)
    names = ["x", "y", "z", "nx", "ny", "nz"] + ["f_dc_%d" % k for k in range(3)] + ["f_rest_%d" % k for k in range(45)] + [
        "opacity", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]
    v = r.normal(size=(n, len(names))).astype("<f4")
    v[:, names.index("scale_0"):names.index("scale_0") + 3] -= 3
    rec = np.zeros(n, [(k, "<f4") for k in names] + [("part", "<i4")])
    for j, k in enumerate(names):
        rec[k] = v[:, j]
    rec["part"] = r.integers(0, 4, n)
    head = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n%sproperty int part\nend_header\n" % (
        n, "".join("property float %s\n" % k for k in names))
    with open(path, "wb") as f:
        f.write(head.encode() + rec.tobytes())
    return rec


def test_select_and_write_keep_the_bits_of_every_column(tmp_path):
    a, b = str(tmp_path / "a.ply"), str(tmp_path / "b.ply")
    rec = trained(a)
    g = G.gs_read(a)
    old = gsplatnp.gs_read_file(a)
    assert all(np.array_equal(g[k], old[k]) for k in ("xyz", "rgb", "opacity", "scale", "rot")) and g["sh_degree"] == 3
    G.gs_write(g, b)
    with open(a, "rb") as f, open(b, "rb") as h:
        assert f.read().split(b"end_header\n", 1)[1] == h.read().split(b"end_header\n", 1)[1]
    s = G.gs_select(G.gs_select(g, "opacity > 0.4"), "red > 0.5 or flatness > 3")
    assert 0 < len(s["index"]) < 300
    G.gs_write(s, b)
    back = G.gs_read(b)
    assert len(rec.dtype.names) >= 14
    for k in rec.dtype.names:
        assert np.array_equal(back["columns"][k], rec[k][s["index"]]), k
    # a changed value is encoded again, the others keep their bits
    s["opacity"] = np.full(len(s["index"]), .25)
    G.gs_write(s, b)
    back = G.gs_read(b)
    assert back["opacity"] == pytest.approx(.25, abs=1e-7) and np.array_equal(back["columns"]["f_rest_44"], rec["f_rest_44"][s["index"]])
    s["rot"] = np.tile([1.0, 0, 0, 0], (len(s["index"]), 1))
    assert "were not turned" in " ".join(G.gs_write(s, b)["notes"])
    n = G.gs_write(s, str(tmp_path / "c.splat"))["notes"]
    assert "left out" in n[0] and "part" in n[1]


def test_splat_round_trip_and_conversion(tmp_path):
    a, b, c = (str(tmp_path / k) for k in ("a.splat", "b.splat", "c.ply"))
    G.gs_write(make(), a)
    g = G.gs_read(a)
    G.gs_write(g, b)
    with open(a, "rb") as f, open(b, "rb") as h:
        assert f.read() == h.read()
    G.gs_write(g, c)
    p = G.gs_read(c)
    G.gs_write(p, b)                                   # through the PLY and back: at most the last step of the 8-bit turn
    q = G.gs_read(b)
    assert np.array_equal(q["rgb"], g["rgb"]) and np.array_equal(q["opacity"], g["opacity"])
    assert p["scale"] == pytest.approx(g["scale"], rel=1e-6)
    full = {**make(3), "opacity": np.array([0, .5, 1.0])}
    assert "logit" in G.gs_write(full, c)["notes"][0] and G.gs_read(c)["opacity"] == pytest.approx([0, .5, 1], abs=1.1e-3)


def test_values_by_hand():
    t = np.sin(np.pi / 4)
    g = {"xyz": np.array([(0, 0, 0), (0, 0, 1), (0, 4, 0.0)]), "scale": np.array([(3, 2, 1), (.1, 4, 2), (2, 2, 2.0)]),
         "rot": np.array([(1, 0, 0, 0), (t, 0, 0, t), (1, 0, 0, 0)]), "rgb": np.array([(1, 0, 0), (0, 1, 0), (.5, .5, .5)]),
         "opacity": np.array([.1, .5, .9])}
    v = G.gs_features(g, radius=1.5)
    assert set(v) == set(G.GS_ITEMS)
    want = {"length": [3, 4, 2], "breadth": [2, 2, 2], "thickness": [1, .1, 2], "elongation": [1.5, 2, 1], "flatness": [2, 20, 1],
            "nx": [0, 0, np.nan], "ny": [0, 1, np.nan], "nz": [1, 0, np.nan], "slope_deg": [0, 90, np.nan],
            "hue_deg": [0, 120, np.nan], "opacity": [.1, .5, .9], "group": [1, 1, 2], "group_size": [2, 2, 1],
            "gap": [2.5 / 3, (1 + np.sqrt(17)) / 8, (4 + np.sqrt(17)) / 4]}
    for k, w in want.items():
        assert v[k] == pytest.approx(w, abs=1e-9, nan_ok=True), k
    assert G.gs_features(g, "height", reference={"plane": (0, 0, 1, 0)})["height"].tolist() == [0, 1, 0]
    c = G.gs_to_cloud(g)
    assert "turn of each Gaussian" in c["notes"][0]
    keep = cloudsel.cloud_select_in(c, box=(-1, -1, -1, 1, 1, 1))["keep"]
    assert G.gs_take(g, keep)["index"].tolist() == [0, 1]


def test_clumps_against_every_pair():
    r = np.random.default_rng(0)
    for radius in (.02, .05, .09, .3):
        p = np.vstack([r.random((500, 3)), r.normal(.5, .02, (400, 3)), [(.5, .5, 3)]])
        near = np.linalg.norm(p[:, None] - p[None], axis=2) <= radius
        label = np.arange(len(p))
        while True:
            new = np.where(near, label[None], len(p)).min(1)
            if np.array_equal(new, label):
                break
            label = new
        g, size = G._clumps(p, radius)
        assert np.array_equal(size, np.bincount(label)[label])
        assert len(np.unique(label)) == len(np.unique(g)) == len(np.unique(label * len(p) + g))
        assert (np.diff(size[np.argsort(g, kind="stable")]) <= 0).all()


def test_the_same_from_every_form(tmp_path):
    v = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0.0)])
    world = gsplatnp.gs_from_world({"V": v, "F": np.array([(0, 1, 2), (0, 2, 3)]), "face_color": np.array([(1, 0, 0), (0, 0, 1.0)]),
                                    "face_label": np.zeros(2, int)}, spacing=.05)
    f = str(tmp_path / "a.ply")
    G.gs_write(world, f)
    g = G.gs_read(f)
    a, b = G.gs_features(world, ["length", "flatness", "nz", "red"]), G.gs_features(g, ["length", "flatness", "nz", "red"])
    for k in a:
        assert a[k] == pytest.approx(b[k], abs=2e-5, rel=2e-5), k
    part = G.gs_select(world, "red > 0.5")
    assert part["R"].shape == (len(part["index"]), 3, 3) and np.array_equal(part["spacing_obj"], world["spacing_obj"])
    # all of them can be drawn; without light the pictures are the same
    pose, K = np.eye(4), np.array([(60, 0, 32), (0, 60, 32), (0, 0, 1.0)])
    pose[:3, 3] = (-.5, -.5, -2)
    x, y = gsplatnp.gs_render(world, pose, K, 64, 64, ambient=1.0), gsplatnp.gs_render(g, pose, K, 64, 64)
    assert np.abs(x["color"] - y["color"]).max() < 1e-4 and y["alpha"].max() > .9
    red = gsplatnp.gs_render(G.gs_select(g, "red > 0.5"), pose, K, 64, 64, sky=(0, 0, 0))["color"]
    assert red[..., 2].max() == 0 and red[..., 0].max() > .9
    assert "<html" in gsviewer.gs_viewer_html(part)["html"].lower()


def test_floaters_and_what_stays():
    r = np.random.default_rng(0)
    g = make(4000, 1)
    g["xyz"][:, 2] *= .01
    g["scale"] = np.tile([.05, .05, .005], (4000, 1)) * r.uniform(.7, 1.3, (4000, 1))
    bad = {"xyz": np.array([(1, 1, 1.5), (2, 3, 2), (3, 3, 3), (2, 2, .5)]), "scale": np.array([(.9, .9, .8), (.8, .01, .01), (.01, .01, .01),
           (.05, .05, .05)]), "rot": np.eye(4)[[0] * 4], "rgb": np.ones((4, 3)), "opacity": np.array([.5, .5, .9, .001])}
    # a coarse field far away, as a sky: large and wide apart, but like its neighbours
    sky = {"xyz": r.random((500, 3)) * 400 + 500, "scale": np.full((500, 3), 12.0), "rot": np.eye(4)[[0] * 500],
           "rgb": np.ones((500, 3)), "opacity": np.full(500, .5)}
    g = {k: np.concatenate([g[k], bad[k], sky[k]]) for k in g}
    c = G.gs_remove_floaters(g)
    assert c["dropped"].tolist() == [4000, 4001, 4002, 4003] and all(c["why"][k] >= 1 for k in ("large", "needle", "alone", "faint"))
    assert len(c["reasons"]) == 4 and "times as long" in c["reasons"][0] and "opacity" in c["reasons"][3]
    assert G.gs_remove_floaters(g, large=None, needle=None, alone=None, faint=None)["keep"].all()
    o = r.permutation(len(g["xyz"]))
    assert np.array_equal(G.gs_remove_floaters(G.gs_take(g, o))["keep"], c["keep"][o])


def test_values_that_are_not_finite(tmp_path):
    f = str(tmp_path / "a.ply")
    rec = trained(f, 10)
    raw = bytearray(open(f, "rb").read())
    at = len(raw) - 10 * rec.itemsize + 3 * rec.itemsize
    raw[at:at + 4] = np.float32(np.nan).tobytes()
    open(f, "wb").write(raw)
    g = G.gs_read(f)
    assert g["index"].tolist() == [0, 1, 2, 4, 5, 6, 7, 8, 9] and "1 of 10" in g["notes"][0] and len(g["columns"]["x"]) == 9


@pytest.mark.parametrize("call, words", [
    (lambda g: G.gs_select(g, "opacty > 1"), "opacity"), (lambda g: G.gs_features(g, "group"), "radius"),
    (lambda g: G.gs_select({}, "opacity > 1"), "gs must be"), (lambda g: G.gs_take(g, [9]), r"0\.\.4"),
    (lambda g: G.gs_take(g, [True]), "yes/no"), (lambda g: G.gs_select({"xyz": g["xyz"]}, "x > 1"), "lacks"),
    (lambda g: G.gs_take({**g, "rgb": g["rgb"][:2]}, [0]), "one length"), (lambda g: G.gs_write("a.ply", g), "order is"),
    (lambda g: G.gs_write(g, "a.obj"), "formats"), (lambda g: G.gs_read("a.obj"), "formats"),
    (lambda g: G.gs_write({**g, "rgb": g["rgb"] * 3}, "a.ply"), "0..1"), (lambda g: G.gs_remove_floaters(g, large=0), "large"),
])
def test_refusals(call, words, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match=words):
        call(make(5))
    assert not list(tmp_path.iterdir())


def test_empty():
    e = G.gs_take(make(5), [])
    assert G.gs_select(e, "opacity > 0.5 and gap > 1")["keep"].shape == (0,) and G.gs_remove_floaters(e)["why"]["faint"] == 0
    assert G.gs_to_cloud(e)["points"].shape == (0, 3) and G.gs_remove_floaters(make(1))["keep"].all()
