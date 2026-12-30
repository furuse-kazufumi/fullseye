# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Every visible word of the waveform window: English, Japanese, Simplified and Traditional Chinese, Korean, German, French.

The translations are UNREVIEWED: no native speaker has read them yet. Sentences about a measurement are not here: they are those of
:func:`analog_waveforms.waveform_edges`, shown as they are (``fullseye/i18n``). Standard library only.
"""
from __future__ import annotations

from fullseye_view_chart_words import LANGUAGES

_ROWS = {
    "period": ("Period", "周期", "周期", "週期", "주기", "Periode", "Période"),
    "frequency": ("Frequency", "周波数", "频率", "頻率", "주파수", "Frequenz", "Fréquence"),
    "width": ("Width", "幅", "宽度", "寬度", "폭", "Breite", "Largeur"),
    "rise_time": ("Rise time", "上がり時間", "上升时间", "上升時間", "상승 시간", "Anstiegszeit", "Temps de montée"),
    "fall_time": ("Fall time", "下がり時間", "下降时间", "下降時間", "하강 시간", "Abfallzeit", "Temps de descente"),
    "low": ("Low level", "低いレベル", "低电平", "低位準", "낮은 레벨", "Unterer Pegel", "Niveau bas"),
    "high": ("High level", "高いレベル", "高电平", "高位準", "높은 레벨", "Oberer Pegel", "Niveau haut"),
    "level %s from %s": ("Level %s from %s", "レベル %s  %s から", "电平 %s 自 %s", "位準 %s 自 %s", "레벨 %s  %s부터", "Pegel %s ab %s", "Niveau %s dès %s"),
    "%s more levels": ("%s more levels", "ほか %s レベル", "另有 %s 个电平", "另有 %s 個位準", "그 외 레벨 %s개", "%s weitere Pegel", "%s autres niveaux"),
    "measuring": ("Measuring …", "測っています…", "正在测量…", "正在量測…", "측정 중…", "Messung läuft …", "Mesure en cours …"),
    "trigger": ("Trigger", "トリガ", "触发", "觸發", "트리거", "Trigger", "Déclenchement"),
    "off": ("off", "なし", "关", "關", "끔", "aus", "désactivé"),
    "none found": ("the line does not pass this height, so it is not aligned", "この高さを横切る所がないので、そろえていません", "曲线没有越过此高度，因此未对齐",
                   "曲線沒有越過此高度，因此未對齊", "이 높이를 지나는 곳이 없어 맞추지 않았습니다", "Diese Höhe wird nicht gekreuzt, daher nicht ausgerichtet",
                   "aucun passage à cette hauteur : pas d'alignement"),
    "%s laid over": ("%s laid over each other", "%s 回を重ねて表示", "叠加显示 %s 次", "疊加顯示 %s 次", "%s회 겹쳐 표시", "%s überlagert", "%s superposés"),
    "latest %s of %s": ("the latest %s shown (of %s)", "最新 %s 回を表示(全 %s 回)", "显示最近 %s 次（共 %s 次）", "顯示最近 %s 次（共 %s 次）", "최근 %s회 표시(전체 %s회)",
                        "die letzten %s gezeigt (von %s)", "les %s derniers (sur %s)"),
    "latest %s": ("the latest %s shown", "最新 %s 回を表示", "显示最近 %s 次", "顯示最近 %s 次", "최근 %s회 표시", "die letzten %s gezeigt", "les %s derniers"),
    "about %s, %s to %s": ("about %s passes (%s to %s, depending on how they are counted)", "約 %s 回(数え方で %s〜%s)", "约 %s 次（因计数方式而异：%s～%s）",
                           "約 %s 次（因計數方式而異：%s～%s）", "약 %s회(세는 방법에 따라 %s~%s)", "etwa %s Durchgänge (je nach Zählweise %s bis %s)",
                           "environ %s passages (%s à %s selon le comptage)"),
    "earlier: %s at %s": ("an earlier pass reaches %s (at %s)", "前の回に %s があります(時刻 %s)", "更早的一次达到 %s（时刻 %s）", "更早的一次達到 %s（時刻 %s）",
                          "이전 회에 %s 도달(시각 %s)", "früher: %s erreicht (bei %s)", "un passage antérieur atteint %s (à %s)"),
    # why nothing was measured
    "no memory": ("Not measured: the record needs more memory than there is.", "測れません。記録が長く、メモリが足りません。", "无法测量：记录太长，内存不足。", "無法量測：記錄太長，記憶體不足。",
                  "측정할 수 없습니다. 기록이 길어 메모리가 부족합니다.", "Nicht gemessen: Der Speicher reicht für diese Aufzeichnung nicht.", "Pas de mesure : mémoire insuffisante."),
    "no gaps": ("Not measured: some samples have no value.", "測れません。値の無い点があります。", "无法测量：有些采样点没有数值。", "無法量測：有些取樣點沒有數值。",
                "측정할 수 없습니다. 값이 없는 샘플이 있습니다.", "Nicht gemessen: Einige Abtastwerte fehlen.", "Pas de mesure : des échantillons n'ont pas de valeur."),
    "no samples": ("Not measured: there are too few samples.", "測れません。点の数が足りません。", "无法测量：采样点太少。", "無法量測：取樣點太少。", "측정할 수 없습니다. 샘플이 너무 적습니다.",
                   "Nicht gemessen: Es sind zu wenige Abtastwerte.", "Pas de mesure : trop peu d'échantillons."),
    "no change": ("Not measured: the value does not change.", "測れません。値が変わっていません。", "无法测量：数值没有变化。", "無法量測：數值沒有變化。", "측정할 수 없습니다. 값이 변하지 않습니다.",
                  "Nicht gemessen: Der Wert ändert sich nicht.", "Pas de mesure : la valeur ne change pas."),
    "no range": ("Not measured: the numbers are too large or too close together.", "測れません。数が大きすぎるか、差が細かすぎます。", "无法测量：数值过大或相差过小。", "無法量測：數值過大或相差過小。",
                 "측정할 수 없습니다. 수가 너무 크거나 차이가 너무 작습니다.", "Nicht gemessen: Die Zahlen sind zu groß oder liegen zu dicht beieinander.", "Pas de mesure : nombres trop grands ou trop proches."),
    "no levels": ("Not measured: no two flat levels were found.", "測れません。平らなレベルが 2 つ見つかりません。", "无法测量：没有找到两个平坦的电平。", "無法量測：沒有找到兩個平坦的位準。",
                  "측정할 수 없습니다. 평탄한 레벨 두 개를 찾지 못했습니다.", "Nicht gemessen: Es wurden keine zwei flachen Pegel gefunden.", "Pas de mesure : deux niveaux plats n'ont pas été trouvés."),
    "%s samples": ("%s samples", "%s 点", "%s 个采样点", "%s 個取樣點", "샘플 %s개", "%s Abtastwerte", "%s échantillons"),
    "Trigger": ("Trigger: off, rising, falling", "トリガ: なし、上がり、下がり", "触发: 关、上升、下降", "觸發: 關、上升、下降", "트리거: 끔, 상승, 하강",
                "Trigger: aus, steigend, fallend", "Déclenchement : désactivé, montant, descendant"),
    "Time cursors": ("Time cursors A and B", "縦のカーソル A・B", "时间光标 A、B", "時間游標 A、B", "시간 커서 A, B", "Zeitcursor A und B", "Curseurs de temps A et B"),
    "Level cursors": ("Level cursors 1 and 2", "横のカーソル 1・2", "电平光标 1、2", "位準游標 1、2", "레벨 커서 1, 2", "Pegelcursor 1 und 2", "Curseurs de niveau 1 et 2"),
    "Whole record": ("Whole record", "全体を見る", "显示全部", "顯示全部", "전체 보기", "Ganze Aufzeichnung", "Tout l'enregistrement"),
    "Copy values": ("Copy values", "値をコピー", "复制数值", "複製數值", "값 복사", "Werte kopieren", "Copier les valeurs"),
    "Copy as picture": ("Copy as picture", "絵としてコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "Copier comme image"),
    "Save": ("Save …", "保存…", "保存…", "儲存…", "저장…", "Speichern …", "Enregistrer …"),
    "copied": ("copied", "コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "copié"),
    "saved: %s": ("saved: %s", "保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "enregistré : %s"),
    "failed: %s": ("not done: %s", "できませんでした: %s", "未完成: %s", "未完成: %s", "완료하지 못했습니다: %s", "nicht ausgeführt: %s", "non effectué : %s"),
    "hint": ("wheel: time   ·   Ctrl + wheel: height   ·   drag: move   ·   click a line: its values", "ホイール: 時間   ·   Ctrl + ホイール: 高さ   ·   ドラッグ: 移動   ·   線を押す: その値",
             "滚轮: 时间   ·   Ctrl + 滚轮: 高度   ·   拖动: 移动   ·   单击曲线: 显示其数值", "滾輪: 時間   ·   Ctrl + 滾輪: 高度   ·   拖曳: 移動   ·   按一下曲線: 顯示其數值",
             "휠: 시간   ·   Ctrl + 휠: 높이   ·   끌기: 이동   ·   선 클릭: 해당 값", "Mausrad: Zeit   ·   Strg + Mausrad: Höhe   ·   Ziehen: verschieben   ·   Linie anklicken: ihre Werte",
             "molette : temps   ·   Ctrl + molette : hauteur   ·   glisser : déplacer   ·   clic sur une courbe : ses valeurs"),
}
WORDS = {key: dict(zip(LANGUAGES, row, strict=True)) for key, row in _ROWS.items()}


def word(key, lang="en", *values):
    """The visible text for *key* with *values* in it; an unknown language gives English."""
    row = WORDS[key]
    text = row.get(lang) or row["en"]
    return text % values if values else text
