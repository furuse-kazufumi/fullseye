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
    "low": ("Low level", "低い段", "低电平", "低位準", "낮은 레벨", "Unterer Pegel", "Niveau bas"),
    "high": ("High level", "高い段", "高电平", "高位準", "높은 레벨", "Oberer Pegel", "Niveau haut"),
    "level %s": ("Level %s", "レベル %s", "电平 %s", "位準 %s", "레벨 %s", "Pegel %s", "Niveau %s"),
    "%s more levels": ("%s more levels", "ほか %s 段", "另有 %s 个电平", "另有 %s 個位準", "그 외 레벨 %s개", "%s weitere Pegel", "%s autres niveaux"),
    "measuring": ("Measuring …", "測っています…", "正在测量…", "正在量測…", "측정 중…", "Messung läuft …", "Mesure en cours …"),
    "trigger": ("Trigger", "トリガ", "触发", "觸發", "트리거", "Trigger", "Déclenchement"),
    "off": ("off", "なし", "关", "關", "끔", "aus", "désactivé"),
    "none found": ("no crossing at this height", "この高さを横切る所がありません", "没有越过此高度的位置", "沒有越過此高度的位置", "이 높이를 지나는 곳이 없습니다",
                   "keine Kreuzung in dieser Höhe", "aucun passage à cette hauteur"),
    "%s of %s laid over": ("%s of %s laid over each other", "重ね %s / %s 回", "叠加 %s / %s 次", "疊加 %s / %s 次", "겹침 %s / %s회", "%s von %s überlagert",
                           "%s sur %s superposés"),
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
