# -*- coding: utf-8 -*-
"""日本語の UI に英語のまま残る文の門と台帳(2026-11-13、初回起動の点検 M9)。

従来の門(test_studio_first_minute_2026_11_12.py)は、窓に並ぶ見出し・ボタン・メニューの字だけを数えていた。
この門は、それに入らない 2 種類を数える。

1. **ツールヒント**(実際に Studio を起動し、日本語に切り替えて数える)。起動した窓に在る部品の全部(隠れている
   部品も含む)と QAction。後から開く窓(3-D ビューア・設定 …)の部品は、起動時には無いので入らない。
   **op の一覧の行(QListWidgetItem)のツールヒントは数えない**(部品ではない。op 名・HALCON の別名・category・
   sort の英語で、2026-11-15 に日本語の UI で 706 行の全部が英語のまま。直す前も 1003 行の全部)。
2. **書いた所で tr() を通らない文**(studio.py の構文木から): ステータスの文 ``flash(...)``、エラーの窓の題
   ``report_error(題, ...)`` / ``ERROR_HOOK``、確認 ``CONFIRM_HOOK``、``QMessageBox.*`` の題と文、窓の題
   ``setWindowTitle(...)``、部品の字 ``setText`` / ``setPlainText`` / ``setPlaceholderText`` / ``set_message`` /
   ``showMessage`` / ``addButton``。``flash`` と ``report_error`` の題は中で ``tr()`` を通し、``setText`` で置いた
   部品の字は言語の切り替えの時に表を引くので、**書式の無い文で表に日本語の行がある物**は訳されている扱い。
   書式つき(``"... %s" % x``・``"..." + x``)は書いた所で ``tr()`` を通す。

★この門が見ない物(2026-11-15、PR #316 の独立レビューで分かった範囲。下の試験
``test_what_the_gate_does_not_see_is_written_down`` に同じ形を書いてある): 変数に入れてから渡した文
(``msg = "..."; flash(msg)``)、``"...".format(x)``、条件式(``"a" if c else "b"``)、表に無い名前の呼び出し。
「全部」ではなく「この 16 種の呼び出しに直書きした文」の台帳。ツールヒントの側は、op の一覧の行のツールヒントを
見ない(``test_english_tooltips_in_japanese_match_the_ledger`` が、見ていない事と件数を確かめる)。

残っている物は台帳 ``tests/data/studio_untranslated_ja.json`` に全部並べる。

* 台帳に無い英語の文が増えたら落ちる(``tr()`` を通して表に行を足すか、意図して残すなら台帳に足す)。
* 台帳にあるのに訳された(または消えた)ら落ちる(台帳から外す。台帳を古い言い訳の置き場にしない)。

2026-11-13 の直しの前後: 部品のツールヒント 99 → 4(見えている部品だけの数え方。残りは Program 欄の 4 つ)、
書いた所で tr() を通らない文 161 → 113(10 種の呼び出し)。2026-11-15: 隠れている部品のヒントも数えて 17、
部品の字の呼び出しを足して台帳の件数。
"""
import ast
import json
import os
import re
import time
from collections import Counter

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "tests", "data", "studio_untranslated_ja.json")
_CJK = re.compile("[぀-ヿ一-鿿]")

#: 呼び出しの名前 → 数える引数の位置
_CALLS = {"flash": (0,), "report_error": (0,), "ERROR_HOOK": (1, 2), "CONFIRM_HOOK": (1, 2),
          "setWindowTitle": (0,), "information": (1, 2), "warning": (1, 2), "critical": (1, 2),
          "question": (1, 2), "about": (1, 2),
          # 2026-11-15: 部品の字(状態の行・入力欄の案内・画像の欄の文 …)
          "setText": (0,), "setPlainText": (0,), "setPlaceholderText": (0,), "set_message": (0,),
          "showMessage": (0,), "addButton": (0,), "setToolTip": (0,), "QPushButton": (0,),
          "addAction": (0,)}
#: 表を実行時に引く呼び出し(書式の無い文は、表に行があれば訳される): flash と report_error の題は中で tr() を通し、
#: setText で置いた部品の字は言語の切り替えの時に表を引く
_TR_INSIDE = ("flash", "report_error", "setText", "setToolTip", "addAction")
#: 呼び出しごとの件数の下限(走査が一部だけ空になっても気づく。実数の 8 割ほど)
# UX-S10 localized five Studio window titles; retain a floor for the remaining titles.
# UX-S10 で Studio の窓題5件を翻訳したため、残りの窓題10件に下限を保つ。
# setText is 28 after L2b translated one direct status assignment; keep the
# measured floor until the remaining direct literals are localized in L2c2.
# UX-L2d: flash is now 2 because direct English messages were routed through tr().
# UX-L2d: flash は直書きの英語を tr() に通すようになり、実測値が 2 まで減った。
# 2026-12-31 (1.4.4): setText は特徴量の検査の 5 文を訳して実測 23。下限はその 8 割。
_FLOORS = {"flash": 2, "report_error": 28, "setWindowTitle": 10, "setText": 18, "setPlaceholderText": 2}

_S9_FLASH_PERCENT = {
    "step %d/%d — %s (showing this stage's result)", "stage %d (%s) %s",
    "holdout: %d ran, %d failed%s", "events %s: %s events, %d×%d, columns %s%s",
    "graphics window limit reached (%d) — close one, or raise it via set_system('max_graphics_windows', n)",
    "no images (%s) in that folder", "copied %s form of '%s' to the clipboard",
    "pipeline input ← spectrogram of %s (%d × %d, dB normalised)", "copied '%s' to the clipboard",
    "code has %d error(s)", "‘%s’ is a general-algorithm op (seq/scalar) — run it via CLI: fullseye algo run %s",
    "BVH %s: %d joints × %d frames (%.1f s) — joint paths coloured by time (blue → red)",
    "SWC %s: %d nodes (soma yellow, axon blue, dendrites red/purple)",
    "%s %s: %s vertices, %s triangles (joints at qpos = 0)",
    "3DGS %s: %s gaussians (%s shown, opacity ≥ 0.05) — centres coloured by SH DC",
    "volume %s -> shell %s pts (thr %.4g%s)", "3D viewer: %s (%s, %d pts)",
    "feature table copied as CSV (%d rows)", "cluster table copied as CSV (%d rows)",
    "settings applied (threads %d · timeout %d ms · windows ≤%d · font %dpt)",
    "%s: values [%.4g, %.4g] mapped to [0, 1]", "step summaries unavailable: %s",
    "copied 3-D example '%s' to the clipboard", "copied 2-D example '%s' to the clipboard",
    "pipeline input ← %s", "cannot display: %s", "displayed %s in %s",
    "viewer: not an image — %s", "%s: %s", "example source not found: examples_3d/%s.py",
    "example source not found: %s/%s.py",
}
_S9_FLASH_FIXED = {
    "loaded dev_* visualization demo", "guide not built: run `py -3.11 tools/opdocs.py html`",
    "copied export to the clipboard", "build a pipeline first, then validate it on a holdout set",
    "variable is not iconic — see the inspector", "load an image first — 3-D surface needs a height/depth map",
    "3-D surface needs OpenGL — unavailable in this display session",
    "the primary graphics window stays open (resident view)", "nothing to run — the editor is empty",
    "cannot render variable", "loaded sample pipeline from help",
}
_S9_SETTINGS_TOOLTIPS = {
    "set_system('thread_num'): OpenCV worker threads (0 = default / all). Affects interactive operator speed.",
    "set_operator_timeout: SOFT per-stage timeout — a slower stage is flagged in Run status (native ops cannot be hard-interrupted; 0 = off).",
    "set_system('max_graphics_windows'): cap on open graphics windows.\nGuards every path (dev_open_window scripts, Ctrl+G, variable display) so a looping program cannot flood the MDI.",
    "Default display mode (LUT) — applied now and restored on startup.",
    "dev_set_draw default: how a region result is painted over the image.",
    "dev_set_line_width default for the margin draw mode.",
    "Monospace font size for the program editor, Python Editor tabs and code windows.",
    "Typeface of every place that shows or takes code. Automatic: the first installed face whose full-width characters are exactly two half-width cells (BIZ UDGothic, MS Gothic).",
    "Interpreter used by the Python Editor's Run. Empty = the Python running Studio. A non-existent path is refused (fail-closed).",
}


def _raw_flash_candidates(src):
    """Return literal flash templates before tr() is considered (S9 floor guard)."""
    out = []
    for node in ast.walk(ast.parse(src)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "flash" and node.args):
            continue
        arg = node.args[0]
        if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id == "tr":
            arg = arg.args[0] if arg.args else arg
        if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Mod):
            left = arg.left
            if isinstance(left, ast.Call) and isinstance(left.func, ast.Name) and left.func.id == "tr":
                left = left.args[0] if left.args else left
            if isinstance(left, ast.Constant) and isinstance(left.value, str):
                out.append(("percent", left.value))
        elif isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            out.append(("fixed", arg.value))
    return out


def _english(text):
    return bool(re.search(r"[A-Za-z]{3,}", text or "")) and not _CJK.search(text or "")


def _head(node):
    """引数が tr() を通らない文字列なら (書式の有無, 先頭の文字列)。tr() を通る・文字列でない時は None。"""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr":
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return False, node.value
    if isinstance(node, ast.JoinedStr):
        parts = [v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)]
        return (True, "".join(parts)) if parts else None
    if isinstance(node, ast.BinOp):
        got = _head(node.left)
        return (True, got[1]) if got else None
    return None


def untranslated_literals(src=None, table=None):
    """studio.py の中で、日本語の UI でも英語のまま出る文の (呼び出し, 文) の一覧(並びは出てくる順)。"""
    import studio
    if src is None:
        with open(os.path.join(ROOT, "studio.py"), encoding="utf-8") as f:
            src = f.read()
    table = studio.STRINGS_I18N if table is None else table
    out = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
        if name not in _CALLS:
            continue
        for i in _CALLS[name]:
            if i >= len(node.args):
                continue
            got = _head(node.args[i])
            if got is None:
                continue
            formatted, text = got
            if not _english(text):
                continue
            if name in _TR_INSIDE and not formatted and (table.get(text) or {}).get("ja"):
                continue
            out.append((name, text))
    return out


def direct_error_literals(src=None):
    """Return direct ``errs.append("...")`` literals that bypass ``tr()``.

    Program parser errors are displayed in the Studio UI, so this small AST
    guard keeps every literal error message on the same translation path.
    """
    if src is None:
        with open(os.path.join(ROOT, "studio.py"), encoding="utf-8") as f:
            src = f.read()
    out = []
    for node in ast.walk(ast.parse(src)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "append" and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "errs" and node.args):
            continue
        arg = node.args[0]
        if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id in {
                "tr", "_HdevError", "_program_stage_limit_message", "_program_plain_stage_limit_message"}:
            continue
        if isinstance(arg, ast.BinOp):
            left = arg.left
            if isinstance(left, ast.Call) and isinstance(left.func, ast.Name) and left.func.id in {
                    "tr", "_program_stage_limit_message", "_program_plain_stage_limit_message"}:
                continue
            out.append(ast.unparse(arg))
        elif isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            out.append(arg.value)
    return out


def english_tooltips_in_japanese():
    """日本語に切り替えた Studio の窓で、英語のまま出るツールヒント(重複なし、並べ替え済み)。

    ``(数えたツールヒントの数, 英語のままの物, op の一覧の行のツールヒント)``。3 つ目は門の範囲外(数えない物の
    件数を確かめる為だけに返す)。"""
    from PySide6 import QtGui, QtWidgets
    import studio
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _model = studio.build_window()
    win.show()
    end = time.monotonic() + 0.5
    while time.monotonic() < end:
        app.processEvents(); time.sleep(0.01)
    try:
        win._apply_language("ja"); app.processEvents()
        qt_own = set()
        for sub in win.findChildren(QtWidgets.QMdiSubWindow):
            menu = sub.systemMenu()
            if menu is not None:
                qt_own.update(menu.actions())
        # ★2026-11-15: 隠れている部品も数える(タブの裏・畳んだ欄。見えている部品だけだと 4、全部で 17)
        tips = [w.toolTip() for w in win.findChildren(QtWidgets.QWidget) if w.toolTip()]
        tips += [a.toolTip() for a in win.findChildren(QtGui.QAction)
                 if a not in qt_own and a.toolTip() and a.toolTip() != a.text().replace("&", "")]
        tips = sorted({t.strip() for t in tips if t.strip()})
        lst = win._op_list
        rows = [lst.item(i).toolTip() for i in range(lst.count()) if lst.item(i).toolTip()]
        return len(tips), [t for t in tips if _english(t) and not re.fullmatch(r"[a-z][a-z0-9_]*", t)
                           and t != "Fullseye Studio"], rows
    finally:
        studio._UI_LANG["code"] = "en"
        win.close_guard = lambda: True
        win.quiesce(); win.close()


def _ledger():
    with open(LEDGER, encoding="utf-8") as f:
        return json.load(f)


def test_untranslated_literals_match_the_ledger():
    got = untranslated_literals()
    assert len(got) >= 80, len(got)                        # 数え方が壊れて空になっていない(2026-12-31: 12 文を訳して 105 → 93)
    per_call = Counter(name for name, _text in got)
    for name, floor in _FLOORS.items():
        assert per_call[name] >= floor, (name, per_call[name], floor)
    have = Counter(map(tuple, _ledger()["literals"]))
    now = Counter(got)
    new = sorted((now - have).elements())
    gone = sorted((have - now).elements())
    assert not new, ("日本語の UI で英語のまま出る文が増えた(tr() を通して i18n.json に行を足すか、意図して残すなら "
                     "tests/data/studio_untranslated_ja.json の literals に足す): %s" % new[:10])
    assert not gone, "訳された(または消えた)文が台帳に残っている。台帳から外す: %s" % gone[:10]


def test_s9_ast_scope_has_floor_and_no_untranslated_targets():
    """S9 の数え方は、修正前の 32 個の ``%`` 書式と 12 個の固定文を拾い、修正後は漏らさない。"""
    with open(os.path.join(ROOT, "studio.py"), encoding="utf-8") as f:
        src = f.read()
    raw = _raw_flash_candidates(src)
    assert sum(kind == "percent" for kind, _text in raw) >= 32
    assert sum(kind == "fixed" for kind, _text in raw) >= 12
    got = untranslated_literals(src=src)
    assert not {(name, text) for name, text in got
                if name == "flash" and text in (_S9_FLASH_PERCENT | _S9_FLASH_FIXED)}
    assert not {(name, text) for name, text in got
                if (name == "setWindowTitle" and text in {
                    "Feature inspection", "Video cube — space × time volume",
                    "Compound eye → brain — %s", "System settings — Fullseye Studio"})
                or (name == "QPushButton" and text == "Close")
                or (name == "setToolTip" and text in _S9_SETTINGS_TOOLTIPS)
                or (name == "addAction" and text in {"Apply layout: %s", "Delete layout: %s"})}


def test_program_errors_are_translation_keys_and_not_direct_literals():
    with open(os.path.join(ROOT, "studio.py"), encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    appends = [node for node in ast.walk(tree)
               if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
               and node.func.attr == "append" and isinstance(node.func.value, ast.Name)
               and node.func.value.id == "errs"]
    parser_sites = [node for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "_hdev_error"]
    assert len(parser_sites) >= 15, "parser error scan stopped seeing _hdev_error sites"
    except_sites = []
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name in {
                "_hdev_parse_op", "_hdev_eval_cond", "parse_hdev_program_lines"}:
            except_sites.extend(n for n in ast.walk(fn) if isinstance(n, ast.ExceptHandler))
    assert len(except_sites) >= 4, "constant-parser exception sites are no longer enumerated"
    assert direct_error_literals(src) == []
    mutated = src.replace("errs.append(_HdevError(line, text))",
                          "errs.append('line %d: %s' % (line, text))", 1)
    assert direct_error_literals(mutated), "BinOp error literals bypass the AST gate"


def test_s9_headless_japanese_settings_and_tool_dialogs(monkeypatch, tmp_path):
    """Offscreen ja smoke: settings chrome and the three Tools windows agree with their menu labels."""
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    from PySide6 import QtWidgets
    import studio

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    old_language = studio._UI_LANG["code"]
    win._apply_language("ja")
    dialogs = []
    old_exec = QtWidgets.QDialog.exec
    QtWidgets.QDialog.exec = lambda self: QtWidgets.QDialog.Rejected
    try:
        win._open_system_settings()
        settings = win._system_dialog
        assert settings.windowTitle() == "システムの設定 — Fullseye Studio"
        assert {b.text() for b in settings.findChildren(QtWidgets.QPushButton)} >= {"OK", "キャンセル"}
        assert settings.findChild(QtWidgets.QLineEdit).placeholderText().endswith("(空欄 = この Studio の Python)")
        tips = {w.toolTip() for w in settings.findChildren(QtWidgets.QWidget) if w.toolTip()}
        assert {studio.tr(k) for k in _S9_SETTINGS_TOOLTIPS} <= tips
        dialogs.append(settings)

        feature = win._feature_inspection["open"](); dialogs.append(feature)
        tabs = feature._feat["tabs"]
        assert feature.windowTitle() == studio.tr("Feature inspection…").rstrip("…")
        assert [tabs.tabText(i) for i in range(tabs.count())] == [studio.tr("2-D regions"), studio.tr("3-D clusters")]
        assert {b.text() for b in feature.findChildren(QtWidgets.QPushButton)} >= {
            studio.tr("Load point cloud…"), studio.tr("Demo clusters"), studio.tr("Cluster"),
            studio.tr("Copy as CSV"), studio.tr("Refresh from result")}

        video = win._open_video_cube_panel(); dialogs.append(video)
        assert video.windowTitle().startswith(studio.tr("Video cube (space × time volume)…").rstrip("…"))
        assert studio.tr("Save GIF…") in {b.text() for b in video.findChildren(QtWidgets.QPushButton)}

        eye = win._open_eye_brain_panel(); dialogs.append(eye)
        assert eye.windowTitle().startswith(studio.tr("Compound eye → brain (connectome wave)…").rstrip("…"))
        assert studio.tr("degree-preserving shuffle (control)") in {
            b.text() for b in eye.findChildren(QtWidgets.QCheckBox)}
    finally:
        QtWidgets.QDialog.exec = old_exec
        for dlg in dialogs:
            dlg.close()
        win._apply_language(old_language)
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()


def test_english_tooltips_in_japanese_match_the_ledger(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    shown, eng, rows = english_tooltips_in_japanese()
    assert shown > 150, shown                              # 窓のツールヒントを実際に読めている(隠れた部品も)
    # ★範囲外(2026-11-15、PR #316 の独立レビュー 3 回目): op の一覧の行のツールヒントは、ほぼ全部が英語のまま
    # (op 名・HALCON の別名・category・sort)。台帳は数えない。訳し始めたら、ここを台帳の件数に替える。
    assert len(rows) >= 500, len(rows)
    assert sum(1 for t in rows if _english(t)) >= 0.9 * len(rows)
    assert not set(t.strip() for t in rows) & set(eng)
    want = sorted(_ledger()["tooltips"])
    assert eng == want, ("日本語の UI で英語のままのツールヒントが台帳と違う。増えた: %s / 訳された: %s"
                         % (sorted(set(eng) - set(want))[:5], sorted(set(want) - set(eng))[:5]))


def test_the_gate_sees_a_new_english_message():
    """門そのものの確かめ: 表に無い文・書式つきの文・tr() を通した文・表にある文を見分ける。"""
    src = (
        "flash('a brand new message')\n"
        "flash('pipeline cleared')\n"
        "flash('saved ' + name)\n"
        "flash(tr('saved %s') % name)\n"
        "dlg.setWindowTitle('Brand new window')\n"
        "dlg.setWindowTitle(tr('Brand new window'))\n"
        "report_error('Could not open image', e)\n"
        "QtWidgets.QMessageBox.question(win, 'Odd title', 'Odd text')\n"
    )
    table = {"pipeline cleared": {"ja": "処理手順を空にしました"}, "Could not open image": {"ja": "画像を開けませんでした"}}
    got = untranslated_literals(src, table)
    assert got == [("flash", "a brand new message"), ("flash", "saved "), ("setWindowTitle", "Brand new window"),
                   ("question", "Odd title"), ("question", "Odd text")], got
    # 部品の字(2026-11-15 に足した呼び出し)
    src = (
        "status.setText('applied %d stage(s)' % n)\n"
        "status.setText('ready')\n"
        "status.setText('pipeline cleared')\n"
        "edit.setPlaceholderText('search operators…')\n"
        "view.set_message('Nothing to display')\n"
        "bar.showMessage('done ' + name)\n"
        "box.addButton('Throw away', role)\n"
        "box.addButton(tr('Throw away'), role)\n"
    )
    got = untranslated_literals(src, table)
    assert got == [("setText", "applied %d stage(s)"), ("setText", "ready"),
                   ("setPlaceholderText", "search operators…"), ("set_message", "Nothing to display"),
                   ("showMessage", "done "), ("addButton", "Throw away")], got


def test_what_the_gate_does_not_see_is_written_down():
    """門の限界(2026-11-15、PR #316 の独立レビュー): 変数に入れてから渡した文・``.format``・条件式は見ない。
    見えるようにしたら、この試験を書き換える(限界を黙って残さない)。"""
    src = (
        "msg = 'said through a variable'\n"
        "flash(msg)\n"
        "flash('with a format call {}'.format(x))\n"
        "flash('one text' if ok else 'another text')\n"
        "status.setText(text)\n"
        "other_call('an unlisted call')\n"
    )
    assert untranslated_literals(src, {}) == []
