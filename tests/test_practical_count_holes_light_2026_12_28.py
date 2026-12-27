"""Independent review of 1.3.8 (REV138D): holes and uneven light in the count. The truth is the drawing, exact arithmetic or a closed formula."""
import numpy as np
import pytest

from fullseye.practical import count

Y, X = np.ogrid[:142, :186]


def disc(y, x, r):
    return (Y - y) ** 2 + (X - x) ** 2 <= r * r


def photo(front, ramp=0.0):
    return (43 + 153 * front + ramp * (X / 185 - 0.5)) / 255


FIVE = [(31, 29), (31, 84), (31, 138), (100, 55), (100, 124)]


@pytest.mark.parametrize("settings", [{}, {"holes": "keep"}, {"holes": "fill"}])
@pytest.mark.parametrize("radius", [2, 4, 7])
def test_a_perforated_part_never_passes_a_rule_without_holes(settings, radius):
    front = np.logical_or.reduce([disc(y, x, 17) for y, x in FIVE]) & ~disc(*FIVE[1], radius)
    r = count.run(photo(front), accept="holes == 0", **settings)
    at = int(r["labels"][31 + 12, 84])
    assert r["verdict"][at] in ("bad", "unclear")
    assert r["count"] == 5 and r["good"] == 4


def test_a_hole_with_a_thin_wall_at_the_edge_does_not_pass():
    front = np.logical_or.reduce([disc(y, x, 17) for y, x in FIVE]) & ~disc(31, 84 + 11, 4)      # 2 pixels of wall
    r = count.run(photo(front), accept="holes == 0")
    assert r["verdict"][int(r["labels"][31, 84])] in ("bad", "unclear") and r["good"] == 4


def test_a_wide_grey_mark_is_no_hole():
    front = np.logical_or.reduce([disc(y, x, 17) for y, x in FIVE]) - 0.3 * disc(*FIVE[1], 5)
    assert count.run(photo(front), accept="holes == 0")["good"] == 5


def test_a_part_that_passes_only_with_its_hole_filled_is_not_called_good():
    solid = int(disc(31, 84, 17).sum())
    front = np.logical_or.reduce([disc(y, x, 17) for y, x in FIVE]) & ~disc(*FIVE[1], 6)
    r = count.run(photo(front), accept="area > %d" % (solid - 40))
    assert r["verdict"][int(r["labels"][31, 84])] == "unclear" and r["good"] == 4
    assert "filled" in [w["code"] for w in r["warnings"]]


def test_washers_are_still_judged_by_their_outer_shape():
    front = np.logical_or.reduce([disc(y, x, 17) & ~disc(y, x, 6) for y, x in FIVE])
    r = count.run(photo(front), accept="circularity > 0.8")
    assert r["count"] == r["good"] == 5
    r = count.run(photo(front), accept="holes == 1")
    assert r["count"] == r["good"] == 5


def test_touching_parts_with_a_central_hole_are_cut_and_seen():
    front = (disc(60, 60, 20) | disc(60, 98, 20)) & ~disc(60, 60, 5) & ~disc(60, 98, 5)
    r = count.run(photo(front), accept="holes == 0", split=4)
    assert r["count"] == 2 and r["good"] == 0


@pytest.mark.parametrize("ramp", [-73, 73])
def test_uneven_light_rejects_no_equal_disc(ramp):
    r = count.run(photo(np.logical_or.reduce([disc(y, x, 15) for y, x in FIVE]), ramp))
    assert r["count"] == 5 and r["bad"] == 0


def test_under_even_light_a_smaller_part_is_still_found():
    spots = [(y, x) for y in (31, 100) for x in (29, 75, 121, 160)]
    radius = [15, 15.3, 14.8, 15.1, 14.9, 15.2, 15, 12]
    r = count.run(photo(np.logical_or.reduce([disc(y, x, q) for (y, x), q in zip(spots, radius)])))
    assert r["verdict"][int(r["labels"][100, 160])] == "bad" and r["bad"] == 1
