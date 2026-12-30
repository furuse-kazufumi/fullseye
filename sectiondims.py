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
from _sectionwall import _circle_centre
from _sectionwall import _extrema as _wall_extrema
from geompred import _ring_distance, _sides, points_in_polygon
from measure import fit_circle
from planeconv import _area, _rings

__all__ = ["section_wall_thickness", "section_holes", "bent_sheet"]

_PAIR_BATCH = 1 << 13
_MAX_POINTS = 200_000
_MAX_RINGS = 256
_SHARP_SHEET = ("bent_sheet: cannot distinguish a sharp corner from a tangent bend. "
                "Sample the curved face off its chord and away from both flats. "
                "For a sharp-cornered plate, use straight leg dimensions and a drawing or CAD flat pattern")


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
    return parent, depth % 2 == 1, areas > 0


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


def _estimated_noise(rings, *, facets=False):
    """MAD of local cubic prediction residuals. / 局所三次補間残差の MAD から点の雑音を測る。"""
    residuals = []
    for r in rings:
        _check_budget()
        if facets:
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
        if facets and len(normal_error):
            # 一様な円弧の補間偏りは雑音と区別する / Remove the interpolation bias of a regularly sampled arc.
            normal_error -= np.median(normal_error)
        residuals.extend(np.abs(normal_error))
    if len(residuals) < 12:
        return None
    sigma = float(np.median(residuals)) / 0.6744897501960817
    return sigma if sigma > _EPS else 0.0


def _decimal_rounding(rings):
    """Bound quantization on decimal file grids. / ファイルの十進格子から丸め誤差を囲む。"""
    points = np.concatenate(rings)
    numeric = 4*np.spacing(np.maximum(1., np.abs(points)))
    fractional = np.any(np.abs(points-np.rint(points)) > numeric, axis=0)
    per_axis = np.zeros(2)
    with np.errstate(over="ignore", invalid="ignore"):
        for decimals in (3, 4, 5):
            on_grid = np.all(np.abs(points-points.round(decimals)) <= numeric, axis=0)
            use = fractional & on_grid & (per_axis == 0)
            per_axis[use] = .5*10.**-decimals
    return float(np.hypot(*per_axis))


@dataclass
class _Section:
    rings: list[np.ndarray]
    parent: np.ndarray
    hole: np.ndarray
    ccw: np.ndarray
    origin: np.ndarray
    scale: float
    sigma: float
    source: str
    point_u: float
    rounding: float
    chord: float
    quantization: float
    observed_sigma: float | None
    repaired: bool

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
    holes = op == "section_holes"
    measured = _estimated_noise(out, facets=holes) if noise_mm is None or holes else None
    if noise_mm is None:
        sigma, source = (0., "unavailable") if measured is None else (measured, "estimated")
    else:
        sigma, source = _number(noise_mm, op, "noise_mm", 0) / scale, "declared"
        if measured is not None and measured > sigma:
            # 同じ点から推定した幅を、宣言値で狭めない / A declaration cannot shrink the inferred point band.
            sigma, source = measured, "estimated"
    chord = _number(chord_error_mm, op, "chord_error_mm", 0) / scale
    rounding = max(_EPS, np.finfo(float).eps * float(np.max(np.abs([lo, hi]))) / scale)
    quantization = 0.
    if source == "declared" and sigma == 0. and op in {"bent_sheet", "section_wall_thickness"}:
        quantization = _decimal_rounding(rings)/scale
    # 点ごとの基準幅。寸法ごとの伝播は測定モデルで行う / Reference point band. Each fit propagates its own errors.
    point_u = (3.2 if holes or source == "estimated" else 2.8)*sigma + 8*rounding + quantization
    if not math.isfinite(point_u+chord) or point_u+chord >= 1:
        raise ValueError(f"{op}: point uncertainty is as large as the section. Supply a better resolved outline")
    # 折返しの両端に雑音がある / Both samples at a small reversal can carry jitter.
    repair_sigma = 2*measured if holes and measured is not None else sigma
    dense_tube = (op == "section_wall_thickness" and len(out) == 2 and min(map(len, out)) >= 256
                  and all(np.ptp(_norm(r-_circle_centre(r))) <= 5*point_u for r in out))
    if dense_tube and sigma:
        # 密な円管で隣接点が入れ替わった小ループも位置の許容幅で判定する。
        # Test small loops from swapped neighbours against the full point band on dense tube candidates.
        repair_sigma = point_u
    original = tuple(out)
    out = _repair_boundaries(out, repair_sigma, op)
    repaired = any(a is not b for a, b in zip(original, out))
    parent, hole, ccw = _nesting(out, op)
    return _Section(out, parent, hole, ccw, lo, scale, sigma, source, point_u, rounding, chord, quantization,
                    measured, repaired)


def _collinear(r, *, closed=True):
    """Drop subdivisions on straight edges. / 直線辺上の分割点を取り除く。"""
    v = r - np.roll(r, 1, axis=0)
    w = np.roll(v, -1, axis=0)
    straight = (np.abs(_cross(v, w)) <= _EPS * (_norm(v) + _norm(w))) & (np.sum(v*w, axis=1) > 0)
    if not closed:
        straight[[0, -1]] = False
    return r[~straight]


def _simplify(points, tol):
    """Indices of a polyline simplified within tol at original vertices. / 元の点から tol 以内で折れ線を簡略化。"""
    keep = np.zeros(len(points), dtype=bool)
    keep[[0, -1]] = True
    stack = [(0, len(points)-1)]
    while stack:
        _check_budget()
        i, j = stack.pop()
        if j <= i + 1:
            continue
        d = points[j] - points[i]
        v = points[i+1:j] - points[i]
        projection = np.clip(v @ d / max(d @ d, np.finfo(float).tiny), 0, 1)
        distance = _norm(v - projection[:, None] * d)
        k = int(distance.argmax())
        if distance[k] > tol:
            k += i + 1
            keep[k] = True
            stack.extend(((i, k), (k, j)))
    return np.flatnonzero(keep)


def _cycle_simplify(r, tol):
    # 弦で二つの開いた点列へ / Split at distant vertices into two open polylines.
    r = np.roll(r, -int(np.argmax(_norm(r - r.mean(axis=0)))), axis=0)
    split = int(np.argmax(_norm(r-r[0])))
    closed = np.vstack([r, r[0]])
    idx = np.r_[_simplify(closed[:split+1], tol)[:-1], split + _simplify(closed[split:], tol)[:-1]]
    return r, idx


def _wall_model(section, op):
    compact = [_collinear(r) for r in section.rings]
    if not section.sigma:
        return compact
    smooth = []
    for r in section.rings:
        ordered, ids = _cycle_simplify(r, 3.3*section.sigma)
        if len(ids) < 3:
            return compact
        closed = np.vstack([ordered, ordered[0]])
        spans = [closed[i:j+1] for i, j in zip(ids, np.r_[ids[1:], len(ordered)])]
        starts = []
        for p in spans:
            # 弦の向きは残し、直線らしい標本で法線方向の雑音を平均する。
            # Preserve chord direction and average out normal jitter on supported straight spans.
            u = (p[-1]-p[0])/_norm(p[-1]-p[0])
            d = (p-p[0]) @ _left(u)
            shift = np.median(d[1:-1]) if len(p) > 3 else 0.
            if abs(shift) > section.sigma or np.std(d) > 1.4*section.sigma:
                shift = 0.
            starts.append((p[0]+shift*_left(u), u, len(p)))
        model = ordered[ids].copy()
        for k, (a, u, na) in enumerate(starts):
            b, v, nb = starts[k-1]
            det = _cross(v, u)
            if abs(det) >= .2 and min(na, nb) >= 4:
                p = a + u*(_cross(b-a, v)/_cross(u, v))
                if _norm(p-model[k]) <= section.sigma:
                    model[k] = p
        smooth.append(model)
    try:
        _repair_boundaries(smooth, 0., op)
        parent, _, ccw = _nesting(smooth, op)
    except ValueError:
        return compact
    return smooth if np.array_equal(parent, section.parent) and np.array_equal(ccw, section.ccw) else compact


def _wall_corners(outline, section, material_left, angle):
    """Build material envelopes between observed chords and fitted sharps. / 観測した弦と推定角から材料の上下輪郭を作る。"""
    tol = max(3.3*section.sigma, 32*section.rounding, 2*section.quantization)
    ordered, ids = _cycle_simplify(outline, tol)
    p = ordered[ids]
    if len(p) < 4:
        return None
    edge = np.roll(p, -1, axis=0)-p
    lengths = _norm(edge)
    u = edge/lengths[:, None]
    end = np.r_[ids[1:], len(ordered)]
    count = end-ids
    prev = np.roll(u, 1, axis=0)
    bend = np.arctan2(_cross(prev, u), np.sum(prev*u, axis=1))
    nxt = np.roll(bend, -1)
    total = np.abs(bend+nxt)
    before, after = np.roll(lengths, 1), np.roll(lengths, -1)
    flank = np.minimum(before, after)
    wide = lengths >= 2.5*flank
    before_count, after_count = np.roll(count, 1), np.roll(count, -1)
    sign = 1 if material_left else -1
    tip = _wall_opening_uncertain(p, u, lengths, count, sign, angle, section)
    supported = np.maximum(before_count, after_count) >= 3
    # 長い弦には両側の支持が必要 / A long corner chord needs support on both sides.
    supported &= ~wide | (np.minimum(before_count, after_count) >= 3)
    possible = ((count == 1) & (bend*nxt > 0) & (np.minimum(np.abs(bend), np.abs(nxt)) > .08)
                & (total > .35) & (total < math.pi-.15) & (lengths < 2.5*np.maximum(before, after))
                & (lengths > 2*section.point_u) & (flank > 3*section.point_u))
    weak = possible & ~supported & (np.count_nonzero(count >= 3) >= 2)
    unresolved = [(p[j], edge[j]) for j in np.flatnonzero(weak)]
    closed = np.vstack([ordered, ordered[0]])
    corners = {}
    position_u = 0.
    for j in np.flatnonzero(possible):
        _check_budget()
        l, r = (j-1) % len(p), (j+1) % len(p)
        a, b = (_line_fit(closed, ids[k], end[k], section) for k in (l, r))
        turn = sign*math.atan2(_cross(a.u, b.u), a.u @ b.u)
        if ((section.sigma > 0 or min(before_count[j], after_count[j]) >= 2) and sign*(bend[j]+nxt[j]) > 0
                and turn+2*(a.angle_u+b.angle_u) >= angle-32*_EPS):
            tip = True
        if not supported[j]:
            continue
        det = abs(_cross(a.u, b.u))
        direction_u = a.angle_u+b.angle_u
        if det <= direction_u+32*_EPS:
            raise ValueError("section_wall_thickness: cannot bound a missed corner. Sample both adjoining flats")
        point = _intersection(a.p, a.u, b.p, b.u)
        join = p[r]
        reach = np.array([(point-p[j]) @ a.u, (join-point) @ b.u])
        if min(reach) < -section.point_u:
            continue
        ea = section.point_u + _norm(point-a.p)*a.angle_u
        eb = section.point_u + _norm(point-b.p)*b.angle_u
        half = (ea+eb)/(det-direction_u)
        if max(reach)+half > 4*flank[j]:
            raise ValueError("section_wall_thickness: cannot bound corner extrapolation. Sample closer to the corner")
        if min(_norm(point-p[j]), _norm(point-join)) > _EPS:
            corners[j] = point, (bend[j] > 0) == material_left
            position_u = max(position_u, half)
    if not corners:
        return None, 0., unresolved, [], tip, False

    def profile(which):
        output = []
        for j, point in enumerate(p):
            output.append(point)
            if j in corners and (which is None or corners[j][1] == which):
                output.append(corners[j][0])
        ring = _collinear(np.asarray(output))
        return ring if material_left else ring[::-1]

    covered = [(p[j], p[(j+1) % len(p)]) for j in corners]
    profiles = [profile(None), profile(False), profile(True)]
    # 隣り合う弦のどちらも角を欠くなら、両方を同時に延長できるとは限らない。
    # Adjacent candidate chords can each treat the other as a flank. Retain that ambiguity.
    adjacent = any((j+1) % len(p) in corners for j in corners)
    return profiles, position_u, unresolved, covered, tip, adjacent


def _wall_opening_uncertain(p, u, lengths, count, orientation, angle, section):
    """Check a wedge across short chords or near a shared endpoint. / 短い弦や共通端の角の開きを調べる。"""
    point_u = section.point_u
    swing = np.arcsin(np.minimum(1., 2*point_u/lengths))
    for gap in range(3):
        # 両側の弦が点誤差内で作れる鋭い角を調べる。
        # Bound the opening and the extrapolation to where these two flanks meet.
        before = np.roll(u, gap+1, axis=0)
        det = _cross(before, u)
        turn = orientation*np.arctan2(det, np.sum(before*u, axis=1))
        join = p-np.roll(p, gap, axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            reach_a = _cross(join, u)/det
            reach_b = -_cross(join, before)/det
        before_length = np.roll(lengths, gap+1)
        supported = np.minimum(lengths, before_length) > 3*point_u
        if not section.sigma:
            # 雑音のない輪郭でも、隣の面を越える長い外挿には角の根拠がない。
            # On exact outlines, require the extrapolation to stay within the observed flank spans.
            supported &= ((np.maximum(count, np.roll(count, gap+1)) >= 3)
                          & (reach_a <= before_length+point_u) & (reach_b <= lengths+point_u))
        allowance = 2*point_u
        near = ((np.minimum(reach_a, reach_b) >= -allowance)
                & (np.maximum(reach_a, reach_b) <= 4*_norm(join)+allowance))
        if np.any(supported & near & (turn > 0.) & (turn+swing+np.roll(swing, gap+1) >= angle-32*_EPS)):
            return True
    return False


def _corner_limits(section, part, ids, angle, op, limits, bounds):
    """Measure the chords, reconstructed corners and both envelopes. / 弦・復元した角・上下輪郭を測る。"""
    options = []
    weak = []
    covered = []
    movement = 0.
    possible_tip = False
    adjacent = False
    for i, ring in zip(ids, part):
        option = _wall_corners(section.rings[i], section, section.ccw[i] != section.hole[i], angle)
        profiles, half, unresolved, chords, tip, overlap = (
            (None, 0., [], [], False, False) if option is None else option)
        options.append([ring]*3 if profiles is None else profiles)
        weak.extend(unresolved)
        covered.append(chords)
        movement = max(movement, half)
        possible_tip |= tip
        adjacent |= overlap
    values = [limits]
    numeric = [bounds]
    for profile in zip(*options) if movement else ():
        try:
            _repair_boundaries(list(profile), 0., op)
            parent, _, ccw = _nesting(profile, op)
        except ValueError as exc:
            raise ValueError(f"{op}: plausible corners change boundary topology. Sample the missing corners") from exc
        if parent[0] != -1 or not ccw[0] or np.any(parent[1:] != 0) or np.any(ccw[1:]):
            raise ValueError(f"{op}: plausible corners change boundary topology. Sample the missing corners")
        alt, alt_u, _, ok = _wall_extrema(profile, angle)
        if not ok:
            raise ValueError(f"{op}: cannot bound opposed contacts at a missing corner. Sample the corner")
        values.append(alt)
        numeric.append(alt_u)
    chosen = values[1] if movement else limits
    unresolved = []
    # 欠けた角の弦では最小・最大いずれの接点も確証できない。
    # An unsupported corner chord cannot certify a contact at either extremum.
    for label, (_, witness) in zip(("minimum", "maximum"), chosen):
        contacts = np.asarray(witness[1:])
        for a, edge in weak:
            d = contacts-a
            f = np.clip(d @ edge/(edge @ edge), 0., 1.)
            if np.any(_norm(d-f[:, None]*edge) <= 2*section.point_u):
                unresolved.append(label)
                break
    if unresolved:
        raise ValueError(f"{op}: cannot bound the {' or '.join(unresolved)} on an unsupported corner. "
                         "Sample both adjoining flats")
    spread = np.max(np.abs([[v[0]-q[0] for v, q in zip(pair, chosen)] for pair in values]), axis=0)
    if adjacent:
        spread[0] = max(spread[0], max(pair[1][0] for pair in values)-chosen[0][0])
    angular = max(math.sin(angle/2)**2, _EPS)
    return chosen, np.max(numeric, axis=0), spread+2*movement/angular, covered, possible_tip


def _chord_sag(ring, *, paired=False, continuous=False, min_cos=_EPS, point_u=0., covered=None):
    """Estimate sag from nearby arc chords. / 近傍の円弧の弦から矢高を推定する。"""
    edge = np.roll(ring, -1, axis=0)-ring
    prev = np.roll(edge, 1, axis=0)
    length = _norm(edge)
    prior = np.roll(length, 1)
    bend = _cross(prev, edge)
    smooth = np.sum(prev*edge, axis=1) > min_cos*prior*length
    comparable = np.maximum(prior, length) <= 2*np.minimum(prior, length)
    span = _norm(prev+edge)
    delta = 2*point_u
    if point_u:
        # 三点の外接円に使う外積と辺長を点ごとの誤差幅で囲む。
        # Bound the cross product and lengths of each three-point circumcircle.
        curved = smooth & comparable & (np.abs(bend) > _EPS*prior*length)
        lower = np.maximum(prior-delta, 0.)*np.maximum(length-delta, 0.)*np.maximum(span-delta, 0.)
        upper = 2*(np.abs(bend)+delta*(prior+length+delta))
        curvature = np.where(curved, np.divide(upper, lower, out=np.full_like(lower, np.inf), where=lower > 0), 0.)
    else:
        curvature = np.where(smooth & comparable, 2*np.abs(bend)/(prior*length*span), 0.)
    other = np.roll(curvature, -1)
    k = np.maximum(curvature, other)
    if continuous:
        k = np.where((curvature > 0) & (other > 0) & (bend*np.roll(bend, -1) > 0), k, 0.)
    half = (length+delta)/2
    if point_u:
        ratio = np.minimum(1., k*half)
        sag = half*ratio/(1+np.sqrt(1-ratio**2))
    else:
        sag = k*length**2/(4*(1+np.sqrt(np.maximum(0, 1-(k*length/2)**2))))
    if paired:
        # 一本の短い弦で切られた直角の丸み / A quarter fillet cut by a single short chord.
        following = np.roll(length, -1)
        orthogonal = np.abs(np.sum(prev*np.roll(edge, -1, axis=0), axis=1)) <= .04*prior*following
        trans = (length < .65*np.minimum(prior, following)) & orthogonal
        sag = np.maximum(sag, np.where(trans, half*math.tan(math.pi/8), 0.))
    if covered is not None:
        sag[covered] = 0.
    return float(sag.max())


def _round_wall_sag(ring, section, *, island=False):
    """Use a common radius to bound the largest angular gap. / 共通の半径から最大の角度間隔の矢高を求める。"""
    # 島の四点は円弧と多角形の両方を表せる / Four points on an island admit both arcs and polygon edges.
    if len(ring) < (4 if island else 5):
        return 0.
    offset = ring-_circle_centre(ring)
    radius = _norm(offset)
    following = np.roll(offset, -1, axis=0)
    lo, hi = float(radius.min()), float(radius.max())
    if lo <= section.point_u or hi-lo > 4*section.point_u:
        return 0.
    cross = _cross(offset, following)
    if np.any((cross <= 0.) & (np.sum(offset*following, axis=1) < 0.)):
        return None
    if np.any(cross <= 0.):
        return 0.
    edge = following-offset
    length = _norm(edge)
    support = float(np.min(cross/length))
    point = section.point_u
    # 対向する支持点の距離二乗の差から、円の中心と半径の移動幅を囲む。
    # Opposite support points bound centre motion by their difference in squared distances.
    half_chord = float(length.max()/2+point)
    if support <= point:
        return half_chord
    shift = ((hi-lo)*(hi+lo)/4 + point*(hi+point))/(support-point)
    radius_low = lo-shift-point
    if radius_low <= half_chord:
        # 小円弧の矢高は半径と弦の半分のいずれも超えない。
        # A minor arc's sag cannot exceed its half chord, even if its radius is unresolved.
        return half_chord
    return half_chord**2/(radius_low+math.sqrt(radius_low**2-half_chord**2))


def _wall_curve_sags(section, ids, part, corner_chords):
    """Bound sampled curvature on each material and void boundary. / 材料と空隙の各輪郭で曲率を囲む。"""
    sag = round_sag = 0.
    for j, outline, chords in zip(ids, part, corner_chords):
        _check_budget()
        raw = section.rings[j]
        if not section.ccw[j]:
            raw = raw[::-1]
        circular = _round_wall_sag(raw, section, island=section.parent[j] >= 0 and not section.hole[j])
        # 円弧と隣接する平坦部は、雑音を抑えた弦列から判定する。
        # Identify partial arcs and their adjacent flats on the noise-reduced chords.
        if circular is None and not section.chord:
            raise ValueError("section_wall_thickness: cannot bound a circular gap of half a turn or more. "
                             "Supply chord_error_mm or sample the gap more finely")
        # 復元した角の弦は既に包絡線に含まれる。 / The corner envelopes already include their chords.
        following = np.roll(outline, -1, axis=0)
        covered = np.zeros(len(outline), dtype=bool)
        for a, b in chords:
            if section.ccw[j] == section.hole[j]:
                a, b = b, a
            covered |= (_norm(outline-a) <= section.point_u) & (_norm(following-b) <= section.point_u)
        paired = len(part) > 1
        bound = circular or _chord_sag(outline, paired=paired, continuous=not paired, min_cos=.25,
                                      point_u=section.point_u+section.sigma, covered=covered)
        sag = max(sag, bound)
        if j == ids[0]:
            round_sag = bound if len(part) == 1 else 0.
    return sag, round_sag


def _wall_burrs(ring, section, angle):
    """Find local protrusions between two supported portions of one flat. / 同一直線上の両側の面に挟まれたバリを探す。"""
    n = len(ring)
    if n < 6 or n > 1024:
        return ring, []
    edge = np.roll(ring, -1, axis=0)-ring
    length = _norm(edge)
    axis = edge/length[:, None]
    ids = np.arange(n)
    keep = np.ones(n, dtype=bool)
    found = []
    position_u = 2*section.point_u
    for span in range(2, min(6, n-2)):
        j = (ids+span+1) % n
        flank = np.minimum(length, length[j])
        gap = ring[j]-np.roll(ring, -1, axis=0)
        width = np.sum(gap*axis, axis=1)
        aligned = ((np.sum(axis*axis[j], axis=1) > 0) & (np.abs(_cross(axis, gap)) <= position_u)
                   & (np.abs(_cross(axis, edge[j])) <= position_u))
        possible = aligned & (width > position_u) & (width < flank/2)
        for i in np.flatnonzero(possible):
            region = np.arange(i, i+span+3) % n
            if not keep[region].all():
                continue
            inside = region[2:-2]
            rise = -_cross(axis[i], ring[inside]-ring[region[1]])
            peak = int(np.argmax(rise))
            height = rise[peak]
            if height <= position_u or height > flank[i]/4 or rise.min() < -position_u:
                continue
            before, after = axis[(inside-1) % n], axis[inside]
            sharp = (_cross(before, after) > 0) & (np.sum(before*after, axis=1) <= math.cos(angle))
            keep[inside] = False
            found.append((ring[inside[peak]], height, ring[inside[sharp]]))
    return ring[keep], found


def _wall_tip_can_change_minimum(ring, angle, section, *, supported_flats=False):
    """Check for a narrow protrusion with unresolved flank directions. / 側面の向きが不確かな細い突起を調べる。"""
    edge = np.roll(ring, -1, axis=0)-ring
    length = _norm(edge)
    axis = edge/length[:, None]
    prev = np.roll(axis, 1, axis=0)
    turn = np.arctan2(_cross(prev, axis), np.sum(prev*axis, axis=1))
    # 近接する二点の誤差は短い側面の向きを大きく変える。
    # The uncertainty of two points can rotate a short flank substantially.
    shift = 2*section.point_u
    swing = np.arcsin(np.minimum(1., shift/length))
    toward = (turn > 0) & (turn+swing+np.roll(swing, 1) >= angle)
    short = np.maximum(length, np.roll(length, 1))
    shortest = np.minimum(length, np.roll(length, 1))
    adjoining = np.minimum(np.roll(length, 2), np.roll(length, -1))
    # 角にあるバリには同一直線上の根元がない。
    # A tip on a corner can have short sides without a collinear base.
    # 平坦部の角に近い点が一つだけあっても、突起の両側を観測したことにはならない。
    # One sample close to the corner of supported flats does not establish two burr flanks.
    if np.any(toward & (short < adjoining/2)):
        return True
    if not supported_flats and np.any((turn >= angle) & (shortest < adjoining/2)):
        return True
    if section.sigma and not supported_flats:
        # 局所的に密な標本では、雑音で狭いバリの両側を入れ替えられる。
        # A localized cluster of near-coincident samples can hide both sides of a narrow burr.
        gap = np.minimum(np.roll(length, 2), np.roll(length, -2))
        if np.any((length <= shift) & (length < gap/3) & toward):
            return True
    for span in range(2, min(5, len(ring)-2)):
        _check_budget()
        bridge = np.roll(ring, -span, axis=0)-ring
        width = _norm(bridge)
        height = np.zeros(len(ring))
        sharp = np.zeros(len(ring), dtype=bool)
        for k in range(1, span):
            rise = -_cross(bridge, np.roll(ring, -k, axis=0)-ring)/np.maximum(width, _EPS)
            height = np.maximum(height, rise)
            sharp |= np.roll(toward, -k)
        ends = np.roll(turn, -span)
        flanks = prev*np.roll(axis, -span, axis=0)
        if np.any(sharp & (turn < 0) & (ends < 0) & (flanks.sum(axis=1) > .5)
                  & (height > 2*section.sigma+section.quantization) & (width < .15*length.sum())
                  & (height < .1*length.sum())):
            return True
    return False


def _wall_corner_burr(ring, section, angle):
    """Extend the supported sides across a local corner burr. / 支持された面を角のバリの下まで延長する。"""
    if len(ring) < 6:
        return None
    edge = np.roll(ring, -1, axis=0)-ring
    length = _norm(edge)
    axis = edge/length[:, None]
    swing = np.arcsin(np.minimum(1., 2*section.point_u/length))
    flank = np.minimum(np.roll(length, 2), np.roll(length, -1))
    turn = np.arctan2(_cross(np.roll(axis, 1, axis=0), axis), np.sum(np.roll(axis, 1, axis=0)*axis, axis=1))
    longer = np.maximum(length, np.roll(length, 1))
    # 雑音幅の中では、バリの先端が角の内側へ移って見える場合もある。
    # A tip can appear inside the corner when both flanks are within the point band.
    unresolvable = longer <= 2*section.point_u
    opposed = (turn > 0) & (turn+swing+np.roll(swing, 1) >= angle)
    for i in np.flatnonzero((longer < .8*flank) & (opposed | unresolvable)):
        _check_budget()
        a, tip, b = ring[np.arange(i-1, i+2) % len(ring)]
        u, v = axis[(i-2) % len(ring)], axis[(i+1) % len(ring)]
        det = float(_cross(u, v))
        if det < .5:
            continue
        corner = _intersection(a, u, b, v)
        reach = np.array([(corner-a) @ u, (b-corner) @ v])
        if reach.min() < -section.point_u or reach.max() > flank[i]/2:
            continue
        outside = -np.array([_cross(u, tip-a), _cross(v, tip-b)])
        if outside.min() < -section.point_u or (outside.max() <= section.rounding and not unresolvable[i]):
            continue
        remaining = ring[(i+np.arange(2, len(ring)-1)) % len(ring)]
        clean, ids = _cycle_simplify(np.vstack([corner, remaining]), max(2*section.point_u, 32*section.rounding))
        plate = clean[ids]
        sides = np.roll(plate, -1, axis=0)-plate
        if len(plate) == 4 and np.all(_cross(np.roll(sides, 1, axis=0), sides) > 0):
            if _wall_sharp_tip(plate, angle) is None:
                return plate, tip, float(_norm(tip-corner)), bool(outside.min() > 2*section.point_u)
    return None


def _wall_sharp_tip(ring, angle):
    """Find a material wedge with disks down to radius zero. / 半径ゼロまで内接円を持つ材料の鋭角を探す。"""
    edge = np.roll(ring, -1, axis=0)-ring
    axis = edge/_norm(edge)[:, None]
    before = np.roll(axis, 1, axis=0)
    convex = _cross(before, axis) > 0
    sharp = np.flatnonzero(convex & (np.sum(before*axis, axis=1) <= math.cos(angle)+_EPS))
    return ring[sharp[0]] if len(sharp) else None


def _flat_plate_wall(section, angle):
    """Fit both long faces of a sampled flat plate. / 標本のある平板の両長辺を当てはめる。"""
    if len(section.rings) != 1 or not section.sigma or section.repaired:
        return None
    sigma, band = section.sigma, section.point_u
    raw = section.rings[0]
    if not section.ccw[0]:
        raw = raw[::-1]
    ordered, ids = _cycle_simplify(raw, 5.1*sigma)
    # 二分した点列の端点は簡略化で残る。隣接する弦で説明できる端点を除く。
    # The cyclic split retains two anchors. Drop anchors explained by adjacent chords.
    while 4 < len(ids) <= 12:
        corners = ordered[ids]
        previous, following = np.roll(corners, 1, axis=0), np.roll(corners, -1, axis=0)
        span = following-previous
        width = _norm(span)
        delta = corners-previous
        deviation = np.abs(_cross(span, delta))/np.maximum(width, _EPS)
        projection = np.sum(span*delta, axis=1)
        deviation[(projection <= 0.) | (projection >= width**2)] = math.inf
        j = int(np.argmin(deviation))
        if deviation[j] > 5.1*sigma:
            break
        ids = np.delete(ids, j)
    if len(ids) != 4:
        # 長い面の雑音で残った弦を、四隅の候補で置き換える。判定は全点で行う。
        # Seed from four corners when jitter leaves extra chords. Check the full ring below.
        _, _, axes = np.linalg.svd(ordered-ordered.mean(axis=0), full_matrices=False)
        local = ordered @ axes.T
        x = [local[:, 0].min(), local[:, 0].max()]
        y = np.quantile(local[:, 1], [.1, .9])
        ids = np.unique([np.argmin(_norm(local-[a, b])) for a in x for b in y])
        if len(ids) != 4:
            return None
    ordered = np.roll(ordered, -int(ids[0]), axis=0)
    ids = ids-ids[0]
    corners = ordered[ids]
    edges = np.roll(corners, -1, axis=0)-corners
    sizes = _norm(edges)
    long = int(sizes.argmax())
    short = (long+np.array([1, 3])) % 4
    thick = sizes[short].mean()
    pitch = float(np.median(_norm(np.roll(raw, -1, axis=0)-raw)))
    if sizes[(long+2) % 4] <= 3*thick or thick <= max(4*band, 3.5*pitch):
        return None
    axis = edges[long]-edges[(long+2) % 4]
    axis /= _norm(axis)
    origin = corners[long]
    closed = np.vstack([ordered, ordered[0]])-origin
    xy = np.column_stack([closed @ axis, _cross(axis, closed)])
    cap_x = np.array([xy[[ids[j], ids[(j+1) % 4]], 0] for j in short])
    # 短辺の端点から鋭い先端を除外できる場合だけ平均する。
    # Average only if the observed ends resolve a convex cap, without opposed flanks there.
    cap_run = np.ptp(cap_x, axis=1)
    if np.any(np.arctan2(cap_run+2*band, sizes[short]-2*band) >= angle-math.pi/2):
        return None
    corner_burr = _wall_corner_burr(raw, section, angle)
    if (corner_burr is not None and corner_burr[2] > 2*band) or _wall_burrs(raw, section, angle)[1]:
        return None
    ends = np.r_[ids[1:], len(ordered)]
    caps = []
    for j in short:
        samples = xy[ids[j]:ends[j]+1]
        if len(samples) < 4:
            return None
        x_cap = float(np.median(samples[1:-1, 0]))
        excursion = float(np.max(np.abs(samples[:, 0]-x_cap)))
        if excursion > 3.5*sigma:
            return None
        caps.append((x_cap, excursion, float(np.median(np.abs(np.diff(samples[:, 1]))))))
    caps.sort()
    end_x = np.array([cap[0] for cap in caps])
    levels, leverage, slopes, bias = [], [], [], []
    for i in (long, (long+2) % 4):
        points = xy[ids[i]+1:ends[i]]
        n = len(points)
        if n < 12:
            return None
        x, y = points.T
        centre = x.mean()
        dx = x-centre
        spread = float(dx @ dx)
        if spread <= _EPS or np.ptp(x) < .8*np.ptp(end_x):
            return None
        slope = float((dx @ (y-y.mean()))/spread)
        residual = y-y.mean()-slope*dx
        if np.max(np.abs(residual)) > 5.1*sigma or np.linalg.norm(residual) > 1.35*sigma*math.sqrt(n):
            return None
        # 連続した偏りは標本数で消えない。 / Spatially coherent departures do not average away.
        blocks = np.array_split(residual, math.isqrt(n))
        departure = max(abs(b.mean()) for b in blocks)
        supported = max(abs(b.mean())*math.sqrt(len(b)) for b in blocks)
        if supported > 3.8*sigma:
            return None
        levels.append(y.mean()+slope*(end_x-centre))
        leverage.append(1/n+(end_x-centre)**2/spread)
        slopes.append(slope)
        # 残差が偶然小さくても、局所平均の分解能より狭くしない。
        # Keep the local averaging resolution even when the observed departures happen to be small.
        bias.append(max(departure, 2.5*sigma/math.sqrt(min(map(len, blocks)))))
    flat = np.array([[end_x[0], levels[0][0]], [end_x[1], levels[0][1]],
                     [end_x[1], levels[1][1]], [end_x[0], levels[1][0]]])
    if np.any(levels[1] <= levels[0]):
        return None
    # 隣接平面から独立に求めた角に、短い複数の辺が隠れていないか確かめる。
    # Check the independently fitted corners for clustered samples that could hide burr flanks.
    for corner, cap in zip(flat, (caps[0], caps[1], caps[1], caps[0])):
        distance = _norm(xy[:-1]-corner)
        zone = max(2*band, .6*min(pitch, cap[2])+sigma)
        if distance.min() > 1.5*band or np.count_nonzero(distance <= zone) != 1:
            return None
    polygon = origin + flat[:, :1]*axis + flat[:, 1:]*_left(axis)
    limits, bounds, tested, accepted = _wall_extrema([polygon], angle)
    factor = 4.5 if section.source == "estimated" else 4.
    # 面の間隔は独立な標本で、端面位置の誤差は面の傾きで伝わる。
    # Independent samples estimate the gap; cap position propagates through flank slopes.
    cap_u = max(cap[1] for cap in caps)+2*band
    angular = math.sin(angle/2)**2
    half = (factor*sigma*math.sqrt(np.sum(leverage, axis=0).max()) + sum(bias)
            + cap_u*sum(map(abs, slopes)) + 2*section.chord + 128*section.rounding)/angular
    if not accepted or limits[0][0] <= half:
        return None
    return limits, np.asarray(bounds)+half, tested, accepted


def _wall_result(section, step, dimension, limits, errors, tested, accepted):
    result = {"dimension": dimension, "samples": tested, "accepted": accepted, "step_mm": step,
              "uncertainty": {}, **section.noise()}
    for label, (value, (centre, a, b)), error in zip(("min", "max"), limits, errors):
        diameter, half = section.mm(value), section.mm(error)
        result[label+"_mm"] = diameter
        result[label+"_at"] = (section.xy(a), section.xy(b))
        result[label+"_centre_mm"] = section.xy(centre)
        result[label+"_label"] = f"{diameter:.6g} ± {half:.2g} mm"
        result["uncertainty"][label+"_mm"] = half
    return result


def _noisy_round_tube(section, angle, step):
    """Enclose a densely sampled noisy annulus. / 密な雑音付き円管を円で挟む。"""
    from scipy.spatial import ConvexHull, QhullError

    if (not section.sigma or len(section.rings) != 2 or not section.hole.any()
            or min(map(len, section.rings)) < 256 or angle > 2*math.pi/3+_EPS):
        return None
    outer, hole = sorted(range(2), key=lambda j: section.hole[j])
    rings = [section.rings[j] for j in (outer, hole)]
    band = section.point_u*(2 if section.repaired else 1)+section.chord
    centres, envelopes, hulls = [], [], []
    for j, ring in enumerate(rings):
        _check_budget()
        centre = _circle_centre(ring)
        if points_in_polygon(centre, ring) != 1:
            return None
        inner = float(_ring_distance(centre[None], ring)[0])
        outermost = float(_norm(ring-centre).max())
        if outermost-inner > 2.5*band or inner <= 4*band:
            return None
        centres.append(centre)
        envelopes.append((inner-band, outermost+band))
        try:
            hull = ring[ConvexHull(ring).vertices]
        except QhullError:
            return None
        hulls.append(hull if j == 0 else hull[::-1])
    ecc = _norm(centres[0]-centres[1])
    (ro_lo, ro_hi), (ri_lo, ri_hi) = envelopes
    if ri_hi+ecc >= ro_lo:
        return None
    # 両方の円環で最大内接円を挟む。最大円の接点の開きは少なくとも 120 度。
    # The enclosing annuli bound the largest disk. At a largest disk some two contacts open by at least 120 degrees.
    lo, hi = ro_lo-ri_hi+ecc, ro_hi-ri_lo+ecc
    limits, numerics, tested, accepted = _wall_extrema(hulls, angle)
    if not accepted:
        return None
    smallest, largest = (item[0] for item in limits)
    errors = np.maximum([max(smallest, hi-smallest), max(largest-lo, hi-largest)], numerics)
    return {**_wall_result(section, step, "wall_thickness", limits, errors, tested, accepted),
            "burrs": [], "contact_source": "convex-envelope",
            "next_steps": ["Improve point accuracy to resolve the minimum when jitter is comparable to sample spacing"]}


@_bounded_section
def section_wall_thickness(rings, *, opposite_deg: float = 120.0, step_mm: float | None = None,
                           noise_mm: float | None = None, chord_error_mm: float = 0.) -> dict:
    """断面の対向内接円の最小・最大直径を測る / Measure opposing inscribed disks of a section in mm.
    点雑音が標本間隔に近いときは測定精度を上げる。 / Improve point accuracy if jitter is comparable to sample spacing.

    Supply closed outline rings or a closed ``mesh_cut_by_plane`` result. Draw a
    disk inside the material and draw rays from its centre to its contact points.
    It qualifies if any pair of rays subtends at least ``opposite_deg``. Contacts
    at re-entrant corners count under the same rule. ``min_mm`` and ``max_mm``
    give the diameter of an inscribed circle between facing walls, which can
    differ from the distance measured perpendicular to a centre line on tapered
    walls and at frame corners. ``min_at`` and ``max_at`` give the two contacts and
    ``min_centre_mm`` and ``max_centre_mm`` give the disk centres. For annotation
    pass ``min_label`` or ``max_label`` as ``label_fmt`` with ``unit=""``.
    ``dimension`` distinguishes wall thickness around a void or along a resolved
    sheet from the width of a solid shape. A resolved bend measures thickness
    from paired tangent faces, including when the samples miss part of an arc.
    ``burrs`` locates small outward projections on or between supported flats.
    A corner entry has ``kind`` equal to ``corner`` or ``possible_corner``.
    ``min_with_burr_mm`` includes the tip and ``min_without_burr_mm`` is the
    separate minimum after extending the supported flats underneath it.
    A sharp material corner with opposed flanks has a zero infimum at its
    tip, including a burr at the corner of a sheet end. When a measured opening
    could cross the angle limit, the minimum interval can include both the tip
    and the smallest disk away from it.

    The segment calculation bounds entire contact intervals. Very finely faceted
    circular outlines can use concentric bounds on all eligible disks. A dense
    noisy tube can report fitted contacts on the convex envelopes of the rings
    (``contact_source="convex-envelope"``) and an interval reaching zero for the
    minimum. The legacy
    positive ``step_mm`` argument is accepted for compatibility. ``samples`` and
    ``accepted`` now count candidate disks tested and accepted.

    ``noise_mm`` is the per-coordinate point standard deviation. Omit it to estimate
    noise or set it to zero for exact points. A cut with insufficient data to
    estimate noise requires a declaration. ``chord_error_mm`` is a maximum sag
    per boundary for mesh cuts. Independent jitter averages down on a resolved
    flat plate. Burrs, correlated error and unresolved corners can limit accuracy.
    At a missed corner the adjacent flats bound the location of the sharp and
    the result covers the chord and material envelopes.
    The point noise and chord sag contribute separately. The interval includes
    sag inferred from supported minor arcs on outer boundaries, holes, islands,
    and rounded ends. Bounds are applied to each component before combining
    extrema. Supply ``chord_error_mm`` if the arc span cannot be resolved or the
    samples cannot support the minor arc model. The minimum interval can extend
    to zero when the flanks of a possible burr are unresolved.
    Wide clipped corners require samples on both adjoining flats. An uncertain
    corner that supports a minimum or maximum contact raises ``ValueError``.
    It presumes the same opposing features and topology on the underlying
    surfaces. On a shape with sharp corners, very small noise (0.002 mm or less) can
    widen the interval of the minimum down to zero. The maximum hardly changes.
    Unbounded corners, invalid cuts and walls within uncertainty raise
    ``ValueError``. Large searches can refuse within the 5 s work limit. A cut
    cannot reveal features entirely between samples.

    閉じた輪の対向する接点で内接円の最小・最大直径を測る。接点、円の中心、直径のラベルを返す。
    材料内の円の中心から二接点への開きが ``opposite_deg`` 以上なら対象とし、凹角の接点にも同じ規則を使う。
    接触角が閾値をまたぎ得る場合は、先端と先端以外の最小円を誤差幅に含めることがある。
    密な円管では凸包上の推定接点を返すことがある。雑音下で先端を除外できなければ最小値の区間はゼロまで含める。
    ``dimension`` は肉厚と中実形状の幅を区別する。``step_mm`` は互換用で、探索は辺上の区間全体を扱う。
    ``noise_mm`` は座標ごとの点雑音の標準偏差。``chord_error_mm`` はメッシュの弦の最大矢高。
    雑音を推定できない場合は値の指定が必要。未観測の角は両側の平面を交差させ、誤差幅に弦と角の範囲を含める。
    解像できる曲げ板の肉厚は、円弧の点が欠けても対向する接線連続面から求める。
    厚さは対向する壁に接する内接円の直径で、テーパー壁や枠の角では中心線に垂直な距離と異なる。
    平坦部や角のバリは位置と高さを返す。角のバリの ``kind`` は ``corner`` または ``possible_corner``。
    バリを含む最小値と、周囲の平面を延長したバリを除く最小値を別に返す。鋭角で対向面があれば先端の下限はゼロ。
    点雑音と、外周・穴・島・丸い端部の円弧から得た弦の矢高を、成分ごとの誤差幅に別々に含める。
    円弧の間隔を解像できない場合や小円弧の仮定が使えない場合は ``chord_error_mm`` を指定する。
    バリの側面が解像しない場合は最小値の下限にゼロを含める。
    角の立った形では、ごく小さな雑音(0.002 mm 以下)でも最小の厚さの幅がゼロまで広がる事がある。最大の厚さはほぼ変わらない。
    解像した平板では独立な点雑音を平均する。バリ、相関する誤差、未解像の角は精度を制限する。
    長く欠けた角の推定には隣接する両方の平面の標本が必要。最小・最大の接点を支える角が未確定なら
    ``ValueError``。対向面や輪の包含関係が変わる場合は測れない。探索時間は最大 5 秒。未観測の形状は測れない。
    """
    op = "section_wall_thickness"
    angle = math.radians(_number(opposite_deg, op, "opposite_deg", 0, 180, positive=True))
    step = None if step_mm is None else _number(step_mm, op, "step_mm", 0, positive=True)
    section = _section(rings, noise_mm, op, chord_error_mm)
    if section.source == "unavailable":
        raise ValueError(f"{op}: point noise cannot be estimated. Supply noise_mm or more samples along the faces")
    plate = _flat_plate_wall(section, angle)
    if plate is not None:
        return {**_wall_result(section, step, "shape_width", *plate), "burrs": []}
    model = _wall_model(section, op)
    if section.repaired or sum(map(len, model)) >= 384:
        tube = _noisy_round_tube(section, angle, step)
        if tube is not None:
            return tube
    model = [r if ccw != hole else r[::-1] for r, ccw, hole in zip(model, section.ccw, section.hole)]
    low, high = (math.inf, None), (-math.inf, None)
    numerical = np.zeros(2)
    tested = accepted = 0
    component_extrema = []
    corner_allowance = np.zeros(2)
    all_walls = True
    burrs = []
    sharp_tip = None
    # 雑音で交差した短いループを除いた箇所も、バリの先端を確定できない。
    # A noise-sized loop removed during repair can conceal a pointed burr.
    possible_tip = section.repaired
    clean_min, clean_numeric = math.inf, 0.
    for i in np.flatnonzero(~section.hole):
        ids = [i, *np.flatnonzero(section.parent == i)]
        part = [model[j] for j in ids]
        sag = round_sag = 0.
        clean_part = []
        has_burr = False
        for j, outline in zip(ids, part):
            raw = section.rings[j] if section.ccw[j] != section.hole[j] else section.rings[j][::-1]
            tip = _wall_sharp_tip(outline, angle)
            if tip is not None:
                if section.sigma:
                    possible_tip = True
                else:
                    sharp_tip = tip
            cleaned, defects = _wall_burrs(outline, section, angle)
            plate_outline = len(part) == 1 and section.parent[j] < 0
            corner_burr = _wall_corner_burr(raw, section, angle) if plate_outline and not defects else None
            if corner_burr is not None:
                cleaned, where, height, resolved = corner_burr
                has_burr = True
                burrs.append({"ring": int(j), "kind": "corner" if resolved else "possible_corner",
                              "at_mm": section.xy(where), "height_mm": section.mm(height),
                              "height_uncertainty_mm": section.mm(4*section.point_u)})
                possible_tip |= bool(section.sigma)
            clean_part.append(cleaned)
            for where, height, sharp in defects:
                has_burr = True
                burrs.append({"ring": int(j), "at_mm": section.xy(where), "height_mm": section.mm(height),
                              "height_uncertainty_mm": section.mm(2*section.point_u)})
                if len(sharp):
                    sharp_tip = sharp[0]
            possible_tip |= bool(defects) and bool(section.sigma)
            if not defects and section.sigma:
                flats = len(outline) == 4 and tip is None
                possible_tip |= (_wall_tip_can_change_minimum(outline, angle, section)
                                 or _wall_tip_can_change_minimum(raw, angle, section, supported_flats=flats))
        sheet = _bend_wall(section, section.rings[i], part[0]) if len(part) == 1 and not has_burr else None
        all_walls &= len(part) > 1 or sheet is not None
        if sheet is None:
            limits, bounds, count, valid = _wall_extrema(part, angle)
            if not valid:
                raise ValueError(f"{op}: a part has no resolved opposite wall. Sample both faces or lower opposite_deg")
            corner_chords = [[] for _ in part]
            if sum(map(len, part)) < 1024:
                limits, bounds, corners_u, corner_chords, corner_tip = _corner_limits(
                    section, part, ids, angle, op, limits, bounds)
                corner_allowance = np.maximum(corner_allowance, corners_u)
                possible_tip |= corner_tip
            sag, round_sag = _wall_curve_sags(section, ids, part, corner_chords)
        else:
            limits, bounds, count, valid = sheet
        component_extrema.append((limits[0][0], limits[1][0], sag, round_sag))
        numerical = np.maximum(numerical, bounds)
        if has_burr:
            try:
                _repair_boundaries(clean_part, 0., op)
                parent, _, _ = _nesting(clean_part, op)
            except ValueError as exc:
                raise ValueError(f"{op}: cannot resolve the outline under the burr. Sample the adjoining faces") from exc
            if parent[0] != -1 or np.any(parent[1:] != 0):
                raise ValueError(f"{op}: removing the burr changes boundary topology. Sample the adjoining faces")
            clean_limits, clean_u, _, ok = _wall_extrema(clean_part, angle)
            if not ok:
                raise ValueError(f"{op}: cannot resolve opposite contacts without the burr. Sample both faces")
            clean_min = min(clean_min, clean_limits[0][0])
            clean_numeric = max(clean_numeric, clean_u[0])
        else:
            clean_min = min(clean_min, limits[0][0])
        tested += count
        accepted += valid
        if limits[0][0] < low[0]:
            low = limits[0]
        if limits[1][0] > high[0]:
            high = limits[1]
    angular = max(math.sin(angle/2)**2, _EPS)
    # 同じ湾曲輪郭にある二接点には、対向二壁より大きな弦誤差が伝わる。
    # Two contacts on one rounded outline amplify the sag more than opposite walls do.
    boundary = (2*(section.chord+section.quantization)+128*section.rounding)/angular
    noise = (section.sigma/angular)*np.array([7.4, 4.8] if section.source == "declared" else [8., 5.4])
    errors = boundary+noise+numerical+corner_allowance
    if sharp_tip is not None:
        low = 0., (sharp_tip, sharp_tip, sharp_tip)
    unresolved_tip = possible_tip and (section.sigma > 0 or sharp_tip is None)
    minima, maxima, sags, round_sags = np.asarray(component_extrema).T
    sag_u = np.maximum(sags, section.chord)/angular
    chord_u = section.chord/angular
    if not unresolved_tip and sharp_tip is None and np.any(minima <= errors[0]):
        raise ValueError(f"{op}: the thinnest wall is within uncertainty. Improve point accuracy or use a finer CAD mesh")
    # 矢高はその成分の極値だけに加え、全成分の区間から全体の極値を囲む。
    # Propagate round sag on its own component before combining the extrema intervals.
    round_u = 2*(np.maximum(sag_u, round_sags/max(2*math.sin(angle/4)**2, _EPS))-chord_u)
    errors[0] += max(minima.min()-(minima-round_u).min(), (minima+round_u).min()-minima.min())
    errors[1] += max(maxima.max()-(maxima-round_u).max(), (maxima+round_u).max()-maxima.max())
    clean_error = errors[0]+clean_numeric+4*section.point_u/angular
    if unresolved_tip:
        # 細い突起の先端と、その形が解像しない場合の壁の両方を含める。
        # Include both a vanishing tip disk and the wall if that tip is unresolved.
        errors[0] = max(errors[0], low[0], high[0]+errors[1]-low[0])
    dimension = "wall_thickness" if all_walls else "shape_width"
    result = _wall_result(section, step, dimension, (low, high), errors, tested, accepted)
    result["burrs"] = burrs
    if burrs:
        result["min_with_burr_mm"] = result["min_mm"]
        result["min_without_burr_mm"] = section.mm(clean_min)
        result["uncertainty"]["min_with_burr_mm"] = result["uncertainty"]["min_mm"]
        result["uncertainty"]["min_without_burr_mm"] = section.mm(clean_error)
    return result


def _fit_influence(jac, gradients):
    """Sensitivity to each residual row. / 各残差行に対する感度。"""
    try:
        u, singular, v = np.linalg.svd(jac, full_matrices=False)
    except np.linalg.LinAlgError as exc:
        raise ValueError("Dimension fit failed to resolve the geometry") from exc
    if len(singular) < jac.shape[1] or singular[-1] <= 64*_EPS*singular[0]:
        raise ValueError("Dimension fit needs more independent points on the feature")
    return ((gradients @ v.T)/singular) @ u.T


def _residual_error(influence, section, model_error, chord):
    factor = 4. if chord is not None or section.source == "estimated" else 3.6
    bias = (section.chord if chord is None else chord) + 32*section.rounding + section.quantization + model_error
    return factor*section.sigma*np.linalg.norm(influence, axis=1) + bias*np.sum(np.abs(influence), axis=1)


def _fit_error(jac, gradients, section, *, model_error=0., chord=None):
    """Propagate fit residuals into the requested dimensions. / 当てはめの残差を各寸法の誤差に伝える。"""
    return _residual_error(_fit_influence(jac, gradients), section, model_error, chord)


def _circle(points, section):
    """Fit the vertices to a circle. / 頂点に円を当てはめる。"""
    _check_budget()
    fit = fit_circle(points)
    c, r = np.array([fit["cy"], fit["cx"]]), fit["r"]
    if fit["rms"] > section.rounding:
        from scipy.optimize import least_squares

        def evaluate(x, *, jacobian=False):
            _check_budget()
            displacement = points-x[:2]
            distance = _norm(displacement)
            if jacobian:
                return np.column_stack([-displacement/np.maximum(distance, _EPS)[:, None], -np.ones(len(points))])
            return distance-x[2]

        # 初期値と微分を再利用して、密な穴輪郭での探索量を減らす。
        # Reuse the initial fit and exact Jacobian to limit work on dense bore outlines.
        evaluations = min(100, max(12, 1_600_000//len(points)))
        result = least_squares(evaluate, [*c, r], method="lm", max_nfev=evaluations,
                               jac=lambda x: evaluate(x, jacobian=True), ftol=1e-12, xtol=1e-12, gtol=1e-12)
        c, r = result.x[:2], float(result.x[2])
        if not result.success or not 0. < r <= 1e6*_norm(np.ptp(points, axis=0)):
            raise ValueError("Circle fit did not converge")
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


@dataclass
class _Line:
    start: int
    end: int
    p: np.ndarray
    u: np.ndarray
    angle_u: float


def _line_fit(points, i, j, section):
    """Fit the interior of a straight span. / 直線区間の内側を当てはめる。"""
    p = points[i:j+1]
    edge = p[-1]-p[0]
    length = _norm(edge)
    x = (p-p[0]) @ (edge/length)
    core = p[(x > .08*length) & (x < .92*length)]
    if len(core) < 3 or _norm(core[-1]-core[0]) < .5*length:
        core = p
    c = core.mean(axis=0)
    _, _, axes = np.linalg.svd(core-c, full_matrices=False)
    u = axes[0] if axes[0] @ edge > 0 else -axes[0]
    precision = float(np.linalg.norm((core-c) @ u))
    angle_u = (section.point_u + section.chord)/max(precision, _EPS)
    return _Line(i, j, c, u, angle_u)


def _sheet_ends(ring, section, tol):
    """Find short connections between opposing flats. / 対向する直線を結ぶ短い端面を探す。"""
    ring, idx = _cycle_simplify(ring, max(tol, 5.1*section.sigma))
    p = ring[idx]
    edge = np.roll(p, -1, axis=0)-p
    length = _norm(edge)
    u = edge/length[:, None]
    indices = np.arange(len(p))
    ends = []
    for span in range(1, min(8, len(p)-1)):
        after = (indices+span+1) % len(p)
        bridge = p[after]-np.roll(p, -1, axis=0)
        t = np.abs(_cross(u, bridge))
        flank = np.minimum(length, length[after])
        axial = np.abs(np.sum(bridge*u, axis=1))
        dot = np.sum(u*u[after], axis=1)
        path = sum(np.roll(length, -k) for k in range(1, span+1))
        keep = ((dot < -.94) & (flank > .55*t) & (t > 2*section.point_u)
                & (axial < 1.7*t) & (path < 3.6*t))
        candidates = np.flatnonzero(keep)
        if len(ends)+len(candidates) > 512:
            _check_budget("too many possible sheet ends")
        for k in candidates:
            score = 6*(1+dot[k]) + .35*axial[k]/t[k] + path[k]/t[k] + .1*t[k]/flank[k]
            ends.append((score, (k+1) % len(p), int(after[k]), float(t[k])))
    pairs = []
    for i, (s, a, b, t) in enumerate(ends):
        _check_budget()
        for q, c, d, t2 in ends[i+1:]:
            offsets = np.array([b, c, d])-a
            b1, c1, d1 = offsets % len(p)
            if 0 < b1 < c1 < d1:
                pairs.append((s+q+2*abs(t-t2)/max(t, t2), a, b, c, d, t, t2))
    if not pairs:
        raise ValueError("bent_sheet: cannot identify two square sheet ends. "
                         "Sample across both end faces between the corners and along their adjoining flats")
    _, a, b, c, d, t1, t2 = min(pairs)

    def path(i, j):
        start, stop = idx[i], idx[j]
        return ring[np.arange(start, start+(stop-start) % len(ring)+1) % len(ring)]

    pa, pb, end1, end2 = path(b, c), path(d, a)[::-1], path(a, b), path(c, d)
    if tuple(end1.mean(axis=0)) > tuple(end2.mean(axis=0)):
        return pa[::-1], pb[::-1], end2, end1, t2, t1
    return pa, pb, end1, end2, t1, t2


def _sheet_flats(p, t, section, tol):
    """Seed the fit from straight spans on one face. / 片面の直線区間で当てはめの初期値を作る。"""
    ids = _simplify(p, tol)
    lengths = _norm(np.diff(p[ids], axis=0))
    before, after = np.r_[np.inf, lengths[:-1]], np.r_[lengths[1:], np.inf]
    good = ((lengths > 1.65*np.maximum(before, after)) & (lengths > .7*t)) | (
            (lengths > 1.7*np.minimum(before, after)) & (lengths > 2*t))
    good[[0, -1]] = True
    spans = []
    for k in np.flatnonzero(good):
        i, j = ids[k:k+2]
        if spans:
            first, last = spans[-1]
            v = p[j]-p[first]
            if _norm(v) > _EPS and np.max(np.abs(_cross(p[first:j+1]-p[first], v/_norm(v)))) <= 1.3*tol:
                spans[-1] = (first, j)
                continue
        spans.append((i, j))
    return [_line_fit(p, i, j, section) for i, j in spans]


def _intersection(p, u, q, v):
    return p + u*(_cross(q-p, v)/_cross(u, v))


def _seed_radius(p, a, b, turn, section):
    """Infer a radius from samples and the two tangents. / 点と二本の接線から初期半径を求める。"""
    corner = _intersection(a.p, a.u, b.p, b.u)
    s = math.copysign(1., turn)
    v = s*_left(a.u+b.u)/(1+a.u @ b.u)
    q = p[a.end:b.start+1]-corner
    noise = max(section.sigma, section.quantization)
    inside = (s*_cross(a.u, q) > noise) & (s*_cross(b.u, q) > noise)
    q = q[inside]
    if not len(q):
        return 0.
    qv = q @ v
    d = (v @ v)-1
    r = (qv + np.sqrt(np.maximum(0., qv*qv-d*np.sum(q*q, axis=1))))/d
    return max(0., float(np.median(r)))


def _two_corner_end(cap, flanks, direction, thickness, section):
    """Bound a square end from two corner samples. / 二つの角の標本から直角の端面を囲む。"""
    if len(cap) != 2:
        return None
    # 角を除いても両側の面が解像していなければ、閉鎖辺か端面か判断できない。
    # Require independent support on both flats before treating their sharp turns as corners.
    if any(len(points) < 3 for points, _ in flanks):
        return None
    band = 2*section.point_u
    gaps = []
    for points, line in flanks:
        departure = points[1]-points[0]
        length = _norm(departure)
        if (abs(_cross(direction, departure))+band >= length/2
                or abs(_cross(line.u, points[0]-line.p)) > band+_norm(points[0]-line.p)*line.angle_u):
            return None
        if _norm(points[-1]-points[1]) <= band:
            return None
        gaps.append(length)
    axial = abs((cap[1]-cap[0]) @ direction)
    direction_u = sum(line.angle_u for _, line in flanks)
    if band >= thickness/4 or axial > band+thickness*direction_u:
        return None
    # 端面の内点がないので角から最寄り標本までの範囲も加える。
    # With no interior cap samples, include the local gap to the nearest flank sample.
    return axial+band+thickness*direction_u+max(gaps)+section.chord


def _sheet_seed(r, section, thickness_tol, straight_tol, *, resolve_ends=False):
    tol = max(4.2*section.sigma, 32*section.rounding, 2*section.quantization)
    a, b, cap1, cap2, t1, t2 = _sheet_ends(r, section, tol)
    t0 = (t1+t2)/2
    if abs(t1-t2) > thickness_tol*t0 + 5*section.point_u:
        raise ValueError("bent_sheet: thickness varies between the cut ends. Isolate a constant-thickness sheet")
    la, lb = [_sheet_flats(p, t0, section, tol) for p in (a, b)]
    if len(la) != len(lb):
        la, lb = (la[0], la[-1]), (lb[0], lb[-1])
    if len(la) < 2 or any(lines[0] is lines[-1] for lines in (la, lb)):
        raise ValueError("bent_sheet: need at least two paired straight legs around a resolved bend. "
                         "For a sharp corner, measure the legs directly and use the drawing or CAD flat pattern")
    centres, directions, offsets = [], [], []
    for fa, fb in zip(la, lb):
        d = abs(math.atan2(_cross(fa.u, fb.u), fa.u @ fb.u))
        if d > straight_tol + 1.7*(fa.angle_u+fb.angle_u):
            raise ValueError("bent_sheet: paired leg faces are not parallel. Sample both faces or check thickness variation")
        u = fa.u+fb.u
        u /= _norm(u)
        directions.append(u)
        centres.append((fa.p+fb.p)/2)
        offsets.append(abs(_cross(u, fa.p-fb.p)))
    t = float(np.mean(offsets))
    if t <= 2*section.point_u or np.ptp([t1, t2, *offsets]) > thickness_tol*t + 5*section.point_u:
        raise ValueError("bent_sheet: thickness varies between legs and ends. Isolate a constant-thickness sheet")
    turns, radii, first, last = [], [], [], []
    for i, (u, v) in enumerate(zip(directions, directions[1:])):
        theta = math.atan2(_cross(u, v), u @ v)
        if math.pi-abs(theta) <= 2*(la[i].angle_u+lb[i].angle_u+la[i+1].angle_u+lb[i+1].angle_u) + _EPS:
            raise ValueError("bent_sheet: a virtual sharp is unresolved at a 180-degree return. Measure tangent lengths directly")
        if abs(theta) <= max(1e-4, straight_tol):
            raise ValueError("bent_sheet: the angle is within direction uncertainty. Sample longer straight faces")
        ra, rb = (_seed_radius(p, lines[i], lines[i+1], theta, section) for p, lines in ((a, la), (b, lb)))
        if ra > rb:
            ra, rb = rb, ra
        r0 = max(0., .5*(ra+rb-t)) if ra else max(0., rb-t)
        vertex = _intersection(centres[i], u, centres[i+1], v)
        end_dist = min((vertex-centres[i]) @ u, (centres[i+1]-vertex) @ v)
        setback = math.tan(abs(theta)/2)
        mid = min(r0+t/2., max(t/2., end_dist/setback))
        radii.append(mid-t/2.)
        turns.append(theta)
        last.append(vertex-mid*setback*u)
        first.append(vertex+mid*setback*v)
    u0, u1 = directions[0], directions[-1]
    start = centres[0] + u0*float(np.min((cap1-centres[0]) @ u0))
    stop = centres[-1] + u1*float(np.max((cap2-centres[-1]) @ u1))
    lengths = [max(float((q-p) @ u), _EPS) for p, q, u in zip([start, *first], [*last, stop], directions)]
    ends = []
    for i, (cap, c, u) in enumerate(((cap1, start, -u0), (cap2, stop, u1))):
        relative = cap-c
        axial = relative @ u
        transverse = relative @ _left(u)
        mid = np.abs(transverse) < .4*t
        at_end = np.abs(axial) <= 1.5*section.point_u + section.chord
        usable = mid & at_end
        # 直線の端面は矢高に頼らず、板厚を横切る内点で裏付ける。
        # A straight end needs interior evidence across the thickness within point error.
        on_face = np.abs(axial) <= 1.5*section.point_u
        across = relative[on_face] @ _left(u)
        measured = bool((mid & on_face)[1:-1].any() and np.ptp(across) > t/2)
        end_u = None
        if resolve_ends:
            terminal = 0 if i == 0 else -1
            flank_a, flank_b = la[terminal], lb[terminal]
            if len(cap) > 2:
                band = 2*section.point_u
                measured = False
                if mid[1:-1].any():
                    # 端面候補に入った側面の標本を除き、残りが板厚を横断するか確かめる。
                    # Trim inboard flank samples from the candidate cap, then require support across the sheet.
                    axial_u = band+t*(flank_a.angle_u+flank_b.angle_u)
                    face = mid | (axial >= np.median(axial[mid])-axial_u)
                    samples = cap[face]
                    span = np.ptp(axial[face])
                    chord = samples[-1]-samples[0]
                    chord_length = _norm(chord)
                    bow = _cross(chord, samples[1:-1]-samples[0])
                    across = transverse[face]
                    maximum_bow = np.max(np.abs(bow), initial=0.)
                    reaches_flanks = across.min() <= -.4*t and across.max() >= .4*t
                    # 角を欠く端面では、同じ標本間隔の半円が測定幅より深くたわむ必要がある。
                    # With corners missing, require enough span to resolve the sag of a semicircular cap.
                    first, last = across[0], across[-1]
                    semicircle_sag = np.max((across[1:-1]-first)*(last-across[1:-1]), initial=0.)/t
                    resolves_sag = (abs(last-first) > t/2
                                    and chord_length*(semicircle_sag-band) > maximum_bow)
                    measured = ((reaches_flanks or resolves_sag) and span <= axial_u
                                and maximum_bow <= chord_length*band
                                and np.linalg.norm(bow) <= (chord_length*math.sqrt(len(bow))
                                                           *(section.point_u+1.5*section.sigma)))
                    if measured:
                        usable = mid
                        end_u = span
            else:
                flanks = [(p[:line.end+1], line) if i == 0 else (p[line.start:][::-1], line)
                          for p, line in ((a, flank_a), (b, flank_b))]
                end_u = _two_corner_end(cap, flanks, u, t, section)
                measured = end_u is not None
        # 観測の打ち切り位置は当てはめの範囲にのみ使う / A clipped end only bounds the fitted outline.
        ends.append((cap[usable] if usable.any() else cap[at_end], measured, end_u, len(cap) == 2))
    return np.r_[start, math.atan2(u0[1], u0[0]), t, lengths, turns, radii], len(turns), ends


def _sheet_path(x, count):
    length = x[4:5+count]
    angle, rad = x[5+count:5+2*count], x[5+2*count:]
    direction = x[2]+np.r_[0., np.cumsum(angle)]
    u = np.column_stack([np.cos(direction), np.sin(direction)])
    return length, angle, rad, u, _left(u)


@dataclass
class _Face:
    a: np.ndarray
    b: np.ndarray
    label: int
    turn: float = 0.

    def at(self, f):
        if not self.turn:
            return self.a + f[:, None]*(self.b-self.a)
        theta = f*self.turn
        return self.a + np.cos(theta)[:, None]*self.b + np.sin(theta)[:, None]*_left(self.b)

    def closest(self, points):
        v = points-self.a
        if not self.turn:
            d = self.b-self.a
            f = np.clip(v @ d/max(d @ d, _EPS**2), 0., 1.)
            normal = np.broadcast_to(_left(d)/max(float(_norm(d)), _EPS), points.shape)
            sign = np.copysign(1., np.sum(v*normal, axis=1))
        else:
            r = float(_norm(self.b))
            a = self.b/r if r > _EPS else np.array([1., 0.])
            theta = np.arctan2(_cross(a, v), v @ a)
            f = theta/self.turn
            outside = (f < 0) | (f > 1)
            end = math.cos(self.turn)*a + math.sin(self.turn)*_left(a)
            f[outside] = (v[outside] @ (end-a) > 0).astype(float)
            turn_sign = math.copysign(1., self.turn)
            normal = -turn_sign*v/np.maximum(_norm(v), _EPS)[:, None]
            sign = -turn_sign*np.copysign(1., _norm(v)-r)
        difference = points-self.at(f)
        distance = _norm(difference)
        use = ((f == 0) | (f == 1)) & (distance > 32*_EPS)
        normal = np.where(use[:, None], sign[:, None]*difference/np.maximum(distance, _EPS)[:, None], normal)
        return sign*distance, f, normal


def _sheet_faces(x, count):
    length, angle, r, u, n = _sheet_path(x, count)
    half = x[3]/2
    p = x[:2].copy()
    faces = [_Face(p-half*n[0], p+half*n[0], -1)]
    for i in range(count+1):
        q = p + length[i]*u[i]
        for side in (-1, 1):
            faces.append(_Face(p+side*half*n[i], q+side*half*n[i], 0))
        if i < count:
            s = math.copysign(1., angle[i])
            centre = q+s*(r[i]+half)*n[i]
            for side in (-1, 1):
                radial = -s*(r[i]+half*(1-s*side))*n[i]
                faces.append(_Face(centre, radial, i+1 if side == s else count+i+1, angle[i]))
            p = centre-s*(r[i]+half)*n[i+1]
    faces.append(_Face(q-half*n[-1], q+half*n[-1], -2))
    return faces, (x[:2], q, u[0], u[-1])


def _cap_residual(ends, pose):
    a, b, u, v = pose
    return np.r_[(ends[0][0]-a) @ u, (ends[1][0]-b) @ v]


def _sheet_samples(x, count, points, ends=(), *, identify=False, derivative=False):
    """Closest residuals and derivatives on the fitted sheet. / 当てはめた板の最近点残差と微分。"""
    _check_budget()
    faces, pose = _sheet_faces(x, count)
    distances, parameters, normals = zip(*(face.closest(points) for face in faces))
    ds = np.asarray(distances)
    label = np.argmin(np.abs(ds), axis=0)
    ids = np.arange(len(points))
    residual = ds[label, ids]
    if identify:
        return (residual, np.array([face.label for face in faces])[label],
                np.asarray(parameters)[label, ids], np.asarray(normals)[label, ids])
    if not derivative:
        return np.r_[residual, _cap_residual(ends, pose)]
    # 最近点の位置は接線方向に動く。微分は法線方向への形の変化で求める。
    # Differentiating the geometry at a fixed closest parameter gives the normal derivative.
    rows = [np.flatnonzero(label == j) for j in range(len(faces))]
    columns = []
    step = 1e-6
    for dx in np.eye(len(x))*step:
        _check_budget()
        above, forward = _sheet_faces(x+dx, count)
        below, backward = _sheet_faces(x-dx, count)
        col = np.empty(len(points))
        for j, ids in enumerate(rows):
            f = parameters[j][ids]
            delta = below[j].at(f)-above[j].at(f)
            col[ids] = np.sum(normals[j][ids]*delta, axis=1)
        columns.append(np.r_[col, _cap_residual(ends, forward)-_cap_residual(ends, backward)]/(2*step))
    return np.column_stack(columns)


def _developed_length_error(influence, points, normals, ends, pose, section, model_error):
    """Propagate the joint point error of contour and cap residuals. / 輪郭と端面で共有する点の誤差を伝える。"""
    cap_a, cap_b = (end[0] for end in ends)
    _, _, u, v = pose
    samples = np.vstack([points, cap_a, cap_b])
    axes = np.vstack([normals, np.broadcast_to(u, cap_a.shape), np.broadcast_to(v, cap_b.shape)])
    unique, owners = np.unique(samples, axis=0, return_inverse=True)
    # 同じ点の二つの射影を足してから独立な点の誤差を合成する。
    # Sum coordinate sensitivities at each reused sample before combining independent points.
    joint = np.zeros_like(unique)
    np.add.at(joint, owners.ravel(), influence[:, None]*axes)
    bias = section.chord + 32*section.rounding + section.quantization + model_error
    factor = 4. if section.source == "estimated" else 3.6
    return factor*section.sigma*np.linalg.norm(joint) + bias*np.sum(np.abs(influence))


def _drawing_dimensions(x, count, k):
    lengths, turns, inner, _, _ = _sheet_path(x, count)
    t = x[3]
    theta = np.abs(turns)
    inner_set = inner*np.tan(theta/2)
    outer_set = (inner+t)*np.tan(theta/2)
    return np.r_[t, theta, inner, inner+t, lengths,
                 lengths+np.r_[0., inner_set]+np.r_[inner_set, 0.],
                 lengths+np.r_[0., outer_set]+np.r_[outer_set, 0.],
                 x[2]+np.r_[0., np.cumsum(turns)], lengths.sum()+theta @ (inner+k*t)]


def _solve_sheet(x, count, points, ends):
    from scipy.optimize import least_squares

    turn = x[5+count:5+2*count]
    lower = np.r_[[-np.inf]*3, np.full(count+2, _EPS), np.where(turn > 0, _EPS, -math.pi+_EPS), np.zeros(count)]
    upper = np.r_[[np.inf]*(count+5), np.where(turn > 0, math.pi-_EPS, -_EPS), np.full(count, np.inf)]
    try:
        fit = least_squares(_sheet_samples, x, args=(count, points, ends), bounds=(lower, upper), max_nfev=80,
                            jac=lambda *args: _sheet_samples(*args, derivative=True),
                            gtol=1e-15, ftol=1e-12, xtol=1e-13)
    except (ValueError, np.linalg.LinAlgError) as exc:
        raise ValueError("bent_sheet: cannot fit a connected sheet with resolved tangent bends. "
                         "For a sharp corner, measure the legs directly and use the drawing or CAD flat pattern") from exc
    return fit, float(np.sqrt(np.mean(fit.fun**2)))


def _unsupported_sheet_flat(x, count, ring, point_u):
    """Find an unsupported flat between same-sign turns. / 同方向の曲げの間の未観測直線部を探す。"""
    length, turns, _, directions, normals = _sheet_path(x, count)
    faces, _ = _sheet_faces(x, count)
    for i in 1+np.flatnonzero(turns[:-1]*turns[1:] > 0.):
        _check_budget()
        for face in faces[1+4*i:3+4*i]:
            delta = ring-face.a
            along = delta @ directions[i]
            inside = (along > point_u) & (along < length[i]-point_u)
            samples = along[inside & (np.abs(delta @ normals[i]) <= point_u)]
            if len(samples) < 2 or np.ptp(samples) <= 2*point_u:
                return i
    return None


def _check_sheet_support(x, count, ring, section, rms, thickness_tol, straight_tol):
    """Check opposing flat spans and measured bend departures. / 対向平面の重なりと曲げの実測偏差を確認。"""
    faces, _ = _sheet_faces(x, count)
    observed_u = section.point_u + 128*section.rounding + 3*max(0., rms-section.sigma)
    band = observed_u + section.chord
    # 平行な二直線でも、観測区間が重ならなければ壁を挟まない。
    # Even two parallel lines do not bound a wall unless their observed spans overlap.
    observed = []
    for i in range(count+1):
        _check_budget()
        a, b = faces[1+4*i:3+4*i]
        length = float(_norm(a.b-a.a))
        axis = (a.b-a.a)/max(length, _EPS)
        low, high = 0., length
        flat_band = band
        if section.sigma:
            flat_band += min(thickness_tol*x[3], length*straight_tol)
        lines = []
        for side in (a, b):
            delta = ring-side.a
            along = delta @ axis
            across = _cross(axis, delta)
            use = np.flatnonzero((np.abs(across) <= flat_band) & (along >= -band) & (along <= length+band))
            if len(use) > 1:
                first, last = use[np.argmin(along[use])], use[np.argmax(along[use])]
                if abs(across[last]-across[first]) <= 2*band + straight_tol*(along[last]-along[first]):
                    low, high = max(low, along[first]), min(high, along[last])
                    line = _observed_flat_line(ring, along, use, side.a, axis, band, straight_tol, section)
                    lines.append((*line, ring[first], ring[last]))
                    continue
            high = -math.inf
        if high-low <= 2*band:
            raise ValueError("bent_sheet: no overlapping samples on opposing leg faces. "
                             "Sample both flats along the leg to distinguish the wall from a sharp corner diagonal")
        observed.append(lines)
    # 欠けた鋭い角の弦だけでは、円弧を観測したことにならない。
    # A chord across a missing sharp vertex is not evidence of an arc. Test the
    # observed departures themselves against point error, without adding between-sample sag.
    # 観測点の偏差には点の誤差を使い、標本間の矢高は加えない。
    residual, labels, fractions, _ = _sheet_samples(x, count, ring, identify=True)
    for i in range(count):
        sparse = 0
        for side in (0, 1):
            arc = faces[3+4*i+side]
            use = (labels == arc.label) & (fractions > 0.) & (fractions < 1.) & (np.abs(residual) <= 2*observed_u)
            points = ring[use]
            (a, d, au, _, last), (b, e, bu, first, _) = observed[i][side], observed[i+1][side]
            sign = math.copysign(1., arc.turn)
            departure = ((sign*_cross(d, points-a) > observed_u+au*_norm(points-a)) &
                         (sign*_cross(e, points-b) > observed_u+bu*_norm(points-b)))
            if not departure.any():
                continue
            # 両端も実測点を使う。弦や鋭い角を円弧に当てはめても丸みの証拠にはならない。
            # Use observed endpoints so a fitted arc alone cannot supply its own curvature evidence.
            delta, fraction, _ = arc.closest(ring)
            near = np.flatnonzero(np.abs(delta) <= 2*observed_u)
            path = near[np.lexsort((np.abs(delta[near]), fraction[near]))]
            start, end = last, first
            if len(path) >= 3:
                start = ring[path[0]]
                end = ring[path[np.argmax(fraction[path])]]
            chord = end-start
            off = -sign*_cross(chord, points-start)
            along = (points-start) @ chord
            if np.any(departure & (off > 2*observed_u*_norm(chord)) & (along > 0.) & (along < chord @ chord)):
                if len(path) >= 3:
                    break
                sparse += 1
        else:
            if sparse < 2:
                raise ValueError(_SHARP_SHEET)


def _observed_flat_line(ring, along, use, origin, axis, band, straight_tol, section):
    """Find an independent line on the flat. / 平面の直線を独立に求める。"""
    if section.sigma:
        order = use[np.argsort(along[use])]
        line = _line_fit(ring[order], 0, len(order)-1, section)
        return line.p, line.u, line.angle_u
    present = np.zeros(len(ring), dtype=bool)
    present[use] = True
    j = np.flatnonzero(present & np.roll(present, -1))
    k = (j+1) % len(ring)
    edges = ring[k]-ring[j]
    length = _norm(edges)
    near = (length > 2*band) & (np.abs(_cross(edges, axis)) <= 2*band+length*straight_tol)
    if not near.any():
        return origin, axis, 0.
    middle = (along[use].min()+along[use].max())/2
    distance = np.abs((along[j]+along[k])/2-middle)
    i = int(np.argmin(np.where(near, distance, math.inf)))
    v = edges[i]/length[i]
    return ring[j[i]], math.copysign(1., v @ axis)*v, 0.


def _check_bend_thickness(arcs, ring, labels, fractions, thickness, tolerance, section):
    """Check the local radial gap independently of the shared fit. / 曲げの局所肉厚を共通の当てはめとは独立に調べる。"""
    values, errors, variation = [], [], []
    for arc in sorted(arcs, key=lambda face: _norm(face.b)):
        use = (labels == arc.label) & (fractions > .15) & (fractions < .85)
        f = fractions[use]-.5
        if not len(f):
            return 0.
        # 各面の中心角での半径を独立に推定し、曲げの中央で厚さを比較する。
        # Compare the two levels at mid-bend, allowing a local slope and curvature on each face.
        weight = np.full(len(f), 1/len(f))
        if len(f) >= 3 and f.min() < 0. < f.max():
            design = np.column_stack([np.ones(len(f)), f, f*f])
            middle = np.linalg.pinv(design)[0]
            if np.max(np.abs(middle)) <= 1.:
                weight = middle
        radial = _norm(ring[use]-arc.a)
        values.append(float(weight @ radial))
        errors.append(float(weight @ weight))
        variation.append(np.max(np.abs(radial-values[-1])))
    measured = values[1]-values[0]
    noise = 4*section.sigma*math.sqrt(sum(errors))
    bound = noise+2*section.quantization+128*section.rounding
    if thickness-measured > max(tolerance*thickness, bound):
        raise ValueError(f"bent_sheet: thickness varies at the bend. Mid-bend thickness is "
                         f"{section.mm(measured):.6g} mm ± "
                         f"{section.mm(bound+2*section.chord+sum(variation)):.6g} mm. "
                         "Use the measured bend thickness and a forming model for the flat pattern")
    return thickness-measured+bound if bound > tolerance*thickness and measured < thickness else 0.


def _fit_sheet(ring, section, thickness_tol, straight_tol, *, resolve_bends=False):
    """Fit the shared flat and arc model. / 平面と円弧の共通モデルを当てはめる。"""
    seed, count, ends = _sheet_seed(ring, section, thickness_tol, straight_tol, resolve_ends=resolve_bends)
    points = ring if section.sigma else _collinear(ring)
    if count > 24 or len(points)*(count+1) > 250_000:
        _check_budget("too many samples and bends for the sheet fit")
    fit, rms = _solve_sheet(seed, count, points, ends)
    while resolve_bends and count > 1:
        support_u = section.point_u + 3*max(0., rms-section.sigma)
        i = _unsupported_sheet_flat(fit.x, count, ring, support_u)
        if i is None:
            break
        lengths, turns, radii, _, _ = _sheet_path(fit.x, count)
        angle = turns[i-1]+turns[i]
        message = "bent_sheet: adjacent bends lack a resolved intervening flat. Sample both faces of the flat"
        if abs(angle) >= math.pi-_EPS:
            raise ValueError(message)
        # 弦を中間直線と誤認した場合、一つの円弧で同じ観測を説明できるか確認する。
        # Test a single arc when a chord creates an unsupported straight segment.
        radius = (np.abs(turns[i-1:i+1]) @ radii[i-1:i+1] + lengths[i])/abs(angle)
        reduced = np.r_[fit.x[:4], np.delete(lengths, i), turns[:i-1], angle, turns[i+1:],
                        radii[:i-1], radius, radii[i+1:]]
        try:
            trial, error = _solve_sheet(reduced, count-1, points, ends)
        except ValueError as exc:
            raise ValueError(message) from exc
        if error > rms+section.sigma+section.quantization+128*section.rounding:
            raise ValueError(message)
        fit, rms, count = trial, error, count-1
    faces, _ = _sheet_faces(fit.x, count)
    residual, labels, fractions, _ = _sheet_samples(fit.x, count, ring, identify=True)
    thickness_u = max(_check_bend_thickness(faces[3+4*i:5+4*i], ring, labels, fractions, seed[3], thickness_tol, section)
                      for i in range(count))
    if resolve_bends and thickness_u:
        raise ValueError("bent_sheet: cannot resolve constant thickness at the bend within point uncertainty. "
                         "Measure both curved faces with better point accuracy")
    budget = 1.7*section.sigma + section.chord + 128*section.rounding + section.quantization
    allowance = min(thickness_tol*fit.x[3]/6, straight_tol*float(np.median(fit.x[4:5+count]))/6)
    # 直線上の点を間引いて当てはめても、元の全標本で円弧との距離を照合する。
    # A fit seeded with collinear points removed must still agree with every original sample.
    max_residual = max(np.max(np.abs(fit.fun)), np.max(np.abs(residual)))
    if not fit.success or rms > budget+allowance or max_residual > 2.5*budget+8*allowance:
        raise ValueError("bent_sheet: the outline does not fit paired tangent bends and square ends. "
                         "A sharp corner supplies no measured arc for the bend allowance. "
                         "Use the drawing or CAD flat pattern for sharp corners, or sample the curved faces and ends")
    _check_sheet_support(fit.x, count, ring, section, rms, thickness_tol, straight_tol)
    return fit, seed, count, ends, points, rms, thickness_u


def _arc_clearance(radius, turn, fraction):
    """Distance to the nearer tangent of a bend. / 曲げ円弧の近い方の接線までの距離。"""
    return 2*radius*np.sin(turn*np.minimum(fraction, 1-fraction)/2)**2


def _bend_wall(section, ring, polygon):
    """Use the resolved sheet surfaces for disk extrema. / 解像した曲げ板の実面で円の極値を求める。"""
    if not 6 <= len(polygon) <= 512:
        return None
    edge = np.roll(polygon, -1, axis=0)-polygon
    if not np.any(_cross(np.roll(edge, 1, axis=0), edge) < -32*_EPS):
        return None
    try:
        fit, seed, count, _, points, rms, thickness_u = _fit_sheet(ring, section, .05, math.radians(.05))
        grad = np.zeros((1, len(fit.x)))
        grad[0, 3] = 1.
        uncertainty = _fit_error(fit.jac, grad, section, model_error=3*max(0., rms-section.sigma))[0]
    except ValueError:
        return None
    thickness = float(fit.x[3])
    residual, labels, fractions, _ = _sheet_samples(fit.x, count, points, identify=True)
    if np.max(np.abs(residual)) > 2*section.point_u + section.chord + 128*section.rounding:
        return None
    on_arc = labels > 0
    observed = (labels[on_arc]-1) % count
    _, turns, radii, _, _ = _sheet_path(fit.x, count)
    radii = radii[observed] + (labels[on_arc] > count)*thickness
    resolved = _arc_clearance(radii, turns[observed], fractions[on_arc]) > section.point_u
    if len(np.unique(observed[resolved])) != count:
        return None
    uncertainty += abs(thickness-seed[3])/2 + 2*rms + thickness_u
    if uncertainty >= thickness:
        return None
    faces, _ = _sheet_faces(fit.x, count)
    sides = [faces[1:-1:2], faces[2:-1:2]]
    paths = []
    for side in sides:
        samples = [f.at(np.linspace(0., 1., max(1, math.ceil(16*abs(f.turn))), endpoint=False)) for f in side]
        paths.append(np.vstack([*samples, side[-1].at(np.array([1.]))]))
    profile = np.vstack([paths[0], paths[1][::-1]])
    try:
        _repair_boundaries([profile], 0., "section_wall_thickness")
    except ValueError:
        return None
    for i, (a, b) in enumerate(zip(*sides), start=1):
        p, q = (f.at(np.array([.5]))[0] for f in (a, b))
        c = (p+q)/2
        if all(abs(f.closest(c[None])[0][0]) >= thickness/2-128*_EPS for f in faces):
            disk = thickness, (c, p, q)
            return [disk, disk], (uncertainty, uncertainty), i, 1
    return None


@_bounded_section
def bent_sheet(rings, *, thickness_tol: float = 0.05, k_factor: float | None = None,
               straight_tol_deg: float = 0.05, noise_mm: float | None = None,
               chord_error_mm: float = 0.) -> dict:
    """丸い曲げの展開長を測る。鋭角の板は図面・CAD で展開する。 / Unfold round bends. Use drawings or CAD for sharp corners.

    Supply one closed section ring in mm or a closed ``mesh_cut_by_plane`` result.
    Samples may miss the corners. The model fits both square ends, each flat, and
    paired tangent arcs of a common thickness. ``thickness_tol`` is fractional and
    ``straight_tol_deg`` checks paired directions. Each bend gives its angle and
    inner and outer radii. ``radius_source`` identifies a radius that needs the
    assumption of tangency to both flats. With ``k_factor`` in [0, 1], developed
    length includes the allowance at ``inner_radius_mm + k_factor*thickness_mm``.
    Sharp-cornered plates have no measured tangent arc for that allowance.
    Measure their straight legs directly and use the drawing or CAD flat pattern.
    If the bend measurements support thickness variation, use the measured
    thickness there and a forming model.

    ``noise_mm`` is the per-coordinate point standard deviation. Omit it to estimate
    noise or set it to zero when there is no point noise. Decimal file grids
    contribute a separate coordinate allowance, reported as ``rounding_mm``.
    Set ``chord_error_mm`` to the maximum boundary sag for a coarse mesh.
    ``uncertainty`` gives absolute half-widths. Separate bends in the same
    direction need a sampled flat between them. A square end can be resolved
    from face samples or two sharp corners with independently sampled adjoining
    flats. Corner-only ends have a wider uncertainty. Sample each end face
    between its corners if the developed length needs a narrow interval.
    Rounded or ambiguous
    closures give ``None`` for their leg lengths and developed length. Supply the
    untrimmed outline or leave crop closures open. A square crop with the same
    samples as a cut end is geometrically indistinguishable from it.
    Thickness remains available for a resolved outline. Invalid or ambiguous
    geometry, including an unresolved sharp bend or a 180-degree return, raises
    ``ValueError``. Sample opposing leg faces over a shared span and the curved
    face away from both flats.
    With point noise of 0.01 mm or more the developed length is declined more often.
    Large searches can refuse within the 5 s work limit.

    一定厚の曲げ板を二つの直角な端面、両側の直線、接線連続の円弧で当てはめる。角の点は不要。
    曲げ角、内外の半径、板厚、仮想交点と接点までの脚長にそれぞれ誤差幅を返す。
    鋭い角は接線連続の円弧を持たないため、展開長を返さない。脚を直接測り、図面または CAD の展開形状を使う。
    曲げ部の厚さの変化が観測できる場合は、その実測値と成形モデルを使う。
    ``radius_source`` は半径を決めるために二つの直線との接線条件が必要な場合に明示する。
    ``k_factor`` を指定すると展開長も求める。雑音がゼロでも、ファイルの十進格子による丸めを ``rounding_mm`` で返す。
    同方向の二つの曲げの間には観測した直線部が必要。端面は面上の実測点、または両側の直線と二つの鋭い角から求める。
    角だけから求めた端面は誤差幅を広げる。展開長の誤差幅を狭めるには端面の角の間も測る。
    丸みや不確かな閉鎖があれば、その脚長と展開長は ``None`` とする。
    同じ形の直角な切り抜きと端面は区別できないため、切り抜きのない輪郭を使うか切り抜き部を閉じない。
    向かい合う平面の観測区間が重ならない場合や、鋭い角と円弧を区別できない場合は ``ValueError``。
    点雑音が 0.01 mm 以上では、展開長を断る割合が増える。
    雑音は ``noise_mm``、弦の最大矢高は ``chord_error_mm``。探索時間は最大 5 秒。
    """
    op = "bent_sheet"
    thickness_tol = _number(thickness_tol, op, "thickness_tol", 0, 1)
    straight_tol = math.radians(_number(straight_tol_deg, op, "straight_tol_deg", 0, 90))
    k = None if k_factor is None else _number(k_factor, op, "k_factor", 0, 1)
    section = _section(rings, noise_mm, op, chord_error_mm)
    if len(section.rings) != 1:
        raise ValueError(f"{op}: a bent sheet section is one ring. Isolate one sheet without holes")
    fit, x, count, ends, points, rms, _ = _fit_sheet(section.rings[0], section, thickness_tol, straight_tol,
                                                    resolve_bends=True)

    values = _drawing_dimensions(fit.x, count, k or 0.)
    # 展開長・仮想交点にも相関を含める / Include covariance in developed length and virtual sharps.
    d = np.eye(len(fit.x))*1e-6
    gradients = np.column_stack([(_drawing_dimensions(fit.x+h, count, k or 0.) -
                                  _drawing_dimensions(fit.x-h, count, k or 0.))/(2e-6) for h in d])
    model_error = 3*max(0., rms-section.sigma)
    influence = _fit_influence(fit.jac, gradients)
    half = _residual_error(influence[:-1], section, model_error, None)
    half[0] = math.hypot(half[0], abs(fit.x[3]-x[3])/2)
    t = float(values[0])
    bends, bend_u, legs, leg_u = [], [], [], []
    _, labels, fractions, normals = _sheet_samples(fit.x, count, points, identify=True)
    steps = []
    end_measured = all(measured for _, measured, _, _ in ends)
    if not end_measured or any(corner_only for _, _, _, corner_only in ends):
        steps.append("Sample points across both end faces between the corners. "
                     "Corner-only ends can leave a wide interval for terminal leg lengths and developed length")
    flat_length = flat_error = None
    if k is not None and end_measured:
        flat_length = section.mm(values[-1])
        _, pose = _sheet_faces(fit.x, count)
        flat_error = section.mm(_developed_length_error(influence[-1], points, normals, ends, pose, section, model_error)
                                + sum(end[2] or 0. for end in ends))
    for i in range(count):
        ai, ri, ro = (1+i, 1+count+i, 1+2*count+i)
        theta, u_theta = float(values[ai]), float(half[ai])
        if theta <= u_theta or math.pi-theta <= u_theta or values[ro] <= half[ro]:
            raise ValueError(f"{op}: a bend is within fit uncertainty. Sample longer flats and both curved faces")
        # 弧が両接線から離れた位置で観測されることを確認する / Require arc evidence away from both tangents.
        on_arc = (labels == i+1) | (labels == count+i+1)
        radius = np.where(labels[on_arc] == i+1, values[ri], values[ro])
        f = fractions[on_arc]
        clearance = _arc_clearance(radius, theta, f)
        if not np.any(clearance > section.point_u):
            raise ValueError(f"{op}: a bend lacks resolved curved samples between the flats")
        source = "tangent-to-both-flats"
        inner = points[labels == i+1]
        if len(inner) >= 3 and values[ri] > section.point_u:
            try:
                _, rad, _, jac = _circle(inner, section)
                if _fit_error(jac, np.array([[0., 0., 1.]]), section)[0] <= .2*rad:
                    source = "arc"
            except ValueError:
                pass
        bends.append({"angle_deg": math.degrees(theta), "inner_radius_mm": section.mm(values[ri]),
                      "outer_radius_mm": section.mm(values[ro]), "radius_source": source})
        bend_u.append({"angle_deg": math.degrees(u_theta), "inner_radius_mm": section.mm(half[ri]),
                       "outer_radius_mm": section.mm(half[ro])})
    for i in range(count+1):
        j = 1+3*count+i
        ids = [j, j+count+1, j+2*(count+1), j+3*(count+1)]
        keys = ("straight_length_mm", "inside_length_mm", "outside_length_mm", "direction_deg")
        measured = (i != 0 or ends[0][1]) and (i != count or ends[1][1])
        cap_u = (ends[0][2] or 0.) if i == 0 else (ends[1][2] or 0.) if i == count else 0.
        legs.append(dict(zip(keys, [*(section.mm(values[k]) if measured else None for k in ids[:3]),
                                    math.degrees(values[ids[3]]) % 180.])))
        leg_u.append(dict(zip(keys, [*(section.mm(half[k]+cap_u) if measured else None for k in ids[:3]),
                                     math.degrees(half[ids[3]])])))
    return {"thickness_mm": section.mm(t), "rounding_mm": section.mm(section.quantization),
            "legs": legs, "bends": bends, "k_factor": k, "next_steps": steps,
            "flat_length_mm": flat_length, **section.noise(),
            "uncertainty": {"thickness_mm": section.mm(half[0]), "legs": leg_u, "bends": bend_u,
                            "flat_length_mm": flat_error}}
