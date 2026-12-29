"""Drawing dimensions of closed planar sections, in mm. / 閉じた平面断面を図面寸法で測る。

The rings are ordered boundary samples with implicit closure. Nesting alternates material and void.
点列は輪郭順で末尾と先頭を結ぶ。輪の入れ子の深さで材料と空隙を交互に決める。
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from geompred import _ring_distance, _sides, points_in_polygon
from measure import fit_circle, fit_circle_geometric
from planeconv import _area, _rings

__all__ = ["section_wall_thickness", "section_holes", "bent_sheet"]

_EPS = 64 * np.finfo(float).eps
_PAIR_BATCH = 1 << 16


def _norm(v):
    return np.hypot(v[..., 0], v[..., 1])


def _left(v):
    return np.stack([-v[..., 1], v[..., 0]], axis=-1)


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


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


def _validate_boundaries(rings, op):
    """Test non-adjacent segments with overlapping boxes. / 箱が重なる非隣接辺だけを検査。"""
    a = np.concatenate(rings)
    b = np.concatenate([np.roll(r, -1, axis=0) for r in rings])
    following = np.concatenate([np.roll(np.arange(len(r)), -1) - np.arange(len(r)) for r in rings])
    following += np.arange(len(a))
    if np.any((_sides(a, b, b[following]) == 0) & (np.sum((b-a)*(b[following]-b), axis=1) < 0)):
        raise ValueError(f"{op}: a ring doubles back on an edge. Supply a simple closed outline")
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    order = np.argsort(lo[:, 0], kind="stable")
    lo, hi = lo[order], hi[order]
    count = np.searchsorted(lo[:, 0], hi[:, 0] + _EPS, side="right") - np.arange(len(a)) - 1
    offsets = np.r_[0, np.cumsum(count)]
    first = 0
    while first < len(a):
        last = max(first + 1, np.searchsorted(offsets, offsets[first] + _PAIR_BATCH, side="right") - 1)
        i = np.repeat(np.arange(first, last), count[first:last])
        j = i + 1 + np.arange(len(i)) + offsets[first] - offsets[i]
        live = (lo[i, 1] <= hi[j, 1] + _EPS) & (lo[j, 1] <= hi[i, 1] + _EPS)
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
        if np.any(((s0*s1 < 0) & (s2*s3 < 0)) | near):
            raise ValueError(f"{op}: boundaries cross or touch. Supply simple rings with a gap between them")
        first = last


def _nesting(rings, op):
    """Find the immediate containing ring and material parity. / 直近の親と穴の偶奇を求める。"""
    _validate_boundaries(rings, op)
    areas = np.array([_area(r) for r in rings])
    if np.any(areas == 0):
        raise ValueError(f"{op}: a ring encloses zero area. Supply a closed outline with distinct sides")
    lo = np.array([r.min(axis=0) for r in rings])
    hi = np.array([r.max(axis=0) for r in rings])
    depth = np.zeros(len(rings), dtype=int)
    parent = np.full(len(rings), -1)
    for i, ring in enumerate(rings):
        possible = (np.abs(areas) > abs(areas[i])) & (lo <= lo[i]).all(axis=1) & (hi >= hi[i]).all(axis=1)
        containers = [j for j in np.flatnonzero(possible) if points_in_polygon(ring[0], rings[j]) == 1]
        depth[i] = len(containers)
        if containers:
            parent[i] = min(containers, key=lambda j: abs(areas[j]))
    return parent, depth % 2 == 1, areas > 0


def _estimated_noise(rings):
    """MAD of local cubic prediction residuals. / 局所三次補間残差の MAD から点の雑音を測る。"""
    residuals = []
    for r in rings:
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
        residuals.extend(np.abs(_cross(tangent[good], error)) / (_norm(tangent[good]) * np.sqrt(variance[good])))
    if len(residuals) < 12:
        return None
    sigma = float(np.median(residuals)) / 0.6744897501960817
    return sigma if sigma > _EPS else 0.0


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


def _section(rings, noise_mm, op):
    if isinstance(rings, Mapping):
        lines = rings.get("lines", [])
        if not isinstance(lines, (list, tuple, np.ndarray)) or (isinstance(lines, np.ndarray) and lines.ndim == 0):
            raise ValueError(f"{op}: a cut's lines must be a sequence of open polylines")
        if len(lines):
            raise ValueError(f"{op}: the cut contains open lines. Repair the mesh before measuring the closed section")
        rings = rings.get("rings", [])
    try:
        if not isinstance(rings, np.ndarray):
            rings = list(rings)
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
        out.append(r)
    parent, hole, ccw = _nesting(out, op)
    if noise_mm is None:
        measured = _estimated_noise(out)
        sigma, source = (0., "unavailable") if measured is None else (measured, "estimated")
    else:
        sigma, source = _number(noise_mm, op, "noise_mm", 0) / scale, "declared"
    rounding = max(_EPS, np.finfo(float).eps * float(np.max(np.abs([lo, hi]))) / scale)
    # Rayleigh 尾部に和の上界 / Union bound for independent-coordinate Gaussian point displacements.
    inflation = 1.5 if noise_mm is None else 1.0
    point_u = sigma * inflation * math.sqrt(2 * math.log(100 * sum(map(len, out)))) + rounding
    if not math.isfinite(point_u) or point_u >= 1:
        raise ValueError(f"{op}: point uncertainty is as large as the section. Supply a better resolved outline")
    return _Section(out, parent, hole, ccw, lo, scale, sigma, source, point_u, rounding)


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
    rings = [c if len(c) >= 3 else r for c, r in zip(compact, section.rings)]
    if not section.sigma:
        return rings, 0.0
    tolerance = 2.5 * section.sigma
    smooth = []
    for r in rings:
        ordered, ids = _cycle_simplify(r, tolerance)
        smooth.append(ordered[ids])
    if all(len(r) >= 3 for r in smooth):
        try:
            parent, _, ccw = _nesting(smooth, op)
        except ValueError:
            pass
        else:
            if np.array_equal(parent, section.parent) and np.array_equal(ccw, section.ccw):
                return smooth, tolerance
    return rings, 0.0


def _wall_contacts(p, source, a, u, length, angle):
    """First tangent circle contacts, with the opposite-wall gate. / 接円の初接点と対向壁の判定。"""
    n = _left(u[source])
    m = _left(u)
    # 任意の点 q との接円は |q-p|²/(2 n·(q-p))。候補は頂点と辺への垂足。
    # Extremize over the endpoints and the interior line tangencies of each segment.
    x, y = (a[None] - p[:, None]).transpose(2, 0, 1)
    normal = n[:, :1]*x + n[:, 1:]*y
    endpoint = np.full_like(x, np.inf)
    np.divide(x*x + y*y, 2*normal, out=endpoint, where=normal > _EPS)
    signed = -(x*m[:, 0] + y*m[:, 1])
    denominator = 1 - np.sign(signed) * (n @ m.T)
    tangent = np.full_like(x, np.inf)
    along = n @ u.T
    np.divide(np.abs(signed), denominator, out=tangent,
              where=(denominator > _EPS) & (np.abs(signed) > _EPS))
    with np.errstate(invalid="ignore"):
        foot = -x*u[:, 0] - y*u[:, 1] + tangent * along
    tangent = np.where((foot >= 0) & (foot <= length), tangent, np.inf)
    tangent[np.arange(len(p)), source] = np.inf
    r = np.minimum(endpoint.min(axis=1), tangent.min(axis=1))
    # 同時に接する壁があれば最も反対側の接点を採る / Keep an opposite support even at ties.
    limit = 1 - math.cos(angle) - _EPS
    supported = r[:, None] + _EPS
    with np.errstate(invalid="ignore"):
        vertex_ok = (endpoint <= supported) & (normal >= limit*endpoint)
    face_ok = (tangent <= supported) & (denominator >= limit)
    ok = np.isfinite(r) & (r > _EPS) & (vertex_ok.any(axis=1) | face_ok.any(axis=1))
    contact = np.zeros_like(p)
    k = np.flatnonzero(ok & vertex_ok.any(axis=1))
    contact[k] = a[vertex_ok[k].argmax(axis=1)]
    k = np.flatnonzero(ok & ~vertex_ok.any(axis=1))
    j = face_ok[k].argmax(axis=1)
    contact[k] = a[j] + foot[k, j, None]*u[j]
    return ok, 2*r, contact


def _measure_wall(rings, angle, step, op):
    a = np.concatenate(rings)
    edges = np.concatenate([np.roll(r, -1, axis=0) - r for r in rings])
    length = _norm(edges)
    u = edges / length[:, None]
    with np.errstate(over="ignore"):
        counts = np.maximum(1, np.ceil(length / step))
    if counts.sum() > 1_000_000:
        raise ValueError(f"{op}: step_mm requests over a million samples. Increase step_mm or split the section")
    count = counts.astype(int)
    ids = np.repeat(np.arange(len(a)), count)
    start = np.cumsum(count) - count
    positions = (np.arange(len(ids)) - start[ids] + 0.5) * length[ids] / count[ids]
    best = [(math.inf, None), (-math.inf, None)]
    accepted = 0
    total = 0

    def visit(sources, offsets):
        nonlocal total, accepted
        size = max(1, _PAIR_BATCH // len(a))
        for i in range(0, len(sources), size):
            s, h = sources[i:i+size], offsets[i:i+size]
            p = a[s] + h[:, None]*u[s]
            ok, t, q = _wall_contacts(p, s, a, u, length, angle)
            total += len(p)
            accepted += int(ok.sum())
            if ok.any():
                for end, sign in enumerate((1, -1)):
                    k = int(np.argmin(np.where(ok, sign*t, np.inf)))
                    if sign*t[k] < sign*best[end][0]:
                        best[end] = (float(t[k]), (p[k], q[k], s[k], h[k]))

    visit(ids, positions)
    # 切替点の近くを再探索 / Refine extrema near a change of supporting edge.
    for refinement in (1, 10):
        for value, contact in list(best):
            if contact is None:
                continue
            _, _, s, h = contact
            radius = (length[s] / count[s]) / refinement
            guard = 16*_EPS
            lo, hi = max(guard, h-radius), min(length[s]-guard, h+radius)
            if hi > lo:
                offsets = np.linspace(lo, hi, 21)
                visit(np.full(len(offsets), s), offsets)
    return best, total, accepted


def _chord_sag(ring):
    """Estimate sag where neighbouring chords show smooth curvature. / 曲率が滑らかな辺の弦の矢高を見積もる。"""
    edge = np.roll(ring, -1, axis=0)-ring
    prev = np.roll(edge, 1, axis=0)
    length = _norm(edge)
    prior = np.roll(length, 1)
    bend = np.abs(_cross(prev, edge))
    smooth = np.sum(prev*edge, axis=1) > prior*length/math.sqrt(2)
    curvature = 2*bend / np.maximum(prior*length*_norm(prev+edge), np.finfo(float).tiny)
    other = np.roll(curvature, -1)
    use = (smooth & np.roll(smooth, -1) & (curvature <= 2*other) & (other <= 2*curvature)
           & (length <= 4*np.minimum(prior, np.roll(length, -1))))
    k = np.where(use, np.maximum(curvature, other), 0)
    return float(np.max(k*length**2/(4*(1+np.sqrt(np.maximum(0, 1-(k*length/2)**2))))))


def section_wall_thickness(rings, *, opposite_deg: float = 120.0, step_mm: float | None = None,
                           noise_mm: float | None = None) -> dict:
    """Measure local thickness between opposing walls of a planar section.

    ``rings`` is a list of closed (x, y) rings in mm or a ``mesh_cut_by_plane`` result
    with no open lines. At each boundary sample, the largest interior tangent disk
    must also touch a wall at least ``opposite_deg`` away around the disk. Returns
    ``min_mm``, ``max_mm``, their two contact points, and sampling counts. ``step_mm``
    controls the sample spacing. With no step, spacing is chosen for each material part.

    ``noise_mm`` is the per-coordinate standard deviation of independent, zero-mean
    point noise in mm. ``None`` estimates it from local residuals. If too few samples
    support an estimate, ``noise_source`` is ``"unavailable"`` and the calculation
    uses the points as given, as with zero noise. ``uncertainty`` gives absolute
    half-widths for both thicknesses under the point-noise and sampling model. Contact
    points are witnesses. The boundary is interpolated by chords. Unsampled features
    and calibration bias are outside the model. Invalid boundaries and unresolved
    walls raise ``ValueError`` with guidance.

    閉じた断面の輪またはメッシュ切断の結果から、向かい合う壁の接円の直径を測る。
    ``noise_mm`` は座標ごとの点雑音の標準偏差。省略時は局所残差から推定し、0 は入力の多角形を使う。
    最小・最大値と各接点を返し、``uncertainty`` は厚さの絶対誤差幅。点が少なく雑音を推定できない
    場合は ``noise_source`` が ``"unavailable"`` となる。点間は弦で結ぶため、未観測の形状や
    校正の偏りは含めない。交差、接触、開いた輪郭、対向壁が特定できない場合は拒否する。
    """
    op = "section_wall_thickness"
    angle = math.radians(_number(opposite_deg, op, "opposite_deg", 0, 180, positive=True))
    step = None if step_mm is None else _number(step_mm, op, "step_mm", 0, positive=True)
    section = _section(rings, noise_mm, op)
    model, simplification = _wall_model(section, op)
    model = [r if ccw != hole else r[::-1] for r, ccw, hole in zip(model, section.ccw, section.hole)]
    low, high = (math.inf, None), (-math.inf, None)
    total = accepted = 0
    steps = []
    sag = 0.0
    for i in np.flatnonzero(~section.hole):
        part = [model[i]] + [model[j] for j in np.flatnonzero(section.parent == i)]
        spacing = step / section.scale if step is not None else 2*float(_norm(model[i]-model[i].mean(axis=0)).max())/300
        if spacing <= _EPS:
            raise ValueError(f"{op}: step_mm is below coordinate resolution. Increase step_mm")
        extrema, samples, count = _measure_wall(part, angle, spacing, op)
        sag = max(sag, *(_chord_sag(r) for r in part))
        steps.append(spacing)
        total += samples
        accepted += count
        if not count:
            raise ValueError(f"{op}: a part has no resolved opposite wall. Sample the facing walls or lower opposite_deg")
        if extrema[0][0] < low[0]:
            low = extrema[0]
        if extrema[1][0] > high[0]:
            high = extrema[1]
    boundary_u = section.point_u + simplification
    if low[0] <= 2*boundary_u:
        raise ValueError(f"{op}: the thinnest wall is within point noise. Improve point accuracy or sample both faces")
    # 対向接点での勾配と入力輪郭の誤差 / Contact slope and boundary error, in diameter units.
    error = (max(steps) / math.tan(angle / 2) + 2*sag
             + 4*boundary_u / max(2*math.sin(angle/2)**2, _EPS))
    return {"min_mm": section.mm(low[0]), "min_at": tuple(section.xy(p) for p in low[1][:2]),
            "max_mm": section.mm(high[0]), "max_at": tuple(section.xy(p) for p in high[1][:2]),
            "samples": total, "accepted": accepted, "step_mm": section.mm(max(steps)),
            "uncertainty": {"min_mm": section.mm(error), "max_mm": section.mm(error)}, **section.noise()}


def _circle(points, section):
    """Fit a circle and propagate radial residuals. / 円を当てはめ、動径残差を伝播させる。"""
    fit = fit_circle(points)
    if fit["rms"] > section.rounding:
        fit = fit_circle_geometric(points)
        if not fit["converged"]:
            raise ValueError("circle fit did not converge")
    c, rad = np.array([fit["cy"], fit["cx"]]), fit["r"]
    delta = points - c
    d = _norm(delta)
    if np.min(d) <= section.rounding:
        raise ValueError("circle centre coincides with a sample")
    jacobian = np.column_stack([delta / d[:, None], np.ones(len(points))])
    inverse = np.linalg.pinv(jacobian)
    dev = float(np.max(np.abs(d-rad)))
    # 大きい残差は小さな標本誤差と扱わない / Include a systematic residual beyond point noise.
    systematic = max(0., dev-section.point_u) + section.rounding + section.point_u**2/rad
    u = (5*section.sigma*np.linalg.norm(inverse, axis=1)
         + systematic*np.sum(np.abs(inverse), axis=1))
    return c, rad, dev, float(_norm(u[:2])), float(u[2])


def section_holes(rings, *, round_tol: float = 0.02, noise_mm: float | None = None) -> dict:
    """Measure round holes and signed clearances in a planar section.

    Pass closed (x, y) rings in mm or a ``mesh_cut_by_plane`` result. Odd-depth rings
    are candidates. ``round_tol`` limits the radial deviation as a fraction of the
    fitted radius, including chord interiors. Each hole has its input ``ring`` index,
    ``centre_mm``, ``diameter_mm`` and ``roundness_mm`` (twice the largest deviation).
    ``edge_distance_mm`` compares the fitted circle with its enclosing outer ring.
    ``ligament_mm`` is centre distance minus both radii within the same part. It uses
    ``None`` on the diagonal and between parts. Negative clearances mean fitted overlap.

    ``noise_mm`` is per-coordinate point standard deviation in mm. The default
    estimates it from the outline. Zero uses exact points. ``uncertainty`` mirrors
    the geometric fields with absolute half-widths under that point-noise model.
    A gap can straddle zero. A sampled ring inside the roundness limit can still have
    ``roundness_resolved=False`` if its deviation interval crosses the limit. The fit
    and its uncertainty are then available for inspection. If the samples exceed the
    limit and noise could explain that excess, a finer cut or lower point noise is
    needed. Such rings appear in ``unresolved_inner_rings`` when other holes can be
    measured. Invalid boundaries or no usable round holes raise ``ValueError``.

    奇数深さの輪を穴として調べ、内輪の中心、直径、真円からの偏差、中心間距離と符号付きの
    リガメントを測る。縁はその穴の親輪。別部品間のリガメントと対角は ``None``。
    ``noise_mm`` は座標ごとの点雑音の標準偏差。省略時は輪郭の局所残差から推定する。
    ``uncertainty`` は各寸法の絶対誤差幅。標本が許容内でも誤差幅が境界をまたぐと
    ``roundness_resolved=False``。標本が許容を超え、雑音と形状を区別できない場合は
    密で精確な輪郭が必要。他に測れる穴があれば、判定不能な輪と理由を
    ``unresolved_inner_rings`` に返す。
    """
    op = "section_holes"
    tolerance = _number(round_tol, op, "round_tol", 0, 1)
    section = _section(rings, noise_mm, op)
    holes, uncertain, measurements, bounds = [], [], [], []
    other = 0
    for i in np.flatnonzero(section.hole):
        r = section.rings[i]
        vertices = _collinear(r)
        if len(vertices) < 3:
            other += 1
            continue
        try:
            c, rad, dev, uc, ur = _circle(vertices, section)
        except ValueError:
            other += 1
            continue
        dev = max(dev, rad - _ring_distance(c[None], r)[0])
        error = section.point_u + uc + ur
        if dev > tolerance*(rad+ur) + error or points_in_polygon(c, r) != 1:
            other += 1
        elif rad <= max(ur, 2*section.point_u):
            uncertain.append(int(i))
        elif dev > tolerance*rad + section.rounding:
            if section.sigma:
                uncertain.append(int(i))
            else:
                other += 1
        else:
            holes.append({"ring": int(i), "centre_mm": section.xy(c),
                          "diameter_mm": section.mm(2*rad), "roundness_mm": section.mm(2*dev),
                          "roundness_resolved": bool(dev+error <= tolerance*(rad-ur))})
            measurements.append((c, rad, int(section.parent[i])))
            bounds.append((uc, ur, error))
    if not holes:
        if uncertain:
            raise ValueError(f"{op}: roundness is unresolved for ring(s) {uncertain}. Use a finer cut or lower point noise")
        raise ValueError(f"{op}: no round hole within round_tol. Supply a closed, more densely sampled round hole")
    cd, lig, cd_u, lig_u = [], [], [], []
    edge, edge_u = [], []
    for i, ((c, r, parent), (uc, ur, _)) in enumerate(zip(measurements, bounds)):
        distances, clearances, dist_u, clearance_u = [], [], [], []
        for j, ((c2, r2, parent2), (uc2, ur2, _)) in enumerate(zip(measurements, bounds)):
            d = float(_norm(c-c2))
            distances.append(section.mm(d))
            dist_u.append(section.mm(uc+uc2) if i != j else 0.0)
            shared = i != j and parent == parent2
            clearances.append(section.mm(d-r-r2) if shared else None)
            clearance_u.append(section.mm(uc+uc2+ur+ur2) if shared else None)
        cd.append(distances)
        lig.append(clearances)
        cd_u.append(dist_u)
        lig_u.append(clearance_u)
        edge.append(section.mm(_ring_distance(c[None], section.rings[parent])[0] - r))
        edge_u.append(section.mm(uc+ur+section.point_u))
    hole_u = [{"centre_mm": [section.mm(uc)]*2, "diameter_mm": section.mm(2*ur),
               "roundness_mm": section.mm(2*error)} for uc, ur, error in bounds]
    unresolved = [{"ring": i, "reason": "Roundness is unresolved. Use a finer cut or lower point noise"}
                  for i in uncertain]
    return {"holes": holes, "centre_distance_mm": cd, "ligament_mm": lig, "edge_distance_mm": edge,
            "other_inner_rings": other, "unresolved_inner_rings": unresolved,
            "uncertainty": {"holes": hole_u, "centre_distance_mm": cd_u,
                            "ligament_mm": lig_u, "edge_distance_mm": edge_u}, **section.noise()}


@dataclass
class _Line:
    start: int
    end: int
    p: np.ndarray
    u: np.ndarray
    offset_u: float
    angle_u: float

    def position_u(self, pt):
        return self.offset_u + self.angle_u*float(_norm(pt-self.p))


def _line_fit(p, i, j, point_u):
    """Fit the line's core to avoid bias near a bend tangent. / 接点付近の影響を避けて直線の中央を当てはめる。"""
    edge = p[j] - p[i]
    length = _norm(edge)
    x = (p[i:j+1]-p[i]) @ (edge / length)
    core = p[i:j+1][(x > 0.1*length) & (x < 0.9*length)]
    if len(core) < 2 or _norm(core[-1]-core[0]) < 0.4*length:
        core = p[i:j+1]
    centre = core.mean(axis=0)
    _, _, axes = np.linalg.svd(core-centre, full_matrices=False)
    u = axes[0] if axes[0] @ edge > 0 else -axes[0]
    offset_u = float(np.max(np.abs((core-centre) @ _left(u)))) + point_u
    span = float(np.ptp(core @ u))
    return _Line(i, j, centre, u, offset_u, math.atan2(2*offset_u, span))


def _caps(r, fit_tol, point_u):
    """Find the two cut ends and orient both faces from the same end. / 二つの端面を探し、両面を同じ向きにする。"""
    r, idx = _cycle_simplify(r, fit_tol)
    v = np.roll(r[idx], -1, axis=0) - r[idx]
    length = _norm(v)
    u = v / length[:, None]
    prev, after = np.roll(u, 1, axis=0), np.roll(u, -1, axis=0)
    # 点雑音を考慮してほぼ直角の端面を探す / A square cap has opposing, almost normal, neighbours.
    angular_slack = np.clip(4*point_u / length, math.sin(math.radians(8)), 0.35)
    caps = np.flatnonzero((np.sum(prev*after, axis=1) < -0.95)
                         & (np.abs(np.sum(prev*u, axis=1)) <= angular_slack)
                         & (np.abs(np.sum(after*u, axis=1)) <= angular_slack))
    if len(idx) == len(caps) == 4:
        # 四角形では短い対辺を端面とする / The short opposing sides are the ends of a flat strip.
        short = np.argsort(length)[:2]
        if abs(short[0]-short[1]) == 2:
            caps = np.sort(short)
    if len(caps) != 2:
        raise ValueError("bent_sheet: cannot identify two square sheet ends. Include both ends and their adjacent straight faces")
    i, j = caps

    def path(first, last):
        start, end = idx[(first+1) % len(idx)], idx[last]
        return r[np.arange(start, start+(end-start) % len(r)+1) % len(r)]

    a, b = path(i, j), path(j, i)[::-1]
    if tuple((a[0]+b[0])/2) > tuple((a[-1]+b[-1])/2):
        a, b = a[::-1], b[::-1]
    return a, b, length[caps]


def _side_lines(p, fit_tol, point_u, thickness, straight_tol):
    """Locate ordered straight spans between the ends. / 端面間の直線部分を順に求める。"""
    idx = _simplify(p, fit_tol)
    d = np.diff(p[idx], axis=0)
    length = _norm(d)
    if len(d) < 2:
        return [_line_fit(p, 0, len(p)-1, point_u)]
    prev, after = np.r_[np.inf, length[:-1]], np.r_[length[1:], np.inf]
    seeds = (length >= max(0.65*thickness, 6*point_u)) & ((length > 1.8*np.maximum(prev, after))
             | ((length >= 2*thickness) & (length > 1.8*np.minimum(prev, after))))
    seeds[[0, -1]] = True
    runs = []
    for k in np.flatnonzero(seeds):
        i, j = idx[k:k+2]
        if 0 < k < len(d)-1 and length[k] < 2*thickness:
            # 点間隔が不均一な円弧の長い弦を脚と数えない / Uneven arc chords can be locally long.
            neighbours = p[idx[max(1, k-2):min(k+4, len(idx)-1)]]
            if len(neighbours) >= 4:
                try:
                    circle = fit_circle(neighbours)
                except ValueError:
                    pass
                else:
                    centre = np.array([circle["cy"], circle["cx"]])
                    if np.max(np.abs(_norm(neighbours-centre)-circle["r"])) <= fit_tol:
                        continue
        if runs:
            first, last = runs[-1]
            v = p[j] - p[first]
            u = v / _norm(v)
            # 雑音で分割された同一直線を結合 / Rejoin straight faces fragmented by point noise.
            a, b = p[last]-p[first], p[j]-p[i]
            turn = abs(math.atan2(_cross(a, b), a @ b))
            slack = straight_tol + math.atan2(4*point_u, min(_norm(a), _norm(b)))
            if turn <= slack and np.max(np.abs(_cross(p[first:j+1]-p[first], u))) <= fit_tol + point_u:
                runs[-1] = (first, j)
                continue
        runs.append((i, j))
    return [_line_fit(p, i, j, point_u) for i, j in runs]


@dataclass
class _Arc:
    centre: np.ndarray
    radius: float
    centre_u: float
    radius_u: float

    def tangent(self, line):
        p = line.p + float((self.centre-line.p) @ line.u)*line.u
        return p, self.centre_u + line.position_u(self.centre)


def _between_faces(p, a, b, angle, section):
    """Fit the intervening arc or locate a sharp inner vertex. / 直線間の円弧または鋭い内角を測る。"""
    op = "bent_sheet"
    cross = float(_cross(a.u, b.u))
    if abs(cross) <= _EPS:
        raise ValueError(f"{op}: joined faces are parallel. A virtual sharp needs nonparallel faces")
    corner = a.p + a.u * (float(_cross(b.p-a.p, b.u)) / cross)
    run = p[a.end:b.start+1]
    if not len(run):
        raise ValueError(f"{op}: two candidate legs overlap. Sample the transition between straight and curved faces")
    corner_u = a.position_u(corner) + b.position_u(corner)
    if float(_norm(run-corner).max()) <= section.point_u + corner_u:
        sag = 2*math.sin(angle/4)**2
        centre_u = corner_u / abs(cross) + section.rounding
        return _Arc(corner, 0., centre_u, (section.point_u+corner_u)/max(sag, _EPS))
    vertices = _collinear(run, closed=False)
    # 接点の位置には幅がある。直線と区別できる点で円を当てる。
    # Fit to the points distinguishable from the adjacent lines even if a split straddles a tangent.
    sign = math.copysign(1., cross)
    da = sign * ((vertices-a.p) @ _left(a.u))
    db = sign * ((vertices-b.p) @ _left(b.u))
    threshold = max(3*section.sigma, 4*section.rounding)
    core = vertices[(da > threshold) & (db > threshold)]
    fit_points = core if len(core) >= 3 else vertices
    try:
        c, rad, dev, uc, ur = _circle(fit_points, section)
        if dev > 2*section.point_u:
            tighter = vertices[(da > section.point_u) & (db > section.point_u)]
            if 3 <= len(tighter) < len(fit_points):
                c, rad, dev, uc, ur = _circle(tighter, section)
    except ValueError as exc:
        raise ValueError(f"{op}: a bend arc is unresolved. Sample more of both curved faces") from exc
    if dev > 2*section.point_u:
        raise ValueError(f"{op}: a curved run does not resolve a circular arc. Sample the arc more densely or reduce point noise")
    if ur >= rad:
        raise ValueError(f"{op}: a bend radius is within its fit uncertainty. Measure a larger portion of the arc or reduce point noise")
    for line in (a, b):
        signed = sign * float((c-line.p) @ _left(line.u))
        if abs(signed-rad) > uc + ur + line.position_u(c) + section.point_u:
            raise ValueError(f"{op}: an arc does not meet its straight faces tangentially. Include the full bend and its tangents")
    arc = _Arc(c, rad, uc, ur)
    first, last = arc.tangent(a)[0], arc.tangent(b)[0]
    # 両端の半直線と円弧で点列全体を説明する / Check all points against the connected line–arc–line model.
    va, vb = vertices-first, vertices-last
    to_a = _norm(va - np.minimum(0, va @ a.u)[:, None]*a.u)
    to_b = _norm(vb - np.maximum(0, vb @ b.u)[:, None]*b.u)
    v0, v = -sign*_left(a.u), vertices-c
    sweep = np.mod(sign*np.arctan2(_cross(v0, v), v @ v0), 2*math.pi)
    to_arc = np.where(sweep <= angle, np.abs(_norm(v)-rad), np.minimum(_norm(va), _norm(vb)))
    if np.max(np.minimum(np.minimum(to_a, to_b), to_arc)) > 2*section.point_u + max(a.offset_u, b.offset_u):
        raise ValueError(f"{op}: a bend is disconnected from its neighbouring legs. Provide the complete outline in order")
    return arc


def _leg_spans(p, lines, arcs, section):
    first = [(p[0], section.point_u)] + [arc.tangent(line) for arc, line in zip(arcs, lines[1:])]
    last = [arc.tangent(line) for arc, line in zip(arcs, lines)] + [(p[-1], section.point_u)]
    lengths, bounds = [], []
    for line, (a, ua), (b, ub) in zip(lines, first, last):
        value = float((b-a) @ line.u)
        bound = ua + ub + line.angle_u*float(_norm(b-a))
        if value <= bound:
            raise ValueError("bent_sheet: a straight leg between tangents is unresolved. Sample more of the leg and both bends")
        lengths.append(value)
        bounds.append(bound)
    return np.array(lengths), np.array(bounds)


def bent_sheet(rings, *, thickness_tol: float = 0.05, k_factor: float | None = None,
               straight_tol_deg: float = 0.05, noise_mm: float | None = None) -> dict:
    """Measure straight legs, bend radii and developed length of a bent sheet.

    The section is one simple ring in mm (or a closed ``mesh_cut_by_plane`` result).
    It must resolve two square ends, paired straight faces and tangent circular bends
    of one thickness. A sharp inner corner can pair with a rounded outer face.
    ``thickness_tol`` is fractional and ``straight_tol_deg`` is angular. Leg lengths
    are between tangents or cut ends and to the inside and outside virtual sharps.
    The legs and bends follow the sheet from one end to the other. With ``k_factor``
    in [0, 1], developed length adds the bend allowances at radius ``R_in + K*t``.

    ``noise_mm`` is per-coordinate point standard deviation in mm. ``None`` estimates
    it from local residuals and zero treats the points as exact. ``uncertainty`` gives
    absolute half-widths in the same units as each dimension. It includes the effect
    of bend-angle error on the virtual sharp. Direction is axial (modulo 180 degrees).
    Missing or ambiguous geometry raises ``ValueError`` with guidance. A 180-degree
    return has no finite virtual sharp. The K factor is a supplied design parameter.

    一定厚の曲げ板を二つの直角な端面、対になる直線、接線連続の円弧から測る。脚には
    接点間の長さと内外の仮想交点までの長さを返し、K 係数があれば展開長も返す。
    ``noise_mm`` は座標ごとの点雑音の標準偏差。``uncertainty`` は各寸法の絶対誤差幅。
    内側だけ鋭い角も測れる。180 度の折り返しは仮想交点が有限に定まらないため拒否する。
    """
    op = "bent_sheet"
    thickness_tol = _number(thickness_tol, op, "thickness_tol", 0, 1)
    straight_tol = math.radians(_number(straight_tol_deg, op, "straight_tol_deg", 0, 90))
    k = None if k_factor is None else _number(k_factor, op, "k_factor", 0, 1)
    section = _section(rings, noise_mm, op)
    if len(section.rings) != 1:
        raise ValueError(f"{op}: a bent sheet section is one ring. Isolate one sheet without holes")
    point_u = section.point_u
    fit_tol = max(3.5*section.sigma, 4*section.rounding)
    a, b, caps = _caps(section.rings[0], fit_tol, point_u)
    cap_t = float(np.mean(caps))
    if float(np.ptp(caps)) > thickness_tol*cap_t + 4*point_u:
        raise ValueError(f"{op}: thickness varies between the cut ends. Isolate a constant-thickness sheet")
    la, lb = (_side_lines(p, fit_tol, point_u, cap_t, straight_tol) for p in (a, b))
    if len(la) < 2 or len(la) != len(lb):
        raise ValueError(f"{op}: cannot pair the straight legs on both faces. Include both faces and sample the legs and bends")
    directions, angular_u, separations = [], [], list(caps)
    offsets = []
    for fa, fb in zip(la, lb):
        turn = abs(math.atan2(_cross(fa.u, fb.u), fa.u @ fb.u))
        if turn > straight_tol + fa.angle_u + fb.angle_u:
            raise ValueError(f"{op}: paired leg faces are not parallel. Isolate a constant-thickness sheet or reduce point noise")
        u = fa.u + fb.u
        u /= _norm(u)
        offset = abs(float((fa.p-fb.p) @ _left(u)))
        directions.append(u)
        angular_u.append((fa.angle_u + fb.angle_u + turn)/2)
        offsets.append(offset)
        separations.append(offset)
    t = float(np.mean(offsets))
    t_u = 2*point_u + max(abs(s-t) for s in separations)
    if t <= 2*point_u:
        raise ValueError(f"{op}: thickness is within point noise. Improve accuracy on both faces")
    if max(separations) - min(separations) > thickness_tol*t + 4*point_u:
        raise ValueError(f"{op}: thickness varies between legs and ends. Isolate a constant-thickness sheet")
    angles = [abs(math.atan2(_cross(u, v), u @ v)) for u, v in zip(directions, directions[1:])]
    angle_u = [x+y for x, y in zip(angular_u, angular_u[1:])]
    arcs_a, arcs_b = [], []
    bend_info = []
    for i, (theta, u_theta) in enumerate(zip(angles, angle_u)):
        if theta <= straight_tol + u_theta:
            raise ValueError(f"{op}: a bend angle is within direction uncertainty. Sample longer straight faces")
        if math.pi-theta <= max(u_theta, _EPS):
            raise ValueError(f"{op}: a virtual sharp is unresolved at a 180-degree return. Measure the tangent lengths directly")
        ca = _between_faces(a, la[i], la[i+1], theta, section)
        cb = _between_faces(b, lb[i], lb[i+1], theta, section)
        if (abs(abs(ca.radius-cb.radius)-t) > ca.radius_u+cb.radius_u+t_u+thickness_tol*t
                or _norm(ca.centre-cb.centre) > ca.centre_u+cb.centre_u+thickness_tol*t):
            raise ValueError(f"{op}: a bend has no concentric opposite arc one thickness away. Sample both sides of the same bend")
        inner, outer = sorted((ca, cb), key=lambda arc: arc.radius)
        if outer.radius == 0 or outer.radius - inner.radius <= 2*point_u:
            raise ValueError(f"{op}: bend radii do not resolve two sheet faces. Sample both curved faces with lower noise")
        arcs_a.append(ca)
        arcs_b.append(cb)
        bend_info.append((theta, u_theta, inner, outer))

    len_a, u_a = _leg_spans(a, la, arcs_a, section)
    len_b, u_b = _leg_spans(b, lb, arcs_b, section)
    straight = (len_a+len_b)/2
    straight_u = (u_a+u_b+np.abs(len_a-len_b))/2
    inside, outside = straight.copy(), straight.copy()
    inside_u, outside_u = straight_u.copy(), straight_u.copy()
    bends, bend_u = [], []
    flat, flat_u = float(straight.sum()), float(straight_u.sum())
    for j, (theta, u_theta, ri, ro) in enumerate(bend_info):
        bends.append({"angle_deg": math.degrees(theta), "inner_radius_mm": section.mm(ri.radius),
                      "outer_radius_mm": section.mm(ro.radius)})
        bend_u.append({"angle_deg": math.degrees(u_theta), "inner_radius_mm": section.mm(ri.radius_u),
                       "outer_radius_mm": section.mm(ro.radius_u)})
        for lengths, errors, arc in ((inside, inside_u, ri), (outside, outside_u, ro)):
            val = arc.radius * math.tan(theta/2)
            upper = (arc.radius+arc.radius_u) * math.tan((theta+u_theta)/2)
            lengths[j:j+2] += val
            errors[j:j+2] += upper-val
        if k is not None:
            radius = ri.radius + k*t
            radius_u = ri.radius_u + k*t_u
            flat += theta*radius
            flat_u += (theta+u_theta)*(radius+radius_u) - theta*radius
    legs, leg_u = [], []
    for i, u in enumerate(directions):
        legs.append({"straight_length_mm": section.mm(straight[i]), "inside_length_mm": section.mm(inside[i]),
                     "outside_length_mm": section.mm(outside[i]),
                     "direction_deg": math.degrees(math.atan2(u[1], u[0])) % 180.0})
        leg_u.append({"straight_length_mm": section.mm(straight_u[i]), "inside_length_mm": section.mm(inside_u[i]),
                      "outside_length_mm": section.mm(outside_u[i]), "direction_deg": math.degrees(angular_u[i])})
    return {"thickness_mm": section.mm(t), "legs": legs, "bends": bends, "k_factor": k,
            "flat_length_mm": None if k is None else section.mm(flat), **section.noise(),
            "uncertainty": {"thickness_mm": section.mm(t_u), "legs": leg_u, "bends": bend_u,
                            "flat_length_mm": None if k is None else section.mm(flat_u)}}
