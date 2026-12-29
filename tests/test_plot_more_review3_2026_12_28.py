"""What the third independent review found in the charts of a table. Two inputs for each that the review did not use; all failed before the repair,
except those named ``..._still_...``."""
import math
import re

import numpy as np
import pytest

import fullseye_plot as fp
from fullseye_plot_draw import View


def seen(plot, size=(960, 600), lang="en"):
    view = View(plot)
    scene = view.whole(*size, lang=lang)
    view.frame = view.last
    return view, scene, view.frame["panels"][0]


def click(view, x, y):
    view.press(x, y)
    view.release()
    return view.selection()


def said(plot, size, words, lang="en"):
    """The sentence of the figure itself, which may be broken into lines."""
    return words.replace(" ", "") in "".join(s[3] for s in seen(plot, size, lang)[1] if s[0] == "text").replace(" ", "")


@pytest.mark.parametrize("turned", [False, True])
@pytest.mark.parametrize("first, second", [(-7.0, 7.0), (7.0, -7.0)])
def test_the_click_selects_the_value_that_gave_the_colour(turned, first, second):
    line = np.zeros(1800)
    line[901], line[902] = first, second                         # as far below the median as above it, in one pixel
    p = fp.plot(line[:, None] if turned else line[None], "heatmap")
    view, scene, place = seen(p, (420, 380))
    pixels = next(s for s in scene if s[0] == "image")[5].astype(int)
    odd = np.argwhere(np.abs(pixels[:, :, 0] - pixels[:, :, 2]) > 60)
    assert len(odd) >= 1                                         # a coloured pixel is there to click
    x, y, w, h = place["box"]
    for i, j in odd[[0, -1]]:
        found = click(view, x + (j + 0.5) * w / pixels.shape[1], y + (i + 0.5) * h / pixels.shape[0])["values"]
        assert found == [7.0 if pixels[i, j, 0] > pixels[i, j, 2] else -7.0]


@pytest.mark.parametrize("second, size", [([5, 5, 5, 5, 5, 5, 3.1, 5, 5, 5] * 3, (420, 400)), ([40, 41, 39, 21, 40, 42, 40, 41] * 4, (520, 360))])
def test_a_click_in_a_bar_selects_the_bar(second, size):
    count = len(second)
    view, _scene, place = seen(fp.plot({"pieces": [12] * count, "percent": second}, "combo", second="percent"), size)
    half, step = view.frame["look"].em * 0.32, place["box"][2] / count
    dots = [g for kind, g, _cell in view.frame["hits"] if kind == "dot"]
    tried = 0
    for kind, (x, y, w, h), cell in [hit for hit in view.frame["hits"] if hit[0] == "rect"]:
        for dx, dy, *_more in dots:
            if x < dx < x + w and y < dy < y + h:
                for spot in ((dx, dy + 1.5 * half), (dx, dy - 1.5 * half)):          # beside the mark, in the bar
                    if y < spot[1] < y + h:
                        assert click(view, *spot)["cells"] == [[cell // 2, 0]]
                        tried += 1
                assert click(view, dx, dy)["cells"] == [[cell // 2, 1]]              # on the mark
    assert tried > 5 and step > 0


def test_a_mark_over_no_bar_is_still_hit_from_beside_it():
    view, _scene, _place = seen(fp.plot({"pieces": [1, 2, 1], "percent": [80, 90, 85]}, "combo", second="percent"))
    for kind, g, cell in view.frame["hits"]:
        if kind == "dot" and cell != 3:
            assert click(view, g[0], g[1] - g[2])["cells"] == [[cell // 2, 1]]


@pytest.mark.parametrize("shape, size", [((1, 290), (330, 260)), ((290, 4), (400, 300))])
def test_a_figure_with_cells_in_one_pixel_says_so(shape, size):
    p = fp.plot(np.arange(math.prod(shape), dtype=float).reshape(shape), "heatmap")
    assert "cells of pixels" in seen(p, size)[0].frame and said(p, size, "differs most from the median")
    assert said(p, size, "中央値から最も離れた", "ja")
    assert "differs most" in " ".join(re.findall(r">([^<>]+)</text>", p.svg(*size)))      # a line may end between the two words


@pytest.mark.parametrize("shape, size", [((1, 420), (1300, 500)), ((260, 3), (900, 900))])
def test_a_figure_with_room_for_each_cell_does_not_say_so(shape, size):
    p = fp.plot(np.arange(math.prod(shape), dtype=float).reshape(shape), "heatmap")
    assert "cells of pixels" not in seen(p, size)[0].frame and not said(p, size, "differs most") and not p.notes


@pytest.mark.parametrize("values, slices", [([4, 0, 6, 3, 8, 2, 9, 0], None), ([4, None, 6, 3, 8, 2, 9, 0, 5], 7)])
def test_the_note_of_a_pie_counts_its_slices(values, slices):
    p = fp.plot(values, "pie")
    drawn = [cell for kind, _g, cell in seen(p)[0].frame["hits"]]
    found = [n for n in p.notes if "slices" in n]
    assert found == [] and len(drawn) == 6 if slices is None else len(drawn) == slices and "%d slices" % slices in found[0]


@pytest.mark.parametrize("kind", ["bar", "combo"])
@pytest.mark.parametrize("empty", ["", "OVER"])
def test_an_empty_column_that_was_asked_for_is_a_gap(tmp_path, kind, empty):
    path = tmp_path / "probes.csv"
    path.write_text("lot,CH1,CH2\n" + "".join("L%d,%d,%s\n" % (i, 20 + i, empty) for i in range(9)), encoding="utf-8")
    p = fp.plot(path, kind, value=["CH1", "CH2"], names="lot", **({"second": "CH2"} if kind == "combo" else {}))
    assert p.table["CH1"] == list(range(20, 29)) and p.table["CH2"] == [None] * 9
    assert (p.facts["read"].get("missing") == {"CH2": {"OVER": 9}}) == bool(empty)
    seen(p)


@pytest.mark.parametrize("kind", ["bar", "waterfall"])
def test_how_the_file_was_read_and_its_unit_reach_the_charts_of_a_table(tmp_path, kind):
    path = tmp_path / "k.csv"
    path.write_bytes("Prüfplatz 3\nTeil;Länge\n;mm\nA;1,5\nB;2,5\nC;OVER\nSumme;4,0\n".encode("cp1252"))
    p = fp.plot(path, kind, value="Länge", names="Teil", encoding="cp1252")
    for one in (p, fp.from_item(fp.pack(p)), p.as_kind("treemap")):
        assert one.unit == "mm" and one.facts["read"]["decimal"] == "," and one.facts["read"]["header"] == 2
        assert "Summe" in one.notes[0] and any("OVER" in n for n in one.notes)
        assert one.values[[0, 1, 3]].tolist() == [1.5, 2.5, 4.0] and np.isnan(one.values[2])
