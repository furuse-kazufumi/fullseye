# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Point-cloud and scene writers create the file that was asked for."""
import os
import numpy as np
import pytest
import carlabridge
import g1_policy_bridge
import mesh
import precision_union

P = np.random.default_rng(0).random((5, 3))


@pytest.mark.parametrize("name", ["a.npy", "a.NPY", "a.npz", "a.NPZ"])
def test_write_points(tmp_path, name):
    mesh.write_points(str(tmp_path / name), P)
    assert os.listdir(tmp_path) == [name]
    with open(tmp_path / name, "rb") as fh:
        got = np.load(fh)
        assert np.array_equal(got["points"] if name.lower().endswith("z") else got, P)


@pytest.mark.parametrize("name", ["s.npz", "s.NPZ"])
def test_precision_union(tmp_path, name):
    a = np.random.default_rng(0).random((8, 8)).astype(np.float32)
    precision_union.PrecisionUnion.from_array(a).save(str(tmp_path / name))
    assert os.listdir(tmp_path) == [name]


@pytest.mark.parametrize("name", ["s.npz", "s.NPZ"])
def test_carla_scene(tmp_path, monkeypatch, name):
    monkeypatch.setattr(carlabridge, "carla_scene_check", lambda scene: None)       # only the file name matters
    scene = dict.fromkeys(carlabridge._SCENE_KEYS, P)
    scene["meta"] = {}
    p = carlabridge.carla_scene_save(scene, tmp_path / name)
    assert os.listdir(tmp_path) == [name] and os.path.isfile(p)


@pytest.mark.parametrize("name", ["q.npy", "q.NPY"])
def test_walk_record(tmp_path, name):
    class Rec:
        qpos_hist, vision = [P[0], P[1]], False
    p = g1_policy_bridge.G1PolicySession.save_qpos(Rec(), str(tmp_path / name))
    assert os.listdir(tmp_path) == [name] and os.path.isfile(p)
