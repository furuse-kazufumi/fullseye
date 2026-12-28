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

from armkin import _TWO_PI, _check_arm, _finite, _hom, _positive

__all__ = ["arm_urdf_write", "arm_srdf_read", "arm_scene_write", "arm_scene_read"]
PROVISIONAL = tuple(__all__)

_BOX, _SPHERE, _CYLINDER = 1, 2, 3                    # shape_msgs/SolidPrimitive
_SCENE = "moveit_msgs/msg/PlanningScene"
_SIDES = 64                                            # of the prism that stands for a cylinder


# ---------------------------------------------------------------- names and numbers
def _namer(taken=()):
    """Names that are used once each. Names of a file are kept as they are (``keep``); others get only what ROS and tf take everywhere."""
    used = set(taken)

    def name(text: str, keep: bool = False) -> str:
        base = str(text) if keep else re.sub(r"\W", "_", str(text), flags=re.ASCII) or "part"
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


def _pose_from(what: str, pose, notes: list, missing: str = "") -> np.ndarray:
    """A geometry_msgs/Pose. A part that is not there has the value a new message has, and is noted; unknown and half filled ones are refused."""
    from scipy.spatial.transform import Rotation
    if pose is None:
        if missing:
            notes.append("%s: %s" % (what, missing))
        return np.eye(4)
    pose = _map(what, pose)
    if set(pose) - {"position", "orientation"}:
        raise ValueError("%s: a pose has position and orientation, not %s" % (what, ", ".join(sorted(map(str, set(pose) - {"position", "orientation"})))))
    p, q = np.zeros(3), np.array([0.0, 0, 0, 1])
    if pose.get("position") is None:
        notes.append("%s: no position is given; taken as 0, 0, 0" % what)
    else:
        p = _xyz(what + " position", pose["position"], notes=notes)
    if pose.get("orientation") is None:
        notes.append("%s: no orientation is given; taken as not turned" % what)
    else:
        q = _xyz(what + " orientation", pose["orientation"], "xyzw", notes)
    n = float(np.linalg.norm(q))
    if n == 0:                                         # a message that was never filled in; MoveIt takes it as "not turned" too
        notes.append("%s: the orientation is all zeros; taken as not turned" % what)
        return _hom(None, p)
    if abs(n - 1) > 1e-3:
        raise ValueError("%s: the orientation is no unit quaternion x, y, z, w (length %.6g)" % (what, n))
    return _hom(Rotation.from_quat(q / n).as_matrix(), p)


def _numbers(what: str, x, n: int | None = None) -> np.ndarray:
    """A list of finite numbers. Text and true/false are no numbers, whatever numpy makes of them."""
    x = _list(what, x)
    if any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating)) for v in x):
        raise ValueError("%s must be numbers, got %s" % (what, str(list(x))[:80]))
    if n is not None and len(x) != n:
        raise ValueError("%s must be %d numbers, got %d" % (what, n, len(x)))
    return _finite(what, np.array(x, float))


def _xyz(what: str, x, keys: str = "xyz", notes: list | None = None) -> np.ndarray:
    """The fields x, y, z (w). With ``notes`` a missing one has the value of a new message (0, w 1), and is noted; else it is refused."""
    x = _map(what, x)
    lost = [k for k in keys if k not in x]
    if lost and notes is not None and not set(x) - set(keys):
        notes.append("%s: %s not given; taken as in a new message (0, w 1)" % (what, ", ".join(lost)))
        x = {**{k: float(k == "w") for k in lost}, **x}
    if set(x) != set(keys):
        raise ValueError("%s must have the fields %s, got %s" % (what, ", ".join(keys), ", ".join(map(str, x)) or "none"))
    return _numbers(what, [x[k] for k in keys])


def _true(what: str, x) -> bool:
    """A bool of a message: true, false, 0 or 1. The text "false" would count as true elsewhere."""
    if isinstance(x, (bool, np.bool_)) or isinstance(x, (int, np.integer)) and x in (0, 1):
        return bool(x)
    raise ValueError("%s must be true or false, got %r" % (what, x))


def _names(what: str, x) -> tuple:
    x = tuple(_list(what, x))
    if any(not isinstance(k, str) or not k for k in x):
        raise ValueError("%s must be names, got %s" % (what, x))
    return x


def _once(what: str, names) -> tuple:
    twice = sorted({k for k in names if names.count(k) > 1})
    if twice:
        raise ValueError("%s: %s is there more than once" % (what, ", ".join(twice)))
    return names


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
def _links(arm: dict, r_tool: float) -> dict:
    """Link names: ``frames`` base, one per joint, flange, tip; ``parts`` part -> link; ``joints``; ``fixed`` = never compared pairs;
    ``renamed`` = names that had to be changed. ``rods`` are the parts of ``armpath._parts`` and ``at`` the link of each (None: held), since
    two parts can have one name."""
    from armpath import _parts
    read = "tip_link" in arm                           # its names are those of a file and stay; what is added gives way
    name, joint, renamed = _namer(), _namer(), {}
    base, flange = name(arm.get("base_link", "base_link"), read), name(arm.get("tip_link", "flange"), read)

    def new(text, what):
        out = name(text)
        if out != text:
            renamed[what] = out
        return out
    world = new("world", "world around the base")
    moving = [new("link_%d" % (i + 1), "link %d" % (i + 1)) for i in range(arm["n"])]
    tip = new("tip", "tip of the tool")
    mine, rods = {base: [], **{k: [] for k in moving}, tip: []}, _parts(arm, r_tool)
    parts, hand, at, notes = {}, [], [], []
    for p in rods:
        if p.kind == "held":
            at.append(None)
            continue
        if p.kind in ("tool", "mount"):
            link = tip
        elif p.name in arm.get("rods", ()) and p.link == arm["n"]:
            link = new(p.name, p.name)
            hand.append(link)
        else:
            link = (base, *moving)[p.link]
        at.append(link)
        if parts.get(p.name, link) != link:
            notes.append("several parts are called %r: one is on the link %s, one on %s" % (p.name, parts[p.name], link))
        parts[p.name] = link
        mine.setdefault(link, []).append(p)
    parts = {"tool": tip, "tool mount": tip, **parts}
    row = [base, *moving]
    fixed = [(a, b, "Adjacent") for a, b in zip(row, row[1:])]
    last = [moving[-1], *hand, *([tip] if mine[tip] else [])]
    fixed += [(a, b, "Adjacent") for i, a in enumerate(last) for b in last[i + 1:]]
    if arm.get("body"):                                # what always overlaps by design is no collision here; there it would be one for ever
        from armpath import _gap_rows
        lim = np.where(np.isfinite(arm["limits"]), arm["limits"], 0.0)
        _, info, _ = _gap_rows({**arm, "attached": {}}, lim.mean(axis=1), None, None, None, r_tool, None, None)
        some = {**{pair: "share a joint" for pair, seam in info["ids"][1].items() if seam is not None},
                **{pair: "overlap in every position" for pair, x in info["ids"][0].items() if x < 0}}
        at_own = [x for x in at if x is not None]      # the numbers without held parts
        done = {frozenset(p[:2]) for p in fixed}
        for (i, j), why in sorted(some.items()):
            a, b = at_own[i], at_own[j]
            if a != b and frozenset((a, b)) not in done:
                done.add(frozenset((a, b)))
                fixed.append((a, b, "Default"))
                notes.append("%s and %s %s: the links %s and %s are never compared there" % (info["names"][i], info["names"][j], why, a, b))
    joints = [joint(k, True) for k in _once("the joint names of the arm", tuple(map(str, arm["joint_names"])))]
    return {"world": world, "base": base, "moving": moving, "flange": flange, "tip": tip, "parts": parts, "mine": mine, "hand": hand, "rods": rods, "at": at, "notes": notes,
            "fixed": fixed, "joints": joints, "joint_namer": joint, "renamed": renamed}


def _geometry(rods, place: np.ndarray) -> list:
    """A rod with round ends = a cylinder and two balls, as ``collision`` and ``visual``."""
    out = []
    for rod in rods:
        r = rod.r
        a, b = (place[:3, :3] @ np.asarray(p, float) + place[:3, 3] for p in (rod.a, rod.b))
        long = float(np.linalg.norm(b - a))
        some = [(a, None, '<sphere radius="%r"/>' % float(r))]
        if long > 1e-9:
            from armkin import _z_to
            some += [(b, None, some[0][2]), ((a + b) / 2, _z_to((b - a) / long), '<cylinder radius="%r" length="%r"/>' % (float(r), long))]
        for p, R, shape in some:
            at = '<origin xyz="%s" rpy="%s"/>' % (_row(p), _row((0, 0, 0) if R is None else _rpy(R)))
            out += ["    <%s>%s<geometry>%s</geometry></%s>" % (k, at, shape, k) for k in ("visual", "collision")]
    return out


def _renamed(k: dict) -> list:
    return ["%s: its link is called %s" % x for x in k["renamed"].items()]


def _tool_words(k: dict, r_tool: float, what: str) -> list:
    some = [p for p in k["rods"] if p.kind in ("tool", "mount")]
    return [what % (" and ".join(p.name for p in some), r_tool * 1e3)] if some else []


def arm_urdf_write(arm: dict, *, states=None, tool_radius_m: float = 0.005) -> dict:
    """The arm as the text of a URDF, with an SRDF that names the group and the pairs of links not to be compared.

    ``urdf`` has the links ``world``, ``base_link``, ``link_1`` ..., ``flange`` and ``tip``; the frame of ``flange`` is that of the last
    link (``link_poses[-1]`` of :func:`armkin.arm_fk`), that of ``tip`` is the tip with its tool. The thick rods of ``arm["body"]`` become
    cylinders and balls that fill the same space, those of a gripper (``arm_with_rods``) a link of their own each. The tool, from where it starts to
    its tip, and what holds it (``tool mount``) are shapes of ``tip``, as thick as ``tool_radius_m`` says (as in ``arm_clearance``). Read it again with
    ``arm_from_urdf(text, tip_link="tip")``: the same joint angles give the same tip.

    ``srdf`` has the group ``arm`` from the base to the tip and ``disable_collisions`` for neighbours and for what is fixed to each other.
    MoveIt knows only whole links, so pairs of rods on neighbours that ``arm_clearance`` does compare are lost there. So are links that are no
    neighbours but share a joint or overlap in every position, as a tool at a wrist; ``notes`` names those. ``states`` is a mapping
    name -> joint values in rad (named positions such as "home").

    Returned: ``urdf``, ``srdf``, ``links`` (part -> link), ``joint_names``, ``notes`` (what the files do not say) and ``renamed``. Joint names, and the base and
    tip links of an arm that was read from a file, keep their names. What is added gets a free name of letters, digits and _; where that is not the
    name it had, ``renamed`` has both. What the arm holds is no part of them; see :func:`arm_scene_write`. They describe where things are, not the
    dynamics (no masses), and carry no safety function; a real arm needs the files of its maker and its own calibration."""
    arm = _check_arm(arm)
    r_tool = _positive("tool_radius_m", tool_radius_m)
    k = _links(arm, r_tool)
    notes = ["no masses and no efforts are known: effort is written as 0, there is no <inertial>"]
    if not arm.get("body"):
        notes.append("the arm has no thickness (body): the links have no collision shape, so everything looks free" + (" but the tool" if k["mine"][k["tip"]] else ""))
    notes += _tool_words(k, r_tool, "%s: written as straight rods of radius %g mm (tool_radius_m); a thicker or bent one is not known here") + k["notes"]
    if arm.get("attached"):
        notes.append("held, not written here: %s (arm_scene_write)" % ", ".join(arm["attached"]))
    notes += _renamed(k)
    robot = _quoted(str(arm.get("name", "arm")))
    out = ['<?xml version="1.0"?>', "<!-- lengths in m, angles in rad -->", "<robot name=%s>" % robot, "  <link name=%s/>" % _quoted(k["world"])]

    def link(name, rods=(), place=np.eye(4)):
        shape = _geometry(rods, place)
        out.extend(["  <link name=%s>" % _quoted(name), *shape, "  </link>"] if shape else ["  <link name=%s/>" % _quoted(name)])

    def joint(name, kind, parent, child, T, more=()):
        out.extend(['  <joint name=%s type="%s">' % (_quoted(name), kind), "    <parent link=%s/>" % _quoted(parent), "    <child link=%s/>" % _quoted(child),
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
    link(k["tip"], k["mine"][k["tip"]], np.linalg.inv(arm["tool"]))
    joint(fix("to_tip"), "fixed", k["flange"], k["tip"], arm["tool"])
    out.append("</robot>")

    s = ['<?xml version="1.0"?>', "<robot name=%s>" % robot, '  <group name="arm">',
         "    <chain base_link=%s tip_link=%s/>" % (_quoted(k["base"]), _quoted(k["tip"])), "  </group>"]
    for name, q in (states or {}).items():
        q = _finite("states[%r]" % name, q, (arm["n"],))
        s += ['  <group_state name=%s group="arm">' % _quoted(str(name)),
              *('    <joint name=%s value="%r"/>' % (_quoted(j), float(v)) for j, v in zip(k["joints"], q)), "  </group_state>"]
    s += ["  <disable_collisions link1=%s link2=%s reason=%s/>" % tuple(map(_quoted, p)) for p in k["fixed"]] + ["</robot>"]
    return {"urdf": "\n".join(out) + "\n", "srdf": "\n".join(s) + "\n", "links": k["parts"], "joint_names": tuple(k["joints"]), "renamed": k["renamed"],
            "notes": notes}


def arm_srdf_read(xml) -> dict:
    """What an SRDF says about a robot: groups, named positions, end effectors and the pairs of links that are not compared.

    A ``str`` is the XML text itself; pass ``pathlib.Path`` for a file. Returned: ``name``, ``groups`` (name -> ``chains`` of (base, tip),
    ``joints``, ``links``, ``groups``), ``states`` ((group, name) -> joint -> value or values, rad and m), ``end_effectors``, ``virtual_joints``,
    ``passive_joints``, ``disabled`` (tuples link, link, reason), ``unread`` (elements and attributes that were not understood) and ``suspect``
    (values that look like degrees). Take ``base_link`` and ``tip_link`` for :func:`armkin.arm_from_urdf` from a chain."""
    from safe_xml import safe_xml_parse
    try:
        root = safe_xml_parse(xml, op="arm_srdf_read")
    except SyntaxError as exc:                         # ElementTree's ParseError
        raise ValueError("arm_srdf_read: the text is empty or not well-formed XML (%s)" % exc) from exc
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
        out["unread"] += ["%s: text %r" % (where, t.strip()[:40]) for t in (e.text, *(c.tail for c in e)) if t and t.strip()]

    def put(into, key, x, what):
        if key in into:
            raise ValueError("arm_srdf_read: %s %r is there more than once" % (what, key))
        into[key] = x
        return x

    inside = {"chain": ("base_link", "tip_link"), "joint": ("name",), "link": ("name",), "group": ("name",)}
    rest(root, "robot", ("name", "version"), ("group", "group_state", "end_effector", "virtual_joint", "passive_joint", "disable_collisions"))
    for e in root:
        if e.tag == "group":
            name, = need(e, "name")
            g = put(out["groups"], name, {"chains": [], "joints": [], "links": [], "groups": []}, "group")
            rest(e, "group %s" % name, ("name",), tuple(inside))
            for c in e:
                if c.tag in inside:
                    x = need(c, *inside[c.tag])
                    rest(c, "group %s/%s %s" % (name, c.tag, x[-1]), inside[c.tag])
                    g[c.tag + "s"].append(x if c.tag == "chain" else x[0])
        elif e.tag == "group_state":
            group, name = need(e, "group", "name")
            rest(e, "group_state %s" % name, ("name", "group"), ("joint",))
            at = put(out["states"], (group, name), {}, "group_state")
            for c in e.findall("joint"):
                j, value = need(c, "name", "value")
                rest(c, "group_state %s/joint %s" % (name, j), ("name", "value"))
                try:
                    v = [float(x) for x in value.split()]
                except ValueError:
                    v = []
                if not v or not np.isfinite(v).all():
                    raise ValueError("arm_srdf_read: state %r: the value %r of joint %r is no number" % (name, value, j))
                put(at, j, v[0] if len(v) == 1 else tuple(v), "in state %r the joint" % name)
                if max(map(abs, v)) > 2 * _TWO_PI:
                    out["suspect"].append("state %s, joint %s: %s is more than two turns in rad; is it in degrees?" % (name, j, value))
        elif e.tag == "end_effector":
            name, *_ = need(e, "name", "parent_link", "group")
            put(out["end_effectors"], name, {k: e.get(k) for k in ("parent_link", "group", "parent_group")}, "end_effector")
            rest(e, "end_effector %s" % name, ("name", "parent_link", "group", "parent_group"))
        elif e.tag == "virtual_joint":
            name, *_ = need(e, "name", "type", "parent_frame", "child_link")
            put(out["virtual_joints"], name, {k: e.get(k) for k in ("type", "parent_frame", "child_link")}, "virtual_joint")
            rest(e, "virtual_joint %s" % name, ("name", "type", "parent_frame", "child_link"))
        elif e.tag == "passive_joint":
            out["passive_joints"] += need(e, "name")
            rest(e, "passive_joint %s" % e.get("name"), ("name",))
        elif e.tag == "disable_collisions":
            pair = need(e, "link1", "link2")
            out["disabled"].append((*pair, e.get("reason", "")))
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


def arm_scene_write(arm: dict, things=None, q_rad=None, *, leave_out=(), frame: str = "world", tool_radius_m: float = 0.005) -> dict:
    """The things around the arm and what it holds, in the fields of MoveIt's ``PlanningScene`` message (a dict of plain numbers).

    ``json.dumps`` of ``msg`` is also YAML, for example for ``ros2 topic pub --once /planning_scene moveit_msgs/msg/PlanningScene``. ``things`` as in
    ``arm_clearance``; ``frame`` is the frame they are given in. ``q_rad`` is where the arm stands. ``leave_out``: pairs (part, thing) that may touch.
    It belongs to the URDF of :func:`arm_urdf_write` (with the same ``tool_radius_m``), whose links it names; for an arm of ``arm_from_urdf`` to the original file, of which only the tip
    link is known here.

    A held part (``arm_attach``) becomes an attached object at the flange with ``touch_links``: what it was allowed to touch. The scene is a change
    (``is_diff``) that adds; the allowed pairs in it are complete, since MoveIt puts them in place of its own.

    Returned: ``type``, ``msg`` (the message) and ``notes`` with what the message does not say (room for slip, for example): the form of ``ros_message``, so
    ``ros_text`` sends it on. A path of joint angles is a message of its own: ``ros_message(..., "JointTrajectory")`` with the ``joint_names`` of
    :func:`arm_urdf_write`."""
    from armpath import _called
    arm = _check_arm(arm)
    r_tool = _positive("tool_radius_m", tool_radius_m)
    things = {} if things is None else things
    if not isinstance(things, Mapping):
        raise ValueError("arm_scene_write: things must be a mapping name -> thing, got %s" % type(things).__name__)
    if not isinstance(frame, str) or not frame:
        raise ValueError("arm_scene_write: frame must be the name of a frame, got %r" % (frame,))
    k, own = _links(arm, r_tool), "tip_link" not in arm
    twice = [n for n in arm.get("attached", ()) if n in things]
    if twice:
        raise ValueError("arm_scene_write: %s: held and also a thing in the cell; MoveIt cannot tell them apart" % ", ".join(twice))
    notes, objects, held, pairs = [], [], [], set()
    all_links = [*(m for m in k["mine"] if m != k["tip"]), k["flange"], k["tip"]] if own else list(arm.get("link_names", (k["base"], k["flange"])))
    clash = [n for n in (*things, *arm.get("attached", ())) if n in (*all_links, k["world"] if own else "world", frame)]
    if own:
        notes += _renamed(k)
        if frame not in (*all_links, k["world"]):
            notes.append("the frame %r is no link of arm_urdf_write; MoveIt has to know where it is" % frame)
    else:
        notes += _tool_words(k, r_tool, "%s (radius %g mm): no part of the file that this scene belongs to, so it is not seen there; arm_urdf_write writes it")
        if k["hand"]:
            notes.append("%s: put on with arm_with_rods, no part of the file that this scene belongs to" % ", ".join(p.name for p, a in zip(k["rods"], k["at"]) if a in k["hand"]))
        placed = not np.allclose(arm.get("base", np.eye(4)), np.eye(4), rtol=0, atol=1e-12)
        if frame == k["base"] and placed:
            raise ValueError("arm_scene_write: the arm has a base_pose, so its things are given in the world and not as seen from %r" % frame)
        if frame not in all_links:
            notes.append("the frame %r is no link of the file; MoveIt has to know where the link %r is in it%s" % (
                frame, k["base"], " (base_pose, which the file does not have)" if placed else ""))
    if clash:
        raise ValueError("arm_scene_write: %s: a thing and a link or frame have the same name; MoveIt cannot tell them apart" % ", ".join(clash))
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
                some = _called(k["rods"], t, "arm_scene_write: touch of %r" % name, rods=False)
                for link in dict.fromkeys([k["at"][i] for i in some] or [k["parts"][t]]):
                    links.append(link)
                    if link not in k["hand"] and _more(k, link, [(name, x) for x in x["touch"]], name):
                        notes.append("%s may touch %s here, but all of the link %s there" % (name, t, link))
            else:
                notes.append("%s: %r, which it may touch, is not in this scene" % (name, t))
        held.append({"link_name": k["flange"], "object": o, "touch_links": list(dict.fromkeys(links)), "weight": 0.0})
        if x["slip_extra_m"]:
            notes.append("%s: written with its true shape; the room for slip (%.1f mm) is not in the scene" % (name, 1e3 * x["slip_extra_m"]))
        notes.append("%s: the weight is not known; 0 is written" % name)
    wrong = [p for p in leave_out if len(p) != 2 or p[1] not in things] if not isinstance(leave_out, str) else [leave_out]
    if wrong:
        raise ValueError("arm_scene_write: leave_out must be pairs (part, thing), got %s" % (wrong,))
    for p, t in leave_out:
        some = _called(k["rods"], p, "arm_scene_write: leave_out")
        links = dict.fromkeys(k["rods"][i].of if k["at"][i] is None else k["at"][i] for i in some)
        if not links and p in ("tool", "tool mount"):  # an arm without a tool: there is no such part, but the link is there
            links = [k["tip"]]
        if not links:
            raise ValueError("arm_scene_write: leave_out names %r; the parts are %s" % (p, tuple(k["parts"])))
        for link in links:
            pairs.add((link, t))
            if link not in k["hand"] and link not in arm.get("attached", ()) and _more(k, link, [(x[1], x[0]) for x in leave_out], t):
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
        state["joint_state"].update(name=list(k["joints"]), position=q.tolist())
    elif held:
        notes.append("no q_rad: the held part goes to wherever the robot stands")
    return {"type": _SCENE, "msg": {"name": "fullseye", "robot_model_name": str(arm.get("name", "arm")), "robot_state": state,
                      "allowed_collision_matrix": acm, "world": {"collision_objects": objects}, "is_diff": True}, "notes": notes}


def _more(k: dict, link: str, pairs, other: str) -> bool:
    """Has a link parts that were not named together with ``other``? The tip has the tool and its mount only: both may be named."""
    return link != k["tip"] or any(p.name not in [b for a, b in pairs if a == other] for p in k["mine"][link])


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


def _shapes(o: Mapping, what: str, notes: list, unread: list, rest) -> list:
    """The shapes of a CollisionObject as pairs (thing without its place, its place in the object)."""
    out = []
    balls: dict = {}
    for kind in ("primitives", "meshes", "planes"):
        shapes = _list("%s %s" % (what, kind), o.get(kind))
        poses = _list("%s poses" % what, o.get(kind[:-1] + "_poses" if kind != "meshes" else "mesh_poses"))
        if len(poses) != len(shapes) and (len(poses) or len(shapes) > 1):
            raise ValueError("%s: %d %s but %d poses" % (what, len(shapes), kind, len(poses)))
        for i, s in enumerate(shapes):
            tag = "%s %s[%d]" % (what, kind, i)
            s, T = _map(tag, s), _pose_from(tag, poses[i] if len(poses) else None, notes, "no pose is given; taken at the place of the object")
            if kind == "meshes":
                rest(tag, s, "mesh")
                V = [_xyz(tag + " vertex", v) for v in _list(tag, s.get("vertices"))]
                F = [_map(tag, f) for f in _list(tag, s.get("triangles"))]
                for f in F:
                    rest(tag + " triangle", f, "triangle")
                F = [_list(tag, f.get("vertex_indices")) for f in F]
                if not V or not F or any(len(f) != 3 or any(isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or not 0 <= n < len(V)
                                                            for n in f) for f in F):
                    raise ValueError("%s: it needs vertices, and triangles of three vertex_indices from 0 to %d" % (tag, len(V) - 1))
                out.append(({"vertices": np.array(V), "faces": np.array(F, int)}, T))
            elif kind == "planes":
                rest(tag, s, "plane")
                c = _numbers(tag + " coef", s.get("coef"), 4)
                n = float(np.linalg.norm(c[:3]))
                if n < 1e-12:
                    raise ValueError("%s: the normal is zero" % tag)
                from armkin import _z_to
                notes.append("%s: MoveIt means a thin plane; here everything below it is solid" % tag)
                out.append(({"plane": None}, T @ _hom(_z_to(c[:3] / n), -c[3] * c[:3] / n ** 2)))
            else:
                rest(tag, s, "primitive")
                size = _numbers(tag + " dimensions", s.get("dimensions"))
                kinds = {_BOX: 3, _SPHERE: 1, _CYLINDER: 2}
                if isinstance(s.get("type"), (bool, np.bool_)) or not isinstance(s.get("type"), (int, np.integer)):
                    raise ValueError("%s: type must be a whole number (1 box, 2 sphere, 3 cylinder), got %r" % (tag, s.get("type")))
                if s["type"] not in kinds:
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
         "attached": {"link_name", "object", "touch_links"}, "header": {"frame_id"}, "mesh": {"vertices", "triangles"}, "triangle": {"vertex_indices"},
         "entry": {"enabled"}, "plane": {"coef"}, "primitive": {"type", "dimensions"}}
#: The other fields of the messages. They are named when they are filled in; a field that is in neither list always is.
_ELSE = {"scene": {"fixed_frame_transforms", "link_padding", "link_scale", "object_colors"}, "robot_state": {"multi_dof_joint_state"},
         "joint_state": {"velocity", "effort"}, "world": {"octomap"}, "acm": {"default_entry_names", "default_entry_values"},
         "object": {"type", "subframe_names", "subframe_poses"}, "attached": {"weight", "detach_posture"}, "header": {"stamp"}, "primitive": {"polygon"}}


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
    named in ``notes``.

    Refused, since any reading would be a guess: text or a number other than 0 and 1 where true or false belongs, text where a number belongs, names
    that are there twice, a pose with other fields than position (x, y, z) and orientation (x, y, z, w). What is missing of a pose, or the frame,
    has the value of a new message (0, w 1, ``frame``); ``notes`` says so."""
    scene = _map("arm_scene_read: scene", scene)
    if not scene:
        raise ValueError("arm_scene_read: the scene is empty; an empty dict is not a PlanningScene message")
    if "msg" in scene:
        if scene.get("type", _SCENE) not in (_SCENE, "moveit_msgs/PlanningScene"):
            raise ValueError("arm_scene_read: the message is a %r, not a PlanningScene" % (scene["type"],))
        scene = _map("arm_scene_read: msg", scene["msg"])
    unread, notes = [], []

    def rest(what, x, kind):
        unread.extend("%s: %s" % (what, k) if what else str(k) for k, v in x.items()
                      if k not in _READ[kind] and (k not in _ELSE.get(kind, ()) or _filled(v)))

    def objects(o, what, home):
        rest(what, o, "object")
        head = o.get("header")
        head = {} if head is None else _map(what + " header", head)
        rest(what + " header", head, "header")
        head = head.get("frame_id", "")
        if not isinstance(head, str):
            raise ValueError("arm_scene_read: %s: frame_id must be a name, got %r" % (what, head))
        if not head and home == frame:
            notes.append("%s: it names no frame; taken as given in %r" % (what, frame))
        elif head != home:
            unread.append("%s: it is given in the frame %r, not %r" % (what, head, home))
            return []
        if isinstance(o.get("operation"), bool) or o.get("operation") not in (None, 0, b"\x00", "\x00"):
            unread.append("%s: operation %r (only ADD = 0 is read)" % (what, o["operation"]))
            return []
        T = _pose_from(what, o.get("pose"), notes, "no pose is given; taken at the origin of %r" % home)
        some = _shapes(o, what, notes, unread, rest)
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
    world, state, acm = (_map(k, {} if scene.get(k) is None else scene[k]) for k in ("world", "robot_state", "allowed_collision_matrix"))
    for what, x in (("is_diff", scene), ("robot_state is_diff", state)):
        _true(what, x.get("is_diff", False))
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
        o, link = _map("attached object", a.get("object")), a.get("link_name")
        name = ident(o, "an attached object")
        if not isinstance(link, str) or not link:
            raise ValueError("arm_scene_read: attached object %r names no link" % name)
        touch = _names("%s touch_links" % name, a.get("touch_links"))
        rest(name, a, "attached")
        for key, s, T in named(name, objects(o, name, link)):
            if "plane" in s:
                unread.append("%s: a plane cannot be held" % key)
                continue
            if "box" not in s:
                s, T = _placed(s, T), np.eye(4)
            put(attached, key, {"shape": s, "pose": T, "link": link, "touch": touch})
    joints = _map("joint_state", {} if state.get("joint_state") is None else state["joint_state"])
    rest("joint_state", joints, "joint_state")
    if joints.get("header"):
        rest("joint_state header", _map("joint_state header", joints["header"]), "header")
    names, q = _once("arm_scene_read: joint_state", _names("joint names", joints.get("name"))), _numbers("joint positions", joints.get("position"))
    if len(names) != len(q):
        raise ValueError("arm_scene_read: %d joint names but %d positions" % (len(names), len(q)))
    q = q if names else None
    if names and np.abs(q).max() > 2 * _TWO_PI:
        notes.append("joint positions of more than two turns (%s); are they in degrees? The message is in rad" % ", ".join(
            n for n, v in zip(names, q) if abs(v) > 2 * _TWO_PI))
    rest("allowed_collision_matrix", acm, "acm")
    who = _once("arm_scene_read: entry_names", _names("entry_names", acm.get("entry_names")))
    for v in _list("default_entry_values", acm.get("default_entry_values")):
        _true("default_entry_values", v)
    rows = []
    for x in _list("entry_values", acm.get("entry_values")):
        rest("allowed_collision_matrix entry", _map("entry", x), "entry")
        rows.append([_true("allowed_collision_matrix enabled", v) for v in _list("enabled", x.get("enabled"))])
    if len(rows) != len(who) or any(len(r) != len(who) for r in rows):
        raise ValueError("arm_scene_read: the allowed_collision_matrix is not square with one row per name")
    ok = np.array(rows, bool).reshape(len(who), len(who))
    if (ok != ok.T).any():
        raise ValueError("arm_scene_read: the allowed_collision_matrix is not symmetric")
    allowed = tuple((who[i], who[j]) for i, j in zip(*np.nonzero(np.triu(ok, 1))))
    return {"things": things, "attached": attached, "q_rad": q, "joint_names": names, "allowed": allowed, "unread": tuple(unread), "notes": notes}
