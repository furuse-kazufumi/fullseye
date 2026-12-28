# -*- coding: utf-8 -*-
"""MoveIt の形(URDF・SRDF・planning scene)の読み書き。真値 = 同じ関節角から同じ手先の位置、同じすき間。"""
from __future__ import annotations

import json
import math
import re
import warnings
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

import armcell as AC
import armkin as AK
import armmoveit as M
import armpath as AP

DEG = 180 / math.pi
REAL = """<robot name="made up"><link name="b"><visual/><inertial/></link><link name="m"/><link name="e"/><link name="cam"/>
<joint name="j 1" type="revolute"><parent link="b"/><child link="m"/><origin xyz="0 0.1 0.3" rpy="0.3 -1.2 2"/><axis xyz="0 1 0"/>
<limit lower="-2.5" upper="2.6" velocity="2" effort="5"/><safety_controller k_velocity="1"/></joint>
<joint name="j2" type="continuous"><parent link="m"/><child link="e"/><origin xyz="0.4 0 0.05" rpy="1.5707963267948966 0 0"/><axis xyz="1 1 0"/>
<limit velocity="3" effort="1"/><dynamics damping="1"/></joint>
<joint name="jc" type="fixed"><parent link="m"/><child link="cam"/></joint><transmission name="t"/><gazebo reference="e"/></robot>"""


def _arms():
    base = np.eye(4)
    base[:3, :3], base[:3, 3] = AK._rz(.7) @ AK._rx(math.pi / 2), (.2, -.3, .4)
    rail = AK.arm_from_dh([(0, .1, .2, 1.1), (.4, .2, -.1, -.3)], convention="modified", length_unit="m", angle_unit="rad", prismatic=[True, False],
                          limits=[(-.5, .7), (-3, 2)])
    return {"ur5e": AK.arm_with_tool(AK.arm_preset(base_pose=base), .15, direction=(1, 2, 2), offset_m=(.01, 0, .02)), "rail": rail,
            "read": AK.arm_from_urdf(REAL, tip_link="e", base_pose=base)}


@pytest.mark.parametrize("which", ["ur5e", "rail", "read"])
def test_the_same_joint_angles_give_the_same_tip_after_writing_and_reading(which):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)   # rail: no speed is known
        arm = _arms()[which]
        w = M.arm_urdf_write(arm)
        back = AK.arm_from_urdf(w["urdf"], tip_link="tip")
    whole, again = AK._check_arm(arm), AK._check_arm(back)      # None (no limit) is infinity there
    q = np.random.default_rng(3).uniform(-1, 1, (300, arm["n"])) * np.minimum(np.abs(whole["limits"]).min(axis=1), 3)
    assert np.allclose(AK.arm_fk(arm, q)["tip"], AK.arm_fk(back, q)["tip"], rtol=0, atol=1e-12)
    assert np.array_equal(back["prismatic"], arm["prismatic"]) and again["limits"] == pytest.approx(whole["limits"], rel=1e-15)
    assert again["speed"] == pytest.approx(whole["speed"]) and back["joint_names"] == w["joint_names"] and back["suspect"] == ()
    flange = AK.arm_from_urdf(w["urdf"], tip_link=arm.get("tip_link", "flange")) if which == "ur5e" else None
    if flange:
        assert np.allclose(AK.arm_fk(flange, q)["tip"], AK.arm_fk(arm, q)["link_poses"][:, -1], rtol=0, atol=1e-12)


def _independent_fk(text, tip, q):
    """URDF read by other hands: joint origin, then the turn about the axis (Rodrigues), nothing shared with armkin."""
    from scipy.spatial.transform import Rotation as Rot
    r = ET.fromstring(text)
    up = {j.find("child").get("link"): j for j in r.findall("joint")}
    names = [j.get("name") for j in r.findall("joint") if j.get("type") != "fixed"]
    T = np.eye(4)
    while tip in up:
        j = up[tip]
        o, H, G = j.find("origin"), np.eye(4), np.eye(4)
        if o is not None:
            H[:3, :3] = Rot.from_euler("xyz", [float(x) for x in o.get("rpy", "0 0 0").split()]).as_matrix()
            H[:3, 3] = [float(x) for x in o.get("xyz", "0 0 0").split()]
        if j.get("type") != "fixed":
            u, v = np.array([float(x) for x in j.find("axis").get("xyz").split()]), q[names.index(j.get("name"))]
            u = u / np.linalg.norm(u)
            if j.get("type") == "prismatic":
                G[:3, 3] = u * v
            else:
                G[:3, :3] = Rot.from_rotvec(u * v).as_matrix()
        T, tip = H @ G @ T, j.find("parent").get("link")
    return T


def test_the_written_file_means_the_same_to_another_reader():
    arm = _arms()["ur5e"]
    text = M.arm_urdf_write(arm)["urdf"]
    for q in np.random.default_rng(0).uniform(-2.7, 2.7, (20, 6)):
        assert np.allclose(_independent_fk(text, "tip", q), AK.arm_fk(arm, q)["tip"], rtol=0, atol=1e-12)
    for q in np.random.default_rng(0).uniform(-2.5, 2.5, (20, 2)):
        assert np.allclose(_independent_fk(REAL, "e", q), AK.arm_fk(AK.arm_from_urdf(REAL, tip_link="e"), q)["tip"], rtol=0, atol=1e-12)


def _times(text, tag, keys, f):
    r = ET.fromstring(text)
    for e in r.iter(tag):
        for k in keys:
            if e.get(k):
                e.set(k, " ".join(repr(float(x) * f) for x in e.get(k).split()))
    return ET.tostring(r, encoding="unicode")


@pytest.mark.parametrize("tag, keys, f", [("origin", ("xyz",), 1e3), ("origin", ("rpy",), DEG), ("limit", ("lower",), DEG), ("limit", ("upper",), DEG),
                                          ("limit", ("lower", "upper"), DEG), ("limit", ("velocity",), DEG)])
@pytest.mark.parametrize("which", ["ur5e", "read"])
def test_mm_and_degrees_in_a_urdf_are_said(tag, keys, f, which):
    text, tip = (M.arm_urdf_write(_arms()["ur5e"])["urdf"], "tip") if which == "ur5e" else (REAL, "e")
    assert AK.arm_from_urdf(text, tip_link=tip)["suspect"] == ()
    with pytest.warns(UserWarning, match="mm or degrees"):
        arm = AK.arm_from_urdf(_times(text, tag, keys, f), tip_link=tip)
    assert arm["suspect"] and all("joint" in s for s in arm["suspect"])


def test_what_the_urdf_reader_does_not_use_is_named():
    got = set(AK.arm_from_urdf(REAL, tip_link="e")["unread"])
    assert got == {"link b/visual", "link b/inertial", "joint j 1/limit@effort", "joint j 1/safety_controller", "joint j2/limit@effort", "joint j2/dynamics",
                   "link cam", "joint jc", "transmission t", "gazebo e"}


def test_the_shapes_in_the_file_fill_the_rods():
    arm = _arms()["ur5e"]
    w = M.arm_urdf_write(arm)
    r = ET.fromstring(w["urdf"])
    q = np.radians([10, -70, 80, -50, -90, 30])
    F = np.concatenate([arm["base"][None], AK.arm_fk(arm, q)["link_poses"]])
    n = {t: sum(1 for _ in r.iter(t)) for t in ("cylinder", "sphere", "collision")}
    assert 2 * n["collision"] == n["cylinder"] + n["sphere"] and n["cylinder"] == 2 * sum(np.ptp([a, b], axis=0).max() > 0 for _, _, a, b, _ in arm["body"]) + 4      # each also as visual; the tool and its mount
    for name, k, a, b, rad in arm["body"]:
        want = [F[k][:3, :3] @ np.array(p) + F[k][:3, 3] for p in (a, b)]
        H = _independent_fk(w["urdf"], w["links"][name], q)
        got = [H[:3, :3] @ np.array([float(x) for x in c.find("origin").get("xyz").split()]) + H[:3, 3]
               for c in r.find("link[@name='%s']" % w["links"][name]).findall("collision")
               if c.find("geometry/sphere") is not None and float(c.find("geometry/sphere").get("radius")) == rad]
        for p in want:
            assert min(np.linalg.norm(p - g) for g in got) < 1e-12
    from scipy.spatial.transform import Rotation
    for link in r.findall("link"):                     # a cylinder ends where the two balls before it are
        some = link.findall("collision")
        for i, c in enumerate(some):
            if c.find("geometry/cylinder") is not None:
                at, turn, *_ = ([float(x) for x in c.find("origin").get(k).split()] for k in ("xyz", "rpy"))
                half = Rotation.from_euler("xyz", turn).as_matrix()[:, 2] * float(c.find("geometry/cylinder").get("length")) / 2
                balls = [[float(x) for x in b.find("origin").get("xyz").split()] for b in some[i - 2:i]]
                assert np.allclose([at - half, at + half], balls, atol=1e-12)


def test_names_are_made_safe_and_unique_and_open_ranges_are_refused():
    arm = AC.arm_with_rods(AK.arm_preset(), {"left finger": ((0, 0, 0), (0, 0, .1), .01), "left-finger": ((0, 0, 0), (0, 0, .1), .01), "tip": ((0, 0, 0),) * 2 + (.01,)})
    w = M.arm_urdf_write({**arm, "name": 'a"<b>&'})
    r = ET.fromstring(w["urdf"])
    names = [x.get("name") for x in r.findall("link")]
    assert len(set(names)) == len(names) and all(re.fullmatch(r"\w+", x) for x in names) and w["links"]["left finger"] != w["links"]["left-finger"]
    arm["limits"] = arm["limits"].copy()
    arm["limits"][1, 1] = np.inf
    with pytest.raises(ValueError, match="both ends"):
        M.arm_urdf_write(arm)


def test_the_srdf_is_read_as_written_and_unknown_parts_are_named():
    arm = AC.arm_with_rods(AK.arm_preset(), {"f": ((0, 0, 0), (0, 0, .1), .01)})
    q = np.array([.1, -1.2, 1.3, -.4, .5, 6.1])
    w = M.arm_urdf_write(arm, states={"home & dry": q})
    s = M.arm_srdf_read(w["srdf"])
    assert s["groups"]["arm"]["chains"] == [("base_link", "tip")] and s["unread"] == () and s["suspect"] == ()
    assert [s["states"]["arm", "home & dry"][j] for j in w["joint_names"]] == q.tolist()
    pairs = {frozenset(p[:2]) for p in s["disabled"]}
    assert {frozenset(("link_2", "link_3")), frozenset(("link_6", "f"))} <= pairs and frozenset(("link_5", "f")) not in pairs
    more = w["srdf"].replace("</robot>", '<sphere_thing/><group name="g"><passive_joint name="x"/></group><disable_collisions link1="a" link2="b" why="c"/></robot>')
    assert M.arm_srdf_read(more)["unread"] == ("robot/sphere_thing", "group g/passive_joint", "disable_collisions@why")
    deg = re.sub(r'value="([^"]*)"', lambda m: 'value="%r"' % (float(m.group(1)) * DEG), w["srdf"])
    assert len(M.arm_srdf_read(deg)["suspect"]) >= 4
    for bad in ("<group/>", '<group_state name="a" group="b"><joint name="j" value="x"/></group_state>', '<disable_collisions link1="a"/>'):
        with pytest.raises(ValueError, match="arm_srdf_read"):
            M.arm_srdf_read("<robot>%s</robot>" % bad)
    with pytest.raises(ValueError):
        M.arm_srdf_read('<!DOCTYPE r [<!ENTITY a "b">]><robot/>')


def _cell(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    import arm_to_moveit as E
    return E, *E.cell()


def test_the_scene_goes_there_and_back(monkeypatch):
    E, arm, things = _cell(monkeypatch)
    T = AK._hom(AK._rx(.4) @ AK._rz(1), (.5, .4, .2))
    V = np.array([[0, 0, 0], [.1, 0, 0], [0, .1, 0], [0, 0, .1]])
    things |= {"tet": {"vertices": V @ T[:3, :3].T + T[:3, 3], "faces": np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])},
               "dots": {"points": np.array([[.6, .1, .3], [.7, .1, .3]]), "radius_m": .02}, "tilted": {"box": (.1, .2, .3), "pose": T}}
    s = M.arm_scene_write(arm, things, E.HOME, leave_out=[("base", "table")])
    r = M.arm_scene_read(json.loads(json.dumps(s["msg"])))
    assert r["unread"] == () and set(r["things"]) == set(things) and r["q_rad"] == pytest.approx(E.HOME, rel=1e-15)
    a, b = (AP.arm_clearance({**arm, "attached": {}}, E.HOME, things=t, leave_out=[("base", "table")])["each"] for t in (things, r["things"]))
    assert {k: v["gap_m"] for k, v in a.items()} == pytest.approx({k: v["gap_m"] for k, v in b.items()}, abs=1e-12)
    x = r["attached"]["box"]
    assert x["link"] == "flange" and x["touch"] == ("left", "right", "tip") and x["shape"] == {"box": pytest.approx((.06, .06, .06))}
    text = M.arm_urdf_write(arm)["urdf"]               # the place of the part in the world, from the files alone
    assert np.allclose(_independent_fk(text, x["link"], r["q_rad"]) @ x["pose"], AC.arm_release(arm, {}, "box", E.HOME)["things"]["box"]["pose"], atol=1e-12)
    links = {e.get("name") for e in ET.fromstring(text).findall("link")}
    assert set(s["msg"]["allowed_collision_matrix"]["entry_names"]) - links == {*things, "box"}
    assert ("base_link", "table") in r["allowed"] and ("link_1", "link_2") in r["allowed"] and ("link_1", "link_3") not in r["allowed"]


def test_the_example_agrees_with_itself(monkeypatch):
    E, arm, things = _cell(monkeypatch)
    r = E.there_and_back(arm, things)
    assert r["off"] < 1e-12 and r["gaps"][0] == pytest.approx(r["gaps"][1], abs=1e-9) and r["read"]["unread"] == ()


def test_wrong_units_in_a_scene_are_said(monkeypatch):
    E, arm, things = _cell(monkeypatch)
    s = M.arm_scene_write(arm, things, E.HOME)["msg"]
    deg, mm = json.loads(json.dumps(s)), json.loads(json.dumps(s))
    p = deg["robot_state"]["joint_state"]
    p["position"] = [x * DEG for x in p["position"]]
    assert any("degrees" in n for n in M.arm_scene_read(deg)["notes"]) and not any("degrees" in n or "mm?" in n for n in M.arm_scene_read(s)["notes"])
    for o in (*mm["world"]["collision_objects"], mm["robot_state"]["attached_collision_objects"][0]["object"]):
        o["pose"]["position"] = {k: v * 1e3 for k, v in o["pose"]["position"].items()}
        for x in o["primitives"]:
            x["dimensions"] = [v * 1e3 for v in x["dimensions"]]
    notes = M.arm_scene_read(mm)["notes"]
    assert all(any(n.startswith(k + ":") and "in mm?" in n for n in notes) for k in ("wall", "box"))


def test_what_the_scene_reader_does_not_understand_is_named_or_refused():
    here = {"position": {"x": 0, "y": 0, "z": 0}, "orientation": {"x": 0, "y": 0, "z": 0, "w": 1}}
    zeros = {**here, "orientation": {"x": 0, "y": 0, "z": 0, "w": 0}}

    def scene(**o):
        return {"world": {"collision_objects": [{"id": "a", "header": {"frame_id": "world"}, "pose": here, **o}]}}
    cyl = scene(primitives=[{"type": 3, "dimensions": [.4, .1]}, {"type": 1, "dimensions": [1, 1, 1]}], primitive_poses=[here, zeros])
    r = M.arm_scene_read(cyl)
    assert set(r["things"]) == {"a/1", "a/2"} and any("prism" in n for n in r["notes"]) and any("all zeros" in n for n in r["notes"])
    V = np.asarray(r["things"]["a/1"]["vertices"])[:64]
    edge = (V + np.roll(V, -1, axis=0)) / 2            # the flat sides lie on the cylinder, not inside it
    assert np.hypot(edge[:, 0], edge[:, 1]).min() == pytest.approx(.1) and np.ptp(np.asarray(r["things"]["a/1"]["vertices"])[:, 2]) == pytest.approx(.4)
    r = M.arm_scene_read({**scene(primitives=[{"type": 4, "dimensions": [1, 1]}], primitive_poses=[here], subframe_names=["x"], type={"key": "k"}),
                          "link_padding": [{"link_name": "x", "padding": .1}], "object_colors": []})
    assert r["things"] == {} and [u.split(" (")[0] for u in r["unread"]] == ["link_padding", "a: subframe_names", "a: type", "a primitives[0]: type 4", "a: it has no shape that is read"]
    assert "frame" in M.arm_scene_read(scene(header={"frame_id": "camera"}))["unread"][0] and "operation" in M.arm_scene_read(scene(operation=1))["unread"][0]
    for bad in (scene(pose={"orientation": {"x": 1, "w": 1}}), scene(primitives=[{"type": 1, "dimensions": [1, 1]}]), scene(id=""),
                scene(primitives=[{"type": 2, "dimensions": [math.nan]}]), {"robot_state": {"joint_state": {"name": ["a"], "position": []}}},
                {"allowed_collision_matrix": {"entry_names": ["a", "b"], "entry_values": [{"enabled": [0, 1]}, {"enabled": [0, 0]}]}}, "text", {"world": [1]}):
        with pytest.raises(ValueError):
            M.arm_scene_read(bad)


def test_a_plane_of_the_message_is_turned_and_moved_right():
    r = M.arm_scene_read({"world": {"collision_objects": [{"id": "p", "planes": [{"coef": [0, 2, 0, -1]}], "plane_poses": [{"position": {"x": 0, "y": .1, "z": 0}, "orientation": {"x": 0, "y": 0, "z": 0, "w": 1}}]}]}})
    T = r["things"]["p"]["plane"]                      # 2 y - 1 = 0, moved by 0.1
    assert T[:3, 2] == pytest.approx([0, 1, 0]) and T[1, 3] == pytest.approx(.6) and any("thin" in n for n in r["notes"])


def test_the_scene_for_an_arm_from_a_file_names_its_own_tip_link():
    arm = AK.arm_from_urdf(REAL, tip_link="e")
    s = M.arm_scene_write(arm, {"b x": {"box": (.1, .1, .1), "pose": np.eye(4)}}, [.1, .2])["msg"]
    assert s["robot_state"]["joint_state"]["name"] == ["j 1", "j2"] and s["allowed_collision_matrix"]["entry_names"] == []
    with pytest.raises(ValueError, match="same name"):
        M.arm_scene_write(AK.arm_preset(), {"link_1": {"box": (.1, .1, .1), "pose": np.eye(4)}})
    with pytest.raises(ValueError, match="radius_m"):
        M.arm_scene_write(arm, {"c": {"points": np.zeros((2, 3))}})


def test_the_form_is_that_of_the_other_messages(monkeypatch):
    E, arm, things = _cell(monkeypatch)
    m = M.arm_scene_write(arm, things, E.HOME)
    assert set(m) == {"type", "msg", "notes"} and m["type"] == "moveit_msgs/msg/PlanningScene"
    whole, bare = M.arm_scene_read(m), M.arm_scene_read(m["msg"])
    assert whole["allowed"] == bare["allowed"] and set(whole["things"]) == set(bare["things"]) == set(things) and whole["unread"] == ()
    with pytest.raises(ValueError, match="not a PlanningScene"):
        M.arm_scene_read({"type": "sensor_msgs/msg/Image", "msg": {}})
    ros = pytest.importorskip("bridge_ros")            # branch feat/bridges
    back = ros.ros_from_text(ros.ros_text(m, "/planning_scene"))
    assert back["msg"] == json.loads(json.dumps(m["msg"])) and set(M.arm_scene_read(back)["things"]) == set(things)
    names = M.arm_urdf_write(arm)["joint_names"]
    path = ros.ros_message({"joints": names, "positions": [E.HOME, E.HOME + .1], "times": [0, 1]}, "JointTrajectory", frame_id="world", angle="rad")
    assert tuple(path["msg"]["joint_names"]) == M.arm_scene_read(m)["joint_names"]
