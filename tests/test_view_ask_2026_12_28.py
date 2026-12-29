"""Ask an AI from a window with a result: nothing goes out by opening it, what is shown is what is handed over, values only when somebody chooses them."""
import re

import numpy as np
import pytest

pytest.importorskip("PySide6")

import fullseye_view as view
import fullseye_view_ask as asking
import studio_ask
from _view_desk import desk, empty_clipboard  # noqa: F401
from test_windows_134_2026_12_25 import person  # noqa: F401

PICTURE = np.full((60, 80), 137, np.uint8)
PICTURE[20:30, 30:50] = 211


def test_the_words_exist_in_every_language():
    for text, words in asking.WORDS.items():
        assert len(words) == 6 and all(words), text
        assert all(w.count("%s") == text.count("%s") for w in words), text


def test_the_text_of_a_window_is_asked_like_the_others():
    for lang in ("ja", "en", "ko", "xx"):
        done = studio_ask.build_prompt("window", lang, "", window="name: " + "C" + ":\\Users\\someone\\secret\\part.png\n{q} %s")
        assert done.kind == "window" and done.question and "part.png" in done and "someone" not in done and "secret" not in done and done.paths_hidden == 1
        assert "{q} %s" in done
    with pytest.raises(studio_ask.AskError):
        studio_ask.build_prompt("window", "en", "q", window=" ")
    assert "window" not in studio_ask.KINDS                      # Studio offers what it did


def test_no_word_of_the_dialog_speaks_of_studio(person):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 420, 380))
    person.does("windows[1].ask_ai()")
    for code in ("en", "ja", "zh", "tw", "ko", "de", "hi"):
        person.does("setattr(__import__('fullseye_view_widget'), '_language', %r)" % code)
        person.does("windows[1].ask_dialog.retranslate()")
        said = person.does("[t for w in windows[1].ask_dialog.findChildren(QtWidgets.QWidget) for t in (w.toolTip(), w.text() if hasattr(w, 'text') else '')] + [windows[1].ask_dialog.windowTitle()]")
        assert len([t for t in said if t]) > 10 and not [t for t in said if "Studio" in t], code
        assert person.does("windows[1].ask_dialog.kind_box.count()") == 2
        if code != "en":
            assert person.does("windows[1].ask_dialog.with_values.text()") != "Also hand over the values that the window shows"


def test_values_only_when_somebody_chooses_them_and_the_shown_text_is_the_text_that_goes(person):  # noqa: F811
    view.show(PICTURE, "holes", place=(0, 0, 520, 480), source="otsu")
    person.does("setattr(windows[1].pane.canvas, 'mark', (35, 25))")
    person.does("setattr(__import__('studio_ask_qt'), 'OPEN_URL_HOOK', lambda url: (service.__dict__.setdefault('went', []).append(url), True)[1])")
    person.does("QtWidgets.QApplication.clipboard().setText('mine')")
    person.does("windows[1].ask_ai()")
    assert person.does("[service.__dict__.get('went'), QtWidgets.QApplication.clipboard().text()]") == [None, "mine"]          # opening: nothing out, nothing copied
    shown = person.does("windows[1].ask_dialog.preview.toPlainText()")
    assert "holes" not in shown and "size: 80 × 60 px" in shown and "result of: otsu" in shown and "not included: the picture itself, names, values" in shown
    assert "Shift + drag" in shown and "211" not in shown and "marked" not in shown
    assert shown == person.does("str(windows[1].ask_dialog.prompt())")
    person.does("windows[1].ask_dialog.with_values.setChecked(True)")
    more = person.does("windows[1].ask_dialog.preview.toPlainText()")
    assert re.search(r"marked value: .*211", more) and "marked point: 35, 25" in more and "not included: the picture itself, names)" in more and "holes" not in more
    assert person.does("service.__dict__.get('went')") is None
    person.does("windows[1].ask_dialog.copy_question()")
    assert person.does("QtWidgets.QApplication.clipboard().text()") == more
    person.does("[windows[1].ask_dialog.close(), windows[1].ask_ai()] and None")
    assert person.does("windows[1].ask_dialog.with_values.isChecked()") is False and "211" not in person.does("windows[1].ask_dialog.preview.toPlainText()")


def test_other_windows_keep_their_numbers_to_themselves(person):  # noqa: F811
    view.show(PICTURE, "a", kind="chart", place=(0, 0, 420, 380))
    view.show("the secret line 4711", "b", kind="text", place=(0, 0, 420, 380))
    chart = person.does("__import__('fullseye_view_ask').facts(windows[1])")
    assert "137" not in chart and "mean" not in chart and "values shown" not in chart
    assert "values shown:" in person.does("__import__('fullseye_view_ask').facts(windows[1], True)")
    for values in (False, True):
        assert "4711" not in person.does("__import__('fullseye_view_ask').facts(windows[2], %r)" % values)


def test_a_name_goes_in_only_when_somebody_chooses_it(person, tmp_path):  # noqa: F811
    """It may be the one of a patient. A name that was given is treated like the one of a file, and so is a source that is no operator."""
    from PIL import Image
    folder = tmp_path / "clinic"
    folder.mkdir()
    Image.fromarray(PICTURE).save(folder / "Yamada Taro 19700101.png")
    view.show(str(folder / "Yamada Taro 19700101.png"), place=(0, 0, 420, 380))
    view.show(PICTURE, "Yamada Taro", window="Suzuki", place=(0, 0, 420, 380), source="Yamada_Taro.dcm")
    view.show(PICTURE, "Yamada", kind="chart", place=(0, 0, 420, 380), source="otsu")
    say = "__import__('fullseye_view_ask').facts(windows[%d], %r, %r)"
    for number in (1, 2, 3):
        for values in (False, True):
            text = person.does(say % (number, values, False))
            assert not re.search("yamada|taro|suzuki|1970|clinic", text, re.I), (number, values)
    assert "shows: a picture opened from a file" in person.does(say % (1, False, False))
    assert "opened from a file" not in person.does(say % (2, False, False)) and "result of" not in person.does(say % (2, False, False))
    assert "result of: otsu" in person.does(say % (3, False, False))
    named = person.does(say % (1, False, True))
    assert "Yamada Taro 19700101" in named and "clinic" not in named
    named = person.does(say % (2, False, True))
    assert "name: Yamada Taro" in named and "result of: Yamada_Taro.dcm" in named
    person.does("[windows[1].ask_ai(), windows[1].ask_dialog.with_names.setChecked(True)] and None")
    assert "Yamada" in person.does("windows[1].ask_dialog.preview.toPlainText()")
    person.does("windows[1].ask_ai()")                           # opened again: off
    assert person.does("windows[1].ask_dialog.with_names.isChecked()") is False and "Yamada" not in person.does("windows[1].ask_dialog.preview.toPlainText()")
