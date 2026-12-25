"""A small step of _drawing_declutter keeps the dimension candidates bounded (review 078)."""
import tracemalloc

import optdraw
import optscene
from optscene import light_spec, lens_spec, sensor_spec


def _figure():
    return optdraw.vision_setup_drawing(optscene.vision_layout(
        sensor_spec(pixel_um=3.45, resolution=(1024, 768)), lens_spec(focal_mm=25, f_number=4, working_distance_mm=200),
        [light_spec("ring", radius_mm=20, height_mm=100, n=12)]))


def test_a_small_step_does_not_build_millions_of_candidates():
    """R122_DIM-1: step 0.02 built about 2e7 candidates (6.9 GiB, 86 s); the base used 50 MiB."""
    d = _figure()
    tracemalloc.start()
    optdraw._drawing_declutter(d, tags=("dim:",), step=0.05, on_fail="keep")
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 64 * 2 ** 20


def test_the_default_step_is_unchanged(monkeypatch):
    """At the default step and the automatic scale the cap is not reached: the result is that without the cap
    (R127 DRAW-DIM-5: the test compared the function with itself)."""
    d = _figure()
    a = optdraw._drawing_declutter(d, tags=("dim:",), on_fail="keep")
    monkeypatch.setattr(optdraw, "_FAR_CANDIDATES", float("inf"))
    b = optdraw._drawing_declutter(d, tags=("dim:",), on_fail="keep")
    assert a["entities"] == b["entities"] and a["meta"]["declutter"]["moved"] == b["meta"]["declutter"]["moved"]

