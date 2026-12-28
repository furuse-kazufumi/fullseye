# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fullseye_view_ask — "Ask an AI" of a window with a result.

The dialog is the one of Studio (``studio_ask`` makes the text, ``studio_ask_qt`` shows it): opening it sends nothing, the text that is shown is the text that
is handed over, and of a local path only the name of the file stays. Here is only what a window adds: which facts about it go into the text.

By default these are the kind of window, the size of what it shows, the names of the columns of a table, the operator it is a result of, and what one can do in
the window. A name (of a file, or one that somebody gave) may be the one of a patient or a customer, so names go in only when the person ticks their box. Values
go in only when the person ticks the box: readings, statistics, conditions, the marked place with its value. Pixels, tables of values and the words of a window
with text never go in; the text says so.
"""

import json
import os
import re

#: English and the other languages of the windows: ja, zh, tw, ko, de, hi.
LANGUAGES = ("ja", "zh", "tw", "ko", "de", "hi")
WORDS = {
    "This window: %s": ("この窓: %s", "此窗口：%s", "此視窗：%s", "이 창: %s", "Dieses Fenster: %s", "यह विंडो: %s"),
    "Also hand over the values that the window shows": ("窓に出ている値も渡す", "同时交出窗口中显示的数值", "同時交出視窗中顯示的數值", "창에 표시된 값도 넘기기", "Auch die angezeigten Werte übergeben",
                                                        "विंडो में दिख रहे मान भी सौंपें"),
    "Readings, statistics, conditions and the place you marked with its value. The picture itself is never handed over": (
        "読み取り値・統計・条件・印を付けた所とその値です。画像そのものは、どちらの場合も渡しません", "读数、统计、条件以及您标记的位置及其数值。图像本身始终不会交出", "讀數、統計、條件以及您標記的位置及其數值。影像本身始終不會交出",
        "읽은 값, 통계, 조건, 표시한 곳과 그 값입니다. 이미지 자체는 어느 경우에도 넘기지 않습니다", "Messwerte, Statistik, Bedingungen und die markierte Stelle mit ihrem Wert. Das Bild selbst wird nie übergeben",
        "रीडिंग, आँकड़े, शर्तें और चिह्नित जगह का मान। चित्र स्वयं कभी नहीं सौंपा जाता"),
    "Also hand over the names": ("名前も渡す", "同时交出名称", "同時交出名稱", "이름도 넘기기", "Auch die Namen übergeben", "नाम भी सौंपें"),
    "The name of the window and of the file. It may be the name of a person or a customer": (
        "窓の名前とファイルの名前です。人や取引先の名前が入っている事があります", "窗口和文件的名称。其中可能含有个人或客户的名字", "視窗和檔案的名稱。其中可能含有個人或客戶的名字", "창과 파일의 이름입니다. 사람이나 거래처의 이름이 들어 있을 수 있습니다",
        "Der Name des Fensters und der Datei. Er kann der einer Person oder eines Kunden sein", "विंडो और फ़ाइल का नाम। इसमें किसी व्यक्ति या ग्राहक का नाम हो सकता है"),
    "opened from a file": ("ファイルから開いた物", "从文件打开", "從檔案開啟", "파일에서 연 것", "aus einer Datei geöffnet", "फ़ाइल से खोला गया"),
    "a picture opened from a file": ("ファイルから開いた画像", "从文件打开的图像", "從檔案開啟的影像", "파일에서 연 이미지", "ein Bild aus einer Datei", "फ़ाइल से खोला गया चित्र"),
    "shows": ("中身", "内容", "內容", "내용", "zeigt", "दिखाता है"),
    "file": ("ファイル", "文件", "檔案", "파일", "Datei", "फ़ाइल"),
    "the picture itself": ("画像そのもの", "图像本身", "影像本身", "이미지 자체", "das Bild selbst", "चित्र स्वयं"),
    "names": ("名前", "名称", "名稱", "이름", "Namen", "नाम"),
    "values": ("出ている値", "数值", "數值", "값", "Werte", "मान"),
    "not included: %s": ("入れていない物: %s", "未包含：%s", "未包含：%s", "넣지 않은 것: %s", "nicht enthalten: %s", "शामिल नहीं: %s"),
    "What the question is about": ("何についての質問か", "问题是关于什么的", "問題是關於什麼的", "무엇에 대한 질문인지", "Worum es in der Frage geht", "प्रश्न किस बारे में है"),
    "Read the window again. The pasted part of the text below changes only when you choose above or press this button": (
        "窓を読み直します。下の文の貼り付けた部分が変わるのは、上で選んだ時と、このボタンを押した時だけです", "重新读取窗口。下面文字中粘贴的部分只有在您于上方选择或按下此按钮时才会改变",
        "重新讀取視窗。下面文字中貼上的部分只有在您於上方選擇或按下此按鈕時才會改變", "창을 다시 읽습니다. 아래 글의 붙여 넣은 부분은 위에서 고르거나 이 버튼을 누를 때만 바뀝니다",
        "Das Fenster neu lesen. Der eingefügte Teil des Textes unten ändert sich nur durch die Auswahl oben oder diese Schaltfläche",
        "विंडो को फिर से पढ़ें। नीचे के पाठ का चिपकाया गया भाग केवल ऊपर चुनने या यह बटन दबाने पर बदलता है"),
    "The window has changed since this text was read. The text below is still what was read. Press Read again to take what the window has now.": (
        "この文を読んだ後に、窓の中身が変わりました。下の文は読んだ時のままです。今の中身にするには「読み直す」を押してください。", "读取此文字后窗口已改变。下面仍是当时读取的内容。要采用窗口当前的内容，请按“重新读取”。",
        "讀取此文字後視窗已改變。下面仍是當時讀取的內容。要採用視窗目前的內容，請按「重新讀取」。", "이 글을 읽은 뒤 창이 바뀌었습니다. 아래 글은 읽을 때 그대로입니다. 지금 내용으로 하려면 다시 읽기를 누르십시오.",
        "Das Fenster hat sich geändert, seit dieser Text gelesen wurde. Unten steht noch der gelesene Stand. „Neu lesen“ übernimmt den jetzigen.",
        "यह पाठ पढ़ने के बाद विंडो बदल गई है। नीचे वही है जो पढ़ा गया था। अभी की स्थिति लेने के लिए फिर से पढ़ें दबाएँ।"),
    "Leave empty to ask what one can do here and what to look at next": (
        "空のままなら「ここで何ができるか、次に何を見ればよいか」を聞きます", "留空则询问这里能做什么、接下来该看什么", "留空則詢問這裡能做什麼、接下來該看什麼", "비워 두면 여기서 할 수 있는 일과 다음에 볼 것을 묻습니다",
        "Leer lassen, um zu fragen, was hier möglich ist und was man als Nächstes ansieht", "खाली छोड़ें तो पूछा जाएगा कि यहाँ क्या किया जा सकता है और आगे क्या देखें"),
    # the facts
    "kind of window": ("窓の種類", "窗口类型", "視窗類型", "창의 종류", "Art des Fensters", "विंडो का प्रकार"),
    "name": ("名前", "名称", "名稱", "이름", "Name", "नाम"),
    "size": ("大きさ", "尺寸", "尺寸", "크기", "Größe", "आकार"),
    "columns": ("列", "列", "欄", "열", "Spalten", "स्तंभ"),
    "result of": ("元", "来源", "來源", "출처", "stammt aus", "स्रोत"),
    "what one can do here": ("この窓でできる操作", "此窗口可用的操作", "此視窗可用的操作", "이 창에서 할 수 있는 조작", "Was man hier tun kann", "यहाँ क्या किया जा सकता है"),
    "values shown": ("出ている値", "显示的数值", "顯示的數值", "표시된 값", "angezeigte Werte", "दिख रहे मान"),
    "picture": ("画像", "图像", "影像", "이미지", "Bild", "चित्र"), "chart": ("明るさなどのグラフ", "亮度等图表", "亮度等圖表", "밝기 등의 그래프", "Diagramm der Helligkeit", "चमक आदि का चार्ट"),
    "plot": ("点のグラフ", "数据图", "資料圖", "데이터 그래프", "Datendiagramm", "डेटा का चार्ट"), "features": ("領域と特徴の表", "区域与特征表", "區域與特徵表", "영역과 특징 표", "Regionen mit Merkmalstabelle", "क्षेत्र और गुणों की तालिका"),
    "video": ("動画", "视频", "影片", "동영상", "Film", "वीडियो"), "3d": ("3-D の表示", "3-D 显示", "3-D 顯示", "3-D 보기", "3-D-Ansicht", "3-D दृश्य"),
    "text": ("文字の窓", "文本窗口", "文字視窗", "텍스트 창", "Textfenster", "पाठ"), "lens": ("レンズ", "镜头", "鏡頭", "렌즈", "Objektiv", "लेंस"), "formula": ("数式", "公式", "公式", "수식", "Formel", "सूत्र"),
}
#: Facts of a window that say what it is. Every other fact is a value or may hold one, also one that somebody adds later.
PLAIN = ("size", "samples", "columns")
#: Never said, and facts that may hold the name of something else: of a small window, or of a file that could not be read.
UNSAID = ("room", "units", "content")
NAMED = ("shows_inset", "error", "failed", "file", "shows", "overlays")


def word(text, code=None):
    from fullseye_view_widget import language, tr
    code = code or language()
    if text not in WORDS:
        return tr(text)
    return WORDS[text][LANGUAGES.index(code)] if code in LANGUAGES else text


def _short(value):
    if isinstance(value, float):
        return "%.6g" % value
    if isinstance(value, dict):
        return ", ".join("%s %s" % (k, _short(v)) for k, v in value.items())
    return ", ".join(map(_short, value)) if isinstance(value, (list, tuple)) else str(value)


def _operator(source):
    """*source* when it says an operator of Fullseye and nothing else (``object_table: length`` too), else "": any other text may hold a name."""
    from pathlib import Path
    first, _colon, rest = str(source or "").partition(":")
    try:
        known = json.loads((Path(__file__).resolve().parent / "fullseye" / "data" / "OP_INDEX.json").read_text("utf-8"))
    except (OSError, ValueError):
        return ""
    names = {row["name"] for row in known["ops"]} if isinstance(known, dict) and "ops" in known else set(known)
    return first.strip() if first.strip() in names else ""


def facts(window, values=False, names=False):
    """The text about *window* that goes into the question. With *values* also what it reads out, with *names* also the names of the window and the file."""
    import fullseye_view_guide as guide
    pane, lines = window.pane, []
    if pane is None or not window.results:
        return ""
    result, told = window.results[window.index], pane.describe()
    meta = result["item"]["meta"]
    given = [str(v) for v in (window.name, result["title"], result["item"]["label"], meta.get("path"), meta.get("file"), meta.get("source")) if v]
    given += [os.path.basename(v.replace("\\", "/")) for v in given]
    given += [os.path.splitext(v)[0] for v in given]
    operator = _operator(meta.get("source"))

    def clean(text):
        """One line, and unless they are wanted without the names, wherever they stand in it."""
        text = " ".join(str(text).split())
        for name in sorted({" ".join(v.split()) for v in given} - {"", operator}, key=len, reverse=True) if not names else ():
            text = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(name), "…", text)
        return text
    lines.append("%s: %s" % (word("kind of window"), word(pane.kind)))
    file = meta.get("path") or meta.get("file")
    if file:
        lines.append("%s: %s" % (word("shows"), word("a picture opened from a file" if pane.kind == "picture" else "opened from a file")))
    if names:
        lines.append("%s: %s" % (word("name"), clean(result["title"] or result["item"]["label"] or window.name or "-")[:200]))
        lines += ["%s: %s" % (word("file"), clean(os.path.basename(str(file).replace("\\", "/")))[:200])] if file else []
    size = told.get("size") or told.get("samples")
    if size:
        lines.append("%s: %s px" % (word("size"), " × ".join(map(str, size))))
    if told.get("columns"):
        lines.append("%s: %s" % (word("columns"), ", ".join(map(str, told["columns"]))))
    if operator or names and meta.get("source") and meta["source"] != file:
        lines.append("%s: %s" % (word("result of"), clean(meta["source"])[:200] if names else operator))
    if values and pane.kind != "text":
        shown = {**told, **pane.view(), **{"marked " + k: v for k, v in (pane.marked() or {}).items()}}
        lines += ["", word("values shown") + ":"] + ["- %s: %s" % (k, clean(_short(v))[:500]) for k, v in shown.items()
                                                     if k not in PLAIN + UNSAID + (() if names else NAMED) and v not in (None, "", [], {})]
    does = guide.rows(pane.kind, getattr(pane, "lined", False))
    if does:
        lines += ["", word("what one can do here") + ":"] + ["- %s: %s" % (how, what) for what, how, _name in does]
    left = ["the picture itself"] + ["names"] * (not names) + ["values"] * (not values)
    return "\n".join([*lines, "", "(%s)" % word("not included: %s") % ", ".join(map(word, left))])


def dialog_class():
    """The dialog of Studio with a window as what the question is about."""
    import studio_ask_qt as studio
    from PySide6 import QtWidgets
    OWN = {studio.S_KIND_TIP: "What the question is about", studio.S_Q_PH_DEFAULT: "Leave empty to ask what one can do here and what to look at next",
           studio.S_REREAD_TIP: "Read the window again. The pasted part of the text below changes only when you choose above or press this button",
           studio.S_STALE: "The window has changed since this text was read. The text below is still what was read. Press Read again to take what the window has now."}

    def said(text):
        from fullseye_view_widget import tr
        return word(OWN[text]) if text in OWN else tr(text).replace("Fullseye Studio", "Fullseye").replace("Studio", "Fullseye")

    class WindowAsk(studio.AskDialog):
        kinds = ("window", "general")

        def __init__(self, window):
            self.host = window
            self.with_values, self.with_names = QtWidgets.QCheckBox(), QtWidgets.QCheckBox()
            from fullseye_view_tools import path_of_choices, read_part, write_part
            keep = path_of_choices() is not None
            super().__init__(window, {"tr": said, "lang": self.code, "service": lambda: read_part("ask").get("service") if keep else None,
                                      "set_service": lambda key: write_part("ask", {"service": key}) if keep else None})
            row = QtWidgets.QHBoxLayout()
            for box in (self.with_values, self.with_names):
                row.addWidget(box)
                box.toggled.connect(lambda _on: self.refresh())
            row.addStretch(1)
            self.layout().insertLayout(self.layout().indexOf(self.stale), row)

        @staticmethod
        def code():
            from fullseye_view_widget import language
            return language()

        def retranslate(self):
            self.with_values.setText(word("Also hand over the values that the window shows"))
            self.with_values.setToolTip(word("Readings, statistics, conditions and the place you marked with its value. The picture itself is never handed over"))
            self.with_names.setText(word("Also hand over the names"))
            self.with_names.setToolTip(word("The name of the window and of the file. It may be the name of a person or a customer"))
            super().retranslate()

        def open_for(self, kind=None, **more):
            """Every opening starts without values and names: they go in only when somebody chooses it for this question."""
            for box in (self.with_values, self.with_names):
                blocked = box.blockSignals(True)
                box.setChecked(False)
                box.blockSignals(blocked)
            super().open_for(kind or "window", **more)

        def _label_kinds(self):
            blocked = self.kind_box.blockSignals(True)
            self.kind_box.setItemText(0, word("This window: %s") % ("W%d" % self.host.number))
            self.kind_box.setItemText(1, said(studio.S_KIND_GENERAL))
            self.kind_box.blockSignals(blocked)

        def _facts(self):
            return facts(self.host, self.with_values.isChecked(), self.with_names.isChecked())

        def _gather(self):
            for box in (self.with_values, self.with_names):
                box.setVisible(self.kind() == "window")
            self._payload, self._basis = {}, None
            if self.kind() == "window":
                text = self._call_facts()
                self._payload, self._basis = {"window": text}, ("window", text)

        def _call_facts(self):
            self._ctx["window"] = self._facts
            return self._call("window") or ""

        def _peek(self):
            return ("window", self._call_facts())

    return WindowAsk
