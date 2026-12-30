"""3-D volume image-analysis operators (numpy + scipy.ndimage; skimage optional).

The *analysis* side of the ``volume`` data kind. :mod:`volio` widened Fullseye's ingest
to the volumetric world (DICOM / NIfTI / NRRD / MetaImage), turning each study into
the plain ``(D, H, W)`` float64 array the ``vol_*`` ops in :mod:`ops` already speak.
Those built-in ops cover *filtering* (gaussian / median / erode / dilate),
thresholding, projection (MIP / slice) and a blob count — but the only
*segmentation* primitive was a global threshold. This module makes a CT / MRI /
industrial-laminography volume genuinely **analysable**: vessel / tube enhancement,
a spacing-aware Euclidean distance transform, 3-D connected components with a
selectable 6/18/26 neighbourhood, quantitative per-region shape descriptors, a 3-D
gradient, peak detection, and (optionally) a marker watershed.

HALCON has **no voxel image type at all** — its operators act on 2-D images and XLD
contours. Everything here is therefore native ground the evolvable 2-D operator set
cannot reach, and it is deliberately kept *out* of the evolution op registry
(:mod:`ops`): these are plain module functions surfaced through the ``fullseye``
facade (exactly like :mod:`stereo` / :mod:`terrain` / :mod:`pointcloud`), so the
numpy core and the evolutionary search stay untouched.

Frame convention (shared with :mod:`volio`): a volume is a ``(D, H, W)`` float64
array indexed ``[z, y, x]``; ``spacing`` is ``(sz, sy, sx)`` in millimetres, lined
up with those axes, exactly as :class:`volio.VolumeMeta` reports it (a
``VolumeMeta`` may itself be passed wherever ``spacing`` is accepted).

**Registry op vs. raw projection — ``vol_mip`` is normalised (display only).**
The registry op ``ops.RT["vol_mip"]`` returns ``_norm(vol.max(axis=0))``, i.e. the
maximum-intensity projection **rescaled into [0, 1]** so it can be shown as an
image. That rescale changes the denominator, so it must never be used as the
reference for a *ratio*. Measured on the bundled skeleton CT
(``studio_assets/sample_3d/skeleton_ct.npy``, shape (20, 97, 28), raw values up to
1.2264): the cumulative MIP ``run = np.maximum.reduce(vol)`` is by construction
identical to the full projection, yet ``run.sum() / vol_mip(vol).sum()`` measures
**122.6 %** — a "reach" above 100 % that no accumulation can produce. Against the
raw projection it is exactly 100.0 %. **Measure ratios against**
``vol.max(axis=0)``; use ``vol_mip`` only for what you display. (This is a use
mismatch, not a bug in the op — normalising is what a display projection should
do.)

Provenance (public papers, cited per function):

  * **Frangi** vesselness — A. F. Frangi, W. J. Niessen, K. L. Vincken, M. A.
    Viergever, "Multiscale vessel enhancement filtering", MICCAI 1998, LNCS 1496,
    130-137.
  * **Sato** tubeness — Y. Sato *et al.*, "Three-dimensional multi-scale line
    filter for segmentation and visualization of curvilinear structures in medical
    images", Medical Image Analysis 2(2):143-168, 1998.
  * **Exact Euclidean distance transform** — P. F. Felzenszwalb & D. P.
    Huttenlocher, "Distance Transforms of Sampled Functions", Theory of Computing
    8(19):415-428, 2012 (the algorithm behind ``scipy.ndimage.distance_transform_edt``).
  * **Wadell sphericity** — H. Wadell, "Volume, Shape, and Roundness of Quartz
    Particles", J. Geology 43(3):250-280, 1935.
  * The symmetric-3x3 eigenvalue closed form is the standard trigonometric
    (Cardano) solution used by most vesselness implementations.

Honest limitations (nothing here claims more than a real test in
``tests/test_volops.py`` proves):

  * **Frangi / Sato are scale-dependent.** A tubular structure is enhanced only
    when some ``scale`` in the set is comparable to its radius (the Hessian is
    built from a Gaussian of standard deviation ``sigma = scale`` and
    gamma-normalised by ``sigma**2``). Pick ``scales`` to bracket the *radii* of
    the features you want, in voxels — too small and a thick vessel reads as a
    slab, too large and a thin one is smoothed away. Neither is a substitute for
    the other: Frangi suppresses plate- and blob-like structure explicitly; Sato
    is the simpler two-eigenvalue line measure.
  * **Eigenvalue sign convention.** With eigenvalues ordered by magnitude
    ``|l1| <= |l2| <= |l3|``, a *bright* tube on a dark background has
    ``l2, l3 < 0`` (the default, ``black_ridges=False``); a *dark* tube on a
    bright background has ``l2, l3 > 0`` (``black_ridges=True``). Passing the
    wrong polarity yields an all-zero response, not a wrong-but-plausible one.
  * **Surface area / sphericity from a voxel grid are discretisation-sensitive
    and approximate.** Counting exposed voxel faces *overestimates* a curved
    surface by up to the staircase factor (~1.5x for a sphere), which drives the
    reported sphericity below 1; the optional marching-cubes surface (``skimage``)
    is markedly closer to the truth. Both are approximations — treat sphericity as
    a shape *index*, not a certified measurement.
  * **Memory.** The Hessian eigenvalue ops (Frangi / Sato / blobness) build a
    handful of full-volume temporaries and are capped at ``MAX_EIGEN_VOXELS``
    (~256**3). A full 512**3 CT is refused: take a region of interest or
    downsample first (3-D Frangi at that size costs several GB in *any*
    implementation).
  * A "binary" input (distance transform / labelling) that is not already ``{0,
    1}`` is thresholded at ``> 0.5`` — the same convention as ``ops.vol_count`` /
    ``ops.vol_threshold`` — rather than being rejected. This is documented, not
    silent.

Fail-closed on untrusted input: every entry point requires a 3-D ``(D, H, W)``
array, coerces to float64, rejects NaN / Inf where it would corrupt the result,
and caps the voxel count *before* any heavy allocation. A malformed input raises
``ValueError`` naming the problem.
"""
from __future__ import annotations

import numpy as np
from lazy_scipy import ndimage

import arrayguard as _arrayguard
from backend_safe import require_finite, require_int_param, require_positive_finite

__all__ = [
    "vol_frangi", "vol_sato", "vol_hessian_blobness",
    # 形態計測(ステレオロジー)—— HALCON はボクセル型を持たないので全部こちら側
    "vol_local_std", "vol_local_thickness", "vol_euler_number",
    "vol_granulometry", "vol_orientation_coherence",
    "vol_distance_transform", "vol_nearest_seed_vector", "vol_nearest_label", "vol_label", "vol_region_props",
    "vol_gradient_magnitude", "vol_local_maxima", "vol_watershed",
    "volume_downsample",
    "vol_reduce_domain", "vol_bounding_box", "vol_crop_domain", "vol_uncrop",
    "vol_boundary", "vol_boundary_points", "vol_tiled_map",
    "VOLOPS", "MAX_VOXELS", "MAX_EIGEN_VOXELS",
]

#: The public 3-D analysis operators, by name (introspection / facade wiring).
VOLOPS = [
    "vol_frangi", "vol_sato", "vol_hessian_blobness",
    "vol_distance_transform", "vol_label", "vol_region_props",
    "vol_gradient_magnitude", "vol_local_maxima", "vol_watershed",
    "volume_downsample",
    "vol_reduce_domain", "vol_bounding_box", "vol_crop_domain", "vol_uncrop",
    "vol_boundary", "vol_boundary_points", "vol_tiled_map",
]

#: Refuse a volume larger than this for the *cheap* N-D ops (label / EDT /
#: gradient / region-props / peaks). ~134 M voxels = 1 GiB as float64.
MAX_VOXELS = 1 << 27
#: Refuse a volume larger than this for the Hessian-eigenvalue ops (Frangi / Sato
#: / blobness), which allocate several full-volume temporaries. ~16.7 M voxels
#: (~256**3). A larger volume must be cropped to an ROI or downsampled first.
MAX_EIGEN_VOXELS = 1 << 24
# --------------------------------------------------------------------------- #
# fail-closed input helpers                                                    #
# --------------------------------------------------------------------------- #
def _require_volume(vol, name: str = "vol", check_finite: bool = True, *,
                    cap: int | None = None, op: str = "volops",
                    cap_name: str = "MAX_VOXELS") -> np.ndarray:
    """Coerce to a contiguous ``(D, H, W)`` float64 array or raise ``ValueError``.

    Rejects anything that is not exactly 3-D, and (by default) any NaN / Inf —
    a poisoned voxel would propagate through every derivative and corrupt the
    whole downstream result silently."""
    if cap is None:
        cap = MAX_VOXELS
    if np.iscomplexobj(vol):
        raise ValueError("%s must be real-valued" % name)
    if check_finite:
        try:
            require_finite(vol, name)
        except ValueError as exc:
            raise ValueError("%s contains non-finite values" % name) from exc
    raw_shape = _arrayguard.precheck_shape_and_elements(
        vol, name, "%s (volops.%s)" % (op, cap_name), cap, expected_ndim=3,
        advice=_arrayguard.VOLUME_CAP_ADVICE)
    v = np.ascontiguousarray(vol, dtype=np.float64)
    if raw_shape is None:
        _arrayguard.precheck_shape_and_elements(
            v, name, "%s (volops.%s)" % (op, cap_name), cap, expected_ndim=3,
            advice=_arrayguard.VOLUME_CAP_ADVICE)
    if v.ndim != 3:
        raise ValueError("%s must be a 3-D (D, H, W) volume, got a %d-D array of shape %r"
                         % (name, v.ndim, tuple(np.shape(vol))))
    if check_finite and not np.isfinite(v).all():
        n = int((~np.isfinite(v)).sum())
        raise ValueError("%s has %d non-finite voxel(s) (NaN/Inf) — refusing "
                         "(the 3-D operators would propagate them)" % (name, n))
    return v


def _check_voxels(v: np.ndarray, cap: int, op: str, cap_name: str) -> None:
    if v.size > cap:
        raise ValueError("%s: a %d-voxel volume (shape %r) exceeds the %d cap "
                         "(volops.%s) — crop to an ROI or downsample first"
                         % (op, v.size, v.shape, cap, cap_name))


def _check_int64_label_range(a: np.ndarray, op: str, name: str) -> None:
    """Reject label values that would change when converted to ``int64``."""
    if not a.size:
        return
    limit = 2.0 ** 63
    if a.dtype.kind == "u":
        mx = int(a.max())
        if mx > np.iinfo(np.int64).max:
            raise ValueError(f"{op}: {name} labels are outside the int64 range (max={mx})")
    elif a.dtype.kind == "f":
        mn = float(a.min())
        mx = float(a.max())
        if mn < -limit or mx >= limit:
            raise ValueError(
                f"{op}: {name} labels are outside the int64 range "
                f"(min={mn:g}, max={mx:g})")


def _as_binary(vol, name: str = "vol_binary") -> np.ndarray:
    """A 3-D mask as a bool array. A non-``{0, 1}`` volume is thresholded at
    ``> 0.5`` (documented convention, matching ``ops.vol_count``)."""
    v = _require_volume(vol, name)
    return v > 0.5


def _spacing_tuple(spacing, name: str = "spacing"):
    """Normalise a spacing argument to ``(sz, sy, sx)`` floats, or ``None``.

    Accepts a 3-tuple *or* a :class:`volio.VolumeMeta` (whose ``spacing_mm`` is
    already ``(sz, sy, sx)``)."""
    if spacing is None:
        return None
    if hasattr(spacing, "spacing_mm"):
        spacing = spacing.spacing_mm
    try:
        sp = tuple(float(s) for s in spacing)
    except (TypeError, ValueError):
        raise ValueError("%s must be a length-3 (sz, sy, sx) sequence or a "
                         "VolumeMeta, got %r" % (name, spacing)) from None
    if len(sp) != 3 or any(not np.isfinite(s) or s <= 0.0 for s in sp):
        raise ValueError("%s must be 3 positive finite values (sz, sy, sx), got %r"
                         % (name, sp))
    return sp


def _norm01(x: np.ndarray) -> np.ndarray:
    """Scale a non-negative response to ``[0, 1]`` (all-zero stays all-zero)."""
    m = float(x.max()) if x.size else 0.0
    if m <= 0.0:
        return np.zeros_like(x)
    return x / m


def _structure_floor(v: np.ndarray) -> float:
    """An absolute Hessian-strength threshold below which a volume is treated as
    structureless. A flat / constant volume yields only floating-point dust
    (~1e-16) in its second derivatives; normalising that to ``[0, 1]`` would
    manufacture a spurious full-range vesselness. This floor (scaled to the
    volume's own intensity range) sits far above the dust and far below any real
    ridge, so the enhancement filters honestly return zeros on a flat volume."""
    scale = float(v.max() - v.min())
    return 1e-8 * (scale if scale > 0.0 else 1.0)


# --------------------------------------------------------------------------- #
# Hessian + symmetric-3x3 eigenvalues (shared by Frangi / Sato / blobness)     #
# --------------------------------------------------------------------------- #
def _hessian_components(vol: np.ndarray, sigma: float):
    """The six independent entries of the gamma-normalised Hessian at ``sigma``.

    Second derivatives of the Gaussian-smoothed volume via
    ``scipy.ndimage.gaussian_filter`` (``order`` selects the derivative per axis,
    axis 0=z, 1=y, 2=x), scaled by ``sigma**2`` for scale invariance (Lindeberg's
    gamma-normalisation with gamma=1). Returns ``(a, b, c, d, e, f)`` = the
    ``(zz, yy, xx, zy, zx, yx)`` entries of the symmetric matrix
    ``[[a, d, e], [d, b, f], [e, f, c]]``.

    The volume is demeaned first. The Hessian is a second-order (DC-invariant)
    operator analytically, but the *truncated* discrete Gaussian second-derivative
    kernel does not sum to exactly zero, so a constant input leaks a small
    intensity-proportional residual; demeaning makes a globally-constant volume
    exactly zero and removes that artefact without touching real structure."""
    vol = vol - float(vol.mean())
    s = float(sigma)
    g = s * s
    hzz = ndimage.gaussian_filter(vol, s, order=(2, 0, 0)) * g
    hyy = ndimage.gaussian_filter(vol, s, order=(0, 2, 0)) * g
    hxx = ndimage.gaussian_filter(vol, s, order=(0, 0, 2)) * g
    hzy = ndimage.gaussian_filter(vol, s, order=(1, 1, 0)) * g
    hzx = ndimage.gaussian_filter(vol, s, order=(1, 0, 1)) * g
    hyx = ndimage.gaussian_filter(vol, s, order=(0, 1, 1)) * g
    return hzz, hyy, hxx, hzy, hzx, hyx


def _eigvalsh_sym3(a, b, c, d, e, f):
    """Eigenvalues of a field of symmetric 3x3 matrices, in **algebraic** order
    ``e1 >= e2 >= e3`` (element-wise).

    Closed-form trigonometric (Cardano) solution — avoids materialising an
    ``(N, 3, 3)`` stack, so peak memory stays O(N). ``a, b, c`` are the diagonal
    and ``d, e, f`` the off-diagonals ``(M01, M02, M12)``."""
    q = (a + b + c) / 3.0
    p1 = d * d + e * e + f * f
    aq, bq, cq = a - q, b - q, c - q
    p2 = aq * aq + bq * bq + cq * cq + 2.0 * p1
    p = np.sqrt(p2 / 6.0)
    det = aq * bq * cq - aq * f * f - bq * e * e - cq * d * d + 2.0 * d * e * f
    with np.errstate(divide="ignore", invalid="ignore"):
        r = det / (2.0 * p ** 3)
    r = np.clip(np.nan_to_num(r, nan=0.0, posinf=1.0, neginf=-1.0), -1.0, 1.0)
    phi = np.arccos(r) / 3.0
    e1 = q + 2.0 * p * np.cos(phi)
    e3 = q + 2.0 * p * np.cos(phi + 2.0 * np.pi / 3.0)
    e2 = 3.0 * q - e1 - e3               # trace = e1 + e2 + e3
    flat = p > 0.0                       # p == 0  =>  matrix is q*I (all equal)
    e1 = np.where(flat, e1, q)
    e2 = np.where(flat, e2, q)
    e3 = np.where(flat, e3, q)
    return e1, e2, e3


def _abs_sorted_eigs(e1, e2, e3):
    """Order eigenvalues by magnitude: ``|l1| <= |l2| <= |l3|``.

    Equal magnitudes retain argument order (``e1`` before ``e2`` before ``e3``).
    Non-finite magnitudes sort last; infinities retain argument order and NaNs
    follow infinities. This stable three-item network avoids general sorting.
    """
    a, b, c = np.asarray(e1), np.asarray(e2), np.asarray(e3)

    def after(x, y):
        ax, ay = np.abs(x), np.abs(y)
        return np.isnan(ax) | ((~np.isnan(ay)) & (ax > ay))

    swap = after(a, b)
    a, b = np.where(swap, b, a), np.where(swap, a, b)
    swap = after(b, c)
    b, c = np.where(swap, c, b), np.where(swap, b, c)
    swap = after(a, b)
    a, b = np.where(swap, b, a), np.where(swap, a, b)
    return a, b, c


def _iter_scales(scales, name="scales"):
    try:
        sc = [float(s) for s in np.atleast_1d(scales)]
    except (TypeError, ValueError):
        raise ValueError("%s must be a sequence of positive scale(s), got %r"
                         % (name, scales)) from None
    if not sc or any(not np.isfinite(s) or s <= 0.0 for s in sc):
        raise ValueError("%s must be positive finite value(s), got %r" % (name, scales))
    return sc


# --------------------------------------------------------------------------- #
# vesselness / tubeness / blobness                                            #
# --------------------------------------------------------------------------- #
def vol_frangi(vol, scales=(1, 2, 3), alpha=0.5, beta=0.5, c=None,
               black_ridges=False):
    """3-D Frangi vesselness — multiscale tubular-structure enhancement.

    For every ``sigma`` in *scales* the gamma-normalised Hessian is formed, its
    three eigenvalues ``|l1| <= |l2| <= |l3|`` are taken, and the Frangi response

        V = (1 - exp(-Ra**2 / 2 alpha**2)) * exp(-Rb**2 / 2 beta**2)
              * (1 - exp(-S**2 / 2 c**2))

    is evaluated, where ``Ra = |l2|/|l3|`` (plate vs. line), ``Rb = |l1|/sqrt|l2 l3|``
    (blob deviation) and ``S = sqrt(l1**2 + l2**2 + l3**2)`` (structure strength).
    The response is set to 0 where the contrast polarity is wrong (bright tube:
    ``l2 > 0`` or ``l3 > 0``; ``black_ridges=True`` flips this). The maximum over
    scales is taken and the volume is normalised to ``[0, 1]``.

    Parameters
    ----------
    scales : sequence of float — Gaussian sigmas, in **voxels**, to bracket the
        vessel *radii* of interest (see the module "scale-dependent" limitation).
    alpha, beta : sensitivities of the plate- and blob-suppression terms (Frangi's
        defaults 0.5).
    c : half the maximum Hessian norm ``S`` at each scale when ``None`` (Frangi's
        adaptive suggestion); otherwise a fixed structure-strength scale.
    black_ridges : ``False`` (default) enhances *bright* tubes on a dark
        background; ``True`` enhances *dark* tubes on a bright background.

    Returns a ``(D, H, W)`` float64 volume in ``[0, 1]``. Reference: Frangi et al.,
    MICCAI 1998.
    """
    v = _require_volume(vol, cap=MAX_EIGEN_VOXELS, op="vol_frangi",
                        cap_name="MAX_EIGEN_VOXELS")
    _check_voxels(v, MAX_EIGEN_VOXELS, "vol_frangi", "MAX_EIGEN_VOXELS")
    alpha = require_positive_finite(alpha, "alpha", "vol_frangi")
    beta = require_positive_finite(beta, "beta", "vol_frangi")
    if c is not None:
        c = require_positive_finite(c, "c", "vol_frangi")
    a2 = 2.0 * alpha ** 2
    b2 = 2.0 * beta ** 2
    tol = _structure_floor(v)
    out = np.zeros_like(v)
    smax = 0.0
    for sigma in _iter_scales(scales):
        e1, e2, e3 = _eigvalsh_sym3(*_hessian_components(v, sigma))
        l1, l2, l3 = _abs_sorted_eigs(e1, e2, e3)
        al2, al3 = np.abs(l2), np.abs(l3)
        S = np.sqrt(l1 * l1 + l2 * l2 + l3 * l3)
        smax = max(smax, float(S.max()))
        cc = 0.5 * float(S.max()) if c is None else c
        if cc <= 0.0:
            cc = 1.0
        with np.errstate(divide="ignore", invalid="ignore"):
            Ra = np.where(al3 > 0, al2 / al3, 0.0)
            Rb = np.where((al2 * al3) > 0, np.abs(l1) / np.sqrt(al2 * al3), 0.0)
        resp = ((1.0 - np.exp(-(Ra * Ra) / a2))
                * np.exp(-(Rb * Rb) / b2)
                * (1.0 - np.exp(-(S * S) / (2.0 * cc * cc))))
        if black_ridges:
            resp[(l2 < 0) | (l3 < 0)] = 0.0
        else:
            resp[(l2 > 0) | (l3 > 0)] = 0.0
        resp = np.nan_to_num(resp, nan=0.0, posinf=0.0, neginf=0.0)
        out = np.maximum(out, resp)
    if smax <= tol:                          # no real structure — do not amplify dust
        return np.zeros_like(v)
    return _norm01(out)


def vol_sato(vol, scales=(1, 2, 3), black_ridges=False):
    """3-D Sato tubeness — the simpler two-eigenvalue line filter.

    Per scale, from eigenvalues in algebraic order ``e1 >= e2 >= e3`` a bright
    curvilinear (tube) structure has ``e2, e3 < 0`` and the tubeness is
    ``sqrt(e2 * e3)`` there (0 elsewhere); ``black_ridges=True`` uses the two most
    *positive* eigenvalues for dark tubes. The maximum over scales is normalised
    to ``[0, 1]``.

    Cheaper and less selective than :func:`vol_frangi` (it does not explicitly
    suppress plate- or blob-like structure), but a robust, well-cited tube
    detector. Reference: Sato et al., Medical Image Analysis 1998.
    """
    v = _require_volume(vol, cap=MAX_EIGEN_VOXELS, op="vol_sato",
                        cap_name="MAX_EIGEN_VOXELS")
    _check_voxels(v, MAX_EIGEN_VOXELS, "vol_sato", "MAX_EIGEN_VOXELS")
    tol = _structure_floor(v)
    out = np.zeros_like(v)
    for sigma in _iter_scales(scales):
        e1, e2, e3 = _eigvalsh_sym3(*_hessian_components(v, sigma))
        if black_ridges:                       # dark tube: two most positive eigenvalues
            lo, hi = e2, e1
            resp = np.where((lo > 0) & (hi > 0), np.sqrt(np.maximum(lo * hi, 0.0)), 0.0)
        else:                                  # bright tube: two most negative eigenvalues
            lo, hi = e3, e2
            resp = np.where((lo < 0) & (hi < 0), np.sqrt(np.maximum(lo * hi, 0.0)), 0.0)
        out = np.maximum(out, resp)
    if float(out.max()) <= tol:                # no real structure — do not amplify dust
        return np.zeros_like(v)
    return _norm01(out)


def vol_hessian_blobness(vol, scale, black_ridges=False):
    """Blob-like (spherical) response from the Hessian eigenvalues at one *scale*.

    A bright blob has all three eigenvalues negative and comparable in magnitude;
    the response is the geometric mean of their magnitudes,
    ``(|l1| |l2| |l3|)**(1/3)``, gated to voxels where the three share the sign of
    a blob of the requested polarity (all negative for bright, all positive for
    dark). Normalised to ``[0, 1]``. Complements the line filters — a Frangi-style
    ``Rb`` term rejects blobs, this one keeps them. Reference: the second-order
    (Hessian) blob measure, cf. Frangi et al. 1998 / Lindeberg scale-space blobs.

    Empty input (``vol`` with 0 elements) raises ``ValueError``.
    """
    sigma = _iter_scales(scale, "scale")[0]
    if (len(vol) if isinstance(vol, (list, tuple)) else np.asarray(vol).size) == 0:
        raise ValueError("vol_hessian_blobness: vol is empty — pass at least one element")
    v = _require_volume(vol, cap=MAX_EIGEN_VOXELS, op="vol_hessian_blobness",
                        cap_name="MAX_EIGEN_VOXELS")
    _check_voxels(v, MAX_EIGEN_VOXELS, "vol_hessian_blobness", "MAX_EIGEN_VOXELS")
    e1, e2, e3 = _eigvalsh_sym3(*_hessian_components(v, sigma))
    if black_ridges:
        same = (e1 > 0) & (e2 > 0) & (e3 > 0)
    else:
        same = (e1 < 0) & (e2 < 0) & (e3 < 0)
    mag = np.cbrt(np.abs(e1) * np.abs(e2) * np.abs(e3))
    resp = np.where(same, mag, 0.0)
    return _norm01(resp)


# --------------------------------------------------------------------------- #
# distance transform / connected components                                   #
# --------------------------------------------------------------------------- #
def vol_distance_transform(vol_binary, spacing=None):
    """Exact Euclidean distance transform of a binary volume.

    Each foreground (non-zero) voxel is labelled with its Euclidean distance to
    the nearest background voxel, via ``scipy.ndimage.distance_transform_edt``.
    Pass *spacing* ``(sz, sy, sx)`` (e.g. ``VolumeMeta.spacing_mm``, or the
    ``VolumeMeta`` itself) to make the distance **anisotropy-aware** — millimetres
    rather than voxels; otherwise unit spacing is assumed. A non-``{0, 1}`` input
    is thresholded at ``> 0.5``.

    Returns a ``(D, H, W)`` float64 distance field (0 on the background).
    Outside the volume is **not** background (a foreground slab touching the edge keeps
    growing towards it). With no background voxel at all the nearest background is
    infinitely far: every voxel is ``inf`` (the 2-D ``distance_transform`` returns its
    normalised maximum 1.0 in the same case). This op returns absolute distances, so the
    2-D convention (normalise to 1.0) does not carry over; ``inf`` was chosen over raising so
    that a mixed batch keeps its shape. Dividing by the maximum afterwards gives NaN —
    check ``np.isinf`` first.
    Reference: Felzenszwalb & Huttenlocher, Theory of Computing 2012.

    Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.
    """
    sp = _spacing_tuple(spacing)
    if (len(vol_binary) if isinstance(vol_binary, (list, tuple)) else np.asarray(vol_binary).size) == 0:
        raise ValueError("vol_distance_transform: vol_binary is empty — pass at least one element")
    m = _as_binary(vol_binary)
    _check_voxels(m, MAX_VOXELS, "vol_distance_transform", "MAX_VOXELS")
    if m.all():
        # ★2026-11-09 点検: 背景が 1 つも無いと scipy は (-1, …) に背景があるかのような斜面
        #   (1×8×8 で最小 1.0・最大 9.95)を返した。2-D 側(2026-11-05)と同じく定義どおりにする。
        return np.full(m.shape, np.inf, dtype=np.float64)
    dt = ndimage.distance_transform_edt(m, sampling=sp)
    return np.ascontiguousarray(dt, dtype=np.float64)


def vol_nearest_seed_vector(vol_binary, spacing=None):
    """各 voxel から**最近の seed voxel への変位ベクトル** ``(3, D, H, W)``(``flow_dense``、成分 dz, dy, dx [voxel])。

    seed = 非零 voxel(``> 0.5`` で二値化)。seed の上では 0。``vol_distance_transform`` が返すのは距離の**値**だけで、
    「どの voxel が最近か」は落ちる —— 骨格からの半径(表面 → 骨格の変位)、膜までの肉厚、ESDF の勾配、
    ラベルのボロノイ分割はこの**向き**が要る(2026-09-21、コネクトーム基盤の穴)。``spacing`` ``(sz, sy, sx)`` を渡すと
    最近傍の判定は物理距離で行う(返す変位は voxel 単位のまま —— ``|v * spacing|`` が物理距離)。
    厳密解: Maurer, Qi & Raghavan (IEEE TPAMI 2003) の線形時間 EDT(``scipy.ndimage.distance_transform_edt(return_indices=True)``)。
    同距離の seed が複数あるときはその実装の順序で 1 つ(順序に意味を持たせないこと)。seed が 1 つも無いと
    ValueError(全 voxel が無限遠 —— 黙って 0 を返さない)。

    >>> v = np.zeros((5, 5, 5)); v[2, 2, 0] = 1
    >>> d = vol_nearest_seed_vector(v); d.shape, tuple(d[:, 2, 2, 4])
    ((3, 5, 5, 5), (0.0, 0.0, -4.0))
    """
    m = _as_binary(vol_binary)
    _check_voxels(m, MAX_VOXELS, "vol_nearest_seed_vector", "MAX_VOXELS")
    sp = _spacing_tuple(spacing)
    if not m.any():
        raise ValueError("vol_nearest_seed_vector: the volume has no seed (non-zero) voxel — every voxel would be at infinity")
    idx = ndimage.distance_transform_edt(~m, sampling=sp, return_distances=False, return_indices=True)
    out = idx.astype(np.float64)
    for axis, size in enumerate(m.shape):
        shape = [1, 1, 1]
        shape[axis] = size
        out[axis] -= np.arange(size).reshape(shape)
    return np.ascontiguousarray(out)


def vol_nearest_label(vol_labels, spacing=None):
    """零 voxel に**最近の非零ラベル**を配ったラベル体積 ``(D, H, W)``(ラベルのボロノイ分割、``voxel``)。

    入力は整数ラベル(``vol_label`` / ``vol_rle_components`` の出力、0 = 未割当)。各 0 voxel は物理距離(``spacing``)で
    最も近い非零 voxel のラベルを受け取り、非零 voxel はそのまま。EM の分割片や骨格の枝ラベルから「その枝が支配する
    体積」を切り出す(枝ごとの体積・肉厚)のに使う。非整数のラベルは拒否(丸めて別のラベルにしない)、非零が 1 つも
    無ければ ValueError。返りは int64。

    >>> L = np.zeros((1, 1, 7)); L[0, 0, 0] = 1; L[0, 0, 6] = 2
    >>> vol_nearest_label(L)[0, 0].tolist()
    [1, 1, 1, 1, 2, 2, 2]
    """
    a = np.asarray(vol_labels)
    if a.ndim != 3:
        raise ValueError(f"vol_nearest_label: vol_labels must be (D, H, W), got shape {a.shape}")
    if not np.isfinite(a).all():
        raise ValueError("vol_nearest_label: vol_labels contains NaN / inf")
    if not np.all(a == np.round(a)) or a.min() < 0:
        raise ValueError("vol_nearest_label: labels must be whole numbers >= 0 (0 = unassigned) — not rounding silently")
    _check_int64_label_range(a, "vol_nearest_label", "vol_labels")
    lab = a.astype(np.int64)
    _check_voxels(lab, MAX_VOXELS, "vol_nearest_label", "MAX_VOXELS")
    sp = _spacing_tuple(spacing)
    seed = lab != 0
    if not seed.any():
        raise ValueError("vol_nearest_label: no non-zero label to spread from")
    idx = ndimage.distance_transform_edt(~seed, sampling=sp, return_distances=False, return_indices=True)
    return np.ascontiguousarray(lab[tuple(idx)], dtype=np.int64)


def vol_label(vol_binary, connectivity=26):
    """3-D connected-component labelling with a selectable neighbourhood.

    *connectivity* chooses the structuring element: ``6`` (face neighbours only),
    ``18`` (faces + edges), or ``26`` (faces + edges + corners — the default,
    ``ndimage.generate_binary_structure(3, 3)``). A non-``{0, 1}`` input is
    thresholded at ``> 0.5``.

    Returns ``(labels, n)`` — an ``int32`` volume whose voxels are ``0``
    (background) or a component id in ``1..n``, and the component count ``n``.
    The neighbourhood genuinely matters: two blobs meeting only at a corner are
    *two* components under 6-connectivity but *one* under 26.

    Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.
    """
    try:
        rank = ({6: 1, 18: 2, 26: 3}.get(int(connectivity))
                if float(connectivity) == int(connectivity) else None)
    except (TypeError, ValueError, OverflowError):
        rank = None
    if rank is None:
        raise ValueError("connectivity must be 6, 18 or 26 (3-D neighbourhoods), got %r"
                         % (connectivity,))
    if (len(vol_binary) if isinstance(vol_binary, (list, tuple)) else np.asarray(vol_binary).size) == 0:
        raise ValueError("vol_label: vol_binary is empty — pass at least one element")
    # strict: 6.5 must not silently become 6 — accept only exact 6/18/26
    m = _as_binary(vol_binary)
    _check_voxels(m, MAX_VOXELS, "vol_label", "MAX_VOXELS")
    structure = ndimage.generate_binary_structure(3, rank)
    labels, n = ndimage.label(m, structure=structure)
    return labels.astype(np.int32, copy=False), int(n)


def _face_surface_area(mask: np.ndarray, spacing) -> float:
    """Surface area by counting exposed voxel faces (a border face counts as
    exposed). Face perpendicular to z has area ``sy*sx``, and so on. This
    *overestimates* a curved surface (staircase artefact) — see the module note."""
    sz, sy, sx = spacing
    mm = np.pad(mask, 1)                      # False border => border faces are exposed
    core = mm[1:-1, 1:-1, 1:-1]
    ez = (np.count_nonzero(core & ~mm[0:-2, 1:-1, 1:-1])
          + np.count_nonzero(core & ~mm[2:, 1:-1, 1:-1]))
    ey = (np.count_nonzero(core & ~mm[1:-1, 0:-2, 1:-1])
          + np.count_nonzero(core & ~mm[1:-1, 2:, 1:-1]))
    ex = (np.count_nonzero(core & ~mm[1:-1, 1:-1, 0:-2])
          + np.count_nonzero(core & ~mm[1:-1, 1:-1, 2:]))
    return float(ez * (sy * sx) + ey * (sz * sx) + ex * (sz * sy))


def _mc_surface_area(mask: np.ndarray, spacing) -> float:
    """Marching-cubes surface area (needs ``scikit-image``). Padded by one voxel
    so a region touching the volume border is still closed."""
    from skimage import measure                # lazy: optional dependency
    padded = np.pad(mask.astype(np.float64), 1)
    verts, faces, _n, _v = measure.marching_cubes(padded, level=0.5, spacing=spacing)
    return float(measure.mesh_surface_area(verts, faces))


def _surface_area(mask: np.ndarray, spacing, surface: str) -> float:
    surface = _validate_surface(surface)
    sp = (1.0, 1.0, 1.0) if spacing is None else spacing
    if surface == "faces":
        return _face_surface_area(mask, sp)
    if surface in ("auto", "marching"):
        try:
            return _mc_surface_area(mask, sp)
        except ImportError:
            if surface == "marching":
                raise ImportError("surface='marching' needs scikit-image — "
                                  "`pip install scikit-image` (or use surface='faces')")
            return _face_surface_area(mask, sp)
    raise AssertionError("_validate_surface accepted an unknown selector")


def _validate_surface(surface):
    """Validate the surface estimator before any component can be skipped."""
    if surface not in ("auto", "marching", "faces"):
        raise ValueError("surface must be 'auto', 'marching' or 'faces', got %r" % (surface,))
    return surface


def _sphericity(volume: float, area: float) -> float:
    """Wadell sphericity: ``pi**(1/3) (6V)**(2/3) / A`` (1 for a perfect sphere,
    dimensionless and scale-free). Discretisation-sensitive — see module note."""
    if area <= 0.0:
        return 0.0
    return float((np.pi ** (1.0 / 3.0)) * ((6.0 * volume) ** (2.0 / 3.0)) / area)


def vol_region_props(labels, spacing=None, surface="auto", only=None):
    """Per-component quantitative descriptors from a label volume.

    *labels* is the ``int`` volume returned by :func:`vol_label` (or any integer
    labelling; voxels ``<= 0`` are background). Pass *spacing* ``(sz, sy, sx)`` (or
    a :class:`volio.VolumeMeta`) to report physical volume in mm**3 and physical
    surface area in mm**2. *surface* selects the surface-area estimator:
    ``"auto"`` (marching cubes when ``scikit-image`` is importable, else exposed
    faces), ``"marching"`` (require marching cubes), or ``"faces"`` (always the
    face count). *only* (a label number or a list of them) measures these components
    only; the numbers stay as they are and one that is not in the volume is refused.

    Returns a ``list[dict]`` (one per positive label present, in ascending label
    order; sparse integer labels are preserved),
    each with:

    ``label`` id · ``voxel_count`` · ``volume`` (voxels, or mm**3 with spacing) ·
    ``centroid`` ``(z, y, x)`` in voxel-index coordinates · ``bbox``
    ``(z0, z1, y0, y1, x0, x1)`` with **exclusive** upper bounds (slice ``stop``) ·
    ``surface_area`` (voxel-face units, or mm**2 with spacing) · ``sphericity``
    (Wadell, ~1 for a sphere, lower for a slab; approximate — see module note).

    A component of a few voxels has no meaningful sphericity: its marching-cubes surface is too small for its volume, so the
    value passes 1 (one voxel: surface 1.73, sphericity 2.79). ``object_table`` gives ``nan`` and the reason there.
    """
    L = np.asarray(labels)
    if L.ndim != 3:
        raise ValueError("labels must be a 3-D (D, H, W) label volume, got a %d-D array"
                         % L.ndim)
    if np.iscomplexobj(L) or L.dtype.kind not in "biuf":
        raise ValueError("vol_region_props: labels must be a real numeric label volume")
    if not np.isfinite(L).all():
        raise ValueError("vol_region_props: labels contains NaN / inf")
    if not np.all(L == np.round(L)):
        raise ValueError("vol_region_props: labels must contain whole numbers; refusing to round labels")
    _check_int64_label_range(L, "vol_region_props", "labels")
    if L.size > MAX_VOXELS:
        raise ValueError("vol_region_props: %d-voxel label volume exceeds the %d cap "
                         "(volops.MAX_VOXELS)" % (L.size, MAX_VOXELS))
    L = L.astype(np.int64, copy=False)
    surface = _validate_surface(surface)
    sp = _spacing_tuple(spacing)
    voxvol = 1.0 if sp is None else float(sp[0] * sp[1] * sp[2])
    slices = ndimage.find_objects(L)
    chosen = None
    if only is not None:
        from blob2d import _chosen_labels
        chosen = _chosen_labels(only, np.array([i for i, sl in enumerate(slices, start=1) if sl is not None], np.int64),
                                "vol_region_props")
    props = []
    for i, sl in enumerate(slices, start=1):
        if sl is None or (chosen is not None and i not in chosen):
            continue
        sub = (L[sl] == i)
        cnt = int(sub.sum())
        if cnt == 0:
            continue
        offset = np.array([s.start for s in sl], dtype=np.float64)
        centroid = tuple(float(offset[axis] + np.dot(
            np.arange(sub.shape[axis], dtype=np.float64),
            sub.sum(axis=tuple(a for a in range(3) if a != axis), dtype=np.int64),
        ) / cnt) for axis in range(3))
        area = _surface_area(sub, sp, surface)
        volume = cnt * voxvol
        props.append({
            "label": int(i),
            "voxel_count": cnt,
            "volume": float(volume),
            "centroid": centroid,
            "bbox": (int(sl[0].start), int(sl[0].stop),
                     int(sl[1].start), int(sl[1].stop),
                     int(sl[2].start), int(sl[2].stop)),
            "surface_area": float(area),
            "sphericity": _sphericity(volume, area),
        })
    return props


# --------------------------------------------------------------------------- #
# gradient / peaks / watershed                                                #
# --------------------------------------------------------------------------- #
def vol_gradient_magnitude(vol):
    """3-D Sobel gradient magnitude ``sqrt(gz**2 + gy**2 + gx**2)``.

    Each ``g*`` is a ``scipy.ndimage.sobel`` derivative along one axis. The
    response localises at intensity boundaries (a step edge lights up on the
    interface and is ~0 in flat regions). Returns a ``(D, H, W)`` float64 volume.

    計算: ``scipy.ndimage.sobel`` を axis 0 (z), 1 (y), 2 (x) の順に掛け、
    ``sqrt(gz**2 + gy**2 + gx**2)`` を返す。Sobel は微分 [-1,0,1] と平滑 [1,2,1] の
    分離カーネル(直交 2 軸で各 4 倍)なので、軸に垂直な単位ステップ(0→1)に対する
    応答は 1 ではなく **16**(界面をはさむ 2 voxel で 16.0、平坦部は 0。scipy の既定
    重み・境界 ``mode='reflect'``)。値は正規化しない(``[0, 1]`` には収まらない)。
    spacing は受けず、voxel 単位の差分(異方 voxel でも軸ごとに補正しない)。

    検証(``ValueError``): 3-D でない / NaN・Inf を含む / voxel 数が ``MAX_VOXELS``
    (``1 << 27``)を超える。

    使いどころ: ``vol_watershed`` の地形(landscape)入力、``vol_local_maxima`` で
    界面の峰を拾う、``vol_stretch`` で ``[0, 1]`` に正規化して表示。

    空の入力(``vol`` が 0 要素)は ValueError。
    """
    if (len(vol) if isinstance(vol, (list, tuple)) else np.asarray(vol).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("vol_gradient_magnitude: vol is empty — pass at least one element")
    v = _require_volume(vol)
    _check_voxels(v, MAX_VOXELS, "vol_gradient_magnitude", "MAX_VOXELS")
    gz = ndimage.sobel(v, axis=0)
    gy = ndimage.sobel(v, axis=1)
    gx = ndimage.sobel(v, axis=2)
    return np.sqrt(gz * gz + gy * gy + gx * gx)


def vol_local_maxima(vol, min_distance, threshold=None):
    """3-D local-maxima (peak) detection.

    A voxel is a peak if it equals the maximum over a cubic neighbourhood of
    half-width ``min_distance`` (side ``2*min_distance + 1``) **and** that
    neighbourhood is not flat (its max strictly exceeds its min, so a constant
    region yields no peaks). Pass *threshold* to additionally require
    ``vol >= threshold`` (drop weak peaks in noise).

    Returns an ``(N, 3)`` int array of ``(z, y, x)`` peak coordinates. Uses only
    ``scipy.ndimage.maximum_filter`` / ``minimum_filter`` (no skimage).

    Empty input (``vol`` with 0 elements) raises ``ValueError``.
    """
    md = require_int_param(min_distance, "min_distance", "vol_local_maxima", minimum=1)
    if threshold is not None:
        try:
            threshold = float(threshold)
        except (TypeError, ValueError):
            raise ValueError("threshold must be a finite real number, got %r" % (threshold,)) from None
        if not np.isfinite(threshold):
            raise ValueError("threshold must be a finite real number, got %r" % (threshold,))
    if (len(vol) if isinstance(vol, (list, tuple)) else np.asarray(vol).size) == 0:
        raise ValueError("vol_local_maxima: vol is empty — pass at least one element")
    v = _require_volume(vol)
    _check_voxels(v, MAX_VOXELS, "vol_local_maxima", "MAX_VOXELS")
    size = 2 * md + 1
    mx = ndimage.maximum_filter(v, size=size, mode="nearest")
    mn = ndimage.minimum_filter(v, size=size, mode="nearest")
    peaks = (v == mx) & (mx > mn)
    if threshold is not None:
        require_finite(threshold, "vol_local_maxima: threshold")
        peaks &= v >= float(threshold)
    return np.argwhere(peaks).astype(np.int64)


def vol_watershed(vol, markers, mask=None):
    """Marker-controlled 3-D watershed segmentation (**optional — scikit-image**).

    Floods the volume from the labelled *markers* (an int volume, ``0`` = unset),
    optionally restricted to *mask*. Delegates to
    ``skimage.segmentation.watershed`` — treat *vol* as a landscape (e.g. a
    gradient magnitude, or the negated distance transform for splitting touching
    blobs). Returns an ``int32`` ``(D, H, W)`` label volume.

    Raises ``ImportError`` with a clear ``pip install scikit-image`` message when
    the optional dependency is absent; the rest of this module needs only
    numpy + scipy.
    """
    v = _require_volume(vol)
    _check_voxels(v, MAX_VOXELS, "vol_watershed", "MAX_VOXELS")
    mk = np.asarray(markers)
    if mk.shape != v.shape:
        raise ValueError("markers must match the volume shape %r, got %r"
                         % (v.shape, mk.shape))
    if np.iscomplexobj(mk) or mk.dtype.kind not in "biuf":
        raise ValueError("vol_watershed: markers must be a real numeric label volume")
    if not np.isfinite(mk).all():
        raise ValueError("vol_watershed: markers contains NaN / inf")
    if not np.all(mk == np.round(mk)):
        raise ValueError("vol_watershed: markers must contain whole numbers; refusing to round labels")
    if (mk < 0).any() or (mk > np.iinfo(np.int32).max).any():
        raise ValueError("vol_watershed: markers must be in the int32 range and non-negative")
    try:
        from skimage.segmentation import watershed      # lazy: optional dependency
    except ImportError:
        raise ImportError("vol_watershed needs scikit-image — "
                          "`pip install scikit-image`") from None
    msk = None if mask is None else (_require_volume(mask, "mask") > 0.5)
    labels = watershed(v, markers=mk.astype(np.int32), mask=msk)
    return labels.astype(np.int32, copy=False)


def volume_downsample(vol, factor, mode="mean"):
    """Block-pool a ``(D, H, W)`` volume by an integer *factor* per axis (data 間引き).

    Large CT / laminography / simulation volumes must be thinned before the
    heavier 3-D operators (Frangi/Sato are capped at ~256**3 voxels, see
    ``MAX_EIGEN_VOXELS``). This is the volume analogue of the point-cloud
    ``voxel_grid_downsample`` and the mesh ``decimate_qem`` — the third leg of
    Fullseye's *間引き* (decimation) family, one per 3-D data kind.

    Parameters
    ----------
    vol : array_like, shape (D, H, W)
        Input volume (coerced to float64; NaN/Inf rejected).
    factor : int or (fz, fy, fx)
        Block size per axis, each a finite integer-valued real ``>= 1``. The output shape is
        ``(D//fz, H//fy, W//fx)``; a trailing partial block that cannot fill a
        full factor is dropped (deterministic, no edge bias).
    mode : {'mean', 'max', 'stride'}
        * ``'mean'`` — average-pool. Band-limits before subsampling (the
          anti-aliasing choice); the right default for grey CT / MRI.
        * ``'max'``  — max-pool. Preserves thin bright structures (bone, vessel,
          defect voxels) that averaging would wash out.
        * ``'stride'`` — plain subsample of complete blocks (fastest, but aliases
          — no pre-filter).

    Returns
    -------
    ndarray, shape (D//fz, H//fy, W//fx), float64
        The downsampled volume. Spacing scales by the same factor: an input
        spacing ``(sz, sy, sx)`` mm becomes ``(sz*fz, sy*fy, sx*fx)`` mm.

    Raises
    ------
    ValueError
        Non-3-D input, a factor component ``< 1`` or larger than its axis, or an
        unknown *mode* (fail-closed).
    """
    v = _require_volume(vol)
    _check_voxels(v, MAX_VOXELS, "volume_downsample", "MAX_VOXELS")
    if mode not in ("mean", "max", "stride"):
        raise ValueError("mode must be 'mean', 'max' or 'stride', got %r" % (mode,))
    try:
        raw = np.atleast_1d(np.asarray(factor))
    except (TypeError, ValueError):
        raise ValueError("factor must contain finite real integer values, got %r" % (factor,)) from None
    if raw.size == 1:
        raw = np.repeat(raw, 3)
    if raw.size != 3:
        raise ValueError("factor must be an int or a length-3 (fz, fy, fx), got %r"
                         % (factor,))
    if raw.dtype.kind == "b" or any(isinstance(x, (bool, np.bool_)) for x in raw.flat):
        raise ValueError("factor components must be finite real integers, got %r" % (factor,))
    if raw.dtype.kind not in "iuf":
        raise ValueError("factor components must be finite real integers, got %r" % (factor,))
    f = raw.astype(np.float64, copy=False)
    if not np.isfinite(f).all() or np.any(f != np.floor(f)):
        raise ValueError("factor components must be finite real integers, got %r" % (factor,))
    fz, fy, fx = (int(x) for x in f)
    if min(fz, fy, fx) < 1:
        raise ValueError("factor components must be >= 1, got (%d, %d, %d)" % (fz, fy, fx))
    D, H, W = v.shape
    if fz > D or fy > H or fx > W:
        raise ValueError("factor (%d, %d, %d) exceeds volume shape %r"
                         % (fz, fy, fx, v.shape))
    if fz == fy == fx == 1:
        return v.copy()
    d, h, w = D // fz, H // fy, W // fx
    if mode == "stride":
        return np.ascontiguousarray(v[:d * fz:fz, :h * fy:fy, :w * fx:fx])
    vt = v[:d * fz, :h * fy, :w * fx].reshape(d, fz, h, fy, w, fx)
    out = vt.mean(axis=(1, 3, 5)) if mode == "mean" else vt.max(axis=(1, 3, 5))
    return np.ascontiguousarray(out)


# --------------------------------------------------------------------------- #
# domain (processing region) — the voxel version of HALCON's domain concept    #
# --------------------------------------------------------------------------- #
def vol_reduce_domain(vol, domain):
    """Restrict a volume to a *domain* mask (HALCON ``reduce_domain``, voxel-wise).

    Every voxel outside the foreground of *domain* is set to ``0`` — the same
    "outside the domain is undefined -> 0" convention the 2-D ``it_crop_domain``
    op uses (a plain numpy array cannot carry a separate domain channel, so the
    restriction is materialised). A non-``{0, 1}`` *domain* is thresholded at
    ``> 0.5``. Use it to silence everything a downstream operator must not see
    (metal artefacts, the scanner bed, a neighbouring part); combine with
    :func:`vol_crop_domain` when you also want the *memory* of the volume
    reduced, not just its values.

    Returns a ``(D, H, W)`` float64 volume of the same shape.
    """
    v = _require_volume(vol)
    _check_voxels(v, MAX_VOXELS, "vol_reduce_domain", "MAX_VOXELS")
    m = _as_binary(domain, "domain")
    if m.shape != v.shape:
        raise ValueError("domain shape %r must match the volume shape %r"
                         % (m.shape, v.shape))
    return np.ascontiguousarray(np.where(m, v, 0.0), dtype=np.float64)


def vol_bounding_box(domain, margin=0):
    """Tight axis-aligned bounding box of a mask's foreground, in voxel indices.

    Returns ``(z0, y0, x0, z1, y1, x1)`` with **exclusive** upper bounds, i.e.
    ``vol[z0:z1, y0:y1, x0:x1]`` is the smallest sub-volume containing every
    foreground voxel. *margin* (an int ``>= 0``) grows the box by that many
    voxels per side, clipped to the volume — headroom for operators with a
    spatial footprint (a Gaussian of sigma s needs ~``3*s`` voxels of context).
    A non-``{0, 1}`` input is thresholded at ``> 0.5``.

    An **empty** mask raises ``ValueError`` (fail-closed): there is no box, and
    silently returning the full volume would defeat the point of cropping.
    """
    m = _as_binary(domain, "domain")
    _check_voxels(m, MAX_VOXELS, "vol_bounding_box", "MAX_VOXELS")
    if int(margin) != margin or int(margin) < 0:
        raise ValueError("margin must be a non-negative integer, got %r" % (margin,))
    mg = int(margin)
    if not m.any():
        raise ValueError("domain is empty (no foreground voxel) — a bounding box "
                         "is undefined; check the threshold/segmentation upstream")
    lo, hi = [], []
    for ax in range(3):
        prof = np.any(m, axis=tuple(i for i in range(3) if i != ax))
        idx = np.flatnonzero(prof)
        lo.append(max(0, int(idx[0]) - mg))
        hi.append(min(m.shape[ax], int(idx[-1]) + 1 + mg))
    return (lo[0], lo[1], lo[2], hi[0], hi[1], hi[2])


def vol_crop_domain(vol, domain=None, margin=0):
    """Crop a volume to the tight bounding box of a domain (HALCON ``crop_domain``).

    **This is the memory lever of the domain family**: a 512**3 CT scan whose
    part of interest fits in 128**3 costs 64x less memory and compute once
    cropped — and the Hessian operators (:func:`vol_frangi` / :func:`vol_sato`),
    capped at ``MAX_EIGEN_VOXELS``, often become *possible* only after this
    step. Gray values inside the box are kept verbatim (the box, not the mask,
    defines the crop — pair with :func:`vol_reduce_domain` first if voxels
    outside the mask but inside the box must read 0).

    *domain* defaults to the volume's own **non-zero support** (``vol != 0`` —
    a gray volume is cropped to wherever it has any signal; note this differs
    from the ``> 0.5`` convention used when an explicit binary *domain* is
    passed). *margin* is forwarded to :func:`vol_bounding_box`.

    Returns ``(cropped, offset)`` — the ``(d, h, w)`` float64 sub-volume and the
    ``(z0, y0, x0)`` voxel offset of its origin in the input frame. Keep the
    offset: :func:`vol_uncrop` maps results back, and
    :func:`vol_boundary_points` accepts it as *origin* so point coordinates stay
    in the uncropped frame. An empty domain raises ``ValueError`` (fail-closed).
    """
    v = _require_volume(vol)
    _check_voxels(v, MAX_VOXELS, "vol_crop_domain", "MAX_VOXELS")
    dom = (v != 0.0) if domain is None else domain
    if domain is not None and _as_binary(dom, "domain").shape != v.shape:
        raise ValueError("domain shape must match the volume shape %r" % (v.shape,))
    z0, y0, x0, z1, y1, x1 = vol_bounding_box(dom, margin=margin)
    part = np.ascontiguousarray(v[z0:z1, y0:y1, x0:x1], dtype=np.float64)
    return part, (z0, y0, x0)


def vol_uncrop(part, offset, shape, fill=0.0):
    """Paste a cropped sub-volume back into the full frame (inverse of :func:`vol_crop_domain`).

    *part* is placed at voxel *offset* ``(z0, y0, x0)`` inside a new
    ``(D, H, W)`` float64 volume of the given *shape*, everything else set to
    *fill* (the 2-D ``full_domain`` restoration, made explicit — the cropped
    result must land at exactly the coordinates it came from). The part must fit
    entirely inside *shape* at *offset*; anything else raises ``ValueError``
    rather than silently clipping data. *offset* and *shape* must be whole
    voxel counts (a fractional value is rejected, never truncated — a silent
    ``int(1.5) -> 1`` would shift the data one voxel with no warning), and
    *fill* must be a finite number: every operator in this module refuses
    NaN/Inf voxels, so a non-finite fill would produce a volume nothing
    downstream will accept.

    Empty input (``part`` with 0 elements) raises ``ValueError``.
    """
    if (len(part) if isinstance(part, (list, tuple)) else np.asarray(part).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("vol_uncrop: part is empty — pass at least one element")
    p = _require_volume(part, "part")

    def _ivec3(seq, what):
        try:
            vals = tuple(float(v) for v in seq)
        except (TypeError, ValueError):
            raise ValueError("offset and shape must be length-3 integer sequences, "
                             "got offset=%r shape=%r" % (offset, shape)) from None
        if len(vals) != 3:
            raise ValueError("offset and shape must have length 3, got offset=%r "
                             "shape=%r" % (offset, shape))
        if any(not np.isfinite(v) or v != int(v) for v in vals):
            raise ValueError("%s must be whole voxel values, got %r — refusing to "
                             "truncate (a fractional %s would silently shift the "
                             "data)" % (what, seq, what))
        return tuple(int(v) for v in vals)

    off = _ivec3(offset, "offset")
    shp = _ivec3(shape, "shape")
    try:
        fv = float(fill)
    except (TypeError, ValueError):
        raise ValueError("fill must be a finite real number, got %r" % (fill,)) from None
    if not np.isfinite(fv):
        raise ValueError("fill must be finite, got %r — a NaN/Inf fill would poison "
                         "the output (every volop rejects non-finite voxels)" % (fill,))
    if any(s < 1 for s in shp):
        raise ValueError("shape must be positive, got %r" % (shape,))
    # plain-int product: np.prod would overflow int64 on absurd shapes and slip
    # past the cap as a negative number, crashing later in the allocation
    if shp[0] * shp[1] * shp[2] > MAX_VOXELS:
        raise ValueError("vol_uncrop: target shape %r exceeds the %d-voxel cap "
                         "(volops.MAX_VOXELS)" % (shp, MAX_VOXELS))
    if any(o < 0 for o in off) or any(o + p.shape[i] > shp[i] for i, o in enumerate(off)):
        raise ValueError("part of shape %r at offset %r does not fit inside %r "
                         "— refusing to clip data" % (p.shape, off, shp))
    out = np.full(shp, fv, dtype=np.float64)
    out[off[0]:off[0] + p.shape[0],
        off[1]:off[1] + p.shape[1],
        off[2]:off[2] + p.shape[2]] = p
    return out


# --------------------------------------------------------------------------- #
# boundary — the voxel version of the 2-D region_boundary                      #
# --------------------------------------------------------------------------- #
def _boundary_structure(connectivity, op: str):
    try:
        rank = ({6: 1, 18: 2, 26: 3}.get(int(connectivity))
                if float(connectivity) == int(connectivity) else None)
    except (TypeError, ValueError, OverflowError):
        rank = None
    if rank is None:
        raise ValueError("%s: connectivity must be 6, 18 or 26 (3-D "
                         "neighbourhoods), got %r" % (op, connectivity))
    return ndimage.generate_binary_structure(3, rank)


def vol_boundary(vol_binary, connectivity=6, side="inner"):
    """Boundary shell of a binary volume (the 3-D ``region_boundary``).

    ``side='inner'`` keeps the foreground voxels that touch background:
    ``mask & ~erode(mask)``. ``side='outer'`` keeps the background voxels that
    touch foreground: ``dilate(mask) & ~mask``. *connectivity* (6/18/26) decides
    which neighbours count as "touching" — 6 uses face neighbours only (the
    thinnest shell); 26 also counts a diagonal background contact, so shells at
    convex corners come out thicker. The volume border counts as background
    for the *inner* shell (a mask reaching the border has a boundary there —
    the same convention as the surface-area estimate in
    :func:`vol_region_props`); the *outer* shell can only occupy voxels that
    exist, so a mask filling the whole volume has an empty outer boundary.

    A solid region's interior drops out entirely: the shell of a solid ball of
    radius ``r`` voxels is roughly a ``3/r`` fraction of it (surface over
    volume), so the saving grows with size — which is exactly why boundary
    representations (and :func:`vol_boundary_points`) are the memory-frugal way
    to hand a shape to the point-cloud / metrology operators.

    Returns a ``(D, H, W)`` float64 ``{0, 1}`` volume (chainable into
    :func:`vol_label`, :func:`vol_boundary_points`, ...).

    Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.
    """
    if side not in ("inner", "outer"):
        raise ValueError("side must be 'inner' or 'outer', got %r" % (side,))
    st = _boundary_structure(connectivity, "vol_boundary")
    if (len(vol_binary) if isinstance(vol_binary, (list, tuple)) else np.asarray(vol_binary).size) == 0:
        raise ValueError("vol_boundary: vol_binary is empty — pass at least one element")
    m = _as_binary(vol_binary)
    _check_voxels(m, MAX_VOXELS, "vol_boundary", "MAX_VOXELS")
    if side == "inner":
        shell = m & ~ndimage.binary_erosion(m, structure=st, border_value=0)
    else:
        shell = ndimage.binary_dilation(m, structure=st) & ~m
    return np.ascontiguousarray(shell, dtype=np.float64)


def vol_boundary_points(vol_binary, spacing=None, connectivity=6, origin=(0, 0, 0)):
    """Boundary shell as an ``(N, 3)`` point cloud in ``(z, y, x)`` order.

    The bridge from the voxel world to the point-cloud world at minimal memory:
    only the *surface* voxels of the mask become points (inner boundary, see
    :func:`vol_boundary`), so a solid object of a million voxels typically
    yields a few tens of thousands of points — ready for ``fit_sphere3`` /
    ``smallest_box3`` / ``register_fpfh`` and friends without ever materialising
    the full grid as points.

    Coordinates are ``(index + origin) * spacing`` per axis: pass *spacing*
    ``(sz, sy, sx)`` (or a :class:`volio.VolumeMeta`) for physical millimetre
    coordinates, and pass the offset returned by :func:`vol_crop_domain` as
    *origin* so points from a cropped volume land in the uncropped frame
    (*origin* is in **voxel units** — it is added to the index *before* the
    spacing multiply; it must be finite, and may be fractional for a subvoxel
    shift). An empty mask returns an empty ``(0, 3)`` array (a valid question
    with a valid empty answer — unlike a crop, which needs a box to exist).

    Returns an ``(N, 3)`` float64 array, rows ordered z-major (deterministic).

    Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.
    """
    sp = _spacing_tuple(spacing) or (1.0, 1.0, 1.0)
    try:
        org = tuple(float(o) for o in origin)
    except (TypeError, ValueError):
        raise ValueError("origin must be a length-3 (z0, y0, x0) sequence, "
                         "got %r" % (origin,)) from None
    if len(org) != 3:
        raise ValueError("origin must have length 3, got %r" % (origin,))
    if not all(np.isfinite(o) for o in org):
        raise ValueError("origin must be finite, got %r — a NaN/Inf origin would "
                         "poison every point coordinate" % (origin,))
    _boundary_structure(connectivity, "vol_boundary_points")
    if (len(vol_binary) if isinstance(vol_binary, (list, tuple)) else np.asarray(vol_binary).size) == 0:
        raise ValueError("vol_boundary_points: vol_binary is empty — pass at least one element")
    shell = vol_boundary(vol_binary, connectivity=connectivity, side="inner")
    idx = np.argwhere(shell > 0.5).astype(np.float64)
    if idx.size == 0:
        return np.zeros((0, 3), dtype=np.float64)
    return np.ascontiguousarray((idx + np.asarray(org)) * np.asarray(sp))

# --------------------------------------------------------------------------- #
# tiled processing — bounded peak memory for local operators                   #
# --------------------------------------------------------------------------- #
def vol_tiled_map(vol, fn, tile=64, overlap=8):
    """Apply a shape-preserving volume operator in overlapping z-slabs to bound peak memory.
    Peak working memory is bounded by the slab — not the volume.

    The third leg of the memory family: :func:`vol_crop_domain` shrinks *where*
    you compute, :mod:`volregion` shrinks *what you keep*, and this bounds *how
    much lives in RAM at once*. Each slab ``vol[z0-overlap : z1+overlap]`` is
    run through *fn* and only the core ``[z0:z1)`` of the result is kept, so a
    volume far above an operator's comfortable size streams through in
    constant-memory pieces (measured: peak working set of a Gaussian drops with
    the slab size while the output stays exact — see the test).

    **Correctness contract (the honest part)**: the result equals ``fn(vol)``
    exactly only for *local* operators whose spatial footprint along z is at
    most *overlap* voxels on each side (a Gaussian of sigma s with scipy's
    default truncation needs ``overlap >= round(4 * s)``; a morphology with a
    k-voxel structuring element needs ``overlap >= k``). A *global* operator
    (Otsu, normalisation, anything that looks at the whole histogram) is
    silently WRONG under tiling — this function cannot detect that, so it is
    documented instead: do not tile global operators.

    Parameters: *fn* is any callable mapping a ``(d, H, W)`` float64 volume to
    an array of the same shape (e.g. ``lambda v: vol_gradient_magnitude(v)``).
    *tile* is the slab thickness (>= 1), *overlap* the per-side context
    (>= 0). A slab result of the wrong shape raises ``ValueError`` immediately
    (fail-closed — a shape-changing fn would silently corrupt the assembly).

    Empty input (``vol`` with 0 elements) raises ``ValueError``.
    """
    if not callable(fn):
        raise ValueError("fn must be callable (volume -> same-shape volume), got %r"
                         % (type(fn).__name__,))
    t, ov = int(tile), int(overlap)
    if t != tile or t < 1:
        raise ValueError("tile must be a positive integer, got %r" % (tile,))
    if ov != overlap or ov < 0:
        raise ValueError("overlap must be a non-negative integer, got %r" % (overlap,))
    if (len(vol) if isinstance(vol, (list, tuple)) else np.asarray(vol).size) == 0:
        raise ValueError("vol_tiled_map: vol is empty — pass at least one element")
    v = _require_volume(vol)
    D = v.shape[0]
    out = None
    for z0 in range(0, D, t):
        z1 = min(D, z0 + t)
        a, b = max(0, z0 - ov), min(D, z1 + ov)
        piece = np.asarray(fn(v[a:b]))
        if piece.shape != (b - a,) + v.shape[1:]:
            raise ValueError("fn changed the slab shape (%r -> %r) — vol_tiled_map "
                             "needs a shape-preserving operator" %
                             ((b - a,) + v.shape[1:], piece.shape))
        if out is None:
            out = np.empty(v.shape, dtype=np.float64)
        out[z0:z1] = piece[z0 - a:z0 - a + (z1 - z0)]
    return out


# --------------------------------------------------------------------------- #
# stereology / morphometry                                                    #
# --------------------------------------------------------------------------- #
def vol_local_std(vol, size=5):
    """Unbiased local standard deviation inside a cubic window.

    The 3-D counterpart of the registry op ``local_std`` (HALCON's
    ``deviation_image``).  The variance is taken **after subtracting the global
    mean** — ``E[x^2] - E[x]^2`` loses every significant digit on a volume whose
    values sit far from zero, and the leftover shows up as a fake texture on a
    uniform block.  It is then unbiased twice: ``n/(n-1)`` on the variance and
    ``c4(n)`` on the square root, so the estimate of ``sigma`` itself (not of
    ``sigma^2``) is unbiased.

    *size* is the edge of the cubic window in voxels (odd, >= 3), so
    ``n = size**3`` voxels enter each estimate.  **The relative standard error of
    a single voxel's estimate is approximately ``1/sqrt(2(n-1))``** — 6.4% for a 5x5x5 window,
    2.6% for 9x9x9.  Quote that figure whenever a noise or roughness number is
    read off this volume.

    Returns a ``(D, H, W)`` float64 volume in the input's own units (it is *not*
    normalised, so values from different scans compare directly).

    Empty input (``vol`` with 0 elements) raises ``ValueError``.
    """
    raw = np.asarray(vol)
    if raw.ndim != 3:
        raise ValueError("vol_local_std expects a (D, H, W) volume, got shape %r"
                         % (raw.shape,))
    k = require_int_param(size, "size", "vol_local_std", minimum=3)
    if k < 3 or k % 2 == 0:
        raise ValueError("size must be an odd integer >= 3, got %r" % (size,))
    if raw.size == 0:
        raise ValueError("vol_local_std: vol is empty — pass at least one element")
    x = _require_volume(vol, op="vol_local_std")
    _check_voxels(x, MAX_VOXELS, "vol_local_std", "MAX_VOXELS")
    x0 = x - float(np.mean(x))
    m = ndimage.uniform_filter(x0, size=k)
    m2 = ndimage.uniform_filter(x0 * x0, size=k)
    n = k ** 3
    var = np.maximum(m2 - m * m, 0.0) * (n / (n - 1.0))
    return np.ascontiguousarray(np.sqrt(var) / _c4_3d(n), dtype=np.float64)


def _c4_3d(n: int) -> float:
    """``c4(n) = sqrt(2/(n-1)) * Gamma(n/2)/Gamma((n-1)/2)``, the residual bias of
    ``sqrt`` of an unbiased variance.  ``~ 1 - 1/(4n)``; computed through
    ``gammaln`` so that n in the thousands does not overflow."""
    from scipy.special import gammaln
    import math
    return math.sqrt(2.0 / (n - 1)) * math.exp(gammaln(n / 2.0) - gammaln((n - 1) / 2.0))


def vol_local_thickness(vol_binary, spacing=None, max_radius=None):
    """Digital local thickness map estimated from inscribed balls.

    The ideal local thickness is the diameter of the largest inscribed ball
    covering a foreground voxel. This implementation measures EDT distances to
    background voxel centres and uses radius steps of ``min(spacing)``. It
    paints the discrete balls largest first and clips to the foreground.
    真の局所肉厚はその点を覆う最大内接球の直径。この実装では背景ボクセルの中心までの
    距離を使い、最小ピッチ刻みの離散球で近似する。

    ★**Distinct from ``vol_wall_thickness``**, which walks a single probe segment
    ``p0 -> p1`` and returns a list of crossings.  This one is a *volume*, so the
    thickness of every feature is available at once and can be histogrammed.

    Pass *spacing* ``(sz, sy, sx)`` (or a :class:`volio.VolumeMeta`) and the
    result is in **millimetres**; otherwise in voxels.  *max_radius* caps the
    search (in the same units); leave it ``None`` to derive it from the largest
    distance actually present, which costs one pass more but never saturates.
    The exterior of the volume is background. / 体積の外は背景とする。

    **Sampling bias / 標本化の偏り.** Measured peak diameters for isolated masks
    in the 1.4.x convention (ball centres shifted by half a voxel on each axis
    for the between-voxel cases) / 単独マスクの最大径の実測値（中間は各軸を半ボクセルずらした）:

    | Geometry / 形状 | Nominal / 公称 | Measured / 実測 |
    | --- | --- | --- |
    | Odd cubes and flat slabs / 奇数の立方体・平板 | 1, 3, 5, 9, 15 | 2, 4, 6, 10, 16 voxels |
    | Even cubes and slabs / 偶数の立方体・平板 | 4 | 4 voxels |
    | Ball, on voxel / 球、格子中心 | 3, 5, 9 | 2, 4, 8 voxels |
    | Ball, on voxel / 球、格子中心 | 10, 11, 16 | 10, 10, 16 voxels |
    | Ball, between voxels / 球、格子中間 | 10, 11, 16 | 8, 8, 14 voxels |
    | Slab, 2 mm thin-axis pitch / 平板 | 6, 8 | 8, 8 mm |
    | Cube, (2, 1, 1) mm pitch / 立方体 | 3 | 4 mm |

    Odd axis-aligned widths gain one voxel of the thin axis in these examples;
    even widths are unchanged. Use one voxel as a nominal uncertainty and report
    the pitch. Curved, shifted or tilted features can miss by more. Threshold
    bias, a cropped feature and a radius cap can introduce additional error.
    軸に平行な奇数幅は薄い方向に 1 ボクセル太く出て、偶数幅は上の例では変わらない。
    1 ボクセルは不確かさの目安であり、曲面・位置ずれ・傾斜では差がさらに大きくなる。

    Returns a ``(D, H, W)`` float64 volume, 0 on the background.

    Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.
    """
    if (len(vol_binary) if isinstance(vol_binary, (list, tuple)) else np.asarray(vol_binary).size) == 0:
        raise ValueError("vol_local_thickness: vol_binary is empty — pass at least one element")
    m = _as_binary(vol_binary)
    _check_voxels(m, MAX_VOXELS, "vol_local_thickness", "MAX_VOXELS")
    sp = _spacing_tuple(spacing) or (1.0, 1.0, 1.0)
    dt = ndimage.distance_transform_edt(m, sampling=sp)
    # An in-frame background face already dominates the corresponding exterior face.
    # 面全体が背景なら、その外側の面までの距離は使わない。
    for axis, (length, pitch) in enumerate(zip(m.shape, sp)):
        axis_mask = np.swapaxes(m, 0, axis)
        if axis_mask[0].any() or axis_mask[-1].any():
            indices = np.arange(length)
            face = np.sqrt(np.square(np.minimum(indices + 1, length - indices) * pitch))
            axis_distances = np.swapaxes(dt, 0, axis)
            np.minimum(axis_distances, face[:, None, None], out=axis_distances)
    largest = float(dt.max())
    if largest == 0.0:
        return np.zeros(m.shape, dtype=np.float64)
    r_top = largest if max_radius is None else float(max_radius)
    if r_top <= 0.0:
        return np.zeros(m.shape, dtype=np.float64)
    # 半径の刻みは最小ピッチ / Keep the legacy radius step of one voxel on the finest axis.
    step = min(sp)
    # ★半径は刻みの整数倍に落とす。EDT は離散球の中心で半径より少し大きい値を返すので
    #   (半径 4 の球で ~4.12)、生の最大値から刻むと直径が系統的に +0.1 ほど大きく出る。
    radii = np.arange(np.floor(r_top / step) * step, 0.0, -step, dtype=np.float64)
    out = np.zeros(m.shape, dtype=np.float64)
    for r in radii:
        centres = dt >= r
        if not centres.any():
            continue
        extent = [max(1, int(np.ceil(r / pitch))) for pitch in sp]
        z, y, x = [(np.arange(-n, n + 1) * pitch) ** 2 for n, pitch in zip(extent, sp)]
        ball = z[:, None, None] + y[None, :, None] + x <= r * r
        covered = ndimage.binary_dilation(centres, structure=ball)
        out[covered & (out == 0.0)] = 2.0 * r
    # ★膨張は前景をはみ出す(離散の球で膨らませるため)。実測で 24% 漏れ、粒度分布の
    #   生存率が 1.0 を超えた。太さは前景の量なので必ず前景で切る。
    out[~m] = 0.0
    return out


def _euler_number_18(mask):
    """Euler characteristic for foreground 18-connectivity.

    A rank-2 ``skimage.measure.euler_number`` is not implemented in 3-D.  The
    18-connected cubical complex is nevertheless small and explicit: count the
    occupied voxels, faces, and edges, then split each lattice vertex into its
    local 18-connected foreground components so corner-only contacts stay apart.

    The definition is the local ``2 x 2 x 2`` simplex/cell count in Forma 17
    (2002), pp. 183-209, Definitions 4-7 and Table 2.  That source pairs an
    18-connected foreground with an 18-prime-connected background; 18/18 is not
    one of its permissible foreground/background pairs.
    """
    m = np.asarray(mask, dtype=bool)
    p = np.pad(m, 1, mode="constant", constant_values=False)
    faces = sum((
        np.count_nonzero(p[:-1, 1:-1, 1:-1] | p[1:, 1:-1, 1:-1]),
        np.count_nonzero(p[1:-1, :-1, 1:-1] | p[1:-1, 1:, 1:-1]),
        np.count_nonzero(p[1:-1, 1:-1, :-1] | p[1:-1, 1:-1, 1:]),
    ))
    edges = sum((
        np.count_nonzero(p[:-1, :-1, 1:-1] | p[1:, :-1, 1:-1] |
                        p[:-1, 1:, 1:-1] | p[1:, 1:, 1:-1]),
        np.count_nonzero(p[:-1, 1:-1, :-1] | p[1:, 1:-1, :-1] |
                        p[:-1, 1:-1, 1:] | p[1:, 1:-1, 1:]),
        np.count_nonzero(p[1:-1, :-1, :-1] | p[1:-1, 1:, :-1] |
                        p[1:-1, :-1, 1:] | p[1:-1, 1:, 1:]),
    ))

    # Each 2x2x2 pattern at a lattice vertex contributes the number of its
    # 18-connected local pieces.  There are only 256 patterns; using a lookup
    # keeps the volume-sized operation vectorised.
    components = np.zeros(256, dtype=np.int8)
    positions = tuple(np.ndindex((2, 2, 2)))
    for code in range(256):
        parent = list(range(8))

        def find(index):
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        for a in range(8):
            if not (code >> a) & 1:
                continue
            for b in range(a):
                if ((code >> b) & 1 and
                        sum(abs(positions[a][axis] - positions[b][axis])
                            for axis in range(3)) <= 2):
                    ra, rb = find(a), find(b)
                    if ra != rb:
                        parent[ra] = rb
        components[code] = len({find(a) for a in range(8) if (code >> a) & 1})

    windows = np.lib.stride_tricks.sliding_window_view(p, (2, 2, 2))
    codes = np.zeros(windows.shape[:3], dtype=np.uint16)
    for z, y, x in positions:
        codes |= windows[..., z, y, x].astype(np.uint16) << (4 * z + 2 * y + x)
    vertices = int(components[codes].sum())
    return int(vertices - edges + faces - int(m.sum()))


def vol_euler_number(vol_binary, connectivity=26):
    """Euler characteristic of a binary volume, split into its three Betti numbers.

    ``chi = b0 - b1 + b2`` where ``b0`` counts **separate objects**, ``b1``
    counts **tunnels** (handles that pass right through) and ``b2`` counts
    **enclosed cavities**.  For porous media that split is the whole point:
    ``b1`` is open, connected porosity — the paths a fluid can take — while
    ``b2`` is closed porosity that no fluid reaches.  A single ``chi`` cannot
    tell a foam with many tunnels from one with many sealed bubbles; the three
    numbers can.

    *connectivity* is ``6``, ``18`` or ``26`` for the foreground. The background
    uses the complementary digital topology: ``26`` vs ``6`` for the first and
    last choices, and published ``18-prime`` for an 18-connected foreground.
    18-prime has the same connected-component rule as 6-connectivity (its one
    special six-voxel configuration changes the local hole complex), so cavities
    in that case are the finite 6-connected background components. The 18 Euler
    value uses an explicit cubical-complex calculation because scikit-image only
    implements 6 and 26 in 3-D.

    Definition source: Forma 17 (2002), pp. 183-209, Definitions 4-7 and
    Tables 1-2 (the permissible ``18/18-prime`` pair and its local simplex
    contributions).

    Returns ``{"euler": chi, "objects": b0, "tunnels": b1, "cavities": b2,
    "connectivity": connectivity}``.  ``b1`` is derived as ``b0 + b2 - chi``, so
    it inherits the exactness of the other three.

    HALCON's ``euler_number`` is 2-D (regions) only; there is no voxel
    equivalent. Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.
    """
    try:
        rank = ({6: 1, 18: 2, 26: 3}.get(int(connectivity))
                if float(connectivity) == int(connectivity) else None)
    except (TypeError, ValueError, OverflowError):
        rank = None
    if rank is None:
        raise ValueError("connectivity must be 6, 18 or 26, got %r" % (connectivity,))
    if np.asarray(vol_binary).size == 0:
        raise ValueError("vol_euler_number: vol_binary is empty — pass at least one element")
    m = _as_binary(vol_binary)
    _check_voxels(m, MAX_VOXELS, "vol_euler_number", "MAX_VOXELS")
    if rank == 2:
        chi = _euler_number_18(m)
    else:
        from skimage.measure import euler_number as _sk_euler
        chi = int(_sk_euler(m, connectivity=rank))
    fg = ndimage.generate_binary_structure(3, rank)
    b0 = int(ndimage.label(m, structure=fg)[1])
    # 空洞 = 体積の縁に触れていない背景成分。前景と相補の近傍で数える。
    # 18-prime の成分規則は 6 連結と同じ / 18-prime components use 6-connectivity.
    bg_rank = {1: 3, 2: 1, 3: 1}[rank]
    bg_lab, bg_n = ndimage.label(~m, structure=ndimage.generate_binary_structure(3, bg_rank))
    border = set(np.unique(np.concatenate([
        bg_lab[0].ravel(), bg_lab[-1].ravel(),
        bg_lab[:, 0].ravel(), bg_lab[:, -1].ravel(),
        bg_lab[:, :, 0].ravel(), bg_lab[:, :, -1].ravel()])))
    border.discard(0)
    b2 = int(bg_n - len(border))
    b1 = int(b0 + b2 - chi)
    if min(b0, b1, b2) < 0 or chi != b0 - b1 + b2:
        raise RuntimeError(
            "vol_euler_number: inconsistent Betti numbers for connectivity %d "
            "(chi=%d, b0=%d, b1=%d, b2=%d)" % (int(connectivity), chi, b0, b1, b2)
        )
    return {"euler": chi, "objects": b0, "tunnels": b1,
            "cavities": b2, "connectivity": int(connectivity)}


def vol_granulometry(vol_binary, radii=None, spacing=None):
    """Pore and particle size distribution from digital local thickness.

    This approximation to opening granulometry thresholds the
    :func:`vol_local_thickness` map at each diameter ``2r``. The fraction of
    foreground at or above that diameter gives the size distribution; its
    negative increment gives the mass in each interval. Discrete openings can
    give different values. For a 3-voxel cube at radii 1, 1.5, 2, this function
    gives 1, 1, 1 and discrete ball openings give 0.259, 0.704, 0.

    局所肉厚を直径 ``2r`` でしきい値処理し、残る前景の割合を求める。離散球による開処理
    とは値が異なり、幅 3 の立方体で半径 1, 1.5, 2 の場合は 1, 1, 1 に対して
    開処理では 0.259, 0.704, 0 となる。

    **Sampling bias / 標本化の偏り.** Nominal → measured diameter at the
    thickest voxel / 最大肉厚の公称値 → 実測値:

    | Geometry / 形状 | Nominal / 公称 | Measured / 実測 |
    | --- | --- | --- |
    | Odd cubes and flat slabs / 奇数の立方体・平板 | 1, 3, 5, 9, 15 | 2, 4, 6, 10, 16 voxels |
    | Even cubes and slabs / 偶数の立方体・平板 | 4 | 4 voxels |
    | Ball, on voxel / 球、格子中心 | 3, 5, 9 | 2, 4, 8 voxels |
    | Ball, on voxel / 球、格子中心 | 10, 11, 16 | 10, 10, 16 voxels |
    | Ball, half-voxel shift on all axes / 球、全軸を半ボクセルずらす場合 | 10, 11, 16 | 8, 8, 14 voxels |
    | Slab, 2 mm thin-axis pitch / 平板 | 6, 8 | 8, 8 mm |
    | Cube, (2, 1, 1) mm pitch / 立方体 | 3 | 4 mm |

    *radii* are in the units of *spacing* (millimetres when *spacing* is given,
    voxels otherwise); when provided, they must be one-dimensional, finite and
    non-negative. Their order and duplicate values are retained for compatibility
    with the 1.2.5 result contract.
    Leave it ``None`` for ``min(spacing)``-steps up to the largest thickness
    present.  Returns ``{"sizes": [...], "surviving_fraction":
    [...], "density": [...], "mean_size": float, "d50": float,
    "units": "mm"|"voxel", "diameter_uncertainty": float}``.
    Sizes are **diameters** (``2r``). ``diameter_uncertainty`` gives the nominal
    one-voxel diameter uncertainty in the same units, using the coarsest pitch
    when spacing is anisotropic. Geometry and sampling phase can cause larger
    errors, as the shifted balls illustrate.
    ``diameter_uncertainty`` は直径の不確かさの目安で、同じ単位で 1 ボクセル分
    （異方性では最大ピッチ）を返す。形状や標本化の位相によって差はさらに大きくなる。

    **Applicability.** (1) A distribution is only as good as the threshold that
    made the binary volume — report it.  (2) Features touching the volume border
    are truncated and bias the distribution downward; crop or state it.
    (3) ``d50`` is the median of foreground local-thickness values; it is not
    quantised to or interpolated from the requested radius steps.

    HALCON has no granulometry operator.

    Empty input (``vol_binary`` with 0 elements) raises ``ValueError``.
    """
    sp = _spacing_tuple(spacing)
    if radii is not None:
        radii = np.asarray(radii, dtype=np.float64)
        if not np.isfinite(radii).all() or (radii < 0.0).any():
            raise ValueError("radii must be finite and non-negative")
    if (len(vol_binary) if isinstance(vol_binary, (list, tuple)) else np.asarray(vol_binary).size) == 0:
        raise ValueError("vol_granulometry: vol_binary is empty — pass at least one element")
    m = _as_binary(vol_binary)
    units = "mm" if sp else "voxel"
    diameter_uncertainty = max(sp) if sp else 1.0
    th = vol_local_thickness(m, spacing=sp)          # 直径
    fg = th[m > 0]
    if fg.size == 0:
        return {"sizes": [], "surviving_fraction": [], "density": [],
                "mean_size": 0.0, "d50": 0.0, "units": units,
                "diameter_uncertainty": diameter_uncertainty}
    step = min(sp) if sp else 1.0
    if radii is None:
        # ★最大厚さの**次の刻みまで**伸ばす。ここで止めると一番太い特徴の質量が
        #   一度も消えず、分布から丸ごと落ちる(実測: 体積の 71% が欠け、平均径が
        #   18.0 のところ 15.1 になった)。
        radii = np.arange(step, float(fg.max()) / 2.0 + 2.0 * step, step, dtype=np.float64)
    radii = np.asarray(radii, dtype=np.float64)
    sizes = 2.0 * radii
    # F(s) = 厚さが s 以上の前景の割合(1 から 0 へ単調減少)
    surv = np.array([float((fg >= s).sum()) / fg.size for s in sizes])
    # 密度は「区間 [sizes[i], sizes[i+1]) に入る質量」なので、**下側の径**に帰属させる。
    # 上側に付けると 1 段分だけ太く報告してしまう。
    dens = surv[:-1] - surv[1:]
    # 平均径と D50 は**厚さの体積から直接**求める —— ビン分けの誤差を混ぜない。
    mean = float(fg.mean())
    d50 = float(np.median(fg))
    return {"sizes": sizes.tolist(), "surviving_fraction": surv.tolist(),
            "density": dens.tolist(), "mean_size": mean, "d50": d50,
            "units": units, "diameter_uncertainty": diameter_uncertainty}


#: 3-D 構造テンソルが「向きを持っている」と言える下限(跡に対する相対量)。
#: ★一様なブロックでは勾配が丸め屑しか残らず、固有値分解はその屑から**任意の向き**を
#: 返す。絶対値の床は輝度スケールに依存するので、必ず相対量で切る。
_VOL_ST_FLOOR = 1e-6


def vol_orientation_coherence(vol, sigma=1.0, rho=3.0):
    """How strongly the local structure points **one way** (3-D structure tensor).

    Builds ``J = G_rho * (grad I)(grad I)^T`` and returns

        (l1 - l3) / (l1 + l2 + l3),   l1 >= l2 >= l3

    in ``[0, 1]``: ``1`` where one direction dominates (a fibre, a lamella edge,
    a crack face), ``0`` where the gradient is isotropic (a uniform block, white
    noise) or where two directions are equally strong.  *sigma* smooths before
    differentiating (so noise is not differentiated into structure); *rho* is the
    integration width — make it larger than the spacing of the structure you are
    measuring.

    **HALCON computes this tensor and throws it away**: ``coherence_enhancing_diff``
    uses it to steer a diffusion but exposes neither the orientation nor the
    coherence.  Returning the measurement is the point of this operator.

    **Applicability.** (1) ``rho`` too small collapses the tensor to rank 1 and
    the answer sticks at 1 everywhere — that is *not* perfect alignment, it is a
    failure to measure.  (2) Two fibre families crossing at equal strength read
    as 0, indistinguishable from a uniform block; pair it with ``vol_local_std``
    to tell "no direction" from "no structure".  (3) Voxels whose tensor trace is
    below ``1e-6`` of the volume maximum return 0.

    Returns a ``(D, H, W)`` float64 volume in ``[0, 1]``. A singleton axis
    has no measurable derivative and contributes a zero gradient component;
    axes of length two use the first-order finite difference supported there.
    """
    raw = np.asarray(vol)
    if raw.ndim != 3:
        raise ValueError("vol_orientation_coherence expects a (D, H, W) volume, "
                         "got shape %r" % (raw.shape,))
    x = _require_volume(vol, op="vol_orientation_coherence")
    if x.size == 0:
        # 空の体積は測れない。黙って空を返さず断る(長さ 1 の軸は 1.2.8 から受け付ける)。
        raise ValueError("vol_orientation_coherence: empty volume of shape %r has nothing "
                         "to measure" % (x.shape,))
    _check_voxels(x, MAX_VOXELS, "vol_orientation_coherence", "MAX_VOXELS")
    sigma = require_positive_finite(sigma, "sigma", "vol_orientation_coherence")
    rho = require_positive_finite(rho, "rho", "vol_orientation_coherence")
    g = ndimage.gaussian_filter(x, sigma)
    gradients = tuple(np.zeros_like(g) if g.shape[axis] < 2
                      else np.gradient(g, axis=axis)
                      for axis in range(3))
    gz, gy, gx = gradients
    comp = {}
    for na, a_ in (("z", gz), ("y", gy), ("x", gx)):
        for nb, b_ in (("z", gz), ("y", gy), ("x", gx)):
            if na + nb in comp or nb + na in comp:
                continue
            comp[na + nb] = ndimage.gaussian_filter(a_ * b_, rho)
    j = np.empty(x.shape + (3, 3), dtype=np.float64)
    idx = {"z": 0, "y": 1, "x": 2}
    for key, val in comp.items():
        i, k = idx[key[0]], idx[key[1]]
        j[..., i, k] = val
        j[..., k, i] = val
    w = np.linalg.eigvalsh(j)                 # 昇順 l3 <= l2 <= l1
    tr = w.sum(axis=-1)
    scale = float(np.max(tr)) if tr.size else 0.0
    floor = max(np.finfo(np.float64).tiny, _VOL_ST_FLOOR * scale)
    coh = (w[..., 2] - w[..., 0]) / np.maximum(tr, floor)
    return np.ascontiguousarray(np.where(tr <= floor, 0.0, np.clip(coh, 0.0, 1.0)),
                                dtype=np.float64)
