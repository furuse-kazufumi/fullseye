"""The suggestion box: what goes into the draft and what does not, links that are never cut, and a window that sends nothing by itself."""
import glob
import os
import re
import socket
import subprocess
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

import fullseye_suggest as core
import studio_ask
from fullseye_suggest_words import LANGUAGES, WORDS, _word

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE = ("author", "example", "com")
WIN = "C" + ":\\Users\\hanako\\Kunde Meier\\teil 7.png"
POSIX = "/ho" + "me/hanako/kunde/teil.png"


@pytest.fixture
def named(monkeypatch):
    for key, value in (("USERNAME", "hanako"), ("USER", "hanako"), ("COMPUTERNAME", "LINE3-PC"), ("SOME_API_KEY", "zebra-crossing-9")):
        monkeypatch.setenv(key, value)


# -- the core ------------------------------------------------------------------------------ #
@pytest.mark.parametrize("text, gone", [
    ("cannot open '%s': no such file" % WIN, ("hanako", "Meier", "teil", "Users")),
    ("cannot open %s: no such file" % POSIX, ("hanako", "kunde", "teil")),
    ("see kunde/lauf3/teil.png and lauf\\neu\\x", ("kunde", "lauf", "teil", "neu")),
    ("folder kunde/lauf3/bilder is empty", ("kunde", "lauf3", "bilder")),
    ("teil_meier.tif is 16 bit", ("teil", "meier")),
    ("Hanako on line3-pc", ("anako", "line3")),
    ("password=hunter2 and api_key: 'abc def'", ("hunter2", "abc", "def")),
    ("パスワードは hunter2", ("hunter2",)),
    ("Authorization: Bearer abc.def-ghi", ("abc.def",)),
    ("zebra-crossing-9 was refused", ("zebra",)),
    ("MY_SETTING=blue", ("blue",)),
    ("key gh" + "p_" + "a1B2" * 9, ("a1B2",)),
    ("mail hanako.s@firma.example or https://intern.firma.example/x?y=1 at 10.1.2.3:80", ("firma", "intern", "10.1.2")),
])
def test_what_must_not_go_out_is_taken_out(named, text, gone):
    done = core._redact(text, strict=True)
    assert not [g for g in gone if g in done], done
    assert core.MARK in done and core._redact(done, strict=True) == done


def test_ordinary_words_stay(named):
    for text in ("円の直径を測りたい。幅/高さ/奥行きの順", "1/2 of 3.5 px at (10, 20) 😀 `x` #3 & 50 %", "version 3.11.9, 10.0.26300",
                 "see https://github.com/furuse-kazufumi/fullseye/issues", "a\nb\n\nc"):
        assert core._redact(text) == text


def test_names_given_by_the_caller_are_taken_out():
    assert core._redact("window Meier 7 is empty", ("Meier 7",)) == "window […] is empty"


def test_the_draft_has_the_headings_of_the_form_and_only_plain_settings(named):
    made = core._draft("trouble", "穴が測れない\n二行目", operator="otsu", message="@everyone failed on %s ``` x" % WIN,
                      settings={"a": 0.25, "on": True, "mode": "fast", "picture": object(), "table": [[1] * 20] * 20, "file_path": "x", "token": "t", "note": WIN})
    assert made.title == "[Trouble / 困った] 穴が測れない" and "二行目" in made.body
    for text in ("operator: otsu", "a = 0.25", "on = True", "mode = fast", "Python: "):
        assert text in made.body
    assert not re.search("picture|table =|file_path|token|hanako|Meier|object at", made.body)
    assert "\n````\n@everyone" in made.body                       # in a longer fence than the one inside: nobody is called
    form = open(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", core.FORMS["trouble"]), encoding="utf-8").read()
    assert "## " + core.HEADINGS["trouble"] in form and "## " + core.ENVIRONMENT in form
    assert "operator" not in core._draft("trouble", "x", operator="otsu", message="m", context=False).body


def test_every_kind_has_its_form():
    for kind in core.KINDS:
        form = open(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", core.FORMS[kind]), encoding="utf-8").read()
        assert "## " + core.HEADINGS[kind] in form and "## " + core.ENVIRONMENT in form


@pytest.mark.parametrize("system, release, version, told", [
    ("Linux", "6.6.87.2-microsoft-standard-WSL2", "#1 SMP", "OS: Linux 6.6.87"), ("Linux", "6.8.0-45-line3", "#45", "OS: Linux 6.8.0"),
    ("Darwin", "24.1.0", "Darwin Kernel", "OS: Darwin 24.1.0"), ("Windows", "10", "10.0.26300", "OS: Windows 10.0.26300")])
def test_a_draft_that_nobody_changed_is_not_changed_when_it_goes(named, monkeypatch, system, release, version, told):
    for name, value in (("system", system), ("release", release), ("version", version), ("node", "")):
        monkeypatch.setattr(core.platform, name, lambda value=value: value)
    made = core._draft("trouble", "x", operator="otsu", message="failed on %s" % WIN)
    assert told + "\n" in made.body and core._checked(made) == made


def test_nothing_to_say():
    for words in ("", "  \n ", None):
        with pytest.raises(core._SuggestError):
            core._draft("wish", words, operator="otsu")
    assert "(no words" in core._draft("trouble", "", message="it failed").body
    with pytest.raises(core._SuggestError):
        core._draft("other", "x")


@pytest.mark.parametrize("words", ["plain", "改行\r\nあり\tタブ", "& # + % ? = \" ' < > {q} %s", "絵文字 😀 と 日本語", "half \ud83d end"])
def test_the_link_gives_back_the_text(words):
    made = core._draft("wish", words, context=False)
    link = core._github_link(made, "linux")
    asked = parse_qs(urlsplit(link.url).query, strict_parsing=True)
    clean = studio_ask._clean(words).strip()
    assert link.whole and link.url.isascii() and not re.search(r"\s", link.url) and clean in asked["body"][0] and asked["title"] == [made.title]
    assert asked["template"] == ["wish_or_praise.md"] and link.url.startswith(core.ISSUES + "/new?")


@pytest.mark.parametrize("system", ["win32", "linux", "darwin"])
def test_a_long_text_is_not_cut_but_copied(system, monkeypatch):
    monkeypatch.setattr(core, "AUTHOR_PARTS", EXAMPLE)
    seen = set()
    for n in range(1, 900, 7):
        made = core._draft("wish", "あ" * n, context=False)
        for link in (core._github_link(made, system), core._mail_link(made, system)):
            assert len(link.url) < studio_ask.url_max(system)
            assert ("あ" * n in unquote(link.url)) == link.whole and (link.whole or "body=" not in link.url)
            seen.add(link.whole)
        assert "あ" * n in core._as_text(made)
    assert seen == {True, False}


def test_the_mail(monkeypatch):
    monkeypatch.setattr(core, "AUTHOR_PARTS", ())
    made = core._draft("praise", "よい & 速い\n二行目", context=False)
    assert core._author_address() == "" and core._mail_link(made) is None
    monkeypatch.setattr(core, "AUTHOR_PARTS", EXAMPLE)
    link = core._mail_link(made, "linux")
    head, _, rest = link.url.partition("?")
    assert head == "mailto:author@example.com" and "%0D%0A" in rest and "+" not in rest and parse_qs(rest)["body"][0].replace("\r\n", "\n") == made.body.rstrip("\n")


def test_the_box_is_only_in_the_program():
    """No page tells of the box or its address: README, documents, the page of the package. The changelog may name the feature, not the address."""
    names, address = ("suggestion box", "fullseye suggest", "目安箱"), core._author_address()
    pages = [p for p in glob.glob(os.path.join(ROOT, "docs", "**", "*"), recursive=True) if p.endswith((".md", ".html", ".json", ".txt", ".xml"))]
    pages += glob.glob(os.path.join(ROOT, "*.md")) + glob.glob(os.path.join(ROOT, "skills", "**", "*.md"), recursive=True) + glob.glob(os.path.join(ROOT, "fullseye", "data", "*.json"))
    assert len(pages) > 50
    for page in pages:
        with open(page, encoding="utf-8", errors="replace") as f:
            text = f.read().lower()
        if os.path.basename(page) != "CHANGELOG.md":
            assert not [n for n in names if n in text], page
        assert not address or address.lower() not in text, "the address of the box stands in %s" % os.path.basename(page)


def test_the_words_exist_in_every_language():
    for text, words in WORDS.items():
        assert len(words) == len(LANGUAGES) and all(words) and all(w.count("%s") == text.count("%s") for w in words), text


def test_the_command(capsys, monkeypatch):
    monkeypatch.setattr(core, "AUTHOR_PARTS", EXAMPLE)
    assert core._main(["--print", "--kind", "wish", "--op", "otsu", "more", "colours"]) == 0
    out = capsys.readouterr().out
    assert "more colours" in out and "operator: otsu" in out and core.ISSUES + "/new?" in out and "example.com" not in out
    assert core._main(["--print"]) == 2


# -- the window ---------------------------------------------------------------------------- #
@pytest.fixture
def box(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    qt = pytest.importorskip("PySide6.QtWidgets")
    import fullseye_suggest_qt as window
    import studio  # noqa: F401 - before the network and new processes are refused: some backends look for their programs when they are loaded
    app = qt.QApplication.instance() or qt.QApplication([])

    def no_network(*_a, **_k):
        raise AssertionError("the network was used")
    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(subprocess, "Popen", no_network)
    went, copied = [], []
    monkeypatch.setattr(window, "OPEN_HOOK", lambda url: went.append(url) or True)
    monkeypatch.setattr(window, "COPY_HOOK", copied.append)
    monkeypatch.setattr(core, "AUTHOR_PARTS", ())
    monkeypatch.setattr(core.platform, "node", lambda: "")
    dialog = window._SuggestDialog(None, lambda: {"operator": "otsu", "message": "cannot open '%s'" % WIN, "private": ["Meier"]}, lambda: "en")
    dialog.went, dialog.copied, dialog.app = went, copied, app
    yield dialog
    dialog.hide()
    dialog.deleteLater()
    app.processEvents()


def test_opening_and_writing_sends_nothing(box):
    box.open_for()
    box.comment.setPlainText("the hole is not found")
    box.choices["wish"].click()
    box.app.processEvents()
    assert box.went == box.copied == [] and "the hole is not found" in box.body.toPlainText()
    assert "otsu" in box.body.toPlainText() and "Meier" not in box.body.toPlainText()
    assert box.kind() == "wish" and box.title.text().startswith("[Wish")
    assert box.public.isVisible() and box.public.text() == "GitHub can be read by everybody." and box.public.y() < box.github.y()


def test_the_link_is_the_text_that_is_shown(box):
    box.open_for("wish", "more colours")
    box.with_context.setChecked(False)
    box.github.click()
    asked = parse_qs(urlsplit(box.went[0]).query)
    assert len(box.went) == 1 and box.copied == [] and asked["title"] == [box.title.text()] and asked["body"][0].strip() == box.body.toPlainText().strip()


def test_a_long_text_goes_over_the_clipboard(box):
    box.open_for("wish", "あ" * 3000)
    assert "too long" in box.note.text()
    box.github.click()
    assert "body=" not in box.went[0] and "あ" * 3000 in box.copied[0]


def test_nothing_written_nothing_to_press(box):
    box._about = lambda: {}
    box.open_for()
    assert not (box.github.isEnabled() or box.copy.isEnabled()) and box.cancel.isEnabled()


def test_a_change_by_hand_stays_and_is_looked_at_again(box):
    box.open_for("wish", "x")
    box.body.setPlainText("my own text about %s" % WIN)
    box.comment.setPlainText("y")
    assert "my own text" in box.body.toPlainText() and box.again.isVisible() and not box.comment.isEnabled()
    box.github.click()
    assert box.went == [] and "[…]" in box.body.toPlainText() and "hanako" not in box.body.toPlainText()      # first the person sees what changed
    box.github.click()
    assert len(box.went) == 1 and "hanako" not in unquote(box.went[0])
    box.again.click()
    assert "my own text" not in box.body.toPlainText() and box.comment.isEnabled()


def test_the_mail_comes_first_and_only_with_an_address(box, monkeypatch):
    box.open_for("wish", "x")
    assert not box.mail.isVisible() and box.github.isVisible() and box.copy.isVisible()
    monkeypatch.setattr(core, "AUTHOR_PARTS", EXAMPLE)
    box.with_context.setChecked(False)
    box.app.processEvents()
    assert box.public.text().startswith("Mail is read by the author only") and box.public.y() < box.mail.y()
    assert box.mail.isVisible() and box.mail.y() < box.github.y() and "author@example.com" in box.note.text()
    box.mail.click()
    assert box.went[0].startswith("mailto:author@example.com?subject=")
    box.with_context.setChecked(True)
    box.comment.setPlainText("あ" * 3000)
    box.mail.click()
    assert box.went[1] == "mailto:author@example.com" and "あ" * 3000 in box.copied[0]


def test_closing_asks_once_and_keeps_nothing(box):
    box.open_for("wish", "half a thought")
    box.cancel.click()
    assert box.isVisible() and "not kept" in box.said.text()
    box.close()
    assert not box.isVisible() and box.comment.toPlainText() == box.body.toPlainText() == ""
    box.open_for("wish", "copied")
    box.copy.click()
    box.close()                                                  # it went somewhere: no question
    assert not box.isVisible() and box.went == []
    box.open_for()
    box.close()
    assert not box.isVisible()


@pytest.mark.parametrize("code", ("en",) + LANGUAGES)
def test_a_narrow_window_shows_every_button_with_its_words(box, code, monkeypatch):
    monkeypatch.setattr(core, "AUTHOR_PARTS", EXAMPLE)
    box._lang = lambda: code
    box.open_for("wish", "x")
    box.resize(box.minimumSizeHint())
    box.app.processEvents()
    for button in (box.mail, box.github, box.copy, box.cancel):
        assert box.rect().contains(button.geometry()) and button.width() >= button.minimumSizeHint().width(), button.text()
        assert button.text() and not button.visibleRegion().isEmpty()


@pytest.mark.parametrize("code", ("en",) + LANGUAGES)
def test_the_three_kinds_are_always_seen(box, code):
    box._lang = lambda: code
    box.open_for("wish", "x")
    choices = list(box.choices.values())
    together = sum(c.sizeHint().width() for c in choices)
    for wide in (True, False):
        box.resize(2 * together + 100 if wide else box.minimumSizeHint().width(), box.height())
        box.app.processEvents()
        assert [c.isChecked() for c in choices] == [False, True, False] and all(c.isVisible() and c.text() for c in choices)
        assert len(choices) == 3
        assert all(c.width() >= c.sizeHint().width() for c in choices)
        if wide:
            assert max(c.y() for c in choices) < min(c.geometry().bottom() for c in choices) and choices[0].x() < choices[1].x() < choices[2].x()
        elif box.area.viewport().width() < together:
            assert len({c.x() for c in choices}) == 1 and choices[0].y() < choices[1].y() < choices[2].y()


def test_without_a_screen_no_browser(box, monkeypatch):
    import fullseye_suggest_qt as window
    from PySide6 import QtGui
    monkeypatch.setattr(window, "OPEN_HOOK", None)
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda url: pytest.fail("a browser"))
    box.open_for("wish", "x")
    box.github.click()
    assert "could not be opened" in box.said.text()


# -- the picture --------------------------------------------------------------------------- #
def test_the_picture_is_sharp_and_apart_from_the_colours_that_mean_something(box):
    import fullseye_suggest_icon as drawn
    import studio_theme as theme
    for scale in (1, 1.5, 2):
        for size in (16, 20, 24, 32):
            pixels = round(size * scale)
            assert pixels in drawn.SIZES
            image = drawn._icon().pixmap(pixels, pixels).toImage()

            def at(x, y):
                return image.pixelColor(int(x * pixels / 16), int(y * pixels / 16))
            paper, slot, front, outside = at(10.2, 3.5), at(12.5, 7.5), at(8, 12.5), at(1, 1)
            assert min(paper.getRgb()[:3]) > 200 and outside.alpha() == 0 and max(slot.getRgb()[:3]) < 170, pixels
            assert front.name() == drawn.BOX and paper.lightness() - slot.lightness() > 80
    for name, colours in theme.PALETTES.items():
        assert max(theme.contrast(c, colours["chrome"]) for c in (drawn.BOX, drawn.LINE)) >= 4.5, name       # the box or its outline is seen on every ground
        for role in ("err", "warn", "ok"):
            assert theme.delta_e(drawn.BOX, colours[role]) > 25
            for kind in ("protan", "deutan"):
                assert theme.delta_e(theme.simulate_cvd(drawn.BOX, kind), theme.simulate_cvd(colours[role], kind)) > 20, (name, role, kind)


# -- the entries ---------------------------------------------------------------------------- #
def test_a_test_may_leave_studio_in_another_language():
    """Nothing to check here: the next test fails when the language is not put back after this one (tests/conftest.py)."""
    import studio
    studio._UI_LANG["code"] = "ja"


def test_the_language_was_put_back():
    import studio
    assert studio._UI_LANG["code"] == "en"


def test_the_entries_of_studio(box, monkeypatch):
    import studio
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win.show()
    box.app.processEvents()
    assert "suggest" not in win._actions and win._suggest_button.isHidden() and getattr(win, "_suggestion_box", None) is None
    win._report_error("open", ValueError("no picture"), show_modal=False)
    for _ in range(5):
        box.app.processEvents()
    assert not win._suggest_button.isHidden() and win._suggest_button.text() == studio.tr("Suggestion box…")
    tool = win._suggest_tool
    assert not (tool.icon().isNull() or win._suggest_button.icon().isNull() or win._act_feedback.icon().isNull())
    bar = tool.parentWidget()
    win.resize(3 * bar.sizeHint().width(), 700)
    box.app.processEvents()
    assert tool.toolButtonStyle().name == "ToolButtonTextBesideIcon" and tool.text() == studio.tr("Suggestion box")
    before = studio._UI_LANG.get("code", "en")
    for code in ("ja", "de", "en"):
        win._apply_language(code)
        box.app.processEvents()
        assert tool.text() == _word("Suggestion box", code)
    win._apply_language(before)
    win.resize(win.minimumSizeHint().width(), 700)
    box.app.processEvents()
    assert tool.toolTip().startswith(studio.tr("Suggestion box…").rstrip("…"))
    if bar.sizeHint().width() + tool.fontMetrics().horizontalAdvance(tool.text()) > win.width():
        assert tool.toolButtonStyle().name == "ToolButtonIconOnly"
    win._suggest_button.click()
    assert win._suggestion_box.isVisible() and "no picture" in win._suggestion_box.body.toPlainText() and box.went == []
    win._suggestion_box.hide()
    win.close()


def test_the_entries_of_a_window_with_a_result(monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    import numpy as np

    import fullseye_view as view
    from test_windows_134_2026_12_25 import Person
    one = Person()
    try:
        view.show(np.full((60, 80), 137, np.uint8), "Meier", place=(0, 0, 520, 480), source="otsu")
        one.does("setattr(__import__('fullseye_suggest_qt'), 'OPEN_HOOK', lambda url: (service.__dict__.setdefault('went', []).append(url), True)[1])")
        assert one.does("windows[1].suggest.isHidden()") and one.does("getattr(windows[1], '_suggestion_box', None) is None")
        assert one.does("[row[1] for row in windows[1].guide_entries()].count(windows[1].suggest_action.text())") == 1
        one.does("windows[1].say('copied')")
        assert one.does("windows[1].suggest.isHidden()")
        one.does("setattr(windows[1].pane, 'failing', True)")
        one.does("windows[1].say('Meier cannot be measured')")
        one.does("windows[1].resize(3 * windows[1].fontMetrics().horizontalAdvance(windows[1].suggest_action.text()) + 200 + windows[1].badge.sizeHint().width(), 480)")      # as wide as this font needs
        assert not one.does("windows[1].suggest.isHidden()") and one.does("windows[1].suggest.text()")
        one.does("windows[1].suggest.click()")
        text = one.does("windows[1]._suggestion_box.body.toPlainText()")
        assert "cannot be measured" in text and "Meier" not in text and "operator: otsu" in text and "137" not in text
        assert one.does("service.__dict__.get('went')") is None
        one.does("windows[1]._suggestion_box.hide()")
        one.does("windows[1].resize(150, 200)")
        assert not one.does("windows[1].suggest.isHidden()") and one.does("windows[1].suggest.text() or windows[1].suggest.toolTip()")
        assert one.does("windows[1].suggest.text() == '' and windows[1].suggest.width() >= 16")           # the picture alone, with its name as the tooltip
        assert one.does("windows[1].help.isVisible()")
        one.does("windows[1].close()")
    finally:
        gone, _left = one.close()
        if not gone:
            one.viewer.kill()


def test_an_error_that_a_pane_has_caught_is_known_as_one():
    """``say`` runs inside of the ``except`` of the pane, also over a signal of Qt."""
    import sys
    qt = pytest.importorskip("PySide6.QtCore")

    class Pane(qt.QObject):
        said = qt.Signal(str)
    seen, pane = [], Pane()
    pane.said.connect(lambda _t: seen.append(sys.exc_info()[1] is not None))
    pane.said.emit("copied")
    try:
        raise ValueError("no")
    except ValueError as exc:
        pane.said.emit(str(exc))
    assert seen == [False, True]
