"""Several golden parts, one of which never varied: the others are judged as if it were not there."""
import numpy as np
import pytest

import inspectdrift as D


def _data(seed):
    rng = np.random.default_rng(seed)
    return rng.normal(3.5, 0.4, 760), rng.normal(3.6, 0.02, 25), rng.normal(3.4, 0.03, 25), np.full(25, 4.0)


@pytest.mark.parametrize("stream, shift", [("score", 1.08), ("brightness", 6.25), ("focus", -0.81)])
@pytest.mark.parametrize("place", [0, 1])
def test_a_constant_part_does_not_hide_the_shift_of_another(stream, shift, place):
    values, usable, _, still = _data(671)
    now = {"score": values + (shift if stream == "score" else 0)}
    rows = lambda v: np.stack([still, v] if place == 0 else [v, still])                                       # noqa: E731
    alone = D.drift_monitor(D.drift_baseline({"score": values}, 3.64, golden={stream: usable}), now, golden={stream: usable + shift})
    base = D.drift_baseline({"score": values}, 3.64, golden={stream: rows(usable)})
    both = D.drift_monitor(base, now, golden={stream: rows(usable + shift)})
    assert "part %d" % (place + 1) in " ".join(base["notes"])
    g = both["golden"][stream]
    assert g["moved"] and g["shift"] == pytest.approx(shift) and g["margin"] == pytest.approx(alone["golden"][stream]["margin"])
    assert both["cause"] == alone["cause"] == "imaging"
    assert [p["moved"] for p in g["parts"]] == [None if k == place else True for k in (0, 1)]


def test_the_largest_shift_of_the_usable_parts_is_told():
    values, a, b, still = _data(5)
    base = D.drift_baseline({"score": values}, 3.64, golden={"brightness": np.stack([a, still, b])})
    g = D.drift_monitor(base, {"score": values}, golden={"brightness": np.stack([a, still, b + 2.0])})["golden"]["brightness"]
    assert g["shift"] == pytest.approx(2.0) and [p["moved"] for p in g["parts"]] == [False, None, True]


def test_only_constant_parts_still_tell_nothing():
    values, _, _, still = _data(8)
    base = D.drift_baseline({"score": values}, 3.64, golden={"score": np.stack([still, still - 1])})
    r = D.drift_monitor(base, {"score": values + 1.0}, golden={"score": np.stack([still + 1, still])})
    assert r["golden"]["score"]["moved"] is None and r["golden"]["score"]["shift"] is None and r["cause"] == "unknown"
