# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Every visible word of the charts of measured values: English, Japanese, Simplified and Traditional Chinese, Korean, German, French.

The translations are UNREVIEWED, like those of ``fullseye_view_chart_words``. UCL, CL, LCL, USL, LSL, Cp and Cpk are the same everywhere.
Standard library only.
"""
from __future__ import annotations

from fullseye_view_chart_words import LANGUAGES, WORDS as SHARED

_ROWS = {
    # kinds
    "individuals": ("Individuals chart", "個々の値の管理図(X-Rs)", "单值移动极差图", "單值移動全距圖", "개별값 관리도", "Einzelwertkarte", "Carte de valeurs individuelles"),
    "xbar_r": ("Xbar-R chart", "Xbar-R 管理図", "Xbar-R 控制图", "Xbar-R 管制圖", "Xbar-R 관리도", "Xbar-R-Karte", "Carte Xbar-R"),
    "ewma": ("EWMA chart", "EWMA 管理図", "EWMA 控制图", "EWMA 管制圖", "EWMA 관리도", "EWMA-Karte", "Carte EWMA"),
    "cusum": ("CUSUM chart", "累積和(CUSUM)管理図", "累积和控制图", "累積和管制圖", "누적합 관리도", "CUSUM-Karte", "Carte CUSUM"),
    "capability": ("Process capability", "工程能力", "过程能力", "製程能力", "공정 능력", "Prozessfähigkeit", "Capabilité du procédé"),
    # axes and curves
    "value": ("value", "測定値", "测量值", "量測值", "측정값", "Messwert", "valeur"),
    "moving range": ("moving range", "移動範囲", "移动极差", "移動全距", "이동 범위", "gleitende Spannweite", "étendue mobile"),
    "subgroup mean": ("subgroup mean", "群の平均 Xbar", "子组均值", "子組平均", "부분군 평균", "Mittel der Stichprobe", "moyenne du sous-groupe"),
    "subgroup range": ("range", "範囲 R", "极差", "全距", "범위", "Spannweite", "étendue"),
    "weighted mean": ("weighted mean", "重みつき平均", "加权平均", "加權平均", "가중 평균", "gewichtetes Mittel", "moyenne pondérée"),
    "cumulative sum": ("cumulative sum", "累積和", "累积和", "累積和", "누적합", "kumulierte Summe", "somme cumulée"),
    "sum above": ("sum above the target C+", "上側の累積和 C+", "上侧累积和 C+", "上側累積和 C+", "위쪽 누적합 C+", "Summe über dem Ziel C+", "somme au-dessus C+"),
    "sum below": ("sum below the target C−", "下側の累積和 C−", "下侧累积和 C−", "下側累積和 C−", "아래쪽 누적합 C−", "Summe unter dem Ziel C−", "somme en dessous C−"),
    "count": ("count", "個数", "数量", "數量", "개수", "Anzahl", "nombre"),
    "number": ("number", "番号", "序号", "序號", "번호", "Nummer", "numéro"),
    "subgroup": ("subgroup", "群の番号", "子组", "子組", "부분군", "Stichprobe", "sous-groupe"),
    "normal, all values": ("normal curve, all values", "正規分布(全体の標準偏差)", "正态曲线(全部数据)", "常態曲線(全部資料)", "정규 곡선(전체)",
                           "Normalkurve, alle Werte", "courbe normale, toutes les valeurs"),
    "normal, within subgroups": ("normal curve, within subgroups", "正規分布(群内の標準偏差)", "正态曲线(组内)", "常態曲線(組內)", "정규 곡선(군내)",
                                 "Normalkurve, innerhalb der Stichproben", "courbe normale, dans les sous-groupes"),
    "outside the limits": ("outside the limits", "規格の外", "超出规格", "超出規格", "규격 밖", "außerhalb der Toleranz", "hors tolérance"),
    "marked": ("marked", "印のついた点", "被标记", "被標記", "표시됨", "markiert", "marqué"),
    "from - to": ("from - to", "範囲", "区间", "區間", "구간", "von - bis", "de - à"),
    # facts
    "mean": ("mean", "平均", "平均值", "平均值", "평균", "Mittel", "moyenne"),
    "sigma overall": ("σ overall", "標準偏差(全体)", "标准差(整体)", "標準差(整體)", "σ(전체)", "σ gesamt", "σ global"),
    "sigma within": ("σ within", "標準偏差(群内)", "标准差(组内)", "標準差(組內)", "σ(군내)", "σ innerhalb", "σ intra"),
    "outside": ("outside", "規格外の数", "超出数", "超出數", "규격 밖 수", "außerhalb", "hors tolérance"),
    "outside if normal %": ("outside if normal", "正規なら規格外", "正态时超出", "常態時超出", "정규일 때 규격 밖", "außerhalb, falls normal", "hors tol. si normal"),
    # reasons
    "above the upper limit": ("above the upper limit", "上の限界線を超えた", "超过上限", "超過上限", "상한 초과", "über der oberen Grenze", "au-dessus de la limite haute"),
    "below the lower limit": ("below the lower limit", "下の限界線を下回った", "低于下限", "低於下限", "하한 미만", "unter der unteren Grenze", "sous la limite basse"),
    "8 in a row on one side": ("8 in a row on one side", "8 点続けて中心線の片側", "连续 8 点在同一侧", "連續 8 點在同一側", "8점 연속 한쪽",
                               "8 in Folge auf einer Seite", "8 de suite du même côté"),
    "9 in a row on one side": ("9 in a row on one side", "9 点続けて中心線の片側", "连续 9 点在同一侧", "連續 9 點在同一側", "9점 연속 한쪽",
                               "9 in Folge auf einer Seite", "9 de suite du même côté"),
    "6 in a row rising or falling": ("6 in a row rising or falling", "6 点続けて上昇か下降", "连续 6 点上升或下降", "連續 6 點上升或下降", "6점 연속 상승 또는 하강",
                                     "6 in Folge steigend oder fallend", "6 de suite en hausse ou en baisse"),
    "14 in a row alternating": ("14 in a row alternating", "14 点が交互に増減", "连续 14 点交替升降", "連續 14 點交替升降", "14점 연속 교대로 증감",
                                "14 in Folge abwechselnd", "14 de suite en alternance"),
    "2 of 3 beyond 2 sigma": ("2 of 3 beyond 2σ", "3 点中 2 点が標準偏差 2 つ分より外", "3 点中 2 点超出 2σ", "3 點中 2 點超出 2σ", "3점 중 2점이 2σ 밖",
                              "2 von 3 jenseits 2σ", "2 sur 3 au-delà de 2σ"),
    "4 of 5 beyond 1 sigma": ("4 of 5 beyond 1σ", "5 点中 4 点が標準偏差 1 つ分より外", "5 点中 4 点超出 1σ", "5 點中 4 點超出 1σ", "5점 중 4점이 1σ 밖",
                              "4 von 5 jenseits 1σ", "4 sur 5 au-delà de 1σ"),
    "15 in a row within 1 sigma": ("15 in a row close to the centre (within 1σ), less spread than the limits say", "15 点続けて中心線の近く(標準偏差 1 つ分以内)、限界線の割にばらつきが小さい", "连续 15 点在 1σ 内", "連續 15 點在 1σ 內", "15점 연속 1σ 안",
                                   "15 in Folge innerhalb 1σ", "15 de suite dans 1σ"),
    "8 in a row beyond 1 sigma": ("8 in a row beyond 1σ", "8 点続けて標準偏差 1 つ分より外", "连续 8 点在 1σ 外", "連續 8 點在 1σ 外", "8점 연속 1σ 밖",
                                  "8 in Folge jenseits 1σ", "8 de suite au-delà de 1σ"),
    # notes
    "limits without: %s": ("Not used for the limits: %s", "限界線の計算から除いた点: %s", "计算控制限时未使用:%s", "計算管制界限時未使用:%s", "한계 계산에서 뺀 점: %s",
                           "Nicht für die Grenzen benutzt: %s", "Non utilisés pour les limites : %s"),
    "limits with the marked points": ("The limits are computed with the marked points; exclude= leaves out those whose cause is known",
                                      "限界線は印のついた点も含めた計算。原因が分かった点は exclude= で除いて計算し直せる", "控制限的计算包含被标记的点;已知原因的点可用 exclude= 排除",
                                      "管制界限的計算包含被標記的點;已知原因的點可用 exclude= 排除", "한계는 표시된 점도 포함하여 계산. 원인을 아는 점은 exclude= 로 뺄 수 있음",
                                      "Grenzen mit den markierten Punkten berechnet; exclude= lässt die mit bekannter Ursache weg",
                                      "Limites calculées avec les points marqués ; exclude= écarte ceux dont la cause est connue"),
    "%s rules: false alarms %s, %s": ("%s rules; the last point of a pattern has the mark. False alarms: about %s % of charts with 25 points and no change (limits alone: %s %)",
                                      "%s の規則。並び方の印は、その並びの最後の点に付く。誤報の目安: 変化が無くても 25 点の図の約 %s %に印が付く(限界線だけなら %s %)",
                                      "%s 规则;标记在该模式的最后一点。误报:无变化时约 %s % 的 25 点图会出现标记(仅控制限:%s %)", "%s 規則;標記在該模式的最後一點。誤報:無變化時約 %s % 的 25 點圖會出現標記(僅管制界限:%s %)",
                                      "%s 규칙. 표시는 패턴의 마지막 점에 붙음. 오경보: 변화가 없어도 25점 그림의 약 %s %에 표시(한계만: %s %)",
                                      "%s-Regeln; die Marke steht am letzten Punkt des Musters. Fehlalarme: etwa %s % der Karten mit 25 Punkten ohne Änderung (nur Grenzen: %s %)",
                                      "Règles %s ; la marque est au dernier point du motif. Fausses alertes : environ %s % des cartes de 25 points sans changement (limites seules : %s %)"),
    "office is fixed": ("Limits and marks are numbers computed by Fullseye: they do not move when a value is changed here",
                        "限界線と印は Fullseye が計算した数字のまま。ここで値を直しても動かない", "控制限和标记是 Fullseye 计算的数字:在此修改数值时不会移动", "管制界限和標記是 Fullseye 計算的數字:在此修改數值時不會移動",
                        "한계와 표시는 Fullseye가 계산한 숫자이며, 여기서 값을 고쳐도 움직이지 않음", "Grenzen und Marken sind von Fullseye berechnete Zahlen: sie folgen einer Änderung hier nicht",
                        "Limites et marques sont des nombres calculés par Fullseye : elles ne suivent pas une valeur modifiée ici"),
    "missing values: %s": ("Missing, left out of every number: no. %s", "欠測。どの計算にも入れていない: 番号 %s", "缺失,未计入任何计算:序号 %s", "缺漏,未計入任何計算:序號 %s",
                           "결측, 모든 계산에서 제외: 번호 %s", "Fehlend, in keiner Zahl enthalten: Nr. %s", "Manquant, exclu de tous les calculs : n° %s"),
    "subgroups left out: %s": ("Incomplete subgroups left out: no. %s", "値の欠けた群は除外: 番号 %s", "已排除不完整子组:序号 %s", "已排除不完整子組:序號 %s",
                               "불완전한 부분군 제외: 번호 %s", "Unvollständige Stichproben ausgelassen: Nr. %s", "Sous-groupes incomplets exclus : n° %s"),
    "few points: %s": ("The limits come from only %s points and are uncertain; 20 or more are usual",
                       "限界線は %s 点だけから求めたので不確か。ふつうは 20 点以上", "控制限仅由 %s 个点求得,不够可靠;通常需 20 个以上",
                       "管制界限僅由 %s 個點求得,不夠可靠;通常需 20 個以上", "한계선은 %s점만으로 구해 불확실함. 보통 20점 이상",
                       "Die Grenzen beruhen auf nur %s Punkten und sind unsicher; üblich sind 20 oder mehr",
                       "Limites tirées de seulement %s points, donc incertaines ; 20 ou plus sont d’usage"),
    "few values for an index: %s": ("Only %s values: the index is uncertain, see its 95 % range", "%s 個だけなので指数は不確か。95 % の幅を見ること",
                                    "仅 %s 个值:指数不够可靠,请看 95 % 区间", "僅 %s 個值:指數不夠可靠,請看 95 % 區間", "값이 %s개뿐이라 지수가 불확실함. 95 % 구간을 볼 것",
                                    "Nur %s Werte: der Index ist unsicher, siehe 95-%-Bereich", "Seulement %s valeurs : indice incertain, voir l’intervalle à 95 %"),
    "target is the mean of these values": ("No target was given: the mean of these values is used, so a shift from the start stays unseen",
                                           "目標値が無いので値の平均を使用。最初からのずれは見えない", "未给目标值,使用这些值的平均;一开始就有的偏移看不出来",
                                           "未給目標值,使用這些值的平均;一開始就有的偏移看不出來", "목표값이 없어 평균을 사용. 처음부터의 어긋남은 보이지 않음",
                                           "Kein Zielwert gegeben: das Mittel dieser Werte gilt, ein Versatz von Anfang an bleibt unsichtbar",
                                           "Pas de cible : la moyenne de ces valeurs sert, un décalage dès le début reste invisible"),
    "sum below is drawn downwards": ("C− is drawn downwards", "C− は下向きに描いている", "C− 向下绘制", "C− 向下繪製", "C− 는 아래로 그림", "C− ist nach unten gezeichnet",
                                     "C− est tracé vers le bas"),
    "limits of the specification are not drawn here": ("Specification limits are not drawn in a control chart; see the capability histogram",
                                                       "規格線は管理図には描かない。工程能力のヒストグラムを見ること", "控制图不绘制规格限,请看过程能力直方图",
                                                       "管制圖不繪製規格界限,請看製程能力直方圖", "관리도에는 규격선을 그리지 않음. 공정 능력 히스토그램을 볼 것",
                                                       "Toleranzgrenzen stehen nicht in der Regelkarte, siehe Fähigkeitshistogramm",
                                                       "Les tolérances ne figurent pas sur une carte de contrôle, voir l’histogramme de capabilité"),
    "Cpk needs subgroups": ("Cpk needs the spread inside subgroups (subgroup=); Ppk uses all values", "Cpk には群内のばらつきが要る(subgroup=)。Ppk は全体の値から",
                            "Cpk 需要组内离散(subgroup=);Ppk 用全部数据", "Cpk 需要組內離散(subgroup=);Ppk 用全部資料", "Cpk 에는 군내 산포가 필요(subgroup=). Ppk 는 전체 값 사용",
                            "Cpk braucht die Streuung innerhalb der Stichproben (subgroup=); Ppk nutzt alle Werte",
                            "Cpk demande la dispersion intra (subgroup=) ; Ppk utilise toutes les valeurs"),
    "no specification limits": ("No specification limits were given, so there is no Cpk", "規格線が無いので Cpk は出せない", "未给规格限,无法得出 Cpk", "未給規格界限,無法得出 Cpk",
                                "규격선이 없어 Cpk 를 구할 수 없음", "Keine Toleranzgrenzen, daher kein Cpk", "Pas de tolérances, donc pas de Cpk"),
    "curve is a normal distribution": ("The indices and curves assume a normal distribution; compare them with the bars", "指数と曲線は正規分布が前提。棒と見比べること",
                                       "指数和曲线以正态分布为前提,请与直方对比", "指數和曲線以常態分布為前提,請與直方對比", "지수와 곡선은 정규 분포를 전제로 함. 막대와 비교할 것",
                                       "Indizes und Kurven setzen eine Normalverteilung voraus; mit den Balken vergleichen",
                                       "Indices et courbes supposent une loi normale ; comparer avec les barres"),
    # window
    "hint": ("Click a point or drag a frame: its row and its picture appear", "点をクリックするか枠で囲むと、元の行と画像が出ます", "单击一点或拖出方框,显示其行和图像",
             "按一點或拖出方框,顯示其列和影像", "점을 클릭하거나 상자로 감싸면 행과 이미지가 나타납니다", "Punkt anklicken oder Rahmen ziehen: Zeile und Bild erscheinen",
             "Cliquer un point ou tracer un cadre : sa ligne et son image apparaissent"),
    "hint no pictures": ("Click a point or drag a frame: its rows appear", "点をクリックするか枠で囲むと、元の行が分かります", "单击一点或拖出方框,显示其行", "按一點或拖出方框,顯示其列",
                         "점을 클릭하거나 상자로 감싸면 행이 나타납니다", "Punkt anklicken oder Rahmen ziehen: die Zeilen erscheinen", "Cliquer un point ou tracer un cadre : ses lignes apparaissent"),
    "pictures of the marked points": ("Pictures of the marked points", "印のついた点の画像", "被标记点的图像", "被標記點的影像", "표시된 점의 이미지", "Bilder der markierten Punkte",
                                      "Images des points marqués"),
    "selected: %s": ("Selected: no. %s", "選択中: 番号 %s", "已选:序号 %s", "已選:序號 %s", "선택: 번호 %s", "Gewählt: Nr. %s", "Choisi : n° %s"),
    "%s more": ("%s more", "ほか %s 件", "另有 %s 个", "另有 %s 個", "외 %s개", "%s weitere", "%s de plus"),
    "Select marked": ("Select the marked points", "印のついた点を選択", "选择被标记的点", "選取被標記的點", "표시된 점 선택", "Markierte Punkte wählen", "Choisir les points marqués"),
}
_OWN = {key: dict(zip(LANGUAGES, row)) for key, row in _ROWS.items()}


def word(key, lang="en", *more):
    """The visible text for *key* with *more* put in for ``%s``; an unknown key comes back as it is."""
    row = _OWN.get(key) or SHARED.get(key)
    text = key if row is None else row.get(lang) or row["en"]
    for one in more:                                             # not the % operator: a text may hold "95 %"
        text = text.replace("%s", one, 1)
    return text
