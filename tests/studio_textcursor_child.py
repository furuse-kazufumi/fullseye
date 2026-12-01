"""Child process of tests/test_studio_textcursor_lifetime_2026_12_01.py (run as a script, not collected).

Qt's QTextDocumentPrivate::clear() (every setPlainText) saves the document's set of text cursors, empties it,
rebuilds the document -- emitting contentsChange / contentsChanged / blockCountChanged -- and then puts the OLD
set back. A cursor freed by a slot inside that window, and whose position was 0 (clear() keeps an extra
reference only to the others), stays in the set as a dangling pointer; the next setPlainText writes into freed
memory. The Studio editors re-set their extra selections from those signals (the current line right after
setPlainText sits at position 0), so the suite crashed at random (CI shard 5/6, 2026-12-01).

usage: python studio_textcursor_child.py <repo> <case> [rounds]
  case: editops   a QPlainTextEdit with studio_editops_qt installed; slots on cursorPositionChanged and
                  contentsChanged re-set the current-line selection through the editor's setExtraSelections (the
                  ProgramEditor pattern: the one made on cursorPositionChanged sits at position 0)
        program   Studio's own ProgramEditor (its _highlight runs from contentsChanged), with editops
Exit 0 and the line "OK <case> <rounds>" = no crash."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
repo, case = sys.argv[1], sys.argv[2]
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 1500
sys.path.insert(0, repo)
from PySide6 import QtGui, QtWidgets  # noqa: E402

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


if case == "editops":
    ed = QtWidgets.QPlainTextEdit()
    ops = studio_editops_qt.install(ed)
    hl = lambda: ed.setExtraSelections(current_line(ed))         # noqa: E731
    ed.cursorPositionChanged.connect(hl)                          # made outside clear(): registered, at 0
    ed.document().contentsChanged.connect(hl)                     # replaced inside clear(): the old one is freed
elif case == "program":
    os.environ.setdefault("FULLSEYE_STUDIO_SETTINGS", os.path.join(os.environ.get("TMPDIR", os.environ.get(
        "TEMP", "/tmp")), "textcursor_%d.ini" % os.getpid()))
    import studio  # noqa: E402
    studio.ERROR_HOOK = lambda *a: None
    win, _model = studio.build_window()
    ed = win._program["edit"]
    ops = getattr(win, "_editops", None)
else:
    raise SystemExit("unknown case %r" % case)
ed.show()
app.processEvents()

for r in range(rounds):
    ed.setPlainText("blur (0.5, 0.5)\notsu (0.5, 0.5)\nmedian (0.2, 0.2)  # %d\n" % r)
    ed.setPlainText("")
    if r % 100 == 0:
        app.processEvents()
app.processEvents()
print("OK", case, rounds, flush=True)
