# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""All visible words of the lens window in one table: English, Japanese, Simplified and Traditional Chinese, Korean, German, French.

The English text is the key. The translations are UNREVIEWED: they were written together with the program and no native speaker has
checked them. No Qt here; the model needs the words for the pictures that it writes itself.
"""
from __future__ import annotations

import os

LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "fr")
REVIEWED = {"en": True, "ja": False, "zh": False, "tw": False, "ko": False, "de": False, "fr": False}

#: English: ja, zh, tw, ko, de, fr
WORDS = {
    # panels and heads of tables
    "Values": ("数値", "数值", "數值", "값", "Werte", "Valeurs"),
    "Surfaces": ("面", "表面", "表面", "면", "Flächen", "Surfaces"),
    "Spots": ("スポット", "点列图", "點列圖", "스폿", "Spots", "Spots"),
    "Curves": ("収差", "像差", "像差", "수차", "Kurven", "Courbes"),
    "Surface": ("面", "表面", "表面", "면", "Fläche", "Surface"),
    "Radius": ("曲率半径", "半径", "半徑", "곡률반경", "Radius", "Rayon"),
    "Thickness": ("間隔", "厚度", "厚度", "두께", "Dicke", "Épaisseur"),
    "Glass": ("硝材", "玻璃", "玻璃", "유리", "Glas", "Verre"),
    "Free Ø": ("有効径", "通光直径", "通光直徑", "유효경", "Freier Ø", "Ø utile"),
    "Height": ("高さ", "高度", "高度", "높이", "Höhe", "Hauteur"),
    "Angle": ("角度", "角度", "角度", "각도", "Winkel", "Angle"),
    "Incidence": ("入射角", "入射角", "入射角", "입사각", "Einfall", "Incidence"),
    "Refraction": ("屈折角", "折射角", "折射角", "굴절각", "Brechung", "Réfraction"),
    "Paraxial": ("近軸", "近轴", "近軸", "근축", "Paraxial", "Paraxial"),
    "Quantity": ("項目", "项目", "項目", "항목", "Größe", "Grandeur"),
    "Now": ("現在", "当前", "目前", "현재", "Jetzt", "Actuel"),
    "Change": ("変化", "变化", "變化", "변화", "Änderung", "Écart"),
    # quantities
    "Focal length f′": ("焦点距離 f′", "焦距 f′", "焦距 f′", "초점거리 f′", "Brennweite f′", "Focale f′"),
    "Back focus": ("バックフォーカス", "后焦距", "後焦距", "후초점거리", "Schnittweite", "Tirage arrière"),
    "F-number": ("Fナンバー", "F 数", "F 數", "F 수", "Blendenzahl", "Nombre d’ouverture"),
    "Image distance": ("像距離", "像距", "像距", "상거리", "Bildweite", "Distance image"),
    "Magnification": ("倍率", "放大率", "放大率", "배율", "Abbildungsmaßstab", "Grandissement"),
    "Image-side NA": ("像側 NA", "像方 NA", "像方 NA", "상측 NA", "Bildseitige NA", "ON image"),
    "Total length": ("全長", "总长", "總長", "전장", "Baulänge", "Longueur totale"),
    "Spot RMS": ("スポット RMS", "点列 RMS", "點列 RMS", "스폿 RMS", "Spot RMS", "Spot RMS"),
    "Object": ("物体", "物面", "物面", "물체", "Objekt", "Objet"),
    "Image": ("像面", "像面", "像面", "상면", "Bild", "Image"),
    "Stop": ("絞り", "光阑", "光闌", "조리개", "Blende", "Diaphragme"),
    "stop": ("絞り", "光阑", "光闌", "조리개", "Blende", "diaphragme"),
    "from the rays": ("光線から", "由光线得出", "由光線得出", "광선에서", "aus den Strahlen", "selon les rayons"),
    "given": ("指定", "给定", "給定", "지정", "vorgegeben", "donné"),
    "auto": ("自動", "自动", "自動", "자동", "auto", "auto"),
    "Conic constant": ("円錐定数", "圆锥系数", "圓錐係數", "원추상수", "Kegelkonstante", "Constante conique"),
    "Aspheric terms": ("非球面係数", "非球面系数", "非球面係數", "비구면 계수", "Asphärenterme", "Termes asphériques"),
    "Index": ("屈折率", "折射率", "折射率", "굴절률", "Brechzahl", "Indice"),
    "Marginal ray": ("マージナル光線", "边缘光线", "邊緣光線", "주변광선", "Randstrahl", "Rayon marginal"),
    "Chief ray": ("主光線", "主光线", "主光線", "주광선", "Hauptstrahl", "Rayon principal"),
    "Angle before": ("入射前の角度", "入射前角度", "入射前角度", "입사 전 각도", "Winkel davor", "Angle avant"),
    "Angle after": ("射出後の角度", "出射后角度", "出射後角度", "출사 후 각도", "Winkel danach", "Angle après"),
    "Ray": ("光線", "光线", "光線", "광선", "Strahl", "Rayon"),
    "Field": ("画角・物高", "视场", "視場", "시야", "Feld", "Champ"),
    "Wavelength": ("波長", "波长", "波長", "파장", "Wellenlänge", "Longueur d’onde"),
    "Pupil": ("瞳座標", "光瞳", "光瞳", "동공", "Pupille", "Pupille"),
    "Total path": ("全光路の長さ", "总路径", "總路徑", "전체 경로", "Gesamtweg", "Trajet total"),
    "Optical path": ("光路長", "光程", "光程", "광로 길이", "Optischer Weg", "Chemin optique"),
    "Path to the loss": ("失われるまでの長さ", "到损失处的路径", "到損失處的路徑", "손실까지의 경로", "Weg bis zum Verlust", "Trajet jusqu’à la perte"),
    "%s from the wave front at S1": ("%s(S1 を通る波面から)", "%s(自通过 S1 的波前起)", "%s(自通過 S1 的波前起)", "%s(S1을 지나는 파면부터)", "%s ab der Wellenfront an S1", "%s depuis le front d’onde en S1"),
    "Reaches the image": ("像面に届く", "到达像面", "到達像面", "상면에 도달", "Erreicht das Bild", "Atteint l’image"),
    "yes": ("はい", "是", "是", "예", "ja", "oui"),
    "no": ("いいえ", "否", "否", "아니요", "nein", "non"),
    "Reason": ("理由", "原因", "原因", "이유", "Grund", "Cause"),
    "Critical angle": ("臨界角", "临界角", "臨界角", "임계각", "Grenzwinkel", "Angle critique"),
    # reasons
    "outside the free diameter of %s": ("%s の有効径の外", "超出 %s 的通光直径", "超出 %s 的通光直徑", "%s 유효경 밖", "außerhalb des freien Ø von %s", "hors du Ø utile de %s"),
    "misses %s": ("%s に当たらない", "未碰到 %s", "未碰到 %s", "%s에 닿지 않음", "verfehlt %s", "manque %s"),
    "%s lies behind the ray": ("%s が光線の後ろにある", "%s 在光线后方", "%s 在光線後方", "%s가 광선 뒤에 있음", "%s liegt hinter dem Strahl", "%s est derrière le rayon"),
    "total reflection at %s": ("%s で全反射", "在 %s 全反射", "在 %s 全反射", "%s에서 전반사", "Totalreflexion an %s", "réflexion totale sur %s"),
    "does not reach the image plane": ("像面に届かない", "未到达像面", "未到達像面", "상면에 도달하지 않음", "erreicht die Bildebene nicht", "n’atteint pas le plan image"),
    "cannot be aimed at the stop": ("絞りを狙えない", "无法对准光阑", "無法對準光闌", "조리개를 겨냥할 수 없음", "lässt sich nicht auf die Blende richten", "ne peut viser le diaphragme"),
    "outside the pupil given in the file": ("ファイルが指定する瞳の外", "超出文件给定的光瞳", "超出檔案給定的光瞳", "파일이 지정한 동공 밖", "außerhalb der Pupille laut Datei", "hors de la pupille donnée par le fichier"),
    "%s of %s rays are lost": ("%s / %s 本の光線が失われる", "%s / %s 条光线损失", "%s / %s 條光線損失", "광선 %s / %s개 손실", "%s von %s Strahlen gehen verloren", "%s rayons sur %s perdus"),
    "all %s rays reach the image": ("%s 本すべてが像面に届く", "全部 %s 条光线到达像面", "全部 %s 條光線到達像面", "광선 %s개 모두 도달", "alle %s Strahlen erreichen das Bild", "les %s rayons atteignent l’image"),
    # drawing
    "equal scales": ("縦横同じ縮尺", "纵横比例相同", "縱橫比例相同", "가로세로 같은 축척", "gleiche Maßstäbe", "échelles égales"),
    "HEIGHT × %s: scales are NOT equal": ("高さ × %s: 縦横の縮尺が異なる", "高度 × %s: 纵横比例不同", "高度 × %s: 縱橫比例不同", "높이 × %s: 축척이 서로 다름", "HÖHE × %s: Maßstäbe NICHT gleich", "HAUTEUR × %s : échelles NON égales"),
    "object at infinity": ("物体は無限遠", "物在无穷远", "物在無窮遠", "물체 무한원", "Objekt im Unendlichen", "objet à l’infini"),
    "object at %s mm": ("物体距離 %s mm", "物距 %s mm", "物距 %s mm", "물체 거리 %s mm", "Objekt bei %s mm", "objet à %s mm"),
    "rays from the image side": ("像側からの光線", "光线来自像方", "光線來自像方", "상측에서 온 광선", "Strahlen von der Bildseite", "rayons venant du côté image"),
    "virtual image": ("虚像", "虚像", "虛像", "허상", "virtuelles Bild", "image virtuelle"),
    "image at infinity": ("像は無限遠", "像在无穷远", "像在無窮遠", "상 무한원", "Bild im Unendlichen", "image à l’infini"),
    "changed": ("変更あり", "已更改", "已變更", "변경됨", "geändert", "modifié"),
    "start": ("初期値", "初始", "初始", "초기", "Start", "départ"),
    "tangential": ("メリジオナル", "子午", "子午", "자오", "tangential", "tangentiel"),
    "sagittal": ("サジタル", "弧矢", "弧矢", "구결", "sagittal", "sagittal"),
    "no ray arrives": ("届く光線なし", "无光线到达", "無光線到達", "도달 광선 없음", "kein Strahl kommt an", "aucun rayon n’arrive"),
    "surfaces cross at the rim of %s": ("%s の縁で面が交差", "表面在 %s 边缘相交", "表面在 %s 邊緣相交", "%s 가장자리에서 면이 교차", "Flächen schneiden sich am Rand von %s", "les surfaces se croisent au bord de %s"),
    # actions
    "Whole lens": ("全体を表示", "显示全部", "顯示全部", "전체 보기", "Ganzes Objektiv", "Objectif entier"),
    "Zoom in": ("拡大", "放大", "放大", "확대", "Vergrößern", "Agrandir"),
    "Zoom out": ("縮小", "缩小", "縮小", "축소", "Verkleinern", "Réduire"),
    "Undo": ("元に戻す", "撤销", "復原", "실행 취소", "Rückgängig", "Annuler"),
    "Redo": ("やり直す", "重做", "重做", "다시 실행", "Wiederholen", "Rétablir"),
    "Back to the start values": ("初期値に戻す", "恢复初始值", "恢復初始值", "초기값으로", "Zurück zu den Startwerten", "Revenir aux valeurs de départ"),
    "Rays from the other side": ("反対側から光線を入れる", "光线从另一侧入射", "光線從另一側入射", "반대쪽에서 광선", "Strahlen von der anderen Seite", "Rayons de l’autre côté"),
    "Copy as picture": ("画像としてコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "Copier comme image"),
    "Copy values": ("数値をコピー", "复制数值", "複製數值", "값 복사", "Werte kopieren", "Copier les valeurs"),
    "Copy surface table": ("面の表をコピー", "复制表面表格", "複製表面表格", "면 표 복사", "Flächentabelle kopieren", "Copier le tableau des surfaces"),
    "Save…": ("保存…", "保存…", "儲存…", "저장…", "Speichern…", "Enregistrer…"),
    "Stretch the height": ("高さを引き伸ばす", "拉伸高度", "拉伸高度", "높이 늘리기", "Höhe strecken", "Étirer la hauteur"),
    "Colours by wavelength": ("波長で色分け", "按波长着色", "依波長著色", "파장별 색", "Farben nach Wellenlänge", "Couleurs par longueur d’onde"),
    "Show lost rays": ("失われた光線を表示", "显示损失的光线", "顯示損失的光線", "손실 광선 표시", "Verlorene Strahlen zeigen", "Montrer les rayons perdus"),
    "Next panel": ("次のパネル", "下一面板", "下一面板", "다음 패널", "Nächste Tafel", "Panneau suivant"),
    "copied": ("コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "copié"),
    "saved: %s": ("保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "enregistré : %s"),
    "not saved: %s": ("保存できませんでした: %s", "未能保存: %s", "無法儲存: %s", "저장하지 못했습니다: %s", "nicht gespeichert: %s", "non enregistré : %s"),
    "not copied: %s": ("コピーできませんでした: %s", "未能复制: %s", "無法複製: %s", "복사하지 못했습니다: %s", "nicht kopiert: %s", "non copié : %s"),
    "not changed: %s": ("変更できませんでした: %s", "未更改: %s", "未變更: %s", "변경하지 못했습니다: %s", "nicht geändert: %s", "non modifié : %s"),
    "Lens drawing": ("レンズの図", "镜头图", "鏡頭圖", "렌즈 그림", "Linsenzeichnung", "Dessin de l’objectif"),
    "drag: move %s": ("ドラッグ: %s を移動", "拖动: 移动 %s", "拖曳: 移動 %s", "끌기: %s 이동", "ziehen: %s verschieben", "glisser : déplacer %s"),
    "drag: bend %s": ("ドラッグ: %s の曲率を変更", "拖动: 改变 %s 的曲率", "拖曳: 改變 %s 的曲率", "끌기: %s 곡률 변경", "ziehen: %s biegen", "glisser : courber %s"),
    # what went wrong with a typed value
    "%s takes a number such as %s, not %s": ("%s には %s のような数を入力(入力値 %s)", "%s 应为数字,例如 %s,而不是 %s", "%s 應為數字,例如 %s,而不是 %s", "%s에는 %s 같은 숫자를 입력(입력값 %s)", "%s ist eine Zahl wie %s, nicht %s", "%s attend un nombre tel que %s, pas %s"),
    "%s must be between %s and %s, not %s": ("%s は %s から %s まで(入力値 %s)", "%s 应在 %s 与 %s 之间,而不是 %s", "%s 應在 %s 與 %s 之間,而不是 %s", "%s은(는) %s~%s 범위여야 함(입력값 %s)", "%s muss zwischen %s und %s liegen, nicht %s", "%s doit être entre %s et %s, pas %s"),
    "the glass %s is not known; give a name such as N-BK7, an index such as 1.5168, or index and Abbe number such as 1.5168 64.2": (
        "硝材 %s は未登録。N-BK7 のような名前、1.5168 のような屈折率、または 1.5168 64.2 のような屈折率とアッベ数を入力",
        "未知玻璃 %s;请输入名称(如 N-BK7)、折射率(如 1.5168)或折射率与阿贝数(如 1.5168 64.2)",
        "未知玻璃 %s;請輸入名稱(如 N-BK7)、折射率(如 1.5168)或折射率與阿貝數(如 1.5168 64.2)",
        "유리 %s을(를) 알 수 없음. N-BK7 같은 이름, 1.5168 같은 굴절률, 또는 1.5168 64.2 같은 굴절률과 아베수를 입력",
        "das Glas %s ist unbekannt; Name wie N-BK7, Brechzahl wie 1.5168 oder Brechzahl und Abbezahl wie 1.5168 64.2 angeben",
        "verre %s inconnu ; donner un nom tel que N-BK7, un indice tel que 1.5168, ou indice et nombre d’Abbe tels que 1.5168 64.2"),
}


def language(code=None):
    """The language to use: *code*, ``FULLSEYE_LANG``, that of the other windows, or English."""
    asked = code or os.environ.get("FULLSEYE_LANG", "")
    if not asked:
        try:
            from fullseye_view_widget import language as of_the_windows
            asked = of_the_windows()
        except Exception:                                        # noqa: BLE001 - without the viewer: English
            asked = "en"
    parts = str(asked).strip().replace("-", "_").lower().split("_")
    base = parts[0]
    if base == "zh" and set(parts[1:]) & {"tw", "hk", "mo", "hant"}:
        base = "tw"
    return base if base in LANGUAGES else "en"


#: The names of actions that stand in the menu and in the list of a window: these are in Hindi too, as in the other windows.
HINDI = {"Undo": "पूर्ववत करें", "Redo": "फिर से करें", "Back to the start values": "शुरुआती मानों पर लौटें"}


def tr(text, code="en"):
    """*text* in the language *code*; the English text itself when there is no translation."""
    if code == "en" and text in HINDI:
        try:
            from fullseye_view_widget import language as of_the_windows
            return HINDI[text] if of_the_windows() == "hi" and not os.environ.get("FULLSEYE_LANG", "").lower().startswith("en") else text
        except Exception:                                        # noqa: BLE001 - without the viewer: English
            return text
    if code == "en" or text not in WORDS:
        return text
    return WORDS[text][LANGUAGES.index(code) - 1]
