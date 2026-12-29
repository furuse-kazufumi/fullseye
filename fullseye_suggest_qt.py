# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fullseye_suggest_qt — the small window of the suggestion box (PySide6). ``fullseye_suggest`` makes the text and the links.

It opens only when somebody asks for it. It sends nothing and uses no network: a button hands a draft to the browser or the mail program of the person, who
sends it there. What was written is kept nowhere; closing with a text that went nowhere asks once.
"""

from PySide6 import QtCore, QtGui, QtWidgets

import fullseye_suggest as core
import studio_ask_qt
from fullseye_suggest_icon import _icon
from fullseye_suggest_words import _word

#: The tests put something here that only notes. ``None``: the browser or the mail program, and the clipboard of the system.
OPEN_HOOK = None
COPY_HOOK = None
KIND_WORDS = (("trouble", "Something is troublesome"), ("wish", "I wish for something"), ("praise", "I liked something"))


def _open(url):
    """Ask the system to open *url*. Without a screen nothing is opened."""
    if OPEN_HOOK is not None:
        return bool(OPEN_HOOK(url))
    if studio_ask_qt._headless():
        return False
    return bool(QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromEncoded(url.encode("ascii"))))


def _copy(text):
    if COPY_HOOK is not None:
        COPY_HOOK(text)
    else:
        QtWidgets.QApplication.clipboard().setText(text)


class _SuggestDialog(QtWidgets.QDialog):
    """*about*: a function that gives ``operator``, ``settings``, ``message`` and ``private`` of the moment. *lang*: a function that gives the language."""

    def __init__(self, parent=None, about=None, lang=None):
        super().__init__(parent)
        self.setObjectName("suggestion_box")
        self.setWindowIcon(_icon())
        self._about, self._lang = about or (lambda: {}), lang or (lambda: "en")
        self._context, self._edited, self._gone, self._asked, self._filling = {}, False, None, False, False
        plain = QtCore.Qt.TextFormat.PlainText

        def label(name):
            made = QtWidgets.QLabel(self)
            made.setObjectName(name)
            made.setTextFormat(plain)
            made.setWordWrap(True)
            return made
        self.public, self.lead, self.shown, self.left_out, self.note, self.said = map(label, ("public", "lead", "shown", "left_out", "note", "said"))
        self.kinds = QtWidgets.QWidget(self)                     # all three are always seen: side by side, in a narrow window one below the other
        self.kind_row = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight, self.kinds)
        self.kind_row.setContentsMargins(0, 0, 0, 0)
        self.choices = {kind: QtWidgets.QRadioButton(self.kinds) for kind, _text in KIND_WORDS}
        for choice in self.choices.values():
            self.kind_row.addWidget(choice, 1)
        self.kinds.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        self.choices["trouble"].setChecked(True)
        self.comment = QtWidgets.QPlainTextEdit(self)
        self.comment.setTabChangesFocus(True)
        self.with_context = QtWidgets.QCheckBox(self)
        self.title, self.body = QtWidgets.QLineEdit(self), QtWidgets.QPlainTextEdit(self)
        self.body.setTabChangesFocus(True)
        self.again = QtWidgets.QPushButton(self)
        self.mail, self.github, self.copy, self.cancel = (QtWidgets.QPushButton(self) for _ in range(4))
        for button in (self.again, self.mail, self.github, self.copy, self.cancel):
            button.setAutoDefault(False)                         # Enter in the title must not open anything
        # The fields scroll when the window is small; the buttons stay in sight.
        inner = QtWidgets.QWidget(self)
        box = QtWidgets.QVBoxLayout(inner)
        box.setContentsMargins(0, 0, 0, 0)
        for thing in (self.lead, self.kinds, self.comment, self.with_context, self.shown, self.title, self.body, self.again, self.left_out, self.note):
            box.addWidget(thing, 2 if thing is self.body else 1 if thing is self.comment else 0)
        line = self.fontMetrics().lineSpacing()
        self.comment.setMinimumHeight(3 * line)
        self.body.setMinimumHeight(6 * line)
        area = self.area = QtWidgets.QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        outer = QtWidgets.QVBoxLayout(self)
        outer.addWidget(area, 1)
        outer.addWidget(self.said)
        outer.addWidget(self.public)                             # who can read it: where one decides where it goes
        for button in (self.mail, self.github, self.copy, self.cancel):      # one below the other: long words have room in a narrow window
            outer.addWidget(button)
        for choice in self.choices.values():
            choice.toggled.connect(lambda on: self._make() if on else None)
        self.comment.textChanged.connect(self._make)
        self.with_context.toggled.connect(self._make)
        self.title.textEdited.connect(self._by_hand)
        self.body.textChanged.connect(self._by_hand)
        self.again.clicked.connect(self._start_again)
        self.mail.clicked.connect(lambda: self._hand_over(core._mail_link))
        self.github.clicked.connect(lambda: self._hand_over(core._github_link))
        self.copy.clicked.connect(self._copy_text)
        self.cancel.clicked.connect(self.reject)
        self.resize(34 * self.fontMetrics().averageCharWidth() * 2, 40 * line)

    # -- opening and words ------------------------------------------------------------- #
    def _word(self, text):
        return _word(text, self._lang())

    def open_for(self, kind="trouble", words=""):
        """Show it. A text that somebody is writing stays."""
        if not self.isVisible() or not self._has_text():
            self._context = dict(self._about() or {})
            self._edited, self._gone, self._asked = False, None, False
            for thing in (*self.choices.values(), self.comment, self.with_context):
                thing.blockSignals(True)
            self.choices[kind].setChecked(True)
            self.comment.setPlainText(words)
            self.with_context.setChecked(True)
            for thing in (*self.choices.values(), self.comment, self.with_context):
                thing.blockSignals(False)
            self.said.setText("")
        self.retranslate()
        self._make()
        self.show()
        self.raise_()
        self.activateWindow()
        self.comment.setFocus()

    def retranslate(self):
        w = self._word
        self.setWindowTitle(w("Suggestion box"))
        for kind, text in KIND_WORDS:
            self.choices[kind].setText(w(text))
        for thing, text in ((self.lead, "Tell in a few words what is troublesome, what you wish for or what you liked. Any language is fine."),
                            (self.with_context, "Add the versions, the operator and the message"), (self.shown, "This text will be handed over. You can change it"),
                            (self.left_out, "Pictures, names of files and folders, your name and the name of the computer are left out, written as […]."),
                            (self.again, "Make it again from the fields above"), (self.mail, "Send to the author only (mail)"),
                            (self.github, "Write where everybody can read it (GitHub)"), (self.copy, "Copy the text"), (self.cancel, "Cancel")):
            thing.setText(w(text))
        self.comment.setPlaceholderText(w("In a few words"))
        for thing, text in ((self.comment, "In a few words"), (self.title, "Title"),
                            (self.body, "This text will be handed over. You can change it")):
            thing.setAccessibleName(w(text))
        self._lay_kinds()

    def _lay_kinds(self):
        """Side by side when the three have room with all their words."""
        room = self.kind_row.spacing() * len(self.choices) + sum(choice.sizeHint().width() for choice in self.choices.values())
        way = QtWidgets.QBoxLayout.Direction
        self.kind_row.setDirection(way.LeftToRight if room <= self.area.viewport().width() else way.TopToBottom)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._lay_kinds()

    # -- the text ---------------------------------------------------------------------- #
    def kind(self):
        return next(kind for kind, choice in self.choices.items() if choice.isChecked())

    def draft(self):
        """What the window shows now."""
        return core._Draft(self.kind(), self.title.text(), self.body.toPlainText())

    def _has_text(self):
        return bool(self.comment.toPlainText().strip() or self._edited)

    def _make(self, *_):
        if self._edited:
            return
        about = self._context
        try:
            made = core._draft(self.kind(), self.comment.toPlainText(), operator=about.get("operator"), settings=about.get("settings"),
                              message=about.get("message") if self.kind() != "praise" else None, context=self.with_context.isChecked(), private=about.get("private", ()))
        except core._SuggestError:
            made = core._Draft(self.kind(), "", "")
        self._show(made)

    def _show(self, made):
        self._filling = True
        self.title.setText(made.title)
        self.title.setCursorPosition(0)
        self.body.setPlainText(made.body)
        self._filling = False
        self._look()

    def _by_hand(self, *_):
        """Changed by hand: from now on the fields above do not write over it."""
        if not self._filling:
            self._edited = True
            self._look()

    def _start_again(self):
        self._edited = False
        self._make()

    def _look(self):
        self._asked = False
        self.again.setVisible(self._edited)
        for thing in (self.kinds, self.comment, self.with_context):
            thing.setEnabled(not self._edited)
        made = self.draft()
        ready = bool(made.body.strip())
        mail, github = core._mail_link(made), core._github_link(made)
        self.mail.setVisible(mail is not None)
        self.public.setText(self._word("GitHub can be read by everybody." if mail is None else "Mail is read by the author only, GitHub by everybody."))
        for button in (self.mail, self.github, self.copy):
            button.setEnabled(ready)
        lines = [self._word("Nothing is sent by itself. A button only opens a draft in your browser or mail program; you send it there.")]
        lines += [self._word("The text is too long for a link: %s copies it and opens an empty page, where you paste it.") % button.text()
                  for button, link in ((self.mail, mail), (self.github, github)) if ready and link is not None and not link.whole]
        lines += [self._word("Mail goes to: %s") % core._author_address()] if mail is not None else []
        self.note.setText("\n".join(lines))

    # -- the buttons ------------------------------------------------------------------- #
    def _checked(self):
        """The text as it may go out, or None: something was taken out just now, and the person looks at it first."""
        made = self.draft()
        done = core._checked(made, self._context.get("private", ()))
        if (done.title, done.body.strip()) == (made.title.strip(), made.body.strip()):
            return done
        self._show(done)
        self.said.setText(self._word("Something that should not go out was replaced by […]. Read the text again, then press once more."))
        return None

    def _hand_over(self, link_of):
        made = self._checked()
        if made is None:
            return
        link = link_of(made)
        if link is None:
            return
        if not link.whole:
            _copy(core._as_text(made))
        if _open(link.url):
            self._gone = self.draft()
            self.said.setText(self._word("The draft is open. You send it there." if link.whole else "The text is copied and the page is open. Paste the text there."))
        else:
            self.said.setText(self._word("It could not be opened. Copy the text instead."))

    def _copy_text(self):
        made = self._checked()
        if made is not None:
            _copy(core._as_text(made))
            self._gone = self.draft()
            self.said.setText(self._word("Copied. Nothing has been sent."))

    # -- closing ----------------------------------------------------------------------- #
    def _may_close(self):
        if self._has_text() and self._gone != self.draft() and not self._asked:
            self._asked = True
            self.said.setText(self._word("The text is not kept. Close once more to throw it away."))
            return False
        self._edited, self._context, self._gone = False, {}, None
        self.comment.clear()
        self._show(core._Draft(self.kind(), "", ""))
        self.said.setText("")
        return True

    def reject(self):                                            # Esc and "Cancel"
        if self._may_close():
            super().reject()

    def closeEvent(self, event):
        if self.isVisible() and not self._may_close():
            event.ignore()
        else:
            event.accept()


def _open_dialog(window, about=None, lang=None, kind="trouble", prepare=None):
    """The suggestion box of *window*: one, made when it is asked for the first time."""
    box = getattr(window, "_suggestion_box", None)
    if box is None:
        box = window._suggestion_box = _SuggestDialog(window, about, lang)
        if prepare is not None:
            prepare(box)
    box.open_for(kind)
    return box


def _run(kind="trouble", words="", operator=None):
    """The window alone, for ``fullseye suggest``."""
    from fullseye_view_widget import language
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["fullseye suggest"])
    box = _SuggestDialog(None, lambda: {"operator": operator}, language)
    box.open_for(kind, words)
    return app.exec()
