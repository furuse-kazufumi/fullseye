"""公開ヘルプの選択肢と通知を入口ごとに検証する。 / Exercise public choices and notices at their entrances."""

import json
import sys
import warnings

import numpy as np
import pytest

import backend_safe
import fullseye as fs
import imgevolve
import imgio
import operator_options
from engine import load_pipeline
from fullseye.mcp import Catalog, call_tool
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.server import ArgError
from studio import PipelineModel


_MASK = np.eye(4)
_IMAGE = np.arange(25, dtype=np.float64).reshape(5, 5) / 255
_COLOUR = np.eye(3)[None, :, :].repeat(3, axis=0)
_RAIL = np.array([[7.0, 8.0], [1.0, 7.0]])
_CASES = {
    **{name: (_IMAGE, "image", {"border": "constant"}, None) for name in operator_options.SMOOTHING},
    **{name: (_COLOUR, "color", {"method": "custom", "weights": [.5, .25, .25]}, None)
       for name in operator_options.COLOUR},
    **{name: (_MASK, "region", {"check_connectivity": True}, "4-connected count is 4, 8-connected count is 1")
       for name in backend_safe._COUNT_OPS},
    "blob_label": (_MASK, "region", {"connectivity": 4, "check_connectivity": True}, "4-connected count is 4"),
    "gray_features": (_RAIL, "image", {"full_scale": 7}, "lower bound"),
    "area_center_gray": (_RAIL, "image", {"full_scale": 7}, "lower bound"),
    "object_table": (np.array([[7, 7], [4, 4]]), "labels2d",
                     {"full_scale": 7, "features": "gray", "image": _RAIL.tolist()}, "lower bound"),
}


@pytest.fixture(autouse=True)
def _fresh_picture_warnings(monkeypatch):
    from fullseye import misfit

    monkeypatch.setattr(misfit, "_PICTURES", {})


def _same(actual, expected):
    if isinstance(expected, dict):
        for key, val in expected.items():
            _same(actual[key], val)
    elif isinstance(expected, np.ndarray) or isinstance(expected, list):
        np.testing.assert_array_equal(actual, expected)
    else:
        assert actual == expected


def _ground_truth(name, value, sort, params):
    if "border" in params:
        direct = fs.find_op(name).fn
        expected = direct(value, .5, .5, **params)
        assert np.max(np.abs(expected - direct(value, .5, .5))) > 0
        return expected
    if sort == "color":
        expected = np.array([[.5, .25, .25]] * len(value))
        _same(fs.op[name](value, **params), expected)
        return expected
    if name == "blob_label":
        return np.diag(np.arange(1, len(value) + 1))
    if sort == "region":
        return 1.0
    if name == "gray_features":
        return {"mean": 5.75, "area": 4.0}
    if name == "area_center_gray":
        return {"area": 23.0, "row": 8 / 23, "column": 15 / 23}
    return {"label": [4, 7], "mean_gray": [4.0, 7.5], "sum_gray": [8.0, 15.0]}


def _mcp(tool, request, store):
    result = call_tool(tool, {**request, "vision": "none"}, Catalog.load(), store)
    assert not result.get("isError"), result
    return result["structuredContent"]


@pytest.mark.parametrize("name", sorted(_CASES))
def test_documented_choices_across_public_entrances(name, tmp_path, monkeypatch, capsys):
    value, sort, params, wanted = _CASES[name]
    if fs.find_op(name) is None:
        pytest.skip("optional operator unavailable")
    assert operator_options.schema(name).keys() <= params.keys()
    stage = {"op": name, "params": params}
    recipe = {"stages": [stage]}
    recipe_path = tmp_path / "recipe.json"
    recipe_path.write_text(json.dumps(recipe), encoding="utf-8")
    path = tmp_path / ("input.npy" if name in operator_options.MEASUREMENT else "input.png")
    if path.suffix == ".npy":
        np.save(path, value, allow_pickle=False)
    else:
        imgio.save(path, value)
    model = PipelineModel()
    model.image = value
    model.load_dict(recipe)
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=None)
    handle = store.put(value, data_kind=sort, provenance=[])["handle"]
    mcp_params = dict(params)
    if name == "object_table":
        image = store.put(_RAIL, data_kind="image", provenance=[])["handle"]
        mcp_params["image"] = {"ref": image}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", backend_safe.FullseyeFallbackWarning)
        expected = _ground_truth(name, value, sort, params)
        for run in (
            lambda: fs.apply(value, name, params=params),
            lambda: fs.run_pipeline(value, [stage]),
            lambda: load_pipeline(recipe_path).run(value),
            lambda: fs.ledger[name](value, **params) if name in operator_options.LEDGER else fs.op[name](value, **params),
        ):
            mark = backend_safe.advice_mark()
            _same(run(), expected)
            if wanted:
                assert wanted in " ".join(event["notice"]["en"] for event in backend_safe.advice_since(mark))
        _same(model.output(), expected)
        assert model.to_dict()["stages"][0]["params"] == params
        if wanted:
            assert wanted in " ".join(model.stage_notices(0))
        for tool, request in (
            ("fullseye_apply", {"op": name, "handle": handle, "params": mcp_params}),
            ("fullseye_pipeline", {"handle": handle, "stages": [{"op": name, "params": mcp_params}]}),
        ):
            payload = _mcp(tool, request, store)
            rec = payload["stages"][0] if "stages" in payload else payload
            result_handle = rec.get("handle") or rec.get("value_handle")
            result = store.get(result_handle)[1] if result_handle else rec["value"]
            _same(result, expected)
            if wanted:
                assert any(wanted in event["notice"]["en"] for event in rec["advice"])
        if name in operator_options.MEASUREMENT:
            out = tmp_path / "output.json"
        elif name == "blob_label":
            out = tmp_path / "output.npy"
        else:
            out = tmp_path / "output.png"
        written = []
        monkeypatch.setattr(imgevolve, "_imwrite", lambda _, result, *more, **options: written.append(result))
        args = [name, str(path), str(out), "--params", json.dumps(params)]
        monkeypatch.setattr(sys, "argv", ["fullseye", "apply", *args])
        backend_safe.clear_fallbacks(reset_warnings=True)
        with warnings.catch_warnings(record=True) as notes:
            warnings.simplefilter("always", backend_safe.FullseyeFallbackWarning)
            assert imgevolve.main() == 0
        if wanted:
            assert any(wanted in str(note.message) for note in notes)
        if out.suffix == ".npy":
            _same(np.load(out, allow_pickle=False), expected)
        elif out.suffix == ".json":
            _same(json.loads(out.read_text(encoding="utf-8")), expected)
        elif sort == "region":
            assert capsys.readouterr().out.endswith("= 1.0\n")
        else:
            _same(written[0], expected)


def test_file_sample_units_and_repeated_notices(tmp_path):
    from PIL import Image

    store = HandleStore(roots=[str(tmp_path)], thumb_dir=None)
    for i, (dtype, scale, measured) in enumerate(
        [(np.uint8, 255, 255), (np.uint16, 65535, 65535), (np.uint16, 65535, 4095)]
    ):
        path = tmp_path / f"sensor{i}.png"
        Image.fromarray(np.full((4, 4), measured, dtype)).save(path)
        file = _mcp("fullseye_load_image", {"path": str(path)}, store)
        assert file["sample_info"]["dtype"] == np.dtype(dtype).name
        assert file["sample_info"]["full_scale"] == scale
        handle = file["handle"]
        params = {} if measured == scale else {"full_scale": measured}
        for _ in range(2):
            result = _mcp("fullseye_apply", {"op": "gray_features", "handle": handle, "params": params}, store)
            stage = result["stages"][0]
            assert any("lower bound" in e["notice"]["en"] for e in stage["advice"])
            table = store.get(stage["value_handle"])[1]
            assert table["mean"] == measured / scale
        result = _mcp("fullseye_pipeline", {"handle": handle, "stages": [
            {"op": "show_image"}, {"op": "gray_features", "params": params},
        ]}, store)
        shown, measured_stage = result["stages"]
        assert shown["handle"] == handle
        assert any("lower bound" in e["notice"]["en"] for e in measured_stage["advice"])


def test_quiet_ordinary_images_and_bounded_repetition():
    rng = np.random.default_rng(133)
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always", backend_safe.FullseyeFallbackWarning)
        for _ in range(200):
            image = rng.integers(16, 240, (32, 32), dtype=np.uint8)
            mask = np.zeros_like(image, dtype=bool)
            x, y = rng.integers(0, 20, size=2)
            mask[x:x + 10, y:y + 10] = True
            labels = fs.blob_label(mask, check_connectivity=True)
            assert labels.max() == 1
            fs.object_table(labels, image, "gray")
            fs.gray_features(image, mask)
            fs.area_center_gray(image, mask)
            fs.apply(np.repeat((image / 255)[..., None], 3, axis=2), "rgb1_to_gray")
            fs.apply(image / 255, "mean_image")
        assert not notes
        for _ in range(100):
            fs.blob_label(_MASK, check_connectivity=True)
        assert 1 <= len(notes) <= 3
        notes.clear()
        for n in (2, 3, 5):
            fs.blob_label(np.eye(n), check_connectivity=True)
        assert len(notes) == 3


def test_mcp_rejects_mistyped_choices_and_reports_defaults():
    store = HandleStore(roots=[], thumb_dir=None)
    h = store.put(_IMAGE, data_kind="image", provenance=[])["handle"]
    with pytest.raises(ArgError) as rejected:
        call_tool("fullseye_apply", {"handle": h, "op": "mean_image", "params": {"border": "wrong"}},
                  Catalog.load(), store)
    pipeline = call_tool("fullseye_pipeline", {"handle": h, "vision": "none", "stages": [
        {"op": "mean_image", "params": {"border": "wrong"}},
    ]}, Catalog.load(), store)
    assert pipeline.get("isError")
    for result in (rejected.value, pipeline):
        assert all(mode in str(result) for mode in ("constant", "nearest", "reflect", "mirror", "wrap"))
    assert _mcp("fullseye_apply", {"handle": h, "op": "mean_image", "b": .9},
                store)["choices"] == {"border": "reflect"}
    if fs.find_op("cv_gaussian") is not None:
        assert _mcp("fullseye_apply", {"handle": h, "op": "cv_gaussian", "b": .9},
                    store)["choices"] == {"border": "mirror"}


def test_public_help_and_mcp_graph_advertise_the_same_choices():
    from fullseye.opsearch import _graph

    edges = {row["op"]: row for row in _graph()["edges"]}
    for name, (_, _, params, _) in _CASES.items():
        if fs.find_op(name) is None:
            continue
        edge = edges[name]
        assert edge["verified_executable"], name
        published = {row["name"] for row in edge["parameter_schema"]}
        assert operator_options.schema(name).keys() <= published <= params.keys() | {
            "image", "region", "features", "spacing", "only", "sort", "pattern"}


def test_studio_program_and_worker_keep_the_measurement_record():
    from studio import _run_snapshot, _run_worker_class, parse_hdev_program_lines, report_snapshot
    from threading import Event

    QtCore = pytest.importorskip("PySide6.QtCore")
    model = PipelineModel()
    text = '{"op":"blob_label","params":{"check_connectivity":true}}'
    stages, errors, _ = parse_hdev_program_lines(text, {"blob_label"})
    assert not errors
    model.stages = stages
    for n in (3, 5):
        model.image = np.eye(n)
        snapshot = _run_snapshot(model, n)
        worker = _run_worker_class(QtCore)(snapshot, Event())
        finished = []
        worker.finished.connect(lambda *args: finished.append(args))
        worker.run()
        _, i, value, error, ms = finished[0]
        assert error is None
        assert model._apply_worker_result(snapshot, i, value, ms)
        row = report_snapshot(model)["stages"][0]
        assert row["choices"]["check_connectivity"] is True
        assert f"4-connected count is {n}, 8-connected count is 1" in row["notices"][0]


def test_gray_features_preserves_signed_values_and_rejects_a_wrong_region():
    image = np.array([[-8, -4], [2, 8]], dtype=np.int16)
    selected = np.array([[True, True], [False, False]])
    result = fs.apply(image, "gray_features", params={"region": selected})
    assert result["mean"] == -6.0
    assert result["min"] == -8.0
    with pytest.raises(ValueError, match="region shape"):
        fs.gray_features(image, region=np.ones((2, 1), bool))


def test_cli_pipeline_and_saved_recipe_forward_border(tmp_path, monkeypatch):
    path = tmp_path / "edge.png"
    out = tmp_path / "edge-out.png"
    imgio.save(path, _IMAGE)
    image = imgio.load(path)
    wanted = fs.apply(image, "mean_image", border="mirror")
    written = []
    monkeypatch.setattr(imgevolve, "_imwrite", lambda _, value, *more, **options: written.append(value))
    cli = ["fullseye", "pipeline", str(path), str(out), "--ops", "mean_image",
           "--params", '{"mean_image":{"border":"mirror"}}']
    monkeypatch.setattr(sys, "argv", cli)
    assert imgevolve.main() == 0
    _same(written[0], wanted)
    recipe = tmp_path / "edge.json"
    recipe.write_text('{"stages":[{"op":"mean_image","params":{"border":"mirror"}}]}', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["fullseye", "run", str(recipe), str(path), "--out", str(out)])
    assert imgevolve.main() == 0
    np.testing.assert_allclose(imgio.load(out), wanted, atol=.5 / 255, rtol=0)


def test_large_strided_mask_checks_every_sample_before_coercion():
    from api import _needs_binarise

    pixels = np.full((512, 512), .2)[:, ::2]
    pixels[:256] = .8
    assert not _needs_binarise(pixels)
    pixels[-1, -1] = .6
    assert _needs_binarise(pixels)


@pytest.mark.parametrize("features", ["gray", "basic gray", "mean_gray contrast_gray",
                                      ["contrast_gray", "mean_gray"], "all", "contrast_gray", "mean_gray"])
def test_object_table_reports_each_clipped_part_once(features):
    labels = np.array([[0, 7, 7, 0, 4, 4, 0], [0, 7, 7, 0, 4, 4, 0]])
    image = np.array([[3, 255, 3, 3, 255, 255, 3], [3, 3, 3, 3, 3, 3, 3]], np.uint8)
    mark = backend_safe.advice_mark()
    result = fs.object_table(labels, image, features)
    assert result["saturation"] == [
        {"label": 4, "pixels": 4, "at_full_scale": 2, "above_full_scale": 0, "clipped": True},
        {"label": 7, "pixels": 4, "at_full_scale": 1, "above_full_scale": 0, "clipped": True},
    ]
    notices = [event["notice"]["en"] for event in backend_safe.advice_since(mark) if event.get("notice")]
    assert len(notices) == 1
    assert "3 of 8 selected pixels across 2 part(s)" in notices[0]
    assert notices[0] in result["notes"]


@pytest.mark.parametrize("dtype,level,params,storage_max", [
    (np.uint8, 255, {}, 255),
    (np.uint8, 255, {"full_scale": 255}, 255),
    (np.uint16, 4095, {"full_scale": 4095}, 65535),
])
def test_file_sample_units_in_saved_recipe_and_studio(dtype, level, params, storage_max,
                                                      tmp_path, monkeypatch):
    from threading import Event

    from PIL import Image
    from studio import StageCache, _run_snapshot, _run_worker_class, build_window

    qtcore = pytest.importorskip("PySide6.QtCore")
    qtwidgets = pytest.importorskip("PySide6.QtWidgets")
    app = qtwidgets.QApplication.instance() or qtwidgets.QApplication([])
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    image_path = tmp_path / "sensor.png"
    Image.fromarray(np.full((4, 4), level, dtype)).save(image_path)
    stage = {"op": "gray_features", "params": params}
    recipe_path = tmp_path / "sensor.json"
    recipe_path.write_text(json.dumps({"stages": [stage]}), encoding="utf-8")
    recipe = load_pipeline(recipe_path)
    image = fs.read_image(image_path)
    assert type(image) is np.ndarray
    np.testing.assert_array_equal(image, np.full((4, 4), level / storage_max))
    cache = StageCache()
    assert recipe.run_cached(image.copy(), cache)["mean"] == level / storage_max
    for run in (lambda: recipe.run(image), lambda: recipe.run_file(image_path),
                lambda: recipe.run_cached(image, cache)):
        mark = backend_safe.advice_mark()
        assert run()["mean"] == level / storage_max
        told = " ".join(event["notice"]["en"] for event in backend_safe.advice_since(mark))
        assert f"16 of 16 selected pixels (2% or more) are at full scale {level}" in told

    model = PipelineModel()
    win, _ = build_window(model)
    try:
        assert win._load_image_path(str(image_path))
        model.load_dict({"stages": [{"op": "invert", "bypass": True}, stage]})
        assert model.output()["mean"] == level / storage_max
        assert str(level) in " ".join(model.stage_notices(1))
        model.stages = model.stages
        model.result_upto(0)
        snapshot = _run_snapshot(model, 1)
        worker = _run_worker_class(qtcore)(snapshot, Event())
        finished = []
        worker.finished.connect(lambda *args: finished.append(args))
        worker.run()
        _, i, value, error, ms = finished[-1]
        assert error is None
        assert model._apply_worker_result(snapshot, i, value, ms)
        assert value["mean"] == level / storage_max
        assert str(level) in " ".join(model.stage_notices(1))
        model.image = model.image.copy()
        assert model.output()["mean"] == level / storage_max
        assert not model.stage_notices(1)
    finally:
        win.close()
        app.processEvents()


@pytest.mark.parametrize("tool", ["fullseye_apply", "fullseye_pipeline"])
@pytest.mark.parametrize("heights,check,expected,notice", [
    ((1, 1), {}, (2, 1), False),
    ((1, 1), {"check_connectivity": True}, (2, 1), True),
    ((4, 5), {}, (2, 1), False),
    ((4, 4), {}, (2, 1), True),
    ((5, 5), {}, (2, 1), True),
    ((5, 5), {"check_connectivity": False}, None, False),
    ((5, 0), {}, (1, 1), False),
])
def test_mcp_count_obj_corner_contact(tool, heights, check, expected, notice):
    mask = np.zeros((10, 10), dtype=bool)
    first, second = heights
    mask[:first, :4] = True
    mask[first:first + second, 4:8] = True
    store = HandleStore(roots=[], thumb_dir=None)
    handle = store.put(mask, data_kind="region", provenance=[])["handle"]
    stage = {"op": "count_obj", "params": check}
    request = stage if tool == "fullseye_apply" else {"stages": [stage]}
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always", backend_safe.FullseyeFallbackWarning)
        payload = _mcp(tool, {**request, "handle": handle}, store)
    record = payload["stages"][0] if "stages" in payload else payload
    value = record["value"] if tool == "fullseye_apply" else store.get(record["value_handle"])[1]
    assert value == 1.0
    assert record.get("connectivity") == (None if expected is None else dict(zip(("count4", "count8"), expected)))
    assert any("4-connected count" in str(note.message) for note in notes) == notice
    assert any("4-connected count" in event["notice"]["en"]
               for event in record.get("advice", ()) if event.get("notice")) == notice


def test_help_points_to_recorded_grey_and_border_choices():
    for name in ("count_obj", "threshold", "mean_box", "mean_box_wh", "mean_image"):
        op = fs.find_op(name)
        doc = op.doc or op.fn.__doc__
        assert "record" in doc and "warning" in doc
        assert "grey formula" in doc and "border rule" in doc


@pytest.mark.parametrize("name", ["gray_features", "area_center_gray", "object_table"])
@pytest.mark.parametrize("dtype, top, declared", [
    (np.uint8, 255, None), (np.uint8, 255, 255), (np.uint16, 65535, None), (np.uint16, 65535, 65535), (np.uint16, 4095, 4095)])
def test_two_percent_at_the_top_is_told_whether_or_not_the_scale_is_written(name, dtype, top, declared):
    """24 of 1200 pixels are told, 23 are not; the declared scale may be the limit of the type. / 上限を書いても書かなくても同じ。"""
    import warnings

    import fullseye

    region = np.zeros((40, 48), bool)
    region[5:35, 4:44] = True
    options = {} if declared is None else {"full_scale": declared}

    def told(hits):
        picture = np.full(region.shape, top // 2, dtype)
        picture[6, 4:4 + hits] = top
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            if name == "object_table":
                fullseye.object_table(region.astype(int), picture, features="gray", **options)
            else:
                getattr(fullseye, name)(picture, region, **options)
        return [str(w.message) for w in seen if "2% or more" in str(w.message)]

    fullseye.clear_fallbacks(reset_warnings=True)
    try:
        assert told(23) == []
        first = told(24)
        assert len(first) == 1 and "24 of 1200" in first[0] and "full scale %d" % top in first[0]
        assert told(24) == []                                 # once for the same picture
        assert len(told(25)) == 1
    finally:
        fullseye.clear_fallbacks(reset_warnings=True)
