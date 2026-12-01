"""A text cursor freed inside Qt's QTextDocumentPrivate::clear() is left dangling (2026-12-01).

The native crash of CI shard 5/6 (``free(): invalid pointer`` / ``malloc(): smallbin double linked list
corrupted`` / access violation, at random, often after "N passed"): ``setPlainText`` -> ``clear()`` saves the
document's set of text cursors, empties it, rebuilds the document (contentsChange / contentsChanged /
blockCountChanged run our slots) and puts the OLD set back. The Studio editors re-set their extra selections
from those slots; the current-line cursor they drop sits at position 0, which ``clear()`` does not protect, so
Qt kept a pointer to freed memory and wrote into it at the next ``setPlainText`` (valgrind: invalid writes at
the position / anchor / format fields of a freed QTextCursorPrivate).

``studio_editops_qt.retire_selection_cursors`` keeps the replaced cursors until the event loop turns again.

Measured on WSL (Ubuntu 24.04, PySide6 6.11.3), the child below: 19/20 and 20/20 runs crashed before the fix,
0/20 after; the editops test file under glibc's malloc debug: 10/18 before, 0/18 after.
The crash is in a child process, so a regression fails this test instead of killing the suite."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

ROOT = Path(__file__).resolve().parents[1]
CHILD = Path(__file__).with_name("studio_textcursor_child.py")


def _child(case: str, rounds: int) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONFAULTHANDLER"] = "1"
    env.pop("FULLSEYE_CI_SHARD", None)
    return subprocess.run([sys.executable, str(CHILD), str(ROOT), case, str(rounds)], env=env,
                          capture_output=True, text=True, timeout=300)


def test_replacing_the_current_line_selection_during_set_plain_text_does_not_corrupt_the_heap():
    """The ProgramEditor pattern through Studio's EditOps: 1,500 setPlainText with the current line
    re-selected from cursorPositionChanged and contentsChanged. Before the fix almost every run crashed."""
    for attempt in range(2):                                     # two processes: one run can be lucky
        p = _child("editops", 1500)
        assert p.returncode == 0 and "OK editops 1500" in p.stdout, (
            "attempt %d: rc=%s\nstdout:\n%s\nstderr (tail):\n%s"
            % (attempt, p.returncode, p.stdout[-800:], p.stderr[-3000:]))


def test_retired_cursors_are_kept_until_the_event_loop_turns_and_then_let_go():
    from PySide6 import QtCore, QtGui, QtWidgets

    import studio_editops_qt as eq
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    ed = QtWidgets.QPlainTextEdit()
    ed.setPlainText("a\nb\nc")
    sels = []
    for pos in (0, 2):
        s = QtWidgets.QTextEdit.ExtraSelection()
        c = QtGui.QTextCursor(ed.document()); c.setPosition(pos)
        s.cursor = c
        sels.append(s)
    QtWidgets.QPlainTextEdit.setExtraSelections(ed, sels)
    eq._RETIRED_CURSORS.clear(); eq._RETIRE_PENDING[0] = False
    assert eq.retire_selection_cursors(ed) == 2
    kept = eq._RETIRED_CURSORS[-1]
    assert [c.position() for _s, c in kept] == [0, 2]            # real copies, not views of the selections
    QtWidgets.QPlainTextEdit.setExtraSelections(ed, [])
    assert eq._RETIRED_CURSORS and eq._RETIRE_PENDING[0]         # still held right after the replacement
    deadline = QtCore.QDeadlineTimer(2000)
    while eq._RETIRED_CURSORS and not deadline.hasExpired():
        app.processEvents()
    assert eq._RETIRED_CURSORS == [] and not eq._RETIRE_PENDING[0]
    assert eq.retire_selection_cursors(ed) == 0                  # nothing to keep: no timer either
    assert not eq._RETIRE_PENDING[0]
    ed.deleteLater()
