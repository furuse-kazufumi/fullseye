"""cadstress.py -- from the shape of a part to its stress: read a STEP file, and calculate the stress under supports and loads (provisional).

Units: mm, N, MPa.  Flat parts of one thickness are calculated as a plate that is loaded in its own plane (plane stress), everything else as a
solid with the elements of ``softbody``.  Nothing here says that a part is safe.
"""
from __future__ import annotations

import json
import os
import re
import tempfile

import numpy as np

import cadplane as _plane

__all__ = ["cad_read_step", "cad_solve_stress"]

_NOT_CHECKED = ("yielding", "buckling", "fatigue", "contact and bolts", "heat and residual stress", "whether the supports and loads are those of the real part")


# --------------------------------------------------------------------------- #
# STEP
# --------------------------------------------------------------------------- #
def _step_units(path):
    """Length units that the text of a STEP file declares."""
    with open(path, encoding="latin1") as f:
        t = re.sub(r"\s+", "", f.read().upper())
    if not t.startswith("ISO-10303-21"):
        raise ValueError("this is not a STEP file (it does not start with ISO-10303-21)")
    found = []
    for m in re.finditer(r"=\(([^;]*LENGTH_UNIT\(\)[^;]*)\);", t):
        named = re.search(r"CONVERSION_BASED_UNIT\('([^']*)'", m[1])
        si = re.search(r"SI_UNIT\((\.[A-Z]+\.|\$),\.METRE\.\)", m[1])
        if named:
            found.append((named[1].lower(), True))
        elif si:
            found.append(({"$": "m", ".MILLI.": "mm", ".CENTI.": "cm", ".MICRO.": "um"}.get(si[1], si[1].strip(".").lower() + "metre"), False))
    names = {n for n, conv in found if conv}
    # a file in inches also names the metric unit from which the inch is made; that one is not the unit of the numbers
    return sorted(names) if names else sorted({n for n, _ in found})


def _glb_triangles(data):
    """Vertices (as written, metres) and triangles of a binary glTF file."""
    try:
        if data[:4] != b"glTF":
            raise ValueError("no glTF header")
        n = int.from_bytes(data[12:16], "little")
        doc, blob = json.loads(data[20:20 + n]), data[28 + n:]
        kinds = {5121: "<u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}

        def table(i):
            a = doc["accessors"][i]
            v = doc["bufferViews"][a["bufferView"]]
            w, kind = {"SCALAR": 1, "VEC3": 3}[a["type"]], np.dtype(kinds[a["componentType"]])
            at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", 0)
            if step and step != w * kind.itemsize:
                return np.ndarray((a["count"], w), kind, blob, at, (step, kind.itemsize)).copy()
            return np.frombuffer(blob, kind, a["count"] * w, at).reshape(-1, w)
        V, F, count = [], [], 0

        def walk(i, M, depth):
            nonlocal count
            node = doc["nodes"][i]
            if depth > 64:
                raise ValueError("nodes are nested too deeply")
            A = np.eye(4)
            if "matrix" in node:
                A = np.array(node["matrix"], float).reshape(4, 4).T
            else:
                x, y, z, w = node.get("rotation", (0, 0, 0, 1))
                A[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * node.get("scale", (1, 1, 1))
                A[:3, 3] = node.get("translation", (0, 0, 0))
            M = M @ A
            if "mesh" in node:
                for pr in doc["meshes"][node["mesh"]]["primitives"]:
                    if pr.get("mode", 4) != 4:
                        continue
                    v = table(pr["attributes"]["POSITION"]).astype(float)
                    f = table(pr["indices"]).reshape(-1, 3).astype(np.int64) if "indices" in pr else np.arange(len(v)).reshape(-1, 3)
                    if len(f) and f.max() >= len(v):
                        raise ValueError("a triangle names a vertex that does not exist")
                    V.append(v @ M[:3, :3].T + M[:3, 3])
                    F.append((f if np.linalg.det(M[:3, :3]) > 0 else f[:, ::-1]) + count)
                    count += len(v)
            for c in node.get("children", ()):
                walk(c, M, depth + 1)
        for i in doc["scenes"][doc.get("scene", 0)]["nodes"]:
            walk(i, np.eye(4), 0)
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise ValueError(f"the converted file could not be read: {e}") from None
    if not V:
        raise ValueError("the STEP file holds no surface")
    return np.concatenate(V), np.concatenate(F)


def cad_read_step(path, *, tolerance_mm=0.01) -> dict:
    """STEP ファイルの部品を、mm の三角形の形として読み、宣言された単位と外形の寸法を添えて返す。

    Read a part from a STEP file as triangles in mm, with the unit that the file declares and the outer size.

    Needs the optional package ``cascadio`` (``pip install cascadio``).  Curved faces become flat triangles that stay within ``tolerance_mm``.
    ★Compare ``size_mm`` with the drawing.  A file whose unit is wrong gives a part that is 1000 times too large or too small, and the stress under
    a load in MPa then still looks right; only the size and the displacement show the mistake.

    Args:
        path: a ``.step`` or ``.stp`` file.  A file with several bodies is read as one shape.
        tolerance_mm: largest distance between a curved face and its triangles.

    Returns:
        ``vertices_mm (N,3)``, ``faces (M,3)``, ``size_mm`` (x, y, z), ``volume_mm3``, ``unit_in_file`` (``None`` when the file names none; mm is
        then assumed), ``bodies`` (separate closed pieces), ``warnings`` and ``source``.  :func:`cad_solve_stress` takes the table as its shape.

    Raises:
        ImportError: ``cascadio`` is not installed; the message says how to install it.
        ValueError: the file is missing or not a STEP file, it cannot be converted, or it holds no surface.

    呼び出し例 / call example::

        import cadstress
        part = cadstress.cad_read_step("bracket.step")
        print(part["unit_in_file"], part["size_mm"])           # compare with the drawing before anything else
    """
    path = os.fspath(path)
    tol = _positive(tolerance_mm, "tolerance_mm")
    if not os.path.isfile(path):
        raise ValueError(f"no such file: {path}")
    units = _step_units(path)
    try:
        import cascadio
    except ImportError:
        raise ImportError("reading STEP files needs the optional package cascadio: pip install cascadio  (or pip install fullseye[step])") from None
    from meshrepair import weld_vertices
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "part.glb")
        code = cascadio.step_to_glb(path, out, tol_linear=tol, tol_angular=0.15)
        if code or not os.path.isfile(out):
            raise ValueError(f"the STEP file could not be converted (cascadio returned {code})")
        with open(out, "rb") as f:
            V, F = _glb_triangles(f.read())
    V = V * 1000.0                                         # the converter writes metres
    size = np.ptp(V, axis=0)
    V, F = weld_vertices(V, F, tol=2e-6 * float(size.max()))
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])]
    vol = float(np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6)
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    e = np.concatenate([F[:, :2], F[:, 1:]])
    lab = connected_components(coo_matrix((np.ones(len(e)), e.T), shape=(len(V),) * 2), directed=False)[1]
    bodies = len(np.unique(lab[F[:, 0]]))
    warn = []
    if not units:
        warn.append("the file names no length unit; mm is assumed")
    if len(units) > 1:
        warn.append(f"the file names several length units: {', '.join(units)}")
    if size.max() > 5000 or size.max() < 0.5:
        warn.append(f"the part is {size.max():.4g} mm long; is the unit in the file ({', '.join(units) or 'none'}) right?")
    if bodies > 1:
        warn.append(f"the file holds {bodies} separate bodies; a stress calculation needs one")
    return {"vertices_mm": V, "faces": F, "size_mm": size, "volume_mm3": vol, "unit_in_file": ", ".join(units) or None, "bodies": bodies,
            "warnings": warn, "source": os.path.basename(path)}


# --------------------------------------------------------------------------- #
# shape
# --------------------------------------------------------------------------- #
def _positive(v, name):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {type(v).__name__}") from None
    if not (np.isfinite(x) and x > 0):
        raise ValueError(f"{name} must be above 0 and finite, got {v!r}")
    return x


def _read_shape(shape, thickness_mm, mm_per_px):
    """-> dict(outline, holes, t, z0, axes) for something flat, or dict(V, F, why)."""
    if isinstance(shape, dict) and "outline_mm" in shape:
        if set(shape) - {"outline_mm", "holes_mm", "thickness_mm"}:
            raise ValueError(f"an outline has the keys outline_mm, holes_mm and thickness_mm, got {sorted(map(str, shape))}")
        t = _positive(shape.get("thickness_mm", thickness_mm), "thickness_mm")
        return dict(loops=(shape["outline_mm"], shape.get("holes_mm") or []), t=t, z0=0.0, axes=(0, 1, 2), why="an outline with a thickness was given")
    if isinstance(shape, dict) and "vertices_mm" in shape and "faces" in shape:
        V, F = shape["vertices_mm"], shape["faces"]
    elif isinstance(shape, (tuple, list)) and len(shape) == 2:
        V, F = shape
    elif isinstance(shape, np.ndarray) and shape.ndim == 2 and shape.dtype == bool:
        if mm_per_px is None or thickness_mm is None:
            raise ValueError("a picture region needs mm_per_px and thickness_mm")
        return dict(loops=_plane.region_outline(shape, _positive(mm_per_px, "mm_per_px")), t=_positive(thickness_mm, "thickness_mm"), z0=0.0, axes=(0, 1, 2),
                    why="a picture region with a thickness was given")
    else:
        raise ValueError("shape must be the result of cad_read_step, (vertices, triangles) in mm, {'outline_mm', 'holes_mm', 'thickness_mm'}, or a true/false picture region")
    from meshrepair import weld_vertices
    V, F = np.asarray(V, float), np.asarray(F)
    if V.ndim != 2 or V.shape[1:] != (3,) or not len(V) or not np.isfinite(V).all():
        raise ValueError("the vertices must be an (N, 3) table of finite numbers in mm")
    if F.ndim != 2 or F.shape[1:] != (3,) or not len(F) or F.dtype.kind not in "iu" or F.min() < 0 or F.max() >= len(V):
        raise ValueError("the triangles must be an (M, 3) table of vertex numbers")
    size = np.ptp(V, axis=0)
    V, F = weld_vertices(V, F, tol=1e-7 * float(size.max()))
    solid = dict(V=V, F=F, size=np.ptp(V, axis=0))
    way = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).astype(np.int64)
    if not np.array_equal(np.sort(way[:, 0] * len(V) + way[:, 1]), np.sort(way[:, 1] * len(V) + way[:, 0])):
        raise ValueError("the surface is open, or its triangles are not turned the same way; a stress calculation needs a closed solid")
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-300)
    for k in np.argsort(size):
        k = int(k)
        lo, hi = V[:, k].min(), V[:, k].max()
        eps = 1e-6 * size.max()
        cap = abs(n[:, k]) > 1 - 1e-6
        if ((V[:, k] - lo < eps) | (hi - V[:, k] < eps)).all() and (cap | (abs(n[:, k]) < 1e-6)).all():
            axes = (k + 1) % 3, (k + 2) % 3
            if hi - lo > 0.25 * size[list(axes)].min():
                return dict(solid, why=f"the part is {hi - lo:.4g} mm thick, more than a quarter of its width: calculated as a solid")
            top = F[cap & (V[F].mean(1)[:, k] > 0.5 * (lo + hi))]
            nx = {}
            have = {(int(a), int(b)) for f in top for a, b in zip(f, np.roll(f, -1))}
            for a, b in have:
                if (b, a) not in have:
                    if a in nx:
                        return dict(solid, why="two holes or edges of the flat face touch in a point: calculated as a solid")
                    nx[a] = b
            loops = []
            while nx:
                a = next(iter(nx))
                path = [a]
                while (b := nx.pop(path[-1], None)) is not None and b != a:
                    path.append(b)
                if b is None:
                    raise ValueError("the surface is open; a stress calculation needs a closed solid")
                loops.append(V[path][:, list(axes)])
            loops.sort(key=lambda P: -abs(_plane._area(P)))
            if len(loops) > 1 and not _plane._inside(np.concatenate(loops[1:]), [loops[0]]).all():
                raise ValueError("the shape has several separate parts; a stress calculation needs one connected part")
            return dict(solid, loops=(loops[0], loops[1:]), t=float(hi - lo), z0=float(lo), axes=(*axes, k), why=f"every surface is flat or at a right angle to the {'xyz'[k]} axis: a plate of one thickness")
    return dict(solid, why="the thickness is not the same everywhere, or the plate does not lie along the axes: calculated as a solid")


def _triple(v, what, free=False):
    v = [None, None, None] if v is None else v
    if np.shape(np.asarray(v, dtype=object)) != (3,):
        raise ValueError(f"{what} must be 3 numbers (x, y, z)" + (", None = free" if free else ""))
    out = np.array([np.nan if (free and a is None) else float(a) for a in v])
    if np.isinf(out).any() or (not free and np.isnan(out).any()):
        raise ValueError(f"{what} must be finite")
    return out


def _check_lists(supports, loads):
    supports, loads = list(supports), list(loads)
    if not supports:
        raise ValueError("no supports: the part would fly away; say where it is held")
    for k, s in enumerate(supports):
        if not isinstance(s, dict) or set(s) != {"where", "move_mm"}:
            raise ValueError(f"supports[{k}] must be {{'where': place, 'move_mm': (x, y, z)}}, None = free")
    for k, ld in enumerate(loads):
        if not isinstance(ld, dict) or len(ld) != 2 or "where" not in ld or not set(ld) & {"force_n", "traction_mpa", "pressure_mpa"}:
            raise ValueError(f"loads[{k}] must be {{'where': place}} with one of force_n, traction_mpa, pressure_mpa")
    return supports, loads


def _edge_length(T, P):
    return float(np.mean([np.linalg.norm(P[T[:, a]] - P[T[:, b]], axis=1).mean() for a, b in ((0, 1), (1, 2), (2, 0))]))


# --------------------------------------------------------------------------- #
# plate
# --------------------------------------------------------------------------- #
class _NotPlane(ValueError):
    """The supports or loads do something that a calculation in the plane cannot show."""


_BENDS = "that is bending, which the plate calculation does not do. method='solid' calculates it as a solid"
_CELLS = 8                                                 # layers through the thickness in which the loads are added up
_LEVELS = np.sort(np.r_[0, 0.5, 1, (np.arange(_CELLS) + 0.5) / _CELLS])


class _Plate:
    def __init__(self, g, supports, loads):
        self.g, self.supports, self.loads = g, supports, loads
        self.body = "V" in g                               # a real surface: a place may hold for one face or a part of the thickness only
        self.loops = _plane._loops(*g["loops"])
        self.lo = np.min(self.loops[0].P, axis=0)
        self.size2 = np.ptp(self.loops[0].P, axis=0)
        self.h0 = float(np.sqrt(np.prod(self.size2)) / 14)

    def place(self, P, levels=(0, 0.5, 1.0)):
        """2-D positions -> 3-D positions at parts of the thickness: on the lower face, in the middle and on the upper face."""
        out = np.empty((len(levels), len(P), 3))
        out[:, :, list(self.g["axes"][:2])] = P
        out[:, :, self.g["axes"][2]] = self.g["z0"] + self.g["t"] * np.asarray(levels, float)[:, None]
        return out

    def select(self, where, P, what):
        """(levels, points).  An outline or a picture has no faces above and below: what is chosen at one level is chosen through the thickness."""
        from softbody import _select
        on = _select(where, self.place(P, _LEVELS).reshape(-1, 3), what).reshape(len(_LEVELS), -1)
        return on if self.body else np.broadcast_to(on.any(0), on.shape)

    def _forces(self, X, T, ends):
        """Loads at the nodes, their sum, and warnings.  Every load is added up on the real surface, through the thickness too.  What would bend the plate or press on its
        flat faces is not dropped but reported, and force and moment of the nodes are compared with those of the surface."""
        t, (i, j, k) = self.g["t"], self.g["axes"]
        f3, w3 = np.array([0.5 - np.sqrt(0.15), 0.5, 0.5 + np.sqrt(0.15)]), np.array([5, 8, 5]) / 18
        N = np.column_stack([(1 - f3) * (1 - 2 * f3), f3 * (2 * f3 - 1), 4 * f3 * (1 - f3)])
        D = np.column_stack([4 * f3 - 3, 4 * f3 - 1, 4 - 8 * f3])
        p, tan = np.einsum("qa,eai->eqi", N, X[ends]), np.einsum("qa,eai->eqi", D, X[ends])
        ds = np.linalg.norm(tan, axis=2)
        g = 0.5 / np.sqrt(3)
        lv = ((np.arange(_CELLS)[:, None] + 0.5 + np.array([-g, g])) / _CELLS).ravel()                 # two points in every layer
        n = np.zeros((len(lv),) + p.shape[:2] + (3,))
        n[..., i], n[..., j] = tan[..., 1] / ds, -tan[..., 0] / ds
        P3 = self.place(p.reshape(-1, 2), lv).reshape(n.shape)
        N6, _, det = _plane._gradients(X, T, _plane._L6)
        pc, dc = np.einsum("qa,mai->mqi", N6, X[T]), 0.5 * _plane._W6 * det
        Pc = self.place(pc.reshape(-1, 2), (0.0, 1.0)).reshape((2,) + pc.shape[:2] + (3,))
        nc = np.zeros_like(Pc)
        nc[0, ..., k], nc[1, ..., k] = -1, 1
        layer = [int(np.argmin(abs(_LEVELS - (c + 0.5) / _CELLS))) for c in range(_CELLS)]
        fe, big, bad, squeeze = np.zeros((len(X), 2)), 1e-300, [], 0.0
        line, face = np.zeros((2,) + p.shape[:2] + (3,)), np.zeros((2,) + pc.shape[:2] + (3,))         # stress x thickness, and its moment about the middle
        for q, ld in enumerate(self.loads):
            what = f"loads[{q}]"
            on = self.select(ld["where"], X, what)
            side = np.repeat(on[layer][:, ends].all(2), 2, axis=0)
            top = on[[0, -1]][:, T].all(2) if self.body else np.zeros((2, len(T)), bool)
            if not side.any() and not top.any():
                text = f"{what} selects no piece of the rim of the plate. A plate can only be loaded at its rim and in its holes; a load on one single point has no finite stress"
                raise (_NotPlane if on[:, ends].all(2).any() else ValueError)(text)
            da, db = (ds * w3 * t / len(lv))[None] * side[..., None], dc[None] * top[..., None]
            if "force_n" in ld:
                F = _triple(ld["force_n"], what + ".force_n") / (da.sum() + db.sum())
                F, Fc = np.broadcast_to(F, n.shape), np.broadcast_to(F, nc.shape)
            elif "pressure_mpa" in ld:
                F, Fc = -float(ld["pressure_mpa"]) * n, -float(ld["pressure_mpa"]) * nc
            elif callable(ld["traction_mpa"]):
                F, Fc = np.zeros(n.shape), np.zeros(nc.shape)
                for out, at, m, use in ((F, P3, n, side), (Fc, Pc, nc, top)):
                    if use.any():
                        out[use] = np.asarray(ld["traction_mpa"](at[use].reshape(-1, 3), m[use].reshape(-1, 3)), float).reshape(-1, at.shape[2], 3)
            else:
                F = _triple(ld["traction_mpa"], what + ".traction_mpa")
                F, Fc = np.broadcast_to(F, n.shape), np.broadcast_to(F, nc.shape)
            F, Fc = F * side[..., None, None], Fc * top[..., None, None]
            if not (np.isfinite(F).all() and np.isfinite(Fc).all()):
                raise ValueError(f"{what} gives a value that is not finite")
            size = max(abs(F).max(), abs(Fc).max(initial=0))
            big = max(big, size)
            arm = lv - 0.5
            one = np.stack([F.mean(0) * t, np.einsum("l,leqi->eqi", arm, F) * t * t / len(lv)])
            two = np.stack([Fc.sum(0), 0.5 * t * (Fc[1] - Fc[0])])
            if max(abs(one[0][..., k]).max() / t, abs(two[0][..., k]).max(initial=0)) > 1e-7 * size:
                bad.append(f"{what} pushes along {'xyz'[k]}, out of the plane of the plate")
            elif max(abs(one[1][..., [i, j]]).max() / t ** 2, abs(two[1][..., [i, j]]).max(initial=0) / t) > 1e-7 * size:
                bad.append(f"{what} acts on one side of the middle of the thickness, or changes through it")
            squeeze = max(squeeze, 0.5 * abs(Fc[1] - Fc[0])[..., k].max(initial=0))
            line += one
            face += two
            np.add.at(fe, ends, np.einsum("eqi,eq,qa->eai", one[0][..., [i, j]], ds * w3, N))
            if top.any():
                np.add.at(fe, T, np.einsum("mqi,mq,qa->mai", two[0][..., [i, j]], dc, N6))
        # together the loads may balance through the thickness (one on the upper half, the same one on the lower half); what is left bends the plate
        left = max(abs(line[0][..., k]).max() / t, abs(face[0][..., k]).max(initial=0), abs(line[1][..., [i, j]]).max() / t ** 2, abs(face[1][..., [i, j]]).max(initial=0) / t)
        if left > 1e-7 * big:
            raise _NotPlane((bad[0] if bad else "the loads do not balance through the thickness") + ": " + _BENDS)
        c = np.append(X.mean(0), 0.0)
        w, sums = ds * w3, []
        for (f, m), at, da in ((line, p, w), (face, pc, dc)):
            r, f, m = np.zeros(f.shape), f[..., [i, j, k]], m[..., [i, j, k]]
            r[..., :2] = at - c[:2]
            turn = np.stack([-m[..., 1], m[..., 0], 0 * m[..., 0]], -1)            # the arm along the thickness, crossed with the force
            sums.append((np.einsum("abi,ab->i", f, da), np.einsum("abi,ab->i", np.cross(r, f) + turn, da)))
        total, moment = sums[0][0] + sums[1][0], sums[0][1] + sums[1][1]
        have = np.append(fe, np.zeros((len(fe), 1)), axis=1)
        reach = big * t * (w.sum() + dc.sum() / t)
        if abs(have.sum(0) - total).max() > 1e-6 * reach or abs(np.cross(np.append(X, np.zeros((len(X), 1)), axis=1) - c, have).sum(0) - moment).max() > 1e-6 * reach * self.size2.max():
            raise _NotPlane("force or moment of the loads changed when they were put into the plane of the plate: " + _BENDS)
        warn = []
        if squeeze > 1e-7 * big:
            text = f"a load presses on both flat faces of the plate with {squeeze:.3g} MPa"
            if self.body:
                raise _NotPlane(f"{text}, through the thickness; the plate calculation has no such stress. Choose the rim more narrowly, or use method='solid'")
            warn.append(text)
        F3 = np.zeros(3)
        F3[[i, j, k]] = total
        return fe, F3, warn

    def solve(self, h, per_turn, refine, E, nu):
        X, T, edges = _plane.triangulate(self.loops, h, per_turn, refine)
        t, (i, j, k) = self.g["t"], self.g["axes"]
        ends = np.array([(a, b, m) for a, b, m, *_ in edges])
        rim = np.unique(ends)
        held, value, owner = np.zeros((len(X), 2), bool), np.zeros((len(X), 2)), np.full((len(X), 2), -1)
        spots, both = [], np.zeros(len(X), bool)
        hold = np.zeros((len(_LEVELS), len(X), 2), bool)   # at which levels of the thickness
        for q, s in enumerate(self.supports):
            what = f"supports[{q}]"
            lay = self.select(s["where"], X, what)
            mv = s["move_mm"]
            if callable(mv):
                A = np.full(lay.shape + (3,), np.nan)
                A[lay] = np.asarray(mv(self.place(X, _LEVELS)[lay]), float).reshape(-1, 3)
            else:
                A = np.where(lay[..., None], _triple(mv, what + ".move_mm", True), np.nan)
            if np.nanmax(np.abs(A[..., k]), initial=0) > 0:
                raise _NotPlane(f"{what} moves the plate along {'xyz'[k]}, out of its plane: {_BENDS}")
            on, known = lay.any(0), np.isfinite(A)
            hi, lo = np.where(known, A, -np.inf).max(0), np.where(known, A, np.inf).min(0)
            some = known.any(0)
            hi, lo = np.where(some, hi, np.nan), np.where(some, lo, np.nan)
            M, wide = 0.5 * (hi + lo), np.nan_to_num(hi - lo)[:, [i, j]]
            if wide.max() > 1e-12 + 1e-9 * np.nanmax(np.abs(A), initial=0):
                raise _NotPlane(f"{what} moves the two faces of the plate differently: {_BENDS}")
            for c, ax in enumerate((i, j)):
                new = known[..., ax].any(0)
                clash = new & held[:, c] & (abs(value[:, c] - np.nan_to_num(M[:, ax])) > 1e-12 + 1e-9 * np.nanmax(np.abs(A), initial=0))
                if clash.any():
                    same = (known[..., ax] & hold[..., c]).any(0)
                    if (clash & ~same).any() and not (clash & same).any():
                        raise _NotPlane(f"{what} and an earlier support move the two faces of the plate differently: {_BENDS}")
                    raise ValueError(f"{what} and an earlier support move the same place differently")
                first = new & ~held[:, c]
                held[:, c] |= new
                hold[..., c] |= known[..., ax]
                value[first, c], owner[first, c] = M[first, ax], q
            fixed = on & np.isfinite(M[:, [i, j]]).any(1)
            both |= on & np.isfinite(M[:, [i, j]]).all(1)
            for a, b, m, L, s0, s1 in edges:               # a support that ends in the middle of a straight or curved edge
                if fixed[a] != fixed[b]:
                    v = a if fixed[a] else b
                    c = self.loops[L].P[self.loops[L].corners]
                    if not len(c) or np.linalg.norm(c - X[v], axis=1).min() > 1e-9 * self.size2.max():
                        spots.append((X[v], "a support ends there"))
        # can it still move as a whole?
        c = X.mean(0)
        A = np.zeros((len(X), 2, 3))
        A[:, 0, 0] = A[:, 1, 1] = 1
        A[:, 0, 2], A[:, 1, 2] = -(X - c)[:, 1] / self.size2.max(), (X - c)[:, 0] / self.size2.max()
        sv, W = np.linalg.svd(A[held], full_matrices=True)[1:] if held.any() else (np.zeros(3), np.eye(3))
        sv = np.r_[sv, np.zeros(3 - len(sv))]
        if sv.min() < 1e-6 * max(1.0, sv.max()):
            w = W[sv < 1e-6 * max(1.0, sv.max())]
            free = [n for n, m in ((f"move along {'xyz'[i]}", abs(w[:, 0]).max()), (f"move along {'xyz'[j]}", abs(w[:, 1]).max()), ("turn in its plane", abs(w[:, 2]).max())) if m > 1e-3]
            raise ValueError(f"the supports leave the part free to {' and '.join(free)}; hold it there too")
        fe, total, warn = self._forces(X, T, ends)
        u, R, S, area = _plane.solve(X, T, t, E, nu, held, value, fe)
        lop = (hold != hold[::-1]).any(0)                  # held more on one side of the middle: harmless only while no force passes there
        if lop.any() and abs(R[lop]).max() > 1e-6 * max(abs(R[held]).sum(), abs(fe).sum()):
            q = int(owner[lop & (abs(R) > 1e-6 * abs(R[held]).sum())][0])
            raise _NotPlane(f"supports[{q}] holds the plate on one side of the middle of its thickness and carries force there: {_BENDS}")
        s, gap = _plane.nodal(T, S, area, len(X))
        P3 = self.place(X)[1]
        U3, s3 = np.zeros_like(P3), np.zeros((len(X), 3, 3))
        U3[:, [i, j]] = u
        for a, b, c in ((i, i, 0), (j, j, 1), (i, j, 2), (j, i, 2)):
            s3[:, a, b] = s[:, c]
        re = np.zeros((len(self.supports), 3))
        for c, ax in enumerate((i, j)):
            np.add.at(re[:, ax], owner[held[:, c], c], R[held[:, c], c])
        moment = float(_plane._cross(X - X.mean(0), R * held + fe).sum())
        for L in self.loops:
            for v in L.corners[L.turn[L.corners] < 0]:
                spots.append((L.P[v], "a sharp inner corner"))
        local = np.zeros(len(X))
        d = np.linalg.norm(X[T[:, 0]] - X[T[:, 1]], axis=1)
        for a in range(6):
            np.maximum.at(local, T[:, a], d)
        P2 = [(self.place(np.asarray(p)[None])[1][0], w) for p, w in spots]
        return dict(X=P3, U=U3, S=s3, gap=gap, T=T, reactions=re, load=total, moment=abs(moment), spots=P2, both=both, rim=rim, local=local, edge=_edge_length(T, X),
                    strain=float(abs(s).max() / E), warnings=warn)


# --------------------------------------------------------------------------- #
# solid
# --------------------------------------------------------------------------- #
class _Solid:
    def __init__(self, g, supports, loads):
        from softbody import _select
        self.V, self.F, self.supports = g["V"], g["F"], supports
        V, F = self.V, self.F
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        area = 0.5 * np.linalg.norm(n, axis=1)
        vol = float(np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6)
        if vol <= 0:
            raise ValueError("the surface is not closed, or its triangles are turned inside out; a stress calculation needs a closed solid")
        self.h0 = float(min((vol / 200) ** (1 / 3), 1.6 * vol / area.sum()))
        self.loads = []
        for k, ld in enumerate(loads):
            if "pressure_mpa" in ld:
                p = float(ld["pressure_mpa"])
                ld = {"where": ld["where"], "traction_mpa": lambda P, m, p=p: -p * m}
            self.loads.append(ld)
        self.select = _select
        n = n / np.maximum(2 * area[:, None], 1e-300)
        side = {}
        for t, f in enumerate(F.tolist()):
            for a, b in zip(f, f[1:] + f[:1]):
                side[a, b] = t
        self.inner = []                                    # sharp inner edges of the surface
        for (a, b), t in side.items():
            o = side.get((b, a))
            if o is None:
                raise ValueError("the surface is open; a stress calculation needs a closed solid")
            if a < b and n[t] @ n[o] < np.cos(_plane._CORNER) and np.cross(n[t], n[o]) @ (V[b] - V[a]) < 0:
                self.inner.append((V[a], V[b]))

    def solve(self, h, per_turn, refine, E, nu):
        import softbody
        import softmesh
        spots = [{"center_mm": tuple(c), "radius_mm": r, "edge_mm": e} for c, r, e in refine]
        for seed in range(4):
            try:
                mesh = softmesh.soft_solid_mesh((self.V, self.F), h, refine=spots, seed=seed)
                break
            except ValueError as e:                        # a flat element is bad luck, another start often helps; everything else is a real refusal
                if seed == 3 or "another seed" not in str(e):
                    raise ValueError(f"{e}. As a solid, edge_mm was {h:.3g}") from None
        mat = softbody.soft_material("linear", young_mpa=E, poisson=nu, source="given by the caller")
        r = softbody.soft_equilibrium(mesh, mat, self.supports, self.loads, max_stress_jump=1.0)
        body = softbody._Body(mesh, mat)
        z = np.concatenate([(r["nodes10_mm"] - r["nodes10_rest_mm"]).ravel(), r["pressure_unknown_mpa"]])
        S = body.stress(z, np.eye(4))[0]
        vm = _mises(S)
        X, T, m = r["nodes10_rest_mm"][:body.nc], r["tets10"][:, :4], body.nc
        vol, wsum, mean = body.w.sum(1), np.zeros(m), np.zeros((m, 3, 3))
        for a in range(4):
            np.add.at(wsum, T[:, a], vol)
            np.add.at(mean, T[:, a], S[:, a] * vol[:, None, None])
        mean /= wsum[:, None, None]
        hi, lo, local = np.full(m, -np.inf), np.full(m, np.inf), np.zeros(m)
        d = np.linalg.norm(X[T[:, 0]] - X[T[:, 1]], axis=1)
        for a in range(4):
            np.maximum.at(hi, T[:, a], vm[:, a])
            np.minimum.at(lo, T[:, a], vm[:, a])
            np.maximum.at(local, T[:, a], d)
        both, spots = np.zeros(m, bool), []
        for q, s in enumerate(self.supports):
            on = self.select(s["where"], X, f"supports[{q}]")
            if callable(s["move_mm"]):
                both |= on
            elif np.isfinite(_triple(s["move_mm"], f"supports[{q}].move_mm", True)).sum() > 1:
                both |= on
        for a, b in self.inner:
            for f in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / h) + 2)):
                spots.append((a + f * (b - a), "a sharp inner edge"))
        re = np.asarray(r["reactions_n"], float).reshape(-1, 3)
        return dict(X=X, U=r["nodes10_mm"][:m] - X, S=mean, gap=hi - lo, T=T, reactions=re, load=None, spots=spots, both=both, rim=None, local=local, warnings=[],
                    moment=float(np.linalg.norm(r["torque_imbalance_nmm"])), imbalance=float(np.linalg.norm(r["force_imbalance_n"])), edge=float(mesh["quality"]["edge_mm"][0]) if "edge_mm" in mesh.get("quality", {}) else h, strain=0.0)


def _mises(S):
    d = S - np.trace(S, axis1=-2, axis2=-1)[..., None, None] / 3 * np.eye(3)
    return np.sqrt(1.5 * np.einsum("...ij,...ij->...", d, d))


def _peak(r, spots, keep_off):
    """Largest von Mises stress, and why it is not a number when it sits at a place without a finite value."""
    vm = _mises(r["S"])
    i = int(vm.argmax())
    why = None
    P = np.array([p for p, _ in spots]) if spots else np.empty((0, 3))
    if len(P):
        d = np.linalg.norm(P - r["X"][i], axis=1)
        if d.min() <= keep_off:
            why = spots[int(d.argmin())][1]
    if why is None and r["both"][i]:
        why = "it lies on a support that holds more than one direction"
    return vm, i, why


def _border(T):
    """Edges of triangles, or faces of tetrahedra, that belong to one element only."""
    d = T.shape[1]
    sides = [[a for a in range(d) if a != b] for b in range(d)]
    E = np.concatenate([T[:, s] for s in sides])
    _, first, cnt = np.unique(np.sort(E, axis=1), axis=0, return_index=True, return_counts=True)
    return E[first[cnt == 1]]


def _closest(A, q):
    """Weights of the corners of the point nearest to ``q`` in every segment (n, 2, d) or triangle (n, 3, d)."""
    if A.shape[1] == 2:
        d = A[:, 1] - A[:, 0]
        f = np.clip(np.einsum("ni,ni->n", q - A[:, 0], d) / np.einsum("ni,ni->n", d, d), 0, 1)
        return np.column_stack([1 - f, f])
    D = A[:, 1:] - A[:, :1]
    b = np.linalg.solve(D @ D.transpose(0, 2, 1), np.einsum("nai,ni->na", D, q - A[:, 0])[..., None])[..., 0]
    best = np.column_stack([1 - b.sum(1), b])
    out = best.min(1) < 0                                  # its foot is outside the triangle: the nearest point is on one of the edges
    far = np.where(out, np.inf, 0.0)
    for x, y in ((0, 1), (1, 2), (2, 0)):
        w = _closest(A[:, [x, y]], q)
        d = np.linalg.norm(w[:, :1] * A[:, x] + w[:, 1:] * A[:, y] - q, axis=1)
        use = out & (d < far)
        best[use] = 0
        best[use, x], best[use, y], far[use] = w[use, 0], w[use, 1], d[use]
    return best


def _read_at(r, q, axes, z):
    """Position, stress and disagreement at the point of the mesh that is nearest to ``q`` (linear between the corners of its element).

    ``axes``: the two directions of a plate, or all three.  ``z``: lower and upper face of a plate, in which the stress is the same through the thickness.
    """
    axes = list(axes)
    X, T, p = r["X"][:, axes], r["T"][:, :len(axes) + 1], q[axes]
    A = X[T]
    D = np.swapaxes(A[:, 1:] - A[:, :1], 1, 2)
    b = np.linalg.solve(D, (p - A[:, 0])[..., None])[..., 0]
    b = np.column_stack([1 - b.sum(1), b])
    m = int(b.min(1).argmax())
    if b[m].min() >= -1e-12:
        n, w = T[m], np.maximum(b[m], 0)
    else:
        E = _border(T)
        w = _closest(X[E], p)
        m = int(np.linalg.norm(np.einsum("na,nai->ni", w, X[E]) - p, axis=1).argmin())
        n, w = E[m], w[m]
    w = w / w.sum()
    at = q.copy()
    at[axes] = w @ X[n]
    if z is not None:
        k = 3 - sum(axes)
        at[k] = np.clip(q[k], *z)
    return at, np.einsum("a,aij->ij", w, r["S"][n]), float(w @ r["gap"][n])


def _calculate(g, supports, loads, flat, edge_mm, refine, E, nu):
    """The coarse and the fine calculation, as a plate or as a solid."""
    todo = (_Plate if flat else _Solid)(g, supports, loads)
    h = todo.h0 if edge_mm is None else _positive(edge_mm, "edge_mm")
    fine_at = []
    for k, q in enumerate(refine):
        if not isinstance(q, dict) or set(q) != {"center_mm", "radius_mm", "edge_mm"}:
            raise ValueError(f"refine[{k}] has the keys center_mm, radius_mm and edge_mm")
        c = _triple(q["center_mm"], f"refine[{k}].center_mm")
        fine_at.append((c[list(g["axes"][:2])] if flat else c, _positive(q["radius_mm"], "radius_mm"), _positive(q["edge_mm"], "edge_mm")))
    runs = []
    for f, turn in ((1.0, 36), (0.6, 72)):
        extra = [(c, r, e * f) for c, r, e in fine_at]
        if not flat and runs:                              # a solid is refined where the coarse answer has its peak
            i = int(_mises(runs[0]["S"]).argmax())
            extra.append((runs[0]["X"][i], 1.5 * h, 0.45 * min(h, float(runs[0]["local"][i]))))
        runs.append(todo.solve(h * (f if flat else 1.0), turn, extra, E, nu))
    return todo, runs, h


def cad_solve_stress(shape, *, young_mpa, poisson, supports, loads=(), thickness_mm=None, mm_per_px=None, method="auto", edge_mm=None, refine=(), read_at_mm=None) -> dict:
    """部品の形・固定・荷重から応力と変位を計算し、網の粗さの目安・反力・外形の寸法を必ず添えて返す(「安全」の判定はしない)。

    Calculate stress and displacement of an elastic part from its shape, supports and loads, with the numbers to judge the result by.

    A flat part of one thickness (up to a quarter of its width) that is loaded in its plane is calculated as a plate (plane stress); every other shape
    as a solid.  ``method`` and ``method_reason`` in the result say which.  A flat part whose loads or supports would bend it (a push out of its plane, a pull on
    one face, a moment across the thickness) is calculated as a solid too; an outline or a picture, which has no solid, is refused then.  The part is
    calculated twice, coarse and fine; the answer is the fine one, and ``change_percent`` says how far it moved.

    Args:
        shape: result of :func:`cad_read_step`; or ``(vertices, triangles)`` in mm of a closed surface; or ``{"outline_mm": (N, 2) points, "holes_mm":
            [points, ...], "thickness_mm": t}``; or a true/false picture of the part with ``mm_per_px`` and ``thickness_mm`` (then x runs to the
            right and y **down**, and the centre of the first pixel is 0, 0; an outline from pixels is known to about half a pixel).
        young_mpa: Young's modulus, MPa (steel about 210000, aluminium about 70000).
        poisson: Poisson's ratio, 0 to below 0.5.
        supports: a list of ``{"where": place, "move_mm": (x, y, z)}``; ``None`` leaves a direction free.  ``place`` is a box ``{"low_mm": (x, y, z),
            "high_mm": (x, y, z)}`` (``None`` = no limit) or a function of the positions ``(n, 3)`` that returns true or false.
        loads: a list of ``{"where": place}`` with one of ``"force_n": (x, y, z)`` (total, spread evenly), ``"traction_mpa": (x, y, z)`` or
            ``"pressure_mpa": p`` (pushes against the surface).  A plate is loaded at its rim and in its holes; when a
            closed surface was given, also on its flat faces, if both are pulled alike.
        thickness_mm: thickness, for an outline or a picture.
        mm_per_px: size of a pixel, for a picture.
        method: ``"auto"``, ``"plane"`` or ``"solid"``.
        edge_mm: edge length of the coarse mesh; the fine one has 0.6 of it (a plate) or is finer around the largest stress (a solid).  Default from the size of the part.
        refine: places with shorter edges, ``[{"center_mm": (x, y, z), "radius_mm": r, "edge_mm": e}]``.
        read_at_mm: ``(k, 3)`` points where the stress is wanted; a point outside the part is moved to the nearest place of the mesh
            (``at_mm``, ``distance_mm`` from the point that was asked for).

    Returns:
        ``method``, ``method_reason``; ``size_mm``, ``volume_mm3``, ``thickness_mm``; ``nodes_mm (n,3)``, ``elements``, ``displacement_mm (n,3)``, ``stress_mpa
        (n,3,3)``, ``von_mises_mpa (n)`` (means at the nodes), ``disagreement_mpa (n)`` (largest minus smallest von Mises stress among the elements that
        meet at the node: the sign of a coarse mesh); ``peak`` (``von_mises_mpa``, ``at_mm``, ``disagreement_percent``, ``change_percent``; at a
        sharp inner corner, an end of a support or a clamped place the value has no limit: it is ``None``, with ``undetermined`` = the reason and
        ``highest_away_mpa`` = the largest value more than ``away_mm`` from such places); ``read`` (one table for each point of ``read_at_mm``); ``largest_displacement_mm``;
        ``reactions_n`` (one row for each support), ``load_n``, ``force_imbalance_n``, ``torque_imbalance_nmm``; ``young_mpa``, ``poisson``; ``coarse``; ``warnings``;
        ``not_checked`` (what this calculation cannot tell).

    Measured against the exact stress with the default edge length: as a plate, hole 0.8 %, thick cylinder 0.1 %, NAFEMS LE1 0.6 %, bending beam
    below 0.1 %, each in under a second.  As a solid, beam below 0.1 % (3 s); thin plate with a hole 5.8 % (60 s, with a warning), 2.5 % with ``refine``.

    Raises:
        ValueError: a part that can still move as a whole, separate parts, an open surface, a load or movement out of the plane of a plate, a place
            that selects nothing, strains above 5 %, or a wall that the mesh cannot fill.

    呼び出し例 / call example::

        import cadstress
        plate = {"outline_mm": [(0, 0), (100, 0), (100, 40), (0, 40)], "thickness_mm": 4}
        r = cadstress.cad_solve_stress(plate, young_mpa=70000, poisson=0.33,
                                       supports=[{"where": {"high_mm": (0, None, None)}, "move_mm": (0, None, None)},      # the left end slides
                                                 {"where": {"high_mm": (0, 0, None)}, "move_mm": (None, 0, None)}],
                                       loads=[{"where": {"low_mm": (100, None, None)}, "force_n": (16000, 0, 0)}])
        assert abs(r["peak"]["von_mises_mpa"] - 100) < 0.01 and r["method"] == "plane_stress"
    """
    E, nu = _positive(young_mpa, "young_mpa"), float(poisson)
    if not 0 <= nu < 0.5:
        raise ValueError(f"poisson must be from 0 to below 0.5, got {poisson!r}")
    if method not in ("auto", "plane", "solid"):
        raise ValueError(f"method must be 'auto', 'plane' or 'solid', got {method!r}")
    supports, loads = _check_lists(supports, loads)
    g = _read_shape(shape, thickness_mm, mm_per_px)
    if method == "plane" and "loops" not in g:
        raise ValueError(f"method='plane' needs a flat part along the axes: {g['why']}")
    flat = "loops" in g and method != "solid"
    if not flat and "V" not in g:
        raise ValueError("method='solid' needs a closed surface (vertices, triangles); an outline or a picture is calculated as a plate")
    if isinstance(shape, dict) and shape.get("bodies", 1) > 1:
        raise ValueError(f"the shape has {shape['bodies']} separate bodies; a stress calculation needs one connected part")
    try:
        todo, runs, h = _calculate(g, supports, loads, flat, edge_mm, refine, E, nu)
    except _NotPlane as e:
        if method != "auto" or "V" not in g:
            raise
        flat, why = False, str(e).split(": that is bending")[0].split("; the plate calculation")[0]
        g["why"] = f"{why}: calculated as a solid"
        try:
            todo, runs, h = _calculate(g, supports, loads, flat, edge_mm, refine, E, nu)
        except ValueError as e2:
            raise ValueError(f"{e2}. It was calculated as a solid because {why}") from None
    a, b = runs
    if b["strain"] > 0.05:
        raise ValueError(f"the largest strain is {100 * b['strain']:.0f} %; this calculation holds up to about 5 %. Check the units of the size, the load and Young's modulus")
    j = np.linalg.norm(b["X"][:, None] - a["X"][None, [int(_mises(a["S"]).argmax())]], axis=2).argmin()
    away = float(max(2 * a["local"][int(_mises(a["S"]).argmax())], 2 * b["local"][j]))
    vm, i, why = _peak(b, b["spots"], away)
    vma, ia, _ = _peak(a, a["spots"], away)
    percent = lambda x, y: float(100 * (x - y) / max(abs(x), 1e-300))         # noqa: E731
    grow = percent(vm[i], vma[ia])
    if why is None and grow > 15 and np.linalg.norm(a["X"][ia] - b["X"][i]) < away:
        why = f"it grew by {grow:.0f} % on the finer mesh"
    peak = {"von_mises_mpa": None if why else float(vm[i]), "at_mm": b["X"][i], "disagreement_percent": float(100 * b["gap"][i] / max(vm[i], 1e-300)),
            "change_percent": grow, "undetermined": why, "away_mm": away}
    if why:
        P = np.array([p for p, _ in b["spots"]] + [x for x in b["X"][b["both"]]] + [b["X"][i]])
        from scipy.spatial import cKDTree
        ok = cKDTree(P).query(b["X"])[0] > away
        peak["highest_away_mpa"] = float(vm[ok].max()) if ok.any() else None
    read = []
    if read_at_mm is not None:
        Q = np.asarray(read_at_mm, float)
        if Q.ndim != 2 or Q.shape[1:] != (3,) or not np.isfinite(Q).all():
            raise ValueError("read_at_mm must be a (k, 3) table of points in mm")
        for q in Q:
            where = (g["axes"][:2], (g["z0"], g["z0"] + g["t"])) if flat else ((0, 1, 2), None)
            (p, s, gap), (_, sa, _) = _read_at(b, q, *where), _read_at(a, q, *where)
            m = float(_mises(s))
            read.append({"at_mm": p, "distance_mm": float(np.linalg.norm(p - q)), "stress_mpa": s, "von_mises_mpa": m, "disagreement_percent": 100 * gap / max(m, 1e-300),
                         "change_percent": percent(m, float(_mises(sa))), "coarse_stress_mpa": sa})
    load = b["load"] if b["load"] is not None else -b["reactions"].sum(0)
    warn = list(shape.get("warnings", ())) if isinstance(shape, dict) else []
    warn += b["warnings"]
    if peak["undetermined"]:
        warn.append(f"the largest stress is not determined: {why}. A finer mesh makes it larger and larger; give the real radius there, or read the stress elsewhere")
    elif peak["disagreement_percent"] > 10 or abs(grow) > 5:
        warn.append(f"the mesh is coarse at the largest stress (elements differ by {peak['disagreement_percent']:.0f} %, change to the finer mesh {grow:+.0f} %); use a smaller edge_mm")
    if flat:
        size = np.zeros(3)
        size[list(g["axes"])] = (*todo.size2, g["t"])
        vol = g["t"] * (_plane._area(todo.loops[0].P) + sum(_plane._area(L.P) for L in todo.loops[1:]))
    else:
        size = g["size"]
        vol = float(np.einsum("ij,ij->i", g["V"][g["F"][:, 0]], np.cross(g["V"][g["F"][:, 1]], g["V"][g["F"][:, 2]])).sum() / 6)
    imb = float(np.linalg.norm(b["reactions"].sum(0) + load)) if flat else b["imbalance"]
    return {"method": "plane_stress" if flat else "solid", "method_reason": g["why"] if method == "auto" or flat else "method='solid' was asked for", "size_mm": size, "volume_mm3": float(vol),
            "thickness_mm": g["t"] if flat else None, "nodes_mm": b["X"], "elements": b["T"], "displacement_mm": b["U"], "stress_mpa": b["S"], "von_mises_mpa": vm, "disagreement_mpa": b["gap"],
            "peak": peak, "read": read, "largest_displacement_mm": float(np.linalg.norm(b["U"], axis=1).max()), "reactions_n": b["reactions"], "load_n": load, "force_imbalance_n": imb,
            "torque_imbalance_nmm": b["moment"], "young_mpa": E, "poisson": nu, "coarse": {"nodes": len(a["X"]), "peak_von_mises_mpa": float(vma[ia]), "at_mm": a["X"][ia]},
            "edge_mm": b["edge"], "warnings": warn, "not_checked": list(_NOT_CHECKED)}
