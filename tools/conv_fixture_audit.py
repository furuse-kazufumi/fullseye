"""比較用の見本に識別力があるかを測る。Measure whether the answer cases expose the targeted failure modes."""

from collections import defaultdict, deque
from itertools import combinations
import inspect

import numpy as np
from scipy import ndimage


ALGO_GRAPHS = {"graph_component_count", "graph_dijkstra", "graph_mst_weight"}
CONNECTION_OPS = {"blob_count", "blob_label", "blob_seeds", "region_select_in", "connection",
                  "connection_opts", "vol_label", "vol_rle_components", "vol_boundary", "vol_boundary_points",
                  "vol_euler_number", "label_components", "region_props", "largest_component", "filter_by_volume",
                  "blob_count_interval", "region_select_at"}
_OPERANDS = (("a", "b"), ("A", "B"), ("x", "y"), ("X", "Y"), ("X1", "X2"), ("lhs", "rhs"),
             ("left", "right"), ("im1", "im2"), ("img1", "img2"), ("image1", "image2"), ("image_a", "image_b"),
             ("frame1", "frame2"), ("prev", "nxt"), ("prev", "curr"), ("ref", "mov"),
             ("reference", "moving"), ("src", "dst"), ("source", "target"), ("fixed", "moving"),
             ("points1", "points2"), ("P", "Q"), ("u", "v"), ("reg", "other"))
_MATRIX_TYPES = {"matrix", "homography", "rotation", "pose", "affine", "projection"}
_MATRIX_NAMES = {"A", "B", "K", "K1", "K2", "R", "R1", "R2", "R_est", "R_true", "R_gt", "H", "T", "M",
                 "P", "P1", "P2", "matrix", "affine", "homography", "rotation", "transform", "pose", "mueller"}
_EVENTS = {"simulate_events", "event_count", "event_image"}
_POSITIVE = {"positive", "bright", "light", "rising", "on", "bright_bars"}
_NEGATIVE = {"negative", "dark", "falling", "off", "dark_bars"}


def parameters(target, args, kw):
    """台帳の型と実引数の順序をつなぐ。Bind actual arguments and expose effective defaults."""
    try:
        bound = inspect.signature(target.fn).bind_partial(*args, **kw)
    except (TypeError, ValueError):
        return {}
    bound.apply_defaults()
    values = dict(bound.arguments)
    for name, param in bound.signature.parameters.items():
        if param.kind is param.VAR_KEYWORD:
            values.update(values.pop(name, {}))
    return values


def _array(value):
    if not isinstance(value, (np.ndarray, list, tuple)):
        return None
    try:
        array = np.asarray(value)
    except (ValueError, TypeError):
        return None
    return array if array.dtype.kind in "biufc" else None


def _matrix_info(target, values, args):
    candidates = {f"input {i+1} ({kind})": value for i, (kind, value) in enumerate(zip(target.kinds, args))
                  if kind in _MATRIX_TYPES}
    candidates.update((key, value) for key, value in values.items() if key in _MATRIX_NAMES or key.endswith(
        ("_matrix", "_homography", "_rotation", "_to_camera", "_to_world")))
    rows = {}
    for key, value in candidates.items():
        if isinstance(value, (tuple, list)) and len(value) == 2 and (
                key in {"pose", "transform"} or key.endswith(" (pose)")):
            value = value[0]
        a = _array(value)
        if a is None or a.ndim != 2 or min(a.shape) < 2 or not np.isfinite(a).all():
            continue
        if a.shape[0] != a.shape[1]:
            if key not in {"P", "P1", "P2"} or a.shape in {(3, 4), (2, 3)}:
                rows[key] = {"shape": list(a.shape), "nonidentity": True, "nonsymmetric": True}
        else:
            rows[key] = {"shape": list(a.shape), "nonidentity": not np.array_equal(a, np.eye(len(a))),
                         "nonsymmetric": not np.array_equal(a, a.T)}
    return rows


def _operand_info(target, values, args):
    pairs = [(f"{left}/{right}", values[left], values[right]) for left, right in _OPERANDS
             if left in values and right in values]
    data = args[0] if target.mode in {"nary", "op"} and len(target.kinds) > 1 and args else args
    if isinstance(data, (list, tuple)):
        pairs.extend((f"input {i+1}/{j+1}", a, b)
                     for (i, (lhs, a)), (j, (rhs, b)) in combinations(enumerate(zip(target.kinds, data)), 2)
                     if lhs == rhs)
    rows = {}
    for name, a, b in pairs:
        if (left := _array(a)) is not None and (right := _array(b)) is not None and left.ndim == right.ndim > 0:
            rows[name] = {"shapes": [list(left.shape), list(right.shape)],
                          "distinct": not np.array_equal(left, right, equal_nan=True)}
    return rows


def _mask(value):
    if isinstance(value, np.ndarray):
        return value
    if type(value).__module__.startswith("realrun.") and type(value).__name__ == "RunSet":
        return value.to_dense(native="off")
    if type(value).__module__ == "fslib" and type(value).__name__ == "Region":
        mask = np.zeros(value.shape, dtype=bool)
        for row, start, stop in value.runs():
            mask[row, start:stop] = True
        return mask
    return None


def _component_info(target, values, args):
    selectable = bool({"connectivity", "neighborhood"} & values.keys())
    if selectable:
        # wraps の前の入口が設定を受け取るか。Check whether the actual wrapper accepts the setting.
        selectable = bool({"connectivity", "neighborhood"}
                          & inspect.signature(target.fn, follow_wrapped=False).parameters.keys())
    if not (selectable or target.name in CONNECTION_OPS):
        return {}
    names = ("mask", "vol_binary", "binary", "region", "reg", "X", "vol", "v", "image", "F")
    for value in (*(values.get(name) for name in names), *args):
        if (mask := _mask(value)) is None or mask.ndim not in (2, 3) or not mask.size:
            continue
        if mask.dtype.kind not in "biuf" or (mask.dtype.kind == "f" and target.name not in CONNECTION_OPS
                                            and not np.isin(mask, [0, 1]).all()):
            continue
        foreground = mask != 0
        counts = [int(ndimage.label(foreground, ndimage.generate_binary_structure(mask.ndim, k))[1])
                  for k in range(1, mask.ndim + 1)]
        setting = values.get("connectivity", values.get("neighborhood"))
        return {"foreground": {"counts": counts, "selectable": selectable,
                               "setting": int(setting) if isinstance(setting, (int, np.integer)) else None}}
    return {}


def _directions(pairs):
    forward = backward = 0
    for a, b in pairs:
        forward += bool(a < b)
        backward += bool(a > b)
    return {"forward": forward, "backward": backward}


def traversal_depths(pairs, start):
    """辺の格納順と独立に探索順を求める。Find traversal layers independently of edge storage order."""
    graph = defaultdict(list)
    for a, b in pairs:
        graph[a].append(b)
        graph[b].append(a)
    depth = {}
    for root in (start, *sorted(graph)):
        if root in depth:
            continue
        depth[root] = 0
        queue = deque([root])
        while queue:
            parent = queue.popleft()
            for node in graph[parent]:
                if node not in depth:
                    depth[node] = depth[parent] + 1
                    queue.append(node)
    return depth


def _graph_info(target, values, args):
    if target.mode == "algo" and target.name in ALGO_GRAPHS:
        start = 3 if target.name == "graph_dijkstra" else 2
        packed = args[0]
        pairs = list(zip(packed[start::3], packed[start+1::3]))
        depth = traversal_depths(pairs, packed[2] if start == 3 else 0)
        return {"edges": _directions((depth[a], depth[b]) for a, b in pairs)}
    module = getattr(target.fn, "__module__", "")
    if not (any(word in target.name for word in ("graph", "topological", "dijkstra", "dag"))
            or module in {"graphinv", "conngraph", "graphengine", "pose_graph", "physarum_search"}):
        return {}
    for name in ("edges", "links", "arcs"):
        edges = values.get(name)
        if isinstance(edges, (tuple, list, np.ndarray)):
            pairs = [(row[0], row[1]) for row in edges if isinstance(row, (tuple, list, np.ndarray))
                     and len(row) >= 2 and isinstance(row[0], (int, np.integer))
                     and isinstance(row[1], (int, np.integer))]
            return {name: _directions(pairs)}
    for name in ("adj", "adjacency", "B"):
        adj = _array(values.get(name))
        if adj is not None and adj.ndim == 2 and adj.shape[0] == adj.shape[1]:
            return {name: _directions(list(zip(*np.nonzero(adj))))}
    return {}


def _contrast_info(target, values):
    polarity = next((values[k] for k in ("polarity", "transition") if k in values), None)
    knob = values.get("b")
    if target.name in {"ptile_threshold", "sigma_threshold"} and type(knob) in (float, int):
        if target.name == "ptile_threshold":
            polarity = "bright" if knob < 0.5 else "dark"
        else:
            polarity = ("bright", "dark", "both")[min(2, int(3 * np.clip(knob, 0., 1.)))]
    elif target.name not in _EVENTS and not ({"polarity", "transition"} & values.keys()):
        return {}
    delta = None
    if target.name in _EVENTS:
        prev, nxt = _array(values.get("prev")), _array(values.get("nxt"))
        if prev is not None and nxt is not None and prev.shape == nxt.shape:
            # イベントの閾値は対数コントラスト。The event threshold uses log contrast.
            eps = values.get("eps", np.finfo(float).eps)
            if (prev > 0).all() and (nxt > 0).all():
                delta = np.log(nxt + eps) - np.log(prev + eps)
    else:
        for key in ("image", "img", "im", "gray", "raw", "topview", "x", "v", "vol"):
            if (image := _array(values.get(key))) is not None and image.ndim in (1, 2, 3) and image.shape[-1] > 1:
                delta = np.diff(image.astype(float), axis=-1)
                break
    limit = values.get("thr", 0) if target.name in _EVENTS else 0
    pos = bool(np.any(delta > limit)) if delta is not None else False
    neg = bool(np.any(delta < -limit)) if delta is not None else False
    if isinstance(polarity, str):
        pos &= polarity not in _NEGATIVE
        neg &= polarity not in _POSITIVE
    return {"contrast": {"positive": pos, "negative": neg, "setting": polarity if isinstance(polarity, str) else None}}


def measure(target, args, kw):
    """実際に呼び出す入力を計測する。Measure the very inputs sent to the call."""
    values = parameters(target, args, kw)
    return {"matrix": _matrix_info(target, values, args), "operands": _operand_info(target, values, args),
            "connectivity": _component_info(target, values, args), "graph_directions": _graph_info(target, values, args),
            "contrast_signs": _contrast_info(target, values)}


def assess(cases, reasons):
    """条件を満たさない入力と理由を返す。Return measurements for any unmet condition."""
    def both(rows, left, right):
        return any(row[left] for row in rows) and any(row[right] for row in rows)

    def connectivity(rows):
        return any(len(set(row["counts"])) > 1 for row in rows) and (
            not any(row["selectable"] for row in rows) or len({row["setting"] for row in rows}) > 1)

    checks = {
        "matrix": lambda rows: any(row["nonidentity"] and row["nonsymmetric"] for row in rows),
        "operands": lambda rows: any(row["distinct"] for row in rows),
        "connectivity": connectivity,
        "graph_directions": lambda rows: both(rows, "forward", "backward"),
        "contrast_signs": lambda rows: both(rows, "positive", "negative"),
    }
    result = {"successful_call": [] if any(ok for _, _, ok in cases) else reasons}
    for check, predicate in checks.items():
        recorded = defaultdict(list)
        for i, measurements, ok in cases:
            for label, detail in measurements[check].items():
                recorded[label].append({"case": i, "successful": ok, **detail})
        if recorded:
            result[check] = {name: rows for name, rows in recorded.items()
                             if not predicate([row for row in rows if row["successful"]])}
    return result
