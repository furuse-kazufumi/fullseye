"""What people say about regions, and what it means. Written before the rules that read it (2026-12-27).

The answer is a condition; ``?`` = must ask back (it cannot be understood, or in two ways); ``~name >=`` = a border has to be guessed from the data.
The table is in pixels and has a picture, unless the phrase is in ``IN_MM``."""

PHRASES = [
    # -- Japanese
    ("ja", "面積が200以上", "area >= 200"), ("ja", "面積が200より大きい", "area > 200"), ("ja", "面積200以下", "area <= 200"), ("ja", "面積が200未満", "area < 200"),
    ("ja", "面積が200を超える物", "area > 200"), ("ja", "面積が200以上の領域だけ残す", "area >= 200"), ("ja", "２００以上の面積", "area >= 200"),
    ("ja", "面積が200以上800以下", "area in [200, 800]"), ("ja", "面積が200から800まで", "area in [200, 800]"), ("ja", "面積が200〜800", "area in [200, 800]"),
    ("ja", "面積が200以上800未満", "area >= 200 and area < 800"), ("ja", "200より大きくて丸い物", "area > 200 and ~circularity >="), ("ja", "大きい順に5個", "top(area, 5)"),
    ("ja", "面積の大きい順に5個", "top(area, 5)"), ("ja", "小さい方から3個", "bottom(area, 3)"), ("ja", "丸い順に3個", "top(circularity, 3)"), ("ja", "細長い物を外す", "not ~eccentricity >="),
    ("ja", "縁に触れている物は要らない", "not border == 1"), ("ja", "縁に触れている物だけ", "border == 1"), ("ja", "縁に触れていない物", "not border == 1"),
    ("ja", "面積が200以上ではない物", "not area >= 200"), ("ja", "面積が200以上の物を外す", "not area >= 200"), ("ja", "200より大きくない物", "not area > 200"),
    ("ja", "面積が200以上で円形度が0.8以上", "area >= 200 and circularity >= 0.8"), ("ja", "面積が200以上かつ円形度が0.8以上", "area >= 200 and circularity >= 0.8"),
    ("ja", "面積が200以上または円形度が0.8以上", "area >= 200 or circularity >= 0.8"), ("ja", "面積が100未満か1000より大きい", "area < 100 or area > 1000"),
    ("ja", "幅が10以上で長さが50以下", "rect_width >= 10 and rect_length <= 50"), ("ja", "穴がある物", "holes >= 1"), ("ja", "穴の無い物", "holes == 0"), ("ja", "穴が2個以上", "holes >= 2"),
    ("ja", "明るい物", "~mean >="), ("ja", "暗い物は要らない", "not ~mean <="), ("ja", "明るさが100以上", "mean >= 100"), ("ja", "大きい物", "~area >="), ("ja", "小さい物を除く", "not ~area <="),
    ("ja", "向きが-20度から20度", "orientation_deg in [-20, 20]"), ("ja", "向きが30度以上", "orientation_deg >= 30"), ("ja", "面積が約200", "near(area, 200, 10%)"),
    ("ja", "面積が200くらいの物", "near(area, 200, 10%)"), ("ja", "面積が200以上で、丸い順に3個", "area >= 200 then top(circularity, 3)"),
    ("ja", "200以上", "?"), ("ja", "面積が200", "?"), ("ja", "5個", "?"), ("ja", "いい感じの物", "?"), ("ja", "面積が200以上で青っぽい物", "?"), ("ja", "面積が200mm²以上", "?"),
    ("ja", "面積が200以上で細長い物を外す", "?"), ("ja", "面積が二百以上", "?"), ("ja", "面積が200px以上", "?"), ("ja", "丸い順に5個、面積が200以上", "?"),
    ("ja", "面積が200以上でなくはない", "?"), ("ja", "左の方にある物", "~x <="), ("ja", "周囲長が30以上50以下", "perimeter in [30, 50]"), ("ja", "面積が200以上、円形度が0.8以上", "area >= 200 and circularity >= 0.8"),
    ("ja", "幅が10以上で200より小さい物", "?"), ("ja", "細長い物を外して、面積が200以上", "not ~eccentricity >= and area >= 200"), ("ja", "面積が2,000以上", "area >= 2000"),
    ("ja", "面積が800以上200以下", "?"), ("ja", "丸くない物", "not ~circularity >="),
    # -- English
    ("en", "area at least 200", "area >= 200"), ("en", "area greater than 200", "area > 200"), ("en", "area more than 200", "area > 200"), ("en", "area of 200 or more", "area >= 200"),
    ("en", "area 200 or less", "area <= 200"), ("en", "area no more than 200", "area <= 200"), ("en", "area no less than 200", "area >= 200"), ("en", "area not more than 200", "area <= 200"),
    ("en", "area at most 200", "area <= 200"), ("en", "area below 200", "area < 200"), ("en", "area over 200", "area > 200"), ("en", "larger than 200", "area > 200"),
    ("en", "larger than 200 and round", "area > 200 and ~circularity >="), ("en", "the 5 largest", "top(area, 5)"), ("en", "the five largest", "?"), ("en", "largest 5 regions", "top(area, 5)"),
    ("en", "3 smallest", "bottom(area, 3)"), ("en", "3 roundest", "top(circularity, 3)"), ("en", "remove elongated ones", "not ~eccentricity >="), ("en", "without the ones touching the border", "not border == 1"),
    ("en", "not touching the border", "not border == 1"), ("en", "touching the border", "border == 1"), ("en", "area between 200 and 800", "area in [200, 800]"), ("en", "area from 200 to 800", "area in [200, 800]"),
    ("en", "area more than 200 and less than 800", "area > 200 and area < 800"), ("en", "area not larger than 200", "area <= 200"), ("en", "area at least 200 or circularity at least 0.8", "area >= 200 or circularity >= 0.8"),
    ("en", "area at least 200, remove elongated ones", "area >= 200 and not ~eccentricity >="), ("en", "remove area at least 200 and round", "?"), ("en", "with holes", "holes >= 1"), ("en", "without holes", "holes == 0"),
    ("en", "no holes", "holes == 0"), ("en", "exactly 2 holes", "holes == 2"), ("en", "bright regions", "~mean >="), ("en", "not dark", "not ~mean <="), ("en", "about 200 in area", "near(area, 200, 10%)"),
    ("en", "area about 200", "near(area, 200, 10%)"), ("en", "nice ones", "?"), ("en", "area 200", "?"), ("en", "at least 200", "?"), ("en", "area at least 200 and circularity at least 0.8 or bright", "?"),
    ("en", "width at least 10 px", "rect_width >= 10"), ("en", "area at least 200 px", "?"), ("en", "area at least 200 and then the 3 roundest", "area >= 200 then top(circularity, 3)"),
    ("en", "not round and not large", "not ~circularity >= and not ~area >="), ("en", "everything except the large ones", "not ~area >="), ("en", "area at least 80%", "?"),
    # -- Simplified Chinese
    ("zh", "面积大于200", "area > 200"), ("zh", "面积不小于200", "area >= 200"), ("zh", "面积至少200", "area >= 200"), ("zh", "面积200以上", "area >= 200"), ("zh", "面积不超过200", "area <= 200"),
    ("zh", "面积不大于200", "area <= 200"), ("zh", "面积在200到800之间", "area in [200, 800]"), ("zh", "最大的5个", "top(area, 5)"), ("zh", "去掉细长的", "not ~eccentricity >="), ("zh", "不要接触边界的", "not border == 1"),
    ("zh", "面积大于200且圆度大于0.8", "area > 200 and circularity > 0.8"), ("zh", "面积大于200或圆度大于0.8", "area > 200 or circularity > 0.8"), ("zh", "圆的", "~circularity >="), ("zh", "好看的", "?"), ("zh", "面积小于200", "area < 200"),
    # -- Traditional Chinese
    ("tw", "面積大於200", "area > 200"), ("tw", "面積不小於200", "area >= 200"), ("tw", "面積不超過200", "area <= 200"), ("tw", "最大的5個", "top(area, 5)"), ("tw", "去掉細長的", "not ~eccentricity >="),
    ("tw", "不要接觸邊界的", "not border == 1"), ("tw", "面積在200到800之間", "area in [200, 800]"), ("tw", "面積大於200且圓形度大於0.8", "area > 200 and circularity > 0.8"),
    # -- Korean
    ("ko", "면적이 200 이상", "area >= 200"), ("ko", "면적이 200 초과", "area > 200"), ("ko", "면적이 200 이하", "area <= 200"), ("ko", "면적이 200 미만", "area < 200"), ("ko", "면적이 200보다 큰 것", "area > 200"),
    ("ko", "큰 순서로 5개", "top(area, 5)"), ("ko", "길쭉한 것은 제외", "not ~eccentricity >="), ("ko", "경계에 닿은 것은 제외", "not border == 1"), ("ko", "면적이 200 이상이고 원형도가 0.8 이상", "area >= 200 and circularity >= 0.8"),
    ("ko", "면적이 200 이상이 아닌 것", "not area >= 200"), ("ko", "면적이 200에서 800까지", "area in [200, 800]"), ("ko", "예쁜 것", "?"),
    # -- German
    ("de", "Fläche mindestens 200", "area >= 200"), ("de", "Fläche größer als 200", "area > 200"), ("de", "Fläche höchstens 200", "area <= 200"), ("de", "Fläche kleiner als 200", "area < 200"),
    ("de", "Fläche nicht größer als 200", "area <= 200"), ("de", "Rundheit mindestens 0,8", "circularity >= 0.8"), ("de", "Fläche zwischen 200 und 800", "area in [200, 800]"), ("de", "die 5 größten", "top(area, 5)"),
    ("de", "längliche entfernen", "not ~eccentricity >="), ("de", "ohne die am Rand", "not border == 1"), ("de", "Fläche mindestens 200 und Rundheit mindestens 0,8", "area >= 200 and circularity >= 0.8"),
    ("de", "Fläche unter 200 oder über 1000", "area < 200 or area > 1000"), ("de", "Fläche mindestens 2.000", "?"), ("de", "schöne Teile", "?"),
    # -- French
    ("fr", "aire d'au moins 200", "area >= 200"), ("fr", "aire supérieure à 200", "area > 200"), ("fr", "aire au plus 200", "area <= 200"), ("fr", "aire entre 200 et 800", "area in [200, 800]"),
    ("fr", "les 5 plus grandes", "top(area, 5)"), ("fr", "sans celles qui touchent le bord", "not border == 1"), ("fr", "aire inférieure à 200 ou supérieure à 1000", "area < 200 or area > 1000"),
]
#: The table is in mm, 0.1 mm per pixel.
IN_MM = [
    ("ja", "面積が2mm²以上", "area >= 2"), ("ja", "面積が200px²以上", "area >= 2"), ("ja", "長さが1cm以上", "rect_length >= 10"), ("ja", "幅が500µm以上", "rect_width >= 0.5"), ("en", "width at least 10 px", "rect_width >= 1"),
    ("en", "area at least 2 mm", "?"), ("ja", "面積が2以上", "area >= 2"), ("ja", "向きが30mm以上", "?"),
]
#: Written after the rules, to see what they do with words they were not made for.
LATER = [
    ("ja", "穴がある大きい物", "holes >= 1 and ~area >="), ("ja", "穴が大きい物", "?"), ("en", "with large holes", "?"), ("ja", "左側の小さい物", "~x <= and ~area <="), ("en", "large ones with holes", "~area >= and holes >= 1"),
    ("ja", "面積200以上", "area >= 200"), ("ja", "面積が200以上のもの", "area >= 200"), ("ja", "丸いもの", "~circularity >="), ("ja", "大きくて丸い", "~area >= and ~circularity >="),
    ("ja", "大きくて明るい物だけ残す", "~area >= and ~mean >="), ("ja", "小さくて暗い物を外す", "?"), ("ja", "面積が200以上でかつ穴が無い", "area >= 200 and holes == 0"),
    ("ja", "一番大きい物", "?"), ("ja", "上位5個", "?"), ("ja", "面積が上位5個", "?"), ("ja", "面積が200以上か穴がある物", "area >= 200 or holes >= 1"), ("ja", "縁に触れている物を外して大きい順に5個", "not border == 1 then top(area, 5)"),
    ("ja", "円形度が0.8未満の物は要らない", "not circularity < 0.8"), ("ja", "丸くて細長い物", "~circularity >= and ~eccentricity >="), ("ja", "200以上800以下の面積", "area in [200, 800]"),
    ("ja", "面積が200以下でない物", "not area <= 200"), ("ja", "面積は200以上", "area >= 200"), ("ja", "長さが幅の2倍以上", "?"), ("ja", "あまり大きくない物", "?"), ("ja", "とても大きい物", "?"), ("ja", "面積が平均以上", "?"),
    ("ja", "3番の物と似た物", "?"), ("ja", "面積200±20", "?"), ("ja", "面積が-5以下", "area <= -5"), ("ja", "丸さが0.9以上で縁に触れていない物", "circularity >= 0.9 and not border == 1"),
    ("en", "area above 200 but below 800", "?"), ("en", "area above 200 and below 800", "area > 200 and area < 800"), ("en", "do not remove round ones", "?"), ("en", "round or large", "~circularity >= or ~area >="),
    ("en", "large and round and bright", "~area >= and ~circularity >= and ~mean >="), ("en", "only the 10 largest", "top(area, 10)"), ("en", "the largest", "?"), ("en", "very large", "?"), ("en", "area > 200", "?"),
    ("en", "neither round nor large", "?"), ("en", "width more than twice the length", "?"), ("en", "less than 3 holes", "holes < 3"), ("en", "area at least two hundred", "?"), ("en", "at least 3 holes", "holes >= 3"),
    ("en", "larger than 200 or smaller than 50", "area > 200 or area < 50"), ("en", "everything not touching the border and larger than 200", "not border == 1 and area > 200"), ("en", "exclude regions touching the edge", "not border == 1"),
    ("en", "area at least 200 except dark", "area >= 200 and not ~mean <="), ("en", "longer than 20", "?"), ("en", "no more than 2 holes", "holes <= 2"),
    ("zh", "面积大于200小于800", "area > 200 and area < 800"), ("zh", "没有孔", "?"), ("zh", "不圆的", "?"), ("zh", "除了最大的5个", "not top(area, 5)"), ("zh", "亮的或暗的", "~mean >= or ~mean <="), ("zh", "面积不等于200", "?"),
    ("tw", "面積至少200", "area >= 200"), ("tw", "面積低於200", "area < 200"), ("ko", "둥근 것", "~circularity >="), ("ko", "면적이 200 이상 또는 원형도가 0.8 이상", "area >= 200 or circularity >= 0.8"), ("ko", "크지 않은 것", "?"),
    ("de", "Fläche nicht kleiner als 200", "area >= 200"), ("de", "große und runde Teile", "~area >= and ~circularity >="), ("de", "keine Löcher", "holes == 0"), ("de", "nicht rund", "not ~circularity >="), ("de", "die größten", "?"),
    ("fr", "sans trous", "holes == 0"), ("fr", "aire de plus de 200", "area > 200"), ("fr", "les 3 plus rondes", "top(circularity, 3)"), ("fr", "aire pas plus de 200", "?"),
]
