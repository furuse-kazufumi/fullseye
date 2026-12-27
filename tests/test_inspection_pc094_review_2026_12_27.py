"""Found while checking R094 on the PC: conditions under which the bead check or the variation model still answered
wrongly without a word (integer paths, corners, repeated and missing points; a band wider than the image)."""
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

import final_genuine as F
import inspection as I

H, W = 120, 160
RR, CC = np.mgrid[0:H, 0:W].astype(float)


def _bead(path, width=6.0, gap=None):
    """A bead of the given width along a finely sampled path (coverage from the distance to it)."""
    pytest.importorskip("scipy.spatial")
    from scipy.spatial import cKDTree
    d, i = cKDTree(path).query(np.column_stack([RR.ravel(), CC.ravel()]))
    cover = np.clip(width / 2 - d + 0.5, 0, 1)
    if gap is not None:
        cover[(i >= gap[0]) & (i <= gap[1])] = 0.0
    return 0.1 + 0.8 * cover.reshape(H, W)


def _arc():
    a = np.linspace(0.95 * np.pi, 0.05 * np.pi, 3000)
    return np.column_stack([105 - 70 * np.sin(a), 80 + 60 * np.cos(a)])


def _corner():
    t = np.arange(0, 80, 0.1)
    return np.vstack([np.column_stack([np.full(t.size, 25.0), 30 + t]), np.column_stack([25 + t, np.full(t.size, 110.0)])])


def _apply(path, image, **kw):
    pytest.importorskip("scipy.ndimage")
    return F.apply_bead_inspection_model(F.create_bead_inspection_model(path, 6.0, 0.3), image, thresh=0.5, **kw)


def test_a_path_in_whole_pixels_does_not_make_a_good_bead_wide():
    P = _arc()
    r = _apply(np.rint(P[::15]), _bead(P), width_tol=0.7)
    assert r["ok"], r["defects"][:3]
    assert not _apply(np.rint(P[::15]), _bead(P, 9.0), width_tol=0.7)["ok"]
    r = _apply(np.rint(P[::15]), _bead(P, gap=(1400, 1500)))
    assert not r["ok"]


def test_the_width_is_not_judged_next_to_a_sharp_corner_and_notes_say_so():
    P = _corner()
    r = _apply(np.array([[25.0, 30.0], [25.0, 110.0], [104.9, 110.0]]), _bead(P), width_tol=1.0)
    assert r["ok"] and any("sharp corner" in n for n in r["notes"])
    r = _apply(P[::10], _bead(P, 10.0), width_tol=1.0)              # the rest of the path is still judged
    assert {d["type"] for d in r["defects"]} == {"wide"} and r["num_defects"] > 100


def test_repeated_points_do_not_change_the_answer():
    P = _arc()[::40]
    im = _bead(_arc())
    q = np.vstack([P[:30], P[29:30], P[29:30], P[30:]])
    assert _apply(q, im, width_tol=1.0) == _apply(P, im, width_tol=1.0)
    assert _apply(np.vstack([P, P[::-1]]), im, width_tol=1.0)["ok"]


def test_one_point_has_no_width_and_no_point_is_refused():
    im = _bead(np.column_stack([np.arange(10, 110, 0.1), np.full(1000, 80.0)]))     # along the assumed normal
    r = _apply([[60.0, 80.0]], im, width_tol=1.0)
    assert r["ok"] and any("path of one point" in n for n in r["notes"])
    for bad in (np.zeros((0, 2)), [[1.0, 2.0], [np.nan, 3.0]]):
        with pytest.raises(ValueError, match="nothing would be checked"):
            _apply(bad, im)


def test_points_far_apart_on_a_curved_bead_are_named():
    P = _arc()
    r = _apply(P[[0, 1000, 2000, 2999]], _bead(P))
    assert not r["ok"] and any("straight lines" in n for n in r["notes"])


def _model(n, seed=0):
    rng = np.random.default_rng(seed)
    base = np.full((40, 50), 0.2)
    base[8:32, 10:40] = 0.8
    m = I.create_variation_model([base + rng.normal(0, 0.01, base.shape) for _ in range(n)])
    im = base + rng.normal(0, 0.01, base.shape)
    im[15:25, 20:30] = 0.0                                          # a hole through the part
    return m, im


@pytest.mark.parametrize("n, k", [(2, 3.0), (3, 5.0), (10, 10.0), (10, 40.0), (2, 40.0)])
@pytest.mark.parametrize("op", [I.compare_variation_model, I.compare_ext_variation_model])
def test_a_band_wider_than_the_image_is_named_and_the_default_finds_the_hole(op, n, k):
    m, im = _model(n)
    with pytest.warns(RuntimeWarning, match="no defect can be flagged"):
        assert op(im, m, k, widen=True)[15:25, 20:30].mean() < 0.5
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        old = np.abs(im - m["mean"]) > k * m["std"] + 1e-6
        if op is I.compare_ext_variation_model:
            old &= np.abs(im - m["mean"]) > 0.05
        assert np.array_equal(op(im, m, k), old.astype(float))          # the default is k std
    assert old[15:25, 20:30].mean() > 0.9


def test_few_good_images_are_named_and_enough_are_not():
    m, im = _model(3)
    with pytest.warns(RuntimeWarning, match="only 3 good images"):
        I.compare_variation_model(im, m, widen=True)
    for n in (3, 9):
        with pytest.warns(RuntimeWarning, match="%d good images are too few" % n):
            I.compare_variation_model(im, _model(n)[0])
    for n in (10, 30):
        m, im = _model(n)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            assert I.compare_variation_model(im, m)[15:25, 20:30].all()
            assert I.compare_variation_model(im, m, widen=True)[15:25, 20:30].all()


def test_the_module_imports_without_docstrings():
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-OO", "-c", "import inspection as I; I.compare_variation_model"], cwd=root, check=True)
