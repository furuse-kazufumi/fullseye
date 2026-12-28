# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What a window can do, said from the side of the person: first what one gets, then how. Behind the button with the question mark.

:func:`rows` is the part about the mouse, for one kind of window, the most useful first; the window adds its actions with their names and keys, so that the
list cannot miss one. A row may name an action: then a click on it does the thing. The words are for one line, in all languages of the windows."""

LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "hi")
TIMES = 3                                                        # so often a window tells its most useful action by itself, over all windows and days

#: The ways: (key of WORDS, ...) joined by " + "; a place follows in brackets.
WORDS = {
    "drag": ("drag", "ドラッグ", "拖动", "拖曳", "끌기", "ziehen", "खींचें"),
    "click": ("click", "クリック", "单击", "按一下", "클릭", "Klick", "क्लिक"),
    "double": ("double click", "ダブルクリック", "双击", "按兩下", "두 번 클릭", "Doppelklick", "डबल क्लिक"),
    "wheel": ("wheel", "ホイール", "滚轮", "滾輪", "휠", "Mausrad", "व्हील"),
    "right": ("right button", "右クリック", "右键", "右鍵", "오른쪽 버튼", "rechte Taste", "दायाँ बटन"),
    "on histogram": ("small histogram in the heading", "見出しの小さなヒストグラム", "表头的小直方图", "表頭的小直方圖", "머리글의 작은 히스토그램", "kleines Histogramm im Spaltenkopf", "शीर्षक का छोटा हिस्टोग्राम"),
    "on row": ("row of the table", "表の行", "表格的行", "表格的列", "표의 행", "Zeile der Tabelle", "तालिका की पंक्ति"),
    "on picture": ("picture", "画像", "图像", "影像", "이미지", "Bild", "चित्र"),
    "on time": ("time line", "時間の軸", "时间轴", "時間軸", "시간축", "Zeitachse", "समय रेखा"),
    "on inset": ("small window", "小窓", "小窗口", "小視窗", "작은 창", "kleines Fenster", "छोटी खिड़की"),
    "on corner": ("its lower right corner", "小窓の右下の角", "小窗口右下角", "小視窗右下角", "작은 창 오른쪽 아래 모서리", "seine Ecke unten rechts", "उसका निचला दायाँ कोना"),
    "on colours": ("colour bar", "色の帯", "色条", "色條", "색 막대", "Farbleiste", "रंग पट्टी"),
    "on end": ("an end of the colour bar", "色の帯の端", "色条的一端", "色條的一端", "색 막대의 끝", "ein Ende der Farbleiste", "रंग पट्टी का सिरा"),
    # what one gets
    "area": ("Mark an area and see its values", "範囲に印を付けて値を見る", "标记区域并查看数值", "標記區域並查看數值", "영역을 표시하고 값 보기", "Bereich markieren und seine Werte sehen", "क्षेत्र चिह्नित करें और मान देखें"),
    "line": ("Draw a line and see the grey values along it", "線を引いて断面の値を見る", "画线并查看沿线灰度", "畫線並查看沿線灰階", "선을 그어 단면 값 보기", "Linie ziehen und die Grauwerte entlang sehen", "रेखा खींचें और उस पर मान देखें"),
    "point": ("Mark a point", "点に印を付ける", "标记一点", "標記一點", "점 표시", "Punkt markieren", "बिंदु चिह्नित करें"),
    "unmark": ("Remove the mark", "印を消す", "删除标记", "刪除標記", "표시 지우기", "Markierung entfernen", "चिह्न हटाएँ"),
    "zoom": ("Zoom in or out at the mouse", "カーソルの所を拡大・縮小", "在鼠标处放大或缩小", "在滑鼠處放大或縮小", "마우스 위치에서 확대·축소", "Am Mauszeiger vergrößern oder verkleinern", "माउस पर बड़ा या छोटा करें"),
    "pan": ("Move the enlarged picture", "拡大した画像を動かす", "移动放大的图像", "移動放大的影像", "확대한 이미지 이동", "Vergrößertes Bild verschieben", "बड़ा किया चित्र खिसकाएँ"),
    "whole": ("See the whole picture", "全体を見る", "查看整个图像", "查看整個影像", "전체 보기", "Das ganze Bild sehen", "पूरा चित्र देखें"),
    "all": ("See everything again", "全体を見る", "重新显示全部", "重新顯示全部", "전체 다시 보기", "Wieder alles sehen", "फिर सब देखें"),
    "menu": ("All actions for this place", "その場所でできる操作の一覧", "此处的所有操作", "此處的所有操作", "이 위치의 모든 동작", "Alle Aktionen an dieser Stelle", "यहाँ की सभी क्रियाएँ"),
    "range": ("Show only regions in a range of values", "値の範囲で領域を絞る", "按数值范围筛选区域", "按數值範圍篩選區域", "값 범위로 영역 거르기", "Nur Regionen in einem Wertebereich zeigen", "मान-सीमा के क्षेत्र ही दिखाएँ"),
    "large": ("Open a large histogram", "大きなヒストグラムを開く", "打开大直方图", "開啟大直方圖", "큰 히스토그램 열기", "Großes Histogramm öffnen", "बड़ा हिस्टोग्राम खोलें"),
    "unrange": ("Remove the range", "範囲を解除", "取消范围", "取消範圍", "범위 해제", "Bereich entfernen", "सीमा हटाएँ"),
    "limits": ("Set the limits for good and bad", "合否の限界を決める", "设定合格界限", "設定合格界限", "합격 한계 정하기", "Grenzen für gut und schlecht setzen", "अच्छे-बुरे की सीमा तय करें"),
    "region": ("Go to the region of a row", "その行の領域を画像で見る", "转到该行的区域", "前往該列的區域", "그 행의 영역으로 이동", "Zur Region der Zeile gehen", "पंक्ति के क्षेत्र पर जाएँ"),
    "frame": ("Choose the regions in a rectangle", "四角で囲んで領域を選ぶ", "用矩形选择区域", "用矩形選擇區域", "사각형으로 영역 선택", "Regionen in einem Rechteck wählen", "आयत में क्षेत्र चुनें"),
    "more": ("Add a region to the choice, or take it away", "選択に領域を足す・外す", "添加或移除所选区域", "加入或移除所選區域", "선택에 영역 추가·제거", "Region zur Auswahl nehmen oder entfernen", "चयन में क्षेत्र जोड़ें या हटाएँ"),
    "part": ("Choose a range or move its ends", "範囲を選ぶ・端を動かす", "选择范围或移动两端", "選擇範圍或移動兩端", "범위 선택·끝 이동", "Bereich wählen oder seine Enden verschieben", "सीमा चुनें या सिरे खिसकाएँ"),
    "axis": ("Move along the axis", "軸に沿って動かす", "沿轴移动", "沿軸移動", "축을 따라 이동", "Entlang der Achse verschieben", "अक्ष पर खिसकाएँ"),
    "points": ("Choose points", "点を選ぶ", "选择点", "選擇點", "점 선택", "Punkte wählen", "बिंदु चुनें"),
    "points more": ("Add points to the choice", "選択に点を足す", "添加所选的点", "加入所選的點", "선택에 점 추가", "Punkte zur Auswahl nehmen", "चयन में बिंदु जोड़ें"),
    "frame at": ("Go to a frame", "見たいコマへ動かす", "转到某一帧", "前往某一影格", "원하는 프레임으로 이동", "Zu einem Bild gehen", "किसी फ़्रेम पर जाएँ"),
    "loop": ("Repeat a part", "一部を繰り返す", "循环播放一段", "循環播放一段", "일부 반복", "Einen Teil wiederholen", "एक भाग दोहराएँ"),
    "time": ("Enlarge the time line", "時間の軸を拡大", "放大时间轴", "放大時間軸", "시간축 확대", "Zeitachse vergrößern", "समय रेखा बड़ी करें"),
    "all time": ("Show all frames in the time line", "時間の軸に全コマを表示", "时间轴显示全部帧", "時間軸顯示全部影格", "시간축에 모든 프레임 표시", "Alle Bilder in der Zeitachse zeigen", "समय रेखा में सभी फ़्रेम दिखाएँ"),
    "own": ("Open a small window as a window of its own", "小窓を別の窓で開く", "在独立窗口中打开小窗口", "在獨立視窗中開啟小視窗", "작은 창을 별도 창으로 열기", "Kleines Fenster als eigenes Fenster öffnen", "छोटी खिड़की को अलग खिड़की में खोलें"),
    "move": ("Move a small window", "小窓を動かす", "移动小窗口", "移動小視窗", "작은 창 이동", "Kleines Fenster verschieben", "छोटी खिड़की खिसकाएँ"),
    "size": ("Change the size of a small window", "小窓の大きさを変える", "改变小窗口大小", "改變小視窗大小", "작은 창 크기 변경", "Größe des kleinen Fensters ändern", "छोटी खिड़की का आकार बदलें"),
    "next": ("Go to the next small window", "次の小窓へ", "转到下一个小窗口", "前往下一個小視窗", "다음 작은 창으로", "Zum nächsten kleinen Fenster", "अगली छोटी खिड़की पर"),
    "shown": ("Change the range of values that the colours show", "色で見せる値の範囲を変える", "改变颜色对应的数值范围", "改變顏色對應的數值範圍", "색이 나타내는 값 범위 변경", "Wertebereich der Farben ändern", "रंगों की मान-सीमा बदलें"),
    "full": ("Colours over the whole range", "色を全範囲に戻す", "颜色恢复全范围", "顏色恢復全範圍", "색을 전체 범위로", "Farben über den ganzen Bereich", "रंग पूरी सीमा पर"),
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
                 ("region", "double", "on row", None), ("frame", "Shift drag", "on picture", "tool_frame"), ("more", "Ctrl click", "on picture", None),
                 ("limits", "Shift drag", "on histogram", None), ("menu", "right", None, None)),
    "chart": (("part", "drag", None, None), ("zoom", "wheel", None, None), ("all", "double", None, "fit"), ("axis", "Shift drag", None, None), ("menu", "right", None, None)),
    "plot": (("points", "drag", None, None), ("points more", "Ctrl drag", None, None), ("zoom", "wheel", None, None), ("all", "double", None, "fit"), ("menu", "right", None, None)),
    "video": (("frame at", "drag", "on time", None), ("loop", "Shift drag", "on time", None), ("time", "wheel", "on time", None), ("all time", "double", "on time", "whole_time"),
              ("area", "Shift drag", "on picture", None), ("zoom", "wheel", "on picture", None), ("whole", "double", "on picture", "fit"), ("menu", "right", None, None)),
}
LINE = (("line", "Ctrl drag", None, "mark_line"),)
INSETS = (("own", "double", "on inset", None), ("move", "drag", "on inset", None), ("size", "drag", "on corner", None), ("next", "F6", None, None))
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


def rows(kind, lined=False, insets=False, colours=False):
    """``[(what one gets, how, name of an action or None)]`` for the mouse in a window of this kind. A kind without a table of its own has none."""
    own = ROWS.get(kind, ())
    chosen = own[:1] + LINE * bool(lined and own) + own[1:] + INSETS * bool(insets) + COLOURS * bool(colours)
    return [(word(what), way(how, place), action) for what, how, place, action in chosen]


def found(entries, asked):
    """Those of ``[(group, what, how, ...)]`` in which every word that was asked for occurs."""
    asked = asked.casefold().split()
    return [e for e in entries if all(any(one in str(part).casefold() for part in e[:3]) for one in asked)]


def to_tell():
    """Shall a window tell its most useful action by itself? Only the first few times, and never again after the cross."""
    from fullseye_view_tools import path_of_choices, read_part
    kept = read_part("guide")
    count = kept.get("told")
    return path_of_choices() is not None and kept.get("off") is not True and (count if isinstance(count, int) else 0) < TIMES


def told(off=False):
    from fullseye_view_tools import read_part, write_part
    kept = read_part("guide")
    count = kept.get("told")
    write_part("guide", {"told": (count if isinstance(count, int) else 0) + 1, "off": True} if off else {**kept, "told": (count if isinstance(count, int) else 0) + 1})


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
            self.list.setColumnWidth(0, min(wide[0], self.width() * 3 // 5))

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
                for column in (0, 1):
                    item.setToolTip(column, entry[column + 1] if self.fontMetrics().horizontalAdvance(entry[column + 1]) > 400 else "")
                if entry[3] is not None and not entry[3].isEnabled():
                    item.setForeground(0, QtGui.QColor(studio_theme.colour("muted")))
                item.setForeground(1, QtGui.QColor(studio_theme.colour("muted")))
            self.list.expandAll()
            if not chosen:
                QtWidgets.QTreeWidgetItem(self.list, [word("none")]).setFlags(Qt.ItemFlag.NoItemFlags)
            elif asked:
                self.list.setCurrentItem(self.list.topLevelItem(0).child(0))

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
