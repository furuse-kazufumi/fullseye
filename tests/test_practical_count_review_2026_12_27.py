"""What the independent review of ``fullseye count`` expects (2026-12-27): a wrong answer is never silent, and what was not judged is not good.

| photo                                         | count | what has to be said                                  |
|-----------------------------------------------|-------|------------------------------------------------------|
| 4 lumps, one is two squares face to face      | 4     | nothing is good; ``not_judged``; ``multiple`` names it |
| 20 equal lumps, 4 of them two squares         | 20    | the 4 are not good, ``multiple`` names them          |
| the same with ``one``                         | 20    | the 4 are not good, ``unlike`` names them            |
| 18 bright discs and 6 dim ones                | 18    | ``left_out`` says 6                                  |
| 24 discs, each with a dark line across        | 48    | ``slit``; the words do not say the count is safe     |
| ``one`` around the two halves of a disc       | any   | ``one``                                              |
| 24 discs apart, nothing wrong                 | 24    | no note                                              |
| report.xlsx cannot be written                 | shown | exit code 2, the count is on the screen, old files stay |
"""
import time

import numpy as np
import pytest
from scipy import ndimage

from fullseye.practical import count

YY, XX = np.mgrid[:480, :640].astype(float)


def _photo(items, seed=0, background=0.2, noise=0.01, line=False):
    """``items``: (kind, x, y, angle, brightness)."""
    im = np.full(YY.shape, background)
    for kind, x, y, angle, value in items:
        u = (XX - x) * np.cos(angle) + (YY - y) * np.sin(angle)
        v = -(XX - x) * np.sin(angle) + (YY - y) * np.cos(angle)
        inside = {"disc": u * u + v * v < 18 ** 2, "square": (abs(u) < 18) & (abs(v) < 18), "bar": (abs(u) < 30) & (abs(v) < 9)}[kind]
        im[inside] = value
        if line:
            im[inside & (abs(YY - y) < 2)] = 0.25
    rng = np.random.default_rng(seed)
    return np.clip(ndimage.gaussian_filter(im, 0.8) + rng.normal(0, noise, im.shape), 0, 1)


def _grid(n, kind="disc", dx=100, dy=90, cols=6, turned=False, seed=0):
    rng = np.random.default_rng(seed)
    return [(kind, 60 + dx * (i % cols) + rng.uniform(-4, 4), 55 + dy * (i // cols) + rng.uniform(-4, 4), rng.uniform(0, 3.1) if turned else 0.0, 0.8)
            for i in range(n)]


def _joined(items, pairs, way):
    """A second part laid against the first ``pairs`` ones, face to face; (all parts, the places of the pairs)."""
    more = [(k, x - np.sin(a) * way, y + np.cos(a) * way, a, v) for k, x, y, a, v in items[:pairs]]
    return items + more, [(x, y) for _, x, y, _, _ in items[:pairs]]


def _codes(r):
    return {w["code"] for w in r["warnings"]}


def _at(r, places):
    return [int(r["labels"][int(y), int(x)]) for x, y in places]


def test_with_four_lumps_nothing_is_called_good():
    items, places = _joined(_grid(4, "square", dx=130), 1, 36)
    r = count.run(_photo(items))
    assert r["count"] == 4 and r["good"] == 0 and {"not_judged", "multiple"} <= _codes(r)
    assert r["unjudged"] + r["unclear"] + r["bad"] == 4


@pytest.mark.parametrize("kind, way, turned", [("square", 36, False), ("square", 36, True), ("bar", 18, False), ("bar", 18, True)])
@pytest.mark.parametrize("shown", [False, True])
def test_parts_joined_face_to_face_are_named(kind, way, turned, shown):
    items, places = _joined(_grid(20, kind, cols=5, dx=118, dy=115, turned=turned), 4, way)
    x, y = items[10][1:3]
    r = count.run(_photo(items), one=(x - 36, y - 36, 72, 72) if shown else None)
    doubled = _at(r, places)
    assert 20 <= r["count"] <= 24
    if r["count"] < 24:
        big = [n for n in doubled if (r["labels"] == n).sum() > 1.6 * np.median(r["table"]["area"])]
        assert big and all(r["verdict"][n] != "good" for n in big)
        assert ("unlike" if shown else "multiple") in _codes(r)


@pytest.mark.parametrize("value", [0.5, 0.4, 0.3])
def test_dim_parts_that_were_left_out_are_said(value):
    items = [(*q[:4], value if i < 6 else 0.8) for i, q in enumerate(_grid(24))]
    r = count.run(_photo(items))
    assert r["count"] == 24 or (r["count"] == 18 and "left_out" in _codes(r) and r["left_out"] == 6)


def test_a_line_across_the_parts():
    items = _grid(24)
    r = count.run(_photo(items, line=True))
    assert r["count"] == 24 or "slit" in _codes(r)
    x, y = items[8][1:3]
    r = count.run(_photo(items, line=True), one=(x - 24, y - 24, 48, 48))
    assert r["count"] == 24 or "one" in _codes(r)


@pytest.mark.parametrize("kind", ["disc", "square", "bar"])
def test_parts_apart_stay_without_a_note(kind):
    r = count.run(_photo(_grid(24, kind, turned=True)))
    assert r["count"] == 24 and not _codes(r) and r["bad"] <= 2        # nearly equal sizes: outlier() marks 2 % already


def test_touching_discs_are_no_disc_cut_in_two():
    items = _grid(20, cols=5, dx=118)
    r = count.run(_photo(_joined(items, 6, 35)[0]))
    assert r["count"] == 26 and not {"slit", "multiple", "left_out"} & _codes(r)


def test_the_count_is_shown_when_the_report_cannot_be_written(tmp_path, capsys, monkeypatch):
    from fullseye import imgio
    photo, out = tmp_path / "p.png", tmp_path / "out"
    imgio.save(str(photo), _photo(_grid(24)))
    out.mkdir()
    (out / "report.xlsx").mkdir()                                     # stands for a file that Excel holds open: it cannot be opened for writing
    (out / "table.csv").write_text("old", "utf-8")
    assert count.main([str(photo), "--out", str(out), "--lang", "en"]) == 2
    said = capsys.readouterr()
    assert "count 24" in said.out and "report.xlsx" in said.err
    assert (out / "table.csv").read_text("utf-8") == "old" and not (out / "answer.png").exists()      # no mixture of new and old


def test_the_numbered_picture_does_not_grow_with_parts_times_pixels():
    y, x = np.mgrid[:1400, :1420]
    im = np.full(y.shape, 0.2)
    for a in range(14):
        for b in range(14):
            im[(y - 50 - a * 100) ** 2 + (x - 50 - b * 100) ** 2 < 900] = 0.8
    r = count.run(np.clip(im + np.random.default_rng(0).normal(0, 0.01, im.shape), 0, 1))
    start = time.perf_counter()
    picture = count.answer_picture(r)
    assert r["count"] == 196 and picture.shape == (*im.shape, 3)
    assert time.perf_counter() - start < 12                           # it was 40 s; now about 2


def test_overlay_labels_paints_once_per_colour_with_the_same_values():
    from fullseye import annotate
    rng = np.random.default_rng(0)
    image, labels = rng.random((40, 50, 3)), np.kron(rng.integers(0, 20, (8, 10)), np.ones((5, 5), int))
    one_by_one = image
    for n in range(1, 20):                                            # each label alone, on top of the last
        one_by_one = annotate.overlay_labels(one_by_one, np.where(labels == n, n, 0), alpha=0.3)
    np.testing.assert_allclose(annotate.overlay_labels(image, labels, alpha=0.3), one_by_one, rtol=2.3e-10)
