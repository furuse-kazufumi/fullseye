"""File and pipeline entry regressions for the entrance audit / 入口監査の回帰試験。"""
import contextlib
import io
import json
import os
import sys
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import engine
import fullseye as fs
import imgevolve
import studio
from fullseye.mcp import Catalog, call_tool, run_stdio_server
from fullseye.mcp.handles import HandleStore


def _cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["fullseye", *map(str, args)])
    return imgevolve.main()


def _call(cat, store, name, **kwargs):
    result = call_tool("fullseye_" + name, kwargs, cat, store)
    assert not result["isError"], result
    return result["structuredContent"]


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load()


@pytest.fixture(params=["opencv", "pillow"])
def codec(request, monkeypatch):
    if request.param == "opencv":
        cv2 = pytest.importorskip("cv2")

        def narrow_path(*args, **kwargs):
            pytest.fail("still-image I/O passed a filename to OpenCV")

        for name in ("imread", "imwrite", "imreadmulti"):
            monkeypatch.setattr(cv2, name, narrow_path)
    else:
        monkeypatch.setitem(sys.modules, "cv2", None)
    return request.param


@pytest.mark.parametrize("folder,stem", [
    ("plain", "検査"), ("検査", "plain"), ("📷", "📁"), ("with spaces", "with spaces"),
])
def test_still_image_entrances(tmp_path, monkeypatch, catalog, codec, folder, stem):
    from acquire import open_framegrabber

    home = tmp_path / folder
    home.mkdir()
    source = home / f"{stem}.png"
    pixels = np.full((8, 8), 64, np.uint8)
    Image.fromarray(pixels).save(source)
    target = home / f"{stem} result.png"
    np.testing.assert_array_equal(fs.read_image(source), pixels / 255)
    fs.write_image(target, fs.read_image(source))
    np.testing.assert_array_equal(np.asarray(Image.open(target)), pixels)

    for route in ("apply", "pipeline", "run"):
        dest = home / f"{stem} {route}.png"
        args = {
            "apply": ["apply", "identity", source, dest],
            "pipeline": ["pipeline", source, dest, "--ops", "identity"],
            "run": ["run", "identity", source, "--out", dest],
        }
        assert _cli(monkeypatch, *args[route]) == 0
        np.testing.assert_array_equal(np.asarray(Image.open(dest)), pixels)

    with open_framegrabber(home, backend="dir") as camera:
        np.testing.assert_array_equal(camera.grab(), pixels / 255)

    store = HandleStore(roots=[str(home)], thumb_dir=str(home))
    loaded = _call(catalog, store, "load_image", path=str(source), vision="none")
    np.testing.assert_array_equal(store.get(loaded["handle"])[1], pixels / 255)

    model = studio.PipelineModel(pixels / 255)
    model.add_stage("identity")
    module = {}
    exec(model.export_standalone(input_path=source), module)
    dest = home / f"{stem} Studio.png"
    assert module["main"]([str(source), str(dest)]) == 0
    np.testing.assert_array_equal(np.asarray(Image.open(dest)), pixels)


def test_unopenable_image_is_not_an_encoding_failure(tmp_path, monkeypatch, codec):
    src = tmp_path / "検査 📷.png"
    Image.fromarray(np.zeros((8, 8), np.uint8)).save(src)
    import builtins

    original = builtins.open

    def locked(path, *args, **kwargs):
        if not isinstance(path, int) and Path(path) == src:
            raise PermissionError("permission denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", locked)
    for command in (("apply", "identity", src, tmp_path / "out.png"),
                    ("pipeline", src, tmp_path / "out.png", "--ops", "identity"),
                    ("run", "identity", src)):
        with pytest.raises(SystemExit, match="permission denied") as refusal:
            _cli(monkeypatch, *command)
        assert "decodable" not in str(refusal.value)


@pytest.mark.parametrize("op", ["access_channel", "rgb1_to_gray"])
def test_color_chain_uses_rgb_for_saved_and_exported_runs(tmp_path, monkeypatch, codec, op):
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    image[:, :4, 0] = 255
    image[:, 4:, 2] = 255
    src = tmp_path / "色 📷.png"
    Image.fromarray(image).save(src)
    model = studio.PipelineModel(image / 255)
    model.add_stage("identity")
    model.add_stage(op, 0)
    expected = model.output()
    if op == "access_channel":
        np.testing.assert_array_equal(expected, image[..., 0] / 255)
    else:
        assert expected[0, 0] > expected[0, -1]
    recipe = tmp_path / "色 📋.json"
    recipe.write_text(json.dumps(model.to_dict()), encoding="utf8")
    np.testing.assert_allclose(engine.load_pipeline(recipe).run_file(src), expected)
    namespace = {}
    exec(model.export_standalone(src), namespace)
    for route in ("export", "run", "stepwise", "pipeline", "apply"):
        out = tmp_path / f"{route}.png"
        if route == "export":
            assert namespace["main"]([str(src), str(out)]) == 0
        elif route in {"run", "stepwise"}:
            flags = ["--stepwise"] if route == "stepwise" else []
            assert _cli(monkeypatch, "run", recipe, src, "--out", out, *flags) == 0
            if flags:
                out = out.with_stem(f"{out.stem}_01")
        elif route == "apply":
            assert _cli(monkeypatch, "apply", op, src, out, "--a", 0) == 0
        else:
            assert _cli(monkeypatch, "pipeline", src, out, "--ops", "identity," + op, "--a", 0) == 0
        np.testing.assert_allclose(np.asarray(Image.open(out)) / 255, expected, atol=1 / 255)


def test_upto_stops_before_the_next_stage(tmp_path, monkeypatch):
    src = tmp_path / "in.png"
    Image.fromarray(np.full((8, 8), 64, np.uint8)).save(src)
    out = tmp_path / "out.png"
    assert _cli(monkeypatch, "run", "identity,invert", src, "--out", out, "--stepwise", "--upto", 0) == 0
    assert not out.with_stem("out_01").exists()
    np.testing.assert_array_equal(np.asarray(Image.open(out.with_stem("out_00"))), 64)
    with pytest.raises(ValueError, match="stage index"):
        _cli(monkeypatch, "run", "identity,invert", src, "--out", out, "--stepwise", "--upto", 2)


def test_scalar_pipeline_prints_its_result(tmp_path, monkeypatch, capsys):
    src = tmp_path / "mask.png"
    image = np.zeros((8, 8), np.uint8)
    image[1:3, 1:3] = image[5:7, 5:7] = 255
    Image.fromarray(image).save(src)
    for args in (("apply", "blob_count", src), ("pipeline", src, "--ops", "blob_count")):
        assert _cli(monkeypatch, *args) == 0
        assert float(capsys.readouterr().out.split("=")[1]) == 2


@pytest.mark.parametrize("route", ["apply", "pipeline"])
def test_legacy_output_reports_loss_and_offers_precise_files(tmp_path, monkeypatch, capsys, codec, route):
    src = tmp_path / "mask.png"
    mask = np.zeros((9, 9), np.uint8)
    mask[2:7, 2:7] = 255
    Image.fromarray(mask).save(src)

    def cmd(op, inp, out, *flags):
        args = ["apply", op, inp, out] if route == "apply" else ["pipeline", inp, out, "--ops", op]
        assert _cli(monkeypatch, *args, "--a", 0, "--b", 0, *flags) == 0
        return capsys.readouterr().err

    tif = tmp_path / "距離 📏.tif"
    with pytest.warns(UserWarning, match=r"9 pixels outside.*clipped"):
        assert cmd("dist_transform_abs", src, tif) == ""
    pixels = np.asarray(Image.open(tif))
    assert (pixels[2, 2], pixels[4, 4]) == (255, 255)
    cmd("dist_transform_abs", src, tif, "--output-depth", "float")
    pixels = np.asarray(Image.open(tif))
    assert pixels.dtype == np.float32 and (pixels[2, 2], pixels[4, 4]) == (1, 3)
    exact = tif.with_suffix(".npy")
    cmd("dist_transform_abs", src, exact)
    np.testing.assert_array_equal(np.load(exact), fs.apply(mask / 255, "dist_transform_abs", 0, 0))

    deep = tmp_path / "deep.png"
    Image.fromarray(np.full((8, 8), 38, np.uint16)).save(deep)
    png = tmp_path / "out.png"
    notice = cmd("identity", deep, png)
    assert notice == ""
    np.testing.assert_array_equal(np.asarray(Image.open(png)), 0)
    cmd("identity", deep, png, "--output-depth", 16)
    np.testing.assert_array_equal(np.asarray(Image.open(png)), 38)


def test_denied_output_is_not_retried(tmp_path, monkeypatch, codec):
    import builtins
    import tempfile

    from formula_report import write_docx

    src = tmp_path / "in.png"
    Image.fromarray(np.full((8, 8), 64, np.uint8)).save(src)
    denied = tmp_path / "読取専用 🔒"
    denied.mkdir()
    attempts = []
    open_fd = os.open
    open_file = builtins.open

    def blocked(path, *args, **kwargs):
        if not isinstance(path, int) and Path(path).parent == denied:
            attempts.append(path)
            raise PermissionError("permission denied")
        return open_fd(path, *args, **kwargs)

    def blocked_file(path, *args, **kwargs):
        if not isinstance(path, int) and Path(path).parent == denied:
            attempts.append(path)
            raise PermissionError("permission denied")
        return open_file(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", blocked)
    monkeypatch.setattr(builtins, "open", blocked_file)
    monkeypatch.setattr(tempfile, "TMP_MAX", 4)
    dest = denied / "out.png"
    for command in (("apply", "identity", src, dest), ("pipeline", src, dest, "--ops", "identity"),
                    ("run", "identity", src, "--out", dest)):
        attempts.clear()
        with pytest.raises(SystemExit, match="permission denied"):
            _cli(monkeypatch, *command)
        assert len(attempts) == 1

    attempts.clear()
    with pytest.raises(PermissionError, match="permission denied"):
        write_docx(str(denied / "報告.docx"), ["x"])
    assert len(attempts) == 1 and list(denied.iterdir()) == []


def test_help_verifies_exact_program_and_refuses_bad_chain():
    from tools.gen_op_figures import canonical_image, verify_program
    from tools.opdocs import _studio_lines, _verified_studio_program

    page = _studio_lines({"dim": "2d", "name": "affine_trans_contour_xld"}, "en")
    source = next(row for row in page if "affine_trans_contour_xld" in row)
    assert verify_program(source, canonical_image())["cs"]
    assert _verified_studio_program("threshold 0.50 0.50\nsk_find_contours 0.50 0.50\ninvert 0.50 0.50") is None


def test_stdio_cancel_between_stages_and_resume(tmp_path, monkeypatch, catalog):
    from fullseye.mcp import server

    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))
    handle = store.put(np.full((8, 8), .25), data_kind="image", provenance=[])["handle"]
    first = threading.Event()
    delivered = threading.Event()
    called = []
    apply = fs.apply

    def track(image, op, *args, **kwargs):
        called.append(op)
        if len(called) == 1:
            first.set()
            assert delivered.wait(30)
        return apply(image, op, *args, **kwargs)

    def request(i, method, **params):
        return {"jsonrpc": "2.0", "id": i, "method": method, "params": params}

    def read(_stream):
        msg = next(messages, None)
        if msg is None:
            return None
        if msg.get("method") == "notifications/cancelled":
            assert first.wait(30)
        if msg.get("method") == "ping":
            delivered.set()
        return msg, server.FRAMING_LINES

    pipeline = dict(name="fullseye_pipeline", arguments=dict(
        handle=handle, stages=[{"op": "invert"}, {"op": "gaussian"}], vision="none"))
    messages = iter([
        request(1, "tools/call", **pipeline),
        {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}},
        request(2, "ping"),
        request(3, "tools/call", name="fullseye_pipeline",
                arguments=dict(handle=handle, stages=[{"op": "identity"}], vision="none")),
    ])
    monkeypatch.setattr(fs, "apply", track)
    monkeypatch.setattr(server, "read_framed", read)
    out = io.BytesIO()
    # The server of its own process; run_stdio_server reads and answers on one thread and cannot be interrupted.
    assert server._serve(server._Inbox(io.BytesIO(), cancellable=True), out, catalog, store) == 0
    cancelled, ping, resumed = [json.loads(row) for row in out.getvalue().splitlines()]
    assert cancelled["error"]["code"] == -32800
    assert ping["result"] == {}
    assert not resumed["result"]["isError"]
    assert called == ["invert", "identity"]

@pytest.mark.parametrize("folder,stem", [
    ("plain", "映像"), ("映像", "plain"), ("🎬", "📁"), ("with spaces", "with spaces"),
])
def test_video_paths_through_available_readers(tmp_path, codec, folder, stem):
    import acquire
    import fullseye_view_video_source as source
    import fullseye_view_video_work as work
    import video

    home = tmp_path / folder
    home.mkdir()
    frame = np.full((16, 16, 3), 64, np.uint8)
    path = home / (stem + (".avi" if codec == "opencv" else ".gif"))
    starts = np.asarray([0.0, 0.2, 0.4, 0.6])
    frames = [frame, frame + 16, frame + 32]
    work.write_moving(str(path), ((n, image, 0, 255) for n, image in enumerate(frames)), starts)
    mode = "video" if codec == "opencv" else "moving"
    ascii_copy = tmp_path / ("control" + path.suffix)
    ascii_copy.write_bytes(path.read_bytes())
    active = source.open_source({"sort": mode, "path": str(path)})
    control = source.open_source({"sort": mode, "path": str(ascii_copy)})
    try:
        for n in range(3):
            np.testing.assert_array_equal(active.read(n), control.read(n))
    finally:
        active.close()
        control.close()
    got = video.read_frames(str(path), gray=False, dtype="uint8")
    want = video.read_frames(str(ascii_copy), gray=False, dtype="uint8")
    np.testing.assert_array_equal(got, want)
    np.testing.assert_allclose(got, frames, atol=3 if codec == "opencv" else 0)
    if codec == "opencv":
        with acquire.open_framegrabber(path, backend="opencv", gray=False) as cam:
            np.testing.assert_allclose(cam.grab(), frame / 255, atol=3 / 255)
    guarded = source.open_source({"sort": mode, "path": str(path), "strict": True})
    try:
        np.testing.assert_allclose(guarded.read(0), frames[0], atol=3 if codec == "opencv" else 0)
    finally:
        guarded.close()


def test_deep_colour_tiff_pages_keep_values_on_unicode_paths(tmp_path, codec):
    import fullseye_view_video_source as source

    tifffile = pytest.importorskip("tifffile")
    home = tmp_path / "映像 📷"
    home.mkdir()
    path = home / "連番 16.tif"
    image = np.zeros((8, 8, 3), np.uint16)
    image[...] = (38, 1107, 40961)
    with tifffile.TiffWriter(path) as out:
        out.write(image, photometric="rgb")
        out.write(image + 1, photometric="rgb")
    reader = source.PillowReader(str(path), rate=1)
    try:
        np.testing.assert_array_equal(reader.read(0), image)
        np.testing.assert_array_equal(reader.read(1), image + 1)
    finally:
        reader.close()


@pytest.mark.parametrize("folder,stem", [
    ("plain", "報告"), ("報告", "plain"), ("📋", "📝"), ("with spaces", "with spaces"),
])
def test_report_unicode_paths(tmp_path, codec, folder, stem):
    import zipfile

    from formula_report import write_docx

    home = tmp_path / folder
    home.mkdir()
    dest = home / f"{stem}.docx"
    write_docx(str(dest), ["x"])
    with zipfile.ZipFile(dest) as report:
        assert b">x<" in report.read("word/document.xml")


@pytest.mark.parametrize("folder,stem", [
    ("plain", "模型"), ("模型", "plain"), ("📦", "🔬"), ("with spaces", "with spaces"),
])
def test_model_backend_receives_python_opened_weights(tmp_path, monkeypatch, codec, folder, stem):
    from types import SimpleNamespace

    import backends_dl

    home = tmp_path / folder
    home.mkdir()
    model = home / f"{stem}.pt"
    model.write_bytes(b"test weights")

    def load(stream, *, map_location):
        assert map_location == "cpu"
        assert stream.read() == b"test weights"
        return SimpleNamespace(eval=lambda: None)

    monkeypatch.setenv("IMGEVOLVE_MODEL_DIR", str(home))
    monkeypatch.setattr(backends_dl, "_has", lambda name: True)
    monkeypatch.setattr(backends_dl, "_torch", lambda: {
        "torch": SimpleNamespace(jit=SimpleNamespace(load=load)), "dev": "cpu",
    })
    built = backends_dl.build(lambda *item: item, "image", "region", "feature", "contour", None, None)
    assert f"dl_{stem}" in [item[0] for item in built]


def test_studio_opens_and_saves_a_unicode_file(tmp_path, monkeypatch, codec):
    from PySide6 import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    home = tmp_path / "検査 📷"
    home.mkdir()
    source, target = home / "入力 画像.png", home / "出力 画像.png"
    pixels = np.full((8, 8), 64, np.uint8)
    Image.fromarray(pixels).save(source)
    win, model = studio.build_window()
    try:
        assert win._load_image_path(str(source))
        app.processEvents()
        np.testing.assert_array_equal(model.image, pixels / 255)
        monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **kw: (str(target), ""))
        win._actions["save_result"].trigger()
        np.testing.assert_array_equal(np.asarray(Image.open(target)), pixels)
    finally:
        win.close_guard = lambda: True
        win.quiesce()
        win.close()
