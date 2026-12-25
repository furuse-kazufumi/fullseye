"""Names on the drawings of the sample lens files do not overlap (review 078, R120_LENSDRAW-8).

lens_file_drawing passes no declutter option, so the drawings get the default placement of the drawing
ops. That placement and _drawing_overlaps come with the drawing chain; without it this test is skipped.
"""
import glob
import inspect
import os

import pytest

import lensfiledraw as Z
import optdraw as OD

D = os.path.join(os.path.dirname(__file__), "data", "lensfile")
pytestmark = pytest.mark.skipif(
    not hasattr(OD, "_drawing_overlaps") or "declutter" not in inspect.signature(OD.lens_section_drawing).parameters,
    reason="the default name placement of the drawing ops is not in this tree")


@pytest.mark.parametrize("path", sorted(glob.glob(os.path.join(D, "*.zmx"))), ids=os.path.basename)
def test_no_name_overlaps_a_name_or_a_line(path):
    d = Z.lens_file_drawing(path)["drawing"]
    bad = [i for i in OD._drawing_overlaps(d)["issues"] if str(i.get("tag", "")).startswith("label:")]
    assert bad == []
