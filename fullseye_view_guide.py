# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What a window can do, said from the side of the person: first what one gets, then how. Behind the button with the question mark.

:func:`rows` is the part about the mouse, for one kind of window, the most useful first; the window adds its actions with their names and keys, so that the
list cannot miss one. A row may name an action: then a click on it does the thing. The words are for one line, in all languages of the windows."""
import os
import time

LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "hi")
HEAD = 26                                                        # height of the title of a chart, where a hint may come: below it there are values
TIMES = 3                                                        # so often a window tells its most useful action by itself, over all windows and days

#: The ways: (key of WORDS, ...) joined by " + "; a place follows in brackets.
WORDS = {
    "drag": ("drag", "引く", "拖动", "拖曳", "끌기", "ziehen", "खींचें"),
    "click": ("click", "クリック", "单击", "按一下", "클릭", "Klick", "क्लिक"),
    "double": ("double click", "ダブルクリック", "双击", "按兩下", "두 번 클릭", "Doppelklick", "डबल क्लिक"),
    "wheel": ("wheel", "ホイール", "滚轮", "滾輪", "휠", "Mausrad", "व्हील"),
    "right": ("right button", "右クリック", "右键", "右鍵", "오른쪽 버튼", "rechte Taste", "दायाँ बटन"),
    "on histogram": ("small bars under the name of a column", "列の名前の下の小さい棒グラフ", "列名下的小柱状图", "欄名下的小長條圖", "열 이름 아래의 작은 막대그래프", "kleine Balken unter dem Spaltennamen", "स्तंभ-नाम के नीचे की छोटी पट्टियाँ"),
    "on row": ("row of the table", "表の行", "表格的行", "表格的列", "표의 행", "Zeile der Tabelle", "तालिका की पंक्ति"),
    "on picture": ("picture", "画像", "图像", "影像", "이미지", "Bild", "चित्र"),
    "on time": ("row of frames below", "下のコマの列", "下方的帧列", "下方的影格列", "아래의 프레임 줄", "Bildreihe unten", "नीचे फ़्रेमों की पंक्ति"),
    "on inset": ("small window", "小窓", "小窗口", "小視窗", "작은 창", "kleines Fenster", "छोटी खिड़की"),
    "on corner": ("its lower right corner", "小窓の右下の角", "小窗口右下角", "小視窗右下角", "작은 창 오른쪽 아래 모서리", "seine Ecke unten rechts", "उसका निचला दायाँ कोना"),
    "on colours": ("colour bar", "色の帯", "色条", "色條", "색 막대", "Farbleiste", "रंग पट्टी"),
    "on end": ("white line on the colour bar", "色の帯の白い線", "色条上的白线", "色條上的白線", "색 막대의 흰 선", "weiße Linie der Farbleiste", "रंग पट्टी की सफ़ेद रेखा"),
    # what one gets
    "area": ("Show the AI “here”: an area", "「ここ」を AI に教える(範囲)", "告诉 AI“这里”(区域)", "告訴 AI「這裡」(區域)", "AI에게 “여기”를 알려 주기(영역)", "Der KI „hier“ zeigen: ein Bereich", "AI को “यहाँ” दिखाएँ: क्षेत्र"),
    "line": ("See the brightness along a line", "線の上の明るさを見る", "查看线上的亮度", "查看線上的亮度", "선 위의 밝기 보기", "Die Helligkeit auf einer Linie sehen", "रेखा पर चमक देखें"),
    "point": ("Show the AI “here”: a point", "「ここ」を AI に教える(点)", "告诉 AI“这里”(点)", "告訴 AI「這裡」(點)", "AI에게 “여기”를 알려 주기(점)", "Der KI „hier“ zeigen: ein Punkt", "AI को “यहाँ” दिखाएँ: बिंदु"),
    "above": ("Keep only what is larger than a value", "この値より大きい物だけ残す", "只保留大于此值的物体", "只保留大於此值的物體", "이 값보다 큰 것만 남기기", "Nur behalten, was größer als ein Wert ist", "इस मान से बड़े ही रखें"),
    "on number": ("a number of the table", "表の数字", "表中的数字", "表中的數字", "표의 숫자", "eine Zahl der Tabelle", "तालिका की संख्या"),
    "solo": ("Hide all small windows but one", "1 つだけ残して小窓を隠す", "只留一个，隐藏其他小窗口", "只留一個，隱藏其他小視窗", "하나만 남기고 작은 창 숨기기", "Alle kleinen Fenster bis auf eines ausblenden", "एक को छोड़ सभी छोटी खिड़कियाँ छिपाएँ"),
    "unmark": ("Remove the mark", "印を消す", "删除标记", "刪除標記", "표시 지우기", "Markierung entfernen", "चिह्न हटाएँ"),
    "zoom": ("Zoom in or out at the mouse", "カーソルの所を拡大・縮小", "在鼠标处放大或缩小", "在滑鼠處放大或縮小", "마우스 위치에서 확대·축소", "Am Mauszeiger vergrößern oder verkleinern", "माउस पर बड़ा या छोटा करें"),
    "pan": ("Move the enlarged picture", "拡大した画像を動かす", "移动放大的图像", "移動放大的影像", "확대한 이미지 이동", "Vergrößertes Bild verschieben", "बड़ा किया चित्र खिसकाएँ"),
    "whole": ("See the whole picture", "全体を見る", "查看整个图像", "查看整個影像", "전체 보기", "Das ganze Bild sehen", "पूरा चित्र देखें"),
    "all": ("See everything again", "全体を見る", "重新显示全部", "重新顯示全部", "전체 다시 보기", "Wieder alles sehen", "फिर सब देखें"),
    "menu": ("All actions for this place", "その場所でできる操作の一覧", "此处的所有操作", "此處的所有操作", "이 위치의 모든 동작", "Alle Aktionen an dieser Stelle", "यहाँ की सभी क्रियाएँ"),
    "range": ("Choose a range of values", "値の範囲を選ぶ", "选择数值范围", "選擇數值範圍", "값 범위 선택", "Einen Wertebereich wählen", "मानों की सीमा चुनें"),
    "large": ("Choose in a large chart", "大きいグラフで選ぶ", "在大图中选择", "在大圖中選擇", "큰 그래프에서 선택", "In einem großen Diagramm wählen", "बड़े चार्ट में चुनें"),
    "unrange": ("Remove the chosen range", "選んだ範囲を消す", "清除所选范围", "清除所選範圍", "선택한 범위 지우기", "Den gewählten Bereich entfernen", "चुनी हुई सीमा हटाएँ"),
    "limits": ("Set the limits for good and bad", "合否の限界を決める", "设定合格界限", "設定合格界限", "합격 한계 정하기", "Grenzen für gut und schlecht setzen", "अच्छे-बुरे की सीमा तय करें"),
    "region": ("Find the thing of a row in the picture", "表の物を画像で見つける", "在图像中找到表中的物体", "在影像中找到表中的物體", "표의 물체를 이미지에서 찾기", "Das Teil einer Zeile im Bild finden", "तालिका की वस्तु चित्र में ढूँढें"),
    "frame": ("Choose the regions in a rectangle", "四角で囲んで領域を選ぶ", "用矩形选择区域", "用矩形選擇區域", "사각형으로 영역 선택", "Regionen in einem Rechteck wählen", "आयत में क्षेत्र चुनें"),
    "more": ("Add a region to the choice, or take it away", "選択に領域を足す・外す", "添加或移除所选区域", "加入或移除所選區域", "선택에 영역 추가·제거", "Region zur Auswahl nehmen oder entfernen", "चयन में क्षेत्र जोड़ें या हटाएँ"),
    "part": ("Choose a range of brightness", "明るさの範囲を選ぶ", "选择亮度范围", "選擇亮度範圍", "밝기 범위 선택", "Einen Helligkeitsbereich wählen", "चमक की सीमा चुनें"),
    "axis": ("Move along the axis", "軸に沿って動かす", "沿轴移动", "沿軸移動", "축을 따라 이동", "Entlang der Achse verschieben", "अक्ष पर खिसकाएँ"),
    "points": ("Choose several points of the chart", "グラフの点をまとめて選ぶ", "一起选择图中的多个点", "一起選擇圖中的多個點", "그래프의 점을 한꺼번에 선택", "Mehrere Punkte des Diagramms wählen", "चार्ट के कई बिंदु चुनें"),
    "points more": ("Add points to the choice", "選択に点を足す", "添加所选的点", "加入所選的點", "선택에 점 추가", "Punkte zur Auswahl nehmen", "चयन में बिंदु जोड़ें"),
    "frame at": ("Go to a frame", "見たいコマへ動かす", "转到某一帧", "前往某一影格", "원하는 프레임으로 이동", "Zu einem Bild gehen", "किसी फ़्रेम पर जाएँ"),
    "loop": ("Repeat a part of the film", "動画の一部をくり返す", "重复播放视频的一段", "重複播放影片的一段", "동영상 일부 반복", "Einen Teil des Films wiederholen", "वीडियो का एक भाग दोहराएँ"),
    "time": ("Enlarge the time of the film", "動画の時間を拡大する", "放大视频的时间", "放大影片的時間", "동영상의 시간 확대", "Die Zeit des Films vergrößern", "वीडियो का समय बड़ा करें"),
    "all time": ("Show all frames in the time line", "時間の軸に全コマを表示", "时间轴显示全部帧", "時間軸顯示全部影格", "시간축에 모든 프레임 표시", "Alle Bilder in der Zeitachse zeigen", "समय रेखा में सभी फ़्रेम दिखाएँ"),
    "own": ("Open a small window as a window of its own", "小窓を別の窓で開く", "在独立窗口中打开小窗口", "在獨立視窗中開啟小視窗", "작은 창을 별도 창으로 열기", "Kleines Fenster als eigenes Fenster öffnen", "छोटी खिड़की को अलग खिड़की में खोलें"),
    "move": ("Move a small window", "小窓を動かす", "移动小窗口", "移動小視窗", "작은 창 이동", "Kleines Fenster verschieben", "छोटी खिड़की खिसकाएँ"),
    "size": ("Change the size of a small window", "小窓の大きさを変える", "改变小窗口大小", "改變小視窗大小", "작은 창 크기 변경", "Größe des kleinen Fensters ändern", "छोटी खिड़की का आकार बदलें"),
    "next": ("Go to the next small window", "次の小窓へ", "转到下一个小窗口", "前往下一個小視窗", "다음 작은 창으로", "Zum nächsten kleinen Fenster", "अगली छोटी खिड़की पर"),
    "shown": ("Change the range that gets the colours", "色の付く範囲を変える", "改变着色的范围", "改變著色的範圍", "색이 붙는 범위 변경", "Den eingefärbten Bereich ändern", "रंग वाली सीमा बदलें"),
    "full": ("Colours over the whole range", "色を全範囲に戻す", "颜色恢复全范围", "顏色恢復全範圍", "색을 전체 범위로", "Farben über den ganzen Bereich", "रंग पूरी सीमा पर"),
    "part of line": ("Choose a part of the line", "線の一部を選ぶ", "选择线的一部分", "選擇線的一部分", "선의 일부 선택", "Einen Teil der Linie wählen", "रेखा का एक भाग चुनें"),
    "part of chart": ("Choose the pixels of a part of the chart", "グラフの一部の画素を選ぶ", "选择图表某一部分的像素", "選擇圖表某一部分的像素", "그래프 일부의 화소 선택", "Die Pixel eines Teils des Diagramms wählen",
                      "चार्ट के एक भाग के पिक्सेल चुनें"),
    # the button and its list
    "title": ("What you can do", "できること", "可以做什么", "可以做什麼", "할 수 있는 것", "Was man tun kann", "क्या कर सकते हैं"),
    "mouse": ("With the mouse", "マウスで", "用鼠标", "用滑鼠", "마우스로", "Mit der Maus", "माउस से"),
    "window": ("Window", "窓", "窗口", "視窗", "창", "Fenster", "खिड़की"),
    "find": ("Find an action", "操作を探す", "查找操作", "尋找操作", "동작 찾기", "Aktion suchen", "क्रिया खोजें"),
    "none": ("Nothing found", "見つかりません", "未找到", "找不到", "찾을 수 없음", "Nichts gefunden", "कुछ नहीं मिला"),
    "rest": ("more under “%s”", "ほかは「%s」に", "更多见“%s”", "更多見「%s」", "나머지는 “%s”에", "mehr unter „%s“", "और “%s” में"),
    "never": ("Do not show again", "もう出さない", "不再显示", "不再顯示", "다시 표시 안 함", "Nicht mehr zeigen", "फिर न दिखाएँ"),
}

#: kind of window: (what, how, place or None, action or None), the most useful first.
ROWS = {
    "picture": (("area", "Shift drag", None, "mark_area"), ("zoom", "wheel", None, None), ("whole", "double", None, "fit"), ("pan", "drag", None, None),
              ("point", "click", None, None), ("unmark", "Shift click", None, "clear_mark"), ("menu", "right", None, None)),
    "features": (("range", "drag", "on histogram", None), ("large", "click", "on histogram", None), ("unrange", "double", "on histogram", None),
                 ("above", "right", "on number", None), ("region", "click", "on row", None), ("frame", "Shift drag", "on picture", "tool_frame"), ("more", "Ctrl click", "on picture", None),
                 ("limits", "Shift drag", "on histogram", None), ("menu", "right", None, None)),
    "chart": (("part", "drag", None, None), ("zoom", "wheel", None, None), ("all", "double", None, "fit"), ("axis", "Shift drag", None, None), ("menu", "right", None, None)),
    "plot": (("points", "drag", None, None), ("points more", "Ctrl drag", None, None), ("zoom", "wheel", None, None), ("all", "double", None, "fit"), ("menu", "right", None, None)),
    "video": (("frame at", "drag", "on time", None), ("loop", "Shift drag", "on time", None), ("time", "wheel", "on time", None), ("all time", "double", "on time", "whole_time"),
              ("area", "Shift drag", "on picture", None), ("zoom", "wheel", "on picture", None), ("whole", "double", "on picture", "fit"), ("menu", "right", None, None)),
}
LINE = (("line", "Ctrl drag", None, "mark_line"),)
INSETS = (("own", "double", "on inset", None), ("move", "drag", "on inset", None), ("size", "drag", "on corner", None), ("solo", "Ctrl+Shift+H", None, None), ("next", "F6", None, None))
COLOURS = (("shown", "drag", "on end", None), ("full", "double", "on colours", None))


def word(key):
    from fullseye_view_widget import language
    code = language()
    return WORDS[key][LANGUAGES.index(code) if code in LANGUAGES else 0]


def way(how, place=None):
    """``"Shift drag"`` in words: "Shift + drag (picture)"."""
    from fullseye_view_widget import language
    said = " + ".join(word(part) if part in WORDS else part for part in how.split())
    said = said[:1].upper() + said[1:]
    if place is None:
        return said
    return ("%s(%s)" if language() in ("ja", "zh", "tw") else "%s (%s)") % (said, word(place))


def rows(kind, lined=False, insets=False, colours=False, view="histogram"):
    """``[(what one gets, how, name of an action or None)]`` for the mouse in a window of this kind. A kind without a table of its own has none. *view*: which chart it is."""
    own = ROWS.get(kind, ())
    chosen = own[:1] + LINE * bool(lined and own) + own[1:] + INSETS * bool(insets) + COLOURS * bool(colours)
    part = {"histogram": "part", "profile": "part of line"}.get(view, "part of chart")
    return [(word(part if what == "part" else what), way(how, place), action) for what, how, place, action in chosen]


def hint(kind, *places, most=3):
    """Lines for a tooltip at one of these places: how, and what one gets."""
    told_of = [(what, how) for what, how, place, _action in (INSETS if kind == "insets" else ROWS[kind]) if place in places and how != "right"]
    return "\n".join("%s: %s" % (way(how), word(what)) for what, how in told_of[:most])


def found(entries, asked):
    """Those of ``[(group, what, how, ...)]`` in which every word that was asked for occurs."""
    asked = asked.casefold().split()
    return [e for e in entries if all(any(one in str(part).casefold() for part in e[:3]) for one in asked)]


#: What this process knows by itself: the file may be read-only.
_here = {"told": 0, "off": False}


def _count(kept):
    count = kept.get("told")
    return max(count if isinstance(count, int) else 0, _here["told"])


def to_tell():
    """Shall a window tell its most useful action by itself? Only the first few times, and never again after the cross."""
    from fullseye_view_tools import path_of_choices, read_part
    kept = read_part("guide")
    return path_of_choices() is not None and not _here["off"] and kept.get("off") is not True and _count(kept) < TIMES


def claim():
    """May this window tell it now? Asking and counting are one step, also when two processes ask at the same moment."""
    from fullseye_view_tools import path_of_choices
    if not to_tell():
        return False
    lock = os.path.abspath(path_of_choices()) + ".guide"
    try:
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        if os.path.exists(lock) and time.time() - os.path.getmtime(lock) > 10:                   # of a process that was ended in between
            os.unlink(lock)
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False                                             # another window is just telling it
    except OSError:                                              # nothing can be written there: this process counts for itself
        told()
        return True
    try:
        if not to_tell():
            return False
        told()
        return True
    finally:
        try:
            os.unlink(lock)
        except OSError:
            pass


def told(off=False):
    from fullseye_view_tools import read_part, write_part
    kept = read_part("guide")
    _here["told"], _here["off"] = _count(kept) + 1, _here["off"] or off
    for _ in range(10):                                          # Windows refuses it for a moment while another process reads the file
        if write_part("guide", {**kept, "told": _here["told"], **({"off": True} if off else {})}):
            break
        time.sleep(0.005)


def sheet_class(QtWidgets, QtGui, QtCore):
    """The class of the list: a field to find something, below it the rows. A click or Enter on a row with an action does it."""
    import studio_theme
    Qt = QtCore.Qt

    class Sheet(QtWidgets.QFrame):
        def __init__(self, window, entries):
            """*entries*: ``[(group, what, how, action or None)]``."""
            super().__init__(window, Qt.WindowType.Popup)
            self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.setObjectName("keys")
            self.setAccessibleName(word("title"))
            self.setStyleSheet(studio_theme.fill("#keys {{ background: {chrome}; border: 1px solid {line}; }} QTreeWidget {{ background: {chrome}; border: none; }}"))
            self.entries = entries
            box = QtWidgets.QVBoxLayout(self)
            box.setContentsMargins(8, 8, 8, 8)
            self.field = QtWidgets.QLineEdit(self)
            self.field.setPlaceholderText(word("find"))
            self.field.setAccessibleName(word("find"))
            self.field.setClearButtonEnabled(True)
            self.list = QtWidgets.QTreeWidget(self)
            self.list.setColumnCount(2)
            self.list.setHeaderHidden(True)
            self.list.setRootIsDecorated(False)
            self.list.setIndentation(10)
            self.list.setItemsExpandable(False)
            self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.list.setAccessibleName(word("title"))
            box.addWidget(self.field)
            box.addWidget(self.list)
            self.field.textChanged.connect(self.fill)
            self.field.returnPressed.connect(lambda: self.run(self.list.currentItem()))
            self.field.installEventFilter(self)
            self.list.itemClicked.connect(lambda item, _column: self.run(item))
            self.list.itemActivated.connect(lambda item, _column: self.run(item))
            self.fill("")
            self.setFocusProxy(self.field)
            metrics = self.fontMetrics()
            wide = [max([metrics.horizontalAdvance(e[i]) for e in entries] or [0]) + 34 for i in (1, 2)]
            screen = window.screen().availableGeometry()
            self.resize(min(sum(wide) + 40, 760, screen.width() - 20), min(sum(self.list.sizeHintForRow(0) + 1 for _ in range(len(entries) + 6)) + 50, 560, screen.height() - 40))
            room = self.width() - 40
            self.list.setColumnWidth(0, min(wide[0], max(room * 3 // 5, room - wide[1])))
            self.measure()

        def measure(self):
            """What does not fit into its column is read as a tooltip."""
            for i in range(self.list.topLevelItemCount()):
                head = self.list.topLevelItem(i)
                for item in map(head.child, range(head.childCount())):
                    for column, room in ((0, self.list.columnWidth(0) - 2 * self.list.indentation() - 8), (1, self.width() - self.list.columnWidth(0) - 40)):
                        item.setToolTip(column, item.text(column) if self.fontMetrics().horizontalAdvance(item.text(column)) > room else "")

        def fill(self, asked):
            self.list.clear()
            chosen, group, head = found(self.entries, asked), None, None
            for entry in chosen:
                if entry[0] != group:
                    group = entry[0]
                    head = QtWidgets.QTreeWidgetItem(self.list, [group])
                    head.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    head.setFirstColumnSpanned(True)
                    head.setForeground(0, QtGui.QColor(studio_theme.colour("accent_hi")))
                    head.setExpanded(True)
                item = QtWidgets.QTreeWidgetItem(head, [entry[1], entry[2]])
                item.setData(0, Qt.ItemDataRole.UserRole, self.entries.index(entry))
                if entry[3] is not None and not entry[3].isEnabled():
                    item.setForeground(0, QtGui.QColor(studio_theme.colour("muted")))
                item.setForeground(1, QtGui.QColor(studio_theme.colour("muted")))
            self.list.expandAll()
            if not chosen:
                QtWidgets.QTreeWidgetItem(self.list, [word("none")]).setFlags(Qt.ItemFlag.NoItemFlags)
            elif asked:
                self.list.setCurrentItem(self.list.topLevelItem(0).child(0))
            self.measure()

        def run(self, item):
            """Do it, when it is an action. What only the mouse can do stays a sentence."""
            index = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
            action = self.entries[index][3] if index is not None else None
            if action is not None and action.isEnabled():
                self.close()
                QtCore.QTimer.singleShot(0, action, action.trigger)

        def eventFilter(self, thing, event):
            if thing is self.field and event.type() == QtCore.QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                self.list.keyPressEvent(event)                   # the arrows go through the list while one still types
                return True
            return super().eventFilter(thing, event)

    return Sheet
