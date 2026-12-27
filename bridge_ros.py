# -*- coding: utf-8 -*-
"""bridge_ros — ROS 2 messages as plain dicts: pictures, depth, point clouds, poses and joint paths. ROS is not needed.

A message is ``{"type": "sensor_msgs/msg/Image", "msg": {...}, "notes": [...]}``; ``msg`` has the fields of the ``.msg`` file.

* :func:`ros_message` — from what Fullseye has; :func:`ros_value` — back.
* :func:`ros_text` / :func:`ros_from_text` — the JSON that ``rosbridge_server`` takes and sends over a WebSocket. So a PC without
  ROS talks to a robot by text messages. Inside a ROS node, ``rosidl_runtime_py.set_message_fields`` fills a message from ``msg``.

ROS measures in metres and radians (REP 103), turns are written x, y, z, w, and the camera looks along +z with +x to the right and +y
down. Fullseye never guesses a unit: it has to be said, and is converted here.
"""
from __future__ import annotations

import base64
import binascii
import json
from typing import Any, Mapping, Optional

import numpy as np

__all__ = ["ros_message", "ros_value", "ros_text", "ros_from_text"]

_METRES = {"m": 1.0, "cm": 1e-2, "mm": 1e-3, "um": 1e-6, "inch": 0.0254}
_IMAGE, _CLOUD = "sensor_msgs/msg/Image", "sensor_msgs/msg/PointCloud2"
_POSE, _PATH = "geometry_msgs/msg/PoseStamped", "trajectory_msgs/msg/JointTrajectory"
#: encoding -> (numpy type, colours, value of white; None = a distance)
_ENCODINGS = {"mono8": ("u1", 1, 255), "mono16": ("u2", 1, 65535), "rgb8": ("u1", 3, 255), "bgr8": ("u1", 3, 255),
              "rgba8": ("u1", 4, 255), "bgra8": ("u1", 4, 255), "32FC1": ("f4", 1, None), "16UC1": ("u2", 1, None)}
_FIELDS = {1: "i1", 2: "u1", 3: "i2", 4: "u2", 5: "i4", 6: "u4", 7: "f4", 8: "f8"}
_CODES = {v: k for k, v in _FIELDS.items()}
_MAX_BYTES = 1 << 31


def _scale(op, unit):
    if unit not in _METRES:
        raise ValueError("%s: ROS measures in metres. Say the unit of your values: %s, got %r" % (op, ", ".join(_METRES), unit))
    return _METRES[unit]


def _nanoseconds(op, t, what):
    """Time of a message as one number; ``sec`` is an int32 and ``nanosec`` less than one second, else it would be another time."""
    sec, nano = t["sec"], t["nanosec"]
    for name, v, low, high in (("sec", sec, -2 ** 31, 2 ** 31), ("nanosec", nano, 0, 10 ** 9)):
        if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or not low <= v < high:
            raise ValueError("%s: %s of %s must be a whole number from %d to %d, got %r" % (op, name, what, low, high - 1, v))
    return int(sec) * 10 ** 9 + int(nano)


def _split(ns):
    return {"sec": int(ns // 10 ** 9), "nanosec": int(ns % 10 ** 9)}


def _angle(op, angle):
    if angle not in ("rad", "deg"):
        raise ValueError("%s: ROS measures turns in radians. Say angle='rad' or 'deg' for your values, got %r" % (op, angle))
    return np.pi / 180 if angle == "deg" else 1.0


def ros_message(value: Any, type: str, *, frame_id: str, stamp_ns: int = 0, unit: Optional[str] = None, angle: Optional[str] = None,
                encoding: Optional[str] = None) -> dict:
    """Make a ROS 2 message from a picture, a depth picture, a point cloud, a pose or a path of joint angles.

    Parameters
    ----------
    value : array or dict
        ``Image``: ``(H, W)`` or ``(H, W, 3)`` red-green-blue, 0 to 1; or a depth picture, with ``encoding`` ``"32FC1"`` or ``"16UC1"``.
        ``PointCloud2``: what :func:`cloud_make` returns, or ``(N, 3)``.
        ``PoseStamped``: ``{"rotation": (3, 3), "translation": (3,)}``, or a 4 x 4 matrix.
        ``JointTrajectory``: ``{"joints": [names], "positions": (T, J), "times": (T,) seconds}``, and if known ``"velocities"``.
        Sliding joints are named in ``"sliding"``; their values are in ``unit``.
    type : str
        ``"Image"``, ``"PointCloud2"``, ``"PoseStamped"`` or ``"JointTrajectory"``; the full name works too.
    frame_id : str
        The frame in which the values are given, such as ``"camera_optical_frame"`` or ``"base_link"``.
    stamp_ns : int
        Time of the exposure in nanoseconds since 1970. 0 means "not known".
    unit : {"m", "cm", "mm", "um", "inch"}, optional
        Unit of depth, points, translation, sliding joints. Required, except for a cloud that carries its own.
    angle : {"rad", "deg"}, optional
        Unit of the joint angles. Required for a path.
    encoding : str, optional
        ``Image`` only: ``"mono8"``, ``"mono16"``, ``"rgb8"``, ``"bgr8"``, ``"32FC1"`` (metres), ``"16UC1"`` (millimetres, 0 = no value).
        Default ``"mono8"`` or ``"rgb8"``.

    Returns
    -------
    dict
        ``type`` (full name), ``msg`` (fields of the message, binary ones as ``bytes``) and ``notes``: what the message cannot hold.

    Examples
    --------
    >>> import numpy as np
    >>> pose = {"rotation": np.eye(3), "translation": [250.0, 0.0, 100.0]}
    >>> m = ros_message(pose, "PoseStamped", frame_id="base_link", unit="mm")
    >>> m["msg"]["pose"]["position"], m["msg"]["pose"]["orientation"]["w"]
    ({'x': 0.25, 'y': 0.0, 'z': 0.1}, 1.0)
    """
    op, short = "ros_message", str(type).split("/")[-1]
    make = {"Image": _image, "PointCloud2": _cloud, "PoseStamped": _pose, "JointTrajectory": _path}.get(short)
    if make is None:
        raise ValueError("%s: type must be Image, PointCloud2, PoseStamped or JointTrajectory, got %r" % (op, type))
    if not isinstance(frame_id, str) or not frame_id.strip():
        raise ValueError("%s: frame_id must name the frame of the values, such as 'base_link'" % op)
    if isinstance(stamp_ns, bool) or not isinstance(stamp_ns, (int, np.integer)) or not 0 <= stamp_ns < 2 ** 31 * 10 ** 9:
        raise ValueError("%s: stamp_ns must be a whole number of nanoseconds since 1970, got %r" % (op, stamp_ns))
    for name, given, right in (("encoding", encoding, ("Image",)), ("angle", angle, ("JointTrajectory",))):
        if given is not None and short not in right:
            raise ValueError("%s: %s is not for %s" % (op, name, short))
    notes: list = []
    full, body = make(op, value, unit, angle, encoding, notes)
    if stamp_ns == 0:
        notes.append("no time was given (stamp_ns); ROS reads 0 as 'the latest'")
    return {"type": full, "msg": {"header": {"stamp": _split(stamp_ns), "frame_id": frame_id}, **body}, "notes": notes}


def _image(op, value, unit, angle, encoding, notes):
    a = np.asarray(value)
    if a.ndim not in (2, 3) or a.size == 0 or a.dtype.kind not in "buif":
        raise ValueError("%s: a picture is (H, W) or (H, W, 3), got %s %s" % (op, a.dtype, a.shape))
    encoding = encoding or ("mono8" if a.ndim == 2 else "rgb8")
    if encoding not in _ENCODINGS or encoding in ("rgba8", "bgra8"):
        raise ValueError("%s: encoding %r is not written; use mono8, mono16, rgb8, bgr8, 32FC1 or 16UC1" % (op, encoding))
    kind, _, top = _ENCODINGS[encoding]
    if top is not None:
        if unit is not None:
            raise ValueError("%s: a picture has no unit; for a depth picture say encoding='32FC1' or '16UC1'" % op)
        from bridge_picture import picture_to
        out = picture_to(a, colors={"m": "gray", "r": "rgb", "b": "bgr"}[encoding[0]], top=top)
    else:
        if a.ndim != 2:
            raise ValueError("%s: a depth picture is (H, W), got %s" % (op, a.shape))
        d = a.astype(np.float64) * _scale(op, unit)
        if (d[np.isfinite(d)] < 0).any():
            raise ValueError("%s: the depth has values below 0" % op)
        if encoding == "32FC1":
            out = d.astype(np.float32)
        else:
            mm = np.rint(d * 1000)
            none = ~np.isfinite(mm)
            if (mm[~none] > 65535).any():
                raise ValueError("%s: 16UC1 ends at 65.535 m; use 32FC1" % op)
            near = int((mm == 0).sum())
            if near:
                notes.append("%d pixels are nearer than 0.5 mm or 0, which 16UC1 reads as 'no value'" % near)
            moved = np.abs(mm - d * 1000)[~none]
            if moved.size and moved.max() > 1e-6:
                notes.append("the depth was rounded to 1 mm (up to %.3g mm); 32FC1 keeps more" % moved.max())
            out = np.where(none, 0, mm).astype(np.uint16)
    h, w = out.shape[:2]
    out = out.astype(out.dtype.newbyteorder("<"))
    return _IMAGE, {"height": h, "width": w, "encoding": encoding, "is_bigendian": 0, "step": int(out.nbytes // h), "data": out.tobytes()}


def _cloud(op, value, unit, angle, encoding, notes):
    from cloudio import cloud_make
    c = cloud_make(value)
    own = c.get("unit")
    if own and unit and own != unit:
        raise ValueError("%s: the cloud says it is in %r, not %r" % (op, own, unit))
    p = c["points"]
    xyz = p * _scale(op, own or unit)
    small = xyz.astype(np.float32)
    off = float(np.nanmax(np.abs(small - xyz))) if len(p) else 0.0
    span = float(np.nanmax(np.nanmax(xyz, 0) - np.nanmin(xyz, 0))) if len(p) else 0.0
    if off > 1e-6 * max(span, 1e-12):
        notes.append("the coordinates moved by up to %.3g m, as ROS clouds are float32; subtract a fixed origin first" % off)
    cols = [(n, small[:, i]) for i, n in enumerate("xyz")]
    if c.get("normals") is not None:
        cols += [("normal_" + n, np.asarray(c["normals"][:, i], np.float32)) for i, n in enumerate("xyz")]
    if c.get("colors") is not None:
        rgb = np.rint(np.asarray(c["colors"]) * 255)
        if not np.isfinite(rgb).all():
            raise ValueError("%s: a colour of the cloud is not a number" % op)
        rgb = rgb.astype(np.uint32)
        cols.append(("rgb", (rgb[:, 0] << 16 | rgb[:, 1] << 8 | rgb[:, 2]).view(np.float32)))
        notes.append("colours are 8 bits in a ROS cloud")
    for name, v in c["attributes"].items():
        if name in dict(cols):
            raise ValueError("%s: the value %r has the name of a field of its own" % (op, name))
        v = np.asarray(v)
        t = {"b1": "u1", "f2": "f4"}.get(v.dtype.str[1:], v.dtype.str[1:])
        if t in ("i8", "u8"):
            if len(v) and (v.min() < -2 ** 31 or v.max() >= 2 ** 31):
                raise ValueError("%s: %r has numbers beyond 32 bits, which this message cannot hold" % (op, name))
            t = "i4"
        if t not in _CODES:
            raise ValueError("%s: %r holds %s, which this message cannot hold" % (op, name, v.dtype))
        if t != v.dtype.str[1:]:
            notes.append("%r is %s in the message, which has no %s" % (name, np.dtype(t).name, v.dtype.name))
        cols.append((name, v.astype(t)))
    for part in ("pose", "index"):
        if c.get(part) is not None:
            notes.append("%s of the cloud was left out%s" % (part, "; send it as a PoseStamped" if part == "pose" else ""))
    form = np.dtype([(n, v.dtype.newbyteorder("<")) for n, v in cols])
    rec = np.empty(len(p), form)
    for n, v in cols:
        rec[n] = v
    fields = [{"name": n, "offset": form.fields[n][1], "datatype": _CODES[v.dtype.str[1:]], "count": 1} for n, v in cols]
    return _CLOUD, {"height": 1, "width": len(p), "fields": fields, "is_bigendian": False, "point_step": form.itemsize,
                    "row_step": form.itemsize * len(p), "data": rec.tobytes(), "is_dense": bool(np.isfinite(small).all())}


def _pose(op, value, unit, angle, encoding, notes):
    from cloudio import _pose as checked, _rot_to_quat
    if not isinstance(value, Mapping):
        t = np.asarray(value, np.float64)
        if t.shape != (4, 4) or not np.allclose(t[3], (0, 0, 0, 1)):
            raise ValueError("%s: a pose is {'rotation', 'translation'} or a 4 x 4 matrix with the last row 0 0 0 1" % op)
        value = {"rotation": t[:3, :3], "translation": t[:3, 3]}
    p = checked(op, value)
    xyz = p["translation"] * _scale(op, unit)
    w, x, y, z = (float(v) for v in _rot_to_quat(p["rotation"]))
    return _POSE, {"pose": {"position": dict(zip("xyz", xyz.tolist())), "orientation": {"x": x, "y": y, "z": z, "w": w}}}


def _path(op, value, unit, angle, encoding, notes):
    if not isinstance(value, Mapping) or not {"joints", "positions", "times"} <= set(value):
        raise ValueError("%s: a path is {'joints': names, 'positions': (T, J), 'times': (T,)}" % op)
    joints = [str(v) for v in value["joints"]]
    q, t = np.asarray(value["positions"], np.float64), np.asarray(value["times"], np.float64)
    if q.ndim != 2 or q.shape != (len(t), len(joints)) or t.ndim != 1 or len(set(joints)) != len(joints):
        raise ValueError("%s: %d joints (all different) and %s times need positions (T, J), got %s" % (op, len(joints), t.shape, q.shape))
    if not (np.isfinite(q).all() and np.isfinite(t).all()) or (t < 0).any() or (t >= 2 ** 31 - 1).any() or (np.diff(t) <= 0).any():
        raise ValueError("%s: positions and times must be finite, and the times rise from 0 or later, in seconds" % op)
    slide = value.get("sliding")
    slide = {slide} if isinstance(slide, str) else set(map(str, () if slide is None else slide))
    if not slide <= set(joints):
        raise ValueError("%s: 'sliding' names a joint that is not there" % op)
    turn = 1.0 if slide == set(joints) else _angle(op, angle)                              # a name may come twice in 'sliding': count joints, not names
    per = np.array([_scale(op, unit) if j in slide else turn for j in joints])
    v = value.get("velocities")
    if v is not None:
        v = np.asarray(v, np.float64)
        if v.shape != q.shape or not np.isfinite(v).all():
            raise ValueError("%s: velocities must have the shape of positions, %s" % (op, q.shape))
        v = v * per
    left = sorted(set(value) - {"joints", "positions", "times", "velocities", "sliding"})
    if left:
        notes.append("left out of the path: " + ", ".join(map(str, left)))
    q = q * per
    return _PATH, {"joint_names": joints, "points": [
        {"positions": q[i].tolist(), "velocities": [] if v is None else v[i].tolist(), "accelerations": [], "effort": [],
         "time_from_start": _split(int(round(float(t[i]) * 1e9)))} for i in range(len(t))]}


def _bytes(op, v):
    if isinstance(v, str):
        try:
            return base64.b64decode(v, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("%s: the data is not base64" % op) from None
    if isinstance(v, (bytes, bytearray, memoryview)):
        return bytes(v)
    a = np.asarray(v)
    if a.ndim != 1 or a.dtype.kind not in "iu" and a.size or (a.size and (a.min() < 0 or a.max() > 255)):
        raise ValueError("%s: the data must be bytes" % op)
    return a.astype(np.uint8).tobytes()


def ros_value(message: Any) -> dict:
    """Take the content out of a ROS 2 message, in the form that the functions of Fullseye take.

    Parameters
    ----------
    message : dict
        ``{"type", "msg"}`` from :func:`ros_message` or :func:`ros_from_text`. The binary fields may be bytes, a list of numbers or base64.

    Returns
    -------
    dict
        Always ``frame_id``, ``stamp_ns`` and ``notes``, and

        * ``Image``: ``image`` (red-green-blue or grey, 0 to 1), or ``depth`` in metres (``nan`` = no value, also for a depth below 0) with ``unit``;
        * ``PointCloud2``: ``cloud`` in metres, with every field, see :func:`cloud_make`;
        * ``PoseStamped``: ``pose`` with ``rotation`` and ``translation``, and ``unit``;
        * ``JointTrajectory``: ``path`` with ``joints``, ``positions``, ``times``, ``velocities``; radians, metres for sliding joints.

    Raises
    ------
    ValueError
        When the sizes in the message do not fit its data. Nothing is filled up.

    Examples
    --------
    >>> import numpy as np
    >>> m = ros_message(np.array([[0.0, 1.0]]), "Image", frame_id="camera")
    >>> ros_value(m)["image"].tolist()
    [[0.0, 1.0]]
    """
    op = "ros_value"
    if not isinstance(message, Mapping) or not {"type", "msg"} <= set(message):
        raise ValueError("%s: a message is {'type': 'sensor_msgs/msg/Image', 'msg': {...}}" % op)
    short = str(message["type"]).split("/")[-1]
    read = {"Image": _read_image, "PointCloud2": _read_cloud, "PoseStamped": _read_pose, "JointTrajectory": _read_path}.get(short)
    if read is None:
        raise ValueError("%s: %r is not read; Image, PointCloud2, PoseStamped and JointTrajectory are" % (op, message["type"]))
    m, notes = message["msg"], []
    try:
        head = m["header"]
        out = {"frame_id": str(head["frame_id"]), "stamp_ns": _nanoseconds(op, head["stamp"], "the time")}
        out.update(read(op, m, notes))
    except (KeyError, TypeError) as exc:
        raise ValueError("%s: the message lacks a field of %s: %s %s" % (op, short, exc.__class__.__name__, exc)) from exc
    out["notes"] = notes
    return out


def _read_image(op, m, notes):
    enc, h, w, step = str(m["encoding"]), int(m["height"]), int(m["width"]), int(m["step"])
    if enc not in _ENCODINGS:
        raise ValueError("%s: the encoding %r is not read; %s are" % (op, enc, ", ".join(_ENCODINGS)))
    kind, colours, top = _ENCODINGS[enc]
    kind = np.dtype((">" if m["is_bigendian"] else "<") + kind)
    data, line = _bytes(op, m["data"]), w * colours * kind.itemsize
    if h < 1 or w < 1 or step < line or h * step > _MAX_BYTES or len(data) != h * step:
        raise ValueError("%s: %d x %d pixels of %s in lines of %d bytes do not fit %d bytes of data" % (op, h, w, enc, step, len(data)))
    a = np.frombuffer(data, np.uint8).reshape(h, step)[:, :line].copy().view(kind).reshape((h, w) if colours == 1 else (h, w, colours))
    if top is None:
        if enc == "32FC1":
            d = a.astype(np.float64)
            with np.errstate(invalid="ignore"):
                below = np.isfinite(d) & (d < 0)
            if below.any():
                notes.append("%d pixels had a depth below 0, which is no distance; they have no value now" % int(below.sum()))
            return {"depth": np.where(np.isfinite(d) & ~below, d, np.nan), "unit": "m"}
        return {"depth": np.where(a == 0, np.nan, a / 1000.0), "unit": "m"}
    from bridge_picture import picture_from
    a = a.astype(kind.newbyteorder("="))
    if colours == 4 and (a[..., 3] != 255).any():
        notes.append("%d pixels are transparent, which was left out" % int((a[..., 3] != 255).sum()))
    return {"image": picture_from(a, colors={"m": "gray"}.get(enc[0], enc.rstrip("0123456789")), top=top, alpha="drop")}


def _value_names(counts):
    """``{field: names of its values}`` for the fields with several values: ``name_0``, ``name_1``, ... with more ``_`` when another field is called so.

    It depends on the names and counts alone. The order in the message and the places in the point may change from one driver to the next, and a name must
    not mean another field then."""
    taken, out = {n for n, c in counts.items() if c == 1}, {}
    for name in sorted(n for n, c in counts.items() if c > 1):
        join = "_"
        while not taken.isdisjoint("%s%s%d" % (name, join, i) for i in range(counts[name])):
            join += "_"
        out[name] = ["%s%s%d" % (name, join, i) for i in range(counts[name])]
        taken.update(out[name])
    return out


def _read_cloud(op, m, notes):
    from cloudio import cloud_make
    h, w, step, row = (int(m[k]) for k in ("height", "width", "point_step", "row_step"))
    data = _bytes(op, m["data"])
    if min(h, w) < 0 or step < 1 or row < w * step or h * row > _MAX_BYTES or len(data) != h * row:
        raise ValueError("%s: %d x %d points of %d bytes do not fit %d bytes of data" % (op, h, w, step, len(data)))
    raw = np.frombuffer(data, np.uint8).reshape(h, row)[:, :w * step].reshape(h * w, step)
    cols, seen = {}, set()
    called = _value_names({str(f["name"]): min(max(int(f["count"]), 1), step + 1) for f in m["fields"]})      # more than step is refused below
    for f in m["fields"]:
        name, at, code, count = str(f["name"]), int(f["offset"]), int(f["datatype"]), int(f["count"])
        if code not in _FIELDS:
            raise ValueError("%s: the field %r has the type %d, which is not read" % (op, name, code))
        kind = np.dtype((">" if m["is_bigendian"] else "<") + _FIELDS[code])
        count = max(count, 1)
        if at < 0 or count > step or at + count * kind.itemsize > step or name in seen:
            raise ValueError("%s: the field %r does not fit into a point of %d bytes, or comes twice" % (op, name, step))
        v = raw[:, at:at + count * kind.itemsize].copy().view(kind).astype(kind.newbyteorder("="))
        seen.add(name)
        if count == 1:
            cols[name] = v[:, 0]
            continue
        if called[name][0] != name + "_0":
            notes.append("the values of the field %r are called %s, ... here, as another field has the plain name" % (name, called[name][0]))
        cols.update(zip(called[name], v.T))
    if not {"x", "y", "z"} <= set(cols):
        raise ValueError("%s: the cloud has no x, y, z, only %s" % (op, ", ".join(cols) or "nothing"))
    xyz = np.column_stack([cols.pop(n) for n in "xyz"]).astype(np.float64)
    good = np.isfinite(xyz).all(1)
    if not good.all():
        notes.append("%d points without a place were left out" % int((~good).sum()))
    if h > 1:
        notes.append("the cloud was a picture of %d x %d points; the order is kept row by row" % (h, w))
    more = {}
    if {"normal_x", "normal_y", "normal_z"} <= set(cols):
        more["normals"] = np.column_stack([cols.pop("normal_" + n) for n in "xyz"]).astype(np.float64)[good]
    packed = next((n for n in ("rgb", "rgba") if n in cols and cols[n].dtype.itemsize == 4), None)
    if packed:
        v = cols.pop(packed).view(np.uint32)
        more["colors"] = np.column_stack([v >> 16 & 255, v >> 8 & 255, v & 255])[good] / 255.0
    return {"cloud": cloud_make(xyz[good], attributes={k: v[good] for k, v in cols.items()}, unit="m", **more)}


def _read_pose(op, m, notes):
    from cloudio import _quat_to_rot
    p, q = m["pose"]["position"], m["pose"]["orientation"]
    t, r = np.array([float(p[k]) for k in "xyz"]), np.array([float(q[k]) for k in "wxyz"])
    size = float(np.linalg.norm(r))
    if not np.isfinite(t).all() or not np.isfinite(size) or abs(size - 1) > 1e-3:
        raise ValueError("%s: the turn of the pose has the length %g instead of 1; 0 is a message that was not filled in" % (op, size))
    return {"pose": {"rotation": _quat_to_rot(r / size), "translation": t}, "unit": "m"}


def _read_path(op, m, notes):
    joints, points = [str(v) for v in m["joint_names"]], list(m["points"])

    def rows(key):
        got = [np.asarray(p[key], np.float64) for p in points]
        if all(len(g) == 0 for g in got) and (key != "positions" or not joints):
            return None
        if any(g.shape != (len(joints),) for g in got):
            raise ValueError("%s: %s must have %d values at every point of the path" % (op, key, len(joints)))
        return np.array(got).reshape(len(points), len(joints))
    q = rows("positions")
    path = {"joints": joints, "positions": np.zeros((len(points), len(joints))) if q is None else q,
            "times": np.array([_nanoseconds(op, p["time_from_start"], "a point of the path") / 10 ** 9 for p in points], np.float64)}
    v = rows("velocities")
    if v is not None:
        path["velocities"] = v
    for key in ("accelerations", "effort"):
        if any(len(p.get(key, ())) for p in points):
            notes.append("%s of the path were left out" % key)
    notes.append("positions are radians, metres for a sliding joint; the message does not say which joints slide")
    return {"path": path}


def ros_text(message: Any, topic: str) -> str:
    """The JSON text that publishes a message through ``rosbridge_server`` (send it over a WebSocket, usually port 9090).

    Parameters
    ----------
    message : dict
        From :func:`ros_message`.
    topic : str
        Name of the topic, such as ``"/fullseye/part_pose"``.

    Returns
    -------
    str
        ``{"op": "publish", "topic", "type", "msg"}``; binary fields in base64, as the protocol asks for.

    Examples
    --------
    >>> import numpy as np
    >>> ros_text(ros_message(np.ones((1, 1)), "Image", frame_id="camera"), "/view")[:40]
    '{"op": "publish", "topic": "/view", "typ'
    """
    op = "ros_text"
    if not isinstance(message, Mapping) or not {"type", "msg"} <= set(message):
        raise ValueError("%s: a message is what ros_message returns" % op)
    if not isinstance(topic, str) or not topic.strip("/") or any(c.isspace() for c in topic):
        raise ValueError("%s: topic must be a name such as '/fullseye/part_pose', got %r" % (op, topic))
    body = {k: base64.b64encode(v).decode("ascii") if isinstance(v, bytes) else v for k, v in message["msg"].items()}
    return json.dumps({"op": "publish", "topic": topic, "type": message["type"], "msg": body}, allow_nan=False)


def ros_from_text(text: Any, type: Optional[str] = None) -> dict:
    """A message that ``rosbridge_server`` sent, ready for :func:`ros_value`.

    Parameters
    ----------
    text : str or bytes
        One text of the WebSocket.
    type : str, optional
        Name of the message type. Needed when the text does not have it, as for the topics that you subscribed to.

    Returns
    -------
    dict
        ``type``, ``topic``, ``msg`` and ``notes``.

    Examples
    --------
    >>> import numpy as np
    >>> m = ros_message(np.ones((1, 1)), "Image", frame_id="camera")
    >>> ros_value(ros_from_text(ros_text(m, "/view")))["image"].tolist()
    [[1.0]]
    """
    op = "ros_from_text"
    d = json.loads(text)
    if not isinstance(d, dict) or d.get("op") != "publish" or not isinstance(d.get("msg"), dict):
        raise ValueError("%s: this text does not carry a message (op=%r)" % (op, d.get("op") if isinstance(d, dict) else None))
    kind = d.get("type") or type
    if not kind:
        raise ValueError("%s: the text does not say what type of message it is; give type=" % op)
    if type and d.get("type") and str(type).split("/")[-1] != str(d["type"]).split("/")[-1]:
        raise ValueError("%s: the text says it is %s, not %s" % (op, d["type"], type))
    return {"type": kind, "topic": d.get("topic"), "msg": d["msg"], "notes": []}
