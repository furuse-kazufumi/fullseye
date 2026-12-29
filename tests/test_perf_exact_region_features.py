"""旧版との照合。 / Comparison with the previous implementation."""

import warnings

import numpy as np
import pytest

import fslib
from fslib import ObjectSet
from scipy import ndimage as ndi


def _previous_tables_numpy(objs: ObjectSet) -> dict:
    n = int(objs.labels.max())
    if n == 0:
        z = np.zeros(1)
        return {"area": z, "row": z.copy(), "column": z.copy()}
    idx = np.arange(1, n + 1)
    binary = objs.labels > 0
    areas = np.asarray(ndi.sum_labels(binary, objs.labels, index=idx), dtype=np.float64)
    cents = np.atleast_2d(np.asarray(
        ndi.center_of_mass(binary, objs.labels, idx), dtype=np.float64))
    return {"area": np.concatenate([[0.0], areas]),
            "row": np.concatenate([[0.0], cents[:, 0]]),
            "column": np.concatenate([[0.0], cents[:, 1]])}


@pytest.mark.parametrize("seed", range(28))
def test_label_features_preserve_areas_centroids_and_warnings(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    mask = rng.random((75, 142))[:, ::2] > (.9, .4, .1)[seed % 3]
    kind = seed % 14
    if kind == 0:
        mask = mask[:0]
    elif kind == 1:
        mask = mask[:1, :1]
    elif kind == 2:
        mask.fill(False)
    elif kind == 3:
        mask.fill(True)
    elif kind == 4:
        mask = np.ma.array(mask, mask=(~mask))
    with fslib.profile("reference"):
        source = fslib.connection_opts(fslib.Region(mask), neighborhood=4 if seed % 2 else 8)
        labels = source.labels
        if kind == 5:
            labels = labels.astype(">i4")
        elif kind == 6:
            labels = labels[::-1]
        elif kind == 7:
            labels = labels.copy()
            labels[labels == 1] = 0
        labels.setflags(write=False)
        ids = source.ids[::2]

        def measure():
            with warnings.catch_warnings(record=True) as logged:
                warnings.simplefilter("always")
                result = fslib.region_features(ObjectSet(labels, ids))
            return result, [(warning.category, str(warning.message)) for warning in logged]

        with monkeypatch.context() as old:
            old.setattr(fslib, "_tables_numpy", _previous_tables_numpy)
            expected, expected_warnings = measure()
        actual, actual_warnings = measure()
        assert actual_warnings == expected_warnings
        for a, b in zip(actual, expected):
            assert a.dtype == b.dtype == np.float64
            np.testing.assert_array_equal(a, b)


class _LabelsWithCustomNonzero(np.ndarray):
    def nonzero(self):
        raise AssertionError("Region features must use SciPy for this label subclass")


@pytest.mark.parametrize("layout", ["masked", "subclass", "masked-gap", "all-masked"])
def test_region_features_preserves_legacy_label_subclasses(monkeypatch, layout):
    labels = np.zeros((256, 256), dtype=np.int32)
    labels[:36, :25] = 1
    labels[41:45, 21:27] = 3 if layout == "masked-gap" else 2
    ids = np.array([3, 2, 1] if layout == "masked-gap" else [2, 1], dtype=np.int32)
    if layout == "subclass":
        labels = labels.view(_LabelsWithCustomNonzero)
    else:
        mask = np.full(labels.shape, layout == "all-masked")
        mask[2:5, 5] = True
        labels = np.ma.array(labels, mask=mask)

    def observe():
        with fslib.profile("reference"), warnings.catch_warnings(record=True) as logged:
            warnings.simplefilter("always")
            try:
                features = fslib.region_features(ObjectSet(labels, ids))
            except np.ma.MaskError as exc:
                features = (type(exc), str(exc))
        return features, [(note.category, str(note.message)) for note in logged]

    with monkeypatch.context() as old:
        old.setattr(fslib, "_tables_numpy", _previous_tables_numpy)
        expected, expected_warnings = observe()
    actual, actual_warnings = observe()
    assert actual_warnings == expected_warnings
    if layout == "all-masked":
        assert actual == expected
        assert actual[0] is np.ma.MaskError
    else:
        for a, b in zip(actual, expected, strict=True):
            assert a.dtype == b.dtype == np.float64
            np.testing.assert_array_equal(a, b)
        area, row, col = actual
        if layout == "masked-gap":
            assert actual_warnings
            assert area[1] == 0
            assert np.isnan(row[1]) and np.isnan(col[1])
        np.testing.assert_array_equal(area[[0, -1]], [24, 900])
        np.testing.assert_array_equal(row[[0, -1]], [42.5, 17.5])
        np.testing.assert_array_equal(col[[0, -1]], [23.5, 12.0])
