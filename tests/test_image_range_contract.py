# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""値域検査の拒否と互換性。 / Opt-in range refusal and default compatibility."""

import numpy as np
import pytest

import fssystem
import fullseye as fs


@pytest.mark.parametrize("name", ["invert_image", "threshold"])
@pytest.mark.parametrize("on_error", [None, "warn", "raise"])
def test_extra_checks_refuses_out_of_range_images(name, on_error):
    scene = np.tile([-0.5, 0.0, 0.5, 2.0], (4, 1))
    with fssystem.system(extra_checks="on"):
        with pytest.raises(ValueError, match=r"the 'image' contract is float in \[0, 1\] "
                                             r"but this input spans \[-0.5, 2\]"):
            fs.apply(scene, name, on_error=on_error)


def test_image_range_check_leaves_default_and_in_range_results_alone():
    scene = np.tile([-0.5, 0.0, 0.5, 2.0], (4, 1))
    valid = np.clip(scene, 0.0, 1.0)
    with fssystem.system(extra_checks="off"):
        np.testing.assert_array_equal(fs.apply(scene, "invert_image"), np.tile([1., 1., .5, 0.], (4, 1)))
        expected = {name: fs.apply(valid, name) for name in ("invert_image", "threshold")}
    with fssystem.system(extra_checks="on"):
        for name, reference in expected.items():
            np.testing.assert_array_equal(fs.apply(valid, name), reference)
        labels = np.array([[0, 7], [7, 42]])
        np.testing.assert_array_equal(fs.apply(labels, "identity"), labels)
        np.testing.assert_array_equal(fs.apply(scene + 1j, "tb_cx_real"), scene)
        assert fs.apply(42.0, "identity") == 42.0


def test_abs_image_accepts_its_documented_signed_intermediate():
    signed = np.tile([-0.75, -0.25, 0.0, 0.5], (4, 1))
    with fssystem.system(extra_checks="on"):
        np.testing.assert_array_equal(fs.apply(signed, "abs_image"), np.abs(signed))


def test_extra_checks_checks_lazy_image_range_without_changing_the_result_type():
    from precision_union import PrecisionUnion

    scene = np.tile([-0.5, 0.0, 0.5, 2.0], (4, 1))
    with fssystem.system(extra_checks="on"):
        with pytest.raises(ValueError, match=r"this input spans \[-0.5, 2\]"):
            fs.apply(PrecisionUnion.from_array(scene), "threshold")
        valid = np.tile([0.0, 0.25, 0.75, 1.0], (4, 1))
        result = fs.apply(PrecisionUnion.from_array(valid), "threshold")
        assert isinstance(result, PrecisionUnion)
        np.testing.assert_array_equal(result.to_dense(), fs.apply(valid, "threshold"))
