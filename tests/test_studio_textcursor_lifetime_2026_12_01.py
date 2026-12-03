"""Extra selections are not made or replaced inside Qt's QTextDocumentPrivate::clear() (2026-12-01).

The native crash of CI shard 5/6 (``free(): invalid pointer`` / ``malloc(): smallbin double linked list
corrupted`` / access violation, at random, often after "N passed"). ``clear()`` saves the document's set of text
cursors, empties it, rebuilds the document and puts the OLD set back. Only when clear() is not inside an edit
block -- ``QPlainTextEdit.setPlainText("")`` / ``clear()``, ``QTextDocument.clear()`` (a non-empty setPlainText is
wrapped in one) -- does ``init() -> insertBlock() -> endEditBlock() -> finishEdit()`` emit contentsChange /
contentsChanged / blockCountChanged inside that window, while the document is empty. There:

* replacing the extra selections frees the old cursors; the restore puts the freed pointer back and the next
  clear() writes into it (valgrind: the position / anchor / format fields of a freed QTextCursorPrivate). clear()
  holds an extra reference only to cursors not at position 0, and only since Qt 6.11.2; the current-line cursor
  sits at 0. The Studio editors re-set their selections from exactly those signals.
* a cursor made there is dropped from the set by the restore, so the document does not detach it when it dies;
  kept past a synchronous delete of the editor, freeing it writes into the freed document (this is what the first
  fix, 159edc2a8a, did by keeping the replaced cursors until the next turn of the event loop).

So ``studio_editops_qt.selections_unsafe_now`` (the document is empty) holds the redraw back and
``defer_selection_refresh`` runs it on the next turn; EditOps keeps the owner's selections handed over in that
state as a recipe (format, anchor, position), not as their cursors.

The crashes are in child processes, so a regression fails these tests instead of killing the suite. Measured on
WSL (Ubuntu 24.04, PySide6 6.11.3) with glibc's malloc debug -- see the commit message for the counts. The
``window_delete`` cases reproduce reliably on Linux only (under glibc the freed document is reused or checked at
once); on Windows they mostly survive even without the fix, so there they guard little. The ``editops`` and
``pattern`` cases crash on Windows too without the fix."""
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


def _assert_ok(case: str, rounds: int, attempts: int = 2) -> None:
    for attempt in range(attempts):                              # several processes: one run can be lucky
        p = _child(case, rounds)
        assert p.returncode == 0 and "OK %s %d" % (case, rounds) in p.stdout, (
            "%s attempt %d: rc=%s\nstdout:\n%s\nstderr (tail):\n%s"
            % (case, attempt, p.returncode, p.stdout[-800:], p.stderr[-3000:]))


def test_replacing_the_current_line_selection_during_set_plain_text_does_not_corrupt_the_heap():
    """A naive owner through Studio's EditOps: 1,500 setPlainText with the current line re-selected from
    cursorPositionChanged and contentsChanged. Before the fix almost every run crashed (Linux and Windows)."""
    _assert_ok("editops", 1500)


def test_an_owner_following_the_studio_pattern_does_not_corrupt_the_heap():
    """A plain QPlainTextEdit whose owner asks selections_unsafe_now / defer_selection_refresh (what
    ProgramEditor._highlight and PyEditAssist do)."""
    _assert_ok("pattern", 1500)


def test_a_selection_made_inside_clear_does_not_outlive_a_synchronously_deleted_editor():
    """The shapes of the review probes: a selection made inside clear()'s window (through EditOps, or held back
    by the pattern), then the editor deleted with shiboken6.delete before -- or right after -- the event loop
    turns. Linux only reproduces these reliably (see the module docstring)."""
    _assert_ok("window_delete", 300)
    _assert_ok("window_delete_pattern", 300)


def test_studio_program_editor_does_not_redraw_its_marks_inside_clear():
    """The shipped path: Studio's own ProgramEditor (the shipped Studio installs no EditOps), with syntax errors
    shown so that setPlainText("") changes the line count and _highlight runs from contentsChanged inside the
    window. Without the guard at the top of ProgramEditor._highlight the child crashed on Windows too (3,000
    rounds: 5/5 runs; 1,500 rounds: 2/3, hence 3,000 here)."""
    _assert_ok("program", 3000)


def test_studio_program_editor_in_python_mode_does_not_redraw_its_marks_inside_clear():
    """The same in Python mode: _highlight hands the marks to PyEditAssist.refresh_decorations (as
    studio_pymode's assist_hook does), so this runs the shipped Python-mode wiring through clear()'s window.
    It is a smoke test, not a gate for refresh_decorations' guard: _highlight's guard comes first, and
    PyEditAssist's own signals (textChanged / cursorPositionChanged) do not fire inside the window. Measured on
    Windows (2026-12-02): with refresh_decorations' guard removed, or with both guards removed, the child still
    survived (0/3 runs, up to 5,000 rounds) -- refresh_decorations does run inside the window then, but this
    shape did not corrupt the heap. The program case above is the gate for the shipped guard."""
    _assert_ok("pyedit", 1500)


def _app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _turn(app, until, ms: int = 2000) -> None:
    from PySide6 import QtCore
    deadline = QtCore.QDeadlineTimer(ms)
    while not until() and not deadline.hasExpired():
        app.processEvents()


def test_selections_unsafe_now_and_defer_selection_refresh():
    import shiboken6
    from PySide6 import QtWidgets

    import studio_editops_qt as eq
    app = _app()
    ed = QtWidgets.QPlainTextEdit()
    assert eq.selections_unsafe_now(ed)                          # empty document: maybe inside clear()
    ed.setPlainText("a")
    assert not eq.selections_unsafe_now(ed)
    calls, seen = [], []

    def fn():
        calls.append(1)
        seen.append(eq.selections_unsafe_now(ed))                # inside the deferred run: allowed

    ed.setPlainText("")
    assert eq.defer_selection_refresh(ed, fn) is True
    assert eq.defer_selection_refresh(ed, fn) is False           # the same editor and fn: merged
    assert calls == []                                           # not now
    _turn(app, lambda: calls)
    assert calls == [1] and seen == [False]
    _turn(app, lambda: False, 50)
    assert calls == [1]                                          # once
    assert eq.defer_selection_refresh(ed, fn) is True            # scheduled again after it ran
    shiboken6.delete(ed)
    _turn(app, lambda: False, 50)
    assert calls == [1]                                          # the editor is gone: not called
    assert not eq._DEFERRED and eq._IN_DEFERRED[0] == 0


def test_editops_redraws_after_clear_without_keeping_cursors_made_inside_it():
    from PySide6 import QtGui, QtWidgets

    import studio_editops_qt as eq
    app = _app()
    ed = QtWidgets.QPlainTextEdit()
    ops = eq.install(ed)
    ed.setPlainText("ab\ncd")
    _turn(app, lambda: False, 50)
    before = list(QtWidgets.QPlainTextEdit.extraSelections(ed))
    assert before                                                # the current line of an editor without owner
    inside = []

    def slot():
        if ed.document().isEmpty():                              # inside clear()'s window
            s = QtWidgets.QTextEdit.ExtraSelection()
            s.format.setBackground(QtGui.QColor("#abc"))
            s.cursor = QtGui.QTextCursor(ed.document())
            ed.setExtraSelections([s])                           # the wrapped one: EditOps._set_base_selections
            inside.append(len(QtWidgets.QPlainTextEdit.extraSelections(ed)))

    ed.document().contentsChanged.connect(slot)
    ed.setPlainText("")
    ed.document().contentsChanged.disconnect(slot)
    assert inside == [len(before)]                               # nothing replaced inside the window
    assert ops._base_pending is not None and len(ops._base_pending) == 1
    assert ops._base == []                                       # the cursor made inside was not kept
    _turn(app, lambda: ops._base_pending is None)
    assert ops._base_pending is None and len(ops._base) == 1
    sels = QtWidgets.QPlainTextEdit.extraSelections(ed)
    assert sels                                                  # the deferred redraw put the selections back
    assert any(s.format.background().color() == QtGui.QColor("#abc") for s in sels)
    ops.detach()
    ed.deleteLater()
    _turn(app, lambda: False, 50)


def test_old_editops_deferred_restore_cannot_overwrite_a_new_controller():
    from PySide6 import QtGui, QtWidgets

    import studio_editops_qt as eq
    app = _app()
    ed = QtWidgets.QPlainTextEdit()
    ed.setPlainText("old")
    old_ops = eq.install(ed)
    old_selection = QtWidgets.QTextEdit.ExtraSelection()
    old_cursor = QtGui.QTextCursor(ed.document())
    old_cursor.setPosition(0)
    old_selection.cursor = old_cursor
    ed.setExtraSelections([old_selection])
    detached = []

    def detach_while_empty():
        if ed.document().isEmpty():
            detached.append(True)
            old_ops.detach()

    ed.document().contentsChanged.connect(detach_while_empty)
    ed.setPlainText("")
    ed.document().contentsChanged.disconnect(detach_while_empty)
    ed.setPlainText("new")
    new_ops = eq.install(ed)
    new_selection = QtWidgets.QTextEdit.ExtraSelection()
    new_cursor = QtGui.QTextCursor(ed.document())
    new_cursor.setPosition(2)
    new_selection.cursor = new_cursor
    ed.setExtraSelections([new_selection])
    _turn(app, lambda: False, 100)
    assert detached and any(s.cursor.position() == 2 for s in ed.extraSelections())
    new_ops.detach()
    ed.deleteLater()
    _turn(app, lambda: False, 50)
