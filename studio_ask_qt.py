# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""studio_ask_qt — Fullseye Studio の「?」(AI に聞く)の窓(PySide6)。相談文と URL を作るのは ``studio_ask``。

本体を止めない窓(モードレス)。上から順に: 何について聞くか(+「読み直す」)→ 質問 → どの AI で聞くか → **下見**
(これから渡す相談文の全文) → 注記 → ボタン 2 つ(「相談文をコピー」「<AI> で開く」)。

守る事
------
* **Studio 自身は何も送らない**。窓を開く・文脈を変える・質問を打つ・読み直す、のどれでも、外へは何も出ない
  (クリップボードにも触らない)。「相談文をコピー」はクリップボードへ写すだけ。「<AI> で開く」を押したときに初めて、
  利用者のブラウザが開く(:func:`_open_url`。口は :data:`OPEN_URL_HOOK` で差し替えられる)。
* **下見に出ている文と、コピー・「開く」で渡る文は、常に同じ**(2026-11-30、公開前の独立レビュー M2・M4・M5)。
  文脈の中身(op・エラー・Program 欄の文面)を Studio から読むのは、次の時だけ。読んだら、下見も同時に変わる:

  1. 窓を開いた時(:meth:`AskDialog.open_for`)
  2. 「何について聞くか」を選び直した時
  3. 「読み直す」を押した時(:meth:`AskDialog.refresh`)
  4. UI の言語を切り替えた時(相談文の言語が変わるので、貼る文もその言語で読み直す)

  **窓が前に来ただけでは、何も読み直さない**。本体の側が変わっていれば(別の op を選んだ・エラーを直した・Program を
  書き足した)、その事を窓に 1 行で出すだけで、下見も渡る文も、読んだ時のまま。ボタンが使うのは下見に出したその文
  (押した瞬間に作り直さない)。
* **右クリックで指した対象は、その対象のまま**(op の一覧・Problems 欄の右クリックで開いた時)。窓には
  「右クリックで選んだ op「…」」のように名前を出す。次に開くか「読み直す」を押すまで、本体の選択に引きずられない。
* **リンクに入り切らない文は、切らずに、コピーして貼ってもらう**(同 S2): 相談文の全文が URL に収まらないとき
  (``studio_ask.link_for``。上限は OS ごと)、「開く」は相談文の全文をクリップボードへ写して、サービスの入口
  (質問なし)だけを開く。どちらになるかは、押す前に注記とボタンの名前で分かる。収まるときはクリップボードに触らない。
* **その文脈の物だけを読む**: Program 欄の文面を読むのは「Program 欄の文面」を選んだときだけ。op の説明・エラーの文も同じ。
* Enter でボタンは押されない(質問の欄で Enter を押しても、外へは出ない)。「開く」は、同じ文・同じ行き先のまま
  続けて押しても 1 回だけ(:data:`OPEN_COOLDOWN_MS`)。

Studio(``studio.build_window``)は、文脈を読む口(選んでいる op・その説明・いまのエラー・Program 欄の文面)と ``tr`` を
``ctx`` に入れて渡す。画面の文は全部 ``tr`` を通す(英語が鍵。訳は ``studio_assets/i18n.json`` の ``strings``)。
"""
from __future__ import annotations

import os
import time

from PySide6 import QtCore, QtGui, QtWidgets

import studio_ask as ask

#: URL を開く口。``None`` = 既定(:class:`QDesktopServices`)。試験は ``lambda url: True`` などに差し替える。
#: 戻り値は「開く事を頼めたか」。
OPEN_URL_HOOK = None
#: 「開く」が成功した後、同じ文・同じ行き先のままでは、この時間(ms)は「開く」を受けない(連打で 2 回開かない)。
OPEN_COOLDOWN_MS = 1500
#: 画面の無い Qt のプラットフォーム。ここでは、口を差し替えていない限り、本物のブラウザを開かない。
HEADLESS_PLATFORMS = ("offscreen", "minimal", "minimalegl")
#: 「何について聞くか」の選択肢に出す、エラーの文の先頭の字数。
ERROR_LABEL_MAX = 48

# ---- 画面の文(英語 = i18n.json の strings の鍵)。足したら UI_STRINGS にも並べる ----
S_TITLE = "Ask an AI"
S_LEAD = ("Hand a question to your own AI assistant, together with what Studio knows for certain, "
          "so that the assistant does not have to guess.")
S_ABOUT = "Ask about"
S_KIND_GENERAL = "A task (what you want to do)"
S_KIND_OP = "The selected operator: %s"
S_KIND_OP_PINNED = "The operator you right-clicked: %s"
S_KIND_OP_NONE = "The selected operator (none is selected)"
S_KIND_ERROR = "The current error: %s"
S_KIND_ERROR_PINNED = "The error you right-clicked: %s"
S_KIND_ERROR_NONE = "The current error (there is none)"
S_KIND_PROGRAM = "The text of the Program"
S_KIND_TIP = "What the question is about. An operator or an error can be chosen only while there is one"
S_REREAD = "Read again"
S_REREAD_TIP = ("Read the selected operator, the current error and the text of the Program from Studio again. "
                "The pasted part of the text below changes only when you choose above or press this button")
S_STALE = ("Studio has changed since this text was read (the selected operator, the error or the Program). "
           "The text below is still what was read. Press Read again to take what Studio has now.")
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
S_COPY_TIP = "Put the text above on the clipboard. Studio sends it nowhere"
S_OPEN = "Open in %s"
S_OPEN_TIP = ("Start your browser at %s with the text above as the question. "
              "This is the only step that hands it to the service")
S_OPEN_PASTE = "Copy and open %s"
S_OPEN_PASTE_TIP = ("The text above is too long for a link. This puts it on the clipboard and starts your browser "
                    "at %s without a question. Paste it into the page that opens")
S_CLOSE = "Close"
S_CLOSE_TIP = "Close this window. Nothing is sent"
S_NOTE = ("Studio itself sends nothing. Pressing Open in %s starts your browser, "
          "and the browser hands the text above to that service.")
S_NOTE_PASTE = ("Studio itself sends nothing. This text does not fit in a link: Copy and open %s puts the text on "
                "the clipboard and starts your browser at the entrance of %s. Paste it into the page that opens.")
S_NOTE_PROGRAM = "The text of the Program is included. Local file paths in it are reduced to the file name."
S_NOTE_PROGRAM_CUT = ("The Program is long: only its first %d characters are included, and the text says where it "
                      "was cut. Local file paths in it are reduced to the file name.")
S_NOTE_PASTED_CUT = ("The pasted text is long: only its first %d characters are included, and the text says where "
                     "it was cut.")
S_NOTE_PATHS = ("Local file paths were reduced to the file name (written as <…>/name). "
                "Folder names and user names are not handed over.")
S_NOTE_NAMES = "File names were taken out as well (written as <…>/file). Tick the box above to hand them over."
S_NOTE_PROGRAM_NAMES = "Names of variables and files, and comments in it, go in as they are."
S_NAMES = "Also hand over the names"
S_NAMES_TIP = "File names in the text of the error. They may contain the name of a person or a customer"
S_NEED_QUESTION = "Write your question first."
S_NEED_PROGRAM = "The Program is empty."
S_CONTEXT_READ_FAILED = "Could not read the context for this consultation: %s"
S_COPIED = "Copied the question to the clipboard."
S_OPENED = "Asked your browser to open %s. If the question is not there, copy it and paste it."
S_OPENED_PASTE = ("Copied the question and asked your browser to open %s. "
                  "Paste it into the page that opens (Ctrl+V).")
S_OPEN_FAILED = "Could not start the browser. Copy the question and paste it into the assistant yourself."
S_OPEN_FAILED_PASTE = "Could not start the browser. The question is on the clipboard: open %s yourself and paste it."

#: この窓が ``tr`` に通す文の全部(試験が、UI の全言語の訳が在る事を確かめる)。
UI_STRINGS = (S_TITLE, S_LEAD, S_ABOUT, S_KIND_GENERAL, S_KIND_OP, S_KIND_OP_PINNED, S_KIND_OP_NONE, S_KIND_ERROR,
              S_KIND_ERROR_PINNED, S_KIND_ERROR_NONE, S_KIND_PROGRAM, S_KIND_TIP, S_REREAD, S_REREAD_TIP, S_STALE,
              S_QUESTION, S_Q_PH_GENERAL, S_Q_PH_DEFAULT, S_Q_TIP, S_SERVICE, S_SERVICE_TIP, S_PREVIEW,
              S_PREVIEW_TIP, S_COPY, S_COPY_TIP, S_OPEN, S_OPEN_TIP, S_OPEN_PASTE, S_OPEN_PASTE_TIP, S_CLOSE,
              S_CLOSE_TIP, S_NOTE, S_NOTE_PASTE, S_NOTE_PROGRAM, S_NOTE_PROGRAM_CUT, S_NOTE_PASTED_CUT,
              S_NOTE_PATHS, S_NOTE_NAMES, S_NOTE_PROGRAM_NAMES, S_NAMES, S_NAMES_TIP, S_NEED_QUESTION, S_NEED_PROGRAM, S_CONTEXT_READ_FAILED, S_COPIED, S_OPENED, S_OPENED_PASTE, S_OPEN_FAILED,
              S_OPEN_FAILED_PASTE)

#: 設定の鍵: 最後に選んだ AI(次に開いたときの既定)。
SERVICE_KEY = "ask/service"


def _qt_platform() -> str:
    """実際に動いている Qt のプラットフォームの名前(アプリがまだ無ければ空)。試験はここを差し替える。"""
    if QtGui.QGuiApplication.instance() is None:
        return ""
    return str(QtGui.QGuiApplication.platformName() or "")


def _headless() -> bool:
    """画面の無い実行か(試験・煙試験)。環境変数 ``QT_QPA_PLATFORM``(``offscreen:size=…`` のような引数つきも)と、
    実際に動いているプラットフォームの名前(``-platform offscreen`` で起こした時は環境変数が無い)の両方を見る。
    どちらかが画面なしなら、画面なし。"""
    env = os.environ.get("QT_QPA_PLATFORM", "").split(":")[0].strip().lower()
    return env in HEADLESS_PLATFORMS or _qt_platform().strip().lower() in HEADLESS_PLATFORMS


def _open_url(url: str) -> bool:
    """*url* を利用者のブラウザで開くよう頼む。相談文が外へ出るのは、ここを通ったときだけ。

    画面の無い実行(:func:`_headless`)では、口を差し替えていない限り開かない。"""
    hook = OPEN_URL_HOOK
    if hook is not None:
        return bool(hook(url))
    if _headless():
        return False
    return bool(QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromEncoded(url.encode("ascii"))))


class _ContextReadFailure:
    """False-y marker for a failed context read / 文脈の読み込み失敗を表す false-y 印。"""

    def __init__(self, name, error):
        self.name = name
        self.error = error

    def __bool__(self):
        return False


class AskDialog(QtWidgets.QDialog):
    """「AI に聞く」の窓。``ctx`` の鍵:

    * ``tr``(文 → 今の言語)、``lang``(() → UI の言語コード)
    * ``selected_op``(() → 選んでいる op の名前 / None)、``op_help``(名前 → 手元の説明の文)
    * ``current_error``(() → ``{"text": 文, "line": 行 / None}`` / None)
    * ``program``(() → ``(文面, "python" / "pipeline")``)
    * ``service`` / ``set_service``(最後に選んだ AI を覚える口。無くてもよい)
    * ``log``((文, 例外) → None。無くてもよい)
    """

    named = ("error",)                                          # 名前の欄を出す文脈
    kinds = ask.KINDS                                           # 選べる文脈(結果の窓の側は、自分の物に替える)

    def __init__(self, parent, ctx):
        super().__init__(parent)
        self.setModal(False)                                    # 本体を止めない(開いたまま op を選び直せる)
        self._ctx = dict(ctx)
        self._tr = self._ctx.get("tr") or (lambda s: s)
        self._pinned = {"op": None, "error": None}              # 右クリックの入口が指した物(次に開くか、読み直すまで)
        self._found = {"op": None, "error": None}               # 読んだ時の op の名前・エラー(選択肢の文と可否)
        self._payload = {}                                      # いまの文脈の貼る文(build_prompt の引数)。読んだ時のまま
        self._basis = None                                      # 読んだ時の Studio の側(古くなったかを比べる物)
        self._prompt = None                                     # 下見に出している相談文(無ければ None)
        self._link = None                                       # 「開く」で開く (URL, 全文が載っているか)。下見と一緒に作る
        self._context_failure = None                            # 読めなかった口(あれば相談を作らない)
        self._opened = None                                     # 直前に開いた (相談文, AI)
        self._cool_until = 0.0
        self._message = ("",)                                   # 状態行: (英語の鍵, 埋める値 …)。言語を変えたら訳し直す

        lay = QtWidgets.QVBoxLayout(self)
        self.lead = QtWidgets.QLabel(); self.lead.setWordWrap(True)
        lay.addWidget(self.lead)
        form = QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        form.setLabelAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)     # 見出しを欄の高さの中央に
        self.kind_label = QtWidgets.QLabel()
        self.kind_box = QtWidgets.QComboBox()
        self.kind_box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.kind_box.setMinimumContentsLength(24)              # 選択肢にエラーの文の先頭が入っても、窓を押し広げない
        for kind in self.kinds:
            self.kind_box.addItem("", kind)
        self.kind_label.setBuddy(self.kind_box)
        self.btn_reread = QtWidgets.QPushButton()
        kind_row = QtWidgets.QHBoxLayout()
        kind_row.addWidget(self.kind_box, 1); kind_row.addWidget(self.btn_reread)
        form.addRow(self.kind_label, kind_row)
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
        self.with_names = QtWidgets.QCheckBox()                 # 名前(エラーの文の中のファイル名)も渡すか。開くたびに外れる
        self.boxes = QtWidgets.QHBoxLayout()
        self.boxes.addWidget(self.with_names); self.boxes.addStretch(1)
        lay.addLayout(self.boxes)
        self.stale = QtWidgets.QLabel(); self.stale.setWordWrap(True)      # 本体の側が変わった、の 1 行(ふだんは出ない)
        self.stale.setTextFormat(QtCore.Qt.PlainText)
        self.stale.setVisible(False)
        lay.addWidget(self.stale)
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
        for b in (self.btn_reread, self.btn_copy, self.btn_open, self.btn_close):
            b.setAutoDefault(False); b.setDefault(False)          # Enter でボタンは押されない(誤って外へ出さない)
        buttons.addWidget(self.btn_copy); buttons.addWidget(self.btn_open)
        buttons.addStretch(1); buttons.addWidget(self.btn_close)
        lay.addLayout(buttons)
        self._cool_timer = QtCore.QTimer(self)
        self._cool_timer.setSingleShot(True)
        self._cool_timer.timeout.connect(self._sync_open_button)

        want = None
        try:
            want = self._ctx["service"]() if self._ctx.get("service") else None
        except Exception as exc:                               # noqa: BLE001 -- 設定が読めなくても窓は開く
            self._log("could not read the last AI service", exc)
        self.service_buttons.get(want, self.service_buttons[ask.SERVICES[0][0]]).setChecked(True)

        self.kind_box.currentIndexChanged.connect(self._on_kind_changed)
        self.with_names.toggled.connect(lambda _on: self._on_names())
        self.question.textChanged.connect(lambda _t: self._update_preview())
        self.service_group.buttonToggled.connect(self._on_service_toggled)
        self.btn_reread.clicked.connect(self.refresh)
        self.btn_copy.clicked.connect(self.copy_question)
        self.btn_open.clicked.connect(self.open_in_service)
        self.btn_close.clicked.connect(self.close)
        self.retranslate()

    # ------------------------------------------------------------------ #
    # 読み取り用の口(試験・Studio)                                          #
    # ------------------------------------------------------------------ #
    def kind(self) -> str:
        return self.kind_box.currentData() or self.kinds[0]

    def service(self) -> str:
        for key, b in self.service_buttons.items():
            if b.isChecked():
                return key
        return ask.SERVICES[0][0]

    def prompt(self):
        """下見に出している相談文(:class:`studio_ask.Prompt`)。作れないとき(質問が空 …)は ``None``。"""
        return self._prompt

    def link(self):
        """「開く」が開く ``(URL, 相談文の全文がその URL に載っているか)``。相談文が無ければ ``None``。"""
        return self._link

    def kind_enabled(self, kind: str) -> bool:
        item = self.kind_box.model().item(self.kind_box.findData(kind))
        return bool(item is not None and item.isEnabled())

    def is_stale(self) -> bool:
        """本体の側が、読んだ時から変わっているか(窓が前に来た時に比べた結果。下見も渡る文も、読んだ時のまま)。"""
        return not self.stale.isHidden()

    # ------------------------------------------------------------------ #
    # 開く・読み直す                                                        #
    # ------------------------------------------------------------------ #
    def open_for(self, kind=None, *, op=None, error=None):
        """窓を出す。*kind* を渡すと、その文脈を選んだ状態で(選べないときは課題から)。*op* / *error* は右クリックの
        入口が指した物で、次に開くか「読み直す」まで、それをそのまま使う(渡さなければ、選んでいる op・いまのエラーを
        Studio に聞く)。開くたびに、Studio から読み直す。"""
        self._pinned = {"op": op or None, "error": dict(error) if error else None}
        blocked = self.with_names.blockSignals(True)             # 名前は、この質問で選んだ時だけ
        self.with_names.setChecked(False)
        self.with_names.blockSignals(blocked)
        self._read(kind)
        self._say("")
        self.show(); self.raise_(); self.activateWindow()
        self.question.setFocus()

    def refresh(self):
        """「読み直す」: Studio の今の状態(選んでいる op・いまのエラー・Program 欄の文面)を読み直して、選べる文脈と下見を
        作り直す。右クリックで指していた対象は外れる(本体の今の選択に替わる。選択肢の文に出る)。"""
        self._pinned = {"op": None, "error": None}
        self._read()

    def retranslate(self):
        """画面の文を今の言語で置き直す(作った時と、UI の言語を切り替えた時)。相談文の言語も変わるので、貼る文も
        その言語で読み直す(右クリックで指した対象は、そのまま)。"""
        tr = self._tr
        self.setWindowTitle(tr(S_TITLE))
        self.lead.setText(tr(S_LEAD))
        self.kind_label.setText(tr(S_ABOUT))
        self.kind_box.setToolTip(tr(S_KIND_TIP))
        self.btn_reread.setText(tr(S_REREAD)); self.btn_reread.setToolTip(tr(S_REREAD_TIP))
        self.with_names.setText(tr(S_NAMES)); self.with_names.setToolTip(tr(S_NAMES_TIP))
        self.stale.setText("⚠ " + tr(S_STALE))
        self.question_label.setText(tr(S_QUESTION))
        self.question.setToolTip(tr(S_Q_TIP) % ask.QUESTION_MAX)
        self.service_label.setText(tr(S_SERVICE))
        for key, name, _home, _query in ask.SERVICES:
            self.service_buttons[key].setToolTip(tr(S_SERVICE_TIP) % name)
        self.preview_label.setText(tr(S_PREVIEW))
        self.preview.setToolTip(tr(S_PREVIEW_TIP))
        self.btn_copy.setText(tr(S_COPY)); self.btn_copy.setToolTip(tr(S_COPY_TIP))
        self.btn_close.setText(tr(S_CLOSE)); self.btn_close.setToolTip(tr(S_CLOSE_TIP))
        self._read()
        self._show_message()

    def event(self, ev):
        # 窓が前に来た時: 本体の側が変わったかを比べて、変わっていれば 1 行で知らせる。**読み直さない** ——
        # 下見と渡る文を、利用者の見ていない所で入れ替えない(読み直すのは「読み直す」のボタン)。
        if ev.type() == QtCore.QEvent.WindowActivate:
            try:
                self._check_stale()
            except Exception as exc:                           # noqa: BLE001 -- 比べられなくても窓は壊さない
                self._log("could not compare the Ask an AI window with Studio", exc)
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
        """選んだ AI を利用者のブラウザで開く。相談文が外へ出るのはここだけ。

        使うのは、下見を作った時に決めた URL(:meth:`link`)。全文が載っていれば、それを開く(クリップボードには
        触らない)。載っていなければ、下見の文の全文をクリップボードへ写してから、入口だけを開く。"""
        if self._prompt is None or self._link is None or self._cooling():
            return False
        key, name, text = self.service(), self._service_name(), str(self._prompt)
        url, whole = self._link
        if not whole:
            QtWidgets.QApplication.clipboard().setText(text)
        try:
            ok = _open_url(url)
        except Exception as exc:                               # noqa: BLE001 -- ブラウザを開けなくても窓は残す
            self._log("could not open the browser for Ask an AI", exc)
            ok = False
        if ok:
            self._say(S_OPENED if whole else S_OPENED_PASTE, name)
            self._opened = (text, key)                          # 同じ文・同じ行き先を、続けて 2 回開かない
            self._cool_until = time.monotonic() + OPEN_COOLDOWN_MS / 1000.0
            self._cool_timer.start(OPEN_COOLDOWN_MS + 30)
            self._sync_open_button()
        elif whole:
            self._say(S_OPEN_FAILED)
        else:
            self._say(S_OPEN_FAILED_PASTE, name)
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
            failure = _ContextReadFailure(name, exc)
            self._context_failure = failure
            return failure

    def _lang(self) -> str:
        return str(self._call("lang") or "en")

    def _service_name(self) -> str:
        key = self.service()
        return next(name for k, name, _h, _q in ask.SERVICES if k == key)

    @staticmethod
    def _error_of(err):
        """``{"text", "line"}`` の形に(文が空なら None)。"""
        if not isinstance(err, dict) or not str(err.get("text") or "").strip():
            return None
        line = err.get("line")
        line = line if isinstance(line, int) and not isinstance(line, bool) and line > 0 else None
        return {"text": str(err["text"]), "line": line}

    def _read(self, kind=None):
        """Studio から読む: 選べる文脈(op の名前・エラー)→ 選択肢の文 → いまの文脈の貼る文 → 下見。ここを通った時に
        だけ、下見に出る文の中身が入れ替わる。*kind* を渡すと、その文脈へ(選べなければ課題から)。"""
        self._context_failure = None
        self._found["op"] = self._pinned["op"] or self._call("selected_op") or None
        self._found["error"] = self._error_of(self._pinned["error"] or self._call("current_error"))
        self._label_kinds()
        want = kind if kind in self.kinds else self.kind()
        if not self.kind_enabled(want):                          # 選んでいた文脈が無くなった(op の選択を外した …)
            want = "general"
        blocked = self.kind_box.blockSignals(True)               # 選び直しの合図で、もう一度読まない
        try:
            self.kind_box.setCurrentIndex(self.kind_box.findData(want))
        finally:
            self.kind_box.blockSignals(blocked)
        self._gather()
        self.stale.setVisible(False)                             # いま読んだ: 古くない
        self._update_preview()

    def _label_kinds(self):
        tr, model = self._tr, self.kind_box.model()
        op, err = self._found["op"], self._found["error"]
        head = ""
        if err:                                                  # どのエラーの事かが分かるよう、文の先頭を出す(パスは落として)
            lines = ask.hide_local_paths(err["text"]).strip().split("\n")
            head = " ".join(lines[0].split())
            if len(head) > ERROR_LABEL_MAX:
                head = head[:ERROR_LABEL_MAX].rstrip() + "…"
        texts = {"general": tr(S_KIND_GENERAL),
                 "op": (tr(S_KIND_OP_PINNED if self._pinned["op"] else S_KIND_OP) % op) if op else tr(S_KIND_OP_NONE),
                 "error": ((tr(S_KIND_ERROR_PINNED if self._pinned["error"] else S_KIND_ERROR) % head) if err
                           else tr(S_KIND_ERROR_NONE)),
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
        """いまの文脈に貼る文を Studio から読む。**その文脈の物だけ**(Program 欄の文面は ``program`` の時にだけ読む)。
        読んだ時の本体の側(``_basis``)も覚える: 後で、古くなったかを比べる。"""
        kind, payload, basis = self.kind(), {}, None
        if kind == "op":
            name = self._found["op"]
            payload = {"op": name, "op_help": self._call("op_help", name) or ""}
            basis = None if self._pinned["op"] else ("op", name)
        elif kind == "error":
            err = self._found["error"] or {}
            payload = {"error": err.get("text") or "", "line": err.get("line")}
            basis = None if self._pinned["error"] else ("error", payload["error"], payload["line"])
        elif kind == "program":
            got = self._call("program") or ("", None)
            payload = {"program": got[0] or "", "syntax": got[1]}
            basis = ("program", payload["program"], payload["syntax"])
        self._payload, self._basis = payload, basis

    def _peek(self):
        """本体の今の側を、``_basis`` と同じ形で(比べるだけ。下見には入れない)。いまの文脈の物だけを読む。"""
        kind = self._basis[0]
        if kind == "op":
            value = self._call("selected_op")
            return value if isinstance(value, _ContextReadFailure) else ("op", value or None)
        if kind == "error":
            value = self._call("current_error")
            if isinstance(value, _ContextReadFailure):
                return value
            err = self._error_of(value) or {"text": "", "line": None}
            return ("error", err["text"], err["line"])
        got = self._call("program")
        if isinstance(got, _ContextReadFailure):
            return got
        got = got or ("", None)
        return ("program", got[0] or "", got[1])

    def _check_stale(self):
        """本体の側が、読んだ時から変わったか。変わっていれば 1 行で知らせる(下見・渡る文は触らない)。右クリックで
        指した対象と、課題からの文脈は、本体の選択と関係が無いので、古くならない。"""
        current = self._peek() if self._basis is not None else None
        if isinstance(current, _ContextReadFailure):
            self._update_preview()
            return
        self.stale.setVisible(self._basis is not None and current != self._basis)

    def _on_kind_changed(self, _index=None):
        self._say("")
        self._read()                                             # 選び直した: その文脈の物を、いまの Studio から読む

    def _on_names(self):
        self._update_preview()                                   # 読んである文から作り直すだけ(Studio は読まない)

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
        """下見・注記・ボタンを、読んである貼る文・質問・選んだ AI から作り直す(Studio は読まない)。外へは何も出ない。"""
        tr, kind, name = self._tr, self.kind(), self._service_name()
        self.with_names.setVisible(kind in self.named)
        self.question.setPlaceholderText(tr(S_Q_PH_GENERAL if kind == "general" else S_Q_PH_DEFAULT))
        why = ""
        failure = self._context_failure
        if failure is not None:
            self._prompt = None
            detail = ask.hide_local_paths(str(failure.error)).strip() or type(failure.error).__name__
            why = tr(S_CONTEXT_READ_FAILED) % ("%s: %s" % (failure.name, detail))
        else:
            try:
                self._prompt = ask.build_prompt(kind, self._lang(), self.question.text(), names=self.with_names.isChecked(),
                                                **self._payload)
            except ask.AskError as exc:
                self._prompt = None
                why = tr(S_NEED_PROGRAM if exc.code == "program" else S_NEED_QUESTION)
        ok = self._prompt is not None
        text = str(self._prompt) if ok else why
        if self.preview.toPlainText() != text:
            self.preview.setPlainText(text)
        self._link = ask.link_for(self.service(), self._prompt) if ok else None
        paste = bool(ok and not self._link[1])                   # リンクに入り切らない: コピーして、入口を開く
        notes = [(tr(S_NOTE_PASTE) % (name, name)) if paste else (tr(S_NOTE) % name)]
        cut = bool(ok and self._prompt.cut)
        if kind == "program":
            notes.append((tr(S_NOTE_PROGRAM_CUT) % ask.PASTE_MAX[kind]) if cut else tr(S_NOTE_PROGRAM))
            notes.append(tr(S_NOTE_PROGRAM_NAMES))
        elif cut:
            notes.append(tr(S_NOTE_PASTED_CUT) % ask.PASTE_MAX[kind])
        if ok and self._prompt.paths_hidden and kind != "program":
            notes.append(tr(S_NOTE_PATHS))
        if ok and self._prompt.names_hidden:
            notes.append(tr(S_NOTE_NAMES))
        self.note.setText("\n".join(notes))
        home = next(h for k, _n, h, _q in ask.SERVICES if k == self.service())
        self.btn_open.setText(tr(S_OPEN_PASTE if paste else S_OPEN) % name)
        self.btn_open.setToolTip(tr(S_OPEN_PASTE_TIP if paste else S_OPEN_TIP) % home)
        self.btn_copy.setEnabled(ok)
        self._sync_open_button()

    def _cooling(self) -> bool:
        """直前に開いたのと同じ文・同じ行き先で、まだ間を置いている所か。"""
        return (self._prompt is not None and self._opened == (str(self._prompt), self.service())
                and time.monotonic() < self._cool_until)

    def _sync_open_button(self):
        self.btn_open.setEnabled(self._prompt is not None and not self._cooling())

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
