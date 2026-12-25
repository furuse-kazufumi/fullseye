"""1.3.3 が描いた文字列は、組版(libraqm)が要る文字でも描き続ける(2026-12-25)。

字が渡されたフォント(font_path)に全部ある時、1.3.3 は表・印・枠・曲線に沿う文字をそのまま描いていた。断るのは、
1.3.3 も字が無いと断っていた文字列(代わりのフォントを探した時)だけ。
"""
import numpy as np
import pytest

import annotate
import roadjp

pytest.importorskip("PIL.ImageFont")

HEBREW = "\u05e9\u05dc\u05d5\u05dd"


@pytest.fixture
def sans(monkeypatch):
    """ヘブライ文字のある DejaVu Sans(matplotlib に同梱)。組版は libraqm の無い機械と同じにする。"""
    font_manager = pytest.importorskip("matplotlib.font_manager")
    monkeypatch.setattr(annotate, "_layout_is_basic", lambda font: True)
    return font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans"), fallback_to_default=False)


@pytest.mark.parametrize("text", [HEBREW, "A " + HEBREW + " 12"])
def test_every_text_function_draws_with_a_given_font(sans, text):
    img = np.zeros((220, 420, 3))
    path = [(20, 150), (400, 150)]
    drawn = [annotate.annotate_table(img, text + "\t1\nb\t2", (10, 10), font_size=18, font_path=sans),
             annotate.annotate_markers(img, [(200, 110)], labels=[text], radius=90, font_size=18, font_path=sans),
             annotate.annotate_text_path(img, text, path, font_size=20, font_path=sans)]
    for out in drawn:
        assert out.shape == img.shape and np.count_nonzero(out) > 50
    assert annotate.measure_text(text, font_size=18, font_path=sans)["width"] > 0
    assert roadjp._text_mask(100, 200, text, 100, 50, 20, font_path=sans).sum() > 10


def test_the_layout_along_a_path_needs_no_glyphs():
    lay = annotate.annotate_text_path_layout(HEBREW, [(0, 0), (300, 0)], font_size=20)
    assert [c["char"] for c in lay["chars"]] == list(HEBREW)


def test_a_fallback_font_is_not_used_for_text_it_would_break(sans, monkeypatch):
    # 1.3.3 は「字が無い」と断っていた。代わりのフォントに字があっても、並べ替えの要る文字は断る
    monkeypatch.setattr(annotate, "_first_font_has", lambda text, font_path=None: False)
    with pytest.raises(ValueError, match="complex shaping"):
        annotate.measure_text(HEBREW, font_size=18)
