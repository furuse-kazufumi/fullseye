# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""3-D content through the same calls as pictures: show, windows, the data back, steps. One viewer process of its own, no screen."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = r'''
import configparser

import numpy as np
import api
import fullseye as fs

V = np.array([[0, 0, 0], [4, 0, 0], [0, 3, 0], [0, 0, 2.0]])
F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])


def refused(call, *words):
    try:
        call()
    except (TypeError, ValueError) as exc:
        assert all(w in str(exc) for w in words), str(exc)
    else:
        raise AssertionError("not refused: %s" % (words,))


def window(name):
    return next(w for w in fs.windows()["windows"] if w["name"] == name)


a = fs.show((V, F), "corner", unit="mm", window="part")                    # a mesh needs no word
assert a and "4 triangles, 4 x 3 x 2 mm" in str(a), str(a)
assert (window("part")["view"], window("part")["zoom"]) == ("oblique", 1.0)
fs.windows("zoom", "part", view="top", zoom=2)
assert (window("part")["view"], window("part")["zoom"]) == ("top", 2.0)
fs.windows("zoom", "part", view="30,20")
assert window("part")["view"] == "30,20"
ini = configparser.ConfigParser(interpolation=None, delimiters=("=",))
ini.optionxform = str
listed = fs.windows()
ini.read_string(str(listed))
entry = ini[listed["client"]]
assert (entry["W1.data"], entry["W1.view"], entry["W1.zoom"]) == ("4 triangles, 4 x 3 x 2 mm", "30,20", "2") and "W1.at" in entry
fs.windows("zoom", "part", view=entry["W1.view"], zoom=entry["W1.zoom"], at=entry["W1.at"])          # the list can be given back as it is
assert ini[listed["client"]]["W1.at"] in str(fs.windows())
back = fs.windows("part")
assert np.allclose(back[0], V, atol=1e-6) and (back[1] == F).all()

P = np.random.default_rng(0).normal(size=(500, 3))
assert fs.show(P, window="numbers")["picture"] == [3, 500]                 # N x 3 numbers are a picture until somebody says "points"
refused(lambda: fs.windows("zoom", "numbers", view="top"), "picture", "3-D")
assert "500 points" in str(fs.show(P, kind="points", window="numbers"))
refused(lambda: fs.show(P, view="top"), "view", "kind")
refused(lambda: fs.show(P, kind="points", view="north"), "oblique")
refused(lambda: fs.show(P, windw="x"), "windw")

api.run_pipeline(P, ["tb_statistical_outlier_removal", "tb_voxel_grid_downsample"], show="steps")     # the types of the ops say: points
assert window("main")["content"] == "points" and window("main")["result"] == "3 of 3"
assert fs.windows("close", "all")["windows"] == []
print("all of it")
'''


def test_3d_content_in_the_windows(tmp_path):
    pytest.importorskip("PySide6.QtWidgets")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTEST_CURRENT_TEST", "CI", "FULLSEYE_SHOW")}
    env.update(QT_QPA_PLATFORM="offscreen", FULLSEYE_VIEW_OFFSCREEN="1", PYTHONPATH=str(ROOT), PYTHONUTF8="1",
               TEMP=str(tmp_path), TMP=str(tmp_path), TMPDIR=str(tmp_path))                          # its own viewer, away from others
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0 and "all of it" in done.stdout, (done.stdout + done.stderr)[-2500:]


def test_the_search_answers_questions_about_3d():
    from fullseye_view_words import doors, rows
    for question in ("点群を表示する", "show a point cloud", "メッシュを見せて", "open part.ply", "显示点云", "Punktwolke anzeigen", "포인트 클라우드 보여줘", "3D で見たい"):
        assert doors(question)[:1] == ["show 3d"], question
    assert "view=" in rows("show the mesh", "mcp")[0]["next_call"]
    assert doors("show the picture") == ["show_image"]
    for other in ("point cloud registration", "点群の位置合わせ", "メッシュを保存する", "load a point cloud", "mesh"):
        assert not {"show", "show 3d"} & set(doors(other)), other
