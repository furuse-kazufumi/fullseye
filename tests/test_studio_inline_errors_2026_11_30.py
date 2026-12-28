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
7. 独立レビュー(2026-11-30)の直し: 行の増減でエラーが行に付いて動く / 実行時エラーの文は次の実行・入力の差し替えで
   消える / Python のモードの文書に段の文を出さない / マウスの文はイベントの経路で / 描き直しが要求される

画素の検査は ``viewport().grab()`` の画像で行う(口が返す値だけでなく、描いた物を見る)。
"""
import os
import time

import pytest

import studio
import studio_theme
from clockkit import rounds_until

LONG = "this message is long enough that it has to be cut at the right edge of the editor"


def _app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _pump(sec=0.3):
    from PySide6 import QtWidgets
    end = time.monotonic() + sec
    for _ in rounds_until(end):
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
    # 単体の検索バーにはレイアウトの親がない / the standalone Find bar has no layout parent.
    for widget in (ed.find_bar, ed):
        widget.close()
        widget.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(widget, QtCore.QEvent.DeferredDelete)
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
    # 直した後の本文は元の行より長い: 境界は直した後の本文から測り直す(構文の色づけの画素を数えない。
    # 2026-11-30、Linux の CI で古い境界の外に本文の色が 13 画素はみ出して落ちた)
    right_after = max(_line_end(ed, n).x() for n in (1, 2, 3)) + 1
    assert _ink(ed, 2, right_after)[0] == 0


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
    blk = ed.document().findBlockByNumber(1)
    # 折り返しの行数はフォントの字幅で変わる(2026-11-30、Linux の CI では 2 行): 決め打ちせず、
    # 「折り返されていて、最後の見た目の行の右に文を置ける」幅を探す
    for chars in range(48, 81):
        _set_viewport_width(ed, chars * _char_w(ed))
        ed.set_errors({2: "wrapped"})
        _pump(0.02)
        if blk.layout().lineCount() >= 2 and 2 in ed.inline_layout():
            break
    else:
        pytest.fail("折り返されて、最後の見た目の行に文を置ける幅が見つからない")
    height = ed.blockBoundingRect(blk).height()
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
        # 直した後の本文(= を 1 つ足した)は元より長い: 境界は直した後の本文から測り直す
        right_after = max(_line_end(ed, n).x() for n in (2, 3, 4)) + 1
        assert ed.errors() == {} and ed.inline_messages() == {} and _ink(ed, 3, right_after)[0] == 0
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


# --------------------------------------------------------------------------- 7. 独立レビュー(2026-11-30)の直し
FIVE = "gaussian (0.4, 0.5)\ninvert (0.5, 0.5)\nnotanop (1, 2)\nmedian (0.3, 0.5)\notsu (0.5, 0.5)\n"
RAW3 = "line 3: unknown op"


def _cursor_at(ed, ln, col=0, end=False):
    """行 *ln*(1 始まり)の *col* 文字目(*end* なら行末)に置いたカーソル。"""
    from PySide6 import QtGui
    blk = ed.document().findBlockByNumber(ln - 1)
    c = QtGui.QTextCursor(blk)
    if end:
        c.movePosition(QtGui.QTextCursor.EndOfBlock)
    else:
        c.setPosition(blk.position() + col)
    return c


def _whole_lines(ed, first, last):
    """行 *first*..*last* を行ごと選んだカーソル(*first* の頭から、*last* の次の行の頭まで)。"""
    from PySide6 import QtGui
    c = _cursor_at(ed, first)
    c.setPosition(ed.document().findBlockByNumber(last).position(), QtGui.QTextCursor.KeepAnchor)
    return c


def _gutter_marks(ed):
    """行番号の帯の右端に、エラーの赤い印が描かれている行(1 始まり)。描いた物を見る。"""
    from PySide6 import QtGui
    _pump(0.05)
    img = ed._gutter.grab().toImage()
    k = img.devicePixelRatio()
    x = int((ed._gutter.width() - 3) * k)
    out = []
    blk = ed.firstVisibleBlock()
    while blk.isValid():
        geo = ed.blockBoundingGeometry(blk).translated(ed.contentOffset())
        y = int((geo.top() + geo.height() / 2) * k)
        if y >= img.height():
            break
        c = QtGui.QColor(img.pixel(x, y))
        if y >= 0 and _is_err_ink(c.red(), c.green(), c.blue()):
            out.append(blk.blockNumber() + 1)
        blk = blk.next()
    return out


def _everything_points_at(ed, ln, old=3):
    """文・波線・ガターの赤印・マウスの文が、そろって行 *ln* を指している(None = どこにも無い)。"""
    want = [] if ln is None else [ln]
    assert list(ed.errors()) == want
    assert ed.inline_messages() == ({} if ln is None else {ln: "unknown op"})      # 前置きは落ちたまま(行番号は古い)
    assert list(ed.inline_layout()) == want
    assert _wave_lines(ed) == want
    assert _gutter_marks(ed) == want
    for n in range(1, ed.document().blockCount() + 1):              # 画素は、その行自身の行末より右を見る
        if n == ln:
            assert "unknown op" in ed.hover_text("", n)
            assert _ink(ed, n)[0] >= 20, "no message drawn on line %d" % n
        else:
            assert ed.hover_text("", n) is None
            assert _ink(ed, n)[0] == 0, "a message is drawn on line %d" % n


def test_shift_error_lines_keeps_moves_and_drops():
    e = {1: "a", 3: "c", 5: "e"}
    f = studio.shift_error_lines
    assert f(e, 3, 0, 1, False) == {1: "a", 3: "c", 6: "e"}          # 3 行目の途中・末尾で Enter: 3 は残り、後ろが動く
    assert f(e, 3, 0, 1, True) == {1: "a", 4: "c", 6: "e"}           # 3 行目の頭で Enter: 3 行目ごと下へ
    assert f(e, 2, 2, 0, True) == {1: "a", 3: "e"}                   # 2・3 行目を行ごと消す: 3 は落ち、5 -> 3
    assert f(e, 2, 1, 0, False) == {1: "a", 4: "e"}                  # 2 行目の末尾で 3 行目を繋ぐ: 3 は落ちる
    assert f(e, 3, 2, 3, True) == {1: "a", 6: "e"}                   # 3・4 行目を選んで 3 行を貼る
    assert f(e, 1, 4, 2, True, to_end=True) == {}                    # 全体の入れ替え: 残る行は無い
    assert f(e, 5, 0, 2, False, to_end=True) == e                    # 最終行の途中から末尾までを 3 行に: 5 は残る
    assert f({}, 1, 0, 5, True) == {}
    assert e == {1: "a", 3: "c", 5: "e"}                             # 受けた辞書は変えない


EDITS = {
    # 名前: (編集, エラーの行(3 行目)の行き先。None = 消えた行に在ったので落ちる)
    "enter_at_the_end_of_line_1": (lambda ed: _cursor_at(ed, 1, end=True).insertBlock(), 4),
    "enter_at_the_start_of_line_1": (lambda ed: _cursor_at(ed, 1).insertBlock(), 4),
    "enter_at_the_start_of_the_error_line": (lambda ed: _cursor_at(ed, 3).insertBlock(), 4),
    "enter_at_the_end_of_the_error_line": (lambda ed: _cursor_at(ed, 3, end=True).insertBlock(), 3),
    "enter_inside_the_error_line": (lambda ed: _cursor_at(ed, 3, col=4).insertBlock(), 3),
    "enter_below_the_error_line": (lambda ed: _cursor_at(ed, 4, end=True).insertBlock(), 3),
    "append_after_the_last_line": (lambda ed: _cursor_at(ed, 6).insertText("otsu (0.5, 0.5)\nmore\n"), 3),
    "paste_three_lines_above": (lambda ed: _cursor_at(ed, 2).insertText("* a\n* b\n* c\n"), 6),
    "paste_three_lines_over_a_selected_line_above": (lambda ed: _whole_lines(ed, 1, 1).insertText("* a\n* b\n* c\n"), 5),
    "delete_two_lines_above": (lambda ed: _whole_lines(ed, 1, 2).removeSelectedText(), 1),
    "delete_a_line_below": (lambda ed: _whole_lines(ed, 4, 4).removeSelectedText(), 3),
    "join_line_2_to_line_1": (lambda ed: _cursor_at(ed, 2).deletePreviousChar(), 2),
    "delete_the_error_line": (lambda ed: _whole_lines(ed, 3, 3).removeSelectedText(), None),
    "delete_from_above_through_the_error_line": (lambda ed: _whole_lines(ed, 2, 3).removeSelectedText(), None),
    "join_the_error_line_to_the_line_above": (lambda ed: _cursor_at(ed, 3).deletePreviousChar(), None),
    "replace_the_whole_text": (lambda ed: ed.setPlainText("* a\n* b\n* c\n* d\n* e\n* f"), None),
    "paste_three_lines_over_the_selected_error_line": (lambda ed: _whole_lines(ed, 3, 3).insertText("* a\n* b\n* c\n"), None),
    "replace_lines_2_and_3_with_three_lines_in_one_edit_block": (
        lambda ed: _replace_in_one_edit_block(_whole_lines(ed, 2, 3), "* a\n* b\n* c\n"), None),
    "replace_lines_1_and_2_with_three_lines_in_one_edit_block": (
        lambda ed: _replace_in_one_edit_block(_whole_lines(ed, 1, 2), "* a\n* b\n* c\n"), 4),
}


def _replace_in_one_edit_block(cursor, text):
    """選んだ範囲を消して *text* を入れる。1 つの編集の塊 = 文書の変更の通知は 1 回(消した分と足した分が一緒に来る)。"""
    cursor.beginEditBlock()
    cursor.removeSelectedText()
    cursor.insertText(text)
    cursor.endEditBlock()


@pytest.mark.parametrize("name", sorted(EDITS))
def test_adding_or_removing_lines_moves_the_error_with_its_line(editor, name):
    """レビュー 1: 検査は打鍵が 250 ms 止まるまで走らない。その間も、文・波線・赤い印・マウスの文は、行の増減に
    付いて正しい行へ動く(ここには検査が居ない = ``set_errors`` は誰も呼び直さない)。"""
    ed = editor
    ed.setPlainText(FIVE)
    ed.set_errors({3: RAW3})
    _everything_points_at(ed, 3)
    edit, want = EDITS[name]
    edit(ed)
    _everything_points_at(ed, want)


def test_replacing_the_whole_text_drops_an_error_on_the_last_line(editor):
    """全体の入れ替えでは、最終行のエラーも残さない(末尾まで消した = その先に残る行は無い)。"""
    from PySide6 import QtGui
    ed = editor
    two = "gaussian (0.4, 0.5)\nnotanop (1, 2)"
    for how in ("setPlainText", "select_all_and_type"):
        ed.setPlainText(two)
        ed.set_errors({2: "line 2: unknown op"})
        assert list(ed.inline_layout()) == [2]
        if how == "setPlainText":
            ed.setPlainText("* a\n* b\n* c")
        else:
            c = QtGui.QTextCursor(ed.document())
            c.select(QtGui.QTextCursor.Document)
            c.insertText("* a\n* b\n* c")
        assert ed.errors() == {} and ed.inline_layout() == {} and _wave_lines(ed) == [], how
    ed.setPlainText(two)                                            # 最終行の途中から末尾までを選んで、複数行を貼る:
    ed.set_errors({2: "line 2: unknown op"})                        # 最終行の頭は残るので、エラーも残る
    c = _cursor_at(ed, 2, col=4)
    c.movePosition(QtGui.QTextCursor.End, QtGui.QTextCursor.KeepAnchor)
    c.insertText("x\n* b\n* c")
    assert ed.toPlainText() == "gaussian (0.4, 0.5)\nnotax\n* b\n* c"
    assert list(ed.errors()) == [2] and list(ed.inline_layout()) == [2]


def test_undo_redo_and_the_keys_move_the_error_back_and_forth(editor):
    from PySide6 import QtCore
    from PySide6.QtTest import QTest
    ed = editor
    ed.setPlainText(FIVE)
    ed.set_errors({3: RAW3})
    _cursor_at(ed, 1).insertText("* a\n* b\n")
    _everything_points_at(ed, 5)
    ed.undo()
    _everything_points_at(ed, 3)
    ed.redo()
    _everything_points_at(ed, 5)
    ed.undo()
    _everything_points_at(ed, 3)
    ed.setFocus()
    ed.setTextCursor(_cursor_at(ed, 1, end=True))                   # キーで: 1 行目の末尾で Enter、Backspace で戻す
    QTest.keyClick(ed, QtCore.Qt.Key_Return)
    assert ed.document().blockCount() == 7
    _everything_points_at(ed, 4)
    QTest.keyClick(ed, QtCore.Qt.Key_Backspace)
    assert ed.toPlainText() == FIVE
    _everything_points_at(ed, 3)


def test_runtime_errors_move_with_their_line_until_the_edit_removes_them(editor):
    ed = editor
    ed.setPlainText(FIVE)
    ed.set_runtime_errors({3: "boom"})
    seen = []
    ed.document().contentsChange.connect(lambda *_a: seen.append(ed.runtime_errors()))
    _cursor_at(ed, 1).insertText("* a\n")
    assert seen == [{4: "boom"}]                 # 行番号はずらしてある(古い行番号のまま、という瞬間が無い)
    assert ed.runtime_errors() == {} and ed.inline_messages() == {}     # その後、文面が変わったので消える


def test_a_swapped_document_counts_its_own_lines(editor):
    """文書を差し替えた後は、新しい文書の行数から数え直す(前の文書の行数との差でずらさない)。"""
    from PySide6 import QtGui, QtWidgets
    ed = editor
    ed.setPlainText(FIVE)
    other = QtGui.QTextDocument(ed)
    other.setDocumentLayout(QtWidgets.QPlainTextDocumentLayout(other))
    other.setPlainText("* a\n* b\nnotanop (1, 2)\n* d\n* e\n* f\n* g\n* h\n")
    ed.setDocument(other)
    ed.set_errors({3: RAW3})
    _cursor_at(ed, 1, end=True).insertText(" x")                    # エラーより上を打つ。行数は変わらない: 動かない
    assert list(ed.errors()) == [3]
    _cursor_at(ed, 1).insertBlock()
    assert list(ed.errors()) == [4] and list(ed.inline_layout()) == [4]


def _type_on(ed, text, step=0.05):
    for ch in text:
        ed.textCursor().insertText(ch)
        _pump(step)


def test_typing_on_after_a_new_line_keeps_the_message_on_its_own_line(win):
    """レビュー 1(パイプラインのモード): エラーの行より上で Enter を押して打ち続ける間、文は誤りの行に付いて動く。"""
    from PySide6 import QtCore
    from PySide6.QtTest import QTest
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\ninvert (0.5, 0.5)\nnotanop (1, 2)\n")
    _pump(0.5)
    assert list(ed.errors()) == [3]
    text = ed.inline_messages()[3]
    ed.setFocus()
    ed.setTextCursor(_cursor_at(ed, 1, end=True))
    QTest.keyClick(ed, QtCore.Qt.Key_Return)
    assert ed.document().blockCount() == 5
    for ch in "* note":
        assert ed.inline_messages() == {4: text}                    # 検査を待たずに(イベントを回す前に)見る
        assert list(ed.inline_layout()) == [4] and _wave_lines(ed) == [4]
        _type_on(ed, ch)
    right = max(_line_end(ed, n).x() for n in (2, 3, 4)) + 1
    assert _ink(ed, 4, right)[0] >= 20 and _ink(ed, 3, right)[0] == 0
    assert _gutter_marks(ed) == [4]
    assert "notanop" in ed.document().findBlockByNumber(3).text()
    _pump(0.6)                                                      # 検査が追いついても同じ行。文の中の行番号も新しい
    assert list(ed.errors()) == [4] and "line 4" in ed.errors()[4]
    assert ed.inline_messages() == {4: text}


def test_an_error_line_deleted_and_undone_before_the_check_gets_its_message_back(win):
    """消えた行のエラーは落とす。250 ms 以内に Undo で戻すと検査の結果は前回と同じだが、欄の持つ物とは違うので入れ直す。"""
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\nnotanop (1, 2)\ninvert (0.5, 0.5)\nalsonotanop (1, 2)\n")
    _pump(0.5)
    assert list(ed.errors()) == [2, 4]
    _whole_lines(ed, 4, 4).removeSelectedText()
    assert list(ed.errors()) == [2]
    ed.undo()                                                       # イベントを回していない = 検査はまだ走っていない
    assert list(ed.errors()) == [2]
    _pump(0.6)
    assert list(ed.errors()) == [2, 4] and list(ed.inline_layout()) == [2, 4]
    assert _wave_lines(ed) == [2, 4]


@pytest.fixture
def pywin(tmp_path, monkeypatch):
    """Python のモードで開いた窓。"""
    _app()
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "py.ini"))
    w, _model = studio.build_window(start_mode="python")
    w.resize(1400, 860)
    w.show()
    w._docks["program"].show()
    _pump(0.4)
    yield w
    studio._UI_LANG["code"] = "en"
    w.close_guard = lambda: True
    w.quiesce()
    w.close()
    _pump(0.1)


def test_python_mode_typing_on_after_a_new_line_keeps_the_message_on_its_own_line(pywin):
    """レビュー 1(Python のモード): 報告の例。1 行目の末尾で Enter を押した直後から、文は ``if x = 1:`` の行に付く。"""
    from PySide6 import QtGui
    assert pywin._pymode.active
    ed = pywin._program["edit"]
    c = QtGui.QTextCursor(ed.document())
    c.select(QtGui.QTextCursor.Document)
    c.insertText("# python\nx = 0\nif x = 1:\n    pass\n")
    _pump(0.5)
    assert list(ed.errors()) == [3]
    text = ed.inline_messages()[3]
    ed.setTextCursor(_cursor_at(ed, 1, end=True))
    ed.textCursor().insertBlock()
    for ch in "y = 2":
        assert ed.inline_messages() == {4: text}
        assert list(ed.inline_layout()) == [4]
        _type_on(ed, ch)
        assert _wave_lines(ed) == [4]                               # PyEditAssist の波線も同じ行
    right = max(_line_end(ed, n).x() for n in (2, 3, 4, 5)) + 1
    assert _ink(ed, 4, right)[0] >= 20 and _ink(ed, 3, right)[0] == 0
    assert _gutter_marks(ed) == [4]
    assert ed.document().findBlockByNumber(3).text() == "if x = 1:"
    _pump(0.6)
    assert list(ed.errors()) == [4] and ed.inline_messages() == {4: text}


# ---- レビュー 2: 実行時エラーの文は、次に何かを走らせた時・入力を差し替えた時に残らない
def _failed_run(win, monkeypatch):
    """Program の Run が 2 行目の段で失敗した後(行の右側に文が出ている)の欄。失敗の仕掛けはもう外してある。"""
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\ninvert (0.5, 0.5)\notsu (0.5, 0.5)\n")
    win._program["apply"]()
    _pump(0.6)
    with monkeypatch.context() as m:
        _fail_on(m, "invert", "boom on purpose")
        win._program["run"](True)
        _pump(0.2)
    assert list(ed.runtime_errors()) == [2] and list(ed.inline_layout()) == [2]
    return ed


STARTS = {
    "apply": lambda w: w._program["apply"](),
    "run": lambda w: w._program["run"](True),
    "step": lambda w: w._program["step"](),
    "continue": lambda w: w._program["continue"](),
    "run_from": lambda w: w._program["run_from"](1),
    "run_selection": lambda w: (w._program["edit"].selectAll(), w._program["run_selection"]()),
    "run_all": lambda w: w._do_run_all(),                           # F5(同期の経路)
    "run_all_async": lambda w: w._do_run_all_async(),               # Run all のボタンとメニュー(非同期の経路)
}


@pytest.mark.parametrize("start", sorted(STARTS))
def test_every_way_of_starting_a_run_removes_the_old_runtime_message(win, monkeypatch, start):
    ed = _failed_run(win, monkeypatch)
    STARTS[start](win)
    assert ed.runtime_errors() == {}, start                         # 始めた時に消える(終わりを待たない)
    _pump(0.8)
    assert ed.runtime_errors() == {} and ed.inline_layout() == {}
    assert ed.toPlainText().startswith("gaussian (0.4, 0.5)\ninvert (0.5, 0.5)\notsu (0.5, 0.5)")   # 文面の変更で消えたのではない


def test_a_run_that_cannot_start_does_not_keep_the_old_runtime_message(win, monkeypatch):
    ed = _failed_run(win, monkeypatch)

    def no_input(_i):
        raise RuntimeError("no input on purpose")

    with monkeypatch.context() as m:
        m.setattr(win._test_model, "result_upto", no_input)
        win._program["run"](True)
        status = win._program["status"]().text()
    assert "cannot run" in status and "no input on purpose" in status
    assert ed.runtime_errors() == {}


def test_replacing_the_input_image_removes_the_runtime_message(win, monkeypatch, tmp_path):
    import numpy as np
    import fullseye
    ed = _failed_run(win, monkeypatch)
    renders = win._state["renders"]
    win._stage_list.setCurrentRow(0)                                # 同じ入力のままの描き直しでは消えない
    _pump(0.3)
    assert win._state["renders"] > renders and list(ed.runtime_errors()) == [2]
    photo = tmp_path / "another_input.png"
    fullseye.write_image(str(photo), np.clip(np.random.default_rng(3).random((48, 64)), 0, 1))
    assert win._load_image_path(str(photo)) is True
    _pump(0.5)
    assert ed.runtime_errors() == {} and ed.inline_layout() == {}


# ---- レビュー 3: Python のモードの文書に、パイプラインの段の文を出さない
def test_a_pipeline_run_failing_in_python_mode_does_not_write_on_the_python_text(win, monkeypatch):
    from PySide6 import QtGui
    ed = win._program["edit"]
    ed.setPlainText("gaussian (0.4, 0.5)\ninvert (0.5, 0.5)\notsu (0.5, 0.5)\n")
    win._program["apply"]()
    _pump(0.6)
    win._pymode.set_mode("python")
    _pump(0.3)
    assert win._pymode.active
    c = QtGui.QTextCursor(ed.document())
    c.select(QtGui.QTextCursor.Document)
    c.insertText("# python\nx = 1\ny = 2\nz = 3\n")
    _pump(0.5)
    assert ed.errors() == {}
    win._state["program_error"] = None
    with monkeypatch.context() as m:
        _fail_on(m, "invert", "boom on purpose")
        win._program["run"](True)                                   # 段の一覧の右クリック「Run from here」「Continue」の口
        _pump(0.2)
    assert win._state.get("program_error") is not None              # 失敗そのものは伝わる(状態行と Problems)
    assert ed.runtime_errors() == {} and ed.inline_messages() == {} and ed.inline_layout() == {}
    assert ed.toPlainText() == "# python\nx = 1\ny = 2\nz = 3\n"


def test_switching_to_python_mode_drops_the_pipeline_runtime_message(win, monkeypatch):
    ed = _failed_run(win, monkeypatch)
    win._pymode.set_mode("python")
    _pump(0.4)
    assert win._pymode.active
    assert ed.runtime_errors() == {}
    drawn = " | ".join(t for _r, t in ed.inline_layout().values())  # Python の文書の側に何か出ていてもよい。段の文でなければ
    assert "boom" not in drawn and "boom" not in " | ".join(ed.inline_messages().values())
    win._pymode.set_mode("pipeline")
    _pump(0.5)
    assert not win._pymode.active and ed.runtime_errors() == {} and ed.inline_messages() == {}


# ---- 試験の穴: マウスの文はイベントの経路で / 描き直しが要求されること
def test_hovering_the_message_of_a_runtime_error_shows_the_full_text(editor, monkeypatch):
    """マウスの文を、ToolTip のイベント -> ``viewportEvent`` -> ``_tooltip_event`` の経路で確かめる(右側の文は切れる)。"""
    from PySide6 import QtCore, QtGui, QtWidgets
    ed = editor
    full = "boom on purpose, " + LONG
    ed.set_runtime_errors({3: full})
    _room_for(ed, 3, 14)
    rect, shown = ed.inline_layout()[3]
    assert shown.endswith("…") and len(shown) < len(full)
    tips = []
    monkeypatch.setattr(QtWidgets.QToolTip, "showText", staticmethod(lambda _pos, text, *_a: tips.append(text)))

    def hover(pos):
        del tips[:]
        ev = QtGui.QHelpEvent(QtCore.QEvent.ToolTip, pos, ed.viewport().mapToGlobal(pos))
        QtWidgets.QApplication.sendEvent(ed.viewport(), ev)
        return list(tips)

    on_message = QtCore.QPoint(rect.x() + 4, rect.center().y())     # 行末より右の余白 = 文の上
    assert ed._word_at(on_message) == ("", 3)
    assert hover(on_message) == ["✕ " + full]
    ed.set_runtime_errors({})
    ed.set_errors({3: "line 3: " + full})                           # 構文エラーの行も同じ経路
    assert hover(on_message) == ["✕ line 3: " + full]
    ed.set_errors({})
    assert hover(on_message) == []                                  # エラーの無い行の余白: この経路は文を出さない


class _Repaints:
    """ビューポートに来た Paint イベントの範囲と、``viewport().update()`` の呼び出しを集める。"""

    def __init__(self, ed, monkeypatch):
        from PySide6 import QtCore, QtGui
        self.ed, self.vp = ed, ed.viewport()                        # vp を持っておく(同じ Python の物が返り続ける)
        self.region, self.updates = QtGui.QRegion(), 0
        outer = self

        class Spy(QtCore.QObject):
            def eventFilter(self, _obj, ev):
                if ev.type() == QtCore.QEvent.Paint:
                    outer.region = outer.region.united(ev.region())
                return False

        self._spy = Spy()
        self.vp.installEventFilter(self._spy)
        real = self.vp.update

        def update(*a):
            outer.updates += 1
            return real(*a)

        monkeypatch.setattr(self.vp, "update", update, raising=False)

    def reset(self):
        from PySide6 import QtGui
        _pump(0.1)
        self.region, self.updates = QtGui.QRegion(), 0

    def covers(self, rect):
        from PySide6 import QtGui
        _pump(0.1)
        want = QtGui.QRegion(rect.intersected(self.vp.rect()))
        return not want.isEmpty() and want.subtracted(self.region).isEmpty()


def test_set_errors_asks_for_a_repaint_of_the_message(editor, monkeypatch):
    """``grab()`` は毎回全面を描くので、描き直しの頼み忘れが見えない。頼んだこと(update)と、文の範囲に Paint が来ることを見る。"""
    ed = editor
    assert ed.textCursor().blockNumber() == 0                       # カーソルは 1 行目(その行の全幅の描き直しに紛れない)
    rp = _Repaints(ed, monkeypatch)
    rp.reset()
    ed.set_errors({3: "line 3: " + LONG})
    rect = ed.inline_layout()[3][0]
    assert rp.updates >= 1
    assert rp.covers(rect), "the message area was not repainted after set_errors"
    rp.reset()
    ed.set_errors({})                                               # 消す時も(文の跡を残さない)
    assert rp.updates >= 1 and rp.covers(rect)
    rp.reset()
    ed.set_runtime_errors({3: LONG})
    assert rp.updates >= 1 and rp.covers(rect)
    rp.reset()
    ed.clear_runtime_errors()
    assert rp.updates >= 1 and rp.covers(rect)


def test_a_text_change_asks_for_a_repaint_of_the_messages(editor, monkeypatch):
    ed = editor
    ed.set_errors({3: "line 3: " + LONG})
    rp = _Repaints(ed, monkeypatch)
    rp.reset()
    _cursor_at(ed, 1, end=True).insertText(" ")                     # 別の行を打つ: 行数は変わらない
    assert rp.updates >= 1, "no viewport().update() after a text change"
    assert rp.covers(ed.inline_layout()[3][0])
    rp.reset()
    _cursor_at(ed, 1).insertBlock()                                 # 行が増える: 文は 4 行目へ動く
    assert rp.updates >= 1
    assert rp.covers(ed.inline_layout()[4][0])
    rp.reset()
    _cursor_at(ed, 2, end=True).insertText(" ")                     # エラーが無ければ頼まない(打つたびに全面を描かせない)
    ed.set_errors({})
    rp.reset()
    _cursor_at(ed, 2, end=True).insertText(" ")
    assert rp.updates == 0


# ---- 公開後でよい物のうち、直した物
def _text_right_px(ed, ln):
    """行 *ln* の帯で、地の色でない画素の右端(描かれた本文の右端)。何も描かれていなければ None。"""
    img = ed.viewport().grab().toImage()
    k = img.devicePixelRatio()
    end = _line_end(ed, ln)
    best = None
    for y in range(int(end.y() * k), min(img.height(), int((end.y() + end.height()) * k))):
        bg = img.pixel(img.width() - 2, y)
        for x in range(img.width() - 3, -1, -1):
            if img.pixel(x, y) != bg:
                best = x / k if best is None else max(best, x / k)
                break
    return best


def _natural_right(ed, ln):
    blk = ed.document().findBlockByNumber(ln - 1)
    tl = blk.layout()
    return (ed.blockBoundingGeometry(blk).translated(ed.contentOffset()).left()
            + tl.lineAt(tl.lineCount() - 1).naturalTextRect().right())


def test_message_does_not_overlap_a_line_that_ends_in_right_to_left_text(editor):
    """右から左の文字で終わる行: 行末のカーソルは本文の右端に居ない。文は、描かれた本文の右端より右から始まる。"""
    ed = editor
    ed.setPlainText("gaussian (0.4, 0.5)\nfoo (0.5, 0.5) # שלום עולם\notsu (0.5, 0.5)\n")
    _pump(0.1)
    assert ed.textCursor().blockNumber() == 0
    cw = _char_w(ed)
    drawn = _text_right_px(ed, 2)                                   # エラーを付ける前に、本文だけの右端を画素で測る
    assert drawn is not None
    assert _line_end(ed, 2).x() < drawn - cw                        # 行末のカーソルは、本文の右端よりずっと左(前はここから測った)
    ed.set_errors({2: "line 2: unknown op"})
    rect, _shown = ed.inline_layout()[2]
    assert rect.x() > drawn                                         # 画素: 本文に重ならない
    assert _natural_right(ed, 2) + 3 * cw - 1 <= rect.x() <= _natural_right(ed, 2) + 3 * cw + 1
    assert _ink(ed, 2, rect.x() - 1)[0] >= 20
    # 左から右の行は今までと同じ位置(行末のカーソル + 3 文字)
    ed.set_errors({1: "line 1: x", 3: "line 3: x"})
    for ln in (1, 3):
        assert ed.inline_layout()[ln][0].x() == _line_end(ed, ln).x() + 3 * cw


def test_message_does_not_overlap_unconfirmed_input_method_text(editor):
    """IME の未確定の文字(行末)で、未確定のカーソルが先頭に居る時も、文は未確定の文字の右から始まる。"""
    from PySide6 import QtGui, QtWidgets
    ed = editor
    ed.set_errors({2: "line 2: unknown op"})
    ed.setTextCursor(_cursor_at(ed, 2, end=True))
    x_before = ed.inline_layout()[2][0].x()
    attr = QtGui.QInputMethodEvent.Attribute(QtGui.QInputMethodEvent.Cursor, 0, 1, None)
    QtWidgets.QApplication.sendEvent(ed, QtGui.QInputMethodEvent("にほんご", [attr]))
    _pump(0.05)
    assert ed.document().findBlockByNumber(1).layout().preeditAreaText() == "にほんご"
    assert ed.toPlainText().splitlines()[1] == "notanop (1, 2)"     # 未確定の文字は文書に入っていない
    right = _natural_right(ed, 2)
    x = ed.inline_layout()[2][0].x()
    assert x >= right + 3 * _char_w(ed) - 1 and x > x_before + 2 * _char_w(ed)
    QtWidgets.QApplication.sendEvent(ed, QtGui.QInputMethodEvent())  # 未確定を取り消す
    _pump(0.05)
    assert ed.inline_layout()[2][0].x() == x_before


def test_inline_error_text_drops_the_line_prefix_in_every_ui_language():
    import studio_program_i18n as spi
    forms = spi.line_label_forms()
    assert len(forms) >= 4                                          # 訳の表が読めている(英語の形だけではない)
    assert forms[0] == "line %d" and "%d 行目" in forms
    for form in forms:
        assert studio.inline_error_text(form % 7 + ": boom", 7) == "boom", form
        assert studio.inline_error_text(form % 7 + ": boom", 8) == form % 7 + ": boom"     # 別の行を指す時は残す
        assert studio.inline_error_text(form % 70 + ": boom", 7) == form % 70 + ": boom"
    assert studio.inline_error_text("3 行目: ZeroDivisionError: division by zero", 3) == "ZeroDivisionError: division by zero"
    assert studio.inline_error_text("3 行目: ", 3) == "3 行目:"                    # 前置きだけの文は空にしない


def test_python_mode_runtime_error_in_japanese_drops_its_own_line_label(editor):
    ed = editor
    ed.set_errors({3: "3 行目: ZeroDivisionError: division by zero"})
    assert ed.inline_messages() == {3: "ZeroDivisionError: division by zero"}
    assert ed.inline_layout()[3][1] == "✕ ZeroDivisionError: division by zero"


def test_control_characters_are_not_drawn(editor):
    assert studio.inline_error_line("\x00ctl\x07\x1b[31mred\x7f\x9b") == "ctl[31mred"
    assert studio.inline_error_text("line 2: a\tb\x00", 2) == "a b"
    assert studio.fit_inline_text("\x1bfirst\nsecond", 99, len) == "first"
    assert studio.inline_error_line("\x00\x1b\nreal") == "real"            # 制御文字だけの行は空の行
    ed = editor
    ed.set_errors({2: "line 2: \x1b[31mboom\x00"})
    assert ed.inline_layout()[2][1] == "✕ [31mboom"


def test_painting_looks_up_the_visible_lines_only(editor, monkeypatch):
    """paintEvent はカーソルの点滅でも走る。そのたびに全エラーを整形しない(作るのは set_errors の時だけ)。"""
    ed = editor
    n = 3000
    ed.setPlainText("\n".join(["gaussian (0.4, 0.5)"] * n))
    ed.set_errors({ln: "line %d: e%d" % (ln, ln) for ln in range(1, n + 1)})
    calls = []
    real = studio.inline_error_text
    monkeypatch.setattr(studio, "inline_error_text", lambda *a: (calls.append(a), real(*a))[1])
    ed.viewport().repaint()
    lay = ed.inline_layout()
    ed.viewport().grab()
    assert calls == []
    assert 0 < len(lay) < 60 and lay[1][1] == "✕ e1"
    assert _ink(ed, 1)[0] >= 5
    ed.set_errors({1: "line 1: again"})                             # 入れ直した時は作る
    assert len(calls) == 1 and ed.inline_layout()[1][1] == "✕ again"
