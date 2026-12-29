# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""3-D content for the windows of Fullseye's viewer: point clouds, meshes, height and depth maps, volumes.

A kind of content has two halves (the interface is described where the viewer registers them, ``KINDS``):

* :func:`pack` runs where the value is -- a script, the command line, the MCP server. It looks at the value, leaves out what
  cannot be drawn, counts it, and returns an *item*: plain arrays and a small JSON part. No Qt, no window.
* :func:`pane_class` runs in the viewer process and returns the widget that shows an item.

The camera, the mouse and the keys are those of Studio's 3-D viewer (``studio._viewer3d_class`` and
``studio.viewer3d_project``), imported when the first 3-D item arrives. What is drawn is new, for three reasons. Studio draws
a mesh as dots at its corners, so a box made of 12 triangles is 20 dots. It draws a square, also in a wide window. And it does
not know which point is under the mouse. Here every frame is an *index image* -- for each pixel the number of the point or
triangle that is seen there -- and colour, light, mesh lines and the position under the mouse are all read from it. No graphics
driver is needed.

Three numbers mean the same thing everywhere (Python, command line, MCP, the line in the window):

* **z is up** unless ``up`` says otherwise, x goes to the right in the front view, nothing is mirrored;
* **yaw** 0 looks from the front, 90 from the left, 180 from the back, 270 from the right;
* **pitch** is how far the camera looks down: 0 from the side, 90 from above, -90 from below.
"""
from __future__ import annotations

from _data_kind import _kind_keywords

import math
import numbers
import os
import re
import time
from typing import NamedTuple

import numpy as np

from fullseye_view_kinds import _name_to_read
from fullseye_view_paint import _finer, _guard_paint, _middle
from mesh import STEP_FORMATS, STEP_MESH_TOLERANCE_MM

KIND = "3d"
#: words for ``show(x, kind=...)`` -> what the value is ("" = find out from its shape)
WORDS = {"3d": "", "points": "points", "point cloud": "points", "pointcloud": "points", "cloud": "points", "mesh": "mesh",
         "height": "height", "height map": "height", "heightmap": "height", "surface": "height", "depth": "depth",
         "depth map": "depth", "volume": "volume", "voxel": "volume", "voxels": "volume"}
#: types of Fullseye's operations whose results are 3-D without a word. ``depth`` is missing on purpose: a depth or height map
#: is also a picture and is shown as one until somebody asks for 3-D.
SORTS = {"points": "points", "pointmap": "points", "gaussians": "points", "mesh": "mesh", "volume": "volume",
         "voxel": "volume", "sdf": "volume"}
#: files that hold 3-D data and nothing else: shown in 3-D without a word
FILES = (".ply", ".obj", ".stl", ".off", ".xyz", ".pcd", ".pts", ".asc", ".glb", ".gltf", ".las", ".laz", ".splat",
         ".nii", ".nii.gz", ".nrrd", ".nhdr", ".mha", ".mhd") + STEP_FORMATS
#: files that may hold 3-D data among other things: only when it is said
FILES_ASKED = (".npy", ".npz", ".txt", ".csv", ".png", ".tif", ".tiff", ".pfm", ".pgm", ".bmp", ".jpg", ".jpeg")

#: what :func:`pack` takes beside the value (name -> one line for the help of the three doors)
OPTIONS = {
    "view": "where to look from: oblique, front, back, left, right, top, bottom, or yaw and pitch in degrees such as 30,20",
    "yaw": "turn of the camera in degrees: 0 front, 90 left, 180 back, 270 right",
    "pitch": "how far the camera looks down in degrees: 0 from the side, 90 from above, -90 from below",
    "unit": "unit of the coordinates, for example mm",
    "spacing": "distance between neighbouring samples of a height map or a volume: one number, (x, y) or (x, y, z); "
               "z is what one step of the value means",
    "exaggerate": "how many times heights are stretched; 1 = true proportions",
    "origin": "where the first row of a height map lies: upper = at the back, as in a picture; lower = in front, for grids whose rows "
              "go up with y, such as those of fullseye.elevation_map",
    "up": "axis of the data that points up: z (as it is), y, x, -z, -y, -x; camera is the same as -y, as depth cameras give points",
    "colors": "a colour for every point, corner or triangle (N x 3), one colour (#ff8800), or for a height map a picture of the same size",
    "values": "a number for every point, corner or triangle, shown as a colour with a scale; whole numbers are groups",
    "labels": "true: the values are the numbers of groups, each gets its own colour",
    "limits": "(low, high): the values at the two ends of the colour scale",
    "cmap": "name of the colour scale: viridis, turbo, gray, ...",
    "lut": "the same as cmap, as for pictures",
    "range": "the same as limits, as for pictures: 0,2.5",
    "dot": "size of a point in pixels",
    "level": "value at which the surface of a volume lies",
}

MAX_POINTS = 5_000_000          #: more points are thinned evenly, and the answer says so
MAX_FACES = 3_000_000           #: of a mesh with more triangles the corners are shown as points, and the answer says so
MAX_SAMPLES = 1_100_000         #: a larger height map shows every 2nd, 3rd ... sample, and the answer says so
MAX_CUBES = 17_000_000          #: of a volume larger than 256 x 256 x 256 every 2nd, 3rd ... sample is used, and the answer says so

#: word -> (yaw, pitch). The order is the order of the buttons.
VIEWS = {"oblique": (35.0, 30.0), "front": (0.0, 0.0), "back": (180.0, 0.0), "left": (90.0, 0.0), "right": (270.0, 0.0),
         "top": (0.0, 90.0), "bottom": (0.0, -90.0)}
_VIEW_WORDS = {"iso": "oblique", "isometric": "oblique", "home": "oblique", "default": "oblique", "斜め": "oblique",
               "正面": "front", "前": "front", "rear": "back", "behind": "back", "背面": "back", "後ろ": "back",
               "左": "left", "side": "right", "右": "right", "above": "top", "plan": "top", "上": "top", "真上": "top",
               "below": "bottom", "under": "bottom", "下": "bottom", "真下": "bottom"}

_COLOURS = {"red": (228, 60, 60), "green": (60, 180, 90), "blue": (70, 130, 230), "yellow": (240, 210, 70),
            "orange": (245, 150, 50), "cyan": (60, 200, 215), "magenta": (215, 80, 200), "white": (255, 255, 255),
            "gray": (160, 160, 160), "grey": (160, 160, 160), "black": (0, 0, 0)}
#: colours of groups (cluster numbers, inside / outside); -1 is "belongs to none"
_GROUPS = np.array([(38, 184, 166), (245, 165, 36), (97, 140, 232), (230, 98, 98), (156, 112, 219), (120, 200, 90),
                    (217, 107, 170), (204, 184, 89), (90, 190, 235), (190, 130, 90)], np.uint8)
_NONE = (110, 114, 122)


# --------------------------------------------------------------------------- #
# where the value is: value -> item                                           #
# --------------------------------------------------------------------------- #
def _count(n):
    return f"{int(n):,}"


def _number(v, digits=4):
    """A number as a person writes it: 12.35, 0.0071, 35,947."""
    v = float(v)
    if v == 0:
        return "0"
    if abs(v) >= 10 ** digits:
        return f"{v:,.0f}"
    return f"{v:.{digits}g}" if abs(v) >= 1e-4 else f"{v:.{digits - 2}e}"


def _digits(values, least, parts=1000):
    """So many digits tell *parts* steps between the smallest and the largest of *values*: 100000001 of 100000000 to 100000002 is not 1e+08."""
    low, high = min(map(float, values)), max(map(float, values))
    top, span = max(abs(low), abs(high)), high - low
    if not (math.isfinite(top) and span > 0):
        return least
    return min(max(least, math.ceil(math.log10(top / span) + math.log10(parts))), 17)


def _shortest(value, storage):
    """The number with the fewest decimals that cannot be told from *value*, which is known to within *storage*: 12.3 and not
    12.300000190734863, but all digits of 1000000.375."""
    value = float(value)
    for n in range(0, 16):
        if abs(round(value, n) - value) <= 0.5 * storage:
            return round(value, n) + 0.0
    return value


def _numeric(a, name):
    """*a* as an array of real numbers; ValueError for text, objects and complex numbers."""
    try:
        a = np.asarray(a)
    except ValueError:                                   # rows of different length
        raise ValueError("%s: the rows do not have the same length" % name) from None
    if a.dtype.kind not in "biuf":
        raise ValueError("%s: numbers are needed, this is %s" % (name, a.dtype))
    return a


def direction(view=None, yaw=None, pitch=None):
    """``(yaw, pitch)`` in degrees for a word, for two angles in one ("30,20") or for angles; None where nothing was said."""
    y = p = None
    if view is not None:
        word = str(view).strip().lower()
        word = _VIEW_WORDS.get(word, word)
        if word in VIEWS:
            y, p = VIEWS[word]
        else:
            try:
                y, p = (float(v) for v in word.strip("()[]").replace(",", " ").split())
            except ValueError:
                raise ValueError("view %r is not known; use one of: %s, or yaw and pitch in degrees such as 30,20" % (
                    view, ", ".join(VIEWS))) from None
            yaw, pitch = y if yaw is None else yaw, p if pitch is None else pitch
    for name, v in (("yaw", yaw), ("pitch", pitch)):
        if v is None:
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = math.nan
        if not math.isfinite(v):
            raise ValueError("%s is an angle in degrees, one number%s" % (
                name, "; the distance between samples is called spacing" if name == "pitch" else ""))
        if name == "yaw":
            y = v % 360.0
        elif not -90.0 <= v <= 90.0:
            raise ValueError("pitch goes from -90 (from below) over 0 (from the side) to 90 (from above)")
        else:
            p = v
    return y, p


def upright(view):
    """``(view, roll)``: a third angle turns the picture clockwise in its own plane ("30,20,45"); roll is None when it was not said."""
    parts = str(view).strip().strip("()[]").replace(",", " ").split() if view is not None else ()
    if len(parts) != 3:
        return view, None
    try:
        roll = float(parts[2])
    except ValueError:
        return view, None                                        # :func:`direction` says what is possible
    if not math.isfinite(roll):
        raise ValueError("the third number of view turns the picture in its own plane, in degrees")
    return ",".join(parts[:2]), roll % 360.0


def view_word(yaw, pitch):
    """The word for a direction, or both angles ("41.5,22"); :func:`direction` reads either."""
    for word, (y, p) in VIEWS.items():
        if abs(pitch - p) < 0.05 and abs((yaw - y + 180.0) % 360.0 - 180.0) < 0.05:
            return word
    return "%g,%g" % (round(yaw, 1) % 360.0, round(pitch, 1) + 0.0)


#: part -> names it has in dicts and in objects of other libraries (open3d, trimesh)
_NAMES = {"xyz": ("xyz", "points", "vertices", "positions"), "faces": ("faces", "triangles"),
          "colors": ("rgb", "colors", "vertex_colors"), "values": ("values", "intensity", "labels")}
_SHORT = {"xyz": ("P", "V"), "faces": ("F",), "colors": ("C",), "values": ()}


def _named(value):
    """The named parts of a dict or of an object that has them; {} for arrays, lists, text and numbers."""
    if isinstance(value, dict):
        get, names = value.get, {k: _NAMES[k] + _SHORT[k] for k in _NAMES}
    elif value is None or isinstance(value, (np.ndarray, np.generic, list, tuple, str, bytes, int, float)):
        return {}
    else:
        get, names = (lambda n: getattr(value, n, None)), _NAMES
    out = {}
    for part, candidates in names.items():
        for name in candidates:
            got = get(name)
            if got is None or callable(got):
                continue
            got = np.asarray(got)
            if got.dtype.kind in "biuf" and got.ndim and got.size:
                out[part] = got
                break
    if out.get("xyz") is not None and not (out["xyz"].ndim == 2 and out["xyz"].shape[1] == 3):
        return {}
    return out


def _is_faces(a, n):
    """Is *a* a list of triangles or quads into *n* corners (and not their colours)?

    Colours are whole numbers too, one row for each corner. The triangles of a mesh name its last corner; colours do that only by
    chance, and nothing above 255 (or 65535 with 16 bits)."""
    if a.ndim != 2 or a.shape[1] not in (3, 4) or a.dtype.kind not in "iu":
        return False
    if len(a) != n or not n:
        return True
    top = int(a.max())
    return not (a.dtype == np.uint8 or int(a.min()) >= 0 and top != n - 1 and top <= (65535 if a.dtype == np.uint16 else 255))


def _is_colours(a):
    """Rows of red, green, blue and not normals, which point in all directions: a hair below 0 is only rounding."""
    low = np.nanmin(a, initial=0)
    return low >= 0 or low >= -0.02 and not np.allclose(np.linalg.norm(a[:, :3], axis=1), 1.0, atol=1e-3)


def _together(value, what=""):
    """Parts of ``(points, second, ...)`` as Fullseye's operations return it: (V, F), (P, colours), (P, values), (P, mask).
    When it is said to be a mesh, the first list of whole numbers holds its triangles, whatever they look like."""
    first = _numeric(value[0], "points")
    if first.ndim != 2 or first.shape[1] != 3:
        return {}
    parts, n = {"xyz": first}, len(first)
    for other in value[1:]:
        if isinstance(other, (dict, str)) or np.ndim(other) not in (1, 2):
            continue
        a = np.asarray(other)
        if a.dtype.kind not in "biuf":
            continue
        rows = (n, len(parts["faces"])) if "faces" in parts else (n,)
        if "faces" not in parts and _is_faces(a, -1 if what == "mesh" else n):
            parts["faces"] = a
        elif a.ndim == 2 and a.shape[1] in (3, 4) and len(a) in rows and _is_colours(a):
            parts.setdefault("colors", a)
        elif a.ndim == 1 and len(a) in rows:
            parts.setdefault("values", a)                # a mask of another length belongs to the input of the operation
    return parts


def _parts(value, what):
    """``(what, parts)`` of a value: what = points, mesh, height, depth or volume."""
    if isinstance(value, np.ndarray) and value.dtype.names and {"x", "y", "z"} <= set(value.dtype.names):
        value = np.stack([value[k].ravel() for k in "xyz"], axis=1)
    parts = _named(value)
    if not parts and isinstance(value, (tuple, list)) and len(value) > 1 and np.ndim(value[0]) == 2:
        parts = _together(value, what)
    if parts.get("xyz") is not None:
        got = "mesh" if "faces" in parts and what != "points" else "points"
        if what in ("mesh",) and got != "mesh":
            raise ValueError("a mesh needs its triangles too: show((vertices, faces))")
        if what in ("height", "depth", "volume"):
            raise ValueError("these are points or a mesh, not a %s; leave the word out or use kind=\"3d\"" % what)
        return got, parts
    a = _numeric(value, "3-D data")
    if a.ndim == 3 and a.shape[2] == 1:
        a = a[..., 0]
    if what == "mesh" and a.ndim == 3 and a.shape[1:] == (3, 3):          # triangles written out one by one
        return "mesh", {"xyz": a.reshape(-1, 3), "faces": np.arange(3 * len(a)).reshape(-1, 3)}
    if what == "mesh":
        raise ValueError("a mesh is given as (vertices, faces)")
    if what == "volume":
        if a.ndim != 3:
            raise ValueError("a volume has three axes (slices, rows, columns); this has %d" % a.ndim)
        return "volume", {"volume": a}
    if what in ("height", "depth"):
        if a.ndim != 2:
            raise ValueError("a %s map has two axes (rows, columns); this has the shape %s" % (what, "x".join(map(str, a.shape))))
        return what, {"z": a}
    if a.ndim == 3 and a.shape[2] == 3:                                    # x, y, z for every pixel
        if a.dtype.kind != "f":
            raise ValueError("this is a colour picture; it has no third dimension")
        return "points", {"xyz": a.reshape(-1, 3)}
    if a.ndim == 3 and what == "":
        return "volume", {"volume": a}
    if a.ndim == 2 and a.shape[1] in (3, 4, 6):
        parts = {"xyz": a[:, :3]}
        if a.shape[1] == 4 and not (a[:, 3] == 1).all():                   # x, y, z, 1 is only another way to write x, y, z
            parts["values"] = a[:, 3].astype(np.float64)
        elif a.shape[1] == 6 and _is_colours(a[:, 3:]):
            parts["colors"] = a[:, 3:]
        return "points", parts
    if what == "" and a.ndim == 2 and min(a.shape) >= 2:
        return "height", {"z": a}
    raise ValueError("points are rows of x, y, z (N x 3, with a value N x 4, with a colour N x 6); this has the shape %s%s" % (
        "x".join(map(str, a.shape)), ": turn it with .T" if a.ndim == 2 and a.shape[0] == 3 else ""))


def _read_cloud(path, ext):
    """Points and colours of a file. A depth camera writes nan where it has measured nothing; ``mesh.read_points`` refuses the whole
    file for one of them, here such rows stay in and are counted later."""
    import mesh
    try:
        P, C = mesh.read_points(path, with_colors=True)
    except ValueError as exc:
        if "non-finite" not in str(exc) or ext in (".stl", ".off"):
            raise
        parse = {".ply": mesh._read_ply_points, ".pcd": mesh._read_pcd, ".obj": mesh._read_obj_vertices}.get(ext, mesh._read_xyz)
        P, C = parse(mesh._read_bytes(path), path)
    if not len(P):
        raise ValueError("there are no points in %s" % path)
    return {"xyz": P, "rgb": C}


def _read_file(path, what, options):
    """:func:`_read`, and every failure of a reader as a ValueError with one sentence."""
    path = _name_to_read(path)
    if not os.path.isfile(path):
        raise ValueError("there is no file %s" % path)
    try:
        return _read(path, what, options)
    except (ValueError, OSError, MemoryError):
        raise
    except Exception as exc:                                               # noqa: BLE001 - a broken file: KeyError, BadZipFile, EOFError ...
        raise ValueError("%s cannot be read (%s: %s)" % (path, type(exc).__name__, " ".join(str(exc).split()))) from exc


def _read(path, what, options):
    """Read a file with Fullseye's own readers -> ``(what, value)``; may add to *options* what the file says."""
    low = path.lower()
    ext = ".nii.gz" if low.endswith(".nii.gz") else os.path.splitext(low)[1]
    if ext in STEP_FORMATS:
        from cadstress import cad_read_step

        part = cad_read_step(path, tolerance_mm=STEP_MESH_TOLERANCE_MM)
        options.setdefault("unit", "mm")
        options["step_note"] = " ".join([f"STEP read by {part['backend']}.", *part["warnings"]])
        return "mesh", (part["vertices_mm"], part["faces"])
    if ext in (".glb", ".gltf"):
        import meshio_opt
        options.setdefault("up", "y")                                      # the format says so
        return "mesh", meshio_opt.read_gltf_merged(path)
    if ext in (".las", ".laz"):
        import meshio_opt
        with open(path, "rb") as f:
            head = f.read(104)
        if head[:4] == b"LASF" and 54 * int.from_bytes(head[100:104], "little") > os.path.getsize(path):
            raise ValueError("%s is damaged: its header names more records than the file can hold" % path)      # laspy counts to 4 billion
        P, more = meshio_opt.read_las(path)
        return "points", {"xyz": P, "rgb": more.get("rgb")}
    if ext in (".ply", ".splat"):
        import gsplatnp
        if ext == ".splat" or gsplatnp._gs_is_splat_ply(path):
            return "points", gsplatnp.gs_read_file(path, min_opacity=0.05)
    if ext in (".nii", ".nii.gz", ".nrrd", ".nhdr", ".mha", ".mhd"):
        import volio
        vol, meta = volio.read_volume(path)
        options.setdefault("spacing", tuple(meta.spacing_mm)[::-1])
        options.setdefault("unit", "mm")
        options["direction"] = meta.direction
        return "volume", vol
    if ext in (".npy", ".npz"):
        a = np.load(path, allow_pickle=False)
        if isinstance(a, np.ndarray):
            return what, a
        with a:
            return what, (a[a.files[0]] if len(a.files) == 1 else {k: a[k] for k in a.files})
    if ext in FILES_ASKED and ext not in (".txt", ".csv"):
        import raster
        z = np.asarray(raster.read_raster(path, keep_dtype=True)[0])        # the counts of the file, not 0..1
        if z.ndim == 3:
            z = z[..., 0] if z.shape[2] < 3 or (z[..., 0] == z[..., 1]).all() else z[..., :3].mean(axis=2)
        return what or "height", z
    if ext == ".csv" or (ext == ".txt" and what in ("height", "depth")):
        return what, np.genfromtxt(path, delimiter="," if ext == ".csv" else None)
    import mesh
    if ext in (".obj", ".stl", ".ply", ".off") and what != "points":
        try:
            V, F = mesh.read_mesh(path)
        except ValueError as exc:
            cloud = _read_cloud(path, ext)                                 # its points can still be seen, but nobody must take that for all
            with open(path, "rb") as f:
                text = f.read() if ext == ".obj" else f.read(65536)
            faces = {".ply": rb"element\s+face\s+0*[1-9]", ".obj": rb"(?m)^\s*f\s"}.get(ext)
            if faces is None or re.search(faces, text):
                options["broken"] = str(exc).replace("%s: " % path, "")
            return "points", cloud
        if len(F):
            if ext in (".ply", ".obj"):
                P, C = mesh.read_points(path, with_colors=True)
                if C is not None and len(P) == len(V):
                    return "mesh", (V, F, C)
            return "mesh", (V, F)
    return "points", _read_cloud(path, ext)


def _rgb(c, rows, what, at=None):
    """Colours as whole numbers 0..255: ``("one", (3,))`` or ``("each", (n, 3))``. *rows*: {possible length: of what}; *at*: the
    rows that are shown."""
    if isinstance(c, str):
        word = c.strip().lower()
        if word in _COLOURS:
            return "one", np.array(_COLOURS[word], np.uint8)
        try:
            return "one", np.frombuffer(bytes.fromhex(word.lstrip("#")), np.uint8)[:3].reshape(3)
        except ValueError:
            raise ValueError("colour %r is not known; write #rrggbb or one of: %s" % (c, ", ".join(_COLOURS))) from None
    a = _numeric(c, "colors")
    if a.ndim == 1 and a.shape[0] in (3, 4):
        kind, a = "one", a[None, :3]
    elif a.ndim == 2 and a.shape[1] in (3, 4) and len(a) in rows:
        kind, a = "each", a[:, :3] if at is None else a[at, :3]
    else:
        raise ValueError("colors: %s needs one row of red, green, blue for each of its %s; this has the shape %s" % (
            what, " or ".join("%s %s" % (_count(n), name) for n, name in rows.items()), "x".join(map(str, a.shape))))
    if a.dtype != np.uint8:
        whole = a.dtype.kind in "biu"
        a = np.nan_to_num(a.astype(np.float64), posinf=0.0, neginf=0.0)
        top = float(a.max()) if a.size else 1.0            # 1.0000002 or 1.02 after a calculation is still "0 to 1", not "0 to 255"
        a = np.clip(np.rint(a * (255.0 if top <= 1.0 or top < 2.0 and not whole else 1.0 if top <= 255.0 else 255.0 / 65535.0)), 0, 255)
        a = a.astype(np.uint8)
    return kind, a if kind == "each" else a[0]


def _span(v, limits=None):
    """The two ends of a colour scale. A few far-off values do not squeeze all the others into one colour."""
    if limits is not None:
        lo, hi = (float(x) for x in limits)
        if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
            raise ValueError("limits are two numbers, the lower one first")
        return [lo, hi]
    v = v[np.isfinite(v)]
    if not v.size:
        return [0.0, 1.0]
    lo, hi = float(v.min()), float(v.max())
    if v.size > 200:
        a, b = np.percentile(v if v.size <= 400_000 else v[:: v.size // 200_000], (0.5, 99.5))
        if b > a and hi - lo > 1.5 * (b - a):
            lo, hi = float(a), float(b)
    return [lo, hi]


def _evenly(n, m):
    """*m* different rows out of *n*, spread evenly but not on a grid (a grid makes stripes)."""
    step = n / m
    at = (np.arange(m) * step + np.random.default_rng(0).random(m) * step).astype(np.int64)
    return np.minimum(at, n - 1)


def _from_text(v):
    """``"0.5,0.5,0.1"`` from the command line or an agent as numbers; everything else as it is."""
    try:
        return [float(p) for p in v.replace(",", " ").split()] if isinstance(v, str) else v
    except ValueError:
        return v


def _spacing(options, default_z=1.0):
    s = options.get("spacing")
    if s is None:
        return None
    a = np.atleast_1d(_numeric(s, "spacing")).astype(np.float64)
    if a.ndim != 1 or a.size not in (1, 2, 3) or not np.isfinite(a).all() or (a <= 0).any():
        raise ValueError("spacing is one number, (x, y) or (x, y, z), all larger than 0")
    return [float(a[0]), float(a[0] if a.size == 1 else a[1]), float(a[2]) if a.size == 3 else float(default_z)]


@_kind_keywords(sort="data_kind")
def wanted(value, kind=None, data_kind=None):
    """What *value* is for this window: "points", "mesh", "height", "depth", "volume", or "" when its shape says it; None when it
    is not 3-D content. Quick: it looks at types and shapes and reads no file.

    An (N, 3) array is also a small grey picture. So arrays are 3-D only when it is said: *kind* (one of :data:`WORDS`) or
    *data_kind*, the type that Fullseye gave the value. Files that hold only 3-D data, a mesh
    ``(vertices, faces)``, a dict or an object with ``points`` or ``vertices`` and ``faces`` need no word."""
    is_file = isinstance(value, (str, os.PathLike))
    if kind is not None:
        return WORDS.get(str(kind).strip().lower())
    if data_kind in SORTS:
        in_a_plane = SORTS[data_kind] == "points" and not is_file and np.ndim(value) == 2 and np.shape(value)[1] < 3
        return None if in_a_plane or value is None else SORTS[data_kind]
    if is_file:
        return "" if os.fspath(value).lower().endswith(FILES) else None
    if isinstance(value, (tuple, list)):
        mesh = (len(value) > 1 and all(isinstance(v, np.ndarray) and v.ndim == 2 for v in value[:2]) and value[0].shape[1] == 3
                and _is_faces(value[1], len(value[0])))
        return "mesh" if mesh else None
    return None if _named(value).get("xyz") is None else ""


@_kind_keywords(sort="data_kind")
def pack(value, *, kind=None, data_kind=None, append=False, title="", **options):
    """The value as an item for the viewer, or None when it is not 3-D content (see :func:`wanted`).

    *options* are those of :data:`OPTIONS`. ValueError with one plain sentence when the value cannot be shown."""
    said, is_file = wanted(value, kind, data_kind), isinstance(value, (str, os.PathLike))
    if said is None:
        return None
    options = {k: v for k, v in options.items() if v is not None and not (k == "labels" and v is False)}
    wrong = sorted(set(options) - set(OPTIONS))
    if wrong:
        raise ValueError("%s is not known for 3-D; possible are: %s" % (", ".join(wrong), ", ".join(OPTIONS)))
    for name, same in (("lut", "cmap"), ("range", "limits")):    # the words of the picture window mean the same here
        if name in options:
            options[same] = options.pop(name)
    if options.get("cmap") == "auto":
        del options["cmap"]
    if isinstance(value, dict) and {"uv", "faces", "vertices", "area_ratio"} <= value.keys():
        # Show the unfolded plane and keep the source in the result / 結果に元形状を残したまま展開面を表示する。
        uv = np.asarray(value["uv"])
        if uv.ndim != 2 or uv.shape[1] != 2:
            raise ValueError("An unfolded mesh needs (N, 2) flat coordinates.")
        value = {"vertices": np.column_stack((uv, np.zeros(len(uv)))), "faces": value["faces"]}
        options.setdefault("view", "top")
    options["view"], roll = upright(options.get("view"))
    y, p = direction(options["view"], options.get("yaw"), options.get("pitch"))
    options.update({k: _from_text(options[k]) for k in ("spacing", "limits") if k in options})
    path = os.path.abspath(value) if is_file else ""
    if is_file:
        said, value = _read_file(os.fspath(value), said, options)
    what, parts = _parts(value, said)
    if "colors" in options:
        parts["colors"] = options["colors"]
        parts.pop("values", None)
    if "values" in options:
        parts["values"] = options["values"]
        parts.pop("colors", None)
    meta = {"unit": str(options.get("unit", ""))[:12], "up": str(options.get("up", "z")).strip().lower().lstrip("+")}
    meta["up"] = "-y" if meta["up"] == "camera" else meta["up"]
    if meta["up"] not in _UP:
        raise ValueError("up is one of: %s, camera (the same as -y)" % ", ".join(_UP))
    if "dot" in options:
        meta["dot"] = min(max(float(options["dot"]), 1.0), 24.0)
    if what == "volume":
        what, parts = _from_volume(parts["volume"], options, "sdf" if data_kind == "sdf" else "", meta)
    make = {"points": _pack_points, "mesh": _pack_mesh, "height": _pack_height, "depth": _pack_height}[what]
    arrays = make(what, parts, options, meta)
    if options.get("broken"):
        meta["broken"] = options["broken"][:200]
    if options.get("step_note"):
        meta["step_note"] = options["step_note"][:200]
    if y is not None or p is not None:
        meta["view"] = {k: v for k, v in (("yaw", y), ("pitch", p), ("roll", roll)) if v is not None}
    meta["data"], meta["note"] = _told(meta)
    if path:
        meta["path"] = path
    meta["arrays"] = list(arrays)
    return {"kind": KIND, "label": "", "meta": meta, "arrays": [np.ascontiguousarray(a) for a in arrays.values()]}


def _told(m):
    """What an item holds in one line, and what was left out or thinned (the agent passes this on to the person)."""
    unit, note = " " + m["unit"] if m["unit"] else "", []
    if m["what"] == "height":
        n = _digits(m["heights"], 5)
        text = "%s %d x %d, %.*g to %.*g%s" % ("depth map" if m.get("down") else "height map", m["shape"][1], m["shape"][0],
                                               n, m["heights"][0], n, m["heights"][1], unit)
        if m["every"] > 1:
            note.append("1 of %d rows and columns is drawn" % m["every"])
    else:
        many = "%s triangles" % _count(m["triangles"]) if m["what"] == "mesh" else "%s points" % _count(m["points"])
        text = "%s, %s%s" % (many, " x ".join(map(_number, m["size"])), unit)
    if m.get("of"):
        note.append("%s of %s points are shown, evenly chosen" % (_count(m["points"]), _count(m["of"])))
    if m.get("too_many"):
        note.append("the corners of the mesh are shown as points, %s triangles are too many to draw (at most %s); a smaller mesh, which "
                    "takes minutes: fullseye.decimate_qem(vertices, faces, 200000)" % (_count(m["too_many"]), _count(MAX_FACES)))
    if m.get("step"):
        note.append("made of 1 of %d x %d x %d samples of the volume" % tuple(m["step"]))
    if m.get("left_out"):
        note.append("%s without a number are left out" % _count(m["left_out"]))
    if m.get("broken"):
        note.append("only the points are shown, the triangles in the file cannot be read: %s" % m["broken"])
    if m.get("step_note"):
        note.append(m["step_note"])
    return text, "; ".join(note)


def _colour_arrays(parts, options, meta, rows, what, at=None):
    """Colour part of an item: ``{"rgb": (n, 3)}``, ``{"values": (n,)}`` or nothing (then *meta* says how it is coloured).
    *rows* and *at* as for :func:`_rgb`."""
    if "cmap" in options:
        import imgio
        if options["cmap"] not in imgio.COLORMAPS:
            raise ValueError("cmap is one of: %s" % ", ".join(imgio.COLORMAPS))
        meta["cmap"] = options["cmap"]
    if parts.get("colors") is not None:
        kind, c = _rgb(parts["colors"], rows, what, at)
        if kind == "one":
            meta.update(colour="one", color=[int(v) for v in c])
            return {}
        meta["colour"] = "given"
        return {"rgb": c}
    if parts.get("values") is not None:
        v = _numeric(parts["values"], "values").ravel()
        if len(v) not in rows:
            raise ValueError("values: %s needs one number for each of its %s; these are %s" % (
                what, " or ".join("%s %s" % (_count(n), name) for n, name in rows.items()), _count(len(v))))
        v = v if at is None else v[at]
        if options.get("labels") and not (np.isfinite(v).all() and (v == np.rint(v)).all()):
            raise ValueError("labels: the values are not whole numbers, so they cannot be the numbers of groups")
        if v.dtype.kind in "biu" or options.get("labels"):
            v = _whole(v)
            names = np.unique(v)
            if options.get("labels") or len(names) <= 256 and "limits" not in options and "cmap" not in options:
                meta.update(colour="groups", groups=int((names >= 0).sum()))
                small = not len(names) or -2 ** 31 <= int(names[0]) and int(names[-1]) < 2 ** 31
                return {"values": v.astype(np.int32) if small else v}
        numbers = v.astype(np.float64)
        meta.update(colour="values", limits=_span(numbers, options.get("limits")))
        if v.dtype.kind in "iu" and len(v) and max(abs(int(v.min())), abs(int(v.max()))) > 2 ** 53:
            return {"values": v}                                           # float64 cannot hold these numbers
        return {"values": v.astype(np.float32) if v.dtype.kind == "f" and v.dtype.itemsize <= 4 else numbers}
    meta["colour"] = "plain" if what == "a mesh" else "height"
    if "limits" in options:
        meta["limits"] = _span(np.zeros(0), options["limits"])
    return {}


def _whole(v):
    """Numbers of groups as whole numbers of 64 bits, none of them changed."""
    if v.dtype.kind == "f" and v.size:
        if float(v.min()) < -2.0 ** 63 or float(v.max()) >= 2.0 ** 64 or float(v.min()) < 0 and float(v.max()) >= 2.0 ** 63:
            raise ValueError("labels: the numbers of groups must fit into 64 bits; these go from %g to %g" % (v.min(), v.max()))
        return v.astype(np.uint64 if float(v.max()) >= 2.0 ** 63 else np.int64)
    if v.dtype.kind == "u" and v.size and int(v.max()) >= 2 ** 63:
        return v.astype(np.uint64)
    return v.astype(np.int64)


def _bounds(P, meta):
    """Write the size of the data into *meta* and return the points around their middle as 32-bit numbers.

    32 bits hold 7 digits: map or earth coordinates in metres would lose the millimetres without this."""
    lo, hi = P.min(axis=0).astype(np.float64), P.max(axis=0).astype(np.float64)
    middle = 0.5 * (lo + hi)
    meta.update(origin=[float(v) for v in middle], size=[float(v) for v in hi - lo])
    return (P - middle).astype(np.float32)


def _pack_points(what, parts, options, meta):
    P = np.asarray(parts["xyz"])
    given, step = len(P), 1_000_000                                        # a scan of a town has 100 million points: no copy of all
    if not given:
        raise ValueError("there are no points")
    at = np.flatnonzero(np.concatenate([np.isfinite(P[s:s + step]).all(axis=1) for s in range(0, given, step)]))
    if not len(at):
        raise ValueError("there is no point with three numbers in it")
    if len(at) < given:
        meta["left_out"] = given - len(at)
    if len(at) > MAX_POINTS:
        meta["of"] = len(at)
        at = at[_evenly(len(at), MAX_POINTS)]
    colour = _colour_arrays(parts, options, meta, {given: "points"}, "a point cloud", at)
    meta.update(what="points", points=len(at))
    return {"xyz": _bounds(P[at].astype(np.float64), meta), **colour}


def _pack_mesh(what, parts, options, meta):
    V, F = np.asarray(parts["xyz"]).astype(np.float64), np.asarray(parts["faces"])
    if F.dtype.kind not in "iu":
        raise ValueError("the triangles of a mesh are whole numbers: which corners belong together")
    if len(F) and (F.min() < 0 or F.max() >= len(V)):
        raise ValueError("a triangle names corner %d, but the mesh has the corners 0 to %d" % (
            F.min() if F.min() < 0 else F.max(), len(V) - 1))
    given = len(F)
    if len(F) and F.shape[1] == 4:
        F = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]])
    colour = _colour_arrays(parts, options, meta, {given: "triangles" if F.shape[1] == 3 else "faces", len(V): "corners"}, "a mesh")
    rows = next((len(v) for v in colour.values()), len(V))
    by_face = bool(colour) and rows == given and rows != len(V)
    if by_face and len(F) != given:
        colour = {k: np.concatenate([v, v]) for k, v in colour.items()}
    good = np.isfinite(V).all(axis=1)
    if not good.all():
        keep = good[F].all(axis=1)
        meta["left_out"] = int((~good).sum())
        F = F[keep]
        colour = {k: v[keep] if by_face else v for k, v in colour.items()}
        V = np.where(good[:, None], V, V[good].mean(axis=0) if good.any() else 0.0)
    if not len(F):
        raise ValueError("the mesh has no triangle that can be drawn")
    used = np.zeros(len(V), bool)
    used[F.ravel()] = True
    if not used.all():                                                     # corners without a triangle do not count for the size
        number = np.cumsum(used) - 1
        F, V = number[F], V[used]
        colour = {k: v if by_face else v[used] for k, v in colour.items()}
    if len(F) > MAX_FACES:                                                 # so many corners lie close enough to look like the surface
        meta["too_many"] = len(F)
        if by_face:
            for k, v in colour.items():
                colour[k] = np.zeros((len(V),) + v.shape[1:], v.dtype)
                for i in range(3):
                    colour[k][F[:, i]] = v
        return _pack_points(what, {"xyz": V, "colors": meta.get("color", colour.get("rgb")), "values": colour.get("values")}, options, meta)
    meta.update(what="mesh", triangles=len(F), points=len(V), by_face=by_face)
    return {"xyz": _bounds(V, meta), "faces": F.astype(np.int32), **colour}


def _pack_height(what, parts, options, meta):
    z = np.asarray(parts["z"])
    k, lo, hi, bad = max(1, math.ceil(math.sqrt(z.size / MAX_SAMPLES))), math.inf, -math.inf, 0
    for s in range(0, len(z), 256):                                        # row by row: no second copy of a very large map
        v = z[s:s + 256].astype(np.float64)
        v = v[np.isfinite(v) & (v > 0)] if what == "depth" else v[np.isfinite(v)]      # 0: a depth camera has measured nothing
        bad += z[s:s + 256].size - v.size
        lo, hi = (min(lo, float(v.min())), max(hi, float(v.max()))) if v.size else (lo, hi)
    thin = z[::k, ::k].astype(np.float64)
    if what == "depth":
        thin = np.where(thin > 0, thin, np.nan)
    good = thin[np.isfinite(thin)]
    if good.size < 4 or min(thin.shape) < 2:
        raise ValueError("a height map needs at least 2 x 2 samples with a number in it")
    colour = {}
    if parts.get("colors") is not None and not isinstance(parts["colors"], str) and np.ndim(parts["colors"]) >= 2:
        c = _numeric(parts["colors"], "colors")
        if c.shape[:2] != z.shape:
            raise ValueError("the picture on a height map must have its size, %d x %d; this is %d x %d" % (
                z.shape[1], z.shape[0], c.shape[1], c.shape[0]))
        c = np.repeat(c.reshape(z.shape + (1,)), 3, axis=2) if c.ndim == 2 or c.shape[2] == 1 else c[..., :3]
        c = c[::k, ::k]
        colour["rgb"] = _rgb(c.reshape(-1, 3), {thin.size: "samples"}, "a height map")[1].reshape(c.shape)
        meta["colour"] = "given"
    else:
        if parts.get("values") is not None:
            raise ValueError("a height map is coloured by its height or by a picture of its size (colors)")
        _colour_arrays({"colors": parts.get("colors")}, options, meta, {}, "a height map")
        if meta["colour"] == "height":
            meta["limits"] = meta.get("limits") or _span(good)
    spacing = _spacing(options)
    across = max((z.shape[1] - 1) * (spacing or [1, 1])[0], (z.shape[0] - 1) * (spacing or [1, 1])[1])
    stretch = options.get("exaggerate")
    if stretch in (None, "auto"):
        meta["auto"] = stretch == "auto" or spacing is None
        stretch = 1.0
        if meta["auto"]:                                                   # nobody said how high a step is: a quarter of the width
            robust = _span(good)
            raw = 0.25 * across / max((robust[1] - robust[0]) * (spacing or [1, 1, 1])[2], 1e-300) if robust[1] > robust[0] else 1.0
            ten = 10.0 ** math.floor(math.log10(raw))
            stretch = max(s for s in (1, 2, 5) if s * ten <= raw * 1.0001) * ten
    try:
        stretch = float(stretch)
    except (TypeError, ValueError):
        stretch = math.nan
    if not (math.isfinite(stretch) and stretch > 0):
        raise ValueError("exaggerate is a number larger than 0; 1 = true proportions")
    dx, dy, dz = spacing or [1.0, 1.0, 1.0]
    first = str(options.get("origin", "upper")).strip().lower()
    if first not in ("upper", "lower"):
        raise ValueError("origin is upper (the first row lies at the back, as in a picture) or lower (in front)")
    if first == "lower":
        meta["rows_up"] = True
    meta.update(what="height", down=what == "depth", shape=[int(v) for v in z.shape], every=k, spacing=[dx, dy, dz],
                exaggerate=stretch, heights=[lo * dz, hi * dz], origin=[0.5 * (z.shape[1] - 1) * dx, 0.5 * (z.shape[0] - 1) * dy,
                                                                        0.5 * (lo + hi) * dz],
                size=[(z.shape[1] - 1) * dx, (z.shape[0] - 1) * dy, (hi - lo) * dz],
                unit_xy=meta["unit"] if spacing else "px")
    if meta.get("limits"):
        meta["limits"] = [v * dz for v in meta["limits"]]
    if bad:
        meta["left_out"] = bad
    meta["up"] = "z"
    return {"z": (thin * dz - meta["origin"][2]).astype(np.float32), **colour}


def _from_volume(vol, options, kind, meta):
    """A volume as the surface of what is bright in it: a mesh, or points when it is very large or scikit-image is missing.

    A medical file says where its columns, rows and slices go in space (x to the left of the patient, y to the back, z up). The same
    head may be stored from right to left or from left to right: without this one of the two would be shown mirrored."""
    v = np.asarray(vol)
    turn = np.asarray(options.get("direction", np.eye(3)), np.float64)
    turn = turn if turn.shape == (3, 3) and abs(np.linalg.det(turn)) > 1e-6 else np.eye(3)
    if min(v.shape) < 2:
        raise ValueError("a volume needs at least 2 slices, rows and columns")
    f = v.astype(np.float32)
    f = np.where(np.isfinite(f), f, f[np.isfinite(f)].min() if np.isfinite(f).any() else 0)
    lo, hi = float(f.min()), float(f.max())
    if lo == hi:
        raise ValueError("every value of the volume is %s, so it has no surface" % _number(lo))
    spacing = _spacing(options) or [1.0, 1.0, 1.0]
    level = options.get("level")
    if level is None:
        from numpy_twins import threshold_otsu
        level = 0.0 if kind == "sdf" and lo < 0 < hi else float(threshold_otsu(f)) if len(np.unique(f[::3, ::3, ::3])) > 2 else 0.5 * (lo + hi)
    level = float(level)
    if not lo < level < hi:
        raise ValueError("level must lie between the smallest and the largest value, %s and %s" % (_number(lo), _number(hi)))
    meta["volume"] = [int(s) for s in v.shape[::-1]]
    meta["level"] = level
    try:
        from render3d import marching_cubes
    except ImportError:
        marching_cubes = None
    k = 0
    while marching_cubes:
        k += 1
        step = [k if n > 32 * k else max(1, n // 32) for n in v.shape]      # a few slices are not made fewer
        part = f[tuple(slice(None, None, s) for s in step)]
        last = max(v.shape) <= 32 * k                                       # it cannot be made coarser
        if part.size > MAX_CUBES and not last or not part.min() < level < part.max():
            if last:
                break
            continue
        V, F = marching_cubes(np.pad(part, 1, constant_values=lo), level)   # closed where the body touches the edge
        if len(F) > MAX_FACES and not last:
            continue                                                        # foam or noise: coarser
        if max(step) > 1:
            meta["step"] = step[::-1]
        P = (V[:, ::-1] - 1.0) * step[::-1] * spacing @ turn.T
        a, b, c = (P[F[:, i]] for i in range(3))
        outwards = np.einsum("ij,ij->", a, np.cross(b, c)) > 0              # the volume inside, by its triangles: a saved STL needs it
        return "mesh", {"xyz": P, "faces": F if outwards else F[:, ::-1]}
    import studio
    said = "level" in options                                              # that function finds a level of its own: give it only two values
    P, C, _ = studio.volume_to_shell_points((f >= level).astype(np.float32) if said else f, spacing=spacing[::-1], max_points=MAX_POINTS)
    return "points", {"xyz": P @ turn.T, **({} if said else {"colors": C})}


def unpack(item):
    """The data of an item again, as it can be given to Fullseye: points (N x 3) or ``(points, colours)``, a mesh
    ``(vertices, faces)`` or ``(vertices, faces, colours)``, a height map (rows x columns)."""
    m, a = check(item)
    if m["what"] == "height":
        return (a["z"].astype(np.float64) + m["origin"][2]) / m["spacing"][2]
    P = a["xyz"].astype(np.float64) + m["origin"]
    more = tuple(a[k] for k in ("rgb", "values") if k in a)
    if m["what"] == "mesh":
        return (P, a["faces"].astype(np.int64)) + more
    return (P,) + more if more else P


def check(item):
    """``(meta, {name: array})`` of an item that came from another process; ValueError when its parts do not fit together."""
    try:
        m = item["meta"]
        a = dict(zip(m["arrays"], (np.asarray(x) for x in item["arrays"]), strict=True))
        what, first = m["what"], a["z" if m["what"] == "height" else "xyz"]
        n = len(first)
        ok = (item["kind"] == KIND and what in ("points", "mesh", "height") and first.dtype.kind == "f" and first.size > 0
              and first.ndim == 2 and (what == "height" or first.shape[1] == 3) and len(m["origin"]) == len(m["size"]) == 3
              and all(math.isfinite(v) for v in (*m["origin"], *m["size"])) and m["up"] in _UP)
        if ok:                                                   # points stand around their middle: a number far outside of the size is damaged
            far = 2 * (max(map(abs, m["origin"])) + max(m["size"])) + 1e-30
            top = float(np.fmax.reduce(np.abs(first), axis=None))
            ok = min(m["size"]) >= 0 and top <= far and (what == "height" or bool(np.isfinite(first).all()))
        if ok and what == "mesh":
            f = a["faces"]
            ok = f.ndim == 2 and f.shape[1] == 3 and f.dtype.kind in "iu" and len(f) and f.min() >= 0 and f.max() < n
            n = len(f) if m.get("by_face") else n
        if ok and "rgb" in a:
            ok = a["rgb"].dtype == np.uint8 and a["rgb"].shape == (first.shape + (3,) if what == "height" else (n, 3))
        if ok and "values" in a:
            ok = a["values"].shape == (n,) and a["values"].dtype.kind in "iuf"
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        ok = False
    if not ok:
        raise ValueError("this is not a 3-D item")
    return m, a


# --------------------------------------------------------------------------- #
# where it is shown: item -> picture. numpy only, no Qt                       #
# --------------------------------------------------------------------------- #
#: axis that points up -> the axes of the picture (right in the front view, away from the viewer, up). Turned, never mirrored.
_UP = {"z": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "y": ((1, 0, 0), (0, 0, -1), (0, 1, 0)), "x": ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
       "-z": ((1, 0, 0), (0, -1, 0), (0, 0, -1)), "-y": ((1, 0, 0), (0, 0, 1), (0, -1, 0)), "-x": ((0, -1, 0), (0, 0, 1), (-1, 0, 0))}


def turned(yaw, pitch, roll=0.0):
    """Rows right, down, away of a view; *roll* turns the picture clockwise in its own plane."""
    import studio
    R = studio.viewer3d_camera(yaw, pitch)
    if roll % 360.0:
        c, s = math.cos(math.radians(roll)), math.sin(math.radians(roll))
        R = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]) @ R
    return R


def unrolled(dx, dy, roll):
    """A way of the mouse as it would be without *roll*."""
    c, s = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    return c * dx + s * dy, c * dy - s * dx


class Camera(NamedTuple):
    """Where a scene is seen from, in the numbers of Studio's 3-D viewer (its pitch counts downwards from below)."""
    yaw: float
    pitch: float
    center: np.ndarray
    radius: float
    zoom: float
    pan: tuple
    eye: np.ndarray = None                               # None: from far away, parallel; else walking through the scene
    fov: float = 70.0
    roll: float = 0.0

    def turn(self):
        return turned(self.yaw, self.pitch, self.roll)

    def project(self, P, w, h, ratio=1.0):
        """``(x, y, depth, in front)`` of points in a picture of w x h pixels; pixel i reaches from i to i + 1.

        *ratio*: how many of these pixels make one pixel of the window (the pan is counted in those)."""
        import studio
        m = min(w, h)
        if self.eye is None:
            xy, z = studio.viewer3d_project(P, self.turn(), self.center, self.radius, self.zoom,
                                            (self.pan[0] * ratio, self.pan[1] * ratio), m)
            ok = None
        else:
            xy, z, ok = studio.viewer3d_project_persp(P, self.turn(), self.eye, self.fov, m, near=self.near())
            z = -1.0 / np.where(ok, z, 1.0)              # straight lines stay straight in 1/z, not in z
        return xy[:, 0] + 0.5 * (w - m), xy[:, 1] + 0.5 * (h - m), z, ok

    def scale(self, w, h):
        """Pixels for one unit of the scene (parallel view)."""
        return 0.45 * min(w, h) * self.zoom / self.radius

    def near(self):
        """Nearer than this to the eye nothing is drawn."""
        return 1e-3 * self.radius

    def focal(self, w, h):
        """Distance of the picture from the eye, in its pixels."""
        return 0.5 * min(w, h) / math.tan(0.5 * math.radians(self.fov))

    def beside(self, P, px, py, w, h, ratio=1.0):
        """``(right, down, away)``: how far points lie beside the ray through the places *px*, *py* of the picture, in units of the scene.
        All three are linear in the point, also behind the eye, so the ray meets a triangle where the first two are 0."""
        R = self.turn()
        if self.eye is None:
            v, s = (P - np.asarray(self.center, np.float64)) @ R.T, self.scale(w, h)
            return v[..., 0] - (px - 0.5 * w - self.pan[0] * ratio) / s, v[..., 1] - (py - 0.5 * h - self.pan[1] * ratio) / s, v[..., 2]
        v, f = (P - np.asarray(self.eye, np.float64)) @ R.T, self.focal(w, h)
        return v[..., 0] - (px - 0.5 * w) / f * v[..., 2], v[..., 1] - (py - 0.5 * h) / f * v[..., 2], v[..., 2]


def _far_first(z):
    """Order from far to near; at the same depth the later one is last. The depth is told to 1 part in 2^32, as finely as 32-bit
    coordinates are known. Depth and number are sorted as one whole number of 64 bits: three times as quick as a stable argsort."""
    lo, hi = float(z.min()), float(z.max())
    if not hi > lo:
        return np.arange(len(z))
    key = ((hi - z) * (4294967295.0 / (hi - lo))).astype(np.uint64)
    key <<= np.uint64(32)
    key |= np.arange(len(z), dtype=np.uint64)
    key.sort()
    key &= np.uint64(0xFFFFFFFF)
    return key.view(np.int64)


def _seen(flat, depth, size, slack, inverse):
    """Which fragment is seen at each of *size* pixels, -1 where there is none.

    First an order in 16 bits, which numpy sorts in linear time. Where that has put something in front that is farther away than
    another fragment, by more than *slack*, the depth itself decides. Within *slack* (what is lost by 32-bit coordinates) the later
    triangle wins as a whole; two triangles in one place would be speckled otherwise. *inverse*: depth is -1 / distance."""
    out = np.full(size, -1, np.int32)
    lo, hi = float(depth.min()), float(depth.max())
    if not hi > lo:
        out[flat] = np.arange(len(flat), dtype=np.int32)
        return out
    o = np.argsort(((hi - depth) * (65535.0 / (hi - lo))).astype(np.uint16), kind="stable").astype(np.int32)
    out[flat[o]] = o
    shown = depth[out[flat]]
    if inverse:
        hidden = np.flatnonzero(depth < shown)
        hidden = hidden[depth[hidden] < shown[hidden] - slack * shown[hidden] ** 2]
    else:
        hidden = np.flatnonzero(depth < shown - slack)
    if hidden.size:
        hidden = hidden[np.argsort(-depth[hidden], kind="stable")]
        out[flat[hidden]] = hidden
    return out


def raster_points(x, y, z, w, h, dot=2, ok=None):
    """Which point is seen at every pixel: (h, w) row numbers, -1 where there is none. A point is a round dot *dot* pixels wide."""
    dot = max(1, int(dot))
    pad = dot
    with np.errstate(invalid="ignore"):
        col, row = np.floor(x - 0.5 * dot + 0.5), np.floor(y - 0.5 * dot + 0.5)          # the middle of the dot lies on the point
        inside = (col > -dot) & (col < w) & (row > -dot) & (row < h)
    if ok is not None:
        inside &= ok
    at = np.flatnonzero(inside)
    W = w + 2 * pad
    out = np.full((h + 2 * pad) * W, -1, np.int32)
    if at.size:
        order = _far_first(z[at] if ok is None else -1.0 / z[at])           # in perspective z is -1 / distance
        base = ((row[at] + pad) * W + col[at] + pad)[order].astype(np.int64)      # whole numbers, exact in float64
        o = at[order].astype(np.int32)
        r = np.arange(dot) - 0.5 * (dot - 1)
        i, j = np.nonzero(r[:, None] ** 2 + r ** 2 <= 0.25 * dot * dot)
        disc = i * W + j
        for s in range(0, len(o), 400_000):               # whole dots from far to near: the last one written is the nearest
            out[base[s:s + 400_000, None] + disc] = o[s:s + 400_000, None]
    return out.reshape(h + 2 * pad, W)[pad:pad + h, pad:pad + w]


def raster_faces(x, y, z, F, w, h, chunk=2_000_000, slack=0.0, inverse=False):
    """Which triangle is seen at every pixel: (h, w) row numbers of F, -1 where there is none; and the numbers of the triangles
    that are seen exactly from the side.

    A pixel belongs to a triangle when its centre lies inside or on the edge. Every row of a triangle is one run of pixels,
    whose two ends follow from the edges; nothing outside a triangle is looked at. *slack*, *inverse*: see :func:`_seen`."""
    out = np.full(h * w, -1, np.int32)
    ax, bx, cx = (x[F[:, i]] - 0.5 for i in range(3))
    ay, by, cy = (y[F[:, i]] - 0.5 for i in range(3))
    area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
    left, right = np.minimum(np.minimum(ax, bx), cx), np.maximum(np.maximum(ax, bx), cx)
    top = np.maximum(np.ceil(np.minimum(np.minimum(ay, by), cy) - 1e-6), 0)
    low = np.minimum(np.floor(np.maximum(np.maximum(ay, by), cy) + 1e-6), h - 1)
    seen = np.abs(area) > 1e-6
    ids = np.flatnonzero(seen & (low >= top) & (right >= 0) & (left <= w - 1))
    if not ids.size:
        return out.reshape(h, w), np.flatnonzero(~seen)
    rows = (low[ids] - top[ids] + 1).astype(np.int64)
    room = np.cumsum(rows * (np.minimum(right[ids], w) - np.maximum(left[ids], 0) + 2.0))
    cuts = np.searchsorted(room, np.arange(1, math.ceil(room[-1] / chunk)) * chunk) + 1
    nearest = np.full(h * w, np.inf) if len(cuts) else None
    for some, n in zip(np.split(ids, cuts), np.split(rows, cuts)):
        if not some.size:
            continue
        t = np.repeat(some, n)
        row = np.arange(len(t)) - np.repeat(np.cumsum(n) - n, n) + top[t]
        first, last, turn = np.full(len(t), -np.inf), np.full(len(t), np.inf), np.sign(area[t])
        for px, py, qx, qy in ((ax, ay, bx, by), (bx, by, cx, cy), (cx, cy, ax, ay)):
            rise = qy[t] - py[t]
            with np.errstate(divide="ignore", invalid="ignore"):
                edge = px[t] + (qx[t] - px[t]) * (row - py[t]) / rise
            side = rise * turn
            last = np.where(side > 0, np.minimum(last, edge), last)
            first = np.where(side < 0, np.maximum(first, edge), first)
        i0 = np.maximum(np.ceil(first - 1e-6), 0).astype(np.int64)
        i1 = np.minimum(np.floor(last + 1e-6), w - 1).astype(np.int64)
        m = i1 - i0 + 1
        k = np.flatnonzero(m > 0)
        if not k.size:
            continue
        t, row, i0, m = t[k], row[k], i0[k], m[k]
        za, zb, zc = (z[F[t, i]] for i in range(3))
        x0, y0, A = ax[t], ay[t], area[t]
        per_col = ((zb - za) * (cy[t] - y0) - (zc - za) * (by[t] - y0)) / A
        at_x0 = za + ((zc - za) * (bx[t] - x0) - (zb - za) * (cx[t] - x0)) / A * (row - y0)
        near, far = np.minimum(np.minimum(za, zb), zc), np.maximum(np.maximum(za, zb), zc)
        first, last = (np.clip(at_x0 + per_col * (i - x0), near, far) for i in (i0, i0 + m - 1))      # depth at both ends of a run
        run = np.repeat(np.arange(len(t)), m)
        along = np.arange(len(run)) - np.repeat(np.cumsum(m) - m, m)
        depth = first[run] + ((last - first) / np.maximum(m - 1, 1))[run] * along
        flat = (row.astype(np.int64) * w + i0)[run] + along
        t = t[run]
        winner = _seen(flat, depth, h * w, slack, inverse)
        pix = np.flatnonzero(winner >= 0)
        if nearest is None:
            out[pix] = t[winner[pix]]
            continue
        pix = pix[depth[winner[pix]] < nearest[pix]]
        nearest[pix], out[pix] = depth[winner[pix]], t[winner[pix]]
    return out.reshape(h, w), np.flatnonzero(~seen)


def raster_lines(x, y, z, F, at, index, dot):
    """Draw the triangles *at*, which are seen exactly from the side, as lines into *index*, but not along the edge of something
    solid, which would grow by it. A flat plate from the front is a line and not nothing."""
    h, w = index.shape
    X, Y, Z = (v[F[at]] for v in (x, y, z))
    along = np.where((np.ptp(X, axis=1) >= np.ptp(Y, axis=1))[:, None], X, Y)
    row, a, b = np.arange(len(at)), along.argmin(axis=1), along.argmax(axis=1)
    n = np.minimum(np.ceil(np.ptp(along, axis=1)) + 1, 2 * max(w, h)).astype(np.int64)
    if n.sum() > 4_000_000:                                                # many small ones: their corners are close enough
        n[:] = 2
    t = np.repeat(row, n)
    f = (np.arange(len(t)) - np.repeat(np.cumsum(n) - n, n)) / np.maximum(n[t] - 1, 1)
    x, y, z = (v[row, a][t] + (v[row, b] - v[row, a])[t] * f for v in (X, Y, Z))
    c = 3 - a - b                                                          # the way over the third corner may be nearer
    c = np.where((c == a) | (c == b) | (c > 2), a, c)
    whole = along[row, b] - along[row, a]
    part = np.where(whole > 0, (along[row, c] - along[row, a]) / np.where(whole > 0, whole, 1.0), 0.0)[t]
    first, second = f <= part, (f - part) / np.where(part < 1, 1 - part, 1.0)
    za, zb, zc = (Z[row, i][t] for i in (a, b, c))
    z = np.minimum(z, np.where(first, za + (zc - za) * f / np.where(part > 0, part, 1.0), zc + (zb - zc) * second))
    lines = raster_points(x, y, z, w, h, dot)
    solid, r = index >= 0, dot + 1
    for axis in (0, 1):                                                    # r pixels larger on all sides
        total = np.cumsum(np.pad(solid, [(r + 1, r) if k == axis else (0, 0) for k in (0, 1)]), axis=axis, dtype=np.int32)
        total = np.moveaxis(total, axis, 0)
        solid = np.moveaxis(total[2 * r + 1:] > total[:-2 * r - 1], 0, axis)
    draw = (lines >= 0) & ~solid
    index[draw] = at[t[lines[draw]]]


def _light(n, R):
    """How bright a surface with the normal *n* is. The light comes from the viewer, a little from above on the left; both
    sides of a surface are lit, because many scans do not say which side is outside."""
    to = -R[2] - 0.45 * R[1] - 0.35 * R[0]
    to = (to / np.linalg.norm(to)).astype(np.float32)
    side = np.where(n @ R[2].astype(np.float32) > 0, -1.0, 1.0).astype(np.float32)
    return 0.30 + 0.70 * np.maximum(side * (n @ to), 0.0)


def _unit(n):
    size = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.where(size > 1e-20, size, 1.0)


class Scene:
    """What an item looks like: its points in the axes of the picture (right, away, up) around its middle, triangles, colours.

    ``data = origin + points @ back.T`` leads back to the numbers of the user."""

    def __init__(self, item, exaggerate=None):
        self.item = item
        m, a = self.meta, self.arrays = check(item)
        self.what = m["what"]
        self.origin = np.asarray(m["origin"], np.float64)
        self.F = None
        self.stretch = 1.0
        if self.what == "height":
            self.stretch = float(exaggerate or m["exaggerate"])
            up = 1.0 if m.get("rows_up") else -1.0                         # rows of a picture go down
            axes = np.diag([1.0, up, (-1.0 if m.get("down") else 1.0) * self.stretch])
            data = self._height_mesh(a["z"])
        else:
            axes, data = np.asarray(_UP[m["up"]], np.float64), a["xyz"]
            self.F = a.get("faces")
        self.axes, self.back = axes, np.linalg.inv(axes)
        self.P = data @ axes.T.astype(np.float32)
        self.radius = max(math.sqrt(float(np.einsum("ij,ij->i", self.P, self.P).max())), 1e-12)
        self.hull = self._outline()
        self.N = self.NV = self.smooth = self._few = None
        if self.F is not None:
            self._normals(*(self._sums(a["z"]) if self.what == "height" else self._mesh_sums()))
        self._colours()

    # -- building ------------------------------------------------------------- #
    def _height_mesh(self, z):
        rows, cols = z.shape
        dx, dy, _ = self.meta["spacing"]
        k = self.meta["every"]
        good = np.isfinite(z)
        number = np.where(good, np.cumsum(good).reshape(z.shape) - 1, -1)
        a, b, c, d = number[:-1, :-1], number[:-1, 1:], number[1:, 1:], number[1:, :-1]
        ok1, ok2 = (a >= 0) & (d >= 0) & (c >= 0), (a >= 0) & (c >= 0) & (b >= 0)
        self.F = np.concatenate([np.stack([a[ok1], d[ok1], c[ok1]], 1), np.stack([a[ok2], c[ok2], b[ok2]], 1)]).astype(np.int32)
        self.grid = np.flatnonzero(good)
        r, q = np.divmod(self.grid, cols)
        return np.stack([q * (k * dx) - self.origin[0], r * (k * dy) - self.origin[1], z.ravel()[self.grid]], 1).astype(np.float32)

    def _outline(self):
        """A few points that reach as far as all of them in every direction (for fitting the view)."""
        P = self.P
        if len(P) <= 4000:
            return P.astype(np.float64)
        i = np.arange(48) + 0.5                                             # directions spread evenly over half a ball
        up, turn = 1.0 - i / 48, i * math.pi * (1 + math.sqrt(5))
        D = np.stack([np.sqrt(1 - up * up) * np.cos(turn), np.sqrt(1 - up * up) * np.sin(turn), up], 1)
        D = np.concatenate([D, np.eye(3)]).astype(np.float32)
        best = []
        for s in range(0, len(P), 200_000):
            q = D @ P[s:s + 200_000].T
            best += [s + q.argmin(axis=1), s + q.argmax(axis=1)]
        P = P[np.unique(np.concatenate(best))]
        q = D @ P.T
        return P[np.unique(np.concatenate([q.argmin(axis=1), q.argmax(axis=1)]))].astype(np.float64)

    def _mesh_sums(self):
        """Normals of the triangles (as long as twice their area) and their sums at the corners."""
        a, b, c = (self.P[self.F[:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        return n, np.stack([np.bincount(self.F.ravel(), np.repeat(n[:, k], 3), len(self.P)) for k in range(3)], 1)

    def _sums(self, z):
        """The same for the grid of a height map, where they are differences of neighbours."""
        dx, dy = (np.float32(v * self.meta["every"]) for v in self.meta["spacing"][:2])
        s = z * np.float32(self.axes[2, 2])
        a, b, c, d = s[:-1, :-1], s[:-1, 1:], s[1:, 1:], s[1:, :-1]
        n = [np.stack([dy * (d - c), dx * (d - a), np.full_like(a, dx * dy)], -1), np.stack([dy * (a - b), dx * (c - b), np.full_like(a, dx * dy)], -1)]
        ok = [np.isfinite(a + c + d), np.isfinite(a + c + b)]
        n = [np.where(k[..., None], v, 0) for k, v in zip(ok, n)]
        if self.meta.get("rows_up"):
            for v in n:
                v[..., 1] *= -1
        sums = np.zeros(z.shape + (3,), np.float32)
        sums[:-1, :-1] += n[0] + n[1]
        sums[1:, 1:] += n[0] + n[1]
        sums[1:, :-1] += n[0]
        sums[:-1, 1:] += n[1]
        return np.concatenate([v[k] for k, v in zip(ok, n)]), sums.reshape(-1, 3)[self.grid]

    def _normals(self, n, corner):
        """One normal per triangle, and per corner where the surface is round.

        Round means that at all three corners the mean normal is within 30 degrees of the triangle's own: then the light
        runs smoothly over it. The faces of a box stay flat."""
        self.N, self.NV = _unit(n).astype(np.float32), _unit(corner).astype(np.float32)
        same = np.ones(len(self.F), bool)
        for i in range(3):
            same &= np.einsum("ij,ij->i", self.NV[self.F[:, i]], self.N) > 0.866
        self.smooth = same if same.any() else None

    def ramp(self):
        """The colour scale as 256 colours."""
        import imgio
        return np.rint(imgio.apply_cmap(np.linspace(0.0, 1.0, 256)[None], name=self.meta.get("cmap", "viridis"))[0] * 255).astype(np.uint8)

    def _colours(self):
        m, a = self.meta, self.arrays
        self.rgb = self.one = self.scale = None
        how = m.get("colour")
        if "rgb" in a:
            self.rgb = a["rgb"].reshape(-1, 3)[self.grid] if self.what == "height" else a["rgb"]
        elif "values" in a and how == "groups":
            v = a["values"]
            self.rgb = np.where((v < 0)[:, None], np.array(_NONE, np.uint8), _GROUPS[np.maximum(v, 0) % len(_GROUPS)])
        elif "values" in a:
            v = a["values"].astype(np.float64)
            lo, hi = m["limits"]
            t = np.nan_to_num((v - lo) / (hi - lo if hi > lo else 1.0), nan=0.0, posinf=2.0, neginf=-1.0)
            self.rgb = np.where(np.isnan(v)[:, None], np.array(_NONE, np.uint8), self.ramp()[(np.clip(t, 0, 1) * 255).astype(np.uint8)])
            self.scale = ("", lo, hi, "", (bool(t.min() < -1e-6), bool(t.max() > 1.000001))) if hi > lo else None
        elif how == "height":
            axis = int(np.argmax(np.abs(self.axes[2])))                     # which number of the data grows upwards or downwards
            v = self.origin[axis] + self.P[:, 2].astype(np.float64) * self.back[axis, 2]
            lo, hi = m.get("limits") or _span(v)
            t = (v - lo) / (hi - lo if hi > lo else 1.0)
            if self.back[axis, 2] < 0:                                      # the highest place is always the brightest
                t, lo, hi = 1.0 - t, hi, lo
            self.rgb = self.ramp()[(np.clip(t, 0, 1) * 255).astype(np.uint8)]
            self.scale = ("xyz"[axis], lo, hi, m.get("unit", ""), (bool(t.min() < -1e-3), bool(t.max() > 1.001))) if hi != lo else None
        else:
            self.one = np.array(m["color"], np.uint8) if how == "one" else None

    # -- what is seen ----------------------------------------------------------- #
    def fit(self, yaw, pitch, w, h, room, hull=None, roll=0.0):
        """``(pixels per unit, point in the middle)`` so that everything is in a window of w x h; *room* is left free
        on the left, at the top, on the right and at the bottom. *hull*: points that stand for everything."""
        R = turned(yaw, pitch, roll)
        q = (self.hull if hull is None else hull) @ R[:2].T
        lo, hi = q.min(axis=0), q.max(axis=0)
        free = np.maximum([w - room[0] - room[2], h - room[1] - room[3]], 24.0)
        span = np.maximum(hi - lo, 1e-9 * self.radius)
        return float((free / span).min()), (0.5 * (lo + hi)) @ R[:2]

    def few(self):
        """Points for turning quickly: a part of the cloud, or points spread evenly over the triangles."""
        if self._few is None:
            n = 250_000
            if self.F is None or len(self.P) >= n and not self.meta.get("by_face"):
                at = _evenly(len(self.P), min(n, len(self.P)))
                at = at[np.random.default_rng(1).permutation(len(at))]
                self._few = {"P": self.P[at], "rgb": None if self.rgb is None else self.rgb[at]}
                if self.F is not None:
                    self._few["N"] = self.NV[at]
            else:
                a, b, c = (self.P[self.F[:, i]] for i in range(3))
                size = np.linalg.norm(np.cross(b - a, c - a), axis=1).astype(np.float64)
                rng = np.random.default_rng(1)
                f = np.searchsorted(np.cumsum(size), rng.random(n) * size.sum()).clip(0, len(self.F) - 1)
                u, v = rng.random((2, n, 1)).astype(np.float32)
                flip = u + v > 1
                u, v = np.where(flip, 1 - u, u), np.where(flip, 1 - v, v)
                tri = self.F[f]
                normal = self.N[f]
                if self.smooth is not None:
                    mean = _unit((1 - u - v) * self.NV[tri[:, 0]] + u * self.NV[tri[:, 1]] + v * self.NV[tri[:, 2]])
                    normal = np.where(self.smooth[f][:, None], mean, normal)
                rgb = None
                if self.rgb is not None:
                    rgb = self.rgb[f] if self.meta.get("by_face") else self.rgb[tri[np.arange(n), rng.integers(0, 3, n)]]
                self._few = {"P": (1 - u - v) * a[f] + u * b[f] + v * c[f], "N": normal.astype(np.float32), "rgb": rgb}
        return self._few

    def dot(self, x, y, w, h, ratio, thinned=False):
        """A good size for the dots of a cloud: near ones touch, single ones can still be seen."""
        if self.meta.get("dot"):
            return max(1, int(round(self.meta["dot"] * ratio)))
        at = slice(None, None, max(1, len(x) // 20_000))
        with np.errstate(invalid="ignore"):
            inside = (x[at] >= 0) & (x[at] < w) & (y[at] >= 0) & (y[at] < h)
        n = inside.sum()
        if n < 8:
            return int(round(5 * ratio))
        a, b = np.percentile(x[at][inside], (5, 95)), np.percentile(y[at][inside], (5, 95))
        far = math.sqrt(max((a[1] - a[0]) * (b[1] - b[0]), 1.0) / (n * len(x) / max(len(x[at]), 1)))
        return int(round(min(max((1.8 if thinned else 1.05) * far, 1.9 * ratio), 5.5 * ratio)))

    def draw(self, cam, w, h, ratio=1.0, budget=None, wire=False, ground=(24, 27, 34), light=False):
        """``(picture (h, w, 3), index image)`` as seen by *cam*. With *budget* only that many points are drawn (turning)."""
        rgb = np.empty((h, w, 3), np.uint8)
        rgb[:] = np.asarray(ground, np.uint8)
        plain = self.one if self.one is not None else np.array((150, 164, 184) if light else (199, 209, 224), np.uint8)
        if self.F is not None and budget is None:
            return rgb, self._draw_faces(rgb, cam, w, h, ratio, wire, plain)
        if budget is None:
            P, colours, normal = self.P, self.rgb, None
        else:
            few = self.few()
            P, normal = few["P"][:budget], few.get("N")
            colours = None if few["rgb"] is None else few["rgb"]
        x, y, z, ok = cam.project(P, w, h, ratio)
        index = raster_points(x, y, z, w, h, self.dot(x, y, w, h, ratio, len(P) < len(self.P) or normal is not None), ok)
        seen = index >= 0
        i = index[seen]
        c = plain[None] if colours is None else colours[i]
        if normal is not None:
            c = c * _light(normal[i], cam.turn())[:, None]
        elif self.meta.get("colour") in ("height", "one"):
            c = c * self._edges(np.where(seen, z[np.maximum(index, 0)], np.inf), cam, ratio)[seen][:, None]
        rgb[seen] = c
        return rgb, index if budget is None else None

    def _edges(self, z, cam, ratio):
        """Dots a little behind their neighbours are darker, so that a cloud without colours reads as a body."""
        step = max(1, int(round(1.5 * ratio)))
        far = np.zeros(z.shape)
        size = self.radius if cam.eye is None else 1.0 / self.radius
        full = np.pad(z, step, constant_values=np.inf)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            near = full[step + dy * step:step + dy * step + z.shape[0], step + dx * step:step + dx * step + z.shape[1]]
            with np.errstate(invalid="ignore"):
                far += np.clip(np.nan_to_num(z - near, nan=0.0, posinf=0.0, neginf=0.0), 0, 0.15 * size)
        return np.maximum(np.exp(-7.0 * far / size), 0.35)

    def _draw_faces(self, rgb, cam, w, h, ratio, wire, plain):
        x, y, z, ok = cam.project(self.P, w, h, ratio)
        F, number, slack = self.F, None, 2.0 ** -22 * self.radius            # 32-bit coordinates tell no smaller difference in depth
        if ok is not None:                                                  # walking: of a triangle that reaches behind the eye, the part before it
            front = ok[F]
            number = np.flatnonzero(front.all(axis=1))
            part = np.flatnonzero(front.any(axis=1) & ~front.all(axis=1))
            F = F[number]
            if part.size:
                (u, v, d), which = self._before_eye(cam, part, front[part], w, h)
                F = np.concatenate([F, np.arange(len(x), len(x) + len(u)).reshape(-1, 3)])
                x, y, z, number = np.concatenate([x, u]), np.concatenate([y, v]), np.concatenate([z, d]), np.concatenate([number, which])
        index, edge_on = raster_faces(x, y, z, F, w, h, slack=slack, inverse=ok is not None)
        line = None                                                         # the pixels that show a triangle from its side
        if ok is None and edge_on.size:
            raster_lines(x, y, z, F, edge_on, index, max(1, round(1.6 * ratio)))
            line = np.zeros(len(F), bool)
            line[edge_on] = True
        flat = np.flatnonzero(index >= 0)
        f = index.ravel()[flat]
        if line is not None:
            line = np.flatnonzero(line[f])
        if number is not None:
            f = number[f].astype(np.int32)
            index.ravel()[flat] = f
        by_corner = self.rgb is not None and not self.meta.get("by_face")
        normal = self.N[f]
        colour = plain[None].astype(np.float32)
        if self.rgb is not None and not by_corner:
            colour = self.rgb[f].astype(np.float32)
        if by_corner or wire or self.smooth is not None:
            tri = self.F[f]
            if ok is None:
                b, edge = _inside(x, y, tri, flat % w + 0.5, flat // w + 0.5)
            else:
                b, edge = self._inside_walk(cam, tri, flat % w + 0.5, flat // w + 0.5, w, h, wire)
            if line is not None and line.size:                              # such a triangle has no inside: where along it the pixel is
                for one, along in zip(b, _along(x, y, tri[line], flat[line] % w + 0.5, flat[line] // w + 0.5)):
                    one[line] = along
                edge[line] = np.inf
            if by_corner:
                colour = sum(b[i][:, None] * self.rgb[tri[:, i]] for i in range(3))
            if self.smooth is not None:
                s = np.flatnonzero(self.smooth[f])
                normal[s] = _unit(sum(b[i][s][:, None] * self.NV[tri[s, i]] for i in range(3)))
        bright = _light(normal, cam.turn())
        if wire:
            bright = bright * np.where(edge < 0.55 * ratio, 0.45, 1.0)
        if line is not None:                                                # neither side is seen, so no light falls on it: its own colour
            bright[line] = 1.0
        rgb.reshape(-1, 3)[flat] = np.clip(colour * bright[:, None], 0, 255)
        return index

    def _before_eye(self, cam, part, front, w, h):
        """The triangles *part* cut off just before the eye: ``(x, y, z)`` of the new corners, three for each piece, and the number of
        the triangle of each piece. *front*: which corners lie before the eye."""
        near, f = cam.near(), cam.focal(w, h)
        V = (self.P[self.F[part]] - np.asarray(cam.eye, np.float64)) @ cam.turn().T
        one = front.sum(axis=1) == 1
        first = np.where(one, front.argmax(axis=1), (~front).argmax(axis=1))      # the corner that is alone on its side of the cut
        row = np.arange(len(part))
        a, b, c = (V[row, (first + i) % 3] for i in range(3))

        def cut(p, q):
            t = (near - p[:, 2]) / (q[:, 2] - p[:, 2])
            out = p + t[:, None] * (q - p)
            out[:, 2] = near
            return out
        ab, ac = cut(a, b), cut(a, c)
        two = ~one
        pieces = np.concatenate([np.stack([a, ab, ac], 1)[one], np.stack([ab, b, c], 1)[two], np.stack([ab, c, ac], 1)[two]]).reshape(-1, 3)
        z = pieces[:, 2]
        return ((pieces[:, 0] * f / z + 0.5 * w, pieces[:, 1] * f / z + 0.5 * h, -1.0 / z),
                np.concatenate([part[one], part[two], part[two]]))

    def _inside_walk(self, cam, tri, px, py, w, h, wire):
        """:func:`_inside` in perspective, where the weights on the picture are not those in space; also right for a triangle that
        reaches behind the eye."""
        V, f = (self.P - np.asarray(cam.eye, np.float64)) @ cam.turn().T, cam.focal(w, h)
        dx, dy = (px - 0.5 * w) / f, (py - 0.5 * h) / f
        X, Y, Z = ([V[:, k][tri[:, i]] for i in range(3)] for k in range(3))
        gx, gy = [u - dx * d for u, d in zip(X, Z)], [v - dy * d for v, d in zip(Y, Z)]
        b = [gx[i] * gy[j] - gx[j] * gy[i] for i, j in ((1, 2), (2, 0), (0, 1))]
        edge = None
        if wire:                                                            # b = 0 is the edge opposite to a corner: a line in the picture
            edge = np.min([np.abs(v) * f / np.maximum(np.hypot(Y[i] * Z[j] - Y[j] * Z[i], X[j] * Z[i] - X[i] * Z[j]), 1e-300)
                           for v, (i, j) in zip(b, ((1, 2), (2, 0), (0, 1)))], axis=0)
        total = b[0] + b[1] + b[2]
        total = np.where(total != 0, total, 1.0)
        return [np.clip(v / total, 0.0, 1.0).astype(np.float32) for v in b], edge

    def _on_triangle(self, i, cam, w, h, ratio, px, py):
        """The place in the scene where the ray through a place of the picture meets triangle *i*. Of a triangle that is seen from the
        side, the nearest point of it on the line that is drawn."""
        C = self.P[self.F[i]].astype(np.float64)
        gx, gy, away = cam.beside(C, px, py, w, h, ratio)
        b = np.array([gx[j] * gy[k] - gx[k] * gy[j] for j, k in ((1, 2), (2, 0), (0, 1))])
        total, near = b.sum(), -math.inf if cam.eye is None else cam.near()
        if total != 0 and np.abs(b).sum() > 1e-12 * float(np.hypot(gx, gy).max()) ** 2:
            b = b / total
            if b.min() >= -1e-9 and b @ away >= near * (1 - 1e-6):
                b = np.maximum(b, 0.0)
                return b / b.sum() @ C
        found = []                                                          # (how far beside, how far away, point) on the edges
        for one, other in ((gx, gy), (gy, gx)):
            for j, k in ((0, 1), (1, 2), (2, 0)):
                if one[j] != one[k] and min(one[j], one[k]) <= 0 <= max(one[j], one[k]):
                    t = one[j] / (one[j] - one[k])
                    far = away[j] + t * (away[k] - away[j])
                    if far >= near:
                        off = abs(other[j] + t * (other[k] - other[j]))
                        found.append((off if cam.eye is None else off / far, far, C[j] + t * (C[k] - C[j])))
        if not found:                                                       # beside the end of the line, or the line is a point
            found = [(math.hypot(gx[j], gy[j]) / (1.0 if cam.eye is None else away[j]), away[j], C[j]) for j in range(3) if away[j] > near]
        pixel = 1.0 / cam.scale(w, h) if cam.eye is None else 1.0 / cam.focal(w, h)
        least = min(v[0] for v in found)
        return min((v for v in found if v[0] <= least + 1e-3 * pixel), key=lambda v: v[1])[2]

    def again(self, hit):
        """A place that was marked in an earlier content, with what this content has there; None where a height map has nothing.

        The place stays. A value is told only when a point, or a triangle with a value of its own, lies exactly there."""
        at, out = [float(v) for v in hit["at"]], {}
        if self.what == "height":
            z, k, (dx, dy, _) = self.arrays["z"], self.meta["every"], self.meta["spacing"]
            q, r = at[0] / (dx * k), at[1] / (dy * k)
            rows, cols = z.shape
            if not (-1e-6 <= q <= cols - 1 + 1e-6 and -1e-6 <= r <= rows - 1 + 1e-6):
                return None
            i, j = min(max(int(r), 0), rows - 2), min(max(int(q), 0), cols - 2)
            u, v = min(max(q - j, 0.0), 1.0), min(max(r - i, 0.0), 1.0)
            a, b, c, d = (float(n) for n in (z[i, j], z[i, j + 1], z[i + 1, j + 1], z[i + 1, j]))
            parts = ((1 - v, a), (v - u, d), (u, c)) if v >= u else ((1 - u, a), (u - v, b), (v, c))       # as in _height_mesh
            height = sum(n * m for n, m in parts if n > 1e-9)
            if not math.isfinite(height):
                return None
            at[2] = float(self.origin[2] + height)
            r, c = self._sample(at[0], at[1])
            out.update(column=c * self.meta["every"], row=r * self.meta["every"])
        p = self.place(at)
        out.update(at=at, scene=p)
        if self.what != "height" and "values" in self.arrays and (self.F is None or self.meta.get("by_face")):
            i = self._sample_at(p, hit.get("point", hit.get("triangle", -1)))
            if i >= 0:
                out["point" if self.F is None else "triangle"] = i
                out["value"] = self.arrays["values"][i].item()
        return out

    def _sample_at(self, p, hint):
        """The point, or the triangle, that lies exactly at *p* (as exactly as 32-bit coordinates tell); -1 for none. *hint* is asked first."""
        near, n = 2.0 ** -21 * max(self.radius, float(np.linalg.norm(p))), len(self.P if self.F is None else self.F)

        def away(rows):
            if self.F is None:
                return np.linalg.norm(self.P[rows] - p, axis=1)
            a, b, c = (self.P[self.F[rows, i]].astype(np.float64) for i in range(3))
            u, v, q = b - a, c - a, p - a
            m = np.cross(u, v)
            size = np.maximum(np.einsum("ij,ij->i", m, m), 1e-300)
            s, t = np.einsum("ij,ij->i", np.cross(q, v), m) / size, np.einsum("ij,ij->i", np.cross(u, q), m) / size
            s, t = np.clip(s, 0, 1), np.clip(t, 0, 1)
            over = np.maximum(s + t, 1.0)
            return np.linalg.norm(q - (s / over)[:, None] * u - (t / over)[:, None] * v, axis=1)
        if 0 <= hint < n and away(np.array([hint]))[0] <= near:
            return int(hint)
        best, at = near, -1
        for s in range(0, n, 500_000):
            d = away(np.arange(s, min(s + 500_000, n)))
            i = int(d.argmin())
            if d[i] <= best and (at < 0 or d[i] < best):
                best, at = float(d[i]), s + i
        return at

    def data(self, p):
        """Numbers of the user for a point in the axes of the picture."""
        return self.origin + np.asarray(p, np.float64) @ self.back.T

    def place(self, data):
        """The other way round."""
        return (np.asarray(data, np.float64) - self.origin) @ self.axes.T

    def height_at(self, x, y):
        """The height of a height map at x, y; its middle height beside the map and where nothing was measured."""
        r, c = self._sample(x, y)
        v = float(self.arrays["z"][r, c])
        return self.origin[2] + (v if math.isfinite(v) else 0.0)

    def _sample(self, x, y):
        """Row and column of the drawn sample next to x, y."""
        z, k, (dx, dy, _) = self.arrays["z"], self.meta["every"], self.meta["spacing"]
        return tuple(int(min(max(round(v / s / k), 0), n - 1)) for v, s, n in ((y, dy, z.shape[0]), (x, dx, z.shape[1])))

    def _between(self, index, cam, w, h, ratio, col, row):
        """The triangle at a place where drawn pixels meet: of those that are drawn around it the nearest one that lies there, so that the answer
        is the same as from a picture whose pixel has its middle there. When none does, one is named if at least half of the pixels show any."""
        around = index[max(math.ceil(row) - 1, 0):int(row) + 1, max(math.ceil(col) - 1, 0):int(col) + 1].ravel()
        found, pixel = [], 1.0 / cam.scale(w, h) if cam.eye is None else 1.0 / cam.focal(w, h)
        for i in np.unique(around[around >= 0]).tolist():
            x, y, away = cam.beside(self._on_triangle(i, cam, w, h, ratio, col, row), col, row, w, h, ratio)
            found.append((math.hypot(x, y) / (1.0 if cam.eye is None else max(away, 1e-300)) > 1e-3 * pixel, float(away), i))
        beside, _, i = min(found, default=(True, 0.0, -1))
        return -1 if beside and 2 * (around >= 0).sum() < len(around) else i

    def under(self, index, cam, w, h, ratio, col, row):
        """What is at a place of the last picture: position in the numbers of the user, number, value; None for nothing. Whole numbers are a
        pixel, of which the middle counts; other numbers are the place itself, 0.5 for the middle of the first pixel."""
        col, row = (v + 0.5 if isinstance(v, numbers.Integral) else v for v in (col, row))
        if index is None or not (0 <= col < w and 0 <= row < h):
            return None
        i = int(index[int(row), int(col)])
        if i < 0 and self.F is None:                                        # dots are small: the nearest one close by
            r = int(4 * ratio)
            y0, x0 = max(int(row) - r, 0), max(int(col) - r, 0)
            near = index[y0:int(row) + r + 1, x0:int(col) + r + 1]
            yy, xx = np.nonzero(near >= 0)
            if len(yy):
                k = np.argmin((yy + y0 + 0.5 - row) ** 2 + (xx + x0 + 0.5 - col) ** 2)
                i = int(near[yy[k], xx[k]])
        near = round(col), round(row)
        if self.F is not None and (abs(col - near[0]) < 1e-6 or abs(row - near[1]) < 1e-6):      # between drawn pixels, which are finer than those of the window
            col, row = (n if abs(v - n) < 1e-6 else v for v, n in zip((col, row), near))
            i = self._between(index, cam, w, h, ratio, col, row)
        if i < 0:
            return None
        out = {}
        if self.F is None:
            p, out["point"] = self.P[i].astype(np.float64), i
        else:
            p, out["triangle"] = self._on_triangle(i, cam, w, h, ratio, col, row), i
        at = self.data(p)
        out["at"], out["scene"] = [float(v) for v in at], p
        if self.what == "height":
            r, c = self._sample(at[0], at[1])
            out.update(column=c * self.meta["every"], row=r * self.meta["every"])
            del out["triangle"]
        elif "values" in self.arrays and (self.F is None or self.meta.get("by_face")):
            out["value"] = self.arrays["values"][i].item()
        return out


def _along(x, y, tri, px, py):
    """Weights of the three corners for triangles that are seen as a line: by the place of the pixel along the longest side."""
    X, Y = x[tri], y[tri]
    sides = np.stack([np.hypot(X[:, (i + 1) % 3] - X[:, i], Y[:, (i + 1) % 3] - Y[:, i]) for i in range(3)], 1)
    row, a = np.arange(len(tri)), sides.argmax(axis=1)
    b = (a + 1) % 3
    dx, dy = X[row, b] - X[row, a], Y[row, b] - Y[row, a]
    t = np.clip(((px - X[row, a]) * dx + (py - Y[row, a]) * dy) / np.maximum(dx * dx + dy * dy, 1e-20), 0.0, 1.0)
    weights = np.zeros((3, len(tri)), np.float32)
    weights[a, row], weights[b, row] = 1.0 - t, t
    return weights


def _inside(x, y, tri, px, py):
    """Weights of the three corners at pixels that lie in triangles, and the distance to the nearest edge in pixels."""
    ax, bx, cx = (x[tri[:, i]] for i in range(3))
    ay, by, cy = (y[tri[:, i]] for i in range(3))
    area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
    area = np.where(np.abs(area) > 1e-12, area, 1e-12)
    b1 = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / area
    b2 = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / area
    b = (1.0 - b1 - b2, b1, b2)
    sides = (np.hypot(cx - bx, cy - by), np.hypot(ax - cx, ay - cy), np.hypot(bx - ax, by - ay))
    edge = np.min([np.abs(w * area) / np.maximum(s, 1e-9) for w, s in zip(b, sides)], axis=0)
    return [w.astype(np.float32) for w in b], edge


_LAST = []                                               # the scene built last: the small picture and the window use the same one


def scene_of(item):
    """The scene of an item; the one built last is kept."""
    if not (_LAST and _LAST[0].item is item):
        _LAST[:] = [Scene(item)]
    return _LAST[0]


def picture(item, width=640, height=480, *, view="oblique", yaw=None, pitch=None, ground=(26, 29, 34)):
    """An item as a plain picture (height, width, 3) without window, axes and Qt."""
    scene = scene_of(item)
    y, p = direction(view, yaw, pitch)
    s, middle = scene.fit(y, -p, width, height, (4, 4, 4, 4))
    cam = Camera(y, -p, middle, scene.radius, s * scene.radius / (0.45 * min(width, height)), (0.0, 0.0))
    many = len(scene.P if scene.F is None else scene.F) > 200_000 and width * height < 80_000
    return scene.draw(cam, int(width), int(height), budget=60_000 if many else None, ground=ground, light=sum(ground) > 380)[0]


# --------------------------------------------------------------------------- #
# the window: item -> widget                                                  #
# --------------------------------------------------------------------------- #
#: Words of this widget that Studio's table does not have: ja, zh, tw, ko, de, hi (the order of the picture window's table).
_WORDS = {
    "Oblique": ("斜め", "斜视", "斜視", "비스듬히", "Schräg", "तिरछा"),
    "Front": ("正面", "前", "前", "앞", "Vorne", "सामने"),
    "Rear": ("背面", "后", "後", "뒤", "Hinten", "पीछे से"),
    "Left": ("左", "左", "左", "왼쪽", "Links", "बाएँ"),
    "Right": ("右", "右", "右", "오른쪽", "Rechts", "दाएँ"),
    "Top": ("上", "上", "上", "위", "Oben", "ऊपर"),
    "Bottom": ("下", "下", "下", "아래", "Unten", "नीचे"),
    "Centre of rotation": ("回転の中心", "旋转中心", "旋轉中心", "회전 중심", "Drehpunkt", "घूमने का केंद्र"),
    "Middle of what is seen": ("見えている所の中央", "所见部分的中央", "所見部分的中央", "보이는 부분의 가운데", "Mitte des Sichtbaren", "दिखते भाग का मध्य"),
    "Middle of the object": ("物体の中央", "物体的中央", "物體的中央", "물체의 가운데", "Mitte des Objekts", "वस्तु का मध्य"),
    "The marked point": ("印を付けた点", "标记的点", "標記的點", "표시한 점", "Der markierte Punkt", "चिह्नित बिंदु"),
    "Origin (0, 0, 0)": ("原点 (0, 0, 0)", "原点 (0, 0, 0)", "原點 (0, 0, 0)", "원점 (0, 0, 0)", "Ursprung (0, 0, 0)", "मूल बिंदु (0, 0, 0)"),
    "Turn by 45°": ("45° 回す", "旋转 45°", "旋轉 45°", "45° 돌리기", "Um 45° drehen", "45° घुमाएँ"),
    "Turn the picture by 45°": ("画面の中で 45° 回す", "在画面内旋转 45°", "在畫面內旋轉 45°", "화면 안에서 45° 돌리기", "Bild um 45° drehen",
                                "चित्र को 45° घुमाएँ"),
    "First view": ("最初の向き", "初始视角", "初始視角", "처음 방향", "Erste Ansicht", "पहली दिशा"),
    "Look from: %s": ("%sから見る", "从%s看", "從%s看", "%s에서 보기", "Blick von: %s", "देखें: %s"),
    "Look from": ("見る向き", "观察方向", "觀察方向", "보는 방향", "Blickrichtung", "देखने की दिशा"),
    "Mesh lines": ("網目の線", "网格线", "網格線", "메시 선", "Netzlinien", "जाल रेखाएँ"),
    "Walk through": ("中を歩く", "漫游", "漫遊", "걸어서 보기", "Hindurchgehen", "भीतर चलें"),
    "Fit to window": ("窓に合わせる", "适合窗口", "符合視窗", "창에 맞추기", "An Fenster anpassen", "विंडो में फ़िट करें"),
    "Zoom in": ("拡大", "放大", "放大", "확대", "Vergrößern", "ज़ूम इन"),
    "Zoom out": ("縮小", "缩小", "縮小", "축소", "Verkleinern", "ज़ूम आउट"),
    "Copy in light colours": ("明るい色でコピー", "以浅色复制", "以淺色複製", "밝은 색으로 복사", "In hellen Farben kopieren",
                              "हल्के रंगों में कॉपी करें"),
    "Copy position": ("位置をコピー", "复制位置", "複製位置", "위치 복사", "Position kopieren", "स्थिति कॉपी करें"),
    "copied": ("コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "कॉपी किया गया"),
    "saved: %s": ("保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "सहेजा गया: %s"),
    "not saved: %s": ("保存できませんでした: %s", "未能保存: %s", "無法儲存: %s", "저장하지 못했습니다: %s", "nicht gespeichert: %s",
                      "सहेजा नहीं गया: %s"),
    "%s points": ("%s 点", "%s 个点", "%s 個點", "점 %s개", "%s Punkte", "%s बिंदु"),
    "%s of %s points": ("%s 点(全 %s 点から均等に)", "%s 个点(共 %s 个)", "%s 個點(共 %s 個)", "점 %s개(전체 %s개)", "%s von %s Punkten",
                        "%s बिंदु (कुल %s)"),
    "%s triangles": ("三角形 %s 枚", "%s 个三角形", "%s 個三角形", "삼각형 %s개", "%s Dreiecke", "%s त्रिभुज"),
    "heights × %s": ("高さ × %s", "高度 × %s", "高度 × %s", "높이 × %s", "Höhen × %s", "ऊँचाई × %s"),
    "%s left out (no number)": ("数値でない %s 個を除外", "已略去 %s 个(非数值)", "已略去 %s 個(非數值)", "숫자가 아닌 %s개 제외",
                                "%s ohne Zahl ausgelassen", "%s छोड़े गए (संख्या नहीं)"),
    "drag: turn · Shift + drag: move · wheel: zoom · double click: everything": (
        "ドラッグ: 回す · Shift + ドラッグ: 動かす · ホイール: 拡大縮小 · ダブルクリック: 全体",
        "拖动: 旋转 · Shift + 拖动: 平移 · 滚轮: 缩放 · 双击: 全部",
        "拖曳: 旋轉 · Shift + 拖曳: 平移 · 滾輪: 縮放 · 按兩下: 全部",
        "끌기: 회전 · Shift + 끌기: 이동 · 휠: 확대/축소 · 두 번 클릭: 전체",
        "Ziehen: drehen · Umschalt + Ziehen: verschieben · Rad: Zoom · Doppelklick: alles",
        "खींचें: घुमाएँ · Shift + खींचें: सरकाएँ · पहिया: ज़ूम · डबल क्लिक: सब कुछ"),
    "W A S D: walk · Q E: down, up · drag: look around · wheel: speed · F: back": (
        "W A S D: 歩く · Q E: 下・上 · ドラッグ: 見回す · ホイール: 速さ · F: 戻る",
        "W A S D: 行走 · Q E: 下、上 · 拖动: 环视 · 滚轮: 速度 · F: 返回",
        "W A S D: 行走 · Q E: 下、上 · 拖曳: 環視 · 滾輪: 速度 · F: 返回",
        "W A S D: 걷기 · Q E: 아래, 위 · 끌기: 둘러보기 · 휠: 속도 · F: 돌아가기",
        "W A S D: gehen · Q E: runter, hoch · Ziehen: umsehen · Rad: Tempo · F: zurück",
        "W A S D: चलें · Q E: नीचे, ऊपर · खींचें: चारों ओर देखें · पहिया: गति · F: वापस"),
}
#: view -> word on its button. "Rear", because "Back" means "one step back" in Studio's table.
_BUTTONS = {"oblique": "Oblique", "front": "Front", "back": "Rear", "left": "Left", "right": "Right", "top": "Top", "bottom": "Bottom"}
_ZOOM_HELP = 'zoom in 3-D is "fit" (everything), "in", "out" or a factor: 2 = twice as large as everything in the window'
#: how to draw while the mouse moves, from good to quick: (screen pixels per drawn pixel, points at most). A few large triangles
#: are quicker with larger pixels, a million small things with fewer of them.
_LEVELS = {False: ((1, None), (2, None), (3, None), (4, None)), True: ((1, None), (1, 250_000), (2, 100_000), (3, 50_000))}
_SLOW = 0.09                                             # seconds for one picture while turning; more: the next level
#: files that hold the data itself; all others are pictures
_DATA_FILES = {"points": (".ply", ".xyz", ".npy"), "mesh": (".ply", ".obj", ".stl", ".off"), "height": (".npy",)}


def _looks():
    """``(icon, tr)``: the look and the language of the viewer. The one place that knows the window around this widget."""
    try:
        from fullseye_view_widget import LANGUAGES, icon, language, tr
    except ImportError:                                                    # without the viewer (tests): Studio's icons, English
        import studio
        return (lambda QtGui, QtCore, name: studio._icon(QtGui, QtCore, name)), (lambda text: text)

    def word(text):
        code = language()                                                 # the own words first: "Top" on a window means "in front", here "from above"
        return _WORDS[text][LANGUAGES.index(code) - 1] if code != "en" and text in _WORDS else tr(text)
    return icon, word


def _factor(zoom):
    """``"fit"``, a factor, or ``(factor,)`` for one step in or out."""
    word = str(zoom).strip().lower().replace(" ", "")
    if word in ("fit", "whole", "all", "reset", "window"):
        return "fit"
    if word in ("in", "+", "bigger", "larger"):
        return (1.6,)
    if word in ("out", "-", "smaller"):
        return (1 / 1.6,)
    try:
        value = float(word.rstrip("x%")) / (100.0 if word.endswith("%") else 1.0)
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and value > 0):
        raise ValueError(_ZOOM_HELP)
    return value


def _nice(length):
    """The largest 1, 2 or 5 times a power of ten that is not longer than *length*."""
    ten = 10.0 ** math.floor(math.log10(length))
    return max(s * ten for s in (1, 2, 5) if s * ten <= length * 1.0001)


def _alike(old, new):
    """``(same kind, same place)`` of two contents. In the same place, with about the same size, the whole view stays, so that the
    steps of a processing can be compared; otherwise at least the direction stays."""
    height = new["what"] == "height"
    if old["up"] != new["up"] or (old["what"] == "height") != height:
        return False, False
    if height and (old["shape"] != new["shape"] or old["spacing"][:2] != new["spacing"][:2]):
        return True, False
    n = 2 if height else 3
    a, b = (0.5 * math.sqrt(sum(v * v for v in m["size"][:n])) or 1e-12 for m in (old, new))
    return True, math.dist(old["origin"][:n], new["origin"][:n]) <= 0.75 * a and 0.15 <= b / a <= 1.6


def _between(value, low, high):
    """A number of a scale with as many digits as its steps need."""
    step = abs(high - low) / 4
    digits = max(0, 1 - math.floor(math.log10(step))) if step > 0 else 3
    return "%.*f" % (digits, value) if abs(value) < 1e7 and digits < 7 else "%.*g" % (_digits((low, high), 4, 40), value)


def pane_class(QtWidgets, QtGui, QtCore):
    """The widget that shows 3-D items (built once per process); it offers what ``fullseye_view_service.PANE`` asks for."""
    import studio
    import studio_theme
    Qt = QtCore.Qt
    icon, tr = _looks()

    def image(rgb, ratio):
        rgb = np.ascontiguousarray(rgb)
        out = QtGui.QImage(rgb.data, rgb.shape[1], rgb.shape[0], 3 * rgb.shape[1], QtGui.QImage.Format.Format_RGB888).copy()
        out.setDevicePixelRatio(ratio)
        return out

    def ground_colour():
        return QtGui.QColor(studio_theme.colour("bg0")).getRgb()[:3]

    def write(p, x, y, words, ink, ground):
        """Text that can be read on any picture: with an edge in the colour of the ground."""
        path = QtGui.QPainterPath()
        path.addText(QtCore.QPointF(x, y), p.font(), words)
        p.strokePath(path, QtGui.QPen(QtGui.QColor(ground), 3))
        p.fillPath(path, QtGui.QColor(ink))

    from fullseye_view_cube import cube_class
    from fullseye_view_nook import nook_class
    from fullseye_view_overlays import Overlays

    def side(name):
        """What stands on a side of the cube."""
        return tr(_BUTTONS[name])

    def tip(names):
        """The words of the tool tip: the sides that are seen from there, or what an arrow does."""
        if names in ("hide", "show"):
            return tr("Always show the cube" if names == "show" else "Hide the cube (it comes in its corner)")
        if isinstance(names, str):
            return tr("First view" if names == "home" else "Turn the picture by 45°" if names.startswith("roll") else "Turn by 45°")
        return tr("Look from: %s") % " + ".join(side(n) for n in names)

    CUBE = cube_class(QtWidgets, QtGui, QtCore, turned, studio_theme.colour, side, tip)
    NOOK = nook_class(QtWidgets, QtGui, QtCore)

    class Pane3D(Overlays, studio._viewer3d_class(QtWidgets, QtGui, QtCore)):
        """Studio's 3-D viewer with surfaces instead of dots, the view that the agent asks for, and a scale.

        Left drag turns, Shift + drag or the middle button moves, the wheel zooms at the mouse, a double click shows everything,
        a click marks a point. R: from the front above, F: walk through, W: mesh lines, + - 0: zoom, 1 to 7: the standard views."""

        kind = KIND
        COPIES = ("picture", "light", "value")
        CONTEXT_MENU_EXEC = False                                          # the window shows the menu
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        cube_kept = QtCore.Signal(bool)                                    # the person wants the cube always there, or hidden

        file_name = "view3d.png"
        scene = fitted = None                                              # what is shown; the content to whose size "fit" belongs
        mode, serial = "fit", 0
        mark = cursor = None                                               # what the person has clicked; what is under the mouse
        _press = _before = _asked = None
        _roll = 0.0                                                        # the picture turned in its own plane, degrees clockwise
        _index = None                                                      # what is seen at every pixel of the last picture ...
        _drawn = _shown = 1.0                                              # ... its pixels per window pixel; those of the picture itself
        _fine, _untouched = False, True
        _level = _first = 0                                                # how to draw while the mouse moves, and at its start
        _one = 1.0                                                         # Studio's zoom that a person calls 1: everything fits
        _below = 38                                                        # where the buttons at the top end
        _bar = False                                                       # room for a colour scale on the right

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setMinimumSize(160, 120)
            self.setMouseTracking(True)
            self._yaw, self._pitch = VIEWS["oblique"][0], -VIEWS["oblique"][1]
            self._fine_timer = QtCore.QTimer(self)
            self._fine_timer.setSingleShot(True)
            self._fine_timer.setInterval(130)
            self._fine_timer.timeout.connect(self._refine)
            self._cube = CUBE(self)                                        # from where we look, at the top on the right
            self._cube.look.connect(self.look)
            self._cube.turn.connect(self._turn)
            self._cube.home.connect(self.reset_view)
            self._cube.rolled.connect(self._roll_by)
            self._cube.keep.connect(lambda: self.cube_kept.emit(self._cube.hides))
            self._nook = NOOK(self, self._cube, self._cube.sign, lambda: self._cube._press is not None)
            self._aside = (0, 0, 0, 0)                                     # what may come out over the pane: left, top, right, bottom

        # -- the cube in its corner ------------------------------------------------------ #
        def set_cube(self, corner, hides, aside=(0, 0, 0, 0)):
            """*corner*: "top_right", "top_left", "bottom_right" or "bottom_left". *hides*: it comes when the mouse is there.
            *aside*: pixels at the left, top, right and bottom that other things of the window need for a while."""
            self._aside = tuple(aside)
            self._cube.corner, self._cube.hides = corner, hides
            self._nook.choose(corner, hides)
            self._lay_cube()
            self._cube.update()
            self.update()                                                  # the colour scale is below the cube, or in the middle

        def _lay_cube(self):
            strip = 6 + 26 * len(self.tool_actions()) + 10
            self._cube.fit_into(self.width(), self.height())
            left, top, right, bottom = self._aside
            corner = self._nook.corner
            if corner.startswith("bottom"):
                bottom = max(bottom, 88)                                   # above the axes, the scale and the words for the mouse
            if corner == "bottom_right" and self._scaled():
                right += 74                                                # beside the colour scale
            if corner == "top_left":
                top = max(top, 26)                                         # below the sign of a pinned window
            self._nook.lay((left + 4, top + 4, self.width() - right - 4, self.height() - bottom - 4),
                           self.width() >= strip + self._cube.width() and self.height() >= 200)

        def _scaled(self):
            """Is there a colour scale at the right?"""
            return bool(self.scene is not None and self.scene.scale and self.width() >= 340 and self.height() >= 200)

        # -- actions ------------------------------------------------------------------- #
        def _build_actions(self):
            super()._build_actions()
            self.actions["wireframe"].setText(tr("Mesh lines") + "\tW")
            self.actions["first_person"].setText(tr("Walk through") + "\tF")
            for name in ("wireframe", "first_person"):
                self.actions[name].setToolTip(self.actions[name].text().replace("\t", " (") + ")")

            def make(name, text, tip, picture, run, *keys):
                action = QtGui.QAction(tr(text), self)
                action.setToolTip(tr(tip) + (" (%s)" % keys[0] if keys else ""))
                if picture:
                    action.setIcon(icon(QtGui, QtCore, picture))
                action.setShortcuts([QtGui.QKeySequence(k) for k in keys if len(k) > 1])
                action.triggered.connect(lambda _checked=False: run())
                self.addAction(action)
                self.actions[name] = action
                return action
            make("fit", "Fit to window", "Fit to window", "fit", self.fit, "Ctrl+0")
            make("zoom_in", "Zoom in", "Zoom this window in", "zin", lambda: self.zoom(1.25), "Ctrl+=", "Ctrl++")
            make("zoom_out", "Zoom out", "Zoom this window out", "zout", lambda: self.zoom(0.8), "Ctrl+-")
            make("copy", "Copy as seen in the window", "Copy as seen in the window", "copy", lambda: self.said.emit(self.copy()), "Ctrl+C")
            make("copy_light", "Copy in light colours", "Copy in light colours", None, lambda: self.said.emit(self.copy("light")))
            make("copy_value", "Copy position", "Copy position", None, self._copy_position)
            make("save", "Save as seen in the window…", "Save as seen in the window…", "save", self.save_dialog, "Ctrl+S")
            views = QtWidgets.QMenu(self)
            for number, (word, text) in enumerate(_BUTTONS.items(), 1):
                make(word, text, text, None, lambda w=word: self.look(*VIEWS[w]), str(number)).setCheckable(True)
                views.addAction(self.actions[word])
            self.actions["views"] = QtGui.QAction(tr("Look from"), self)
            self.actions["views"].setMenu(views)
            around = QtWidgets.QMenu(self)
            for word, text in (("view", "Middle of what is seen"), ("object", "Middle of the object"), ("mark", "The marked point"),
                               ("origin", "Origin (0, 0, 0)")):
                make("about_" + word, text, text, None, lambda w=word: self.set_about(w)).setCheckable(True)
                around.addAction(self.actions["about_" + word])
            self.actions["about"] = QtGui.QAction(tr("Centre of rotation"), self)
            self.actions["about"].setMenu(around)

        def tool_actions(self):
            return [self.actions[k] for k in ("fit", "zoom_in", "zoom_out", "copy", "save")]

        def menu_actions(self):
            self._sync_actions()
            return [self.actions[k] if k else None for k in (
                "fit", "zoom_in", "zoom_out", "views", "about", None, "wireframe", "first_person", None, "copy", "copy_light", "copy_value", None, "save")]

        # -- content ------------------------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            meta, old = check(item)[0], self.scene
            alike, stay = _alike(old.meta, meta) if keep and old is not None else (False, False)
            if stay and old.what == "height" and meta.get("auto") and old.stretch != meta["exaggerate"]:
                scene = Scene(item, old.stretch)                           # steps of a height map: the same exaggeration
            else:
                scene = scene_of(item)
            middle = None if old is None else old.data(self._center)
            self.scene, self.serial = scene, serial
            self._lay_cube()                                               # with or without a colour scale
            self._P, self._F, self._edges = scene.P, scene.F, scene.F      # Studio's keys ask only how many and whether there is a mesh
            larger, self._radius = scene.radius / self._radius, scene.radius
            self._index, self._first, self.cursor = None, 0, None
            asked, before, self._asked = meta.get("view"), self._asked, meta.get("view")
            if stay:
                self._center = scene.place(middle)
                self._zoom, self._one = self._zoom * larger, self._one * larger      # the same number of pixels per unit
                self._set_middle()
                self.mark, self._before = (None if v is None else scene.again(v) for v in (self.mark, self._before))
            else:
                self.fitted, self.mark, self.mode, self._fp = scene, None, "fit", False
                self._bar = bool(scene.scale)                              # a step without a colour scale must not move the others
                if not alike:
                    self._yaw, self._pitch = VIEWS["oblique"][0], -VIEWS["oblique"][1]
                self._fit()
            if asked and not (stay and before == asked):                   # the same words again do not undo what the person has turned
                self.look(asked.get("yaw"), asked.get("pitch"), asked.get("roll"))
            self._changed()

        def describe(self):
            """Facts for the list of windows. "data" is one line about all of it; there is no "size", which would be pixels."""
            if self.scene is None:
                return {}
            m = self.scene.meta

            def short(values, apart=False):
                n = _digits(values, 6) if apart else 6
                return [float("%.*g" % (n, v)) for v in values]
            if m["what"] == "height":
                out = {"content": "depth map" if m.get("down") else "height map", "samples": [m["shape"][1], m["shape"][0]],
                       "heights": short(m["heights"], True), "exaggerated": float("%.6g" % self.scene.stretch),
                       **({"origin": "lower"} if m.get("rows_up") else {})}
            else:
                out = {"content": m["what"], "points": m["points"]}
                if m["what"] == "mesh":
                    out["triangles"] = m["triangles"]
            out.update(extent=short(m["size"]), up=m["up"])
            if m["unit"]:
                out["unit"] = m["unit"]
            out["colour"] = {"given": "as given", "groups": "%d groups" % m.get("groups", 0), "values": "values",
                             "height": "height"}.get(m["colour"], "one colour")
            if self.scene.scale:
                out["scale"] = short(sorted(self.scene.scale[1:3]), True)
            if m.get("left_out"):
                out["left_out"] = m["left_out"]
            if m.get("volume"):
                out.update(volume=m["volume"], level=float("%.6g" % m["level"]))
            text, note = _told(m)
            if out.get("exaggerated", 1.0) != 1.0:                         # may be that of the step before, so only the window knows it
                text += ", heights drawn x %g" % out["exaggerated"]
            return {"data": text, **out, **({"note": note} if note else {})}

        @property
        def sort(self):
            """The type that Fullseye's operations have for :meth:`data`."""
            return None if self.scene is None else {"height": "depth"}.get(self.scene.what, self.scene.what)

        def data(self):
            if self.scene is None:
                return []
            data = unpack(self.scene.item)
            return list(data) if isinstance(data, tuple) else [data]

        def marked(self):
            if self.mark is None:
                return None
            return {"point": [float(v) for v in self.mark["at"]],
                    **{k: self.mark[k] for k in ("value", "column", "row") if k in self.mark}}

        def mark_words(self):
            """The marked place for the person: only digits that the content really has."""
            return ["%.15g" % v for v in self._short_place(self.mark["at"])]

        def _short_place(self, at):
            half = [0.5 * v for v in self.scene.meta["size"]]
            return [_shortest(v, 2.0 ** -23 * max(h, 1e-300)) for v, h in zip(at, half)]

        def release(self):
            for timer in (self._fine_timer, self._wheel_timer, self._move_timer):
                timer.stop()
            self.scene = self.fitted = self._index = self._frame = None
            self._P, self._F, self._edges = np.zeros((0, 3)), None, None
            _LAST.clear()

        # -- view ---------------------------------------------------------------------- #
        def _room(self):
            """What stays free on the left, at the top, on the right and at the bottom: for buttons, colours and scale."""
            if self.width() < 300 or self.height() < 200:
                return 6, 6, 6, 24 if self.height() > 160 else 6
            return 14, self._below, 74 if self._bar and self.width() >= 340 else 14, 48

        def _pixels(self):
            """Window pixels for one unit of the scene."""
            return 0.45 * max(min(self.width(), self.height()), 1) * self._zoom / self._radius

        def _set_pixels(self, pixels):
            self._zoom = pixels * self._radius / (0.45 * max(min(self.width(), self.height()), 1))
            self._set_middle()

        def _set_middle(self):
            left, top, right, bottom = self._room()
            self._pan = [0.5 * (left - right), 0.5 * (top - bottom)]

        def _whole(self):
            """``(pixels per unit, middle)`` for everything, from where we look now."""
            hull = self.scene.hull if self.fitted is self.scene else self.scene.place(self.fitted.data(self.fitted.hull))
            return self.scene.fit(self._yaw, self._pitch, self.width(), self.height(), self._room(), hull, self._roll)

        def _fit(self, most=math.inf):
            pixels, self._center = self._whole()
            self._set_pixels(min(pixels, most))
            self._one = self._zoom

        def fit(self):
            """Everything in the window, from where we look now."""
            if self.scene is not None:
                self._leave_walk()
                self.fitted, self.mode, self._bar = self.scene, "fit", bool(self.scene.scale)
                self._fit()
                self._changed()

        def reset_view(self):
            self._roll = 0.0
            self._yaw, self._pitch = VIEWS["oblique"][0], -VIEWS["oblique"][1]
            self.fit()

        def look(self, yaw=None, pitch=None, roll=0.0):
            """Look from there. After zooming, what is in the middle and the size stay."""
            if self.scene is None:
                return
            self._leave_walk()
            old = self._axes()
            self._yaw, self._roll = self._yaw if yaw is None else yaw % 360.0, roll or 0.0     # a view that is asked for is upright
            self._pitch = self._pitch if pitch is None else -pitch
            self._keep_about(old)
            if self.mode == "fit":
                self._fit()
            self._changed()

        def zoom(self, factor, at=None):
            """Larger or smaller; *at* is the place in the window that stays where it is (the mouse), else the middle."""
            if self.scene is None or self._fp:
                return
            old, whole = self._pixels(), self._whole()[0]
            new = min(max(old * factor, 0.05 * whole), 2000.0 * whole)
            if at is not None:
                R = turned(self._yaw, self._pitch, self._roll)
                dx, dy = at.x() - 0.5 * self.width() - self._pan[0], at.y() - 0.5 * self.height() - self._pan[1]
                self._center = self._center + (R[0] * dx + R[1] * dy) * (1.0 / old - 1.0 / new)
            self._set_pixels(new)
            self.mode = "free"
            self._changed()

        def view(self):
            if self.scene is None:
                return {}
            yaw, pitch = (self._fp_yaw, -self._fp_pitch) if self._fp else (self._yaw, -self._pitch)
            roll = 0.0 if self._fp else self._roll
            out = {"mode": "walk" if self._fp else self.mode, "view": "%g,%g,%g" % (round(yaw, 1), round(pitch, 1), roll) if roll else view_word(yaw, pitch),
                   **({"roll": roll} if roll else {}), "yaw": round(yaw, 1) % 360.0,
                   "pitch": round(pitch, 1) + 0.0,
                   "at": [_shortest(v, 2e-6 * self._radius) for v in self.scene.data(self._eye if self._fp else self._center)]}
            if self._about is not None:
                out["pivot"] = self._about if isinstance(self._about, str) else ",".join("%.15g" % v for v in self._about)
            if not self._fp:
                out["zoom"] = float("%.3g" % (self._zoom / self._one))
            return {k: v for k, v in out.items() if v is not None}

        def set_view(self, zoom=None, at=None, area=None, view=None, yaw=None, pitch=None, pivot=None):
            if self.scene is None:
                raise ValueError("the window is empty")
            view, roll = upright(view)
            y, p = direction(view, yaw, pitch)
            factor = None if zoom is None else _factor(zoom)
            if area is not None:
                raise ValueError("area is for pictures; in 3-D use at=(x, y, z) and zoom")
            if at is not None:
                try:
                    at = [float(v) for v in (at.replace(",", " ").split() if isinstance(at, str) else at)]
                except (TypeError, ValueError):
                    at = []
                height = self.scene.what == "height"
                if len(at) == 2 and height:                                # a place on a height map: its height is known
                    at.append(self.scene.height_at(*at))
                if len(at) != 3 or not all(map(math.isfinite, at)):
                    raise ValueError("at is a point x, y%s z in the numbers of the data" % (" or x, y," if height else ","))
            if pivot is not None:
                self.set_about(pivot)
            if y is not None or p is not None:
                self.look(y, p, roll)
            if factor is not None or at is not None:
                self._leave_walk()
            if factor == "fit":
                self.fit()
            elif isinstance(factor, tuple):
                self.zoom(factor[0])
            elif factor is not None or at is not None and self.mode == "fit":
                self._set_pixels(self._whole()[0])
                self._one, self._zoom = self._zoom, self._zoom * min(max(factor or 3.0, 0.05), 2000.0)
                self.mode = "free"
            if at is not None:
                self.mode, self._center = "free", self.scene.place(at)
            self._changed()

        # -- the point around which it turns --------------------------------------------- #
        _about = None                                                      # None: what is seen in the middle; else object, origin or x, y, z

        def _axes(self):
            return turned(self._yaw, self._pitch, self._roll)

        def about(self):
            """The chosen point in the scene, or None for the middle of what is seen."""
            if self._about is None or self.scene is None:
                return None
            if self._about == "object":
                return 0.5 * (np.min(self.scene.hull, 0) + np.max(self.scene.hull, 0))
            return np.asarray(self.scene.place([0.0, 0.0, 0.0] if self._about == "origin" else self._about), float)

        def set_about(self, pivot):
            """Turn around "view" (the middle of what is seen), "object", "origin", "mark" or x, y, z. The picture does not jump."""
            word = str(pivot).strip().lower() if isinstance(pivot, str) else pivot
            if word == "mark":
                if self.mark is None:
                    raise ValueError("no point is marked: a click on the object marks one")
                word = [float(v) for v in self.mark["at"]]
            elif isinstance(word, str) and word not in ("view", "object", "origin"):
                try:
                    word = [float(v) for v in word.strip("()[]").replace(",", " ").split()]
                except ValueError:
                    word = ()
            if word is not None and not isinstance(word, str) and (len(word) != 3 or not all(math.isfinite(v) for v in word)):
                raise ValueError("pivot is view, object, origin, mark or a point x, y, z in the numbers of the data")
            self._about = None if word in (None, "view") else word if isinstance(word, str) else [float(v) for v in word]
            self._changed()

        def _keep_about(self, old):
            """After a turn from the axes *old*: the chosen point stays where it is in the window."""
            q = self.about()
            if q is not None:
                self._center = q - self._axes().T @ (old @ (q - np.asarray(self._center, float)))
                self.mode = "free"

        def _leave_walk(self):
            if self._fp:
                self.toggle_first_person()

        def _pivot(self):
            """From now on turn around what is seen in the middle of the window (the picture does not change by this)."""
            hit = self._under(0.5 * self.width() + self._pan[0], 0.5 * self.height() + self._pan[1])
            if hit is not None and not self._fp:
                away = turned(self._yaw, self._pitch)[2]
                self._center = self._center + away * float((hit["scene"] - self._center) @ away)

        def _changed(self):
            self._repaint()
            self.view_changed.emit()

        # -- drawing ------------------------------------------------------------------- #
        def camera(self):
            if self._fp:
                return Camera(self._fp_yaw, self._fp_pitch, self._center, self._radius, 1.0, (0.0, 0.0), self._eye, self._fp_fov)
            return Camera(self._yaw, self._pitch, self._center, self._radius, self._zoom, tuple(self._pan), roll=self._roll)

        def _moving(self):
            return self._drag is not None or self._wheeling or bool(self._fp_keys)

        def _turn(self, dx, dy):
            """The cube was dragged: turn by so many degrees."""
            if self.scene is not None:
                self._leave_walk()
                old = self._axes()
                dx, dy = unrolled(dx, dy, self._roll)
                self._yaw, self._pitch = (self._yaw + dx) % 360.0, min(max(self._pitch - dy, -90.0), 90.0)
                self._keep_about(old)
                if self.mode == "fit":
                    self._fit(most=self._pixels())
                self._changed()

        def _roll_by(self, degrees):
            """Turn the picture in its own plane, clockwise."""
            if self.scene is not None:
                self._leave_walk()
                old = self._axes()
                self._roll = (self._roll + degrees) % 360.0
                self._keep_about(old)
                if self.mode == "fit":
                    self._fit()
                self._changed()

        def _repaint(self):
            self._frame, self._fine = None, False
            if self.scene is not None:
                self._cube.show_view(self._fp_yaw if self._fp else self._yaw, -(self._fp_pitch if self._fp else self._pitch), 0.0 if self._fp else self._roll)
            if self.scene is not None:
                self._fine_timer.stop()
                self._say()
            self.update()

        def _refine(self):
            """At rest: the same picture once more with smooth edges."""
            if self.scene is not None and not self._moving():
                self._frame, self._fine = None, True
                self.update()

        def draw(self, ratio, smooth=1, budget=None, light=False):
            """``(picture, index image, its pixels per window pixel)``."""
            ground = (255, 255, 255) if light else ground_colour()
            w, h = max(1, round(self.width() * ratio)), max(1, round(self.height() * ratio))
            rgb, index = self.scene.draw(self.camera(), w * smooth, h * smooth, ratio * smooth, budget, self._wire, ground, sum(ground) > 380)
            if smooth == 2:                                                # four drawn pixels make one
                rgb = rgb.astype(np.uint16)
                rgb = rgb[:, ::2] + rgb[:, 1::2]
                rgb = ((rgb[::2] + rgb[1::2]) >> 2).astype(np.uint8)
            return rgb, index, ratio * smooth

        def frame_rgb(self):
            """Draw the present view -> (height, width, 3)."""
            self._shown = self.devicePixelRatioF()
            if self._moving():
                coarse, budget = _LEVELS[len(self._P if self._F is None else self._F) > 100_000][self._level]
                self._shown /= coarse
                if budget:
                    self.scene.few()                                       # made once: not part of the time of a picture
                start = time.perf_counter()
                rgb, self._index, self._drawn = self.draw(self._shown, 1, budget)
                if time.perf_counter() - start > _SLOW:
                    self._level = min(self._level + 1, 3)
                return rgb
            start = time.perf_counter()
            rgb, self._index, self._drawn = self.draw(self._shown, 2 if self._fine else 1)
            took = time.perf_counter() - start
            if not self._fine:
                self._level = self._first = int(took > _SLOW)
                if took < 0.4 and rgb.size < 18_000_000:
                    self._fine_timer.start()
            return rgb

        def _now(self):
            """Draw at once if the last picture is no longer right; also needed before asking what is at a place."""
            if self._frame is None:
                self._frame = image(self.frame_rgb(), self._shown)

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:                      # "with": a painter that an error leaves open would end the viewer
                p.fillRect(self.rect(), QtGui.QColor(studio_theme.colour("bg0")))
                if self.scene is None:
                    return
                self._paint(p)
            self.painted.emit(self.serial)

        def _paint(self, p):
            self._now()
            p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, self._shown < self.devicePixelRatioF())
            p.drawImage(QtCore.QRectF(self.rect()), self._frame)
            self._write(p)
            if (self._drag is not None and self._drag[0] == "orbit" or self._cube._press is not None) and not self._fp:
                about = self.about()
                x, y, _, _ = self.camera().project(np.asarray(self._center if about is None else about, float)[None], self.width(), self.height())
                spot, accent = QtCore.QPointF(float(x[0]), float(y[0])), QtGui.QColor(studio_theme.colour("annot"))
                p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 170), 4.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(spot, 9, 9)
                p.setPen(QtGui.QPen(accent, 2.0))
                p.drawEllipse(spot, 9, 9)
                p.setBrush(accent)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(spot, 2.6, 2.6)
            if not self.tidy and (self._fp or self._untouched and self.underMouse()):
                self._hint(p)

        def _draw_origin(self, p):
            """The axes at the place where 0, 0, 0 really is, when that is the centre of rotation."""
            zero = self.scene.data(np.zeros(3))
            long = 0.18 * self._radius
            ends = [self.about()]
            for i in range(3):
                step = np.array(self.scene.data(np.zeros(3)), float)
                step[i] += 1.0
                way = np.asarray(self.scene.place(step), float) - np.asarray(self.scene.place(zero), float)
                ends.append(ends[0] + way / max(float(np.linalg.norm(way)), 1e-12) * long)
            x, y, _, _ = self.camera().project(np.array(ends, float), self.width(), self.height())
            for i, (colour, name) in enumerate((("#e06c5a", "x"), ("#7fbf6a", "y"), ("#6aa5e8", "z")), 1):
                p.setPen(QtGui.QPen(QtGui.QColor(colour), 2.0))
                p.drawLine(QtCore.QPointF(x[0], y[0]), QtCore.QPointF(x[i], y[i]))
                p.drawText(QtCore.QPointF(x[i] + 3, y[i] - 3), name)

        def _write(self, p, light=False):
            """Axes, scale, colour scale and the mark, as far as they are not hidden. They are also part of a copied picture."""
            w, h, m, cam, seen = self.width(), self.height(), self.scene.meta, self.camera(), self.overlays()
            ink = QtGui.QColor("#23272e" if light else studio_theme.colour("text"))
            ground = QtGui.QColor("#ffffff" if light else studio_theme.colour("bg0"))
            metrics = QtGui.QFontMetrics(p.font())
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

            def text(x, y, words, colour=ink):
                write(p, x, y, words, colour, ground)

            def lines(pen, *ends):
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawLines([QtCore.QLineF(*e) for e in ends])
            R = cam.turn()
            left = 10.0
            if h > 160:
                left = 84.0                                                # the place of the axes stays free: nothing moves when they are hidden
            if seen.get("axes") and h > 160:                               # the axes of the data
                axes = self.scene.axes / np.linalg.norm(self.scene.axes, axis=0)
                x0, y0, arm, named = 40.0, h - 42.0, 22.0, []
                for i in sorted(range(3), key=lambda k: -float(R[2] @ axes[:, k])):
                    dx, dy = float(R[0] @ axes[:, i]) * arm, float(R[1] @ axes[:, i]) * arm
                    colour, far = QtGui.QColor(("#e5484d", "#30a46c", "#3e8bff")[i]), math.hypot(dx, dy)
                    lines(QtGui.QPen(ground, 4.5), (x0, y0, x0 + dx, y0 + dy))
                    lines(QtGui.QPen(colour, 2.2), (x0, y0, x0 + dx, y0 + dy))
                    if far > 5:
                        x, y = x0 + dx * (far + 8) / far, y0 + dy * (far + 8) / far
                        x += 11 * any(math.dist((x, y), v) < 10 for v in named)
                        named.append((x, y))
                        text(x - 0.5 * metrics.horizontalAdvance("xyz"[i]), y + 0.3 * metrics.height(), "xyz"[i], colour)
            if seen.get("scale"):                                         # how long is that?
                pixels, unit = self._pixels(), m.get("unit_xy", m["unit"])
                length = _nice(min(140.0, 0.3 * w) / pixels)
                right, y0 = left + length * pixels, h - 14.0
                bar = ((left, y0, right, y0), (left, y0 - 4, left, y0 + 4), (right, y0 - 4, right, y0 + 4))
                lines(QtGui.QPen(ground, 5), *bar)
                lines(QtGui.QPen(ink, 1.6), *bar)
                words = _number(length) + (" " + unit if unit else "")
                if m["what"] == "height" and self.scene.stretch != 1.0:
                    words += "   ·   " + tr("heights × %s") % _number(self.scene.stretch)
                text(left, y0 - 8, words)
            if seen.get("colours"):                                       # what the colours mean
                name, low, high, unit, beyond = self.scene.scale
                over = self._nook.fits and self._nook.corner == "top_right"      # also while the cube hides: nothing moves when it comes
                top = self._cube.geometry().bottom() + 32.0 if over else 0.0
                tall = min(220.0, 0.45 * h, h - top - 40.0)
                x0, y0 = w - 24.0, max(0.5 * (h - tall), top)
                ramp, colours = QtGui.QLinearGradient(0, y0 + tall, 0, y0), self.scene.ramp()
                for i in range(0, 256, 15):
                    ramp.setColorAt(i / 255.0, QtGui.QColor(*map(int, colours[i])))
                p.fillRect(QtCore.QRectF(x0, y0, 11, tall), ramp)
                p.setPen(QtGui.QPen(ink, 1))
                p.drawRect(QtCore.QRectF(x0, y0, 11, tall))
                less, more = ("≤ ", "≥ ") if low < high else ("≥ ", "≤ ")
                for i in range(5):
                    y = y0 + tall * (1 - i / 4)
                    words = (less if i == 0 and beyond[0] else more if i == 4 and beyond[1] else "") + _between(low + (high - low) * i / 4, low, high)
                    p.setPen(QtGui.QPen(ink, 1))
                    p.drawLine(QtCore.QLineF(x0 - 3, y, x0, y))
                    text(x0 - 7 - metrics.horizontalAdvance(words), y + 0.3 * metrics.height(), words)
                words = " ".join(v for v in (name, "[%s]" % unit if unit else "") if v)
                text(w - 13 - metrics.horizontalAdvance(words), y0 - 12, words)
            if seen.get("mark"):
                self._cross(p)
            if seen.get("axes") and self._about == "origin" and not self._fp:
                self._draw_origin(p)

        def present(self):
            if self.scene is None:
                return ()
            return [name for name, there in (("mark", self.mark is not None), ("axes", self.height() > 160 or self._about == "origin" and not self._fp),
                                             ("scale", not self._fp), ("colours", self._scaled())) if there]

        def _cross(self, p):
            """The point that the person has marked."""
            x, y, _, ok = self.camera().project(np.asarray(self.mark["scene"])[None], self.width(), self.height())
            if ok is not None and not ok[0]:
                return
            x, y = float(x[0]), float(y[0])
            p.setPen(QtGui.QPen(QtGui.QColor(studio_theme.colour("annot")), 2))
            p.drawLines([QtCore.QLineF(x - 9, y, x - 3, y), QtCore.QLineF(x + 3, y, x + 9, y), QtCore.QLineF(x, y - 9, x, y - 3),
                         QtCore.QLineF(x, y + 3, x, y + 9)])

        def _hint(self, p):
            words = tr("W A S D: walk · Q E: down, up · drag: look around · wheel: speed · F: back" if self._fp else
                       "drag: turn · Shift + drag: move · wheel: zoom · double click: everything")
            metrics, parts, room = QtGui.QFontMetrics(p.font()), words.split(" · "), self.width() - 94    # right of the axes, two lines at most
            half = (len(parts) + 1) // 2
            rows = [words] if metrics.horizontalAdvance(words) <= room else [" · ".join(parts[:half]), " · ".join(parts[half:])]
            wide = max(map(metrics.horizontalAdvance, rows))
            if wide <= room and self.height() > 200:
                left = max(86.0, 0.5 * (self.width() - wide))
                for i, row in enumerate(reversed(rows)):
                    write(p, left, self.height() - 58.0 - i * metrics.lineSpacing(), row, studio_theme.colour("muted"), studio_theme.colour("bg0"))

        def _say(self):
            """The line at the bottom of the window: what is shown, how large it is, from where, what is under the mouse."""
            m, v = self.scene.meta, self.view()
            if m["what"] == "height":
                parts = ["%d × %d" % (m["shape"][1], m["shape"][0]) + (" (1/%d)" % m["every"] if m["every"] > 1 else "")]
            elif m["what"] == "mesh":
                parts = [tr("%s triangles") % _count(m["triangles"])]
            elif m.get("of"):
                parts = [tr("%s of %s points") % (_count(m["points"]), _count(m["of"]))]
            else:
                parts = [tr("%s points") % _count(m["points"])]
            if m.get("unit_xy") != "px":
                parts.append(" × ".join(map(_number, m["size"])) + (" " + m["unit"] if m["unit"] else ""))
            parts.append(tr(_BUTTONS[v["view"]]) if v["view"] in VIEWS else "%.0f°, %.0f°" % (v["yaw"], v["pitch"]) + (", ↻ %.0f°" % v["roll"] if "roll" in v else ""))
            if v["mode"] == "free":
                parts.append("%.4g %%" % (100 * v["zoom"]))
            if m.get("left_out"):
                parts.append(tr("%s left out (no number)") % _count(m["left_out"]))
            if self.cursor is not None:
                parts.append(self._where(self.cursor))
            self.status.emit("   ·   ".join(parts))
            for word in VIEWS:
                self.actions[word].setChecked(word == v["view"])
            chosen = "view" if self._about is None else self._about if isinstance(self._about, str) else "mark"
            for word in ("view", "object", "mark", "origin"):
                self.actions["about_" + word].setChecked(word == chosen)
            self.actions["about_mark"].setEnabled(self.mark is not None or chosen == "mark")

        def _where(self, hit):
            m = self.scene.meta
            step = max(m["size"]) / 2000 or 1.0                            # as many digits as can be seen
            words = ", ".join("%s=%.*f" % (n, min(max(0, -math.floor(math.log10(step))), 9), v) for n, v in zip("xyz", hit["at"]))
            if m["unit"] and m.get("unit_xy") != "px":
                words += " " + m["unit"]
            return words + (": " + self._value_words(hit["value"]) if "value" in hit else "")

        def _value_words(self, value, least=5):
            """A value with as many digits as tell it from its neighbours on the colour scale; whole numbers complete."""
            return "%d" % value if isinstance(value, int) else "%.*g" % (_digits(self.scene.meta.get("limits") or (value, value), least), value)

        # -- mouse and keys ------------------------------------------------------------ #
        def _under(self, x, y):
            """What is seen at a place of the window (see :meth:`Scene.under`)."""
            if self._index is None or self.scene is None:
                return None
            (h, w), k = self._index.shape, self._drawn
            return self.scene.under(self._index, self.camera(), w, h, k, float(x * k), float(y * k))

        canvas = property(lambda self: self)                               # the window asks its drawing area for the place of a right click

        def viewport(self):
            return self

        def point_at(self, position):
            """Remember what is under a position in the window."""
            self.cursor = self._under(*_middle(self, _finer(position, self._down), laid=True, short=0))
            if self.scene is not None:
                self._say()

        _down = None                                                       # where a button went down

        def mousePressEvent(self, e):
            self._down = e.position()
            super().mousePressEvent(e)
            self._level = self._first
            self._press = e.position() if e.button() == Qt.MouseButton.LeftButton else None

        def mouseMoveEvent(self, e):
            if self._drag is None:
                self.point_at(e.position())
                return
            mode, last = self._drag
            here = e.position().toPoint()
            dx, dy = here.x() - last.x(), here.y() - last.y()
            if self.scene is None or not (dx or dy):
                return
            self._untouched, self.cursor = False, None
            if self._fp:
                super().mouseMoveEvent(e)
                return
            self._drag = (mode, here)
            if mode == "orbit":                                            # the thing follows the mouse, in both directions
                old = self._axes()
                dx, dy = unrolled(dx, dy, self._roll)
                self._yaw = (self._yaw + 0.5 * dx) % 360.0
                self._pitch = min(max(self._pitch - 0.5 * dy, -90.0), 90.0)
                self._keep_about(old)
                if self.mode == "fit":                                     # everything stays in the window
                    self._fit(most=self._pixels())
            else:
                R = turned(self._yaw, self._pitch, self._roll)
                self._center = self._center - (R[0] * dx + R[1] * dy) / self._pixels()
                self.mode = "free"
            self._changed()

        def mouseReleaseEvent(self, e):
            press, mode, self._press = self._press, self._drag and self._drag[0], None
            if press is not None and (e.position() - press).manhattanLength() <= 4 and not self._fp:
                self._drag = None                                          # a click marks a point, a click beside it removes the mark
                self._now()
                self._before, self.mark = self.mark, self._under(*_middle(self, e.position(), laid=True, short=0))
                self.update()
                self.view_changed.emit()
                return
            super().mouseReleaseEvent(e)
            if mode == "pan" and self.scene is not None:
                self._now()
                self._pivot()

        def mouseDoubleClickEvent(self, e):
            if not self._fp:
                self.mark, self._press = self._before, None                # the first click of a double click was no mark
                self.fit()
            e.accept()

        def wheelEvent(self, e):
            e.accept()
            step = e.angleDelta().y() or e.pixelDelta().y()
            if self._fp:
                super().wheelEvent(e)
            elif step and self.scene is not None:
                self._untouched, self._wheeling, self.cursor = False, True, None
                self._wheel_timer.start()
                self.zoom(1.25 ** max(-4.0, min(4.0, step / 120)), e.position())

        def _end_wheel(self):
            super()._end_wheel()
            if self.scene is not None:
                self._now()
                self._pivot()

        def leaveEvent(self, e):
            super().leaveEvent(e)
            if self.scene is not None:
                self.cursor = None
                self._say()
                self.update()

        def enterEvent(self, e):
            super().enterEvent(e)
            self.update()

        def keyPressEvent(self, e):
            key = e.text()
            if self._fp and e.key() == Qt.Key.Key_Escape:
                self._leave_walk()
            elif self._fp or key not in set("1234567+=-0") or not key:
                super().keyPressEvent(e)
                self.view_changed.emit()
            elif key == "0":
                self.fit()
            elif key in "+=-":
                self.zoom(0.8 if key == "-" else 1.25)
            else:
                self.look(*VIEWS[list(VIEWS)[int(key) - 1]])

        def resizeEvent(self, e):
            super().resizeEvent(e)
            self._lay_cube()
            if self.scene is not None:
                self._fit() if self.mode == "fit" else self._set_middle()
                self._say()

        # -- copy and save ------------------------------------------------------------- #
        def picture(self, scale=2.0, light=False):
            """What is seen, without buttons: *scale* times as sharp as the screen, in light colours for a slide or a report."""
            if self.scene is None:
                raise ValueError("the window is empty")
            ratio = self.devicePixelRatioF() * scale
            rgb, _, _ = self.draw(ratio, 2 if self.width() * self.height() * ratio * ratio < 6_000_000 else 1, light=light)
            out = image(rgb, ratio)
            with QtGui.QPainter(out) as p:
                p.setFont(self.font())
                self._write(p, light)
            out.setDevicePixelRatio(1.0)
            return out

        def copy(self, what=None):
            """Write the clipboard and return the note for the person. Only called when somebody asks for it."""
            what, data = what or "picture", QtCore.QMimeData()
            if what == "value":
                hit = self.cursor or self.mark
                if hit is None:
                    raise ValueError("no position: point at the object or click a point first")
                data.setText("x=%.15g y=%.15g z=%.15g" % tuple(self._short_place(hit["at"]))
                             + (" value=" + self._value_words(hit["value"], 7) if "value" in hit else ""))
            elif what in ("picture", "visible", "light"):
                out, space = self.picture(light=what == "light"), QtCore.QBuffer()
                data.setImageData(out)
                space.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                if out.save(space, "PNG", 80):
                    data.setData("image/png", space.data())
                    data.setData('application/x-qt-windows-mime;value="PNG"', space.data())
            else:
                raise ValueError("copy takes picture, light or value, not %r" % (what,))
            QtGui.QGuiApplication.clipboard().setMimeData(data)
            return tr("copied") if what == "value" else self.without(tr("copied"))

        def _copy_position(self):
            try:
                self.said.emit(self.copy("value"))
            except ValueError as exc:                                      # beside the object
                self.said.emit(str(exc))

        def save(self, path):
            """A picture of the view; with .ply, .obj, .stl ... the points or the mesh itself."""
            if self.scene is None:
                raise ValueError("the window is empty")
            from defs_io import atomic_write
            path = os.path.abspath(os.fspath(path))
            ext, what = os.path.splitext(path)[1].lower() or ".png", self.scene.what
            if ext in _DATA_FILES["mesh"] + _DATA_FILES["points"]:
                if ext not in _DATA_FILES[what]:
                    raise ValueError("%s cannot be written as %s; use %s" % (
                        {"points": "points", "mesh": "a mesh", "height": "a height map"}[what], ext, ", ".join(_DATA_FILES[what] + (".png",))))
                import mesh
                data = self.data()

                def write(temporary):
                    if ext == ".npy":
                        np.save(temporary, data[0])
                    elif what == "mesh":
                        mesh.write_mesh(temporary, data[0], data[1])
                    else:
                        rgb = self.scene.arrays.get("rgb")
                        mesh.write_points(temporary, data[0], colors=None if rgb is None else rgb / 255.0)
                atomic_write(path, write, suffix=ext)
                return
            if ext not in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"):
                raise ValueError("%s is not a format for saving: use .png, .jpg, .tif%s" % (ext, "".join(", " + v for v in _DATA_FILES[what])))
            out = self.picture()

            def write(temporary):
                quality = 95 if ext in (".jpg", ".jpeg", ".webp") else 80      # for PNG this is how hard it is packed, not how good it is
                if not out.save(temporary, None, quality):
                    raise OSError("could not write %s" % path)
            atomic_write(path, write, suffix=ext)

        def save_dialog(self):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            more = _DATA_FILES[self.scene.what] if self.scene is not None else ()
            dialog = QtWidgets.QFileDialog(self.window(), tr("Save as seen in the window…").rstrip("…"), self.file_name, ";;".join(
                ["PNG (*.png)", "JPEG (*.jpg *.jpeg)", "TIFF (*.tif *.tiff)"] + ["%s (*%s)" % (v[1:].upper(), v) for v in more]))
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("png")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.filterSelected.connect(lambda f: dialog.setDefaultSuffix(f.split("*.")[1].rstrip(")").split()[0]))
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        save_screenshot = save_dialog

        def _save_and_say(self, path):
            try:
                self.save(path)
            except Exception as exc:                                       # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(tr("not saved: %s") % (str(exc) or type(exc).__name__))
            else:
                self.said.emit(self.saved(tr("saved: %s") % os.path.basename(path), path))

        @staticmethod
        def thumbnail(item, width, height):
            """A small picture for the strip of results."""
            asked = item["meta"].get("view") or {}
            rgb = picture(item, 2 * width, 2 * height, yaw=asked.get("yaw"), pitch=asked.get("pitch"), ground=ground_colour())
            return image(rgb, 1.0).scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

    return Pane3D
