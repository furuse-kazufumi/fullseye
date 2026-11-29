# -*- coding: utf-8 -*-
"""Program 欄: エラーの文を、その行の右側に出す(2026-11-30)。

波線・ガターの赤印・マウスの文に加えて、行末の少し右に「✕ 文」を 1 行で描く(文書には入れない)。
ここで確かめること:

1. 幅に収める計算(``studio.fit_inline_text``)の単体
2. パイプラインのモード: 存在しない op の行の右側に、エラーの色の画素が実際に在る / 無い行には無い / 直すと消える
3. 右端で「…」に切れる / 余りが狭すぎれば描かない / リサイズ・書体の大きさ・スクロール・折り返しに追従する
4. 文書は変わらない(行の高さ・文面・コピー)
5. 実行時エラーは構文エラーと別に持つ(編集・次の実行・文書の差し替えで消える、同じ行なら構文エラー)
6. Python のモードでも同じ表示が出る(PyEditAssist の波線と両立する)

画素の検査は ``viewport().grab()`` の画像で行う(口が返す値だけでなく、描いた物を見る)。
"""
import os
import time

import pytest

import studio
import studio_theme

LONG = "this message is long enough that it has to be cut at the right edge of the editor"


def _app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _pump(sec=0.3):
    from PySide6 import QtWidgets
    end = time.monotonic() + sec
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def _is_err_ink(r, g, b):
    """赤が勝っている画素 = エラーの色で描いた跡(地と本文の白・灰は r ≒ g ≒ b なので当たらない)。"""
    return r - max(g, b) >= 30


def _ink(ed, ln, x_from=None):
    """行 *ln* の高さの帯で、*x_from* より右に在るエラーの色の画素 -> (数, 最小の x, 最大の x)。"""
    from PySide6 import QtGui
    img = ed.viewport().grab().toImage()
    k = img.devicePixelRatio()
    end = _line_end(ed, ln)
    x0 = int(((end.x() + 1) if x_from is None else x_from) * k)
    xs = []
    for y in range(int(end.y() * k), min(img.height(), int((end.y() + end.height()) * k))):
        for x in range(max(0, x0), img.width()):
            c = QtGui.QColor(img.pixel(x, y))
            if _is_err_ink(c.red(), c.green(), c.blue()):
                xs.append(x / k)
    return (len(xs), min(xs), max(xs)) if xs else (0, None, None)


def _line_end(ed, ln):
    """行 *ln*(1 始まり)の末尾のカーソルの矩形(ビューポート座標)。"""
    from PySide6 import QtGui
    c = QtGui.QTextCursor(ed.document().findBlockByNumber(ln - 1))
    c.movePosition(QtGui.QTextCursor.EndOfBlock)
    return ed.cursorRect(c)


def _char_w(ed):
    return ed.fontMetrics().horizontalAdvance("9")


def _set_viewport_width(ed, width):
    """ビューポートの幅がちょうど *width* になるように、欄の幅を決める。"""
    ed.resize(ed.width() + (width - ed.viewport().width()), ed.height())
    _pump(0.05)
    assert ed.viewport().width() == width


def _room_for(ed, ln, chars):
    """行 *ln* の右側に、文をちょうど *chars* 文字ぶん描ける幅にする(間 3 文字 + 右端の余白)。"""
    cw = _char_w(ed)
    _set_viewport_width(ed, _line_end(ed, ln).x() + 3 * cw + max(2, cw // 2) + chars * cw)


def _wave_lines(ed):
    from PySide6 import QtGui
    return [s.cursor.blockNumber() + 1 for s in ed.extraSelections()
            if s.format.underlineStyle() == QtGui.QTextCharFormat.WaveUnderline]


@pytest.fixture
def editor():
    """窓なしの Program 欄(部品だけ)。幅を試験の側で決められる。"""
    _app()
    from PySide6 import QtCore, QtGui, QtWidgets
    before = studio_theme.current_name()
    ed = studio._program_editor_class(QtWidgets, QtGui, QtCore)(["gaussian", "otsu"])
    ed.resize(900, 240)
    ed.setPlainText("gaussian (0.4, 0.5)\nnotanop (1, 2)\notsu (0.5, 0.5)\n")
    ed.show()
    _pump(0.1)
    yield ed
    studio_theme.set_current(theme=before)
    ed.close()
    ed.deleteLater()
    _pump(0.05)


@pytest.fixture
def win(tmp_path, monkeypatch):
    _app()
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda *a: None)
    w, model = studio.build_window()
    w.resize(1400, 800)
    w.show()
    model.set_image(studio.demo_image(64))
    w._docks["program"].show()
    _pump(0.5)
    w._test_model = model
    yield w
    studio._UI_LANG["code"] = "en"
    w.close_guard = lambda: True
    w.quiesce()
    w.close()
    _pump(0.1)


# --------------------------------------------------------------------------- 1. 幅に収める計算
def test_fit_inline_text_keeps_a_text_that_fits_and_cuts_one_that_does_not():
    fit = studio.fit_inline_text
    assert fit("abcdefghij", 10, len) == "abcdefghij"            # ちょうど: 切らない
    assert fit("abcdefghij", 11, len) == "abcdefghij"
    assert fit("abcdefghij", 9, len) == "abcdefgh…"         # 1 文字足りない: 末尾を … に(幅は 9 のまま)
    assert len(fit("abcdefghij", 9, len)) == 9
    assert fit("abcdefghij", 2, len) == "a…"
    assert fit("abcdefghij", 1, len) == ""                       # 「1 文字 + …」も入らない: 何も描かない
    assert fit("abcdefghij", 0, len) == ""                       # 幅 0
    assert fit("abcdefghij", -5, len) == ""
    assert fit("", 10, len) == ""                                # 空文字
    assert fit(None, 10, len) == ""
    assert fit("   \n\t\n", 10, len) == ""


def test_fit_inline_text_uses_the_first_line_only():
    fit = studio.fit_inline_text
    assert fit("first line\nsecond line", 80, len) == "first line"         # 複数行の文は 1 行目だけ
    assert fit("\n\n  first\tline  \nsecond", 80, len) == "first line"      # 先頭の空行は飛ばす。タブは空白に
    assert fit("first line\nsecond line", 6, len) == "first…"          # 切る時も 2 行目は混ざらない
    assert fit("ab  cdef", 4, len) == "ab…"                            # … の前に空白を残さない
    wide = lambda s: 2 * len(s)                                            # 幅の単位は measure が決める
    assert fit("abcdef", 12, wide) == "abcdef" and fit("abcdef", 11, wide) == "abcd…"


def test_inline_error_text_drops_the_line_prefix_of_its_own_line_only():
    assert studio.inline_error_text("line 2: unknown op 'x'", 2) == "unknown op 'x'"
    assert studio.inline_error_text("line 2: unknown op 'x'", 3) == "line 2: unknown op 'x'"   # 別の行を指す時は残す
    assert studio.inline_error_text("line 2: ", 2) == "line 2:"                                # 前置きだけなら落とさない
    assert studio.inline_error_text("a\nb", None) == "a"


# --------------------------------------------------------------------------- 2. パイプラインのモード
def test_unknown_op_shows_its_message_to_the_right_of_that_line(win):
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\nnotanop (1,2)\notsu (0.5,0.5)\n")
    win._program["apply"]()
    _pump(0.3)
    msgs = ed.inline_messages()
    assert list(msgs) == [2] and msgs[2] == "unknown op 'notanop'", msgs       # その行の「line 2: 」は落とす
    assert ed.errors()[2] == "line 2: unknown op 'notanop'"                     # 元の文(波線・マウスの文)はそのまま
    lay = ed.inline_layout()
    assert list(lay) == [2] and lay[2][1] == "✕ unknown op 'notanop'"
    rect = lay[2][0]
    assert rect.x() == _line_end(ed, 2).x() + 3 * _char_w(ed)                   # 行末の少し右(本文に重ならない)
    # 描いたふりを通さない: 画像で見る。2 行目の本文の右にエラーの色の画素が在り、エラーの無い行の同じ範囲には無い
    right = max(_line_end(ed, 1).x(), _line_end(ed, 2).x(), _line_end(ed, 3).x()) + 1
    n2, lo, hi = _ink(ed, 2, right)
    assert n2 >= 20, n2
    assert rect.x() - 1 <= lo and hi <= rect.right() + 1, (lo, hi, rect)        # 口の言う矩形の中に描いている
    assert _ink(ed, 1, right)[0] == 0 and _ink(ed, 3, right)[0] == 0
    assert _wave_lines(ed) == [2]                                               # 波線は従来どおり
    # 直すと消える
    ed.setPlainText("gaussian (0.4, 0.5)\nsobel_mag (0.5, 0.5)\notsu (0.5,0.5)\n")
    win._program["apply"]()
    _pump(0.3)
    assert ed.inline_messages() == {} and ed.inline_layout() == {}
    assert _ink(ed, 2, right)[0] == 0


def test_two_error_lines_each_get_their_own_message(win):
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\nnotanop (1,2)\notsu (0.5,0.5)\nalsonotanop (1,2)\n")
    win._program["check"]()
    _pump(0.2)
    lay = ed.inline_layout()
    assert list(lay) == [2, 4]
    assert "notanop" in lay[2][1] and "alsonotanop" in lay[4][1] and "alsonotanop" not in lay[2][1]
    assert _ink(ed, 2)[0] >= 20 and _ink(ed, 4)[0] >= 20
    assert _ink(ed, 3, _line_end(ed, 3).x() + 1)[0] == 0


# --------------------------------------------------------------------------- 3. 幅・スクロール・書体・折り返し
def test_message_is_cut_with_an_ellipsis_at_the_right_edge(editor):
    ed = editor
    ed.set_errors({2: LONG})
    _room_for(ed, 2, 20)
    rect, shown = ed.inline_layout()[2]
    assert shown.endswith("…") and shown.startswith("✕ this message")
    assert len(shown) <= 20 and ed.fontMetrics().horizontalAdvance(shown) <= rect.width()
    assert ed.inline_messages() == {2: LONG}                      # 口は切る前の全文
    vw = ed.viewport().width()
    assert rect.right() < vw
    n, lo, hi = _ink(ed, 2)
    assert n >= 20
    assert rect.x() - 1 <= lo and hi <= vw - 2, (lo, hi, vw)       # 右端の列まで届かない(… が欠けていない)
    # 広げると全文、狭めると切れる(リサイズに追従)
    _room_for(ed, 2, len(LONG) + 6)
    assert ed.inline_layout()[2][1] == "✕ " + LONG
    _room_for(ed, 2, 12)
    assert ed.inline_layout()[2][1].endswith("…") and len(ed.inline_layout()[2][1]) <= 12


def test_message_is_not_drawn_when_the_room_is_too_narrow(editor):
    ed = editor
    ed.set_errors({2: LONG})
    assert studio.INLINE_ERROR_MIN_CHARS == 8
    _room_for(ed, 2, 8)                                            # ちょうど 8 文字ぶん: 描く
    assert 2 in ed.inline_layout() and _ink(ed, 2)[0] >= 10
    _room_for(ed, 2, 7)                                            # 8 文字ぶん未満: 描かない
    assert ed.inline_layout() == {}
    assert _ink(ed, 2)[0] == 0
    assert ed.inline_messages() == {2: LONG}                      # 文は在る(読み上げ用の口)
    assert _wave_lines(ed) == [2]                                 # 波線とマウスの文は従来どおり
    assert LONG in ed.hover_text("", 2)


def test_only_visible_lines_are_laid_out_and_scrolling_follows(editor):
    ed = editor
    ed.setPlainText("\n".join("gaussian (0.4, 0.5)" for _ in range(400)))
    ed.set_errors({2: "near the top", 300: "far below"})
    _pump(0.05)
    assert list(ed.inline_layout()) == [2]                         # 見えている行だけ
    assert sorted(ed.inline_messages()) == [2, 300]
    ed.verticalScrollBar().setValue(295)
    _pump(0.05)
    lay = ed.inline_layout()
    assert list(lay) == [300] and lay[300][1] == "✕ far below"
    assert lay[300][0].y() == _line_end(ed, 300).y()
    assert _ink(ed, 300)[0] >= 20


def test_horizontal_scrolling_moves_the_message_and_repaints_it(editor):
    from PySide6 import QtCore
    ed = editor
    ed.setPlainText("gaussian (0.4, 0.5)" + " " * 300 + "* far right\nnotanop (1, 2)\n")
    ed.set_errors({2: LONG})
    _room_for(ed, 2, 20)
    x_before, cut_before = ed.inline_layout()[2][0].x(), ed.inline_layout()[2][1]
    painted = []

    class Spy(QtCore.QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.Paint:
                painted.append(QtCore.QRect(ev.rect()))
            return False

    spy = Spy()
    ed.viewport().installEventFilter(spy)
    step = 5 * _char_w(ed)
    ed.horizontalScrollBar().setValue(step)
    _pump(0.1)
    ed.viewport().removeEventFilter(spy)
    rect, shown = ed.inline_layout()[2]
    assert rect.x() == x_before - step                             # 行末に付いて動く
    assert len(shown) > len(cut_before)                            # 右の余りが増えたぶん、長く出る
    assert painted, "no paint after the horizontal scroll"
    assert max(r.width() for r in painted) >= rect.right()         # 文の範囲を描き直している(ずらした画素を残さない)


def test_font_size_change_is_followed(win):
    """書体の大きさは窓の経路(Ctrl+ホイール -> 設定 -> 全部のコード欄)で変える: 部品だけでは窓の配色の指定が勝つ。"""
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\nnotanop (1,2)\n")
    win._program["check"]()
    _pump(0.2)
    before, fh0, pt0 = ed.inline_layout()[2][0], ed.fontMetrics().height(), ed.font().pointSize()
    try:
        assert ed.zoom(6) == pt0 + 6
        _pump(0.2)
        rect, shown = ed.inline_layout()[2]
        end = _line_end(ed, 2)
        assert shown == "✕ unknown op 'notanop'"
        # 矩形は、いまの書体での行末と行の高さから決まる(前の大きさの値を持ち越さない)
        assert (rect.x(), rect.y(), rect.height()) == (end.x() + 3 * _char_w(ed), end.y(), end.height())
        assert ed.fontMetrics().height() > fh0, "the font did not grow"
        assert rect.height() > before.height() and rect.x() > before.x()
        n, lo, hi = _ink(ed, 2)
        assert n >= 20 and lo >= rect.x() - 1 and hi <= rect.right() + 1
    finally:
        ed.zoom(-6)                                                # 書体の大きさはプロセスで共有: 後の試験へ持ち越さない


def test_wrapped_line_puts_the_message_after_its_last_visual_line(editor):
    from PySide6 import QtWidgets
    ed = editor
    ed.setLineWrapMode(QtWidgets.QPlainTextEdit.WidgetWidth)
    ed.setPlainText("gaussian (0.4, 0.5)\n" + "x" * 55 + " " + "y" * 55 + " tail\notsu (0.5, 0.5)\n")
    _set_viewport_width(ed, 60 * _char_w(ed))
    blk = ed.document().findBlockByNumber(1)
    assert blk.layout().lineCount() == 3                           # 折り返している(最後の見た目の行は「tail」だけ)
    height = ed.blockBoundingRect(blk).height()
    ed.set_errors({2: "wrapped"})
    _pump(0.05)
    rect, shown = ed.inline_layout()[2]
    end = _line_end(ed, 2)
    top = ed.blockBoundingGeometry(blk).translated(ed.contentOffset()).top()
    assert rect.y() == end.y() and rect.y() > top                  # 最後の見た目の行の高さ
    assert rect.x() == end.x() + 3 * _char_w(ed) and shown == "✕ wrapped"
    assert ed.blockBoundingRect(blk).height() == height            # 行の高さ・折り返しは変わらない
    assert _ink(ed, 2)[0] >= 20


# --------------------------------------------------------------------------- 4. 文書は変わらない
def test_the_document_is_untouched(editor):
    ed = editor
    text = ed.toPlainText()
    heights = [ed.blockBoundingRect(ed.document().findBlockByNumber(i)).height() for i in (0, 1, 2)]
    lines = ed.document().lineCount()
    ed.set_errors({2: LONG})
    ed.set_runtime_errors({3: "a runtime one"})
    _pump(0.05)
    assert sorted(ed.inline_layout()) == [2, 3]
    assert ed.toPlainText() == text and ed.document().lineCount() == lines
    assert [ed.blockBoundingRect(ed.document().findBlockByNumber(i)).height() for i in (0, 1, 2)] == heights
    ed.selectAll()
    copied = ed.textCursor().selectedText()
    assert "this message" not in copied and "✕" not in copied and "runtime" not in copied   # コピーに入らない
    assert not ed.document().isModified()


# --------------------------------------------------------------------------- 5. 実行時エラー
def test_runtime_errors_are_kept_apart_from_syntax_errors(editor):
    ed = editor
    ed.set_runtime_errors({2: "boom\nwith details"})
    assert ed.inline_messages() == {2: "boom"}                     # 複数行の文は 1 行目だけ
    assert ed.errors() == {} and _wave_lines(ed) == []             # 構文エラーの置き場には入れない
    assert ed.runtime_errors() == {2: "boom\nwith details"}
    assert "with details" in ed.hover_text("", 2)                  # マウスの文は全文
    assert _ink(ed, 2)[0] >= 10
    ed.set_errors({2: "line 2: a syntax error"})                   # 同じ行に構文エラー: 構文エラーを優先
    assert ed.inline_messages() == {2: "a syntax error"}
    assert "a syntax error" in ed.hover_text("", 2) and "boom" not in ed.hover_text("", 2)
    ed.set_errors({})                                              # 構文検査が入れ替えても、実行時エラーは消えない
    assert ed.inline_messages() == {2: "boom"}
    ed.set_errors({3: "line 3: another line"})
    assert ed.inline_messages() == {2: "boom", 3: "another line"}


def test_runtime_errors_go_away_when_the_text_changes(editor):
    from PySide6 import QtGui
    ed = editor
    ed.set_runtime_errors({2: "boom"})
    ed.setPlainText(ed.toPlainText())                              # 同じ文面への書き直し(段の列からの作り直し)では残る
    assert ed.inline_messages() == {2: "boom"}
    c = QtGui.QTextCursor(ed.document())
    c.insertText("* a comment\n")                                  # 文面を編集: 行の対応が変わるので消える
    assert ed.runtime_errors() == {} and ed.inline_messages() == {}
    _pump(0.05)
    assert _ink(ed, 2)[0] == 0 and _ink(ed, 3)[0] == 0
    ed.set_runtime_errors({2: "boom"})
    ed.clear_runtime_errors()
    assert ed.inline_messages() == {}


def test_runtime_errors_do_not_survive_a_document_swap(editor):
    from PySide6 import QtGui, QtWidgets
    ed = editor
    first = ed.document()
    first.setParent(ed)                                            # 差し替えで消されないように(studio_pymode と同じ持ち方)
    ed.set_runtime_errors({2: "boom"})
    other = QtGui.QTextDocument(ed)
    other.setDocumentLayout(QtWidgets.QPlainTextDocumentLayout(other))
    other.setPlainText("a = 1\nb = 2\n")
    ed.setDocument(other)                                          # Python のモードへ行く時の差し替えと同じ
    assert ed.inline_messages() == {}
    ed.set_runtime_errors({1: "again"})                            # 差し替えた文書の編集でも消える(受け手が付いている)
    QtGui.QTextCursor(other).insertText("c = 3\n")
    assert ed.inline_messages() == {}
    ed.setDocument(first)                                          # 戻っても、受け手は 1 つだけ付いている
    ed.set_runtime_errors({2: "boom"})
    QtGui.QTextCursor(first).insertText("* x\n")
    assert ed.inline_messages() == {}


def _fail_on(monkeypatch, op_name, message):
    """段 *op_name* だけが例外を出すようにする(他の段は本物)。"""
    real = studio.api.run_pipeline

    def run(v, stages, **kw):
        if len(stages) == 1 and stages[0][0] == op_name:
            raise RuntimeError(message)
        return real(v, stages, **kw)

    monkeypatch.setattr(studio.api, "run_pipeline", run)


def test_a_failing_stage_shows_its_message_on_the_line_of_that_stage(win, monkeypatch):
    ed = win._program["edit"]
    ed.setPlainText("* a comment line\ngaussian (0.4, 0.5)\ninvert (0.5, 0.5)\notsu (0.5, 0.5)\n")
    win._program["apply"]()
    _pump(0.6)
    assert not win._state.get("code_dirty") and ed.inline_messages() == {}
    with monkeypatch.context() as m:
        _fail_on(m, "invert", "boom on purpose\nsecond line of the failure")
        win._program["run"](True)
        _pump(0.2)
    status = win._program["status"]().text()
    assert status.startswith("✕") and "line 3" in status                  # 段 2 = 3 行目(コメントの行を数える)
    msgs = ed.inline_messages()
    assert list(msgs) == [3], msgs
    assert "boom on purpose" in msgs[3] and "second line" not in msgs[3]
    assert ed.errors() == {}                                                    # 構文エラーには混ぜない
    lay = ed.inline_layout()
    assert list(lay) == [3] and lay[3][1].startswith("✕ ")
    right = max(_line_end(ed, 2).x(), _line_end(ed, 3).x(), _line_end(ed, 4).x()) + 1
    assert _ink(ed, 3, right)[0] >= 20
    assert _ink(ed, 2, right)[0] == 0 and _ink(ed, 4, right)[0] == 0
    assert "boom on purpose" in ed.hover_text("", 3)
    # 同じ行に構文エラーが来れば構文エラー。構文エラーが消えれば、実行時エラーに戻る
    ed.set_errors({3: "line 3: pretend syntax error"})
    assert ed.inline_messages() == {3: "pretend syntax error"}
    ed.set_errors({})
    assert list(ed.inline_messages()) == [3] and "boom on purpose" in ed.inline_messages()[3]
    # 次の実行を始めると消える(今度は失敗しない)
    win._program["run"](True)
    _pump(0.2)
    assert win._program["status"]().text().startswith("ran "), win._program["status"]().text()
    assert ed.inline_messages() == {} and _ink(ed, 3, right)[0] == 0


def test_editing_after_a_failed_run_removes_the_runtime_message(win, monkeypatch):
    from PySide6 import QtGui
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\ninvert (0.5, 0.5)\n")
    win._program["apply"]()
    _pump(0.6)
    _fail_on(monkeypatch, "invert", "boom on purpose")
    win._program["step"]()
    assert ed.inline_messages() == {}                                           # 1 段目は通る
    win._program["step"]()
    _pump(0.2)
    assert list(ed.inline_messages()) == [2] and _ink(ed, 2)[0] >= 20           # Step の失敗も同じ行に出る
    _pump(1.0)                                                                  # 放っておいても消えない
    assert list(ed.inline_messages()) == [2]
    c = QtGui.QTextCursor(ed.document())
    c.movePosition(QtGui.QTextCursor.End)
    c.insertText("otsu (0.5, 0.5)\n")                                           # 文面を編集すると消える
    _pump(0.4)
    assert win._state.get("code_dirty")
    assert ed.inline_messages() == {} and _ink(ed, 2)[0] == 0
    # 未適用の編集が在る間の失敗は、行には出さない(段と行の対応が当てにならない)。状態行と Problems には出る
    win._program["run"](True)
    _pump(0.2)
    assert win._program["status"]().text().startswith("✕")
    assert win._state.get("program_error") is not None
    assert ed.inline_messages() == {}


# --------------------------------------------------------------------------- 6. Python のモード
def test_python_mode_shows_the_syntax_error_to_the_right_of_its_line(tmp_path, monkeypatch):
    from PySide6 import QtGui
    _app()
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "py.ini"))
    w, _model = studio.build_window(start_mode="python")
    w.resize(1400, 860)
    w.show()
    w._docks["program"].show()
    _pump(0.4)
    try:
        assert w._pymode.active
        ed = w._program["edit"]
        c = QtGui.QTextCursor(ed.document())
        c.select(QtGui.QTextCursor.Document)
        c.insertText("# python\nx = 0\nif x = 1:\n    pass\n")
        _pump(0.5)                                                 # 打っている最中の検査(250 ms の待ち)
        assert list(ed.errors()) == [3]
        msgs = ed.inline_messages()
        assert list(msgs) == [3] and msgs[3] == studio.inline_error_text(ed.errors()[3], 3) and msgs[3]
        lay = ed.inline_layout()
        assert list(lay) == [3] and lay[3][1].startswith("✕ ")
        assert lay[3][0].x() == _line_end(ed, 3).x() + 3 * _char_w(ed)
        right = max(_line_end(ed, 2).x(), _line_end(ed, 3).x(), _line_end(ed, 4).x()) + 1
        assert _ink(ed, 3, right)[0] >= 20
        assert _ink(ed, 2, right)[0] == 0 and _ink(ed, 4, right)[0] == 0
        assert _wave_lines(ed) == [3]                              # PyEditAssist の波線と両立する
        c = QtGui.QTextCursor(ed.document())
        c.select(QtGui.QTextCursor.Document)
        c.insertText("# python\nx = 0\nif x == 1:\n    pass\n")    # 直すと消える
        _pump(0.5)
        assert ed.errors() == {} and ed.inline_messages() == {} and _ink(ed, 3, right)[0] == 0
    finally:
        studio._UI_LANG["code"] = "en"
        w.close_guard = lambda: True
        w.quiesce()
        w.close()
        _pump(0.1)


# --------------------------------------------------------------------------- 色(暗い配色・明るい配色)
def _luminance(rgb):
    def lin(u):
        u /= 255.0
        return u / 12.92 if u <= 0.03928 else ((u + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2])


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _rgb(hex_):
    return tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))


@pytest.mark.parametrize("theme", ["instrument", "panel"])
def test_colour_is_the_error_colour_made_quieter_and_still_readable(editor, theme):
    from PySide6 import QtGui
    pal = studio_theme.PALETTES[theme]
    err, ground, body = _rgb(pal["err"]), _rgb(pal["editor"]), _rgb(pal["text"])
    assert _is_err_ink(*err)                                       # 画素の検査が見ている色 = 配色のエラーの色
    a = studio.INLINE_ERROR_ALPHA
    assert 0.5 < a < 1.0                                           # 少し透かす(本文より控えめ)
    mixed = tuple(round(a * e + (1 - a) * g) for e, g in zip(err, ground))
    assert _contrast(mixed, ground) >= 4.0, _contrast(mixed, ground)            # 読める
    assert _contrast(mixed, ground) < _contrast(body, ground)                   # 本文より控えめ
    # 欄が実際に使う色: 配色を切り替えると、その配色のエラーの色で描く
    ed = editor
    studio_theme.set_current(theme=theme)
    ed.setStyleSheet("QPlainTextEdit { background: %s; color: %s; }" % (pal["editor"], pal["text"]))
    ed.set_errors({2: "XXXXXXXXXXXXXXXXXXXXXXXX"})
    _pump(0.05)
    img = ed.viewport().grab().toImage()
    rect = ed.inline_layout()[2][0]
    k = img.devicePixelRatio()
    far = []
    for y in range(int(rect.y() * k), int((rect.y() + rect.height()) * k)):
        for x in range(int(rect.x() * k), min(img.width(), int((rect.x() + 30 * _char_w(ed)) * k))):
            c = QtGui.QColor(img.pixel(x, y))
            far.append((sum(abs(p - q) for p, q in zip((c.red(), c.green(), c.blue()), ground)),
                        (c.red(), c.green(), c.blue())))
    assert len(far) >= 100
    strongest = max(far)[1]                                        # 地から最も遠い画素 = 文字の芯
    assert sum(abs(p - q) for p, q in zip(strongest, mixed)) <= 36, (strongest, mixed)
