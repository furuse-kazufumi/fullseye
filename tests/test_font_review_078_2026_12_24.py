"""A line break inside a table cell makes its row taller instead of drawing over the next row (review 078)."""
import numpy as np
import pytest

import annotate


@pytest.mark.parametrize("brk", ["\r", "\u2028", "\x85", "\x1e"])
def test_a_break_in_a_cell_grows_its_row(brk):
    """R123_FONT-1: 'CD' was drawn on top of the next row ('EFGH') or cut at the table edge."""
    plain = annotate.annotate_table_layout("name\tvalue\nAB\t1\nEFGH\t2", (10, 10), font_size=20)
    lay = annotate.annotate_table_layout("name\tvalue\nAB%sCD\t1\nEFGH\t2" % brk, (10, 10), font_size=20)
    lh = plain["row_h"]
    assert lay["rect"][3] == plain["rect"][3] + lh                 # one line taller
    assert lay["row_y"][2] - lay["row_y"][1] == 2 * lh              # the next row starts below both lines
    one = annotate.annotate_table_layout("AB%sCD\t1" % brk, (10, 10), font_size=20)
    assert one["rect"][3] >= 2 * lh                               # the second line is inside the table
    img = annotate.annotate_table(np.zeros((200, 300, 3)), "name\tvalue\nAB%sCD\t1\nEFGH\t2" % brk, (10, 10),
                                  box_alpha=0.0, font_size=20)
    assert img.shape == (200, 300, 3)


def test_a_table_of_one_line_cells_is_unchanged():
    text = "名前\t値\nA\t1.5\nB\t22.25"
    lay = annotate.annotate_table_layout(text, (10, 10), header=True)
    assert [y - lay["row_y"][0] for y in lay["row_y"]] == [0, lay["row_h"] + lay["row_h"] // 3,
                                                           2 * lay["row_h"] + lay["row_h"] // 3]
    assert lay["rect"][3] == 2 * 6 + 3 * lay["row_h"] + lay["row_h"] // 3


def test_text_along_a_path_markers_and_roads_clean_breaks_and_direction_marks():
    """R123_FONT-2: these entry points judged and drew the raw string (boxes for LRE/PDF, refusal of LRM + CRLF)."""
    import roadjp
    img = np.zeros((220, 420, 3))
    path = [(20, 150), (400, 150)]
    a = annotate.annotate_text_path(img, "a\u202ab\u202c", path, font_size=24)
    b = annotate.annotate_text_path(img, "ab", path, font_size=24)
    assert np.array_equal(a, b)
    annotate.annotate_text_path(img, "a\u200e\r\nb", path, font_size=24)          # was refused as needing shaping
    m1 = annotate.annotate_markers(img, [(200, 110)], labels=["a\u202ab\u202c"], radius=80, font_size=20)
    m2 = annotate.annotate_markers(img, [(200, 110)], labels=["ab"], radius=80, font_size=20)
    assert np.array_equal(m1, m2)
    assert np.array_equal(roadjp._text_mask(220, 420, "a\u202ab\u202c", 200, 110, 24),
                          roadjp._text_mask(220, 420, "ab", 200, 110, 24))


def test_the_raster_drawing_judges_the_cleaned_text():
    import optdraw
    optdraw._raster_font_for("a\u200e\r\nb", None)        # was refused as needing complex shaping
