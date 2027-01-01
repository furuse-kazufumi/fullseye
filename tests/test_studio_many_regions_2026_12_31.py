# -*- coding: utf-8 -*-
"""粒の多い二値画像で Studio の画面が止まらない事(1.4.4、2026-12-31)。

しきい値のつまみで細かい粒が 3,834 個出ると、画面の thread が全部の粒を測って 34 秒止まった。時間は PC の
混み具合で揺れるので、**測った粒の数**(regionprops に渡した粒の数)で見る。
"""
import numpy as np
import pytest
from scipy import ndimage

import detect
import studio


def _specks(n, k, shape=(720, 960)):
    """k x k の粒をちょうど n 個並べた 0/1 の画像。"""
    a = np.zeros(shape)
    a[1::2 * k + 1, 1::2 * k + 1] = 1
    at = np.flatnonzero(a)
    a.flat[at[n:]] = 0
    return ndimage.maximum_filter(a, size=k)


@pytest.fixture()
def measured(monkeypatch):
    """regionprops が作った粒の記録の数。"""
    import skimage.measure
    seen = []
    real = skimage.measure.regionprops

    def spy(*args, **kwargs):
        out = real(*args, **kwargs)
        seen.append(len(out))
        return out
    monkeypatch.setattr(skimage.measure, "regionprops", spy)
    return seen


@pytest.fixture()
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    made = []

    def make(image):
        model = studio.PipelineModel(image)
        model.add_stage("threshold")
        w, _m = studio.build_window(model)
        w._stage_list.setCurrentRow(0)
        app.processEvents()
        made.append(w)
        return w
    yield make
    for w in made:
        w._knob_timer.stop()
        w.close_guard = lambda: True
        w.quiesce(); w.close()


@pytest.mark.parametrize("n, k", [(4000, 4), (20000, 1)])
def test_a_knob_tick_measures_only_the_rows_it_writes(win, measured, n, k):
    w = win(_specks(n, k) * 0.8)
    measured.clear()
    w._knob_sliders[0].setValue(45)
    assert "regions: %d" % n in w._inspector.toPlainText()          # 粒は本当に n 個出ている
    assert "... +%d more" % (n - 12) in w._inspector.toPlainText()  # 個数は全部の粒を数える
    assert measured and sum(measured) <= 12


def test_feature_inspection_measures_only_the_rows_of_the_table(win, measured):
    w = win(_specks(4000, 4) * 0.8)
    measured.clear()
    dlg = w._feature_inspection["open"]()
    assert sum(measured) <= studio.REGION_TABLE_MAX
    dlg.close()


def _same_records(got, want):
    assert len(got) == len(want)
    for a, b in zip(got, want):
        assert list(a) == list(b)
        for key in a:
            if isinstance(a[key], np.ndarray):
                assert a[key].dtype == b[key].dtype and a[key].shape == b[key].shape
                assert a[key].tobytes() == b[key].tobytes(), key
            else:
                assert type(a[key]) is type(b[key]) and repr(a[key]) == repr(b[key]), key


def _reference(mask, connectivity=2):
    """1.4.3 までの計算(粒ごとに全画面を見る)。"""
    from skimage.measure import regionprops
    lab, _n = ndimage.label(mask, ndimage.generate_binary_structure(2, connectivity))
    out = []
    for p in regionprops(lab):
        per = float(p.perimeter)
        circ = float(4 * np.pi * p.area / (per * per)) if per > 0 else float("nan")
        out.append(dict(
            label=int(p.label), area=float(p.area),
            centroid=(float(p.centroid[0]), float(p.centroid[1])), bbox=tuple(int(v) for v in p.bbox),
            eccentricity=float(p.eccentricity), extent=float(p.extent), solidity=float(p.solidity),
            orientation=float(p.orientation), perimeter=per,
            circularity=min(circ, 1.0) if circ == circ else circ,
            equiv_diameter=float(p.equivalent_diameter_area),
            hu=np.asarray(p.moments_hu, np.float64), mask=lab == p.label))
    out.sort(key=lambda o: o["area"], reverse=True)
    return out


def _edge_specks():
    a = np.zeros((40, 50))
    a[0, 0] = a[39, 49] = 1; a[0:5, 20:23] = 1; a[10:14, 47:] = 1; a[20:23, 5:9] = 1; a[30:33, 25:29] = 1
    return a


@pytest.mark.parametrize("image", [
    np.zeros((20, 30)), np.ones((20, 30)), _edge_specks(),
    np.random.default_rng(3).random((90, 110)) > 0.7,
    ndimage.gaussian_filter(np.random.default_rng(4).random((160, 200)), 2) > 0.5,
], ids=["none", "one", "edges", "specks", "blobs"])
@pytest.mark.parametrize("dtype", [bool, np.uint8, np.float32, np.float64])
@pytest.mark.parametrize("connectivity", [1, 2])
def test_segment_objects_keeps_every_bit(image, dtype, connectivity):
    im = image.astype(dtype)
    want = _reference(im > 0.5, connectivity)
    got = detect.segment_objects(im, threshold="none", connectivity=connectivity)
    _same_records(got, want)
    for limit in (1, 12):
        head, total = detect._segment(im, "none", connectivity=connectivity, limit=limit)
        assert total == len(want)
        _same_records(head, want[:limit])
    if len(got) > 1:                       # 同じ形の粒どうしで配列を共有しない
        got[0]["hu"][:] = 0; got[0]["mask"][:] = False
        _same_records(got[1:], want[1:])


def test_segment_objects_still_refuses_a_colour_picture():
    with pytest.raises(RuntimeError, match="equal rank"):
        detect.segment_objects(np.zeros((20, 20, 3)))


def test_region_highlight_paints_the_same_pixels():
    base = np.random.default_rng(1).random((40, 50))
    objs = detect.segment_objects(_edge_specks(), threshold="none")
    inside = np.any([o["mask"] for o in objs], axis=0)
    for selected in (None, 2):
        rgb = studio.region_highlight_rgb(base, objs, selected)
        assert np.array_equal(rgb[~inside], np.repeat(base[~inside][:, None], 3, 1))
        assert (rgb[inside] != base[inside][:, None]).any(axis=1).all()
