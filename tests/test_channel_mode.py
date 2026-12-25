"""channel_mode="split": a colour image as independent grey images.

The reference is always the ordinary grey call on ``image[..., c]``; nothing here re-implements an op.
"""
import contextlib
import io
import sys
from types import SimpleNamespace

import numpy as np
import pytest

import api
import fullseye as fs
import imgevolve

SPLITTABLE = [o for o in fs.REGISTRY
              if o.in_sort in ("image", "region", "any") and o.out_sort not in ("region", "color", "rgbimage")]
COLOUR = [o.name for o in fs.REGISTRY if {o.in_sort, o.out_sort} & {"color", "rgbimage"}]
TO_REGION = [o.name for o in fs.REGISTRY if o.in_sort in ("image", "region") and o.out_sort == "region"]
OTHER_INPUT = [o.name for o in fs.REGISTRY
               if o.in_sort not in ("image", "region", "any", "color", "rgbimage") and o.out_sort != "rgbimage"]


def colour(h=30, w=34):
    """Three different channels; blue is weak, so a lost colour balance is visible."""
    r = np.random.default_rng(11)
    yy, xx = np.mgrid[:h, :w]
    return np.stack([np.clip(g * (0.5 + 0.4 * np.sin(xx / (2.5 + c)) * np.cos(yy / (3.0 + c))
                                  + 0.1 * r.random((h, w))), 0, 1) for c, g in enumerate((1.0, 0.7, 0.25))], -1)


def same(p, q):
    if type(p) is not type(q):
        return False
    if isinstance(p, np.ndarray):
        return p.dtype == q.dtype and p.shape == q.shape and p.tobytes() == q.tobytes()
    if isinstance(p, dict):
        return p.keys() == q.keys() and all(same(p[k], q[k]) for k in p)
    if isinstance(p, (list, tuple)):
        return len(p) == len(q) and all(map(same, p, q))
    return p == q


def channels(out):
    return [out[..., c].copy() for c in range(out.shape[-1])] if isinstance(out, np.ndarray) else out


def dense(v):
    return np.ascontiguousarray(v) if isinstance(v, np.ndarray) else v


def requires_full_registry():
    if any(fs.find_op(n) is None for n in ("xsitk_laplacian_sharpen", "xmh_haar", "cv_scharr", "xkor_dog")):
        pytest.skip("needs the optional backends")


pytestmark = pytest.mark.filterwarnings("ignore")


@pytest.mark.parametrize("op", SPLITTABLE, ids=lambda o: o.name)
def test_every_accepted_op_equals_the_grey_call(op):
    x = colour()
    for img in (x, np.uint8(x * 255)):
        try:
            grey = [fs.apply(img[..., c], op.name, 0.3, 0.6) for c in range(3)]
        except fs.MissingDependencyError:           # optional backend absent: split must say so too
            with pytest.raises(fs.MissingDependencyError):
                fs.apply(img, op.name, 0.3, 0.6, channel_mode="split")
            continue
        out = fs.apply(img, op.name, 0.3, 0.6, channel_mode="split")
        assert isinstance(out, np.ndarray if op.out_sort in ("image", "any") else list)
        assert same(channels(out), [dense(g) for g in grey])


def test_the_default_mixes_and_split_does_not():
    x = colour()
    y = x.copy()
    y[..., 2] = y[::-1, ::-1, 2]                    # only blue changes; same histogram
    before, after = (fs.apply(i, "gaussian") for i in (x, y))
    assert not np.array_equal(before[..., 0], after[..., 0])
    before, after = (fs.apply(i, "gaussian", channel_mode="split") for i in (x, y))
    assert np.array_equal(before[..., :2], after[..., :2])


@pytest.mark.parametrize("on_error", ["fallback", "raise"])
def test_colour_ops_are_refused(on_error):
    assert len(COLOUR) >= 10
    for name in COLOUR:
        with pytest.raises(ValueError, match="meant for colour"):
            fs.apply(colour(), name, channel_mode="split", on_error=on_error)


def test_region_results_are_refused_for_colour_and_plain_for_grey():
    x = colour()
    assert len(TO_REGION) >= 100
    for name in TO_REGION:
        with pytest.raises(ValueError, match="returns a region"):
            fs.apply(x, name, channel_mode="split")
    for name in ("otsu", "reg_dilate", "fill_holes"):
        assert same(fs.apply(x[..., 0], name, channel_mode="split"), fs.apply(x[..., 0], name))


def test_ops_without_an_image_input_are_refused():
    assert len(OTHER_INPUT) >= 100
    for name in OTHER_INPUT:
        with pytest.raises(ValueError, match="not a 2-D image"):
            fs.apply(colour(), name, channel_mode="split")


def test_other_shapes_are_refused():
    x = colour()
    for bad in (np.zeros((8, 8, 2)), np.zeros((3, 8, 9)), np.zeros((2, 8, 8, 3))):
        with pytest.raises(ValueError, match="channels first"):
            fs.apply(bad, "gaussian", channel_mode="split")
    one = fs.apply(x[..., :1], "gaussian", channel_mode="split")
    assert one.shape == x[..., :1].shape and same(channels(one), [dense(fs.apply(x[..., 0], "gaussian"))])


def test_wrong_mode_nary_and_template():
    x = colour()
    for bad in ("Split", "", 1, True, x):
        with pytest.raises(ValueError, match="channel_mode"):
            fs.apply(x, "gaussian", channel_mode=bad)
        with pytest.raises(ValueError, match="channel_mode"):
            fs.run_pipeline(x, "gaussian", channel_mode=bad)
    with pytest.raises(ValueError, match="one input"):
        fs.apply([x, x], "add_image", channel_mode="split")
    with pytest.raises(ValueError, match="template must be 2-D"):
        fs.apply(x, "ncc_locate", template=x[4:12, 4:12], channel_mode="split")
    t = x[4:12, 4:12, 1]
    assert same(fs.apply(x, "ncc_locate", template=t, channel_mode="split"),
                [fs.apply(x[..., c], "ncc_locate", template=t) for c in range(3)])


@pytest.mark.parametrize("dtype", [np.float64, np.float32, np.uint8])
def test_alpha_comes_back_unchanged(dtype):
    x = colour()
    rgba = np.dstack([x, np.linspace(0, 1, x[..., 0].size).reshape(x.shape[:2])])
    rgba = np.uint8(rgba * 255) if dtype is np.uint8 else rgba.astype(dtype)
    want_alpha = rgba[..., 3] / 255.0 if dtype is np.uint8 else rgba[..., 3]
    out = fs.apply(rgba, "gaussian", channel_mode="split")
    assert out.shape == rgba.shape
    assert np.array_equal(out[..., :3], fs.apply(rgba[..., :3], "gaussian", channel_mode="split"))
    assert np.array_equal(out[..., 3], want_alpha)
    assert np.array_equal(fs.run_pipeline(rgba, "gaussian,median", channel_mode="split")[..., 3], want_alpha)
    assert len(fs.apply(rgba, "area_frac", channel_mode="split")) == 3                 # alpha is not measured


@pytest.mark.parametrize("chain", ["mirror_image", "rotate_image", "gaussian,mirror_image,median"])
def test_alpha_is_refused_when_the_pixels_move(chain):
    x = colour()
    with pytest.raises(ValueError, match="would no longer fit"):
        fs.run_pipeline(np.dstack([x, x[..., 0]]), chain, channel_mode="split")
    assert isinstance(fs.run_pipeline(x, chain, channel_mode="split"), np.ndarray)


def test_every_geometry_operator_is_decided_for_alpha():
    """A new operator of these categories has to be put into the list, or named here as one that moves nothing."""
    names = {o.name for o in fs.REGISTRY
             if o.category in ("geometry", "deformation", "transform") and o.out_sort in ("image", "any")}
    assert names - api._ALPHA_WOULD_NOT_FIT == {"it_change_format"} & names


def test_the_operators_that_lose_the_colour_balance_are_listed():
    """Measured: on one of two pictures, the answer for the image at 0.4 x is within 2 % of the answer for the image."""
    requires_full_registry()
    r = np.random.default_rng(3)
    yy, xx = np.mgrid[:40, :44]
    waves = np.clip(.45 + .3 * np.sin(xx / 4.) * np.cos(yy / 5.) + .1 * r.random((40, 44)), .02, .95)
    squares = np.full((40, 44), .1)
    squares[10:25, 8:20], squares[15:35, 28:36] = .8, .5
    found = set()
    for o in fs.REGISTRY:
        if o.in_sort != "image" or o.out_sort not in ("image", "any"):
            continue
        for x in (waves, squares):
            try:
                np.random.seed(0)
                p = np.asarray(fs.apply(x, o.name), float)
                np.random.seed(0)
                q = np.asarray(fs.apply(.4 * x, o.name), float)
            except Exception:                        # noqa: BLE001 - an optional backend is absent
                continue
            span = np.ptp(p)
            if p.shape == q.shape and span > 1e-9 and abs(p - q).max() < .02 * span < abs(.4 * p - q).max() * .4:
                found.add(o.name)
    assert found == set(api._LEVEL_BLIND_OPS)


def test_a_black_channel_does_not_stop_the_stack(monkeypatch):
    """xsitk_laplacian_sharpen answers float32, but float64 for an all-black channel."""
    real = api._ops.RT["gaussian"]
    monkeypatch.setitem(api._ops.RT, "gaussian",
                        lambda v, a, b: real(v, a, b).astype(np.float32 if np.any(v) else np.float64))
    x = colour()
    assert fs.apply(x, "gaussian", channel_mode="split").dtype == np.float32
    x[..., 2] = 0
    out = fs.apply(x, "gaussian", channel_mode="split")
    assert out.dtype == np.float64
    assert all(np.array_equal(out[..., c], fs.apply(x[..., c], "gaussian")) for c in range(3))


@pytest.mark.parametrize("black", [0, 1, 2])
def test_laplacian_sharpen_with_a_black_channel(black):
    if fs.find_op("xsitk_laplacian_sharpen") is None:
        pytest.skip("needs SimpleITK")
    x = colour()
    x[..., black] = 0
    out = fs.apply(x, "xsitk_laplacian_sharpen", channel_mode="split")
    assert all(np.array_equal(out[..., c], fs.apply(x[..., c], "xsitk_laplacian_sharpen")) for c in range(3))


def test_a_frozen_pipeline_with_a_mixing_stage_is_listed():
    """macro_edge runs sobel_mag, which mixes the colours; its binary answer hid that from the probe of 1.3.3."""
    import re
    macros = [o for o in fs.REGISTRY if o.category == "macro" and o.in_sort == "image"]
    assert len(macros) >= 3
    for op in macros:
        stages = re.findall(r"``(\w+)\(a=", op.doc)
        assert stages
        assert bool(set(stages) & api._CHANNEL_UNSAFE_OPS) == (op.name in api._CHANNEL_UNSAFE_OPS), op.name


def test_the_colour_warning_names_the_remedy():
    fs.clear_fallbacks(reset_warnings=True)
    with pytest.warns(fs.FullseyeFallbackWarning, match='channel_mode="split"'):
        fs.apply(colour(), "sobel_amp")
    with pytest.raises(ValueError, match='channel_mode="split"'):
        fs.apply(colour(), "gaussian", on_error="raise")
    with pytest.raises(ValueError, match=r"image\[..., c\], 'reg_dilate'"):              # a mask cannot be split
        fs.apply(colour(), "reg_dilate", on_error="raise")
    assert fs.apply(colour(), "gaussian", on_error="raise", channel_mode="split").shape == (30, 34, 3)


def test_show_shows_the_combined_result(monkeypatch):
    seen = []

    class Course:
        def add(self, value, label, **kw):
            seen.append((np.shape(value), label))

        def done(self):
            pass

    monkeypatch.setattr(api, "_course", lambda show: Course() if show else None)
    x = colour()
    fs.apply(x, "gaussian", show=True, channel_mode="split")
    fs.run_pipeline(x, "gaussian,median", show="steps", channel_mode="split")
    assert [shape for shape, _ in seen] == [x.shape] * 4 and "split" in seen[-1][1]
    with pytest.raises(ValueError, match="show_image"):
        fs.run_pipeline(x, "gaussian,show_image,median", channel_mode="split")


def test_a_last_identity_keeps_the_kind():
    out = fs.run_pipeline(colour(), "area_frac,identity", channel_mode="split")
    assert isinstance(out, list) and len(out) == 3
    with pytest.raises(ValueError, match="returns a region"):
        fs.run_pipeline(colour(), "otsu,identity", channel_mode="split")


def test_input_errors_stay_those_of_the_grey_call():
    x = colour()
    with pytest.raises(ValueError, match="dtype uint8"):
        fs.apply(np.uint8(x * 255), "gaussian", channel_mode="split", on_error="raise")
    x[3, 4, 2] = np.nan
    with pytest.raises(ValueError, match="NaN") as e:
        fs.apply(x, "gaussian", channel_mode="split")
    assert "channel 2" in "".join(e.value.__notes__)
    with pytest.raises(KeyError):
        fs.apply(x, "no_such_operator", channel_mode="split")


def test_normalising_op_loses_the_colour_balance():
    """Documented consequence: every channel is stretched to its own maximum."""
    x = colour()
    out = fs.apply(x, "sobel_mag", channel_mode="split")
    assert np.allclose(out.max((0, 1)), 1.0)
    assert x[..., 2].max() < 0.3 * x[..., 0].max()


CHAINS = ["gaussian,unsharp", [("gaussian", 0.2, 0.5), {"op": "otsu"}, "blob_count"], ["identity", "median"],
          ["edges_sub_pix"], (s for s in ["gaussian", "sobel_mag"])]


@pytest.mark.parametrize("chain", CHAINS, ids=range(len(CHAINS)))
def test_pipeline_is_the_grey_pipeline_per_channel(chain):
    chain = chain if isinstance(chain, (str, list)) else (s for s in ["gaussian", "sobel_mag"])
    x = np.uint8(colour() * 255)
    out = fs.run_pipeline(x, chain, channel_mode="split")
    ref = ["gaussian", "sobel_mag"] if not isinstance(chain, (str, list)) else chain
    assert same(channels(out), [dense(fs.run_pipeline(x[..., c], ref)) for c in range(3)])


def test_pipeline_refusals():
    x = colour()
    with pytest.raises(ValueError, match="returns a region"):
        fs.run_pipeline(x, "gaussian,otsu", channel_mode="split")
    with pytest.raises(ValueError, match="meant for colour"):
        fs.run_pipeline(x, "rgb1_to_gray,gaussian", channel_mode="split")
    with pytest.raises(ValueError, match="type mismatch at stage 2"):
        fs.run_pipeline(x, "gaussian,vol_gaussian", channel_mode="split")


def test_engine_and_pipeline_objects():
    x = colour()
    e = fs.FullseyeEngine.from_ops("gaussian,sobel_mag")
    want = fs.run_pipeline(x, "gaussian,sobel_mag", channel_mode="split")
    assert same(e.run(x, channel_mode="split"), want)
    p = fs.pipeline("gaussian", "sobel_mag")
    assert same(p.run(x, channel_mode="split"), want)
    with pytest.raises(ValueError, match="trace=False"):
        p.run(x, trace=True, channel_mode="split")
    with pytest.raises(ValueError, match="registry operator"):
        fs.pipeline(lambda v: v).run(x, channel_mode="split")
    m = fs.FullseyeEngine.from_ops("gaussian,otsu,blob_count")
    assert len(m.run(x, channel_mode="split")) == 3


def test_a_saved_pipeline_file_takes_the_mode_with_the_call(tmp_path):
    import engine
    path = tmp_path / "p.json"
    path.write_text('{"fullseye_pipeline": 1, "name": "p", "stages": [{"op": "gaussian"}, {"op": "sobel_mag"}]}', encoding="utf-8")
    x, loaded = colour(), engine.load_pipeline(str(path))
    want = fs.run_pipeline(x, "gaussian,sobel_mag", channel_mode="split")
    assert same(loaded(x, channel_mode="split"), want) and same(loaded.run(x, channel_mode="split"), want)


def cli(cwd, *args):
    """The command in this process: what it prints, its exit code, and the message of a refusal on stderr."""
    out, err = io.StringIO(), io.StringIO()
    with pytest.MonkeyPatch.context() as mp, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        mp.chdir(cwd)
        mp.setattr(sys, "argv", ["fullseye", *args])
        try:
            code = imgevolve.main()
        except SystemExit as e:
            code = e.code
    if isinstance(code, str):
        err.write(code)
        code = 1
    return SimpleNamespace(returncode=code, stdout=out.getvalue(), stderr=err.getvalue())


@pytest.fixture()
def files(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    x = np.uint8(colour() * 255)
    Image.fromarray(x).save(tmp_path / "c.png")
    Image.fromarray(x[..., 0]).save(tmp_path / "g.png")
    Image.fromarray(np.dstack([x, x[..., 0]])).save(tmp_path / "a.png")
    Image.fromarray(np.dstack([x[..., 0], x[..., 1]])).save(tmp_path / "la.png")
    return tmp_path, x, lambda name: np.asarray(Image.open(tmp_path / name))


def test_cli(files):
    d, x, read = files
    f = x / 255.0
    want = np.uint8(np.clip(fs.apply(f, "gaussian", channel_mode="split") * 255, 0, 255))
    assert cli(d, "apply", "gaussian", "c.png", "o.png", "--channel-mode", "split").returncode == 0
    assert np.array_equal(read("o.png"), want)
    assert cli(d, "pipeline", "c.png", "p.png", "--ops", "gaussian", "--channel-mode", "split").returncode == 0
    assert np.array_equal(read("p.png"), want)
    assert cli(d, "run", "gaussian", "c.png", "--out", "r.png", "--channel-mode", "split").returncode == 0
    assert read("r.png").shape == x.shape
    r = cli(d, "apply", "area_frac", "c.png", "n.png", "--channel-mode", "split")
    assert all("%s=" % c in r.stdout for c in "RGB"), r
    r = cli(d, "pipeline", "c.png", "n.png", "--ops", "gaussian,otsu,blob_count", "--channel-mode", "split")
    assert "R=" in r.stdout and "np." not in r.stdout, r
    # a grey file is one channel and keeps the ordinary result
    assert cli(d, "apply", "otsu", "g.png", "g1.png", "--channel-mode", "split").returncode == 0
    assert cli(d, "apply", "otsu", "g.png", "g2.png").returncode == 0
    assert (d / "g1.png").read_bytes() == (d / "g2.png").read_bytes()


@pytest.mark.parametrize("args, text", [
    (("apply", "gaussian", "a.png", "x.png"), "alpha"),
    (("apply", "gaussian", "la.png", "x.png"), "alpha"),
    (("run", "gaussian", "a.png", "--out", "x.png"), "alpha"),
    (("apply", "otsu", "c.png", "x.png"), "returns a region"),
    (("pipeline", "c.png", "x.png", "--ops", "gaussian,otsu"), "returns a region"),
    (("run", "gaussian,otsu", "c.png", "--out", "x.png"), "returns a region"),
    (("run", "gaussian", "c.png", "--out", "x.png", "--stepwise"), "--stepwise"),
    (("run", "gaussian", "c.png", "--out", "x.png", "--to-python"), "--to-python"),
    (("apply", "edges_color", "c.png", "x.png"), "meant for colour"),
    (("apply", "add_image", "c.png", "x.png", "--input2", "c.png"), "one input"),
])
def test_cli_refusals_write_nothing(files, args, text):
    d, _, _ = files
    r = cli(d, *args, "--channel-mode", "split")
    assert r.returncode != 0 and text in r.stderr and "Traceback" not in r.stderr, r.stderr
    assert not (d / "x.png").exists()


def test_validation_record_names_the_mode_only_when_given(monkeypatch):
    seen = []
    monkeypatch.setattr(api, "_validation_enabled", lambda ctx: ctx is not None)

    def record(**kw):
        seen.append(kw["normalized_parameters"])
        if kw.get("prepare"):
            kw["prepare"]()
        return kw["operation"]()

    monkeypatch.setattr(api, "_execute_recorded", record)

    class Ctx:
        class validation_profile:
            seed = 0

    x = colour()
    for mode in (None, "split"):
        fs.apply(x[..., 0] if mode is None else x, "gaussian", execution_context=Ctx, channel_mode=mode)
        fs.run_pipeline(x[..., 0] if mode is None else x, "gaussian", execution_context=Ctx, channel_mode=mode)
    assert ["channel_mode" in p for p in seen] == [False, False, True, True]


def _mcp(op, handle_colour=True, **args):
    server = pytest.importorskip("fullseye.mcp.server")
    store = server.HandleStore()
    x = colour() if handle_colour else colour()[..., 0]
    meta = store.put(x, sort="color" if handle_colour else "image", provenance=[])
    return server, store, x, server._apply({"op": op, "handle": meta["handle"], **args}, server.Catalog.load(), store)


def test_mcp_apply_splits_a_colour_handle_and_says_what_it_costs():
    _, store, x, result = _mcp("sobel_mag", channel_mode="split")
    rec = result["structuredContent"]
    assert rec["out_sort"] == "color" and rec["channel_mode"] == "split"
    assert np.array_equal(store.get(rec["handle"])[1], fs.apply(x, "sobel_mag", channel_mode="split"))
    assert any("ratios between R, G and B are lost" in c for c in rec["cautions"])
    assert "ratios between R, G and B are lost" in result["content"][0]["text"]
    assert "cautions" not in _mcp("gaussian", channel_mode="split")[3]["structuredContent"]


def test_mcp_apply_numbers_and_refusals():
    server, _, x, result = _mcp("area_frac", channel_mode="split")
    assert result["structuredContent"]["value"] == fs.apply(x, "area_frac", channel_mode="split")
    for op, text in (("otsu", "access_channel"), ("edges_sub_pix", "access_channel"), ("edges_color", "meant for colour")):
        with pytest.raises(server.ArgError, match=text):
            _mcp(op, channel_mode="split")
    with pytest.raises(server.ArgError, match="channel_mode='split'"):                   # without it, the error names it
        _mcp("gaussian")
    grey = _mcp("otsu", handle_colour=False, channel_mode="split")[3]["structuredContent"]
    assert grey["out_sort"] == "region"
