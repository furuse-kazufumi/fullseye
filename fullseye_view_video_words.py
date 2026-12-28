# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Every word that the video window shows, in seven languages.

TRANSLATIONS ARE UNREVIEWED: ja, zh, tw, ko, de and fr were written together with the program and no native speaker has read them yet
(``REVIEWED``). English is the key. The messages of errors from files and operators are English in every language, as in the rest of Fullseye.
"""
from __future__ import annotations

import os

LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "fr")           # English, Japanese, Simplified and Traditional Chinese, Korean, German, French
REVIEWED = {"en": True, "ja": False, "zh": False, "tw": False, "ko": False, "de": False, "fr": False}

#: English: (ja, zh, tw, ko, de, fr)
WORDS = {
    "Play": ("再生", "播放", "播放", "재생", "Abspielen", "Lire"),
    "Pause": ("一時停止", "暂停", "暫停", "일시정지", "Anhalten", "Pause"),
    "Previous frame": ("前のコマ", "上一帧", "上一影格", "이전 프레임", "Voriges Bild", "Image précédente"),
    "Next frame": ("次のコマ", "下一帧", "下一影格", "다음 프레임", "Nächstes Bild", "Image suivante"),
    "Repeat": ("繰り返す", "循环播放", "重複播放", "반복", "Wiederholen", "Répéter"),
    "Loop starts here": ("ここから繰り返す", "循环从此处开始", "循環從此處開始", "여기서 반복 시작", "Schleife beginnt hier", "La boucle commence ici"),
    "Loop ends here": ("ここまで繰り返す", "循环到此处结束", "循環到此處結束", "여기서 반복 끝", "Schleife endet hier", "La boucle finit ici"),
    "Show all frames in the time line": ("時間の軸に全コマを表示", "时间轴显示全部帧", "時間軸顯示全部影格", "시간축에 모든 프레임 표시", "Alle Bilder in der Zeitachse zeigen", "Montrer toutes les images sur l'axe du temps"),
    "Remove the loop": ("繰り返しを解除", "取消循环", "取消循環", "반복 해제", "Schleife entfernen", "Supprimer la boucle"),
    "Mark this frame": ("このコマに印", "标记此帧", "標記此影格", "이 프레임 표시", "Bild markieren", "Marquer cette image"),
    "Remove the mark": ("印を消す", "删除标记", "刪除標記", "표시 지우기", "Marke entfernen", "Supprimer la marque"),
    "Next mark": ("次の印", "下一个标记", "下一個標記", "다음 표시", "Nächste Marke", "Marque suivante"),
    "Previous mark": ("前の印", "上一个标记", "上一個標記", "이전 표시", "Vorige Marke", "Marque précédente"),
    "Speed": ("速さ", "速度", "速度", "속도", "Tempo", "Vitesse"),
    "Curve": ("曲線", "曲线", "曲線", "곡선", "Kurve", "Courbe"),
    "No curve": ("曲線なし", "无曲线", "無曲線", "곡선 없음", "Keine Kurve", "Aucune courbe"),
    "mean grey": ("平均輝度", "平均灰度", "平均灰階", "평균 밝기", "mittlerer Grauwert", "gris moyen"),
    "mean grey of the result": ("結果の平均輝度", "结果的平均灰度", "結果的平均灰階", "결과의 평균 밝기", "mittlerer Grauwert des Ergebnisses", "gris moyen du résultat"),
    "number of objects": ("物体の数", "对象数量", "物件數量", "물체 수", "Anzahl der Objekte", "nombre d'objets"),
    "difference from the previous frame": ("前のコマとの差", "与上一帧的差异", "與上一影格的差異", "이전 프레임과의 차이", "Unterschied zum vorigen Bild",
                                           "différence avec l'image précédente"),
    "number that the processing returns": ("処理が返す数値", "处理返回的数值", "處理傳回的數值", "처리 결과 수치", "Zahl aus der Verarbeitung", "nombre renvoyé par le traitement"),
    "Compute the whole curve": ("曲線を全コマで計算", "计算完整曲线", "計算完整曲線", "전체 곡선 계산", "Ganze Kurve berechnen", "Calculer toute la courbe"),
    "View": ("表示", "视图", "檢視", "보기", "Ansicht", "Affichage"),
    "Side by side": ("左右に並べる", "并排显示", "並排顯示", "나란히", "Nebeneinander", "Côte à côte"),
    "Original": ("元の画像", "原图", "原圖", "원본", "Original", "Original"),
    "Result": ("結果", "结果", "結果", "결과", "Ergebnis", "Résultat"),
    "Faster processing while playing": ("再生中は縮小して処理", "播放时缩小处理", "播放時縮小處理", "재생 중 축소 처리", "Beim Abspielen verkleinert rechnen",
                                        "Traitement réduit pendant la lecture"),
    "computing": ("計算中", "计算中", "計算中", "계산 중", "wird berechnet", "calcul en cours"),
    "preview of frame %s": ("コマ %s のプレビュー", "第 %s 帧预览", "第 %s 影格預覽", "프레임 %s 미리보기", "Vorschau von Bild %s", "aperçu de l'image %s"),
    "processed at 1/%s size": ("1/%s に縮小して処理", "以 1/%s 尺寸处理", "以 1/%s 尺寸處理", "1/%s 크기로 처리", "in 1/%s Größe berechnet", "traité à la taille 1/%s"),
    "frame %s of %s": ("コマ %s / %s", "第 %s 帧 / %s", "第 %s 影格 / %s", "프레임 %s / %s", "Bild %s von %s", "image %s sur %s"),
    "frame %s": ("コマ %s", "第 %s 帧", "第 %s 影格", "프레임 %s", "Bild %s", "image %s"),
    "%s dropped": ("%s コマ省略", "丢弃 %s 帧", "略過 %s 影格", "%s개 생략", "%s ausgelassen", "%s omises"),
    "%s per second": ("毎秒 %s コマ", "每秒 %s 帧", "每秒 %s 影格", "초당 %s", "%s pro Sekunde", "%s par seconde"),
    "variable frame rate": ("可変フレームレート", "可变帧率", "可變影格率", "가변 프레임 속도", "variable Bildrate", "fréquence d'images variable"),
    "%s is black, %s is white": ("%s が黒、%s が白", "%s 为黑, %s 为白", "%s 為黑, %s 為白", "%s = 검정, %s = 흰색", "%s ist schwarz, %s ist weiß", "%s est noir, %s est blanc"),
    "curve %s": ("曲線 %s", "曲线 %s", "曲線 %s", "곡선 %s", "Kurve %s", "courbe %s"),
    "Fit to window": ("窓に合わせる", "适合窗口", "符合視窗", "창에 맞추기", "An Fenster anpassen", "Ajuster à la fenêtre"),
    "Actual size (1:1)": ("実寸 (1:1)", "实际大小 (1:1)", "實際大小 (1:1)", "실제 크기 (1:1)", "Originalgröße (1:1)", "Taille réelle (1:1)"),
    "Zoom in": ("拡大", "放大", "放大", "확대", "Vergrößern", "Agrandir"),
    "Zoom out": ("縮小", "缩小", "縮小", "축소", "Verkleinern", "Réduire"),
    "Copy as picture": ("画像としてコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "Copier comme image"),
    "Copy as seen in the window": ("見えているとおりにコピー", "按窗口所见复制", "按視窗所見複製", "창에 보이는 그대로 복사", "Wie im Fenster zu sehen kopieren", "Copier tel que visible"),
    "Copy position and value": ("位置と値をコピー", "复制位置和数值", "複製位置與數值", "위치와 값 복사", "Position und Wert kopieren", "Copier la position et la valeur"),
    "Copy the curve as a table": ("曲線を表としてコピー", "将曲线复制为表格", "將曲線複製為表格", "곡선을 표로 복사", "Kurve als Tabelle kopieren", "Copier la courbe en tableau"),
    "Save this frame…": ("このコマを保存…", "保存此帧…", "儲存此影格…", "이 프레임 저장…", "Dieses Bild speichern…", "Enregistrer cette image…"),
    "Save the sequence or loop…": ("全体または繰り返し範囲を保存…", "保存序列或循环段…", "儲存序列或循環段…", "전체 또는 반복 구간 저장…", "Sequenz oder Schleife speichern…",
                                   "Enregistrer la séquence ou la boucle…"),
    "copied": ("コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "copié"),
    "not copied: %s": ("コピーできませんでした: %s", "未能复制: %s", "無法複製: %s", "복사하지 못했습니다: %s", "nicht kopiert: %s", "non copié : %s"),
    "saved: %s": ("保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "enregistré : %s"),
    "not saved: %s": ("保存できませんでした: %s", "未能保存: %s", "無法儲存: %s", "저장하지 못했습니다: %s", "nicht gespeichert: %s", "non enregistré : %s"),
    "saving %s": ("保存中 %s", "正在保存 %s", "正在儲存 %s", "저장 중 %s", "speichert %s", "enregistrement %s"),
    "The window is empty": ("表示するものがありません", "窗口为空", "視窗是空的", "표시할 내용이 없습니다", "Das Fenster ist leer", "La fenêtre est vide"),
    "The sequence cannot be shown": ("この動画は表示できません", "无法显示此序列", "無法顯示此序列", "이 영상을 표시할 수 없습니다", "Die Sequenz kann nicht gezeigt werden",
                                     "La séquence ne peut pas être affichée"),
    "This frame cannot be computed": ("このコマは計算できません", "无法计算此帧", "無法計算此影格", "이 프레임을 계산할 수 없습니다", "Dieses Bild kann nicht berechnet werden",
                                      "Cette image ne peut pas être calculée"),
    "Position in time": ("時間の位置", "时间位置", "時間位置", "시간 위치", "Position in der Zeit", "Position dans le temps"),
    "Pictures": ("画像", "图像", "影像", "영상", "Bilder", "Images"),
}

_language = None


def language(code=None):
    """The language of the window: asked for, ``FULLSEYE_LANG``, that of the other windows, or that of the system."""
    global _language
    if code is not None:
        _language = code if code in LANGUAGES else "en"
    if _language is None:
        asked = os.environ.get("FULLSEYE_LANG", "").strip().lower().replace("-", "_")
        if not asked.startswith("fr"):                           # the other windows do not know French
            try:
                from fullseye_view_widget import language as of_windows
                asked = asked or of_windows()
            except Exception:                                    # noqa: BLE001 - no other windows: the system decides
                pass
        if not asked or asked == "en" and "FULLSEYE_LANG" not in os.environ:
            try:
                from PySide6.QtCore import QLocale
                asked = QLocale.system().name().lower()
            except ImportError:
                asked = "en"
        parts = asked.split("_")
        base = parts[0]
        if base == "zh":
            base = "tw" if set(parts[1:]) & {"tw", "hk", "mo", "hant"} else "zh"
        _language = base if base in LANGUAGES else "en"
    return _language


def tr(text, *values):
    """A word in the current language; ``%s`` are filled with *values*."""
    code = language()
    if code != "en" and text in WORDS:
        text = WORDS[text][LANGUAGES.index(code) - 1]
    return text % values if values else text
