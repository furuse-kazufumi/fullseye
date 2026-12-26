"""grouping: known groups come back, the order of the rows does not matter, and the answers agree with scikit-learn."""
import numpy as np
import pytest

import fullseye as fs
import grouping as G


def _same(a, b):
    """The same groups, whatever their numbers."""
    a, b = np.asarray(a), np.asarray(b)
    pairs = {tuple(p) for p in np.c_[a, b].tolist()}
    return len(pairs) == len(set(a.tolist())) == len(set(b.tolist()))


def _agree(truth, label):
    """Share of the rows in the largest common part of each true group and one found group."""
    return sum(np.bincount(label[truth == t]).max() for t in np.unique(truth)) / len(truth)


def scene(name, seed=0, n=600):
    r = np.random.default_rng(seed)
    g = r.normal(size=(3 * n, 2))
    if name == "round":
        return g + np.repeat([[0, 0], [10, 0], [4, 9]], n, 0), np.repeat([1, 2, 3], n)
    if name == "sizes":
        size = [n, n // 6, n // 20]
        return g[:sum(size)] * 0.7 + np.repeat([[0, 0], [9, 0], [0, 9]], size, 0), np.repeat([1, 2, 3], size)
    if name == "long":
        turn = np.array([[0.8, 0.6], [-0.6, 0.8]])
        return (g * [8, 0.5] + np.repeat([[0, 0], [0, 5], [0, 10]], n, 0)) @ turn, np.repeat([1, 2, 3], n)
    t = r.uniform(0, np.pi, 2 * n)
    if name == "crescents":
        a = np.c_[np.cos(t), np.sin(t)]
        a[n:] = [1, 0.5] - a[n:]
        return a + 0.05 * g[:2 * n], np.repeat([1, 2], n)
    if name == "rings":
        return np.c_[np.cos(2 * t), np.sin(2 * t)] * np.repeat([1, 0.4], n)[:, None] + 0.03 * g[:2 * n], np.repeat([1, 2], n)
    if name == "even":
        return r.uniform(0, 1, (2 * n, 2)), np.ones(2 * n, int)
    assert name == "one"
    return g[:n], np.ones(n, int)


# --------------------------------------------------------------------------- #
# Known groups                                                                 #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", ["round", "sizes"])
def test_kmeans_and_mixture_find_round_groups(name):
    x, truth = scene(name)
    k = truth.max()
    for r in (G.group_kmeans(x, k), G.group_mixture(x, k)):
        assert r["count"] == k and _agree(truth, r["label"]) > 0.995
        assert (np.diff(r["groups"]["size"]) <= 0).all()                       # the largest first
        assert np.array_equal(np.bincount(r["label"])[1:], r["groups"]["size"])


def test_mixture_finds_long_groups_and_kmeans_does_not():
    x, truth = scene("long")
    assert _agree(truth, G.group_mixture(x, 3)["label"]) > 0.99
    assert _agree(truth, G.group_kmeans(x, 3)["label"]) < 0.8                  # said in the help


@pytest.mark.parametrize("name", ["round", "sizes", "crescents", "rings"])
@pytest.mark.parametrize("stray", [0, 60])
def test_density_finds_shapes_without_being_told_how_many(name, stray):
    x, truth = scene(name)
    r = np.random.default_rng(5)
    noise = r.uniform(x.min(0) - 1, x.max(0) + 1, (stray, 2))
    g = G.group_density(np.r_[x, noise])
    label = g["label"][:len(x)]
    big = g["groups"]["size"] > 25
    assert big.sum() == truth.max() and not any("not clear" in t for t in g["notes"])
    for t in np.unique(truth):
        assert (label[truth == t] == np.bincount(label[truth == t], minlength=2)[1:].argmax() + 1).mean() > 0.9
    if stray:
        near = np.sqrt(((noise[:, None] - x[None]) ** 2).sum(2)).min(1)
        assert (g["label"][len(x):][near > 2 * g["radius"]] == 0).mean() > 0.8
    assert "rows within" in " ".join(g["reasons"]) or not len(g["outside"])


@pytest.mark.parametrize("name,k", [("round", 3), ("sizes", 3), ("even", 0), ("one", 0), ("rings", 0), ("long", 0)])
def test_count_gives_the_number_or_says_unclear(name, k):
    x, _ = scene(name)
    r = G.group_count(x)
    assert r["k"] == k and r["clear"] == (k > 0)
    assert r["reason"].startswith("unclear") == (k == 0)
    assert len(r["tried"]["k"]) == len(r["tried"]["silhouette"]) == 9


def test_count_does_not_stop_at_its_own_limit():
    x, _ = scene("round")
    r = G.group_count(x, largest=3)
    assert r["best"] == 3 and r["k"] == 0 and "largest" in r["reason"]


def test_density_says_when_there_is_nothing_to_separate():
    assert any("not clear" in t for t in G.group_density(scene("even")[0])["notes"])


# --------------------------------------------------------------------------- #
# The same answer                                                              #
# --------------------------------------------------------------------------- #
def _table(n=400):
    r = np.random.default_rng(3)
    big = np.arange(n) % 3 == 0
    return {"area": np.where(big, 900.0, 300.0) + r.normal(size=n) * 20, "circularity": np.where(big, 0.5, 0.9) + r.normal(size=n) * 0.02,
            "turn_deg": (np.where(big, 88.0, 10.0) + r.normal(size=n) * 4 + 90) % 180 - 90}, big


@pytest.mark.parametrize("make", [lambda t, **k: G.group_kmeans(t, 3, **k), lambda t, **k: G.group_mixture(t, 3, **k),
                                  lambda t, **k: G.group_density(t, 0.08, **k), lambda t, **k: G.group_density(t, **k)])
def test_the_order_of_the_rows_does_not_matter(make):
    x, _ = scene("sizes")
    x = np.r_[np.round(x / x.std(0), 1), x[:5] / x.std(0)]                                # with equal rows and equal distances
    p = np.random.default_rng(1).permutation(len(x))
    a, b = make(x), make(x[p])
    assert np.array_equal(a["label"][p], b["label"])
    assert np.array_equal(a["groups"]["mean_column_0"], b["groups"]["mean_column_0"])
    assert np.array_equal(make(x)["label"], a["label"])


def test_equal_sizes_are_numbered_by_their_centre():
    r = G.group_kmeans([[5.0], [5.1], [1.0], [1.1], [9.0], [9.1]], 3)
    assert r["label"].tolist() == [2, 2, 1, 1, 3, 3]


# --------------------------------------------------------------------------- #
# Columns                                                                      #
# --------------------------------------------------------------------------- #
def test_units_are_brought_together_in_sight():
    t, big = _table()
    r = G.group_kmeans(t, 2, periods={"turn_deg": 180})
    assert _same(big, r["label"]) and r["count"] == 2
    assert r["scales"]["area"] > 500 and r["scales"]["circularity"] < 0.6 and r["scales"]["turn_deg"] == 90
    assert "scales" in " ".join(r["notes"])
    raw = G.group_kmeans(t, 2, periods={"turn_deg": 180}, scale="none", weights={"area": 2})
    assert set(raw["scales"].values()) == {1.0} and raw["weights"]["area"] == 2.0
    again = G.group_kmeans(t, 2, periods={"turn_deg": 180}, scale=r["scales"])
    assert np.array_equal(again["label"], r["label"])
    xyz = {"x": np.array([0, 1, 50, 51.0]), "y": np.array([0, 0.1, 0, 0.1]), "z": np.zeros(4)}
    assert set(G.group_kmeans(xyz, 2)["scales"].values()) == {1.0}             # one unit: as they are
    more = G.group_kmeans({**xyz, "red": np.array([0, 0, 1, 1.0])}, 2)["scales"]
    assert more["x"] == more["y"] == more["z"] > 1                             # one common width


def test_angles_go_round():
    a = np.r_[np.linspace(80, 100, 21), np.linspace(-10, 10, 21)]
    a = (a + 90) % 180 - 90                                                    # -90 and 90 are the same axis
    r = G.group_kmeans({"turn_deg": a}, 2, periods={"turn_deg": 180})
    assert _same(np.repeat([0, 1], 21), r["label"])
    m = r["groups"]["mean_turn_deg"]
    assert min(abs(abs(m) - 90)) < 1e-9 and min(abs(m)) < 1e-9
    assert _same(np.repeat([0, 1], 21), G.group_density({"turn_deg": a}, 2.0, min_rows=2, periods={"turn_deg": 180})["label"])
    with pytest.raises(ValueError, match="comes round"):
        G.group_kmeans({"turn_deg": a}, 2)                                     # never guessed
    assert G.group_kmeans({"angle_deg": a}, 2)["periods"]["angle_deg"] == 180  # known from line_features


def test_a_missing_value_gives_no_group_and_a_reason():
    t = {"a": [1.0, 1.1, None, 5.0, 5.1, np.inf], "b": [1.0, 1.0, 2.0, np.nan, 5.0, 5.0]}
    for r in (G.group_kmeans(t, 2), G.group_density(t, 1.0, min_rows=1), G.group_mixture(t, 1)):
        assert r["missing"].tolist() == [2, 3, 5] and r["label"][[2, 3, 5]].tolist() == [0, 0, 0]
        assert [r["reasons"][r["outside"].tolist().index(i)] for i in (2, 3, 5)] == ["no value in a", "no value in b", "no value in a"]


def test_refusals():
    x = np.zeros((5, 2))
    for call in (lambda: G.group_kmeans(x, 2), lambda: G.group_kmeans(np.zeros((0, 2)), 1), lambda: G.group_kmeans(x, 0),
                 lambda: G.group_kmeans({"a": [1, 2], "b": [1]}, 1), lambda: G.group_kmeans({"a": ["x", "y"]}, 1, names="a"),
                 lambda: G.group_density(x), lambda: G.group_density(x, -1.0), lambda: G.group_kmeans({"a": [1, 2]}, 1, names=["aa"]),
                 lambda: G.group_kmeans({"a": [1, 2]}, 1, scale={"a": 0}), lambda: G.group_label_convert([-1], "cloud"),
                 lambda: G.group_labelimage(np.array([[1, 2]]), [1]), lambda: G.group_assign({}, x)):
        with pytest.raises(ValueError, match="group_"):
            call()


# --------------------------------------------------------------------------- #
# On to other functions                                                        #
# --------------------------------------------------------------------------- #
def test_new_rows_by_the_old_standard():
    x, _ = scene("round")
    for r in (G.group_kmeans(x, 3), G.group_mixture(x, 3), G.group_density(x, 0.8)):
        again = G.group_assign(r, x)
        crowded = r["label"] > 0
        assert np.array_equal(again["label"][crowded], r["label"][crowded])
        assert np.nanmax(again["distance"]) <= 1 + 1e-12
        far = G.group_assign(r, [[500.0, 500.0], [np.nan, 0.0]], **({} if r["method"] == "density" else {"limit": 1.5}))
        assert far["label"].tolist() == [0, 0] and all(far["reasons"]) and far["missing"].tolist() == [1]
        assert G.group_assign(r, np.zeros((0, 2)))["label"].shape == (0,)


def test_regions_to_groups_to_a_label_image():
    m = np.zeros((60, 90), bool)
    m[5:15, 5:15] = m[30:41, 5:16] = m[5:8, 30:70] = m[30:33, 30:71] = True
    lab = fs.ledger.blob_label(m)
    f = fs.ledger.blob_features(lab)
    r = G.group_kmeans(f, 2, names=["area", "circularity"])
    img = G.group_labelimage(lab, r, ids=f["label"])
    assert img[10, 10] == img[35, 10] != img[6, 50] == img[31, 50] > 0 and ((img > 0) == m).all()
    kept = fs.select_rows({**f, "group": r["label"]}, "group == %d and circularity > 0.5" % img[10, 10]).kept
    assert len(kept) == 2
    assert np.array_equal(fs.select_rows(r, "label == 1 and sureness > 0.1").kept, np.flatnonzero(r["label"] == 1))


def test_clouds():
    r = np.random.default_rng(0)
    p = r.normal(size=(300, 3)) + np.repeat([[0, 0, 0], [20, 0, 0], [0, 20, 0]], 100, 0)
    cloud = {"points": p, "colors": np.repeat([[1, 0, 0], [0, 1, 0], [1, 0, 0]], 100, 0).astype(float),
             "attributes": {"intensity": np.arange(300.0)}}
    assert _same(np.repeat([0, 1, 2], 100), G.group_kmeans(cloud, 3)["label"])
    assert _same(np.repeat([0, 1, 0], 100), G.group_kmeans(cloud, 2, names=["red", "green"])["label"])
    ours = G.group_density(p, 6.0)["label"]
    theirs = fs.ledger.euclidean_cluster(p, 6.0)
    assert _same(G.group_label_convert(theirs, "image"), ours)
    assert np.array_equal(G.group_label_convert(G.group_label_convert(theirs, "image"), "cloud"), theirs)


def test_pixels():
    img = np.zeros((30, 40, 3)) + [0.2, 0.2, 0.8]
    img[5:15, 5:15] = img[5:15, 25:35] = (0.9, 0.1, 0.1)
    img = np.clip(img + np.random.default_rng(0).normal(size=img.shape) * 0.02, 0, 1)
    for a in (img, np.round(img * 255).astype(np.uint8), img[..., 0]):
        lab = G.group_pixels(a, 2)
        assert lab.dtype == np.int32 and (lab == 2).sum() == 200 and lab[6, 6] == lab[6, 30] == 2
    mask = img[..., 0] > 0.5
    near = G.group_pixels(img, 2, position=10.0, mask=mask)                    # one colour, told apart by place
    assert _same(near[mask], np.nonzero(mask)[1] > 20)
    assert np.array_equal(G.group_pixels(img, 1, mask=mask) > 0, mask)


def test_the_example_finds_the_kinds(capsys, tmp_path):
    import importlib.util
    import pathlib
    path = pathlib.Path(__file__).resolve().parents[1] / "examples" / "group_parts.py"
    spec = importlib.util.spec_from_file_location("group_parts", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.main(["--out", str(tmp_path / "parts.png")])
    assert "PASS" in capsys.readouterr().out and fs.read_image(str(tmp_path / "parts.png")).shape[:2] == (480, 1448)


# --------------------------------------------------------------------------- #
# Against scikit-learn, where it is there                                      #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", ["round", "long", "even"])
def test_kmeans_equals_scikit_learn_from_the_same_start(name):
    cluster = pytest.importorskip("sklearn.cluster")
    x, _ = scene(name)
    start = x[np.random.default_rng(2).choice(len(x), 5, replace=False)]
    lab, c, within, settled = G._lloyd(x, start)
    k = cluster.KMeans(5, init=start, n_init=1, tol=0, algorithm="lloyd", max_iter=300).fit(x)
    assert settled and np.array_equal(lab, k.labels_)
    assert c == pytest.approx(k.cluster_centers_, rel=1e-9, abs=1e-9) and within == pytest.approx(k.inertia_, rel=1e-9)
    ours = G.group_kmeans(x, 5)["within"]
    assert ours <= cluster.KMeans(5, n_init=10, random_state=0).fit(x).inertia_ * 1.03


def test_mixture_is_as_likely_as_that_of_scikit_learn():
    mixture = pytest.importorskip("sklearn.mixture")
    x, _ = scene("long")
    m = mixture.GaussianMixture(3, n_init=5, random_state=0, init_params="random_from_data").fit(x)
    assert _same(m.predict(x), G.group_mixture(x, 3)["label"]) or _agree(m.predict(x), G.group_mixture(x, 3)["label"]) > 0.95


def _hard_scenes():
    r = np.random.default_rng(7)
    grid = np.stack(np.meshgrid(np.arange(20.0), np.arange(20.0)), -1).reshape(-1, 2)
    sheets = r.uniform(0, 3, (6000, 3))
    sheets[:, 2] = np.repeat([0.0, 1.02, 2.0], 2000)
    yield "grid", grid, 1.0, 5
    yield "grid with holes", grid[r.random(400) > 0.4], 1.0, 4
    yield "equal rows", np.repeat(grid[:50], r.integers(1, 12, 50), 0), 1.0, 10
    yield "crowded sheets", sheets, 1.0, 10
    yield "two crowds just apart", np.r_[r.uniform(0, 1, (3000, 2)), r.uniform(0, 1, (3000, 2)) + [1.2, 0]], 0.2, 5
    yield "line", r.uniform(0, 1, (500, 1)), 0.003, 3
    for d in (2, 3, 6):
        for q in (0.02, 0.1):
            x = r.normal(size=(1500, d)) * r.choice([0.3, 1.0], (1500, 1))
            yield "%d columns %g" % (d, q), x, float(np.quantile(np.sqrt(((x[:300, None] - x[None]) ** 2).sum(2)), q)), 8


@pytest.mark.parametrize("name,x,radius,need", list(_hard_scenes()), ids=lambda v: v if isinstance(v, str) else "")
def test_density_equals_scikit_learn(name, x, radius, need):
    cluster = pytest.importorskip("sklearn.cluster")
    s = cluster.DBSCAN(eps=radius, min_samples=need).fit(x)
    g = G.group_density(x, radius, min_rows=need)
    core = np.zeros(len(x), bool)
    core[s.core_sample_indices_] = True
    assert np.array_equal(g["core"], core)
    assert np.array_equal(g["label"] == 0, s.labels_ == -1)
    if core.any():
        assert _same(g["label"][core], s.labels_[core])
    wrong = []
    for i in np.flatnonzero(~core & (g["label"] > 0)):                         # a row at the edge joins the nearest core row
        d = np.sqrt(((x[core] - x[i]) ** 2).sum(1))
        if g["label"][i] not in g["label"][core][d <= d.min() + 1e-9]:
            wrong.append(i)
    assert not wrong


def test_many_rows_need_little_memory():
    import tracemalloc
    r = np.random.default_rng(0)
    x = r.normal(size=(200000, 3)) + np.repeat(np.eye(3) * 12, [100000, 60000, 40000], 0)
    for make in (lambda: G.group_kmeans(x, 3), lambda: G.group_density(x, 0.6), lambda: G.group_density(x)):
        tracemalloc.start()
        g = make()
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        assert g["groups"]["size"][:3] == pytest.approx([100000, 60000, 40000], rel=0.02)
        assert peak < 300e6                                                     # all distances would be 320 GB
