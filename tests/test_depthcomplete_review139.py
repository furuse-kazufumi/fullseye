"""Seven ways depth_complete was wrong without saying so (independent review, 1.3.9), each on two inputs of its own."""
import numpy as np
import pytest

import depthcomplete as D

yy, xx = np.mgrid[0:64, 0:90].astype(float)


def _count(truth, depth, image=None, *, holes=None, **kw):
    """-> (filled pixels without a mark, those off by more than 3 uncertainties, result)."""
    r = D.depth_complete(depth, image, **kw)
    f = (r["flag"] == 1) & ~r["assumes_continuous"]
    if holes is not None:
        f &= holes
    return int(f.sum()), int((np.abs(r["depth_mm"] - truth)[f] > 3 * r["uncertainty_mm"][f]).sum()), r


@pytest.mark.parametrize("jump, contrast, grain, move, row", [(22.0, 20.0, 4.0, 1, False), (-48.0, 12.0, 2.5, -1, True)])
def test_a_shifted_image_does_not_choose_the_surface(jump, contrast, grain, move, row):
    at, line = (yy, 30) if row else (xx, 41)
    truth = 800.0 + jump * (at >= line)
    hole = at == (line if move > 0 else line - 1)
    wrong = 0
    for seed in range(4):
        rng = np.random.default_rng(3300 + seed)
        img = 90 + contrast * (at >= line + move) + rng.normal(0, grain, xx.shape)
        depth = np.where(hole, np.nan, truth + rng.normal(0, 0.4, xx.shape))
        r = D.depth_complete(depth, img, noise_mm=0.4, align_px=1)
        wrong += int(((r["flag"] == 1) & (np.abs(r["depth_mm"] - truth) > 5)).sum())
    assert wrong == 0


@pytest.mark.parametrize("half, stray_at, back", [(2.5, 47, 40.0), (2.5, 20, -30.0)])
def test_stray_readings_do_not_take_the_mark_off_a_gap(half, stray_at, back):
    rng = np.random.default_rng(3400)
    rod = np.abs(xx - stray_at) < half
    truth = np.where(rod, 700.0 + back, 700.0)
    depth = np.where(rod, np.nan, truth + rng.normal(0, 0.5, xx.shape))
    spine = xx == stray_at
    depth[spine] = 712.0 + 11 * (yy[spine] % 7)
    n, bad, r = _count(truth, depth, holes=rod, noise_mm=0.5)
    assert r["stray"][spine].all() and n == 0 and r["assumes_continuous"].sum() > 0


@pytest.mark.parametrize("kind", ["fold", "wave"])
def test_folds_and_waves_with_the_right_noise(kind):
    filled = bad = 0
    for seed in range(8):
        rng = np.random.default_rng(3500 + seed)
        u = (xx - 45) - 0.6 * (yy - 32)
        if kind == "fold":
            truth, hole = 900 + 1.5 * np.abs(u), (np.abs(u) < 1.3) | (rng.random(xx.shape) < 0.02)
        else:
            truth, hole = 900 + 2.0 * np.sin(2 * np.pi * xx / 13) + 1.5 * np.sin(2 * np.pi * yy / 17), rng.random(xx.shape) < 0.15
        n, b, _ = _count(truth, np.where(hole, np.nan, truth + rng.normal(0, 0.4, xx.shape)), noise_mm=0.4)
        filled, bad = filled + n, bad + b
    assert filled > 800 and bad <= 0.01 * filled


@pytest.mark.parametrize("lsb, noise, kind", [(1.0, 0.05, np.uint16), (0.5, 0.03, np.float32)])
def test_whole_steps_do_not_average_out(lsb, noise, kind):
    filled = bad = 0
    for k, phase in enumerate(np.linspace(-0.47, 0.47, 9)):
        rng = np.random.default_rng(3600 + k)
        truth = 1204.0 + phase * lsb
        depth = (np.rint((truth + rng.normal(0, noise, xx.shape)) / lsb) * lsb)
        depth[rng.random(xx.shape) < 0.1] = 0
        n, b, r = _count(truth, depth.astype(kind), noise_mm=lsb / np.sqrt(12), invalid=0)
        filled, bad = filled + n, bad + b
    assert filled > 4000 and bad <= 0.01 * filled
    assert any("in steps of" in t for t in r["notes"])


@pytest.mark.parametrize("share, axis", [(0.8, 1), (0.6, 0)])
def test_noise_shared_along_rows_or_columns(share, axis):
    filled = bad = 0
    truth = 700 + 0.2 * xx - 0.1 * yy
    for seed in range(10):
        rng = np.random.default_rng(3700 + seed)
        e = 0.6 * (np.sqrt(share) * rng.normal(size=(64, 1) if axis else (1, 90)) + np.sqrt(1 - share) * rng.normal(size=xx.shape))
        n, b, r = _count(truth, np.where(rng.random(xx.shape) < 0.12, np.nan, truth + e), noise_mm=0.6)
        filled, bad = filled + n, bad + b
    assert filled > 5000 and bad <= 0.01 * filled


@pytest.mark.parametrize("pitch, slope, dark", [(18, 0.0, 60.0), (26, 0.3, 140.0)])
def test_printed_edges_on_one_surface_are_filled(pitch, slope, dark):
    rng = np.random.default_rng(3800)
    truth = 500 + slope * xx
    img = np.where((xx // pitch) % 2, dark, 220.0) + rng.normal(0, 1.5, xx.shape)
    hole = (xx % pitch == 0) | (xx % pitch == pitch - 1)
    n, bad, r = _count(truth, np.where(hole, np.nan, truth + rng.normal(0, 0.4, xx.shape)), img, noise_mm=0.4)
    assert (r["flag"] == 1).sum() > 0.95 * hole.sum() and bad <= 0.01 * n


@pytest.mark.parametrize("asked, spacing", [(60, 5), (30, 8), (12, 3)])
def test_the_samples_asked_for_are_there(asked, spacing):
    part = (np.abs(xx - 45) < 7) & (np.abs(yy - 32) < 7)
    seen = ~part | ((xx + yy) % spacing == 0)
    truth = np.where(part, 600.0, 640.0)
    r = D.depth_complete(np.where(seen, truth, np.nan), np.where(part, 200.0, 20.0), noise_mm=0.5, min_samples=asked,
                         align_px=0, guide_sigma=10.0)
    have = int((part & seen).sum())
    if have < asked:
        assert not ((r["flag"] == 1) & part).any()
    text = r["checked"][0]
    if r["counts"]["filled"]:
        assert float(text.split(" the least used")[0].split()[-1]) >= asked * 0.995
