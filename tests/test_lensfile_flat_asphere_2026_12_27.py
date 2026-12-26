# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 16. Truth: a hand-made flat asphere z = A4 r^4; the rays must meet the glass at that height."""
import numpy as np
import pytest
import lensfile as LF
import raytrace as RT

A4 = 1e-6


def text(coni, curv="0"):
    return "\n".join(["MODE SEQ", "UNIT MM X W X CM MR CPMM", "ENPD 10", "FTYP 0 0 1 1 0 0 0", "XFLN 0", "YFLN 0", "WAVM 1 0.58756 1",
                      "PWAV 1", "SURF 0", "  TYPE STANDARD", "  CURV 0 0 0 0 0 \"\"", "  DISZ INFINITY", "SURF 1", "  STOP", "  TYPE EVENASPH",
                      "  CURV %s 0 0 0 0 \"\"" % curv, "  CONI %g" % coni, "  PARM 2 %g" % A4, "  DISZ 5", "  GLAS N-BK7 0 0 1.5168 64.17", "SURF 2",
                      "  TYPE STANDARD", "  CURV -0.02 0 0 0 0 \"\"", "  DISZ 90", "SURF 3", "  TYPE STANDARD", "  CURV 0 0 0 0 0 \"\"", "  DISZ 0"])


@pytest.mark.parametrize("k", [-1.0, 0.0, 2.5])
def test_flat_asphere_reads_whatever_the_conic(k):
    p = LF.lens_file_read(text(k))
    y = np.linspace(0, 4.9, 8)
    tr = RT.trace_rays(p["system"], np.stack([0 * y, y, 0 * y - 5], 1), np.tile([0.0, 0, 1], (8, 1)))
    assert np.allclose(tr["points"][:, 1, 2], A4 * y ** 4, atol=1e-12)
    assert any("conic constant" in n for n in p["report"]["notes"]) == (k != 0.0)
    assert ("CONI" in LF.lens_file_write(p)["text"]) == (k != 0.0)       # the unedited file keeps its line


def test_curved_asphere_keeps_its_conic():
    assert LF.lens_file_read(text(-1.0, "0.01"))["system"]["surfaces"][0]["k"] == -1.0


def test_flat_in_one_configuration_curved_in_the_other():
    rows = ["MNUM 2 1", "CRVT 1 1 0 0 0 0 1 1 1 0 0", "CRVT 1 2 0.01 0 0 0 1 1 1 0 0"]
    s = LF.lens_file_read("\n".join([text(-1.0)] + rows))["system"]
    import lensconfig as LC
    a, b = LC.lens_configurations(s)
    assert (a["surfaces"][0]["k"], b["surfaces"][0]["k"]) == (0.0, -1.0) and b["surfaces"][0]["R"] == 100.0

