"""Rust versions of single functions, called from inside the Python functions / 関数の単位の Rust 経路。

Each ``try_*`` returns ``None``/``False`` when the caller must run its own Python code: no core, a core
without this kernel, ``FULLSEYE_KERNELS_BACKEND=python``, work that is too small to gain, or an input that
the kernel does not take (another type, not contiguous). The Python code stays the reference and keeps the
checks and the wording of the errors. Every decision is recorded in :func:`native_filters.native_routes`
under ``kernel:<name>``, also when another operator called the function.

``FULLSEYE_KERNELS_BACKEND``: ``auto`` (default), ``python``, or ``native`` (raise instead of falling back).
"""
from __future__ import annotations

import math
import os

import numpy as np

import native_filters
import native_gate

#: Least amount of work (the unit is in the comment) from which ``auto`` uses the kernel.
MIN_WORK = {
    "raster_mesh": 1,          # triangles
    "ball_flight": 2,          # steps
    "project_points": 1,       # points
    "undistort_points": 1,     # points
    "calibration_residuals": 1,  # observed points
    "label_shapes": 1,         # pixels
    "run_shapes": 1,           # runs
    "line_edges": 1,           # lines
    "stretch_bytes": 4096,     # values
    "paint_labels": 4096,      # pixels
    "picture": 64,             # pixels
    "thin_points": 1,          # points
    "lists": 16,               # values in the lists
}


#: Kernels that only ``FULLSEYE_KERNELS_BACKEND=native`` uses, with the reason / 明示した時だけ使う核。
#: Fits stop at the level of rounding; ``tests/fit_agreement.py`` says when their answers are the same.
ON_REQUEST = {
    # The core saves a quarter of the time only, and where the data allow two answers it can end in the other one.
    "fit_torus": "a torus that the points hold badly may end in another answer than the Python fit",
}


def asked_for(name: str) -> bool:
    """Whether a function of ``ON_REQUEST`` may use the kernels it shares with others / 明示された時だけ True。"""
    mode = os.environ.get("FULLSEYE_KERNELS_BACKEND", "auto").strip().lower()
    if mode in {"auto", "python"}:
        native_filters._record("kernel:" + name, "python",
                               ON_REQUEST[name] if mode == "auto" else "explicit Python backend")
        return False
    return True                                                  # an unknown word is refused by _kernel


def _kernel(name: str, work: int):
    """``(function, mode)``; the function is None when Python must run / 使う関数。無ければ Python。"""
    mode = os.environ.get("FULLSEYE_KERNELS_BACKEND", "auto").strip().lower()
    if mode not in {"auto", "python", "native"}:
        raise native_gate._configuration_error(
            ValueError("FULLSEYE_KERNELS_BACKEND must be 'auto', 'python', or 'native'"))
    label = "kernel:" + name
    if mode == "python":
        native_filters._record(label, "python", "explicit Python backend")
        return None, mode
    if mode == "auto" and name in ON_REQUEST:
        native_filters._record(label, "python", ON_REQUEST[name])
        return None, mode
    if mode == "auto" and work < MIN_WORK[name]:
        native_filters._record(label, "python", "too small to gain")
        return None, mode
    module, reason = (native_gate._load_native() if native_gate._native_candidate()
                      else (None, native_gate._unavailable_reason()))
    function = getattr(module, name, None)
    if function is None:
        if module is not None:
            reason = "this native core has no kernel %r" % name
        native_filters._record(label, "python", reason)
        if mode == "native":
            raise native_gate._configuration_error(
                RuntimeError("native kernel %s requested but %s" % (name, reason)))
    return function, mode


def _run(name: str, function, mode: str, *args, bits: bool = True):
    """``(used, result)``. A refusal of the kernel leads back to Python / 断られたら Python へ戻す。"""
    label = "kernel:" + name
    try:
        result = function(*args)
    except Exception as error:  # noqa: BLE001 - the reason is recorded / 理由は記録に残す
        native_filters._record(label, "python", "kernel refused; %s: %s" % (type(error).__name__, error))
        if mode == "native":
            raise RuntimeError("native kernel %s failed: %s" % (name, error)) from error
        return False, None
    native_filters._record(label, "native",
                           "same bits as the Python loop" if bits else "within 2.3e-10 of the Python loop")
    return True, result


def try_raster_mesh(faces, u, v, depth, face_normals, zbuf, silhouette, normals, face, bary) -> bool:
    """Draw the triangles into the given pictures; False = nothing usable was done / 描けたら True。

    The kernel writes only what the Python loop writes, so a run that ended half way does no harm to a
    following Python run.
    """
    function, mode = _kernel("raster_mesh", int(np.shape(faces)[0]))
    if function is None:
        return False
    return _run("raster_mesh", function, mode, np.ascontiguousarray(faces), np.ascontiguousarray(u),
                np.ascontiguousarray(v), np.ascontiguousarray(depth), np.ascontiguousarray(face_normals),
                zbuf, silhouette, normals, face, bary)[0]


def try_ball_flight(p, v, w, bp, h, steps, *, thrust=None, path=True):
    """Runge-Kutta steps of ``ballistics``: ``(P, V, W)`` of every step, with ``path=False`` the last state.

    None = run the Python loop: also for a division by zero or a result that is not finite, where Python
    raises or returns what it always did. ``w`` is None for a flight without spin (``thrust_ode``).
    """
    function, mode = _kernel("ball_flight", steps)
    if function is None:
        return None
    try:
        decay = float(bp["spin_decay"]) if w is not None else 0.0
        drag = bp["cd"]
        ball = (float(bp["radius"]) if w is not None or isinstance(drag, str) else 0.0, float(bp["mass"]),
                float(bp["area"]), float(bp["rho"]), float(bp["g"]),
                None if isinstance(drag, str) else float(drag),
                None if w is None or bp["cl"] is None else float(bp["cl"]),
                float(bp["cl_scale"]) if w is not None and "cl_scale" in bp else None,
                math.exp(-decay * h) if decay > 0.0 else None,
                None if thrust is None else [float(x) for x in thrust])
        state = [float(x) for x in (*p, *v, *(w if w is not None else (0.0, 0.0, 0.0)))]
        h = float(h)
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        native_filters._record("kernel:ball_flight", "python", "unusual input: %r" % (error,))
        return None
    out = None
    if path:
        out = (np.empty((steps + 1, 3)), np.empty((steps + 1, 3)), None if w is None else np.empty((steps + 1, 3)))
    used, end = _run("ball_flight", function, mode, ball, state, h, steps, out,
                     bits=ball[5] is not None)
    if not used:
        return None
    return out if path else (np.asarray(end[:3]), np.asarray(end[3:6]), np.asarray(end[6:]))


def try_project_points(Xc, intr, dist, jac):
    """``calib_lm._proj``: ``uv`` or ``(uv, J_intr, J_dist, J_X)``, None = run the Python code."""
    function, mode = _kernel("project_points", len(Xc))
    if function is None:
        return None
    n, m = len(Xc), len(intr)
    points = np.ascontiguousarray(Xc)
    uv = np.empty((n, 2))
    jacobians = (np.empty((n, 2, m)), np.empty((n, 2, 5)), np.empty((n, 2, 3))) if jac else None
    used, _ = _run("project_points", function, mode, (*intr, 0.0)[:5], tuple(dist), points, uv, jacobians,
                   bits=False)
    if not used:
        return None
    return (uv, *jacobians) if jac else uv


def try_undistort_points(xd, yd, dist, iterations):
    """``calib_lm._undistort_norm``: ``(x, y)``, None = run the Python code."""
    function, mode = _kernel("undistort_points", getattr(xd, "size", 0))
    if function is None:
        return None
    if not (isinstance(xd, np.ndarray) and isinstance(yd, np.ndarray) and xd.shape == yd.shape):
        native_filters._record("kernel:undistort_points", "python", "unusual input")
        return None
    x, y = np.empty(xd.shape), np.empty(xd.shape)
    used, _ = _run("undistort_points", function, mode, tuple(dist), iterations, xd.ravel(), yd.ravel(),
                   x.reshape(-1), y.reshape(-1), bits=False)
    return (x, y) if used else None


def try_calibration_residuals(problem, want_jac):
    """``calib_lm._Problem.residual_jac``: ``r`` or ``(r, J)``, None = run the Python code."""
    n = len(problem.obj3)
    rows = 2 * n * problem.ncam * len(problem.poses)
    function, mode = _kernel("calibration_residuals", rows // 2)
    if function is None:
        return None

    def pose(p):
        return np.asarray(p[0], np.float64).reshape(-1).tolist(), np.asarray(p[1], np.float64).tolist()

    r = np.empty(rows)
    J = np.empty((rows, problem.n_params())) if want_jac else None
    # "auto": a trial step that puts the board behind a camera is refused, and Python raises its ValueError.
    used, _ = _run(
        "calibration_residuals", function, "auto", np.ascontiguousarray(problem.obj3),
        np.concatenate([np.asarray(v, np.float64).reshape(-1) for views in problem.views for v in views]),
        [((*np.asarray(intr, np.float64).tolist(), 0.0)[:5], np.asarray(dist, np.float64).tolist())
         for intr, dist in problem.cams],
        [pose(p) for p in problem.poses], None if problem.rel is None else pose(problem.rel),
        list(problem.free_dist), bool(problem.fix_intr), r, J, bits=False)
    if not used:
        return None
    return (r, J) if want_jac else r


def try_label_shapes(labels, highest, chosen=None):
    """Shapes of the regions of an int32 label image: two arrays, a row per region that is there, in the order of the labels.

    Integers: number, bbox_r0, bbox_c0, bbox_r1, bbox_c1, area, holes, parts, hull pixels. Reals: row, col, moments per pixel (columns,
    rows, mixed), perimeter, major, minor, angle, eccentricity. ``chosen``: only these labels. None = run the Python code.
    """
    function, mode = _kernel("label_shapes", labels.size)
    if function is None:
        return None
    wanted = None
    if chosen is not None:
        wanted = np.zeros(highest + 1, bool)
        wanted[list(chosen)] = True
    used, table = _run("label_shapes", function, mode, np.ascontiguousarray(labels), int(highest), wanted, bits=False)
    return table if used else None


def try_run_shapes(region, row, start, end, shape):
    """As :func:`try_label_shapes`, for runs sorted by region (from 0), row and start; nothing is copied when ``region``
    is int64 and the other three are all int32 or all int64 (as in ``objruns.RegionRuns``)."""
    function, mode = _kernel("run_shapes", len(region))
    if function is None:
        return None
    lines = [np.asarray(a) for a in (row, start, end)]
    kind = np.int32 if all(a.dtype == np.int32 for a in lines) else np.int64
    lines = tuple(np.ascontiguousarray(a, kind) for a in lines)
    used, table = _run("run_shapes", function, mode, np.ascontiguousarray(region, np.int64), lines, (int(shape[0]), int(shape[1])), bits=False)
    return table if used else None


def try_line_edges(image, centres, normals, half, sigma, *, window=False):
    """Interior metrology edges: (n, 3) with row, column and grey difference, nan where there is no edge,
    inf where two edges are equally strong within rounding.
    従来の窓内計算。境界と丸めの判定は Python 側で行う。 / Python handles window boundaries and ties."""
    function, mode = _kernel("line_edges", len(centres))
    if function is None or not (math.isfinite(half) and math.isfinite(sigma)):
        return None
    if window:
        core, _ = native_gate._load_native()
        function = getattr(core, "line_edges_window", None)
        if function is None:
            return None
    weights = np.zeros(0)
    if sigma > 0:                                                # as scipy.ndimage.gaussian_filter1d
        x = np.arange(-int(4.0 * sigma + 0.5), int(4.0 * sigma + 0.5) + 1)
        weights = np.exp(-0.5 / (sigma * sigma) * x ** 2)
        weights = weights / weights.sum()
    lines = np.column_stack([np.asarray(centres, np.float64), np.asarray(normals, np.float64)])
    out = np.empty((len(lines), 3))
    used, _ = _run("line_edges", function, mode, np.ascontiguousarray(image),
                   np.ascontiguousarray(lines), float(half) if window else max(0, math.ceil(half)),
                   weights, out, bits=False)
    return out if used else None


def try_stretch_bytes(values, low, high):
    """``rint((values - low) * 255 / (high - low))`` as uint8, 0 for nan and infinite; float64 for types of 4 bytes and more but float32."""
    function, mode = _kernel("stretch_bytes", values.size)
    if function is None:
        return None
    out = np.empty(values.shape, np.uint8)
    used, _ = _run("stretch_bytes", function, mode, np.ascontiguousarray(values).reshape(-1), low, high, out.reshape(-1))
    return out if used else None


def try_paint_labels(labels, table):
    """``table[(label - 1) % (len(table) - 1) + 1]`` for each label, the first colour for 0 and below."""
    function, mode = _kernel("paint_labels", labels.size)
    if function is None:
        return None
    out = np.empty((*labels.shape, 3), np.uint8)
    used, _ = _run("paint_labels", function, mode, np.ascontiguousarray(labels).reshape(-1), table.tolist(), out.reshape(-1))
    return out if used else None


def try_picture(name, picture, settings, bits=True):
    """The kernel ``name`` for a float64 picture (rows, columns) or a stack (n, rows, columns); None = use Python.

    Values that are not finite are left to Python. ``bits=False``: only within 2.3e-10 of the Python loop."""
    function, mode = _kernel("picture", picture.size)
    if function is None or picture.dtype != np.float64 or not picture.size:
        return None
    try:
        settings = [float(s) for s in settings]
    except (TypeError, ValueError):                              # Python words the error, or has a rule for it
        return None
    out = np.empty(picture.shape if name != "persistence" else picture.shape[1:])
    used, _ = _run("picture", function, mode, name, np.ascontiguousarray(picture).reshape(-1), picture.shape[-2:],
                   settings, out.reshape(-1), bits=bits)
    return out if used else None


def try_lists(name, lists, settings, shape, bits=True):
    """The kernel ``name`` for lists of numbers: an array of ``shape``, or None = use Python."""
    function, mode = _kernel("lists", sum(np.size(x) for x in lists))
    if function is None:
        return None
    try:
        lists = [np.ascontiguousarray(x, np.float64).reshape(-1) for x in lists]
        settings = [float(s) for s in settings]
    except (TypeError, ValueError, OverflowError):               # Python words the error, or has a rule for it
        return None
    out = np.empty(shape)
    used, _ = _run("lists", function, mode, name, lists, settings, out.reshape(-1), bits=bits)
    return out if used else None


def histogram(values, bins, low, high):
    """``numpy.histogram(values, bins, (low, high))`` with the same counts and borders / 同じ度数と境。"""
    values = np.asarray(values)
    if values.dtype == np.float64 and type(bins) is int and bins <= 4096:
        edges = np.histogram_bin_edges(np.empty(0), bins, (low, high))       # checks bins and range
        counts = try_lists("histogram", [values.ravel("K"), edges], (), bins)
        if counts is not None:
            return counts.astype(np.intp), edges
    return np.histogram(values, bins, (low, high))


def try_thin_points(points, origin, side):
    """The mean of the (n, 3) points of every occupied cell ``floor((points - origin) / side)``, in the order of the cells."""
    function, mode = _kernel("thin_points", len(points))
    if function is None or points.dtype != np.float64:
        return None
    out = np.empty(points.shape)
    used, count = _run("thin_points", function, mode, np.ascontiguousarray(points).reshape(-1), [float(o) for o in origin],
                       float(side), out.reshape(-1))
    return out[:count].copy() if used else None


def near_points(points, k, numbers=True):
    """``cKDTree(points).query(points, k=k)`` with the same bits; without ``numbers`` the distances alone."""
    from scipy.spatial import cKDTree
    done = None
    if k > 1 and points.dtype == np.float64 and points.shape[1] == 3:
        done = try_lists("near_points", [points], (k,), (1 + bool(numbers), len(points), k))
    if done is None:
        found = cKDTree(points).query(points, k=k)
        return found if numbers else found[0]
    if not numbers:
        return done[0]
    names = done[1].astype(np.intp)
    ties = names[:, 0] < 0                          # equal distances: their order comes from the tree of scipy
    if ties.any():
        names[ties] = cKDTree(points).query(points[ties], k=k)[1]
    return done[0], names


__all__ = ["MIN_WORK", "ON_REQUEST", "asked_for", "histogram", "near_points", "try_ball_flight", "try_calibration_residuals", "try_label_shapes", "try_line_edges", "try_paint_labels",
           "try_picture", "try_project_points",
           "try_raster_mesh", "try_run_shapes", "try_stretch_bytes", "try_lists", "try_thin_points", "try_undistort_points"]
