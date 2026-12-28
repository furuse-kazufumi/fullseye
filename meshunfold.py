# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Unfold a curved surface mesh flat, with maps of the stretch and the way back: inspect a curved part as a flat picture,
or get the cutting pattern of sheet metal, cloth and labels.

The usual order::

    V, F = fullseye.ledger.weld_vertices(V, F)            # an STL has every corner several times
    V, F = mesh_cut_open(V, F)                            # only for a tube: a can, a pipe, a sleeve
    flat = mesh_unfold(V, F, up=(0, 0, 1))                # flat["uv"], where it is stretched, flat["notes"]
    pic = mesh_unfold_raster(flat, 0.1, values=height)    # a flat picture, seen from the side the normals point to
    # ... any 2-D inspection on pic["image"] gives pixels (row, col) ...
    mesh_unfold_to_3d(flat, pixels, grid=pic)             # where they are on the part
    pic["px_area_mm2"][mask].sum()                        # the area on the part, the stretch taken out
    mesh_unfold_length(flat, path, grid=pic)              # the length on the part, the stretch taken out

``mesh_unfold`` keeps every triangle as nearly rigid as it can (Liu et al. 2008, as-rigid-as-possible: a rotation per
triangle, then one linear solve for all vertices, repeated), starting from the least-squares conformal flat (Levy et al.
2002), which is already exact for a surface that unrolls: a cylinder, a cone, a bent sheet. Any other surface (a sphere,
a dent, a pressed corner) is stretched somewhere; the result says where and how much.

What opens flat: one piece with one outer edge. Holes are left open. A tube has two rims and no outer edge; it is
told from a plate with a hole by how much the boundary turns along itself (a hole in a flat sheet turns by -360 degrees,
the rim of a tube by 0) and has to be cut first (``mesh_cut_open``).

Lengths are in the unit of the vertices (the names say mm).
"""
from __future__ import annotations

import math
import warnings

import numpy as np

from lazy_optional import lazy_attribute
from lazy_scipy import sparse

cKDTree = lazy_attribute("scipy.spatial", "cKDTree")
splu = lazy_attribute("scipy.sparse.linalg", "splu")
connected_components = lazy_attribute("scipy.sparse.csgraph", "connected_components")
dijkstra = lazy_attribute("scipy.sparse.csgraph", "dijkstra")

__all__ = ["mesh_cut_open", "mesh_unfold", "mesh_unfold_length", "mesh_unfold_raster", "mesh_unfold_to_3d", "mesh_unfold_to_flat"]

_HOLE_TURN = -1.5 * math.pi      # a boundary that turns by less than this goes round a hole, not round a tube
_LITTLE = 1e-4                    # folds in less than this part of the area (single thin triangles) do not make the flat unusable
_MAX_PX = 16_000_000


# ---------------------------------------------------------------- the mesh
def _mesh(vertices, faces, op):
    V = np.asarray(vertices)
    if V.dtype.kind not in "fiu" or V.ndim != 2 or V.shape[1] != 3 or len(V) < 3 or not np.all(np.isfinite(V)):
        raise ValueError("%s: vertices must be finite numbers (n, 3) (got shape %s)" % (op, V.shape))
    F = np.asarray(faces)
    if F.ndim != 2 or F.shape[1] != 3 or len(F) < 1 or F.dtype.kind not in "iu" or F.min() < 0 or F.max() >= len(V):
        raise ValueError("%s: faces must be (m, 3) whole numbers, each a row of vertices" % op)
    V, F = V.astype(np.float64), F.astype(np.int64)
    P = V[F]
    e = np.linalg.norm(P - np.roll(P, 1, axis=1), axis=2).max(1)
    a = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
    bad = int(np.count_nonzero(a <= 1e-9 * e * e))
    if bad:
        raise ValueError("%s: %d of %d faces have no area (a corner twice, or three corners in a line); weld_vertices removes the "
                         "ones with a corner twice, mesh_isotropic_remesh makes even triangles" % (op, bad, len(F)))
    return V, F


def _edge_pairs(F, n):
    """The edges -> (key per half-edge sorted, order, number of faces per half-edge); half-edge h is face h % m, corner h // m."""
    a, b = F.T.ravel(), np.roll(F, -1, axis=1).T.ravel()
    key = np.minimum(a, b) * n + np.maximum(a, b)
    order = np.argsort(key, kind="stable")
    return a, b, key[order], order


def _surface(V, F, op):
    """Check that the mesh is one evenly wound sheet -> dict with the boundary loops and the pairs of faces at each edge."""
    m, n = len(F), len(V)
    a, b, key, order = _edge_pairs(F, n)
    _, start, count = np.unique(key, return_index=True, return_counts=True)
    if count.max() > 2:
        raise ValueError("%s: %d edges are shared by more than two faces, so this is not one sheet (a wall with two sides? keep one "
                         "side)" % (op, int((count > 2).sum())))
    two = start[count == 2]
    h, g = order[two], order[two + 1]
    if np.any(a[h] == a[g]):
        f, k, turned = h % m, g % m, a[h] == a[g]                    # each face twice, once per side; one-sided when a walk joins the two
        i, j = np.r_[f, f + m], np.r_[np.where(turned, k + m, k), np.where(turned, k, k + m)]
        lab = connected_components(sparse.coo_matrix((np.ones(len(i)), (i, j)), (2 * m, 2 * m)), directed=False)[1]
        if np.any(lab[:m] == lab[m:]):
            raise ValueError("%s: the surface has only one side (a Moebius strip), so no winding of the faces fits; leave out a row of faces from "
                             "edge to edge, then pass orient_consistent(vertices, faces)[0] as the faces" % op)
        raise ValueError("%s: %d edges have faces wound in opposite ways; pass orient_consistent(vertices, faces)[0] as the faces"
                         % (op, int((a[h] == a[g]).sum())))
    k, lab = connected_components(sparse.coo_matrix((np.ones(len(h)), (h % m, g % m)), (m, m)), directed=False)
    if k > 1:
        size = np.sort(np.bincount(lab))[::-1]
        hint = "weld_vertices joins corners that lie on each other" if size[0] <= 2 else "components gives the pieces one by one"
        raise ValueError("%s: the mesh is %d separate pieces (the largest has %d of %d faces); %s" % (op, k, size[0], m, hint))
    rim = order[start[count == 1]]
    nxt = dict(zip(a[rim].tolist(), b[rim].tolist()))
    if len(nxt) < len(rim):
        raise ValueError("%s: the boundary touches itself at %d vertices; remove the faces that hang on by one corner"
                         % (op, len(rim) - len(nxt)))
    loops = []
    while nxt:
        v = first = next(iter(nxt))
        loop = []
        while v in nxt:
            loop.append(v)
            v = nxt.pop(v)
        if v != first:
            raise ValueError("%s: a boundary does not close" % op)
        loops.append(np.array(loop))
    used = np.bincount(F.ravel(), minlength=n) > 0
    handles = (2 - len(loops) - (int(used.sum()) - len(start) + m)) // 2
    P = V[F]
    ang = np.empty((m, 3))
    for c in range(3):
        u, w = P[:, (c + 1) % 3] - P[:, c], P[:, (c + 2) % 3] - P[:, c]
        ang[:, c] = np.arctan2(np.linalg.norm(np.cross(u, w), axis=1), np.sum(u * w, 1))
    around = np.bincount(F.ravel(), ang.ravel(), n)
    turn = np.array([float(np.sum(math.pi - around[p])) for p in loops])
    length = np.array([float(np.linalg.norm(V[p] - V[np.roll(p, -1)], axis=1).sum()) for p in loops])
    # the outer edge or the rims of a tube, against holes
    outer = np.flatnonzero(turn > _HOLE_TURN)
    if len(outer) == 0 and len(loops):
        outer = np.array([int(np.argmax(length))])
    return {"loops": loops, "length": length, "turn": turn, "outer": outer, "handles": handles, "used": used, "a": a, "b": b, "h": h, "g": g}


def _refuse_closed(s, op):
    if not s["loops"]:
        raise ValueError("%s: the mesh is closed, it has no edge to open it at; take the side you want with mesh_cut_by_plane, or drop "
                         "faces" % op)
    if s["handles"] > 0:
        raise ValueError("%s: the mesh has %d handles (like the grip of a mug); cut out the part to unfold" % (op, s["handles"]))


def mesh_cut_open(vertices, faces, *, near=None, holes=False):
    """筒の形のメッシュ(缶・管・コップ)を縁から縁まで切り開き、平らに広げられる形にする。

    Cut a tube open along its edges, from rim to rim, so that it can be unfolded -> (vertices, faces).

    For a can, a pipe, a sleeve, a cone without its tip. The cut runs along the shortest way over the mesh's edges, or through the
    vertex nearest to ``near`` (x, y, z): put it where nothing is to be inspected. The vertices on the cut are doubled: the rows of
    ``vertices`` stay where they were and the doubles are added at the end, so values per vertex are carried over by
    ``values[index]`` with the index of the nearest old vertex, and the faces keep their order.

    A branched pipe is cut once per extra rim. Holes are not cut to, unless ``holes=True``: for a wide cone with its tip missing, where the
    middle hole keeps the surface from opening. A mesh that already opens flat comes back unchanged. A closed
    mesh is refused: it has no rim to start at.
    """
    op = "mesh_cut_open"
    V, F = _mesh(vertices, faces, op)
    if near is not None:
        near = np.asarray(near, dtype=np.float64)
        if near.shape != (3,) or not np.all(np.isfinite(near)):
            raise ValueError("%s: near must be one point (x, y, z)" % op)
    while True:
        s = _surface(V, F, op)
        _refuse_closed(s, op)
        rims = s["loops"] if holes else [s["loops"][i] for i in s["outer"]]
        if len(rims) < 2:
            return V, F
        n = len(V)
        e = np.unique(np.sort(np.c_[s["a"], s["b"]], axis=1), axis=0)
        on_edge = np.zeros(n, bool)
        on_edge[np.concatenate(s["loops"])] = True
        ends = np.zeros(n, bool)
        ends[np.concatenate(rims)] = True
        blocked = on_edge & ~ends                                   # never through the edge of a hole
        rim = np.full(n, -1)
        for i, loop in enumerate(rims):
            rim[loop] = i
        e = e[~blocked[e].any(1) & ~(ends[e].all(1) & (rim[e[:, 0]] == rim[e[:, 1]]))]       # one edge may lead from rim to rim
        w = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)
        graph = sparse.coo_matrix((w, (e[:, 0], e[:, 1])), (n, n)).tocsr()
        other = rim > 0

        def way(source, goal):
            keep = ~ends                                            # a rim may only be the end of the way
            keep[source] = True
            keep[goal] = True
            d = sparse.diags(keep.astype(np.float64))
            dist, back, _ = dijkstra(d @ graph @ d, directed=False, indices=source, return_predecessors=True, min_only=True)
            v = int(goal[np.argmin(dist[goal])])
            if not np.isfinite(dist[v]):
                return None
            path = [v]
            while back[path[-1]] >= 0:
                path.append(int(back[path[-1]]))
            return path[::-1]

        def shortest():
            path = way(rims[0], np.flatnonzero(other))
            if path is None:
                raise ValueError("%s: no way along the edges from rim to rim that keeps clear of the holes; use a finer mesh" % op)
            return path

        if near is None:
            path = shortest()
        else:
            free = np.flatnonzero(s["used"] & ~blocked)
            free = free[np.argsort(np.linalg.norm(V[free] - near, axis=1), kind="stable")]
            for p in free[:20]:                                     # a vertex in a dead end has no cut through it: take the next one
                if ends[p]:                                         # on a rim, also after a first cut through it
                    path = way(np.flatnonzero(ends & np.all(V == V[p], axis=1)), np.flatnonzero(ends & (rim != rim[p])))
                else:
                    path = _two_ways(e, w, n, rim, int(p))
                if path is not None:
                    break
            else:
                path = shortest()
                p = path[int(np.argmin(np.linalg.norm(V[path] - near, axis=1)))]
            if np.any(V[p] != V[free[0]]):
                warnings.warn("%s: no cut from rim to rim can pass the vertex nearest to near; it passes (%.4g, %.4g, %.4g) instead" % ((op,) + tuple(V[p])),
                              RuntimeWarning, stacklevel=2)
        V, F = _split(V, F, s, np.array(path))


def _two_ways(e, w, n, rim, p):
    """The shortest pair of ways from vertex p to rim 0 and to any other rim that share only p -> the path from rim to rim, or None.

    A flow of two units from p through vertices that take one each (Suurballe 1974): the second way may take back a part of the first.
    """
    end = 2 * n + 2
    u, v = np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]]
    k = (rim[u] < 0) & (v != p)
    inside, last = np.flatnonzero(rim < 0), np.flatnonzero(rim >= 0)
    # vertex v is entered at v and left at n + v; a rim leads to 2 n or 2 n + 1, and each of these once to the end
    i = np.r_[n + u[k], inside, last, 2 * n, 2 * n + 1]
    j = np.r_[v[k], n + inside, 2 * n + (rim[last] > 0), end, end]
    cost = np.r_[np.tile(w, 2)[k], np.zeros(len(inside) + len(last) + 2)] + 1e-9 * w.mean()    # above 0: a sparse 0 is no edge
    used = {}
    height = np.zeros(end + 1)
    for _ in range(2):
        A = sparse.csr_matrix((np.maximum(cost + height[i] - height[j], 1e-12 * w.mean()), (i, j)), (end + 1, end + 1))
        dist, back = dijkstra(A, directed=True, indices=n + p, return_predecessors=True)
        if not np.isfinite(dist[end]):
            return None
        way = [end]
        while way[-1] != n + p:
            way.append(int(back[way[-1]]))
        steps = set(zip(way[1:], way[:-1]))
        for a, b in steps:
            if (b, a) in used:
                del used[(b, a)]
            else:
                used[(a, b)] = True
        height = height + np.where(np.isfinite(dist), dist, dist[np.isfinite(dist)].max())
        turn = np.fromiter(((a, b) in steps for a, b in zip(i.tolist(), j.tolist())), bool, len(i))
        i, j, cost = np.where(turn, j, i), np.where(turn, i, j), np.where(turn, -cost, cost)
    follow = {}
    for a, b in used:
        follow.setdefault(a, []).append(b)
    parts = {}
    for b in follow[n + p]:
        path = [p]
        while b < 2 * n:
            if b < n:
                path.append(b)
            b = follow[b][0]
        parts[b] = path
    return parts[2 * n][::-1] + parts[2 * n + 1][1:]


def _split(V, F, s, path):
    """Double the vertices along the path: corners stay together when they meet across an edge that is not cut."""
    m, n = len(F), len(V)
    cut = np.sort(np.c_[path[:-1], path[1:]], axis=1) @ (n, 1)
    h, g, a, b = s["h"], s["g"], s["a"], s["b"]
    keep = ~np.isin(np.minimum(a[h], b[h]) * n + np.maximum(a[h], b[h]), cut)
    h, g = h[keep], g[keep]
    end = lambda x: (x // m + 1) % 3 * m + x % m                    # noqa: E731  the corner at the end of a half-edge
    i, j = np.r_[h, end(h)], np.r_[end(g), g]
    _, lab = connected_components(sparse.coo_matrix((np.ones(len(i)), (i, j)), (3 * m, 3 * m)), directed=False)
    vert = F.T.ravel()
    first = np.unique(lab, return_index=True)[1]                    # one corner per new vertex
    old = vert[first]
    order = np.argsort(old, kind="stable")
    double = np.r_[False, old[order][1:] == old[order][:-1]]
    new = np.empty(len(first), np.int64)
    new[order[~double]] = old[order[~double]]
    new[order[double]] = n + np.arange(int(double.sum()))
    return np.r_[V, V[old[order[double]]]], new[lab].reshape(3, m).T


# ---------------------------------------------------------------- flattening
def _local(V, F):
    """Each triangle laid in its own plane, as complex numbers (m, 3), the first corner at 0."""
    e, f = V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]
    l = np.linalg.norm(e, axis=1)
    return np.c_[np.zeros(len(F)), l, (np.sum(e * f, 1) + 1j * np.linalg.norm(np.cross(e, f), axis=1)) / l]


def _opposite(x):
    """Edge vectors opposite each corner, and the cotangent at each corner."""
    d = np.stack([x[:, (k + 1) % 3] - x[:, (k + 2) % 3] for k in range(3)], 1)
    cot = np.stack([(np.conj(-d[:, (k + 1) % 3]) * d[:, (k + 2) % 3]) for k in range(3)], 1)
    return d, cot.real / np.abs(cot.imag)


def _factor(A):
    return splu(A.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True})


def _laplace(F, w, n):
    i, j = np.roll(F, -1, axis=1).ravel(), np.roll(F, -2, axis=1).ravel()
    w = w.ravel()
    A = sparse.coo_matrix((np.r_[-w, -w], (np.r_[i, j], np.r_[j, i])), (n, n)).tocsr()
    return A - sparse.diags(np.asarray(A.sum(1)).ravel())


def _conformal(F, cot, loop, V):
    """Least-squares conformal flat with two vertices of the outer edge held (exact when the surface unrolls)."""
    n = len(V)
    L = _laplace(F, 0.5 * cot, n)
    # twice the signed area as a form in (x, y): sum of x_i y_j - x_j y_i over the outer and inner edges, which cancel inside
    i, j = F.ravel(), np.roll(F, -1, axis=1).ravel()
    S = sparse.coo_matrix((np.r_[np.full(len(i), 0.5), np.full(len(i), -0.5)], (np.r_[i, j], np.r_[j, i])), (n, n)).tocsr()
    S.eliminate_zeros()
    A = sparse.bmat([[L, -S], [S, L]]).tocsr()
    p = int(loop[0])
    q = int(loop[np.argmax(np.linalg.norm(V[loop] - V[p], axis=1))])
    if q == p:
        q = int(loop[len(loop) // 2])
    held = np.array([p, q, n + p, n + q])
    x = np.zeros(2 * n)
    x[q] = np.linalg.norm(V[q] - V[p])
    free = np.ones(2 * n, bool)
    free[held] = False
    x[free] = _factor(A[free][:, free]).solve(-(A[free][:, held] @ x[held]))
    return x[:n] + 1j * x[n:]


def _circle(F, loops, outer, V):
    """A start without folds: the outer edge on a circle, every other vertex the mean of its neighbours (Tutte), holes filled."""
    n = len(V)
    extra = [i for i in range(len(loops)) if i != outer]
    G = [F] + [np.c_[np.roll(loops[i], -1), loops[i], np.full(len(loops[i]), n + k)] for k, i in enumerate(extra)]
    G = np.concatenate(G)
    N = n + len(extra)
    loop = loops[outer]
    s = np.r_[0, np.cumsum(np.linalg.norm(V[np.roll(loop, -1)] - V[loop], axis=1))]
    z = np.zeros(N, complex)
    z[loop] = s[-1] / (2 * math.pi) * np.exp(2j * math.pi * s[:-1] / s[-1])
    A = _laplace(G, np.ones(G.shape), N)
    free = np.ones(N, bool)
    free[loop] = False
    if free.any():
        lu = _factor(A[free][:, free])
        rhs = -(A[free][:, loop] @ z[loop])
        z[free] = lu.solve(rhs.real) + 1j * lu.solve(rhs.imag)
    return z[:n]


def _rigid(F, d, cot, lu, z, iters, tol, size):
    """As-rigid-as-possible rounds from z, with Anderson mixing of the last steps -> (z, rounds, last change, energy)."""
    n = len(z)
    i, j = np.roll(F, -1, axis=1).ravel(), np.roll(F, -2, axis=1).ravel()
    w = 0.5 * cot

    def turn(z):
        u = z[np.roll(F, -1, axis=1)] - z[np.roll(F, -2, axis=1)]
        r = np.sum(w * np.conj(d) * u, axis=1)
        r = r / np.where(np.abs(r) > 0, np.abs(r), 1.0)
        return r, float(np.sum(w * np.abs(u - r[:, None] * d) ** 2))

    def step(r):
        t = (w * d * r[:, None]).ravel()
        b = np.bincount(i, t.real, n) - np.bincount(j, t.real, n) + 1j * (np.bincount(i, t.imag, n) - np.bincount(j, t.imag, n))
        out = np.zeros(n, complex)
        out[1:] = lu.solve(b.real[1:]) + 1j * lu.solve(b.imag[1:])
        return out

    z = z - z[0]
    r, energy = turn(z)
    old_g, old_f, change, used = [], [], np.inf, 0
    for used in range(1, iters + 1):
        g = step(r)
        f = g - z
        change = float(np.abs(f).max()) / size
        old_g, old_f = (old_g + [g])[-10:], (old_f + [f])[-10:]
        z, (r, now) = g, turn(g)
        if change < tol:
            break
        if len(old_f) > 1:                                           # mix; keep it only when it is better than the plain step
            D = np.stack([p - f for p in old_f[:-1]], 1)
            c = np.linalg.lstsq(np.r_[D.real, D.imag], -np.r_[f.real, f.imag], rcond=1e-10)[0]
            mixed = g + np.stack([p - g for p in old_g[:-1]], 1) @ c
            rm, em = turn(mixed)
            if em < now:
                z, r, now = mixed, rm, em
            else:
                old_g, old_f = old_g[-5:], old_f[-5:]               # a fresh start would take 3 times the rounds
        energy = now
    return z, used, change, energy


def _stretch(x, z, F):
    """The map of each triangle as z -> p z + q conj(z) -> (largest, smallest stretch, turned over, p, q)."""
    a, b = x[:, 1], x[:, 2]
    u, v = z[F[:, 1]] - z[F[:, 0]], z[F[:, 2]] - z[F[:, 0]]
    det = a * np.conj(b) - b * np.conj(a)
    p, q = (u * np.conj(b) - v * np.conj(a)) / det, (a * v - b * u) / det
    P, Q = np.abs(p), np.abs(q)
    return P + Q, np.abs(P - Q), P < Q, p, q


# ---------------------------------------------------------------- finding points in the flat
class _Cells:
    """Triangles of the flat sorted into square cells, to find the ones that hold a point."""

    def __init__(self, uv, F, V=None):
        self.T, self.V, self.F = uv[F], V, F
        lo, hi = self.T.min(1), self.T.max(1)
        self.lo = lo.min(0)
        ext = np.maximum(hi.max(0) - self.lo, 1e-300)
        self.size = max(math.sqrt(ext[0] * ext[1] / len(F)) * 1.5, ext.max() / 4000)
        a = np.floor((lo - self.lo) / self.size - 1e-9).astype(np.int64)
        b = np.floor((hi - self.lo) / self.size + 1e-9).astype(np.int64)
        self.n = b.max(0) + 1
        a = np.maximum(a, 0)
        tri, cell = _spread(a, b, self.n[0])
        order = np.argsort(cell, kind="stable")
        self.tri = tri[order]
        self.start = np.searchsorted(cell[order], np.arange(self.n[0] * self.n[1] + 1))
        A, B, C = self.T[:, 0], self.T[:, 1], self.T[:, 2]
        self.A, self.e, self.f = A, B - A, C - A
        self.det = self.e[:, 0] * self.f[:, 1] - self.e[:, 1] * self.f[:, 0]

    def pairs(self, P):
        """-> (point, triangle, weights) for every triangle that holds each point (edges included)."""
        c = np.floor((P - self.lo) / self.size)
        ok = np.all((c >= 0) & (c < self.n), axis=1) if len(P) else np.zeros(0, bool)
        near = np.all(np.abs(P - np.clip(P, self.lo, self.lo + self.n * self.size)) <= 1e-9 * self.size, axis=1)
        c = np.clip(np.where(np.isfinite(c), c, 0), 0, self.n - 1).astype(np.int64)
        k = np.where(ok | near, c[:, 1] * self.n[0] + c[:, 0], -1)
        count = np.where(k >= 0, self.start[k + 1] - self.start[k], 0)
        out = []
        for s, e in _parts(count, 4_000_000):
            i = np.repeat(np.arange(s, e), count[s:e])
            t = self.tri[np.repeat(self.start[k[s:e]], count[s:e]) + _ramp(count[s:e])]
            d = P[i] - self.A[t]
            with np.errstate(divide="ignore", invalid="ignore"):
                b1 = (d[:, 0] * self.f[t, 1] - d[:, 1] * self.f[t, 0]) / self.det[t]
                b2 = (self.e[t, 0] * d[:, 1] - self.e[t, 1] * d[:, 0]) / self.det[t]
            w = np.c_[1 - b1 - b2, b1, b2]
            ok = w.min(1) >= -1e-9
            out.append((i[ok], t[ok], w[ok]))
        if not out:
            return np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros((0, 3))
        return tuple(np.concatenate(x) for x in zip(*out))

    def locate(self, P):
        """-> (first triangle or -1, weights, is it more than one place on the part)."""
        i, t, w = self.pairs(P)
        tri, bary = np.full(len(P), -1, np.int64), np.full((len(P), 3), np.nan)
        # the triangle that holds the point best, so that an edge does not depend on rounding
        order = np.lexsort((t, -np.round(w.min(1), 9), i))
        i, t, w = i[order], t[order], w[order]
        first = np.r_[True, i[1:] != i[:-1]] if len(i) else np.zeros(0, bool)
        tri[i[first]], bary[i[first]] = t[first], w[first]
        # triangles that meet at an edge or a corner hold the point at the same place on the part; two sheets do not (closer than 1e-7 of the
        # size of the part they count as one)
        over = np.zeros(len(P), bool)
        many = np.bincount(i, minlength=len(P))[i] > 1
        i, t, w = i[many], t[many], w[many]
        if len(i):
            X = np.einsum("ij,ijk->ik", w, self.V[self.F[t]])
            X0 = np.einsum("ij,ijk->ik", bary[i], self.V[self.F[tri[i]]])
            over[i[np.linalg.norm(X - X0, axis=1) > 1e-7 * np.linalg.norm(np.ptp(self.V[self.F].reshape(-1, 3), axis=0))]] = True
        return tri, bary, over


def _ramp(count):
    """0..count[0]-1, 0..count[1]-1, ..."""
    total = int(count.sum())
    return np.arange(total) - np.repeat(np.cumsum(count) - count, count)


def _parts(count, most):
    """Split 0..len(count) into runs whose counts add up to about ``most``."""
    if len(count) == 0:
        return []
    c = np.cumsum(count)
    cut = np.unique(np.r_[0, np.searchsorted(c, np.arange(most, c[-1], most)) + 1, len(count)])
    return list(zip(cut[:-1].tolist(), cut[1:].tolist()))


def _spread(a, b, nx):
    """Every cell of each box a..b (inclusive) -> (box, cell number)."""
    w = b - a + 1
    k = w[:, 0] * w[:, 1]
    i = np.repeat(np.arange(len(a)), k)
    r = _ramp(k)
    return i, (a[i, 1] + r // w[i, 0]) * nx + a[i, 0] + r % w[i, 0]


def _overlap(uv, F, cells, loops):
    """Faces of the flat that lie on another part of it."""
    m = len(F)
    hit = np.zeros(m, bool)
    i, t, w = cells.pairs(uv[F].mean(1))                             # the middle of a face inside another one
    k = (t != i) & (w.min(1) > 1e-6)
    hit[i[k]] = hit[t[k]] = True
    vert = np.unique(F)                                              # a vertex inside a face it does not belong to
    i, t, w = cells.pairs(uv[vert])
    k = (w.min(1) > 1e-6) & ~(F[t] == vert[i][:, None]).any(1)
    hit[t[k]] = True
    lies = np.zeros(len(uv), bool)
    lies[vert[i[k]]] = True
    hit |= lies[F].any(1)
    p = np.concatenate(loops)                                        # two edges of the boundary that cross
    q = np.concatenate([np.roll(x, -1) for x in loops])
    A, B = uv[p], uv[q]
    lo, hi = np.minimum(A, B), np.maximum(A, B)
    side = lambda a, b, c: (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])  # noqa: E731
    cross = np.zeros(len(uv), bool)
    for s in range(0, len(p), 512):
        r, c = np.nonzero(np.all((lo[s:s + 512, None] < hi[None]) & (hi[s:s + 512, None] > lo[None]), axis=2))
        r = r + s
        k = (r < c) & (p[r] != q[c]) & (q[r] != p[c])
        r, c = r[k], c[k]
        k = (side(A[r], B[r], A[c]) * side(A[r], B[r], B[c]) < 0) & (side(A[c], B[c], A[r]) * side(A[c], B[c], B[r]) < 0)
        cross[p[r[k]]] = cross[q[r[k]]] = cross[p[c[k]]] = cross[q[c[k]]] = True
    return hit | (cross[F].sum(1) >= 2)


# ---------------------------------------------------------------- what the mesh itself can not show
def _bend_and_noise(V, F, s):
    """-> (how far the surface turns across one triangle in rad, scatter of the vertices), both read off the mesh.

    The bend: the curvature round each vertex from the folds at the edges, with their sign and added over two rings of
    neighbours (Cohen-Steiner and Morvan 2003), which noise and thin triangles hardly change; times the width of each triangle in the
    direction of the bend; the value that 99 % of the area stays below. The scatter: the part of each vertex's offset from the mean of
    its neighbours that the neighbours do not share; NaN when fewer than 20 vertices have two rings of neighbours.
    """
    n, m = len(V), len(F)
    N = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    area = 0.5 * np.linalg.norm(N, axis=1)
    N /= 2 * area[:, None]
    a, b, h, g = s["a"], s["b"], s["h"], s["g"]
    if len(h) == 0:
        return 0.0, math.nan
    e = V[b[h]] - V[a[h]]
    l = np.linalg.norm(e, axis=1)
    e /= l[:, None]
    fold = np.arctan2(np.sum(np.cross(N[h % m], N[g % m]) * e, 1), np.sum(N[h % m] * N[g % m], 1))
    i, j = np.r_[a[h], b[h]], np.r_[b[h], a[h]]
    A = sparse.coo_matrix((np.ones(len(i)), (i, j)), (n, n)).tocsr()
    near = A + sparse.identity(n, format="csr")
    r, c = np.triu_indices(3)
    M = np.stack([np.bincount(i, np.tile(0.5 * fold * l * e[:, p] * e[:, q], 2), n) for p, q in zip(r, c)], 1)
    share = np.maximum(near @ (near @ np.bincount(F.ravel(), np.repeat(area / 3, 3), n)), 1e-300)
    M = (near @ (near @ M)) / share[:, None]
    Mf = np.empty((m, 3, 3))
    Mf[:, r, c] = Mf[:, c, r] = M[F].mean(1)
    val, vec = np.linalg.eigh(Mf)
    k = np.argmax(np.abs(val), 1)
    along = np.cross(N, vec[np.arange(m), :, k])                     # across the bend, in the plane of the triangle
    w = np.ptp(np.einsum("ijk,ik->ij", V[F], along), axis=1)
    bend = np.abs(val[np.arange(m), k]) * w
    order = np.argsort(bend)
    bend = float(bend[order][min(np.searchsorted(np.cumsum(area[order]), 0.99 * area.sum()), m - 1)])
    inside = s["used"].copy()
    inside[np.concatenate(s["loops"])] = False
    deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)
    deep = inside & (np.asarray(A @ inside.astype(float)).ravel() == deg)       # all neighbours inside too
    if deep.sum() < 20:
        return bend, math.nan
    vn = np.stack([np.bincount(F.ravel(), np.repeat(N[:, k], 3), n) for k in range(3)], 1)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-300)
    R = sparse.identity(n, format="csr") - sparse.diags(1 / deg) @ A
    R = (R @ R)[deep]
    rest = np.sum((R @ V) * vn[deep], 1) / np.sqrt(np.asarray(R.multiply(R).sum(1)).ravel())
    return bend, 1.4826 * float(np.median(np.abs(rest - np.median(rest))))


# ---------------------------------------------------------------- the operators
def mesh_unfold(vertices, faces, *, up=None, noise_mm=None, iters=1000, tol=1e-7) -> dict:
    """曲がった面のメッシュを、伸びをできるだけ少なく平らに広げ、どこがどれだけ伸びたかを返す。

    Unfold a curved surface mesh flat with as little stretch as it can, and say where it is stretched -> dict.

    ``up`` (x, y, z): the direction on the part that points up in the flat, for text and pictures; without it the longest side of the
    flat lies along x. The flat is seen from the side the faces' normals point to and is never a mirror image.
    ``noise_mm``: the scatter of the vertices per axis; without it, it is read off the mesh. ``iters``, ``tol``: the most rounds, and
    the change per round (relative to the size of the mesh) at which they stop.

    The mesh must be one piece with one outer edge; holes stay open. A tube is refused: pass it through ``mesh_cut_open`` first.

    Returns ``uv`` (n, 2) in the unit of the vertices (NaN for a vertex without a face), ``vertices``, ``faces``, and per face
    ``stretch_max``, ``stretch_min`` (the largest and smallest change of length in any direction, flat over real, 1 = none), ``area_ratio``
    (flat over real), ``angle_distortion``, ``flipped`` (turned over), ``overlap`` (lies on another part of the flat). ``summary`` holds
    the largest values, ``stretch_99`` (99 % of the area is changed in length by less than this part),
    ``flipped_share``, ``overlap_share`` (parts of the area), ``holes``, ``noise_mm`` and
    the two errors the flat of a mesh can not show: ``chord_shortening`` (where the surface turns by ``t`` across one triangle, the mesh
    is ``t^2 / 24`` shorter than the smooth surface) and ``noise_lengthening`` (noise makes the surface longer by about ``2 noise^2 /
    edge^2``; both None when the mesh is too small or narrow to read the scatter off it). ``ok`` is False when more than 0.01 % of the area
    (counted in whole faces) is folded or lies on another part, so that a pixel of the flat stands for two places, or when the rounds did not settle. ``notes``
    says all this in words.

    A flat with stretch still measures right: ``mesh_unfold_raster`` gives the real area of each pixel, ``mesh_unfold_length`` the real
    length of a path.
    """
    op = "mesh_unfold"
    V0, F0 = _mesh(vertices, faces, op)
    if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
        raise ValueError("%s: iters must be a whole number of at least 1 (got %r)" % (op, iters))
    if not (np.ndim(tol) == 0 and 0 < float(tol) < 1):
        raise ValueError("%s: tol must be between 0 and 1 (got %r)" % (op, tol))
    if noise_mm is not None and not (np.ndim(noise_mm) == 0 and np.isfinite(noise_mm) and noise_mm >= 0):
        raise ValueError("%s: noise_mm must be a number of 0 or more (got %r)" % (op, noise_mm))
    if up is not None:
        up = np.asarray(up, dtype=np.float64)
        if up.shape != (3,) or not np.all(np.isfinite(up)) or not np.any(up):
            raise ValueError("%s: up must be a direction (x, y, z)" % op)
    used, F = np.unique(F0, return_inverse=True)
    F, V = F.reshape(F0.shape), V0[used]
    s = _surface(V, F, op)
    _refuse_closed(s, op)
    if len(s["outer"]) > 1:
        raise ValueError("%s: the mesh goes round like a tube (%d rims, %s long); cut it open first: "
                         "vertices, faces = mesh_cut_open(vertices, faces)" % (op, len(s["outer"]), " and ".join("%.4g" % x for x in s["length"][s["outer"]])))
    outer = int(s["outer"][0])
    x = _local(V, F)
    d, cot = _opposite(x)
    size = float(np.linalg.norm(np.ptp(V, axis=0)))
    if len(V) == 3:
        z, rounds, change = np.empty(3, complex), 1, 0.0
        z[F[0]] = x[0]
    else:
        lu = _factor(_laplace(F, 0.5 * cot, len(V))[1:, 1:])
        best = None
        for start in (lambda: _conformal(F, cot, s["loops"][outer], V), lambda: _circle(F, s["loops"], outer, V)):
            try:
                z0 = start()
            except RuntimeError:                                     # a singular matrix from triangles near a line
                continue
            if not np.all(np.isfinite(z0)):
                continue
            got = _rigid(F, d, cot, lu, z0, int(iters), float(tol), size)
            folds = int(_stretch(x, got[0], F)[2].sum())
            if np.all(np.isfinite(got[0])) and (best is None or (folds, got[3]) < best[0]):
                best = ((folds, got[3]), got)
            if best and best[0][0] == 0:
                break
        if best is None:
            raise ValueError("%s: the triangles are too thin to solve; make them even with mesh_isotropic_remesh" % op)
        z, rounds, change, _ = best[1]
    smax, smin, flipped, p, q = _stretch(x, z, F)
    area = 0.5 * x[:, 1].real * x[:, 2].imag
    share = area / area.sum()
    # lay it down: up on the part, or the longest direction along x
    if up is None:
        c = z - z.mean()
        turn = np.exp(-0.5j * np.angle(np.sum(c * c)))
    else:
        e = V[F[:, 1]] - V[F[:, 0]]
        e /= np.linalg.norm(e, axis=1, keepdims=True)
        N = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        N /= np.linalg.norm(N, axis=1, keepdims=True)
        dirn = (e @ up + 1j * (np.cross(N, e) @ up)) / np.linalg.norm(up)
        mean = np.sum(share * (p * dirn + q * np.conj(dirn)))
        if abs(mean) < 0.05:
            raise ValueError("%s: up points out of the surface or goes round it, so it has no one direction in the flat; pass another "
                             "direction" % op)
        turn = 1j * abs(mean) / mean
    z = z * turn
    uv = np.c_[z.real, z.imag]
    uv -= uv.min(0)
    cells = _Cells(uv, F)
    over = _overlap(uv, F, cells, s["loops"])
    change_len = np.maximum(smax - 1, 1 - smin)
    order = np.argsort(change_len)
    below = np.cumsum(share[order])
    p99, p999 = (float(change_len[order][min(np.searchsorted(below, part), len(order) - 1)]) for part in (0.99, 0.999))
    bend, sd = _bend_and_noise(V, F, s)
    given = noise_mm is not None
    sd = float(noise_mm) if given else sd
    edge = float(np.median(np.abs(d)))
    chord, longer = bend ** 2 / 24, 2 * sd ** 2 / edge ** 2
    holes = [float(v) for i, v in enumerate(s["length"]) if i != outer]
    worst = float(change_len.max())
    summary = {"stretch_max": float(smax.max()), "stretch_min": float(smin.min()), "stretch_99": p99,
               "area_ratio_min": float((smax * smin).min()), "area_ratio_max": float((smax * smin).max()),
               "area_total_ratio": float(np.sum(share * smax * smin)), "flipped_share": float(share[flipped].sum()),
               "overlap_share": float(share[over].sum()), "chord_shortening": chord,
               "noise_lengthening": longer if np.isfinite(sd) else None, "noise_mm": sd if np.isfinite(sd) else None,
               "holes": holes, "outer_edge": float(s["length"][outer])}
    tight = [i for i in range(len(s["loops"])) if i != outer and s["turn"][i] > -1.98 * math.pi]
    settled = change < tol
    notes = []
    if flipped.any():
        notes.append("%d triangles (%.2g %% of the area) are turned over: the flat is folded there and one place in it stands for several on the "
                     "part. Smooth the mesh, or cut the surface into parts" % (int(flipped.sum()), 100 * summary["flipped_share"]))
    if over.any() and not flipped.any():
        notes.append("the flat lies on itself over %.2g %% of the area (the faces in overlap): one place in it stands for two on the part. Cut the "
                     "surface into parts" % (100 * summary["overlap_share"]))
    if p999 > 0.01:                                                  # a few thin triangles alone are no reason for a note
        notes.append("the surface does not unroll: lengths are changed by up to %.1f %% (less than %.1f %% on 99 %% of the area). Take lengths from "
                     "mesh_unfold_length and areas from px_area_mm2, not from the flat" % (100 * worst, 100 * p99))
        if tight:
            notes.append("a cut from a hole to the outer edge may take stretch away: mesh_cut_open(vertices, faces, holes=True)")
    if not settled:
        notes.append("not settled after %d rounds (last change %.2g of the size; what is left can be hundreds of times that): raise iters"
                     % (rounds, change))
    if holes:
        notes.append("%d hole%s left open (the longest edge %.4g)" % (len(holes), "s are" if len(holes) > 1 else " is", max(holes)))
    blind = not np.isfinite(sd)
    if chord > 0.001:
        notes.append("the mesh is coarse for its bends (it turns by about %.0f degrees across one triangle%s): a smooth surface would be roughly %.2g %% "
                     "longer there" % (math.degrees(bend), " where that is not scatter" if blind else "", 100 * chord))
    if blind and len(F) >= 50:                                       # a few triangles are a drawing, not a scan
        notes.append("how much the vertices scatter can not be read off so narrow or small a mesh; a scatter makes lengths too long by 2 noise^2 / edge^2: "
                     "pass noise_mm if it is a scan")
    if longer > 0.001:
        notes.append("the vertices scatter by about %.2g (%s), which makes the surface about %.2g %% too long: smooth the mesh or use longer edges"
                     % (sd, "as given" if given else "read off the mesh", 100 * longer))
    full = np.full((len(V0), 2), np.nan)
    full[used] = uv
    return {"uv": full, "vertices": V0, "faces": F0, "stretch_max": smax, "stretch_min": smin, "area_ratio": smax * smin,
            "angle_distortion": smax / np.maximum(smin, 1e-300), "flipped": flipped, "overlap": over, "summary": summary,
            "ok": bool(settled and share[flipped | over].sum() < _LITTLE), "rounds": int(rounds), "notes": notes}


def _result(flat, op):
    if not isinstance(flat, dict) or any(k not in flat for k in ("uv", "faces", "vertices", "area_ratio")):
        raise ValueError("%s: the first argument must be the result of mesh_unfold" % op)
    return np.asarray(flat["uv"]), np.asarray(flat["faces"]), np.asarray(flat["vertices"])


def _grid(grid, op):
    if not isinstance(grid, dict) or any(k not in grid for k in ("x_mm", "y_mm", "mm_per_px")):
        raise ValueError("%s: grid must be the result of mesh_unfold_raster" % op)
    p = float(grid["mm_per_px"])
    x, y = np.asarray(grid["x_mm"]), np.asarray(grid["y_mm"])
    return x[0], y[0], (-p if grid.get("side") == "back" else p), -p


def _flat_points(points, grid, op, name):
    P = np.asarray(points, dtype=np.float64)
    if P.shape == (2,):
        P = P[None]
    if P.ndim != 2 or P.shape[1] != 2 or not np.all(np.isfinite(P)):
        raise ValueError("%s: %s must be finite (k, 2) (got shape %s)" % (op, name, P.shape))
    if grid is None:
        return P
    x0, y0, dx, dy = _grid(grid, op)
    return np.c_[x0 + dx * P[:, 1], y0 + dy * P[:, 0]]


def _lift(V, F, tri, w):
    out = np.full((len(tri), 3), np.nan)
    ok = tri >= 0
    out[ok] = np.einsum("ij,ijk->ik", w[ok], V[F[tri[ok]]])
    return out


def mesh_unfold_to_3d(flat, points, *, grid=None) -> dict:
    """平らな絵で見つけた場所(傷・欠け)を、部品の上の 3-D の場所へ戻す。

    From places in the flat to places on the part -> dict.

    ``flat``: the result of ``mesh_unfold``. ``points`` (k, 2): (x, y) in the flat, or, with ``grid`` (the result of
    ``mesh_unfold_raster``), (row, col) pixels of that picture, fractions allowed.

    Returns ``points`` (k, 3) (NaN outside the flat), ``face`` (-1 outside), ``normals`` (k, 3) and ``overlap`` (True where the flat lies on
    itself: the point given is one of several, further apart than 1e-7 of the size of the part). A pixel of ``grid`` that the part covers only at its edge
    gives the covered place nearest to its middle, as the picture does.
    """
    op = "mesh_unfold_to_3d"
    uv, F, V = _result(flat, op)
    P = _flat_points(points, grid, op, "points")
    cells = _Cells(uv, F, V)
    tri, w, over = cells.locate(P)
    if grid is not None:
        k, at, t, wt = _edge_pixels(points, tri, grid, F, V)
        tri[k], w[k] = t, wt
        over[k] = np.asarray(grid["overlap"])[at] if "overlap" in grid else False
    return {"points": _lift(V, F, tri, w), "face": tri, "normals": _normals(V, F, tri), "overlap": over}


def _edge_pixels(points, tri, grid, F, V):
    """The points (row, col) off the flat (tri < 0) in a pixel that the part covers in part -> (which, pixels, faces and weights of the place the
    picture keeps for each)."""
    rc = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if any(n not in grid for n in ("mask", "face", "points")):
        return np.zeros(0, np.int64), (np.zeros(0, np.int64),) * 2, np.zeros(0, np.int64), np.zeros((0, 3))
    size = np.array(np.shape(grid["mask"]))
    px = np.floor(np.clip(rc, -1e9, 1e9) + 0.5).astype(np.int64)
    k = np.flatnonzero((tri < 0) & np.all((px >= 0) & (px < size), axis=1))
    k = k[np.asarray(grid["mask"])[tuple(px[k].T)]]
    at = tuple(px[k].T)
    face = np.asarray(grid["face"])[at]
    return k, at, face, _nearest(np.asarray(grid["points"])[at], V[F[face]])[0]


def _nearest(q, T):
    """The nearest point of each triangle T (k, 3, 3) to q (k, 3) -> (weights of its corners, distance).

    Measured along the longest side and then across it, so that a long thin triangle loses nothing along its length to the rounding of its height.
    """
    row = np.arange(len(T))
    i = np.argmax(np.stack([np.sum((T[:, (k + 1) % 3] - T[:, k]) ** 2, 1) for k in range(3)], 1), 1)
    j, k = (i + 1) % 3, (i + 2) % 3
    A = T[row, i]
    e, f, g = T[row, j] - A, T[row, k] - A, q - A
    ee = np.sum(e * e, 1)
    t, s = np.sum(g * e, 1) / ee, np.sum(f * e, 1) / ee
    up = f - s[:, None] * e
    c = np.sum((g - t[:, None] * e) * up, 1) / np.sum(up * up, 1)
    w = np.empty((len(T), 3))
    w[row, i], w[row, j], w[row, k] = 1 - (t - c * s) - c, t - c * s, c
    dist = np.linalg.norm(np.einsum("ij,ijk->ik", w, T) - q, axis=1)
    out = np.flatnonzero(w.min(1) < 0)
    if len(out):
        T, q = T[out], q[out]
        best = np.full(len(out), np.inf)
        for k in range(3):
            j = (k + 1) % 3
            d = T[:, j] - T[:, k]
            t = np.clip(np.sum((q - T[:, k]) * d, 1) / np.sum(d * d, 1), 0, 1)
            r = np.linalg.norm(T[:, k] + t[:, None] * d - q, axis=1)
            near = r < best
            best[near] = r[near]
            v = np.zeros((int(near.sum()), 3))
            v[:, k], v[:, j] = 1 - t[near], t[near]
            w[out[near]] = v
        dist[out] = best
    return w, dist


def _normals(V, F, tri):
    n = np.full((len(tri), 3), np.nan)
    ok = tri >= 0
    T = V[F[tri[ok]]]
    c = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    n[ok] = c / np.linalg.norm(c, axis=1, keepdims=True)
    return n


def mesh_unfold_to_flat(flat, points, *, grid=None) -> dict:
    """部品の上の 3-D の点(溶接線・穴・印)を、平らに広げた絵の場所へ写す。

    From places on the part to places in the flat, through the nearest point of the surface -> dict.

    ``flat``: the result of ``mesh_unfold``. ``points`` (k, 3), on the surface or near it: a weld line, holes from a drawing, marks.

    Returns ``uv`` (k, 2), ``face``, ``distance_mm`` from each point to the surface (a large one means the point does not belong to this
    mesh, or lies beyond its edge), and with ``grid`` (the result of ``mesh_unfold_raster``) ``pixels`` (k, 2) as (row, col).
    """
    op = "mesh_unfold_to_flat"
    uv, F, V = _result(flat, op)
    P = np.asarray(points, dtype=np.float64)
    if P.shape == (3,):
        P = P[None]
    if P.ndim != 2 or P.shape[1] != 3 or not np.all(np.isfinite(P)):
        raise ValueError("%s: points must be finite (k, 3) (got shape %s)" % (op, P.shape))
    T = V[F]
    cen = T.mean(1)
    rad = np.linalg.norm(T - cen[:, None], axis=2).max(1)
    face, near = np.empty(len(P), np.int64), np.empty((len(P), 3))              # near: the weights of the face's corners
    dist = np.full(len(P), np.inf)
    # faces sorted by size: a few large ones must not make every small one a candidate
    order = np.argsort(rad)
    for part in np.array_split(order, min(4, len(order))):
        r = float(rad[part].max())
        tree = cKDTree(cen[part])
        for s in range(0, len(P), 4096):
            q = P[s:s + 4096]
            t = part[tree.query(q)[1]]
            reach = np.minimum(_nearest(q, T[t])[1], dist[s:s + 4096])
            found = tree.query_ball_point(q, reach + r + 1e-12)
            count = np.fromiter(map(len, found), np.int64, len(q))
            for a, b in _parts(count, 1_000_000):
                i = np.repeat(np.arange(a, b), count[a:b])
                t = part[np.concatenate([np.asarray(f, np.int64) for f in found[a:b]])] if len(i) else np.zeros(0, np.int64)
                k = np.linalg.norm(cen[t] - q[i], axis=1) <= reach[i] + rad[t] + 1e-12
                i, t = i[k], t[k]
                c, e = _nearest(q[i], T[t])
                o = np.lexsort((t, e, i))
                o = o[np.r_[True, i[o][1:] != i[o][:-1]]] if len(o) else o
                o = o[e[o] < dist[s + i[o]]]
                dist[s + i[o]], face[s + i[o]], near[s + i[o]] = e[o], t[o], c[o]
    out = np.einsum("ij,ijk->ik", near, uv[F[face]])
    res = {"uv": out, "face": face, "distance_mm": dist}
    if grid is not None:
        x0, y0, dx, dy = _grid(grid, op)
        res["pixels"] = np.c_[(out[:, 1] - y0) / dy, (out[:, 0] - x0) / dx]
    return res


def mesh_unfold_length(flat, path, *, grid=None) -> dict:
    """平らな絵に引いた線の、部品の上での本当の長さ(傷・割れ・溶接線)を、伸びを除いて返す。

    The real length on the part of a path drawn in the flat, with the stretch taken out -> dict.

    ``flat``: the result of ``mesh_unfold``. ``path`` (k, 2), k >= 2: (x, y) in the flat, or, with ``grid`` (the result of
    ``mesh_unfold_raster``), (row, col) pixels: the ends of a scratch, the middle line of a crack, a weld seam.

    Every stretch of the path is cut where it passes from one triangle to the next, so the length is exact for the mesh. Returns
    ``length_mm``, ``flat_length_mm``, ``segments_mm`` (per step of the path) and ``outside_mm``: the flat length of the parts that run
    outside the flat (over a hole or past the edge); those are not in ``length_mm``, and ``notes`` says so.
    """
    op = "mesh_unfold_length"
    uv, F, V = _result(flat, op)
    P = _flat_points(path, grid, op, "path")
    if len(P) < 2:
        raise ValueError("%s: path needs at least 2 points" % op)
    cells = _Cells(uv, F, V)
    T = uv[F]
    if grid is not None:                                             # a point in a pixel at the edge stands for the covered place of that pixel
        k, _, t, wt = _edge_pixels(path, cells.locate(P)[0], grid, F, V)
        P[k] = np.einsum("ij,ijk->ik", wt, T[t])
    lo, hi = T.min(1), T.max(1)
    seg, out = np.zeros(len(P) - 1), np.zeros(len(P) - 1)
    lies = False
    for k, (a, b) in enumerate(zip(P[:-1], P[1:])):
        step = float(np.linalg.norm(b - a))
        if step == 0:
            continue
        t = np.flatnonzero(np.all((lo <= np.maximum(a, b)) & (hi >= np.minimum(a, b)), axis=1))
        at = [np.array([0.0, 1.0])]
        for i in range(3):                                           # where the step crosses the edges
            p, q = T[t, i], T[t, (i + 1) % 3]
            e, d = q - p, b - a
            det = d[0] * -e[:, 1] + d[1] * e[:, 0]
            w = p - a
            with np.errstate(divide="ignore", invalid="ignore"):
                u = (w[:, 0] * -e[:, 1] + w[:, 1] * e[:, 0]) / det
                v = (d[0] * w[:, 1] - d[1] * w[:, 0]) / det
            at.append(u[(det != 0) & (u > 0) & (u < 1) & (v >= -1e-9) & (v <= 1 + 1e-9)])
        s = np.unique(np.concatenate(at))
        mid = 0.5 * (s[1:] + s[:-1])
        tri, _, over = cells.locate(a + mid[:, None] * (b - a))
        lies |= bool(over.any())
        ok = tri >= 0
        ds = np.diff(s)
        out[k] = step * float(ds[~ok].sum())
        A = np.stack([T[tri[ok], 1] - T[tri[ok], 0], T[tri[ok], 2] - T[tri[ok], 0]], 2)
        w = np.linalg.solve(A, np.broadcast_to(b - a, (len(A), 2))[..., None])[..., 0]
        X = V[F[tri[ok]]]
        seg[k] = float(np.sum(ds[ok] * np.linalg.norm(w[:, :1] * (X[:, 1] - X[:, 0]) + w[:, 1:] * (X[:, 2] - X[:, 0]), axis=1)))
    notes = []
    flat_len = float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())
    if out.sum() > 1e-6 * flat_len:
        notes.append("%.3g of the path runs outside the flat (over a hole or past its edge) and is not counted" % out.sum())
    if lies:
        notes.append("the path runs where the flat lies on itself: it is one of two on the part")
    return {"length_mm": float(seg.sum()), "flat_length_mm": flat_len, "segments_mm": seg, "outside_mm": float(out.sum()), "notes": notes}


def _coverage(T, weight, H, W, empty):
    """The exact area of each pixel that the triangles T (m, 3, 2), in pixels, cover, times their weights, summed -> (H * W,).

    Every side is cut at the pixel lines; a piece adds the area to its right, signed, so that what lies outside a triangle cancels in the sum
    along the row. Also, for each pixel marked ``empty`` (its middle is on no triangle) that is touched: the pixels, the triangles and the
    weights of their corners at the piece of a side nearest to its middle.
    """
    buf = np.zeros(H * (W + 1))
    found = []
    turn = np.sign((T[:, 1, 0] - T[:, 0, 0]) * (T[:, 2, 1] - T[:, 0, 1]) - (T[:, 1, 1] - T[:, 0, 1]) * (T[:, 2, 0] - T[:, 0, 0]))
    reach = np.sum(np.ptp(T, axis=1), axis=1).astype(np.int64) * 2 + 9
    for s, e in _parts(reach, 2_000_000):
        A = T[s:e].reshape(-1, 2)
        D = np.roll(T[s:e], -1, axis=1).reshape(-1, 2) - A
        n = len(A)
        edge, at = [np.arange(n), np.arange(n)], [np.zeros(n), np.ones(n)]
        for k in range(2):
            lo, hi = np.minimum(A[:, k], A[:, k] + D[:, k]), np.maximum(A[:, k], A[:, k] + D[:, k])
            first = np.floor(lo) + 1
            count = np.maximum(np.ceil(hi) - first, 0).astype(np.int64)
            i = np.repeat(np.arange(n), count)
            edge.append(i)
            at.append(np.clip((first[i] + _ramp(count) - A[i, k]) / D[i, k], 0, 1))
        edge, at = np.concatenate(edge), np.concatenate(at)
        o = np.lexsort((at, edge))
        edge, at = edge[o], at[o]
        k = edge[1:] == edge[:-1]
        i, t0, t1 = edge[1:][k], at[:-1][k], at[1:][k]
        mid = A[i] + (0.5 * (t0 + t1))[:, None] * D[i]
        x, y = np.clip(np.floor(mid[:, 0]), 0, W - 1).astype(np.int64), np.clip(np.floor(mid[:, 1]), 0, H - 1).astype(np.int64)
        f = s + i // 3
        dy = -(t1 - t0) * D[i, 1] * turn[f] * weight[f]
        right = np.clip(mid[:, 0] - x, 0, 1)
        cell = y * (W + 1) + x
        buf += np.bincount(cell, dy * (1 - right), len(buf)) + np.bincount(cell + 1, dy * right, len(buf))
        k = np.flatnonzero(empty[y * W + x])
        c, d = np.c_[x[k], y[k]] + 0.5, D[i[k]]                      # the place of the piece nearest to the middle of the pixel
        t = np.clip(np.sum((c - A[i[k]]) * d, 1) / np.maximum(np.sum(d * d, 1), 1e-300), t0[k], t1[k])
        found.append((y[k] * W + x[k], np.linalg.norm(A[i[k]] + t[:, None] * d - c, axis=1), f[k], i[k] % 3, t))
    area = np.cumsum(buf.reshape(H, W + 1), axis=1)[:, :W].ravel()
    px, off, f, c, t = (np.concatenate(v) for v in zip(*found))
    o = np.lexsort((off, px))
    o = o[np.r_[True, px[o][1:] != px[o][:-1]]] if len(o) else o
    w = np.zeros((len(o), 3))
    w[np.arange(len(o)), c[o]], w[np.arange(len(o)), (c[o] + 1) % 3] = 1 - t[o], t[o]
    return np.maximum(area, 0), px[o], f[o], w


def mesh_unfold_raster(flat, mm_per_px, *, values=None, values_per="auto", side="front", fill=0.0) -> dict:
    """平らに広げた面を絵にし、画素ごとに部品の上の場所と本当の面積を付けて返す(2-D の検査に渡す)。

    The flat as a picture, with the place on the part and the real area behind every pixel -> dict.

    ``flat``: the result of ``mesh_unfold``. ``values``: what to show, per vertex (n,) or (n, 3) (height, deviation, colour), or per face
    (m,) or (m, 3); ``values_per`` = ``"vertex"`` or ``"face"`` says which, and is needed when the mesh has as many of one as of the other
    (``"auto"`` takes them per vertex then, with a note). ``side``: ``"front"`` is the view from the side the normals point to, so that
    print reads the right way; ``"back"`` the view from the other side. ``fill``: the grey value outside.

    Returns ``image`` (H, W) or (H, W, 3) (None without ``values``), ``mask`` (the part covers the pixel, or some of it at the edge),
    ``points`` (H, W, 3) and ``normals`` on the part (of the middle of the pixel, or of the nearest covered place; NaN outside), ``face``
    (-1 outside), ``px_area_mm2`` (the area on the part of what the pixel covers, all sheets of it where the flat lies on itself, 0
    outside: add it up over a region for its real area), ``stretch_max``, ``overlap`` (the pixel stands for several places), ``x_mm`` per
    column and ``y_mm`` per row (the first row is the top), ``mm_per_px``, ``side`` and ``notes``. The dict is the ``grid`` of
    ``mesh_unfold_to_3d``, ``mesh_unfold_to_flat`` and ``mesh_unfold_length``.

    To put photos on it: ``view_carry_to_points([(camera, photo, depth)], pic["points"][pic["mask"]], normals=pic["normals"][pic["mask"]])``
    gives the colour of each pixel and leaves out hidden places.
    """
    op = "mesh_unfold_raster"
    uv, F, V = _result(flat, op)
    if not (np.ndim(mm_per_px) == 0 and np.isfinite(mm_per_px) and mm_per_px > 0):
        raise ValueError("%s: mm_per_px must be above 0 (got %r)" % (op, mm_per_px))
    if values_per not in ("auto", "vertex", "face"):
        raise ValueError("%s: values_per must be 'vertex', 'face' or 'auto' (got %r)" % (op, values_per))
    if side not in ("front", "back"):
        raise ValueError("%s: side must be 'front' or 'back' (got %r)" % (op, side))
    p = float(mm_per_px)
    lo, hi = np.nanmin(uv, 0), np.nanmax(uv, 0)
    W, H = (int(v) for v in np.maximum(np.ceil((hi - lo) / p - 1e-9), 1))
    if W * H > _MAX_PX:
        raise ValueError("%s: the picture would be %d x %d pixels; raise mm_per_px" % (op, H, W))
    notes = []
    if values is not None:
        values = np.asarray(values)
        whole = values
        rows = {"vertex": (len(V),), "face": (len(F),)}.get(values_per, (len(V), len(F)))
        if values.dtype.kind not in "fiub" or len(values.shape) not in (1, 2) or values.shape[0] not in rows or values.shape[1:] not in ((), (3,)):
            raise ValueError("%s: values must be numbers per vertex (%d) or per face (%d), one or three each (got shape %s%s)"
                             % (op, len(V), len(F), values.shape, "" if values_per == "auto" else ", values_per=%r" % values_per))
        if values_per == "auto" and len(V) == len(F):
            notes.append("the mesh has as many vertices as faces (%d): the values are taken per vertex; pass values_per='face' if they are per face" % len(V))
        per_vertex = values_per != "face" and len(values) == len(V)
        values = values.astype(np.float64)
    x = lo[0] + (np.arange(W) + 0.5) * p
    y = hi[1] - (np.arange(H) + 0.5) * p
    if side == "back":
        x = x[::-1]
    cells = _Cells(uv, F, V)
    tri, w, over = np.empty(H * W, np.int64), np.empty((H * W, 3)), np.empty(H * W, bool)
    rows = max(1, 1_000_000 // W)
    for r in range(0, H, rows):
        yy, xx = np.meshgrid(y[r:r + rows], x, indexing="ij")
        k = slice(r * W, min(r + rows, H) * W)
        tri[k], w[k], over[k] = cells.locate(np.c_[xx.ravel(), yy.ravel()])
    gx, gy = (uv[F][..., 0] - lo[0]) / p, (hi[1] - uv[F][..., 1]) / p
    real = 1 / np.maximum(np.asarray(flat["area_ratio"]), 1e-12)
    area, px, t, wt = _coverage(np.stack([W - gx if side == "back" else gx, gy], axis=2), real, H, W, tri < 0)
    k = area[px] > 1e-10                                             # the edge of the part: the middle of the pixel is outside
    px, t, wt = px[k], t[k], wt[k]
    tri[px], w[px] = t, wt
    if len(px):
        over[px] = cells.locate(np.einsum("ij,ijk->ik", wt, uv[F[t]]))[2]
    ok = tri >= 0
    area = np.where(ok, area * p * p, 0.0)
    image = None
    if values is not None:
        image = np.full((H * W,) + values.shape[1:], float(fill))
        t = tri[ok]
        image[ok] = np.einsum("ij,ij...->i...", w[ok], values[F[t]]) if per_vertex else values[t]
        if not per_vertex and whole.dtype.kind in "iu" and np.any(values.astype(whole.dtype) != whole) and float(fill).is_integer():
            image = np.full(image.shape, int(fill), whole.dtype)     # numbers of faces too large for a float
            image[ok] = whole[t]
        image = image.reshape((H, W) + values.shape[1:])
    stretch = np.full(H * W, np.nan)
    stretch[ok] = np.asarray(flat["stretch_max"])[tri[ok]] if "stretch_max" in flat else np.nan
    if over.any():
        notes.append("%d pixels (overlap) stand for more than one place on the part: the flat lies on itself or is folded there" % int(over.sum()))
    thin = float(np.median(np.sqrt(np.abs(cells.det))))
    if thin < 0.5 * p:
        notes.append("a pixel is wider than most triangles (about %.2g): details of the mesh are lost, use a smaller mm_per_px" % thin)
    return {"image": image, "mask": ok.reshape(H, W), "points": _lift(V, F, tri, w).reshape(H, W, 3), "normals": _normals(V, F, tri).reshape(H, W, 3),
            "face": tri.reshape(H, W), "px_area_mm2": area.reshape(H, W), "stretch_max": stretch.reshape(H, W), "overlap": over.reshape(H, W),
            "x_mm": x, "y_mm": y, "mm_per_px": p, "side": side, "notes": notes}
