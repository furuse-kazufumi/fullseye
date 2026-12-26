# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Every visible word of the feature window, in one table: English, Japanese, Simplified and Traditional Chinese, Korean, German, French.

TRANSLATIONS ARE UNREVIEWED (``REVIEWED``): they were written together with the program and no native speaker has read them.
The answers for an AI model (``FeatureModel.sentence``, the reasons in ``ValueError``) stay English, as in the rest of the viewer.
"""
from __future__ import annotations

import os

LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "fr")
REVIEWED = {"en": True, "ja": False, "zh": False, "tw": False, "ko": False, "de": False, "fr": False}

WORDS = {
    # columns: short, they stand in the head of a narrow column
    "number": ("No.", "番号", "编号", "編號", "번호", "Nr.", "N°"),
    "verdict": ("Result", "判定", "判定", "判定", "판정", "Urteil", "Verdict"),
    "area": ("Area", "面積", "面积", "面積", "면적", "Fläche", "Aire"),
    "length": ("Length", "長さ", "长度", "長度", "길이", "Länge", "Longueur"),
    "width": ("Width", "幅", "宽度", "寬度", "너비", "Breite", "Largeur"),
    "orientation": ("Orientation", "向き", "方向", "方向", "방향", "Ausrichtung", "Orientation"),
    "perimeter": ("Perimeter", "周囲長", "周长", "周長", "둘레", "Umfang", "Périmètre"),
    "circularity": ("Circularity", "円形度", "圆度", "圓形度", "원형도", "Rundheit", "Circularité"),
    "compactness": ("Compactness", "緻密度", "紧凑度", "緊密度", "조밀도", "Kompaktheit", "Compacité"),
    "convexity": ("Convexity", "凸度", "凸度", "凸度", "볼록도", "Konvexität", "Convexité"),
    "solidity": ("Solidity", "充実度", "实心度", "實心度", "충실도", "Solidität", "Solidité"),
    "holes": ("Holes", "穴の数", "孔数", "孔數", "구멍 수", "Löcher", "Trous"),
    "euler": ("Euler no.", "オイラー数", "欧拉数", "歐拉數", "오일러 수", "Euler-Zahl", "N° d'Euler"),
    "feret_max": ("Feret max", "最大フェレ径", "最大Feret径", "最大Feret徑", "최대 페렛", "Feret max.", "Feret max."),
    "feret_min": ("Feret min", "最小フェレ径", "最小Feret径", "最小Feret徑", "최소 페렛", "Feret min.", "Feret min."),
    "major": ("Major axis", "長軸", "长轴", "長軸", "장축", "Hauptachse", "Grand axe"),
    "minor": ("Minor axis", "短軸", "短轴", "短軸", "단축", "Nebenachse", "Petit axe"),
    "eccentricity": ("Eccentricity", "離心率", "离心率", "離心率", "이심률", "Exzentrizität", "Excentricité"),
    "extent": ("Extent", "矩形充填率", "矩形填充率", "矩形填充率", "사각 충전율", "Füllgrad", "Remplissage"),
    "equiv_diameter": ("Equiv. diam.", "円相当径", "等效直径", "等效直徑", "등가 직경", "Äquiv.-Durchm.", "Diam. équiv."),
    "x": ("Centre x", "中心 x", "中心 x", "中心 x", "중심 x", "Mitte x", "Centre x"),
    "y": ("Centre y", "中心 y", "中心 y", "中心 y", "중심 y", "Mitte y", "Centre y"),
    "box_x": ("Box x", "外接枠 x", "外接框 x", "外接框 x", "상자 x", "Rahmen x", "Boîte x"),
    "box_y": ("Box y", "外接枠 y", "外接框 y", "外接框 y", "상자 y", "Rahmen y", "Boîte y"),
    "box_w": ("Box width", "外接枠 幅", "外接框宽", "外接框寬", "상자 너비", "Rahmenbreite", "Larg. boîte"),
    "box_h": ("Box height", "外接枠 高さ", "外接框高", "外接框高", "상자 높이", "Rahmenhöhe", "Haut. boîte"),
    "rect_x": ("Rot. box x", "回転枠 x", "旋转框 x", "旋轉框 x", "회전 상자 x", "Drehrahmen x", "Boîte inclinée x"),
    "rect_y": ("Rot. box y", "回転枠 y", "旋转框 y", "旋轉框 y", "회전 상자 y", "Drehrahmen y", "Boîte inclinée y"),
    "rect_angle": ("Rot. box angle", "回転枠 角度", "旋转框角度", "旋轉框角度", "회전 상자 각도", "Drehrahmenwinkel", "Angle boîte"),
    "border": ("At border", "縁に接触", "接触边界", "接觸邊界", "경계 접촉", "Am Rand", "Au bord"),
    "mean": ("Mean grey", "平均濃度", "平均灰度", "平均灰階", "평균 밝기", "Mittl. Grau", "Gris moyen"),
    "min": ("Min. grey", "最小濃度", "最小灰度", "最小灰階", "최소 밝기", "Min. Grau", "Gris min."),
    "max": ("Max. grey", "最大濃度", "最大灰度", "最大灰階", "최대 밝기", "Max. Grau", "Gris max."),
    "deviation": ("Grey dev.", "濃度偏差", "灰度偏差", "灰階偏差", "밝기 편차", "Grau-Abw.", "Écart gris"),
    "contrast": ("Contrast", "コントラスト", "对比度", "對比度", "대비", "Kontrast", "Contraste"),
    "red": ("Mean red", "平均 赤", "平均红", "平均紅", "평균 빨강", "Mittl. Rot", "Rouge moyen"),
    "green": ("Mean green", "平均 緑", "平均绿", "平均綠", "평균 초록", "Mittl. Grün", "Vert moyen"),
    "blue": ("Mean blue", "平均 青", "平均蓝", "平均藍", "평균 파랑", "Mittl. Blau", "Bleu moyen"),
    "mu_xx": ("Moment xx", "モーメント xx", "矩 xx", "矩 xx", "모멘트 xx", "Moment xx", "Moment xx"),
    "mu_xy": ("Moment xy", "モーメント xy", "矩 xy", "矩 xy", "모멘트 xy", "Moment xy", "Moment xy"),
    "mu_yy": ("Moment yy", "モーメント yy", "矩 yy", "矩 yy", "모멘트 yy", "Moment yy", "Moment yy"),
    "hu1": ("Hu 1", "Hu 1", "Hu 1", "Hu 1", "Hu 1", "Hu 1", "Hu 1"),
    "hu2": ("Hu 2", "Hu 2", "Hu 2", "Hu 2", "Hu 2", "Hu 2", "Hu 2"),
    "grey": ("grey", "濃度", "灰度", "灰階", "밝기", "Grau", "gris"),
    # foot and counts
    "foot_mean": ("Mean", "平均", "平均", "平均", "평균", "Mittel", "Moyenne"),
    "foot_deviation": ("Deviation", "偏差", "偏差", "偏差", "편차", "Abw.", "Écart"),
    "foot_min": ("Min.", "最小", "最小", "最小", "최소", "Min.", "Min."),
    "foot_max": ("Max.", "最大", "最大", "最大", "최대", "Max.", "Max."),
    "%s of %s": ("%s of %s", "%s / %s", "%s / %s", "%s / %s", "%s / %s", "%s von %s", "%s sur %s"),
    "pass": ("pass", "合格", "合格", "合格", "합격", "gut", "bon"),
    "fail": ("fail", "不合格", "不合格", "不合格", "불합격", "Ausschuss", "rejet"),
    "%s pass, %s fail": ("%s pass, %s fail", "合格 %s、不合格 %s", "合格 %s，不合格 %s", "合格 %s，不合格 %s", "합격 %s, 불합격 %s", "%s gut, %s Ausschuss",
                         "%s bons, %s rejetés"),
    "Move the picture": ("Move the picture", "移動", "移动图像", "移動影像", "이미지 이동", "Bild verschieben", "Déplacer l'image"),
    "Select regions by a click": ("Select regions by a click", "クリックで領域を選ぶ", "点击选择区域", "點擊選取區域", "클릭으로 영역 선택", "Regionen per Klick wählen",
                                  "Sélectionner par un clic"),
    "Select regions with a rectangle": ("Select regions with a rectangle", "矩形で領域を選ぶ", "用矩形选择区域", "用矩形選取區域", "사각형으로 영역 선택",
                                        "Regionen mit einem Rechteck wählen", "Sélectionner par un rectangle"),
    "Rectangle: whole regions only": ("Rectangle: whole regions only", "矩形: 全部が入る領域だけ", "矩形: 仅完全在内的区域", "矩形: 僅完全在內的區域",
                                      "사각형: 완전히 들어온 영역만", "Rechteck: nur ganze Regionen", "Rectangle : régions entières seulement"),
    "Rectangle: also regions that it touches": ("Rectangle: also regions that it touches", "矩形: 少しでも掛かる領域も", "矩形: 包括接触到的区域",
                                                "矩形: 包括接觸到的區域", "사각형: 걸친 영역도", "Rechteck: auch berührte Regionen", "Rectangle : aussi les régions touchées"),
    "Whole": ("Fully inside", "全体が入る", "完全在内", "完全在內", "완전히 안쪽", "Ganz innen", "Entièrement"),
    "Touching": ("Touching", "掛かる", "接触即可", "接觸即可", "걸치면 됨", "Berührt", "Touchées"),
    "Remove the selection": ("Remove the selection", "選択を解除", "取消选择", "取消選取", "선택 해제", "Auswahl aufheben", "Annuler la sélection"),
    "Drag moves the picture; a click selects": ("Drag moves the picture; a click selects", "ドラッグで画像が動く。クリックで選ぶ", "拖动移动图像; 点击选择",
                                                "拖曳移動影像; 點擊選取", "드래그로 이동, 클릭으로 선택", "Ziehen verschiebt das Bild; ein Klick wählt",
                                                "Glisser déplace l'image ; un clic sélectionne"),
    "Click again for the next region below; Ctrl adds": (
        "Click again for the next region below; Ctrl adds", "重なりは同じ所をもう一度クリック。Ctrl で追加", "重叠时再次点击同一处; Ctrl 添加", "重疊時再次點擊同一處; Ctrl 加入",
        "겹친 곳은 다시 클릭, Ctrl로 추가", "Nochmals klicken: nächste Region darunter; Strg fügt hinzu", "Recliquer : région suivante dessous ; Ctrl ajoute"),
    "Drag a rectangle; Ctrl adds; Esc goes back": (
        "Drag a rectangle; Ctrl adds; Esc goes back", "ドラッグで矩形。Ctrl で追加、Esc で移動へ戻る", "拖出矩形; Ctrl 添加, Esc 返回", "拖出矩形; Ctrl 加入, Esc 返回",
        "드래그로 사각형, Ctrl 추가, Esc 돌아가기", "Rechteck ziehen; Strg fügt hinzu; Esc zurück", "Tracer un rectangle ; Ctrl ajoute ; Échap revient"),
    "Changes what a rectangle takes": ("Changes what a rectangle takes", "矩形で選ぶ条件を切り替える", "切换矩形的选择条件", "切換矩形的選取條件", "사각형 선택 조건 전환",
                                       "Ändert, was ein Rechteck nimmt", "Change ce que prend un rectangle"),
    "No region is selected": ("No region is selected", "どの領域も選ばない状態にする", "不选择任何区域", "不選取任何區域", "아무 영역도 선택하지 않음", "Keine Region ist gewählt",
                              "Aucune région sélectionnée"),
    "Zoom in": ("Zoom in", "拡大", "放大", "放大", "확대", "Vergrößern", "Agrandir"),
    "Zoom out": ("Zoom out", "縮小", "缩小", "縮小", "축소", "Verkleinern", "Réduire"),
    "sorted by {name}, which is hidden": (
        "sorted by {name}, which is hidden", "隠れている列 {name} で並べ替え中", "按隐藏的列 {name} 排序", "依隱藏的欄 {name} 排序", "숨긴 열 {name} 기준 정렬",
        "sortiert nach {name} (ausgeblendet)", "trié par {name} (masquée)"),
    "Selected rows first": ("Selected rows first", "選んだ行を上に集める", "选中的行排在最前", "選取的列排在最前", "선택한 행을 위로", "Ausgewählte Zeilen zuerst", "Lignes sélectionnées d'abord"),
    "Only selected regions": ("Only selected regions", "選んだ領域だけを表示", "只显示选中的区域", "只顯示選取的區域", "선택한 영역만 표시", "Nur ausgewählte Regionen",
                              "Seulement les régions sélectionnées"),
    "Region {number} ({place} of {all} here)": (
        "Region {number} ({place} of {all} here)", "領域 {number}({all} つ中 {place} つ目)", "区域 {number}(此处 {all} 个中的第 {place} 个)",
        "區域 {number}(此處 {all} 個中的第 {place} 個)", "영역 {number}({all}개 중 {place}번째)", "Region {number} ({place} von {all} hier)",
        "Région {number} ({place} sur {all} ici)"),
    "%s selected": ("%s selected", "%s 個を選択", "已选 %s 个", "已選 %s 個", "%s개 선택", "%s gewählt", "%s sélectionnées"),
    "region": ("Region", "領域", "区域", "區域", "영역", "Region", "Région"),
    "no regions": ("There are no regions in this picture", "この画像に領域はありません", "此图像中没有区域", "此影像中沒有區域", "이 이미지에는 영역이 없습니다",
                   "In diesem Bild gibt es keine Regionen", "Il n'y a aucune région dans cette image"),
    "nothing passes": ("No region meets the condition", "条件に合う領域はありません", "没有符合条件的区域", "沒有符合條件的區域", "조건에 맞는 영역이 없습니다",
                       "Keine Region erfüllt die Bedingung", "Aucune région ne remplit la condition"),
    # actions
    "Fit to window": ("Fit to window", "窓に合わせる", "适合窗口", "符合視窗", "창에 맞추기", "An Fenster anpassen", "Ajuster à la fenêtre"),
    "Actual size (1:1)": ("Actual size (1:1)", "実寸 (1:1)", "实际大小 (1:1)", "實際大小 (1:1)", "실제 크기 (1:1)", "Originalgröße (1:1)", "Taille réelle (1:1)"),
    "Choose features": ("Choose features", "項目を選ぶ", "选择特征", "選擇特徵", "항목 선택", "Merkmale wählen", "Choisir les mesures"),
    "Search a feature": ("Search a feature", "項目をさがす", "搜索特征", "搜尋特徵", "항목 찾기", "Merkmal suchen", "Chercher une mesure"),
    "Order: drag": ("Order: drag", "並び順(ドラッグ)", "顺序(拖动)", "順序(拖曳)", "순서(끌기)", "Reihenfolge: ziehen", "Ordre : glisser"),
    "Name of a set": ("Name of a set", "組の名前", "组合名称", "組合名稱", "묶음 이름", "Name einer Auswahl", "Nom d'un jeu"),
    "Save the set": ("Save the set", "組を保存", "保存组合", "儲存組合", "묶음 저장", "Auswahl speichern", "Enregistrer le jeu"),
    "Delete the set": ("Delete the set", "組を消す", "删除组合", "刪除組合", "묶음 삭제", "Auswahl löschen", "Supprimer le jeu"),
    "Initial form": ("Initial form", "初めの形に戻す", "恢复初始", "回復初始", "처음 상태로", "Anfangszustand", "État initial"),
    "a set needs a name of its own": ("a set needs a name of its own", "組には、項目の名前と違う名前が要ります", "组合需要自己的名称", "組合需要自己的名稱", "묶음에는 고유한 이름이 필요합니다",
                                      "eine Auswahl braucht einen eigenen Namen", "un jeu a besoin d'un nom à lui"),
    "Copy as CSV, all features": ("Copy as CSV, all features", "CSV でコピー(全部の項目)", "复制为 CSV(全部特征)", "複製為 CSV(全部特徵)", "CSV로 복사(모든 항목)", "Als CSV kopieren, alle Merkmale",
                                  "Copier en CSV, toutes les mesures"),
    "Columns": ("Columns", "列", "列", "欄", "열", "Spalten", "Colonnes"),
    "overview": ("Overview", "概要", "概览", "概覽", "개요", "Übersicht", "Aperçu"),
    "shape": ("Shape", "形", "形状", "形狀", "모양", "Form", "Forme"),
    "position": ("Position", "位置", "位置", "位置", "위치", "Lage", "Position"),
    "greys": ("Grey values", "濃度", "灰度", "灰階", "밝기", "Grauwerte", "Niveaux de gris"),
    "moments": ("Moments", "モーメント", "矩", "矩", "모멘트", "Momente", "Moments"),
    "all": ("All", "すべて", "全部", "全部", "전체", "Alle", "Toutes"),
    "Only regions that meet the condition": ("Only regions that meet the condition", "条件に合う領域だけを表示", "只显示符合条件的区域", "只顯示符合條件的區域",
                                             "조건에 맞는 영역만 표시", "Nur Regionen, die die Bedingung erfüllen", "Seulement les régions conformes"),
    "{n} without {name}": ("{n} without {name}", "{name}の値がない領域 {n} 個", "{n} 个没有{name}", "{n} 個沒有{name}", "{name} 값 없음 {n}개", "{n} ohne {name}", "{n} sans {name}"),
    "Regions in the picture": ("Regions in the picture", "画像の領域", "图像中的区域", "影像中的區域", "이미지의 영역", "Regionen im Bild", "Régions dans l'image"),
    "numbers auto": ("Auto", "自動", "自动", "自動", "자동", "Auto", "Auto"),
    "numbers on": ("All", "出す", "全部", "全部", "모두", "Alle", "Tous"),
    "numbers off": ("Off", "出さない", "关", "關", "끔", "Aus", "Aucun"),
    "regions outline": ("Outline", "縁", "轮廓", "輪廓", "윤곽선", "Umriss", "Contour"),
    "regions fill": ("Fill", "塗り", "填充", "填滿", "채움", "Füllung", "Rempli"),
    "regions off": ("Off", "出さない", "关", "關", "끔", "Aus", "Aucune"),
    "numbers: {drawn} of {all}": ("numbers: {drawn} of {all} shown", "番号 {all} 個中 {drawn} 個を表示", "显示编号 {drawn}/{all}", "顯示編號 {drawn}/{all}", "번호 {all}개 중 {drawn}개 표시",
                                  "Nummern: {drawn} von {all}", "numéros : {drawn} sur {all}"),
    "Numbers in the picture": ("Numbers in the picture", "画像に番号を表示", "在图像中显示编号", "在影像中顯示編號", "이미지에 번호 표시", "Nummern im Bild",
                               "Numéros dans l'image"),
    "Table below the picture": ("Table below the picture", "表を画像の下に置く", "表格放在图像下方", "表格放在影像下方", "표를 이미지 아래에", "Tabelle unter dem Bild",
                                "Tableau sous l'image"),
    "Copy rows": ("Copy rows", "行をコピー", "复制行", "複製列", "행 복사", "Zeilen kopieren", "Copier les lignes"),
    "Copy as picture": ("Copy as picture", "画像としてコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "Copier comme image"),
    "Copy as CSV": ("Copy as CSV", "CSV でコピー", "复制为 CSV", "複製為 CSV", "CSV로 복사", "Als CSV kopieren", "Copier en CSV"),
    "Copy as JSON": ("Copy as JSON", "JSON でコピー", "复制为 JSON", "複製為 JSON", "JSON으로 복사", "Als JSON kopieren", "Copier en JSON"),
    "Copy as command": ("Copy as command", "コマンドとしてコピー", "复制为命令", "複製為命令", "명령으로 복사", "Als Befehl kopieren", "Copier comme commande"),
    "Save…": ("Save…", "保存…", "保存…", "儲存…", "저장…", "Speichern…", "Enregistrer…"),
    "Sort: smallest first": ("Sort: smallest first", "昇順に並べる", "升序排列", "遞增排序", "오름차순 정렬", "Sortieren: kleinste zuerst", "Trier : croissant"),
    "Sort: largest first": ("Sort: largest first", "降順に並べる", "降序排列", "遞減排序", "내림차순 정렬", "Sortieren: größte zuerst", "Trier : décroissant"),
    "Remove the condition on this column": ("Remove the condition on this column", "この列の条件を外す", "取消此列的条件", "取消此欄的條件", "이 열의 조건 해제",
                                            "Bedingung dieser Spalte entfernen", "Retirer la condition de cette colonne"),
    "Remove the condition": ("Remove the condition", "条件をすべて外す", "取消全部条件", "取消全部條件", "조건 모두 해제", "Bedingung entfernen", "Retirer la condition"),
    "Limits…": ("Limits…", "合否の範囲…", "合格范围…", "合格範圍…", "합격 범위…", "Grenzen…", "Limites…"),
    "limits help": ("Limits for pass and fail, for example: area 200..800, circularity 0.8..",
                    "合否の範囲。例: area 200..800, circularity 0.8..", "合格范围，例如: area 200..800, circularity 0.8..",
                    "合格範圍，例如: area 200..800, circularity 0.8..", "합격 범위. 예: area 200..800, circularity 0.8..",
                    "Grenzen für gut und Ausschuss, zum Beispiel: area 200..800, circularity 0.8..",
                    "Limites d'acceptation, par exemple : area 200..800, circularity 0.8.."),
    "Hide this column": ("Hide this column", "この列を隠す", "隐藏此列", "隱藏此欄", "이 열 숨기기", "Spalte ausblenden", "Masquer cette colonne"),
    "Select all that meet the condition": ("Select all that meet the condition", "条件に合う領域をすべて選択", "选择全部符合条件的区域", "選取全部符合條件的區域",
                                           "조건에 맞는 영역 모두 선택", "Alle auswählen, die die Bedingung erfüllen", "Sélectionner les régions conformes"),
    "Condition": ("Condition", "条件", "条件", "條件", "조건", "Bedingung", "Condition"),
    "condition example": ("area > 200 and circularity > 0.8",) * 7,
    "head help": ("click: sort · drag in the histogram: condition · Shift + drag: limits for pass and fail · double click: remove",
                  "クリック: 並べ替え · ヒストグラムをドラッグ: 条件 · Shift+ドラッグ: 合否の範囲 · ダブルクリック: 解除",
                  "单击: 排序 · 在直方图中拖动: 条件 · Shift+拖动: 合格范围 · 双击: 取消", "按一下: 排序 · 在直方圖中拖曳: 條件 · Shift+拖曳: 合格範圍 · 按兩下: 取消",
                  "클릭: 정렬 · 히스토그램에서 끌기: 조건 · Shift+끌기: 합격 범위 · 두 번 클릭: 해제",
                  "Klick: sortieren · im Histogramm ziehen: Bedingung · Umschalt + ziehen: Grenzen · Doppelklick: entfernen",
                  "clic : trier · glisser dans l'histogramme : condition · Maj + glisser : limites · double-clic : retirer"),
    "copied": ("copied", "コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "copié"),
    "not copied: %s": ("not copied: %s", "コピーできませんでした: %s", "未能复制: %s", "無法複製: %s", "복사하지 못했습니다: %s", "nicht kopiert: %s", "non copié : %s"),
    "outlines appear when zoomed in": ("outlines appear when zoomed in", "拡大すると縁の線が出ます", "放大后显示轮廓", "放大後顯示輪廓", "확대하면 윤곽선이 나타납니다", "Umrisse erscheinen beim Vergrößern",
                                       "les contours apparaissent en agrandissant"),
    "working: %d %% (Esc gives up)": ("working: %d %% (Esc gives up)", "書き出し中: %d %%(Esc で取り消し)", "正在写出: %d %%(按 Esc 取消)", "正在寫出: %d %%(按 Esc 取消)", "쓰는 중: %d %% (Esc로 취소)",
                                      "wird geschrieben: %d %% (Esc bricht ab)", "écriture : %d %% (Échap annule)"),
    "given up": ("given up", "取り消しました", "已取消", "已取消", "취소했습니다", "abgebrochen", "annulé"),
    "saved: %s": ("saved: %s", "保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "enregistré : %s"),
    "not saved: %s": ("not saved: %s", "保存できませんでした: %s", "未能保存: %s", "無法儲存: %s", "저장하지 못했습니다: %s", "nicht gespeichert: %s",
                      "non enregistré : %s"),
}
_language = None


def language(code=None):
    """The language of the window. The viewer decides (``fullseye_view_widget.language``); it does not know French yet, so ``FULLSEYE_LANG=fr``
    is read here. Hindi, which the viewer has and this table has not, becomes English."""
    global _language
    if code is not None:
        _language = code if code in LANGUAGES else "en"
    if _language is None:
        asked = os.environ.get("FULLSEYE_LANG", "").strip().lower()
        if asked.replace("-", "_").split("_")[0] == "fr":
            return "fr"
        try:
            from fullseye_view_widget import language as of_the_viewer
            found = of_the_viewer()
        except ImportError:
            found = "en"
        return found if found in LANGUAGES else "en"
    return _language


def word(key):
    """The word in the current language; an unknown key comes back as it is."""
    row = WORDS.get(key)
    return row[LANGUAGES.index(language())] if row else key
