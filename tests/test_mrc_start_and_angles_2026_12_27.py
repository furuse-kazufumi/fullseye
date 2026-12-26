# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""em_mrc_read reports the start of the grid and the cell angles."""
import struct
import warnings
import numpy as np
import pytest
import fileio

DATA = np.arange(24, dtype="<f4")


def mrc(start=(0, 0, 0), angles=(90.0, 90.0, 90.0), e="<"):
    """Header by hand from the MRC2014 table: byte offset = 4 * (word - 1)."""
    h = bytearray(1024)
    struct.pack_into(e + "4i", h, 0, 4, 3, 2, 2)                     # words 1-4 NX NY NZ MODE
    struct.pack_into(e + "3i", h, 16, *start)                        # words 5-7 NXSTART..
    struct.pack_into(e + "3i", h, 28, 4, 3, 2)                       # words 8-10 MX MY MZ
    struct.pack_into(e + "3f", h, 40, 8, 6, 4)                       # words 11-13 cell lengths
    struct.pack_into(e + "3f", h, 52, *angles)                       # words 14-16 cell angles
    struct.pack_into(e + "3i", h, 64, 1, 2, 3)                       # words 17-19 axis order
    h[208:212] = b"MAP "
    h[212:216] = b"\x44\x44\0\0" if e == "<" else b"\x11\x11\0\0"
    return bytes(h) + DATA.astype(e + "f4").tobytes()


@pytest.mark.parametrize("e", ["<", ">"])
def test_start_is_reported(e):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        v, m = fileio.em_mrc_read(mrc((10, -3, 7), e=e))
    assert m["nstart"].tolist() == [10, -3, 7] and m["cell_angles"].tolist() == [90, 90, 90]
    assert np.array_equal(v, DATA.reshape(2, 3, 4)) and m["voxel_size"].tolist() == [2, 2, 2]


def test_oblique_cell_warns():
    with pytest.warns(UserWarning, match="110"):
        v, m = fileio.em_mrc_read(mrc(angles=(90.0, 110.0, 90.0)))
    assert m["cell_angles"].tolist() == [90, 110, 90] and np.array_equal(v, DATA.reshape(2, 3, 4))


def test_angles_left_empty_do_not_warn():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert fileio.em_mrc_read(mrc(angles=(0, 0, 0)))[1]["cell_angles"].tolist() == [0, 0, 0]
