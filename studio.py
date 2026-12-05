"""Fullseye Studio — an HDevelop-style visual pipeline workbench (PySide6).

Interactively build an operator pipeline, tune each stage's two knobs, watch the
intermediate result update live with zoom/pan, inspect the current value
(variable / image / region check), load ready-made sample pipelines, and export the
pipeline as a `--ops` string or as Python. It is a thin front-end over the
`fullseye` API; the pipeline logic (`PipelineModel`), the inspector
(`inspect_result`) and the sample library (`recipes`) are Qt-free and unit-tested.

    py -3.11 studio.py            # or: fullseye-studio  (installed console script)
"""
from __future__ import annotations

import inspect
import json
import csv
import hashlib
import math
import shutil
import os
import tempfile
import re
import sys
import traceback

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api
import imgio
import recipes
import engine        # pipeline validation (Problems panel) — diagnose_stages
import param_specs   # per-op knob presentation (label / range / unit / int / choice / bool)
import flow          # v14 perception panel
import motion
import stereo
import terrain
from studio_search import samples_for, search_grouped, search_zero_results_help
import studio_ask
import studio_errors
import studio_roundtrip
import studio_batch
import studio_display
import studio_layout
import studio_project
import studio_settings
from defs_io import atomic_write


# --------------------------------------------------------------------------- #
# Headless pipeline logic (no Qt) — unit-testable.
# --------------------------------------------------------------------------- #
def truncate(text, limit=160):
    """Shorten *text* for a tooltip / list row so a 5-line backend traceback can
    not blow up the widget. Qt-free -> unit-tested."""
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def validate_pipeline_dict(d):
    """Validate a loaded pipeline payload and return ``[[op, a, b], ...]``.

    Raises :class:`ValueError` with a human-readable message when the payload is
    malformed (not an object, ``stages`` missing/not a list, a stage that is not
    a 3-element sequence, a non-numeric knob) or names an operator that does not
    exist in the registry. The caller gets a fully-built list, so a bad file can
    never leave a half-applied pipeline behind. Qt-free -> unit-tested."""
    if not isinstance(d, dict):
        raise ValueError("not a pipeline file (expected a JSON object, got %s)"
                         % type(d).__name__)
    engine.check_pipeline_header(d, where="pipeline file")     # version mark: 99 / "banana" / a graph file are refused
    raw = d.get("stages")
    if raw is None:
        raise ValueError("not a pipeline file (no 'stages' key)")
    if not isinstance(raw, (list, tuple)):
        raise ValueError("'stages' must be a list, got %s" % type(raw).__name__)
    if len(raw) > MAX_PROGRAM_STAGES:
        # Reject the decoded payload before this validator resolves/normalises each
        # stage and before PipelineModel.stages builds its mutable stage list.
        raise ValueError(engine.pipeline_stage_limit_message(len(raw)))
    out = []
    for i, s in enumerate(raw):
        if isinstance(s, str) or not isinstance(s, (list, tuple)) or len(s) not in (3, 4):
            raise ValueError("stage %d must be [op, a, b], got %r" % (i + 1, truncate(s, 60)))
        if len(s) == 4 and not isinstance(s[3], bool):
            raise ValueError("stage %d: the bypass flag must be true or false, got %r"
                             % (i + 1, truncate(s[3], 40)))
        name = s[0]
        if not isinstance(name, str):
            raise ValueError("stage %d: operator name must be text, got %r"
                             % (i + 1, truncate(name, 40)))
        op = api.find_op(name)
        if op is None:
            raise ValueError("stage %d: unknown operator %r" % (i + 1, name))
        try:
            a, b = float(s[1]), float(s[2])
        except (TypeError, ValueError):
            raise ValueError("stage %d (%s): knobs a, b must be numbers" % (i + 1, name))
        # fail-closed on a knob the pipeline cannot honour: the op contract is a, b in
        # [0, 1]; api.run_pipeline only clamps-and-records an out-of-range knob (refusing
        # it just under on_error="raise"), so the program text refuses it here instead of
        # running a different value than the one written.
        for label, v in (("a", a), ("b", b)):
            if not math.isfinite(v):
                raise ValueError("stage %d (%s): knob %s must be a finite number, got %r"
                                 % (i + 1, name, label, v))
            if not 0.0 <= v <= 1.0:
                raise ValueError("stage %d (%s): knob %s must be in [0, 1], got %r"
                                 % (i + 1, name, label, v))
        # store the CANONICAL op name: a HALCON alias is accepted on input, but the
        # program text / runners resolve canonical names (F5 review finding)
        out.append([op.name, a, b] + ([True] if len(s) == 4 and s[3] else []))   # bypass: written only when on
    return out


def validate_pinned(d):
    """Validate the optional ``pinned`` key of a pipeline payload -> a list of
    ``{"stages", "input", "display", "note"}`` dicts (at most :data:`MAX_PINS`).

    Absent -> ``[]`` (files written before the key existed load as before). Present but malformed
    -> :class:`ValueError`, so a bad file leaves the current project untouched. The stages go
    through :func:`validate_pipeline_dict` (known ops, knobs in [0, 1], bypass flags)."""
    if not isinstance(d, dict):
        raise ValueError("not a pipeline file (expected a JSON object)")
    raw = d.get("pinned")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise ValueError("'pinned' must be a list, got %s" % type(raw).__name__)
    if len(raw) > MAX_PINS:
        raise ValueError("'pinned' holds %d snapshots, at most %d are kept" % (len(raw), MAX_PINS))
    out = []
    for i, p in enumerate(raw):
        if not isinstance(p, dict):
            raise ValueError("pinned snapshot %d must be an object, got %s" % (i + 1, type(p).__name__))
        try:
            stages = validate_pipeline_dict({"stages": p.get("stages")})
        except ValueError as e:
            raise ValueError("pinned snapshot %d: %s" % (i + 1, e)) from None
        disp = p.get("display")
        if disp is not None and not isinstance(disp, dict):
            raise ValueError("pinned snapshot %d: 'display' must be an object" % (i + 1))
        note = p.get("note", "")
        if not isinstance(note, str):
            raise ValueError("pinned snapshot %d: 'note' must be text" % (i + 1))
        out.append({"stages": stages, "input": _valid_input_ref(p.get("input")),
                    "display": {k: v for k, v in (disp or {}).items() if isinstance(k, str)
                                and isinstance(v, (str, int, float, bool))},
                    "note": note})
    return out


_FILE_READING_DIRECTIVES = {"disp_points3d", "disp_mesh3d", "disp_object_model_3d"}

#: Studio の標準 GUI 要件。6.12.0 は Linux で試験が SIGABRT になるので除く。
#: Standard Studio GUI requirement; exclude 6.12.0 after the Linux A/B run.
PYSIDE6_REQUIREMENT = "PySide6-Essentials>=6.5,!=6.12.0"


def _is_unc_path(path):
    """共有 helper で UNC/device path を見分ける。Recognise network/device paths lexically."""
    return _folder_problem(path) is not None


def _relative_data_path(path):
    """共有 helper で相対データ path を検査する。Validate a relative data path lexically."""
    value = str(path)
    problem = _plain_relative_path_problem(value)
    if problem:
        raise ValueError(problem)
    return value


def _is_supported_directive_line(line):
    """許可表に head が完全一致する directive 行だけを認める。Require an exact directive allowlist match."""
    head = _dev_op_head(_hdev_strip_comment(line))
    return head in (_DEV_DIRECTIVES | _CONFIG_DIRECTIVES | _DISP_DIRECTIVES)


def validate_directives(d):
    """Validate the optional ``directives`` key of a pipeline payload → list of str.

    Absent → ``[]`` (files written before the key existed stay loadable). Present →
    must be a list of program lines whose operator is in Studio's exact directive
    allowlist; anything else is rejected, so a stage
    can never sneak into the pipeline through the directive channel (fail-closed)."""
    if not isinstance(d, dict):
        raise ValueError("not a pipeline file (expected a JSON object)")
    raw = d.get("directives")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise ValueError("'directives' must be a list of program lines, got %s"
                         % type(raw).__name__)
    out = []
    for i, ln in enumerate(raw):
        if not isinstance(ln, str):
            raise ValueError("directive %d must be text, got %r" % (i + 1, truncate(ln, 40)))
        s = ln.strip()
        if not _is_supported_directive_line(s):
            raise ValueError("directive %d is not a supported directive line: %r"
                             % (i + 1, truncate(s, 60)))
        head = _dev_op_head(_hdev_strip_comment(s))
        if head in _FILE_READING_DIRECTIVES:
            args = _parse_dev_args(_hdev_strip_comment(s))
            problem = _plain_relative_path_problem(str(args[0]) if args else "")
            if problem:
                raise ValueError("directive %d: %s" % (i + 1, problem))
        out.append(ln.rstrip())
    return out


class _Stage(list):
    """One pipeline stage: still the 3-element ``[name, a, b]`` list every unpacking site expects,
    plus a ``bypass`` flag (Studio slice 2). A bypassed stage passes its input through unchanged;
    the flag is an attribute, not a 4th element, so ``name, a, b = stage`` keeps working."""
    bypass = False


def _is_bypassed(s):
    """True if the stage (a :class:`_Stage` or a plain list) is switched off for now."""
    return bool(getattr(s, "bypass", False))


def _normalise_stage(s):
    """One pipeline stage as the mutable ``[name, a, b]`` list the model edits in place.

    Every loader (parser tuples, JSON, recipes, undo snapshots) passes through here,
    so ``set_knobs`` can never meet a tuple again (F1 review finding). The result is a
    :class:`_Stage`; the ``bypass`` flag of a stage given in is kept (a saved file may carry it
    as a 4th boolean element), so a copy made through here does not drop it."""
    if isinstance(s, str) or not isinstance(s, (list, tuple)) or len(s) not in (3, 4):
        raise ValueError("stage must be [op, a, b], got %r" % (truncate(s, 60),))
    byp = _is_bypassed(s)
    if len(s) == 4:
        if not isinstance(s[3], (bool, np.bool_)):
            raise ValueError("stage bypass flag must be true or false, got %r" % (truncate(s[3], 40),))
        byp = byp or bool(s[3])
    out = _Stage([str(s[0]), float(s[1]), float(s[2])])
    out.bypass = byp
    return out


def _copy_stage(s):
    """A copy of one stage that keeps the bypass flag (``list(s)`` would drop it)."""
    return _normalise_stage(s)


def _crash_log_path():
    """studio_crash.log の置き場。checkout では studio.py の隣(従来どおり)。pip で入れた版(site-packages の中)では
    利用者のキャッシュ(%LOCALAPPDATA%/Fullseye、無ければ ~/.cache/fullseye)へ ―― パッケージの中に書くと
    `pip uninstall` の後にログだけが site-packages に残る(2026-11-12 実機で確認)。"""
    here = os.path.dirname(os.path.abspath(__file__))
    parts = here.replace("\\", "/").split("/")
    if "site-packages" in parts or "dist-packages" in parts:
        local = os.environ.get("LOCALAPPDATA")
        base = os.path.join(local, "Fullseye") if local else os.path.join(os.path.expanduser("~"), ".cache", "fullseye")
        try:
            os.makedirs(base, exist_ok=True)
            return os.path.join(base, "studio_crash.log")
        except OSError:
            pass
    return os.path.join(here, "studio_crash.log")


def _log_soft_failure(context, exc):
    """Record a non-fatal failure (settings that could not be saved, …) in the same
    ``studio_crash.log`` the crash hooks write, and on stderr. Never raises."""
    _log_line("%s: %s: %s" % (context, type(exc).__name__, exc))


def _log_line(msg):
    """Append one line to ``studio_crash.log`` and to stderr. Never raises."""
    try:
        path = _crash_log_path()
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(msg + "\n")
    except Exception:
        pass
    try:
        sys.stderr.write("[studio] " + msg + "\n")
    except Exception:
        pass


def _atomic_write_text(path, text):
    """Write *text* to *path* atomically: temp file in the SAME directory, fsync,
    then ``os.replace`` — a crash / full disk mid-write leaves the old file intact."""
    def write(temporary):
        with open(temporary, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    atomic_write(path, write, suffix=".tmp")


def _figures_tab(QtWidgets, QtCore, QtGui):
    """例が吐いた図(``FULLSEYE_FIGURE_DIR``)を縦に並べ、**持ち出せる**ようにする。

    ★2026-09-06、ユーザー 3 連の指摘でこうなった:

    1. 「Studio 上で動くような PoC になってる?」—— それまでギャラリーの Run は
       **テキストだけ**を見せていた。画像処理の IDE で走らせているのに絵が
       1 枚も出ない。例の側は `examplefig` が環境変数のあるときだけ PNG を
       書くので(無ければ完全に無処理)、ここではそれを拾って並べる。
    2. 「表は Excel にコピーできるといいね」—— 見えても数字を持ち出せないと
       使えない。表の図には TSV が並んで置いてあるので、**タブ区切りのまま
       クリップボードへ**置く。Excel はタブ区切りをセルに展開するので、
       貼るだけで表になる。CSV ファイルを保存する口も付ける。
    3. 「画像にはクリップボードにコピーする機能があるといいね(Windows)」——
       ``QClipboard.setPixmap`` は Windows で CF_BITMAP / CF_DIB を置くので、
       Word・Excel・PowerPoint・ペイントにそのまま貼れる。

    図を出さない例では「この例は図を出しません」と出す —— **空白のまま
    黙らない**(壊れているのか未対応なのかが利用者から見分けられなくなる)。
    """
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    inner = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(inner)
    lay.setAlignment(QtCore.Qt.AlignTop)
    area.setWidget(inner)

    def _copy_pixmap(pm):
        QtWidgets.QApplication.clipboard().setPixmap(pm)

    def _copy_text(path):
        try:
            with open(path, encoding="utf-8") as fh:
                QtWidgets.QApplication.clipboard().setText(fh.read())
        except OSError:
            pass

    def _save_as(parent, src, filt):
        dst, _ = QtWidgets.QFileDialog.getSaveFileName(
            parent, "Save", os.path.basename(src), filt)
        if dst:
            try:
                atomic_write(dst, lambda temporary: shutil.copyfile(src, temporary),
                             suffix=os.path.splitext(dst)[1] or ".tmp")
            except OSError:
                pass

    def _figure_menu(widget, pos, pm, ent, figdir):
        """図の右クリックメニュー。ボタン列と同じ操作を並べる。"""
        m = QtWidgets.QMenu(widget)
        m.addAction("画像をコピー", lambda: _copy_pixmap(pm))
        m.addAction("PNG を保存…",
                    lambda: _save_as(area, os.path.join(figdir, ent.get("file", "")),
                                     "PNG (*.png)"))
        if ent.get("tsv"):
            m.addSeparator()
            m.addAction("Excel 用にコピー(タブ区切り)",
                        lambda: _copy_text(os.path.join(figdir, ent["tsv"])))
        if ent.get("csv"):
            m.addAction("CSV を保存…",
                        lambda: _save_as(area, os.path.join(figdir, ent["csv"]),
                                         "CSV (*.csv)"))
        m.addSeparator()
        m.addAction("説明をコピー",
                    lambda: QtWidgets.QApplication.clipboard().setText(
                        "%s — %s" % (ent.get("name", ""), ent.get("caption", ""))))
        m.exec(widget.mapToGlobal(pos))

    def show(figdir):
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        man = []
        try:
            with open(os.path.join(figdir, "figures.json"), encoding="utf-8") as fh:
                man = json.load(fh)
        except Exception:                                # noqa: BLE001
            man = []
        if not man:
            lbl = QtWidgets.QLabel(
                "この例は図を出しません(examplefig.save を呼んでいない)。"
                "テキストの結果は Output タブにあります。")
            lbl.setProperty("muted", True)
            lay.addWidget(lbl)
            return 0
        for ent in man:
            cap = QtWidgets.QLabel("%s — %s" % (ent.get("name", ""), ent.get("caption", "")))
            cap.setWordWrap(True)
            cap.setProperty("muted", True)
            lay.addWidget(cap)

            png = os.path.join(figdir, ent.get("file", ""))
            pic = QtWidgets.QLabel()
            pm = QtGui.QPixmap(png)
            if pm.isNull():
                pic.setText("(読めない: %s)" % ent.get("file", ""))
                lay.addWidget(pic)
                continue
            shown = pm.scaledToWidth(900, QtCore.Qt.SmoothTransformation)                 if pm.width() > 900 else pm
            pic.setPixmap(shown)
            # ★2026-10-03: GIF を QPixmap で読むと 1 コマ目しか出なかった(例の図の 1/4 は掃引 GIF)。QMovie で回す。
            if png.lower().endswith(".gif"):
                mv = QtGui.QMovie(png)
                if mv.isValid():
                    if pm.width() > 900:
                        mv.setScaledSize(shown.size())
                    pic.setMovie(mv)
                    pic._movie = mv                                  # 参照を持たないと GC で止まる
                    mv.start()
            # ★図そのものを右クリック(ユーザー 2026-09-06:「図で表示したものを
            #   右クリックしてクリップボードにコピーできるといいね」)。この repo の
            #   Studio UI 規約 —— **表示系は右クリックからも一通りできること**。
            #   下のボタン列と同じことができる(どちらか一方にしない)。
            pic.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            pic.setToolTip("右クリックでコピー / 保存")
            pic.customContextMenuRequested.connect(
                lambda pos, w=pic, q=pm, e=ent: _figure_menu(w, pos, q, e, figdir))
            lay.addWidget(pic)

            row = QtWidgets.QHBoxLayout()
            b_img = QtWidgets.QPushButton("画像をコピー")
            b_img.setToolTip("元の解像度のまま クリップボードへ(Word / Excel / "
                             "PowerPoint にそのまま貼れる)")
            b_img.clicked.connect(lambda _=False, q=pm: _copy_pixmap(q))
            row.addWidget(b_img)
            b_png = QtWidgets.QPushButton("PNG を保存…")
            b_png.clicked.connect(
                lambda _=False, srcp=png: _save_as(area, srcp, "PNG (*.png)"))
            row.addWidget(b_png)
            tsv = ent.get("tsv")
            if tsv:
                b_tsv = QtWidgets.QPushButton("Excel 用にコピー")
                b_tsv.setToolTip("タブ区切りでクリップボードへ。Excel に貼ると"
                                 "セルへ展開される")
                b_tsv.setProperty("accent", True)
                b_tsv.clicked.connect(
                    lambda _=False, t=os.path.join(figdir, tsv): _copy_text(t))
                row.addWidget(b_tsv)
            csv_name = ent.get("csv")
            if csv_name:
                b_csv = QtWidgets.QPushButton("CSV を保存…")
                b_csv.clicked.connect(
                    lambda _=False, srcp=os.path.join(figdir, csv_name):
                    _save_as(area, srcp, "CSV (*.csv)"))
                row.addWidget(b_csv)
            row.addStretch(1)
            holder = QtWidgets.QWidget()
            holder.setLayout(row)
            lay.addWidget(holder)
        return len(man)

    return area, show


def _example_code_or_error(EX, key):
    """Source text of a worked example, or a visible error message instead of a
    silently blank preview when the file cannot be read."""
    try:
        return EX.code(key)
    except Exception as e:
        return "(could not read example %r: %s: %s)" % (key, type(e).__name__, e)


# UI hooks, module-level so a headless test can stub the modal dialogs.
def _default_error(parent, title, text):                      # pragma: no cover - GUI
    from PySide6 import QtWidgets
    QtWidgets.QMessageBox.critical(parent, title, text)


def _default_confirm(parent, title, text):                    # pragma: no cover - GUI
    """「捨てる / キャンセル」の確認。ボタンの字は UI の言語(Qt の標準ボタンは Qt の翻訳が無いと英語のまま)。"""
    from PySide6 import QtWidgets
    box = QtWidgets.QMessageBox(parent)
    box.setIcon(QtWidgets.QMessageBox.Question)
    box.setWindowTitle(title); box.setText(text)
    b_discard = box.addButton(tr("Discard"), QtWidgets.QMessageBox.DestructiveRole)
    b_cancel = box.addButton(tr("Cancel"), QtWidgets.QMessageBox.RejectRole)
    box.setDefaultButton(b_cancel); box.setEscapeButton(b_cancel)
    box.exec()
    return box.clickedButton() is b_discard


def _default_confirm_action(parent, title, text, action):
    """「やり直しの効かない操作」の確認の窓: 何が失われるかを *text* に書き、押せるのは *action*(実行する)と
    キャンセル。**既定のボタンはキャンセル**(Enter・Esc のどちらでも何も起きない)。「次から聞かない」は付けない。
    画面の無い実行(offscreen)では窓を出せないので、安全な側(実行しない)を返す。"""
    from PySide6 import QtWidgets
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Warning, title, text, QtWidgets.QMessageBox.NoButton, parent)
    go = box.addButton(action, QtWidgets.QMessageBox.DestructiveRole)
    cancel = box.addButton(tr("Cancel"), QtWidgets.QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is go


def _default_close_confirm(parent, title, text, can_save):    # pragma: no cover - GUI
    """終了の確認(★2026-11-13、初回起動の点検 M10)。返り値は ``"save"`` / ``"discard"`` / ``"cancel"``。

    ボタンは「保存して閉じる」(保存できる時だけ)・「保存せずに閉じる」・「キャンセル」(既定・Esc)。従来は
    Cancel と Discard の 2 つで、字も英語だった。:data:`CONFIRM_HOOK` が差し替えてある時(試験・埋め込み)は
    モーダルを出さず、その答え(True = 捨てて閉じる)に従う。"""
    if CONFIRM_HOOK is not _default_confirm:
        return "discard" if CONFIRM_HOOK(parent, title, text) else "cancel"
    from PySide6 import QtWidgets
    box = QtWidgets.QMessageBox(parent)
    box.setIcon(QtWidgets.QMessageBox.Question)
    box.setWindowTitle(title); box.setText(text)
    b_save = box.addButton(tr("Save and close"), QtWidgets.QMessageBox.AcceptRole) if can_save else None
    b_discard = box.addButton(tr("Close without saving"), QtWidgets.QMessageBox.DestructiveRole)
    b_cancel = box.addButton(tr("Cancel"), QtWidgets.QMessageBox.RejectRole)
    box.setDefaultButton(b_cancel); box.setEscapeButton(b_cancel)
    box.exec()
    hit = box.clickedButton()
    if b_save is not None and hit is b_save:
        return "save"
    return "discard" if hit is b_discard else "cancel"


def _fmt_or_english(translated, english, *args):
    """``translated % args``; when the translated row's format does not fit the arguments, ``english % args``.

    ★2026-11-15(PR #316 の独立レビュー): 終了の確認の文が翻訳の表を通るようになり、表の行から %d が落ちると文の
    組み立てが TypeError になった(確認が出ない)。壊れた訳より原文。"""
    try:
        return translated % args
    except (TypeError, ValueError):
        return english % args


ERROR_HOOK = _default_error       # (parent, title, text) -> None
#: エラーが起きた順番。「AI に聞く」の「いまのエラー」が、いちばん新しい物を選ぶのに使う(2026-11-30)。Program 欄の
#: エラーの表が変わった時(ProgramEditor.set_errors)と、失敗を知らせた時(report_error・段の実行の失敗)に 1 つ進む。
_ERROR_SEQ = [0]


def _next_error_seq():
    _ERROR_SEQ[0] += 1
    return _ERROR_SEQ[0]


CONFIRM_HOOK = _default_confirm   # (parent, title, text) -> bool (True = go ahead)
#: (parent, title, text, can_save) -> "save" | "discard" | "cancel"(終了の確認だけが使う)
CLOSE_CONFIRM_HOOK = _default_close_confirm
#: CONFIRM_ACTION_HOOK(parent, 題, 何が失われるか, 実行のボタンの名前) -> bool(True = 実行する)。試験は差し替えて数える。
CONFIRM_ACTION_HOOK = _default_confirm_action


def confirm_action(parent, title, text, action) -> bool:
    """やり直しの効かない操作の前に聞く(:data:`CONFIRM_ACTION_HOOK`)。True = 実行してよい。"""
    return bool(CONFIRM_ACTION_HOOK(parent, title, text, action))
KNOB_DEBOUNCE_MS = 160            # coalesce knob drags before re-running step_states

RUN_WORKER_I18N_KEYS = (
    "Run in progress %d/%d stages: %s", "Request stop", "Stop requested",
    "Stop requested (the current stage cannot be interrupted)", "Stopped (%d/%d stages completed)",
    "Current settings: unchanged / displayed result: generation %d",
    "Current settings: changed / displayed result: generation %d",
    "The completed result used settings from before the change",
    "Show that result", "Run with current settings", "Generation %d",
)


class _RunControllerState:
    """GUI-owned bookkeeping for independent worker threads."""

    def __init__(self):
        self.generation = 0
        self.latest_generation = 0
        self.threads = {}
        self.finish_bridges = {}
        self.history = []
        self.status_history = []
        self.request_stop = lambda: None

    @property
    def running(self):
        return bool(self.threads)


def _run_snapshot(model, generation):
    """Freeze one run's input and stage settings without retaining GUI objects."""
    image = None if model.image is None else np.array(model.image, copy=True)
    if image is not None:
        image.flags.writeable = False
    stages = tuple((str(s[0]), float(s[1]), float(s[2]), bool(_is_bypassed(s)))
                   for s in model.stages)
    return {"generation": int(generation), "image": image, "stages": stages,
            "image_version": model._img_ver, "input_ref": dict(model.input_ref or {}),
            "token": (model._img_ver, tuple(_stage_key(s) for s in model.stages))}


def _run_worker_class(QtCore):
    class RunWorker(QtCore.QObject):
        started = QtCore.Signal(int, int, int, str)
        finished = QtCore.Signal(int, int, object, object, float)
        run_done = QtCore.Signal(int, bool)

        def __init__(self, snapshot, stop_event):
            super().__init__()
            self.snapshot = snapshot
            self.stop_event = stop_event

        @QtCore.Slot()
        def run(self):
            import time
            snap = self.snapshot
            gen, stages = snap["generation"], snap["stages"]
            value = snap["image"]
            stopped = False
            for i, (name, a, b, bypass) in enumerate(stages):
                if self.stop_event.is_set():
                    stopped = True
                    break
                self.started.emit(gen, i, len(stages), name)
                t0 = time.perf_counter()
                try:
                    result = value if bypass else api.run_pipeline(
                        value, [(name, a, b)], coerce=(i == 0))
                except Exception as exc:  # transported to the GUI thread as data
                    self.finished.emit(gen, i, None, exc, (time.perf_counter() - t0) * 1000.0)
                    self.run_done.emit(gen, False)
                    return
                value = result
                self.finished.emit(gen, i, result, None, (time.perf_counter() - t0) * 1000.0)
            if self.stop_event.is_set():
                stopped = True
            self.run_done.emit(gen, stopped)

    return RunWorker


# --------------------------------------------------------------------------- #
# 設定ストアの**唯一の入口**(2026-09-05)。
#
# それまで 20 箇所が `_settings()` を直に作っていた。
# この形は NativeFormat(= Windows ではレジストリ)に**固定**で、テスト側の
# `QSettings.setDefaultFormat(IniFormat)` は引数なしコンストラクタにしか効かない。
# つまり「隔離した」つもりの offscreen テストが**利用者の実レジストリ**
# `HKCU\Software\Fullseye\Studio` に pytest の一時パス・timeout・watch 式を書き込み、
# 次に本物の Studio がそれを復元していた(Fable レビューがレジストリ実測で確認)。
#
# ここを通せば、環境変数 `FULLSEYE_STUDIO_SETTINGS=<ini のパス>` で INI に切り替わる。
# テストは `studio._settings` を monkeypatch するか、この環境変数を tmp に向ける。
# --------------------------------------------------------------------------- #
def _settings():
    """Studio の QSettings。既定はネイティブ(レジストリ / plist / ini)、
    `FULLSEYE_STUDIO_SETTINGS` が指す ini があればそちら。"""
    return studio_settings.open_settings()


def _write_settings(values=(), *, remove=(), settings=None, what="settings"):
    """既存の ``_settings`` monkeypatch seam を保った検査つき書込み。Checked write through the test seam."""
    return studio_settings.write_settings(values, remove=remove,
                                          settings=settings if settings is not None else _settings(), what=what)


#: a cache entry whose value was dropped to stay under the memory budget (key/timing kept).
_EVICTED = object()


def _stage_key(s):
    """The cache key of one stage: (op, a, b) as plain values; a bypassed stage adds a 4th part,
    so toggling bypass changes the key and drops the cache from that stage on."""
    k = (str(s[0]), float(s[1]), float(s[2]))
    return k + ("bypass",) if _is_bypassed(s) else k


# --------------------------------------------------------------------------- #
# 結果の妥当性(ran / valid / reasons を分けて持つ)と、入力画像の参照(project 保存)。
# どちらも Qt を使わない。Studio は**報告するだけ**で、op の数値の問題を直したり隠したりしない。
# --------------------------------------------------------------------------- #
# これらの純関数(妥当性判定・入力参照・段キャッシュ)は engine 層 studio_result.py が正本。
# Qt の外(ブラウザ版)と共有し、ここでは再エクスポートして studio.X の呼び口を保つ。
from studio_result import (  # noqa: E402
    assess_validity, file_sha256, input_reference, resolve_input_ref, _read_confirmed_input,
    _plain_relative_path_problem, _folder_problem, _walk_inside,
    _valid_input_ref, _is_binary, StageCache, array_nbytes,
    CACHE_BUDGET_BYTES, over_budget, cache_summary_text,
)


#: stage-list thumbnail size (width, height) in pixels
_STAGE_THUMB = (48, 36)


def _cheap_is_binary(a):
    """``_is_binary`` without sorting every pixel: look at a strided sample first, and confirm in one pass."""
    if a.dtype == bool:
        return True
    step = max(1, int(max(a.shape[:2]) // 128))
    sample = a[::step, ::step]
    fin = sample[np.isfinite(sample)] if sample.dtype.kind == "f" else sample
    if fin.size == 0 or np.unique(fin).size > 2:
        return False
    return bool(np.all((a == 0) | (a == 1)))


def _shrink_u8(u8, size):
    """Area-average a uint8 ``(h, w)`` / ``(h, w, 3)`` image down so it fits *size* ``(w, h)``
    (never up). Pure numpy: one pass per axis, so a 2048 x 2048 stage costs milliseconds."""
    h, w = u8.shape[:2]
    tw, th = size
    sc = min(tw / float(w), th / float(h), 1.0)
    nw, nh = max(1, int(round(w * sc))), max(1, int(round(h * sc)))
    ye = np.linspace(0, h, nh + 1).astype(np.int64)
    xe = np.linspace(0, w, nw + 1).astype(np.int64)
    acc = np.add.reduceat(u8, ye[:-1], axis=0, dtype=np.float32)
    acc = np.add.reduceat(acc, xe[:-1], axis=1)
    cnt = np.outer(np.diff(ye), np.diff(xe)).astype(np.float32)
    if acc.ndim == 3:
        cnt = cnt[..., None]
    return np.clip(np.rint(acc / cnt), 0, 255).astype(np.uint8)


def _contour_thumb(xld, size):
    """Rasterise an XLD contour set ``{"shape": (H, W), "cs": [Nx2 (row, col)]}`` into a small RGB array."""
    tw, th = size
    img = np.empty((th, tw, 3), np.uint8)
    img[:] = (27, 30, 40)
    shp = xld.get("shape") or (1, 1)
    H, W = max(int(shp[0]), 1), max(int(shp[1]), 1)
    sc = (min(tw, th) - 2) / float(max(H, W))
    oy, ox = (th - sc * H) / 2.0, (tw - sc * W) / 2.0
    for c in list(xld.get("cs") or [])[:200]:
        try:
            pts = np.asarray(c, np.float64)
        except Exception:
            continue
        if pts.ndim != 2 or pts.shape[0] < 2 or pts.shape[1] < 2 or not np.isfinite(pts[:, :2]).all():
            continue
        y = pts[:, 0] * sc + oy
        x = pts[:, 1] * sc + ox
        seg = np.hypot(np.diff(x), np.diff(y))
        t = np.concatenate([[0.0], np.cumsum(seg)])
        if t[-1] <= 0:
            continue
        tt = np.linspace(0.0, t[-1], int(t[-1] * 2) + 2)
        xi = np.rint(np.interp(tt, t, x)).astype(int)
        yi = np.rint(np.interp(tt, t, y)).astype(int)
        ok = (xi >= 0) & (xi < tw) & (yi >= 0) & (yi < th)
        img[yi[ok], xi[ok]] = (23, 184, 166)
    return img


def _result_thumbnail(val, size=_STAGE_THUMB):
    """``(thumb, kind)`` for a stage result: *thumb* is a small uint8 RGB array (or None when the
    result has no picture: a table, a scalar, a series, a 4-D array), *kind* a short word
    (``image`` / ``color`` / ``region`` / ``flow2d`` / ``contour`` / ``table`` / ``feature`` /
    ``series`` / ``array`` / ``other``). Reads the value only; nothing is computed."""
    try:
        if isinstance(val, dict):
            if "cs" in val:
                return _contour_thumb(val, size), "contour"
            return None, "table"
        if isinstance(val, np.ndarray):
            if val.size == 0:
                return None, "other"
            if _is_flow2d(val) or val.dtype.kind == "c" or (val.ndim == 3 and val.shape[2] in (1, 4)):
                prev = result_preview(val, max_px=96)
                if prev is not None and prev.get("image") is not None:
                    img = np.clip(np.nan_to_num(np.asarray(prev["image"], np.float64)), 0, 1)
                    u8 = np.rint(img * 255.0).astype(np.uint8)
                    u8 = _shrink_u8(u8, size)
                    return (np.repeat(u8[..., None], 3, 2) if u8.ndim == 2 else u8), (
                        "flow2d" if _is_flow2d(val) else "image")
                return None, "other"
            if val.ndim == 2 or (val.ndim == 3 and val.shape[2] == 3):
                kind = "color" if val.ndim == 3 else ("region" if _cheap_is_binary(val) else "image")
                a = np.nan_to_num(np.asarray(val, np.float64), nan=0.0, posinf=1.0, neginf=0.0)
                u8 = np.rint(np.clip(a, 0.0, 1.0) * 255.0).astype(np.uint8)
                u8 = _shrink_u8(u8, size)
                return (np.repeat(u8[..., None], 3, 2) if u8.ndim == 2 else u8), kind
            if val.ndim == 1 and val.size > 1:
                return None, "series"
            if val.ndim >= 3:
                return None, "array"
            return None, "feature"
        if isinstance(val, (int, float, np.integer, np.floating)):
            return None, "feature"
    except Exception:                      # a thumbnail is a convenience: never break the list
        return None, "other"
    return None, "other"


def _label_count(val):
    """Number of regions of a binary result (8-connected) or of labels of an integer label image;
    None for anything else (a grey image, a table, ...)."""
    if not isinstance(val, np.ndarray) or val.ndim != 2 or val.size == 0 or val.dtype.kind == "c":
        return None
    if _cheap_is_binary(val):
        from scipy import ndimage
        return int(ndimage.label(val > 0.5, structure=np.ones((3, 3), int))[1])
    fin = val[np.isfinite(val)]
    if fin.size and fin.min() >= 0 and fin.max() > 1 and np.all(fin == np.rint(fin)):
        return int(np.unique(fin[fin > 0]).size)
    return None


def _image_stats(val):
    """``(mean, sigma, min, max)`` over the finite values of a real array, or None."""
    if not isinstance(val, np.ndarray) or val.size == 0 or val.dtype.kind not in "biuf":
        return None
    a = np.asarray(val, np.float64)
    a = a[np.isfinite(a)]
    if a.size == 0:
        return None
    return float(a.mean()), float(a.std()), float(a.min()), float(a.max())


def _table_shape(val):
    """``(rows, cols)`` of a result table (dict): cols = fields, rows = the longest array field."""
    rows = 1
    for v in val.values():
        try:
            arr = np.asarray(v)
            if arr.ndim >= 1:
                rows = max(rows, int(arr.shape[0]))
        except Exception:
            continue
    return rows, len(val)


def _stage_delta_summary(before, after):
    """One line saying what a stage did, by the kind of its result: region / label results give
    the object count before -> after, images ``mean / sigma / min / max`` before -> after, a table
    its rows and columns, a contour set its contour count. Reads values only. Headless."""
    na = _label_count(after)
    if na is not None:
        nb = _label_count(before)
        return tr("regions %s → %s") % ("–" if nb is None else nb, na)
    if isinstance(after, dict):
        if "cs" in after:
            nb = len(before.get("cs", [])) if isinstance(before, dict) and "cs" in before else None
            return tr("contours %s → %s") % ("–" if nb is None else nb, len(after.get("cs", [])))
        rows, cols = _table_shape(after)
        return tr("table: %d rows × %d cols") % (rows, cols)
    sa = _image_stats(after)
    if sa is not None and isinstance(after, np.ndarray) and after.ndim in (2, 3):
        sb = _image_stats(before)
        if sb is None:
            return "mean %s  σ %s  min %s  max %s" % tuple(fmt_num(x, 4) for x in sa)
        return " · ".join("%s %s → %s" % (lab, fmt_num(x, 4), fmt_num(y, 4))
                               for lab, x, y in zip(("mean", "σ", "min", "max"), sb, sa))
    if after is None:
        return ""
    try:
        va = float(np.asarray(after).reshape(-1)[0])
        vb = None
        try:
            vb = float(np.asarray(before).reshape(-1)[0]) if before is not None and np.size(before) == 1 else None
        except (TypeError, ValueError):
            vb = None
        return tr("value %s → %s") % ("–" if vb is None else fmt_num(vb, 4), fmt_num(va, 4))
    except (TypeError, ValueError, IndexError):
        return type(after).__name__


class _Snap(list):
    """An undo snapshot (a list of stages) that remembers what the edit was (``label``)."""
    label = None


#: how many pinned snapshots a project keeps (the oldest is dropped past this)
MAX_PINS = 2


class PinnedSnapshot:
    """A frozen "this is how it looked" record (Studio slice 3): the stage list (bypass flags included),
    the input reference, the display settings and the final output.

    The output is ONE private copy made at pin time and marked read-only
    (``array.flags.writeable is False``), so no later run, cache reuse or in-place op can change it.
    ``stages`` is a tuple of private stage copies; :meth:`stage_copies` hands out fresh ones.
    The arrays are never saved: :meth:`to_dict` writes the stages, input, display and note, and the
    array is recomputed on load (see :meth:`PipelineModel.recompute_pins`)."""

    def __init__(self, stages, input_ref=None, display=None, note="", img_ver=0):
        self.stages = tuple(_copy_stage(s) for s in stages)
        self.input = dict(input_ref) if input_ref else None
        self.display = dict(display or {})
        self.note = str(note or "")
        self.img_ver = img_ver              # the in-session image version it was made under (see diff_pin)
        self.array = None                   # read-only ndarray of the final output, or None
        self.valid = None                   # assess_validity of that output
        self.reasons = []
        self.error = None                   # why the array could not be (re)computed, else None
        self.kind = None                    # "image" / "other" (a result that is not a picture)

    def stage_copies(self):
        return [_copy_stage(s) for s in self.stages]

    def freeze(self, value):
        """Take one private read-only copy of *value* as the pinned output."""
        self.valid, self.reasons = assess_validity(value)
        if isinstance(value, np.ndarray):
            a = np.array(value, copy=True)
            a.flags.writeable = False
            self.array, self.kind = a, "image"
        else:
            self.array, self.kind = None, "other"
        self.error = None

    def to_dict(self):
        return {"stages": [[st[0], st[1], st[2]] + ([True] if _is_bypassed(st) else []) for st in self.stages],
                "input": dict(self.input) if self.input else None,
                "display": dict(self.display), "note": self.note}


class PipelineModel:
    """An ordered list of (op, a, b) stages applied to a base image.

    Each stage's result is cached, keyed by the stage prefix (op, a, b of every stage up to
    and including it) and the base-image version; a knob drag on stage *i* recomputes only
    stages *i..* (see :meth:`result_upto`)."""

    def __init__(self, image=None):
        self._change_callback = None
        self._img_ver = 0
        self._cache: list = []                # [(stage_key, value, ms), ...] one entry per stage, prefix-valid
        self._cache_bytes = 0                 # bytes of retained stage-output arrays (evicted entries excluded)
        self._lru: list = []                  # stage indices holding a live value, least-recently-used first
        self._cache_budget = CACHE_BUDGET_BYTES   # memory bound; LRU-evict stage values past it (set_cache_budget)
        self._ctx = None                      # (image version, error policy, fast flag) the cache was built under
        self._fresh: set = set()              # stage indices computed since acknowledge() (UI marker)
        self._last = (0, -1)                  # (stages served from cache, last index reached) of the last call
        self._fail = None                     # (stage index, stage key, image version, exception) of the last failed run
        self._thumbs: dict = {}               # stage index -> (image version, stage key, small uint8 thumb or None, kind)
        self._image = None if image is None else np.asarray(image, np.float64)
        self._stages: list[list] = []         # [ [name, a, b], ... ]
        #: display / config directive lines (dev_* / set_system / disp_*) that belong
        #: to the program but are not stages; persisted in to_dict() when non-empty
        self.directives: list[str] = []
        #: path of the input file the window loaded (set by the window; saved as "input" in to_dict)
        self.input_path = None
        #: the "input" reference read by the last load_dict (None for files without one)
        self.input_ref = None
        #: 「現在画像を使う」で保持した保存入力参照。Saved input reference retained by Keep.
        self.kept_input_ref = None
        #: pinned snapshots (Studio slice 3), oldest first, at most MAX_PINS; saved under "pinned"
        self.pins: list = []
        #: the snapshot the last :meth:`pin` call pushed out (None if none was dropped)
        self.last_dropped_pin = None
        self._in_ref_cache = None             # (input path, image version, reference) of the current input
        self.displayed_generation = 0
        self.displayed_result = None
        self.applied_run_results = 0
        self._displayed_stage_results = {}

    def _apply_worker_result(self, snapshot, stage_index, value, ms):
        """Accept a worker value on the GUI thread; callers already checked its generation."""
        gen = snapshot["generation"]
        self.displayed_generation = gen
        self.displayed_result = value
        self._displayed_stage_results[stage_index] = (gen, value)
        self.applied_run_results += 1
        current = (self._img_ver, tuple(_stage_key(s) for s in self.stages))
        if snapshot["token"] != current:
            return False
        if stage_index == 0:
            self._cache_clear()
        if stage_index == len(self._cache):
            self._cache_set(stage_index, _stage_key(self.stages[stage_index]), value, ms)
            self._fresh.add(stage_index)
            self._ctx = self._context()
            self._cache_evict(protect=stage_index)
        return True

    @property
    def image(self):
        return self._image

    @image.setter
    def image(self, value):
        self._image = None if value is None else np.asarray(value, np.float64)
        self._img_ver += 1                    # any new base image drops every cached stage
        self._cache_clear()
        self._notify_changed()

    @property
    def stages(self):
        return self._stages

    @stages.setter
    def stages(self, value):
        # The ONE normalisation point: whatever a loader hands over (parser tuples,
        # JSON lists, undo snapshots, recipes) becomes mutable [name, a, b] lists, so
        # set_knobs / knob drags can never hit "'tuple' does not support item assignment".
        if value is None:
            value = []
        elif not hasattr(value, "__len__"):   # a generator: take at most one past the cap, never the whole stream
            import itertools
            value = list(itertools.islice(value, MAX_PROGRAM_STAGES + 1))
        if len(value) > MAX_PROGRAM_STAGES:   # every loader funnels here: refuse before normalising / caching
            raise ValueError(engine.pipeline_stage_limit_message(len(value)))
        self._stages = [_normalise_stage(s) for s in value]
        self._thumbs.clear()                  # a new pipeline: nothing was computed for these stages before
        self._invalidate(0)
        self._notify_changed()

    def _notify_changed(self):
        callback = getattr(self, "_change_callback", None)
        if callback is not None:
            callback()

    def set_image(self, arr):
        self.image = arr

    # -- stage cache ------------------------------------------------------- #
    def _invalidate(self, i):
        """Drop the cached results of stage *i* and everything after it (earlier ones stay)."""
        i = max(0, int(i))
        self._cache_truncate(i)
        self._fresh = {k for k in self._fresh if k < i}

    # -- memory-bounded storage (shared policy with studio_result.StageCache) --- #
    def _cache_clear(self):
        self._cache.clear(); self._lru.clear(); self._fresh.clear(); self._cache_bytes = 0

    def _cache_truncate(self, i):
        """Drop entries i.. (keys and values), keeping byte/LRU bookkeeping exact."""
        i = max(0, int(i))
        for k in range(i, len(self._cache)):
            if self._cache[k][1] is not _EVICTED:
                self._cache_bytes -= array_nbytes(self._cache[k][1])
        del self._cache[i:]
        self._lru = [k for k in self._lru if k < i]

    def _cache_set(self, i, key, value, ms):
        """Store stage *i*'s (key, value, ms); extend by one when i == len. Tracks bytes + LRU."""
        if i < len(self._cache):
            old = self._cache[i][1]
            if old is not _EVICTED:
                self._cache_bytes -= array_nbytes(old)
            self._cache[i] = (key, value, round(float(ms), 1))
        else:
            self._cache.append((key, value, round(float(ms), 1)))
        self._cache_bytes += array_nbytes(value)
        if i in self._lru:
            self._lru.remove(i)
        self._lru.append(i)

    def _touch(self, i):
        """Mark stage *i* most-recently-used (it was just served from the cache)."""
        if i in self._lru:
            self._lru.remove(i)
            self._lru.append(i)

    def _cache_evict(self, protect):
        """Evict least-recently-used stage VALUES (key/timing kept) until within the byte budget.
        *protect* (a stage index, or -1) is never evicted; one live value is always kept."""
        i = 0
        while over_budget(self._cache_bytes, self._cache_budget, len(self._lru)):
            if i >= len(self._lru):
                break
            k = self._lru[i]
            if k == protect:
                i += 1
                continue
            key, val, ms = self._cache[k]
            if val is _EVICTED:
                self._lru.pop(i)
                continue
            # keep the small picture before dropping the big array: the stage list can still show a
            # CURRENT thumbnail for an evicted stage (only the full result is recomputed on demand)
            rec = self._thumbs.get(k)
            if rec is None or rec[0] != self._img_ver or rec[1] != key:
                try:
                    th, kind = _result_thumbnail(val)
                    self._thumbs[k] = (self._img_ver, key, th, kind)
                except Exception:
                    pass                                        # a picture that cannot be made is not an error
            self._cache_bytes -= array_nbytes(val)
            self._cache[k] = (key, _EVICTED, ms)
            self._lru.pop(i)

    def set_cache_budget(self, nbytes):
        """Bound retained stage-output memory to *nbytes* (LRU eviction). idea 116: adjustable cache size.
        The invalidation rule is unchanged — a smaller budget only keeps fewer stage values hot."""
        self._cache_budget = int(nbytes)
        self._cache_evict(protect=-1)
        return self._cache_budget

    def cache_bytes(self):
        """Bytes of stage-output arrays currently retained (<= budget, except a single over-budget stage)."""
        return self._cache_bytes

    def cache_budget(self):
        return self._cache_budget

    def cache_len(self):
        """How many stage results are cached (never more than the number of stages)."""
        return len(self._cache)

    def acknowledge(self):
        """The UI has shown which stages were recomputed: forget that marker."""
        self._fresh = set()

    def cache_status(self):
        """Per stage, for the LAST :meth:`result_upto` call: ``"cached"`` (served from the cache),
        ``"computed"`` (run in that call) or ``"pending"`` (beyond what that call needed and not cached)."""
        hit, last = self._last
        out = []
        for i in range(len(self._stages)):
            if i <= last:
                out.append("cached" if i < hit else "computed")
            else:
                out.append("cached" if i < len(self._cache) else "pending")
        return out

    @property
    def last_cache_hits(self):
        """``(True, True, False, ...)``: per stage the last call reached, whether the cache served it."""
        hit, last = self._last
        return tuple(i < hit for i in range(last + 1))

    def stage_marks(self):
        """Per stage for the stage list: ``"computed"`` if it was recomputed since :meth:`acknowledge`,
        ``"cached"`` if a valid cached result exists, else ``"pending"``."""
        return ["computed" if i in self._fresh else ("cached" if i < len(self._cache) else "pending")
                for i in range(len(self._stages))]

    def _context(self):
        # ★2026-11-05(敵対的検証 C6 の兄弟): engine.run_cached と同じく、結果を変える状態 —— 照合用
        #   テンプレート(ops._MATCH_CTX)と fssystem の全パラメータ —— も文脈に入れる(変われば全段を捨てる)。
        import fssystem
        import ops as _rt_ops
        from engine import _input_hash
        t = _rt_ops._MATCH_CTX.get("template")
        return (self._img_ver, api._policy(None), api._fast_on(None),
                None if t is None else _input_hash(t), repr(sorted(fssystem.system_snapshot().items())))

    def _ensure(self, idx):
        """Make ``self._cache[idx]`` valid, running only the stages the cache cannot serve.

        A byte budget (:meth:`set_cache_budget`) bounds retained stage-output memory; past it the
        least-recently-used stage *values* are evicted (their key/timing stay). Editing stage k still
        invalidates k..n only — eviction changes only HOW MUCH is kept hot, never the result. When a
        needed predecessor's value was evicted, the recompute restarts from the nearest live value (or
        the base image); the requested stage is protected from eviction so the call can return it."""
        stages = self._stages
        idx = min(idx, len(stages) - 1)
        n = idx + 1
        ctx = self._context()
        if ctx != self._ctx:
            self._cache_clear(); self._ctx = ctx
        # the longest cached prefix whose keys still equal the current stages (also catches
        # edits that bypassed set_knobs, e.g. ``model.stages[i][1] = x``)
        v = 0
        lim = min(len(self._cache), len(stages))
        while v < lim and self._cache[v][0] == _stage_key(stages[v]):
            v += 1
        self._invalidate(v)
        hit = min(v, n)
        self._last = (hit, idx)
        # the requested stage is cached AND still holds its value -> serve it (mark it used)
        if v >= n and self._cache[n - 1][1] is not _EVICTED:
            self._touch(n - 1)
            return
        policy = ctx[1]
        fast = api._fast_on(None)
        # a bypassed stage is not prepared or run: it hands its input on unchanged
        active = [k for k in range(n) if not _is_bypassed(stages[k])]
        norm = ops_ = ()
        if active:
            try:
                base, norm, ops_ = api._prepare_pipeline(self._image, [tuple(stages[k][:3]) for k in active],
                                                         0.5, 0.5, policy)
            except Exception as e:
                self._note_failure(self._first_bad_prefix(active, policy, v), e)
                raise
        else:
            base = self._image
        pos = {k: j for j, k in enumerate(active)}
        # restart point: back up over any EVICTED values so ``prev`` is a live array (or the base)
        r = min(v, n)
        while r > 0 and self._cache[r - 1][1] is _EVICTED:
            r -= 1
        prev = base if r == 0 else self._cache[r - 1][1]
        import time
        for k in range(r, n):
            if k not in pos:                                   # bypassed: same object, no copy, no time
                self._cache_set(k, _stage_key(stages[k]), prev, 0.0)
                self._fresh.add(k)
                continue
            j = pos[k]
            steps = api._pipeline_steps(prev, [norm[j]], [ops_[j]], True, policy, fast, entry=(j == 0))
            t0 = time.perf_counter()
            try:
                val = next(steps)
            except StopIteration:
                break
            except Exception as e:
                self._note_failure(k, e)
                raise
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            self._cache_set(k, _stage_key(stages[k]), val, ms)
            self._fresh.add(k)
            prev = val
        self._cache_evict(protect=idx)

    def _first_bad_prefix(self, active, policy, v):
        """Index of the first stage whose prefix the pre-run checks refuse (error path only; runs nothing)."""
        for j in range(len(active)):
            try:
                api._prepare_pipeline(self._image, [tuple(self._stages[k][:3]) for k in active[:j + 1]],
                                      0.5, 0.5, policy)
            except Exception:
                return active[j]
        return active[-1]

    def _note_failure(self, k, exc):
        self._fail = (k, tuple(_stage_key(x) for x in self._stages[:k + 1]), self._img_ver, exc)

    def _live_failure(self):
        """``(stage index, exception)`` of the last failed run if it still describes the current stages, else None."""
        f = self._fail
        if f is None:
            return None
        k, keys, ver, exc = f
        st = self._stages
        if ver != self._img_ver or k >= len(st) or tuple(_stage_key(x) for x in st[:k + 1]) != keys:
            return None
        return k, exc

    def _key_valid(self, i):
        """True if the cached prefix 0..i still matches the current stages / image / policy (reads only).
        Says nothing about whether stage *i*'s VALUE is still held (see :meth:`_is_fresh`)."""
        stages = self._stages
        return (0 <= i < len(stages) and self._ctx == self._context() and i < len(self._cache)
                and all(self._cache[j][0] == _stage_key(stages[j]) for j in range(i + 1)))

    def _is_fresh(self, i):
        """True if stage *i* has a cached result that is valid for the current stages AND still holds its
        value (not evicted under the memory budget). Reads only."""
        return self._key_valid(i) and self._cache[i][1] is not _EVICTED

    def stage_memory(self):
        """Per stage, bytes of the stage-output array currently held in the cache; None when nothing
        live is held (never computed, stale, or evicted under the budget). Sums to :meth:`cache_bytes`.
        idea 114 (per-stage time and memory). Runs nothing."""
        return [array_nbytes(self._cache[i][1]) if self._is_fresh(i) else None
                for i in range(len(self._stages))]

    def cache_summary(self):
        """One dict for the cache line (idea 113 "show the cache range" / 114 / 116): ``bytes`` held,
        ``budget_bytes``, ``live`` stages holding a value, ``evicted`` stages whose key is current but
        whose value was dropped for the budget, ``stages`` total. Plain Python, runs nothing."""
        n = len(self._stages)
        live = sum(1 for i in range(n) if self._is_fresh(i))
        evicted = sum(1 for i in range(n) if self._key_valid(i) and self._cache[i][1] is _EVICTED)
        return {"bytes": self._cache_bytes, "budget_bytes": self._cache_budget,
                "live": live, "evicted": evicted, "stages": n}

    def cached_result(self, i):
        """The cached value after stage *i* (``-1`` = the base image), or None when it is not cached
        (never computed, or computed with other knobs). Reads only: nothing is run."""
        if i < 0:
            return self._image
        return self._cache[i][1] if self._is_fresh(i) else None

    def cached_times(self):
        """Per stage ms of the cached run, None where nothing valid is cached. Runs nothing."""
        return [self._cache[i][2] if self._is_fresh(i) else None for i in range(len(self._stages))]

    def cached_step_states(self):
        """Like :meth:`step_states` but **from the cache only**: a stage with a valid cached result gets the
        same inspection / ``ran`` / ``valid`` / ``reasons``; a stage that failed on the last run (and every
        stage after it) an ``error`` state; every other stage ``state=None`` with ``status`` ``"stale"``
        (computed earlier with other knobs) or ``"uncomputed"``. Runs nothing."""
        out = []
        live = self._live_failure()
        for i, st in enumerate(self._stages):
            op, a, b = st
            pv = self.stage_preview(i)
            state = None
            if live is not None and i >= live[0]:
                state = {"kind": "error", "message": str(live[1]), "ran": False, "valid": None, "reasons": []}
            elif pv["status"] == "ready":
                val = self._cache[i][1]
                state = inspect_result(val)
                valid, reasons = assess_validity(val)
                state.update(ran=True, valid=valid, reasons=reasons)
            out.append({"index": i, "op": op, "a": a, "b": b, "state": state,
                        "status": "error" if (state and state.get("kind") == "error") else pv["status"],
                        "bypass": _is_bypassed(st)})
        return out

    def add_stage(self, name, a=0.5, b=0.5):
        op = api.find_op(name)
        if op is None:
            raise KeyError(name)
        self.stages.append(_normalise_stage([op.name, float(a), float(b)]))     # canonical name (alias ok)
        self._notify_changed()
        return len(self.stages) - 1

    def remove_stage(self, i):
        del self.stages[i]
        self._invalidate(i)
        self._notify_changed()

    def move_stage(self, i, j):
        self.stages.insert(j, self.stages.pop(i))
        self._invalidate(min(i, j))
        self._notify_changed()

    def duplicate_stage(self, i):
        """Insert a copy of stage i right after it; return the new stage's index."""
        self.stages.insert(i + 1, _copy_stage(self.stages[i]))
        self._invalidate(i + 1)
        self._notify_changed()
        return i + 1

    def set_bypass(self, i, flag=True):
        """Switch stage *i* off (``True``: it passes its input through unchanged) or on again.

        Not a removal: the stage keeps its place and knobs. The flag is part of the cache key, so
        the stage and everything after it is recomputed. Returns the new flag."""
        st = self.stages[i]
        if not isinstance(st, _Stage):
            st = self.stages[i] = _normalise_stage(st)
        st.bypass = bool(flag)
        self._invalidate(i)
        self._notify_changed()
        return st.bypass

    def toggle_bypass(self, i):
        """Flip the bypass flag of stage *i*; returns the new flag."""
        return self.set_bypass(i, not _is_bypassed(self.stages[i]))

    def is_bypassed(self, i):
        return _is_bypassed(self.stages[i])

    def set_knobs(self, i, a=None, b=None):
        st = self.stages[i]
        if not isinstance(st, list):                 # belt and braces: never a tuple here
            st = self.stages[i] = _normalise_stage(st)
        if a is not None:
            st[1] = float(a)
        if b is not None:
            st[2] = float(b)
        self._invalidate(i)                          # stage i and later; earlier results stay
        self._notify_changed()

    def load_recipe(self, name):
        """Replace the pipeline with a named sample recipe (see `recipes`)."""
        st = recipes.stages(name)
        if st is None:
            raise KeyError(name)
        self.stages = [[op, float(a), float(b)] for (op, a, b) in st]

    def result_upto(self, idx):
        """The value after applying stages[0 .. idx] (idx = -1 -> the raw image).

        Reuses the longest cached prefix and computes only the remaining stages. A stage that
        raises leaves the earlier stages cached and re-raises the same error on the next call."""
        if self.image is None:
            return None
        if idx < 0 or not self.stages:
            return self.image
        self._ensure(idx)
        return self._cache[min(idx, len(self._stages) - 1)][1]

    def output(self):
        return self.result_upto(len(self.stages) - 1)

    def step_states(self):
        """Per-step state for step execution: for each stage, the op, its knobs and
        an inspection of the intermediate result after that stage. This is what a
        step-through debugger shows — the object/variable state at every step.

        Each state also carries ``ran`` (no exception), ``valid`` (True / False / None =
        not judged, see :func:`assess_validity`) and ``reasons``; a result with non-finite
        values is ``ran=True, valid=False`` — a warning, not an error.

        A stage that raises records an ``{"kind": "error"}`` state instead of
        aborting the whole list, so one bad stage does not blank the rest. The stages are
        walked forward once (each runs at most once; cached ones not at all)."""
        out = []
        err = None
        if self.image is not None and self.stages:
            try:
                self._ensure(len(self.stages) - 1)
            except Exception:                            # per-stage below says where it broke
                pass
        for i in range(len(self.stages)):
            op, a, b = self.stages[i]
            try:
                if err is not None:
                    raise err
                val = self.result_upto(i)
                state = inspect_result(val)
                valid, reasons = assess_validity(val)
                state.update(ran=True, valid=valid, reasons=reasons)
            except Exception as e:                       # this op failed on its input
                err = e if err is None else err
                state = {"kind": "error", "message": str(e), "ran": False, "valid": None, "reasons": []}
            out.append({"index": i, "op": op, "a": a, "b": b, "state": state,
                        "bypass": _is_bypassed(self.stages[i])})
        return out

    def stage_preview(self, i):
        """What the stage list may show for stage *i*, **without computing anything**.

        ``{"status", "thumb", "kind", "bypass"}``. ``status`` is ``"ready"`` (a valid cached result
        exists: *thumb* is its small uint8 RGB picture, or None for a table / scalar; *kind* says
        what it is), ``"stale"`` (it was computed before, but with other knobs / another image /
        another bypass: no picture is given, so an old one is never shown as if it were current) or
        ``"uncomputed"`` (never computed), or ``"evicted"`` (the knobs did not change but the full array was
        dropped to stay under the memory budget: the small thumbnail is STILL current and is given, the
        array is recomputed on demand). Only the small thumbnail is kept, never a copy of the array."""
        stages = self._stages
        if not 0 <= i < len(stages):
            raise IndexError(i)
        for k in [k for k in self._thumbs if k >= len(stages)]:
            del self._thumbs[k]
        key = _stage_key(stages[i])
        byp = _is_bypassed(stages[i])
        if self._is_fresh(i):
            rec = self._thumbs.get(i)
            if rec is None or rec[0] != self._img_ver or rec[1] != key:
                th, kind = _result_thumbnail(self._cache[i][1])
                rec = self._thumbs[i] = (self._img_ver, key, th, kind)
            return {"status": "ready", "thumb": rec[2], "kind": rec[3], "bypass": byp}
        if self._key_valid(i):                                  # value evicted for the budget, key current
            rec = self._thumbs.get(i)
            cur = rec is not None and rec[0] == self._img_ver and rec[1] == key
            return {"status": "evicted", "thumb": rec[2] if cur else None,
                    "kind": rec[3] if rec is not None else None, "bypass": byp}
        rec = self._thumbs.get(i)
        if rec is not None and rec[1][0] == key[0]:
            return {"status": "stale", "thumb": None, "kind": rec[3], "bypass": byp}
        return {"status": "uncomputed", "thumb": None, "kind": None, "bypass": byp}

    def stage_previews(self):
        """:meth:`stage_preview` for every stage (still computes nothing)."""
        return [self.stage_preview(i) for i in range(len(self._stages))]

    def thumb_bytes(self):
        """Bytes held by the thumbnail store (the small arrays only)."""
        return int(sum(r[2].nbytes for r in self._thumbs.values() if r[2] is not None))

    def run_variants(self, i, which, knobs):
        """Run stage *i* ALONE with each knob value in *knobs* (knob ``which`` = ``"a"`` | ``"b"``),
        starting from the cached output of stage *i-1*; the other knob keeps its current value.

        Returns ``[(value, None) | (None, exception), ...]``, one per knob value. Exactly one call of
        stage *i*'s op per value and none of any other stage (the prefix comes from the cache and is
        only computed if it is missing). The stage list and the cache are not touched, so the user's
        pipeline is exactly as it was. A bypassed stage cannot be varied (it runs nothing)."""
        stages = self._stages
        if self._image is None or not 0 <= i < len(stages):
            raise IndexError(i)
        if which not in ("a", "b"):
            raise ValueError("which must be 'a' or 'b', got %r" % (which,))
        if _is_bypassed(stages[i]):
            raise ValueError("stage %d is bypassed: switch it on to try its values" % (i + 1))
        active_before = any(not _is_bypassed(stages[k]) for k in range(i))
        prefix = self.result_upto(i - 1) if active_before else None
        policy, fast = api._policy(None), api._fast_on(None)
        out = []
        for kn in knobs:
            a, b = float(stages[i][1]), float(stages[i][2])
            if which == "a":
                a = float(kn)
            else:
                b = float(kn)
            try:
                base, norm, ops_ = api._prepare_pipeline(self._image, [(stages[i][0], a, b)], 0.5, 0.5, policy)
                start = prefix if active_before else base
                steps = api._pipeline_steps(start, norm, ops_, True, policy, fast, entry=not active_before)
                out.append((next(steps), None))
            except Exception as e:                       # one bad candidate does not blank the others
                out.append((None, e))
        return out

    # -- pinned snapshots (Studio slice 3) ----------------------------------- #
    def _current_input_ref(self):
        """The reference (path + sha256) of the current input file, or None when the input is not a file.
        Cached per (path, image version): the file is hashed once, not on every refresh."""
        if not self.input_path:
            return None
        c = self._in_ref_cache
        if c is not None and c[0] == self.input_path and c[1] == self._img_ver:
            return c[2]
        try:
            ref = input_reference(self.input_path, self._image)
        except OSError:
            ref = None
        self._in_ref_cache = (self.input_path, self._img_ver, ref)
        return ref

    def pin(self, note="", display=None):
        """Freeze the current pipeline and its final output as a :class:`PinnedSnapshot` (appended;
        past :data:`MAX_PINS` the oldest is dropped and kept in :attr:`last_dropped_pin`)."""
        if self._image is None:
            raise ValueError("there is no image to pin")
        out = self.output()                              # may raise: a pipeline that fails cannot be pinned
        p = PinnedSnapshot(self._stages, self._current_input_ref(), display, note, self._img_ver)
        p.freeze(out)
        self.last_dropped_pin = None
        self.pins.append(p)
        while len(self.pins) > MAX_PINS:
            self.last_dropped_pin = self.pins.pop(0)
        return p

    def drop_pin(self, k):
        """Remove and return the pinned snapshot at position *k*."""
        return self.pins.pop(k)

    def diff_pin(self, pin):
        """What changed between *pin* (A) and the current pipeline (B): see :func:`diff_pipelines`."""
        cur = self._current_input_ref()
        if pin.input and cur:
            changed = pin.input.get("sha256") != cur.get("sha256")
        else:
            changed = pin.img_ver != self._img_ver       # no file to compare: a new image object counts
        return diff_pipelines(pin.stages, self._stages, pin.input, cur, input_changed=changed)

    def recompute_pins(self):
        """Recompute every pinned output from its stages and the CURRENT image (arrays are not saved).

        Fail-closed: if the snapshot knows the input file it was made from and the current input file
        is a different one, nothing is computed (``pin.error`` says why); a pipeline that fails sets
        ``pin.error`` too. The pin is kept either way, so the Problems list can say "cannot recompute"."""
        cur = self._current_input_ref()
        for p in self.pins:
            p.error = None
            if p.input and cur and p.input.get("sha256") != cur.get("sha256"):
                p.array, p.error = None, "the input image is not the one this snapshot was made from"
                continue
            try:
                if self._image is None:
                    raise ValueError("there is no input image")
                m = PipelineModel(self._image)
                m.stages = p.stage_copies()
                out = m.output()
            except Exception as e:
                p.array, p.error = None, truncate(e, 160)
                continue
            p.freeze(out)
            p.img_ver = self._img_ver

    def step_times(self):
        """Per-stage wall-clock in ms, aligned with self.stages: the cost of that stage's own
        (last) computation, kept with its cached result — O(n), no stage is run twice. A stage
        that raised (and the ones after it) records None."""
        if self.image is None or not self.stages:
            return []
        try:
            self._ensure(len(self.stages) - 1)
        except Exception:
            pass
        return [self._cache[i][2] if i < len(self._cache) else None for i in range(len(self.stages))]

    def ops_string(self):
        return ",".join(s[0] for s in self.stages)

    def export_python(self):
        lines = ["import fullseye, numpy as np", "", "def pipeline(frame):",
                 "    return fullseye.run_pipeline(frame, ["]
        for st in self.stages:
            name, a, b = st
            if _is_bypassed(st):                   # switched off: the script must equal the model output
                lines.append(f"        # bypassed: {name}")
                continue
            # full precision (repr), not %.3f: the exported script must run the SAME
            # pipeline as the editor (a 0.12345 knob used to become 0.123 silently)
            lines.append(f"        ({name!r}, {a!r}, {b!r}),")
        lines += ["    ])"]
        return "\n".join(lines) + "\n"

    def export_standalone(self, input_path=None, sample=None):
        """Runnable script: ``pipeline(frame)`` + ``main()`` that reads the input, runs it,
        saves the result and prints where (P-02, 2026-11-12).

        Input: ``sample`` = a bundled sample-image name (read from the bundle, no path needed);
        ``"__demo__"`` = Studio's synthetic demo (regenerated inline); otherwise the script
        takes the input image as its first argument and prints a usage line (exit 2) without
        one.  ``input_path`` is only used to name the file in a comment -- its directory is
        never written into the script (no local paths in what people share)."""
        head = self.export_python().replace("import fullseye, numpy as np",
                                            "import os, sys\nimport fullseye, numpy as np", 1)
        if sample == "__demo__":
            load = ["    n = 256   # Studio's synthetic demo scene",
                    "    y, x = np.mgrid[0:n, 0:n]",
                    "    img = 0.5 + 0.3 * np.sin(x / 18.0) * np.cos(y / 22.0)",
                    "    img[n // 5: n // 3, n // 5: n // 2] = 0.95",
                    "    img[(y - 3 * n // 4) ** 2 + (x - n // 3) ** 2 < (n // 10) ** 2] = 0.1",
                    "    img = np.clip(img, 0, 1)"]
            out_arg, usage = "args[0] if args else", "[OUTPUT_IMAGE]"
        elif sample:
            load = ["    import sample_images   # ships with fullseye",
                    "    img = sample_images.load(%r)" % str(sample)]
            out_arg, usage = "args[0] if args else", "[OUTPUT_IMAGE]"
        else:
            note = ("   # Studio had: %s" % os.path.basename(str(input_path))) if input_path else ""
            load = ["    if not args:",
                    "        print('usage: %s INPUT_IMAGE [OUTPUT_IMAGE]' % os.path.basename(sys.argv[0]), file=sys.stderr)",
                    "        return 2",
                    "    img = fullseye.read_image(args[0])" + note]
            out_arg, usage = "args[1] if len(args) > 1 else", "INPUT_IMAGE [OUTPUT_IMAGE]"
        body = ["", "", "def main(args):", *load,
                "    result = pipeline(img)",
                "    out = %s 'pipeline_result.png'" % out_arg,
                "    try:",
                "        fullseye.write_image(out, result)",
                "    except Exception:   # not image-shaped (e.g. a region list): keep the numbers instead",
                "        out = os.path.splitext(out)[0] + '.npy'",
                "        np.save(out, np.asarray(result))",
                "    print(out)",
                "    return 0",
                "", "",
                'if __name__ == "__main__":',
                "    raise SystemExit(main(sys.argv[1:]))"]
        return head + "\n".join(body) + "\n"

    def to_dict(self):
        # a stage is [op, a, b]; a bypassed one adds a 4th element true (key written only when on,
        # so a file without bypass is byte-identical to what older versions wrote)
        d = {"fullseye_pipeline": 1,
             "stages": [[st[0], st[1], st[2]] + ([True] if _is_bypassed(st) else []) for st in self.stages]}
        if self.directives:                          # key only when used: old files stay byte-identical
            d["directives"] = list(self.directives)
        if self.kept_input_ref is not None:          # Keep は全キーを原文どおり保持する。Preserve every key exactly.
            d["input"] = dict(self.kept_input_ref)
        elif self.input_path:                        # the input reference (path as given + sha256 of the file)
            try:
                d["input"] = input_reference(self.input_path, self.image)
            except OSError:
                pass                                 # unreadable input: save the pipeline without a reference
        if self.pins:                                # key only when used: old files stay byte-identical
            d["pinned"] = [p.to_dict() for p in self.pins]
        return d

    def load_dict(self, d, recompute_pins=True):
        """Replace the pipeline from a saved dict.

        The payload is validated into a temporary list first (see
        :func:`validate_pipeline_dict` / :func:`validate_directives` / :func:`validate_pinned`), so a
        malformed file raises :class:`ValueError` and leaves the current pipeline untouched.
        Pinned snapshots are restored without their arrays and recomputed from the current image
        (``recompute_pins=False``: the caller does it once the right image is loaded)."""
        stages = validate_pipeline_dict(d)
        directives = validate_directives(d)
        pinned = validate_pinned(d)
        self.stages = stages
        self.directives = directives
        self.input_ref = _valid_input_ref(d.get("input"))    # a malformed "input" is ignored, never fatal
        self.kept_input_ref = None                    # 新しい pipeline は自身の参照を持つ。It owns its reference.
        self.pins = [PinnedSnapshot(p["stages"], p["input"], p["display"], p["note"], self._img_ver)
                     for p in pinned]
        self.last_dropped_pin = None
        if recompute_pins and self.pins:
            self.recompute_pins()


class PerceptionModel:
    """Headless logic for the Studio v14 perception panel.

    Given frame A (Studio's current image) and a second loaded frame B, render a
    colourised view of a two-frame perception op (optical flow, moving-region
    overlay, stereo depth, stereo terrain). Qt-free -> unit-testable."""

    MODES = ("optical flow", "motion overlay", "stereo depth", "stereo terrain")

    def __init__(self, frame_b=None):
        self.frame_b = None if frame_b is None else np.asarray(frame_b)

    def set_frame_b(self, arr):
        self.frame_b = None if arr is None else np.asarray(arr)

    @staticmethod
    def _frame(arr, which):
        """One perception input on the facade's contract: float64 in [0,1], finite.

        ★2026-11-05 (external audit F2, sibling; nary-guard): both frames used to be cast with
        ``np.asarray(x, np.float64)`` -- a uint8 frame B stayed 0..255 next to a [0,1] frame A,
        and optical flow / stereo depth came back silently different (max colour difference 1.0 /
        0.96 against the same frames as float), and a NaN frame gave a NaN picture. The integer
        rule is :func:`api._contract_dtype` under the process policy (``FULLSEYE_ON_ERROR`` /
        strict: ``"raise"`` refuses, otherwise ``/255`` for uint8 and a ledger record), exactly as
        ``fullseye.apply`` treats every input of an n-ary op.
        """
        v = np.asarray(arr)
        if v.dtype.kind not in "biuf":
            raise TypeError("frame %s must be a real numeric image, got dtype %s" % (which, v.dtype))
        srt = "color" if v.ndim == 3 else "image"
        v = np.asarray(api._contract_dtype(v, api._NaryInput("studio_perception", srt, "image"),
                                           api._policy(None)), np.float64)
        if v.size and not np.isfinite(v).all():
            raise ValueError("frame %s contains NaN or infinity; clean or mask it first" % which)
        return v

    def view(self, mode, frame_a):
        """Return an (H, W, 3) RGB visualization for *mode*. Raises ValueError if a
        second frame is missing or the two frames disagree in size."""
        if frame_a is None:
            raise ValueError("no frame A (load or generate an image first)")
        a = imgio.ensure_gray(self._frame(frame_a, "A"))
        if self.frame_b is None:
            raise ValueError("load a second frame (B) first")
        b = imgio.ensure_gray(self._frame(self.frame_b, "B"))
        if a.shape != b.shape:
            raise ValueError("frame A %s and B %s must be the same size" % (a.shape, b.shape))
        if mode == "optical flow":
            u, v = flow.optical_flow_lk(a, b, levels=3)
            return imgio.colorize_flow(u, v)
        if mode == "motion overlay":
            u, v = flow.optical_flow_lk(a, b, levels=3)
            thr = max(0.5, float(motion.frame_motion_energy(u, v)))
            mask, _ = motion.motion_segments(u, v, threshold=thr, min_area=20)
            return imgio.overlay_mask(a, mask, color=(1.0, 0.25, 0.0))
        if mode == "stereo depth":
            disp = stereo.disparity_map(a, b, max_disp=16, block=9)
            depth = stereo.depth_from_disparity(disp, focal=100.0, baseline=0.1)
            return imgio.colorize_depth(depth)
        if mode == "stereo terrain":
            disp = stereo.disparity_map(a, b, max_disp=16, block=9)
            depth = stereo.depth_from_disparity(disp, focal=100.0, baseline=0.1)
            pts = stereo.reproject_to_points(depth, fx=100.0, fy=100.0)
            world = np.stack([pts[:, 0], pts[:, 2], -pts[:, 1]], axis=1)
            grid, _ = terrain.elevation_map(world, cell=0.5, agg="max")
            return imgio.colorize_height(terrain.fill_gaps(grid))
        raise ValueError("unknown perception mode: %r" % (mode,))


def demo_image(n=256):
    """A synthetic scene with edges, blobs and gradients to play with."""
    y, x = np.mgrid[0:n, 0:n]
    img = 0.5 + 0.3 * np.sin(x / 18.0) * np.cos(y / 22.0)
    img[n // 5: n // 3, n // 5: n // 2] = 0.95            # bright block
    img[(y - 3 * n // 4) ** 2 + (x - n // 3) ** 2 < (n // 10) ** 2] = 0.1   # dark disk
    return np.clip(img, 0, 1)


def histogram_image(arr, bins=64, w=256, h=64):
    """Render the intensity histogram of a [0,1] image as a (h, w) gray image with
    bars (headless -- used by the Studio's histogram panel, testable on its own)."""
    a = np.asarray(arr, np.float64)
    a = a[np.isfinite(a)]
    out = np.zeros((h, w), np.float64)
    if a.size == 0:
        return out
    hist, _ = np.histogram(np.clip(a, 0, 1), bins=bins, range=(0, 1))
    if hist.max() > 0:
        hist = hist / hist.max()
    for i in range(bins):
        col0 = int(i * w / bins)
        col1 = int((i + 1) * w / bins)
        top = int((1 - hist[i]) * (h - 1))
        out[top:h, col0:max(col1, col0 + 1)] = 1.0
    return out


def inspect_result(val):
    """Sort-aware inspection of a pipeline result -- the Studio's variable / image /
    region checker. Returns a dict of human-readable fields (headless, testable)."""
    if isinstance(val, np.ndarray) and val.size == 0:
        return {"kind": "empty", "shape": tuple(int(s) for s in val.shape), "dtype": str(val.dtype)}
    if _is_flow2d(val):
        # ★2026-10-03: (2, h, w) を "color" と判定し、描けずに**前の画像が残って**いた。
        sp = np.hypot(val[0], val[1])
        fin = np.isfinite(sp)
        return {"kind": "flow2d", "shape": tuple(int(s) for s in val.shape), "dtype": str(val.dtype),
                "speed_max": round(float(np.max(sp[fin])), 4) if fin.any() else float("nan"),
                "speed_mean": round(float(np.mean(sp[fin])), 4) if fin.any() else float("nan"),
                "nonfinite": int((~fin).sum())}
    if isinstance(val, np.ndarray) and val.ndim in (2, 3):
        fin = np.isfinite(val)
        cplx = val.dtype.kind == "c"
        # ★2026-10-03: 複素数は虚部を黙って捨てた min/max を出していた。|z| で数える
        num = np.abs(val) if cplx else val
        kind = "color" if val.ndim == 3 else ("region" if not cplx and _is_binary(val) else "image")
        d = {"kind": kind, "shape": tuple(int(s) for s in val.shape), "dtype": str(val.dtype),
             "min": round(float(np.nanmin(num)), 4) if fin.any() else float("nan"),
             "max": round(float(np.nanmax(num)), 4) if fin.any() else float("nan"),
             "mean": round(float(np.nanmean(num)), 4) if fin.any() else float("nan"),
             "nonfinite": int((~fin).sum())}
        if cplx:
            d["values"] = "|z| (complex)"
        if kind == "region":
            from scipy import ndimage
            m = val > 0.5
            lab, n = ndimage.label(m, structure=np.ones((3, 3), int))
            d["regions"] = int(n)
            d["area_px"] = int(m.sum())
            d["area_fraction"] = round(float(m.mean()), 4)
            if n:
                sizes = ndimage.sum(np.ones_like(lab, float), lab, range(1, n + 1))
                d["largest_region_px"] = int(sizes.max())
        return d
    if isinstance(val, dict) and "cs" in val:
        return {"kind": "contour", "n_contours": int(len(val.get("cs", [])))}
    # ★2026-10-03: dict は中身に関係なく「輪郭 0 本」と表示していた。台帳の op(~1,700 本)の大半は
    #   {"distance": …, "t": …} のような表を返すので、全部「輪郭 0 本」に見えていた。
    #   輪郭(``cs`` を持つ)以外は**表**として、欄ごとに何が入っているかを出す。
    if isinstance(val, dict):
        return {"kind": "table", "n_fields": len(val),
                "fields": {str(k): _describe_value(v) for k, v in list(val.items())[:24]}}
    if val is None:
        return {"kind": "none"}
    if isinstance(val, (tuple, list)) and not (len(val) and np.isscalar(val[0]) and len(val) == 1):
        return {"kind": "tuple", "n_items": len(val), "items": [_describe_value(v) for v in list(val)[:12]]}
    arr = np.asarray(val)
    # ★2026-10-03: 空の配列は「先頭の値」を取りに行って IndexError、4 次元以上は先頭の 1 値を
    #   スカラーとして見せていた(台帳の op を Studio から走らせて踏んだ)。
    if arr.size == 0:
        return {"kind": "empty", "shape": tuple(int(s) for s in arr.shape), "dtype": str(arr.dtype)}
    if arr.ndim >= 3:
        return {"kind": "array", "shape": tuple(int(s) for s in arr.shape), "dtype": str(arr.dtype),
                "summary": _describe_value(arr)}
    if arr.dtype.kind in "biufc" and arr.size >= 1 and arr.ndim <= 1 and arr.size > 1:
        return {"kind": "series", "length": int(arr.size), "summary": _describe_value(arr)}
    try:
        return {"kind": "feature", "value": round(float(arr.reshape(-1)[0]), 6)}
    except (TypeError, ValueError):
        return {"kind": "object", "type": type(val).__name__}


def _is_flow2d(val) -> bool:
    """``(2, h, w)`` の実数配列 = 変位・速度の場(``pivops.FLOW2D_SHAPE``)。

    ``(2, w, 3)`` は 2 行の RGB 画像とも読めるので、最後の軸が 3 か 4 なら画像側に倒す。
    """
    return (isinstance(val, np.ndarray) and val.ndim == 3 and val.shape[0] == 2
            and val.shape[1] >= 2 and val.shape[2] >= 2 and val.shape[2] not in (3, 4)
            and val.dtype.kind in "biuf")


#: 表の中で横軸として使う欄の名前(この順に探す)
_X_FIELDS = ("t", "time", "x", "s", "freq", "f", "frequency", "r", "radius", "k", "lag", "n")


def result_preview(val, max_px=640):
    """そのままでは画像にならない結果を、**見て読める絵**にする(Qt 不要・テスト可能)。

    返りは ``{"image": (h, w) か (h, w, 3) の [0, 1] 配列, "note": 1 行の説明}`` か、
    描きようが無ければ ``None``。

    * ``flow2d`` ``(2, h, w)`` → 色相図(向き)の上に矢印図(MATLAB の quiver)
    * ``(h, w, 4)`` → 白地に合成した RGB、``(h, w, 1)`` → 濃淡
    * 複素数の 2-D → 絶対値
    * 1-D の数列 → 折れ線(MATLAB の plot(y))
    * 表(dict)→ 同じ長さの数値の 1-D 欄を重ねて折れ線。横軸は ``t`` / ``x`` / ``freq`` …
      の欄があればそれ、無ければ番号

    ★2026-10-03: 台帳の op(~1,700 本)の多くは系列や表を返すのに、結果ビューは
    「Nothing to display」としか言えなかった。
    """
    try:
        if _is_flow2d(val):
            import pivops
            f = np.nan_to_num(np.asarray(val, dtype=np.float64))
            h, w = f.shape[1:]
            up = int(max(2, min(16, max_px // max(h, w))))
            if not np.any(f):
                return {"image": np.full((h * up, w * up, 3), 0.5),
                        "note": tr("flow2d %d×%d: zero everywhere (no motion)") % (h, w)}
            wheel = pivops.piv_flow_to_rgbimage(f).repeat(up, 0).repeat(up, 1)
            img = pivops.piv_quiver(f, upsample=up, background=0.35 + 0.65 * wheel)
            sp = np.hypot(f[0], f[1])
            return {"image": img, "note": tr("flow2d %d×%d: hue = direction, brightness = speed; the longest "
                                             "arrow is 0.9 × the spacing (max speed %s)")
                    % (h, w, fmt_num(sp.max(), 4))}
        if isinstance(val, np.ndarray) and val.ndim == 3 and val.shape[2] == 4:
            a = np.clip(np.nan_to_num(val.astype(np.float64)), 0, 1)
            al = a[..., 3:4]
            return {"image": a[..., :3] * al + (1.0 - al), "note": tr("RGBA composited over white")}
        if isinstance(val, np.ndarray) and val.ndim == 3 and val.shape[2] == 1:
            return {"image": np.clip(np.nan_to_num(val[..., 0].astype(np.float64)), 0, 1),
                    "note": tr("single channel shown as grey")}
        if isinstance(val, np.ndarray) and val.ndim == 2 and val.dtype.kind == "c":
            m = np.abs(val)
            top = float(m.max()) or 1.0
            return {"image": m / top, "note": tr("complex values: |z| divided by its maximum %s") % fmt_num(top, 4)}
        import examplefig
        arr = None
        if not isinstance(val, dict):
            try:
                arr = np.asarray(val)
            except Exception:                               # noqa: BLE001
                arr = None
        if arr is not None and arr.ndim == 1 and arr.size >= 2 and arr.dtype.kind in "biuf":
            y = arr.astype(np.float64)
            ok = np.isfinite(y)
            if ok.sum() < 2:
                return None
            x = np.arange(y.size, dtype=np.float64)
            img = examplefig.render_plot([("", x[ok], y[ok])], xlabel="index", title="series ×%d" % y.size)
            return {"image": img, "note": tr("1-D series of %d points as a line (%d non-finite points left out)")
                    % (y.size, int((~ok).sum()))}
        if isinstance(val, dict) and "cs" not in val:
            cols = {}
            for k, v in val.items():
                a = np.asarray(v) if isinstance(v, (np.ndarray, list, tuple)) else None
                if a is not None and a.ndim == 1 and a.size >= 2 and a.dtype.kind in "biuf":
                    cols[str(k)] = a.astype(np.float64)
            if not cols:
                return None
            # いちばん多い長さの欄だけを同じグラフに載せる
            lens = [c.size for c in cols.values()]
            n = max(set(lens), key=lens.count)
            cols = {k: c for k, c in cols.items() if c.size == n}
            xname = next((k for k in _X_FIELDS if k in cols), None)
            x = cols.pop(xname) if xname else np.arange(n, dtype=np.float64)
            if not cols:                                      # 横軸の欄しか無い
                cols, xname, x = {xname: x}, None, np.arange(n, dtype=np.float64)
            series = []
            for k, y in list(cols.items())[:5]:
                ok = np.isfinite(x) & np.isfinite(y)
                if ok.sum() >= 2:
                    series.append((k, x[ok], y[ok]))
            if not series:
                return None
            img = examplefig.render_plot(series, xlabel=xname or "index",
                                         title="table: " + ", ".join(k for k, _, _ in series))
            more = len(cols) - len(series)
            return {"image": img, "note": tr("%d 1-D columns of the table (length %d) as lines") % (len(series), n)
                    + (tr(" (%d more left out)") % more if more > 0 else "")}
    except Exception as exc:                                  # noqa: BLE001
        return {"image": None, "note": "preview failed: %s" % truncate(exc, 120)}
    return None


# --------------------------------------------------------------------------- #
# 台帳 op を Studio から走らせる(2026-10-03)。
# Studio が走らせられたのは 2-D の進化 op(a/b ノブ)だけで、台帳の ~1,700 op は
# ヘルプの表を読めても**押して試す手段が無かった**(「CLI から実行してください」)。
# 部品は opassist にある: param_spec(引数の型)/ sample_input(合成の見本)。
# --------------------------------------------------------------------------- #

#: 「いまの画像」を渡してよい入力の型(2-D の配列として意味が通るもの)
_IMAGE_SORTS = frozenset({"image2d", "image", "gray", "depth", "mask", "region", "rgb",
                          "labels2d", "normalmap", "complex2d"})

#: 文字にできない見本の値(行列・辞書)を欄に置くときの印。消して書けば自分の値になる
SAMPLE_TOKEN = "<sample>"

#: データ入力の入手元(表示名は tr で訳す)
LEDGER_SOURCES = ("sample (synthetic)", "current image", "last result", "CSV file…")


def csv_table(path):
    """Read a CSV as the ledger table representation, without changing the file."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or any(not str(x).strip() for x in reader.fieldnames):
            raise ValueError("CSV needs a non-empty header row")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("CSV column names must be unique")
        rows = list(reader)
    if not rows:
        raise ValueError("CSV contains no data rows")
    return {name: np.asarray([row[name] for row in rows], dtype=object)
            for name in reader.fieldnames}


def csv_header_signature(columns):
    """Stable signature: column count plus sorted names (row values/path are excluded)."""
    names = sorted(str(x) for x in columns)
    raw = json.dumps({"count": len(names), "columns": names}, ensure_ascii=False,
                     separators=(",", ":"))
    return "%d:%s" % (len(names), hashlib.sha256(raw.encode("utf-8")).hexdigest())


def gauge_rr_data_check(table, mapping):
    """Return a human check summary; reject missing/unbalanced gauge R&R data."""
    chosen = {p: mapping.get(p) for p in ("part", "operator", "value")}
    absent = [p for p, c in chosen.items() if not c or c not in table]
    if absent:
        raise ValueError("[gauge_rr:column_assignment_missing] %s" %
                         (tr("Column assignment missing for: %s") % ", ".join(absent)))
    cols = {p: np.asarray(table[c], dtype=object).reshape(-1) for p, c in chosen.items()}
    missing = {p: int(sum(str(v).strip() == "" for v in a)) for p, a in cols.items()}
    bad = ["%s=%d" % (p, n) for p, n in missing.items() if n]
    if bad:
        raise ValueError("[gauge_rr:missing_values] %s" %
                         (tr("Missing values: %s") % ", ".join(bad)))
    counts = {}
    for part, operator in zip(cols["part"], cols["operator"]):
        key = (str(part), str(operator)); counts[key] = counts.get(key, 0) + 1
    expected = max(set(counts.values()), key=lambda n: (list(counts.values()).count(n), n))
    unequal = [(p, o, n) for (p, o), n in sorted(counts.items()) if n != expected]
    if unequal:
        groups = ", ".join("part=%s / operator=%s (%d)" % x for x in unequal)
        raise ValueError("[gauge_rr:unequal_repeats] %s" %
                         (tr("Unequal repeats per part x operator group; expected %d: %s")
                          % (expected, groups)))
    return (tr("%d rows; part: %d distinct; operator: %d distinct; value: 0 missing; "
               "%d repeats per part x operator group")
            % (len(cols["part"]), len(set(cols["part"])), len(set(cols["operator"])), expected))


def ledger_op_names():
    """台帳の全 op 名(並べ替え済み)。"""
    import fullseye as fs
    return sorted(n for n in dir(fs.ledger) if not n.startswith("_"))


def parse_ledger_param(spec, text):
    """フォームの 1 欄の文字列を、引数の値にする。空欄は既定値。

    ``kind`` は opassist.param_spec の分類(number / int / bool / choice / text)。
    ``container`` が列(``form != "scalar"``)なら ``"1, 2, 3"`` を tuple にする。
    ``None`` と書けば None。読めない値は ValueError(**黙って既定値に戻さない** ——
    入れた値が効いていないのに結果だけ出ると、学生は値が効いたと思う)。
    """
    s = ("" if text is None else str(text)).strip()
    if s == "":
        return spec.get("default")
    if s.lower() == "none":
        return None
    kind = spec.get("kind")
    form = (spec.get("container") or {}).get("form", "scalar")
    if form not in ("scalar", "data") and kind in ("number", "int", "bool", "text"):
        parts = [p.strip() for p in s.strip("()[]").split(",") if p.strip()]
        conv = {"int": int, "bool": lambda v: v.lower() in ("1", "true", "yes"),
                "text": str}.get(kind, float)
        try:
            return tuple(conv(p) for p in parts)
        except ValueError:
            raise ValueError("%s: expected a list like '1, 2, 3', got %r" % (spec["name"], text))
    try:
        if kind == "int":
            return int(s)
        if kind == "number":
            return float(s)
        if kind == "bool":
            return s.lower() in ("1", "true", "yes", "on")
    except ValueError:
        raise ValueError("%s: expected %s, got %r" % (spec["name"], kind, text))
    return s


def ledger_call_code(op, data_names, kwargs):
    """同じことをする 1 行の Python(MATLAB のコマンド履歴に当たる)。

    既定値と同じ引数は書かない(読む人が「何を変えたか」だけ見えるように)。
    """
    def show(v):
        if isinstance(v, np.ndarray) or isinstance(v, dict):
            return "<%s>" % _describe_value(v)              # 中身は出さない(1 行に収まらない)
        return repr(v)
    args = list(data_names) + ["%s=%s" % (k, show(v)) for k, v in kwargs.items()]
    return "import fullseye as fs\nresult = fs.ledger.%s(%s)" % (op, ", ".join(args))


def run_ledger_op(op, data, kwargs):
    """台帳 op を 1 回走らせる。返りは ``(結果, 秒)``。例外はそのまま上げる。"""
    import time as _time

    import fullseye as fs
    fn = getattr(fs.ledger, op)
    t0 = _time.perf_counter()
    out = fn(*data, **kwargs)
    return out, _time.perf_counter() - t0


def ledger_script(op, inputs, kwargs, sample_kw=(), image_path=None, csv_path=None):
    """窓で走らせた 1 回を、**そのまま走るスクリプト**にする(エディタへ差し込む・コピーする用)。

    ``inputs`` はデータ入力ごとの ``(名前, 入手元)``。入手元は ``"sample"``(合成の見本。
    ``opassist.sample_input`` で作り直す)/ ``"image"``(Studio で開いている画像。パスが
    分かればそれを読む)/ ``"result"``(直前の行の ``result``。op を繋いだ履歴はこの名前で続く)。
    ``sample_kw`` は値を見本から取った引数(行列や辞書 —— 文字にすると読み戻せない)。

    返りは ``import`` の行と本体を改行でつないだ文字列。差し込む側は ``import`` の行だけを
    文書の先頭に寄せる(:func:`split_script_imports`)。
    """
    sample_kw = set(sample_kw)
    need_sample = any(src == "sample" for _, src in inputs) or bool(sample_kw)
    need_csv = any(src == "csv" for _, src in inputs)
    head = (["import csv"] if need_csv else []) + ["import fullseye as fs"] \
        + (["import opassist"] if need_sample else [])
    body = []
    if need_sample:
        body.append("_data, _kw = opassist.sample_input(%r)   # synthetic sample: replace with your data" % op)
    names = []
    for k, (name, src) in enumerate(inputs):
        if src == "sample":
            body.append("%s = _data[%d]" % (name, k))
            names.append(name)
        elif src == "image":
            path = image_path or "your_image.png"
            body.append("img = fs.read_image(%r)" % path.replace("\\", "/"))
            names.append("img")
        elif src == "csv":
            path = (csv_path or "your_table.csv").replace("\\", "/")
            body.extend([
                "with open(%r, encoding='utf-8-sig', newline='') as _f:" % path,
                "    _rows = list(csv.DictReader(_f))",
                "table = {name: [row[name] for row in _rows] for name in _rows[0]}",
            ])
            names.append("table")
        else:
            names.append("result")
    args = names + [("%s=_kw[%r]" % (k, k)) if k in sample_kw else ("%s=%r" % (k, v))
                    for k, v in kwargs.items()]
    body.append("result = fs.ledger.%s(%s)" % (op, ", ".join(args)))
    return "\n".join(head + body)


def split_script_imports(text):
    """スクリプトを ``(import の行の並び, 本体)`` に分ける。"""
    imports, body = [], []
    for ln in text.splitlines():
        (imports if ln.startswith(("import ", "from ")) and not body else body).append(ln)
    return imports, "\n".join(body)


def merge_script_into(doc, cursor_pos, text):
    """文書 ``doc`` の ``cursor_pos`` に ``text`` を差し込んだ結果と、新しいカーソル位置。

    ``import`` の行は、文書に**まだ無いものだけ**を先頭に足す(同じ import が増えていかない)。
    本体はカーソルの位置に、前後を改行で区切って入れる。
    """
    imports, body = split_script_imports(text)
    have = set(doc.splitlines())
    add = [ln for ln in imports if ln not in have]
    pre = "\n".join(add) + "\n" if add else ""
    cursor_pos = max(0, min(int(cursor_pos), len(doc)))
    before, after = doc[:cursor_pos], doc[cursor_pos:]
    if before and not before.endswith("\n"):
        body = "\n" + body
    ins = body + ("\n" if not body.endswith("\n") else "")
    new = pre + before + ins + after
    return new, len(pre) + len(before) + len(ins)


def ledger_call_template(op):
    """エディタの補完で入れる呼び出しの形: データ引数と必須引数を並べ、カーソルを最初の空欄へ。

    返りは ``(文字列, カーソルの位置)``。例 ``dem_slope(dem, cell_size=)`` → ``=`` の直後。
    必須でない引数は書かない(既定値で走る —— 書き足すのは窓かヘルプを見てから)。
    """
    try:
        import opassist
        specs = opassist.param_spec(op)
    except Exception:                                   # noqa: BLE001 — 形が分からなければ括弧だけ
        return op + "()", len(op) + 1
    parts = []
    for s in specs:
        if s.get("kind") == "data":
            parts.append(s["name"])
        elif s.get("required"):
            parts.append(s["name"] + "=")
    text = "%s(%s)" % (op, ", ".join(parts))
    import re
    m = re.search(r"=(?=[,)])", text)                   # 最初の空欄(必須引数の = の直後)
    if m:
        return text, m.end()
    return text, (len(text) if parts else len(text) - 1)  # 空欄が無ければ末尾 / 引数なしは括弧の中


def editor_completions(line_before_cursor, limit=60):
    """Python エディタの補完候補: ``fs.ledger.<途中>`` なら台帳の op、``fs.<途中>`` なら facade の名前。

    返りは ``(打ちかけの語, 候補の並び, 種類)``。種類は ``"ledger"`` / ``"facade"`` / ``None``。
    前方一致を先に、含むものを後に並べる(``quiv`` → ``piv_quiver``)。
    """
    import re
    m = re.search(r"\b(fs\.ledger|fs)\.([A-Za-z_][A-Za-z0-9_]*)?$", line_before_cursor)
    if not m:
        return "", [], None
    which, word = m.group(1), (m.group(2) or "")
    import fullseye as fs
    if which == "fs.ledger":
        pool, kind = ledger_op_names(), "ledger"
    else:
        pool, kind = sorted(n for n in dir(fs) if not n.startswith("_")), "facade"
    w = word.lower()
    head = [n for n in pool if n.lower().startswith(w)]
    rest = [n for n in pool if w and w in n.lower() and not n.lower().startswith(w)]
    return word, (head + rest)[:limit], kind


def _describe_value(v) -> str:
    """表の 1 欄を 1 行で: 配列は形・型・値域、数はその値、入れ子は件数(Inspector 用)。"""
    if isinstance(v, np.ndarray):
        if v.size == 0:
            return "array %s (empty)" % fmt_shape(v.shape)
        if v.dtype.kind in "biuf":
            fin = np.isfinite(v)
            rng = "[%s, %s]" % (fmt_num(np.min(v[fin])), fmt_num(np.max(v[fin]))) if fin.any() else "[non-finite]"
            nf = int(v.size - np.count_nonzero(fin))
            return "array %s %s %s%s" % (fmt_shape(v.shape), v.dtype, rng,
                                         " (%d non-finite)" % nf if nf else "")   # NaN / Inf are never hidden
        if v.dtype.kind == "c":
            return "array %s complex |max| %s" % (fmt_shape(v.shape), fmt_num(np.abs(v).max()))
        return "array %s %s" % (fmt_shape(v.shape), v.dtype)
    if isinstance(v, (bool, np.bool_)):
        return str(bool(v))
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return "%.6g" % float(v)
    if isinstance(v, complex):
        return "%s%+sj" % (fmt_num(v.real, 6), fmt_num(v.imag, 6))
    if isinstance(v, dict):
        return "dict (%d keys)" % len(v)
    if isinstance(v, (tuple, list)):
        return "%s of %d" % (type(v).__name__, len(v))
    if isinstance(v, str):
        return v if len(v) <= 60 else v[:57] + "..."
    return type(v).__name__


def image_info_summary(d):
    """One-line status-bar summary of a pipeline result (shape / dtype / value range).

    Always-visible orientation about what is on screen, complementing the fuller
    Inspector panel. Headless + testable (mirrors inspect_result's dict)."""
    k = d.get("kind")
    if k in ("image", "color", "region"):
        shp = "×".join(str(v) for v in d.get("shape", ()))
        out = "%s %s [%.3g, %.3g]" % (shp, d.get("dtype", "?"), d.get("min"), d.get("max"))
        if k == "region":
            out += " · %d obj" % d.get("regions", 0)
        if d.get("nonfinite"):
            out += " · %d non-finite" % d["nonfinite"]
        return out
    if k == "flow2d":
        shp = "×".join(str(v) for v in d.get("shape", ()))
        out = "flow2d %s · |v| max %s mean %s" % (shp, d.get("speed_max"), d.get("speed_mean"))
        if d.get("nonfinite"):
            out += " · %d non-finite" % d["nonfinite"]
        return out
    if k == "feature":
        return "scalar = %s" % d.get("value")
    if k == "contour":
        return "contours ×%d" % d.get("n_contours", 0)
    if k == "table":
        keys = list(d.get("fields", {}))
        return "table · %d fields: %s%s" % (d.get("n_fields", 0), ", ".join(keys[:6]), "…" if len(keys) > 6 else "")
    if k == "tuple":
        return "tuple of %d" % d.get("n_items", 0)
    if k == "object":
        return "object · %s" % d.get("type", "?")
    if k == "series":
        return "series ×%d · %s" % (d.get("length", 0), d.get("summary", ""))
    if k == "array":
        return d.get("summary", "array")
    if k == "empty":
        return "empty array %s" % "×".join(str(v) for v in d.get("shape", ()))
    return "no image"


#: 画像として開く拡張子(imgio.load が読めるもの。OpenCV → raster → Pillow の順に試す)
IMAGE_FILE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".pgm", ".ppm", ".pnm", ".pbm",
                   ".pfm", ".gif", ".jp2")
#: 3-D ビューアで開く拡張子: 点群・メッシュ・3DGS(.ply/.splat)・医用ボリューム。``.tif`` は画像側(2-D が普通)。
MODEL3D_FILE_EXTS = (".ply", ".splat", ".pcd", ".xyz", ".pts", ".asc", ".obj", ".stl", ".off", ".npz",
                     ".nii", ".gz", ".nrrd", ".nhdr", ".mha", ".mhd", ".dcm",
                     ".glb", ".gltf", ".las", ".laz", ".urdf", ".mjcf", ".bvh", ".swc")
#: 文書ビューアで開く拡張子(Qt の標準の描画器: Markdown = QTextBrowser、SVG = QSvgRenderer)
DOCUMENT_FILE_EXTS = (".md", ".markdown", ".svg")
#: 音声の窓で開く拡張子(dsp.read_audio: WAV は stdlib、他は soundfile が要る)
AUDIO_FILE_EXTS = (".wav", ".mp3", ".flac", ".ogg", ".oga", ".m4a", ".aac", ".aif", ".aiff")


def _audio_view_data(x, rate, win=1024, floor_db=-80.0, width=900):
    """音声の窓の中身(headless): スペクトログラム(dB、最大 = 0 dB、床 floor_db)と波形の包絡(画素の列ごとの最小・最大)。

    Returns:
        ``spec_db`` (F, T)、``freqs`` [Hz]、``times`` [s]、``env_min`` / ``env_max`` (width,)、
        ``info``(標本化周波数・長さ・ピーク・RMS)。
    """
    import dsp
    x = np.asarray(x, np.float64).ravel()
    if x.size == 0:
        raise ValueError("audio: 0 samples")
    w = int(min(win, max(16, 2 ** int(np.floor(np.log2(max(x.size, 16)))))))
    f, t, S = dsp.spectrogram(x, rate=float(rate), win=w, hop=w // 4)
    db = 20.0 * np.log10(np.maximum(S, 1e-12))
    db = np.maximum(db - db.max(), float(floor_db))
    edges = np.linspace(0, x.size, int(width) + 1).astype(int)
    env_min = np.array([x[a:max(b, a + 1)].min() for a, b in zip(edges[:-1], edges[1:])])
    env_max = np.array([x[a:max(b, a + 1)].max() for a, b in zip(edges[:-1], edges[1:])])
    info = {"rate": "%g Hz" % float(rate), "duration": "%.3f s" % (x.size / float(rate)), "samples": int(x.size),
            "peak": fmt_num(float(np.abs(x).max()), 4), "rms": fmt_num(float(np.sqrt(np.mean(x * x))), 4),
            "window": "%d samples (hop %d)" % (w, w // 4)}
    return {"spec_db": db, "freqs": f, "times": t, "env_min": env_min, "env_max": env_max, "info": info}


def _events_kind(path):
    """.txt / .csv / .npy / .npz がイベントカメラの (x, y, t, p) か(先頭だけ読んで判定)。"""
    import motionio
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".txt", ".csv"):
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                head = [ln for _, ln in zip(range(400), f)]
            first = head[0] if head else ""
            if any(ch.isalpha() for ch in first.replace("e-", "").replace("e+", "")):
                hdr = [h.strip().lower() for h in first.replace(",", " ").split()]
                return all(any(a in hdr for a in al) for al in motionio._ALIASES.values())
            A = np.loadtxt(head, delimiter="," if "," in first else None, ndmin=2)
        elif ext == ".npz":
            with np.load(path, allow_pickle=False) as z:
                keys = list(z.keys())
            return all(any(a in keys for a in al) for al in motionio._ALIASES.values())
        else:
            A = np.load(path, mmap_mode="r", allow_pickle=False)
            if A.dtype.names:
                return all(any(a in A.dtype.names for a in al) for al in motionio._ALIASES.values())
            A = np.asarray(A[:400])
        if A.ndim != 2 or A.shape[1] != 4:
            return False
        motionio._guess_columns(np.asarray(A, np.float64))
        return True
    except Exception:                                           # 推定できない = イベントではない
        return False


def _robot_xml_kind(path):
    """.xml の根の要素で MJCF(``<mujoco>``)/ URDF(``<robot>``)を見分ける。それ以外は None(先頭 8 KB だけ読む)。"""
    try:
        with open(path, "rb") as f:
            head = f.read(8192).decode("utf-8", "replace")
    except OSError:
        return None
    import re as _re
    m = _re.search(r"<\s*([A-Za-z_][\w.-]*)", _re.sub(r"<\?.*?\?>|<!--.*?-->", "", head, flags=_re.S))
    tag = m.group(1).lower() if m else ""
    return "mjcf" if tag == "mujoco" else "urdf" if tag == "robot" else None
#: 動画の立方体(Tools ▸ Video cube)で開く拡張子。アニメーション GIF もこちら(1 コマの GIF は画像)。
VIDEO_FILE_EXTS = (".mp4", ".avi", ".mov", ".mkv", ".webm", ".hdf", ".h5", ".hdf5")


def _is_animated_gif(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return int(getattr(im, "n_frames", 1)) > 1
    except Exception:                                         # 読めない GIF は画像側で理由を出す
        return False


def _npy_kind(path):
    """.npy を形で振り分ける: (N, 3) / (N, 6) = 点群 → 3-D、2-D = 画像、3-D = ボリューム → 3-D、他 = other。"""
    try:
        a = np.load(path, mmap_mode="r", allow_pickle=False)
    except Exception:
        return "other"
    if a.ndim == 2 and a.shape[1] in (3, 6) and a.shape[0] > 8:
        return "models3d"
    if a.ndim == 2 or (a.ndim == 3 and a.shape[2] in (3, 4)):
        return "arrays"
    if a.ndim == 3:
        return "models3d"
    return "other"


def _classify_dropped_paths(paths):
    """ドラッグ・アンド・ドロップされたパスを種類で分ける(headless、順序は保つ)。

    フォルダは**直下の画像**に展開する(名前順)。返り値 ``{"images", "scripts", "pipelines", "other"}``。
    ``scripts`` = ``.py``(Python エディタのタブで開く)、``pipelines`` = ``.json``(パイプラインとして開く)、
    ``models3d`` = 点群・メッシュ・3DGS・ボリューム・glTF・LAS/LAZ・MJCF/URDF(3-D ビューア)、``videos`` = 動画・アニメーション GIF・HDF の
    スタック(動画の立方体)、``arrays`` = 2-D の .npy(画像としてパイプラインの入力に)、``events`` = イベントカメラ
    の (x, y, t, p)(極性つきのコマにして動画の立方体)、``documents`` = Markdown / SVG(文書ビューア)、
    ``audio`` = 音声(波形 + スペクトログラム)。"""
    out = {"images": [], "scripts": [], "pipelines": [], "models3d": [], "videos": [], "arrays": [], "events": [],
           "documents": [], "audio": [], "other": []}
    for p in paths or []:
        p = os.fspath(p)
        if os.path.isdir(p):
            try:
                kids = sorted(os.listdir(p))
            except OSError:
                out["other"].append(p)
                continue
            out["images"].extend(os.path.join(p, k) for k in kids
                                 if os.path.splitext(k)[1].lower() in IMAGE_FILE_EXTS
                                 and os.path.isfile(os.path.join(p, k)))
            continue
        ext = os.path.splitext(p)[1].lower()
        if ext == ".gif" and _is_animated_gif(p):
            key = "videos"
        elif ext in (".txt", ".csv", ".npy", ".npz") and _events_kind(p):
            key = "events"
        elif ext == ".npy":
            key = _npy_kind(p)
        elif ext in DOCUMENT_FILE_EXTS:
            key = "documents"
        elif ext in AUDIO_FILE_EXTS:
            key = "audio"
        elif ext == ".xml":
            key = "models3d" if _robot_xml_kind(p) else "other"
        else:
            key = ("images" if ext in IMAGE_FILE_EXTS else "scripts" if ext in (".py", ".pyw")
                   else "pipelines" if ext == ".json" else "models3d" if ext in MODEL3D_FILE_EXTS
                   else "videos" if ext in VIDEO_FILE_EXTS else "other")
        out[key].append(p)
    return out


#: ★ヘルプの「開けるファイル」表の正本(2026-10-03、ユーザー指摘「ヘルプにも機能として書いておいたほうがいい」)。
#: 各行 = (分類キー, 何で開くか, 拡張子, 補足)。文字列は英語 = ``tr`` のキー。拡張子は**上の定数から引く**ので
#: 定数に足せば表にも出る。表から漏れた拡張子・分類と違う行は tests/test_studio_dragdrop_formats.py の門が落とす。
_ROBOT_MODEL_EXTS = (".xml", ".urdf", ".mjcf")
_SPLAT_EXTS = (".splat", ".ply")
_VOLUME_EXTS = (".nii", ".gz", ".nrrd", ".nhdr", ".mha", ".mhd", ".dcm")
_SCENE_EXTS = (".glb", ".gltf", ".las", ".laz")
_MOTION_EXTS = (".bvh", ".swc")
_MESH_EXTS = tuple(e for e in MODEL3D_FILE_EXTS
                   if e not in _VOLUME_EXTS + _SCENE_EXTS + _MOTION_EXTS + _ROBOT_MODEL_EXTS + (".splat",))


def _drop_format_rows():
    """ドラッグ・アンド・ドロップ(と File ▸ Open)で開けるファイルの一覧。ヘルプの表と門が使う(headless)。"""
    return [
        ("images", "Image viewer", IMAGE_FILE_EXTS,
         "List, zoom, pixel values, histogram, 'Use as pipeline input'. A folder opens the images directly inside "
         "it; a single-frame GIF is an image."),
        ("scripts", "Python editor (one tab per file)", (".py", ".pyw"), ""),
        ("pipelines", "Pipeline (replaces the current one)", (".json",), ""),
        ("models3d", "3-D viewer: point clouds and meshes", _MESH_EXTS,
         "ASCII and binary both: PLY (ASCII / binary little- and big-endian), STL (ASCII / binary), "
         "PCD (ASCII / binary / binary_compressed)."),
        ("models3d", "3-D viewer: 3-D Gaussian splats", _SPLAT_EXTS,
         "A PLY with f_dc / opacity / scale / rot is recognised from its header. Colour = SH DC term; "
         "splats with opacity < 0.05 are hidden."),
        ("models3d", "3-D viewer: medical volumes", _VOLUME_EXTS, "Needs SimpleITK (or nibabel / pydicom)."),
        ("models3d", "3-D viewer: glTF scenes and LiDAR", _SCENE_EXTS,
         "glTF needs pygltflib; LAS needs laspy (LAZ also lazrs or laszip). LAS colours are used when present."),
        ("models3d", "3-D viewer: robot models (MJCF / URDF)", _ROBOT_MODEL_EXTS,
         ".xml only when its root element is <mujoco> or <robot>. Needs mujoco (and open3d for the geom meshes)."),
        ("models3d", "3-D viewer: motion capture (BVH) and neuron morphology (SWC)", _MOTION_EXTS,
         "BVH: joint paths coloured by time. SWC: coloured by compartment type."),
        ("videos", "Video cube", VIDEO_FILE_EXTS + (".gif",), "An animated GIF opens here; HDF5 stacks too."),
        ("events", "Event camera: frames in the video cube", (".txt", ".csv", ".npy", ".npz"),
         "Recognised from the content: four columns x, y, t, p (header names, or inferred from the values)."),
        ("arrays", "NumPy array", (".npy",),
         "2-D or (H, W, 3|4): pipeline input image. (N, 3|6): point cloud. Other 3-D: volume."),
        ("documents", "Document viewer", DOCUMENT_FILE_EXTS, "Markdown is rendered; SVG is drawn."),
        ("audio", "Audio window", AUDIO_FILE_EXTS,
         "Waveform, spectrogram (dB) and playback. Formats other than WAV need soundfile."),
        ("player", "Robot player", _ROBOT_MODEL_EXTS + (".npy",),
         "Drop a robot model together with a qpos trajectory .npy of shape (T, nq): slider + play."),
    ]


def _drop_formats_html():
    """ヘルプの「開けるファイル」表(HTML)。現在の UI 言語で(未訳は英語)。"""
    import html as _h
    rows = []
    for _key, what, exts, note in _drop_format_rows():
        rows.append("<tr><td><b>%s</b></td><td><code>%s</code></td><td>%s</td></tr>"
                    % (_h.escape(tr(what)), _h.escape(" ".join(exts)), _h.escape(tr(note)) if note else ""))
    return ("<h3>%s</h3><p>%s</p><table border='1' cellspacing='0' cellpadding='4'>"
            "<tr><th>%s</th><th>%s</th><th>%s</th></tr>%s</table>"
            % (_h.escape(tr("Files you can open")),
               _h.escape(tr("Drop files or folders onto the main window (or open them from the File menu). "
                            "Several files at once open several windows.")),
               _h.escape(tr("Opens in")), _h.escape(tr("Extensions")), _h.escape(tr("Notes")), "".join(rows)))


def _viewer_image_info(arr, path=None):
    """画像ビューアの情報欄(headless): 大きさ・チャンネル・値域・平均・標準偏差・ファイルの大きさ。"""
    a = np.asarray(arr)
    h, w = a.shape[:2]
    ch = 1 if a.ndim == 2 else int(a.shape[2])
    fin = np.isfinite(a)
    d = {"size": "%d × %d" % (w, h), "channels": ch, "dtype": str(a.dtype),
         "min": fmt_num(np.min(a[fin]), 4) if fin.any() else "nan",
         "max": fmt_num(np.max(a[fin]), 4) if fin.any() else "nan",
         "mean": fmt_num(np.mean(a[fin]), 4) if fin.any() else "nan",
         "std": fmt_num(np.std(a[fin]), 4) if fin.any() else "nan"}
    if path:
        try:
            d["file"] = "%s (%.1f KB)" % (os.path.basename(path), os.path.getsize(path) / 1024.0)
        except OSError:
            d["file"] = os.path.basename(path)
    return d


def _viewer_pixel_text(arr, x, y):
    """カーソルの下の画素(headless)。x = 列、y = 行(画素の中心が整数)。範囲外は空文字。

    値は [0, 1] のまま出し、8 bit の段数(×255)も添える(元の画像の数字と照合できるように)。"""
    a = np.asarray(arr)
    c, r = int(math.floor(x + 0.5)), int(math.floor(y + 0.5))
    if not (0 <= r < a.shape[0] and 0 <= c < a.shape[1]):
        return ""
    v = a[r, c]
    if np.ndim(v) == 0:
        return "x=%d  y=%d   value %.4f  (8-bit %d)" % (c, r, float(v), int(round(float(v) * 255)))
    vals = [float(t) for t in np.ravel(v)[:4]]
    names = "RGBA"[:len(vals)]
    return "x=%d  y=%d   " % (c, r) + "  ".join("%s %.4f" % (n, t) for n, t in zip(names, vals)) \
        + "  (8-bit %s)" % ",".join(str(int(round(t * 255))) for t in vals)


def _viewer_histogram(arr, bins=64):
    """ヒストグラム(headless): チャンネルごとの度数 ``(C, bins)`` と範囲 [0, 1] の端。"""
    a = np.asarray(arr, np.float64)
    chans = [a] if a.ndim == 2 else [a[..., i] for i in range(min(a.shape[2], 3))]
    edges = np.linspace(0.0, 1.0, int(bins) + 1)
    counts = np.array([np.histogram(np.clip(c[np.isfinite(c)], 0, 1), bins=edges)[0] for c in chans])
    return counts, edges


def format_inspection(d):
    lines = []
    for k, v in d.items():
        if isinstance(v, dict):                                 # 表の欄は 1 欄 1 行に字下げ
            lines.append(f"{k}:")
            lines.extend(f"  {kk}: {vv}" for kk, vv in v.items())
        elif isinstance(v, list):
            lines.append(f"{k}:")
            lines.extend(f"  [{i}] {vv}" for i, vv in enumerate(v))
        else:
            lines.append(f"{k}: {v}")
    return "\n".join(lines)


def fmt_num(x, decimals=3):
    """Compact number for list rows / status text: integral floats print as ints
    (``12.0 -> '12'``), others to *decimals* places; non-numbers pass through."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    if not math.isfinite(v):
        return str(v)
    if abs(v - round(v)) < 1e-9 and abs(v) < 1e12:
        return "%d" % int(round(v))
    return "%.*f" % (decimals, v)


def fmt_shape(shape):
    """``(64, 64) -> '64×64'`` (a tuple repr is noise in a one-line row)."""
    try:
        return "×".join(str(int(s)) for s in shape)
    except (TypeError, ValueError):
        return str(shape)


def step_summary(st):
    """One-line state summary for a step's result (for the pipeline/step list).

    Floats are rounded to 3 decimals and tuples rendered as ``H×W`` so a row reads
    ``image 64×64 mean=0.412`` rather than ``image (64, 64) mean=0.41234``."""
    k = st.get("kind")
    if k in ("image", "color"):
        return f"{k} {fmt_shape(st['shape'])} mean={fmt_num(st['mean'])}"
    if k == "region":
        return f"region: {st['regions']} obj, area={fmt_num(st['area_fraction'])}"
    if k == "feature":
        return f"feature = {fmt_num(st['value'])}"
    if k == "contour":
        return f"contour x{st['n_contours']}"
    if k == "error":
        return "ERROR: " + str(st.get("message", ""))[:48]
    return str(k)


def stage_knob_text(name, a, b):
    """Knob text for a pipeline row, in DISPLAY units when the op has a spec:
    ``gaussian`` -> ``blur σ=1.08 px, b=–``; a generic op -> ``a=0.50, b=0.50``.
    Headless (no Qt) so the row format is unit-testable."""
    specs = param_specs.spec_for(name)
    parts = []
    for letter, knob in (("a", a), ("b", b)):
        sp = specs[letter]
        kind = sp.get("kind")
        if kind == "unused":
            parts.append("%s=–" % letter)
        elif param_specs.is_generic(sp):
            parts.append("%s=%.2f" % (letter, float(knob)))
        else:
            lab = tr(sp.get("label")) if sp.get("label") else letter
            parts.append("%s=%s" % (lab, param_specs.format_display(sp, float(knob))))
    return ", ".join(parts)


def _stretch(val, vmin, vmax):
    """Linear map of *val* so that ``vmin`` -> 0 and ``vmax`` -> 1 (float64; non-finite -> 0 / 1 / 0)."""
    a = np.asarray(val, np.float64)
    span = float(vmax) - float(vmin)
    if not (math.isfinite(span) and span > 0):
        span = 1.0
    return np.nan_to_num((a - float(vmin)) / span, nan=0.0, posinf=1.0, neginf=0.0)


def apply_display(val, mode, base=None, draw=None, vmin=None, vmax=None):
    """Map a 2-D result to an RGB image for the chosen display mode: 'gray', any
    false-colour palette name, 'shaded relief', 'height (color)', or 'region overlay'
    (blend a binary region onto *base* — HDevelop dev_display of a region on the
    current image). *draw* (optional) is the HDevelop dev_set_draw/dev_set_color/
    dev_set_line_width style {mode:'fill'|'margin', color, line_width, alpha} for the
    region overlay; None = the default amber fill. Non-2-D or already-color results
    are returned unchanged. *vmin* / *vmax* (both given) fix the display range: the value
    is stretched so ``vmin`` -> black and ``vmax`` -> white BEFORE the mode is applied, which is
    how several pictures (the knob strip, the A / B panes) are shown on one common scale; a
    binary region in 'region overlay' mode is left alone. (Headless, testable.)"""
    if (vmin is not None and vmax is not None and isinstance(val, np.ndarray) and val.dtype.kind in "biuf"
            and (val.ndim == 2 or (val.ndim == 3 and val.shape[2] == 3))
            and not (mode == "region overlay" and val.ndim == 2 and _is_binary(val))):
        val = _stretch(val, vmin, vmax)
    if not isinstance(val, np.ndarray) or val.ndim != 2:
        return val
    if mode == "region overlay":
        if _is_binary(val) and isinstance(base, np.ndarray) and base.shape[:2] == val.shape:
            d = draw or {}
            return imgio.overlay_mask(base, val, color=d.get("color", (0.96, 0.62, 0.14)),
                                      alpha=d.get("alpha", 0.5), mode=d.get("mode", "fill"),
                                      line_width=d.get("line_width", 1))
        return val                        # not a region, or no matching base -> raw
    if mode in ("gray", None):
        return val
    if mode == "shaded relief":
        return imgio.shaded_relief(val)
    if mode == "height (color)":
        return imgio.colorize_height(val, name="terrain")
    if mode in imgio.COLORMAPS:
        return imgio.apply_cmap(val, name=mode)
    return val


# --------------------------------------------------------------------------- #
# Studio slice 3 (Qt-free helpers): candidate knob values for the strip, one shared display range,
# the A / B difference image, the "what changed" list, and the view-sync group.
# --------------------------------------------------------------------------- #
def shared_display_range(*arrays):
    """``(lo, hi)``: the finite min / max over every ndarray given (non-arrays are skipped), so several
    pictures can be shown on ONE scale. ``None`` when there is nothing to measure; a flat input gives
    ``(lo, lo + 1)``."""
    lo, hi = math.inf, -math.inf
    for a in arrays:
        if not isinstance(a, np.ndarray) or a.dtype.kind not in "biuf" or a.size == 0:
            continue
        f = a[np.isfinite(a)] if a.dtype.kind == "f" else a
        if f.size:
            lo, hi = min(lo, float(f.min())), max(hi, float(f.max()))
    if not math.isfinite(lo):
        return None
    return (lo, hi) if hi > lo else (lo, lo + 1.0)


def crop_roi(val, roi):
    """The part of *val* (a 2-D / 3-channel picture) inside the region of interest ``(x0, y0, x1, y1)``
    (pixel columns / rows, clipped to the picture); *val* itself when there is no region, no picture or the
    region misses it."""
    if roi is None or not isinstance(val, np.ndarray) or val.ndim not in (2, 3):
        return val
    x0, y0, x1, y1 = roi
    h, w = val.shape[:2]
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(w, int(x1)), min(h, int(y1))
    if x1 - x0 < 1 or y1 - y0 < 1:
        return val
    return val[y0:y1, x0:x1]


def _window_values(cur, delta, half, lo, hi):
    """``2 * half + 1`` values ``cur + o * delta`` around *cur* (``o`` = -half .. half), the whole row
    slid by whole steps (so *cur* itself stays in it) when one end would leave ``[lo, hi]``, and any
    value that still sticks out dropped: a knob at its end still gets a full strip where the range allows."""
    eps = 1e-9 * max(1.0, abs(delta))
    offs = list(range(-half, half + 1))
    while cur + offs[0] * delta < lo - eps and cur + (offs[-1] + 1) * delta <= hi + eps:
        offs = [o + 1 for o in offs]
    while cur + offs[-1] * delta > hi + eps and cur + (offs[0] - 1) * delta >= lo - eps:
        offs = [o - 1 for o in offs]
    return [cur + o * delta for o in offs if lo - eps <= cur + o * delta <= hi + eps]


def knob_candidates(spec, knob, n=3):
    """Knob values to try around *knob* (0..1) for a knob with param spec *spec*: the list the knob strip shows.

    ``n`` is 3 or 5 (anything else is 3). Returns ``[{"knob", "text", "current"}, ...]`` in ascending
    order, ``text`` being the value in the knob's own unit. Continuous knob: steps of the spec's
    ``step`` or 1/10 of its range, whichever is larger (geometric steps when the spec maps on a
    log scale); int: whole steps; choice: the neighbouring choices; bool: both. Never outside the
    allowed range (the window slides back in); an unused knob has no candidates. The entry marked
    ``current`` carries the knob exactly as it is."""
    PS = param_specs
    spec = spec or PS.GENERIC_FLOAT
    kind = spec.get("kind", "float")
    n = 5 if int(n) >= 5 else 3
    half = n // 2
    try:
        k0 = float(knob)
    except (TypeError, ValueError):
        k0 = 0.0
    k0 = min(1.0, max(0.0, k0)) if math.isfinite(k0) else 0.0
    if kind == "unused":
        return []
    if kind == "bool":
        cur = bool(PS.knob_to_display(spec, k0))
        ks = [0.0, 1.0]
        return [{"knob": (k0 if bool(PS.knob_to_display(spec, k)) == cur else k),
                 "text": PS.format_display(spec, k), "current": bool(PS.knob_to_display(spec, k)) == cur}
                for k in ks]
    if kind in ("choice", "int"):
        lo, hi = int(spec.get("min", 0)), int(spec.get("max", 0))
        d = int(PS.knob_to_display(spec, k0))
        step = 1 if kind == "choice" else max(1, int(round((hi - lo) / 10.0)))
        vals = sorted({int(round(v)) for v in _window_values(d, step, half, lo, hi)})
        items = [(v, k0 if v == d else PS.display_to_knob(spec, v)) for v in vals]
    else:
        lo, hi = float(spec.get("min", 0.0)), float(spec.get("max", 1.0))
        d = float(PS.knob_to_display(spec, k0))
        if spec.get("map") == "log" and lo > 0 and hi > 0:
            u0, ulo, uhi = math.log(d), math.log(lo), math.log(hi)
            delta = (uhi - ulo) / 10.0
            vals = [math.exp(u) for u in _window_values(u0, delta, half, ulo, uhi)]
        else:
            delta = max(float(spec.get("step") or 0.001), abs(hi - lo) / 10.0)
            vals = _window_values(d, delta, half, min(lo, hi), max(lo, hi))
        items = [(v, k0 if abs(v - d) <= 1e-12 * max(1.0, abs(d)) else PS.display_to_knob(spec, v))
                 for v in vals]
    out, seen = [], set()
    for _v, kn in items:
        key = round(kn, 9)
        if key in seen:
            continue
        seen.add(key)
        out.append({"knob": kn, "text": PS.format_display(spec, kn), "current": abs(kn - k0) <= 1e-12})
    return out


def _gray2d(a):
    """A float64 ``(h, w)`` view of an image for differencing (a 3-channel image -> luminance)."""
    a = np.asarray(a, np.float64)
    return a if a.ndim == 2 else imgio.ensure_gray(a)


def difference_image(a, b, kind="absolute"):
    """The picture of how *b* differs from *a*, as an RGB float image in [0, 1] plus its scale.

    ``kind``: ``"absolute"`` |b - a| on a sequential map; ``"signed"`` b - a on a symmetric diverging
    map (zero is the neutral middle, + and - are mirror images); ``"ratio"`` log2(b / a) on the same
    diverging map (doubling and halving are mirror images; pixels where a is 0 or a value is not finite
    are left black). Returns ``{"image", "scale", "kind"}`` where ``scale`` is the value at the end of
    the colour bar. Raises :class:`ValueError` when the two are not same-size pictures (fail-closed)."""
    if not (isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and a.dtype.kind in "biuf"
            and b.dtype.kind in "biuf"):
        raise ValueError("no picture to compare")
    if a.shape != b.shape:
        raise ValueError("A %s and B %s differ in size" % (fmt_shape(a.shape), fmt_shape(b.shape)))
    ga, gb = _gray2d(a), _gray2d(b)
    if kind == "absolute":
        d = np.abs(gb - ga)
        m = float(np.max(d[np.isfinite(d)])) if np.isfinite(d).any() else 0.0
        t = d / m if m > 0 else np.zeros_like(d)
        return {"image": imgio.apply_cmap(np.clip(t, 0, 1), name="inferno", vmin=0.0, vmax=1.0),
                "scale": m, "kind": kind}
    if kind == "signed":
        d = gb - ga
    elif kind == "ratio":
        with np.errstate(divide="ignore", invalid="ignore"):
            d = np.log2(gb / ga)
        d[~np.isfinite(d)] = np.nan
    else:
        raise ValueError("unknown difference kind %r" % (kind,))
    fin = np.isfinite(d)
    m = float(np.max(np.abs(d[fin]))) if fin.any() else 0.0
    t = d / m if m > 0 else np.zeros_like(d)
    img = imgio.apply_cmap(np.clip(t, -1, 1), name="coolwarm", vmin=-1.0, vmax=1.0, invalid=(0, 0, 0))
    return {"image": img, "scale": m, "kind": kind}


def _knob_text_for(spec, knob):
    """A knob value in its own unit ('1.38 px'); a plain number for a knob without a spec."""
    return param_specs.format_display(spec, float(knob))


def diff_pipelines(old, new, old_input=None, new_input=None, input_changed=None):
    """What changed from the stage list *old* (A) to *new* (B), as an ordered list of entries.

    The two lists are aligned by operator name (``difflib``), so an inserted or removed stage does not
    make every later stage look edited. Entries, in order of position: ``input`` (first), then per
    position ``knob`` (old -> new in the knob's unit; an unused knob is skipped, it changes nothing),
    ``bypass`` (switched off / on again), ``removed`` and ``added``. Each entry is
    ``{"kind", "index", "op", "knob", "old", "new", "text"}``; ``index`` is 1-based (a removed stage
    counts in A, the others in B). *input_changed* None = compare the two input references by sha256."""
    import difflib
    out = []
    if input_changed is None:
        input_changed = bool(old_input and new_input and old_input.get("sha256") != new_input.get("sha256"))
    if input_changed:
        def _name(r):
            return re.split(r"[\\/]", str(r["path"]))[-1] if r else tr("(unnamed image)")
        o, n = _name(old_input), _name(new_input)
        out.append({"kind": "input", "index": 0, "op": None, "knob": None, "old": o, "new": n,
                    "text": tr("input changed: %s \u2192 %s") % (o, n)})
    ops_o = [str(s[0]) for s in old]
    ops_n = [str(s[0]) for s in new]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ops_o, ops_n, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                so, sn, j = old[i1 + k], new[j1 + k], j1 + k
                op = str(sn[0])
                specs = param_specs.spec_for(op)
                for letter, ix in (("a", 1), ("b", 2)):
                    sp = specs[letter]
                    if sp.get("kind") == "unused" or abs(float(so[ix]) - float(sn[ix])) <= 1e-12:
                        continue
                    ot, nt = _knob_text_for(sp, so[ix]), _knob_text_for(sp, sn[ix])
                    out.append({"kind": "knob", "index": j + 1, "op": op, "knob": letter, "old": ot, "new": nt,
                                "text": tr("stage %d (%s) %s: %s \u2192 %s")
                                % (j + 1, op, sp.get("label") or letter, ot, nt)})
                if _is_bypassed(so) != _is_bypassed(sn):
                    on = _is_bypassed(sn)
                    out.append({"kind": "bypass", "index": j + 1, "op": op, "knob": None,
                                "old": not on, "new": on,
                                "text": tr("stage %d (%s): bypassed") % (j + 1, op) if on
                                else tr("stage %d (%s): switched on again") % (j + 1, op)})
        else:
            for i in range(i1, i2):
                op = ops_o[i]
                out.append({"kind": "removed", "index": i + 1, "op": op, "knob": None, "old": None, "new": None,
                            "text": tr("removed: stage %d %s (%s)")
                            % (i + 1, op, stage_knob_text(op, old[i][1], old[i][2]))})
            for j in range(j1, j2):
                op = ops_n[j]
                out.append({"kind": "added", "index": j + 1, "op": op, "knob": None, "old": None, "new": None,
                            "text": tr("added: stage %d %s (%s)")
                            % (j + 1, op, stage_knob_text(op, new[j][1], new[j][2]))})
    return out


class ViewSyncGroup:
    """Several image views that move together: a zoom, a pan or a fit in any member is replayed
    in all the others (same scale and scroll offsets), and a hover in one puts a crosshair at the same
    IMAGE coordinate in the others. Qt-free: the members are duck-typed (``sync_state()``,
    ``sync_apply(state, full)``, ``sync_cursor(pos)``), and a guard flag keeps a replay from echoing back,
    so one wheel event is exactly one ``setTransform`` on each other member."""

    def __init__(self):
        self._members = []
        self._busy = False

    @property
    def members(self):
        return list(self._members)

    def add(self, view):
        if view not in self._members:
            self._members.append(view)
        view._sync_group = self
        return view

    def remove(self, view):
        if view in self._members:
            self._members.remove(view)
        if getattr(view, "_sync_group", None) is self:
            view._sync_group = None
        for m in self._members:                      # the departed member's crosshair must not stay behind
            m.sync_cursor(None)
        view.sync_cursor(None)

    def notify_view(self, src, full=True):
        """*src* moved: replay its state in the others (``full`` False: scroll offsets only)."""
        if self._busy or src not in self._members:
            return
        self._busy = True
        try:
            st = src.sync_state()
            for m in list(self._members):
                if m is not src:
                    m.sync_apply(st, full)
        finally:
            self._busy = False

    def notify_cursor(self, src, pos):
        """The cursor is over image coordinate *pos* ``(x, y)`` in *src* (None: it left)."""
        if self._busy or src not in self._members:
            return
        self._busy = True
        try:
            for m in list(self._members):
                if m is not src:
                    m.sync_cursor(pos)
        finally:
            self._busy = False


def _downsample_grid(hm, max_side=140):
    """Downsample a height map for a 3-D surface (headless, testable)."""
    h = np.asarray(hm, np.float64)
    if not np.isfinite(h).all():
        fill = float(np.nanmin(h[np.isfinite(h)])) if np.isfinite(h).any() else 0.0
        h = np.where(np.isfinite(h), h, fill)
    ry = max(1, h.shape[0] // max_side)
    rx = max(1, h.shape[1] // max_side)
    return h[::ry, ::rx]


# Colour schemes live in studio_theme.py, by ROLE (2026-11-12 decision: ① Instrument is the
# default dark scheme, ③ Machine panel the light one; red / amber / green are state colours only).
# The old constant NAMES stay for other code / branches that read them; their VALUES now come
# from the default scheme. Code in this file asks for a role at the moment it paints (_C), so a
# scheme switch reaches every part (per-widget sheets, painted gutters, icons, highlighters).
import weakref as _weakref                     # noqa: E402
import studio_theme                            # noqa: E402
import studio_panels                           # noqa: E402  (panel bar, dock <-> separate window, saved layout)

_LEGACY = studio_theme.legacy_constants(studio_theme.PALETTES[studio_theme.DEFAULT_THEME])
NAVY_0, NAVY_1, NAVY_2 = _LEGACY["NAVY_0"], _LEGACY["NAVY_1"], _LEGACY["NAVY_2"]
LINE = _LEGACY["LINE"]
TEXT, MUTED = _LEGACY["TEXT"], _LEGACY["MUTED"]
TEAL, TEAL_HI = _LEGACY["TEAL"], _LEGACY["TEAL_HI"]
AMBER = _LEGACY["AMBER"]
INK = _LEGACY["INK"]


def _C(role):
    """The active scheme's colour for one role (studio_theme.ROLES). KeyError for an unknown role."""
    return studio_theme.colour(role)


#: Everything themed after it was built: re-filled / re-drawn on a scheme switch.
_THEMED = {"styles": [], "icons": [], "highlighters": _weakref.WeakSet(), "surrounds": _weakref.WeakSet()}


def _themed_style(widget, template):
    """A per-widget style sheet written with {role} placeholders (studio_theme.fill)."""
    widget.setStyleSheet(studio_theme.fill(template))
    _THEMED["styles"].append((_weakref.ref(widget), template))


def _themed_icon(target, name, role="text"):
    """A line icon (``_icon``) drawn in a role colour; redrawn when the scheme changes."""
    from PySide6 import QtGui, QtCore   # noqa: PLC0415
    target.setIcon(_icon(QtGui, QtCore, name, _C(role)))
    _THEMED["icons"].append((_weakref.ref(target), name, role))


def _surround_view(view):
    """The ground around an image: neutral grey (chroma 0) in every scheme."""
    from PySide6 import QtGui   # noqa: PLC0415
    view.setBackgroundBrush(QtGui.QColor(_C("surround")))
    _THEMED["surrounds"].add(view)


#: old Navy / Teal hex in generated help HTML -> role (themed when the page is shown)
_HTML_HEX = {"#f5a524": "title", "#8b91a0": "muted", "#22d3bf": "accent_hi", "#17b8a6": "accent",
             "#12141b": "chrome", "#2c313f": "line"}
_HTML_HEX_RE = re.compile("|".join(re.escape(h) for h in _HTML_HEX), re.I)


def _themed_html(html):
    """Help pages are generated with fixed colours (their tests pin the text); show them in the scheme."""
    return _HTML_HEX_RE.sub(lambda m: _C(_HTML_HEX[m.group(0).lower()]), html or "")


def _refresh_themed():
    """Re-apply every themed style / icon / highlighter / image ground. Dead widgets are dropped."""
    from PySide6 import QtGui, QtCore   # noqa: PLC0415
    keep = []
    for ref, template in _THEMED["styles"]:
        w = ref()
        if w is None:
            continue
        try:
            w.setStyleSheet(studio_theme.fill(template))
            keep.append((ref, template))
        except RuntimeError:                       # the C++ object is gone
            pass
    _THEMED["styles"] = keep
    keep = []
    for ref, name, role in _THEMED["icons"]:
        t = ref()
        if t is None:
            continue
        try:
            t.setIcon(_icon(QtGui, QtCore, name, _C(role)))
            keep.append((ref, name, role))
        except RuntimeError:
            pass
    _THEMED["icons"] = keep
    for hl in list(_THEMED["highlighters"]):
        try:
            hl.retint()
        except RuntimeError:
            pass
    for v in list(_THEMED["surrounds"]):
        try:
            v.setBackgroundBrush(QtGui.QColor(_C("surround")))
        except RuntimeError:
            pass


def _apply_density(win):
    """Rows, gaps and icon buttons from studio_theme.DENSITY (the one table).

    List / tree / combo rows come from the style sheet (text + pad); here: table rows, lists that
    show thumbnails (thumbnail + 4), layout margins / spacing (frame inside, title gap, row gap,
    group gap, 4 px between neighbouring clickable things), labels that took spare height, and
    the square icon-only buttons (iconOnly=true)."""
    from PySide6 import QtWidgets, QtCore   # noqa: PLC0415
    d = studio_theme.density()
    row = studio_theme.row_height(win.fontMetrics().height())
    for t in win.findChildren(QtWidgets.QTableWidget):
        vh = t.verticalHeader()
        vh.setMinimumSectionSize(min(row, vh.minimumSectionSize()))
        vh.setDefaultSectionSize(row)
    thumbs = [(getattr(win, "_stage_list", None), _STAGE_THUMB[1]),
              ((getattr(win, "_variables", None) or {}).get("list"), 44)]        # 44 = build_window's _VAR_THUMB
    for lw, th in thumbs:
        if lw is not None:
            lw.setStyleSheet("QListWidget::item { height:%dpx; }" % max(row, th + 4))
    ol = getattr(win, "_op_list", None)          # the op list keeps its own rule (text + pad, 1.1.1)
    if ol is not None:
        ol.setStyleSheet("QListWidget::item { padding: 0px 6px; height: %dpx; }"
                         % (ol.fontMetrics().height() + d["row_pad"]))
    skip = (QtWidgets.QToolBar, QtWidgets.QStatusBar, QtWidgets.QMainWindow, QtWidgets.QDockWidget,
            QtWidgets.QMdiSubWindow, QtWidgets.QTabBar, QtWidgets.QMenuBar)
    for lay in win.findChildren(QtWidgets.QLayout):
        w = lay.parentWidget()
        if w is None or isinstance(w, skip) or w.objectName() in ("view_tools",):
            continue
        widgets = studio_theme.layout_widgets(lay)     # never itemAt here: see studio_theme.LayoutEntry
        if isinstance(w, QtWidgets.QGroupBox) and lay is w.layout():
            lay.setContentsMargins(d["inner"], d["title_gap"], d["inner"], d["inner"])
        elif lay is w.layout():
            m = lay.contentsMargins()
            if max(m.left(), m.top(), m.right(), m.bottom()) > 0:
                lay.setContentsMargins(d["unit"], d["unit"], d["unit"], d["unit"])
        else:
            lay.setContentsMargins(0, 0, 0, 0)
        if any(isinstance(x, QtWidgets.QGroupBox) for x in widgets):
            sp = d["group_gap"]
        elif sum(isinstance(x, QtWidgets.QAbstractButton) for x in widgets) >= 2:
            sp = d["click_gap"]
        else:
            sp = d["row_gap"]
        if lay.spacing() >= 0 and not isinstance(lay, QtWidgets.QFormLayout):
            lay.setSpacing(sp)
        if isinstance(lay, QtWidgets.QFormLayout):
            lay.setVerticalSpacing(d["row_gap"])
    for w in win.findChildren(QtWidgets.QLabel) + win.findChildren(QtWidgets.QCheckBox) \
            + win.findChildren(QtWidgets.QRadioButton):
        if isinstance(w, QtWidgets.QLabel) and (w.wordWrap() or w.pixmap() is not None and not w.pixmap().isNull()):
            continue
        pol = w.sizePolicy()
        if pol.verticalPolicy() == QtWidgets.QSizePolicy.Preferred:
            pol.setVerticalPolicy(QtWidgets.QSizePolicy.Maximum)
            w.setSizePolicy(pol)
    for b in win.findChildren(QtWidgets.QToolButton):
        if not b.property("iconOnly") or b.property("keepSize"):
            continue
        main = bool(b.property("accent"))
        side = d["main_btn"] if main else d["icon_btn"]
        ic = d["main_icon"] if main else d["icon"]
        b.setFixedSize(side + (8 if b.menu() is not None else 0), side)
        b.setIconSize(QtCore.QSize(ic, ic))
    for name in ("main_tools", "work_modes"):
        tb = win.findChild(QtWidgets.QToolBar, name)
        if tb is not None:
            tb.setIconSize(QtCore.QSize(d["icon"], d["icon"]))


def dock_layout_usable(win, keys=("program", "operators", "pipeline")):
    """A restored panel layout is usable when at least one main panel is not hidden
    (a well-formed state that hides every panel used to be accepted — 2026-11-12)."""
    docks = getattr(win, "_docks", {}) or {}
    return any(k in docks and not docks[k].isHidden() for k in keys)


# --------------------------------------------------------------------------- #
# Feature inspection (HDevelop-style) — headless cores, no Qt.
#
# 2-D: per-region shape/gray features backed by the existing implementations
# (detect.segment_objects for shape, image_gray.gray_features for gray stats —
# no new feature math lives here). 3-D: per-cluster features backed by
# pcseg.aabb / pcseg.obb. Both feed the Feature-inspection dialog (Ctrl+F5)
# and are unit-tested against known shapes.
# --------------------------------------------------------------------------- #

#: Selectable 2-D region features -> (source, human unit). Each is read from a
#: detect.segment_objects record or (``*_gray``) from image_gray.gray_features.
REGION_FEATURES = ("area", "row", "col", "width", "height", "circularity",
                   "perimeter", "eccentricity", "extent", "solidity",
                   "orientation_deg", "equiv_diameter",
                   "mean_gray", "deviation_gray", "min_gray", "max_gray")

#: The gray-value subset of REGION_FEATURES (needs the source image).
GRAY_REGION_FEATURES = ("mean_gray", "deviation_gray", "min_gray", "max_gray")


def region_feature_objects(result, min_area=1):
    """Label a 2-D pipeline result into per-region records for feature inspection.

    A binary (region) result keeps its own labeling (``threshold='none'``); a
    gray image is auto-segmented with Otsu — the HDevelop-workalike design choice
    here is *auto-labeling* rather than disabling the tool on gray input, so
    Feature inspection always has something honest to show (the info line in the
    dialog states which path was taken). Returns ``(objects, mode)`` where
    *objects* is the ``detect.segment_objects`` record list (largest first) and
    *mode* is ``'labels'`` (binary input) or ``'otsu'`` (auto-segmented).
    """
    import detect
    arr = np.asarray(result, np.float64)
    if arr.ndim != 2:
        raise ValueError("region_feature_objects: expected a 2-D array, got shape %s"
                         % (arr.shape,))
    mode = "labels" if _is_binary(arr) else "otsu"
    thr = "none" if mode == "labels" else "otsu"
    return detect.segment_objects(arr, threshold=thr, min_area=int(min_area)), mode


#: 特徴量の検査の表に出す領域の上限(大きい順に。表と絵の上の印が固まらないように)
REGION_TABLE_MAX = 500


def _region_table_min_area(size):
    """特徴量の検査の表から落とす小さな粒の面積の下限: 画像の約 20 ppm、1 画素以上(雑音の多い二値化で、1 画素の
    領域が何千と並んで表が固まらないように)。"""
    return max(1, int(round(size * 2e-5)))


def _region_table_count(raw):
    """特徴量の検査の表が、二値の結果 *raw* に出す行の数(``region_feature_objects`` と同じ 8 連結・0.5 より上、
    上の面積の下限と行の上限も同じ)。領域ごとの特徴は計算しない(ラベル付けと画素数の集計だけ)。"""
    from scipy import ndimage as _ndi
    lab, n = _ndi.label(np.asarray(raw) > 0.5, structure=np.ones((3, 3), bool))
    if not n:
        return 0
    areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
    return int(min(REGION_TABLE_MAX, np.count_nonzero(areas >= _region_table_min_area(lab.size))))


def region_feature_table(objs, names, image=None):
    """Build the feature table for segmented regions -> ``(headers, rows)``.

    *objs* is the record list from :func:`region_feature_objects`; *names* is an
    iterable of feature names (unknown names are silently dropped, gray features
    are dropped when *image* is None or its shape mismatches the masks). The
    first column is always the region label ``#``. Values are floats rounded to
    4 decimals (NaN when a backend could not provide the feature). Headless.
    """
    import image_gray
    names = [n for n in names if n in REGION_FEATURES]
    if image is None:
        names = [n for n in names if n not in GRAY_REGION_FEATURES]
    else:
        image = np.asarray(image, np.float64)
    headers = ["#"] + list(names)
    rows = []
    for o in objs:
        if image is not None and any(n in GRAY_REGION_FEATURES for n in names):
            if image.shape == o["mask"].shape:
                g = image_gray.gray_features(image, o["mask"])
            else:
                g = {}
        else:
            g = {}
        y0, x0, y1, x1 = o["bbox"]
        vals = {
            "area": o.get("area"), "row": o["centroid"][0], "col": o["centroid"][1],
            "width": float(x1 - x0), "height": float(y1 - y0),
            "circularity": o.get("circularity"), "perimeter": o.get("perimeter"),
            "eccentricity": o.get("eccentricity"), "extent": o.get("extent"),
            "solidity": o.get("solidity"),
            "orientation_deg": (float(np.degrees(o["orientation"]))
                                if np.isfinite(o.get("orientation", np.nan)) else float("nan")),
            "equiv_diameter": o.get("equiv_diameter"),
            "mean_gray": g.get("mean"), "deviation_gray": g.get("deviation"),
            "min_gray": g.get("min"), "max_gray": g.get("max"),
        }
        row = [float(o["label"])]
        for n in names:
            v = vals.get(n)
            row.append(round(float(v), 4) if v is not None and np.isfinite(v) else float("nan"))
        rows.append(row)
    return headers, rows


def feature_table_csv(headers, rows):
    """Serialise a feature table to CSV text (for 'Copy as CSV'). Headless."""
    out = [",".join(str(h) for h in headers)]
    for r in rows:
        cells = []
        for v in r:
            if isinstance(v, float):
                cells.append("%d" % v if float(v).is_integer() and np.isfinite(v) else "%s" % v)
            else:
                cells.append(str(v))
        out.append(",".join(cells))
    return "\n".join(out)


def region_label_at(objs, row, col):
    """Index into *objs* of the region covering pixel (*row*, *col*), or None.

    The reverse lookup behind 'click the image -> select the table row'.
    """
    r, c = int(row), int(col)
    for i, o in enumerate(objs):
        m = o["mask"]
        if 0 <= r < m.shape[0] and 0 <= c < m.shape[1] and m[r, c]:
            return i
    return None


def region_highlight_rgb(base, objs, selected=None):
    """Render the region-highlight overlay -> RGB float (H, W, 3) in [0, 1].

    *base* is the grayscale source (or the binary result itself); all regions get
    a faint teal tint so the labeling is visible, and *selected* (an index into
    *objs*) is overlaid in the Studio amber accent while every other region is
    dimmed — the two visual answers to "which row is which region". Headless.
    """
    b = np.clip(np.asarray(base, np.float64), 0.0, 1.0)
    if b.ndim == 3:
        rgb = b[..., :3].copy()
    else:
        rgb = np.stack([b, b, b], axis=-1)
    teal = np.array([0.09, 0.72, 0.65])
    amber = np.array([0.96, 0.65, 0.14])
    for i, o in enumerate(objs):
        m = o["mask"]
        if m.shape != rgb.shape[:2]:
            continue
        if selected is None:
            rgb[m] = rgb[m] * 0.70 + teal * 0.30
        elif i == selected:
            rgb[m] = rgb[m] * 0.35 + amber * 0.65
        else:
            rgb[m] = rgb[m] * 0.35 + teal * 0.12          # dim the non-selected regions
    return np.clip(rgb, 0.0, 1.0)


#: Per-cluster 3-D features (all derived from pcseg.aabb / pcseg.obb — nothing new).
CLUSTER_FEATURES = ("n_points", "centroid_x", "centroid_y", "centroid_z",
                    "extent_x", "extent_y", "extent_z",
                    "obb_length", "obb_width", "obb_height", "obb_volume")


def cluster_feature_table(points, clusters, names=None):
    """Feature table for point-cloud clusters -> ``(headers, rows)``.

    *clusters* is a list of index arrays (``pcseg.euclidean_clusters`` output).
    Features: point count, centroid, axis-aligned extent (``pcseg.aabb``) and
    oriented-bounding-box dimensions/volume (``pcseg.obb``; the OBB dims are the
    sorted full side lengths, volume their product). A cluster too small for an
    OBB (< 2 points) reports NaN for the OBB columns. First column = cluster id
    (1-based, matching the display). Headless, unit-tested on known boxes.
    """
    import pcseg
    P = np.asarray(points, np.float64)
    names = [n for n in (names or CLUSTER_FEATURES) if n in CLUSTER_FEATURES]
    headers = ["#"] + list(names)
    rows = []
    for ci, idx in enumerate(clusters, 1):
        Q = P[np.asarray(idx, int)]
        cen = Q.mean(axis=0) if Q.shape[0] else np.full(3, np.nan)
        try:
            lo, hi = pcseg.aabb(Q)
            ext = hi - lo
        except Exception:
            ext = np.full(3, np.nan)
        try:
            box = pcseg.obb(Q)
            dims = np.sort(2.0 * np.asarray(box["extents"], np.float64))[::-1]
            vol = float(np.prod(dims))
        except Exception:
            dims = np.full(3, np.nan); vol = float("nan")
        vals = {"n_points": float(Q.shape[0]),
                "centroid_x": cen[0], "centroid_y": cen[1], "centroid_z": cen[2],
                "extent_x": ext[0], "extent_y": ext[1], "extent_z": ext[2],
                "obb_length": dims[0], "obb_width": dims[1], "obb_height": dims[2],
                "obb_volume": vol}
        row = [float(ci)]
        for n in names:
            v = vals[n]
            row.append(round(float(v), 4) if np.isfinite(v) else float("nan"))
        rows.append(row)
    return headers, rows


def suggest_cluster_tol(points, k_med=3.0, sample=2000, seed=0):
    """A starting Euclidean-cluster tolerance for an unknown cloud: *k_med* x the
    median nearest-neighbour distance of (up to) *sample* points. Purely a UI
    default for the Feature-inspection 3-D tab — the user owns the final value.
    Headless."""
    from scipy.spatial import cKDTree
    P = np.asarray(points, np.float64).reshape(-1, 3)
    if P.shape[0] < 2:
        return 0.05
    if P.shape[0] > sample:
        P = P[np.random.default_rng(seed).choice(P.shape[0], sample, replace=False)]
    d, _ = cKDTree(P).query(P, k=2)
    med = float(np.median(d[:, 1]))
    return round(float(k_med) * med, 6) if med > 0 else 0.05


def demo_cluster_cloud(seed=0, n_per=400):
    """A synthetic 3-cluster point cloud for the 3-D demos/tests: three Gaussian
    blobs (std 0.4) centred 10 apart -> ``(points (3*n_per, 3), true_k=3)``."""
    rng = np.random.default_rng(seed)
    centers = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 10.0, 5.0]])
    P = np.concatenate([c + rng.normal(scale=0.4, size=(int(n_per), 3)) for c in centers])
    return P, 3


# --------------------------------------------------------------------------- #
# Interactive 3-D viewer — headless camera math + software rasteriser.
#
# Method choice (measured 2026-08-30, RTX 5090 / GL 4.6 available): a QOpenGLWidget
# path (plan A) renders fastest but is dead under QT_QPA_PLATFORM=offscreen (CI)
# and fragile over Remote Desktop; Q3DScatter (plan B) has no mesh support and
# slow per-item proxies >50k points. The software rasteriser below measures
# (steady-state median, size=480, re-measured 2026-08-30) 66 ms/frame at 200k
# points (≈15 fps) and ~350 ms at 1M. Honest reading: comfortably interactive
# at this repo's data sizes (Itokawa ≈ 25k vertices), usable at 200k, and NOT
# interactive at 1M full resolution — which is why the viewer decimates to
# DRAG_BUDGET points during drags/wheel zooms and re-renders full on release.
# The SAME code path runs in tests, offscreen and over RDP. So the viewer is
# software-rendered with the camera math kept headless; a GL backend can be
# swapped in later without touching the interaction model.
# --------------------------------------------------------------------------- #
def viewer3d_camera(yaw_deg, pitch_deg):
    """Turntable orbit camera -> world-to-view rotation (3, 3).

    Rows are the view axes in world coordinates: right, down (screen y) and
    forward. yaw spins about the world z axis, pitch tilts toward it; both in
    degrees. ``yaw=0, pitch=0`` looks along +y with +z up on screen. Headless.
    """
    ya, pa = np.radians(float(yaw_deg)), np.radians(float(pitch_deg))
    cy, sy = np.cos(ya), np.sin(ya)
    cp, sp = np.cos(pa), np.sin(pa)
    rz = np.array([[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]])
    rx = np.array([[1.0, 0.0, 0.0], [0.0, sp, -cp], [0.0, cp, sp]])
    return rx @ rz


def viewer3d_project(points, cam, center, radius, zoom, pan, size):
    """Project world points through the orbit camera -> ``(xy (n, 2), depth (n,))``.

    Orthographic: view = cam @ (P - center); screen xy maps the +/-radius view
    box into *size* pixels scaled by *zoom* and shifted by *pan* (pixels);
    depth is the view-space forward coordinate (larger = FARTHER from the
    camera — the camera sits on the negative forward side looking along +forward).
    Headless — the unit tests pin known vertices to known screen positions.
    """
    P = np.asarray(points, np.float64).reshape(-1, 3)
    V = (P - np.asarray(center, np.float64)) @ np.asarray(cam, np.float64).T
    s = 0.45 * float(size) * float(zoom) / max(float(radius), 1e-12)
    xy = V[:, :2] * s
    xy[:, 0] += size / 2.0 + float(pan[0])
    xy[:, 1] += size / 2.0 + float(pan[1])
    return xy, V[:, 2]


def volume_to_shell_points(vol, spacing=(1.0, 1.0, 1.0), max_points=2_000_000):
    """A (D, H, W) volume -> walkable boundary-shell point cloud. Headless.

    The bridge that lets the 3-D viewer (and the first-person walkthrough) open
    a CT/MRI volume directly: Otsu-threshold the volume, keep only the
    *boundary shell* of the foreground (volops.vol_boundary — the memory-frugal
    surface representation), and return the shell voxels as physical **world
    ``(x, y, z)``** points plus per-point grayscale colors from the original
    intensities. An over-large volume is mean-pooled down (factor-of-2 steps)
    until the shell fits *max_points* — decimation is reported in the returned
    info dict, never silent. Downsampling stops once the smallest axis reaches
    8 voxels (further pooling would destroy the surface), so with an extreme
    *max_points* the returned cloud can still exceed the budget — check
    ``info["n_points"]``.

    **Axis order (2026-09-02).** The points come out in the *viewer's* world
    order ``(x, y, z)``, not the volume's array order ``(z, y, x)``: every
    consumer of this cloud — :func:`viewer3d_project`,
    :func:`viewer3d_project_persp`, :func:`render_points_frame` (whose default
    height ramp reads ``P[:, 2]``), :func:`viewer3d_fp_axes` (world up is
    ``+z``) and the point files ``mesh.read_points`` loads alongside it — treat
    the **third** component as world up. Returning ``(z, y, x)`` therefore laid
    the volume's slice axis across the screen and a tall CT stack displayed on
    its side; the height ramp coloured by the x index. The array-order
    primitive is still available as :func:`volops.vol_boundary_points`, which
    stays ``(z, y, x)`` on purpose (it feeds the ``(depth, row, col)``
    measurement stack). This function is the voxel-world → viewer-world
    boundary, so the flip happens exactly here.

    *spacing* is unchanged: ``(sz, sy, sx)``, matching the ``(D, H, W)`` array
    axes and :class:`volio.VolumeMeta.spacing_mm`, so ``meta.spacing_mm`` can
    still be passed straight through. It is reversed together with the indices.

    Returns ``(P, C, info)``: points (N, 3) float64 in physical units, colors
    (N, 3) in [0, 1], and ``info = {"shape", "downsampled_by", "threshold",
    "n_points", "axis_order"}`` (``axis_order`` is the literal ``"xyz"`` — an
    assertable marker of the convention above). Raises ``ValueError`` on a
    non-3-D or constant volume (no surface exists to walk around), or on a
    *spacing* that is not three finite positive numbers."""
    import volops                                 # lazy: keep studio import light
    v = np.ascontiguousarray(vol, dtype=np.float64)
    if v.ndim != 3:
        raise ValueError("volume must be 3-D (D, H, W), got %d-D" % (v.ndim,))
    if not np.isfinite(v).all():
        raise ValueError("volume has non-finite voxels (NaN/Inf) — refusing")
    if float(v.max()) == float(v.min()):
        raise ValueError("volume is constant — no surface to display")
    try:
        sp = np.asarray([float(s) for s in spacing], dtype=np.float64)
    except (TypeError, ValueError):
        raise ValueError("spacing must be a length-3 (sz, sy, sx) sequence of "
                         "numbers, got %r" % (spacing,)) from None
    # the (z,y,x) -> (x,y,z) flip below multiplies index by spacing axis-for-axis,
    # so a wrong-length or non-positive spacing must not broadcast silently.
    if sp.shape != (3,):
        raise ValueError("spacing must have length 3 (sz, sy, sx), got %r" % (spacing,))
    if not np.isfinite(sp).all() or np.any(sp <= 0.0):
        raise ValueError("spacing must be finite and positive, got %r" % (spacing,))
    orig_shape = v.shape                          # BEFORE any downsampling
    factor = 1
    while True:
        # Otsu threshold via histogram (float64 accumulation, 256 bins)
        hist, edges = np.histogram(v.ravel(), bins=256)
        w = hist.astype(np.float64)
        centers = (edges[:-1] + edges[1:]) / 2.0
        w0 = np.cumsum(w)
        w1 = w0[-1] - w0
        m0 = np.cumsum(w * centers)
        mu0 = np.divide(m0, w0, out=np.zeros_like(m0), where=w0 > 0)
        mu1 = np.divide(m0[-1] - m0, w1, out=np.zeros_like(m0), where=w1 > 0)
        between = w0 * w1 * (mu0 - mu1) ** 2
        thr = float(centers[int(np.argmax(between))])
        mask = (v > thr).astype(np.float64)
        if not mask.any() or mask.all():          # degenerate split: fall back to mean
            thr = float(v.mean())
            mask = (v > thr).astype(np.float64)
        shell = volops.vol_boundary(mask, connectivity=6)
        n = int(shell.sum())
        if n <= max_points or min(v.shape) <= 8:
            break
        v = volops.volume_downsample(v, 2, mode="mean")
        sp = sp * 2.0
        factor *= 2
    idx = np.argwhere(shell > 0.5)
    if not len(idx):
        raise ValueError("no boundary voxels above the Otsu threshold %.4g" % thr)
    # (z, y, x) voxel indices * (sz, sy, sx) -> physical, then reversed to the
    # viewer's world (x, y, z). Index and spacing are reversed TOGETHER, so an
    # anisotropic volume keeps sz on the world-up axis.
    P = np.ascontiguousarray((idx.astype(np.float64) * sp)[:, ::-1])
    vals = v[idx[:, 0], idx[:, 1], idx[:, 2]]
    lo, hi = float(vals.min()), float(vals.max())
    g = (vals - lo) / (hi - lo) if hi > lo else np.full(len(vals), 0.7)
    C = np.repeat((0.25 + 0.75 * g)[:, None], 3, axis=1)   # dark-to-light gray
    # orig_shape, not v.shape: v has been reassigned by downsampling, so for a
    # list-like input `v.shape` here would misreport the DOWNSAMPLED shape
    info = {"shape": tuple(int(s) for s in orig_shape),
            "downsampled_by": factor, "threshold": thr,
            "n_points": len(P), "axis_order": "xyz"}
    return P, C, info


def viewer3d_camera_fp(yaw_deg, pitch_deg):
    """First-person camera -> world-to-view rotation (3, 3).

    Same row convention as :func:`viewer3d_camera` (right, down-screen,
    forward) and — deliberately — the same rotation math: yaw spins about the
    world z axis, positive pitch tilts the LOOK direction up toward +z.
    ``yaw=0, pitch=0`` looks along +y with +z up on screen. The eye position is
    NOT part of the rotation; :func:`viewer3d_project_persp` subtracts it.
    Headless."""
    return viewer3d_camera(yaw_deg, pitch_deg)


def viewer3d_fp_axes(yaw_deg, pitch_deg):
    """WASD movement basis for the first-person camera -> (forward, right, up).

    forward is the full look direction (fly-style, pitch included — a museum
    walkthrough wants to glide toward whatever is being looked at), right is
    the horizontal strafe axis (independent of pitch by construction: the
    camera's right row never leaves the ground plane), up is world +z.
    Headless — unit tested against known yaw/pitch."""
    cam = viewer3d_camera_fp(yaw_deg, pitch_deg)
    return cam[2].copy(), cam[0].copy(), np.array([0.0, 0.0, 1.0])


#: first-person movement keys -> direction in the (forward, right, up) basis of
#: :func:`viewer3d_fp_axes` (module-level so the headless math is testable).
FP_MOVES = {"W": (1, 0, 0), "S": (-1, 0, 0), "A": (0, -1, 0), "D": (0, 1, 0),
            "E": (0, 0, 1), "Q": (0, 0, -1), "Space": (0, 0, 1)}

#: first-person vertical field of view (degrees): bounds, entrance default and
#: the per-keypress step for the +/- (or [ ]) keys.
FP_FOV_MIN, FP_FOV_MAX = 40.0, 100.0
FP_FOV_DEFAULT, FP_FOV_STEP = 70.0, 5.0


def fp_fov_adjust(fov_deg, delta_deg):
    """One +/- keypress on the first-person FOV: add *delta_deg* and clamp into
    ``[FP_FOV_MIN, FP_FOV_MAX]``. Headless — unit tested at both bounds."""
    return float(np.clip(float(fov_deg) + float(delta_deg), FP_FOV_MIN, FP_FOV_MAX))


def fp_move_vector(pressed, yaw_deg, pitch_deg):
    """World-space walk direction for a SET of held movement keys -> (3,) float.

    Sums the :data:`FP_MOVES` entries over *pressed* (unknown names are
    ignored) in the (forward, right, up) basis of :func:`viewer3d_fp_axes` —
    W+S cancels to zero, W+D walks the diagonal. The smooth-walk timer calls
    this every tick and multiplies by the per-tick step, replacing the old
    reliance on the OS key auto-repeat. Headless."""
    fwd, right, up = viewer3d_fp_axes(yaw_deg, pitch_deg)
    v = np.zeros(3)
    for name in pressed:
        d = FP_MOVES.get(name)
        if d is not None:
            v = v + fwd * d[0] + right * d[1] + up * d[2]
    return v


def fp_visible_edge_mask(edges, visible):
    """Near-plane clip for the first-person wireframe: keep only edges whose
    BOTH endpoints are visible. A segment with one endpoint at/behind the eye
    must be dropped whole — that endpoint's projected xy is meaningless (a
    negative view z would mirror it across the frame centre), so drawing the
    segment would smear a line through the view. edges (E, 2) int indices,
    visible (n,) bool -> (E,) bool mask. Headless."""
    E = np.asarray(edges, int)
    vis = np.asarray(visible, bool)
    if E.size == 0:
        return np.zeros((0,), bool)
    return vis[E[:, 0]] & vis[E[:, 1]]


def viewer3d_project_persp(points, cam, eye, fov_deg, size, near=1e-6):
    """Perspective projection through a first-person camera ->
    ``(xy (n, 2), depth (n,), visible (n,) bool)``.

    view = cam @ (P - eye); the vertical field of view *fov_deg* sets the focal
    length ``f = (size/2) / tan(fov/2)`` and screen xy is the classic
    ``view.xy * f / view.z`` about the frame centre. depth is the view-space
    forward coordinate; *visible* is the near-plane clip ``depth > near`` —
    points at or behind the eye MUST be dropped (their xy is meaningless and a
    negative z would mirror them across the centre). Headless — the unit tests
    pin forward points to the frame centre and reject points behind the eye."""
    P = np.asarray(points, np.float64).reshape(-1, 3)
    V = (P - np.asarray(eye, np.float64)) @ np.asarray(cam, np.float64).T
    z = V[:, 2]
    visible = z > float(near)
    f = 0.5 * float(size) / np.tan(np.radians(float(fov_deg)) / 2.0)
    zs = np.where(visible, z, 1.0)                # dummy divisor for clipped points
    xy = V[:, :2] * (f / zs)[:, None]
    xy += float(size) / 2.0
    return xy, z, visible


def render_points_frame(points, colors=None, yaw=35.0, pitch=25.0, zoom=1.0,
                        pan=(0.0, 0.0), size=480, point_px=2,
                        center=None, radius=None, background=(0.070, 0.078, 0.106)):
    """Software-rasterise a point cloud -> RGB float (size, size, 3) in [0, 1].

    Depth-sorted splats (far painted first) of *point_px* square pixels; *colors*
    is (n, 3) in [0, 1] or None for a height (world z) viridis ramp via
    imgio.apply_cmap. This single function is the render core of the interactive
    viewer, the cluster preview AND the tests/screenshots — one code path, no
    drift. Headless (numpy only).
    """
    P = np.asarray(points, np.float64).reshape(-1, 3)
    size = int(size)
    img = np.empty((size, size, 3), np.float64)
    img[:] = np.asarray(background, np.float64)
    if P.shape[0] == 0:
        return img
    # drop non-finite vertices up front: NaN/inf points cannot be splatted and
    # would otherwise emit a RuntimeWarning per frame from the float->int cast
    # (and poison the auto center/radius). Colors follow their points.
    finite = np.isfinite(P).all(axis=1)
    if not finite.all():
        P = P[finite]
        if colors is not None:
            ca = np.asarray(colors, np.float64).reshape(-1, 3)
            colors = ca[finite] if ca.shape[0] == finite.shape[0] else ca
        if P.shape[0] == 0:
            return img
    if center is None:
        center = 0.5 * (P.min(axis=0) + P.max(axis=0))
    if radius is None:
        radius = float(np.linalg.norm(P - center, axis=1).max()) or 1.0
    if colors is None:
        z = P[:, 2]
        span = float(z.max() - z.min())
        t = (z - z.min()) / span if span > 0 else np.zeros_like(z)
        colors = imgio.apply_cmap(t.reshape(1, -1), name="viridis")[0]
    C = np.clip(np.asarray(colors, np.float64).reshape(-1, 3), 0.0, 1.0)
    if C.shape[0] != P.shape[0]:
        C = np.broadcast_to(C[:1], (P.shape[0], 3)).copy()
    xy, depth = viewer3d_project(P, viewer3d_camera(yaw, pitch), center, radius, zoom, pan, size)
    # painter's algorithm: paint far first so NEAR splats win. depth is the view
    # forward coordinate (larger = farther), so descending depth = far -> near.
    # NOTE(2026-08-31): two "faster splat" variants (pre-filter + padded canvas;
    # clip-into-discard-margin) were measured against this loop at 100k/250k pts
    # in the REAL frame path and were a wash for orbit and 20% SLOWER for the
    # walkthrough (the extra full-canvas copies / unconditional writes eat the
    # per-offset mask savings, and the masks auto-adapt when most points are
    # off-canvas at high zoom). The naive loop stays on purpose.
    order = np.argsort(depth)[::-1]
    xi = np.floor(xy[order, 0]).astype(int)
    yi = np.floor(xy[order, 1]).astype(int)
    Co = C[order]
    px = max(1, int(point_px))
    for dy in range(px):
        for dx in range(px):
            xs, ys = xi + dx, yi + dy
            ok = (xs >= 0) & (xs < size) & (ys >= 0) & (ys < size)
            img[ys[ok], xs[ok]] = Co[ok]
    return img


def render_points_frame_fp(points, colors=None, eye=(0.0, 0.0, 0.0), yaw=0.0,
                           pitch=0.0, fov_deg=70.0, size=480, point_px=2,
                           radius=None, background=(0.070, 0.078, 0.106)):
    """First-person software-rasterise -> RGB float (size, size, 3) in [0, 1].

    The walkthrough twin of :func:`render_points_frame`: same splat approach,
    but through :func:`viewer3d_project_persp` (perspective is the whole point
    of the mode — parallax and size-with-distance are what make a cloud feel
    like a place instead of a chart). Two cheap depth cues on top:

    * brightness fades with distance (linear toward ``4 * radius``, floored so
      far geometry stays legible against the navy background);
    * points nearer than ``0.8 * radius`` splat one pixel larger — painted as a
      second pass AFTER all farther points, which keeps the painter's algorithm
      globally correct (every near point is in front of every far point).

    *radius* is the scene scale for the cues (auto from the data if None).
    Headless (numpy only) — the same code path runs in tests and in the widget.
    """
    P = np.asarray(points, np.float64).reshape(-1, 3)
    size = int(size)
    img = np.empty((size, size, 3), np.float64)
    img[:] = np.asarray(background, np.float64)
    if P.shape[0] == 0:
        return img
    finite = np.isfinite(P).all(axis=1)           # same NaN policy as the orbit path
    if not finite.all():
        P = P[finite]
        if colors is not None:
            ca = np.asarray(colors, np.float64).reshape(-1, 3)
            colors = ca[finite] if ca.shape[0] == finite.shape[0] else ca
        if P.shape[0] == 0:
            return img
    if radius is None:
        c = 0.5 * (P.min(axis=0) + P.max(axis=0))
        radius = float(np.linalg.norm(P - c, axis=1).max()) or 1.0
    radius = max(float(radius), 1e-12)
    if colors is None:
        z = P[:, 2]
        span = float(z.max() - z.min())
        t = (z - z.min()) / span if span > 0 else np.zeros_like(z)
        colors = imgio.apply_cmap(t.reshape(1, -1), name="viridis")[0]
    C = np.clip(np.asarray(colors, np.float64).reshape(-1, 3), 0.0, 1.0)
    if C.shape[0] != P.shape[0]:
        C = np.broadcast_to(C[:1], (P.shape[0], 3)).copy()
    # near plane scales with the scene (radius is floored at 1e-12 above, so
    # this is always > 0). It must NOT have an absolute floor: a cloud of
    # extent < ~1e-9 world units would then be entirely near-clipped (the eye
    # stands 1.5 * radius out, so max depth is ~2.5 * radius) and the FP view
    # would go permanently blank while the scale-free orbit view shows it fine.
    xy, depth, visible = viewer3d_project_persp(
        P, viewer3d_camera_fp(yaw, pitch), eye, fov_deg, size,
        near=1e-3 * radius)
    if not visible.any():
        return img
    xy, depth, C = xy[visible], depth[visible], C[visible]
    # depth cue 1: brightness attenuation with distance
    C = C * np.clip(1.0 - depth / (4.0 * radius), 0.30, 1.0)[:, None]
    px = max(1, int(point_px))
    near_thr = 0.8 * radius
    # far pass (base size) then near pass (base+1): each pass sorted far->near,
    # and the passes themselves are ordered far->near by the fixed threshold.
    for sel, p in ((depth >= near_thr, px), (depth < near_thr, px + 1)):
        if not sel.any():
            continue
        order = np.argsort(depth[sel])[::-1]
        xi = np.floor(xy[sel][order, 0]).astype(int)
        yi = np.floor(xy[sel][order, 1]).astype(int)
        Co = C[sel][order]
        for dy in range(p):
            for dx in range(p):
                xs, ys = xi + dx, yi + dy
                ok = (xs >= 0) & (xs < size) & (ys >= 0) & (ys < size)
                img[ys[ok], xs[ok]] = Co[ok]
    return img


def cluster_colors(n_points, clusters, selected=None):
    """Per-point colors for a clustered cloud -> (n_points, 3) float.

    Unclustered points are dark gray; clusters cycle a categorical palette.
    With *selected* set, that cluster gets the amber accent and every other
    point is dimmed — the viewer-side half of table-row -> cluster highlight.
    Headless."""
    palette = np.array([[0.09, 0.72, 0.65], [0.38, 0.55, 0.91], [0.61, 0.44, 0.86],
                        [0.30, 0.75, 0.42], [0.85, 0.42, 0.55], [0.80, 0.72, 0.35]])
    C = np.full((int(n_points), 3), 0.32, np.float64)
    for i, idx in enumerate(clusters):
        C[np.asarray(idx, int)] = palette[i % len(palette)]
    if selected is not None and 0 <= int(selected) < len(clusters):
        C *= 0.28                                    # dim everything ...
        C[np.asarray(clusters[int(selected)], int)] = [0.96, 0.65, 0.14]   # ... except the pick
    return C


def mesh_vertex_normals(V, F):
    """Area-weighted vertex normals (n, 3), unit length, for lambert shading.

    Face normals accumulated onto their vertices — the standard construction
    (same math as render3d's face normals, aggregated per vertex). Headless."""
    V = np.asarray(V, np.float64); F = np.asarray(F, int)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.where(ln > 1e-12, ln, 1.0)


def validate_mesh_faces(V, F):
    """Fail-closed sanity check for a loaded triangle mesh: faces must be (m, 3)
    integer indices inside ``[0, len(V))``. Returns ``(V, F)`` as float64/int
    arrays; raises ValueError on a corrupt mesh (out-of-range or negative
    indices, wrong shape) so callers can log+flash instead of crashing later
    inside the renderer. Headless."""
    V = np.asarray(V, np.float64).reshape(-1, 3)
    F = np.asarray(F, int)
    if F.size:
        if F.ndim != 2 or F.shape[1] != 3:
            raise ValueError("mesh faces must be (m, 3), got shape %s" % (F.shape,))
        lo, hi = int(F.min()), int(F.max())
        if lo < 0 or hi >= V.shape[0]:
            raise ValueError("corrupt mesh: face index %d out of range for %d vertices"
                             % (lo if lo < 0 else hi, V.shape[0]))
    return V, F


def mesh_edges(F, cap=60000):
    """Unique undirected edges (E, 2) of a triangle mesh, or None when the count
    exceeds *cap* (the wireframe overlay skips itself rather than crawl)."""
    F = np.asarray(F, int)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    e = np.unique(np.sort(e, axis=1), axis=0)
    return None if e.shape[0] > int(cap) else e

_OP_ROW_PAD = 4          # op の一覧の行の高さ = 文字の高さ + これ(px)
#: The window style sheet of the default scheme / density / English (kept as a name: code and tests
#: read it). The live window is styled by ``studio_theme.build_qss`` with the user's scheme,
#: density and UI language (font stack) — see ``apply_theme`` in build_window.
THEME = studio_theme.build_qss(studio_theme.DEFAULT_THEME, "en", studio_theme.DEFAULT_DENSITY)

_ICON_PATH = next((q for q in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "studio_assets", "fullseye.ico"),
                               os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fullseye.ico"))
                   if os.path.exists(q)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fullseye.ico"))


def op_detail(row) -> str:
    """One-line human description of an operator (a ``list_ops`` row dict).

    Shows what the op does at a glance: its name, the sort transform it performs,
    its category and — when it mirrors a HALCON operator — the HALCON alias. Used
    for the selected-stage label and (via :func:`op_tooltip`) list tooltips."""
    hal = ("  ·  HALCON: " + row["halcon"]) if row.get("halcon") else ""
    return "%s   [%s → %s]  ·  %s%s" % (
        row["name"], row["in_sort"], row["out_sort"], row["category"], hal)


# Curated, human-readable roles for the two knobs a, b of common ops — so the
# operator panel can answer "what do these arguments do?" at a glance. Ops not
# listed fall back to the implementation source (op_impl_source), which is honest
# and universal (it shows exactly how a and b are used). "" means the knob is unused.
_ARG_ROLES = {
    # ★2026-11-12: この 3 本の b は「未使用」("")と書いていたが、2026-09-17 から端の扱いを選ぶ(ops._border)。
    "gaussian": ("blur amount — Gaussian σ = 0.3 + 2.7·a", "border handling — b ≤ 0.5 reflect, then nearest / constant (0) / wrap"),
    "mean_box": ("box size (odd kernel from a)", "border handling — b ≤ 0.5 reflect, then nearest / constant (0) / wrap"),
    "median": ("kernel size (odd, from a)", "border handling — b ≤ 0.5 reflect, then nearest / constant (0) / wrap"),
    "min_filter": ("kernel size (from a)", ""),
    "max_filter": ("kernel size (from a)", ""),
    "gamma": ("gamma = 0.5 + 1.5·a (a<0.5 brightens)", ""),
    "invert": ("", ""),
    "scale_clip": ("contrast scale = 0.5 + 1.5·a", "brightness offset = b − 0.5"),
    "threshold": ("threshold level (a, on 0..1)", ""),
    "unsharp": ("sharpen amount = 1.5·a", "radius = 0.5 + 1.5·b"),
    "sobel_mag": ("", ""),
    "bilateral": ("spatial σ (from a)", "range/edge σ (from b)"),
    "clahe": ("clip limit (from a)", "tile size (from b)"),
    "otsu": ("", ""),
}


def _spec_head(spec, letter):
    """param_specs.spec_label の UI 言語版: 'a · blur σ' / 'a (–)' / 'a'。ラベルは tr() を通す(未訳は英語のまま)。"""
    if spec.get("kind") == "unused":
        return "%s (–)" % letter
    lab = spec.get("label") or ""
    return "%s · %s" % (letter, tr(lab)) if lab else letter


def op_panel_signature(row) -> str:
    """op 一覧の下の署名欄に出す文: :func:`op_signature_detail` から実装の式(``impl:`` の行)を除いたもの。
    一覧に行を残すため。実装の式は選んだ段のつまみ欄と、この欄のツールチップに全文がある。"""
    full = op_signature_detail(row)
    keep = [ln for ln in full.split("\n") if not ln.startswith(("impl:", "実装:"))]
    return "\n".join(keep)


def op_arg_roles(name):
    """Best-effort (a_role, b_role) description for an op's two knobs. Curated for
    common ops; ('', '') stays generic. Returns (None, None) if the op is unknown."""
    if api.find_op(name) is None:
        return (None, None)
    return _ARG_ROLES.get(name, ("", ""))


_KNOB_DEAD = {}


def knob_dead_measured(name):
    """``docs/ops/_fig/figures.json`` の実測で、0.1 / 0.5 / 0.9 と振っても出力が同じだったつまみ(``{"a", "b"}`` の部分集合)。

    図を作った 1 枚の入力での実測なので、ほかの入力では効く事がある(2026-11-13 に 2 つの入力で確かめ直すと 769 件中
    11 件が動いた)。だから**無効にする根拠には使わず**、文の言い方にだけ使う。docs の無い環境では空。"""
    if "_all" not in _KNOB_DEAD:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "ops", "_fig", "figures.json")
        try:
            with open(path, encoding="utf-8") as f:
                ops_ = json.load(f).get("ops", {})
            _KNOB_DEAD["_all"] = {n: frozenset(m.get("knob_dead") or ()) for n, m in ops_.items()
                                  if isinstance(m, dict) and m.get("status") == "ok"}
        except (OSError, ValueError, AttributeError):
            _KNOB_DEAD["_all"] = {}
    return _KNOB_DEAD["_all"].get(name, frozenset())


def knob_use(name, letter):
    """``(state, why)``: does op *name* read knob *letter*?

    * ``("unused", "table")`` / ``("unused", "spec")`` — the curated role table says ``""`` or the knob spec says
      unused. Both are checked against the implementation by a test (test_knobs_shown_as_unused_really_do_nothing),
      so only these grey the knob out.
    * ``("used", ...)`` — a curated role or a spec label names what it does.
    * ``("unknown", "measured")`` — nothing names it, and the figure run measured no change (wording only).
    * ``("unknown", "")`` — nothing tells. ★2026-11-13(初回起動の点検 M3): 以前はこの場合も「(未使用)」と書いていた
      (xkor_bilateral・sk_rolling_ball は a を使うのに「未使用」)。"""
    if name in _ARG_ROLES:
        role = _ARG_ROLES[name][0 if letter == "a" else 1]
        return ("used", "table") if role else ("unused", "table")
    try:
        spec = param_specs.spec_for(name)[letter]
    except Exception:                                   # noqa: BLE001 -- 分からないなら「分からない」
        spec = {}
    if spec.get("kind") == "unused":
        return "unused", "spec"
    if spec.get("label"):
        return "used", "spec"
    if letter in knob_dead_measured(name):
        return "unknown", "measured"
    return "unknown", ""


def knob_role_text(name, letter, role=None):
    """「つまみ a — …」の …(UI の言語): 役割 / (未使用) / 実測の事実 / 実装を参照。"""
    if role:
        return tr(role)
    use, why = knob_use(name, letter)
    if use == "unused":
        return tr("(unused)")
    lab = ""
    try:
        lab = param_specs.spec_for(name)[letter].get("label") or ""
    except Exception:                                   # noqa: BLE001
        pass
    if lab:
        return tr(lab)
    if why == "measured":
        return tr("the output did not change at 0.1 / 0.5 / 0.9 on the sample input (measured)")
    return tr("see impl")


#: 「実装を見る」を開いた時に出す字数の上限(超えた分は「…」。つまみの欄を画面の外へ押し出さない)
IMPL_OPEN_LIMIT = 600


def _impl_callable(name):
    """The function that implements op *name*, under the safety wrapper (None for an unknown op)."""
    op = api.find_op(name)
    if op is None:
        return None
    try:
        return inspect.unwrap(op.fn)
    except ValueError:                                      # a wrapper cycle
        return op.fn


def _impl_function(name):
    """``(func_def, selectors)``: the parsed implementation of op *name* and the string-valued variables of its
    closure (``{"kind": "sobel"}`` — what a function shared by a family of ops switches on). None when the source
    cannot be read or parsed as one function (a lambda inside a table, a C extension)."""
    import ast
    import textwrap
    fn = _impl_callable(name)
    if fn is None:
        return None
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    except (OSError, TypeError, SyntaxError, ValueError):
        return None
    func = tree.body[0] if tree.body else None
    if not isinstance(func, ast.FunctionDef):
        return None
    selectors = {}
    code, cells = getattr(fn, "__code__", None), getattr(fn, "__closure__", None)
    if code is not None and cells:
        for var, cell in zip(code.co_freevars, cells):
            try:
                value = cell.cell_contents
            except ValueError:                              # an empty cell
                continue
            if isinstance(value, str):
                selectors[var] = value
    return func, selectors


def _kind_test(test, selectors):
    """None when *test* is not a plain ``kind == "x"`` / ``kind in ("x", …)`` on one of *selectors*; else
    ``(variable, holds)``."""
    import ast
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.left, ast.Name)
            and test.left.id in selectors):
        return None
    value, comp = selectors[test.left.id], test.comparators[0]
    if isinstance(test.ops[0], ast.Eq) and isinstance(comp, ast.Constant):
        return test.left.id, comp.value == value
    if (isinstance(test.ops[0], ast.In) and isinstance(comp, (ast.Tuple, ast.List, ast.Set))
            and all(isinstance(e, ast.Constant) for e in comp.elts)):
        return test.left.id, any(e.value == value for e in comp.elts)
    return None


def _impl_body(func):
    import ast
    body = list(func.body)
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        body = body[1:]                                     # the docstring
    return body


def _dispatch_vars(func, selectors):
    """The closure variables *func* switches on at its top level (``{"kind"}``; empty for a plain function)."""
    import ast
    found = set()
    for stmt in _impl_body(func):
        node = stmt
        while isinstance(node, ast.If):
            got = _kind_test(node.test, selectors)
            if got is not None:
                found.add(got[0])
            node = node.orelse[0] if len(node.orelse) == 1 else None
    return found


def _kind_branch(func, selectors):
    """The statements of a shared dispatcher that may run for this op: everything before the ``if kind == …`` test
    that holds and ends in ``return`` / ``raise`` — minus the bodies of the plain tests that do not hold — and
    that test's body. None when *func* is not such a dispatcher or no such test is found (then the whole function
    is the honest answer). Only branches proven not to run are dropped; a test this reader does not understand
    stays, as written.

    Most 2-D ops are one branch of a function shared by a family (``sobel_amp`` is ``kind == "sobel"`` of the
    function that also holds prewitt / roberts / kirsch / frei; ``auto_threshold`` is ``method == "otsu"``)."""
    import ast
    switch = _dispatch_vars(func, selectors)
    if not switch:
        return None

    pre = []
    for stmt in _impl_body(func):
        if not isinstance(stmt, ast.If) or _kind_test(stmt.test, selectors) is None:
            pre.append(stmt)                                # 振り分けでない文(読み切れない形の if も)はそのまま残す
            continue
        node = stmt
        while True:
            got = _kind_test(node.test, selectors)
            if got is None:
                return None                                 # elif の途中に読み切れない条件: 追わない
            if got[1]:
                if isinstance(node.body[-1], (ast.Return, ast.Raise)):
                    return pre + list(node.body)
                pre.extend(node.body)                       # 成り立つが下へ抜ける枝(前置きの検査など): 続きへ
                break
            if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
                node = node.orelse[0]
                continue
            if node.orelse:
                return None                                 # 最後の else(既定の枝): 追わない
            break
    return None


def _impl_reads_knob(name, letter):
    """Does the implementation of op *name* read knob *letter* (``"a"`` / ``"b"``)? True / False, or None when it
    cannot be told (``*args``, a shared dispatcher whose branch cannot be isolated).

    For one branch of a shared dispatcher: does the set-up or the op's own branch name the parameter. For any other
    function (a plain ``def``, a lambda): does its bytecode load the parameter. A parameter the code never names
    cannot change the output; one that is passed on (``_otsu(v, a, b)``) counts as read here even when the callee
    ignores it."""
    import ast
    import dis
    fn = _impl_callable(name)
    code = getattr(fn, "__code__", None)
    index = 1 if letter == "a" else 2
    if code is None or code.co_flags & (inspect.CO_VARARGS | inspect.CO_VARKEYWORDS) or code.co_argcount <= index:
        return None
    param = code.co_varnames[index]
    parsed = _impl_function(name)
    if parsed is not None and _dispatch_vars(*parsed):
        stmts = _kind_branch(*parsed)
        if stmts is None:
            return None
        return any(isinstance(n, ast.Name) and n.id == param for s in stmts for n in ast.walk(s))
    if param in code.co_cellvars:
        return True                                         # an inner function captures it
    for ins in dis.get_instructions(code):
        if ins.argval == param or (isinstance(ins.argval, tuple) and param in ins.argval):
            return True
    return False


def op_impl_source(name, limit=220, mark_cut=False):
    """The operative expression of an op's implementation (honest, universal answer
    to 'what do a and b do'): e.g. gaussian -> 'gaussian_filter(v, sigma=0.3 + 2.7 * a)'.
    Empty string if the source is unavailable (C-extension, lambda without source).
    ``limit`` cuts the text (None = everything); ``mark_cut`` appends " …" where it was cut.

    ★2026-11-15(PR #316 の独立レビュー): 族で共有する振り分け関数の op は、その op の枝だけを出す(前置きの文 +
    ``if kind == "…"`` の中身。注釈は落ちる)。従来は最初の ``return`` より後ろを全部出していて、sobel_amp に
    prewitt・roberts・kirsch・frei の枝と内部の検証メモまで 1,738 字、rotate_image に 6,026 字が出た。"""
    import ast
    op = api.find_op(name)
    if op is None:
        return ""
    text = ""
    parsed = _impl_function(name)
    stmts = _kind_branch(*parsed) if parsed is not None else None
    if stmts:                                               # 族で共有する関数の、この op の枝
        try:
            if len(stmts) == 1 and isinstance(stmts[0], ast.Return) and stmts[0].value is not None:
                text = ast.unparse(stmts[0].value)
            else:
                text = "; ".join(" ".join(ast.unparse(s).split()) for s in stmts)
        except Exception:                                   # noqa: BLE001 -- 取り出せない時は下の従来の道
            text = ""
    if not text:
        try:
            src = " ".join(inspect.getsource(op.fn).split())
        except (OSError, TypeError):
            return ""
        body = src.split("return ", 1)
        text = body[1] if len(body) == 2 else src
    if limit and len(text) > limit:
        return text[:limit] + (" …" if mark_cut else "")
    return text


def op_signature_detail(row, impl_limit=220, mark_cut=False) -> str:
    """Rich multi-line signature for the operator panel: the sort/category/HALCON
    line, each knob's role, and the implementation expression. Answers the user's
    'the arguments can't be judged' by showing exactly what a and b control."""
    if row.get("backend") == "general":
        # general-algorithm tier: a seq/scalar op, NOT an image-pipeline op. Show its
        # signature + provenance and how to run it (via the CLI), read-only.
        return ("%s   [%s → %s]\ngeneral-algorithm tier (%s) — a seq/scalar op, not an "
                "image-pipeline op\nprovenance: %s\nrun via CLI:  fullseye "
                "algo run %s --seq ..."
                % (row["name"], row["in_sort"], row["out_sort"], row["category"],
                   row.get("provenance") or "(none)", row["name"]))
    lines = [op_detail(row)]
    a_role, b_role = op_arg_roles(row["name"])
    lines.append(tr("knob a — %s") % knob_role_text(row["name"], "a", a_role))     # M3: 表に無い op を「未使用」と言わない
    lines.append(tr("knob b — %s") % knob_role_text(row["name"], "b", b_role))
    src = op_impl_source(row["name"], impl_limit, mark_cut)
    if src:
        lines.append(tr("impl: %s") % src)
    return "\n".join(lines)


_HELP_SENTENCE_CACHE = {}
_NON_ASCII_LETTERS = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]")


def _help_lead_sentence(html_text):
    """The first plain sentence of an op help page (the page's own description, not its metadata bullets)."""
    import html as _html
    for m in re.finditer(r"<p([^>]*)>(.*?)</p>", html_text, re.S | re.I):
        attrs, inner = m.group(1), m.group(2)
        if "margin:2px" in attrs or "#8b91a0" in attrs:          # metadata lines (data kinds, call, GPU ...)
            continue
        text = _html.unescape(re.sub(r"<[^>]+>", "", inner))
        text = re.sub(r"\s+", " ", text).strip()
        if not text or text.startswith(("•", "Call:")):
            continue
        cut = re.search(r"[。！？]|[.!?](?=\s|$)", text)
        sentence = text[:cut.end()] if cut else text
        return sentence[:200].strip()
    return ""


def _help_first_sentence(name, lang="en"):
    """The first sentence of ``studio_assets/op_help`` for *name* in *lang*, or "" if there is no page in that language.

    ``<name>.<lang>.html`` is the page for that language; ``<name>.html`` is the Japanese page (and, for the
    three hand-written pages, an English one) -- it is used only when its text really is in the wanted language,
    so the tooltip never shows a sentence in the wrong language."""
    key = (name, lang)
    if key in _HELP_SENTENCE_CACHE:
        return _HELP_SENTENCE_CACHE[key]
    out = ""
    try:
        base = _help_root()
        files = ["%s.html" % name] if lang == "ja" else ["%s.%s.html" % (name, lang)]
        if lang == "en":
            files.append("%s.html" % name)
        for fn in files:
            path = os.path.join(base, fn)
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as fh:
                sentence = _help_lead_sentence(fh.read())
            cjk = bool(_NON_ASCII_LETTERS.search(sentence))
            if sentence and (cjk if lang == "ja" else not cjk or lang in ("zh", "tw", "ko")):
                out = sentence
                break
    except Exception:                                # noqa: BLE001 -- a tooltip never fails the list
        out = ""
    _HELP_SENTENCE_CACHE[key] = out
    return out


def op_tooltip(row, lang=None) -> str:
    """Multi-line tooltip for an operator list item / stage.

    With *lang*, the op's own one-sentence description (first sentence of its help page in that language)
    replaces the generic "a, b are the two knobs" line; without a page in that language the text is as before."""
    if row.get("backend") == "general":
        return ("%s\ngeneral-algorithm tier (%s) — seq/scalar, not an image op\n"
                "sort: %s → %s\nprovenance: %s\nrun via CLI: fullseye algo run %s"
                % (row["name"], row["category"], row["in_sort"], row["out_sort"],
                   row.get("provenance") or "(none)", row["name"]))
    a_role, b_role = op_arg_roles(row["name"])
    sentence = _help_first_sentence(row["name"], lang) if lang else ""
    if a_role or b_role:
        knobs = "a: %s\nb: %s" % (a_role or "(op-dependent)", b_role or "(op-dependent)")
    else:
        knobs = "" if sentence else "a, b are the two knobs (each 0..1); meaning depends on the op"
    head = "%s\n%s\n" % (row["name"], sentence) if sentence else "%s\n" % row["name"]
    text = ("%sHALCON alias: %s\ncategory: %s\nsort: %s → %s"
            % (head, row.get("halcon") or "(none)", row["category"], row["in_sort"], row["out_sort"]))
    return text + ("\n" + knobs if knobs else "")


# --- HDevelop-style program syntax (parser is module-level + headless-testable) --- #
def _hdev_strip_comment(line):
    """Strip an HDevelop comment: a whole-line `*` comment, or an inline `#`."""
    s = line.strip()
    if s.startswith("*"):
        return ""
    # an inline '#' starts a comment only OUTSIDE a quoted string: dev_disp_text ('#1 coin')
    # must keep its caption (F9 review finding)
    quote = None
    for i, ch in enumerate(s):
        if quote is not None:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#":
            return s[:i].strip()
    return s


def _did_you_mean(name, names, limit=3):
    """未知の op 名に綴りの近い op 名を最大 *limit* 件(`` — did you mean a, b?``)。無ければ空文字。

    近さは difflib の一致率(綴りの打ち違い)を先に、次に「入力を含む名前」(``canny`` → ``canny_edge``)。"""
    import difflib
    low = str(name).lower()
    pool = sorted(names)
    close = difflib.get_close_matches(low, pool, n=limit, cutoff=0.6)
    out = list(close)
    if len(low) >= 3:
        out += [n for n in pool if low in n.lower() and n not in out]
    out = out[:limit]
    return (" \u2014 " + tr("did you mean %s?") % ", ".join(out)) if out else ""


def _hdev_parse_op(line, lineno, errs, names):
    """Parse one operator statement — HDevelop `op (a, b)` or the terse `op a b`.
    Returns (name, a, b) clamped to [0,1], or None (appending an error)."""
    line = line.strip()
    if "(" in line and line.endswith(")"):
        name = line[:line.index("(")].strip()
        inner = line[line.index("(") + 1:-1].strip()
        args = [p.strip() for p in inner.split(",")] if inner else []
    else:
        parts = line.split()
        name, args = parts[0], parts[1:]
    if name not in names:
        errs.append("line %d: unknown op '%s'%s" % (lineno, name, _did_you_mean(name, names))); return None
    try:
        a = float(args[0]) if len(args) > 0 and args[0] != "" else 0.5
        b = float(args[1]) if len(args) > 1 and args[1] != "" else 0.5
    except ValueError:
        errs.append("line %d: args must be numbers" % lineno); return None
    if not (math.isfinite(a) and math.isfinite(b)):
        # ★2026-11-12: `gaussian (nan, 0.5)` が a=1.0 として黙って走っていた(max/min が NaN を素通しする)
        errs.append("line %d: args must be finite numbers" % lineno); return None
    # ★P-13(2026-11-12): 0..1 の外の値はここで黙って丸めていた。丸めた事実を行ごとに残す(apply_program が画面に出す)。
    for key, val in (("a", a), ("b", b)):
        if not (0.0 <= val <= 1.0):
            shown, used = "%.6g" % val, "%.6g" % max(0.0, min(1.0, val))
            if shown != used:                          # 1.0000000001 のような丸め誤差は知らせない
                _HDEV_CLAMPED.setdefault(lineno, []).append("%s %s=%s → %s" % (name, key, shown, used))
    return (name, max(0.0, min(1.0, a)), max(0.0, min(1.0, b)))


#: 直近の :func:`parse_hdev_program_lines` が 0..1 に丸めたつまみ(行番号 → ``["gaussian a=9 → 1", …]``)。
#: 解析のたびに空にし、解析の最後に「段になった行」だけを残す(``if 0 … endif`` の中や無効の行は知らせない)。
_HDEV_CLAMPED: dict = {}

#: Program の ``for N`` が展開してよい段数の上限。正本は :mod:`fssystem` で、
#: engine/MCP と同じ値を使う。Studio は既存呼び手向けにこの公開別名を残す。
#: The single source is ``fssystem.MAX_PROGRAM_STAGES``.
MAX_PROGRAM_STAGES = engine.MAX_PROGRAM_STAGES

#: ``for N`` の拒否は値・理由・そのまま取れる次の手を 1 文にする。英語をキーに i18n.json で翻訳する。
_PROGRAM_STAGE_LIMIT_TEXT = (
    "line %d: `for %d` would expand to %d stages, above Studio's limit of %d. "
    "Studio keeps a visible row and cached result for every expanded stage, so a larger loop can exhaust memory "
    "and stop the window responding. Use a smaller N, split the pipeline, or run a batch/CLI script."
)

_PROGRAM_PLAIN_STAGE_LIMIT_TEXT = (
    "line %d: this would make %d stages, above Studio's limit of %d. "
    "Studio keeps a visible row and cached result for every stage, so a larger pipeline can exhaust memory "
    "and stop the window responding. Remove stages, split the pipeline, or run a batch/CLI script."
)


def _program_stage_limit_message(line, count, expanded, limit=MAX_PROGRAM_STAGES):
    """大きすぎる Program ``for`` 展開を、値・理由・次の手つきで現地語へ拒否する。

    Return a localised, actionable refusal for an oversized Program ``for`` expansion.

    解析器は Qt 非依存のままにする。:func:`tr` はデータだけを引く関数で、Program を解析できる時点には
    初期化済みである。``expanded`` は単なる繰り返し回数でなく、この入れ子での実際の段数なので、
    拒否した値をそのまま伝えられる。
    """
    return tr(_PROGRAM_STAGE_LIMIT_TEXT) % (int(line), int(count), int(expanded), int(limit))


def _program_plain_stage_limit_message(line, expanded, limit=MAX_PROGRAM_STAGES):
    """素の Program 行が上限を超えるときの、値・理由・次の手つきの日英拒否文。

    Return the localised actionable refusal for an ordinary Program line which
    would exceed the shared stage cap. Unlike a ``for`` error, there is no repeat
    count to show; ``expanded`` is the actual running total at the rejected line.
    """
    return tr(_PROGRAM_PLAIN_STAGE_LIMIT_TEXT) % (int(line), int(expanded), int(limit))


def hdev_last_clamped():
    """直近の Program の解析で 0..1 に丸めたつまみの一覧(行の順。``"line 3: gaussian a=9 → 1"``)。"""
    return ["line %d: %s" % (ln, msg) for ln in sorted(_HDEV_CLAMPED) for msg in dict.fromkeys(_HDEV_CLAMPED[ln])]


def _hdev_eval_cond(expr):
    """Evaluate a constant if-condition: a number (0=false) or `x <cmp> y` with
    numeric constants (< > <= >= = == != #). Unknown -> True (include the block)."""
    expr = expr.strip().replace("#", "!=")
    for sym, fn in (("<=", lambda a, b: a <= b), (">=", lambda a, b: a >= b),
                    ("==", lambda a, b: a == b), ("!=", lambda a, b: a != b),
                    ("<", lambda a, b: a < b), (">", lambda a, b: a > b),
                    ("=", lambda a, b: a == b)):
        if sym in expr:
            try:
                left, right = expr.split(sym, 1)
                return bool(fn(float(left), float(right)))
            except ValueError:
                return True
    try:
        return float(expr) != 0.0
    except ValueError:
        return True


def parse_hdev_program(text, names):
    """Parse an HDevelop-style program into a flat list of (op, a, b) stages.

    Supports operator calls (`op (a, b)` or `op a b`), `*`/`#` comments, and control
    flow that expands statically into the linear pipeline:
      * `for N ... endfor`               — repeat the block N times (loop unrolling)
      * `if <const-cond> ... [else ...] endif` — pick a branch by a constant test
    `while`/`elseif` are reported as unsupported (they need runtime control variables
    the flat pipeline model does not have). Returns (stages, errors)."""
    stages, errs, _lines = parse_hdev_program_lines(text, names)
    return stages, errs


def parse_hdev_program_lines(text, names):
    """:func:`parse_hdev_program` plus the 1-based SOURCE LINE of every emitted stage:
    ``(stages, errors, lines)`` with ``len(lines) == len(stages)``.

    Directive / comment / control-flow lines emit no stage, and an unrolled ``for``
    body maps several stages onto one line — so the editor gutter (breakpoints, the
    execution cursor, per-line timings) must go through this map rather than assume
    stage index == editor line (F2 review finding)."""
    names = set(names)
    _HDEV_CLAMPED.clear()
    errs = []
    toks = []
    byp_lines = set()
    for n, raw in enumerate(text.splitlines(), 1):
        mb = re.match(r"\s*#\s*bypassed:\s*(\S.*)$", raw)
        if mb and mb.group(1).split()[0].split("(")[0].lower() in names:
            line = _hdev_strip_comment(mb.group(1)).strip()      # "# bypassed: op (a, b)" = a switched-off stage
            byp_lines.add(n)
        else:
            line = _hdev_strip_comment(raw)
        if not line:
            continue
        head = line.split()[0].lower()
        kind = head if head in ("for", "endfor", "if", "else", "elseif",
                                "endif", "while", "endwhile") else "op"
        toks.append((kind, line, n))

    pos = [0]

    def append_stages(out, items, line):
        """Append stages only while the local parse block stays within the hard cap.

        Every recursive block uses this before extending its list, so plain lines
        and a selected ``if`` branch cannot bypass the loop-expansion guard.
        """
        expanded = len(out) + len(items)
        if expanded > MAX_PROGRAM_STAGES:
            errs.append(_program_plain_stage_limit_message(line, expanded))
            return False
        out.extend(items)
        return True

    def expect(kw, openln):
        if pos[0] < len(toks) and toks[pos[0]][0] == kw:
            pos[0] += 1
        else:
            errs.append("missing '%s' (opened at line %d)" % (kw, openln))

    def parse_block(terminators):
        out = []
        while pos[0] < len(toks):
            kind, line, n = toks[pos[0]]
            if kind in terminators:
                return out
            pos[0] += 1
            if kind == "for":
                try:
                    count = int(float(line.split()[1]))
                except (IndexError, OverflowError, ValueError):
                    errs.append("line %d: 'for' needs a count, e.g. 'for 3'" % n); count = 0
                body = parse_block(("endfor",))
                expect("endfor", n)
                # Do the multiplication only after checking the expanded size.  The old
                # ``body * count`` accepted ``for 1000000`` and allocated the whole list
                # on the GUI thread before the async runner could show progress or accept
                # a stop request.  The normal PipelineModel cache still recomputes each
                # accepted stage once, and the existing worker owns progress/stop at stage
                # boundaries; this bound protects the synchronous parse/Apply boundary.
                repeats = max(0, count)
                expanded = len(out) + len(body) * repeats
                if expanded > MAX_PROGRAM_STAGES:
                    errs.append(_program_stage_limit_message(n, repeats, expanded))
                elif body:
                    # ``expanded`` was checked before this loop.  Extending one
                    # bounded body at a time avoids materialising a second list.
                    for _ in range(repeats):
                        out.extend(body)
            elif kind == "if":
                cond = _hdev_eval_cond(line[2:].strip())
                then_body = parse_block(("else", "endif"))
                else_body = []
                if pos[0] < len(toks) and toks[pos[0]][0] == "else":
                    pos[0] += 1
                    else_body = parse_block(("endif",))
                expect("endif", n)
                append_stages(out, then_body if cond else else_body, n)
            elif kind == "while":
                errs.append("line %d: 'while' not supported — use 'for N'" % n)
                parse_block(("endwhile",)); expect("endwhile", n)
            elif kind in ("endfor", "endif", "endwhile", "else", "elseif"):
                errs.append("line %d: unexpected '%s'" % (n, kind))
            else:  # op — or a dev_*/set_system directive, which is not a pipeline stage
                head = _dev_op_head(line)
                if (head.startswith("dev_") or head in _CONFIG_DIRECTIVES
                        or head.startswith("disp_")):
                    if head.startswith("dev_") and head not in _DEV_DIRECTIVES:
                        errs.append("line %d: unsupported dev_ operator '%s'" % (n, head))
                    if head.startswith("disp_") and head not in _DISP_DIRECTIVES:
                        errs.append("line %d: unsupported disp_ operator '%s'" % (n, head))
                    continue                       # applied via extract_dev_directives
                st = _hdev_parse_op(line, n, errs, names)
                if st:
                    if n in byp_lines:
                        st = _normalise_stage(st)
                        st.bypass = True
                    append_stages(out, [(st, n)], n)  # (stage, source line)
        return out

    pairs = parse_block(())
    # Defensive final gate: each append above is bounded, but keep the parser's
    # public result fail-closed if a future control-flow form forgets that rule.
    if len(pairs) > MAX_PROGRAM_STAGES:
        errs.append(_program_plain_stage_limit_message(
            pairs[MAX_PROGRAM_STAGES][1], len(pairs)))
        pairs = pairs[:MAX_PROGRAM_STAGES]
    live = {n for st, n in pairs if not getattr(st, "bypass", False)}   # 実際に走る段の行だけ
    for ln in [ln for ln in _HDEV_CLAMPED if ln not in live]:
        del _HDEV_CLAMPED[ln]
    return [st for st, _n in pairs], errs, [n for _st, n in pairs]


#: HDevelop dev_* operators Fullseye Studio honours as display DIRECTIVES — they set
#: display state (update on/off, display range); they are NOT image pipeline stages.
#: See docs/HDEVELOP_DEV_OPS.md.
_DEV_DIRECTIVES = {"dev_update_window", "dev_update_var", "dev_update_pc",
                   "dev_update_time", "dev_update_off", "dev_update_on", "dev_set_part",
                   "dev_set_lut", "dev_clear_window",
                   "dev_set_draw", "dev_set_color", "dev_set_line_width", "dev_disp_text",
                   # window management (user spec 2026-08-30: multi-window scripts must
                   # be able to open / select / place graphics windows, like HDevelop)
                   "dev_open_window", "dev_set_window", "dev_set_window_extents",
                   "dev_close_window"}

#: HALCON colour names -> RGB in [0,1], for dev_set_color.
_HALCON_COLORS = {
    "red": (1.0, 0.0, 0.0), "green": (0.0, 1.0, 0.0), "blue": (0.0, 0.0, 1.0),
    "yellow": (1.0, 1.0, 0.0), "cyan": (0.0, 1.0, 1.0), "magenta": (1.0, 0.0, 1.0),
    "white": (1.0, 1.0, 1.0), "black": (0.0, 0.0, 0.0), "orange": (0.96, 0.62, 0.14),
    "gray": (0.5, 0.5, 0.5), "grey": (0.5, 0.5, 0.5),
}

#: Non-dev_ HALCON config operators Studio honours as program directives (set global
#: system parameters; not image pipeline stages). See docs/HDEVELOP_DEV_OPS.md (F).
_CONFIG_DIRECTIVES = {"set_system"}

#: HALCON Graphics-chapter disp_* operators Studio honours as program directives.
#: 2-D: disp_image / disp_region show a pipeline variable in the CURRENT graphics
#: window (arg = 1-based stage number; omitted/0 = the final result). 3-D:
#: disp_points3d / disp_mesh3d open (slot-reuse like dev_open_window) an
#: interactive 3-D viewer window on the same handle system; the arg is a file
#: path (mesh.read_points / mesh.read_mesh formats). disp_object_model_3d is the
#: honest HALCON-parity alias: it dispatches on the file (faces -> mesh, else
#: points). All are display directives — never image pipeline stages.
_DISP_DIRECTIVES = {"disp_image", "disp_region",
                    "disp_points3d", "disp_mesh3d", "disp_object_model_3d"}


def _dev_op_head(line):
    """The operator name of a program line ('dev_set_part' from
    'dev_set_part (0, 0, -1, -1)'), lowercased; '' if the line has no leading name."""
    m = re.match(r"\s*([A-Za-z_]\w*)", line)
    return m.group(1).lower() if m else ""


def _parse_dev_args(line):
    """Parse a dev_* directive's arguments into a list of float/str (numbers become
    float, quoted or bare words stay str). Accepts both 'op (a, b)' and 'op a b'."""
    if "(" in line:
        body = line.split("(", 1)[1].rsplit(")", 1)[0]
    else:
        parts = line.split(None, 1)
        body = parts[1] if len(parts) > 1 else ""
    args = []
    # quoted strings are single tokens — 'coins segmented' must NOT split into two args
    # (the shipped dev_* demo passes a two-word caption; splitting broke its text + row)
    for tok in re.findall(r"'[^']*'|\"[^\"]*\"|[^,\s]+", body.strip()):
        t = tok.strip("'\"")
        if not t:
            continue
        try:
            args.append(float(t))
        except ValueError:
            args.append(t)
    return args


def extract_dev_directives(text):
    """Scan an HDevelop program for supported dev_* display directives, in source
    order → list of (name, args). Comments are stripped; image-stage lines are left
    to :func:`parse_hdev_program`."""
    out = []
    for raw in text.splitlines():
        line = _hdev_strip_comment(raw)
        if line and _dev_op_head(line) in (_DEV_DIRECTIVES | _CONFIG_DIRECTIVES
                                           | _DISP_DIRECTIVES):
            out.append((_dev_op_head(line), _parse_dev_args(line)))
    return out


def _op_row(name):
    """Look up an op and return a ``list_ops``-shaped dict, or None.

    Falls back to the opt-in general-algorithm tier (``algo.py``); those rows carry
    ``backend == "general"`` so the UI shows them read-only (a different seq/scalar
    computational model, not an image-pipeline op)."""
    op = api.find_op(name)
    if op is not None:
        return {"name": op.name, "halcon": op.halcon, "category": op.category,
                "in_sort": op.in_sort, "out_sort": op.out_sort}
    try:
        import algo
        aop = algo.find_algo(name)
    except Exception:  # noqa: BLE001 - general tier is optional
        aop = None
    if aop is not None:
        return {"name": aop.name, "halcon": None, "category": "algo:" + aop.category,
                "in_sort": aop.in_sort, "out_sort": aop.out_sort,
                "backend": "general", "provenance": aop.provenance, "desc": aop.doc}
    return None


def _upstream_sort(stages, insert_at):
    """The sort that flows into insertion position *insert_at* (the "previous stage's output").

    Threads the declared sorts of the ACTIVE stages before *insert_at* with the very rule the
    runtime uses to refuse a chain (``api._check_chain_sorts`` -> ``engine._thread_sort`` /
    ``engine._compatible``), so "hidden in the operator list" means exactly "would be refused
    before any stage runs". Returns ``(sort, (index, op_name))``.

    * no active stage before *insert_at* -> ``(None, None)``: the first stage meets the input
      image, which ``api._coerce_input`` matches at the entry (a grey image into a region op is
      binarised, a mask into an image op is accepted), so the declared sort says nothing there
      and the list is not narrowed;
    * a bypassed stage is not part of the chain (same as the Problems panel);
    * an unknown op threads ``"any"`` (same as ``engine.diagnose_stages``: do not narrow past it).

    ★設計判断(2026-10-23): ``opassist.accepted_sorts`` の実測(宣言外でも通る型)はここでは使わない。
    処理列に入れた段は ``_check_chain_sorts`` が**宣言の型だけ**で拒否するので、実測で通る op を
    「受けられる」と出すと、挿入した直後に実行前拒否される。実測は値に対する目的検索
    (``studio_search.search_grouped`` の applicable 群)が既に使っている。
    """
    stages = list(stages)
    if isinstance(insert_at, bool) or not isinstance(insert_at, int):
        raise ValueError("_upstream_sort: insert_at must be an int, got %r" % (insert_at,))
    if not 0 <= insert_at <= len(stages):
        raise ValueError("_upstream_sort: insert_at=%d is outside 0..%d" % (insert_at, len(stages)))
    cur = None
    prev = None
    for i, st in enumerate(stages[:insert_at]):
        if _is_bypassed(st):
            continue
        name = engine.stage_name(st)
        op = api.find_op(name)
        cur = engine._ANY if op is None else engine._thread_sort(cur, op)
        prev = (i, name)
    return cur, prev


def _ops_accepting(rows, sort):
    """The rows (``api.list_ops`` shape) whose first input takes *sort*; all rows when *sort*
    is None. Uses ``engine._compatible`` (the runtime's chain rule). It only HIDES the others —
    nothing is converted, and a hidden op is one click away (switch the filter off)."""
    rows = list(rows)
    if sort is None:
        return rows
    return [r for r in rows if engine._compatible(sort, r.get("in_sort") or "")]


#: 検索が空の時の op の一覧の先頭(この順)。続きは ``studio_search.STAPLES`` の各組の先頭の op(定番の表が正本)。
STARTER_HEAD = ("gaussian", "median", "sobel_amp", "otsu", "threshold")

#: 1 入力の段として入れられない理由(英語が原文。画面へは ``tr()`` を通す)
NOT_INSERTABLE_TEXT = {
    "general": "‘%s’ is a general-algorithm op (seq/scalar) — run it via CLI: fullseye algo run %s",
    "two_input": "‘%s’ takes two or more inputs, so it cannot be added as a single pipeline stage "
                 "— it was not added",
    "unavailable": "‘%s’ is not available in this environment (its optional backend is not installed) "
                   "— it was not added to the pipeline",
    # M13(2026-11-13): 型つきの入力を取る台帳の op。従来は「未導入」と言い、試すとライブラリの英語の文のモーダルだった
    "ledger": "‘%s’ is a typed-ledger op: it takes typed inputs, so it runs in Tools ▸ Run a ledger op "
              "(Ctrl+Shift+L), not as a pipeline stage",
}


def op_is_ledger(name):
    """True when *name* is a typed-ledger op of the shipped index (runs with typed inputs, not as a 1-image stage)."""
    try:
        return (api._shipped_index().get(name) or {}).get("tier") == "ledger"
    except Exception:                               # noqa: BLE001 -- 索引が読めなければ台帳の op とは言わない
        return False


def op_insertable(name, row=None):
    """``(ok, reason)``: can *name* be inserted as a single pipeline stage here?

    ``reason`` is ``""`` when it can, else a key of :data:`NOT_INSERTABLE_TEXT`: ``"general"`` (the read-only
    general-algorithm tier), ``"two_input"`` (needs a second image/region) or ``"unavailable"`` (its optional
    backend is not installed). The same rule ``add_op`` refuses by, so the list never promises more than Insert does.
    """
    if row is None:
        row = _op_row(name)
    if row and row.get("backend") == "general":
        return False, "general"
    if api.find_op(name) is not None:
        return True, ""
    if op_is_ledger(name):
        return False, "ledger"
    try:
        two_input = name in api._nary_by_name()
    except Exception:                               # noqa: BLE001 - 理由の言い分けだけの為に落とさない
        two_input = False
    return False, ("two_input" if two_input else "unavailable")


def not_insertable_text(name, reason):
    """The sentence shown when *name* cannot be inserted, in the UI language."""
    text = tr(NOT_INSERTABLE_TEXT[reason])
    return text % ((name, name) if text.count("%s") == 2 else name)


def starter_ops():
    """The ops the browse list starts from: :data:`STARTER_HEAD`, then the first op of every staple group
    (``studio_search.STAPLES``), without repeats, keeping only what can be inserted in this environment."""
    import studio_search
    names = list(STARTER_HEAD)
    for _terms, ops_ in studio_search.STAPLES:
        if ops_ and ops_[0] not in names:
            names.append(ops_[0])
    return [n for n in names if op_insertable(n)[0]]


#: 最初の段(入力の画像を直接受ける段)で、2 次元の濃淡・二値・ラベルの画像が入れる入力の型。
#: ``image`` はそのまま、``region`` は入口で二値化して合わせる(``api._coerce_input``)、``any`` は何でも。
_ENTRY_2D_SORTS = ("image", "region")


def entry_sort_of(value):
    """The sort of the loaded input as the FIRST stage meets it (``"image"`` / ``"region"`` / ``"volume"`` …),
    or None when it cannot be told (then the list is not narrowed)."""
    import studio_search
    return studio_search.canonical_sort(studio_search.current_sort_of(value))


def _ops_accepting_entry(rows, entry_sort):
    """The rows whose first input can take the LOADED input at the first stage; all rows when unknown.

    A 2-D grey / binary / label image enters ``image`` ops as it is and ``region`` ops through the entry
    coercion; every other declared input (``beatcube``, ``points``, ``seq`` …) cannot take it, so those rows
    are hidden while the switch is on (they only HIDE — one click on the switch lists them again)."""
    rows = list(rows)
    if entry_sort is None:
        return rows
    if entry_sort in ("image", "region", "labels2d"):
        ok = set(_ENTRY_2D_SORTS)
        return [r for r in rows if (r.get("in_sort") or "") in ok or (r.get("in_sort") or "") == engine._ANY]
    return [r for r in rows if engine._compatible(entry_sort, r.get("in_sort") or "")]


#: 画素の読み取りの 1 行(英語が原文。画面へは ``tr()`` を通す)。座標は画像の配列の (x = 列, y = 行)。
PIXEL_READOUT_TEXT = "x=%d  y=%d   value %s (%s) / shown %s / range %s to %s"


def format_pixel_readout(info, x, y):
    """``studio_display.pixel_readout`` の結果を、座標つきの 1 行に(UI の言語)。

    ★2026-11-13(初回起動の点検 M5): 案内は「座標と値が出ます」なのに座標が出ず、文は英語の UI でも日本語だった。"""
    value = info["value"]
    value_text = value if isinstance(value, str) else format(value, ".4g")
    shown = "—" if info["display_value"] is None else str(info["display_value"])
    return tr(PIXEL_READOUT_TEXT) % (int(x), int(y), value_text, info["dtype"], shown,
                                     format(info["lo"], ".4g"), format(info["hi"], ".4g"))


#: Sample image the dev_* visualization demo loads (a collected, license-clean image).
HDEV_VISUAL_DEMO_IMAGE = "coins"

#: 利用者が起動した窓に最初に出す画像(同梱の見本。来歴とライセンスは studio_assets/sample_images/manifest.json
#: の coins = skimage.data、BSD / public domain)。ぼかし・メディアン・エッジ・二値化・粒の計数のどれでも見た目が
#: はっきり変わる(初回起動の点検 M2: 合成のデモ画像は滑らかで、ぼかしと見本の 1 番目を掛けても変わらなかった。
#: 実測の平均の変化 gaussian 0.004 → 0.034、median 0.001 → 0.030)。
#: ``build_window()`` の既定(``demo_image``)は変えない —— 試験 14 本(25 か所)と埋め込みの窓の前提を動かさない。
STARTUP_SAMPLE_IMAGE = "coins"


def sample_menu_order(names):
    """File ▸ Sample images の並び: :data:`STARTUP_SAMPLE_IMAGE` を先頭に、残りは manifest の順。

    「最初の 3 手」の 1 手目(File ▸ Sample images)を文字どおりに辿って先頭を開いても、変化の見える画像になる
    (従来の先頭は滑らかな gradient で、2・3 手目のぼかしを掛けても絵が変わらなかった)。"""
    names = list(names)
    if STARTUP_SAMPLE_IMAGE in names:
        names.remove(STARTUP_SAMPLE_IMAGE)
        names.insert(0, STARTUP_SAMPLE_IMAGE)
    return names

#: An HDevelop-style program that actually USES the dev_* visualization directives:
#: segment the coins, then draw the region as a coloured outline with a text label.
HDEV_VISUAL_DEMO = (
    "* Fullseye Studio - HDevelop dev_* visualization demo (image: coins)\n"
    "* Segment the coins, then show the region as a cyan outline with a label.\n"
    "set_system ('thread_num', 0)\n"
    "gaussian (0.4, 0.5)\n"
    "otsu (0.5, 0.5)\n"
    "dev_set_lut ('region overlay')\n"
    "dev_set_draw ('margin')\n"
    "dev_set_color ('cyan')\n"
    "dev_set_line_width (2)\n"
    "dev_disp_text ('coins segmented', 14, 14)\n"
)


def sample_code(name):
    """``(ops_string, python_source)`` for a sample recipe — the 'Sample Code' view
    (author-in-Studio, run-anywhere). Returns None for an unknown recipe. Qt-free."""
    st = recipes.stages(name)
    if st is None:
        return None
    eng = engine.FullseyeEngine([(op, a, b) for (op, a, b) in st], name=name)
    # two-tier rule: every sample ships BOTH forms - one-shot AND staged
    # (copy a single stage / branch between stages with your own if/for)
    return eng.to_ops(), eng.to_python() + chr(10) + chr(10) + eng.to_python_staged()


def sample_thumb_path(name):
    """Absolute path to the pre-rendered result thumbnail (input -> output PNG) for
    sample recipe *name*, or ``None`` if absent. Files live in
    ``studio_assets/sample_thumbs/<slug>.png`` — regenerate with
    ``py -3.11 tools/gen_sample_thumbs.py``. Qt-free -> unit-tested."""
    slug = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "studio_assets", "sample_thumbs", slug + ".png")
    return p if os.path.exists(p) else None


def shortcut_table(items):
    """``[(label, shortcut_str), ...]`` -> the non-empty, de-duplicated rows for a
    keyboard-shortcut reference (label trimmed of trailing ellipsis). Qt-free ->
    unit-tested."""
    seen = set()
    rows = []
    for label, sc in items:
        sc = (sc or "").strip()
        if not sc:
            continue
        key = (label, sc)
        if key in seen:
            continue
        seen.add(key)
        rows.append((str(label).replace("…", "").strip(), sc))
    return rows


#: コマンドパレットの別名(日本語・英語・やりたいことの言い方)。action の鍵 -> 空白区切りの語。
#: 表示する名前(label)はそのまま、検索のときだけ label + この語に当てる(STUDIO_UX_RULES §6)。
PALETTE_WORDS = {
    "project_open": "project folder open folder files explorer tree プロジェクト フォルダ フォルダを開く ファイル ツリー エクスプローラ ctrl+shift+j",
    "project_new": "project new project create folder プロジェクト 新しいプロジェクト 新規 フォルダ作成 ファイル ツリー",
    "project_panel": "project folder files explorer tree panel プロジェクト フォルダ ファイル ツリー エクスプローラ パネル",
    "params_window": "parameters parameter bundle bundles compare json yaml toml xml パラメータ 束 比べる 設定ファイル",
    "program_find": "find search 検索 探す 見つける 文字列 テキスト検索 ctrl+f",
    "program_replace": "replace substitute find and replace 置換 置き換え 置き換える 一括置換 ctrl+h",
    "program_find_next": "find next next match 次を検索 次へ 次の一致 f3",
    "program_find_prev": "find previous previous match 前を検索 前へ 前の一致 shift+f3",
    "program_comment": "comment uncomment toggle comment out コメント コメントアウト コメント解除 行コメント 無効化 ctrl+/",
    "program_help_here": "help operator reference docs documentation ヘルプ 説明 リファレンス op オペレータ 使い方 f1 shift+f1",
    "program_font_bigger": "font size zoom in bigger larger text 文字サイズ 文字 拡大 大きく フォント ズーム",
    "program_font_smaller": "font size zoom out smaller text 文字サイズ 文字 縮小 小さく フォント ズーム",
    "run_selection": "run selection selected lines partial run 選んだ行 選択 部分実行 一部だけ 実行",
    "ask_ai": "ask ai question assistant help perplexity chatgpt claude 聞く 質問 相談 AI に聞く ヘルプ",
}


def palette_filter(labels, query):
    """Rank *labels* for the command palette by a substring *query*.

    Prefix matches rank above word-start matches above bare substrings, then by
    match position and shorter label. Returns indices into *labels*, best first;
    an empty query keeps the original order. Qt-free -> unit-tested."""
    q = str(query).lower().strip()
    if not q:
        return list(range(len(labels)))
    scored = []
    for i, lbl in enumerate(labels):
        h = str(lbl).lower()
        pos = h.find(q)
        if pos < 0:
            continue
        if h.startswith(q):
            rank = 0
        elif any(sep + q in h for sep in (" ", ":", "▸")):
            rank = 1
        else:
            rank = 2
        scored.append(((rank, pos, len(h)), i))
    scored.sort(key=lambda s: s[0])
    return [i for _, i in scored]


def _looks_binary(x) -> bool:
    return np.unique(np.asarray(x)).size <= 2


def holdout_metric(out, gt):
    """An honest comparison metric for one holdout pair: IoU for equal-shape binary
    masks, PSNR (dB) for equal-shape intensity images, or None when the pair cannot be
    compared (different shapes / non-image sorts) — so nothing is over-claimed."""
    out = np.asarray(out); gt = np.asarray(gt)
    if out.ndim not in (2, 3) or out.shape != gt.shape:
        return None
    o = out.astype(np.float64); g = gt.astype(np.float64)
    if _looks_binary(o) and _looks_binary(g):
        ob = o > (o.max() * 0.5 if o.max() else 0.5)
        gb = g > (g.max() * 0.5 if g.max() else 0.5)
        union = np.logical_or(ob, gb).sum()
        return float(np.logical_and(ob, gb).sum() / union) if union else 1.0

    def _norm(x):
        m = x.max()
        return x / m if m > 1.0 else x
    mse = float(np.mean((_norm(o) - _norm(g)) ** 2))
    return 99.0 if mse <= 1e-12 else float(10.0 * np.log10(1.0 / mse))


def run_holdout(stages, image_paths, gt_paths=None):
    """Run the current pipeline over a holdout / validation image set (Codex #12).

    Returns a summary dict: per-image ``results`` (path / ok / error / out_shape / ms /
    metric) plus aggregates (n, n_ok, n_err, mean_ms, mean_metric, metric_kind). This is
    the honest 'does this pipeline hold up on unseen images' check that imgevolve gates
    on — ground truth is optional; without it only ran/failed + timing are reported.
    Qt-free -> unit-tested."""
    import time
    results = []
    metric_kind = None
    for i, p in enumerate(image_paths):
        rec = {"path": p, "ok": False, "error": "", "ms": 0.0, "out_shape": None, "metric": None}
        gt = gt_paths[i] if (gt_paths and i < len(gt_paths) and gt_paths[i]) else None
        try:
            img = api.read_image(p)
            t0 = time.perf_counter()
            out = api.run_pipeline(img, [st for st in stages if not _is_bypassed(st)])
            rec["ms"] = (time.perf_counter() - t0) * 1000.0
            rec["ok"] = True
            rec["out_shape"] = tuple(np.shape(out))
            if gt is not None:
                m = holdout_metric(out, api.read_image(gt))
                rec["metric"] = m
                if m is not None:
                    metric_kind = "IoU" if _looks_binary(np.asarray(out)) else "PSNR(dB)"
        except Exception as e:                    # a bad image / op failure must not abort the batch
            rec["error"] = str(e)
        results.append(rec)
    ok = [r for r in results if r["ok"]]
    metrics = [r["metric"] for r in ok if r["metric"] is not None]
    return {
        "n": len(results), "n_ok": len(ok), "n_err": len(results) - len(ok),
        "mean_ms": (sum(r["ms"] for r in ok) / len(ok)) if ok else 0.0,
        "mean_metric": (sum(metrics) / len(metrics)) if metrics else None,
        "metric_kind": metric_kind, "results": results,
    }


def _opengl_available() -> bool:
    """True only if a *valid* OpenGL context can actually be created.

    ``Q3DSurface`` assumes a live GL context and **segfaults** (a native access
    violation, not a catchable Python exception) when one cannot be made — the
    ``QT_QPA_PLATFORM=offscreen`` test/CI platform, a software-only build, or a
    thin Remote-Desktop session with no GPU acceleration. We therefore probe
    before ever touching QtDataVisualization: create a throwaway
    ``QOffscreenSurface`` + ``QOpenGLContext`` and only report success if the
    context is real and can be made current. ``QOpenGLContext.create()`` returns
    False (it does not crash) when GL is unavailable, so the probe itself is safe."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    try:
        from PySide6 import QtGui, QtWidgets
        if QtWidgets.QApplication.instance() is None:
            return False
        surf = QtGui.QOffscreenSurface()
        surf.create()
        if not surf.isValid():
            return False
        ctx = QtGui.QOpenGLContext()
        if not ctx.create():
            surf.destroy()
            return False
        ok = bool(ctx.makeCurrent(surf))
        if ok:
            ctx.doneCurrent()
        surf.destroy()
        return ok
    except Exception:
        return False


def show_3d_surface(heightmap, parent=None):
    """Open a rotatable 3-D surface plot of a height/depth image (Q3DSurface).
    Best-effort: returns the container widget, or None if 3-D isn't available."""
    if not _opengl_available():          # Q3DSurface segfaults without a real GL context
        return None
    try:
        from PySide6.QtDataVisualization import Q3DSurface
        from PySide6 import QtWidgets
    except Exception:
        return None
    series = _build_surface3d_series(heightmap)
    surface = Q3DSurface()
    surface.addSeries(series)
    container = QtWidgets.QWidget.createWindowContainer(surface, parent)
    container.setMinimumSize(560, 460)
    container.setWindowTitle("Fullseye Studio - 3D surface")
    container.show()
    return container


def _build_surface3d_series(heightmap):
    """高さ場から QSurface3DSeries(地形風グラデーション付き)を構築して返す。

    Ctrl+3 ビューとスクリーンショット生成(tools/gen_studio_screenshots.py)が
    同一コード経路を通るための共有ヘルパー — 撮影用に別実装を持つと実機と
    見た目が乖離する。GL 前提の呼び出し側専用(offscreen では呼ばない)。"""
    from PySide6.QtDataVisualization import (QSurface3DSeries, QSurfaceDataProxy,
                                             QSurfaceDataItem)
    from PySide6 import QtGui
    h = _downsample_grid(heightmap)
    ny, nx = h.shape
    proxy = QSurfaceDataProxy()
    rows = []
    for i in range(ny):
        row = []
        for j in range(nx):
            row.append(QSurfaceDataItem(QtGui.QVector3D(float(j), float(h[i, j]), float(i))))
        rows.append(row)
    proxy.resetArray(rows)
    series = QSurface3DSeries(proxy)
    series.setDrawMode(QSurface3DSeries.DrawSurface)
    try:
        # 高さ連動の地形風グラデーション(低=深青 → 緑 → 砂色 → 頂=白)。
        # cosmetic なので API 差異で失敗しても表示自体は落とさない(fail-soft)。
        from PySide6.QtDataVisualization import Q3DTheme
        grad = QtGui.QLinearGradient()
        grad.setColorAt(0.0, QtGui.QColor(28, 58, 138))
        grad.setColorAt(0.35, QtGui.QColor(38, 158, 118))
        grad.setColorAt(0.65, QtGui.QColor(228, 198, 92))
        grad.setColorAt(1.0, QtGui.QColor(248, 248, 248))
        series.setBaseGradient(grad)
        style = getattr(Q3DTheme, "ColorStyle", Q3DTheme).ColorStyleRangeGradient
        series.setColorStyle(style)
    except Exception:
        pass
    return series


# --------------------------------------------------------------------------- #
# Qt view (imported lazily so `import studio` works without a display).
# --------------------------------------------------------------------------- #
def _to_qimage(arr, QtGui):
    a = np.asarray(arr)
    if a.ndim == 2:
        u8 = np.ascontiguousarray(imgio.to_uint8(np.clip(a, 0, 1)))
        h, w = u8.shape
        return QtGui.QImage(u8.data, w, h, w, QtGui.QImage.Format_Grayscale8).copy()
    if a.ndim == 3 and a.shape[2] == 3:
        u8 = np.ascontiguousarray(imgio.to_uint8(np.clip(a, 0, 1)))
        h, w, _ = u8.shape
        return QtGui.QImage(u8.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()
    return None


def _knob_row_class(QtWidgets, QtCore):
    """Widget factory for ONE knob (a or b), driven by :mod:`param_specs`.

    The row always holds a RAW 0..1 spin box (exact entry — the value the op really
    receives) and, depending on the op's spec, a slider spanning the DISPLAYED range
    (float: σ in px / int: iterations …) plus a typed widget: QDoubleSpinBox with the
    unit, QSpinBox snapping to ints, QComboBox for a discrete choice (the ``(3,5,7,9)``
    kernel table), QCheckBox for a bool. A generic op keeps exactly the old two-widget
    look (0..100 slider + 0..1 spin). The model only ever stores the 0..1 knob.

    Write discipline (F3 review finding, kept): ONLY the widget the user touched
    emits; the siblings are mirrored with signals blocked, and the untouched knob is
    never rewritten from a coarse widget."""
    PS = param_specs

    class KnobRow(QtCore.QObject):
        SLIDER_MAX_STEPS = 2000
        TYPED_WIDTH = 118                      # px: the typed widget's fixed width (kept even while hidden)

        def __init__(self, letter, parent=None, raw=None, slider=True, raw_tip=None):
            super().__init__(parent)
            self.letter = letter
            self.spec = dict(PS.GENERIC_FLOAT)
            self.changed = None                       # callback(knob, source) set by the owner
            self.label = QtWidgets.QLabel(letter)
            self.slider = None
            if slider:
                self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
                self.slider.setRange(0, 100)
                # 選んだ spec が choice / bool だと slider は隠れる。Linux の style では表示中だけ
                # 15 px の最小幅を持つため、段を選ぶたびに dock の最小幅まで変わっていた。横は
                # layout の stretch で割り当て、size hint は幅の下限に数えない。
                # A choice/bool spec hides the slider. Some Linux styles otherwise add its 15 px
                # minimum only while visible, making the dock minimum depend on the selected stage.
                _slider_policy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Ignored,
                                                       QtWidgets.QSizePolicy.Fixed)
                _slider_policy.setRetainSizeWhenHidden(True)  # spacing / 配置の間隔も spec 間で一定にする
                self.slider.setSizePolicy(_slider_policy)
                self.slider.setToolTip("Knob %s (0..1) — meaning depends on the selected op" % letter)
                self.slider.valueChanged.connect(self._from_slider)
            if raw is None:
                raw = QtWidgets.QDoubleSpinBox()
                raw.setRange(0.0, 1.0); raw.setSingleStep(0.01); raw.setDecimals(3)
                raw.setToolTip(raw_tip or ("Knob %s — type an exact value (0..1)" % letter))
            self.raw = raw
            self.raw.valueChanged.connect(self._from_raw)
            # typed presentation widgets, one per spec kind, in a stack
            self.typed = QtWidgets.QStackedWidget()
            self.fspin = QtWidgets.QDoubleSpinBox(); self.fspin.setKeyboardTracking(False)
            self.ispin = QtWidgets.QSpinBox(); self.ispin.setKeyboardTracking(False)
            self.combo = QtWidgets.QComboBox()
            self.check = QtWidgets.QCheckBox("on")
            for w in (self.fspin, self.ispin, self.combo, self.check):
                self.typed.addWidget(w)
            # P-12 (2026-11-12): each typed widget says what it is until a spec supplies a more exact hint
            self._default_tips = ((self.fspin, "Value in this knob's real unit. The small box on the right holds the same "
                                                 "knob as an exact 0..1 number"),
                                  (self.ispin, "Whole-number value for this knob, for example a number of iterations"),
                                  (self.combo, "Pick one of the values this operator accepts for this knob"),
                                  (self.check, "Switch this option on or off"))
            for _w, _t in self._default_tips:
                _w.setToolTip(tr(_t))
            self.typed.setVisible(False)
            _sp = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
            _sp.setRetainSizeWhenHidden(True)
            self.typed.setSizePolicy(_sp)
            # ★2026-11-12: op を選ぶたびに右パネルが約 190px 広がった。typed 欄が spec の種類で 0〜110px と
            #   変わり、隠れると幅ゼロになっていたため。常に同じ幅を取る(隠れても保つ)。
            self.typed.setFixedWidth(self.TYPED_WIDTH)
            self.fspin.valueChanged.connect(lambda v: self._from_typed(v))
            self.ispin.valueChanged.connect(lambda v: self._from_typed(v))
            self.combo.currentIndexChanged.connect(lambda i: self._from_typed(i))
            self.check.toggled.connect(lambda t: self._from_typed(t))
            self._mirroring = False

        # ---- spec / presentation --------------------------------------------- #
        def _blocked(self, *widgets):
            class _B:
                def __enter__(_s):
                    for w in widgets:
                        w.blockSignals(True)

                def __exit__(_s, *a):
                    for w in widgets:
                        w.blockSignals(False)
            return _B()

        def set_spec(self, spec):
            """Configure the widgets for a spec dict (see param_specs) — ranges, unit,
            decimals, choice names — without emitting a change."""
            self.spec = dict(spec or PS.GENERIC_FLOAT)
            sp = self.spec
            kind = sp.get("kind", "float")
            generic = PS.is_generic(sp) or kind == "unused"
            page = None
            with self._blocked(self.fspin, self.ispin, self.combo, self.check,
                               *([self.slider] if self.slider else [])):
                if kind == "float" and not generic:
                    step = float(sp.get("step") or 0.001)
                    self.fspin.setDecimals(PS.decimals_for(step))
                    self.fspin.setRange(float(sp["min"]), float(sp["max"]))
                    self.fspin.setSingleStep(step)
                    self.fspin.setSuffix((" " + sp["unit"]) if sp.get("unit") else "")
                    page = self.fspin
                    if self.slider:
                        self.slider.setRange(0, self._float_steps())
                elif kind == "int":
                    self.ispin.setRange(int(sp["min"]), int(sp["max"]))
                    self.ispin.setSuffix((" " + sp["unit"]) if sp.get("unit") else "")
                    page = self.ispin
                    if self.slider:
                        self.slider.setRange(int(sp["min"]), int(sp["max"]))
                elif kind == "choice":
                    self.combo.clear()
                    unit = sp.get("unit")
                    self.combo.addItems([("%s %s" % (c, unit)) if unit else str(c)
                                         for c in (sp.get("choices") or [])])
                    page = self.combo
                    if self.slider:
                        # ★2026-11-12: 前の spec の範囲が残っていた(percentile の後に開くと 5..95 のままで
                        # 1.0 に届かず、int の後だと右端が knob 0.04 になって窓が黙って 3 に変わる)。
                        self.slider.setRange(0, 100)            # choice のスライダは生のつまみ 0..100
                elif kind == "bool":
                    self.check.setText(sp.get("label") or "on")
                    page = self.check
                if page is None and self.slider:
                    self.slider.setRange(0, 100)            # generic / unused: raw 0..100
            if page is not None:
                self.typed.setCurrentWidget(page)
            self.typed.setVisible(page is not None)
            if self.slider:
                self.slider.setVisible(kind not in ("choice", "bool"))
            tip = tr(sp.get("doc") or "")
            src = sp.get("source")
            if src and src not in ("docstring", "docs/ops"):
                tip = (tip + "\n" if tip else "") + "source: " + src
            for w in (self.typed, self.label):
                w.setToolTip(tip)
            for w, dflt in self._default_tips:
                w.setToolTip(tip or tr(dflt))
            self.label.setText(_spec_head(sp, self.letter))

        def set_enabled(self, on):
            """Enable/disable the editing widgets. An 'unused' knob is greyed out entirely, the raw 0..1 box
            included (★2026-11-13 M3: the raw box stayed live, so otsu's knobs could be "moved" for nothing);
            the stored value is still shown."""
            unused = self.spec.get("kind") == "unused"
            if self.slider:
                self.slider.setEnabled(bool(on) and not unused)
            self.typed.setEnabled(bool(on) and not unused)
            self.raw.setEnabled(bool(on) and not unused)

        # ---- value mapping ---------------------------------------------------- #
        def _float_steps(self):
            sp = self.spec
            step = float(sp.get("step") or 0.001)
            span = float(sp["max"]) - float(sp["min"])
            n = int(round(abs(span) / step)) if step > 0 else 100
            return max(1, min(self.SLIDER_MAX_STEPS, n))

        def knob_to_pos(self, knob):
            """0..1 knob -> slider position under the current spec."""
            sp = self.spec
            kind = sp.get("kind", "float")
            if kind == "float" and not PS.is_generic(sp):
                d = PS.knob_to_display(sp, knob)
                step = float(sp.get("step") or 0.001)
                return int(round((d - float(sp["min"])) / step))
            if kind == "int":
                return int(PS.knob_to_display(sp, knob))
            return int(round(float(knob) * 100))            # generic / unused: 0..100 raw

        def pos_to_knob(self, pos):
            sp = self.spec
            kind = sp.get("kind", "float")
            if kind == "float" and not PS.is_generic(sp):
                step = float(sp.get("step") or 0.001)
                return PS.display_to_knob(sp, float(sp["min"]) + int(pos) * step)
            if kind == "int":
                return PS.display_to_knob(sp, int(pos))
            return float(pos) / 100.0

        def display_text(self, knob):
            """'a · blur σ: 1.08 px  (0.290)' / 'a: 0.29' for the panel label."""
            sp = self.spec
            head = _spec_head(sp, self.letter)
            if sp.get("kind") == "unused":
                return "%s  ·  %s  (%.3f)" % (head, tr("unused by this op"), float(knob))
            if PS.is_generic(sp):
                return "%s: %.3f" % (head, float(knob))
            return "%s: %s  (%s %.3f)" % (head, PS.format_display(sp, knob), tr("knob"), float(knob))

        # ---- writes ------------------------------------------------------------ #
        def set_knob(self, knob, source=None):
            """Mirror a 0..1 knob into every widget except *source* (signals blocked)."""
            sp = self.spec
            kind = sp.get("kind", "float")
            with self._blocked(self.fspin, self.ispin, self.combo, self.check, self.raw,
                               *([self.slider] if self.slider else [])):
                if source != "raw":
                    self.raw.setValue(float(knob))
                if self.slider and source != "slider":
                    self.slider.setValue(self.knob_to_pos(knob))
                if source != "typed":
                    d = PS.knob_to_display(sp, knob)
                    if kind == "float" and not PS.is_generic(sp):
                        self.fspin.setValue(float(d))
                    elif kind == "int":
                        self.ispin.setValue(int(d))
                    elif kind == "choice":
                        self.combo.setCurrentIndex(int(d))
                    elif kind == "bool":
                        self.check.setChecked(bool(d))
            self.label.setText(self.display_text(knob))

        def _emit(self, knob, source):
            knob = min(1.0, max(0.0, float(knob)))
            self.set_knob(knob, source=source)
            if self.changed is not None:
                self.changed(knob, source)

        def short_knob(self, knob):
            """L6: the shortest decimal (2..6 places) of *knob* that lands on the same slider position and the
            same shown value, so the code reads ``bilateral (0.847, 0.5)`` instead of
            ``(0.8466666666666667, 0.5)`` and reads back to exactly the stored knob (repr round-trips)."""
            k = min(1.0, max(0.0, float(knob)))
            pos = self.knob_to_pos(k)
            shown = PS.format_display(self.spec, k)
            for places in range(2, 7):
                q = round(k, places)
                if 0.0 <= q <= 1.0 and self.knob_to_pos(q) == pos and PS.format_display(self.spec, q) == shown:
                    return q
            return k

        def _from_slider(self, pos):
            self._emit(self.short_knob(self.pos_to_knob(pos)), "slider")

        def _from_raw(self, v):
            self._emit(float(v), "raw")

        def _from_typed(self, v):
            sp = self.spec
            kind = sp.get("kind", "float")
            if kind == "choice":
                v = self.combo.currentIndex()
            elif kind == "bool":
                v = self.check.isChecked()
            self._emit(PS.display_to_knob(sp, v), "typed")         # 打った値はそのまま(L6 の短縮はスライダだけ)

        def typed_value(self):
            """The current DISPLAYED value (what the typed widget shows)."""
            kind = self.spec.get("kind", "float")
            if kind == "int":
                return self.ispin.value()
            if kind == "choice":
                return self.combo.currentIndex()
            if kind == "bool":
                return self.check.isChecked()
            return self.fspin.value()

    return KnobRow


class _ViewSyncMixin:
    """The "moves together" half of an image view (mixed in before ``QGraphicsView``): the three methods a
    :class:`ViewSyncGroup` calls (``sync_state`` / ``sync_apply`` / ``sync_cursor``) and the hooks the view
    calls back (``_sync_zoomed`` after a zoom or fit, ``_sync_scrolled`` on a pan, ``_sync_hover`` on a mouse move).

    A replay is applied under ``_sync_applying`` so it never echoes back; the view that was driven by
    the user is the only one that notifies the group."""

    def _sync_init(self):
        self._sync_group = None
        self._sync_applying = False
        self._sync_zooming = False
        self._fitted = False
        self._cross = None
        self._cross_pos = None
        self.horizontalScrollBar().valueChanged.connect(self._sync_scrolled)
        self.verticalScrollBar().valueChanged.connect(self._sync_scrolled)

    def sync_state(self):
        from PySide6 import QtGui
        vp = self.viewport()
        return {"transform": QtGui.QTransform(self.transform()),
                "h": self.horizontalScrollBar().value(), "v": self.verticalScrollBar().value(),
                "size": (vp.width(), vp.height()), "center": self.mapToScene(vp.rect().center()),
                "fitted": bool(self._fitted)}

    def sync_apply(self, st, full=True):
        """Replay another member's view: its scale (``full``) and its scroll offsets. Panes of the same
        size take the offsets as they are (same offsets = same picture part); panes of another size
        centre on the same image point instead, since the same offsets would show another part."""
        self._sync_applying = True
        try:
            if full:
                self.setTransform(st["transform"])
                self._fitted = bool(st.get("fitted"))
            vp = self.viewport()
            if (vp.width(), vp.height()) == tuple(st["size"]):
                self.horizontalScrollBar().setValue(st["h"])
                self.verticalScrollBar().setValue(st["v"])
            else:
                self.centerOn(st["center"])
        finally:
            self._sync_applying = False

    def _sync_scrolled(self, _v=0):
        if self._sync_applying or self._sync_zooming or self._sync_group is None:
            return
        self._fitted = False
        self._sync_group.notify_view(self, False)

    def _sync_zoomed(self):
        """The user (or a Fit / 1:1 button) changed this view's scale: replay it in the group, once."""
        g = self._sync_group
        if g is not None and not self._sync_applying:
            g.notify_view(self, True)

    def _sync_hover(self, e):
        g = self._sync_group
        if g is not None and not self._sync_applying:
            self.sync_cursor(None)                       # the pane the mouse is in shows the real cursor, not a crosshair
            p = self.mapToScene(e.position().toPoint())
            g.notify_cursor(self, (p.x(), p.y()))

    def sync_cursor(self, pos):
        """Show the crosshair at image coordinate *pos* ``(x, y)`` (None: hide it)."""
        from PySide6 import QtGui, QtWidgets
        if pos is None:
            self._cross_pos = None
            if self._cross is not None:
                self._cross.setVisible(False)
            return
        sc = self.scene()
        if sc is None:
            return
        if self._cross is None:
            self._cross = QtWidgets.QGraphicsPathItem()
            pen = QtGui.QPen(QtGui.QColor(_C("annot")))
            pen.setCosmetic(True)
            pen.setWidth(1)
            self._cross.setPen(pen)
            self._cross.setZValue(100)
            sc.addItem(self._cross)
        x, y = float(pos[0]), float(pos[1])
        r = sc.sceneRect()
        path = QtGui.QPainterPath()
        path.moveTo(r.left(), y); path.lineTo(r.right(), y)
        path.moveTo(x, r.top()); path.lineTo(x, r.bottom())
        self._cross.setPath(path)
        self._cross.setVisible(True)
        self._cross_pos = (x, y)

    def crosshair_pos(self):
        """Where this view's synchronised crosshair is, in image coordinates, or None."""
        return self._cross_pos

    def leaveEvent(self, e):
        super().leaveEvent(e)
        g = self._sync_group
        if g is not None and not self._sync_applying:
            g.notify_cursor(self, None)


def _sync_view_class(QtWidgets, QtGui, QtCore):
    """A zoom / pan picture pane that can join a :class:`ViewSyncGroup` (the Stage in -> out panes and the
    A / B panes). Wheel = zoom at the cursor, drag = pan; it keeps the pixmap it was given (``pixmap()``),
    fits a new picture to the pane (and refits on resize until the user zooms), and writes a message
    instead of a picture when there is none."""

    class SyncView(_ViewSyncMixin, QtWidgets.QGraphicsView):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setScene(QtWidgets.QGraphicsScene(self))
            self._item = QtWidgets.QGraphicsPixmapItem()
            self._item.setTransformationMode(QtCore.Qt.FastTransformation)   # zoomed pixels stay visible
            self.scene().addItem(self._item)
            self.setDragMode(QtWidgets.QGraphicsView.ScrollHandDrag)
            self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
            self.setMouseTracking(True)
            _surround_view(self)                     # compare panes: neutral ground like the main view
            self.setMinimumSize(120, 90)
            self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
            self._pm = None
            self._msg = ""
            self._sync_init()
            self._fitted = True

        def set_source(self, pm, msg=""):
            """Show *pm* (a QPixmap) or, when it is None / null, the message *msg*."""
            self._msg = msg or ""
            if pm is None or pm.isNull():
                self._pm = None
                self._item.setPixmap(QtGui.QPixmap())
                self.viewport().update()
                return
            same = self._pm is not None and self._pm.size() == pm.size()
            self._pm = pm
            self._item.setPixmap(pm)
            self.scene().setSceneRect(QtCore.QRectF(pm.rect()))
            if not same:
                self.fit()                               # a picture of another size starts fitted

        def pixmap(self):
            return self._pm

        def fit(self):
            if self._pm is None:
                return
            self._sync_zooming = True
            try:
                self.fitInView(self._item, QtCore.Qt.KeepAspectRatio)
            finally:
                self._sync_zooming = False
            self._fitted = True
            self._sync_zoomed()

        def resizeEvent(self, e):
            was = self._fitted
            self._sync_zooming = True                    # the scroll bars re-ranging on a resize are not a user pan
            try:
                super().resizeEvent(e)
            finally:
                self._sync_zooming = False
            self._fitted = was
            if was and self._pm is not None:
                self.fit()

        def wheelEvent(self, e):
            f = 1.25 if e.angleDelta().y() > 0 else 0.8
            if not 0.02 <= self.transform().m11() * f <= 64.0:
                return
            self._fitted = False
            self._sync_zooming = True
            try:
                self.scale(f, f)
            finally:
                self._sync_zooming = False
            self._sync_zoomed()

        def mousePressEvent(self, e):
            self._fitted = False
            super().mousePressEvent(e)

        def mouseMoveEvent(self, e):
            super().mouseMoveEvent(e)
            self._sync_hover(e)

        def drawForeground(self, painter, rect):
            if self._pm is None and self._msg:
                painter.save()
                painter.resetTransform()
                painter.setPen(QtGui.QColor(_C("muted")))
                painter.drawText(self.viewport().rect(), QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, self._msg)
                painter.restore()

    return SyncView


def _image_view_class(QtWidgets, QtGui, QtCore):
    """A zoom/pan image viewer (wheel = zoom at cursor, drag = pan)."""
    class ImageView(_ViewSyncMixin, QtWidgets.QGraphicsView):
        #: tests set this False so contextMenuEvent builds the menu without the
        #: blocking ``QMenu.exec`` (the built menu is kept in ``_last_context_menu``)
        CONTEXT_MENU_EXEC = True

        def __init__(self, tools=False):
            super().__init__()
            self._scene = QtWidgets.QGraphicsScene(self)
            self.setScene(self._scene)
            self._item = self._scene.addPixmap(QtGui.QPixmap())
            self.setDragMode(QtWidgets.QGraphicsView.ScrollHandDrag)
            self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
            _surround_view(self)
            # ★2026-11-12: 380x380 の下限は主画像欄(MDI の中)より大きく、欄の下が切れた(窓に合わせても収まらない)。
            #   欄に収まる下限にする。別窓(tools=True)は従来どおり。
            self.setMinimumSize(380, 380) if tools else self.setMinimumSize(200, 140)
            self.setMouseTracking(True)
            self._data = None
            self._text_items = []                    # dev_disp_text annotations (scene items)
            self.hover_cb = None                     # set by build_window
            self.click_cb = None                     # optional pixel-click callback (x, y)
            self._press_pos = None                   # to tell a click from a pan drag
            self._ctx_items = None                   # context-menu items (list or callable)
            self._last_context_menu = None
            self.save_cb = None                      # optional (view) -> None for Save image…
            self.actions = {}                        # own QActions (secondary windows)
            self._tools = None                       # overlay icon strip (secondary windows)
            self.roi_cb = None                       # optional callback(rect | None), rect = (x0, y0, x1, y1) in pixels
            self._band = None                        # Shift+drag rubber band (a region of interest)
            self._band_origin = None
            self._roi_item = None
            self._sync_init()
            if tools:
                self._build_own_actions()
                self._build_tools_strip()

        # ---- own actions + overlay strip (secondary graphics windows) ---------- #
        def _build_own_actions(self):
            """Fit / 1:1 / zoom / save / copy as QActions owned by THIS view, so the
            overlay strip and the right-click menu share one handler each."""
            def _a(text, tip, cb, icon=None):
                act = QtGui.QAction(text, self)
                act.setToolTip(tip); act.setStatusTip(tip)
                if icon:
                    _themed_icon(act, icon)
                act.triggered.connect(lambda _=False: cb())
                return act
            self.actions = {
                "fit": _a("Fit to window", "Fit the image to this window", self.fit, "fit"),
                "actual_size": _a("Actual size (1:1)", "Reset zoom to 1:1", self.reset_zoom, "actual"),
                "zoom_in": _a("Zoom in", "Zoom this window in", lambda: self.zoom(1.25), "zin"),
                "zoom_out": _a("Zoom out", "Zoom this window out", lambda: self.zoom(0.8), "zout"),
                "save": _a("Save image…", "Save this window's image as a PNG", self.save_image, "save"),
                "copy": _a("Copy image", "Copy this window's image to the clipboard", self.copy_image),
            }
            self.set_context_actions(lambda: [self.actions["fit"], self.actions["actual_size"],
                                              self.actions["zoom_in"], self.actions["zoom_out"], None,
                                              self.actions["save"], self.actions["copy"]])

        def _build_tools_strip(self):
            """A thin floating icon strip (Fit · 1:1 · + · − · Save) in the top-left
            corner of the viewport, mirroring the primary window's strip (pillar 3:
            secondary graphics window symmetry). Lives INSIDE the view so the MDI
            sub-window widget stays the ImageView (``_graphics_view_of`` contract)."""
            strip = QtWidgets.QWidget(self)
            strip.setObjectName("view_tools")
            _themed_style(strip, "#view_tools {{ background: {chrome_rgba}; border-radius: 6px; }}")
            lay = QtWidgets.QHBoxLayout(strip)
            lay.setContentsMargins(3, 3, 3, 3); lay.setSpacing(2)
            self.tool_buttons = {}
            for key in ("fit", "actual_size", "zoom_in", "zoom_out", "save"):
                b = QtWidgets.QToolButton(strip)
                b.setDefaultAction(self.actions[key])
                b.setToolButtonStyle(QtCore.Qt.ToolButtonIconOnly)
                b.setIconSize(QtCore.QSize(16, 16)); b.setFixedSize(24, 24)
                b.setProperty("iconOnly", True); b.setProperty("keepSize", True)   # overlay strip: fixed 24 px
                b.setAccessibleName(self.actions[key].text())
                b.setCursor(QtCore.Qt.PointingHandCursor)
                lay.addWidget(b)
                self.tool_buttons[key] = b
            strip.adjustSize()
            strip.move(6, 6)
            strip.raise_()
            self._tools = strip

        def resizeEvent(self, e):
            was = self._fitted
            self._sync_zooming = True                # 大きさが変わってスクロールバーの範囲が動くのは利用者のパンではない
            try:
                super().resizeEvent(e)
            finally:
                self._sync_zooming = False
            self._fitted = was
            if was and not self._item.pixmap().isNull():
                self.fit()                           # 合わせた状態なら、新しい欄の実寸で合わせ直す
            if self._tools is not None:
                self._tools.move(6, 6); self._tools.raise_()
            self._place_notice()

        def save_image(self):
            """Save what this window shows: the data array when known (imgio.save,
            full precision), else the pixmap. ``save_cb`` (set by the main window)
            takes over when present so the app-wide dialog / flash is reused."""
            if self.save_cb is not None:
                self.save_cb(self)
                return
            pm = self._item.pixmap()
            if pm.isNull():
                return
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save image", "view.png",
                                                            "PNG (*.png);;All files (*)")
            if not path:
                return
            try:
                def write(temporary):
                    if self._data is not None and np.asarray(self._data).ndim in (2, 3):
                        imgio.save(temporary, self._data)
                    elif not pm.save(temporary):
                        raise OSError("image encoder refused the temporary output")
                atomic_write(path, write, suffix=os.path.splitext(path)[1] or ".tmp")
            except Exception as e:
                ERROR_HOOK(self, "Could not save image", "%s\n\n%s" % (path, e))

        def copy_image(self):
            pm = self._item.pixmap()
            if not pm.isNull():
                QtWidgets.QApplication.clipboard().setPixmap(pm)

        # ---- right-click context menu ----------------------------------------- #
        def set_context_actions(self, items):
            """*items*: list (or callable returning a list) of QAction | QMenu | None
            (separator). The primary view is given the app's own QActions (Fit, 1:1,
            zoom, Save result / Save view as shown / Copy, the Display-mode submenu,
            3-D surface) — no handler is duplicated."""
            self._ctx_items = items

        def build_context_menu(self):
            menu = QtWidgets.QMenu(self)
            items = self._ctx_items() if callable(self._ctx_items) else self._ctx_items
            for it in items or []:
                if it is None:
                    menu.addSeparator()
                elif isinstance(it, QtWidgets.QMenu):
                    menu.addMenu(it)
                else:
                    menu.addAction(it)
            self._last_context_menu = menu
            return menu

        def contextMenuEvent(self, e):
            if not self._ctx_items:
                return super().contextMenuEvent(e)
            menu = self.build_context_menu()
            if menu.isEmpty():
                return
            e.accept()
            if self.CONTEXT_MENU_EXEC:
                menu.exec(e.globalPos())

        def set_pixmap(self, pm):
            self.clear_text()                        # a fresh render starts without stale annotations
            self._item.setPixmap(pm)
            self._scene.setSceneRect(QtCore.QRectF(pm.rect()))

        def disp_text(self, row, col, text, color=(1.0, 1.0, 1.0)):
            """dev_disp_text: add a text annotation at image (row, col) on the current
            window. Persists over the pixmap until the next render or dev_clear_window."""
            item = self._scene.addText(str(text))
            item.setDefaultTextColor(QtGui.QColor.fromRgbF(*[float(c) for c in color[:3]]))
            item.setPos(float(col), float(row))      # scene is (x=col, y=row)
            self._text_items.append(item)
            return item

        def clear_text(self):
            for it in self._text_items:
                try:
                    self._scene.removeItem(it)
                except Exception:
                    pass
            self._text_items = []

        def set_data(self, arr):
            self._data = np.asarray(arr) if arr is not None else None

        # ---- region of interest: Shift + drag a rectangle, Shift + click clears it ---------- #
        def set_roi_rect(self, rect):
            """Draw (or, with None, remove) the dashed region-of-interest rectangle (pixels ``x0, y0, x1, y1``)."""
            if self._roi_item is not None:
                try:
                    self._scene.removeItem(self._roi_item)
                except Exception:
                    pass
                self._roi_item = None
            if rect is None:
                return
            x0, y0, x1, y1 = rect
            pen = QtGui.QPen(QtGui.QColor(_C("annot")))
            pen.setCosmetic(True); pen.setStyle(QtCore.Qt.DashLine)
            self._roi_item = self._scene.addRect(QtCore.QRectF(x0, y0, x1 - x0, y1 - y0), pen)
            self._roi_item.setZValue(50)

        def _band_to_rect(self, pos):
            """The rubber band (origin .. *pos*) as an image rectangle clipped to the picture, or None if it is a click."""
            r = QtCore.QRect(self._band_origin, pos).normalized()
            pm = self._item.pixmap()
            if pm.isNull() or r.width() < 3 or r.height() < 3:
                return None
            sr = self.mapToScene(r).boundingRect()
            x0, y0 = max(0, int(math.floor(sr.left()))), max(0, int(math.floor(sr.top())))
            x1, y1 = min(pm.width(), int(math.ceil(sr.right()))), min(pm.height(), int(math.ceil(sr.bottom())))
            return (x0, y0, x1, y1) if (x1 - x0 >= 2 and y1 - y0 >= 2) else None

        def mouseMoveEvent(self, e):
            if self._band_origin is not None:
                self._band.setGeometry(QtCore.QRect(self._band_origin, e.position().toPoint()).normalized())
                return
            super().mouseMoveEvent(e)
            self._sync_hover(e)
            if self._data is not None and self.hover_cb is not None:
                p = self.mapToScene(e.position().toPoint())
                x, y = int(p.x()), int(p.y())
                h, w = self._data.shape[:2]
                if 0 <= x < w and 0 <= y < h:
                    self.hover_cb(x, y, self._data[y, x])

        def mousePressEvent(self, e):
            self._press_pos = e.position().toPoint()
            if e.button() == QtCore.Qt.LeftButton and (e.modifiers() & QtCore.Qt.ShiftModifier):
                self._band_origin = self._press_pos                 # Shift + drag: a rubber band, not a pan
                if self._band is None:
                    self._band = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Rectangle, self.viewport())
                self._band.setGeometry(QtCore.QRect(self._band_origin, QtCore.QSize()))
                self._band.show()
                return
            super().mousePressEvent(e)

        def mouseReleaseEvent(self, e):
            # A CLICK (press+release without a pan drag) maps to an image pixel and
            # fires click_cb — the Feature-inspection dialog uses it for
            # "click a region -> select its table row". A drag (ScrollHandDrag pan)
            # moves further than the 4-px slop and is NOT a click.
            if self._band_origin is not None:
                rect = self._band_to_rect(e.position().toPoint())
                self._band.hide()
                self._band_origin = None
                self._press_pos = None
                if self.roi_cb is not None:
                    self.roi_cb(rect)                              # None (a Shift+click) clears the region
                return
            super().mouseReleaseEvent(e)
            pos = e.position().toPoint()
            if (self.click_cb is not None and self._data is not None
                    and self._press_pos is not None
                    and (pos - self._press_pos).manhattanLength() <= 4):
                p = self.mapToScene(pos)
                x, y = int(p.x()), int(p.y())
                h, w = self._data.shape[:2]
                if 0 <= x < w and 0 <= y < h:
                    self.click_cb(x, y)
            self._press_pos = None

        def clear(self):
            self.clear_text()
            self._item.setPixmap(QtGui.QPixmap())
            self._data = None

        def set_message(self, text):
            """Show a centred message instead of an image (empty / non-raster state)."""
            w = max(self.viewport().width(), 420)
            h = max(self.viewport().height(), 300)
            pm = QtGui.QPixmap(w, h)
            pm.fill(QtGui.QColor(_C("chrome")))
            p = QtGui.QPainter(pm)
            p.setPen(QtGui.QColor(_C("text")))       # P-20: a clearly readable text colour on the chrome ground
            f = p.font(); f.setPointSize(13); p.setFont(f)
            # P-03: wrap long messages (a type-mismatch sentence used to be one line cut off on both sides)
            p.drawText(pm.rect().adjusted(32, 24, -32, -24),
                       int(QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap), text)
            p.end()
            self.set_pixmap(pm)
            self._data = None
            self.reset_zoom()

        # ---- a notice laid over the picture (P-04: "this is the previous result, not applied") ---- #
        def set_notice(self, text):
            """Show *text* in a wrapped banner at the top of the picture; ``None`` / "" removes it."""
            lab = getattr(self, "_notice", None)
            if not text:
                if lab is not None:
                    lab.hide()
                return
            if lab is None:
                lab = QtWidgets.QLabel(self.viewport())
                lab.setObjectName("view_notice")
                lab.setWordWrap(True)
                lab.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
                _themed_style(lab, "#view_notice {{ background: {warn_bg}; color: {text}; border: 1px solid {warn};"
                                   " border-radius: 6px; padding: 6px 10px; }}")
                lab.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, False)
                self._notice = lab
            lab.setText(text)
            self._place_notice()
            lab.show(); lab.raise_()

        def notice_text(self):
            lab = getattr(self, "_notice", None)
            return lab.text() if lab is not None and not lab.isHidden() else ""

        def _place_notice(self):
            lab = getattr(self, "_notice", None)
            if lab is None:
                return
            w = max(120, self.viewport().width() - 24)
            lab.setFixedWidth(w)
            lab.setFixedHeight(lab.fontMetrics().boundingRect(
                0, 0, w - 24, 10000, int(QtCore.Qt.TextWordWrap), lab.text()).height() + 20)
            lab.move(12, 12 + (34 if self._tools is not None else 0))

        def _scaled(self, f):
            """Scale by *f* and tell the sync group once (the scroll bars moving meanwhile are not a pan)."""
            self._fitted = False                     # 利用者が倍率を変えた: 以後は大きさ変更で勝手に合わせ直さない
            self._sync_zooming = True
            try:
                self.scale(f, f)
            finally:
                self._sync_zooming = False
            self._sync_zoomed()

        def wheelEvent(self, e):
            self._scaled(1.25 if e.angleDelta().y() > 0 else 0.8)

        def zoom(self, f):
            self._scaled(f)

        def reset_zoom(self):
            self._fitted = False
            self.resetTransform()
            self._sync_zoomed()

        def fit(self):
            if not self._item.pixmap().isNull():
                self._sync_zooming = True
                try:
                    self.fitInView(self._item, QtCore.Qt.KeepAspectRatio)
                finally:
                    self._sync_zooming = False
                self._fitted = True
                self._sync_zoomed()

        def set_pixmap_keep_view(self, pm):
            """Swap the pixmap but KEEP the current zoom/pan when the image geometry is
            unchanged (a re-render after a knob tweak). Returns True if the view was
            preserved, False if the size changed (the caller should then fit())."""
            same = (not self._item.pixmap().isNull()
                    and self._item.pixmap().size() == pm.size())
            t = self.transform()
            hs = self.horizontalScrollBar().value()
            vs = self.verticalScrollBar().value()
            self._sync_applying = True                   # a re-render restoring the same view is not a user pan
            try:
                self.set_pixmap(pm)
                if same:
                    self.setTransform(t)
                    self.horizontalScrollBar().setValue(hs)
                    self.verticalScrollBar().setValue(vs)
            finally:
                self._sync_applying = False
            return bool(same)

        def set_part(self, r1, c1, r2, c2):
            """dev_set_part: show the image part with corners (Row1,Col1)-(Row2,Col2)
            in HALCON (row, col) order. Any negative value fits the whole image (a
            Studio convenience for 'reset to full'). Scene coords are (x=col, y=row)
            because the pixmap is placed 1:1, so the part maps directly to a QRectF."""
            if self._item.pixmap().isNull():
                return
            if min(r1, c1, r2, c2) < 0:
                self.fit(); return
            rect = QtCore.QRectF(float(min(c1, c2)), float(min(r1, r2)),
                                 float(abs(c2 - c1)) or 1.0, float(abs(r2 - r1)) or 1.0)
            self.fitInView(rect, QtCore.Qt.KeepAspectRatio)
            self._fitted = False
    return ImageView


def _viewer3d_class(QtWidgets, QtGui, QtCore):
    """The interactive 3-D viewer widget (point clouds + meshes).

    Software-rasterised on purpose — see the method-choice note above
    :func:`viewer3d_camera`: the same numpy render path runs on GL-less
    platforms (offscreen CI, thin Remote Desktop) and is fully unit-testable,
    at measured interactive rates for this repo's data sizes. Interaction:
    left-drag orbits (turntable), wheel zooms at the view centre, middle- or
    Shift-drag pans, ``R`` resets the home view, ``W`` toggles the mesh
    wireframe overlay. ``F`` toggles a first-person walkthrough mode
    (museum-style): WASD moves (fly along the look direction), Q/E/Space move
    down/up, Shift quadruples the step, left-drag looks around (mouse-look —
    pointer lock is fragile in Qt, drag-look is not), middle-/Shift-drag
    strafes in the view plane, the wheel adjusts the walk speed, ``+``/``-``
    (or ``]``/``[``) widen/narrow the field of view (40°–100°, shown in the
    HUD) and ``R`` returns to the walkthrough entrance and the default FOV;
    orbit state is untouched while walking, so ``F`` again resumes the orbit
    view exactly where it was. Movement is driven by a ~30 ms QTimer over the
    SET of held keys (auto-repeat events are ignored), so walking is smooth
    and diagonal (W+D) instead of at the mercy of the OS key auto-repeat; the
    mesh wireframe overlay also draws in first-person (perspective-projected,
    with segments touching the near plane clipped whole).
    Meshes draw as lambert-shaded vertex splats (vertex
    normals x view-direction light) plus an optional QPainter wireframe; very
    large clouds decimate uniformly to ``DRAG_BUDGET`` points during a drag or
    a wheel-zoom burst (the HUD then shows the honest "preview N pts" count)
    and re-render at full resolution on release / shortly after the last tick.
    """
    class Viewer3D(QtWidgets.QWidget):
        DRAG_BUDGET = 250000                   # points rendered per frame while interacting

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setMinimumSize(320, 300)
            self.setFocusPolicy(QtCore.Qt.StrongFocus)
            self.setMouseTracking(False)
            self._P = np.zeros((0, 3))          # displayed points (mesh: its vertices)
            self._colors = None                 # explicit per-point colors, or None
            self._ramp = None                   # cached height-ramp colors (per cloud)
            self._F = None                      # mesh faces, or None for a cloud
            self._V = None                      # mesh vertices proper (wireframe)
            self._VN = None                     # normals for the splat cloud
            self._edges = None                  # mesh wireframe edges (or None)
            self._wire = False
            self._clusters = []                 # index arrays for highlight mode
            self._selected = None               # highlighted cluster index
            self._center = np.zeros(3); self._radius = 1.0
            self._yaw, self._pitch, self._zoom = 35.0, 25.0, 1.0
            self._pan = [0.0, 0.0]
            self._fp = False                    # first-person walkthrough mode (F key)
            self._fp_yaw, self._fp_pitch = 0.0, 0.0
            self._eye = np.zeros(3)             # first-person camera position (world)
            self._fp_speed = 1.0                # walk-speed multiplier (wheel)
            self._fp_fov = FP_FOV_DEFAULT       # vertical FOV in degrees (+/- keys)
            self._fp_keys = set()               # currently held movement key names
            self._fp_mods = QtCore.Qt.NoModifier   # modifiers seen on the last key event
            self._move_timer = QtCore.QTimer(self)  # smooth continuous walk (~33 Hz)
            self._move_timer.setInterval(30)
            self._move_timer.timeout.connect(self._move_tick)
            self._drag = None                   # (mode, last QPoint) while a button is down
            self._frame = None                  # last rendered numpy frame (tests/screenshots)
            self._n_drawn = 0                   # points actually splatted last frame (HUD honesty)
            self._wheeling = False              # True during a wheel-zoom burst (decimated preview)
            self._wheel_timer = QtCore.QTimer(self)
            self._wheel_timer.setSingleShot(True)
            self._wheel_timer.setInterval(180)  # full re-render shortly after the last tick
            self._wheel_timer.timeout.connect(self._end_wheel)
            self.info = {"kind": "empty", "n_points": 0}
            self._last_context_menu = None
            self.screenshot_cb = None           # optional (viewer) -> None for tests / host
            self._build_actions()

        # ---- actions + right-click menu (the keys R / F / W and a screenshot) --- #
        CONTEXT_MENU_EXEC = True

        def _build_actions(self):
            def _a(text, tip, cb, checkable=False):
                act = QtGui.QAction(text, self)
                act.setToolTip(tip); act.setStatusTip(tip)
                act.setCheckable(checkable)
                act.triggered.connect(lambda _=False: cb())
                return act
            self.actions = {
                "reset_view": _a("Reset view\tR", "Home the orbit camera (yaw 35°, pitch 25°, zoom 1)",
                                 self.reset_view),
                "first_person": _a("First-person walkthrough (perspective)\tF",
                                   "Toggle orbit (orthographic) <-> first-person perspective camera",
                                   self.toggle_first_person, checkable=True),
                "wireframe": _a("Wireframe\tW", "Draw the mesh edges over the shaded splats",
                                self.toggle_wireframe, checkable=True),
                "screenshot": _a("Save screenshot…", "Save the rendered 3-D view as a PNG",
                                 self.save_screenshot),
            }
            self.actions["wireframe"].setEnabled(False)   # until a mesh with edges is shown

        def toggle_wireframe(self):
            if self._edges is None:
                return
            self._wire = not self._wire
            self._repaint()

        def _sync_actions(self):
            try:
                self.actions["wireframe"].setEnabled(self._edges is not None)
                self.actions["wireframe"].setChecked(bool(self._wire))
                self.actions["first_person"].setChecked(bool(self._fp))
            except (AttributeError, KeyError, RuntimeError):
                pass

        def save_screenshot(self):
            if self.screenshot_cb is not None:
                self.screenshot_cb(self)
                return
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save 3-D screenshot",
                                                            "view3d.png", "PNG (*.png);;All files (*)")
            if not path:
                return
            try:
                pixmap = self.grab()
                def write(temporary):
                    if not pixmap.save(temporary):
                        raise OSError("could not write %s" % path)
                atomic_write(path, write, suffix=os.path.splitext(path)[1] or ".tmp")
            except Exception as e:
                ERROR_HOOK(self, "Could not save screenshot", "%s\n\n%s" % (path, e))

        def build_context_menu(self):
            self._sync_actions()
            menu = QtWidgets.QMenu(self)
            menu.addAction(self.actions["reset_view"])
            menu.addAction(self.actions["first_person"])
            menu.addAction(self.actions["wireframe"])
            menu.addSeparator()
            menu.addAction(self.actions["screenshot"])
            self._last_context_menu = menu
            return menu

        def contextMenuEvent(self, e):
            menu = self.build_context_menu()
            e.accept()
            if self.CONTEXT_MENU_EXEC:
                menu.exec(e.globalPos())

        # ---- data ----------------------------------------------------------- #
        def set_points(self, points, colors=None):
            """Show a point cloud (n, 3); *colors* (n, 3) in [0, 1] or None for a
            height ramp. Resets clusters/mesh state, keeps the camera."""
            self._P = np.asarray(points, np.float64).reshape(-1, 3)
            self._colors = None if colors is None else np.asarray(colors, np.float64)
            self._ramp = None                   # height ramp is per-cloud: recompute
            self._F = self._VN = self._edges = self._V = None
            self._clusters, self._selected = [], None
            self._refit(); self.info = {"kind": "points", "n_points": int(self._P.shape[0])}
            self._repaint()

        def set_mesh(self, V, F):
            """Show a triangle mesh: lambert-shaded splats + optional wireframe.

            The splat cloud is the vertices PLUS the face centroids (with face
            normals), which roughly doubles the surface sample density — a
            24.5k-vertex Itokawa reads as a surface instead of a dot sprinkle,
            still well inside the measured software-render budget."""
            Va = np.asarray(V, np.float64).reshape(-1, 3)
            self._F = np.asarray(F, int)
            fc = Va[self._F].mean(axis=1)                 # face centroids
            fn = np.cross(Va[self._F[:, 1]] - Va[self._F[:, 0]],
                          Va[self._F[:, 2]] - Va[self._F[:, 0]])
            ln = np.linalg.norm(fn, axis=1, keepdims=True)
            fn = fn / np.where(ln > 1e-12, ln, 1.0)
            self._V = Va                                  # true vertices (wireframe)
            self._P = np.concatenate([Va, fc])
            self._VN = np.concatenate([mesh_vertex_normals(Va, self._F), fn])
            self._edges = mesh_edges(self._F)
            self._colors = None
            self._ramp = None
            self._clusters, self._selected = [], None
            self._refit()
            self.info = {"kind": "mesh", "n_points": int(Va.shape[0]),
                         "n_faces": int(self._F.shape[0]),
                         "wireframe_available": self._edges is not None}
            self._repaint()

        def set_clusters(self, clusters, selected=None):
            """Color the current cloud by cluster membership (3-D feature
            inspection); *selected* highlights one cluster and dims the rest."""
            self._clusters = list(clusters)
            self._selected = selected
            self._repaint()

        def set_selected_cluster(self, i):
            self._selected = i
            self._repaint()

        def _refit(self):
            P = self._P[np.isfinite(self._P).all(axis=1)] if self._P.size else self._P
            if P.shape[0]:
                self._center = 0.5 * (P.min(axis=0) + P.max(axis=0))
                self._radius = float(np.linalg.norm(P - self._center, axis=1).max()) or 1.0
            else:
                self._center = np.zeros(3); self._radius = 1.0

        # ---- rendering ------------------------------------------------------ #
        def _point_colors(self, idx=None):
            """Per-point colors; *idx* restricts the computation to that index
            subset so the interaction-decimated path never does O(N) lighting."""
            if self._clusters:
                C = cluster_colors(self._P.shape[0], self._clusters, self._selected)
                return C if idx is None else C[idx]
            if self._VN is not None:
                VN = self._VN if idx is None else self._VN[idx]
                cam = (viewer3d_camera_fp(self._fp_yaw, self._fp_pitch) if self._fp
                       else viewer3d_camera(self._yaw, self._pitch))
                lam = np.clip(VN @ -cam[2], 0.0, 1.0) * 0.82 + 0.16
                return lam[:, None] * np.array([0.78, 0.82, 0.88])
            if self._colors is None:
                # Height-ramp cloud (set_points with no colors): the viridis
                # ramp depends only on the CLOUD's z extent, never the camera,
                # yet letting the renderer recompute it cost a measured
                # 7.4 ms/frame at 100k pts (26.8 -> 19.4 ms, -28%). Computed
                # once per cloud here instead. Full-resolution frames are
                # bit-identical to the in-render ramp (same math over the
                # same finite points); decimated interaction previews now KEEP
                # the full-cloud normalization instead of re-normalizing the
                # picked subset, so colors no longer shift while dragging.
                if self._ramp is None and self._P.shape[0]:
                    z = self._P[:, 2]
                    zf = z[np.isfinite(z)]
                    if zf.size:
                        lo = float(zf.min()); span = float(zf.max()) - lo
                        t = (z - lo) / span if span > 0 else np.zeros_like(z)
                        # non-finite rows are dropped by the renderer anyway —
                        # feed the cmap a real number, not NaN
                        t = np.where(np.isfinite(t), t, 0.0)
                        self._ramp = imgio.apply_cmap(t.reshape(1, -1),
                                                      name="viridis")[0]
                if self._ramp is None:
                    return None
                return self._ramp if idx is None else self._ramp[idx]
            if idx is None:
                return self._colors
            return self._colors[idx] if self._colors.shape[0] == self._P.shape[0] \
                else self._colors

        def frame_rgb(self):
            """Render the current view -> RGB float array (the paintEvent core,
            exposed headless-style for tests and screenshots)."""
            size = max(64, min(self.width(), self.height()) or 480)
            P = self._P
            idx = None
            if ((self._drag is not None or self._wheeling)
                    and P.shape[0] > self.DRAG_BUDGET):
                # Uniform pick of exactly DRAG_BUDGET indices, chosen BEFORE the
                # color/lighting pass (no O(N) per-frame work while interacting).
                # A plain stride [::ceil(N/budget)] can undershoot the budget
                # badly (500,001 pts -> stride 3 -> 166,667 drawn); linspace
                # keeps the count honest at the advertised budget.
                idx = np.linspace(0, P.shape[0] - 1, self.DRAG_BUDGET).astype(np.intp)
                P = P[idx]
            C = self._point_colors(idx)
            self._n_drawn = int(P.shape[0])
            if self._fp:
                return render_points_frame_fp(
                    P, colors=C, eye=self._eye, yaw=self._fp_yaw,
                    pitch=self._fp_pitch, fov_deg=self._fp_fov, size=size,
                    point_px=2, radius=self._radius)
            return render_points_frame(
                P, colors=C, yaw=self._yaw, pitch=self._pitch, zoom=self._zoom,
                pan=self._pan, size=size, point_px=2,
                center=self._center, radius=self._radius)

        def _repaint(self):
            self._frame = None
            self.update()

        def paintEvent(self, ev):
            if self._frame is None:
                self._frame = self.frame_rgb()
            qi = _to_qimage(self._frame, QtGui)
            p = QtGui.QPainter(self)
            p.fillRect(self.rect(), QtGui.QColor(_C("bg0")))
            if qi is not None:
                # centred, unscaled (frame is already sized to the short side)
                x0 = (self.width() - qi.width()) // 2
                y0 = (self.height() - qi.height()) // 2
                p.drawImage(x0, y0, qi)
                if (self._wire and self._edges is not None and self._drag is None
                        and not self._fp_keys):   # skip while walking, like drags
                    # project only the true vertices (self._V): edges never
                    # reference the appended face centroids, and _P[:len(V)]
                    # is exactly _V — identical output, half the projection.
                    size = qi.width()
                    if self._fp:                  # perspective wire (walkthrough)
                        xy, _, vis = viewer3d_project_persp(
                            self._V, viewer3d_camera_fp(self._fp_yaw, self._fp_pitch),
                            self._eye, self._fp_fov, size, near=1e-3 * self._radius)
                        edges = self._edges[fp_visible_edge_mask(self._edges, vis)]
                    else:                         # orthographic wire (orbit)
                        xy, _ = viewer3d_project(
                            self._V, viewer3d_camera(self._yaw, self._pitch),
                            self._center, self._radius, self._zoom, self._pan, size)
                        edges = self._edges
                    pen = QtGui.QPen(QtGui.QColor(23, 184, 166, 90)); pen.setWidthF(1.0)
                    p.setPen(pen)
                    for a, b in edges:
                        p.drawLine(QtCore.QPointF(x0 + xy[a, 0], y0 + xy[a, 1]),
                                   QtCore.QPointF(x0 + xy[b, 0], y0 + xy[b, 1]))
            dec = (" · preview %d pts" % self._n_drawn
                   if 0 < self._n_drawn < self._P.shape[0] else "")
            head = ("%s · %d pts%s%s"
                    % (self.info.get("kind"), self.info.get("n_points", self._P.shape[0]),
                       (" · %d faces" % self.info["n_faces"]) if self._F is not None else "",
                       dec))
            if self._fp:
                hint = (head + " · walk x%.2g · fov %.0f°   WASD=move · Q/E/Space=down/up"
                        " · Shift=fast · +/-=fov · drag=look · wheel=speed"
                        " · R=entrance · F=orbit"
                        % (self._fp_speed, self._fp_fov))
            else:
                hint = (head + "   drag=orbit · wheel=zoom · shift/middle-drag=pan"
                        " · R=reset · F=walk%s"
                        % (" · W=wire" if self._edges is not None else ""))
            p.setPen(QtGui.QColor(_C("muted")))
            p.drawText(8, self.height() - 8, hint)
            p.end()

        # ---- interaction ---------------------------------------------------- #
        def reset_view(self):
            self._yaw, self._pitch, self._zoom = 35.0, 25.0, 1.0
            self._pan = [0.0, 0.0]
            self._repaint()

        def toggle_first_person(self):
            """F key: orbit <-> first-person walkthrough. Entering places the
            eye at the walkthrough entrance; leaving resumes the orbit camera
            untouched (its yaw/pitch/zoom/pan are never written while walking)
            and releases any still-held movement keys."""
            self._fp = not self._fp
            if self._fp:
                self._fp_home()
            else:
                self._fp_keys.clear()
                self._move_timer.stop()
            self._repaint()

        def _fp_home(self):
            """Walkthrough entrance: continue the current orbit line of sight —
            same yaw/pitch, eye on the scene perimeter at ``1.5 * radius`` from
            the centre, looking at the centre (the toggle reads as 'step into
            the view you were orbiting', not a camera jump). Walk speed and
            FOV reset to their defaults (R = 'take me back to the start')."""
            self._fp_yaw, self._fp_pitch = self._yaw, self._pitch
            cam = viewer3d_camera_fp(self._fp_yaw, self._fp_pitch)
            self._eye = self._center - cam[2] * (1.5 * self._radius)
            self._fp_speed = 1.0
            self._fp_fov = FP_FOV_DEFAULT

        def _fp_step(self, modifiers):
            """Per-keypress walk distance: scene-proportional (radius/50) times
            the wheel speed multiplier, x4 with Shift held."""
            boost = 4.0 if modifiers & QtCore.Qt.ShiftModifier else 1.0
            return self._radius / 50.0 * self._fp_speed * boost

        def mousePressEvent(self, e):
            if e.button() == QtCore.Qt.RightButton:
                self._drag = None                 # right button = context menu, not a drag
                return
            mode = ("pan" if (e.button() == QtCore.Qt.MiddleButton
                              or e.modifiers() & QtCore.Qt.ShiftModifier) else "orbit")
            self._drag = (mode, e.position().toPoint())

        def mouseMoveEvent(self, e):
            if self._drag is None:
                return
            mode, last = self._drag
            pos = e.position().toPoint()
            dx, dy = pos.x() - last.x(), pos.y() - last.y()
            if self._fp:
                if mode == "orbit":               # mouse-look: drag right turns right,
                    self._fp_yaw = (self._fp_yaw + 0.35 * dx) % 360.0      # drag up looks up
                    self._fp_pitch = float(np.clip(self._fp_pitch - 0.35 * dy, -89.0, 89.0))
                else:                             # strafe in the view plane (grab-the-world)
                    _fwd, right, up = viewer3d_fp_axes(self._fp_yaw, self._fp_pitch)
                    s = self._radius / 300.0
                    self._eye = self._eye - right * (dx * s) + up * (dy * s)
            elif mode == "orbit":
                self._yaw = (self._yaw + 0.5 * dx) % 360.0
                self._pitch = float(np.clip(self._pitch + 0.5 * dy, -89.0, 89.0))
            else:
                self._pan[0] += dx; self._pan[1] += dy
            self._drag = (mode, pos)
            self._repaint()

        def mouseReleaseEvent(self, e):
            self._drag = None
            self._repaint()                       # full-resolution re-render after a drag

        def wheelEvent(self, e):
            f = 1.25 if e.angleDelta().y() > 0 else 0.8
            if self._fp:
                # walking: the wheel tunes the WASD step size (HUD shows the
                # multiplier) — the view itself does not change, no re-render race
                self._fp_speed = float(np.clip(self._fp_speed * f, 0.05, 50.0))
                self._repaint()
                return
            self._zoom = float(np.clip(self._zoom * f, 0.02, 500.0))
            if self._P.shape[0] > self.DRAG_BUDGET:
                # same decimated preview as a drag; a short timer restores the
                # full-resolution render once the wheel burst ends
                self._wheeling = True
                self._wheel_timer.start()
            self._repaint()

        def _end_wheel(self):
            self._wheeling = False
            self._repaint()                       # full-resolution re-render after zooming

        def resizeEvent(self, e):
            super().resizeEvent(e)
            self._repaint()                       # frame is sized to the widget: re-render

        #: first-person movement keys -> direction in the (forward, right, up)
        #: basis of :func:`viewer3d_fp_axes` (module-level FP_MOVES; kept as a
        #: class attribute so tests and callers can read it off the widget)
        FP_MOVES = FP_MOVES

        #: Qt key -> movement-key name (shared by press and release handlers)
        FP_KEYNAMES = {QtCore.Qt.Key_W: "W", QtCore.Qt.Key_S: "S",
                       QtCore.Qt.Key_A: "A", QtCore.Qt.Key_D: "D",
                       QtCore.Qt.Key_E: "E", QtCore.Qt.Key_Q: "Q",
                       QtCore.Qt.Key_Space: "Space"}

        def _apply_fp_move(self, keys):
            """Advance the eye one step along the combined direction of *keys*
            (a set of FP_MOVES names) — the shared core of the immediate
            on-press step and the smooth-walk timer tick."""
            v = fp_move_vector(keys, self._fp_yaw, self._fp_pitch)
            if not v.any():
                return
            self._eye = self._eye + v * self._fp_step(self._fp_mods)
            if self._P.shape[0] > self.DRAG_BUDGET:
                # walking burst = same decimated preview as a wheel-zoom
                # burst; full re-render shortly after the last step
                self._wheeling = True
                self._wheel_timer.start()
            self._repaint()

        def _move_tick(self):
            """~30 ms continuous-walk tick while movement keys are held. The
            timer replaces the OS key auto-repeat (jerky, rate-dependent, no
            diagonals): press events only edit the held-key SET, this tick
            does the moving. Step per tick stays radius/50 * speed (* 4 with
            Shift) — the same feel as one auto-repeat used to give."""
            if not self._fp or not self._fp_keys:
                self._move_timer.stop()
                return
            self._apply_fp_move(self._fp_keys)

        def keyPressEvent(self, e):
            if e.key() == QtCore.Qt.Key_F:
                if not e.isAutoRepeat():          # holding F must not flicker modes
                    self.toggle_first_person()
                return
            if self._fp:
                self._fp_mods = e.modifiers()     # Shift boost read at each tick
                name = self.FP_KEYNAMES.get(e.key())
                if name is not None:
                    if not e.isAutoRepeat():      # auto-repeat is the timer's job now
                        self._fp_keys.add(name)
                        self._apply_fp_move({name})   # immediate step: stays responsive
                        self._move_timer.start()
                elif e.key() in (QtCore.Qt.Key_Plus, QtCore.Qt.Key_Equal,
                                 QtCore.Qt.Key_BracketRight):
                    self._fp_fov = fp_fov_adjust(self._fp_fov, FP_FOV_STEP)
                    self._repaint()
                elif e.key() in (QtCore.Qt.Key_Minus, QtCore.Qt.Key_BracketLeft):
                    self._fp_fov = fp_fov_adjust(self._fp_fov, -FP_FOV_STEP)
                    self._repaint()
                elif e.key() == QtCore.Qt.Key_R:
                    self._fp_home()
                    self._repaint()
                else:
                    super().keyPressEvent(e)
                return
            if e.key() == QtCore.Qt.Key_R:
                self.reset_view()
            elif e.key() == QtCore.Qt.Key_W and self._edges is not None:
                self.toggle_wireframe()
            else:
                super().keyPressEvent(e)

        def keyReleaseEvent(self, e):
            if self._fp and not e.isAutoRepeat():
                self._fp_mods = e.modifiers()
                name = self.FP_KEYNAMES.get(e.key())
                if name is not None:
                    self._fp_keys.discard(name)
                    if not self._fp_keys:
                        self._move_timer.stop()
                        self._repaint()           # full-res re-render after the walk
                    return
            super().keyReleaseEvent(e)

        def focusOutEvent(self, e):
            # focus loss eats the key-release events — a key must never stay
            # 'held' (endless walk) because the user Alt-Tabbed mid-step
            self._fp_keys.clear()
            self._move_timer.stop()
            super().focusOutEvent(e)
    return Viewer3D


#: Strong references to top-level viewers opened by :func:`disp_points3d` /
#: :func:`disp_mesh3d`. Under an EXISTING QApplication the call returns
#: non-blocking; a caller that discards the return value must still get a live
#: window (matplotlib-figure semantics), so the widget is registered here and
#: removed again when its window closes (event filter below).
_DISP3D_KEEPALIVE = []


def _disp3d_can_create_app():
    """Whether creating a QApplication is plausibly safe (Qt ABORTS the process
    when no display/platform plugin is available, so guessing wrong is fatal):
    an explicit ``QT_QPA_PLATFORM`` counts as the user's choice; Windows/macOS
    always have a display server; other unixes need DISPLAY/WAYLAND_DISPLAY."""
    if os.environ.get("QT_QPA_PLATFORM"):
        return True
    if sys.platform.startswith("win") or sys.platform == "darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _disp3d_viewer(kind, *args, title=None, parent=None, block=True):
    """Shared implementation of the public disp_* 3-D API (single code path).

    Headless-safe contract: with no QApplication AND no way to safely create
    one (offscreen platform, or no display detected — see
    :func:`_disp3d_can_create_app`) the call records what WOULD have been shown
    and returns that info dict (no window, no abort — CI/tests). With a
    running QApplication (Studio, tests) it shows the window, registers it in
    ``_DISP3D_KEEPALIVE`` (so discarding the return value does NOT let GC close
    it) and returns the ``Viewer3D`` widget non-blocking. With no QApplication
    on a real display it creates one and — with ``block=True`` (default) —
    runs a nested ``app.exec()`` until the window closes (deliberate
    matplotlib-``show`` semantics for plain scripts); pass ``block=False`` to
    return immediately (the caller then owns running the event loop)."""
    try:
        from PySide6 import QtWidgets, QtGui, QtCore
    except Exception:
        return {"kind": kind, "shown": False, "reason": "PySide6 unavailable"}
    app = QtWidgets.QApplication.instance()
    offscreen = os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    if app is None and (offscreen or not _disp3d_can_create_app()):
        n = int(np.asarray(args[0], np.float64).reshape(-1, 3).shape[0])
        reason = "offscreen, no app" if offscreen else "no display, no app"
        return {"kind": kind, "shown": False, "n_points": n, "reason": reason}
    created = False
    if app is None:
        app = QtWidgets.QApplication([])
        created = True
    w = _viewer3d_class(QtWidgets, QtGui, QtCore)(parent)
    if kind == "mesh":
        w.set_mesh(args[0], args[1])
    else:
        w.set_points(args[0], colors=args[1] if len(args) > 1 else None)
    w.setWindowTitle(title or ("Fullseye Studio - 3D viewer (%s)" % kind))
    w.resize(640, 560)

    class _CloseWatch(QtCore.QObject):
        """Drops the keepalive reference when the viewer window closes."""
        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.Close:
                try:
                    _DISP3D_KEEPALIVE.remove(obj)
                except ValueError:
                    pass
            return False

    w.installEventFilter(_CloseWatch(w))          # parented to w — lives as long as w
    _DISP3D_KEEPALIVE.append(w)
    w.show()
    w.info["shown"] = True
    if created and not offscreen and block:
        app.exec()                                # standalone script: block until closed
    return w


def disp_points3d(points, colors=None, title=None, parent=None, block=True):
    """Open the interactive 3-D viewer on a point cloud (HALCON
    ``disp_object_model_3d`` workalike; the Studio program-directive
    ``disp_points3d ('file')`` and this function share one viewer). *points* is
    (n, 3); *colors* optional (n, 3) in [0, 1]. See :func:`_disp3d_viewer` for
    the headless-safe return contract. Under an existing QApplication the
    window stays open even if the return value is discarded (module keepalive,
    released on close). From a plain script (no QApplication) the call blocks
    in a nested event loop until the window closes — matplotlib-``show``
    semantics; pass ``block=False`` to opt out and drive the loop yourself."""
    return _disp3d_viewer("points", points, colors, title=title, parent=parent,
                          block=block)


def disp_mesh3d(V, F, title=None, parent=None, block=True):
    """Open the interactive 3-D viewer on a triangle mesh (lambert vertex
    shading, ``W`` toggles wireframe). Same contract as :func:`disp_points3d`
    (keepalive registry, ``block=`` opt-out)."""
    return _disp3d_viewer("mesh", V, F, title=title, parent=parent, block=block)


def _group(QtWidgets, title, inner_layout):
    """A titled section card (QGroupBox) wrapping *inner_layout*."""
    g = QtWidgets.QGroupBox(title)
    g.setLayout(inner_layout)
    return g


_ICON_CACHE = {}


def _icon(QtGui, QtCore, name, color=TEXT, px=40):
    """Crisp monochrome line-icon (no asset files) drawn on a 20×20 grid.

    Returns a themed :class:`QIcon` so the toolbars can be **icon-only** (no text
    labels — tooltips carry the meaning). Rendered at 2× and marked HiDPI so it
    stays sharp when Qt scales it down to an 18 px button icon. Cached per
    (name, color, px) since the same glyph is reused across many buttons."""
    off_colour = _C("off")                       # D03: the disabled look of the same shape
    key = (name, color, px, off_colour)
    hit = _ICON_CACHE.get(key)
    if hit is not None:
        return hit
    r = 2
    pm = QtGui.QPixmap(px * r, px * r)
    pm.setDevicePixelRatio(r)
    pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    s = px / 20.0
    col = QtGui.QColor(color)
    pen = QtGui.QPen(col); pen.setWidthF(1.8 * s)
    pen.setCapStyle(QtCore.Qt.RoundCap); pen.setJoinStyle(QtCore.Qt.RoundJoin)
    p.setPen(pen); p.setBrush(QtCore.Qt.NoBrush)

    def P(x, y):
        return QtCore.QPointF(x * s, y * s)

    def L(x1, y1, x2, y2):
        p.drawLine(P(x1, y1), P(x2, y2))

    def rect(x, y, w, h, rad=0.0):
        rr = QtCore.QRectF(x * s, y * s, w * s, h * s)
        p.drawRoundedRect(rr, rad * s, rad * s) if rad else p.drawRect(rr)

    def ell(x, y, w, h, fill=False):
        if fill:
            p.setBrush(col)
        p.drawEllipse(QtCore.QRectF(x * s, y * s, w * s, h * s))
        p.setBrush(QtCore.Qt.NoBrush)

    def poly(pts, fill=False, close=False):
        pp = QtGui.QPolygonF([P(a, b) for a, b in pts])
        if fill:
            p.setBrush(col); p.drawPolygon(pp); p.setBrush(QtCore.Qt.NoBrush)
        elif close:
            p.drawPolygon(pp)
        else:
            p.drawPolyline(pp)

    def arc(x, y, w, h, start, span):
        p.drawArc(QtCore.QRectF(x * s, y * s, w * s, h * s), int(start * 16), int(span * 16))

    def glyph(txt, size=11):
        f = p.font(); f.setPixelSize(int(size * s)); f.setBold(True); p.setFont(f)
        p.drawText(QtCore.QRectF(0, 0, px, px), QtCore.Qt.AlignCenter, txt)

    if name == "open":                                   # folder
        poly([(3, 15), (3, 7), (8, 7), (9.5, 9), (17, 9), (17, 15)], close=True)
    elif name == "save":                                 # floppy disk
        rect(4, 4, 12, 12, 1.2); rect(7, 4, 4.5, 3.6); rect(6.5, 10.5, 7, 4.5)
    elif name == "image":                                # framed picture
        rect(4, 5, 12, 10, 1.2); ell(6.3, 7, 2.2, 2.2)
        poly([(5, 14), (9, 9.5), (11, 12), (13, 10), (15, 14)])
    elif name == "demo":                                 # sparkle (synthetic)
        poly([(8, 3), (9.2, 6.8), (13, 8), (9.2, 9.2), (8, 13), (6.8, 9.2), (3, 8), (6.8, 6.8)], fill=True)
        poly([(15, 12), (15.7, 14.3), (18, 15), (15.7, 15.7), (15, 18), (14.3, 15.7), (12, 15), (14.3, 14.3)], fill=True)
    elif name == "play":                                 # single triangle
        poly([(7, 5), (7, 15), (15, 10)], fill=True)
    elif name == "playplay":                             # run-all: two triangles
        poly([(5, 5), (5, 15), (11, 10)], fill=True); poly([(11, 5), (11, 15), (17, 10)], fill=True)
    elif name == "playone":                              # run-once: play in circle
        ell(3, 3, 14, 14); poly([(8, 7), (8, 13), (13.5, 10)], fill=True)
    elif name == "step":                                 # skip-forward: play + bar
        poly([(6, 5), (6, 15), (13, 10)], fill=True); L(15, 5, 15, 15)
    elif name == "reset":                                # skip-back: bar + left triangle
        L(5, 5, 5, 15); poly([(15, 5), (15, 15), (8, 10)], fill=True)
    elif name == "up":                                   # chevron up
        poly([(5, 12.5), (10, 7), (15, 12.5)])
    elif name == "down":                                 # chevron down
        poly([(5, 7.5), (10, 13), (15, 7.5)])
    elif name == "trash":                                # trash can
        L(4, 6, 16, 6); rect(8, 3.6, 4, 2.2, 0.6)
        poly([(5.6, 6), (6.6, 16.2), (13.4, 16.2), (14.4, 6)])
        L(8.6, 8.4, 8.6, 14); L(11.4, 8.4, 11.4, 14)
    elif name == "zin":                                  # magnifier +
        ell(4, 4, 9, 9); L(12, 12, 16.5, 16.5); L(8.5, 6, 8.5, 11); L(6, 8.5, 11, 8.5)
    elif name == "zout":                                 # magnifier −
        ell(4, 4, 9, 9); L(12, 12, 16.5, 16.5); L(6, 8.5, 11, 8.5)
    elif name == "fit":                                  # frame corners (fit to window)
        L(4, 7, 4, 4); L(4, 4, 7, 4); L(16, 7, 16, 4); L(16, 4, 13, 4)
        L(4, 13, 4, 16); L(4, 16, 7, 16); L(16, 13, 16, 16); L(16, 16, 13, 16)
    elif name == "actual":                               # 1:1 = square + centre pixel
        rect(6, 6, 8, 8, 1.0); ell(9.2, 9.2, 1.6, 1.6, fill=True)
    elif name == "export":                               # up-out of tray (share/export)
        poly([(4, 11), (4, 16), (16, 16), (16, 11)]); L(10, 3.5, 10, 12)
        poly([(7, 6.5), (10, 3.5), (13, 6.5)])
    elif name == "apply":                                # check mark
        poly([(4.5, 10.5), (8.5, 14.5), (16, 5)])
    elif name == "sync":                                 # circular arrows
        arc(5, 5, 10, 10, 55, 250); poly([(14.5, 4.5), (15.2, 8), (11.8, 7)])
    elif name == "cube":                                 # isometric cube (3-D)
        poly([(10, 3.5), (16, 7), (10, 10.5), (4, 7)], close=True)
        L(4, 7, 4, 13.5); L(16, 7, 16, 13.5); L(10, 10.5, 10, 16.5)
        L(4, 13.5, 10, 16.5); L(16, 13.5, 10, 16.5)
    elif name == "plus":                                 # add
        L(10, 5, 10, 15); L(5, 10, 15, 10)
    elif name == "help":                                 # circled question mark
        ell(4, 4, 12, 12); glyph("?", 10)
    elif name == "eye":                                  # perception / view
        poly([(4, 10), (7, 6.5), (13, 6.5), (16, 10)]); poly([(4, 10), (7, 13.5), (13, 13.5), (16, 10)])
        ell(8.3, 8, 3.4, 3.4, fill=True)
    elif name == "more":                                 # vertical ellipsis (popup menu)
        ell(9.2, 4.2, 1.7, 1.7, fill=True); ell(9.2, 9.2, 1.7, 1.7, fill=True); ell(9.2, 14.2, 1.7, 1.7, fill=True)
    elif name == "grid":                                 # sample gallery
        rect(4, 4, 5, 5, 0.8); rect(11, 4, 5, 5, 0.8); rect(4, 11, 5, 5, 0.8); rect(11, 11, 5, 5, 0.8)
    elif name == "ask":                                  # speech bubble with a question mark: ask an AI
        poly([(3.2, 3.6), (16.8, 3.6), (16.8, 12.8), (10.2, 12.8), (6.4, 16.6), (6.4, 12.8), (3.2, 12.8)], close=True)
        _f = p.font(); _f.setPixelSize(int(8 * s)); _f.setBold(True); p.setFont(_f)
        p.drawText(QtCore.QRectF(3.2 * s, 3.6 * s, 13.6 * s, 9.2 * s), QtCore.Qt.AlignCenter, "?")
    else:                                                # honest fallback: a dot
        ell(8.5, 8.5, 3, 3, fill=True)
    p.end()
    ic = QtGui.QIcon(pm)
    ic.addPixmap(_tinted(QtGui, QtCore, pm, off_colour), QtGui.QIcon.Disabled)
    _ICON_CACHE[key] = ic
    return ic


def _tinted(QtGui, QtCore, pm, colour):
    """The same pixmap with every drawn pixel in ``colour`` (alpha kept): the disabled icon (D03)."""
    out = QtGui.QPixmap(pm.size())
    out.setDevicePixelRatio(pm.devicePixelRatio())
    out.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QtGui.QColor(colour))
    p.end()
    return out


# --------------------------------------------------------------------------- #
# Tooltip / hint + guide localisation, and per-operator HTML help.              #
# The DATA lives in files under studio_assets/ (edit there, not here):          #
#   • studio_assets/i18n.json      tooltips + quick-guide, per language          #
#   • studio_assets/op_help/*.html rich per-operator help (args/usage/samples)   #
# New languages are added in i18n.json ('languages' map) with NO code change;    #
# English is always the base/fallback. Missing entries fall back gracefully.     #
# --------------------------------------------------------------------------- #
_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "studio_assets")


#: i18n.json の最上位にある「節」の名前(これ以外の最上位の dict は 1 つの文の対訳の行)。
_I18N_SECTIONS = ("languages", "tooltips", "guide", "strings", "pending_translation")


def _load_i18n():
    try:
        with open(os.path.join(_ASSETS, "i18n.json"), encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    langs = dict(data.get("languages") or {})
    if "en" not in langs:                      # English is always available as the base
        langs = {"en": "English", **langs}
    strings = dict(data.get("strings", {}) or {})
    # rows that have a Japanese text but are NOT yet translated into every language live in
    # 'pending_translation' (so the all-languages test on 'strings' stays honest); the UI uses them like
    # any row, and the other languages fall back to the English text.
    for key, row in (data.get("pending_translation", {}) or {}).items():
        if key != "_note" and isinstance(row, dict):
            strings.setdefault(key, row)
    for key in RUN_WORKER_I18N_KEYS:
        if key in data:                         # slice-5 rows live beside the older top-level rows
            strings[key] = data[key]
    # ★2026-11-12: i18n.json の最上位に置かれた行は、上の一覧に載っているものしか読んでいなかった。
    # 検索結果の見出し(Applicable to the current input / Needs preprocessing / Other)やボタン
    # (Try on current data / Help)は訳が表にあるのに、日本語 UI でも英語のままだった。
    # 最上位の「言語コード → 文」の行は全部読む(節の名前は除く)。
    for key, row in data.items():
        if key in _I18N_SECTIONS or not isinstance(row, dict) or not row:
            continue
        if all(isinstance(k, str) and len(k) <= 3 and isinstance(v, str) for k, v in row.items()):
            strings.setdefault(key, row)
    return (langs, data.get("tooltips", {}) or {}, data.get("guide", {}) or {"en": ""}, strings)


LANGUAGES, TOOLTIPS_I18N, HELP_I18N, STRINGS_I18N = _load_i18n()

#: Work-mode / panel names in English (the source text).  Japanese for the same ids is
#: ``studio_layout.MODES[..].label`` / ``PANELS[..]["name"]`` -- a test keeps the i18n rows equal to them.
WORK_MODE_EN = {"build": "Build pipeline", "compare": "Compare results",
                "inspect": "Inspect values", "code": "Make code"}
#: One or two sentences: which panels the mode brings up (the tooltip names them).
WORK_MODE_TIP_EN = {
    "build": "Shows Operators, Pipeline · Parameters and Program next to the image, for adding and tuning stages",
    "compare": "Shows the A / B comparison large next to the image, with Pipeline · Parameters folded away",
    "inspect": "Shows Display · Analysis (large) and Variables & Objects next to the image, for reading values",
    "code": "Shows the Program (code) panel large next to the image, for editing the pipeline as text",
}
PANEL_NAME_EN = {"project": "Project", "operators": "Operators", "pipeline": "Pipeline · Parameters", "display": "Display · Analysis",
                 "program": "Program (code)", "variables": "Variables & Objects", "compare": "Stage in → out",
                 "ab": "A / B", "result": "Result image"}

#: current UI language (module-level so `tr` works in any nested scope; the value is
#: switched by build_window's apply_language and mirrors win._lang).
_UI_LANG = {"code": "en"}


def _pair(ja, en):
    """「日本語 / English」の併記だった文言を言語で出し分ける。

    英語モードは従来どおりの併記(文言を変えない)。日本語モードは日本語だけ。ほかの言語は英語の原文だけ
    (日本語を見せない)。★2026-11-12: 日本語モードに「未計算 / not computed」の英語が残っていた。"""
    code = _UI_LANG["code"]
    if code == "en":
        return "%s / %s" % (ja, en)
    if code == "ja":
        return ja
    return en


_EMPTY_PROGRAM_FIRST = "* empty pipeline — type ops here (HDevelop syntax), e.g.:"
_EMPTY_PROGRAM_LAST = "* control flow:  for 3 ... endfor   ·   if 1 ... else ... endif"


def _empty_program_text():
    """空のパイプラインのとき、コード欄に最初に出す説明コメント(UI の言語で)。"""
    return (tr(_EMPTY_PROGRAM_FIRST) + "\n"
            "* gaussian (0.4, 0.5)\n* sobel_mag (0.5, 0.5)\n* otsu (0.5, 0.5)\n"
            + tr(_EMPTY_PROGRAM_LAST))


def _is_empty_program_text(body):
    """*body* が、どの言語でも空のパイプラインの説明コメントそのものか(利用者が書いた物と取り違えない)。"""
    first = (body or "").lstrip().split("\n", 1)[0].strip()
    langs = {_EMPTY_PROGRAM_FIRST} | {row.get(code, "") for code in LANGUAGES
                                      for row in [STRINGS_I18N.get(_EMPTY_PROGRAM_FIRST, {})]}
    langs.discard("")
    return bool(first) and first in langs


def _startup_language(saved, locale_name, languages=None):
    """起動時の言語: 保存された言語が表に在ればそれ、無ければ(初回)OS のロケール名から決める。

    build_window はこれを呼ぶだけ(offscreen では起動時の分岐が走らないので、判断はここに切り出して単独で試験する)。"""
    langs = LANGUAGES if languages is None else languages
    return saved if saved in langs else lang_from_locale(locale_name, languages)


def lang_from_locale(name, languages=None):
    """OS のロケール名(``ja_JP``・``zh-TW``・``de_AT`` など)から UI の言語コードを決める。対応が無ければ ``"en"``。

    中国語は地域と文字で分ける(台湾・香港・マカオと ``Hant`` は繁体字 ``tw``、ほかは簡体字 ``zh``)。
    ``languages`` は i18n.json の言語の表(既定は読み込んだ表)。表に無い言語へは決めない。
    """
    langs = LANGUAGES if languages is None else languages
    parts = [x for x in str(name or "").replace("-", "_").split("_") if x]
    if not parts:
        return "en"
    base, rest = parts[0].lower(), {x.lower() for x in parts[1:]}
    if base == "zh":
        code = "tw" if rest & {"tw", "hk", "mo", "hant"} else "zh"
    else:
        code = base
    return code if code in langs else "en"


def studio_pymode_autosave_range():
    """ファイルへの自動保存の「打つのを止めてから」の秒数の範囲(studio_pymode の値。import を遅らせる)。"""
    import studio_pymode
    return studio_pymode.AUTOSAVE_IDLE_RANGE_S


#: 起動時の案内(最初の 3 手)。Program 欄のモードごとに 3 行(画面の文は英語が正、訳は i18n.json の strings)。
FIRST_STEPS_PIPELINE = ("1. Open a sample: File ▸ Sample images",
                        "2. Open Operators from the panel bar on the left, select an operator and press +",
                        "3. Press ▶▶ to run")
FIRST_STEPS_PYTHON = ("1. Press F5: the example in the Program runs",
                      "2. The picture, the record and the variables appear",
                      "3. Change a number in the code and press F5 again")


def tr(text):
    """UI 文字列を i18n テーブル(studio_assets/i18n.json の 'strings')で現在言語へ。

    英語がキー=ベース言語(tooltips と同じ規約)。テーブルに無い文字列・未訳の言語は
    **英語のまま**(graceful fallback — 壊れた翻訳より原文)。翻訳の追加はコード変更
    なしで i18n.json だけ(ユーザー仕様 2026-08-30: 対訳はテーブルとして一箇所に)。"""
    if _UI_LANG["code"] == "en" or not text:
        return text
    return STRINGS_I18N.get(text, {}).get(_UI_LANG["code"], text)


#: ヘルプの言語切替に出す順序。``studio_assets/op_help/`` を走査して**実在するものだけ**
#: を出すので、生成していない言語は勝手に消える(空リンクを出さない)。台湾向け繁体字は
#: ファイル名を 2 文字にそろえて ``tw``(標準タグ ``zh-TW`` との対応は
#: ``tools/opdocs.py`` の ``LANG_ALIASES``)。
HELP_LANG_ORDER = ("ja", "en", "zh", "tw", "ko", "de", "hi")


#: i18n.json の 'languages' に無い言語コードの表示名(最後の砦。i18n.json 側に
#: 足せばそちらが優先される)。
HELP_LANG_NAMES = {"ja": "日本語", "en": "English", "zh": "简体中文",
                   "tw": "繁體中文", "ko": "한국어", "de": "Deutsch", "hi": "हिन्दी"}


def help_langs_available(name, dim="2d", kind="op"):
    """この help ページが**実際に存在する**言語コード(``ja`` を先頭に)。

    生成物を見て決めるので、``tools/opdocs.py html`` を走らせていない環境では
    日本語 1 枚だけが返り、切替リンクは出ない(押しても何も無いリンクを出さない)。
    """
    base = _help_root()
    if kind == "op" and dim != "2d":
        base = os.path.join(base, dim)
    stem = ("guide_" + name) if kind == "guide" else name
    out = []
    for code in HELP_LANG_ORDER:
        fn = "%s.html" % stem if code == "ja" else "%s.%s.html" % (stem, code)
        if os.path.exists(os.path.join(base, fn)):
            out.append(code)
    return out


def help_lang_bar(name, dim="2d", cur="ja", kind="op"):
    """ヘルプ冒頭に置く言語の導線。現在地は太字、他はクリックで切り替わる。

    翻訳があるページとないページが混在するので、**そのページに実在する言語だけ**を
    並べる —— 「英語があるはずなのに開くと日本語」を避けるため(ガイドは人が書いた
    散文なので日本語 1 枚だけ、という状態が普通に起きる)。
    """
    langs = help_langs_available(name, dim, kind)
    if len(langs) < 2:
        return ""
    parts = []
    for c in langs:
        label = LANGUAGES.get(c, HELP_LANG_NAMES.get(c, c))
        if c == cur:
            parts.append('<b style="color:#f5a524">%s</b>' % label)
        else:
            parts.append('<a style="color:#22d3bf" href="lang:%s">%s</a>' % (c, label))
    return ('<p style="color:#8b91a0;font-size:11px;margin:0 0 6px 0">%s: %s</p>'
            % (tr("Language"), " · ".join(parts)))


def _help_root():
    """ヘルプ HTML の根。checkout は studio_assets/op_help、wheel は固め書きの書庫を展開したキャッシュ(helpstore、2026-10-01)。"""
    try:
        import helpstore
        return helpstore.html_root()
    except Exception:
        return os.path.join(_ASSETS, "op_help")


def _help_fig_root():
    """ヘルプの図の根。図は書庫に入れないので常にパッケージの中。"""
    return os.path.join(_ASSETS, "op_help")


def _abs_fig_src(html, help_dir):
    """ヘルプ内の ``<img src="fig/…">`` を絶対 file:// に。

    表示は ``QTextBrowser.setHtml`` で、基底 URL を持たないので相対パスの画像は
    **黙って空白**になる(2026-09-06、op の図 724 枚を初めて載せたときに踏んだ)。
    生成物は相対のまま(GitHub Pages と共有)、表示の直前にだけ絶対化する。
    """
    if 'src="fig/' not in html:
        return html
    root = "file:///" + os.path.abspath(help_dir).replace(os.sep, "/") + "/fig/"
    return html.replace('src="fig/', 'src="%s' % root)


#: Shown on the fallback help card (an op with no written page).  It used to tell the reader to add a file under
#: studio_assets/ or run tools/opdocs.py -- a note for contributors, not for the person using Studio (P-07, 2026-11-12).
_NO_HELP_PAGE_NOTE = "No help page has been written for this operator yet. The signature and category above come from its registration."


_HELP_EMPH = re.compile(r"<p>\*(?!\*)((?:(?!</p>)[^*])+?)\*</p>")       # 中に <code> などの印があってもよい
_HELP_STRONG = re.compile(r"<p>\*\*([^*<]+?)\*\*")


def help_plain_markup(html_text):
    """L3(2026-11-13、初回起動の点検): 生成したヘルプに Markdown の強調が生のまま残っていた
    (``<p>*図は合成の入力…*</p>``・``<p>**つまみ a を振る**…``、2-D のヘルプ 6,947 枚)。段落が丸ごと強調の形と、
    段落の頭の太字だけを直す(式の ``*`` ・``**`` は段落の頭に来ないので触らない)。"""
    html_text = _HELP_EMPH.sub(r"<p><em>\1</em></p>", html_text)
    return _HELP_STRONG.sub(r"<p><b>\1</b>", html_text)


def plain_summary(text):
    """L3: 検索のカードの説明から reST / Markdown の印(````x````・```x```)を外す(生のまま出ていた)。"""
    t = re.sub(r"``(.+?)``", r"\1", text or "")
    return re.sub(r"`([^`\n]+)`", r"\1", t)


def help_query_target(text, names, halcon=None):
    """M15(2026-11-13、初回起動の点検): ヘルプの検索欄に打った語 → 開く項目(*names* の 1 つ)、無ければ None。

    完全一致(大文字小文字を問わない)→ HALCON の名前の完全一致(``connection`` → その対応の op)→ 前方一致の最短 →
    部分一致の最短。従来は欄の自動補完が登録順の最初の前方一致を選び、``select_shape`` と打つと
    ``select_shape_xld`` が開いた。表に無い語の Enter は、欄に新しい行として足されるだけだった。"""
    q = (text or "").strip().lower()
    if not q:
        return None
    names = list(names)
    exact = [n for n in names if n.lower() == q]
    if exact:
        return exact[0]
    if halcon:
        have = set(names)
        hits = sorted(n for n, h in halcon.items() if h and str(h).lower() == q and n in have)
        if hits:
            return hits[0]
    for pick in ((lambda n: n.lower().startswith(q)), (lambda n: q in n.lower())):
        hits = sorted((n for n in names if pick(n)), key=lambda n: (len(n), n))
        if hits:
            return hits[0]
    return None


def op_help_html(name, lang="en", meta=None, dim="2d"):
    """Rich HTML help for one operator. Lookup order (see studio_assets/op_help/):
      1. op_help/<name>.<lang>.html   language-specific
      2. op_help/<name>.html          the authored page (**currently Japanese**)
      3. a generated card from the op's registry metadata (no file needed).
    The HTML may use anchors ``op:<name>`` (jump to a related op) and
    ``sample:<url-encoded ops>`` / ``run:<...>`` (load/run a sample pipeline).

    Any ``dim`` other than ``"2d"`` delegates to :func:`op_help_html_3d`, which looks
    under ``op_help/<dim>/`` — that serves 3-D **and every ledger family** (math /
    optics / imgmetrics / …). Op names collide across registries (e.g. ``fill_holes``
    exists in 2-D and 3-D), so the modality must be passed, not inferred from the name.

    2026-09-05: step 2 used to be documented as "default (English)". It is not — the
    bulk-generated pages are Japanese (the ones `tools/opdocs.py html` writes), and only
    three hand-authored pages (gaussian / otsu / sobel_mag) are English. Those three are
    deliberately left without language siblings so that picking a language never swaps a
    rich page (they carry runnable `sample:` pipelines) for a thinner generated one."""
    if dim != "2d":
        return op_help_html_3d(name, meta, lang=lang, subdir=dim)
    base = _help_root()
    for fn in ("%s.%s.html" % (name, lang), "%s.html" % name):
        p = os.path.join(base, fn)
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return help_plain_markup(_abs_fig_src(f.read(), _help_fig_root()))
            except Exception:
                break
    m = meta or {}
    if m.get("backend") == "general":
        # general-algorithm tier: a seq/scalar op run via the CLI, NOT an image op with a/b knobs.
        # (op_signature_detail / op_tooltip / add_op / apply_program already guard on this; the help
        # CARD was the one path that fell through to the false "Two knobs a, b" text — review finding.)
        def _esc(s):
            return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        sig = _esc(op_signature_detail(m)).replace("\n", "<br>")
        desc = _esc(m.get("desc") or "")
        return ("<h2 style='color:#f5a524;margin:0 0 4px 0'>%s "
                "<span style='color:#8b91a0;font-size:11px'>· general-algorithm tier</span></h2>"
                "<p style='color:#8b91a0'><b>%s</b></p>"
                "<p style='font-family:monospace;font-size:11px'>%s</p>"
                "<p style='color:#8b91a0;font-size:11px'>A <b>seq/scalar</b> op — not an image "
                "operator: it has no a/b knobs and does not enter the pipeline. Run it from the CLI "
                "(<code>fullseye algo run %s --seq ...</code>) or via "
                "<code>fullseye.run_algo(\"%s\", [...])</code>.</p>"
                % (_esc(name), desc, sig, _esc(name), _esc(name)))
    halcon = (" · HALCON: %s" % m["halcon"]) if m.get("halcon") else ""
    sorts = "%s → %s" % (m.get("in_sort", "?"), m.get("out_sort", "?"))
    return ("<h2 style='color:#f5a524;margin:0 0 4px 0'>%s "
            "<span style='color:#8b91a0;font-size:11px'>· %s%s</span></h2>"
            "<p style='color:#8b91a0'><b>%s</b></p>"
            "<p>Two knobs <b>a</b>, <b>b</b> in [0,1] tune this operator; hover the knob "
            "sliders for their live values.</p>"
            "<p style='color:#8b91a0;font-size:11px'>%s</p>"
            % (name, m.get("category", "operator"), halcon, sorts, tr(_NO_HELP_PAGE_NOTE)))


def opassist_html(name):
    """台帳 op の**入力補助**カード(引数フォーム仕様 / プリセット / 入力の作り方 / 注意)。

    `opassist` は 2-D の a,b ノブ(`param_specs`)が扱えない**実引数を取る台帳 op**の
    ための層。ここではその内容を help の末尾に足すだけで、失敗しても help 本体は出す
    (補助が本体を壊さない)。値型 `kind` と容器型 `container` が直交しているので、
    フォームの組み立ては「容器の form で分岐 → 要素を kind で描く」の 2 段で書ける。
    """
    try:
        import opassist
        info = opassist.assist(name)
    except Exception:                                    # noqa: BLE001 — 補助層
        return ""

    def _e(v):
        return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    rows = []
    for sp in info["params"]:
        c = sp.get("container") or {}
        form = c.get("form", "scalar")
        shape = "" if form in ("scalar", "data") else " %s" % (c.get("shape"),)
        extra = ""
        if sp["kind"] == "choice":
            extra = " · ".join(_e(x) for x in (sp.get("choices") or []))
        elif sp.get("default") is not None:
            extra = "既定 %s" % _e(sp["default"])
        if sp["kind"] == "data":
            extra = "入力データ (%s)" % _e(sp.get("sort"))
        rows.append("<tr><td style='color:#f5a524'>%s</td><td>%s%s</td>"
                    "<td style='color:#8b91a0'>%s</td><td style='color:#8b91a0'>%s</td></tr>"
                    % (_e(sp["name"]), _e(sp["kind"]), _e(shape),
                       _e(sp.get("unit") or ""), extra))
    out = ["<h3 style='color:#f5a524;margin:14px 0 4px 0'>入力補助</h3>",
           "<table style='font-size:11px;border-collapse:collapse'>"
           "<tr style='color:#8b91a0'><th align='left'>引数</th><th align='left'>型・形</th>"
           "<th align='left'>単位</th><th align='left'>候補 / 既定</th></tr>",
           "".join(rows), "</table>"]
    if info["presets"]:
        out.append("<p style='font-size:11px'><b>プリセット:</b> %s</p>"
                   % " · ".join(_e(k) for k in info["presets"]))
    for sort, makers in (info["inputs"] or {}).items():
        if makers:
            out.append("<p style='font-size:11px;color:#8b91a0'><b>%s</b> を作れる op: %s</p>"
                       % (_e(sort), ", ".join(_e(m) for m in makers[:8])))
    if info["next"]:
        out.append("<p style='font-size:11px;color:#8b91a0'><b>次に繋げる先:</b> %s</p>"
                   % ", ".join(_e(m) for m in info["next"][:8]))
    for note in info["preflight"]:
        out.append("<p style='font-size:11px;color:#f5a524'>⚠ %s</p>" % _e(note))
    return "".join(out)


def op_help_html_3d(name, meta=None, lang="en", subdir="3d"):
    """Rich HTML help for one non-2-D operator (3-D, or any ledger family).

    Reads ``op_help/<subdir>/<name>.<lang>.html`` then ``op_help/<subdir>/<name>.html``
    — bulk-generated from the Markdown corpus by ``tools/opdocs.py`` — and falls back to
    a small card built from registry metadata if neither exists. Kept separate from
    :func:`op_help_html` because op names collide across registries (e.g. ``fill_holes``),
    so each modality's help lives in its own directory and is looked up by modality.

    2026-09-05: ``lang`` and ``subdir`` were both missing. Without ``lang`` the 3-D pages
    **silently ignored the language the user picked**; without ``subdir`` the 494 ledger
    help pages that ``opdocs.py html`` generates under ``op_help/<dim>/`` could not be
    opened at all."""
    base = os.path.join(_help_root(), subdir)
    for fn in ("%s.%s.html" % (name, lang), "%s.html" % name):
        p = os.path.join(base, fn)
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return f.read() + opassist_html(name)
            except Exception:
                pass

    def _e(s):
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    m = meta or {}
    ins = m.get("in", "?")
    ins = " × ".join(ins) if isinstance(ins, (list, tuple)) else ins
    return ("<h2 style='color:#f5a524;margin:0 0 4px 0'>%s "
            "<span style='color:#8b91a0;font-size:11px'>· %s · 3D</span></h2>"
            "<p style='color:#8b91a0'><b>%s → %s</b></p>"
            "<p>%s</p>"
            "<p style='color:#8b91a0;font-size:11px'>%s</p>"
            % (_e(name), _e(m.get("category", "operator")), _e(ins),
               _e(m.get("out", "?")), _e(m.get("doc") or ""), _e(tr(_NO_HELP_PAGE_NOTE)))) + opassist_html(name)


def _python_highlighter_class(QtGui, QtCore):
    """Python syntax-highlighter factory for the Python Editor (keywords / strings /
    comments / numbers / def-class names / decorators). Triple-quoted
    strings are tracked across blocks with ``setCurrentBlockState`` (1 = inside
    ``'''``, 2 = inside ``\"\"\"``) so editing inside a docstring re-highlights.
    Known honest limitation: an opener that itself sits inside a one-line string
    or comment is still treated as an opener (lightweight lexer, not a parser)."""
    import keyword

    def _fmt(color, bold=False, italic=False):
        f = QtGui.QTextCharFormat()
        f.setForeground(QtGui.QColor(color))
        if bold:
            f.setFontWeight(QtGui.QFont.Bold)
        if italic:
            f.setFontItalic(True)
        return f

    class PythonHighlighter(QtGui.QSyntaxHighlighter):
        def __init__(self, doc):
            super().__init__(doc)
            self._str_fmt = _fmt(_C("syn_str"))
            self._rules = [
                (re.compile(r"\b(?:%s)\b" % "|".join(keyword.kwlist)),
                 _fmt(_C("syn_kw"), bold=True)),                             # keywords
                (re.compile(r"\b(?:self|cls)\b"), _fmt(_C("syn_num"))),
                (re.compile(r"\b\d+(?:\.\d*)?(?:[eE][+-]?\d+)?\b"), _fmt(_C("syn_num"))),
                (re.compile(r"(?:(?<=\bdef\s)|(?<=\bclass\s))\w+"),
                 _fmt(_C("syn_def"), bold=True)),
                (re.compile(r"@\w+(?:\.\w+)*"), _fmt(_C("syn_deco"))),         # decorators
                (re.compile(r"'[^'\n]*'|\"[^\"\n]*\""), self._str_fmt),      # 1-line strings
                (re.compile(r"#[^\n]*"), _fmt(_C("syn_cmt"), italic=True)),   # comments (4.5:1 in both schemes)
            ]
            self._fmt_roles = [(self._str_fmt, "syn_str")] + [
                (f, r) for (_rx, f), r in zip(self._rules, ("syn_kw", "syn_num", "syn_num", "syn_def",
                                                            "syn_deco", "syn_str", "syn_cmt"))]
            _THEMED["highlighters"].add(self)

        def retint(self):
            """Scheme switch: recolour the formats in place and re-highlight."""
            for f, role in self._fmt_roles:
                f.setForeground(QtGui.QColor(_C(role)))
            self.rehighlight()

        def highlightBlock(self, text):
            for rx, fmt in self._rules:
                for m in rx.finditer(text):
                    self.setFormat(m.start(), m.end() - m.start(), fmt)
            # -- triple-quoted strings span blocks (they overwrite the rule pass) --
            self.setCurrentBlockState(0)
            pos, state = 0, max(0, self.previousBlockState())
            while pos <= len(text):
                if state:
                    quote = "'''" if state == 1 else '"""'
                    end = text.find(quote, pos)
                    if end < 0:
                        self.setFormat(pos, len(text) - pos, self._str_fmt)
                        self.setCurrentBlockState(state)
                        return
                    self.setFormat(pos, end + 3 - pos, self._str_fmt)
                    pos, state = end + 3, 0
                else:
                    cands = [(i, st) for i, st in ((text.find("'''", pos), 1),
                                                   (text.find('"""', pos), 2)) if i >= 0]
                    if not cands:
                        return
                    pos, state = min(cands)

    return PythonHighlighter


def _zoom_view_class(QtWidgets, QtGui, QtCore):
    """画像ビューアの表示面: ホイールで拡大縮小(カーソルの位置を中心に)、左ドラッグで移動、
    カーソルの下の画素を ``on_hover(x, y)`` で知らせる(x = 列、y = 行、シーン座標 = 画素)。"""

    class ZoomView(QtWidgets.QGraphicsView):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setScene(QtWidgets.QGraphicsScene(self))
            self._item = QtWidgets.QGraphicsPixmapItem()
            self._item.setTransformationMode(QtCore.Qt.FastTransformation)   # 拡大で画素が見える(ぼかさない)
            self.scene().addItem(self._item)
            self.setDragMode(QtWidgets.QGraphicsView.ScrollHandDrag)
            self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
            self.setMouseTracking(True)
            self.setBackgroundBrush(QtGui.QColor(40, 40, 44))
            self.on_hover = None
            self.on_zoom = None

        def set_pixmap(self, pm):
            self._item.setPixmap(pm)
            self.scene().setSceneRect(QtCore.QRectF(pm.rect()))

        def zoom(self):
            return float(self.transform().m11())

        def set_zoom(self, z):
            z = max(0.02, min(float(z), 64.0))
            self.setTransform(QtGui.QTransform.fromScale(z, z))
            if self.on_zoom:
                self.on_zoom(z)

        def fit(self):
            if not self._item.pixmap().isNull():
                self.fitInView(self._item, QtCore.Qt.KeepAspectRatio)
                if self.on_zoom:
                    self.on_zoom(self.zoom())

        def wheelEvent(self, ev):
            f = 1.25 if ev.angleDelta().y() > 0 else 1 / 1.25
            self.set_zoom(self.zoom() * f)

        def mouseMoveEvent(self, ev):
            super().mouseMoveEvent(ev)
            if self.on_hover:
                p = self.mapToScene(ev.position().toPoint())
                self.on_hover(p.x() - 0.5, p.y() - 0.5)

    return ZoomView


def _code_editor_class(QtWidgets, QtGui, QtCore):
    """Editable Python code-editor widget factory for the Python Editor: monospace
    font, a line-number gutter, Tab -> 4 spaces, and auto-indent on Enter (copies
    the previous line's leading whitespace, one extra level after a trailing ':').
    Kept separate from :class:`ProgramEditor`, whose gutter carries pipeline-only
    state (breakpoints / per-stage timings) that has no meaning for a script."""

    class _Gutter(QtWidgets.QWidget):
        def __init__(self, editor):
            super().__init__(editor)
            self._editor = editor

        def sizeHint(self):
            return QtCore.QSize(self._editor.gutter_width(), 0)

        def paintEvent(self, ev):
            self._editor.paint_gutter(ev)

    class CodeEditor(QtWidgets.QPlainTextEdit):
        #: ドロップされたファイルの受け手(Python エディタが ``open_path`` を入れる)。None なら既定の動作。
        on_drop_files = None
        #: カーソル下の台帳 op 名で実行窓を開く受け手(Python エディタが入れる)。None なら項目を出さない。
        on_open_ledger_op = None

        def _local_files(self, ev):
            md = ev.mimeData()
            return [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []

        def dragEnterEvent(self, ev):
            if self.on_drop_files and self._local_files(ev):
                ev.acceptProposedAction()               # ファイルは「パスを文字で貼る」のでなく開く
            else:
                super().dragEnterEvent(ev)

        def dragMoveEvent(self, ev):
            if self.on_drop_files and self._local_files(ev):
                ev.acceptProposedAction()
            else:
                super().dragMoveEvent(ev)

        def dropEvent(self, ev):
            files = self._local_files(ev)
            if self.on_drop_files and files:
                self.on_drop_files(files)
                ev.acceptProposedAction()
            else:
                super().dropEvent(ev)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
            try:                                   # System settings: editor font size
                pt = int(_settings().value("ui/mono_font_pt", 10))
            except (TypeError, ValueError):
                pt = 10
            f = QtGui.QFont("Consolas"); f.setStyleHint(QtGui.QFont.Monospace)
            f.setPointSize(max(6, min(pt, 32)))
            self.setFont(f)
            # the app-level QSS also styles QPlainTextEdit fonts; a widget-level rule
            # outranks it so the configured size actually takes effect
            self.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace; "
                               "font-size:%dpt;" % max(6, min(pt, 32)))
            self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
            self._gutter = _Gutter(self)
            self.blockCountChanged.connect(lambda _n: self._update_gutter_width())
            self.updateRequest.connect(self._update_gutter)
            self._update_gutter_width()
            # --- 入力補助(2026-10-03): ``fs.ledger.`` / ``fs.`` の後で名前を出す ---
            # 台帳の op を選ぶと、データ引数と必須引数を並べた呼び出しの形まで入れ、
            # カーソルを最初の空欄に置く(打つ手数を減らす。何を渡すかは形が教える)。
            self._cmodel = QtCore.QStringListModel(self)
            self._completer = QtWidgets.QCompleter(self._cmodel, self)
            self._completer.setWidget(self)
            self._completer.setCompletionMode(QtWidgets.QCompleter.UnfilteredPopupCompletion)
            self._completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
            self._completer.setMaxVisibleItems(12)
            self._completer.activated.connect(self._insert_completion)
            self._ckind = None
            self._cword = ""

        def _line_before_cursor(self):
            cur = self.textCursor()
            return cur.block().text()[: cur.positionInBlock()]

        def word_under_cursor(self):
            """カーソル下の識別子(右クリック・Ctrl+Shift+L で op を開くのに使う)。"""
            import re
            cur = self.textCursor()
            text, i = cur.block().text(), cur.positionInBlock()
            for m in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", text):
                if m.start() <= i <= m.end():
                    return m.group(0)
            return ""

        def show_completions(self, force=False):
            """候補を出す。出したら True。``force`` は Ctrl+Space(打ちかけが空でも出す)。"""
            word, cands, kind = editor_completions(self._line_before_cursor())
            if kind is None or not cands or (not word and not force):
                self._completer.popup().hide()
                return False
            self._ckind, self._cword = kind, word
            self._cmodel.setStringList(cands)
            rect = self.cursorRect()
            rect.setWidth(max(260, self._completer.popup().sizeHintForColumn(0) + 24))
            self._completer.complete(rect)
            self._completer.popup().setCurrentIndex(self._cmodel.index(0, 0))
            return True

        def _insert_completion(self, name):
            cur = self.textCursor()
            for _ in range(len(self._cword)):
                cur.deletePreviousChar()
            if self._ckind == "ledger":
                text, pos = ledger_call_template(name)
                start = cur.position()
                cur.insertText(text)
                cur.setPosition(start + pos)
            else:
                cur.insertText(name)
            self.setTextCursor(cur)
            self._completer.popup().hide()

        def contextMenuEvent(self, ev):
            menu = self.createStandardContextMenu()
            word = self.word_under_cursor()
            if self.on_open_ledger_op is not None and word and word in ledger_op_names():
                menu.addSeparator()
                a = menu.addAction(tr("Try %s in the ledger op window") % word + "\tCtrl+Shift+L")
                a.triggered.connect(lambda _=False, w=word: self.on_open_ledger_op(w))
            a2 = menu.addAction(tr("Complete fs. / fs.ledger. name") + "\tCtrl+Space")
            a2.triggered.connect(lambda _=False: self.show_completions(force=True))
            menu.exec(ev.globalPos())

        def gutter_width(self):
            digits = max(2, len(str(max(1, self.blockCount()))))
            return 14 + self.fontMetrics().horizontalAdvance("9") * digits

        def _update_gutter_width(self):
            self.setViewportMargins(self.gutter_width(), 0, 0, 0)

        def _update_gutter(self, rect, dy):
            if dy:
                self._gutter.scroll(0, dy)
            else:
                self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
            if rect.contains(self.viewport().rect()):
                self._update_gutter_width()

        def resizeEvent(self, ev):
            super().resizeEvent(ev)
            cr = self.contentsRect()
            self._gutter.setGeometry(QtCore.QRect(cr.left(), cr.top(),
                                                  self.gutter_width(), cr.height()))

        def paint_gutter(self, ev):
            p = QtGui.QPainter(self._gutter)
            p.fillRect(ev.rect(), QtGui.QColor(_C("gutter")))
            p.setPen(QtGui.QColor(_C("muted")))
            block = self.firstVisibleBlock()
            n = block.blockNumber()
            top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
            while block.isValid() and top <= ev.rect().bottom():
                bh = self.blockBoundingRect(block).height()
                if block.isVisible() and top + bh >= ev.rect().top():
                    p.drawText(0, int(top), self._gutter.width() - 8,
                               self.fontMetrics().height(),
                               QtCore.Qt.AlignRight, str(n + 1))
                block = block.next(); top += bh; n += 1

        def keyPressEvent(self, ev):
            # 候補が出ている間の Enter / Tab / Esc は候補の側が受ける(Qt の QCompleter の作法)
            if self._completer.popup().isVisible() and ev.key() in (
                    QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter, QtCore.Qt.Key_Tab,
                    QtCore.Qt.Key_Escape, QtCore.Qt.Key_Backtab):
                ev.ignore()
                return
            if ev.key() == QtCore.Qt.Key_Space and ev.modifiers() & QtCore.Qt.ControlModifier:
                self.show_completions(force=True)
                return
            if ev.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                cur = self.textCursor()
                line = cur.block().text()[: cur.positionInBlock()]
                indent = line[: len(line) - len(line.lstrip())]
                if line.rstrip().endswith(":"):
                    indent += "    "
                super().keyPressEvent(ev)
                if indent:
                    self.insertPlainText(indent)
                return
            if ev.key() == QtCore.Qt.Key_Tab and not ev.modifiers():
                self.insertPlainText("    ")
                return
            super().keyPressEvent(ev)
            t = ev.text()
            if (t and (t.isalnum() or t in "._")) or (
                    self._completer.popup().isVisible() and ev.key() == QtCore.Qt.Key_Backspace):
                self.show_completions()

    return CodeEditor


#: ★2026-11-30 Program 欄は、エラーの文をその行の右側(行末の少し右)に 1 行で描く。文書には入れない
#: (ビューポートに上から描くだけ: 行の高さ・折り返し・コピーは変わらない)。右の余りがこの文字数ぶん未満なら
#: 描かない(波線とマウスの文は在る)。色はエラーの色を少し透かして、本文より控えめにする。
INLINE_ERROR_MIN_CHARS = 8
INLINE_ERROR_ALPHA = 0.86
INLINE_ERROR_MARK = "\u2715 "


def inline_error_line(message):
    """エラーの文から、行の右側に出す 1 行を取る(最初の空でない行。タブは空白にし、制御文字(ESC・NUL など)と前後の空白は落とす)。"""
    for line in str("" if message is None else message).splitlines():
        line = "".join(ch for ch in line.replace("\t", " ")
                       if not (ch < " " or "\x7f" <= ch <= "\x9f")).strip()     # C0 / DEL / C1
        if line:
            return line
    return ""


def _own_line_heads(line_no):
    """行 *line_no* 自身を指す前置き(UI のどの言語の言い方でも): ``line 3: `` / ``3 行目: `` / ``Zeile 3: `` …"""
    forms = ["line %d"]
    try:
        import studio_program_i18n
        forms = studio_program_i18n.line_label_forms()
    except Exception:                                # noqa: BLE001 - 表が読めなくても英語の形は落とせる
        pass
    return [str(int(line_no)).join(f.split("%d")) + ": " for f in forms]


def shift_error_lines(errors, first, removed, added, at_start, to_end=False):
    """行が増減したあとのエラーの行番号: ``{古い行: 文}`` -> ``{新しい行: 文}``(1-based)。

    行 *first* で始まった編集が、改行を *removed* 個消して *added* 個足した。*at_start* = 編集位置が行頭
    (その行ごと下へ動く。消したのなら、その行から消えた)。*to_end* = 消した範囲が文書の末尾まで届いた(その先に
    残る行は無い)。編集位置より前の行はそのまま、消えた行に在ったエラーは落とし、後ろの行は増減した行数だけずらす。
    """
    first, removed, added = int(first), max(0, int(removed)), max(0, int(added))
    gone_from = first if at_start else first + 1
    gone_to = float("inf") if to_end else first + removed - (1 if at_start else 0)
    out = {}
    for ln, msg in errors.items():
        ln = int(ln)
        if ln < gone_from:
            out[ln] = msg
        elif ln > gone_to:
            out[ln + added - removed] = msg
    return out


def inline_error_text(message, line_no=None):
    """行 *line_no* の右側に出す 1 行。その行自身を指す前置き ``line N: `` は落とす(その行に出しているので要らない。
    別の行を指している時は残す。日本語の UI の ``N 行目: `` など、他の言語の言い方も同じ)。"""
    line = inline_error_line(message)
    if line_no is not None:
        for head in _own_line_heads(line_no):
            if line.startswith(head) and len(line) > len(head):
                return line[len(head):].lstrip()
    return line


def fit_inline_text(text, width, measure, ellipsis="\u2026"):
    """*text* の 1 行目を幅 *width* に収めて返す。収まらなければ、末尾を *ellipsis* にして切る。

    *measure* は 文字列 -> 幅(Qt なら ``QFontMetrics.horizontalAdvance``、試験なら ``len``)。*width* と同じ単位。
    何も描けない(空の文・幅が 0 以下・「1 文字 + …」も入らない)なら ``""``。
    """
    line = inline_error_line(text)
    if not line or width <= 0:
        return ""
    if measure(line) <= width:
        return line
    lo, hi = 0, len(line) - 1                    # 残す文字数。lo は「入ると確かめた数」(0 = 何も入らない)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if measure(line[:mid].rstrip() + ellipsis) <= width:
            lo = mid
        else:
            hi = mid - 1
    return (line[:lo].rstrip() + ellipsis) if lo > 0 else ""


def _program_editor_class(QtWidgets, QtGui, QtCore):
    """A HDevelop/VS-style program editor widget factory.

    Features: a line-number + breakpoint gutter (click to toggle a breakpoint),
    per-line execution timing shown in the gutter, a current-execution-line
    highlight, and op-name autocomplete (IntelliSense). The editable text is the
    pipeline as one ``op a b`` statement per line; ``#`` starts a comment."""

    class _Gutter(QtWidgets.QWidget):
        def __init__(self, editor):
            super().__init__(editor)
            self._editor = editor

        def sizeHint(self):
            return QtCore.QSize(self._editor.gutter_width(), 0)

        def paintEvent(self, ev):
            self._editor.paint_gutter(ev)

        def mousePressEvent(self, ev):
            self._editor.gutter_click(ev)

    class _FindEdit(QtWidgets.QLineEdit):
        """検索欄・置換欄。Esc / F3 / Shift+F3 / Ctrl+F / Ctrl+H をウィンドウの同じキー(op の検索・ホールドアウト)
        より先に受ける。"""

        def __init__(self, bar):
            super().__init__()
            self._bar = bar

        def event(self, ev):
            if ev.type() == QtCore.QEvent.ShortcutOverride:
                k, m = ev.key(), ev.modifiers()
                ctrl = bool(m & QtCore.Qt.ControlModifier)
                if k in (QtCore.Qt.Key_Escape, QtCore.Qt.Key_F3) or (ctrl and k in (QtCore.Qt.Key_F, QtCore.Qt.Key_H)):
                    ev.accept()
                    return True
            return super().event(ev)

        def keyPressEvent(self, ev):
            k, m = ev.key(), ev.modifiers()
            shift = bool(m & QtCore.Qt.ShiftModifier)
            ctrl = bool(m & QtCore.Qt.ControlModifier)
            if k == QtCore.Qt.Key_Escape:
                self._bar.close_bar(); return
            if k == QtCore.Qt.Key_F3:
                self._bar.step(backward=shift); return
            if ctrl and k in (QtCore.Qt.Key_F, QtCore.Qt.Key_H):
                self._bar.open(replace=(k == QtCore.Qt.Key_H)); return
            if k in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                if self is self._bar.replace_edit:
                    self._bar.replace_one()
                else:
                    self._bar.step(backward=shift)
                return
            super().keyPressEvent(ev)

    class _FindBar(QtWidgets.QWidget):
        """Program 欄の下に出す検索・置換の帯(★2026-11-12 IDE 第 1 便, B-4)。
        Ctrl+F = 検索、Ctrl+H = 置換つき、F3 / Shift+F3 = 次 / 前、Esc = 閉じる。全置換は 1 回の Undo で戻る。"""

        def __init__(self, editor):
            super().__init__()
            self._ed = editor
            self.setObjectName("ProgramFindBar")
            lay = QtWidgets.QVBoxLayout(self)
            lay.setContentsMargins(2, 2, 2, 2); lay.setSpacing(2)
            row1 = QtWidgets.QHBoxLayout(); row1.setSpacing(3)
            self.find_edit = _FindEdit(self)
            self.find_edit.setPlaceholderText(tr("Find"))
            self.find_edit.setClearButtonEnabled(True)
            self.case = QtWidgets.QCheckBox("Aa")
            self.case.setToolTip(tr("Match case"))
            self.btn_prev = QtWidgets.QToolButton(); self.btn_prev.setText("\u2191")
            self.btn_prev.setToolTip(tr("Find previous"))
            self.btn_next = QtWidgets.QToolButton(); self.btn_next.setText("\u2193")
            self.btn_next.setToolTip(tr("Find next"))
            self.btn_close = QtWidgets.QToolButton(); self.btn_close.setText("\u2715")
            self.btn_close.setToolTip(tr("Close"))
            self.count = QtWidgets.QLabel(""); self.count.setProperty("hint", True)
            for w_ in (self.find_edit,):
                row1.addWidget(w_, 1)
            for w_ in (self.case, self.btn_prev, self.btn_next, self.count, self.btn_close):
                row1.addWidget(w_)
            lay.addLayout(row1)
            self.replace_row = QtWidgets.QWidget()
            row2 = QtWidgets.QHBoxLayout(self.replace_row); row2.setContentsMargins(0, 0, 0, 0); row2.setSpacing(3)
            self.replace_edit = _FindEdit(self)
            self.replace_edit.setPlaceholderText(tr("Replace with"))
            self.btn_replace = QtWidgets.QPushButton(tr("Replace"))
            self.btn_replace_all = QtWidgets.QPushButton(tr("Replace all"))
            self.btn_replace.setToolTip(tr("Replace the selected match and go to the next one"))
            self.btn_replace_all.setToolTip(tr("Replace every match (one Undo brings them all back)"))
            row2.addWidget(self.replace_edit, 1); row2.addWidget(self.btn_replace); row2.addWidget(self.btn_replace_all)
            lay.addWidget(self.replace_row)
            self.btn_next.clicked.connect(lambda _=False: self.step(False))
            self.btn_prev.clicked.connect(lambda _=False: self.step(True))
            self.btn_close.clicked.connect(lambda _=False: self.close_bar())
            self.btn_replace.clicked.connect(lambda _=False: self.replace_one())
            self.btn_replace_all.clicked.connect(lambda _=False: self.replace_all())
            self.find_edit.textChanged.connect(lambda _t: self._update_count())
            self.case.toggled.connect(lambda _c: self._update_count())
            self.hide()

        # -- 開く・閉じる --
        def open(self, replace=False, seed=None):
            self.show()
            self.replace_row.setVisible(bool(replace))
            if seed:
                self.find_edit.setText(seed)
            self.find_edit.setFocus()
            self.find_edit.selectAll()
            self._update_count()

        def close_bar(self):
            self.hide()
            self._ed.setFocus()

        # -- 検索 --
        def _flags(self, backward=False):
            fl = QtGui.QTextDocument.FindFlag(0)
            if self.case.isChecked():
                fl |= QtGui.QTextDocument.FindCaseSensitively
            if backward:
                fl |= QtGui.QTextDocument.FindBackward
            return fl

        def matches(self):
            """本文の中の一致の数。"""
            q = self.find_edit.text()
            if not q:
                return 0
            doc, n = self._ed.document(), 0
            c = doc.find(q, 0, self._flags())
            while not c.isNull():
                n += 1
                c = doc.find(q, c, self._flags())
            return n

        def _update_count(self):
            q = self.find_edit.text()
            n = self.matches() if q else 0
            self.count.setText("" if not q else (tr("%d matches") % n if n else tr("no match")))
            return n

        def step(self, backward=False):
            """次(``backward`` なら前)の一致へ移る。末尾まで行ったら先頭から(戻って来る)。見つけたら True。"""
            q = self.find_edit.text()
            if not q:
                return False
            ed = self._ed
            if ed.find(q, self._flags(backward)):
                return True
            cur = ed.textCursor()
            cur.movePosition(QtGui.QTextCursor.End if backward else QtGui.QTextCursor.Start)
            ed.setTextCursor(cur)
            found = ed.find(q, self._flags(backward))
            if not found:
                self.count.setText(tr("no match"))
            return found

        # -- 置換 --
        def replace_one(self):
            """いま選んでいる一致を置き換えて次へ。選んでいなければ次の一致を選ぶだけ。"""
            q = self.find_edit.text()
            if not q:
                return False
            ed = self._ed
            sel = ed.textCursor().selectedText()
            same = (sel == q) if self.case.isChecked() else (sel.lower() == q.lower())
            if same:
                ed.textCursor().insertText(self.replace_edit.text())
            ok = self.step(False)
            self._update_count()
            return ok

        def replace_all(self):
            """全件を置き換える。**1 回の Undo で全部戻る**(編集ブロックで包む)。置き換えた件数を返す。"""
            q, r = self.find_edit.text(), self.replace_edit.text()
            if not q:
                return 0
            doc = self._ed.document()
            guard = QtGui.QTextCursor(doc)
            guard.beginEditBlock()
            n = 0
            try:
                c = doc.find(q, 0, self._flags())
                while not c.isNull():
                    c.insertText(r)
                    n += 1
                    c = doc.find(q, c, self._flags())      # 置換した文の後ろから(置換語に q を含んでも無限にならない)
            finally:
                guard.endEditBlock()
            self.count.setText(tr("%d replaced") % n)
            if self._ed.on_message is not None:
                self._ed.on_message(tr("%d replaced") % n)
            return n

    class ProgramEditor(QtWidgets.QPlainTextEdit):
        BREAK = property(lambda self: _C("err"))     # breakpoint dot: the error colour of the scheme
        #: ★2026-11-12 IDE 第 1 便: 窓(build_window)が入れる受け手。None なら何もしない(部品単体でも動く)。
        on_open_help = None        # (op 名) -> None   : Shift+F1 で op のヘルプを開く
        on_message = None          # (文) -> None      : 状態行へ 1 行
        on_font_change = None      # (pt) -> None      : 文字サイズの保存と全欄への反映
        on_run_selection = None    # () -> None        : 選んだ行だけを実行
        #: ★2026-11-13 Python のモード(studio_pymode): True を返す受け手が居る間、行の装飾は PyEditAssist が描く。
        assist_hook = None         # () -> bool
        comment_prefix = "*"       # Ctrl+/ の行コメント(パイプラインの記法 "*"、Python のモード "#")
        legacy_completion = True   # op 名の QCompleter(Python のモードでは PyEditAssist の補完に任せる)

        def __init__(self, words=(), parent=None, tip=None):
            super().__init__(parent)
            self.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
            f = QtGui.QFont("Consolas"); f.setStyleHint(QtGui.QFont.Monospace); f.setPointSize(10)
            self.setFont(f)
            self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
            self.breakpoints = set()          # 1-based line numbers
            self.timings = {}                 # 1-based line -> milliseconds (float)
            self._exec_line = -1
            self._gutter = _Gutter(self)
            self.blockCountChanged.connect(lambda _n: self._update_gutter_width())
            self.updateRequest.connect(self._update_gutter)
            self.cursorPositionChanged.connect(self._highlight)
            self._update_gutter_width()
            self._highlight()
            # --- IntelliSense: op-name completion popup ---
            # HDevelop のツールヒントのように、打った文字を名前の**どこかに含む** op を出す。
            # 絞り込みは opsearch(名前順の一覧への二分探索 + 接尾辞配列への二分探索)で行い、
            # QCompleter には絞った結果だけを渡す(UnfilteredPopupCompletion = Qt 側で再フィルタしない)。
            import opsearch
            self._index = opsearch.OpNameIndex(words)
            self._tip = tip
            self._model = QtGui.QStandardItemModel(self)
            self._completer = QtWidgets.QCompleter(self._model, self)
            self._completer.setWidget(self)
            self._completer.setCompletionMode(QtWidgets.QCompleter.UnfilteredPopupCompletion)
            self._completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
            self._completer.setMaxVisibleItems(12)
            self._completer.activated.connect(self._insert_completion)
            self._query = ""
            self._words = set(words)
            self._errors = {}                 # 1-based 行 -> 構文エラーの文(波線とガターの赤印)
            self._errors_seq = 0              # その表が最後に変わった順番(_next_error_seq。「AI に聞く」が新しさを比べる)
            self._runtime_errors = {}         # 1-based 行 -> 実行時エラーの文(行の右側とマウスの文。構文エラーとは別)
            self._runtime_text = None         # その実行時エラーが出た時の文面(違う文面になったら消す)
            self._inline_syntax = {}          # 1-based 行 -> 右側に出す 1 行(set_errors の時に作り置く。描くたびに整形しない)
            self._runtime_as_set = {}         # 同じ物の、出た時のまま(行の増減でずらす前。同じ文面に戻ったら、これに戻す)
            self._inline_runtime = {}         # 同じ物の、実行時エラーの分
            self._inline_cache = None         # 上の 2 つを重ねた物(None = 作り直す)
            self._inline_moved = False        # 行番号をずらした(波線とガターの赤印を contentsChanged で引き直す)
            self._inline_blocks = self.document().blockCount()         # 直前の行数と文字数
            self._inline_chars = self.document().characterCount()      # (行の増減と「末尾まで消した」を知る)
            self.document().contentsChange.connect(self._inline_on_contents_change)
            self.document().contentsChanged.connect(self._inline_on_contents_changed)
            self.horizontalScrollBar().valueChanged.connect(self._inline_repaint)
            self._ide_init()

        # -- gutter geometry / painting --
        def gutter_width(self):
            digits = max(2, len(str(max(1, self.blockCount()))))
            num = self.fontMetrics().horizontalAdvance("9") * digits
            return 16 + num + 62          # dot + number + "  123.4ms"

        def _update_gutter_width(self):
            self.setViewportMargins(self.gutter_width(), 0, 0, 0)

        def _update_gutter(self, rect, dy):
            if dy:
                self._gutter.scroll(0, dy)
            else:
                self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
            if rect.contains(self.viewport().rect()):
                self._update_gutter_width()

        def resizeEvent(self, ev):
            super().resizeEvent(ev)
            cr = self.contentsRect()
            self._gutter.setGeometry(QtCore.QRect(cr.left(), cr.top(),
                                                  self.gutter_width(), cr.height()))

        def paint_gutter(self, ev):
            p = QtGui.QPainter(self._gutter)
            p.fillRect(ev.rect(), QtGui.QColor(_C("gutter")))
            block = self.firstVisibleBlock()
            n = block.blockNumber()
            top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
            bottom = top + self.blockBoundingRect(block).height()
            fm = self.fontMetrics()
            w = self._gutter.width()
            numw = 16 + fm.horizontalAdvance("9") * max(2, len(str(max(1, self.blockCount()))))
            while block.isValid() and top <= ev.rect().bottom():
                if block.isVisible() and bottom >= ev.rect().top():
                    ln = n + 1
                    if ln in self.breakpoints:      # breakpoint dot
                        p.setBrush(QtGui.QColor(self.BREAK)); p.setPen(QtCore.Qt.NoPen)
                        p.drawEllipse(3, int(top) + (fm.height() - 8) // 2, 8, 8)
                    p.setPen(QtGui.QColor(_C("err") if ln == self._exec_line else _C("muted")))
                    p.drawText(0, int(top), numw, fm.height(),
                               QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, str(ln))
                    if ln in self._errors:          # 構文エラーの行: ガターの右端に赤い印
                        p.fillRect(w - 5, int(top), 4, fm.height(), QtGui.QColor(self.BREAK))
                    ms = self.timings.get(ln)
                    if ms is not None:              # per-line execution time
                        p.setPen(QtGui.QColor(_C("accent")))
                        p.drawText(0, int(top), w - 4, fm.height(),
                                   QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, "%.1fms" % ms)
                block = block.next()
                top = bottom
                bottom = top + self.blockBoundingRect(block).height()
                n += 1
            p.end()

        def gutter_click(self, ev):
            block = self.firstVisibleBlock()
            n = block.blockNumber()
            top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
            bottom = top + self.blockBoundingRect(block).height()
            y = ev.position().y() if hasattr(ev, "position") else ev.y()
            while block.isValid():
                if top <= y <= bottom:
                    ln = n + 1
                    self.breakpoints.symmetric_difference_update({ln})
                    self._gutter.update()
                    self._highlight()                       # Python のモード: 行の色(PyEditAssist)も付け直す
                    return
                block = block.next(); n += 1
                top = bottom; bottom = top + self.blockBoundingRect(block).height()

        # -- highlights --
        def set_exec_line(self, ln):
            self._exec_line = int(ln)
            self._highlight()
            self._gutter.update()

        def clear_exec(self):
            self._exec_line = -1
            self.timings = {}
            self._highlight(); self._gutter.update()

        def set_timings(self, timings):
            self.timings = dict(timings or {})
            self._gutter.update()

        def _highlight(self):
            import studio_editops_qt as _eq                    # noqa: PLC0415
            if _eq.selections_unsafe_now(self):                # 空の文書 = clear() の途中かも: 次の一回りで描く(2026-12-01)
                _eq.defer_selection_refresh(self, self._highlight)
                return
            hook = self.assist_hook
            if hook is not None and hook():                 # Python のモード: 印は PyEditAssist が 1 回で描く
                return
            sels = []
            cur = QtWidgets.QTextEdit.ExtraSelection()
            cur.format.setBackground(QtGui.QColor(_C("curline")))
            cur.format.setProperty(QtGui.QTextFormat.FullWidthSelection, True)
            cur.cursor = self.textCursor(); cur.cursor.clearSelection()
            sels.append(cur)
            if self._exec_line > 0:
                doc = self.document()
                blk = doc.findBlockByNumber(self._exec_line - 1)
                if blk.isValid():
                    ex = QtWidgets.QTextEdit.ExtraSelection()
                    ex.format.setBackground(QtGui.QColor(_C("execline")))
                    ex.format.setProperty(QtGui.QTextFormat.FullWidthSelection, True)
                    c = self.textCursor(); c.setPosition(blk.position()); c.clearSelection()
                    ex.cursor = c
                    sels.append(ex)
            for ln in sorted(getattr(self, "_errors", {})):          # 構文エラーの行は波線
                blk = self.document().findBlockByNumber(ln - 1)
                if not blk.isValid():
                    continue
                sq = QtWidgets.QTextEdit.ExtraSelection()
                sq.format.setUnderlineStyle(QtGui.QTextCharFormat.WaveUnderline)
                sq.format.setUnderlineColor(QtGui.QColor(self.BREAK))
                c = QtGui.QTextCursor(blk)
                c.select(QtGui.QTextCursor.LineUnderCursor)
                sq.cursor = c
                sels.append(sq)
            self.setExtraSelections(sels)

        # -- autocomplete --
        def _text_under_cursor(self):
            c = self.textCursor(); c.select(QtGui.QTextCursor.WordUnderCursor)
            return c.selectedText()

        def _insert_completion(self, completion):
            # 途中一致でも選べるように、カーソル下の語を**丸ごと**選んだ op 名で置き換える
            c = self.textCursor()
            c.select(QtGui.QTextCursor.WordUnderCursor)
            c.insertText(completion)
            self.setTextCursor(c)

        def completion_candidates(self, prefix, limit=50):
            """打った語に対する候補(順位 → 名前順)。Qt を使わずに試験できる入口。

            ★2026-11-12(B-9): 完全一致 → 前方一致(**短い名前が先**: ``gaus`` で gaussian が gauss_filter より前)→
            それ以外(opsearch の順位のまま)。前方一致の中が索引順だったので、完全に近い名前が 3 番目に沈んでいた。"""
            names = self._index.search(prefix, limit=None)
            q = prefix.strip().lower()
            if q:
                def _cls(n):
                    low = n.lower()
                    return 0 if low == q else (1 if low.startswith(q) else 2)
                names = sorted(names, key=lambda n: (_cls(n), len(n) if _cls(n) == 1 else 0))   # 安定: 同順位は元の順
            return names if limit is None else names[:limit]

        def _fill_model(self, prefix):
            self._model.clear()
            for name in self.completion_candidates(prefix):
                it = QtGui.QStandardItem(name)
                if self._tip is not None:
                    try:
                        it.setToolTip(self._tip(name))
                    except Exception:                   # noqa: BLE001 - ツールヒントが無くても候補は出す
                        pass
                self._model.appendRow(it)
            self._query = prefix

        # ------------------------------------------------------------------ #
        # ★2026-11-12 IDE 第 1 便: ホバーヘルプ / 構文エラーの印 / キー経路        #
        # ------------------------------------------------------------------ #
        def _ide_init(self):
            """IDE 部品の初期化(__init__ の最後から)。"""
            self.find_bar = _FindBar(self)             # 置き場は窓の側(欄の下)。この欄は持ち主として動かす

        def open_find(self, replace=False):
            """検索帯を開く(Ctrl+F / Ctrl+H)。1 行だけ選んでいれば、それを検索語にする。"""
            sel = self.textCursor().selectedText()
            seed = sel if (sel and "\u2029" not in sel and len(sel) <= 200) else None
            self.find_bar.open(replace, seed)

        def word_under_cursor(self):
            """カーソル下(または直前)の識別子。無ければ空文字。"""
            import re
            cur = self.textCursor()
            text, i = cur.block().text(), cur.positionInBlock()
            for m in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", text):
                if m.start() <= i <= m.end():
                    return m.group(0)
            return ""

        def help_for_word(self):
            """カーソル下の op のヘルプを開く(Shift+F1)。op 名でなければ開かず、状態行に 1 行。
            F1 の割り当て(キー一覧)は変えない。"""
            w = self.word_under_cursor()
            if w and w in self._words:
                if self.on_open_help is not None:
                    self.on_open_help(w)
                return True
            self._say(tr("not an operator: %s") % w if w else tr("no operator under the cursor"))
            return False

        def _relayout_gutter(self):
            self._update_gutter_width()
            cr = self.contentsRect()
            self._gutter.setGeometry(QtCore.QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

        def zoom(self, delta):
            """文字サイズを *delta* pt 変える(6〜32 の範囲)。窓があれば設定へ保存し全部のコード欄へ反映する。"""
            cur = self.font().pointSize()
            pt = max(6, min(32, cur + int(delta)))
            if pt == cur:
                return pt
            if self.on_font_change is not None:
                self.on_font_change(pt)
            else:
                f = self.font(); f.setPointSize(pt); self.setFont(f)
            self._relayout_gutter()
            return pt

        def wheelEvent(self, ev):
            if ev.modifiers() & QtCore.Qt.ControlModifier:        # Ctrl+ホイール: 文字サイズ(上 = 大きく)
                dy = ev.angleDelta().y()
                if dy:
                    self.zoom(1 if dy > 0 else -1)
                ev.accept()
                return
            super().wheelEvent(ev)

        def toggle_comment(self):
            """選んだ行(選びが無ければカーソルの行)の行コメント ``* `` を付け外す(Ctrl+/)。

            対象の行が**全部**コメントなら外し、1 行でもコメントでなければ全部に付ける。空行は触らない。
            選びが次の行の行頭で終わっていれば、その行は含めない。全体で 1 回の Undo。"""
            cur = self.textCursor()
            doc = self.document()
            first = doc.findBlock(cur.selectionStart())
            last = doc.findBlock(cur.selectionEnd())
            if cur.hasSelection() and last.blockNumber() > first.blockNumber() and cur.selectionEnd() == last.position():
                last = last.previous()
            blocks, b = [], first
            while b.isValid() and b.blockNumber() <= last.blockNumber():
                if b.text().strip():
                    blocks.append(b)
                b = b.next()
            if not blocks:
                return 0
            cp = self.comment_prefix or "*"
            uncomment = all(x.text().lstrip().startswith(cp) for x in blocks)
            guard = QtGui.QTextCursor(doc)
            guard.beginEditBlock()
            try:
                for blk in blocks:
                    t = blk.text()
                    c = QtGui.QTextCursor(blk)
                    if uncomment:
                        ind = len(t) - len(t.lstrip())
                        c.setPosition(blk.position() + ind)
                        c.movePosition(QtGui.QTextCursor.Right, QtGui.QTextCursor.KeepAnchor,
                                       len(cp) + 1 if t[ind:ind + len(cp) + 1] == cp + " " else len(cp))
                        c.removeSelectedText()
                    else:
                        c.setPosition(blk.position())
                        c.insertText(cp + " ")
            finally:
                guard.endEditBlock()
            return len(blocks)

        def _say(self, text):
            if self.on_message is not None:
                self.on_message(text)

        def set_errors(self, errors):
            """構文エラーを 1-based 行 -> 文 で受け、波線とガターの赤印を付け直す(空なら全部消える)。"""
            new = dict(errors or {})
            if new and new != self._errors:            # 中身が変わった時だけ(検査は、同じ結果でも呼ぶ事がある)
                self._errors_seq = _next_error_seq()
            self._errors = new
            self._inline_syntax, self._inline_cache = self._inline_of(self._errors), None
            self._highlight()
            self._gutter.update()
            self.viewport().update()                   # 行の右側の文(paintEvent)

        def errors(self):
            return dict(self._errors)

        def errors_seq(self):
            """エラーの表が最後に変わった順番(``_next_error_seq`` の値。まだ無ければ 0)。"""
            return self._errors_seq

        # ------------------------------------------------------------------ #
        # ★2026-11-30 エラーの文を、その行の右側に出す(Error Lens 風)          #
        # ------------------------------------------------------------------ #
        def set_runtime_errors(self, errors):
            """実行時エラーを 1-based 行 -> 文 で受ける(パイプラインのモードで、段が例外を出した行)。

            構文エラー(:meth:`set_errors`)とは別に持つ: 構文検査は打つたびに ``_errors`` を入れ替えるので、混ぜると
            消える。出るのは行の右側とマウスの文だけ(波線とガターの赤印は構文エラーの物)。その後に文面が変われば
            自分で消える(行の対応が当てにならなくなるので)。空を渡せば消える。"""
            errors = {int(k): str(v) for k, v in dict(errors or {}).items()}
            self._set_runtime(errors, self.toPlainText() if errors else None)

        def _set_runtime(self, errors, text):
            self._runtime_errors, self._runtime_as_set = dict(errors), dict(errors)
            self._runtime_text = text if errors else None
            self._inline_runtime, self._inline_cache = self._inline_of(self._runtime_errors), None
            self.viewport().update()

        def clear_runtime_errors(self):
            if self._runtime_errors or self._runtime_text is not None:
                self.set_runtime_errors({})

        def runtime_errors(self):
            return dict(self._runtime_errors)

        def inline_messages(self):
            """行の右側に出す文: 1-based 行 -> 1 行の文(先頭の印「✕ 」は含まない。幅で切る前の全文)。

            同じ行に構文エラーと実行時エラーが在れば、構文エラー。複数行の文は 1 行目だけ。その行自身を指す前置き
            ``line N: `` は落とす。試験と読み上げのための読み取り用の口。いま実際に描いている物(見えている行だけ・
            幅で切った後)は :meth:`inline_layout`。"""
            return dict(sorted(self._inline_texts().items()))

        @staticmethod
        def _inline_of(errors):
            """``{行: 文}`` -> ``{行: 右側に出す 1 行}``(1 行が空になる文は入れない)。"""
            out = {}
            for ln, msg in errors.items():
                line = inline_error_text(msg, ln)
                if line:
                    out[int(ln)] = line
            return out

        def _inline_texts(self):
            """行 -> 右側に出す 1 行(作り置き。読むだけで、変えない)。paintEvent はカーソルの点滅でも走るので、
            そのたびに全エラーを整形して並べ替えない: 作るのは :meth:`set_errors` / :meth:`set_runtime_errors` の時だけ。
            行の増減では、作った物を行番号ごとずらす(整形し直すと、文の中の古い行番号 ``line 3: `` が前置きとして残る)。"""
            if self._inline_cache is None:
                self._inline_cache = {**self._inline_runtime, **self._inline_syntax}   # 後の物が勝つ = 構文エラーを優先
            return self._inline_cache

        def inline_layout(self):
            """いま右側に文を描いている行: 1-based 行 -> (ビューポート座標の QRect, 描いている文字列)。

            paintEvent はこの結果をそのまま描く(試験が見る物と画面が同じ)。入らない行: 見えていない行、右の余りが
            ``INLINE_ERROR_MIN_CHARS`` 文字ぶん未満の行(長い行・狭い欄。波線とマウスの文は在る)。右端を超える分は
            「…」で切る。行を折り返している時は、最後の見た目の行の末尾の右。"""
            msgs = self._inline_texts()                         # 見えている行だけを引く(全件を並べ替えない)
            out = {}
            if not msgs:
                return out
            vp = self.viewport().rect()
            fm = self.fontMetrics()
            cw = max(1, fm.horizontalAdvance("9"))
            gap, pad = 3 * cw, max(2, cw // 2)                  # 行末からの間 / 右端の余白
            block = self.firstVisibleBlock()
            geo = self.blockBoundingGeometry(block).translated(self.contentOffset())
            top, x_left = geo.top(), geo.left()
            while block.isValid() and top <= vp.bottom():       # 見えている行だけ(長いプログラムでも重くしない)
                bottom = top + self.blockBoundingRect(block).height()
                ln = block.blockNumber() + 1
                if ln in msgs and block.isVisible() and bottom >= vp.top():
                    c = QtGui.QTextCursor(block)
                    c.movePosition(QtGui.QTextCursor.EndOfBlock)
                    r = self.cursorRect(c)                      # 行末(折り返していれば最後の見た目の行の末尾)
                    x_end = r.x()
                    tl = block.layout()
                    if tl is not None and tl.lineCount() > 0:
                        # 右から左の文字で終わる行・IME の未確定の文字では、行末のカーソルは本文の右端に居ない
                        # (文が本文に重なった)。描かれている本文の右端から測る。左から右の行は今までと同じ位置
                        nat = x_left + tl.lineAt(tl.lineCount() - 1).naturalTextRect().right()
                        if nat > x_end + 1:
                            x_end = int(math.ceil(nat))
                    x0 = x_end + gap
                    avail = vp.width() - pad - x0
                    if avail >= INLINE_ERROR_MIN_CHARS * cw:
                        shown = fit_inline_text(INLINE_ERROR_MARK + msgs[ln], avail, fm.horizontalAdvance)
                        if shown:
                            out[ln] = (QtCore.QRect(x0, r.y(), avail, r.height()), shown)
                block = block.next()
                top = bottom
            return out

        def _inline_repaint(self, *_):
            if self._errors or self._runtime_errors:
                self.viewport().update()

        def _inline_on_contents_change(self, pos, removed, added):
            """文面が変わる所(``contentsChanged`` より先に来る): 行が増減したら、編集位置より後ろのエラーの行番号を
            同じ行数だけずらす(構文エラーと実行時エラーの両方。消えた行に在った物は落とす)。

            検査は打鍵が 250 ms 止まるまで走らないので、ずらさないと、エラーの行より上で Enter を押して打ち続ける間、
            文・波線・ガターの赤印が古い行番号の(正しい)行に付く。「次の ``set_errors`` まで隠す」は使えない:
            検査の結果が前と同じなら ``set_errors`` は呼ばれない。ここでは辞書だけを直す(文書の配置はまだ古い)。
            引き直しは :meth:`_inline_on_contents_changed`。"""
            doc = self.document()
            blocks, chars = doc.blockCount(), doc.characterCount()
            old_blocks, old_chars = self._inline_blocks, self._inline_chars
            self._inline_blocks, self._inline_chars = blocks, chars
            delta = blocks - old_blocks
            if not delta or not (self._errors or self._runtime_errors):
                return
            blk, end = doc.findBlock(pos), doc.findBlock(pos + added)
            if not blk.isValid():
                blk = doc.lastBlock()
            if not end.isValid():                               # 足した範囲が末尾まで(Qt は全体の入れ替えで 1 多く言う)
                end = doc.lastBlock()
            n_removed = max(0, end.blockNumber() - blk.blockNumber() - delta)      # 消えた改行の数
            how = (blk.blockNumber() + 1, n_removed, n_removed + delta, pos <= blk.position(),
                   removed > 0 and pos + removed >= old_chars - 1)
            self._errors = shift_error_lines(self._errors, *how)
            self._runtime_errors = shift_error_lines(self._runtime_errors, *how)
            self._inline_syntax = shift_error_lines(self._inline_syntax, *how)
            self._inline_runtime = shift_error_lines(self._inline_runtime, *how)
            self._inline_cache, self._inline_moved = None, True

        def _inline_on_contents_changed(self):
            """文面が変わった: 実行時エラーは、出た時の文面と違えば消す。右側の文は行末に付いて動くので描き直す。"""
            if self._inline_moved:                              # 行番号をずらした: 波線とガターの赤印も同じ辞書から引き直す
                self._inline_moved = False                      # (ここは文書の配置が新しくなった後。contentsChange の中は早い)
                self._highlight()
                self._gutter.update()
                self.viewport().update()
            if self._runtime_text is not None:                  # 実行時エラーは、出た時の文面にだけ付く
                if self.toPlainText() != self._runtime_text:
                    self._set_runtime({}, None)
                elif self._runtime_errors != self._runtime_as_set:
                    # 同じ文面への書き直し(段の列からの作り直し)で、いったん行番号を動かした・落とした: 出た時の行へ戻す
                    self._set_runtime(self._runtime_as_set, self._runtime_text)
            self._inline_repaint()

        def setDocument(self, doc):
            """文書ごとの差し替え(Python のモードとの行き来): 前の文書の実行時エラーは消し、文面の受け手を付け替える。"""
            old = self.document()
            if old is not None:
                for name, slot in (("contentsChange", self._inline_on_contents_change),
                                   ("contentsChanged", self._inline_on_contents_changed)):
                    try:
                        getattr(old, name).disconnect(slot)
                    except (RuntimeError, TypeError):           # もう繋がっていない / 文書が先に消えた
                        pass
            super().setDocument(doc)
            self.document().contentsChange.connect(self._inline_on_contents_change)
            self.document().contentsChanged.connect(self._inline_on_contents_changed)
            self._inline_blocks, self._inline_chars = self.document().blockCount(), self.document().characterCount()
            self._inline_moved = False
            self._set_runtime({}, None)

        def paintEvent(self, ev):
            super().paintEvent(ev)
            lay = self.inline_layout()
            if not lay:
                return
            p = QtGui.QPainter(self.viewport())
            try:
                p.setFont(self.font())
                col = QtGui.QColor(self.BREAK)                  # 波線・ガターの赤印と同じ、配色のエラーの色
                col.setAlphaF(INLINE_ERROR_ALPHA)               # 少し透かして、本文より控えめに
                p.setPen(col)
                flags = int(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter | QtCore.Qt.TextSingleLine)
                for rect, shown in lay.values():
                    if rect.intersects(ev.rect()):
                        p.drawText(rect, flags, shown)
            finally:
                p.end()

        def goto_line(self, ln, focus=True):
            """1-based の行へカーソルを移す(Problems の行を押したとき)。"""
            blk = self.document().findBlockByNumber(max(1, int(ln)) - 1)
            if not blk.isValid():
                blk = self.document().lastBlock()
            c = self.textCursor(); c.setPosition(blk.position()); self.setTextCursor(c)
            self.ensureCursorVisible()
            if focus:
                self.setFocus()

        def _word_at(self, vp_pos):
            """ビューポート座標の下にある識別子 -> (語, 1-based 行)。行の右端の外・空白なら ("", 行)。"""
            import re
            cur = self.cursorForPosition(vp_pos)
            text, i = cur.block().text(), cur.positionInBlock()
            ln = cur.blockNumber() + 1
            r = self.cursorRect(cur)
            if vp_pos.x() > r.x() + self.fontMetrics().horizontalAdvance("9") * 1.5 and i >= len(text):
                return "", ln
            for m in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", text):
                if m.start() <= i <= m.end():
                    return m.group(0), ln
            return "", ln

        def hover_text(self, word, ln):
            """カーソル下の語に出すヘルプ文(op 名: 補完と同じシグネチャ文 + その行のつまみの実単位)。
            op 名でなく、その行にエラーも無ければ None。"""
            import re
            parts = []
            if ln in self._errors:
                parts.append("\u2715 " + self._errors[ln])
            elif ln in self._runtime_errors:           # 構文エラーが無い行の実行時エラー(右側の文は切れることがある)
                parts.append("\u2715 " + self._runtime_errors[ln])
            if word and word in self._words and self._tip is not None:
                try:
                    parts.append(self._tip(word))
                except Exception:                      # noqa: BLE001 - ヘルプが作れなくても窓は壊さない
                    pass
                line = self.document().findBlockByNumber(ln - 1).text()
                rest = line[line.find(word) + len(word):] if word in line else ""
                nums = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", rest)
                try:
                    a = float(nums[0]) if len(nums) > 0 else 0.5
                    b = float(nums[1]) if len(nums) > 1 else 0.5
                    parts.append(tr("knobs on this line: %s") % stage_knob_text(
                        word, max(0.0, min(1.0, a)), max(0.0, min(1.0, b))))
                except Exception:                      # noqa: BLE001
                    pass
            return "\n\n".join(parts) if parts else None

        def _tooltip_event(self, ev, vp_pos):
            word, ln = self._word_at(vp_pos)
            if not word and ln not in self._errors and ln not in self._runtime_errors:
                return False                           # 余白: 欄全体の汎用ヒントに任せる
            text = self.hover_text(word, ln)
            if text:
                QtWidgets.QToolTip.showText(ev.globalPos(), text, self.viewport())
            else:
                QtWidgets.QToolTip.hideText()          # op 名でない語: 何も出さない
            ev.accept()
            return True

        def viewportEvent(self, ev):
            if ev.type() == QtCore.QEvent.ToolTip and self._tooltip_event(ev, ev.pos()):
                return True
            return super().viewportEvent(ev)

        def _ide_action(self, ev):
            """このキーが IDE 動作なら名前を返す(ウィンドウの同じキーより先に、ShortcutOverride でも使う)。"""
            k, m, K = ev.key(), ev.modifiers(), QtCore.Qt
            ctrl, shift = bool(m & K.ControlModifier), bool(m & K.ShiftModifier)
            if m & K.AltModifier or m & K.MetaModifier:
                return None
            if ctrl and k in (K.Key_Plus, K.Key_Equal):            # Ctrl++ / Ctrl+=(Shift の有無は問わない)
                return "zoom_in"
            if ctrl and not shift and k == K.Key_Minus:
                return "zoom_out"
            if ctrl and not shift:
                if k == K.Key_F:
                    return "find"
                if k == K.Key_H:
                    return "replace"
                if k == K.Key_Slash:
                    return "comment"
                if k in (K.Key_Return, K.Key_Enter) and self.on_run_selection is not None and self.textCursor().hasSelection():
                    return "run_selection"                           # 選びがある時の Ctrl+Return は「選んだ行だけ」
                # <<IDE-KEYS-2>>
            if not ctrl:
                if k == K.Key_F3:
                    return "prev" if shift else "next"
                if k == K.Key_Escape and not shift and self.find_bar.isVisible():
                    return "close_find"
                if k == K.Key_F1 and shift:
                    return "help"                                   # Shift+F1: カーソル下の op のヘルプ(F1 は変えない)
                # <<IDE-KEYS-3>>
            return None

        def event(self, ev):
            if ev.type() == QtCore.QEvent.ToolTip:     # 欄そのものに送られた ToolTip(座標は欄の座標)
                if self._tooltip_event(ev, self.viewport().mapFrom(self, ev.pos())):
                    return True
            if ev.type() == QtCore.QEvent.ShortcutOverride and self._ide_action(ev):
                ev.accept()                            # ウィンドウ側の同じキー(Ctrl+F / Ctrl+H …)より先に受ける
                return True
            return super().event(ev)

        def _ide_do(self, action):
            """IDE 動作を実行する。"""
            if action == "find":
                self.open_find(False)
            elif action == "replace":
                self.open_find(True)
            elif action in ("next", "prev"):
                if not self.find_bar.find_edit.text():
                    self.open_find(False)               # 検索語がまだ無い: 帯を開いて入力へ
                else:
                    self.find_bar.step(backward=(action == "prev"))
            elif action == "close_find":
                self.find_bar.close_bar()
            elif action == "comment":
                self.toggle_comment()
            elif action == "help":
                self.help_for_word()
            elif action == "zoom_in":
                self.zoom(1)
            elif action == "zoom_out":
                self.zoom(-1)
            elif action == "run_selection":
                self.on_run_selection()
            # <<IDE-DO-4>>

        def keyPressEvent(self, ev):
            comp = self._completer
            if comp.popup().isVisible() and ev.key() in (
                    QtCore.Qt.Key_Enter, QtCore.Qt.Key_Return, QtCore.Qt.Key_Escape,
                    QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab):
                ev.ignore(); return
            act = self._ide_action(ev)
            if act:
                comp.popup().hide()
                self._ide_do(act)
                ev.accept()
                return
            super().keyPressEvent(ev)
            if not self.legacy_completion:                   # Python のモード: 補完は PyEditAssist(二重に出さない)
                comp.popup().hide()
                return
            prefix = self._text_under_cursor()
            if len(prefix) >= 2 and (prefix[0].isalpha() or prefix[0] == "_"):
                if prefix != self._query:
                    self._fill_model(prefix)
                if self._model.rowCount() == 0:
                    comp.popup().hide(); return
                comp.popup().setCurrentIndex(comp.completionModel().index(0, 0))
                cr = self.cursorRect()
                cr.setWidth(comp.popup().sizeHintForColumn(0)
                            + comp.popup().verticalScrollBar().sizeHint().width())
                comp.complete(cr)
            else:
                comp.popup().hide()

    return ProgramEditor


def build_window(model=None, start_mode="pipeline"):
    """Construct (but do not exec) the main window. Returns (window, model).

    *start_mode* (2026-11-13, Python のモード): ``"pipeline"`` = 今までどおり(試験・ライブラリの既定)、
    ``"python"`` = Python のモードで開く、``"auto"`` = 設定に従う(既定は「前回のまま」、初回は Python。
    ``fullseye-studio`` の起動 = :func:`main` はこれ)。

    The window is a QMainWindow with a menu bar (all actions + keyboard
    shortcuts), a branded toolbar, a status bar (hover read-out + transient
    messages), and three titled panels: Operators, Pipeline/Knobs, and the
    Image/Perception/Inspector column."""
    from PySide6 import QtWidgets, QtGui, QtCore

    def _tbtn(icon_name, tip, *, accent=False, menu=None, w=30):
        """A compact **icon-only** tool button (no text label — the tooltip and
        accessibleName carry the meaning). ``menu`` attaches a popup so rarely-used
        actions live behind one small button instead of a row of wide ones."""
        tip = tr(tip)                                     # P-05: hints go through the i18n table like every label
        b = QtWidgets.QToolButton()
        # ★2026-11-12: the ONE maker of icon-only buttons. Square from the density table
        #   (studio_theme.DENSITY: 24 px / icon 16, main actions 28 px / icon 20); `w` is kept in the
        #   signature for callers but no longer sets the size. iconOnly=true lets the QSS give it padding:4px.
        _d = studio_theme.density()
        side = _d["main_btn"] if accent else _d["icon_btn"]
        _themed_icon(b, icon_name, "accent_ink" if accent else "text")
        b.setIconSize(QtCore.QSize(_d["main_icon"] if accent else _d["icon"], _d["main_icon"] if accent else _d["icon"]))
        b.setToolButtonStyle(QtCore.Qt.ToolButtonIconOnly)
        b.setToolTip(tip); b.setAccessibleName(tip)
        b.setCursor(QtCore.Qt.PointingHandCursor)
        b.setProperty("iconOnly", True)
        b.setFixedSize(side, side)
        if accent:
            b.setProperty("accent", True)
        if menu is not None:
            b.setMenu(menu)
            b.setPopupMode(QtWidgets.QToolButton.InstantPopup)
            b.setFixedSize(side + 8, side)                # room for the ▾ arrow
        return b

    _starts_on_demo = model is None            # a window we built ourselves starts on the synthetic demo scene
    model = model or PipelineModel(demo_image())
    KnobRow = _knob_row_class(QtWidgets, QtCore)     # spec-driven knob widgets (param_specs)

    class StudioWindow(QtWidgets.QMainWindow):
        """Main window that refuses to close on unsaved pipeline edits.

        ``close_guard`` is installed below; it returns False to veto the close."""
        close_guard = None
        quiesce = None     # 実行ワーカーの QThread を止めて待つ(閉じる前に必ず)
        _closing = False   # closeEvent が通った後は dock の可視変化を利用者操作として記録しない
        first_layout_pending = False   # 保存済みのレイアウトが無い初回: 最初に表示された後で画像欄:コード欄の比を整える
        apply_first_layout = None

        def showEvent(self, ev):
            super().showEvent(ev)
            if self.first_layout_pending and self.apply_first_layout is not None:
                self.first_layout_pending = False
                # 表示直後(寸法が確定してから)に 1 回だけ。保存済みレイアウトがある起動では立てない(P-01 を壊さない)
                QtCore.QTimer.singleShot(0, self.apply_first_layout)

        _close_guard_failures = 0
        #: ``() -> [(suffix, text), ...]``: what the user made that is not on disk (installed by build_window).
        rescue_unsaved = None

        def _ask_close_after_guard_failure(self, exc):
            """The unsaved-work check itself failed: ask in plain English (no translation table). True = close.

            聞く事もできなかった時は閉じない。2 回続けてどちらも失敗した時だけ閉じる(閉じられない窓にしない)。
            ★2026-11-15(PR #316 の独立レビュー 3 回目): その時は、閉じる前に作った物の写しを studio_crash.log の
            隣に書き、置き場をログに残す(聞かずに閉じる唯一の道で、黙って失わない)。"""
            try:
                answer = CLOSE_CONFIRM_HOOK(
                    self, "Quit Fullseye Studio",
                    "The check for unsaved work failed (%s: %s).\nClose without saving?"
                    % (type(exc).__name__, truncate(exc, 120)), False)
            except Exception as e2:                        # noqa: BLE001 -- 聞く事もできない
                _log_soft_failure("the fallback close confirmation failed too", e2)
                self._close_guard_failures += 1
                if self._close_guard_failures >= 2:
                    self._keep_a_copy_before_closing()
                    return True
                return False
            self._close_guard_failures = 0
            return answer == "discard"

        def _keep_a_copy_before_closing(self):
            """Write each unsaved piece (``rescue_unsaved``) next to ``studio_crash.log`` and log the paths.
            Returns the written paths. Never raises: a copy that cannot be written is logged, and the window
            still closes (a window that can never close is the worse failure)."""
            written = []
            try:
                pieces = list(self.rescue_unsaved() or []) if self.rescue_unsaved is not None else []
            except Exception as exc:                       # noqa: BLE001 -- 中身を読めなくても閉じる道は塞がない
                _log_soft_failure("could not read the unsaved work to keep a copy", exc)
                return written
            if not pieces:
                return written
            import datetime
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_%d" % os.getpid()
            folder = os.path.dirname(os.path.abspath(_crash_log_path()))
            for suffix, text in pieces:
                path = os.path.join(folder, "studio_unsaved_%s_%s" % (stamp, suffix))
                try:
                    _atomic_write_text(path, text)
                except Exception as exc:                   # noqa: BLE001
                    _log_soft_failure("could not keep a copy of the unsaved work in %s" % path, exc)
                    continue
                written.append(path)
            if written:
                _log_line("closed without asking (the close confirmation failed twice); "
                          "a copy of the unsaved work was kept: " + " | ".join(written))
            return written

        def closeEvent(self, ev):
            guard = self.close_guard
            if guard is not None:
                try:
                    ok = guard()
                except Exception as e:                     # noqa: BLE001 -- 確認が壊れても、聞かずに閉じない
                    # ★2026-11-15(PR #316 の独立レビュー): 従来は例外が Qt の仮想関数の外へ出て、確認を出さずに
                    # Python ごと落ちた(access violation)。閉じない側に倒し、表を通らない英語の文で聞き直す。
                    _log_soft_failure("the close confirmation failed", e)
                    ok = self._ask_close_after_guard_failure(e)
                if not ok:
                    ev.ignore()
                    return
            # ★2026-10-21: 走っている/終わりかけの実行ワーカーを静止させてから閉じる。QThread が
            # 走ったまま親ごと破棄されると Qt は abort し、CI では「全件合格のあと exit 134」になる。
            q = self.quiesce
            if q is not None:
                try:
                    stopped = q()
                except Exception as e:
                    _log_soft_failure("could not stop run workers before close", e)
                    ev.ignore()
                    return
                if stopped is False:
                    # A running QThread must outlive neither its window nor its Python
                    # wrapper.  Keep the window alive until the non-interruptible stage
                    # returns; accepting this close would turn a bounded wait into Qt's
                    # process-aborting "Destroyed while thread is still running".
                    ev.ignore()
                    return
            # ★2026-11-12(P-01): 窓を閉じると Qt が dock を全部 hide し visibilityChanged(False) を撃つ。
            #   それを「利用者が閉じた」と記録していたので、**何も触らず終了→再起動**でパネルが消えた。
            #   以後の visibilityChanged は利用者の操作ではないので記録しない。
            self._closing = True
            try:                              # remember window position + panel layout
                if studio_panels.persist_enabled():
                    studio_panels.save_layout(self, _settings())
            except Exception as e:
                _log_soft_failure("could not save window geometry/layout", e)
            ev.accept()

        # -- drag-and-drop: drop an image or a pipeline .json onto the window to load it --
        drop_handler = None

        def dragEnterEvent(self, ev):
            md = ev.mimeData()
            if self.drop_handler is not None and md.hasUrls() \
                    and any(u.isLocalFile() for u in md.urls()):
                ev.acceptProposedAction()
            else:
                ev.ignore()

        def dropEvent(self, ev):
            md = ev.mimeData()
            paths = ([u.toLocalFile() for u in md.urls() if u.isLocalFile()]
                     if md.hasUrls() else [])
            if self.drop_handler is not None and paths:
                self.drop_handler(paths)
                ev.acceptProposedAction()
            else:
                ev.ignore()

    win = StudioWindow()
    win.setWindowTitle("Fullseye Studio")
    win.setAcceptDrops(True)
    win.resize(1320, 860)
    win.setMinimumSize(900, 560)      # every dock strip + a usable graphics view still fit
    try:                                   # colour scheme + density from the settings (bad value -> default)
        _ts = _settings()
        studio_theme.set_current(str(_ts.value("ui/theme", studio_theme.DEFAULT_THEME)),
                                 str(_ts.value("ui/density", studio_theme.DEFAULT_DENSITY)))
    except Exception as _e:                # noqa: BLE001 - a broken store must not stop the window
        _log_soft_failure("could not read the colour scheme setting", _e)
        studio_theme.set_current(studio_theme.DEFAULT_THEME, studio_theme.DEFAULT_DENSITY)
    win.setStyleSheet(studio_theme.build_qss(lang=_UI_LANG["code"], text_px=win.fontMetrics().height()))
    if os.path.exists(_ICON_PATH):
        win.setWindowIcon(QtGui.QIcon(_ICON_PATH))

    # ---- actions (keyboard-first; wired to the closures at the end) ---------- #
    def _act(text, shortcut=None, tip=None):
        text = tr(text)
        tip = tr(tip) if tip else tip                     # P-05: one i18n path for label and hint
        a = QtGui.QAction(text, win)
        if shortcut:
            a.setShortcut(QtGui.QKeySequence(shortcut))
        if tip:
            a.setToolTip(tip); a.setStatusTip(tip)
        return a

    act_open_img = _act("Open image…", "Ctrl+O", "Load an image file as the base frame")
    act_demo = _act("Synthetic demo", None, "Load the built-in synthetic demo scene")
    act_save_res = _act("Save result…", "Ctrl+S",
                        "Save the pipeline OUTPUT (the raw array, not the LUT/overlay view) as a PNG")
    act_save_view = _act("Save view as shown…", None,
                         "Save the graphics window exactly as displayed (LUT / overlay applied)")
    act_copy_res = _act("Copy result image", None,
                        "Copy the pipeline output image (not the LUT/overlay view) to the clipboard")
    act_open_pipe = _act("Open pipeline…", "Ctrl+Shift+O", "Load a pipeline from JSON")
    act_save_pipe = _act("Save pipeline…", "Ctrl+Shift+S", "Save the pipeline to JSON")
    act_export = _act("Export…", "Ctrl+E", "Export as an --ops string and Python code")
    # 見ている結果からコードへ(2026-10-03): 右クリック・メニュー・キーのどこからでも同じ動作
    act_code_to_editor = _act("Pipeline as code → editor", "Ctrl+Shift+E",
                              "Put this pipeline into the Python Editor as a runnable script (reads the open image)")
    act_result_to_ledger = _act("Send this result to a ledger op…", None,
                                "Open the ledger-op window with the shown result as its image input")
    act_quit = _act("Quit", "Ctrl+Q", "Close Fullseye Studio")
    act_remove = _act("Remove stage", "Del", "Remove the selected pipeline stage")
    act_up = _act("Move stage up", "Ctrl+Up", "Move the selected stage earlier")
    act_down = _act("Move stage down", "Ctrl+Down", "Move the selected stage later")
    act_clear = _act("Clear pipeline", "Ctrl+Shift+Backspace", "Remove all stages")
    act_dup = _act("Duplicate stage", "Ctrl+D", "Insert a copy of the selected stage after it")
    act_bypass = _act("Bypass stage (on/off)", "Ctrl+B",
                      "Switch the selected stage off for now: it passes its input through unchanged "
                      "(not a removal; press again to switch it on)")
    act_top = _act("Move stage to top", "Ctrl+Shift+Up", "Move the selected stage to the front")
    act_bottom = _act("Move stage to bottom", "Ctrl+Shift+Down", "Move the selected stage to the end")
    act_focus_search = _act("Focus operator search", "Ctrl+F", "Jump to the operator search box")
    act_undo = _act("Undo", "Ctrl+Z", "Undo the last edit: the Program text when the Program has the focus, "
                    "otherwise the stage list")
    act_redo = _act("Redo", "Ctrl+Shift+Z", "Redo what was undone (Ctrl+Y or Ctrl+Shift+Z): the Program text when "
                    "the Program has the focus, otherwise the stage list")
    act_undo.setEnabled(False); act_redo.setEnabled(False)
    act_pin = _act("Pin as A", "Ctrl+Shift+A",
                   "Freeze the current pipeline and its result as A, then compare it with what you change next "
                   "(the A / B panel shows both)")
    act_zin = _act("Zoom in", "Ctrl+=", "Zoom the image in")
    act_zout = _act("Zoom out", "Ctrl+-", "Zoom the image out")
    act_fit = _act("Fit to window", "Ctrl+0", "Fit the image to the view")
    act_11 = _act("Actual size (1:1)", "Ctrl+Alt+1", "Reset zoom to 1:1")
    act_3d = _act("3D surface", "Ctrl+Alt+3", "Open a rotatable 3-D surface of the result")
    act_reset = _act("Reset to start", "Home", "Show the raw image (before stage 1). Also Shift+F5 from any panel")
    act_step = _act("Step forward", "Ctrl+Right", "Advance one pipeline stage. Also F6 from any panel")
    act_runall = _act("Run all", "Ctrl+Return", "Show the final pipeline result. Also F5 or Ctrl+R from any panel")
    act_run_sel = _act("Run selected lines", "Ctrl+Alt+Return",
                       "Run only the stages of the Program lines you selected (the stages before them come from the cache; "
                       "Ctrl+Return in the Program with a selection does the same)")
    act_roundtrip = _act("Verify exported Python…", "Ctrl+Shift+R",
                         "Run exported Python in an isolated interpreter and compare every stage with the GUI")
    act_batch = _act("Apply to folder…", None,
                     "Freeze the current pipeline and input settings, then apply them to every image in a folder, one by one")
    act_holdout = _act("Validate on holdout…", "Ctrl+H",
                       "Run the current pipeline over a folder of validation images and report results")
    act_palette = _act("Command palette…", "Ctrl+P", "Run any operator or action by name")
    act_featins = _act("Feature inspection…", "Ctrl+F5",
                       "Per-region / per-cluster feature table with two-way highlight "
                       "(rows ↔ image / 3-D view)")
    act_viewer3d = _act("3D viewer…", "Ctrl+Alt+4",
                        "Open the interactive 3-D viewer (point cloud / mesh file, "
                        "orbit / zoom / pan)")
    # ★2026-11-13(初回起動の点検): F1 は「選んでいる op のヘルプ」(HDevelop と同じ)。一覧はヘルプの奥にあって、
    # 実際に走らせた入出力の図のある op のヘルプに自力で気づけなかった。ショートカットの一覧は Ctrl+F1 へ。
    act_shortcuts = _act("Keyboard shortcuts", "Ctrl+F1", "Show all keyboard shortcuts")
    act_selected_help = _act("Help for the selected operator", "F1",
                             "Open the help of the operator selected in the list, or of the selected stage "
                             "(with nothing selected: all keyboard shortcuts)")
    act_op_help = _act("Operator reference…", "Shift+F1", "Browse every operator with its sorts + HALCON alias")
    act_samples = _act("Samples & code…", None, "Load a sample pipeline and see its code")
    act_about = _act("About Fullseye Studio", None, "About this application")
    # 「?」(AI に聞く、2026-11-30)。中身は下の「AI に聞く」の節(open_ask)。既定のキーは付けない: 新しい既定のキーは、
    # 利用者が前の版で同じキーに割り当てていた命令を、設定の読み込みの時に落とす(studio_keymap._read は、当たった
    # 上書きの側を捨てる)。入口は Help・上の帯の「?」・右クリック・コマンドパレット。キーは利用者が割り当てられる。
    act_ask = _act("Ask an AI…", None,
                   "Hand a question about a task, an operator, an error or the Program to your own AI assistant "
                   "(Studio itself sends nothing)")
    # English is the source text; Japanese comes from studio_assets/i18n.json (the Japanese names of the
    # modes/panels are studio_layout's own labels -- a test keeps the two in step).  P-05, 2026-11-12.
    work_mode_actions = {}
    for _number, (_mode_id, _mode) in enumerate(studio_layout.MODES.items(), 1):
        _action = _act(WORK_MODE_EN[_mode_id], "Ctrl+%d" % _number, WORK_MODE_TIP_EN[_mode_id])
        _action.setCheckable(True)
        work_mode_actions[_mode_id] = _action
    act_focus_image = _act("Image focus", "F11",
                           "Hide every panel and show only the image, keeping your work. Esc brings the panels back")
    act_focus_image.setCheckable(True)
    act_find_panel = _act("Find panel…", "Ctrl+Shift+P", "Type a panel name to bring a hidden panel back")
    act_leave_focus = _act("Leave image focus", "Esc", "Return to the previous panel layout")

    # Menu bar — standard IDE semantics, one home per concern (simple + multifunctional):
    # File = document I/O, Edit = pipeline-stage edits, View = display, Run = execution,
    # Window = panels/graphics/layout (submenus, not a flat wall), Tools = cross-cutting,
    # Help = reference. Display/screen concerns live under View, never File.
    mb = win.menuBar()
    # Retain every QMenu on the window: a menu returned by addMenu() that keeps no
    # Python owner is shiboken-collected (its C++ object is deleted), which empties
    # the menu. win._menus is the single owner for all top-level menus + submenus.
    win._menus = {}

    def _menu(parent, title, key):
        # Explicit-parent QMenu + a retained reference. The bare addMenu(str)
        # overload can have its returned QMenu's C++ object collected by shiboken
        # (which silently empties the menu); constructing with a parent hands Qt
        # ownership so the submenu survives. Used for every menu and submenu.
        mm = QtWidgets.QMenu(title, parent)
        parent.addMenu(mm)
        win._menus[key] = mm
        return mm

    # 第 2 便: プロジェクト = フォルダ。入口は File メニュー・パレット・パネル一覧・「パネルを探す」・キー・パネルへのフォルダのドロップ
    act_project_open = _act("Open folder…", None, "Choose a folder: it becomes the project and its files are listed in the Project panel")
    act_project_new = _act("New project…", None, "Create a project folder with the standard sub-folders: images, pipelines, programs, params, results")
    act_project_panel = _act("Project", "Ctrl+Shift+J", "Show the Project panel: the project folder as a tree of files")
    # D87 (2026-11-15, integration of [束]): the parameter bundles side by side (studio_params_qt), from the Window menu
    # and the palette. It opens empty or with the files it had open before.
    act_params_window = _act("Parameters…", None, "Open the parameter window: several parameter files side by side, "
                             "the rows that differ marked, edited and saved")
    m = _menu(mb, "&File", "file")
    act_viewer = _act("Image Viewer…", "Ctrl+Shift+I",    # ★O は Open pipeline と重なり、どちらも発火しなかった
                      "Open images (or drop images / a folder) to look at them: zoom, pixel values, histogram")
    m.addAction(act_open_img); m.addAction(act_viewer); m.addAction(act_demo)          # image in
    m.addSeparator()
    m.addAction(act_open_pipe); m.addAction(act_save_pipe); m.addAction(act_export)  # pipeline docs
    win._recent_menu = _menu(m, "Open Recent", "recent")     # populated by _rebuild_recent_menu()
    m.addAction(act_project_open); m.addAction(act_project_new)
    win._recent_folders_menu = _menu(m, "Recent folders", "recent_folders")
    m.addSeparator()
    m.addAction(act_samples)                                  # sample pipelines + code gallery
    sample_img_menu = _menu(m, "Sample images", "sample_images")   # collected license-clean images
    try:
        import sample_images as _si
        for _nm in sample_menu_order(_si.names()):         # M2: 起動時の画像を先頭に
            _a = QtGui.QAction(_nm, win)
            _a.triggered.connect(lambda _=False, nm=_nm: win._load_sample_image(nm))
            sample_img_menu.addAction(_a)
    except Exception:
        pass
    act_visual_demo = QtGui.QAction("dev_* visualization demo", win)   # sample that USES dev_* ops
    act_visual_demo.triggered.connect(lambda: win._load_visual_demo())
    m.addAction(act_visual_demo); win._act_visual_demo = act_visual_demo
    act_2d_examples = QtGui.QAction("2-D Examples…", win)   # 2D 幾何op 事例ギャラリー
    act_2d_examples.setToolTip("Browse the 2-D geometric-vision worked examples "
                               "(morph / shape descriptors / drawing), run and copy their code")
    m.addAction(act_2d_examples); win._act_2d_examples = act_2d_examples
    act_3d_examples = QtGui.QAction("3-D Examples…", win)   # ops3d 事例ギャラリー(実データ)
    act_3d_examples.setToolTip("Browse the 3-D vision worked examples "
                               "(real Itokawa / skeleton-CT / synthetic) and copy their code")
    m.addAction(act_3d_examples); win._act_3d_examples = act_3d_examples
    act_3d_ops = QtGui.QAction("3-D Operators…", win)   # ops3d リファレンス(help ページ閲覧)
    act_3d_ops.setToolTip("Browse all 3-D operators (point-cloud / mesh / volume) with their "
                          "generated help pages and type-compatible neighbours")
    m.addAction(act_3d_ops); win._act_3d_ops = act_3d_ops
    act_pyedit = QtGui.QAction("Python Editor…", win)   # Qt Creator 風の編集+実行環境
    act_pyedit.setToolTip("Edit and run Python scripts against the repo — open any worked "
                          "example as editable code, F5 to run in a subprocess")
    m.addAction(act_pyedit); win._act_pyedit = act_pyedit
    m.addSeparator()
    m.addAction(act_save_res); m.addAction(act_save_view); m.addAction(act_copy_res)   # result out
    m.addSeparator(); m.addAction(act_quit)
    m = _menu(mb, "&Edit", "edit")
    m.addAction(act_undo); m.addAction(act_redo)
    m.addSeparator()
    m.addAction(act_pin)
    m.addSeparator()
    m.addAction(act_remove); m.addAction(act_dup); m.addAction(act_bypass)
    m.addAction(act_up); m.addAction(act_down)
    m.addAction(act_top); m.addAction(act_bottom)
    m.addSeparator(); m.addAction(act_clear)
    m.addSeparator(); m.addAction(act_focus_search)          # Ctrl+F reachable from the menu too
    menu_view = _menu(mb, "&View", "view")
    menu_view.addAction(act_zin); menu_view.addAction(act_zout)
    menu_view.addSeparator(); menu_view.addAction(act_fit); menu_view.addAction(act_11)
    menu_view.addSeparator()          # Display mode submenu + 3D surface appended once the display combo exists
    m = _menu(mb, "&Run", "run")
    m.addAction(act_reset); m.addAction(act_step)
    m.addSeparator(); m.addAction(act_runall); m.addAction(act_run_sel)
    m.addAction(act_batch)
    m.addAction(act_roundtrip)
    m.addSeparator(); m.addAction(act_holdout)
    menu_windows = _menu(mb, "&Window", "window")   # panels / graphics / layout submenus (filled after docks)
    menu_tools = _menu(mb, "&Tools", "tools")
    menu_tools.addAction(act_palette)                         # cross-cutting command launcher (was under Run)
    menu_tools.addAction(act_featins)                         # HDevelop-style feature inspection (2D+3D)
    menu_tools.addSeparator()
    act_system_settings = QtGui.QAction("System settings…", win)   # HALCON set_system-style config
    act_system_settings.setShortcut("Ctrl+,")                      # standard preferences shortcut
    act_system_settings.triggered.connect(lambda: win._open_system_settings())
    menu_tools.addAction(act_system_settings)
    win._act_system_settings = act_system_settings
    menu_tools.addSeparator()
    act_physical_ai = QtGui.QAction("Physical AI: evis RL walk (Fullseye perception)…", win)
    act_physical_ai.setToolTip("Play the GPU-learned evis walk as Fullseye perceives it "
                               "(RGB · depth · DVS events)")
    act_physical_ai.triggered.connect(lambda: win._open_physical_ai_viewer())
    act_eye_brain = QtGui.QAction("Compound eye → brain (connectome wave)…", win)
    act_eye_brain.setToolTip("Stimulate the eye column under the mouse and watch the response travel the wiring "
                             "(MaleCNS right eye + hubs; synthetic surrogate without the cache)")
    act_eye_brain.triggered.connect(lambda: win._open_eye_brain_panel())
    win._act_eye_brain = act_eye_brain
    menu_tools.addAction(act_physical_ai)
    act_video_cube = QtGui.QAction("Video cube (space × time volume)…", win)
    act_video_cube.setToolTip("See a clip or a z-stack as a cube: drag to orbit, slide the cut plane, click the slit scan to jump to "
                              "that frame (Video Summagator, CHI 2012, re-implemented with numpy)")
    act_video_cube.triggered.connect(lambda: win._open_video_cube_panel())
    win._act_video_cube = act_video_cube
    menu_tools.addAction(act_eye_brain)                        # compound eye → connectome wave (2026-09-20)
    menu_tools.addAction(act_video_cube)                       # space × time cube (2026-09-21)
    act_ledger_run = _act("Run a ledger op…", "Ctrl+Shift+L",
                          "Pick any of the typed-ledger ops, fill its arguments in typed fields, run it on a "
                          "synthetic sample or the current image, and copy the one-line Python that does the same")
    menu_tools.addAction(act_ledger_run)                       # 台帳 op を押して試す (2026-10-03)
    win._act_ledger_run = act_ledger_run
    _palette_extra = {"ledger_run": act_ledger_run}     # win._actions は後で作る → そこへ足す
    win._act_physical_ai = act_physical_ai
    menu_tools.addSeparator()
    lang_menu = _menu(menu_tools, "Language / 言語 / 语言", "language")  # UI/help language = a preference, not Help
    m = _menu(mb, "&Help", "help")
    m.addAction(act_op_help); m.addAction(act_samples); m.addSeparator()
    act_guide = _act("Quick guide (en/ja/zh)", "Shift+F2", "A short guide in the selected language")
    m.addAction(act_guide)
    act_first_steps = _act("First steps", None, "Show the three first steps over the image again")
    m.addAction(act_first_steps)
    act_formats = _act("Files you can open (drag & drop)…", "",
                       "Every file type Studio opens by drag and drop: what opens it, ASCII / binary, needed packages")
    m.addAction(act_formats)
    m.addSeparator()
    act_feedback = QtGui.QAction("Feedback / Report an issue…", win)
    act_feedback.setToolTip("Open the GitHub issue tracker — bug reports, operator "
                            "requests and accuracy/honesty reports all have templates")
    _FEEDBACK_URL = "https://github.com/furuse-kazufumi/fullseye/issues"
    act_feedback.triggered.connect(
        lambda _=False: QtGui.QDesktopServices.openUrl(QtCore.QUrl(_FEEDBACK_URL)))
    win._act_feedback = act_feedback; win._feedback_url = _FEEDBACK_URL
    m.addAction(act_ask); m.addAction(act_feedback); m.addSeparator()
    m.addAction(act_selected_help)
    m.addAction(act_shortcuts); m.addSeparator(); m.addAction(act_about)

    # ---- branded toolbar (icon-only; tooltips carry the meaning) ------------- #
    tb = QtWidgets.QToolBar(); tb.setMovable(False); tb.setFloatable(False)
    tb.setObjectName("main_tools")      # ★無名だと QMainWindow.saveState() が警告し、配置の保存・復元から漏れる
    tb.setToolButtonStyle(QtCore.Qt.ToolButtonIconOnly)
    tb.setIconSize(QtCore.QSize(18, 18))
    win.addToolBar(tb)
    # icon + name; while something runs the same frame is the progress read-out (studio_panels, 2026-11-13)
    win._brand = studio_panels.make_brand_status(
        win, "Fullseye Studio", QtGui.QIcon(_ICON_PATH) if os.path.exists(_ICON_PATH) else None,
        _log_soft_failure, tr, reduce=lambda: studio_panels.reduce_motion(_settings()))
    tb.addWidget(win._brand)
    spacer = QtWidgets.QWidget()
    spacer.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
    tb.addWidget(spacer)
    # Primary actions get a themed icon so the icon-only toolbar reads at a glance;
    # tooltips (already set on each action) name them.
    for _a, _ic in ((act_demo, "demo"), (act_open_img, "open"), (act_runall, "playplay"),
                    (act_batch, "apply"), (act_export, "export"), (act_pin, "eye")):
        _themed_icon(_a, _ic)
        tb.addAction(_a)
    # (2026-11-15, integration) D01 / P04: the top band's buttons are pictures; words only on Run and Examples.
    # The first-run branch's word "Python" beside the export picture is in its tooltip ("... and Python").

    # Central document area = an MDI workspace of graphics windows (HDevelop-style:
    # multiple image/result windows the user can open, tile, cascade and float).
    mdi = QtWidgets.QMdiArea()
    mdi.setViewMode(QtWidgets.QMdiArea.SubWindowView)
    mdi.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
    mdi.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
    win.setCentralWidget(mdi)
    win.setDockOptions(QtWidgets.QMainWindow.AllowNestedDocks
                       | QtWidgets.QMainWindow.AllowTabbedDocks
                       | QtWidgets.QMainWindow.AnimatedDocks
                       | QtWidgets.QMainWindow.GroupedDragging)   # finer/free re-dock targets
    win.setDockNestingEnabled(True)                              # split any area freely
    for _area in (QtCore.Qt.TopDockWidgetArea, QtCore.Qt.BottomDockWidgetArea,
                  QtCore.Qt.LeftDockWidgetArea, QtCore.Qt.RightDockWidgetArea):
        win.setTabPosition(_area, QtWidgets.QTabWidget.North)
    win.setTabPosition(QtCore.Qt.AllDockWidgetAreas, QtWidgets.QTabWidget.North)
    win._mdi = mdi
    win._graphics_windows = []

    status = win.statusBar()
    readout = QtWidgets.QLabel("hover over the image for pixel coordinates + value")
    readout.setProperty("hint", True)
    status.addWidget(readout)
    win._img_info = QtWidgets.QLabel("")                 # always-visible shape/dtype/range
    win._img_info.setProperty("hint", True)
    win._img_info.setToolTip("current result: shape · dtype · value range")
    status.addPermanentWidget(win._img_info)

    run_box = QtWidgets.QWidget()
    run_lay = QtWidgets.QHBoxLayout(run_box); run_lay.setContentsMargins(6, 0, 0, 0)
    run_attr = QtWidgets.QLabel("")
    run_status = QtWidgets.QLabel("")
    run_progress = QtWidgets.QProgressBar(); run_progress.setTextVisible(False); run_progress.setFixedWidth(90)
    run_stop = QtWidgets.QPushButton(tr("Request stop"))
    run_banner = QtWidgets.QLabel("")
    run_show = QtWidgets.QPushButton(tr("Show that result"))
    run_current = QtWidgets.QPushButton(tr("Run with current settings"))
    run_stop.setToolTip(tr("Ask the running pipeline to stop. A stage that is already running cannot be interrupted, "
                           "so it stops after that stage"))
    run_show.setToolTip(tr("Show the result that finished with the settings from before your latest change"))
    run_current.setToolTip(tr("Run again with the settings as they are now"))
    for widget in (run_attr, run_status, run_progress, run_stop, run_banner, run_show, run_current):
        run_lay.addWidget(widget)
    run_progress.hide(); run_stop.hide(); run_banner.hide(); run_show.hide(); run_current.hide()
    # ★2026-11-13(初回起動の点検): 伸びる幅を run_box に渡すと、一時的な文(flash)を描く欄が幅 0 になり、
    # 「入れられない理由」などの文が画面に一度も出なかった。空いた幅は文と画素の読み取りの欄へ。
    status.addPermanentWidget(run_box, 0)
    win._run_ui = {"box": run_box, "attribution": run_attr, "status": run_status,
                   "progress": run_progress, "stop": run_stop, "banner": run_banner,
                   "show_result": run_show, "run_current": run_current}

    def flash(msg):
        # ★2026-11-13(初回起動の点検 M9): 表に行がある文は UI の言語で(書式つきの文は呼ぶ所で tr() を通す)
        status.showMessage(tr(msg), 6000)

    # -- left: operator browser + samples ------------------------------------ #
    left = QtWidgets.QWidget(); lv = QtWidgets.QVBoxLayout(left); lv.setSpacing(6)
    lv.setContentsMargins(6, 6, 6, 6)
    samples = QtWidgets.QComboBox(); samples.addItem(tr("— load a sample —"))
    # size to ~10 chars, not the widest recipe name, so the compact panel can be narrow
    samples.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    samples.setMinimumContentsLength(10)
    for nm in recipes.names():
        samples.addItem(nm)
    samples.setToolTip("Pick a ready-made sample — it loads into the pipeline and its code appears "
                       "in the Program panel")
    b_browse_samples = _tbtn("grid", "Browse the sample gallery — preview each sample's code before loading it")
    s_hint = QtWidgets.QLabel("pick one → loads into the pipeline + Program panel")
    s_hint.setProperty("muted", True); s_hint.setWordWrap(True)
    s_hint.setVisible(False)       # ★2026-11-12: 1 行ぶん op の一覧に譲る(同じ文は選択欄のツールチップと「最初の 3 手」にある)
    slay = QtWidgets.QVBoxLayout()
    srow = QtWidgets.QHBoxLayout(); srow.addWidget(samples, 1); srow.addWidget(b_browse_samples)
    slay.addLayout(srow); slay.addWidget(s_hint)
    lv.addWidget(_group(QtWidgets, "SAMPLE PIPELINES", slay))

    all_ops = api.list_ops(include_algo=True)   # + the opt-in general-algorithm tier (read-only)
    cat = QtWidgets.QComboBox(); cat.addItem(tr("all categories"))
    cat.addItems(sorted({r["category"] for r in all_ops}))
    cat.setToolTip("Filter operators by category")
    cat.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    cat.setMinimumContentsLength(10)                       # narrow: don't size to the widest category
    search = QtWidgets.QLineEdit(); search.setPlaceholderText("search / autocomplete operators…")
    search.setClearButtonEnabled(True)
    search.setToolTip("Filter by op name, HALCON alias or category")
    # 018: narrow the browser to the operators that take the previous stage's output (the
    # chain rule the runtime enforces). Hide only — never convert — and one click turns it off.
    ops_fit_only = QtWidgets.QCheckBox("Only operators that take the previous stage's output")
    ops_fit_only.setChecked(True)
    ops_fit_only.setToolTip("On: operators whose input type does not match the output of the stage "
                            "before the insertion point are hidden (they would be refused before "
                            "running). Nothing is converted. Off: list every operator.")
    ops_fit_note = QtWidgets.QLabel("")
    ops_fit_note.setProperty("muted", True); ops_fit_note.setWordWrap(True)
    ops_fit_note.setVisible(False)          # ★2026-11-12: 一覧に譲る(文はチェックボックスのツールチップに出す)
    ops_fit_state = {}                  # last (switch, upstream sort) the list was filled for
    op_list = QtWidgets.QListWidget()
    op_list.setToolTip("Double-click an operator to insert it into the pipeline")
    # 一覧の行を詰める。Windows 11 の Qt の様式(QWindows11Style)は一覧の行に上下 14 px を足すので、
    # padding を 0 にしても行は 30 px のまま(文字は 16 px)。高さを「文字の高さ + 4 px」で指定する
    # (実測: 同じ窓で見える行が 14 → 21)。検索結果の行は setSizeHint で自分の高さを持つので変わらない。
    op_list.setStyleSheet("QListWidget::item { padding: 0px 6px; height: %dpx; }"
                          % (op_list.fontMetrics().height() + _OP_ROW_PAD))
    op_list.setMinimumHeight(60)
    op_hint = QtWidgets.QLabel("set a, b · Insert into pipeline or Run once · double-click = insert")
    op_hint.setWordWrap(True)                             # wrap: a long hint must not force a wide panel
    op_hint.setProperty("muted", True)
    class _AutoHeight(QtCore.QObject):
        """折り返すラベルの最小の高さを、いまの幅で必要な高さに合わせる(幅や文が変わると行数が変わり、
        欄が最初の高さのままだと下の行が切れていた: 「impl: …」の 2 行目)。"""
        def __init__(self, label, floor=0):
            super().__init__(label)
            self._label, self._floor, self._busy = label, int(floor), False
            label.installEventFilter(self)

        def refresh(self):
            lab = self._label
            if self._busy or lab.width() <= 1:
                return
            self._busy = True
            try:
                need = max(self._floor, lab.heightForWidth(lab.width()))
                if lab.minimumHeight() != need:
                    lab.setMinimumHeight(need)
            finally:
                self._busy = False

        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.Resize:
                self.refresh()
            return False

    op_param = QtWidgets.QLabel("select an operator to see its signature")
    op_param.setProperty("hint", True); op_param.setWordWrap(True)
    op_param.setToolTip("The selected operator's input→output sorts, HALCON alias and what each knob does")
    op_param.setMinimumHeight(56)      # ★2026-11-12: 92 → 56(実装の式は欄から外し、op の一覧に行を譲る。長い署名は高さが伸びる)
    op_param_fit = _AutoHeight(op_param, 56)
    # HDevelop-style operator entry: pick an op, set its two args, then Insert into
    # the pipeline OR Run once (single-shot) and see the result in a graphics window.
    op_a_spin = QtWidgets.QDoubleSpinBox(); op_a_spin.setRange(0.0, 1.0)
    op_a_spin.setSingleStep(0.05); op_a_spin.setDecimals(2); op_a_spin.setValue(0.5)
    op_b_spin = QtWidgets.QDoubleSpinBox(); op_b_spin.setRange(0.0, 1.0)
    op_b_spin.setSingleStep(0.05); op_b_spin.setDecimals(2); op_b_spin.setValue(0.5)
    op_a_spin.setToolTip("Argument a (0..1) used by Insert and Run once — its meaning is shown above")
    op_b_spin.setToolTip("Argument b (0..1) used by Insert and Run once")
    b_insert = _tbtn("plus", "Insert operator into the pipeline with a, b (Enter / double-click)", accent=True)
    b_insert.setEnabled(True)               # P-10: a disabled + gave no feedback; the click now says what to do
    b_run_once = _tbtn("playone", "Run once on the loaded image — pipeline NOT changed "
                       "(HDevelop single-step execution)")
    b_run_once.setEnabled(False)
    b_help = _tbtn("help", "Operator help (image-processing details)")
    b_help.setEnabled(False)
    olay = QtWidgets.QVBoxLayout()
    olay.setSpacing(3)                       # ★2026-11-12: 1280x673 で op の一覧が 2 行しか見えなかった。間隔・並びを詰めて一覧に譲る
    _csrow = QtWidgets.QHBoxLayout(); _csrow.setSpacing(4)
    _csrow.addWidget(cat, 0); _csrow.addWidget(search, 1)      # カテゴリと検索は 1 行に
    olay.addLayout(_csrow)
    olay.addWidget(ops_fit_only); olay.addWidget(ops_fit_note)
    olay.addWidget(op_list, 1)
    olay.addWidget(op_param)
    argrow = QtWidgets.QGridLayout()            # a と b は 2 行(1 行に並べると 2×(ラベル+欄+typed 欄)で右パネルの下限が決まっていた)
    lbl_a = QtWidgets.QLabel("a"); lbl_b = QtWidgets.QLabel("b")
    lbl_a.setToolTip("Argument a — the label shows its role for the selected operator")
    lbl_b.setToolTip("Argument b — the label shows its role for the selected operator")
    lbl_a.setMinimumWidth(96); lbl_b.setMinimumWidth(96)     # room for the role name
    lbl_a.setMaximumWidth(150); lbl_b.setMaximumWidth(150)   # ★長い役割名が右パネルを広げない(切れた分はツールチップに全文)
    # Spec-driven typed widgets (σ in px / iterations / kernel choice / on-off) sit
    # next to the raw 0..1 spins: the raw spin is what Insert / Run once pass to the
    # op, the typed widget shows the same value in the op's own units (param_specs).
    op_row_a = KnobRow("a", win, raw=op_a_spin, slider=False)
    op_row_b = KnobRow("b", win, raw=op_b_spin, slider=False)
    # The browser shows lbl_a / lbl_b, so these rows' own name labels are never placed: without a parent they
    # outlived every closed window as top-level widgets (2 per window, 2026-11-23). They go with their row.
    for _krow in (op_row_a, op_row_b):
        _krow.destroyed.connect(_krow.label.deleteLater)
    argrow.addWidget(lbl_a, 0, 0); argrow.addWidget(op_a_spin, 0, 1); argrow.addWidget(op_row_a.typed, 0, 2)
    argrow.addWidget(lbl_b, 1, 0); argrow.addWidget(op_b_spin, 1, 1); argrow.addWidget(op_row_b.typed, 1, 2)
    argrow.setColumnStretch(1, 1)
    olay.addLayout(argrow)
    oprow = QtWidgets.QHBoxLayout()
    oprow.addWidget(b_insert); oprow.addWidget(b_run_once); oprow.addWidget(b_help); oprow.addStretch(1)
    olay.addLayout(oprow); olay.addWidget(op_hint)
    op_hint.setVisible(False)               # 同じ案内は 3 つのボタンのツールチップと「最初の 3 手」にある(1 行を一覧に譲る)
    lv.addWidget(_group(QtWidgets, "OPERATORS", olay), 1)

    search_state = {"rows": {g: [] for g in ("applicable", "needs_preprocessing", "other")},
                    "chips": [], "groups": {}, "generation": 0, "clearing": False}

    def _clear_op_list_and_search_state():
        """Clear with refits paused, then discard wrappers / 再調整を止めて消し、旧 wrapper を破棄する。"""
        search_state["clearing"] = True
        try:
            op_list.clear()
        finally:
            search_state["generation"] += 1
            search_state["chips"] = []
            search_state["groups"] = {}
            search_state["rows"] = {
                group: [] for group in ("staples", "applicable", "needs_preprocessing", "other")
            }
            search_state["clearing"] = False

    def _search_current_value():
        try:
            i = stage_list.currentRow()
        except NameError:
            i = -1
        if 0 <= i < len(model.stages):
            try:
                return model.result_upto(i)
            except Exception:
                return None
        return model.image

    def _add_search_row(group, row):
        needs_pre = group == "needs_preprocessing" or row.get("group") == "needs_preprocessing"
        # ★2026-11-12: 行は op 名を先頭に(説明が長いと名前が右へ切れていた、P-09)。前処理は「先に: a → この op」と
        # 別の行に書く(従来は「出力: region → otsu」と出力の後ろに繋がり、順序が逆に読めた)。
        label_ = plain_summary((row.get("label") or "").strip())       # L3: ``x`` を生のまま出さない
        if len(label_) > 64:
            label_ = label_[:63] + "…"
        text_ = row["name"] + ("  —  " + label_ if label_ and label_ != row["name"] else "")
        text_ += "\n" + tr("in: %s → out: %s") % (row.get("in_sort") or "?", row.get("out_sort") or "?")
        if needs_pre and row.get("bridge"):
            text_ += "\n" + tr("first: %s") % " → ".join(list(row["bridge"]) + [row["name"]])
        it = QtWidgets.QListWidgetItem(text_); it.setData(QtCore.Qt.UserRole, row["name"])
        it.setData(QtCore.Qt.UserRole + 3, group)
        tip = ", ".join(row.get("why") or [])
        if row.get("tier") == "unavailable":
            tip = (tip + "\n" if tip else "") + tr("Missing optional extra: %s") % row["name"].split("_")[0]
            it.setFlags(QtCore.Qt.NoItemFlags); it.setForeground(QtGui.QColor(_C("muted")))
        it.setToolTip(tip); op_list.addItem(it)
        # ★P-19(2026-11-12): 説明は行の幅いっぱいに折り返し、ボタンはその下の右寄せに置く。従来は横並びで、
        # 折り返さない説明文の幅で行が伸び、「今のデータで試す」「ヘルプ」が横スクロールの先に隠れていた。
        box = QtWidgets.QWidget(); v_ = QtWidgets.QVBoxLayout(box); v_.setContentsMargins(4, 3, 4, 3); v_.setSpacing(2)
        label = QtWidgets.QLabel(text_); label.setWordWrap(True); v_.addWidget(label)
        h = QtWidgets.QHBoxLayout(); h.setContentsMargins(0, 0, 0, 0); h.addStretch(1); v_.addLayout(h)
        run = QtWidgets.QPushButton(tr("Try on current data")); help_ = QtWidgets.QPushButton(tr("Help"))
        enabled = row.get("tier") != "unavailable"; run.setEnabled(enabled); help_.setEnabled(enabled)
        if row.get("tier") == "ledger" and api.find_op(row["name"]) is None:
            # M13: 台帳の op は「台帳の op を実行」の窓で(型つきの入力の欄がある)。今の画像を入力にして開く
            run.setText(tr("Open in Run a ledger op"))
            run.setToolTip(tr(NOT_INSERTABLE_TEXT["ledger"]) % row["name"])
            run.clicked.connect(lambda _=False, n=row["name"]: win._open_ledger_runner(n, prefer_image=True))
        else:
            run.clicked.connect(lambda _=False, n=row["name"]: run_op_once(n, _search_current_value()))
        help_.clicked.connect(lambda _=False, n=row["name"]: show_op_help(n))
        h.addWidget(run); h.addWidget(help_)
        entry = dict(row, text=text_, item=it, try_button=run, help_button=help_, label_widget=label, box=box,
                     _list_generation=search_state["generation"])
        _fit_search_row(entry)
        op_list.setItemWidget(it, box)
        _fit_search_row(entry)        # 一覧に入った後(様式の字の大きさが決まった後)にもう一度(下の注記)
        search_state["rows"][group].append(entry)

    def _fit_search_head(head):
        """群の見出しの行も一覧の幅に収める(長い見出しが一覧の中身の幅を広げ、全部の行が横へ伸びていた)。"""
        vw = op_list.width() - 2 * op_list.frameWidth() - op_list.verticalScrollBar().sizeHint().width()
        if vw > 160:
            head.setSizeHint(QtCore.QSize(vw - 2, op_list.fontMetrics().height() + 12))
            head.setToolTip(head.text()[2:])                 # 切れた見出しはホバーで全文

    def _fit_search_row(entry):
        """検索結果の 1 行を、一覧の今の幅に合わせる(説明は折り返し、ボタンはその下)。"""
        it, label, run, box = entry["item"], entry["label_widget"], entry["try_button"], entry["box"]
        # 縦のスクロールバーが後から出ても収まる幅(行を足している途中は viewport がまだ広い)
        vw = op_list.width() - 2 * op_list.frameWidth() - op_list.verticalScrollBar().sizeHint().width()
        if vw > 160:
            lw = vw - 12
            label.setFixedWidth(lw)
            # 狭い一覧ではボタン 2 つが並ばない: 文字を詰める(幅の下限を外す)
            for b in (run, entry["help_button"]):
                b.setMinimumWidth(0)
                b.setSizePolicy(QtWidgets.QSizePolicy.Maximum if b.sizeHint().width() * 2 < lw
                                else QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
            # ★2026-11-15(PR #316 の独立レビュー): 高さは、一覧に入って様式(字の大きさ)が決まった後の値で求める。
            # 行を一覧に入れる前に 1 度だけ求めていた為、様式の適用の前の字の高さで計算され、行が増えるほど足りなく
            # なった(3 行のカードは余白で足りたが、「先に: …」の付く 4 行のカードは下が 4 px 欠けた)。
            for _w in (box, label, run, entry["help_button"]):
                _w.ensurePolished()
            hh = label.heightForWidth(lw) + run.sizeHint().height() + 2 + 8
            # L3(2026-11-13): 3 行目の下が欠けた。箱の配置そのものが要る高さ(余白・間隔込み)も見て、字の下がりの分を足す
            _lay = box.layout()
            if _lay is not None and _lay.hasHeightForWidth():
                _lay.invalidate()
                hh = max(hh, _lay.heightForWidth(vw - 2))
            hh += label.fontMetrics().descent() + 2
            box.setFixedWidth(vw - 2)
            it.setSizeHint(QtCore.QSize(vw - 2, hh))
        else:                              # まだ表示されていない(幅が決まっていない)ときは従来どおり
            it.setSizeHint(box.sizeHint())

    class _SearchRowRefit(QtCore.QObject):
        """一覧の幅が変わったら、出ている検索結果の行を全部合わせ直す(★2026-11-12 のレビュー: 検索の後で
        パネルを狭めると行の幅が前のまま残り、ボタンが画面の外へ出ていた = P-19 の症状が戻る)。"""
        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.Resize:
                if search_state["clearing"]:
                    return False                    # clear owns the old items / clear 中は旧 item に触れない
                for head in search_state["groups"].values():
                    try:
                        _fit_search_head(head)
                    except RuntimeError:
                        pass
                for rows in search_state["rows"].values():
                    for entry in rows:
                        if entry.get("_list_generation") != search_state["generation"]:
                            continue                  # stale wrappers must never be touched / 古い wrapper は触らない
                        try:
                            _fit_search_row(entry)
                        except RuntimeError:               # 行の部品が破棄済み(次の検索で作り直される)
                            pass
            return False
    _search_row_refit = _SearchRowRefit(op_list)
    op_list.installEventFilter(_search_row_refit)

    def _add_search_samples(names):
        """検索の結果に「見本」の群を足す(M12)。行の「見本を開く」は、見本の処理手順とその見本の画像を読む。"""
        head = QtWidgets.QListWidgetItem("▾ " + tr("Samples"))
        head.setData(QtCore.Qt.UserRole + 4, "samples"); head.setFlags(QtCore.Qt.ItemIsEnabled)
        op_list.addItem(head); search_state["groups"]["samples"] = head; _fit_search_head(head)
        search_state["rows"]["samples"] = []
        for name in names:
            text_ = name + "\n" + tr("Sample pipeline with its own image")
            it = QtWidgets.QListWidgetItem(text_)
            it.setData(QtCore.Qt.UserRole + 6, name)          # op の行ではない(UserRole は空 = Enter の対象にならない)
            op_list.addItem(it)
            box = QtWidgets.QWidget(); v_ = QtWidgets.QVBoxLayout(box); v_.setContentsMargins(4, 3, 4, 3); v_.setSpacing(2)
            label = QtWidgets.QLabel(text_); label.setWordWrap(True); v_.addWidget(label)
            h = QtWidgets.QHBoxLayout(); h.setContentsMargins(0, 0, 0, 0); h.addStretch(1); v_.addLayout(h)
            run = QtWidgets.QPushButton(tr("Open sample"))
            run.setToolTip(tr("Load this sample pipeline and the image it was made for"))
            run.clicked.connect(lambda _=False, n=name: open_search_sample(n))
            help_ = QtWidgets.QPushButton(tr("Help")); help_.setEnabled(False); help_.hide()
            h.addWidget(run)
            entry = {"name": name, "text": text_, "item": it, "try_button": run, "help_button": help_,
                     "label_widget": label, "box": box, "_list_generation": search_state["generation"]}
            _fit_search_row(entry)
            op_list.setItemWidget(it, box)
            _fit_search_row(entry)
            search_state["rows"]["samples"].append(entry)

    def open_search_sample(name):
        """検索の「見本」の行から、見本の処理手順(サンプルの処理手順の欄と同じ読み方)と、その見本の画像を開く。"""
        idx = samples.findText(name)
        if idx <= 0:
            flash(tr("This sample is not available here: %s") % name)
            return False
        samples.blockSignals(True); samples.setCurrentIndex(idx); samples.blockSignals(False)
        # ★2026-11-15(PR #316 の独立レビュー): 読めたかは load_sample の返り値で決める。従来は「段の op 名の並びが
        # 見本と同じか」で推測し、同じ見本を開いてつまみだけ調整していた人が破棄の確認をキャンセルしても、
        # 「読めた」と見なして画像を見本の画像に置き換えていた。
        if not load_sample(idx):                           # 確認・元に戻す・Program の欄は欄と同じ
            return False                                   # 取り消された / 読めなかった: 画像にも触らない
        image = (recipes.get(name) or {}).get("image")
        if image:
            load_sample_image(image)
        return True
    win._open_search_sample = open_search_sample

    def _search_row_takes_upstream(name):
        """Would op *name*, put in at the insertion point, be accepted by the stage before it?

        The rule the runtime refuses a chain by (declared sorts, ``engine._compatible`` — the one the type filter
        of the browse list uses). The first stage is matched at the entry and an open ('any') upstream takes
        everything, so neither narrows; an op the registry does not know is not judged here.

        ★2026-11-15(PR #316 の独立レビュー): M1 で「定番」を Enter の対象に戻した時、この確かめが無かった。前の段が
        領域(otsu の後)で「ノイズ」+ Enter を押すと、定番の median(image を取る)が入り、段は type mismatch の
        ERROR になった(otsu の後の 1 語 + Enter で ERROR の段: 日本語 35 語中 34・英語 40 語中 36)。"""
        try:
            fit_sort, _prev = _ops_upstream()
        except Exception as exc:                            # noqa: BLE001 -- 型が読めない時は絞らない
            _log_soft_failure("could not tell the upstream sort for the search", exc)
            return True
        if fit_sort in (None, engine._ANY):
            return True
        row = _op_row(name)
        return row is None or engine._compatible(fit_sort, row.get("in_sort") or "")

    def _search_exact_row():
        """The row whose op name is exactly what is typed (case-insensitive; spaces count as ``_``), or None."""
        q = "_".join(search.text().strip().lower().split())
        if not q:
            return None
        for i in range(op_list.count()):
            item = op_list.item(i)
            nm = item.data(QtCore.Qt.UserRole)
            if nm and not item.isHidden() and nm.lower() == q:
                return item
        return None

    def _search_enter_target():
        """The row Enter acts on: the row named exactly like the query, else the first row on screen, top to
        bottom, that can be inserted here AND takes the output of the stage before the insertion point.

        ★2026-11-13(初回起動の点検 M1): 「定番」の欄も含めて、見えている順の最初の行。11/12 は「canny edge」で
        Enter を押すと定番の sobel_amp が入った為に定番を外していたが、op 名を含む問い合わせ(canny edge・median blur)
        では ``studio_search.staples_for`` が定番を出さない(先頭は検索の 1 位 = canny の op)ので、外す理由が無くなった。
        外したままだと「blur」で先頭に見える gaussian ではなく下の欄の 1 位(xkor_bilateral)が入っていた。
        畳んだ群の行・この環境で入れられない行(2 入力・未導入)・前の段の出力を受けられない行は飛ばす。

        ★2026-11-15(PR #316 の独立レビュー): op 名を正確に打った時は、その行(入れられない op でも)。従来は
        ``abs_diff_image`` + Enter で 1 行目(2 入力なので入らない)を黙って飛ばし、2 行目の別の op が入っていた。
        入れられない行は ``_insert_searched_op`` が理由を言う(台帳の op は実行の窓を開く)。"""
        exact = _search_exact_row()
        if exact is not None:
            nm = exact.data(QtCore.Qt.UserRole)
            if not op_insertable(nm)[0] or _search_row_takes_upstream(nm):
                return exact
            return None        # 名前は合うが、前の段の出力を受けられない: 選ばない(隣の op も入れない。Enter は理由を言う)
        for i in range(op_list.count()):
            item = op_list.item(i)
            nm = item.data(QtCore.Qt.UserRole)
            if not nm or item.isHidden() or not (item.flags() & QtCore.Qt.ItemIsEnabled):
                continue
            if op_insertable(nm)[0] and _search_row_takes_upstream(nm):
                return item
        return None

    def grouped_search(query=None):
        q = search.text().strip() if query is None else str(query)
        if query is not None and search.text() != q:
            search.blockSignals(True); search.setText(q); search.blockSignals(False)
        _clear_op_list_and_search_state()
        result = search_grouped(q, current_value=_search_current_value(), k=40,
                                lang=_UI_LANG.get("code", "en"))
        headers = {"applicable": tr("Applicable to the current input"),
                   "needs_preprocessing": tr("Needs preprocessing"), "other": tr("Other")}
        count = sum(len(result[g]) for g in headers)
        # ★P-09(2026-11-12): 入門の語(「二値化」「回転」…)に当たる定番の op を、検索の順位とは別に先頭へ出す。
        # 3 群の中身と並びは変えない(studio_search の約束)。前処理が要る定番は行の中に手順(→ op)が出る。
        if result.get("staples"):
            head = QtWidgets.QListWidgetItem("▾ " + tr("Common choices"))
            head.setData(QtCore.Qt.UserRole + 4, "staples"); head.setFlags(QtCore.Qt.ItemIsEnabled)
            op_list.addItem(head); search_state["groups"]["staples"] = head; _fit_search_head(head)
            for row in result["staples"]:
                _add_search_row("staples", row)
        # ★2026-11-13(初回起動の点検 M12): 現場の言葉(傷・打痕 …)に当たる同梱の FA の見本。定番の直後に置く
        # (Enter で入る行 = 先頭の op は変わらない)。定番が無い時は一番下。
        _sample_names = samples_for(q)
        if _sample_names and result.get("staples"):
            _add_search_samples(_sample_names)
        if count:
            for group, title_ in headers.items():
                head = QtWidgets.QListWidgetItem("▾ " + title_)
                head.setData(QtCore.Qt.UserRole + 4, group); head.setFlags(QtCore.Qt.ItemIsEnabled)
                op_list.addItem(head); search_state["groups"][group] = head; _fit_search_head(head)
                for row in result[group]:
                    _add_search_row(group, row)
        elif not result.get("staples"):
            help_data = search_zero_results_help(q, lang=_UI_LANG.get("code", "en"))
            terms = list(help_data.get("nearest_ops") or help_data.get("nearest_terms") or [])
            terms += list(help_data.get("categories") or []) + list(help_data.get("sorts") or [])
            if not terms:
                terms = [q[:-1] or "image"]
            note = QtWidgets.QListWidgetItem(tr("No exact results. Try a nearby term:"))
            note.setFlags(QtCore.Qt.NoItemFlags); op_list.addItem(note)
            chiprow = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(chiprow); h.setContentsMargins(2, 2, 2, 2)
            for term in terms[:8]:
                b = QtWidgets.QPushButton(str(term)); b.clicked.connect(
                    lambda _=False, t=str(term): grouped_search(t))
                h.addWidget(b); search_state["chips"].append(b)
            h.addStretch(1); chip = QtWidgets.QListWidgetItem(); op_list.addItem(chip)
            chip.setSizeHint(chiprow.sizeHint()); op_list.setItemWidget(chip, chiprow)
        if _sample_names and not result.get("staples"):
            _add_search_samples(_sample_names)
        _target = _search_enter_target()          # M1: Enter で入る行を、押す前から選択状態で見せる
        if _target is not None:
            op_list.setCurrentItem(_target)      # 無ければ何も選ばない(Enter は入れずに理由を言う)
        return result
    grouped_search = studio_panels.brand_wrap(          # the first search builds the index: the corner says so
        win._brand, grouped_search,
        lambda query=None: tr(studio_panels.S_SEARCHING) % (search.text().strip() if query is None else query))

    def _ops_insert_position():
        """Where Insert / double-click will put the next stage (the same rule as ``add_op``):
        after the Program cursor's stage, else after the selected stage, else at the end."""
        n = len(model.stages)
        if not n:
            return 0
        try:
            if state.get("stage_lines") is None:
                i = stage_list.currentRow()
                return (i + 1) if 0 <= i < n else n
            return min(n, _stages_done(code_edit.textCursor().blockNumber() + 1))
        except NameError:                  # the first fill runs before the pipeline widgets exist
            return n

    def _ops_upstream():
        return _upstream_sort(model.stages, _ops_insert_position())

    def _ops_entry_sort():
        """The loaded input's sort when the insertion point is the first stage and the switch is on, else None."""
        if not ops_fit_only.isChecked() or _ops_upstream()[0] is not None:
            return None
        try:
            return entry_sort_of(model.image)
        except Exception as exc:                        # noqa: BLE001 -- 型が読めない入力では絞らない
            _log_soft_failure("could not tell the sort of the loaded input", exc)
            return None

    def _ops_fit_key():
        return (ops_fit_only.isChecked(), _ops_upstream()[0], _ops_entry_sort())

    def _ops_fit_note_text(fit_sort, prev, shown, total, entry_sort=None):
        if not ops_fit_only.isChecked():
            return tr("Showing every operator (the type filter is off).")
        if fit_sort is None and entry_sort is not None:
            return (tr("First stage: showing %d of %d operators that can take the loaded input ('%s').")
                    % (shown, total, entry_sort))
        if fit_sort is None:
            return tr("First stage: every operator is listed (the input image is matched at the entry).")
        if fit_sort == engine._ANY:
            return tr("The previous stage's output type is open ('any'), so every operator is listed.")
        return (tr("Showing %d of %d operators that take '%s' (the output of stage %d, %s). "
                   "The others would be refused before running.")
                % (shown, total, fit_sort, prev[0] + 1, prev[1]))

    def refill_ops():
        kw = search.text().lower(); c = "all categories" if cat.currentIndex() <= 0 else cat.currentText()
        if kw:
            grouped_search(kw)
            return
        # keep the highlighted op when it is still listed: the list refills whenever the
        # insertion point moves (e.g. right after Insert), and Run once / Insert act on it
        _cur = op_list.currentItem()
        keep = _cur.data(QtCore.Qt.UserRole) if _cur is not None else None
        _clear_op_list_and_search_state()
        fit_sort, fit_prev = _ops_upstream()
        entry_sort = _ops_entry_sort()
        ops_fit_state["key"] = (ops_fit_only.isChecked(), fit_sort, entry_sort)
        fit_names = None
        if ops_fit_only.isChecked() and fit_sort not in (None, engine._ANY):
            fit_names = {r["name"] for r in _ops_accepting(all_ops, fit_sort)}
        elif entry_sort is not None:
            # ★2026-11-13(初回起動の点検 S2): 最初の段でも、読み込んだ画像を受けられない op(beatcube 用の
            # レーダーの op・点群・数列 …)は、スイッチが入っている間は並べない。
            fit_names = {r["name"] for r in _ops_accepting_entry(all_ops, entry_sort)}
        # ★2026-11-13(S2): 一覧は定番から始める。1 入力の段として入れられない op(2 入力・未導入・一般アルゴリズム)は
        # 末尾へ回して薄く出し、理由を行に持たせる(従来は先頭の 17 行が全部「入れられない op」だった)。
        starters = {n: i for i, n in enumerate(starter_ops())} if c == "all categories" else {}
        ranked = []
        in_category = 0
        for r in all_ops:
            if c != "all categories" and r["category"] != c:
                continue
            in_category += 1
            if fit_names is not None and r["name"] not in fit_names:
                continue
            hay = r.get("_search")
            if hay is None:
                # search the same vocabulary the generated sample comments use
                # (category, HALCON counterpart, signal sorts) PLUS the op docstring,
                # so a word seen in any sample comment finds the related operators
                doc = ""
                try:
                    _fn = getattr(api.find_op(r["name"]), "fn", None)
                    doc = " ".join(((getattr(_fn, "__doc__", "") or "").split())[:40])
                except Exception:
                    pass
                hay = r["_search"] = " ".join(
                    [r["name"], r.get("halcon") or "", r["category"],
                     r.get("in_sort", ""), r.get("out_sort", ""), r.get("tier", ""),
                     doc]).lower()
            if kw and kw not in hay:
                continue
            # ★順位(2026-09-19、GenSpark 第 10 報 N17): 「canny」で先頭に edges_color(説明文に canny を含む)が
            # 来て、Enter で挿入する op を取り違えやすかった。名前の完全一致 → 前方一致 → 名前に含む →
            # HALCON 名 → 説明文だけ、の順に並べる(同順位は登録順のまま)。
            nm = r["name"].lower()
            hal = (r.get("halcon") or "").lower()
            rank = (0 if not kw or nm == kw else 1 if nm.startswith(kw) else 2 if kw in nm
                    else 3 if kw in hal else 4)
            _ok, _why = op_insertable(r["name"], r)
            _lead = ((0, starters[r["name"]]) if _ok and r["name"] in starters
                     else (1, 0) if _ok else (2, 0))
            ranked.append((_lead, rank, r, _why))
        ranked.sort(key=lambda t: (t[0], t[1]))
        for _lead, _rank, r, _why in ranked:
            _text = f"{r['name']}   [{r['in_sort']} → {r['out_sort']}]"
            if _why:
                _text += "   · " + tr("cannot be added as a stage")
            it = QtWidgets.QListWidgetItem(_text)
            it.setData(QtCore.Qt.UserRole, r["name"])
            it.setToolTip(op_tooltip(r))
            if _why:
                it.setData(QtCore.Qt.UserRole + 5, _why)
                it.setForeground(QtGui.QColor(MUTED))
            op_list.addItem(it)
            if keep is not None and r["name"] == keep:
                op_list.setCurrentItem(it)
        _note = _ops_fit_note_text(fit_sort, fit_prev, len(ranked), in_category, entry_sort)
        ops_fit_note.setText(_note)
        # ★2026-11-12: 注記の行は一覧に譲り、全文はチェックボックスのツールチップに出す(件数・理由はそこで読める)
        _base = ops_fit_only.property("base_tip")
        if _base is None:
            _base = ops_fit_only.toolTip(); ops_fit_only.setProperty("base_tip", _base)
        _base = tr(_base) if _base else _base           # base_tip is the English source (2026-11-13)
        ops_fit_only.setToolTip((_base + "\n\n" if _base else "") + _note)

    def _ops_follow_upstream():
        """Refill the browser when the insertion point's upstream sort (or the switch) changed.
        A typed query keeps its own grouping by the current value (``grouped_search``)."""
        if search.text().strip():
            return
        if _ops_fit_key() != ops_fit_state.get("key"):
            refill_ops()
    refill_ops()

    # -- centre: pipeline + knobs + export ----------------------------------- #
    mid = QtWidgets.QWidget(); mv = QtWidgets.QVBoxLayout(mid); mv.setSpacing(6)
    mv.setContentsMargins(6, 6, 6, 6)
    stage_list = QtWidgets.QListWidget()
    stage_list.setToolTip("The pipeline. Each row: op, knobs, and the result state after that stage.\n"
                          "Drag a row to reorder, or use ↑/↓ (Ctrl+↑ / Ctrl+↓).")
    stage_list.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
    stage_list.setDefaultDropAction(QtCore.Qt.MoveAction)
    b_rm = _tbtn("trash", "Remove the selected stage (Del)")
    b_up = _tbtn("up", "Move the selected stage earlier (Ctrl+Up)")
    b_dn = _tbtn("down", "Move the selected stage later (Ctrl+Down)")
    b_reset = _tbtn("reset", "Show the raw image, before stage 1 (Home)")
    b_step = _tbtn("step", "Advance one stage (Ctrl+Right)")
    b_runall = _tbtn("playplay", "Run all — show the final result (Ctrl+Enter)", accent=True)
    problems_list = QtWidgets.QListWidget()
    problems_list.setFixedHeight(74)
    problems_list.setToolTip("Pipeline problems (unknown op / sort mismatch / runtime error).\n"
                             "Double-click to jump to the offending stage.")
    play = QtWidgets.QVBoxLayout(); play.addWidget(stage_list, 1)
    erow = QtWidgets.QHBoxLayout()                       # one compact icon strip: edit | run
    for _b in (b_rm, b_up, b_dn):
        erow.addWidget(_b)
    erow.addSpacing(10); erow.addStretch(1)
    for _b in (b_reset, b_step, b_runall):
        erow.addWidget(_b)
    play.addLayout(erow)
    problems_label = QtWidgets.QLabel("Problems"); problems_label.setProperty("muted", True)
    input_confirm_bar = QtWidgets.QFrame(); input_confirm_bar.setObjectName("input_confirm_bar")
    input_confirm_layout = QtWidgets.QVBoxLayout(input_confirm_bar)
    input_confirm_layout.setContentsMargins(4, 4, 4, 4); input_confirm_layout.setSpacing(3)
    input_confirm_label = QtWidgets.QLabel(""); input_confirm_label.setWordWrap(True)
    input_confirm_layout.addWidget(input_confirm_label)
    input_confirm_actions = QtWidgets.QHBoxLayout(); input_confirm_layout.addLayout(input_confirm_actions)
    input_confirm_buttons = {}
    for _key, _source, _object_name, _tip in (
            ("read", "Read this image", "input_confirm_read",
             "Read the image file saved with this pipeline now and check it against its SHA-256"),
            ("adopt", "Use this different image", "input_confirm_adopt",
             "Use the different image already read into memory without reading the file again"),
            ("choose", "Choose another image…", "input_confirm_choose",
             "Open a different image file instead of the saved input"),
            ("keep", "Keep the current image", "input_confirm_keep",
             "Continue with the image already on screen; the result is marked as not using the saved input")):
        _button = QtWidgets.QPushButton(tr(_source), input_confirm_bar)
        _button.setObjectName(_object_name)
        _button.setToolTip(tr(_tip))
        _button.clicked.connect(lambda _=False, k=_key: win._input_confirm[k]())
        input_confirm_actions.addWidget(_button)
        input_confirm_buttons[_key] = _button
    input_confirm_buttons["adopt"].hide()
    input_confirm_bar.hide()
    play.addWidget(problems_label); play.addWidget(input_confirm_bar); play.addWidget(problems_list)
    mv.addWidget(_group(QtWidgets, "PIPELINE", play), 1)

    stage_detail = QtWidgets.QLabel("select a stage to tune its knobs")
    stage_detail.setWordWrap(True); stage_detail.setProperty("hint", True)
    stage_detail.setMinimumWidth(1)
    stage_detail_fit = _AutoHeight(stage_detail)
    win._stage_detail = stage_detail
    # One KnobRow per knob: slider spanning the DISPLAYED range + typed widget
    # (unit spin / int spin / choice combo / checkbox, per param_specs) + the raw
    # 0..1 spin for exact entry. A generic op shows exactly the old slider + spin.
    krow_a = KnobRow("a", win); krow_b = KnobRow("b", win)
    sa, sb = krow_a.slider, krow_b.slider
    la, lb = krow_a.label, krow_b.label
    spin_a, spin_b = krow_a.raw, krow_b.raw
    la.setText("a: 0.50"); lb.setText("b: 0.50")
    for _l in (la, lb):                    # つまみの文(値や役割名)の長さで右パネルが広がらない
        _l.setMinimumWidth(1)
    for _l in (op_param, op_hint, ops_fit_note):
        _l.setMinimumWidth(1)
    krow_a.set_enabled(False); krow_b.set_enabled(False)
    _ra = QtWidgets.QHBoxLayout(); _ra.addWidget(sa, 1); _ra.addWidget(krow_a.typed); _ra.addWidget(spin_a)
    _rb = QtWidgets.QHBoxLayout(); _rb.addWidget(sb, 1); _rb.addWidget(krow_b.typed); _rb.addWidget(spin_b)
    # M4(2026-11-13): 実装の式は既定で畳む(途中で切れた式が先頭に出ていた)。押すと全文。
    impl_toggle = QtWidgets.QToolButton(); impl_toggle.setCheckable(True)
    impl_toggle.setText("Show the implementation")
    impl_toggle.setToolTip("Show the line of the selected stage's implementation that uses a and b")
    impl_toggle.setVisible(False)
    win._impl_toggle = impl_toggle
    klay = QtWidgets.QVBoxLayout()
    klay.addWidget(stage_detail); klay.addWidget(impl_toggle, 0, QtCore.Qt.AlignLeft)
    klay.addWidget(la); klay.addLayout(_ra)
    klay.addWidget(lb); klay.addLayout(_rb)
    # ---- Studio slice 3 A: "try nearby values" strip (collapsed by default; computes only when open) ---- #
    strip_toggle = QtWidgets.QToolButton()
    strip_toggle.setCheckable(True)
    strip_toggle.setArrowType(QtCore.Qt.RightArrow)
    strip_toggle.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
    strip_toggle.setText("Try nearby values")
    strip_toggle.setToolTip(tr("show the selected stage's result at the values just below and above the current knob; "
                               "nothing is computed while this is closed"))
    strip_body = QtWidgets.QWidget()
    strip_body.setVisible(False)
    _sbl = QtWidgets.QVBoxLayout(strip_body); _sbl.setContentsMargins(0, 2, 0, 2)
    strip_which = QtWidgets.QComboBox()
    strip_which.addItem(tr("knob a"), "a"); strip_which.addItem(tr("knob b"), "b")
    strip_which.setToolTip(tr("Which knob to vary around its current value"))
    strip_count = QtWidgets.QComboBox()
    strip_count.addItem(tr("3 values"), 3); strip_count.addItem(tr("5 values"), 5)
    strip_count.setToolTip(tr("How many nearby values to try"))
    _ctl = QtWidgets.QHBoxLayout(); _ctl.addWidget(strip_which); _ctl.addWidget(strip_count); _ctl.addStretch(1)
    _sbl.addLayout(_ctl)
    strip_cells_row = QtWidgets.QHBoxLayout()
    strip_slots = []                                   # five fixed slots; only as many as there are candidates are shown
    for _k in range(5):
        _slot = QtWidgets.QWidget()
        _sv = QtWidgets.QVBoxLayout(_slot); _sv.setContentsMargins(0, 0, 0, 0); _sv.setSpacing(2)
        _cell = QtWidgets.QToolButton()
        _cell.setToolTip(tr("click to choose, then adopt"))
        _cell.setCheckable(True)
        _cell.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
        _adopt = QtWidgets.QPushButton("Adopt this value")
        _adopt.setToolTip(tr("Use this candidate as the knob's new value. This is one undo step"))
        _adopt.setEnabled(False)
        _sv.addWidget(_cell); _sv.addWidget(_adopt)
        _slot.setVisible(False)
        strip_cells_row.addWidget(_slot)
        strip_slots.append((_slot, _cell, _adopt))
    _sbl.addLayout(strip_cells_row)
    strip_msg = QtWidgets.QLabel("")
    strip_msg.setWordWrap(True); strip_msg.setProperty("hint", True)
    _sbl.addWidget(strip_msg)
    klay.addWidget(strip_toggle); klay.addWidget(strip_body)
    mv.addWidget(_group(QtWidgets, "SELECTED STAGE · KNOBS", klay))
    win._knob_rows = (krow_a, krow_b)
    win._op_knob_rows = (op_row_a, op_row_b)

    b_export = _tbtn("export", "Export this pipeline as an --ops string and Python (Ctrl+E)")
    # (2026-11-15, integration) P04: a picture in the panel's strip like its neighbours; the tooltip says Python
    b_savep = _tbtn("save", "Save pipeline to JSON (Ctrl+Shift+S)")
    b_openp = _tbtn("open", "Open a pipeline from JSON (Ctrl+Shift+O)")
    xrow = QtWidgets.QHBoxLayout()
    xrow.addWidget(b_openp); xrow.addWidget(b_savep); xrow.addWidget(b_export); xrow.addStretch(1)
    mv.addWidget(_group(QtWidgets, "EXPORT & I/O", xrow))

    # -- right: image view + display + perception + analysis ------------------ #
    right = QtWidgets.QWidget(); rv = QtWidgets.QVBoxLayout(right); rv.setSpacing(6)
    rv.setContentsMargins(6, 6, 6, 6)
    b_load = _tbtn("open", "Open an image file (Ctrl+O)")
    b_demo = _tbtn("demo", "Load the synthetic demo scene")
    b_save = _tbtn("save", "Save the displayed result (Ctrl+S)")
    ImageView = _image_view_class(QtWidgets, QtGui, QtCore)
    Viewer3D = _viewer3d_class(QtWidgets, QtGui, QtCore)
    win._viewer3d_class = Viewer3D               # for tests / feature-inspection dialog
    view = ImageView()
    # right-click on the main graphics view = the same View/File actions (reused
    # QAction objects; the Display-mode submenu is attached once it exists)
    view.set_context_actions(lambda: [act_fit, act_11, act_zin, act_zout, None,
                                      act_save_res, act_save_view, act_copy_res, None,
                                      act_code_to_editor, act_result_to_ledger, None,
                                      getattr(win, "_display_menu", None), act_3d])
    b_zin = _tbtn("zin", "Zoom in (Ctrl+=)")
    b_zout = _tbtn("zout", "Zoom out (Ctrl+-)")
    b_fit = _tbtn("fit", "Fit to window (Ctrl+0)")
    b_11 = _tbtn("actual", "Actual size 1:1 (Ctrl+Alt+1)")
    ilay = QtWidgets.QVBoxLayout()
    # One thin icon strip above the view: file I/O · | · zoom — so the image itself
    # owns almost all of the panel (roomy display, per user direction).
    itop = QtWidgets.QHBoxLayout()
    for w_ in (b_load, b_demo, b_save):
        itop.addWidget(w_)
    itop.addSpacing(8)
    _vline = QtWidgets.QFrame(); _vline.setFrameShape(QtWidgets.QFrame.VLine)
    _themed_style(_vline, "color:{line};"); itop.addWidget(_vline); itop.addSpacing(8)
    for w_ in (b_zin, b_zout, b_fit, b_11):
        itop.addWidget(w_)
    # 気づける入口(2026-11-13、初回起動の点検): 結果が領域の時だけ「表で見る(N 個)」。特徴量の検査(領域ごとの面積・
    # 重心・円形度の表、行を押すと絵で光る、CSV)はツールのメニューの奥にあって、自力では気づけなかった。
    b_regions = QtWidgets.QToolButton(); b_regions.setObjectName("see_regions_table")
    b_regions.setToolButtonStyle(QtCore.Qt.ToolButtonTextOnly)
    b_regions.setToolTip("Feature inspection: area, centre, circularity … of every region in a table; "
                         "a row lights its region up in the image (Ctrl+F5)")
    b_regions.setCursor(QtCore.Qt.PointingHandCursor); b_regions.setVisible(False)
    b_regions.clicked.connect(lambda _=False: act_featins.trigger())
    win._b_regions = b_regions
    itop.addStretch(1)
    ilay.addLayout(itop); ilay.addWidget(view, 1)
    # (2026-11-15, integration) the entrance is a word button that comes and goes: it stands over the image's
    # top-left corner, not in the image window's strip of pictures (D24) and not in its layout
    b_regions.setParent(view); b_regions.move(8, 8)
    ilay.setContentsMargins(4, 4, 4, 4); ilay.setSpacing(4)
    image_panel = QtWidgets.QWidget(); image_panel.setLayout(ilay)
    image_panel.setObjectName("graphics_primary")
    image_panel.setMinimumSize(320, 200)

    # ---- P-12 (2026-11-12): the first three steps, over the image until the user closes it ---------- #
    first_steps = QtWidgets.QFrame(); first_steps.setObjectName("first_steps")
    _themed_style(first_steps, "#first_steps {{ background: {bg2}; border: 1px solid {accent}; border-radius: 6px; }}")
    _fs_lay = QtWidgets.QHBoxLayout(first_steps); _fs_lay.setContentsMargins(10, 2, 4, 2); _fs_lay.setSpacing(14)
    _fs_title = QtWidgets.QLabel("First steps"); _fs_title.setStyleSheet("font-weight:700;")
    _fs_lay.addWidget(_fs_title)
    _fs_labels = []

    class _StepLabel(QtWidgets.QLabel):
        """One step of the band, on one line (D126). When the band is narrower than the three steps, the step
        ends with … (2026-11-15, [初回] D28 / D47: a plain label cut its sentence in the middle of a glyph right
        beside the next step - "File ▸ Sa| 2. Open Operators"). The whole step is the tooltip."""

        def drawn_text(self):
            return self.fontMetrics().elidedText(self.text(), QtCore.Qt.ElideRight, self.contentsRect().width())

        def minimumSizeHint(self):
            return QtCore.QSize(self.fontMetrics().horizontalAdvance("1. …"), super().minimumSizeHint().height())

        def paintEvent(self, ev):
            p = QtGui.QPainter(self)
            self.style().drawItemText(p, self.contentsRect(), int(self.alignment()) | int(QtCore.Qt.TextSingleLine),
                                      self.palette(), self.isEnabled(), self.drawn_text(),
                                      QtGui.QPalette.WindowText)
            p.end()

    for _txt in FIRST_STEPS_PIPELINE:
        _fs_step = _StepLabel(_txt)        # 折り返さず 1 行(狭い欄では … で終える。全文はツールチップ。最小は「1. …」)
        _fs_step.setToolTip(_txt)
        _fs_lay.addWidget(_fs_step, 0)
        _fs_labels.append(_fs_step)
    win._first_steps_labels = _fs_labels   # ★2026-11-13: 文は Program 欄のモードに合わせて入れ替える(_pm_first_steps)
    _fs_steps = _fs_labels                 # the first-run branch's name for the same three labels
    # 気づける入口(2026-11-13): 作例(2-D の作例の一覧、その場で走る)と、落とせるファイルの一覧への入口を帯に
    try:
        import examples2d as _ex2d
        _n_examples = len(_ex2d.names())
    except Exception as exc:                                # noqa: BLE001 -- 一覧が読めなければ数を出さない
        _log_soft_failure("could not count the 2-D examples", exc)
        _n_examples = 0

    def _fs_examples_text():
        return tr("Examples (%d)") % _n_examples if _n_examples else tr("Examples")
    _fs_link_css = ("QToolButton {{ color: {accent}; border: none; background: transparent; text-decoration: underline; "
                    "padding: 0 2px; margin: 0; }}")          # the scheme's accent (filled again on a switch)
    _fs_examples = QtWidgets.QToolButton(); _fs_examples.setText(_fs_examples_text())
    _fs_examples.setToolTip("Browse the 2-D worked examples: read the code, run it in place, copy it")
    _fs_drop = QtWidgets.QToolButton(); _fs_drop.setText("You can drop files here")
    _fs_drop.setToolTip("Images, a folder, 3-D, video, audio, .py and .json open by drag and drop — see the list")
    # 2 つを小さい字で縦に重ねた 1 列(帯の高さの中)。手順の文の幅は削らない: 置く幅が無い時は列ごと隠す
    _fs_links = QtWidgets.QWidget(); _fs_links.setObjectName("fs_links")
    _fs_links.setStyleSheet("#fs_links { background: transparent; }")
    _fs_ll = QtWidgets.QVBoxLayout(_fs_links); _fs_ll.setContentsMargins(0, 0, 0, 0); _fs_ll.setSpacing(0)
    for _b in (_fs_examples, _fs_drop):
        _themed_style(_b, _fs_link_css); _b.setCursor(QtCore.Qt.PointingHandCursor)
        _f = _b.font(); _f.setPointSizeF(max(7.0, _f.pointSizeF() - 1.0)); _b.setFont(_f)
        _b.setFixedHeight(QtGui.QFontMetrics(_f).height() + 1)       # 2 行で帯の高さ(40px)に収まる
        _fs_ll.addWidget(_b, 0, QtCore.Qt.AlignLeft)
    _fs_lay.addWidget(_fs_links, 0)
    _fs_examples.clicked.connect(lambda _=False: win._act_2d_examples.trigger())
    _fs_drop.clicked.connect(lambda _=False: act_formats.trigger())
    win._first_steps_links = {"examples": _fs_examples, "drop": _fs_drop, "column": _fs_links}
    _fs_lay.addStretch(1)
    _fs_close = QtWidgets.QToolButton(); _fs_close.setText("✕")
    _fs_close.setToolTip("Hide these steps. Help ▸ First steps shows them again")
    _fs_lay.addWidget(_fs_close, 0, QtCore.Qt.AlignVCenter)
    first_steps.setMaximumHeight(40)
    ilay.insertWidget(0, first_steps)

    def _first_steps_dismissed():
        try:
            return str(_settings().value("ui/first_steps_dismissed", "0")) == "1"
        except Exception:                                   # noqa: BLE001 -- unreadable settings: show the steps
            return False

    def _close_first_steps(_=False):
        first_steps.hide()
        try:
            _write_settings({"ui/first_steps_dismissed": "1"}, what="first-steps preference")
        except Exception as exc:                            # noqa: BLE001
            _log_soft_failure("could not remember that the first steps were closed", exc)

    first_steps.setVisible(not _first_steps_dismissed())

    def _fs_fit_links():
        """帯の幅が、手順の文を切らずに作例・ファイルの列も置ける時だけ列を出す(入口のために手順の文を削らない)。"""
        m = _fs_lay.contentsMargins()
        parts = [_fs_title] + _fs_steps + [_fs_close]
        need = (m.left() + m.right() + sum(w.sizeHint().width() for w in parts)
                + _fs_lay.spacing() * len(parts))
        room = first_steps.width() >= need + _fs_links.sizeHint().width()
        if _fs_links.isVisibleTo(first_steps) != room:
            _fs_links.setVisible(room)
    win._fs_fit_links = _fs_fit_links

    class _FsFit(QtCore.QObject):
        def eventFilter(self, obj, ev):
            if ev.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show):
                _fs_fit_links()
            return False
    _fs_fit_filter = _FsFit(first_steps)
    first_steps.installEventFilter(_fs_fit_filter)
    _fs_close.clicked.connect(_close_first_steps)
    act_first_steps.triggered.connect(lambda _=False: first_steps.show())
    win._first_steps = first_steps
    win._first_steps_close = _fs_close

    display = QtWidgets.QComboBox()
    display.addItems(["gray", "region overlay", "shaded relief", "height (color)"]
                     + [c for c in imgio.COLORMAPS if c != "gray"])
    display.setToolTip("How to render the 2-D result: gray, region overlay (a region drawn "
                       "on the source image), a false-colour palette, shaded relief, or height")
    b_3d = _tbtn("cube", "Rotatable 3-D surface of the result (Ctrl+Alt+3)")
    b_loadb = _tbtn("open", "Load a second frame B for two-frame perception (flow / stereo)")
    percep_mode = QtWidgets.QComboBox(); percep_mode.addItems(list(PerceptionModel.MODES))
    percep_mode.setToolTip("Two-frame perception mode")
    b_percep = _tbtn("eye", "Run the selected perception mode on frames A + B", accent=True)
    dlay = QtWidgets.QVBoxLayout()
    drow = QtWidgets.QHBoxLayout()
    drow.addWidget(QtWidgets.QLabel("Display:")); drow.addWidget(display, 1); drow.addWidget(b_3d)
    prow = QtWidgets.QHBoxLayout()
    prow.addWidget(b_loadb); prow.addWidget(percep_mode, 1); prow.addWidget(b_percep)
    range_each = QtWidgets.QRadioButton("Auto per image")
    range_shared = QtWidgets.QRadioButton("Shared by compared images")
    range_manual = QtWidgets.QRadioButton("Manual")
    range_shared.setChecked(True)
    range_each.setToolTip(tr("Scale the display of each image to its own lowest and highest value"))
    range_shared.setToolTip(tr("Use one common display range for the images being compared, so their brightness can be compared"))
    range_manual.setToolTip(tr("Use the lo and hi values on the right as the display range"))
    range_lo = QtWidgets.QDoubleSpinBox(); range_hi = QtWidgets.QDoubleSpinBox()
    range_lo.setToolTip(tr("Lowest value of the display range (the dark end). Used with Manual"))
    range_hi.setToolTip(tr("Highest value of the display range (the bright end). Used with Manual"))
    for _spin, _value in ((range_lo, 0.0), (range_hi, 1.0)):
        _spin.setDecimals(6); _spin.setRange(-1e100, 1e100); _spin.setValue(_value)
        _spin.setEnabled(False)
    range_note = QtWidgets.QLabel("Display only. The source data is not changed")
    range_note.setProperty("hint", True); range_note.setWordWrap(True)
    range_warning = QtWidgets.QLabel(""); _themed_style(range_warning, "color:{warn};")
    range_warning.hide()
    # ★2026-11-13: one row of three radios + two spin boxes (range 1e100 -> a very wide minimum) made this
    #   panel at least ~700 px wide; shown in a 1024 px window it left 288 px for the image. Two rows.
    rrow = QtWidgets.QHBoxLayout(); rrow2 = QtWidgets.QHBoxLayout()
    for _widget in (range_each, range_shared, range_manual):
        rrow.addWidget(_widget)
    rrow.addStretch(1)
    for _widget in (QtWidgets.QLabel("lo"), range_lo, QtWidgets.QLabel("hi"), range_hi):
        rrow2.addWidget(_widget, 1 if isinstance(_widget, QtWidgets.QDoubleSpinBox) else 0)
    range_lo.setMinimumWidth(96); range_hi.setMinimumWidth(96)
    dlay.addLayout(drow); dlay.addLayout(rrow); dlay.addLayout(rrow2); dlay.addWidget(range_note)
    dlay.addWidget(range_warning); dlay.addLayout(prow)
    rv.addWidget(_group(QtWidgets, "DISPLAY & PERCEPTION", dlay))

    hist_view = QtWidgets.QLabel(); hist_view.setFixedHeight(64)
    # ★2026-11-13: a label with a pixmap is never narrower than the pixmap, so the panel could only grow
    #   (664 px minimum; 288 px left for the image in a 1024 px window). The width follows the panel.
    hist_view.setMinimumWidth(120); hist_view.setScaledContents(True)   # narrower than the pixmap: scale, do not clip
    hist_view.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
    _themed_style(hist_view, "background:{chrome}; border:1px solid {line}; border-radius:6px;")
    inspector = QtWidgets.QPlainTextEdit(); inspector.setReadOnly(True); inspector.setFixedHeight(150)
    inspector.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
    alay = QtWidgets.QVBoxLayout()
    hl = QtWidgets.QLabel("Histogram"); hl.setProperty("muted", True)
    il = QtWidgets.QLabel("Inspector (variable / image / region)"); il.setProperty("muted", True)
    alay.addWidget(hl); alay.addWidget(hist_view); alay.addWidget(il); alay.addWidget(inspector)
    rv.addWidget(_group(QtWidgets, "ANALYSIS", alay))

    # -- program / code editor (HDevelop program window) --------------------- #
    ProgEdit = _program_editor_class(QtWidgets, QtGui, QtCore)
    # IMAGE ops only for the HDevelop program parser / autocomplete / Operator-Help
    # picker: the general-algorithm tier is shown READ-ONLY in the browser (all_ops),
    # but it is a seq/scalar model that must not be a valid image-pipeline token — else
    # `op (a,b)` code would enter the pipeline via apply_program (which bypasses the
    # add_stage KeyError backstop) and Help would mislabel it as a knob-tunable op.
    op_names = [r["name"] for r in all_ops if r.get("backend") != "general"]
    _row_by_name = {r["name"]: r for r in all_ops if r.get("backend") != "general"}
    code_edit = ProgEdit(op_names, tip=lambda n: op_tooltip(_row_by_name[n]))
    code_edit.setToolTip("Edit the pipeline as HDevelop-style code: `op (a, b)` (or `op a b`), "
                         "`*`/`#` comments, and control flow `for N … endfor` / `if … else … endif`.\n"
                         "Type for autocomplete; click the gutter to toggle a breakpoint; Step / Run (timed).")
    # P-11 (2026-11-12): these hints named keys that are not bound here (Ctrl+Shift+Return, F10, and an F5 that
    # runs the whole pipeline) -- the keys that exist are Run all F5 / Step F6 / Reset Shift+F5 in the Run menu.
    c_run = _tbtn("play", "Run the Program as a pipeline: every line, timing each; stops at a breakpoint",
                  accent=True)
    c_cont = _tbtn("playplay", "Continue: resume from the execution line to the next "
                   "breakpoint / end (pause via breakpoints, resume here)")
    c_step = _tbtn("step", "Execute one more line and show its result")
    c_reset = _tbtn("reset", "Clear the run highlight and per-line timings")
    c_apply = _tbtn("apply", "Apply → parse the code and replace the pipeline")
    c_sync = _tbtn("sync", "Sync ← regenerate the code from the current pipeline")
    code_status = QtWidgets.QLabel("ready"); code_status.setProperty("hint", True)
    code_w = QtWidgets.QWidget(); cvl = QtWidgets.QVBoxLayout(code_w)
    cvl.setContentsMargins(4, 4, 4, 4); cvl.setSpacing(4)
    crow = QtWidgets.QHBoxLayout()
    for _cb in (c_run, c_cont, c_step, c_reset, c_apply, c_sync):
        crow.addWidget(_cb)
    crow.addStretch(1)
    cvl.addLayout(crow); cvl.addWidget(code_edit, 1); cvl.addWidget(code_edit.find_bar); cvl.addWidget(code_status)

    # -- variables & objects window (HDevelop variable window) --------------- #
    var_list = QtWidgets.QListWidget()
    var_list.setToolTip("Every pipeline variable: the input frame and each stage's output.\n"
                        "Select one to inspect it; the buttons display it in a graphics window.")
    var_inspect = QtWidgets.QPlainTextEdit(); var_inspect.setReadOnly(True)
    var_inspect.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
    v_disp = _tbtn("image", "Display the selected variable in a NEW graphics window")
    v_here = _tbtn("eye", "Display the selected variable in the CURRENT graphics window "
                   "(double-clicking the variable does the same)")
    var_w = QtWidgets.QWidget(); vvl = QtWidgets.QVBoxLayout(var_w)
    vvl.setContentsMargins(4, 4, 4, 4); vvl.setSpacing(4)
    vrow = QtWidgets.QHBoxLayout()
    vrow.addWidget(v_disp); vrow.addWidget(v_here); vrow.addStretch(1)
    vvl.addWidget(var_list, 1); vvl.addLayout(vrow); vvl.addWidget(var_inspect, 1)

    # -- watch expressions (debugger-style, user spec 2026-08-30: the variable window
    #    was "a bit weak") — arbitrary expressions re-evaluated live against the
    #    SELECTED variable on every selection / pipeline change. --
    watch_table = QtWidgets.QTableWidget(0, 2)
    watch_table.setHorizontalHeaderLabels(["expression", "value"])
    watch_table.horizontalHeader().setStretchLastSection(True)
    watch_table.verticalHeader().setVisible(False)
    watch_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    watch_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
    watch_table.setToolTip("Watch expressions, re-evaluated live against the SELECTED variable.\n"
                           "`v` = selected variable's value, `np` = numpy, `img` = input frame.\n"
                           "e.g.  v.mean()   np.percentile(v, 99)   (v > 0.5).sum()")
    watch_input = QtWidgets.QLineEdit()
    watch_input.setPlaceholderText("add watch…  (v = selected variable, np = numpy)")
    watch_input.setClearButtonEnabled(True)
    w_add = QtWidgets.QPushButton("+"); w_add.setFixedWidth(28)
    w_add.setToolTip("Add the expression as a watch (Enter in the box does the same)")
    w_del = QtWidgets.QPushButton("−"); w_del.setFixedWidth(28)
    w_del.setToolTip("Remove the selected watch row")
    wrow = QtWidgets.QHBoxLayout()
    wrow.addWidget(watch_input, 1); wrow.addWidget(w_add); wrow.addWidget(w_del)
    vvl.addLayout(wrow); vvl.addWidget(watch_table, 1)

    # ---- dockable tool windows (VS / HDevelop-style, all movable/floatable) ---- #
    def _mk_dock(title, widget, objname):
        d = QtWidgets.QDockWidget(title, win)
        d.setObjectName(objname)
        d.setWidget(widget)
        d.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable
                      | QtWidgets.QDockWidget.DockWidgetFloatable
                      | QtWidgets.QDockWidget.DockWidgetClosable)
        d.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        # NOTE: we deliberately keep Qt's native dock title (not an OS window frame).
        # Dragging the Qt title is what shows the drop-guide rectangles and lets a panel
        # be re-docked at any edge / tabbed / split. A native OS frame moves freely but
        # kills those drop guides. The title bar is made tall + grabbable via the QSS.
        return d

    dock_ops = _mk_dock("Operators", left, "dock_operators")
    dock_pipe = _mk_dock("Pipeline · Parameters", mid, "dock_pipeline")
    dock_disp = _mk_dock("Display · Analysis", right, "dock_display")
    dock_code = _mk_dock("Program (code)", code_w, "dock_program")
    dock_vars = _mk_dock("Variables & Objects", var_w, "dock_variables")
    proj_w = QtWidgets.QWidget()                      # 第 2 便: プロジェクト(フォルダ)のツリー。中身は build_panel が作る
    dock_project = _mk_dock("Project", proj_w, "dock_project")

    SyncView = _sync_view_class(QtWidgets, QtGui, QtCore)
    sync_group = ViewSyncGroup()                          # Stage in -> out panes + A / B panes (+ the main view, optionally)
    win._sync_group = sync_group

    cmp_w = QtWidgets.QWidget()
    _cl = QtWidgets.QVBoxLayout(cmp_w); _cl.setContentsMargins(6, 6, 6, 6)
    cmp_left, cmp_right = SyncView(), SyncView()
    sync_group.add(cmp_left); sync_group.add(cmp_right)
    cmp_ltitle, cmp_rtitle = QtWidgets.QLabel(""), QtWidgets.QLabel("")
    for _t in (cmp_ltitle, cmp_rtitle):
        _t.setProperty("muted", True)
    _crow = QtWidgets.QHBoxLayout()
    for _t, _pane in ((cmp_ltitle, cmp_left), (cmp_rtitle, cmp_right)):
        _col = QtWidgets.QVBoxLayout(); _col.addWidget(_t); _col.addWidget(_pane, 1)
        _crow.addLayout(_col, 1)
    cmp_summary = QtWidgets.QLabel("")
    cmp_summary.setWordWrap(True)
    cmp_summary.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
    _cl.addLayout(_crow, 1); _cl.addWidget(cmp_summary)
    dock_cmp = _mk_dock(tr("Stage in \u2192 out"), cmp_w, "dock_compare")

    # ---- Studio slice 3 B: the A / B dock (hidden by default) ---------------------------------- #
    ab_w = QtWidgets.QWidget()
    _abl = QtWidgets.QVBoxLayout(ab_w); _abl.setContentsMargins(6, 6, 6, 6)
    ab_ref = QtWidgets.QComboBox()                       # which pinned snapshot is "A"
    ab_ref.setToolTip(tr("which pinned snapshot to compare with the live result"))
    ab_mode = QtWidgets.QComboBox()
    for _key, _lbl in (("side", "side by side"), ("swipe", "swipe"), ("blink", "blink"), ("diff", "difference")):
        ab_mode.addItem(tr(_lbl), _key)
    ab_diff = QtWidgets.QComboBox()
    for _key, _lbl in (("absolute", "absolute"), ("signed", "signed"), ("ratio", "ratio")):
        ab_diff.addItem(tr(_lbl), _key)
    ab_swipe = QtWidgets.QSlider(QtCore.Qt.Horizontal)
    ab_swipe.setRange(0, 100); ab_swipe.setValue(50)
    ab_swipe.setToolTip(tr("drag: A on the left of the line, B on the right"))
    ab_blink = QtWidgets.QSpinBox()
    ab_blink.setRange(100, 5000); ab_blink.setSingleStep(50); ab_blink.setValue(500); ab_blink.setSuffix(" ms")
    ab_sync_main = QtWidgets.QCheckBox(tr("sync the main view too"))
    ab_mode.setToolTip(tr("How A and B are shown: side by side, a swipe line, blinking between them, or their difference"))
    ab_diff.setToolTip(tr("How the difference is computed: absolute, signed or ratio. Used when A / B shows the difference"))
    ab_blink.setToolTip(tr("Blink interval in milliseconds, used by the blink view"))
    ab_sync_main.setToolTip(tr("Make the main image zoom and pan together with the A and B images"))
    _abrow = QtWidgets.QHBoxLayout()
    for _w in (ab_ref, ab_mode, ab_diff, ab_swipe, ab_blink):
        _abrow.addWidget(_w)
    _abrow.addStretch(1); _abrow.addWidget(ab_sync_main)
    ab_a, ab_b = SyncView(), SyncView()
    sync_group.add(ab_a); sync_group.add(ab_b)
    ab_atitle, ab_btitle = QtWidgets.QLabel(""), QtWidgets.QLabel("")
    for _t in (ab_atitle, ab_btitle):
        _t.setProperty("muted", True)
    _abpanes = QtWidgets.QHBoxLayout()
    ab_cols = []                                         # one container per pane, so a hidden pane gives its room back
    for _t, _pane in ((ab_atitle, ab_a), (ab_btitle, ab_b)):
        _cw = QtWidgets.QWidget()
        _col = QtWidgets.QVBoxLayout(_cw); _col.setContentsMargins(0, 0, 0, 0)
        _col.addWidget(_t); _col.addWidget(_pane, 1)
        _abpanes.addWidget(_cw, 1)
        ab_cols.append(_cw)
    ab_info = QtWidgets.QLabel("")
    ab_info.setWordWrap(True); ab_info.setProperty("hint", True)
    ab_changes = QtWidgets.QListWidget()
    ab_changes.setMaximumHeight(110)
    ab_changes.setToolTip(tr("what changed since A"))
    ab_restore = QtWidgets.QPushButton("Restore A")
    ab_adopt = QtWidgets.QPushButton("Adopt B")
    ab_keep = QtWidgets.QPushButton("Keep both")
    ab_restore.setToolTip(tr("put A's pipeline back (one undo step)"))
    ab_adopt.setToolTip(tr("keep the current pipeline and drop A"))
    ab_keep.setToolTip(tr("keep A and pin the current result as a second snapshot (the oldest goes past two)"))
    _abbtn = QtWidgets.QHBoxLayout()
    for _w in (ab_restore, ab_adopt, ab_keep):
        _abbtn.addWidget(_w)
    _abbtn.addStretch(1)
    _chl = QtWidgets.QLabel(tr("What changed")); _chl.setProperty("muted", True)
    _abl.addLayout(_abrow); _abl.addLayout(_abpanes, 1); _abl.addWidget(ab_info)
    _abl.addWidget(_chl); _abl.addWidget(ab_changes); _abl.addLayout(_abbtn)
    dock_ab = _mk_dock(tr("A / B"), ab_w, "dock_ab")
    # Default layout (user-directed 2026-08-15): the IMAGE (central MDI) is the largest
    # surface, the Program (script code) is the second, and op selection + Variables /
    # Objects are compact panels ("small size", mostly floated / shown on demand).
    #   • Image = central, maximised → top-left, largest.
    #   • Program (code) = a wide BOTTOM strip (code wants width, not a narrow column) →
    #     second-largest; kept under the image only (setCorner) so it doesn't span the
    #     op/var column.
    #   • Operators / Variables & Objects / Pipeline·Params / Display·Analysis = a single
    #     narrow RIGHT column, tabbed → compact and out of the way.
    win.setCorner(QtCore.Qt.BottomLeftCorner, QtCore.Qt.BottomDockWidgetArea)
    win.setCorner(QtCore.Qt.BottomRightCorner, QtCore.Qt.RightDockWidgetArea)  # right col runs full height
    win.setCorner(QtCore.Qt.TopRightCorner, QtCore.Qt.RightDockWidgetArea)
    win.addDockWidget(QtCore.Qt.BottomDockWidgetArea, dock_code)    # Program = wide bottom strip (2nd largest)
    win.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock_ops)      # op selection = compact right column
    win.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock_vars)
    win.tabifyDockWidget(dock_ops, dock_vars)                       # Variables tabbed behind Operators
    win.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock_pipe)
    win.tabifyDockWidget(dock_ops, dock_pipe)                       # Pipeline·Params tabbed in
    win.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock_disp)
    win.tabifyDockWidget(dock_ops, dock_disp)                       # Display·Analysis tabbed in
    win.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock_cmp)
    win.tabifyDockWidget(dock_ops, dock_cmp)                        # Stage in -> out tabbed in
    win.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock_ab)
    win.tabifyDockWidget(dock_ops, dock_ab)                         # A / B tabbed in
    dock_ops.raise_()
    win.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dock_project)   # 第 2 便: 左側。既定は隠す(右の列と画像の比率を崩さない)
    dock_project.hide()
    # The inspection panels (Variables & Objects, Pipeline·Params, Display·Analysis) are
    # on-demand — the user keeps them undocked / shown only when needed — so they start
    # hidden and the image owns the workspace. Toolbar + Window ▸ Panels toggles bring
    # each back. Operators stays (compact) since it is the primary build tool.
    for _d in (dock_vars, dock_disp, dock_cmp, dock_ab):     # Pipeline·Parameters stays: its tab must be visible on first run (P-15)
        _d.hide()
    win.resizeDocks([dock_ops], [420], QtCore.Qt.Horizontal)        # narrow right column → image keeps the rest
    win.resizeDocks([dock_code], [300], QtCore.Qt.Vertical)         # wide bottom code strip = 2nd largest
    FIRST_RUN_IMAGE_RATIO = 0.60     # 初回の画像欄の縦の割合(画像欄 + コード欄 に対して)。★2026-11-12: 290px しか無く画像が切れた

    def _apply_first_run_ratio():
        """初回(保存済みレイアウト無し)だけ、画像欄を縦の約 60% にする。"""
        try:
            total = mdi.height() + dock_code.height()
            if total > 0 and dock_code.isVisible():
                win.resizeDocks([dock_code], [int(round(total * (1.0 - FIRST_RUN_IMAGE_RATIO)))], QtCore.Qt.Vertical)
            if dock_ops.isVisible():                  # 右の列も、build 時(窓の大きさが決まる前)の指定を、表示後の窓幅で取り直す
                win.resizeDocks([dock_ops], [min(420, max(320, int(win.width() * 0.36)))], QtCore.Qt.Horizontal)
        except RuntimeError:                  # 窓の破棄中
            pass
    win.apply_first_layout = _apply_first_run_ratio
    win._docks = {"operators": dock_ops, "pipeline": dock_pipe, "display": dock_disp,
                  "program": dock_code, "variables": dock_vars, "compare": dock_cmp, "ab": dock_ab,
                  "project": dock_project}
    # Work modes are view state only.  The central result is registered alongside
    # the real docks so the Qt-free preset model can describe focus and sizing.
    win._layout_panels = dict(win._docks)
    win._layout_panels["result"] = image_panel
    win._layout_state = studio_layout.LayoutState()
    win._applying_layout = False

    mode_bar = QtWidgets.QToolBar("Work modes", win)
    mode_bar.setObjectName("work_modes")
    mode_bar.setMovable(False); mode_bar.setFloatable(False)
    win.addToolBar(QtCore.Qt.TopToolBarArea, mode_bar)
    mode_group = QtGui.QActionGroup(win); mode_group.setExclusive(True)
    for _mode_id, _action in work_mode_actions.items():
        mode_group.addAction(_action)
    studio_panels.mode_switch(win, mode_bar, work_mode_actions)   # D01: one switch for the four work modes
    mode_bar.addSeparator(); mode_bar.addAction(studio_panels.glyph_action(win, act_focus_image, "image_focus"))
    mode_bar.addAction(studio_panels.glyph_action(win, act_find_panel, "find_panel"))

    def _save_layout_state():
        try:
            _write_settings({"studio/work_mode_layout": studio_layout.to_json(win._layout_state)},
                            what="work-mode layout")
        except Exception as exc:
            _log_soft_failure("could not save work-mode layout", exc)

    def _apply_layout_state():
        win._applying_layout = True
        try:
            for _panel, _dock in win._docks.items():
                _flags = win._layout_state.panels[_panel]
                _dock.setVisible(bool(_flags["visible"] and not _flags["collapsed"]))
            _mode = studio_layout.MODES[win._layout_state.mode]
            for _id, _action in work_mode_actions.items():
                _action.setChecked(_id == win._layout_state.mode)
            act_focus_image.setChecked(win._layout_state.focus_image)
            # Docks selected as "large" receive most of the relevant dock axis.
            _large = win._docks.get(_mode.large)
            if _large is not None and _large.isVisible():
                _orientation = (QtCore.Qt.Vertical if _mode.large == "program"
                                else QtCore.Qt.Horizontal)
                win.resizeDocks([_large], [max(600, win.width() * 2 // 3)], _orientation)
            elif _mode.large == "result":
                _shown = [d for d in win._docks.values() if d.isVisible()]
                if _shown:
                    win.resizeDocks(_shown, [max(180, win.width() // 5)] * len(_shown),
                                    QtCore.Qt.Horizontal)
        finally:
            win._applying_layout = False

    def set_work_mode(mode_id):
        win._layout_state = studio_layout.apply_mode(win._layout_state, mode_id)
        _apply_layout_state(); _save_layout_state()

    def toggle_focus_image(checked=None):
        want = (not win._layout_state.focus_image) if checked is None else bool(checked)
        if want != win._layout_state.focus_image:
            win._layout_state = studio_layout.toggle_focus_image(win._layout_state)
            _apply_layout_state(); _save_layout_state()

    def find_panel_dialog():
        old = getattr(win, "_panel_search_dialog", None)   # D20: one window; asked again, it comes forward
        try:
            if old is not None and old.isVisible():
                old.raise_(); old.activateWindow()
                return old
        except RuntimeError:
            pass
        dialog = QtWidgets.QDialog(win); dialog.setWindowTitle(tr("Find panel"))
        layout = QtWidgets.QVBoxLayout(dialog)
        query = QtWidgets.QLineEdit(); query.setPlaceholderText(tr("Type a panel name…"))
        found = QtWidgets.QListWidget(); layout.addWidget(query); layout.addWidget(found)
        def refill(text=""):
            found.clear()
            for panel in studio_panels.panel_order(win, studio_layout.find_panels(text)):   # D21: the bar's order
                item = QtWidgets.QListWidgetItem(win._docks[panel].windowTitle())
                item.setData(QtCore.Qt.UserRole, panel); found.addItem(item)
            if found.count():
                found.setCurrentRow(0)                     # Enter in the box opens the first one
            else:
                item = QtWidgets.QListWidgetItem(tr("No panel by that name"))
                item.setFlags(QtCore.Qt.NoItemFlags); found.addItem(item)
        def reveal(item):
            panel = item.data(QtCore.Qt.UserRole) if item is not None else None
            if panel is None:
                return
            if panel != "result":
                win._layout_state = studio_layout.set_override(
                    win._layout_state, panel, visible=True, collapsed=False)
                _apply_layout_state(); win._docks[panel].raise_(); _save_layout_state()
            dialog.accept()
        query.textChanged.connect(refill); found.itemActivated.connect(reveal)
        query.returnPressed.connect(lambda: reveal(found.currentItem()))
        win._localize(dialog)
        win._panel_search_refill = refill
        refill(); dialog.setWindowTitle(tr("Find panel")); dialog.resize(380, 300); query.setFocus(); dialog.show()
        win._panel_search_dialog = dialog
        return dialog

    for _mode_id, _action in work_mode_actions.items():
        _action.triggered.connect(lambda _checked=False, mid=_mode_id: set_work_mode(mid))
    act_focus_image.triggered.connect(toggle_focus_image)
    act_leave_focus.triggered.connect(lambda: toggle_focus_image(False))
    act_find_panel.triggered.connect(find_panel_dialog)
    win.addAction(act_leave_focus)
    for _panel, _dock in win._docks.items():
        def _record(visible, panel=_panel, dock=_dock):
            if win._applying_layout or win._layout_state.focus_image:
                return
            try:
                if win._closing or not win.isVisible():
                    return              # 窓ごと隠れた/閉じた由来の変化は利用者の選択ではない(P-01)
                _now_hidden = dock.isHidden()
            except RuntimeError:        # 窓の破棄中(C++ 側が先に消えた)
                return
            # visibilityChanged(False) は「タブの裏に回った」でも撃たれる(isHidden は False のまま)。
            # 利用者が閉じた/隠したのは dock が実際に hide された時だけ(P-01・P-15)。
            win._layout_state = studio_layout.set_override(
                win._layout_state, panel, visible=not _now_hidden, collapsed=False)
            _save_layout_state()
        _dock.visibilityChanged.connect(_record)
    win._set_work_mode = set_work_mode
    win._toggle_focus_image = toggle_focus_image
    win._find_panel_dialog = find_panel_dialog
    win._apply_layout_state = _apply_layout_state
    win._work_mode_actions = work_mode_actions
    # On-demand panels + less-common actions live behind ONE small popup menu button
    # (per user direction: prefer popup menus, keep buttons small) instead of a row of
    # wide toggles. Each panel toggle's text is the panel name; checking it shows it.
    tb.addSeparator()
    _more_menu = QtWidgets.QMenu("More", win)
    win._more_menu = _more_menu                          # retain (shiboken ownership)
    _panels_sub = QtWidgets.QMenu("Panels", _more_menu); win._more_menu_panels = _panels_sub
    for _d in (dock_vars, dock_disp, dock_pipe, dock_cmp, dock_ab, dock_ops, dock_code, dock_project):
        _panels_sub.addAction(_d.toggleViewAction())
    _more_menu.addMenu(_panels_sub)
    _more_menu.addSeparator()
    for _a in (act_palette, act_holdout, act_samples, act_op_help, act_shortcuts, act_about):
        _more_menu.addAction(_a)
    # 「?」= AI に聞く(2026-11-30)。ヘルプの入口(⋮ の中)の隣に置く。QAction を帯に載せず _tbtn にする
    # (帯に載る QAction のボタンは 8 個: キーの門 D123 が数える)。押すと act_ask と同じ窓。
    b_ask = _tbtn("ask", "Ask an AI — hand a question about a task, an operator, an error or the Program "
                         "to your own AI assistant")
    b_ask.setObjectName("ask_ai_button")
    b_ask.clicked.connect(lambda _=False: act_ask.trigger())
    tb.addWidget(b_ask); win._ask_button = b_ask
    b_more = _tbtn("more", "More — panels, command palette, help", menu=_more_menu)
    tb.addWidget(b_more)

    # ---- central graphics workspace: the primary image window ------------------ #
    gsub = mdi.addSubWindow(image_panel)
    gsub.setWindowTitle("Graphics 1")
    gsub.setObjectName("graphics_sub_1")
    win._graphics_windows.append(gsub)

    # The primary graphics sub-window is the HDevelop-style *resident* window: it
    # hosts the always-present image view AND the global Load/Demo/Save/Zoom
    # controls, so it must never be closed — closing it would destroy those
    # controls and blank the display (and a queued action-sync would then poke at
    # freed QPushButtons). An event filter vetoes its Close event, covering every
    # path: the sub-window close button, its system-menu "Close", and Ctrl+W.
    # Extra windows opened via new_graphics_window stay freely closable.
    class _ResidentCloseGuard(QtCore.QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.Close:
                ev.ignore()
                flash("the primary graphics window stays open (resident view)")
                return True
            return False
    _resident_guard = _ResidentCloseGuard(win)
    gsub.installEventFilter(_resident_guard)
    win._resident_guard = _resident_guard          # keep a Python owner (shiboken)
    win._primary_gsub = gsub

    # HDevelop "current window" model: every graphics window has a stable handle
    # number (never reused), and there is always exactly one *current* window —
    # the target for a variable double-click / Run once, like dev_set_window +
    # dev_display. It defaults to the resident primary window and follows the
    # active MDI sub-window as the user clicks between windows.
    gsub._fs_handle = 1
    win._gfx_handle_seq = 1
    win._current_gfx = gsub

    def new_graphics_window(pixmap=None, title=None, widget=None):
        """Open another graphics window (HDevelop allows several). Shows a snapshot
        of the current display by default, or a supplied pixmap (e.g. a variable),
        or embeds *widget* (a Viewer3D — the 3-D viewer rides the SAME window
        numbering, cap and dev_set_window machinery as the 2-D windows).
        Capped by set_system('max_graphics_windows') — at the cap, no new window is
        opened (flash + returns None), so a looping program cannot flood the MDI."""
        alive = [s for s in win._graphics_windows if s in mdi.subWindowList()]
        cap = int(state["system"].get("max_graphics_windows", 256))
        if len(alive) >= cap:
            flash("graphics window limit reached (%d) — close one, or raise it via "
                  "set_system('max_graphics_windows', n)" % cap)
            return None
        win._gfx_handle_seq += 1
        h = win._gfx_handle_seq
        if widget is not None:
            gv = widget
        else:
            gv = ImageView(tools=True)          # Fit · 1:1 · ± · Save strip + right-click menu
            gv.save_cb = _save_secondary_view
            try:
                gv.set_pixmap(pixmap if pixmap is not None else view._item.pixmap())
                gv.fit()
            except Exception:
                pass
        sub = mdi.addSubWindow(gv)
        sub._fs_handle = h
        sub.setWindowTitle(title or ("Graphics %d" % h))
        sub.resize(440, 360)
        sub.show()
        studio_panels.adopt_image_strip(win, gv, "graphics_%d" % h)   # its strip turns / scrolls like every panel's
        _loc = getattr(win, "_localize", None)    # (2026-11-15, D30) its tools speak the UI language and follow
        if _loc is not None and widget is None:   # a later switch (the window's language pass knows them)
            _loc(gv)
        win._graphics_windows.append(sub)
        win._current_gfx = sub                     # a freshly opened window becomes current
        _update_current_indicator()
        win._flash and win._flash("opened %s" % sub.windowTitle())
        return sub
    win._new_graphics_window = new_graphics_window

    # -- current-window helpers (which ImageView does "display" write to) ------- #
    def _graphics_view_of(sub):
        """The ImageView a graphics sub-window draws into. The primary window nests
        its view inside image_panel (return the shared `view`); every extra window
        *is* an ImageView."""
        if sub is win._primary_gsub:
            return view
        w = sub.widget() if sub is not None else None
        return w if isinstance(w, ImageView) else None

    def _current_view():
        """The ImageView of the current window, healing a stale pointer back to the
        resident primary window if the current one was closed."""
        sub = win._current_gfx
        if sub is None or sub not in win._graphics_windows:
            win._current_gfx = win._primary_gsub
            return view
        v = _graphics_view_of(sub)
        return v if v is not None else view

    def _current_handle():
        sub = win._current_gfx
        if sub is None or sub not in win._graphics_windows:
            return 1
        return getattr(sub, "_fs_handle", 1)

    def _update_current_indicator():
        lbl = getattr(win, "_current_label", None)
        if lbl is not None:
            lbl.setText(tr("current: Graphics %d") % _current_handle())

    def _set_current_gfx(sub):
        """Follow the active MDI sub-window: clicking a graphics window makes it the
        current target (HDevelop dev_set_window)."""
        if sub is not None and sub in win._graphics_windows:
            win._current_gfx = sub
            _update_current_indicator()

    # a small permanent status-bar readout of the current window's handle
    win._current_label = QtWidgets.QLabel("current: Graphics 1")   # English baseline; _update_current_indicator re-writes it per language
    win._current_label.setProperty("hint", True)
    win.statusBar().addPermanentWidget(win._current_label)
    # a permanent indicator when display updates are OFF, so a frozen display never
    # reads as a broken one (HDevelop dev_update_off state).
    win._update_label = QtWidgets.QLabel("")
    _themed_style(win._update_label, "QLabel{{color:{warn};}}")      # display updates OFF = caution
    win.statusBar().addPermanentWidget(win._update_label)
    mdi.subWindowActivated.connect(_set_current_gfx)
    win._current_view = _current_view
    win._current_handle = _current_handle
    win._set_current_gfx = _set_current_gfx

    # ---- Window menu: 3 submenus (Panels / Graphics windows / Layout) ----------- #
    # Consolidated so the menu is a short, scannable list of groups, not a flat wall
    # of ~15 items (the v18.6 overload the user flagged). Panels/Graphics filled here;
    # Float/Detach/Layout items are appended to these same submenus further below.
    act_newgfx = _act("New graphics window", "Ctrl+G", "Open another image / result window")
    act_tile = _act("Tile graphics windows", None, "Tile the open graphics windows")
    act_cascade = _act("Cascade graphics windows", None, "Cascade the open graphics windows")
    act_reset_layout = _act("Reset panel layout", None, "Restore the default tool-panel layout")
    menu_panels = _menu(menu_windows, "Panels", "panels")
    for _d in (dock_ops, dock_pipe, dock_disp, dock_code, dock_vars, dock_project):
        menu_panels.addAction(_d.toggleViewAction())
    menu_panels.addSeparator()             # Float all/Dock all + per-panel Float appended below
    menu_graphics = _menu(menu_windows, "Graphics windows", "graphics")
    menu_graphics.addAction(act_newgfx)
    menu_graphics.addSeparator()
    menu_graphics.addAction(act_tile); menu_graphics.addAction(act_cascade)
    menu_graphics.addSeparator()           # Detach/Reattach appended below
    win._dock_menu = menu_panels           # later milestones append their docks here
    win._menu_panels = menu_panels
    win._menu_graphics = menu_graphics
    act_newgfx.triggered.connect(lambda: new_graphics_window())
    act_tile.triggered.connect(mdi.tileSubWindows)
    act_cascade.triggered.connect(mdi.cascadeSubWindows)

    def reset_layout():
        studio_panels.reset_layout(win, _settings())     # the first-run arrangement: image + code
    def reset_layout_asked(_=False):
        if not confirm_action(win, tr("Reset panel layout"),
                              tr("The panels go back to the default arrangement. The arrangement you have now is "
                                 "lost unless it was saved as a layout (Window ▸ Layout ▸ Save)."),
                              tr("Reset the layout")):
            return
        reset_layout()
    act_reset_layout.triggered.connect(reset_layout_asked)
    win._reset_layout = reset_layout
    win._reset_layout_asked = reset_layout_asked
    state = {"result": None, "raw": None, "view_raw": False, "reordering": False,
             "dirty": False, "code_dirty": False, "errors": [], "perception_error": None,
             "run_once_available": False,
             "program_error": None, "structured_errors": [], "stage_lines": None,
             "renders": 0, "image_path": None, "input_sample": "__demo__" if _starts_on_demo else None,
             "pipe_path": None, "input_pending": None,
             "roi": None,                    # (x0, y0, x1, y1) region of interest of the main view (Shift + drag), or None
             # HDevelop dev_update_{window,var,pc,time}: whether the graphics window,
             # variable window, execution cursor and per-line timings auto-update during
             # editing/execution. Turn off to make many edits (or a heavy run) without the
             # display cost; turning back on refreshes to the current state (as HDevelop
             # updates when execution stops). See docs/HDEVELOP_DEV_OPS.md.
             "dev_update": {"window": True, "var": True, "pc": True, "time": True},
             # HALCON set_system-style global config (Tools > System settings): OpenCV
             # worker threads (thread_num, affects interactive op speed) and a SOFT
             # per-stage operator timeout in ms (0 = off; a slow stage is flagged — native
             # ops cannot be hard-interrupted, same honest limit as fsruntime). Fullseye's
             # runtime error mode is always fail-closed. See docs/HDEVELOP_DEV_OPS.md (F).
             "system": {"threads": 0, "operator_timeout_ms": 0,
                        # 開ける graphics window の上限(dev_open_window / Ctrl+G / 変数表示の
                        # 全経路に効く fail-closed ガード。System settings 画面か
                        # set_system('max_graphics_windows', N) で変更可)
                        "max_graphics_windows": 256},
             # HDevelop dev_set_draw / dev_set_color / dev_set_line_width: how a region
             # result is drawn over the source in the 'region overlay' display mode.
             "draw": {"mode": "fill", "color": (0.96, 0.62, 0.14), "line_width": 1, "alpha": 0.5}}

    def _settings_failure(reason):
        """設定の永続化失敗をこの窓に残す。Keep and flash the active window's settings failure."""
        state["settings_error"] = reason
        flash(reason)

    studio_settings.set_failure_reporter(_settings_failure)
    pmodel = PerceptionModel()

    # -- behaviour --
    def selected_index():
        return stage_list.currentRow()

    def mark_dirty():
        """Record that the in-memory pipeline no longer matches anything on disk."""
        state["dirty"] = True
        _set_title()

    def _pipeline_saved_form():
        """処理手順のうち、ファイルに保存され、利用者が変えられる物: 段(名前・a・b・バイパス)・dev_* / set_system
        の行・固定した結果(``model.to_dict()`` の stages / directives / pinned と同じ中身。入力の参照は含めない)。"""
        return ([[st[0], st[1], st[2], _is_bypassed(st)] for st in model.stages],
                list(model.directives), [p.to_dict() for p in model.pins])

    def _pipeline_unsaved():
        """段に、保存していない変更があるか。

        ★2026-11-13(初回起動の点検 M10): 見本を読んだだけ(読んだ時のまま)なら無い事にする —— 見本の後に
        別の見本を選ぶ・終了するたびに「破棄しますか」と聞かれていた。読んだ時の形は ``state["sample_stages"]`` に覚える。

        ★2026-11-15(PR #316 の独立レビュー 2 本): 比べるのは保存される形の全部(``_pipeline_saved_form``)。段の名前・
        a・b だけを比べていた為、見本の後の段のバイパス・dev_* の行の Apply・Pin as A が「見本のまま」と見なされ、
        聞かずに捨てられた。保存・ファイルから開いた後は、ファイルが基準(覚えた形は捨てる)。"""
        if not (state.get("dirty") and model.stages):
            return False
        pristine = state.get("sample_stages")
        return not (pristine is not None and _pipeline_saved_form() == pristine)

    def _set_title():
        """Window title = <pipeline>* — <image> — Fullseye Studio (star = unsaved)."""
        pp = state.get("pipe_path"); ip = state.get("image_path")
        star = "*" if _pipeline_unsaved() else ""
        seg = (os.path.basename(pp) if pp else "untitled") + star
        _pm = getattr(win, "_pymode", None)
        _pseg = _pm.title_segment() if _pm is not None else None
        if _pseg:                                                # Python のモード: 開いているプログラムと未保存の印
            seg = _pseg
        if ip:
            seg += " — " + os.path.basename(ip)
        _pj = getattr(win, "_project", None)
        _pr = _pj["root"]() if _pj else None
        if _pr:                                                  # 第 2 便: どのプロジェクトを見ているかが題に出る
            seg += " — " + tr("Project") + ": " + (os.path.basename(_pr.rstrip("\\/")) or _pr)
        win.setWindowTitle(seg + " — Fullseye Studio")
    win._set_title = _set_title

    def report_error(title, text, *, op_name=None, stage_index=None, inputs=None,
                     show_modal=True, open_path=None):
        """Surface a recoverable failure: status bar + a modal via ERROR_HOOK.

        Also appended to ``state['errors']`` so a headless test can assert on it
        without stubbing the dialog."""
        state["errors"].append((title, str(text)))
        exc = text if isinstance(text, BaseException) else RuntimeError(str(text))
        info = studio_errors.explain_failure(
            exc, op_name=op_name, stage_index=stage_index, inputs=inputs, open_path=open_path)
        info["_traceback"] = ("".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                              if isinstance(text, BaseException) else str(text))
        info["_source_title"] = title
        state["structured_errors"].append(info)
        _note_reported_failure(info)
        flash(studio_errors.localize(info["title"], _UI_LANG.get("code", "en")))
        try:
            refresh_problems(model.cached_step_states())
        except NameError:                         # only possible during early window construction
            pass
        if show_modal:
            try:
                ERROR_HOOK(win, tr(title), studio_errors.format_failure(       # 題も UI の言語で(M9)
                    info, _UI_LANG.get("code", "en")))
            except Exception:             # a stubbed/absent dialog must never crash us
                pass
    win._report_error = report_error

    def _note_reported_failure(info, line=None):
        """「AI に聞く」の「いまのエラー」の候補: いちばん新しく知らせた失敗(``_seq`` = 起きた順番、``_line`` = Program 欄の行。
        分かる時だけ)と、その時の入力の画像(差し替えたら外す。画像は 1 枚だけ覚える: 失敗の記録ごとには持たない)。
        Problems 欄の行(structured_errors)は別で、消えない。"""
        info["_seq"], info["_line"] = _next_error_seq(), line
        state["ask_failure"], state["ask_failure_input"] = info, model.image

    def _forget_reported_failure():
        """新しい実行を始めた・ファイルを開けた / 保存できた・入力を差し替えた: それより前に知らせた失敗は、もう
        「いまのエラー」ではない(★2026-11-30 公開前の独立レビュー M1: 1 時間前の保存の失敗が、直した後も「いまのエラー」
        として相談文に貼られていた)。この後で失敗すれば、それが新しい「いまのエラー」になる。"""
        state["ask_failure"] = state["ask_failure_input"] = None

    def _unsaved_work():
        """``(pipe_dirty, code_dirty, ed_dirty, parts)``: 保存していない物と、それを言う句(UI の言語)。"""
        pipe_dirty = _pipeline_unsaved()
        code_dirty = bool(state.get("code_dirty"))
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active and _pm.pipe_dirty:
            code_dirty = True                 # Python のモードにいる間、未適用のパイプラインの文面は別の文書に残っている
        # Python Editor の未保存タブも数える(アプリ終了経路のデータ損失防止)。
        # Count unsaved Python-Editor tabs too — the app-quit path must not
        # silently discard them (only per-tab close prompted before this fix).
        ed_dirty = 0
        pe = state.get("pyedit")            # QObject の動的 getattr は閉じる途中に呼ばない
        if pe is not None:
            tabs = pe.get("tabs")
            if tabs is not None:
                ed_dirty = sum(1 for i in range(tabs.count())
                               if getattr(tabs.widget(i), "_dirty", False))
        parts = []
        if pipe_dirty:
            parts.append(_fmt_or_english(tr("%d unsaved stage(s)"), "%d unsaved stage(s)", len(model.stages)))
        if code_dirty:
            parts.append(tr("unapplied Program edits"))
        if ed_dirty:
            parts.append(_fmt_or_english(tr("%d unsaved editor tab(s)"), "%d unsaved editor tab(s)", ed_dirty))
        return pipe_dirty, code_dirty, ed_dirty, parts

    def _unsaved_sentence(what, parts):
        return _fmt_or_english(tr("%s has %s."), "%s has %s.",
                               tr(what[:1].upper() + what[1:]), tr(" and ").join(parts))

    def confirm_discard(title, what="the current pipeline"):
        """True if it is OK to throw away unsaved work — unsaved pipeline stages OR
        unapplied Program-editor edits (Codex #9). When neither is pending, no prompt.
        The title and the sentence are in the UI language (2026-11-13, M9)."""
        _pipe, _code, _ed, parts = _unsaved_work()
        if not parts:
            return True
        return bool(CONFIRM_HOOK(win, tr(title), _unsaved_sentence(what, parts) + "\n" + tr("Discard them?")))

    def close_guard():
        """終了の確認(★2026-11-13、初回起動の点検 M10): 保存して閉じる / 保存せずに閉じる / キャンセル(既定)。

        「保存して閉じる」は段が未保存で、ほかに未保存の物(Program の未適用の編集・エディタのタブ)が無い時だけ出す
        (保存できるのは処理手順だけなので、ほかの物を黙って失わない)。保存の窓を取り消したら閉じない。"""
        pipe_dirty, code_dirty, ed_dirty, parts = _unsaved_work()
        if not parts:
            return True
        can_save = bool(pipe_dirty and not code_dirty and not ed_dirty)
        text = (_unsaved_sentence("the current pipeline", parts) + "\n"
                + (tr("Save the pipeline before closing?") if can_save else tr("Close without saving them?")))
        answer = CLOSE_CONFIRM_HOOK(win, tr("Quit Fullseye Studio"), text, can_save)
        if answer == "save" and can_save:
            save_pipe()
            return not _pipeline_unsaved()
        return answer == "discard"

    _icon_cache = {}
    _KIND_GLYPH = {"table": "\u25a6", "feature": "#", "series": "~", "array": "\u25a3", "contour": "\u2307",
                   "other": "\u00b7"}

    def _glyph_icon(glyph, tone):
        """A neutral placeholder / kind icon of the thumbnail size (cached by glyph and colour)."""
        key = (glyph, tone)
        ic = _icon_cache.get(key)
        if ic is None:
            tw, th = _STAGE_THUMB
            pm = QtGui.QPixmap(tw, th)
            pm.fill(QtGui.QColor(_C("bg1")))
            pt = QtGui.QPainter(pm)
            pt.setPen(QtGui.QColor(tone))
            f = pt.font(); f.setPointSize(13); pt.setFont(f)
            pt.drawText(pm.rect(), QtCore.Qt.AlignCenter, glyph)
            pt.end()
            ic = _icon_cache[key] = QtGui.QIcon(pm)
        return ic

    def _thumb_icon(arr):
        """A QIcon from the model's small uint8 RGB thumbnail, centred on a fixed-size canvas so the rows align."""
        a = np.ascontiguousarray(arr)
        h, w = a.shape[:2]
        qi = QtGui.QImage(a.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()
        tw, th = _STAGE_THUMB
        pm = QtGui.QPixmap(tw, th)
        pm.fill(QtGui.QColor(_C("bg1")))
        pt = QtGui.QPainter(pm)
        pt.drawImage((tw - w) // 2, (th - h) // 2, qi)
        pt.end()
        return QtGui.QIcon(pm)

    def update_stage_icons():
        """Put each stage row's thumbnail / placeholder from the model's stage cache.

        Reads only what is cached (``model.stage_preview``): it never computes a stage. A stage with
        a valid result shows its small picture; one never computed shows the neutral 'not computed'
        icon; one computed earlier with other knobs shows 'recompute needed' instead of an old picture."""
        stage_list.setIconSize(QtCore.QSize(*_STAGE_THUMB))
        for i in range(min(stage_list.count(), len(model.stages))):
            it = stage_list.item(i)
            try:
                pv = model.stage_preview(i)
            except Exception:
                continue
            base = it.data(QtCore.Qt.UserRole + 1) or ""
            if pv["status"] == "ready":
                th = pv["thumb"]
                it.setIcon(_thumb_icon(th) if th is not None
                           else _glyph_icon(_KIND_GLYPH.get(pv["kind"], "\u00b7"), _C("accent")))
                it.setToolTip(base)
            elif pv["status"] == "stale":
                it.setIcon(_glyph_icon("\u21bb", _C("warn")))
                it.setToolTip(_pair("再計算が必要", "recompute needed") + "\n\n" + base)
            elif pv["status"] == "evicted":
                th = pv["thumb"]                       # still current: only the full array was dropped
                it.setIcon(_thumb_icon(th) if th is not None else _glyph_icon("\u25cc", _C("muted")))
                it.setToolTip((_pair("値は予算で解放", "evicted (budget): the picture is current, the array is recomputed on demand")
                               if _UI_LANG["code"] != "ja" else
                               "値は予算で解放: 絵は最新のまま。配列は必要になったとき計算し直す") + "\n\n" + base)
            else:
                it.setIcon(_glyph_icon("\u2026", _C("muted")))
                it.setToolTip(tr("not computed") + "\n\n" + base)
            it.setData(QtCore.Qt.UserRole + 2, pv["status"])
    win._update_stage_icons = update_stage_icons

    def _refresh_rows_after_live_render():
        """段の欄を、直前に同期で描いた結果(モデルのキャッシュ)に合わせる。選択・コード欄・つまみは触らない。"""
        i = selected_index()
        refresh_stage_list(select=i if 0 <= i < len(model.stages) else None, sync_code=False, sync_ui=False)

    def refresh_stage_list(select=None, sync_code=True, sync_ui=True):
        """Rebuild the stage rows (and the Problems panel).

        Never renders the image: the row is selected with the list's signals still
        blocked and the knob panel is synced explicitly, so every caller renders
        exactly once afterwards instead of twice (once via currentRowChanged and
        once via its own show_result())."""
        state["reordering"] = True                    # suppress the drag-reorder handler
        stage_list.blockSignals(True)
        stage_list.clear()
        # CACHE ONLY (Studio slice 2): rebuilding the list never runs a stage. Computation
        # happens from run / step / the settled knob drag / the main view, as before; a row
        # whose stage has no valid cached result says so ("not computed" / "recompute needed").
        try:
            states = model.cached_step_states()
        except Exception as e:                        # summaries lost -> say so, don't blank
            states = []
            state["errors"].append(("step summaries unavailable", str(e)))
            flash("step summaries unavailable: %s" % truncate(e, 100))
        times = model.cached_times()
        mems = model.stage_memory()                   # idea 114: bytes held per stage (None = not held)
        marks = model.stage_marks()                   # which stages were recomputed since the last refresh
        model.acknowledge()
        validity_rows = []
        for i, (name, a, b) in enumerate(model.stages):
            byp = _is_bypassed(model.stages[i])
            st = (states[i]["state"] if i < len(states) else None) or {}
            pstatus = states[i]["status"] if i < len(states) else "uncomputed"
            if st:
                summ = step_summary(st)
            elif pstatus == "stale":
                summ = _pair("再計算が必要", "recompute needed")
            elif pstatus == "evicted":
                summ = _pair("値は予算で解放", "evicted (budget): recomputed on demand") \
                    if _UI_LANG["code"] != "ja" else "値は予算で解放: 必要になったとき計算し直す"
            else:
                summ = tr("not computed")
            ms = times[i] if (i < len(times) and st) else None
            tstr = ("  ·  %.1f ms" % ms) if isinstance(ms, (int, float)) else ""
            mem = mems[i] if (i < len(mems) and st) else None
            tstr += ("  ·  %.1f MB" % (mem / (1024.0 * 1024.0))) if isinstance(mem, int) else ""
            mk = marks[i] if (i < len(marks) and st) else "pending"
            cstr = {"computed": "  ·  ⟳ calc", "cached": "  ·  ↺ cache"}.get(mk, "")
            warn = st.get("valid") is False
            wstr = "  ·  ⚠" if warn else ""
            it = QtWidgets.QListWidgetItem(
                f"{i + 1}. {name} ({stage_knob_text(name, a, b)})  ->  {summ}{tstr}{cstr}{wstr}"
                + ("  \u00b7  \u2937 bypass" if byp else ""))
            it.setData(QtCore.Qt.UserRole, i)         # model index, for drag-reorder mapping
            row = _op_row(name)
            it.setToolTip(op_tooltip(row) if row else name)
            if warn:                                  # ran, but the result needs a look (a warning, not an error)
                why = "; ".join(st.get("reasons", []))
                it.setForeground(QtGui.QColor(_C("warn")))
                it.setToolTip("⚠ result needs review: %s\n(Studio only reports this; the result is shown as computed.)\n\n%s"
                              % (why, it.toolTip()))
                validity_rows.append({"index": i, "op": name, "severity": "warning", "glyph": "⚠",
                                      "message": why})
            if st.get("kind") == "error":             # mark a stage that raised at runtime: the ERROR colour
                it.setForeground(QtGui.QColor(_C("err")))
                it.setToolTip("runtime error: " + truncate(st.get("message", "")))
            if byp:                                   # switched off: greyed + struck through, still in its place
                _f = it.font(); _f.setStrikeOut(True); it.setFont(_f)
                it.setForeground(QtGui.QColor(_C("muted")))
                it.setToolTip(tr("bypassed: this stage passes its input through unchanged (Ctrl+B switches it on again)")
                              + "\n\n" + it.toolTip())
            it.setData(QtCore.Qt.UserRole + 1, it.toolTip())    # the row's own tooltip; icons add a status line
            stage_list.addItem(it)
        state["validity_rows"] = validity_rows
        update_stage_icons()
        if stage_list.count() == 0:                     # onboarding: guide the empty state
            hint = QtWidgets.QListWidgetItem(
                "— empty — double-click an operator, or drop an image/.json here, to start —")
            hint.setFlags(QtCore.Qt.NoItemFlags)        # non-selectable hint
            hint.setForeground(QtGui.QColor(_C("muted")))
            stage_list.addItem(hint)
        if select is not None and 0 <= select < len(model.stages):
            stage_list.setCurrentRow(select)           # still blocked -> no extra render
        stage_list.blockSignals(False)
        state["reordering"] = False
        refresh_problems(states)
        if sync_ui:                                   # (live row refresh while a knob is dragged: leave the knob widgets alone)
            _ops_follow_upstream()                    # the insertion point's upstream sort may have changed
            sync_stage_ui()
        if sync_code:                                 # (a run keeps the editor's cursor / timings: sync_code=False)
            getattr(win, "_code_sync", lambda: None)()   # keep the program (code) view in sync

    def refresh_problems(states=None):
        """Populate the Problems list: static validation (unknown op / sort mismatch,
        via engine.diagnose_stages) + runtime errors (a stage that raised) + the last
        perception failure (which used to be a status-bar flash you could easily miss)."""
        problems_list.clear()
        syntax_rows = state.get("program_syntax_errors") or []      # Program の構文エラー(行つき)。先頭に並べる
        for ln_, msg_ in syntax_rows:
            it = QtWidgets.QListWidgetItem("\u2715 " + truncate(msg_, 200))
            it.setData(QtCore.Qt.UserRole, -1)
            it.setData(QtCore.Qt.UserRole + 20, ln_)                # 押すとその行へカーソルが移る
            it.setForeground(QtGui.QColor(AMBER))
            problems_list.addItem(it)
        pending_input = state.get("input_pending")
        held_input = pending_input.get("held") if pending_input else None
        pending_text = (tr("This image differs from the one saved with the pipeline") if held_input else
                        tr("The saved input is not loaded yet. Choose how Studio should continue."))
        input_confirm_label.setText(pending_text)
        input_confirm_bar.setVisible(bool(pending_input))
        input_confirm_buttons["adopt"].setVisible(bool(held_input))
        if pending_input:
            it = QtWidgets.QListWidgetItem(pending_text)
            it.setData(QtCore.Qt.UserRole, -1)
            it.setForeground(QtGui.QColor(_C("warn")))
            problems_list.addItem(it)
        _act_idx = [k for k, st in enumerate(model.stages) if not _is_bypassed(st)]
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:
            return                                         # ★2026-11-13 Python のモード: 段の列の検査は出さない(正本でない)
        if len(_act_idx) == len(model.stages):
            probs = list(engine.diagnose_stages(model.stages))     # static checks
        else:                                                      # a bypassed stage is not part of the chain
            probs = [dict(p, index=_act_idx[p["index"]]) if 0 <= p.get("index", -1) < len(_act_idx) else p
                     for p in engine.diagnose_stages([model.stages[k] for k in _act_idx])]
        if states:
            # ★2026-11-12(B-2): 段の型違いは静的な検査と実行時の例外の両方が同じ内容を言い、Problems に 2 行並んでいた。
            #   静的な誤りのある段は、その行(より具体的)だけを残す。
            _static_bad = {p["index"] for p in probs if p["severity"] == "error"}
            for s in states:                                    # runtime errors
                if (s.get("state") or {}).get("kind") == "error" and s["index"] not in _static_bad:
                    probs.append({"index": s["index"], "op": s["op"], "severity": "error",
                                  "message": "runtime: " + truncate(s["state"].get("message", ""))})
        if states is not None:
            probs.extend(state.get("validity_rows", []))        # ran-but-needs-review: ⚠, distinct from ✕
        probs.sort(key=lambda p: (p["index"], 0 if p["severity"] == "error" else 1))
        for p in probs:
            mark = p.get("glyph") or ("✕" if p["severity"] == "error" else "!")
            it = QtWidgets.QListWidgetItem("%s stage %d (%s): %s"
                                           % (mark, p["index"] + 1,
                                              truncate(p.get("op", "?"), 40),
                                              truncate(p["message"])))
            it.setData(QtCore.Qt.UserRole, p["index"])
            it.setForeground(QtGui.QColor(_C("err") if p["severity"] == "error" else _C("warn")))
            problems_list.addItem(it)
        perr = state.get("perception_error")
        if perr:
            it = QtWidgets.QListWidgetItem("✕ perception (%s): %s" % (perr[0], truncate(perr[1])))
            it.setData(QtCore.Qt.UserRole, -1)
            it.setForeground(QtGui.QColor(_C("err")))
            problems_list.addItem(it)
        rerr = state.get("program_error")                       # last Program Run/Step/Continue failure
        if rerr:
            it = QtWidgets.QListWidgetItem("✕ program run: stage %d (%s): %s"
                                           % (rerr[0] + 1, truncate(rerr[1], 40), truncate(rerr[2])))
            it.setData(QtCore.Qt.UserRole, rerr[0])
            it.setForeground(QtGui.QColor(_C("err")))
            problems_list.addItem(it)
        notes = state.get("input_notes") or []
        for msg in notes:                                       # saved-input reference could not be matched cleanly
            it = QtWidgets.QListWidgetItem("⚠ input: %s" % truncate(msg, 160))
            it.setData(QtCore.Qt.UserRole, -1)
            it.setForeground(QtGui.QColor(_C("warn")))
            problems_list.addItem(it)
        pin_bad = [(k, p) for k, p in enumerate(model.pins) if p.error]
        for k, p in pin_bad:                                    # a pinned snapshot whose picture could not be rebuilt
            lab = "AB"[k] if k < 2 else str(k + 1)
            it = QtWidgets.QListWidgetItem("⚠ %s を再計算できません / cannot recompute %s: %s"
                                           % (lab, lab, truncate(p.error, 120)))
            it.setData(QtCore.Qt.UserRole, -1)
            it.setForeground(QtGui.QColor(_C("warn")))
            problems_list.addItem(it)
        roundtrip = state.get("roundtrip_report")
        if roundtrip is not None and not roundtrip.ok:
            it = QtWidgets.QListWidgetItem("✕ " + roundtrip.describe(_UI_LANG.get("code", "en")))
            it.setData(QtCore.Qt.UserRole, roundtrip.first_mismatch)
            it.setForeground(QtGui.QColor(_C("err")))
            problems_list.addItem(it)
        # Structured runtime failures keep the full cause/place/next-action text and
        # put the proposed actions beside it.  Nothing here mutates input data.
        for info_ in state.get("structured_errors", []):
            text_ = studio_errors.format_failure(info_, _UI_LANG.get("code", "en"))
            it = QtWidgets.QListWidgetItem(text_)
            idx_ = info_.get("place", {}).get("stage")
            it.setData(QtCore.Qt.UserRole, idx_ if idx_ is not None else -1)
            it.setData(QtCore.Qt.UserRole + 10, info_)
            it.setForeground(QtGui.QColor(_C("err")))
            problems_list.addItem(it)
            box = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(box); lay.setContentsMargins(3, 3, 3, 3)
            label = QtWidgets.QLabel(text_); label.setWordWrap(True); lay.addWidget(label)
            actions = QtWidgets.QHBoxLayout(); lay.addLayout(actions)
            for action in info_.get("actions", []):
                kind = action.get("kind")
                if kind not in studio_errors.ACTION_KINDS:
                    continue
                button = QtWidgets.QPushButton(studio_errors.localize(
                    action.get("label"), _UI_LANG.get("code", "en")))
                button.setProperty("action_kind", kind)
                button.clicked.connect(lambda _=False, k=kind, a=action, inf=info_:
                                       _run_problem_action(k, a, inf))
                actions.addWidget(button)
            actions.addStretch(1)
            box.adjustSize()
            it.setSizeHint(box.sizeHint())
            problems_list.setItemWidget(it, box)
        if not probs and not perr and not rerr and not notes and not pin_bad and not syntax_rows and not pending_input \
                and not (roundtrip is not None and not roundtrip.ok) \
                and not state.get("structured_errors"):
            hint = QtWidgets.QListWidgetItem(tr("no problems"))
            hint.setForeground(QtGui.QColor(_C("muted")))
            hint.setData(QtCore.Qt.UserRole, -1)
            problems_list.addItem(hint)

    def _run_problem_action(kind, action, info):
        idx = info.get("place", {}).get("stage")
        if kind == "reselect_input":
            load_image()
        elif kind == "show_inputs_side_by_side":
            if isinstance(idx, int) and 0 <= idx < len(model.stages):
                stage_list.setCurrentRow(idx)
            win._docks["compare"].show()
            update_stage_compare()
        elif kind == "open_log":
            dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("Detailed log")); dlg.setModal(False)
            lay = QtWidgets.QVBoxLayout(dlg)
            edit = QtWidgets.QPlainTextEdit(); edit.setReadOnly(True)
            edit.setPlainText(info.get("_traceback") or info.get("raw", "")); lay.addWidget(edit)
            dlg.resize(680, 360); dlg.show()
            win._last_error_log = edit; win._last_error_log_dialog = dlg
        elif kind == "edit_knob":
            if isinstance(idx, int) and 0 <= idx < len(model.stages):
                stage_list.setCurrentRow(idx); krow_a.typed.setFocus()
        elif kind == "insert_stage":
            candidates = action.get("candidates") or []
            search.setText(candidates[0] if candidates else info.get("place", {}).get("op") or "")
            search.setFocus()

    def _problem_buttons(item):
        box = problems_list.itemWidget(item)
        return box.findChildren(QtWidgets.QPushButton) if box is not None else []
    win._problem_buttons = _problem_buttons

    run_ctl = _RunControllerState()
    run_snapshots = {}
    run_completed = {}
    run_stop_events = {}
    batch_dialog_fields = []
    win._batch_dialog_fields_all = batch_dialog_fields
    RunWorker = _run_worker_class(QtCore)

    def _set_batch_execute_enabled(enabled):
        """Keep every open batch dialog honest about the shared worker state.

        開いているすべてのバッチ窓を同じ busy 状態にする / Keep every open
        batch dialog synchronized with the one shared Studio worker state.
        """
        for fields in list(batch_dialog_fields):
            execute = fields.get("execute")
            try:
                execute.setEnabled(bool(enabled and fields.get("ready", False)))
            except RuntimeError:
                batch_dialog_fields.remove(fields)

    def _current_run_token():
        return (model._img_ver, tuple(_stage_key(s) for s in model.stages))

    def _update_attribution():
        gen = model.displayed_generation or run_ctl.latest_generation
        if not gen:
            run_attr.setText("")
            return
        if state.get("shown_live") and not run_ctl.running:
            # 画面の画像は、いまの設定を同期で計算した結果(世代の結果ではない): 古い世代の名前は出さない。
            # ただし、直前に完了した結果が今の設定と違うなら、それを見に行く導線(帯と「その結果を見る」)は残す。
            run_attr.setText("")
            _last = run_ctl.latest_generation
            _snap = run_snapshots.get(_last)
            _stale = (_snap is not None and _last in run_completed and model.displayed_generation == _last
                      and _snap["token"] != _current_run_token())
            if _stale:
                run_banner.setText(tr("The completed result used settings from before the change"))
            for widget in (run_banner, run_show, run_current):
                widget.setVisible(bool(_stale))
            return
        snap = run_snapshots.get(gen)
        changed = snap is not None and snap["token"] != _current_run_token()
        key = ("Current settings: changed / displayed result: generation %d" if changed else
               "Current settings: unchanged / displayed result: generation %d")
        run_attr.setText(tr(key) % gen)

    def settings_changed():
        _update_attribution()
        gen = model.displayed_generation
        snap = run_snapshots.get(gen)
        if snap is not None and snap["token"] != _current_run_token() and gen in run_completed:
            run_banner.setText(tr("The completed result used settings from before the change"))
            for widget in (run_banner, run_show, run_current):
                widget.show()
    win._settings_changed = settings_changed
    model._change_callback = settings_changed

    def _worker_started(gen, i, n, name):
        if gen != run_ctl.latest_generation:
            return
        run_progress.setRange(0, n); run_progress.setValue(i)
        text = tr("Run in progress %d/%d stages: %s") % (i + 1, n, name)
        run_status.setText(text); run_ctl.status_history.append(text)

    def _worker_finished(gen, i, value, exc, ms):
        snap = run_snapshots.get(gen)
        if gen != run_ctl.latest_generation:
            run_ctl.history.append((gen, "dropped", i))
            return
        if exc is not None:
            name = snap["stages"][i][0] if snap and i < len(snap["stages"]) else None
            report_error("Run", exc, op_name=name, stage_index=i,
                         inputs=[snap["image"]] if snap else None)
            return
        model._apply_worker_result(snap, i, value, ms)
        run_completed[gen] = i + 1
        run_progress.setValue(i + 1)

    def _thread_finished(gen, thread):
        """Retire a worker on the GUI thread, never from QThread.finished's emitter."""
        run_ctl.threads.pop(gen, None)
        run_stop_events.pop(gen, None)
        _set_batch_execute_enabled(not run_ctl.running)
        update_actions()

    def _worker_done(gen, stopped):
        thread_worker = run_ctl.threads.get(gen)
        if thread_worker is not None:
            thread_worker[0].quit()
        if gen != run_ctl.latest_generation:
            run_ctl.history.append((gen, "stopped" if stopped else "finished", run_completed.get(gen, 0)))
            return
        n = len(run_snapshots[gen]["stages"])
        done = run_completed.get(gen, 0)
        win._run_outcome = "stopped" if stopped else ("done" if done == n else "failed")   # D99: read when the bar hides
        run_stop.setEnabled(False); run_progress.hide(); run_stop.hide()
        if stopped:
            text = tr("Stopped (%d/%d stages completed)") % (done, n)
            run_status.setText(text); run_ctl.status_history.append(text)
        else:
            run_status.setText("")
        snap = run_snapshots[gen]
        if not stopped and done == n:
            state["worker_result"] = model.displayed_result
            show_result()
            # A Program Apply may contain display-text directives.  They must be
            # painted after the worker result is rendered; painting them before
            # the asynchronous render would let show_result clear them again.
            getattr(win, "_apply_text_directives", lambda _text: None)("\n".join(model.directives))
            # 固定したスナップショットの実行はキャッシュ結果だけを変え、Program 本文は変えない。
            # Running a frozen snapshot changes cached results, not the Program text.
            # ここでコードを再同期すると元の段→ソース行マップと実行中のカーソルを消してしまう。
            # Re-syncing would discard that map and a breakpoint/step cursor set while this worker completed.
            # スナップショット後にパイプラインが変わった場合だけ Program を作り直す。
            # Only rebuild the Program when its pipeline changed after this snapshot was taken.
            selected = selected_index()
            refresh_stage_list(select=(selected if 0 <= selected < len(model.stages)
                                       else (len(model.stages) - 1 if model.stages else None)),
                               sync_code=(snap["token"] != _current_run_token()))
            if snap["token"] != _current_run_token():
                run_banner.setText(tr("The completed result used settings from before the change"))
                for widget in (run_banner, run_show, run_current):
                    widget.show()
            else:
                for widget in (run_banner, run_show, run_current):
                    widget.hide()
        _update_attribution()

    class _RunBridge(QtCore.QObject):
        @QtCore.Slot(int, int, int, str)
        def started(self, gen, i, n, name):
            _worker_started(gen, i, n, name)

        @QtCore.Slot(int, int, object, object, float)
        def finished(self, gen, i, value, exc, ms):
            _worker_finished(gen, i, value, exc, ms)

        @QtCore.Slot(int, bool)
        def done(self, gen, stopped):
            _worker_done(gen, stopped)

    run_bridge = _RunBridge(win)

    def _delete_worker_on_gui_thread(worker):
        """Destroy a finished worker here, on the GUI thread (2026-11-04 deadlock).

        The worker used to be a *receiver* of its QThread (``started -> run``,
        ``finished -> deleteLater``) and was destroyed by ``deleteLater`` inside the
        finishing thread.  ``~QObject`` then holds the worker's signal-slot mutex --
        Qt shares 131 of them by object address -- while it calls the sender
        QThread's ``disconnectNotify``, and PySide's override lookup there waits for
        the GIL.  The GUI thread meanwhile held the GIL inside
        ``QPlainTextEdit.setPlainText``, whose ``QMetaObject::disconnect`` waited
        for the same pool mutex: both threads stopped for good (CI py3.11/py3.12,
        reproduced on Linux with gdb: 3 hangs in 3330 iterations).

        Now the worker is started by a queued ``invokeMethod`` and nothing of the
        QThread is connected to it, so its ``~QObject`` makes no Python call under
        a Qt lock; and it is deleted here, after ``QThread.wait()``, never by its
        own thread's event dispatch.
        """
        if worker is None:
            return
        import shiboken6                     # noqa: PLC0415  (ships with PySide6)
        if shiboken6.isValid(worker):
            shiboken6.delete(worker)

    class _ThreadFinishBridge(QtCore.QObject):
        """Carry thread identity into a receiver with explicit GUI affinity."""

        def __init__(self, generation, thread, worker):
            super().__init__(run_bridge)
            self.generation = generation
            self.thread = thread
            # Keep the worker's Python wrapper alive until it is deleted below.
            self.worker = worker

        @QtCore.Slot()
        def finished(self):
            # finished() is emitted before QThread has necessarily completed all
            # thread-local cleanup.  wait() is the synchronization point that
            # makes deleting the worker (and releasing its wrapper) safe.
            if self.thread is None:            # quiesce() retired it synchronously
                return
            self.thread.wait()
            self.retire()

        def retire(self):
            """GUI スレッドで、停止済み worker/thread の所有権を一度だけ外す。

            Retire a stopped worker exactly once on the GUI thread.  ``quiesce``
            calls this after a successful bounded ``wait`` so a closing window
            never depends on a later queued ``QThread.finished`` delivery.
            """
            thread = self.thread
            if thread is None:
                return
            if thread.isRunning():
                raise RuntimeError("cannot retire a running Studio worker thread")
            _thread_finished(self.generation, thread)
            run_ctl.finish_bridges.pop(self.generation, None)
            _delete_worker_on_gui_thread(self.worker)
            self.worker = None
            self.thread = None
            self.deleteLater()

    def start_run_async():
        import threading
        run_ctl.generation += 1
        gen = run_ctl.generation
        run_ctl.latest_generation = gen
        snap = _run_snapshot(model, gen)
        run_snapshots[gen] = snap
        run_completed[gen] = 0
        stop_event = threading.Event(); run_stop_events[gen] = stop_event
        # The window must not own a running QThread: QObject parent teardown can
        # otherwise destroy it while a queued completion is still in flight.
        thread = QtCore.QThread()
        worker = RunWorker(snap, stop_event); worker.moveToThread(thread)
        worker.started.connect(run_bridge.started, QtCore.Qt.QueuedConnection)
        worker.finished.connect(run_bridge.finished, QtCore.Qt.QueuedConnection)
        worker.run_done.connect(run_bridge.done, QtCore.Qt.QueuedConnection)
        # The worker must not be a receiver of the (Python-wrapped) QThread: its
        # ~QObject would call the thread's disconnectNotify -- a GIL wait -- while
        # holding a shared Qt mutex (see _delete_worker_on_gui_thread).  So start
        # it with a queued call that the thread's event loop delivers, and delete
        # it on the GUI thread once the thread has finished.
        QtCore.QMetaObject.invokeMethod(worker, "run", QtCore.Qt.QueuedConnection)
        finish_bridge = _ThreadFinishBridge(gen, thread, worker)
        run_ctl.finish_bridges[gen] = finish_bridge
        thread.finished.connect(finish_bridge.finished, QtCore.Qt.QueuedConnection)
        thread.finished.connect(thread.deleteLater)
        run_ctl.threads[gen] = (thread, worker)
        text = tr("Run in progress %d/%d stages: %s") % (
            1, max(len(snap["stages"]), 1), snap["stages"][0][0] if snap["stages"] else "")
        run_status.setText(text); run_ctl.status_history.append(text)
        run_progress.setRange(0, len(snap["stages"])); run_progress.setValue(0); run_progress.show()
        run_stop.setText(tr("Request stop")); run_stop.setEnabled(True); run_stop.show()
        for widget in (run_banner, run_show, run_current):
            widget.hide()
        thread.start()
        update_actions()
        return gen

    def _start_run_if_idle():
        """Start one GUI run, refusing a second one while a worker is active.

        UI の開始入口は実行中の重複を断る / GUI entry points fail closed while a
        worker is active; the lower-level helper remains available for generation tests.
        """
        if _refuse_if_busy():
            return None
        return start_run_async()

    def _refuse_if_busy():
        """Reject synchronous result-changing UI entry points while a worker runs.

        実行中は同期処理を GUI スレッドで重ねず、理由を状態欄へ出す / While a
        worker is active, fail closed instead of overlapping it, and explain why in
        the existing run-status area.
        """
        if not run_ctl.running:
            return False
        message = tr("A program is running: stop it first (Ctrl+F2)")
        run_status.setText(message)
        run_ctl.status_history.append(message)
        flash(message)
        return True

    win._refuse_if_busy = _refuse_if_busy

    def request_stop():
        gen = run_ctl.latest_generation
        event = run_stop_events.get(gen)
        if event is None or event.is_set():
            return
        event.set()
        run_stop.setEnabled(False)
        text = tr("Stop requested (the current stage cannot be interrupted)")
        run_status.setText(text); run_ctl.status_history.append(text)

    def show_completed_result():
        gen = run_ctl.latest_generation
        if gen in run_completed and model.displayed_generation == gen:
            state["worker_result"] = model.displayed_result
            show_result()

    run_ctl.request_stop = request_stop
    run_stop.clicked.connect(request_stop)
    run_show.clicked.connect(show_completed_result)
    run_current.clicked.connect(_start_run_if_idle)
    def quiesce_run_workers(timeout_ms=5000):
        """全 worker の停止を要求し、上限付きで待って GUI 側から退役する。

        Request every worker stop, wait up to ``timeout_ms`` in total, then retire
        every stopped worker on the GUI thread.  Return ``False`` without dropping
        ownership when a current stage outlives the bound; callers must keep the
        window alive rather than let Qt destroy a running ``QThread``.
        """
        import time

        timeout_ms = max(0, int(timeout_ms))
        deadline = time.monotonic() + timeout_ms / 1000.0
        for event in list(run_stop_events.values()):
            event.set()
        pairs = list(run_ctl.threads.items())
        for _gen, (thread, _worker) in pairs:
            thread.quit()
        timed_out = []
        for gen, (thread, _worker) in pairs:
            # ``QThread.start()`` は呼び済みでも、close は native thread が
            # ``isRunning()`` へ移る前に来られる。既に running のときだけ待つと
            # その起動直後の thread を取り落とし、window より長生きして process
            # exit で Python を abort させる。``isFinished()`` は start 前に false、
            # Qt の cleanup 完了後だけ true なので、ここで所有権を外す判定にする。
            # ``wait()`` は native start transition 前には即 return しうるため、上限付きで再試行する。
            # QThread.start() has already been called, but close can race with its
            # native transition into isRunning().  isFinished() is the ownership
            # predicate; bounded retry covers wait() returning before that transition.
            while not thread.isFinished():
                remaining_ms = max(0, int((deadline - time.monotonic()) * 1000))
                if remaining_ms <= 0:
                    timed_out.append(gen)
                    break
                thread.quit()
                thread.wait(min(remaining_ms, 10))
                if not thread.isFinished():
                    time.sleep(0.001)
        if timed_out:
            return False
        # ``QThread.finished`` is queued to the GUI thread.  A close event cannot
        # rely on another event-loop turn to deliver it: retire each known stopped
        # worker now, while the window still owns every Python wrapper.
        for gen, _pair in pairs:
            bridge = run_ctl.finish_bridges.get(gen)
            if bridge is not None:
                bridge.retire()
        QtWidgets.QApplication.processEvents()
        return not run_ctl.threads

    win.quiesce = quiesce_run_workers
    run_ctl.quiesce = quiesce_run_workers
    win._run_controller = run_ctl
    win._run_snapshots = run_snapshots
    win._start_run_async = start_run_async

    def _run_batch_value(snapshot, path):
        value = imgio.load(str(path))
        for i, (name, a, b, bypass) in enumerate(snapshot["stages"]):
            value = value if bypass else api.run_pipeline(value, [(name, a, b)], coerce=(i == 0))
        numeric = {}
        array = np.asarray(value)
        if array.size == 1 and array.dtype.kind in "biufc":
            numeric["value"] = array.reshape(()).item()
        return {"final_image": value, "numeric": numeric}

    class _BatchWorker(QtCore.QObject):
        progress = QtCore.Signal(int, int, int, str, str)
        complete = QtCore.Signal(int, object)

        def __init__(self, generation, snapshot, plan, stop_event):
            super().__init__()
            self.generation = generation
            self.snapshot = snapshot
            self.plan = plan
            self.stop_event = stop_event

        @QtCore.Slot()
        def run(self):
            try:
                result = studio_batch.run_batch(
                    self.plan, lambda path: _run_batch_value(self.snapshot, path),
                    should_stop=self.stop_event.is_set,
                    on_progress=lambda i, n, path, status: self.progress.emit(
                        self.generation, i, n, os.path.basename(str(path)), status))
            except BaseException as exc:               # noqa: BLE001 - worker boundary
                result = studio_batch.BatchResult(
                    0, [(self.plan.out_dir, "%s: %s" % (type(exc).__name__, exc))],
                    False, {}, {}, {}, None)
            self.complete.emit(self.generation, result)

    class _BatchBridge(QtCore.QObject):
        @QtCore.Slot(int, int, int, str, str)
        def progress(self, gen, i, n, name, status_name):
            if gen != run_ctl.latest_generation:
                return
            text = tr("Batch %d/%d: %s") % (i, n, name)
            run_status.setText(text); run_ctl.status_history.append(text)
            run_progress.setRange(0, n); run_progress.setValue(i)

        @QtCore.Slot(int, object)
        def complete(self, gen, result):
            pair = run_ctl.threads.get(gen)
            if pair is not None:
                pair[0].quit()
            if gen != run_ctl.latest_generation:
                run_ctl.history.append((gen, "batch-dropped", result.done))
                return
            win._run_outcome = "stopped" if result.stopped else ("failed" if result.failed else "done")   # D99
            run_progress.hide(); run_stop.hide(); run_stop.setEnabled(False)
            win._last_batch_result = result
            skipped = sum(status_name == "skipped" for status_name in result.statuses.values())
            successful = result.done
            text = tr("%d images: %d succeeded / %d failed / %d skipped, summary.csv") % (
                len(win._batch_plan.files), successful, len(result.failed), skipped)
            if result.stopped:
                text = tr("Stopped (%d/%d) · ") % (len(result.statuses),
                                                   len(win._batch_plan.files)) + text
            run_status.setText(text); run_ctl.status_history.append(text)
            if getattr(win, "_batch_summary_label", None) is not None:
                win._batch_summary_label.setText(text)
                win._batch_failures_button.setEnabled(bool(result.failed))

    batch_bridge = _BatchBridge(win)

    def start_batch_async(plan):
        """Submit one fixed pipeline generation for all files in *plan*.

        実行中は二重投入を拒否する / Reject a second batch while any Studio
        worker is active, including callers that bypass the dialog.
        """
        if _refuse_if_busy():
            return None
        import threading
        run_ctl.generation += 1
        gen = run_ctl.generation
        run_ctl.latest_generation = gen
        snapshot = _run_snapshot(model, gen)
        run_snapshots[gen] = snapshot
        run_completed[gen] = 0
        stop_event = threading.Event(); run_stop_events[gen] = stop_event
        thread = QtCore.QThread()
        worker = _BatchWorker(gen, snapshot, plan, stop_event); worker.moveToThread(thread)
        worker.progress.connect(batch_bridge.progress, QtCore.Qt.QueuedConnection)
        worker.complete.connect(batch_bridge.complete, QtCore.Qt.QueuedConnection)
        # Same rule as the run worker: no QThread -> worker connection, GUI-side delete.
        QtCore.QMetaObject.invokeMethod(worker, "run", QtCore.Qt.QueuedConnection)
        finish_bridge = _ThreadFinishBridge(gen, thread, worker)
        run_ctl.finish_bridges[gen] = finish_bridge
        thread.finished.connect(finish_bridge.finished, QtCore.Qt.QueuedConnection)
        thread.finished.connect(thread.deleteLater)
        run_ctl.threads[gen] = (thread, worker)
        win._batch_plan = plan
        win._batch_generation = gen
        _set_batch_execute_enabled(False)
        run_status.setText(tr("Batch 0/%d") % len(plan.files))
        run_progress.setRange(0, len(plan.files)); run_progress.setValue(0); run_progress.show()
        run_stop.setText(tr("Request stop")); run_stop.setEnabled(True); run_stop.show()
        thread.start()
        update_actions()
        return gen

    win._start_batch_async = start_batch_async

    def on_rows_moved(*_):
        """A drag-reorder inside the stage list -> permute model.stages to match."""
        if state.get("reordering"):
            return
        order = [stage_list.item(r).data(QtCore.Qt.UserRole) for r in range(stage_list.count())]
        if len(order) == len(model.stages) and set(order) == set(range(len(model.stages))):
            push_undo()
            model.stages = [model.stages[i] for i in order]
            mark_dirty()
            settings_changed()
            refresh_stage_list(select=stage_list.currentRow())
            show_result()

    def _display_range(images=None):
        mode = ("manual" if range_manual.isChecked() else
                "shared" if range_shared.isChecked() else "auto_each")
        setting = studio_display.DisplayRange(
            mode=mode, lo=range_lo.value(), hi=range_hi.value())
        if images is None:
            return setting
        return studio_display.resolve_range(images, setting)

    def _range_for(image, companions=()):
        images = [image, *companions]
        resolved = _display_range(images)
        return resolved[0] if isinstance(resolved, list) else resolved

    win._display_range = _display_range
    win._display_range_controls = {
        "auto_each": range_each, "shared": range_shared, "manual": range_manual,
        "lo": range_lo, "hi": range_hi,
        "note": range_note, "warning": range_warning,
    }

    def _render():
        idx = selected_index()
        try:
            worker_value = state.pop("worker_result", None)
            if worker_value is not None:
                val = worker_value
                state["shown_live"] = False           # worker が出した世代の結果を見せている
            elif run_ctl.running and model.displayed_generation:
                val = model.displayed_result
            elif idx < 0 and state.get("view_raw"):
                val = model.result_upto(-1)           # Reset -> the pre-pipeline raw image
                state["shown_live"] = True
            else:
                val = model.result_upto(idx if idx >= 0 else len(model.stages) - 1)
                # ★2026-11-12: これは「いまの設定を同期で計算した結果」で、どの worker 世代でもない。
                #   状態バーが古い「表示中の結果: 世代 N」を言い続けないよう印を付ける(_update_attribution が読む)
                state["shown_live"] = True
        except Exception as e:                        # a bad/unknown op in the chain
            view.set_message(tr("Pipeline error") + "\n\n%s\n\n" % truncate(e, 700)
                             + tr("(details: Problems list, Display · Analysis panel)"))
            inspector.setPlainText("pipeline error: %s" % e)
            state["insp_base"] = None
            win._img_info.setText("pipeline error")
            hist_view.clear(); state["result"] = None; state["raw"] = None
            return
        d = inspect_result(val)
        win._img_info.setText(image_info_summary(d))
        insp = format_inspection(d)
        if isinstance(val, np.ndarray) and val.ndim == 2 and _is_binary(val) and val.any():
            try:
                import detect
                objs = detect.segment_objects(val, threshold="none", min_area=1)
                if objs:
                    insp += "\n\nRegion features:\n" + detect.feature_table(objs)
            except Exception as e:
                # Best-effort enrichment only: the region table is a bonus on top of
                # a result that is already correct and displayable, and `detect`'s
                # backends can raise anything (optional deps, degenerate labelings).
                # Swallowing keeps a cosmetic extra from blanking a good result, but
                # we say so in one line instead of failing silently.
                insp += "\n\n(region features unavailable: %s)" % truncate(e, 80)
        # そのまま画素にできるのは実数の (h, w) と (h, w, 3) だけ。ほかは見せ方を選ぶ
        drawable = (isinstance(val, np.ndarray) and val.dtype.kind in "biuf"
                    and (val.ndim == 2 or (val.ndim == 3 and val.shape[2] == 3)))
        prev = None
        if not drawable:
            prev = result_preview(val)
            if prev is not None:
                insp += "\n\nPreview: %s" % prev["note"]
        _v, _why = assess_validity(val)
        if _v is False:
            insp += "\n\n⚠ result needs review: %s" % "; ".join(_why)
        state["insp_base"], state["insp_val"] = insp, val          # ROI を後から動かした時、本文はここから作り直す
        inspector.setPlainText(insp + _roi_inspection(val))
        if prev is not None and prev.get("image") is not None:
            qi = _to_qimage(prev["image"], QtGui)
            if qi is not None:
                pm = QtGui.QPixmap.fromImage(qi)
                if state.pop("fit_next", False):
                    view.set_pixmap(pm); view.fit()
                elif not view.set_pixmap_keep_view(pm):
                    view.fit()
            hist_view.clear(); state["result"] = prev["image"]; state["raw"] = val
            return
        if drawable:
            if val.ndim == 2:
                resolved = _range_for(val)
                shown = apply_display(val, display.currentText(), base=model.image,
                                      draw=state["draw"], vmin=resolved.lo, vmax=resolved.hi)
                display_info = studio_display.range_info(val, resolved)
                if (isinstance(shown, np.ndarray) and shown.dtype == np.uint8
                        and shown.shape == val.shape + (3,)
                        and display.currentText() != "region overlay"):
                    studio_display.mark_nonfinite(shown, val)
                warning = ("このモードは表示レンジを使いません"
                           if display.currentText() == "region overlay" else display_info.warning)
                range_warning.setText(warning)
                range_warning.setVisible(bool(warning))
                state["display_range"] = resolved
            else:
                shown = apply_display(val, display.currentText(), base=model.image,
                                      draw=state["draw"])
                range_warning.hide(); state["display_range"] = None
            qi = _to_qimage(shown, QtGui)
            if qi is not None:
                pm = QtGui.QPixmap.fromImage(qi)
                # keep the user's zoom/pan across re-renders (knob tweaks / stage steps);
                # only refit when a NEW image was loaded (state['fit_next']) or the size changed.
                if state.pop("fit_next", False):
                    view.set_pixmap(pm); view.fit()
                elif not view.set_pixmap_keep_view(pm):
                    view.fit()
            view.set_data(val)
            state["result"] = shown
            state["raw"] = val
            g = val if val.ndim == 2 else imgio.ensure_gray(val)
            hq = _to_qimage(histogram_image(np.clip(g, 0, 1)), QtGui)
            if hq is not None:
                hist_view.setPixmap(QtGui.QPixmap.fromImage(hq).scaled(
                    max(hist_view.width(), 256), 70, QtCore.Qt.IgnoreAspectRatio,
                    QtCore.Qt.SmoothTransformation))
        else:
            kind = d.get("kind")
            if kind == "feature":
                view.set_message("Result is a scalar feature\n\nvalue = %s\n\n(see the Inspector below)"
                                 % d.get("value"))
            elif kind == "contour":
                view.set_message("Result is a contour set (%d contour(s))\n\nno raster preview"
                                 % d.get("n_contours", 0))
            elif kind == "none":
                view.set_message("No image loaded\n\nuse File ▸ Open image  or  Synthetic demo")
            else:
                view.set_message("Nothing to display")
            hist_view.clear(); state["result"] = None; state["raw"] = None

    def _val_pixmap(val, rng=None, base=None):
        """The pixmap the main view would show for *val* (same display mode and mapping as ``_render``), or None.
        *rng* ``(lo, hi)`` shows it on a common scale (see :func:`shared_display_range`); *base* is the picture a
        region is drawn on (default: the input image)."""
        drawable = (isinstance(val, np.ndarray) and val.dtype.kind in "biuf"
                    and (val.ndim == 2 or (val.ndim == 3 and val.shape[2] == 3)))
        img = None
        if drawable:
            if val.ndim == 2 and isinstance(rng, studio_display.DisplayRange):
                img = apply_display(val, display.currentText(), base=(model.image if base is None else base),
                                    draw=state["draw"], vmin=rng.lo, vmax=rng.hi)
                if (isinstance(img, np.ndarray) and img.dtype == np.uint8
                        and img.shape == val.shape + (3,)
                        and display.currentText() != "region overlay"):
                    studio_display.mark_nonfinite(img, val)
            else:
                img = apply_display(val, display.currentText(), base=(model.image if base is None else base),
                                    draw=state["draw"], vmin=(rng[0] if rng else None),
                                    vmax=(rng[1] if rng else None))
        else:
            prev = result_preview(val)
            if prev is not None:
                img = prev.get("image")
        qi = _to_qimage(img, QtGui) if img is not None else None
        return QtGui.QPixmap.fromImage(qi) if qi is not None else None

    def update_stage_compare():
        """Fill the 'Stage in -> out' panel for the selected stage: its input and output side by
        side through the same display mapping, and a one-line before -> after summary. Only runs
        while the panel is open; the values come from the stage cache (the stage is run once, as
        the main view needs it anyway)."""
        if dock_cmp.isHidden():
            return
        i = selected_index()
        if not (0 <= i < len(model.stages)):
            for _p in (cmp_left, cmp_right):
                _p.set_source(None, tr("select a stage to compare its input and output"))
            cmp_ltitle.setText(""); cmp_rtitle.setText(""); cmp_summary.setText("")
            return
        try:
            before, after = model.result_upto(i - 1), model.result_upto(i)
        except Exception as e:
            for _p in (cmp_left, cmp_right):
                _p.set_source(None, tr("pipeline error (see the Problems list)"))
            cmp_summary.setText(truncate(e, 160))
            return
        none_msg = tr("no picture for this result")
        cmp_left.set_source(_val_pixmap(before), none_msg)
        cmp_right.set_source(_val_pixmap(after), none_msg)
        cmp_ltitle.setText(tr("in: input image") if i == 0 else tr("in: stage %d output") % i)
        stage_gen = model._displayed_stage_results.get(i, (0, None))[0]
        suffix = " · " + tr("Generation %d") % stage_gen if stage_gen else ""
        cmp_rtitle.setText(tr("out: stage %d (%s)") % (i + 1, model.stages[i][0]) + suffix)
        cmp_summary.setText(_stage_delta_summary(before, after))
    win._update_stage_compare = update_stage_compare
    win._compare = {"dock": dock_cmp, "left": cmp_left, "right": cmp_right, "summary": cmp_summary,
                    "left_title": cmp_ltitle, "right_title": cmp_rtitle}
    dock_cmp.visibilityChanged.connect(lambda vis: update_stage_compare() if vis else None)

    # ---- Studio slice 3 A: the knob strip ------------------------------------------------------ #
    _STRIP_THUMB = (120, 90)
    strip = {"toggle": strip_toggle, "body": strip_body, "which": strip_which, "count": strip_count,
             "message": strip_msg, "cells": [], "adopt": [], "thumbs": [], "values": [], "chosen": None,
             "knob": "a", "op": None}
    win._strip = strip
    strip_timer = QtCore.QTimer(win)
    strip_timer.setSingleShot(True)

    def _strip_clear(msg):
        for _slot, _c, _a in strip_slots:
            _slot.setVisible(False)
        strip.update(cells=[], adopt=[], thumbs=[], values=[], chosen=None)
        strip_msg.setText(msg)
        strip_msg.setVisible(bool(msg))

    def update_knob_strip():
        """Fill the strip for the selected stage and knob. Runs only while the strip is open; the stage runs
        once per candidate on the CACHED output of the stage before it (see PipelineModel.run_variants), and only
        small pixmaps are kept - never the arrays."""
        if not strip_toggle.isChecked():
            return
        i = selected_index()
        if not (0 <= i < len(model.stages)):
            return _strip_clear(tr("select a stage to try its values"))
        name, a, b = model.stages[i]
        specs = param_specs.spec_for(name)
        if strip["op"] != name:                         # another op: start on its first knob that does something
            strip["op"] = name
            first = "a" if specs["a"].get("kind") != "unused" else "b"
            strip_which.blockSignals(True)
            strip_which.setCurrentIndex(strip_which.findData(first))
            strip_which.blockSignals(False)
        which = strip_which.currentData() or "a"
        n = int(strip_count.currentData() or 3)
        if model.is_bypassed(i):
            return _strip_clear(tr("this stage is bypassed: switch it on to try its values"))
        spec = specs[which]
        cands = knob_candidates(spec, a if which == "a" else b, n)
        if not cands:
            return _strip_clear(tr("this operator does not use knob %s") % which)
        try:
            results = model.run_variants(i, which, [c["knob"] for c in cands])
            cur = model.result_upto(i)
        except Exception as e:
            return _strip_clear(truncate(e, 160))
        roi = state.get("roi")
        crops = [crop_roi(v, roi) for v, _e in results]
        rng = shared_display_range(crop_roi(cur, roi), *crops)        # ONE display range for the whole strip
        base = crop_roi(model.image, roi)
        pix, vals = [], []
        for (v, err), c, cand in zip(results, crops, cands):
            pm = None
            if err is None and v is not None:
                try:
                    pm = _val_pixmap(c, rng=rng, base=base)
                except Exception:
                    pm = None
            if pm is not None:
                pm = pm.scaled(*_STRIP_THUMB, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            pix.append(pm)
            vals.append(dict(cand))
        del results, crops, cur
        strip["knob"] = which
        strip.update(thumbs=pix, values=vals, chosen=None,
                     cells=[strip_slots[k][1] for k in range(len(vals))],
                     adopt=[strip_slots[k][2] for k in range(len(vals))])
        for k, (_slot, cell, adopt) in enumerate(strip_slots):
            _slot.setVisible(k < len(vals))
            if k >= len(vals):
                continue
            pm = pix[k]
            cell.blockSignals(True); cell.setChecked(False); cell.blockSignals(False)
            cell.setIcon(QtGui.QIcon(pm) if pm is not None else QtGui.QIcon())
            cell.setIconSize(pm.size() if pm is not None else QtCore.QSize(*_STRIP_THUMB))
            cell.setText(vals[k]["text"] + (" \u25cf" if vals[k]["current"] else "")
                         + ("" if pm is not None else "\n" + tr("no picture")))
            cell.setToolTip(tr("the current value") if vals[k]["current"] else tr("click to choose, then adopt"))
            adopt.setEnabled(False)
        msg = ""
        if any(p is None for p in pix):
            msg = tr("some values gave no picture")
        if roi is not None:
            msg = (msg + "  " if msg else "") + tr("showing only the region %s") % (roi,)
        strip_msg.setText(msg)
        strip_msg.setVisible(bool(msg))

    def _strip_choose(k):
        """Choosing a candidate only marks it and enables ITS adopt button; the knob does not move."""
        strip["chosen"] = k
        for j, (_slot, cell, adopt) in enumerate(strip_slots):
            cell.blockSignals(True); cell.setChecked(j == k); cell.blockSignals(False)
            adopt.setEnabled(j == k and j < len(strip["values"]))

    def _strip_adopt(k):
        """Apply candidate *k* through the normal knob path: one undo entry (named after the knob), the same
        debounce-tail handler a slider drag ends in."""
        vals = strip["values"]
        i = selected_index()
        if not (0 <= k < len(vals) and 0 <= i < len(model.stages)):
            return
        which = strip["knob"]
        kn = float(vals[k]["knob"])
        spec = param_specs.spec_for(model.stages[i][0])[which]
        row = krow_a if which == "a" else krow_b
        row.set_knob(kn)                                # mirror into the widgets, no emit
        _knob_changed(which, kn, from_spin=True)
        knob_timer.stop()
        if getattr(win, "_knob_drag_base", None) is not None:
            win._knob_drag_base.label = tr("change %s") % (spec.get("label") or which)
        on_knob_settled()
        strip["chosen"] = None
        update_knob_strip()

    def _on_strip_toggle(on):
        strip_toggle.setArrowType(QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow)
        strip_body.setVisible(bool(on))
        if on:
            update_knob_strip()

    strip_toggle.toggled.connect(_on_strip_toggle)
    strip_which.currentIndexChanged.connect(lambda _=None: update_knob_strip())
    strip_count.currentIndexChanged.connect(lambda _=None: update_knob_strip())
    for _k, (_slot, _cell, _adopt) in enumerate(strip_slots):
        _cell.clicked.connect(lambda _=False, k=_k: _strip_choose(k))
        _adopt.clicked.connect(lambda _=False, k=_k: _strip_adopt(k))
    strip_timer.timeout.connect(update_knob_strip)
    strip["refresh"] = update_knob_strip

    def _strip_schedule():
        """A render happened: refresh the open strip once the knob has been quiet for a moment (a drag is one refresh)."""
        if strip_toggle.isChecked():
            strip_timer.start(KNOB_DEBOUNCE_MS * 2)

    # ---- region of interest of the main view (Shift + drag; Shift + click clears) ------------- #
    def _roi_inspection(val):
        """★2026-11-12(B-6): ROI があれば、その範囲だけの大きさと min / max / mean / std を Inspector へ足す。
        ROI が無い・画像でない・画像に掛からない時は空文字。"""
        roi = state.get("roi")
        if roi is None or not isinstance(val, np.ndarray) or val.dtype.kind not in "biuf" or val.ndim not in (2, 3):
            return ""
        part = crop_roi(val, roi)
        if part is val:
            return ""
        a = np.asarray(part, np.float64)
        fin = a[np.isfinite(a)]
        head = "\n\nroi: %dx%d  (x %d..%d, y %d..%d)" % (part.shape[1], part.shape[0], roi[0], roi[2], roi[1], roi[3])
        if fin.size == 0:
            return head + "\nroi: no finite values"
        return head + "\nroi min: %.4g  max: %.4g  mean: %.4g  std: %.4g" % (
            fin.min(), fin.max(), fin.mean(), fin.std())

    def _refresh_roi_inspector():
        if state.get("insp_base") is not None:
            inspector.setPlainText(state["insp_base"] + _roi_inspection(state.get("insp_val")))

    def set_roi(rect):
        r = None
        if rect is not None:
            x0, y0, x1, y1 = [int(v) for v in rect]
            if x0 >= 0 and y0 >= 0 and x1 - x0 >= 2 and y1 - y0 >= 2:
                r = (x0, y0, x1, y1)
        state["roi"] = r
        view.set_roi_rect(r)
        _refresh_roi_inspector()
        _strip_schedule()
    win._set_roi = set_roi
    view.roi_cb = set_roi

    # ---- Studio slice 3 B: pin A, compare with the live result B ------------------------------ #
    ab_state = {"mode": "side", "phase": 0, "range": None, "pm_a": None, "pm_b": None}
    ab = {"dock": dock_ab, "a": ab_a, "b": ab_b, "mode": ab_mode, "diff_kind": ab_diff, "ref": ab_ref,
          "swipe": ab_swipe, "blink_ms": ab_blink, "info": ab_info, "changes": ab_changes,
          "restore": ab_restore, "adopt": ab_adopt, "keep": ab_keep, "sync_main": ab_sync_main,
          "title_a": ab_atitle, "title_b": ab_btitle}
    win._ab = ab
    ab_timer = QtCore.QTimer(win)
    ab["timer"] = ab_timer

    def _pin_label(k):
        return "AB"[k] if 0 <= k < 2 else str(k + 1)

    def _ref_pin():
        k = ab_ref.currentIndex()
        return model.pins[k] if 0 <= k < len(model.pins) else None

    def _fill_ab_ref():
        keep = ab_ref.currentIndex()
        ab_ref.blockSignals(True)
        ab_ref.clear()
        for k, p in enumerate(model.pins):
            ab_ref.addItem(_pin_label(k) + (": " + p.note if p.note else ""))
        ab_ref.setCurrentIndex(min(max(keep, 0), len(model.pins) - 1) if model.pins else -1)
        ab_ref.blockSignals(False)

    def _ab_timer_sync():
        """The blink timer runs only while the dock is shown, a snapshot exists and the mode is 'blink'."""
        want = (not dock_ab.isHidden()) and ab_state["mode"] == "blink" and bool(model.pins)
        if want:
            ab_timer.setInterval(ab_blink.value())
            if not ab_timer.isActive():
                ab_timer.start()
        elif ab_timer.isActive():
            ab_timer.stop()

    def _swipe_pixmap(pa, pb, frac):
        out = QtGui.QPixmap(pb)
        cut = int(round(pa.width() * frac))
        pt = QtGui.QPainter(out)
        if cut > 0:
            pt.drawPixmap(0, 0, pa, 0, 0, cut, pa.height())
        if 0 < cut < pa.width():
            pt.setPen(QtGui.QPen(QtGui.QColor(_C("annot")), 1))
            pt.drawLine(cut, 0, cut, pa.height())
        pt.end()
        return out

    def _ab_show_composite():
        """Swipe / blink from the two pixmaps already made (moving the slider or a blink tick recomputes nothing)."""
        pa, pb = ab_state["pm_a"], ab_state["pm_b"]
        if pa is None or pb is None:
            return
        if ab_state["mode"] == "swipe":
            ab_a.set_source(_swipe_pixmap(pa, pb, ab_swipe.value() / 100.0))
            ab_atitle.setText(tr("A | B"))
        elif ab_state["mode"] == "blink":
            ab_a.set_source(pb if ab_state["phase"] else pa)
            ab_atitle.setText("B" if ab_state["phase"] else "A")

    def update_ab():
        """Redraw the A / B dock. Costs nothing while the dock is hidden."""
        _ab_timer_sync()
        if dock_ab.isHidden():
            return
        _fill_ab_ref()
        pin = _ref_pin()
        ab_changes.clear()
        for _b in (ab_restore, ab_adopt):
            _b.setEnabled(pin is not None)
        ab_keep.setEnabled(bool(model.pins) and model.image is not None)
        mode = ab_state["mode"]
        ab_diff.setVisible(mode == "diff"); ab_swipe.setVisible(mode == "swipe"); ab_blink.setVisible(mode == "blink")
        ab_b.setVisible(mode == "side"); ab_btitle.setVisible(mode == "side"); ab_cols[1].setVisible(mode == "side")
        ab_state.update(pm_a=None, pm_b=None, range=None)
        if pin is None:
            for _p in (ab_a, ab_b):
                _p.set_source(None, tr("pin the current result as A (toolbar, Ctrl+Shift+A), then change something"))
            ab_atitle.setText(""); ab_btitle.setText(""); ab_info.setText("")
            return
        lab = _pin_label(model.pins.index(pin))
        for e in model.diff_pin(pin):
            ab_changes.addItem(e["text"])
        if ab_changes.count() == 0:
            _h = QtWidgets.QListWidgetItem(tr("no changes since %s") % lab)
            _h.setForeground(QtGui.QColor(_C("muted")))
            ab_changes.addItem(_h)
        ab_atitle.setText(lab + (": " + pin.note if pin.note else ""))
        ab_btitle.setText(tr("B: now") + ((" · " + tr("Generation %d") % model.displayed_generation)
                                          if model.displayed_generation else ""))
        A = pin.array
        if A is None:
            ab_a.set_source(None, (tr("cannot recompute %s") % lab) + (": " + pin.error if pin.error else ""))
            ab_info.setText(tr("%s has no picture to show") % lab)
            return
        try:
            B = model.output()
        except Exception as e:
            ab_a.set_source(None, tr("pipeline error (see the Problems list)"))
            ab_info.setText(truncate(e, 160))
            return
        if (isinstance(A, np.ndarray) and A.ndim == 2 and
                isinstance(B, np.ndarray) and B.ndim == 2):
            ranges = _display_range([A, B])
            if isinstance(ranges, list):
                rng_a, rng_b = ranges
                rng = None
            else:
                rng_a = rng_b = ranges
                rng = (ranges.lo, ranges.hi)
        else:
            rng = shared_display_range(A, B)
            rng_a = rng_b = rng
        ab_state["range"] = rng
        none_msg = tr("no picture for this result")
        info = []
        if pin.valid is False:
            info.append(tr("%s: result needs review") % lab + " (" + "; ".join(pin.reasons) + ")")
        if mode == "side":
            ab_a.set_source(_val_pixmap(A, rng=rng_a), none_msg)
            ab_b.set_source(_val_pixmap(B, rng=rng_b), none_msg)
        else:
            pa, pb = _val_pixmap(A, rng=rng_a), _val_pixmap(B, rng=rng_b)
            same = (isinstance(A, np.ndarray) and isinstance(B, np.ndarray) and A.shape == B.shape
                    and pa is not None and pb is not None)
            if not same:
                ab_a.set_source(None, tr("A and B differ in size or are not pictures: use side by side"))
                info.append(tr("this mode needs two pictures of the same size"))
            elif mode == "diff":
                kind = ab_diff.currentData() or "absolute"
                try:
                    d = difference_image(A, B, kind)
                    qi = _to_qimage(d["image"], QtGui)
                    ab_a.set_source(QtGui.QPixmap.fromImage(qi), none_msg)
                    ab_atitle.setText(tr("difference (%s)") % tr(kind))
                    info.append({"absolute": tr("|B - A|: black = 0, bright = %.4g"),
                                 "signed": tr("B - A: white = 0, red = more in B, blue = less (\u00b1%.4g)"),
                                 "ratio": tr("log2(B / A): white = same, red = B larger, blue = smaller (\u00b1%.3g)")}[kind]
                                % d["scale"])
                except ValueError as e:
                    ab_a.set_source(None, truncate(e, 120))
            else:
                ab_state.update(pm_a=pa, pm_b=pb)
                _ab_show_composite()
        ab_info.setText("   ".join(info))

    def _ab_set_mode(key):
        i = ab_mode.findData(key)
        if i >= 0:
            ab_mode.setCurrentIndex(i)

    def _on_ab_mode(_=None):
        ab_state["mode"] = ab_mode.currentData() or "side"
        ab_state["phase"] = 0
        update_ab()

    def ab_tick():
        ab_state["phase"] = 1 - ab_state["phase"]
        _ab_show_composite()

    ab_mode.currentIndexChanged.connect(_on_ab_mode)
    ab_diff.currentIndexChanged.connect(lambda _=None: update_ab())
    ab_ref.currentIndexChanged.connect(lambda _=None: update_ab())
    ab_swipe.valueChanged.connect(lambda _=None: _ab_show_composite() if ab_state["mode"] == "swipe" else None)
    ab_blink.valueChanged.connect(lambda v: ab_timer.setInterval(int(v)))
    ab_timer.timeout.connect(ab_tick)
    ab["refresh"] = update_ab
    ab["set_mode"] = _ab_set_mode
    ab["tick"] = ab_tick

    class _DockVisibility(QtCore.QObject):
        """Show / hide of the A / B dock (also when its window is not on screen yet): redraw it, run or stop the blink timer."""
        def eventFilter(self, obj, ev):
            if ev.type() in (QtCore.QEvent.Show, QtCore.QEvent.Hide, QtCore.QEvent.ShowToParent,
                             QtCore.QEvent.HideToParent):
                try:
                    update_ab()
                except RuntimeError:                      # a widget already torn down while the window closes
                    pass
            return False
    _ab_filter = _DockVisibility(win)
    dock_ab.installEventFilter(_ab_filter)
    win._ab_filter = _ab_filter

    def _toggle_sync_main(on):
        if on:
            sync_group.add(view)
        else:
            sync_group.remove(view)
    ab_sync_main.toggled.connect(_toggle_sync_main)

    def _ab_schedule():
        if not dock_ab.isHidden():
            ab_refresh_timer.start(KNOB_DEBOUNCE_MS)
    ab_refresh_timer = QtCore.QTimer(win)
    ab_refresh_timer.setSingleShot(True)
    ab_refresh_timer.timeout.connect(update_ab)

    def _refresh_problems_only():
        """Redraw the Problems list from the cache (a pin that could not be rebuilt is listed there)."""
        try:
            refresh_problems(model.cached_step_states())
        except Exception:
            refresh_problems(None)

    def pin_as_a():
        """Toolbar / Ctrl+Shift+A: freeze the pipeline and its result. The oldest of the (at most two) snapshots goes."""
        if model.image is None:
            flash(tr("there is no image to pin"))
            return
        model.input_path = state.get("image_path")
        try:
            model.pin(display={"mode": display.currentText()})
        except Exception as e:
            report_error("Could not pin", e)
            return
        lab = _pin_label(len(model.pins) - 1)
        msg = tr("pinned as %s") % lab
        if model.last_dropped_pin is not None:
            msg += "  " + tr("(the oldest pinned snapshot was dropped)")
        flash(msg)
        mark_dirty()
        _refresh_problems_only()
        update_ab()
    def pin_as_a_asked(_=False):
        """固定の入口(メニュー・キー・「両方残す」): 3 つ目を固定すると一番古い固定が押し出される。戻せないので先に聞く。"""
        if len(model.pins) >= MAX_PINS and not confirm_action(
                win, tr("Pin the result"),
                tr("%d snapshots are already pinned. Pinning this result drops the oldest one (%s): its pipeline "
                   "and its picture cannot be brought back.") % (len(model.pins), _pin_label(0)),
                tr("Drop the oldest and pin")):
            return
        pin_as_a()
    act_pin.triggered.connect(pin_as_a_asked)
    win._pin_a = pin_as_a
    win._pin_a_asked = pin_as_a_asked

    def restore_a():
        pin = _ref_pin()
        if pin is None:
            return
        lab = _pin_label(model.pins.index(pin))
        push_undo(tr("restore %s") % lab)                 # ONE undo entry
        _restore_stages(pin.stage_copies())
        m_ = pin.display.get("mode")
        if isinstance(m_, str) and display.findText(m_) >= 0 and display.currentText() != m_:
            display.setCurrentText(m_)
        flash(tr("%s restored") % lab)

    def adopt_b():
        pin = _ref_pin()
        if pin is None:
            return
        lab = _pin_label(model.pins.index(pin))
        model.drop_pin(model.pins.index(pin))
        mark_dirty()
        flash(tr("kept the current result; %s dropped") % lab)
        _refresh_problems_only()
        update_ab()

    def keep_both():
        pin_as_a_asked()

    def adopt_b_asked(_=False):
        """「今の結果を採る」: 固定した方が捨てられる。戻せないので先に聞く。"""
        pin = _ref_pin()
        if pin is None:
            return
        if not confirm_action(win, tr("Keep the current result"),
                              tr("The pinned snapshot %s is dropped: its pipeline and its picture cannot be brought "
                                 "back.") % _pin_label(model.pins.index(pin)), tr("Drop the snapshot")):
            return
        adopt_b()

    ab_restore.clicked.connect(restore_a); ab_adopt.clicked.connect(adopt_b_asked); ab_keep.clicked.connect(keep_both)

    def _update_region_table_button():
        """結果が 2-D の領域(0 / 1)なら「表で見る(N 個)」を出す。N は押して開く表の行の数(``_region_table_count``)。

        ★2026-11-15(PR #316 の独立レビュー): 従来はラベル付けの個数をそのまま出していて、表が落とす小さな粒
        (面積の下限)と行の上限を見ていなかった(coins + otsu で「表で見る(96 個)」→ 開く表は 63 行)。"""
        raw = state.get("raw")
        n = 0
        try:
            if isinstance(raw, np.ndarray) and raw.ndim == 2 and raw.size and _cheap_is_binary(raw):
                n = _region_table_count(raw)
        except Exception as exc:                            # noqa: BLE001 -- 入口の数え間違いで表示を止めない
            _log_soft_failure("could not count the regions of the result", exc)
            n = 0
        if n > 0:
            b_regions.setText(tr("See as a table (%d)") % n)
        b_regions.setVisible(n > 0)

    def _readout_follow_input():
        """L8: 入力の画像を読み替えたら、前の画像の読み取りを消して案内に戻す(古い値が残っていた)。"""
        img = model.image
        if state.get("readout_input") is not img:
            state["readout_input"] = img
            readout.setText(tr("hover over the image for pixel coordinates + value"))

    def _drop_runtime_error_of_another_input():
        """入力の画像を差し替えた後の描き直し: 前の入力で出た実行時エラーの文(Program 欄の行の右側)は消す。
        差し替えの入口(開く・見本・デモ・確認つきの読み込み・スペクトログラム …)は幾つも在るので、どれも通るここで見る。"""
        seen = state.get("runtime_error_input")
        if seen is not None and seen is not model.image:
            state["runtime_error_input"] = None
            code_edit.clear_runtime_errors()
        # 「AI に聞く」の「いまのエラー」も、前の入力での失敗なら外す
        if state.get("ask_failure") is not None and state.get("ask_failure_input") is not model.image:
            _forget_reported_failure()

    def show_result(refresh_rows=True):
        """Render the current result. The whole body is guarded, not just the
        pipeline call: inspect_result / apply_display / _to_qimage / histogram_image
        all run on backend output and can raise on a degenerate array (e.g. a
        0-size result under 'shaded relief'). An exception escaping here used to
        escape the Qt callback entirely."""
        _drop_runtime_error_of_another_input()
        if not state["dev_update"]["window"]:
            return                            # dev_update_window('off'): no auto-display
        state["renders"] += 1
        try:
            _readout_follow_input()
            _render()
            _update_region_table_button()
            _update_attribution()
            if refresh_rows and state.get("shown_live") and not run_ctl.running:
                # 画像は今この瞬間に計算した結果。段の欄(キャッシュだけを読む)も追いつかせる
                # (★2026-11-12: + の直後に「未計算」のまま・つまみの途中で古い文字のままだった)
                _refresh_rows_after_live_render()
            update_stage_compare()
            _strip_schedule()
            _ab_schedule()
        except Exception as e:
            view.set_message(tr("Display error") + "\n\n%s\n\n" % truncate(e, 400)
                             + tr("(details: Problems list, Display · Analysis panel)"))
            inspector.setPlainText("display error: %s" % e)
            hist_view.clear(); state["result"] = None; state["raw"] = None
            report_error("Display error", e)
        update_actions()

    def _enable(cond, *widgets):
        """Set the enabled state, tolerating a widget whose C++ object was torn
        down. Some controls (e.g. b_save lives inside the primary graphics
        window) can be destroyed when a graphics window is detached/closed, yet a
        queued ``currentRowChanged`` still fires this sync afterwards — calling
        ``setEnabled`` on the dead QPushButton would raise
        ``RuntimeError: Internal C++ object already deleted`` and (via the slot)
        spam the console / abort the update. Skipping dead widgets keeps the
        surviving controls in sync instead."""
        for w in widgets:
            try:
                w.setEnabled(bool(cond))
            except RuntimeError:
                pass                      # widget was deleted (torn-down window) — skip it

    def update_actions():
        """Keep every action/button that needs a selection or a displayable result
        in step with the current state, so the UI never offers a dead command."""
        i = selected_index()
        n = len(model.stages)
        has_sel = 0 <= i < n
        has_res = isinstance(state.get("result"), np.ndarray)
        idle = not run_ctl.running
        _set_batch_execute_enabled(idle)
        _enable(has_sel, act_remove, b_rm, act_bypass)
        _enable(has_sel and i > 0, act_up, b_up)
        _enable(has_sel and i < n - 1, act_down, b_dn)
        _enable(has_res, act_save_res, b_save, act_3d, b_3d)
        _enable(n > 0, act_export, b_export, act_save_pipe, b_savep, act_clear)
        _enable(n > 0 and idle, act_step, b_step, act_dbg_step, act_reset, b_reset, act_dbg_reset)
        _enable(n > 0 and idle, act_runall, b_runall, act_dbg_run)
        _enable(idle and state.get("run_once_available", False), b_run_once)
        _enable(idle, run_current, b_percep, c_run, c_cont, c_step, act_run_sel, act_batch)

    def sync_stage_ui():
        """Sync the knob sliders / stage description / action states to the current
        selection. Does not render — callers own exactly one show_result()."""
        i = selected_index()
        valid = 0 <= i < len(model.stages)
        if valid:
            state["view_raw"] = False                 # selecting a stage leaves the raw view
        if valid:
            name, a, b = model.stages[i]
            specs = param_specs.spec_for(name)
            if getattr(win, "_knob_spec_op", None) != name:
                krow_a.set_spec(specs["a"]); krow_b.set_spec(specs["b"])
                win._knob_spec_op = name
            krow_a.set_knob(a); krow_b.set_knob(b)    # mirrors slider / typed / raw, no emit
            row = _op_row(name)
            a_role, b_role = op_arg_roles(name)
            if a_role and param_specs.is_generic(specs["a"]) and specs["a"].get("kind") != "unused":
                la.setText("%s  ·  %s" % (la.text(), a_role))
            if b_role and param_specs.is_generic(specs["b"]) and specs["b"].get("kind") != "unused":
                lb.setText("%s  ·  %s" % (lb.text(), b_role))
            stage_detail.setText(_stage_detail_text(row) if row else name)
            stage_detail_fit.refresh()
        else:
            stage_detail.setText(tr("select a stage to tune its knobs"))
        impl_toggle.setVisible(bool(valid and row and op_impl_source(name)))
        krow_a.set_enabled(valid); krow_b.set_enabled(valid)
        if valid:
            # M3: 表か spec が未使用と言うつまみは、値の欄も含めて動かせない(役割の表に無い op は止めない)
            for krow, lab, letter in ((krow_a, la, "a"), (krow_b, lb, "b")):
                if knob_use(name, letter)[0] == "unused":
                    krow.set_enabled(False)
                    if krow.spec.get("kind") != "unused":
                        lab.setText("%s  ·  %s" % (lab.text(), tr("unused by this op")))
        update_actions()

    def _stage_detail_text(row):
        """M4: 選んだ段の説明。実装の式は「Show the implementation」を押した時だけ(その op の枝。長い実装は
        :data:`IMPL_OPEN_LIMIT` 字で切って「…」を付ける —— つまみの欄を画面の外へ押し出さない)。"""
        if impl_toggle.isChecked():
            return op_signature_detail(row, impl_limit=IMPL_OPEN_LIMIT, mark_cut=True)
        return op_panel_signature(row)

    def _refresh_stage_detail(_on=None):
        i = selected_index()
        if 0 <= i < len(model.stages):
            row = _op_row(model.stages[i][0])
            if row:
                stage_detail.setText(_stage_detail_text(row)); stage_detail_fit.refresh()
    impl_toggle.toggled.connect(_refresh_stage_detail)

    def on_stage_selected():
        _ops_follow_upstream()
        sync_stage_ui()
        show_result()
        # the Program window follows the selection (HDevelop) — unless the user is
        # typing there, in which case their cursor is theirs
        i = selected_index()
        if 0 <= i < len(model.stages) and not code_edit.hasFocus() and not state.get("code_dirty"):
            _place_program_cursor(_stage_line(i))
        # step-through frontier: grey out variables past the current stage (Codex #8).
        # Guarded because early build-time selections fire before the helper is defined.
        getattr(win, "_mark_variable_frontier", lambda: None)()

    def _knob_changed(which, value, from_spin):
        """One knob (``which`` = 'a' | 'b') changed from ONE widget: write only that
        knob into the model and mirror it to the sibling widget. The untouched knob is
        never rewritten from a coarse widget (a slider is 2 decimals, a spin 3 — the
        model may hold more; F3 review finding).

        The per-stage summaries (model.step_states(), which re-runs every prefix and
        is therefore O(n^2) in the number of stages) are debounced onto a timer, so
        dragging a slider costs one pipeline evaluation per tick instead of n + 2."""
        i = selected_index()
        if not (0 <= i < len(model.stages)):
            return
        if getattr(win, "_knob_drag_base", None) is None:
            # first tick of a drag: capture the PRE-drag pipeline once; the settled
            # handler turns it into a single undo entry (drags coalesce)
            win._knob_drag_base = _Snap(_copy_stage(st) for st in model.stages)
        v = float(value)
        # The KnobRow already mirrored the value into the sibling widgets (signals
        # blocked) and refreshed the label in display units; only the model, the
        # dirty flag and ONE render remain here (F3 / C2 review findings kept).
        if which == "a":
            model.set_knobs(i, a=v)
        else:
            model.set_knobs(i, b=v)
        mark_dirty()
        settings_changed()
        import time as _t
        _now = _t.monotonic()
        _rows = _now - getattr(win, "_knob_rows_t", 0.0) >= 0.1     # 段の欄の作り直しは 100ms に 1 回まで(ドラッグ中の負荷)
        if _rows:
            win._knob_rows_t = _now
        show_result(refresh_rows=_rows)
        knob_timer.start(KNOB_DEBOUNCE_MS)

    def on_knob_a(val):
        """Slider a moved (slider position -> knob via the op's spec)."""
        _knob_changed("a", krow_a.pos_to_knob(val), from_spin=False)

    def on_knob_b(val):
        _knob_changed("b", krow_b.pos_to_knob(val), from_spin=False)

    def on_spin_a(val):
        """Raw spin a typed (exact 0..1 knob)."""
        _knob_changed("a", val, from_spin=True)

    def on_spin_b(val):
        _knob_changed("b", val, from_spin=True)

    def _on_row_changed(which, knob, source):
        """KnobRow callback: whichever widget emitted, the model gets the 0..1 knob."""
        _knob_changed(which, knob, from_spin=(source != "slider"))

    def on_knob_settled():
        """Debounce tail: refresh the summaries + commit ONE undo entry for the drag."""
        i = selected_index()
        try:
            if not run_ctl.running:
                model.step_states()                       # the settled drag runs the pipeline once (O(n))
        except Exception:
            pass                                          # a failing stage is recorded and shown in the rows
        refresh_stage_list(select=i if 0 <= i < len(model.stages) else None)
        base = getattr(win, "_knob_drag_base", None)
        win._knob_drag_base = None
        if base is not None and base != [_copy_stage(st) for st in model.stages]:
            win._undo_stack.append(base)
            if len(win._undo_stack) > _UNDO_CAP:
                del win._undo_stack[0]
            win._redo_stack.clear()
            _sync_undo_actions()

    knob_timer = QtCore.QTimer(win)
    knob_timer.setSingleShot(True)
    knob_timer.timeout.connect(on_knob_settled)

    # ---- undo / redo of pipeline edits (Codex #10) -------------------------- #
    # History of pipeline snapshots (each = a list of (op, a, b) tuples). Every
    # mutating action snapshots the CURRENT pipeline via push_undo() *before*
    # changing it; undo/redo swap between the stacks. A fresh edit forks history
    # (clears redo). Knob drags coalesce: the pre-drag state is captured on the
    # first tick and committed as one entry when the drag settles.
    win._undo_stack = []
    win._redo_stack = []
    win._knob_drag_base = None
    _UNDO_CAP = 100

    def _undo_target_is_text():
        """「元に戻す / やり直し」の相手は、フォーカスのある方: Program 欄(文面の Undo)か、それ以外(段の操作の Undo)。"""
        w = QtWidgets.QApplication.focusWidget()
        return w is not None and (w is code_edit or code_edit.isAncestorOf(w))

    def _sync_undo_actions(*_a):
        if _undo_target_is_text():
            d = code_edit.document()
            act_undo.setEnabled(d.isUndoAvailable()); act_redo.setEnabled(d.isRedoAvailable())
            return
        act_undo.setEnabled(bool(win._undo_stack))
        act_redo.setEnabled(bool(win._redo_stack))

    def _snapshot(label=None):
        # DEEP copy: each stage is a mutable [op, a, b] list that set_knobs edits in
        # place — a shallow list(model.stages) shared the inner lists, so dragging a
        # knob silently rewrote every snapshot already in the undo/redo stacks.
        # _copy_stage keeps the bypass flag; the label says what the edit was (undo/redo message).
        snap = _Snap(_copy_stage(st) for st in model.stages)
        snap.label = label
        return snap

    def push_undo(label=None):
        win._undo_stack.append(_snapshot(label))
        if len(win._undo_stack) > _UNDO_CAP:
            del win._undo_stack[0]
        win._redo_stack.clear()
        _sync_undo_actions()

    def _restore_stages(stages):
        # a pending knob debounce belongs to the pipeline we are leaving: its settled
        # handler would push the pre-drag state and clear redo AFTER this restore,
        # corrupting history (F8 review finding) — cancel it and forget its base
        knob_timer.stop()
        win._knob_drag_base = None
        model.stages = [_copy_stage(st) for st in stages]
        mark_dirty()
        refresh_stage_list(select=(len(model.stages) - 1) if model.stages else None)
        show_result()
        _sync_undo_actions()

    def undo():
        if not win._undo_stack:
            return
        snap = win._undo_stack.pop()
        lab = getattr(snap, "label", None)
        win._redo_stack.append(_snapshot(lab))
        _restore_stages(snap)
        flash(tr("undo %s(%d more)") % ((lab + " ") if lab else "", len(win._undo_stack)))

    def redo():
        if not win._redo_stack:
            return
        snap = win._redo_stack.pop()
        lab = getattr(snap, "label", None)
        win._undo_stack.append(_snapshot(lab))
        _restore_stages(snap)
        flash(tr("redo %s(%d more)") % ((lab + " ") if lab else "", len(win._redo_stack)))
    def undo_focused():
        """Edit ▸ Undo: Program 欄にフォーカスがあれば文面を、そうでなければ段の操作を戻す。"""
        if _undo_target_is_text():
            code_edit.undo()
        else:
            undo()
        _sync_undo_actions()

    def redo_focused():
        if _undo_target_is_text():
            code_edit.redo()
        else:
            redo()
        _sync_undo_actions()
    win._undo = undo
    win._redo = redo
    win._undo_focused = undo_focused
    win._redo_focused = redo_focused
    win._sync_undo_actions = _sync_undo_actions
    win._push_undo = push_undo

    def add_op(item, raise_tab=True):
        """Insert the op of *item* after the insertion point. ``raise_tab=False`` (Enter in the search box)
        leaves the tabs as they are — see ``_show_pipeline_tab_once``. True when a stage (or, with unapplied
        Program edits, a Program line) went in."""
        name = item.data(QtCore.Qt.UserRole)
        if not name:
            return False
        row = _op_row(name)
        _ok, _why = op_insertable(name, row)
        if not _ok:
            # ★2026-11-13: 索引には載っているが 1 入力の段として入れられない op(一般アルゴリズム・2 入力・
            # optional backend が未導入)。以前は add_stage の KeyError がスロットの中で消えて、何も起きなかった。
            # 理由は UI の言語で、ステータスバーと + ボタンの上の欄の両方に出す(初回起動の点検 S2)。
            _say = not_insertable_text(name, _why)
            flash(_say); op_param.setText(_say); op_param_fit.refresh()
            return False
        a_val, b_val = op_a_spin.value(), op_b_spin.value()
        line = "%s (%r, %r)" % (name, float(a_val), float(b_val))   # repr: full precision
        if state.get("code_dirty"):
            # The Program window holds unapplied hand edits: the pipeline and the text
            # are already out of step, so insert the LINE only (at the cursor, HDevelop
            # operator-window semantics) and let Apply bring the pipeline in line —
            # never clobber what the user typed (Codex #9).
            ln = _insert_program_line(line, code_edit.textCursor().blockNumber() + 1)
            code_status.setText("● inserted %s on line %d — Apply to run the program" % (name, ln))
            flash(tr("inserted `%s` at line %d of the Program (Apply to run)") % (line, ln))
            return True
        push_undo()
        # Insertion point = the Program cursor (which follows the selected stage, so a
        # selected stage still means "insert right after it"; no selection = the end).
        # (one rule, shared with the operator browser's type filter: _ops_insert_position)
        newpos = _ops_insert_position()
        model.add_stage(name, a_val, b_val)
        last = len(model.stages) - 1
        if newpos < last:
            model.move_stage(last, newpos)
        # lockstep text edit: the line lands after the cursor line and the
        # stage<->line map shifts with it, so the gutter stays right even if the
        # regenerating sync below is skipped (editor focused / dev_update off)
        anchor = _stage_line(newpos - 1) if newpos > 0 else (len(state.get("dev_lines") or []))
        ln = _insert_program_line(line, anchor)
        lines = state.get("stage_lines")
        if lines is not None:
            lines = [l + 1 if l > anchor else l for l in lines]
            lines.insert(newpos, ln)
            _set_stage_lines(lines)
        mark_dirty()
        refresh_stage_list(select=newpos)
        # ★2026-11-15(PR #316 の独立レビュー 3 回目): 前の Enter の「入れませんでした」の文を消す。残すと、入れた
        # 後も最大 6 秒「追加していません」と読めた。段の計算が出す文(エラー等)は、この後の show_result が出す。
        status.clearMessage()
        show_result()
        _place_program_cursor(_stage_line(newpos))
        if raise_tab:
            _show_pipeline_tab_once()
        return True

    def _show_pipeline_tab_once():
        """気づける入口(2026-11-13、初回起動の点検): この窓で最初の op を入れた時に 1 度だけ、段ごとの途中の絵・個数・
        時間・メモリとつまみのある「処理手順と調整」のタブを前へ(op の一覧と同じ所にタブで重なり、隠れている時だけ)。

        ★2026-11-15(PR #316 の独立レビュー): 前へ出す時は、キーボードの焦点も段の一覧へ移す。従来は焦点が隠れた
        op の一覧の側(検索欄・一覧・+ ボタン)に残り、続けて打った字や Enter が見えない所で op を足していた。
        検索欄の Enter で入れた時はタブを切り替えない(``add_op(..., raise_tab=False)``)—— 検索欄は見えたまま、
        続けて打つ字はそこに入る。"""
        if state.get("pipeline_tab_shown") or len(model.stages) != 1:
            return
        state["pipeline_tab_shown"] = True
        try:
            if dock_pipe in win.tabifiedDockWidgets(dock_ops) and dock_pipe.visibleRegion().isEmpty():
                dock_pipe.raise_()
                _fw = win.focusWidget()
                if _fw is not None and (_fw is dock_ops or dock_ops.isAncestorOf(_fw)):
                    stage_list.setFocus(QtCore.Qt.OtherFocusReason)
        except Exception as exc:                            # noqa: BLE001 -- 入口のために段の追加を落とさない
            _log_soft_failure("could not bring the pipeline tab forward", exc)

    def _insert_program_line(text, after_line):
        """Insert *text* as a new editor line after 1-based *after_line* (0 = at the
        top). Signals are blocked so the edit is not mistaken for typing (code_dirty).
        Returns the 1-based line number the text landed on."""
        doc = code_edit.document()
        n = doc.blockCount()
        body = code_edit.toPlainText()
        if not model.stages and _is_empty_program_text(body):
            body, n, after_line = "", 0, 0            # replace the placeholder comment
        code_edit.blockSignals(True)
        try:
            cur = QtGui.QTextCursor(doc)
            if n == 0 or not body:
                code_edit.setPlainText(text)
                ln = 1
            elif after_line <= 0:
                cur.movePosition(QtGui.QTextCursor.Start)
                cur.insertText(text + "\n")
                ln = 1
            else:
                blk = doc.findBlockByNumber(min(after_line, n) - 1)
                cur.setPosition(blk.position())
                cur.movePosition(QtGui.QTextCursor.EndOfBlock)
                cur.insertText("\n" + text)
                ln = min(after_line, n) + 1
        finally:
            code_edit.blockSignals(False)
        return ln

    def _place_program_cursor(line):
        """Move the Program cursor to a 1-based line (HDevelop: the program window
        follows the selected stage / the freshly inserted operator)."""
        try:
            doc = code_edit.document()
            blk = doc.findBlockByNumber(max(0, min(int(line), doc.blockCount()) - 1))
            cur = QtGui.QTextCursor(blk)
            cur.movePosition(QtGui.QTextCursor.EndOfBlock)
            code_edit.setTextCursor(cur)
        except Exception as e:
            _log_soft_failure("could not place the program cursor", e)
    win._insert_program_line = _insert_program_line
    win._place_program_cursor = _place_program_cursor

    def run_op_once(name=None, base=None):
        """HDevelop single-step: apply the selected operator ONCE with the a, b from
        the operator panel to the loaded image, and show the result in a graphics
        window. The pipeline is NOT modified (a scratch preview)."""
        if _refuse_if_busy():
            return
        cur = op_list.currentItem()
        if name is None:
            if cur is None or not cur.data(QtCore.Qt.UserRole):
                _say = tr("Select an operator from the list first.")
                op_param.setText(_say); flash(_say)       # P-10: not silent
                return
            name = cur.data(QtCore.Qt.UserRole)
        row = _op_row(name)
        if row and row.get("backend") == "general":
            flash(not_insertable_text(name, "general"))       # M9: S2 と同じ文(UI の言語)
            return
        if api.find_op(name) is None and op_is_ledger(name):
            # M13: ライブラリの英語の文のモーダルではなく、台帳の op の窓を今の画像で開く
            flash(not_insertable_text(name, "ledger"))
            win._open_ledger_runner(name, prefer_image=True)
            return
        base = _search_current_value() if base is None else base
        if base is None:
            flash("load an image first (File ▸ Open image / Synthetic demo)")
            return
        a, b = op_a_spin.value(), op_b_spin.value()
        mark = api._bs.mark()
        try:
            out = api.apply(base, name, a, b)
        except Exception as e:
            report_error("Run once", e, op_name=name, inputs=[base])
            return
        # ★fallback は画面に出す(2026-09-19、GenSpark 第 10 報 N16): グレー画像に edges_color(color 入力)を
        # Run once すると、ライブラリは台帳に記録して sort の既定値を返すが、GUI は「ran … once」としか
        # 言わなかった。結果の窓には**既定値**が映っているので、それを結果だと思わせてはいけない。
        fell = api._bs.events_since(mark)
        title = "%s (a=%.2f, b=%.2f)" % (name, a, b)
        if fell:
            title += " — FALLBACK"
        pm = None
        if isinstance(out, np.ndarray) and out.ndim in (2, 3):
            qi = _to_qimage(apply_display(out, display.currentText()), QtGui)
            pm = QtGui.QPixmap.fromImage(qi) if qi is not None else None
        if pm is not None:
            cur = win._current_gfx
            if cur is None or cur is win._primary_gsub or cur not in win._graphics_windows:
                # default (current = the resident main window): open a fresh scratch
                # window so the single-shot preview never clobbers the pipeline result
                new_graphics_window(pm, title)
                if fell:
                    flash(tr("⚠ ran %s once but it FELL BACK (%s) — the window shows the sort fallback, not a result")
                          % (name, fell[-1]["error"][:110]))
                else:
                    flash(tr("ran %s once — result in a new graphics window (pipeline unchanged)") % name)
            else:
                # a secondary window is current: reuse it (HDevelop dev_display) so
                # repeated Run-once tuning doesn't spawn a new window every time
                v = _current_view()
                v.set_pixmap(pm); v.fit(); v.set_data(out)
                flash(tr("ran %s once → Graphics %d (pipeline unchanged)") % (name, _current_handle()))
        else:                                   # scalar feature / contour: no raster preview
            d = inspect_result(out)
            flash(tr("ran %s once → %s (pipeline unchanged)") % (name, d.get("value", d.get("kind", "result"))))
        win._last_run_once = {"op": name, "a": a, "b": b, "result": out}
    win._run_op_once = run_op_once
    win._op_arg_spins = (op_a_spin, op_b_spin)
    win._op_list = op_list
    win._op_buttons = {"insert": b_insert, "run_once": b_run_once, "help": b_help}
    win._op_list = op_list            # exposed for tests (verify the general tier is read-only)
    win._op_param = op_param          # the line above the + button (signature / why an op was not added)

    class _OpTipFilter(QtCore.QObject):
        """Hovering an op row shows that op's own one-sentence description (first sentence of its help page in the
        UI language); the page is read on first hover, not for all ~1000 rows at start-up (P-12)."""
        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.ToolTip:
                item = op_list.itemAt(ev.pos())
                name = item.data(QtCore.Qt.UserRole) if item is not None else None
                row = (_row_by_name.get(name) or _op_row(name)) if isinstance(name, str) and name else None
                if row:
                    _tip = op_tooltip(row, _UI_LANG["code"])
                    _why = item.data(QtCore.Qt.UserRole + 5)
                    if _why in NOT_INSERTABLE_TEXT:                # 入れられない行は、理由を先に
                        _tip = not_insertable_text(name, _why) + "\n\n" + _tip
                    QtWidgets.QToolTip.showText(ev.globalPos(), _tip, op_list)
                    return True
            return False
    _op_tip_filter = _OpTipFilter(win)
    op_list.viewport().installEventFilter(_op_tip_filter)
    win._op_tip_filter = _op_tip_filter
    win._op_row_tooltip = lambda name: op_tooltip(_row_by_name.get(name) or _op_row(name), _UI_LANG["code"])
    win._search = search              # exposed for tests (keyboard op insertion)
    win._op_names = op_names          # image-only names fed to the code parser / help picker

    def _select_var_row(row):
        """Highlight a variable in the Variable window (step-execution sync)."""
        if 0 <= row < var_list.count():
            var_list.setCurrentRow(row)
    win._select_var_row = _select_var_row

    def step_to(i):
        if _refuse_if_busy():
            return
        if not (0 <= i < len(model.stages)):
            return
        if stage_list.count() != len(model.stages):          # self-heal a desynced UI list
            refresh_stage_list(select=i)
        stage_list.setCurrentRow(i)                          # triggers show_result for that step
        try:
            model.result_upto(i)                             # a step/run computes up to here (a no-op if the view just did)
        except Exception:
            pass                                             # the failing stage is recorded and shown in the rows
        refresh_stage_list(select=i, sync_code=False)         # the step has run: rows now read its cache
        _select_var_row(i + 1)                               # sync: highlight this step's output var
        flash("step %d/%d — %s (showing this stage's result)"
              % (i + 1, len(model.stages), model.stages[i][0]))
    win._step_to = step_to

    def reset_to_raw():
        """Show the pre-pipeline (raw) image — the start of the step-through."""
        if _refuse_if_busy():
            return
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:                  # Python のモード: 止まっている Debug を終え、入力を見せる
            _pm.reset(); return
        state["view_raw"] = True
        if stage_list.currentRow() == -1:
            on_stage_selected()                             # no row change -> refresh explicitly
        else:
            stage_list.setCurrentRow(-1)                    # currentRowChanged -> on_stage_selected

    def load_sample(idx):
        """Load the sample pipeline at *idx* of the combo. True when it was loaded; False when the discard prompt
        was cancelled or the sample could not be read (the caller must not go on as if it had been loaded)."""
        if idx <= 0:
            return False
        if not confirm_discard("Load sample pipeline"):
            samples.blockSignals(True); samples.setCurrentIndex(0); samples.blockSignals(False)
            return False
        try:
            snap = [_copy_stage(st) for st in model.stages]
            model.load_recipe(samples.itemText(idx))
        except Exception as e:
            report_error("Sample pipeline", e); return False
        win._undo_stack.append(snap)          # only a SUCCESSFUL load forks history
        if len(win._undo_stack) > _UNDO_CAP:
            del win._undo_stack[0]
        win._redo_stack.clear(); _sync_undo_actions()
        mark_dirty()
        state["sample_stages"] = _pipeline_saved_form()              # M10: 見本のままなら未保存と言わない
        _set_title()
        refresh_stage_list(select=len(model.stages) - 1)
        show_result()
        flash(tr("loaded sample '%s' — its code is now in the Program panel") % samples.itemText(idx))
        try:                                  # surface the code so the sample is easy to read/run
            win._docks["program"].show(); win._docks["program"].raise_()
        except Exception:
            pass
        return True

    def remove():
        i = selected_index()
        if 0 <= i < len(model.stages):
            push_undo("remove")
            model.remove_stage(i)
            mark_dirty()
            n = len(model.stages)
            # keep a neighbour selected so the operation target isn't lost after a
            # delete (Codex #11) — the stage now at i, or the new last one
            sel = min(i, n - 1) if n > 0 else None
            refresh_stage_list(select=sel)
            show_result()

    def move(delta):
        i = selected_index(); j = i + delta
        if 0 <= i < len(model.stages) and 0 <= j < len(model.stages):
            push_undo()
            model.move_stage(i, j); mark_dirty()
            refresh_stage_list(select=j); show_result()

    def toggle_bypass_ui():
        """Switch the selected stage off / on (it keeps its place and knobs). One undo entry, labelled 'bypass'."""
        i = selected_index()
        if not (0 <= i < len(model.stages)):
            return
        push_undo("bypass")
        on = model.toggle_bypass(i)
        mark_dirty()
        refresh_stage_list(select=i); show_result()
        flash("stage %d (%s) %s" % (i + 1, model.stages[i][0], "bypassed" if on else "switched on again"))
    win._toggle_bypass = toggle_bypass_ui

    def duplicate_stage_ui():
        i = selected_index()
        if 0 <= i < len(model.stages):
            push_undo()
            j = model.duplicate_stage(i); mark_dirty()
            refresh_stage_list(select=j); show_result()

    def move_to_end(to_top):
        i = selected_index(); n = len(model.stages)
        if not (0 <= i < n):
            return
        j = 0 if to_top else n - 1
        if j != i:
            push_undo()
            model.move_stage(i, j); mark_dirty()
            refresh_stage_list(select=j); show_result()

    def _file_has_colour(path):
        """ファイルが色を持つか(3 チャネルで、チャネルどうしが違う)。判定に失敗したら False(案内は飾り)。"""
        # ★2026-11-12: 全画素を float64 のカラーで復号し直していた(8000×6000 の JPEG で 0.96 秒・2.46 GB)。
        # Pillow があれば、ヘッダのモードを見てから 256 px 以内に縮めた絵で比べる。無ければ小さいファイルだけ従来の道。
        try:
            try:
                from PIL import Image
            except ImportError:
                Image = None
            if Image is not None:
                with Image.open(path) as im:
                    if im.mode in ("1", "L", "LA", "I", "F") or im.mode.startswith("I;16"):
                        return False
                    im.draft("RGB", (256, 256))                         # JPEG は復号の段階で縮める
                    small = im.convert("RGB")
                    small.thumbnail((256, 256))
                    c = np.asarray(small)
            else:
                if os.path.getsize(path) > 8 * 1024 * 1024:
                    return False
                c = np.asarray(imgio.load(path, color=True))
            return bool(c.ndim == 3 and c.shape[2] >= 3
                        and (np.any(c[..., 0] != c[..., 1]) or np.any(c[..., 1] != c[..., 2])))
        except Exception:                                                              # noqa: BLE001
            return False
    win._file_has_colour = _file_has_colour

    def _load_image_path(path):
        try:
            arr = imgio.load(path)                # missing / undecodable / permission
        except Exception as e:
            report_error("Could not open image", e, open_path=path); return False
        model.set_image(arr)
        state["image_path"] = os.path.abspath(path)
        state["input_sample"] = None
        model.input_path = state["image_path"]        # snapshots (A / B) compare the input by file
        model.kept_input_ref = None
        state["input_notes"] = []                     # notes belong to the previously opened project's input
        state["input_pending"] = None                 # an explicitly opened image resolves saved-input choice
        view.set_notice(None)
        state["fit_next"] = True                      # a new image should fit the view
        _push_recent(path); _set_title()
        # ★P-17(2026-11-12): カラーのファイルは輝度にして読む(処理列は 2-D)。黙って灰色にせず、そう言う。
        if _file_has_colour(path):
            flash(tr("loaded %s — a colour file, read as greyscale (the pipeline works on one channel)")
                  % os.path.basename(path))
        else:
            flash(tr("loaded %s") % os.path.basename(path))
        show_result()
        return True

    _load_image_path = studio_panels.brand_wrap(       # the corner says what is being opened (2026-11-13)
        win._brand, _load_image_path, lambda p: tr(studio_panels.S_OPENING) % os.path.basename(str(p)))
    win._load_image_path = _load_image_path          # exposed for tests

    def load_image():
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            win, "Open image", _proj_path("image"), "Images (%s)" % " ".join("*" + e for e in IMAGE_FILE_EXTS))
        if path:
            return _load_image_path(path)
        return False

    def use_demo():
        model.set_image(demo_image()); state["fit_next"] = True
        state["image_path"] = None; state["input_notes"] = []      # not a file: nothing to reference when saving
        state["input_sample"] = "__demo__"
        model.input_path = None
        # Menu choices are explicit input choices, so they replace a reference retained by "Keep".
        # メニューからの選択は明示的な入力選択なので、「現在画像を使う」で保持した参照を置き換える。
        model.kept_input_ref = None
        _set_title()                                   # 題に前の画像のファイル名を残さない(見本の画像と同じ)
        show_result()

    def load_sample_image(name):
        """Load one of the collected, license-clean sample images (sample_images.py)."""
        try:
            import sample_images
            model.set_image(sample_images.load(name))
        except Exception as e:
            report_error("Could not load sample image", "%s\n\n%s" % (name, e)); return
        state["image_path"] = None; state["input_notes"] = []
        state["input_sample"] = name
        model.input_path = None
        model.kept_input_ref = None                  # 見本の選択も明示入力。A selected sample is explicit input.
        state["fit_next"] = True
        # ★2026-11-15(PR #316 の独立レビュー 3 回目): 題を付け直す。従来は前に開いた写真のファイル名が題に残った
        # (File ▸ Sample images でも、M12 で入口が増えた検索の「見本を開く」でも)。
        _set_title()
        flash(tr("loaded sample image: %s") % name); show_result()
    load_sample_image = studio_panels.brand_wrap(
        win._brand, load_sample_image, lambda n: tr(studio_panels.S_SAMPLE) % n,
        ok=lambda _r, n: state.get("input_sample") == n)
    win._load_sample_image = load_sample_image

    def first_launch_scene():
        """利用者が起動した窓が最初に見せる画像(``main()`` が呼ぶ。初回起動の点検 M2)。

        :data:`STARTUP_SAMPLE_IMAGE` を File ▸ Sample images と同じ読み方で開く。同梱されていない時は合成の
        デモ画像のまま(``build_window()`` の既定)。開けたら True。"""
        try:
            import sample_images
            if sample_images.path(STARTUP_SAMPLE_IMAGE) is None:
                return False
        except Exception as exc:                            # noqa: BLE001 -- 見本が読めない環境でも起動は続ける
            _log_soft_failure("could not find the startup sample image", exc)
            return False
        load_sample_image(STARTUP_SAMPLE_IMAGE)
        return state.get("input_sample") == STARTUP_SAMPLE_IMAGE
    win._first_launch_scene = first_launch_scene

    def load_visual_demo():
        """dev_* visualization demo: load the coins sample image and a Program that
        actually USES the HDevelop dev_set_draw / dev_set_color / dev_disp_text ops."""
        if not confirm_discard("Load the dev_* demo"):
            return
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:      # Python の文面を置き換えない: パイプラインのモードへ(Python の文面は残る)
            _pm.set_mode("pipeline", announce=False)
            if _pm.active:
                return                          # 実行中などで切り替えられなかった
        load_sample_image(HDEV_VISUAL_DEMO_IMAGE)
        code_edit.setPlainText(HDEV_VISUAL_DEMO)
        apply_program()
        try:
            win._docks["program"].show(); win._docks["program"].raise_()
        except Exception:
            pass
        flash("loaded dev_* visualization demo")
    win._load_visual_demo = load_visual_demo

    def _result_array():
        """The pipeline OUTPUT array (state['raw']); the display-transformed view
        (state['result']) is what 'Save view as shown' writes (F10 review finding)."""
        raw = state.get("raw")
        return raw if isinstance(raw, np.ndarray) else None

    def _save_array(arr, title, default, what):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(win, title, _proj_path("result", default),
                                                        "PNG (*.png);;All files (*)")
        if not path:
            return
        try:
            atomic_write(path, lambda temporary: imgio.save(temporary, arr),
                         suffix=os.path.splitext(path)[1] or ".tmp")
        except Exception as e:
            report_error("Could not save %s" % what, "%s\n\n%s" % (path, e)); return
        # Ctrl+S saves a PNG of the RESULT; the dirty '*' tracks the PIPELINE. If the
        # pipeline has unsaved edits, say which key saves it so the star isn't a mystery.
        if state.get("dirty") and model.stages:
            flash(tr("saved %s  ·  (Ctrl+Shift+S saves the pipeline itself)") % os.path.basename(path))
        else:
            flash(tr("saved %s") % os.path.basename(path))

    def save_result():
        arr = _result_array()
        if arr is None:
            flash("nothing to save — run the pipeline first"); return
        _save_array(arr, "Save result (pipeline output)", "result.png", "result")

    def save_view():
        if not isinstance(state.get("result"), np.ndarray):
            flash("nothing to save — run the pipeline first"); return
        _save_array(state["result"], "Save view as shown", "view.png", "view")

    def save_both():
        arr = _result_array()
        if arr is None:
            flash("nothing to save — run the pipeline first"); return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(win, tr("Save to"), _proj_path("result", "result"), "All files (*)")
        if not path:
            return
        try:
            rng = state.get("display_range") or _range_for(arr)
            written = studio_display.save_outputs(
                arr, rng, os.path.splitext(path)[0], "both", display_rgb=state.get("result"))
        except Exception as e:
            report_error(tr("Could not save"), e); return
        flash(tr("Saved: %s") % ", ".join(os.path.basename(str(p)) for p in written))

    def save_raw_numeric():
        arr = _result_array()
        if arr is None:
            flash("nothing to save — run the pipeline first"); return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(win, tr("Save the raw values"), _proj_path("result", "result.npy"),
                                                        "NumPy (*.npy)")
        if not path:
            return
        try:
            rng = state.get("display_range") or _range_for(arr)
            written = studio_display.save_outputs(arr, rng, os.path.splitext(path)[0], "raw")
        except Exception as e:
            report_error(tr("Could not save"), e); return
        flash(tr("Saved: %s") % os.path.basename(str(written[0])))

    save_menu = QtWidgets.QMenu(b_save)
    save_raw_action = save_menu.addAction("○ Raw values")
    save_display_action = save_menu.addAction("○ Displayed image")
    save_both_action = save_menu.addAction("○ Both")
    save_raw_action.triggered.connect(save_raw_numeric)
    save_display_action.triggered.connect(save_view)
    save_both_action.triggered.connect(save_both)
    b_save.setMenu(save_menu); b_save.setPopupMode(QtWidgets.QToolButton.MenuButtonPopup)
    win._save_output_actions = {"raw": save_raw_action, "display": save_display_action,
                                "both": save_both_action}

    def _save_secondary_view(gv):
        """Save button / right-click Save of a secondary graphics window: its data
        array when known (full precision), else exactly the pixmap it shows."""
        data = getattr(gv, "_data", None)
        if isinstance(data, np.ndarray) and data.ndim in (2, 3):
            _save_array(data, "Save graphics window", "graphics.png", "graphics window")
            return
        pm = gv._item.pixmap()
        if pm.isNull():
            flash("nothing to save in this window"); return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(win, "Save graphics window", "graphics.png",
                                                        "PNG (*.png);;All files (*)")
        if not path:
            return
        try:
            def write(temporary):
                if not pm.save(temporary):
                    raise OSError("image encoder refused the temporary output")
            atomic_write(path, write, suffix=os.path.splitext(path)[1] or ".tmp")
        except Exception as exc:
            report_error("Could not save graphics window", exc); return
        flash(tr("saved %s") % os.path.basename(path))
    win._save_secondary_view = _save_secondary_view

    def copy_result():
        arr = _result_array()
        if arr is None:
            flash("nothing to copy — run the pipeline first"); return
        qi = _to_qimage(arr, QtGui)
        if qi is not None:
            QtWidgets.QApplication.clipboard().setImage(qi)
            flash("copied result image (pipeline output) to clipboard")

    def export():
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle("Export"); v = QtWidgets.QVBoxLayout(dlg)
        tag_dialog(dlg, "editor")
        def _script():
            return model.export_standalone(input_path=state.get("image_path"),
                                           sample=state.get("input_sample"))
        text = '--ops "' + model.ops_string() + '"\n\n' + _script()
        te = QtWidgets.QPlainTextEdit(); te.setPlainText(text); te.setReadOnly(True)
        te.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        v.addWidget(te)
        row = QtWidgets.QHBoxLayout(); row.addStretch(1)
        b_copy = QtWidgets.QPushButton("Copy"); b_copy.setToolTip("Copy the export text to the clipboard")
        b_savepy = QtWidgets.QPushButton("Save .py…"); b_savepy.setProperty("accent", True)
        b_savepy.setToolTip("Save the runnable pipeline as a Python file")
        row.addWidget(b_copy); row.addWidget(b_savepy); v.addLayout(row)

        def _copy_export():
            QtWidgets.QApplication.clipboard().setText(text)
            flash("copied export to the clipboard")

        def _save_py():
            path, _ = QtWidgets.QFileDialog.getSaveFileName(dlg, "Save pipeline as Python",
                                                            "pipeline.py", "Python (*.py)")
            if not path:
                return
            try:
                def write(temporary):
                    with open(temporary, "w", encoding="utf-8", newline="") as handle:
                        handle.write(_script())
                atomic_write(path, write, suffix=".py")
            except Exception as e:
                report_error("Could not save Python", "%s\n\n%s" % (path, e)); return
            flash("saved " + os.path.basename(path))
        b_copy.clicked.connect(_copy_export); b_savepy.clicked.connect(_save_py)
        dlg.setModal(False); win._export_dlg = dlg    # non-modal: keep working while it is open
        dlg.resize(560, 400); dlg.show()

    def verify_exported_python():
        """Small IDE-facing shell around the Qt-free round-trip verifier."""
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("Verify exported Python"))
        lay = QtWidgets.QVBoxLayout(dlg)
        form = QtWidgets.QFormLayout()
        atol = QtWidgets.QDoubleSpinBox(); atol.setDecimals(12); atol.setRange(0, 1e9); atol.setValue(1e-8)
        rtol = QtWidgets.QDoubleSpinBox(); rtol.setDecimals(12); rtol.setRange(0, 1e9); rtol.setValue(1e-5)
        nan = QtWidgets.QComboBox(); nan.addItems(["same_positions", "ignore", "strict"])
        form.addRow("Absolute tolerance", atol); form.addRow("Relative tolerance", rtol)
        form.addRow("NaN policy", nan); lay.addLayout(form)
        result = QtWidgets.QLabel(tr("Ready to compare every stage.")); result.setWordWrap(True)
        lay.addWidget(result)
        row = QtWidgets.QHBoxLayout()
        b_editor = QtWidgets.QPushButton(tr("Open exported code"))
        b_first = QtWidgets.QPushButton(tr("Go to first mismatch")); b_first.setEnabled(False)
        b_run = QtWidgets.QPushButton(tr("Compare")); b_run.setProperty("accent", True)
        row.addWidget(b_editor); row.addWidget(b_first); row.addStretch(1); row.addWidget(b_run)
        lay.addLayout(row)

        def script_text():
            return studio_roundtrip.export_script(model, model._current_input_ref())

        def compare_now():
            if model.image is None or not model.stages:
                result.setText(tr("Load an input and add at least one stage first.")); return
            b_run.setEnabled(False); result.setText(tr("Running exported Python in isolation…"))
            QtWidgets.QApplication.processEvents()
            try:
                gui = {i: model.result_upto(i) for i in range(len(model.stages))}
                exported = studio_roundtrip.run_exported(script_text(), model.image)
                report = studio_roundtrip.compare_results(
                    gui, exported, atol=atol.value(), rtol=rtol.value(), nan_policy=nan.currentText())
            except Exception as exc:
                result.setText(tr("Verification could not run: %s") % truncate(exc, 500))
                report_error("Verify exported Python", exc)
            else:
                state["roundtrip_report"] = report
                result.setText(report.describe(_UI_LANG.get("code", "en")))
                b_first.setEnabled(report.first_mismatch is not None)
                refresh_problems(model.cached_step_states())
                flash(tr("Export verification: PASS") if report.ok else tr("Export verification: mismatch"))
            finally:
                b_run.setEnabled(True)

        def first_mismatch():
            report = state.get("roundtrip_report")
            if report is not None and report.first_mismatch is not None:
                stage_list.setCurrentRow(report.first_mismatch)

        b_editor.clicked.connect(lambda _=False: insert_code_into_editor(script_text(), "pipeline_roundtrip.py"))
        b_first.clicked.connect(lambda _=False: first_mismatch())
        b_run.clicked.connect(lambda _=False: compare_now())
        dlg.setModal(False); dlg.resize(580, 230); dlg.show()
        win._roundtrip_dlg = dlg

    def show_batch_dialog():
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("Apply this pipeline to a folder"))
        lay = QtWidgets.QVBoxLayout(dlg)
        form = QtWidgets.QFormLayout()
        folder_row = QtWidgets.QWidget(); folder_lay = QtWidgets.QHBoxLayout(folder_row)
        folder_lay.setContentsMargins(0, 0, 0, 0)
        folder = QtWidgets.QLineEdit(); choose_folder = QtWidgets.QPushButton(tr("Choose…"))
        folder_lay.addWidget(folder, 1); folder_lay.addWidget(choose_folder)
        patterns = QtWidgets.QLineEdit("*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp")
        recursive = QtWidgets.QCheckBox(tr("Include subfolders"))
        count = QtWidgets.QLabel(tr("%d image(s) to process") % 0)
        form.addRow(tr("Input folder"), folder_row); form.addRow(tr("Patterns"), patterns)
        form.addRow("", recursive); form.addRow("", count)
        output_row = QtWidgets.QWidget(); output_lay = QtWidgets.QHBoxLayout(output_row)
        output_lay.setContentsMargins(0, 0, 0, 0)
        output = QtWidgets.QLineEdit(); choose_output = QtWidgets.QPushButton(tr("Choose…"))
        output_lay.addWidget(output, 1); output_lay.addWidget(choose_output)
        policy = QtWidgets.QComboBox()
        policy.addItem(tr("Do not overwrite"), "skip"); policy.addItem(tr("Overwrite"), "overwrite")
        policy.addItem(tr("Add a number"), "suffix")
        save_image = QtWidgets.QCheckBox(tr("Final image")); save_image.setChecked(True)
        save_csv = QtWidgets.QCheckBox(tr("Numeric CSV")); save_csv.setChecked(True)
        saves = QtWidgets.QWidget(); saves_lay = QtWidgets.QHBoxLayout(saves)
        saves_lay.setContentsMargins(0, 0, 0, 0); saves_lay.addWidget(save_image); saves_lay.addWidget(save_csv)
        form.addRow(tr("Output folder"), output_row); form.addRow(tr("If the file exists"), policy)
        form.addRow(tr("What to save"), saves); lay.addLayout(form)

        preview = QtWidgets.QGroupBox(tr("Check one image first"))
        preview_lay = QtWidgets.QHBoxLayout(preview)
        preview_buttons = {}
        for key, label in (("first", tr("First")), ("middle", tr("Middle")), ("last", tr("Last")),
                           ("select", tr("Choose…"))):
            button = QtWidgets.QPushButton(label); preview_lay.addWidget(button)
            preview_buttons[key] = button
        lay.addWidget(preview)
        summary = QtWidgets.QLabel(""); summary.setWordWrap(True); lay.addWidget(summary)
        failures = QtWidgets.QPushButton(tr("Show failures")); failures.setEnabled(False)
        execute = QtWidgets.QPushButton(tr("Run batch")); execute.setProperty("accent", True)
        buttons = QtWidgets.QHBoxLayout(); buttons.addWidget(failures); buttons.addStretch(1)
        buttons.addWidget(execute); lay.addLayout(buttons)
        fields = {"folder": folder, "patterns": patterns, "recursive": recursive,
                  "count": count, "output": output, "policy": policy,
                  "save_image": save_image, "save_csv": save_csv,
                  "execute": execute, "preview": preview_buttons, "ready": False}
        batch_dialog_fields.append(fields)
        win._batch_dialog_fields = fields
        win._batch_summary_label = summary
        win._batch_failures_button = failures
        current_files = []

        def pattern_values():
            return tuple(item for item in re.split(r"[;,\s]+", patterns.text().strip()) if item)

        def refresh_files(set_default=False):
            nonlocal current_files
            try:
                current_files = studio_batch.list_inputs(
                    folder.text(), pattern_values(), recursive.isChecked())
            except ValueError as exc:
                current_files = []; fields["ready"] = False
                count.setText(tr("%d image(s) to process") % 0 + " · %s" % exc)
                execute.setEnabled(False)
            else:
                fields["ready"] = True
                count.setText(tr("%d image(s) to process") % len(current_files))
                execute.setEnabled(not run_ctl.running)
                if set_default or not output.text().strip():
                    output.setText(str(os.path.join(folder.text(), "results")))
            return current_files

        def build_plan():
            files = refresh_files()
            return studio_batch.BatchPlan(
                files, output.text(), policy.currentData(),
                {"final_image": save_image.isChecked(), "numeric_csv": save_csv.isChecked()},
                folder.text())

        def select_folder():
            selected = QtWidgets.QFileDialog.getExistingDirectory(dlg, tr("Input folder"))
            if selected:
                folder.setText(selected); refresh_files(True)

        def select_output():
            selected = QtWidgets.QFileDialog.getExistingDirectory(dlg, tr("Output folder"))
            if selected:
                output.setText(selected)

        def run_preview(which):
            try:
                files = refresh_files()
                selected = studio_batch.preview_pick(files, which)
                snapshot = _run_snapshot(model, run_ctl.generation + 1)
                value = _run_batch_value(snapshot, selected)["final_image"]
            except Exception as exc:
                report_error(tr("Batch preview"), exc); return
            state["worker_result"] = value
            show_result(); summary.setText(tr("Checked: %s") % os.path.basename(str(selected)))

        def select_preview():
            selected, _ = QtWidgets.QFileDialog.getOpenFileName(dlg, tr("Image to check"), folder.text())
            if selected:
                run_preview(selected)

        def execute_batch():
            if _refuse_if_busy():
                return
            try:
                plan = build_plan()
            except Exception as exc:
                report_error(tr("Cannot start the batch"), exc); return
            n_img, has_summary = studio_batch.existing_outputs(plan)
            if (n_img or has_summary) and not confirm_action(
                    dlg, tr("Apply to folder"),
                    tr("The output folder already has results: %d output file(s) of this batch and %s. "
                       "Running overwrites them; the old files cannot be brought back.")
                    % (n_img, tr("summary.csv") if has_summary else tr("no summary.csv")),
                    tr("Overwrite and run")):
                return
            summary.setText(plan.summary()); execute.setEnabled(False)
            start_batch_async(plan)

        def show_failures():
            result = getattr(win, "_last_batch_result", None)
            if result is None or not result.failed:
                return
            message = "\n".join("%s — %s" % (path, reason) for path, reason in result.failed)
            QtWidgets.QMessageBox.warning(dlg, tr("Failures"), message)

        choose_folder.clicked.connect(select_folder); choose_output.clicked.connect(select_output)
        folder.editingFinished.connect(refresh_files); patterns.editingFinished.connect(refresh_files)
        recursive.toggled.connect(refresh_files)
        preview_buttons["first"].clicked.connect(lambda: run_preview("first"))
        preview_buttons["middle"].clicked.connect(lambda: run_preview("middle"))
        preview_buttons["last"].clicked.connect(lambda: run_preview("last"))
        preview_buttons["select"].clicked.connect(select_preview)
        execute.clicked.connect(execute_batch); failures.clicked.connect(show_failures)
        win._batch_plan_from_dialog = build_plan
        dlg.setModal(False); dlg.resize(620, 400); dlg.show(); win._batch_dlg = dlg

    win._show_batch_dialog = show_batch_dialog

    def clear_pipe():
        if not confirm_discard("Clear pipeline"):
            return
        push_undo()
        model.stages = []
        state["pipe_path"] = None
        mark_dirty()
        refresh_stage_list(); show_result()
        flash("pipeline cleared")

    _IMG_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")

    def _show_holdout_report(summary):
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle("Holdout validation")
        tag_dialog(dlg, "editor")
        v = QtWidgets.QVBoxLayout(dlg)
        head = "%d image(s): %d ran, %d failed · mean %.1f ms" % (
            summary["n"], summary["n_ok"], summary["n_err"], summary["mean_ms"])
        if summary["mean_metric"] is not None:
            head += " · mean %s %.3f" % (summary["metric_kind"], summary["mean_metric"])
        lbl = QtWidgets.QLabel(head); lbl.setStyleSheet("font-weight:700;"); v.addWidget(lbl)
        kind = summary["metric_kind"] or "metric"
        tbl = QtWidgets.QTableWidget(len(summary["results"]), 4)
        tbl.setHorizontalHeaderLabels(["image", "status", "ms", kind])
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        for r, rec in enumerate(summary["results"]):
            tbl.setItem(r, 0, QtWidgets.QTableWidgetItem(os.path.basename(rec["path"])))
            status = "ok" if rec["ok"] else ("error: " + rec["error"][:60])
            it = QtWidgets.QTableWidgetItem(status)
            if not rec["ok"]:
                it.setForeground(QtGui.QColor(_C("err")))
            tbl.setItem(r, 1, it)
            tbl.setItem(r, 2, QtWidgets.QTableWidgetItem("%.1f" % rec["ms"]))
            tbl.setItem(r, 3, QtWidgets.QTableWidgetItem("" if rec["metric"] is None else "%.3f" % rec["metric"]))
        tbl.resizeColumnsToContents(); tbl.horizontalHeader().setStretchLastSection(True)
        v.addWidget(tbl)
        note = QtWidgets.QLabel("Honest note: a metric is only shown when an aligned ground-truth "
                               "folder was given and shapes match; otherwise this is a ran/failed + "
                               "timing check.")
        note.setWordWrap(True); note.setProperty("muted", True); v.addWidget(note)
        okb = QtWidgets.QPushButton("Close"); okb.setProperty("accent", True); okb.clicked.connect(dlg.accept)
        v.addWidget(okb, 0, QtCore.Qt.AlignRight)
        dlg.resize(600, 480)
        win._holdout_dialog = dlg
        dlg.exec()

    def show_holdout():
        """HDevelop-style batch validation: run the current pipeline over a folder of
        holdout images (+ an optional aligned ground-truth folder) and report results —
        imgevolve's honest 'does it generalise to unseen images' gate, in the UI."""
        if not model.stages:
            flash("build a pipeline first, then validate it on a holdout set"); return
        folder = QtWidgets.QFileDialog.getExistingDirectory(win, "Holdout image folder")
        if not folder:
            return
        try:
            names = sorted(f for f in os.listdir(folder) if f.lower().endswith(_IMG_EXTS))
        except OSError as e:
            report_error("Holdout folder", e); return
        paths = [os.path.join(folder, f) for f in names]
        if not paths:
            flash("no images (%s) in that folder" % "/".join(e[1:] for e in _IMG_EXTS)); return
        gt_dir = QtWidgets.QFileDialog.getExistingDirectory(
            win, "Ground-truth folder (optional — Cancel to skip)")
        gt_paths = None
        if gt_dir:
            gt_paths = [os.path.join(gt_dir, n) if os.path.exists(os.path.join(gt_dir, n)) else None
                        for n in names]
        summary = run_holdout(model.stages, paths, gt_paths)
        win._last_holdout = summary
        flash("holdout: %d ran, %d failed%s" % (
            summary["n_ok"], summary["n_err"],
            ("" if summary["mean_metric"] is None
             else " · mean %s %.3f" % (summary["metric_kind"], summary["mean_metric"]))))
        _show_holdout_report(summary)
    win._show_holdout = show_holdout
    win._show_holdout_report = _show_holdout_report
    act_holdout.triggered.connect(show_holdout)

    def show_about():
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("About Fullseye Studio"))
        tag_dialog(dlg, "system")
        v = QtWidgets.QVBoxLayout(dlg)
        row = QtWidgets.QHBoxLayout()
        if os.path.exists(_ICON_PATH):
            ic = QtWidgets.QLabel(); ic.setPixmap(QtGui.QIcon(_ICON_PATH).pixmap(64, 64))
            ic.setStyleSheet("padding:4px 12px 4px 4px;"); row.addWidget(ic, 0, QtCore.Qt.AlignTop)
        txt = QtWidgets.QLabel(
            "<b style='font-size:16px; color:%s'>Fullseye Studio</b><br>"
            "<span style='color:%s'>image pipeline workbench · v%s</span><br><br>"
            "Interactively build, tune, step through and export fullseye image-operator "
            "pipelines — then evolve and codegen HALCON-parity operators.<br><br>"
            "<span style='color:%s'>Part of the FullSense ecosystem.</span>"
            % (AMBER, MUTED, api.version(), MUTED))
        txt.setTextFormat(QtCore.Qt.RichText); txt.setWordWrap(True); row.addWidget(txt, 1)
        v.addLayout(row)
        ok = QtWidgets.QPushButton("Close"); ok.setProperty("accent", True); ok.clicked.connect(dlg.accept)
        v.addWidget(ok, 0, QtCore.Qt.AlignRight)
        dlg.resize(480, 220); dlg.exec()

    def show_shortcuts():
        rows = shortcut_table([(a.text(), a.shortcut().toString()) for a in win._actions.values()])
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("Keyboard shortcuts"))
        tag_dialog(dlg, "reference")
        v = QtWidgets.QVBoxLayout(dlg)
        tbl = QtWidgets.QTableWidget(len(rows), 2)
        tbl.setHorizontalHeaderLabels(["Action", "Shortcut"])
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        tbl.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        for r, (lbl, sc) in enumerate(rows):
            tbl.setItem(r, 0, QtWidgets.QTableWidgetItem(lbl))
            tbl.setItem(r, 1, QtWidgets.QTableWidgetItem(sc))
        tbl.resizeColumnsToContents()
        tbl.horizontalHeader().setStretchLastSection(True)
        v.addWidget(tbl)
        ok = QtWidgets.QPushButton("Close"); ok.setProperty("accent", True); ok.clicked.connect(dlg.accept)
        v.addWidget(ok, 0, QtCore.Qt.AlignRight)
        dlg.resize(460, 540); dlg.exec()

    def show_op_reference():
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("Operator reference"))
        tag_dialog(dlg, "reference")
        v = QtWidgets.QVBoxLayout(dlg)
        srch = QtWidgets.QLineEdit(); srch.setPlaceholderText("search operators…")
        srch.setClearButtonEnabled(True)
        lst = QtWidgets.QListWidget()
        detail = QtWidgets.QPlainTextEdit(); detail.setReadOnly(True); detail.setFixedHeight(96)
        detail.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        rows = api.list_ops()

        def refill(_=None):
            kw = srch.text().lower(); lst.clear()
            for r in rows:
                hay = r.get("_search")
                if hay is None:
                    # search the same vocabulary the generated sample comments use
                    # (category, HALCON counterpart, signal sorts) PLUS the op docstring,
                    # so a word seen in any sample comment finds the related operators
                    doc = ""
                    try:
                        _fn = getattr(api.find_op(r["name"]), "fn", None)
                        doc = " ".join(((getattr(_fn, "__doc__", "") or "").split())[:40])
                    except Exception:
                        pass
                    hay = r["_search"] = " ".join(
                        [r["name"], r.get("halcon") or "", r["category"],
                         r.get("in_sort", ""), r.get("out_sort", ""), r.get("tier", ""),
                         doc]).lower()
                if kw and kw not in hay:
                    continue
                it = QtWidgets.QListWidgetItem(op_detail(r)); it.setData(QtCore.Qt.UserRole, r)
                lst.addItem(it)

        def show_detail(_=None):
            it = lst.currentItem()
            if it is not None:
                detail.setPlainText(op_tooltip(it.data(QtCore.Qt.UserRole)))
        srch.textChanged.connect(refill); lst.currentRowChanged.connect(lambda _=None: show_detail())
        refill()
        cnt = QtWidgets.QLabel("%d operators" % len(rows)); cnt.setProperty("muted", True)
        v.addWidget(srch); v.addWidget(lst, 1); v.addWidget(cnt); v.addWidget(detail)
        ok = QtWidgets.QPushButton("Close"); ok.setProperty("accent", True); ok.clicked.connect(dlg.accept)
        v.addWidget(ok, 0, QtCore.Qt.AlignRight)
        dlg.resize(560, 580); dlg.exec()

    # dialog frame colors by FUNCTION (user spec: tell windows apart at a glance).
    # One hue per category — viewers teal, references amber, editors violet, system gray.
    _DLG_KIND_COLORS = {
        "viewer": "#2dd4bf",      # 表示系(3D/アニメ/Physical AI)
        "reference": "#f59e0b",   # リファレンス(op help / shortcuts / samples)
        "editor": "#a78bfa",      # 編集・実行系(export / holdout / palette)
        "system": "#64748b",      # 設定・情報系(settings / about)
    }

    def tag_dialog(dlg, kind, backend=None):
        """Mark a dialog's FUNCTION with a colored frame and, for display windows,
        state WHAT the view is based on in the title (user spec: the title must say
        MuJoCo / matplotlib / ... — the habit matters once RViz/Gazebo sources join).
        Unknown kind falls back to the system gray; never raises."""
        try:
            color = _DLG_KIND_COLORS.get(kind, _DLG_KIND_COLORS["system"])
            dlg.setStyleSheet((dlg.styleSheet() or "")
                              + "QDialog { border: 2px solid %s; }" % color)
            if backend:
                dlg.setWindowTitle(dlg.windowTitle() + "  [%s]" % backend)
        except Exception:
            pass                                   # cosmetics must never break a dialog

    def persist_dialog_geometry(dlg, key, default_size=(820, 540)):
        # Remember a dialog's position/size across close/reopen AND across sessions
        # (user spec — on multi-display setups the second screen placement must stick).
        # Same QSettings store as the main window; the test suite redirects it to a
        # temp INI, so this stays hermetic under pytest.
        sset = _settings()
        geo = sset.value("dialogs/%s_geometry" % key)
        if geo is not None:
            dlg.restoreGeometry(geo)
            # a remembered position can be OFF-SCREEN today (monitor unplugged,
            # resolution changed) — pull it back into the visible area (user spec):
            # "visible" means a usable slab of the title bar, not a 1-px sliver
            fg = dlg.frameGeometry()
            vis = any(sc.availableGeometry().intersected(fg).width() >= 80
                      and sc.availableGeometry().intersected(fg).height() >= 40
                      for sc in QtGui.QGuiApplication.screens())
            if not vis:
                avail = QtGui.QGuiApplication.primaryScreen().availableGeometry()
                dlg.resize(min(fg.width(), avail.width()),
                           min(fg.height(), avail.height()))
                dlg.move(avail.center() - dlg.rect().center())
        else:
            dlg.resize(*default_size)
        orig_close = dlg.closeEvent

        def _close(ev):
            _write_settings({"dialogs/%s_geometry" % key: dlg.saveGeometry()},
                            what="dialog geometry")
            orig_close(ev)
        dlg.closeEvent = _close

    def show_samples():
        # Sequential-browsing gallery (user spec): open samples one after another,
        # filter by word, close what you don't need, COPY the code you do — in either
        # form (one-shot function or the staged, stage-by-stage twin). Non-modal on
        # purpose: on a multi-display setup it can stay open on another screen while
        # Studio keeps working (same idea as "Float all panels").
        if getattr(win, "_samples_dlg", None) is not None:
            win._samples_dlg.show(); win._samples_dlg.raise_(); win._samples_dlg.activateWindow()
            return
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("Samples & code"))
        tag_dialog(dlg, "reference")
        dlg.setModal(False)                        # lives beside Studio, not on top of it
        h = QtWidgets.QHBoxLayout(dlg)
        filt = QtWidgets.QLineEdit()
        filt.setPlaceholderText("filter samples… (name or ops words)")
        lst = QtWidgets.QListWidget()

        def refill(_=None):
            # filter by recipe NAME or by words in its ops string, so "otsu" or
            # "bilateral" finds every sample that uses that operator
            kw = filt.text().lower()
            lst.clear()
            for nm in recipes.names():
                ops = (sample_code(nm) or ("", ""))[0].lower()
                if not kw or kw in nm.lower() or kw in ops:
                    lst.addItem(nm)
            if lst.count():
                lst.setCurrentRow(0)
            else:
                code.setPlainText("")
        filt.textChanged.connect(refill)

        code = QtWidgets.QPlainTextEdit(); code.setReadOnly(True)
        code.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        dlg._code_hl = _python_highlighter_class(QtGui, QtCore)(code.document())
        thumb = QtWidgets.QLabel()                 # pre-rendered result (input -> output)
        thumb.setAlignment(QtCore.Qt.AlignCenter)
        thumb.setToolTip("Pre-rendered result of this sample on a bundled sample image "
                         "(left: input, right: output) — regenerate with "
                         "tools/gen_sample_thumbs.py")
        thumb.setVisible(False)

        def preview(_=None):
            it = lst.currentItem()
            if it is not None:
                sc = sample_code(it.text())
                code.setPlainText(('--ops "%s"' % sc[0] + chr(10) * 2 + sc[1]) if sc else "")
                tp = sample_thumb_path(it.text())  # show the result image when we have one
                if tp:
                    pm = QtGui.QPixmap(tp)
                    if not pm.isNull():
                        thumb.setPixmap(pm.scaledToWidth(
                            min(520, pm.width()), QtCore.Qt.SmoothTransformation))
                        thumb.setVisible(True)
                        return
                thumb.clear(); thumb.setVisible(False)
        lst.currentRowChanged.connect(lambda _=None: preview())

        def copy_code(staged):
            # clipboard hand-off is the point of the gallery: browse -> copy -> use.
            # staged=False copies the one-shot function, True the *_staged twin.
            it = lst.currentItem()
            if it is None:
                return
            sc = sample_code(it.text())
            if not sc:
                return
            cut = sc[1].rindex("import fullseye")   # the staged form's own header
            text = (sc[1][cut:] if staged else sc[1][:cut].rstrip() + chr(10))
            QtWidgets.QApplication.clipboard().setText(text)
            flash("copied %s form of '%s' to the clipboard"
                  % ("staged" if staged else "one-shot", it.text()))

        def load_sample():
            # keep the dialog OPEN after loading — sequential browsing means the user
            # may load one, look at Studio, come back and try the next
            it = lst.currentItem()
            if it is None:
                return
            if not confirm_discard("Load sample pipeline"):
                return
            snap = _snapshot("load sample")
            try:
                model.load_recipe(it.text())
            except Exception as e:
                report_error("Sample pipeline", e); return
            win._undo_stack.append(snap)          # 置き換えた段の列は Ctrl+Z で戻る(他の読み込みと同じ)
            if len(win._undo_stack) > _UNDO_CAP:
                del win._undo_stack[0]
            win._redo_stack.clear(); _sync_undo_actions()
            mark_dirty()
            state["sample_stages"] = _pipeline_saved_form()              # M10: 見本のままなら未保存と言わない
            _set_title()
            refresh_stage_list(select=len(model.stages) - 1); show_result()
            flash(tr("loaded sample '%s' — the gallery stays open") % it.text())

        left = QtWidgets.QVBoxLayout()
        lbl = QtWidgets.QLabel("Sample pipelines"); lbl.setProperty("muted", True)
        b_load = QtWidgets.QPushButton("Load into Studio"); b_load.setProperty("accent", True)
        b_load.clicked.connect(load_sample)
        left.addWidget(lbl); left.addWidget(filt); left.addWidget(lst, 1); left.addWidget(b_load)
        right = QtWidgets.QVBoxLayout()
        clbl = QtWidgets.QLabel("Code (ops string + one-shot + staged)")
        clbl.setProperty("muted", True)
        right.addWidget(thumb)                    # result preview sits above the code
        row = QtWidgets.QHBoxLayout()
        b_copy1 = QtWidgets.QPushButton("Copy one-shot")
        b_copy2 = QtWidgets.QPushButton("Copy staged")
        b_copy1.setToolTip("Copy the single-call pipeline function to the clipboard")
        b_copy2.setToolTip("Copy the stage-by-stage form (splice single stages, add if/for)")
        b_copy1.clicked.connect(lambda: copy_code(False))
        b_copy2.clicked.connect(lambda: copy_code(True))
        row.addWidget(b_copy1); row.addWidget(b_copy2); row.addStretch(1)
        right.addWidget(clbl); right.addWidget(code, 1); right.addLayout(row)
        h.addLayout(left, 1); h.addLayout(right, 2)
        refill()
        persist_dialog_geometry(dlg, "samples")    # position remembered across sessions
        win._samples_dlg = dlg                     # reuse; hidden on close, shown on reopen
        dlg.show()

    def show_3d_ops():
        # 3-D operator reference: browse all ops3d operators (point-cloud / mesh / volume) with
        # their generated help pages (op_help/3d/<name>.html, single-sourced from the
        # docs/ops/3d Markdown corpus by tools/opdocs.py). Separate from the 2-D op reference
        # because the two modalities carry different sorts and 2-D/3-D op names can collide
        # (e.g. fill_holes). Related-op links (op3d:) navigate within this dialog; example3d:
        # links show the worked-example source.
        if getattr(win, "_ops3d_dlg", None) is not None:
            win._ops3d_dlg.show(); win._ops3d_dlg.raise_(); win._ops3d_dlg.activateWindow()
            return
        try:
            import ops3d as O3
        except Exception as e:
            report_error("3-D operators", e); return
        reg = O3.OPS3D
        names = sorted(reg.keys())
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle("3-D Operators — Fullseye 3D vision")
        tag_dialog(dlg, "reference"); dlg.setModal(False)
        h = QtWidgets.QHBoxLayout(dlg)

        def _kind(v):
            return " × ".join(v) if isinstance(v, (list, tuple)) else str(v)

        left = QtWidgets.QVBoxLayout()
        lbl = QtWidgets.QLabel("3-D operators (%d) — point-cloud / mesh / volume" % len(names))
        lbl.setProperty("muted", True)
        filt = QtWidgets.QLineEdit(); filt.setPlaceholderText("filter by name / category / kind…")
        filt.setClearButtonEnabled(True)
        lst = QtWidgets.QListWidget()

        def refill(_=None):
            q = filt.text().strip().lower(); lst.clear()
            for n in names:
                info = reg[n]
                hay = (n + " " + info["category"] + " " + _kind(info["in"]) + " "
                       + str(info["out"]) + " " + (info.get("doc") or "")).lower()
                if q and q not in hay:
                    continue
                it = QtWidgets.QListWidgetItem("[%s] %s  ·  %s → %s"
                                               % (info["category"], n, _kind(info["in"]), info["out"]))
                it.setData(QtCore.Qt.UserRole, n); lst.addItem(it)
            if lst.count():
                lst.setCurrentRow(0)
        filt.textChanged.connect(refill)
        left.addWidget(lbl); left.addWidget(filt); left.addWidget(lst, 1)

        br = QtWidgets.QTextBrowser(); br.setOpenLinks(False); br.setOpenExternalLinks(False)

        def show3d(n):
            if n:
                br.setHtml(_themed_html(op_help_html_3d(n, reg.get(n))))

        def _select(n):
            for row in range(lst.count()):
                if lst.item(row).data(QtCore.Qt.UserRole) == n:
                    lst.blockSignals(True); lst.setCurrentRow(row); lst.blockSignals(False)
                    break

        def _anchor(url):
            s = url.toString()
            if s.startswith("op3d:"):            # jump to a type-compatible / same-category 3-D op
                n = s[5:]
                if n in reg:
                    _select(n); show3d(n)
            elif s.startswith("example3d:"):     # show a worked-example's source
                ex = s.split(":", 1)[1]
                p = os.path.join(os.path.dirname(_ASSETS), "examples_3d", ex + ".py")
                if os.path.exists(p):
                    try:
                        with open(p, encoding="utf-8") as f:
                            src = f.read()
                        esc = src.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        br.setHtml(_themed_html("<h2 style='color:#f5a524'>%s</h2>"
                                   "<p style='color:#8b91a0'>実行できる検証済みサンプル · "
                                   "<code>py -3.11 examples_3d/%s.py</code></p>"
                                   "<pre style='background:#12141b;border:1px solid #2c313f;"
                                   "padding:6px;color:#22d3bf'>%s</pre>" % (ex, ex, esc)))
                    except Exception:
                        pass
                else:
                    flash("example source not found: examples_3d/%s.py" % ex)
        br.anchorClicked.connect(_anchor)
        lst.currentRowChanged.connect(
            lambda _=None: show3d(lst.currentItem().data(QtCore.Qt.UserRole)) if lst.currentItem() else None)

        h.addLayout(left, 1); h.addWidget(br, 2)
        refill()
        if lst.count():
            show3d(lst.currentItem().data(QtCore.Qt.UserRole))
        dlg.resize(940, 620)
        win._ops3d_dlg = dlg
        win._ops3d = {"dialog": dlg, "list": lst, "browser": br, "show": show3d}
        dlg.show(); dlg.raise_(); dlg.activateWindow()

    def show_3d_examples():
        # 3-D toolkit gallery: browse the ops3d worked examples (real Itokawa / skeleton-CT /
        # synthetic data), read each one's ground-truth-checked code, RUN it in place to see the
        # ground-truth output, or copy it to run standalone (py -3.11 examples_3d/<id>.py). The
        # 3-D ops are a different modality (point clouds / meshes / volumes) than the 2-D image
        # pipeline, so these are runnable code samples, not loaded into the pipeline. Sourced
        # from the examples3d registry (validate()-checked).
        if getattr(win, "_ex3d_dlg", None) is not None:
            win._ex3d_dlg.show(); win._ex3d_dlg.raise_(); win._ex3d_dlg.activateWindow()
            return
        try:
            import examples3d as EX
        except Exception as e:
            report_error("3-D examples", e); return
        repo_root = os.path.dirname(os.path.abspath(EX.__file__))
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle("3-D Examples — Fullseye 3D vision")
        tag_dialog(dlg, "reference"); dlg.setModal(False)
        h = QtWidgets.QHBoxLayout(dlg)

        # -- left: filter + list (grouped by task) --
        meta = {}
        rows = []
        for task, ids in EX.by_task().items():
            for i in ids:
                e = EX.get(i); meta[i] = e
                rows.append((i, task, "[%s] %s" % (task, e["name"])))
        left = QtWidgets.QVBoxLayout()
        lbl = QtWidgets.QLabel("3-D examples (%d) — real Itokawa / skeleton-CT / synthetic" % len(EX.names()))
        lbl.setProperty("muted", True)
        filt = QtWidgets.QLineEdit(); filt.setPlaceholderText("filter by name / task / data…")
        filt.setClearButtonEnabled(True)
        lst = QtWidgets.QListWidget()
        def refill_list(_=None):
            q = filt.text().strip().lower()
            lst.clear()
            for i, task, disp in rows:
                e = meta[i]
                hay = (disp + " " + e["data"] + " " + e["summary"]).lower()
                if q and q not in hay:
                    continue
                it = QtWidgets.QListWidgetItem(disp)
                it.setData(QtCore.Qt.UserRole, i); lst.addItem(it)
            if lst.count(): lst.setCurrentRow(0)
        filt.textChanged.connect(refill_list)
        left.addWidget(lbl); left.addWidget(filt); left.addWidget(lst, 1)

        # -- right: summary + Code/Output tabs + Run/Copy --
        right = QtWidgets.QVBoxLayout()
        summ = QtWidgets.QLabel(); summ.setWordWrap(True); summ.setProperty("muted", True)
        tabs = QtWidgets.QTabWidget()
        code = QtWidgets.QPlainTextEdit(); code.setReadOnly(True)
        code.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        dlg._code_hl = _python_highlighter_class(QtGui, QtCore)(code.document())
        out = QtWidgets.QPlainTextEdit(); out.setReadOnly(True)
        out.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        out.setPlaceholderText("press Run to execute this example and see its ground-truth output here")
        figs_area, figs_show = _figures_tab(QtWidgets, QtCore, QtGui)
        tabs.addTab(code, "Code"); tabs.addTab(out, "Output")
        tabs.addTab(figs_area, "Figures")
        status = QtWidgets.QLabel("ready"); status.setProperty("hint", True)
        b_run = QtWidgets.QPushButton("Run"); b_run.setProperty("accent", True)
        b_copy = QtWidgets.QPushButton("Copy code")
        btnrow = QtWidgets.QHBoxLayout()
        btnrow.addWidget(status, 1); btnrow.addWidget(b_copy); btnrow.addWidget(b_run)
        right.addWidget(summ); right.addWidget(tabs, 1); right.addLayout(btnrow)

        def preview(_=None):
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole); e = meta[i]
            _nl = chr(10)
            summ.setText(e["name"] + "  ·  data: " + e["data"] + _nl + e["summary"]
                         + _nl + "実行: py -3.11 examples_3d/" + i + ".py")
            code.setPlainText(_example_code_or_error(EX, i))   # a read error is shown, not blanked
        lst.currentRowChanged.connect(lambda _=None: preview())

        def copy_code():
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole)
            try:
                QtWidgets.QApplication.clipboard().setText(EX.code(i))
                flash("copied 3-D example '%s' to the clipboard" % i)
            except Exception as e:
                report_error("copy", e)
        b_copy.clicked.connect(copy_code)

        b_edit = QtWidgets.QPushButton("Open in editor")
        b_edit.setToolTip("Load this example into the Python Editor as editable, runnable code")
        btnrow.insertWidget(1, b_edit)

        def edit_code():
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole)
            try:
                show_python_editor(EX.code(i), i + ".py")
            except Exception as e:
                report_error("editor", e)
        b_edit.clicked.connect(lambda _=False: edit_code())

        b_mdiw = QtWidgets.QPushButton("Open in window")
        b_mdiw.setToolTip("Open this example's code as its own MDI window — open several "
                          "samples side by side and copy fragments between them")
        btnrow.insertWidget(1, b_mdiw)

        def win_code():
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole)
            try:
                open_code_window(i + ".py", EX.code(i))
            except Exception as e:
                report_error("code window", e)
        b_mdiw.clicked.connect(lambda _=False: win_code())

        def run_example():
            # Run the selected example in a subprocess (QProcess = non-blocking; the GUI stays
            # responsive) and stream its ground-truth output into the Output tab. Uses the same
            # interpreter that runs Studio, with the repo on PYTHONPATH.
            it = lst.currentItem()
            if it is None or getattr(dlg, "_proc", None) is not None:
                return
            i = it.data(QtCore.Qt.UserRole)
            tabs.setCurrentWidget(out)
            out.setPlainText("$ py examples_3d/%s.py%s%s" % (i, chr(10), chr(10)))
            status.setText("running…")
            proc = QtCore.QProcess(dlg)
            proc.setProcessChannelMode(QtCore.QProcess.MergedChannels)
            proc.setWorkingDirectory(repo_root)
            env = QtCore.QProcessEnvironment.systemEnvironment()
            env.insert("PYTHONPATH", repo_root + os.pathsep + env.value("PYTHONPATH"))
            env.insert("PYTHONUTF8", "1")
            # ★図の受け皿。例は `examplefig` 経由でここへ PNG を書く。環境変数を
            #   渡さない実行(CLI)では 1 枚も書かれないので、ギャラリーから
            #   走らせたときだけ絵が出る(例の数値と速度は変わらない)。
            figdir = tempfile.mkdtemp(prefix="fullseye_figs_")
            env.insert("FULLSEYE_FIGURE_DIR", figdir)
            dlg._figdir = figdir
            proc.setProcessEnvironment(env)
            def on_out():
                out.moveCursor(QtGui.QTextCursor.End)
                out.insertPlainText(bytes(proc.readAll()).decode("utf-8", "replace"))
                out.moveCursor(QtGui.QTextCursor.End)
            def on_done(code_, _st=None):
                on_out()
                ok = (code_ == 0)
                n_fig = figs_show(getattr(dlg, "_figdir", ""))
                status.setText(("PASS ✓" if ok else "FAIL (exit %d)" % code_)
                               + ("   図 %d 枚" % n_fig if n_fig else ""))
                if n_fig:
                    tabs.setCurrentWidget(figs_area)
                dlg._proc = None
                b_run.setEnabled(True); b_run.setText("Run")
            proc.readyRead.connect(on_out)
            proc.finished.connect(on_done)
            dlg._proc = proc
            b_run.setEnabled(False); b_run.setText("running…")
            proc.start(sys.executable, [EX.path(i)])
        b_run.clicked.connect(run_example)

        h.addLayout(left, 1); h.addLayout(right, 2)
        refill_list()
        if lst.count(): lst.setCurrentRow(0); preview()
        persist_dialog_geometry(dlg, "ex3d"); win._ex3d_dlg = dlg
        win._localize(dlg); dlg.show()

    def show_2d_examples():
        # 2-D geometric-vision gallery: browse the examples2d worked examples (morph / shape
        # descriptors / drawing), read each one's ground-truth-checked code, RUN it in place to
        # see the ground-truth output, or copy it to run standalone (py -3.11 examples/<id>.py).
        # These take operator-provided data (e.g. morph landmarks), so they are runnable code
        # samples, not loaded into the single-image pipeline. Sourced from examples2d (validate()).
        if getattr(win, "_ex2d_dlg", None) is not None:
            win._ex2d_dlg.show(); win._ex2d_dlg.raise_(); win._ex2d_dlg.activateWindow()
            return
        try:
            import examples2d as EX
        except Exception as e:
            report_error("2-D examples", e); return
        repo_root = os.path.dirname(os.path.abspath(EX.__file__))
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle("2-D Examples — Fullseye 2D geometric vision")
        tag_dialog(dlg, "reference"); dlg.setModal(False)
        h = QtWidgets.QHBoxLayout(dlg)
        meta = {}; rows = []
        for task, ids in EX.by_task().items():
            for i in ids:
                e = EX.get(i); meta[i] = e
                rows.append((i, task, "[%s] %s" % (task, e["name"])))
        left = QtWidgets.QVBoxLayout()
        lbl = QtWidgets.QLabel("2-D examples (%d) — morph / shape / drawing / signal / spline" % len(EX.names()))
        lbl.setProperty("muted", True)
        filt = QtWidgets.QLineEdit(); filt.setPlaceholderText("filter by name / task / data…")
        filt.setClearButtonEnabled(True)
        lst = QtWidgets.QListWidget()

        def refill_list(_=None):
            q = filt.text().strip().lower(); lst.clear()
            for i, task, disp in rows:
                e = meta[i]; hay = (disp + " " + e["data"] + " " + e["summary"]).lower()
                if q and q not in hay:
                    continue
                it = QtWidgets.QListWidgetItem(disp); it.setData(QtCore.Qt.UserRole, i); lst.addItem(it)
            if lst.count(): lst.setCurrentRow(0)
        filt.textChanged.connect(refill_list)
        left.addWidget(lbl); left.addWidget(filt); left.addWidget(lst, 1)

        right = QtWidgets.QVBoxLayout()
        summ = QtWidgets.QLabel(); summ.setWordWrap(True); summ.setProperty("muted", True)
        tabs = QtWidgets.QTabWidget()
        code = QtWidgets.QPlainTextEdit(); code.setReadOnly(True)
        code.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        dlg._code_hl = _python_highlighter_class(QtGui, QtCore)(code.document())
        out = QtWidgets.QPlainTextEdit(); out.setReadOnly(True)
        out.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        out.setPlaceholderText("press Run to execute this example and see its ground-truth output here")
        figs_area, figs_show = _figures_tab(QtWidgets, QtCore, QtGui)
        tabs.addTab(code, "Code"); tabs.addTab(out, "Output")
        tabs.addTab(figs_area, "Figures")
        status = QtWidgets.QLabel("ready"); status.setProperty("hint", True)
        b_run = QtWidgets.QPushButton("Run"); b_run.setProperty("accent", True)
        b_copy = QtWidgets.QPushButton("Copy code")
        btnrow = QtWidgets.QHBoxLayout()
        btnrow.addWidget(status, 1); btnrow.addWidget(b_copy); btnrow.addWidget(b_run)
        right.addWidget(summ); right.addWidget(tabs, 1); right.addLayout(btnrow)

        def preview(_=None):
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole); e = meta[i]; _nl = chr(10)
            summ.setText(e["name"] + "  ·  data: " + e["data"] + _nl + e["summary"]
                         + _nl + "実行: py -3.11 examples/" + i + ".py")
            code.setPlainText(_example_code_or_error(EX, i))   # a read error is shown, not blanked
        lst.currentRowChanged.connect(lambda _=None: preview())

        def copy_code():
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole)
            try:
                QtWidgets.QApplication.clipboard().setText(EX.code(i))
                flash("copied 2-D example '%s' to the clipboard" % i)
            except Exception as e:
                report_error("copy", e)
        b_copy.clicked.connect(copy_code)

        b_edit = QtWidgets.QPushButton("Open in editor")
        b_edit.setToolTip("Load this example into the Python Editor as editable, runnable code")
        btnrow.insertWidget(1, b_edit)

        def edit_code():
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole)
            try:
                show_python_editor(EX.code(i), i + ".py")
            except Exception as e:
                report_error("editor", e)
        b_edit.clicked.connect(lambda _=False: edit_code())

        b_mdiw = QtWidgets.QPushButton("Open in window")
        b_mdiw.setToolTip("Open this example's code as its own MDI window — open several "
                          "samples side by side and copy fragments between them")
        btnrow.insertWidget(1, b_mdiw)

        def win_code():
            it = lst.currentItem()
            if it is None: return
            i = it.data(QtCore.Qt.UserRole)
            try:
                open_code_window(i + ".py", EX.code(i))
            except Exception as e:
                report_error("code window", e)
        b_mdiw.clicked.connect(lambda _=False: win_code())

        def run_example():
            it = lst.currentItem()
            if it is None or getattr(dlg, "_proc", None) is not None:
                return
            i = it.data(QtCore.Qt.UserRole)
            tabs.setCurrentWidget(out)
            out.setPlainText("$ py examples/%s.py%s%s" % (i, chr(10), chr(10)))
            status.setText("running…")
            proc = QtCore.QProcess(dlg)
            proc.setProcessChannelMode(QtCore.QProcess.MergedChannels)
            proc.setWorkingDirectory(repo_root)
            env = QtCore.QProcessEnvironment.systemEnvironment()
            env.insert("PYTHONPATH", repo_root + os.pathsep + env.value("PYTHONPATH"))
            env.insert("PYTHONUTF8", "1")
            # ★図の受け皿。例は `examplefig` 経由でここへ PNG を書く。環境変数を
            #   渡さない実行(CLI)では 1 枚も書かれないので、ギャラリーから
            #   走らせたときだけ絵が出る(例の数値と速度は変わらない)。
            figdir = tempfile.mkdtemp(prefix="fullseye_figs_")
            env.insert("FULLSEYE_FIGURE_DIR", figdir)
            dlg._figdir = figdir
            proc.setProcessEnvironment(env)
            def on_out():
                out.moveCursor(QtGui.QTextCursor.End)
                out.insertPlainText(bytes(proc.readAll()).decode("utf-8", "replace"))
                out.moveCursor(QtGui.QTextCursor.End)
            def on_done(code_, _st=None):
                on_out(); ok = (code_ == 0)
                n_fig = figs_show(getattr(dlg, "_figdir", ""))
                status.setText(("PASS ✓" if ok else "FAIL (exit %d)" % code_)
                               + ("   図 %d 枚" % n_fig if n_fig else ""))
                if n_fig:
                    tabs.setCurrentWidget(figs_area)
                dlg._proc = None; b_run.setEnabled(True); b_run.setText("Run")
            proc.readyRead.connect(on_out); proc.finished.connect(on_done)
            dlg._proc = proc; b_run.setEnabled(False); b_run.setText("running…")
            proc.start(sys.executable, [EX.path(i)])
        b_run.clicked.connect(run_example)

        h.addLayout(left, 1); h.addLayout(right, 2)
        refill_list()
        if lst.count(): lst.setCurrentRow(0); preview()
        persist_dialog_geometry(dlg, "ex2d"); win._ex2d_dlg = dlg
        win._localize(dlg); dlg.show()

    def show_audio_viewer(path):
        """音声の窓: 波形(包絡)・スペクトログラム(dB、目盛りつき)・情報・再生・「スペクトログラムを入力にする」。"""
        import dsp
        try:
            x, rate = dsp.read_audio(path)
            d = _audio_view_data(x, rate)
        except Exception as e:
            hint = ("" if path.lower().endswith(".wav") else
                    "\n\nWAV 以外(mp3 / flac / ogg …)は soundfile が要る: pip install soundfile")
            report_error("Could not open audio", "%s\n\n%s%s" % (path, e, hint)); return None
        dlg = QtWidgets.QDialog(win); tag_dialog(dlg, "reference"); dlg.setModal(False)
        dlg.setWindowTitle("Audio — %s" % os.path.basename(path))
        lay = QtWidgets.QVBoxLayout(dlg)
        W, Hw, Hs, L, B = 900, 120, 300, 64, 28                     # 幅・波形の高さ・スペクトログラムの高さ・左と下の余白

        def _axes_pixmap(h, draw, xticks, yticks, ylab):
            pm = QtGui.QPixmap(W + L + 12, h + B + 8); pm.fill(QtGui.QColor(26, 26, 30))
            p = QtGui.QPainter(pm)
            draw(p, L, 4, W, h)
            p.setPen(QtGui.QColor(200, 200, 200)); p.drawRect(L, 4, W, h)
            f = p.font(); f.setPointSize(8); p.setFont(f)
            for v, pos in xticks:
                xx = L + int(pos * W); p.drawLine(xx, 4 + h, xx, 8 + h); p.drawText(xx - 20, h + 22, "%g s" % v)
            for v, pos in yticks:
                yy = 4 + int((1 - pos) * h); p.drawLine(L - 4, yy, L, yy); p.drawText(2, yy + 4, v)
            p.save(); p.translate(12, 4 + h // 2); p.rotate(-90); p.restore()
            p.end()
            return pm

        dur = len(np.asarray(x).ravel()) / float(rate)
        tk = [(round(v, 3), v / dur) for v in np.linspace(0, dur, 6)]

        def draw_wave(p, x0, y0, w, h):
            p.setPen(QtGui.QColor(90, 170, 255))
            for i, (a, b) in enumerate(zip(d["env_min"], d["env_max"])):
                p.drawLine(x0 + i, y0 + int((1 - (b + 1) / 2) * h), x0 + i, y0 + int((1 - (a + 1) / 2) * h))
        wave = QtWidgets.QLabel(); wave.setPixmap(_axes_pixmap(Hw, draw_wave, tk, [("+1", 1.0), ("0", 0.5), ("−1", 0.0)], ""))
        spec = d["spec_db"]
        rgb = imgio.apply_cmap((spec[::-1] - spec.min()) / max(float(np.ptp(spec)), 1e-9), name="inferno")
        rgb8 = np.ascontiguousarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))
        qi = QtGui.QImage(rgb8.data, rgb8.shape[1], rgb8.shape[0], rgb8.strides[0], QtGui.QImage.Format_RGB888).copy()
        fmax = float(d["freqs"][-1])

        def draw_spec(p, x0, y0, w, h):
            p.drawImage(QtCore.QRect(x0, y0, w, h), qi)
        fk = [("%g Hz" % round(v), v / fmax) for v in np.linspace(0, fmax, 5)]
        spec_lbl = QtWidgets.QLabel(); spec_lbl.setPixmap(_axes_pixmap(Hs, draw_spec, tk, fk, ""))
        lay.addWidget(QtWidgets.QLabel("Waveform")); lay.addWidget(wave)
        lay.addWidget(QtWidgets.QLabel("Spectrogram (dB, 0 = loudest, floor −80 dB)")); lay.addWidget(spec_lbl)
        info = QtWidgets.QLabel("   ".join("%s: %s" % kv for kv in d["info"].items()))
        info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        lay.addWidget(info)
        bar = QtWidgets.QHBoxLayout()
        b_play = QtWidgets.QPushButton("Play"); b_stop = QtWidgets.QPushButton("Stop")
        b_use = QtWidgets.QPushButton("Use spectrogram as pipeline input")
        for b_ in (b_play, b_stop):
            bar.addWidget(b_)
        bar.addStretch(1); bar.addWidget(b_use); lay.addLayout(bar)
        try:
            from PySide6 import QtMultimedia
            player = QtMultimedia.QMediaPlayer(dlg); out = QtMultimedia.QAudioOutput(dlg)
            player.setAudioOutput(out); player.setSource(QtCore.QUrl.fromLocalFile(os.path.abspath(path)))
            b_play.clicked.connect(lambda _=False: player.play()); b_stop.clicked.connect(lambda _=False: player.stop())
            dlg._player = player; dlg._audio_out = out
        except Exception as e:                                       # 再生できなくても見るのはできる
            _log_soft_failure("audio playback", e)
            b_play.setEnabled(False); b_stop.setEnabled(False)

        def _use():
            img = (spec[::-1] - spec.min()) / max(float(np.ptp(spec)), 1e-9)
            model.set_image(img); state["fit_next"] = True
            state["image_path"] = None; state["input_sample"] = None     # not a file any more
            show_result()
            flash("pipeline input ← spectrogram of %s (%d × %d, dB normalised)" % (os.path.basename(path), *img.shape))
        b_use.clicked.connect(lambda _=False: _use())
        dlg._data = d; dlg._use = _use
        win._localize(dlg)
        dlg.resize(W + L + 40, Hw + Hs + 2 * B + 160)
        dlg.show()
        win._last_audio = dlg
        return dlg
    win._show_audio_viewer = show_audio_viewer

    def show_document_viewer(path):
        """Markdown(QTextBrowser の setMarkdown)と SVG(QSvgRenderer で窓の大きさに描く)を見る窓。依存なし。"""
        ext = os.path.splitext(path)[1].lower()
        dlg = QtWidgets.QDialog(win); tag_dialog(dlg, "reference"); dlg.setModal(False)
        dlg.setWindowTitle("Document — %s" % os.path.basename(path))
        lay = QtWidgets.QVBoxLayout(dlg)
        try:
            if ext == ".svg":
                from PySide6 import QtSvg
                rend = QtSvg.QSvgRenderer(path)
                if not rend.isValid():
                    raise ValueError("not a valid SVG")
                sz = rend.defaultSize()
                k = min(1.0, 900.0 / max(sz.width(), 1), 700.0 / max(sz.height(), 1)) if sz.width() > 0 else 1.0
                img = QtGui.QImage(max(1, int(sz.width() * k * 2)), max(1, int(sz.height() * k * 2)),
                                   QtGui.QImage.Format_ARGB32)
                img.fill(QtGui.QColor("white"))
                p = QtGui.QPainter(img); rend.render(p); p.end()
                lbl = QtWidgets.QLabel()
                lbl.setPixmap(QtGui.QPixmap.fromImage(img).scaled(int(sz.width() * k) or 1, int(sz.height() * k) or 1,
                                                                  QtCore.Qt.KeepAspectRatio,
                                                                  QtCore.Qt.SmoothTransformation))
                sc = QtWidgets.QScrollArea(); sc.setWidget(lbl); sc.setWidgetResizable(True)
                lay.addWidget(sc)
                dlg._image = img
            else:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
                tb = QtWidgets.QTextBrowser(); tb.setOpenExternalLinks(True)
                tb.document().setBaseUrl(QtCore.QUrl.fromLocalFile(os.path.dirname(os.path.abspath(path)) + os.sep))
                tb.setMarkdown(text)
                lay.addWidget(tb)
                dlg._browser = tb
        except Exception as e:
            dlg.deleteLater()
            report_error("Could not open document", "%s\n\n%s" % (path, e)); return None
        dlg.resize(820, 640)
        win._localize(dlg)
        dlg.show()
        win._last_document = dlg
        return dlg
    win._show_document_viewer = show_document_viewer

    def show_image_viewer(paths=None):
        """画像ビューア(MATLAB の imtool に近い): 一覧 + 拡大縮小・移動 + 画素の値 + 情報 + ヒストグラム。

        画像を落とすと一覧に足す(フォルダも可)。「入力にする」で今の画像をパイプラインの入力にする。
        ←/→ で前後、F で全体、1 で等倍。色はそのまま表示する(パイプラインの入力は従来どおり灰色で読む)。"""
        dlg = getattr(win, "_viewer_dlg", None)
        if dlg is not None:
            dlg.show(); dlg.raise_(); dlg.activateWindow()
            if paths:
                dlg._add(paths)
            return dlg
        dlg = QtWidgets.QDialog(win); tag_dialog(dlg, "reference"); dlg.setModal(False)
        dlg.setWindowTitle("Image Viewer")
        dlg.setAcceptDrops(True)
        ZoomView = _zoom_view_class(QtWidgets, QtGui, QtCore)
        h = QtWidgets.QHBoxLayout(dlg)
        lst = QtWidgets.QListWidget()
        lst.setViewMode(QtWidgets.QListView.ListMode)
        lst.setIconSize(QtCore.QSize(64, 64)); lst.setMinimumWidth(190); lst.setMaximumWidth(260)
        lst.setToolTip("開いた画像(ここへ画像やフォルダを落とすと足せる)")
        h.addWidget(lst)
        mid = QtWidgets.QVBoxLayout()
        view = ZoomView()
        mid.addWidget(view, 1)
        bar = QtWidgets.QHBoxLayout()
        b_fit = QtWidgets.QPushButton("Fit (F)"); b_one = QtWidgets.QPushButton("1:1 (1)")
        b_use = QtWidgets.QPushButton("Use as pipeline input")
        b_use.setToolTip("この画像をパイプラインの入力にする(File ▸ Open image と同じ)")
        zoom_lbl = QtWidgets.QLabel("100%")
        for wdg in (b_fit, b_one, zoom_lbl):
            bar.addWidget(wdg)
        bar.addStretch(1); bar.addWidget(b_use)
        mid.addLayout(bar)
        pix_lbl = QtWidgets.QLabel(" ")
        pix_lbl.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        mid.addWidget(pix_lbl)
        h.addLayout(mid, 1)
        side = QtWidgets.QVBoxLayout()
        info = QtWidgets.QPlainTextEdit(); info.setReadOnly(True); info.setMaximumWidth(260)
        hist = QtWidgets.QLabel(); hist.setFixedSize(256, 120)
        side.addWidget(QtWidgets.QLabel("Info")); side.addWidget(info, 1)
        side.addWidget(QtWidgets.QLabel("Histogram")); side.addWidget(hist)
        h.addLayout(side)
        st = {"arrays": {}, "cur": None}

        def _qimage(a):
            a8 = np.ascontiguousarray(np.clip(np.nan_to_num(a), 0, 1) * 255 + 0.5).astype(np.uint8)
            if a8.ndim == 2:
                qi = QtGui.QImage(a8.data, a8.shape[1], a8.shape[0], a8.strides[0], QtGui.QImage.Format_Grayscale8)
            else:
                a8 = np.ascontiguousarray(a8[..., :3])
                qi = QtGui.QImage(a8.data, a8.shape[1], a8.shape[0], a8.strides[0], QtGui.QImage.Format_RGB888)
            return qi.copy()                                      # numpy の寿命から切り離す

        def _hist_pixmap(a):
            counts, _e = _viewer_histogram(a, 64)
            pm = QtGui.QPixmap(256, 120); pm.fill(QtGui.QColor(30, 30, 34))
            p = QtGui.QPainter(pm)
            cols = [QtGui.QColor(220, 220, 220)] if counts.shape[0] == 1 else \
                [QtGui.QColor(230, 80, 80, 160), QtGui.QColor(80, 200, 80, 160), QtGui.QColor(90, 140, 240, 160)]
            top = max(int(counts.max()), 1)
            for c, col in zip(counts, cols):
                p.setPen(QtCore.Qt.NoPen); p.setBrush(col)
                for i, n in enumerate(c):
                    hh = int(round(110 * n / top))
                    p.drawRect(i * 4, 118 - hh, 4, hh)
            p.end()
            return pm

        def _load(path):
            if path not in st["arrays"]:
                st["arrays"][path] = imgio.load(path, color=True)
                a = st["arrays"][path]
                if a.ndim == 3 and np.allclose(a[..., 0], a[..., 1]) and np.allclose(a[..., 1], a[..., 2]):
                    st["arrays"][path] = a[..., 0]                 # 色の無い画像は灰色で(値を 1 つで読む)
            return st["arrays"][path]

        def show(path):
            try:
                a = _load(path)
            except Exception as e:
                report_error("Image Viewer", "%s\n\n%s" % (path, e)); return
            st["cur"] = path
            view.set_pixmap(QtGui.QPixmap.fromImage(_qimage(a)))
            view.fit()
            info.setPlainText(format_inspection(_viewer_image_info(a, path)))
            hist.setPixmap(_hist_pixmap(a))
            dlg.setWindowTitle("Image Viewer — %s" % os.path.basename(path))

        def _add(new_paths):
            kinds = _classify_dropped_paths(new_paths)
            first = None
            for p in kinds["images"]:
                if not any(lst.item(i).data(QtCore.Qt.UserRole) == p for i in range(lst.count())):
                    it = QtWidgets.QListWidgetItem(os.path.basename(p))
                    it.setData(QtCore.Qt.UserRole, p); it.setToolTip(p)
                    try:
                        it.setIcon(QtGui.QIcon(QtGui.QPixmap.fromImage(_qimage(_load(p))).scaled(
                            64, 64, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)))
                    except Exception as e:                       # 読めない画像は一覧に残し、開く時に理由を出す
                        _log_soft_failure("viewer thumbnail", e)
                    lst.addItem(it)
                first = first or p
            if kinds["scripts"] or kinds["pipelines"]:
                win.drop_handler(kinds["scripts"] + kinds["pipelines"])
            if first is not None:
                for i in range(lst.count()):
                    if lst.item(i).data(QtCore.Qt.UserRole) == first:
                        lst.setCurrentRow(i)
            elif kinds["other"]:
                flash("viewer: not an image — %s" % os.path.basename(kinds["other"][0]))

        def _on_row(i):
            if 0 <= i < lst.count():
                show(lst.item(i).data(QtCore.Qt.UserRole))

        def _hover(x, y):
            a = st["arrays"].get(st["cur"])
            pix_lbl.setText(_viewer_pixel_text(a, x, y) if a is not None else " ")

        def _use():
            if st["cur"] and _load_image_path(st["cur"]):
                flash("pipeline input ← %s" % os.path.basename(st["cur"]))

        def _step(k):
            if lst.count():
                lst.setCurrentRow((lst.currentRow() + k) % lst.count())

        lst.currentRowChanged.connect(_on_row)
        view.on_hover = _hover
        view.on_zoom = lambda z: zoom_lbl.setText("%d%%" % round(100 * z))
        b_fit.clicked.connect(lambda _=False: view.fit())
        b_one.clicked.connect(lambda _=False: view.set_zoom(1.0))
        b_use.clicked.connect(lambda _=False: _use())
        for key, fn in (("F", view.fit), ("1", lambda: view.set_zoom(1.0)),
                        ("Right", lambda: _step(1)), ("Left", lambda: _step(-1))):
            QtGui.QShortcut(QtGui.QKeySequence(key), dlg, fn)

        def _drag_enter(ev):
            if ev.mimeData().hasUrls():
                ev.acceptProposedAction()

        def _drop(ev):
            fs_ = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
            if fs_:
                _add(fs_); ev.acceptProposedAction()
        dlg.dragEnterEvent = _drag_enter
        dlg.dropEvent = _drop
        dlg._add = _add; dlg._list = lst; dlg._view = view; dlg._info = info
        dlg._pixel = pix_lbl; dlg._hover = _hover; dlg._use = _use; dlg._state = st
        persist_dialog_geometry(dlg, "imgviewer", default_size=(1100, 700))
        win._viewer_dlg = dlg
        win._localize(dlg)
        dlg.show()
        if paths:
            _add(paths)
        return dlg
    win._show_image_viewer = show_image_viewer

    def show_python_editor(code_text=None, name_hint=None):
        # Qt Creator / HDevelop-style Python workbench: a MULTI-DOCUMENT (tabbed) editor
        # + run console, so a worked example (or any fullseye script) can be opened,
        # modified and executed as-is — and, like HDevelop's main + sub-scripts, several
        # scripts stay open and editable at once (user spec 2026-08-30). Scripts run in
        # a subprocess (QProcess = non-blocking, GUI stays responsive) with the repo on
        # PYTHONPATH, exactly like the example galleries' Run buttons.
        if getattr(win, "_pyedit_dlg", None) is not None:
            d = win._pyedit_dlg
            d.show(); d.raise_(); d.activateWindow()
            if code_text is not None:
                win._pyedit["open_tab"](code_text, name_hint)
            return
        repo_root = os.path.dirname(os.path.abspath(__file__))
        dlg = QtWidgets.QDialog(win); tag_dialog(dlg, "reference"); dlg.setModal(False)
        v = QtWidgets.QVBoxLayout(dlg)
        CodeEditor = _code_editor_class(QtWidgets, QtGui, QtCore)
        Highlighter = _python_highlighter_class(QtGui, QtCore)
        tabs_ed = QtWidgets.QTabWidget()
        tabs_ed.setTabsClosable(True); tabs_ed.setMovable(True)
        tabs_ed.setDocumentMode(True)
        out = QtWidgets.QPlainTextEdit(); out.setReadOnly(True)
        out.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        out.setPlaceholderText("Run (F5) executes the CURRENT tab with the repo on PYTHONPATH; "
                               "output streams here")
        split = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        split.addWidget(tabs_ed); split.addWidget(out)
        split.setStretchFactor(0, 3); split.setStretchFactor(1, 1)
        status = QtWidgets.QLabel("ready"); status.setProperty("hint", True)
        b_new = QtWidgets.QPushButton("New")
        b_open = QtWidgets.QPushButton("Open…")
        b_save = QtWidgets.QPushButton("Save")
        b_saveas = QtWidgets.QPushButton("Save as…")
        b_samples = QtWidgets.QToolButton(); b_samples.setText("Samples ▾")
        b_samples.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        b_stop = QtWidgets.QPushButton("Stop"); b_stop.setEnabled(False)
        b_run = QtWidgets.QPushButton("Run (F5)"); b_run.setProperty("accent", True)
        btnrow = QtWidgets.QHBoxLayout()
        for w in (b_new, b_open, b_save, b_saveas, b_samples):
            btnrow.addWidget(w)
        btnrow.addWidget(status, 1); btnrow.addWidget(b_stop); btnrow.addWidget(b_run)
        v.addLayout(btnrow); v.addWidget(split, 1)
        dlg._proc = None

        def cur_editor():
            return tabs_ed.currentWidget()             # a CodeEditor page, or None

        def _tab_title(ed):
            name = os.path.basename(ed._path) if ed._path else (ed._hint or "untitled.py")
            return name + (" *" if ed._dirty else "")

        def _sync_tab(ed):
            i = tabs_ed.indexOf(ed)
            if i >= 0:
                tabs_ed.setTabText(i, _tab_title(ed))
            if ed is tabs_ed.currentWidget():
                dlg.setWindowTitle("Python Editor — %s" % _tab_title(ed))

        def open_tab(text, hint=None, path=None):
            # every document is its own tab (HDevelop main + sub-scripts); nothing is
            # ever replaced, so no discard-confirm is needed
            ed = CodeEditor()
            ed.on_drop_files = lambda fs_: win.drop_handler(fs_)   # .py はタブで、画像はビューアで
            ed.on_open_ledger_op = lambda name: win._open_ledger_runner(name)   # エディタ → 実行窓
            ed._hl = Highlighter(ed.document())
            ed._path = path; ed._hint = hint; ed._dirty = False
            ed._disk_text = text if path else None    # 開いた時のディスクの中身
            ed._disk_stamp = None                     # 開いた時のディスクの生のバイトの印(open_path が入れる)
            ed.setPlainText(text)
            ed.textChanged.connect(lambda ed=ed: _mark_dirty(ed))
            tabs_ed.setCurrentIndex(tabs_ed.addTab(ed, _tab_title(ed)))
            _sync_tab(ed)
            return ed

        def _mark_dirty(ed):
            if not ed._dirty:
                ed._dirty = True; _sync_tab(ed)

        def close_tab(i):
            ed = tabs_ed.widget(i)
            if ed is None:
                return
            if ed._dirty and ed.toPlainText().strip():
                # ★2026-11-13(第 3 回レビュー S6): 前は QMessageBox.question(Yes | No) で既定を渡しておらず、Enter で
                #   「Yes(捨てる)」だった。終了の時と同じ確認(CONFIRM_HOOK = Discard / Cancel。既定も Esc も Cancel)を通す
                if not CONFIRM_HOOK(dlg, tr("Discard changes?"),
                                    tr("'%s' has unsaved changes — close anyway?") % _tab_title(ed)):
                    return
            tabs_ed.removeTab(i); ed.deleteLater()
        tabs_ed.tabCloseRequested.connect(close_tab)
        tabs_ed.currentChanged.connect(
            lambda _i: (cur_editor() is not None) and _sync_tab(cur_editor()))

        def new_file():
            open_tab("# Fullseye scratch — the repo is on PYTHONPATH (import fullseye works).\n"
                     "import numpy as np\n"
                     "import fullseye\n"
                     "\n"
                     "img = np.zeros((64, 64), dtype=np.uint8)\n"
                     "img[16:48, 16:48] = 200\n"
                     "out = fullseye.apply(img, 'gaussian', 1.2, 0.0)\n"
                     "print('mean after gaussian:', float(out.mean()))\n",
                     "untitled.py")

        def save_to(path):
            ed = cur_editor()
            if ed is None:
                return False
            try:
                _atomic_write_text(path, ed.toPlainText())
            except Exception as e:
                report_error("save", e); return False
            ed._path = path; ed._dirty = False; _sync_tab(ed)
            ed._disk_text = ed.toPlainText()          # 今ディスクに在る中身(外で変わったかの基準)
            ed._disk_stamp = studio_pymode._file_stamp(path)   # 書いた直後のバイトの印(大きさ, SHA-256)
            flash("saved " + os.path.basename(path))
            return True

        def do_save_as():
            ed = cur_editor()
            if ed is None:
                return
            p, _f = QtWidgets.QFileDialog.getSaveFileName(
                dlg, "Save Python file",
                os.path.join(repo_root, ed._hint or "untitled.py"), "Python (*.py)")
            if p:
                save_to(p)

        def do_save():
            ed = cur_editor()
            if ed is None:
                return
            if ed._path:
                # ★2026-11-13(第 3 回レビュー S3): 外で変わったかは**生のバイト**の印で決める。前は UTF-8 の文字として
                #   読み、読めない(cp932 など)と「変わっていない」として聞かずに上書きした。読めない・印が無い時は
                #   「変わった」(聞く側)。外で消されたファイルは作り直すだけなので聞かない
                changed = False
                if os.path.isfile(ed._path):
                    now = studio_pymode._file_stamp(ed._path)
                    known = getattr(ed, "_disk_stamp", None)
                    changed = now is None or known is None or now != known
                if changed and not confirm_action(
                        dlg, tr("Save Python file"),
                        tr("%s was changed on disk by another program after it was opened here. Saving replaces "
                           "that version with the text of this tab; it cannot be brought back.")
                        % os.path.basename(ed._path), tr("Overwrite the file")):
                    return
                save_to(ed._path)
            else:
                do_save_as()

        def open_path(path):
            try:
                with open(path, "rb") as f:
                    raw = f.read()
                text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")   # 今までの読み方(改行を揃える)
            except Exception as e:
                report_error("open", e); return
            ed = open_tab(text, os.path.basename(path), path=path)
            ed._disk_stamp = studio_pymode._bytes_stamp(raw)   # 文面と同じ 1 回の読みから作る
            # ★2026-11-13(レビュー M5): ファイルから開いた Python は、初回の実行の前に確認する(run_code)。
            #   Python のモードの「ファイルから開いた Python」と同じ約束を、ドラッグ&ドロップと「開く」にも効かせる
            ed._from_file = True

        def do_open():
            p, _f = QtWidgets.QFileDialog.getOpenFileName(
                dlg, "Open Python file", repo_root, "Python (*.py)")
            if p:
                open_path(p)

        # -- Samples menu: every 2-D / 3-D worked example, grouped by task. Each opens
        #    as a NEW TAB without a path, so Save routes to Save-as (a shipped,
        #    validate()-checked example can never be overwritten by accident). --
        smenu = QtWidgets.QMenu(dlg)
        for label, modname in (("2-D examples", "examples2d"), ("3-D examples", "examples3d")):
            try:
                EXm = __import__(modname)
            except Exception:
                continue
            sub = smenu.addMenu(label)
            for task, ids in EXm.by_task().items():
                tsub = sub.addMenu(task)
                for i in ids:
                    tsub.addAction("%s — %s" % (i, EXm.get(i)["name"]),
                                   (lambda i=i, EXm=EXm:
                                    open_tab(EXm.code(i), i + ".py")))
        b_samples.setMenu(smenu)

        def run_code():
            ed = cur_editor()
            if dlg._proc is not None or ed is None:
                return
            text = ed.toPlainText()
            if not text.strip():
                flash("nothing to run — the editor is empty"); return
            if getattr(ed, "_from_file", False) and not getattr(ed, "_confirmed", False):
                # ファイルから開いた Python: 確認が済むまで走らせない(同じ中身なら次からは聞かない。中身が変われば聞き直す)。
                # 確認した後にこのタブで直した文面は、利用者が打った物として扱う(Python のモードと同じ)
                _pm = getattr(win, "_pymode", None)
                if _pm is None or not _pm.confirm_file_program(text, ed._path or getattr(ed, "_origin", None)):
                    status.setText(tr("Not run: the program was not confirmed")); return
                ed._confirmed = True
            # ★2026-11-13(第 2 回レビュー R4): **走らせるのは常に画面の文面**(一時の写し)。以前は、未編集のタブは
            #   ディスクのファイルを走らせていたので、開いた後でファイルが書き換わると、確認の窓に出した文面と違う物が
            #   走り、確認した後の書き換えは聞かずに走った。元のファイルの場所は PYTHONPATH に足す(隣の .py を import できる)。
            notice = ""
            if ed._path and not ed._dirty:
                try:
                    with open(ed._path, "r", encoding="utf-8") as f:
                        if f.read() != text:
                            notice = tr("The file changed on disk after it was opened: this tab still shows (and "
                                        "runs) the text it was opened with") + "\n"
                except (OSError, UnicodeDecodeError):
                    pass
            import tempfile
            d = os.path.join(tempfile.gettempdir(), "fullseye_studio")
            try:
                os.makedirs(d, exist_ok=True)
                script = scratch = os.path.join(d, "scratch_%d.py" % os.getpid())
                with open(script, "w", encoding="utf-8") as f:
                    f.write(text)
            except Exception as e:
                report_error("run", e); return
            shown_name = os.path.basename(ed._path) if ed._path else os.path.basename(script)
            out.setPlainText(notice + "$ py %s\n\n" % shown_name)
            status.setText("running…")
            proc = QtCore.QProcess(dlg)
            proc.setProcessChannelMode(QtCore.QProcess.MergedChannels)
            proc.setWorkingDirectory(repo_root)
            env = QtCore.QProcessEnvironment.systemEnvironment()
            _here = (os.path.dirname(os.path.abspath(ed._path)) + os.pathsep) if ed._path else ""
            env.insert("PYTHONPATH", _here + repo_root + os.pathsep + env.value("PYTHONPATH"))
            env.insert("PYTHONUTF8", "1")
            # UI 言語をライブラリ層(fsi18n)へ伝播 — スクリプトが出す fsi18n.msg()
            # 経由のメッセージが Studio の言語設定に追従する(docs/I18N.md)
            env.insert("FULLSEYE_LANG", getattr(win, "_lang", "en"))
            proc.setProcessEnvironment(env)
            def on_out():
                out.moveCursor(QtGui.QTextCursor.End)
                out.insertPlainText(bytes(proc.readAll()).decode("utf-8", "replace"))
                out.moveCursor(QtGui.QTextCursor.End)
            def on_done(code_, st=None):
                on_out()
                if st == QtCore.QProcess.CrashExit:
                    status.setText("stopped")
                elif code_ == 0:
                    status.setText("PASS ✓ (exit 0)")
                else:
                    status.setText("FAIL (exit %d)" % code_)
                dlg._proc = None
                b_run.setEnabled(True); b_stop.setEnabled(False)
                if scratch is not None:       # 実行済みスクラッチは残さない(コード残留防止)
                    try:
                        os.remove(scratch)
                    except OSError:
                        pass
            proc.readyRead.connect(on_out); proc.finished.connect(on_done)
            # System settings can point Run at another interpreter (venv etc.);
            # a broken path is refused up-front (fail-closed) instead of a cryptic
            # QProcess failure.
            interp = str(_settings()
                         .value("pyedit/interpreter", "") or "").strip()
            if interp and not os.path.isfile(interp):
                report_error("run", "configured interpreter not found: %s" % interp)
                dlg._proc = None; b_run.setEnabled(True); b_stop.setEnabled(False)
                return
            dlg._proc = proc; b_run.setEnabled(False); b_stop.setEnabled(True)
            proc.start(interp or sys.executable, [script])

        def stop_code():
            if dlg._proc is not None:
                dlg._proc.kill()

        b_new.clicked.connect(lambda _=False: new_file())
        b_open.clicked.connect(lambda _=False: do_open())
        b_save.clicked.connect(lambda _=False: do_save())
        b_saveas.clicked.connect(lambda _=False: do_save_as())
        b_run.clicked.connect(lambda _=False: run_code())
        b_stop.clicked.connect(lambda _=False: stop_code())
        QtGui.QShortcut(QtGui.QKeySequence("F5"), dlg, run_code)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+S"), dlg, do_save)

        def open_word_in_runner():
            ed = cur_editor()
            w = ed.word_under_cursor() if ed is not None else ""
            win._open_ledger_runner(w if w in ledger_op_names() else None)
        # 別窓なので本体の Ctrl+Shift+L は届かない —— エディタにも同じキーを置く
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Shift+L"), dlg, open_word_in_runner)

        win._pyedit = {"dlg": dlg, "tabs": tabs_ed, "editor": cur_editor, "output": out,
                       "status": status, "run": run_code, "stop": stop_code,
                       "open_tab": open_tab, "close_tab": close_tab, "save_to": save_to,
                       "open_path": open_path, "new": new_file}
        state["pyedit"] = win._pyedit
        if code_text is not None:
            open_tab(code_text, name_hint)
        else:
            new_file()
        persist_dialog_geometry(dlg, "pyedit", default_size=(920, 660))
        win._pyedit_dlg = dlg
        win._localize(dlg)                     # register + translate this lazy dialog
        dlg.show()

    def insert_code_into_editor(text, hint="ledger.py"):
        """コードを Python エディタへ差し込む。エディタが無ければ開いて新しいタブに入れる。

        開いていれば**いまのタブのカーソル位置**へ。import の行は、まだ無いものだけ先頭に足す
        (同じ import が増えていかない)。1 回の元に戻す(Ctrl+Z)で取り消せる。
        """
        def _at_end(ed):
            # 新しく開いたタブはカーソルが先頭に残る —— 次の差し込みが前に入らないよう末尾へ
            if ed is not None:
                c = ed.textCursor(); c.movePosition(QtGui.QTextCursor.End); ed.setTextCursor(c)
            return ed
        if getattr(win, "_pyedit_dlg", None) is None:
            show_python_editor(text, hint)
            return _at_end(win._pyedit["editor"]())
        win._pyedit_dlg.show(); win._pyedit_dlg.raise_()
        ed = win._pyedit["editor"]()
        if ed is None:
            return _at_end(win._pyedit["open_tab"](text, hint))
        new, pos = merge_script_into(ed.toPlainText(), ed.textCursor().position(), text)
        cur = ed.textCursor()
        cur.beginEditBlock()
        cur.select(QtGui.QTextCursor.Document)
        cur.insertText(new)
        cur.endEditBlock()
        cur.setPosition(min(pos, len(new)))
        ed.setTextCursor(cur)
        ed.setFocus()
        return ed
    win._insert_code_into_editor = insert_code_into_editor

    def pipeline_script():
        """いまのパイプラインを、開いている画像に当てて走るスクリプトにする。"""
        return model.export_standalone(input_path=state.get("image_path"),
                                       sample=state.get("input_sample"))

    act_code_to_editor.triggered.connect(
        lambda _=False: insert_code_into_editor(pipeline_script(), "pipeline.py"))
    act_result_to_ledger.triggered.connect(lambda _=False: open_ledger_runner(prefer_image=True))
    win._pipeline_script = pipeline_script
    win._main_view = view                                # 右クリックの項目をテストで数える

    def open_code_window(title, text, source_path=None):
        # A read-only, syntax-highlighted CODE window inside the MDI area — the sample-
        # browsing counterpart of a graphics window (user spec 2026-08-30: comparing
        # several samples and copying fragments between them is everyday work in an
        # MDI IDE). Non-singleton: open as many as needed; Window-menu tile/cascade
        # applies; select any fragment and Ctrl+C copies it.
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(4, 4, 4, 4); v.setSpacing(4)
        ed = QtWidgets.QPlainTextEdit(); ed.setReadOnly(True)
        ed.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        f = QtGui.QFont("Consolas"); f.setStyleHint(QtGui.QFont.Monospace); f.setPointSize(10)
        ed.setFont(f)
        ed.setPlainText(text)
        w._hl = _python_highlighter_class(QtGui, QtCore)(ed.document())
        hint = QtWidgets.QLabel("select any fragment — Ctrl+C copies it")
        hint.setProperty("hint", True)
        b_copy = QtWidgets.QPushButton("Copy all")
        b_edit = QtWidgets.QPushButton("Open in editor")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(hint, 1); row.addWidget(b_copy); row.addWidget(b_edit)
        v.addWidget(ed, 1); v.addLayout(row)

        def _copy_all(_=False):
            QtWidgets.QApplication.clipboard().setText(ed.toPlainText())
            flash("copied '%s' to the clipboard" % title)
        b_copy.clicked.connect(_copy_all)
        def _open_in_editor(_=False):
            show_python_editor(ed.toPlainText(), title)
            if source_path:
                # ★2026-11-13(第 2 回レビュー R10): ファイル(プロジェクトのパラメータなど)から読んだ文面をエディタへ
                #   送った物は「ファイルから開いた Python」と同じ: 初回の実行の前に確認する
                _cur = win._pyedit["editor"]()
                if _cur is not None:
                    _cur._from_file = True; _cur._origin = source_path
        b_edit.clicked.connect(_open_in_editor)
        sub = mdi.addSubWindow(w)
        sub.setWindowTitle(title)
        sub.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        sub.resize(520, 480)
        win._code_windows = [s for s in getattr(win, "_code_windows", [])
                             if s in mdi.subWindowList()]
        win._code_windows.append(sub)
        win._localize(sub)
        sub.show()
        return sub

    def add_op_by_name(n):
        row = _op_row(n)
        if row and row.get("backend") == "general":     # palette: general ops are run-via-CLI only
            flash(not_insertable_text(n, "general"))
            return
        push_undo()
        model.add_stage(n)
        mark_dirty()
        refresh_stage_list(select=len(model.stages) - 1)
        show_result()

    def show_palette():
        # actions first, then samples, recent files, then every operator — run by name,
        # keyboard-only. Disabled (context-unavailable) actions are skipped so the palette
        # never offers a command that would silently no-op.
        items = [("▸ " + studio_panels.plain_text(a.text()).replace("…", "").strip(), a.trigger)
                 for a in win._actions.values() if a is not act_palette and a.isEnabled()]
        action_keys = [k for k, a in win._actions.items() if a is not act_palette and a.isEnabled()]
        items += [("sample: " + nm, (lambda idx=i + 1: load_sample(idx)))
                  for i, nm in enumerate(recipes.names())]
        items += [("recent: " + os.path.basename(p), (lambda p=p: _open_recent(p)))
                  for p in _recent_paths()]
        items += [("op: " + r["name"], (lambda n=r["name"]: add_op_by_name(n))) for r in all_ops]
        # 台帳の op は「実行窓をその op で開く」(Ctrl+P → 名前 → Enter の 3 手で試せる。2026-10-03)
        items += [("ledger: " + n, (lambda n=n: win._open_ledger_runner(n))) for n in ledger_op_names()]
        labels = [lbl for lbl, _ in items]
        # 検索に当てる文字列 = 表示名 + 別名の語(日本語・英語)。先頭の action だけが別名を持つ
        hay = [(lbl + " " + PALETTE_WORDS.get(action_keys[i], "")) if i < len(action_keys) else lbl
               for i, lbl in enumerate(labels)]
        dlg = QtWidgets.QDialog(win); dlg.setWindowTitle(tr("Command palette"))
        tag_dialog(dlg, "editor")
        v = QtWidgets.QVBoxLayout(dlg)
        ed = QtWidgets.QLineEdit(); ed.setPlaceholderText("type an action or operator…  (Enter to run)")
        lst = QtWidgets.QListWidget()
        v.addWidget(ed); v.addWidget(lst)

        def refill(_=None):
            lst.clear()
            for i in palette_filter(hay, ed.text())[:200]:
                it = QtWidgets.QListWidgetItem(labels[i])
                it.setData(QtCore.Qt.UserRole, i)
                lst.addItem(it)
            if lst.count():
                lst.setCurrentRow(0)

        # A double-click on a QListWidget emits BOTH doubleClicked and activated, so
        # wiring run_sel() to both ran the chosen command twice (two stages inserted
        # per click). Keep a single activation path and latch it against re-entry.
        pal = {"ran": False}

        def run_sel():
            if pal["ran"]:
                return
            it = lst.currentItem() or (lst.item(0) if lst.count() else None)
            if it is not None:
                pal["ran"] = True
                idx = it.data(QtCore.Qt.UserRole)
                dlg.accept()
                items[idx][1]()

        ed.textChanged.connect(refill)
        ed.returnPressed.connect(run_sel)
        lst.itemActivated.connect(lambda _=None: run_sel())   # covers Enter AND double-click
        refill(); dlg.resize(560, 440); ed.setFocus()
        win._palette = {"filter": palette_filter, "labels": labels, "hay": hay, "run": run_sel,
                        "edit": ed, "list": lst, "state": pal}
        dlg.exec()

    # operator browser filters
    search_timer = QtCore.QTimer(win); search_timer.setSingleShot(True); search_timer.setInterval(250)
    search_timer.timeout.connect(refill_ops)
    search.textChanged.connect(lambda _=None: search_timer.start())
    cat.currentIndexChanged.connect(refill_ops)
    ops_fit_only.toggled.connect(lambda _=False: refill_ops())
    code_edit.cursorPositionChanged.connect(lambda: _ops_follow_upstream())
    win._ops_fit = {"check": ops_fit_only, "note": ops_fit_note, "upstream": _ops_upstream,
                    "insert_at": _ops_insert_position, "category": cat}

    # HDevelop-style autocomplete: typing shows op-name candidates in a popup; picking
    # one clears the category filter, filters the list to it, and selects it.
    op_completer = QtWidgets.QCompleter([r["name"] for r in all_ops], win)
    op_completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
    op_completer.setFilterMode(QtCore.Qt.MatchContains)
    op_completer.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
    search.setCompleter(op_completer)

    def _select_op_in_list(name):
        for i in range(op_list.count()):
            if op_list.item(i).data(QtCore.Qt.UserRole) == name:
                op_list.setCurrentRow(i); op_list.scrollToItem(op_list.item(i)); return True
        return False

    def on_op_completed(name):
        cat.setCurrentIndex(0)          # "all categories" so the picked op is visible
        search.setText(name)            # fires refill_ops synchronously
        _select_op_in_list(name)
    op_completer.activated[str].connect(on_op_completed)
    win._op_completer = op_completer
    win._select_op_in_list = _select_op_in_list
    # pipeline + knobs
    def _knob_label(letter, role, curated, spec=None):
        """The a/b label text for the selected op: its role's short name when known,
        "(–)" when the op curates the knob as genuinely unused, else the bare letter
        (an un-curated op may still use the knob, so we never claim it is unused).
        A param_specs entry (hand-verified or docstring-seeded) counts as curation."""
        if role:                                  # a curated, non-empty role
            short = role
            for sep in ("—", "=", "("):
                short = short.split(sep)[0]
            short = short.strip()
            _t = tr(short)
            short = _t if _t != short else short[:16]        # 訳があれば訳(短い)、無ければ従来どおり 16 字まで
            return "%s · %s" % (letter, short) if short else letter
        if curated and role == "":                # curated AND explicitly empty = unused
            return "%s (–)" % letter
        if spec is not None and (spec.get("kind") == "unused" or spec.get("label")):
            return _spec_head(spec, letter)
        return letter                             # un-curated op: keep it generic

    def on_op_selected(cur, _prev=None):
        if cur is None:
            state["run_once_available"] = True
            op_param.setText(tr("select an operator to see its signature"))
            lbl_a.setText("a"); lbl_b.setText("b")
            op_row_a.set_spec(param_specs.GENERIC_FLOAT); op_row_b.set_spec(param_specs.GENERIC_FLOAT)
            op_a_spin.setEnabled(True); op_b_spin.setEnabled(True)
            b_insert.setEnabled(True); b_help.setEnabled(False); b_run_once.setEnabled(not run_ctl.running); return
        name = cur.data(QtCore.Qt.UserRole)
        row = _op_row(name)
        op_param.setText(op_panel_signature(row) if row else cur.text())
        op_param.setToolTip(op_signature_detail(row) if row else cur.text())      # 実装の式も含む全文
        op_param_fit.refresh()
        if row and row.get("backend") == "general":
            # general-algorithm tier: read-only in the image UI (different seq/scalar
            # model). No a/b knobs, and Insert / Run once / Help are image-pipeline
            # actions that don't apply — run it via the CLI instead.
            lbl_a.setText("a"); lbl_b.setText("b")
            op_row_a.set_spec(param_specs.GENERIC_FLOAT); op_row_b.set_spec(param_specs.GENERIC_FLOAT)
            op_a_spin.setEnabled(False); op_b_spin.setEnabled(False)
            state["run_once_available"] = False
            b_insert.setEnabled(False); b_help.setEnabled(False); b_run_once.setEnabled(False)
            return
        curated = name in _ARG_ROLES
        a_role, b_role = op_arg_roles(name)
        specs = param_specs.spec_for(name)
        # typed widgets (σ px / iterations / kernel choice / on-off) follow the spec;
        # the raw spins keep their values (the knob is what Insert / Run once pass)
        for krow, letter in ((op_row_a, "a"), (op_row_b, "b")):
            krow.set_spec(specs[letter])
            krow.set_knob(krow.raw.value(), source="raw")
        lbl_a.setText(_knob_label("a", a_role, curated, specs["a"]))
        lbl_b.setText(_knob_label("b", b_role, curated, specs["b"]))
        # only disable a knob we KNOW is unused (curated "" or a source-verified spec);
        # never for an un-curated op
        # M3: 表か spec が未使用と言う時だけ止める(役割の表に無い op を「未使用」と言わない)
        a_unused = knob_use(name, "a")[0] == "unused"
        b_unused = knob_use(name, "b")[0] == "unused"
        op_a_spin.setEnabled(not a_unused); op_row_a.typed.setEnabled(not a_unused)
        op_b_spin.setEnabled(not b_unused); op_row_b.typed.setEnabled(not b_unused)
        lbl_a.setToolTip(tr(a_role) if a_role else specs["a"].get("doc") or knob_role_text(name, "a", a_role))
        lbl_b.setToolTip(tr(b_role) if b_role else specs["b"].get("doc") or knob_role_text(name, "b", b_role))
        state["run_once_available"] = True
        b_insert.setEnabled(True); b_help.setEnabled(True); b_run_once.setEnabled(not run_ctl.running)
    op_list.currentItemChanged.connect(on_op_selected)
    def _toggle_search_group(item):
        group = item.data(QtCore.Qt.UserRole + 4)
        if not group:
            return
        rows = search_state["rows"].get(group, [])
        collapsed = any(not r["item"].isHidden() for r in rows)
        for r in rows:
            r["item"].setHidden(collapsed)
        item.setText(("▸ " if collapsed else "▾ ") + item.text()[2:])
    op_list.itemClicked.connect(_toggle_search_group)
    win._op_arg_labels = (lbl_a, lbl_b)
    def _insert_clicked():
        cur = op_list.currentItem()
        if cur is None or not cur.data(QtCore.Qt.UserRole):
            _say = tr("Select an operator from the list first.")
            op_param.setText(_say); flash(_say)           # P-10: not silent
            return
        add_op(cur)
    b_insert.clicked.connect(lambda _=False: _insert_clicked())
    b_run_once.clicked.connect(lambda _=False: run_op_once())
    # itemActivated fires on BOTH Enter and double-click (one signal), so keyboard-only
    # pipeline building works and there is no double-insert from wiring two signals.
    def _on_op_item_activated(it):
        """Enter / ダブルクリック: 検索の「見本」の行(M12)は見本を開き、それ以外は add_op。

        ★先に行を読んでから振り分ける。add_op は一覧を作り直して行を消すので、2 つ目の受け手が後から同じ行を読むと
        Python ごと落ちた(access violation、2026-11-13 の全体の試験で発覚)。"""
        sample = it.data(QtCore.Qt.UserRole + 6) if it is not None else None
        if sample:
            win._open_search_sample(sample)
            return
        add_op(it)
    op_list.itemActivated.connect(_on_op_item_activated)

    def _insert_searched_op():
        """Enter in the search box inserts the highlighted row (the first insertable row on screen, see
        ``_search_enter_target``; a row the user clicked stays the choice)."""
        if search.text().strip() and search_timer.isActive():
            # 打った直後(表示がまだ前の語の結果)だけ検索し直す。結果が出ている時に作り直すと、
            # 利用者がクリックで選んだ行が消えていた。
            search_timer.stop()
            grouped_search(search.text().strip())
        it = op_list.currentItem()
        if it is None or not it.data(QtCore.Qt.UserRole) or it.isHidden():
            # ★2026-11-12 / 11-13: 選んでいない時は、見えている順で最初の「この環境で入れられ、前の段の出力を
            # 受けられる」行(定番の欄を含む。経緯は _search_enter_target)。
            it = _search_enter_target()
            if it is None:
                _rows = [op_list.item(i) for i in range(op_list.count())
                         if op_list.item(i).data(QtCore.Qt.UserRole) and not op_list.item(i).isHidden()]
                if any(op_insertable(r.data(QtCore.Qt.UserRole))[0] for r in _rows):
                    # ★2026-11-15: 入れられる行はあるが、どれも前の段の出力を受けられない(または、名前を正確に
                    # 打った op が受けられない)。黙って ERROR の段を作らず、入れずに理由を言う(行をクリックで
                    # 選べば、従来どおりその行が入る)。
                    _sort, _prev = _ops_upstream()
                    _exact = _search_exact_row()
                    if _exact is not None:
                        _xn = _exact.data(QtCore.Qt.UserRole)
                        _say = (tr("‘%s’ takes '%s', not '%s' (the output of stage %d, %s) — it was not added. "
                                   "Click its row to add it anyway.")
                                % (_xn, (_op_row(_xn) or {}).get("in_sort") or "?", _sort, _prev[0] + 1, _prev[1]))
                    else:
                        _say = (tr("None of the listed operators takes '%s' (the output of stage %d, %s). "
                                   "Click a row to add it anyway, or add the step its card names first.")
                                % (_sort, _prev[0] + 1, _prev[1]))
                    flash(_say); op_param.setText(_say); op_param_fit.refresh()
                    return
                # 入れられる行が 1 つも無い: 先頭の op の行を渡し、add_op が理由を UI の言語で言う
                it = _rows[0] if _rows else None
        if it is None:
            return
        _nm = it.data(QtCore.Qt.UserRole)
        if op_insertable(_nm)[1] == "ledger" and it is _search_exact_row():
            # ★2026-11-15: 台帳の op の名前を正確に打って Enter。段には入らないので、行のボタンと同じ
            # 「台帳の op を実行」の窓を今の画像で開き、理由を 1 行で言う(従来は隣の別の op が黙って入った)。
            _say = not_insertable_text(_nm, "ledger")
            flash(_say); op_param.setText(_say); op_param_fit.refresh()
            win._open_ledger_runner(_nm, prefer_image=True)
            return
        if add_op(it, raise_tab=False):         # 検索欄は見えたまま(キーは見えている欄に入る)
            # ★2026-11-15(PR #316 の独立レビュー 3 回目): 入った後は語を選んでおく。続けて打つ語が前の語を
            # 置き換える(従来は「二値化」の後に「ノイズ」と打つと「二値化ノイズ」で検索した)。
            search.selectAll()
    search.returnPressed.connect(_insert_searched_op)
    win._search_ui = {
        "edit": search, "list": op_list, "timer": search_timer, "search_now": grouped_search,
        "rows": lambda: search_state["rows"], "chips": lambda: search_state["chips"],
        "try": lambda name: run_op_once(name, _search_current_value()),
    }

    def jump_to_problem(item):
        ln_ = item.data(QtCore.Qt.UserRole + 20)
        if isinstance(ln_, int) and ln_ > 0:                # Program の構文エラー: その行へカーソルを移す
            code_edit.goto_line(ln_)
            return
        idx = item.data(QtCore.Qt.UserRole)
        if idx is not None and 0 <= idx < len(model.stages):
            stage_list.setCurrentRow(idx)
    # single-click as well as double-click / Enter navigates to the failing stage.
    problems_list.itemClicked.connect(jump_to_problem)
    problems_list.itemActivated.connect(jump_to_problem)
    samples.currentIndexChanged.connect(load_sample)
    stage_list.currentRowChanged.connect(lambda _=None: on_stage_selected())
    # every knob widget (slider / typed / raw spin) routes through the KnobRow, which
    # mirrors siblings with signals blocked and then reports the 0..1 knob once
    krow_a.changed = lambda knob, src: _on_row_changed("a", knob, src)
    krow_b.changed = lambda knob, src: _on_row_changed("b", knob, src)
    display.currentIndexChanged.connect(lambda _=None: show_result())
    # buttons
    b_rm.clicked.connect(remove); b_up.clicked.connect(lambda: move(-1)); b_dn.clicked.connect(lambda: move(1))
    b_load.clicked.connect(load_image); b_demo.clicked.connect(use_demo); b_save.clicked.connect(save_result)
    b_export.clicked.connect(export)
    b_zin.clicked.connect(lambda: view.zoom(1.25)); b_zout.clicked.connect(lambda: view.zoom(0.8))
    b_fit.clicked.connect(view.fit); b_11.clicked.connect(view.reset_zoom)
    # ONE handler each for Reset / Step / Run all — the pipeline-strip buttons, the Run
    # menu actions and the debugger F-keys below all share them (no duplicated lambdas)
    def _do_step():
        if _refuse_if_busy():
            return
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:                  # ★2026-11-13 Python のモード: F6 = 1 行実行
            _pm.step(); return
        step_to(min(selected_index() + 1, len(model.stages) - 1))

    def _do_run_all():
        if _refuse_if_busy():
            return None
        # ★実行キー(F5 / Ctrl+Return / Ctrl+R)は「いま書いてあるものを走らせる」(2026-09-19、GenSpark 第 8 報
        # N13): Program に未適用の編集があるのに実行キーを押すと**古いパイプライン**が走り、画面は
        # 「● unapplied edits」のまま何も変わらなかった(Xvfb + xdotool の実測、s8 → s9 が同一画面)。
        # 先に Apply し、Apply が通らなければ(構文エラー等は Program の状態表示に出る)走らせない。
        _forget_reported_failure()                          # 実行を始める: 前に知らせた失敗は「いまのエラー」でなくなる
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:                  # ★2026-11-13 Python のモード: F5 = 実行 / 続行
            _pm.run(); return
        code_edit.clear_runtime_errors()                    # 全体の実行を始める: 前の Program の実行の文は残さない
        prog = getattr(win, "_program", None)
        if state.get("code_dirty") and prog:
            prog["apply"]()
            if state.get("code_dirty"):
                return
            # Applying Program text starts the normal worker. Do not continue with
            # a synchronous step in the same GUI callback.
            if run_ctl.running:
                return None
        if not model.stages:
            _say_pipeline_is_empty()
            return
        step_to(len(model.stages) - 1)
        _flash_run_validity()

    def _say_pipeline_is_empty():
        """L10(2026-11-13、初回起動の点検): 空のパイプラインで F5 を押しても何も起きず、何も言わなかった。"""
        flash(tr("Nothing to run yet: add an operator first (type in the operator search box and press Enter, "
                 "or select one and press +)"))

    def _do_run_all_async():
        if _refuse_if_busy():
            return None
        _forget_reported_failure()
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:
            _pm.run(); return
        code_edit.clear_runtime_errors()                    # 全体の実行を始める: 前の Program の実行の文は残さない
        prog = getattr(win, "_program", None)
        if state.get("code_dirty") and prog:
            prog["apply"]()
            if state.get("code_dirty"):
                return
        if not model.stages:
            _say_pipeline_is_empty()                    # L10
            return
        stage_list.setCurrentRow(len(model.stages) - 1)
        return _start_run_if_idle()

    def _flash_run_validity():
        """Status bar after a run: 'ran' and 'valid' are two facts. Reports only; never fixes."""
        if not model.stages or model.image is None:
            return
        try:
            val = model.output()
        except Exception:
            return                                    # a stage raised: the Problems list says which
        v, why = assess_validity(val)
        cache_line = "  \u00b7  " + cache_summary_text(model.cache_summary())   # idea 113/114: cache range

        def _say_run(msg):
            state["run_flash_text"] = msg          # 言語を切り替えた時、この文が出ていれば作り直す(B-5)
            flash(msg)
        if v is False:
            _say_run(tr("Run: done / Result: needs review (%s)") % "; ".join(why) + cache_line)
        elif v is None:
            _say_run(tr("Run: done / Result: validity not judged") + cache_line)
        else:
            _say_run(tr("Run: done / Result: valid (as reported by the op)") + cache_line)
    win._do_step = _do_step; win._do_run_all = _do_run_all; win._do_reset = reset_to_raw
    win._do_run_all_async = _do_run_all_async               # exposed for tests
    b_reset.clicked.connect(reset_to_raw)
    b_step.clicked.connect(_do_step)
    b_runall.clicked.connect(_do_run_all_async)
    stage_list.model().rowsMoved.connect(on_rows_moved)     # drag-reorder -> permute model
    # menu / toolbar actions (share the same handlers as the buttons)
    act_open_img.triggered.connect(load_image); act_demo.triggered.connect(use_demo)

    def _open_viewer_dialog():
        ps, _f = QtWidgets.QFileDialog.getOpenFileNames(
            win, "Open images", "", "Images (%s)" % " ".join("*" + e for e in IMAGE_FILE_EXTS))
        show_image_viewer(ps or None)
    act_viewer.triggered.connect(lambda _=False: _open_viewer_dialog())
    act_save_res.triggered.connect(save_result); act_export.triggered.connect(export)
    act_roundtrip.triggered.connect(verify_exported_python)
    act_batch.triggered.connect(show_batch_dialog)
    act_save_view.triggered.connect(save_view)
    act_copy_res.triggered.connect(copy_result)
    act_quit.triggered.connect(win.close)
    act_remove.triggered.connect(remove)
    act_up.triggered.connect(lambda: move(-1)); act_down.triggered.connect(lambda: move(1))
    act_clear.triggered.connect(clear_pipe)
    act_dup.triggered.connect(duplicate_stage_ui)
    act_bypass.triggered.connect(toggle_bypass_ui)
    act_top.triggered.connect(lambda: move_to_end(True))
    act_bottom.triggered.connect(lambda: move_to_end(False))
    act_focus_search.triggered.connect(lambda: (search.setFocus(), search.selectAll()))
    act_undo.triggered.connect(undo_focused); act_redo.triggered.connect(redo_focused)
    # ★2026-11-13: やり直しは Ctrl+Shift+Z と Ctrl+Y のどちらでも。有効・無効は、フォーカスのある方の履歴に合わせる
    act_redo.setShortcuts([QtGui.QKeySequence("Ctrl+Shift+Z"), QtGui.QKeySequence("Ctrl+Y")])
    code_edit.undoAvailable.connect(_sync_undo_actions); code_edit.redoAvailable.connect(_sync_undo_actions)
    def _focus_moved(*_a):
        try:
            _now = _a[1] if len(_a) > 1 else None         # focusChanged(old, now)
            if _now is stage_list or _now is op_list:     # 「AI に聞く」の「選んでいる op」: 最後に触った一覧の物
                state["ask_op_from"] = "stage" if _now is stage_list else "ops"
            _sync_undo_actions()
        except RuntimeError:                              # 閉じた窓の部品(フォーカスの合図はアプリ全体で 1 本)
            _drop_focus_hook()

    def _drop_focus_hook(*_a):
        try:
            QtWidgets.QApplication.instance().focusChanged.disconnect(_focus_moved)
        except (RuntimeError, TypeError, AttributeError):
            pass
    QtWidgets.QApplication.instance().focusChanged.connect(_focus_moved)
    win.destroyed.connect(_drop_focus_hook)
    win._drop_focus_hook = _drop_focus_hook
    act_zin.triggered.connect(lambda: view.zoom(1.25)); act_zout.triggered.connect(lambda: view.zoom(0.8))
    act_fit.triggered.connect(view.fit); act_11.triggered.connect(view.reset_zoom)
    act_reset.triggered.connect(reset_to_raw)
    act_step.triggered.connect(_do_step)
    act_runall.triggered.connect(_do_run_all_async)

    # Debugger-style function keys that fire ANYWHERE in the window. The Ctrl+Arrow
    # step/run keys above are deliberately scoped to the pipeline list so they do
    # not fire while you type in the operator search box; function keys never clash
    # with typing, so these are WindowShortcut — press F6 to step from any panel,
    # F5 to run all, Shift+F5 to reset, exactly like a debugger (same _do_* handlers).

    act_dbg_run = _act("Run all (F5 / Ctrl+R)", "F5",
                       "Run the whole pipeline to the final result (debugger Run). Applies unapplied Program edits first")
    # Ctrl+R = 「実行」の一般的な慣習(GenSpark 第 8 報)。HDevelop 流の F5 はそのまま、別名として足す。
    act_dbg_run.setShortcuts([QtGui.QKeySequence("F5"), QtGui.QKeySequence("Ctrl+R")])
    act_dbg_step = _act("Step (F6)", "F6", "Advance one pipeline stage (debugger Step) — works from any panel")
    act_dbg_reset = _act("Reset to start (Shift+F5)", "Shift+F5", "Show the raw image — restart the step-through")
    for _a, _fn in ((act_dbg_run, _do_run_all), (act_dbg_step, _do_step), (act_dbg_reset, reset_to_raw)):
        _a.setShortcutContext(QtCore.Qt.WindowShortcut)   # fires app-wide, not only on the pipeline list
        _a.triggered.connect(_fn)
        win.addAction(_a)                                 # keep the shortcut active even without a menu
        # P-11 (2026-11-12): these three did the same as Run all / Step forward / Reset to start above, so the
        # Run menu listed every item twice.  They stay registered (F5 / Ctrl+R, F6, Shift+F5 keep working from
        # any panel); the menu shows one entry per action and its hint names the second key.
    # (registered into win._actions below, once that dict exists)
    # -- program / code editor wiring (parse <-> pipeline, timed run, step) ---- #
    import time as _time

    def program_text_from_model():
        if not model.stages:
            return _empty_program_text()
        # repr = full precision: the program must run the SAME pipeline as the model
        # (a 0.12345 knob used to come back as 0.123 after Sync/Apply)
        return "\n".join(("# bypassed: %s (%r, %r)" if _is_bypassed(st) else "%s (%r, %r)") % tuple(st[:3])
                         for st in model.stages)

    # ---- stage <-> editor line map (F2 review finding) ------------------------- #
    # Directive lines (dev_* / set_system / disp_*) and comments emit no stage, and an
    # unrolled `for` maps several stages onto one line; the gutter (breakpoints, the
    # execution cursor, per-line timings) is keyed by EDITOR LINE, the runners by
    # STAGE INDEX. state["stage_lines"][i] = 1-based editor line of stage i.
    def _stage_line(i):
        m = state.get("stage_lines")
        if m and len(m) == len(model.stages) and 0 <= i < len(m):
            return m[i]
        return i + 1                              # no map -> one op per line

    def _stages_done(exec_line):
        """How many stages lie on or before editor line *exec_line* (0 = none)."""
        if exec_line <= 0:
            return 0
        return sum(1 for i in range(len(model.stages)) if _stage_line(i) <= exec_line)

    def _set_stage_lines(lines):
        state["stage_lines"] = list(lines) if lines is not None else None

    def _fail_stage(i, name, exc, timings, what, inputs=None):
        """A stage raised inside the program runner: stop THERE, put the cursor on its
        line, name it in the status + Problems (F4 review finding)."""
        ln = _stage_line(i)
        msg = "✕ %s: stage %d (%s) on line %d failed: %s" % (what, i + 1, name, ln, truncate(exc, 140))
        code_status.setText(msg)
        info = studio_errors.explain_failure(exc, op_name=name, stage_index=i, inputs=inputs)
        info["_traceback"] = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        state["structured_errors"].append(info)
        state["program_error"] = (i, name, studio_errors.format_failure(info, _UI_LANG.get("code", "en")))
        _pm = getattr(win, "_pymode", None)       # Python のモードの間も出さない: 欄に居るのは Python の文書で、段の行ではない
        _on_line = not state.get("code_dirty") and not (_pm is not None and _pm.active)
        _note_reported_failure(info, ln if _on_line else None)      # 「AI に聞く」の「いまのエラー」
        if _on_line:                              # 未適用の編集が在る間は、段と行の対応が当てにならない: 行には出さない
            _lg = _UI_LANG.get("code", "en")      # その段の行の右側にも出す(★2026-11-30)。題と原因は Problems と同じ文
            _parts = [studio_errors.localize(info.get(k_), _lg).strip() for k_ in ("title", "cause")]
            code_edit.set_runtime_errors({ln: ": ".join(p_ for p_ in _parts if p_)})
            state["runtime_error_input"] = model.image    # この入力での失敗(差し替えたら消す: show_result)
        if state["dev_update"]["time"]:
            code_edit.set_timings(timings)
        if state["dev_update"]["pc"]:
            code_edit.set_exec_line(ln)
        stage_list.setCurrentRow(i)
        refresh_stage_list(select=i, sync_code=False)
        try:
            refresh_problems(model.cached_step_states())
        except Exception as e:
            state["errors"].append(("problems refresh failed", str(e)))
        flash(msg)

    def _run_stage(v, i, name, a, b):
        """The same computation api.run_pipeline performs for stage *i* on value *v*
        (entry coercion on the first stage, canonical-name resolution, feature ->
        float), so the timed run IS the displayed pipeline. KeyError for an unknown op."""
        if 0 <= i < len(model.stages) and _is_bypassed(model.stages[i]):
            return v                                  # switched off: the value passes through
        return api.run_pipeline(v, [(name, a, b)], coerce=(i == 0))

    def sync_program(force=False):
        # Never clobber what the user is typing OR unapplied edits (Codex #9): the
        # editor keeps the user's code until they Apply it or Reset — a pipeline
        # change no longer silently overwrites hand-written, not-yet-applied code.
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:                  # ★2026-11-13 Python のモード: 文面が正本。段の列から作り直さない
            return
        if not force and (code_edit.hasFocus() or state.get("code_dirty")):
            return
        code_edit.blockSignals(True)
        # 適用済みの dev_* / set_system 行は残す(モデル再生成で消さない)。HDevelop の
        # プログラム同様、表示ディレクティブはプログラムの一部。位置は先頭へ正規化される
        # (honest limit: op 行間の元位置までは復元しない — ディレクティブは適用順不問)。
        # Keep applied dev_*/set_system lines across model-driven rewrites; they are
        # normalised to the top (their exact interleaving is not round-tripped).
        dev_lines = state.get("dev_lines") or []
        body = program_text_from_model()
        code_edit.setPlainText("\n".join(dev_lines) + "\n" + body if dev_lines else body)
        code_edit.blockSignals(False)
        view.set_notice(None)                 # the editor now mirrors the model again (P-04)
        # regenerated text: directives first, then exactly one op per line
        _set_stage_lines([len(dev_lines) + i + 1 for i in range(len(model.stages))])
        code_edit.clear_exec()
        state["code_dirty"] = False
        # setPlainText parks the cursor at the top; HDevelop keeps it on the current
        # line — the selected stage, else after the last line (the insertion point)
        i = selected_index()
        _place_program_cursor(_stage_line(i) if 0 <= i < len(model.stages)
                              else code_edit.document().blockCount())

    def _on_code_changed():
        # A real user edit (sync_program blocks signals around its own setPlainText,
        # so this only fires for typing) → mark the Program as having unapplied edits.
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and (_pm.active or _pm._suspend_text):   # Python のモード: 「未適用」は無い / 色分けの付け外し
            _pm.on_text_changed(); return
        state["code_dirty"] = True
        code_status.setText("● unapplied edits — Apply to run, or Reset to discard")
    code_edit.textChanged.connect(_on_code_changed)

    def parse_program(text):
        # HDevelop-style syntax: op (a, b) / op a b, * and # comments, for/endfor and
        # if/else/endif control flow (expanded into the flat pipeline).
        return parse_hdev_program(text, op_names)

    def _mark_unapplied(reason):
        """The Program text was NOT applied: say so on the picture, which still shows the last
        applied pipeline (P-04). Cleared by the next successful apply or a model-driven rewrite."""
        showing_error = state.get("result") is None
        head = (tr("Not applied: the display shows the last applied pipeline") if showing_error
                else tr("Showing the previous result (not applied)"))
        view.set_notice(head + "\n" + reason)

    win._mark_unapplied = _mark_unapplied

    def apply_program():
        if _refuse_if_busy():
            return
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:                  # Python のモード: 文面が正本。適用は無い
            flash(tr("Python mode: the text is the source — press Run (F5)")); return
        text = code_edit.toPlainText()        # capture first: refresh_stage_list rewrites the editor
        stages, errs, src_lines = parse_hdev_program_lines(text, op_names)
        if errs:
            code_status.setText("✕ " + "  ·  ".join(errs[:3]))
            flash("code has %d error(s)" % len(errs))
            _mark_unapplied("  ·  ".join(errs[:3]))
            return
        # defense-in-depth: even though op_names excludes the general tier (so the parser
        # already rejects such a token), never let a general-algorithm op reach the image
        # pipeline via this path, which writes model.stages directly (no add_stage backstop).
        general = [s[0] for s in stages if (_op_row(s[0]) or {}).get("backend") == "general"]
        if general:
            code_status.setText("✕ general-algorithm op(s) can't run in an image pipeline: "
                                + ", ".join(general[:3]))
            flash("‘%s’ is a general-algorithm op (seq/scalar) — run it via CLI: "
                  "fullseye algo run %s" % (general[0], general[0]))
            _mark_unapplied("general-algorithm op(s) can't run in an image pipeline: " + ", ".join(general[:3]))
            return
        push_undo()
        view.set_notice(None)                 # this text is being applied
        model.stages = list(stages)           # the model setter normalises tuples -> lists
        mark_dirty()
        state["code_dirty"] = False           # the edits are now applied to the pipeline
        state["program_error"] = None
        _forget_reported_failure()            # ここで(dev_* の行を当てるより前に): その行の失敗は、この適用の「いまのエラー」
        code_edit.clear_runtime_errors()
        # dev_* / set_system 行を退避 — sync_program の再生成後もエディタに残す
        # (以前は Apply でディレクティブ行が消え、再 Apply の意味が変わっていた)
        state["dev_lines"] = [ln.rstrip() for ln in text.splitlines()
                              if _is_supported_directive_line(ln)]
        model.directives = list(state["dev_lines"])      # persisted with the pipeline (F11)
        state["directives_pending"] = 0
        _set_title()                          # 題の * は dev_* の行も見る(上の mark_dirty の時点では、まだ前の行)
        _set_stage_lines(src_lines)           # gutter <-> stage map for THIS text
        code_edit.clear_exec()                # 旧実行位置は新パイプラインと不整合 — Continue の誤表示防止
        code_status.setText("applied %d stage(s)" % len(stages))
        # Apply 済みの Program は、展開前のテキストと段→行マップをすでに持っている。
        # The applied Program already owns its unexpanded text and stage-to-line map.
        # ここで同期すると for/if のソース行と実行位置を段の連番へ作り直してしまう。
        # Syncing here would replace their source lines and execution position with stage indices.
        refresh_stage_list(select=(len(stages) - 1) if stages else None, sync_code=False)
        n_err = len(state["errors"])
        apply_dev_directives(text, reclaim_stale=True)   # state/style directives — pre-render; stale program windows reclaimed
        # Program Apply used to call show_result() here, which computed every
        # uncached stage on the GUI thread.  Reuse the normal frozen-snapshot
        # worker so even a newly pasted 512-stage program keeps the window alive.
        # _worker_done renders the result and then reapplies dev_disp_text.
        start_run_async()
        if len(state["errors"]) > n_err:      # a directive was rejected (bad set_system …)
            code_status.setText("applied %d stage(s)  ·  ✕ %s"
                                % (len(stages), truncate(state["errors"][-1][1], 100)))
        else:
            # ★P-13(2026-11-12): `gaussian (9.0, -3.0)` は通り、ライブラリが 0..1 に丸めて走らせる
            # (FullseyeFallbackWarning が出るだけで、画面は何も言わなかった)。どの値を何として走らせたかを言う。
            clamped = hdev_last_clamped()
            if clamped:
                msg = tr("⚠ knob outside 0..1, ran with the nearest limit: %s") % "  ·  ".join(clamped[:3])
                code_status.setText("applied %d stage(s)  ·  %s" % (len(stages), msg))
                flash(msg)

    def run_program(stop_at_breakpoints=True):
        if _refuse_if_busy():
            return
        code_edit.clear_runtime_errors()  # 新しい実行を始める: 前の実行の文は、走れずに戻る時(cannot run)も残さない
        try:
            v = model.result_upto(-1)     # the raw base image
        except Exception as e:
            code_status.setText(tr("cannot run: %s") % e); return
        state["program_error"] = None
        _forget_reported_failure()
        timings, last, hit_bp = {}, -1, False
        for i, (name, a, b) in enumerate(model.stages):
            t0 = _time.perf_counter()
            try:
                v = _run_stage(v, i, name, a, b)
            except Exception as e:             # unknown op (KeyError) or the op raised
                _fail_stage(i, name, e, timings, "run", [v]); return
            ln = _stage_line(i)
            timings[ln] = timings.get(ln, 0.0) + (_time.perf_counter() - t0) * 1000.0
            last = i
            if stop_at_breakpoints and ln in code_edit.breakpoints:
                hit_bp = True
                break
        if state["dev_update"]["time"]:
            code_edit.set_timings(timings)     # dev_update_time
        if state["dev_update"]["pc"]:
            code_edit.set_exec_line(_stage_line(last) if last >= 0 else 0)   # dev_update_pc
        if 0 <= last < len(model.stages):
            stage_list.setCurrentRow(last)     # show the result up to the reached line
            refresh_stage_list(select=last, sync_code=False)
        tmo = state["system"]["operator_timeout_ms"]
        slow = [ln for ln, ms in timings.items() if tmo and ms > tmo]   # soft set_operator_timeout
        code_status.setText("ran %d line(s) in %.1f ms%s%s"
                            % (len(timings), sum(timings.values()),
                               "  · stopped at breakpoint" if hit_bp else "",
                               ("  · %d stage(s) over %d ms timeout" % (len(slow), tmo)) if slow else ""))

    def step_program():
        if _refuse_if_busy():
            return
        if not model.stages:
            code_status.setText("no stages to step"); return
        done = _stages_done(code_edit._exec_line)        # stages at/before the cursor line
        nxt = max(1, min(done + 1, len(model.stages)))   # 1-based stage to execute
        state["program_error"] = None
        _forget_reported_failure()
        code_edit.clear_runtime_errors()
        tmap = dict(code_edit.timings)
        try:
            v = model.result_upto(-1)
        except Exception as e:
            code_status.setText("cannot step: %s" % e); return
        for i in range(nxt):
            name, a, b = model.stages[i]
            t0 = _time.perf_counter()
            try:
                v = _run_stage(v, i, name, a, b)
            except Exception as e:
                _fail_stage(i, name, e, tmap, "step", [v]); return
            if i == nxt - 1:
                tmap[_stage_line(i)] = (_time.perf_counter() - t0) * 1000.0
        if state["dev_update"]["time"]:
            code_edit.set_timings(tmap)
        ln = _stage_line(nxt - 1)
        if state["dev_update"]["pc"]:
            code_edit.set_exec_line(ln)        # dev_update_pc
        stage_list.setCurrentRow(nxt - 1)
        refresh_stage_list(select=nxt - 1, sync_code=False)
        code_status.setText("stepped to line %d (stage %d)" % (ln, nxt))

    def continue_program():
        if _refuse_if_busy():
            return
        # HDevelop F5 semantics (user spec 2026-08-30: pause / resume / restart-from-line
        # freedom): resume from the CURRENT execution line — not line 1 — to the next
        # breakpoint or the end. A gutter breakpoint is the "pause"; this is the "resume";
        # run_from() below is the "restart from an arbitrary line".
        if not model.stages:
            code_status.setText("no stages to run"); return
        exec_line = max(code_edit._exec_line, 0)        # 1-based last-executed EDITOR line
        start = _stages_done(exec_line)                 # stage index to resume from
        state["program_error"] = None
        _forget_reported_failure()
        code_edit.clear_runtime_errors()
        try:
            v = model.result_upto(start - 1)            # recompute state up to that stage
        except Exception as e:
            code_status.setText("cannot continue: %s" % e); return
        timings = dict(code_edit.timings); last = start - 1; hit_bp = False
        for i in range(start, len(model.stages)):
            name, a, b = model.stages[i]
            t0 = _time.perf_counter()
            try:
                v = _run_stage(v, i, name, a, b)
            except Exception as e:
                _fail_stage(i, name, e, timings, "continue", [v]); return
            ln = _stage_line(i)
            timings[ln] = timings.get(ln, 0.0) + (_time.perf_counter() - t0) * 1000.0
            last = i
            if ln in code_edit.breakpoints:
                hit_bp = True
                break
        if state["dev_update"]["time"]:
            code_edit.set_timings(timings)
        if state["dev_update"]["pc"]:
            code_edit.set_exec_line(_stage_line(last) if last >= 0 else 0)
        if 0 <= last < len(model.stages):
            stage_list.setCurrentRow(last)
            refresh_stage_list(select=last, sync_code=False)
        code_status.setText("continued line %d → %d%s"
                            % (_stage_line(start) if start < len(model.stages) else exec_line + 1,
                               _stage_line(last) if last >= 0 else exec_line,
                               "  · stopped at breakpoint" if hit_bp else ""))

    def run_from(line):
        # restart execution AT editor `line` (1-based): position the cursor before it, continue
        if _refuse_if_busy():
            return
        code_edit.set_exec_line(max(0, int(line) - 1))
        continue_program()

    def run_selection():
        """★2026-11-12 IDE 第 1 便(候補 10): Program で選んだ行(選びが無ければカーソルの行)の段だけを実行する。

        その前の段の出力は段のキャッシュから取る(古ければそこだけ計算する)。選んだ行より後ろの段は計算しない。
        未適用の編集があれば、先に適用する(行と段の対応が変わるので)。"""
        if _refuse_if_busy():
            return
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:                  # Python のモード: 選んだ行を直前の実行の名前空間で
            _pm.run_selection(); return
        if state.get("code_dirty"):
            apply_program()
            if state.get("code_dirty"):
                return
            if run_ctl.running:
                return
        cur = code_edit.textCursor()
        doc = code_edit.document()
        l1 = doc.findBlock(cur.selectionStart()).blockNumber() + 1
        end_blk = doc.findBlock(cur.selectionEnd())
        l2 = end_blk.blockNumber() + 1
        if cur.hasSelection() and l2 > l1 and cur.selectionEnd() == end_blk.position():
            l2 -= 1                                   # 選びが次の行の行頭で終わっていれば、その行は含めない
        idx = [i for i in range(len(model.stages)) if l1 <= _stage_line(i) <= l2]
        if not idx:
            code_status.setText(tr("no stage in the selected lines"))
            flash(tr("no stage in the selected lines"))
            return
        first, last = idx[0], idx[-1]
        state["program_error"] = None
        _forget_reported_failure()
        code_edit.clear_runtime_errors()
        try:
            v = model.result_upto(first - 1)          # 上流はキャッシュ(first == 0 なら入力画像)
        except Exception as e:
            code_status.setText(tr("cannot run: %s") % e); return
        timings = dict(code_edit.timings)
        t_sum = 0.0
        for i in range(first, last + 1):
            name, a, b = model.stages[i]
            t0 = _time.perf_counter()
            try:
                v = _run_stage(v, i, name, a, b)
            except Exception as e:
                _fail_stage(i, name, e, timings, "run", [v]); return
            dt = (_time.perf_counter() - t0) * 1000.0
            t_sum += dt
            timings[_stage_line(i)] = dt
        if state["dev_update"]["time"]:
            code_edit.set_timings(timings)
        if state["dev_update"]["pc"]:
            code_edit.set_exec_line(_stage_line(last))
        stage_list.setCurrentRow(last)
        refresh_stage_list(select=last, sync_code=False)
        ln_a, ln_b = _stage_line(first), _stage_line(last)
        code_status.setText((tr("ran line %d") % ln_a if ln_a == ln_b else tr("ran lines %d\u2013%d") % (ln_a, ln_b))
                            + "  \u00b7  %.1f ms" % t_sum)

    act_run_sel.triggered.connect(lambda _=False: run_selection())
    code_edit.on_run_selection = run_selection

    c_apply.clicked.connect(apply_program)
    def _generated_program_text():
        """Sync が Program 欄に書く文面(適用済みの表示の指示 + 段の列から作った行)。"""
        dev_lines = state.get("dev_lines") or []
        body = program_text_from_model()
        return "\n".join(dev_lines) + "\n" + body if dev_lines else body

    def sync_program_asked(_=False):
        """Sync のボタン: 適用済みの文面にコメント・空行・for / if が残っていて、作り直すとそれが消える時は先に聞く
        (段の列を変えた時の自動の作り直しは聞かない: 段の列が正本、という決まりの動き)。"""
        _pm = getattr(win, "_pymode", None)
        if not (_pm is not None and _pm.active) and not state.get("code_dirty") \
                and code_edit.toPlainText().strip() != _generated_program_text().strip():
            if not confirm_action(win, tr("Sync the Program"),
                                  tr("The Program text has comments, blank lines or for / if blocks that the stage "
                                     "list does not keep. Sync rebuilds the text from the stage list, one line per "
                                     "stage: those parts are lost and Ctrl+Z does not bring them back."),
                                  tr("Rebuild the text")):
                return
        sync_program()
    c_sync.clicked.connect(sync_program_asked)
    c_run.clicked.connect(lambda: run_program(True))
    c_cont.clicked.connect(lambda: continue_program())
    c_step.clicked.connect(step_program)
    def reset_program():
        state["code_dirty"] = False           # discard unapplied edits, restore code from the pipeline
        sync_program()
        code_edit.clear_exec()
        code_status.setText("ready")
    def reset_program_asked(_=False):
        """Reset のボタン: 未適用の編集があれば、捨てる前に聞く(捨てた文面は Ctrl+Z でも戻らない)。"""
        if state.get("code_dirty") and not confirm_action(
                win, tr("Reset the Program"),
                tr("The Program text has edits that were not applied. Reset throws them away and rebuilds the text "
                   "from the stage list; Ctrl+Z does not bring them back."), tr("Discard the edits")):
            return
        reset_program()
    c_reset.clicked.connect(reset_program_asked)
    win._program = {"edit": code_edit, "apply": apply_program, "run": run_program,
                    "step": step_program, "continue": continue_program, "run_from": run_from,
                    "parse": parse_program, "text": program_text_from_model,
                    "status": lambda: code_status, "stage_line": _stage_line,
                    "run_selection": run_selection}

    # -- ★2026-11-12 IDE 第 1 便: Program の構文エラーを Problems・波線・ガターへ(B-1)-------------- #
    def check_program_syntax(*_):
        """Program 欄の本文を解析し、エラー(行つき)を Problems と欄の波線・ガターの赤印へ出す。
        直すと印も消える。実行系には触らない(parse_program の結果を読むだけ)。"""
        _pm = getattr(win, "_pymode", None)
        if _pm is not None and _pm.active:                  # Python のモード: studio_program.check_program(実行しない)
            _pm.check_now(); return
        if _pm is not None:
            _pm.update_badge()                              # パイプラインのモードなのに Python らしい文面、を札に出す
        text = code_edit.toPlainText()
        errs_ = []
        saved = dict(_HDEV_CLAMPED)                       # 解析は「丸めたつまみ」の控えを作り直す。apply の結果を壊さない
        try:
            if not re.search(r"(?im)^\s*for\s+\d{6,}", text):      # 巨大な for の展開で欄が固まらない
                errs_ = list(parse_program(text)[1])
        except Exception:                                  # noqa: BLE001 - 検査が欄の入力を邪魔しない
            errs_ = []
        finally:
            _HDEV_CLAMPED.clear(); _HDEV_CLAMPED.update(saved)
        rows = []
        for e in errs_:
            m_ = re.search(r"line (\d+)", e)
            ln_ = min(max(int(m_.group(1)), 1), code_edit.blockCount()) if m_ else 1
            rows.append((ln_, e))
        per_line = {}
        for ln_, e in rows:
            per_line[ln_] = (per_line[ln_] + "; " + e) if ln_ in per_line else e
        # 欄は、行の増減でエラーの行番号を自分でずらし、消えた行の分を落とす(_inline_on_contents_change)。結果が前回と
        # 同じでも、欄が持っている物と違えば入れ直す(エラーの行を消して 250 ms 以内に Undo で戻した時など)。
        if rows == state.get("program_syntax_errors", []) and per_line == code_edit.errors():
            return
        state["program_syntax_errors"] = rows
        code_edit.set_errors(per_line)
        try:
            _refresh_problems_only()
        except Exception as exc:                           # noqa: BLE001
            _log_soft_failure("could not refresh the problems list after a syntax check", exc)

    _syntax_timer = QtCore.QTimer(win)
    _syntax_timer.setSingleShot(True)
    _syntax_timer.setInterval(250)
    _syntax_timer.timeout.connect(check_program_syntax)
    code_edit.document().contentsChanged.connect(_syntax_timer.start)   # 打つたび・sync_program の書き換えでも
    c_apply.clicked.connect(check_program_syntax)
    _apply_raw = win._program["apply"]

    def _apply_and_check():
        _apply_raw()
        check_program_syntax()
    win._program["apply"] = _apply_and_check
    win._program["check"] = check_program_syntax
    _fb = code_edit.find_bar
    win._program["find"] = {"bar": _fb, "find_edit": _fb.find_edit, "replace_edit": _fb.replace_edit,
                            "case": _fb.case, "next": _fb.btn_next, "prev": _fb.btn_prev,
                            "replace": _fb.btn_replace, "replace_all": _fb.btn_replace_all,
                            "close": _fb.btn_close, "count": _fb.count}
    code_edit.on_message = lambda m_: flash(m_)
    code_edit.on_open_help = lambda n_: show_op_help(n_)
    code_edit.on_font_change = lambda pt_: _apply_mono_font(pt_)

    # -- variables & objects window wiring (inspect / display any stage output) - #
    def _var_entries():
        ents = [("input", -1, "image")]
        try:
            states = model.cached_step_states()       # cache only: listing variables never runs a stage
        except Exception:
            states = []
        for i, (name, a, b) in enumerate(model.stages):
            kind = ((states[i]["state"] or {}).get("kind", "?") if i < len(states) else "?")
            ents.append(("%d: %s" % (i + 1, name), i, kind))
        return ents

    def show_variable_inspection():
        it = var_list.currentItem()
        if it is None:
            var_inspect.setPlainText(""); refresh_watches(); return
        try:
            val = model.cached_result(it.data(QtCore.Qt.UserRole))
            if val is None:
                var_inspect.setPlainText((tr("not computed") + (" (run or step to this stage)" if _UI_LANG["code"] != "ja"
                                          else "(実行するか、この段まで進めると計算されます)")))
            else:
                var_inspect.setPlainText(format_inspection(inspect_result(val)))
        except Exception as e:
            var_inspect.setPlainText("inspect error: %s" % e)
        refresh_watches()

    # -- watch-expression evaluation (widgets built next to var_inspect above) -- #
    _WATCH_BUILTINS = {"abs": abs, "len": len, "min": min, "max": max, "sum": sum,
                       "round": round, "float": float, "int": int, "bool": bool}

    def _save_watches():
        exprs = [watch_table.item(r, 0).text() for r in range(watch_table.rowCount())]
        _write_settings({"watch/expressions": exprs}, what="watch expressions")

    def refresh_watches():
        # every watch row is evaluated against the SELECTED variable; a failing
        # expression shows its error in place (never crashes the panel).
        it = var_list.currentItem()
        val = None
        if it is not None:
            try:
                val = model.cached_result(it.data(QtCore.Qt.UserRole))
            except Exception:
                val = None
        env = {"v": val, "np": np, "img": model.image}
        for r in range(watch_table.rowCount()):
            expr = watch_table.item(r, 0).text()
            try:
                # a local debugger-style watch window: the expressions are the user's
                # own, evaluated in-process on purpose (same trust level as the CLI)
                res = eval(expr, {"__builtins__": _WATCH_BUILTINS}, env)
                if isinstance(res, np.ndarray):
                    txt = ("%s %s mean=%.5g" % ("×".join(str(s) for s in res.shape),
                                                res.dtype, float(np.nanmean(res)))
                           if res.size else "empty array")
                else:
                    txt = repr(res)
            except Exception as e:
                txt = "⚠ %s" % e
            cell = QtWidgets.QTableWidgetItem(str(txt)[:200])
            cell.setToolTip(str(txt))
            watch_table.setItem(r, 1, cell)

    def add_watch(expr=None, persist=True):
        expr = (expr if isinstance(expr, str) else watch_input.text()).strip()
        if not expr:
            return
        r = watch_table.rowCount(); watch_table.insertRow(r)
        watch_table.setItem(r, 0, QtWidgets.QTableWidgetItem(expr))
        watch_input.clear()
        if persist:
            _save_watches()
        refresh_watches()

    def del_watch():
        r = watch_table.currentRow()
        if r >= 0:
            watch_table.removeRow(r); _save_watches(); refresh_watches()

    w_add.clicked.connect(lambda _=False: add_watch())
    watch_input.returnPressed.connect(add_watch)
    w_del.clicked.connect(lambda _=False: del_watch())
    _saved_watches = _settings().value("watch/expressions") or []
    if isinstance(_saved_watches, str):           # QSettings round-trips a 1-list as str
        _saved_watches = [_saved_watches]
    for _e in _saved_watches:
        add_watch(str(_e), persist=False)
    win._watch = {"table": watch_table, "input": watch_input, "add": add_watch,
                  "remove": del_watch, "refresh": refresh_watches}

    _VAR_THUMB = 44

    def _contour_icon(xld):
        """Thumbnail for an XLD contour set ``{"shape": (H,W), "cs": [Nx2 (row,col)]}``:
        the polylines scaled into the ``_VAR_THUMB`` box, so a contour variable reads
        as iconic (its geometry is visible) as HDevelop's Variable window shows XLD —
        rather than an opaque 'control' with no preview."""
        cs = xld.get("cs") or []
        shp = xld.get("shape") or (1, 1)
        H, W = max(int(shp[0]), 1), max(int(shp[1]), 1)
        pm = QtGui.QPixmap(_VAR_THUMB, _VAR_THUMB)
        pm.fill(QtGui.QColor(_C("bg1")))              # match the panel background
        if cs:
            p = QtGui.QPainter(pm)
            p.setRenderHint(QtGui.QPainter.Antialiasing, True)
            pen = QtGui.QPen(QtGui.QColor(_C("accent"))); pen.setWidthF(1.2); p.setPen(pen)
            s = (_VAR_THUMB - 2) / max(H, W)          # uniform scale, keep aspect, 1px margin
            ox, oy = (_VAR_THUMB - s * W) / 2.0, (_VAR_THUMB - s * H) / 2.0
            for c in cs:
                try:
                    pts = np.asarray(c, float)
                except Exception:
                    continue                      # a ragged/malformed contour entry is skipped
                if pts.ndim != 2 or pts.shape[0] < 2 or pts.shape[1] < 2:
                    continue
                poly = QtGui.QPolygonF([QtCore.QPointF(ox + pts[i, 1] * s, oy + pts[i, 0] * s)
                                        for i in range(pts.shape[0])])   # (row,col)->(x,y)
                p.drawPolyline(poly)
            p.end()
        return QtGui.QIcon(pm)                         # empty XLD -> honest blank thumbnail

    def _var_icon(val):
        """A small thumbnail for an iconic variable: image/region shows its raster
        shape, a contour (XLD) shows its polylines. None for control scalars."""
        if isinstance(val, np.ndarray) and val.ndim in (2, 3):
            qi = _to_qimage(apply_display(val, display.currentText()), QtGui)
            if qi is not None:
                pm = QtGui.QPixmap.fromImage(qi).scaled(
                    _VAR_THUMB, _VAR_THUMB, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
                return QtGui.QIcon(pm)
        elif isinstance(val, dict) and "cs" in val:
            return _contour_icon(val)
        return None

    def refresh_variables():
        if not state["dev_update"]["var"]:
            return                            # dev_update_var('off'): variable window frozen
        sel = var_list.currentRow()
        var_list.blockSignals(True); var_list.clear()
        var_list.setIconSize(QtCore.QSize(_VAR_THUMB, _VAR_THUMB))
        for label, idx, kind in _var_entries():
            try:
                val = model.cached_result(idx)
            except Exception:
                val = None
            ic = _var_icon(val)                      # iconic vars get a shape thumbnail
            iconic = ic is not None
            it = QtWidgets.QListWidgetItem("%s   %s · %s" % (label, kind, "iconic" if iconic else "control"))
            it.setData(QtCore.Qt.UserRole, idx)
            if ic is not None:
                it.setIcon(ic)
            var_list.addItem(it)
        var_list.setCurrentRow(sel if 0 <= sel < var_list.count() else var_list.count() - 1)
        var_list.blockSignals(False)
        _mark_variable_frontier()
        show_variable_inspection()

    def _mark_variable_frontier():
        """Grey out variables whose stage output lies past the current execution
        frontier (the selected stage) so that, during step-through, not-yet-reached
        outputs read as *pending* instead of already-present (Codex #8). Row 0 = the
        raw input (always live); stage i's output is live once the frontier reaches i."""
        frontier = stage_list.currentRow()             # -1 = only the raw input is live
        for r in range(var_list.count()):
            it = var_list.item(r)
            idx = it.data(QtCore.Qt.UserRole)
            pending = isinstance(idx, int) and idx > frontier
            it.setForeground(QtGui.QColor(_C("muted")) if pending else QtGui.QBrush())
            base = it.text().split("   ", 1)
            tag = base[1] if len(base) == 2 else ""
            want = (tag.replace(" · pending", "") + (" · pending" if pending else ""))
            if want != tag:
                it.setText("%s   %s" % (base[0], want))
    win._mark_variable_frontier = _mark_variable_frontier

    def display_variable(target="current"):
        """Show the selected variable (HDevelop: double-click iconic → current window).

        ``target``: ``"current"`` = the active graphics window (dev_display),
        ``"new"`` = a fresh window, ``"main"`` = the resident primary view.
        Legacy booleans are accepted (``True`` → new window, ``False`` → main)."""
        if target is True:
            target = "new"
        elif target is False:
            target = "main"
        it = var_list.currentItem()
        if it is None:
            return
        try:
            val = model.result_upto(it.data(QtCore.Qt.UserRole))
        except Exception as e:
            flash("cannot display: %s" % e); return
        if isinstance(val, np.ndarray) and val.ndim in (2, 3):
            qi = _to_qimage(apply_display(val, display.currentText()), QtGui)
            pm = QtGui.QPixmap.fromImage(qi) if qi is not None else None
            if pm is None:
                flash("cannot render variable"); return
            vtitle = "var %s" % it.text().split("  ", 1)[0]
            if target == "new":
                new_graphics_window(pm, title=vtitle)
            else:
                v = view if target == "main" else _current_view()
                v.set_pixmap(pm); v.fit(); v.set_data(val)
                where = "Graphics %d" % (_current_handle() if target == "current" else 1)
                flash("displayed %s in %s" % (vtitle, where))
        else:
            flash("variable is not iconic — see the inspector")

    var_list.currentRowChanged.connect(lambda _r: show_variable_inspection())
    var_list.itemDoubleClicked.connect(lambda _it: display_variable("current"))  # HDevelop: → current window
    v_disp.clicked.connect(lambda: display_variable("new"))
    v_here.clicked.connect(lambda: display_variable("current"))
    win._variables = {"list": var_list, "refresh": refresh_variables, "display": display_variable}
    # ★2026-11-12(B-3): パネルを閉じたまま実行すると、一覧は実行前の『? · control』のまま古かった。
    #   開いた(タブの裏から前へ出た)時に、キャッシュから作り直す(計算はしない)。
    #   dock の visibilityChanged(True) は窓の配置次第で届かないので、中身の部品の Show で受ける。
    class _ShowWatcher(QtCore.QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.Show:
                QtCore.QTimer.singleShot(0, refresh_variables)
            return False
    win._var_show_watcher = _ShowWatcher(win)
    var_w.installEventFilter(win._var_show_watcher)
    win._contour_icon = _contour_icon                # exposed for the headless thumbnail test

    # -- dedicated Operator Help dialog (HTML: args / usage / sample code / links) - #
    help_browser = QtWidgets.QTextBrowser()
    help_browser.setOpenLinks(False)          # custom op:/sample:/run: anchors handled below
    _themed_style(help_browser, "QTextBrowser{{background:{bg1};border:1px solid {line};}}")
    help_dialog = QtWidgets.QDialog(win)       # dedicated, non-modal (good for multi-monitor)
    help_dialog.setWindowTitle("Operator help — Fullseye Studio")
    help_dialog.resize(560, 640)
    _hdl = QtWidgets.QVBoxLayout(help_dialog)
    _htop = QtWidgets.QHBoxLayout()
    hd_back = QtWidgets.QPushButton("◀"); hd_back.setToolTip("Back")
    hd_fwd = QtWidgets.QPushButton("▶"); hd_fwd.setToolTip("Forward")
    help_pick = QtWidgets.QComboBox(); help_pick.setEditable(True)
    # "Jump to any operator's help" spans BOTH registries. 3-D ops are suffixed "  (3D)" so a
    # name shared by a 2-D and a 3-D op (e.g. fill_holes) stays unambiguous; the display text
    # maps back to (dim, name) for dim-aware help dispatch via show_op_help.
    _help_entries = {n: ("2d", n) for n in op_names}
    _help_d3 = []
    try:
        import ops3d as _o3
        for _n in sorted(_o3.OPS3D):
            _disp = "%s  (3D)" % _n
            _help_entries[_disp] = ("3d", _n); _help_d3.append(_disp)
    except Exception:
        pass
    # Ledger families (math / optics / imgmetrics / tomography / …) are **discovered from
    # the generated help tree**, not from an import list: `tools/opdocs.py html` writes
    # op_help/<dim>/<op>.html, so a new family shows up here with no change to studio.py.
    #
    # 2026-09-05: before this, the picker only knew 2-D and 3-D, so the 494 ledger help
    # pages were generated and shipped but **could not be opened from Studio at all**.
    _help_led = []
    try:
        _hroot = _help_root()
        for _dim in sorted(os.listdir(_hroot)):
            if _dim == "3d" or not os.path.isdir(os.path.join(_hroot, _dim)):
                continue
            for _f in sorted(os.listdir(os.path.join(_hroot, _dim))):
                # skip the per-language siblings (<op>.<lang>.html): their stem has a dot
                if not _f.endswith(".html") or _f.count(".") != 1:
                    continue
                _n = _f[:-5]
                _disp = "%s  (%s)" % (_n, _dim)
                _help_entries[_disp] = (_dim, _n); _help_led.append(_disp)
    except Exception:
        pass
    # M15: 名前の順に並べる(欄の自動補完は並びの最初の前方一致を選ぶので、select_shape が select_shape_xld より先に)
    help_pick.addItems(sorted(op_names) + sorted(_help_d3) + sorted(_help_led))
    help_pick.setInsertPolicy(QtWidgets.QComboBox.NoInsert)       # 打った語を新しい行として足さない
    help_pick.setToolTip("Jump to any operator's help (2-D image ops, 3-D point/mesh/volume ops, "
                         "and the ledger families: math / optics / imgmetrics / …)")
    hd_copy = QtWidgets.QPushButton("Copy sig")
    hd_copy.setToolTip("Copy this operator's signature to the clipboard")
    _htop.addWidget(hd_back); _htop.addWidget(hd_fwd); _htop.addWidget(help_pick, 1); _htop.addWidget(hd_copy)
    _hdl.addLayout(_htop); _hdl.addWidget(help_browser, 1)

    # ヘルプ側の言語。``None`` は UI の言語に追従する、という意味(既定)。ページ内の
    # 言語リンクを押したときだけ固定され、UI の言語を切り替えると追従へ戻る。
    _help_lang = {"code": None}
    _help_cur = {"kind": "op", "name": None, "dim": "2d"}
    win._help_lang = _help_lang

    def _cur_help_lang():
        return _help_lang["code"] or getattr(win, "_lang", "en")

    def _help_title():
        return "%s — Fullseye Studio" % tr("Operator help")

    def _localize_help():
        """Register the lazy help dialog before showing it / 遅延生成したヘルプ窓を表示前に登録する。"""
        win._localize(help_dialog)

    def show_op_help(name, dim="2d"):
        if not name:
            return
        _localize_help()
        help_dialog.setWindowTitle(_help_title())
        _lang = _cur_help_lang()
        _help_cur.update(kind="op", name=name, dim=dim)
        bar = help_lang_bar(name, dim, _lang, "op")
        if dim != "2d":
            row = None
            if dim == "3d":
                try:
                    import ops3d as _o3
                    row = _o3.OPS3D.get(name)
                except Exception:
                    row = None
            help_browser.setHtml(_themed_html(bar + op_help_html(name, _lang, meta=row, dim=dim)))
            disp = "%s  (3D)" % name if dim == "3d" else "%s  (%s)" % (name, dim)
        else:
            row = _op_row(name) or {"in_sort": "?", "out_sort": "?"}
            help_browser.setHtml(_themed_html(bar + op_help_html(name, _lang, row)))
            disp = name
        i = help_pick.findText(disp)
        if i >= 0:
            help_pick.blockSignals(True); help_pick.setCurrentIndex(i); help_pick.blockSignals(False)
        help_dialog.show(); help_dialog.raise_(); help_dialog.activateWindow()

    def show_guide_page(stem):
        """族ガイド / 背景知識ガイドを開く(言語の切替リンクつき)。"""
        _localize_help()
        help_dialog.setWindowTitle(_help_title())
        lang = _cur_help_lang()
        base = _help_root()
        for fn in ("guide_%s.%s.html" % (stem, lang), "guide_%s.html" % stem):
            p = os.path.join(base, fn)
            if not os.path.exists(p):
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    body = f.read()
            except Exception:
                break
            _help_cur.update(kind="guide", name=stem, dim="2d")
            help_browser.setHtml(_themed_html(help_lang_bar(stem, "2d", lang, "guide") + body))
            flash("opened guide: " + stem)
            return
        flash("guide not built: run `py -3.11 tools/opdocs.py html`")

    def _help_anchor(url):
        s = url.toString()
        # 台帳(math / optics / imgmetrics / …)のページは兄弟 op / 次の op / 族ガイドへの
        # リンクを ``op<dim>:`` / ``guide<dim>:`` で持つ。ここが ``op3d:`` と ``guide2d:``
        # しか見ていなかったので、台帳ページ上のリンクは**どれも押しても何も起きなかった**
        # (2026-09-05)。接頭辞から次元を切り出して一般化する。
        if s.startswith("op3d:"):              # related 3-D operator link
            show_op_help(s[5:], "3d")
        elif s.startswith("op:"):              # related-operator link (2-D)
            show_op_help(s[3:])
        elif s.startswith("lang:"):            # 同じページを別の言語で開き直す
            code = s.split(":", 1)[1]
            _help_lang["code"] = code
            if _help_cur["kind"] == "guide":
                show_guide_page(_help_cur["name"])
            elif _help_cur["name"]:
                show_op_help(_help_cur["name"], _help_cur["dim"])
        elif s.startswith("guide") and ":" in s:   # guide2d: / guidemath: / guideoptics: …
            show_guide_page(s.split(":", 1)[1])
        elif re.match(r"^op[a-z0-9]+:", s):        # opmath: / opoptics: / opimgmetrics: …
            scheme, rest = s.split(":", 1)
            show_op_help(rest, scheme[2:])
        elif s.startswith("sample:") or s.startswith("run:"):   # load a sample pipeline
            import urllib.parse as _up
            code = _up.unquote(s.split(":", 1)[1])
            if not confirm_discard("Load the sample from help"):
                return
            _pm = getattr(win, "_pymode", None)
            if _pm is not None and _pm.active:  # Python の文面を置き換えない: パイプラインのモードへ(Python の文面は残る)
                _pm.set_mode("pipeline", announce=False)
                if _pm.active:
                    return
            code_edit.setPlainText(code)
            apply_program()
            if s.startswith("run:"):
                run_program(True)
            try:
                win._docks["program"].show(); win._docks["program"].raise_()
            except Exception:
                pass
            flash("loaded sample pipeline from help")
        elif s.startswith("example2d:") or s.startswith("example3d:"):   # worked-example source
            scheme, ex = s.split(":", 1)
            sub = "examples_3d" if scheme == "example3d" else "examples"
            p = os.path.join(os.path.dirname(_ASSETS), sub, ex + ".py")
            if os.path.exists(p):
                try:
                    with open(p, encoding="utf-8") as f:
                        src = f.read()
                    esc = src.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    help_browser.setHtml(_themed_html(
                        "<h2 style='color:#f5a524'>%s</h2>"
                        "<p style='color:#8b91a0'>実行できる検証済みサンプル · "
                        "<code>py -3.11 %s/%s.py</code></p>"
                        "<pre style='background:#12141b;border:1px solid #2c313f;padding:6px;"
                        "color:#22d3bf'>%s</pre>" % (ex, sub, ex, esc)))
                    flash("opened example source: " + ex)
                except Exception:
                    pass
            else:
                flash("example source not found: %s/%s.py" % (sub, ex))

    help_browser.anchorClicked.connect(_help_anchor)
    # entries map display-text -> (dim, name); show_op_help takes (name, dim), so pass them
    # in that order (unpacking the tuple directly would swap them: name<-dim, dim<-name).
    help_pick.currentTextChanged.connect(
        lambda t: show_op_help(_help_entries[t][1], _help_entries[t][0]) if t in _help_entries else None)

    def _help_pick_enter():
        """M15: Enter で、打った語に一番近い項目を開く(完全一致 → HALCON の名前 → 前方一致 → 部分一致)。"""
        ed_ = help_pick.lineEdit()
        text = ed_.text()
        if ed_.hasSelectedText() and ed_.selectionStart() + len(ed_.selectedText()) == len(text):
            text = text[:ed_.selectionStart()]             # 自動補完が足した尾は、打った語ではない
        target = help_query_target(text, list(_help_entries),
                                   {r["name"]: r.get("halcon") for r in all_ops if r.get("halcon")})
        if target is None:
            flash(tr("No operator help matches '%s'") % text.strip())
            return
        if target.lower() != text.strip().lower():
            flash(tr("'%s' → %s") % (text.strip(), target))
        help_pick.blockSignals(True); help_pick.setCurrentIndex(help_pick.findText(target))
        help_pick.blockSignals(False)
        show_op_help(_help_entries[target][1], _help_entries[target][0])
    help_pick.lineEdit().returnPressed.connect(_help_pick_enter)
    def _copy_help_sig():
        t = help_pick.currentText()
        entry = _help_entries.get(t)
        if entry and entry[0] == "3d":         # 3-D op: signature from the ops3d registry
            try:
                import ops3d as _o3, inspect as _insp
                info = _o3.OPS3D.get(entry[1]) or {}
                fn = info.get("func")
                sig = str(_insp.signature(fn)) if fn is not None else "(...)"
                QtWidgets.QApplication.clipboard().setText("%s.%s%s" % (info.get("module", ""), entry[1], sig))
                flash("copied signature: " + entry[1] + " (3D)")
            except Exception:
                pass
            return
        row = _op_row(t)
        if row:
            QtWidgets.QApplication.clipboard().setText(op_signature_detail(row))
            flash("copied signature: " + t)
    hd_copy.clicked.connect(_copy_help_sig)
    hd_back.clicked.connect(help_browser.backward)
    hd_fwd.clicked.connect(help_browser.forward)
    b_help.clicked.connect(
        lambda: show_op_help(op_list.currentItem().data(QtCore.Qt.UserRole)) if op_list.currentItem() else None)
    win._help = {"dialog": help_dialog, "browser": help_browser, "show": show_op_help,
                 "pick": help_pick, "entries": _help_entries}

    def sync_panels():
        sync_program(); refresh_variables()
    win._code_sync = sync_panels
    sync_panels()

    # ---- 「?」(AI に聞く、2026-11-30) ---------------------------------------------------------- #
    # ★公開サイト https://furuse.work/ の「?」と同じ考え方を Studio に入れる(作者 2026-11-29:「この「?機能」は Studio にも
    #   あると良いかもね」)。Studio 自身は何も送らない: 相談文を組み立てて窓の下見に出し(studio_ask)、利用者が
    #   「<AI> で開く」を押したら、利用者のブラウザがその URL を開く(studio_ask_qt)。AI に推測させないために貼るのは、
    #   Studio が手元に持つ確かな文だけ(op の説明・出たエラーの文・Program 欄の文面)。文面は、その文脈を選んだ時に
    #   だけ読む。入口は Help ▸ AI に聞く…・上の帯の「?」・op の一覧と Problems 欄の右クリック・コマンドパレット。
    #   相談文に入る文は、手元のパスをファイル名だけにしてから入る(studio_ask.hide_local_paths。エラーの文には
    #   開こうとしたファイルのフルパスが入る)。
    def _ask_selected_op():
        """選んでいる op: 最後に触った一覧が段の一覧ならその段、なければ op の一覧で選んでいる op、どちらも無ければ
        選んでいる段。無ければ None。

        ★2026-11-30(公開前の独立レビュー M5): F1 と同じく「段の一覧に焦点が在れば」で決めていた為、「AI に聞く」の窓に
        焦点が移ると、段の op が op の一覧の別の op に入れ替わった。焦点でなく、最後に焦点を受けた一覧を覚えておく
        (_focus_moved)。"""
        i = selected_index()
        if state.get("ask_op_from") == "stage" and 0 <= i < len(model.stages):
            return model.stages[i][0]
        cur = op_list.currentItem()
        name = cur.data(QtCore.Qt.UserRole) if cur is not None else None
        if not name and 0 <= i < len(model.stages):
            name = model.stages[i][0]
        return name or None

    def _ask_op_help(name):
        """相談文に貼る op の説明: 署名の欄の文(sort・category・HALCON の別名・つまみの役割・実装の式)と、ヘルプの
        ページの文(HTML を落とした物)。ページの書かれていない op に出す「生成したカード」は貼らない(「2 つの
        つまみ a, b」と決めつけた文で、台帳の op には当てはまらない)。"""
        lang = _UI_LANG.get("code", "en")
        row = _op_row(name)
        parts = [op_signature_detail(row)] if row else []
        if row and row.get("desc"):
            parts.append(str(row["desc"]))
        dim = "2d"
        if not help_langs_available(name, "2d", "op"):
            dims = sorted({d for d, n_ in _help_entries.values() if n_ == name and d != "2d"})
            dim = dims[0] if len(dims) == 1 else None       # 同じ名前が複数の族に在れば、どれの事か決められない
            if dim is not None and not help_langs_available(name, dim, "op"):
                dim = None
        if dim is not None:
            parts.append(studio_ask.plain_help(op_help_html(name, lang, meta=row, dim=dim)))
        return "\n\n".join(p_ for p_ in parts if p_ and p_.strip())

    def _ask_problem_row(item, errors_only=False):
        """Problems 欄の 1 行 → ``{"text", "line"}``。印(✕ ! ⚠)の無い行(「問題なし」・入力の確認)は None。"""
        if item is None:
            return None
        text = (item.text() or "").strip()
        structured = item.data(QtCore.Qt.UserRole + 10) is not None      # 「原因・場所・次の行動」の行(印が無い)
        if not text or not (structured or text.startswith(("✕",) if errors_only else ("✕", "!", "⚠"))):
            return None
        ln = item.data(QtCore.Qt.UserRole + 20)                          # Program の行(構文エラーの行だけが持つ)
        ln = int(ln) if isinstance(ln, int) and not isinstance(ln, bool) and ln > 0 else None
        full = code_edit.errors().get(ln) if ln else None                # 欄の行は 200 字で切ってある: 全文は Program 欄に
        if full:
            text = str(full)
        elif structured:
            text = _ask_failure_text(item.data(QtCore.Qt.UserRole + 10))
        else:
            text = text.lstrip("✕!⚠").strip()
        return {"text": text, "line": ln}

    def _ask_failure_text(info):
        """「原因・場所・次の行動」つきの失敗の文(UI の言語)。1 行目は、何をしようとして失敗したか。

        ★2026-11-30(公開前の独立レビュー M1): ファイルを開けなかった失敗も保存の失敗も、1 行目が「処理を実行できません
        でした」(段の実行の失敗の題)になり、AI が段の話として答えた。知らせた時の題(``_source_title``。「Could not
        open pipeline」など)を 1 行目にする。段の実行の失敗(題は元から正しい)は、そのまま。"""
        text = studio_errors.format_failure(info, _UI_LANG.get("code", "en"))
        what = str((info or {}).get("_source_title") or "").strip()
        if not what:
            return text
        head, sep, rest = text.partition("\n")
        place = info.get("place") or {}
        if info.get("class") == "generic" and place.get("stage") is None and not place.get("op"):
            return tr(what) + sep + rest                                 # 段の外の失敗: 「処理を…」は当たらない題
        return "%s: %s" % (tr(what), head) + sep + rest

    def _ask_current_error():
        """いまのエラー ``{"text", "line"}``(無ければ None)。**いちばん新しい物**(``_next_error_seq`` の順番で比べる):

        * Program 欄のエラーの 1 件目と行番号(構文エラー。Python のモードでは実行の失敗も同じ表に入る)。直せば消える。
        * いちばん新しく知らせた失敗(report_error・段の実行の失敗)。新しい実行を始めた・ファイルを開けた / 保存できた・
          入力を差し替えた、の後は数えない(_forget_reported_failure)。

        どちらも無ければ: 行の右側に出ている実行時エラー → 直近の Program の実行の失敗 → Problems 欄の最初の ✕ の行
        (どれも、いまの画面に出ている物)。

        ★2026-11-30(公開前の独立レビュー M1): 知らせた失敗の表(structured_errors。消えない)の先頭 = セッションで
        最初の失敗を返していて、直した後も「いまのエラー」として相談文に貼られていた。"""
        found = []
        errs = code_edit.errors()
        if errs:
            ln = min(errs)
            found.append((code_edit.errors_seq(), {"text": str(errs[ln]), "line": int(ln)}))
        info_ = state.get("ask_failure")
        if info_ is not None:
            ln = info_.get("_line")
            ln = ln if ln in code_edit.runtime_errors() else None       # 文面が変わった後は、行の対応が当てにならない
            found.append((info_.get("_seq", 0), {"text": _ask_failure_text(info_), "line": ln}))
        if found:
            return max(found, key=lambda pair: pair[0])[1]
        errs = code_edit.runtime_errors()
        if errs:
            ln = min(errs)
            return {"text": str(errs[ln]), "line": int(ln)}
        rerr = state.get("program_error")
        if rerr:
            return {"text": "stage %d (%s): %s" % (rerr[0] + 1, rerr[1], rerr[2]), "line": None}
        for k in range(problems_list.count()):
            if problems_list.item(k).data(QtCore.Qt.UserRole + 10) is not None:
                continue                                  # 知らせた失敗の行は、消えない記録: 「いま」には数えない(上の ask_failure が持つ)
            got = _ask_problem_row(problems_list.item(k), errors_only=True)
            if got:
                return got
        return None

    def _ask_program():
        """Program 欄の文面と書き方。空のパイプラインに出している説明のコメントは、文面に数えない。"""
        text = code_edit.toPlainText()
        _pm = getattr(win, "_pymode", None)
        python = _pm is not None and _pm.active
        if not python and _is_empty_program_text(text):
            text = ""
        return text, ("python" if python else "pipeline")

    def _ask_prepare(dlg):
        tag_dialog(dlg, "reference")
        persist_dialog_geometry(dlg, "ask", default_size=(660, 640))
        _apply_density(dlg)                              # 余白と間隔は最初から密度の表で(配色・言語を切り替えた後と同じ見た目)
        studio_theme.release_layout_item_wrappers()      # its filled layouts were put together in Python

    def open_ask(kind=None, op=None, error=None):
        """「AI に聞く」の窓を出す(本体を止めない窓。1 つを使い回す)。*kind* = general / op / error / program を渡すと、
        その文脈を選んだ状態で開く。開くだけでは、外へは何も出ない。"""
        import studio_ask_qt
        return studio_ask_qt.open_dialog(win, {
            "tr": tr, "lang": lambda: _UI_LANG.get("code", "en"),
            "selected_op": _ask_selected_op, "op_help": _ask_op_help,
            "current_error": _ask_current_error, "program": _ask_program,
            "service": lambda: str(_settings().value(studio_ask_qt.SERVICE_KEY, "") or ""),
            "set_service": lambda key: _write_settings({studio_ask_qt.SERVICE_KEY: key}, what="the AI service to ask"),
            "log": _log_soft_failure,
        }, kind, op=op, error=error, prepare=_ask_prepare)
    act_ask.triggered.connect(lambda _=False: open_ask())
    win._open_ask = open_ask

    # right-click context menus (dev-IDE density: act where you point) --------- #
    def _ctx_menu(widget, actions_fn, select_under_cursor=False):
        widget.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)

        def _show(pos):
            if select_under_cursor:
                # L11(2026-11-13): 右クリックした行を先に選ぶ(選ぶ前の一覧では何も出なかった)
                hit = widget.itemAt(pos)
                if hit is not None and widget.currentItem() is not hit:
                    widget.setCurrentItem(hit)
            items = actions_fn()
            if not items:
                return
            menu = QtWidgets.QMenu(widget)
            for label, cb in items:
                if label == "---":
                    menu.addSeparator()
                else:
                    menu.addAction(label).triggered.connect(cb)
            menu.exec(widget.mapToGlobal(pos))
        widget.customContextMenuRequested.connect(_show)
        return actions_fn                       # returned for tests / reuse

    def _op_ctx():
        cur = op_list.currentItem()
        if cur is None:
            return []
        sample = cur.data(QtCore.Qt.UserRole + 6)
        if sample:                                         # 検索の「見本」の行(M12)
            return [(tr("Open sample"), lambda: open_search_sample(sample))]
        name = cur.data(QtCore.Qt.UserRole)
        if not name:                                       # 群の見出しの行
            return []
        ok, why = op_insertable(name)
        items = []
        if ok:
            items += [(tr("Insert into pipeline"), lambda: add_op(cur)), (tr("Run once (preview)"), run_op_once)]
        elif why == "ledger":
            items.append((tr("Open in Run a ledger op"), lambda: win._open_ledger_runner(name, prefer_image=True)))
        items += [("---", None), (tr("Operator help…"), lambda: show_op_help(name)),
                  (tr("Ask an AI about this operator…"), lambda: open_ask("op", op=name))]
        return items

    def _stage_ctx():
        i = stage_list.currentRow()
        if not (0 <= i < len(model.stages)):
            return []
        return [("Run to here", lambda: step_to(i)),
                ("Run from here", lambda: win._program["run_from"](i + 1)),
                ("Continue (to breakpoint / end)", lambda: win._program["continue"]()),
                ("---", None),
                (tr("Bypass stage (on/off)"), toggle_bypass_ui),
                ("Remove stage", remove),
                ("Move up", lambda: move(-1)),
                ("Move down", lambda: move(1))]

    def inspect_variable_popup():
        # right-click "show me the contents" (user spec 2026-08-30): a self-contained
        # popup with the full inspection, percentiles and a value preview — no need to
        # hunt for the docked inspector panel.
        it = var_list.currentItem()
        if it is None:
            return
        try:
            val = model.result_upto(it.data(QtCore.Qt.UserRole))
        except Exception as e:
            report_error("inspect", e); return
        lines = [format_inspection(inspect_result(val))]
        if isinstance(val, np.ndarray) and val.ndim in (2, 3):
            plane = val if val.ndim == 2 else val[..., 0]
            fin = plane[np.isfinite(plane)]
            if fin.size:
                qs = np.percentile(fin, [1, 25, 50, 75, 99])
                lines.append("")
                lines.append("percentiles 1/25/50/75/99: "
                             + "  ".join("%.5g" % q for q in qs))
            with np.printoptions(precision=4, threshold=200, linewidth=96,
                                 suppress=True):
                lines.append("")
                lines.append("top-left 6×6 preview:")
                lines.append(str(plane[:6, :6]))
        dlgv = QtWidgets.QDialog(win)
        dlgv.setWindowTitle("Variable — %s" % it.text().strip().splitlines()[0])
        tag_dialog(dlgv, "reference"); dlgv.setModal(False)
        lay = QtWidgets.QVBoxLayout(dlgv)
        te = QtWidgets.QPlainTextEdit(); te.setReadOnly(True)
        te.setStyleSheet("font-family:Consolas,'Cascadia Mono',monospace;")
        te.setPlainText(chr(10).join(lines))
        lay.addWidget(te)
        dlgv.resize(480, 400); dlgv.show()
        win._last_var_popup = dlgv                    # test / scripting hook
        return dlgv

    def _var_ctx():
        if var_list.currentItem() is None:
            return []
        return [("Inspect in popup…", inspect_variable_popup),
                ("---", None),
                ("Display → current window", lambda: display_variable("current")),
                ("Display → new window", lambda: display_variable("new")),
                ("---", None),
                ("Inspect (panel)", show_variable_inspection)]

    def _problems_ctx():
        got = _ask_problem_row(problems_list.currentItem())
        if not got:
            return []
        return [(tr("Ask an AI about this error…"), lambda: open_ask("error", error=got))]

    win._ctx = {"operators": _ctx_menu(op_list, _op_ctx, select_under_cursor=True),
                "pipeline": _ctx_menu(stage_list, _stage_ctx),
                "variables": _ctx_menu(var_list, _var_ctx),
                "problems": _ctx_menu(problems_list, _problems_ctx, select_under_cursor=True)}
    win._variables["popup"] = inspect_variable_popup     # right-click "Inspect in popup…"

    act_palette.triggered.connect(show_palette)
    act_shortcuts.triggered.connect(show_shortcuts)

    def show_selected_op_help():
        """F1: 段の一覧に入力の焦点があれば選んでいる段の op、なければ一覧で選んでいる op、どちらも無ければショートカットの一覧。"""
        name = None
        i = selected_index()
        if stage_list.hasFocus() and 0 <= i < len(model.stages):
            name = model.stages[i][0]
        if not name:
            cur = op_list.currentItem()
            name = cur.data(QtCore.Qt.UserRole) if cur is not None else None
        if not name and 0 <= i < len(model.stages):
            name = model.stages[i][0]
        if name:
            show_op_help(name)
        else:
            show_shortcuts()
    act_selected_help.triggered.connect(show_selected_op_help)
    act_op_help.triggered.connect(
        lambda: show_op_help((op_list.currentItem().data(QtCore.Qt.UserRole))
                             if op_list.currentItem() else (op_names[0] if op_names else "")))
    act_samples.triggered.connect(show_samples)
    act_3d_examples.triggered.connect(show_3d_examples)
    act_3d_ops.triggered.connect(show_3d_ops)
    act_2d_examples.triggered.connect(show_2d_examples)
    act_pyedit.triggered.connect(lambda _=False: show_python_editor())
    b_browse_samples.clicked.connect(show_samples)       # sample gallery reachable from the panel
    win._samples = samples
    win._category_combo = cat
    win._browse_samples = b_browse_samples
    win._show_samples = show_samples
    act_about.triggered.connect(show_about)

    def open_3d():
        raw = state.get("raw")
        if not isinstance(raw, np.ndarray):
            flash("load an image first — 3-D surface needs a height/depth map")
            return
        g = raw if raw.ndim == 2 else imgio.ensure_gray(raw)
        surf = show_3d_surface(g, win)
        win._surf = surf
        if surf is None:                 # GL-less env (offscreen / Remote Desktop / no GPU)
            flash("3-D surface needs OpenGL — unavailable in this display session")
    b_3d.clicked.connect(open_3d); act_3d.triggered.connect(open_3d)

    # ---- interactive 3-D viewer (View ▸ 3D viewer, Ctrl+4, disp_* directives) --- #
    _POINT_FILE_FILTER = ("3-D data (*.ply *.splat *.pcd *.xyz *.txt *.pts *.asc *.obj *.stl "
                          "*.off *.npy *.npz *.glb *.gltf *.las *.laz *.xml *.urdf *.mjcf "
                          "*.nii *.nii.gz *.nrrd *.nhdr *.mha *.mhd *.tif *.tiff *.dcm)"
                          ";;All files (*)")
    _VOLUME_EXTS = (".nii", ".gz", ".nrrd", ".nhdr", ".mha", ".mhd",
                    ".tif", ".tiff", ".dcm")

    def _robot_mesh(path):
        """MJCF / URDF → 全 geom をワールド座標で 1 つのメッシュに(MuJoCo が姿勢を計算、関節は qpos = 0)。"""
        try:
            import mujoco
            import sim_source
            # ★パスで渡すと sim_source は拡張子 .xml の時だけファイルと読み、.urdf / .mjcf は**XML の文字列**と
            #   取り違えて「XML parse error」になった(2026-10-03 のテストで発見)。モデルはここでパスから作る。
            src = sim_source.MuJoCo(mujoco.MjModel.from_xml_path(str(path)))
        except ImportError as e:
            raise ImportError("MJCF / URDF の表示には mujoco が要る: pip install mujoco (%s)" % e) from None
        try:
            return src.scene_mesh()
        except ImportError as e:
            raise ImportError("MJCF / URDF の表示には open3d が要る: pip install open3d (%s)" % e) from None
        finally:
            try:
                src.close()
            except Exception:                                  # noqa: BLE001
                pass

    def show_robot_player(model_path, qpos):
        """モデル(MJCF / URDF)+ qpos 軌跡 (T, nq) を再生する窓: 3-D ビューア + コマのスライダ + 再生。

        各コマで mj_forward して全 geom を組み立て直す(OpenGL を使わない = 画面の無い所でも動く)。"""
        import mujoco
        import sim_source
        Q = np.asarray(qpos, np.float64)
        try:
            src = sim_source.MuJoCo(mujoco.MjModel.from_xml_path(str(model_path)))
        except Exception as e:
            report_error("Could not open robot model", "%s\n\n%s" % (model_path, e)); return None
        if Q.ndim != 2 or Q.shape[1] != src._m.nq:
            report_error("qpos does not fit the model", "%s: qpos %s, model nq = %d"
                         % (os.path.basename(str(model_path)), Q.shape, src._m.nq)); return None
        dlg = QtWidgets.QDialog(win); tag_dialog(dlg, "reference"); dlg.setModal(False)
        dlg.setWindowTitle("Robot player — %s (%d frames)" % (os.path.basename(str(model_path)), len(Q)))
        lay = QtWidgets.QVBoxLayout(dlg)
        v3 = Viewer3D(); lay.addWidget(v3, 1)
        row = QtWidgets.QHBoxLayout()
        b_play = QtWidgets.QPushButton("Play"); sl = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        sl.setRange(0, len(Q) - 1); lbl = QtWidgets.QLabel("frame 0 / %d" % (len(Q) - 1))
        row.addWidget(b_play); row.addWidget(sl, 1); row.addWidget(lbl); lay.addLayout(row)
        timer = QtCore.QTimer(dlg); timer.setInterval(33)

        def show_frame(k):
            V, F = src.scene_mesh(Q[int(k)])
            v3.set_mesh(V, F)
            lbl.setText("frame %d / %d" % (int(k), len(Q) - 1))
            dlg._last_V = V
        sl.valueChanged.connect(show_frame)

        def tick():
            sl.setValue((sl.value() + 1) % len(Q))

        def toggle():
            if timer.isActive():
                timer.stop(); b_play.setText("Play")
            else:
                timer.start(); b_play.setText("Pause")
        timer.timeout.connect(tick); b_play.clicked.connect(lambda _=False: toggle())
        dlg.finished.connect(lambda _r: (timer.stop(), src.close()))
        show_frame(0)
        dlg._show_frame = show_frame; dlg._slider = sl; dlg._viewer = v3
        win._localize(dlg); dlg.resize(760, 620); dlg.show()
        win._last_robot_player = dlg
        return dlg
    win._show_robot_player = show_robot_player

    def _load_3d_file(path):
        """Load a 3-D file -> ``('mesh', V, F, None)`` or ``('points', P, None, C)``.
        A mesh format with real faces opens as a mesh; a **volume** format
        (DICOM/NIfTI/NRRD/MetaImage/TIFF stack via volio) opens as its
        Otsu-threshold boundary shell — physical-unit points ready for the
        walkthrough (a museum-piece view of a CT straight from the file
        dialog). Anything else (or a mesh read failure) falls back to its
        points. Raises on an unreadable file."""
        import mesh as meshmod
        ext = os.path.splitext(str(path))[1].lower()
        # ★2026-10-03: 3DGS の学習結果(.ply に f_dc/opacity、または .splat)は、以前は普通の点群として
        #   **色無し**で開いていた。ガウスの中心を 0 次の球面調和の色で出す(不透明度 5% 未満は落とす)。
        #   楕円体の描画ではなく中心の点 —— 形を見る用(splat の見た目そのものは gs_render)。
        # ★2026-10-03(ユーザー「Physical AI で使われるデータ形式も読んで表示」): glTF / LAS・LAZ / MJCF・URDF。
        #   読み手は既存(meshio_opt / sim_source)で、依存は任意(無ければ pip の名前つきで断る)。
        if ext in (".glb", ".gltf"):
            import meshio_opt
            V, F = meshio_opt.read_gltf_merged(str(path))[:2]
            V, F = validate_mesh_faces(V, F)
            return "mesh", V, F, None
        if ext in (".las", ".laz"):
            import meshio_opt
            P, attrs = meshio_opt.read_las(str(path))
            C = attrs.get("rgb") if isinstance(attrs, dict) else None          # (N, 3) [0, 1](読み手が 8/16 bit を判定)
            return "points", P, None, C
        if ext == ".bvh":
            import motionio
            b = motionio.read_bvh(str(path))
            T, J = b["positions"].shape[:2]
            P = b["positions"].reshape(-1, 3)
            tt = np.repeat(np.linspace(0.0, 1.0, T), J)
            C = np.column_stack([tt, 0.35 + 0.0 * tt, 1.0 - tt])           # 時間の色: 青 → 赤
            flash("BVH %s: %d joints × %d frames (%.1f s) — joint paths coloured by time (blue → red)"
                  % (os.path.basename(str(path)), J, T, T * b["frame_time"]))
            return "points", P, None, C
        if ext == ".swc":
            import treemorph
            tr = treemorph.tree_from_swc(str(path))
            pal = np.array([[0.6, 0.6, 0.6], [0.95, 0.85, 0.2], [0.3, 0.6, 1.0], [0.95, 0.35, 0.3],
                            [0.9, 0.4, 0.9], [0.4, 0.9, 0.5]])
            C = pal[np.clip(np.asarray(tr["type"], int), 0, len(pal) - 1)]
            flash("SWC %s: %d nodes (soma yellow, axon blue, dendrites red/purple)"
                  % (os.path.basename(str(path)), len(tr["xyz"])))
            return "points", np.asarray(tr["xyz"], np.float64), None, C
        if ext in (".xml", ".urdf", ".mjcf"):
            kind = _robot_xml_kind(path) or ("urdf" if ext == ".urdf" else "mjcf")
            V, F = _robot_mesh(path)
            flash("%s %s: %s vertices, %s triangles (joints at qpos = 0)"
                  % (kind.upper(), os.path.basename(str(path)), f"{len(V):,}", f"{len(F):,}"))
            return "mesh", V, F, None
        import gsplatnp                           # lazy: 3DGS を開く時だけ
        if ext == ".splat" or (ext == ".ply" and gsplatnp._gs_is_splat_ply(path)):
            gs = gsplatnp.gs_read_file(path, min_opacity=0.05)
            flash("3DGS %s: %s gaussians (%s shown, opacity ≥ 0.05) — centres coloured by SH DC"
                  % (gs["format"], f"{gs['n_total']:,}", f"{len(gs['xyz']):,}"))
            return "points", gs["xyz"], None, gs["rgb"]
        if ext in _VOLUME_EXTS:
            import volio                          # lazy: SimpleITK etc. optional
            vol, meta = volio.read_volume(str(path))
            P, C, info = volume_to_shell_points(vol, spacing=meta.spacing_mm)
            flash("volume %s -> shell %s pts (thr %.4g%s)"
                  % ("x".join(str(s) for s in info["shape"]), f"{info['n_points']:,}",
                     info["threshold"],
                     ", 1/%d 間引き" % info["downsampled_by"]
                     if info["downsampled_by"] > 1 else ""))
            return "points", P, None, C
        if ext == ".npy":                          # a saved 3-D array is a volume
            arr = np.load(str(path), allow_pickle=False)
            if arr.ndim == 3:                      # point files are (N, 3) = 2-D
                P, C, _info = volume_to_shell_points(arr)
                return "points", P, None, C
        if ext in (".obj", ".off", ".stl", ".ply"):
            try:
                V, F = meshmod.read_mesh(path)[:2]
                if np.asarray(F).size:
                    V, F = validate_mesh_faces(V, F)   # corrupt faces -> points fallback
                    return "mesh", V, F, None
            except Exception:
                pass                              # no faces / points-only file -> cloud
        P, C = meshmod.read_points(path, with_colors=True)
        return "points", P, None, C

    def open_viewer3d_window(data=None, title=None):
        """Open a Viewer3D on the graphics-window system (same numbering / cap /
        dev_set_window as every 2-D window). *data* = ('mesh', V, F, None) or
        ('points', P, None, colors); None shows the synthetic demo cloud."""
        v3 = Viewer3D()
        if data is None:
            P, _k = demo_cluster_cloud()
            v3.set_points(P)
            title = title or "3D viewer (demo cloud)"
        elif data[0] == "mesh":
            v3.set_mesh(data[1], data[2])
        else:
            v3.set_points(data[1], colors=data[3])
        sub = new_graphics_window(title=title or "3D viewer", widget=v3)
        if sub is None:                           # window cap — new_graphics_window flashed
            v3.deleteLater()
            return None
        sub._fs_viewer3d = v3
        sub.resize(560, 480)
        return sub

    def open_viewer3d(path=None):
        """View ▸ 3D viewer (Ctrl+4): pick a point-cloud/mesh file; Cancel opens
        the synthetic demo cloud so the viewer is explorable immediately."""
        if path is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                win, "Open 3-D data (Cancel = demo cloud)", "", _POINT_FILE_FILTER)
        if not path:
            return open_viewer3d_window(None)
        try:
            data = _load_3d_file(path)
        except Exception as e:
            report_error("3D viewer", e)
            return None
        sub = open_viewer3d_window(data, title="3D viewer — %s" % os.path.basename(str(path)))
        if sub is not None:
            flash("3D viewer: %s (%s, %d pts)" % (os.path.basename(str(path)),
                                                  data[0], data[1].shape[0]))
        return sub

    act_viewer3d.triggered.connect(lambda _=False: open_viewer3d())
    menu_view.addAction(act_viewer3d)
    win._open_viewer3d = open_viewer3d
    win._open_viewer3d_window = open_viewer3d_window

    # ---- Feature inspection (Tools ▸ Feature inspection, Ctrl+F5) --------------- #
    def show_feature_inspection():
        """HDevelop 'Feature Inspection' workalike, 2-D + 3-D in one dialog.

        2-D tab: the current pipeline result is labeled (a binary result keeps its
        own components; a gray result is auto-segmented with Otsu — stated in the
        info line), features are chosen from a checklist, and the table and image
        highlight each other both ways (row select -> region highlighted, image
        click -> row selected). 3-D tab: load a cloud (or the demo), cluster with
        pcseg.euclidean_clusters, get per-cluster features and an embedded
        interactive Viewer3D where the selected row's cluster is highlighted.
        Non-modal; all math is in the headless region_/cluster_ helpers."""
        old = getattr(win, "_feat_dlg", None)
        if old is not None:
            # destroy (not just hide) the previous dialog: its closures hold the
            # feat dict (base image, clouds, tables — can be hundreds of MB), so
            # every Ctrl+F5 reopen must release the old one instead of stacking.
            try:
                old.close()
                old.deleteLater()
            except Exception:
                pass
            win._feat_dlg = None
        dlg = QtWidgets.QDialog(win)
        # closing the dialog (X / dlg.close()) deletes it — same leak-avoidance:
        # a closed inspection must not keep its feature data alive invisibly.
        dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

        def _feat_dlg_destroyed(*_a, _d=dlg):
            if getattr(win, "_feat_dlg", None) is _d:
                win._feat_dlg = None
        dlg.destroyed.connect(_feat_dlg_destroyed)
        dlg.setWindowTitle("Feature inspection")
        tag_dialog(dlg, "viewer"); dlg.setModal(False)
        outer = QtWidgets.QVBoxLayout(dlg)
        tabs = QtWidgets.QTabWidget(); outer.addWidget(tabs)
        feat = {"objs": [], "headers": [], "rows": [], "base": None,
                "P": None, "colors": None, "clusters": [],
                "headers3": [], "rows3": []}

        # ------------------------- 2-D regions tab --------------------------- #
        w2 = QtWidgets.QWidget(); h2 = QtWidgets.QHBoxLayout(w2)
        left2 = QtWidgets.QVBoxLayout()
        info2 = QtWidgets.QLabel(); info2.setProperty("muted", True); info2.setWordWrap(True)
        checks = QtWidgets.QListWidget(); checks.setMaximumWidth(190)
        default_on = {"area", "row", "col", "width", "height", "circularity", "mean_gray"}
        for name in REGION_FEATURES:
            it = QtWidgets.QListWidgetItem(name)
            it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
            it.setCheckState(QtCore.Qt.Checked if name in default_on else QtCore.Qt.Unchecked)
            checks.addItem(it)
        table = QtWidgets.QTableWidget(); table.setSortingEnabled(True)
        table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        iv = ImageView()
        b_csv2 = QtWidgets.QPushButton("Copy as CSV")
        b_refresh = QtWidgets.QPushButton("Refresh from result")
        row2 = QtWidgets.QHBoxLayout()
        row2.addWidget(b_refresh); row2.addStretch(1); row2.addWidget(b_csv2)
        left2.addWidget(info2)
        mid2 = QtWidgets.QHBoxLayout()
        mid2.addWidget(checks); mid2.addWidget(table, 1)
        left2.addLayout(mid2, 1); left2.addLayout(row2)
        h2.addLayout(left2, 3); h2.addWidget(iv, 2)
        tabs.addTab(w2, "2-D regions")

        def _checked_names():
            return [checks.item(i).text() for i in range(checks.count())
                    if checks.item(i).checkState() == QtCore.Qt.Checked]

        def _selected_obj_index():
            r = table.currentRow()
            if r < 0:
                return None
            it = table.item(r, 0)
            return None if it is None else it.data(QtCore.Qt.UserRole)

        def _render_2d(selected=None):
            base = feat["base"]
            if base is None:
                iv.set_message("no 2-D result to inspect\n\nrun a pipeline, then Refresh")
                return
            rgb = region_highlight_rgb(base, feat["objs"], selected)
            qi = _to_qimage(rgb, QtGui)
            if qi is not None:
                pm = QtGui.QPixmap.fromImage(qi)
                if not iv.set_pixmap_keep_view(pm):
                    iv.fit()
            iv.set_data(rgb)

        def _fill_table():
            names = _checked_names()
            base = feat["base"]
            gray = base if (isinstance(base, np.ndarray) and base.ndim == 2) else None
            headers, rows = region_feature_table(feat["objs"], names, image=gray)
            feat["headers"], feat["rows"] = headers, rows
            table.setSortingEnabled(False)
            table.clear()
            table.setColumnCount(len(headers)); table.setRowCount(len(rows))
            table.setHorizontalHeaderLabels(headers)
            for r, row in enumerate(rows):
                for c, v in enumerate(row):
                    it = QtWidgets.QTableWidgetItem()
                    it.setData(QtCore.Qt.EditRole, int(v) if c == 0 else float(v))
                    if c == 0:
                        it.setData(QtCore.Qt.UserRole, r)      # objs index rides the label cell
                    table.setItem(r, c, it)
            table.setSortingEnabled(True)
            table.resizeColumnsToContents()

        MAX_REGIONS = REGION_TABLE_MAX           # table/HUD runaway guard (freeze prevention)

        def _refresh_2d():
            raw = state.get("raw")
            if isinstance(raw, np.ndarray) and raw.ndim == 2:
                try:
                    # speckle guard: scale the minimum region area with the image
                    # (~20 ppm, floor 1 px) so a noisy segmentation cannot flood
                    # the table with thousands of 1-px regions and freeze the UI
                    min_area = _region_table_min_area(raw.size)
                    objs, seg = region_feature_objects(raw, min_area=min_area)
                except Exception as e:
                    objs, seg = [], "error: %s" % truncate(e, 60)
                total = len(objs)
                if total > MAX_REGIONS:          # objects come largest-first
                    objs = objs[:MAX_REGIONS]
                feat["objs"] = objs
                img = model.image
                feat["base"] = (img if isinstance(img, np.ndarray) and img.ndim == 2
                                and img.shape == raw.shape else raw)
                note = ("" if total <= MAX_REGIONS
                        else "  ·  showing the largest %d of %d regions"
                             % (MAX_REGIONS, total))
                info2.setText("%d region(s) from the current result (%s)%s  ·  "
                              "click a row to highlight its region; click the image "
                              "to select its row"
                              % (len(objs), "binary labeling" if seg == "labels"
                                 else "gray input, auto-Otsu" if seg == "otsu" else seg,
                                 note))
            else:
                feat["objs"], feat["base"] = [], None
                info2.setText("no 2-D result — load an image / run a pipeline, then Refresh")
            _fill_table()
            _render_2d(None)

        def _on_row_selected():
            _render_2d(_selected_obj_index())

        def _on_image_click(x, y):
            idx = region_label_at(feat["objs"], y, x)
            if idx is None:
                table.clearSelection()
                _render_2d(None)
                return
            for r in range(table.rowCount()):
                it = table.item(r, 0)
                if it is not None and it.data(QtCore.Qt.UserRole) == idx:
                    table.selectRow(r); table.scrollToItem(it)
                    break

        def _copy_csv2():
            QtWidgets.QApplication.clipboard().setText(
                feature_table_csv(feat["headers"], feat["rows"]))
            flash("feature table copied as CSV (%d rows)" % len(feat["rows"]))

        table.itemSelectionChanged.connect(_on_row_selected)
        iv.click_cb = _on_image_click
        checks.itemChanged.connect(lambda _it: (_fill_table(), _render_2d(_selected_obj_index())))
        b_refresh.clicked.connect(lambda _=False: _refresh_2d())
        b_csv2.clicked.connect(lambda _=False: _copy_csv2())

        # ------------------------- 3-D clusters tab -------------------------- #
        w3 = QtWidgets.QWidget(); v3l = QtWidgets.QVBoxLayout(w3)
        bar3 = QtWidgets.QHBoxLayout()
        b_load3 = QtWidgets.QPushButton("Load point cloud…")
        b_demo3 = QtWidgets.QPushButton("Demo clusters")
        tol_spin = QtWidgets.QDoubleSpinBox(); tol_spin.setDecimals(4)
        tol_spin.setRange(0.0001, 10000.0); tol_spin.setValue(0.05)
        tol_spin.setPrefix("tol "); tol_spin.setToolTip(
            "Euclidean cluster tolerance (pcseg.euclidean_clusters); auto-suggested "
            "from the cloud's nearest-neighbour spacing on load")
        min_spin = QtWidgets.QSpinBox(); min_spin.setRange(1, 1000000); min_spin.setValue(10)
        min_spin.setPrefix("min "); min_spin.setToolTip("Minimum cluster size (points)")
        b_clu = QtWidgets.QPushButton("Cluster"); b_clu.setProperty("accent", True)
        b_csv3 = QtWidgets.QPushButton("Copy as CSV")
        for wdg in (b_load3, b_demo3, tol_spin, min_spin, b_clu):
            bar3.addWidget(wdg)
        bar3.addStretch(1); bar3.addWidget(b_csv3)
        info3 = QtWidgets.QLabel("load a cloud (or Demo clusters) — Studio's 3-D examples run "
                                 "as subprocesses, so this tab works from files / demo data")
        info3.setProperty("muted", True); info3.setWordWrap(True)
        split3 = QtWidgets.QHBoxLayout()
        table3 = QtWidgets.QTableWidget(); table3.setSortingEnabled(True)
        table3.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        table3.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        table3.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        v3 = Viewer3D()
        split3.addWidget(table3, 3); split3.addWidget(v3, 2)
        v3l.addLayout(bar3); v3l.addWidget(info3); v3l.addLayout(split3, 1)
        tabs.addTab(w3, "3-D clusters")

        def _recluster():
            P = feat["P"]
            if P is None:
                info3.setText("no cloud loaded — Load point cloud… or Demo clusters")
                return
            import pcseg
            try:
                clusters = pcseg.euclidean_clusters(P, tol=float(tol_spin.value()),
                                                    min_size=int(min_spin.value()))
            except Exception as e:
                report_error("clustering", e); return
            feat["clusters"] = clusters
            headers, rows = cluster_feature_table(P, clusters)
            feat["headers3"], feat["rows3"] = headers, rows
            table3.setSortingEnabled(False)
            table3.clear()
            table3.setColumnCount(len(headers)); table3.setRowCount(len(rows))
            table3.setHorizontalHeaderLabels(headers)
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    it = QtWidgets.QTableWidgetItem()
                    it.setData(QtCore.Qt.EditRole, int(val) if c == 0 else float(val))
                    if c == 0:
                        it.setData(QtCore.Qt.UserRole, r)
                    table3.setItem(r, c, it)
            table3.setSortingEnabled(True)
            table3.resizeColumnsToContents()
            v3.set_points(P, colors=feat["colors"])
            v3.set_clusters(clusters)
            info3.setText("%d cluster(s) of %d points (tol %.4g, min %d) — select a row "
                          "to highlight its cluster in the viewer"
                          % (len(clusters), P.shape[0], tol_spin.value(), min_spin.value()))

        def _set_cloud(P, colors=None, label=""):
            feat["P"] = np.asarray(P, np.float64).reshape(-1, 3)
            feat["colors"] = colors
            try:
                tol_spin.setValue(float(suggest_cluster_tol(feat["P"])))
            except Exception:
                pass
            info3.setText("%s: %d points — press Cluster" % (label or "cloud", feat["P"].shape[0]))
            v3.set_points(feat["P"], colors=colors)
            _recluster()

        def _load_cloud():
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                dlg, "Open point cloud", "", _POINT_FILE_FILTER)
            if not path:
                return
            try:
                kind, A, F_, C = _load_3d_file(path)
            except Exception as e:
                report_error("point cloud", e); return
            _set_cloud(A, colors=C, label=os.path.basename(path))

        def _on_row3_selected():
            r = table3.currentRow()
            it = table3.item(r, 0) if r >= 0 else None
            v3.set_selected_cluster(None if it is None else it.data(QtCore.Qt.UserRole))

        def _copy_csv3():
            QtWidgets.QApplication.clipboard().setText(
                feature_table_csv(feat["headers3"], feat["rows3"]))
            flash("cluster table copied as CSV (%d rows)" % len(feat["rows3"]))

        b_load3.clicked.connect(lambda _=False: _load_cloud())
        b_demo3.clicked.connect(lambda _=False: _set_cloud(demo_cluster_cloud()[0],
                                                           label="demo clusters"))
        b_clu.clicked.connect(lambda _=False: _recluster())
        table3.itemSelectionChanged.connect(_on_row3_selected)
        b_csv3.clicked.connect(lambda _=False: _copy_csv3())

        dlg._feat = {"tabs": tabs, "table": table, "checks": checks, "view": iv,
                     "refresh": _refresh_2d, "click": _on_image_click,
                     "copy_csv": _copy_csv2, "state": feat,
                     "table3": table3, "viewer3": v3, "set_cloud": _set_cloud,
                     "recluster": _recluster, "copy_csv3": _copy_csv3,
                     "tol": tol_spin, "min_size": min_spin}
        _refresh_2d()
        win._feat_dlg = dlg
        win._localize(dlg)
        persist_dialog_geometry(dlg, "featinspect", (1020, 620))
        dlg.show()
        return dlg

    act_featins.triggered.connect(lambda _=False: show_feature_inspection())
    win._feature_inspection = {"open": show_feature_inspection,
                               "dialog": lambda: getattr(win, "_feat_dlg", None)}

    # View ▸ Display mode — colour-map the result, mirrored with the Display combo
    # (was previously reachable only from the right panel). Menu <-> combo stay in sync.
    disp_menu = _menu(menu_view, "Display mode", "display_mode")
    _disp_group = QtGui.QActionGroup(win); _disp_group.setExclusive(True)
    win._display_actions = {}

    def _set_display_mode(mode):
        i = display.findText(mode)
        if i >= 0:
            display.setCurrentIndex(i)             # fires currentIndexChanged -> show_result

    for _mode in [display.itemText(i) for i in range(display.count())]:
        _a = QtGui.QAction(_mode, win); _a.setCheckable(True); _disp_group.addAction(_a)
        disp_menu.addAction(_a); win._display_actions[_mode] = _a
        _a.triggered.connect(lambda _=False, mo=_mode: _set_display_mode(mo))

    def _sync_display_menu(text=None):
        a = win._display_actions.get(text if text is not None else display.currentText())
        a and a.setChecked(True)
    display.currentTextChanged.connect(_sync_display_menu)
    _sync_display_menu()
    menu_view.addSeparator(); menu_view.addAction(act_3d)
    win._display_menu = disp_menu
    win._set_display_mode = _set_display_mode

    # View ▸ Display updates — HDevelop dev_update_{window,var,pc,time}: gate whether the
    # graphics window / variable window / execution cursor / per-line timings auto-update
    # while editing or running. Turn all off to make many edits (or a heavy run) without
    # the display cost, then back on to refresh to the current state (HDevelop updates when
    # execution stops). This is HDevelop's op-level answer to display cost; see
    # docs/HDEVELOP_DEV_OPS.md. The same flags back the script ops dev_update_* / dev_update_off|on.
    menu_view.addSeparator()
    upd_menu = _menu(menu_view, "Display updates", "display_updates")
    win._dev_update_actions = {}
    _UPD_LABELS = {"window": "Graphics window", "var": "Variable window",
                   "pc": "Program counter", "time": "Operator timings"}

    def _sync_dev_update_actions():
        for k in ("window", "var", "pc", "time"):
            a = win._dev_update_actions.get(k)
            if a is not None:
                a.blockSignals(True); a.setChecked(state["dev_update"][k]); a.blockSignals(False)
        tb_a = win._dev_update_actions.get("_toolbar")
        all_on = all(state["dev_update"].values())
        if tb_a is not None:
            tb_a.blockSignals(True); tb_a.setChecked(all_on); tb_a.blockSignals(False)
        lbl = getattr(win, "_update_label", None)
        if lbl is not None:                       # surface a frozen display, never silently
            off = [k for k, v in state["dev_update"].items() if not v]
            lbl.setText("" if all_on else "updates off: " + ",".join(off))

    def set_dev_update(kind, on):
        """dev_update_{window,var,pc,time} / dev_update_off|on: set a display-update flag
        (or ``"all"``); when re-enabled, refresh so the current state becomes visible."""
        on = bool(on)
        keys = list(state["dev_update"]) if kind == "all" else [kind]
        for k in keys:
            if k in state["dev_update"]:
                state["dev_update"][k] = on
        _sync_dev_update_actions()
        if on:                                    # HDevelop refreshes when updates resume
            if "window" in keys:
                show_result()
            if "var" in keys:
                refresh_variables()
        return on
    win._set_dev_update = set_dev_update

    for _k in ("window", "var", "pc", "time"):
        _a = QtGui.QAction(_UPD_LABELS[_k], win); _a.setCheckable(True); _a.setChecked(True)
        _a.triggered.connect(lambda on, k=_k: set_dev_update(k, on))
        upd_menu.addAction(_a); win._dev_update_actions[_k] = _a
    upd_menu.addSeparator()
    _a_off = QtGui.QAction("All off  (dev_update_off)", win)
    _a_off.triggered.connect(lambda: set_dev_update("all", False))
    _a_on = QtGui.QAction("All on  (dev_update_on)", win)
    _a_on.triggered.connect(lambda: set_dev_update("all", True))
    upd_menu.addAction(_a_off); upd_menu.addAction(_a_on)
    # Toolbar quick-toggle: on = everything auto-updates, off = display frozen for speed.
    act_upd = QtGui.QAction("Auto-update", win); act_upd.setCheckable(True); act_upd.setChecked(True)
    act_upd.setToolTip("Auto-update the display (HDevelop dev_update). Uncheck to edit / run "
                       "without the display cost, then check to refresh.")
    act_upd.triggered.connect(lambda on: set_dev_update("all", on))
    tb.addAction(studio_panels.glyph_action(win, act_upd, "auto_update")); win._dev_update_actions["_toolbar"] = act_upd

    def _set_part(r1, c1, r2, c2):
        """dev_set_part: set the displayed image part of the CURRENT graphics window."""
        _current_view().set_part(r1, c1, r2, c2)
    win._set_part = _set_part

    def set_draw_style(mode=None, color=None, line_width=None):
        """dev_set_draw / dev_set_color / dev_set_line_width: how a region result is
        drawn over the source in the 'region overlay' display mode. Re-renders so the
        change is visible."""
        if mode in ("fill", "margin"):
            state["draw"]["mode"] = mode
        if color is not None:
            state["draw"]["color"] = color
        if line_width is not None:
            state["draw"]["line_width"] = max(1, int(line_width))
        for m, a in getattr(win, "_draw_mode_actions", {}).items():   # reflect in View > Region style
            a.setChecked(state["draw"]["mode"] == m)
        for cn, a in getattr(win, "_draw_color_actions", {}).items():
            a.setChecked(state["draw"]["color"] == _HALCON_COLORS[cn])
        show_result()
    win._set_draw_style = set_draw_style

    # View ▸ Region style — HDevelop dev_set_draw / dev_set_color for the region overlay
    menu_view.addSeparator()
    style_menu = _menu(menu_view, "Region style", "region_style")
    _draw_group = QtGui.QActionGroup(win); _draw_group.setExclusive(True)
    win._draw_mode_actions = {}
    for _m, _lbl in (("fill", "Fill"), ("margin", "Margin (outline)")):
        _a = QtGui.QAction(_lbl, win); _a.setCheckable(True); _a.setChecked(_m == "fill")
        _draw_group.addAction(_a); style_menu.addAction(_a); win._draw_mode_actions[_m] = _a
        _a.triggered.connect(lambda _=False, m=_m: set_draw_style(mode=m))
    color_menu = _menu(style_menu, "Color", "region_color")
    _color_group = QtGui.QActionGroup(win); _color_group.setExclusive(True)
    win._draw_color_actions = {}
    for _cn in ("orange", "red", "green", "blue", "yellow", "cyan", "magenta", "white"):
        _a = QtGui.QAction(_cn.capitalize(), win); _a.setCheckable(True); _a.setChecked(_cn == "orange")
        _color_group.addAction(_a); color_menu.addAction(_a); win._draw_color_actions[_cn] = _a
        _a.triggered.connect(lambda _=False, cn=_cn: set_draw_style(color=_HALCON_COLORS[cn]))
    win._region_style_menu = style_menu

    def apply_dev_directives(text, reclaim_stale=False):
        """Apply a program's dev_* display directives (source order): dev_update_* /
        dev_update_off|on set the display-update flags; dev_set_part zooms the current
        view; dev_set_lut/dev_clear_window drive the current window. Studio's runner
        batches stage evaluation, so these set the SESSION display state (the last
        value of each wins) rather than executing inline per line. Honest limit:
        unlike the pipeline stages (which honour if/for), dev_* directives are applied
        UNCONDITIONALLY — a dev_* inside a not-taken branch still fires. Put them at
        top level. The frozen-display state is surfaced by the status-bar indicator.
        Window management: dev_open_window (row, col, w, h) opens/places a graphics
        window and makes it current; dev_set_window (handle) selects one by handle;
        dev_set_window_extents (row, col, w, h) moves/resizes the current window
        (-1 keeps a value); dev_close_window closes the current one (the resident
        primary window is close-protected). Windows opened by the program are keyed
        to their source-order slot, so RE-Applying the same program repositions the
        SAME windows instead of multiplying them. See docs/HDEVELOP_DEV_OPS.md.

        disp_* directives (HALCON Graphics chapter): disp_image (n) / disp_region (n)
        draw stage n's output (1-based; omitted = final result) into the CURRENT
        graphics window — a 3-D current window redirects to the primary view.
        disp_points3d ('file') / disp_mesh3d ('file') / disp_object_model_3d ('file')
        open the interactive 3-D viewer on the graphics-window system, slot-keyed
        like dev_open_window so a re-Apply reuses the same windows. Every disp_*
        is recorded in state['disp_log'] (headless-testable; a load failure is
        logged + flashed, never raised)."""
        open_slot = 0
        d3_slot = 0

        def _log_disp(name, args, ok, **extra):
            rec = {"op": name, "args": list(args), "ok": bool(ok)}
            rec.update(extra)
            state.setdefault("disp_log", []).append(rec)

        def _disp_2d(name, args):
            try:
                # docstring contract: 1-based stage number; omitted OR 0 (or any
                # non-positive value) = the FINAL result. int(args[0]) - 1 alone
                # would turn 0 into -1 = the raw input image, breaking the contract.
                n = int(args[0]) if args and isinstance(args[0], float) else 0
                idx = (n - 1) if n >= 1 else len(model.stages) - 1
                val = model.result_upto(idx)
            except Exception as e:
                _log_disp(name, args, False, error=truncate(e, 80))
                flash("%s: %s" % (name, truncate(e, 80)))
                return
            if name == "disp_region":
                shown = apply_display(val, "region overlay", base=model.image,
                                      draw=state["draw"])
            else:
                shown = apply_display(val, display.currentText(), base=model.image,
                                      draw=state["draw"])
            ok = False
            if isinstance(shown, np.ndarray) and shown.ndim in (2, 3):
                qi = _to_qimage(shown, QtGui)
                if qi is not None:
                    gv = _current_view()
                    gv.set_pixmap(QtGui.QPixmap.fromImage(qi)); gv.fit()
                    gv.set_data(val if isinstance(val, np.ndarray) else shown)
                    ok = True
            _log_disp(name, args, ok, stage=idx + 1)

        def _disp_3d(name, args, slot):
            path = str(args[0]) if args else ""
            sub = next((s for s in win._graphics_windows
                        if s in mdi.subWindowList()
                        and getattr(s, "_fs_disp3d_slot", None) == slot), None)
            try:
                if not path:
                    raise ValueError("%s needs a file path argument" % name)
                pipe_path = state.get("pipe_path")
                if pipe_path:
                    # 字句の検査は dirname の前に、パイプラインのパスそのものへ(Linux の dirname は
                    # ``\\server\share\pipe.json`` を "" にし、UNC の形を落とす)。
                    folder = os.path.dirname(str(pipe_path)) or os.curdir
                    base_problem = _folder_problem(str(pipe_path)) or _folder_problem(folder)
                    if base_problem:
                        raise ValueError("3-D file was not read because %s" % base_problem)
                    path_problem = _plain_relative_path_problem(path)
                    if path_problem:
                        raise ValueError(path_problem)
                    candidate, stopped = _walk_inside(folder, path)
                    if stopped:
                        raise ValueError("3-D file was not read: %s" % stopped)
                    path = candidate
                else:
                    path_problem = _folder_problem(path)
                    if path_problem:
                        raise ValueError("network/device paths are refused")
                if not pipe_path and not os.path.isabs(path):
                    # ファイルを開いていない手入力では従来どおり cwd、次に Studio の隣を探す。
                    # With no pipeline file, preserve the cwd -> studio.py-directory lookup.
                    cwd = os.getcwd()
                    cwd_problem = _folder_problem(cwd)
                    if cwd_problem:
                        raise ValueError("3-D file was not read because the current folder is on a network/device path")
                    cand = os.path.abspath(os.path.join(cwd, path))
                    if not os.path.exists(cand):
                        alt = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
                        if os.path.exists(alt):
                            cand = alt
                    path = cand
                if name == "disp_mesh3d":
                    import mesh as meshmod
                    V, F = validate_mesh_faces(*meshmod.read_mesh(path)[:2])
                    data = ("mesh", V, F, None)
                elif name == "disp_points3d":
                    import mesh as meshmod
                    P, C = meshmod.read_points(path, with_colors=True)
                    data = ("points", P, None, C)
                else:                              # disp_object_model_3d: dispatch on file
                    data = _load_3d_file(path)
                # showing is inside the try too: a mesh that passed loading but
                # still breaks the viewer (degenerate arrays etc.) must fail
                # soft (log+flash), never crash the whole directive pass.
                if sub is not None:                # re-Apply: reuse the slot's window
                    v3 = getattr(sub, "_fs_viewer3d", None)
                    if v3 is not None:
                        (v3.set_mesh(data[1], data[2]) if data[0] == "mesh"
                         else v3.set_points(data[1], colors=data[3]))
                    win._current_gfx = sub
                    _update_current_indicator()
                else:
                    sub = open_viewer3d_window(
                        data, title="3D viewer (program %d)" % slot)
                    if sub is None:                # window cap — already flashed
                        _log_disp(name, args, False, error="graphics window limit")
                        return
                    sub._fs_disp3d_slot = slot
            except Exception as e:
                _log_disp(name, args, False, error=truncate(e, 100))
                flash("%s: %s" % (name, truncate(e, 100)))
                return
            _log_disp(name, args, True, kind=data[0],
                      n_points=int(np.asarray(data[1]).shape[0]))

        for name, args in extract_dev_directives(text):
            if name == "dev_update_off":
                set_dev_update("all", False)
            elif name == "dev_update_on":
                set_dev_update("all", True)
            elif name in ("dev_update_window", "dev_update_var",
                          "dev_update_pc", "dev_update_time"):
                on = not (args and str(args[0]).lower() in ("off", "0", "0.0", "false"))
                set_dev_update(name[len("dev_update_"):], on)
            elif name == "dev_set_part" and len(args) >= 4:
                try:
                    _set_part(int(args[0]), int(args[1]), int(args[2]), int(args[3]))
                except (TypeError, ValueError) as e:
                    report_error("dev_set_part", "bad arguments %r: %s" % (args, e))
            elif name == "dev_set_lut" and args:
                lut = str(args[0]).lower()             # map a HALCON LUT name to a Studio display mode
                match = next((m for m in win._display_actions
                              if m.lower() == lut or lut in m.lower()), None)
                if match is not None:
                    win._set_display_mode(match)       # only Studio's display-mode LUTs are honoured
            elif name == "dev_clear_window":
                _current_view().clear()
            elif name == "dev_set_draw" and args:
                set_draw_style(mode=str(args[0]).lower())      # 'fill' | 'margin'
            elif name == "dev_set_color" and args:
                col = _HALCON_COLORS.get(str(args[0]).lower())
                if col is not None:
                    set_draw_style(color=col)
            elif name == "dev_set_line_width" and args:
                try:
                    set_draw_style(line_width=int(args[0]))
                except (TypeError, ValueError) as e:
                    report_error("dev_set_line_width", "bad argument %r: %s" % (args, e))
            elif name == "set_system" and len(args) >= 2:
                try:
                    _set_system_param(str(args[0]), args[1])   # HALCON set_system(param, value)
                except (TypeError, ValueError) as e:            # fail-closed AND visible
                    report_error("set_system", "set_system (%r, %r): %s" % (args[0], args[1], e))
            elif name == "set_system":
                report_error("set_system", "set_system needs (parameter, value), got %r" % (args,))
            elif name == "dev_open_window":
                open_slot += 1
                try:
                    r, c = int(args[0]), int(args[1])
                    w_, h_ = int(args[2]), int(args[3])
                except (IndexError, TypeError, ValueError):
                    r = c = 0; w_, h_ = 440, 360
                sub = next((s for s in win._graphics_windows
                            if s in mdi.subWindowList()
                            and getattr(s, "_fs_directive_slot", None) == open_slot), None)
                if sub is None:
                    sub = new_graphics_window(title="Graphics (program %d)" % open_slot)
                    if sub is None:                    # window cap reached — skip placement
                        continue
                    sub._fs_directive_slot = open_slot
                else:
                    win._current_gfx = sub
                    _update_current_indicator()
                sub.move(max(0, c), max(0, r))
                sub.resize(max(80, w_), max(60, h_))
            elif name == "dev_set_window" and args:
                try:
                    hd = int(args[0])
                except (TypeError, ValueError):
                    hd = -1
                target = next((s for s in win._graphics_windows
                               if s in mdi.subWindowList()
                               and getattr(s, "_fs_handle", None) == hd), None)
                if target is not None:
                    win._current_gfx = target
                    _update_current_indicator()
            elif name == "dev_set_window_extents" and len(args) >= 4:
                sub = win._current_gfx
                if sub is not None and sub in mdi.subWindowList():
                    try:
                        r, c, w_, h_ = (int(a) for a in args[:4])
                    except (TypeError, ValueError):
                        r = c = w_ = h_ = -1
                    g = sub.geometry()
                    sub.move(c if c >= 0 else g.x(), r if r >= 0 else g.y())
                    sub.resize(w_ if w_ > 0 else g.width(), h_ if h_ > 0 else g.height())
            elif name == "dev_close_window":
                sub = win._current_gfx
                if sub is win._primary_gsub:
                    flash("the primary graphics window stays open (resident view)")
                elif sub is not None and sub in mdi.subWindowList():
                    sub.close()
                    win._current_gfx = win._primary_gsub
                    _update_current_indicator()
            elif name in ("disp_image", "disp_region"):
                _disp_2d(name, args)
            elif name in ("disp_points3d", "disp_mesh3d", "disp_object_model_3d"):
                d3_slot += 1
                _disp_3d(name, args, d3_slot)
            # dev_disp_text is a DRAW directive applied after the render (apply_text_directives)
        # ディレクティブ数が減った再 Apply で取り残される旧スロット窓を回収(窓リーク防止)。
        # フルプログラムの Apply 経路のみ(reclaim_stale=True)— スニペットの直接適用で
        # プログラム窓を誤回収しないため。
        # A re-Apply that reaches FEWER dev_open_window slots must close the stale
        # ones; only the full-program Apply path opts in, so applying a snippet
        # directly never garbage-collects the program's windows.
        if reclaim_stale:
            for sub in list(win._graphics_windows):
                slot = getattr(sub, "_fs_directive_slot", None)
                slot3 = getattr(sub, "_fs_disp3d_slot", None)
                stale = ((slot is not None and slot > open_slot)
                         or (slot3 is not None and slot3 > d3_slot))
                if stale and sub in mdi.subWindowList():
                    sub.close()
                    if win._current_gfx is sub:
                        win._current_gfx = win._primary_gsub
                        _update_current_indicator()
    win._apply_dev_directives = apply_dev_directives

    def apply_text_directives(text):
        """dev_disp_text: annotations drawn AFTER the pipeline render (a fresh render
        clears them first), so the text sits on top of the result. Separated from the
        state/style directives, which are applied before the render."""
        for name, args in extract_dev_directives(text):
            if name == "dev_disp_text" and args:
                label = str(args[0])
                row = int(args[1]) if len(args) > 1 and isinstance(args[1], float) else 12
                col = int(args[2]) if len(args) > 2 and isinstance(args[2], float) else 12
                color = (_HALCON_COLORS.get(str(args[3]).lower(), (1.0, 1.0, 1.0))
                         if len(args) > 3 else state["draw"]["color"])
                _current_view().disp_text(row, col, label, color)
    win._apply_text_directives = apply_text_directives
    win._disp_text = lambda row, col, s, color=(1.0, 1.0, 1.0): _current_view().disp_text(row, col, s, color)

    # -- HALCON set_system-style global configuration (Tools > System settings) ----- #
    def _cv2_mod():
        try:
            import cv2
            return cv2
        except Exception:
            return None

    def _persist_system():
        return _write_settings({
            "system/threads": int(state["system"]["threads"]),
            "system/operator_timeout_ms": int(state["system"]["operator_timeout_ms"]),
            "system/max_graphics_windows": int(state["system"]["max_graphics_windows"]),
        }, what="system settings")

    def _get_system_param(name):
        """get_system: read a HALCON-style system parameter (live where applicable)."""
        if name in ("thread_num", "threads"):
            cv2 = _cv2_mod()
            return int(cv2.getNumThreads()) if cv2 is not None else int(state["system"]["threads"])
        if name in ("operator_timeout", "operator_timeout_ms"):
            return int(state["system"]["operator_timeout_ms"])
        if name == "max_graphics_windows":
            return int(state["system"]["max_graphics_windows"])
        if name in ("check", "error_check"):
            return "on"            # Fullseye's runtime is fail-closed (industrial refuses degraded ops)
        raise ValueError("unknown system parameter %r; known: thread_num, operator_timeout, "
                         "max_graphics_windows, check" % (name,))

    def _set_system_param(name, value):
        """set_system: set a HALCON-style system parameter (fail-closed on an unknown name)."""
        if name in ("thread_num", "threads"):
            n = int(value)
            cv2 = _cv2_mod()
            if cv2 is not None:
                cv2.setNumThreads(n)            # 0 = OpenCV default (all cores); affects op speed
            state["system"]["threads"] = n
            _persist_system()
            return n
        if name in ("operator_timeout", "operator_timeout_ms"):
            ms = int(value)
            if ms < 0:
                raise ValueError("operator_timeout must be >= 0 (0 = off)")
            state["system"]["operator_timeout_ms"] = ms
            _persist_system()
            return ms
        if name == "max_graphics_windows":
            n = int(value)
            if n < 1:
                raise ValueError("max_graphics_windows must be >= 1")
            state["system"]["max_graphics_windows"] = n
            _persist_system()
            return n
        raise ValueError("unknown system parameter %r; known: thread_num, operator_timeout, "
                         "max_graphics_windows" % (name,))
    win._set_system_param = _set_system_param
    win._get_system_param = _get_system_param

    def _apply_mono_font(pt):
        """Apply the monospace editor font size to every live code surface (the
        pipeline program editor + open Python Editor tabs) and persist it; a new
        CodeEditor picks the persisted value up on construction."""
        pt = max(6, min(int(pt), 32))
        _write_settings({"ui/mono_font_pt": pt}, what="editor font setting")
        # the typeface and where it applies are decided in studio_theme (CODE_FONTS, code_surfaces)
        studio_theme.refresh_code_fonts(pt)
        return pt
    win._apply_mono_font = _apply_mono_font
    try:        # apply the persisted size (and the user's own family, if any) at startup
        studio_theme.set_code_family(_settings().value("ui/mono_font_family", ""))
        _apply_mono_font(int(_settings()
                             .value("ui/mono_font_pt", 10)))
    except (TypeError, ValueError):
        pass

    def open_system_settings():
        # Preferences hub (Tools menu / Ctrl+,) — the parameters a vision IDE needs at
        # hand: execution (threads / timeout), windows (cap), display defaults (LUT /
        # region draw), and the developer surface (editor font / run interpreter).
        dlg = QtWidgets.QDialog(win)
        dlg.setWindowTitle("System settings — Fullseye Studio")
        tag_dialog(dlg, "system")
        # -- category tree (left, whole-picture overview) + one page per category
        #    (right), Qt Creator preferences style (user spec 2026-08-30) --
        root = QtWidgets.QVBoxLayout(dlg)
        body = QtWidgets.QHBoxLayout()
        cat_tree = QtWidgets.QTreeWidget(); cat_tree.setHeaderHidden(True)
        cat_tree.setFixedWidth(180)
        stack = QtWidgets.QStackedWidget()

        def _settings_page(title, rows):
            pg = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(pg)
            for lab, wdg in rows:
                f.addRow(tr(lab), wdg)
            i = stack.addWidget(pg)
            it = QtWidgets.QTreeWidgetItem([tr(title)])
            it.setData(0, QtCore.Qt.UserRole, i)
            cat_tree.addTopLevelItem(it)
            return pg
        th = QtWidgets.QSpinBox(); th.setRange(0, 256); th.setValue(_get_system_param("thread_num"))
        th.setToolTip("set_system('thread_num'): OpenCV worker threads (0 = default / all). "
                      "Affects interactive operator speed.")
        to = QtWidgets.QSpinBox(); to.setRange(0, 600000); to.setSuffix(" ms")
        to.setValue(_get_system_param("operator_timeout"))
        to.setToolTip("set_operator_timeout: SOFT per-stage timeout — a slower stage is flagged "
                      "in Run status (native ops cannot be hard-interrupted; 0 = off).")
        mw = QtWidgets.QSpinBox(); mw.setRange(1, 4096)
        mw.setValue(_get_system_param("max_graphics_windows"))
        mw.setToolTip("set_system('max_graphics_windows'): cap on open graphics windows.\n"
                      "Guards every path (dev_open_window scripts, Ctrl+G, variable display) "
                      "so a looping program cannot flood the MDI.")
        sset = _settings()
        dmode = QtWidgets.QComboBox(); dmode.addItems(sorted(win._display_actions))
        cur_mode = next((m for m, a in win._display_actions.items() if a.isChecked()),
                        None)
        if cur_mode is not None:
            dmode.setCurrentText(cur_mode)
        dmode.setToolTip("Default display mode (LUT) — applied now and restored on startup.")
        drawm = QtWidgets.QComboBox(); drawm.addItems(["fill", "margin"])
        drawm.setCurrentText(str(state["draw"].get("mode", "fill")))
        drawm.setToolTip("dev_set_draw default: how a region result is painted over the image.")
        drawlw = QtWidgets.QSpinBox(); drawlw.setRange(1, 9)
        drawlw.setValue(int(state["draw"].get("line_width", 1)))
        drawlw.setToolTip("dev_set_line_width default for the margin draw mode.")
        fpt = QtWidgets.QSpinBox(); fpt.setRange(6, 32)
        fpt.setValue(int(sset.value("ui/mono_font_pt", 10)))
        fpt.setToolTip("Monospace font size for the program editor, Python Editor tabs "
                       "and code windows.")
        ffam = QtWidgets.QComboBox()             # code family: "" = studio_theme's table decides
        ffam.addItem(tr("Automatic"), "")
        for _f in studio_theme.code_font_choices():
            ffam.addItem(_f, _f)
        ffam.setCurrentIndex(max(0, ffam.findData(str(sset.value("ui/mono_font_family", "") or ""))))
        ffam.setToolTip("Typeface of every place that shows or takes code. Automatic: the first installed face "
                        "whose full-width characters are exactly two half-width cells (BIZ UDGothic, MS Gothic).")
        interp = QtWidgets.QLineEdit(str(sset.value("pyedit/interpreter", "") or ""))
        interp.setPlaceholderText(sys.executable + "   (empty = this Studio's Python)")
        interp.setToolTip("Interpreter used by the Python Editor's Run. Empty = the Python "
                          "running Studio. A non-existent path is refused (fail-closed).")
        # ★2026-11-13: Python のファイルへの自動保存(既定は切。メニュー Run ▸ Program mode ▸ Autosave と同じ設定)
        _pm_set = getattr(win, "_pymode", None)
        asave = QtWidgets.QComboBox()
        for _lab in ("Autosave: off", "Autosave: after a pause in typing", "Autosave: when the Program loses the focus"):
            asave.addItem(tr(_lab))
        asave.setToolTip(tr("Save the Python file by itself while you type. Off by default. A program that has no "
                            "file yet is only kept in the crash-recovery backup; a file changed by another program "
                            "is never overwritten"))
        asave_s = QtWidgets.QDoubleSpinBox(); asave_s.setDecimals(1); asave_s.setSingleStep(0.5); asave_s.setSuffix(" s")
        asave_s.setRange(*studio_pymode_autosave_range())
        asave_s.setToolTip(tr("How long after the last keystroke the file is saved (autosave after a pause in typing)"))
        if _pm_set is not None:
            asave.setCurrentIndex(("off", "idle", "focus").index(_pm_set.autosave_file_mode()))
            asave_s.setValue(_pm_set.autosave_idle_s())
        dlg._autosave_mode = asave; dlg._autosave_delay = asave_s
        chk = QtWidgets.QLabel("fail-closed  (the runtime refuses degraded operators)")
        _themed_style(chk, "QLabel{{color:{muted};}}")
        _settings_page("Execution", [("Threads (thread_num)", th),
                                     ("Operator timeout", to),
                                     ("Error checking (set_check)", chk)])
        _settings_page("Windows", [("Max graphics windows", mw)])
        scheme = QtWidgets.QComboBox()
        for _k in studio_theme.THEMES:
            scheme.addItem(tr(studio_theme.THEME_LABELS[_k]), _k)
        scheme.setCurrentIndex(studio_theme.THEMES.index(studio_theme.current_name()))
        scheme.setToolTip(tr("Colour scheme") + " — applied now and restored on startup.")
        scheme.currentIndexChanged.connect(lambda _i: win._apply_theme(theme=scheme.currentData()))
        dens = QtWidgets.QComboBox()
        for _k in studio_theme.DENSITIES:
            dens.addItem(tr(studio_theme.DENSITY_LABELS[_k]), _k)
        dens.setCurrentIndex(studio_theme.DENSITIES.index(studio_theme.current_density()))
        dens.setToolTip(tr("Density") + " — applied now and restored on startup.")
        dens.currentIndexChanged.connect(lambda _i: win._apply_theme(level=dens.currentData()))
        dlg._theme_combos = (scheme, dens)
        # A3: tools and tabs / when they do not fit - the same QActions as View and Window > Layout
        strip_box, flow_box = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        for _box, _prefix, _modes, _now in (
                (strip_box, "strip_", studio_panels.STRIP_MODES, win._panels["strip_mode"]),
                (flow_box, "overflow_", studio_panels.OVERFLOW_MODES, win._panels["overflow_mode"])):
            for _m in _modes:
                _box.addItem(studio_panels.plain_text(win._actions[_prefix + _m].text()).split(": ", 1)[-1], _m)
            _box.setCurrentIndex(max(0, _box.findData(_now)))
            _box.currentIndexChanged.connect(
                lambda _i, b=_box, p=_prefix: win._actions[p + b.currentData()].trigger())
        strip_box.setToolTip(tr("Tools and tabs") + " — applied now and restored on startup.")
        flow_box.setToolTip(tr("When they do not fit") + " — applied now and restored on startup.")
        dlg._strip_combos = (strip_box, flow_box)
        _settings_page("Display", [("Colour scheme", scheme), ("Density", dens),
                                   ("Tools and tabs", strip_box), ("When they do not fit", flow_box),
                                   ("Default display mode", dmode),
                                   ("Region draw (dev_set_draw)", drawm),
                                   ("Region line width", drawlw)])
        _settings_page("Editor", [("Editor font size", fpt), ("Code font", ffam),
                                  ("Python Editor interpreter", interp),
                                  ("Autosave the Python file", asave),
                                  ("Autosave delay", asave_s)])
        cat_tree.currentItemChanged.connect(
            lambda it, _prev=None: it is not None
            and stack.setCurrentIndex(it.data(0, QtCore.Qt.UserRole)))
        cat_tree.setCurrentItem(cat_tree.topLevelItem(0))
        body.addWidget(cat_tree); body.addWidget(stack, 1)
        root.addLayout(body, 1)
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        root.addWidget(bb)
        dlg.resize(640, 420)
        dlg._tree = cat_tree; dlg._stack = stack     # test / scripting hooks
        dlg._code_font = ffam; dlg._code_pt = fpt
        win._system_dialog = dlg               # for headless tests
        # NOTE: no win._localize here — this dialog is rebuilt per-open with tr() at
        # build time; registering tr()-produced text would poison the English baseline
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            _set_system_param("thread_num", th.value())
            _set_system_param("operator_timeout", to.value())
            _set_system_param("max_graphics_windows", mw.value())
            system_reason = _persist_system()
            win._set_display_mode(dmode.currentText())
            set_draw_style(mode=drawm.currentText(), line_width=drawlw.value())
            studio_theme.set_code_family(ffam.currentData())
            _apply_mono_font(fpt.value())
            ip = interp.text().strip()
            values = {
                "display/default_mode": dmode.currentText(),
                "draw/mode": drawm.currentText(),
                "draw/line_width": drawlw.value(),
                "ui/mono_font_family": ffam.currentData(),
                "ui/mono_font_pt": fpt.value(),
            }
            if ip and not os.path.isfile(ip):
                report_error("Python Editor interpreter",
                             "not a file (kept previous): %s" % ip)
            else:
                values["pyedit/interpreter"] = ip
            reason = _write_settings(values, settings=sset, what="preferences")
            if _pm_set is not None:
                _pm_set.set_autosave_file(("off", "idle", "focus")[asave.currentIndex()], asave_s.value())
            if system_reason or reason:
                return                         # 理由は write_settings が出した。「applied」とは言わない
            flash("settings applied (threads %d · timeout %d ms · windows ≤%d · font %dpt)"
                  % (th.value(), to.value(), mw.value(), fpt.value()))
    win._open_system_settings = open_system_settings

    def _latest_evis_perception():
        """Newest evis Fullseye-perception GIF (<module>/out/evis_fullseye*.gif), or None."""
        import glob
        base = os.path.dirname(os.path.abspath(__file__))     # cwd-independent, like every asset
        cands = glob.glob(os.path.join(base, "out", "evis_fullseye*.gif"))
        try:
            cands.sort(key=os.path.getmtime)
        except OSError:                                       # a file vanished mid-sort
            cands = [c for c in cands if os.path.exists(c)]
            cands.sort(key=os.path.getmtime)
        return cands[-1] if cands else None

    def open_physical_ai_viewer():
        """Play the GPU-learned evis walk as Fullseye perceives it (RGB | depth | DVS events).
        The control policy is trained on the GPU (MJX-PPO torque twin); Fullseye supplies the
        vision. Non-modal; shows a hint if no perception GIF has been generated yet."""
        gif = _latest_evis_perception()
        prev = getattr(win, "_physical_ai_dialog", None)
        if prev is not None:
            try:
                prev.close(); prev.deleteLater()             # one live viewer at a time
            except RuntimeError:
                pass                                          # already deleted by Qt
        dlg = QtWidgets.QDialog(win)
        dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose)          # closing frees dialog + movie
        dlg.setWindowTitle("Physical AI — evis RL walk, perceived by Fullseye")
        tag_dialog(dlg, "viewer", backend="MuJoCo offscreen render")
        lay = QtWidgets.QVBoxLayout(dlg)
        cap = QtWidgets.QLabel("GPU-learned evis (MJX-PPO torque policy) → Fullseye vision: "
                               "RGB · depth · DVS events")
        cap.setWordWrap(True); cap.setProperty("hint", True); lay.addWidget(cap)
        view = QtWidgets.QLabel(); view.setAlignment(QtCore.Qt.AlignCenter)
        view.setMinimumSize(880, 320); lay.addWidget(view)
        if gif and os.path.exists(gif):
            mv = QtGui.QMovie(gif)
            view.setMovie(mv); mv.start()
            dlg._movie = mv                     # keep a reference so the animation is not GC'd
            dlg.finished.connect(mv.stop)       # a closed viewer must stop decoding frames
            cap.setText(cap.text() + f"   —   {os.path.basename(gif)}")
        else:
            view.setText("知覚 GIF は未生成です。\n学習チェックポイントから "
                         "fullseye3d.evis_rl_perceive(qpos_npy) を実行すると生成されます。")
        win._physical_ai_dialog = dlg            # for headless tests
        dlg.resize(920, 430)
        dlg.show()                               # non-modal so Studio stays usable
        return dlg
    win._open_physical_ai_viewer = open_physical_ai_viewer
    win._latest_evis_perception = _latest_evis_perception

    def _sync_physical_ai_item():
        """M14(2026-11-13、初回起動の点検): 素材(知覚 GIF)が無い時はメニューに出さない(開くと「未生成です」だけの窓だった)。
        メニューを開くたびに見直す(GIF を作った後は、再起動しなくても出る)。"""
        try:
            act_physical_ai.setVisible(_latest_evis_perception() is not None)
        except Exception as exc:                            # noqa: BLE001 -- メニューを開く操作を落とさない
            _log_soft_failure("could not look for the evis perception GIF", exc)
    _sync_physical_ai_item()
    menu_tools.aboutToShow.connect(_sync_physical_ai_item)
    win._sync_physical_ai_item = _sync_physical_ai_item

    # ------------------------------------------------------------------ Compound eye → brain(2026-09-20)
    def open_eye_brain_panel():
        """Tools ▸ Compound eye → brain: 左 = 複眼が見る像(個眼格子)、右 = 脳の立体(Viewer3D、ドラッグで視点)。
        マウスが指す個眼の柱(MaleCNS の assignedOlHex)に属する視葉ニューロンへパルスを入れ、応答の波を右に流す。
        「image」モードは Studio の現在の画像を複眼に落とし、個眼の明るさをそのまま刺激にする。対照 = 次数保存 shuffle。
        データはキャッシュ(~/.cache/fullseye/poc_malecns_eye)、無ければ合成の代替(題に synthetic surrogate と出る)。"""
        import eyebrain
        prev = getattr(win, "_eye_brain_dialog", None)
        if prev is not None:
            try:
                prev.close(); prev.deleteLater()
            except RuntimeError:
                pass
        eb = eyebrain.load()
        synthetic = eb.provenance.startswith("synthetic")
        dlg = QtWidgets.QDialog(win)
        dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        dlg.setWindowTitle("Compound eye → brain — %s" % ("synthetic surrogate" if synthetic else "MaleCNS right eye + hubs"))
        tag_dialog(dlg, "viewer", backend="conngraph reservoir (numpy)")
        lay = QtWidgets.QVBoxLayout(dlg)
        cap = QtWidgets.QLabel("Move the mouse over the eye: the column under the cursor is stimulated and the response "
                               "travels the wiring on the right (drag to orbit, wheel to zoom). %d neurons, %d eye columns, "
                               "%d ommatidia. Yellow = stimulated, orange = right, blue = left; brightness scale = response peak."
                               % (eb.n, len(eb.columns), len(eb.lattice["uv"])))
        cap.setWordWrap(True); cap.setProperty("hint", True); lay.addWidget(cap)
        row = QtWidgets.QHBoxLayout(); lay.addLayout(row)
        SIZE = 320

        class EyeLabel(QtWidgets.QLabel):
            moved = QtCore.Signal(int)

            def mouseMoveEvent(self, e):
                pos = e.position() if hasattr(e, "position") else e.pos()
                self.moved.emit(eb.column_at(float(pos.x()), float(pos.y()), SIZE))

        eye = EyeLabel(); eye.setFixedSize(SIZE, SIZE); eye.setMouseTracking(True); row.addWidget(eye)
        v3 = Viewer3D(); v3.setMinimumSize(480, 480); row.addWidget(v3, 1)
        ctl = QtWidgets.QHBoxLayout(); lay.addLayout(ctl)
        mode = QtWidgets.QComboBox()
        mode.addItems(["cursor: stimulate the column under the mouse", "image: feed the current Studio image through the eye"])
        ctl.addWidget(mode)
        shuffle = QtWidgets.QCheckBox("degree-preserving shuffle (control)"); ctl.addWidget(shuffle)
        radius = QtWidgets.QSpinBox(); radius.setRange(0, 4); radius.setValue(1); radius.setPrefix("neighbourhood r = "); ctl.addWidget(radius)
        status = QtWidgets.QLabel("hover over the eye"); status.setProperty("hint", True); lay.addWidget(status)
        # 背景 = 全 soma(間引き)、前景 = 部分グラフ。脳を上にする(z を反転)
        flip = lambda Q: np.column_stack([Q[:, 0], Q[:, 1], -Q[:, 2]])          # noqa: E731
        bg = eb.P_all[:: max(1, eb.P_all.shape[0] // 40000)]
        P_show = np.vstack([flip(bg), flip(eb.P)])
        dim = np.full((bg.shape[0], 3), 0.18)
        state = {"X": None, "stim": None, "peak": 0.0, "k": 0, "signal": None, "col": -1, "busy": False}
        v3.set_points(P_show, colors=np.vstack([dim, eb.colors * 0.35]))
        v3._yaw, v3._pitch = 0.0, 15.0
        timer = QtCore.QTimer(dlg); timer.setInterval(60)

        def redraw_eye():
            hl = eb.column_neighbourhood(state["col"], radius.value()) if state["col"] >= 0 else None
            img = eb.eye_view(state["signal"], SIZE, highlight=hl)
            eye.setPixmap(QtGui.QPixmap.fromImage(_to_qimage(img, QtGui)))

        def run(stim):
            state["stim"] = stim
            state["X"] = eb.run_wave(stim, shuffle=shuffle.isChecked())
            state["peak"] = eb.response_peak(state["X"], stim)
            state["k"] = 0
            timer.start()
            status.setText("stimulated %d neurons · response peak %.4f · %s · step 0" % (
                int((stim > 0).sum()), state["peak"], "shuffle" if shuffle.isChecked() else "connectome"))

        def tick():
            X = state["X"]
            if X is None:
                timer.stop(); return
            k = state["k"]
            cols = eb.frame_colors(X[k], state["stim"], state["peak"])
            v3.set_points(P_show, colors=np.vstack([dim, cols]))
            status.setText(status.text().rsplit("· step", 1)[0] + "· step %d / %d" % (k, X.shape[0]))
            state["k"] = k + 1
            if state["k"] >= X.shape[0]:
                timer.stop()

        def on_move(col):
            if mode.currentIndex() != 0 or col == state["col"]:
                return
            state["col"] = col
            redraw_eye()
            run(eb.stimulus_for_column(col, radius.value()))

        def on_mode(_i=None):
            if mode.currentIndex() == 1:
                img = model.image
                if img is None:
                    status.setText("no image in Studio"); return
                g = img if img.ndim == 2 else img[..., :3].mean(axis=2)
                state["signal"] = eb.eye_signal(g)
                state["col"] = -1
                redraw_eye()
                run(eb.stimulus_from_signal(state["signal"]))
            else:
                state["signal"] = None
                redraw_eye()

        timer.timeout.connect(tick)
        eye.moved.connect(on_move)
        mode.currentIndexChanged.connect(on_mode)
        shuffle.toggled.connect(lambda _c: run(state["stim"]) if state["stim"] is not None else None)
        radius.valueChanged.connect(lambda _v: on_move(state["col"]) if state["col"] >= 0 else None)
        dlg.finished.connect(timer.stop)
        redraw_eye()
        dlg._eyebrain = eb                       # for headless tests
        dlg._run = run; dlg._on_move = on_move; dlg._on_mode = on_mode; dlg._tick = tick
        dlg._state = state; dlg._viewer = v3; dlg._mode = mode; dlg._shuffle = shuffle
        win._eye_brain_dialog = dlg
        dlg.resize(900, 560)
        dlg.show()
        return dlg
    win._open_eye_brain_panel = open_eye_brain_panel

    def open_video_cube_panel(path=None, clip=None, name=None):
        """Tools ▸ Video cube: 動画(か z スタック)を空間 × 時間の立方体として見る(Video Summagator の再実装)。
        左 = 立方体(ドラッグで回転)、右上 = 断面(x–t スリットスキャン / y–t / x–y、スライダで位置、クリックでその
        フレームへ)、右下 = そのフレーム。入力は合成のデモ、.npy の (T, H, W)、GIF / 動画(imageio か video.read_frames)、
        .hdf の EM スタック(h5py、dataset volumes/raw)。「Save GIF…」で回転を video_write_gif に書く。"""
        import videocube
        prev = getattr(win, "_video_cube_dialog", None)
        if prev is not None:
            try:
                prev.close(); prev.deleteLater()
            except RuntimeError:
                pass
        dlg = QtWidgets.QDialog(win)
        dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        dlg.setWindowTitle("Video cube — space × time volume")
        tag_dialog(dlg, "viewer", backend="videocube (numpy + scipy)")
        lay = QtWidgets.QVBoxLayout(dlg)
        cap = QtWidgets.QLabel("Drag on the cube to orbit. Trails are coloured by time (blue = start, red = end); the static "
                               "background is a faint grey. Slide the cut plane and click the slit scan to jump to that frame.")
        cap.setWordWrap(True); cap.setProperty("hint", True); lay.addWidget(cap)
        row = QtWidgets.QHBoxLayout(); lay.addLayout(row)
        SIZE = 380

        class CubeLabel(QtWidgets.QLabel):
            dragged = QtCore.Signal(float, float)

            def __init__(self):
                super().__init__(); self._last = None

            def mousePressEvent(self, e):
                pos = e.position() if hasattr(e, "position") else e.pos()
                self._last = (float(pos.x()), float(pos.y()))

            def mouseMoveEvent(self, e):
                if self._last is None:
                    return
                pos = e.position() if hasattr(e, "position") else e.pos()
                dx, dy = float(pos.x()) - self._last[0], float(pos.y()) - self._last[1]
                self._last = (float(pos.x()), float(pos.y()))
                self.dragged.emit(dx, dy)

            def mouseReleaseEvent(self, e):
                self._last = None

        class CutLabel(QtWidgets.QLabel):
            clicked = QtCore.Signal(float, float)

            def mousePressEvent(self, e):
                pos = e.position() if hasattr(e, "position") else e.pos()
                self.clicked.emit(float(pos.x()), float(pos.y()))

        cube = CubeLabel(); cube.setFixedSize(SIZE, SIZE); row.addWidget(cube)
        right = QtWidgets.QVBoxLayout(); row.addLayout(right, 1)
        cut = CutLabel(); cut.setMinimumSize(300, 180); cut.setAlignment(QtCore.Qt.AlignCenter); right.addWidget(cut, 1)
        frame_lbl = QtWidgets.QLabel(); frame_lbl.setMinimumSize(300, 180); frame_lbl.setAlignment(QtCore.Qt.AlignCenter); right.addWidget(frame_lbl, 1)
        ctl = QtWidgets.QHBoxLayout(); lay.addLayout(ctl)
        source = QtWidgets.QComboBox(); source.addItems(["demo clip (three objects crossing)", "open a clip or stack…"]); ctl.addWidget(source)
        mode = QtWidgets.QComboBox(); mode.addItems(["motion (clip)", "dark (EM stack: membranes)", "bright (fluorescence)"]); ctl.addWidget(mode)
        plane = QtWidgets.QComboBox(); plane.addItems(["xt slit scan", "yt slit scan", "xy frame"]); ctl.addWidget(plane)
        pos = QtWidgets.QSlider(QtCore.Qt.Horizontal); pos.setRange(0, 100); pos.setValue(50); ctl.addWidget(pos, 1)
        save_btn = QtWidgets.QPushButton("Save GIF…"); ctl.addWidget(save_btn)
        status = QtWidgets.QLabel("loading the demo clip"); status.setProperty("hint", True); lay.addWidget(status)
        state = {"clip": None, "A": None, "C": None, "yaw": 35.0, "pitch": 22.0, "t": 0, "cut": None, "name": ""}
        MODES = ("motion", "dark", "bright")
        PLANES = ("xt", "yt", "xy")

        def demo_clip():
            rng = np.random.default_rng(0)
            T, H, W = 48, 96, 128
            yy, xx = np.mgrid[0:H, 0:W]
            bg = 0.45 + 0.08 * np.sin(xx / 7.0) * np.cos(yy / 9.0)
            out = np.empty((T, H, W))
            for t in range(T):
                f = bg.copy()
                for rw, t0, vx, r in ((24, 4, 2.0, 5), (52, 18, -1.5, 6), (76, 30, 1.0, 4)):
                    if t >= t0:
                        x = (W - 5 if vx < 0 else 4) + (t - t0) * vx
                        f[np.hypot(yy - rw, xx - x) < r] = 0.95 if vx > 0 else 0.05
                out[t] = f + 0.015 * rng.standard_normal((H, W))
            return np.clip(out, 0.0, 1.0), "demo clip"

        def load_file(path):
            low = path.lower()
            if low.endswith(".npy"):
                arr = np.load(path)
            elif low.endswith((".hdf", ".h5", ".hdf5")):
                import h5py
                with h5py.File(path, "r") as f:
                    ds = f["volumes/raw"] if "volumes/raw" in f else f[list(f.keys())[0]]
                    arr = ds[: min(64, ds.shape[0]), : min(512, ds.shape[1]), : min(512, ds.shape[2])]
            else:
                try:
                    import imageio.v3 as iio
                    arr = iio.imread(path)
                except Exception:                                                     # noqa: BLE001
                    import video as _v
                    arr = np.stack(list(_v.read_frames(path, gray=True)))
            arr = np.asarray(arr, dtype=np.float64)
            if arr.ndim == 4:
                arr = arr[..., :3].mean(axis=-1)
            if arr.ndim != 3:
                raise ValueError("need (T, H, W) frames, got shape %r" % (arr.shape,))
            if arr.max() > 1.0:
                arr = arr / 255.0
            step = max(1, max(arr.shape[1:]) // 256)
            return arr[:128, ::step, ::step], os.path.basename(path)

        def rebuild():
            clip = state["clip"]
            if clip is None:
                return
            m = MODES[mode.currentIndex()]
            state["A"] = videocube.video_spacetime_cube(clip, m, sigma=1.0, floor=0.35 if m != "motion" else 0.15)
            state["C"] = videocube.video_spacetime_cube(clip, "intensity")
            render(); redraw_cut(); show_frame(state["t"])

        def render():
            if state["A"] is None:
                return
            m = MODES[mode.currentIndex()]
            img = videocube.vol_render_transfer(state["A"], state["C"] if m != "motion" else None, yaw=state["yaw"], pitch=state["pitch"],
                                                size=SIZE, static_alpha=0.12 if m == "motion" else 0.0,
                                                alpha_gain=1.0 if m == "motion" else 0.35, depth_samples=64)
            cube.setPixmap(QtGui.QPixmap.fromImage(_to_qimage(img, QtGui)))
            status.setText("%s · %s · yaw %.0f° pitch %.0f° · frame %d / %d" % (
                state["name"], m, state["yaw"], state["pitch"], state["t"], state["clip"].shape[0]))

        def redraw_cut():
            if state["clip"] is None:
                return
            pl = PLANES[plane.currentIndex()]
            img = videocube.video_cube_cut(state["clip"], pl, position=pos.value() / 100.0)
            state["cut"] = img
            g = np.clip((img - img.min()) / max(float(np.ptp(img)), 1e-9), 0, 1)
            rgb = np.repeat(g[..., None], 3, axis=-1)
            if pl != "xy":
                tt = int(round(state["t"]))
                if 0 <= tt < rgb.shape[0]:
                    rgb[tt] = np.array([1.0, 0.85, 0.2])                                   # 現在のフレーム(黄の線)
            cut.setPixmap(QtGui.QPixmap.fromImage(_to_qimage(rgb, QtGui)).scaled(cut.size(), QtCore.Qt.KeepAspectRatio))

        def show_frame(t):
            clip = state["clip"]
            if clip is None:
                return
            t = int(min(max(t, 0), clip.shape[0] - 1))
            state["t"] = t
            g = np.repeat(np.clip(clip[t], 0, 1)[..., None], 3, axis=-1)
            frame_lbl.setPixmap(QtGui.QPixmap.fromImage(_to_qimage(g, QtGui)).scaled(frame_lbl.size(), QtCore.Qt.KeepAspectRatio))
            status.setText(status.text().rsplit("· frame", 1)[0] + "· frame %d / %d" % (t, clip.shape[0]))

        def on_drag(dx, dy):
            state["yaw"] = (state["yaw"] + dx * 0.5) % 360.0
            state["pitch"] = float(min(max(state["pitch"] + dy * 0.5, -89.0), 89.0))
            render()

        def on_cut_click(x, y):
            if state["cut"] is None or PLANES[plane.currentIndex()] == "xy":
                return
            pm = cut.pixmap()
            if pm is None or pm.height() == 0:
                return
            off_y = (cut.height() - pm.height()) / 2.0
            t = (y - off_y) / pm.height() * state["cut"].shape[0]
            show_frame(t); redraw_cut()

        def on_source(_i=None):
            if source.currentIndex() == 0:
                state["clip"], state["name"] = demo_clip()
            else:
                path, _f = QtWidgets.QFileDialog.getOpenFileName(dlg, "Open a clip or a stack", "",
                                                                 "Clips and stacks (*.npy *.gif *.mp4 *.avi *.hdf *.h5 *.hdf5);;All files (*)")
                if not path:
                    source.setCurrentIndex(0); return
                try:
                    state["clip"], state["name"] = load_file(path)
                except Exception as e:                                                     # noqa: BLE001
                    status.setText("could not read %s: %s" % (os.path.basename(path), e)); return
            state["t"] = 0
            rebuild()

        def on_save():
            if state["clip"] is None:
                return
            path, _f = QtWidgets.QFileDialog.getSaveFileName(dlg, "Save the orbit as GIF", "video_cube.gif", "GIF (*.gif)")
            if not path:
                return
            m = MODES[mode.currentIndex()]
            frames = videocube.video_cube_orbit(state["clip"], n_frames=24, pitch=state["pitch"], yaw_start=state["yaw"], size=320,
                                                mode=m, color="time" if m == "motion" else "intensity",
                                                static_alpha=0.12 if m == "motion" else 0.0, alpha_gain=1.0 if m == "motion" else 0.35,
                                                depth_samples=64)
            status.setText("wrote " + videocube.video_write_gif(frames, path, fps=10.0))

        cube.dragged.connect(on_drag)
        cut.clicked.connect(on_cut_click)
        source.currentIndexChanged.connect(on_source)
        mode.currentIndexChanged.connect(lambda _i: rebuild())
        plane.currentIndexChanged.connect(lambda _i: redraw_cut())
        pos.valueChanged.connect(lambda _v: redraw_cut())
        save_btn.clicked.connect(on_save)
        state["clip"], state["name"] = demo_clip()
        if clip is not None:                             # 呼び手が作ったコマ(イベントカメラ等)
            state["clip"], state["name"] = np.asarray(clip, np.float64), name or "clip"
            source.blockSignals(True); source.setCurrentIndex(1); source.blockSignals(False)
        elif path:                                       # D&D / 引数で渡された動画・スタック
            try:
                state["clip"], state["name"] = load_file(path)
                source.blockSignals(True); source.setCurrentIndex(1); source.blockSignals(False)
            except Exception as e:                                                         # noqa: BLE001
                status.setText("could not read %s: %s — showing the demo clip" % (os.path.basename(path), e))
        rebuild()
        dlg._state = state; dlg._render = render; dlg._on_drag = on_drag; dlg._on_cut_click = on_cut_click   # for headless tests
        dlg._rebuild = rebuild; dlg._show_frame = show_frame; dlg._mode = mode; dlg._plane = plane; dlg._pos = pos
        dlg._load_file = load_file
        win._video_cube_dialog = dlg
        dlg.resize(980, 620)
        dlg.show()
        return dlg
    win._open_video_cube_panel = open_video_cube_panel

    # restore persisted system settings. QSettings is NOT in-memory under offscreen —
    # it always hits the real user store; the test suite redirects QSettings to a
    # temporary INI (conftest fixture) so tests stay hermetic.
    _s_sys = _settings(); _s_sys.beginGroup("system")
    _sv_to, _sv_th = _s_sys.value("operator_timeout_ms"), _s_sys.value("threads")
    _sv_mw = _s_sys.value("max_graphics_windows")
    _s_sys.endGroup()
    if _sv_to is not None:
        try:
            state["system"]["operator_timeout_ms"] = int(_sv_to)
        except (TypeError, ValueError):
            pass
    if _sv_th is not None:
        try:
            _set_system_param("thread_num", int(_sv_th))
        except (TypeError, ValueError):
            pass
    if _sv_mw is not None:
        try:
            state["system"]["max_graphics_windows"] = max(1, int(_sv_mw))
        except (TypeError, ValueError):
            pass
    # restore the display / draw preferences chosen in System settings
    _s_pref = _settings()
    _pv_mode = _s_pref.value("display/default_mode")
    if _pv_mode and str(_pv_mode) in win._display_actions:
        win._set_display_mode(str(_pv_mode))
    _pv_draw = _s_pref.value("draw/mode")
    if _pv_draw in ("fill", "margin"):
        set_draw_style(mode=str(_pv_draw))
    _pv_lw = _s_pref.value("draw/line_width")
    if _pv_lw is not None:
        try:
            set_draw_style(line_width=max(1, min(int(_pv_lw), 9)))
        except (TypeError, ValueError):
            pass

    def load_frame_b():
        path, _ = QtWidgets.QFileDialog.getOpenFileName(win, "Open frame B", "",
                                                        "Images (*.png *.jpg *.bmp *.tif)")
        if not path:
            return
        try:
            arr = imgio.load(path)
        except Exception as e:
            report_error("Could not open frame B", "%s\n\n%s" % (path, e)); return
        pmodel.set_frame_b(arr)
        flash("frame B loaded: " + os.path.basename(path))

    def run_perception():
        """Run a two-frame perception mode. A failure now lands in the Problems
        panel and the Inspector as well — a 6-second status-bar flash was far too
        easy to miss, leaving the user with a stale image and no explanation."""
        if _refuse_if_busy():
            return
        mode = percep_mode.currentText()
        try:
            rgb = pmodel.view(mode, model.image)
        except Exception as e:                                # missing/mismatched frame B, etc.
            state["perception_error"] = (mode, str(e))
            inspector.setPlainText("perception failed (%s):\n\n%s" % (mode, e))
            flash("perception: " + truncate(e, 120))
            refresh_problems(None)
            return
        state["perception_error"] = None
        qi = _to_qimage(rgb, QtGui)
        if qi is not None:
            view.set_pixmap(QtGui.QPixmap.fromImage(qi)); view.fit()
        view.set_data(rgb)
        state["result"] = rgb; state["raw"] = rgb
        inspector.setPlainText("perception: %s  ->  RGB %s" % (mode, rgb.shape))
        refresh_problems(None)
        update_actions()
    b_loadb.clicked.connect(load_frame_b); b_percep.clicked.connect(run_perception)

    def save_pipe():
        import json
        path, _ = QtWidgets.QFileDialog.getSaveFileName(win, "Save pipeline", _proj_path("pipeline", "pipeline.json"),
                                                        "JSON (*.json)")
        if not path:
            return
        try:
            model.input_path = state.get("image_path")          # saved as "input" (path as given + sha256)
            _atomic_write_text(path, json.dumps(model.to_dict(), indent=2))   # never a half file
        except Exception as e:                                # permission / bad path / full disk
            report_error("Could not save pipeline", "%s\n\n%s" % (path, e)); return
        state["dirty"] = False                                # now matches a file on disk
        state["sample_stages"] = None                         # 以後の基準はファイル(見本の形に戻しても未保存)
        state["pipe_path"] = os.path.abspath(path)
        _push_recent(path); _set_title()
        flash(tr("saved %s") % os.path.basename(path))

    def _pending_notice():
        """確認待ちの結果を誤認させない表示文。Notice that prevents pending input/result confusion."""
        return tr("The saved input is not loaded yet. Choose how Studio should continue.")

    def _decode_confirmed_input(held):
        """保持済みの同じバイト列を復号する。Decode the same bytes already held after confirmation."""
        message = ""
        try:
            arr = imgio._load_bytes(held["data"], source=held["path"])
        except Exception as exc:                            # noqa: BLE001
            arr = None
            message = "input could not be decoded after confirmation: %s" % exc
        if arr is not None:
            return arr, message
        # バイト列から復号できない形式はパスの予備 reader を使うが、保持時と同じファイルだけを採用する。
        # For path-only formats, require the path to retain the digest of the held bytes.
        try:
            arr = imgio.load(held["path"])
            same_bytes = file_sha256(held["path"]) == held["sha256"]
        except Exception as exc:                            # noqa: BLE001
            return None, "input could not be decoded after confirmation: %s" % exc
        if not same_bytes:
            return None, "input file changed while it was being read: %s" % held["path"]
        return arr, message

    def _finish_confirmed_input(arr, path, note=""):
        """確認した入力を現在画像にする。Make the confirmed input the current image."""
        model.set_image(arr)
        state["image_path"] = os.path.abspath(path)
        state["input_sample"] = None
        model.input_path = state["image_path"]
        model.kept_input_ref = None
        state["fit_next"] = True
        state["input_pending"] = None
        state["input_notes"] = [note] if note else []
        _push_recent(path); _set_title()
        show_result()
        if note:
            view.set_notice(note); flash(note)
        else:
            view.set_notice(None); flash(tr("loaded %s") % os.path.basename(path))
        return True

    def _input_confirm_read():
        """明示確認後に一度だけ saved input を読み hash と復号へ使う。Read once after consent."""
        pending = state.get("input_pending")
        if not pending:
            return False
        result = _read_confirmed_input(pending["ref"], pending["base_dir"])
        if result.get("data") is None:
            state["input_notes"] = [result["message"]]
            view.set_notice(_pending_notice() + "\n" + result["message"])
            _refresh_problems_only(); flash(result["message"])
            return False
        held = {"data": result["data"], "sha256": hashlib.sha256(result["data"]).hexdigest(),
                "path": result["path"]}
        if result["status"] == "changed":
            message = tr("This image differs from the one saved with the pipeline")
            pending["held"] = held
            state["input_notes"] = [message]
            view.set_notice(_pending_notice() + "\n" + message)
            _refresh_problems_only(); flash(message)
            return False
        arr, message = _decode_confirmed_input(held)
        if arr is None:
            state["input_notes"] = [message]
            view.set_notice(_pending_notice() + "\n" + message)
            _refresh_problems_only(); flash(message)
            return False
        return _finish_confirmed_input(arr, held["path"])

    def _input_confirm_adopt():
        """保持した不一致画像だけを再読取りせず採用する。Adopt only the held mismatching image."""
        pending = state.get("input_pending")
        held = pending.get("held") if pending else None
        if not held:
            return False
        arr, message = _decode_confirmed_input(held)
        if arr is None:
            state["input_notes"] = [message]
            view.set_notice(_pending_notice() + "\n" + message)
            _refresh_problems_only(); flash(message)
            return False
        note = tr("This image differs from the one saved with the pipeline")
        return _finish_confirmed_input(arr, held["path"], note)

    def _input_confirm_choose():
        """通常の画像選択で pending/kept input を置き換える。Replace it via the normal chooser."""
        if not state.get("input_pending") and model.kept_input_ref is None:
            return False
        loaded = load_image()
        if loaded:
            _refresh_problems_only()
        return bool(loaded)

    def _input_confirm_keep():
        """現在画像を使う選択を可視の注記と共に確定する。Keep current image with a visible note."""
        pending = state.get("input_pending")
        if not pending:
            return False
        model.kept_input_ref = dict(pending["ref"])
        state["input_pending"] = None
        message = tr("This result uses the current image, not the input saved with the pipeline.")
        state["input_notes"] = [message]
        view.set_notice(message)
        _refresh_problems_only(); flash(message)
        return True

    win._input_confirm = {
        "read": _input_confirm_read,
        "adopt": _input_confirm_adopt,
        "choose": _input_confirm_choose,
        "keep": _input_confirm_keep,
    }

    def _open_pipe_path(path):
        if not confirm_discard("Open pipeline"):
            return
        try:
            from json_strict import read_untrusted
            data = read_untrusted(path, label="pipeline JSON")
            snap = [_copy_stage(st) for st in model.stages]
            model.load_dict(data, recompute_pins=False)       # schema + op-name validation; pins after the image
            win._undo_stack.append(snap)                      # fork history only on success
            if len(win._undo_stack) > _UNDO_CAP:
                del win._undo_stack[0]
            win._redo_stack.clear(); _sync_undo_actions()
        except Exception as e:
            # load_dict validates into a temporary list before assigning, so the
            # pipeline currently on screen survives a bad file untouched.
            report_error("Could not open pipeline", "%s\n\n%s" % (path, e)); return
        state["pipe_path"] = os.path.abspath(path)
        state["dirty"] = False                            # freshly loaded == matches the file
        state["sample_stages"] = None                     # 基準はファイル
        # the file's directives (or none) replace the previous program's dev_* lines —
        # they never leak from one pipeline into the next (F11 review finding)
        state["dev_lines"] = list(model.directives)
        state["code_dirty"] = False
        _pm = getattr(win, "_pymode", None)
        if _pm is None or not _pm.active:                 # Python のモードの間、編集欄の印は Python の文面の物(消さない。
            code_edit.breakpoints.clear()                 # パイプラインの文面の印は on_pipeline_opened が消す)
        state["input_notes"] = []
        state["input_pending"] = None
        view.set_notice(None)
        if model.input_ref:                               # the input the project was saved with
            base_dir = os.path.dirname(os.path.abspath(path))
            res = resolve_input_ref(model.input_ref, base_dir)
            if res["path"]:
                if _load_image_path(res["path"]):         # ok / relinked: silent; changed: loaded + warned
                    if res["status"] == "changed":
                        state["input_notes"] = [res["message"]]
                    elif res["status"] == "relinked":
                        flash(res["message"])
                else:
                    state["input_notes"] = ["input could not be read: %s" % res["path"]]
            elif res["status"] == "needs_confirmation":
                state["input_pending"] = {
                    "given": res["given"], "reason": res["reason"],
                    "base_dir": base_dir, "ref": dict(model.input_ref),
                }
                state["input_notes"] = [res["message"]]
            else:
                state["input_notes"] = [res["message"]]   # missing: keep the current image
        model.recompute_pins()                            # snapshots are saved without their pictures: rebuild them now
        refresh_stage_list(select=len(model.stages) - 1)
        update_ab()
        show_result()
        if state.get("input_pending"):
            dock_pipe.show(); dock_pipe.raise_()             # choices must be visible, not buried in a tabbed dock
            view.set_notice(_pending_notice())
        _push_recent(path); _set_title()
        flash(tr("loaded %s") % os.path.basename(path))
        if _pm is not None:                                  # パイプラインのファイルはパイプラインのモードで見せる
            _pm.on_pipeline_opened(path)
        # ★2026-11-13(第 3 回レビュー S5): 開く前の Program の文面(未適用の編集)は、上の確認で「捨てる」と答えた物。
        #   編集欄にフォーカスがあっても、開いた段の列から文面を作り直す(作り直さないと、捨てたはずの文面が残り、
        #   Apply で開いたパイプラインがその文面に置き換わった)。setPlainText なので Undo の履歴も空になる。
        sync_program(force=True)
        if _pm is None or not _pm.active:
            if model.directives:
                n_directives = len(model.directives)
                pending = tr("%d directive(s) in this file are not applied yet — press Apply in the Program pane to apply them") % n_directives
                state["directives_pending"] = n_directives
                code_status.setText(pending)
                flash(pending)
            else:
                state["directives_pending"] = 0
                code_status.setText("ready")                 # directive が無いファイルは従来どおり
        if state.get("input_pending"):
            view.set_notice(_pending_notice())                # sync_program clears its own stale-result notice
    win._open_pipe_path = _open_pipe_path
    win._refresh_stage_list = refresh_stage_list

    # ---- 第 2 便: プロジェクト(フォルダ)のパネル。行き先は種類ごとに 1 つの関数 -------------------------------------- #
    def open_python_file(path):
        """プロジェクトの .py を開く行き先(1 か所)。Program 欄に Python のモードで開く。**開いただけでは import も
        exec もしない**(初回の実行の前に確認する。studio_pymode)。"""
        state["python_note"] = path
        _pm = getattr(win, "_pymode", None)
        if _pm is None:
            flash(tr("Python mode comes in the next version: %s was not run") % os.path.basename(path))
            return False
        return _pm.open_program(path)
    win._open_python_file = open_python_file

    def open_params_file(path):
        """プロジェクトのパラメータ・定義(.json / .toml / .yaml / .yml / .xml)を開く行き先(1 か所)。いまは読み取り専用の表示。"""
        try:
            text, cut = studio_project.read_text_limited(path)
        except OSError as e:
            report_error("Could not open file", "%s\n\n%s" % (path, e)); return None
        title = os.path.basename(path) + " (" + tr("read-only") + ")"
        sub_ = open_code_window(title, text + ("\n\n... " + tr("(cut: the file is larger than 1 MB)") if cut else ""),
                                source_path=os.path.abspath(path))
        return sub_
    win._open_params_file = open_params_file

    def _proj_path(kind, default=""):
        """プロジェクトが開いている間の、保存・開くダイアログの初期位置(種類の置き場所。無ければ聞く)。閉じていれば *default*。"""
        pj = getattr(win, "_project", None)
        if not pj or not pj["root"]():
            return default
        d = pj["ensure_kind_dir"](kind)
        return (os.path.join(d, default) if default else d) if d else default
    win._proj_path = _proj_path

    def _pick_dir(title, start):
        return QtWidgets.QFileDialog.getExistingDirectory(win, title, start or "")

    def _ask_text(title, label, default):
        text, ok = QtWidgets.QInputDialog.getText(win, title, label, QtWidgets.QLineEdit.Normal, default)
        return text if ok else None

    def _rebuild_recent_folders():
        menu = win._recent_folders_menu
        menu.clear()
        paths = win._project["recent"]()
        if not paths:
            menu.addAction(tr("(no recent folders)")).setEnabled(False); return
        for p_ in paths:
            a_ = menu.addAction(os.path.basename(p_.rstrip("\\/")) or p_); a_.setToolTip(p_)
            a_.triggered.connect(lambda _=False, x=p_: win._project["open_dir"](x))

    def _project_changed():
        _set_title(); _rebuild_recent_folders()
        pj = win._project
        if pj["root"]():
            win._layout_state = studio_layout.set_override(win._layout_state, "project", visible=True, collapsed=False)
            _apply_layout_state(); dock_project.raise_(); _save_layout_state()

    _sample_dir = None
    try:
        import sample_images as _si_
        if os.path.isdir(getattr(_si_, "_DIR", "")) and any(
                f_.lower().endswith(IMAGE_FILE_EXTS) for f_ in os.listdir(_si_._DIR)):
            _sample_dir = _si_._DIR
    except Exception:                                      # noqa: BLE001 - サンプルが無くてもパネルは動く(ボタンを付けない)
        _sample_dir = None
    win._project = studio_project.build_panel(proj_w, {
        "tr": tr, "flash": lambda m_: flash(m_), "settings": _settings, "image_exts": IMAGE_FILE_EXTS,
        "open_image": lambda p_: _load_image_path(p_), "open_pipeline": lambda p_: _open_pipe_path(p_),
        "open_python": lambda p_: open_python_file(p_), "open_params": lambda p_: open_params_file(p_),
        "compare_images": lambda ps_: show_image_viewer(list(ps_)),
        "confirm": lambda t_, x_: bool(CONFIRM_HOOK(win, t_, x_)), "warn": lambda t_, x_: ERROR_HOOK(win, t_, x_),
        "pick_dir": _pick_dir, "ask_text": _ask_text, "sample_dir": _sample_dir, "on_change": _project_changed})
    act_project_open.triggered.connect(lambda _=False: win._project["choose_dir"]())
    act_project_new.triggered.connect(lambda _=False: win._project["new_project"]())

    def _show_project_panel():
        win._layout_state = studio_layout.set_override(win._layout_state, "project", visible=True, collapsed=False)
        _apply_layout_state(); dock_project.show(); dock_project.raise_(); _save_layout_state()
        win._project["tree"].setFocus()
    act_project_panel.triggered.connect(lambda _=False: _show_project_panel())

    def _params_strip_rule(w_, h_, now_):
        return studio_panels.strip_side(w_, h_, now_, win._panels.get("strip_mode", "auto"))

    def open_params_window(paths=()):
        """D87: the parameter window, as [束] REPORT 8.5 wires it (lang= so its own table is used; the strip,
        its side rule and the overflow mode of every other panel)."""
        import studio_params_qt as _pq
        return _pq.show_params_window(
            win, list(paths), tr, settings=_settings, confirm=confirm_action, lang=win._lang,
            strip=lambda: studio_panels.flow_classes()["FlowStrip"]("tools", "params"),
            strip_rule=_params_strip_rule, overflow=win._panels.get("overflow_mode", "scroll"))
    win._open_params_window = open_params_window
    act_params_window.triggered.connect(lambda _=False: open_params_window())
    win._show_project_panel = _show_project_panel
    _rebuild_recent_folders()

    def open_pipe():
        path, _ = QtWidgets.QFileDialog.getOpenFileName(win, "Open pipeline", _proj_path("pipeline"), "JSON (*.json)")
        if path:
            _open_pipe_path(path)

    # drag-and-drop dispatcher: image file -> base frame, .json -> pipeline.
    def _handle_drop(paths):
        # ★2026-10-03(ユーザー「画像をドラッグ・アンド・ドロップして見れる」「Python スクリプトも D&D で開ける方が便利」):
        #   以前は 1 本目しか見ず、.py は「未対応」だった。種類ごとに全部さばく:
        #   画像 1 枚 = 入力として読む(従来どおり)、2 枚以上やフォルダ = 画像ビューアで並べる、
        #   .py = Python エディタのタブ、.json = パイプライン。
        kinds = _classify_dropped_paths(paths)
        imgs = kinds["images"]
        if len(imgs) == 1 and len(paths) == 1 and not os.path.isdir(paths[0]):
            _load_image_path(imgs[0])
        elif imgs:
            show_image_viewer(imgs)
        if kinds["scripts"]:
            show_python_editor()
            for p in kinds["scripts"]:
                win._pyedit["open_path"](p)
        for p in kinds["pipelines"][:1]:
            _open_pipe_path(p)
        robots = [p for p in kinds["models3d"] if os.path.splitext(p)[1].lower() in (".xml", ".urdf", ".mjcf")]
        npys = [p for p in kinds["arrays"] + kinds["models3d"] if p.lower().endswith(".npy")]
        if robots and npys:
            # ★モデル + qpos 軌跡 (T, nq) を一緒に落とすと再生(nq が 3 や 6 だと点群と見分けがつかないので、
            #   モデルと一緒に落とされた .npy は形に関係なく軌跡として読む)
            show_robot_player(robots[0], np.load(npys[0], allow_pickle=False))
            kinds["models3d"] = [p for p in kinds["models3d"] if p not in (robots[0], npys[0])]
            kinds["arrays"] = [p for p in kinds["arrays"] if p != npys[0]]
        for p in kinds["models3d"][:4]:                          # 3-D は 1 ファイル 1 窓(窓の数の上限まで)
            open_viewer3d(p)
        for p in kinds["videos"][:1]:
            open_video_cube_panel(p)
        for p in kinds["arrays"][:1]:
            _load_array_path(p)
        for p in kinds["events"][:1]:
            _open_events(p)
        for p in kinds["documents"][:4]:
            show_document_viewer(p)
        for p in kinds["audio"][:2]:
            show_audio_viewer(p)
        handled = any(kinds[k] for k in ("images", "scripts", "pipelines", "models3d", "videos", "arrays", "events",
                                         "documents", "audio"))
        if kinds["other"] and not handled:
            # L9(2026-11-13、初回起動の点検): 300 字の英語の形式の並びだった。1 行で言い、一覧の在りかを指す
            _what = os.path.basename(kinds["other"][0])
            flash(tr("Studio cannot open '%s'. Help ▸ Files you can open lists what it can (images, folders, "
                     "3-D, video, audio …)") % _what)

    def _open_events(path):
        """イベントカメラのファイル → 極性つきのコマ (T, H, W) → 動画の立方体(ON = 明、OFF = 暗、0 = 灰)。"""
        import motionio
        try:
            ev = motionio.read_events(path)
            fr = motionio.events_to_frames(ev, 48)
        except Exception as e:
            report_error("Could not open events", "%s\n\n%s" % (path, e)); return None
        m = float(np.abs(fr).max()) or 1.0
        flash("events %s: %s events, %d×%d, columns %s%s" % (
            os.path.basename(path), f"{ev['x'].size:,}", ev["shape"][1], ev["shape"][0], ev["columns"],
            " (guessed from the data)" if ev["guessed"] else ""))
        return open_video_cube_panel(clip=0.5 + 0.5 * fr / m, name=os.path.basename(path))

    def _load_array_path(path):
        """2-D(か H×W×3)の .npy を画像としてパイプラインの入力に。値が [0, 1] の外なら最小–最大で [0, 1] に写す。"""
        try:
            a = np.asarray(np.load(path, allow_pickle=False), np.float64)
        except Exception as e:
            report_error("Could not open array", "%s\n\n%s" % (path, e)); return False
        if a.ndim == 3:
            a = a[..., :3].mean(axis=2)
        lo, hi = float(np.nanmin(a)), float(np.nanmax(a))
        if lo < 0.0 or hi > 1.0:
            a = (a - lo) / (hi - lo) if hi > lo else np.zeros_like(a)
            flash("%s: values [%.4g, %.4g] mapped to [0, 1]" % (os.path.basename(path), lo, hi))
        model.set_image(np.nan_to_num(a))
        state["image_path"] = os.path.abspath(path); state["fit_next"] = True
        state["input_sample"] = None
        _set_title(); show_result()
        return True
    win.drop_handler = _handle_drop

    # -- recent files (QSettings-backed): File > Open Recent ------------------- #
    _RECENT_KEY = "recent_files"
    _RECENT_MAX = 10

    def _recent_paths():
        v = _settings().value(_RECENT_KEY, [])
        if isinstance(v, str):
            # ★2026-11-13: ini の設定は、1 件だけの列を str で返す。そのまま回すとパスが 1 文字ずつの項目になっていた。
            v = [v] if v else []
        return [x for x in (v or []) if isinstance(x, str)]

    def _save_recent(paths):
        _write_settings({_RECENT_KEY: paths[:_RECENT_MAX]}, what="recent files")
        _rebuild_recent_menu()

    def _push_recent(path):
        _forget_reported_failure()                # ファイルを開けた / 保存できた: 前に知らせた失敗は「いまのエラー」でなくなる
        ap = os.path.abspath(path)
        keep = [x for x in _recent_paths() if os.path.normcase(x) != os.path.normcase(ap)]
        _save_recent([ap] + keep)

    def _open_recent(path):
        if not os.path.exists(path):
            flash(tr("recent file no longer exists: %s") % os.path.basename(path))
            _save_recent([x for x in _recent_paths()
                          if os.path.normcase(x) != os.path.normcase(os.path.abspath(path))])
            return
        _handle_drop([path])

    def _rebuild_recent_menu():
        menu = getattr(win, "_recent_menu", None)
        if menu is None:
            return
        menu.clear()
        paths = _recent_paths()
        if not paths:
            a = menu.addAction("(no recent files)"); a.setEnabled(False); return
        for pth in paths:
            a = menu.addAction(os.path.basename(pth)); a.setToolTip(pth)
            a.triggered.connect(lambda _=False, x=pth: _open_recent(x))
        menu.addSeparator()
        def _clear_recent_asked(_=False):
            if confirm_action(win, tr("Clear recent"),
                              tr("The list of %d recently opened file(s) is erased. The files themselves are not "
                                 "touched; the list cannot be brought back.") % len(paths), tr("Clear the list")):
                _save_recent([])
        menu.addAction("Clear recent").triggered.connect(_clear_recent_asked)
    win._rebuild_recent_menu = _rebuild_recent_menu

    b_savep.clicked.connect(save_pipe); b_openp.clicked.connect(open_pipe)
    act_save_pipe.triggered.connect(save_pipe); act_open_pipe.triggered.connect(open_pipe)

    def on_hover(x, y, v):
        raw = state.get("raw")
        rng = state.get("display_range")
        if isinstance(raw, np.ndarray) and raw.ndim == 2 and rng is not None:
            info = studio_display.pixel_readout(raw, rng, y, x)
            if info is None:
                return
            readout.setText(format_pixel_readout(info, x, y))          # M5: 座標つき、UI の言語
        elif np.ndim(v) == 0:
            readout.setText(f"x={x}  y={y}   value={float(v):.4f}")
        else:
            readout.setText(f"x={x}  y={y}   RGB=({float(v[0]):.3f},{float(v[1]):.3f},{float(v[2]):.3f})")
    view.hover_cb = on_hover
    win._readout = readout
    win._format_display_readout = lambda image, rng, y, x: (
        lambda info: None if info is None else format_pixel_readout(info, x, y))(
            studio_display.pixel_readout(image, rng, y, x))
    win._readout = readout

    def _rehide_readout():
        if status.currentMessage() and readout.isVisible():
            readout.hide()
            # QStatusBar 自身と同じ印: 明示的に隠した事にしない(文が消えた時に QStatusBar が読み取りを出し直せる)
            readout.setAttribute(QtCore.Qt.WA_WState_ExplicitShowHide, False)

    class _ReadoutGuard(QtCore.QObject):
        """一時的な文が出ている間に読み取りの欄が出たら隠し直す(2026-11-13、M5 の続き)。
        QStatusBar は並べ直すたびに普通の欄を出し直すので、実行中に右の欄が変わると文と読み取りが重なって描かれた。"""
        def eventFilter(self, obj, ev):
            if ev.type() == QtCore.QEvent.Show and status.currentMessage():
                QtCore.QTimer.singleShot(0, _rehide_readout)
            return False
    _readout_guard = _ReadoutGuard(readout)
    readout.installEventFilter(_readout_guard)

    def _display_settings_changed(*_):
        manual = range_manual.isChecked()
        range_lo.setEnabled(manual); range_hi.setEnabled(manual)
        range_note.setText(tr("Display only. The source data is not changed"))
        show_result(); update_ab()

    for _control in (range_each, range_shared, range_manual):
        _control.toggled.connect(_display_settings_changed)
    for _control in (range_lo, range_hi):
        _control.valueChanged.connect(_display_settings_changed)

    # ---- keyboard-shortcut scoping ----------------------------------------- #
    # These edit/step keys used to be WindowShortcut: Ctrl+Up / Ctrl+Down fired
    # while the user was typing in the operator search box (QLineEdit only claims
    # Del / Home / Ctrl+Right for itself), and Home hijacked "go to first row" in
    # the operator list. Binding them to the pipeline list with
    # WidgetWithChildrenShortcut keeps the *menu items*, the toolbar and the
    # buttons working exactly as before — only the bare key press is now scoped.
    for _a in (act_remove, act_dup, act_bypass, act_up, act_down, act_top, act_bottom, act_step, act_reset):
        _a.setShortcutContext(QtCore.Qt.WidgetWithChildrenShortcut)
        stage_list.addAction(_a)

    # ---- accessibility ------------------------------------------------------ #
    la.setBuddy(sa); lb.setBuddy(sb)
    krow_a.typed.setAccessibleName("knob a (typed value)"); krow_b.typed.setAccessibleName("knob b (typed value)")
    for _w, _n in ((sa, "knob a (0 to 1)"), (sb, "knob b (0 to 1)"),
                   (stage_list, "pipeline stages"), (op_list, "operator list"),
                   (search, "search operators"), (cat, "operator category filter"),
                   (samples, "sample pipelines"), (display, "display colour map"),
                   (percep_mode, "perception mode"), (problems_list, "pipeline problems"),
                   (inspector, "inspector"), (hist_view, "histogram"),
                   (view, "image view"), (readout, "pixel read-out"),
                   (b_rm, "remove stage"), (b_up, "move stage up"), (b_dn, "move stage down"),
                   (b_reset, "reset to raw image"), (b_step, "step forward"),
                   (b_runall, "run all stages"), (b_export, "export pipeline"),
                   (b_savep, "save pipeline"), (b_openp, "open pipeline"),
                   (b_load, "load image"), (b_demo, "synthetic demo"),
                   (b_save, "save result"), (b_3d, "3D surface"),
                   (b_loadb, "load frame B"), (b_percep, "run perception"),
                   (b_zin, "zoom in"), (b_zout, "zoom out"),
                   (b_fit, "fit to window"), (b_11, "actual size")):
        _w.setAccessibleName(_n)
        if not _w.toolTip():
            _w.setToolTip(_n)

    win.close_guard = lambda: ((getattr(win, "_pymode", None) is None or win._pymode.confirm_close())
                               and close_guard())

    def _rescue_unsaved():
        """``[(suffix, text), ...]`` of the unsaved work (the same three things the quit confirmation counts):
        the pipeline as Save pipeline writes it (opens with Open pipeline), the unapplied Program text and
        each unsaved Python-editor tab. Nothing is run or evaluated; the texts are written as they are.

        Each piece is read on its own (the quit confirmation that failed may have failed on one of them):
        when it cannot tell whether the pipeline is unsaved, it keeps a copy anyway."""
        out = []
        try:
            pipe_dirty = _pipeline_unsaved()
        except Exception as exc:                            # noqa: BLE001 -- 分からない時は写す側に倒す
            _log_soft_failure("could not tell whether the pipeline is unsaved", exc)
            pipe_dirty = bool(model.stages)
        try:
            if pipe_dirty:
                out.append(("pipeline.json", json.dumps(model.to_dict(), indent=2)))
        except Exception as exc:                            # noqa: BLE001
            _log_soft_failure("could not write out the pipeline to keep a copy", exc)
        try:
            if state.get("code_dirty"):
                out.append(("program.txt", code_edit.toPlainText()))
        except Exception as exc:                            # noqa: BLE001
            _log_soft_failure("could not read the Program text to keep a copy", exc)
        try:
            pe = state.get("pyedit")
            tabs = pe.get("tabs") if pe is not None else None
            if tabs is not None:
                for i in range(tabs.count()):
                    ed = tabs.widget(i)
                    if getattr(ed, "_dirty", False):
                        out.append(("editor_tab%d.py" % (i + 1), ed.toPlainText()))
        except Exception as exc:                            # noqa: BLE001
            _log_soft_failure("could not read the editor tabs to keep a copy", exc)
        return out
    win.rescue_unsaved = _rescue_unsaved
    win._perception = {"model": pmodel, "mode": percep_mode, "run": run_perception}
    win._flash = flash
    win._state = state                                   # for tests / headless driving
    win._knob_sliders = (sa, sb)
    win._knob_timer = knob_timer
    win._stage_list = stage_list
    win._problems_list = problems_list
    win._inspector = inspector
    win._update_actions = update_actions
    win._confirm_discard = confirm_discard
    win._buttons = {"remove": b_rm, "up": b_up, "down": b_dn, "save_result": b_save,
                    "export": b_export, "surface_3d": b_3d, "step": b_step,
                    "run_all": b_runall, "reset": b_reset, "save_pipeline": b_savep}
    win._actions = {
        "open_image": act_open_img, "demo": act_demo, "save_result": act_save_res,
        "save_view": act_save_view, "copy_result": act_copy_res,
        "open_pipeline": act_open_pipe, "save_pipeline": act_save_pipe, "export": act_export,
        "quit": act_quit, "remove": act_remove, "move_up": act_up, "move_down": act_down,
        "clear": act_clear, "undo": act_undo, "redo": act_redo,
        "zoom_in": act_zin, "zoom_out": act_zout, "fit": act_fit,
        "actual_size": act_11, "surface_3d": act_3d, "reset": act_reset, "step": act_step,
        "run_all": act_runall, "holdout": act_holdout, "palette": act_palette, "shortcuts": act_shortcuts,
        "selected_help": act_selected_help,
        "verify_exported": act_roundtrip, "batch_apply": act_batch,
        "feature_inspection": act_featins, "viewer_3d": act_viewer3d,
        "op_reference": act_op_help, "samples": act_samples, "about": act_about,
        "dbg_run": act_dbg_run, "dbg_step": act_dbg_step, "dbg_reset": act_dbg_reset,
        "duplicate_stage": act_dup, "bypass": act_bypass, "move_top": act_top, "move_bottom": act_bottom,
        "focus_search": act_focus_search, "pin_a": act_pin, "run_selection": act_run_sel,
        "project_open": act_project_open, "project_new": act_project_new, "project_panel": act_project_panel,
        "params_window": act_params_window, "ask_ai": act_ask,
    }
    win._actions.update(_palette_extra)                 # Tools ▸ Run a ledger op もパレットから

    # ★2026-11-12 IDE 第 1 便 / STUDIO_UX_RULES §1: Program 欄の機能にも「メニュー・パレット・キー」の入口を付ける。
    #   キーは欄にフォーカスがある時だけ(欄の部品が先に受ける)。ウィンドウ全体の Ctrl+F / Ctrl+H / F1 は奪わない。
    def _program_action(key, text, shortcuts, tip, do, menu_key):
        a = _act(text, None, tip)
        a.setShortcuts([QtGui.QKeySequence(s_) for s_ in shortcuts])
        a.setShortcutContext(QtCore.Qt.WidgetShortcut)      # Program 欄にフォーカスがある時だけ(窓全体のキーと別の文脈)
        code_edit.addAction(a)

        def _go(_=False):
            win._docks["program"].show(); win._docks["program"].raise_()
            code_edit.setFocus()
            do()
        a.triggered.connect(_go)
        win._actions[key] = a
        win._menus[menu_key].addAction(a)
        return a
    _edit_sep = win._menus["edit"].addSeparator()
    _program_action("program_find", "Find in Program", ["Ctrl+F"],
                    "Search inside the Program text (the operator search box keeps Ctrl+F elsewhere)",
                    lambda: code_edit.open_find(False), "edit")
    _program_action("program_replace", "Replace in Program", ["Ctrl+H"],
                    "Search and replace inside the Program text; Replace all is one undo step",
                    lambda: code_edit.open_find(True), "edit")
    _program_action("program_find_next", "Find next in Program", ["F3"],
                    "Go to the next match of the Program search", lambda: code_edit._ide_do("next"), "edit")
    _program_action("program_find_prev", "Find previous in Program", ["Shift+F3"],
                    "Go to the previous match of the Program search", lambda: code_edit._ide_do("prev"), "edit")
    _program_action("program_comment", "Comment / uncomment lines", ["Ctrl+/"],
                    "Toggle the line comment (* ) on the selected Program lines; one undo step",
                    lambda: code_edit.toggle_comment(), "edit")
    _program_action("program_font_bigger", "Bigger editor text", ["Ctrl++", "Ctrl+="],
                    "Make the Program text one point bigger (6 to 32; also Ctrl + mouse wheel)",
                    lambda: code_edit.zoom(1), "view")
    _program_action("program_font_smaller", "Smaller editor text", ["Ctrl+-"],
                    "Make the Program text one point smaller (6 to 32; also Ctrl + mouse wheel)",
                    lambda: code_edit.zoom(-1), "view")
    _program_action("program_help_here", "Help for the operator under the cursor", ["Shift+F1"],
                    "Open the help of the operator the Program cursor is on; the keyboard shortcuts list stays on F1",
                    lambda: code_edit.help_for_word(), "help")
    win.addAction(act_focus_search)          # app-wide Ctrl+F -> operator search
    win.addAction(act_project_panel)         # 第 2 便: Ctrl+Shift+J = プロジェクトのパネル(ほかの割り当てと重ならない)
    QtCore.QTimer.singleShot(0, lambda: win._project["restore"]())   # 最後に開いていたフォルダと木の開閉を戻す
    # -- multi-monitor: pop every tool panel out as its own top-level window --- #
    def float_all_panels(floating=True):
        for _k, d in win._docks.items():
            if floating and d.isHidden():
                continue                          # D60: only the panels that are shown become windows
            if floating:
                studio_panels.toggle_float(win, _k, True)     # by the main window, on a screen
            else:
                d.setFloating(False)
        if win._flash:
            win._flash("panels floated for multi-display" if floating else "panels re-docked")
    act_float_all = _act("Float all panels (multi-display)", None,
                         "Detach every tool panel to its own window — move them across monitors")
    act_dock_all = _act("Dock all panels", None, "Re-dock every floated tool panel")
    menu_panels.addAction(act_float_all); menu_panels.addAction(act_dock_all)
    act_float_all.triggered.connect(lambda: float_all_panels(True))
    act_dock_all.triggered.connect(lambda: float_all_panels(False))
    win._actions["dock_all"] = act_dock_all; win._actions["reset_layout"] = act_reset_layout   # one QAction each (studio_panels)
    win._float_all_panels = float_all_panels

    # -- per-panel float control (finer than all-or-nothing float) ------------ #
    def float_panel(name, floating=True):
        """Float (or re-dock) a single tool panel — cross-monitor freedom without
        detaching every panel at once."""
        d = win._docks.get(name)
        if d is None:
            return False
        d.setFloating(bool(floating))
        if floating:
            d.show()
        return True
    win._float_panel = float_panel

    # -- graphics windows: detach out of the MDI workspace into standalone ----- #
    win._detached_graphics = []

    def detach_graphics(sub=None):
        """Pop a graphics window out of the MDI workspace into an independent
        top-level window (HDevelop-style). The image view keeps rendering; it just
        lives outside the workspace now. Returns the new top-level window."""
        try:
            sub = sub or mdi.activeSubWindow()
            if sub is None:                        # offscreen has no 'active' one
                live = [s for s in win._graphics_windows if s in mdi.subWindowList()]
                sub = live[-1] if live else None
            if sub is None:
                win._flash and win._flash("no graphics window to detach")
                return None
            inner = sub.widget()
            if inner is not None and inner.objectName() == "graphics_primary":
                # The primary window hosts the resident image view AND the global
                # Load / Demo / Save / Zoom controls. Detaching it (and later
                # closing the detached top-level) would destroy those controls and
                # leave update_actions poking at freed QPushButtons. It is the
                # HDevelop-style resident "current" window — keep it in the workspace.
                win._flash and win._flash("the primary graphics window stays in the workspace")
                return None
            title = sub.windowTitle()
            mdi.removeSubWindow(sub)                # reparents inner to no parent
            if sub in win._graphics_windows:
                win._graphics_windows.remove(sub)
            sub.deleteLater()
            top = QtWidgets.QMainWindow(win)
            top.setWindowFlag(QtCore.Qt.Window, True)
            top.setWindowTitle((title or "Graphics") + " — detached")
            top.setStyleSheet(win.styleSheet())
            if os.path.exists(_ICON_PATH):
                top.setWindowIcon(QtGui.QIcon(_ICON_PATH))
            if inner is not None:
                top.setCentralWidget(inner)
            top.resize(480, 400)
            top.show()
            win._detached_graphics.append(top)
            win._flash and win._flash("detached %s from the workspace" % (title or "graphics"))
            return top
        except Exception as e:                     # never let a window op crash the app
            report_error("Detach graphics", e)
            return None
    win._detach_graphics = detach_graphics

    def reattach_graphics(top=None):
        """Return a detached graphics window to the MDI workspace."""
        try:
            top = top or (win._detached_graphics[-1] if win._detached_graphics else None)
            if top is None:
                win._flash and win._flash("no detached graphics window to reattach")
                return None
            inner = top.takeCentralWidget()
            title = top.windowTitle().replace(" — detached", "")
            if top in win._detached_graphics:
                win._detached_graphics.remove(top)
            top.close(); top.deleteLater()
            if inner is None:
                return None
            sub = mdi.addSubWindow(inner)
            win._gfx_handle_seq += 1
            sub._fs_handle = win._gfx_handle_seq        # a reattached window gets a fresh handle
            sub.setWindowTitle(title or ("Graphics %d" % sub._fs_handle))
            sub.resize(440, 360); sub.show()
            win._graphics_windows.append(sub)
            win._flash and win._flash("reattached %s to the workspace" % (title or "graphics"))
            return sub
        except Exception as e:
            report_error("Reattach graphics", e)
            return None
    win._reattach_graphics = reattach_graphics

    # -- named layout presets (save / apply / delete) + built-in arrangements -- #
    win._preset_store = {}          # name -> (geometry: QByteArray, state: QByteArray)

    def _persist_presets():
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return                                 # tests keep presets in-memory only
        values = {}
        for nm, (geo, st) in win._preset_store.items():
            values["layout_presets/%s/geometry" % nm] = geo
            values["layout_presets/%s/state" % nm] = st
        _write_settings(values, remove=["layout_presets"], what="layout presets")

    def save_layout_preset(name):
        """Capture the current window geometry + full dock/toolbar arrangement under
        *name* (persisted via QSettings unless offscreen). Overwrites a same-named one."""
        name = (name or "").strip()
        if not name:
            return False
        win._preset_store[name] = (win.saveGeometry(), win.saveState())
        _persist_presets(); win._rebuild_layouts_menu()
        win._flash and win._flash("saved layout '%s'" % name)
        return True
    win._save_layout_preset = save_layout_preset

    def apply_layout_preset(name):
        item = win._preset_store.get(name)
        if item is None:
            return False
        geo, st = item
        try:
            if geo is not None:
                win.restoreGeometry(geo)
            if st is not None:
                win.restoreState(st)
        except Exception as e:
            report_error("Apply layout", e); return False
        win._flash and win._flash("applied layout '%s'" % name)
        return True
    win._apply_layout_preset = apply_layout_preset

    def delete_layout_preset(name):
        if name in win._preset_store:
            del win._preset_store[name]
            _persist_presets(); win._rebuild_layouts_menu()
            win._flash and win._flash("deleted layout '%s'" % name)
            return True
        return False
    win._delete_layout_preset = delete_layout_preset

    # built-in deterministic arrangements (no saved state needed)
    def layout_balanced():
        win._reset_layout()                        # the first-run arrangement ...
        for _k in ("operators", "pipeline", "display", "program", "variables"):
            win._docks[_k].show()                  # ... then every main panel (the rest stay on the panel bar)
        win._docks["operators"].raise_()
        win._flash and win._flash("layout: balanced (default)")

    def layout_graphics_focus():
        for k in ("operators", "display", "program", "variables"):
            win._docks[k].hide()
        win._docks["pipeline"].show()
        try:
            subs = [s for s in win._graphics_windows if s in mdi.subWindowList()]
            target = mdi.activeSubWindow() or (subs[-1] if subs else None)
            target and target.showMaximized()
        except Exception:
            pass
        win._flash and win._flash("layout: graphics focus")

    def layout_code_focus():
        for k in ("operators", "display"):
            win._docks[k].hide()
        for k in ("pipeline", "program", "variables"):
            win._docks[k].show()
        win._docks["program"].raise_()
        win._flash and win._flash("layout: code focus")

    win._builtin_layouts = {"Balanced (default)": layout_balanced,
                            "Graphics focus": layout_graphics_focus,
                            "Code focus": layout_code_focus}
    win._apply_builtin_layout = lambda nm: (win._builtin_layouts.get(nm) or (lambda: None))()

    layouts_menu = _menu(menu_windows, "Layout", "layout")

    win._confirm_action = lambda t_, x_, a_: confirm_action(win, t_, x_, a_)

    def _prompt_save_layout():
        try:
            name, ok = QtWidgets.QInputDialog.getText(win, "Save layout", "Layout name:")
            if ok and str(name).strip():
                _nm = str(name).strip()
                if _nm in win._preset_store and not confirm_action(
                        win, tr("Save layout"),
                        tr("A layout named '%s' already exists. Saving replaces it with the arrangement you have now; "
                           "the old one cannot be brought back.") % _nm, tr("Replace the layout")):
                    return
                save_layout_preset(_nm)
        except Exception:
            pass

    def _rebuild_layouts_menu():
        # Flat actions only (no nested QMenu): a submenu returned by addMenu(str)
        # has no Python owner and shiboken deletes it once the local ref drops —
        # flat actions are owned by layouts_menu and survive clear()/rebuild.
        layouts_menu.clear()
        for nm, fn in win._builtin_layouts.items():
            layouts_menu.addAction(nm).triggered.connect(lambda _=False, f=fn: f())
        layouts_menu.addSeparator()
        layouts_menu.addAction("Save current layout as…").triggered.connect(_prompt_save_layout)
        if win._preset_store:
            layouts_menu.addSeparator()
            for nm in sorted(win._preset_store):
                layouts_menu.addAction("Apply layout: %s" % nm).triggered.connect(
                    lambda _=False, n=nm: apply_layout_preset(n))
            for nm in sorted(win._preset_store):
                layouts_menu.addAction("Delete layout: %s" % nm).triggered.connect(
                    lambda _=False, n=nm: confirm_action(
                        win, tr("Delete layout"),
                        tr("The saved layout '%s' is deleted. It cannot be brought back.") % n,
                        tr("Delete the layout")) and delete_layout_preset(n))
    win._rebuild_layouts_menu = _rebuild_layouts_menu
    win._layouts_menu = layouts_menu
    # (D100: the per-panel "Separate window: X" entries are studio_panels' - one per panel, one word)
    menu_panels.addSeparator()
    menu_panels.addAction(act_reset_layout)
    # graphics detach/reattach live under the Graphics windows submenu
    act_detach = _act("Detach graphics window", "Ctrl+Shift+D",
                      "Pop the active graphics window out of the workspace into its own window")
    act_reattach = _act("Reattach graphics window", None,
                        "Return a detached graphics window to the workspace")
    menu_graphics.addAction(act_detach); menu_graphics.addAction(act_reattach)
    act_detach.triggered.connect(lambda: detach_graphics())
    act_reattach.triggered.connect(lambda: reattach_graphics())
    win._actions["detach_graphics"] = act_detach
    win._actions["reattach_graphics"] = act_reattach

    # load persisted presets, then build the Layouts menu
    try:
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            s = _settings(); s.beginGroup("layout_presets")
            for nm in s.childGroups():
                s.beginGroup(nm); geo = s.value("geometry"); st = s.value("state"); s.endGroup()
                if geo is not None or st is not None:
                    win._preset_store[nm] = (geo, st)
            s.endGroup()
    except Exception:
        pass
    _rebuild_layouts_menu()
    _rebuild_recent_menu()
    _set_title()

    # -- tooltip / label / message localisation (en / ja / zh) ---------------- #
    # Same pattern for both: snapshot the ENGLISH baseline after construction, then
    # swap through the i18n.json tables on language switch. Labels use the 'strings'
    # table (user spec 2026-08-30: 対訳はテーブルで一箇所に). Lazily-built dialogs
    # register their subtree via win._localize(root).
    win._tt_en = {w: w.toolTip() for w in win.findChildren(QtWidgets.QWidget) if w.toolTip()}
    # actions carry their own hint (menu status line + the tool buttons built from them); until
    # 2026-11-12 only widgets were snapshotted, so an action's hint stayed English
    win._tt_en.update({a: a.toolTip() for a in win.findChildren(QtGui.QAction)
                       if a.toolTip() and a.toolTip() != a.text()})
    win._label_en = {}
    win._lang = "en"
    _UI_LANG["code"] = "en"                    # a fresh window starts from the base language
    win._lang_actions = {}

    def _collect_labels(root):
        """(obj -> (setter-kind, english-text)) for the translatable chrome under
        *root*: actions, menus, buttons, group boxes and STATIC labels. Dynamic
        status labels (property hint/muted) are excluded so a language switch never
        clobbers a live status message."""
        out = {}
        for a in root.findChildren(QtGui.QAction):
            if a.text():
                out[a] = ("text", a.text())
        for w in root.findChildren(QtWidgets.QMenu):
            if w.title():
                out[w] = ("title", w.title())
        for w in root.findChildren(QtWidgets.QGroupBox):
            if w.title():
                out[w] = ("title", w.title())
        for w in root.findChildren(QtWidgets.QPushButton):
            if w.text():
                out[w] = ("text", w.text())
        for w in root.findChildren(QtWidgets.QToolButton):
            if w.text():
                out[w] = ("text", w.text())
        for w in root.findChildren(QtWidgets.QLabel):
            if not w.text() or "<" in w.text():       # skip rich-text labels
                continue
            if not w.property("hint") and not w.property("muted"):
                out[w] = ("text", w.text())
            elif w.text() in STRINGS_I18N:
                # a status/hint label may be rewritten while the app runs: translate it only while it
                # still shows the text it had (a live message is never clobbered by a language switch)
                out[w] = ("text_guard", w.text())
        # P-05 (2026-11-12): check boxes, radio buttons, search/placeholder text, dock + toolbar titles
        # used to stay in the language they were written in.
        for cls in (QtWidgets.QCheckBox, QtWidgets.QRadioButton):
            for w in root.findChildren(cls):
                if w.text():
                    out[w] = ("text", w.text())
        for w in root.findChildren(QtWidgets.QLineEdit):
            if w.placeholderText():
                out[w] = ("placeholder", w.placeholderText())
        for cls in (QtWidgets.QDockWidget, QtWidgets.QToolBar):
            for w in root.findChildren(cls):
                if w.windowTitle():
                    out[w] = ("wtitle", w.windowTitle())
        return out
    win._label_en.update(_collect_labels(win))
    win._label_shown = {}
    _LABEL_SETTER = {"title": "setTitle", "text": "setText", "text_guard": "setText",
                     "placeholder": "setPlaceholderText", "wtitle": "setWindowTitle"}

    def _apply_labels(objs=None):
        for obj, (kind, en) in list((objs or win._label_en).items()):
            try:
                txt = en if win._lang == "en" else STRINGS_I18N.get(en, {}).get(win._lang, en)
                if kind == "text_guard" and obj.text() != win._label_shown.get(obj, en):
                    continue                           # the app wrote something else here: leave it
                getattr(obj, _LABEL_SETTER[kind])(txt)
                win._label_shown[obj] = txt
            except Exception:
                pass                                   # a deleted widget is skipped

    def _apply_tooltips(items=None):
        for w, en in list((items or win._tt_en).items()):
            try:
                # tooltips table first; then the strings table (one-line hints share it with labels)
                txt = (en if win._lang == "en"
                       else TOOLTIPS_I18N.get(en, {}).get(win._lang)
                       or STRINGS_I18N.get(en, {}).get(win._lang, en))
                w.setToolTip(txt)
                if isinstance(w, QtGui.QAction):
                    w.setStatusTip(txt)
            except Exception:
                pass

    def localize(root):
        """Register a lazily-built dialog/window subtree for localisation and apply
        the current language to it immediately (English snapshot = first sight)."""
        tips = {w: w.toolTip() for w in root.findChildren(QtWidgets.QWidget)
                if w.toolTip() and w not in win._tt_en}
        tips.update({a: a.toolTip() for a in root.findChildren(QtGui.QAction)
                     if a.toolTip() and a.toolTip() != a.text() and a not in win._tt_en})
        labels = {o: v for o, v in _collect_labels(root).items() if o not in win._label_en}
        win._tt_en.update(tips)
        win._label_en.update(labels)
        _apply_tooltips(tips)
        _apply_labels(labels)
        studio_theme.release_layout_item_wrappers()      # its filled layouts were put together in Python
        return root
    win._localize = localize

    def _relocalize_dynamic():
        """tr() で組み立てた(ラベル表に載らない)文を、いまの言語で作り直す。コンボの先頭項目・段の欄・
        問題欄・つまみの名前と説明・空のコード欄のコメント。"""
        try:
            samples.setItemText(0, tr("— load a sample —"))
            cat.setItemText(0, tr("all categories"))
            _pj = getattr(win, "_project", None)
            if _pj:                                          # 第 2 便: プロジェクトのパネル(絞り込みの選択肢・標準フォルダの表示名)
                _pj["retranslate"]()
            _fs_examples.setText(_fs_examples_text())        # 帯の「作例(492)」(数つきの文は表の行で引けない)
            _fs_fit_links()                                  # 文の長さが言語で変わる
            _update_region_table_button()                    # 「表で見る(N 個)」(数つきの文)
            refill_ops()                                     # 行の「段としては入れられません」と注記(S2)
            on_op_selected(op_list.currentItem())
            win._knob_spec_op = None                         # つまみの名前を言語で作り直す(spec は同じ)
            i = selected_index()
            refresh_stage_list(select=i if 0 <= i < len(model.stages) else None,
                               sync_code=not model.stages)
            _cur_msg = status.currentMessage()
            if _cur_msg and _cur_msg == state.get("run_flash_text"):     # 状態行の『Run: done / Result: …』を新しい言語で
                _flash_run_validity()
            _pm = getattr(win, "_pymode", None)
            if _pm is not None:                              # ★2026-11-13 Python のモードの欄・入口も今の言語へ
                _pm.retranslate()
            try:
                if help_dialog.isVisible():                  # 開いたページはその場で本文も作り直す
                    help_dialog.setWindowTitle(_help_title())
                    if _help_cur["kind"] == "guide":
                        show_guide_page(_help_cur["name"])
                    elif _help_cur["name"]:
                        show_op_help(_help_cur["name"], _help_cur["dim"])
            except RuntimeError:                             # ヘルプ窓の破棄中
                pass
            _ask = getattr(win, "_ask_dlg", None)
            if _ask is not None:                             # 「AI に聞く」の窓(開いた事があれば): 文と相談文の言語
                try:
                    _ask.retranslate()
                except RuntimeError:                         # 閉じて消えていた
                    win._ask_dlg = None
            _find = getattr(win, "_panel_search_dialog", None)
            if _find is not None:
                try:
                    if _find.isVisible():                    # 開いた検索窓だけを、今の検索語で再構築
                        _find.setWindowTitle(tr("Find panel"))
                        _refill = getattr(win, "_panel_search_refill", None)
                        _query = _find.findChild(QtWidgets.QLineEdit)
                        if _query is not None:               # 入力欄の案内文も今の言語へ
                            _query.setPlaceholderText(tr("Type a panel name…"))
                        if _refill is not None:
                            _refill(_query.text() if _query is not None else "")
                except RuntimeError:                         # 閉じた窓は次に開く時に作り直す
                    win._panel_search_dialog = None
        except Exception as exc:                             # noqa: BLE001 -- 表示の再構築が窓を壊さない
            _log_soft_failure("could not rebuild translated texts after a language switch", exc)

    def apply_language(lang):
        # 受け付ける言語は i18n.json の 'languages' が決める —— ここに固定の許可リストを
        # 置いていたあいだ、メニューには出るのに選ぶと英語に戻る言語があった(表に足す
        # だけで増える、という i18n.json の約束をコード側が破っていた)。
        win._lang = lang if lang in LANGUAGES else "en"
        _UI_LANG["code"] = win._lang
        # ヘルプの言語はページ内リンクで一時的に固定できる。UI の言語を変えたら
        # その固定を解いて追従へ戻す(片方だけ古い言語のまま残らないように)。
        try:
            win._help_lang["code"] = None
        except Exception:
            pass
        _apply_tooltips()
        _apply_labels()
        _update_current_indicator()
        _relocalize_dynamic()
        if getattr(win, "_apply_theme", None) is not None:
            win._apply_theme(save=False)          # the UI font stack is per language
        for code, a in win._lang_actions.items():
            a.setChecked(code == win._lang)
        _pw = getattr(win, "_params_window", None)           # D87: the parameter window follows (8.5)
        if _pw is not None:
            try:
                _pw.set_lang(win._lang)
            except RuntimeError:                         # closed and gone
                win._params_window = None
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            _write_settings({"lang": win._lang}, what="language setting")
        # rebuilt rows and panels: no wrapper of a Qt-made layout item may outlive its item (studio_theme.LayoutEntry)
        studio_theme.release_layout_item_wrappers()
    win._apply_language = apply_language

    # ---- colour scheme + density (studio_theme.py; decision 2026-11-12) ------------------------ #
    def apply_theme(theme=None, level=None, save=True):
        """Switch scheme and / or density now: style sheet (with the UI language's font stack),
        every themed widget / icon / highlighter / image ground, the density pass. Saved for next start."""
        studio_theme.set_current(theme, level)
        qss = studio_theme.build_qss(lang=_UI_LANG["code"], text_px=win.fontMetrics().height())
        win.setStyleSheet(qss)
        for _top in list(getattr(win, "_detached_graphics", []) or []):
            try:
                _top.setStyleSheet(qss)
            except RuntimeError:
                pass
        _refresh_themed()
        _apply_density(win)
        studio_panels.refresh(win, tr, _UI_LANG["code"])
        studio_theme.apply_code_fonts(win)            # the density pass rewrote the op list's own sheet
        _theme_menu.setTitle(tr("Colour scheme")); _density_menu.setTitle(tr("Density"))
        for _k, _a in win._theme_actions.items():
            _a.setChecked(_k == studio_theme.current_name())
            _a.setText(tr(studio_theme.THEME_LABELS[_k]))
            _a.setToolTip(tr("Colour scheme") + ": " + tr(studio_theme.THEME_LABELS[_k]))
        for _k, _a in win._density_actions.items():
            _a.setChecked(_k == studio_theme.current_density())
            _a.setText(tr(studio_theme.DENSITY_LABELS[_k]))
            _a.setToolTip(tr("Density") + ": " + tr(studio_theme.DENSITY_LABELS[_k]))
        if save:
            _write_settings({"ui/theme": studio_theme.current_name(),
                             "ui/density": studio_theme.current_density()},
                            what="colour scheme settings")
        win.update()
    win._apply_theme = apply_theme
    win._theme_actions, win._density_actions = {}, {}
    _theme_menu = menu_view.addMenu(tr("Colour scheme"))
    _density_menu = menu_view.addMenu(tr("Density"))
    win._theme_menus = (_theme_menu, _density_menu)        # retain (shiboken ownership)
    _tg = QtGui.QActionGroup(win); _tg.setExclusive(True)
    for _k in studio_theme.THEMES:
        _a = QtGui.QAction(tr(studio_theme.THEME_LABELS[_k]), win); _a.setCheckable(True); _tg.addAction(_a)
        _a.setToolTip(tr("Colour scheme") + ": " + tr(studio_theme.THEME_LABELS[_k]))
        _a.triggered.connect(lambda _c=False, k=_k: apply_theme(theme=k))
        _theme_menu.addAction(_a); win._theme_actions[_k] = _a; win._actions["theme_" + _k] = _a
    _dg = QtGui.QActionGroup(win); _dg.setExclusive(True)
    for _k in studio_theme.DENSITIES:
        _a = QtGui.QAction(tr(studio_theme.DENSITY_LABELS[_k]), win); _a.setCheckable(True); _dg.addAction(_a)
        _a.setToolTip(tr("Density") + ": " + tr(studio_theme.DENSITY_LABELS[_k]))
        _a.triggered.connect(lambda _c=False, k=_k: apply_theme(level=k))
        _density_menu.addAction(_a); win._density_actions[_k] = _a; win._actions["density_" + _k] = _a
    win._theme_groups = (_tg, _dg)
    win._actions["reduce_motion"] = studio_panels.reduce_motion_action(win, menu_view, _settings, tr)

    # Data-driven from studio_assets/i18n.json 'languages' — add a language there,
    # no code change. English is always present as the base.
    _lang_group = QtGui.QActionGroup(win); _lang_group.setExclusive(True)
    for _code, _label in LANGUAGES.items():
        _a = QtGui.QAction(_label, win); _a.setCheckable(True); _lang_group.addAction(_a)
        lang_menu.addAction(_a); win._lang_actions[_code] = _a
        _a.triggered.connect(lambda _checked=False, c=_code: apply_language(c))
    win._lang_actions.get("en") and win._lang_actions["en"].setChecked(True)

    def show_guide():
        try:
            QtWidgets.QMessageBox.information(win, tr("Fullseye Studio — guide"),
                                             HELP_I18N.get(win._lang, HELP_I18N["en"]))
        except Exception:
            pass
    act_guide.triggered.connect(show_guide)
    win._show_guide = show_guide

    def show_drop_formats():
        dlg = QtWidgets.QDialog(win); tag_dialog(dlg, "reference"); dlg.setModal(False)
        dlg.setWindowTitle(tr("Files you can open"))
        lay = QtWidgets.QVBoxLayout(dlg)
        tb_ = QtWidgets.QTextBrowser(); tb_.setHtml(_themed_html(_drop_formats_html())); lay.addWidget(tb_)
        dlg._browser = tb_
        dlg.resize(860, 620); dlg.show()
        win._last_formats_help = dlg
        return dlg
    act_formats.triggered.connect(lambda _=False: show_drop_formats())
    win._show_drop_formats = show_drop_formats

    def open_ledger_runner(op=None, prefer_image=False):
        """台帳 op を型に合った入力欄で走らせる窓(MATLAB で関数を 1 本呼ぶ感覚)。

        左で op を探し、右に引数のフォームが出る。データ入力は「合成の見本」
        「いまの画像」「直前の結果」から選ぶ。実行すると結果を絵(result_preview)
        と中身(inspect_result)で見せ、**同じことをする 1 行の Python** を出す。
        「自動で再実行」を入れると、値を変えるたびに走り直す。
        """
        import html as _h

        import opassist
        dlg = QtWidgets.QDialog(win); tag_dialog(dlg, "editor"); dlg.setModal(False)
        dlg.setWindowTitle(tr("Run a ledger op"))
        root = QtWidgets.QHBoxLayout(dlg)
        left = QtWidgets.QVBoxLayout(); root.addLayout(left, 1)
        search = QtWidgets.QLineEdit(); search.setPlaceholderText(tr("Search ops (name or words)"))
        search.setClearButtonEnabled(True)
        left.addWidget(search)
        op_list = QtWidgets.QListWidget(); left.addWidget(op_list, 1)
        names = ledger_op_names()

        right = QtWidgets.QVBoxLayout(); root.addLayout(right, 3)
        title = QtWidgets.QLabel(); title.setWordWrap(True); right.addWidget(title)
        form_box = QtWidgets.QWidget(); form = QtWidgets.QFormLayout(form_box)
        scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(form_box)
        scroll.setMaximumHeight(260); right.addWidget(scroll)
        row = QtWidgets.QHBoxLayout(); right.addLayout(row)
        b_run = QtWidgets.QPushButton(tr("Run")); b_run.setDefault(True); row.addWidget(b_run)
        auto = QtWidgets.QCheckBox(tr("Re-run when a value changes")); row.addWidget(auto)
        b_copy = QtWidgets.QPushButton(tr("Copy code")); row.addWidget(b_copy)
        b_insert = QtWidgets.QPushButton(tr("Insert into editor")); row.addWidget(b_insert)
        b_insert.setToolTip(tr("Put this code at the cursor of the Python Editor (opens it if needed)"))
        b_session = QtWidgets.QPushButton(tr("Session as script")); row.addWidget(b_session)
        b_session.setToolTip(tr("Every successful run in this window, in order, as one script"))
        row.addStretch(1)
        code = QtWidgets.QPlainTextEdit(); code.setReadOnly(True); code.setMaximumHeight(96)
        code.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        right.addWidget(code)
        pic = QtWidgets.QLabel(); pic.setAlignment(QtCore.Qt.AlignCenter); pic.setMinimumHeight(240)
        pic.setContextMenuPolicy(QtCore.Qt.ActionsContextMenu)
        act_copy_pic = QtGui.QAction(tr("Copy image"), pic); pic.addAction(act_copy_pic)
        right.addWidget(pic, 2)
        info = QtWidgets.QPlainTextEdit(); info.setReadOnly(True); info.setMaximumHeight(150)
        right.addWidget(info)
        timer = QtCore.QTimer(dlg); timer.setSingleShot(True); timer.setInterval(250)
        st = {"op": None, "specs": [], "widgets": {}, "sources": {}, "result": None,
              "sample": None, "error": None, "image": None, "history": [], "script": "",
              "prefer_image": bool(prefer_image), "csv": {}, "column_widgets": {},
              "data_check": None}

        column_labels = {"part": "part ID", "operator": "operator",
                         "value": "measured value"}

        def mapping_key(signature):
            return "input_assign/%s/%s" % (st["op"], signature)

        def update_data_check():
            if st["op"] != "msa_gauge_rr" or not st["csv"]:
                return ""
            mapping = {p: w.currentText() for p, w in st["column_widgets"].items()}
            try:
                text_ = gauge_rr_data_check(st["csv"]["table"], mapping)
            except ValueError as e:
                text_ = str(e)
            st["data_check"].setText(text_)
            return text_

        def load_csv(path, input_name="table"):
            table = csv_table(path)
            signature = csv_header_signature(table)
            saved = _settings().value(mapping_key(signature), "")
            try:
                saved = json.loads(saved) if saved else {}
            except (TypeError, ValueError):
                saved = {}
            if not isinstance(saved, dict):
                _log_soft_failure("ignored invalid saved CSV column mapping",
                                  ValueError("expected an object, got %s" % type(saved).__name__))
                saved = {}
            else:
                saved = {key: value for key, value in saved.items()
                         if isinstance(key, str) and isinstance(value, str)}
            st["csv"] = {"path": os.path.abspath(path), "name": os.path.basename(path),
                         "table": table, "signature": signature, "input": input_name}
            source = st["sources"].get(input_name)
            if source is not None:
                source.blockSignals(True)
                source.setCurrentIndex(LEDGER_SOURCES.index("CSV file…"))
                source.blockSignals(False)
            for p, w in st["column_widgets"].items():
                w.blockSignals(True); w.clear(); w.addItems(list(table))
                choice = saved.get(p) if saved.get(p) in table else (p if p in table else None)
                if choice is not None:
                    w.setCurrentText(choice)
                w.blockSignals(False)
            label = st.get("csv_label")
            if label is not None:
                label.setText("%s — %d rows" % (os.path.basename(path), len(next(iter(table.values())))))
            update_data_check()
            return table

        def choose_csv(input_name):
            path, _ = QtWidgets.QFileDialog.getOpenFileName(dlg, tr("Open CSV table"), "",
                                                            "CSV (*.csv)")
            if path:
                load_csv(path, input_name)

        def fill_list():
            q = search.text().strip()
            hits = [n for n in names if q.lower() in n.lower()] if q else names
            if q and not hits:
                try:                                    # 名前に無ければ説明文から探す(和文も可)
                    hits = [h["name"] for h in opassist.find(q, limit=40) if h.get("name") in names]
                except Exception:                       # noqa: BLE001 — 検索は補助
                    hits = []
            op_list.clear(); op_list.addItems(hits)

        def widget_for(spec):
            kind, d = spec.get("kind"), spec.get("default")
            form_ = (spec.get("container") or {}).get("form", "scalar")
            if kind == "bool" and form_ == "scalar":
                w = QtWidgets.QCheckBox(); w.setChecked(bool(d)); w.toggled.connect(lambda _=0: changed())
                return w
            if kind == "choice":
                w = QtWidgets.QComboBox(); w.addItems([str(c) for c in spec.get("choices") or []])
                if d is not None and str(d) in [str(c) for c in spec.get("choices") or []]:
                    w.setCurrentText(str(d))
                w.currentIndexChanged.connect(lambda _=0: changed())
                return w
            if kind == "int" and form_ == "scalar" and isinstance(d, int):
                w = QtWidgets.QSpinBox(); w.setRange(-10 ** 9, 10 ** 9); w.setValue(int(d))
                w.valueChanged.connect(lambda _=0: changed())
                return w
            # 既定値が nan / inf の引数(「指定なし」の印)は数の箱に入らないので行入力にする
            if kind == "number" and form_ == "scalar" and isinstance(d, float) and math.isfinite(d):
                w = QtWidgets.QDoubleSpinBox()
                mag = abs(d)
                dec = 3 if mag == 0 or mag >= 0.1 else min(10, int(-np.floor(np.log10(mag))) + 3)
                w.setDecimals(dec); w.setRange(-1e12, 1e12); w.setValue(d)
                w.setSingleStep(10.0 ** (-dec + 1) if mag < 0.1 and mag > 0 else max(abs(d) * 0.1, 0.1))
                w.valueChanged.connect(lambda _=0: changed())
                return w
            w = QtWidgets.QLineEdit()
            w.setPlaceholderText("None" if d is None else repr(d))
            if spec.get("required"):
                w.setPlaceholderText(tr("required"))
            w.editingFinished.connect(changed)
            return w

        def value_of(spec, w):
            if isinstance(w, QtWidgets.QCheckBox):
                return w.isChecked()
            if isinstance(w, QtWidgets.QComboBox):
                ch = spec.get("choices") or []
                return ch[w.currentIndex()] if 0 <= w.currentIndex() < len(ch) else None
            if isinstance(w, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
                return w.value()
            if w.text().strip() == SAMPLE_TOKEN and st["sample"] is not None:
                return (st["sample"][1] or {}).get(spec["name"], spec.get("default"))
            return parse_ledger_param(spec, w.text())

        def select(name):
            if name not in names:
                return False
            while form.rowCount():
                form.removeRow(0)
            # 直前の結果は消さない —— 別の op の入力に「直前の結果」として渡せる(op を繋ぐ)
            st.update(op=name, specs=opassist.param_spec(name), widgets={}, sources={},
                      sample=None, error=None, csv={}, column_widgets={}, data_check=None)
            try:
                first = opassist._note_first_line(name)
            except Exception:                           # noqa: BLE001
                first = ""
            title.setText("<b>%s</b> — %s" % (name, _h.escape(first or "")))
            for spec in st["specs"]:
                if spec.get("kind") == "data":
                    srcs = QtWidgets.QComboBox()
                    for s_ in LEDGER_SOURCES:
                        if s_ == "CSV file…" and spec.get("sort") != "table":
                            continue
                        srcs.addItem(tr(s_), s_)
                    if st["prefer_image"] and spec.get("sort") in _IMAGE_SORTS:
                        srcs.setCurrentIndex(LEDGER_SOURCES.index("current image"))   # 結果 → op
                    srcs.currentIndexChanged.connect(lambda _=0: changed())
                    srcs.currentIndexChanged.connect(
                        lambda _=0, s=spec, w=srcs: choose_csv(s["name"])
                        if w.currentData() == "CSV file…" else None)
                    st["sources"][spec["name"]] = srcs
                    form.addRow("%s  [%s]" % (spec["name"], spec.get("sort")), srcs)
                else:
                    w = widget_for(spec)
                    if spec.get("doc"):
                        w.setToolTip(spec["doc"])
                    st["widgets"][spec["name"]] = w
                    form.addRow(spec["name"] + (" *" if spec.get("required") else ""), w)
            table_input = next((s for s in st["specs"]
                                if s.get("kind") == "data" and s.get("sort") == "table"), None)
            if table_input and name == "msa_gauge_rr":
                csv_label = QtWidgets.QLabel(tr("No CSV selected")); st["csv_label"] = csv_label
                form.addRow(tr("Input table"), csv_label)
                for p in ("part", "operator", "value"):
                    old = st["widgets"].get(p)
                    if old is not None:
                        form.removeRow(old)
                    w = QtWidgets.QComboBox(); w.currentIndexChanged.connect(lambda _=0: update_data_check())
                    st["widgets"][p] = w; st["column_widgets"][p] = w
                    form.addRow("%s / %s" % (p, tr(column_labels[p])), w)
                check = QtWidgets.QLabel(); check.setWordWrap(True); st["data_check"] = check
                form.addRow(tr("Data check"), check)
            # 必須の引数は見本の値で埋めておく(空欄のまま押すと TypeError しか出ない)
            try:
                st["sample"] = opassist.sample_input(name)
            except Exception as e:                      # noqa: BLE001
                st["sample"] = None; st["error"] = "no sample input: %s" % truncate(e, 120)
            if st["sample"] is not None:
                for k, v in (st["sample"][1] or {}).items():
                    w = st["widgets"].get(k)
                    if isinstance(w, QtWidgets.QLineEdit) and not w.text():
                        if isinstance(v, (str, int, float, bool)) or v is None or (
                                isinstance(v, (tuple, list)) and all(np.isscalar(x) for x in v)):
                            w.setText(v if isinstance(v, str) else repr(v))
                        else:
                            # 行列・辞書のような見本は文字にすると読み戻せない
                            # (3x3 の K が array([[…]]) になって ValueError だった)→ 印で持つ
                            w.setText(SAMPLE_TOKEN)
                            w.setToolTip((w.toolTip() + chr(10) if w.toolTip() else "")
                                         + tr("sample value: ") + _describe_value(v))
            code.setPlainText(""); info.setPlainText(""); pic.clear()
            items = op_list.findItems(name, QtCore.Qt.MatchExactly)
            if items:
                op_list.setCurrentItem(items[0])
            return True

        def gather():
            """(データ, 名前, 引数, 入手元, 見本から取った引数) を集める。読めない値は ValueError。"""
            data, dnames, kwargs, prov, from_sample = [], [], {}, [], set()
            samples = list(st["sample"][0]) if st["sample"] is not None else []
            di = 0
            for spec in st["specs"]:
                if spec.get("kind") == "data":
                    src = st["sources"][spec["name"]].currentData()
                    if src == "CSV file…":
                        if not st["csv"] or st["csv"].get("input") != spec["name"]:
                            raise ValueError("%s: select a CSV file" % spec["name"])
                        v = st["csv"]["table"]
                        data.append(v); dnames.append("table"); prov.append((spec["name"], "csv"))
                    elif src == "current image":
                        v = state.get("raw")
                        if not isinstance(v, np.ndarray):
                            raise ValueError(tr("No current image — open one or use the sample"))
                        if spec.get("sort") not in _IMAGE_SORTS:
                            raise ValueError("%s [%s]: the current image is not a %s"
                                             % (spec["name"], spec.get("sort"), spec.get("sort")))
                        data.append(v); dnames.append("img"); prov.append((spec["name"], "image"))
                    elif src == "last result":
                        if st["result"] is None:
                            raise ValueError(tr("No result yet — run once first"))
                        data.append(st["result"]); dnames.append("result")
                        prov.append((spec["name"], "result"))
                    else:
                        if di >= len(samples):
                            raise ValueError("%s: no synthetic sample for type %s"
                                             % (spec["name"], spec.get("sort")))
                        data.append(samples[di]); dnames.append(spec["name"])
                        prov.append((spec["name"], "sample"))
                    di += 1
                    continue
                w = st["widgets"][spec["name"]]
                v = w.currentText() if spec["name"] in st["column_widgets"] else value_of(spec, w)
                if spec.get("required") and v is None:
                    raise ValueError("%s: %s" % (spec["name"], tr("required")))
                if isinstance(w, QtWidgets.QLineEdit) and w.text().strip() == SAMPLE_TOKEN:
                    from_sample.add(spec["name"])
                if from_sample.intersection([spec["name"]]) or _differs(v, spec.get("default")) \
                        or spec.get("required"):
                    kwargs[spec["name"]] = v
            return data, dnames, kwargs, prov, from_sample

        def _differs(a, b):
            try:
                return bool(a != b) if not isinstance(a, np.ndarray) else True
            except Exception:                           # noqa: BLE001 — 比べられない値は「違う」
                return True

        def run():
            if not st["op"]:
                return None
            try:
                if st["csv"] and st["op"] == "msa_gauge_rr":
                    mapping = {p: w.currentText() for p, w in st["column_widgets"].items()}
                    check_text = gauge_rr_data_check(st["csv"]["table"], mapping)
                    st["data_check"].setText(check_text)
                    _write_settings({mapping_key(st["csv"]["signature"]):
                                     json.dumps(mapping, ensure_ascii=False, sort_keys=True)},
                                    what="CSV column mapping")
                data, dnames, kwargs, prov, from_sample = gather()
                st["script"] = ledger_script(st["op"], prov, kwargs, from_sample,
                                             image_path=state.get("image_path"),
                                             csv_path=st["csv"].get("path") if st["csv"] else None)
                code.setPlainText(st["script"])
                out, sec = run_ledger_op(st["op"], data, kwargs)
            except Exception as e:                      # noqa: BLE001 — 何が悪いかを窓に出す
                st["error"] = "%s: %s" % (type(e).__name__, e)
                info.setPlainText(st["error"]); pic.clear()
                # The runner already shows this error in its own window.  Keep the
                # structured Problems entry, but do not open a second modal dialog.
                report_error("Run ledger op", e, op_name=st["op"],
                             inputs=locals().get("data"), show_modal=False)
                return None
            st["result"], st["error"] = out, None
            st["history"].append(st["script"])
            d = inspect_result(out)
            txt = format_inspection(d)
            img = None
            if isinstance(out, np.ndarray) and out.dtype.kind in "biuf" and (
                    out.ndim == 2 or (out.ndim == 3 and out.shape[2] == 3)):
                img, note = np.clip(np.nan_to_num(out.astype(np.float64)), 0, 1), ""
                # 空の 2-D 結果(例: 星が無い像の star_detect → (0, 2))は直接呼べば素通りする —— 窓だけが min() で落ちていた(2026-10-04、台帳 1,881 本で
                # 60 本抽出の門が star_detect を引いて発覚)。空なら伸縮せず、そのまま。
                if out.ndim == 2 and out.size > 0 and (out.min() < 0 or out.max() > 1):
                    lo, hi = float(np.nanmin(out)), float(np.nanmax(out))
                    img = (np.nan_to_num(out.astype(np.float64)) - lo) / ((hi - lo) or 1.0)
                    note = tr("values [%s, %s] stretched to [0, 1] for display") % (fmt_num(lo, 4), fmt_num(hi, 4))
            else:
                p = result_preview(out)
                note = p["note"] if p else ""
                img = p.get("image") if p else None
            info.setPlainText(("%.3f s\n" % sec) + txt + ("\n\nPreview: " + note if note else ""))
            st["image"] = img
            if img is not None:
                qi = _to_qimage(img, QtGui)
                if qi is not None:
                    pm = QtGui.QPixmap.fromImage(qi)
                    pic.setPixmap(pm.scaled(max(pic.width(), 320), max(pic.height(), 240),
                                            QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
            else:
                pic.setText(tr("Nothing to draw — see the text below"))
            return out

        def changed():
            if auto.isChecked():
                timer.start()

        def copy_code():
            QtWidgets.QApplication.clipboard().setText(code.toPlainText())

        def session_script():
            """成功した実行を順に 1 本のスクリプトへ(import は 1 回だけ)。"""
            doc = ""
            for sc in st["history"]:
                doc, _ = merge_script_into(doc, len(doc), sc)
            return doc

        def insert_into_editor(text=None):
            t = text if text is not None else code.toPlainText()
            if t.strip():
                return insert_code_into_editor(t, "%s.py" % (st["op"] or "ledger"))
            return None

        def copy_pic():
            if st["image"] is not None:
                qi = _to_qimage(st["image"], QtGui)
                if qi is not None:
                    QtWidgets.QApplication.clipboard().setImage(qi)

        timer.timeout.connect(run)
        search.textChanged.connect(lambda _=0: fill_list())
        op_list.currentTextChanged.connect(lambda n: n and n != st["op"] and select(n))
        b_run.clicked.connect(lambda _=False: run())
        b_copy.clicked.connect(lambda _=False: copy_code())
        b_insert.clicked.connect(lambda _=False: insert_into_editor())
        b_session.clicked.connect(lambda _=False: insert_into_editor(session_script()))
        act_copy_pic.triggered.connect(lambda _=False: copy_pic())
        fill_list()
        if op:
            search.setText(op)
            select(op)
        dlg._state = st; dlg._select = select; dlg._run = run; dlg._search = search
        dlg._op_list = op_list; dlg._auto = auto; dlg._code = code; dlg._info = info; dlg._pic = pic
        dlg._timer = timer
        dlg._load_csv = load_csv; dlg._update_data_check = update_data_check
        dlg._insert = insert_into_editor; dlg._session_script = session_script
        dlg.resize(1100, 760); dlg.show()
        win._last_ledger_runner = dlg
        return dlg
    act_ledger_run.triggered.connect(lambda _=False: open_ledger_runner())
    win._open_ledger_runner = open_ledger_runner

    try:                                     # restore the remembered language
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            # 保存が無ければ(初回)OS の言語。英語以外に決まると apply_language がそれを設定に書き込む(以後は OS が変わっても追従しない)
            _lang = _startup_language(_settings().value("lang"), QtCore.QLocale.system().name())
            if _lang in LANGUAGES and _lang != "en":
                apply_language(_lang)
    except Exception:
        pass

    win._panel_buttons = {                       # panel buttons -> the panel menus (studio_panels); a name the window
        "program": {"run": c_run, "continue": c_cont, "step": c_step, "reset": c_reset, "apply": c_apply, "sync": c_sync},
        "variables": {"display_new": v_disp, "display_here": v_here, "watch_remove": w_del},
        "ab": {"restore": ab_restore, "adopt": ab_adopt, "keep": ab_keep},       # has in win._actions = that QAction
        "operators": {"insert": b_insert, "run_once": b_run_once, "help": b_help},
        "pipeline": {"remove": b_rm, "move_up": b_up, "move_down": b_dn, "reset": b_reset, "step": b_step,
                     "run_all": b_runall, "open_pipeline": b_openp, "save_pipeline": b_savep, "export": b_export},
        "graphics_1": {"open_image": b_load, "demo": b_demo, "save_result": b_save, "zoom_in": b_zin,
                       "zoom_out": b_zout, "fit": b_fit, "actual_size": b_11}}
    for _lab in (readout, win._img_info, op_param, stage_detail):   # D121: figures and signatures keep the code face;
        _lab.setProperty("figures", True)                           # every other hint label is a sentence (UI face)
    win._panel_strips = {                        # each panel's tool strip: (its row of buttons, what it stands beside;
        "program": (crow, None), "operators": (oprow, None), "pipeline": (erow, None, xrow),   # None = the whole
        # panel; a third: rows whose buttons join the strip as more groups - the Pipeline's Export & I/O)
        "variables": (vrow, None), "ab": (_abbtn, None), "graphics_1": (itop, view)}
    studio_panels.install(win, tr, _settings)   # panel bar + title bands + first-run arrangement (image + code)
    menu_panels.addSeparator()
    menu_panels.addAction(act_params_window)    # D87: Window ▸ Panels ▸ Parameters… (keep Window grouped)
    studio_theme.watch_code_fonts(QtWidgets.QApplication.instance())   # dialogs / editor tabs built later
    win._brand_follow = studio_panels.follow_progress(      # runs / batches; D99: how the run really ended
        win._brand, run_progress, run_status, outcome=lambda: getattr(win, "_run_outcome", "done"))
    apply_theme(save=False)                  # scheme + density on every widget built above (2026-11-12)
    # Default (factory) panel layout — captured before any saved layout is applied,
    # so "Reset panel layout" always has somewhere to go back to.
    win._default_state = win.saveState()
    _restore_work_layout = False
    _restored_dock_state = False
    try:
        _saved_work_layout = _settings().value("studio/work_mode_layout")
        if _saved_work_layout:
            win._layout_state = studio_layout.from_json(str(_saved_work_layout))
            _restore_work_layout = True
    except (TypeError, ValueError) as exc:
        win._layout_state = studio_panels.initial_state()
        _log_soft_failure("could not restore work-mode layout", exc)
    try:                                     # restore the user's remembered geometry + layout
        if studio_panels.persist_enabled():
            # Only a saved dock layout of the SAME layout version is reused (studio_panels.LAYOUT_VERSION);
            # a blob restoreState refuses, or one that hides every main panel, leaves the first-run
            # arrangement (2026-11-12).
            _restored_dock_state = studio_panels.restore_layout(win, _settings(), dock_layout_usable)
    except Exception as _e:                  # noqa: BLE001 - a broken store must not stop the window
        _log_soft_failure("could not restore the saved panel layout", _e)
    win.first_layout_pending = not _restored_dock_state     # 保存済みの dock 配置を使った起動では比を触らない
    if _restore_work_layout:
        win._apply_layout_state()
    try:
        gsub.showMaximized()                 # the primary graphics window fills the workspace
    except Exception:
        pass

    # -- compact icon buttons (the user asked for icons, not words) ----------- #
    # Give every push-button a themed icon (icon + short label) so the toolbars read
    # as an IDE, not a wall of text. Icons come from the Qt style (no asset files).
    _sty = win.style(); _SP = QtWidgets.QStyle
    _icon_for = [
        ("open image", _SP.SP_DialogOpenButton), ("open pipeline", _SP.SP_DialogOpenButton),
        ("load frame", _SP.SP_DialogOpenButton), ("load image", _SP.SP_DialogOpenButton),
        ("save result", _SP.SP_DialogSaveButton), ("save pipeline", _SP.SP_DialogSaveButton),
        ("synthetic demo", _SP.SP_FileDialogContentsView), ("demo", _SP.SP_FileDialogContentsView),
        ("run all", _SP.SP_MediaPlay), ("run (timed)", _SP.SP_MediaPlay), ("run once", _SP.SP_MediaPlay),
        ("run", _SP.SP_MediaPlay), ("step", _SP.SP_MediaSeekForward), ("reset", _SP.SP_MediaSkipBackward),
        ("↑ up", _SP.SP_ArrowUp), ("↓ down", _SP.SP_ArrowDown), ("remove", _SP.SP_TrashIcon),
        ("help", _SP.SP_MessageBoxQuestion), ("browse with code", _SP.SP_DirOpenIcon),
        ("export", _SP.SP_FileDialogDetailedView), ("apply", _SP.SP_DialogApplyButton),
        ("sync", _SP.SP_BrowserReload), ("3d surface", _SP.SP_FileDialogInfoView),
        ("insert", _SP.SP_ArrowRight), ("display → new", _SP.SP_FileDialogNewFolder),
        ("display → main", _SP.SP_DesktopIcon), ("zoom +", _SP.SP_ArrowUp),
        ("zoom −", _SP.SP_ArrowDown), ("fit", _SP.SP_BrowserReload),
    ]
    for _b in win.findChildren(QtWidgets.QPushButton):
        _t = _b.text().lower()
        for _kw, _sp in _icon_for:
            if _kw in _t:
                try:
                    _b.setIcon(_sty.standardIcon(_sp))   # icon + keep the label (findable)
                    _b.setCursor(QtCore.Qt.PointingHandCursor)
                except Exception:
                    pass
                break

    # ★2026-11-13 Program 欄の Python のモード(studio_pymode)。差し込み口は win._pymode だけ。
    import studio_pymode

    def _pm_show_value(v):
        state["worker_result"] = v
        show_result(refresh_rows=False)

    def _pm_show_panel(name):
        try:
            win._layout_state = studio_layout.set_override(win._layout_state, name, visible=True, collapsed=False)
            _apply_layout_state(); win._docks[name].show(); win._docks[name].raise_(); _save_layout_state()
        except Exception as exc:                          # noqa: BLE001
            _log_soft_failure("could not show the %s panel" % name, exc)
    # ★2026-11-13: Program 欄がどちらの書き方か(パイプライン / Python)を、パネルの題と窓の下の状態の帯にも出す。
    #   パネルの題の帯に状態を並べる側は、ここ(_pm_panel_title)で受け取る文字列か win._pymode.mode_title() を使う。
    _mode_status = QtWidgets.QLabel()
    _mode_status.setObjectName("program_mode_status")
    win.statusBar().addPermanentWidget(_mode_status)
    win._mode_status = _mode_status

    def _pm_status_mode(text):
        _mode_status.setText(text)

    _PROGRAM_TITLES = ("Program (code)", "Program (code) — Python", "Program (code) — Pipeline")

    def _pm_panel_title(en_title):
        """Program のパネルの題を「Program (code) — Python / Pipeline」にする(英語の原文を言語の表に登録し直す)。"""
        entry = {dock_code: ("wtitle", en_title)}
        for obj, (kind, en) in list(win._label_en.items()):   # 表示メニューの「このパネルを出す」も同じ名前で呼ぶ
            if kind == "text" and en in _PROGRAM_TITLES:
                entry[obj] = (kind, en_title)
        win._label_en.update(entry)
        _apply_labels(entry)

    # F5 の説明(実行の入口)もモードに合わせる: Python のモードでは F5 / Ctrl+R / Ctrl+Return は Python として走る
    _RUN_PY_EN = ((act_runall, "Run as Python", "Run the Program text as Python. Also F5 or Ctrl+R from any panel"),
                  (act_dbg_run, "Run as Python (F5 / Ctrl+R)",
                   "Run the Program text as Python (debugger Run); when stopped at a breakpoint: continue"),
                  (b_runall, None, "Run the Program text as Python (Ctrl+Enter)"))
    _run_base = {}

    def _pm_run_hints(py):
        """実行の入口(Run all・F5 の動作・Ctrl+Return のボタン)の名前と説明を Program 欄のモードに合わせる。英語の
        原文を言語の表に登録し直す(言語を切り替えても今のモードの文が訳される)。パイプラインの側は元の文に戻す。"""
        if not _run_base:
            for obj, _text, _tip in _RUN_PY_EN:
                _run_base[obj] = (win._label_en.get(obj), win._tt_en.get(obj))
        labels, tips = {}, {}
        for obj, text_py, tip_py in _RUN_PY_EN:
            base_label, base_tip = _run_base[obj]
            if base_label is not None:
                labels[obj] = win._label_en[obj] = (base_label[0], text_py) if (py and text_py) else base_label
            if base_tip is not None:
                tips[obj] = win._tt_en[obj] = tip_py if py else base_tip
        _apply_labels(labels)
        _apply_tooltips(tips)
        _keymap = getattr(win, "_keymap", None)
        if _keymap is not None:                                # D123: モードで文を戻した後も、帯は名前 — 効果 (キー)
            import studio_keymap as _keymap_text
            act_runall.setToolTip(_keymap_text.tooltip_text(
                act_runall.text().replace("&", "").replace("…", ""), act_runall.statusTip(),
                _keymap.keymap.keys("run_all")))

    def _pm_first_steps(py):
        """起動時の案内(最初の 3 手)を Program 欄のモードに合わせる: Python のモードでは「F5 で例を実行」、
        パイプラインのモードでは今までの「サンプルを開く → op を足す → 実行」。英語の原文を言語の表に登録し直す
        (言語を切り替えても、今のモードの文が訳される)。"""
        texts = FIRST_STEPS_PYTHON if py else FIRST_STEPS_PIPELINE
        labels, tips = {}, {}
        for lab, en in zip(win._first_steps_labels, texts):
            labels[lab] = win._label_en[lab] = ("text", en)
            tips[lab] = win._tt_en[lab] = en
        _apply_labels(labels)
        _apply_tooltips(tips)
    studio_pymode.install(win, {
        "first_steps": _pm_first_steps,
        "set_panel_title": _pm_panel_title, "status_mode": _pm_status_mode, "run_hints": _pm_run_hints,
        "confirm_action": lambda t_, x_, a_: confirm_action(win, t_, x_, a_),
        "generated_text": _generated_program_text,
        "on_text_document": lambda d_: d_.contentsChanged.connect(_syntax_timer.start),
        "sync_undo_actions": _sync_undo_actions,
        "tr": tr, "lang": lambda: _UI_LANG.get("code", "en"), "flash": flash, "settings": _settings,
        "edit": code_edit, "status": code_status, "code_layout": cvl,
        "pipeline_buttons": (c_run, c_cont, c_step, c_reset, c_apply, c_sync),
        "model": model, "state": state, "show_value": _pm_show_value, "stage_list": stage_list,
        "dock_vars": dock_vars, "refresh_problems": _refresh_problems_only, "check": check_program_syntax,
        "sync_program": lambda: sync_program(force=True), "pipeline_text": program_text_from_model,
        "project_root": lambda: (win._project["root"]() if getattr(win, "_project", None) else None),
        "proj_path": _proj_path, "set_title": _set_title, "show_panel": _pm_show_panel,
        "report_error": lambda t_, x_: report_error(t_, x_), "demo_image": demo_image,
        "act": _act, "menus": win._menus, "actions": win._actions, "palette_words": PALETTE_WORDS,
    }, start_mode=start_mode)
    # 2026-11-15 (integration of the look branch): the Python mode was built after the scheme / density pass.
    # Its popups and the variables' message speak the scheme's roles (filled again on each switch), and the
    # pass runs again so its rows, gaps and code font come from the one table too.
    for _pop in win.findChildren(QtWidgets.QFrame, "pyeditCompletionPopup"):
        _themed_style(_pop, "#pyeditCompletionPopup {{ background: {editor}; border: 1px solid {muted}; }}"
                            "QListWidget {{ background: {editor}; color: {text}; border: 0; }}"
                            "QLabel {{ background: {curline}; color: {text}; }}")
    for _tip in win.findChildren(QtWidgets.QFrame, "pyeditSignatureTip"):
        _themed_style(_tip, "#pyeditSignatureTip {{ background: {curline}; border: 1px solid {muted}; }}"
                            "QLabel {{ color: {text}; }}")
    import studio_pyedit_vars_qt as _pvq
    for _vp in win.findChildren(_pvq.VariablesPanel):
        _themed_style(_vp.message, "color: {err}; font-weight: bold;")
    apply_theme(save=False)
    # ---- キーの割り当て(利用者が決められるショートカット)。studio_keymap_qt が後付けする(キーの枝 WIRING.txt 1 章。
    #      2026-11-15 統合: F1 は初回の枝の selected_help をそのまま help_here に使う = studio_keymap.ADOPTED) ----
    import studio_keymap_qt as _kq
    win._keymap = _kq.install(win, settings=_settings, tr=tr, lang=lambda: _UI_LANG.get("code", "en"),
                              palette_words=PALETTE_WORDS, model=model)
    _quiesce_runs = win.quiesce

    def _quiesce_all(timeout_ms=5000):
        try:
            win._pymode.shutdown()
        except Exception as exc:                          # noqa: BLE001
            _log_soft_failure("could not stop the Python program before close", exc)
        return _quiesce_runs(timeout_ms)
    win.quiesce = _quiesce_all
    refresh_stage_list(); show_result()      # refresh_stage_list syncs the knob panel
    state["dirty"] = False                   # a freshly-built window has nothing to lose
    state["renders"] = 0
    studio_theme.release_layout_item_wrappers()   # the build put filled layouts together (studio_theme.LayoutEntry)
    return win, model


_USAGE = """usage: fullseye-studio [-h] [--version] [--install-shortcuts [--desktop] | --remove-shortcuts]

Fullseye Studio - an HDevelop-style IDE for the operator library (PySide6).
Runs the GUI. On a machine without a display set QT_QPA_PLATFORM=offscreen
(headless smoke) or use the CLI: fullseye --help.

  --install-shortcuts   add 'Fullseye Studio' to the Start menu (Windows) / application
                        menu (Linux); runs without a console window. Safe to repeat.
  --desktop             with --install-shortcuts: also put a shortcut on the desktop
  --remove-shortcuts    remove what --install-shortcuts created
"""


def _install_qt_message_handler(QtCore):
    """Make the missing-font Qt warning useful and quiet / Qt のフォント警告を一行に整える。"""
    state = {"missing_fonts": False}

    def _handler(_mode, _context, message):
        text = str(message)
        if "QFontDatabase: Cannot find font directory" in text:
            if not state["missing_fonts"]:
                sys.stderr.write("fullseye-studio: Qt font files are unavailable; using system fonts and continuing.\n")
                state["missing_fonts"] = True
            return
        if state["missing_fonts"] and text.strip() == "Note that Qt no longer ships fonts.":
            return
        sys.stderr.write(text + "\n")

    QtCore.qInstallMessageHandler(_handler)
    return _handler


def main(argv=None) -> int:
    # ★2026-09-20(GenSpark 第 43 報 N154): `fullseye-studio --help` が表示の無い Linux で SIGABRT。QApplication
    #   を作る前に --help / --version を答え、表示が無ければ Qt を起こさず 1 文で止まる(abort は説明にならない)。
    argv = list(sys.argv[1:] if argv is None else argv)
    # 普通の最初の起動だけ、Studio 自身もメニュー登録の入口にする。明示した
    # install/remove はそれぞれの CLI が扱う(特に remove の直前に作り直さない)。
    if "--install-shortcuts" not in argv and "--remove-shortcuts" not in argv:
        try:
            from fullseye import shortcuts as _shortcuts
            _shortcuts.auto_register_on_first_command()
        except Exception:       # noqa: BLE001 -- convenience only; Studio still starts
            pass
    # メニュー登録と同じ最初の通常起動では、GB 級になり得る導入を勝手に始めず、
    # 全部入りの明示コマンドを 1 行だけ示す。--help/--version/登録専用には出さない。
    if not argv:
        try:
            from fullseye import setup_cmd as _setup_cmd
            hint = _setup_cmd.full_install_hint(_setup_cmd.detect_lang())
            if hint:
                print(hint)
        except Exception:       # noqa: BLE001 -- a hint must never block Studio
            pass
    if any(a in ("-h", "--help") for a in argv):
        print(_USAGE, end="")
        return 0
    if "--version" in argv:
        print("fullseye-studio %s" % api.__version__)
        return 0
    _sc_flags = {"--install-shortcuts", "--remove-shortcuts", "--desktop"}
    if argv and set(argv) <= _sc_flags:
        if "--install-shortcuts" in argv and "--remove-shortcuts" in argv:
            print("fullseye-studio: --install-shortcuts and --remove-shortcuts cannot be used together", file=sys.stderr)
            return 2
        if "--desktop" in argv and "--install-shortcuts" not in argv:
            print("fullseye-studio: --desktop only goes with --install-shortcuts", file=sys.stderr)
            return 2
        from fullseye import shortcuts as _shortcuts
        return _shortcuts.run_cli("--install-shortcuts" in argv, desktop="--desktop" in argv)
    if argv:
        print(_USAGE + "fullseye-studio: unknown argument(s): %s" % " ".join(argv), file=sys.stderr)
        return 2
    if (sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")
            and not os.environ.get("QT_QPA_PLATFORM")):
        print("fullseye-studio: no display (DISPLAY / WAYLAND_DISPLAY unset) - Qt would abort. "
              "Set QT_QPA_PLATFORM=offscreen for a headless run, or use the CLI (fullseye --help).", file=sys.stderr)
        return 2
    import faulthandler
    import traceback
    try:
        from PySide6 import QtWidgets
    except (ImportError, OSError, UnicodeError) as e:
        from fullseye import startup_errors
        _msg = startup_errors.report(e, "Studio")
        if startup_errors.is_consoleless_windows():
            startup_errors.show_windows_message(_msg, "Fullseye Studio")
        return 1
    if sys.platform == "win32":
        # タスクバーで python のアイコンにまとめられず、Fullseye のアイコンで出るようにする
        # (fullseye.shortcuts.APP_ID と同じ綴り)。失敗しても起動は続ける。
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Fullseye.Studio")
        except Exception:
            pass
    # Crash log: pythonw has no console, so capture both C++/Qt segfaults (faulthandler)
    # and Python exceptions (excepthook) to studio_crash.log next to this file.
    _log = _crash_log_path()
    try:
        faulthandler.enable(open(_log, "w", encoding="utf-8"))
    except Exception:
        pass

    def _hook(t, v, tb):
        try:
            with open(_log, "a", encoding="utf-8") as fh:
                traceback.print_exception(t, v, tb, file=fh)
        except Exception:
            pass
        sys.__excepthook__(t, v, tb)
    sys.excepthook = _hook

    try:
        from PySide6 import QtCore
        _install_qt_message_handler(QtCore)
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        win, _ = build_window(start_mode="auto")   # 初回は設定に従う / honour the saved first-launch mode
        win.show()
        # M2: 最初の画面は同梱の coins。show 後に読んで状態欄との重なりを避ける。
        # Open the bundled coins sample after show() so the status widgets keep their layout.
        win._first_launch_scene()
        return app.exec()
    except (ImportError, OSError, UnicodeError) as exc:
        from fullseye import startup_errors
        _msg = startup_errors.report(exc, "Studio")
        try:
            _default_error(None, "Fullseye Studio", _msg)
        except Exception:
                 if startup_errors.is_consoleless_windows():
                     startup_errors.show_windows_message(_msg, "Fullseye Studio")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
