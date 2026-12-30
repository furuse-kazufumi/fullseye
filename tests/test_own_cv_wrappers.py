"""Direct reference checks for OpenCV compatibility ops / 互換演算を直接式で検証する。"""

import csv
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
from fullseye.opsearch import search_ops
from lazy_optional import module_available


def _apply(image, op, a=0.5, b=0.5):
    return fs.apply(image, op, a, b, on_error="raise")


@pytest.mark.parametrize("name,value,expected", [
    ("cv_trunc", [[0., 0.75]], [[0., 0.5]]),
    ("cv_otsu", [[0.75]], [[1.]]),
    ("cv_adaptive_mean", [[0.25]], [[1.]]),
    ("cv_cc_count", [[1., 0., 0.], [0., 1., 0.], [0., 0., 0.], [1., 0., 0.]], 2.),
    ("xcv2_hitmiss", [[0., 1., 0.], [1., 0., 1.], [0., 1., 0.]],
     [[0., 0., 0.], [0., 1., 0.], [0., 0., 0.]]),
    ("xcv3_gray_hu1", [[1., 0.], [0., 1.]], 0.25),
    ("cv_median", [[0., 1., 0.]], [[0., 0., 0.]]),
    ("cv_box", [[0., 1.]], [[2/5, 3/5]]),
    ("cv_gaussian", [[0.25]], [[0.25]]),
    ("cv_laplacian", [[0., 1., 0.]], [[1., 1., 1.]]),
    ("cv_scharr", [[0., 1., 0., 0.]], [[0., 0., 1., 0.]]),
    ("cv_sharpen", [[0.25, 0.5, 0.25]], [[0., 0.75, 0.]]),
    ("xcv2_lap_var", [[0., 0.0625, 0.]], 5/18),
])
def test_reference_cases(name, value, expected):
    np.testing.assert_allclose(_apply(np.asarray(value), name), expected, rtol=0, atol=1e-14)


@pytest.mark.parametrize("a,b,expected", [(0., 0., [0, 1, 0]), (0., .1, [0, 1, 1]), (1., 0., [0, 1, 1])])
def test_adaptive_mean_rounds_the_replicated_window(a, b, expected):
    image = np.array([[100., 103., 104.]]) / 255
    np.testing.assert_array_equal(_apply(image, "cv_adaptive_mean", a, b), [expected])


def test_own_otsu_chooses_the_first_exact_tie():
    if module_available("cv2"):
        pytest.skip("requires OpenCV to be blocked")
    # Both splits give the same variance. / どちらの分割もクラス間分散は同じ。
    levels = np.array([[0., 1., 2.]]) / 255
    np.testing.assert_array_equal(_apply(levels, "cv_otsu"), [[0, 1, 1]])


def test_missing_wrappers_explain_dependency_in_calls_and_search():
    if module_available("cv2"):
        pytest.skip("requires OpenCV to be blocked")
    path = Path(__file__).resolve().parents[1] / "docs" / "OWN2.csv"
    with path.open(encoding="utf-8") as stream:
        remaining = [row["baseline_registry_loss"] for row in csv.DictReader(stream)
                     if row["comparison_result"] == "differs"]
    for name in remaining:
        with pytest.raises(fs.MissingBackendError, match="needs OpenCV") as error:
            _apply(np.zeros((5, 5)), name)
        message = str(error.value)
        assert 'pip install "fullseye[opencv]"' in message
        result = search_ops(name, k=1)
        assert result["ops"][0]["name"] == name
        assert result["ops"][0]["next_call"] == result["ops"][0]["unavailable"] == result["hint"]
        assert "needs OpenCV" in result["hint"] and "Fullseye alternative" in result["hint"]
        assert fs.op_find(name, limit=1)[0]["next_call"] == result["hint"]
