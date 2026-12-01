"""Child process of tests/test_studio_textcursor_lifetime_2026_12_01.py (run as a script, not collected).

Qt's QTextDocumentPrivate::clear() saves the document's set of text cursors, empties it, rebuilds the document and
puts the OLD set back. When clear() is not inside an edit block -- QPlainTextEdit.setPlainText("") / clear(),
QTextDocument.clear() -- init() -> insertBlock() -> endEditBlock() -> finishEdit() emits contentsChange /
contentsChanged / blockCountChanged inside that window, while the document is empty. Two ways a slot corrupts the
heap there:
  * it replaces the extra selections: an old cursor freed in the window comes back with the restore as a dangling
    pointer (clear() holds an extra reference only to cursors not at position 0, and only since Qt 6.11.2), and
    the next clear() writes into freed memory -- the crash of CI shard 5/6 (2026-12-01);
  * it makes a selection: the new cursor is dropped from the set by the restore, so the document does not detach
    it when it dies; if it outlives the document (the editor deleted first), freeing it writes into the freed
    document.

usage: python studio_textcursor_child.py <repo> <case> [rounds]
  case: editops        a QPlainTextEdit with studio_editops_qt installed and a naive owner: slots on
                       cursorPositionChanged and contentsChanged re-set the current-line selection through the
                       editor's (wrapped) setExtraSelections; ``rounds`` x (setPlainText(text), setPlainText(""))
        pattern        a plain QPlainTextEdit whose owner follows the Studio pattern
                       (studio_editops_qt.selections_unsafe_now / defer_selection_refresh); same rounds
        window_delete  ``rounds`` editors with studio_editops_qt and a naive owner that makes a selection inside the
                       window; each editor is deleted synchronously (shiboken6.delete) -- right after the window
                       turned once (odd rounds: then a selection is put outside the window first, the shape that
                       crashed the retire fix of 159edc2a8a) or with nothing in between (even rounds)
        window_delete_pattern  the same with a plain editor and the Studio-pattern owner
        program        Studio's own ProgramEditor (studio._program_editor_class, no EditOps: as the shipped
                       Studio); each round setPlainText(3 lines), set_errors on all 3 lines, setPlainText("") --
                       the line count changes with errors shown, so _inline_on_contents_changed -> _highlight runs
                       inside clear()'s window (the guard at the top of _highlight holds it back)
        pyedit         the same ProgramEditor in Python mode: PyEditAssist draws the marks through assist_hook
                       (as studio_pymode does), so inside the window _highlight hands over to
                       PyEditAssist.refresh_decorations. _highlight's guard holds it back first; refresh_decorations'
                       own guard is reached inside the window only without it (PyEditAssist listens to textChanged /
                       cursorPositionChanged, which do not fire there). Without either guard this shape did not
                       crash on Windows, so it is a smoke test of the Python-mode wiring, not a gate
Exit 0 and the line "OK <case> <rounds>" = no crash."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
repo, case = sys.argv[1], sys.argv[2]
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 1500
sys.path.insert(0, repo)
import shiboken6  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import studio_editops_qt  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["textcursor"])


def current_line(ed):
    s = QtWidgets.QTextEdit.ExtraSelection()
    s.format.setBackground(QtGui.QColor("#eef"))
    s.format.setProperty(QtGui.QTextFormat.FullWidthSelection, True)
    c = ed.textCursor()
    c.clearSelection()
    s.cursor = c
    return [s]


def naive(ed):
    """The owner re-sets its selection whenever asked (studio's ProgramEditor before 2026-12-01)."""
    return lambda *_a: ed.setExtraSelections(current_line(ed))


def follows_pattern(ed):
    """The owner holds the selection back while the document may be inside clear() (the Studio pattern)."""
    def hl(*_a):
        if studio_editops_qt.selections_unsafe_now(ed):
            studio_editops_qt.defer_selection_refresh(ed, hl)
            return
        ed.setExtraSelections(current_line(ed))
    return hl


TEXT = "blur (0.5, 0.5)\notsu (0.5, 0.5)\nmedian (0.2, 0.2)  # %d\n"

if case in ("editops", "pattern"):
    ed = QtWidgets.QPlainTextEdit()
    if case == "editops":
        ops = studio_editops_qt.install(ed)
        hl = naive(ed)
    else:
        hl = follows_pattern(ed)
    ed.cursorPositionChanged.connect(hl)                          # made outside clear(): registered, at 0
    ed.document().contentsChanged.connect(hl)                     # runs inside clear() for setPlainText("")
    ed.show()
    app.processEvents()
    for r in range(rounds):
        ed.setPlainText(TEXT % r)
        ed.setPlainText("")
        if r % 100 == 0:
            app.processEvents()
    app.processEvents()
elif case in ("window_delete", "window_delete_pattern"):
    for r in range(rounds):
        ed = QtWidgets.QPlainTextEdit()                           # no parent: Python owns it
        if case == "window_delete":
            studio_editops_qt.install(ed)
            hl = naive(ed)
        else:
            hl = follows_pattern(ed)
        armed = [False]
        ed.document().contentsChanged.connect(lambda hl=hl, armed=armed: armed[0] and hl())
        ed.setPlainText(TEXT % r)
        armed[0] = True
        ed.setPlainText("")                                       # the slot runs inside clear()'s window
        armed[0] = False
        if r % 2:
            app.processEvents()
            hl()                                                  # replaced outside the window
        shiboken6.delete(ed)                                      # synchronous, before the event loop turns
        app.processEvents()
        app.processEvents()
elif case in ("program", "pyedit"):
    import studio  # noqa: E402
    ed = studio._program_editor_class(QtWidgets, QtGui, QtCore)(["blur", "otsu", "median"])
    if case == "pyedit":
        import studio_pyedit_qt  # noqa: E402
        assist = studio_pyedit_qt.PyEditAssist(ed)

        def paint_marks():                                        # studio_pymode.PyModeController._paint_marks
            assist.marks.errors = dict(ed.errors())
            assist.refresh_decorations()
            return True
        ed.assist_hook = paint_marks
    ed.show()
    app.processEvents()
    errors = {1: "e1", 2: "e2", 3: "e3"}
    for r in range(rounds):
        ed.setPlainText(TEXT % r)
        ed.set_errors(errors)
        ed.setPlainText("")                                       # line count changes inside clear()'s window
        if r % 50 == 0:
            app.processEvents()
    app.processEvents()
else:
    raise SystemExit("unknown case %r" % case)
print("OK", case, rounds, flush=True)
