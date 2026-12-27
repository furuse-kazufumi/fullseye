# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Every visible word of the chart window, in one table: English, Japanese, Simplified and Traditional Chinese, Korean, German, French.

The translations are UNREVIEWED: they were written together with the code and no native speaker has read them yet. A test makes sure that
each entry has all seven languages and the same ``%s`` in each of them. Standard library only.
"""
from __future__ import annotations

LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "fr")
REVIEWED = {"en": True, "ja": False, "zh": False, "tw": False, "ko": False, "de": False, "fr": False}

_ROWS = {
    # views
    "histogram": ("Histogram", "ヒストグラム", "直方图", "直方圖", "히스토그램", "Histogramm", "Histogramme"),
    "hue": ("Hue wheel", "色相環", "色相环", "色相環", "색상환", "Farbkreis", "Cercle des teintes"),
    "profile": ("Line profile", "ラインプロファイル", "线剖面", "線剖面", "선 프로파일", "Linienprofil", "Profil de ligne"),
    "joint": ("2-D histogram", "2 次元ヒストグラム", "二维直方图", "二維直方圖", "2차원 히스토그램", "2-D-Histogramm", "Histogramme 2D"),
    "scatter": ("Scatter", "散布図", "散点图", "散佈圖", "산점도", "Streudiagramm", "Nuage de points"),
    # features
    "grey": ("grey value", "濃度値", "灰度值", "灰階值", "회색값", "Grauwert", "niveau de gris"),
    "red": ("red", "赤", "红", "紅", "빨강", "Rot", "rouge"),
    "green": ("green", "緑", "绿", "綠", "초록", "Grün", "vert"),
    "blue": ("blue", "青", "蓝", "藍", "파랑", "Blau", "bleu"),
    "hue_axis": ("hue", "色相", "色相", "色相", "색상", "Farbton", "teinte"),
    "chroma": ("colourfulness", "彩度", "彩度", "彩度", "채도", "Buntheit", "saturation"),
    "brightness": ("brightness (largest channel)", "明るさ(最大チャネル)", "亮度(最大通道)", "亮度(最大通道)", "밝기(최대 채널)",
                   "Helligkeit (größter Kanal)", "luminosité (canal maximal)"),
    "gradient": ("grey-value slope", "濃度勾配", "灰度梯度", "灰階梯度", "회색값 기울기", "Grauwertsteigung", "pente des gris"),
    # axes
    "pixels": ("pixels", "画素数", "像素数", "像素數", "화소 수", "Pixel", "pixels"),
    "pixels per %s": ("pixels per %s", "画素数 / %s", "像素数 / %s", "像素數 / %s", "화소 수 / %s", "Pixel je %s", "pixels par %s"),
    "share per %s": ("%% of the pixels per %s", "画素の割合 %% / %s", "像素占比 %% / %s", "像素占比 %% / %s", "화소 비율 %% / %s", "%% der Pixel je %s",
                     "%% des pixels par %s"),
    "share": ("% of the pixels", "画素の割合 %", "像素占比 %", "像素占比 %", "화소 비율 %", "% der Pixel", "% des pixels"),
    "%s levels": ("%s levels", "%s 階調", "%s 级", "%s 階", "%s단계", "%s Stufen", "%s niveaux"),
    "cumulative": ("% of the pixels up to this value", "この値以下の画素 %", "不超过此值的像素 %", "不超過此值的像素 %", "이 값 이하의 화소 %",
                   "% der Pixel bis zu diesem Wert", "% des pixels jusqu’à cette valeur"),
    "distance": ("distance along the line", "線に沿った距離", "沿线距离", "沿線距離", "선을 따른 거리", "Abstand auf der Linie",
                 "distance le long de la ligne"),
    "%s bit": ("%s bit", "%s ビット", "%s 位", "%s 位元", "%s비트", "%s Bit", "%s bits"),
    "log": ("logarithmic", "対数", "对数", "對數", "로그", "logarithmisch", "logarithmique"),
    # read-out
    "%s of the pixels": ("%s of the pixels", "全画素の %s", "占像素 %s", "占像素 %s", "화소의 %s", "%s der Pixel", "%s des pixels"),
    "%s regions": ("%s regions", "領域 %s 個", "%s 个区域", "%s 個區域", "영역 %s개", "%s Gebiete", "%s régions"),
    "%s edges": ("%s edges", "エッジ %s 本", "%s 条边缘", "%s 條邊緣", "에지 %s개", "%s Kanten", "%s contours"),
    "counting pixels": ("first look, counting all pixels", "速報表示、全画素を集計中", "预览,正在统计全部像素", "預覽,正在統計全部像素",
                        "미리 보기, 전체 화소 집계 중", "Vorschau, alle Pixel werden gezählt", "aperçu, comptage de tous les pixels"),
    "up to here": ("up to here %s", "ここまで %s", "累计 %s", "累計 %s", "누적 %s", "bis hier %s", "jusqu’ici %s"),
    "point": ("x=%s, y=%s", "x=%s, y=%s", "x=%s, y=%s", "x=%s, y=%s", "x=%s, y=%s", "x=%s, y=%s", "x=%s, y=%s"),
    "length": ("length %s", "長さ %s", "长度 %s", "長度 %s", "길이 %s", "Länge %s", "longueur %s"),
    "mean": ("mean", "平均", "平均", "平均", "평균", "Mittel", "moyenne"),
    "%s left out": ("%s pixels without a finite value are left out", "有限値でない %s 画素を除外", "已排除 %s 个非有限值像素",
                    "已排除 %s 個非有限值像素", "유한하지 않은 화소 %s개 제외", "%s Pixel ohne endlichen Wert ausgelassen",
                    "%s pixels sans valeur finie exclus"),
    # hints and messages
    "hint histogram": ("Drag across the chart to select pixels", "グラフ上をドラッグして画素を選択", "在图上拖动以选择像素", "在圖上拖曳以選取像素",
                       "그래프를 끌어 화소 선택", "Im Diagramm ziehen, um Pixel zu wählen", "Glisser sur le graphique pour choisir des pixels"),
    "hint hue": ("Drag around the wheel to select a hue range", "環に沿ってドラッグして色相範囲を選択", "沿色环拖动以选择色相范围",
                 "沿色環拖曳以選取色相範圍", "색상환을 따라 끌어 색상 범위 선택", "Am Kreis entlang ziehen, um Farbtöne zu wählen",
                 "Glisser autour du cercle pour choisir des teintes"),
    "hint profile": ("Ctrl + drag in the picture draws the line", "画像上で Ctrl + ドラッグすると線を引けます", "在图像中按 Ctrl 拖动可画线",
                     "在影像中按 Ctrl 拖曳可畫線", "이미지에서 Ctrl + 끌기로 선 그리기", "Strg + Ziehen im Bild zeichnet die Linie",
                     "Ctrl + glisser dans l’image trace la ligne"),
    "hint joint": ("Drag a box to select pixels", "枠をドラッグして画素を選択", "拖出方框以选择像素", "拖出方框以選取像素", "상자를 끌어 화소 선택",
                   "Rahmen aufziehen, um Pixel zu wählen", "Tracer un cadre pour choisir des pixels"),
    "empty": ("No picture yet", "まだ画像がありません", "尚无图像", "尚無影像", "아직 이미지가 없습니다", "Noch kein Bild", "Pas encore d’image"),
    "needs colour": ("This chart needs a colour picture", "このグラフにはカラー画像が必要です", "此图表需要彩色图像", "此圖表需要彩色影像",
                     "이 그래프에는 컬러 이미지가 필요합니다", "Dieses Diagramm braucht ein Farbbild", "Ce graphique demande une image en couleur"),
    "grey only": ("No pixel has a colour", "色のある画素がありません", "没有彩色像素", "沒有彩色像素", "색이 있는 화소가 없습니다", "Kein Pixel hat eine Farbe",
                  "Aucun pixel n’a de couleur"),
    "no number": ("The picture holds no finite number", "画像に有限の数値がありません", "图像中没有有限数值", "影像中沒有有限數值",
                  "이미지에 유한한 숫자가 없습니다", "Das Bild enthält keine endliche Zahl", "L’image ne contient aucun nombre fini"),
    "failed: %s": ("This chart cannot be drawn: %s", "このグラフは描けません: %s", "无法绘制此图表: %s", "無法繪製此圖表: %s", "이 그래프를 그릴 수 없습니다: %s",
                   "Dieses Diagramm kann nicht gezeichnet werden: %s", "Impossible de dessiner ce graphique : %s"),
    "copied": ("copied", "コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "copié"),
    "not copied: %s": ("not copied: %s", "コピーできませんでした: %s", "未能复制: %s", "無法複製: %s", "복사하지 못했습니다: %s", "nicht kopiert: %s",
                       "non copié : %s"),
    "saved: %s": ("saved: %s", "保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "enregistré : %s"),
    "not saved: %s": ("not saved: %s", "保存できませんでした: %s", "未能保存: %s", "無法儲存: %s", "저장하지 못했습니다: %s", "nicht gespeichert: %s",
                      "non enregistré : %s"),
    # actions
    "Logarithmic": ("Logarithmic counts", "画素数を対数で表示", "对数计数", "對數計數", "로그 화소 수", "Anzahl logarithmisch", "Nombre en logarithme"),
    "Cumulative": ("Cumulative", "累積", "累积", "累積", "누적", "Kumuliert", "Cumulé"),
    "Channels": ("Red, green and blue", "赤・緑・青", "红、绿、蓝", "紅、綠、藍", "빨강·초록·파랑", "Rot, Grün und Blau", "Rouge, vert et bleu"),
    "Threshold": ("Threshold line (automatic start)", "しきい値線(自動で開始)", "阈值线(自动起始)", "閾值線(自動起始)", "임계값 선(자동 시작)",
                  "Schwellenlinie (automatischer Start)", "Ligne de seuil (départ automatique)"),
    "Whole range": ("Whole range", "全範囲", "全部范围", "全部範圍", "전체 범위", "Ganzer Bereich", "Plage entière"),
    "Clear": ("Clear the selection", "選択を解除", "清除选择", "清除選取", "선택 해제", "Auswahl aufheben", "Effacer la sélection"),
    "Copy numbers": ("Copy the numbers (table)", "数値をコピー(表)", "复制数值(表格)", "複製數值(表格)", "숫자 복사(표)", "Zahlen kopieren (Tabelle)",
                     "Copier les nombres (tableau)"),
    "Copy as picture": ("Copy as picture", "画像としてコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "Copier comme image"),
    "Copy command": ("Copy the command for this selection", "この選択を再現するコマンドをコピー", "复制重现此选择的命令", "複製重現此選取的指令",
                     "이 선택을 재현하는 명령 복사", "Befehl für diese Auswahl kopieren", "Copier la commande de cette sélection"),
    "Save": ("Save the chart…", "グラフを保存…", "保存图表…", "儲存圖表…", "그래프 저장…", "Diagramm speichern…", "Enregistrer le graphique…"),
    "Horizontal axis": ("Horizontal axis", "横軸", "横轴", "橫軸", "가로축", "Waagerechte Achse", "Axe horizontal"),
    "Vertical axis": ("Vertical axis", "縦軸", "纵轴", "縱軸", "세로축", "Senkrechte Achse", "Axe vertical"),
    "Selected channel": ("Channel of the selection", "選択するチャネル", "用于选择的通道", "用於選取的通道", "선택할 채널", "Kanal der Auswahl",
                         "Canal de la sélection"),
    "Picture": ("Picture", "画像", "图像", "影像", "이미지", "Bild", "Image"),
    "More charts": ("More charts", "その他のグラフ", "更多图表", "更多圖表", "다른 그래프", "Weitere Diagramme", "Autres graphiques"),
}
WORDS = {key: dict(zip(LANGUAGES, row)) for key, row in _ROWS.items()}


def word(key, lang="en"):
    """The visible text for *key*; an unknown language gives English, an unknown key (the name of a picture) comes back as it is."""
    row = WORDS.get(key)
    return key if row is None else row.get(lang) or row["en"]


def grouped(number, lang="en"):
    """12345 -> 12,345 (12.345 in German, a narrow space in French)."""
    return format(int(number), ",").replace(",", {"de": ".", "fr": "\u202f"}.get(lang, ","))


def decimal(text, lang="en"):
    """A number as text with the decimal sign of the language."""
    return text.replace(".", ",") if lang in ("de", "fr") else text


def percent(share, lang="en"):
    """0.1234 -> 12.3 %; small shares keep two digits that count, and something is never called 0 or 100 %."""
    value = 100.0 * share
    if value <= 0 or value >= 100:
        text = "%g" % min(100.0, max(0.0, value))
    elif value < 0.001:
        text = "< 0.001"
    elif value < 1:
        text = "%.2g" % value if value >= 0.1 else "%.3f" % value
    elif value > 99.9:
        text = "> 99.9"
    else:
        text = "%.1f" % value
    return decimal(text, lang) + " %"
