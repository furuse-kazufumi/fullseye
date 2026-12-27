"""softcontact.py -- contact of a soft body with rigid shapes, with Coulomb friction; used by :mod:`softbody`.

The contact pressure and the friction traction live at the corner nodes of the outside triangles.  A node's gap is the mean gap around it
(weighted by its share of the area), so the body and the shape touch without overlap in that mean; the overlap that is left between the nodes
is measured and returned.  Augmented Lagrangian method (Simo and Laursen, "An augmented Lagrangian treatment of contact problems involving
friction", Computers & Structures 42 (1992) 97-116).  In every pass the largest friction is taken from the pressure of the pass before, which
keeps the matrix symmetric; the passes are repeated until both agree, and what is left over is returned as ``cone_excess``.
"""
from __future__ import annotations

import numpy as np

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

    def begin(self, u, t):
        """Remember where a load step starts: friction acts against the movement since then."""
        self.u0, self.t0 = u.copy(), t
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
        return self.p.copy(), self.tau.copy()

    def restore(self, s):
        self.p, self.tau = s[0].copy(), s[1].copy()

    def _rows(self, f, V):
        """Sparse matrix (corner nodes, displacements) from values ``(faces, 3 corners, 6 nodes, 3)``."""
        import scipy.sparse as sp
        F, F6 = self.b.F[f], self.b.F6[f]
        r = np.broadcast_to(F[:, :, None, None], V.shape)
        c = np.broadcast_to(3 * F6[:, None, :, None] + np.arange(3), V.shape)
        return sp.csr_matrix((V.ravel(), (r.ravel(), c.ravel())), shape=(self.b.nc, 3 * self.b.n))

    def evaluate(self, u, t, want_matrix=True):
        """Force on the nodes (3 N) and the matrix ``-d force / d u``."""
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

    def augment(self) -> float:
        """Take the tractions as the new multipliers; returns how much they changed (N) and the size of the forces (N)."""
        a = self.A
        ch = float((a * (np.abs(self.pn - self.p) + np.linalg.norm(self.tn - self.tau, axis=1))).sum())
        self.p, self.tau = self.pn.copy(), self.tn.copy()
        return ch, float((a * self.pn).sum())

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
        Q = F - N * self.shape.n if sh.kind == "plane" else None
        touched = self.active
        out = {"force_n": F, "normal_n": N, "area_mm2": float((fa * near / 3).sum()),
               "area_uncertainty_mm2": float(0.5 * fa[(near > 0) & (near < 3)].sum()),
               "penetration_mm": float(max(-d.min(), 0.0)), "mean_gap_at_nodes_mm": float(np.abs(self.gap[touched]).max()) if touched.any() else 0.0,
               "cone_excess": float(max((along - sh.mu * across).max(), 0.0) / peak),
               "stick_share": float((self.A * (touched & ~self.slip)).sum() / max((self.A * touched).sum(), 1e-300)) if sh.mu > 0 else 0.0,
               "torque_nmm": np.einsum("fq,fqj->j", self.w, np.cross(P, T)),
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
