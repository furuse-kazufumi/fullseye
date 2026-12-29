"""Inscribed disks of polygonal sections. / 多角形断面の内接円。"""
from __future__ import annotations

import math
from contextvars import ContextVar
from functools import wraps
from time import monotonic

import numpy as np

_EPS = 64 * np.finfo(float).eps
_DEADLINE = ContextVar("section_deadline", default=math.inf)


class _WorkLimit(TimeoutError):
    """Internal deadline signal. / 内部の時間切れ通知。"""


def _check_budget(reason=None):
    if reason is not None or monotonic() >= _DEADLINE.get():
        raise _WorkLimit(reason or "geometry search ran out of time")


def _bounded_section(measure):
    """Keep one deadline through all stages of a call. / 一回の呼び出しの全工程で期限を共有する。"""
    @wraps(measure)
    def run(*args, **kwargs):
        # 数値処理の一区間を終える余裕を残す / Leave time to finish the current numerical batch.
        token = _DEADLINE.set(monotonic()+4.5)
        try:
            result = measure(*args, **kwargs)
            _check_budget()
            return result
        except _WorkLimit as exc:
            raise ValueError(f"{measure.__name__}: {exc}. The work limit is 5 s per section. "
                             "Reduce outline samples or split the section") from None
        finally:
            _DEADLINE.reset(token)

    return run


def _norm(v):
    return np.hypot(v[..., 0], v[..., 1])


def _left(v):
    return np.stack([-v[..., 1], v[..., 0]], axis=-1)


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _clip(lo, hi, slope, intercept):
    """Intersect with slope*x + intercept >= 0. / 一次不等式で区間を切る。"""
    parallel = np.abs(slope) <= _EPS
    root = -intercept / np.where(parallel, 1., slope)
    return (np.where(slope > _EPS, np.maximum(lo, root), lo),
            np.where(parallel & (intercept < -_EPS), -np.inf,
                     np.where(slope < -_EPS, np.minimum(hi, root), hi)))


def _roots(a, b, c):
    discr = b*b - 4*a*c
    q = -.5*(b + np.copysign(np.sqrt(np.maximum(0., discr)), b))
    with np.errstate(divide="ignore", invalid="ignore"):
        x = np.where(a != 0., q/a, -c/b)
        y = np.where((a != 0.) & (q != 0.), c/q, x)
    valid = ((a != 0.) & (discr >= 0.)) | ((a == 0.) & (b != 0.))
    return np.where(valid, np.minimum(x, y), np.inf), np.where(valid, np.maximum(x, y), np.inf)


def _free(lo, hi, domains, polys, slack):
    """Subtract all intervals where a competing site wins. / 他の接点の方が近い区間を引く。"""
    start = np.maximum(lo, domains[:, 0])
    stop = np.minimum(hi, domains[:, 1])
    use = start <= stop
    l, h = start[use], stop[use]
    a, b, c = polys[use].T
    c = c + slack
    r0, r1 = _roots(a, b, c)
    cuts = np.stack([l, np.clip(r0, l, h), np.clip(r1, l, h), h], axis=1)
    mid = (cuts[:, :-1] + cuts[:, 1:])/2
    bad = ((a[:, None]*mid + b[:, None])*mid + c[:, None] < 0) & (cuts[:, :-1] < cuts[:, 1:])
    l, h = cuts[:, :-1][bad], cuts[:, 1:][bad]
    order = l.argsort()
    start = np.maximum.accumulate(np.r_[lo, h[order]])
    stop = np.r_[l[order], hi]
    live = start <= stop + _EPS
    return start[live], np.maximum(start[live], stop[live])


class _Disks:
    def __init__(self, rings, angle):
        self.a = np.concatenate(rings)
        self.edge = np.concatenate([np.roll(r, -1, axis=0)-r for r in rings])
        self.length = _norm(self.edge)
        self.u = self.edge/self.length[:, None]
        self.n = _left(self.u)
        self.cos = math.cos(angle)
        self.sine = math.sin(angle/2)
        # 反射頂点のみが正の半径をもつ円に接する / Only reflex vertices can support a positive disk.
        prev = np.concatenate([np.roll(np.arange(len(r)), 1)-np.arange(len(r)) for r in rings])
        self.prev = prev + np.arange(len(self.a))
        self.reflex = np.flatnonzero(_cross(self.u[self.prev], self.u) < -_EPS)
        self.best = [(math.inf, None), (-math.inf, None)]
        self.tested = self.accepted = 0

    def record(self, radius, centre, p, q, *, check=True):
        self.tested += 1
        if radius <= _EPS:
            return
        improves = radius < self.best[0][0] or radius > self.best[1][0]
        if improves and check:
            x = centre-self.a
            s = np.clip(np.sum(x*self.u, axis=1), 0, self.length)
            if np.min(_norm(x-s[:, None]*self.u)) < radius-32*_EPS:
                return
        self.accepted += 1
        if radius < self.best[0][0]:
            self.best[0] = radius, (centre, p, q)
        if radius > self.best[1][0]:
            self.best[1] = radius, (centre, p, q)

    def convex(self):
        """Vertices of the lifted inward half planes via their polar hull. / 半平面を持ち上げ、双対凸包の頂点を求める。"""
        from scipy.spatial import ConvexHull, QhullError

        a, n = self.a, self.n
        pivot = a.mean(axis=0)
        distance = np.sum((pivot-a)*n, axis=1)
        radius = float(distance.min()/2)
        if radius <= _EPS:
            return False
        dual = np.column_stack([-n, np.ones(len(a))])/(distance-radius)[:, None]
        try:
            hull = ConvexHull(np.vstack([dual, [0., 0., -1/radius]]))
        except QhullError:
            return False
        vertices = hull.equations[:, :3]/-hull.equations[:, 3, None] + [0, 0, radius]
        for i in (np.argmin, np.argmax):
            # 三角形分割で分かれた同時接触も結合する / Join coincident facets from a multiple contact.
            live = np.flatnonzero(vertices[:, 2] > _EPS)
            while len(live):
                _check_budget()
                idx = live[i(vertices[live, 2])]
                same = np.max(np.abs(vertices[live] - vertices[idx]), axis=1) <= 16*_EPS
                contacts = np.unique(hull.simplices[live[same]])
                contacts = contacts[contacts < len(a)]
                pair = _opposing(n[contacts], self.cos)
                if pair is not None:
                    c = pivot + vertices[idx, :2]
                    r = float(vertices[idx, 2])
                    j, k = contacts[list(pair)]
                    self.record(r, c, c-r*n[j], c-r*n[k])
                    break
                live = live[~same]
        return bool(self.accepted)

    def edge_disks(self, i):
        # p(t) = a + t*edge. r(t) is linear for an edge and quadratic for a vertex.
        # p(t) = a + t*edge。r(t) は接する辺に対して一次、頂点に対して二次。
        a, n, v = self.a[i], self.n[i], self.edge[i]
        d = a-self.a
        den = 1 - self.n @ n
        edges = np.flatnonzero(den > _EPS)
        slope = (self.n[edges] @ v)/den[edges]
        base = np.sum(self.n[edges]*d[edges], axis=1)/den[edges]
        foot_d = self.u[edges] @ n
        foot_s = self.u[edges] @ v + slope*foot_d
        foot_b = np.sum(self.u[edges]*d[edges], axis=1) + base*foot_d
        l, h = _clip(0., 1., slope, base)
        l, h = _clip(l, h, foot_s, foot_b)
        l, h = _clip(l, h, -foot_s, self.length[edges]-foot_b)
        live = l <= h + _EPS
        l, h, slope, base, edges = l[live], np.maximum(l[live], h[live]), slope[live], base[live], edges[live]
        upper = np.min(np.where((l <= _EPS) & (h >= 1-_EPS), base+np.maximum(0., slope), np.inf), initial=np.inf)
        live = base+slope*np.where(slope >= 0, l, h) <= upper+_EPS
        l, h, slope, base, edges = l[live], h[live], slope[live], base[live], edges[live]
        vertex = self.reflex
        y = -d[vertex] @ n
        vertex = vertex[(y > _EPS) & (y <= 2*upper+_EPS)]
        y = -d[vertex] @ n
        x = -d[vertex] @ self.u[i]
        length = self.length[i]
        near = np.clip(x, 0, length)
        live = ((x-near)**2+y*y)/(2*y) <= upper+_EPS
        x, y, vertex = x[live], y[live], vertex[live]
        coeff = np.column_stack([np.r_[np.zeros(len(edges)), length*length/(2*y)],
                                 np.r_[slope, -length*x/y], np.r_[base, (x*x+y*y)/(2*y)]])
        domains = np.column_stack([np.r_[l, np.zeros(len(vertex))], np.r_[h, np.ones(len(vertex))]])
        # Opposition at a vertex is (x - t*length)^2 <= (y*cot(angle/2))^2.
        # 頂点での対向条件は上の二次不等式。
        span = y * math.sqrt(max(0., 1-self.sine**2))/self.sine
        allowed = np.r_[den[edges] >= 1-self.cos-_EPS, (x+span >= -_EPS) & (x-span <= length+_EPS)]
        for k in np.flatnonzero(allowed):
            _check_budget()
            l, h = domains[k]
            j = k-len(edges)
            if j >= 0:
                l, h = max(l, (x[j]-span[j])/length), min(h, (x[j]+span[j])/length)
            aa, bb, cc = coeff[k]
            start, stop = _free(l, h, domains, coeff-coeff[k], _EPS)
            ts = np.r_[start, stop]
            if aa and len(start):
                ts = np.r_[ts, np.clip(-bb/(2*aa), start, stop)]
            if len(ts):
                radii = (aa*ts+bb)*ts+cc if j < 0 else ((x[j]-length*ts)**2+y[j]**2)/(2*y[j])
                indices = np.argsort(radii)
                for order, sign in ((indices, 1), (indices[::-1], -1)):
                    for m in order:
                        r = float(radii[m])
                        best = self.best[0 if sign > 0 else 1][0]
                        if sign*r >= sign*best:
                            break
                        p = a+ts[m]*v
                        c = p+r*n
                        q = c-r*self.n[edges[k]] if j < 0 else self.a[vertex[j]]
                        self.record(r, c, p, q)
                        if self.best[0 if sign > 0 else 1][0] == r:
                            break

    def vertex_disks(self):
        # 二頂点の垂直二等分線上で距離²の不等式を解く / Solve squared-distance inequalities on the bisector.
        a, u, n = self.a, self.u, self.n
        domain = np.broadcast_to([-np.inf, np.inf], (len(a), 2))
        cot = math.sqrt(max(0., 1-self.sine**2))/self.sine
        for l, i in enumerate(self.reflex):
            _check_budget()
            others = self.reflex[l+1:]
            v = a[others]-a[i]
            half = _norm(v)/2
            axis = _left(v)/(2*half[:, None])
            mid = a[i]+v/2
            lo, hi = -half*cot, half*cot
            for end in (np.full(len(others), i), others):
                for side, sign in ((u[self.prev[end]], 1), (u[end], -1)):
                    lo, hi = _clip(lo, hi, sign*np.sum(axis*side, axis=1),
                                   sign*np.sum((mid-a[end])*side, axis=1))
            for k in np.flatnonzero(lo <= hi + _EPS):
                _check_budget()
                m, e, w = mid[k], axis[k], half[k]
                delta = m-a
                foot_b, foot_s = np.sum(delta*u, axis=1), u @ e
                start, stop = _clip(lo[k], hi[k], foot_s, foot_b)
                start, stop = _clip(start, stop, -foot_s, self.length-foot_b)
                normal_b, normal_s = np.sum(delta*n, axis=1), n @ e
                polys = np.vstack([np.column_stack([np.zeros(len(a)), 2*(delta @ e), np.sum(delta*delta, axis=1)-w*w]),
                                   np.column_stack([normal_s**2-1, 2*normal_b*normal_s, normal_b**2-w*w])])
                polys[[i, others[k]]] = 0.
                domains = np.vstack([domain, np.column_stack([start, stop])])
                first, last = _free(lo[k], max(lo[k], hi[k]), domains, polys, _EPS*w)
                if len(first):
                    near = np.clip(0, first, last)
                    far = np.where(np.abs(first) > np.abs(last), first, last)
                    for t in (near[np.argmin(np.abs(near))], far[np.argmax(np.abs(far))]):
                        self.record(math.hypot(w, t), m+t*e, a[i], a[others[k]])


def _opposing(normals, limit):
    """Find the two directions furthest apart. / 最も離れた二方向を求める。"""
    if len(normals) < 2:
        return None
    angles = np.mod(np.arctan2(normals[:, 1], normals[:, 0]), 2*math.pi)
    order = angles.argsort()
    x = angles[order]
    k = np.searchsorted(x, (x+math.pi) % (2*math.pi))
    j = np.tile(order, 2)
    k = order[np.r_[k % len(x), (k-1) % len(x)]]
    products = np.sum(normals[j]*normals[k], axis=1)
    i = int(products.argmin())
    return (j[i], k[i]) if products[i] <= limit + _EPS else None


def _circle_centre(polygon):
    origin = polygon.mean(axis=0)
    p = polygon-origin
    return origin + np.linalg.lstsq(np.column_stack([2*p, np.ones(len(p))]), _norm(p)**2, rcond=None)[0][:2]


def _annulus(disks, outer, centre, inner, outermost, outer_only, hole):
    """Exact minimum gap and bounded maximum for circular tubes. / 円管の最小隙間と最大円の上下界。"""
    count = len(outer)
    n, u = disks.n, disks.u
    hole_n = -n[count:]
    if np.any(_cross(u[count:], np.roll(u[count:], 1, axis=0)) < -_EPS):
        return None
    hole_c = _circle_centre(hole)
    hole_inner = float(np.min(np.sum((hole_c-hole)*hole_n, axis=1)))
    hole_outer = float(_norm(hole-hole_c).max())
    eccentricity = float(_norm(centre-hole_c))
    high = (outermost-hole_inner+eccentricity)/2
    low = (inner-hole_outer+eccentricity)/2
    if hole_inner <= 0 or high >= outer_only or high-low > 5e-7:
        return None

    # 最小隙間は各外側辺の半平面と内側の支持点で求める。
    # The minimum gap uses each outer half plane and its support point on the hole.
    direction = np.arctan2(-hole_n[:, 1], -hole_n[:, 0])
    order = direction.argsort()
    query = np.arctan2(-n[:count, 1], -n[:count, 0])
    closest = np.roll(hole, -1, axis=0)[order[np.searchsorted(direction[order], query) % len(order)]]
    gaps = np.sum((closest-outer)*n[:count], axis=1)
    j = int(gaps.argmin())
    r = float(gaps[j]/2)
    if r <= _EPS:
        return None
    q = closest[j]
    c = q-r*n[j]

    # 最も広い側で接触半径の等式を解き、全域の上界と照合する。
    # Match the two distances on the wide side and bound it against every possible disk.
    axis = (centre-hole_c)/eccentricity if eccentricity > _EPS else -n[j]
    a = max(0., hole_outer-eccentricity)
    b = outermost
    for _ in range(40):
        middle = (a+b)/2
        p = centre+middle*axis
        outer_d = np.sum((p-outer)*n[:count], axis=1)
        k = int(outer_d.argmin())
        v = p-hole
        foot = np.clip(np.sum(v*u[count:], axis=1), 0., disks.length[count:])
        inner_d = _norm(v-foot[:, None]*u[count:])
        m = int(inner_d.argmin())
        if outer_d[k] > inner_d[m]:
            a = middle
        else:
            b = middle
    radius = float(min(outer_d[k], inner_d[m]))
    contact = hole[m]+foot[m]*u[count+m]
    if (radius <= _EPS or high-radius > 5e-7 or
            np.dot(p-contact, n[k]) > radius*(disks.cos+_EPS)):
        return None
    disks.record(r, c, q, q-2*r*n[j])
    disks.record(radius, p, p-radius*n[k], contact)
    return 0., 2*max(0., high-radius)


def _dense_round(disks, rings):
    """Bound all opposing disks between concentric enclosures. / 同心円の上下界で全対向円を囲む。"""
    a, n = disks.a, disks.n
    if len(rings) > 2 or len(a) < 1024:
        return None
    outer = rings[0]
    count = len(outer)
    if np.any(_cross(np.roll(disks.u[:count], 1, axis=0), disks.u[:count]) < -_EPS):
        return None
    c = _circle_centre(outer)
    distance = np.sum((c-outer)*n[:count], axis=1)
    inner = float(distance.min())
    outermost = float(_norm(outer-c).max())
    factor = 2*math.sin(math.asin(disks.sine)/2)**2
    # (R_in-r) <= cos(angle/2)*(R_out-r) for two outer contacts.
    # 外側二接触の半径 r は上の不等式を満たす。
    low = outermost - (outermost-inner)/factor
    if low <= 0 or outermost-low > 5e-7:
        return None
    if len(rings) == 2:
        return _annulus(disks, outer, c, inner, outermost, low, rings[1])
    else:
        contacts = np.flatnonzero(distance <= inner+16*_EPS)
        pair = _opposing(n[contacts], disks.cos)
        if pair is None:
            from scipy.optimize import linprog

            # 近傍制約だけで候補を作り、全制約で照合 / Solve a small LP and check every omitted constraint.
            live = np.linspace(0, count, num=16, endpoint=False, dtype=int)
            matrix = np.column_stack([-n, np.ones(count)])
            spread = max(outermost-inner, _EPS)
            for _ in range(32):
                _check_budget()
                fit = linprog([0, 0, -1], A_ub=matrix[live], b_ub=(distance[live]-inner)/spread,
                              bounds=[(None, None)]*3, method="highs-ds",
                              options={"primal_feasibility_tolerance": 1e-10, "dual_feasibility_tolerance": 1e-10})
                if not fit.success:
                    return None
                offset = spread*fit.x[:2]
                residual = distance + n @ offset
                r = float(residual.min())
                contacts = np.flatnonzero(residual <= r+2e-12)
                pair = _opposing(n[contacts], disks.cos)
                if pair is not None:
                    c = c + offset
                    inner = r
                    break
                worst = np.argpartition(residual, 15)[:16]
                new = np.union1d(live, worst)
                if len(live) == len(new):
                    return None
                live = new
            else:
                return None
        j, k = contacts[list(pair)]
        disks.record(inner, c, c-inner*n[j], c-inner*n[k])
        return 2*(inner-low), 2*(outermost-inner)

def _extrema(rings, angle):
    """Return diameter extrema with contacts and numerical bounds. / 接点付きの最小・最大直径と数値幅。"""
    disks = _Disks(rings, angle)
    if len(rings) == 1 and not len(disks.reflex) and _opposing(disks.n, disks.cos) is None:
        return disks.best, (0., 0.), 0, 0
    bounds = _dense_round(disks, rings)
    if bounds is None:
        bounds = (0., 0.)
        convex = len(rings) == 1 and not len(disks.reflex)
        if convex and len(disks.a) > 4096:
            _check_budget("too many faces for the convex disk search")
        if not convex or not disks.convex():
            if len(disks.a) > 1024:
                _check_budget("too many edges for the general disk search")
            for i in range(len(disks.a)):
                _check_budget()
                disks.edge_disks(i)
            disks.vertex_disks()
    return [(2*r, witness) for r, witness in disks.best], bounds, disks.tested, disks.accepted
