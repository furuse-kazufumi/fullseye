"""Unfold a curved surface mesh flat (as-rigid-as-possible), with maps of how much each part was stretched, and the
mapping both ways between the flat picture and the 3-D surface: for can labels, weld lines, sheet-metal blanks.

``mesh_unfold(vertices, faces, *, iters=60)``: the mesh must be one piece with one boundary (a disk: a tube or a
closed surface has to be cut first). Each triangle is laid flat as nearly as possible with its own shape and size
(as-rigid-as-possible: a rotation per triangle, then one linear solve for all vertices, repeated), starting from a
fold-free layout (the boundary on a circle, the rest by averaging its neighbours). A surface that unrolls (a
cylinder, a cone, a bent sheet) comes out with every length kept; one that does not (a sphere, a dent) is stretched
somewhere, and the result says where and how much.

Returns ``uv`` (V, 2) in the mesh's units, turned so that the flat's longest direction lies along x and its
lowest corner is at (0, 0) (a turn and a shift, never a mirror: the flat is seen from the side the faces' normals
point to), and per face: ``area_ratio`` (flat over 3-D), ``stretch_max`` and
``stretch_min`` (the largest and smallest change of length in any direction, 1 = none), ``angle_distortion``
(``stretch_max / stretch_min``, 1 = angles kept), ``flipped`` (the triangle turned over in the flat: a fold), with
summaries and notes.

``mesh_unfold_to_3d(result, uv_points)`` and ``mesh_unfold_to_flat(result, points)`` map points both ways (by the
triangle they fall in, with barycentric weights); ``mesh_unfold_raster(result, mm_per_px)`` gives, for each pixel of
a flat picture, the 3-D point and face it shows (``-1`` outside the unfolded shape).

Solved with numpy only (conjugate gradients on the mesh's cotangent Laplacian), for meshes up to some 10^5
vertices.
"""
from __future__ import annotations

import math

import numpy as np


def _mesh(vertices, faces, op):
    V = np.asarray(vertices, dtype=np.float64)
    F = np.asarray(faces)
    if V.ndim != 2 or V.shape[1] != 3 or len(V) < 3 or not np.all(np.isfinite(V)):
        raise ValueError("%s: vertices must be finite (n, 3) (got shape %s)" % (op, V.shape))
    if F.ndim != 2 or F.shape[1] != 3 or len(F) < 1 or not np.issubdtype(F.dtype, np.integer) or \
            F.min() < 0 or F.max() >= len(V):
        raise ValueError("%s: faces must be (m, 3) vertex indices into vertices" % op)
    F = F.astype(np.int64)
    a = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    if np.any(a <= 1e-14 * max(np.ptp(V, axis=0).max(), 1.0) ** 2):
        raise ValueError("%s: the mesh has faces of no area" % op)
    used = np.zeros(len(V), bool)
    used[F.ravel()] = True
    if not used.all():
        raise ValueError("%s: %d vertices belong to no face" % (op, int((~used).sum())))
    return V, F


def _edges(F):
    """Each undirected edge with the faces on it -> (edges (E, 2), count per edge)."""
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    e.sort(axis=1)
    u, inv, cnt = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    return u, cnt


def _boundary_loops(F):
    """Ordered boundary loops, from the directed edges that have no twin."""
    he = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    s = set(map(tuple, he.tolist()))
    nxt = {}
    for a, b in he.tolist():
        if (b, a) not in s:
            if a in nxt:
                raise ValueError("a vertex where the boundary touches itself")
            nxt[a] = b
    loops = []
    seen = set()
    for start in list(nxt):
        if start in seen:
            continue
        loop = [start]
        seen.add(start)
        v = nxt[start]
        while v != start:
            if v in seen or v not in nxt:
                raise ValueError("a boundary that does not close")
            loop.append(v)
            seen.add(v)
            v = nxt[v]
        loops.append(np.array(loop))
    return loops


def _local_frames(V, F):
    """Each triangle in its own 2-D frame: x (m, 3, 2) with the first vertex at 0."""
    p0, p1, p2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    e1 = p1 - p0
    l1 = np.linalg.norm(e1, axis=1)
    ax = e1 / l1[:, None]
    n = np.cross(e1, p2 - p0)
    ay = np.cross(n / np.linalg.norm(n, axis=1, keepdims=True), ax)
    x = np.zeros((len(F), 3, 2))
    x[:, 1, 0] = l1
    x[:, 2, 0] = np.sum((p2 - p0) * ax, axis=1)
    x[:, 2, 1] = np.sum((p2 - p0) * ay, axis=1)
    return x


def _cot(x):
    """Cotangent of the angle at each corner (m, 3) of flat triangles x (m, 3, 2)."""
    c = np.empty(x.shape[:2])
    for k in range(3):
        a = x[:, (k + 1) % 3] - x[:, k]
        b = x[:, (k + 2) % 3] - x[:, k]
        c[:, k] = np.sum(a * b, axis=1) / np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    return c


class _Laplace:
    """Matrix-free cotangent Laplacian with one vertex pinned."""

    def __init__(self, F, cot, nv, pin):
        # edge (i, j) opposite corner k gets cot[k] / 2
        rows, cols, w = [], [], []
        for k in range(3):
            i, j = F[:, (k + 1) % 3], F[:, (k + 2) % 3]
            rows += [i, j]
            cols += [j, i]
            w += [0.5 * cot[:, k], 0.5 * cot[:, k]]
        self.r = np.concatenate(rows)
        self.c = np.concatenate(cols)
        self.w = np.concatenate(w)
        self.d = np.zeros(nv)
        np.add.at(self.d, self.r, self.w)
        self.nv = nv
        self.pin = pin

    def mul(self, x):
        y = self.d[:, None] * x
        for k in range(x.shape[1]):
            y[:, k] -= np.bincount(self.r, weights=self.w * x[self.c, k], minlength=self.nv)
        y[self.pin] = x[self.pin]
        return y

    def solve(self, b, x0, tol=1e-10, maxit=2000):
        b = b.copy()
        b[self.pin] = x0[self.pin]
        x = x0.copy()
        r = b - self.mul(x)
        dinv = 1.0 / np.where(self.d > 0, self.d, 1.0)
        dinv[self.pin] = 1.0
        z = dinv[:, None] * r
        p = z.copy()
        rz = np.sum(r * z, axis=0)
        bn = np.linalg.norm(b, axis=0) + 1e-300
        for _ in range(maxit):
            Ap = self.mul(p)
            alpha = rz / np.maximum(np.sum(p * Ap, axis=0), 1e-300)
            x += alpha * p
            r -= alpha * Ap
            if np.all(np.linalg.norm(r, axis=0) < tol * bn):
                break
            z = dinv[:, None] * r
            rz_new = np.sum(r * z, axis=0)
            p = z + (rz_new / np.maximum(rz, 1e-300)) * p
            rz = rz_new
        return x


def _tutte(V, F, loop):
    """A fold-free start: the boundary on a circle by arc length, the inside by averaging neighbours."""
    nv = len(V)
    seg = np.linalg.norm(V[np.roll(loop, -1)] - V[loop], axis=1)
    L = float(seg.sum())
    ang = 2 * math.pi * np.concatenate([[0.0], np.cumsum(seg)[:-1]]) / L
    rad = L / (2 * math.pi)
    uv = np.zeros((nv, 2))
    uv[loop] = rad * np.column_stack([np.cos(ang), np.sin(ang)])
    fixed = np.zeros(nv, bool)
    fixed[loop] = True
    e, _ = _edges(F)
    r_ = np.concatenate([e[:, 0], e[:, 1]])
    c_ = np.concatenate([e[:, 1], e[:, 0]])
    deg = np.bincount(r_, minlength=nv).astype(float)
    free = ~fixed

    def mul(z):                                   # (D - A) z on the free vertices, the fixed ones held at 0
        y = deg[:, None] * z
        for k in range(2):
            y[:, k] -= np.bincount(r_, weights=z[c_, k], minlength=nv)
        y[fixed] = 0.0
        return y

    b = -mul(np.where(fixed[:, None], uv, 0.0))   # moves the fixed boundary to the right-hand side
    b[fixed] = 0.0
    z = np.zeros((nv, 2))
    r = b - mul(z)
    p = r.copy()
    rr = np.sum(r * r, axis=0)
    bn = np.linalg.norm(b, axis=0) + 1e-300
    for _ in range(5000):
        Ap = mul(p)
        al = rr / np.maximum(np.sum(p * Ap, axis=0), 1e-300)
        z += al * p
        r -= al * Ap
        rn = np.sum(r * r, axis=0)
        if np.all(np.sqrt(rn) < 1e-12 * bn):
            break
        p = r + (rn / np.maximum(rr, 1e-300)) * p
        rr = rn
    uv = np.where(free[:, None], z, uv)
    return uv


def _jacobians(uv, F, x):
    """2x2 map from each triangle's own frame to the flat."""
    U = uv[F]
    du = np.stack([U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]], axis=2)          # (m, 2, 2) columns
    dx = np.stack([x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]], axis=2)
    return du @ np.linalg.inv(dx)


def mesh_unfold(vertices, faces, *, iters=60, tol=1e-7, noise_mm=None):
    """Unfold a disk-like mesh flat, as rigid as possible -> dict (see the module).

    ``iters``: the most local/global rounds (stops earlier when the flat changes by less than ``tol`` times the
    mesh's size). ``noise_mm``: the scatter of the vertices (per axis), when known: noise lengthens every path along
    the edges by about ``2 noise^2 / edge^2`` (relative), and the result says by how much.

    The flat is the mesh's: where the mesh stands for a smooth surface, a path across bends of ``theta`` between
    neighbouring faces is shorter than on the smooth surface by about ``theta^2 / 24``; ``summary`` gives the
    largest such shortening (``chord_shortening_max``) and a note says so above 0.1 %. Returns ``uv``, ``faces``, ``vertices``, ``area_ratio``, ``stretch_max``, ``stretch_min``,
    ``angle_distortion``, ``flipped``, ``summary`` (largest and area-weighted values, total area flat over 3-D),
    ``iters_used``, ``notes`` and ``checked``.
    """
    op = "mesh_unfold"
    V, F = _mesh(vertices, faces, op)
    try:
        loops = _boundary_loops(F)
    except ValueError as e:
        raise ValueError("%s: %s; the mesh must be one piece with one boundary" % (op, e)) from None
    e, cnt = _edges(F)
    if np.any(cnt > 2):
        raise ValueError("%s: an edge is shared by more than two faces (not a surface)" % op)
    chi = len(V) - len(e) + len(F)
    if len(loops) != 1 or chi != 1:
        raise ValueError("%s: the mesh has %d boundaries (Euler characteristic %d); it must be a disk, one piece with "
                         "one boundary: cut a tube along a line from one rim to the other, or a closed surface open"
                         % (op, len(loops), chi))
    x = _local_frames(V, F)
    cot = _cot(x)
    size = float(np.linalg.norm(np.ptp(V, axis=0)))
    loop = loops[0]
    uv = _tutte(V, F, loop)
    pin = int(loop[0])
    lap = _Laplace(F, cot, len(V), pin)
    used = 0
    for it in range(int(iters)):
        used = it + 1
        J = _jacobians(uv, F, x)
        u_, _, vt = np.linalg.svd(J)
        R = u_ @ vt
        bad = np.linalg.det(R) < 0
        if bad.any():
            u_[bad, :, 1] *= -1
            R[bad] = u_[bad] @ vt[bad]
        # right-hand side: sum over the triangle's edges of cot/2 * R (x_i - x_j)
        b = np.zeros((len(V), 2))
        for k in range(3):
            i, j = F[:, (k + 1) % 3], F[:, (k + 2) % 3]
            dx = x[:, (k + 1) % 3] - x[:, (k + 2) % 3]
            rhs = 0.5 * cot[:, k, None] * np.einsum("mab,mb->ma", R, dx)
            for c_ in range(2):
                b[:, c_] += np.bincount(i, weights=rhs[:, c_], minlength=len(V))
                b[:, c_] -= np.bincount(j, weights=rhs[:, c_], minlength=len(V))
        new = lap.solve(b, uv, tol=1e-8, maxit=400)      # warm start: each round moves the flat a little
        change = float(np.max(np.linalg.norm(new - uv, axis=1)))
        uv = new
        if change < tol * size:
            break
    # lay the flat along its own axes (longest direction along x), corner at 0: a turn, never a mirror
    c = uv.mean(0)
    w_, vec = np.linalg.eigh(np.cov((uv - c).T))
    ax = vec[:, ::-1]
    if np.linalg.det(ax) < 0:
        ax[:, 1] *= -1
    uv = (uv - c) @ ax
    uv -= uv.min(0)
    J = _jacobians(uv, F, x)
    sv = np.linalg.svd(J, compute_uv=False)
    smax, smin = sv[:, 0], sv[:, 1]
    det = np.linalg.det(J)
    flipped = det < 0
    area3 = 0.5 * np.abs(x[:, 1, 0] * x[:, 2, 1] - x[:, 1, 1] * x[:, 2, 0])
    ar = np.abs(det)
    w = area3 / area3.sum()
    notes = []
    if flipped.any():
        notes.append("%d triangles turned over in the flat: the surface folds there; the mapping is not one to one"
                     % int(flipped.sum()))
    worst = float(max(np.max(smax) - 1, 1 - np.min(smin)))
    if worst > 0.01:
        notes.append("the surface does not unroll: lengths change by up to %.1f %% (area-weighted %.2f %%), most "
                     "where stretch_max and stretch_min are far from 1" % (100 * worst,
                                                                       100 * float(np.sum(w * np.maximum(smax - 1, 1 - smin)))))
    if used == int(iters):
        notes.append("stopped after %d rounds before settling (change %.2g of the size): raise iters" % (used,
                                                                                                    change / size))
    # what the mesh itself can not show: a polygon is shorter than the smooth surface it stands for, and noise
    # lengthens paths along the edges
    n3 = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    n3 /= np.linalg.norm(n3, axis=1, keepdims=True)
    he = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    hf = np.tile(np.arange(len(F)), 3)
    key = np.minimum(he[:, 0], he[:, 1]) * len(V) + np.maximum(he[:, 0], he[:, 1])
    order = np.argsort(key, kind="stable")
    ks = key[order]
    pair = np.nonzero(ks[1:] == ks[:-1])[0]
    if len(pair):
        fa, fb = hf[order[pair]], hf[order[pair + 1]]
        theta = np.arccos(np.clip(np.sum(n3[fa] * n3[fb], axis=1), -1, 1))
        chord = float(np.max(theta) ** 2 / 24)
    else:
        theta, chord = np.zeros(1), 0.0
    if chord > 0.001:
        notes.append("if the mesh stands for a smooth surface, lengths across its bends (up to %.1f deg between "
                     "neighbouring faces) are short of the smooth surface's by up to %.2f %%: use a finer mesh"
                     % (math.degrees(float(np.max(theta))), 100 * chord))
    noise_bias = None
    if noise_mm is not None:
        sd = float(noise_mm)
        if not (sd >= 0 and math.isfinite(sd)):
            raise ValueError("%s: noise_mm must be 0 or more" % op)
        el = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
        noise_bias = float(2 * sd ** 2 / np.percentile(el, 10) ** 2)
        if noise_bias > 0.001:
            notes.append("vertex noise of %.3g lengthens paths along the shorter edges (%.3g long) by about %.2f %%: "
                         "smooth the mesh or use longer edges" % (sd, float(np.percentile(el, 10)), 100 * noise_bias))
    summary = {"stretch_max": float(np.max(smax)), "stretch_min": float(np.min(smin)),
               "angle_distortion_max": float(np.max(smax / smin)),
               "area_ratio_min": float(np.min(ar)), "area_ratio_max": float(np.max(ar)),
               "length_change_weighted": float(np.sum(w * np.maximum(smax - 1, 1 - smin))),
               "area_total_ratio": float(np.sum(ar * area3) / area3.sum()),
               "chord_shortening_max": chord, "noise_lengthening": noise_bias}
    return {"uv": uv, "faces": F, "vertices": V, "area_ratio": ar, "stretch_max": smax, "stretch_min": smin,
            "angle_distortion": smax / smin, "flipped": flipped, "summary": summary, "iters_used": used,
            "notes": notes, "checked": ["as-rigid-as-possible, %d vertices, %d faces, %d rounds" % (len(V), len(F),
                                                                                                 used)]}


def _locate(P, A, B, C):
    """For points P (k, 2) and triangles (m, 2): the triangle holding each point and its barycentric weights
    (-1 where none)."""
    k = len(P)
    tri = np.full(k, -1, np.int64)
    bary = np.full((k, 3), np.nan)
    step = max(1, 4_000_000 // max(len(A), 1))
    v0, v1 = B - A, C - A
    d00 = np.sum(v0 * v0, 1)
    d01 = np.sum(v0 * v1, 1)
    d11 = np.sum(v1 * v1, 1)
    den = d00 * d11 - d01 * d01
    lo = np.minimum(np.minimum(A, B), C)
    hi = np.maximum(np.maximum(A, B), C)
    for s in range(0, k, step):
        q = P[s:s + step]
        inbox = np.all((q[:, None] >= lo[None] - 1e-12) & (q[:, None] <= hi[None] + 1e-12), axis=2)
        ii, jj = np.nonzero(inbox)
        if len(ii) == 0:
            continue
        v2 = q[ii] - A[jj]
        d20 = np.sum(v2 * v0[jj], 1)
        d21 = np.sum(v2 * v1[jj], 1)
        b1 = (d11[jj] * d20 - d01[jj] * d21) / den[jj]
        b2 = (d00[jj] * d21 - d01[jj] * d20) / den[jj]
        b0 = 1 - b1 - b2
        ok = (b0 >= -1e-9) & (b1 >= -1e-9) & (b2 >= -1e-9)
        ii, jj, b0, b1, b2 = ii[ok], jj[ok], b0[ok], b1[ok], b2[ok]
        tri[s + ii] = jj
        bary[s + ii] = np.column_stack([b0, b1, b2])
    return tri, bary


def _result(result, op):
    if not isinstance(result, dict) or any(k not in result for k in ("uv", "faces", "vertices")):
        raise ValueError("%s: result must come from mesh_unfold" % op)
    return np.asarray(result["uv"]), np.asarray(result["faces"]), np.asarray(result["vertices"])


def mesh_unfold_to_3d(result, uv_points):
    """Points on the flat -> (points (k, 3), face (k,)): NaN and -1 outside the unfolded shape."""
    op = "mesh_unfold_to_3d"
    uv, F, V = _result(result, op)
    P = np.asarray(uv_points, dtype=np.float64).reshape(-1, 2)
    tri, bary = _locate(P, uv[F[:, 0]], uv[F[:, 1]], uv[F[:, 2]])
    ok = tri >= 0
    out = np.full((len(P), 3), np.nan)
    t = tri[ok]
    out[ok] = (bary[ok, 0, None] * V[F[t, 0]] + bary[ok, 1, None] * V[F[t, 1]] + bary[ok, 2, None] * V[F[t, 2]])
    return out, tri


def mesh_unfold_to_flat(result, points):
    """3-D points on (or near) the surface -> (points on the flat (k, 2), face (k,), distance to the surface (k,)).
    Each point goes to the nearest point of the nearest triangle, and through that triangle's weights to the flat."""
    op = "mesh_unfold_to_flat"
    uv, F, V = _result(result, op)
    P = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    out = np.empty((len(P), 2))
    face = np.empty(len(P), np.int64)
    dist = np.empty(len(P))
    step = max(1, 2_000_000 // len(F))
    for s in range(0, len(P), step):
        q = P[s:s + step]
        best = np.full(len(q), np.inf)
        bt = np.zeros(len(q), np.int64)
        bw = np.zeros((len(q), 3))
        e0, e1 = B - A, C - A
        d00, d01, d11 = np.sum(e0 * e0, 1), np.sum(e0 * e1, 1), np.sum(e1 * e1, 1)
        den = d00 * d11 - d01 * d01
        v2 = q[:, None] - A[None]
        d20 = np.sum(v2 * e0[None], 2)
        d21 = np.sum(v2 * e1[None], 2)
        b1 = (d11 * d20 - d01 * d21) / den
        b2 = (d00 * d21 - d01 * d20) / den
        # clamp into the triangle (a projection that is good enough for points near the surface)
        b1c = np.clip(b1, 0, 1)
        b2c = np.clip(b2, 0, 1)
        sm = b1c + b2c
        over = sm > 1
        sm = np.where(over, sm, 1.0)
        b1c = np.where(over, b1c / sm, b1c)
        b2c = np.where(over, b2c / sm, b2c)
        X = A[None] + b1c[..., None] * e0[None] + b2c[..., None] * e1[None]
        d = np.linalg.norm(X - q[:, None], axis=2)
        j = np.argmin(d, axis=1)
        r = np.arange(len(q))
        best, bt = d[r, j], j
        bw = np.column_stack([1 - b1c[r, j] - b2c[r, j], b1c[r, j], b2c[r, j]])
        out[s:s + step] = (bw[:, 0, None] * uv[F[bt, 0]] + bw[:, 1, None] * uv[F[bt, 1]] +
                           bw[:, 2, None] * uv[F[bt, 2]])
        face[s:s + step] = bt
        dist[s:s + step] = best
    return out, face, dist


def mesh_unfold_raster(result, mm_per_px):
    """A flat picture's grid -> dict with ``points`` (H, W, 3) on the surface for each pixel (NaN outside),
    ``face`` (H, W; -1 outside), ``x_mm``, ``y_mm`` (the grid's coordinates) and ``stretch_max`` per pixel."""
    op = "mesh_unfold_raster"
    uv, F, V = _result(result, op)
    p = float(mm_per_px)
    if not p > 0:
        raise ValueError("%s: mm_per_px must be above 0" % op)
    lo, hi = uv.min(0), uv.max(0)
    x = np.arange(lo[0], hi[0] + 1e-9, p)
    y = np.arange(lo[1], hi[1] + 1e-9, p)
    if x.size * y.size > 32_000_000:
        raise ValueError("%s: the picture would be %d x %d px; raise mm_per_px" % (op, y.size, x.size))
    Y, X = np.meshgrid(y, x, indexing="ij")
    pts, tri = mesh_unfold_to_3d(result, np.column_stack([X.ravel(), Y.ravel()]))
    sm = np.full(tri.shape, np.nan)
    if "stretch_max" in result:
        ok = tri >= 0
        sm[ok] = np.asarray(result["stretch_max"])[tri[ok]]
    return {"points": pts.reshape(Y.shape + (3,)), "face": tri.reshape(Y.shape), "x_mm": x, "y_mm": y,
            "stretch_max": sm.reshape(Y.shape)}
