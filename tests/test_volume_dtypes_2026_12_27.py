# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""bool, float16 and big-endian volumes are written without changing a value."""
import numpy as np
import pytest
import volio

pytest.importorskip("SimpleITK")
A = np.arange(24).reshape(2, 3, 4)


@pytest.mark.parametrize("ext", ["nii", "nii.gz", "nrrd", "mha", "mhd"])
@pytest.mark.parametrize("dtype, stored", [("?", "u1"), ("<f2", "f4"), (">f2", "f4"), (">f4", "f4"), (">i2", "i2"),
                                           ("<i2", "i2"), ("<f8", "f8")])
def test_round_trip(tmp_path, ext, dtype, stored):
    v = (A % 3 == 0) if dtype == "?" else (A * 0.25 if "f" in dtype else A - 7).astype(dtype)
    p = str(tmp_path / ("a." + ext))
    volio.write_volume(p, v)
    got = volio.read_volume(p)[0]
    assert np.array_equal(got, v.astype(np.float64))      # all values are exact in every type used
    import SimpleITK as sitk                              # what is in the file, read by the other library
    assert sitk.GetArrayFromImage(sitk.ReadImage(p)).dtype == np.dtype(stored)


@pytest.mark.parametrize("dtype", ["datetime64[s]", pytest.param(np.longdouble, marks=pytest.mark.skipif(
    np.dtype(np.longdouble).itemsize == 8, reason="long double is float64 on this system"))])
def test_other_types_name_the_file_and_the_choices(tmp_path, dtype):
    p = str(tmp_path / "a.nii")
    with pytest.raises(ValueError, match="a.nii.*float32"):
        volio.write_volume(p, A.astype(dtype))
