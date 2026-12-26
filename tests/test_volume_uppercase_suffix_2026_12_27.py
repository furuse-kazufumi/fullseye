# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""write_volume keeps the exact file name, whatever the case of the suffix."""
import os
import numpy as np
import pytest
import volio

V = np.arange(24.0).reshape(2, 3, 4)


@pytest.mark.parametrize("name", ["a.npy", "a.NPY", "a.Npy", "a.npz", "a.NPZ"])
def test_one_file_with_the_data(tmp_path, name):
    p = tmp_path / name
    p.write_bytes(b"old content")                       # an existing file must be replaced by the data
    volio.write_volume(str(p), V)
    assert os.listdir(tmp_path) == [name]
    with open(p, "rb") as fh:                           # NumPy itself reads it, not only read_volume
        got = np.load(fh)
        got = got["volume"] if name.lower().endswith("z") else got
    assert got.dtype == V.dtype and np.array_equal(got, V)


def test_lower_case_bytes_are_those_of_numpy(tmp_path):
    volio.write_volume(str(tmp_path / "a.npy"), V)
    np.save(tmp_path / "b.npy", V)
    assert (tmp_path / "a.npy").read_bytes() == (tmp_path / "b.npy").read_bytes()
