# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Headers with a separate file of samples: no header takes or overwrites the samples of another one in silence."""
import warnings
import numpy as np
import pytest
import specops
import volio


@pytest.mark.parametrize("first, second", [("a.mhd", "a.nhdr"), ("a.nhdr", "a.mhd")])
def test_two_headers_of_one_name_keep_their_samples(tmp_path, first, second):
    pytest.importorskip("SimpleITK")
    def write(name, v):
        volio.write_volume(str(tmp_path / name), np.full((3, 4, 5), v, np.uint8))
    def value(name):
        return set(np.unique(volio.read_volume(str(tmp_path / name))[0]).tolist())
    write(first, 3)
    write(second, 4)
    assert value(first) == {3.0} and value(second) == {4.0}
    write(first, 5)
    write(second, 6)
    assert value(first) == {5.0} and value(second) == {6.0}
    write("b.mhd", 7)
    assert (tmp_path / "b.raw").exists()


def test_envi_says_which_of_several_files_it_reads(tmp_path):
    cube = np.arange(24, dtype=np.uint8).reshape(2, 3, 4)
    specops.write_envi(str(tmp_path / "s.hdr"), cube)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert np.array_equal(specops.read_envi(str(tmp_path / "s.hdr"))[0], cube)
    (tmp_path / "s.dat").write_bytes(bytes(24))
    with pytest.warns(UserWarning, match="s.img is read"):
        assert np.array_equal(specops.read_envi(str(tmp_path / "s.hdr"))[0], cube)
