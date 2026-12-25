"""Text cleaning after the review of round 127: CR LF rows, text along a path, two-line markers, empty labels
(R127 DRAW-FONT-1..4, DRAW-MISSED-5)."""
import csv
import io

import numpy as np
import pytest

import annotate
import roadjp


def test_a_table_with_cr_lf_row_ends_is_laid_out_as_with_lf():
    """R127 DRAW-FONT-1: 84 px high on 1.3.2, 156 px with the CR counted as a second line."""
    lf = annotate.annotate_table_layout("part\tmm\nP1\t1.5\n", (10, 10), font_size=20)
    crlf = annotate.annotate_table_layout("part\tmm\r\nP1\t1.5\r\n", (10, 10), font_size=20)
    assert crlf["rect"] == lf["rect"] and crlf["row_y"] == lf["row_y"]
    assert [c["text"] for c in crlf["cells"]] == ["part", "mm", "P1", "1.5"]


def test_a_csv_writer_table_fits_where_the_lf_table_fits():
    """R127 DRAW-FONT-1: a 13-row table written by csv.writer was refused as too large for 640 x 480."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t")
    w.writerow(["part", "x mm", "y mm"])
    for i in range(12):
        w.writerow(["P%d" % i, "%.2f" % (i * 1.5), "%.2f" % (i * 0.25)])
    text = buf.getvalue()
    assert "\r\n" in text
    img = annotate.annotate_table(np.full((480, 640, 3), 0.2), text, (10, 10))
    ref = annotate.annotate_table(np.full((480, 640, 3), 0.2), text.replace("\r\n", "\n"), (10, 10))
    assert np.array_equal(img, ref)


def test_a_lone_cr_inside_a_cell_still_grows_the_row():
    plain = annotate.annotate_table_layout("a\tb\nAB\t1\r\n", (10, 10), font_size=20)
    two = annotate.annotate_table_layout("a\tb\nAB\rCD\t1\r\n", (10, 10), font_size=20)
    assert two["rect"][3] == plain["rect"][3] + plain["row_h"]


def test_the_layout_gives_each_row_its_height():
    """R127 DRAW-FONT-4: only the height of one line was given, so a grown last row had no height."""
    lay = annotate.annotate_table_layout("name\tvalue\nAB\rCD\t1\nEFGH\t2", (10, 10), font_size=20)
    hs = lay["row_hs"]
    assert len(hs) == 3 and hs[1] == 2 * lay["row_h"] and hs[0] == hs[2] == lay["row_h"]
    assert lay["row_y"][2] - lay["row_y"][1] == hs[1]


@pytest.mark.parametrize("text", ["a\u200e\r\nb", "Lane\u200e 3\r\nKeep", "a\u2066b\u2069\r\nc"])
def test_text_along_a_path_takes_direction_marks_before_a_line_break(text):
    """R127 DRAW-FONT-2: refused as 'needs complex shaping' while its layout took it (1.3.2 drew it)."""
    img = annotate.annotate_text_path(np.zeros((220, 420, 3)), text, [(20, 150), (400, 150)], font_size=24)
    assert img.max() > 0


def _ink_centre(img):
    ys, xs = np.nonzero(img[..., 1] > 0.5)
    return xs.mean(), ys.mean(), np.hypot(xs - 200, ys - 110).max()


@pytest.mark.parametrize("label", ["AB\r\nCD", "AB\u2028CD", "AB\rCD", "AB\nCD"])
def test_a_two_line_marker_label_is_centred_in_its_disc(label):
    """R127 DRAW-FONT-3: the ink sat 24 px left and 12 px below the marker, out to 46 px on a 40 px disc."""
    img = annotate.annotate_markers(np.zeros((220, 420, 3)), [(200, 110)], labels=[label], radius=40, font_size=20,
                                    color=(1.0, 0.0, 0.0), text_color=(0.0, 1.0, 0.0))
    cx, cy, reach = _ink_centre(img)
    assert abs(cx - 200) < 3 and abs(cy - 110) < 3 and reach <= 40.5


@pytest.mark.parametrize("label", ["P1\r", "P1\r\n", "10\u2029"])
def test_a_trailing_break_does_not_move_a_marker_label(label):
    """R127 DRAW-FONT-3: a trailing break put the label 10 px to the left."""
    kw = dict(radius=20, font_size=16, color=(1.0, 0.0, 0.0), text_color=(0.0, 1.0, 0.0))
    a = annotate.annotate_markers(np.zeros((220, 420, 3)), [(200, 110)], labels=[label], **kw)
    b = annotate.annotate_markers(np.zeros((220, 420, 3)), [(200, 110)], labels=[label.rstrip("\r\n\u2029")], **kw)
    assert np.array_equal(a, b)


def test_a_two_line_marker_that_does_not_fit_is_refused():
    with pytest.raises(ValueError, match="does not fit"):
        annotate.annotate_markers(np.zeros((220, 420, 3)), [(200, 110)], labels=["ABCD\r\nEFGH"], radius=12,
                                  font_size=20)


@pytest.mark.parametrize("label", ["\u200e", "\r\n", "\u2028"])
def test_a_marker_label_of_marks_or_breaks_only_is_refused(label):
    """R127 DRAW-MISSED-5: an empty disc came back without a word."""
    with pytest.raises(ValueError, match="nothing to draw"):
        annotate.annotate_markers(np.zeros((60, 60, 3)), [(30, 30)], labels=[label], radius=12, font_size=14)


def test_an_empty_marker_label_still_draws_a_plain_disc():
    img = annotate.annotate_markers(np.zeros((60, 60, 3)), [(30, 30)], labels=[""], radius=12, font_size=14)
    assert img.max() > 0


def test_a_line_break_alone_draws_the_plain_disc_of_1_3_3():
    kw = dict(radius=12, font_size=14)
    plain = annotate.annotate_markers(np.zeros((60, 60, 3)), [(30, 30)], labels=[""], **kw)
    assert np.array_equal(annotate.annotate_markers(np.zeros((60, 60, 3)), [(30, 30)], labels=["\n"], **kw), plain)


def test_a_road_text_of_direction_marks_only_is_refused():
    with pytest.raises(ValueError, match="nothing to draw"):
        roadjp._text_mask(60, 120, "\u200e", 60.0, 30.0, 14)
