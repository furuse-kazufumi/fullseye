# -*- coding: utf-8 -*-
"""armkin — kinematics of a robot arm with joints in a row: where are the joints, and which joint angles reach a pose.

This is calculation only. Nothing here talks to a robot. Before a real arm moves, collisions (arm, tool, table, people)
and the safety functions of the cell have to be checked separately; none of the functions below does that.

An arm is a ``dict`` made by :func:`arm_from_dh`, :func:`arm_from_urdf` or :func:`arm_preset`; :func:`arm_with_tool`
adds a pen or another tool. All frames are right-handed 4 x 4 matrices acting on column vectors, in the base frame.

Units: metres and radians inside. ``q_rad`` holds one value per joint: radians for a turning joint, **metres for a
sliding joint**. The table given to :func:`arm_from_dh` may use mm and degrees, but the units must be named.

One joint and its link are stored as ``pre @ motion(q) @ post`` with the motion about / along the z axis of ``pre``:
standard DH, modified DH and URDF are three ways to fill ``pre`` and ``post``, and the rest of the code sees no
difference. The closed-form inverse works on the axis lines at ``q = 0``, so it also does not depend on the convention.

Example (a UR5e with a pen of 150 mm: where are the joints, and which angles bring the pen back there)::

    import numpy as np
    import armkin
    arm = armkin.arm_with_tool(armkin.arm_preset("ur5e"), 0.150)
    q = np.radians([20, -70, 90, -50, -80, 10])
    now = armkin.arm_fk(arm, q)
    print(now["joint_positions"], now["tip"][:3, 3])               # m, base frame
    back = armkin.arm_ik(arm, now["tip"])
    print(back["count"], np.degrees(back["q_rad"][back["ok"]]))    # 8 sets of angles, one of them is q
    down = armkin.arm_ik_pen(arm, [0.45, 0.10, 0.05], (0, 0, -1), near_rad=q)
    print(down["why"], np.degrees(down["q_rad"]))

The names in this module are provisional (:data:`PROVISIONAL`): they may change before 2.0.0.
"""
from __future__ import annotations

import math
import warnings
from typing import Any

import numpy as np

__all__ = ["arm_from_dh", "arm_from_urdf", "arm_preset", "arm_with_tool", "arm_fk", "arm_jacobian",
           "arm_manipulability", "arm_ik", "arm_ik_numeric", "arm_ik_pen"]

#: Names that the author has not settled yet.
PROVISIONAL = tuple(__all__)

_LENGTH = {"m": 1.0, "mm": 1e-3}
_ANGLE = {"rad": 1.0, "deg": math.pi / 180.0}
_TWO_PI = 2.0 * math.pi
_POLE_EPS = 128 * np.finfo(float).eps
#: Answers of one branch of the inverse, in the order of their codes.
REASONS = ("ok", "unreachable", "singular", "limit", "not_found")
_OK, _UNREACHABLE, _SINGULAR, _LIMIT, _NOT_FOUND = range(5)


# ---------------------------------------------------------------- small parts
def _finite(name: str, value: Any, shape: tuple | None = None) -> np.ndarray:
    try:
        a = np.asarray(value, dtype=float)
    except (TypeError, ValueError):
        raise ValueError("%s must be numbers, got %r" % (name, type(value).__name__)) from None
    if shape is not None and a.shape != shape:
        raise ValueError("%s must have shape %s, got %s" % (name, shape, a.shape))
    if not np.isfinite(a).all():
        raise ValueError("%s has a value that is not finite" % name)
    return a


def _positive(name: str, value: Any) -> float:
    if isinstance(value, (bool, np.bool_, str)):
        raise ValueError("%s must be a number, got %r" % (name, value))
    v = float(_finite(name, value, ()))
    if v <= 0:
        raise ValueError("%s must be positive, got %r" % (name, value))
    return v


def _unit(name: str, value: Any) -> np.ndarray:
    v = _finite(name, value, (3,))
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        raise ValueError("%s must not be the zero vector" % name)
    return v / n


def _hom(R=None, p=None) -> np.ndarray:
    H = np.eye(4)
    if R is not None:
        H[:3, :3] = R
    if p is not None:
        H[:3, 3] = p
    return H


def _rx(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]])


def _rz(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def _z_to(u: np.ndarray) -> np.ndarray:
    """A rotation whose third column is the unit vector ``u``."""
    h = np.eye(3)[int(np.argmin(np.abs(u)))]
    x = np.cross(h, u)
    x /= np.linalg.norm(x)
    return np.column_stack([x, np.cross(u, x), u])


def _rot(w: np.ndarray, angle: np.ndarray) -> np.ndarray:
    """Rotations about one unit axis ``w`` by an array of angles: shape ``angle.shape + (3, 3)``."""
    K = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    a = np.asarray(angle, float)[..., None, None]
    return np.eye(3) + np.sin(a) * K + (1.0 - np.cos(a)) * (K @ K)


def _open(value: Any, fill) -> np.ndarray:
    """Numbers in which None ("no limit") becomes ``fill`` (infinity), for the computing side only."""
    a = np.asarray(value, dtype=object)
    none = np.equal(a, None).astype(bool)
    return np.where(none, np.broadcast_to(fill, a.shape), np.where(none, 0.0, a).astype(float)) if none.any() else a.astype(float)


def _closed(a: np.ndarray) -> np.ndarray:
    """The form an arm is handed out in: None where there is no limit, so that it goes through JSON; plain floats otherwise."""
    if np.isfinite(a).all():
        return a
    out = a.astype(object)
    out[~np.isfinite(a)] = None
    return out


def _limits(name: str, value: Any, n: int, scale: np.ndarray) -> np.ndarray:
    if value is None:
        return np.tile([-np.inf, np.inf], (n, 1))
    a = np.asarray(value, dtype=object)
    if a.shape == (n, 2):
        a = _open(a, [-np.inf, np.inf])
    if a.shape != (n, 2) or np.isnan(a).any() or not (a[:, 0] < a[:, 1]).all():
        raise ValueError("%s must be %d rows (lower, upper) with lower < upper" % (name, n))
    return a * scale[:, None]


def _speeds(name: str, value: Any, n: int, scale: np.ndarray) -> np.ndarray:
    if value is None:
        return np.full(n, np.inf)
    a = _open(value, np.inf)
    if a.shape != (n,) or not (a > 0).all():
        raise ValueError("%s must be %d positive numbers" % (name, n))
    return a * scale


def _make(name, pre, post, prismatic, limits, speed, convention, ignored=(), base_pose=None) -> dict:
    n = len(prismatic)
    base = np.eye(4) if base_pose is None else _check_poses("base_pose", base_pose)[0]
    if base_pose is not None:
        if len(base) != 1:
            raise ValueError("base_pose must be one 4 x 4 matrix")
        base = base[0]
        pre = [base @ pre[0], *pre[1:]]
    return {"name": str(name), "n": n, "pre": np.asarray(pre, float), "post": np.asarray(post, float),
            "prismatic": np.asarray(prismatic, bool), "limits": _closed(limits), "speed": _closed(speed), "tool": np.eye(4),
            "base": base, "speed_unknown": (),
            "joint_names": tuple("joint%d" % (i + 1) for i in range(n)), "convention": convention,
            "length_unit": "m", "angle_unit": "rad", "ignored": tuple(ignored)}


def _check_arm(arm: Any) -> dict:
    """The arm to compute with: a limit or speed of None (not limited) is infinity in it. The arm handed in stays as it is."""
    if not isinstance(arm, dict) or not {"pre", "post", "prismatic", "limits", "speed", "tool", "n"} <= set(arm):
        raise ValueError("arm must be the dict of arm_from_dh, arm_from_urdf or arm_preset")
    return {**arm, "limits": _open(arm["limits"], [-np.inf, np.inf]), "speed": _open(arm["speed"], np.inf)}


def _check_q(arm: dict, q: Any) -> tuple[np.ndarray, bool]:
    a = _finite("q_rad", q)
    if a.ndim not in (1, 2) or a.shape[-1] != arm["n"]:
        raise ValueError("q_rad must be (%d,) or (N, %d), one value per joint, got %s" % (arm["n"], arm["n"], a.shape))
    return np.atleast_2d(a), a.ndim == 1


def _check_poses(name: str, T: Any) -> tuple[np.ndarray, bool]:
    a = _finite(name, T)
    if a.ndim not in (2, 3) or a.shape[-2:] != (4, 4):
        raise ValueError("%s must be (4, 4) or (N, 4, 4), got %s" % (name, a.shape))
    one = a.ndim == 2
    a = a[None] if one else a
    R = a[:, :3, :3]
    bad = (np.abs(np.einsum("nji,njk->nik", R, R) - np.eye(3)).max(axis=(1, 2), initial=0) > 1e-6) \
        | (np.linalg.det(R) < 0) | (np.abs(a[:, 3] - [0, 0, 0, 1]).max(axis=1, initial=0) > 1e-9)
    if bad.any():
        raise ValueError("%s: pose %d is not a rigid transform (rotation with determinant +1, last row 0 0 0 1)"
                         % (name, int(np.argmax(bad))))
    return a, one


# ---------------------------------------------------------------- the model
def arm_from_dh(rows, *, convention: str, length_unit: str, angle_unit: str, prismatic=None, limits=None,
                speed=None, base_pose=None, name: str = "arm") -> dict:
    """Robot arm from a table of Denavit-Hartenberg parameters, one row ``(theta_offset, d, a, alpha)`` per joint.

    ``convention`` has no default because the same numbers give another arm under the other one:

    * ``"standard"`` (distal; Universal Robots, Corke): link = Rz(theta) Tz(d) Tx(a) Rx(alpha)
    * ``"modified"`` (proximal; Craig, Franka): link = Rx(alpha) Tx(a) Rz(theta) Tz(d), with ``a`` and ``alpha`` of the
      link *before* the joint in the row of the joint (Craig's a(i-1), alpha(i-1))

    ``length_unit`` is ``"m"`` or ``"mm"``, ``angle_unit`` ``"rad"`` or ``"deg"``; both must be given and also apply to
    ``limits`` (rows lower, upper) and ``speed`` (per second). ``prismatic`` marks sliding joints, whose value is added
    to ``d``. Without ``limits`` a joint is unlimited: its row in ``arm["limits"]`` (and its
    ``arm["speed"]`` without ``speed``) is then None, which is also how to say so for one joint. ``base_pose`` (4 x 4, metres) says where the
    base stands in the world, for example on a tilted plate or under a ceiling; every pose is then in the world frame.
    The result is in metres and radians.
    """
    if convention not in ("standard", "modified"):
        raise ValueError("convention must be 'standard' or 'modified' (the same table means another arm), got %r"
                         % (convention,))
    if length_unit not in _LENGTH:
        raise ValueError("length_unit must be 'm' or 'mm', got %r" % (length_unit,))
    if angle_unit not in _ANGLE:
        raise ValueError("angle_unit must be 'rad' or 'deg', got %r" % (angle_unit,))
    t = _finite("rows", rows)
    if t.ndim != 2 or t.shape[1] != 4 or not len(t):
        raise ValueError("rows must be (n, 4): theta_offset, d, a, alpha; got %s" % (t.shape,))
    n, L, A = len(t), _LENGTH[length_unit], _ANGLE[angle_unit]
    slide = np.zeros(n, bool) if prismatic is None else np.asarray(prismatic)
    if slide.shape != (n,) or slide.dtype != bool:
        raise ValueError("prismatic must be %d values True / False" % n)
    pre, post = [], []
    for th, d, a, al in t * [A, L, L, A]:
        turn, bend = _hom(_rz(th), (0, 0, d)), _hom(_rx(al), (a, 0, 0))
        pre.append(np.eye(4) if convention == "standard" else bend)
        post.append(turn @ bend if convention == "standard" else turn)
    scale = np.where(slide, L, A)
    return _make(name, pre, post, slide, _limits("limits", limits, n, scale), _speeds("speed", speed, n, scale),
                 "dh_" + convention, base_pose=base_pose)


def arm_from_urdf(xml, *, base_link: str | None = None, tip_link: str | None = None, base_pose=None) -> dict:
    """Robot arm from a URDF: the joints in a row between two links (``revolute``, ``continuous``, ``prismatic``, ``fixed``).

    A ``str`` is the XML text itself; pass ``pathlib.Path`` for a file. DOCTYPE and entities are refused, and nothing the
    file refers to is opened: mesh and texture names are only listed under ``ignored``, and a file with ``xacro`` or
    ``include`` elements is refused (expand it first). Lengths are metres and angles radians, as URDF defines them.
    Without ``base_link`` the root is used; without ``tip_link`` the tree must have a single end, otherwise the ends are
    named in the error. Mimic, planar and floating joints on the way are refused. ``base_pose`` places the base link in
    the world.

    A ``velocity`` of 0, none, or no ``<limit>`` at all (allowed for ``continuous``) is taken as "not stated": the speed of that joint is then unlimited (None), a
    ``UserWarning`` names it and ``speed_unknown`` lists it. Set ``arm["speed"]`` before trusting the times of a path.

    ``unread`` names every element and attribute that was not used (shapes, masses, safety limits, links off the way ...), so that nothing is lost
    without a word. ``suspect`` lists values that are hardly m or rad (more than 10 m between two joints, a turn beyond 2 pi in ``rpy``, a
    range of more than two turns, a speed above 50 rad/s): most likely mm or degrees; a ``UserWarning`` says so, nothing is converted. Small
    values in the wrong unit cannot be told from right ones: compare one known position of the tip.
    """
    from safe_xml import safe_xml_parse
    try:
        root = safe_xml_parse(xml, op="arm_from_urdf")
    except SyntaxError as exc:                             # ElementTree's ParseError
        raise ValueError("arm_from_urdf: the text is empty or not well-formed XML (%s)" % exc) from exc
    if root.tag != "robot":
        raise ValueError("arm_from_urdf: the root element must be <robot>, got <%s>" % root.tag)
    ignored = []
    for e in root.iter():
        tag = str(e.tag)
        if tag.split("}")[-1] == "include" or "xacro" in tag:
            raise ValueError("arm_from_urdf: <%s> is not followed; expand the file first" % tag)
        if e.get("filename"):
            ignored.append(e.get("filename"))

    for tag in ("link", "joint"):                      # one name, one meaning
        names = [e.get("name") for e in root.findall(tag)]
        if not all(names) or len(set(names)) < len(names):
            raise ValueError("arm_from_urdf: every <%s> needs a name of its own; not so: %s" % (
                tag, sorted({str(k) for k in names if not k or names.count(k) > 1})))
    for j in root.findall("joint"):
        for tag in ("origin", "parent", "child", "axis", "limit", "mimic"):
            if len(j.findall(tag)) > 1:
                raise ValueError("arm_from_urdf: joint %r has more than one <%s>" % (j.get("name"), tag))

    def vec(e, key, default):
        text = None if e is None else e.get(key)
        if text is None:
            return np.array(default, float)
        try:
            v = [float(s) for s in text.split()]
        except ValueError:
            raise ValueError("arm_from_urdf: %s=%r is not three numbers" % (key, text)) from None
        return _finite("arm_from_urdf: " + key, v, (3,))

    links = {e.get("name") for e in root.findall("link")}
    parent_of: dict = {}
    parents = set()
    for j in root.findall("joint"):
        p, c = j.find("parent"), j.find("child")
        if p is None or c is None or p.get("link") not in links or c.get("link") not in links:
            raise ValueError("arm_from_urdf: joint %r needs a parent and a child that are links of the file" % j.get("name"))
        if c.get("link") in parent_of:
            raise ValueError("arm_from_urdf: link %r has two parents; a closed loop is not an arm in a row" % c.get("link"))
        parent_of[c.get("link")] = (p.get("link"), j)
        parents.add(p.get("link"))
    for what, link in (("base_link", base_link), ("tip_link", tip_link)):
        if link is not None and link not in links:
            raise ValueError("arm_from_urdf: %s %r is not in the file" % (what, link))
    if tip_link is None:
        ends = sorted(k for k in parent_of if k not in parents)
        if len(ends) != 1:
            raise ValueError("arm_from_urdf: name tip_link; the ends of the tree are %s" % ends[:20])
        tip_link = ends[0]
    chain, link, seen = [], tip_link, set()
    while link != base_link and link in parent_of:
        if link in seen:
            raise ValueError("arm_from_urdf: the links form a loop")
        seen.add(link)
        up, j = parent_of[link]
        chain.append(j)
        link = up
    if base_link is not None and link != base_link:
        raise ValueError("arm_from_urdf: %r is not on the way from the root to %r" % (base_link, tip_link))
    used, suspect = {id(j) for j in chain}, _urdf_units(chain)
    on_way = {tip_link, *(parent_of[k][0] for k in parent_of if id(parent_of[k][1]) in used)}
    pre, post, slide, lim, spd, names, unknown = [], [], [], [], [], [], []
    held = np.eye(4)                                   # fixed joints since the last moving one
    for j in reversed(chain):
        kind, label = j.get("type"), j.get("name")
        o = j.find("origin")
        r, p, y = vec(o, "rpy", (0, 0, 0))
        cp, sp = math.cos(p), math.sin(p)
        origin = _hom(_rz(y) @ np.array([[cp, 0, sp], [0, 1.0, 0], [-sp, 0, cp]]) @ _rx(r), vec(o, "xyz", (0, 0, 0)))
        if kind == "fixed":
            held = held @ origin
            continue
        if kind not in ("revolute", "continuous", "prismatic"):
            raise ValueError("arm_from_urdf: joint %r of type %r is not supported" % (label, kind))
        if j.find("mimic") is not None:
            raise ValueError("arm_from_urdf: joint %r copies another joint (mimic); not supported" % label)
        Ru = _z_to(_unit("arm_from_urdf: axis of %r" % label, vec(j.find("axis"), "xyz", (1, 0, 0))))
        pre.append(held @ origin @ _hom(Ru))
        post.append(_hom(Ru.T))
        held = np.eye(4)
        slide.append(kind == "prismatic")
        e = j.find("limit")
        if e is None and kind != "continuous":
            raise ValueError("arm_from_urdf: joint %r has no <limit>; URDF requires it" % label)
        try:
            v = float(e.get("velocity", "0")) if e is not None else 0.0
            lo, hi = (-np.inf, np.inf) if kind == "continuous" else (float(e.get("lower", 0)), float(e.get("upper", 0)))
        except ValueError:
            raise ValueError("arm_from_urdf: the limit of joint %r is not a number" % label) from None
        lim.append((lo, hi))
        if v == 0:                                     # written for "not stated"
            unknown.append(label)
        spd.append(v if v != 0 else np.inf)
        names.append(label)
    if not pre:
        raise ValueError("arm_from_urdf: no moving joint between the two links")
    post[-1] = post[-1] @ held
    n = len(pre)
    one = np.ones(n)
    arm = _make(root.get("name", "arm"), pre, post, slide, _limits("arm_from_urdf: limit", lim, n, one),
                _speeds("arm_from_urdf: velocity", spd, n, one), "urdf", ignored, base_pose)
    arm["joint_names"], arm["speed_unknown"] = tuple(names), tuple(unknown)
    arm["base_link"], arm["tip_link"] = link, tip_link
    arm["link_names"] = tuple(e.get("name") for e in root.findall("link"))
    arm["unread"], arm["suspect"] = _urdf_unread(root, used, on_way), tuple(suspect)
    if suspect:
        import warnings
        warnings.warn("arm_from_urdf: lengths are taken as m and angles as rad, but %s; is the file in mm or degrees?" % "; ".join(suspect[:4]),
                      UserWarning, stacklevel=2)
    if unknown:
        import warnings
        warnings.warn("arm_from_urdf: joint %s states no speed limit (velocity 0 or none); its speed is taken as unlimited"
                      % ", ".join(repr(k) for k in unknown), UserWarning, stacklevel=2)
    return arm


def _urdf_units(chain) -> list:
    """Values of the joints on the way that are hardly m or rad."""
    out = []

    def most(j, tag, *keys):
        e = j.find(tag)
        try:
            return max([abs(float(x)) for k in keys for x in ((e.get(k) if e is not None else None) or "0").split()] or [0.0])
        except ValueError:                             # said where the value is read
            return 0.0
    for j in reversed(chain):
        turns = j.get("type") in ("revolute", "continuous")
        for what, tag, keys, top in (("origin xyz", "origin", ("xyz",), 10.0), ("origin rpy", "origin", ("rpy",), _TWO_PI * 1.0001),
                                     ("limit", "limit", ("lower", "upper"), 2 * _TWO_PI * 1.0001 if turns else 10.0),
                                     ("velocity", "limit", ("velocity",), 50.0 if turns else 20.0)):
            v = most(j, tag, *keys)
            if v > top:
                out.append("joint %r has %s up to %g" % (j.get("name"), what, v))
    return out


def _urdf_unread(root, used: set, on_way: set) -> tuple:
    """Names of all elements and attributes of a URDF that :func:`arm_from_urdf` does not use."""
    known = {"parent": {"link"}, "child": {"link"}, "origin": {"xyz", "rpy"}, "axis": {"xyz"}, "limit": {"lower", "upper", "velocity"}}
    out = ["robot@%s" % k for k in root.attrib if k not in ("name", "version")]
    out += ["robot: text %r" % t.strip()[:40] for t in (root.text, *(e.tail for e in root)) if t and t.strip()]
    for e in root:
        if not isinstance(e.tag, str):
            continue
        name = e.get("name", e.get("reference"))
        what = e.tag if name is None else "%s %s" % (e.tag, name)
        if e.tag == "link" and name in on_way:
            out += ["%s/%s" % (what, c.tag) for c in e]
            out += ["%s@%s" % (what, k) for k in e.attrib if k != "name"]
        elif e.tag == "joint" and id(e) in used:
            out += ["%s@%s" % (what, k) for k in e.attrib if k not in ("name", "type")]
            for c in e:
                still = e.get("type") == "fixed" and c.tag in ("axis", "limit")
                if c.tag not in known or still:
                    out.append("%s/%s" % (what, c.tag))
                    continue
                out += ["%s/%s@%s" % (what, c.tag, k) for k in c.attrib
                        if k not in known[c.tag] or e.get("type") == "continuous" and k in ("lower", "upper")]
        else:
            out.append(what)
    return tuple(dict.fromkeys(out))


def arm_preset(model: str = "ur5e", *, elbow_deg: float = 160.0, base_pose=None) -> dict:
    """Robot arm of a real type from the published figures of its maker: ``"ur5e"`` (Universal Robots, 6 joints).

    DH parameters: the nominal values in the maker's article "DH Parameters for calculations of kinematics and
    dynamics" (universal-robots.com). 180 degrees/s for every joint. The range is +-360 degrees, except for the elbow,
    where the maker's manuals differ: +-160 degrees in the one for SW 10.12.1, +-360 degrees in the one for SW 5.21 (page
    "Technical Specifications UR5e" of each). The narrower one is used; ``elbow_deg=360`` gives the older figure (values up to
    2 pi are refused, since they are probably radians). Which one
    holds for your arm is written in the manual that came with it. ``base_pose`` places the base in the world.

    ``body`` holds 17 thick rods with round ends for :func:`armpath.arm_clearance`. They enclose the surfaces that the maker
    publishes for this arm (Universal_Robots_ROS2_Description, ``meshes/ur5e/visual``), so they are never thinner than those but up to
    some centimetres thicker at their ends; cables, screws that stick out and what is mounted are not in them. A delivered arm has its own calibrated values, which differ from the nominal ones; read them from the
    controller when tenths of a millimetre matter.
    """
    if model != "ur5e":
        raise ValueError("model must be 'ur5e', got %r; use arm_from_dh or arm_from_urdf for others" % (model,))
    elbow = _positive("elbow_deg", elbow_deg)
    if elbow > 360:
        raise ValueError("elbow_deg must be at most 360, got %r" % (elbow_deg,))
    if elbow <= _TWO_PI:                               # 360 degrees, the most that is allowed, written in radians
        raise ValueError("elbow_deg=%r is in degrees and looks like radians (at most 2 pi); for a range that small set "
                         "arm['limits'] yourself" % (elbow_deg,))
    limits = np.tile([-_TWO_PI, _TWO_PI], (6, 1))
    limits[2] = -math.radians(elbow), math.radians(elbow)
    h = math.pi / 2
    arm = arm_from_dh([(0, 0.1625, 0, h), (0, 0, -0.425, 0), (0, 0, -0.3922, 0), (0, 0.1333, 0, h),
                        (0, 0.0997, 0, -h), (0, 0.0996, 0, 0)], convention="standard", length_unit="m",
                       angle_unit="rad", limits=limits, speed=[math.pi] * 6, base_pose=base_pose, name="UR5e")
    # (name, link the rod moves with (0 = the base), start, end, radius) in the frame of that link. The rods enclose the maker's
    # own meshes of the arm (Universal_Robots_ROS2_Description, meshes/ur5e/visual, commit d2d53bb3dd, BSD-3-Clause): every
    # point of a mesh lies inside a rod of its link, measured on a 5 mm grid of the surfaces. Cables and tool flange are not in it.
    arm["body"] = (("base", 0, (0, 0, 0.027), (0, 0, 0.0437), 0.0805),
                   ("shoulder", 1, (0, -0.0421, 0), (0, 0.048, 0), 0.0625), ("shoulder side", 1, (0, 0, -0.0365), (0, 0, 0.0583), 0.0615),
                   ("elbow", 2, (0, 0, 0.0816), (0, 0, 0.1875), 0.0625), ("upper arm collar 1", 2, (0.0422, 0, 0.138), (0.0554, 0, 0.138), 0.0625),
                   ("upper arm", 2, (0.1058, 0, 0.138), (0.3233, 0, 0.138), 0.044), ("upper arm collar 2", 2, (0.3767, 0, 0.138), (0.3767, 0, 0.138), 0.065),
                   ("upper arm root", 2, (0.425, 0, 0.098), (0.425, 0, 0.1788), 0.0645),
                   ("forearm root", 3, (0.3922, 0, -0.021), (0.3922, 0, 0.0374), 0.0632), ("forearm collar", 3, (0.347, 0, 0.007), (0.347, 0, 0.007), 0.0597),
                   ("forearm", 3, (0.0331, 0, 0.007), (0.3062, 0, 0.007), 0.0462), ("forearm end", 3, (0, 0, -0.0279), (0, 0, 0.0456), 0.0412),
                   ("wrist 1", 4, (0, 0, -0.0355), (0, 0, 0.0396), 0.041), ("wrist 1 side", 4, (0, -0.0608, 0), (0, 0.0196, 0), 0.0405),
                   ("wrist 2", 5, (0, 0, -0.0361), (0, 0, 0.0394), 0.0405), ("wrist 2 side", 5, (0, -0.0225, 0), (0, 0.0363, 0), 0.04),
                   ("wrist 3", 6, (0, 0, -0.0301), (0, 0, -0.0301), 0.0441))
    # neighbours, at most two joints apart, that keep a distance at every angle of these joints (swept over full turns)
    apart = {
        "base": ("elbow", "upper arm collar 1", "upper arm", "upper arm collar 2"),
        "shoulder": ("elbow", "upper arm collar 1", "upper arm", "upper arm collar 2", "forearm root", "forearm collar"),
        "shoulder side": ("forearm collar",),
        "elbow": ("wrist 1",),
        "upper arm collar 1": ("forearm collar", "forearm", "forearm end", "wrist 1", "wrist 1 side"),
        "upper arm": ("forearm collar", "forearm", "forearm end"),
        "upper arm collar 2": ("forearm collar", "forearm"),
        "upper arm root": ("forearm collar", "forearm"),
        "forearm root": ("wrist 1", "wrist 2", "wrist 2 side"),
        "forearm collar": ("wrist 1", "wrist 2", "wrist 2 side"),
        "forearm": ("wrist 1", "wrist 2", "wrist 2 side"),
        "forearm end": ("wrist 2",),
        "wrist 1 side": ("wrist 3",),}
    arm["apart"] = tuple((a, b) for a, others in apart.items() for b in others)
    return arm


def arm_with_tool(arm: dict, length_m: float, *, direction=(0.0, 0.0, 1.0), offset_m=(0.0, 0.0, 0.0)) -> dict:
    """The same arm with a pen or another straight tool: the tip moves to ``offset_m + length_m * direction``.

    ``offset_m`` (where the tool starts) and ``direction`` (from there to the tip) are in the frame of the last link.
    The z axis of the tip then points along the tool, out of its tip. A tool that is already there is replaced.

    ``arm["tool_start"]`` keeps where the tool starts. :func:`armpath.arm_clearance` takes the tool as a rod from there to the
    tip, and what holds it as a second rod, ``"tool mount"``, straight from the origin of the last link (the flange) to the start:
    a tool beside the flange does not float in the air. With ``length_m`` 0 only the tip is known, and the tool is the rod from
    the flange to it.
    """
    _check_arm(arm)
    arm = dict(arm)
    u = _unit("direction", direction)
    L = float(_finite("length_m", length_m, ()))
    if L < 0:
        raise ValueError("length_m must not be negative; turn direction instead")
    if arm.get("rods"):
        warnings.warn("arm_with_tool: the parts %s were placed by arm_with_rods as seen from the tip before; they stay there and do not "
                      "move to the new tip. Call arm_with_tool first." % ", ".join(arm["rods"]), stacklevel=2)
    R = np.eye(3) if np.allclose(u, (0, 0, 1), rtol=0, atol=1e-15) else _z_to(u)
    start = _finite("offset_m", offset_m, (3,))
    arm["tool"] = _hom(R, start + L * u)
    arm["tool_start"] = start.copy() if L > 0 else np.zeros(3)
    if arm.get("attached"):                            # what it holds stays where it is; only its pose from the tip is another
        arm["attached"] = {k: {**x, "pose": np.linalg.inv(arm["tool"]) @ x["link_pose"]} for k, x in arm["attached"].items()}
    return arm


# ---------------------------------------------------------------- forward
def _forward(arm: dict, q: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(frames of the joint axes, frames of the links, frame of the tip) for (N, n) joint values."""
    N, n = q.shape
    axes, links = np.empty((N, n, 4, 4)), np.empty((N, n, 4, 4))
    T = np.broadcast_to(np.eye(4), (N, 4, 4))
    for i in range(n):
        A = T @ arm["pre"][i]
        axes[:, i] = A
        M = A.copy()
        if arm["prismatic"][i]:
            M[:, :3, 3] += A[:, :3, 2] * q[:, i, None]
        else:
            c, s = np.cos(q[:, i, None]), np.sin(q[:, i, None])
            M[:, :3, 0] = A[:, :3, 0] * c + A[:, :3, 1] * s
            M[:, :3, 1] = A[:, :3, 1] * c - A[:, :3, 0] * s
        T = M @ arm["post"][i]
        links[:, i] = T
    return axes, links, T @ arm["tool"]


def _jacobian(axes: np.ndarray, tip: np.ndarray, prismatic: np.ndarray) -> np.ndarray:
    z = axes[:, :, :3, 2]
    lin = np.where(prismatic[None, :, None], z, np.cross(z, tip[:, None, :3, 3] - axes[:, :, :3, 3]))
    ang = np.where(prismatic[None, :, None], 0.0, z)
    return np.concatenate([lin, ang], axis=2).transpose(0, 2, 1)


def arm_fk(arm: dict, q_rad) -> dict:
    """Forward kinematics of a robot arm: position and orientation of every joint and of the tool tip.

    ``q_rad`` is ``(n,)`` or ``(N, n)``; with ``N`` rows every answer has a leading axis ``N``. Returned are ``tip``
    (4 x 4), ``joint_positions`` (n x 3, m: a point on the axis of each joint), ``joint_axes`` (n x 3, unit vectors),
    ``joint_poses`` (n x 4 x 4, frame before the motion of the joint, z = its axis), ``link_poses`` (n x 4 x 4, frame
    after it; the DH frames), ``skeleton`` ((n + 2) x 3: joints, flange, tip; for drawing) and ``within_limits`` (n).
    Values outside the range are computed all the same and only marked.
    """
    arm = _check_arm(arm)
    q, one = _check_q(arm, q_rad)
    axes, links, tip = _forward(arm, q)
    out = {"tip": tip, "joint_positions": axes[:, :, :3, 3], "joint_axes": axes[:, :, :3, 2], "joint_poses": axes,
           "link_poses": links,
           "skeleton": np.concatenate([axes[:, :, :3, 3], links[:, -1:, :3, 3], tip[:, None, :3, 3]], axis=1),
           "within_limits": (q >= arm["limits"][:, 0]) & (q <= arm["limits"][:, 1])}
    return {k: v[0] for k, v in out.items()} if one else out


def arm_jacobian(arm: dict, q_rad) -> np.ndarray:
    """Jacobian of the tool tip, 6 x n: joint speeds to the speed of the tip (rows 0-2, m/s) and its turning (3-5, rad/s).

    Both are in the base frame. ``(N, n)`` joint values give ``(N, 6, n)``.
    """
    arm = _check_arm(arm)
    q, one = _check_q(arm, q_rad)
    axes, _, tip = _forward(arm, q)
    J = _jacobian(axes, tip, arm["prismatic"])
    return J[0] if one else J


def _reach(arm: dict) -> float:
    """Upper bound of the distance from joint 1 to the tip (sliding joints at their far end; inf if unlimited)."""
    n = arm["n"]
    d = sum(float(np.linalg.norm((arm["post"][i] @ (arm["pre"][i + 1] if i + 1 < n else arm["tool"]))[:3, 3]))
            for i in range(n))
    for i in np.flatnonzero(arm["prismatic"]):
        d += float(np.abs(arm["limits"][i]).max())
    return d


def _char_length(arm: dict) -> float:
    r = _reach(arm)
    return r if 0 < r < np.inf else 1.0


def _rank(arm: dict, task: str = "pose") -> int:
    """Number of independent directions the tip of this arm can move in at all (3 for an arm that stays in a plane)."""
    lim, slide, L = arm["limits"], arm["prismatic"], _char_length(arm)
    lo = np.where(np.isfinite(lim[:, 0]), lim[:, 0], np.where(slide, -L, -math.pi))
    hi = np.where(np.isfinite(lim[:, 1]), lim[:, 1], np.where(slide, L, math.pi))
    q = np.random.default_rng(0).uniform(np.minimum(lo, hi), np.maximum(lo, hi), (12, arm["n"]))
    axes, _, tip = _forward(arm, q)
    _, J = _task_rows(_jacobian(axes, tip, slide), tip, tip, task, L)
    return int(np.sum(np.linalg.svd(J, compute_uv=False) > 1e-9, axis=1).max())


def arm_manipulability(arm: dict, q_rad) -> dict:
    """How close a robot arm is to a singular position, where some direction of motion is lost.

    From the singular values of the Jacobian, with its three rows of speed divided by ``length_m`` (the stretched length
    of the arm) so that metres and radians can be compared: ``smallest`` (0 = singular), ``condition`` (largest /
    smallest, inf when singular), ``manipulability`` (their product, Yoshikawa's measure) and ``lost_motion`` (6: the
    direction, speed then turning, that is hardest to move in).

    Only the directions the arm has at all are measured: 6 for most, 3 for an arm that stays in a plane, never more than
    joints. Their number is found from a few other positions of the same arm, so a singular position does not hide it.
    ``motions`` (r x 6, unit rows: speed in units of ``length_m``, then turning) says which directions were measured here.
    """
    arm = _check_arm(arm)
    q, one = _check_q(arm, q_rad)
    axes, _, tip = _forward(arm, q)
    J = _jacobian(axes, tip, arm["prismatic"])
    L = _char_length(arm)
    J[:, :3] /= L
    U, s, _ = np.linalg.svd(J, full_matrices=False)
    s = np.where(s < 1e-14 * np.maximum(s[:, :1], 1e-300), 0.0, s)
    k = max(_rank(arm), 1)
    U, s = U[:, :, :k], s[:, :k]
    with np.errstate(divide="ignore", invalid="ignore"):
        cond = np.where(s[:, -1] > 0, s[:, 0] / s[:, -1], np.inf)
    out = {"smallest": s[:, -1], "condition": cond, "manipulability": s.prod(axis=1), "lost_motion": U[:, :, -1],
           "singular_values": s, "motions": np.swapaxes(U, 1, 2)}
    out = {k: (v[0] if v.ndim > 1 else float(v[0])) if one else v for k, v in out.items()}
    out["length_m"] = L
    return out


# ---------------------------------------------------------------- closed-form inverse
def _meet(p, u, q, v, tol: float):
    """Point where two lines meet, or None (parallel, or further apart than ``tol``)."""
    c = np.cross(u, v)
    cc = float(c @ c)
    if cc < 1e-12:
        return None
    if abs(float((q - p) @ c)) / math.sqrt(cc) > tol:
        return None
    return p + u * float(np.cross(q - p, v) @ c) / cc


def _structure(arm: dict) -> dict:
    """The kind of a 6-joint arm with a closed-form inverse, from the axis lines at q = 0; ``{"why": ...}`` if none."""
    if arm["n"] != 6 or arm["prismatic"].any():
        return {"why": "it has not exactly 6 turning joints"}
    axes, _, M = _forward(arm, np.zeros((1, 6)))
    o, w = axes[0, :, :3, 3], axes[0, :, :3, 2]
    tol = 1e-9 * _char_length(arm)

    def par(i, j):
        return float(np.linalg.norm(np.cross(w[i], w[j]))) < 1e-9

    base = {"o": o, "w": w, "M": M[0]}
    if abs(float(w[0] @ w[1])) > 1e-9 or not par(1, 2):
        return {"why": "joint 2 is not square to joint 1, or joint 3 is not parallel to joint 2"}
    W = _meet(o[3], w[3], o[4], w[4], tol)
    if W is not None and float(np.linalg.norm(np.cross(W - o[5], w[5]))) < tol and not par(4, 5):
        return dict(base, kind="spherical_wrist", W=W, first=w[3])
    if par(1, 3) and not par(3, 4):
        W = _meet(o[4], w[4], o[5], w[5], tol)
        if W is not None:
            return dict(base, kind="ur", W=W, first=w[1])
    return {"why": "the axes 4, 5, 6 do not meet in one point, and the arm is not of the UR type "
                   "(axes 2, 3, 4 parallel, axes 5 and 6 meeting)"}


def _acos(x: np.ndarray) -> np.ndarray:
    """acos with nan outside [-1, 1]; 1e-12 of rounding is allowed."""
    with np.errstate(invalid="ignore"):
        return np.where(np.abs(x) <= 1 + 1e-12, np.arccos(np.clip(x, -1, 1)), np.nan)


def _turn(w: np.ndarray, a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Angle about ``w`` that takes ``a`` to ``b`` (last axis 3), and the smaller distance of the two from the axis."""
    a = a - (a @ w)[..., None] * w
    b = b - (b @ w)[..., None] * w
    ang = np.arctan2(np.cross(a, b) @ w, np.sum(a * b, axis=-1))
    return ang, np.minimum(np.linalg.norm(a, axis=-1), np.linalg.norm(b, axis=-1))


def _three_angles(R, first, middle, last, sign, tol, free_first=0.0):
    """Factor three axis rotations, including a free first angle at a pole. 三軸の回転に分け、極では第一角を指定。"""
    image = R @ last
    fm, lm = float(first @ middle), float(last @ middle)
    A = float(first @ last) - fm * lm
    B = float(first @ np.cross(middle, last))
    phase = math.atan2(B, A)
    if max(abs(fm), abs(lm)) < 1e-14:
        # The transverse component retains precision at both poles. 両極でも横成分の桁を保つ。
        sine = np.linalg.norm(np.cross(first, image), axis=-1)
        d = np.arctan2(sine, image @ first)
    else:
        d = _acos((image @ first - fm * lm) / math.hypot(A, B))
        sine = np.abs(np.sin(d))
    y = phase + sign * d
    Rm = _rot(middle, y)
    x, radius = _turn(first, Rm @ last, image)
    x = np.where(radius <= _POLE_EPS, free_first, x)
    # Recover the last angle from the residual, avoiding a second ill-conditioned angle at a pole.
    # 残りの回転から最後の角度を求め、極で二度不安定な角度を計算するのを避ける。
    probe = np.cross(last, np.eye(3)[np.argmin(np.abs(last))])
    remaining = np.swapaxes(_rot(first, x) @ Rm, -1, -2) @ R
    z, _ = _turn(last, probe, remaining @ probe)
    return x, y, z, (radius < tol) | (sine < tol), np.isnan(d)


def _closed_form(arm: dict, st: dict, T: np.ndarray, tol: float, *, swivel=None, families=None) -> tuple[np.ndarray, np.ndarray]:
    """All branches: q (N, 8, 6) and codes (N, 8). Branch bits: 4 = shoulder, 2 = wrist, 1 = elbow."""
    N = len(T)
    o, w, W = st["o"], st["w"], st["W"]
    L = _char_length(arm)
    G = T @ np.linalg.inv(st["M"])                     # the motion of the arm from q = 0, in the base frame
    code = np.zeros((N, 8), np.int8)
    q = np.empty((N, 8, 6))
    shoulder, wrist, elbow = (np.array([(b >> k) & 1 for b in range(8)]) * 2.0 - 1.0 for k in (2, 1, 0))
    # joint 1: the coordinate of W along axis 2 is not changed by the joints after joint 1
    p = np.einsum("nij,j->ni", G[:, :3, :3], W) + G[:, :3, 3] - o[0]
    ex = np.cross(w[1], w[0])
    px, py = p @ ex, p @ w[1]
    c = float((W - o[0]) @ w[1])
    r = np.hypot(px, py)
    lost = r < tol * L
    a = _acos(c / np.where(lost, 1.0, r))
    # rotating by -q1 takes the angle psi of (px, py) to psi - q1 (ex, w1, w0 is right-handed: ex x w1 = w0)
    sgn = float(np.cross(ex, w[1]) @ w[0])
    psi = np.arctan2(py, px)
    q[:, :, 0] = sgn * (psi[:, None] - (math.pi / 2 + shoulder * a[:, None]))
    if swivel is not None:
        q[lost, :, 0] = np.asarray(swivel)[lost, None] if abs(c) < tol * L else np.nan
    # the two answers for joint 1 fall together: W lies at the closest distance to axis 1
    edge1 = np.abs(np.sin(a)) < tol
    code[lost | edge1] = _SINGULAR
    code[np.isnan(a) & ~lost] = _UNREACHABLE
    R1 = _rot(w[0], -q[:, :, 0])
    R = R1 @ G[:, None, :3, :3]                        # motion with joint 1 taken away
    t = np.einsum("nbij,nj->nbi", R1, G[:, :3, 3] - o[0]) + o[0]

    def three(Rw, sign):
        """Rw = Rot(first, x) Rot(w5, y) Rot(w6, z) -> x, y, z, singular, unreachable."""
        free_first = 0.0 if swivel is None else np.asarray(swivel)[:, None]
        return _three_angles(Rw, st["first"], w[4], w[5], sign, tol, free_first)

    def planar(P, elbow_sign):
        """P = Rot(w2, q2 about o2) Rot(w3, q3 about o3) V, both axes parallel -> q2, q3."""
        flat = np.eye(3) - np.outer(w[1], w[1])
        u, v = flat @ (o[2] - o[1]), flat @ (V - o[2])
        lu, lv = float(np.linalg.norm(u)), float(np.linalg.norm(v))
        if min(lu, lv) < 1e-9 * L:
            raise ValueError("arm_ik: two of the axes 2, 3 and the wrist fall together; there is no elbow")
        D = (P - o[1]) @ flat
        d2 = np.sum(D * D, axis=-1)
        h = _acos((d2 - lu * lu - lv * lv) / (2 * lu * lv))
        s3 = 1.0 if float(w[1] @ w[2]) > 0 else -1.0
        start = math.atan2(float(np.cross(u, v) @ w[1]), float(u @ v))
        about = elbow_sign * h - start                # angle about w2 / 第2軸まわりの角度
        k = _rot(w[1], about) @ v + u
        q2, away = _turn(w[1], k, D)
        folded = away <= _POLE_EPS * L
        if swivel is not None:
            q2 = np.where(folded, np.asarray(swivel)[:, None], q2)
        return q2, s3 * about, (np.abs(np.sin(h)) < tol) | (away < tol * L), np.isnan(h), folded

    ur = st["kind"] == "ur"
    P = R @ W + t                                     # the wrist intersection / 手首軸の交点
    if ur:
        Rw = R
        x, q[:, :, 4], q[:, :, 5], sw, uw = three(R, wrist)
        back = R @ np.swapaxes(_rot(w[4], q[:, :, 4]) @ _rot(w[5], q[:, :, 5]), -1, -2)
        V = o[3]                                       # W is fixed by joints 5 and 6
        q[:, :, 1], q[:, :, 2], se, ue, folded = planar(back @ (V - W) + P, elbow)
        s3, s4 = (1.0 if float(w[1] @ w[k]) > 0 else -1.0 for k in (2, 3))
        q[:, :, 3] = s4 * (x - q[:, :, 1] - s3 * q[:, :, 2])
    else:
        V = W
        q[:, :, 1], q[:, :, 2], se, ue, folded = planar(P, elbow)
        Rw = np.swapaxes(_rot(w[1], q[:, :, 1]) @ _rot(w[2], q[:, :, 2]), -1, -2) @ R
        q[:, :, 3], q[:, :, 4], q[:, :, 5], sw, uw = three(Rw, wrist)
    if families is not None:
        # For a single target with a free wrist angle, retain the fixed geometry and vary only the coupled angles.
        # 手首角が自由な単一目標では固定の幾何を保存し、連動する角だけを変える。
        image = Rw[0] @ w[5]
        pole = (np.linalg.norm(np.cross(st["first"], image), axis=-1) <= _POLE_EPS) & ~lost[0]
        if ur:
            fold = folded[0] & ~pole
        else:
            fold = folded[0]
        families["other"] = np.flatnonzero(fold | (lost[0] & (abs(c) <= tol * L)))
        slots = np.arange(len(pole))
        indices = np.flatnonzero(pole & (((slots & 2) == 0) | ~pole[slots ^ 2]))
        if len(indices):
            sign = np.sign(image[indices] @ st["first"])
            base = q[0, indices]

            def wrist_family(phase, branch):
                angle, branch = np.broadcast_arrays(phase, branch)
                out = base[branch].copy()
                out[..., 3] = angle
                out[..., 5] -= sign[branch] * angle
                if ur:
                    centred = _rot(w[1], angle) @ (V - W) + P[0, indices[branch]]
                    out[..., 1], out[..., 2], _, _, _ = planar(centred, elbow[indices[branch]])
                    out[..., 3] = s4 * (angle - out[..., 1] - s3 * out[..., 2])
                return out

            families["wrist"] = (wrist_family, base[:, 5], sign)
            if ur:
                def wrist_lock_phases(joint, angle):
                    """Crossings of a locked planar joint. 固定した平面関節角を通る位相。"""
                    axis = w[1]
                    flat = np.eye(3) - np.outer(axis, axis)
                    u, v = flat @ (o[2] - o[1]), flat @ (V - o[2])
                    centre = (P[0, indices] - o[1]) @ flat
                    offset = flat @ (V - W)
                    # The lock gives |centre + Rot(axis, phase) offset| = radius.
                    # 固定角を代入すると、回転する偏位を含む距離の式になる。
                    if joint == 1:
                        centre -= _rot(axis, angle) @ u
                        radius = np.linalg.norm(v)
                    elif joint == 2:
                        radius = np.linalg.norm(u + _rot(axis, s3 * angle) @ v)
                    else:
                        offset -= _rot(axis, -s4 * angle) @ v
                        radius = np.linalg.norm(u)
                    return _phase_roots(2 * (centre @ offset), 2 * (centre @ np.cross(axis, offset)),
                                        radius**2 - (centre**2).sum(axis=1) - offset @ offset)

                families["wrist_lock_phases"] = wrist_lock_phases
    free = code == _OK
    code[free & (sw | se)] = _SINGULAR
    code[free & (uw | ue)] = _UNREACHABLE
    return q, code


def _into_limits(q: np.ndarray, limits: np.ndarray, turning: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Turning joints to (-pi, pi], then by as few full turns as bring them into the range; and which joints stay outside."""
    q = np.where(turning, math.pi - np.mod(math.pi - q, _TWO_PI), q)
    lo, hi = limits[:, 0], limits[:, 1]
    lo = lo - 1e-12 * np.maximum(1.0, np.where(np.isfinite(lo), np.abs(lo), 1.0))      # far out the angles themselves are coarser
    hi = hi + 1e-12 * np.maximum(1.0, np.where(np.isfinite(hi), np.abs(hi), 1.0))
    first, last = np.ceil((lo - q) / _TWO_PI), np.floor((hi - q) / _TWO_PI)            # all full turns that lead into the range
    q = np.where(turning & (first <= last), q + _TWO_PI * np.clip(0.0, first, last), q)
    return q, (q < lo) | (q > hi)


def _why(codes: np.ndarray) -> np.ndarray:
    """One word per pose: 'ok', or the reason nearest to success among its branches."""
    word = np.full(len(codes), "unreachable", dtype="U11")
    for c in (_NOT_FOUND, _SINGULAR, _LIMIT, _OK):
        word[(codes == c).any(axis=1)] = REASONS[c]
    return word


def _tally(codes: np.ndarray, one: bool) -> dict:
    """What the one word of :func:`_why` leaves out: the branches per reason, and whether a search may find more."""
    count = {w: (codes == c).sum(axis=1) for c, w in enumerate(REASONS)}
    more = count["singular"] > 0
    return {"reason_count": {w: int(v[0]) for w, v in count.items()} if one else count, "try_search": bool(more[0]) if one else more}


def _pose_error(T: np.ndarray, G: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Distance (m) and angle (rad) between two stacks of poses; exact for small angles."""
    d = np.linalg.norm(T[..., :3, 3] - G[..., :3, 3], axis=-1)
    f = np.linalg.norm(T[..., :3, :3] - G[..., :3, :3], axis=(-2, -1))
    return d, 2.0 * np.arcsin(np.clip(f / (2.0 * math.sqrt(2.0)), 0, 1))


def arm_ik(arm: dict, tip_pose, *, singular_tol: float = 1e-6) -> dict:
    """Inverse kinematics in closed form: all joint angles (up to 8 sets) that bring the tool tip to a pose.

    For arms with 6 turning joints where axis 2 is square to axis 1, axis 3 is parallel to axis 2, and either the axes
    4, 5, 6 meet in one point (most industrial arms) or the axes 2, 3, 4 are parallel and 5 and 6 meet (UR type). Any
    other arm is refused with the reason; use :func:`arm_ik_numeric` for it.

    ``tip_pose`` is ``(4, 4)`` or ``(N, 4, 4)``. Returned, with a leading axis ``N`` in the second case: ``q_rad``
    (8 x 6; nan where a branch has no answer), ``ok`` (8), ``count``, ``reason`` (8 words: ``ok``, ``unreachable``,
    ``singular``, ``limit``, ``not_found`` if the check at the end failed), ``why`` (one word for the pose, ``ok`` if there is any answer),
    ``limit_joints`` (8 x 6: the joints that are outside their range) and ``kind``. The place in the 8 always means the
    same branch (4 = shoulder, 2 = wrist, 1 = elbow), so neighbouring poses can be compared.

    ``why`` is one word and names the reason nearest to success, ``limit`` before ``singular``. ``reason_count`` gives the number
    of branches for every word (4 singular and 4 outside the ranges, say). ``try_search`` is True if a branch is singular:
    :func:`arm_ik_numeric` may then find an answer that is missing here, also where ``why`` is ``limit``.

    A pose at a singular position has no answer here: there two branches fall together or a joint can take any value.
    ``singular_tol`` (sine of the angle, or length / arm length) says how near counts. Angles are given in
    (-180, 180] degrees, moved by as few full turns as needed where only that lies in the range (a joint with the range 744 to
    746 degrees gets 745); with a range wider than a full turn
    (+-360 degrees of a UR5e) the same position is also reached with any joint 360 degrees further, as long as that lies in
    the range; those answers are **not** listed. The angles here can therefore be a full turn away from where the arm stands:
    use :func:`arm_ik_pen` with ``near_rad`` or ``armpath.arm_path`` with ``start_rad``, which take the turns into account.
    Every answer is put through :func:`arm_fk` before it is returned.
    """
    arm = _check_arm(arm)
    T, one = _check_poses("tip_pose", tip_pose)
    tol = _positive("singular_tol", singular_tol)
    st = _structure(arm)
    if "why" in st:
        raise ValueError("arm_ik: no closed form for this arm: %s; use arm_ik_numeric" % st["why"])
    q, code = _closed_form(arm, st, T, tol)
    q, outside = _into_limits(q, arm["limits"], np.ones(6, bool))
    outside &= (code == _OK)[..., None]
    code[(code == _OK) & outside.any(axis=2)] = _LIMIT
    _finish(arm, T, q, code)
    ok = code == _OK
    q[~ok] = np.nan
    out = {"q_rad": q, "ok": ok, "count": ok.sum(axis=1), "reason": np.array(REASONS)[code], "why": _why(code),
           "limit_joints": outside}
    if one:
        out = {k: v[0] for k, v in out.items()}
        out["count"], out["why"] = int(out["count"]), str(out["why"])
    out.update(_tally(code, one))
    out["kind"] = st["kind"]
    return out


def _finish(arm: dict, T: np.ndarray, q: np.ndarray, code: np.ndarray) -> None:
    """Put the answers through the forward kinematics; what does not come back is not an answer."""
    n_i, b_i = np.nonzero(code == _OK)
    if len(n_i):
        d, a = _pose_error(_forward(arm, q[n_i, b_i])[2], T[n_i])
        bad = ~((d <= 1e-6 * _char_length(arm)) & (a <= 1e-5))
        code[n_i[bad], b_i[bad]] = _NOT_FOUND


# ---------------------------------------------------------------- seven-axis inverse family / 七軸の逆解族
def _phase_roots(a, b, c):
    """Roots of a cos(t) + b sin(t) = c. 一次の三角方程式の解。"""
    radius = np.hypot(a, b)
    use = (radius > 32 * np.finfo(float).eps) & (np.abs(c) <= radius + 1e-14)
    offset = np.arctan2(b[use], a[use])
    delta = np.arccos(np.clip(c[use] / radius[use], -1.0, 1.0))
    return np.r_[offset - delta, offset + delta]


class _ElbowCircle:
    """Eight IK branches over the elbow circle of a spherical shoulder and wrist. 球状肩・手首の肘円の八分枝。"""

    def __init__(self, arm, target):
        axes, _, home = _forward(arm, np.zeros((1, 7)))
        o, w = axes[0, :, :3, 3], axes[0, :, :3, 2]
        length_tol = 1e-9 * _char_length(arm)
        S = _meet(o[0], w[0], o[1], w[1], length_tol)
        W = _meet(o[4], w[4], o[5], w[5], length_tol)
        message = "least_effort_pose: a seven-joint elbow circle requires a spherical shoulder and wrist and a centred elbow"
        if S is None or W is None or np.abs(np.sum(w[:-1] * w[1:], axis=1)).max() > 1e-9:
            raise ValueError(message)
        E = o[3] + ((S - o[3]) @ w[3]) * w[3]
        upper, fore = np.linalg.norm(E - S), np.linalg.norm(W - E)
        if (min(upper, fore) <= length_tol or
                max(np.linalg.norm(np.cross(E - S, w[2])), np.linalg.norm(np.cross(W - E, w[4])),
                    np.linalg.norm(np.cross(S - o[2], w[2])), np.linalg.norm(np.cross(W - o[6], w[6]))) > length_tol):
            raise ValueError(message)

        G = target @ np.linalg.inv(home[0])
        delta = G[:3, :3] @ W + G[:3, 3] - S
        distance = np.linalg.norm(delta)
        inner, outer = abs(upper - fore), upper + fore
        self.possible = distance > length_tol and inner - length_tol <= distance <= outer + length_tol
        if not self.possible:
            return
        direction = delta / distance
        d = np.clip(distance, inner, outer)
        roundoff = _POLE_EPS * outer
        if d - inner <= roundoff and inner > 0:
            d = inner
        if outer - d <= roundoff:
            d = outer
        self.extended = d == outer
        # Heron's formula retains the radius near a straight or fully folded elbow.
        # ヘロンの公式は伸び切った肘や折り畳んだ肘の近くでも半径を保つ。
        radius = math.sqrt(max((outer - d) * (outer + d) * (d - inner) * (d + inner), 0.0)) / (2 * d)
        along = (d * d + (upper - fore) * outer) / (2 * d)
        side = _z_to(direction)[:, 0]
        u = (along * direction + radius * side) / upper
        tangent = (radius * direction - along * side) / upper
        basis = np.column_stack((u, tangent, np.cross(u, tangent)))
        U, V = (E - S) / upper, (W - E) / fore
        bend_axis = np.cross(w[3], U)
        signs = np.array([-1.0, 1.0])
        bend = math.atan2(radius * d, along * (d - along) - radius * radius)
        self.elbows = signs * bend - math.atan2(bend_axis @ V, U @ V)
        self.axes = w
        self.shoulder = np.stack([basis @ np.stack([U, s * bend_axis, np.cross(U, s * bend_axis)]) for s in signs])
        self.back = _rot(w[3], -self.elbows)
        self.goal = G[:3, :3]
        self.direction = direction
        self.shoulder_point = S
        self.side = side
        self.elbow_offset = (E - o[3]) @ w[3]

    def phase(self, joint_pose):
        """Phase of an elbow point. 肘の位置を円周上の角度で表す。"""
        p = joint_pose[:3, 3] + self.elbow_offset * joint_pose[:3, 2] - self.shoulder_point
        return math.atan2(p @ np.cross(self.direction, self.side), p @ self.side)

    def rotations(self, phase, bend):
        shoulder = _rot(self.direction, phase) @ self.shoulder[bend]
        wrist = self.back[bend] @ np.swapaxes(shoulder, -1, -2) @ self.goal
        return shoulder, wrist

    def joints(self, phase, branch):
        """Angles for pairs of phases and branch indices. 円周角と分枝番号の組の関節角。"""
        phase, branch = np.broadcast_arrays(phase, branch)
        bend, shoulder_sign, wrist_sign = branch // 4, 2 * ((branch // 2) % 2) - 1, 2 * (branch % 2) - 1
        shoulder, wrist = self.rotations(phase, bend)
        w = self.axes
        a, b, c, _, _ = _three_angles(shoulder, *w[:3], shoulder_sign, 0.0)
        e, f, g, _, _ = _three_angles(wrist, *w[4:], wrist_sign, 0.0)
        return np.stack((a, b, c, self.elbows[bend], e, f, g), axis=-1)

    def limit_phases(self, limits, near):
        """Phases crossing a limit or turn seam, and closest approaches to the Euler poles.

        関節限界と回転数の切り替え、およびオイラー角の極に最も近い円周角。
        """
        # Every rotation matrix on the circle is affine in cos(phi) and sin(phi).
        # 円周上の回転行列の各成分は cos(phi) と sin(phi) の一次式。
        orbit = _rot(self.direction, np.array([0.0, math.pi, math.pi / 2]))[:, None] @ self.shoulder
        wrist = self.back @ orbit.swapaxes(-1, -2) @ self.goal
        cuts = np.column_stack((limits, near + math.pi))
        events = []
        poles = []
        for matrices, axes, angles in ((orbit, self.axes[:3], cuts[:3]), (wrist, self.axes[4:], cuts[4:])):
            first, middle, last = axes
            constant = (matrices[0] + matrices[1]) / 2
            components = np.stack((constant, matrices[0] - constant, matrices[2] - constant))
            forward, backward = components @ last, components.swapaxes(-1, -2) @ first
            normals_first = _rot(first, angles[0]) @ middle
            normals_last = _rot(last, -angles[2]) @ middle
            invariant = forward @ first
            middle_at = _rot(middle, angles[1]) @ last @ first
            for (k, a, b), level in ((forward @ normals_first.T, 0), (backward @ normals_last.T, 0),
                                      (invariant[..., None], middle_at)):
                a, b, c = np.broadcast_arrays(a, b, level - k)
                events.append(_phase_roots(a, b, c))
            extrema = np.arctan2(invariant[2], invariant[1])
            poles.extend([extrema, extrema + math.pi])
        return np.concatenate(events), np.concatenate(poles)


# ---------------------------------------------------------------- numerical inverse
_TASKS = ("pose", "axis", "position")


def _task_rows(J: np.ndarray, tip: np.ndarray, goal: np.ndarray, task: str, L: float):
    """(residual, Jacobian) of a task, lengths divided by ``L``. ``axis`` has 5 rows: turning about the pen is free."""
    e = (goal[:, :3, 3] - tip[:, :3, 3]) / L
    Jp = J[:, :3] / L
    if isinstance(task, str) and task == "position":
        return e, Jp
    if isinstance(task, str) and task == "axis":
        z, g = tip[:, :3, 2], goal[:, :3, 2]
        c = np.cross(z, g)
        s = np.linalg.norm(c, axis=1)
        ang = np.arctan2(s, np.sum(z * g, axis=1))
        side = tip[:, :3, 0]                           # opposite direction: any axis square to the pen will do
        rot = np.where((s > 1e-12)[:, None], c * (ang / np.maximum(s, 1e-300))[:, None],
                       np.where((ang > 1)[:, None], side * math.pi, 0.0))
        B = np.swapaxes(tip[:, :3, :2], 1, 2)          # the two directions square to the pen
        return np.concatenate([e, np.einsum("nij,nj->ni", B, rot)], axis=1), np.concatenate([Jp, B @ J[:, 3:]], axis=1)
    from scipy.spatial.transform import Rotation
    rot = Rotation.from_matrix(goal[:, :3, :3] @ np.swapaxes(tip[:, :3, :3], 1, 2)).as_rotvec()
    rows, jac = np.concatenate([e, rot], axis=1), np.concatenate([Jp, J[:, 3:]], axis=1)
    if isinstance(task, np.ndarray):
        # Keep the positional rows for _errors, with zero weight on unselected components.
        # _errors のために行を残し、指定外の成分の重みを零にする。
        rows *= task
        jac *= task[:, None]
    return rows, jac


def _errors(e: np.ndarray, L: float) -> tuple[np.ndarray, np.ndarray]:
    return np.linalg.norm(e[:, :3], axis=1) * L, np.linalg.norm(e[:, 3:], axis=1)


def _descend(arm, goal, q, task, limits, L, pos_tol, ang_tol, iterations, *, all_starts=False):
    """Damped least squares from several starts at once; the joints never leave ``limits``."""
    lo, hi = limits[:, 0], limits[:, 1]
    q = np.clip(q, lo, hi)
    goal = np.broadcast_to(goal, (len(q), 4, 4))

    def look(x):
        axes, _, tip = _forward(arm, x)
        return _task_rows(_jacobian(axes, tip, arm["prismatic"]), tip, goal, task, L)

    e, J = look(q)
    cost = np.sum(e * e, axis=1)
    lam = np.full(len(q), 1e-2)
    eye = np.eye(arm["n"])
    for _ in range(iterations):
        d, a = _errors(e, L)
        close = (d <= 0.01 * pos_tol) & (a <= 0.01 * ang_tol)
        done = close.all() if all_starts else close.any()
        if done:
            break
        g = np.einsum("nji,nj->ni", J, e)
        # a joint at the end of its range that is pushed further out is held for this step
        held = (lo == hi) | ((q <= lo) & (g < 0)) | ((q >= hi) & (g > 0))
        Jf = np.where(held[:, None, :], 0.0, J)
        H = np.swapaxes(Jf, 1, 2) @ Jf + lam[:, None, None] * eye
        step = np.linalg.solve(H, np.where(held, 0.0, g)[..., None])[..., 0]
        big = np.abs(step).max(axis=1)
        step *= np.minimum(1.0, 1.0 / np.maximum(big, 1e-300))[:, None]
        new = np.clip(q + step, lo, hi)
        e2, J2 = look(new)
        c2 = np.sum(e2 * e2, axis=1)
        better = c2 < cost
        q = np.where(better[:, None], new, q)
        e, J = np.where(better[:, None], e2, e), np.where(better[:, None, None], J2, J)
        cost = np.where(better, c2, cost)
        lam = np.clip(np.where(better, lam * 0.2, lam * 5.0), 1e-14, 1e6)
    return q, e, J


def arm_ik_numeric(arm: dict, tip_pose, *, task: str = "pose", start_rad=None, starts: int = 24,
                   pos_tol_m: float = 1e-7, ang_tol_rad: float = 1e-6, singular_tol: float = 1e-6,
                   iterations: int = 150, seed: int = 0) -> dict:
    """Inverse kinematics by search, for any robot arm in a row (7 joints, sliding joints): one set of joint values, or none.

    ``task`` says what must agree: ``"pose"`` (position and orientation), ``"axis"`` (position and the direction of the
    tool, turning about it is free: a pen) or ``"position"``. The search is damped least squares inside the joint
    ranges, first from ``start_rad`` (else the middle of the ranges), then from ``starts - 1`` random ones (``seed``).

    An answer is given only when the tip is within ``pos_tol_m`` and ``ang_tol_rad``. Otherwise ``q_rad`` is nan and
    ``why`` is ``unreachable`` (further than the stretched arm), ``limit`` (found only outside the ranges) or ``not_found``.
    ``smallest`` is the nearness of the answer to a singular position, the smallest singular value of the task (0 = a
    direction of motion is lost; compare :func:`arm_manipulability`). An answer below ``singular_tol`` is put aside while
    other starts are tried, and returned if there is no better one: it does reach the pose, but look at ``smallest``.
    ``not_found`` is no proof that no answer exists. ``error_m`` and ``error_rad`` are those of the best try, in every
    case. ``(N, 4, 4)`` poses are solved one after another, each starting from the answer before it.
    """
    arm = _check_arm(arm)
    T, one = _check_poses("tip_pose", tip_pose)
    if task not in _TASKS:
        raise ValueError("task must be one of %s, got %r" % (_TASKS, task))
    for key, v in (("starts", starts), ("iterations", iterations)):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or v < 1:
            raise ValueError("%s must be a whole number of at least 1, got %r" % (key, v))
    pos_tol, ang_tol, s_tol = (_positive(k, v) for k, v in (("pos_tol_m", pos_tol_m), ("ang_tol_rad", ang_tol_rad),
                                                            ("singular_tol", singular_tol)))
    n, lim, slide = arm["n"], arm["limits"], arm["prismatic"]
    L = _char_length(arm)
    lo = np.where(np.isfinite(lim[:, 0]), lim[:, 0], np.where(slide, -L, -math.pi))
    hi = np.where(np.isfinite(lim[:, 1]), lim[:, 1], np.where(slide, L, math.pi))
    lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
    rng = np.random.default_rng(seed)
    draw = rng.uniform(lo, hi, size=(int(starts), n))
    first = 0.5 * (lo + hi) if start_rad is None else _finite("start_rad", start_rad, (n,))
    rank = _rank(arm, task)                            # directions the arm has at all
    wide = np.where(slide[:, None], lim, [-np.inf, np.inf])
    reach, origin = _reach(arm), arm["pre"][0][:3, 3]
    N = len(T)
    out_q, err, why, small = np.full((N, n), np.nan), np.empty((N, 2)), np.empty(N, dtype="U11"), np.full(N, np.nan)
    for i in range(N):
        x0 = draw.copy()
        x0[0] = first
        far = float(np.linalg.norm(T[i, :3, 3] - origin)) > reach * (1 + 1e-9) + pos_tol
        hit, lost = None, False
        best = np.inf
        for x in (x0[:1], x0[1:]):                     # the given start alone, then the others
            while len(x) and hit is None:
                q, e, J = _descend(arm, T[i], x, task, lim, L, pos_tol, ang_tol, iterations)
                d, a = _errors(e, L)
                k = int(np.argmin(d / L + a))
                if not lost and d[k] / L + a[k] < best:
                    best, err[i] = d[k] / L + a[k], (d[k], a[k])
                good = (d <= pos_tol) & (a <= ang_tol)
                if not good.any():
                    break
                s = np.linalg.svd(J, compute_uv=False)[:, rank - 1] if rank else np.zeros(len(q))
                fine = good & (s >= s_tol)
                if fine.any():
                    hit = int(np.argmin(np.where(fine, d / L + a, np.inf)))
                    out_q[i], err[i], why[i], small[i] = q[hit], (d[hit], a[hit]), "ok", s[hit]
                    first = q[hit]
                else:                                  # only singular ones so far: the other starts go on
                    m = int(np.argmax(np.where(good, s, -1.0)))
                    if not lost or s[m] > small[i]:
                        out_q[i], err[i], small[i] = q[m], (d[m], a[m]), s[m]
                    lost = True
                    x = q[~good]
            if hit is not None or far:
                break
        if hit is not None:
            continue
        if lost:
            why[i], first = "ok", out_q[i]
        elif far:
            why[i] = "unreachable"
        else:
            why[i] = "not_found"
            if np.isfinite(lim[~slide]).any():
                _, e, _ = _descend(arm, T[i], x0, task, wide, L, pos_tol, ang_tol, iterations)
                d, a = _errors(e, L)
                if ((d <= pos_tol) & (a <= ang_tol)).any():
                    why[i] = "limit"
    out = {"q_rad": out_q, "ok": why == "ok", "why": why, "error_m": err[:, 0], "error_rad": err[:, 1], "smallest": small}
    if one:
        out = {"q_rad": out_q[0], "ok": bool(why[0] == "ok"), "why": str(why[0]), "error_m": float(err[0, 0]),
               "error_rad": float(err[0, 1]), "smallest": float(small[0])}
    out["task"] = task
    return out


def _nearest_turns(arm: dict, q: np.ndarray, near: np.ndarray) -> np.ndarray:
    """The same positions with every turning joint moved by full turns as near to ``near`` as its range allows."""
    lo, hi = arm["limits"][:, 0], arm["limits"][:, 1]
    a, b = np.ceil((lo - q) / _TWO_PI - 1e-9), np.floor((hi - q) / _TWO_PI + 1e-9)
    k = np.clip(np.round((near - q) / _TWO_PI), a, np.maximum(a, b))
    return np.where(arm["prismatic"], q, q + _TWO_PI * k)


def _roll_at(arm: dict, q: np.ndarray, R: np.ndarray) -> float:
    """Turn about the pen, counted from the frame ``R``, that the arm has at ``q``."""
    A = R.T @ _forward(arm, q[None])[2][0, :3, :3]
    return math.atan2(A[1, 0] - A[0, 1], A[0, 0] + A[1, 1])


def arm_ik_pen(arm: dict, points_m, direction, *, rolls: int = 36, near_rad=None) -> dict:
    """Inverse kinematics for a pen: the tip at each point, the pen along ``direction``, turned about itself as it likes.

    ``points_m`` is ``(3,)`` or ``(N, 3)``, ``direction`` one vector or one per point; it points out of the tip, that is
    into the paper. The turn about the pen is free, which is used: for an arm with a closed form ``rolls`` turns are
    tried with all branches of :func:`arm_ik`; for another arm the search of :func:`arm_ik_numeric` leaves it out.

    Returned per point: ``q_rad`` (n; nan without an answer) and ``why``, and all ``candidates_rad`` (K x n, nan where
    there is none), from which a path can choose. ``q_rad`` is the candidate nearest to ``near_rad`` (largest joint
    difference) if that is given, else the one furthest from a singular position. With ``near_rad`` every candidate is
    given with the full turns that bring it nearest within the ranges (a joint at 200 degrees stays there and is not moved
    to -160), and the turn about the pen that the arm has there is among those tried. Without it the angles are those of
    :func:`arm_ik`, in (-180, 180] degrees where the range allows. ``roll_rad`` (K) is the turn of each
    candidate, counted from an arbitrary but fixed direction (N x K if ``near_rad`` and one ``direction`` per point are
    given); nan for the search. ``smallest`` is how near ``q_rad`` is to a singular position for a pen (smallest singular value
    of ``"axis"`` in :func:`arm_ik_numeric`; 0 = a direction of motion is lost): an answer near one is given, so look at it.
    ``reason_count`` and ``try_search`` are those of :func:`arm_ik`, over all turns and branches: with ``try_search`` True,
    ``arm_ik_numeric(..., task="axis")`` may find an answer that is missing here.
    """
    arm = _check_arm(arm)
    P = _finite("points_m", points_m)
    if P.ndim not in (1, 2) or P.shape[-1] != 3:
        raise ValueError("points_m must be (3,) or (N, 3), got %s" % (P.shape,))
    one, P = P.ndim == 1, np.atleast_2d(P)
    if not len(P):
        raise ValueError("points_m has no points")
    D = _finite("direction", direction)
    if D.shape not in ((3,), P.shape):
        raise ValueError("direction must be (3,) or one vector per point, got %s" % (D.shape,))
    if isinstance(rolls, bool) or not isinstance(rolls, (int, np.integer)) or rolls < 1:
        raise ValueError("rolls must be a whole number of at least 1, got %r" % (rolls,))
    near = None if near_rad is None else _finite("near_rad", near_rad, (arm["n"],))
    N, n = len(P), arm["n"]
    G = np.tile(np.eye(4), (N, 1, 1))
    G[:, :3, 3] = P
    if D.ndim == 1:
        G[:, :3, :3] = _z_to(_unit("direction", D))
    else:
        for i in range(N):
            G[i, :3, :3] = _z_to(_unit("direction", D[i]))
    if "why" in _structure(arm):
        r = arm_ik_numeric(arm, G, task="axis", start_rad=near)
        cand, roll, why = r["q_rad"][:, None], np.array([np.nan]), r["why"]
        code = np.array([[REASONS.index(x)] for x in why])
    else:
        turn = np.arange(rolls) * (_TWO_PI / rolls)
        if near is not None:                           # the turn the arm has at ``near_rad`` is one of them, at every point
            own = np.array([_roll_at(arm, near, g[:3, :3]) for g in (G if D.ndim == 2 else G[:1])])
            turn = own[:, None] + turn
        spin = np.zeros(np.shape(turn) + (4, 4))
        spin[..., 0, 0] = spin[..., 1, 1] = np.cos(turn)
        spin[..., 1, 0] = np.sin(turn)
        spin[..., 0, 1] = -spin[..., 1, 0]
        spin[..., 2, 2] = spin[..., 3, 3] = 1.0
        every = G[:, None] @ spin
        turn = turn[0] if near is not None and D.ndim == 1 else turn
        r = arm_ik(arm, every.reshape(-1, 4, 4))
        cand, roll = r["q_rad"].reshape(N, -1, n), np.repeat(turn, 8, axis=-1)
        code = np.vectorize(REASONS.index, otypes=[int])(r["reason"]).reshape(N, -1)
        why = _why(code)
    if near is not None:
        cand = _nearest_turns(arm, cand, near)
    good = ~np.isnan(cand[:, :, 0])
    score = np.full(good.shape, -np.inf)
    if good.any():
        if near is not None:
            score[good] = -np.abs(cand[good] - near).max(axis=1)
        else:
            axes, _, tip = _forward(arm, cand[good])
            _, J = _task_rows(_jacobian(axes, tip, arm["prismatic"]), tip, tip, "axis", _char_length(arm))
            score[good] = np.linalg.svd(J, compute_uv=False)[:, -1]
    best = cand[np.arange(N), np.argmax(score, axis=1)]
    small, found = np.full(N, np.nan), good.any(axis=1)
    if found.any():
        axes, _, tip = _forward(arm, best[found])
        _, J = _task_rows(_jacobian(axes, tip, arm["prismatic"]), tip, tip, "axis", _char_length(arm))
        small[found] = np.linalg.svd(J, compute_uv=False)[:, max(_rank(arm, "axis"), 1) - 1]
    out = {"q_rad": best, "ok": found, "why": why, "smallest": small, "candidates_rad": cand}
    if one:
        out = {"q_rad": best[0], "ok": bool(found[0]), "why": str(why[0]), "smallest": float(small[0]), "candidates_rad": cand[0]}
    out["roll_rad"] = roll
    out.update(_tally(code, one))
    return out
