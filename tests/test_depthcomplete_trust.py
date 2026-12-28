"""The uncertainty of depth_complete must hold: checked on surfaces, holes and noise made here, not by its authors."""
import numpy as np
import pytest

import depthcomplete as D

N = 120
yy, xx = np.mgrid[0:N, 0:N].astype(float)


def _over(z, keep, rng, *, noise=0.5, given=0.5, image=None, **kw):
    """-> (share of filled pixels off by more than 3 uncertainties, share filled, result)."""
    d = np.where(keep, z + noise * rng.normal(size=z.shape), np.nan)
    r = D.depth_complete(d, image, noise_mm=given, **kw)
    f = r["flag"] == 1
    assert np.array_equal(r["depth_mm"][keep], d[keep])                      # measured pixels are never changed
    assert np.isfinite(r["uncertainty_mm"][f]).all() and np.isnan(r["depth_mm"][r["flag"] == 2]).all()
    return float((np.abs(r["depth_mm"] - z)[f] > 3 * r["uncertainty_mm"][f]).mean()), f.sum() / (~keep).sum(), r


def test_places_without_any_sample_near_do_not_stop_it():
    """Was LinAlgError: Singular matrix, where no sample lay within three scales of a pixel."""
    keep = np.zeros((N, N), bool)
    keep[::9, ::9] = True
    over, filled, _ = _over(np.full((N, N), 600.0), keep, np.random.default_rng(1))
    assert over <= 0.01 and filled > 0.9


@pytest.mark.parametrize("given", [0.5, 1.0])
def test_sparse_curved_surface(given):
    """Was 4 % beyond three uncertainties, and 17 % when the noise was given twice too large."""
    z = 700 - np.sqrt(120.0 ** 2 - (xx - 60) ** 2 - (yy - 60) ** 2)
    got = []
    for seed in range(100, 104):                                             # few samples: one picture alone wanders
        rng = np.random.default_rng(seed)
        got.append(_over(z, rng.random(z.shape) < 0.05, rng, given=given)[:2])
    over, filled = np.mean(got, axis=0)
    assert over <= 0.0125 and filled > 0.85


def test_bands_across_waves():
    rng = np.random.default_rng(3)
    keep = np.ones((N, N), bool)
    for c in (10, 45, 80):
        keep[:, c:c + 9] = False
    over, filled, _ = _over(600 + 4 * np.sin(2 * np.pi * xx / 45), keep, rng)
    assert over <= 0.01 and filled > 0.7


def test_uncertainty_is_not_blown_up_on_a_plane():
    rng = np.random.default_rng(4)
    z = 600 + 0.5 * xx
    d = np.where(rng.random(z.shape) < 0.2, z + 0.5 * rng.normal(size=z.shape), np.nan)
    r = D.depth_complete(d, noise_mm=0.5)
    f = r["flag"] == 1
    within = (np.abs(r["depth_mm"] - z)[f] <= r["uncertainty_mm"][f]).mean()
    assert 0.6 < within < 0.9                                               # 0.68 for an exact Gaussian


def test_rod_that_was_not_measured_is_seen_in_the_image():
    rng = np.random.default_rng(5)
    rod = np.abs(xx - 60) < 3
    z = np.where(rod, 600.0, 640.0)
    keep = np.abs(xx - 60) >= 6
    img = 0.35 + 0.3 * rod + 0.01 * rng.normal(size=z.shape)
    _, _, r = _over(z, keep, rng, image=img)
    f = (r["flag"] == 1) & rod
    assert not (np.abs(r["depth_mm"] - z)[f] > 5).any()
    assert r["counts"]["unknown_unlike"] > 0
    _, _, r = _over(z, keep, rng)
    assert any("hidden in there" in n for n in r["notes"])                 # nothing in the depth tells: say so


def test_two_levels_across_a_hole_are_not_one_steep_plane():
    rng = np.random.default_rng(6)
    side = xx >= 60
    z = np.where(side, 630.0, 600.0)
    keep = np.abs(xx - 59.5) > 5
    for given in (0.5, 1.0):
        assert _over(z, keep, rng, given=given)[0] <= 0.01
    img = 0.3 + 0.4 * side + 0.01 * rng.normal(size=z.shape)
    over, filled, _ = _over(z, keep, rng, image=img)
    assert over <= 0.01 and filled > 0.55      # the pixels one image pixel from the edge could be on either side


def test_step_that_the_image_does_not_show_stays_unknown():
    rng = np.random.default_rng(7)
    z = np.where(xx >= 60, 630.0, 600.0)
    img = 0.5 + 0.01 * rng.normal(size=z.shape)
    _, _, r = _over(z, rng.random(z.shape) < 0.2, rng, image=img)
    assert (np.abs(r["depth_mm"] - z)[r["flag"] == 1] > 7.5).mean() < 0.001


def test_stray_points_are_kept_and_not_spread():
    rng = np.random.default_rng(8)
    z = 600 + 0.2 * yy
    d = np.where(rng.random(z.shape) < 0.3, z + 0.5 * rng.normal(size=z.shape), np.nan)
    o = np.isfinite(d) & (rng.random(z.shape) < 0.01)
    d[o] += 50
    r = D.depth_complete(d, noise_mm=0.5)
    f = r["flag"] == 1
    assert r["stray"][o].mean() > 0.9 and np.array_equal(r["depth_mm"][o], d[o])
    assert (np.abs(r["depth_mm"] - z)[f] > 3 * r["uncertainty_mm"][f]).mean() <= 0.01 and f.sum() > 0.95 * np.isnan(d).sum()


def test_noise_that_disagrees_is_said():
    rng = np.random.default_rng(9)
    keep = rng.random((N, N)) < 0.4
    z = np.full((N, N), 600.0)
    for given in (0.1, 2.0):
        r = _over(z, keep, rng, given=given)[2]
        assert r["noise_seen_mm"] == pytest.approx(0.5, rel=0.25)
        assert any("scatter by about" in n for n in r["notes"])
    assert "scatter by about" not in " ".join(_over(z, keep, rng)[2]["notes"])


def test_zeros_taken_as_readings_are_said_and_bad_align_refused():
    d = np.full((20, 20), 600.0)
    d[5:9, 5:9] = 0
    assert "invalid=0" in " ".join(D.depth_complete(d, noise_mm=0.5)["notes"])
    assert D.depth_complete(d, noise_mm=0.5, invalid=0)["counts"]["filled"] == 16
    with pytest.raises(ValueError, match="align_px"):
        D.depth_complete(d, noise_mm=0.5, align_px=1.5)


def _hidden_rod(amp, seed=11):
    """A 6 px rod wholly inside a 13 px gap; *amp* its brightness against the ground, without a sharp edge."""
    from scipy import ndimage
    rng = np.random.default_rng(seed)
    rod = np.abs(xx - 60) < 3
    z = np.where(rod, 600.0, 640.0)
    img = 0.35 + amp * ndimage.gaussian_filter(rod.astype(float), 2) + 0.01 * rng.normal(size=z.shape)
    return z, np.abs(xx - 60) > 6, img, rod, rng


@pytest.mark.parametrize("with_image", [True, False])
def test_what_hides_in_a_gap_is_never_silent(with_image):
    z, keep, img, _, rng = _hidden_rod(0.0)
    r = _over(z, keep, rng, image=img if with_image else None)[2]
    wrong = (r["flag"] == 1) & (np.abs(r["depth_mm"] - z) > 5)
    assert wrong.any() and not (wrong & ~r["assumes_continuous"]).any()
    assert r["counts"]["assumes_continuous"] == r["assumes_continuous"].sum() > 0
    assert any("a part hidden in there was not seen" in n for n in r["notes"])


def test_sparse_readings_are_not_all_called_gaps():
    rng = np.random.default_rng(12)
    r = _over(np.full((N, N), 600.0), rng.random((N, N)) < 0.2, rng)[2]
    assert r["assumes_continuous"].sum() < 0.25 * (r["flag"] == 1).sum()


def test_other_colour_without_an_edge_is_unknown():
    z, keep, img, rod, rng = _hidden_rod(0.15)
    r = _over(z, keep, rng, image=img)[2]
    assert ((r["flag"] == 1) & rod).sum() < 0.3 * rod.sum()
    plain = 0.35 + 0.002 * xx + 0.01 * rng.normal(size=z.shape)            # a shade that goes on is no reason
    assert _over(np.full((N, N), 600.0), keep, rng, image=plain)[1] > 0.95


def test_the_example_in_the_help_runs_and_grasps_only_readings():
    import textwrap

    import camera
    import grasp
    rng = np.random.default_rng(13)
    block = (np.abs(xx - 60) < 20) & (np.abs(yy - 60) < 25)
    z = np.where(block, 560.0, 600.0) + 0.3 * rng.normal(size=xx.shape)
    depth = np.where((rng.random(z.shape) < 0.5) & ((xx - 60) ** 2 + (yy - 60) ** 2 > 64), z, np.nan)
    code = D.__doc__.split('something here"::')[1]
    code = textwrap.dedent(code.split("\n\n``assumes_continuous``")[0])
    env = {"depth_complete": D.depth_complete, "np": np, "camera": camera, "grasp": grasp, "depth": depth,
           "image": 0.3 + 0.4 * block, "K": np.array([[500.0, 0, 60], [0, 500.0, 60], [0, 0, 1]])}
    exec(code, env)                                                         # noqa: S102 - our own docstring
    measured = (env["r"]["flag"] == 0) & ~env["r"]["stray"]
    assert env["r"]["stray"].any()
    assert np.array_equal(np.isfinite(env["read"]), measured)
    assert len(env["points"]) == measured.sum()
    assert isinstance(env["grasps"], list) and env["risky"][60, 60] and env["unseen"].sum() == (~np.isfinite(depth)).sum()
