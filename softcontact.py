"""softcontact.py -- contact of a soft body with rigid shapes, with Coulomb friction; used by :mod:`softbody`.

The contact pressure and the friction traction live at the corner nodes of the outside triangles.  A node's gap is the mean gap around it
(weighted by its share of the area), so the body and the shape touch without overlap in that mean; the overlap that is left between the nodes
is measured and returned.  Augmented Lagrangian method (Simo and Laursen, "An augmented Lagrangian treatment of contact problems involving
friction", Computers & Structures 42 (1992) 97-116).  In every pass the largest friction is taken from the pressure of the pass before, which
keeps the matrix symmetric; the passes are repeated until both agree, and what is left over is returned as ``cone_excess``.

A mean gap does not see a contact that is smaller than the triangles, nor one on an edge or a corner.  So after every load step the deepest
point of every outside triangle is looked for, and where the mean gaps left an overlap, a *point contact* holds that point.  Its force depends
on the size of the triangles; it is returned as ``point_n`` and the contact is marked ``resolved = False``.
"""
from __future__ import annotations

import numpy as np

_LEFT = 3e-3                                                       # overlap that a point contact may leave, in lengths of a triangle's side
_BESIDE = 0.2                                                      # the same next to a patch of nodes: more than this, and points help the patch
_SHAPES = ("plane", "sphere", "cylinder")


def _vector(v, name):
    a = np.asarray(v, float)
    if a.shape != (3,) or not np.all(np.isfinite(a)):
        raise ValueError(f"{name} must be 3 finite numbers")
    return a


def _ramp_of(item, what) -> tuple:
    r = item.get("ramp", (0.0, 1.0))
    a, b = float(r[0]), float(r[1])
    if not 0.0 <= a < b <= 1.0:
        raise ValueError(f"{what}: ramp must be (start, end) with 0 <= start < end <= 1")
    return a, b


def _amount(ramp, t):
    """Share of a load or a movement that is applied at the time ``t`` (0 to 1)."""
    a, b = ramp
    return min(max((t - a) / (b - a), 0.0), 1.0)


class _RigidShape:
    """A plane, sphere or cylinder that the body cannot enter, with its movement."""

    def __init__(self, spec, k):
        w = f"contacts[{k}]"
        self.kind = spec.get("shape")
        if self.kind not in _SHAPES:
            raise ValueError(f"{w}: shape must be one of {_SHAPES}")
        known = {"shape", "point_mm", "normal", "axis", "radius_mm", "friction", "move"}
        if set(spec) - known:
            raise ValueError(f"{w}: unknown entries {sorted(set(spec) - known)}")
        self.point = _vector(spec["point_mm"], f"{w} point_mm")
        if "friction" not in spec:
            raise ValueError(f"{w}: friction is required (0 for a smooth surface)")
        self.mu = float(spec["friction"])
        if not 0 <= self.mu <= 10:
            raise ValueError(f"{w}: friction must be 0 to 10 (got {self.mu:g})")
        if self.kind == "plane":
            n = _vector(spec["normal"], f"{w} normal")
        elif self.kind == "cylinder":
            n = _vector(spec["axis"], f"{w} axis")
        else:
            n = np.array([0, 0, 1.0])
        if np.linalg.norm(n) == 0:
            raise ValueError(f"{w}: the direction has no length")
        self.n = n / np.linalg.norm(n)
        self.r = 0.0
        if self.kind != "plane":
            self.r = float(spec["radius_mm"])
            if not self.r > 0:
                raise ValueError(f"{w}: radius_mm must be above 0")
        self.moves = [(_vector(m["by_mm"], f"{w} by_mm"), _ramp_of(m, w)) for m in spec.get("move", ())]

    def offset(self, t):
        return sum((_amount(r, t) * by for by, r in self.moves), np.zeros(3))

    def distance(self, x, t, second=False):
        """Signed distance (positive outside), outward direction and, on request, the second derivative."""
        y = x - self.point - self.offset(t)
        if self.kind == "plane":
            d = y @ self.n
            return d, np.broadcast_to(self.n, x.shape), (np.zeros(x.shape + (3,)) if second else None)
        P = np.eye(3) - (np.outer(self.n, self.n) if self.kind == "cylinder" else 0.0)
        y = y @ P
        ln = np.maximum(np.linalg.norm(y, axis=-1), 1e-12)
        n = y / ln[..., None]
        H = (P - n[..., :, None] * n[..., None, :]) / ln[..., None, None] if second else None
        return ln - self.r, n, H


def _shape6(L):
    """Shape functions of a 6-node triangle at the places ``L`` (.., 3)."""
    a, b, c = L[..., 0], L[..., 1], L[..., 2]
    return np.stack([a * (2 * a - 1), b * (2 * b - 1), c * (2 * c - 1), 4 * a * b, 4 * b * c, 4 * c * a], axis=-1)


class _Contact:
    """One rigid shape against the whole outside of the body: forces, matrix, multipliers."""

    def __init__(self, body, spec, k):
        self.b, self.shape = body, _RigidShape(spec, k)
        P, A = body.face_geometry(body.X)
        self.w = np.linalg.norm(A, axis=2)                          # reference area of the points
        self.A = np.zeros(body.nc)
        self.fL = body.fL
        np.add.at(self.A, body.F, np.einsum("fq,qi->fi", self.w, self.fL))
        ed = np.sqrt(2.3 * self.w.sum(axis=1))                      # edge length of every outside triangle
        cnt = np.maximum(np.bincount(body.F.ravel(), minlength=body.nc), 1)
        self.h = np.maximum(np.bincount(body.F.ravel(), np.repeat(ed, 3), body.nc) / cnt, 1e-300)
        self.eps = 30.0 * body.mat["shear_mpa"] / self.h            # MPa per mm of mean gap
        self.p = np.zeros(body.nc)
        self.tau = np.zeros((body.nc, 3))
        self.on = np.flatnonzero(self.A > 0)
        self.hf = self.h[body.F].max(axis=1)
        self._no_points()

    def _no_points(self):
        self.Pf, self.PL = np.zeros(0, int), np.zeros((0, 3))       # triangle and place in it
        self.Pp, self.Pt = np.zeros(0), np.zeros((0, 3))            # normal and friction force (N), the multipliers
        self.Ppn, self.Ptn = self.Pp, self.Pt

    def deepest(self, u, t, faces=None):
        """Smallest signed distance on each outside triangle (curved ones too) and where it is: samples, then finer ones around the best."""
        b = self.b
        faces = np.arange(len(b.F)) if faces is None else faces
        X = (b.X + u)[b.F6[faces]]
        k = 8
        G = np.array([(i, j, k - i - j) for i in range(k + 1) for j in range(k + 1 - i)], float) / k
        d = self.shape.distance(np.einsum("qa,fai->fqi", _shape6(G), X), t)[0]
        q = d.argmin(axis=1)
        best, L = d[np.arange(len(d)), q], G[q]
        near = np.flatnonzero(best < 0.5 * self.hf[faces])          # samples are at most about h / 8 apart
        size = 0.25
        for _ in range(7):
            if not len(near):
                break
            c = np.clip(L[near], 0.0, None)
            low = np.clip(c - size / 3, 0.0, None)                  # a smaller triangle around the best place, inside the whole one
            low = low * np.minimum(1.0, (1 - size) / np.maximum(low.sum(axis=1), 1e-300))[:, None]
            Q = low[:, None] + (1 - low.sum(axis=1))[:, None, None] * G
            d = self.shape.distance(np.einsum("fqa,fai->fqi", _shape6(Q), X[near]), t)[0]
            q = d.argmin(axis=1)
            r = np.arange(len(near))
            better = d[r, q] < best[near]
            best[near] = np.where(better, d[r, q], best[near])
            L[near] = np.where(better[:, None], Q[r, q], L[near])
            size *= 0.35
        return best, L

    def swallowed(self, u, t) -> bool:
        """A sphere that lies wholly inside the body touches no triangle; the solid angle of the outside tells."""
        if self.shape.kind != "sphere":
            return False
        v = (self.b.X + u)[self.b.F] - self.shape.point - self.shape.offset(t)
        ln = np.linalg.norm(v, axis=2)
        num = np.einsum("fi,fi->f", v[:, 0], np.cross(v[:, 1], v[:, 2]))
        den = ln.prod(axis=1) + sum(np.einsum("fi,fi->f", v[:, i], v[:, j]) * ln[:, k] for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)))
        return abs(np.arctan2(num, den).sum()) > np.pi              # 2 pi inside, 0 outside

    def missed(self, u, t, tries=0) -> str:
        """Look for overlap that the mean gaps do not see and hold it with points: "" when there is none, else "more" or "inside"."""
        b = self.b
        d, L = self.deepest(u, t)
        if d.min() > 0:
            return "inside" if self.swallowed(u, t) else ""
        on = self.active[b.F].any(axis=1)
        ring = np.zeros(b.nc, bool)
        ring[b.F[on]] = True
        ring = ring[b.F].any(axis=1)
        left = min(_LEFT * 1.5 ** max(tries - 3, 0), 0.03)          # a flat spot on a round body never settles on single points: ask for less
        limit = np.where(ring, _BESIDE, left) * self.hf                # next to a patch, a little overlap between the nodes is the method's own
        limit[self.Pf[self.Ppn > 0]] = left * self.hf[self.Pf[self.Ppn > 0]]
        bad = np.flatnonzero(d < -limit)
        bad = bad[np.argsort(d[bad])]
        if not len(bad):
            return ""
        x = np.einsum("fa,fai->fi", _shape6(L[bad]), (b.X + u)[b.F6[bad]])
        have = np.einsum("fa,fai->fi", _shape6(self.PL), (b.X + u)[b.F6[self.Pf]])
        new, moved = [], False
        for i, f in enumerate(bad):
            old = np.flatnonzero(self.Pf == f)
            old = old[np.linalg.norm(have[old] - x[i], axis=1) < 0.15 * self.hf[f]]
            if len(old):                                            # the deepest place moved within the triangle
                self.PL[old[0]], moved = L[f], True
                continue
            if len(have) and np.linalg.norm(have - x[i], axis=1).min() < (0.02 if d[f] < -0.02 * self.hf[f] else 0.3) * self.hf[f]:
                continue                                            # the same corner or edge from the next triangle, or a small rest beside
            new.append(f)
            have = np.vstack([have, x[i]])
        if not len(new) and not moved:
            return ""
        self.Pf = np.concatenate([self.Pf, np.array(new, int)])
        self.PL = np.vstack([self.PL, L[new].reshape(-1, 3)])
        self.Pp = np.concatenate([self.Pp, np.zeros(len(new))])
        self.Pt = np.vstack([self.Pt, np.zeros((len(new), 3))])
        self.Ppn, self.Ptn = self.Pp.copy(), self.Pt.copy()
        return "more"

    def _points(self, u, t, want_matrix):
        """Force and matrix of the point contacts, by the same rules as at the nodes."""
        import scipy.sparse as sp
        b, sh, nd = self.b, self.shape, 3 * self.b.n
        N, F6 = _shape6(self.PL), b.F6[self.Pf]
        x = np.einsum("pa,pai->pi", N, (b.X + u)[F6])
        d, n, H = sh.distance(x, t, second=True)
        k = 10.0 * b.mat["shear_mpa"] * self.hf[self.Pf]             # N per mm
        self.Ppn = np.maximum(self.Pp - k * d, 0.0)
        act = self.Ppn > 0
        T = self.Ppn[:, None] * n
        M = np.where(act, k, 0.0)[:, None, None] * n[:, :, None] * n[:, None, :] - self.Ppn[:, None, None] * H
        self.Ptn = np.zeros_like(T)
        if sh.mu > 0:
            n0 = sh.distance(np.einsum("pa,pai->pi", N, (b.X + self.u0)[F6]), self.t0)[1]
            P0 = np.eye(3) - n0[:, :, None] * n0[:, None, :]
            ds = np.einsum("pa,pai->pi", N, (u - self.u0)[F6]) - (sh.offset(t) - sh.offset(self.t0))
            tr = np.einsum("pij,pj->pi", P0, self.Pt - k[:, None] * ds)
            size = np.linalg.norm(tr, axis=1)
            lim = np.where(self.Pp > 0, sh.mu * self.Pp, np.inf)
            slip = size > lim
            m = tr / np.maximum(size, 1e-300)[:, None]
            c = np.where(slip, np.where(slip, lim, 0.0) / np.maximum(size, 1e-300), 1.0) * act
            self.Ptn = c[:, None] * tr
            T = T + self.Ptn
            M = M + (c * k)[:, None, None] * (P0 - np.where(slip, 1.0, 0.0)[:, None, None] * m[:, :, None] * m[:, None, :])
        dof = (3 * F6[:, :, None] + np.arange(3)).reshape(-1, 18)
        force = np.bincount(dof.ravel(), np.einsum("pa,pi->pai", N, T).ravel(), nd)
        K = None
        if want_matrix:
            G = np.einsum("pa,pb,pij->paibj", N, N, M)
            K = sp.csr_matrix((G.ravel(), (np.repeat(dof, 18, axis=1).ravel(), np.tile(dof, (1, 18)).ravel())), shape=(nd, nd))
        return force, K

    def evaluate(self, u, t, want_matrix=True):
        """Force on the nodes (3 N) and the matrix ``-d force / d u``."""
        force, K = self._spread(u, t, want_matrix)
        if len(self.Pf):
            f, k = self._points(u, t, want_matrix)
            force = force + f
            K = K + k if want_matrix else None
        return force, K

    def let_go(self) -> bool:
        """Take the points away, to see whether the nodes can carry the contact by now."""
        had = len(self.Pf) > 0
        self._no_points()
        return had

    def begin(self, u, t):
        """Remember where a load step starts: friction acts against the movement since then."""
        self.u0, self.t0 = u.copy(), t
        if len(self.Pf):                                            # a patch of nodes takes over from a point as soon as it is there
            keep = (self.Pp > 0) & ~(self.p[self.b.F[self.Pf]] > 0).any(axis=1)
            self.Pf, self.PL, self.Pp, self.Pt = self.Pf[keep], self.PL[keep], self.Pp[keep], self.Pt[keep]
            self.Ppn, self.Ptn = self.Pp.copy(), self.Pt.copy()
        x = np.einsum("qa,fai->fqi", self.b.fN, (self.b.X + u)[self.b.F6])
        self.n0 = np.array(self.shape.distance(x, t)[1])
        dA = self.b.face_geometry(self.b.X + u)[1].sum(axis=1)      # only triangles turned to the shape take part: not the side walls
        dA /= np.maximum(np.linalg.norm(dA, axis=1, keepdims=True), 1e-300)     # of a box that stands on a table
        self.facing = np.einsum("fi,fi->f", dA, self.n0[:, 0]) < -0.5
        self.A = np.zeros(self.b.nc)
        np.add.at(self.A, self.b.F[self.facing], np.einsum("fq,qi->fi", self.w[self.facing], self.fL))

    def reach(self):
        """Outside triangles that may come to touch, judged by the undeformed body."""
        x = self.b.X[self.b.F6].mean(axis=1)
        near = np.min([self.shape.distance(x, t)[0] for t in np.linspace(0, 1, 9)], axis=0)
        return np.flatnonzero(near < self.h[self.b.F].max(axis=1))

    def save(self):
        return tuple(a.copy() for a in (self.p, self.tau, self.Pf, self.PL, self.Pp, self.Pt))

    def restore(self, s):
        self.p, self.tau, self.Pf, self.PL, self.Pp, self.Pt = (a.copy() for a in s)
        self.Ppn, self.Ptn = self.Pp.copy(), self.Pt.copy()

    def _rows(self, f, V):
        """Sparse matrix (corner nodes, displacements) from values ``(faces, 3 corners, 6 nodes, 3)``."""
        import scipy.sparse as sp
        F, F6 = self.b.F[f], self.b.F6[f]
        r = np.broadcast_to(F[:, :, None, None], V.shape)
        c = np.broadcast_to(3 * F6[:, None, :, None] + np.arange(3), V.shape)
        return sp.csr_matrix((V.ravel(), (r.ravel(), c.ravel())), shape=(self.b.nc, 3 * self.b.n))

    def _spread(self, u, t, want_matrix=True):
        """The part of :meth:`evaluate` that is spread over the triangles."""
        import scipy.sparse as sp
        b, sh = self.b, self.shape
        nd = 3 * b.n
        x = np.einsum("qa,fai->fqi", b.fN, (b.X + u)[b.F6])
        d, n, _ = sh.distance(x, t)
        hf = self.h[b.F].max(axis=1)
        f = np.flatnonzero(self.facing & ((d.min(axis=1) < 2.0 * hf) | (self.p[b.F] > 0).any(axis=1)))
        self.f = f
        self.pn, self.tn = np.zeros(b.nc), np.zeros((b.nc, 3))
        self.active = np.zeros(b.nc, bool)
        self.slip = np.zeros(b.nc, bool)
        self.gap = np.full(b.nc, np.inf)
        if not len(f):
            return np.zeros(nd), sp.csr_matrix((nd, nd))
        w, d, n = self.w[f], d[f], n[f]
        whole = np.zeros(b.nc)                                      # share of a node's area that was looked at
        np.add.at(whole, b.F[f], np.einsum("fq,qi->fi", w, self.fL))
        full = (whole > 0.999999 * self.A) & (self.A > 0)
        g = np.zeros(b.nc)
        np.add.at(g, b.F[f], np.einsum("fq,qi,fq->fi", w, self.fL, d))
        A = np.where(self.A > 0, self.A, 1.0)
        g = np.where(full, g / A, np.inf)
        self.gap = g
        pn = np.where(full, np.maximum(self.p - self.eps * np.where(full, g, 0.0), 0.0), 0.0)
        act = pn > 0
        self.pn, self.active = pn, act
        D = self._rows(f, np.einsum("fq,qi,qa,fqj->fiaj", w, self.fL, b.fN, n))
        force = D.T @ pn
        K = None
        if want_matrix:
            K = D.T @ sp.diags(np.where(act, self.eps / A, 0.0)) @ D
            if sh.kind != "plane":
                H = sh.distance(x[f], t, second=True)[2]
                pq = np.einsum("qi,fi->fq", self.fL, pn[b.F[f]])
                G = -np.einsum("fq,fqjk,qa,qb->fajbk", w * pq, H, b.fN, b.fN, optimize=True)
                dof = (3 * b.F6[f][:, :, None] + np.arange(3)).reshape(len(f), 18)
                K = K + sp.csr_matrix((G.reshape(len(f), -1).ravel(), (np.repeat(dof, 18, axis=1).ravel(), np.tile(dof, (1, 18)).ravel())), shape=(nd, nd))
        if sh.mu > 0 and act.any():
            n0 = self.n0[f]
            du = np.einsum("qa,fai->fqi", b.fN, (u - self.u0)[b.F6[f]]) - (sh.offset(t) - sh.offset(self.t0))
            ds = du - np.einsum("fqi,fqi->fq", du, n0)[..., None] * n0
            s = np.zeros((b.nc, 3))
            np.add.at(s, b.F[f], np.einsum("fq,qi,fqj->fij", w, self.fL, ds))
            tr = self.tau - (self.eps / A)[:, None] * s
            size = np.linalg.norm(tr, axis=1)
            lim = np.where(self.p > 0, sh.mu * self.p, np.inf)      # from the pressure of the last pass; a node that just touched sticks first
            self.slip = act & (size > lim)
            m = tr / np.maximum(size, 1e-300)[:, None]
            self.tn = np.where(self.slip[:, None], np.where(self.slip, lim, 0.0)[:, None] * m, np.where(act[:, None], tr, 0.0))
            P0 = np.eye(3) - n0[..., :, None] * n0[..., None, :]
            V = np.einsum("fq,qi,qa,fqjk->fiajk", w, self.fL, b.fN, P0, optimize=True)
            E = [self._rows(f, V[..., j, :]) for j in range(3)]     # row j of the projection
            force = force + sum(E[j].T @ self.tn[:, j] for j in range(3))
            if want_matrix:
                k = np.where(act & ~self.slip, 1.0, np.where(self.slip, lim, 0.0) / np.maximum(size, 1e-300)) * self.eps / A
                km = np.where(self.slip, k, 0.0)
                mE = sum(sp.diags(m[:, j]) @ E[j] for j in range(3))
                K = K + sum(E[j].T @ sp.diags(k) @ E[j] for j in range(3)) - mE.T @ sp.diags(km) @ mE
        return force, K

    def spot(self, u):
        """Where the strongest point contact is."""
        i = int(self.Ppn.argmax())
        return _shape6(self.PL[i]) @ (self.b.X + u)[self.b.F6[self.Pf[i]]]

    def augment(self) -> float:
        """Take the tractions as the new multipliers; returns how much they changed (N) and the size of the forces (N)."""
        a = self.A
        ch = float((a * (np.abs(self.pn - self.p) + np.linalg.norm(self.tn - self.tau, axis=1))).sum())
        # points beside each other pass their force on slowly: a change that stands for less than 1e-5 of a side of movement is settled
        rest = 1e-4 * self.b.mat["shear_mpa"] * self.hf[self.Pf] ** 2
        ch += float(np.maximum(np.abs(self.Ppn - self.Pp) + np.linalg.norm(self.Ptn - self.Pt, axis=1) - rest, 0.0).sum())
        self.p, self.tau = self.pn.copy(), self.tn.copy()
        self.Pp, self.Pt = self.Ppn.copy(), self.Ptn.copy()
        return ch, float((a * self.pn).sum() + self.Ppn.sum())

    def report(self, u, t) -> dict:
        """What the contact looks like, measured on the shape itself and not on the unknowns."""
        b, sh = self.b, self.shape
        x_nodes = b.X + u
        P, dA = b.face_geometry(x_nodes)
        d, n, _ = sh.distance(P, t)
        cur = np.linalg.norm(dA, axis=2)
        pq = np.einsum("qi,fi->fq", self.fL, self.pn[b.F]) * self.facing[:, None]
        tq = np.einsum("qi,fij->fqj", self.fL, self.tn[b.F]) * self.facing[:, None, None]
        n0 = self.n0
        tq = tq - np.einsum("fqj,fqj->fq", tq, n0)[..., None] * n0
        T = pq[..., None] * n + tq
        F = np.einsum("fq,fqj->j", self.w, T)
        across = np.einsum("fqj,fqj->fq", T, n)
        along = np.linalg.norm(T - across[..., None] * n, axis=2)
        peak = max(float(pq.max()), 1e-300)
        near = self.active[b.F].sum(axis=1) * self.facing
        fa = cur.sum(axis=1)
        N = float(np.einsum("fq,fq->", self.w, across))
        torque = np.einsum("fq,fqj->j", self.w, np.cross(P, T))
        single = 0.0
        if len(self.Pf):
            xp = np.einsum("pa,pai->pi", _shape6(self.PL), x_nodes[b.F6[self.Pf]])
            Tp = self.Ppn[:, None] * sh.distance(xp, t)[1] + self.Ptn
            single = float(self.Ppn.sum())
            F, N, torque = F + Tp.sum(axis=0), N + single, torque + np.cross(xp, Tp).sum(axis=0)
        deep = min(float(d.min()), float(self.deepest(u, t)[0].min()))
        Q = F - N * self.shape.n if sh.kind == "plane" else None
        touched = self.active
        out = {"force_n": F, "normal_n": N, "area_mm2": float((fa * near / 3).sum()),
               "area_uncertainty_mm2": float(0.5 * fa[(near > 0) & (near < 3)].sum()),
               "penetration_mm": max(-deep, 0.0), "point_n": single, "resolved": bool(single == 0.0 and (deep >= 0 or not touched.any() or -deep < 0.1 * self.h[touched].max())), "mean_gap_at_nodes_mm": float(np.abs(self.gap[touched]).max()) if touched.any() else 0.0,
               "cone_excess": float(max((along - sh.mu * across).max(), 0.0) / peak),
               "stick_share": float((self.A * (touched & ~self.slip)).sum() / max((self.A * touched).sum(), 1e-300)) if sh.mu > 0 else 0.0,
               "torque_nmm": torque,
               "nodes": np.flatnonzero(touched), "friction": sh.mu}
        ratio = np.zeros(b.nc)
        np.add.at(ratio, b.F[self.facing], np.einsum("fq,qi->fi", cur[self.facing], self.fL))
        ratio = ratio / np.where(self.A > 0, self.A, 1.0)
        out["pressure_mpa"] = (self.pn / np.maximum(ratio, 1e-300))[touched]
        out["traction_mpa"] = (self.tn / np.maximum(ratio, 1e-300)[:, None])[touched]
        out["sticks"] = ~self.slip[touched] if sh.mu > 0 else np.zeros(int(touched.sum()), bool)
        out["max_pressure_mpa"] = float(out["pressure_mpa"].max()) if touched.any() else 0.0
        if Q is not None:
            out["along_n"] = Q
        return out
