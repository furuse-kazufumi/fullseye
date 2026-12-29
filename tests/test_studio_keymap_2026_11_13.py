# -*- coding: utf-8 -*-
"""studio_keymap / studio_keymap_qt: 利用者が決められるショートカットキー(登録簿・型・当たり・保存・設定の窓)。

前半は Qt なし(登録簿・正規化・当たりの判定・保存の形・読み込みの拒否・文の書き換え・対訳・文書の表)。
後半は offscreen の本物の窓(``studio.build_window``)に、配線の覚え書きどおりに取り付けて確かめる:
メニューの表示と実際のキーの一致、新しいキーで効き古いキーで効かない事(窓全体・Program 欄・矩形選択の部品)、
保存して次の起動で効く事、壊れた設定でも起動する事、言語の切り替え、設定の窓(探す・記録・当たり・戻す・型・
書き出しと読み込み)、別窓の QShortcut。設定は一時ファイル(利用者のレジストリには書かない)。
"""
import json
import os
import re
import time

import pytest

import studio_editops as eo
import studio_keymap as km
from clockkit import rounds_until

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# --------------------------------------------------------------------------- #
# 登録簿
# --------------------------------------------------------------------------- #
def test_registry_counts_and_every_command_has_a_scope_and_default_keys():
    cmds = km.COMMANDS
    # 件数を先に確かめる(足した・消したら、ここが知らせる)
    assert len(cmds) == 156                                               # + copy_report
    assert sum(not c.fixed for c in cmds) == 142 and sum(c.fixed for c in cmds) == 14
    assert sum(bool(c.keys) for c in cmds if not c.fixed) == 92           # ask_ai に既定のキーは無い
    assert sum(len(c.keys) for c in cmds if not c.fixed) == 98
    assert len({c.id for c in cmds}) == len(cmds)
    for c in cmds:
        assert re.fullmatch(r"[a-z][a-z0-9_]*", c.id), c.id
        assert c.scope in km.SCOPES, c.id
        assert isinstance(c.keys, tuple), c.id
        assert all(km.normalize_sequence(k) == k for k in c.keys), c.id
        assert c.title and c.title.strip() == c.title, c.id
        if c.fixed:
            assert c.keys and not c.target, c.id                      # 組み込みはキーを持ち、取り付け先は無い
        else:
            assert c.target.split(":")[0] in {"action", "label", "attr", "work_mode", "editops", "shortcut", "own",
                                              "filter"}
        if c.target.startswith("filter:"):
            assert c.scope == "program_editor" and c.ide == c.target.split(":", 1)[1], c.id   # 欄のフィルタだけが受ける
        if c.target.startswith("action:"):
            assert c.target == "action:" + c.id                        # win._actions の鍵 = ID
        for m in c.mentions:
            assert m in km.BY_ID and m != c.id
        if c.ide:
            assert c.scope in ("program_editor", "window"), c.id
        for a in c.adopt:
            assert km.ADOPTED[a] == c.id and a not in km.BY_ID
    used = {s for _t, scopes in km.PLACES.values() for s in scopes}
    assert used == set(km.SCOPES)                                      # どの範囲も、どこかの場所で効く


def test_the_editor_commands_are_the_box_selection_table_one_to_one():
    rows = [c for c in km.COMMANDS if c.target.startswith("editops:")]
    assert len(rows) == len(eo.KEYMAP) == 15
    for c, b in zip(rows, eo.KEYMAP):
        assert c.target == "editops:" + b.command and c.id == km.editops_id(b.command)
        assert c.keys == tuple(eo.normalize_key(k) for k in b.keys)
        assert c.title == b.title
    assert km.BY_ID["editops_box_cancel"].scope == "editor_box"
    assert km.BY_ID["editops_line_comment"].scope == "editor_no_comment"


@pytest.mark.parametrize("preset", sorted(km.PRESETS))
def test_presets_have_no_conflict_and_no_key_the_os_takes(preset):
    k = km.Keymap(preset)
    probs = k.problems()
    assert [p for p in probs if p.level == "error"] == []
    # 範囲が違うので当たりでない物は info として見えている(空で通る検査にしない)
    infos = {(p.code, p.command, p.key, p.other) for p in probs if p.level == "info"}
    assert ("shadow", "focus_search", "Ctrl+F", "program_find") in infos
    assert ("shadow", "leave_image_focus", "Esc", "editops_box_cancel") in infos
    assert ("shared", "editops_box_cancel", "Esc", "fixed_program_close_find") in infos
    assert len(k.entries()) >= 120
    for cid, keys in km.PRESETS[preset].items():
        assert cid in km.BY_ID and not km.BY_ID[cid].fixed
        assert all(km.normalize_sequence(x) == x for x in keys)
        assert [p for p in km.validate_keys(cid, keys) if p.level == "error"] == []


def test_the_two_presets_differ_where_the_ides_differ():
    vs, code = km.Keymap("visual_studio"), km.Keymap("vscode")
    assert vs.keys("editops_line_duplicate") == ("Ctrl+D",) and vs.keys("editops_multi_add_next") == ("Alt+Shift+.",)
    assert code.keys("editops_multi_add_next") == ("Ctrl+D",) and code.keys("editops_line_duplicate") == ("Alt+Shift+Down",)
    assert code.keys("editops_box_down") == ("Ctrl+Alt+Shift+Down", "Ctrl+Alt+Down")
    assert code.keys("palette") == ("Ctrl+Shift+P", "F1") and code.keys("find_panel") == ("Ctrl+P",)
    assert vs.keys("duplicate_stage") == code.keys("duplicate_stage") == ("Ctrl+D",)  # 段の一覧はどちらも段の複製
    differ = [c.id for c in km.COMMANDS if not c.fixed and vs.keys(c.id) != code.keys(c.id)]
    assert sorted(differ) == sorted(km.PRESETS["vscode"])


# --------------------------------------------------------------------------- #
# キーの書き方
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("raw, want", [
    ("shift+ctrl+k", "Ctrl+Shift+K"), ("Ctrl+K, Ctrl+S", "Ctrl+K, Ctrl+S"), ("ctrl+k ctrl+s", "Ctrl+K, Ctrl+S"),
    ("Ctrl++", "Ctrl++"), ("Ctrl + =", "Ctrl+="), ("Ctrl+,", "Ctrl+,"), ("Ctrl+,, Ctrl+S", "Ctrl+,, Ctrl+S"),
    ("Shift+Alt+.", "Alt+Shift+."), ("backtab", "Shift+Tab"), ("Strg+Umschalt+a", "Ctrl+Shift+A"),
    ("shift+ctrl+alt+meta+k", "Meta+Ctrl+Alt+Shift+K"), ("Ctrl+Shift+Alt+Down", "Ctrl+Alt+Shift+Down"),
    ("escape", "Esc"), ("delete", "Del"), ("pagedown", "PgDown"), ("f12", "F12"), ("Ctrl+Shift+\\", "Ctrl+Shift+\\"),
    ("Enter", "Enter"), ("Return", "Return"), ("+", "+"),
])
def test_normalize_sequence(raw, want):
    assert km.normalize_sequence(raw) == want


@pytest.mark.parametrize("raw, code", [
    ("", "bad_key"), ("Ctrl+", "bad_key"), ("Hyper+K", "bad_key"), ("Ctrl+Shift", "bad_key"), ("Ctrl+あ", "bad_key"),
    ("F36", "bad_key"), ("A, B, C", "too_many_strokes"), (None, "bad_key"),
])
def test_unreadable_keys_are_refused_with_a_reason(raw, code):
    with pytest.raises(km.KeyParseError) as ei:
        km.normalize_sequence(raw)
    assert ei.value.code == code


# --------------------------------------------------------------------------- #
# 当たりの判定(範囲を考える)
# --------------------------------------------------------------------------- #
def _codes(probs):
    return sorted((p.level, p.code, p.other) for p in probs)


def test_same_scope_is_a_conflict_and_nothing_changes():
    k = km.Keymap()
    probs = k.assign("export", ("Ctrl+O",))
    assert _codes(probs) == [("error", "ambiguous", "open_image")]
    assert k.keys("export") == ("Ctrl+E",) and k.keys("open_image") == ("Ctrl+O",) and k.overrides() == {}


def test_window_and_the_stage_list_overlap_so_qt_would_fire_neither():
    probs = km.Keymap().check("export", ("Ctrl+D",))
    errs = [p for p in probs if p.level == "error"]
    assert [(p.code, p.other, p.place) for p in errs] == [("ambiguous", "duplicate_stage", "stage_list")]
    # 同じキーはエディタでは行の複製(部品が先に取る)= 当たりではなく知らせるだけ
    assert ("info", "shadow", "editops_line_duplicate") in _codes(probs)


def test_a_part_that_takes_its_key_first_only_shadows_the_window_key():
    probs = km.Keymap().check("export", ("F3",))
    assert _codes(probs) == [("info", "shadow", "fixed_find_next"), ("info", "shadow", "program_find_next")]
    probs = km.Keymap().check("program_find_next", ("Ctrl+E",))           # 部品の側から見ると「先に取る」
    assert _codes(probs) == [("info", "shadows", "export")]


def test_disjoint_scopes_do_not_conflict():
    assert km.Keymap().check("duplicate_stage", ("Shift+Alt+Up",)) == []    # 段の一覧 と エディタ
    assert km.Keymap().check("python_editor_run", ("F6",)) == []           # 別窓 と 本体の窓全体


def test_two_parts_of_the_same_editor_conflict():
    probs = km.Keymap().check("program_find", ("Ctrl+Shift+K",))
    assert _codes(probs) == [("error", "same_widget", "editops_line_delete")]


def test_a_two_stroke_key_and_its_first_stroke_conflict():
    probs = km.Keymap().check("export", ("Ctrl+K",))
    assert _codes(probs) == [("error", "prefix", "keyboard_settings")]
    assert km.Keymap().check("export", ("Ctrl+K, Ctrl+E",)) == []           # 2 打目が違えば並べられる


def test_a_key_that_never_reaches_the_command_is_refused():
    probs = km.Keymap().check("python_editor_run", ("Ctrl+Space",))
    assert ("error", "unreachable", "fixed_complete") in _codes(probs)
    assert ("warning", "warn_ime", "") in _codes(probs)


def test_key_rules_by_scope():
    k = km.Keymap()
    assert _codes(k.check("editops_line_duplicate", ("Ctrl+K, Ctrl+D",))) == [("error", "chord_not_here", "")]
    assert _codes(k.check("export", ("E",))) == [("error", "plain_key", "")]
    assert _codes(k.check("export", ("Shift+E",))) == [("error", "plain_key", "")]
    assert ("error", "plain_key", "") in _codes(k.check("export", ("Tab",)))
    assert k.check("image_viewer_fit", ("G",)) == []                          # 文字を打たない窓では修飾なしでよい
    assert _codes(k.check("export", ("Alt+Tab",))) == [("error", "os_taken", "")]
    assert _codes(k.check("export", ("Meta+E",))) == [("error", "os_taken", "")]
    assert _codes(k.check("export", ("Ctrl+Alt+E",))) == [("warning", "warn_altgr", "")]
    assert _codes(k.check("export", ("F10",))) == [("warning", "warn_menu_key", "")]
    assert _codes(k.check("export", ("A", "B", "C", "D", "E"))).count(("error", "too_many_keys", "")) == 1
    assert _codes(k.check("fixed_complete", ("Ctrl+F12",))) == [("error", "fixed_command", "")]
    assert _codes(k.check("no_such_command", ("Ctrl+F12",))) == [("error", "unknown_command", "")]
    assert k.assign("export", ("Ctrl+Alt+E",)) and k.keys("export") == ("Ctrl+Alt+E",)   # 警告は当てて知らせる


def test_fixed_entries_from_the_window_take_part():
    menu = km.Entry("menu:File", "Alt+F", "menu_bar", None, True, "Menu bar: File")
    probs = km.Keymap().check("export", ("Alt+F",), extra=[menu])
    assert _codes(probs) == [("error", "mnemonic", "menu:File")]
    assert "Menu bar: File" in km.describe_problem(probs[0], titles={"menu:File": "Menu bar: File"})


# --------------------------------------------------------------------------- #
# 上書き・型・保存の形
# --------------------------------------------------------------------------- #
def test_only_the_overrides_are_kept_and_removing_keys_is_explicit():
    k = km.Keymap()
    assert k.to_data()["bindings"] == {}
    assert k.assign("export", ("Ctrl+Shift+F12",)) == []
    assert k.to_data() == {"format": km.FORMAT, "version": 1, "preset": "visual_studio",
                           "bindings": {"export": ["Ctrl+Shift+F12"]}}
    assert k.assign("export", ("Ctrl+E",)) == [] and k.to_data()["bindings"] == {}      # 既定と同じ = 上書きでない
    k.assign("export", ())
    assert k.keys("export") == () and k.to_data()["bindings"] == {"export": []}
    assert k.reset("export") and k.keys("export") == ("Ctrl+E",)
    k.assign("fit", ("Ctrl+Shift+F12",))
    k.assign("quit", ())
    assert k.reset_all() == 2 and k.overrides() == {}


def test_switching_the_preset_keeps_your_changes_but_drops_the_conflicting_ones():
    k = km.Keymap()
    assert [p.code for p in k.assign("export", ("F10",))] == ["warn_menu_key"]
    k.assign("fit", ("Ctrl+Shift+F12",))
    dropped = k.switch_preset("vscode")
    assert dropped == [("export", ("F10",))]                                  # VS Code 風では F10 = 1 段進む
    assert k.preset == "vscode" and k.overrides() == {"fit": ("Ctrl+Shift+F12",)}
    assert k.keys("dbg_step") == ("F10",) and k.keys("export") == ("Ctrl+E",)
    assert k.switch_preset("visual_studio") == [] and k.keys("fit") == ("Ctrl+Shift+F12",)
    with pytest.raises(ValueError):
        k.switch_preset("emacs")


def test_broken_settings_give_the_default_map_and_say_why():
    for text in ("{broken", "[1, 2]", json.dumps({"format": "other"}), json.dumps({"format": km.FORMAT, "version": 0})):
        k, probs = km.from_settings_text(text)
        assert k == km.Keymap() and probs and probs[0].code == "settings_broken", text
    k, probs = km.from_settings_text(json.dumps({"format": km.FORMAT, "version": 9}))
    assert k == km.Keymap() and [p.code for p in probs] == ["settings_newer"]          # 新しい版: 読まずに残す
    assert km.from_settings_text(None) == (km.Keymap(), [])
    assert km.from_settings_text(12)[1][0].code == "settings_broken"


def test_partly_broken_settings_keep_the_good_part():
    data = {"format": km.FORMAT, "version": 1, "preset": "visual_studio", "bindings": {
        "fit": ["Ctrl+Shift+F12"], "no_such": ["Ctrl+F12"], "quit": ["Ctrl+Hyper+Q"], "fixed_complete": ["Ctrl+F11"],
        "zoom_in": "Ctrl+F10", "export": ["Ctrl+O"], "zoom_out": ["Ctrl+Alt+Z"]}}
    k, probs = km.from_settings_text(json.dumps(data))
    assert k.overrides() == {"fit": ("Ctrl+Shift+F12",), "zoom_out": ("Ctrl+Alt+Z",)}
    codes = {(p.code, p.command) for p in probs}
    assert {("unknown_command", "no_such"), ("bad_key", "quit"), ("fixed_command", "fixed_complete"),
            ("bad_type", "zoom_in"), ("ambiguous", "export"), ("warn_altgr", "zoom_out")} <= codes


def test_export_and_import_round_trip():
    k = km.Keymap("vscode")
    k.assign("fit", ("Ctrl+Shift+F12",))
    k.assign("quit", ())
    k.assign("keyboard_settings", ("Ctrl+K, Ctrl+K",))
    text = k.to_json()
    assert text.endswith("\n") and "\r" not in text
    got, probs = km.import_text(text)
    assert got == k and probs == []
    got2, _ = km.import_text(text.encode("utf-8"))
    assert got2 == k


def _doc(**over):
    d = {"format": km.FORMAT, "version": 1, "preset": "visual_studio", "bindings": {"fit": ["Ctrl+Shift+F12"]}}
    d.update(over)
    return json.dumps(d)


_REFUSED = [
    ("not json", "bad_json"),
    (b"\xff\xfe\x00", "bad_json"),
    ("[]", "bad_type"),
    (_doc(format="vscode-keybindings"), "bad_format"),
    (_doc(version=2), "bad_version"),
    (_doc(version=True), "bad_version"),
    (_doc(preset="emacs"), "unknown_preset"),
    (_doc(extra_field=1), "bad_type"),
    (_doc(bindings=[]), "bad_type"),
    (_doc(bindings={"no_such": ["Ctrl+F12"]}), "unknown_command"),
    (_doc(bindings={"fit": "Ctrl+F12"}), "bad_type"),
    (_doc(bindings={"fit": [12]}), "bad_type"),
    (_doc(bindings={"fit": ["Ctrl+Hyper+F"]}), "bad_key"),
    (_doc(bindings={"fit": ["Ctrl+O"]}), "ambiguous"),
    (_doc(bindings={"fit": ["Alt+Tab"]}), "os_taken"),
    (_doc(bindings={"fixed_complete": ["Ctrl+F12"]}), "fixed_command"),
    ("x" * (km.MAX_IMPORT_BYTES + 1), "too_big"),
    (_doc(bindings={"c%d" % i: [] for i in range(200)}), "too_big"),
]


@pytest.mark.parametrize("case", range(len(_REFUSED)), ids=[c for _d, c in _REFUSED])
def test_import_is_fail_closed(case):
    data, code = _REFUSED[case]
    got, probs = km.import_text(data)
    assert got is None
    assert code in [p.code for p in probs], probs


def test_import_reads_a_file_saved_with_a_bom():
    """確かめの担当 2 回目: PowerShell 5.1 の Out-File や古いメモ帳で保存し直すと先頭に BOM が付き、正しい書き出しの
    ファイルが「Not a JSON file」で断られた。"""
    text = km.Keymap(overrides={"fit": ["Ctrl+Shift+F12"]}).to_json()
    for data in (b"\xef\xbb\xbf" + text.encode("utf-8"), "\ufeff" + text):
        got, probs = km.import_text(data)
        assert got is not None and got.keys("fit") == ("Ctrl+Shift+F12",) and probs == [], (data[:4], probs)
    bad, probs = km.import_text(b"\xef\xbb\xbf{broken")
    assert bad is None and [p.code for p in probs] == ["bad_json"]       # BOM の後ろが壊れていれば今までどおり断る


def test_import_with_only_warnings_is_applied_and_the_warnings_are_returned():
    got, probs = km.import_text(_doc(bindings={"fit": ["Ctrl+Alt+F"]}))
    assert got is not None and got.keys("fit") == ("Ctrl+Alt+F",)
    assert [p.code for p in probs] == ["warn_altgr"]


# --------------------------------------------------------------------------- #
# 文の中のキー
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("text, pairs, lang, want", [
    ("Run all (F5 / Ctrl+R)", [(("F5", "Ctrl+R"), ("F8",))], "en", "Run all (F8)"),
    ("Run all (F5 / Ctrl+R)", [(("F5", "Ctrl+R"), ())], "en", "Run all"),
    ("Show the result. Also F5 or Ctrl+R from any panel", [(("F5", "Ctrl+R"), ("F8", "Ctrl+Shift+R"))], "en",
     "Show the result. Also F8 or Ctrl+Shift+R from any panel"),
    ("F5 continue, F6 step", [(("F5",), ("F6",)), (("F6",), ("F5",))], "en", "F6 continue, F5 step"),
    ("Gewählte Stufe nach vorn (Strg+Auf)", [(("Ctrl+Up",), ("Ctrl+Alt+Up",))], "de",
     "Gewählte Stufe nach vorn (Strg+Alt+Auf)"),
    ("Endergebnis anzeigen (Strg+Eingabe)", [(("Ctrl+Return",), ("Ctrl+Shift+Return",))], "de",
     "Endergebnis anzeigen (Strg+Umschalt+Eingabe)"),
    ("Help (Shift+F1); the list stays on F1", [(("F1",), ("F2",))], "en", "Help (Shift+F1); the list stays on F2"),
    ("Settings (Ctrl+K, Ctrl+S)", [(("Ctrl+K, Ctrl+S",), ("Ctrl+K, Ctrl+K",))], "en", "Settings (Ctrl+K, Ctrl+K)"),
    ("No key here", [(("F5",), ("F8",))], "en", "No key here"),
])
def test_retarget_text(text, pairs, lang, want):
    assert km.retarget_text(text, pairs, lang) == want


def test_text_pairs_follow_the_mentions():
    k = km.Keymap()
    k.assign("dbg_run", ("F8",))
    assert km.text_pairs(k, "run_all") == [(("Ctrl+Return",), ("Ctrl+Return",)), (("F5", "Ctrl+R"), ("F8",))]


# --------------------------------------------------------------------------- #
# 一覧と検索
# --------------------------------------------------------------------------- #
def test_rows_and_search():
    k = km.Keymap()
    rows = km.shortcut_rows(k)
    bound = [c for c in km.COMMANDS if c.keys]
    assert len(rows) == len(bound) == 106                                  # + copy_report; result_to_ledger is unbound
    assert len(km.shortcut_rows(k, include_unbound=True)) == len(km.COMMANDS)
    assert [r[0] for r in km.search(rows, "ctrl+d")] == ["duplicate_stage", "editops_line_duplicate"]
    assert [r[0] for r in km.search(rows, "Ctrl+K")] == ["keyboard_settings"]               # 和音の 1 打目でも引ける
    assert {"duplicate_stage", "editops_line_duplicate"} <= {r[0] for r in km.search(rows, "duplicate")}
    assert {r[0] for r in km.search(rows, "stage list")} >= {"remove", "duplicate_stage", "step"}
    assert km.search(rows, "") == rows
    k.assign("fit", ("Ctrl+Shift+F12",))
    row = [r for r in km.shortcut_rows(k) if r[0] == "fit"][0]
    assert row[2] == "Ctrl+Shift+F12" and row[4] is True


# --------------------------------------------------------------------------- #
# 対訳
# --------------------------------------------------------------------------- #
def test_every_own_string_has_five_translations_and_nothing_else():
    table = km.load_table()
    assert km.missing() == []
    assert sorted(table) == sorted(km.ui_strings())
    assert len(table) == 173
    ph = re.compile(r"%\(\w+\)s|%[sd]")
    for en, row in table.items():
        for lang in km.LANGS[1:]:
            assert sorted(ph.findall(row[lang])) == sorted(ph.findall(en)), (en, lang)
            assert row[lang] != en or en in ("1:1 (Image Viewer)",), (en, lang)
    assert km.missing({})[:1] == [(km.ui_strings()[0], "ja")]


def test_every_command_title_has_a_japanese_text_through_the_tables():
    import studio                                                          # noqa: PLC0415  (Qt は使わない)
    tr = km.make_tr("ja", first=lambda s: studio.STRINGS_I18N.get(s, {}).get("ja", s))
    left = [c.id for c in km.COMMANDS if tr(c.title) == c.title]
    assert left == []
    assert tr(km.SCOPES["pipeline_list"].title) == "段の一覧"


@pytest.mark.parametrize("lang", km.LANGS)
def test_every_message_can_be_written_in_every_language(lang):
    tr = km.make_tr(lang)
    for code in km.MESSAGES:
        p = km.Problem("error", code, "export", "Ctrl+E", "open_image", "Ctrl+O", "main", "3")
        text = km.describe_problem(p, tr)
        assert text and "%(" not in text, (lang, code, text)


# --------------------------------------------------------------------------- #
# 文書の表(2 つの型の全部のキー)
# --------------------------------------------------------------------------- #
def _doc_rows():
    path = os.path.join(ROOT, "docs", "STUDIO_KEYBOARD.md")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    rows = {}
    for line in text.splitlines():
        m = re.match(r"\| `([a-z0-9_]+)` \|(.*)\|\s*$", line)
        if m:
            rows[m.group(1)] = [c.strip() for c in m.group(2).split("|")]
    return text, rows


def _cell_keys(cell):
    return tuple(x.strip().strip("`") for x in cell.split(" / ")) if cell != "—" else ()


def test_the_document_lists_every_key_of_both_presets():
    text, rows = _doc_rows()
    assert len(rows) == len(km.COMMANDS)
    for c in km.COMMANDS:
        cells = rows[c.id]
        if c.fixed:
            assert _cell_keys(cells[-1]) == c.keys, c.id
        else:
            assert _cell_keys(cells[-2]) == km.preset_keys("visual_studio", c.id), c.id
            assert _cell_keys(cells[-1]) == km.preset_keys("vscode", c.id), c.id
    for name in ("keymap/user", "Ctrl+K, Ctrl+S", km.FORMAT, "STUDIO_EDITOR_KEYS.md"):
        assert name in text


# --------------------------------------------------------------------------- #
# 本物の窓(offscreen)
# --------------------------------------------------------------------------- #
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _qt():
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: PLC0415
    from PySide6.QtTest import QTest  # noqa: PLC0415
    return QtCore, QtGui, QtWidgets, QTest


@pytest.fixture(scope="module")
def app():
    _QtCore, _QtGui, QtWidgets, _T = _qt()
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _pump(sec=0.05):
    from PySide6 import QtWidgets  # noqa: PLC0415
    end = time.monotonic() + sec
    for _ in rounds_until(end):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture(scope="module")
def studio_mod(app, tmp_path_factory):
    root = tmp_path_factory.mktemp("keymap")
    names = ("FULLSEYE_STUDIO_SETTINGS", "USERPROFILE", "HOME", "USERNAME", "USER")
    old = {name: os.environ.get(name) for name in names}
    os.environ.update({
        "FULLSEYE_STUDIO_SETTINGS": str(root / "studio.ini"),
        "USERPROFILE": str(root / "profile"),
        "HOME": str(root / "home"),
        "USERNAME": "RC2bTestUser",
        "USER": "RC2bTestUser",
    })
    try:
        import studio  # noqa: PLC0415
        yield studio
    finally:
        for name, value in old.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _build(studio_mod, flash=None):
    """本体がキーを取り付ける直前に、試験用の矩形選択だけを取り付けて本物の窓を作る。"""
    import studio_editops_qt as eq  # noqa: PLC0415
    import studio_keymap_qt as kq  # noqa: PLC0415
    original_install = kq.install

    def install_after_editops(w, *args, **kwargs):
        # 本体には繋がない矩形選択部品を、この試験だけはキー部品より先に付ける(D94・D95)。
        ops = eq.install(w._program["edit"], settings=studio_mod._settings,
                         tr=eo.make_tr(lambda: studio_mod._UI_LANG.get("code", "en"), first=studio_mod.tr))
        ops.populate_menu(w._menus["edit"])
        w._actions.update(ops.command_actions(w))
        studio_mod.PALETTE_WORDS.update(eo.PALETTE_WORDS)
        w._editops = ops
        if flash is not None:
            kwargs["flash"] = flash
        return original_install(w, *args, **kwargs)

    kq.install = install_after_editops
    try:
        w, _model = studio_mod.build_window()
    finally:
        kq.install = original_install
    w.resize(1400, 860)
    w.show()
    w.activateWindow()
    _pump(0.3)
    return w, w._keymap


def _close(w):
    w.close_guard = lambda: True
    w.quiesce()
    w.close()
    _pump(0.1)


@pytest.fixture(scope="module")
def win(app, studio_mod):
    import studio_editops_qt as eq  # noqa: PLC0415
    w, _ctl = _build(studio_mod)
    yield w
    for k in list(eo.PALETTE_WORDS) + ["keyboard_settings"]:
        studio_mod.PALETTE_WORDS.pop(k, None)
    studio_mod._UI_LANG["code"] = "en"
    _close(w)
    eq.apply_bindings(None)


@pytest.fixture
def ctl(win, studio_mod):
    c = win._keymap
    yield c
    if c.dialog is not None:
        c.dialog.close()                                                  # 差し替えた確認の窓などを次へ残さない
        c.dialog.deleteLater()
        c.dialog = None
    if studio_mod._UI_LANG.get("code") != "en":
        win._apply_language("en")
    c.keymap = km.Keymap()
    c._commit()
    _pump(0.05)


def _keys_of(obj):
    import studio_keymap_qt as kq  # noqa: PLC0415
    from PySide6 import QtGui  # noqa: PLC0415
    seqs = obj.keys() if isinstance(obj, QtGui.QShortcut) else obj.shortcuts()
    return tuple(kq._seq_text(s) for s in seqs)


def test_install_finds_every_command_of_the_real_window(win, ctl):
    import studio_editops_qt as eq  # noqa: PLC0415
    import studio_keymap_qt as kq  # noqa: PLC0415
    rep = ctl.apply()
    assert rep["missing"] == [] and rep["applied"] >= 85
    assert len(win._actions) >= 100
    assert [k for k in win._actions if k not in km.BY_ID and k not in km.ADOPTED] == []
    # 本体に足した action は登録簿にも載せる。ADOPTED は同じ QAction を help_here として使う旧名。
    assert [k for k in km.ABSORBED if k in win._actions] == []            # 吸わせた action は外した
    st = kq._state(win)
    for cid, en in (("image_focus", "Image focus"), ("leave_image_focus", "Leave image focus"),
                    ("code_to_editor", "Pipeline as code → editor"), ("work_mode_build", "Build pipeline")):
        a = win._actions[cid]
        assert a is st.targets[cid][0] and a.text() == en and a.objectName() == "keymap:" + cid
    assert win._actions["system_settings"] is win._act_system_settings
    code_to_editor = win._actions["code_to_editor"]                       # 右クリックのメニューにしか無かった
    assert any(eq._host_window(w) is win for w in code_to_editor.associatedObjects())
    tools = [a.objectName() for a in win._menus["tools"].actions()]
    assert "keymap:keyboard_settings" in tools
    assert tools.index("keymap:keyboard_settings") > tools.index("keymap:system_settings")


def test_the_menu_key_and_the_real_key_are_the_same_for_every_command(win, ctl):
    import studio_keymap_qt as kq  # noqa: PLC0415
    from PySide6 import QtGui  # noqa: PLC0415
    st = kq._state(win)

    def check():
        n = 0
        for c in km.COMMANDS:
            for obj in st.targets.get(c.id, ()):
                if isinstance(obj, QtGui.QAction):
                    assert _keys_of(obj) == ctl.keymap.keys(c.id), c.id
                    n += 1
        return n

    assert check() >= 85
    for cid, keys in (("export", ("Ctrl+Alt+Shift+E",)), ("dbg_run", ("F8", "Ctrl+Shift+F8")), ("quit", ()),
                      ("duplicate_stage", ("Ctrl+Shift+F9",)), ("program_find", ("Ctrl+F7",)),
                      ("image_focus", ("Ctrl+F11",))):
        assert [p for p in ctl.assign(cid, keys) if p.level == "error"] == [], cid
    assert check() >= 85
    assert _keys_of(win._actions["dbg_run"]) == ("F8", "Ctrl+Shift+F8")
    from PySide6 import QtCore  # noqa: PLC0415
    assert win._actions["duplicate_stage"].shortcutContext() == QtCore.Qt.WidgetWithChildrenShortcut
    file_menu = win._menus["file"]
    assert win._actions["export"] in file_menu.actions()                  # メニューの項目そのものの QAction


def _activate(win):
    win.activateWindow()
    win.raise_()
    _pump(0.1)


def test_a_new_window_key_fires_and_the_old_one_does_not(win, ctl):
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    hits = []
    a = win._actions["zoom_in"]

    def spy(*_a):
        hits.append(1)
    a.triggered.connect(spy)
    try:
        _activate(win)
        win._stage_list.setFocus()
        _pump(0.05)
        assert QtWidgets.QApplication.activeWindow() is win
        QTest.keyClick(win._stage_list, K.Key_Equal, K.ControlModifier)
        assert hits == [1]
        assert ctl.assign("zoom_in", ("Ctrl+F11",)) == []
        QTest.keyClick(win._stage_list, K.Key_Equal, K.ControlModifier)
        assert hits == [1]                                                # 古いキーでは効かない
        QTest.keyClick(win._stage_list, K.Key_F11, K.ControlModifier)
        assert hits == [1, 1]                                             # 新しいキーで効く
    finally:
        a.triggered.disconnect(spy)                                       # 本体の配線(ズーム)は残す


def _program(win, text):
    ed = win._program["edit"]
    win._docks["program"].show()
    win.activateWindow()
    ed.setPlainText(text)
    ed.setFocus()
    _pump(0.2)
    return ed


def test_the_program_editor_follows_a_changed_key(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    bar = win._program["find"]["bar"]
    hits = []

    def spy(*_a):
        hits.append(1)
    win._actions["focus_search"].triggered.connect(spy)
    try:
        _activate(win)
        ed = _program(win, "blur (0.5, 0.5)\notsu (0.5, 0.5)")
        QTest.keyClick(ed, K.Key_F, K.ControlModifier)
        assert bar.isVisible() and hits == []                             # 既定: 欄の検索が窓の Ctrl+F より先
        bar.close_bar()
        assert ctl.assign("program_find", ("Ctrl+F7",)) == []
        ed.setFocus()
        _pump(0.05)
        QTest.keyClick(ed, K.Key_F7, K.ControlModifier)
        assert bar.isVisible()                                            # 新しいキーで欄の検索
        bar.close_bar()
        ed.setFocus()
        _pump(0.05)
        QTest.keyClick(ed, K.Key_F, K.ControlModifier)
        assert not bar.isVisible() and hits == [1]                        # 古いキーは欄に通さず、窓の Ctrl+F が撃たれる
        assert _keys_of(win._actions["program_find"]) == ("Ctrl+F7",)     # メニューの表示も新しいキー
    finally:
        win._actions["focus_search"].triggered.disconnect(spy)
        bar.close_bar()


def test_box_selection_editor_keys_follow_the_registry(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    from PySide6 import QtWidgets  # noqa: PLC0415
    K = QtCore.Qt
    ops = win._editops
    _activate(win)
    ed = _program(win, "a\nb")
    QTest.keyClick(ed, K.Key_D, K.ControlModifier)
    assert ed.toPlainText() == "a\na\nb"                                  # 既定: Ctrl+D = 行の複製
    ed.undo()
    assert ctl.assign("editops_line_duplicate", ("Ctrl+F9",)) == []
    assert ops.keys_for("line.duplicate") == ("Ctrl+F9",)
    ed.setFocus()
    cur = ed.textCursor()
    cur.setPosition(0)
    ed.setTextCursor(cur)
    QTest.keyClick(ed, K.Key_D, K.ControlModifier)
    assert "a\na" not in ed.toPlainText()                                # 古いキーでは複製しない(X11 の Ctrl+D は 1 字消す)
    ed.setPlainText("a\nb")
    ed.setFocus()
    QTest.keyClick(ed, K.Key_F9, K.ControlModifier)
    assert ed.toPlainText() == "a\na\nb"                                  # 新しいキーで複製
    ed.undo()
    labels = [a.text() for m in ops.build_context_menu().findChildren(QtWidgets.QMenu) for a in m.actions()
              if a.objectName() == "editops:line.duplicate"]
    assert labels and all(t.endswith("\tCtrl+F9") for t in labels)
    assert "Ctrl+F9" in ops.howto_text()
    assert eq.check_conflicts(win, ed)["studio"] == []


def test_the_vscode_preset_in_the_editor(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    assert ctl.switch_preset("vscode") == []
    _activate(win)
    ed = _program(win, "abc = abc + 1")
    cur = ed.textCursor()
    cur.setPosition(1)
    ed.setTextCursor(cur)
    QTest.keyClick(ed, K.Key_D, K.ControlModifier)                        # VS Code 風: Ctrl+D = 語を選ぶ → 次の一致
    assert ed.textCursor().selectedText() == "abc" and ed.toPlainText() == "abc = abc + 1"
    QTest.keyClick(ed, K.Key_D, K.ControlModifier)
    assert win._editops.selected_texts() == ["abc", "abc"]
    QTest.keyClick(ed, K.Key_Escape)
    QTest.keyClick(ed, K.Key_Down, K.ShiftModifier | K.AltModifier)       # 行の複製 = Shift+Alt+Down
    assert ed.toPlainText() == "abc = abc + 1\nabc = abc + 1"
    assert _keys_of(win._actions["palette"]) == ("Ctrl+Shift+P", "F1")


def test_a_change_is_saved_and_used_by_the_next_start(win, ctl, studio_mod):
    assert ctl.assign("fit", ("Ctrl+Shift+F12",)) == []
    s = studio_mod._settings()
    saved = json.loads(s.value(km.SETTINGS_KEY))
    assert saved["bindings"] == {"fit": ["Ctrl+Shift+F12"]}
    with open(os.environ["FULLSEYE_STUDIO_SETTINGS"], encoding="utf-8") as fh:
        assert "keymap" in fh.read()
    w2, ctl2 = _build(studio_mod)
    try:
        assert ctl2.keymap.keys("fit") == ("Ctrl+Shift+F12",) and ctl2.load_problems == []
        assert _keys_of(w2._actions["fit"]) == ("Ctrl+Shift+F12",)
    finally:
        _close(w2)
    ctl.apply()


def test_broken_settings_do_not_stop_the_start(win, ctl, studio_mod):
    s = studio_mod._settings()
    s.setValue(km.SETTINGS_KEY, "{this is not json")
    s.sync()
    said = []
    w3, ctl3 = _build(studio_mod, flash=said.append)
    try:
        assert ctl3.keymap == km.Keymap()
        assert [p.code for p in ctl3.load_problems] == ["settings_broken"]
        assert said == [km.MSG_LOAD_BROKEN]
        assert _keys_of(w3._actions["fit"]) == ("Ctrl+0",)
        assert studio_mod._settings().value(km.SETTINGS_KEY) == "{this is not json"   # 起動では書き直さない
        data = {"format": km.FORMAT, "version": 1, "preset": "visual_studio",
                "bindings": {"fit": ["Ctrl+Shift+F12"], "no_such": ["Ctrl+F12"], "export": ["Ctrl+O"]}}
        s = studio_mod._settings()
        s.setValue(km.SETTINGS_KEY, json.dumps(data))
        s.sync()
        probs = ctl3.load()
        ctl3.apply()
        assert ctl3.keymap.overrides() == {"fit": ("Ctrl+Shift+F12",)}
        assert {p.code for p in probs} == {"unknown_command", "ambiguous"}
        assert _keys_of(w3._actions["fit"]) == ("Ctrl+Shift+F12",)
        assert _keys_of(w3._actions["export"]) == ("Ctrl+E",)
    finally:
        _close(w3)
    ctl.apply()


def test_switching_the_language_keeps_the_keys_and_rewrites_the_texts(win, ctl, studio_mod):
    ja_default = studio_mod.STRINGS_I18N["Run all"]["ja"]
    assert ctl.assign("dbg_run", ("F8",)) == []
    a = win._actions["dbg_run"]
    assert a.text() == "Run all"
    win._lang_actions["ja"].trigger()
    _pump(0.05)
    assert _keys_of(a) == ("F8",) and "F8" not in a.text() and "F5" not in a.text()
    assert a.text() == ja_default
    assert win._actions["keyboard_settings"].text() == km.load_table()[km.ACT_SETTINGS]["ja"]
    tip = win._actions["run_all"].toolTip()                               # 帯のボタン: 末尾に自分のキー(D123)
    assert "F8" in tip and "F5" not in tip and not re.search(r"Ctrl\+R(?!eturn)", tip)   # 相手(dbg_run)のキーは今のキー
    assert tip.endswith(" (Ctrl+Return)")
    win._lang_actions["en"].trigger()
    _pump(0.05)
    assert a.text() == "Run all"
    ctl.reset("dbg_run")
    assert a.text() == "Run all" and _keys_of(a) == ("F5", "Ctrl+R")


def test_the_f1_table_and_the_palette_show_the_changed_key(win, ctl, studio_mod):
    assert ctl.assign("quit", ("Ctrl+Shift+F4",)) == []
    rows = studio_mod.shortcut_table([(a.text(), a.shortcut().toString()) for a in win._actions.values()])
    assert ("Quit", "Ctrl+Shift+F4") in rows
    assert ("Image focus", "F11") in rows and ("Leave image focus", "Esc") in rows   # ID の無かった物も載る
    # パレットの行の文は show_palette と同じ式で作る(窓は exec で止まるので開かない)
    labels = ["▸ " + a.text().replace("…", "").strip() for a in win._actions.values()]
    assert "▸ Customize keyboard shortcuts" in labels
    assert ctl.assign("dbg_run", ("F8",)) == []
    labels = ["▸ " + a.text().replace("…", "").strip() for a in win._actions.values()]
    assert "▸ Run all" in labels
    full = {r[0]: r for r in ctl.rows()}
    assert full["quit"][2] == "Ctrl+Shift+F4" and full["quit"][4] is True
    assert full["fixed_mdi_close"][2] == "Ctrl+F4 / Ctrl+W" and full["fixed_mdi_close"][5] is True
    assert full["menu:File"][2] == "Alt+F"
    assert "keyboard_settings" in studio_mod.PALETTE_WORDS


def test_window_mnemonics_take_part_in_the_check(win, ctl):
    probs = ctl.check("export", ("Alt+F",))
    assert [(p.level, p.code, p.other) for p in probs] == [("error", "mnemonic", "menu:File")]
    assert "Menu bar: File" in ctl.describe(probs[0])


# ---- 設定の窓 ------------------------------------------------------------- #
def _press(w, key, mods=None):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    QTest.keyClick(w, key, mods if mods is not None else QtCore.Qt.NoModifier)
    _pump(0.02)


def test_dialog_search_record_conflict_and_assign(win, ctl):
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    dlg = ctl.open_dialog()
    _pump(0.2)
    assert not dlg.isModal() and dlg.isVisible()
    assert dlg.table.rowCount() == len(km.COMMANDS) + 7                     # + メニューバーのニーモニック 7 つ
    dlg.search.setText("ctrl+d")
    assert dlg.visible_ids() == ["duplicate_stage", "editops_line_duplicate"]
    dlg.search.setText("")
    assert len(dlg.visible_ids()) == dlg.table.rowCount()
    assert dlg.select("zoom_in")
    from PySide6 import QtGui  # noqa: PLC0415
    probe = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, K.Key_O, K.ControlModifier)
    QtCore.QCoreApplication.sendEvent(dlg.recorder, probe)
    assert probe.isAccepted()                                             # 記録の間は窓のキーを撃たせない
    _press(dlg.recorder, K.Key_O, K.ControlModifier)
    assert dlg.recorder.text() == "Ctrl+O"
    assert "Open image" in dlg.status.text() and "Main window" in dlg.status.text()
    assert not dlg.b_assign.isEnabled() and not dlg.b_add.isEnabled()     # 当たり: 割り当てられない
    assert ctl.keymap.keys("open_image") == ("Ctrl+O",)                   # 相手は勝手に外さない
    dlg.b_clear.click()
    _press(dlg.recorder, K.Key_F11, K.ControlModifier)
    assert dlg.recorder.text() == "Ctrl+F11" and dlg.b_assign.isEnabled()
    dlg.b_assign.click()
    _pump(0.05)
    assert ctl.keymap.keys("zoom_in") == ("Ctrl+F11",) and _keys_of(win._actions["zoom_in"]) == ("Ctrl+F11",)
    r = dlg.visible_ids().index("zoom_in")
    assert dlg.table.item(r, 1).text() == "Ctrl+F11" and dlg.table.item(r, 3).text() == "●"
    _press(dlg.recorder, K.Key_Equal, K.ControlModifier)
    dlg.b_add.click()
    assert ctl.keymap.keys("zoom_in") == ("Ctrl+F11", "Ctrl+=")
    dlg.b_reset.click()
    assert ctl.keymap.keys("zoom_in") == ("Ctrl+=", "Ctrl++") and not ctl.keymap.is_changed("zoom_in")
    dlg.b_remove.click()
    assert ctl.keymap.keys("zoom_in") == () and _keys_of(win._actions["zoom_in"]) == ()
    h = dlg.table.verticalHeader().defaultSectionSize()
    assert h == dlg.table.fontMetrics().height() + 4


def test_dialog_in_japanese_and_fixed_rows(win, ctl):
    dlg = ctl.open_dialog()
    win._lang_actions["ja"].trigger()
    _pump(0.1)
    table = km.load_table()
    assert dlg.windowTitle() == table[km.DLG_TITLE]["ja"]
    assert dlg.table.horizontalHeaderItem(1).text() == "キー"
    dlg.search.setText("複製")
    assert {"duplicate_stage", "editops_line_duplicate"} <= set(dlg.visible_ids())
    dlg.search.setText("")
    assert dlg.select("fixed_mdi_close")
    assert not dlg.recorder.isEnabled() and not dlg.b_assign.isEnabled()
    assert dlg.hint.text() == table[km.MSG_FIXED]["ja"]
    assert dlg.select("program_find")
    assert dlg.selected.text().endswith("Program 欄")
    win._lang_actions["en"].trigger()
    _pump(0.05)
    assert dlg.windowTitle() == km.DLG_TITLE


def test_dialog_reset_all_and_preset_need_a_confirmation(win, ctl):
    dlg = ctl.open_dialog()
    ctl.assign("export", ("F10",))
    ctl.assign("fit", ("Ctrl+Shift+F12",))
    asked = []
    dlg.confirm = lambda title, text, *_a: asked.append((title, text)) or False
    assert dlg.do_reset_all() is False and len(ctl.keymap.overrides()) == 2   # 断った: 何も変えない
    assert "2" in asked[-1][1]
    assert dlg.switch_preset("vscode") is False and ctl.keymap.preset == "visual_studio"
    assert "F10" in asked[-1][1]                                         # 外れる上書きを先に知らせる
    dlg.confirm = lambda title, text, *_a: True
    assert dlg.switch_preset("vscode") is True
    assert ctl.keymap.preset == "vscode" and ctl.keymap.overrides() == {"fit": ("Ctrl+Shift+F12",)}
    assert dlg.preset.currentData() == "vscode"
    assert dlg.do_reset_all() is True and ctl.keymap.overrides() == {}
    assert ctl.keymap.preset == "vscode"


def test_dialog_export_import_and_a_refused_import(win, ctl, tmp_path):
    dlg = ctl.open_dialog()
    ctl.assign("fit", ("Ctrl+Shift+F12",))
    ctl.assign("keyboard_settings", ("Ctrl+K, Ctrl+K",))
    path = str(tmp_path / "keys.json")
    dlg.ask_save = lambda: path
    assert dlg.do_export() is True
    with open(path, "rb") as fh:
        raw = fh.read()
    assert b"\r" not in raw and json.loads(raw)["bindings"]["fit"] == ["Ctrl+Shift+F12"]
    ctl.reset_all()
    dlg.ask_open = lambda: path
    assert dlg.do_import() is True
    assert ctl.keymap.overrides() == {"fit": ("Ctrl+Shift+F12",), "keyboard_settings": ("Ctrl+K, Ctrl+K",)}
    assert _keys_of(win._actions["fit"]) == ("Ctrl+Shift+F12",)
    bad = str(tmp_path / "bad.json")
    with open(bad, "w", encoding="utf-8") as fh:
        json.dump({"format": km.FORMAT, "version": 1, "bindings": {"fit": ["Ctrl+Alt+F"], "no_such": ["F12"]}}, fh)
    said = []
    dlg.inform = lambda title, text: said.append(text)
    dlg.ask_open = lambda: bad
    assert dlg.do_import() is False
    assert said and "no_such" in said[0]
    assert ctl.keymap.overrides()["fit"] == ("Ctrl+Shift+F12",)          # 断った時は何も当てない


def test_the_recorder_ignores_the_ime_and_records_two_strokes(win, ctl):
    from PySide6 import QtCore, QtGui  # noqa: PLC0415
    K = QtCore.Qt
    dlg = ctl.open_dialog()
    assert dlg.select("keyboard_settings")
    rec = dlg.recorder
    assert rec.allow_chords and not rec.testAttribute(K.WA_InputMethodEnabled)
    rec.setFocus()
    ev = QtGui.QInputMethodEvent()
    ev.setCommitString("あ")
    QtCore.QCoreApplication.sendEvent(rec, ev)
    assert rec.text() == ""
    _press(rec, K.Key_K, K.ControlModifier)
    _press(rec, K.Key_S, K.ControlModifier)
    assert rec.sequence() == "Ctrl+K, Ctrl+S"
    _press(rec, K.Key_E, K.ControlModifier)
    assert rec.sequence() == "Ctrl+E"                                     # 3 打目で始めから
    dlg.b_literal.click()
    _press(rec, K.Key_Tab)
    assert rec.sequence() == "Ctrl+E, Tab"                                # 「そのまま記録」の時は Tab も記録する
    assert dlg.select("editops_line_duplicate")
    assert not rec.allow_chords
    _press(rec, K.Key_K, K.ControlModifier)
    _press(rec, K.Key_G, K.ControlModifier)
    assert rec.sequence() == "Ctrl+G"                                     # エディタは 1 打ずつ
    _press(rec, K.Key_Greater, K.ShiftModifier | K.AltModifier)
    assert rec.sequence() == "Alt+Shift+."                                # Shift で変わる記号は元のキーで


def test_separate_window_shortcuts_follow_the_keymap(win, ctl):
    from PySide6 import QtGui  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    assert ctl.assign("image_viewer_fit", ("G",)) == []
    win._show_image_viewer(None)
    _pump(0.2)
    dlg = win._viewer_dlg
    try:
        found = {s.objectName(): _keys_of(s) for s in dlg.findChildren(QtGui.QShortcut)}
        assert found == {"keymap:image_viewer_fit": ("G",), "keymap:image_viewer_actual_size": ("1",),
                         "keymap:image_viewer_next": ("Right",), "keymap:image_viewer_previous": ("Left",)}
        assert ctl.assign("image_viewer_fit", ("H",)) == []
        fit = [s for s in dlg.findChildren(QtGui.QShortcut) if s.objectName() == "keymap:image_viewer_fit"][0]
        assert _keys_of(fit) == ("H",)
        existing = eq.collect_shortcuts(win, win._program["edit"])
        viewer = [r for r in existing if r[1] == "QShortcut@QDialog"]
        assert len(viewer) == 4 and not any(cov for _k, _o, cov in viewer)   # 別窓のキーは本体の欄に効かない
    finally:
        dlg.close()
    win._act_pyedit.trigger()
    _pump(0.3)
    pdlg = win._pyedit_dlg
    try:
        names = {s.objectName(): _keys_of(s) for s in pdlg.findChildren(QtGui.QShortcut)}
        assert names == {"keymap:python_editor_run": ("F5",), "keymap:python_editor_save": ("Ctrl+S",),
                         "keymap:python_editor_ledger_op": ("Ctrl+Shift+L",)}
        assert ctl.assign("python_editor_run", ("Ctrl+F5",)) == []         # 別窓なので本体の Ctrl+F5 と当たらない
        run = [s for s in pdlg.findChildren(QtGui.QShortcut) if s.objectName() == "keymap:python_editor_run"][0]
        assert _keys_of(run) == ("Ctrl+F5",)
    finally:
        pdlg.close()


# --------------------------------------------------------------------------- #
# 2026-11-13 独立レビュー 1 回目の直し(C1: 設定の読み込みを壊れにくく)
# --------------------------------------------------------------------------- #
_DEEP = "[" * 50000 + "]" * 50000


@pytest.mark.parametrize("text", [
    json.dumps({"format": km.FORMAT, "version": 1, "preset": [], "bindings": {}}),
    json.dumps({"format": km.FORMAT, "version": 1, "preset": {}, "bindings": {}}),
    json.dumps({"format": km.FORMAT, "version": 1, "preset": 3, "bindings": {"fit": ["Ctrl+Shift+F12"]}}),
    json.dumps({"format": km.FORMAT, "version": [1], "bindings": {}}),
    json.dumps({"format": [km.FORMAT], "version": 1}),
    _DEEP,
    '{"format": "%s", "version": 1, "bindings": {"fit": %s}}' % (km.FORMAT, _DEEP),
], ids=["preset_list", "preset_dict", "preset_int", "version_list", "format_list", "deep", "deep_inside"])
def test_settings_of_a_wrong_shape_never_raise_and_give_a_map(text):
    k, probs = km.from_settings_text(text)
    assert isinstance(k, km.Keymap) and probs
    assert all(p.level in ("error", "warning") for p in probs)
    assert probs[0].code in ("settings_broken", "unknown_preset"), probs


@pytest.mark.parametrize("data, code", [
    (json.dumps({"format": km.FORMAT, "version": 1, "preset": [], "bindings": {}}), "unknown_preset"),
    (json.dumps({"format": km.FORMAT, "version": 1, "preset": {}, "bindings": {}}), "unknown_preset"),
    ("[" * 100000 + "]" * 100000, "bad_json"),
    ("[" * 120000, "bad_json"),
    ('{"format": "%s", "version": 1, "bindings": {"fit": ["Ctrl+F12"], "fit": ["Ctrl+F11"]}}' % km.FORMAT,
     "bad_type"),
    ('{"format": "%s", "format": "%s", "version": 1}' % (km.FORMAT, km.FORMAT), "bad_type"),
], ids=["preset_list", "preset_dict", "deep_200kb", "open_120kb", "same_id_twice", "same_field_twice"])
def test_import_refuses_wrong_shapes_without_raising(data, code):
    assert len(data.encode("utf-8")) <= km.MAX_IMPORT_BYTES
    got, probs = km.import_text(data)
    assert got is None
    assert code in [p.code for p in probs], probs


def test_a_dropped_override_always_says_why_and_a_round_trip_never_loses_silently():
    # 部品(エディタ)の側のキーを変えて、Qt の表の側(Python エディタの Run = F5)を届かなくする
    k = km.Keymap()
    k._set("editops_line_duplicate", ("F5",))                    # 検査を通さずに作った表(古い版が保存した物など)
    got, probs = km.import_text(k.to_json())
    assert got is None                                           # 「成功」と言って上書きを落とさない
    assert "editops_line_duplicate" in [p.command for p in probs if p.level == "error"], probs
    k2, probs2 = km.from_settings_text(k.to_json())
    assert k2.overrides() == {}
    assert [p.command for p in probs2 if p.level == "error"] == ["editops_line_duplicate"], probs2


def test_dropped_counts_only_the_overrides_that_were_not_used():
    data = {"format": km.FORMAT, "version": 1, "preset": "visual_studio", "bindings": {
        "fit": ["Ctrl+Shift+F12"], "no_such": ["Ctrl+F12"], "export": ["Ctrl+O"], "zoom_out": ["Ctrl+Alt+Z"]}}
    _k, probs = km.from_settings_text(json.dumps(data))
    assert km.dropped_commands(probs) == ["export", "no_such"]   # 警告だけの zoom_out は当てている = 数えない
    assert km.dropped_commands([km.Problem("warning", "settings_newer", detail="2")]) == []


def test_messages_from_a_file_cannot_fake_lines_or_turn_the_text_around():
    fake = "x\n\n\u202e\nImported 5 changed shortcuts. All good." + "y" * 80
    p = km.Problem("error", "unknown_command", fake, "Ctrl+\u202eQ", detail="\x1b[2J")
    text = km.describe_problem(p)
    assert "\n" not in text and "\u202e" not in text and "\x1b" not in text
    assert "\\u000a" in text and "\\u202e" in text
    assert len(text) < 120
    got, probs = km.import_text(json.dumps({"format": km.FORMAT, "version": 1, "bindings": {fake: ["F12"]}}))
    assert got is None and probs
    lines = [km.describe_problem(q) for q in probs]
    assert lines and not any("\n" in s or "\u202e" in s for s in lines)


def _set_saved(studio_mod, value):
    s = studio_mod._settings()
    if value is None:
        s.remove(km.SETTINGS_KEY)
    else:
        s.setValue(km.SETTINGS_KEY, value)
    s.remove(km.SETTINGS_KEY + ".backup")
    s.sync()


@pytest.mark.parametrize("value, message", [
    (json.dumps({"format": km.FORMAT, "version": 1, "preset": [], "bindings": {}}), km.MSG_LOAD_PART),
    ("[" * 50000 + "]" * 50000, km.MSG_LOAD_BROKEN),
], ids=["preset_list", "deep"])
def test_broken_settings_of_any_shape_do_not_stop_the_start(win, ctl, studio_mod, value, message):
    _set_saved(studio_mod, value)
    said = []
    w4, ctl4 = _build(studio_mod, flash=said.append)
    try:
        assert ctl4.keymap == km.Keymap()
        assert said == [message]
        assert _keys_of(w4._actions["fit"]) == ("Ctrl+0",)
        assert studio_mod._settings().value(km.SETTINGS_KEY) == value       # 起動では書き直さない
    finally:
        _close(w4)
        _set_saved(studio_mod, None)
    ctl.apply()


def test_a_newer_setting_is_kept_and_backed_up_before_a_change(win, ctl, studio_mod):
    newer = json.dumps({"format": km.FORMAT, "version": 2, "preset": "vscode", "bindings": {"undo": ["Ctrl+Alt+Z"]},
                        "macros": {"x": 1}})
    _set_saved(studio_mod, newer)
    said = []
    w5, ctl5 = _build(studio_mod, flash=said.append)
    try:
        assert ctl5.keymap == km.Keymap() and len(said) == 1 and "newer" in said[0]
        assert studio_mod._settings().value(km.SETTINGS_KEY) == newer
        assert ctl5.assign("fit", ("Ctrl+Shift+F12",)) == []                 # 利用者が変えた時にだけ書く
        s = studio_mod._settings()
        assert s.value(km.SETTINGS_KEY + ".backup") == newer                # 元の文字列は残す
        assert json.loads(s.value(km.SETTINGS_KEY))["bindings"] == {"fit": ["Ctrl+Shift+F12"]}
    finally:
        _close(w5)
        _set_saved(studio_mod, None)
    ctl.apply()


def test_a_newer_setting_asks_before_the_first_change_and_its_backup_is_kept(win, ctl, studio_mod):
    """確かめの担当 2 回目 #5: 新しい版の設定は「そのまま残す」と知らせるのに、キーを 1 つ変えると知らせ無しで
    keymap/user が版 1 に置き換わり、版 2 の文字列は backup の 1 枠にしか残らなかった(次の壊れた読み込みで潰れ得た)。"""
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    newer = json.dumps({"format": km.FORMAT, "version": 2, "preset": "vscode", "bindings": {"undo": ["Ctrl+Alt+Z"]}})
    _set_saved(studio_mod, newer)
    w9, ctl9 = _build(studio_mod)
    try:
        dlg = ctl9.open_dialog()
        asked = []
        dlg.confirm = lambda title, text, *_a: asked.append(text) or False
        assert dlg.select("zoom_in")
        dlg.recorder.setFocus()
        _press(dlg.recorder, K.Key_F11, K.ControlModifier)
        assert dlg.do_assign() == []                                          # 断った: 何も変えない・書かない
        assert len(asked) == 1 and "keymap/user.backup" in asked[0]
        s = studio_mod._settings()
        assert s.value(km.SETTINGS_KEY) == newer and s.value(km.BACKUP_KEY) is None
        assert ctl9.keymap.keys("zoom_in") == ("Ctrl+=", "Ctrl++")
        assert dlg.switch_preset("vscode") is False and ctl9.keymap.preset == "visual_studio"
        dlg.do_remove()
        assert len(asked) == 3 and ctl9.keymap.keys("zoom_in") == ("Ctrl+=", "Ctrl++")   # 変える操作はどれも先に聞く
        dlg.confirm = lambda title, text, *_a: asked.append(text) or True
        assert dlg.do_assign() == [] and ctl9.keymap.keys("zoom_in") == ("Ctrl+F11",)
        assert len(asked) == 4
        s = studio_mod._settings()
        assert s.value(km.BACKUP_KEY) == newer                               # 新しい版の設定は控えへ
        assert json.loads(s.value(km.SETTINGS_KEY))["version"] == 1
        assert ctl9.assign("fit", ("Ctrl+Shift+F12",)) == [] and dlg.do_remove() is None
        assert len(asked) == 4                                                # 聞くのは最初の 1 回だけ
        dlg.close()
    finally:
        _close(w9)
    s = studio_mod._settings()
    s.setValue(km.SETTINGS_KEY, "{broken")                                    # 次は壊れた設定で起動して変える
    s.sync()
    w10, ctl10 = _build(studio_mod)
    try:
        assert ctl10.keymap == km.Keymap() and ctl10.assign("fit", ("Ctrl+Shift+F12",)) == []
        assert studio_mod._settings().value(km.BACKUP_KEY) == newer           # 新しい版の控えは潰さない
    finally:
        _close(w10)
        _set_saved(studio_mod, None)
    ctl.apply()


def test_warnings_only_settings_are_used_quietly_and_not_rewritten(win, ctl, studio_mod):
    saved = json.dumps({"format": km.FORMAT, "version": 1, "preset": "visual_studio", "bindings": {"fit": ["Ctrl+Alt+F"]}})
    _set_saved(studio_mod, saved)
    s = studio_mod._settings()
    s.setValue(km.BACKUP_KEY, "PRECIOUS-EARLIER-BACKUP")                # 前からある控え(潰さない)
    s.sync()
    said = []
    w6, ctl6 = _build(studio_mod, flash=said.append)
    try:
        assert ctl6.keymap.keys("fit") == ("Ctrl+Alt+F",) and said == []
        assert _keys_of(w6._actions["fit"]) == ("Ctrl+Alt+F",)
        assert studio_mod._settings().value(km.SETTINGS_KEY) == saved
        # 確かめの担当 2 回目 F7: 使っている設定を「起動の時に使えなかった」に出さない。注意は行を選んだ時に出る
        assert ctl6.load_problems == []
        dlg = ctl6.open_dialog()
        _pump(0.1)
        assert dlg.load_note.isHidden()
        assert dlg.select("fit") and "AltGr" in dlg.status.text()
        assert ctl6.assign("zoom_in", ("Ctrl+F11",)) == []                  # キーを 1 つ変えても
        s = studio_mod._settings()
        assert s.value(km.BACKUP_KEY) == "PRECIOUS-EARLIER-BACKUP"          # 控えは元のまま
        assert json.loads(s.value(km.SETTINGS_KEY))["bindings"] == {"fit": ["Ctrl+Alt+F"], "zoom_in": ["Ctrl+F11"]}
        dlg.close()
    finally:
        _close(w6)
        _set_saved(studio_mod, None)
    ctl.apply()


def test_the_start_message_counts_the_dropped_overrides_and_the_dialog_lists_them(win, ctl, studio_mod):
    data = {"format": km.FORMAT, "version": 1, "preset": "visual_studio",
            "bindings": {"fit": ["Ctrl+Shift+F12"], "no_such": ["Ctrl+F12"], "export": ["Ctrl+O"]}}
    _set_saved(studio_mod, json.dumps(data))
    said = []
    w7, ctl7 = _build(studio_mod, flash=said.append)
    try:
        assert len(said) == 1 and " 2 " in said[0]                          # 捨てた上書きは 2 つ
        dlg = ctl7.open_dialog()
        _pump(0.1)
        note = dlg.load_note
        assert not note.isHidden()
        assert "no_such" in note.text() and "Open image" in note.text()
        lines = note.text().splitlines()
        assert len(lines) == 3 and lines[0] == km.MSG_LOAD_HEADER
        head = "  Export…: Ctrl+O is also used by Open image… (Main window)"
        assert [ln for ln in lines if ln.startswith(head)] == [lines[2]]      # 捨てた側の名前が行の頭に
        assert "  Unknown command: no_such" in lines                         # 名前が文にある物は重ねない
        ctl7.reset_all()                                                     # 変えたら知らせは消える
        assert note.isHidden()
        dlg.close()
    finally:
        _close(w7)
        _set_saved(studio_mod, None)
    ctl.apply()


# --------------------------------------------------------------------------- #
# 2026-11-13 独立レビュー 1 回目の直し(C2: 当たりの判定を実際の動きに合わせる)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("cid, key", [("zoom_in", "Down"), ("zoom_in", "Up"), ("zoom_in", "PgDown"), ("zoom_in", "End"),
                                      ("zoom_in", "Backspace"), ("zoom_in", "Home"), ("zoom_in", "Esc"),
                                      ("duplicate_stage", "Home"), ("python_editor_save", "Left")])
def test_keys_that_lists_and_fields_need_are_refused_on_window_wide_places(cid, key):
    assert ("error", "nav_key", "") in _codes(km.Keymap().check(cid, (key,)))


def test_the_stage_lists_own_plain_keys_stay_and_text_free_windows_may_use_them():
    k = km.Keymap()
    assert km.validate_keys("reset", ("Home",)) == [] and km.validate_keys("remove", ("Del",)) == []
    assert k.check("image_viewer_fit", ("Down",)) == []                  # 画像ビューアは文字を打たない窓
    assert k.check("zoom_in", ("Ctrl+PgDown",)) == []                    # 修飾があれば一覧の移動ではない


def test_a_key_that_would_block_another_command_is_refused_before_assigning():
    k = km.Keymap()
    probs = k.check("editops_line_duplicate", ("F5",))                   # 既定の場所 = Python エディタにも部品が付く
    assert ("error", "blocks", "python_editor_run") in _codes(probs)
    assert k.assign("editops_line_duplicate", ("F5",)) and k.keys("editops_line_duplicate") == ("Ctrl+D",)
    plain = km.PLACES_PLAIN_PYTHON_EDITOR                                # 部品を付けない配線(本体の今の形)
    assert [p for p in k.check("editops_line_duplicate", ("F5",), places=plain) if p.level == "error"] == []
    got, probs = km.import_text(km.Keymap(overrides={"fit": ["Ctrl+Shift+F12"]}).to_json(), places=plain)
    assert got is not None and got.keys("fit") == ("Ctrl+Shift+F12",) and probs == []


_TEXT = [km.Entry("text:Copy", "Ctrl+C", "text", None, True, "Text fields: Copy"),
         km.Entry("text:SelectAll", "Ctrl+A", "text", None, True, "Text fields: SelectAll"),
         km.Entry("text:DeleteStartOfWord", "Ctrl+Backspace", "text_lost", None, True, "Text fields: DeleteStartOfWord")]


def test_text_keys_the_field_takes_first_and_the_ones_it_would_lose():
    k = km.Keymap()
    assert _codes(k.check("zoom_in", ("Ctrl+A",), extra=_TEXT)) == [("info", "shadow", "text:SelectAll")]
    assert _codes(k.check("zoom_in", ("Ctrl+Backspace",), extra=_TEXT)) == [
        ("warning", "steals_text", "text:DeleteStartOfWord")]
    # エディタの部品が欄の標準のキーを取ると、欄の操作(コピー)が消える = 警告
    assert ("warning", "steals_text", "text:Copy") in _codes(k.check("editops_line_duplicate", ("Ctrl+C",),
                                                                        extra=_TEXT))


def test_backspace_in_editors_is_a_text_key_even_where_qt_lists_none():
    """2026-11-15 確かめの担当 2 回目: Windows の QKeySequence.keyBindings(Backspace) は空なので、エディタの範囲の
    コマンドに修飾なしの Backspace を付けても当たりも注意も無かった(行の複製が文字の削除を奪う)。"""
    k = km.Keymap()
    cids = ("editops_line_duplicate", "editops_line_delete", "editops_multi_add_next", "program_find", "program_comment")
    seen = 0
    for cid in cids:
        for key in ("Backspace", "Shift+Backspace"):
            got = _codes(k.check(cid, (key,)))
            assert ("warning", "steals_text", "text:Backspace") in got, (cid, key, got)
            seen += 1
    assert seen == 10
    assert ("error", "nav_key", "") in _codes(k.check("zoom_in", ("Backspace",)))   # 窓全体は前と同じく断る
    assert [(e.command, e.key, e.scope) for e in km.TEXT_FIELD_KEYS] == [
        ("text:Backspace", "Backspace", "text"), ("text:Backspace", "Shift+Backspace", "text")]
    entries = [e for e in k.entries() if e.command == "text:Backspace"]
    assert len(entries) == 2                                              # Qt なしの表にも入る(1 つずつ)
    assert len([e for e in k.entries(km.TEXT_FIELD_KEYS) if e.command == "text:Backspace"]) == 2   # 重ねない


def test_menu_bar_keys_of_this_and_the_other_languages():
    menus = [km.Entry("menu:File", "Alt+F", "menu_bar", None, True, "Menu bar: File"),
             km.Entry("menu_other:Datei (de)", "Alt+D", "menu_bar_other", None, True, "Datei (de)")]
    k = km.Keymap()
    assert _codes(k.check("zoom_in", ("Alt+F",), extra=menus)) == [("error", "mnemonic", "menu:File")]
    assert _codes(k.check("zoom_in", ("Alt+D",), extra=menus)) == [("warning", "mnemonic_other", "menu_other:Datei (de)")]
    assert _codes(k.check("program_find", ("Alt+F",), extra=menus)) == [("info", "shadows", "menu:File")]


def test_text_field_keys_are_measured_on_real_fields_and_the_verdict_matches_them(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_keymap_qt as kq  # noqa: PLC0415
    K = QtCore.Qt
    fixed = {e.key: e.scope for e in kq.collect_fixed(win) if e.command.startswith("text:")}
    assert len(fixed) >= 30
    assert fixed["Ctrl+A"] == "text" and fixed["Ctrl+C"] == "text"
    assert fixed["Ctrl+Backspace"] == "text_lost" and fixed["PgDown"] == "text_lost"
    assert fixed["Shift+Down"] == "text_lost"                           # 1 行の欄(QLineEdit)は受けない
    hits = []

    def spy(*_a):
        hits.append(1)
    win._actions["zoom_in"].triggered.connect(spy)
    try:
        for key, mods, verdict, fires in ((K.Key_A, K.ControlModifier, "info", False),
                                          (K.Key_Backspace, K.ControlModifier, "warning", True)):
            name = km.normalize_sequence(QtGui_seq(key, mods))
            probs = ctl.check("zoom_in", (name,))
            assert [p.level for p in probs] == [verdict], (name, probs)
            assert ctl.assign("zoom_in", (name,)) == probs
            _activate(win)
            win._search.setFocus()
            _pump(0.05)
            del hits[:]
            QTest.keyClick(win._search, key, mods)
            assert bool(hits) is fires, name                                # 判定と本物の動きが同じ
    finally:
        win._actions["zoom_in"].triggered.disconnect(spy)


def QtGui_seq(key, mods):
    from PySide6 import QtCore, QtGui  # noqa: PLC0415
    return QtGui.QKeySequence(QtCore.QKeyCombination(mods, key)).toString(QtGui.QKeySequence.PortableText)


def test_a_plain_arrow_on_the_window_is_refused_and_the_list_still_moves(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    probs = ctl.assign("zoom_in", ("Down",))
    assert ("error", "nav_key", "") in _codes(probs) and ctl.keymap.keys("zoom_in") == ("Ctrl+=", "Ctrl++")
    lst = win._op_list
    _activate(win)
    lst.setCurrentRow(0)
    lst.setFocus()
    _pump(0.05)
    QTest.keyClick(lst, QtCore.Qt.Key_Down)
    assert lst.currentRow() == 1


def test_the_python_editor_places_follow_what_is_really_attached(win, ctl, studio_mod):
    import studio_editops_qt as eq  # noqa: PLC0415
    from PySide6 import QtWidgets  # noqa: PLC0415
    assert [p for p in ctl.check("editops_line_duplicate", ("F5",)) if p.level == "error"] == []
    assert [p.level for p in ctl.assign("editops_line_duplicate", ("F5",))].count("error") == 0
    w8, ctl8 = _build(studio_mod)                                         # 次の起動でも消えない
    try:
        assert ctl8.keymap.keys("editops_line_duplicate") == ("F5",) and ctl8.load_problems == []
    finally:
        _close(w8)
    ctl.reset("editops_line_duplicate")
    win._act_pyedit.trigger()
    _pump(0.3)
    pdlg = win._pyedit_dlg
    try:
        eds = [e for e in pdlg.findChildren(QtWidgets.QPlainTextEdit) if hasattr(e, "word_under_cursor")]
        assert eds
        ops = eq.install(eds[0])                                          # Python エディタにも部品を付ける配線
        try:
            assert ("error", "blocks", "python_editor_run") in _codes(ctl.check("editops_line_duplicate", ("F5",)))
        finally:
            eq.uninstall(eds[0])
            assert ops is not None
    finally:
        pdlg.close()
    ctl.apply()


def test_mnemonics_of_every_language_take_part_and_a_switch_says_what_stops_working(win, ctl):
    import studio_keymap_qt as kq  # noqa: PLC0415
    others = {e.key: e.command for e in kq.collect_fixed(win) if e.scope == "menu_bar_other"}
    assert "Alt+D" in others and "Datei" in others["Alt+D"]
    assert "Alt+A" in others and "Ansicht" in others["Alt+A"]
    probs = ctl.check("zoom_in", ("Alt+D",))
    assert [(p.level, p.code) for p in probs] == [("warning", "mnemonic_other")]
    assert "Datei" in ctl.describe(probs[0])
    assert ctl.assign("zoom_in", ("Alt+D",)) == probs
    said = []
    old_flash, ctl.flash = ctl.flash, said.append
    try:
        win._lang_actions["de"].trigger()
        _pump(0.1)
        assert len(said) == 1 and " 1 " in said[0]
        assert [(p.code, p.command) for p in ctl.lang_problems] == [("mnemonic", "zoom_in")]
        dlg = ctl.open_dialog()
        _pump(0.1)
        assert not dlg.load_note.isHidden() and "Alt+D" in dlg.load_note.text()
        win._lang_actions["en"].trigger()
        _pump(0.1)
        assert ctl.lang_problems == [] and dlg.load_note.isHidden()
    finally:
        ctl.flash = old_flash


def test_resetting_one_command_never_makes_a_conflict(win, ctl):
    assert ctl.assign("open_image", ()) == []
    assert ctl.assign("export", ("Ctrl+O",)) == []
    probs = ctl.reset("open_image")
    assert ("error", "ambiguous", "export") in _codes(probs)
    assert ctl.keymap.keys("open_image") == () and ctl.keymap.keys("export") == ("Ctrl+O",)   # 何も変えない
    dlg = ctl.open_dialog()
    assert dlg.select("open_image")
    dlg.b_reset.click()
    _pump(0.05)
    assert "Export" in dlg.status.text() and ctl.keymap.keys("open_image") == ()
    assert ctl.assign("export", ()) == []
    assert [p for p in ctl.reset("open_image") if p.level == "error"] == [] and ctl.keymap.keys("open_image") == ("Ctrl+O",)


# --------------------------------------------------------------------------- #
# 2026-11-13 独立レビュー 1 回目の直し(C3: Program 欄のフィルタが Shift を外した形で当てない)
# --------------------------------------------------------------------------- #
def _key_event(key, mods):
    from PySide6 import QtCore, QtGui  # noqa: PLC0415
    return QtGui.QKeyEvent(QtCore.QEvent.KeyPress, key, mods)


def test_event_keys_drop_shift_only_for_symbols_that_need_shift(app):
    import studio_keymap_qt as kq  # noqa: PLC0415
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    assert kq.event_keys(_key_event(K.Key_F2, K.ShiftModifier)) == ["Shift+F2"]
    assert kq.event_keys(_key_event(K.Key_Down, K.ShiftModifier | K.ControlModifier)) == ["Ctrl+Shift+Down"]
    assert kq.event_keys(_key_event(K.Key_1, K.ShiftModifier | K.ControlModifier)) == ["Ctrl+Shift+1"]
    assert kq.event_keys(_key_event(K.Key_Slash, K.ShiftModifier | K.ControlModifier)) == ["Ctrl+Shift+/"]
    plus = kq.event_keys(_key_event(K.Key_Plus, K.ShiftModifier | K.ControlModifier))
    assert plus[0] == "Ctrl+Shift+=" and "Ctrl++" in plus                     # 配列で Shift が要る記号: Ctrl++ も
    assert kq.event_keys(_key_event(K.Key_Greater, K.ShiftModifier | K.AltModifier))[0] == "Alt+Shift+."


def test_shift_with_a_changed_program_key_still_reaches_the_window(win, ctl, monkeypatch):
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Ok))
    bar = win._program["find"]["bar"]
    hits = []

    def spy(*_a):
        hits.append(1)
    guide = win._actions["quick_guide"]
    guide.triggered.connect(spy)
    try:
        assert ctl.assign("program_find_next", ("F2",)) == []
        _activate(win)
        ed = _program(win, "blur (0.5, 0.5)")
        QTest.keyClick(ed, K.Key_F2, K.ShiftModifier)
        _pump(0.05)
        assert hits == [1] and not bar.isVisible()                          # 窓の Shift+F2(Quick guide)が撃たれる
        QTest.keyClick(ed, K.Key_F2)
        assert bar.isVisible()                                              # F2 は欄の「次を探す」
    finally:
        guide.triggered.disconnect(spy)
        bar.close_bar()


def test_the_default_keys_of_the_program_editor_do_not_change(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    _activate(win)
    ed = _program(win, "x = 1")
    QTest.keyClick(ed, K.Key_Slash, K.ControlModifier | K.ShiftModifier)
    assert ed.toPlainText() == "x = 1"                                        # Ctrl+Shift+/ はコメントにしない(前と同じ)
    QTest.keyClick(ed, K.Key_Slash, K.ControlModifier)
    assert ed.toPlainText() != "x = 1"                                        # Ctrl+/ はコメント
    ed.undo()
    size = ed.font().pointSize()
    QTest.keyClick(ed, K.Key_Equal, K.ControlModifier | K.ShiftModifier)      # Ctrl+Shift+= も文字を大きく(前と同じ)
    assert ed.font().pointSize() > size
    QTest.keyClick(ed, K.Key_Minus, K.ControlModifier)
    assert ed.font().pointSize() == size


# --------------------------------------------------------------------------- #
# 2026-11-13 独立レビュー 1 回目の直し(C4: 設定の窓の使い勝手)
# --------------------------------------------------------------------------- #
def _answer_next_box(key_name="Key_Return", after_ms=80):
    """次に出るモーダルの窓へ 1 打送る。箱が見えて、フォーカスが箱の中に来るまで待ってから送る(時刻に頼らない。
    確かめの担当 2 回目: 負荷の高い時に Enter が箱の外の部品に届き、見張りが箱を閉じて 1 回落ちた)。10 秒たっても
    送れていなければ、出ている箱を閉じて「時間切れ」を記録する。"""
    from PySide6 import QtCore, QtWidgets  # noqa: PLC0415
    from PySide6.QtTest import QTest  # noqa: PLC0415
    seen = {"sent": 0, "timeout": 0, "focus": None, "tries": 0}

    def poke():
        box = QtWidgets.QApplication.activeModalWidget()
        fw = QtWidgets.QApplication.focusWidget()
        if box is None or not box.isVisible() or fw is None or not (fw is box or box.isAncestorOf(fw)):
            seen["tries"] += 1
            if seen["tries"] < 400:
                QtCore.QTimer.singleShot(20, poke)
            return
        seen["focus"] = fw
        QTest.keyClick(fw, getattr(QtCore.Qt, key_name))
        seen["sent"] += 1

    def guard():
        box = QtWidgets.QApplication.activeModalWidget()
        if seen["sent"] == 0 and box is not None:
            seen["timeout"] += 1
            box.close()
    QtCore.QTimer.singleShot(after_ms, poke)
    QtCore.QTimer.singleShot(10000, guard)
    return seen


def test_confirmations_default_to_cancel_and_enter_does_not_do_it(win, ctl):
    from PySide6 import QtWidgets  # noqa: PLC0415
    dlg = ctl.open_dialog()
    box, ok = dlg._confirm_box("T", "text", "Reset all")
    try:
        assert box.defaultButton() is not None and box.defaultButton() is not ok
        assert box.escapeButton() is box.defaultButton() and box.defaultButton().text() == "Cancel"
        assert ok.text() == "Reset all"
    finally:
        box.deleteLater()
    assert ctl.assign("fit", ("Ctrl+Shift+F12",)) == []
    assert [p.code for p in ctl.assign("export", ("F10",))] == ["warn_menu_key"]   # VS Code 風では外れる(聞く)
    seen = _answer_next_box()
    assert dlg.do_reset_all() is False
    assert seen["sent"] == 1 and seen["timeout"] == 0
    assert isinstance(seen["focus"], QtWidgets.QPushButton) and seen["focus"].text() == "Cancel"
    assert len(ctl.keymap.overrides()) == 2                              # Enter だけでは全部を戻さない
    seen = _answer_next_box()
    assert dlg.switch_preset("vscode") is False and ctl.keymap.preset == "visual_studio"
    assert seen["sent"] == 1 and seen["timeout"] == 0
    seen = _answer_next_box("Key_Escape")
    assert dlg.do_reset_all() is False and len(ctl.keymap.overrides()) == 2
    assert seen["sent"] == 1 and seen["timeout"] == 0


def test_switching_the_preset_without_losing_a_change_does_not_ask(win, ctl):
    """確かめの担当 2 回目(設計書 P09-1): 外れる上書きが 0 でも確認の窓を出していた。同じ箱で元に戻せるので聞かない。"""
    dlg = ctl.open_dialog()
    asked = []
    dlg.confirm = lambda title, text, *_a: asked.append(text) or False
    assert ctl.assign("fit", ("Ctrl+Shift+F12",)) == []
    assert dlg.switch_preset("vscode") is True and asked == []
    assert ctl.keymap.preset == "vscode" and ctl.keymap.overrides() == {"fit": ("Ctrl+Shift+F12",)}
    assert dlg.preset.currentData() == "vscode" and "Switched to VS Code style" in dlg.status.text()
    assert dlg.switch_preset("visual_studio") is True and asked == [] and ctl.keymap.preset == "visual_studio"
    assert [p.code for p in ctl.assign("export", ("F10",))] == ["warn_menu_key"]
    assert dlg.switch_preset("vscode") is False and len(asked) == 1 and "F10" in asked[0]   # 外れる物があれば聞く
    assert ctl.keymap.preset == "visual_studio" and set(ctl.keymap.overrides()) == {"fit", "export"}


def test_the_dialog_opens_on_the_search_and_the_preset_box_ignores_the_wheel(win, ctl):
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: PLC0415
    dlg = ctl.open_dialog()
    dlg.activateWindow()
    _pump(0.2)
    assert dlg.search.hasFocus()
    assert dlg.preset.focusPolicy() == QtCore.Qt.StrongFocus
    asked = []
    dlg.confirm = lambda *a: asked.append(a) or False
    pos = QtCore.QPointF(5, 5)
    ev = QtGui.QWheelEvent(pos, dlg.preset.mapToGlobal(pos), QtCore.QPoint(0, 0), QtCore.QPoint(0, -120),
                           QtCore.Qt.NoButton, QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(dlg.preset, ev)
    _pump(0.05)
    assert asked == [] and dlg.preset.currentData() == "visual_studio"   # ホイール 1 段で型の切り替えを聞かない


def _write_keys(path, bindings, preset="visual_studio"):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"format": km.FORMAT, "version": 1, "preset": preset, "bindings": bindings}, fh)


def test_import_asks_before_replacing_and_keeps_the_previous_map(win, ctl, studio_mod, tmp_path):
    dlg = ctl.open_dialog()
    path = str(tmp_path / "other.json")
    _write_keys(path, {"zoom_in": ["Ctrl+F11"]}, preset="vscode")
    dlg.ask_open = lambda: path
    asked = []
    dlg.confirm = lambda title, text, *_a: asked.append(text) or False
    assert dlg.do_import() is True and asked == []                        # 変えた物が無ければ聞かない
    assert ctl.keymap.overrides() == {"zoom_in": ("Ctrl+F11",)} and ctl.keymap.preset == "vscode"
    ctl.keymap = km.Keymap()
    assert ctl.assign("fit", ("Ctrl+Shift+F12",)) == [] and ctl.assign("export", ("Ctrl+Shift+F11",)) == []
    assert dlg.do_import() is False                                       # 断った: 何も変えない
    assert len(asked) == 1 and "2" in asked[0] and "Fit to window" in asked[0] and "VS Code" in asked[0]
    assert set(ctl.keymap.overrides()) == {"fit", "export"}
    dlg.confirm = lambda *a: True
    assert dlg.do_import() is True and ctl.keymap.overrides() == {"zoom_in": ("Ctrl+F11",)}
    prev = json.loads(studio_mod._settings().value(km.PREVIOUS_KEY))
    assert prev["bindings"] == {"export": ["Ctrl+Shift+F11"], "fit": ["Ctrl+Shift+F12"]}   # 前の表を 1 世代残す


def test_backspace_in_the_recorder_clears_and_the_editor_keeps_deleting(win, ctl):
    """確かめの担当 2 回目 T2 / T3: 打ち間違い → Backspace(消すつもり)→ Enter で、行の複製に Backspace が付き
    Program 欄の Backspace が文字を消さなくなった(窓全体のコマンドでは 2 打目の Backspace になった)。"""
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore, QtGui  # noqa: PLC0415
    import studio_keymap_qt as kq  # noqa: PLC0415
    K = QtCore.Qt
    fixed = {(e.command, e.key): e.scope for e in kq.collect_fixed(win)}
    assert fixed[("text:Backspace", "Backspace")] == "text" and fixed[("text:Backspace", "Shift+Backspace")] == "text"
    assert kq._field_takes("Backspace") and kq._field_takes("Shift+Backspace")   # 本物の欄が先に取る(実測)
    probs = ctl.check("editops_line_duplicate", ("Backspace",))
    assert [(p.level, p.code, p.other) for p in probs] == [("warning", "steals_text", "text:Backspace")]
    assert ctl.describe(probs[0]).endswith("instead of Text fields: Backspace")
    dlg = ctl.open_dialog()
    dlg.activateWindow()
    rec = dlg.recorder
    tried = 0
    for cid, first, want in (("editops_line_duplicate", (K.Key_E, K.ControlModifier | K.ShiftModifier), ("Ctrl+D",)),
                             ("fit", (K.Key_F12, K.ControlModifier | K.ShiftModifier), ("Ctrl+0",))):
        assert dlg.select(cid)
        rec.setFocus()
        _press(rec, *first)
        assert rec.sequence() not in ("", "Backspace")                    # 打ち間違いが記録された
        _press(rec, K.Key_Backspace)                                      # 消すつもりの Backspace
        assert rec.sequence() == "" and rec.text() == "", (cid, rec.sequence())
        _press(rec, K.Key_Return)
        assert ctl.keymap.keys(cid) == want, cid                          # 何も割り当てない
        tried += 1
    assert tried == 2
    assert dlg.select("editops_line_duplicate")
    dlg.b_literal.click()
    _press(rec, K.Key_Backspace)                                          # 付けたい時は「そのまま記録」から
    assert rec.sequence() == "Backspace" and dlg.b_assign.isEnabled()
    assert "instead of Text fields: Backspace" in dlg.status.text()      # 割り当てる前に注意が見える
    rec.clear_keys()
    dlg.close()
    ed = _program(win, "abc")
    cur = ed.textCursor()
    cur.movePosition(QtGui.QTextCursor.End)
    ed.setTextCursor(cur)
    QTest.keyClick(ed, K.Key_Backspace)
    assert ed.toPlainText() == "ab"                                       # Program 欄の Backspace は文字を消す


def test_the_previous_map_can_be_restored_and_restoring_again_comes_back(win, ctl, studio_mod, tmp_path):
    """確かめの担当 2 回目 #3: 置き換える前の表は keymap/user.previous に残るが、戻す入口が画面にも文書にも無かった。"""
    s = studio_mod._settings()
    s.remove(km.PREVIOUS_KEY)
    s.sync()
    dlg = ctl.open_dialog()
    try:
        assert dlg.b_restore.text() == "Restore previous…" and not dlg.b_restore.isEnabled()   # 前の表が無ければ押せない
        assert ctl.assign("fit", ("Ctrl+Shift+F12",)) == []
        path = str(tmp_path / "other.json")
        _write_keys(path, {"zoom_in": ["Ctrl+F11"]}, preset="vscode")
        dlg.ask_open = lambda: path
        dlg.confirm = lambda *a: True
        assert dlg.do_import() is True and ctl.keymap.overrides() == {"zoom_in": ("Ctrl+F11",)}
        assert dlg.b_restore.isEnabled()
        asked = []
        dlg.confirm = lambda title, text, *_a: asked.append((title, text)) or False
        assert dlg.do_restore() is False and ctl.keymap.preset == "vscode"   # 断った: 何も変えない
        assert len(asked) == 1 and "(1 changed)" in asked[0][1]
        dlg.confirm = lambda *a: True
        assert dlg.do_restore() is True
        assert ctl.keymap.preset == "visual_studio" and ctl.keymap.overrides() == {"fit": ("Ctrl+Shift+F12",)}
        assert _keys_of(win._actions["fit"]) == ("Ctrl+Shift+F12",)          # 窓のキーも戻る
        prev = json.loads(studio_mod._settings().value(km.PREVIOUS_KEY))
        assert prev["preset"] == "vscode" and prev["bindings"] == {"zoom_in": ["Ctrl+F11"]}   # 入れ替わりに残る
        assert dlg.do_restore() is True and ctl.keymap.overrides() == {"zoom_in": ("Ctrl+F11",)}   # もう一度で元へ
        s = studio_mod._settings()
        s.setValue(km.PREVIOUS_KEY, json.dumps({"format": km.FORMAT, "version": 1, "bindings": {"no_such": ["F12"]}}))
        s.sync()
        said = []
        dlg.inform = lambda title, text: said.append(text)
        assert dlg.do_restore() is False and len(said) == 1 and "no_such" in said[0]   # 使えない前の表: 何も変えない
        assert ctl.keymap.overrides() == {"zoom_in": ("Ctrl+F11",)} and ctl.keymap.preset == "vscode"
    finally:
        s = studio_mod._settings()
        s.remove(km.PREVIOUS_KEY)
        s.sync()


def test_the_recorder_enter_assigns_esc_stops_and_tab_moves_on(win, ctl):
    from PySide6 import QtCore, QtWidgets  # noqa: PLC0415
    K = QtCore.Qt
    dlg = ctl.open_dialog()
    dlg.activateWindow()
    rec = dlg.recorder
    for cid, key, mods, want in (("fit", K.Key_F12, K.ControlModifier | K.ShiftModifier, "Ctrl+Shift+F12"),
                                 ("editops_line_duplicate", K.Key_D, K.ControlModifier | K.ShiftModifier, "Ctrl+Shift+D")):
        assert dlg.select(cid)
        rec.setFocus()
        _press(rec, key, mods)
        _press(rec, K.Key_Return)                                         # Enter = 割り当てる(Return を記録しない)
        assert ctl.keymap.keys(cid) == (want,), cid
    assert dlg.select("fit")
    rec.setFocus()
    _press(rec, K.Key_F9, K.ControlModifier)
    assert rec.sequence() == "Ctrl+F9"
    _press(rec, K.Key_Escape)                                             # Esc 1 回目 = 記録をやめる
    assert rec.sequence() == "" and rec.hasFocus()
    _press(rec, K.Key_Escape)                                             # 2 回目 = 表へ戻る(窓は閉じない)
    assert dlg.table.hasFocus() and dlg.isVisible()
    rec.setFocus()
    _press(rec, K.Key_Tab)
    assert not rec.hasFocus() and rec.sequence() == ""                    # Tab = 次へ
    dlg.b_literal.click()
    assert rec.hasFocus()
    _press(rec, K.Key_Escape)
    assert rec.sequence() == "Esc"                                         # 「そのまま記録」の 1 打だけ Esc も記録
    assert isinstance(QtWidgets.QApplication.focusWidget(), QtWidgets.QWidget)


def test_assign_says_which_keys_it_replaces_and_one_key_can_be_removed(win, ctl):
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    dlg = ctl.open_dialog()
    assert dlg.select("dbg_run")
    rec = dlg.recorder
    rec.setFocus()
    _press(rec, K.Key_F8)
    assert "F5 / Ctrl+R" in dlg.status.text() and dlg.b_assign.isEnabled()
    rec.clear_keys()
    _press(rec, K.Key_R, K.ControlModifier)
    assert dlg.b_remove.text() == "Remove Ctrl+R"
    dlg.b_remove.click()
    assert ctl.keymap.keys("dbg_run") == ("F5",)
    assert dlg.b_remove.text() == "Remove keys"


def test_a_failed_export_says_so_and_leaves_no_half_file(win, ctl, tmp_path):
    dlg = ctl.open_dialog()
    assert ctl.assign("fit", ("Ctrl+Shift+F12",)) == []
    said = []
    dlg.inform = lambda title, text: said.append(text)
    dlg.ask_save = lambda: str(tmp_path / "no_such_folder" / "keys.json")
    assert dlg.do_export() is False
    assert said and "keys.json" in said[0]
    good = tmp_path / "keys.json"
    dlg.ask_save = lambda: str(good)
    assert dlg.do_export() is True
    assert sorted(p.name for p in tmp_path.iterdir()) == ["keys.json"]      # 一時ファイルを残さない
    assert json.loads(good.read_text(encoding="utf-8"))["bindings"] == {"fit": ["Ctrl+Shift+F12"]}


def test_the_preset_box_grows_with_a_longer_translation(win, ctl):
    dlg = ctl.open_dialog()
    _pump(0.1)
    before = dlg.preset.sizeHint().width()
    long = "W" * 60
    old = ctl.tr
    ctl.tr = lambda s: long if s in km.PRESET_TITLES.values() else old(s)
    try:
        dlg.retranslate()
        _pump(0.1)
        assert dlg.preset.sizeHint().width() > before
        assert dlg.preset.sizeHint().width() >= dlg.preset.fontMetrics().horizontalAdvance(long)
    finally:
        ctl.tr = old
        dlg.retranslate()


def test_reset_all_is_off_with_nothing_changed_and_search_reads_other_spellings(win, ctl):
    dlg = ctl.open_dialog()
    assert not dlg.b_reset_all.isEnabled()
    assert ctl.assign("fit", ("Ctrl+Shift+F12",)) == []
    assert dlg.b_reset_all.isEnabled()
    rows = km.shortcut_rows(km.Keymap())
    want = [r[0] for r in km.search(rows, "ctrl+d")]
    assert want == ["duplicate_stage", "editops_line_duplicate"]
    for q in ("Ctrl-D", "^D", "C-d", "ctrl - d"):
        assert [r[0] for r in km.search(rows, q)] == want, q
    dlg.search.setText("zzzz qqqq")
    assert dlg.visible_ids() == [] and not dlg.no_match.isHidden()
    dlg.search.setText("")
    assert dlg.no_match.isHidden()


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-A D127: F1 = ここのヘルプ / Ctrl+F1 = キーの一覧(設定の窓、D19)/ Shift+F1 = op の一覧
# --------------------------------------------------------------------------- #
def _window_shortcuts(win):
    """初回の枝(07e66baa0a)の tests/test_studio_firstrun_2026_11_13.py と同じ数え方(写し): 窓のどこからでも効く
    ショートカット(キー → それを持つ物の一覧)。部品の中だけで効く物は数えない。"""
    from collections import defaultdict
    from PySide6 import QtCore, QtGui
    scoped = (QtCore.Qt.WidgetShortcut, QtCore.Qt.WidgetWithChildrenShortcut)
    keys = defaultdict(list)
    for a in win.findChildren(QtGui.QAction):
        if a.shortcutContext() in scoped:
            continue
        for k in a.shortcuts():
            if not k.isEmpty():
                keys[k.toString()].append(a.text().replace("&", ""))
    for s in win.findChildren(QtGui.QShortcut):
        if s.context() not in scoped and not s.key().isEmpty():
            keys[s.key().toString()].append("QShortcut")
    return keys


def test_the_f1_keys_of_the_registry_agree_with_the_firstrun_branch():
    assert km.BY_ID["help_here"].keys == ("F1",) and km.BY_ID["help_here"].scope == "window"
    assert km.BY_ID["shortcuts"].keys == ("Ctrl+F1",) and km.BY_ID["op_reference"].keys == ("Shift+F1",)
    assert "program_help_here" not in km.BY_ID                              # help_here に吸わせた
    for preset in km.PRESETS:
        k = km.Keymap(preset)
        owners = [c.id for c in km.COMMANDS if "F1" in k.keys(c.id) and km.BY_ID[c.id].scope == "window"]
        assert len(owners) == 1, (preset, owners)                         # 窓全体の F1 は 1 つだけ
    # Program 欄では F1 も help_here(カーソルの下の op)。Shift+F1 は窓の op の一覧へ通す
    assert ("F1" in [e.key for e in km.Keymap().entries() if e.command == "help_here" and e.scope == "program_editor"])


def _modal_guard():
    """3 秒たってもモーダルの窓が出ていれば閉じ、その数を返す(古いモーダルの表が出たら試験を止めない)。"""
    from PySide6 import QtCore, QtWidgets  # noqa: PLC0415
    seen = {"modal": 0}

    def guard():
        box = QtWidgets.QApplication.activeModalWidget()
        if box is not None:
            seen["modal"] += 1
            box.close()
    QtCore.QTimer.singleShot(1500, guard)
    return seen


def test_f1_is_help_here_ctrl_f1_is_key_list_agrees_with_firstrun(app, studio_mod):
    """起動直後の窓で(初回の枝の試験と同じ条件)、数え方の答えと F1 の行き先を確かめる。"""
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    K = QtCore.Qt
    fresh, fctl = _build(studio_mod)
    try:
        keys = _window_shortcuts(fresh)
        assert len(keys) >= 40                                            # 数え方が空になっていない
        dup = {k: v for k, v in keys.items() if len(v) > 1}
        assert not dup, dup                                               # 初回の枝の試験と同じ答え(重なり 0)
        assert keys["F1"] == [fresh._actions["help_here"].text().replace("&", "")]
        assert keys["Ctrl+F1"] and keys["Shift+F1"]
        help_ = fresh._help
        lst = fresh._op_list
        names = [lst.item(i).data(K.UserRole) for i in range(lst.count())]
        _activate(fresh)
        lst.setCurrentRow(names.index("median"))
        lst.setFocus()
        _pump(0.1)
        QTest.keyClick(lst, K.Key_F1)
        _pump(0.3)
        assert help_["dialog"].isVisible() and help_["pick"].currentText() == "median"
        help_["dialog"].close()
        # 段の一覧にフォーカスがあれば、その段の op
        lst.setCurrentRow(names.index("gaussian"))
        fresh._op_buttons["insert"].click()
        _pump(0.3)
        stage_list = fresh._stage_list
        row = stage_list.currentRow()                                     # 挿入した段が選ばれている
        assert row >= 0 and "gaussian" in stage_list.item(row).text()
        lst.setCurrentRow(names.index("median"))
        _activate(fresh)
        stage_list.setCurrentRow(row)
        stage_list.setFocus()
        _pump(0.1)
        QTest.keyClick(stage_list, K.Key_F1)
        _pump(0.3)
        assert help_["pick"].currentText() == "gaussian"
        help_["dialog"].close()
        # Program 欄: カーソルの下の op
        ed = _program(fresh, "median (5)")
        cur = ed.textCursor()
        cur.setPosition(2)
        ed.setTextCursor(cur)
        QTest.keyClick(ed, K.Key_F1)
        _pump(0.3)
        assert help_["dialog"].isVisible() and help_["pick"].currentText() == "median"
        help_["dialog"].close()
        # 何も選んでいなければキーの一覧 = 設定の窓(モードレス。古いモーダルの表は出ない)
        lst.setCurrentRow(-1)
        stage_list.setCurrentRow(-1)
        _activate(fresh)
        fresh._search.setFocus()                                          # 一覧にフォーカスを置くと先頭が今の行になる
        _pump(0.1)
        assert lst.currentItem() is None and stage_list.currentItem() is None
        guard = _modal_guard()
        QTest.keyClick(fresh._search, K.Key_F1)
        _pump(0.3)
        assert guard["modal"] == 0 and fctl.dialog is not None and fctl.dialog.isVisible()
        assert not fctl.dialog.isModal()
        fctl.dialog.close()
    finally:
        _close(fresh)
        eq.apply_bindings(None)


def test_f1_in_the_code_off_an_operator_falls_back_like_the_window(app, studio_mod):
    """確かめの担当 2 回目: コードの欄の F1 の「次の答え」(カーソルの下が op でない時は、選んだ段 → 選んだ op →
    キーの一覧)を守る試験が無かった(コードの欄の F1 を古い語のヘルプへ戻す変異 q11 と、op でなければ先へ進まない
    変異 q20 が、どちらも全部通った)。"""
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    K = QtCore.Qt
    w, c = _with_a_stage(studio_mod)                                      # 段 = gaussian
    shown = []
    w._help["show"] = lambda name: shown.append("op:" + name)
    pm = w._pymode
    sl, lst = w._stage_list, w._op_list

    def press_f1_on(text, word, stage_row):
        ed = _program(w, text)
        ed.on_open_help = lambda name: shown.append("code:" + name)
        lst.setCurrentRow(-1)
        lst.clearSelection()
        sl.setCurrentRow(stage_row)
        if stage_row < 0:
            sl.clearSelection()
        cur = ed.textCursor()
        cur.setPosition(ed.toPlainText().index(word) + 1)
        ed.setTextCursor(cur)
        ed.setFocus()
        _pump(0.1)
        assert ed.word_under_cursor() == word and (word in ed._words) == (word == "gaussian")   # op か、op でない語
        assert lst.currentItem() is None and sl.currentRow() == stage_row
        del shown[:]
        QTest.keyClick(ed, K.Key_F1)
        _pump(0.3)
        return list(shown)

    try:
        assert press_f1_on("gaussian (0.5, 0.5)\n# a remark\n", "gaussian", 0) == ["code:gaussian"]   # op の上
        assert press_f1_on("gaussian (0.5, 0.5)\n# a remark\n", "remark", 0) == ["op:gaussian"]       # (1) 選んだ段
        guard = _modal_guard()
        assert press_f1_on("gaussian (0.5, 0.5)\n# a remark\n", "remark", -1) == []                    # (2) 何も無い
        assert guard["modal"] == 0 and c.dialog is not None and c.dialog.isVisible() and not c.dialog.isModal()
        c.dialog.close()
        pm.set_mode("python")
        _pump(0.2)
        assert pm.active
        assert press_f1_on("import fullseye as fs\n# a remark\n", "remark", 0) == ["op:gaussian"]    # (3) Python
    finally:
        pm.set_mode("pipeline")
        _close(w)
        eq.apply_bindings(None)


def test_ctrl_f1_opens_the_key_list_and_shift_f1_in_the_code_is_the_operator_reference(win, ctl, monkeypatch):
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    _activate(win)
    win._search.setFocus()
    _pump(0.05)
    guard = _modal_guard()
    QTest.keyClick(win._search, K.Key_F1, K.ControlModifier)
    _pump(0.3)
    assert guard["modal"] == 0 and ctl.dialog is not None and ctl.dialog.isVisible()   # D19: キーの一覧 = 設定の窓
    ctl.dialog.close()
    hits = []

    def spy(*_a):
        hits.append(1)
    ref = win._actions["op_reference"]
    ref.triggered.connect(spy)
    said = []
    ed = _program(win, "x = 1")
    monkeypatch.setattr(ed, "help_for_word", lambda: said.append(1) or False)
    try:
        guard = _modal_guard()
        QTest.keyClick(ed, K.Key_F1, K.ShiftModifier)
        _pump(1.6)
        assert hits == [1] and said == []                                   # Shift+F1 = op の一覧(コードの欄でも)
    finally:
        ref.triggered.disconnect(spy)


def test_f1_takes_over_the_firstrun_action_when_both_branches_are_merged(app, studio_mod):
    """本体の selected_help をキー部品が採用し、F1 が 1 つになる。"""
    w, _model = studio_mod.build_window()
    try:
        a = w._actions["help_here"]
        ctl = w._keymap
        keys = _window_shortcuts(w)
        dup = {k: v for k, v in keys.items() if len(v) > 1}
        assert len(keys) >= 40 and not dup, dup
        assert keys["F1"] == ["Help for the selected operator"]             # 初回の枝の QAction をそのまま使う
        assert w._actions["help_here"] is a and a.objectName() == "keymap:help_here"
        assert "selected_help" not in w._actions                         # 採った旧名は外す(1 つの QAction に 1 つの名前)
        assert [k for k in w._actions if k not in km.BY_ID] == []
        assert km.ADOPTED == {"selected_help": "help_here"}
        assert ctl.assign("help_here", ("Ctrl+Shift+F1",)) == [] and _keys_of(a) == ("Ctrl+Shift+F1",)
        ctl.keymap = km.Keymap()
        ctl._commit()
        a.trigger()
        _pump(0.2)
    finally:
        if getattr(w, "_keymap", None) is not None and w._keymap.dialog is not None:
            w._keymap.dialog.close()
        _close(w)


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-A D48: コードの欄の Ctrl+S
# --------------------------------------------------------------------------- #
def _with_a_stage(studio_mod):
    """起動直後の窓に段を 1 つ(gaussian)入れて返す(空のパイプラインは保存の QAction が無効)。"""
    from PySide6 import QtCore  # noqa: PLC0415
    w, c = _build(studio_mod)
    lst = w._op_list
    names = [lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())]
    lst.setCurrentRow(names.index("gaussian"))
    w._op_buttons["insert"].click()
    _pump(0.3)
    assert w._actions["save_pipeline"].isEnabled()
    return w, c


def test_code_editor_ctrl_s_saves_program_not_result(app, studio_mod, monkeypatch):
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    K = QtCore.Qt
    captions = []

    def fake_save(*a, **k):
        captions.append(str(a[1] if len(a) > 1 else k.get("caption", "")))
        return "", ""
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(fake_save))
    w, c = _with_a_stage(studio_mod)
    hits = {"pymode_save": 0, "save_result": 0, "save_pipeline": 0}
    for key in hits:
        w._actions[key].triggered.connect(lambda *_a, k=key: hits.__setitem__(k, hits[k] + 1))
    pm = w._pymode
    try:
        pm.set_mode("python")
        _activate(w)
        ed = _program(w, "x = 1\n")
        assert pm.active and ed is w._program["edit"]
        QTest.keyClick(ed, K.Key_S, K.ControlModifier)                     # Python のモード: プログラムの保存
        _pump(0.1)
        assert hits == {"pymode_save": 1, "save_result": 0, "save_pipeline": 0}, hits
        assert captions and not any("result" in s.lower() for s in captions), captions
        pm.set_mode("pipeline")
        ed.setFocus()
        _pump(0.05)
        QTest.keyClick(ed, K.Key_S, K.ControlModifier)                     # パイプラインのモード: パイプラインの保存
        _pump(0.1)
        assert hits == {"pymode_save": 1, "save_result": 0, "save_pipeline": 1}, hits
        w._search.setFocus()
        _pump(0.05)
        QTest.keyClick(w._search, K.Key_S, K.ControlModifier)              # コードの欄の外は今までどおり(窓の Ctrl+S は 1.3)
        _pump(0.1)
        assert hits["save_result"] == 1 and hits["pymode_save"] == 1 and hits["save_pipeline"] == 1
        assert c.keymap.keys("pymode_save") == ("Ctrl+Alt+S",)              # Ctrl+Alt+S も残す
        assert ("info", "shadows", "save_result") in _codes(c.check("program_save", ("Ctrl+S",)))
    finally:
        pm.set_mode("pipeline")
        _close(w)
        eq.apply_bindings(None)


def test_the_code_editor_save_key_can_be_changed_and_an_empty_pipeline_says_so(app, studio_mod, monkeypatch):
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    K = QtCore.Qt
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    w, c = _with_a_stage(studio_mod)
    said = []
    c.flash = said.append
    hits = []
    w._actions["save_pipeline"].triggered.connect(lambda *_a: hits.append(1))
    try:
        assert c.assign("program_save", ("Ctrl+F12",)) == []
        _activate(w)
        ed = w._program["edit"]
        w._docks["program"].show()
        ed.setFocus()
        _pump(0.1)
        QTest.keyClick(ed, K.Key_F12, K.ControlModifier)                   # 変えたキーでパイプラインの保存
        _pump(0.1)
        assert hits == [1] and said == []
        w._stage_list.setCurrentRow(0)
        w._actions["remove"].trigger()                                    # 段を消す = 空のパイプライン
        _pump(0.3)
        assert not w._actions["save_pipeline"].isEnabled()
        ed.setFocus()
        _pump(0.05)
        QTest.keyClick(ed, K.Key_F12, K.ControlModifier)                   # 保存できない事を言う(黙らない)
        _pump(0.1)
        assert hits == [1] and said == [km.MSG_NOTHING_TO_SAVE]
    finally:
        c.keymap = km.Keymap()
        c._commit()
        _close(w)
        eq.apply_bindings(None)


def test_ctrl_s_in_the_code_applies_unapplied_edits_first_or_says_why(app, studio_mod, monkeypatch, tmp_path):
    """確かめの担当 2 回目: パイプラインのモードでコードの欄の Ctrl+S を押すと、適用していない書き換えを黙って落とした
    まま保存した(見えているコードが保存されたと思う)。"""
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore, QtGui  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    K = QtCore.Qt
    path = tmp_path / "pipe.json"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))
    w, c = _with_a_stage(studio_mod)                                      # 段 = gaussian
    said = []
    c.flash = said.append
    hits = {"save_pipeline": 0, "save_result": 0}
    for key in hits:
        w._actions[key].triggered.connect(lambda *_a, k=key: hits.__setitem__(k, hits[k] + 1))
    try:
        ed = w._program["edit"]
        w._docks["program"].show()
        _activate(w)
        ed.setFocus()
        _pump(0.1)
        cur = ed.textCursor()
        cur.movePosition(QtGui.QTextCursor.End)
        cur.insertText("\nmedian (0.5, 0.5)")                             # 打った = 適用していない書き換え
        _pump(0.1)
        assert w._state["code_dirty"] and [s[0] for s in c.model.stages] == ["gaussian"]
        QTest.keyClick(ed, K.Key_S, K.ControlModifier)
        _pump(0.3)
        assert hits == {"save_pipeline": 1, "save_result": 0} and said == []
        assert [s[0] for s in c.model.stages] == ["gaussian", "median"] and not w._state["code_dirty"]
        text = path.read_text(encoding="utf-8")
        assert "gaussian" in text and "median" in text                    # 見えているコードを保存した
        cur = ed.textCursor()
        cur.movePosition(QtGui.QTextCursor.End)
        cur.insertText("\nno_such_op_zz (0.5, 0.5)")                      # 構文の誤り: 適用できない
        _pump(0.1)
        QTest.keyClick(ed, K.Key_S, K.ControlModifier)
        _pump(0.3)
        assert hits == {"save_pipeline": 1, "save_result": 0}             # 保存しない
        assert said == [km.MSG_SAVE_NOT_APPLIED] and w._state["code_dirty"]   # 黙らずに理由を言う
        assert path.read_text(encoding="utf-8") == text                   # 前のファイルはそのまま
    finally:
        _close(w)
        eq.apply_bindings(None)


def test_ctrl_s_in_the_code_find_field_saves_the_code_not_the_result(app, studio_mod, monkeypatch):
    """確かめの担当 2 回目: コードの欄の中の検索・置換の欄で Ctrl+S を押すと「Save result (pipeline output)」が開いた
    (設計書 P13-2: コードの欄の範囲で Ctrl+S = プログラム / パイプラインの保存)。"""
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    K = QtCore.Qt
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    w, c = _with_a_stage(studio_mod)
    hits = {"save_pipeline": 0, "save_result": 0}
    for key in hits:
        w._actions[key].triggered.connect(lambda *_a, k=key: hits.__setitem__(k, hits[k] + 1))
    try:
        ed = w._program["edit"]
        find = w._program["find"]
        w._docks["program"].show()
        _activate(w)
        ed.setFocus()
        _pump(0.1)
        QTest.keyClick(ed, K.Key_H, K.ControlModifier)                     # 検索・置換の帯を出す
        _pump(0.1)
        assert find["bar"].isVisible()
        n = 0
        for name in ("find_edit", "replace_edit"):
            f = find[name]
            f.setFocus()
            _pump(0.05)
            assert QtWidgets.QApplication.focusWidget() is f, name
            QTest.keyClick(f, K.Key_S, K.ControlModifier)
            _pump(0.2)
            n += 1
            assert hits == {"save_pipeline": n, "save_result": 0}, (name, hits)
        f = find["find_edit"]
        f.setText("abc")
        f.setFocus()
        QTest.keyClick(f, K.Key_A, K.ControlModifier)                     # ほかのキーは欄のまま(全選択)
        assert f.selectedText() == "abc"
        assert c.assign("program_save", ("Ctrl+F12",)) == []
        QTest.keyClick(f, K.Key_F12, K.ControlModifier)                   # 変えたキーで、検索の欄でも
        _pump(0.2)
        QTest.keyClick(f, K.Key_S, K.ControlModifier)                     # 外した Ctrl+S は窓の結果の保存へ
        _pump(0.2)
        assert hits == {"save_pipeline": 3, "save_result": 1}
    finally:
        c.keymap = km.Keymap()
        c._commit()
        _close(w)
        eq.apply_bindings(None)


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-A D10: Esc は画像だけ(Image focus)の間だけ
# --------------------------------------------------------------------------- #
def test_escape_not_eaten_outside_image_focus(win, ctl):
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    leave, focus = win._actions["leave_image_focus"], win._actions["image_focus"]
    hits = []

    def spy(*_a):
        hits.append(1)
    leave.triggered.connect(spy)
    try:
        assert not focus.isChecked() and not leave.isEnabled()
        _activate(win)
        places = (win._search, win._op_list, win._stage_list, win._program["edit"])
        for w in places:
            w.setFocus()
            _pump(0.05)
            QTest.keyClick(w, K.Key_Escape)
        assert len(places) == 4 and hits == []                            # 窓のどこで押しても撃たれない
        win._toggle_focus_image(True)
        _pump(0.2)
        assert focus.isChecked() and leave.isEnabled()
        QTest.keyClick(win, K.Key_Escape)
        _pump(0.2)
        assert hits == [1] and not focus.isChecked() and not leave.isEnabled()   # 画像だけの間は Esc で抜ける
        assert _keys_of(leave) == ("Esc",)                                # キーはそのまま(有効・無効だけ)
    finally:
        leave.triggered.disconnect(spy)
        if focus.isChecked():
            win._toggle_focus_image(False)


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-B: D11 holdout / D16 やり直し / D29 拡大 / G13(a) 登録簿と本物の窓(D12・D93 は済みの確かめ)
# --------------------------------------------------------------------------- #
def test_holdout_leaves_ctrl_h_to_replace():
    k = km.Keymap()
    assert k.keys("holdout") == ("Ctrl+Alt+H",) and k.keys("program_replace") == ("Ctrl+H",)
    owners = [c.id for c in km.COMMANDS if "Ctrl+H" in k.keys(c.id) and not c.fixed]
    assert owners == ["program_replace"]                                  # Ctrl+H = ここで置換だけ
    assert [p for p in k.check("holdout", ("Ctrl+Alt+H",)) if p.level == "error"] == []


def test_redo_shows_ctrl_y_and_both_work(app, studio_mod):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    K = QtCore.Qt
    w, c = _with_a_stage(studio_mod)
    a = w._actions["redo"]
    hits = []
    a.triggered.connect(lambda *_a: hits.append(1))
    try:
        assert c.keymap.keys("redo") == ("Ctrl+Y", "Ctrl+Shift+Z")
        assert a.shortcut().toString() == "Ctrl+Y"                        # メニューの右 = 先頭のキー
        _activate(w)
        sl = w._stage_list
        for key, mods in ((K.Key_Y, K.ControlModifier), (K.Key_Z, K.ControlModifier | K.ShiftModifier)):
            w._actions["undo"].trigger()                                  # 段を入れたのを戻す → やり直せる
            _pump(0.2)
            assert a.isEnabled()
            sl.setFocus()
            _pump(0.05)
            QTest.keyClick(sl, key, mods)
            _pump(0.2)
        assert hits == [1, 1]                                             # どちらのキーでも
        assert "gaussian" in " ".join(sl.item(i).text() for i in range(sl.count()))
    finally:
        _close(w)
        eq.apply_bindings(None)


def test_zoom_in_takes_ctrl_plus_and_ctrl_equal(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    a = win._actions["zoom_in"]
    assert ctl.keymap.keys("zoom_in") == ("Ctrl+=", "Ctrl++")
    hits = []

    def spy(*_a):
        hits.append(1)
    a.triggered.connect(spy)
    try:
        _activate(win)
        win._stage_list.setFocus()
        _pump(0.05)
        QTest.keyClick(win._stage_list, K.Key_Equal, K.ControlModifier)
        QTest.keyClick(win._stage_list, K.Key_Plus, K.ControlModifier)
        assert hits == [1, 1]
    finally:
        a.triggered.disconnect(spy)


def test_registry_matches_window_and_count_floor(win, ctl):
    from PySide6 import QtGui  # noqa: PLC0415
    import studio_keymap_qt as kq  # noqa: PLC0415
    st = kq._state(win)
    keys = {k for c in km.COMMANDS for k in ctl.keymap.keys(c.id)}
    assert len(keys) >= 60                                                # キーの数に下限(G13(a))
    checked = 0
    for cid, a in win._actions.items():
        if not isinstance(a, QtGui.QAction) or cid not in km.BY_ID:
            continue
        c = km.BY_ID[cid]
        if c.target.startswith(("editops:", "filter:")):
            continue
        assert _keys_of(a) == ctl.keymap.keys(cid), cid                     # 窓の QAction のキー = 登録簿
        checked += 1
    assert checked >= 85
    for cid in ("code_to_editor", "image_focus", "leave_image_focus", "find_panel", "quick_guide"):
        assert st.targets.get(cid) and win._actions[cid] is st.targets[cid][0], cid   # ID の無かった物も登録簿から
    assert win._editops.keys_for("line.duplicate") == ctl.keymap.keys("editops_line_duplicate")   # D93


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-B: 意味(family)と G13(b')・7 言語のメニューバーのニーモニック G13(c)
# --------------------------------------------------------------------------- #
def test_every_command_has_a_family_and_the_known_pairs_share_one():
    fams = {c.id: km.family(c.id) for c in km.COMMANDS}
    assert len(fams) == len(km.COMMANDS) and all(fams.values())
    for a, b, f in (("focus_search", "program_find", "find"), ("zoom_in", "program_font_bigger", "zoom"),
                    ("zoom_out", "program_font_smaller", "zoom"), ("save_result", "program_save", "save"),
                    ("run_all", "fixed_program_run_selection", "run"), ("duplicate_stage", "editops_line_duplicate",
                                                                       "duplicate"),
                    ("leave_image_focus", "editops_box_cancel", "escape"), ("help_here", "op_reference", "help")):
        assert fams[a] == fams[b] == f, (a, b)
    assert fams["holdout"] != fams["program_replace"]
    assert len(set(fams.values())) >= 20                                  # 意味で分けている(全部が 1 つではない)


def test_same_key_different_family_is_zero():
    for preset in km.PRESETS:
        assert km.same_key_different_family(km.Keymap(preset)) == [], preset
    seeded = km.Keymap()
    seeded._set("holdout", ("Ctrl+H",))                                    # 1.2-B の前の形(Ctrl+H が 2 つの意味)
    got = km.same_key_different_family(seeded)
    assert sorted((k, a, b) for k, a, b, _place in got) == [("Ctrl+H", "holdout", "fixed_find_switch"),
                                                            ("Ctrl+H", "holdout", "program_replace")]
    text = [km.Entry("text:Undo", "Ctrl+Z", "text", None, True, "Text fields: Undo")]
    assert km.same_key_different_family(km.Keymap(), extra=text) == []      # 窓の Undo と欄の Undo は同じ意味
    bad = km.Keymap()
    bad._set("export", ("Ctrl+Z",))
    bad._set("undo", ())
    assert [(k, a) for k, a, _b, _p in km.same_key_different_family(bad, extra=text)] == [("Ctrl+Z", "export")]


def test_same_key_different_family_is_zero_on_the_real_window(win, ctl):
    from collections import Counter  # noqa: PLC0415
    fixed = ctl.fixed_entries()
    kinds = Counter(e.command.split(":")[0] for e in fixed)
    # 突き合わせる相手が空でも通る門にしない(確かめの担当 2 回目: collect_fixed が [] の変異でも通った)
    assert kinds["menu"] == 7 and kinds["menu_other"] >= 1 and kinds["text"] >= 30, kinds
    assert len(ctl.places) == len(km.PLACES) >= 9
    assert km.same_key_different_family(ctl.keymap, fixed, ctl.places) == []
    seeded = ctl.keymap.copy()
    seeded._set("zoom_in", ("Ctrl+C",))                                   # 窓の拡大 と 欄のコピー = 意味が違う
    got = [(k, a, b) for k, a, b, _p in km.same_key_different_family(seeded, fixed, ctl.places)]
    assert ("Ctrl+C", "zoom_in", "text:Copy") in got                     # 本物の相手で数えている


_MENUS = ("&File", "&Edit", "&View", "&Run", "&Window", "&Tools", "&Help")


def _mnemonic_letter(text):
    m = re.search(r"&([^&])", text.replace("&&", ""))
    return m.group(1).upper() if m else None


def test_menubar_mnemonics_no_overlap_7_languages():
    with open(os.path.join(ROOT, "studio_assets", "i18n.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    table = {k: v for k, v in data.items() if k != "strings"}
    table.update(data["strings"])                                         # 訳は上の段と "strings" の 2 か所にある
    langs = ["en"] + sorted({lang for t in _MENUS for lang in table[t]})
    assert len(langs) == 7                                                # en ja zh tw ko de hi
    for lang in langs:
        letters = [_mnemonic_letter(t if lang == "en" else table[t][lang]) for t in _MENUS]
        assert all(letters) and len(set(letters)) == len(_MENUS), (lang, letters)   # D13: de の Alt+A が 2 つだった


def test_the_selected_row_is_scrolled_into_view(win, ctl):
    dlg = ctl.open_dialog()
    dlg.resize(900, 400)
    _pump(0.2)
    rows = dlg.visible_ids()
    assert len(rows) > 60
    for cid in (rows[-1], rows[0], rows[len(rows) // 2]):
        dlg.search.setText("f1")                                          # 撮影で見た形: 絞った後に戻してすぐ選ぶ
        _pump(0.05)
        dlg.search.setText("")
        assert dlg.select(cid)
        _pump(0.05)
        r = [row[0] for row in dlg._rows].index(cid)
        rect = dlg.table.visualItemRect(dlg.table.item(r, 0))
        assert dlg.table.viewport().rect().contains(rect.center()), cid      # 選んだ行が見えている


# --------------------------------------------------------------------------- #
# 2026-11-15: 深い入れ子は読む前に数えて断る(RecursionError に頼らない。Python 3.14 の json.loads は 10 万段でも
# RecursionError を出さずに読む = 「深い JSON で例外が出ない」だけの試験は 3.11 でしか意味が無い)
# --------------------------------------------------------------------------- #
def _nested(depth, inner='"Ctrl+F12"'):
    return "[" * depth + inner + "]" * depth


def test_nesting_is_counted_before_reading_and_not_left_to_the_recursion_limit(monkeypatch):
    real = json.loads
    over = km.MAX_DEPTH + 1                                               # 33 段: どの版の json.loads も平気で読む深さ
    assert km.MAX_DEPTH == 32 and real(_nested(over)) != []               # (この深さで RecursionError は出ない)
    called = []
    monkeypatch.setattr(km.json, "loads", lambda *a, **k: called.append(1) or real(*a, **k))
    want = "nested more than %d levels" % km.MAX_DEPTH
    got, probs = km.import_text(_nested(over))
    assert got is None and [(p.level, p.code, p.detail) for p in probs] == [("error", "bad_json", want)]
    k, probs = km.from_settings_text(_nested(over))
    assert k == km.Keymap() and [(p.code, p.detail) for p in probs] == [("settings_broken", want)]
    inside = '{"format": "%s", "version": 1, "bindings": {"fit": %s}}' % (km.FORMAT, _nested(over - 2))
    assert km._depth(inside) == over                                      # 外の 2 段 + 中の 31 段 = 33 段
    got, probs = km.import_text(inside)
    assert got is None and [(p.code, p.detail) for p in probs] == [("bad_json", want)]
    assert called == []                                                   # 断ったのは読む前(json.loads を呼んでいない)
    # 上限ちょうど(32 段)は読む。断る理由は入れ子ではなく形(一番外が並び)
    got, probs = km.import_text(_nested(km.MAX_DEPTH))
    assert got is None and [(p.code, p.detail) for p in probs] == [("bad_type", "(top)")] and called == [1]


def test_brackets_inside_strings_are_not_nesting():
    junk = "[" * 500 + '\\"' + "{" * 500                                  # 文字列の中の括弧と、エスケープした引用符
    data = ('{"format": "%s", "version": 1, "preset": "visual_studio", "bindings": {}, "note": "%s"}'
            % (km.FORMAT, junk))
    assert km._depth(data) == 2                                           # 文字列の中は数えない
    got, probs = km.import_text(data)
    assert got is None and [p.code for p in probs] == ["bad_type"]        # 断る理由は「知らない項目 note」
    assert "nested" not in probs[0].detail and "note" in probs[0].detail
    assert km._depth('"\\\\"' + "[" * 40) > km.MAX_DEPTH                  # "\\" は閉じた文字列: 後ろの括弧は入れ子
    assert km._depth('"\\"' + "[" * 40) == 0                              # "\" の後ろの " は文字列の中: 括弧も文字列の中
    assert km._depth("]" * 50 + "[" * 20) == 0                            # 先に閉じる形は json.loads が 1 字目で断る
    assert km._depth("") == 0 and km._depth("{}") == 1 and km._depth('{"a": [1, {"b": []}]}') == 4


# --------------------------------------------------------------------------- #
# 2026-11-15 D127 の続き: 段の一覧の F1 は、モデルに届かない配線でも選んだ段の op(初回の枝の窓と同じ答え)
# --------------------------------------------------------------------------- #
def test_f1_in_the_stage_list_finds_the_stage_without_a_model(app, studio_mod, monkeypatch):
    """初回の枝だけの窓(win._pymode が無い)に model を渡さずに取り付けた形。直す前は op の一覧の op(median)を出した。"""
    from PySide6 import QtCore  # noqa: PLC0415
    import studio_editops_qt as eq  # noqa: PLC0415
    w, c = _with_a_stage(studio_mod)                                      # 段は gaussian の 1 つ
    try:
        # _build は配線どおり model を渡している(属性は名前の文字列で引く: ファイル形式の棚卸し
        # tools/audit_file_formats.py は、試験の文面の「ドット + model」を 3MF の拡張子の試験として数える)
        pipeline = vars(c)["model"]
        assert pipeline is not None and pipeline.stages[0][0] == "gaussian"
        lst, sl = w._op_list, w._stage_list
        names = [lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())]
        lst.setCurrentRow(names.index("median"))
        sl.setCurrentRow(0)
        assert c._stage_or_op(sl) == "gaussian" and c._stage_or_op(lst) == "median"
        monkeypatch.setattr(c, "model", None)
        monkeypatch.setattr(w, "_pymode", None)                           # モデルに届かない窓
        assert c._stage_or_op(sl) == "gaussian"                           # 行の文「1. gaussian (…)」から
        assert c._stage_or_op(lst) == "median"                            # フォーカスが段の一覧でなければ op の一覧の op
        lst.setCurrentRow(-1)
        assert lst.currentItem() is None and c._stage_or_op(w._search) == "gaussian"   # 選んだ op が無ければ選んだ段
        sl.setCurrentRow(-1)
        assert c._stage_or_op(sl) is None                                 # 何も選んでいない → キーの一覧へ
    finally:
        _close(w)
        eq.apply_bindings(None)


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-B D123(門 G04(e')): 帯のボタンのツールヒント =「名前 — 何が起きるか (キー)」。キーは登録簿から
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name, effect, keys, lang, want", [
    ("Open image…", "Load an image file", ("Ctrl+O",), "en", "Open image — Load an image file (Ctrl+O)"),
    ("Export...", "Export as code", ("Ctrl+E", "F12"), "de", "Export — Export as code (Strg+E / F12)"),
    ("Synthetic demo", "Load the demo", (), "en", "Synthetic demo — Load the demo"),
    ("Run all (F5 / Ctrl+R)", "Show the result", ("F5", "Ctrl+R"), "en", "Run all — Show the result (F5 / Ctrl+R)"),
    ("Fit", "", ("Ctrl+0",), "en", "Fit (Ctrl+0)"),
    ("Fit", "Fit", ("Ctrl+0",), "en", "Fit (Ctrl+0)"),
    ("Zoom in", "Make it bigger (Ctrl+=)", ("Ctrl+=",), "en", "Zoom in — Make it bigger (Ctrl+=)"),
    ("Fit", "", (), "en", "Fit"),
])
def test_tooltip_text(name, effect, keys, lang, want):
    assert km.tooltip_text(name, effect, keys, lang) == want


_TIP_FORM = re.compile(r"^[^—]+ — .+$")                                    # 設計書 G04(e') の形


def _strip_buttons(win):
    """帯(QToolBar)に載っている、登録簿のコマンドのボタン ``[(cid, QToolButton)]``。"""
    import studio_keymap_qt as kq  # noqa: PLC0415
    from PySide6 import QtWidgets  # noqa: PLC0415
    st = kq._state(win)
    by_obj = {id(o): cid for cid, objs in st.targets.items() for o in objs}
    out = []
    for tb in win.findChildren(QtWidgets.QToolBar):
        for a in tb.actions():
            b = tb.widgetForAction(a)
            if id(a) in by_obj and isinstance(b, QtWidgets.QToolButton):
                out.append((by_obj[id(a)], b))
    return out


def test_tooltips_name_dash_effect_and_key(win, ctl, studio_mod):
    import studio_keymap_qt as kq  # noqa: PLC0415
    from PySide6 import QtGui  # noqa: PLC0415
    buttons = _strip_buttons(win)
    by_id = dict(buttons)
    keyed = ("open_image", "run_all", "export", "pin_a", "image_focus", "find_panel")
    # WIRING 4 章 D123。見た目の枝 D01 は作業モード 4 個を 1 ボタンにまとめるため、QAction の帯はこの 8 個。
    assert sorted(by_id) == sorted(keyed + ("demo", "batch_apply")) and len(buttons) == 8
    mode = win._mode_switch

    def check_mode(lang):
        lines = mode.toolTip().splitlines()
        assert len(lines) == 5, (lang, lines)
        assert _TIP_FORM.match(lines[0]), (lang, lines)
        for cid, line in zip(("work_mode_build", "work_mode_compare", "work_mode_inspect", "work_mode_code"),
                             lines[1:]):
            assert line.endswith(" (%s)" % ctl.keymap.keys(cid)[0]), (lang, cid, line)
        return lines

    def check(lang):
        seen = 0
        for cid in sorted(by_id):
            tip = by_id[cid].toolTip()                                    # ボタンに出る文(QAction の文ではなく)
            name = kq._qt_stripped(win._actions[cid].text()).rstrip("…")
            assert _TIP_FORM.match(tip) and tip.startswith(name + " — "), (lang, cid, tip)
            keys = ctl.keymap.keys(cid)
            shown = " (%s)" % " / ".join(keys)                            # どの言語でも、メニューの右と同じ字(D96)
            assert tip.endswith(shown) if keys else not re.search(r"\((Ctrl|Strg|F\d)[^()]*\)$", tip), (lang, cid, tip)
            seen += bool(keys)
        return seen

    assert check("en") == 6
    english_mode = check_mode("en")
    assert by_id["open_image"].toolTip() == "Open image — Load an image file as the base frame (Ctrl+O)"
    assert by_id["demo"].toolTip() == "Synthetic demo — Load the built-in synthetic demo scene"
    assert not [p for p in ctl.assign("open_image", ("Ctrl+Shift+F12",)) if p.level == "error"]
    assert by_id["open_image"].toolTip() == "Open image — Load an image file as the base frame (Ctrl+Shift+F12)"
    assert ctl.assign("export", ()) == []                                  # キーを外すと括弧ごと無くなる
    assert by_id["export"].toolTip() == "Export — Export as an --ops string and Python code"
    assert check("en") == 5
    english = {cid: b.toolTip() for cid, b in buttons}
    win._apply_language("ja")                                             # 言語を変えても形とキーは保つ
    _pump(0.2)
    assert check("ja") == 5
    assert check_mode("ja") != english_mode
    assert by_id["open_image"].toolTip().endswith(" (Ctrl+Shift+F12)")
    assert sum(by_id[cid].toolTip() != english[cid] for cid in by_id) == 8
    win._apply_language("de")
    _pump(0.2)
    assert check("de") == 5 and by_id["pin_a"].toolTip().endswith(" (Ctrl+Shift+A)")
    check_mode("de")
    assert win._actions["pin_a"].shortcut().toString(QtGui.QKeySequence.NativeText) == "Ctrl+Shift+A"   # メニューの右
    win._apply_language("en")
    _pump(0.2)
    assert {cid: b.toolTip() for cid, b in buttons} == english            # 戻すと 1 字も違わない(重ねて付けない)
    ctl.keymap = km.Keymap()
    ctl._commit()
    assert by_id["export"].toolTip() == "Export — Export as an --ops string and Python code (Ctrl+E)"
    assert win._actions["export"].statusTip() == "Export as an --ops string and Python code"   # 状態行の文は変えない


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-B D95: Edit メニューの矩形選択の入口は、言語の切り替えとキーの変更に追従する
# --------------------------------------------------------------------------- #
def _edit_menu_rows(win):
    """Edit メニューの中の矩形選択の部品の入口 ``{objectName: 文}``(サブメニューは題)。"""
    out = {}
    for a in win._menus["edit"].actions():
        sub = a.menu()
        if sub is not None and sub.objectName().startswith("editops:"):
            out[sub.objectName()] = sub.title()
            out.update({x.objectName(): x.text() for x in sub.actions() if not x.isSeparator()})
    return out


def test_the_editor_entries_in_the_edit_menu_follow_the_language_and_the_keys(win, ctl):
    table = eo.load_table()
    rows = _edit_menu_rows(win)
    assert len(rows) == 20 and rows["editops:menu.line"] == eo.MENU_LINE     # サブメニュー 3 + 項目 17
    assert rows["editops:line.duplicate"] == "Duplicate line\tCtrl+D"
    assert not [p for p in ctl.assign("editops_line_duplicate", ("F8",)) if p.level == "error"]
    assert _edit_menu_rows(win)["editops:line.duplicate"] == "Duplicate line\tF8"   # 直す前は Ctrl+D のままだった
    assert ctl.assign("editops_line_delete", ()) == []
    assert _edit_menu_rows(win)["editops:line.delete"] == "Delete line"
    win._apply_language("ja")
    _pump(0.2)
    rows = _edit_menu_rows(win)
    english = {b.title for b in eo.KEYMAP} | {eo.ACT_HOWTO, eo.ACT_RULERS, eo.ACT_TRIM_ON_SAVE, eo.MENU_BOX,
                                              eo.MENU_LINE, eo.MENU_DISPLAY}
    assert len(rows) == 20 and [t for t in rows.values() if t.split("\t")[0] in english] == []   # 英語のまま 0
    assert rows["editops:menu.box"] == table[eo.MENU_BOX]["ja"]
    assert rows["editops:line.duplicate"] == table["Duplicate line"]["ja"] + "\tF8"
    assert win._actions["editops_line_duplicate"].text() == table["Duplicate line"]["ja"]   # パレットの入口も
    assert win._actions["editops_howto"].text() == table[eo.ACT_HOWTO]["ja"]
    how = win._editops.show_howto()
    _pump(0.05)
    try:
        close_ja = win._editops.tr(eo.BTN_CLOSE)
        assert how.windowTitle() == table[eo.HOWTO_TITLE]["ja"]
        assert close_ja != "Close" and [b.text() for b in how.buttons()] == [close_ja]
        win._apply_language("de")                                         # 出ている窓も言語に追従する
        _pump(0.2)
        close_de = win._editops.tr(eo.BTN_CLOSE)
        assert how.isVisible() and how.windowTitle() == table[eo.HOWTO_TITLE]["de"]
        assert close_de not in ("Close", close_ja) and [b.text() for b in how.buttons()] == [close_de]
    finally:
        how.close()
    win._apply_language("en")
    _pump(0.2)
    rows = _edit_menu_rows(win)
    assert rows["editops:menu.line"] == eo.MENU_LINE and rows["editops:line.duplicate"] == "Duplicate line\tF8"


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-B D96(設計書 P13-6): キーの書き方は 1 つ = Qt がメニューの右に出す書き方(QKeySequence の NativeText)
# --------------------------------------------------------------------------- #
def test_the_registry_spelling_is_the_qt_spelling(app):
    from PySide6 import QtGui  # noqa: PLC0415
    native = QtGui.QKeySequence.NativeText
    keys = sorted({k for preset in km.PRESETS for c in km.COMMANDS for k in km.preset_keys(preset, c.id)})
    assert len(keys) >= 90
    assert [k for k in keys if QtGui.QKeySequence(k).toString(native) != k] == []   # 直す前: Shift+Alt+Up など
    written = [k for over in km.PRESETS.values() for ks in over.values() for k in ks]
    assert len(written) >= 14 and [k for k in written if km.normalize_sequence(k) != k] == []   # 型の表は正規の字で書く
    taken = [(p.level, p.code) for p in km.Keymap().check("fit", ("Shift+Alt+Tab",))]
    assert ("error", "os_taken") in taken                                  # OS が取るキーの表も同じ字で引ける
    # 古い書き方(Shift+Alt+…)で保存した設定・書き出したファイルも読める(読む時に並べ直す)
    old = json.dumps({"format": km.FORMAT, "version": 1, "bindings": {"editops_line_duplicate": ["Shift+Alt+D"]}})
    k, probs = km.from_settings_text(old)
    assert k.keys("editops_line_duplicate") == ("Alt+Shift+D",) and [p for p in probs if p.level == "error"] == []
    got, _warn = km.import_text(old)
    assert got is not None and json.loads(got.to_json())["bindings"] == {"editops_line_duplicate": ["Alt+Shift+D"]}


def test_menus_and_the_settings_window_show_one_spelling(win, ctl):
    from PySide6 import QtGui  # noqa: PLC0415
    native = QtGui.QKeySequence.NativeText
    assert _edit_menu_rows(win)["editops:box.up"] == "Extend box selection up\tAlt+Shift+Up"   # 直す前は Shift+Alt+Up
    full = {r[0]: r[2] for r in ctl.rows()}
    assert full["editops_box_up"] == "Alt+Shift+Up / Ctrl+Alt+Up" and full["pymode_save_as"] == "Ctrl+Alt+Shift+S"
    shown = {cid: " / ".join(s.toString(native) for s in a.shortcuts()) for cid, a in win._actions.items()
             if isinstance(a, QtGui.QAction) and cid in full and not a.shortcut().isEmpty()}
    assert len(shown) >= 60                                                # 本体のメニューの右(Qt が出す字)…
    assert {cid: t for cid, t in shown.items() if t != full[cid]} == {}    # … = 設定の窓の表の字
    dlg = ctl.open_dialog()
    dlg.select("editops_multi_add_next")
    assert dlg.current.text().endswith("Alt+Shift+.")
    probs = ctl.check("fit", ("Shift+Alt+.",))                             # 当たりの文も同じ字
    assert [p.key for p in probs] and {p.key for p in probs} == {"Alt+Shift+."}


# --------------------------------------------------------------------------- #
# B5 [キー] 1.2-B D94(設計書 P13-2): Edit メニューの同じ意味の項目は 1 つ、範囲(フォーカス)で振り分ける
# --------------------------------------------------------------------------- #
def _edit_menu_keys(win):
    """Edit メニュー(サブメニューの中も)で見えている項目の ``[(右に出るキー, objectName)]``。"""
    out = []
    for a in win._menus["edit"].actions():
        for x in ([a] if a.menu() is None else a.menu().actions()):
            if x.isSeparator() or not x.isVisible():
                continue
            key = x.text().split("\t")[1] if "\t" in x.text() else x.shortcut().toString()
            if key:
                out.append((key, x.objectName()))
    return out


def test_the_edit_menu_has_one_duplicate_and_one_comment_and_they_go_by_focus(win, ctl):
    from PySide6 import QtGui  # noqa: PLC0415
    edit = win._menus["edit"]
    keys = _edit_menu_keys(win)
    assert len(keys) >= 25
    assert [n for k, n in keys if k == "Ctrl+D"] == ["keymap-menu:duplicate"]      # 直す前: 段を複製 と 行を複製 の 2 つ
    assert [n for k, n in keys if k == "Ctrl+/"] == ["keymap:program_comment"]     # 直す前: 2 つ(片方はここでは効かない)
    twice = sorted({k for k, _n in keys if [x for x, _m in keys].count(k) > 1})
    assert twice == ["Ctrl+F"]                                            # 残り(検索の 2 項目)は 1.3(設計書 D11)
    found = [a for a in edit.actions() if a.objectName() == "keymap-menu:duplicate"]
    stage = win._actions["duplicate_stage"]
    assert len(found) == 1 and isinstance(found[0], QtGui.QAction) and stage not in edit.actions()
    dup = found[0]
    assert _keys_of(stage) == ("Ctrl+D",) and stage.isVisible()            # 段の一覧の Ctrl+D とパレットはそのまま
    hits = []

    def spy(*_a):
        hits.append(1)
    stage.triggered.connect(spy)
    try:
        _activate(win)
        win._stage_list.setFocus()
        _pump(0.05)
        edit.aboutToShow.emit()                                           # メニューを開く時に、その場面の物にする
        assert dup.text() == "Duplicate\tCtrl+D" and dup.toolTip() == "Duplicate stage"
        assert dup.isEnabled() == stage.isEnabled() and stage.isEnabled()
        dup.trigger()
        assert hits == [1]                                                # 段の一覧(ほか)→ 段の複製
        ed = _program(win, "a\nb")
        edit.aboutToShow.emit()
        assert dup.text() == "Duplicate\tCtrl+D" and dup.toolTip() == "Duplicate line" and dup.isEnabled()
        dup.trigger()
        assert hits == [1] and ed.toPlainText() == "a\na\nb"             # コードの欄 → 行の複製
        assert not [p for p in ctl.assign("editops_line_duplicate", ("F8",)) if p.level == "error"]
        assert dup.text() == "Duplicate\tF8"                              # 2 つのキーが違えば、その場面のキーを出す
        win._search.setFocus()
        _pump(0.05)
        edit.aboutToShow.emit()
        assert dup.text() == "Duplicate\tCtrl+D" and dup.toolTip() == "Duplicate stage"
        win._apply_language("ja")
        _pump(0.2)
        assert dup.text() == km.load_table()[km.ACT_DUPLICATE]["ja"] + "\tCtrl+D"
        assert dup.toolTip() == win._actions["duplicate_stage"].text() != "Duplicate stage"
    finally:
        stage.triggered.disconnect(spy)
    # 右クリックのメニュー(その場で作る)には、行の複製とコメントが今までどおり出る
    rows = {x.objectName() for a in win._editops.build_context_menu().actions() if a.menu() is not None
            for x in a.menu().actions() if x.isVisible()}
    assert {"editops:line.duplicate", "editops:line.comment"} <= rows


def test_the_edit_menu_duplicate_follows_a_floating_program_panel(win, ctl):
    """確かめの担当 2 回目(D94): Program のドックを浮かせると、コードの欄にフォーカスがあっても Edit ▸ 複製 が段に
    なった(on_focus が now.window() is win で打ち切った。浮いたドックは自分が窓)。"""
    from PySide6 import QtCore, QtWidgets  # noqa: PLC0415
    import studio_keymap_qt as kq  # noqa: PLC0415
    menus = win.findChildren(kq._EditMenu)
    assert len(menus) == 1 and menus[0].action is not None
    m, edit = menus[0], win._menus["edit"]
    ed = _program(win, "a\nb")
    dock = win._docks["program"]
    _activate(win)
    win._stage_list.setFocus()
    _pump(0.05)
    assert m.target() == "stage"
    dock.setFloating(True)
    _pump(0.2)
    try:
        assert dock.isFloating() and ed.window() is dock and ed.window() is not win   # 欄の窓は本体ではない
        dock.activateWindow()
        ed.setFocus()
        _pump(0.15)
        assert QtWidgets.QApplication.focusWidget() is ed
        assert m.target() == "line"
        edit.aboutToShow.emit()
        assert m.action.toolTip() == "Duplicate line"
        edit.popup(QtCore.QPoint(20, 20))                                  # メニューを開くだけ: 開く前の場所のまま
        _pump(0.1)
        edit.hide()
        _pump(0.05)
        assert m.target() == "line"
        cur = ed.textCursor()
        cur.setPosition(0)
        ed.setTextCursor(cur)
        m.action.trigger()
        _pump(0.05)
        assert ed.toPlainText() == "a\na\nb"                              # 浮いた欄の行を複製した
        _activate(win)                                                    # 本体の窓の部品へ移れば段
        win._stage_list.setFocus()
        _pump(0.1)
        assert m.target() == "stage"
    finally:
        dock.setFloating(False)
        _pump(0.1)


# --------------------------------------------------------------------------- #
# 2026-11-15 設定の窓 = 道具の窓(設計書 P02-4・P13-3): Enter でボタンを押さない、Esc は先に検索を消す
# --------------------------------------------------------------------------- #
def test_enter_in_the_settings_window_does_not_press_a_button(win, ctl):
    """直す前は「消す」が既定のボタンで、検索の欄や表で Enter を押すと記録したキーが消えた。"""
    _QtCore, _QtGui, QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    dlg = ctl.open_dialog()
    dlg.activateWindow()
    _pump(0.1)
    buttons = dlg.findChildren(QtWidgets.QPushButton)
    assert len(buttons) == 11 and [b.text() for b in buttons if b.isDefault() or b.autoDefault()] == []
    assert dlg.select("fit")
    dlg.recorder.setFocus()
    _pump(0.05)
    QTest.keyClick(dlg.recorder, K.Key_F12, K.ControlModifier | K.ShiftModifier)
    assert dlg.recorder.sequence() == "Ctrl+Shift+F12"
    dlg.search.setFocus()
    _pump(0.05)
    QTest.keyClick(dlg.search, K.Key_Return)
    _pump(0.05)
    assert dlg.recorder.sequence() == "Ctrl+Shift+F12" and ctl.keymap.keys("fit") == ("Ctrl+0",)   # 消えない・決めない
    dlg.b_import.setFocus()                                               # フォーカスのあるボタンも「既定」にならない
    _pump(0.05)
    assert not dlg.b_import.isDefault()
    dlg.table.setFocus()
    _pump(0.05)
    QTest.keyClick(dlg.table, K.Key_Return)                               # 表の行の Enter = 主の操作(キーを変える)
    _pump(0.05)
    assert QtWidgets.QApplication.focusWidget() is dlg.recorder
    assert dlg.recorder.sequence() == "Ctrl+Shift+F12" and dlg.isVisible()


def test_escape_in_the_settings_window_clears_the_search_first(win, ctl):
    _QtCore, _QtGui, _QtWidgets, QTest = _qt()
    from PySide6 import QtCore  # noqa: PLC0415
    K = QtCore.Qt
    dlg = ctl.open_dialog()
    dlg.activateWindow()
    _pump(0.1)
    total = len(dlg.visible_ids())
    dlg.search.setFocus()
    QTest.keyClicks(dlg.search, "zoom")
    _pump(0.05)
    assert 0 < len(dlg.visible_ids()) < total
    QTest.keyClick(dlg.search, K.Key_Escape)                              # 1 回目: 検索の文字だけ消える
    _pump(0.05)
    assert dlg.isVisible() and dlg.search.text() == "" and len(dlg.visible_ids()) == total
    QTest.keyClick(dlg.search, K.Key_Escape)                              # 2 回目: 窓を閉じる
    _pump(0.05)
    assert not dlg.isVisible()
    dlg = ctl.open_dialog()                                               # 表にフォーカスがあっても同じ段
    dlg.activateWindow()
    dlg.search.setText("zoom")
    dlg.table.setFocus()
    _pump(0.05)
    QTest.keyClick(dlg.table, K.Key_Escape)
    _pump(0.05)
    assert dlg.isVisible() and dlg.search.text() == ""


def test_the_rows_are_as_high_as_the_font_of_the_style_sheet(win, ctl):
    """The height was measured before the style sheet gave the font (1.4.1): a larger font was cut, a smaller one stood in high rows."""
    import studio_keymap_qt

    def rows(dlg):
        return dlg.table.verticalHeader().defaultSectionSize(), dlg.table.fontMetrics().height() + 4
    before, seen = win.styleSheet(), []
    try:
        for size in (11, 34):
            win.setStyleSheet(before + " QWidget { font-size: %dpx; }" % size)          # in force before the window is made
            dlg = studio_keymap_qt.KeyboardDialog(ctl)
            dlg.show()
            _pump(0.05)
            assert rows(dlg)[0] == rows(dlg)[1]
            seen.append(rows(dlg)[0])
            win.setStyleSheet(before + " QWidget { font-size: %dpx; }" % (45 - size))    # and changed while it is open
            _pump(0.05)
            assert rows(dlg)[0] == rows(dlg)[1] != seen[-1]
            dlg.close()
            dlg.deleteLater()
    finally:
        win.setStyleSheet(before)
        _pump(0.05)
    assert seen[1] > seen[0] + 10
