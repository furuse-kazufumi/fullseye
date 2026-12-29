"""B-spline evaluation and error bounds for the STEP reader.
STEP リーダー用の B スプライン評価と誤差上界。
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree


def knot_vector(degree, count, multiplicities, knots):
    values = np.asarray(knots, dtype=float)
    if (type(degree) is not int or not 0 < degree < count or degree > 16
            or values.shape != (len(multiplicities),) or not np.isfinite(values).all()
            or np.any(np.diff(values) <= 0)
            or any(type(m) is not int or not 1 <= m <= degree + 1 for m in multiplicities)
            or any(m > degree for m in multiplicities[1:-1])
            or sum(multiplicities) != count + degree + 1):
        raise ValueError("B-spline degree, control points or knots are inconsistent or unsupported")
    vector = np.repeat(values, multiplicities)
    if not 0 < vector[count] - vector[degree] < np.inf:
        raise ValueError("B-spline parameter interval is empty or non-finite")
    return vector


def homogeneous(points, weights):
    points = np.asarray(points, dtype=float)
    w = np.ones(points.shape[:-1]) if weights is None else np.asarray(weights, dtype=float)
    if points.shape[-1] != 3 or not np.isfinite(points).all():
        raise ValueError("B-spline control points must be finite 3D points")
    if w.shape != points.shape[:-1] or not np.isfinite(w).all() or np.any(w <= 0):
        raise ValueError("rational B-spline weights must be finite and positive")
    w = w / w.max()
    if np.any(w < np.finfo(float).eps):
        raise ValueError("rational B-spline weights span too large a range")
    return np.concatenate((points * w[..., None], w[..., None]), axis=-1)


def _basis(t, knots, degree, count):
    # de Boor recurrence, as in Piegl and Tiller, The NURBS Book, A2.2.
    # de Boor の漸化式で非零の基底だけを求める。
    t = np.clip(t, knots[degree], knots[count])
    span = np.searchsorted(knots, t, side="right") - 1
    span[t == knots[count]] = np.searchsorted(knots, knots[count], side="left") - 1
    local = np.arange(degree + 1)
    left, right = t[:, None] - knots[span[:, None] + 1 - local], knots[span[:, None] + local] - t[:, None]
    basis = np.zeros((len(t), degree + 1))
    basis[:, 0] = 1.
    for j in range(1, degree + 1):
        saved = np.zeros(len(t))
        for r in range(j):
            ratio = basis[:, r] / (right[:, r + 1] + left[:, j - r])
            basis[:, r] = saved + right[:, r + 1] * ratio
            saved = left[:, j - r] * ratio
        basis[:, j] = saved
    return span[:, None] - degree + local, basis


def curve_values(net, knots, degree, t):
    t = np.asarray(t, dtype=float)
    rows, basis = _basis(t.ravel(), knots, degree, len(net))
    h = np.einsum("ni,nij->nj", basis, net[rows])
    return (h[:, :3] / h[:, 3:]).reshape(t.shape + (3,))


def _insert(net, knots, degree, value):
    # Boehm's knot insertion in homogeneous coordinates. / 同次座標上で Boehm のノット挿入を行う。
    k = np.searchsorted(knots, value, side="right") - 1
    right = k - np.count_nonzero(knots == value) + 1
    left = k - degree + 1
    i = np.arange(left, right)
    weight = ((value - knots[i]) / (knots[i + degree] - knots[i]))[:, None]
    q = weight * net[i] + (1 - weight) * net[i - 1]
    return np.vstack((net[:left], q, net[right - 1:])), np.insert(knots, k + 1, value)


def _bezier_segments(net, knots, degree, start, end, spend):
    stations = np.unique(np.r_[start, knots[(start < knots) & (knots < end)], end])
    for t in stations:
        spend(len(knots), "locating knots in a spline trim")
        for _ in range(degree - np.count_nonzero(knots == t)):
            spend(len(knots), "inserting knots in a spline trim")
            net, knots = _insert(net, knots, degree, t)
    spans = np.searchsorted(knots, stations[:-1], side="right") - 1
    return [(a, b, net[k - degree:k + 1]) for a, b, k in zip(stations[:-1], stations[1:], spans)]


def _halves(net):
    # de Casteljau subdivision of a Bézier segment. / de Casteljau 法で Bézier 区間を二分する。
    left, right = [net[0]], [net[-1]]
    while len(net) > 1:
        net = (net[:-1] + net[1:]) / 2
        left.append(net[0])
        right.append(net[-1])
    return np.stack(left), np.stack(right[::-1])


def _chord_bound(net):
    # Bound the numerator of C(t) - L(t) in the Bernstein basis.
    # 曲線と線形補間点の差の分子を Bernstein 基底で抑える。
    A, w = net[:, :3], net[:, 3:]
    s = np.arange(len(net) + 1)[:, None] / len(net)
    left = A - w * (A[0] / w[0])
    right = A - w * (A[-1] / w[-1])
    error = (1 - s) * np.vstack((left, [0., 0., 0.])) + s * np.vstack(([0., 0., 0.], right))
    return np.linalg.norm(error, axis=1).max() / w.min()


def curve_stations(net, knots, degree, start, end, tol, limit, spend):
    """Use a bound on paired curve/chord points in both directions. 曲線と弦の対応点は双方向の上界を与える。"""
    lo, hi = sorted((start, end))
    pending = _bezier_segments(net, knots, degree, lo, hi, spend)[::-1]
    result = [lo]
    while pending:
        a, b, control = pending.pop()
        spend(len(control), "bounding spline trim deviation")
        error = _chord_bound(control)
        if error <= tol:
            result.append(b)
            continue
        mid = a + (b - a) / 2
        if not a < mid < b or len(result) + len(pending) + 2 > limit:
            raise ValueError("B-spline trim cannot meet its chord tolerance within the point limit")
        spend(len(control) ** 2, "subdividing a spline trim")
        left, right = _halves(control)
        pending.extend(((mid, b, right), (a, mid, left)))
    if len(result) > limit:
        raise ValueError("B-spline trim has more knot spans than the point limit")
    return np.asarray(result if start < end else result[::-1])


def _derivative(data, axis):
    net, knots, degree = data
    k, p = knots[axis], degree[axis]
    if p == 0:
        return None
    ctrl = np.moveaxis(net, axis, 0)
    delta = (k[p + 1:-1] - k[1:-p - 1])[:, None, None]
    diff = p * np.diff(ctrl, axis=0)
    d = np.divide(diff, delta, out=np.zeros_like(diff), where=delta > 0)
    keys, degrees = list(knots), list(degree)
    keys[axis], degrees[axis] = k[1:-1], p - 1
    return np.moveaxis(d, 0, axis), tuple(keys), tuple(degrees)


def _tensor(data, uv, spend):
    net, (U, V), (p, q) = data
    h = np.empty((len(uv), 4))
    for start in range(0, len(uv), 2048):
        chunk = uv[start:start + 2048]
        spend(len(chunk) * ((p + 1) ** 2 + (q + 1) ** 2), "evaluating a spline face")
        i, a = _basis(chunk[:, 0], U, p, net.shape[0])
        j, b = _basis(chunk[:, 1], V, q, net.shape[1])
        h[start:start + len(chunk)] = np.einsum("ni,nj,nijd->nd", a, b, net[i[:, :, None], j[:, None, :]])
    return h


def _bounds(data):
    if data is None:
        return 0., 0.
    net = data[0]
    return np.linalg.norm(net[..., :3], axis=-1).max(), np.abs(net[..., 3]).max()


class SplineSurface:
    """An open tensor-product patch. 開いたテンソル積曲面。"""

    kind = "B_SPLINE_SURFACE_WITH_KNOTS"
    periodic_u = periodic_v = False

    def __init__(self, points, degree, knots, weights, spend):
        points = np.asarray(points)
        self.origin = points[0, 0]
        self.net = homogeneous(points - self.origin, weights)
        self.degree = degree
        self._spend = spend
        self.knots = tuple((k - k[p]) / (k[n] - k[p]) for n, p, k in zip(points.shape, degree, knots))
        # A clamped side of coincident controls maps to a single point at every free coordinate.
        # 同一座標の制御点で固定された境界は、自由な座標に関わらず一つの点へ写る。
        self.collapsed = []
        for axis, (keys, p) in enumerate(zip(self.knots, degree)):
            rows = np.moveaxis(points, axis, 0)
            for value, index in ((0., 0), (1., -1)):
                bound = keys[:p + 1] if index == 0 else keys[-p - 1:]
                if np.all(bound == value) and np.all(rows[index] == rows[index, 0]):
                    self.collapsed.append((axis, value, rows[index, 0]))
        self.data = self.net, self.knots, self.degree
        self.first = tuple(_derivative(self.data, i) for i in range(2))
        self.second = (_derivative(self.first[0], 0), _derivative(self.first[0], 1), _derivative(self.first[1], 1))
        self.breaks = []
        for k, p in zip(self.knots, degree):
            values, counts = np.unique(k[(0 < k) & (k < 1)], return_counts=True)
            self.breaks.append(values[counts >= p])
        wmin = self.net[..., 3].min()
        radius = np.linalg.norm(points - self.origin, axis=-1).max()
        scales = [_bounds(d) for d in self.first]
        self.speed = np.array([(a + radius * w) / wmin for a, w in scales])
        second_bounds = [_bounds(d) for d in self.second]
        self.accel = np.array([(a + radius * w + self.speed[i] * scales[j][1] + self.speed[j] * scales[i][1])
                               / wmin for (a, w), (i, j) in zip(second_bounds, ((0, 0), (0, 1), (1, 1)))])
        if not np.isfinite(self.accel).all():
            raise ValueError("B-spline derivative bounds are not finite")
        self._search = None

    def _sample(self, uv):
        h = _tensor(self.data, uv, self._spend)
        w = h[:, 3:]
        p = h[:, :3] / w
        d = [_tensor(net, uv, self._spend) for net in self.first]
        return p + self.origin, *((q[:, :3] - p * q[:, 3:]) / w for q in d)

    def eval(self, u, v):
        u, v = np.broadcast_arrays(u, v)
        h = _tensor(self.data, np.column_stack((u.ravel(), v.ravel())), self._spend)
        return (h[:, :3] / h[:, 3:] + self.origin).reshape(u.shape + (3,))

    def normal(self, u, v):
        uv = np.column_stack((u.ravel(), v.ravel()))
        _, du, dv = self._sample(uv)
        n = np.cross(du, dv)
        size = np.linalg.norm(n, axis=1)
        if np.any(size <= 32 * np.finfo(float).eps * np.linalg.norm(du, axis=1) * np.linalg.norm(dv, axis=1)):
            raise ValueError("B-spline face has singular surface normals")
        return (n / size[:, None]).reshape(u.shape + (3,))

    def metric(self, _uv):
        return np.maximum(self.speed, np.finfo(float).tiny)

    def linear_error(self, uv):
        """Bound interpolation over a UV segment or triangle, between actual surface points.
        UV 線分または三角形で曲面点の線形補間誤差を抑える。
        """
        lo, hi = uv.min(axis=1), uv.max(axis=1)
        du, dv = (hi - lo).T
        duu, duv, dvv = self.accel
        # Weighted Taylor remainders use variance <= span**2 / 4.
        # 重み付き Taylor 剰余に分散の範囲による上界を使う。
        error = (duu * du ** 2 + 2 * duv * du * dv + dvv * dv ** 2) / 8
        for i, breaks in enumerate(self.breaks):
            crosses = np.searchsorted(breaks, hi[:, i], side="left") > np.searchsorted(breaks, lo[:, i], side="right")
            # At a C0 knot, use the Lipschitz bound for that coordinate. / C0 ノットをまたぐ軸は Lipschitz 上界で抑える。
            error[crosses] += self.speed[i] * (hi[crosses, i] - lo[crosses, i])
        return error

    def params(self, points):
        p = np.asarray(points)
        flat = p.reshape(-1, 3)
        if not len(flat):
            return np.empty(p.shape[:-1] + (2,)), np.zeros(p.shape[:-1], dtype=bool)
        if self._search is None:
            axes = []
            for knots in self.knots:
                k = np.unique(knots[(0 <= knots) & (knots <= 1)])
                axes.append(np.unique(np.r_[k, (k[:-1] + k[1:]) / 2, np.linspace(0, 1, 13)]))
            if len(axes[0]) * len(axes[1]) > 16384:
                raise ValueError("B-spline has too many knot spans for reliable trim projection")
            stations = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 2)
            self._search = cKDTree(self.eval(*stations.T)), stations
        tree, stations = self._search
        uv = stations[tree.query(flat)[1]].copy()
        uv, error = self._project(flat, uv)
        poor = np.flatnonzero(error > 1e-9 * max(1., np.abs(self.net[..., :3]).max()))
        if len(poor):
            # Try other basins after a boundary-constrained projection stalls.
            # 境界で投影が停滞した点は別の初期値から解く。
            neighbours = tree.query(flat[poor], k=5)[1][:, 1:]
            options, distances = self._project(np.repeat(flat[poor], neighbours.shape[1], axis=0),
                                               stations[neighbours.ravel()])
            distances = distances.reshape(neighbours.shape)
            best = distances.argmin(axis=1)
            closest = distances[np.arange(len(poor)), best]
            replace = closest < error[poor]
            uv[poor[replace]] = options.reshape(neighbours.shape + (2,))[np.arange(len(poor)), best][replace]
        return uv.reshape(p.shape[:-1] + (2,)), np.zeros(p.shape[:-1], dtype=bool)

    def trim_parameters(self, points, uv):
        """Continue the trim's free coordinate to a collapsed endpoint. 退化端点まで境界上の自由座標を連続にする。"""
        for axis, value, vertex in self.collapsed:
            eps = 64 * np.finfo(float).eps * max(1., np.abs(vertex).max())
            at_tip = np.linalg.norm(points - vertex, axis=-1) <= eps
            if not at_tip.any() or at_tip.all():
                continue
            interior = np.flatnonzero(~at_tip)
            indices = np.flatnonzero(at_tip)
            before = np.clip(np.searchsorted(interior, indices) - 1, 0, len(interior) - 1)
            after = np.minimum(before + 1, len(interior) - 1)
            nearest = np.where(indices - interior[before] < interior[after] - indices, before, after)
            uv[indices, axis] = value
            uv[indices, 1 - axis] = uv[interior[nearest], 1 - axis]
        return uv

    def _project(self, flat, uv):
        active = np.arange(len(uv))
        for _ in range(24):
            current, target = uv[active], flat[active]
            exact, du, dv = self._sample(current)
            residual = target - exact
            uu, uv_dot, vv = (np.einsum("ij,ij->i", a, b) for a, b in ((du, du), (du, dv), (dv, dv)))
            ru, rv = (np.einsum("ij,ij->i", residual, axis) for axis in (du, dv))
            det = uu * vv - uv_dot ** 2
            delta = np.column_stack((vv * ru - uv_dot * rv, uu * rv - uv_dot * ru))
            speed = np.column_stack((uu, vv))
            gradient = np.column_stack((ru, rv))
            tangent_step = np.divide(gradient, speed, out=np.zeros_like(gradient), where=speed > 0)
            delta = np.divide(delta, det[:, None], out=tangent_step.copy(), where=(det > 1e-15 * uu * vv)[:, None])
            blocked = ((current == 0.) & (delta < 0.)) | ((current == 1.) & (delta > 0.))
            delta = np.where(blocked[:, ::-1], tangent_step, delta)
            best = np.linalg.norm(residual, axis=1)
            proposed = current.copy()
            pending = np.arange(len(current))
            for _ in range(7):
                candidate = np.clip(current[pending] + delta[pending], 0., 1.)
                error = np.linalg.norm(target[pending] - self.eval(*candidate.T), axis=1)
                good = error <= best[pending]
                proposed[pending[good]] = candidate[good]
                pending = pending[~good]
                if not len(pending):
                    break
                delta[pending] /= 2
            # Each point has an independent iteration. / 各点の反復は互いに独立している。
            uv[active] = proposed
            active = active[np.max(np.abs(proposed - current), axis=1) >= 2e-14]
            if not len(active):
                break
        return uv, np.linalg.norm(flat - self.eval(*uv.T), axis=1)
