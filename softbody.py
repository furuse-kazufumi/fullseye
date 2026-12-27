"""softbody.py -- the equilibrium shape, forces and stresses of a soft solid (provisional names).

Units everywhere: millimetre, newton, megapascal (N/mm2), kg/m3 for the density.

Method: finite elements with 10-node tetrahedra (curved on the outside when the mesh brings curved edges) for the displacement and a
continuous linear pressure at the corners (Taylor and Hood's pair).  The pressure is an unknown of its own, so a Poisson ratio up to and
including 0.5 is solved without the false stiffness ("locking") of plain linear tetrahedra.  Newton's method with load steps and a
line search; sparse LU with a nested-dissection order.

Materials: ``linear`` (small strain), ``neo_hookean``  W = mu/2 (I1 - 3 - 2 ln J) + lambda/2 (J - 1)^2, and ``mooney_rivlin``
W = C1 (I1 - 3) + C2 (I2 - 3) - (2 C1 + 4 C2) ln J + k/2 (J - 1)^2.  At Poisson ratio 0.5 they are the textbook incompressible laws.

No answer is returned when Newton's method does not converge, an element folds, the equilibrium is unstable or the mesh is too coarse
for the stress: ``ValueError`` with the reason.
"""
from __future__ import annotations

import numpy as np

from softcontact import _Contact, _amount, _ramp_of
from softmesh import P2_EDGES, _outside_faces, _p2_mesh, _p2_shape, _quadrature14, _tet_volumes

__all__ = ["soft_material", "soft_equilibrium"]

_MAX_NODES = 30_000      # measured peak: 0.25 / 0.67 / 1.35 GB at 2,677 / 5,573 / 10,101 nodes, so about 6 GB here
_KINDS = ("linear", "neo_hookean", "mooney_rivlin")


def soft_material(kind, *, source, young_mpa=None, poisson=None, c1_mpa=None, c2_mpa=None, density_kg_m3=None) -> dict:
    """柔らかい材料の定数を、出典つきの表にする(線形・neo-Hookean・Mooney-Rivlin)。

    The constants of a soft material, with where they come from.

    Args:
        kind: ``"linear"`` (small strain only), ``"neo_hookean"`` or ``"mooney_rivlin"``.
        source: where the numbers come from (data sheet, paper, own test).  Required, returned with every result.
        young_mpa: Young's modulus in MPa (1 MPa = 1 N/mm2 = 1e6 Pa); for ``linear`` and ``neo_hookean``.
        poisson: Poisson's ratio, 0 to 0.5.  0.5 = the volume does not change.  Required: rubber is near 0.5, foam near 0.
        c1_mpa, c2_mpa: the two constants of ``mooney_rivlin`` (shear modulus = 2 (c1 + c2)).
        density_kg_m3: needed only when gravity acts.

    Returns:
        A table with the inputs and ``shear_mpa``, ``lame_mpa`` (infinite at Poisson ratio 0.5).

    Raises:
        ValueError: a missing or impossible constant, no source, or a modulus that looks as if it was given in Pa.

    呼び出し例 / call example::

        import softbody
        rubber = softbody.soft_material("neo_hookean", young_mpa=1.0, poisson=0.5, density_kg_m3=1100, source="own tensile test")
        assert abs(rubber["shear_mpa"] - 1 / 3) < 1e-12
    """
    if kind not in _KINDS:
        raise ValueError(f"kind must be one of {_KINDS} (got {kind!r})")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source is required: say where the constants come from")

    def number(v, name, low=0.0, strict=True):
        if v is None:
            raise ValueError(f"{name} is required for {kind}")
        v = float(v)
        if not np.isfinite(v) or v < low or (strict and v == low):
            raise ValueError(f"{name} must be a finite number {'above' if strict else 'of at least'} {low:g} (got {v!r})")
        return v

    nu = number(poisson, "poisson", strict=False)
    if nu > 0.5:
        raise ValueError(f"poisson must be 0 to 0.5 (got {nu:g})")
    if kind == "mooney_rivlin":
        if young_mpa is not None:
            raise ValueError("mooney_rivlin takes c1_mpa and c2_mpa, not young_mpa")
        c1, c2 = number(c1_mpa, "c1_mpa"), number(c2_mpa, "c2_mpa", strict=False)
        mu = 2 * (c1 + c2)
    else:
        if c1_mpa is not None or c2_mpa is not None:
            raise ValueError(f"{kind} takes young_mpa and poisson, not c1_mpa / c2_mpa")
        mu = number(young_mpa, "young_mpa") / (2 * (1 + nu))
        c1, c2 = mu / 2, 0.0
    E = 2 * mu * (1 + nu)
    if E > (1.3e6 if kind == "linear" else 1e4):
        raise ValueError(f"a Young's modulus of {E:g} MPa is not a {'solid' if kind == 'linear' else 'rubber'}; was it given in Pa? 1 MPa = 1e6 Pa")
    lam = np.inf if nu == 0.5 else 2 * mu * nu / (1 - 2 * nu)
    k = lam - 4 * c2
    if kind == "mooney_rivlin" and k < 0:
        raise ValueError(f"mooney_rivlin with c2/c1 = {c2 / c1:.3g} is not possible at a Poisson ratio of {nu:g}; it needs one nearer to 0.5")
    rho = None if density_kg_m3 is None else number(density_kg_m3, "density_kg_m3")
    if rho is not None and rho < 10:
        raise ValueError(f"density_kg_m3={rho:g} is lighter than any foam; was it given in g/cm3? 1 g/cm3 = 1000 kg/m3")
    return {"kind": kind, "young_mpa": E, "poisson": nu, "shear_mpa": mu, "lame_mpa": lam, "c1_mpa": c1, "c2_mpa": c2,
            "volume_term_mpa": k, "density_kg_m3": rho, "source": source.strip()}


# --------------------------------------------------------------------------- #
# elements
# --------------------------------------------------------------------------- #
def _with_inner_corners(mesh):
    """Split every tetrahedron whose corners are all on the outside by its centre.

    Where such an element sits in a held corner, its pressure would not be determined at Poisson ratio 0.5; the pair of
    Taylor and Hood is safe when every element has a corner inside the body.
    """
    X, T = np.asarray(mesh["nodes"], float), np.asarray(mesh["tets"], np.int64)
    out = np.zeros(len(X), bool)
    out[_outside_faces(T)] = True
    k = out[T].all(axis=1)
    if not k.any():
        return dict(mesh, nodes=X, tets=T)
    A = T[k]
    c = len(X) + np.arange(len(A))
    kids = []
    for i in range(4):
        B = A.copy()
        B[:, i] = c
        kids.append(B)
    return dict(mesh, nodes=np.concatenate([X, X[A].mean(axis=1)]), tets=np.concatenate([T[~k]] + kids))


class _Body:
    """Shape functions, quadrature and assembly of one meshed body."""

    def __init__(self, mesh, mat, straight=False):
        m = {"nodes": mesh["nodes"], "tets": mesh["tets"]} if straight else mesh
        T = np.asarray(m["tets"])
        X0 = np.asarray(m["nodes"], float)
        if T.ndim != 2 or T.shape[1] != 4 or X0.ndim != 2 or X0.shape[1] != 3 or not np.all(np.isfinite(X0)):
            raise ValueError("mesh must hold finite nodes (N, 3) and tets (M, 4), as soft_solid_mesh returns them")
        if np.any(_tet_volumes(X0, T) <= 0):
            raise ValueError("the mesh has tetrahedra without volume or turned inside out")
        if len(np.unique(T)) != len(X0):
            raise ValueError("the mesh has nodes that belong to no tetrahedron")
        self.mat = mat
        self.n_given = len(X0)
        g = _p2_mesh(_with_inner_corners(m))
        self.X, self.T, self.nc = g["X"], g["T10"], g["n_corner"]
        self.n = len(self.X)
        if self.n > _MAX_NODES:
            raise ValueError(f"the mesh has {self.n} nodes with the edge middles, more than the limit of {_MAX_NODES} (about 6 GB); use a larger edge_mm")
        self.L, w = _quadrature14()
        self.N, dN = _p2_shape(self.L)
        J = np.einsum("mai,qaj->mqij", self.X[self.T], dN)
        det = np.linalg.det(J)
        if np.any(det <= 0):
            raise ValueError("a curved element is folded; use a finer mesh")
        self.w = det * w / 6.0                                   # (M,Q) volume weights
        self.G = np.einsum("qaj,mqji->mqai", dN, np.linalg.inv(J))      # gradients in the undeformed body
        self.volume = float(self.w.sum())
        self.dof_u = (3 * self.T[:, :, None] + np.arange(3)).reshape(len(self.T), 30)
        self.dof_p = 3 * self.n + self.T[:, :4]
        self.nd = 3 * self.n + self.nc
        d = np.concatenate([self.dof_u, self.dof_p], axis=1)
        self.dofs = d
        self.inv_k = 0.0 if np.isinf(mat["volume_term_mpa"]) else (1.0 / mat["volume_term_mpa"] if mat["volume_term_mpa"] > 0 else None)
        self.F = _outside_faces(self.T[:, :4])
        self._faces()

    def _faces(self):
        """Outside triangles with 6 nodes and a 7-point rule."""
        n = self.nc
        e = np.sort(self.T[:, :4][:, P2_EDGES].reshape(-1, 2), axis=1)
        key, first = np.unique(e[:, 0] * n + e[:, 1], return_index=True)
        mid = self.T[:, 4:].ravel()[first]
        f = self.F
        ms = [mid[np.searchsorted(key, np.minimum(f[:, a], f[:, b]) * n + np.maximum(f[:, a], f[:, b]))] for a, b in ((0, 1), (1, 2), (2, 0))]
        self.F6 = np.column_stack([f] + ms)
        s = np.sqrt(15.0)
        a, b = (6 - s) / 21, (6 + s) / 21
        L = [[1 / 3] * 3] + [[1 - 2 * c if i == j else c for j in range(3)] for c in (a, b) for i in range(3)]
        w = [9 / 40] + [(155 - s) / 1200] * 3 + [(155 + s) / 1200] * 3
        L, self.fw = np.array(L), np.array(w)
        self.fL = L
        self.fN = np.column_stack([L * (2 * L - 1), 4 * L[:, 0] * L[:, 1], 4 * L[:, 1] * L[:, 2], 4 * L[:, 2] * L[:, 0]])
        dL = np.array([[-1, -1], [1, 0], [0, 1]], float)
        d = (4 * L - 1)[:, :, None] * dL
        em = [4 * (L[:, i, None] * dL[j] + L[:, j, None] * dL[i]) for i, j in ((0, 1), (1, 2), (2, 0))]
        self.fdN = np.concatenate([d, np.stack(em, axis=1)], axis=1)

    def face_geometry(self, x):
        """Positions and area vectors at the points of the outside triangles for node positions ``x``."""
        P = np.einsum("qa,fai->fqi", self.fN, x[self.F6])
        t = np.einsum("fai,qaj->fqij", x[self.F6], self.fdN)
        return P, 0.5 * np.cross(t[..., 0], t[..., 1]) * self.fw[None, :, None]

    def evaluate(self, z, want_matrix=True):
        """Internal force, matrix triplets and the smallest volume ratio for the unknowns ``z`` (displacement, then pressure)."""
        mat, linear = self.mat, self.mat["kind"] == "linear"
        mu, c1, c2 = mat["shear_mpa"], mat["c1_mpa"], mat["c2_mpa"]
        c = 2 * c1 + 4 * c2
        R = np.zeros(self.nd)
        I3 = np.eye(3)
        M = len(self.T)
        data = np.empty((M, 34, 34)) if want_matrix else None
        jmin = np.inf
        u, p = z[:3 * self.n].reshape(-1, 3), z[3 * self.n:]
        for s in range(0, M, 1500):
            sl = slice(s, min(s + 1500, M))
            T, G, w = self.T[sl], self.G[sl], self.w[sl]
            ne = len(T)
            H = np.einsum("mai,mqaj->mqij", u[T], G)
            pq = np.einsum("qa,ma->mq", self.L, p[T[:, :4]])
            if linear:
                PK = mu * (H + np.swapaxes(H, 2, 3)) + pq[..., None, None] * I3
                vol = np.trace(H, axis1=2, axis2=3)
                g = G
                detF = np.ones(w.shape)
            else:
                F = H + I3
                detF = np.linalg.det(F)
                jmin = min(jmin, float(detF.min()))
                if jmin <= 0:
                    return None, None, jmin
                Fi = np.linalg.inv(F)
                FiT = np.swapaxes(Fi, 2, 3)
                PK = 2 * c1 * F - c * FiT + (pq * detF)[..., None, None] * FiT
                if c2:
                    C = np.einsum("mqki,mqkj->mqij", F, F)
                    I1 = np.trace(C, axis1=2, axis2=3)
                    PK += 2 * c2 * (I1[..., None, None] * F - F @ C)
                vol = detF - 1.0
                g = np.einsum("mqji,mqaj->mqai", Fi, G)
            ru = np.einsum("mq,mqij,mqaj->mai", w, PK, G)
            if self.inv_k is None:                            # Poisson ratio 0: no volume term, the pressure is 0
                rp = -np.einsum("mq,qa,mq->ma", w, self.L, pq) / mu
            else:
                rp = np.einsum("mq,qa,mq->ma", w, self.L, vol - self.inv_k * pq)
            np.add.at(R, self.dof_u[sl].ravel(), ru.reshape(-1))
            np.add.at(R, self.dof_p[sl].ravel(), rp.reshape(-1))
            if not want_matrix:
                continue
            Q = w.shape[1]
            wg = (w[..., None, None] * G).transpose(0, 2, 1, 3).reshape(ne, 10, 3 * Q)
            Gf = G.transpose(0, 2, 1, 3).reshape(ne, 10, 3 * Q)
            GG = wg @ Gf.transpose(0, 2, 1)
            K = np.zeros((ne, 10, 3, 10, 3))
            gg_flat = g.transpose(0, 1, 2, 3).reshape(ne, Q, 30)

            def outer(coef, a, b):                            # sum_q coef a_ai b_bk -> (m, 30, 30) in (a i),(b k)
                return np.einsum("mqx,mqy->mxy", coef[..., None] * a, b, optimize=True)

            if linear:
                O = outer(w * mu, gg_flat, gg_flat).reshape(ne, 10, 3, 10, 3)
                K += O.transpose(0, 1, 4, 3, 2)
                diag = mu * GG
            else:
                pj = pq * detF
                O1 = outer(w * (c - pj), gg_flat, gg_flat).reshape(ne, 10, 3, 10, 3)
                O2 = outer(w * pj, gg_flat, gg_flat).reshape(ne, 10, 3, 10, 3)
                K += O1.transpose(0, 1, 4, 3, 2) + O2
                diag = 2 * c1 * GG
                if c2:
                    f = np.einsum("mqij,mqaj->mqai", F, G)
                    ff = f.reshape(ne, Q, 30)
                    O3 = outer(w * 2 * c2, ff, ff).reshape(ne, 10, 3, 10, 3)
                    K += 2 * O3 - O3.transpose(0, 1, 4, 3, 2)
                    diag = diag + 2 * c2 * np.einsum("mq,mqai,mqbi->mab", w * I1, G, G, optimize=True) - np.einsum("maibi->mab", O3)
                    b = np.einsum("mqij,mqkj->mqik", F, F)
                    K -= 2 * c2 * np.einsum("mq,mqik,mqaj,mqbj->maibk", w, b, G, G, optimize=True)
            for i in range(3):
                K[:, :, i, :, i] += diag
            D = data[sl]
            D[:, :30, :30] = K.reshape(ne, 30, 30)
            if self.inv_k is None:
                D[:, :30, 30:] = np.einsum("mq,mqx,qa->mxa", w * detF, gg_flat, self.L, optimize=True)
                D[:, 30:, :30] = 0.0
                D[:, 30:, 30:] = -np.einsum("mq,qa,qb->mab", w, self.L, self.L, optimize=True) / mu
            else:
                B = np.einsum("mq,mqx,qa->mxa", w * detF, gg_flat, self.L, optimize=True)
                D[:, :30, 30:] = B
                D[:, 30:, :30] = B.transpose(0, 2, 1)
                D[:, 30:, 30:] = -self.inv_k * np.einsum("mq,qa,qb->mab", w, self.L, self.L, optimize=True)
        return R, data, jmin

    def matrix(self, data):
        import scipy.sparse as sp
        if not hasattr(self, "_pat"):
            i = np.repeat(self.dofs, 34, axis=1).ravel()
            j = np.tile(self.dofs, (1, 34)).ravel()
            A = sp.coo_matrix((np.arange(1, len(i) + 1), (i, j)), shape=(self.nd, self.nd))
            key = i * np.int64(self.nd) + j
            uniq, inv = np.unique(key, return_inverse=True)
            self._pat = (inv.ravel(), uniq // self.nd, uniq % self.nd, len(uniq))
            del A
        inv, r, c, n = self._pat
        return sp.csr_matrix((np.bincount(inv, data.ravel(), n), (r, c)), shape=(self.nd, self.nd))

    def strain_energy(self, z):
        H = np.einsum("mai,mqaj->mqij", z[:3 * self.n].reshape(-1, 3)[self.T], self.G)
        m = self.mat
        pq = np.einsum("qa,ma->mq", self.L, z[3 * self.n:][self.T[:, :4]])
        if m["kind"] == "linear":
            e = 0.5 * (H + np.swapaxes(H, 2, 3))
            W = m["shear_mpa"] * np.einsum("mqij,mqij->mq", e, e)
        else:
            F = H + np.eye(3)
            C = np.einsum("mqki,mqkj->mqij", F, F)
            I1 = np.trace(C, axis1=2, axis2=3)
            I2 = 0.5 * (I1 ** 2 - np.einsum("mqij,mqij->mq", C, C))
            W = (m["c1_mpa"] * (I1 - 3) + m["c2_mpa"] * (I2 - 3)
                 - (2 * m["c1_mpa"] + 4 * m["c2_mpa"]) * np.log(np.linalg.det(F)))
        return float((self.w * (W + 0.5 * (self.inv_k or 0.0) * pq ** 2)).sum())

    def stress(self, z, L):
        """Cauchy stress at barycentric points ``L`` of every element -> ``(M, Q, 3, 3)`` and the volume ratio."""
        dN = _p2_shape(L)[1]
        J = np.einsum("mai,qaj->mqij", self.X[self.T], dN)
        G = np.einsum("qaj,mqji->mqai", dN, np.linalg.inv(J))
        H = np.einsum("mai,mqaj->mqij", z[:3 * self.n].reshape(-1, 3)[self.T], G)
        pq = np.einsum("qa,ma->mq", np.atleast_2d(L), z[3 * self.n:][self.T[:, :4]])
        I3, m = np.eye(3), self.mat
        if m["kind"] == "linear":
            return m["shear_mpa"] * (H + np.swapaxes(H, 2, 3)) + pq[..., None, None] * I3, 1 + np.trace(H, axis1=2, axis2=3)
        F = H + I3
        det = np.linalg.det(F)
        b = np.einsum("mqij,mqkj->mqik", F, F)
        s = 2 * m["c1_mpa"] * b - (2 * m["c1_mpa"] + 4 * m["c2_mpa"]) * I3
        if m["c2_mpa"]:
            s = s + 2 * m["c2_mpa"] * (np.trace(b, axis1=2, axis2=3)[..., None, None] * b - b @ b)
        return s / det[..., None, None] + pq[..., None, None] * I3, det


# --------------------------------------------------------------------------- #
# linear algebra
# --------------------------------------------------------------------------- #
def _dissection(X, A):
    """Nested-dissection order of the nodes: halves first, the nodes between them last (George 1973), split by position."""
    ptr, ind = A.indptr, A.indices
    side = np.zeros(len(X), np.int8)
    out = []

    def rec(idx):
        if len(idx) <= 40:
            out.append(idx)
            return
        P = X[idx]
        best = None
        axes = np.vstack([np.eye(3), np.linalg.svd(P - P.mean(axis=0), full_matrices=False)[2]])
        for ax in axes:                                       # the cut with the fewest nodes in between
            x = P @ ax
            for q in (0.42, 0.5, 0.58):
                left = x < np.quantile(x, q)
                if not left.any() or left.all():
                    continue
                a, b = idx[left], idx[~left]
                for a, b in ((a, b), (b, a)):
                    side[b] = 1
                    cnt = ptr[a + 1] - ptr[a]
                    pos = np.repeat(ptr[a] - np.r_[0, np.cumsum(cnt)[:-1]], cnt) + np.arange(cnt.sum())
                    hit = np.bincount(np.repeat(np.arange(len(a)), cnt), side[ind[pos]], len(a)) > 0
                    side[b] = 0
                    if best is None or hit.sum() < best[0]:
                        best = (hit.sum(), a[~hit], b, a[hit])
        if best is None or not len(best[1]):
            out.append(idx)
            return
        rec(best[1])
        rec(best[2])
        out.append(best[3])

    rec(np.arange(len(X)))
    return np.concatenate(out)


class _Solver:
    """Solve the symmetric saddle-point system: LU of a slightly regularized matrix, corrected by GMRES on the true one."""

    def __init__(self, body, free, touch=()):
        import scipy.sparse as sp
        n = body.n
        e = body.T
        i, j = np.repeat(e, 10, axis=1).ravel(), np.tile(e, (1, 10)).ravel()
        A = sp.csr_matrix((np.ones(len(i)), (i, j)), shape=(n, n))
        for c in touch:                                       # contact ties the nodes around a corner together
            f = c.reach()
            if len(f):
                g = body.F6[f]
                P = sp.csr_matrix((np.ones(18 * len(f)), (np.repeat(body.F[f], 6, axis=1).ravel(), np.tile(g, (1, 3)).ravel())), shape=(n, n))
                A = A + P.T @ P
        order = _dissection(body.X, A.tocsr())
        block = np.concatenate([np.stack([3 * order, 3 * order + 1, 3 * order + 2], axis=1),
                                np.where(order < body.nc, 3 * n + order, -1)[:, None]], axis=1).ravel()
        block = block[block >= 0]
        self.perm = block[free[block]]
        self.isp = self.perm >= 3 * n
        mass = np.zeros(body.nd)
        np.add.at(mass, body.dof_p.ravel(), np.einsum("mq,qa->ma", body.w, body.L).ravel())
        self.mass = mass[self.perm]
        self.mu = body.mat["shear_mpa"]
        self.lu, self.n_factor, self.extra = None, 0, 0

    def load(self, A):
        """The matrix of the next solves; the factors of an earlier one stay in use while they still serve."""
        self.A = A[self.perm][:, self.perm].tocsc()

    def factor(self, dtype=np.float32):
        import scipy.sparse as sp
        from scipy.sparse.linalg import splu
        reg = sp.diags(np.where(self.isp, -1e-4 / self.mu * self.mass, 0.0))
        self.lu = splu((self.A + reg).tocsc().astype(dtype), permc_spec="NATURAL", diag_pivot_thresh=0.0,
                       options={"SymmetricMode": True})
        self.n_factor += 1
        self.dtype, self.extra = dtype, 0

    def negative_pivots(self) -> int:
        """Number of negative pivots beyond those of the pressure: 0 for a stable equilibrium; -1 when rows were exchanged."""
        if np.any(self.lu.perm_r != np.arange(len(self.perm))):
            return -1
        return int((self.lu.U.diagonal() < 0).sum() - self.isp.sum())

    def solve(self, b, rtol=1e-10):
        rhs = b[self.perm]
        nrm = np.linalg.norm(rhs)
        x = np.zeros(len(b))
        if nrm == 0:
            return x
        rhs = rhs / nrm
        for dtype in (None, np.float32, float):              # factors in use, new ones, new ones in double precision (slender bodies)
            if dtype is None and (self.lu is None or self.extra > 70):          # new factors cost about as much as 80 solutions with the old ones
                continue
            if dtype is not None:
                try:
                    self.factor(dtype)
                except RuntimeError:
                    raise _NoStep("the linear system is singular") from None
            y, res, count = _gmres(self.A, rhs, lambda v: self.lu.solve(v.astype(self.dtype)).astype(float), rtol, 60)
            self.extra += max(count - 4, 0)
            if res <= max(rtol, 1e-9) or (dtype is float and res <= 1e-6):
                x[self.perm] = y * nrm
                return x
        raise _NoStep("the linear system is singular or nearly so")


def _gmres(A, b, precond, rtol, m):
    """Right-preconditioned GMRES without restart (Saad and Schultz 1986) for a right side of length 1 -> solution, residual, steps."""
    Q, Z, H = [b / np.linalg.norm(b)], [], np.zeros((m + 1, m))
    beta, y, k = np.linalg.norm(b), np.zeros(0), 0
    for k in range(m):
        Z.append(precond(Q[k]))
        w = A @ Z[k]
        for _ in range(2):
            for i in range(k + 1):
                a = Q[i] @ w
                H[i, k] += a
                w -= a * Q[i]
        H[k + 1, k] = np.linalg.norm(w)
        e = np.zeros(k + 2)
        e[0] = beta
        y = np.linalg.lstsq(H[:k + 2, :k + 1], e, rcond=None)[0]
        if np.linalg.norm(e - H[:k + 2, :k + 1] @ y) <= rtol or H[k + 1, k] <= 1e-14 * np.abs(H[:, k]).max():
            break
        Q.append(w / H[k + 1, k])
    x = sum(c * v for c, v in zip(y, Z))
    return x, float(np.linalg.norm(b - A @ x)), k + 1


class _NoStep(Exception):
    pass


# --------------------------------------------------------------------------- #
def _select(where, P, what):
    if isinstance(where, dict):
        if not where or set(where) - {"low_mm", "high_mm"}:
            raise ValueError(f"{what}: a box in 'where' has the keys low_mm and high_mm, got {sorted(map(str, where))}")
        m, eps = np.ones(len(P), bool), 1e-6 * max(float(np.ptp(P, axis=0).max()), 1e-300)
        for key, sign in (("low_mm", 1.0), ("high_mm", -1.0)):
            lim = where.get(key, (None, None, None))
            if np.shape(np.asarray(lim, dtype=object)) != (3,):
                raise ValueError(f"{what}: {key} must be 3 numbers (None = no limit)")
            for ax, v in enumerate(lim):
                if v is not None:
                    if not np.isfinite(float(v)):
                        raise ValueError(f"{what}: {key} must be finite (None = no limit)")
                    m &= sign * (P[:, ax] - float(v)) >= -eps
    else:
        m = np.asarray(where(P)) if callable(where) else np.asarray(where)
    if m.dtype != bool or m.shape != (len(P),):
        raise ValueError(f"{what}: 'where' must be a box or a function of positions (N, 3) that returns N true/false values")
    if not m.any():
        raise ValueError(f"{what}: 'where' selects nothing")
    return m


def soft_equilibrium(mesh, material, supports=(), loads=(), *, contacts=(), gravity_mm_s2=None, gravity_ramp=(0.0, 1.0), steps=1, max_stress_jump=0.35, tol=1e-9) -> dict:
    """柔らかい物を支え・荷重・重さ・硬い相手との接触のもとで釣り合わせ、形・応力・力を返す。

    The equilibrium of a soft body that is held in places and loaded.

    Args:
        mesh: result of ``soft_solid_mesh`` or ``soft_box_mesh`` (``nodes`` in mm, ``tets``).
        material: result of :func:`soft_material`.
        supports: a list of ``{"where": place, "move_mm": (x, y, z)}``.  ``place`` is a box ``{"low_mm": (x, y, z), "high_mm": (x, y, z)}`` in the
            undeformed body (``None`` = no limit there; one of the two may be left out), or a function of the positions that returns true for the nodes that are held; a number moves
            them that far, ``None`` leaves the direction free (no friction).  ``move_mm`` may be a function ``positions -> (n, 3)`` with NaN for free.
        loads: a list of ``{"where": place, "force_n": (x, y, z)}``: a total force spread evenly over the outside triangles whose centre is
            selected; or ``"traction_mpa"``: a triple or a function ``(positions, normals) -> (n, 3)``.  Both keep their direction and
            refer to the undeformed area.
        gravity_mm_s2: acceleration ``(x, y, z)`` in mm/s2, for example ``(0, 0, -9806.65)``; needs ``density_kg_m3``.
        contacts: rigid shapes that the body cannot enter: ``{"shape": "plane", "point_mm", "normal", "friction"}`` (the body is on the side the
            normal points to), ``{"shape": "sphere", "point_mm", "radius_mm", "friction"}`` or ``{"shape": "cylinder", "point_mm", "axis",
            "radius_mm", "friction"}``; ``"move": [{"by_mm": (x, y, z), "ramp": (start, end)}, ...]`` moves the shape.  With friction the order of the
            loads matters: give loads, supports and movements a ``"ramp"`` ``(start, end)`` between 0 and 1 (default the whole way).
        gravity_ramp: the same for gravity, for example ``(0.5, 1)`` to squeeze first and let go of the table later.
        steps: number of load steps to start with; more are taken when Newton's method needs them.
        max_stress_jump: refuse the answer when the stress differs between neighbouring elements by more than this fraction (the mesh is too coarse).
        tol: relative force imbalance at which Newton's method stops.

    Returns:
        ``nodes_mm (N,3)`` deformed corner nodes, ``surface`` ``(nodes, triangles)`` deformed, ``displacement_mm``, ``stress_mpa (N,3,3)``
        (Cauchy, averaged at the nodes), ``von_mises_mpa``, ``pressure_mpa`` (mean of the three normal stresses with a minus sign),
        ``reactions_n (n_supports,3)`` = force of every support on the body, and the numbers to trust it by:
        ``force_imbalance_n`` (supports + loads + weight, should be 0), ``torque_imbalance_nmm``, ``stress_jump`` (fraction),
        ``contacts`` (one table each: ``force_n`` on the body, ``normal_n``, ``along_n``, ``area_mm2`` with ``area_uncertainty_mm2``,
        ``max_pressure_mpa``, ``pressure_mpa`` / ``traction_mpa`` / ``sticks`` at ``nodes``, ``stick_share``, ``penetration_mm`` = deepest overlap
        anywhere on the outside, ``resolved`` and ``point_n``: where a shape touches between the nodes, on an edge or on a corner, single points
        hold it; ``point_n`` is their part of ``normal_n``.  It depends on the edge length and is mostly too large, so with ``resolved`` = False use
        shorter edges there before you trust the force, ``cone_excess`` = largest friction beyond friction x pressure, as a fraction of the largest pressure),
        ``history`` (after each load step: time, deformed nodes, and force and area of every contact), ``volume_ratio`` (min, mean, max), ``energy_nmm``, ``newton_iterations``, ``load_steps``, ``stable``, ``material``.
        Measured: 3 s for 650 nodes and 18 s for 1,900 nodes (10 % compression in one step, no contact).

    How good the contact is (rubber half ball of 10 mm radius on a plate, against the closed formulas; ``a`` = contact radius): with edges of
    a/5 the largest pressure is right within 1 % and the pressure curve within 5 %; with a/3 within 8 % and 14 %.  With friction (edges a/4) the radius
    of the part that sticks is right within 1 to 10 %, the friction curve within 9 to 17 %, and the sideways movement is 22 to 28 % larger
    than the formula (Cattaneo-Mindlin).  That formula is for an endless body; the difference shrinks with the size of the contact
    (sideways stiffness 0.78, 0.86 and 0.91 of the formula at a/R = 0.10, 0.05 and 0.025 with edges of a/5).  The finite size is the cause: a second,
    independent calculation of a half ball gives 0.769, 0.851, 0.910, 0.971 and 0.995 at a/R = 0.1, 0.05, 0.025, 0.00625 and 0.001.

    A body much longer than thick (more than about 50 times) is slow and needs many load steps here.  For strings, cables and thin
    rods a rod model is the right tool, not a solid mesh.

    Raises:
        ValueError: the body is not held, a load is missing data, no convergence, a folded element, an unstable equilibrium, a mesh that is
            too coarse, or strains above 5 % with the ``linear`` material.

    呼び出し例 / call example::

        import softbody, softmesh
        block = softmesh.soft_box_mesh((10, 10, 10), (2, 2, 2))
        rubber = softbody.soft_material("neo_hookean", young_mpa=1.0, poisson=0.5, source="example value")
        r = softbody.soft_equilibrium(block, rubber,
                                      supports=[{"where": {"high_mm": (None, None, 0)}, "move_mm": (0, 0, 0)},      # the bottom is glued
                                                {"where": {"low_mm": (None, None, 10)}, "move_mm": (0, 0, -1)}],    # the top is pressed by 1 mm
                                      max_stress_jump=1.0)
        assert r["reactions_n"][0, 2] > 10 and r["force_imbalance_n"] < 1e-6                                       # N
    """
    return _equilibrium(mesh, material, supports, loads, contacts, gravity_mm_s2, gravity_ramp, steps, max_stress_jump, tol)


def _equilibrium(mesh, material, supports, loads, contacts, gravity_mm_s2, gravity_ramp, steps, max_stress_jump, tol=1e-9, refuse_unstable=True, watch=None):
    if not isinstance(material, dict) or "volume_term_mpa" not in material:
        raise ValueError("material must be the result of soft_material")
    if not isinstance(mesh, dict) or "nodes" not in mesh or "tets" not in mesh:
        raise ValueError("mesh must be the result of soft_solid_mesh or soft_box_mesh")
    body = _Body(mesh, material)
    if not len(supports) and not len(contacts):
        raise ValueError("no support: a free body has no single resting place")
    if len(contacts) and material["kind"] == "linear":
        raise ValueError("contact needs neo_hookean or mooney_rivlin (at small strain they give the same answer as linear)")
    val = np.full(body.nd, np.nan)
    owner = np.full(body.nd, -1)
    ramps = np.tile([0.0, 1.0], (body.nd, 1))
    for k, sup in enumerate(supports):
        on = np.flatnonzero(_select(sup["where"], body.X, f"supports[{k}]"))
        if "move_mm" not in sup:
            raise ValueError("a support needs move_mm: (x, y, z), None = free")
        mv = sup["move_mm"]
        if callable(mv):
            mv = np.asarray(mv(body.X[on]), float)
        else:
            if len(mv) != 3:
                raise ValueError(f"supports[{k}]: move_mm needs 3 entries (a number in mm, or None for free)")
            mv = np.tile([np.nan if m is None else float(m) for m in mv], (len(on), 1))
        if mv.shape != (len(on), 3) or np.isinf(mv).any():
            raise ValueError(f"supports[{k}]: move_mm must give one finite triple (or NaN for free) for every node")
        d = (3 * on[:, None] + np.arange(3))
        set_ = ~np.isnan(mv)
        clash = set_ & ~np.isnan(val[d]) & (np.abs(val[d] - mv) > 1e-12)
        if clash.any():
            raise ValueError(f"supports[{k}] moves nodes that another support already moves elsewhere")
        new = set_ & np.isnan(val[d])
        val[d[new]] = mv[new]
        owner[d[new]] = k
        ramps[d[new]] = _ramp_of(sup, f"supports[{k}]")
    held = ~np.isnan(val)
    loose = _check_held(body, held)
    if loose and not len(contacts):
        raise ValueError(f"the supports leave the body free to move as a whole ({loose}); hold it there too")
    touch = [_Contact(body, c, k) for k, c in enumerate(contacts)]
    P, A = body.face_geometry(body.X)
    cen = body.X[body.F].mean(axis=1)
    parts = []
    for k, ld in enumerate(loads):
        on = _select(ld["where"], cen, f"loads[{k}]")
        area = np.linalg.norm(A[on], axis=2)
        if set(ld) - {"where", "force_n", "traction_mpa", "ramp"}:
            raise ValueError(f"a load does not take {', '.join(sorted(map(str, set(ld) - {'where', 'force_n', 'traction_mpa', 'ramp'})))}")
        if ("force_n" in ld) == ("traction_mpa" in ld):
            raise ValueError(f"loads[{k}] needs either force_n or traction_mpa")
        if "force_n" in ld:
            t = np.broadcast_to(np.asarray(ld["force_n"], float) / area.sum(), P[on].shape)
        elif callable(ld["traction_mpa"]):
            nn = A[on] / area[..., None]
            t = np.asarray(ld["traction_mpa"](P[on].reshape(-1, 3), nn.reshape(-1, 3)), float).reshape(P[on].shape)
        else:
            t = np.broadcast_to(np.asarray(ld["traction_mpa"], float), P[on].shape)
        if not np.all(np.isfinite(t)):
            raise ValueError(f"loads[{k}] is not finite")
        f = np.einsum("fq,qa,fqi->fai", area, body.fN, t)
        v = np.zeros(body.nd)
        np.add.at(v, (3 * body.F6[on][:, :, None] + np.arange(3)).ravel(), f.ravel())
        parts.append((v, _ramp_of(ld, f"loads[{k}]")))
    if gravity_mm_s2 is not None:
        if material["density_kg_m3"] is None:
            raise ValueError("gravity needs density_kg_m3 in the material")
        g = np.asarray(gravity_mm_s2, float)
        if g.shape != (3,) or not np.all(np.isfinite(g)):
            raise ValueError("gravity_mm_s2 must be 3 finite numbers in mm/s2")
        _check_gravity_unit(g)
        rho_g = material["density_kg_m3"] * 1e-9 * g * 1e-3      # kg/mm3 * mm/s2 = 1e-3 N/mm3
        f = np.einsum("mq,qa->ma", body.w, body.N)[..., None] * rho_g
        v = np.zeros(body.nd)
        np.add.at(v, body.dof_u.ravel(), f.ravel())
        parts.append((v, _ramp_of({"ramp": gravity_ramp}, "gravity")))
    fext = sum((v for v, _ in parts), np.zeros(body.nd))
    free = ~held
    sol = _Solver(body, free, touch)
    way = _Way(np.nan_to_num(val), ramps, parts, touch, bool(loose), body)
    way.watch = watch
    z, iters, nstep = _march(body, sol, way, held, free, int(steps), tol)

    R, _, jmin = body.evaluate(z, want_matrix=False)
    fcon = np.zeros(body.nd)
    for c in touch:
        fcon[:3 * body.n] += c.evaluate(z[:3 * body.n].reshape(-1, 3), 1.0, want_matrix=False)[0]
    react = R - fext - fcon
    reactions = np.zeros((len(supports), 3))
    for k in range(len(supports)):
        d = np.flatnonzero(owner == k)
        np.add.at(reactions[k], d % 3, react[d])
    u = z[:3 * body.n].reshape(-1, 3)
    x = body.X + u
    fr = np.where(held, react, 0.0)[:3 * body.n].reshape(-1, 3) + (fext + fcon)[:3 * body.n].reshape(-1, 3)
    sol.lu = None                                            # at the equilibrium itself: the pivots tell whether it is stable
    sol.factor()
    neg = sol.negative_pivots()
    if neg > 0:                                              # rounding can add negative pivots in slender bodies: ask again in double precision
        sol.lu = None
        sol.factor(float)
        neg = sol.negative_pivots()
    if neg > 0 and refuse_unstable:
        raise ValueError(f"the equilibrium is unstable in {neg} direction(s): the body would leave this shape. This function cannot tell whether "
                         "the body itself does so (a column buckles, rubber wrinkles when pressed to about half its height) or the mesh is too "
                         "coarse; compare with a smaller edge_mm")
    sc, det = body.stress(z, np.eye(4))
    sq, dq = body.stress(z, body.L)
    if material["kind"] == "linear":
        H = np.einsum("mai,mqaj->mqij", u[body.T], body.G)
        big = float(np.abs(H).max())
        if big > 0.05:
            raise ValueError(f"the largest strain or turn is {100 * big:.1f} %; 'linear' holds up to about 5 %. Use neo_hookean")
    V = body.w.sum(axis=1)
    wt = np.zeros(body.nc)
    S = np.zeros((body.nc, 3, 3))
    np.add.at(wt, body.T[:, :4], np.repeat(V[:, None], 4, axis=1))
    np.add.at(S, body.T[:, :4], sc * V[:, None, None, None])
    S /= wt[:, None, None]
    smooth = np.einsum("qa,maij->mqij", body.L, S[body.T[:, :4]])
    num = np.einsum("mq,mqij->", body.w, (smooth - sq) ** 2)
    den = np.einsum("mq,mqij->", body.w, sq ** 2)
    jump = float(np.sqrt(num / den)) if den > 0 else 0.0
    if jump > max_stress_jump:
        spot = [c.spot(u) for c in touch if c.Ppn.any()]
        raise ValueError(f"the mesh is too coarse: the stress jumps by {100 * jump:.0f} % between elements (limit {100 * max_stress_jump:.0f} %)"
                         + (f"; a contact shape touches it only at a point near ({', '.join(f'{v:.3g}' for v in spot[0])}) mm: refine there" if spot else ""))
    dev = S - np.trace(S, axis1=1, axis2=2)[:, None, None] / 3 * np.eye(3)
    ratio = dq * body.w
    ng = body.n_given                                          # the nodes of the given mesh; added centres stay inside
    return {"nodes_mm": x[:ng], "surface": (x[:ng], body.F), "displacement_mm": u[:ng],
            "stress_mpa": S[:ng], "von_mises_mpa": np.sqrt(1.5 * np.einsum("nij,nij->n", dev, dev))[:ng],
            "pressure_mpa": -np.trace(S, axis1=1, axis2=2)[:ng] / 3,
            "reactions_n": reactions, "force_imbalance_n": float(np.linalg.norm(fr.sum(axis=0))),
            "torque_imbalance_nmm": float(np.linalg.norm(np.cross(x, fr).sum(axis=0))),
            "stress_jump": jump, "volume_ratio": (float(dq.min()), float(ratio.sum() / body.volume), float(dq.max())),
            "energy_nmm": body.strain_energy(z), "newton_iterations": iters, "load_steps": nstep,
            "contacts": [c.report(u, 1.0) for c in touch], "history": way.history,
            "stable": neg == 0, "material": material,
            "volume_mm3": body.volume, "mean_displacement_mm": np.einsum("mq,qa,mai->i", body.w, body.N, u[body.T]) / body.volume,
            "nodes10_mm": x, "nodes10_rest_mm": body.X, "tets10": body.T, "pressure_unknown_mpa": z[3 * body.n:]}


def _check_gravity_unit(g):
    """Refuse only the earth's own value in m/s2; other small accelerations (a drop tower, a slow lift) are computed as given."""
    size = float(np.linalg.norm(g))
    if 9.7 <= size <= 9.9:
        raise ValueError(f"gravity_mm_s2 of {size:g} mm/s2 is the value of the earth in m/s2; 9.81 m/s2 = 9810 mm/s2")


def _check_held(body, held):
    """How the body can still move or turn as a whole; empty when it cannot."""
    X = body.X - body.X.mean(axis=0)
    X = X / np.abs(X).max()
    B = np.zeros((body.n, 3, 6))
    B[:, range(3), range(3)] = 1
    for a in range(3):
        B[:, :, 3 + a] = np.cross(np.eye(3)[a], X)
    B = B.reshape(-1, 6)[held[:3 * body.n]]
    _, s, Vt = np.linalg.svd(B, full_matrices=False) if len(B) >= 6 else (None, np.zeros(1), np.eye(6))
    if s[-1] < 1e-7 * max(np.sqrt(len(B)), 1.0):
        v = np.abs(Vt[-1])
        name = ("slide in x", "slide in y", "slide in z", "turn about x", "turn about y", "turn about z")[int(v.argmax())]
        return name
    return ""


def _slender(body) -> str:
    s = np.sort(np.linalg.eigvalsh(np.cov(body.X.T)))
    ratio = np.sqrt(s[2] / max(s[1], 1e-300))
    return f". The body is about {ratio:.0f} times longer than thick: use a rod model for strings and cables" if ratio > 30 else ""


class _Way:
    """Everything that is applied, as a function of the time 0 to 1."""

    def __init__(self, val, ramps, parts, touch, loose, body):
        self.val, self.ramps, self.parts, self.touch, self.loose = val, ramps, parts, touch, loose
        rr = [tuple(r) for r in np.unique(ramps[val != 0], axis=0)] + [r for _, r in parts] + [r for c in touch for _, r in c.shape.moves]
        self.stops = sorted({1.0} | {float(v) for r in rr for v in r if v > 0})
        self.zero = np.zeros(body.nd)
        mass = np.bincount(body.dof_u.ravel(), np.repeat(np.einsum("mq,qa->ma", body.w, np.abs(body.N)), 3, axis=1).ravel(), body.nd)
        self.drag0 = mass / mass.sum() * 3 * 1e-2 * body.mat["shear_mpa"] * body.volume ** (1 / 3)       # N/mm, summed over the body
        self.drag = 1.0 if loose else 0.0
        self.n, self.X, self.given, self.history = body.n, body.X, body.n_given, []

    def note(self, t, z):
        rows = []
        for c in self.touch:
            r = c.report(z[:3 * self.n].reshape(-1, 3), t)
            rows.append({k: r[k] for k in ("force_n", "normal_n", "area_mm2", "max_pressure_mpa", "stick_share", "point_n")})
        self.history.append({"time": t, "contacts": rows, "nodes_mm": (self.X + z[:3 * self.n].reshape(-1, 3))[:self.given],
                             "nodes10_mm": self.X + z[:3 * self.n].reshape(-1, 3)})

    def force(self, t):
        return sum((_amount(r, t) * v for v, r in self.parts), self.zero)

    def target(self, t):
        a, b = self.ramps[:, 0], self.ramps[:, 1]
        return self.val * np.clip((t - a) / (b - a), 0, 1)


def _passed(touch, u0, u1, t0, t1) -> bool:
    """A shape that touches nothing at the end of a step but overlapped the body on the way there."""
    for c in touch:
        if c.pn.any() or c.Ppn.any() or not np.any(c.shape.offset(t1) - c.shape.offset(t0)):
            continue
        for s in np.linspace(0, 1, 9)[1:-1]:
            u, t = u0 + s * (u1 - u0), t0 + s * (t1 - t0)
            if (c.deepest(u, t)[0] < -1e-2 * c.hf).any() or c.swallowed(u, t):
                return True
    return False


def _march(body, sol, way, held, free, steps, tol):
    z = np.zeros(body.nd)
    linear = body.mat["kind"] == "linear"
    if steps < 1:
        raise ValueError("steps must be at least 1")
    t, dt, total, count, why, past = 0.0, 1.0 if linear else 1.0 / steps, 0, 0, "", None

    def step(t1, guess=None):
        """Where points held the body so far, let the nodes try first: once a patch is large enough, their force is the better one."""
        if not any(len(c.Pf) for c in way.touch):
            return solve(t1, guess)
        old = [c.save() for c in way.touch]
        had = [c.let_go() for c in way.touch]
        try:
            z1, it = solve(t1, guess, False)
            if all(c.pn.any() for c, h in zip(way.touch, had) if h):
                return z1, it
        except _NoStep:
            pass
        for c, o in zip(way.touch, old):
            c.restore(o)
        return solve(t1, guess)

    def solve(t1, guess, points=True):
        u = z[:3 * body.n].reshape(-1, 3)
        old = [c.save() for c in way.touch]
        for c in way.touch:
            c.begin(u, t)
        z1, it = z if guess is None else guess, 0
        try:
            if not way.touch:
                return _newton(body, sol, z, z, t1, way, held, free, tol)
            end = 1e-6 if t1 >= 1 else 1e-4                # share of the contact force that may still change
            fine = 1e-3
            seen, last = 0, -1
            for k in range(120):                           # multipliers of the contact, until they stop changing
                z1, i = _newton(body, sol, z1, z, t1, way, held, free, fine)
                it += i
                ch, size = np.sum([c.augment() for c in way.touch], axis=0)
                share = ch / max(size, 1e-9 * body.mat["shear_mpa"] * body.volume ** (2 / 3))
                if any(len(c.Pf) for c in way.touch):
                    end = 1e-4                             # points beside each other pass their force on slowly; the sum is settled
                if share <= end and fine <= 0.1 * end:
                    u1 = z1[:3 * body.n].reshape(-1, 3)
                    found = [c.missed(u1, t1, seen) for c in way.touch]          # smaller than a triangle, or on an edge or a corner
                    if "inside" in found or ("more" not in found and _passed(way.touch, u, u1, t, t1)):
                        raise _NoStep("a contact shape goes into or through the body without touching its outside; does it start inside?")
                    if "more" not in found:
                        return z1, it
                    if not points:
                        raise _NoStep("the nodes alone do not carry the contact")
                    seen += 1
                    if seen > 15:
                        raise _NoStep("a contact shape stays inside the body")
                    fine, last = 1e-3, k
                    continue
                if k - last >= 25:
                    break
                fine = min(fine, max(0.01 * share, max(tol, 0.01 * end)))      # solve only as well as the multipliers are known
            raise _NoStep("the contact does not settle")
        except _NoStep:
            for c, o in zip(way.touch, old):
                c.restore(o)
            raise

    while t < 1.0 - 1e-12:
        t1 = min(min(v for v in way.stops if v > t + 1e-12), t + dt)
        guess = None
        if way.touch and past is not None and past[2] == max([v for v in way.stops if v <= t + 1e-12], default=0.0):
            guess = z + (z - past[0]) * (t1 - t) / (t - past[1])      # go on as in the step before, while the same ramps run
            if body.evaluate(guess, False)[0] is None:
                guess = None
        try:
            try:
                z1, it = step(t1, guess)
            except _NoStep:
                if guess is None:
                    raise
                z1, it = step(t1)
        except _NoStep as e:
            why = str(e)
            dt = 0.5 * min(dt, t1 - t)
            if linear or dt < 1.0 / 512 or count > 400:
                raise ValueError(f"no equilibrium found beyond {100 * t:.1f} % of the load: {why}{_slender(body)}"
                                 + (". Only contacts hold the body: it may be slipping or rolling out of them" if way.loose else "")) from None
            continue
        past = (z, t, max([v for v in way.stops if v <= t + 1e-12], default=0.0))
        z, t = z1, t1
        way.note(t, z)
        if way.watch is not None:
            way.watch(way.history[-1])                     # may raise: the rest is not worth solving
        total += it
        count += 1
        if it <= (15 if way.touch else 5):
            dt = min(1.5 * dt, 1.0)
    if way.loose:                                          # take the drag away: the contacts alone must hold the body
        size = body.volume ** (1 / 3)
        for f in (0.01, 0.0):
            way.drag = f
            before = z
            try:
                z, it = step(1.0)
            except _NoStep:
                raise ValueError("the contacts do not hold the body: it slips, rolls or falls out of them (or it touches nothing)") from None
            total += it
            if np.abs(z - before)[:3 * body.n].max() > 0.2 * size:
                raise ValueError("the contacts do not hold the body: it slips, rolls or falls out of them")
    return z, total, count


def _newton(body, sol, z0, zs, t, way, held, free, tol):
    """Newton's method at the time ``t`` from ``z0``; ``zs`` is where the load step started."""
    z = z0.copy()
    fext = way.force(t)
    first = np.where(held, way.target(t) - z0, 0.0)
    nu3 = 3 * body.n
    drag = way.drag * way.drag0 if way.loose else None

    def everything(z, matrix=True):
        R, data, jmin = body.evaluate(z, matrix)
        if R is None:
            return None, None, 0.0
        A = body.matrix(data) if matrix else None
        big = 0.0
        for c in way.touch:
            f, K = c.evaluate(z[:nu3].reshape(-1, 3), t, matrix)
            R[:nu3] -= f
            big += np.linalg.norm(f)
            if matrix:
                import scipy.sparse as sp
                A = A + sp.csr_matrix((K.data, K.indices, np.r_[K.indptr, np.full(body.nd - nu3, K.indptr[-1])]), shape=A.shape)
        if drag is not None:
            R = R + drag * (z - zs)
            if matrix:
                import scipy.sparse as sp
                A = A + sp.diags(drag)
        return R, A, big

    R, A, big = everything(z)
    mu, size = body.mat["shear_mpa"], body.volume ** (1 / 3)
    floor = 1e-11 * mu * size ** 2 if not way.touch else 1e-9 * mu * size ** 2

    def norm(r):                                        # forces in N; volume errors in mm3 scaled to a force
        return np.sqrt((r[:nu3][free[:nu3]] ** 2).sum() + (mu / size * r[nu3:]) @ (mu / size * r[nu3:]))

    ref = max(np.linalg.norm(fext), floor)
    last = np.inf
    if way.touch and not np.any(first) and norm(R - fext) <= tol * max(ref, big):
        sol.load(A)
        return z, 0
    for it in range(1, 41 if way.touch else 31):
        sol.load(A)
        if it == 1 and np.any(first):                   # predictor: the prescribed movement with the current stiffness
            d = sol.solve(np.where(free, fext - R - A @ first, 0.0)) + first
        else:
            d = sol.solve(np.where(free, fext - R, 0.0), 1e-3 if way.touch else 1e-10)
        if way.touch and not (it == 1 and np.any(first)):
            z, R, A, big = _contact_search(everything, z, d, R, A, fext, free, nu3, 0.25 * size)
            r = norm(R - fext)
            if r <= tol * max(ref, big, np.linalg.norm(R[:nu3][held[:nu3]])):
                sol.load(A)
                return z, it
            continue
        s = 1.0
        while True:
            z1 = z + s * d
            R1, A1, big = everything(z1)
            ok = R1 is not None
            if ok:
                r = norm(R1 - fext)
                ref1 = max(ref, big, np.linalg.norm(R1[:nu3][held[:nu3]]), 1e-14 * mu * size ** 2 / tol)     # a tiny load: down to the rounding
                if it == 1 or r < (1 - 1e-4 * s) * last or r <= tol * ref1:
                    break
            if it == 1 and np.any(first):
                raise _NoStep("an element would fold in this step" if not ok else "no descent")
            s *= 0.5
            if s < 1 / 64:
                raise _NoStep("an element would fold" if not ok else "Newton's method stops making progress")
        z, R, A, last = z1, R1, A1, r
        ref1 = max(ref, big, np.linalg.norm(R[:nu3][held[:nu3]]))
        if not way.touch:
            ref = ref1
        if r <= max(tol * ref1, 1e-14 * mu * size ** 2):
            sol.load(A)
            return z, it
    raise _NoStep(f"Newton's method did not converge in {it} iterations")


def _contact_search(everything, z, d, R, A, fext, free, nu3, longest):
    """Go along ``d`` to where the forces no longer push further (Crisfield's orthogonality search): safe when nodes touch or let go."""
    f = free[:nu3]
    du = d[:nu3][f]

    def push(R):
        return float(du @ (fext - R)[:nu3][f])

    g0 = push(R)
    hi = min(1.0, longest / max(np.abs(d[:nu3]).max(), 1e-300))
    lo, glo, s, best = 0.0, g0, hi, None
    for _ in range(12):
        R1, A1, big = everything(z + s * d, False)
        if R1 is None:
            hi, s = s, 0.5 * (lo + s)
            continue
        g = push(R1)
        best = z + s * d
        if g0 <= 0 or abs(g) <= 0.5 * abs(g0) or (g > 0 and s >= hi):
            break
        if g > 0:
            lo, glo = s, g
            s = 0.5 * (lo + hi)
        else:
            hi = s
            s = lo + (s - lo) * min(max(glo / (glo - g), 0.1), 0.9)
    if best is None:
        raise _NoStep("an element would fold")
    return (best,) + everything(best)
