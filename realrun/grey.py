# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Image with a Domain, and grey morphology inside the Domain (box or flat element).

An image with a Domain is a numpy grey array plus a :class:`~realrun.runset.RunSet`
region of the same run type.  The Domain's extent is the array box ``((0, n0), ...)`` and
its endpoints must lie on pixel boundaries (a real-endpoint Domain is snapped explicitly
with ``RunSet.snap(rule)`` first).

Grey dilation (erosion) with the box of half-widths ``radii``:
``out(p) = max (min) of img over (p + box) ∩ Domain``.  Pixels outside the Domain are
never read (``-inf`` for dilation, ``+inf`` for erosion).

Border rule, the same as binary morphology: grey morphology *ignores* what lies outside
the Domain (and the array), and binary erosion of a region ignores what lies outside its
extent.  So thresholding commutes with grey dilation
(``{dilate_D f >= t} == dilate({f >= t} & D) & D``) and, when the Domain is the whole
array box ``E`` (the binary extent), with grey erosion (``{erode_D f >= t} ==
erode({f >= t})``).  For a smaller Domain the binary erosion still reads ``E - D`` as
background; filling it gives the exact form ``{erode_D f >= t} == erode({f >= t} | (E - D))
& D``.

Algorithm (numpy reference, separable):

1. supports: the output Domain ``O`` dilated by the box part of the axes still to come;
   the last-axis pass works on ``O ⊕ (leading box)``, each leading pass on a smaller one,
   all computed as run dilations;
2. last-axis pass: van Herk / Gil-Werman over the support runs only (each run with its
   ``r`` margins packed into one 1-D buffer, ``-inf`` outside the Domain or the array);
3. leading-axis passes (one per axis, last leading axis first): on the support runs only,
   reading ``2r + 1`` rows per point (the memo's P-5);
4. the result is written on ``O``.

Output Domain (PROVISIONAL): ``out_domain`` defaults to the input Domain (G-1).  Pixels
outside the output Domain keep their input values.  A point of ``O`` whose window holds
no Domain pixel gets ``-inf`` (``+inf`` for erosion); with ``O`` = input Domain this cannot
happen.
"""
from __future__ import annotations

import numpy as np

from . import _native
from . import se as S
from .morph import dilate
from .runset import RunSet, _units_per_pixel


class DomainImage:
    """``values`` (ndarray) and ``domain`` (RunSet over the array box)."""

    def __init__(self, values, domain=None):
        v = np.asarray(values)
        if v.ndim < 1:
            raise ValueError("values need at least one axis")
        if domain is None:
            domain = RunSet.full(tuple((0, n) for n in v.shape))
        _check_domain(domain, v.shape)
        self.values = v
        self.domain = domain

    @property
    def shape(self):
        return self.values.shape

    def masked(self, fill=np.nan):
        """Dense copy with ``fill`` outside the Domain (for display / comparison)."""
        out = np.array(self.values, np.float64, copy=True)
        out[~self.domain.to_dense()] = fill
        return out


def get_domain(img: DomainImage) -> RunSet:
    """The image's Domain (a run set over the array box)."""
    return img.domain


def full_domain(img: DomainImage) -> DomainImage:
    """Same values with the whole array box as Domain."""
    return DomainImage(img.values)


def reduce_domain(img: DomainImage, region: RunSet) -> DomainImage:
    """Same values with the Domain ``domain & region``.  ``region`` must lie on pixel
    boundaries (snap a real-endpoint region with ``RunSet.snap(rule)`` first); its extent
    must be the array box or none."""
    if not isinstance(region, RunSet):
        raise TypeError("region must be a RunSet")
    box = tuple((0, int(n)) for n in img.shape)
    if region.extent is None:
        region = region.with_extent(box)
    if not region.on_pixel_boundaries():
        raise ValueError("region endpoints are not on pixel boundaries; snap it with "
                         "RunSet.snap(rule) first")
    region = _same_lattice(region, img.domain.quantum)
    return DomainImage(img.values, img.domain & region)


def change_domain(img: DomainImage, region: RunSet) -> DomainImage:
    """Same values with ``region`` as Domain (clipped to the array box; pixel
    boundaries required as for :func:`reduce_domain`)."""
    return reduce_domain(full_domain(img), region)


def crop_domain(img: DomainImage) -> DomainImage:
    """Values cut to the Domain's bounding box, with the Domain moved to match (the
    box's corner becomes the origin).  An empty Domain gives an empty image."""
    D = img.domain
    if not len(D):
        return DomainImage(img.values[tuple(slice(0, 0) for _ in img.shape)])
    bb = D.bbox()
    lo = [int(a) for a, _ in bb]
    hi = [int(np.ceil(b)) for _, b in bb]
    vals = img.values[tuple(slice(a, b) for a, b in zip(lo, hi))]
    moved = D.translate(tuple(-v for v in lo)).with_extent(None)
    return DomainImage(vals, moved.with_extent(tuple((0, b - a) for a, b in zip(lo, hi))))


def _check_domain(domain, shape):
    if not isinstance(domain, RunSet):
        raise TypeError("domain must be a RunSet")
    box = tuple((0, int(n)) for n in shape)
    if domain.ndim != len(shape) or domain.extent is None:
        raise ValueError("domain must have an extent equal to the array box %r" % (box,))
    ext = tuple((int(lo), int(hi)) if float(lo) == int(lo) and float(hi) == int(hi)
                else (lo, hi) for lo, hi in domain.extent)
    if ext != box:
        raise ValueError("domain extent %r != array box %r" % (domain.extent, box))
    if not domain.on_pixel_boundaries():
        raise ValueError("domain endpoints are not on pixel boundaries; snap it with "
                         "RunSet.snap(rule) first")


def _same_lattice(R: RunSet, q) -> RunSet:
    """``R`` with its endpoints in the lattice of quantum ``q`` (exact: ``R`` is on pixel
    boundaries, and every quantum divides one pixel)."""
    if R.quantum == q:
        return R
    ur, u = _units_per_pixel(R.quantum), _units_per_pixel(q)
    out = RunSet(R.ndim, R.keys, R.ustarts // ur * u, R.uends // ur * u, R.space, R.frame,
                 q, R.extent, ptr=R.row_ptr)
    out._pix = True
    return out


def _pixel_runs(R: RunSet):
    upp = _units_per_pixel(R.quantum)
    return R.keys, R.ustarts // upp, R.uends // upp


def _flat_index(keys, ps, pe, W):
    lens = pe - ps
    total = int(lens.sum()) if len(lens) else 0
    if total == 0:
        return np.zeros(0, np.int64), lens
    first = keys * W + ps
    start_of = np.cumsum(lens) - lens
    idx = np.repeat(first - start_of, lens) + np.arange(total, dtype=np.int64)
    return idx, lens


def _vhgw_runs(V0, keys, ps, pe, W, r):
    """Max over ``[x - r, x + r]`` of the flat array V0 (row length W) at every pixel of
    the runs; one vectorised van Herk / Gil-Werman pass over all padded runs."""
    lens = pe - ps
    seg = lens + 2 * r
    total = int(seg.sum())
    seg_start = np.cumsum(seg) - seg
    pos = np.repeat(ps - r - seg_start, seg) + np.arange(total, dtype=np.int64)  # x coords
    rowk = np.repeat(keys, seg)
    ok = (pos >= 0) & (pos < W)
    buf = np.full(total, -np.inf)
    buf[ok] = V0[rowk[ok] * W + pos[ok]]
    k = 2 * r + 1
    nb = -(-total // k)
    pad = np.full(nb * k + k, -np.inf)
    pad[:total] = buf
    blocks = pad[:nb * k].reshape(nb, k)
    g = np.maximum.accumulate(blocks, axis=1).reshape(-1)
    h = np.maximum.accumulate(blocks[:, ::-1], axis=1)[:, ::-1].reshape(-1)
    g = np.concatenate([g, np.full(k, -np.inf)])
    # centre indices inside each padded segment: seg_start + r + j, j < len
    cidx = np.repeat(seg_start + r, lens) + (np.arange(int(lens.sum()), dtype=np.int64)
                                             - np.repeat(np.cumsum(lens) - lens, lens))
    a = cidx - r
    return np.maximum(h[a], g[a + k - 1])


def _grey(values, domain, radii, out_domain, erode, use_native="auto"):
    v = np.asarray(values)
    if v.dtype != np.float64 and not (use_native in (True, "auto") and v.dtype == np.float32):
        v = v.astype(np.float64)
    _check_domain(domain, v.shape)
    O = domain if out_domain is None else out_domain
    _check_domain(O, v.shape)
    radii = tuple(radii)
    if (len(radii) != v.ndim or any(isinstance(r, (bool, np.bool_)) for r in radii)
            or any(not float(r).is_integer() or r < 0 for r in radii)):
        raise ValueError("radii need one non-negative integer per axis")
    radii = tuple(int(r) for r in radii)
    if v.dtype.kind == "f" and np.isnan(v).any() and (
            np.isnan(v) & domain.to_dense(native="off")).any():
        # max/min have no single answer with NaN (numpy spreads it, a comparison drops it)
        raise ValueError("values inside the Domain must not be NaN")
    # A window of half-width n - 1 already spans the whole axis of length n, so larger
    # radii give the same result; clamping keeps the buffers the size of the array.
    radii = tuple(min(r, max(int(n) - 1, 0)) for r, n in zip(radii, v.shape))
    shape = v.shape
    W = shape[-1]
    lead = shape[:-1]
    nlead = len(lead)
    lead_r = radii[:-1]
    rx = radii[-1]
    native = ((use_native is True or use_native == "auto") and _native.available()
              and 1 <= nlead <= 8)
    if use_native is True and not native:
        raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
    info = {"native": bool(native), "support_pixels": []}

    # supports: O dilated by the box over the leading axes not yet processed
    def support(upto):          # leading axes 0..upto-1 still to come
        if not any(lead_r[:upto]):
            return O
        rad = tuple(lead_r[:upto]) + (0,) * (nlead - upto) + (0,)
        return dilate(O, S.box(rad), path="runs", native="auto" if native else "off")

    if native:
        upp = _units_per_pixel(domain.quantum)
        # The C passes read every run set in the input Domain's lattice units.
        O_in = O
        O = _same_lattice(O, domain.quantum)
        sups = [None] * (nlead + 1)
        sups[nlead] = support(nlead)
        for a in range(nlead):
            if lead_r[a]:
                sups[a] = support(a)
        # the output starts as a float64 copy of the input; the C passes read the values
        # from it too (all reads come before the writes on the output Domain)
        out = _native.float64_copy(v)
        csr = []
        for s in sups:
            if s is None:
                csr.append(None)
            else:
                csr.append((s.row_ptr, s.ustarts, s.uends))
        _native.grey(out, lead, W, upp, (domain.row_ptr, domain.ustarts, domain.uends), csr,
                     (O.row_ptr, O.ustarts, O.uends), radii, erode, out)
        info["support_pixels"] = [int(np.sum(s.uends - s.ustarts)) // upp
                                  for s in sups if s is not None]
        return out, O_in, info

    v = np.asarray(v, np.float64)
    if erode:
        v = -v
    N = v.size
    flatv = np.ascontiguousarray(v).reshape(-1)
    dk, ds, de = _pixel_runs(domain)
    Sx = support(nlead)
    sk, ss, se_ = _pixel_runs(Sx)
    sidx, _ = _flat_index(sk, ss, se_, W)
    info["support_pixels"].append(int(sidx.size))
    cur = np.full(N, -np.inf)
    V0 = np.full(N, -np.inf)
    didx, _ = _flat_index(dk, ds, de, W)
    V0[didx] = flatv[didx]
    if sidx.size:
        cur[sidx] = _vhgw_runs(V0, sk, ss, se_, W, rx) if rx else V0[sidx]
    strides = [1] * nlead
    for a in range(nlead - 2, -1, -1):
        strides[a] = strides[a + 1] * lead[a + 1]
    for a in range(nlead - 1, -1, -1):
        r = lead_r[a]
        if r == 0:
            continue
        Sa = support(a)
        sk, ss, se_ = _pixel_runs(Sa)
        nxt = np.full(N, -np.inf)
        idx, lens = _flat_index(sk, ss, se_, W)
        if idx.size:
            ca = np.repeat((sk // strides[a]) % lead[a], lens)
            acc = np.full(idx.size, -np.inf)
            step = strides[a] * W
            for t in range(-r, r + 1):
                ok = (ca + t >= 0) & (ca + t < lead[a])
                src = np.where(ok, idx + t * step, 0)
                acc = np.maximum(acc, np.where(ok, cur[src], -np.inf))
            nxt[idx] = acc
        info["support_pixels"].append(int(idx.size))
        cur = nxt
    out = np.array(v, np.float64, copy=True).reshape(-1)
    ok_, ol_, oh_ = _pixel_runs(O)
    oidx, _ = _flat_index(ok_, ol_, oh_, W)
    out[oidx] = cur[oidx]
    out = out.reshape(shape)
    if erode:
        out = -out
    return out, O, info


def _forward_max(g, k):
    """``out[..., x] = max g[..., x : x + k]`` (``-inf`` past the end); van Herk / Gil-Werman
    along the last axis of a dense array."""
    W = g.shape[-1]
    if k == 1:
        return g.copy()
    nb = -(-W // k)
    pad = np.full(g.shape[:-1] + (nb * k + k,), -np.inf)
    pad[..., :W] = g
    blocks = pad[..., :nb * k].reshape(g.shape[:-1] + (nb, k))
    pre = np.maximum.accumulate(blocks, axis=-1).reshape(g.shape[:-1] + (nb * k,))
    suf = np.maximum.accumulate(blocks[..., ::-1], axis=-1)[..., ::-1].reshape(
        g.shape[:-1] + (nb * k,))
    pre = np.concatenate([pre, np.full(g.shape[:-1] + (k,), -np.inf)], axis=-1)
    x = np.arange(W)
    return np.maximum(suf[..., x], pre[..., x + k - 1])


def _shift(a, off, fill):
    """``out[p] = a[p + off]`` on the leading axes (``fill`` outside the array)."""
    out = np.full(a.shape, fill)
    src, dst = [], []
    for o, n in zip(off, a.shape):
        o = int(o)
        if abs(o) >= n:
            return out
        src.append(slice(max(o, 0), n + min(o, 0)))
        dst.append(slice(max(-o, 0), n - max(o, 0)))
    out[tuple(dst)] = a[tuple(src)]
    return out


def _grey_flat(values, domain, se, out_domain, erode, use_native):
    """Grey dilation (erosion) by a flat integer element in row form (numpy):
    ``max_{b in B} f(p - b)`` (``min_{b in B} f(p + b)``) over the Domain."""
    v = np.asarray(values)
    _check_domain(domain, v.shape)
    O = domain if out_domain is None else out_domain
    _check_domain(O, v.shape)
    if se.ndim != v.ndim:
        raise ValueError("the element has %d axes, the image %d" % (se.ndim, v.ndim))
    if not se.is_integer():
        raise ValueError("grey morphology needs an integer element")
    if use_native is True:
        raise ValueError("the native grey engine takes boxes (radii); this element runs "
                         "in numpy")
    v = np.asarray(v, np.float64)
    D = domain.to_dense(native="off")
    if np.isnan(v[D]).any():
        raise ValueError("values inside the Domain must not be NaN")
    g = np.where(D, -v if erode else v, -np.inf)
    off, lo, hi = se.rows()
    if not erode:                       # dilation reads f(p - b): the reflected element
        off, lo, hi = -off, -hi, -lo
    lo = np.floor(lo).astype(np.int64)
    hi = np.floor(hi).astype(np.int64)
    W = v.shape[-1]
    L = int(max(0, -lo.min())) if len(lo) else 0
    gp = np.full(v.shape[:-1] + (W + L + (int(max(0, hi.max())) if len(hi) else 0),), -np.inf)
    gp[..., L:L + W] = g                # -inf around the image: windows clipped at the edge
    acc = np.full(v.shape, -np.inf)
    cache = {}
    for o, a, b in zip(off, lo, hi):
        k = int(b - a + 1)
        if k not in cache:
            cache[k] = _forward_max(gp, k)
        # M[..., x] = max g[..., x + a : x + b + 1] = S[..., L + x + a]
        s0 = L + int(a)
        M = cache[k][..., s0:s0 + W]
        np.maximum(acc, _shift(M, o, -np.inf), out=acc)
    out = v.copy()
    Od = O.to_dense(native="off")
    out[Od] = -acc[Od] if erode else acc[Od]
    return out, O, {"native": False, "element": se.name}


def _run(img, radii, out_domain, erode, native):
    use = (native if native != "on" else True) if native != "off" else False
    if isinstance(radii, S.StructElem):
        return _grey_flat(img.values, img.domain, radii, out_domain, erode, use)
    return _grey(img.values, img.domain, radii, out_domain, erode, use_native=use)


def grey_dilate(img, radii, *, out_domain=None, native="auto", info=None) -> DomainImage:
    """Grey dilation of a :class:`DomainImage` by a box with half-widths ``radii``, or by a
    flat integer element (a :class:`~realrun.se.StructElem` such as :func:`realrun.disc`
    or :func:`realrun.ball`: ``out(p) = max over b of img(p - b)`` inside the Domain; the
    numpy engine, also when C is present)."""
    vals, O, rec = _run(img, radii, out_domain, False, native)
    if info is not None:
        info.clear()
        info.update(rec)
    return DomainImage(vals, O)


def grey_erode(img, radii, *, out_domain=None, native="auto", info=None) -> DomainImage:
    """Grey erosion (min over the box, or over a flat element ``img(p + b)``, inside the
    Domain)."""
    vals, O, rec = _run(img, radii, out_domain, True, native)
    if info is not None:
        info.clear()
        info.update(rec)
    return DomainImage(vals, O)


def grey_opening(img, radii, **kw) -> DomainImage:
    """Grey erosion followed by grey dilation / グレイ侵食に続けてグレイ膨張する。

    Both stages use the same box half-widths or flat integer element and the
    same keyword arguments as :func:`grey_erode` and :func:`grey_dilate`.
    両段で同じ半幅または平坦な整数構造要素を使い、キーワード引数も両段に渡す。
    """
    return grey_dilate(grey_erode(img, radii, **kw), radii, **kw)


def grey_closing(img, radii, **kw) -> DomainImage:
    """Grey dilation followed by grey erosion / グレイ膨張に続けてグレイ侵食する。

    Both stages use the same box half-widths or flat integer element and the
    same keyword arguments as :func:`grey_dilate` and :func:`grey_erode`.
    両段で同じ半幅または平坦な整数構造要素を使い、キーワード引数も両段に渡す。
    """
    return grey_erode(grey_dilate(img, radii, **kw), radii, **kw)
