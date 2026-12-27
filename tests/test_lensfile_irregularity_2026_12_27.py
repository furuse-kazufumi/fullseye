# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 5. Truth: the module's own promise ("nothing is dropped silently"); the format has no line for this term."""
import pytest
import lensfile as LF
import raytrace as RT


def lens(**extra):
    return RT.lens_system([dict({"R": 60.0, "t": 5.0, "n": "N-BK7", "ap": 5.0}, **extra), {"R": -60.0, "t": 57.0, "n": 1.0}], stop=0)


def test_irregularity_is_refused():
    for z in ((1e-3, 0.0), (0.0, -2e-5)):
        with pytest.raises(ValueError, match="zernike_sag"):
            LF.lens_file_write(system=lens(zernike_sag=z))
        p = LF.lens_file_read(LF.lens_file_write(system=lens())["text"])
        with pytest.raises(ValueError, match="zernike_sag"):
            LF.lens_file_write(p, system=lens(zernike_sag=z))


def test_zero_irregularity_is_written():
    assert LF.lens_file_write(system=lens(zernike_sag=(0.0, 0.0)))["text"] == LF.lens_file_write(system=lens())["text"]

