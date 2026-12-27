# -*- coding: utf-8 -*-
"""armmoveit — the arm, what it holds and what stands around it in the public file and message forms that MoveIt reads.

Data only: text (URDF, SRDF) and plain dicts (the fields of ``moveit_msgs/PlanningScene``). Nothing of ROS is needed or called,
and nothing here moves a robot. The forms are those of the public descriptions: the URDF XML of ``urdfdom``, the SRDF of
``srdfdom``, the message files of ``moveit_msgs``, ``shape_msgs`` and ``geometry_msgs`` (ROS 2). Lengths are m, angles rad,
quaternions x, y, z, w.

What a form cannot say is named in ``notes``, what was not understood in ``unread``; neither is dropped without a word.
The names in this module are provisional (:data:`PROVISIONAL`).
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from html import escape

import numpy as np

from armkin import _TWO_PI, _check_arm, _finite, _hom

__all__ = ["arm_urdf_write", "arm_srdf_read", "arm_scene_write", "arm_scene_read"]
PROVISIONAL = tuple(__all__)

_BOX, _SPHERE, _CYLINDER = 1, 2, 3                    # shape_msgs/SolidPrimitive
_SCENE = "moveit_msgs/msg/PlanningScene"
_SIDES = 64                                            # of the prism that stands for a cylinder


# ---------------------------------------------------------------- names and numbers
def _namer(taken=()):
    """Names that XML, ROS and tf take, each once."""
    used = set(taken)

    def name(text: str) -> str:
        base = re.sub(r"\W", "_", str(text), flags=re.ASCII) or "part"
        out, k = base, 2
        while out in used:
            out, k = "%s_%d" % (base, k), k + 1
        used.add(out)
        return out
    return name


def _quoted(text: str) -> str:
    return '"%s"' % escape(" ".join(text.split()))


def _row(v) -> str:
    return " ".join(repr(float(x) + 0.0) for x in v)


def _rpy(R: np.ndarray) -> tuple:
    """Fixed-axis roll, pitch, yaw as in URDF; exact also where pitch is a quarter turn."""
    h = math.hypot(R[0, 0], R[1, 0])
    y = math.atan2(R[1, 0], R[0, 0]) if h > 1e-9 else 0.0
    c, s = math.cos(y), math.sin(y)
    p = math.atan2(-R[2, 0], c * R[0, 0] + s * R[1, 0])
    return math.atan2(s * R[0, 2] - c * R[1, 2], c * R[1, 1] - s * R[0, 1]), p, y


def _header(frame: str) -> dict:
    return {"stamp": {"sec": 0, "nanosec": 0}, "frame_id": frame}


def _pose_to(T: np.ndarray) -> dict:
    from scipy.spatial.transform import Rotation
    q = Rotation.from_matrix(T[:3, :3]).as_quat()
    q = -q if q[3] < 0 else q
    return {"position": dict(zip("xyz", map(float, T[:3, 3]))), "orientation": dict(zip("xyzw", map(float, q)))}


def _pose_from(what: str, pose, notes: list) -> np.ndarray:
    from scipy.spatial.transform import Rotation
    if pose is None:
        return np.eye(4)
    pose = _map(what, pose)
    at, turn = _map(what, pose.get("position") or {}), _map(what, pose.get("orientation") or {})
    p = _finite(what + " position", [at.get(k, 0.0) for k in "xyz"], (3,))
    q = _finite(what + " orientation", [turn.get(k, 0.0) for k in "xyzw"], (4,))
    n = float(np.linalg.norm(q))
    if n == 0:                                         # a message that was never filled in; MoveIt takes it as "not turned" too
        notes.append("%s: the orientation is all zeros; taken as not turned" % what)
        return _hom(None, p)
    if abs(n - 1) > 1e-3:
        raise ValueError("%s: the orientation is no unit quaternion x, y, z, w (length %.6g)" % (what, n))
    return _hom(Rotation.from_quat(q / n).as_matrix(), p)


def _map(what: str, x) -> Mapping:
    if not isinstance(x, Mapping):
        raise ValueError("%s must be a mapping, got %s" % (what, type(x).__name__))
    return x


def _list(what: str, x) -> Sequence:
    x = [] if x is None else x
    if isinstance(x, np.ndarray):
        x = x.tolist()
    if isinstance(x, (str, bytes)) or not isinstance(x, Sequence):
        raise ValueError("%s must be a list, got %s" % (what, type(x).__name__))
    return x


# ---------------------------------------------------------------- the arm as links and joints
def _links(arm: dict) -> dict:
    """Link names: ``frames`` base, one per joint, flange, tip; ``parts`` part -> link; ``joints``; ``fixed`` = never compared pairs."""
    name = _namer()
    world, base = name("world"), name(arm.get("base_link", "base_link"))
    moving = [name("link_%d" % (i + 1)) for i in range(arm["n"])]
    flange, tip = name(arm.get("tip_link", "flange")), name("tip")
    mine = {base: [], **{k: [] for k in moving}}
    parts, hand = {"tool": tip}, []
    for rod in arm.get("body") or ():
        if rod[0] in arm.get("rods", ()):
            parts[rod[0]] = name(rod[0])
            hand.append(parts[rod[0]])
            mine[parts[rod[0]]] = [rod]
        else:
            parts[rod[0]] = (base, *moving)[rod[1]]
            mine[parts[rod[0]]].append(rod)
    row = [base, *moving]
    fixed = [(a, b, "Adjacent") for a, b in zip(row, row[1:])]
    last = [moving[-1], *hand]
    fixed += [(a, b, "Adjacent") for i, a in enumerate(last) for b in last[i + 1:]]
    joint = _namer()
    return {"world": world, "base": base, "moving": moving, "flange": flange, "tip": tip, "parts": parts, "mine": mine, "hand": hand,
            "fixed": fixed, "joints": [joint(k) for k in arm["joint_names"]], "joint_namer": joint}


def _geometry(rods, place: np.ndarray) -> list:
    """A rod with round ends = a cylinder and two balls, as ``collision`` and ``visual``."""
    out = []
    for name, _, a, b, r in rods:
        a, b = (place[:3, :3] @ np.asarray(p, float) + place[:3, 3] for p in (a, b))
        long = float(np.linalg.norm(b - a))
        some = [(a, None, '<sphere radius="%r"/>' % float(r))]
        if long > 1e-9:
            from armkin import _z_to
            some += [(b, None, some[0][2]), ((a + b) / 2, _z_to((b - a) / long), '<cylinder radius="%r" length="%r"/>' % (float(r), long))]
        for p, R, shape in some:
            at = '<origin xyz="%s" rpy="%s"/>' % (_row(p), _row((0, 0, 0) if R is None else _rpy(R)))
            out += ["    <%s>%s<geometry>%s</geometry></%s>" % (k, at, shape, k) for k in ("visual", "collision")]
    return out


def arm_urdf_write(arm: dict, *, states=None) -> dict:
    """The arm as the text of a URDF, with an SRDF that names the group and the pairs of links not to be compared.

    ``urdf`` has the links ``world``, ``base_link``, ``link_1`` ..., ``flange`` and ``tip``; the frame of ``flange`` is that of the last
    link (``link_poses[-1]`` of :func:`armkin.arm_fk`), that of ``tip`` is the tip with its tool. The thick rods of ``arm["body"]`` become
    cylinders and balls that fill the same space, those of a gripper (``arm_with_rods``) a link of their own each. Read it again with
    ``arm_from_urdf(text, tip_link="tip")``: the same joint angles give the same tip.

    ``srdf`` has the group ``arm`` from the base to the tip and ``disable_collisions`` for neighbours and for what is fixed to each other.
    MoveIt knows only whole links, so pairs of rods on neighbours that ``arm_clearance`` does compare are lost there. ``states`` is a mapping
    name -> joint values in rad (named positions such as "home").

    Returned: ``urdf``, ``srdf``, ``links`` (part -> link), ``joint_names`` (letters outside A-Z, a-z, 0-9 and _ become _) and ``notes``: what the
    files do not say. What the arm holds is no part of them; see :func:`arm_scene_write`. They describe where things are, not the
    dynamics (no masses), and carry no safety function; a real arm needs the files of its maker and its own calibration."""
    _check_arm(arm)
    k = _links(arm)
    notes = ["no masses and no efforts are known: effort is written as 0, there is no <inertial>"]
    if not arm.get("body"):
        notes.append("the arm has no thickness (body): the links have no collision shape, so everything looks free")
    if arm.get("attached"):
        notes.append("held, not written here: %s (arm_scene_write)" % ", ".join(arm["attached"]))
    robot = _quoted(_namer()(arm.get("name", "arm")))
    out = ['<?xml version="1.0"?>', "<!-- lengths in m, angles in rad -->", "<robot name=%s>" % robot, '  <link name="%s"/>' % k["world"]]

    def link(name, rods=(), place=np.eye(4)):
        shape = _geometry(rods, place)
        out.extend(['  <link name="%s">' % name, *shape, "  </link>"] if shape else ['  <link name="%s"/>' % name])

    def joint(name, kind, parent, child, T, more=()):
        out.extend(['  <joint name="%s" type="%s">' % (name, kind), '    <parent link="%s"/>' % parent, '    <child link="%s"/>' % child,
                    '    <origin xyz="%s" rpy="%s"/>' % (_row(T[:3, 3]), _row(_rpy(T[:3, :3]))), *more, "  </joint>"])

    fix = k["joint_namer"]
    base = arm.get("base", np.eye(4))
    link(k["base"], k["mine"][k["base"]])
    joint(fix("world_to_base"), "fixed", k["world"], k["base"], base)
    parent, held = k["base"], np.linalg.inv(base)
    for i, (name, child) in enumerate(zip(k["joints"], k["moving"])):
        # the child sits on the axis of its joint: that is link i without its ``post``
        link(child, k["mine"][child], arm["post"][i])
        lo, hi = arm["limits"][i]
        slide, v = bool(arm["prismatic"][i]), float(arm["speed"][i])
        if np.isfinite((lo, hi)).all():
            kind, room = "prismatic" if slide else "revolute", 'lower="%r" upper="%r" ' % (float(lo), float(hi))
        elif slide or np.isfinite((lo, hi)).any():
            raise ValueError("arm_urdf_write: joint %r has the range (%g, %g); URDF needs both ends, set arm['limits']" % (name, lo, hi))
        else:
            kind, room = "continuous", ""
        if not np.isfinite(v):
            notes.append("joint %s: no speed limit is known; velocity is written as 0" % name)
            v = 0.0
        joint(name, kind, parent, child, held @ arm["pre"][i], ('    <axis xyz="0 0 1"/>', '    <limit %seffort="0" velocity="%r"/>' % (room, v)))
        parent, held = child, arm["post"][i]
    link(k["flange"])
    joint(fix("to_flange"), "fixed", parent, k["flange"], held)
    for name in k["hand"]:
        link(name, k["mine"][name])
        joint(fix("to_" + name), "fixed", k["flange"], name, np.eye(4))
    link(k["tip"])
    joint(fix("to_tip"), "fixed", k["flange"], k["tip"], arm["tool"])
    out.append("</robot>")

    s = ['<?xml version="1.0"?>', "<robot name=%s>" % robot, '  <group name="arm">',
         '    <chain base_link="%s" tip_link="%s"/>' % (k["base"], k["tip"]), "  </group>"]
    for name, q in (states or {}).items():
        q = _finite("states[%r]" % name, q, (arm["n"],))
        s += ['  <group_state name=%s group="arm">' % _quoted(str(name)),
              *('    <joint name="%s" value="%r"/>' % (j, float(v)) for j, v in zip(k["joints"], q)), "  </group_state>"]
    s += ['  <disable_collisions link1="%s" link2="%s" reason="%s"/>' % p for p in k["fixed"]] + ["</robot>"]
    return {"urdf": "\n".join(out) + "\n", "srdf": "\n".join(s) + "\n", "links": k["parts"], "joint_names": tuple(k["joints"]), "notes": notes}


def arm_srdf_read(xml) -> dict:
    """What an SRDF says about a robot: groups, named positions, end effectors and the pairs of links that are not compared.

    A ``str`` is the XML text itself; pass ``pathlib.Path`` for a file. Returned: ``name``, ``groups`` (name -> ``chains`` of (base, tip),
    ``joints``, ``links``, ``groups``), ``states`` ((group, name) -> joint -> value or values, rad and m), ``end_effectors``, ``virtual_joints``,
    ``passive_joints``, ``disabled`` (tuples link, link, reason), ``unread`` (elements and attributes that were not understood) and ``suspect``
    (values that look like degrees). Take ``base_link`` and ``tip_link`` for :func:`armkin.arm_from_urdf` from a chain."""
    from safe_xml import safe_xml_parse
    root = safe_xml_parse(xml, op="arm_srdf_read")
    if root.tag != "robot":
        raise ValueError("arm_srdf_read: the root element must be <robot>, got <%s>" % root.tag)
    out = {"name": root.get("name", ""), "groups": {}, "states": {}, "end_effectors": {}, "virtual_joints": {}, "passive_joints": [],
           "disabled": [], "unread": [], "suspect": []}

    def need(e, *keys):
        lost = [k for k in keys if not e.get(k)]
        if lost:
            raise ValueError("arm_srdf_read: <%s> (%s) lacks %s" % (e.tag, dict(e.attrib), ", ".join(lost)))
        return tuple(e.get(k) for k in keys)

    def rest(e, where, known, children=()):
        out["unread"] += ["%s@%s" % (where, k) for k in e.attrib if k not in known]
        out["unread"] += ["%s/%s" % (where, c.tag) for c in e if c.tag not in children]

    rest(root, "robot", ("name", "version"), ("group", "group_state", "end_effector", "virtual_joint", "passive_joint", "disable_collisions"))
    for e in root:
        if e.tag == "group":
            name, = need(e, "name")
            g = out["groups"].setdefault(name, {"chains": [], "joints": [], "links": [], "groups": []})
            rest(e, "group %s" % name, ("name",), ("chain", "joint", "link", "group"))
            for c in e:
                if c.tag == "chain":
                    g["chains"].append(need(c, "base_link", "tip_link"))
                elif c.tag in ("joint", "link", "group"):
                    g[c.tag + "s"] += need(c, "name")
        elif e.tag == "group_state":
            group, name = need(e, "group", "name")
            rest(e, "group_state %s" % name, ("name", "group"), ("joint",))
            at = out["states"].setdefault((group, name), {})
            for c in e.findall("joint"):
                j, value = need(c, "name", "value")
                try:
                    v = [float(x) for x in value.split()]
                except ValueError:
                    v = []
                if not v or not np.isfinite(v).all():
                    raise ValueError("arm_srdf_read: state %r: the value %r of joint %r is no number" % (name, value, j))
                at[j] = v[0] if len(v) == 1 else tuple(v)
                if max(map(abs, v)) > 2 * _TWO_PI:
                    out["suspect"].append("state %s, joint %s: %s is more than two turns in rad; is it in degrees?" % (name, j, value))
        elif e.tag == "end_effector":
            name, = need(e, "name")
            out["end_effectors"][name] = {k: e.get(k) for k in ("parent_link", "group", "parent_group")}
            rest(e, "end_effector %s" % name, ("name", "parent_link", "group", "parent_group"))
        elif e.tag == "virtual_joint":
            name, = need(e, "name")
            out["virtual_joints"][name] = {k: e.get(k) for k in ("type", "parent_frame", "child_link")}
            rest(e, "virtual_joint %s" % name, ("name", "type", "parent_frame", "child_link"))
        elif e.tag == "passive_joint":
            out["passive_joints"] += need(e, "name")
            rest(e, "passive_joint", ("name",))
        elif e.tag == "disable_collisions":
            out["disabled"].append((*need(e, "link1", "link2"), e.get("reason", "")))
            rest(e, "disable_collisions", ("link1", "link2", "reason"))
    out["unread"] = tuple(dict.fromkeys(out["unread"]))
    return {**out, **{k: tuple(out[k]) for k in ("passive_joints", "disabled", "suspect")}}


# ---------------------------------------------------------------- things
def _object(name: str, x: Mapping, frame: str, pose=None) -> tuple[dict, list]:
    """One thing as a CollisionObject, and what that does not say."""
    from armcell import _check_things
    if pose is not None:
        x = {**x, "pose": pose} if "box" in x else x
    c, notes = _check_things({name: x})[0][name], []
    where = np.eye(4) if pose is None else pose
    o = {"header": _header(frame), "id": name, "pose": _pose_to(where), "primitives": [], "primitive_poses": [], "meshes": [], "mesh_poses": [],
         "planes": [], "plane_poses": [], "subframe_names": [], "subframe_poses": [], "operation": 0}
    here = _pose_to(np.eye(4))
    if c["kind"] == "box":
        o["pose"] = _pose_to(c["pose"])
        o["primitives"], o["primitive_poses"] = [{"type": _BOX, "dimensions": (2 * c["half"]).tolist()}], [here]
    elif c["kind"] == "plane":
        o["pose"] = _pose_to(c["pose"])
        o["planes"], o["plane_poses"] = [{"coef": [0.0, 0.0, 1.0, 0.0]}], [here]
        notes.append("%s: solid below the plane here, but only a thin plane for MoveIt: what lies wholly behind it is not seen there" % name)
    elif c["kind"] == "points":
        if not c["radius"] > 0:
            raise ValueError("arm_scene_write: %r is points without a size; give radius_m, they become balls" % name)
        P = np.asarray(x["points"], float)
        o["primitives"] = [{"type": _SPHERE, "dimensions": [float(c["radius"])]} for _ in P]
        o["primitive_poses"] = [_pose_to(_hom(None, p)) for p in P]
        if len(P) > 1000:
            notes.append("%s: %d single balls; a cloud this large is slow there" % (name, len(P)))
    else:
        V, F = np.asarray(x["vertices"], float), np.asarray(x["faces"])
        o["meshes"] = [{"triangles": [{"vertex_indices": f} for f in F.tolist()], "vertices": [dict(zip("xyz", v)) for v in V.tolist()]}]
        o["mesh_poses"] = [here]
        if not c["solid"]:
            notes.append("%s: the surface is open; what lies behind it is not known" % name)
    return o, notes


def arm_scene_write(arm: dict, things=None, q_rad=None, *, leave_out=(), frame: str = "world") -> dict:
    """The things around the arm and what it holds, in the fields of MoveIt's ``PlanningScene`` message (a dict of plain numbers).

    ``json.dumps`` of ``msg`` is also YAML, for example for ``ros2 topic pub --once /planning_scene moveit_msgs/msg/PlanningScene``. ``things`` as in
    ``arm_clearance``; ``frame`` is the frame they are given in. ``q_rad`` is where the arm stands. ``leave_out``: pairs (part, thing) that may touch.
    It belongs to the URDF of :func:`arm_urdf_write`, whose links it names; for an arm of ``arm_from_urdf`` to the original file, of which only the tip
    link is known here.

    A held part (``arm_attach``) becomes an attached object at the flange with ``touch_links``: what it was allowed to touch. The scene is a change
    (``is_diff``) that adds; the allowed pairs in it are complete, since MoveIt puts them in place of its own.

    Returned: ``type``, ``msg`` (the message) and ``notes`` with what the message does not say (room for slip, for example): the form of ``ros_message``, so
    ``ros_text`` sends it on. A path of joint angles is a message of its own: ``ros_message(..., "JointTrajectory")`` with the ``joint_names`` of
    :func:`arm_urdf_write`."""
    from armcell import _by_name
    _check_arm(arm)
    things = {} if things is None else things
    if not isinstance(things, Mapping):
        raise ValueError("arm_scene_write: things must be a mapping name -> thing, got %s" % type(things).__name__)
    if not isinstance(frame, str) or not frame:
        raise ValueError("arm_scene_write: frame must be the name of a frame, got %r" % (frame,))
    k, own = _links(arm), "tip_link" not in arm
    notes, objects, held, pairs = [], [], [], set()
    all_links = [*k["mine"], *(() if not own else (k["flange"], k["tip"]))]
    clash = [n for n in (*things, *arm.get("attached", ())) if n in all_links]
    if clash:
        raise ValueError("arm_scene_write: %s: a thing and a link have the same name; MoveIt cannot tell them apart" % ", ".join(clash))
    for name, x in things.items():
        o, said = _object(name, x, frame)
        objects.append(o)
        notes += said
    for name, x in arm.get("attached", {}).items():
        o, said = _object(name, x["shape"], k["flange"], x["link_pose"])
        notes += said
        links = []
        for t in x["touch"]:
            if t in things or t in arm["attached"]:
                pairs.add((name, t))
            elif t in k["parts"]:
                links.append(k["parts"][t])
                if t != "tool" and k["parts"][t] not in k["hand"]:
                    notes.append("%s may touch %s here, but all of the link %s there" % (name, t, k["parts"][t]))
            else:
                notes.append("%s: %r, which it may touch, is not in this scene" % (name, t))
        held.append({"link_name": k["flange"], "object": o, "touch_links": list(dict.fromkeys(links)), "weight": 0.0})
        if x["slip_extra_m"]:
            notes.append("%s: written with its true shape; the room for slip (%.1f mm) is not in the scene" % (name, 1e3 * x["slip_extra_m"]))
        notes.append("%s: the weight is not known; 0 is written" % name)
    wrong = [p for p in leave_out if len(p) != 2 or p[1] not in things] if not isinstance(leave_out, str) else [leave_out]
    if wrong:
        raise ValueError("arm_scene_write: leave_out must be pairs (part, thing), got %s" % (wrong,))
    rods = {r[0]: n for n, x in arm.get("attached", {}).items() for r in x["rods"]}
    for p, t in _by_name(arm, leave_out):
        link = rods.get(p, k["parts"].get(p))
        if link is None:
            raise ValueError("arm_scene_write: leave_out names %r; the parts are %s" % (p, tuple(k["parts"])))
        pairs.add((link, t))
        if link not in k["hand"] and link not in rods.values() and p != "tool":
            notes.append("%s and %s: MoveIt allows it to all of the link %s" % (p, t, link))
    acm = {"entry_names": [], "entry_values": [], "default_entry_names": [], "default_entry_values": []}
    if own:
        pairs |= {p[:2] for p in k["fixed"]}
        names = [*all_links, *things, *arm.get("attached", ())]
        at = {n: i for i, n in enumerate(names)}
        ok = np.zeros((len(names), len(names)), bool)
        for a, b in pairs:
            ok[at[a], at[b]] = ok[at[b], at[a]] = True
        acm.update(entry_names=names, entry_values=[{"enabled": r} for r in ok.tolist()])
    elif pairs:
        notes.append("not written, since the links between are not known here: may touch %s" % sorted(pairs))
    state = {"joint_state": {"header": _header(frame), "name": [], "position": [], "velocity": [], "effort": []},
             "attached_collision_objects": held, "is_diff": True}
    if q_rad is not None:
        q = _finite("q_rad", q_rad, (arm["n"],))
        state["joint_state"].update(name=list(k["joints"]) if own else list(arm["joint_names"]), position=q.tolist())
    elif held:
        notes.append("no q_rad: the held part goes to wherever the robot stands")
    return {"type": _SCENE, "msg": {"name": "fullseye", "robot_model_name": _namer()(arm.get("name", "arm")) if own else arm["name"], "robot_state": state,
                      "allowed_collision_matrix": acm, "world": {"collision_objects": objects}, "is_diff": True}, "notes": notes}


def _prism(what: str, dims) -> dict:
    """Triangles of a prism round a cylinder (height, radius): never too small."""
    h, r = _finite(what, dims, (2,))
    if not (h > 0 and r > 0):
        raise ValueError("%s must be above 0, got %s" % (what, dims))
    n, t = _SIDES, np.arange(_SIDES) * _TWO_PI / _SIDES
    ring = np.stack([np.cos(t), np.sin(t)], 1) * r / math.cos(math.pi / n)
    V = np.concatenate([np.column_stack([ring, np.full(n, z)]) for z in (-h / 2, h / 2)] + [[[0, 0, -h / 2], [0, 0, h / 2]]])
    i, j = np.arange(n), (np.arange(n) + 1) % n
    F = np.concatenate([np.stack(f, 1) for f in ((i, j, n + j), (i, n + j, n + i), (j, i, 0 * i + 2 * n), (n + i, n + j, 0 * i + 2 * n + 1))])
    return {"vertices": V, "faces": F}


def _shapes(o: Mapping, what: str, notes: list, unread: list) -> list:
    """The shapes of a CollisionObject as pairs (thing without its place, its place in the object)."""
    out = []
    balls: dict = {}
    for kind in ("primitives", "meshes", "planes"):
        shapes = _list("%s %s" % (what, kind), o.get(kind))
        poses = _list("%s poses" % what, o.get(kind[:-1] + "_poses" if kind != "meshes" else "mesh_poses"))
        if len(poses) not in (0, len(shapes)):
            raise ValueError("%s: %d %s but %d poses" % (what, len(shapes), kind, len(poses)))
        for i, s in enumerate(shapes):
            tag = "%s %s[%d]" % (what, kind, i)
            s, T = _map(tag, s), _pose_from(tag, poses[i] if len(poses) else None, notes)
            if kind == "meshes":
                V = [[_map(tag, v).get(c) for c in "xyz"] for v in _list(tag, s.get("vertices"))]
                F = [_map(tag, f).get("vertex_indices") for f in _list(tag, s.get("triangles"))]
                V = _finite(tag + " vertices", V)
                out.append(({"vertices": V, "faces": np.asarray(F)}, T))
            elif kind == "planes":
                c = _finite(tag + " coef", s.get("coef"), (4,))
                n = float(np.linalg.norm(c[:3]))
                if n < 1e-12:
                    raise ValueError("%s: the normal is zero" % tag)
                from armkin import _z_to
                notes.append("%s: MoveIt means a thin plane; here everything below it is solid" % tag)
                out.append(({"plane": None}, T @ _hom(_z_to(c[:3] / n), -c[3] * c[:3] / n ** 2)))
            else:
                size = _finite(tag + " dimensions", s.get("dimensions"))
                kinds = {_BOX: 3, _SPHERE: 1, _CYLINDER: 2}
                if s.get("type") not in kinds:
                    unread.append("%s: type %r (box, sphere and cylinder are read)" % (tag, s.get("type")))
                    continue
                if size.shape != (kinds[s["type"]],) or not (size > 0).all():
                    raise ValueError("%s: dimensions %s do not fit the type %s" % (tag, size.tolist(), s["type"]))
                if s["type"] == _BOX:
                    out.append(({"box": tuple(size.tolist())}, T))
                elif s["type"] == _SPHERE:
                    balls.setdefault(float(size[0]), []).append(T[:3, 3])
                else:
                    notes.append("%s: the cylinder became a prism with %d sides round it, at most %.3g mm larger" % (
                        tag, _SIDES, 1e3 * size[1] * (1 / math.cos(math.pi / _SIDES) - 1)))
                    out.append((_prism(tag, size), T))
    return out + [({"points": np.array(P), "radius_m": r}, np.eye(4)) for r, P in balls.items()]


def _placed(shape: dict, T: np.ndarray) -> dict:
    if "box" in shape:
        return {**shape, "pose": T}
    if "plane" in shape:
        return {"plane": T}
    key = "points" if "points" in shape else "vertices"
    return {**shape, key: np.asarray(shape[key]) @ T[:3, :3].T + T[:3, 3]}


#: What is read of each message; anything else that is not empty is named in ``unread``.
_READ = {"scene": {"name", "robot_model_name", "robot_state", "allowed_collision_matrix", "world", "is_diff"},
         "robot_state": {"joint_state", "attached_collision_objects", "is_diff"}, "joint_state": {"header", "name", "position"},
         "world": {"collision_objects"}, "acm": {"entry_names", "entry_values"},
         "object": {"header", "id", "pose", "primitives", "primitive_poses", "meshes", "mesh_poses", "planes", "plane_poses", "operation"},
         "attached": {"link_name", "object", "touch_links"}}


def _filled(x) -> bool:
    """Does a field say anything, that is, is it more than the default of its type?"""
    if isinstance(x, Mapping):
        return any(_filled(v) for k, v in x.items() if not (k == "w" and v == 1))
    if isinstance(x, (str, bytes)):
        return bool(x)
    if isinstance(x, (Sequence, np.ndarray)):
        return len(x) > 0
    return bool(x)


def arm_scene_read(scene, *, frame: str = "world") -> dict:
    """What a ``PlanningScene`` message says (a dict, for example from ``json.load``), as ``things`` for ``arm_clearance`` and held parts.

    ``scene`` is the message itself or, as from :func:`arm_scene_write` and ``ros_from_text``, a dict with ``type`` and ``msg``.

    Returned: ``things``; ``attached`` (name -> ``shape``, ``pose`` as seen from the link, ``link``, ``touch`` = names of links); ``q_rad`` with ``joint_names``
    (None if not given); ``allowed``, the pairs that may touch; ``unread``, everything that is filled in but not understood, by name; ``notes``. An
    object of several shapes gives several things, ``name/1``, ``name/2`` ... A held part goes to the arm with
    ``arm_attach(arm, name, x["shape"], inv(arm["tool"]) @ x["pose"])`` if ``x["link"]`` is the last link.

    Objects in another frame than ``frame`` are named in ``unread``, not placed by guess: something that is there would then be missing, so look at
    ``unread`` before a gap is believed. Cylinders become prisms round them; cones and octomaps are not read. Values that look like mm or degrees are
    named in ``notes``."""
    scene = _map("arm_scene_read: scene", scene)
    if "msg" in scene:
        if scene.get("type", _SCENE) not in (_SCENE, "moveit_msgs/PlanningScene"):
            raise ValueError("arm_scene_read: the message is a %r, not a PlanningScene" % (scene["type"],))
        scene = _map("arm_scene_read: msg", scene["msg"])
    unread, notes = [], []

    def rest(what, x, kind):
        unread.extend("%s: %s" % (what, k) if what else str(k) for k, v in x.items() if k not in _READ[kind] and _filled(v))

    def objects(o, what, home):
        rest(what, o, "object")
        head = _map(what, o.get("header") or {}).get("frame_id") or home
        if head != home:
            unread.append("%s: it is given in the frame %r, not %r" % (what, head, home))
            return []
        if o.get("operation") not in (None, 0, b"\x00", "\x00"):
            unread.append("%s: operation %r (only ADD = 0 is read)" % (what, o["operation"]))
            return []
        T = _pose_from(what, o.get("pose"), notes)
        some = _shapes(o, what, notes, unread)
        if not some:
            unread.append("%s: it has no shape that is read" % what)
        big = [v for s, P in some for v in (np.abs(P[:3, 3]).max(), np.max(s.get("box", 0)), s.get("radius_m", 0),
                                            np.abs(s["vertices"]).max() if "vertices" in s else 0, np.abs(s["points"]).max() if "points" in s else 0)]
        if max([*big, np.abs(T[:3, 3]).max()]) > 20:
            notes.append("%s: more than 20 m large or away; is it in mm? The message is in m" % what)
        return [(s, T @ P) for s, P in some]

    def named(name, some):
        return [(name if len(some) == 1 else "%s/%d" % (name, i + 1), *x) for i, x in enumerate(some)]

    def ident(o, what):
        name = o.get("id")
        if not isinstance(name, str) or not name:
            raise ValueError("arm_scene_read: %s has no id" % what)
        return name

    rest("", scene, "scene")
    world, state = (_map(k, scene.get(k) or {}) for k in ("world", "robot_state"))
    rest("world", world, "world")
    rest("robot_state", state, "robot_state")
    things, attached = {}, {}

    def put(into, key, x):
        if key in things or key in attached:
            raise ValueError("arm_scene_read: two objects are called %r" % key)
        into[key] = x

    for o in _list("collision_objects", world.get("collision_objects")):
        o = _map("collision object", o)
        name = ident(o, "a collision object")
        for key, s, T in named(name, objects(o, name, frame)):
            put(things, key, _placed(s, T))
    for a in _list("attached_collision_objects", state.get("attached_collision_objects")):
        a = _map("attached object", a)
        o, link = _map("attached object", a.get("object") or {}), a.get("link_name")
        name = ident(o, "an attached object")
        if not link:
            raise ValueError("arm_scene_read: attached object %r names no link" % name)
        rest(name, a, "attached")
        for key, s, T in named(name, objects(o, name, link)):
            if "plane" in s:
                unread.append("%s: a plane cannot be held" % key)
                continue
            if "box" not in s:
                s, T = _placed(s, T), np.eye(4)
            put(attached, key, {"shape": s, "pose": T, "link": link, "touch": tuple(_list(name, a.get("touch_links")))})
    joints = _map("joint_state", state.get("joint_state") or {})
    rest("joint_state", joints, "joint_state")
    names, q = tuple(_list("joint names", joints.get("name"))), _list("joint positions", joints.get("position"))
    if len(names) != len(q):
        raise ValueError("arm_scene_read: %d joint names but %d positions" % (len(names), len(q)))
    q = _finite("joint positions", q) if names else None
    if names and np.abs(q).max() > 2 * _TWO_PI:
        notes.append("joint positions of more than two turns (%s); are they in degrees? The message is in rad" % ", ".join(
            n for n, v in zip(names, q) if abs(v) > 2 * _TWO_PI))
    acm = _map("allowed_collision_matrix", scene.get("allowed_collision_matrix") or {})
    rest("allowed_collision_matrix", acm, "acm")
    who = _list("entry_names", acm.get("entry_names"))
    rows = [_list("enabled", _map("entry", r).get("enabled")) for r in _list("entry_values", acm.get("entry_values"))]
    if len(rows) != len(who) or any(len(r) != len(who) for r in rows):
        raise ValueError("arm_scene_read: the allowed_collision_matrix is not square with one row per name")
    ok = np.array(rows, bool).reshape(len(who), len(who))
    if (ok != ok.T).any():
        raise ValueError("arm_scene_read: the allowed_collision_matrix is not symmetric")
    allowed = tuple((who[i], who[j]) for i, j in zip(*np.nonzero(np.triu(ok, 1))))
    return {"things": things, "attached": attached, "q_rad": q, "joint_names": names, "allowed": allowed, "unread": tuple(unread), "notes": notes}
