"""cadplane.py -- helpers of ``cad_solve_stress`` for flat parts: outline of a part, triangle mesh and plane-stress calculation.

Own implementation from textbook knowledge: 6-node triangles (quadratic displacement, curved edges), stress from the three interior points where it is
most accurate, carried to the nodes and averaged there by area.  Units: mm, N, MPa.
"""
from __future__ import annotations

import numpy as np

__all__: list[str] = []

_CORNER = np.radians(30.0)                                 # a larger turn of the outline is a corner, a smaller one part of a curve
_GROWTH = 0.25                                             # growth of the edge length per mm of distance
_MAX_NODES = 200_000


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _area(P):
    return 0.5 * float(_cross(P, np.roll(P, -1, 0)).sum())


class _Loop:
    """A closed outline with the material on its left side.  Short segments that turn a little at both ends are taken as a curve."""

    def __init__(self, P):
        self.P = P
        d = np.roll(P, -1, 0) - P
        self.d, self.len = d, np.linalg.norm(d, axis=1)
        self.total = float(self.len.sum())
        self.start = np.r_[0, np.cumsum(self.len)[:-1]]
        before = np.roll(d, 1, 0)
        self.turn = np.arctan2(_cross(before, d), (before * d).sum(1))          # at vertex i; above 0 = the outline turns to the left
        t0, t1 = self.turn, np.roll(self.turn, -1)
        near = np.minimum(np.roll(self.len, 1), np.roll(self.len, -1))
        curve = (t0 * t1 > 0) & (np.maximum(abs(t0), abs(t1)) < _CORNER) & (np.minimum(abs(t0), abs(t1)) > 1e-4) & (self.len < 2 * near)
        self.angle = np.where(curve, np.sign(t0) * np.minimum(abs(t0), abs(t1)), 0.0)      # the arc that a segment stands for
        n = np.column_stack([d[:, 1], -d[:, 0]]) / self.len[:, None]          # outward
        self.bulge = n * (0.5 * self.len * np.tan(self.angle / 4))[:, None]
        self.corners = np.flatnonzero(abs(self.turn) >= _CORNER)

    def at(self, s):
        """Points at the positions ``s`` (length along the outline from its first point, mm)."""
        s = np.asarray(s, float) % self.total
        i = np.clip(np.searchsorted(self.start, s, "right") - 1, 0, len(self.P) - 1)
        f = np.clip((s - self.start[i]) / self.len[i], 0, 1)[..., None]
        return self.P[i] + f * self.d[i] + 4 * f * (1 - f) * self.bulge[i]


def _loops(outline, holes):
    out = []
    for k, L in enumerate([outline, *holes]):
        what = "outline_mm" if k == 0 else f"holes_mm[{k - 1}]"
        P = np.asarray(L, float)
        if P.ndim != 2 or P.shape[1:] != (2,) or not np.isfinite(P).all():
            raise ValueError(f"{what} must be an (N, 2) table of finite numbers, at least 3 points")
        P = P[np.linalg.norm(P - np.roll(P, 1, 0), axis=1) > 1e-9 * max(np.ptp(P, axis=0).max(initial=0), 1e-300)]
        if len(P) < 3 or abs(_area(P)) < 1e-12 * np.ptp(P, axis=0).max(initial=0) ** 2:
            raise ValueError(f"{what} encloses no area")
        out.append(_Loop(P if (_area(P) > 0) == (k == 0) else P[::-1]))
    big = out[0].P
    for k, L in enumerate(out[1:]):
        if not _inside(L.P, [big]).all():
            raise ValueError(f"holes_mm[{k}] is not inside the outline")
    return out


def _inside(Q, polys):
    """Even-odd rule."""
    hit = np.zeros(len(Q), bool)
    for P in polys:
        a, b = P, np.roll(P, -1, 0)
        for s in range(0, len(a), 256):
            p, q = a[None, s:s + 256], b[None, s:s + 256]
            y = Q[:, None, 1]
            up = (p[..., 1] > y) != (q[..., 1] > y)
            dy = np.where(up, q[..., 1] - p[..., 1], 1.0)
            hit ^= ((up & (Q[:, None, 0] < p[..., 0] + (y - p[..., 1]) / dy * (q[..., 0] - p[..., 0]))).sum(1) % 2).astype(bool)
    return hit


def region_outline(region, mm):
    """Outline and holes of a picture region, in mm; the centre of pixel (row, column) is at (column, row) * mm.  The stairs of the pixels are smoothed."""
    from scipy import ndimage as ndi
    lab, n = ndi.label(region)
    if n != 1:
        raise ValueError("the region is empty" if n == 0 else f"the region has {n} separate parts; a stress calculation needs one connected part")
    R = np.pad(region, 1)
    edges = {}                                             # walk along the pixel edges with the material on one side
    for dy, dx, a, b in ((-1, 0, (0, 0), (0, 1)), (0, 1, (0, 1), (1, 1)), (1, 0, (1, 1), (1, 0)), (0, -1, (1, 0), (0, 0))):
        r, c = np.nonzero(R & ~np.roll(R, (-dy, -dx), (0, 1)))
        for p, q in zip(zip(r + a[0], c + a[1]), zip(r + b[0], c + b[1])):
            edges.setdefault((int(p[0]), int(p[1])), []).append((int(q[0]), int(q[1])))
    loops = []
    while edges:
        start = next(iter(edges))
        path, here, came = [start], start, None
        while True:
            nxt = edges[here]
            k = 0
            if len(nxt) > 1 and came is not None:          # two corners touch: stay with the same part
                k = int(np.argmax([came[1] * (q[0] - here[0]) - came[0] * (q[1] - here[1]) for q in nxt]))
            q = nxt.pop(k)
            if not nxt:
                del edges[here]
            came, here = (q[0] - here[0], q[1] - here[1]), q
            if here == start:
                break
            path.append(here)
        P = np.array(path, float)
        P = 0.5 * (P + np.roll(P, -1, 0))[:, ::-1] - 1.5    # middles of the pixel edges, (x, y), without the border
        if len(P) >= 12:
            loops.append(_smooth(P) * mm)
    if not loops:
        raise ValueError("the region is too small: it needs at least a few pixels across")
    loops.sort(key=lambda P: -abs(_area(P)))
    return loops[0], loops[1:]


def _smooth(P, w=6):
    from scipy import ndimage as ndi
    n = len(P)
    w = min(w, n // 4)
    a, b = P - np.roll(P, w, 0), np.roll(P, -w, 0) - P
    turn = abs(np.arctan2(_cross(a, b), (a * b).sum(1)))
    top = (turn >= np.radians(50)) & (turn >= ndi.maximum_filter1d(turn, 2 * w + 1, mode="wrap") - 1e-12)
    cut = np.flatnonzero(top)
    cut = cut[np.r_[True, np.diff(cut) > w]] if len(cut) else cut
    if len(cut) > 1 and cut[0] + n - cut[-1] <= w:
        cut = cut[:-1]
    if len(cut) < 2:
        return ndi.gaussian_filter1d(P, 4.0, axis=0, mode="wrap")[::max(1, min(4, n // 24))]
    out = []
    lines = []
    for i, j in zip(cut, np.r_[cut[1:], cut[0] + n]):       # between two corners: one smooth piece, its ends found by the neighbours
        lines.append(P[np.arange(i, j + 1) % n])
    fit = []
    for Q in lines:
        q = Q[2:-2] if len(Q) > 8 else Q
        c = q.mean(0)
        u = np.linalg.svd(q - c, full_matrices=False)[2][0]
        u = u if (Q[-1] - Q[0]) @ u > 0 else -u
        off = _cross(q - c, u)
        fit.append((c, u, abs(off).max() < 1.0))
    for k, Q in enumerate(lines):
        c, u, straight = fit[k]
        c0, u0, s0 = fit[k - 1]
        p = Q[0]
        if straight and s0 and abs(_cross(u0, u)) > 0.3:   # the corner is where the two straight lines meet
            t = _cross(c - c0, u) / _cross(u0, u)
            m = c0 + t * u0
            p = m if np.linalg.norm(m - p) < 4 else p
        out.append(p[None])
        if not straight:
            g = ndi.gaussian_filter1d(Q, 3.0, axis=0, mode="nearest")
            out.append(g[4:-4:4])
    return np.concatenate(out)


class _Size:
    """Wanted edge length: ``h``, shorter at curves, at inner corners and where the part is narrow; it grows with the distance from there."""

    def __init__(self, loops, h, per_turn, refine):
        S, s = [], []
        polys = [L.P for L in loops]
        A = np.concatenate(polys)
        D = np.concatenate([L.d for L in loops])
        out = np.concatenate([np.column_stack([L.d[:, 1], -L.d[:, 0]]) / L.len[:, None] for L in loops])
        for L in loops:
            c = np.abs(L.angle) > 0
            mid = L.at(L.start + 0.5 * L.len)
            S.append(mid[c])
            s.append(L.len[c] / np.abs(L.angle[c]) * 2 * np.pi / per_turn)
            inner = L.corners[L.turn[L.corners] < 0]
            S.append(L.P[inner])
            s.append(np.full(len(inner), h / 8))
            k = np.maximum(np.ceil(L.len / h).astype(int), 1)          # narrow places: distance straight across the material
            i = np.repeat(np.arange(len(k)), k)
            f = (np.concatenate([np.arange(m) for m in k]) + 0.5) / k[i]
            Q, n = L.at(L.start[i] + f * L.len[i]), np.column_stack([-L.d[i, 1], L.d[i, 0]]) / L.len[i, None]
            for a in range(0, len(Q), 256):
                q, m = Q[a:a + 256, None], n[a:a + 256, None]
                den = _cross(m, D[None])
                den = np.where(abs(den) < 1e-12, np.inf, den)
                t, w = _cross(A[None] - q, D[None]) / den, _cross(A[None] - q, m) / den
                facing = (m * out[None]).sum(2) > 0.5          # the other side, not the next edge at a corner
                t = np.where((w >= 0) & (w <= 1) & (t > 1e-6 * h) & facing, t, np.inf).min(1)
                S.append(Q[a:a + 256])
                s.append(t / 2.5)
        for c, r, e in refine:
            S.append(c[None])
            s.append(np.array([e - _GROWTH * r]))
        S, s = np.concatenate(S), np.concatenate(s)
        keep = s < h
        self.S, self.s, self.h = S[keep], s[keep], h
        self.floor = min([h] + [e for *_, e in refine] + [float(v) for v in s[keep] if v > 0])

    def __call__(self, Q):
        out = np.full(len(Q), self.h)
        for a in range(0, len(self.S), 400):
            d = np.linalg.norm(Q[:, None] - self.S[None, a:a + 400], axis=2)
            out = np.minimum(out, (self.s[a:a + 400] + _GROWTH * d).min(1))
        return np.maximum(out, self.floor)


def triangulate(loops, h, per_turn, refine=()):
    """Triangles with 6 nodes.  Returns nodes, triangles (corners, then the middles of 01, 12, 20), boundary edges (a, b, middle, loop, position a, position b)."""
    from scipy.spatial import Delaunay, cKDTree
    size = _Size(loops, h, per_turn, refine)
    B, seg = [], []                                        # boundary points and the edges between them
    for k, L in enumerate(loops):
        stops = np.r_[L.start[L.corners], L.start[L.corners[0]] + L.total] if len(L.corners) else np.array([0, L.total])
        pos = []
        for i, j in zip(stops[:-1], stops[1:]):
            t = np.linspace(i, j, min(max(int(np.ceil((j - i) / size.floor * 2)), 64), 200_000) + 1)
            q = L.at(t)
            ds = np.linalg.norm(np.diff(q, axis=0), axis=1)
            w = np.r_[0, np.cumsum(ds / size(0.5 * (q[1:] + q[:-1])))]
            cnt = max(int(np.ceil(w[-1])), 1 if len(L.corners) > 2 else 6)
            pos.append(np.interp(np.linspace(0, w[-1], cnt + 1)[:-1], w, t))
        pos = np.concatenate(pos)
        a = len(B) and sum(len(b) for b in B)
        B.append(L.at(pos))
        nxt = np.r_[pos[1:], pos[0] + L.total]
        seg += [[a + i, a + (i + 1) % len(pos), k, pos[i], nxt[i]] for i in range(len(pos))]
    P = np.concatenate(B)
    if len(P) > _MAX_NODES // 8:
        raise ValueError(f"the outline needs {len(P)} points at this edge length; use a larger edge_mm")

    def split_missing(P, seg):
        """Halve every boundary edge that the triangles do not contain."""
        for _ in range(30):
            T = Delaunay(P).simplices
            E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
            have = set(map(tuple, E.tolist()))
            new, extra = [], []
            for a, b, k, s, t in seg:
                if (min(a, b), max(a, b)) in have:
                    new.append([a, b, k, s, t])
                else:
                    m, c = 0.5 * (s + t), len(P) + len(extra)
                    extra.append(loops[k].at(m))
                    new += [[a, c, k, s, m], [c, b, k, m, t]]
            if not extra:
                return P, seg, T
            P, seg = np.vstack([P, extra]), new
        raise ValueError("the outline could not be meshed: two edges touch or cross, or an angle is too sharp")
    P, seg, T = split_missing(P, seg)

    def border():
        order = {}
        for a, b, k, *_ in seg:
            order.setdefault(k, {})[a] = b
        out = []
        for nx in order.values():
            i = first = next(iter(nx))
            path = [i]
            while nx[i] != first:
                i = nx[i]
                path.append(i)
            out.append(P[path])
        return out
    polys = border()
    edge_mid = np.array([0.5 * (P[a] + P[b]) for a, b, *_ in seg])
    edge_len = np.array([np.linalg.norm(P[a] - P[b]) for a, b, *_ in seg])
    tree_b = cKDTree(edge_mid)

    def allowed(Q):
        d, i = tree_b.query(Q)
        return (d > 0.6 * edge_len[i]) & _inside(Q, polys)
    nb = len(P)
    for _ in range(60):                                    # put points into the middle of triangles that are too large
        A, b, c = P[T[:, 0]], P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]
        D = 2 * _cross(b, c)
        ok = abs(D) > 1e-14 * size.h ** 2
        A, b, c, D = A[ok], b[ok], c[ok], D[ok]
        bb, cc = (b * b).sum(1), (c * c).sum(1)
        u = np.column_stack([c[:, 1] * bb - b[:, 1] * cc, b[:, 0] * cc - c[:, 0] * bb]) / D[:, None]
        rad, C = np.linalg.norm(u, axis=1), A + u
        inside = _inside(A + (b + c) / 3, polys)
        want = size(C)
        q = np.flatnonzero(inside & (rad > 0.68 * want))
        q = q[allowed(C[q])] if len(q) else q
        if not len(q):
            break
        q = q[np.argsort(-rad[q] / want[q])]
        Q, w = C[q], want[q]
        free = np.ones(len(Q), bool)                       # largest first, neighbours wait for the next turn
        near = cKDTree(Q).query_ball_point(Q, 0.75 * w)
        for i, js in enumerate(near):
            if free[i]:
                for j in js:
                    if j > i:
                        free[j] = False
        P = np.vstack([P, Q[free]])
        if len(P) > _MAX_NODES // 4:
            raise ValueError(f"the mesh needs more than {_MAX_NODES} nodes; use a larger edge_mm")
        T = Delaunay(P).simplices
    for _ in range(6):                                     # even the triangles out
        T = T[_inside(P[T].mean(1), polys)]
        s, k = np.zeros_like(P), np.zeros(len(P))
        for a, b in ((0, 1), (1, 2), (2, 0)):
            np.add.at(s, T[:, a], P[T[:, b]])
            np.add.at(s, T[:, b], P[T[:, a]])
            np.add.at(k, T[:, a], 1)
            np.add.at(k, T[:, b], 1)
        new = P.copy()
        mv = np.arange(nb, len(P))
        mv = mv[k[mv] > 0]
        q = 0.5 * P[mv] + 0.5 * s[mv] / k[mv, None]
        good = allowed(q)
        new[mv[good]] = q[good]
        P = new
        T = Delaunay(P).simplices
    P, seg, T = split_missing(P, seg)
    T = T[_inside(P[T].mean(1), border())]
    ar = _cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    T = np.where((ar < 0)[:, None], T[:, [0, 2, 1]], T)
    flat = abs(ar) < 1e-10 * size.h ** 2
    T = T[~flat]
    used = np.unique(T)
    where = np.full(len(P), -1)
    where[used] = np.arange(len(used))
    P, T = P[used], where[T]
    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    E, inv, cnt = np.unique(E, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(3, -1)
    mid = P[E].mean(1)
    num = {tuple(e): i for i, e in enumerate(E.tolist())}
    edges = []
    for a, b, k, s, t in seg:
        a, b = int(where[a]), int(where[b])
        i = num.get((min(a, b), max(a, b)))
        if i is None or cnt[i] != 1:
            raise ValueError("the outline could not be meshed: two edges touch or cross")
        mid[i] = loops[k].at(0.5 * (s + t))
        edges.append((a, b, len(P) + i, k, s, t))
    if (cnt == 1).sum() != len(edges):
        raise ValueError("the outline could not be meshed: two edges touch or cross")
    return np.vstack([P, mid]), np.column_stack([T, inv.T + len(P)]), edges


_Q6 = np.array([[0.108103018168070, 0.445948490915965, 0.445948490915965], [0.816847572980459, 0.091576213509771, 0.091576213509771]])
_L6 = np.concatenate([np.array([np.roll(r, k) for k in range(3)]) for r in _Q6])
_W6 = np.repeat([0.223381589678011, 0.109951743655322], 3)
_L3 = np.array([[4, 1, 1], [1, 4, 1], [1, 1, 4]]) / 6.0


def _shape(L):
    """Values and derivatives (towards L1 and L2, with L0 = 1 - L1 - L2) of the 6 functions."""
    a, b, c = L.T
    N = np.column_stack([a * (2 * a - 1), b * (2 * b - 1), c * (2 * c - 1), 4 * a * b, 4 * b * c, 4 * c * a])
    z = 0 * a
    d1 = np.column_stack([1 - 4 * a, 4 * b - 1, z, 4 * (a - b), 4 * c, -4 * c])
    d2 = np.column_stack([1 - 4 * a, z, 4 * c - 1, -4 * b, 4 * b, 4 * (a - c)])
    return N, np.stack([d1, d2], 1)


def _gradients(X, T, L):
    N, d = _shape(L)
    J = np.einsum("qia,mak->mqik", d, X[T])
    det = J[..., 0, 0] * J[..., 1, 1] - J[..., 0, 1] * J[..., 1, 0]
    if det.min() <= 0:
        raise ValueError("a triangle at a curved edge is folded; use a smaller edge_mm")
    inv = np.stack([np.stack([J[..., 1, 1], -J[..., 0, 1]], -1), np.stack([-J[..., 1, 0], J[..., 0, 0]], -1)], -2) / det[..., None, None]
    return N, np.einsum("mqki,qia->mqak", inv, d), det


def solve(X, T, t, E, nu, held, value, load):
    """Displacement (n, 2), force of the supports at every node, stress of every element at its nodes (m, 6, 3) = xx, yy, xy, element areas."""
    import scipy.sparse as sp
    from scipy.sparse.linalg import splu
    C = E / (1 - nu * nu) * np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])

    def strain_matrix(G):
        B = np.zeros(G.shape[:2] + (3, 12))
        B[..., 0, 0::2] = B[..., 2, 1::2] = G[..., 0]
        B[..., 1, 1::2] = B[..., 2, 0::2] = G[..., 1]
        return B
    _, G, det = _gradients(X, T, _L6)
    B = strain_matrix(G)
    w = 0.5 * _W6 * det
    K = np.einsum("mq,mqia,ij,mqjb->mab", w * t, B, C, B, optimize=True)
    dof = np.stack([2 * T, 2 * T + 1], -1).reshape(len(T), 12)
    K = sp.csc_matrix((K.ravel(), (np.repeat(dof, 12, axis=1).ravel(), np.tile(dof, (1, 12)).ravel())), shape=(2 * len(X),) * 2)
    h, u, f = held.ravel(), np.where(held, value, 0.0).ravel(), load.ravel()
    i = np.flatnonzero(~h)
    b = f[i] - (K @ u)[i]
    u[i] = splu(K[i][:, i], permc_spec="MMD_AT_PLUS_A", options={"SymmetricMode": True}).solve(b)
    R = (K @ u - f).reshape(-1, 2)
    _, G3, _ = _gradients(X, T, _L3)
    s = np.einsum("ij,mqjb,mb->mqi", C, strain_matrix(G3), u[dof])
    corner = 2 * s - s.sum(1, keepdims=True) / 3
    S = np.concatenate([corner, 0.5 * (corner + np.roll(corner, -1, 1))], 1)
    return u.reshape(-1, 2), R, S, w.sum(1)


def nodal(T, S, area, n):
    """Area-weighted mean at the nodes, and largest minus smallest von Mises stress among the elements around each node."""
    k = np.zeros(n)
    m = np.zeros((n, 3))
    hi, lo = np.full(n, -np.inf), np.full(n, np.inf)
    vm = np.sqrt(S[..., 0] ** 2 - S[..., 0] * S[..., 1] + S[..., 1] ** 2 + 3 * S[..., 2] ** 2)
    for j in range(T.shape[1]):
        np.add.at(k, T[:, j], area)
        np.add.at(m, T[:, j], S[:, j] * area[:, None])
        np.maximum.at(hi, T[:, j], vm[:, j])
        np.minimum.at(lo, T[:, j], vm[:, j])
    gap = hi - lo
    for a, b, c in ((0, 1, 3), (1, 2, 4), (2, 0, 5)):      # a middle node has one or two elements only: it takes the larger gap of its ends
        gap[T[:, c]] = np.maximum(gap[T[:, c]], np.maximum(gap[T[:, a]], gap[T[:, b]]))
    return m / k[:, None], gap
