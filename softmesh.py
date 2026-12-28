"""softmesh.py -- a solid (tetrahedral) mesh inside a closed triangle surface, for :mod:`softbody` (provisional names).

The surface is ``(vertices (N,3), faces (M,3))``, the mesh type of the rest of the library.  Lengths are millimetres.

Method: points are spread over the surface at the wanted edge length (corners and sharp edges first, so that they are kept),
a body-centred cubic lattice fills the inside, ``scipy.spatial.Delaunay`` connects them, and the tetrahedra whose centre is
inside the surface (generalized winding number) are kept.  Flat tetrahedra ("slivers") are removed by moving interior points
at random and connecting again, the idea of Tournois, Srinivasan and Alliez, "Perturbing Slivers in 3D Delaunay Meshes" (2009).

What is checked before a mesh is returned: its outside is closed and every edge has two triangles, its volume agrees with the
volume of the surface, and no tetrahedron is flatter than ``min_dihedral_deg``.  Otherwise ``ValueError`` with the reason.
"""
from __future__ import annotations

import warnings

import numpy as np

import meshrepair
from mesh_props import mesh_volume

__all__ = ["soft_solid_mesh", "soft_box_mesh"]

_TET_FACES = np.array([[1, 2, 3], [0, 3, 2], [0, 1, 3], [0, 2, 1]])   # outward for positive volume
_MAX_POINTS = 60_000
_GROWTH = 0.45             # how much longer the edges get per mm of distance from a refined place


def _positive(value, name: str) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number (got {value!r})") from None
    if not np.isfinite(v) or v <= 0:
        raise ValueError(f"{name} must be a finite number above 0 (got {value!r})")
    return v


def _tet_volumes(X, T) -> np.ndarray:
    a, b, c, d = (X[T[:, i]] for i in range(4))
    return np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) / 6.0


def _tet_dihedrals_deg(X, T) -> np.ndarray:
    """The six dihedral angles of every tetrahedron -> ``(M, 6)`` degrees."""
    P = X[T]
    n = np.stack([np.cross(P[:, f[1]] - P[:, f[0]], P[:, f[2]] - P[:, f[0]]) for f in _TET_FACES], axis=1)
    n = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-300)
    pairs = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    cos = np.stack([-np.einsum("ij,ij->i", n[:, i], n[:, j]) for i, j in pairs], axis=1)
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


P2_EDGES = np.array([[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]])      # middle nodes 4..9 of the 10-node tetrahedron


def _quadrature14():
    """Points (barycentric) and weights (sum 1) exact to degree 5, all weights positive (Walkington's 14-point rule)."""
    a1, a2 = 0.31088591926330060980, 0.092735250310891226402
    b = 0.045503704125649649492
    w1, w2, w3 = 0.018781320953002641800 * 6, 0.012248840519393658257 * 6, 0.0070910034628469110730 * 6
    q, w = [], []
    for a, ww in ((a1, w1), (a2, w2)):
        for i in range(4):
            p = [a] * 4
            p[i] = 1 - 3 * a
            q.append(p)
            w.append(ww)
    for i, j in P2_EDGES:
        p = [0.5 - b] * 4
        p[i] = p[j] = b
        q.append(p)
        w.append(w3)
    return np.array(q), np.array(w)


def _p2_shape(L):
    """Shape functions ``(Q, 10)`` and their derivatives by the reference coordinates ``(Q, 10, 3)`` at barycentric points."""
    L = np.atleast_2d(L)
    dL = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
    i, j = P2_EDGES.T
    N = np.concatenate([L * (2 * L - 1), 4 * L[:, i] * L[:, j]], axis=1)
    dN = np.concatenate([(4 * L - 1)[:, :, None] * dL, 4 * (L[:, i, None] * dL[j] + L[:, j, None] * dL[i])], axis=1)
    return N, dN


def _p2_mesh(mesh) -> dict:
    """Corner nodes followed by the edge middles, and the 10-node connection; curved middles are put in place where the element stays sound.

    Returns ``X (N2,3)``, ``T10 (M,10)``, ``edges``, ``n_corner``, ``n_straightened`` (elements whose curved edge would have folded them).
    """
    X, T = np.asarray(mesh["nodes"], float), np.asarray(mesh["tets"], np.int64)
    e = np.sort(T[:, P2_EDGES].reshape(-1, 2), axis=1)
    edges, inv = np.unique(e, axis=0, return_inverse=True)
    n = len(X)
    mid = 0.5 * (X[edges[:, 0]] + X[edges[:, 1]])
    T10 = np.concatenate([T, n + inv.reshape(-1, 6)], axis=1)
    X2 = np.concatenate([X, mid])
    straightened = 0
    if len(mesh.get("curved_edges", ())):
        ce = np.sort(np.asarray(mesh["curved_edges"], np.int64), axis=1)
        k = np.searchsorted(edges[:, 0] * n + edges[:, 1], ce[:, 0] * n + ce[:, 1])
        X2[n + k] = mesh["curved_points"]
        L = np.concatenate([_quadrature14()[0], np.eye(4)])
        dN = _p2_shape(L)[1]
        ref = 6 * _tet_volumes(X, T)
        for _ in range(20):
            J = np.linalg.det(np.einsum("mai,qaj->mqij", X2[T10], dN))
            bad = (J < 0.2 * ref[:, None]).any(axis=1)
            if not bad.any():
                break
            straightened += int(bad.sum())
            m = np.unique(T10[bad][:, 4:]) - n
            X2[n + m] = mid[m]
    return {"X": X2, "T10": T10, "edges": edges, "n_corner": n, "n_straightened": straightened}


def _outside_faces(T) -> np.ndarray:
    """Triangles that belong to one tetrahedron only, outward -> ``(K, 3)``."""
    F = T[:, _TET_FACES].reshape(-1, 3)
    key = np.sort(F, axis=1)
    _, first, count = np.unique(key, axis=0, return_index=True, return_counts=True)
    return F[np.sort(first[count == 1])]


def _winding_number(P, V, F) -> np.ndarray:
    """Generalized winding number of the surface at the points: 1 inside, 0 outside (Van Oosterom and Strackee's solid angle)."""
    tri = V[F]
    out = np.empty(len(P))
    step = max(1, int(3_000_000 // max(len(F), 1)))
    for s in range(0, len(P), step):
        r = tri[None] - P[s:s + step, None, None, :]
        ln = np.sqrt(np.einsum("...i,...i->...", r, r))
        a, b, c = r[:, :, 0], r[:, :, 1], r[:, :, 2]
        det = np.einsum("...i,...i->...", a, np.cross(b, c))
        den = (ln[..., 0] * ln[..., 1] * ln[..., 2] + np.einsum("...i,...i->...", a, b) * ln[..., 2]
               + np.einsum("...i,...i->...", b, c) * ln[..., 0] + np.einsum("...i,...i->...", c, a) * ln[..., 1])
        out[s:s + step] = np.arctan2(det, den).sum(axis=1) / (2.0 * np.pi)
    return out


def _closed_surface(mesh):
    try:
        V, F = mesh
    except (TypeError, ValueError):
        raise ValueError("mesh must be (vertices, faces)") from None
    V = np.asarray(V, float)
    F = np.asarray(F)
    if V.ndim != 2 or V.shape[1] != 3 or F.ndim != 2 or F.shape[1] != 3 or len(F) < 4:
        raise ValueError("mesh must be vertices (N, 3) and at least 4 triangles (M, 3)")
    if not np.all(np.isfinite(V)):
        raise ValueError("the vertices contain NaN or infinity")
    size = float(np.ptp(V, axis=0).max())
    V, F = meshrepair.weld_vertices(V, F, tol=1e-9 * size)[:2]
    F = np.asarray(F, np.int64)
    n_open = len(meshrepair.boundary_edges(V, F))
    if n_open:
        raise ValueError(f"the surface is open: {n_open} edges belong to one triangle only, so it has no inside. "
                         "Close it first, for example with meshrepair.fill_holes")
    if not meshrepair.is_edge_manifold(V, F):
        raise ValueError("an edge of the surface belongs to more than two triangles, so the inside is not defined")
    e = np.sort(F[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    d = F[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    same = np.unique(d, axis=0)
    if len(same) != len(e):
        raise ValueError("the triangles do not all turn the same way; use meshrepair.orient_consistent first")
    vol = mesh_volume((V, F))
    if vol < 0:
        F, vol = F[:, ::-1].copy(), -vol
    if vol <= 1e-9 * size ** 3:
        raise ValueError("the surface encloses no volume")
    return V, F, vol


def _sharp(V, F, angle_deg):
    """Feature edges (pairs) and corners (vertex numbers) of the surface."""
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-300)
    e = np.sort(F[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    owner = np.repeat(np.arange(len(F)), 3)
    order = np.lexsort((e[:, 1], e[:, 0]))
    e, owner = e[order], owner[order]
    cos = np.einsum("ij,ij->i", n[owner[0::2]], n[owner[1::2]])
    fe = e[0::2][cos < np.cos(np.radians(angle_deg))]
    corners = []
    if len(fe):
        deg = np.bincount(fe.ravel(), minlength=len(V))
        for v in np.flatnonzero(deg):
            inc = fe[(fe == v).any(axis=1)]
            if deg[v] != 2:
                corners.append(v)
                continue
            u = V[inc.sum(axis=1) - v] - V[v]
            u /= np.linalg.norm(u, axis=1, keepdims=True)
            if u[0] @ u[1] > -np.cos(np.radians(angle_deg)):
                corners.append(v)
    return fe, np.array(corners, int)


def _feature_points(V, fe, corners, size):
    """Points along the sharp lines, evenly spaced between corners (or around a closed line)."""
    pts = [V[corners]] if len(corners) else []
    adj = {}
    for k, (a, b) in enumerate(fe):
        adj.setdefault(a, []).append((b, k))
        adj.setdefault(b, []).append((a, k))
    used = np.zeros(len(fe), bool)
    cset = set(corners.tolist())

    def walk(start, nxt, k):
        chain = [start, nxt]
        used[k] = True
        while chain[-1] not in cset and chain[-1] != start:
            step = [(w, j) for w, j in adj[chain[-1]] if not used[j]]
            if not step:
                break
            used[step[0][1]] = True
            chain.append(step[0][0])
        return np.array(chain)

    chains = [walk(c, w, k) for c in corners for w, k in adj.get(c, []) if not used[k]]
    for k in range(len(fe)):
        if not used[k]:
            chains.append(walk(fe[k][0], fe[k][1], k))
    for ch in chains:
        P = V[ch]
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        fine = np.unique(np.r_[s, np.linspace(0, s[-1], 2001)])
        at = np.stack([np.interp(0.5 * (fine[1:] + fine[:-1]), s, P[:, i]) for i in range(3)], axis=1)
        c = np.r_[0, np.cumsum(np.diff(fine) / size(at))]        # length counted in wanted edges
        n = max(1, int(round(c[-1])))
        closed = ch[0] == ch[-1]
        if closed:
            n = max(n, 3)
        t = np.interp(np.linspace(0, c[-1], n + 1), c, fine)
        t = t[:-1] if closed else t[1:-1]
        pts.append(np.stack([np.interp(t, s, P[:, i]) for i in range(3)], axis=1))
    return np.concatenate(pts) if pts else np.zeros((0, 3))


def _surface_points(V, F, size, fixed, rng):
    """Spread points over the surface: a dense random sample thinned to a spacing, then a few rounds of centring."""
    from scipy.spatial import cKDTree
    a = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)

    def spread(n):
        k = rng.choice(len(F), n, p=a / a.sum())
        u, v = rng.random(n), rng.random(n)
        s = np.sqrt(u)
        return k, (1 - s)[:, None] * V[F[k, 0]] + (s * (1 - v))[:, None] * V[F[k, 1]] + (s * v)[:, None] * V[F[k, 2]]

    w = 1.0 / size(spread(20_000)[1]) ** 2               # wanted points per area, up to a factor
    n = int(min(max(60 * a.sum() * w.mean() / 0.866, 2000), 1_500_000))
    k, S = spread(int(min(n * w.max() / w.mean(), 6_000_000)))
    keep = rng.random(len(S)) < 1.0 / (size(S) ** 2 * w.max())
    k, S = k[keep], S[keep]
    n, h = len(S), size(S)
    nf = len(fixed)
    alive = np.ones(n, bool)
    if nf:
        alive &= cKDTree(fixed).query(S)[0] > 0.62 * h
    tree = cKDTree(S)
    pick = []
    for i in range(n):
        if alive[i]:
            pick.append(i)
            alive[tree.query_ball_point(S[i], 0.78 * h[i])] = False
    P = S[pick]
    for _ in range(12):
        A = np.concatenate([fixed, P])
        own = cKDTree(A).query(S)[1]
        cnt = np.maximum(np.bincount(own, minlength=len(A)), 1)
        c = np.stack([np.bincount(own, S[:, i], len(A)) / cnt for i in range(3)], axis=1)[nf:]
        near = tree.query(c)[1]
        P = S[near]
    nrm = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-300)
    return P, nrm[k[near]], _Skin(S, nrm[k], tree, h)


class _Skin:
    """Dense samples of the surface with their directions: nearest place on the same side of a sharp line."""

    def __init__(self, S, N, tree, h):
        self.S, self.N, self.tree, self.h = S, N, tree, h

    def onto(self, P, normal):
        j = self.tree.query(P)[1]
        same = np.einsum("ij,ij->i", self.N[j], np.broadcast_to(normal, P.shape)) > 0.8
        return self.S[j], self.N[j], same

    def surely_inside(self, P):
        """Behind all of the 8 nearest samples.  The rest has to be asked exactly."""
        inside = np.zeros(len(P), bool)
        for i in range(0, len(P), 200_000):
            Q = P[i:i + 200_000]
            j = self.tree.query(Q, k=8)[1]
            inside[i:i + 200_000] = (np.einsum("nki,nki->nk", Q[:, None] - self.S[j], self.N[j]) < 0).all(axis=1)
        return inside

    def deep(self, P):
        """Is the point inside, at least 0.3 edge lengths below the surface?"""
        d, j = self.tree.query(P)
        return (d > 0.3 * self.h[j]) & (np.einsum("ij,ij->i", P - self.S[j], self.N[j]) < 0)


def _bcc(lo, hi, h):
    a = h / 0.933        # cube edge: tetrahedron edges are a (2 of them) and 0.866 a (4 of them), 0.91 a on average
    n = np.ceil((hi - lo) / a).astype(int) + 1
    g = np.stack(np.meshgrid(*[np.arange(k) for k in n], indexing="ij"), axis=-1).reshape(-1, 3).astype(float)
    off = 0.5 * (hi - lo - (n - 1) * a)
    return np.concatenate([g, g + 0.5]) * a + lo + off


def _size(h, refine):
    """Wanted edge length as a function of the position: ``h``, and shorter around the places of ``refine``."""
    spots = []
    for k, r in enumerate(refine):
        c = np.asarray(r["center_mm"], float)
        if c.shape != (3,) or not np.all(np.isfinite(c)):
            raise ValueError(f"refine[{k}]: center_mm must be 3 finite numbers")
        spots.append((c, _positive(r["radius_mm"], "radius_mm"), _positive(r["edge_mm"], "edge_mm of refine")))

    def size(P):
        out = np.full(len(P), h)
        for c, r, e in spots:
            out = np.minimum(out, e + _GROWTH * np.maximum(np.linalg.norm(P - c, axis=1) - r, 0.0))
        return out

    return size, min([h] + [e for _, _, e in spots]), spots


def _lattice(lo, hi, h, hmin, size, spots):
    """Body-centred cubic points; near refined places lattices of half, a quarter ... of the edge length."""
    from scipy.spatial import cKDTree
    levels = 1 + int(np.ceil(np.log2(h / hmin) - 1e-9))
    done = np.zeros((0, 3))
    for j in reversed(range(levels)):                    # finest first
        e = max(h / 2 ** j, hmin)
        boxes = [(lo, hi)]
        if j:                                            # around every place, as far as this level is wanted
            reach = [(c, r + max(1.42 * e - f, 0.0) / _GROWTH + e) for c, r, f in spots if f < 1.42 * e]
            boxes = [(np.maximum(lo, c - q), np.minimum(hi, c + q)) for c, q in reach]
        for l, u in boxes:
            if np.any(u <= l):
                continue
            if np.prod((u - l) / e) > 4e6:
                raise ValueError("the refined region holds too many points; use a smaller radius_mm or a larger edge_mm there")
            B = _bcc(l, u, e)
            s = size(B)
            B = B[((s >= 0.71 * e) | (j == levels - 1)) & ((s < 1.42 * e) | (j == 0))]
            if len(done) and len(B):
                B = B[cKDTree(done).query(B)[0] > 0.7 * e]
            done = np.concatenate([done, B])
    return done


def _agree(T, size):
    """The sign of the volume of a flat tetrahedron is only rounding: turn it so that shared triangles run in opposite directions."""
    for _ in range(8):
        F = T[:, _TET_FACES].reshape(-1, 3)
        r = F.argmin(axis=1)
        F = np.stack([F[np.arange(len(F)), (r + i) % 3] for i in range(3)], axis=1)
        _, inv, cnt = np.unique(F, axis=0, return_inverse=True, return_counts=True)
        twice = np.flatnonzero(cnt[inv.ravel()] > 1)
        if not len(twice):
            break
        o = twice[np.argsort(inv.ravel()[twice], kind="stable")] // 4
        a, b = o[0::2], o[1::2]
        turn = np.unique(np.where(size[a] < size[b], a, b))
        T[turn] = T[turn][:, [0, 2, 1, 3]]
    return T


def _worst(P, T) -> np.ndarray:
    """Smallest dihedral angle of every tetrahedron; 0 when it is turned inside out."""
    return np.where(_tet_volumes(P, T) > 0, _tet_dihedrals_deg(P, T).min(axis=1), 0.0)


class _Inside:
    """Is the centre of a tetrahedron inside the surface?  Remembers the answer until one of its corners moves."""

    def __init__(self, V, F, n, n_fixed=0):
        self.V, self.F, self.n, self.n_fixed = V, F, np.uint64(n), n_fixed
        self.key = np.zeros(0, np.uint64)
        self.val = np.zeros(0, bool)
        self.pos = None

    def __call__(self, P, T):
        if self.pos is not None and len(self.key):
            moved = (self.pos != P).any(axis=1)
            k, drop = self.key.copy(), np.zeros(len(self.key), bool)
            for _ in range(4):
                drop |= moved[(k % self.n).astype(np.int64)]
                k //= self.n
            self.key, self.val = self.key[~drop], self.val[~drop]
        self.pos = P.copy()
        t = np.sort(T, axis=1).astype(np.uint64)
        key = ((t[:, 0] * self.n + t[:, 1]) * self.n + t[:, 2]) * self.n + t[:, 3]
        new = ~np.isin(key, self.key)
        if new.any():
            val = _winding_number(P[T[new]].mean(axis=1), self.V, self.F) > 0.5
            self.key, self.val = np.r_[self.key, key[new]], np.r_[self.val, val]
            o = np.argsort(self.key)
            self.key, self.val = self.key[o], self.val[o]
        return self.val[np.searchsorted(self.key, key)]


def _peel(P, T, n_surf, limit_deg=8.0):
    """Take off flat tetrahedra that lie on the outside with all corners on the surface, where the outside stays one skin."""
    for _ in range(6):
        cand = np.flatnonzero((T < n_surf).all(axis=1))
        cand = cand[_tet_dihedrals_deg(P, T[cand]).min(axis=1) < limit_deg] if len(cand) else cand
        if not len(cand):
            break
        S = np.sort(_outside_faces(T), axis=1)
        out = set(map(tuple, S.tolist()))
        oute = {e for f in out for e in ((f[0], f[1]), (f[0], f[2]), (f[1], f[2]))}
        outv = set(S.ravel().tolist())
        drop, touched = [], set()
        for t in cand:
            tet = sorted(T[t].tolist())
            if touched & set(tet):
                continue
            opp = [v for v in tet if tuple(w for w in tet if w != v) in out]
            if len(opp) == 1:
                ok = opp[0] not in outv
            elif len(opp) == 2:                      # the two outside faces share the edge without the two opposite corners
                ok = tuple(sorted(opp)) not in oute
            else:
                ok = len(opp) == 3
            if ok:
                drop.append(t)
                touched |= set(tet)
        if not drop:
            break
        T = np.delete(T, drop, axis=0)
    return T


def _bad_edges(T):
    """Corners of outside edges that do not have exactly two outside triangles."""
    S = _outside_faces(T)
    e, c = np.unique(np.sort(S[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0, return_counts=True)
    return e[c != 2]


def _connect(P, n_surf, inside, h):
    """Delaunay, keep the inside, take off the flat tetrahedra of the skin."""
    from scipy.spatial import Delaunay
    T = Delaunay(P).simplices.astype(np.int64)
    vol = _tet_volumes(P, T)
    T[vol < 0] = T[vol < 0][:, [0, 2, 1, 3]]
    T = _agree(T, np.abs(vol))
    allsurf = (T < n_surf).all(axis=1)
    k = ~(allsurf & (np.abs(vol) < 1e-7 * h ** 3))
    T, allsurf = T[k], allsurf[k]
    keep = np.ones(len(T), bool)                     # a tetrahedron with an interior corner of the lattice is inside
    if allsurf.any():
        A = T[allsurf]
        ok = inside(P, A)
        smooth = (A >= inside.n_fixed).all(axis=1)    # away from sharp lines: the circumcentre decides (restricted Delaunay, one skin)
        flat = np.flatnonzero(ok & (smooth | (_tet_dihedrals_deg(P, A).min(axis=1) < 10.0)))
        if len(flat):
            c = _circumcentres(P, A[flat])
            size = np.abs(P).max() * 10 + h
            near = np.abs(c).max(axis=1) < size
            isin = np.zeros(len(flat), bool)
            isin[near] = _winding_number(c[near], inside.V, inside.F) > 0.5
            ok[flat[~isin]] = False
        keep[allsurf] = ok
    return _peel(P, T[keep], n_surf)


def _circumcentres(P, T):
    A = P[T]
    a = A[:, 1:] - A[:, :1]
    b = 0.5 * (a ** 2).sum(axis=2)
    det = np.linalg.det(a)
    safe = np.where(np.abs(det) > 1e-300, det, 1e-300)
    num = (b[:, :1] * np.cross(a[:, 1], a[:, 2]) + b[:, 1:2] * np.cross(a[:, 2], a[:, 0]) + b[:, 2:] * np.cross(a[:, 0], a[:, 1]))
    return A[:, 0] + num / safe[:, None]


def _polish(P, T, n_fixed, n_surf, N, dense, h, target, rng, rounds=8):
    """Move single corners of flat tetrahedra (connections kept) to where the worst angle around them is larger."""
    P = P.copy()
    q = _worst(P, T)
    order = np.argsort(T.ravel(), kind="stable")
    start = np.searchsorted(T.ravel()[order], np.arange(len(P) + 1))
    for r in range(rounds):
        bad = np.flatnonzero(q < target)
        if not len(bad):
            break
        for v in np.unique(T[bad]):
            if v < n_fixed:
                continue
            star = order[start[v]:start[v + 1]] // 4
            now = q[star].min()
            if now >= target:
                continue
            amp = h[v] * 0.3 * 0.75 ** r
            C = P[v] + amp * rng.normal(size=(24, 3)) / np.sqrt(3)
            if v < n_surf:
                C, _, same = dense.onto(C, N[v])
                C = C[same]
            else:
                C = C[dense.deep(C)]
            if not len(C):
                continue
            st = T[star]
            X = np.repeat(P[st][None], len(C), axis=0)
            X[:, st == v] = C[:, None]
            flat = X.reshape(-1, 3)
            idx = np.arange(len(flat)).reshape(-1, 4)
            a = _worst(flat, idx).reshape(len(C), -1)
            k = a.min(axis=1).argmax()
            if a[k].min() > now:
                P[v] = C[k]
                q[star] = a[k]
    return P


def _mesh_quality(nodes, tets) -> dict:
    """Quality of a tetrahedral mesh in numbers.

    Args:
        nodes: ``(N, 3)`` positions, mm.
        tets: ``(M, 4)`` node numbers.

    Returns:
        A table: ``n_nodes``, ``n_tets``, ``volume_mm3``, ``min_dihedral_deg``, ``max_dihedral_deg``, ``p01_min_dihedral_deg`` (1 % of the
        tetrahedra have a smaller smallest angle), ``min_quality`` / ``mean_quality`` (``12 (3 V)^(2/3) / sum of squared edges``: 1 for a regular
        tetrahedron, 0 for a flat one), ``edge_mm`` (mean, min, max), ``n_inverted`` (volume not above 0), ``surface_closed``.

    Raises:
        ValueError: wrong shapes, numbers out of range, NaN.
    """
    X = np.asarray(nodes, float)
    T = np.asarray(tets)
    if X.ndim != 2 or X.shape[1] != 3 or not np.all(np.isfinite(X)):
        raise ValueError("nodes must be finite positions (N, 3)")
    if T.ndim != 2 or T.shape[1] != 4 or len(T) == 0 or not np.issubdtype(T.dtype, np.integer) or T.min() < 0 or T.max() >= len(X):
        raise ValueError("tets must be whole numbers (M, 4) of existing nodes")
    vol = _tet_volumes(X, T)
    ed = np.stack([np.linalg.norm(X[T[:, i]] - X[T[:, j]], axis=1) for i, j in ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))], axis=1)
    dih = _tet_dihedrals_deg(X, T)
    q = np.sign(vol) * 12.0 * (3.0 * np.abs(vol)) ** (2 / 3) / np.maximum((ed ** 2).sum(axis=1), 1e-300)
    S = _outside_faces(T)
    e = np.sort(S[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    cnt = np.unique(e, axis=0, return_counts=True)[1]
    return {"n_nodes": int(len(X)), "n_tets": int(len(T)), "volume_mm3": float(vol.sum()),
            "min_dihedral_deg": float(dih.min()), "max_dihedral_deg": float(dih.max()),
            "p01_min_dihedral_deg": float(np.percentile(dih.min(axis=1), 1)),
            "min_quality": float(q.min()), "mean_quality": float(q.mean()),
            "edge_mm": (float(ed.mean()), float(ed.min()), float(ed.max())),
            "n_inverted": int((vol <= 0).sum()), "surface_closed": bool(np.all(cnt == 2))}


def soft_box_mesh(size_mm, divisions) -> dict:
    """直方体の四面体の網を規則正しく作る(柔らかい物の計算の網)。

    A box from the origin to ``size_mm`` as a regular tetrahedral mesh (6 per brick, all diagonals the same way).

    Args:
        size_mm: ``(x, y, z)`` lengths.
        divisions: ``(nx, ny, nz)`` bricks.

    Returns:
        ``{"nodes", "tets", "surface", "quality"}`` as :func:`soft_solid_mesh`.

    Raises:
        ValueError: a length not above 0, a division below 1.

    呼び出し例 / call example::

        import softmesh
        m = softmesh.soft_box_mesh((20, 10, 10), (4, 2, 2))
        assert len(m["tets"]) == 6 * 4 * 2 * 2 and abs(m["quality"]["volume_mm3"] - 2000) < 1e-9
    """
    if len(size_mm) != 3 or len(divisions) != 3:
        raise ValueError("size_mm and divisions need 3 numbers each")
    L = [_positive(s, "size_mm") for s in size_mm]
    n = [int(d) for d in divisions]
    if min(n) < 1 or any(int(d) != d for d in divisions):
        raise ValueError("divisions must be whole numbers of at least 1")
    X = np.stack(np.meshgrid(*[np.linspace(0, l, k + 1) for l, k in zip(L, n)], indexing="ij"), axis=-1).reshape(-1, 3)
    i, j, k = (a.ravel() for a in np.meshgrid(*[np.arange(m) for m in n], indexing="ij"))
    sx, sy = (n[1] + 1) * (n[2] + 1), n[2] + 1
    base = i * sx + j * sy + k
    step = {0: sx, 1: sy, 2: 1}
    T = []
    for p in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
        a = base + step[p[0]]
        b = a + step[p[1]]
        T.append(np.stack([base, a, b, b + step[p[2]]], axis=1))
    T = np.concatenate(T)
    bad = _tet_volumes(X, T) < 0
    T[bad] = T[bad][:, [0, 2, 1, 3]]
    return {"nodes": X, "tets": T, "surface": (X, _outside_faces(T)), "quality": _mesh_quality(X, T)}


def soft_solid_mesh(mesh, edge_mm, *, feature_angle_deg=30.0, min_dihedral_deg=5.0, max_volume_error=0.03, curved=True, refine=(), max_repair_s=10.0,
                    seed=0) -> dict:
    """閉じた三角形の面の中を四面体で埋め、質の数字と一緒に返す(柔らかい物の計算の網)。

    Fill a closed triangle surface with tetrahedra.

    Args:
        mesh: ``(vertices (N,3), faces (M,3))``, mm, closed.
        edge_mm: wanted edge length of the tetrahedra, mm.  Half of it gives about 8 times the tetrahedra.
        feature_angle_deg: surface edges that bend by more than this are kept as sharp lines.
        min_dihedral_deg: the mesh is refused when an angle between two faces of a tetrahedron stays below this.
        max_volume_error: the mesh is refused when its volume differs by more than this fraction from the surface's volume.
        refine: places with shorter edges, ``[{"center_mm": (x, y, z), "radius_mm": r, "edge_mm": e}]``, for example where a contact is expected;
            the edges grow back to ``edge_mm`` outside the radius.
        curved: also return the middles of the outside edges on the true surface; :mod:`softbody` then uses curved elements.
        seed: the points are spread at random; the same seed gives the same mesh.  Up to five spreads are tried; where the solid leaves the surface
            by more than a tenth of the edge length it is made again with shorter edges there.
        max_repair_s: about how long that repair may take.  It is counted in work, not by the clock, so on one computer the same call
            gives the same mesh; on another computer rounding can lead to another mesh.  0 = no
            repair.  Sharp edges of holes are not forced into the mesh, so the repair does not always succeed (12 mm box with a 5 mm void:
            9.39 mm3 in the void become 0.83 at 2.1 mm edges and 2.75 become 1.26 at 1.6 mm; with 17 instead of 10, 0.12 and 0.17.  At 1.1 mm the
            1.69 mm3 stay even with 60: none of 18 further tries closes the skin better).  A body that follows its surface costs no repair.  What is still wrong at the end is in ``quality`` and in a warning.

    Returns:
        ``nodes (N,3)``, ``tets (M,4)`` (positive volume), ``surface`` = ``(nodes, triangles)`` outward, and ``quality``: a table with
        ``min_dihedral_deg`` (smallest angle between two faces), ``n_inverted``, ``surface_closed``, ``outside_mm3`` / ``outside_depth_mm`` (material outside the surface, in a hole or a
        groove, and how deep), ``missing_mm3`` (room inside the surface that is not filled), ``follows_surface`` (False comes with a warning), ``volume_mm3``, ``edge_mm``, ``volume_error`` (fraction, signed; of the curved elements with ``curved``), ``surface_volume_mm3``, ``surface_distance_mm`` (largest distance of a
        vertex of the input from the nearest outside node: a coarse mesh leaves out details of that size).

    With ``curved``: ``curved_edges (K,2)`` and ``curved_points (K,3)``.

    Raises:
        ValueError: the surface is open, turned inconsistently or without volume; ``edge_mm`` is too coarse or too fine for it; the
        quality or the volume misses the limits.  The message says which.

    呼び出し例 / call example::

        import numpy as np
        import softmesh
        V = np.array([[x, y, z] for x in (0, 10) for y in (0, 10) for z in (0, 10)], float)
        F = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
        m = softmesh.soft_solid_mesh((V, np.array(F)), 4.0)          # a 10 mm cube
        assert abs(m["quality"]["volume_mm3"] - 1000) < 1e-6 and m["quality"]["min_dihedral_deg"] > 5
    """
    V, F, vol0 = _closed_surface(mesh)
    h = _positive(edge_mm, "edge_mm")
    guess = vol0 / (0.7 * h ** 3)
    if guess > _MAX_POINTS:
        raise ValueError(f"edge_mm={h:g} needs about {guess:.0f} nodes, more than the limit of {_MAX_POINTS}; "
                         f"use at least {(vol0 / (0.7 * _MAX_POINTS)) ** (1 / 3):.3g} mm")
    why, best, spots, tries, stuck = None, None, list(refine), 0, 0
    work = _Work(_seconds(max_repair_s))
    for k in range(60):                               # another spread of the points when the first one does not work out
        if k >= 5 and best is None:
            break
        tries += 1
        try:
            out = _fill(V, F, vol0, h, float(feature_angle_deg), float(min_dihedral_deg), max_volume_error, curved, spots, [int(seed), k],
                        None if best is None else work)
        except _Unlucky as e:
            why = why or e
            if best is None:
                continue
            out = None
        except ValueError:
            if best is None:
                raise
            break                                     # the finer places ask for too many points: keep what there is
        better = False
        if out is not None:
            Q, places = out["quality"], out.pop("_places")
            off = Q["outside_mm3"] + Q["missing_mm3"]
            better = best is None or off < best["quality"]["outside_mm3"] + best["quality"]["missing_mm3"]
        if better:
            best, stuck, start = out, 0, _finer(spots, places, h)
            if not len(places):
                break
        else:
            stuck += 1
        if work.left <= 0:
            break
        # from the best mesh on with shorter edges where it is wrong; now and then only another spread of the points
        spots = list(refine) if stuck % 3 == 2 else start
    if best is None:
        raise ValueError(str(why))
    Q = best["quality"]
    Q["spreads_tried"] = tries
    if max(Q["outside_mm3"], Q["missing_mm3"]) > max_volume_error * vol0:
        raise ValueError(f"edge_mm={h:g}: {Q['outside_mm3']:.3g} mm3 of the solid lie outside the surface and {Q['missing_mm3']:.3g} mm3 inside it "
                         f"are not filled (limit {100 * max_volume_error:g} % of {vol0:.4g} mm3 each); use a smaller edge_mm")
    if not Q["follows_surface"]:
        warnings.warn(f"the solid leaves the surface by more than {100 * _OFF:g} % of the edge length: {Q['outside_mm3']:.3g} mm3 of it lie outside, up to {Q['outside_depth_mm']:.3g} mm "
                      f"deep, and {Q['missing_mm3']:.3g} mm3 are not filled (a hole, a groove or a thin wall near the edge length?); "
                      "use a smaller edge_mm there or a larger max_repair_s", UserWarning, stacklevel=2)
    return best


def _seconds(v) -> float:
    v = float(v)
    if not v >= 0:
        raise ValueError("max_repair_s must be 0 (no repair) or more")
    return v


_OFF = 0.1                                            # a solid may lie this share of the edge length outside its surface


def _finer(spots, places, h):
    """Shorter edges around the places where the solid left the surface."""
    out = list(spots)
    for c, e in places:
        near = [s for s in out if np.linalg.norm(np.asarray(s["center_mm"], float) - c) < 0.5 * s["radius_mm"]]
        now = min([e] + [float(s["edge_mm"]) for s in near])
        out.append({"center_mm": tuple(float(v) for v in c), "radius_mm": 1.2 * e, "edge_mm": max(0.65 * now, 0.2 * h)})
    return out


def _astray(X, T, extra, V, F, size, dense):
    """Volume of the solid outside the input surface (mm3), how deep it lies there, and the places: counted at 56 places per tetrahedron.

    Independent of how the tetrahedra were chosen (that asks for their centres only)."""
    m2 = _p2_mesh({"nodes": X, "tets": T, **extra})
    k = 6                                             # centres of the cells of a regular division, all inside the tetrahedron
    G = np.array([(a, b, c, k - 1 - a - b - c) for a in range(k) for b in range(k - a) for c in range(k - a - b)], float)
    G = (G + 0.25) / k
    W, dW = _p2_shape(G)
    skin = np.zeros(len(X), bool)
    skin[np.unique(_outside_faces(T))] = True
    near = np.flatnonzero(skin[T].sum(axis=1) >= 2)   # an inner corner on every edge: it stays away from the surface
    A = m2["X"][m2["T10"][near]]
    P = np.einsum("qa,mai->mqi", W, A)
    vol = np.abs(np.linalg.det(np.einsum("mai,qaj->mqij", A, dW))) / 6 / len(G)
    out = np.zeros(P.shape[0] * P.shape[1], bool)
    ask = np.flatnonzero(~dense.surely_inside(P.reshape(-1, 3)))
    out[ask] = _winding_number(P.reshape(-1, 3)[ask], V, F) < 0.5
    out = out.reshape(P.shape[:2])
    m, q = np.nonzero(out)
    B = P[m, q]                                       # and the places on the skin itself, which show dents too
    tri, x2, ed, n = _outside_faces(T), m2["X"], m2["edges"], len(X)
    f6 = np.column_stack([tri] + [n + np.searchsorted(ed[:, 0] * n + ed[:, 1], np.minimum(tri[:, i], tri[:, j]) * n + np.maximum(tri[:, i], tri[:, j]))
                                  for i, j in ((0, 1), (1, 2), (2, 0))])
    L = np.array([(1, 1, 1), (4, 1, 1), (1, 4, 1), (1, 1, 4), (3, 3, 0), (0, 3, 3), (3, 0, 3)], float)
    L /= L.sum(axis=1, keepdims=True)
    a, b, c = L.T
    N6 = np.stack([a * (2 * a - 1), b * (2 * b - 1), c * (2 * c - 1), 4 * a * b, 4 * b * c, 4 * c * a], axis=1)
    K = np.einsum("qa,fai->fqi", N6, x2[f6]).reshape(-1, 3)
    B = np.concatenate([B, K[dense.tree.query(K)[0] > _OFF * size(K)]])      # a sample is never nearer than the surface itself
    if not len(B):
        return 0.0, 0.0, []
    deep = np.linalg.norm(B - _nearest_on_surface(B, V, F), axis=1)
    places = []
    for i in np.argsort(-deep):
        e = float(size(B[i][None])[0])
        if deep[i] <= _OFF * e or len(places) >= 40:
            break
        if all(np.linalg.norm(B[i] - c) > 0.7 * e for c, _ in places):
            places.append((B[i], e))
    return float((vol * out).sum()), float(deep[:len(m)].max()) if len(m) else 0.0, places


class _Unlucky(ValueError):
    """A failure that another random spread of the points may avoid."""


class _Work:
    """What the repair of a mesh may cost, in points connected and not in seconds: on one computer the same seed gives the same mesh.
    Rounding differs between computers, so another one can come to another mesh."""

    def __init__(self, seconds):
        self.left = seconds * 6_000                   # points connected in a second on one core, with everything around it

    def spend(self, n):
        if self.left <= 0:
            raise _Unlucky("the repair reached its limit")
        self.left -= n


def _fill(V, F, vol0, h, feature_angle_deg, min_dihedral_deg, max_volume_error, curved, refine, seed, work=None):
    from scipy.spatial import cKDTree
    size, hmin, spots = _size(h, refine)
    rng = np.random.default_rng(seed)
    fe, corners = _sharp(V, F, float(feature_angle_deg))
    fixed = _feature_points(V, fe, corners, size)
    free, nfree, dense = _surface_points(V, F, size, fixed, rng)
    S = np.concatenate([fixed, free])
    if len(S) < 12:
        raise ValueError(f"edge_mm={h:g} is too coarse: only {len(S)} points fit on the surface")
    ns, nf = len(S), len(fixed)
    N = np.concatenate([np.zeros((nf, 3)), nfree])     # direction of the surface at the surface points
    B = _lattice(V.min(axis=0), V.max(axis=0), h, hmin, size, spots)
    B = B[cKDTree(S).query(B)[0] > 0.66 * size(B)]
    B = B[_winding_number(B, V, F) > 0.5] if len(B) else B
    P = np.concatenate([S, B])
    if len(P) > 65_000:
        raise ValueError(f"edge_mm={h:g} gives {len(P)} nodes, more than this function handles; use a larger edge_mm")
    inside = _Inside(V, F, len(P), nf)
    target = max(float(min_dihedral_deg) + 3.0, 10.0)

    def bare(T):                                      # inner points that lie on the outside: a dent as deep as their distance
        o = np.unique(_outside_faces(T))
        return o[o >= ns]

    def rate(P, T):
        q = _worst(P, T)
        return len(_bad_edges(T)) + len(bare(T)), int((q < target).sum()), -float(q.min())

    if work is not None:
        work.spend(2 * len(P))
    T = _connect(P, ns, inside, hmin)
    best = rate(P, T)
    for it in range(24 if work is None else 4):                              # move the corners of bad tetrahedra, connect again, keep what helps
        if best[0] == 0 and (best[1] == 0 or (it >= 6 and -best[2] >= min_dihedral_deg)):
            break
        if work is not None:
            work.spend(2 * len(P))
        P1 = _polish(P, T, nf, ns, N, dense, size(P), target, rng)
        for cand in ((P1, T), (P1, None)):
            T1 = _connect(cand[0], ns, inside, hmin) if cand[1] is None else cand[1]
            r1 = rate(cand[0], T1)
            if r1 < best:
                P, T, best = cand[0], T1, r1
        if best[0] == 0 and best[1] == 0:
            break
        bad = np.flatnonzero(_worst(P, T) < target)
        mv = np.unique(np.r_[T[bad].ravel(), _bad_edges(T).ravel(), bare(T)])
        mv = mv[mv >= nf]
        trial = P.copy()
        trial[mv] += (0.05 + 0.2 * rng.random()) * size(P[mv])[:, None] * rng.normal(size=(len(mv), 3)) / np.sqrt(3)
        dent = bare(T)
        if len(dent):                                 # push them in, so that the skin closes above them
            trial[dent] -= 0.3 * size(P[dent])[:, None] * dense.N[dense.tree.query(P[dent])[1]]
        low = mv[mv >= ns]
        if len(low):
            trial[low] = np.where(dense.deep(trial[low])[:, None], trial[low], P[low])
        on = mv[mv < ns]
        if len(on):
            c, _, same = dense.onto(trial[on], N[on])
            trial[on] = np.where(same[:, None], c, P[on])
        T2 = _connect(trial, ns, inside, hmin)
        r2 = rate(trial, T2)
        if r2[0] <= best[0] and r2[1] <= best[1] + 2:
            P, T, best = trial, T2, r2
    if len(bare(T)):
        raise _Unlucky(f"edge_mm={h:g}: {len(bare(T))} inner points stay on the outside (dents in the surface); use another seed or edge_mm")
    used = np.unique(T)
    lut = np.full(len(P), -1)
    lut[used] = np.arange(len(used))
    X, T = P[used], lut[T]
    Q = _mesh_quality(X, T)
    Q["surface_volume_mm3"] = vol0
    Q["volume_error"] = Q["volume_mm3"] / vol0 - 1.0
    extra = {}
    if curved and Q["surface_closed"]:
        extra = _curved_edges(X, T, _outside_faces(T), V, F, fe)
        m2 = _p2_mesh({"nodes": X, "tets": T, **extra})
        L, w = _quadrature14()
        J = np.linalg.det(np.einsum("mai,qaj->mqij", m2["X"][m2["T10"]], _p2_shape(L)[1]))
        Q["n_curved_edges"], Q["n_straightened"] = len(extra["curved_edges"]), m2["n_straightened"]
        Q["volume_error_straight"] = Q["volume_error"]
        Q["volume_mm3"] = float((J @ w).sum() / 6)
        Q["volume_error"] = Q["volume_mm3"] / vol0 - 1.0
    tri = _outside_faces(T)
    Q["surface_distance_mm"] = float(cKDTree(X[np.unique(tri)]).query(V)[0].max())
    if not Q["surface_closed"] or Q["n_inverted"]:
        raise _Unlucky(f"edge_mm={h:g} did not give a closed solid (a wall or a gap thinner than the edge length?); use a smaller edge_mm")
    n_fold = _folded(X, tri, dense)
    if n_fold:
        raise _Unlucky(f"edge_mm={h:g}: {n_fold} outside triangles are turned against the surface; use a smaller edge_mm")
    if abs(Q["volume_error"]) > max_volume_error:
        raise _Unlucky(f"the solid has {100 * Q['volume_error']:+.1f} % of volume against the surface (limit {100 * max_volume_error:g} %); "
                         "use a smaller edge_mm")
    if Q["min_dihedral_deg"] < min_dihedral_deg:
        raise _Unlucky(f"the flattest tetrahedron has an angle of {Q['min_dihedral_deg']:.2f} degrees (limit {min_dihedral_deg:g}); "
                         "try another seed or edge_mm")
    Q["outside_mm3"], Q["outside_depth_mm"], places = _astray(X, T, extra, V, F, size, dense)
    Q["missing_mm3"] = max(vol0 - Q["volume_mm3"] + Q["outside_mm3"], 0.0)
    Q["follows_surface"] = not places
    return {"nodes": X, "tets": T, "surface": (X, tri), "quality": Q, "_places": places, **extra}


def _folded(X, tri, dense):
    P = X[tri]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    j = dense.tree.query(P.mean(axis=1), k=8)[1]
    return int((np.einsum("ikj,ij->ik", dense.N[j], n) <= 0).all(axis=1).sum())


def _curved_edges(X, T, tri, V, F, fe):
    """Middles of the outside edges moved onto the surface (onto the sharp line for edges that run along one)."""
    e = np.unique(np.sort(tri[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0)
    mid = 0.5 * (X[e[:, 0]] + X[e[:, 1]])
    h = np.linalg.norm(X[e[:, 0]] - X[e[:, 1]], axis=1)
    new = _nearest_on_surface(mid, V, F)
    if len(fe):
        tol = 1e-6 * h.min()
        on = np.linalg.norm(_nearest_on_segments(X, V, fe) - X, axis=1) < tol
        both = on[e].all(axis=1)
        cand = _nearest_on_segments(mid[both], V, fe) if both.any() else mid[:0]
        ok = np.linalg.norm(cand - mid[both], axis=1) < 0.2 * h[both]
        k = np.flatnonzero(both)[ok]
        new[k] = cand[ok]
    far = np.linalg.norm(new - mid, axis=1) > 0.2 * h
    new[far] = mid[far]
    keep = np.linalg.norm(new - mid, axis=1) > 1e-9 * h
    return {"curved_edges": e[keep], "curved_points": new[keep]}


def _nearest_on_segments(P, V, E):
    A, D = V[E[:, 0]], V[E[:, 1]] - V[E[:, 0]]
    r = P[:, None] - A[None]
    t = np.clip(np.einsum("ijk,jk->ij", r, D) / np.einsum("ij,ij->i", D, D), 0, 1)
    w = A[None] + t[..., None] * D[None]
    j = np.linalg.norm(P[:, None] - w, axis=2).argmin(axis=1)
    return w[np.arange(len(P)), j]


def _nearest_on_surface(P, V, F):
    """Closest point of the triangles for every point (exact; Ericson, Real-Time Collision Detection, 5.1.5, vectorized)."""
    out = np.empty_like(P)
    A, AB, AC = V[F[:, 0]], V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]
    d00, d01, d11 = (np.einsum("ij,ij->i", x, y) for x, y in ((AB, AB), (AB, AC), (AC, AC)))
    det = np.maximum(d00 * d11 - d01 * d01, 1e-300)
    step = max(1, 2_000_000 // len(F))
    for s in range(0, len(P), step):
        r = P[s:s + step, None] - A[None]
        e, f = np.einsum("ijk,jk->ij", r, AB), np.einsum("ijk,jk->ij", r, AC)
        u, v = (d11 * e - d01 * f) / det, (d00 * f - d01 * e) / det
        ok = (u >= 0) & (v >= 0) & (u + v <= 1)
        t1 = np.clip(e / d00, 0, 1)
        t2 = np.clip(f / d11, 0, 1)
        dbc = d00 - 2 * d01 + d11
        t3 = np.clip((f - e - d01 + d00) / dbc, 0, 1)
        cand = [(np.where(ok, u, 0), np.where(ok, v, 0), ok), (t1, 0 * t1, None), (0 * t2, t2, None), (1 - t3, t3, None)]
        best, bu, bv = None, None, None
        for cu, cv, mask in cand:
            w = r - cu[..., None] * AB - cv[..., None] * AC
            dd = np.einsum("ijk,ijk->ij", w, w)
            if mask is not None:
                dd = np.where(mask, dd, np.inf)
            if best is None:
                best, bu, bv = dd, cu, cv
            else:
                b = dd < best
                best, bu, bv = np.where(b, dd, best), np.where(b, cu, bu), np.where(b, cv, bv)
        j = best.argmin(axis=1)
        i = np.arange(len(j))
        out[s:s + step] = A[j] + bu[i, j][:, None] * AB[j] + bv[i, j][:, None] * AC[j]
    return out
