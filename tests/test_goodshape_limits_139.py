"""Good-shape model at its limits: no variation, sharp corners, missing points, rare variation, far origins, units, JSON."""
from itertools import product

import numpy as np
import pytest

from goodshape import (good_shape_calibrate, good_shape_drift, good_shape_inspect, good_shape_model,
                       good_shape_outline)

BOX = np.array(list(product((-8, 8), (-4, 4), (-2, 2))), dtype=float)


def polygon(corners, step=1.0):
    """Points every *step* along a closed polygon, corners included."""
    v = np.asarray(corners, dtype=float)
    out = []
    for a, b in zip(v, np.roll(v, -1, axis=0)):
        n = int(round(np.linalg.norm(b - a) / step))
        out.append(a + (b - a) * np.arange(n)[:, None] / n)
    return np.concatenate(out)


ELL = polygon([[-8, -4], [12, -4], [12, 0], [0, 0], [0, 8], [-8, 8]])
SQUARE = polygon([[0, 0], [10, 0], [10, 10], [0, 10]])


# ---- good parts without any variation ---------------------------------------------------------------------------------
@pytest.mark.parametrize("prior_df", [0, 5])
@pytest.mark.parametrize("robust", [False, True])
def test_identical_good_parts_let_no_moved_point_pass(prior_df, robust):
    for shape, i, move in ((BOX, 7, (0, 0, 1.5)), (ELL, 3, (0, -0.01))):
        m = good_shape_model(np.repeat(shape[None], 10, axis=0), n_components=0, prior_df=prior_df, suspects="keep")
        bad = shape.copy()
        bad[i] += move
        r = good_shape_inspect(m, bad, false_alarm=0.1, robust=robust)
        assert r["verdict"] == "defect" and r["score"] > 1 and r["why"]
        assert not r["false_alarm"]["promised"] and "the same to the last digits" in " ".join(r["notes"])
        same = good_shape_inspect(m, shape, false_alarm=0.1, robust=robust)
        assert same["ok"] and np.all(np.isfinite(same["q"]))


def test_numbers_too_large_to_square_are_refused():
    rng = np.random.default_rng(0)
    good = BOX + rng.normal(0, 0.01, (12, 8, 3))
    m = good_shape_model(good, n_components=1, suspects="keep")
    bad = BOX.copy()
    bad[0, 0] = 1e160
    with pytest.raises(ValueError, match="1e100"):
        good_shape_inspect(m, bad)
    with pytest.raises(ValueError, match="1e100"):
        good_shape_model(good * 1e160)


# ---- sharp corners ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("shape, corner", [(ELL, (0, 0)), (ELL, (12, -4)), (SQUARE, (10, 10)), (SQUARE, (0, 0))])
def test_a_corner_moved_along_its_diagonal_is_seen(shape, corner):
    rng = np.random.default_rng(1390)
    m = good_shape_model(shape + rng.normal(0, 0.004, (20, *shape.shape)))
    i = int(np.flatnonzero(np.all(shape == corner, axis=1))[0])
    along = shape[(i + 1) % len(shape)] - shape[i - 1]
    for move in (0.75 * along, -0.75 * along, 0.1 * along):
        bad = shape.copy()
        bad[i] += move
        r = good_shape_inspect(m, bad)
        assert r["verdict"] == "defect" and i in r["beyond"], move
    slid = shape.copy()                                        # between corners a point may slide: it is still on the outline
    slid[3] += 0.4 * (shape[4] - shape[3])
    r = good_shape_inspect(m, slid)
    assert r["ok"] and "slid along" in " ".join(r["notes"])


def test_visible_depth_says_where_less_is_seen():
    rng = np.random.default_rng(5)
    good = SQUARE + rng.normal(0, 0.004, (20, 40, 2))
    good[:, 15, 0] += rng.normal(0, 0.08, 20)                  # one place varies 20 times as much
    m = good_shape_model(good, n_components=0, suspects="keep")
    r = good_shape_inspect(m, SQUARE)
    d = r["visible_depth"]
    assert d.shape == (40,) and int(np.argmax(d)) == 15 and d[15] > 5 * np.median(d)
    assert "visible_depth" in " ".join(r["notes"])
    for i, normal in ((5, (0, -1)), (15, (1, 0)), (25, (0, 1))):
        for share, want in ((0.7, False), (1.5, True)):
            bad = SQUARE.copy()
            bad[i] += share * d[i] * np.array(normal)
            assert (i in good_shape_inspect(m, bad)["beyond"]) == want


# ---- points that were not measured --------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed, swap", [(89139, False), (7, True)])
def test_good_parts_half_hidden_are_no_defects_and_nothing_is_promised(seed, swap):
    rng = np.random.default_rng(seed)
    base = np.concatenate([BOX * [0.6, 1, 1], BOX * [0.4, 0.5, 0.5]])
    seen, hidden = np.arange(16) < 8, np.arange(16) >= 8
    seen, hidden = (hidden, seen) if swap else (seen, hidden)

    def good(n):
        a, b = rng.uniform(-1, 1, (2, n))
        return base + (0.003 * a[:, None, None] * seen[:, None] + 0.15 * b[:, None, None] * hidden[:, None]) * base

    n_def = 0
    for _ in range(4):
        m = good_shape_model(good(24), n_components=1, suspects="keep")
        parts = good(20)
        assert len(parts) == 20
        for s in parts:
            s[hidden] = np.nan
            r = good_shape_inspect(m, s, max_unmeasured=0.5, false_alarm=0.05)
            n_def += r["verdict"] == "defect"
            assert not r["false_alarm"]["promised"] and "points missing" in " ".join(r["notes"])
    assert n_def <= 8                                          # 5 % of 80 asked


# ---- saved and loaded ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("shape, k", [(ELL, 2), (BOX, 0)])
def test_a_model_from_json_judges_the_same(tmp_path, shape, k):
    import fullseye
    rng = np.random.default_rng(6)
    good = shape * (1 + rng.normal(0, 0.01, (20, 1, 1))) + rng.normal(0, 0.01, (20, *shape.shape))
    good[4, 0] += 0.5                                          # set aside, so with_suspects is saved too
    m = good_shape_model(good, n_components=k)
    path = str(tmp_path / "m.json")
    fullseye.save_json(m, "table", path)
    back = fullseye.load_json(path)
    back = back[0] if isinstance(back, tuple) else back
    bad = shape.copy()
    bad[2] += 0.3
    for s in (shape, bad, good[4]):
        a, b = good_shape_inspect(m, s), good_shape_inspect(back, s)
        assert a["verdict"] == b["verdict"] and a["score"] == pytest.approx(b["score"], rel=1e-9)
    assert good_shape_calibrate(back, good[5:12])["calibration"] == good_shape_calibrate(m, good[5:12])["calibration"]
    assert good_shape_drift(back, good[5:12])["p"] == pytest.approx(good_shape_drift(m, good[5:12])["p"], rel=1e-9)
    as_array = dict(back, suspects=np.asarray(back["suspects"], dtype=float))    # how a tool may hand the list on
    assert good_shape_inspect(as_array, bad)["verdict"] == good_shape_inspect(m, bad)["verdict"]
    if shape is ELL:
        assert good_shape_outline(shape, back) == pytest.approx(good_shape_outline(shape, m), rel=1e-9)
    with pytest.raises(ValueError, match="damaged"):
        good_shape_inspect(dict(back, limits=[{}]), shape)


# ---- calibration counts defects, three points are enough ------------------------------------------------------------------
@pytest.mark.parametrize("i, push", [(4, 0.5), (11, 0.3)])
def test_calibration_counts_only_defects_as_false_alarms(i, push):
    rng = np.random.default_rng(i)
    good = ELL + rng.normal(0, 0.01, (20, *ELL.shape))
    odd = ELL.copy()
    odd[3, 1] -= push
    good[i] = odd
    m = good_shape_model(good)
    assert m["suspects"] == [i]
    c = good_shape_calibrate(m, odd + rng.normal(0, 0.003, (5, *ELL.shape)))["calibration"]
    assert (c["false_alarms"], c["unsure"], c["over_limit"], c["rate"]) == (0, 5, 5, 0.0)


@pytest.mark.parametrize("d", [2, 3])
def test_three_points_can_be_learnt_and_inspected(d):
    rng = np.random.default_rng(d)
    tri = np.array([[0, 0, 0], [10, 0, 0], [0, 6, 0]], dtype=float)[:, :d]
    m = good_shape_model(tri + rng.normal(0, 0.01, (20, 3, d)), closed=False)
    assert good_shape_inspect(m, tri)["ok"]
    bad = tri.copy()
    bad[1, 0] += 1
    assert good_shape_inspect(m, bad)["verdict"] == "defect"
    bad[1] = np.nan
    with pytest.raises(ValueError, match="measured points"):
        good_shape_inspect(m, bad)


# ---- drift with rare variation ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed, rare_p", [(81439, 0.05), (5, 0.1)])
def test_rare_good_variation_is_no_drift(seed, rare_p):
    rng = np.random.default_rng(seed)
    base, axis = BOX * 2, BOX * 2 * [1, -4, 0]

    def draw(n, more=0.0):
        a = rng.uniform(-0.002, 0.002, n) + (rng.random(n) < rare_p) * 0.032 + more * rng.normal(0, 1, n)
        return (1 + a[:, None, None]) * base + rng.uniform(-0.00015, 0.00015, n)[:, None, None] * axis

    n_changed = 0
    for _ in range(12):
        m = good_shape_model(draw(12), n_components=1, suspects="keep")
        n_changed += any(good_shape_drift(m, draw(5), looks=10)["changed"] for _ in range(10))
    assert n_changed <= 1                                      # 1 % asked for each of the 12 series
    m = good_shape_model(draw(20), n_components=1, suspects="keep")
    r = good_shape_drift(m, draw(20, more=0.05))
    assert r["changed"] and r["false_alarm"]["promised"]


def test_drift_says_when_it_cannot_show_or_promise():
    rng = np.random.default_rng(3)
    m = good_shape_model(BOX + rng.normal(0, 0.01, (10, 8, 3)), n_components=0, suspects="keep")
    b = BOX + rng.normal(0, 1, (5, 8, 3))
    assert "take larger batches" in " ".join(good_shape_drift(m, b, looks=100)["notes"])
    b[0, 0] = np.nan
    r = good_shape_drift(m, b)
    assert not r["false_alarm"]["promised"] and r["false_alarm"]["why"] == "points are missing"


# ---- origin and unit ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("far", [2.0 ** 30, -2.0 ** 32])
def test_a_far_origin_changes_nothing(far):
    rng = np.random.default_rng(1)
    step = 2.0 ** -12                                          # exact at both places
    good = np.round((ELL + rng.normal(0, 0.02, (15, *ELL.shape))) / step) * step
    bad = good[0].copy()
    bad[3, 1] += 1
    near, away = good_shape_model(good), good_shape_model(good + far)
    a, b = good_shape_inspect(near, bad), good_shape_inspect(away, bad + far)
    assert a["verdict"] == b["verdict"] == "defect" and list(a["beyond"]) == list(b["beyond"])
    assert b["rest_across"][3] == pytest.approx(a["rest_across"][3], rel=1e-3) and b["rest_across"][3] < -0.8
    p, q = good_shape_outline(good[1], n_points=48), good_shape_outline(good[1] + far, n_points=48)
    assert q - far == pytest.approx(p, abs=2e-6)
    assert good_shape_outline(good[2] + far, away) - far == pytest.approx(good_shape_outline(good[2], near), abs=1e-5)


@pytest.mark.parametrize("shape, closed", [(BOX * 2, False), (ELL, True)])
def test_the_unit_changes_neither_kind_nor_ratio(shape, closed):
    d = shape.shape[1]
    centred = shape - shape.mean(0)
    other = centred * np.array([1, -4, 0][:d])
    good = np.array([(1 + a / 1024) * centred + b / 8192 * other for a, b in product(range(-2, 3), repeat=2)])
    got = []
    for unit in (1.0, 0.001, 1000.0):
        m = good_shape_model(good * unit, n_components=1, suspects="keep", closed=closed)
        got.append(good_shape_inspect(m, (1 + 1 / 32) * centred * unit))
        assert good_shape_inspect(m, centred * unit)["ok"]
    assert {r["kind"] for r in got} == {"size"}
    assert [r["size_ratio"] for r in got] == pytest.approx([1.03125] * 3, abs=2e-4)
    assert got[1]["score"] == pytest.approx(got[0]["score"], rel=1e-6)


# ---- closed or not --------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("start", [0, 8, 35, 50])
def test_closed_does_not_depend_on_the_first_point(start):
    p = np.array([(32, y) for y in range(4)] + [(x, 3) for x in range(31, -1, -1)] + [(0, y) for y in range(2, -1, -1)], float)
    q = np.roll(p, -(start % len(p)), axis=0)
    got = good_shape_outline(np.vstack([q, q[:1]]), n_points=70)
    assert np.minimum.reduce([abs(got[:, 0]), abs(got[:, 0] - 32), abs(got[:, 1]), abs(got[:, 1] - 3)]).max() < 1e-12
    with pytest.raises(ValueError, match="repeat the first point"):
        good_shape_outline(q, n_points=70)


@pytest.mark.parametrize("op", ["threshold_sub_pix", "gen_contour_region_xld"])
def test_a_part_cut_by_the_edge_of_the_picture_is_refused(op):
    import fullseye
    y, x = np.mgrid[:120, :120]
    for cy, cx, whole in ((60, 60, True), (60, 37.4, False), (85, 60, False)):
        img = 1 / (1 + np.exp(2 * (np.hypot(x - cx, y - cy) - 37.5)))
        cs = fullseye.apply(img, op, 0.5, device="cpu")
        if whole:
            assert good_shape_outline(cs).shape == (120, 2)
        else:
            with pytest.raises(ValueError, match="edge of the picture"):
                good_shape_outline(cs)


# ---- many points --------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("n, k", [(20, 3), (31, 0)])
def test_the_quick_way_for_many_points_gives_the_same_components(n, k):
    import goodshape
    rng = np.random.default_rng(n)
    flat = rng.normal(0, 0.1, (n, 1200)) + rng.normal(0, 1, (n, 4)) @ rng.normal(0, 1, (4, 1200))
    got = list(goodshape._pca_without(flat, k, {}))
    assert len(got) == n
    for i in range(n):
        mean, comps, var = got[i]
        rows = np.delete(flat, i, axis=0)
        _, s, vt = np.linalg.svd(rows - rows.mean(0), full_matrices=False)
        assert mean == pytest.approx(rows.mean(0), abs=1e-12)
        assert var[:k] == pytest.approx(s[:k] ** 2 / (n - 2), rel=1e-9)
        assert np.abs(np.sum(comps * vt[:k], axis=1)) == pytest.approx(np.ones(k), rel=1e-9)


# ---- the whole part changed evenly, alone or with something else ------------------------------------------------------------------------
@pytest.mark.parametrize("shape, e", [(ELL, 0.02), (polygon([[0, 0], [30, 0], [30, 12], [0, 12]]), -0.015)])
def test_an_even_shear_is_global_not_local(shape, e):
    rng = np.random.default_rng(12)
    m = good_shape_model(shape + rng.normal(0, 0.01, (20, *shape.shape)))
    truth = np.array([[1, 0], [e, 1]])
    for _ in range(5):
        r = good_shape_inspect(m, (shape + rng.normal(0, 0.01, shape.shape)) @ truth)
        assert (r["verdict"], r["kind"], r["kinds"], r["size_ratio"]) == ("defect", "global", ["global"], None)
        # the same up to a turn
        assert r["affine"].T @ r["affine"] == pytest.approx(truth.T @ truth, abs=0.003) or \
            r["affine"] @ r["affine"].T == pytest.approx(truth @ truth.T, abs=0.003)


@pytest.mark.parametrize("change, other", [(np.array([[1, 0], [0.02, 1]]), "global"), (1.03 * np.eye(2), "size")])
def test_a_dent_in_a_changed_part_names_both(change, other):
    rng = np.random.default_rng(13)
    m = good_shape_model(ELL + rng.normal(0, 0.01, (20, *ELL.shape)))
    for i, move in ((5, (0, 0.3)), (47, (0, -0.3))):
        s = ELL + rng.normal(0, 0.01, ELL.shape)
        alone = s.copy()
        alone[i] += move
        r = good_shape_inspect(m, alone)
        assert r["kinds"] == ["local"] and i in r["beyond"]
        r = good_shape_inspect(m, alone @ change)
        assert r["kind"] == "local" and r["kinds"] == ["local", other]
        assert i in r["beyond"] and len(r["beyond"]) <= 3
        assert (r["affine"] is not None) == (other == "global") and (r["size_ratio"] is not None) == (other == "size")


@pytest.mark.parametrize("size", [1.01, 0.985])
def test_a_larger_part_from_a_picture_stays_a_matter_of_size(size):
    """Its points lie elsewhere along the outline; at the corners that is no defect of the place."""
    rng = np.random.default_rng(14)
    fine = polygon([[0, 0], [60, 0], [60, 20], [20, 20], [20, 50], [0, 50]], 0.5)

    def seen(s=1.0):
        c = fine * s + rng.normal(0, 0.01, fine.shape)
        return np.vstack([c, c[:1]])

    first = good_shape_outline(seen(), n_points=110)
    m = good_shape_model([good_shape_outline(seen(), first) for _ in range(20)])
    got = [good_shape_inspect(m, good_shape_outline(seen(size), m)) for _ in range(4)]
    assert [r["kinds"] for r in got] == [["size"]] * 4
    assert [r["size_ratio"] for r in got] == pytest.approx([size] * 4, abs=5e-4)


@pytest.mark.parametrize("radius", [2.0, 3.5])
def test_no_bump_on_a_rounded_corner_hides_behind_its_neighbours(radius):
    import goodshape
    rng = np.random.default_rng(15)
    a = np.linspace(0, np.pi / 2, 5)
    arc = radius * np.column_stack([np.cos(a), np.sin(a)])
    turns = [np.array([[np.cos(q), np.sin(q)], [-np.sin(q), np.cos(q)]]) for q in (0, np.pi / 2, np.pi, 3 * np.pi / 2)]
    shape = np.concatenate([np.array(c) + arc @ t for c, t in zip(((10, 5), (-10, 5), (-10, -5), (10, -5)), turns)])
    m = good_shape_model(shape + rng.normal(0, 0.01, (20, *shape.shape)), n_components=0, suspects="keep")
    nrm = goodshape._normals_outline(shape)
    corner = np.flatnonzero(goodshape._geometry(shape)["turn"] >= goodshape._TURN)
    assert len(corner) >= 8
    passed = []
    for i in corner[:5]:
        for h in np.concatenate([np.arange(0.15, 1.5, 0.15), -np.arange(0.15, 1.5, 0.15)]):
            bad = shape.copy()
            bad[i] += h * nrm[i]
            if good_shape_inspect(m, bad)["ok"]:
                passed.append((int(i), float(h)))
    assert passed == []


# ---- second round: distances, wording, counting ---------------------------------------------------------------------------------------
BRACKET = [(-7, -5), (15, -5), (15, 1), (2, 1), (2, 10), (-7, 10)]


def bracket_model(noise=0.006, n=21, **kw):
    base = polygon(BRACKET)
    rng = np.random.default_rng(237)
    return base, good_shape_model(base + rng.normal(0, noise, (n, *base.shape)), n_components=0, suspects="keep", **kw)


@pytest.mark.parametrize("corner, move", [((15, -5), (0, -0.63)), ((15, -5), (0.4, 0)), ((-7, 10), (0, 0.5)), ((15, 1), (0.3, 0))])
def test_a_corner_beyond_the_end_of_its_edge_is_seen(corner, move):
    base, m = bracket_model()
    i = int(np.flatnonzero(np.all(base == corner, axis=1))[0])
    bad = base.copy()
    bad[i] += move
    r = good_shape_inspect(m, bad)
    assert r["verdict"] == "defect" and list(r["beyond"]) == [i]
    along = base.copy()
    along[i] -= move                                            # back along the edge: still on it
    assert good_shape_inspect(m, along)["ok"]


@pytest.mark.parametrize("shape, closed, kw", [(BOX, None, {}), (SQUARE, False, {}), (ELL, True, {"push": 0.022}), (SQUARE, True, {})])
def test_visible_depth_is_the_rest_at_which_a_point_is_marked(shape, closed, kw):
    rng = np.random.default_rng(128)
    d = shape.shape[1]
    mode = (shape - shape.mean(0)) * np.eye(d)[1]
    amps = np.linspace(-0.014, 0.014, 14)[:, None, None]
    m = good_shape_model(shape + amps * mode + rng.normal(0, 0.002, (14, *shape.shape)), n_components=1, closed=closed, suspects="keep")
    base = m["mean"] + kw.get("push", 0.0) * mode
    i = 5
    normal = m["normals"][i] if m["normals"] is not None else np.eye(d)[0]
    lo, hi = 0.0, 0.1
    for _ in range(40):
        at = 0.5 * (lo + hi)
        bad = base.copy()
        bad[i] -= at * normal
        r = good_shape_inspect(m, bad)
        lo, hi = (lo, at) if r["q"][i] > r["thresholds"]["defect"] else (at, hi)
    assert abs(r["rest_across"][i]) == pytest.approx(r["visible_depth"][i], rel=1e-3)


@pytest.mark.parametrize("corner, inward", [((15, -5), (-1, 1)), ((2, 1), (-1, -1))])
def test_a_corner_chip_in_a_changed_part_is_not_lost(corner, inward):
    base, m = bracket_model()
    i = int(np.flatnonzero(np.all(base == corner, axis=1))[0])
    for depth in (0.12, 0.35):
        bad = base.copy()
        bad[i] += depth / np.sqrt(2) * np.array(inward)
        for change, other in ((1.069 * np.eye(2), "size"), (np.array([[1.057, 0.029], [0.029, 0.981]]), "global")):
            assert good_shape_inspect(m, base @ change)["kinds"] == [other]
            r = good_shape_inspect(m, bad @ change)
            assert r["kinds"] == ["local", other] and i in r["beyond"]


@pytest.mark.parametrize("vertices, phase", [(BRACKET, 0.081), ([(0, 0), (31, 0), (31, 9), (0, 14)], 0.33)])
def test_the_start_of_a_contour_makes_no_chip(vertices, phase):
    base = polygon(vertices)
    head = base[:1] + phase * (base[1:2] - base[:1])
    whole, moved = np.vstack([base, base[:1]]), np.vstack([head, base[1:], base[:1], head])
    first = good_shape_outline(whole, n_points=len(base))
    rng = np.random.default_rng(784)
    m = good_shape_model(first + rng.normal(0, 0.0017, (21, *first.shape)), n_components=0, suspects="keep")
    for c in (whole, moved):
        got = good_shape_outline(c, first)
        a, e = np.array(vertices, float), np.roll(np.array(vertices, float), -1, axis=0) - np.array(vertices, float)
        t = np.clip(np.einsum("pvi,vi->pv", got[:, None] - a, e) / np.sum(e * e, axis=1), 0, 1)
        off = np.linalg.norm(got[:, None] - a - t[..., None] * e, axis=2).min(axis=1)
        assert off.max() < 1e-9 and good_shape_inspect(m, got)["ok"]


@pytest.mark.parametrize("i, share", [(17, 0.69), (40, 0.4)])
def test_a_point_that_slid_along_a_bend_is_no_defect(i, share):
    t = np.arange(64) * 2 * np.pi / 64
    circle = 13 * np.column_stack([np.cos(t), np.sin(t)])
    m = good_shape_model(circle + np.random.default_rng(4019).normal(0, 0.0006, (23, 64, 2)), n_components=0, suspects="keep")
    chord, arc, dent = circle.copy(), circle.copy(), circle.copy()
    chord[i] += share * (circle[i + 1] - circle[i])
    a = (i + share) * 2 * np.pi / 64
    arc[i] = 13 * np.array([np.cos(a), np.sin(a)])
    assert good_shape_inspect(m, chord)["ok"] and good_shape_inspect(m, arc)["ok"]
    dent[i] = arc[i] * (1 + 0.02 / 13)
    assert good_shape_inspect(m, dent)["verdict"] == "defect"


@pytest.mark.parametrize("move", [0.03, -0.025])
def test_drift_tells_a_moved_mean_from_more_variation(move):
    base = BOX * 2
    amps = np.linspace(-0.01, 0.01, 14)
    m = good_shape_model((1 + amps[:, None, None]) * base, n_components=1, suspects="keep")
    batch = (1 + move + amps[2:12:2][:, None, None]) * base
    r = good_shape_drift(m, batch)
    assert r["changed"] and r["component_ratio"][0] < 1.2 and r["component_moment"][0] > 5
    assert abs(r["component_shift"][0]) == pytest.approx(abs(move + amps[2:12:2].mean()) / amps.std(ddof=1), rel=0.15)
    assert "the mean has moved" in " ".join(r["notes"])


@pytest.mark.parametrize("change", [[[1.04, 0.0], [0.0, 0.96]], [[1.0, 0.034], [0.034, 1.0]]])
def test_a_flat_set_of_points_in_space_can_be_diagnosed(change):
    flat = np.array(list(product((-9, -3, 4, 9), (-6, 1, 6), (0,))), dtype=float)
    rng = np.random.default_rng(8)
    m = good_shape_model(flat + rng.normal(0, 0.004, (20, 12, 3)) * [1, 1, 0], n_components=0, suspects="keep")
    bad = flat.copy()
    bad[:, :2] = bad[:, :2] @ np.array(change)
    r = good_shape_inspect(m, bad)
    assert r["verdict"] == "defect" and r["kind"] == "global" and np.all(np.isfinite(r["affine"]))


@pytest.mark.parametrize("n, missing", [(10, 3), (30, 21)])
def test_exactly_the_allowed_share_may_be_missing(n, missing):
    rng = np.random.default_rng(n)
    base = rng.uniform(-9, 9, (n, 3))
    m = good_shape_model(base + rng.normal(0, 0.01, (20, n, 3)), n_components=0, suspects="keep")
    s = base.copy()
    s[:missing] = np.nan
    assert good_shape_inspect(m, s, max_unmeasured=missing / n)["ok"]
    assert good_shape_inspect(m, s, max_unmeasured=(missing - 0.5) / n)["verdict"] == "unsure"


@pytest.mark.parametrize("n, seed", [(24, 0), (30, 1)])
def test_good_parts_that_vary_only_in_a_component_are_not_the_same(n, seed):
    a = np.random.default_rng(seed).uniform(-1, 1, n) / 512
    m = good_shape_model((1 + a[:, None, None]) * BOX, n_components=1, suspects="keep")
    assert not m["same"] and good_shape_inspect(m, BOX, false_alarm=0.05)["false_alarm"]["promised"]
    b = np.repeat(BOX[None], 6, axis=0)
    b[0, 0] = np.nan
    notes = " ".join(good_shape_drift(m, b)["notes"])
    assert "not promised" in notes and "is the chance" not in notes


@pytest.mark.parametrize("k, n, p", [(0, 1100, 0.01), (20, 1100, 0.01), (3, 40, 0.05), (2000, 2000, 0.99)])
def test_binomial_tail_for_many_parts(k, n, p):
    import math

    import goodshape
    want = math.fsum(math.exp(math.lgamma(n + 1) - math.lgamma(j + 1) - math.lgamma(n - j + 1) + j * math.log(p) + (n - j) * math.log1p(-p))
                     for j in range(k, n + 1))
    assert goodshape._binom_sf(k, n, p) == pytest.approx(want, rel=1e-8)


@pytest.mark.parametrize("m_points", [10, 14])
def test_a_model_of_few_points_is_a_reference_too(m_points):
    t = np.arange(m_points) * 2 * np.pi / m_points
    shape = np.column_stack([9 * np.cos(t), 5 * np.sin(t)])
    m = good_shape_model(shape + np.random.default_rng(3).normal(0, 0.01, (15, m_points, 2)), n_components=0)
    assert good_shape_outline(np.vstack([shape, shape[:1]]), m).shape == (m_points, 2)


@pytest.mark.parametrize("shape", [BOX, SQUARE])
def test_no_components_allowed_means_none(shape):
    good = shape + np.random.default_rng(4).normal(0, 0.01, (15, *shape.shape))
    m = good_shape_model(good, max_components=0, closed=False)
    assert m["n_components"] == 0 and good_shape_inspect(m, shape)["ok"]


@pytest.mark.parametrize("n", [20, 33])
def test_the_promise_ends_at_one_in_n_plus_one(n):
    m = good_shape_model(BOX + np.random.default_rng(n).normal(0, 0.01, (n, 8, 3)), n_components=0, suspects="keep")
    edge = 1 / (n + 1)
    got = [good_shape_inspect(m, BOX, false_alarm=f)["false_alarm"]["promised"] for f in (edge * (1 + 1e-9), edge, edge * (1 - 1e-9))]
    assert got == [True, True, False]


@pytest.mark.parametrize("size", [0.98, 1.01])
def test_a_rounded_part_from_a_picture_stays_a_matter_of_size(size):
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "examples" / "good_shape_from_pictures.py"
    spec = importlib.util.spec_from_file_location("good_shape_pictures_139", path)
    ex = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ex)
    rng = np.random.default_rng(2)
    cs = [ex.contour(ex.picture(rng)) for _ in range(20)]
    first = good_shape_outline(cs[0])
    m = good_shape_model([good_shape_outline(c, first) for c in cs])
    got = [good_shape_inspect(m, good_shape_outline(ex.contour(ex.picture(rng, size=size)), m)) for _ in range(8)]
    assert sum(r["kinds"] == ["size"] for r in got) >= 7
