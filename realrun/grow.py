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

from . import family as FM
from .morph import dilate
from .runset import RunSet, complement, difference, intersection, union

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
    regs = list(F)
    if not regs:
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
    taken = regs[0]
    for r in regs[1:]:
        taken = union(taken, r, native=native)
    front = list(regs)
    n = 0
    while iterations is None or n < iterations:
        reach = []
        seen = multi = None
        for fr in front:
            if not len(fr):
                reach.append(fr)
                continue
            d = dilate(fr, se, native=native)
            if allowed is not None:
                d = intersection(d, allowed, native=native)
            d = difference(d, taken, native=native)
            reach.append(d)
            if not len(d):
                continue
            if seen is None:
                seen = d
            else:
                both = intersection(seen, d, native=native)
                if len(both):
                    multi = both if multi is None else union(multi, both, native=native)
                seen = union(seen, d, native=native)
        if seen is None:
            break
        if multi is not None:
            reach = [difference(d, multi, native=native) if len(d) else d for d in reach]
        regs = [union(r, d, native=native) if len(d) else r for r, d in zip(regs, reach)]
        taken = union(taken, seen, native=native)
        front = reach
        n += 1
    out = [r.with_extent(F.extent) for r in regs]
    return FM.RunFamily.from_runsets(out, ndim=F.ndim)


def influence_zones(F, mask=None, connectivity=4, *, native="auto"):
    """:func:`expand_regions` until nothing changes: every free allowed point joins the
    element that reaches it first, points reached by two at once stay free."""
    return expand_regions(F, mask, None, connectivity, native=native)
