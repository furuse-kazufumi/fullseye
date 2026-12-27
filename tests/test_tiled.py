# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""run_tiled: the same bits as the ordinary call, and the measured classification behind it.

``FULLSEYE_TILE_FULL=1`` measures the reach over the whole grid of ``a`` and ``b`` (minutes).
"""
import os
import re
import sys
import threading

import numpy as np
import pytest

import fullseye
import ops
import tile_data
import tiled
import tilestat
from fullseye import TilingError, run_pipeline, run_tiled, tile_info

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import measure_tiling as M  # noqa: E402

pytestmark = pytest.mark.filterwarnings("ignore")
FULL = os.environ.get("FULLSEYE_TILE_FULL") == "1"
LISTED = sorted(n for n, r in tile_data.TILE_CLASSES.items() if r[0] != "refused" and n in ops.RT)
TILED = [n for n in LISTED if tile_info(n)["tile_class"] != "refused"]
BIG = 2**32


def picture(h, w, seed=0):
    r = np.random.default_rng(seed)
    y, x = np.mgrid[:h, :w]
    return np.clip(.5 + .3 * np.sin(x / 9.) * np.cos(y / 7.) + .1 * r.standard_normal((h, w)), 0, 1)


def assert_same(v, stages, a=.5, b=.5, **kw):
    want = run_pipeline(v, stages, a, b, on_error="raise", channel_mode=kw.get("channel_mode"))
    got = run_tiled(v, stages, a, b, **{"memory_limit": BIG, **kw})
    assert got.dtype == want.dtype and got.shape == want.shape
    assert np.array_equal(got, want), "%d pixels differ" % (got != want).sum()


# ---- the classification is data, and the data is measured again ----------------------------------- #
def test_the_classification_is_there():
    assert len(LISTED) > 200 and len(TILED) > 200
    assert set(tile_data.WITNESS) >= set(LISTED) and set(tile_data.MEASURED) <= set(LISTED)


@pytest.mark.parametrize("name", TILED)
def test_reach_matches_the_measurement(name):
    info, knobs = tile_info(name), tile_data.WITNESS[name]
    measured = tile_data.MEASURED.get(name, info["reach"])
    size = (96, 101) if measured <= 30 else (160, 163) if measured <= 45 else (288, 301)
    got = M.measure_reach(name, knobs[:1], knobs[1:], size, seed=3)
    if name in tile_data.MEASURED:                           # a fading influence ends where rounding ends it, not everywhere alike
        assert .5 * measured < got["reach"] <= info["reach"]
    else:
        assert got["reach"] == info["reach"]
    assert got["strips"] == bool(info["strips"])
    if FULL:
        grid = (0., .15, .3, .45, .6, .75, .9, 1.)
        assert M.measure_reach(name, grid, grid[:-2] if info["wraps"] else grid, size, seed=11)["reach"] <= info["reach"]


@pytest.mark.parametrize("name", TILED)
def test_every_operator_gives_the_same_bits(name):
    r = np.random.default_rng(len(name))
    probes = M.probe_images(83, 91, seed=21)
    probes["one_bright_tile"] = np.full((83, 91), .5)
    probes["one_bright_tile"][-3:, -4:] = (0, 1, .7, 1)       # the extremes lie in the last tile, the others are flat
    knobs = [(1., 1.), (0., 0.), (1., .5), (.5, .5), (0., 1.), tuple(r.random(2)), (1., .3), (.3, .7)]
    for i, key in enumerate(("noise", "discs", "plate", "flat", "smooth", "one_bright_tile", "lone_pit", "lone_dot")):
        a, b = knobs[i]
        b = min(b, .8) if tile_info(name)["wraps"] else b
        assert_same(probes[key], name, a, b, tile=[(29, 37), 40][i % 2], threads=1 + i % 3)


def test_an_operator_that_was_not_measured_is_refused(monkeypatch):
    v = picture(40, 40)
    monkeypatch.delitem(tile_data.TILE_CLASSES, "gaussian")
    with pytest.raises(TilingError, match="gaussian.*not been measured.*Instead"):
        run_tiled(v, "gaussian")
    monkeypatch.undo()
    monkeypatch.setitem(ops.OP_MODULE, "gaussian", "another_backend")       # the same name, another implementation
    with pytest.raises(TilingError, match="not been measured"):
        run_tiled(v, "gaussian")


def test_every_refusal_says_why_and_what_instead():
    for op in ops.REGISTRY:
        info = tile_info(op.name)
        assert (info["tile_class"] == "refused") == ("Instead:" in (info["reason"] or "")), op.name
    for key, reason in tile_data.REASONS.items():
        words = set(re.findall(r"\w+", reason.split("Instead:")[1])) & set(ops.RT)
        assert words <= set(TILED), (key, words - set(TILED))


@pytest.mark.parametrize("name", ["remove_small", "fill_holes", "select_largest", "dist_transform", "watersheds",
                                  "rotate_img", "lowpass", "skeleton", "add_noise_white", "hysteresis_threshold", "xsk2_isotropic_close"])
def test_the_refusal_is_needed(name, monkeypatch):
    """Forced through the engine with a wide overlap, a refused operator gives another picture."""
    pictures = M.probe_images(131, 157, 9)
    with pytest.raises(TilingError, match=name):
        run_tiled(pictures["noise"], name)
    monkeypatch.setitem(tile_data.TILE_CLASSES, name, ("exact", 24, 1, 0, 0, 0, 100, ops.OP_MODULE[name]))
    try:
        assert M.differing_bits(name, pictures, [(0., .5), (.5, .5), (1., .5)], (40,)) is not None
    except TilingError as e:                                 # the engine notices some of them by itself
        assert "different" in str(e)


def test_the_tool_measures_what_the_table_says():
    for name in ("gopen", "sobel_mag", "mean_box_wh"):
        got, row = M.measure(name), tile_data.TILE_CLASSES[name]
        assert got[:6] == row[:6] and got[7] == row[7]
    with pytest.raises(ValueError, match="no finite reach"):
        M.measure("fill_holes")


# ---- seams, borders, sizes ------------------------------------------------------------------------ #
@pytest.mark.parametrize("name", ["gaussian", "median", "gopen", "sobel_mag", "otsu", "mean_box", "local_std",
                                  "sigma_image", "reg_open", "log", "runlength_smear", "dither_ordered"])
def test_any_way_of_cutting_gives_the_same_bits(name):
    for shape in ((101, 83), (64, 64), (200, 7), (5, 160), (1, 90), (1, 1)):
        for tile in (16, 25, (7, 64), 500, None):
            assert_same(picture(*shape), name, 1., .5, tile=tile)


@pytest.mark.parametrize("stages", [["gaussian", "sobel_mag", "otsu", "reg_open"], ["mean_box", "sigma_image", "std_filter"],
                                    [("dither_ordered", .4, .8), ("gaussian", .2, .5)], "gaussian,equalize,threshold,reg_close"])
def test_pipelines(stages):
    for threads in (1, 4):
        assert_same(picture(151, 133), stages, tile=33, threads=threads)


@pytest.mark.parametrize("dtype", ["f8", "f4", "u1", "u2", "i4", "?", ">u2"])
def test_dtypes_are_converted_as_in_the_ordinary_call(dtype):
    v = picture(70, 81)
    v = v > .5 if dtype == "?" else (v * {"u1": 255, "u2": 65535, ">u2": 65535, "i4": 1000}.get(dtype, 1)).astype(dtype)
    for name in ("gaussian", "reg_open", "otsu"):
        assert np.array_equal(run_tiled(v, name, tile=30), run_pipeline(v.astype(v.dtype.newbyteorder("=")), name))


def test_a_periodic_border_is_refused():
    with pytest.raises(TilingError, match="periodic border.*b <= 0.8"):
        run_tiled(picture(50, 50), "gaussian", 1., 1.)
    with pytest.raises(TilingError, match="periodic"):
        run_tiled(picture(50, 50), [("median", .5, .5), ("mean_box", .5, .9)])


# ---- colour --------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("channels", [1, 3, 4])
def test_colour_runs_per_channel(channels, tmp_path):
    v = np.dstack([picture(90, 77, c) * (1, .5, .1, 1)[c] for c in range(channels)])
    for stages in ("sobel_mag", ["mean_box", "gaussian"], "std_filter"):
        assert_same(v, stages, channel_mode="split", tile=31, threads=2)
    u8 = (v * 255).astype("u1")
    np.save(tmp_path / "c.npy", u8)
    run_tiled(tmp_path / "c.npy", "gaussian", out=tmp_path / "r.npy", channel_mode="split", tile=40)
    assert np.array_equal(np.load(tmp_path / "r.npy"), run_pipeline(u8, "gaussian", channel_mode="split"))


def test_colour_refusals():
    v = np.dstack([picture(40, 40)] * 3)
    with pytest.raises(TilingError, match="channel_mode='split'"):
        run_tiled(v, "gaussian")
    with pytest.raises(ValueError, match="three channel masks"):
        run_tiled(v, "otsu", channel_mode="split")
    with pytest.raises(ValueError, match="channel_mode must be"):
        run_tiled(v, "gaussian", channel_mode="each")


# ---- files ---------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("layout", [dict(), dict(tile=(48, 32)), dict(rowsperstrip=13), dict(byteorder=">"),
                                    dict(tile=(32, 32), compression="zlib"), dict(tile=(16, 64), byteorder=">"),
                                    dict(rowsperstrip=9, compression="zlib", predictor=True)])
@pytest.mark.parametrize("colour", [False, True])
def test_tiff_in_and_out(tmp_path, layout, colour):
    import tifffile
    v = np.dstack([picture(150, 131, c) for c in range(3)]) if colour else picture(150, 131)
    v, mode = (v * 65535).astype("u2"), "split" if colour else None
    src, out = str(tmp_path / "in.tif"), str(tmp_path / "out.tif")
    tifffile.imwrite(src, v, photometric="rgb" if colour else "minisblack", **layout)
    assert run_tiled(src, "gaussian", out=out, tile=37, threads=2, channel_mode=mode) == out
    want = run_pipeline(v, "gaussian", channel_mode=mode)
    assert np.array_equal(tifffile.imread(out), want)
    assert np.array_equal(run_tiled(out, "invert", channel_mode=mode), run_pipeline(want, "invert", channel_mode=mode))


def test_tiff_that_cannot_be_read_in_parts(tmp_path):
    import tifffile
    path = tmp_path / "x.tif"
    tifffile.imwrite(path, np.zeros((3000, 3000), "u1"), rowsperstrip=3000, compression="zlib")
    with pytest.raises(TilingError, match="smaller strips"):
        run_tiled(path, "gaussian", out=tmp_path / "o.npy", memory_limit=8 * 2**20)
    tifffile.imwrite(path, np.zeros((3, 40, 40), "u1"), photometric="minisblack")
    with pytest.raises(TilingError, match="3 pages"):
        run_tiled(path, "gaussian")
    tifffile.imwrite(path, np.zeros((40, 40), "u1"), photometric="miniswhite")
    with pytest.raises(TilingError, match="0 = black"):
        run_tiled(path, "gaussian")
    with pytest.raises(TilingError, match="png"):
        run_tiled("a.png", "gaussian")


def test_arrays_in_and_out(tmp_path):
    v = (picture(140, 111) * 255).astype("u1")
    out = np.lib.format.open_memmap(tmp_path / "out.npy", "w+", "f8", v.shape)
    assert run_tiled(v, "gaussian", out=out, tile=33, threads=3) is out
    assert np.array_equal(np.load(tmp_path / "out.npy"), run_pipeline(v, "gaussian"))

    class Lazy:                                              # what zarr and h5py look like; not for several threads
        shape, dtype, busy = v.shape, v.dtype, threading.Lock()

        def __getitem__(self, key):
            assert self.busy.acquire(blocking=False)
            part = v[key]
            self.busy.release()
            return part

    assert np.array_equal(run_tiled(Lazy(), "gaussian", tile=20, threads=4), out)
    mask = np.zeros(v.shape, "u1")
    run_tiled(v, "otsu", out=mask, tile=25)
    assert np.array_equal(mask, run_pipeline(v, "otsu"))
    with pytest.raises(TilingError, match="exactly"):
        run_tiled(v, "gaussian", out=mask)


@pytest.mark.parametrize("threads", [1, 3])
@pytest.mark.parametrize("ext", ["npy", "tif"])
def test_a_failure_in_the_middle_leaves_no_result(tmp_path, threads, ext):
    v = picture(100, 81)
    v[95, 70] = np.nan
    out = tmp_path / ("o." + ext)
    for before in (None, b"the old result"):
        if before:
            out.write_bytes(before)
        with pytest.raises(ValueError, match="NaN"):
            run_tiled(v, "gaussian", out=out, tile=32, threads=threads)
        assert [p.read_bytes() for p in tmp_path.iterdir()] == ([before] if before else [])
    run_tiled(np.nan_to_num(v), ["std_filter"], out=out, tile=32, threads=threads, scratch_dir=str(tmp_path))
    assert [p.name for p in tmp_path.iterdir()] == ["o." + ext]              # the old one replaced, nothing else left


def test_refusals_come_before_any_output(tmp_path):
    out, v = str(tmp_path / "o.npy"), picture(64, 64)
    for stages, error in ((["gaussian", "watersheds"], TilingError), ("no_such_operator", KeyError),
                          ([("gaussian", 2., .5)], ValueError), ([], TilingError)):
        with pytest.raises(error):
            run_tiled(v, stages, out=out)
    for kw in (dict(memory_limit=1000), dict(threads=0), dict(tile=0), dict(tile=5000, memory_limit=10**5)):
        with pytest.raises(TilingError):
            run_tiled(picture(600, 600), "gaussian", out=out, **kw)
    with pytest.raises(TilingError, match="give out="):
        run_tiled(np.zeros((2000, 2000)), "gaussian", memory_limit=2**24)
    np.save(tmp_path / "v.npy", v)
    path, w = str(tmp_path / "v.npy"), np.load(tmp_path / "v.npy", mmap_mode="r+")
    for source, target in ((v, v), (v[5:], v[:-5]), (path, w), (w, path), (path, path)):
        with pytest.raises(TilingError, match="out is the source"):
            run_tiled(source, "gaussian", out=target)
    assert np.array_equal(np.load(path), v) and not os.path.exists(out)


@pytest.mark.parametrize("stages", ["gaussian", "std_filter", "gaussian,sobel_mag,otsu,reg_open"])
def test_the_memory_limit_holds(tmp_path, stages):
    import tracemalloc
    np.save(tmp_path / "in.npy", (picture(2000, 1900) * 255).astype("u1"))
    run_tiled(picture(64, 64), stages)                                       # load the libraries
    tracemalloc.start()
    run_tiled(tmp_path / "in.npy", stages, out=tmp_path / "out.npy", threads=2, memory_limit=20 * 2**20)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 20 * 2**20                                                 # the result alone is 29 MiB


def test_statistics_context_is_off_outside_a_run():
    with pytest.raises(ValueError):
        run_tiled(np.full((50, 50), np.inf), "sobel_mag", tile=20)
    assert not tilestat.in_tile()


def test_mean_repeats_the_additions_of_numpy():
    for n in (1, 7, 128, 129, 1000, 4097, 100003):
        v = np.random.default_rng(n).random(n)
        assert tiled._pairwise_sum(lambda s, c: v[s:s + c].copy(), 0, n, 1024) == np.add.reduce(v)


# ---- command line and MCP --------------------------------------------------------------------------- #
def test_command_line(tmp_path, monkeypatch):
    import imgevolve
    import tifffile

    def main(args):
        monkeypatch.setattr(sys, "argv", ["fullseye"] + args)
        return imgevolve.main()

    v = (picture(120, 90) * 255).astype("u1")
    src, out, plain = (str(tmp_path / n) for n in ("in.tif", "out.npy", "plain.npy"))
    tifffile.imwrite(src, v)
    assert not main(["pipeline", src, out, "--ops", "gaussian,sobel_mag", "--memory-limit", "64"])
    assert np.array_equal(np.load(out), run_pipeline(v, "gaussian,sobel_mag"))
    assert not main(["apply", "gaussian", src, plain, "--memory-limit", "64"])
    for bad, match in ((["apply", "watersheds", src, out], "Instead"), (["apply", "gaussian", src, "o.png"], ".npy"),
                       (["apply", "gaussian", src, out, "--time"], "times")):
        with pytest.raises(SystemExit, match=match):
            main(bad + ["--memory-limit", "64"])


def test_mcp(tmp_path):
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import ArgError, call_tool
    v = (picture(120, 90) * 255).astype("u1")
    np.save(tmp_path / "in.npy", v)
    store = HandleStore(roots=[str(tmp_path)])
    call = {"path": "in.npy", "out": "o.npy", "stages": [{"op": "gaussian"}, {"op": "otsu"}]}
    done = call_tool("fullseye_run_tiled", call, None, store)
    assert not done["isError"], done
    assert np.array_equal(np.load(tmp_path / "o.npy"), run_pipeline(v, "gaussian,otsu"))
    refused = call_tool("fullseye_run_tiled", dict(call, stages=[{"op": "fill_holes"}], out="p.npy"), None, store)
    assert refused["isError"] and "Instead" in refused["content"][0]["text"]
    for bad in (dict(call, out="../o.npy"), dict(call, out="o.png"), dict(call, out="in.npy"), dict(call, path="../in.npy")):
        with pytest.raises(ArgError):
            call_tool("fullseye_run_tiled", bad, None, store)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["in.npy", "o.npy"]
