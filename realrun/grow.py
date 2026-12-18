"""Growing the regions of a family into the space around them, on real runs.

:func:`expand_regions` grows every element of a family one step at a time (a 4- or
8-neighbour dilation) into the allowed space that no element holds yet.  A point that
two or more elements reach in the same step goes to none of them and stays free for
good, so neighbouring elements meet along an empty line.  Each step dilates only what
the elements gained in the step before, so the cost follows the growing front, not the
whole regions.  :func:`influence_zones` grows until nothing changes: inside the allowed
space this splits the free points by which element reaches them first.
"""

from __future__ import annotations

import numpy as np

from . import family as FM
from .morph import dilate
from .runset import _I64_SAFE, RunSet, _normalize, complement, difference, intersection, union

__all__ = ["expand_regions", "influence_zones"]


def _step_element(ndim, connectivity):
    from .se import box, cross
    radii = (1,) * (ndim - 1) + (1.0,)
    if connectivity in (None, 4) or (ndim != 2 and connectivity == 2 * ndim):
        return cross(radii)
    if connectivity == 8 or (ndim != 2 and connectivity == 3 ** ndim - 1):
        return box(radii)
    raise ValueError("connectivity must be 4 or 8 in 2-D (%d or %d in %d-D), got %r"
                     % (2 * ndim, 3 ** ndim - 1, ndim, connectivity))


def expand_regions(F, mask=None, iterations=None, connectivity=4, *, native="auto"):
    """Grow every element of the family ``F`` step by step into the free points of
    ``mask`` (default: the family's extent).

    One step adds to an element the free allowed points next to it (``connectivity`` 4:
    the axis neighbours, 8: all neighbours; in n-D ``2n`` or ``3**n - 1``).  A point
    reached by two or more elements in the same step is given to none of them and is
    never filled later.  ``iterations=None`` grows until nothing changes.  Points of
    ``F`` outside ``mask`` stay where they are.  Without ``mask`` and extent only a
    finite ``iterations`` is allowed.  Returns a family of the same length.
    """
    if not FM.is_family(F):
        raise TypeError("expand_regions takes a region family (family_of(X) for one "
                        "region)")
    if iterations is not None and (int(iterations) != iterations or iterations < 0):
        raise ValueError("iterations must be a whole number >= 0 or None, got %r"
                         % (iterations,))
    if not F.count():
        return F
    if mask is not None:
        if FM.is_family(mask):
            FM.refuse("expand_regions mask")
        if not isinstance(mask, RunSet) or mask.ndim != F.ndim:
            raise TypeError("mask must be a single region with the family's ndim")
        allowed = mask
    elif F.extent is not None:
        allowed = complement(RunSet.empty(F.ndim, extent=F.extent, frame=F.frame,
                                          quantum=F.quantum))
    elif iterations is None:
        raise ValueError("expand_regions needs a mask, an extent or a finite iterations")
    else:
        allowed = None
    se = _step_element(F.ndim, connectivity)
    each = {"family": "each", "native": native}
    # A free point next to the front of step n can only have been taken in step n or
    # n - 1 (or be a shared point, which never grows): a point taken earlier would have
    # reached it before.  So only the last two fronts and the shared points are checked,
    # and the cost of a step follows the size of the front, not of the regions.
    shared = RunSet.empty(F.ndim, extent=F.extent, frame=F.frame, quantum=F.quantum)
    prev = cur = FM.union_all(F, native)
    front = F
    parts = [F]
    n = 0
    while iterations is None or n < iterations:
        d = dilate(front, se, **each)
        if allowed is not None:
            d = intersection(d, allowed, **each)
        near = union(union(prev, cur, native=native), shared, native=native)
        d = difference(d, near, **each)
        if not d.run_count():
            break
        multi = _shared(d)
        if len(multi):
            d = difference(d, multi, **each)
            shared = union(shared, multi, native=native)
        prev, cur = cur, FM.union_all(d, native)
        parts.append(d)
        front = d
        n += 1
    return F if len(parts) == 1 else _merge(F, parts, native)


def _shared(F):
    """Points held by two or more elements of ``F``."""
    space = FM._space_of(F)
    keys = FM.K.encode(F.coords, space)
    k, s, e = FM._sweep([(keys, F.ustarts, F.uends, 1)], lambda c: c >= 2)
    return RunSet._finish(F.ndim, k, s, e, space, F.frame, F.quantum, F.extent,
                          normalized=True)


def _merge(F, parts, native):
    """Element-wise union of families of equal length whose elements do not overlap,
    in one sort instead of one union per step."""
    space = FM._space_of(*parts)
    S = max(space.size, 1)
    if F.count() * S >= _I64_SAFE:     # pragma: no cover - astronomically large
        raise ValueError("family too large for one composite key space")
    elem = np.concatenate([P.elem for P in parts])
    key = np.concatenate([FM.K.encode(P.coords, space) for P in parts])
    s = np.concatenate([P.ustarts for P in parts])
    e = np.concatenate([P.uends for P in parts])
    k, s, e = _normalize(elem.astype(np.int64) * S + key, s, e)
    return FM._build(FM._meta(F), F.count(), k // S, FM.K.decode(k % S, space), s, e,
                     native)


def influence_zones(F, mask=None, connectivity=4, *, native="auto"):
    """:func:`expand_regions` until nothing changes: every free allowed point joins the
    element that reaches it first, points reached by two at once stay free."""
    return expand_regions(F, mask, None, connectivity, native=native)
