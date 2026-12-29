"""B-spline evaluation and error bounds for the STEP reader.
STEP リーダー用の B スプライン評価と誤差上界。
"""
from __future__ import annotations

import math

import numpy as np
from scipy.spatial import cKDTree

_PERIOD = math.tau
_EPS = np.finfo(float).eps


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


def curve_stations(net, knots, degree, start, end, tol, limit, spend, memory):
    """Use a bound on paired curve/chord points in both directions. 曲線と弦の対応点は双方向の上界を与える。"""
    lo, hi = sorted((start, end))
    memory(384 * (degree + 1) * len(knots), "subdividing a spline edge")
    pending = _bezier_segments(net, knots, degree, lo, hi, spend)[::-1]
    result = [lo]
    while pending:
        a, b, control = pending.pop()
        spend(len(control), "bounding spline trim deviation")
        error = _chord_bound(control)
        if error <= tol:
            memory(64 * (len(result) + len(pending)), "storing spline edge stations")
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
    """A tensor-product patch with verified seams. 継ぎ目を検証したテンソル積曲面。"""

    kind = "B_SPLINE_SURFACE_WITH_KNOTS"
    def __init__(self, points, degree, knots, weights, spend, closed=(False, False)):
        points = np.asarray(points)
        self.origin = points[0, 0]
        self.net = homogeneous(points - self.origin, weights)
        self.degree = degree
        self._spend = spend
        self.knots = tuple((k - k[p]) / (k[n] - k[p]) for n, p, k in zip(points.shape, degree, knots))
        self._radius = np.linalg.norm(points - self.origin, axis=-1).max()
        self._roundoff = 128 * _EPS * max(1., np.abs(points).max())
        periodic = tuple(self._seam_matches(axis) for axis in range(2))
        if any(authored and not meets for authored, meets in zip(closed, periodic)):
            raise ValueError("declared closed B-spline sides do not meet")
        self.periodic_u, self.periodic_v = periodic
        self.extent = np.where(periodic, _PERIOD, 1.)
        self.knots = tuple(k * extent for k, extent in zip(self.knots, self.extent))
        # A clamped side of coincident controls maps to a single point at every free coordinate.
        # 同一座標の制御点で固定された境界は、自由な座標に関わらず一つの点へ写る。
        self.collapsed = []
        for axis, (keys, p, extent) in enumerate(zip(self.knots, degree, self.extent)):
            rows = np.moveaxis(points, axis, 0)
            for value, index in ((0., 0), (extent, -1)):
                bound = keys[:p + 1] if index == 0 else keys[-p - 1:]
                if np.all(bound == value) and np.all(rows[index] == rows[index, 0]):
                    self.collapsed.append((axis, value, rows[index, 0]))
        self.data = self.net, self.knots, self.degree
        self.first = tuple(_derivative(self.data, i) for i in range(2))
        # Subtract any affine part common to the rows before bounding curvature.
        # 全行で共通するアフィン成分を差し引いてから、曲率の上界を求める。
        residual = self.net.copy()
        for axis, d in enumerate(degree):
            h = np.moveaxis(residual, axis, 0)
            if d == 1 and len(h) == 2 and np.array_equal(h[0, :, 3], h[1, :, 3]):
                anchor = (h[1, 0, :3] - h[0, 0, :3]) / h[0, 0, 3]
                h[1, :, :3] -= h[1, :, 3:] * anchor
        base = residual, self.knots, self.degree
        first = tuple(_derivative(base, i) for i in range(2))
        second = (_derivative(first[0], 0), _derivative(first[0], 1), _derivative(first[1], 1))
        self._jets = base, *first, *second
        self.breaks = []
        for k, p, extent, wraps in zip(self.knots, degree, self.extent, periodic):
            values, counts = np.unique(k[(0 < k) & (k < extent)], return_counts=True)
            breaks = values[counts >= p]
            self.breaks.append(np.r_[breaks, extent, breaks + extent] if wraps else breaks)
        wmin = self.net[..., 3].min()
        radius = np.linalg.norm(residual[..., :3] / residual[..., 3:], axis=-1).max()
        scales = [_bounds(d) for d in first]
        self.speed = np.array([(a + radius * w) / wmin for a, w in scales])
        self._metric_scale = np.array([(a + self._radius * w) / wmin for a, w in map(_bounds, self.first)])
        second_bounds = [_bounds(d) for d in second]
        self.accel = np.array([(a + radius * w + self.speed[i] * scales[j][1] + self.speed[j] * scales[i][1])
                               / wmin for (a, w), (i, j) in zip(second_bounds, ((0, 0), (0, 1), (1, 1)))])
        if not np.isfinite(self.accel).all():
            raise ValueError("B-spline derivative bounds are not finite")
        self._search = None
        self._cells = None

    def _seam_matches(self, axis):
        # Compare the two isocurves in a common homogeneous scale, including unclamped knots.
        # 非固定ノットも含め、両端の等パラメータ曲線を共通の同次座標の尺度で比較する。
        ctrl = np.moveaxis(self.net, axis, 0)
        rows, basis = _basis(np.array([0., 1.]), self.knots[axis], self.degree[axis], len(ctrl))
        left, right = np.einsum("ri,rijk->rjk", basis, ctrl[rows])
        left, right = (side / side[:, 3].max() for side in (left, right))
        delta = left - right
        bound = (np.linalg.norm(delta[:, :3], axis=1) + self._radius * np.abs(delta[:, 3])).max()
        return bound <= self._roundoff * min(left[:, 3].min(), right[:, 3].min())

    def _chart(self, uv):
        periodic = (self.periodic_u, self.periodic_v)
        if not any(periodic):
            return uv
        # Keep exact upper endpoints when using the closed domain's one-sided derivatives.
        # 閉じた定義域の片側微分のため、上端そのものは保つ。
        wrap = np.asarray(periodic) & ((uv < 0.) | (uv > self.extent))
        return np.where(wrap, np.remainder(uv, self.extent), uv)

    def _sample(self, uv):
        uv = self._chart(uv)
        h = _tensor(self.data, uv, self._spend)
        w = h[:, 3:]
        p = h[:, :3] / w
        d = [_tensor(net, uv, self._spend) for net in self.first]
        return p + self.origin, *((q[:, :3] - p * q[:, 3:]) / w for q in d)

    def eval(self, u, v):
        u, v = np.broadcast_arrays(u, v)
        uv = self._chart(np.column_stack((u.ravel(), v.ravel())))
        h = _tensor(self.data, uv, self._spend)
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
        return np.maximum(self._metric_scale, np.finfo(float).tiny)

    def _cell_bounds(self):
        # Active control hulls bound derivatives inside each knot rectangle.
        # 各ノット長方形内の微分を、その区間で有効な制御点の凸包で抑える。
        axes = []
        for knots, extent in zip(self.knots, self.extent):
            keys = np.unique(knots[(0 <= knots) & (knots <= extent)])
            axes.append(keys[np.linspace(0, len(keys) - 1, min(13, len(keys)), dtype=int)])
        axes = tuple(axes)
        shape = tuple(len(keys) - 1 for keys in axes)
        table = np.empty(shape + (3,))

        def spans(data):
            if data is None:
                return None
            net, knots, degrees = data
            windows = [(np.searchsorted(k, t[:-1], side="right") - p - 1,
                        np.searchsorted(k, t[1:], side="left")) for k, p, t in zip(knots, degrees, axes)]
            return net, *windows

        def patch(data, i, j):
            net, (lo_u, hi_u), (lo_v, hi_v) = data
            return net[lo_u[i]:hi_u[i], lo_v[j]:hi_v[j]]

        base, *jets = map(spans, self._jets)
        for i, j in np.ndindex(shape):
            hull = patch(base, i, j)
            wmin = hull[..., 3].min()
            pts = hull[..., :3] / hull[..., 3:]
            origin = pts[0, 0]
            radius = np.linalg.norm(pts - origin, axis=-1).max()
            bounds = []
            for data in jets:
                if data is None:
                    bounds.append((0., 0.))
                    continue
                h = patch(data, i, j)
                self._spend(h.size, "bounding derivatives of a spline face")
                w = h[..., 3]
                bounds.append((np.linalg.norm(h[..., :3] - w[..., None] * origin, axis=-1).max(), np.abs(w).max()))
            speed = [(a + radius * w) / wmin for a, w in bounds[:2]]
            table[i, j] = [(a + radius * w + speed[u] * bounds[v][1] + speed[v] * bounds[u][1]) / wmin
                           for (a, w), (u, v) in zip(bounds[2:], ((0, 0), (0, 1), (1, 1)))]
        return axes, np.minimum(table, self.accel)

    def linear_error(self, uv):
        """Bound interpolation over a UV segment or triangle, between actual surface points.
        UV 線分または三角形で曲面点の線形補間誤差を抑える。
        """
        lo, hi = uv.min(axis=1), uv.max(axis=1)
        du, dv = (hi - lo).T
        if self._cells is None:
            self._cells = self._cell_bounds()
        axes, table = self._cells
        interval, jumps = [], []
        local = np.ones(len(uv), dtype=bool)
        for i, (breaks, periodic, keys) in enumerate(zip(self.breaks, (self.periodic_u, self.periodic_v), axes)):
            a, b = lo[:, i], hi[:, i]
            if periodic:
                turn = np.floor(a / _PERIOD) * _PERIOD
                a, b = a - turn, b - turn
                local &= b <= _PERIOD
            first = np.searchsorted(keys[1:-1], a, side="right")
            last = np.maximum(first, np.searchsorted(keys[1:-1], b, side="left"))
            # Endpoints on a knot bound the adjacent cell without crossing the knot itself.
            # 端点がノット上にある区間は、実際にまたぐ場合と区別する。
            local &= (first == last) | (a == b)
            # Use the left-side derivative hull if the upper endpoint is on a knot.
            # 上端がちょうどノットなら左側の微分の凸包を用いる。
            interval.append(first)
            start = np.searchsorted(breaks, a, side="right")
            count = np.searchsorted(breaks, b, side="left") - start
            # A derivative jump contributes a hinge error, bounded by its distance to
            # the nearer end of the interval. At a seam the same bound applies.
            # 微分の跳びによる折れ線の補間誤差は、近い方の端点までの距離で抑えられる。
            penalty = np.maximum(count, 0) * (b - a) / 2
            one = count == 1
            knot = breaks[start[one]]
            penalty[one] = np.minimum(knot - a[one], b[one] - knot)
            if periodic:
                penalty[(b - a) > _PERIOD] = np.inf
            jumps.append(penalty)
        accel = np.broadcast_to(self.accel, (len(uv), 3)).copy()
        accel[local] = table[interval[0][local], interval[1][local]]
        duu, duv, dvv = accel.T
        # Weighted Taylor remainders use variance <= span**2 / 4.
        # 重み付き Taylor 剰余に分散の範囲による上界を使う。
        error = (duu * du ** 2 + 2 * duv * du * dv + dvv * dv ** 2) / 8
        for speed, penalty in zip(self.speed, jumps):
            if speed > 0.:
                error += 2 * speed * penalty
        return error + 3 * self._roundoff

    def params(self, points, start=None):
        p = np.asarray(points)
        flat = p.reshape(-1, 3)
        if not len(flat):
            return np.empty(p.shape[:-1] + (2,)), np.zeros(p.shape[:-1], dtype=bool)
        if self._search is None:
            axes = []
            for knots, extent in zip(self.knots, self.extent):
                k = np.unique(knots[(0 <= knots) & (knots <= extent)])
                axes.append(np.unique(np.r_[k, (k[:-1] + k[1:]) / 2, np.linspace(0, extent, 13)]))
            if len(axes[0]) * len(axes[1]) > 16384:
                raise ValueError("B-spline has too many knot spans for reliable trim projection")
            stations = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 2)
            self._search = cKDTree(self.eval(*stations.T)), stations
        tree, stations = self._search
        uv = stations[tree.query(flat)[1]].copy() if start is None else self._chart(start).copy()
        uv, error = self._project(flat, uv)
        poor = np.flatnonzero(error > max(self._roundoff, 1e-9 * self._radius))
        if len(poor):
            # Try other basins after a boundary-constrained projection stalls.
            # 境界で投影が停滞した点は別の初期値から解く。
            for lo in range(0, len(poor), 1024):
                ids = poor[lo:lo + 1024]
                neighbours = tree.query(flat[ids], k=5)[1][:, int(start is None):]
                options, distances = self._project(np.repeat(flat[ids], neighbours.shape[1], axis=0),
                                                   stations[neighbours.ravel()])
                distances = distances.reshape(neighbours.shape)
                best = distances.argmin(axis=1)
                closest = distances[np.arange(len(ids)), best]
                replace = closest + self._roundoff < error[ids]
                choice = options.reshape(neighbours.shape + (2,))[np.arange(len(ids)), best]
                uv[ids[replace]] = choice[replace]
        if start is not None:
            # Lift to the same period as the neighbouring trim stations. / 隣の境界標本と同じ周期に戻す。
            periodic = np.array([self.periodic_u, self.periodic_v])
            uv += np.rint((start - uv) / _PERIOD) * (_PERIOD * periodic)
        return uv.reshape(p.shape[:-1] + (2,)), np.zeros(p.shape[:-1], dtype=bool)

    def trim_parameters(self, points, uv):
        """Continue the trim's free coordinate to a collapsed endpoint. 退化端点まで境界上の自由座標を連続にする。"""
        for axis, periodic in enumerate((self.periodic_u, self.periodic_v)):
            if periodic:
                uv[:, axis] = np.unwrap(uv[:, axis])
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
        periodic = np.array([self.periodic_u, self.periodic_v])
        best_error = np.full(len(uv), np.inf)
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
            blocked = ~periodic & (((current == 0.) & (delta < 0.)) | ((current == self.extent) & (delta > 0.)))
            delta = np.where(blocked[:, ::-1], tangent_step, delta)
            best = np.linalg.norm(residual, axis=1)
            distance = best.copy()
            proposed = current.copy()
            pending = np.flatnonzero(best > self._roundoff)
            for _ in range(7):
                if not len(pending):
                    break
                trial = current[pending] + delta[pending]
                candidate = np.where(periodic, trial, np.clip(trial, 0., self.extent))
                error = np.linalg.norm(target[pending] - self.eval(*candidate.T), axis=1)
                good = error <= best[pending]
                proposed[pending[good]] = candidate[good]
                distance[pending[good]] = error[good]
                pending = pending[~good]
                delta[pending] /= 2
            # Each point has an independent iteration. / 各点の反復は互いに独立している。
            uv[active] = proposed
            best_error[active] = distance
            motion = np.max(np.abs(proposed - current) / self.extent, axis=1)
            active = active[(motion >= 64 * _EPS) & (distance > self._roundoff)
                            & ((best - distance > self._roundoff) | (motion > math.sqrt(_EPS)))]
            if not len(active):
                break
        return self._chart(uv), best_error
