# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The words of the small windows over a picture (``fullseye_view_insets_model``): English, then ja, zh, tw, ko, de, hi."""

WORDS = {
    "x%d (%d screen pixels for one of the picture)": (
        "×%d(元の 1 画素 = 画面 %d 画素)", "×%d(原图 1 像素 = 屏幕 %d 像素)", "×%d(原圖 1 像素 = 螢幕 %d 像素)", "×%d (원본 1화소 = 화면 %d화소)",
        "×%d (1 Bildpixel = %d Bildschirmpixel)", "×%d (चित्र का 1 पिक्सेल = स्क्रीन के %d)"),
    "x1 (one screen pixel for one of the picture)": (
        "×1(元の 1 画素 = 画面 1 画素)", "×1(原图 1 像素 = 屏幕 1 像素)", "×1(原圖 1 像素 = 螢幕 1 像素)", "×1 (원본 1화소 = 화면 1화소)",
        "×1 (1 Bildpixel = 1 Bildschirmpixel)", "×1 (चित्र का 1 पिक्सेल = स्क्रीन का 1)"),
    "reduced: mean of %d x %d pixels": (
        "縮小: %d × %d 画素の平均", "缩小: %d × %d 像素的平均", "縮小: %d × %d 像素的平均", "축소: %d × %d 화소의 평균", "verkleinert: Mittel aus %d × %d Pixeln",
        "छोटा किया: %d × %d पिक्सेल का औसत"),
    "from %s": ("出どころ: %s", "来源: %s", "來源: %s", "출처: %s", "aus %s", "स्रोत: %s"),
    "%d more": ("ほか %d 件", "另有 %d 项", "另有 %d 項", "외 %d건", "%d weitere", "%d और"),
    "more places": ("ほかの場所", "其他位置", "其他位置", "다른 위치", "weitere Stellen", "अन्य स्थान"),
    "Small window %d": ("小窓 %d", "小窗口 %d", "小視窗 %d", "작은 창 %d", "Kleines Fenster %d", "छोटी विंडो %d"),
    "Open in a window of its own": ("別の窓で開く", "在单独的窗口中打开", "在獨立視窗中開啟", "별도 창에서 열기", "In eigenem Fenster öffnen", "अलग विंडो में खोलें"),
    "Bring its window to the front": ("別の窓を前に出す", "将其窗口置于前面", "將其視窗移到前面", "별도 창을 앞으로", "Eigenes Fenster nach vorn", "उसकी विंडो आगे लाएँ"),
    "Fold": ("たたむ", "折叠", "摺疊", "접기", "Einklappen", "समेटें"),
    "Unfold": ("ひらく", "展开", "展開", "펼치기", "Ausklappen", "खोलें"),
    "Remove (Ctrl+Z brings it back)": ("消す(Ctrl+Z で戻る)", "移除(Ctrl+Z 可恢复)", "移除(Ctrl+Z 可復原)", "지우기(Ctrl+Z로 되돌림)", "Entfernen (Strg+Z holt es zurück)",
                                       "हटाएँ (Ctrl+Z से वापस)"),
    "Undo the last change of the small windows": ("小窓の直前の変更を取り消す", "撤销小窗口的上一次更改", "復原小視窗的上一次變更", "작은 창의 마지막 변경 취소",
                                                  "Letzte Änderung der kleinen Fenster rückgängig", "छोटी विंडो का पिछला बदलाव वापस लें"),
    "Arrange the small windows": ("小窓を並べ直す", "重新排列小窗口", "重新排列小視窗", "작은 창 다시 배치", "Kleine Fenster neu anordnen", "छोटी विंडो फिर से जमाएँ"),
    "the original picture is closed": ("元の画像は閉じた", "原图像已关闭", "原影像已關閉", "원본 이미지는 닫힘", "das Ursprungsbild ist geschlossen", "मूल छवि बंद है"),
    "the small window was removed": ("小窓は消した", "小窗口已移除", "小視窗已移除", "작은 창은 지워짐", "das kleine Fenster wurde entfernt", "छोटी विंडो हटा दी गई"),
    "OK": ("合格", "合格", "合格", "합격", "in Ordnung", "ठीक"),
    "not OK": ("不合格", "不合格", "不合格", "불합격", "nicht in Ordnung", "ठीक नहीं"),
    "warning": ("注意", "注意", "注意", "주의", "Warnung", "चेतावनी"),
}


def tr(text):
    from fullseye_view_widget import language
    code = language()
    return text if code == "en" or text not in WORDS else WORDS[text][("ja", "zh", "tw", "ko", "de", "hi").index(code)]
