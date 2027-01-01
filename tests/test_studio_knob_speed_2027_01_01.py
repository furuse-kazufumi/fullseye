"""One step of a knob on a large picture: the same answers, each result measured once (2027-01-01).

Before: twelve ``inspect_result`` of 12 million pixels in one step (4000 x 3000), and the region table was
worked out at every step of a drag although the next step threw it away."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
import pytest

pytest.importorskip("PySide6")
import studio  # noqa: E402
import studio_result  # noqa: E402


def _by_sorting(a):
    u = np.unique(a[np.isfinite(a)])
    return u.size <= 2 and set(np.round(u, 6).tolist()).issubset({0.0, 1.0})


@pytest.mark.parametrize("values", [(0, 1), (0,), (1,), (0, .5), (0, 1, .5), (0, 1, 1e-9), (0, 1 + 1e-9), (-0.0, 0.0, 1),
                                    (0, 1, np.nan), (np.nan,), (0, 1, np.inf), (0, -np.inf), (np.inf,), (2, 3), (0, 1, 2)])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_the_quick_look_for_a_region_gives_the_answer_of_the_sort(values, dtype):
    a = np.full(9000, values[0], dtype)
    for k, v in enumerate(values):
        a[5000 + k * 7::len(values) * 11] = v                       # the first 4096 pixels alone do not decide
    assert studio_result._is_binary(a.reshape(90, 100)) == _by_sorting(a)


def _picture(n=1100):
    y, x = np.mgrid[0:n, 0:n]
    im = np.full((n, n), .2)
    for cy, cx, r in ((200, 200, 90), (200, 800, 60), (800, 500, 150)):
        im[(y - cy) ** 2 + (x - cx) ** 2 <= r * r] = .8
    return im


def _pump(s):
    from PySide6 import QtWidgets
    t = time.perf_counter()
    while time.perf_counter() - t < s:
        QtWidgets.QApplication.processEvents(); time.sleep(.005)


@pytest.fixture
def window(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    model = studio.PipelineModel(_picture())
    for name in ("gaussian", "threshold", "invert_region"):
        model.add_stage(name, .3, .5)
    win, model = studio.build_window(model)
    win.show(); win._stage_list.setCurrentRow(1); _pump(.6)
    yield win, model
    win.close_guard = lambda: True; win.quiesce(); win.close(); app.processEvents()


def _settle(win):
    t = time.perf_counter()
    while win._knob_timer.isActive() and time.perf_counter() - t < 20:
        _pump(.02)
    _pump(.05)


def test_one_step_measures_each_result_once(window, monkeypatch):
    win, _model = window
    seen = []
    real = studio.inspect_result

    def counted(val):
        if isinstance(val, np.ndarray) and val.size > 1 << 16:
            seen.append(val)                                        # kept alive: an id is not used twice
        return real(val)
    monkeypatch.setattr(studio, "inspect_result", counted)
    s = win._knob_sliders[0]
    s.setValue(s.value() + 3); _settle(win)
    ids = [id(v) for v in seen]
    assert ids and len(ids) == len(set(ids)), "%d measurements of %d results" % (len(ids), len(set(ids)))


def test_the_region_table_waits_for_the_knob_and_says_so(window):
    win, model = window
    s = win._knob_sliders[0]
    s.setValue(s.value() + 3)
    moving = win._inspector.toPlainText()
    assert "Region features: when the knob stops" in moving
    _settle(win)
    after = win._inspector.toPlainText()
    assert "when the knob stops" not in after
    assert studio._region_inspection(model.result_upto(1)).strip() in after


def test_a_stage_given_up_to_the_budget_is_described_the_same():
    im = _picture(600)
    a, b = studio.PipelineModel(im), studio.PipelineModel(im)
    for m in (a, b):
        for name in ("gaussian", "threshold", "invert_region"):
            m.add_stage(name, .3, .5)
    b.set_cache_budget(im.nbytes + 1)
    want = a.step_states()
    np.testing.assert_equal(b.step_states(), want)
    np.testing.assert_equal(b.step_states(), want)                  # now from what was said the first time
    for m in (a, b):
        m.set_knobs(1, .9, .5)
    np.testing.assert_equal(b.step_states(), a.step_states())       # an edit is not answered from memory
    for i in range(3):
        assert np.array_equal(a.result_upto(i), b.result_upto(i))
