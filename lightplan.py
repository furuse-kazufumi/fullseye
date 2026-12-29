"""高さマップの撮像と有限長の傷を検出する照明の選定。

Render a height map with sampled emitters and rank lights for a finite groove.
The camera looks from (0, 0, camera_z_mm) in the part's median-height datum.
A Lambertian body term and a GGX lobe describe one reflection per ray.
Interreflection, subsurface transport and camera occlusion are outside this
model. The emitter density of an extended light determines which narrow
specular lobes the raster can resolve.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

import illumdesign as _illum

try:
    from _lightplan_raster import render as _compiled_raster
except ImportError:
    _compiled_raster = None

_NOT_MODELLED = (
    "light bounced between parts of the surface (interreflection) is not computed",
    "light entering a translucent material or a coating is not computed",
    "occlusion along the camera ray is not computed",
)
_FLOAT_EPS = np.finfo(float).eps
_RENDER_TILE = 16384
_MAX_SUBPIXELS = 96          # 1 画素の一辺の分割の上限 / finest grid across one detector pixel
_MAX_REFINED_WORK = 1.5e8    # 細分の標本数 x 光源点数の上限 / samples times emitters spent on narrow highlights
_BRIGHT_STEP = 0.05          # 標本 1 点が動かす画素値の許容 / full-scale change one subpixel may cause
_MAX_EMITTERS = 256          # 並べ直した光源の点の上限 / most points of a rearranged light
_MAX_SLOPE = 4.0            # 高さ単位の点検に使う傾き (mm/mm) / slope used to check height calibration (mm/mm)
_ELONGATED = 1.5            # 向きがはっきりする縦横比 / aspect ratio from which a region has a direction
_TURNS = tuple(range(0, 180, 15))
_MIN_HITS = 8                # 反射の山に要る標本数 / samples a highlight needs before it counts as seen


def _height(h, op, name="height_mm"):
    a = np.asarray(h, dtype=np.float64)
    if a.ndim != 2 or min(a.shape) < 8:
        raise ValueError(f"{op}: {name} must be a 2-D height map of at least 8 x 8 (got shape {a.shape})")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{op}: {name} must be finite (fill missing heights first)")
    return a


def _pitch(pixel_mm, op):
    if np.ndim(pixel_mm) != 0:
        raise ValueError(f"{op}: non-square pixels are unsupported. Use a scalar square-pixel pitch for pixel_mm")
    return _illum._finite(pixel_mm, "pixel_mm", positive=True)


def _check_slope(slope, name):
    if slope > _MAX_SLOPE:
        raise ValueError(f"light_plan: {name} has slope {slope:.3g} mm/mm, above {_MAX_SLOPE:g}. "
                         "Check pixel_mm and convert heights from micrometres to millimetres (divide by 1000)")


def _map_slope(height, pitch, name):
    step = max(float(np.max(np.abs(np.diff(height, axis=k)))) for k in (0, 1))
    _check_slope(step / pitch, name)


def _light(light, op):
    try:
        return _illum._check_light(light)
    except ValueError as exc:
        raise ValueError(f"{op}: {exc}") from exc


def _grid(shape, pixel):
    rows, cols = shape
    x = (np.arange(cols) - (cols - 1) / 2) * pixel
    y = ((rows - 1) / 2 - np.arange(rows)) * pixel
    return np.meshgrid(x, y)


def _normals(h, pixel):
    gy, gx = np.gradient(h, pixel)
    # 行は -y 方向。 / Rows increase toward -y.
    n = np.stack([-gx, gy, np.ones_like(h)], axis=-1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def _shadowed(h, pixel, emitter, indices):
    """双一次セルを光源まで調べる。 / Test the finite segment in each crossed bilinear cell."""
    rows, cols = h.shape
    r0, c0 = np.divmod(indices, cols)
    z0 = h[r0, c0]
    dr = (rows - 1) / 2 - emitter[1] / pixel - r0
    dc = (cols - 1) / 2 + emitter[0] / pixel - c0
    dz = emitter[2] - z0
    sr, sc = np.sign(dr).astype(int), np.sign(dc).astype(int)
    dr_step = np.divide(1.0, abs(dr), out=np.full(dr.shape, np.inf), where=dr != 0)
    dc_step = np.divide(1.0, abs(dc), out=np.full(dc.shape, np.inf), where=dc != 0)
    dr_edge = np.where(sr > 0, rows - 1 - r0, r0)
    dc_edge = np.where(sc > 0, cols - 1 - c0, c0)
    r_exit = np.multiply(dr_edge, dr_step, out=np.full(dr.shape, np.inf), where=dr != 0)
    c_exit = np.multiply(dc_edge, dc_step, out=np.full(dc.shape, np.inf), where=dc != 0)
    top = np.divide(float(h.max()) - z0, dz, out=np.full(dz.shape, np.inf), where=dz > 0)
    limit = np.minimum(np.minimum(r_exit, c_exit), np.minimum(top, 1.0))

    rr = np.clip(r0 - (sr < 0), 0, rows - 2)
    cc = np.clip(c0 - (sc < 0), 0, cols - 2)
    nr, nc = dr_step.copy(), dc_step.copy()
    t = np.zeros(z0.shape)
    tolerance = 32 * _FLOAT_EPS * max(float(np.ptp(h)), float(np.max(abs(h))), pixel)
    blocked = np.zeros(len(indices), dtype=bool)
    active = np.flatnonzero((limit > 0) & ((dr != 0) | (dc != 0)))

    while active.size:
        k = active
        r, c = rr[k], cc[k]
        start = t[k]
        stop = np.minimum(np.minimum(nr[k], nc[k]), limit[k])
        step = stop - start
        u = r0[k] - r + dr[k] * start
        v = c0[k] - c + dc[k] * start
        du, dv = dr[k] * step, dc[k] * step
        z00 = h[r, c]
        zr, zc = h[r + 1, c] - z00, h[r, c + 1] - z00
        cross = h[r + 1, c + 1] - h[r + 1, c] - zc
        # セル中の地表と光線の高低差は s∈[0,1] の二次式。
        # Clearance above the ray is quadratic within the current cell.
        a = cross * du * dv
        b = zr * du + zc * dv + cross * (u * dv + v * du) - dz[k] * step
        base = (z00 - z0[k]) + zr * u + zc * v + cross * u * v - dz[k] * start
        peak = np.clip(np.divide(-b, 2 * a, out=np.zeros_like(a), where=a < 0), 0, 1)
        blocked[k] = np.maximum(base + a + b, base + peak * (b + a * peak)) > tolerance

        active = k[~blocked[k] & (stop < limit[k] * (1 - 8 * _FLOAT_EPS))]
        t[k] = stop
        row = active[nr[active] <= nc[active]]
        col = active[nc[active] <= nr[active]]
        rr[row] += sr[row]
        cc[col] += sc[col]
        nr[row] += dr_step[row]
        nc[col] += dc_step[col]
    return blocked


def _geometry(x, y, z, nx, ny, nz, cz):
    vz = cz - z
    d2 = x * x + y * y + vz * vz
    if np.any(d2 == 0):
        raise ValueError("camera coincides with a surface sample")
    inv = 1 / np.sqrt(d2)
    vx, vy, vz = -x * inv, -y * inv, vz * inv
    return x, y, z, nx, ny, nz, vx, vy, vz, vx * nx + vy * ny + vz * nz


def _from_slopes(x, y, z, zx, zy, cz):
    inv = 1 / np.sqrt(1 + zx * zx + zy * zy)
    return _geometry(x, y, z, -zx * inv, -zy * inv, inv, cz)


def _raster(geometry, light, surface, shadow_pitch=None, albedo=None):
    """画素の小ブロック内で光源を合成する。 / Fuse the emitter sum over cache-sized blocks."""
    shape = geometry[0].shape
    emitters, directions, intensity, exponent = light
    diffuse = surface["albedo"] / math.pi if albedo is None else albedo.ravel() / math.pi
    a2, f0 = surface["roughness"] ** 4, surface["f0"]
    arrays = tuple(g.ravel() for g in geometry)
    out = np.zeros(arrays[0].size)
    # 陰影と一般のべき乗は NumPy と同じ経路を使う。 / Keep shadows and general powers on the NumPy path.
    if _compiled_raster is not None and shadow_pitch is None and exponent in (0, 1):
        body = diffuse if albedo is not None else None
        _compiled_raster(arrays, np.require(emitters, requirements=("C", "A")),
                         np.require(directions, requirements=("C", "A")), body, out,
                         surface["albedo"] / math.pi, a2, a2 / math.pi, f0, exponent == 1)
    else:
        shadow = (geometry[2], shadow_pitch) if shadow_pitch is not None else None
        _raster_numpy(arrays, light, diffuse, a2, f0, shadow, out)
    out *= intensity
    if not np.all(np.isfinite(out)):
        raise ValueError("radiance is non-finite. Check height, emitter distances and surface parameters")
    return out.reshape(shape)


def _raster_numpy(arrays, light, diffuse, a2, f0, shadow, out):
    emitters, directions, _, exponent = light
    for start in range(0, out.size, _RENDER_TILE):
        tile = slice(start, start + _RENDER_TILE)
        x, y, z, nx, ny, nz, vx, vy, vz, ndv = (g[tile] for g in arrays)
        body = diffuse[tile] if isinstance(diffuse, np.ndarray) else diffuse
        front = ndv > 0
        view_smith = _illum._ggx_smith(ndv, a2)
        accum = out[tile]
        for (ex, ey, ez), (dx, dy, dz) in zip(emitters, directions):
            lx, ly, lz = ex - x, ey - y, ez - z
            d2 = lx * lx + ly * ly + lz * lz
            if np.any(d2 == 0):
                raise ValueError("light emitter coincides with a surface sample")
            inv = 1 / np.sqrt(d2)
            lx *= inv
            ly *= inv
            lz *= inv
            ndl = lx * nx + ly * ny + lz * nz

            hx, hy, hz = lx + vx, ly + vy, lz + vz
            half_length = np.sqrt(hx * hx + hy * hy + hz * hz)
            ndh = (ndl + ndv) / np.maximum(half_length, 1e-150)
            # 単位ベクトル同士なら v・h = |l+v|/2。
            # For unit l and v, the normalized half vector has v·h = |l+v|/2.
            specular = _illum._ggx_lobe(ndl, ndh, 0.5 * half_length, a2, f0, view_smith)
            value = (body + specular) * np.where(front, np.maximum(ndl, 0), 0) / d2
            if exponent != 0:
                cone = np.maximum(-(dx * lx + dy * ly + dz * lz), 0)
                value *= cone if exponent == 1 else cone**exponent
            if shadow is not None:
                lit = np.flatnonzero(value > 0)
                hit = _shadowed(*shadow, (ex, ey, ez), lit + start)
                value[lit[hit]] = 0
            accum += value


def _render(h, pitch, x, y, light, surface, cz, shadows):
    nx, ny, nz = np.moveaxis(_normals(h, pitch), -1, 0)
    return _raster(_geometry(x, y, h, nx, ny, nz, cz), light, surface, pitch if shadows else None)


def _glare(light, surface):
    emitters = light[0]
    if len(emitters) > 1:
        spacing = float(np.median(np.linalg.norm(np.diff(emitters, axis=0), axis=1)))
        width = surface["roughness"] ** 2 * float(np.median(np.linalg.norm(emitters, axis=1)))
        if width < spacing:
            return width, spacing
    return None


def height_render(height_mm, pixel_mm, light, *, surface="satin", camera_z_mm=300.0, shadows=False):
    """等方画素の高さマップを撮像する。高さの原点は入力の中央値。

    Return {"image", "shadows", "notes"} for a square-pixel height map (mm)
    under an illumdesign light. The heights and camera share the map's
    median-height datum. The image is linear radiance, before camera exposure.
    Camera back faces are dark. With shadows, intersect the finite light rays
    against the bilinear surface between sample centres. Coincident emitters
    raise ValueError. See the module for the limits of the reflection model.
    """
    op = "height_render"
    h = _height(height_mm, op)
    p = _pitch(pixel_mm, op)
    cz = _illum._finite(camera_z_mm, "camera_z_mm", positive=True)
    lt = _light(light, op)
    sp = _illum._surface_params(surface)
    h = h - np.median(h)
    x, y = _grid(h.shape, p)
    out = _render(h, p, x, y, lt, sp, cz, shadows)
    notes = list(_NOT_MODELLED)
    if not shadows:
        notes.append("shadows cast by the surface on itself are not computed")
    glare = _glare(lt, sp)
    if glare is not None:
        notes.append("the glare lobe (about %.3g mm wide at the light) is narrower than the spacing of the "
                     "emitters (%.3g mm). More emitters can resolve the lobe" % glare)
    return {"image": out, "shadows": bool(shadows), "notes": notes}


def _centre(centre):
    xy = np.asarray(centre, dtype=np.float64)
    if xy.shape != (2,) or not np.all(np.isfinite(xy)):
        raise ValueError("defect center_mm must be a finite (x, y) pair")
    return tuple(xy)


@dataclass(frozen=True)
class _Groove:
    width: float
    depth: float
    length: float
    centre: tuple

    def sample(self, x, y, angle):
        """カプセルの高さと解析的な傾き。 / Capsule height and analytic slopes."""
        a = math.radians(angle % 180)
        ct, st = math.cos(a), math.sin(a)
        x, y = x - self.centre[0], y - self.centre[1]
        u, v = x * ct + y * st, y * ct - x * st
        du = u - np.clip(u, -self.length / 2, self.length / 2)
        radius = self.width / 2
        distance = np.hypot(du, v)
        z = -self.depth * np.maximum(1 - distance / radius, 0)
        # 稜線上では左右の傾きを平均する。 / Use the symmetric slope at the crease.
        regular = (distance > 8 * _FLOAT_EPS * radius) & (distance < radius)
        factor = np.divide(self.depth / radius, distance, out=np.zeros_like(z), where=regular)
        return z, factor * (du * ct - v * st), factor * (du * st + v * ct)

    def bend(self, x, y, angle):
        """丸端で法線が向きを変える速さ (1/mm)。 / Turning rate of the slope around the round ends."""
        a = math.radians(angle % 180)
        ct, st = math.cos(a), math.sin(a)
        x, y = x - self.centre[0], y - self.centre[1]
        u, v = x * ct + y * st, y * ct - x * st
        du = u - np.clip(u, -self.length / 2, self.length / 2)
        distance = np.hypot(du, v)
        radius = self.width / 2
        # 端の中心の近くは面積が小さいので頭打ちにする。 / Cap the rate at the tip, whose area is negligible.
        rate = self.depth / radius / np.maximum(distance, radius / 4)
        return np.where((du != 0) & (distance < radius) & (distance >= radius / 4), rate, 0.0)

    @property
    def bend_max(self):
        return 8 * self.depth / (self.width / 2) ** 2

    def albedo(self, x, y, angle, plain):
        return None

    def region(self, x, y, dz, angle):
        return dz < -0.1 * self.depth

    def extent(self, pitch):
        """画素での面積と長さ。 / Area and averaging length in pixels."""
        radius_px, length_px = 0.45 * self.width / pitch, self.length / pitch
        return radius_px * (2 * length_px + math.pi * radius_px), max(1, round(length_px))

    def line(self, angle):
        return angle

    def readings(self, pitch, known):
        """平均の長さと向きの別の決め方。 / Other ways to choose the averaging length and direction."""
        area, n = self.extent(pitch)
        if known and self.length + self.width < 1.2 * _ELONGATED * self.width:
            yield "averaging in all directions", _TURNS, max(1, round(2 * math.sqrt(area / math.pi)))
            for turn in _TURNS[1:]:
                yield f"averaging direction turned by {turn}", turn, n

    def trials(self):
        for label, dimensions in (("depth", (0, 1, 0)), ("width", (1, 0, 0)), ("length", (0, 0, 1)),
                                  ("all", (1, 1, 1))):
            for factor in (0.9, 1.1):
                dw, dd, dl = (factor if change else 1.0 for change in dimensions)
                yield f"{label} x{factor}", _Groove(self.width * dw, self.depth * dd, self.length * dl, self.centre)

    def check(self, shape, pitch, angles):
        _check_footprint(self, shape, pitch, angles)

    def half_span(self, angle):
        a = math.radians(angle % 180)
        return (self.width + self.length * abs(math.cos(a))) / 2, (
            self.width + self.length * abs(math.sin(a))) / 2


def _cubic(t):
    """Catmull-Rom の重みと 1 階・2 階の微分。 / Catmull-Rom weights with first and second derivatives."""
    w = np.stack([((2 - t) * t - 1) * t, (3 * t - 5) * t * t + 2, ((4 - 3 * t) * t + 1) * t, (t - 1) * t * t]) / 2
    d = np.stack([(4 - 3 * t) * t - 1, (9 * t - 10) * t, (8 - 9 * t) * t + 1, (3 * t - 2) * t]) / 2
    return w, d, np.stack([2 - 3 * t, 9 * t - 5, 4 - 9 * t, 3 * t - 1])


def _linear(t):
    zero, one = np.zeros_like(t), np.ones_like(t)
    return np.stack([zero, 1 - t, t, zero]), np.stack([zero, -one, one, zero]), np.zeros((4,) + t.shape)


def _axis(count, sx, sy, sxx, syy, sxy, pitch):
    """範囲の主軸の向きと縦横比。 / Principal axis in degrees and aspect ratio of a region of pixels."""
    mx, my = sx / count, sy / count
    a, b, c = sxx / count - mx * mx + pitch**2 / 12, syy / count - my * my + pitch**2 / 12, sxy / count - mx * my
    half, middle = np.hypot((a - b) / 2, c), (a + b) / 2
    ratio = np.sqrt((middle + half) / np.maximum(middle - half, 1e-12 * middle))
    return np.degrees(np.arctan2(2 * c, a - b) / 2) % 180, ratio


class _MapDefect:
    """高さの差・色の差の地図で与えた欠陥。

    A defect given as maps over the field: the region, the change of height and
    the albedo inside. The maps may be an integer multiple finer than the
    detector. Heights are read with a smooth cubic, or linearly for the trial
    that shows how much the reading matters.
    """

    def __init__(self, mask, height, albedo, pitch, size=1.0, depth=1.0, smooth=True, fine=1):
        self.mask, self.height, self.value, self.pitch = mask, height, albedo, pitch
        self.size, self.depth, self.smooth, self.fine = size, depth, smooth, fine
        rows, cols = mask.shape
        x, y = _grid(mask.shape, pitch)
        px, py = x[mask], y[mask]
        sums = len(px), px.sum(), py.sum(), (px * px).sum(), (py * py).sum(), (px * py).sum()
        self.origin = float(sums[1] / sums[0]), float(sums[2] / sums[0])
        self.clipped = bool(mask[[0, -1], :].any() or mask[:, [0, -1]].any())
        angle, ratio = _axis(*sums, pitch)
        self.angle, self.ratio, self.sums = float(angle), float(ratio), sums
        # 縦横比が小さい形の向きは画素の並びで決まってしまうので使わない。
        # The axis of a compact region is an accident of its pixels, so it is not used.
        self.compact = self.ratio < _ELONGATED
        a = math.radians(self.angle)
        self.spans = [float(np.ptp(px * c + py * d)) + pitch * (abs(c) + abs(d))
                      for c, d in ((-math.sin(a), math.cos(a)), (math.cos(a), math.sin(a)))]
        self.area = float(len(px)) * pitch**2
        # 変化の及ぶ範囲。三次の補間は 2 標本先まで届く。 / Reach of the change: the cubic extends two samples.
        used = mask if height is None else mask | (height != 0)
        r, c = np.nonzero(used)
        reach = 0 if height is None else 2
        self.box = ((c.min() - reach - cols / 2) * pitch, (c.max() + 1 + reach - cols / 2) * pitch,
                    (rows / 2 - r.max() - 1 - reach) * pitch, (rows / 2 - r.min() + reach) * pitch)
        self.box = tuple(o + (b - o) * size for b, o in zip(self.box, (self.origin[0],) * 2 + (self.origin[1],) * 2))
        self.centre = (self.box[0] + self.box[1]) / 2, (self.box[2] + self.box[3]) / 2
        self.bend_max = 0.0
        if height is not None:
            self.padded = np.pad(height, 2, mode="edge")
            second = [np.abs(np.diff(self.padded, 2, axis=k)).max() for k in (0, 1)]
            cross = np.abs(np.diff(np.diff(self.padded, axis=0), axis=1)).max()
            # Catmull-Rom の 2 階微分は 2 階差分の 2.5 倍以内。 / Its second derivative stays within 2.5 differences.
            self.bend_max = 2.5 * depth / size**2 * math.hypot(*second, 2 * cross) / pitch**2

    def _index(self, x, y):
        x = self.origin[0] + (x - self.origin[0]) / self.size
        y = self.origin[1] + (y - self.origin[1]) / self.size
        rows, cols = self.mask.shape
        return (rows - 1) / 2 - y / self.pitch, (cols - 1) / 2 + x / self.pitch

    def _read(self, x, y):
        r, c = self._index(x, y)
        rows, cols = self.mask.shape
        r, c = np.clip(r, -0.5, rows - 0.5), np.clip(c, -0.5, cols - 0.5)
        i, j = np.floor(r).astype(int), np.floor(c).astype(int)
        weights = _cubic if self.smooth else _linear
        (wr, dr, ddr), (wc, dc, ddc) = weights(r - i), weights(c - j)
        out = [np.zeros(r.shape) for _ in range(6)]
        for a in range(4):
            line = [np.zeros(r.shape) for _ in range(3)]
            row = np.clip(i + a + 1, 0, rows + 3)
            for b in range(4):
                z = self.padded[row, np.clip(j + b + 1, 0, cols + 3)]
                for total, w in zip(line, (wc[b], dc[b], ddc[b])):
                    total += w * z
            for total, w, part in zip(out, (wr[a], dr[a], wr[a], ddr[a], dr[a], wr[a]), (0, 0, 1, 0, 1, 2)):
                total += w * line[part]
        return out

    def sample(self, x, y, angle):
        if self.height is None:
            return np.zeros(np.shape(x)), np.zeros(np.shape(x)), np.zeros(np.shape(x))
        z, dr, dc = self._read(x, y)[:3]
        slope = self.depth / (self.pitch * self.size)
        return self.depth * z, slope * dc, -slope * dr

    def bend(self, x, y, angle):
        if self.height is None:
            return 0.0
        rr, rc, cc = self._read(x, y)[3:]
        return self.depth / (self.pitch * self.size) ** 2 * np.sqrt(rr * rr + 2 * rc * rc + cc * cc)

    def _cells(self, x, y):
        r, c = self._index(x, y)
        rows, cols = self.mask.shape
        i, j = np.floor(r + 0.5).astype(int), np.floor(c + 0.5).astype(int)
        inside = (i >= 0) & (i < rows) & (j >= 0) & (j < cols)
        return inside, np.clip(i, 0, rows - 1), np.clip(j, 0, cols - 1)

    def region(self, x, y, dz, angle):
        inside, i, j = self._cells(x, y)
        return inside & self.mask[i, j]

    def albedo(self, x, y, angle, plain):
        if self.value is None:
            return None
        inside, i, j = self._cells(x, y)
        value = self.value[i, j] if isinstance(self.value, np.ndarray) else self.value
        return np.where(inside & self.mask[i, j], np.clip(plain + self.depth * (value - plain), 0, 1), plain)

    def extent(self, pitch):
        # 細長い範囲は、両端の丸みを除いた溝の長さに揃える。 / A long region is measured like a groove, without its round ends.
        length = 2 * math.sqrt(self.area / math.pi) if self.compact else self.spans[1] - self.spans[0]
        return self.area * self.size**2 / pitch**2, max(1, round(length * self.size / pitch))

    def line(self, angle):
        return _TURNS if self.compact else self.angle

    def readings(self, pitch, known):
        n = self.extent(pitch)[1]
        if self.compact:
            for turn in _TURNS:
                yield f"averaging along {turn} degrees", turn, n
            return
        turn = max(5.0, math.degrees(math.atan(1 / n)))
        for sign in (-1, 1):
            yield f"averaging direction turned by {sign * turn:.3g}", self.angle + sign * turn, n
        if self.ratio < 1.3 * _ELONGATED:
            yield "averaging in all directions", _TURNS, max(1, round(2 * math.sqrt(self.area / math.pi) / pitch))

    def regions(self, pitch):
        """範囲の縁を検出器の 1 画素だけ足す・削る形のうち、向きや縦横比が最も変わるもの。

        Regions with one detector pixel added or removed at the edge: those that
        change the axis and the aspect ratio most.
        """
        from scipy.ndimage import binary_dilation

        block = max(1, round(pitch / self.pitch))
        grown = binary_dilation(self.mask, np.ones((3, 3), dtype=bool)) & ~self.mask
        worn = self.mask & binary_dilation(~self.mask, np.ones((3, 3), dtype=bool), border_value=1)
        x, y = _grid(self.mask.shape, self.pitch)
        chosen = {}
        for word, edge, sign in (("added", grown, 1), ("removed", worn, -1)):
            r, c = np.nonzero(edge)
            weight = sign * block**2
            if not len(r) or self.sums[0] + weight < 4:
                continue
            px, py = x[r, c], y[r, c]
            angle, ratio = _axis(*(total + weight * part for total, part in
                                   zip(self.sums, (1, px, py, px * px, py * py, px * py))), self.pitch)
            turn = (angle - self.angle + 90) % 180 - 90
            for k in {int(pick(v)) for pick in (np.argmin, np.argmax) for v in (turn, ratio)}:
                chosen[word, int(r[k]), int(c[k])] = sign > 0
        for (word, r, c), value in chosen.items():
            mask = self.mask.copy()
            r0, c0 = max(0, r - (block - 1) // 2), max(0, c - (block - 1) // 2)
            mask[r0:r0 + block, c0:c0 + block] = value
            if not mask.any():
                continue
            changed = _MapDefect(mask, self.height, self.value, self.pitch)
            if min(changed.spans) >= 2 * pitch * (1 - 8 * _FLOAT_EPS):
                yield f"one pixel {word} at row {r}, column {c} of the mask", changed

    def trials(self):
        for label, size, depth in (("depth", 0, 1), ("size", 1, 0), ("all", 1, 1)):
            for factor in (0.9, 1.1):
                yield f"{label} x{factor}", _MapDefect(self.mask, self.height, self.value, self.pitch,
                                                       factor if size else 1.0, factor if depth else 1.0)
        if self.height is not None:
            yield "straight reading of the height map", _MapDefect(self.mask, self.height, self.value, self.pitch,
                                                                  smooth=False)
        yield from self.regions(self.pitch * self.fine)

    def check(self, shape, pitch, angles):
        if min(self.spans) * self.size < 2 * pitch * (1 - 8 * _FLOAT_EPS):
            raise ValueError("light_plan: at least 2 pixels must span the defect region")
        r, c = np.nonzero(self.mask)
        for k, (coords, count) in enumerate(zip((c + 0.5 - self.mask.shape[1] / 2,
                                                 self.mask.shape[0] / 2 - r - 0.5), shape[::-1])):
            half = (float(np.max(abs(self.origin[k] + (coords * self.pitch - self.origin[k]) * self.size)))
                    + self.pitch * self.size / 2)
            if half > count * pitch / 2 * (1 + 8 * _FLOAT_EPS):
                raise ValueError("light_plan: the defect region does not fit the picture")

    def half_span(self, angle):
        return (self.box[1] - self.box[0]) / 2, (self.box[3] - self.box[2]) / 2


def _map_defect(defect, shape, pitch):
    """地図で与えた欠陥を検査して読む。 / Validate a defect given as maps."""
    extra = set(defect) - {"mask", "height_mm", "albedo"}
    if extra:
        raise ValueError(f"light_plan: a defect with a mask takes height_mm and albedo, not {sorted(map(str, extra))}")
    mask = np.asarray(defect["mask"])
    if mask.ndim != 2 or (mask.dtype != bool and not np.all((mask == 0) | (mask == 1))):
        raise ValueError("light_plan: defect mask must be a 2-D map of True and False")
    mask = mask.astype(bool)
    fine = mask.shape[0] // shape[0]
    if fine < 1 or mask.shape != (shape[0] * fine, shape[1] * fine):
        raise ValueError(f"light_plan: defect mask {mask.shape} must have the shape of the background {shape} "
                         "or a whole multiple of it")
    if mask.size > _illum.MAX_HEIGHT_ELEMENTS:
        raise ValueError("light_plan: defect mask is too large")
    if not mask.any():
        raise ValueError("light_plan: defect mask is empty")
    height, albedo = defect.get("height_mm"), defect.get("albedo")
    if height is not None:
        height = np.asarray(height, dtype=np.float64)
        if height.shape != mask.shape or not np.all(np.isfinite(height)):
            raise ValueError("light_plan: defect height_mm must be a finite map of the shape of the mask")
        if not height.any():
            height = None
        else:
            _map_slope(height, pitch / fine, "defect height_mm")
    if albedo is not None:
        if np.ndim(albedo) == 0:
            albedo = _illum._finite(albedo, "defect albedo", nonneg=True)
            if albedo > 1:
                raise ValueError("light_plan: defect albedo must be 0..1")
        else:
            albedo = np.asarray(albedo, dtype=np.float64)
            if albedo.shape != mask.shape or not np.all(np.isfinite(albedo) & (albedo >= 0) & (albedo <= 1)):
                raise ValueError("light_plan: defect albedo must be a scalar or a finite 0..1 map of the mask shape")
    if height is None and albedo is None:
        raise ValueError("light_plan: a defect with a mask needs a height_mm that is not all zero, or an albedo")
    return _MapDefect(mask, height, albedo, pitch / fine, fine=fine)


def groove(shape, pixel_mm, width_mm, depth_mm, length_mm, angle_deg, center_mm=(0.0, 0.0)):
    """有限 V 溝の負の高さを返す。 / Return the negative heights of a finite V groove in mm.

    The straight centre segment is length_mm long, with circular ends of
    radius width_mm / 2. Angle is counter-clockwise from +x, +y is towards row
    zero. Only the requested grid is sampled, so a groove may be cropped here.
    """
    p = _pitch(pixel_mm, "groove")
    defect = _Groove(
        _illum._finite(width_mm, "width_mm", positive=True),
        _illum._finite(depth_mm, "depth_mm", positive=True),
        _illum._finite(length_mm, "length_mm", positive=True),
        _centre(center_mm),
    )
    angle = _illum._finite(angle_deg, "angle_deg")
    return defect.sample(*_grid(shape, p), angle)[0]


def turn_light(light, angle_deg):
    """光源を光軸の周りで回転する。 / Rotate the sampled light about the optical axis.

    Both positions (mm) and pointing directions rotate counter-clockwise as
    seen from the camera. The result describes a set of sampled emitters.
    """
    e, d, _, _ = _light(light, "turn_light")
    a = math.radians(_illum._finite(angle_deg, "angle_deg") % 360)
    r = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    out = dict(light, emitters=e @ r.T, directions=d @ r.T)
    out.pop("area", None)
    return out



def _outside_share(defect, angle, half_x, half_y):
    """長方形との交差面積を縦の切片で積分する。 / Integrate the capsule area inside the rectangle."""
    from scipy.integrate import quad

    radius = defect.width / 2
    cx, cy = defect.centre
    # 半径を単位にして積分する。 / Integrate in units of the capsule radius.
    length = defect.length / defect.width
    a = math.radians(angle % 180)
    ct, st = math.cos(a), math.sin(a)
    ex, ey = length * ct, length * st
    left, right = max((-half_x - cx) / radius, -abs(ex) - 1), min((half_x - cx) / radius, abs(ex) + 1)
    bottom, top = (-half_y - cy) / radius, (half_y - cy) / radius
    if right <= left or bottom >= abs(ey) + 1 or top <= -abs(ey) - 1:
        return 1.0

    def chord(x):
        bounds = []
        for bx, by in ((ex, ey), (-ex, -ey)):
            if abs(x - bx) < 1:
                height = math.sqrt(1 - (x - bx) ** 2)
                bounds.append((by - height, by + height))
        lo, hi = -math.inf, math.inf
        for offset, slope, span in ((ct * x, st, length), (-st * x, ct, 1)):
            if abs(slope) <= _FLOAT_EPS:
                if abs(offset) > span:
                    lo, hi = 1, 0
            else:
                ends = sorted(((-span - offset) / slope, (span - offset) / slope))
                lo, hi = max(lo, ends[0]), min(hi, ends[1])
        if hi > lo:
            bounds.append((lo, hi))
        if not bounds:
            return 0.0
        return max(0.0, min(top, max(hi for lo, hi in bounds)) - max(bottom, min(lo for lo, hi in bounds)))

    points = {end + delta for end in (ex, -ex) for delta in (-1, 1, -st, st)}
    area, _ = quad(chord, left, right, points=sorted(x for x in points if left < x < right), limit=100)
    return float(np.clip(1 - area / (4 * length + math.pi), 0, 1))


def _check_footprint(defect, shape, pitch, angles):
    rows, cols = shape
    half_x, half_y = cols * pitch / 2, rows * pitch / 2
    if defect.width < 2 * pitch * (1 - 8 * _FLOAT_EPS):
        raise ValueError("light_plan: at least 2 pixels must span the defect, "
                         f"which is {defect.width / pitch:.3g} pixels wide")
    cx, cy = defect.centre
    for a in angles:
        sx, sy = defect.half_span(a)
        if abs(cx) + sx > half_x * (1 + 8 * _FLOAT_EPS) or abs(cy) + sy > half_y * (1 + 8 * _FLOAT_EPS):
            outside = _outside_share(defect, a, half_x, half_y)
            raise ValueError(f"light_plan: the defect does not fit at {a:g} degrees "
                             f"({outside:.6%} of its footprint outside the picture)")


def _interpolate_axis(h, ss, slopes=False):
    # 外縁の半画素まで最後のセルを延長する。 / Extend the outer cells to the detector rim.
    coords = (np.arange(h.shape[0] * ss) + 0.5) / ss - 0.5
    k = np.clip(np.floor(coords).astype(int), 0, h.shape[0] - 2)
    f = coords - k
    diff = h[k + 1] - h[k]
    values = h if ss == 1 else h[k] + f[:, None] * diff
    if not slopes:
        return values
    knots = (f == 0) & (k > 0)
    diff[knots] = (h[k[knots] + 1] - h[k[knots] - 1]) / 2
    return values, diff


def _background(h, p, ss):
    along_x, dx = _interpolate_axis(h.T, ss, slopes=True)
    height, dy = _interpolate_axis(along_x.T, ss, slopes=True)
    return height, _interpolate_axis(dx.T, ss) / p, -dy / p


def _downsample(img, ss):
    rows, cols = img.shape
    return img.reshape(rows // ss, ss, cols // ss, ss).mean(axis=(1, 3)) if ss > 1 else img


def _spectrum(img):
    power = np.abs(np.fft.fft2(img, norm="forward")) ** 2
    power[0, 0] = 0
    return power


def _line_sigma(power, angle, n):
    """n 画素の線で平均した素地のばらつき。向きの組なら、その二乗平均。

    Variation of the background averaged along n pixels. For several
    directions, the root mean square over them.
    """
    if isinstance(angle, tuple):
        return math.sqrt(sum(_line_sigma(power, a, n) ** 2 for a in angle) / len(angle))
    a = math.radians(angle % 180)
    kr = np.fft.fftfreq(power.shape[0])[:, None]
    kc = np.fft.fftfreq(power.shape[1])[None, :]
    u = kc * math.cos(a) - kr * math.sin(a)
    w = np.sinc(n * u) / np.sinc(u)
    return math.sqrt(float(np.sum(power * w * w)))


class _Exposure:
    """素地の画素と露光の再利用。 / Cache the exposed background and its line noise."""

    def __init__(self, raw, rule=("median", 0.5, None)):
        self.raw = raw
        kind, level, limit = rule
        value = float(np.median(raw) if kind == "median" else raw.max())
        self.half_scale = value > 0
        # reference の 2 倍が満量。 / Full scale is twice the reference.
        self.reference = value / (2 * level) if self.half_scale else float(raw.max()) or 1.0
        if limit is not None:
            # 白とびが上限以内に収まるまで露光を下げる。 / Lower the exposure until few enough pixels saturate.
            allowed = min(raw.size - 1, math.floor(limit * raw.size))
            bright = float(np.partition(raw, raw.size - 1 - allowed, axis=None)[raw.size - 1 - allowed])
            self.reference = max(self.reference, bright / 2 * (1 + 1e-9))
        self.image = self.expose(raw)
        self.saturated = np.count_nonzero(self.image >= 1)
        self.black = np.count_nonzero(self.image <= 1 / 255)
        self.power = _spectrum(self.image)
        self.line = {}

    def expose(self, raw):
        # 飽和画素は除算前に上限をかける。 / Clamp before division to avoid overflow.
        return np.minimum(raw, 2 * self.reference) / self.reference * 0.5

    def sigma(self, angle, n):
        key = (angle, n)
        if key not in self.line:
            self.line[key] = _line_sigma(self.power, angle, n)
        return self.line[key]

    def measure(self, raw, window, fill, area, angle, n):
        base = self.image[window]
        defect = self.expose(raw)
        d = defect - base
        saturated = self.saturated + np.count_nonzero(defect >= 1) - np.count_nonzero(base >= 1)
        black = self.black + np.count_nonzero(defect <= 1 / 255) - np.count_nonzero(base <= 1 / 255)
        return _Signal(float(np.sqrt(np.sum(d * d) / area)), float(np.sum(d * fill) / np.sum(fill)),
                       saturated / self.image.size, black / self.image.size, self.sigma(angle, n), n)


@dataclass(frozen=True)
class _Signal:
    rms: float
    mean: float
    saturated: float
    black: float
    sd: float
    n: int

    def denominator(self, noise):
        return math.hypot(self.sd, noise / math.sqrt(self.n))

    def score(self, noise):
        denominator = self.denominator(noise)
        if denominator == 0:
            raise ValueError("light_plan: noise is too small to represent the score")
        score = self.rms / denominator
        if not math.isfinite(score):
            raise ValueError("light_plan: score is non-finite. Check the camera noise and exposure")
        return score


@dataclass(frozen=True)
class _Patch:
    geometry: tuple
    fine: tuple
    coarse: tuple
    active: np.ndarray
    fill: np.ndarray
    area: float
    n: int
    albedo: object = None
    line: object = None

    def touched(self):
        """欠陥が少しでもかかる画素。 / Detector pixels that the defect touches."""
        rows, cols = self.fill.shape
        ss = self.active.shape[0] // rows
        return self.active.reshape(rows, ss, cols, ss).any(axis=(1, 3))


class _PlanGrid:
    """同じ画素格子・基準面で傷の有無を比較する。 / Compare plain and defect radiance on one grid and datum."""

    def __init__(self, bg, p, ss, lights, sp, cz, shadows, rule=("median", 0.5, None)):
        if bg.size * ss**2 > _illum.MAX_HEIGHT_ELEMENTS:
            raise ValueError("light_plan: supersampled height map is too large")
        h, self.zx, self.zy = _background(bg, p, ss)
        x, y = _grid(h.shape, p / ss)
        self.geometry = _from_slopes(x, y, h, self.zx, self.zy, cz)
        self.p, self.ss, self.lights, self.sp, self.cz = p, ss, lights, sp, cz
        self.shadow_pitch = p / ss if shadows else None
        self.rule = rule
        self.plain = {}
        self.plain_fine = {}

    def exposure(self, name):
        if name not in self.plain:
            fine = _raster(self.geometry, self.lights[name], self.sp, self.shadow_pitch)
            self.plain_fine[name] = fine
            self.plain[name] = _Exposure(_downsample(fine, self.ss), self.rule)
        return self.plain[name]

    def patch(self, defect, angle):
        x, y, z = self.geometry[:3]
        ss, p = self.ss, self.p
        if self.shadow_pitch is not None:
            coarse = (slice(0, z.shape[0] // ss), slice(0, z.shape[1] // ss))
        else:
            cx, cy = defect.centre
            dx, dy = defect.half_span(angle)
            # 画素全体を置換できるよう粗い格子に揃える。 / Align the patch to whole detector pixels.
            col0 = (cx - dx) / p + z.shape[1] // ss / 2
            row0 = -(cy + dy) / p + z.shape[0] // ss / 2
            c0, r0 = max(0, math.floor(col0)), max(0, math.floor(row0))
            c1 = min(z.shape[1] // ss, math.ceil(col0 + 2 * dx / p))
            r1 = min(z.shape[0] // ss, math.ceil(row0 + 2 * dy / p))
            coarse = slice(r0, r1), slice(c0, c1)
        fine = tuple(slice(s.start * ss, s.stop * ss) for s in coarse)
        xf, yf, zf = x[fine], y[fine], z[fine]
        dz, zx, zy = defect.sample(xf, yf, angle)
        fill = _downsample(defect.region(xf, yf, dz, angle).astype(float), ss)
        active = dz < 0 if isinstance(defect, _Groove) else np.ones(dz.shape, dtype=bool)
        select = active if self.shadow_pitch is None else np.s_[:]
        geom = _from_slopes(xf[select], yf[select], (zf + dz)[select], (self.zx[fine] + zx)[select],
                            (self.zy[fine] + zy)[select], self.cz)
        area, n = defect.extent(p)
        albedo = defect.albedo(xf[select], yf[select], angle, self.sp["albedo"])
        if not fill.any():
            raise ValueError("light_plan: the defect footprint has no detector samples")
        return _Patch(geom, fine, coarse, active, fill, area, n, albedo, defect.line(angle))

    def samples(self, name, patch):
        self.exposure(name)
        values = _raster(patch.geometry, self.lights[name], self.sp, self.shadow_pitch, patch.albedo)
        if self.shadow_pitch is None:
            if name in self.plain_fine:
                fine = self.plain_fine[name][patch.fine].copy()
            else:
                # 触れない画素は素地の画素値のまま。 / Untouched pixels keep the value of the plain picture.
                fine = np.repeat(np.repeat(self.plain[name].raw[patch.coarse], self.ss, 0), self.ss, 1)
                rest = np.repeat(np.repeat(patch.touched(), self.ss, 0), self.ss, 1) & ~patch.active
                fine[rest] = _raster(tuple(g[patch.fine][rest] for g in self.geometry), self.lights[name], self.sp)
            # 溝の解析微分を使うので、差分のハローは不要。
            # Analytic groove slopes confine changes to the groove's support.
            fine[patch.active] = values
        else:
            fine = values
        return fine

    def image(self, name, patch):
        return _downsample(self.samples(name, patch), self.ss)

    def measure(self, name, patch, angle=None):
        raw = self.image(name, patch)
        signal = self.exposure(name).measure(raw, patch.coarse, patch.fill, patch.area, patch.line, patch.n)
        return signal, raw



def _ranks(scores):
    return sorted(scores, key=lambda name: (-scores[name], str(name)))


def _ties(a, b):
    return math.isclose(a, b, rel_tol=1e-12)


def _winner(scores, expected):
    ranks = _ranks(scores)
    first = ranks[0]
    wins = first == expected and (len(ranks) == 1 or not _ties(scores[first], scores[ranks[1]]))
    return first, wins


def _variant(grid, defect, angles, by_angle, noise):
    # 候補の最悪角が暫定首位を下回れば、その候補の残りの角は不要。
    # Once one angle loses to the incumbent's minimum, the candidate cannot win.
    patches = {}
    best, best_score, tied = None, -math.inf, False
    first = next(iter(by_angle))
    first_score = None
    for name, nominal in by_angle.items():
        worst = math.inf
        for k in np.argsort(nominal):
            angle = angles[k]
            if angle not in patches:
                patches[angle] = grid.patch(defect, angle)
            signal, _ = grid.measure(name, patches[angle], angle)
            worst = min(worst, signal.score(noise))
            if worst < best_score and not _ties(worst, best_score):
                break
        if _ties(worst, best_score):
            tied = True
        elif worst > best_score:
            best, best_score, tied = name, worst, False
        if name == first:
            first_score = worst
    return best, best_score, tied, first_score


def _size_trials(grid, defect, angles, fit_angles, by_angle, noise, best, shape):
    trials = []
    for case, changed in defect.trials():
        try:
            changed.check(shape, grid.p, fit_angles)
        except ValueError as exc:
            trials.append({"case": case, "best": None, "holds": False, "reason": str(exc)})
            continue
        winner, score, tied, first_score = _variant(grid, changed, angles, by_angle, noise)
        trials.append({"case": case, "best": winner, "score": score, "holds": winner == best and not tied,
                       "tie": tied, "nominal_best_score": first_score})
    return trials


def _reading_trials(grid, defect, known, signals, noise, best):
    """平均の取り方による首位と得点の範囲。 / First place and score range under alternate averaging."""
    trials = []
    bounds = {name: (min(s.score(noise) for s in values),) * 2 for name, values in signals.items()}
    for case, line, n in defect.readings(grid.p, known):
        scores = {}
        for name, values in signals.items():
            exposure = grid.exposure(name)
            scores[name] = min(replace(signal, sd=exposure.sigma(line, n),
                                       n=n).score(noise) for signal in values)
            lo, hi = bounds[name]
            bounds[name] = min(lo, scores[name]), max(hi, scores[name])
        winner, holds = _winner(scores, best)
        trials.append({"case": case, "best": winner, "score": scores[winner], "holds": holds,
                       "tie": winner == best and not holds})
    return trials, bounds


def _pairs(grid, rows, data, angles, noise):
    out = []
    top = [row["light"] for row in rows[:4]]
    for i, a in enumerate(top):
        for b in top[i + 1:]:
            ea, eb = grid.exposure(a), grid.exposure(b)
            combined = _Exposure(ea.raw / ea.reference + eb.raw / eb.reference, grid.rule)
            separate, together = [], []
            for angle, (patch, inputs) in zip(angles, data):
                sa, ia = inputs[a]
                sb, ib = inputs[b]
                separate.append(max(sa.score(noise), sb.score(noise)))
                raw = ia / ea.reference + ib / eb.reference
                signal = combined.measure(raw, patch.coarse, patch.fill, patch.area, patch.line, patch.n)
                together.append(signal.score(noise))
            out.append({"lights": [a, b], "separate": min(separate),
                        "separate_worst_angle_deg": angles[int(np.argmin(separate))], "combined": min(together),
                        "combined_worst_angle_deg": angles[int(np.argmin(together))]})
    return sorted(out, key=lambda r: -max(r["separate"], r["combined"]))


class _Highlights:
    """細い反射がかかりうる画素だけを、値が落ち着くまで細分する。

    Refine only the detector pixels that a narrow highlight can reach. The GGX
    lobe is about roughness**2 wide in the angle between normal and half
    vector. That angle changes along the surface with the distances of light
    and camera and with the curvature (the round groove ends, the twist of a
    bilinear cell). Where one subpixel step changes it by more than the lobe
    width, the plain grids can miss the highlight altogether.
    """

    def __init__(self, h, coarse, fine):
        self.h, self.coarse, self.fine = h, coarse, fine
        self.p, self.sp, self.cz = fine.p, fine.sp, fine.cz
        self.width = fine.sp["roughness"] ** 2
        self.twist = float(np.max(np.abs(h[1:, 1:] - h[1:, :-1] - h[:-1, 1:] + h[:-1, :-1]))) / fine.p**2
        # 双一次の地表が標本の境で折れる角度。 / Slope jumps of the bilinear surface at the samples.
        self.kink = max(float(np.max(np.abs(np.diff(h, 2, axis=k)))) for k in (0, 1)) / fine.p
        self.work = 0.0
        self.finest = fine.ss
        self.smooth = set()

    def _blocks(self, rows, cols, ss, defect, angle):
        """画素の一覧の標本点。 / Sample points and curvature for a list of detector pixels."""
        h, p = self.h, self.p
        offsets = (np.arange(ss) + 0.5) / ss - 0.5
        for start in range(0, len(rows), max(1, _RENDER_TILE * 4 // ss**2)):
            part = slice(start, start + max(1, _RENDER_TILE * 4 // ss**2))
            r = np.broadcast_to(rows[part, None, None] + offsets[None, :, None], (len(rows[part]), ss, ss))
            c = np.broadcast_to(cols[part, None, None] + offsets[None, None, :], r.shape)
            i = np.clip(np.floor(r).astype(int), 0, h.shape[0] - 2)
            j = np.clip(np.floor(c).astype(int), 0, h.shape[1] - 2)
            u, v = r - i, c - j
            z00 = h[i, j]
            zr, zc = h[i + 1, j] - z00, h[i, j + 1] - z00
            cross = h[i + 1, j + 1] - h[i + 1, j] - zc
            x, y = (c - (h.shape[1] - 1) / 2) * p, ((h.shape[0] - 1) / 2 - r) * p
            z, zx, zy = z00 + zr * u + zc * v + cross * u * v, (zc + cross * u) / p, -(zr + cross * v) / p
            bend = np.abs(cross) / p**2
            if defect is not None:
                dz, dx, dy = defect.sample(x, y, angle)
                z, zx, zy = z + dz, zx + dx, zy + dy
                bend = bend + defect.bend(x, y, angle)
            albedo = None if defect is None else defect.albedo(x, y, angle, self.sp["albedo"])
            yield part, _from_slopes(x, y, z, zx, zy, self.cz), bend, albedo

    def _offsets(self, geometry, bend, emitter):
        """半角と法線のずれ(正接)と、その 1 mm あたりの変化。 / Tangent offset from the lobe centre and its rate."""
        x, y, z, nx, ny, nz, vx, vy, vz, ndv = geometry
        lx, ly, lz = emitter[0] - x, emitter[1] - y, emitter[2] - z
        inv = 1 / np.maximum(np.sqrt(lx * lx + ly * ly + lz * lz), 1e-150)
        lx, ly, lz = lx * inv, ly * inv, lz * inv
        ndl = lx * nx + ly * ny + lz * nz
        hx, hy, hz = lx + vx, ly + vy, lz + vz
        length = np.maximum(np.sqrt(hx * hx + hy * hy + hz * hz), 1e-150)
        ndh = np.clip((ndl + ndv) / length, 1e-150, 1)
        rate = bend + (inv + np.abs(vz) / np.maximum(self.cz - z, 1e-150)) / length
        front = (ndl > 0) & (ndv > 0)
        return np.where(front, np.sqrt(np.maximum(1 - ndh * ndh, 0)) / ndh, np.inf), rate

    def select(self, name, window, defect=None, angle=0.0, samples=None, touched=None):
        """細分の要る画素とその隣。

        Return the detector pixels in the window that need a finer grid: those a
        narrow highlight can reach, those where one subpixel is so bright that
        the cut edge of a groove flank moves the pixel, and their neighbours.
        """
        from scipy.ndimage import binary_dilation

        shape = tuple(w.stop - w.start for w in window)
        # 欠陥が触れない画素は、素地の側で調べてある。 / The plain picture covers the pixels the defect does not touch.
        inside = np.ones(shape, dtype=bool) if touched is None else touched
        rows, cols = (g[inside] for g in np.mgrid[window])
        found = np.zeros(len(rows), dtype=bool)
        ss = self.fine.ss
        limit = self.width / 1.5
        # 中心の標本と曲がりの最大値で、反射が明らかに太い光源を省く。
        # Skip the emitters whose lobe is clearly wide, from the pixel centres and the largest curvature.
        bend_max = self.twist + (defect.bend_max if defect is not None else 0)
        emitters = set()
        for _, geometry, _, _ in self._blocks(rows, cols, 1, None, 0.0):
            for k, emitter in enumerate(self.fine.lights[name][0]):
                if k not in emitters:
                    _, rate = self._offsets(geometry, bend_max, emitter)
                    if 1.5 * np.max(rate) * self.p / ss > limit:
                        emitters.add(k)
        for part, geometry, bend, _ in self._blocks(rows, cols, 4, defect, angle) if emitters else ():
            for emitter in self.fine.lights[name][0][sorted(emitters)]:
                offset, rate = self._offsets(geometry, bend, emitter)
                narrow = rate * self.p / ss > limit
                found[part] |= np.any(narrow & (offset <= rate * self.p / 4 + 3 * self.width), axis=(1, 2))
        out = np.zeros(shape, dtype=bool)
        out[inside] = found
        if samples is not None:
            bright = samples > _BRIGHT_STEP * 2 * self.fine.exposure(name).reference * ss**2
            out |= bright.reshape(out.shape[0], ss, out.shape[1], ss).any(axis=(1, 3))
        return binary_dilation(out, np.ones((3, 3), dtype=bool)) if out.any() else out

    def reaches(self, name, defect, angles):
        """細い反射が溝のどこかにかかるか。 / Whether a narrow highlight can reach the defect in any direction."""
        patches = ((self.coarse.patch(defect, angle), angle) for angle in angles)
        return any(self.select(name, patch.coarse, defect, angle, None, patch.touched()).any()
                   for patch, angle in patches)

    def render(self, name, rows, cols, ss, defect=None, angle=0.0):
        """選んだ画素の値と、山を捉えたか。 / Pixel values, and whether every highlight in reach was sampled."""
        light = self.fine.lights[name]
        values = np.empty(len(rows))
        reached = np.zeros(len(light[0]), dtype=bool)
        hits = np.zeros(len(light[0]))
        self.work += len(rows) * ss**2 * len(light[0])
        step = self.p / ss
        for part, geometry, bend, albedo in self._blocks(rows, cols, ss, defect, angle):
            values[part] = _raster(geometry, light, self.sp, albedo=albedo).mean(axis=(1, 2))
            for k, emitter in enumerate(light[0]):
                offset, rate = self._offsets(geometry, bend, emitter)
                reached[k] |= bool(np.any((rate * step > self.width / 1.5) & (offset <= rate * step)))
                hits[k] += float(np.sum(1 / (1 + (offset / max(self.width, 1e-150)) ** 2) ** 2))
        return values, not np.any(reached & (hits < _MIN_HITS))

    def _affordable(self, name, count, ss):
        return self.work + count * ss**2 * len(self.fine.lights[name][0]) <= _MAX_REFINED_WORK

    def scores(self, name, defect, angles, noise):
        """各方向の得点・誤差・上限と、落ち着いたか。

        Return the score, its error and an upper bound for each direction, and
        whether the highlights settled. The error adds the last refinement of
        the highlights to the change of all other pixels between the two grids.
        """
        shape = self.h.shape
        shadows = self.fine.shadow_pitch is not None
        whole = slice(0, shape[0]), slice(0, shape[1])
        plain_mask = self.select(name, whole)
        coarse = self.coarse.exposure(name)
        if not shadows and self.kink <= 0.05 * self.width and not plain_mask.any() and name not in self.fine.plain and (
                np.max(self.coarse.plain_fine[name]) <= _BRIGHT_STEP * 2 * coarse.reference * self.fine.ss**2):
            # 滑らかに照らされた素地は粗い格子の画像で足りる。
            # The plain grid is good enough for a background without narrow or very bright highlights.
            self.fine.plain[name] = coarse
        cases = []
        for angle in angles:
            patches = self.fine.patch(defect, angle), self.coarse.patch(defect, angle)
            window = patches[0].coarse
            samples = self.fine.samples(name, patches[0])
            raws = _downsample(samples, self.fine.ss), self.coarse.image(name, patches[1])
            mask = self.select(name, window, defect, angle, samples, patches[0].touched()) | plain_mask[window]
            cases.append((angle, patches[0], raws, mask))
        exposures = self.fine.exposure(name), self.coarse.exposure(name)

        def measure(pictures, raws):
            return np.array([exposure.measure(raw, patch.coarse, patch.fill, patch.area, patch.line, patch.n).score(noise)
                             for exposure, (_, patch, _, _), raw in zip(pictures, cases, raws)])

        current = measure([exposures[0]] * len(cases), [case[2][0] for case in cases])
        count = np.count_nonzero(plain_mask) + sum(np.count_nonzero(case[3]) for case in cases)
        if not count:
            other = measure([exposures[1]] * len(cases), [case[2][1] for case in cases])
            self.smooth.add(name)
            return current, abs(current - other), current, True

        settled, change, other = False, np.zeros(len(cases)), current
        ss = self.fine.ss
        # 影は格子全体の光線追跡なので、局所の細分はできない。
        # Shadow rays need the whole height grid, so shadowed highlights are not refined locally.
        while not shadows and not settled and 2 * ss <= _MAX_SUBPIXELS and self._affordable(name, count, 2 * ss):
            ss *= 2
            self.finest = max(self.finest, ss)
            seen = True
            pictures = exposures
            if plain_mask.any():
                values, seen = self.render(name, *np.nonzero(plain_mask), ss)
                pictures = []
                for exposure in exposures:
                    raw = exposure.raw.copy()
                    raw[plain_mask] = values
                    pictures.append(_Exposure(raw, self.fine.rule))
            refined = [], []
            for angle, patch, raws, mask in cases:
                r, c = np.nonzero(mask)
                values, ok = self.render(name, r + patch.coarse[0].start, c + patch.coarse[1].start, ss, defect, angle)
                seen &= ok
                for out, raw in zip(refined, raws):
                    out.append(raw.copy())
                    out[-1][mask] = values
            previous, current = current, measure([pictures[0]] * len(cases), refined[0])
            other = measure([pictures[1]] * len(cases), refined[1])
            change = 2 * abs(current - previous)
            settled = seen and bool(np.all(change <= 0.02 * current))
        error = change + abs(current - other)
        bound = np.full(len(cases), np.inf)
        if not settled and not plain_mask.any() and not shadows:
            # 検出器は飽和するので、見落とした山が足せる明暗には上限がある。
            # The detector clips, which bounds what an unseen highlight can add in the selected pixels.
            raws = []
            for _, patch, (raw, _), mask in cases:
                base = exposures[0].image[patch.coarse]
                raws.append(np.where(mask, np.where(base < 0.5, 2 * exposures[0].reference, 0), raw))
            bound = measure([exposures[0]] * len(cases), raws)
        return current, error, bound, settled


def _finer_lead(bg, grid, defect, angles, mids, mid_scores, noise, ranks):
    """全候補を細かく計算し直して首位を確かめる。 / Recompute every candidate finely and test first place.

    Return the evidence, score bounds and detailed refinement results, and the reasons.
    """
    best = ranks[0]
    fine_ss = max(4, 2 * grid.ss)
    fine_ss += fine_ss % 2
    if bg.size * fine_ss**2 > _illum.MAX_HEIGHT_ELEMENTS:
        return None, None, ["the finer picture would exceed the supersampled height map limit"]
    fine = _PlanGrid(bg, grid.p, fine_ss, grid.lights, grid.sp, grid.cz, grid.shadow_pitch is not None, grid.rule)
    highlights = _Highlights(bg, grid, fine)
    refined, low, high, narrow = {}, {}, {}, []
    for name in ranks:
        scores, error, bound, settled = highlights.scores(name, defect, angles, noise)
        if mids:
            if name in highlights.smooth and not highlights.reaches(name, defect, mids):
                # 太い反射だけなら、中間の向きは粗い格子の得点と同じ誤差で足りる。
                # Without narrow highlights the plain grid is good enough between the directions.
                extra = np.asarray(mid_scores[name]), np.full(len(mids), np.max(error)), mid_scores[name], True
            else:
                extra = highlights.scores(name, defect, mids, noise)
            scores, error, bound = (np.concatenate(pair) for pair in zip((scores, error, bound), extra))
            settled &= extra[3]
        refined[name] = scores
        low[name] = float(np.min(scores - error))
        # 上限の無い見落としは首位に届くと見なす。 / An unbounded miss may reach first place.
        high[name] = float(np.min(scores + error if settled else np.maximum(bound, scores + error)))
        if not settled:
            narrow.append(name)
    minima = {name: float(np.min(scores)) for name, scores in refined.items()}
    winner, holds = _winner(minima, best)
    evidence = {"best": winner, "holds": holds, "supersample": fine_ss, "finest_supersample": highlights.finest,
                "scores": minima, "too_narrow": narrow}
    reasons = []
    if not holds:
        reasons.append("first place changes or ties in the finer picture")
    rivals = [name for name in ranks[1:] if high[name] >= low[best]]
    undecided = [name for name in narrow if name == best or name in rivals]
    if undecided:
        reasons.append("the reflection is too narrow to decide for " + ", ".join(map(str, undecided)))
    elif rivals and holds:
        reasons.append("the finer lead does not exceed its estimated error over " + ", ".join(map(str, rivals)))
    return evidence, (highlights, low, high, refined), reasons


def _spacing(emitters):
    """各点から隣までの距離。 / Distance from every emitter to its nearest neighbour."""
    from scipy.spatial import cKDTree

    return cKDTree(emitters).query(emitters, k=2)[0][:, 1]


def _spread_out(light, source):
    """広がった照明の点か、離れた別々の灯か。 / Whether the points sample one extended light."""
    if source.get("kind") in ("ring", "bar", "dome", "coaxial", "solid_angle", "backlight"):
        return True
    e = light[0]
    return len(e) > 1 and (_ring(light) is not None or bool(
        np.median(_spacing(e) / np.maximum(np.linalg.norm(e, axis=1), 1e-150)) < 0.5))


def _ring(light, min_points=3):
    """等間隔の輪なら (半径, 高さ, 位相, 局所の向き)。 / Radius, height, phase and local direction of an even ring."""
    e, d = light[:2]
    radius, azimuth = np.hypot(e[:, 0], e[:, 1]), np.arctan2(e[:, 1], e[:, 0])
    size = float(np.max(np.abs(e)))
    if (len(e) < min_points or np.min(radius) <= 1e-9 * size or np.ptp(radius) > 1e-6 * size
            or np.ptp(e[:, 2]) > 1e-6 * size):
        return None
    steps = np.diff(np.sort(azimuth), append=np.min(azimuth) + 2 * math.pi)
    c, s = np.cos(azimuth), np.sin(azimuth)
    local = np.stack([d[:, 0] * c + d[:, 1] * s, d[:, 1] * c - d[:, 0] * s, d[:, 2]], axis=1)
    if np.ptp(steps) > 1e-6 or np.max(np.ptp(local, axis=0)) > 1e-6:
        return None
    return radius[0], e[0, 2], azimuth[0], local[0]


def _turned(points, angle):
    c, s = math.cos(angle), math.sin(angle)
    return points @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])


def _rearranged(light, source, count, turn=0):
    """光源の形と全光量を保って点を置き直す。 / Resample the light's shape at fixed total power."""
    e, d, intensity, exponent = light
    n = len(e)
    kind = source.get("kind")
    weight = intensity * (n / count)
    u = (np.arange(count) + 0.5) / count
    if kind not in ("bar", "coaxial", "dome", "backlight") and (
            ring := _ring(light, 2 if kind == "ring" else 3)) is not None:
        radius, height, phase, local = ring
        a = phase + (np.arange(count) + (0 if turn else 0.5)) * 2 * math.pi / count
        c, s = np.cos(a), np.sin(a)
        points = np.stack([radius * c, radius * s, np.full(count, height)], axis=1)
        aims = np.stack([local[0] * c - local[1] * s, local[0] * s + local[1] * c, np.full(count, local[2])], axis=1)
        return points, aims, weight, exponent
    if kind in ("dome", "coaxial"):
        radius = float(np.linalg.norm(e[0])) if kind == "dome" else math.hypot(*e[0, :2]) / math.sqrt(0.5 / n)
        shape = dict(kind=kind, radius_mm=radius, height_mm=float(e[0, 2]) if e[0, 2] > 0 else 1.0)
        same = _illum.light_source(n=n, **shape)
        other = _illum.light_source(n=count, **shape)
        # 点列の向きも復元する。 / Recover both rotation and handedness of the supplied lattice.
        for handed in (np.array([1, 1, 1]), np.array([1, -1, 1])):
            seed = same["emitters"] * handed
            angle = math.atan2(e[0, 1], e[0, 0]) - math.atan2(seed[0, 1], seed[0, 0])
            if (np.max(np.abs(_turned(seed, angle) - e)) <= 1e-6 * radius
                    and np.max(np.abs(_turned(same["directions"] * handed, angle) - d)) <= 1e-6):
                phase = angle + handed[1] * (0.7 if turn else 0.0)
                return (_turned(other["emitters"] * handed, phase), _turned(other["directions"] * handed, phase),
                        weight, exponent)
        return None
    if n < 2 or kind == "ring":
        return None
    step = np.diff(e, axis=0)
    tolerance = 1e-6 * float(np.max(np.abs(e)))
    if np.max(np.abs(step - step.mean(axis=0))) <= tolerance:
        if turn:
            u = np.linspace(0, 1, count)
        points = e[0] + u[:, None] * (e[-1] - e[0])
        aims = np.stack([np.interp(u, np.linspace(0, 1, n), d[:, k]) for k in range(3)], axis=1)
        length = np.linalg.norm(aims, axis=1, keepdims=True)
        if np.all(length > 1e-9):
            return points, aims / length, weight, exponent
    # 平面格子は元の四辺の中を再標本化する。 / Resample a rectangular array within its original edges.
    side = math.isqrt(n)
    if side**2 == n and np.max(np.abs(d - d[0])) <= 1e-6:
        v = np.linspace(0, 1, side)
        x, y = e[side - 1] - e[0], e[-side] - e[0]
        if (np.linalg.norm(np.cross(x, y)) > 0 and
                np.max(np.abs(e.reshape(side, side, 3) - (e[0] + v[:, None, None] * y + v[None, :, None] * x)))
                <= tolerance):
            phase = 0.5 if turn else 0.0
            v = (u * (count * (math.sqrt(5) - 1) / 2) + phase) % 1
            return e[0] + u[:, None] * x + v[:, None] * y, np.broadcast_to(d[0], (count, 3)), weight, exponent
    return None


class _Arrangements:
    """発光点を倍にして得点の振れを測る。 / Measure the score variation across emitter doublings."""

    def __init__(self, grid, highlights, defect, angles, noise, sources):
        self.grid, self.highlights, self.defect = grid, highlights, defect
        self.angles, self.noise, self.sources = angles, noise, sources
        self.patches = [grid.patch(defect, angle) for angle in angles]
        # 局所細分の上限は配列ごとに適用する。 / Apply the local refinement limit to each arrangement.
        rows, cols = highlights.h.shape
        stride = max(1, math.ceil(math.sqrt(rows * cols / 1024)))
        self.probes = [(np.mgrid[:rows:stride, :cols:stride], stride, None, 0.0)]
        for patch, angle in list(zip(self.patches, angles))[::max(1, len(angles) // 6)]:
            stride = max(1, math.ceil(math.sqrt(patch.fill.size / 256)))
            window = tuple(slice(w.start, w.stop, stride) for w in patch.coarse)
            self.probes.append((np.mgrid[window], stride, defect, angle))

    def resolved(self, light):
        """反射の山を点で拾えるか。 / Whether the points resolve the lobe they can reach."""
        e = light[0]
        gap = _spacing(e) / np.maximum(np.linalg.norm(e, axis=1), 1e-150) / 2
        if np.all(gap <= self.highlights.width):
            return True
        offsets = np.full(len(e), np.inf)
        for (rows, cols), stride, defect, angle in self.probes:
            for _, geometry, bend, _ in self.highlights._blocks(rows.ravel(), cols.ravel(), 2, defect, angle):
                for k in np.flatnonzero(gap > self.highlights.width):
                    offset, rate = self.highlights._offsets(geometry, bend, e[k])
                    offsets[k] = min(offsets[k], float(np.min(offset - rate * self.grid.p * stride / 4)))
        return bool(np.all(gap <= np.hypot(self.highlights.width, np.maximum(offsets, 0))))

    def _scores(self, name, light):
        """新しい点列の得点と画素誤差。 / Scores and pixel errors for a new arrangement."""
        key = ("rearranged", name)
        fine = self.highlights.fine
        grids = self.grid, fine
        try:
            for grid in grids:
                grid.lights[key] = light
            if name in self.highlights.smooth:
                signals = [self.grid.measure(key, patch, angle)[0] for patch, angle in zip(self.patches, self.angles)]
                return np.array([signal.score(self.noise) for signal in signals]), 0.0
            local = _Highlights(self.highlights.h, self.grid, fine)
            scores, error, _, settled = local.scores(key, self.defect, self.angles, self.noise)
            return (scores, error) if settled else None
        finally:
            for grid in grids:
                for cache in (grid.lights, grid.plain, grid.plain_fine):
                    cache.pop(key, None)

    def resolved_pair(self, name, light, count, dense=None):
        """同じ点数の別配置でも反射を拾えるか。 / Check lobe coverage in two layouts at one density."""
        if dense is None:
            dense = _rearranged(light, self.sources[name], count)
        alternate = _rearranged(light, self.sources[name], count, turn=1)
        if dense is None or alternate is None:
            return None, "the emitting surface cannot be resampled"
        if not self.resolved(dense) or not self.resolved(alternate):
            return None, f"the points are too sparse at {count} to resolve the reflection"
        return (dense, alternate), None

    def check(self, name, light, given, interval, min_score, visibility, capped=None):
        """倍増ごとの観測を含む区間と、最後の増分の誤差。 / An envelope over doublings plus the last increment."""
        start = len(light[0])
        count = min(2 * start, _MAX_EMITTERS) if start < _MAX_EMITTERS else _MAX_EMITTERS // 2
        centre = float(np.min(given))
        low, high = centre, centre
        previous = given
        trials = []
        while True:
            other = capped[0] if count == _MAX_EMITTERS and capped is not None else _rearranged(
                light, self.sources[name], count)
            if other is None:
                return (0.0, math.inf), trials, "the emitting surface cannot be resampled"
            result = self._scores(name, other)
            if result is None:
                return (0.0, math.inf), trials, "the finer picture cannot resolve a highlight"
            scores, error = result
            trial_low, trial_high = float(np.min(scores - error)), float(np.min(scores + error))
            trials.append({"points": count, "lower": trial_low, "upper": trial_high})
            low, high = min(low, trial_low), max(high, trial_high)
            trial_bounds = max(0.0, interval[0] - (centre - low)), interval[1] + (high - centre)
            if (visibility is True and trial_bounds[0] < min_score) or (
                    visibility is False and trial_bounds[1] >= min_score):
                return (trial_bounds, trials,
                        "the score crosses the visibility limit when the points are doubled")
            last = float(np.max(abs(scores - previous)))
            if count == _MAX_EMITTERS:
                break
            previous, count = scores, min(2 * count, _MAX_EMITTERS)

        pair, issue = (capped, None) if capped is not None else self.resolved_pair(name, light, count, other)
        alt = self._scores(name, pair[1]) if pair is not None else None
        if alt is None:
            return (0.0, math.inf), trials, issue or "the finer picture cannot resolve a highlight"
        scores_alt, error = alt
        phase_low, phase_high = float(np.min(scores_alt - error)), float(np.min(scores_alt + error))
        trials[-1].update(phase_lower=phase_low, phase_upper=phase_high)
        # 画素誤差の区間に光源点の変動を加える。 / Add sample layout variation to the pixel error.
        tail = max(last, float(np.max(abs(scores - scores_alt))))
        drop = max(0.0, centre - min(low, phase_low)) + tail
        rise = max(0.0, max(high, phase_high) - centre) + tail
        return (max(0.0, interval[0] - drop), interval[1] + rise), trials, None


def _visibility(bounds, best, limit, detector=None):
    lo = detector[best][0] if detector is not None else 1.0
    if bounds[best][0] * lo >= limit:
        return True
    if all(high * (detector[name][1] if detector is not None else 1.0) < limit
           for name, (_, high) in bounds.items()):
        return False
    return None


def _has_lead(bounds, best, lead):
    bar = (1 - lead) * bounds[best][0]
    return all(bar > high and not _ties(bar, high) for name, (_, high) in bounds.items() if name != best)


def _light_points(grid, defect, angles, noise, ranks, state, bounds, sources, min_score, min_lead, settle):
    """候補の可視性と差の区間を光源点の誤差で広げる。 / Widen the score bounds for emitter sampling error."""
    best = ranks[0]
    visible = _visibility(bounds, best, min_score)
    if visible is None:
        return bounds, {}, []
    lights = {name: grid.lights[name] for name in ranks if _spread_out(grid.lights[name], sources[name])}
    if not lights:
        return bounds, {}, []
    highlights, _, _, refined = state
    trial = _Arrangements(grid, highlights, defect, angles, noise, sources)
    updated = bounds.copy()
    tests, loose, reasons = {}, [], []
    capped = {}
    if settle:
        # 上限でも足りない対抗光があれば、確定できないので残りの対抗光の描画を省く。
        # If a rival is unresolved at the cap, the other rivals cannot establish a settled lead.
        for name, light in lights.items():
            if name == best:
                continue
            capped[name], issue = trial.resolved_pair(name, light, _MAX_EMITTERS)
            if issue:
                updated[name], tests[name] = (0.0, math.inf), []
                loose.append(name)
                reasons.append(f"{name}: light points leave the result undecided because {issue}")
                break
    # 上限の検査が成り立つ場合だけ得点を再計算する。 / Score the comparison only if it can be resolved at the cap.
    for name in (() if loose else lights):
        if visible is True and name != best and (not settle or not _has_lead(updated, best, min_lead)):
            continue
        target = visible if name == best or visible is False else None
        updated[name], tests[name], issue = trial.check(name, lights[name], refined[name], bounds[name], min_score,
                                                       target, capped.get(name))
        if issue:
            loose.append(name)
            reasons.append(f"{name}: light points leave the result undecided because {issue}")
        if _visibility(updated, best, min_score) is not visible:
            reasons.append(f"the light-point score bounds cross the lowest visible score of {min_score:g}")
            break
    for name in lights.keys() - tests.keys():
        updated[name] = 0.0, math.inf
    if settle and not _has_lead(updated, best, min_lead):
        reasons.append(f"the lead does not stay above {min_lead:.0%} with the error of the light points")
    evidence = {"holds": not reasons, "trials": tests, "too_few": loose,
                "points": {name: entries[-1]["points"] for name, entries in tests.items() if entries},
                "moves": {name: max(bounds[name][0] - lo, hi - bounds[name][1]) if math.isfinite(hi) else None
                          for name, (lo, hi) in updated.items()}}
    return updated, evidence, reasons


def _settle(bg, grid, defect, angles, mids, fit_angles, signals, by_angle, noise, ranks, check_size,
            sources, min_score, min_lead):
    best = ranks[0]
    nominal = {name: min(by_angle[name]) for name in ranks}
    margin = nominal[best] - nominal[ranks[1]] if len(ranks) > 1 else None
    bounds = dict.fromkeys(ranks, (0.0, math.inf))
    evidence, reasons, sizes = {}, [], []
    if len(ranks) < 2:
        reasons.append("only one candidate light")
    elif _ties(nominal[best], nominal[ranks[1]]):
        reasons.append("the first two candidate scores tie")
    if not check_size:
        reasons.append("the dimension checks were disabled (check_size=False)")
        return margin, None, sizes, evidence, reasons, None, bounds
    if isinstance(defect, _MapDefect) and defect.clipped:
        reasons.append("the mask touches the picture edge. Use a larger field to check the whole defect")
        return margin, None, sizes, evidence, reasons, None, bounds

    mid_scores = {name: [] for name in ranks}
    for angle in mids:
        patch = grid.patch(defect, angle)
        for name in ranks:
            signal, _ = grid.measure(name, patch, angle)
            mid_scores[name].append(signal.score(noise))
    if mids:
        angular = {name: min(nominal[name], *mid_scores[name]) for name in ranks}
        winner, holds = _winner(angular, best)
        evidence["interleaved_angles"] = {"best": winner, "holds": holds, "angles_deg": mids}
        if not holds:
            reasons.append("first place changes or ties with the interleaved groove directions")
    finer, state, finer_reasons = _finer_lead(bg, grid, defect, angles, mids, mid_scores, noise, ranks)
    reasons.extend(finer_reasons)
    if state is None:
        return margin, None, sizes, evidence, reasons, None, bounds
    evidence["finer_picture"] = finer
    _, low, high, _ = state
    bounds = {name: (max(0.0, min(nominal[name], low[name])), max(nominal[name], high[name])) for name in ranks}
    if any(not grid.exposure(name).half_scale for name in ranks):
        reasons.append("a plain picture has zero reference radiance, so the specified exposure cannot be set")

    readings, read_bounds = _reading_trials(grid, defect, not mids, signals, noise, best)
    evidence["averaging"] = {"holds": all(trial["holds"] for trial in readings), "trials": readings}
    if not evidence["averaging"]["holds"]:
        reasons.append("first place depends on the direction of the averaging")
    for name, (read_low, read_high) in read_bounds.items():
        lower, upper = bounds[name]
        # 向きと長さによる得点の比を画素誤差の区間にも適用する。 / Propagate the change in noise to both bounds.
        if nominal[name] > 0:
            bounds[name] = lower * (read_low / nominal[name]), upper * (read_high / nominal[name])

    if _visibility(bounds, best, min_score) is not False and len(ranks) > 1:
        doubled = {name: min(s.score(2 * noise) for s in signals[name]) for name in ranks}
        winner, holds = _winner(doubled, best)
        evidence["double_noise"] = {"best": winner, "holds": holds}
        if not holds:
            reasons.append("first place changes or ties with twice the camera noise")
        sizes = _size_trials(grid, defect, angles, fit_angles, {name: by_angle[name] for name in ranks},
                             noise, best, bg.shape)
        if any(not trial["holds"] for trial in sizes):
            reasons.append("first place changes, ties, or cannot be checked after a small change of the defect")

    detector = None
    if isinstance(defect, _MapDefect):
        # 長さ当たりの独立画素が半分・倍になったときの可視性の余裕を確認する。
        # Check visibility headroom if the number of independent pixels along the same physical length halves or doubles.
        detector = {}
        for name, values in signals.items():
            ratios = [s.denominator(noise) / s.denominator(noise * change)
                      for s in values for change in (math.sqrt(2), math.sqrt(0.5))]
            detector[name] = min(ratios), max(ratios)
        # 画素数と、マスクの境界・高さの読み方の変動を合わせて確認する。
        # Combine detector sampling with the measured sensitivity to how the mask and heights are read.
        scores = [trial["nominal_best_score"] for trial in sizes if "nominal_best_score" in trial]
        if scores and nominal[best] > 0:
            lo, hi = detector[best]
            detector[best] = lo * min(1.0, min(scores) / nominal[best]), hi
    visible = _visibility(bounds, best, min_score, detector)
    can_settle = not reasons and visible is True and _has_lead(bounds, best, min_lead)
    if visible is not None:
        bounds, points, point_reasons = _light_points(grid, defect, angles + mids, noise, ranks, state, bounds,
                                                      sources, min_score, min_lead, can_settle)
        if points:
            evidence["light_points"] = points
        reasons.extend(point_reasons)
        visible = _visibility(bounds, best, min_score, detector)
    if detector is not None and visible is not _visibility(bounds, best, min_score):
        reasons.append("visibility depends on the mask or the number of independent detector pixels along it")
    if visible is not True:
        reasons.append(f"no light is sure to reach the lowest visible score of {min_score:g}")
    elif not can_settle and not _has_lead(bounds, best, min_lead):
        reasons.append(f"the score bounds do not leave a lead of {min_lead:.0%} of the best score")
    error = None
    if margin is not None:
        width = nominal[best] - bounds[best][0] + bounds[ranks[1]][1] - nominal[ranks[1]]
        error = width if math.isfinite(width) else None
    evidence["score_bounds"] = {name: {"lower": lo, "upper": hi if math.isfinite(hi) else None}
                                for name, (lo, hi) in bounds.items()}
    return margin, error, sizes, evidence, reasons, visible, bounds


def _group(ranks, bounds, sizes, evidence, visible, min_lead):
    """首位と区別できなかった照明。 / Lights that the checks could not distinguish from first place."""
    if visible is False:
        return []
    trials = [evidence.get(key, {}) for key in ("double_noise", "interleaved_angles", "finer_picture")]
    alike = {trial.get("best") for trial in [*sizes, *trials, *evidence.get("averaging", {}).get("trials", ())]}
    lead = (1 - min_lead) * bounds[ranks[0]][0]
    return [ranks[0], *(name for name in ranks[1:] if name in alike or bounds[name][1] >= lead)]


def _assumed(surface):
    """仕上げの指定で足りない値。 / Values missing from a surface given as a dict."""
    return [key for key in ("albedo", "roughness", "f0") if key not in surface] if isinstance(surface, dict) else []


def _positive_integer(value, name):
    x = _illum._finite(value, name, positive=True)
    if not x.is_integer():
        raise ValueError(f"light_plan: {name} must be a positive integer")
    return int(x)


def light_plan(background_mm, pixel_mm, defect, candidates, *, surface=None, camera_z_mm=300.0, noise=0.01,
               shadows=False, n_angles=12, pairs=True, check_size=True, supersample=3, exposure="median",
               exposure_level=0.5, max_saturated=None, min_score=3.0, min_lead=0.1):
    """欠陥のコントラストで照明を順位付けし、首位の安定性を確認する。

    高さと画素ピッチを mm に揃えます。マスクは欠陥の全体を含め、画面の端に
    触れる場合は順位表だけを返します。色は素地全体にはスカラーを、欠陥には
    スカラーまたはマスクと同じ形の配列を指定できます。長短の判定には面積を
    重みとしたマスクの共分散を使い、短い方にも検出器の 2 画素が必要です。
    得点は画像差の RMS を、平均後の素地のばらつきとカメラ雑音の二乗和の平方根
    で割った値です。広い光源では点を倍増して、この得点の可視限界と首位の差を
    点の置き方による誤差込みで検査します。下に mm での校正と実行例があります。

    Rank sampled lights given as a mapping from names to ``illumdesign``
    lights. Use square pixels and supply all lengths in mm. Heights share the
    background median as datum. Adjacent map samples and analytic groove slopes
    are checked for a unit error. The input is refused above 4 mm of rise per
    mm of run. A groove takes ``width_mm``, ``depth_mm``, ``length_mm``,
    ``angle_deg`` and an optional ``center_mm`` (x, y). An unknown angle (None)
    uses the worst of ``n_angles`` directions over half a turn. A groove that
    extends outside the field is refused.

    For a mapped defect, supply ``mask`` with True inside and ``height_mm``
    (signed change, positive up), ``albedo`` (diffuse reflectance), or both.
    A scalar defect albedo fills the mask. An albedo array supplies one finite
    value from 0 to 1 per mask cell. Outside the mask the plain surface albedo
    applies. The mask and its maps may use the background shape or the same
    integer multiple along both axes, covering the same physical field. Supply
    the whole defect. A mask that touches the field edge can be ranked and
    leaves visibility and settlement open. The minimum width is two detector
    pixels, measured by projecting the mask cells across the short principal
    axis. The aspect is the square root of the ratio of the two area-weighted
    covariance eigenvalues, including the area of each mask cell.

    ``surface`` takes a preset or a dict with scalar ``albedo``, ``roughness``
    and ``f0``. A partial dict uses the defaults listed in ``settled_reasons``.
    Exposure is calibrated on the plain picture per light. ``exposure="median"``
    puts its median at ``exposure_level`` of full scale, and ``"peak"`` uses
    its highest value. When the requested reference is zero the plain peak
    is used if present. ``max_saturated`` can limit clipping by lowering the
    exposure. Excess clipping of the best defect prevents settlement.

    The numerator is ``sqrt(sum((defect_image - plain_image)**2) / A)`` after
    detector integration and clipping to full scale. ``A`` is the area in
    detector pixels of the mask or of the groove core deeper than a tenth of
    its maximum depth. The denominator is ``sqrt(sigma_bg**2 + noise**2 / N)``.
    ``noise`` is the independent camera RMS per detector pixel as a fraction
    of full scale. ``sigma_bg`` is the RMS of the exposed plain picture after
    averaging along a line of ``N`` pixels. Its variance is the sum of the
    plain picture's normalized Fourier power (with DC removed) times
    ``(sinc(N*u) / sinc(u))**2``, with ``u`` the frequency along that line.
    ``N`` rounds the groove length to pixels, or for a mask of aspect at least
    1.5 it rounds the long span less the short span and uses the long axis.
    A compact mask uses the diameter of a circle of equal area and averages
    the background variance over all sampled directions. ``N`` is at least one.

    ``min_score=3`` requires a signal three times that denominator. A false
    ``visible`` means the upper bound of every candidate stays below the limit.
    A true value means the first light's lower bound reaches it. Counts that
    straddle the limit or a check that cannot be resolved can yield ``None``.
    With maps the visibility check also varies the number of independent
    camera samples along the same physical length by a factor of two and
    allows for the change in score under the mask and height trials.
    ``settled`` (also ``decided``) requires a visible best light, and every
    rival's upper score smaller than ``(1 - min_lead)`` times the first
    light's lower score. The default ``min_lead=0.1`` is a 10% lead relative to
    first place. The checks cover finer subpixel integration, changes to the
    defect dimensions, double camera noise, alternate averaging, and interleaved
    directions for an unknown groove angle. With shadows, local refinement of
    narrow highlights is unavailable. ``check_size=False`` leaves a ranking.

    For extended lights, settlement and invisible calls check the supplied
    points and repeated doublings at fixed total intensity through 256 points
    per light, with a second arrangement at that density. An unresolved light
    can stop the comparison at the cap check and leave the visibility of an
    unchecked leader open as well. If the score limit or lead is crossed,
    the point layout cannot be resampled, or a highlight remains unresolved,
    the reasons identify the uncertainty. Widely spaced custom lamps are taken
    as discrete lamps. ``stability["light_points"]`` gives the counts and score
    ranges tested when a decision was possible. These are numerical checks of
    one Lambert–GGX reflection under the stated surface and noise model.

    The table keeps the requested-grid scores, worst angles, signed mean
    contrast, and saturated and black fractions. ``best`` is its first name.
    ``best_group`` gives the indistinguishable candidates or an empty list when
    the defect is invisible. ``margin`` is the nominal gap in score units.
    ``score_error`` is the estimated erosion of that gap against the nominal
    runner-up, with ``None`` for an unavailable estimate. Pairs compare two
    images scored separately with a single image under both lights.

    For example, if 24 detector pixels span 1.20 mm and the profiler reports
    height in micrometres, use ``pixel_mm=1.20/24`` and divide each height by
    1000. This makes a 20 micrometre dent 0.020 mm deep.

    >>> import numpy as np
    >>> from fullseye import light_plan, light_source
    >>> pixel_mm = 1.20 / 24
    >>> row, col = np.indices((24, 24))
    >>> r2 = pixel_mm**2 * ((row - 11.5)**2 + (col - 11.5)**2)
    >>> dent_um = -20 * np.maximum(1 - r2 / 0.30**2, 0)**2
    >>> candidates = {"low": light_source("point", position=(0, 40, 9)),
    ...               "top": light_source("point", position=(0, 0, 60))}
    >>> plan = light_plan(np.zeros_like(dent_um), pixel_mm,
    ...                   {"mask": dent_um < 0, "height_mm": dent_um / 1000},
    ...                   candidates, surface={"albedo": 0.68, "roughness": 1.0, "f0": 0.0})
    >>> assert plan["best"] == "low" and plan["visible"] is True and plan["settled"]

    To build the optional compiled raster from a checkout with a C compiler,
    set ``FULLSEYE_BUILD_LIGHT_RASTER=1`` and run ``python setup.py build_ext
    --inplace``. It accelerates shadowless rendering with cosine exponents
    zero and one. The NumPy raster handles shadows and other exponents.
    """
    op = "light_plan"
    if exposure not in ("median", "peak"):
        raise ValueError("light_plan: exposure must be 'median' or 'peak'")
    level = _illum._finite(exposure_level, "exposure_level", positive=True)
    if level > 1:
        raise ValueError("light_plan: exposure_level must be a fraction of full scale, above 0 and up to 1")
    if max_saturated is not None:
        max_saturated = _illum._finite(max_saturated, "max_saturated", nonneg=True)
        if max_saturated > 1:
            raise ValueError("light_plan: max_saturated must be a share of the picture, 0..1")
    min_score = _illum._finite(min_score, "min_score", nonneg=True)
    min_lead = _illum._finite(min_lead, "min_lead", nonneg=True)
    if min_lead >= 1:
        raise ValueError("light_plan: min_lead must be a share of the best score, below 1")
    bg = _height(background_mm, op, "background_mm")
    p = _pitch(pixel_mm, op)
    _map_slope(bg, p, "background_mm")
    if not isinstance(defect, dict):
        raise ValueError("light_plan: defect must be a dict with width_mm, depth_mm, length_mm and angle_deg")
    if "mask" in defect:
        cut = _map_defect(defect, bg.shape, p)
        ang = cut.angle
    else:
        cut = _Groove(*(_illum._finite(defect.get(key), f"defect {key}", positive=True)
                        for key in ("width_mm", "depth_mm", "length_mm")), _centre(defect.get("center_mm", (0, 0))))
        _check_slope(cut.depth / (cut.width / 2), "defect depth_mm")
        ang = defect.get("angle_deg")
    if ang is None:
        n_angles = _positive_integer(n_angles, "n_angles")
        angles = [180.0 * k / n_angles for k in range(n_angles)]
        mids = [180.0 * (k + 0.5) / n_angles for k in range(n_angles)]
        # 方向が不明なら両軸で最大幅を検査する。 / The two axes give the maximum spans for all possible angles.
        fit_angles = (0, 90)
    else:
        angles, mids = [_illum._finite(ang, "defect angle_deg")], []
        fit_angles = angles
    cut.check(bg.shape, p, fit_angles)
    if not isinstance(candidates, dict) or not candidates:
        raise ValueError("light_plan: candidates must be a dict of light names to lights")
    lights = {name: _light(light, op) for name, light in candidates.items()}
    nz = _illum._finite(noise, "noise", positive=True)
    ss = _positive_integer(supersample, "supersample")
    cz = _illum._finite(camera_z_mm, "camera_z_mm", positive=True)
    if surface is None:
        raise ValueError("light_plan: the surface decides which light wins, so it must be given: matte, satin, glossy, "
                         "mirror, brushed_metal or a dict with albedo, roughness and f0")
    if isinstance(surface, dict) and np.ndim(surface.get("albedo")) != 0:
        raise ValueError("light_plan: surface albedo must be a scalar. Pass a defect colour map as defect['albedo'] "
                         "with defect['mask'] and a scalar plain-surface albedo")
    sp = _illum._surface_params(surface)
    bg = bg - np.median(bg)
    grid = _PlanGrid(bg, p, ss, lights, sp, cz, shadows, (exposure, level, max_saturated))
    signals = {name: [] for name in lights}
    data = []
    for angle in angles:
        patch = grid.patch(cut, angle)
        inputs = {name: grid.measure(name, patch, angle) for name in lights}
        for name, (signal, _) in inputs.items():
            signals[name].append(signal)
        if pairs and len(lights) > 1:
            data.append((patch, inputs))
    by_angle = {name: [signal.score(nz) for signal in values] for name, values in signals.items()}
    ranks = _ranks({name: min(scores) for name, scores in by_angle.items()})
    rows = []
    for name in ranks:
        scores = by_angle[name]
        k = int(np.argmin(scores))
        values = signals[name]
        rows.append({"light": name, "score": scores[k], "worst_angle_deg": angles[k], "score_by_angle": scores,
                     "mean_contrast": values[k].mean / values[k].denominator(nz),
                     "saturated": max(s.saturated for s in values), "black": max(s.black for s in values)})
    out_pairs = _pairs(grid, rows, data, angles, nz) if data else []
    margin, error, sizes, evidence, reasons, visible, bounds = _settle(
        bg, grid, cut, angles, mids, fit_angles, signals, by_angle, nz, ranks, check_size, candidates, min_score, min_lead)
    if _assumed(surface):
        reasons.append("the surface lacks " + ", ".join(f"{key} (taken as {sp[key]:g})" for key in _assumed(surface)))
    if max_saturated is not None and rows[0]["saturated"] > max_saturated:
        reasons.append(f"the defect itself saturates more than {max_saturated:.1%} of the picture")
    group = _group(ranks, bounds, sizes, evidence, visible, min_lead)
    notes = list(_NOT_MODELLED)
    if visible is False:
        notes.append(f"no light shows this defect: every score is below {min_score:g}")
    notes.append("shadows cast by the surface on itself are %s" % ("computed" if shadows else "not computed"))
    if mids and rows[0]["score"] < 0.5 * max(max(scores) for scores in by_angle.values()):
        notes.append("the best worst-angle score is less than half the strongest single-angle score. See pairs")
    glare = [str(name) for name in ranks if _glare(lights[name], sp) is not None]
    if glare:
        notes.append(f"the glare lobe is narrower than the emitter spacing for {', '.join(glare)}. "
                     "More emitters can resolve the lobe")
    for row in rows:
        if row["saturated"] > 0.01:
            notes.append(f"{row['light']} saturates {row['saturated']:.1%} of the picture at the selected exposure")
    for name in ranks:
        if not grid.exposure(name).half_scale:
            notes.append(f"{name}: the plain median is zero. Exposure uses the plain peak when present")
    notes.extend(reasons)
    return {"table": rows, "pairs": out_pairs, "best": ranks[0], "settled": not reasons, "decided": not reasons,
            "visible": visible, "best_group": group if reasons else ranks[:1],
            "settled_reasons": reasons, "margin": margin, "score_error": error, "stability": evidence,
            "size_check": sizes, "angles_deg": angles, "shadows": bool(shadows), "noise": nz, "notes": notes,
            "checked": [f"{len(rows)} lights, {len(angles)} angles, "
                        f"{surface if isinstance(surface, str) else 'surface given'}, "
                        f"camera {cz:.0f} mm above, noise {nz:.3g} of full scale"]}
