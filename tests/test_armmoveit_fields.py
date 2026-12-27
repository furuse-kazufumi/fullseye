# -*- coding: utf-8 -*-
"""読む欄ごとの期待の表(7 回目の点検)。直す前に書いた。

各欄について「正しい・型違い・欠け・知らない・重なり」の時の答え:
  same      読めて、元と同じ意味
  refuse    ValueError(間違って読むより断る)
  unread X  読めるが、X を含む名前が unread に出る
  note X    読めるが、X を含む注が出る(メッセージの既定値で補った)
黙って別の意味に読む答えは、この表には無い。
"""
from __future__ import annotations

import copy
import warnings
import xml.etree.ElementTree as ET

import numpy as np
import pytest

import armcell as AC
import armkin as AK
import armmoveit as M

POSE = {"position": {"x": .1, "y": .2, "z": .3}, "orientation": {"x": 0., "y": 0., "z": 0., "w": 1.}}
HERE = {"position": {"x": 0., "y": 0., "z": 0.}, "orientation": {"x": 0., "y": 0., "z": 0., "w": 1.}}
HEAD = {"stamp": {"sec": 0, "nanosec": 0}, "frame_id": "world"}


def _scene():
    tri = [{"x": 0., "y": 0., "z": 0.}, {"x": 1., "y": 0., "z": 0.}, {"x": 0., "y": 1., "z": 0.}]
    thing = {"header": HEAD, "id": "a", "pose": POSE, "primitives": [{"type": 1, "dimensions": [.1, .2, .3]}], "primitive_poses": [HERE], "operation": 0}
    held = {"header": {**HEAD, "frame_id": "hand"}, "id": "h", "pose": POSE, "primitives": [{"type": 2, "dimensions": [.1]}], "primitive_poses": [HERE], "operation": 0}
    return copy.deepcopy({
        "name": "s", "robot_model_name": "r", "is_diff": True,
        "robot_state": {"joint_state": {"header": HEAD, "name": ["j", "k"], "position": [.5, 1.]}, "is_diff": True,
                        "attached_collision_objects": [{"link_name": "hand", "object": held, "touch_links": ["f"], "weight": 0.}]},
        "allowed_collision_matrix": {"entry_names": ["a", "f"], "entry_values": [{"enabled": [False, True]}, {"enabled": [True, False]}],
                                     "default_entry_names": [], "default_entry_values": []},
        "world": {"collision_objects": [thing, {"header": HEAD, "id": "m", "pose": POSE, "mesh_poses": [HERE],
                                                "meshes": [{"vertices": tri, "triangles": [{"vertex_indices": [0, 1, 2]}]}]},
                                        {"header": HEAD, "id": "p", "pose": POSE, "planes": [{"coef": [0., 0., 1., 0.]}], "plane_poses": [HERE]}]}})


A, MESH, PL = "world/collision_objects/0/", "world/collision_objects/1/", "world/collision_objects/2/"
HELD, ACM, J = "robot_state/attached_collision_objects/0/", "allowed_collision_matrix/", "robot_state/joint_state/"
GONE = object()
SCENE = [
    # 真偽の欄: bool と 0/1 だけ
    *[(ACM + "entry_values/0/enabled", v, w) for v, w in (([False, 1], "same"), ([0, True], "same"), ([np.False_, np.True_], "same"), (["false", "true"], "refuse"),
      ([False, "true"], "refuse"), ([False, 2], "refuse"), ([False, 1.0], "refuse"), ([False, None], "refuse"), ([True], "refuse"), ("ft", "refuse"), (GONE, "refuse"))],
    (ACM + "entry_values/0/scale", 2, "unread scale"),
    *[(k, v, w) for k in ("is_diff", "robot_state/is_diff") for v, w in ((False, "same"), (1, "same"), (GONE, "same"), ("false", "refuse"), (2, "refuse"), (.5, "refuse"))],
    (ACM + "default_entry_values", ["false"], "refuse"), (ACM + "default_entry_values", [False], "unread default_entry_values"),
    (ACM + "default_entry_names", ["a"], "unread default_entry_names"),
    # 名前の列
    (ACM + "entry_names", ["a", "a"], "refuse"), (ACM + "entry_names", ["a", 3], "refuse"), (ACM + "entry_names", ["a"], "refuse"), (ACM + "entry_names", GONE, "refuse"),
    (ACM + "why", "x", "unread why"),
    (J + "name", ["j", "j"], "refuse"), (J + "name", ["j", 1], "refuse"), (J + "name", ["j"], "refuse"), (J + "name", GONE, "refuse"), (J + "name", "jk", "refuse"),
    (J + "position", [.5, "1"], "refuse"), (J + "position", [.5, True], "refuse"), (J + "position", [.5, None], "refuse"), (J + "position", [.5, float("nan")], "refuse"),
    (J + "position", GONE, "refuse"), (J + "velocity", [1., 1.], "unread velocity"), (J + "unit", "deg", "unread unit"),
    # 姿勢: 知らない鍵は断る。無い欄はメッセージの定義の既定値(0、w は 1)で補い、注に出す(始めは「一部だけ無ければ断る」としたが、
    # {"w": 1} は手で書く ROS のメッセージでよく使われ、値は定義で決まっているので改めた)
    *[(o + p, v, w) for o, p in ((A, "pose"), (A, "primitive_poses/0"), (MESH, "mesh_poses/0"), (PL, "plane_poses/0"), (HELD + "object/", "pose")) for v, w in (
        ({"position": {"X": 1, "Y": 2, "Z": 3}, "orientation": HERE["orientation"]}, "refuse"), ({"translation": HERE["position"], "orientation": HERE["orientation"]}, "refuse"),
        ({**HERE, "scale": 2}, "refuse"), ({"position": {"x": 1., "y": 2.}, "orientation": HERE["orientation"]}, "note position: z"),
        ({"position": HERE["position"], "orientation": {"w": 1.}}, "note orientation: x, y, z"),
        ({"position": HERE["position"], "orientation": {"x": 1.}}, "refuse"), ({"position": {"x": "1", "y": 2., "z": 3.}, "orientation": HERE["orientation"]}, "refuse"),
        ({"position": {"x": True, "y": 2., "z": 3.}, "orientation": HERE["orientation"]}, "refuse"), ([0, 0, 0], "refuse"), ("0 0 0", "refuse"),
        ({"position": HERE["position"], "orientation": {"x": 1., "y": 0., "z": 0., "w": 1.}}, "refuse"),
        ({"orientation": HERE["orientation"]}, "note position"), ({"position": HERE["position"]}, "note orientation"))],
    (A + "pose", GONE, "note pose"), (A + "primitive_poses", GONE, "note pose"), (A + "primitive_poses", [HERE, HERE], "refuse"),
    # 名と枠
    (A + "id", GONE, "refuse"), (A + "id", 3, "refuse"), (A + "id", "", "refuse"), (A + "id", "m", "refuse"), (A + "id", "h", "refuse"),
    (A + "header/frame_id", "cam", "unread frame"), (A + "header/frame_id", 3, "refuse"), (A + "header/frame_id", "", "note frame"), (A + "header", GONE, "note frame"),
    (A + "header/frame", "cam", "unread frame"), (HELD + "object/header/frame_id", "world", "unread frame"), (HELD + "object/header/frame_id", "", "unread frame"),
    (HELD + "link_name", GONE, "refuse"), (HELD + "link_name", 3, "refuse"), (HELD + "touch_links", "f", "refuse"), (HELD + "touch_links", [1], "refuse"),
    (HELD + "touch_links", GONE, "same"), (HELD + "weight", 2., "unread weight"), (HELD + "weight", "2", "unread weight"), (HELD + "object", GONE, "refuse"),
    # 形
    (A + "operation", GONE, "same"), (A + "operation", 1, "unread operation"), (A + "operation", "0", "unread operation"), (A + "operation", False, "unread operation"),
    (A + "primitives/0/type", GONE, "refuse"), (A + "primitives/0/type", "1", "refuse"), (A + "primitives/0/type", True, "refuse"), (A + "primitives/0/type", 1.0, "refuse"),
    (A + "primitives/0/type", 4, "unread type"),
    (A + "primitives/0/dimensions", GONE, "refuse"), (A + "primitives/0/dimensions", [.1, .2], "refuse"), (A + "primitives/0/dimensions", [.1, .2, "3"], "refuse"),
    (A + "primitives/0/dimensions", [.1, .2, -.3], "refuse"), (A + "primitives/0/scale", 2., "unread scale"), (A + "primitives/0/polygon", {"points": [HERE["position"]]}, "unread polygon"),
    (A + "primitives", GONE, "refuse"),      # a pose is left without its shape
    ("world/collision_objects/1", {"header": HEAD, "id": "m", "pose": POSE}, "unread shape"), (A + "scale", 2, "unread scale"), (A + "subframe_names", ["t"], "unread subframe_names"),
    (MESH + "meshes/0/vertices/0", {"x": 0., "y": 0.}, "refuse"), (MESH + "meshes/0/vertices/0", {"X": 0., "Y": 0., "Z": 0.}, "refuse"),
    (MESH + "meshes/0/vertices/0", {"x": 0., "y": 0., "z": 0., "w": 1.}, "refuse"), (MESH + "meshes/0/vertices", GONE, "refuse"), (MESH + "meshes/0/triangles", GONE, "refuse"),
    (MESH + "meshes/0/triangles/0/vertex_indices", [0, 1], "refuse"), (MESH + "meshes/0/triangles/0/vertex_indices", [0, 1, 9], "refuse"),
    (MESH + "meshes/0/triangles/0/vertex_indices", [0, 1, 1.5], "refuse"), (MESH + "meshes/0/triangles/0/vertex_indices", [0, 1, "2"], "refuse"),
    (MESH + "meshes/0/triangles/0/vertex_indices", [0, 1, True], "refuse"), (MESH + "meshes/0/triangles/0/vertex_indices", GONE, "refuse"),
    (MESH + "meshes/0/triangles/0/colour", "red", "unread colour"), (MESH + "meshes/0/scale", 2., "unread scale"),
    (PL + "planes/0/coef", GONE, "refuse"), (PL + "planes/0/coef", [0, 0, 1], "refuse"), (PL + "planes/0/coef", [0, 0, "1", 0], "refuse"), (PL + "planes/0/coef", [0, 0, 0, 1], "refuse"),
    (PL + "planes/0/offset", 1., "unread offset"),
    # 大枠
    ("world", GONE, "same"), ("world", [], "refuse"), ("world/collision_objects", {}, "refuse"), ("world/octomap", {"octomap": {"data": [1]}}, "unread octomap"),
    ("robot_state", "x", "refuse"), ("link_scale", [{"link_name": "a", "scale": 2.}], "unread link_scale"), ("surprise", 1, "unread surprise"),
    ("robot_state/attached_collision_objects", GONE, "same"), ("allowed_collision_matrix", GONE, "same"),
]


def _put(tree, path, value):
    *way, last = path.split("/")
    for k in way:
        tree = tree[int(k) if isinstance(tree, list) else k]
    last = int(last) if isinstance(tree, list) else last
    if value is GONE:
        del tree[last]
    else:
        tree[last] = value


@pytest.mark.parametrize("n", range(len(SCENE)), ids=lambda n: "%s=%s" % (SCENE[n][0].replace("collision_objects", "c"), "gone" if SCENE[n][1] is GONE else str(SCENE[n][1])[:40]))
def test_every_field_of_a_scene(n):
    path, value, want = SCENE[n]
    good, scene = M.arm_scene_read(_scene()), _scene()
    assert good["unread"] == () and set(good["things"]) == {"a", "m", "p"} and good["allowed"] == (("a", "f"),)
    _put(scene, path, value if value is GONE else copy.deepcopy(value))
    if want == "refuse":
        with pytest.raises(ValueError):
            M.arm_scene_read(scene)
        return
    r = M.arm_scene_read(scene)
    how, _, what = want.partition(" ")
    if how == "same":
        assert r["unread"] == () and r["allowed"] == (() if value is GONE and path.startswith("allowed") else good["allowed"])
    elif how == "unread":
        assert len(r["unread"]) > 0
        assert any(what in u for u in r["unread"]), r["unread"]
    else:
        assert any(what in x for x in r["notes"]) and r["unread"] == (), (r["notes"], r["unread"])


SRDF = """<robot name="r"><group name="g"><chain base_link="b" tip_link="t"/><joint name="q"/></group><group_state name="home" group="g"><joint name="j" value="1"/></group_state>
<end_effector name="e" parent_link="t" group="g"/><virtual_joint name="v" type="fixed" parent_frame="world" child_link="b"/><passive_joint name="z"/>
<disable_collisions link1="b" link2="t" reason="Never"/></robot>"""
STATE, GROUP = '<group_state name="home" group="g"><joint name="j" value="1"/></group_state>', '<group name="g"><chain base_link="b" tip_link="t"/><joint name="q"/></group>'
SRDF_ROWS = [
    (STATE, STATE + STATE, "refuse"), ('value="1"/>', 'value="1"/><joint name="j" value="2"/>', "refuse"), (GROUP, GROUP + '<group name="g"/>', "refuse"),
    ('<passive_joint name="z"/>', '<end_effector name="e" parent_link="t" group="g"/>', "refuse"),
    ('<passive_joint name="z"/>', '<virtual_joint name="v" type="fixed" parent_frame="world" child_link="b"/>', "refuse"),
    ('value="1"', 'value="1" unit="deg"', "unread unit"), ('tip_link="t"/>', 'tip_link="t" scale="2"/>', "unread scale"), ('<joint name="q"/>', '<joint name="q" why="x"/>', "unread why"),
    ('<joint name="q"/>', '<joint name="q"><limit/></joint>', "unread limit"), ('value="1"/>', 'value="1"><limit/></joint>', "unread limit"),
    ('reason="Never"/>', 'reason="Never"><x/></disable_collisions>', "unread x"), ('<passive_joint name="z"/>', '<passive_joint name="z" why="1"/>', "unread why"),
    ('<passive_joint name="z"/>', '<passive_joint name="z"/>words', "unread text"), ('<robot name="r">', '<robot name="r" units="mm">', "unread units"),
    ('value="1"', 'value="one"', "refuse"), ('value="1"', 'value="nan"', "refuse"), ('value="1"', "", "refuse"), ('value="1"', 'value=""', "refuse"),
    (' tip_link="t"/>', "/>", "refuse"), (' type="fixed"', "", "refuse"), (' parent_link="t"', "", "refuse"), (' link2="t"', "", "refuse"), ('<group name="g">', "<group>", "refuse"),
    ('reason="Never"', "", "same"),
]


@pytest.mark.parametrize("old, new, want", SRDF_ROWS)
def test_every_field_of_an_srdf(old, new, want):
    assert SRDF.count(old) == 1 and M.arm_srdf_read(SRDF)["unread"] == ()
    text = SRDF.replace(old, new)
    if want == "refuse":
        with pytest.raises(ValueError):
            M.arm_srdf_read(text)
        return
    got = M.arm_srdf_read(text)["unread"]
    assert got == () if want == "same" else any(want.split()[1] in u for u in got), got


URDF = """<robot name="r"><link name="b"/><link name="m"/><link name="t"/><joint name="j" type="revolute"><parent link="b"/><child link="m"/><origin xyz="0 0 .1" rpy="0 0 1"/>
<axis xyz="0 0 1"/><limit lower="-1" upper="2" velocity="3"/></joint><joint name="k" type="fixed"><parent link="m"/><child link="t"/></joint></robot>"""
ORIGIN, LIMIT = '<origin xyz="0 0 .1" rpy="0 0 1"/>', '<limit lower="-1" upper="2" velocity="3"/>'
URDF_ROWS = [
    ('<link name="t"/>', '<link name="t"/><link name="t"/>', "refuse"), ('name="k"', 'name="j"', "refuse"), (ORIGIN, ORIGIN + '<origin xyz="0 0 9"/>', "refuse"),
    ('<axis xyz="0 0 1"/>', '<axis xyz="0 0 1"/><axis xyz="1 0 0"/>', "refuse"), (LIMIT, LIMIT * 2, "refuse"), ('<parent link="b"/>', '<parent link="b"/><parent link="t"/>', "refuse"),
    ('<child link="m"/>', '<child link="m"/><child link="t"/>', "refuse"), ('xyz="0 0 .1"', 'xyz="0 0 a"', "refuse"), ('xyz="0 0 .1"', 'xyz="0 0"', "refuse"),
    ('lower="-1"', 'lower="x"', "refuse"), ('velocity="3"', 'velocity="nan"', "refuse"), (LIMIT, "", "refuse"), ('type="revolute"', "", "refuse"), ('name="j" ', "", "refuse"),
    ('<link name="t"/>', '<link name="t"/><link/>', "refuse"), ('xyz="0 0 .1"', 'xyz="0 0 .1" unit="mm"', "unread unit"), (ORIGIN, "", "same"), ('<axis xyz="0 0 1"/>', "", "same"),
    ('<parent link="b"/>', '<parent link="b" via="x"/>', "unread via"), (LIMIT, LIMIT + "<mystery/>", "unread mystery"), ("</robot>", "words</robot>", "unread text"),
]


@pytest.mark.parametrize("old, new, want", URDF_ROWS)
def test_every_field_of_a_urdf(old, new, want):
    assert URDF.count(old) == 1 and AK.arm_from_urdf(URDF)["unread"] == ()
    text = URDF.replace(old, new)
    if want == "refuse":
        with pytest.raises(ValueError):
            AK.arm_from_urdf(text)
        return
    got = AK.arm_from_urdf(text)["unread"]
    assert got == () if want == "same" else any(want.split()[1] in u for u in got), got


def _file_arm(tip="wrist-3", **kw):
    return AK.arm_from_urdf(URDF.replace('"t"', '"%s"' % tip).replace('name="j"', 'name="joint-1 (a)"').replace('name="r"', 'name="my-robot"'), **kw)


def test_names_of_a_file_are_kept():
    arm = AC.arm_attach(_file_arm(), "part", {"box": (.1, .1, .1)}, np.eye(4))
    m = M.arm_scene_write(arm, {"it": {"box": (.1, .1, .1), "pose": np.eye(4)}}, [.2])["msg"]
    a = m["robot_state"]["attached_collision_objects"][0]
    assert a["link_name"] == a["object"]["header"]["frame_id"] == "wrist-3" and m["robot_model_name"] == "my-robot"
    assert m["robot_state"]["joint_state"]["name"] == ["joint-1 (a)"]
    w = M.arm_urdf_write(arm, states={"home": [.2]})
    r = ET.fromstring(w["urdf"])
    assert {"b", "wrist-3"} <= {x.get("name") for x in r.findall("link")} and r.get("name") == "my-robot"
    assert w["joint_names"] == ("joint-1 (a)",) and list(M.arm_srdf_read(w["srdf"])["states"]["arm", "home"]) == ["joint-1 (a)"] and w["renamed"] == {}


def test_a_name_that_has_to_change_is_told():
    arm = AK.arm_from_urdf(URDF.replace('"t"', '"tip"').replace('"b"', '"world"'))
    w = M.arm_urdf_write(arm)                          # the names of the file stay, those that are added give way
    names = {x.get("name") for x in ET.fromstring(w["urdf"]).findall("link")}
    assert {"tip", "world"} <= names and w["renamed"] == {"tip of the tool": "tip_2", "world around the base": "world_2"} and any("tip_2" in n for n in w["notes"])
    assert w["links"]["tool"] == "tip_2" and M.arm_srdf_read(w["srdf"])["groups"]["arm"]["chains"] == [("world", "tip_2")]
    q = [[.3], [-.4]]
    assert np.allclose(AK.arm_fk(AK.arm_from_urdf(w["urdf"], tip_link="tip_2"), q)["tip"], AK.arm_fk(arm, q)["tip"], atol=1e-12)
    arm = AC.arm_with_rods(AK.arm_preset(), {"left finger": ((0, 0, 0), (0, 0, .1), .01)})
    w = M.arm_urdf_write(arm)
    assert w["renamed"] == {"left finger": "left_finger"} == {k: v for k, v in w["links"].items() if k == "left finger"}
    arm = AC.arm_attach(arm, "p", {"box": (.1, .1, .1)}, np.eye(4), touch="left finger")
    some_ = M.arm_scene_write(arm)["notes"]
    assert len(some_) > 0
    assert any("left_finger" in n for n in some_)
    twice = {**AK.arm_preset(), "joint_names": ("a", "a", "b", "c", "d", "e")}
    with pytest.raises(ValueError, match="joint"):
        M.arm_urdf_write(twice)


def test_a_thing_may_not_have_the_name_of_a_link_or_frame():
    box = {"box": (.1, .1, .1), "pose": np.eye(4)}
    for arm, names in ((AK.arm_preset(), ("world", "base_link", "link_3", "flange", "tip")), (_file_arm(), ("b", "m", "wrist-3", "world"))):
        for name in names:
            with pytest.raises(ValueError, match="same name"):
                M.arm_scene_write(arm, {name: box})
    M.arm_scene_write(_file_arm(), {"link_1": box})    # no link of that file
    with pytest.raises(ValueError, match="same name"):
        M.arm_scene_write(_file_arm(), {"cell": box}, frame="cell")


def test_a_frame_that_the_file_does_not_have_is_said():
    box = {"it": {"box": (.1, .1, .1), "pose": np.eye(4)}}
    assert any("'world'" in n and "'b'" in n for n in M.arm_scene_write(_file_arm(), box)["notes"])
    assert not any("is no link" in n for n in M.arm_scene_write(_file_arm(), box, frame="b")["notes"])
    base = AK._hom(None, (0, 0, .5))
    with pytest.raises(ValueError, match="base_pose"):   # given in the world, but said to be seen from the base
        M.arm_scene_write(_file_arm(base_pose=base), box, frame="b")
    some_ = M.arm_scene_write(_file_arm(base_pose=base), box)["notes"]
    assert len(some_) > 0
    assert any("base_pose" in n for n in some_)
    assert not any("is no link" in n for n in M.arm_scene_write(AK.arm_preset(), box)["notes"])


def test_the_table_starts_from_a_scene_without_warnings():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        M.arm_scene_read(_scene())
        AK.arm_from_urdf(URDF)
