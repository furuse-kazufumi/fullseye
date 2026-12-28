"""Shared parts of the CAD-stress trial (step 1): outlines, reference solutions, stress read-outs, peak memory.  mm, N, MPa."""
import ctypes
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import softbody as S                                   # noqa: E402
import softmesh as M                                   # noqa: E402

OUT = Path(os.environ.get("CAD_STRESS_OUT", "out/cad_stress"))          # results
DATA = Path(os.environ.get("CAD_STRESS_DATA", "out/cad_stress_data"))   # downloaded measurements


def peak_mb():
    """Largest memory this process has used so far (Windows), MB."""
    class C(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32)] + [(f"a{i}", ctypes.c_size_t) for i in range(8)]
    c = C()
    c.cb = ctypes.sizeof(c)
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.K32GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), c.cb)
    return c.a0 / 1e6


def tube(inner, outer, z0, z1, closed=False):
    """Closed surface between two matching curves (n,2) from z0 to z1; ``closed`` for full rings, else a sector with end faces."""
    n = len(inner)
    P = np.vstack([np.column_stack([c, np.full(n, z)]) for z in (z0, z1) for c in (inner, outer)])
    a, b, c, d = (np.arange(n) + k * n for k in range(4))        # inner/outer at z0, inner/outer at z1
    F = []

    def quad(p, q, r, s):
        F.extend([(p, q, r), (p, r, s)])
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        quad(a[i], a[j], b[j], b[i])
        quad(c[i], d[i], d[j], c[j])
        quad(a[i], c[i], c[j], a[j])
        quad(b[i], b[j], d[j], d[i])
    if not closed:
        quad(a[0], b[0], d[0], c[0])
        e = n - 1
        quad(a[e], c[e], d[e], b[e])
    F = np.array(F)
    v = np.einsum("ij,ij->i", P[F[:, 0]], np.cross(P[F[:, 1]], P[F[:, 2]])).sum()
    return P, (F if v > 0 else F[:, ::-1])


def rect_path(a, W2, L2, full=False, n=48):
    """Circle of radius a and the matching points on the rectangle |x|<=L2, |y|<=W2 (its corners are kept)."""
    c = np.arctan2(W2, L2)
    if full:
        t = np.unique(np.concatenate([np.linspace(0, 2 * np.pi, 4 * n, endpoint=False), [c, np.pi - c, np.pi + c, 2 * np.pi - c]]))
    else:
        t = np.unique(np.concatenate([np.linspace(0, np.pi / 2, n + 1), [c]]))
    keep = np.r_[True, np.diff(t) > 1e-3]
    keep[np.isclose(t[:, None], [c, np.pi - c, np.pi + c, 2 * np.pi - c]).any(1)] = True
    t = t[keep]
    d = np.column_stack([np.cos(t), np.sin(t)])
    d[np.abs(d) < 1e-15] = 0
    r = np.minimum(L2 / np.maximum(np.abs(d[:, 0]), 1e-300), W2 / np.maximum(np.abs(d[:, 1]), 1e-300))
    return a * d, r[:, None] * d


class HoleSeries:
    """Plane-stress plate |x|<=L2, |y|<=W2 with a circular hole, pulled by ``s`` along x: complex series, traction-free hole exact,
    outer edges by least squares (the way of Howland 1930, for a plate of finite length)."""

    def __init__(self, a, W2, L2, s, E, nu, N=40):
        self.a, self.s, self.E, self.nu = a, s, E, nu
        self.n = np.arange(-(2 * N - 1), 2 * N, 2)
        R = np.hypot(W2, L2) / a
        self.scale = R ** -(np.abs(self.n).astype(float) - 1)
        t = (np.cos(np.linspace(np.pi, 0, 400)) + 1) / 2
        z = np.r_[L2 + 1j * W2 * t, L2 * t + 1j * W2] / a
        side = np.r_[np.ones(400, bool), np.zeros(400, bool)]
        sx, sy, sxy = self._basis(z)
        A = np.vstack([np.where(side[:, None], sx, sy), sxy])
        b = np.r_[np.where(side, s, 0.0), np.zeros(800)]
        self.c = np.linalg.lstsq(A, b, rcond=1e-13)[0]
        self.edge_residual = float(np.abs(A @ self.c - b).max() / s)

    def _basis(self, z):
        z, n = np.asarray(z, complex).ravel()[:, None], self.n[None].astype(float)
        with np.errstate(all="ignore"):
            f1 = n * z ** (n - 1)
            f2 = n * (n - 1) * z ** (n - 2)
            psi1 = n * z ** (-n - 1) - n * (n - 2) * z ** (n - 3)      # psi = -conj(phi)(1/z) - phi'(z)/z
        t = 4 * f1.real
        q = 2 * (np.conj(z) * f2 + psi1)
        return tuple(k * self.scale for k in ((t - q.real) / 2, (t + q.real) / 2, q.imag / 2))

    def stress(self, x, y):
        z = (np.asarray(x, float) + 1j * np.asarray(y, float)) / self.a
        out = [np.empty(z.size) for _ in range(3)]
        for s in range(0, z.size, 20000):
            for o, B in zip(out, self._basis(z.ravel()[s:s + 20000])):
                o[s:s + 20000] = B @ self.c
        return tuple(o.reshape(z.shape) for o in out)

    def displacement(self, x, y):
        z = (np.asarray(x, float) + 1j * np.asarray(y, float)) / self.a
        k, mu, c = (3 - self.nu) / (1 + self.nu), self.E / (2 * (1 + self.nu)), self.c * self.scale
        phi = sum(ci * z ** float(n) for ci, n in zip(c, self.n))
        d1 = sum(ci * n * z ** float(n - 1) for ci, n in zip(c, self.n))
        psi = -sum(ci * z ** float(-n) for ci, n in zip(c, self.n)) - d1 / z
        w = self.a * (k * phi - z * np.conj(d1) - np.conj(psi)) / (2 * mu)
        return w.real, w.imag


def solve_linear(mesh, E, nu, supports, loads, jump=1.0):
    mat = S.soft_material("linear", young_mpa=E, poisson=nu, source="textbook value")
    return S.soft_equilibrium(mesh, mat, supports, loads, max_stress_jump=jump), mat


def readouts(mesh, mat, r, point, pick, plane_z=None):
    """The same stress component at a point, read in several ways.  ``pick(stress (...,3,3))`` gives the number."""
    body = S._Body(mesh, mat)
    z = np.concatenate([(r["nodes10_mm"] - r["nodes10_rest_mm"]).ravel(), r["pressure_unknown_mpa"]])
    X, T = r["nodes10_rest_mm"], r["tets10"]
    d = np.linalg.norm(X[:body.nc] - point, axis=1)
    i = int(d.argmin())
    el, loc = np.nonzero(T[:, :4] == i)
    sc = body.stress(z, np.eye(4))[0]
    sq = body.stress(z, body.L)[0]
    corner = pick(sc[el, loc])
    vol = body.w.sum(1)
    P = np.einsum("qa,mai->mqi", body.N, X[T])
    # patch: linear fit through the integration points of the elements around the node (Zienkiewicz and Zhu 1992)
    ring = el
    Q = P[ring].reshape(-1, 3) - X[i]
    h = np.abs(Q).max()
    A = np.column_stack([np.ones(len(Q)), Q / h])
    spr = np.linalg.lstsq(A, pick(sq[ring]).ravel(), rcond=None)[0][0]
    near = pick(sq[ring]).ravel()[np.linalg.norm(Q, axis=1).argmin()]
    # largest values anywhere (von Mises)
    def vm(s):
        dv = s - np.trace(s, axis1=-2, axis2=-1)[..., None, None] / 3 * np.eye(3)
        return np.sqrt(1.5 * np.einsum("...ij,...ij->...", dv, dv))
    return {"at_mm": X[i].tolist(), "node_mean": float(pick(r["stress_mpa"][i]) if i < len(r["stress_mpa"]) else np.average(corner, weights=vol[el])),
            "corner_mean": float(corner.mean()), "corner_min": float(corner.min()), "corner_max": float(corner.max()),
            "gauss_near": float(near), "patch": float(spr), "vm_node_max": float(r["von_mises_mpa"].max()),
            "vm_corner_max": float(vm(sc).max()), "vm_gauss_max": float(vm(sq).max()),
            "nodes": int(body.n), "corners": int(body.nc), "tets": int(len(T)), "stress_jump": r["stress_jump"]}
