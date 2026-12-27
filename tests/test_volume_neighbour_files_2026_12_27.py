# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A volume file is read from itself, whatever lies beside it. Truth: the numbers written, and Python's own gzip."""
import gzip
import numpy as np
import pytest
import volio

pytest.importorskip("SimpleITK")


def cube(v, shape=(3, 4, 5)):
    return np.full(shape, v, np.uint8)


def value(path):
    return set(np.unique(volio.read_volume(str(path))[0]).tolist())


@pytest.mark.parametrize("plain, packed", [("a.nii", "a.nii.gz"), ("a.NII", "a.nii.gz"), ("a.nii", "a.NII.GZ")])
def test_compressed_nifti_beside_a_plain_one(tmp_path, plain, packed):
    volio.write_volume(str(tmp_path / "x.nii"), cube(1))
    (tmp_path / "x.nii").rename(tmp_path / plain)
    volio.write_volume(str(tmp_path / "y.nii"), cube(9))
    (tmp_path / packed).write_bytes(gzip.compress((tmp_path / "y.nii").read_bytes()))
    assert value(tmp_path / packed) == {9.0} and value(tmp_path / plain) == {1.0}


def test_other_size_and_geometry_beside(tmp_path):
    volio.write_volume(str(tmp_path / "a.nii"), np.arange(60, dtype=np.uint8).reshape(3, 4, 5))
    want = np.arange(8, dtype=np.int16).reshape(2, 2, 2) + 100
    volio.write_volume(str(tmp_path / "a.nii.gz"), want, volio.VolumeMeta(spacing_mm=(3.0, 2.0, 1.0)))
    vol, meta = volio.read_volume(str(tmp_path / "a.nii.gz"))
    assert np.array_equal(vol, want) and meta.spacing_mm == pytest.approx((3.0, 2.0, 1.0))


def test_damaged_file_is_named_by_its_own_path(tmp_path):
    volio.write_volume(str(tmp_path / "a.nii"), cube(1))
    (tmp_path / "a.nii.gz").write_bytes(gzip.compress(b"not a volume" * 60))
    with pytest.raises(ValueError, match="a.nii.gz"):
        volio.read_volume(str(tmp_path / "a.nii.gz"))


@pytest.mark.parametrize("beside", ["a.nii", "a.nii.gz"])
def test_header_without_its_image_file_is_refused(tmp_path, beside):
    volio.write_volume(str(tmp_path / "a.hdr"), cube(5))
    volio.write_volume(str(tmp_path / beside), cube(1))
    assert value(tmp_path / "a.hdr") == {5.0}
    (tmp_path / "a.img.gz").write_bytes(gzip.compress((tmp_path / "a.img").read_bytes()))
    (tmp_path / "a.img").unlink()
    assert value(tmp_path / "a.hdr") == {5.0}
    (tmp_path / "a.img.gz").unlink()
    with pytest.raises(ValueError, match="missing"):
        volio.read_volume(str(tmp_path / "a.hdr"))
