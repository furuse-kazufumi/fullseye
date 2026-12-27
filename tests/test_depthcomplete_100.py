"""depthcomplete: filled values with an uncertainty, measured kept, unknown at large holes and steps."""
import numpy as np
import pytest

import depthcomplete as D

H = W = 96
yy, xx = np.mgrid[0:H, 0:W].astype(float)


def _plane_with_samples(frac=0.2, seed=0, noise=0.5):
    rng = np.random.default_rng(seed)
    z = 400 + 0.3 * xx - 0.2 * yy
    m = rng.random(z.shape) < frac
    return z, np.where(m, z + rng.normal(0, noise, z.shape), np.nan), m


def test_measured_pixels_are_kept_bit_for_bit():
    z, d, m = _plane_with_samples()
    r = D.depth_complete(d, noise_mm=0.5)
    assert np.array_equal(r["depth_mm"][m], d[m])
    assert np.all(r["flag"][m] == D.MEASURED) and np.all(r["uncertainty_mm"][m] == 0.5)


def test_a_plane_is_filled_and_the_uncertainty_holds():
    q = []
    for seed in range(3):
        z, d, m = _plane_with_samples(seed=seed)
        r = D.depth_complete(d, noise_mm=0.5)
        f = r["flag"] == D.FILLED
        assert f.sum() == (~m).sum()
        q.append(np.abs(r["depth_mm"][f] - z[f]) / r["uncertainty_mm"][f])
    q = np.concatenate(q)
    assert 0.6 < np.mean(q <= 1) < 0.9 and 0.92 < np.mean(q <= 2) < 0.99


def test_an_exact_plane_is_filled_exactly():
    z = 400 + 0.3 * xx - 0.2 * yy
    d = np.where((xx % 4 == 0) & (yy % 3 == 0), z, np.nan)
    r = D.depth_complete(d, noise_mm=0.01)
    f = r["flag"] == D.FILLED
    assert np.max(np.abs(r["depth_mm"][f] - z[f])) < 1e-6


def test_a_large_hole_is_unknown():
    z, d, m = _plane_with_samples(frac=1.0)
    d[(yy - 48) ** 2 + (xx - 48) ** 2 < 30 ** 2] = np.nan
    r = D.depth_complete(d, noise_mm=0.5, max_hole_px=10)
    centre = r["reason"][48, 48]
    assert r["flag"][48, 48] == D.UNKNOWN and centre == D.R_LARGE_HOLE and np.isnan(r["depth_mm"][48, 48])
    assert r["counts"]["unknown_large_hole"] > 0 and any("farther than" in n for n in r["notes"])


def test_no_value_is_made_up_across_a_step():
    rng = np.random.default_rng(4)
    left = xx < 50
    z = np.where(left, 400.0, 430.0) + 0 * yy
    m = rng.random(z.shape) < 0.2
    d = np.where(m, z + rng.normal(0, 0.5, z.shape), np.nan)
    plain = D.depth_complete(d, noise_mm=0.5)
    f = plain["flag"] == D.FILLED
    assert np.max(np.abs(plain["depth_mm"][f] - z[f])) < 7.5
    assert plain["counts"]["unknown_step"] > 0
    img = np.where(left, 0.2, 0.8)
    guided = D.depth_complete(d, img, noise_mm=0.5)
    g = guided["flag"] == D.FILLED
    assert guided["counts"]["unknown_step"] < plain["counts"]["unknown_step"]
    assert np.max(np.abs(guided["depth_mm"][g] - z[g])) < 7.5


def test_scan_lines_alone_do_not_make_a_plane():
    z = 400 + 0.3 * xx - 0.2 * yy
    d = np.full_like(z, np.nan)
    d[::8] = z[::8]
    r = D.depth_complete(d, noise_mm=0.1, max_hole_px=8)
    f = r["flag"] == D.FILLED
    assert np.max(np.abs(r["depth_mm"][f] - z[f])) < 0.5


def test_invalid_value_and_refusals():
    z, d, m = _plane_with_samples()
    d0 = np.where(np.isnan(d), 0.0, d)
    r = D.depth_complete(d0, noise_mm=0.5, invalid=0.0)
    assert r["counts"]["measured"] == int(m.sum())
    with pytest.raises(ValueError, match="noise_mm"):
        D.depth_complete(d, noise_mm=0)
    r = D.depth_complete(np.full((8, 8), np.nan), noise_mm=1)          # an empty frame is an answer, not an error
    assert (r["flag"] == 2).all() and np.isnan(r["depth_mm"]).all()
    with pytest.raises(ValueError, match="step_mm"):
        D.depth_complete(d, noise_mm=0.5, step_mm=0.4)
    with pytest.raises(ValueError, match="image"):
        D.depth_complete(d, np.zeros((5, 5)), noise_mm=0.5)
    with pytest.raises(ValueError, match=r"\(H, W\)"):
        D.depth_complete(np.zeros(10), noise_mm=0.5)
