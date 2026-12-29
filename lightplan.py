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
from dataclasses import dataclass

import numpy as np

import illumdesign as _illum
from reasons import reason as _reason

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


def _raster(geometry, light, surface, shadow_pitch=None):
    """画素の小ブロック内で光源を合成する。 / Fuse the emitter sum over cache-sized blocks."""
    shape = geometry[0].shape
    emitters, directions, intensity, exponent = light
    diffuse = surface["albedo"] / math.pi
    a2, f0 = surface["roughness"] ** 4, surface["f0"]
    arrays = tuple(g.ravel() for g in geometry)
    out = np.zeros(arrays[0].size)
    for start in range(0, out.size, _RENDER_TILE):
        tile = slice(start, start + _RENDER_TILE)
        x, y, z, nx, ny, nz, vx, vy, vz, ndv = (g[tile] for g in arrays)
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
            value = (diffuse + specular) * np.where(front, np.maximum(ndl, 0), 0) / d2
            if exponent != 0:
                cone = np.maximum(-(dx * lx + dy * ly + dz * lz), 0)
                value *= cone if exponent == 1 else cone**exponent
            if shadow_pitch is not None:
                lit = np.flatnonzero(value > 0)
                hit = _shadowed(geometry[2], shadow_pitch, (ex, ey, ez), lit + start)
                value[lit[hit]] = 0
            accum += value
    out *= intensity
    if not np.all(np.isfinite(out)):
        raise ValueError("radiance is non-finite. Check height, emitter distances and surface parameters")
    return out.reshape(shape)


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

    def half_span(self, angle):
        a = math.radians(angle % 180)
        return (self.width + self.length * abs(math.cos(a))) / 2, (
            self.width + self.length * abs(math.sin(a))) / 2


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
    a = math.radians(angle % 180)
    kr = np.fft.fftfreq(power.shape[0])[:, None]
    kc = np.fft.fftfreq(power.shape[1])[None, :]
    u = kc * math.cos(a) - kr * math.sin(a)
    w = np.sinc(n * u) / np.sinc(u)
    return math.sqrt(float(np.sum(power * w * w)))


class _Exposure:
    """素地の画素と露光の再利用。 / Cache the exposed background and its line noise."""

    def __init__(self, raw):
        self.raw = raw
        median = float(np.median(raw))
        self.half_scale = median > 0
        self.reference = median if self.half_scale else float(raw.max()) or 1.0
        self.image = self.expose(raw)
        self.saturated = np.count_nonzero(self.image >= 1)
        self.black = np.count_nonzero(self.image <= 1 / 255)
        self.power = _spectrum(self.image)
        self.line = {}

    def expose(self, raw):
        # 飽和画素は除算前に上限をかける。 / Clamp before division to avoid overflow.
        return np.minimum(raw, 2 * self.reference) / self.reference * 0.5

    def measure(self, raw, window, fill, area, angle, n):
        base = self.image[window]
        defect = self.expose(raw)
        d = defect - base
        key = (angle, n)
        if key not in self.line:
            self.line[key] = _line_sigma(self.power, angle, n)
        saturated = self.saturated + np.count_nonzero(defect >= 1) - np.count_nonzero(base >= 1)
        black = self.black + np.count_nonzero(defect <= 1 / 255) - np.count_nonzero(base <= 1 / 255)
        return _Signal(float(np.sqrt(np.sum(d * d) / area)), float(np.sum(d * fill) / np.sum(fill)),
                       saturated / self.image.size, black / self.image.size, self.line[key], n)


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


class _PlanGrid:
    """同じ画素格子・基準面で傷の有無を比較する。 / Compare plain and defect radiance on one grid and datum."""

    def __init__(self, bg, p, ss, lights, sp, cz, shadows):
        if bg.size * ss**2 > _illum.MAX_HEIGHT_ELEMENTS:
            raise ValueError("light_plan: supersampled height map is too large")
        h, self.zx, self.zy = _background(bg, p, ss)
        x, y = _grid(h.shape, p / ss)
        self.geometry = _from_slopes(x, y, h, self.zx, self.zy, cz)
        self.p, self.ss, self.lights, self.sp, self.cz = p, ss, lights, sp, cz
        self.shadow_pitch = p / ss if shadows else None
        self.plain = {}
        self.plain_fine = {}

    def exposure(self, name):
        if name not in self.plain:
            fine = _raster(self.geometry, self.lights[name], self.sp, self.shadow_pitch)
            self.plain_fine[name] = fine
            self.plain[name] = _Exposure(_downsample(fine, self.ss))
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
        fill = _downsample((dz < -0.1 * defect.depth).astype(float), ss)
        active = dz < 0
        select = active if self.shadow_pitch is None else np.s_[:]
        geom = _from_slopes(xf[select], yf[select], (zf + dz)[select], (self.zx[fine] + zx)[select],
                            (self.zy[fine] + zy)[select], self.cz)
        radius_px = 0.45 * defect.width / p
        length_px = defect.length / p
        area = radius_px * (2 * length_px + math.pi * radius_px)
        if not fill.any():
            raise ValueError("light_plan: the defect footprint has no detector samples")
        return _Patch(geom, fine, coarse, active, fill, area, max(1, round(length_px)))

    def samples(self, name, patch):
        self.exposure(name)
        values = _raster(patch.geometry, self.lights[name], self.sp, self.shadow_pitch)
        if self.shadow_pitch is None:
            fine = self.plain_fine[name][patch.fine].copy()
            # 溝の解析微分を使うので、差分のハローは不要。
            # Analytic groove slopes confine changes to the groove's support.
            fine[patch.active] = values
        else:
            fine = values
        return fine

    def image(self, name, patch):
        return _downsample(self.samples(name, patch), self.ss)

    def measure(self, name, patch, angle):
        raw = self.image(name, patch)
        signal = self.exposure(name).measure(raw, patch.coarse, patch.fill, patch.area, angle, patch.n)
        return signal, raw



def _ranks(scores):
    return sorted(scores, key=lambda name: (-scores[name], str(name)))


def _ties(a, b):
    return math.isclose(a, b, rel_tol=1e-12)


def _winner(scores, expected):
    ranks = _ranks(scores)
    first = ranks[0]
    wins = first == expected and not _ties(scores[first], scores[ranks[1]])
    return first, wins


def _variant(grid, defect, angles, by_angle, noise):
    # 候補の最悪角が暫定首位を下回れば、その候補の残りの角は不要。
    # Once one angle loses to the incumbent's minimum, the candidate cannot win.
    patches = {}
    best, best_score, tied = None, -math.inf, False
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
    return best, best_score, tied


def _size_trials(grid, defect, angles, fit_angles, by_angle, noise, best, shape):
    trials = []
    for label, dimensions in (("depth", (0, 1, 0)), ("width", (1, 0, 0)), ("length", (0, 0, 1)),
                              ("all", (1, 1, 1))):
        for factor in (0.9, 1.1):
            dw, dd, dl = (factor if change else 1.0 for change in dimensions)
            changed = _Groove(defect.width * dw, defect.depth * dd, defect.length * dl, defect.centre)
            case = f"{label} x{factor}"
            try:
                _check_footprint(changed, shape, grid.p, fit_angles)
            except ValueError as exc:
                trials.append({"case": case, "best": None, "holds": False, "reason": str(exc)})
                continue
            winner, score, tied = _variant(grid, changed, angles, by_angle, noise)
            trials.append({"case": case, "best": winner, "score": score, "holds": winner == best and not tied,
                           "tie": tied})
    return trials


def _pairs(grid, rows, data, angles, noise):
    out = []
    top = [row["light"] for row in rows[:4]]
    for i, a in enumerate(top):
        for b in top[i + 1:]:
            ea, eb = grid.exposure(a), grid.exposure(b)
            combined = _Exposure(ea.raw / ea.reference + eb.raw / eb.reference)
            separate, together = [], []
            for angle, (patch, inputs) in zip(angles, data):
                sa, ia = inputs[a]
                sb, ib = inputs[b]
                separate.append(max(sa.score(noise), sb.score(noise)))
                raw = ia / ea.reference + ib / eb.reference
                signal = combined.measure(raw, patch.coarse, patch.fill, patch.area, angle, patch.n)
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
        self.work = 0.0
        self.finest = fine.ss
        self.plain_pixels = {}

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
            yield part, _from_slopes(x, y, z, zx, zy, self.cz), bend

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

    def select(self, name, window, defect=None, angle=0.0, samples=None):
        """細分の要る画素とその隣。

        Return the detector pixels in the window that need a finer grid: those a
        narrow highlight can reach, those where one subpixel is so bright that
        the cut edge of a groove flank moves the pixel, and their neighbours.
        """
        from scipy.ndimage import binary_dilation

        rows, cols = (g.ravel() for g in np.mgrid[window])
        out = np.zeros(len(rows), dtype=bool)
        ss = self.fine.ss
        limit = self.width / 1.5
        # 中心の標本と曲がりの最大値で、反射が明らかに太い光源を省く。
        # Skip the emitters whose lobe is clearly wide, from the pixel centres and the largest curvature.
        bend_max = self.twist + (8 * defect.depth / (defect.width / 2) ** 2 if defect is not None else 0)
        emitters = set()
        for _, geometry, _ in self._blocks(rows, cols, 1, None, 0.0):
            for k, emitter in enumerate(self.fine.lights[name][0]):
                if k not in emitters:
                    _, rate = self._offsets(geometry, bend_max, emitter)
                    if 1.5 * np.max(rate) * self.p / ss > limit:
                        emitters.add(k)
        for part, geometry, bend in self._blocks(rows, cols, 4, defect, angle) if emitters else ():
            for emitter in self.fine.lights[name][0][sorted(emitters)]:
                offset, rate = self._offsets(geometry, bend, emitter)
                narrow = rate * self.p / ss > limit
                out[part] |= np.any(narrow & (offset <= rate * self.p / 4 + 3 * self.width), axis=(1, 2))
        out = out.reshape(window[0].stop - window[0].start, window[1].stop - window[1].start)
        if samples is not None:
            bright = samples > _BRIGHT_STEP * 2 * self.fine.exposure(name).reference * ss**2
            out |= bright.reshape(out.shape[0], ss, out.shape[1], ss).any(axis=(1, 3))
        return binary_dilation(out, np.ones((3, 3), dtype=bool)) if out.any() else out

    def render(self, name, rows, cols, ss, defect=None, angle=0.0):
        """選んだ画素の値と、山を捉えたか。 / Pixel values, and whether every highlight in reach was sampled."""
        light = self.fine.lights[name]
        values = np.empty(len(rows))
        reached = np.zeros(len(light[0]), dtype=bool)
        hits = np.zeros(len(light[0]))
        self.work += len(rows) * ss**2 * len(light[0])
        step = self.p / ss
        for part, geometry, bend in self._blocks(rows, cols, ss, defect, angle):
            values[part] = _raster(geometry, light, self.sp).mean(axis=(1, 2))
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
        cases = []
        for angle in angles:
            patches = self.fine.patch(defect, angle), self.coarse.patch(defect, angle)
            window = patches[0].coarse
            samples = self.fine.samples(name, patches[0])
            raws = _downsample(samples, self.fine.ss), self.coarse.image(name, patches[1])
            mask = self.select(name, window, defect, angle, samples) | plain_mask[window]
            cases.append((angle, patches[0], raws, mask))
        exposures = self.fine.exposure(name), self.coarse.exposure(name)

        def measure(pictures, raws):
            return np.array([exposure.measure(raw, patch.coarse, patch.fill, patch.area, angle, patch.n).score(noise)
                             for exposure, (angle, patch, _, _), raw in zip(pictures, cases, raws)])

        current = measure([exposures[0]] * len(cases), [case[2][0] for case in cases])
        count = np.count_nonzero(plain_mask) + sum(np.count_nonzero(case[3]) for case in cases)
        if not count:
            other = measure([exposures[1]] * len(cases), [case[2][1] for case in cases])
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
                    pictures.append(_Exposure(raw))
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


def _finer_lead(bg, grid, defect, angles, noise, ranks):
    """全候補を細かく計算し直して首位を確かめる。 / Recompute every candidate finely and test first place.

    Return the evidence, the refined scores by direction, the reasons and their entries for ``reasons``.
    """
    best = ranks[0]
    fine_ss = max(4, 2 * grid.ss)
    fine_ss += fine_ss % 2
    if bg.size * fine_ss**2 > _illum.MAX_HEIGHT_ELEMENTS:
        return None, None, ["the finer picture would exceed the supersampled height map limit"], [
            _reason("finer_check_too_large", "settled", supersample=grid.ss, points=int(bg.size * fine_ss**2),
                    limit=_illum.MAX_HEIGHT_ELEMENTS)]
    fine = _PlanGrid(bg, grid.p, fine_ss, grid.lights, grid.sp, grid.cz, grid.shadow_pitch is not None)
    highlights = _Highlights(bg, grid, fine)
    refined, low, high, narrow = {}, {}, {}, []
    for name in ranks:
        scores, error, bound, settled = highlights.scores(name, defect, angles, noise)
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
    reasons, entries = [], []
    if not holds:
        reasons.append("first place changes or ties in the finer picture")
        entries.append(_reason("light_order_finer", "settled", first=str(best)))
    rivals = [name for name in ranks[1:] if high[name] >= low[best]]
    undecided = [name for name in narrow if name == best or name in rivals]
    if undecided:
        reasons.append("the reflection is too narrow to decide for " + ", ".join(map(str, undecided)))
        entries.append(_reason("reflection_too_narrow", "settled", lights=", ".join(map(str, undecided))))
    elif rivals and holds:
        reasons.append("the finer lead does not exceed its estimated error over " + ", ".join(map(str, rivals)))
        entries.append(_reason("light_lead_unclear", "settled", first=str(best), lights=", ".join(map(str, rivals))))
    return evidence, refined, reasons, entries


def _settle(bg, grid, defect, angles, mids, fit_angles, signals, by_angle, noise, ranks, check_size):
    best = ranks[0]
    if len(ranks) < 2:
        return None, None, [], {}, ["only one candidate light"], [_reason("only_one_light", "settled")]
    runner = ranks[1]
    nominal = {name: min(by_angle[name]) for name in ranks}
    margin = nominal[best] - nominal[runner]
    if _ties(nominal[best], nominal[runner]):
        return margin, None, [], {}, ["the first two candidate scores tie"], [
            _reason("lights_tie", "settled", first=str(best), second=str(runner))]
    if not check_size:
        return margin, None, [], {}, ["the dimension checks were disabled (check_size=False)"], [
            _reason("checks_disabled", "settled")]

    reasons, entries = [], []
    evidence = {}
    doubled = {name: min(s.score(2 * noise) for s in signals[name]) for name in ranks}
    winner, holds = _winner(doubled, best)
    evidence["double_noise"] = {"best": winner, "holds": holds}
    if not holds:
        reasons.append("first place changes or ties with twice the camera noise")
        entries.append(_reason("light_order_noise", "settled", first=str(best), noise=float(noise)))

    angular = nominal.copy()
    if mids:
        for a in mids:
            patch = grid.patch(defect, a)
            for name in ranks:
                signal, _ = grid.measure(name, patch, a)
                angular[name] = min(angular[name], signal.score(noise))
        winner, holds = _winner(angular, best)
        evidence["interleaved_angles"] = {"best": winner, "holds": holds, "angles_deg": mids}
        if not holds:
            reasons.append("first place changes or ties with the interleaved groove directions")
            entries.append(_reason("light_order_direction", "settled", first=str(best)))

    error = None
    finer, refined, finer_reasons, finer_entries = _finer_lead(bg, grid, defect, angles + mids, noise, ranks)
    reasons.extend(finer_reasons)
    entries.extend(finer_entries)
    if finer is not None:
        evidence["finer_picture"] = finer
        # 最悪方向が動いても、各標本方向で最大の変化が最小値の変化を上から抑える。
        # The largest pixel refinement delta bounds the observed change in the minimum, even if its angle moves.
        error = sum(max(abs(s - t) for s, t in zip(refined[name], by_angle[name]))
                    + abs(angular[name] - nominal[name]) for name in (best, runner))
        if margin <= error:
            reasons.append("the lead does not exceed the estimated score error")
            entries.append(_reason("light_lead_below_error", "settled", first=str(best), second=str(runner),
                                   margin=float(margin), error=float(error)))

    by_rank = {name: by_angle[name] for name in ranks}
    sizes = _size_trials(grid, defect, angles, fit_angles, by_rank, noise, best, bg.shape)
    if any(not trial["holds"] for trial in sizes):
        reasons.append("first place changes, ties, or cannot be checked after a dimension changes by 10%")
        unchecked = sum("reason" in trial for trial in sizes)
        if unchecked:
            entries.append(_reason("size_check_impossible", "settled", count=unchecked, total=len(sizes)))
        changed = sum(not trial["holds"] for trial in sizes) - unchecked
        if changed:
            entries.append(_reason("light_order_size", "settled", first=str(best), count=changed, total=len(sizes)))
    if any(not grid.exposure(name).half_scale for name in ranks):
        reasons.append("a plain picture has zero median radiance, so half-scale exposure cannot be set")
        entries.append(_reason("part_mostly_dark", "settled", lights=", ".join(
            str(name) for name in ranks if not grid.exposure(name).half_scale)))
    return margin, error, sizes, evidence, reasons, entries


def _positive_integer(value, name):
    x = _illum._finite(value, name, positive=True)
    if not x.is_integer():
        raise ValueError(f"light_plan: {name} must be a positive integer")
    return int(x)


def light_plan(background_mm, pixel_mm, defect, candidates, *, surface="satin", camera_z_mm=300.0, noise=0.01,
               shadows=False, n_angles=12, pairs=True, check_size=True, supersample=3):
    """有限 V 溝のコントラストで照明を順位付けし、首位の安定性を確認する。

    時間の目安: 128 x 128 画素・照明 3 つで、傷の向きが分かっていれば 2〜3 秒、向きが不明(angle_deg=None)なら
    7〜22 秒(CPU 1 つ、光る面ほど長い)。先に小さい画素数で試すには 1 画素おきの高さと 2 倍の画素の大きさを渡し、
    順位だけでよければ確認を切る: ``light_plan(h[::2, ::2], 2 * pixel_mm, defect, lights, check_size=False,
    pairs=False)``。傷の幅は 2 画素以上要る。得点は画素の大きさで変わるので、決める時は元の画素数で計算し直す。

    Time: with 128 x 128 pixels and three lights, 2 to 3 s for a known groove direction and 7 to 22 s for an
    unknown one (angle_deg=None), on one CPU. Shiny surfaces take longest. To try a setup first, pass every
    second height with twice the pixel size and switch the checks off, as in the call above. The groove must
    stay at least 2 pixels wide. Scores depend on the pixel size, so decide with the original pixels.

    Rank sampled lights (name -> illumdesign light) on a square-pixel height
    map. The groove needs width_mm, depth_mm, length_mm and angle_deg, with
    optional center_mm (x, y). An unknown angle (None) uses the worst of
    n_angles groove directions over 180 degrees. A clipped footprint or
    width below two pixels is refused. Heights use the input median as a
    shared datum, with bilinear background interpolation and subpixel
    integration on a supersample by supersample grid.

    The score is the clipped detector image's defect-minus-plain RMS per
    groove area (the core deeper than a tenth of the maximum depth), divided
    by line-averaged background variation and camera noise in quadrature.
    Noise is a fraction of full scale. Exposure puts the plain median at half
    scale, or uses its peak if the median is zero. Scores describe the supplied
    height samples and the reflection model in height_render.

    Return the sorted table with worst-angle scores, signed mean contrast and
    fractions of saturated and black pixels. Pairs compare two pictures
    judged separately with one picture under both lights, also at the worst
    angle. The top name is best, with settled (also decided) and the reasons
    for an unsettled result. fullseye.explain_result(result) puts reasons into words.
    決まらない理由は reasons に入り、fullseye.explain_result(result) で文になる。
    A lead must survive finer rendering, dimension changes (width, depth,
    length and all three by +/-10%), double noise and interleaved directions
    for an unknown angle. Finer rendering repeats every candidate on a grid
    twice as fine. On shiny surfaces the pixels that a narrow or very bright highlight
    can reach are divided further, up to 96 x 96, until the score stays within
    about 1%. A highlight that stays too narrow leaves the result unsettled.
    Settled is a numerical check of this model, not a proof. The table keeps
    the scores at the requested supersample, and
    stability["finer_picture"] holds the refined ones. The lead (margin) and
    estimated error (score_error) are in score units. The error combines
    observed subpixel and angular changes for the two leaders. None marks an
    unavailable value. With check_size=False the call ranks lights without
    declaring a settled lead.

    shadows=True traces every ray through the whole height map and is much
    slower: 128 x 128 pixels with 6 lights (12 emitters) took over a minute
    where the plain call took 2 s, and 256 x 256 took over five minutes. Rank
    without shadows first. Narrow highlights are not refined with shadows, so such a
    result stays unsettled.
    """
    op = "light_plan"
    bg = _height(background_mm, op, "background_mm")
    p = _pitch(pixel_mm, op)
    if not isinstance(defect, dict):
        raise ValueError("light_plan: defect must be a dict with width_mm, depth_mm, length_mm and angle_deg")
    cut = _Groove(*(_illum._finite(defect.get(key), f"defect {key}", positive=True)
                    for key in ("width_mm", "depth_mm", "length_mm")), _centre(defect.get("center_mm", (0, 0))))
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
    _check_footprint(cut, bg.shape, p, fit_angles)
    if not isinstance(candidates, dict) or not candidates:
        raise ValueError("light_plan: candidates must be a dict of light names to lights")
    lights = {name: _light(light, op) for name, light in candidates.items()}
    nz = _illum._finite(noise, "noise", positive=True)
    ss = _positive_integer(supersample, "supersample")
    cz = _illum._finite(camera_z_mm, "camera_z_mm", positive=True)
    sp = _illum._surface_params(surface)
    bg = bg - np.median(bg)
    grid = _PlanGrid(bg, p, ss, lights, sp, cz, shadows)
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
    margin, error, sizes, evidence, reasons, entries = _settle(
        bg, grid, cut, angles, mids, fit_angles, signals, by_angle, nz, ranks, check_size)
    notes = list(_NOT_MODELLED)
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
            "settled_reasons": reasons, "reasons": entries, "margin": margin, "score_error": error, "stability": evidence,
            "size_check": sizes, "angles_deg": angles, "shadows": bool(shadows), "noise": nz, "notes": notes,
            "checked": [f"{len(rows)} lights, {len(angles)} angles, "
                        f"{surface if isinstance(surface, str) else 'surface given'}, "
                        f"camera {cz:.0f} mm above, noise {nz:.3g} of full scale"]}
