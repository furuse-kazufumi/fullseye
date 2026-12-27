# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""``fullseye objects``: findings 3 and 33 of the second review of 1.3.6."""
import argparse
import csv
import json
import os

import numpy as np
import pytest

from fullseye import objectcmd


def run(capsys, *words):
    parser = argparse.ArgumentParser()
    objectcmd.add_parser(parser.add_subparsers(required=True))
    args = parser.parse_args(["objects", *map(str, words), "--json"])
    assert args.fn(args) == 0
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def labels(tmp_path):
    path = tmp_path / "labels.npy"
    np.save(path, np.array([[0, 7, 7], [3, 0, 7]], np.int32))
    return path


@pytest.mark.parametrize("wrong", ["number", "negative", "ending", "folder", "same"])
@pytest.mark.parametrize("ending", [".json", ".csv"])
def test_both_files_or_none(tmp_path, capsys, labels, wrong, ending):
    table, out = tmp_path / ("table" + ending), tmp_path / "out.png"
    if wrong in ("number", "negative"):
        np.save(labels, np.array([[0, 65536 if wrong == "number" else -2, 5]], np.int32))
    out = {"ending": tmp_path / "out.gif", "folder": tmp_path / "none" / "out.png", "same": table}.get(wrong, out)
    table.write_text("before", encoding="utf-8")
    (tmp_path / "out.png").write_bytes(b"old picture")
    names = sorted(os.listdir(tmp_path))
    with pytest.raises(SystemExit) as info:
        run(capsys, labels, "--labels", "--table", table, "--out", out)
    assert str(info.value).startswith("objects: ")
    assert table.read_text(encoding="utf-8") == "before" and (tmp_path / "out.png").read_bytes() == b"old picture"
    assert sorted(os.listdir(tmp_path)) == names


@pytest.mark.parametrize("nth", range(4))
def test_a_disk_that_fails_in_the_middle(tmp_path, capsys, labels, monkeypatch, nth):
    table, out = tmp_path / "t.csv", tmp_path / "o.png"
    table.write_text("before", encoding="utf-8")
    out.write_bytes(b"old")
    names, calls = sorted(os.listdir(tmp_path)), []

    def failing(real):
        def step(*args):
            calls.append(args)
            if len(calls) == nth + 1:
                raise PermissionError("the file is open in another program")
            return real(*args)
        return step
    for name in ("rename", "replace"):
        monkeypatch.setattr(os, name, failing(getattr(os, name)))
    with pytest.raises(SystemExit, match="another program"):
        run(capsys, labels, "--table", table, "--out", out)
    assert table.read_text(encoding="utf-8") == "before" and out.read_bytes() == b"old" and sorted(os.listdir(tmp_path)) == names


def test_both_files_are_written(tmp_path, capsys, labels):
    import cv2
    table, out = tmp_path / "t.csv", tmp_path / "o.png"
    for _ in range(2):                                           # new, then over the old ones
        run(capsys, labels, "--where", "area > 2", "--table", table, "--out", out)
        rows = list(csv.reader(table.read_text(encoding="utf-8-sig").splitlines()))
        assert rows[0][0] == "label" and [r[0] for r in rows[2:]] == ["7"]
        assert cv2.imdecode(np.fromfile(out, np.uint8), cv2.IMREAD_UNCHANGED).tolist() == [[0, 7, 7], [0, 0, 7]]
    assert sorted(os.listdir(tmp_path)) == ["labels.npy", "o.png", "t.csv"]
    run(capsys, labels, "--where", "area > 2", "--out", labels)  # over the file itself, as it was asked
    assert np.load(labels).tolist() == [[0, 7, 7], [0, 0, 7]]


@pytest.mark.parametrize("ending, dtype", [(".tif", np.uint16), (".png", np.uint16), (".tif", np.uint8), (".png", np.uint8), (".npy", np.uint16),
                                           (".npy", np.float64), (".tiff", np.float32)])
def test_three_equal_channels_are_cut_like_one(tmp_path, capsys, ending, dtype):
    import cv2
    top = np.iinfo(dtype).max if np.dtype(dtype).kind == "u" else 1.0
    grey = (np.array([[0, 0.002, 0.76], [0, 0.4, 0.76], [0, 0, 0.55]]) * top).astype(dtype)
    found = []
    for name, data in (("one", grey), ("three", np.repeat(grey[..., None], 3, 2))):
        path = tmp_path / (name + ending)
        if ending == ".npy":
            np.save(path, data)
        else:
            cv2.imencode(ending, data)[1].tofile(path)
        found.append([run(capsys, path, "--threshold", t)["table"]["area"] for t in (0.001, 0.3, 0.5, 0.7)])
    assert found[0] == found[1] and found[0][2] == [3] and found[0][3] == [2]
