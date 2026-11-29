# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""studio_ask_qt — Fullseye Studio の「?」(AI に聞く)の窓(PySide6)。相談文と URL を作るのは ``studio_ask``。

本体を止めない窓(モードレス)。上から順に: 何について聞くか → 質問 → どの AI で聞くか → **下見**(これから渡す
相談文の全文) → 注記 → ボタン 2 つ(「相談文をコピー」「<AI> で開く」)。

守る事
------
* **Studio 自身は何も送らない**。窓を開く・文脈を変える・質問を打つ、のどれでも、外へは何も出ない(クリップボードにも
  触らない)。「相談文をコピー」はクリップボードへ写すだけ。「<AI> で開く」を押したときに初めて、利用者のブラウザが
  相談文をそのサービスへ渡す(:func:`_open_url`。口は :data:`OPEN_URL_HOOK` で差し替えられる)。
* **押す前に読める**: 下見には、コピーする文 = 渡す文の全文をいつも出す。ボタンが使うのは、下見に出したその文
  (押した瞬間に作り直さない)。URL に全部が入らないときは、入らない事を注記に出す。
* **その文脈の物だけを読む**: Program 欄の文面を読むのは「Program 欄の文面」を選んだときだけ。op の説明・エラーの文も同じ。
* Enter でボタンは押されない(質問の欄で Enter を押しても、外へは出ない)。

Studio(``studio.build_window``)は、文脈を読む口(選んでいる op・その説明・いまのエラー・Program 欄の文面)と ``tr`` を
``ctx`` に入れて渡す。画面の文は全部 ``tr`` を通す(英語が鍵。訳は ``studio_assets/i18n.json`` の ``strings``)。
"""
from __future__ import annotations

import os

from PySide6 import QtCore, QtGui, QtWidgets

import studio_ask as ask

#: URL を開く口。``None`` = 既定(:class:`QDesktopServices`)。試験は ``lambda url: True`` などに差し替える。
#: 戻り値は「開く事を頼めたか」。
OPEN_URL_HOOK = None

# ---- 画面の文(英語 = i18n.json の strings の鍵)。足したら UI_STRINGS にも並べる ----
S_TITLE = "Ask an AI"
S_LEAD = ("Hand a question to your own AI assistant, together with what Studio knows for certain, "
          "so that the assistant does not have to guess.")
S_ABOUT = "Ask about"
S_KIND_GENERAL = "A task (what you want to do)"
S_KIND_OP = "The selected operator: %s"
S_KIND_OP_NONE = "The selected operator (none is selected)"
S_KIND_ERROR = "The current error"
S_KIND_ERROR_NONE = "The current error (there is none)"
S_KIND_PROGRAM = "The text of the Program"
S_KIND_TIP = "What the question is about. An operator or an error can be chosen only while there is one"
S_QUESTION = "Question"
S_Q_PH_GENERAL = "Example: find fine scratches on a glossy metal part"
S_Q_PH_DEFAULT = "Leave empty to ask for an overview and how to fix it"
S_Q_TIP = "Your question, up to %d characters. It becomes part of the text below"
S_SERVICE = "Ask with"
S_SERVICE_TIP = "Ask with %s. Nothing goes there until you press the Open button"
S_PREVIEW = "This text will be handed over. Read it before you press a button"
S_PREVIEW_TIP = ("The whole text that is copied or handed to the AI service. "
                 "It follows what you choose and type above")
S_COPY = "Copy the question"
S_COPY_TIP = "Put the text above on the clipboard. Nothing leaves this machine"
S_OPEN = "Open in %s"
S_OPEN_TIP = ("Start your browser at %s with the text above as the question. "
              "This is the only step that hands it to the service")
S_CLOSE = "Close"
S_CLOSE_TIP = "Close this window. Nothing is sent"
S_NOTE = ("Studio itself sends nothing. Pressing Open in %s starts your browser, "
          "and the browser hands the text above to that service.")
S_NOTE_PROGRAM = "The text of the Program is included exactly as it is."
S_NOTE_CUT = ("A link cannot hold all of this text: it carries the pasted part only as far as it fits, and says "
              "where it was cut. To hand over all of it, copy the question and paste it into the assistant.")
S_NEED_QUESTION = "Write your question first."
S_NEED_PROGRAM = "The Program is empty."
S_COPIED = "Copied the question to the clipboard."
S_OPENED = "Asked your browser to open %s. If the question is not there, copy it and paste it."
S_OPEN_FAILED = "Could not start the browser. Copy the question and paste it into the assistant yourself."

#: この窓が ``tr`` に通す文の全部(試験が、UI の全言語の訳が在る事を確かめる)。
UI_STRINGS = (S_TITLE, S_LEAD, S_ABOUT, S_KIND_GENERAL, S_KIND_OP, S_KIND_OP_NONE, S_KIND_ERROR, S_KIND_ERROR_NONE,
              S_KIND_PROGRAM, S_KIND_TIP, S_QUESTION, S_Q_PH_GENERAL, S_Q_PH_DEFAULT, S_Q_TIP, S_SERVICE,
              S_SERVICE_TIP, S_PREVIEW, S_PREVIEW_TIP, S_COPY, S_COPY_TIP, S_OPEN, S_OPEN_TIP, S_CLOSE, S_CLOSE_TIP,
              S_NOTE, S_NOTE_PROGRAM, S_NOTE_CUT, S_NEED_QUESTION, S_NEED_PROGRAM, S_COPIED, S_OPENED, S_OPEN_FAILED)

#: 設定の鍵: 最後に選んだ AI(次に開いたときの既定)。
SERVICE_KEY = "ask/service"


def _open_url(url: str) -> bool:
    """*url* を利用者のブラウザで開くよう頼む。相談文が外へ出るのは、ここを通ったときだけ。

    画面の無い実行(``QT_QPA_PLATFORM=offscreen``。試験・煙試験)では、口を差し替えていない限り開かない。"""
    hook = OPEN_URL_HOOK
    if hook is not None:
        return bool(hook(url))
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    return bool(QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromEncoded(url.encode("ascii"))))


class AskDialog(QtWidgets.QDialog):
    """「AI に聞く」の窓。``ctx`` の鍵:

    * ``tr``(文 → 今の言語)、``lang``(() → UI の言語コード)
    * ``selected_op``(() → 選んでいる op の名前 / None)、``op_help``(名前 → 手元の説明の文)
    * ``current_error``(() → ``{"text": 文, "line": 行 / None}`` / None)
    * ``program``(() → ``(文面, "python" / "pipeline")``)
    * ``service`` / ``set_service``(最後に選んだ AI を覚える口。無くてもよい)
    * ``log``((文, 例外) → None。無くてもよい)
    """

    def __init__(self, parent, ctx):
        super().__init__(parent)
        self.setModal(False)                                    # 本体を止めない(開いたまま op を選び直せる)
        self._ctx = dict(ctx)
        self._tr = self._ctx.get("tr") or (lambda s: s)
        self._given = {"op": None, "error": None}               # 右クリックの入口が指した物(次に開くまで)
        self._found = {"op": None, "error": None}
        self._payload = {}                                      # いまの文脈の貼る文(build_prompt の引数)
        self._prompt = None                                     # 下見に出している相談文(無ければ None)
        self._message = ("",)                                   # 状態行: (英語の鍵, 埋める値 …)。言語を変えたら訳し直す

        lay = QtWidgets.QVBoxLayout(self)
        self.lead = QtWidgets.QLabel(); self.lead.setWordWrap(True)
        lay.addWidget(self.lead)
        form = QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        form.setLabelAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)     # 見出しを欄の高さの中央に
        self.kind_label = QtWidgets.QLabel()
        self.kind_box = QtWidgets.QComboBox()
        for kind in ask.KINDS:
            self.kind_box.addItem("", kind)
        self.kind_label.setBuddy(self.kind_box)
        form.addRow(self.kind_label, self.kind_box)
        self.question_label = QtWidgets.QLabel()
        self.question = QtWidgets.QLineEdit()
        self.question.setMaxLength(ask.QUESTION_MAX)
        self.question.setClearButtonEnabled(True)
        self.question_label.setBuddy(self.question)
        form.addRow(self.question_label, self.question)
        self.service_label = QtWidgets.QLabel()
        row = QtWidgets.QHBoxLayout()
        self.service_group = QtWidgets.QButtonGroup(self)
        self.service_buttons = {}
        for key, name, _home, _query in ask.SERVICES:
            b = QtWidgets.QRadioButton(name)                     # 製品の名前(訳さない)
            self.service_group.addButton(b)
            self.service_buttons[key] = b
            row.addWidget(b)
        row.addStretch(1)
        form.addRow(self.service_label, row)
        lay.addLayout(form)
        self.preview_label = QtWidgets.QLabel(); self.preview_label.setWordWrap(True)
        lay.addWidget(self.preview_label)
        self.preview = QtWidgets.QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setLineWrapMode(QtWidgets.QPlainTextEdit.WidgetWidth)
        self.preview_label.setBuddy(self.preview)
        lay.addWidget(self.preview, 1)
        self.note = QtWidgets.QLabel(); self.note.setWordWrap(True)
        self.note.setTextFormat(QtCore.Qt.PlainText)
        lay.addWidget(self.note)
        self.status = QtWidgets.QLabel(); self.status.setWordWrap(True)
        self.status.setTextFormat(QtCore.Qt.PlainText)
        self.status.setProperty("hint", True)
        lay.addWidget(self.status)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_copy = QtWidgets.QPushButton()
        self.btn_open = QtWidgets.QPushButton(); self.btn_open.setProperty("accent", True)
        self.btn_close = QtWidgets.QPushButton()
        for b in (self.btn_copy, self.btn_open, self.btn_close):
            b.setAutoDefault(False); b.setDefault(False)          # Enter でボタンは押されない(誤って外へ出さない)
        buttons.addWidget(self.btn_copy); buttons.addWidget(self.btn_open)
        buttons.addStretch(1); buttons.addWidget(self.btn_close)
        lay.addLayout(buttons)

        want = None
        try:
            want = self._ctx["service"]() if self._ctx.get("service") else None
        except Exception as exc:                               # noqa: BLE001 -- 設定が読めなくても窓は開く
            self._log("could not read the last AI service", exc)
        self.service_buttons.get(want, self.service_buttons[ask.SERVICES[0][0]]).setChecked(True)

        self.kind_box.currentIndexChanged.connect(self._on_kind_changed)
        self.question.textChanged.connect(lambda _t: self._update_preview())
        self.service_group.buttonToggled.connect(self._on_service_toggled)
        self.btn_copy.clicked.connect(self.copy_question)
        self.btn_open.clicked.connect(self.open_in_service)
        self.btn_close.clicked.connect(self.close)
        self.retranslate()

    # ------------------------------------------------------------------ #
    # 読み取り用の口(試験・Studio)                                          #
    # ------------------------------------------------------------------ #
    def kind(self) -> str:
        return self.kind_box.currentData() or ask.KINDS[0]

    def service(self) -> str:
        for key, b in self.service_buttons.items():
            if b.isChecked():
                return key
        return ask.SERVICES[0][0]

    def prompt(self):
        """下見に出している相談文(:class:`studio_ask.Prompt`)。作れないとき(質問が空 …)は ``None``。"""
        return self._prompt

    def kind_enabled(self, kind: str) -> bool:
        item = self.kind_box.model().item(self.kind_box.findData(kind))
        return bool(item is not None and item.isEnabled())

    # ------------------------------------------------------------------ #
    # 開く・読み直す                                                        #
    # ------------------------------------------------------------------ #
    def open_for(self, kind=None, *, op=None, error=None):
        """窓を出す。*kind* を渡すと、その文脈を選んだ状態で(選べないときは課題から)。*op* / *error* は右クリックの
        入口が指した物で、次に開くまでそれを使う(渡さなければ、選んでいる op・いまのエラーを Studio に聞く)。"""
        self._given = {"op": op or None, "error": dict(error) if error else None}
        self.refresh()
        if kind in ask.KINDS and self.kind_enabled(kind):
            self.kind_box.setCurrentIndex(self.kind_box.findData(kind))
        self._say("")
        self.show(); self.raise_(); self.activateWindow()
        self.question.setFocus()

    def refresh(self):
        """Studio の今の状態(選んでいる op・いまのエラー・文面)を読み直して、選べる文脈と下見を作り直す。"""
        self._found["op"] = self._given["op"] or self._call("selected_op")
        err = self._given["error"] or self._call("current_error")
        self._found["error"] = err if (isinstance(err, dict) and str(err.get("text") or "").strip()) else None
        self._label_kinds()
        if not self.kind_enabled(self.kind()):                   # 選んでいた文脈が無くなった(op の選択を外した …)
            self.kind_box.setCurrentIndex(self.kind_box.findData("general"))   # → _on_kind_changed が下見まで作る
            return
        self._gather()
        self._update_preview()

    def retranslate(self):
        """画面の文を今の言語で置き直す(作った時と、UI の言語を切り替えた時)。"""
        tr = self._tr
        self.setWindowTitle(tr(S_TITLE))
        self.lead.setText(tr(S_LEAD))
        self.kind_label.setText(tr(S_ABOUT))
        self.kind_box.setToolTip(tr(S_KIND_TIP))
        self.question_label.setText(tr(S_QUESTION))
        self.question.setToolTip(tr(S_Q_TIP) % ask.QUESTION_MAX)
        self.service_label.setText(tr(S_SERVICE))
        for key, name, _home, _query in ask.SERVICES:
            self.service_buttons[key].setToolTip(tr(S_SERVICE_TIP) % name)
        self.preview_label.setText(tr(S_PREVIEW))
        self.preview.setToolTip(tr(S_PREVIEW_TIP))
        self.btn_copy.setText(tr(S_COPY)); self.btn_copy.setToolTip(tr(S_COPY_TIP))
        self.btn_close.setText(tr(S_CLOSE)); self.btn_close.setToolTip(tr(S_CLOSE_TIP))
        self.refresh()
        self._show_message()

    def event(self, ev):
        # 本体で op を選び直して戻ってきた時に、選べる文脈と下見を今の状態に合わせる
        if ev.type() == QtCore.QEvent.WindowActivate:
            try:
                self.refresh()
            except Exception as exc:                           # noqa: BLE001 -- 読み直しの失敗で窓を壊さない
                self._log("could not refresh the Ask an AI window", exc)
        return super().event(ev)

    # ------------------------------------------------------------------ #
    # ボタン                                                               #
    # ------------------------------------------------------------------ #
    def copy_question(self):
        """下見の文をクリップボードへ写す(外へは出ない)。"""
        if self._prompt is None:
            return False
        QtWidgets.QApplication.clipboard().setText(str(self._prompt))
        self._say(S_COPIED)
        return True

    def open_in_service(self):
        """選んだ AI の、質問つきの URL を利用者のブラウザで開く。相談文が外へ出るのはここだけ。"""
        if self._prompt is None:
            return False
        key, name = self.service(), self._service_name()
        url = ask.ask_url(key, self._prompt)
        try:
            ok = _open_url(url)
        except Exception as exc:                               # noqa: BLE001 -- ブラウザを開けなくても窓は残す
            self._log("could not open the browser for Ask an AI", exc)
            ok = False
        if ok:
            self._say(S_OPENED, name)
        else:
            self._say(S_OPEN_FAILED)
        return ok

    # ------------------------------------------------------------------ #
    # 中身                                                                 #
    # ------------------------------------------------------------------ #
    def _log(self, what, exc):
        log = self._ctx.get("log")
        if log is not None:
            log(what, exc)

    def _call(self, name, *args):
        fn = self._ctx.get(name)
        if fn is None:
            return None
        try:
            return fn(*args)
        except Exception as exc:                               # noqa: BLE001 -- 文脈を読めなくても窓は開く
            self._log("Ask an AI could not read %s" % name, exc)
            return None

    def _lang(self) -> str:
        return str(self._call("lang") or "en")

    def _service_name(self) -> str:
        key = self.service()
        return next(name for k, name, _h, _q in ask.SERVICES if k == key)

    def _label_kinds(self):
        tr, model = self._tr, self.kind_box.model()
        op, err = self._found["op"], self._found["error"]
        texts = {"general": tr(S_KIND_GENERAL),
                 "op": (tr(S_KIND_OP) % op) if op else tr(S_KIND_OP_NONE),
                 "error": tr(S_KIND_ERROR) if err else tr(S_KIND_ERROR_NONE),
                 "program": tr(S_KIND_PROGRAM)}
        enabled = {"general": True, "op": bool(op), "error": bool(err), "program": True}
        blocked = self.kind_box.blockSignals(True)               # 文と可否を置くだけ(選択は変えない)
        try:
            for i in range(self.kind_box.count()):
                kind = self.kind_box.itemData(i)
                self.kind_box.setItemText(i, texts[kind])
                model.item(i).setEnabled(enabled[kind])
        finally:
            self.kind_box.blockSignals(blocked)

    def _gather(self):
        """いまの文脈に貼る文を Studio から読む。**その文脈の物だけ**(Program 欄の文面は ``program`` の時にだけ読む)。"""
        kind, payload = self.kind(), {}
        if kind == "op":
            name = self._found["op"]
            payload = {"op": name, "op_help": self._call("op_help", name) or ""}
        elif kind == "error":
            err = self._found["error"] or {}
            payload = {"error": err.get("text") or "", "line": err.get("line")}
        elif kind == "program":
            got = self._call("program") or ("", None)
            payload = {"program": got[0] or "", "syntax": got[1]}
        self._payload = payload

    def _on_kind_changed(self, _index=None):
        self._gather()
        self._say("")
        self._update_preview()

    def _on_service_toggled(self, button, checked):
        if not checked:
            return
        setter = self._ctx.get("set_service")
        if setter is not None:
            try:
                setter(self.service())
            except Exception as exc:                           # noqa: BLE001 -- 覚えられなくても使える
                self._log("could not remember the AI service", exc)
        self._update_preview()

    def _update_preview(self):
        """下見・注記・ボタンを、いまの文脈・質問・選んだ AI に合わせる。外へは何も出ない。"""
        tr, kind, name = self._tr, self.kind(), self._service_name()
        self.question.setPlaceholderText(tr(S_Q_PH_GENERAL if kind == "general" else S_Q_PH_DEFAULT))
        why = ""
        try:
            self._prompt = ask.build_prompt(kind, self._lang(), self.question.text(), **self._payload)
        except ask.AskError as exc:
            self._prompt = None
            why = tr(S_NEED_PROGRAM if exc.code == "program" else S_NEED_QUESTION)
        ok = self._prompt is not None
        text = str(self._prompt) if ok else why
        if self.preview.toPlainText() != text:
            self.preview.setPlainText(text)
        notes = [tr(S_NOTE) % name]
        if kind == "program":
            notes.append(tr(S_NOTE_PROGRAM))
        if ok and ask.url_text(self._prompt, self.service()) != text:
            notes.append(tr(S_NOTE_CUT))
        self.note.setText("\n".join(notes))
        self.btn_open.setText(tr(S_OPEN) % name)
        home = next(h for k, _n, h, _q in ask.SERVICES if k == self.service())
        self.btn_open.setToolTip(tr(S_OPEN_TIP) % home)
        self.btn_copy.setEnabled(ok); self.btn_open.setEnabled(ok)

    def _say(self, key, *args):
        self._message = (key,) + tuple(args)
        self._show_message()

    def _show_message(self):
        key, args = self._message[0], self._message[1:]
        text = (self._tr(key) % args if args else self._tr(key)) if key else ""
        self.status.setText(text)
        self.status.setVisible(bool(text))


def open_dialog(win, ctx, kind=None, *, op=None, error=None, prepare=None):
    """窓 *win* の「AI に聞く」の窓を出す(無ければ作る。1 つの窓を使い回す)。作った時だけ ``prepare(dlg)`` を呼ぶ
    (Studio が枠の色と、位置・大きさの記憶を付ける)。返すのはその窓。"""
    dlg = getattr(win, "_ask_dlg", None)
    if dlg is not None:
        try:
            dlg.isVisible()
        except RuntimeError:                                   # 閉じて消えていた
            dlg = None
    if dlg is None:
        dlg = AskDialog(win, ctx)
        if prepare is not None:
            prepare(dlg)
        win._ask_dlg = dlg
    dlg.open_for(kind, op=op, error=error)
    return dlg
