# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Inputs that give a quiet wrong answer are named, and the console answers in one line. No result is changed by any of it."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import backend_safe
import engine
import fullseye
import fullseye_view
import imgevolve
import imgio


@pytest.fixture(autouse=True)
def _again():
    backend_safe.clear_fallbacks(reset_warnings=True)
    yield
    backend_safe.clear_fallbacks(reset_warnings=True)


def command(*args):
    """The command line in this process."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("sys.argv", ["fullseye", *args])
        return imgevolve.main()


def heard(call):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        value = call()
    return value, " ".join(str(w.message) for w in seen)


GREY = np.random.default_rng(0).random((64, 64))
P255 = np.round(GREY * 255)


@pytest.mark.parametrize("call", [
    lambda: fullseye.apply(P255, "otsu"), lambda: fullseye.apply(P255, "gaussian", on_error="raise"),
    lambda: fullseye.run_pipeline(P255, ["gaussian", "otsu"]), lambda: fullseye.apply([P255, P255], "abs_diff_image"),
    lambda: engine.FullseyeEngine.from_ops("gaussian,otsu").run(P255),
    lambda: fullseye.overlay_mask(P255, P255 > 9),
    lambda: fullseye.annotate_markers(P255, [(30, 30)]), lambda: fullseye.arrow(P255, (5, 5), (40, 40))])
def test_a_picture_of_0_to_255_is_named_with_the_remedy(call):
    assert "image / 255" in heard(call)[1]


def test_the_values_are_not_rescaled():
    assert np.max(heard(lambda: fullseye.apply(P255, "gaussian"))[0]) > 100


@pytest.mark.parametrize("picture", [GREY, GREY * 1.5, GREY * 5, P255 - 3, GREY * 40])
def test_other_pictures_are_left_alone(picture):
    assert "255" not in heard(lambda: fullseye.apply(picture, "gaussian"))[1]


def _labels():
    labels = np.zeros((60, 60))
    for i in range(9):
        labels[5 + 20 * (i // 3):15 + 20 * (i // 3), 5 + 20 * (i % 3):15 + 20 * (i % 3)] = (i + 1) / 9
    return labels


def test_a_label_picture_read_as_a_mask_is_named(tmp_path, capfd):
    value, said = heard(lambda: fullseye.apply(_labels(), "blob_count"))
    assert float(value) == 5.0 and "label picture" in said and "labels > 0" in said
    path = tmp_path / "id.png"
    imgio.save(str(path), _labels())
    _, said = heard(lambda: command("apply", "blob_count", str(path)))
    assert "id.png" in said and "label picture" in said


def test_a_label_picture_taken_from_a_window_is_named(monkeypatch):
    monkeypatch.setattr(fullseye_view, "window_data", lambda window, server=None: (_labels(), {"window": "main", "name": "id"}))
    (value, _facts), said = heard(lambda: fullseye_view.window_image("main", "region"))
    assert set(np.unique(value)) == {0.0, 1.0} and "window:main" in said


def test_grey_pictures_and_soft_masks_are_no_label_pictures():
    from scipy import ndimage
    soft = np.clip(ndimage.gaussian_filter((ndimage.gaussian_filter(GREY, 4) > 0.5) * 1.0, 0.7), 0, 1)
    for picture in (GREY, soft, np.round(GREY * 255) / 255):
        assert "label" not in heard(lambda p=picture: fullseye.apply(p, "blob_count"))[1]


@pytest.mark.parametrize("call", [
    lambda: fullseye.apply(GREY, "measure_pairs"), lambda: fullseye.run_pipeline(GREY, ["gaussian", "measure_pairs"]),
    lambda: fullseye.apply(GREY, "measure_pos")])
def test_the_name_of_a_typed_operator_does_not_run_another_one(call):
    with pytest.raises(LookupError, match="op_run.'measure_p.*m1_measure_p"):
        call()


@pytest.mark.parametrize("args", [("apply", "measure_pairs", "in.png"), ("pipeline", "in.png", "--ops", "gaussian,measure_pairs")])
def test_the_command_line_refuses_the_name_too(args, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    imgio.save("in.png", GREY)
    with pytest.raises(SystemExit, match="m1_measure_pairs"):
        command(*args)


def test_the_exact_name_and_an_ordinary_alias_are_silent():
    assert heard(lambda: fullseye.apply(GREY, "m1_measure_pairs"))[1] == ""
    assert heard(lambda: fullseye.apply(GREY, "gauss_filter"))[1] == ""


def test_has_lists_the_typed_operator_and_its_namesake(capsys):
    assert command("has", "measure_pairs") == 0
    out = capsys.readouterr().out
    assert "op_run('measure_pairs'" in out and "m1_measure_pairs" in out


@pytest.mark.parametrize("args, words", [
    (["pipeline", "IN", "OUT", "--ops", "median,otsu,region_to_label"], "separate call"),
    (["pipeline", "IN", "OUT", "--ops", "lines_gauss,gaussian"], "type mismatch"),
    (["apply", "median", "IN", "OUT", "--a", "5"], "outside 0..1")])
def test_a_refused_command_ends_in_one_line(args, words, tmp_path):
    imgio.save(str(tmp_path / "in.png"), GREY)
    args = [str(tmp_path / {"IN": "in.png", "OUT": "out.png"}[x]) if x in ("IN", "OUT") else x for x in args]
    with pytest.raises(SystemExit) as stop:
        command(*args)
    assert words in str(stop.value) and "\n" not in str(stop.value)
    assert not (tmp_path / "out.png").exists()


def test_the_remedy_for_a_mask_works():
    with pytest.raises(ValueError, match="separate call"):
        fullseye.run_pipeline(GREY, ["otsu", "region_to_label"])
    mask = fullseye.run_pipeline(GREY, ["otsu"])
    assert np.unique(fullseye.apply(mask, "region_to_label")).size > 2
    assert "separate call" in engine.diagnose_stages([("otsu", .5, .5), ("region_to_label", .5, .5)])[0]["message"]


@pytest.mark.parametrize("title, said", [("canny a=0.6", True), ("canny a=0.55 b=0.5", True), ("canny a=0.5 b=0.50", False),
                                         ("median 9 px (a=0.8)", False)])
def test_the_remark_about_a_and_b_only_when_somebody_chose_them(title, said):
    assert bool(fullseye_view._RAW.search(title)) is said
