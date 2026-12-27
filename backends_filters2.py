"""Classical single-image image->image filters HALCON has but imgevolve did not
yet cover (registry cluster ``filters2``, name prefix ``f2_``).

Every operator here implements the GENUINE algorithm named by its HALCON operator
(the ``Op.halcon`` field is the real, previously-uncovered MVTec operator name):

  f2_shock            shock_filter        Osher-Rudin morphological shock filter
  f2_shock_diffuse    -                   diffuse/shock alternation (Alvarez-Mazorra)
  f2_gray_skeleton    gray_skeleton       thinning of a gray image (bright-region
                                          skeleton lifted back to gray values)
  f2_lut_trans        lut_trans           gray-value look-up-table transform
  f2_topographic      topographic_sketch  Haralick topographic primal sketch
                                          (peak/pit/ridge/ravine/saddle/flat/hillside
                                          from gradient + Hessian eigenvalue signs)
  f2_expand_domain    expand_domain_gray  grow the non-zero domain and fill the new
                                          border pixels from the nearest valid gray
  f2_symmetry         symmetry            local reflective symmetry of gray values
                                          along a row (low response = symmetric)
  f2_gauss_pyramid    gen_gauss_pyramid   one Gauss-pyramid level (down- then
                                          up-sampled back to the original HxW)
  f2_gray_inside      gray_inside         lowest gray value on any path to the border
                                          == grayscale hole-fill (reconstruction by
                                          erosion), a controls the fill depth
  f2_bit_slice        bit_slice           extract one bit-plane of the 8-bit image

Contract: ``fn(v, a, b)`` takes a 2-D float64 image in [0,1] plus two evolution
knobs a,b in [0,1] and returns a 2-D float64 image in [0,1]. Deterministic,
finite, and fail-soft (never raises on the canonical battery).
"""
from __future__ import annotations

import native_kernels
import numpy as np
import tilestat as _tilestat
from lazy_scipy import ndimage
from lazy_optional import lazy_attribute, lazy_module, module_available

# The skeleton operator family uses scikit-image when available.
# 骨格化 op の族は利用可能なら scikit-image を使う。
OPTIONAL_DEPENDENCIES = ("skimage",)

_HAS_SK = module_available("skimage")
_skmorph = lazy_module("skimage.morphology") if _HAS_SK else None

# scikit-image が無いときの骨格化は bit 一致の numpy 双子(numpy_twins.skeletonize)。
# 2026-10-25 まで ``f2_gray_skeleton`` は skimage 無しで**入力をそのまま返していた**(別の答え、例外なし)。
if _HAS_SK:
    _skeletonize = lazy_attribute("skimage.morphology", "skeletonize")
else:
    from numpy_twins import skeletonize as _skeletonize


# --------------------------------------------------------------------------- #
# small helpers                                                               #
# --------------------------------------------------------------------------- #
def _img(v):
    """Coerce input to a finite 2-D float64 image in [0,1] (fail-soft)."""
    x = np.asarray(v, np.float64)
    if x.ndim == 3:                       # accidental colour -> luma
        x = x.mean(axis=-1)
    elif x.ndim != 2:
        x = np.atleast_2d(x).astype(np.float64)
    x = np.nan_to_num(x, nan=0.0, posinf=1.0, neginf=0.0)
    return np.clip(x, 0.0, 1.0)


def _shift_cols(x, d):
    """result[:, j] = x[:, j - d] with the border replicated (edge-clamped)."""
    if d == 0:
        return x
    W = x.shape[1]
    if d > 0:
        d = min(d, W)
        pad = np.repeat(x[:, :1], d, axis=1)
        return np.concatenate([pad, x[:, :W - d]], axis=1)
    d = min(-d, W)
    pad = np.repeat(x[:, -1:], d, axis=1)
    return np.concatenate([x[:, d:], pad], axis=1)


def _fit(x, H, W):
    """Crop/pad x to exactly (H, W) (zoom can be off by one pixel)."""
    x = np.asarray(x, np.float64)
    h, w = x.shape[:2]
    if h < H:
        x = np.pad(x, ((0, H - h), (0, 0)), mode="edge")
    if w < W:
        x = np.pad(x, ((0, 0), (0, W - w)), mode="edge")
    return x[:H, :W]


# --------------------------------------------------------------------------- #
# operators (module-level so tests can call them directly)                    #
# --------------------------------------------------------------------------- #
def f2_shock(v, a, b):
    """Osher-Rudin shock filter: I_t = -sign(Lap I)*|grad I|, morphological form.

    Each step dilates where the Laplacian is negative (bright/convex side of an
    edge) and erodes where it is positive (dark/concave side); the two flows
    collide at the zero-crossing, forming a shock that sharpens blurred edges.
    ``a`` sets the number of iterations; ``b`` is ignored.
    """
    x = _img(v)
    if x.size < 4:
        return x
    if x.ndim == 2:
        found = native_kernels.try_lists("shock", [x], [*x.shape, float(a)], x.shape)
        if found is not None:
            return found
    steps = 1 + int(round(float(a) * 9))          # 1..10
    for _ in range(steps):
        lap = ndimage.laplace(x)
        dil = ndimage.grey_dilation(x, size=3, mode="nearest")
        ero = ndimage.grey_erosion(x, size=3, mode="nearest")
        x = np.where(lap < 0, dil, np.where(lap > 0, ero, x))
    return np.clip(x, 0.0, 1.0)


def f2_shock_diffuse(v, a, b):
    """Regularised shock filter: diffuse, then shock, repeated (Alvarez-Mazorra).

    ``f2_shock`` is the pure Osher-Rudin shock — *contraction only*. It takes the
    sign of the Laplacian of the raw image, so every noise bump is a zero crossing
    and becomes its own shock: on a blurred edge with sigma 0.02 noise it raises
    the flat-area noise from 0.020 to 0.050 (**2.5x**) and pushes the edge step to
    0.539 — **past the true step of 0.500**, which is the noise being promoted to
    structure rather than the edge being recovered.

    The remedy is to alternate the two flows: **expand** (a Gaussian diffusion)
    and **contract** (the shock), taking both the sign *and* the dilation/erosion
    from the smoothed copy, so the contraction can only act on structure the
    diffusion left standing.

    ``a`` sets the number of diffuse/shock pairs (1..10); ``b`` sets the diffusion
    width sigma (0.4..2.0) and is **the trade-off knob**. Measured on that same
    blurred noisy edge (input: step 0.112, flat noise 0.0201):

        b = 0.00 (sigma 0.40)   step 0.407   noise 0.0245  (x1.2)
        b = 0.10 (sigma 0.56)   step 0.272   noise 0.0091  (x0.45 - noise falls)
        b = 0.25 (sigma 0.80)   step 0.218   noise 0.0054
        b = 0.50 (sigma 1.20)   step 0.187   noise 0.0032
        b = 1.00 (sigma 2.00)   step 0.099   noise 0.0016

    So ``b`` near 0 keeps most of the sharpening with almost none of the noise
    amplification; from ``b`` about 0.1 upward the filter **removes** noise while
    still more than doubling the input's edge step.

    **Applicability.** (1) It sharpens what is already there — it cannot recover
    detail the blur destroyed, and the step never reaches the true 0.500 here.
    (2) Every iteration is a morphological max/min, so thin bright lines thicken
    and thin dark lines are eaten; count the iterations you can afford.
    (3) With ``b`` large the diffusion dominates and the result approaches a plain
    Gaussian blur — check that the step is still above the input's.
    """
    x = _img(v)
    if x.size < 4:
        return x
    steps = 1 + int(round(float(np.clip(a, 0.0, 1.0)) * 9))          # 1..10
    sigma = 0.4 + 1.6 * float(np.clip(b, 0.0, 1.0))                  # 0.4..2.0
    for _ in range(steps):
        # 拡散(広げる)—— 判定も膨張/収縮も**ぼかした像**の上で行う。生の像に
        # 当てると、雑音の凹凸がそのまま衝撃になる(素の f2_shock がそれ)。
        s = ndimage.gaussian_filter(x, sigma)
        lap = ndimage.laplace(s)
        dil = ndimage.grey_dilation(s, size=3, mode="nearest")
        ero = ndimage.grey_erosion(s, size=3, mode="nearest")
        # 収縮(締める)
        x = np.where(lap < 0, dil, np.where(lap > 0, ero, x))
        # 次の周回へ渡す前に軽く広げる —— これで「拡散と収縮の反復」になる
        x = ndimage.gaussian_filter(x, 0.5 * sigma)
    return np.clip(x, 0.0, 1.0)


def f2_gray_skeleton(v, a, b):
    """Thinning of a gray-value image: skeletonise the bright region (threshold
    set by ``a``) and lift the 1-px medial ridge back to the original gray
    values. ``b`` is ignored."""
    x = _img(v)
    thr = 0.15 + 0.60 * float(a)                  # bright-region threshold
    mask = x > thr
    if not mask.any():
        return np.zeros_like(x)
    sk = _skeletonize(mask)
    return np.clip(x * sk.astype(np.float64), 0.0, 1.0)


def f2_lut_trans(v, a, b):
    """Transform the image through a monotone (gamma-free) gray-value look-up
    table. The 256-entry table is a contrast sigmoid whose gain is set by ``a``
    and pivot by ``b``, endpoint-normalised to span [0,1]; the image is then a
    genuine table lookup on its 8-bit-quantised value."""
    x = _img(v)
    gain = 1.0 + 12.0 * float(a)
    pivot = 0.15 + 0.70 * float(b)
    t = np.linspace(0.0, 1.0, 256)
    raw = 1.0 / (1.0 + np.exp(-gain * (t - pivot)))
    lo, hi = float(raw[0]), float(raw[-1])
    lut = (raw - lo) / (hi - lo) if (hi - lo) > 1e-9 else t   # monotone, spans [0,1]
    idx = np.clip(np.round(x * 255.0), 0, 255).astype(np.intp)
    return np.clip(lut[idx], 0.0, 1.0)


def f2_topographic(v, a, b):
    """Haralick topographic primal sketch: classify every pixel from its gradient
    magnitude and the two Hessian eigenvalue signs into peak / pit / ridge /
    ravine / saddle / flat / hillside and emit the class as a gray code.

    ``a`` sets the derivative smoothing scale; ``b`` sets the "flat gradient"
    tolerance. Codes: flat=0.0, pit=0.14, ravine=0.30, saddle=0.45,
    hillside=0.55, ridge=0.75, peak=1.0.
    """
    x = _img(v)
    if x.size < 4 or min(x.shape) < 2:
        # np.gradient needs >= 2 samples per axis; a 1xN / Nx1 strip has no
        # Hessian, so every pixel is the "flat" class (0.0).  Raising here made
        # the fail-soft wrapper return the INPUT as a sketch (2026-09-02 review).
        return np.zeros_like(x)
    sigma = 0.6 + 2.5 * float(a)
    xs = ndimage.gaussian_filter(x, sigma)
    gy, gx = np.gradient(xs)
    gmag = np.hypot(gx, gy)
    # np.gradient(arr) -> [d/d(axis0=row=y), d/d(axis1=col=x)], so the SECOND unpacked
    # element is the d/dx component. hyx must be d/dx(gy) (the cross term), not d/dy(gy).
    hyy, hyx = np.gradient(gy)      # hyy = d/dy(gy) = d2/dy2, hyx = d/dx(gy) = d2/dxdy
    hxy, hxx = np.gradient(gx)      # hxy = d/dy(gx) = d2/dydx, hxx = d/dx(gx) = d2/dx2
    off = 0.5 * (hxy + hyx)         # symmetric off-diagonal (avg of the two mixed-partial estimates)
    tr = hxx + hyy
    disc = np.sqrt(np.maximum(tr * tr / 4.0 - (hxx * hyy - off * off), 0.0))
    l1 = tr / 2.0 + disc            # larger eigenvalue
    l2 = tr / 2.0 - disc            # smaller eigenvalue
    gt = (0.02 + 0.08 * float(b)) * (_tilestat.amax(gmag) + 1e-12)
    emax = _tilestat.amax(np.maximum(np.abs(l1), np.abs(l2))) + 1e-12
    et = 0.05 * emax
    flat_g = gmag < gt
    code = np.full(x.shape, 0.55)                       # hillside default
    # non-flat-gradient ridges/ravines
    code[(~flat_g) & (l2 < -et)] = 0.75                 # ridge
    code[(~flat_g) & (l1 > et)] = 0.30                  # ravine
    # flat-gradient (critical) points
    code[flat_g & (np.abs(l1) <= et) & (np.abs(l2) <= et)] = 0.0   # flat
    code[flat_g & (l1 > et) & (l2 < -et)] = 0.45        # saddle
    code[flat_g & (l1 < -et) & (l2 < -et)] = 1.0        # peak
    code[flat_g & (l1 > et) & (l2 > et)] = 0.14         # pit
    # degenerate critical lines (2026-08-30 review): the crest of a straight ridge is
    # translation-invariant, so gmag == 0 there with only ONE significant eigenvalue —
    # Haralick classes it ridge/ravine, but no flat-case matched and it fell through
    # to the hillside default.
    code[flat_g & (np.abs(l1) <= et) & (l2 < -et)] = 0.75   # ridge crest
    code[flat_g & (np.abs(l2) <= et) & (l1 > et)] = 0.30    # ravine trough
    return np.clip(code, 0.0, 1.0)


def f2_expand_domain(v, a, b):
    """Expand the domain of the image (the non-zero region) outward by a margin
    and set the new pixels to the nearest existing gray value. ``a`` sets the
    margin width (1..7 px); ``b`` is ignored."""
    x = _img(v)
    width = 1 + int(round(float(a) * 6))          # 1..7
    valid = x > 0.0
    if not valid.any() or valid.all():
        return x
    dist, (iy, ix) = ndimage.distance_transform_edt(~valid, return_indices=True)
    out = x.copy()
    grow = (~valid) & (dist <= width)
    out[grow] = x[iy[grow], ix[grow]]
    return np.clip(out, 0.0, 1.0)


def f2_symmetry(v, a, b):
    """Local reflective symmetry of gray values along a row. For each pixel the
    weighted asymmetry sum_d (1/d)|I(i,j-d) - I(i,j+d)| over d=1..r is measured;
    a low response means the neighbourhood is left-right symmetric about that
    column. ``a`` sets the radius r (1..6); ``b`` is ignored. Output is the
    asymmetry response normalised to [0,1]."""
    x = _img(v)
    r = 1 + int(round(float(a) * 5))              # 1..6
    asym = np.zeros_like(x)
    wsum = 0.0
    for d in range(1, r + 1):
        w = 1.0 / d
        asym += w * np.abs(_shift_cols(x, d) - _shift_cols(x, -d))
        wsum += w
    if wsum > 0:
        asym /= wsum
    m = _tilestat.amax(asym)
    return np.clip(asym / m, 0.0, 1.0) if m > 1e-8 else np.zeros_like(x)


def f2_gauss_pyramid(v, a, b):
    """Return one level of the image's Gauss pyramid, down-sampled by 2 ``level``
    times (blur + decimate) and then up-sampled back to the original HxW so the
    result is a band-limited (low-pass) version at reduced resolution. ``a``
    selects the level (1..4); ``b`` is ignored."""
    x = _img(v)
    H, W = x.shape
    level = 1 + int(round(float(a) * 3))          # 1..4
    cur = x
    done = 0
    for _ in range(level):
        cur = ndimage.gaussian_filter(cur, 1.0)
        cur = cur[::2, ::2]
        done += 1
        if min(cur.shape) < 2:
            break
    # Up-sample by the SAME geometry the decimation used: ``cur[i]`` sits at
    # original pixel ``i * 2**done``, so original pixel p is read at ``p / 2**done``.
    # ``ndimage.zoom(cur, H/h)`` aligns the two CORNERS instead (pixel h-1 -> H-1),
    # a stretch of (H-1)/(h-1) != 2 that slid content by up to ~1 px towards the
    # far edge (measured 0.19/0.52/0.85 px at rows 8/24/40 of a 48² image).
    scale = float(2 ** done)
    yy, xx = np.mgrid[0:H, 0:W]
    up = ndimage.map_coordinates(
        cur, [yy.ravel() / scale, xx.ravel() / scale], order=1, mode="nearest",
    ).reshape(H, W)
    return np.clip(up, 0.0, 1.0)


def f2_gray_inside(v, a, b):
    """Grayscale hole-fill: for each pixel, the lowest gray value attainable on
    any path to the image border == morphological reconstruction of the image by
    erosion from a border-anchored marker. Dark basins enclosed by brighter walls
    are raised toward the wall height; regions connected to the border stay dark.
    ``a`` sets the maximum fill depth ``h = 0.02 + 0.98*a``; ``b`` is ignored."""
    x = _img(v)
    if x.size < 4:
        return x
    # 2026-10-25 まで skimage 無しでは入力をそのまま返していた(穴埋めをしていないのに例外なし)。
    # ``reconstruction`` は Cython の優先度キューで bit 一致の numpy 版が無いので fail-closed。
    from backend_safe import require_dependency
    require_dependency(_HAS_SK, "skimage", "grayscale reconstruction = skimage.morphology.reconstruction")
    h = 0.02 + 0.98 * float(a)
    marker = np.minimum(x + h, 1.0)
    marker[0, :] = x[0, :]
    marker[-1, :] = x[-1, :]
    marker[:, 0] = x[:, 0]
    marker[:, -1] = x[:, -1]
    marker = np.maximum(marker, x)                # reconstruction needs seed >= mask
    rec = _skmorph.reconstruction(marker, x, method="erosion")
    return np.clip(rec, 0.0, 1.0)


def f2_bit_slice(v, a, b):
    """Extract one bit-plane after 8-bit quantisation. Normalised ``a`` in 0..1
    selects plane ``round(7*a)`` (0 = LSB, 1 = MSB); ``b`` is ignored. Returns {0,1}."""
    x = _img(v)
    q = np.clip(np.round(x * 255.0), 0, 255).astype(np.uint8)
    plane = int(round(float(a) * 7))              # 0..7
    return ((q >> plane) & 1).astype(np.float64)


# --------------------------------------------------------------------------- #
# registry hook                                                               #
# --------------------------------------------------------------------------- #
def _finish_clip01(out, v):
    arr = np.asarray(out, np.float64)
    arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=0.0)
    return np.clip(arr, 0.0, 1.0)


def _safe(fn):
    """Wrap so an op never raises on odd input; degrade to a clipped copy.

    Delegates to the shared, RECORDING guard (backend_safe.guard) with this
    backend's own post-processing kept bit-identical: failure -> ``_img(v)``,
    success -> nan_to_num + clip to [0,1].
    """
    from backend_safe import guard
    return guard(fn, "image", on_fail=_img, finish=_finish_clip01)


def build(Op, IMAGE, REGION, FEATURE, CONTOUR, norm, binm):
    defs = [
        ("f2_shock", "edges", "shock_filter", f2_shock),
        ("f2_shock_diffuse", "edges", None, f2_shock_diffuse),
        ("f2_gray_skeleton", "morphology", "gray_skeleton", f2_gray_skeleton),
        ("f2_lut_trans", "gray", "lut_trans", f2_lut_trans),
        ("f2_topographic", "edges", "topographic_sketch", f2_topographic),
        ("f2_expand_domain", "gray", "expand_domain_gray", f2_expand_domain),
        ("f2_symmetry", "texture", "symmetry", f2_symmetry),
        ("f2_gauss_pyramid", "smoothing", "gen_gauss_pyramid", f2_gauss_pyramid),
        ("f2_gray_inside", "morphology", "gray_inside", f2_gray_inside),
        ("f2_bit_slice", "gray", "bit_slice", f2_bit_slice),
    ]
    return [Op(name, cat, hal, IMAGE, IMAGE, _safe(fn)) for (name, cat, hal, fn) in defs]
