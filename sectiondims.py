"""Drawing dimensions of closed planar sections, in mm. / 閉じた平面断面を図面寸法で測る。

The rings are ordered boundary samples with implicit closure. Nesting alternates material and void.
点列は輪郭順で末尾と先頭を結ぶ。輪の入れ子の深さで材料と空隙を交互に決める。
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import islice

import numpy as np

from _sectiongeom import _EPS, _bounded_section, _check_budget, _cross, _left, _norm
from geompred import _ring_distance, _sides, points_in_polygon
from measure import fit_circle, fit_circle_geometric
from planeconv import _area, _rings

__all__ = ["section_holes"]

_PAIR_BATCH = 1 << 13
_MAX_POINTS = 200_000
_MAX_RINGS = 256


def _number(value, op, key, lo, hi=math.inf, *, positive=False):
    try:
        if isinstance(value, (bool, np.bool_)) or np.ndim(value):
            raise TypeError
        val = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{op}: {key} must be a finite number") from exc
    if not math.isfinite(val) or not lo <= val <= hi or (positive and val == lo):
        bounds = f"{'(' if positive else '['}{lo:g}, {hi:g}{')' if hi == math.inf else ']'}"
        raise ValueError(f"{op}: {key} must be finite and in {bounds}")
    return val


def _boundary_conflicts(rings):
    """Yield local indices for crossing or touching edges. / 交差・接触する辺の輪内の番号を返す。"""
    a = np.concatenate(rings)
    b = np.concatenate([np.roll(r, -1, axis=0) for r in rings])
    size = [len(r) for r in rings]
    ids = np.repeat(np.arange(len(rings)), size)
    local = np.arange(len(a))-np.repeat(np.r_[0, np.cumsum(size)[:-1]], size)
    following = np.arange(len(a))+np.where(local+1 < np.repeat(size, size), 1, -local)
    for start in range(0, len(a), _PAIR_BATCH):
        _check_budget()
        k = slice(start, start+_PAIR_BATCH)
        tail = b[following[k]]
        double = (_sides(a[k], b[k], tail) == 0) & (np.sum((b[k]-a[k])*(tail-b[k]), axis=1) < 0)
        for i in start+np.flatnonzero(double):
            yield ids[i], local[i], ids[i], local[following[i]], None
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    orders = [np.argsort(lo[:, k], kind="stable") for k in range(2)]
    counts = [np.searchsorted(lo[order, k], hi[order, k]+_EPS, side="right")-np.arange(len(a))-1
              for k, order in enumerate(orders)]
    axis = int(counts[1].sum() < counts[0].sum())
    order, count = orders[axis], counts[axis]
    lo, hi = lo[order, 1-axis], hi[order, 1-axis]
    offsets = np.r_[0, np.cumsum(count, dtype=np.int64)]
    # 長い一辺が多数の候補と重なっても、辺ではなく候補対の数で区切る。
    # Bound the batch by candidate pairs even when one long edge overlaps many others.
    for first in range(0, offsets[-1], _PAIR_BATCH):
        _check_budget()
        pair = np.arange(first, min(first+_PAIR_BATCH, offsets[-1]))
        i = np.searchsorted(offsets, pair, side="right")-1
        j = i+1+pair-offsets[i]
        live = (lo[i] <= hi[j] + _EPS) & (lo[j] <= hi[i] + _EPS)
        i, j = order[i[live]], order[j[live]]
        live = (following[i] != j) & (following[j] != i)
        i, j = i[live], j[live]
        s0 = _sides(a[i], b[i], a[j])
        s1 = _sides(a[i], b[i], b[j])
        s2 = _sides(a[j], b[j], a[i])
        s3 = _sides(a[j], b[j], b[i])
        near = np.zeros(len(i), dtype=bool)
        for p, a0, b0 in ((a[i], a[j], b[j]), (b[i], a[j], b[j]),
                          (a[j], a[i], b[i]), (b[j], a[i], b[i])):
            edge = b0-a0
            v = p-a0
            f = np.clip(np.sum(v*edge, axis=1) / np.sum(edge*edge, axis=1), 0, 1)
            near |= _norm(v - f[:, None]*edge) <= _EPS
        crossed = (s0*s1 < 0) & (s2*s3 < 0)
        for k in np.flatnonzero(crossed | near):
            m, n = i[k], j[k]
            point = None
            if crossed[k]:
                v, w = b[m]-a[m], b[n]-a[n]
                point = a[m]+v*(_cross(a[n]-a[m], w)/_cross(v, w))
            yield ids[m], local[m], ids[n], local[n], point


def _repair_boundaries(rings, sigma, op):
    """Excise short same-ring loops within point noise. / 点雑音内の同一輪の小ループを除く。"""
    for _ in range(8):
        compact = [_collinear(r) for r in rings]
        if any(len(r) < 3 for r in compact):
            raise ValueError(f"{op}: a ring encloses zero area. Supply a closed outline with distinct sides")
        conflicts = _boundary_conflicts(compact)
        first = next(conflicts, None)
        if first is None:
            return rings
        if not sigma:
            raise ValueError(f"{op}: boundaries cross or touch. Supply simple rings with a gap between them")
        edits = [[] for r in rings]
        for i, j, k, l, point in _boundary_conflicts(rings):
            if i == k and sigma:
                r = rings[i]
                m = len(r)
                if point is None and (l-j) % m == 1:
                    p, q, s = r[[j, l, (l+1) % m]]
                    if min(_norm(q-p), _norm(q-s)) <= sigma:
                        edits[i].append((np.array([l]), (p+s)/2 if _norm(p-s) <= _EPS else None))
                        continue
                if point is not None:
                    start, end = (j, l) if (l-j) % m <= (j-l) % m else (l, j)
                    remove = np.arange(start+1, start+(end-start) % m+1) % m
                    if _norm(r[remove]-point).max() <= sigma+_EPS:
                        edits[i].append((remove, point))
                        continue
            raise ValueError(f"{op}: boundaries cross or touch. Supply simple rings with a gap between them")
        if not any(edits):
            raise ValueError(f"{op}: boundaries cross or touch. Supply simple rings with a gap between them")
        for i, changes in enumerate(edits):
            r = rings[i].copy()
            keep = np.ones(len(r), dtype=bool)
            for remove, point in sorted(changes, key=lambda change: len(change[0])):
                if keep[remove].all():
                    keep[remove] = False
                    if point is not None:
                        r[remove[0]] = point
                        keep[remove[0]] = True
            r = r[keep]
            r = r[_norm(r-np.roll(r, 1, axis=0)) > _EPS]
            if len(r) < 3:
                raise ValueError(f"{op}: noise repair leaves no closed ring. Improve point accuracy")
            rings[i] = r
    raise ValueError(f"{op}: boundaries cross or touch after noise repair. Check the order of the points")


def _nesting(rings, op):
    """Find the immediate containing ring and material parity. / 直近の親と穴の偶奇を求める。"""
    areas = np.array([_area(r) for r in rings])
    if np.any(areas == 0):
        raise ValueError(f"{op}: a ring encloses zero area. Supply a closed outline with distinct sides")
    lo = np.array([r.min(axis=0) for r in rings])
    hi = np.array([r.max(axis=0) for r in rings])
    depth = np.zeros(len(rings), dtype=int)
    parent = np.full(len(rings), -1)
    for i, ring in enumerate(rings):
        _check_budget()
        possible = (np.abs(areas) > abs(areas[i])) & (lo <= lo[i]).all(axis=1) & (hi >= hi[i]).all(axis=1)
        containers = [j for j in np.flatnonzero(possible) if points_in_polygon(ring[0], rings[j]) == 1]
        depth[i] = len(containers)
        if containers:
            parent[i] = min(containers, key=lambda j: abs(areas[j]))
    return parent, depth % 2 == 1


def _facet_samples(r):
    """Measure jitter on repeated triangle cuts. / 三角形の繰り返し切断から雑音を測る。"""
    if len(r) < 8 or len(r) % 2:
        return None
    v = r-np.roll(r, 1, axis=0)
    chord = v+np.roll(v, -1, axis=0)
    length = _norm(chord)
    safe = np.maximum(length, _EPS)
    f = np.sum(v*chord, axis=1)/safe**2
    dev = np.abs(_cross(v, chord))/(safe*np.sqrt(1+f**2+(1-f)**2))
    phase = int(np.median(dev[1::2]) < np.median(dev[::2]))
    middle = dev[phase::2]
    ratio = np.abs(f[phase::2]-.5)
    # 表裏で対角線が逆でも同じ分割比になる / Reversed triangle diagonals give complementary fractions.
    jitter = np.median(middle)
    fraction_jitter = jitter/np.median(safe[phase::2])
    if (jitter <= .4*np.median(dev[1-phase::2]) and np.min(length[phase::2]) > _EPS
            and np.median(ratio) < .4 and np.median(np.abs(ratio-np.median(ratio))) < .025+2*fraction_jitter):
        return r[1-phase::2], middle
    return None


def _estimated_noise(rings):
    """MAD of local cubic prediction residuals. / 局所三次補間残差の MAD から点の雑音を測る。"""
    residuals = []
    for r in rings:
        _check_budget()
        facet = _facet_samples(r)
        if facet is not None:
            residuals.extend(facet[1])
            continue
        if len(r) < 7:
            continue
        edge = np.roll(r, -1, axis=0) - r
        d = _norm(edge)
        incoming = np.roll(d, 1)
        x = np.column_stack([-incoming - np.roll(d, 2), -incoming, d, d + np.roll(d, -1)])
        x /= (x[:, -1] - x[:, 0])[:, None]
        dx = x[:, :, None] - x[:, None, :]
        diagonal = np.eye(4, dtype=bool)[None, :, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            w = np.prod(np.where(diagonal, 1, -x[:, None, :] / dx), axis=2)
        variance = 1 + np.sum(w*w, axis=1)
        tangent = np.roll(r, -2, axis=0) - np.roll(r, 2, axis=0)
        good = (variance < 9) & (_norm(tangent) > _EPS)
        delta = np.stack([np.roll(r, k, axis=0) - r for k in (2, 1, -1, -2)], axis=1)[good]
        error = np.einsum("ni,nij->nj", w[good], delta)
        normal_error = _cross(tangent[good], error) / (_norm(tangent[good]) * np.sqrt(variance[good]))
        if len(normal_error):
            # 一様な円弧の補間偏りは雑音と区別する / Remove the interpolation bias of a regularly sampled arc.
            normal_error -= np.median(normal_error)
        residuals.extend(np.abs(normal_error))
    if len(residuals) < 12:
        return None
    sigma = float(np.median(residuals)) / 0.6744897501960817
    return sigma if sigma > _EPS else 0.0


@dataclass
class _Section:
    rings: list[np.ndarray]
    parent: np.ndarray
    hole: np.ndarray
    origin: np.ndarray
    scale: float
    sigma: float
    source: str
    point_u: float
    rounding: float
    chord: float
    observed_sigma: float | None

    def mm(self, value):
        result = float(value) * self.scale
        if not math.isfinite(result):
            raise ValueError("Section dimensions exceed the coordinate range. Rescale the outline")
        return result

    def xy(self, value):
        with np.errstate(over="ignore", invalid="ignore"):
            result = self.origin + self.scale*value
        if not np.isfinite(result).all():
            raise ValueError("Section coordinates exceed the coordinate range. Move or rescale the outline")
        return result.tolist()

    def noise(self):
        return {"noise_mm": self.mm(self.sigma), "noise_source": self.source}


def _section(rings, noise_mm, op, chord_error_mm=0.):
    if isinstance(rings, Mapping):
        lines = rings.get("lines", [])
        if not isinstance(lines, (list, tuple, np.ndarray)) or (isinstance(lines, np.ndarray) and lines.ndim == 0):
            raise ValueError(f"{op}: a cut's lines must be a sequence of open polylines")
        if len(lines):
            raise ValueError(f"{op}: the cut contains open lines. Repair the mesh before measuring the closed section")
        rings = rings.get("rings", [])
    try:
        if isinstance(rings, np.ndarray):
            if rings.size > 2*_MAX_POINTS or (rings.ndim == 3 and len(rings) > _MAX_RINGS):
                _check_budget("too many section points or rings")
        else:
            collected = []
            for r in islice(rings, _MAX_POINTS+1):
                if len(collected) % 256 == 0:
                    _check_budget()
                collected.append(r)
            rings = collected
            if len(rings) > _MAX_POINTS or (rings and len(rings[0]) > _MAX_POINTS):
                _check_budget("too many section points")
            if rings and np.ndim(rings[0]) != 1:
                if len(rings) > _MAX_RINGS or sum(len(r) for r in rings) > _MAX_POINTS:
                    _check_budget("too many section points or rings")
        if any(np.iscomplexobj(r) for r in ((rings,) if isinstance(rings, np.ndarray) else rings)):
            raise ValueError("Complex coordinates are unsupported")
        rings = _rings(rings, op)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{op}: invalid ring shape or non-finite coordinates. {exc}") from exc
    if not rings:
        raise ValueError(f"{op}: no rings. Use a plane that cuts the section")
    if any(not np.isfinite(r).all() for r in rings):
        raise ValueError(f"{op}: a ring has a non-finite point. Supply finite coordinates")
    lo = np.min([r.min(axis=0) for r in rings], axis=0)
    hi = np.max([r.max(axis=0) for r in rings], axis=0)
    with np.errstate(over="ignore"):
        scale = float(np.max(hi - lo))
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError(f"{op}: no finite section span. Supply distinct points at a representable scale")
    out = []
    for r in rings:
        r = (r - lo) / scale
        r = r[_norm(r - np.roll(r, 1, axis=0)) > _EPS]
        if len(r) < 3:
            raise ValueError(f"{op}: fewer than three distinct points in a ring. Supply a closed outline")
        # 同一点列の開始点・向き違いは同じ順に揃える / Canonicalize equivalent cyclic and reversed inputs.
        leftmost = np.flatnonzero(r[:, 0] <= r[:, 0].min()+_EPS)
        start = int(leftmost[np.argmin(r[leftmost, 1])])
        forward = tuple(r[(start+1) % len(r)]) < tuple(r[start-1])
        out.append(r[(start+np.arange(len(r))*(1 if forward else -1)) % len(r)])
    measured = _estimated_noise(out)
    if noise_mm is None:
        sigma, source = (0., "unavailable") if measured is None else (measured, "estimated")
    else:
        sigma, source = _number(noise_mm, op, "noise_mm", 0) / scale, "declared"
        if measured is not None and measured > sigma:
            # 同じ点から推定した幅を、宣言値で狭めない / A declaration cannot shrink the inferred point band.
            sigma, source = measured, "estimated"
    chord = _number(chord_error_mm, op, "chord_error_mm", 0) / scale
    rounding = max(_EPS, np.finfo(float).eps * float(np.max(np.abs([lo, hi]))) / scale)
    # 点ごとの基準幅。寸法ごとの伝播は測定モデルで行う / Reference point band. Each fit propagates its own errors.
    point_u = 3.2*sigma + 8*rounding
    if not math.isfinite(point_u+chord) or point_u+chord >= 1:
        raise ValueError(f"{op}: point uncertainty is as large as the section. Supply a better resolved outline")
    # 折返しの両端に雑音がある / Both samples at a small reversal can carry jitter.
    repair_sigma = 2*measured if measured is not None else sigma
    out = _repair_boundaries(out, repair_sigma, op)
    parent, hole = _nesting(out, op)
    return _Section(out, parent, hole, lo, scale, sigma, source, point_u, rounding, chord, measured)


def _collinear(r):
    """Drop subdivisions on straight edges. / 直線辺上の分割点を取り除く。"""
    v = r - np.roll(r, 1, axis=0)
    w = np.roll(v, -1, axis=0)
    straight = (np.abs(_cross(v, w)) <= _EPS * (_norm(v) + _norm(w))) & (np.sum(v*w, axis=1) > 0)
    return r[~straight]


def _chord_sag(ring):
    """Estimate sag from nearby arc chords. / 近傍の円弧の弦から矢高を推定する。"""
    edge = np.roll(ring, -1, axis=0)-ring
    prev = np.roll(edge, 1, axis=0)
    length = _norm(edge)
    prior = np.roll(length, 1)
    bend = _cross(prev, edge)
    smooth = np.sum(prev*edge, axis=1) > _EPS*prior*length
    comparable = np.maximum(prior, length) <= 2*np.minimum(prior, length)
    curvature = np.where(smooth & comparable, 2*np.abs(bend)/(prior*length*_norm(prev+edge)), 0.)
    other = np.roll(curvature, -1)
    k = np.maximum(curvature, other)
    sag = k*length**2/(4*(1+np.sqrt(np.maximum(0, 1-(k*length/2)**2))))
    return float(sag.max())


def _fit_error(jac, gradients, section, *, model_error, chord):
    """Propagate fit residuals into the requested dimensions. / 当てはめの残差を各寸法の誤差に伝える。"""
    try:
        u, singular, v = np.linalg.svd(jac, full_matrices=False)
    except np.linalg.LinAlgError as exc:
        raise ValueError("Dimension fit failed to resolve the geometry") from exc
    if len(singular) < jac.shape[1] or singular[-1] <= 64*_EPS*singular[0]:
        raise ValueError("Dimension fit needs more independent points on the feature")
    influence = ((gradients @ v.T)/singular) @ u.T
    bias = chord + 32*section.rounding + model_error
    return 4.*section.sigma*np.linalg.norm(influence, axis=1) + bias*np.sum(np.abs(influence), axis=1)


def _circle(points, section):
    """Fit the vertices to a circle. / 頂点に円を当てはめる。"""
    _check_budget()
    fit = fit_circle(points)
    if fit["rms"] > section.rounding:
        evaluations = min(100, max(12, 1_600_000//len(points)))
        fit = fit_circle_geometric(points, max_iterations=evaluations)
        if not fit["converged"]:
            raise ValueError("Circle fit did not converge")
    c, r = np.array([fit["cy"], fit["cx"]]), fit["r"]
    delta = points-c
    d = _norm(delta)
    if min(d) <= section.rounding:
        raise ValueError("Circle centre coincides with a sample")
    residual = d-r
    jac = np.column_stack([-delta/d[:, None], -np.ones(len(points))])
    return c, r, residual, jac


def _bore_sag(angle, radii, noise):
    """Bound the sag of any noise-compatible facet. / 雑音内で可能なすべての弦の矢高を囲む。"""
    # 同じ弦上の三点の中央点は、観測された両端の弦から 2*noise 以内。
    # Three samples on one facet can deviate at most 2*noise from their observed chord.
    points = radii[:, None]*np.column_stack([np.cos(angle), np.sin(angle)])
    cycle = np.r_[angle, angle+2*math.pi]
    points = np.vstack([points, points])
    margin = 2*math.asin(min(1., noise/radii.min()))

    def chord_possible(span):
        _check_budget()
        end = np.searchsorted(cycle, angle+span, side="left")
        mid = np.searchsorted(cycle, (angle+cycle[end])/2)
        reliable = (cycle[mid]-angle > margin) & (cycle[end]-cycle[mid] > margin)
        chord = points[end]-points[:len(angle)]
        dev = np.abs(_cross(chord, points[mid]-points[:len(angle)]))
        return np.any(~reliable | (dev <= 2*noise*_norm(chord)))

    lo, hi = 0., math.pi/2
    if chord_possible(hi):
        return None
    for _ in range(12):
        span = (lo+hi)/2
        if chord_possible(span):
            lo = span
        else:
            hi = span
    # 全頂点が観測される切断輪郭。角度の並び替えの余裕も含める。
    # Mesh cuts include the facet joins. Leave room for noise to swap the angular order near a join.
    half_chord = .5*math.hypot(np.ptp(radii), 2*radii.max()*math.sin((hi+margin)/2))+noise
    ring = points[:len(angle)]
    a, b = ring.argmin(axis=0), ring.argmax(axis=0)
    radius_min = .5*_norm(ring[b]-ring[a]).max()-noise
    if half_chord >= radius_min:
        return None
    return half_chord**2/(radius_min+math.sqrt(radius_min**2-half_chord**2))


def _faceted_bore(points, section, circle_rms):
    """Find supported, equally spaced facet joins. / 観測で裏付けられた等角の弦の継ぎ目を探す。"""
    # 三角形の対角辺との交点が継ぎ目の間に繰り返し現れる / Triangle diagonals leave repeated subdivisions.
    if len(points) > 4096:
        return None
    best = None
    best_rms = .7*circle_rms
    for stride in range(2, 5):
        if len(points) % stride or len(points) < 6*stride:
            continue
        for phase in range(stride):
            blocks = np.roll(points, -phase, axis=0).reshape(-1, stride, 2)
            corners = blocks[:, 0]
            try:
                c, rad, residual, jac = _circle(corners, section)
            except ValueError:
                continue
            radial = corners-c
            angle = np.sort(np.arctan2(radial[:, 1], radial[:, 0]))
            pitch = 2*math.pi/len(corners)
            gap = np.diff(np.r_[angle, angle[0]+2*math.pi])
            if np.max(np.abs(gap-pitch)) > min(.2*pitch, 4*section.point_u/rad):
                continue
            edge = np.roll(corners, -1, axis=0)-corners
            length = _norm(edge)
            delta = blocks[:, 1:]-corners[:, None]
            f = np.clip(np.sum(delta*edge[:, None], axis=2)/length[:, None]**2, 0., 1.)
            dev = _norm(delta-f[..., None]*edge[:, None])
            # A shared chord has noise at both ends. / 弦の両端の雑音も含める。
            errors = np.r_[residual, (dev / np.sqrt(1+f*f+(1-f)**2)).ravel()]
            rms = float(np.sqrt(np.mean(errors**2)))
            if rms < best_rms:
                e = section.point_u if section.source == "declared" else 4*rms+32*section.rounding
                upper = length.max()/2+e
                lower = rad-2*e
                if upper < lower:
                    best_rms = rms
                    sag = upper**2/(lower+math.sqrt(lower**2-upper**2))
                    best = c, rad, jac, rms, sag
    return best


def _slot(points, section, circle_rms, shape_sigma):
    """Fit parallel sides and two tangent semicircles. / 二つの平行辺と接する半円を当てはめる。"""
    from scipy.optimize import least_squares

    if len(points) < 6:
        return None
    c0 = points.mean(axis=0)
    _, axes = np.linalg.eigh((points-c0).T @ (points-c0))
    u = axes[:, 1]
    local = (points-c0) @ np.column_stack([u, _left(u)])
    lo, hi = local.min(axis=0), local.max(axis=0)
    c0 = c0 + (lo[0]+hi[0])*u/2 + (lo[1]+hi[1])*_left(u)/2
    half, r0 = (hi-lo)/2
    if half-r0 <= shape_sigma:
        return None

    def evaluate(v, *, jac=False):
        _check_budget()
        c, phi, run, r = v[:2], v[2], v[3], v[4]
        u = np.array([math.cos(phi), math.sin(phi)])
        n = _left(u)
        x, y = (points-c) @ u, (points-c) @ n
        cap = x-np.clip(x, -run, run)
        d = np.hypot(cap, y)
        if jac:
            safe = np.maximum(d, _EPS)
            return np.column_stack([-(cap[:, None]*u+y[:, None]*n)/safe[:, None],
                                    y*(cap-x)/safe, -np.abs(cap)/safe, -np.ones(len(x))])
        return d-r

    v = np.r_[c0, math.atan2(u[1], u[0]), half-r0, r0]
    fit = least_squares(evaluate, v, jac=lambda v: evaluate(v, jac=True), max_nfev=60,
                        bounds=([-np.inf]*3+[0, _EPS], np.inf), gtol=1e-13, ftol=1e-11, xtol=1e-12)
    if not fit.success:
        return None
    c, phi, run, r = fit.x[:2], *fit.x[2:]
    rms = float(np.sqrt(np.mean(fit.fun**2)))
    if rms >= .7*circle_rms:
        return None
    u = np.array([math.cos(phi), math.sin(phi)])
    x, y = (points-c) @ u, (points-c) @ _left(u)
    # 両端の丸みと向かい合う直線上に十分な観測が必要 / Require evidence on both caps and both sides.
    cap_sag = 0.
    for s in (-1, 1):
        if np.count_nonzero(s*x > run + .2*r) < 2:
            return None
        side = (s*y > .8*r) & (np.abs(x) <= run + 3.2*shape_sigma + .1*r)
        if np.count_nonzero(side) < 2 or np.ptp(x[side]) < .5*run:
            return None
        cap = np.sort(np.arctan2(y[s*x > run], s*x[s*x > run]-run))
        gap = np.diff(np.r_[-math.pi/2, cap, math.pi/2]).max()
        cap_sag = max(cap_sag, 2*r*math.sin(gap/2)**2)
    if rms > 1.5*shape_sigma + cap_sag + 128*section.rounding:
        return None
    # 弦の偏りは標本数で小さくならない / A cap's chord bias does not average away with more samples.
    observed = max(0., r-_ring_distance(np.array([c-run*u, c+run*u]), points).min())
    sag = max(section.chord, observed)
    gradients = np.vstack([np.eye(5), [0, 0, 0, 2, 2]])
    try:
        bias = max(0., rms-shape_sigma) + section.sigma**2/r
        ucx, ucy, ua, uh, ur, ul = _fit_error(fit.jac, gradients, section, model_error=bias, chord=sag)
    except ValueError:
        return None
    return (c, phi, run, r, observed), (ucx, ucy, ua, uh, ur, ul)


def _edge_clearance(c, axis, run, radius, outline):
    """Distance to a capsule's spine minus its radius. / 長穴の軸線までの距離から半径を引く。"""
    a, b = c-run*axis, c+run*axis
    next_point = np.roll(outline, -1, axis=0)
    ends = np.broadcast_to(a, outline.shape), np.broadcast_to(b, outline.shape)
    crosses = ((_sides(*ends, outline)*_sides(*ends, next_point) < 0)
               & (_sides(outline, next_point, ends[0])*_sides(outline, next_point, ends[1]) < 0))
    if crosses.any():
        return -radius
    endpoint_distance = _ring_distance(np.array([a, b]), outline).min()
    v = outline-c
    f = np.clip(v @ axis, -run, run)
    vertex_distance = _norm(v-f[:, None]*axis).min()
    return min(endpoint_distance, vertex_distance)-radius


def _edge_allowance(section, parent, sags):
    if parent not in sags:
        outline = section.rings[parent]
        points = _collinear(outline)
        sag = _chord_sag(points) if not section.sigma else 0.
        if len(points) >= 6:
            try:
                c, rad, residual, _ = _circle(points, section)
                if residual.std() <= math.hypot(1.45*section.sigma, .02*rad):
                    # 円形の親輪郭では雑音があっても弦の内側への偏りを含める。
                    # Include the inward chord loss on a circular carrier, even with jitter.
                    sag = max(sag, rad+residual.max()-_ring_distance(c[None], outline)[0])
            except ValueError:
                pass
        sags[parent] = sag
    return 1.25*section.point_u + max(section.chord, sags[parent])


def _sag_refusal(section, feature, observed):
    """Explain a size lost to the chord allowance. / 弦の許容幅で寸法が確定できない理由を示す。"""
    return (f"{feature} is within uncertainty: supplied sag {section.mm(section.chord):.6g} mm, "
            f"point-based sag {section.mm(observed):.6g} mm. Use a finer cut")


@_bounded_section
def section_holes(rings, *, round_tol: float = 0.02, noise_mm: float | None = None,
                  chord_error_mm: float = 0.) -> dict:
    """丸穴と長穴の寸法を測る / Measure round bores and rounded-end slots in mm.

    Supply closed rings in mm or a closed ``mesh_cut_by_plane`` result. Odd-depth
    rings are candidates. ``holes`` has fitted centres and diameters even when
    ``roundness_resolved`` is false. ``round_tol`` is the allowed radial deviation
    divided by the radius. ``roundness_mm`` is twice the largest radial deviation
    of the sampled boundary, including its chords. ``slots`` gives centre, full
    end-to-end length, width, axial angle in degrees modulo 180, and signed
    ``edge_distance_mm``. Slot clearance is the minimum distance from the fitted
    axis segment to the containing outline minus the fitted cap radius.

    Use ``uncertainty`` for absolute half-widths in the same units as the outputs.
    ``noise_mm`` is per-coordinate point standard deviation. For a mesh, supply
    the measured maximum boundary sag as ``chord_error_mm``. The uncertainty
    includes the larger of the declared and observed allowances. Bore and slot
    fits must have geometric support in the samples. This assumes the cut sampled
    the facet joins. Each fitted hole reports the sag allowance used. If the
    chord span cannot be bounded from the samples, supply the measured sag or
    use a finer cut. Signed edge distance and ligament use
    fitted circles, with ``None`` for ligaments between parts or on the diagonal.
    ``other_inner_rings`` counts non-circular outlines, including slots. Invalid
    cuts, the absence of a usable hole, or a search that exceeds the 5 s work
    limit raise ``ValueError``.

    奇数深さの輪を穴として調べる。真円度が判定できなくても円の中心と直径を返す。長穴は中心、
    全長、幅、軸角、直近の親輪郭までの符号付き距離を返す。長穴の縁距離は軸線分から縁までの最短距離から半径を引く。
    丸穴の縁距離とリガメントは当てはめた円に対する符号付きの寸法。
    ``uncertainty`` は各寸法の絶対誤差幅。``noise_mm`` は座標ごとの点雑音、
    ``chord_error_mm`` はメッシュの弦の最大矢高。誤差幅には、点列と指定値の大きい方を使う。
    丸穴と長穴の形状は点列で判定する。弦の継ぎ目の観測が前提で、上界が得られない穴には
    実測した矢高が必要。中心間距離は異なる部品間でも測る。探索時間は最大 5 秒。
    """
    op = "section_holes"
    tolerance = _number(round_tol, op, "round_tol", 0, 1)
    section = _section(rings, noise_mm, op, chord_error_mm)
    shape_sigma = section.sigma if section.observed_sigma is None else section.observed_sigma
    holes, slots, uncertain, measurements, bounds, slot_u = [], [], [], [], [], []
    edge_sags = {}
    other = 0
    for i in np.flatnonzero(section.hole):
        _check_budget()
        outline = section.rings[i]
        vertices = _collinear(outline)
        facet = _facet_samples(vertices)
        corners = vertices if facet is None else facet[0]
        # 三角形の対角交点は独立な角ではない / Intersections on triangle diagonals add no corners.
        if len(corners) < 6:
            other += 1
            continue
        circle = None
        sag_reason = None
        rms = math.inf
        slot, tried_slot = None, False
        try:
            c, rad, residual, jac = _circle(corners, section)
            rms = float(np.sqrt(np.mean(residual**2)))
            fit_tol = math.hypot(1.45*shape_sigma, .55*tolerance*rad)+32*section.rounding
            inferred = 0.
            if facet is None and not section.chord and section.sigma and 32*section.rounding < rms:
                faceted = _faceted_bore(vertices, section, rms)
                if faceted is not None:
                    c, rad, jac, rms, inferred = faceted
                    residual = _norm(vertices-c)-rad
            delta = vertices-c
            angle = np.arctan2(delta[:, 1], delta[:, 0])
            order = np.argsort(angle)
            angle = angle[order]
            arc_gap = np.diff(np.r_[angle, angle[0]+2*math.pi])
            gap = arc_gap.max()
            # 矢高の宣言値では形状を選ばない / Select the profile without the supplied sag.
            if rms > fit_tol:
                tried_slot = True
                slot = _slot(vertices, section, rms, shape_sigma)
            if (slot is None and rms <= fit_tol+2*rad*math.sin(gap/2)**2
                    and gap < math.pi/2+_EPS and points_in_polygon(c, outline) == 1):
                if not (inferred or section.chord or facet is not None) and shape_sigma and rms > 32*section.rounding:
                    noise = 2.8*min(shape_sigma, rms)+32*section.rounding
                    inferred = _bore_sag(angle, (rad+residual)[order], noise)
                if inferred is not None:
                    radial = _norm(vertices-c)
                    dist = _ring_distance(c[None], outline)[0]
                    observed = max(rad, radial.max())-dist
                    sag = max(section.chord, inferred, observed)
                    error = max(0., rms-shape_sigma) + section.sigma**2/rad
                    cx, cy, ur = _fit_error(jac, np.eye(3), section, model_error=error, chord=sag)
                    if rad > max(ur, 2*section.point_u):
                        circle = cx, cy, ur, sag, max(np.abs(radial-rad).max(), rad-dist)
                    else:
                        sag_reason = _sag_refusal(section, "Bore", max(inferred, observed))
                else:
                    sag_reason = "Noise and sampling leave the bore facet span unresolved. Supply the mesh sag as chord_error_mm or use a finer cut"
        except ValueError:
            pass
        if circle is None:
            if not tried_slot:
                slot = _slot(vertices, section, rms, shape_sigma)
            other += 1
            if slot is not None:
                (c, phi, run, rad, observed), (cx, cy, ua, uh, ur, ul) = slot
                if run <= uh or rad <= ur or ua >= math.pi/4:
                    uncertain.append({"ring": int(i), "reason": _sag_refusal(section, "Slot", observed)})
                    continue
                axis = np.array([math.cos(phi), math.sin(phi)])
                parent = section.parent[i]
                clearance = _edge_clearance(c, axis, run, rad, section.rings[parent])
                clearance_u = math.hypot(cx, cy) + uh + 2*run*math.sin(ua/2) + ur
                clearance_u += _edge_allowance(section, parent, edge_sags)
                slots.append({"ring": int(i), "centre_mm": section.xy(c), "width_mm": section.mm(2*rad),
                              "length_mm": section.mm(2*(run+rad)), "angle_deg": math.degrees(phi) % 180.,
                              "edge_distance_mm": section.mm(clearance)})
                slot_u.append({"centre_mm": [section.mm(cx), section.mm(cy)], "width_mm": section.mm(2*ur),
                               "length_mm": section.mm(ul), "angle_deg": math.degrees(ua),
                               "edge_distance_mm": section.mm(clearance_u)})
            elif sag_reason is not None:
                uncertain.append({"ring": int(i), "reason": sag_reason})
            continue
        cx, cy, ur, sag, dev = circle
        u_round = section.point_u + sag + math.hypot(cx, cy) + ur
        round_enough = bool(dev+u_round <= tolerance*(rad-ur))
        if not round_enough:
            why = ("Use a finer cut through the bore" if dev > tolerance*rad and
                   rad*(1-math.cos(arc_gap.max()/2)) > .5*tolerance*rad else
                   "Reduce point noise to resolve roundness")
            uncertain.append({"ring": int(i), "reason": why})
        holes.append({"ring": int(i), "centre_mm": section.xy(c), "diameter_mm": section.mm(2*rad),
                      "roundness_mm": section.mm(2*dev), "roundness_resolved": round_enough,
                      "chord_error_mm": section.mm(sag)})
        measurements.append((c, rad, int(section.parent[i])))
        bounds.append((cx, cy, ur, u_round))
    if not holes and not slots:
        if uncertain:
            raise ValueError(f"{op}: {uncertain[0]['reason']}")
        if not section.hole.any():
            raise ValueError(f"{op}: no round hole or slot in this section. Move the cut plane into the bore or slot")
        raise ValueError(f"{op}: no round hole or slot could be fit. Inspect the bore profile or use a finer cut")
    cd, lig, cd_u, lig_u = [], [], [], []
    edge, edge_u = [], []
    for i, ((c, r, parent), (cx, cy, ur, _)) in enumerate(zip(measurements, bounds)):
        _check_budget()
        distances, clearances, dist_u, clearance_u = [], [], [], []
        for j, ((c2, r2, parent2), (cx2, cy2, ur2, _)) in enumerate(zip(measurements, bounds)):
            d = float(_norm(c-c2))
            # 二つの穴の矢高による偏りは打ち消し合わない / Facet biases of two bores can add.
            u = math.hypot(cx, cy) + math.hypot(cx2, cy2)
            distances.append(section.mm(d))
            dist_u.append(section.mm(u) if i != j else 0.)
            shared = i != j and parent == parent2
            clearances.append(section.mm(d-r-r2) if shared else None)
            clearance_u.append(section.mm(u+ur+ur2) if shared else None)
        cd.append(distances)
        lig.append(clearances)
        cd_u.append(dist_u)
        lig_u.append(clearance_u)
        edge.append(section.mm(_ring_distance(c[None], section.rings[parent])[0]-r))
        edge_u.append(section.mm(math.hypot(cx, cy) + ur + _edge_allowance(section, parent, edge_sags)))
    hole_u = [{"centre_mm": [section.mm(cx), section.mm(cy)], "diameter_mm": section.mm(2*ur),
               "roundness_mm": section.mm(2*u)} for cx, cy, ur, u in bounds]
    return {"holes": holes, "slots": slots, "centre_distance_mm": cd, "ligament_mm": lig, "edge_distance_mm": edge,
            "other_inner_rings": other, "unresolved_inner_rings": uncertain,
            "uncertainty": {"holes": hole_u, "slots": slot_u, "centre_distance_mm": cd_u,
                            "ligament_mm": lig_u, "edge_distance_mm": edge_u}, **section.noise()}
