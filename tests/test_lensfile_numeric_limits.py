# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""極端な数値のレンズファイル / Lens files with extreme numbers are refused with the line, never with OverflowError."""

import math
import re
from pathlib import Path

import pytest

import lensfile as LF
import lenssolve as LS
import raytrace as RT
import raytrace3d as R3

DATA = Path(__file__).parent / "data" / "lensfile"
BREAK_FILES = sorted(p.name for p in DATA.glob("cb_*.zmx"))
INF = math.inf


def _lines(name):
    return (DATA / name).read_text(encoding="utf-8").splitlines()


def _stop_curvature(lines):
    """Index of the CURV line of the stop surface: the surface whose aperture is known to the first trace."""
    start = None
    for i, x in enumerate(lines):
        if x.startswith("SURF"):
            start = i
        elif x.split()[:1] == ["STOP"]:
            return next(j for j in range(start, len(lines)) if lines[j].split()[:1] == ["CURV"])
    raise AssertionError("no STOP in the file")


def test_the_break_files_are_there():
    assert len(BREAK_FILES) == 5


@pytest.mark.parametrize("name", BREAK_FILES)
@pytest.mark.parametrize("value", ["1e155", "-3e250", "1.7e308"])
def test_a_huge_curvature_in_a_file_with_coordinate_breaks_names_its_line(name, value):
    lines = _lines(name)
    LF.lens_file_read("\n".join(lines))                    # the file itself is fine
    i = _stop_curvature(lines)
    lines[i] = "  CURV " + value
    text = "\n".join(lines)
    with pytest.raises(ValueError, match=r"exceeds the conic's extent for R=.*\(CURV line %d\)" % (i + 1)) as caught:
        LF.lens_file_read(text)
    report = LF.lens_file_report(text)
    assert report["importable"] is False
    assert "CURV line %d" % (i + 1) in report["error"]
    assert str(caught.value).split(": ", 1)[1] in report["error"]


def test_the_refusal_names_the_conic_when_the_conic_is_the_cause():
    lines = _lines("cb_fold_two_axis.zmx")
    i = _stop_curvature(lines)
    lines.insert(i + 1, "  CONI 3e7")
    with pytest.raises(ValueError, match=r"\(CURV line %d, CONI line %d\)" % (i + 1, i + 2)):
        LF.lens_file_read("\n".join(lines))


@pytest.mark.parametrize("R", [1e-160, -1e-200, 1e-154])
def test_the_non_coaxial_tracer_and_the_solves_refuse_a_tiny_radius(R):
    with pytest.raises(ValueError, match="element 0: semi-aperture 2 exceeds the conic's extent"):
        R3.noncoaxial_system([{"R": R, "t": 3.0, "n": 1.5, "ap": 2.0}, {"R": INF, "t": 10.0, "n": 1.0}], stop=0)
    lens = RT.lens_system([(50.0, 3.0, 1.5168, 0, 5.0), (-50.0, None, 1.0, 0, 5.0)], stop=0)
    with pytest.raises(ValueError, match="surface 1: semi-aperture 5 exceeds the conic's extent for the solved R="):
        LS.lens_solve_set(lens, 1, "pickup", source=0, quantity="c", scale=50.0 / R)


def test_the_extent_test_agrees_in_all_tracers_at_the_edge():
    """A hemisphere is inside, the next representable aperture is outside, for the three modules that ask."""
    for ap, inside in ((20.0, True), (math.nextafter(20.0, INF), False)):
        assert RT._outside_conic(ap, 20.0, 0.0) is not inside
        assert LS._extent_ok({"ap": ap, "k": 0.0}, 1.0 / 20.0) is inside
    assert not RT._outside_conic(1e6, 20.0, -1.0)            # a paraboloid has no edge
    assert not RT._outside_conic(None, 20.0, 0.0) and not RT._outside_conic(1e300, INF, 0.0)


@pytest.mark.parametrize("name, old, new, shown", [
    ("asphere_singlet.zmx", r"^  PARM 1 .*", "  PARM 1e308 0", "[1e+308] outside 1..9"),
    ("cb_fold_two_axis.zmx", r"^  PARM 1 .*", "  PARM 1e308 0", "[1e+308] outside 1..6"),
    ("asphere_singlet.zmx", r"^SURF 1$", "SURF 1e155", "SURF 1e+155 out of order (expected 1)"),
    ("asphere_singlet.zmx", r"^PWAV .*", "PWAV 1e155", "PWAV 1e+155 is not one of the active slots"),
])
def test_a_huge_whole_number_is_not_printed_digit_by_digit(name, old, new, shown):
    lines = _lines(name)
    i = next(i for i, x in enumerate(lines) if re.match(old, x))
    lines[i] = new
    with pytest.raises(ValueError) as caught:
        LF.lens_file_read("\n".join(lines))
    message = str(caught.value)
    assert shown in message
    assert not re.search(r"\d{16}", message) and len(message) < 200
    if "PARM" in new:
        assert "(line %d)" % (i + 1) in message


def test_an_ordinary_number_is_still_written_out():
    lines = _lines("asphere_singlet.zmx")
    i = next(i for i, x in enumerate(lines) if x.startswith("  PARM 1 "))
    lines[i] = "  PARM 12 0.1"
    with pytest.raises(ValueError, match=r"even-asphere PARM parameter\(s\) \[12\] outside 1\.\.9 \(line %d\)" % (i + 1)):
        LF.lens_file_read("\n".join(lines))


@pytest.mark.parametrize("value", ["1e155", "5.0", "-3.0"])
def test_a_refused_stop_size_names_the_surface_in_front_that_caused_it(value):
    """絞りの大きさは前の面でも決まる / The size of the stop follows from the surfaces in front of it."""
    lines = _lines("triplet_catalog.zmx")
    curved = [i for i, x in enumerate(lines) if x.split()[:1] == ["CURV"] and float(x.split()[1]) != 0.0]
    stop = _stop_curvature(lines)
    i = curved[0]
    assert i < stop
    lines[i] = "  CURV " + value
    text = "\n".join(lines)
    expected = r"\(CURV line %d in front of the stop, CURV line %d, system aperture: ENPD\)" % (i + 1, stop + 1)
    with pytest.raises(ValueError, match=expected):
        LF.lens_file_read(text)
    assert "CURV line %d in front of the stop" % (i + 1) in LF.lens_file_report(text)["error"]
