"""Regression tests for public entrance diagnostics / 公開入口の診断の回帰テスト。"""

import warnings

import numpy as np
import pytest

import fullseye as fs


@pytest.mark.parametrize("name", ["write_image", "save", "save_ply", "write_points", "write_pfm",
                                 "save16", "write_volume", "write_envi", "write_wav", "write_video"])
def test_swapped_public_writer_names_the_called_function(name):
    with pytest.raises((TypeError, ValueError), match=rf"{name}.*arguments look swapped.*{name}\("):
        getattr(fs, name)(np.zeros((4, 4)), "x.png")


@pytest.mark.parametrize("wrong, description", [
    (np.full((64, 64), 12345, dtype=np.int32), r"ndarray.*\(64, 64\).*int32"),
    ([12345] * 64, r"list"),
    ({"private": 12345}, r"dict"),
])
def test_read_image_reports_metadata_without_values(wrong, description):
    with pytest.raises(TypeError, match=rf"read_image.*{description}") as error:
        fs.read_image(wrong)
    assert "12345" not in str(error.value)
    assert "private" not in str(error.value)


def test_write_image_expects_array_as_second_argument():
    with pytest.raises((TypeError, ValueError), match="write_image.*expected.*image array.*str"):
        fs.write_image("x.png", "y.png")


def test_namespace_hint_has_separate_reachable_calls():
    with pytest.raises(AttributeError) as error:
        _ = fs.op.sobel3x
    message = str(error.value)
    assert "fullseye.ledger.sobel3d(" in message
    assert "fullseye.op.sobel3d(" not in message
    with pytest.raises(AttributeError, match=r"did you mean fullseye.op.gauss_filter\("):
        _ = fs.op.gauss_filtr


def test_display_loss_only_reported_once(tmp_path, monkeypatch, capsys):
    import imgevolve

    monkeypatch.chdir(tmp_path)
    image = np.full((4, 4), 0.5, dtype=np.float32)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        imgevolve._imwrite("gray.png", image)
        image[0, 0] = np.nextafter(np.float32(1), np.float32(2))
        imgevolve._imwrite("ulp.png", image)
        assert not seen
        assert capsys.readouterr().err == ""
        image[0, 0] = 2
        imgevolve._imwrite("clip.png", image)
    assert len(seen) == 1
    assert "1 pixel" in str(seen[0].message)
    assert capsys.readouterr().err == ""

@pytest.mark.parametrize("call", [
    lambda: fs.save_ply(np.zeros((4, 3)), "x.ply"),
    lambda: fs.write_mesh(np.zeros((4, 3)), "x.obj", [[0, 1, 2]]),
    lambda: fs.cloud_write("x.npz", np.zeros((4, 3))),
    lambda: fs.save_json("x.json", "image", np.zeros((4, 4))),
    lambda: fs.save_xlsx_report("x.xlsx", [("result", np.ones((4, 4)), "image")]),
    lambda: fs.write_viewer("x.html", {"tabs": []}),
])
def test_swapped_structured_writes_stop_before_format_validation(call):
    with pytest.raises((TypeError, ValueError), match="arguments look swapped"):
        call()


@pytest.mark.parametrize("codec", ["opencv", "pillow"])
@pytest.mark.parametrize("command", ["apply", "pipeline", "run"])
def test_cli_exact_outputs_preserve_float_tiff_samples(tmp_path, monkeypatch, codec, command):
    import sys

    import imgevolve
    import imgio

    tifffile = pytest.importorskip("tifffile")
    if codec == "pillow":
        monkeypatch.setattr(imgio, "_cv2", lambda: None)
    else:
        pytest.importorskip("cv2")
    source = tmp_path / "source.tiff"
    image = np.tile(np.array([-.02, .5, 1.15, 46.765], np.float32), (5, 1))
    tifffile.imwrite(source, image)
    for output, flags in (("output.npy", []), ("output.tiff", ["--output-depth", "float"])):
        output = tmp_path / output
        if command == "apply":
            argv = [command, "identity", str(source), str(output)]
        elif command == "pipeline":
            argv = [command, str(source), str(output), "--ops", "identity"]
        else:
            argv = [command, "identity", str(source), "--out", str(output)]
        monkeypatch.setattr(sys, "argv", ["fullseye", *argv, *flags])
        assert imgevolve.main() == 0
        actual = np.load(output) if output.suffix == ".npy" else tifffile.imread(output)
        np.testing.assert_array_equal(actual, image)


def test_dark_and_label_rasters_get_no_advice_about_their_scale(tmp_path):
    """Reading is silent; the first call of an operator names the divisor once, as in 1.4.2. / 読むだけなら無言、op は初回だけ。"""
    from PIL import Image

    dark = np.tile(np.arange(175, 240, dtype=np.uint16), (12, 1))
    labels = np.tile(np.array([0, 1, 2, 4095], np.uint16), (12, 1))
    for stem, raw in (("dark", dark), ("labels", labels)):
        fs.clear_fallbacks(reset_warnings=True)
        path = tmp_path / f"{stem}.png"
        Image.fromarray(raw).save(path)
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            np.testing.assert_array_equal(fs.read_image(path), raw / 65535.0)
            assert not seen
            for _ in range(3):
                np.testing.assert_array_equal(fs.apply(raw, "gauss_filter"), fs.apply(raw / 65535.0, "gauss_filter"))
        assert len(seen) == 1 and "/65535" in str(seen[0].message) and "full scale" not in str(seen[0].message)


def test_generic_gif_reports_clipping_once(tmp_path):
    from imgio import ImageSaveWarning

    path = tmp_path / "loss.gif"
    frame = np.tile(np.array([-.02, .5, 1.15], np.float32), (4, 1))
    with pytest.warns(ImageSaveWarning, match=r"write_video: clipped samples outside.* in 2 of 2 frames") as seen:
        fs.write_video(path, [frame, frame], fps=10)
    assert len(seen) == 1
    expected = np.tile(np.array([0, 128, 255], np.uint8), (2, 4, 1))
    np.testing.assert_array_equal(fs.read_frames(path, dtype="uint8"), expected)


def test_tiled_cancellation_preserves_existing_output(tmp_path, monkeypatch):
    from threading import Event

    import tiled
    from fullseye.mcp import server
    from fullseye.mcp.handles import HandleStore

    source, output = tmp_path / "source.npy", tmp_path / "output.npy"
    image = np.arange(64, dtype=np.float64).reshape(8, 8) / 64
    np.save(source, image)
    np.save(output, np.ones_like(image))
    original = output.read_bytes()
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))
    store.saved.add(server.os.path.normcase(str(output)))
    cancellation = Event()
    finish = tiled._Output.finish

    def finish_after_cancellation(self, before_publish=None):
        cancellation.set()
        finish(self, before_publish)

    token = server._CANCELLATION.set(cancellation)
    args = {"path": str(source), "out": str(output), "stages": [{"op": "identity"}]}
    try:
        with monkeypatch.context() as patch:
            patch.setattr(tiled._Output, "finish", finish_after_cancellation)
            with pytest.raises(server.ProtocolRequestError, match="Request cancelled") as error:
                server._run_tiled(args, store)
        assert error.value.code == -32800
        assert output.read_bytes() == original
        assert set(tmp_path.iterdir()) == {source, output}
        cancellation.clear()
        server._run_tiled(args, store)
        np.testing.assert_array_equal(np.load(output), image)
    finally:
        server._CANCELLATION.reset(token)


def test_standard_dependency_hint_names_the_package(monkeypatch):
    import importlib.util

    import api

    monkeypatch.setattr(api, "_shipped_index", lambda: {
        "sk_example": {"module": "backends", "tier": "registry", "requires": ["skimage"]}
    })
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    message = api._explain_unregistered("sk_example")
    assert "pip install scikit-image" in message
    assert "fullseye[skimage]" not in message


def test_windows_ambiguous_output_does_not_replace_existing_file(tmp_path):
    import os

    from fullseye.mcp import server
    from fullseye.mcp.handles import HandleStore

    if os.name != "nt":
        pytest.skip("Win32 drops trailing dots from file names")
    target = tmp_path / "output.png"
    image = np.zeros((4, 4), dtype=np.uint8)
    fs.write_image(target, image)
    expected = target.read_bytes()
    alias = str(target) + "."
    with pytest.raises(ValueError, match="trailing dot or space"):
        fs.write_image(alias, np.full_like(image, 255))
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))
    store.saved.add(os.path.normcase(str(target)))
    with pytest.raises(server.ArgError, match="trailing dot or space"):
        server._save_path(alias, store)
    assert target.read_bytes() == expected
