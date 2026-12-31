# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The picture inside a viewer window: draw, zoom, drag, value under the mouse, copy, save.

It looks and behaves like the image window of Fullseye Studio (same colours, icons, words and gestures) without
loading Studio. Qt is handed in by the caller, so importing this module costs nothing. :func:`pane_class` returns
the pane for pictures; what every pane offers is written in ``fullseye_view_service.PANE``.
"""
from __future__ import annotations

import json
import math
import os
import re
from defs_io import _open_temporary
import time
from pathlib import Path

import numpy as np

import fullseye_view_tips as tips
import fullseye_time_widget
import fullseye_view_colours
import fullseye_view_insets
import fullseye_view_insets_model
import studio_theme
from argcheck import finite_numbers as _numbers
from fullseye_view_insets_words import tr as tr_inset
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _band, _drag_in_view, _finer, _grab_picture, _guard_paint, _seen_at

_DRAWN = (".svg", ".html", ".htm", ".docx", ".pptx")            # files of what is seen, also without ".seen" in the name
PIXELS_FROM = 12                                                 # pixels of the screen for one of the picture: then their borders are drawn

# --------------------------------------------------------------------------- #
# words
# --------------------------------------------------------------------------- #
LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "hi")
LIVE_SECONDS = 2                                                 # pictures that come faster than this are one going on, no other picture
#: Words that the table of Studio (``studio_assets/i18n.json``) does not have: ja, zh, tw, ko, de, hi.
_WORDS = {
    "Preparing…": ("準備中…", "正在准备…", "正在準備…", "준비 중…", "Wird vorbereitet…", "तैयारी हो रही है…"),
    "Fit to window": ("窓に合わせる", "适合窗口", "符合視窗", "창에 맞추기", "An Fenster anpassen", "विंडो में फ़िट करें"),
    "Actual size (1:1)": ("実寸 (1:1)", "实际大小 (1:1)", "實際大小 (1:1)", "실제 크기 (1:1)", "Originalgröße (1:1)", "वास्तविक आकार (1:1)"),
    "Zoom in": ("拡大", "放大", "放大", "확대", "Vergrößern", "ज़ूम इन"),
    "Zoom out": ("縮小", "缩小", "縮小", "축소", "Verkleinern", "ज़ूम आउट"),
    "Copy only the original picture": ("元の画像だけをコピー", "仅复制原始图像", "僅複製原始影像", "원본 이미지만 복사", "Nur das Originalbild kopieren", "केवल मूल छवि कॉपी करें"),
    "Copy in these colours": ("この色のままコピー(色の帯つき)", "按当前颜色复制(含颜色条)", "按目前顏色複製(含色條)", "이 색 그대로 복사(색 막대 포함)",
                              "In diesen Farben kopieren (mit Farbskala)", "इन्हीं रंगों में कॉपी करें (रंग पट्टी सहित)"),
    "Copy as seen in the window": ("見えているとおりにコピー", "按窗口所见复制", "按視窗所見複製", "창에 보이는 그대로 복사", "Wie im Fenster zu sehen kopieren",
                                   "विंडो में जैसा दिखता है वैसा कॉपी करें"),
    "Save only the original picture…": ("元の画像だけを保存…", "仅保存原始图像…", "僅儲存原始影像…", "원본 이미지만 저장…", "Nur das Originalbild speichern…", "केवल मूल छवि सहेजें…"),
    "Save in these colours…": ("この色のまま保存(色の帯つき)…", "按当前颜色保存(含颜色条)…", "按目前顏色儲存(含色條)…", "이 색 그대로 저장(색 막대 포함)…",
                               "In diesen Farben speichern (mit Farbskala)…", "इन्हीं रंगों में सहेजें (रंग पट्टी सहित)…"),
    "Save as seen in the window…": ("見えているとおりに保存…", "按窗口所见保存…", "按視窗所見儲存…", "창에 보이는 그대로 저장…", "Wie im Fenster zu sehen speichern…",
                                    "विंडो में जैसा दिखता है वैसा सहेजें…"),
    "Laid over the content": ("重ねて出す物", "叠加显示的内容", "疊加顯示的內容", "겹쳐 표시하는 것", "Einblendungen", "ऊपर दिखने वाली चीज़ें"),
    "Hide all that is laid over the content": ("重ねた物を全部隠す", "隐藏全部叠加内容", "隱藏全部疊加內容", "겹친 것을 모두 숨기기", "Alle Einblendungen ausblenden",
                                               "ऊपर की सभी चीज़ें छिपाएँ"),
    "Show it again": ("隠した物を戻す", "恢复隐藏的内容", "恢復隱藏的內容", "숨긴 것을 되돌리기", "Einblendungen wieder zeigen", "छिपाई हुई चीज़ें फिर दिखाएँ"),
    "Nothing is laid over this content": ("この窓には重ねた物がありません", "此窗口没有叠加内容", "此視窗沒有疊加內容", "이 창에는 겹친 것이 없습니다", "Hier gibt es keine Einblendungen",
                                          "इस विंडो में ऊपर कुछ नहीं है"),
    "Tidy for a screenshot": ("画面を撮る用にすっきりさせる", "整理画面以便截图", "整理畫面以便截圖", "화면 캡처용으로 깔끔하게", "Für ein Bildschirmfoto aufräumen",
                              "स्क्रीनशॉट के लिए साफ़ करें"),
    "Bring everything back (Esc)": ("全部を元に戻す (Esc)", "全部恢复 (Esc)", "全部恢復 (Esc)", "모두 되돌리기 (Esc)", "Alles wieder zeigen (Esc)", "सब कुछ वापस लाएँ (Esc)"),
    "Esc or the right mouse button brings everything back": (
        "Esc か右クリックで元に戻ります", "按 Esc 或点击右键即可恢复", "按 Esc 或按右鍵即可恢復", "Esc 또는 마우스 오른쪽 버튼으로 되돌립니다", "Esc oder die rechte Maustaste bringt alles zurück",
        "Esc या दायाँ क्लिक सब कुछ वापस लाता है"),
    "the mark is set, but marks are hidden": ("印を付けました(印は隠してあります)", "已做标记(标记处于隐藏状态)", "已做標記(標記處於隱藏狀態)", "표시했습니다(표시는 숨겨져 있음)",
                                              "Markierung gesetzt (Markierungen sind ausgeblendet)", "चिह्न लगा दिया (चिह्न छिपे हुए हैं)"),
    "without: %s": ("隠してある物: %s", "未包含: %s", "未包含: %s", "빠진 것: %s", "ohne: %s", "इसके बिना: %s"),
    "Mark (cross, rectangle)": ("付けた印(十字・矩形)", "标记(十字、矩形)", "標記(十字、矩形)", "표시(십자, 사각형)", "Markierung (Kreuz, Rechteck)", "चिह्न (क्रॉस, आयत)"),
    "What is selected": ("選んだ所", "所选内容", "所選內容", "선택한 것", "Auswahl", "चुना हुआ"),
    "Colours and outlines of the regions": ("領域の色と輪郭", "区域的颜色和轮廓", "區域的顏色和輪廓", "영역의 색과 윤곽", "Farben und Umrisse der Regionen", "क्षेत्रों के रंग और रूपरेखा"),
    "Numbers of the regions": ("領域の番号", "区域编号", "區域編號", "영역 번호", "Nummern der Regionen", "क्षेत्रों की संख्याएँ"),
    "Borders and values of the pixels": ("画素の境目と値", "像素边界和数值", "像素邊界和數值", "픽셀 경계와 값", "Pixelgrenzen und -werte", "पिक्सेल की सीमाएँ और मान"),
    "Names": ("名前", "名称", "名稱", "이름", "Namen", "नाम"),
    "Dimensions": ("寸法", "尺寸", "尺寸", "치수", "Maße", "माप"),
    "Axes": ("軸", "坐标轴", "座標軸", "축", "Achsen", "अक्ष"),
    "Lines of the limits": ("限界の線", "限值线", "限值線", "한계선", "Grenzlinien", "सीमा रेखाएँ"),
    "Lines of the time": ("時刻の線", "时间线", "時間線", "시각 선", "Zeitlinien", "समय रेखाएँ"),
    "Captions": ("説明の字", "说明文字", "說明文字", "설명 글자", "Beschriftungen", "विवरण"),
    "Colour bar": ("色の帯", "颜色条", "色條", "색 막대", "Farbskala", "रंग पट्टी"),
    "Legend": ("凡例", "图例", "圖例", "범례", "Legende", "संकेत सूची"),
    "Scale bar": ("目盛の棒", "比例尺", "比例尺", "눈금 막대", "Maßstab", "पैमाना"),
    "Small windows": ("小窓", "小窗口", "小視窗", "작은 창", "Kleine Fenster", "छोटी विंडो"),
    "Overview": ("全体図", "全览图", "全覽圖", "전체 그림", "Übersicht", "पूरा दृश्य"),
    "Copy position and value": ("位置と値をコピー", "复制位置和数值", "複製位置與數值", "위치와 값 복사", "Position und Wert kopieren",
                                "स्थिति और मान कॉपी करें"),
    "Close all windows": ("すべての窓を閉じる", "关闭所有窗口", "關閉所有視窗", "모든 창 닫기", "Alle Fenster schließen", "सभी विंडो बंद करें"),
    "Rename the conversation": ("会話の名前を変える", "重命名此对话", "重新命名此對話", "대화 이름 바꾸기", "Gespräch umbenennen", "बातचीत का नाम बदलें"),
    "Pin": ("固定", "固定", "釘選", "고정", "Fest", "पिन"),
    "Top": ("手前", "置顶", "置頂", "앞에", "Vorn", "आगे"),
    "Pin: it stays here until you close it": (
        "ピン留め: 自分で閉じるまでここに残ります", "固定: 在您关闭之前一直留在这里", "釘選: 在您關閉之前一直留在這裡", "고정: 직접 닫을 때까지 여기에 남음",
        "Anheften: bleibt hier, bis Sie es schließen", "पिन: जब तक आप बंद न करें, यहीं रहेगी"),
    "Menu": ("メニュー", "菜单", "選單", "메뉴", "Menü", "मेन्यू"),
    "Everything that this window can do, with names and keys": (
        "この窓でできる事の全部。名前とキーつき", "此窗口的全部功能, 附名称和按键", "此視窗的全部功能, 附名稱和按鍵", "이 창에서 할 수 있는 모든 것, 이름과 키 포함",
        "Alles, was dieses Fenster kann, mit Namen und Tasten", "यह विंडो जो कुछ कर सकती है, नाम और कुंजियों के साथ"),
    "View": ("表示", "显示", "顯示", "보기", "Ansicht", "दृश्य"),
    "Window": ("窓", "窗口", "視窗", "창", "Fenster", "विंडो"),
    "Buttons: automatic side": ("ボタンの列: 置く側は自動", "按钮栏: 自动选择位置", "按鈕列: 自動選擇位置", "버튼 줄: 위치 자동", "Schaltflächen: Seite automatisch",
                                "बटन: जगह अपने आप"),
    "Buttons: on top": ("ボタンの列: 上に横並び", "按钮栏: 在上方", "按鈕列: 在上方", "버튼 줄: 위쪽", "Schaltflächen: oben", "बटन: ऊपर"),
    "Buttons: at the left": ("ボタンの列: 左に縦並び", "按钮栏: 在左侧", "按鈕列: 在左側", "버튼 줄: 왼쪽", "Schaltflächen: links", "बटन: बाईं ओर"),
    "Buttons: at the bottom": ("ボタンの列: 下に横並び", "按钮栏: 在下方", "按鈕列: 在下方", "버튼 줄: 아래쪽", "Schaltflächen: unten", "बटन: नीचे"),
    "Buttons: at the right": ("ボタンの列: 右に縦並び", "按钮栏: 在右侧", "按鈕列: 在右側", "버튼 줄: 오른쪽", "Schaltflächen: rechts", "बटन: दाईं ओर"),
    "Buttons": ("ボタンの列", "按钮栏", "按鈕列", "버튼 줄", "Schaltflächen", "बटन"),
    "Always show the buttons": ("ボタンの列をいつも出す", "始终显示按钮栏", "永遠顯示按鈕列", "버튼 줄을 항상 표시", "Schaltflächen immer zeigen", "बटन हमेशा दिखाएँ"),
    "Hide the buttons (they come at the edge)": (
        "ボタンの列を隠す(端に寄せると出る)", "隐藏按钮栏(鼠标移到边缘时出现)", "隱藏按鈕列(滑鼠移到邊緣時出現)", "버튼 줄 숨기기(가장자리로 가면 나타남)",
        "Schaltflächen ausblenden (am Rand erscheinen sie)", "बटन छिपाएँ (किनारे पर जाने से दिखेंगे)"),
    "Small pictures": ("小さな絵の一覧", "缩略图栏", "縮圖列", "작은 그림 목록", "Kleine Bilder", "छोटे चित्र"),
    "Small pictures: at the bottom": ("小さな絵の一覧: 下", "缩略图栏: 在下方", "縮圖列: 在下方", "작은 그림 목록: 아래쪽", "Kleine Bilder: unten", "छोटे चित्र: नीचे"),
    "Small pictures: on top": ("小さな絵の一覧: 上", "缩略图栏: 在上方", "縮圖列: 在上方", "작은 그림 목록: 위쪽", "Kleine Bilder: oben", "छोटे चित्र: ऊपर"),
    "Small pictures: at the left": ("小さな絵の一覧: 左", "缩略图栏: 在左侧", "縮圖列: 在左側", "작은 그림 목록: 왼쪽", "Kleine Bilder: links", "छोटे चित्र: बाईं ओर"),
    "Small pictures: at the right": ("小さな絵の一覧: 右", "缩略图栏: 在右侧", "縮圖列: 在右側", "작은 그림 목록: 오른쪽", "Kleine Bilder: rechts",
                                     "छोटे चित्र: दाईं ओर"),
    "Show the small pictures from two on": ("小さな絵の一覧を 2 枚以上の時に出す", "有两张以上时显示缩略图栏", "有兩張以上時顯示縮圖列", "두 장부터 작은 그림 목록 표시",
                                            "Kleine Bilder ab zwei zeigen", "दो या अधिक होने पर छोटे चित्र दिखाएँ"),
    "Always show the small pictures": ("小さな絵の一覧をいつも出す", "始终显示缩略图栏", "永遠顯示縮圖列", "작은 그림 목록을 항상 표시", "Kleine Bilder immer zeigen",
                                       "छोटे चित्र हमेशा दिखाएँ"),
    "Hide the small pictures (they come at the edge)": (
        "小さな絵の一覧を隠す(端に寄せると出る)", "隐藏缩略图栏(鼠标移到边缘时出现)", "隱藏縮圖列(滑鼠移到邊緣時出現)", "작은 그림 목록 숨기기(가장자리로 가면 나타남)",
        "Kleine Bilder ausblenden (am Rand erscheinen sie)", "छोटे चित्र छिपाएँ (किनारे पर जाने से दिखेंगे)"),
    "Cube": ("向きの立方体", "方向立方体", "方向立方體", "방향 큐브", "Würfel", "दिशा घन"),
    "Cube: top right": ("立方体: 右上", "立方体: 右上", "立方體: 右上", "큐브: 오른쪽 위", "Würfel: oben rechts", "घन: ऊपर दाएँ"),
    "Cube: top left": ("立方体: 左上", "立方体: 左上", "立方體: 左上", "큐브: 왼쪽 위", "Würfel: oben links", "घन: ऊपर बाएँ"),
    "Cube: bottom right": ("立方体: 右下", "立方体: 右下", "立方體: 右下", "큐브: 오른쪽 아래", "Würfel: unten rechts", "घन: नीचे दाएँ"),
    "Cube: bottom left": ("立方体: 左下", "立方体: 左下", "立方體: 左下", "큐브: 왼쪽 아래", "Würfel: unten links", "घन: नीचे बाएँ"),
    "Always show the cube": ("立方体をいつも出す", "始终显示立方体", "永遠顯示立方體", "큐브를 항상 표시", "Würfel immer zeigen", "घन हमेशा दिखाएँ"),
    "Hide the cube (it comes in its corner)": (
        "立方体を隠す(隅に寄せると出る)", "隐藏立方体(鼠标移到该角时出现)", "隱藏立方體(滑鼠移到該角時出現)", "큐브 숨기기(모서리로 가면 나타남)",
        "Würfel ausblenden (in der Ecke erscheint er)", "घन छिपाएँ (कोने में जाने से दिखेगा)"),
    "Go to the buttons": ("ボタンの列へ移る", "移到按钮栏", "移到按鈕列", "버튼 줄로 이동", "Zu den Schaltflächen", "बटनों पर जाएँ"),
    "Select": ("選ぶ", "选择", "選取", "선택", "Auswählen", "चुनें"),
    "Table": ("表", "表格", "表格", "표", "Tabelle", "तालिका"),
    "Chart": ("グラフ", "图表", "圖表", "그래프", "Diagramm", "चार्ट"),
    "3-D view": ("3D の表示", "三维视图", "三維檢視", "3D 보기", "3-D-Ansicht", "3-D दृश्य"),
    "Text": ("文字", "文本", "文字", "텍스트", "Text", "पाठ"),
    "Film": ("動画", "视频", "影片", "동영상", "Film", "वीडियो"),
    "Lens": ("レンズ", "镜头", "鏡頭", "렌즈", "Objektiv", "लेंस"),
    "More": ("そのほか", "更多", "更多", "더 보기", "Mehr", "और"),
    "Copy and save": ("コピーと保存", "复制和保存", "複製與儲存", "복사와 저장", "Kopieren und speichern", "कॉपी और सहेजें"),
    "Hints for the mouse": ("マウス操作のヒント", "鼠标操作提示", "滑鼠操作提示", "마우스 조작 힌트", "Hinweise zur Maus", "माउस के संकेत"),
    "Mark an area": ("範囲に印を付ける", "标记区域", "標記區域", "영역 표시", "Bereich markieren", "क्षेत्र चिह्नित करें"),
    "Mark an area: drag in the picture (or Shift + drag)": ("範囲に印を付ける: 画像の上で引く(または Shift+ドラッグ)", "标记区域: 在图像上拖动(或 Shift+拖动)", "標記區域: 在影像上拖曳(或 Shift+拖曳)",
        "영역 표시: 이미지에서 끌기(또는 Shift+끌기)", "Bereich markieren: im Bild ziehen (oder Umschalt + Ziehen)", "क्षेत्र चिह्नित करें: चित्र में खींचें (या Shift + खींचें)"),
    "Remove the mark": ("印を消す", "删除标记", "刪除標記", "표시 지우기", "Markierung entfernen", "चिह्न हटाएँ"),
    "Draw a profile line": ("断面の線を引く", "画剖面线", "畫剖面線", "단면선 그리기", "Profillinie ziehen", "प्रोफ़ाइल रेखा खींचें"),
    "Draw a profile line: drag in the picture (or Ctrl + drag)": ("断面の線を引く: 画像の上で引く(または Ctrl+ドラッグ)", "画剖面线: 在图像上拖动(或 Ctrl+拖动)", "畫剖面線: 在影像上拖曳(或 Ctrl+拖曳)",
        "단면선 그리기: 이미지에서 끌기(또는 Ctrl+끌기)", "Profillinie: im Bild ziehen (oder Strg + Ziehen)", "प्रोफ़ाइल रेखा: चित्र में खींचें (या Ctrl + खींचें)"),
    "Arrange the windows side by side": ("窓を並べる", "并排排列窗口", "並排排列視窗", "창을 나란히 정렬", "Fenster nebeneinander anordnen", "विंडो साथ-साथ रखें"),
    "wheel": ("ホイール", "滚轮", "滾輪", "휠", "Mausrad", "व्हील"),
    "Always in front": ("いつも手前に表示", "始终置顶", "永遠在最上層", "항상 위에", "Immer im Vordergrund", "हमेशा सबसे आगे"),
    "mark: %s. The AI knows it as \"here\" (Esc removes it)": (
        "印: %s。AI には「ここ」で伝わります(Esc で消す)", "标记: %s。对 AI 说“这里”即指此处(Esc 清除)", "標記: %s。對 AI 說「這裡」即指此處(Esc 清除)",
        "표시: %s. AI에게 \"여기\"라고 하면 통합니다(Esc로 지움)", "Marke: %s. Die KI kennt sie als \"hier\" (Esc entfernt sie)",
        "निशान: %s। AI इसे \"यहाँ\" के नाम से जानता है (Esc से हटाएँ)"),
    "Rename": ("名前を変える", "重命名", "重新命名", "이름 바꾸기", "Umbenennen", "नाम बदलें"),
    "copied": ("コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "कॉपी किया गया"),
    "not copied: %s": ("コピーできませんでした: %s", "未能复制: %s", "無法複製: %s", "복사하지 못했습니다: %s", "nicht kopiert: %s", "कॉपी नहीं हो सका: %s"),
    "saved: %s": ("保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "सहेजा गया: %s"),
    "not opened: %s": ("開けませんでした: %s", "未能打开: %s", "無法開啟: %s", "열지 못했습니다: %s", "nicht geöffnet: %s", "खोला नहीं गया: %s"),
    "not saved: %s": ("保存できませんでした: %s", "未能保存: %s", "無法儲存: %s", "저장하지 못했습니다: %s", "nicht gespeichert: %s", "सहेजा नहीं गया: %s"),
    "stretched: %s is black, %s is white": ("明るさを広げて表示: %s が黒、%s が白", "已拉伸显示: %s 为黑, %s 为白", "已拉伸顯示: %s 為黑, %s 為白",
                                            "밝기를 늘려 표시: %s = 검정, %s = 흰색", "gespreizt: %s ist schwarz, %s ist weiß",
                                            "फैलाकर दिखाया: %s काला, %s सफ़ेद"),
    "%s of %s bits used": ("%s ビット使用(全 %s ビット)", "使用 %s 位(共 %s 位)", "使用 %s 位元(共 %s 位元)", "%s비트 사용(전체 %s비트)",
                           "%s von %s Bit benutzt", "%s बिट उपयोग में (कुल %s)"),
    "every pixel is %s": ("全画素が %s", "所有像素均为 %s", "所有像素皆為 %s", "모든 화소가 %s", "jedes Pixel ist %s", "हर पिक्सेल %s है"),
    "values %s and %s shown as black and white": ("値 %s と %s を黒と白で表示", "值 %s 和 %s 显示为黑和白", "值 %s 與 %s 顯示為黑與白",
                                                  "값 %s과 %s을 검정과 흰색으로 표시", "Werte %s und %s als Schwarz und Weiß",
                                                  "मान %s और %s काले और सफ़ेद में"),
    "NaN or infinite pixels are black": ("NaN・無限大の画素は黒", "NaN 或无穷像素为黑色", "NaN 或無限大像素為黑色", "NaN·무한대 화소는 검정",
                                         "NaN und unendliche Pixel sind schwarz", "NaN या अनंत पिक्सेल काले हैं"),
    "each number has its own colour": ("番号ごとに色分け", "每个编号一种颜色", "每個編號一種顏色", "번호마다 다른 색", "jede Nummer hat ihre Farbe",
                                       "हर संख्या का अलग रंग"),
    "first of %s pictures in the file": ("ファイル内 %s 枚の 1 枚目", "文件中 %s 张图的第 1 张", "檔案中 %s 張圖的第 1 張", "파일 안 %s장 중 첫 장",
                                         "erstes von %s Bildern der Datei", "फ़ाइल की %s छवियों में पहली"),
}
_table = None
_language = None


def language(code=None):
    """The language of the windows: asked for, ``FULLSEYE_LANG``, the one chosen in Studio, or that of the system."""
    global _language
    if code is not None:
        _language = code if code in LANGUAGES else "en"
    if _language is None:
        asked = os.environ.get("FULLSEYE_LANG", "").strip().lower()
        if not asked:
            try:
                from studio_settings import open_settings
                asked = str(open_settings().value("lang") or "")
            except Exception:                                    # noqa: BLE001 - no settings: the system decides
                asked = ""
        if asked not in LANGUAGES:
            from PySide6 import QtCore
            asked = QtCore.QLocale.system().name()
        parts = asked.replace("-", "_").lower().split("_")
        base = parts[0]
        if base == "zh":
            base = "tw" if set(parts[1:]) & {"tw", "hk", "mo", "hant"} else "zh"
        _language = base if base in LANGUAGES else "en"
    return _language


def tr(text):
    """A word of the user interface in the current language (the table of Studio first, then the words above)."""
    global _table
    code = language()
    if code == "en" or not text:
        return text
    if _table is None:
        try:
            path = Path(__file__).resolve().parent / "studio_assets" / "i18n.json"
            _table = json.loads(path.read_text("utf-8")).get("strings", {})
        except (OSError, ValueError):
            _table = {}
    if text in _WORDS:
        return _WORDS[text][LANGUAGES.index(code) - 1]
    return _table.get(text, {}).get(code, text)


def tr_note(note):
    """A note of ``fullseye_view_source`` in the current language: the numbers in it stay."""
    if language() == "en" or not note:
        return note
    done = []
    for part in note.split("; "):
        numbers = re.findall(r"-?\d[\d.]*(?:e[-+]?\d+)?", part)
        template = re.sub(r"-?\d[\d.]*(?:e[-+]?\d+)?", "%s", part)
        word = tr(template)
        done.append(word % tuple(numbers) if word != template and word.count("%s") == len(numbers) else part)
    return "; ".join(done)


# --------------------------------------------------------------------------- #
# icons (the drawings of Studio on their 20 x 20 grid)
# --------------------------------------------------------------------------- #
def icon(QtGui, QtCore, name, colour=None, px=40):
    """A line icon in the style of Studio: fit, actual, zin, zout, save, copy, pin, pin_off, front, front_off, left, right;
    for regions move, pick, frame (each with _on: filled), whole, touch, clear; eye, eye_off (crossed out)."""
    pm = QtGui.QPixmap(px * 2, px * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(pm) as p:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        s = px / 20.0
        ink = QtGui.QColor(colour or studio_theme.colour("text"))
        pen = QtGui.QPen(ink)
        pen.setWidthF(1.8 * s)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)

        def line(*c):
            p.drawLine(QtCore.QPointF(c[0] * s, c[1] * s), QtCore.QPointF(c[2] * s, c[3] * s))

        def rect(x, y, w, h, r):
            p.drawRoundedRect(QtCore.QRectF(x * s, y * s, w * s, h * s), r * s, r * s)

        def ring(x, y, w, h, fill=False):
            p.setBrush(ink if fill else QtCore.Qt.BrushStyle.NoBrush)
            p.drawEllipse(QtCore.QRectF(x * s, y * s, w * s, h * s))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)

        if name == "help":                                           # the question mark of Studio and of the pages, in the colours of the window
            ring(3, 3, 14, 14)
            letters = p.font()
            letters.setPixelSize(round(10.5 * s))
            letters.setBold(True)
            p.setFont(letters)
            p.drawText(QtCore.QRectF(3 * s, 3 * s, 14 * s, 14 * s), int(QtCore.Qt.AlignmentFlag.AlignCenter), "?")
        elif name == "mark_area":                                      # a dashed rectangle with a corner to drag
            for c in ((4, 4, 6.5, 4), (9.5, 4, 12, 4), (15, 4, 16, 4), (4, 4, 4, 6.5), (4, 9.5, 4, 12), (16, 4, 16, 6.5), (4, 15, 4, 16), (4, 16, 6.5, 16), (9.5, 16, 11, 16), (16, 9, 16, 10.5)):
                line(*c)
            ring(13, 13, 4, 4, True)
        elif name == "mark_line":                                    # a line between two ends
            line(5.5, 14.5, 14.5, 5.5)
            ring(3, 13, 4, 4, True)
            ring(13, 3, 4, 4, True)
        elif name in ("zin", "zout"):
            ring(4, 4, 9, 9)
            line(12, 12, 16.5, 16.5)
            line(6, 8.5, 11, 8.5)
            if name == "zin":
                line(8.5, 6, 8.5, 11)
        elif name == "fit":
            for c in ((4, 7, 4, 4), (4, 4, 7, 4), (16, 7, 16, 4), (16, 4, 13, 4), (4, 13, 4, 16), (4, 16, 7, 16), (16, 13, 16, 16), (16, 16, 13, 16)):
                line(*c)
        elif name == "actual":
            rect(6, 6, 8, 8, 1.0)
            ring(9.2, 9.2, 1.6, 1.6, True)
        elif name == "save":
            rect(4, 4, 12, 12, 1.2)
            rect(7, 4, 4.5, 3.6, 0.2)
            rect(6.5, 10.5, 7, 4.5, 0.2)
        elif name == "copy":
            rect(7.5, 7.5, 8.5, 8.5, 1.2)
            for c in ((4, 12, 4, 5.2), (5.2, 4, 12, 4), (4, 5.2, 5.2, 4), (12, 4, 12.6, 4.6)):
                line(*c)
        elif name in ("pin", "pin_off"):                             # stuck in: upright and filled; not: lying askew, only its outline
            if name == "pin_off":
                p.translate(10 * s, 10 * s)
                p.rotate(45)
                p.translate(-10 * s, -10 * s)
            p.setBrush(ink if name == "pin" else QtCore.Qt.BrushStyle.NoBrush)
            p.drawPolygon([QtCore.QPointF(x * s, y * s) for x, y in ((7.5, 3.5), (12.5, 3.5), (12, 9), (14.5, 11.5), (5.5, 11.5), (8, 9))])
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            line(10, 11.5, 10, 17)
        elif name in ("front", "front_off"):                         # up to the top edge; two sheets would look like "copy"
            line(4, 3.5, 16, 3.5)
            if name == "front":                                      # on: a broad filled arrow; not: a thin one of lines
                p.setBrush(ink)
                p.drawPolygon([QtCore.QPointF(x * s, y * s) for x, y in ((10, 6.5), (16, 12), (12.5, 12), (12.5, 16.5), (7.5, 16.5), (7.5, 12), (4, 12))])
            else:
                for c in ((10, 7, 10, 16.5), (10, 7, 5.5, 11.5), (10, 7, 14.5, 11.5)):
                    line(*c)
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        elif name in ("eye", "eye_off"):                             # what is laid over the content is seen; crossed out: hidden
            path = QtGui.QPainterPath(QtCore.QPointF(2.5 * s, 10 * s))
            path.quadTo(10 * s, 1.5 * s, 17.5 * s, 10 * s)
            path.quadTo(10 * s, 18.5 * s, 2.5 * s, 10 * s)
            p.drawPath(path)
            ring(7.8, 7.8, 4.4, 4.4, name == "eye")
            if name == "eye_off":
                line(4, 16.5, 16, 3.5)
        elif name in ("move", "move_on"):                            # four arrows
            p.setBrush(ink if name == "move_on" else QtCore.Qt.BrushStyle.NoBrush)
            for turn in range(4):
                p.save()
                try:
                    p.translate(10 * s, 10 * s)
                    p.rotate(90 * turn)
                    line(0, 0, 0, -4)
                    p.drawPolygon([QtCore.QPointF(x * s, y * s) for x, y in ((0, -7.5), (2.4, -4.6), (-2.4, -4.6))])
                finally:
                    p.restore()
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        elif name in ("pick", "pick_on"):                            # the arrow of the mouse
            p.setBrush(ink if name == "pick_on" else QtCore.Qt.BrushStyle.NoBrush)
            p.drawPolygon([QtCore.QPointF(x * s, y * s) for x, y in ((5, 3), (5, 15), (8.2, 12.2), (10.6, 17), (12.8, 16), (10.5, 11.3), (14.8, 11))])
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        elif name in ("frame", "frame_on"):                          # a broad dashed rectangle; on: filled
            if name == "frame_on":
                p.fillRect(QtCore.QRectF(5 * s, 7 * s, 10 * s, 6 * s), ink)
            for a in (2.5, 8.5, 14.5):
                for y in (4.5, 15.5):
                    line(a, y, a + 3, y)
            for x in (2.5, 17.5):
                line(x, 8.5, x, 11.5)
        elif name in ("whole", "touch"):                             # a rectangle with a disc inside, or a disc over its edge
            rect(3, 5, 10 if name == "touch" else 14, 10, 0.6)
            ring(*((7.2, 7.2, 5.6, 5.6) if name == "whole" else (9.5, 6.5, 7, 7)), True)
        elif name.startswith(("row_", "list_")):                             # a window with its row of buttons: a filled band; hidden: only dots at its edge
            p.translate(10 * s, 10 * s)
            p.rotate({"top": 0, "right": 90, "bottom": 180, "left": 270}[name.split("_")[1]])
            p.translate(-10 * s, -10 * s)
            rect(3, 3.5, 14, 13, 1.2)
            if name.startswith("list_"):                             # with its small pictures: two filled ones; hidden: their outlines
                pen.setWidthF(1.2 * s)
                p.setPen(pen)
                for x in (5.6, 11.2):
                    p.setBrush(QtCore.Qt.BrushStyle.NoBrush if name.endswith("off") else ink)
                    rect(x, 6, 3.2, 3.2, 0.2)
                p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            elif name.endswith("off"):
                for x in (6.5, 10, 13.5):
                    ring(x - 0.6, 6.6, 1.2, 1.2, True)
            else:
                p.fillRect(QtCore.QRectF(3 * s, 3.5 * s, 14 * s, 5 * s), ink)
        elif name == "menu":
            for y in (5, 10, 15):
                line(3, y, 17, y)
        elif name == "layers":                                       # an outline and a filled region
            ring(3, 3, 9, 9)
            p.setBrush(ink)
            rect(9.5, 9.5, 7, 7, 1)
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        elif name == "number":                                       # the sign for numbers
            line(8, 4, 6.5, 16)
            line(13.5, 4, 12, 16)
            line(4.5, 8, 16, 8)
            line(4, 12.5, 15.5, 12.5)
        elif name == "clear":                                        # a cross in a ring
            ring(3.5, 3.5, 13, 13)
            line(7.5, 7.5, 12.5, 12.5)
            line(12.5, 7.5, 7.5, 12.5)
        elif name == "left":
            line(12.5, 5, 7, 10)
            line(7, 10, 12.5, 15)
        elif name == "right":
            line(7.5, 5, 13, 10)
            line(13, 10, 7.5, 15)
    return QtGui.QIcon(pm)


# --------------------------------------------------------------------------- #
# numbers -> 8 bit
# --------------------------------------------------------------------------- #
def _label_colours(count=1024):
    """Black for 0, then well separated colours (golden angle of the hue)."""
    index = np.arange(count, dtype=np.float64)
    hue = (index * 0.61803398875) % 1.0
    value = 0.78 + 0.22 * ((index * 0.37) % 1.0)
    part = (hue[:, None] * 6 + np.array([0.0, 4.0, 2.0])) % 6
    table = np.clip(np.abs(part - 3) - 1, 0, 1) * 0.75 + 0.25
    table = np.round(table * value[:, None] * 255).astype(np.uint8)
    table[0] = 0
    return table


def eight_bit(array, meta):
    """(H, W) or (H, W, 3 or 4) uint8 as shown, from the numbers and ``low`` / ``high`` of the item."""
    import native_kernels                                        # here: it takes 25 ms, and a window of text never needs it
    if meta.get("colours") and array.ndim == 2:
        from fullseye_view_colours import coloured
        return coloured(array, meta["colours"])
    if meta.get("labels") and array.ndim == 2:
        table = _label_colours()
        done = native_kernels.try_paint_labels(array, table)
        if done is not None:
            return done
        numbers = array.astype(np.int64)
        return table[np.where(numbers > 0, (numbers - 1) % (len(table) - 1) + 1, 0)]
    low, high = float(meta.get("low", 0)), float(meta.get("high", 1 if array.dtype.kind == "f" else 255))
    if array.dtype == np.uint8 and (low, high) == (0.0, 255.0):
        return array
    out = np.empty(array.shape, np.uint8)
    rows = max(1, (1 << 20) // max(1, array[0].size))
    factor = 255.0 / (high - low) if high > low else 0.0
    precise = np.float64 if array.dtype.itemsize >= 4 and array.dtype != np.float32 else np.float32
    extreme = high > low and not 1e-30 < high - low < 1e30       # the difference itself would be too large (or too small) for the type
    if not extreme and not (array.ndim == 3 and array.shape[2] == 4):
        done = native_kernels.try_stretch_bytes(array, low, high)
        if done is not None:
            return done
    full = meta.get("alpha")
    if array.ndim == 3 and array.shape[2] == 4 and full is None:
        from fullseye_view_source import full_alpha
        full = full_alpha(array)
    for start in range(0, array.shape[0], rows):
        if extreme:
            part = array[start:start + rows].astype(np.float64) * 0.25
            part = (part - low * 0.25) / (high * 0.25 - low * 0.25) * 255.0
        else:
            part = (array[start:start + rows].astype(precise) - precise(low)) * precise(factor)
        if array.ndim == 3 and array.shape[2] == 4:              # alpha is not stretched
            part[..., 3] = np.clip(array[start:start + rows, :, 3].astype(np.float64) / full, 0, 1) * 255.0
        out[start:start + rows] = np.clip(np.nan_to_num(np.rint(part), nan=0.0, posinf=0.0, neginf=0.0), 0, 255).astype(np.uint8)
    return out


def cross(QtGui, QtCore, ratio=1.0):
    """The mouse over a picture: a black cross with a white border, open in the middle so that the pixel can be seen. The hot spot is
    that pixel. Drawn for the scaling of the screen (*ratio*); the cross of Windows can hardly be seen on grey."""
    size, centre, arm, gap, line = 32, 15, 12, 3, max(1, round(ratio))
    pixmap = QtGui.QPixmap(round(size * ratio), round(size * ratio))
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(pixmap) as pen:
        middle = int(centre * ratio)
        inner, outer = round(gap * ratio), round(arm * ratio)
        for color, border in (("white", line), ("black", 0)):
            for start in (middle - outer, middle + inner):           # the two arms on either side of the middle, which is *line* wide
                start += line - 1 if start > middle else 0
                length, wide = outer - inner + 1 + 2 * border, line + 2 * border
                pen.fillRect(start - border, middle - border, length, wide, QtGui.QColor(color))
                pen.fillRect(middle - border, start - border, wide, length, QtGui.QColor(color))
    pixmap.setDevicePixelRatio(ratio)
    return QtGui.QCursor(pixmap, centre, centre)


def qimage(QtGui, samples):
    """A QImage with its own copy of the 8 bit samples."""
    formats = QtGui.QImage.Format
    samples = np.ascontiguousarray(samples)
    if samples.dtype != np.uint8 or samples.ndim not in (2, 3) or samples.size == 0 or samples.shape[2:] not in ((), (3,), (4,)):
        raise ValueError("no picture: %s of %s" % ("x".join(map(str, samples.shape)) or "one number", samples.dtype))      # Qt would read behind the end
    channels = samples.shape[2] if samples.ndim == 3 else 1
    kind = {1: formats.Format_Grayscale8, 3: formats.Format_RGB888, 4: formats.Format_RGBA8888}[channels]
    return QtGui.QImage(samples.data, samples.shape[1], samples.shape[0], samples.strides[0], kind).copy()


# --------------------------------------------------------------------------- #
# the pane
# --------------------------------------------------------------------------- #
def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane for pictures (built once per process)."""
    Qt = QtCore.Qt

    class Picture:
        """The numbers, the picture as shown, and smaller copies of it for a quick and smooth overview."""

        def __init__(self, item):
            self.item, self.meta = item, item["meta"]
            self.array = item["arrays"][0]
            self.height, self.width = self.array.shape[:2]
            self.levels = [qimage(QtGui, eight_bit(self.array, self.meta))]
            if self.levels[0].isNull():                          # Qt says it this way when the memory is used up
                raise MemoryError("not enough memory for a picture of %d x %d" % (self.width, self.height))

        def level(self, scale):
            """The smallest copy that still has a pixel for each pixel of the screen."""
            index = 0
            while scale < 0.5 and min(self.levels[index].width(), self.levels[index].height()) > 1:
                scale *= 2
                index += 1
                if index == len(self.levels):
                    old = self.levels[-1]
                    small = old.scaled(max(1, old.width() // 2), max(1, old.height() // 2),
                                       Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    if small.isNull():                           # no memory left: the larger one does it, too
                        return old
                    self.levels.append(small)
            return self.levels[index]

        def value(self, x, y):
            """The number at a pixel as text."""
            number = self.array[y, x]
            if self.meta.get("bool"):
                return "true" if number else "false"
            values = [number] if self.array.ndim == 2 else list(number)
            texts = ["%d" % v if self.array.dtype.kind in "ui" else "%.5g" % float(v) for v in values]
            return texts[0] if len(texts) == 1 else "(" + ", ".join(texts) + ")"

    def app_keys():
        """The keys that are down now: the event of Shift itself does not have it yet, or still has it."""
        return QtWidgets.QApplication.queryKeyboardModifiers()

    class RasterCanvas(QtWidgets.QGraphicsView):
        """The drawing area. Wheel: zoom at the mouse; drag: move; double click: whole picture."""

        drawn = QtCore.Signal()
        arming = QtCore.Signal()                                 # the next drag marks an area or draws a line, or no longer
        view_changed = QtCore.Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self.picture = None
            self.mode = "fit"                                    # "fit", "1:1" or "free"
            self.cursor = None                                   # (x, y) under the mouse
            self.meant = None                                    # (x, y) of the right click whose menu is open
            self.hidden = frozenset()                            # what the pane does not show of the things over the picture
            self.mark = None                                     # (x, y) or (x, y, width, height) marked by the person
            self._before, self._press, self._band = None, None, None
            self._at, self._dragged, self._cross = None, False, (0, None)          # where the mouse is; is the picture being dragged?
            self._busy = False
            self.layer = None                                    # the small windows over the picture
            self.setScene(QtWidgets.QGraphicsScene(self))
            self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.setDragMode(QtWidgets.QGraphicsView.DragMode.ScrollHandDrag)
            self.setTransformationAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
            self.setViewportUpdateMode(QtWidgets.QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
            self.setBackgroundBrush(QtGui.QColor(studio_theme.colour("surround")))
            self.setMinimumSize(120, 80)
            self.setMouseTracking(True)
            tile = QtGui.QPixmap(16, 16)
            tile.fill(QtGui.QColor("#c8c8c8"))
            with QtGui.QPainter(tile) as p:
                p.fillRect(0, 0, 8, 8, QtGui.QColor("#f0f0f0"))
                p.fillRect(8, 8, 8, 8, QtGui.QColor("#f0f0f0"))
            self._board = QtGui.QBrush(tile)
            for bar in (self.horizontalScrollBar(), self.verticalScrollBar()):
                bar.valueChanged.connect(self._moved)

        # -- content -------------------------------------------------------------------- #
        def set_picture(self, picture, keep):
            old, self.picture = self.picture, picture
            same = old is not None and (old.width, old.height) == (picture.width, picture.height)
            self.cursor = None                                   # the pixel under the mouse may not be there any more
            if not same:
                self.mark = None
                self.scene().setSceneRect(0, 0, picture.width, picture.height)
            if not (same and keep) or self.mode == "fit":
                self.fit()
            self._find()
            self.viewport().update()

        # -- the mouse on the picture --------------------------------------------------- #
        def _find(self):
            """The picture pixel under the mouse, and the sign for it: a cross on the picture, a closed hand while it is being dragged,
            the arrow elsewhere. QGraphicsView sets an open hand of its own after each release, so this comes after it."""
            self.cursor = None
            if self.picture is not None and self._at is not None:
                x, y = map(math.floor, _seen_at(self, self._at))
                if 0 <= x < self.picture.width and 0 <= y < self.picture.height:
                    self.cursor = (x, y)
            if self._dragged:
                sign = QtGui.QCursor(Qt.CursorShape.ClosedHandCursor)
            elif self.cursor is not None or self._band is not None and self._band.isVisible():
                ratio = self.devicePixelRatioF()
                if self._cross[0] != ratio:
                    self._cross = ratio, cross(QtGui, QtCore, ratio)
                sign = self._cross[1]
            else:
                sign = QtGui.QCursor(Qt.CursorShape.ArrowCursor)
            self.viewport().setCursor(sign)

        def larger(self):
            """Is a part of the picture outside of the window, so that it can be dragged?"""
            return any(bar.maximum() > bar.minimum() for bar in (self.horizontalScrollBar(), self.verticalScrollBar()))

        # -- zoom ----------------------------------------------------------------------- #
        def pixel_scale(self):
            """Screen pixels per picture pixel (1.0 = one to one, also on a screen with 150 % scaling)."""
            return math.hypot(self.transform().m11(), self.transform().m12()) * self.devicePixelRatioF()

        def _set_scale(self, scale, mode="free"):
            """*scale* in screen pixels per picture pixel."""
            longest = max(self.picture.width, self.picture.height) if self.picture else 1
            scale = min(256.0, max(min(0.02, 32.0 / longest), scale)) / self.devicePixelRatioF()
            self._busy = True
            try:
                factor = scale / self.transform().m11()
                self.scale(factor, factor)
            finally:
                self._busy = False
            self.mode = mode
            self._changed()

        def zoom(self, factor):
            self._set_scale(self.pixel_scale() * factor)

        def reset_zoom(self):
            """Actual size: one picture pixel on one pixel of the screen."""
            self._set_scale(1.0, "1:1")

        def fit(self):
            self._busy = True
            try:
                self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            finally:
                self._busy = False
            self.mode = "fit"
            self._changed()

        def show_area(self, x, y, width, height):
            self._busy = True
            try:
                self.fitInView(QtCore.QRectF(x, y, width, height), Qt.AspectRatioMode.KeepAspectRatio)
                self.centerOn(x + width / 2, y + height / 2)
            finally:
                self._busy = False
            self.mode = "free"
            self._changed()

        def visible(self):
            """The visible part of the picture as (x, y, width, height) in picture pixels."""
            area = self.mapToScene(self.viewport().rect()).boundingRect().intersected(self.sceneRect())
            return area.x(), area.y(), area.width(), area.height()

        def _moved(self, _value=0):
            if not self._busy:
                self._find()
                self.view_changed.emit()

        def _changed(self):
            self._find()
            self.viewport().update()
            self.view_changed.emit()

        def resizeEvent(self, event):
            self._busy = True
            try:
                super().resizeEvent(event)
            finally:
                self._busy = False
            if self.mode == "fit" and self.picture is not None:
                self.fit()
            else:
                self.view_changed.emit()

        # -- drawing -------------------------------------------------------------------- #
        # An error must not leave these two. When Qt asks for drawForeground for the first time while an error is pending, PySide (6.11, 6.12) never
        # calls it again in this window and gives back a reference that it does not own: the method is freed while the class still has it.
        unpainted = None                                         # the error of this painting, for viewportEvent

        def drawBackground(self, painter, area):
            try:
                self._draw_background(painter, area)
            except Exception as exc:                             # noqa: BLE001 - raised again in viewportEvent
                self.unpainted = self.unpainted or exc

        def drawForeground(self, painter, area):
            if self.unpainted is not None:
                return
            try:
                self._draw_foreground(painter, area)
            except Exception as exc:                             # noqa: BLE001 - raised again in viewportEvent
                self.unpainted = exc

        def _draw_background(self, painter, area):
            super().drawBackground(painter, area)
            picture = self.picture
            if picture is None:
                return
            visible = area.intersected(self.sceneRect())
            if not visible.isEmpty():
                scale = self.pixel_scale()
                image = picture.level(scale)
                fx, fy = image.width() / picture.width, image.height() / picture.height
                painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, scale < 1)
                left, top = math.floor(visible.left()), math.floor(visible.top())
                right, bottom = min(picture.width, math.ceil(visible.right())), min(picture.height, math.ceil(visible.bottom()))
                target = QtCore.QRectF(left, top, right - left, bottom - top)
                if image.hasAlphaChannel():
                    painter.save()
                    try:
                        self._board.setTransform(QtGui.QTransform.fromScale(1 / self.transform().m11(), 1 / self.transform().m11()))
                        painter.fillRect(target, self._board)
                    finally:
                        painter.restore()
                painter.drawImage(target, image, QtCore.QRectF(left * fx, top * fy, target.width() * fx, target.height() * fy))
            self.drawn.emit()

        def _draw_foreground(self, painter, area):
            self._marks(painter, area)
            if self.layer is not None:                           # over all: nothing is drawn through a small window
                painter.save()
                try:
                    painter.resetTransform()
                    self.layer.paint(painter)
                finally:
                    painter.restore()

        def _marks(self, painter, area):
            """The mark; from 12 pixels of the screen per picture pixel on the borders of the pixels; from 44 on their values."""
            scale = self.transform().m11()
            visible = area.intersected(self.sceneRect())
            if self.mark is not None and self.picture is not None and "mark" not in self.hidden:
                pen = QtGui.QPen(QtGui.QColor(studio_theme.colour("annot")))
                pen.setCosmetic(True)
                pen.setWidth(2)
                if len(self.mark) == 4:
                    pen.setStyle(Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    painter.drawRect(QtCore.QRectF(*self.mark))
                else:
                    x, y, arm = self.mark[0] + 0.5, self.mark[1] + 0.5, 9 / scale
                    painter.setPen(pen)
                    painter.drawLines([QtCore.QLineF(x - arm, y, x - arm / 3, y), QtCore.QLineF(x + arm / 3, y, x + arm, y),
                                       QtCore.QLineF(x, y - arm, x, y - arm / 3), QtCore.QLineF(x, y + arm / 3, x, y + arm)])
            if self.picture is None or self.pixel_scale() < PIXELS_FROM or visible.isEmpty() or "grid" in self.hidden:
                return
            left, right = math.floor(visible.left()), math.ceil(visible.right())
            top, bottom = math.floor(visible.top()), math.ceil(visible.bottom())
            pen = QtGui.QPen(QtGui.QColor(128, 128, 128, 110))
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawLines([QtCore.QLineF(x, visible.top(), x, visible.bottom()) for x in range(left, right + 1)]
                              + [QtCore.QLineF(visible.left(), y, visible.right(), y) for y in range(top, bottom + 1)])
            if self.pixel_scale() < 44:
                return
            painter.save()
            try:
                painter.resetTransform()
                texts = {(x, y): self.picture.value(x, y).strip("()").replace(", ", "\n") for y in range(top, bottom) for x in range(left, right)}
                font, metrics = painter.font(), QtGui.QFontMetrics(painter.font())
                rows = max((t.count("\n") + 1 for t in texts.values()), default=1)
                widest = max((metrics.horizontalAdvance(line) for t in texts.values() for line in t.split("\n")), default=1)
                part = min(1.0, (scale - 5) / max(1, widest), (scale - 5) / (metrics.height() * rows))
                if part < 1:                                         # a fine screen: smaller letters are still sharp there
                    least = max(5, math.ceil(9 / self.devicePixelRatioF()))
                    font.setPixelSize(max(least, int(QtGui.QFontInfo(font).pixelSize() * part)))
                    painter.setFont(font)
                    metrics = QtGui.QFontMetrics(font)
                for y in range(top, bottom):
                    for x in range(left, right):
                        text = texts[x, y]
                        lines = text.split("\n")
                        if max(map(metrics.horizontalAdvance, lines)) > scale - 4 or metrics.height() * len(lines) > scale - 4:
                            continue
                        corner = self.mapFromScene(QtCore.QPointF(x, y))
                        colour = self.picture.levels[0].pixelColor(x, y)
                        painter.setPen(QtGui.QColor("black" if colour.lightnessF() > 0.55 else "white"))
                        painter.drawText(QtCore.QRectF(corner.x(), corner.y(), scale, scale), int(Qt.AlignmentFlag.AlignCenter), text)
            finally:
                painter.restore()

        # -- mouse and keys ------------------------------------------------------------- #
        def mousePressEvent(self, event):
            self._press = self._at = event.position()
            if event.button() == Qt.MouseButton.LeftButton and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier or self.arm == "area"):
                if self._band is None:                           # Shift + drag: a rectangle, as in Studio
                    self._band = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Shape.Rectangle, self.viewport())
                self._band.setGeometry(QtCore.QRect(self._press.toPoint(), QtCore.QSize()))
                self._band.show()
                self._find()
                return
            super().mousePressEvent(event)
            self._find()

        def mouseReleaseEvent(self, event):
            press, here, self._press = self._press, event.position(), None
            self._at, self._dragged = here, False
            if self._band is not None and self._band.isVisible():
                self._band.hide()
                self.armed(None)
                left, top, right, bottom = _drag_in_view(self, press, here)
                x, y = max(0, left), max(0, top)
                width, height = min(self.picture.width, right) - x, min(self.picture.height, bottom) - y
                click = (here - press).manhattanLength() <= 4    # measured on the screen: one point of a reduced picture is many pixels
                self.mark = (x, y, width, height) if not click and width >= 2 and height >= 2 else None    # Shift + click removes it
                self._changed()
                return
            super().mouseReleaseEvent(event)
            self._find()
            if event.button() == Qt.MouseButton.LeftButton and press is not None and (here - press).manhattanLength() <= 4:
                self.point_at(here)                              # a click without a drag marks a point
                if self.cursor is not None:
                    self._before, self.mark = self.mark, None if self.on_mark(here) else self.cursor
                    self._changed()

        arm = None                                               # "area" or "line": the next drag draws it, without a key

        def armed(self, what):
            """The button for something that otherwise needs Shift or Ctrl: it holds for one drag. Again, or Esc: not after all."""
            if what == self.arm:
                what = None if what else what
            if what != self.arm:
                self.arm = what
                self.viewport().setCursor(Qt.CursorShape.CrossCursor) if what else self.viewport().unsetCursor()
                self.arming.emit()

        held = None                                              # what a drag would do because of the key that is down: "area", "line"

        def hold(self, keys):
            """Shift or Ctrl is down over the picture: the shape of the mouse and a short word say what a drag does now."""
            shift, ctrl = keys & Qt.KeyboardModifier.ShiftModifier, keys & Qt.KeyboardModifier.ControlModifier
            what = None if self.arm or self._press is not None or not self.viewport().underMouse() or self.picture is None else (
                "area" if shift and not ctrl else "line" if ctrl and not shift and getattr(self.parent(), "lined", False) else None)
            if what != self.held:
                self.held = what
                self.viewport().setCursor(Qt.CursorShape.CrossCursor) if what or self.arm else self.viewport().unsetCursor()
                if what:
                    import fullseye_view_guide as guide
                    QtWidgets.QToolTip.showText(QtGui.QCursor.pos(), "%s: %s" % (guide.word("drag"), guide.word(what)), self.viewport())
                else:
                    QtWidgets.QToolTip.hideText()

        def keyReleaseEvent(self, event):
            self.hold(app_keys())
            super().keyReleaseEvent(event)

        def on_mark(self, position):
            """Is this position of the viewport on the cross of the marked point? Then a click takes the mark away."""
            if self.mark is None or len(self.mark) != 2:
                return False
            there = self.viewportTransform().map(QtCore.QPointF(self.mark[0] + 0.5, self.mark[1] + 0.5))
            return self.cursor == self.mark or (there - QtCore.QPointF(position)).manhattanLength() <= 7

        def clear_mark(self):
            if self.mark is not None:
                self.mark = None
                self._changed()

        def wheelEvent(self, event):
            step = event.angleDelta().y() or event.pixelDelta().y()
            if step and self.picture is not None:
                self.zoom(1.25 ** max(-4.0, min(4.0, step / 120)))
            event.accept()

        def mouseDoubleClickEvent(self, event):
            self.mark, self._press = self._before, None          # the first click of a double click was no mark
            self._dragged = False
            self.fit()
            event.accept()

        def mouseMoveEvent(self, event):
            if self._band is not None and self._band.isVisible():
                self._band.setGeometry(*_band(self._press, event.position()))
                self.point_at(event.position())
                return
            super().mouseMoveEvent(event)
            if self._press is None:
                self.hold(event.modifiers())
            if self._press is not None and event.buttons() & Qt.MouseButton.LeftButton and self.larger():
                self._dragged = self._dragged or (event.position() - self._press).manhattanLength() > 4
            self.point_at(event.position())

        def point_at(self, position):
            """Remember the picture pixel under a position of the viewport."""
            self._at = _finer(position, self._at)
            self._find()
            self.view_changed.emit()

        def leaveEvent(self, event):
            super().leaveEvent(event)
            if self.held:
                self.held = None
                self.viewport().unsetCursor()
            self._at = None
            self._find()
            self.view_changed.emit()

        def viewportEvent(self, event):
            if (event.type() == QtCore.QEvent.Type.NativeGesture
                    and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture):
                self.zoom(math.exp(event.value()))
                event.accept()
                return True
            done = super().viewportEvent(event)
            if event.type() == QtCore.QEvent.Type.Paint or self.unpainted is not None:
                self._finish_paint()
            return done

        @_guard_paint
        def _finish_paint(self):
            if self.unpainted is not None:
                error, self.unpainted = self.unpainted, None
                try:
                    raise error
                finally:
                    del error                                    # else the error holds this frame and the frame holds the error

        def keyPressEvent(self, event):
            if event.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control):
                self.hold(app_keys())
            if self.layer is not None and self.layer.key(event):
                event.accept()
                return
            if event.key() == Qt.Key.Key_Escape and self.arm:
                self.armed(None)
                event.accept()
                return
            if event.key() == Qt.Key.Key_Escape and self.mark is not None:
                self.mark = None
                self._changed()
                event.accept()
                return
            keys = {Qt.Key.Key_Plus: lambda: self.zoom(1.25), Qt.Key.Key_Equal: lambda: self.zoom(1.25),
                    Qt.Key.Key_Minus: lambda: self.zoom(0.8), Qt.Key.Key_0: self.fit, Qt.Key.Key_1: self.reset_zoom}
            action = keys.get(event.key())
            if action is not None and self.picture is not None:
                action()
                event.accept()
            else:
                super().keyPressEvent(event)

    class RasterPane(Overlays, QtWidgets.QWidget):
        """The pane for pictures; the methods are those of ``fullseye_view_service.PANE``."""

        kind = "picture"
        COPIES = ("picture", "visible", "value", "original")
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        recoloured = QtCore.Signal()
        actions_changed = QtCore.Signal()                        # there is another button now, or one less
        inset_wanted = QtCore.Signal(int)                        # a small window shall have a window of its own, or that one comes to the front
        inset_news = QtCore.Signal()                             # the small window that is shown here large, or its picture, has gone or come back

        def __init__(self, parent=None):
            super().__init__(parent)
            self.canvas = RasterCanvas(self)
            self.serial = 0
            rows, layout = QtWidgets.QVBoxLayout(self), QtWidgets.QHBoxLayout()
            for one in (rows, layout):
                one.setContentsMargins(0, 0, 0, 0)
                one.setSpacing(0)
            self.tabs = None                                     # made when a small window fills this one for the first time
            rows.addLayout(layout, 1)
            layout.addWidget(self.canvas, 1)
            self.strip = fullseye_view_colours.strip_class(QtWidgets, QtGui, QtCore)(self)       # the colour bar: beside the picture, never over it
            self.strip.changed.connect(lambda more: self._recolour(**more))
            layout.addWidget(self.strip)
            Layer, Notes = fullseye_view_insets.parts(QtWidgets, QtGui, QtCore)
            self.insets, self.detail, self._aim, self._said = None, None, None, ""       # detail: number of the inset that this window shows large
            self.layer = self.canvas.layer = Layer(self.canvas)
            self._full = self._before = None                     # (insets, number) of the one that fills this window; the view of the picture before that
            self.layer.wanted.connect(self.inset_wanted)
            self.layer.full.connect(lambda number: self.fill(number or None))
            self.layer.used.connect(lambda: setattr(self, "_aim", None))
            self.notes = Notes(self)
            layout.addWidget(self.notes)
            self.chosen = None                                   # false colours that somebody has set in this window: they stay for the next picture
            self._later = QtCore.QTimer(self, singleShot=True, interval=15)
            self._later.timeout.connect(self._redraw)
            self.setFocusProxy(self.canvas)
            self.canvas.drawn.connect(lambda: self.painted.emit(self.serial))
            self.canvas.view_changed.connect(self._view_changed)
            self.canvas.arming.connect(self.show_arm)
            self.charts = frozenset()
            self._came, self._inset_files = -math.inf, {}        # when the last picture came; the two actions for the files of the small windows
            self.actions_by_name = {
                "fit": self._action("Fit to window", "Fit the image to this window", "fit", self.canvas.fit, "Ctrl+0"),
                "actual_size": self._action("Actual size (1:1)", "Actual size (1:1)", "actual", self.canvas.reset_zoom, "Ctrl+Alt+1"),
                "zoom_in": self._action("Zoom in", "Zoom this window in", "zin", lambda: self.canvas.zoom(1.25), "Ctrl+=", "Ctrl++"),
                "zoom_out": self._action("Zoom out", "Zoom this window out", "zout", lambda: self.canvas.zoom(0.8), "Ctrl+-"),
                "mark_area": self._action("Mark an area", "Mark an area: drag in the picture (or Shift + drag)", "mark_area", lambda: self.canvas.armed("area")),
                "clear_mark": self._action("Remove the mark", "Remove the mark", None, self.canvas.clear_mark),
                "mark_line": self._action("Draw a profile line", "Draw a profile line: drag in the picture (or Ctrl + drag)", "mark_line", lambda: self.canvas.armed("line")),
                "copy": self._action("Copy only the original picture", "Copy only the original picture", "copy", self._copy_and_say, "Ctrl+C"),
                "save": self._action("Save only the original picture…", "Save only the original picture…", "save", self.save_dialog, "Ctrl+S"),
                "copy_visible": self._action("Copy as seen in the window", "Copy as seen in the window", None, lambda: self._copy_and_say("visible")),
                "copy_original": self._action("Copy only the original picture", "Copy only the original picture", None, lambda: self._copy_and_say("original")),
                "copy_value": self._action("Copy position and value", "Copy position and value", None, lambda: self._copy_and_say("value")),
                "rate": fullseye_time_widget.rate_action(self, QtGui),
                "colours": self._action("False colours", "False colours", None, lambda: None),
                "save_shown": self._action("Save in these colours…", "Save in these colours…", None, lambda: self.save_dialog(".shown")),
                "save_seen": self._action("Save as seen in the window…", "Save as seen in the window…", None, lambda: self.save_dialog(".seen")),
            }
            self.actions_by_name["colours"].setText(fullseye_view_colours.tr("False colours"))
            self.colour_menu = QtWidgets.QMenu(self)
            self.colour_menu.aboutToShow.connect(self._fill_colours)
            self.actions_by_name["colours"].setMenu(self.colour_menu)
            self.file_name = "picture.png"

        def _action(self, text, tip, picture, run, *keys):
            action = QtGui.QAction(tr(text), self)
            action.setToolTip(tr(tip) + (" (%s)" % keys[0] if keys else ""))
            if picture:
                action.setIcon(icon(QtGui, QtCore, picture))
            if keys:
                action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
            stays = text in ("Zoom in", "Zoom out", "Mark an area", "Draw a profile line")
            action.triggered.connect(lambda _checked=False: (stays or self.canvas.armed(None), run()))         # something else is begun: the tool is put down
            self.addAction(action)
            return action

        # -- what every pane offers ----------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            self.serial = serial
            now = time.monotonic()
            if now - self._came > LIVE_SECONDS:                  # another picture: the tool was meant for the one before. Not while pictures come one after the other
                self.canvas.armed(None)
            self._came = now
            if item.get("insets") is None:                       # they stay with this result: also when the person goes back to it
                size = item["arrays"][0].shape[1::-1]
                given = item["meta"].get("insets")
                item["insets"] = fullseye_view_insets_model.read_all(given, size) if given else fullseye_view_insets_model.Insets(size)
            if self.chosen and not item["meta"].get("colours") and not item["meta"].get("labels") and item["arrays"][0].ndim == 2:
                item = dict(item, meta=dict(item["meta"], colours=self.chosen))
            self.canvas.set_picture(Picture(item), keep)
            self.use_insets(item)
            self.strip.set(item["arrays"][0], item["meta"].get("colours"))
            self.name_copies()
            self._view_changed()

        def name_copies(self):
            """What the button for copying gives, in words: with false colours these, and then the original picture has an entry of its own."""
            coloured = bool(self.canvas.picture.meta.get("colours"))
            action = self.actions_by_name["copy"]
            action.setText(tr("Copy in these colours" if coloured else "Copy only the original picture"))
            action.setToolTip("%s (Ctrl+C)" % action.text())
            if "colours" in self.hidden:
                self.strip.hide()

        # -- what lies over the picture ---------------------------------------------------- #
        def present(self):
            canvas, picture = self.canvas, self.canvas.picture
            if picture is None:
                return ()
            laid = any(item.there() for item in canvas.scene().items() if hasattr(item, "there"))      # of a linked table or chart
            return [name for name, there in (("mark", canvas.mark is not None),
                                             ("insets", self.insets is not None and (bool(self.insets.all) if self.detail is None else self.layer.only["target"] is not None)),
                                             ("selection", laid), ("grid", canvas.pixel_scale() >= PIXELS_FROM),
                                             ("colours", bool(picture.meta.get("colours")))) if there]

        def overlays_changed(self):
            self.canvas.hidden = self.hidden
            picture = self.canvas.picture
            self.strip.setVisible(picture is not None and bool(picture.meta.get("colours")) and "colours" not in self.hidden)
            self.canvas.viewport().update()

        # -- small windows over the picture ------------------------------------------------ #
        def use_insets(self, item):
            """Those of this result. With ``item["detail"]``, the number of one of them, the window shows that one large."""
            self.leave_insets()
            self.insets, self.detail = item["insets"], item.get("detail")
            self.insets.watchers.append(self.insets_changed)
            if self.detail is not None:
                self.insets.views[self.detail] = self
            self.insets_changed()
            if self._full is not None and (self.within is None) == (self._before is not None):
                QtCore.QTimer.singleShot(0, self, self._settled)

        def leave_insets(self):
            if self.insets is not None:
                self.insets.watchers.remove(self.insets_changed)
                if self.insets.views.get(self.detail) is self:
                    del self.insets.views[self.detail]
                    self.insets.tell()
                self.insets = None

        @property
        def within(self):
            """The number of the small window that fills this one, or ``None``. It belongs to its picture: another picture is shown as a picture."""
            return self._full[1] if self._full is not None and self._full[0] is self.insets and self.detail is None else None

        def _tabs(self):
            """The picture, and the small window that fills this one."""
            tabs = self.tabs = QtWidgets.QTabBar(self)
            tabs.setObjectName("inset_tabs")
            tips.watch(tabs, lambda _point: tips.in_tabs(tabs))
            tabs.setDrawBase(False)
            tabs.setExpanding(False)
            tabs.setUsesScrollButtons(False)
            tabs.setElideMode(Qt.TextElideMode.ElideRight)
            tabs.setStyleSheet(studio_theme.fill(
                "QTabBar {{ background: {bg1}; }} QTabBar::tab {{ background: {bg1}; color: {muted}; border: none; border-bottom: 2px solid {bg1}; padding: 3px 12px; "
                "max-width: 320px; }} QTabBar::tab:selected {{ color: {text}; border-bottom: 2px solid {accent}; }} QTabBar::tab:hover {{ color: {text}; }}"))
            for _ in range(2):
                tabs.addTab("")
            tabs.setCurrentIndex(1)
            tabs.currentChanged.connect(lambda index: index == 0 and self.fill(None))
            self.layout().insertWidget(0, tabs)

        def fill(self, number):
            """Show a small window as large as this window, with a tab that leads back; ``None``: the picture again, as it was."""
            if self.detail is not None and number is not None:
                raise ValueError("this window shows one small window already")
            if number is not None:
                self.insets.show([number])                       # what fills the window is not hidden
                inset, canvas = self.insets.all[self.insets.find(number)], self.canvas
                if self._before is None:
                    middle = canvas.mapToScene(canvas.viewport().rect().center())
                    self._before = canvas.mode, canvas.pixel_scale(), (middle.x(), middle.y()), canvas.viewport().size(), [b.value() for b in self._bars()]
                self._full = self.insets, inset["number"]
            elif self._full is None:
                return
            else:
                self._full = None
            self.insets_changed()
            if number is not None:
                self.look_like(self, number)
            else:
                self._aim = None
                self._as_before()
                QtCore.QTimer.singleShot(0, self, self._settled)         # when the picture has its size again
            (self.tabs if self.notes.alone else self.canvas).setFocus()
            self._view_changed()

        def _bars(self):
            return self.canvas.horizontalScrollBar(), self.canvas.verticalScrollBar()

        def _settled(self):
            """The picture and its insets have come, or gone: the same picture again is still covered, another one has the view of before."""
            if self.within is None:
                self._aim = None
                self._as_before()
                self._before = None
            elif self._before is None:
                self.fill(self.within)

        def _as_before(self):
            if self._before is not None and self.canvas.picture is not None:
                mode, scale, middle, size, bars = self._before
                if mode == "fit":
                    self.canvas.fit()
                else:
                    self.canvas._set_scale(scale, mode)
                    self.canvas.centerOn(*middle)
                    if self.canvas.viewport().size() == size:    # to the same pixel, however often
                        for bar, value in zip(self._bars(), bars):
                            bar.setValue(value)

        def keyPressEvent(self, event):
            if event.key() == Qt.Key.Key_Escape and self.within is not None:              # the picture is hidden: another picture is shown in full
                self.fill(None)
                event.accept()
            else:
                super().keyPressEvent(event)

        def insets_changed(self):
            if self.within is not None and not any(i["number"] == self.within for i in self.insets.seen):
                self.fill(None)                                  # it was removed or hidden
                return
            shown, self.layer.within = self.detail if self.detail is not None else self.within, self.within is not None
            if self.layer.within:
                if self.tabs is None:
                    self._tabs()
                title = self.insets.all[self.insets.find(shown)]["title"] or tr_inset("Small window %d") % shown
                self.tabs.blockSignals(True)
                self.tabs.setCurrentIndex(1)
                self.tabs.blockSignals(False)
                for index, text in enumerate((tr_inset("The picture"), title)):
                    self.tabs.setTabText(index, text.replace("&", "&&"))
                    self.tabs.setTabToolTip(index, "%s (Esc)" % tr_inset("Back to the picture") if index == 0 else "")
            if self.tabs is not None:
                self.tabs.setVisible(self.layer.within)
            if shown is None:
                self.layer.use(self.insets)
                if self.notes.given:                             # this window has shown a small one large until now
                    self.notes.show_inset(None)
            else:
                inset = next((i for i in self.insets.all if i["number"] == shown), None)
                if inset is not None or self.layer.only is None:
                    self.layer.use(self.insets, inset or {"number": shown, "title": "", "target": None, "blocks": []})
                if self.notes.inset is None or inset is not None and (inset["blocks"] is not self._shown_blocks or self._told(inset) != self._shown_rest):
                    self._shown_blocks, self._shown_rest = self.layer.only["blocks"], self._told(self.layer.only)
                    self.notes.show_inset(self.layer.only)
                    self._aim_again()                            # the column beside the picture may have another width now
                said = tr_inset("the original picture is closed" if self.insets.closed else "the small window was removed") if self.insets.closed or inset is None else ""
                if self.detail is not None and (said != self._said or inset is not None and inset["title"] != self._title):
                    self._said, self._title = said, self.layer.only["title"]
                    self.inset_news.emit()
            self.canvas.viewport().update()

        _shown_blocks = _shown_rest = _title = None

        @staticmethod
        def _told(inset):
            return inset.get("source"), inset.get("foreign"), [b["scene"].rows.tolist() for b in inset["blocks"] if hasattr(b.get("scene"), "rows")]

        def large(self, number):
            """The item for a window that shows an inset large: the same numbers and the same insets, no copy of either."""
            inset = self.insets.all[self.insets.find(number)]
            picture = self.canvas.picture
            return {"kind": "picture", "label": inset["title"], "meta": {k: v for k, v in picture.meta.items() if k != "insets"},
                    "arrays": picture.item["arrays"], "insets": self.insets, "detail": number}

        def look_like(self, pane, number):
            """Begin with the place in the middle, as large as it fits in whole screen pixels, never smaller than the inset in *pane*; from then on both
            go their own ways."""
            inset = self.insets.all[self.insets.find(number)]
            zoom = next((b["zoom"] for b in inset["blocks"] if "zoom" in b), None)
            made = self.insets.panel(dict(inset, folded=False), pane.layer.view(), pane.layer.look())
            if zoom is not None:
                first = made.facts["zooms"][0]
                self._aim = zoom["area"], first["factor"] / first["mean_of"]
            elif inset["target"] is not None:
                x0, y0, x1, y1 = fullseye_view_insets_model.target_box(inset["target"])
                self._aim = (x0, y0, x1 - x0, y1 - y0), 1 / 64
            self.take_aim()
            self._aim_again()

        def _aim_again(self):
            """When the picture has its size, too; not once somebody has changed the view."""
            if self._aim is not None:
                if abs(self.canvas.pixel_scale() - self._aimed) < 1e-6 * self._aimed:
                    QtCore.QTimer.singleShot(0, self, self.take_aim)
                else:
                    self._aim = None

        def take_aim(self):
            """The window has got its size, or another one: the same place in the middle and as large as it fits, until somebody changes the view."""
            if self._aim is not None and self.canvas.picture is not None:
                (x, y, w, h), least = self._aim
                for _ in range(2):                               # the scroll bars that come with the zoom take some of the room
                    size, ratio = self.canvas.viewport().size(), self.canvas.devicePixelRatioF()
                    fits = min((size.width() - 8) * ratio / w, (size.height() - 8) * ratio / h)
                    self._aimed = max(least, min(64, math.floor(fits)) if fits >= 1 else 1 / math.ceil(1 / max(fits, 1 / 64)))
                    self.canvas._set_scale(self._aimed)
                self.canvas.centerOn(x + w / 2, y + h / 2)
                self.canvas._changed()

        _aimed = 0.0

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.notes.fit()
            self._aim_again()

        def wish(self):
            """The size in which the content is seen well: of the large window of an inset enough for it and what is around it."""
            picture = self.canvas.picture
            if self.detail is None or picture is None:
                return [picture.width, picture.height] if picture is not None else None
            return [640 + (self.notes.wish() if self.notes.inset else 0), 480]

        # -- false colours --------------------------------------------------------------- #
        COMMANDS = "%s; %s" % (fullseye_view_colours.COMMANDS, fullseye_view_insets_model.COMMANDS)

        def command(self, text):
            """The colours, as text (``lut turbo; range 0,2.5``), or the small windows (``inset add 120,80,40,30 Scratch``)."""
            picture = self.canvas.picture
            if picture is None:
                raise ValueError("the window is empty")
            line = (text if isinstance(text, str) else " ".join(map(str, text))).strip()
            if line.split(None, 1)[:1] in (["inset"], ["insets"]):
                return fullseye_view_insets_model.command(self.insets, line, self._window_of, self._fill_said)
            how = fullseye_view_colours.command(text, picture.array, picture.meta.get("colours"))
            if how != picture.meta.get("colours"):
                self._use(how)
                self._redraw()
            return fullseye_view_colours.sentence(how)

        def _fill_said(self, number):
            self.fill(number)
            return "the picture is shown" if number is None else "inset %d fills the window; back to the picture: inset back" % number

        def _window_of(self, number):
            if self.detail is not None:
                raise ValueError("this window is the large one already")
            old = number in self.insets.views
            self.inset_wanted.emit(number)
            if number not in self.insets.views:
                raise ValueError("this window cannot open another one")
            return "inset %d %s" % (number, "has its window in front" if old else "is open in a window of its own, too")

        def _use(self, how, told=False):
            picture = self.canvas.picture
            self.chosen = how
            if not told:                                         # an inset and its large window have the same brightness and colours
                for watcher in list(self.insets.watchers if self.insets else ()):
                    other = watcher.__self__
                    if other is not self and other.canvas.picture is not None and other.canvas.picture.array is picture.array:
                        other._use(how, True)
                        other._later.start()
            picture.meta = dict(picture.meta, colours=how)
            picture.item = dict(picture.item, meta=picture.meta)
            self.strip.set(picture.array, how)
            self.name_copies()
            self.recoloured.emit()

        def title_note(self):
            picture = self.canvas.picture
            how = picture.meta.get("colours") if picture is not None else None
            return "; ".join(filter(None, (self._said if self.detail is not None else "", fullseye_view_colours.tr("colours assigned: %s") % how["lut"] if how else "")))

        def _recolour(self, **more):
            """From the mouse: the bar follows at once, the picture as fast as it can be computed."""
            picture = self.canvas.picture
            if picture is None:
                return
            try:
                self._use(fullseye_view_colours.settings(picture.array, old=picture.meta.get("colours"), **more))
            except ValueError as exc:
                self.said.emit(str(exc))
                return
            if not self._later.isActive():                       # started again by every movement, it would wait until the hand stops
                self._later.start()

        def _redraw(self):
            if self.canvas.picture is not None:
                self.canvas.set_picture(Picture(self.canvas.picture.item), True)
                self.insets.changed(False)                       # the enlarged pixels have the new colours, too
                self._view_changed()

        def _fill_colours(self):
            self.colour_menu.clear()
            picture = self.canvas.picture
            fullseye_view_colours.fill_menu(self.colour_menu, picture and picture.meta.get("colours"), self._recolour, QtGui, QtCore)

        def describe(self):
            picture = self.canvas.picture
            if picture is None:
                return {}
            facts = {"size": [picture.width, picture.height], "type": picture.meta.get("type", str(picture.array.dtype))}
            if picture.meta.get("note"):
                facts["note"] = picture.meta["note"]
            if picture.meta.get("colours"):
                facts["colours"] = fullseye_view_colours.sentence(picture.meta["colours"])
            if self.detail is not None:
                facts["shows_inset"] = self.detail
                if self._said:
                    facts["remark"] = "the original picture is closed" if self.insets.closed else "the small window was removed"
            elif self.insets is not None and self.insets.all:
                facts["insets"] = len(self.insets.all)
                if len(self.insets.seen) < len(self.insets.all):
                    facts["insets_hidden"] = [i["number"] for i in self.insets.all if i["hidden"]]
                if self.within is not None:
                    facts["filled_by_inset"] = self.within
            return facts

        def shown(self):
            """Width and height of the picture, and the pixels beside and below it that this pane needs itself. A colour bar counts also while it is
            hidden: the buttons do not change sides under the mouse that hides it."""
            picture = self.canvas.picture
            return picture and (picture.width, picture.height, self.strip.width() if picture.meta.get("colours") else 0, 0)

        def view(self):
            if self.canvas.picture is None:
                return {}
            x, y, width, height = self.canvas.visible()
            return {"zoom": round(self.canvas.pixel_scale(), 3), "mode": self.canvas.mode,
                    "area": [int(x), int(y), int(math.ceil(width)), int(math.ceil(height))]}

        def set_view(self, zoom=None, at=None, area=None):
            canvas, picture, self._aim = self.canvas, self.canvas.picture, None
            if picture is None:
                raise ValueError("the window is empty")
            size = (picture.width, picture.height)
            if isinstance(at, str) and at.strip().lower() == "here":        # what the line below the mark says to the person
                mark = canvas.mark
                if mark is None:
                    raise ValueError('nothing is marked in this window: "here" is the point on which the person has clicked')
                at = (mark[0] + mark[2] / 2, mark[1] + mark[3] / 2) if len(mark) == 4 else (mark[0] + 0.5, mark[1] + 0.5)
                at = tuple(max(1.0, v) for v in at)              # never taken for fractions of the picture
            if area is not None:
                box = _numbers(area, 4, "area is x, y, width, height in pixels of the picture (%d x %d)" % size)
                if max(box) <= 1:
                    box = [v * size[i % 2] for i, v in enumerate(box)]
                x, y = max(0.0, box[0]), max(0.0, box[1])
                right, bottom = min(size[0], box[0] + box[2]), min(size[1], box[1] + box[3])
                if right - x <= 0 or bottom - y <= 0:
                    raise ValueError("this area is outside of the picture, which has %d x %d pixels" % size)
                canvas.show_area(x, y, right - x, bottom - y)
            if zoom is not None:
                scale = _zoom(zoom)
                if scale == "fit":
                    canvas.fit()
                elif scale == "1:1":
                    canvas.reset_zoom()
                elif isinstance(scale, tuple):
                    canvas.zoom(scale[0])
                else:
                    canvas._set_scale(scale)
            if at is not None:
                point = _numbers(at, 2, 'at is x, y in pixels of the picture (%d x %d), or "here": the mark of the person' % size)
                if max(point) <= 1 and any(v != int(v) for v in point):
                    point = [point[0] * size[0], point[1] * size[1]]
                if not (0 <= point[0] <= size[0] and 0 <= point[1] <= size[1]):
                    raise ValueError("this position is outside of the picture, which has %d x %d pixels" % size)
                if zoom is None and area is None and canvas.mode == "fit":
                    canvas.zoom(4)
                canvas.centerOn(point[0], point[1])
                self._view_changed()

        @staticmethod
        def thumbnail(item, width, height):
            array = item["arrays"][0]
            step = max(1, min(array.shape[0] // (3 * height), array.shape[1] // (3 * width)))
            small = qimage(QtGui, eight_bit(np.ascontiguousarray(array[::step, ::step]), item["meta"]))
            return small.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

        def tool_actions(self):
            a = self.actions_by_name
            for name in ("mark_area", "mark_line"):
                a[name].setCheckable(True)
                a[name].setProperty("once", True)                # for one drag: a tool, not a switch that says ON or OFF
            return [a["fit"], a["actual_size"], a["zoom_in"], a["zoom_out"], *[a["mark_area"]] * (self.detail is None), *[a["mark_line"]] * (self.lined and self.detail is None), a["copy"], a["save"]]

        lined = False                                            # a chart belongs to this picture: a line in it is its profile

        def set_lined(self, chart, on):
            self.charts = (self.charts | {chart}) if on else self.charts - {chart}
            if bool(self.charts) != self.lined:
                self.lined = bool(self.charts)
                if not self.lined and self.canvas.arm == "line":
                    self.canvas.armed(None)
                self.actions_changed.emit()

        def show_arm(self):
            for name in ("area", "line"):
                self.actions_by_name["mark_" + name].setChecked(self.canvas.arm == name)

        def menu_actions(self):
            a = self.actions_by_name
            picture = self.canvas.picture
            false = [None, a["colours"]] if picture is not None and picture.array.ndim == 2 else []
            coloured = picture is not None and picture.meta.get("colours")
            small = self.layer.menu(self)
            if picture is not None and self.detail is None:
                for save in (True, False):
                    if save and not self.insets.all:
                        continue
                    action = self._inset_files.get(save)
                    if action is None:
                        action = self._inset_files[save] = QtGui.QAction(self)
                        action.setObjectName("save_insets" if save else "save_insets_open")
                        action.triggered.connect(lambda _on=False, s=save: self.insets_dialog(s))
                    action.setText(tr_inset("Save the small windows…" if save else "Open saved small windows…"))
                    small.append(action)
            return [*small, *[None] * bool(small), a["fit"], a["actual_size"], a["zoom_in"], a["zoom_out"], None, *[a["mark_area"]] * (self.detail is None), *[a["mark_line"]] * (self.lined and self.detail is None), *[a["clear_mark"]] * (self.canvas.mark is not None), *false, None, *[a["copy_original"]] * bool(coloured), a["copy"], a["copy_visible"], a["copy_value"],
                    None, a["save"], *[a["save_shown"]] * bool(coloured), a["save_seen"]] + ([None, a["rate"]] if self.canvas.picture is not None and self.canvas.picture.meta.get("timing") else [])

        def data(self):
            return [self.canvas.picture.array] if self.canvas.picture is not None else []

        def marked(self):
            mark, picture = self.canvas.mark, self.canvas.picture
            if mark is None or picture is None:
                return None
            if len(mark) == 4:
                return {"area": list(mark)}
            return {"point": list(mark), "value": picture.value(*mark)}

        def copy(self, what=None):
            """Write the clipboard and return the note for the person. Only called when somebody asks for it."""
            what = {"seen": "visible", "as seen": "visible", "shown": "picture", "image": "picture"}.get(what, what) or "picture"
            picture = self.canvas.picture
            if picture is None:
                raise ValueError("the window is empty")
            if what == "value":
                text = self._value_text(picture)
                to_clipboard(QtGui, lambda: _with_text(QtCore, text))
                return "%s: %s" % (tr("copied"), text)
            if what in ("picture", "visible", "original"):
                image, coloured = picture.levels[0], picture.meta.get("colours")
                if what == "visible":
                    image = self.seen()
                elif what == "original":
                    image = qimage(QtGui, eight_bit(picture.array, {k: v for k, v in picture.meta.items() if k != "colours"})) if coloured else image
                elif coloured and "colours" not in self.hidden:  # colours mean nothing without their bar; whoever hides it is told so
                    image = qimage(QtGui, fullseye_view_colours.with_bar(picture.array, coloured))
                flat = image
                if image.hasAlphaChannel():                      # programs that know no transparency get white, not black
                    flat = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
                    flat.fill(Qt.GlobalColor.white)
                    with QtGui.QPainter(flat) as p:
                        p.drawImage(0, 0, image)
                flat, png = flat.convertToFormat(QtGui.QImage.Format.Format_RGB32), QtCore.QBuffer()
                png.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                small = image.width() * image.height() <= 40_000_000 and image.save(png, "PNG", 80)

                def content():
                    data = QtCore.QMimeData()
                    data.setImageData(flat)
                    if small:
                        data.setData("image/png", png.data())
                        data.setData('application/x-qt-windows-mime;value="PNG"', png.data())
                    return data
                to_clipboard(QtGui, content)
                return self.without(tr("copied")) if coloured and what != "original" else tr("copied")
            raise ValueError("copy takes picture, visible, value or original, not %r" % (what,))

        def seen(self):
            """What the window shows of the picture: what is laid over it as far as it is not hidden, never a button, a hint or a sign of the mouse."""
            self.strip.mark(None)
            self.layer.plain = True
            try:
                if self.canvas.picture.meta.get("colours") or not self.notes.isHidden():
                    return _grab_picture(self, self.rect().adjusted(0, self._top(), 0, 0)).toImage()
                return _grab_picture(self.canvas.viewport()).toImage()
            finally:
                self.layer.plain = False

        def _top(self):
            """The height of the tabs, which are no part of what is seen of the picture."""
            return 0 if self.tabs is None or self.tabs.isHidden() else self.tabs.height()

        def _seen_array(self):
            image = self.seen().convertToFormat(QtGui.QImage.Format.Format_RGB888)
            rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
            return rows[:, :3 * image.width()].reshape(image.height(), image.width(), 3).copy()

        def scene(self):
            """What :meth:`seen` shows as a drawing: the picture and its marks as pixels, the lines and the small windows as shapes and letters."""
            from fullseye_view_chart_draw import Scene
            layer, self.canvas.layer = self.layer, None
            try:
                below = self._seen_array()
            finally:
                self.canvas.layer = layer
            ratio, whole = self.canvas.devicePixelRatioF(), self.canvas.picture.meta.get("colours") or not self.notes.isHidden()
            scene = Scene(round(below.shape[1] / ratio), round(below.shape[0] / ratio))
            scene.image(0, 0, *scene.size, np.concatenate([below, np.full((*below.shape[:2], 1), 255, np.uint8)], 2), smooth=False)
            if "insets" not in self.hidden and self.insets is not None and not self.notes.alone:
                view, look = layer.view(), layer.look()
                at = self.canvas.viewport().mapTo(self, QtCore.QPoint(0, -self._top())) if whole else QtCore.QPoint(0, 0)
                drawn = self.insets.lines(view, look, layer.only) if layer.only is not None else self.insets.draw(view, look)
                scene.extend(fullseye_view_insets_model.shifted(drawn, at.x(), at.y()))
            return scene

        def _save_insets(self, path):
            """The small windows alone (``.insets.json``), or the picture with them as SVG, HTML, Word or PowerPoint."""
            import fullseye_view_insets_files as files
            import fullseye_view_insets_report as report
            from formula_report import _write
            ending = os.path.splitext(path)[1].lower()
            if ending == ".json":
                _write(path, files.text_of(self.insets, self.canvas.picture.array).encode("utf-8"), ending)
                return
            families = ", ".join(dict.fromkeys([QtGui.QFontInfo(self.canvas.font()).family(), "Segoe UI", "Noto Sans", "Helvetica", "Arial", "sans-serif"]))
            if ending == ".svg":
                from fullseye_view_chart_draw import to_svg
                _write(path, to_svg(self.scene(), language(), families).encode("utf-8"), ending)
                return
            report.write(path, self._seen_array(), self.scene() if ending in (".html", ".htm") else None, self.insets, self.layer.cut, language(), families)

        def open_insets(self, path):
            """Saved small windows come to those that are there. Only the person does this with the mouse; a program gives the file to ``show``."""
            import fullseye_view_insets_files as files
            array = self.canvas.picture.array
            given = files.listed(files.read_file(path), array)
            new = fullseye_view_insets_model.read_all(given, array.shape[1::-1])
            self.insets.keep()
            taken = {i["number"] for i in self.insets.all}
            for inset in new.all:
                if inset["number"] in taken or inset["number"] <= self.insets.count and self.insets.all:
                    inset = dict(inset, number=self.insets.count + 1)
                self.insets.count = max(self.insets.count, inset["number"])
                self.insets.all.append(inset)
            self.insets.changed(True)
            return len(new.all)

        def _open_and_say(self, path):
            try:
                self.open_insets(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(tr("not opened: %s") % (str(exc) or type(exc).__name__))

        def insets_dialog(self, save):
            words = tr_inset("Save the small windows…" if save else "Open saved small windows…").rstrip("…")
            dialog = QtWidgets.QFileDialog(self.window(), words, os.path.splitext(self.file_name)[0] + ".insets.json" if save else "", "Fullseye insets (*.insets.json)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave if save else QtWidgets.QFileDialog.AcceptMode.AcceptOpen)
            if save:
                dialog.setDefaultSuffix("insets.json")
            else:
                dialog.setFileMode(QtWidgets.QFileDialog.FileMode.ExistingFile)
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileSelected.connect(self._save_and_say if save else self._open_and_say)
            self.dialog = dialog
            dialog.open()

        def _value_text(self, picture):
            """The value that the person means: at the mark, else under the mouse. Never one that nobody has pointed at."""
            mark = self.canvas.mark
            if mark is not None and len(mark) == 4:
                x, y, width, height = mark
                part = picture.array[y:y + height, x:x + width]
                part = (part != 0 if picture.meta.get("bool") else np.abs(part) if part.dtype.kind == "c" else part).astype(np.float64)
                channels = [c[np.isfinite(c)] for c in ([part] if part.ndim == 2 else np.moveaxis(part, 2, 0))]
                if not all(c.size for c in channels):
                    raise ValueError("there is no number in the marked area")
                texts = [", ".join("%.6g" % f(c) for c in channels) for f in (np.mean, np.min, np.max)]
                return ("x=%d y=%d width=%d height=%d mean=%s min=%s max=%s" if len(channels) == 1 else
                        "x=%d y=%d width=%d height=%d mean=(%s) min=(%s) max=(%s)") % (x, y, width, height, *texts)
            point = mark or self.canvas.cursor or self.canvas.meant
            if point is None:
                raise ValueError("which value? Click on the point in the picture first")
            return "x=%d y=%d value=%s" % (*point, picture.value(*point))

        def save(self, path):
            """Write the picture: the numbers themselves where the format can hold them, else as shown. False colours belong to the window and not to
            the numbers: only a name such as ``height.shown.png`` writes them, together with their bar. ``height.seen.png`` writes what the window
            shows: the visible part with what is laid over it."""
            picture = self.canvas.picture
            if picture is None:
                raise ValueError("the window is empty")
            colours, (stem, ending) = picture.meta.get("colours"), os.path.splitext(os.fspath(path).lower())
            if ending in _DRAWN or stem.endswith(".insets") and ending == ".json":
                self._save_insets(os.path.abspath(os.fspath(path)))
                return
            if stem.endswith(".seen"):
                save_picture(self._seen_array(), {"low": 0, "high": 255}, path)
                return
            if colours and stem.endswith(".shown"):
                save_picture(eight_bit(picture.array, picture.meta) if "colours" in self.hidden else fullseye_view_colours.with_bar(picture.array, colours), {"low": 0, "high": 255}, path)
                return
            save_picture(picture.array, {k: v for k, v in picture.meta.items() if k != "colours"}, path)

        def release(self):
            self.leave_insets()
            self.canvas.picture = None

        # -- for the window ------------------------------------------------------------- #
        def save_dialog(self, shown=""):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            dialog = QtWidgets.QFileDialog(self.window(), tr({".shown": "Save in these colours…", ".seen": "Save as seen in the window…"}.get(
                shown, "Save only the original picture…")).rstrip("…"), shown.join(os.path.splitext(self.file_name)),
                                           "PNG (*.png);;SVG (*.svg);;HTML (*.html);;Word (*.docx);;PowerPoint (*.pptx);;JPEG (*.jpg *.jpeg)" if shown == ".seen" else
                                           "PNG (*.png);;TIFF (*.tif *.tiff);;JPEG (*.jpg *.jpeg);;BMP (*.bmp);;WebP (*.webp);;NumPy (*.npy)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("png")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        def _copy_and_say(self, what=None):
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(tr("not copied: %s") % (str(exc) or type(exc).__name__))

        def _save_and_say(self, path):
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(tr("not saved: %s") % (str(exc) or type(exc).__name__))
            else:
                self.said.emit(self.saved(tr("saved: %s") % os.path.basename(path), path))

        def _left(self):
            """How many small windows are hidden one by one; 0 when the eye hides all of them, which is said for itself."""
            return len(self.insets.all) - len(self.insets.seen) if self.insets is not None and self.detail is None and "insets" not in self.hidden else 0

        def missed(self):
            left = self._left()
            return super().missed() + ("; without %d small window%s (hidden one by one)" % (left, "s" * (left > 1)) if left else "")

        def without(self, note):
            left, note = self._left(), super().without(note)
            return " ".join(filter(None, (note, "(%s)" % fullseye_view_insets_model.hidden_words(left)))) if left else note

        def each_inset(self):
            """A menu with a check for each small window, or ``None``; it stays open while several are chosen, and a long one can be scrolled."""
            if self.detail is not None or self.insets is None or not self.insets.all:
                return None
            if self.inset_menu is None:
                self.inset_menu = QtWidgets.QMenu(self)
                self.inset_menu.setObjectName("each_inset")
                self.inset_menu.setToolTipsVisible(True)         # only what is cut has one
                self.inset_menu.setStyleSheet("QMenu { menu-scrollable: 1; }")
                self.inset_menu.installEventFilter(self)
            menu, insets = self.inset_menu, self.insets
            menu.clear()
            menu.setTitle(tr_inset("Each small window"))
            menu.setEnabled("insets" not in self.hidden)

            def turn(on, number):
                (insets.show if on else insets.hide)([number])
                everything.setEnabled(len(insets.seen) < len(insets.all))
            everything = menu.addAction(tr_inset("Show all small windows"))
            everything.setObjectName("show_all_insets")
            everything.setEnabled(len(insets.seen) < len(insets.all))
            everything.triggered.connect(lambda _on=False: insets.show())
            menu.addSeparator()
            for inset in insets.all:
                title = inset["title"] if len(inset["title"]) <= 60 else inset["title"][:59] + "…"
                action = menu.addAction(("%d  %s" % (inset["number"], title)).replace("&", "&&").rstrip())
                if title != inset["title"]:
                    action.setToolTip(tips.plain(inset["title"]))
                action.setCheckable(True)
                action.setChecked(not inset["hidden"])
                action.triggered.connect(lambda on, n=inset["number"]: turn(on, n))
            return menu

        inset_menu = None

        def eventFilter(self, thing, event):
            if thing is self.inset_menu and event.type() == QtCore.QEvent.Type.MouseButtonRelease:
                action = thing.actionAt(event.position().toPoint())
                if action is not None and action.isCheckable() and action.isEnabled():
                    action.trigger()
                    return True
            return super().eventFilter(thing, event)

        def saved(self, note, path):
            """The original picture misses nothing: only what was saved in colours or as seen can."""
            return self.without(note) if os.path.splitext(os.fspath(path))[0].lower().endswith((".shown", ".seen")) or str(path).lower().endswith(_DRAWN) else note

        def _view_changed(self):
            picture = self.canvas.picture
            if picture is None:
                return
            parts = ["%d × %d" % (picture.width, picture.height), str(picture.meta.get("type", "")),
                     ("%.0f %%" if self.canvas.pixel_scale() >= 10 else "%.4g %%") % (self.canvas.pixel_scale() * 100)]
            if picture.meta.get("timing"):
                parts.insert(0, fullseye_time_widget.time_text(picture.meta["timing"]))
            if self.canvas.cursor is not None:                   # first in the line: a narrow window cuts it at the end
                x, y = self.canvas.cursor
                parts.insert(0, "x=%d, y=%d: %s" % (x, y, picture.value(x, y)))
            if picture.meta.get("note"):
                parts.append(tr_note(picture.meta["note"]))
            if picture.meta.get("colours"):
                self.strip.mark(float(picture.array[self.canvas.cursor[::-1]]) if self.canvas.cursor is not None else None)
                parts.append(fullseye_view_colours.tr("colours assigned: %s") % picture.meta["colours"]["lut"])
            self.status.emit("   ·   ".join(p for p in parts if p))
            self.view_changed.emit()

    return RasterPane


def _zoom(value):
    """``"fit"``, ``"1:1"``, a factor (4 = one picture pixel on 4 x 4 screen pixels) or ``(factor,)`` for in and out."""
    right = 'zoom is "fit", "1:1", "in", "out" or a factor such as 4'
    if isinstance(value, str):
        word = value.strip().lower().replace(" ", "")
        if word in ("fit", "whole", "all", "reset", "window"):
            return "fit"
        if word in ("1:1", "actual", "original", "100%", "1x"):
            return "1:1"
        if word in ("in", "+", "bigger", "larger"):
            return (1.6,)
        if word in ("out", "-", "smaller"):
            return (1 / 1.6,)
        percent = word.endswith("%")
        try:
            value = float(word.rstrip("x%")) / (100 if percent else 1)
        except ValueError:
            raise ValueError(right) from None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(right)
    return float(value)


def _with_text(QtCore, text):
    data = QtCore.QMimeData()
    data.setText(text)
    return data


def to_clipboard(QtGui, content, pauses=(0.05, 0.1, 0.2, 0.3, 0)):
    """Give ``content()`` to the clipboard and look whether it is there: another program may hold it for a moment."""
    board = QtGui.QGuiApplication.clipboard()
    for pause in pauses:
        board.setMimeData(content())
        if QtGui.QGuiApplication.platformName() in ("offscreen", "minimal") or board.ownsClipboard():
            return
        time.sleep(pause)
    raise OSError("another program holds the clipboard; nothing was copied, try again")


def save_picture(array, meta, path):
    """Write *array* to *path* completely or not at all (a temporary file in the same folder, then a rename)."""
    from PIL import Image

    path = os.path.abspath(os.fspath(path))
    ext = os.path.splitext(path)[1].lower()
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("no folder %s" % folder)
    handle, temporary = _open_temporary(suffix=ext or ".png", prefix=".fullseye-", dir=folder)
    try:
        with os.fdopen(handle, "wb") as fh:
            if ext == ".npy":
                np.save(fh, array.astype(bool) if meta.get("bool") else array)
            elif ext in (".tif", ".tiff") and not meta.get("bool"):
                import tifffile
                fh.close()                                       # tifffile wants the name: this file object has none
                tifffile.imwrite(temporary, array, photometric="rgb" if array.ndim == 3 else "minisblack")
            else:
                shown = eight_bit(array, meta)
                if ext == ".png" and array.dtype == np.uint16 and array.ndim == 2:
                    shown = np.asarray(array)
                image = Image.fromarray(shown)
                if ext in (".jpg", ".jpeg", ".bmp") and image.mode == "RGBA":
                    ground = Image.new("RGB", image.size, "white")
                    ground.paste(image, mask=image.getchannel("A"))
                    image = ground
                kind = {".jpg": "JPEG", ".jpeg": "JPEG", ".bmp": "BMP", ".webp": "WEBP", ".gif": "GIF", ".png": "PNG", "": "PNG",
                        ".tif": "TIFF", ".tiff": "TIFF"}.get(ext)
                if kind is None:
                    raise ValueError("%s is not a format for saving: use .png, .tif, .jpg, .bmp, .webp or .npy" % ext)
                image.save(fh, kind, **({"quality": 95} if kind == "JPEG" else {"lossless": True} if kind == "WEBP" else {}))
        if os.name != "nt":                                      # a temporary file is private; the picture gets the usual rights
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(temporary, 0o666 & ~mask)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
