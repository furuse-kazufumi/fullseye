"""Calls that ended the process, took memory out of proportion or refused a correct picture (fault search h03 on 1.3.2).

A call that can end the process runs in a process of its own; memory is measured with ``tracemalloc`` (numpy reports to it).
"""
import subprocess
import sys
import tracemalloc

import numpy as np
import pytest

import backends_tomo
import fullseye as fs
import meshres


def _peak_mb(call):
    """(result or exception, peak of the memory that the call took, in MB)."""
    tracemalloc.start()
    try:
        try:
            out = call()
        except (ValueError, MemoryError) as exc:
            out = exc
        return out, tracemalloc.get_traced_memory()[1] / 1e6
    finally:
        tracemalloc.stop()


def _child(code):
    return subprocess.run([sys.executable, "-W", "ignore", "-c", code], capture_output=True, text=True, timeout=240)


# ---- the process ended ------------------------------------------------------------------------------------------ #
def test_h_minima_on_a_masked_array_does_not_end_the_process():
    pytest.importorskip("skimage")
    p = _child("import numpy as np, ops\n"
               "x = np.random.default_rng(0).random((48, 64)); m = np.ma.masked_array(x, mask=x > 0.8)\n"
               "for _ in range(5): r = ops.RT['xsk3_h_minima'](m, 0.5, 0.5)\n"
               "assert np.array_equal(np.asarray(r), ops.RT['xsk3_h_minima'](x, 0.5, 0.5)); print('fine')")
    assert (p.returncode, p.stdout.strip()) == (0, "fine"), p.stderr[-500:]


def test_slic_refuses_a_range_that_overflows():
    pytest.importorskip("skimage")
    p = _child("import numpy as np, fullseye as fs\n"
               "x = np.random.default_rng(0).random((64, 64)); x[3, 3] = 1.7e308; x[40, 9] = -1.7e308\n"
               "for a in (0.1, 0.5, 0.9):\n"
               "    try: fs.apply(x, 'sk_slic', a, on_error='raise'); print('accepted')\n"
               "    except ValueError as e: print('refused' if 'too large' in str(e) and 'Scale' in str(e) else e)")
    assert (p.returncode, p.stdout.split()) == (0, ["refused"] * 3), p.stderr[-500:]


@pytest.mark.parametrize("scale", [1.0, 1e300, -1.7e308])
def test_slic_takes_every_range_that_does_not_overflow(scale):
    pytest.importorskip("skimage")
    assert fs.apply(np.random.default_rng(0).random((32, 32)) * scale, "sk_slic", on_error="raise").shape == (32, 32)


# ---- a correct picture was refused ------------------------------------------------------------------------------ #
def _area_open(x, area):
    """Second method: threshold by threshold, connected components with scipy (4 neighbours). A picture smaller than *area* is 0."""
    from scipy import ndimage
    if x.size < area:
        return np.zeros(x.shape)
    out = np.full(x.shape, x.min())
    for t in np.unique(x):
        lab, _ = ndimage.label(x >= t)
        size = np.bincount(lab.ravel())
        size[0] = 0
        out[(size >= area)[lab]] = t
    return out


@pytest.mark.parametrize("shape", [(1, 100), (2, 100), (100, 1), (100, 2), (2, 2), (1, 1), (2, 32), (2, 33), (3, 100), (3, 21), (3, 22)])
def test_area_and_diameter_operators_take_a_side_of_1_or_2(shape):
    pytest.importorskip("skimage")
    x = np.random.default_rng(0).random(shape)
    truth = _area_open(x, 66)
    assert np.array_equal(fs.apply(x, "sk_area_opening", on_error="raise"), truth)
    # closing of x = 1 - opening of (1 - x)
    np.testing.assert_allclose(fs.apply(1 - x, "xsk3_area_closing", on_error="raise"), 1 - truth, atol=1e-15)
    opened = fs.apply(x, "xsk2_diameter_opening", on_error="raise")
    assert opened.shape == shape and (opened <= x).all() and opened.min() == (x.min() if max(shape) >= 19 else 0)
    if shape[0] == 1 and shape[1] > 1:                 # in one row the extent of a component is its area
        assert np.array_equal(fs.apply(x, "xsk2_diameter_opening", 0.5, on_error="raise"), _area_open(x, 19))
    np.testing.assert_allclose(fs.apply(1 - x, "xsk3_diameter_closing", on_error="raise"), 1 - opened, atol=1e-15)


@pytest.mark.parametrize("name", ["gaussian", "sk_lbp", "sk_tv_bregman", "sk_area_opening", "sk_nlm", "sk_local_maxima"])
def test_read_only_and_big_endian_pictures_give_the_same_result(name):
    pytest.importorskip("skimage")
    x = np.random.default_rng(0).random((32, 32))
    fixed = x.copy()
    fixed.flags.writeable = False
    truth = fs.apply(x, name, on_error="raise")
    for v in (fixed, x.astype(">f8"), np.ma.masked_array(x)):
        assert np.array_equal(fs.apply(v, name, on_error="raise"), truth)
        assert np.array_equal(fs.run_pipeline(v, [(name, 0.5, 0.5)], on_error="raise"), truth)
    assert not fixed.flags.writeable and np.array_equal(fixed, x)


# ---- memory out of proportion ----------------------------------------------------------------------------------- #
def test_bootstrap_memory_does_not_grow_with_the_number_of_windows():
    x = np.random.default_rng(0).random((400, 500))                                                # 1.6 MB
    out, peak = _peak_mb(lambda: fs.apply(x, "bootstrap_std_error", 0.5, 0.0, on_error="raise"))
    assert out.shape == x.shape and peak < 60                                                       # was 245 MB


def test_bootstrap_in_strips_gives_the_numbers_of_the_whole_picture():
    x = np.random.default_rng(3).random((70, 900))
    k, reps, pad = 7, 8, 3
    win = np.lib.stride_tricks.sliding_window_view(np.pad(x, pad, mode="reflect"), (k, k)).reshape(70, 900, 49)
    idx = np.random.default_rng(20260917).integers(0, k * k, size=(reps, k * k))
    stds = np.stack([win[..., i].std(axis=-1, ddof=1) for i in idx])
    truth = np.clip(stds.std(axis=0, ddof=1) / np.maximum(stds.mean(axis=0), 1e-12), 0.0, 1.0)
    np.testing.assert_allclose(fs.apply(x, "bootstrap_std_error", 0.5, 0.0, on_error="raise"), truth, rtol=1e-12)


@pytest.mark.parametrize("name", ["tm_radon_forward", "tm_fbp_reconstruct", "tm_sart_reconstruct", "tm_backproject_unfiltered"])
@pytest.mark.parametrize("policy", ["raise", "fallback"])
def test_tomography_refuses_a_grid_out_of_proportion(name, policy):
    pytest.importorskip("skimage")
    out, peak = _peak_mb(lambda: fs.apply(np.full((3, 8000), 0.5), name, on_error=policy))
    assert isinstance(out, ValueError) and "working grid of 800" in str(out) and "3 x 8000" in str(out)
    assert peak < 20


def test_tomography_still_takes_sparse_and_small_sinograms():
    for shape in ((16, 4000), (3, 2000), (180, 4096), (720, 512)):
        backends_tomo._check_grid("t", shape[1], shape)


@pytest.mark.parametrize("far", [1e6, 1e9, 1e300])
def test_filling_a_cloud_with_an_outlier_is_refused_before_the_points_are_made(far):
    p = np.random.default_rng(3).normal(size=(120, 3))
    p[0, 0] = far
    for call in (lambda: meshres.pc_fill_sparse(p, 0.05), lambda: meshres.pc_density_equalize(p, 0.05)):
        out, peak = _peak_mb(call)
        assert isinstance(out, ValueError) and "MAX_POINTS" in str(out) and "outliers" in str(out)
        assert peak < 20
