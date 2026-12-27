# -*- coding: utf-8 -*-
"""Review of 1.3.6: clouds, Gaussians, tiles and groups (findings 2, 5, 6, 7, 9, 11, 12, 21, 28, 29, 33, 34, 35)."""
import numpy as np
import pytest

import fullseye as fs
from fullseye import TilingError, cloud_make, cloud_merge, cloud_read, cloud_write, run_pipeline, run_tiled
from tile_data import TILE_CLASSES

RNG = np.random.default_rng(136)


def picture(h=61, w=47):
    y, x = np.mgrid[:h, :w]
    return np.clip(.5 + .3 * np.sin(x / 5) * np.cos(y / 7) + .1 * np.random.default_rng(5).standard_normal((h, w)), 0, 1)


class Wrapped:
    """An array-like that is no ndarray; with ``copies`` its parts are copies, as from h5py."""

    def __init__(self, data, copies=False):
        self.data, self.shape, self.dtype, self.copies = data, data.shape, data.dtype, copies

    def __getitem__(self, at):
        return self.data[at].copy() if self.copies else self.data[at]

    def __setitem__(self, at, value):
        self.data[at] = value


# ---- 2: the output is the input --------------------------------------------------------------------- #
def _aliases(tmp_path):
    a = picture()
    big = np.zeros((70, 47))
    path = tmp_path / "a.npy"
    np.save(path, a)
    mm = np.load(path, mmap_mode="r+")
    w = Wrapped(a)
    return {
        "same array": (a, a), "view": (a, a[:]), "shifted view": (big[:61], big[3:64]), "flipped": (a, a[::-1]),
        "same wrapper": (w, w), "two wrappers": (Wrapped(a), Wrapped(a)), "array and wrapper": (a, Wrapped(a)),
        "wrapper and array": (Wrapped(a), a), "copying wrapper": (Wrapped(a, True), a),
        "two copying wrappers": (Wrapped(a, True), Wrapped(a, True)), "mixed wrappers": (Wrapped(a, True), Wrapped(a)),
        "wrapped shifted views": (Wrapped(big[:61]), Wrapped(big[3:64])),
        "memmap": (mm, mm), "memmap twice": (mm, np.load(path, mmap_mode="r+")),
        "plain view of a memmap": (np.asarray(mm), np.asarray(np.load(path, mmap_mode="r+"))),
        "path and memmap": (path, mm), "path and view": (path, np.asarray(mm)), "path and wrapper": (path, Wrapped(mm)),
        "same path": (path, path), "path as text": (path, str(path)),
    }


ALIASES = ["same array", "view", "shifted view", "flipped", "same wrapper", "two wrappers", "array and wrapper",
           "wrapper and array", "copying wrapper", "two copying wrappers", "mixed wrappers", "wrapped shifted views", "memmap",
           "memmap twice", "plain view of a memmap", "path and memmap", "path and view", "path and wrapper", "same path",
           "path as text"]


@pytest.mark.parametrize("case", ALIASES)
def test_an_output_that_is_the_input_is_refused_before_any_write(case, tmp_path):
    source, out = _aliases(tmp_path)[case]

    def content():
        return np.array(np.load(source) if not hasattr(source, "shape") else source[:, :])
    before = content()
    with pytest.raises(TilingError, match="out is the source"):
        run_tiled(source, "gerode", out=out, tile=16)
    assert before.std() > 0 or case in ("shifted view", "wrapped shifted views")
    assert content().tobytes() == before.tobytes()


def test_outputs_beside_the_input_are_still_taken():
    a = picture()
    want = run_pipeline(a, "gerode")
    both = np.stack([a, np.zeros_like(a)], axis=-1)                    # one array, two channels: no common byte
    run_tiled(both[..., 0], "gerode", out=both[..., 1], tile=16)
    assert both[..., 1].tobytes() == want.tobytes() and both[..., 0].tobytes() == a.tobytes()
    halves = np.vstack([a, np.zeros_like(a)])
    run_tiled(Wrapped(halves[:61]), "gerode", out=Wrapped(halves[61:]), tile=16)
    assert halves[61:].tobytes() == want.tobytes()
    out = np.zeros_like(a)
    run_tiled(Wrapped(a, True), "gerode", out=Wrapped(out, True), tile=16)
    assert out.tobytes() == want.tobytes()


def test_h5py_datasets(tmp_path):
    h5py = pytest.importorskip("h5py")
    with h5py.File(tmp_path / "a.h5", "w") as f:
        f["a"], f["b"] = picture(), np.zeros((61, 47))
        with pytest.raises(TilingError, match="out is the source"):
            run_tiled(f["a"], "gerode", out=f["a"], tile=16)             # two objects, one dataset
        run_tiled(f["a"], "gerode", out=f["b"], tile=16)
        assert f["b"][:].tobytes() == run_pipeline(picture(), "gerode").tobytes()


# ---- 6: masked input -------------------------------------------------------------------------------- #
@pytest.mark.parametrize("wrap", [lambda m: m, Wrapped])
@pytest.mark.parametrize("name", ["invert", "gaussian", "otsu", "mean_box"])
def test_masked_samples_are_refused_in_tiles(name, wrap):
    m = np.ma.array(picture(), mask=np.zeros((61, 47), bool))
    assert run_tiled(wrap(m), name, tile=16).tobytes() == run_pipeline(picture(), name).tobytes()      # nothing masked
    m[40, 30] = np.ma.masked
    with pytest.raises(ValueError, match="mask"):
        run_tiled(wrap(m), name, tile=16)


# ---- 29: the same bits for every type --------------------------------------------------------------- #
TILED = sorted(n for n, row in TILE_CLASSES.items() if row[0] != "refused" and fs.tile_info(n)["tile_class"] != "refused")
KINDS = {"f2": lambda v: v.astype("f2"), "f4": lambda v: v.astype("f4"), ">f4": lambda v: v.astype(">f4"), "f8": lambda v: v,
         "u1": lambda v: (v * 255).astype("u1"), "u2": lambda v: (v * 65535).astype("u2"),
         "i4": lambda v: (v * 9e5).astype("i4"), "?": lambda v: v > .5}


def _compare(kind, stages, tiles, allowed=()):
    """How many ways of cutting were compared (0 if the ordinary call or the tiled one refuses this type)."""
    v, n = KINDS[kind](picture()), 0
    how = dict(on_error="raise") if "f" in kind else {}
    try:
        whole = run_pipeline(v, stages, fast=False, **how)
    except Exception:                                # noqa: BLE001 - no ordinary result, nothing to compare
        return 0
    for tile in tiles:
        try:
            got = run_tiled(v, stages, tile=tile)
        except (TilingError, TypeError) as e:
            assert any(t in str(e) for t in allowed), (kind, stages, e)
            continue
        assert got.dtype == whole.dtype and got.tobytes() == whole.tobytes(), (kind, stages, tile)
        n += 1
    return n


@pytest.mark.parametrize("kind", KINDS)
def test_every_operator_gets_every_type_from_the_stage_before(kind):
    """``identity`` hands the type of the image on, so the next operator computes in it."""
    done = sum(_compare(kind, [("identity", .5, .5), (n, .5, .5)], [(17, 13)], ("mean of a float16", "boolean subtract"))
               for n in TILED)
    assert len(TILED) > 200 and done > len(TILED) * (.8 if kind != "f2" else .3)


@pytest.mark.parametrize("kind", ["f4", "f8", "u1", "?"])
@pytest.mark.parametrize("tail", [["mean_box"], ["mean_box", "mean_box_wh"], ["std_filter"], ["sk_otsu"], ["sk_yen"],
                                  ["hx_char_threshold"], ["mean_box", "sobel_mag", "otsu"], ["median", "mean_box", "invert"]])
def test_pipelines_in_every_cut(kind, tail):
    done = sum(_compare(kind, [("identity", .5, .5)] + [(n, a, b) for n in tail], [(17, 13), (7, 47), 61, (1, 47), 20],
                        ("boolean subtract",)) for a, b in ((.5, .5), (.2, .3), (.9, .7)))
    assert done >= 10 or kind == "?"


def test_random_chains_in_float32():
    r = np.random.default_rng(29)
    done = sum(_compare("f4", [("identity", .5, .5)] + [(str(r.choice(TILED)), round(float(r.random()), 2), .4)
                                                        for _ in range(2)], [(17, 13)]) for _ in range(60))
    assert done > 30


# ---- 5: far points ---------------------------------------------------------------------------------- #
def _turn(seed):
    q, r = np.linalg.qr(np.random.default_rng(seed).standard_normal((3, 3)))
    q = q * np.sign(np.diag(r))
    return q if np.linalg.det(q) > 0 else q[:, ::-1]


FAR = [(0, 2.0 ** 30, 0), (3e12, -5e11, 1e3), (-1e15, 0, 0)]


@pytest.mark.parametrize("far", FAR)
@pytest.mark.parametrize("seed", range(4))
def test_a_far_point_changes_nothing_for_the_others(far, seed):
    r = np.random.default_rng(seed)
    axes = np.eye(3) if seed == 0 else _turn(seed)
    p = (r.random((400, 3)) - .5) * 3
    p[:40, 0] = np.repeat([1 + 2e-6, 1 - 2e-6, -1 - 1e-9, 1 + 1e-4], 10)            # just outside and inside of a face
    p = p @ axes.T
    more = np.vstack([p, [far]])
    label = np.r_[np.arange(400) % 3 + 1, 9]
    shapes = [dict(tilted_box={"center": (0, 0, 0), "axes": axes, "extents": (1, 1, 1)}),
              dict(cylinder=(*(-axes[:, 0]), *axes[:, 0], 1.0)), dict(sphere=(0, 0, 0, 1.0)), dict(plane=(*axes[:, 0], -1.0))]
    for shape in shapes:
        keep = fs.cloud_select_in(p, **shape)["keep"]
        assert 0 < keep.sum() < 400
        assert (fs.cloud_select_in(more, **shape)["keep"][:400] == keep).all()
    x = p @ axes[:, 0]
    assert not fs.cloud_select_in(more, **shapes[0])["keep"][:400][np.abs(x) > 1 + 1e-12].any()
    names = ["curvature", "planarity", "linearity"]
    a, b = fs.cloud_features(p * 1e-3, names, k=8), fs.cloud_features(np.vstack([p * 1e-3, [far]]), names, k=8)
    for n in names:
        assert np.isfinite(a[n]).all() and b[n][:400] == pytest.approx(a[n], rel=2.3e-10, abs=1e-12)
    a = fs.cloud_groups(cloud_make(p * 1e-3, attributes={"label": label[:400]}), ["curvature", "axis_x"])
    b = fs.cloud_groups(cloud_make(np.vstack([p * 1e-3, [far]]), attributes={"label": label}), ["curvature", "axis_x"])
    assert sorted(a) == ["axis_x", "curvature"]
    for n in ("axis_x", "curvature"):
        assert np.isfinite(a[n]).all() and b[n][:3] == pytest.approx(a[n], rel=2.3e-10)


@pytest.mark.parametrize("offset", [0, 1e3, 1e6])
@pytest.mark.parametrize("size", [(1, 1, 1), (1e-3, 1, 50), (100, .1, .1)])
def test_points_on_the_border_stay_inside(offset, size):
    for seed in range(12):
        r, turn = np.random.default_rng(seed), _turn(seed)
        corners = np.array(np.meshgrid(*[[-.5, .5]] * 3)).reshape(3, -1).T * size
        p = np.vstack([corners, (r.random((30, 3)) - .5) * size]) @ turn.T + offset * r.standard_normal(3)
        assert fs.cloud_select_in(p, tilted_box=fs.obb(p))["keep"].all()
        assert fs.cloud_select_in(p, tilted_box=fs.smallest_box3(p))["keep"].all()
        way, angle = turn[:, 2] * size[2], r.random(12) * 6.28
        rim = p[0] + np.outer(np.cos(angle), turn[:, 0]) * size[0] + np.outer(np.sin(angle), turn[:, 1]) * size[0]
        assert fs.cloud_select_in(np.vstack([rim, rim + way]), cylinder=(*p[0], *(p[0] + way), size[0]))["keep"].all()


def _splats(p, **more):
    n = len(p)
    return {"xyz": np.asarray(p, float), "scale": np.full((n, 3), .02), "rot": np.tile([1., 0, 0, 0], (n, 1)),
            "rgb": np.full((n, 3), .5), "opacity": np.full(n, .9), **more}


@pytest.mark.parametrize("far", [*FAR, (-1e17, 0, 0), (0, 3e19, 0)])
def test_clumps_do_not_depend_on_a_far_gaussian(far):
    """Pairs at distance 1/2, clumps of different sizes at distance 2; radius 1."""
    p = np.array([(2.5 * c + .5 * (k % 2), .5 * (k // 2), 0) for c in range(6) for k in range(2 + 2 * c)])
    from scipy.sparse.csgraph import connected_components
    want = connected_components(np.linalg.norm(p[:, None] - p[None], axis=2) <= 1)[1]
    a = fs.gs_features(_splats(p), ["group", "group_size"], radius=1.0)
    b = fs.gs_features(_splats(np.vstack([p, [far]])), ["group", "group_size"], radius=1.0)
    assert len(set(want)) == 6 == len(set(a["group"])) == len(set(zip(want, a["group"])))
    assert (b["group"][:-1] == a["group"]).all() and (b["group_size"][:-1] == a["group_size"]).all()


def test_clumps_in_a_dense_field():
    from scipy.sparse.csgraph import connected_components
    p = np.random.default_rng(0).random((400, 3)) * 4
    want = connected_components(np.linalg.norm(p[:, None] - p[None], axis=2) <= .3)[1]
    for far in ((9, 9, 9), (-1e17, 0, 0)):
        t = fs.gs_features(_splats(np.vstack([p, [far]])), ["group", "group_size"], radius=.3)
        g, size = t["group"][:-1], t["group_size"][:-1]
        assert len(set(zip(want, g))) == len(set(want)) == len(set(g)) > 100
        assert (size == np.bincount(want)[want]).all() and (np.diff(size[np.argsort(g, kind="stable")]) <= 0).all()
        first = [np.flatnonzero(g == k)[0] for k in sorted(set(g[size == 1]))]
        assert first == sorted(first)                # equal ones in the order of the rows


# ---- 7: masked points -------------------------------------------------------------------------------- #
def test_masked_values_never_reach_the_geometry():
    r = np.random.default_rng(7)
    p, k = r.random((60, 3)) + [0, 0, 4], np.array([[50., 0, 16], [0, 50, 16], [0, 0, 1]])
    uv, n, plane = r.random((60, 2)) * 30, np.tile([0, 0, 1.], (60, 1)), np.array([0, 0, 1., -4])
    second = k @ np.c_[np.eye(3), [.1, 0, 0]]
    calls = {
        "inertia_tensor": (p,), "central_moments": (p,), "principal_moments": (p,), "moment_invariants": (p,),
        "d2_distribution": (p,), "a3_distribution": (p,), "extent_signature": (p,), "obb": (p,), "fit_plane": (p,),
        "aabb": (p,), "plane_distance": (p, plane), "height_above_plane": (p, plane), "crop_box": (p, np.zeros(3), np.ones(3)),
        "crop_sphere": (p, np.zeros(3), 5.0), "region_growing": (p, n), "euclidean_clusters": (p,),
        "project_points": (p, k), "backproject": (uv, p[:, 2], k), "depth_to_points": (r.random((8, 8)) + 1, k),
        "triangulate": (uv, uv + 1, k @ np.eye(3, 4), second), "cloud_make": (p,), "cloud_points": (p,),
        "cloud_features": (p, "z")}
    seen = 0
    import camera, descriptors3d, moments3d, pcseg                    # noqa: E401
    for name, args in calls.items():
        f = next(getattr(m, name) for m in (moments3d, descriptors3d, pcseg, camera, fs) if hasattr(m, name))
        want = f(*args)
        for j, a in enumerate(args):
            if not isinstance(a, np.ndarray):
                continue
            free = f(*args[:j], np.ma.array(a), *args[j + 1:])         # a mask that hides nothing is no obstacle
            assert repr(free) == repr(want)
            hide = np.zeros(a.shape, bool)
            hide[-1] = True
            with pytest.raises(ValueError, match="mask"):
                f(*args[:j], np.ma.array(a, mask=hide), *args[j + 1:])
            seen += 1
    assert seen >= len(calls)
    cloud = dict(points=p)
    for part in (dict(normals=n), dict(colors=p / 9), dict(attributes={"v": p[:, 0]})):
        part = {k: {"v": np.ma.array(v["v"], mask=v["v"] > .5)} if k == "attributes" else np.ma.array(v, mask=v == v[0])
                for k, v in part.items()}
        with pytest.raises(ValueError, match="mask"):
            cloud_make({**cloud, **part})
    with pytest.raises(ValueError, match="mask"):
        fs.gs_to_cloud(_splats(p, opacity=np.ma.array(np.full(60, .5), mask=np.arange(60) == 3)))


# ---- 9, 28: no value is lost in a file ---------------------------------------------------------------- #
def _column(kind, n):
    if kind == "?":
        return np.arange(n) % 2 == 0
    if kind[0] == "f":
        v = np.array([0.1, -0.0, np.nan, np.inf, -np.inf, 1 / 3, np.finfo(kind).max, np.finfo(kind).tiny], kind)
    else:
        i = np.iinfo(kind)
        v = np.array([i.max, i.max - 1, 0, i.min, 1, i.min + 1, i.max // 2 + 1, 7], kind)
    return np.resize(v, n)


TYPES = ["?", "i1", "u1", "i2", "u2", "i4", "u4", "i8", "u8", "f2", "f4", "f8"]


@pytest.mark.parametrize("ext", [".ply", ".pcd", ".npz"])
@pytest.mark.parametrize("kind", TYPES)
def test_every_type_survives_every_format(kind, ext, tmp_path):
    n, path = 8, str(tmp_path / ("a" + ext))
    v, p = _column(kind, n), RNG.random((n, 3)) * 1e6
    c = cloud_make(p, attributes={"v": v})
    if ext == ".ply" and kind in ("i8", "u8"):
        with pytest.raises(ValueError, match="v holds whole numbers beyond 32 bits"):
            cloud_write(c, path)
        c = cloud_make(p, attributes={"v": np.resize(np.array([3, 4], kind), n)})      # small ones fit
    notes = cloud_write(c, path, double=True)["notes"]
    d = cloud_read(path)
    got, want = d["attributes"]["v"], c["attributes"]["v"]
    if kind == "?" and ext != ".npz":                # these formats have no yes/no: 1 and 0, and it is said
        assert notes == ["the yes/no values v were written as 1 and 0"]
        want = want.astype(np.uint8)
    assert d["points"].tobytes() == p.tobytes() and got.tolist() == pytest.approx(want.tolist(), rel=0, abs=0, nan_ok=True)
    assert [int(t) for t in got] == [int(t) for t in want] if kind[0] in "iu" else \
        (np.signbit(got) == np.signbit(want)).all() if kind[0] == "f" else True


NAMES = ["label", "Index", "INDEX", "r", "g", "b", "Red", "normal_x", "N_x", "diffuse_red", "scalar_v", "X", "alpha", "index_"]


@pytest.mark.parametrize("ext", [".ply", ".pcd", ".npz"])
@pytest.mark.parametrize("names", [NAMES, ["r", "g", "b"], ["Red", "Green", "Blue"], ["normal_x", "normal_y", "normal_z"],
                                   ["NX", "NY", "NZ"], ["Index"], ["diffuse_red", "diffuse_green", "diffuse_blue"]])
@pytest.mark.parametrize("full", [False, True])
def test_names_keep_their_meaning(names, ext, full, tmp_path):
    """An attribute called r or Index comes back as that, not as a colour or as the row numbers."""
    n = 5
    more = dict(normals=RNG.random((n, 3)), colors=RNG.integers(0, 256, (n, 3), np.uint8)) if full else {}
    c = cloud_make(RNG.random((n, 3)), attributes={a: np.arange(n) + 10 * j for j, a in enumerate(names)}, **more)
    if full:
        c = fs.cloud_take(c, [4, 2, 0])
    path = str(tmp_path / ("a" + ext))
    try:
        cloud_write(c, path, double=True)
    except ValueError as e:                          # refused by name, not lost
        assert ext == ".pcd" and "has another meaning in PCD" in str(e)
        assert {a.lower() for a in names} & {"x", "normal_x"}
        return
    d = cloud_read(path)
    assert {k: v.tolist() for k, v in d["attributes"].items()} == {k: v.tolist() for k, v in c["attributes"].items()}
    assert ("normals" in d) == ("colors" in d) == ("index" in d) == full
    if full:
        assert d["index"].tolist() == [4, 2, 0] and d["normals"].tobytes() == c["normals"].tobytes()
        assert d["colors"].tobytes() == c["colors"].tobytes()


@pytest.mark.parametrize("unit", ["mm", "µm", "ミリ", "10 mm", "Å  x", "m²"])
@pytest.mark.parametrize("ext", [".ply", ".pcd", ".npz"])
def test_text_survives(unit, ext, tmp_path):
    path = str(tmp_path / ("a" + ext))
    c = cloud_make(np.eye(3), unit=unit)
    if ext == ".ply" and not unit.isascii():
        with pytest.raises(ValueError, match="PLY cannot hold the unit"):
            cloud_write(c, path)
        return
    cloud_write(c, path)
    assert cloud_read(path)["unit"] == unit


def test_text_columns_and_names_of_any_script(tmp_path):
    c = cloud_make(np.eye(3), attributes={"名前 1": ["左", "", "a b"], "é": [1, 2, 3]})
    cloud_write(c, str(tmp_path / "a.npz"))
    d = cloud_read(str(tmp_path / "a.npz"))["attributes"]
    assert {k: v.tolist() for k, v in d.items()} == {"名前 1": ["左", "", "a b"], "é": [1, 2, 3]}
    for ext in (".ply", ".pcd"):
        with pytest.raises(ValueError, match="attribute"):
            cloud_write(c, str(tmp_path / ("a" + ext)))


@pytest.mark.parametrize("kind", ["f4", "f8", "i4"])
def test_rounded_normals_are_named(kind, tmp_path):
    n = (np.array([[2, 1, 2], [0, 3, 4]]) / np.array([[3], [5]])).astype(kind) if kind[0] == "f" else np.eye(2, 3, dtype=kind)
    c, path = cloud_make(np.eye(2, 3), normals=n), str(tmp_path / "a.pcd")
    r = cloud_write(c, path)
    assert any("normals were rounded to float32" in t for t in r["notes"]) == (kind == "f8")
    assert (cloud_read(path)["normals"] == n.astype("f4")).all()
    r = cloud_write(c, path, double=True)
    assert r["notes"] == [] and (cloud_read(path)["normals"] == n).all()
    with pytest.raises(ValueError, match="normals do not fit into float32"):
        cloud_write(cloud_make(np.eye(2, 3), normals=np.full((2, 3), 1e300)), path)


@pytest.mark.parametrize("ext", [".ply", ".pcd", ".npz"])
def test_colours(ext, tmp_path):
    path = str(tmp_path / ("a" + ext))
    p = RNG.random((256, 3))
    eight = np.arange(768).reshape(256, 3).astype(np.uint8)
    assert cloud_write(cloud_make(p, colors=eight), path, double=True)["notes"] == []
    assert cloud_read(path)["colors"].tobytes() == (eight / 255.0).tobytes()
    near = eight / 255.0
    near[7, 1] = np.nextafter(near[7, 1], 0) - 1e-10
    r = cloud_write(cloud_make(p, colors=near), path, double=True)
    same = cloud_read(path)["colors"].tobytes() == near.tobytes()
    assert same == (ext == ".npz") and same != any("colours were rounded to 8 bits, by up to 1e-10" in t for t in r["notes"])


def test_the_fourth_byte_of_a_pcd_colour_is_not_dropped(tmp_path):
    head = ("VERSION 0.7\nFIELDS x y z %s\nSIZE 4 4 4 4\nTYPE F F F U\nCOUNT 1 1 1 1\nWIDTH 2\nHEIGHT 1\n"
            "VIEWPOINT 0 0 0 1 0 0 0\nPOINTS 2\nDATA ascii\n")
    path = tmp_path / "a.pcd"
    for name, alpha, attribute in (("rgba", 128, True), ("rgba", 255, False), ("rgb", 7, False), ("rgb", 0, False)):
        path.write_text(head % name + "".join("0 0 %d %d\n" % (k, alpha << 24 | 0x102030) for k in range(2)))
        c = cloud_read(str(path))
        assert c["colors"].tolist() == [[16 / 255, 32 / 255, 48 / 255]] * 2
        assert (c["attributes"].get("alpha", np.zeros(0)).tolist() == [alpha] * 2) == attribute
        assert any("fourth byte" in t for t in c.get("notes", ())) == (alpha == 7)


# ---- 11: merging -------------------------------------------------------------------------------------- #
WHOLE = ["i1", "u1", "i2", "u2", "i4", "u4", "i8", "u8"]


@pytest.mark.parametrize("a", WHOLE)
@pytest.mark.parametrize("b", WHOLE + ["f4", "f8"])
def test_merged_numbers_are_the_numbers(a, b):
    va, vb = _column(a, 6), (np.array([.5, -2, 0, 1, 7, 8], b) if b[0] == "f" else _column(b, 6))
    clouds = [cloud_make(np.zeros((6, 3)), attributes={"v": v}) for v in (va, vb)]
    want = va.tolist() + vb.tolist()
    high, low = max(want), min(want)
    if b[0] == "f" and a in ("i8", "u8"):
        with pytest.raises(ValueError, match="above 2\\^53"):
            cloud_merge(clouds)
        return
    if b[0] != "f" and low < 0 and high > 2 ** 63 - 1:
        with pytest.raises(ValueError, match="no whole-number type holds"):
            cloud_merge(clouds)
        va, vb = va[va < 100], vb[vb < 100]          # the types together are no obstacle, only the numbers are
        clouds = [cloud_make(np.zeros((len(v), 3)), attributes={"v": v}) for v in (va, vb)]
        want = va.tolist() + vb.tolist()
    assert len(want) > 3 and cloud_merge(clouds)["attributes"]["v"].tolist() == want


@pytest.mark.parametrize("big, fits", [(2 ** 53, True), (2 ** 53 + 1, False), (-2 ** 53 - 1, False), (-2 ** 63, False)])
def test_whole_numbers_with_decimals(big, fits):
    a, b = cloud_make([(0, 0, 0)], attributes={"v": np.array([big])}), cloud_make([(0, 0, 0)], attributes={"v": [.5]})
    if fits:
        assert cloud_merge(a, b)["attributes"]["v"].tolist() == [big, .5]
    else:
        with pytest.raises(ValueError, match="above 2\\^53"):
            cloud_merge(a, b)


def test_an_empty_cloud_does_not_change_the_type():
    a = cloud_make([(0, 0, 0)], attributes={"v": np.array([2 ** 53 + 1])})
    for empty in (np.zeros(0), np.zeros(0, "u8"), np.zeros(0, "U3")):
        v = cloud_merge(a, cloud_make(np.zeros((0, 3)), attributes={"v": empty}))["attributes"]["v"]
        assert v.dtype == np.int64 and v.tolist() == [2 ** 53 + 1]


# ---- 33: missing coordinates in every file ------------------------------------------------------------- #
def _with_gaps(path, form):
    a = np.array([[0, 0, 1], [np.nan, 0, 2], [3, 4, 5], [1, np.inf, 0]], float)
    if form == "ours":
        np.savez(path, points=a, normals=np.arange(12.).reshape(4, 3), attribute_names=np.array(["v"]),
                 attribute_0=np.arange(4) + 2 ** 60)
    elif form == "plain":
        np.savez(path, points=a, colors=np.arange(12).reshape(4, 3) * 20)
    elif form == "npy":
        np.save(path, np.c_[a, np.full((4, 3), 255.) * [[1], [np.nan], [0], [1]]])
    else:
        np.savetxt(path, np.c_[a, np.arange(4)])


@pytest.mark.parametrize("form, ext", [("ours", ".npz"), ("plain", ".npz"), ("npy", ".npy"), ("text", ".xyz"), ("text", ".txt")])
def test_missing_coordinates(form, ext, tmp_path):
    path = str(tmp_path / ("a" + ext))
    _with_gaps(path, form)
    c = cloud_read(path)
    assert c["index"].tolist() == [0, 2] and c["points"].tolist() == [[0, 0, 1], [3, 4, 5]]
    assert "2 of the 4 points have no coordinates" in " / ".join(c["notes"])
    if form == "ours":
        assert c["attributes"]["v"].tolist() == [2 ** 60, 2 ** 60 + 2] and c["normals"][1].tolist() == [6, 7, 8]
    elif form == "plain":
        assert c["colors"] == pytest.approx(np.array([[0, 20, 40], [120, 140, 160]]) / 255, rel=2.3e-10)
    elif form == "npy":
        assert c["colors"].tolist() == [[1, 1, 1], [0, 0, 0]]
    else:
        assert c["attributes"]["column_4"].tolist() == [0, 2]
    with pytest.raises(ValueError, match="2 of the 4 points have no coordinates"):
        cloud_read(path, missing="error")


def test_a_stored_index_stays_the_index(tmp_path):
    path = tmp_path / "a.npz"
    np.savez(path, points=np.array([[0, 0, 0], [np.nan] * 3, [1, 1, 1]]), index=np.array([70, 80, 90]),
             attribute_names=np.array([], str))
    c = cloud_read(str(path))
    assert c["index"].tolist() == [70, 90] and "stored in the file" in c["notes"][0]
    np.savez(path, points=np.eye(3), attribute_names=np.array(["v"]), attribute_0=np.zeros(2))
    with pytest.raises(ValueError, match="attribute 'v'"):
        cloud_read(str(path))


# ---- 12: Gaussians ----------------------------------------------------------------------------------- #
FIELDS = {"xyz": ("x", "y", "z"), "rgb": ("f_dc_0", "f_dc_1", "f_dc_2"), "opacity": ("opacity",),
          "scale": ("scale_0", "scale_1", "scale_2"), "rot": ("rot_0", "rot_1", "rot_2", "rot_3")}


def _gaussian_ply(path, n=9, kind="<f4", degree=1):
    r = np.random.default_rng(12)
    names = [*sum((FIELDS[w] for w in ("xyz", "rgb")), ()), *["f_rest_%d" % k for k in range(3 * ((degree + 1) ** 2 - 1))],
             *sum((FIELDS[w] for w in ("opacity", "scale", "rot")), ())]
    rec = np.zeros(n, [(k, kind) for k in names] + [("id", "<i4"), ("flag", "u1")])
    for k in names:
        rec[k] = r.normal(size=n) * 3
    rec["opacity"][:3] = -12.0625, 40, -90            # far beyond what an opacity of 0..1 brings back
    rec["f_dc_0"][:2] = 25, -25
    rec["id"], rec["flag"] = np.arange(n) + 2 ** 31 - n, np.arange(n) % 2
    words = {"<f4": "float", "<f8": "double"}
    head = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n%sproperty int id\nproperty uchar flag\nend_header\n" % (
        n, "".join("property %s %s\n" % (words[kind], k) for k in names))
    with open(path, "wb") as f:
        f.write(head.encode() + rec.tobytes())
    return rec


def _records(path, dtype):
    with open(path, "rb") as f:
        return np.frombuffer(f.read().split(b"end_header\n", 1)[1], dtype)


@pytest.mark.parametrize("kind", ["<f4", "<f8"])
@pytest.mark.parametrize("what", [None, *FIELDS])
@pytest.mark.parametrize("row", [0, 1, 5])
def test_one_changed_gaussian_changes_only_itself(what, row, kind, tmp_path):
    a, b = str(tmp_path / "a.ply"), str(tmp_path / "b.ply")
    before = _gaussian_ply(a, kind=kind)
    gs = fs.gs_read(a)
    new = {"xyz": [7, 8, 9], "rgb": [.25, .5, .75], "opacity": .25, "scale": [.5, .25, 2], "rot": [0, 0, 0, 2]}
    if what:
        gs[what] = gs[what].copy()
        gs[what][row] = new[what]                      # a rotation need not be of length 1
    fs.gs_write(gs, b)
    after = _records(b, before.dtype)
    assert len(before.dtype.names) == 25
    for name in before.dtype.names:
        touched = np.zeros(len(before), bool)
        touched[row] = what is not None and name in FIELDS[what]
        assert after[name][~touched].tobytes() == before[name][~touched].tobytes(), name
    if what:
        got = fs.gs_read(b)[what][row]
        assert got == pytest.approx(np.array(new[what]) / (2 if what == "rot" else 1), rel=1e-6, abs=1e-7)


def test_a_selection_of_gaussians_keeps_every_column(tmp_path):
    a, b = str(tmp_path / "a.ply"), str(tmp_path / "b.ply")
    before = _gaussian_ply(a)
    fs.gs_write(fs.gs_take(fs.gs_read(a), [5, 0, 7]), b)
    assert _records(b, before.dtype).tobytes() == before[[5, 0, 7]].tobytes()


@pytest.mark.parametrize("what", [None, "xyz", "rgb", "opacity", "scale", "rot"])
def test_splat_files(what, tmp_path):
    r = np.random.default_rng(3)
    raw = r.integers(0, 256, (50, 32), np.uint8)
    raw[:, :24] = r.random((50, 6)).astype("<f4").view(np.uint8).reshape(50, 24)
    a, b = tmp_path / "a.splat", tmp_path / "b.splat"
    raw.tofile(a)
    gs = fs.gs_read(str(a))
    if what:
        gs[what][20] = {"opacity": 0, "rot": [0, 1, 0, 0]}.get(what, .5)
    notes = fs.gs_write(gs, str(b))["notes"]
    got = np.fromfile(b, np.uint8).reshape(-1, 32)
    same = np.arange(50) != 20
    assert got[same].tobytes() == raw[same].tobytes() and (got[20] == raw[20]).all() == (what is None)
    assert any("8 bits" in t for t in notes) == (what in ("rgb", "opacity", "rot"))


def test_what_a_splat_file_cannot_hold_is_named(tmp_path):
    gs = _splats([(1 / 3, 1e7 + 1 / 3, 0), (0, 0, 0)])
    notes = " / ".join(fs.gs_write(gs, str(tmp_path / "a.ply"))["notes"])
    assert "centres were rounded to float32" in notes
    notes = " / ".join(fs.gs_write(gs, str(tmp_path / "a.splat"))["notes"])
    assert "rounded to float32" in notes and "8 bits" in notes
    for ext in ("ply", "splat"):
        with pytest.raises(ValueError, match="float32"):
            fs.gs_write(_splats([(1e300, 0, 0)]), str(tmp_path / ("a." + ext)))


# ---- 21: neighbours of points at one place -------------------------------------------------------------- #
@pytest.mark.parametrize("copies", [1, 2, 5, 40])
@pytest.mark.parametrize("k", [1, 3, 8])
def test_a_point_is_not_its_own_neighbour(copies, k):
    import cloudsel
    p = np.vstack([np.repeat([(1., 2, 3)], copies, 0), np.random.default_rng(0).random((30, 3))])
    p = p[np.random.default_rng(k).permutation(len(p))]
    d, at = cloudsel._Values("t", {"points": p, "attributes": {}}, k, None, None, (0, 0, 1))._neighbours()
    assert at.shape == (len(p), k + 1) and (at[:, 0] == np.arange(len(p))).all()
    assert not (at[:, 1:] == np.arange(len(p))[:, None]).any() and all(len(set(row)) == k + 1 for row in at.tolist())
    far = np.sort(np.linalg.norm(p[:, None] - p[None], axis=2), axis=1)[:, 1:k + 1]
    assert d == pytest.approx(far, rel=2.3e-10, abs=1e-15)
    assert np.linalg.norm(p[at[:, 1:]] - p[:, None], axis=2) == pytest.approx(d, rel=2.3e-10, abs=1e-15)


@pytest.mark.parametrize("needle_first", [False, True])
def test_a_needle_at_the_place_of_another_gaussian_is_found(needle_first):
    size = np.array([(.02, .02, .02), (2., .01, .01)])[::-1 if needle_first else 1]
    gs = _splats([(5, 5, 5), (5, 5, 5)], scale=size, index=np.array([4, 9])[::-1 if needle_first else 1])
    assert fs.gs_remove_floaters(gs, large=None, alone=None, k=1)["dropped"].tolist() == [9]


# ---- 34, 35: groups --------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("shape", [(2, 2), (5, 3), (4, 4, 3)])
@pytest.mark.parametrize("position", [0.0, 0.5])
def test_no_pixel_selected_gives_no_group(shape, position):
    v = np.random.default_rng(1).random(shape)
    none = np.zeros(shape[:2], np.int32)
    for out in (fs.group_pixels(v, 2, mask=none.astype(bool), position=position), fs.group_pixels(v * np.nan, 2),
                fs.group_pixels(np.ma.array(v, mask=True), 2)):
        assert out.dtype == np.int32 and out.tolist() == none.tolist()
    m = np.ma.array(v, mask=np.zeros(shape, bool))
    m[0, 0] = np.ma.masked
    out = fs.group_pixels(m, 2)
    assert out[0, 0] == 0 and (out.ravel()[1:] > 0).all()


@pytest.mark.parametrize("kind", ["i4", "u4", "i8", "u8"])
def test_the_ends_of_int32(kind):
    top = 2 ** 31 - 1
    a = np.array([0, 1, top], kind)
    b = fs.group_label_convert(a, "cloud")
    assert b.dtype == np.int32 and b.tolist() == [-1, 0, top - 1]
    assert fs.group_label_convert(b, "image").tolist() == [0, 1, top]
    with pytest.raises(ValueError, match="expects numbers"):
        fs.group_label_convert(np.array([top], kind), "image")
    if kind != "i4":
        with pytest.raises(ValueError, match="expects numbers"):
            fs.group_label_convert(np.array([top + 1], kind), "cloud")
