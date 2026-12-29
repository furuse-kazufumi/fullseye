# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""なぜ決められなかったかを結果に残し、文にする。 / Record why an answer is undecided, and put it into words.

測る側は、判定した場所で、その時の数から :func:`reason` を作り、結果の ``reasons`` に並べる。
空の並びは「決まらなかった答えは無い」。文と直し方は 1 つの表 ``_TABLE`` だけに持つ。
直し方は、そのとおりにすると理由が消える事を試験で確かめた物だけに付け、他は None。

A measuring function calls :func:`reason` where it decides, with the numbers it used, and lists the
entries under ``reasons``. An empty list means that nothing was left undecided. Sentences and remedies
live in ``_TABLE`` only. A remedy is given only where a test shows that following it removes the
reason. Otherwise it is None.
"""
from __future__ import annotations

import math

__all__ = ["LANGUAGES", "codes", "reason", "explain_result"]

LANGUAGES = ("ja", "en", "de", "hi", "ko", "zh", "tw")

_LESS_NOISE = (
    "測定のばらつきを減らしてください(明るく、ピントの合った絵で撮るなど)。",
    "Lower the noise of the points, for example with a sharper and brighter picture.",
    "Verringern Sie das Rauschen der Punkte, zum Beispiel mit einem schärferen und helleren Bild.",
    "बिंदुओं का शोर घटाएँ, जैसे अधिक साफ़ और उजली तस्वीर लेकर।",
    "점의 잡음을 줄이세요. 예를 들어 더 선명하고 밝은 사진을 쓰세요.",
    "请降低点的噪声，例如使用更清晰、更明亮的图像。",
    "請降低點的雜訊，例如使用更清晰、更明亮的影像。",
)
_LESS_HEIGHT_NOISE = (
    "高さのばらつきがもっと小さい測り方で、測り直してください。", "Measure the heights again with lower noise.",
    "Messen Sie die Höhen erneut mit weniger Rauschen.", "ऊँचाइयों को कम शोर के साथ फिर मापें।",
    "높이 잡음이 더 작은 방법으로 다시 측정하세요.", "请用高度噪声更小的方法重新测量。", "請用高度雜訊更小的方法重新測量。",
)
_LONGER = (
    "形のもっと長い範囲を測ってください。", "Measure a longer part of the shape.",
    "Messen Sie einen längeren Teil der Form.", "आकृति का अधिक लंबा हिस्सा मापें।",
    "형상의 더 긴 부분을 측정하세요.", "请测量形状中更长的一段。", "請測量形狀中更長的一段。",
)

#: code -> (文 / sentence, 直し方 / remedy or None)。並びは LANGUAGES の順 / in the order of LANGUAGES.
_TABLE = {
    # ---- 輪郭と点 / outlines and points
    "partial_outline": ((
        "輪郭の一部に、測れた点がありません(一番広い所で {missing_deg} 度ぶん)。",
        "Part of the outline has no points (the widest gap is {missing_deg} degrees).",
        "Ein Teil des Umrisses hat keine Punkte (die größte Lücke misst {missing_deg} Grad).",
        "रूपरेखा के एक हिस्से में बिंदु नहीं हैं (सबसे चौड़ा अंतर {missing_deg} डिग्री)।",
        "윤곽의 일부에 점이 없습니다(가장 넓은 틈 {missing_deg}도).",
        "轮廓有一部分没有点（最大缺口 {missing_deg} 度）。",
        "輪廓有一部分沒有點（最大缺口 {missing_deg} 度）。"), (
        "輪郭が一周見えるように撮り、点の無い所も測ってください。", "Take points there too.", "Nehmen Sie auch dort Punkte auf.",
        "वहाँ भी बिंदु लें।", "그곳에서도 점을 취하세요.", "请在那里也取点。", "請在那裡也取點。")),
    "stray_points": ((
        "なめらかな輪郭から外れた点が {count} 個あります。", "{count} points lie off the shape.",
        "{count} Punkte liegen abseits der Form.", "{count} बिंदु आकृति से हटे हुए हैं।",
        "형상에서 벗어난 점이 {count}개 있습니다.", "有 {count} 个点偏离形状。", "有 {count} 個點偏離形狀。"), (
        "その点を見て、ごみや測り間違いなら除いて測り直してください。本物の傷なら除かないでください。",
        "Look at these points. If they are dirt or false edges, leave them out and measure again. Keep them if the damage is real.",
        "Sehen Sie sich diese Punkte an. Sind es Schmutz oder falsche Kanten, lassen Sie sie weg und messen Sie neu. Echte Schäden bleiben drin.",
        "इन बिंदुओं को देखें। यदि वे गंदगी या ग़लत किनारे हैं तो उन्हें हटाकर फिर मापें। असली क्षति हो तो न हटाएँ।",
        "이 점들을 확인하세요. 먼지나 잘못 찾은 에지이면 빼고 다시 측정하세요. 실제 흠집이면 빼지 마세요.",
        "请查看这些点。如果是污物或误检，请去掉后重新测量；如果是真实缺陷，请保留。",
        "請查看這些點。如果是髒污或誤檢，請去掉後重新測量；如果是真實缺陷，請保留。")),
    "unresolved_jump": ((
        "輪郭が急に跳ぶ所があり、測り間違いの点か、本当の形かを見分けられません。",
        "The outline has a sudden jump that may be a stray point or part of the shape.",
        "Der Umriss hat einen plötzlichen Sprung, der ein Ausreißer oder Teil der Form sein kann.",
        "रूपरेखा में अचानक उछाल है, जो भटका बिंदु या आकृति का हिस्सा हो सकता है।",
        "윤곽에 급한 변화가 있어 벗어난 점인지 형상의 일부인지 구별할 수 없습니다.",
        "轮廓有突变，无法判断是离群点还是形状的一部分。", "輪廓有突變，無法判斷是離群點還是形狀的一部分。"), None),
    "order_limit_missing": ((
        "輪郭の山(出っ張り)が最大でいくつありうるか(source_max_order)が渡されていません。測った点だけでは、もっと細かい山が隠れていないと言えません。",
        "The largest number of lobes this part can have (source_max_order) was not given. The points alone cannot rule out finer lobes.",
        "Die größte mögliche Zahl der Wellen dieses Teils (source_max_order) fehlt. Die Punkte allein schließen feinere Wellen nicht aus.",
        "इस पुर्ज़े में अधिकतम कितने उभार हो सकते हैं (source_max_order), यह नहीं दिया गया। केवल बिंदुओं से और महीन उभारों को नकारा नहीं जा सकता।",
        "이 부품에 있을 수 있는 봉우리 수의 상한(source_max_order)이 주어지지 않았습니다. 점만으로는 더 잔 봉우리가 없다고 할 수 없습니다.",
        "没有给出该零件可能的最大波峰数（source_max_order）。仅凭点无法排除更细的波峰。",
        "沒有給出該零件可能的最大波峰數（source_max_order）。僅憑點無法排除更細的波峰。"), (
        "加工の方法などから分かる最大の数を source_max_order に渡してください。",
        "Pass the limit known from the way the part is made as source_max_order.",
        "Geben Sie die aus der Fertigung bekannte Obergrenze als source_max_order an.",
        "निर्माण की विधि से ज्ञात सीमा source_max_order में दें।",
        "가공 방법 등으로 알고 있는 상한을 source_max_order로 넘기세요.",
        "请把由加工方法得知的上限传给 source_max_order。", "請把由加工方法得知的上限傳給 source_max_order。")),
    "order_limit_above_fit": ((
        "山は最大 {limit} 個と渡されましたが、調べたのは {max_order} 個までです(max_order)。",
        "The limit of {limit} lobes is above the fitted range max_order={max_order}.",
        "Die Grenze von {limit} Wellen liegt über dem angepassten Bereich max_order={max_order}.",
        "{limit} उभारों की सीमा फिट के दायरे max_order={max_order} से ऊपर है।",
        "봉우리 수의 상한 {limit}이(가) 맞춤 범위 max_order={max_order}를 넘습니다.",
        "波峰数上限 {limit} 超出拟合范围 max_order={max_order}。", "波峰數上限 {limit} 超出擬合範圍 max_order={max_order}。"), (
        "max_order を {limit} 以上にしてください。", "Set max_order to {limit} or more.",
        "Setzen Sie max_order auf {limit} oder mehr.", "max_order को {limit} या अधिक रखें।",
        "max_order를 {limit} 이상으로 하세요.", "请将 max_order 设为 {limit} 或更大。", "請將 max_order 設為 {limit} 或更大。")),
    "order_above_limit": ((
        "一番目立つ山の数は {found} 個で、渡された最大の {limit} 個を超えています。",
        "The strongest number of lobes, {found}, is above the given limit of {limit}.",
        "Die stärkste Wellenzahl {found} liegt über der angegebenen Grenze {limit}.",
        "सबसे प्रबल उभार संख्या {found} दी गई सीमा {limit} से ऊपर है।",
        "가장 강한 봉우리 수 {found}이(가) 주어진 상한 {limit}을(를) 넘습니다.",
        "最强的波峰数 {found} 超过给定上限 {limit}。", "最強的波峰數 {found} 超過給定上限 {limit}。"), None),
    "too_few_points": ((
        "使える点が {have} 個で、{need} 個に足りません。", "Only {have} usable points, at least {need} are needed.",
        "Nur {have} brauchbare Punkte, mindestens {need} sind nötig.", "केवल {have} उपयोगी बिंदु हैं, कम से कम {need} चाहिए।",
        "쓸 수 있는 점이 {have}개뿐이며 최소 {need}개가 필요합니다.", "可用的点只有 {have} 个，至少需要 {need} 个。",
        "可用的點只有 {have} 個，至少需要 {need} 個。"), (
        "点を増やしてください({need} 個以上)。", "Take more points ({need} or more).",
        "Nehmen Sie mehr Punkte auf ({need} oder mehr).", "और बिंदु लें ({need} या अधिक)।",
        "점을 늘리세요({need}개 이상).", "请增加点数（{need} 个或更多）。", "請增加點數（{need} 個或更多）。")),
    "points_too_sparse": ((
        "点と点の間が最大 {have} 度あいていて、{order} 個の山を見分けるには粗すぎます。",
        "Neighbouring points are up to {have} degrees apart, too coarse to tell {order} lobes.",
        "Benachbarte Punkte liegen bis zu {have} Grad auseinander, zu grob für {order} Wellen.",
        "पास-पास के बिंदुओं में {have} डिग्री तक का अंतर है, जो {order} उभार पहचानने के लिए बहुत मोटा है।",
        "이웃한 점의 간격이 최대 {have}도로, 봉우리 {order}개를 구별하기에는 너무 성깁니다.",
        "相邻点最大相隔 {have} 度，过于稀疏，无法分辨 {order} 个波峰。",
        "相鄰點最大相隔 {have} 度，過於稀疏，無法分辨 {order} 個波峰。"), (
        "点の間隔を {need} 度より細かくしてください。", "Take points less than {need} degrees apart.",
        "Nehmen Sie Punkte im Abstand von weniger als {need} Grad auf.", "बिंदु {need} डिग्री से कम दूरी पर लें।",
        "점의 간격을 {need}도보다 좁게 하세요.", "请让点的间隔小于 {need} 度。", "請讓點的間隔小於 {need} 度。")),
    "uneven_points": ((
        "点の間隔がそろっていません({smallest}〜{largest} 度)。",
        "The points are unevenly spaced ({smallest} to {largest} degrees).",
        "Die Punkte sind ungleich verteilt ({smallest} bis {largest} Grad).",
        "बिंदुओं की दूरी एक-सी नहीं है ({smallest} से {largest} डिग्री)।",
        "점의 간격이 고르지 않습니다({smallest}~{largest}도).",
        "点的间隔不均匀（{smallest} 至 {largest} 度）。", "點的間隔不均勻（{smallest} 至 {largest} 度）。"), (
        "同じ角度の間隔で点を取ってください。", "Take the points at even angles.",
        "Nehmen Sie die Punkte in gleichen Winkelabständen auf.", "बिंदु बराबर कोणों पर लें।",
        "같은 각도 간격으로 점을 취하세요.", "请按相等的角度间隔取点。", "請按相等的角度間隔取點。")),
    "below_noise": ((
        "形のずれは {measured} px で、測定のばらつきだけでも出る大きさ({limit} px)を超えていません。",
        "The deviation of {measured} px is not above the limit of {limit} px set by the noise.",
        "Die Abweichung von {measured} px liegt nicht über der Rauschgrenze von {limit} px.",
        "{measured} px का विचलन शोर से तय {limit} px की सीमा से ऊपर नहीं है।",
        "형상의 편차 {measured} px가 잡음으로 정해지는 한계 {limit} px를 넘지 않습니다.",
        "形状偏差 {measured} px 未超过由噪声决定的界限 {limit} px。",
        "形狀偏差 {measured} px 未超過由雜訊決定的界限 {limit} px。"), _LESS_NOISE),
    "deviation_local": ((
        "形のずれは輪郭のごく一部だけにあります。残りの所のずれは、測定のばらつき({noise} px)と見分けられません。",
        "Only a small part of the outline deviates. The rest cannot be told from the noise ({noise} px).",
        "Nur ein kleiner Teil des Umrisses weicht ab. Der Rest ist vom Rauschen ({noise} px) nicht zu unterscheiden.",
        "रूपरेखा का केवल छोटा हिस्सा हटा हुआ है। बाकी शोर ({noise} px) से अलग नहीं दिखता।",
        "윤곽의 일부만 벗어나 있고 나머지는 잡음({noise} px)과 구별되지 않습니다.",
        "只有轮廓的一小部分有偏差，其余部分与噪声（{noise} px）无法区分。",
        "只有輪廓的一小部分有偏差，其餘部分與雜訊（{noise} px）無法區分。"), None),
    "lobes_near_noise": ((
        "{order} 個の山らしい形がありますが、高さが {measured} px と小さく、本当にあるとは言い切れません。",
        "The amplitude of {order} lobes, {measured} px, is too small to say whether they are there.",
        "Die Amplitude von {order} Wellen, {measured} px, ist zu klein, um zu sagen, ob es sie gibt.",
        "{order} उभारों का आयाम {measured} px इतना छोटा है कि उनके होने या न होने का पता नहीं चलता।",
        "봉우리 {order}개의 진폭 {measured} px가 작아 있는지 없는지 말할 수 없습니다.",
        "{order} 个波峰的振幅 {measured} px 太小，无法判断其有无。",
        "{order} 個波峰的振幅 {measured} px 太小，無法判斷其有無。"), _LESS_NOISE),
    "rival_lobes": ((
        "{first} 個の山と {second} 個の山が同じくらい強く、どちらとも言えません。",
        "{first} lobes and {second} lobes are about equally strong.",
        "{first} Wellen und {second} Wellen sind etwa gleich stark.",
        "{first} उभार और {second} उभार लगभग बराबर प्रबल हैं।",
        "봉우리 {first}개와 {second}개의 세기가 비슷합니다.",
        "{first} 个波峰与 {second} 个波峰强度相近。", "{first} 個波峰與 {second} 個波峰強度相近。"), None),
    # ---- 縁を探す測定 / measurements that look for edges
    "no_edge": ((
        "測る線 {total} 本のうち {count} 本で、明るさの境目(縁)が見つかりません。", "{count} of {total} measuring lines found no edge.",
        "{count} von {total} Messlinien fanden keine Kante.", "{total} में से {count} माप रेखाओं को किनारा नहीं मिला।",
        "측정선 {total}개 중 {count}개에서 에지를 찾지 못했습니다.", "{total} 条测量线中有 {count} 条没有找到边缘。",
        "{total} 條測量線中有 {count} 條沒有找到邊緣。"), None),
    "low_contrast": ((
        "明るさの差が下限({limit})より小さい縁が {count} か所あります。",
        "{count} edges are weaker than the contrast limit of {limit}.",
        "{count} Kanten liegen unter der Kontrastgrenze {limit}.", "{count} किनारे {limit} की कंट्रास्ट सीमा से कमज़ोर हैं।",
        "명암 차가 하한 {limit}보다 약한 에지가 {count}개 있습니다.", "有 {count} 个边缘弱于对比度下限 {limit}。",
        "有 {count} 個邊緣弱於對比度下限 {limit}。"), (
        "本物の縁なら、下限の threshold を下げてください。", "Lower threshold if these edges are real.",
        "Senken Sie threshold, wenn diese Kanten echt sind.", "यदि ये किनारे असली हैं तो threshold घटाएँ।",
        "실제 에지라면 threshold를 낮추세요.", "如果这些边缘是真的，请降低 threshold。", "如果這些邊緣是真的，請降低 threshold。")),
    "wrong_direction": ((
        "明るい側と暗い側が指定と逆の縁が {count} か所あります。", "{count} edges change between dark and bright the other way round.",
        "{count} Kanten wechseln in der anderen Richtung zwischen dunkel und hell.",
        "{count} किनारों में उजाले-अँधेरे की दिशा उलटी है।", "명암 방향이 지정과 반대인 에지가 {count}개 있습니다.",
        "有 {count} 个边缘的明暗方向与指定相反。", "有 {count} 個邊緣的明暗方向與指定相反。"), (
        "どちらの向きでもよければ、transition=\"all\" にしてください。", "Set transition=\"all\" if either direction will do.",
        "Setzen Sie transition=\"all\", wenn beide Richtungen gelten.", "यदि दोनों दिशाएँ चलेंगी तो transition=\"all\" रखें।",
        "어느 방향이든 괜찮다면 transition=\"all\"로 하세요.", "如果两个方向都可以，请设 transition=\"all\"。",
        "如果兩個方向都可以，請設 transition=\"all\"。")),
    "masked": ((
        "測らないと指定した範囲(マスク)に隠れて、測れない所が {count} か所あります。", "{count} places are hidden by the mask.",
        "{count} Stellen sind durch die Maske verdeckt.", "{count} जगहें मास्क से छिपी हैं।",
        "마스크에 가려 측정할 수 없는 곳이 {count}군데 있습니다.", "有 {count} 处被掩膜遮住。", "有 {count} 處被遮罩遮住。"), None),
    "uncertainty_too_large": ((
        "結果の {name} は、誤差の見込みが {measured} で、許した大きさ {limit} を超えています。",
        "The uncertainty of {name}, {measured}, is above the allowed {limit}.",
        "Die Unsicherheit von {name}, {measured}, liegt über den erlaubten {limit}.",
        "{name} की अनिश्चितता {measured} अनुमत {limit} से अधिक है।",
        "{name}의 불확도 {measured}가 허용값 {limit}을(를) 넘습니다.",
        "{name} 的不确定度 {measured} 超过允许值 {limit}。", "{name} 的不確定度 {measured} 超過允許值 {limit}。"), _LONGER),
    "uncertainty_from_noise": ((
        "結果の {name} は、誤差の見込みが {measured} で、許した大きさ {limit} を超えています。", "The expected error of {name}, {measured}, is above the allowed {limit}.",
        "Der zu erwartende Fehler von {name}, {measured}, liegt über den erlaubten {limit}.",
        "{name} की संभावित त्रुटि {measured} अनुमत {limit} से अधिक है।",
        "{name}의 예상 오차 {measured}가 허용값 {limit}을(를) 넘습니다.",
        "{name} 的预计误差 {measured} 超过允许值 {limit}。", "{name} 的預計誤差 {measured} 超過允許值 {limit}。"), _LESS_NOISE),
    "nearly_round": ((
        "ほとんど円(半径 {ra} px と {rb} px)なので、向きが決まりません。", "The shape is almost a circle ({ra} and {rb} px), so it has no clear direction.",
        "Die Form ist fast ein Kreis ({ra} und {rb} px) und hat daher keine klare Richtung.",
        "आकृति लगभग वृत्त है ({ra} और {rb} px), इसलिए उसकी कोई स्पष्ट दिशा नहीं है।",
        "거의 원({ra}, {rb} px)이라 방향이 정해지지 않습니다.",
        "形状几乎是圆（{ra} 和 {rb} px），因此没有明确的方向。", "形狀幾乎是圓（{ra} 和 {rb} px），因此沒有明確的方向。"), (
        "向きが要らなければ、円として教えてください。", "If the direction does not matter, teach it as a circle.",
        "Wenn die Richtung keine Rolle spielt, lernen Sie die Form als Kreis ein.",
        "यदि दिशा ज़रूरी नहीं है तो इसे वृत्त के रूप में सिखाएँ।", "방향이 필요 없으면 원으로 가르치세요.",
        "如果不需要方向，请按圆来示教。", "如果不需要方向，請按圓來示教。")),
    "short_arc": ((
        "見えている範囲が短く、形の大きさが 1 つに決まりません。", "The visible part is too short to fix the size of the shape.",
        "Der sichtbare Teil ist zu kurz, um die Größe der Form festzulegen.", "दिखने वाला हिस्सा आकृति का आकार तय करने के लिए छोटा है।",
        "보이는 부분이 짧아 형상의 크기를 정할 수 없습니다.", "可见部分太短，无法确定形状的大小。", "可見部分太短，無法確定形狀的大小。"), _LONGER),
    "fit_failed": ((
        "見つかった {have} 個の点には形を当てはめられません。", "No shape could be fitted to the {have} points found.",
        "An die {have} gefundenen Punkte ließ sich keine Form anpassen.", "मिले {have} बिंदुओं पर कोई आकृति फिट नहीं हुई।",
        "찾은 점 {have}개에 형상을 맞출 수 없습니다.", "无法对找到的 {have} 个点拟合形状。", "無法對找到的 {have} 個點擬合形狀。"), None),
    "rival_edge": ((
        "{count} か所で、同じくらい確からしい縁が近くにもう 1 本あり、どちらを選ぶかで寸法が変わります。",
        "At {count} places another edge is about as likely, and the choice changes the size.",
        "An {count} Stellen ist eine andere Kante etwa gleich wahrscheinlich, und die Wahl ändert das Maß.",
        "{count} जगहों पर दूसरा किनारा भी लगभग उतना ही संभव है, और चुनाव से माप बदलता है।",
        "{count}군데에서 다른 에지도 비슷하게 그럴듯하며, 어느 쪽을 고르는지에 따라 치수가 달라집니다.",
        "有 {count} 处另一条边缘的可能性相近，选择不同会改变尺寸。", "有 {count} 處另一條邊緣的可能性相近，選擇不同會改變尺寸。"), (
        "別の縁が入らないように、探す長さ measure_length を短くしてください。", "Shorten measure_length so that the other edge stays outside.",
        "Verkürzen Sie measure_length, sodass die andere Kante außerhalb liegt.",
        "measure_length छोटा करें ताकि दूसरा किनारा बाहर रहे।", "다른 에지가 들어오지 않도록 measure_length를 줄이세요.",
        "请缩短 measure_length，使另一条边缘落在范围之外。", "請縮短 measure_length，使另一條邊緣落在範圍之外。")),
    # ---- 曲がった線の幅 / widths along a curved line
    "near_edge": ((
        "すぐ近くに別の縁があるか、片側の縁が隠れていて、幅が確かでない所が {count} か所あります。",
        "At {count} places another edge is close by or one side is hidden.",
        "An {count} Stellen liegt eine andere Kante nahe oder eine Seite ist verdeckt.",
        "{count} जगहों पर पास में दूसरा किनारा है या एक ओर छिपी है।", "가까운 다른 에지가 있거나 한쪽이 가려진 곳이 {count}군데 있습니다.",
        "有 {count} 处附近有其他边缘或一侧被遮挡。", "有 {count} 處附近有其他邊緣或一側被遮擋。"), None),
    "out_of_frame": ((
        "絵の端からはみ出して測れない所が {count} か所あります。", "{count} places reach outside of the picture.",
        "{count} Stellen reichen über den Bildrand hinaus.", "{count} जगहें तस्वीर के बाहर जाती हैं।",
        "사진 밖으로 나가 측정할 수 없는 곳이 {count}군데 있습니다.", "有 {count} 处超出图像边缘。", "有 {count} 處超出影像邊緣。"), (
        "線の両側が絵の中に入るように撮ってください。", "Take the picture so that both sides of the line are inside.",
        "Nehmen Sie das Bild so auf, dass beide Seiten der Linie im Bild liegen.", "तस्वीर ऐसे लें कि रेखा के दोनों ओर भीतर आएँ।",
        "선의 양쪽이 사진 안에 들어오도록 찍으세요.", "请拍摄时让线的两侧都在图像内。", "請拍攝時讓線的兩側都在影像內。")),
    "no_direction": ((
        "中心線が折り返すなどして、向きが決まらない所が {count} か所あります。", "The centre line has no clear direction at {count} places.",
        "An {count} Stellen hat die Mittellinie keine klare Richtung.", "{count} जगहों पर मध्य रेखा की दिशा स्पष्ट नहीं है।",
        "중심선의 방향이 정해지지 않는 곳이 {count}군데 있습니다.", "中心线有 {count} 处方向不明确。", "中心線有 {count} 處方向不明確。"), None),
    "edge_jump": ((
        "縁の位置が急に跳ぶ所が {count} か所あります。", "The edge jumps at {count} places.", "Die Kante springt an {count} Stellen.",
        "{count} जगहों पर किनारा अचानक खिसकता है।", "에지 위치가 갑자기 바뀌는 곳이 {count}군데 있습니다.",
        "边缘位置有 {count} 处突变。", "邊緣位置有 {count} 處突變。"), None),
    "too_blurred": ((
        "絵のぼけに比べて線が細く、両側の縁が混ざって見える所が {count} か所あります。",
        "At {count} places the line is so narrow for the blur that its two edges mix.",
        "An {count} Stellen ist die Linie für die Unschärfe so schmal, dass sich ihre Kanten mischen.",
        "{count} जगहों पर धुंधलेपन के मुकाबले रेखा इतनी पतली है कि दोनों किनारे मिल जाते हैं।",
        "흐림에 비해 폭이 좁아 양쪽 에지가 섞이는 곳이 {count}군데 있습니다.",
        "有 {count} 处线宽相对模糊过窄，两侧边缘混在一起。", "有 {count} 處線寬相對模糊過窄，兩側邊緣混在一起。"), None),
    "dip_inside": ((
        "線の内側に、明るさの違う筋がある所が {count} か所あります。", "A streak of different brightness lies inside of the line at {count} places.",
        "An {count} Stellen liegt ein Streifen anderer Helligkeit in der Linie.", "{count} जगहों पर रेखा के भीतर अलग चमक की धारी है।",
        "선 안쪽에 밝기가 다른 줄이 있는 곳이 {count}군데 있습니다.", "线内有 {count} 处亮度不同的条纹。", "線內有 {count} 處亮度不同的條紋。"), None),
    "uneven_light": ((
        "照明のむらで縁の位置が確かでない所が {count} か所あります。", "Uneven light makes the edge uncertain at {count} places.",
        "Ungleichmäßiges Licht macht die Kante an {count} Stellen unsicher.", "असमान रोशनी से {count} जगहों पर किनारा अनिश्चित है।",
        "조명이 고르지 않아 에지가 불확실한 곳이 {count}군데 있습니다.", "光照不均使 {count} 处边缘不确定。",
        "光照不均使 {count} 處邊緣不確定。"), None),
    "crossing": ((
        "線が別の線か自分自身と重なる所が {count} か所あります。", "The line meets another line or itself at {count} places.",
        "Die Linie trifft an {count} Stellen auf eine andere Linie oder sich selbst.", "{count} जगहों पर रेखा किसी दूसरी रेखा या स्वयं से मिलती है।",
        "선이 다른 선이나 자신과 겹치는 곳이 {count}군데 있습니다.", "线有 {count} 处与其他线或自身重叠。", "線有 {count} 處與其他線或自身重疊。"), None),
    "tight_bend": ((
        "線の太さに比べて曲がりが急で、幅を 1 つに決められない所が {count} か所あります。", "The bend is too tight for one width at {count} places.",
        "An {count} Stellen ist die Biegung für eine eindeutige Breite zu eng.", "{count} जगहों पर मोड़ इतना तीखा है कि एक चौड़ाई तय नहीं होती।",
        "굽이가 급해 폭을 하나로 정할 수 없는 곳이 {count}군데 있습니다.", "有 {count} 处弯曲过急，无法确定唯一宽度。",
        "有 {count} 處彎曲過急，無法確定唯一寬度。"), None),
    "step_too_coarse": ((
        "測る間隔 {step} px が、見分けられる一番短い変化 {length} px より粗いです。",
        "The step of {step} px is coarser than the shortest change that can be seen, {length} px.",
        "Der Schritt von {step} px ist gröber als die kürzeste sichtbare Änderung von {length} px.",
        "{step} px का क़दम दिख सकने वाले सबसे छोटे बदलाव {length} px से मोटा है।",
        "측정 간격 {step} px가 구별할 수 있는 가장 짧은 변화 {length} px보다 성깁니다.",
        "步长 {step} px 大于可分辨的最短变化 {length} px。", "步長 {step} px 大於可分辨的最短變化 {length} px。"), (
        "step を {length} px より小さくしてください。", "Set step to less than {length} px.", "Setzen Sie step auf weniger als {length} px.",
        "step को {length} px से कम रखें।", "step을 {length} px보다 작게 하세요.", "请将 step 设为小于 {length} px。",
        "請將 step 設為小於 {length} px。")),
    "path_too_short": ((
        "測った線の長さは {length} px で、見分けられる一番短い変化 {need} px より短いです。", "The measured line is {length} px long, shorter than the shortest change that can be seen, {need} px.",
        "Die gemessene Linie ist {length} px lang, kürzer als die kürzeste sichtbare Änderung von {need} px.",
        "मापी गई रेखा {length} px लंबी है, जो दिख सकने वाले सबसे छोटे बदलाव {need} px से छोटी है।",
        "측정한 선의 길이 {length} px가 구별할 수 있는 가장 짧은 변화 {need} px보다 짧습니다.",
        "测量的线长 {length} px，短于可分辨的最短变化 {need} px。", "測量的線長 {length} px，短於可分辨的最短變化 {need} px。"), (
        "中心線を {need} px より長く引いてください。", "Draw the centre line longer than {need} px.", "Ziehen Sie die Mittellinie länger als {need} px.",
        "मध्य रेखा {need} px से लंबी खींचें।", "중심선을 {need} px보다 길게 그으세요.",
        "请把中心线画得长于 {need} px。", "請把中心線畫得長於 {need} px。")),
    "between_stations": ((
        "測った所と所の間に、もっと細いか太い所が無いと言い切れません。",
        "A narrower or wider place between the measured ones cannot be ruled out.",
        "Eine schmalere oder breitere Stelle zwischen den gemessenen lässt sich nicht ausschließen.",
        "मापी गई जगहों के बीच और पतली या चौड़ी जगह को नकारा नहीं जा सकता।",
        "측정한 곳 사이에 더 좁거나 넓은 곳이 없다고 단정할 수 없습니다.",
        "无法排除测量位置之间存在更窄或更宽之处。", "無法排除測量位置之間存在更窄或更寬之處。"), None),
    # ---- 部品を探す / finding parts
    "no_match": ((
        "教えた形に十分合う所が見つかりません(一番近い所の一致度は {score}。完全に合うと 1)。",
        "No place fits the taught shape well enough (best agreement {score}).",
        "Keine Stelle passt gut genug zur eingelernten Form (beste Übereinstimmung {score}).",
        "सिखाई गई आकृति से पर्याप्त मेल खाती कोई जगह नहीं मिली (सर्वोत्तम मेल {score})।",
        "가르친 형상에 충분히 맞는 곳이 없습니다(가장 높은 일치도 {score}).",
        "没有找到与示教形状足够吻合的位置（最佳一致度 {score}）。", "沒有找到與示教形狀足夠吻合的位置（最佳一致度 {score}）。"), None),
    "taught_edge_unseen": ((
        "教えた縁のうち {count} か所が見えていません。", "{count} stretches of the taught edges were not seen.",
        "{count} Abschnitte der eingelernten Kanten waren nicht zu sehen.", "सिखाए गए किनारों के {count} हिस्से नहीं दिखे।",
        "가르친 에지 중 {count}군데가 보이지 않습니다.", "示教边缘中有 {count} 段没有看到。", "示教邊緣中有 {count} 段沒有看到。"), None),
    "taught_edge_faint": ((
        "教えた縁のうち {count} か所が、教えた時より薄く見えています。", "{count} stretches of the taught edges are fainter than when taught.",
        "{count} Abschnitte der eingelernten Kanten sind schwächer als beim Einlernen.", "सिखाए गए किनारों के {count} हिस्से सिखाते समय से फीके हैं।",
        "가르친 에지 중 {count}군데가 가르칠 때보다 흐립니다.", "示教边缘中有 {count} 段比示教时更淡。", "示教邊緣中有 {count} 段比示教時更淡。"), None),
    "bend_unproven": ((
        "曲がり方を確かめられる縁が足りない所があるか、曲がりが許した限度に近いです。",
        "Some of the bend has no edges to check it, or it is close to the allowed limit.",
        "Ein Teil der Biegung ist nicht durch Kanten belegt, oder sie liegt nahe an der erlaubten Grenze.",
        "मोड़ के कुछ हिस्से को जाँचने वाले किनारे नहीं हैं, या वह अनुमत सीमा के पास है।",
        "굽은 정도를 확인할 에지가 부족한 곳이 있거나 허용 한계에 가깝습니다.",
        "部分弯曲缺少可供核对的边缘，或已接近允许的上限。", "部分彎曲缺少可供核對的邊緣，或已接近允許的上限。"), None),
    "rival_pose": ((
        "向きを変えても同じくらい合うので、向きを 1 つに決められません。", "Another angle fits about as well.", "Ein anderer Winkel passt etwa gleich gut.",
        "दूसरा कोण भी लगभग उतना ही मेल खाता है।", "다른 각도도 비슷하게 맞습니다.", "另一个角度也同样吻合。", "另一個角度也同樣吻合。"), None),
    # ---- 縁の位置 / edge positions
    "no_contour": ((
        "明るさの境目(縁)が見つかりません。しきい値を超える変化がありません。", "No edge is above the threshold.", "Keine Kante liegt über der Schwelle.",
        "कोई किनारा सीमा से ऊपर नहीं है।", "문턱값을 넘는 에지가 없습니다.", "没有超过阈值的边缘。", "沒有超過閾值的邊緣。"), None),
    "points_at_border": ((
        "{total} 点のうち {count} 点が絵の端に近く、縁の両側が見えません。",
        "{count} of {total} points are near the border, where one side of the edge is not visible.",
        "{count} von {total} Punkten liegen nahe am Rand, wo eine Seite der Kante fehlt.",
        "{total} में से {count} बिंदु किनारे के पास हैं, जहाँ एक ओर नहीं दिखती।",
        "점 {total}개 중 {count}개가 사진 가장자리에 가까워 에지의 양쪽이 보이지 않습니다.",
        "{total} 个点中有 {count} 个靠近图像边缘，看不到边缘两侧。", "{total} 個點中有 {count} 個靠近影像邊緣，看不到邊緣兩側。"), None),
    "points_in_noise": ((
        "{total} 点のうち {count} 点は、絵のざらつきに比べて縁が弱すぎます。", "At {count} of {total} points the edge is too weak for the noise.",
        "An {count} von {total} Punkten ist die Kante für das Rauschen zu schwach.", "{total} में से {count} बिंदुओं पर शोर के मुकाबले किनारा कमज़ोर है।",
        "점 {total}개 중 {count}개는 잡음에 비해 에지가 약합니다.", "{total} 个点中有 {count} 个的边缘相对噪声过弱。",
        "{total} 個點中有 {count} 個的邊緣相對雜訊過弱。"), _LESS_NOISE),
    "step_not_fitted": ((
        "{total} 点のうち {count} 点は、縁の形が単純な段差と違います(別の縁が近い、曲がっている、白や黒につぶれているなど)。この点の位置は粗い方法で出しています。",
        "{count} of {total} points do not look like one clean step (edges close together, bent or saturated). Their position comes from the coarser method.",
        "{count} von {total} Punkten gleichen keiner einzelnen sauberen Stufe (nahe, gekrümmte oder übersteuerte Kanten). Ihre Lage stammt aus dem gröberen Verfahren.",
        "{total} में से {count} बिंदु एक साफ़ सीढ़ी जैसे नहीं हैं (पास-पास, मुड़े या संतृप्त किनारे)। उनकी स्थिति मोटी विधि से है।",
        "점 {total}개 중 {count}개는 하나의 깨끗한 단차 모양이 아닙니다(에지가 가깝거나 굽거나 포화됨). 위치는 더 거친 방법으로 구했습니다.",
        "{total} 个点中有 {count} 个不像单一清晰的阶跃（边缘相邻、弯曲或饱和），其位置由较粗的方法得出。",
        "{total} 個點中有 {count} 個不像單一清晰的階躍（邊緣相鄰、彎曲或飽和），其位置由較粗的方法得出。"), None),
    "error_unknown": ((
        "{total} 点のうち {count} 点は、位置の誤差を見積もれません。", "The position error of {count} of {total} points cannot be estimated.",
        "Der Lagefehler von {count} von {total} Punkten lässt sich nicht abschätzen.", "{total} में से {count} बिंदुओं की स्थिति की त्रुटि का अनुमान नहीं लगता।",
        "점 {total}개 중 {count}개는 위치 오차를 추정할 수 없습니다.", "{total} 个点中有 {count} 个无法估计位置误差。",
        "{total} 個點中有 {count} 個無法估計位置誤差。"), None),
    # ---- 面の接触と漏れ / contact and leaks
    "iteration_limit": ((
        "答えが落ち着く前に、計算が上限の {iterations} 回で止まりました。", "The calculation stopped at its limit of {iterations} steps before converging.",
        "Die Rechnung endete an der Grenze von {iterations} Schritten, ohne zu konvergieren.",
        "गणना {iterations} चरणों की सीमा पर रुक गई और अभी अभिसरित नहीं हुई।", "계산이 상한 {iterations}회에서 멈춰 아직 수렴하지 않았습니다.",
        "计算在 {iterations} 次的上限处停止，尚未收敛。", "計算在 {iterations} 次的上限處停止，尚未收斂。"), (
        "計算の回数の上限 max_iter を大きくしてください。", "Raise max_iter.", "Erhöhen Sie max_iter.", "max_iter बढ़ाएँ।",
        "max_iter를 늘리세요.", "请增大 max_iter。", "請增大 max_iter。")),
    "not_converged": ((
        "計算が {iterations} 回で止まり、答えが落ち着きませんでした。", "The calculation stopped after {iterations} steps without converging.",
        "Die Rechnung endete nach {iterations} Schritten ohne Konvergenz.", "गणना {iterations} चरणों के बाद बिना अभिसरण रुक गई।",
        "계산이 {iterations}회에서 멈췄고 수렴하지 않았습니다.", "计算在 {iterations} 次后停止，没有收敛。",
        "計算在 {iterations} 次後停止，沒有收斂。"), (
        "許すずれ tol が計算の細かさより小さすぎます。大きくしてください。", "Raise tol. It is finer than the arithmetic can reach.",
        "Erhöhen Sie tol. Der Wert ist feiner als die Rechengenauigkeit.", "tol बढ़ाएँ। यह गणना की सटीकता से भी महीन है।",
        "tol을 늘리세요. 계산 정밀도보다 작습니다.", "请增大 tol，它小于计算所能达到的精度。", "請增大 tol，它小於計算所能達到的精度。")),
    "contact_only_at_border": ((
        "渡した範囲の端でしか触れていないので、範囲の取り方ですき間が変わります。", "The faces touch only at the border of the map, so the gap depends on the crop.",
        "Die Flächen berühren sich nur am Rand der Karte, daher hängt der Spalt vom Ausschnitt ab.",
        "सतहें केवल नक्शे के किनारे पर छूती हैं, इसलिए अंतर काटने के ढंग पर निर्भर है।", "맞닿은 곳이 지도의 가장자리뿐이라 틈이 잘라낸 범위에 따라 달라집니다.",
        "两面只在图的边缘接触，间隙取决于裁剪范围。", "兩面只在圖的邊緣接觸，間隙取決於裁切範圍。"), None),
    "leak_in_noise": ((
        "通り道の一番狭いすき間は {throat_mm} mm で、高さの測定のばらつきだけでも出る大きさ({limit_mm} mm)を超えていません。",
        "The tightest gap of the path, {throat_mm} mm, is not above the limit of {limit_mm} mm set by the height noise.",
        "Der engste Spalt des Weges, {throat_mm} mm, liegt nicht über der Grenze von {limit_mm} mm aus dem Höhenrauschen.",
        "रास्ते का सबसे संकरा अंतर {throat_mm} mm ऊँचाई के शोर से तय {limit_mm} mm की सीमा से ऊपर नहीं है।",
        "통로의 가장 좁은 틈 {throat_mm} mm가 높이 잡음으로 정해지는 한계 {limit_mm} mm를 넘지 않습니다.",
        "通道最窄间隙 {throat_mm} mm 未超过由高度噪声决定的界限 {limit_mm} mm。",
        "通道最窄間隙 {throat_mm} mm 未超過由高度雜訊決定的界限 {limit_mm} mm。"), _LESS_HEIGHT_NOISE),
    "leak_too_narrow": ((
        "通り道らしい所はありますが、端から端まで {limit_mm} mm(測った点 2 つぶん)の幅があると確かめられません。",
        "There is a possible path, but it is not at least {limit_mm} mm wide (two measured points) all the way through.",
        "Es gibt einen möglichen Weg, aber er ist nicht durchgehend mindestens {limit_mm} mm breit (zwei Messpunkte).",
        "एक संभावित रास्ता है, पर वह पूरी लंबाई में कम से कम {limit_mm} mm (दो मापे गए बिंदु) चौड़ा नहीं है।",
        "통로로 보이는 곳이 있지만 끝에서 끝까지 {limit_mm} mm(측정점 2개)의 폭이 있는지 확인되지 않습니다.",
        "存在疑似通道，但无法确认其全程宽度达到 {limit_mm} mm（两个测量点）。",
        "存在疑似通道，但無法確認其全程寬度達到 {limit_mm} mm（兩個測量點）。"), (
        "{target_mm} mm 以下の間隔で測り直してください。それでも決まらない場合があります。",
        "Measure again at a pitch of {target_mm} mm or finer. The answer may still stay open.",
        "Messen Sie erneut mit einem Abstand von höchstens {target_mm} mm. Die Antwort kann trotzdem offen bleiben.",
        "{target_mm} mm या उससे महीन दूरी पर फिर मापें। फिर भी उत्तर अनिर्णीत रह सकता है।",
        "{target_mm} mm 이하의 간격으로 다시 측정하세요. 그래도 정해지지 않을 수 있습니다.",
        "请以 {target_mm} mm 或更小的间距重新测量，结果仍可能无法确定。", "請以 {target_mm} mm 或更小的間距重新測量，結果仍可能無法確定。")),
    "leak_narrow_and_shallow": ((
        "通り道らしい所の幅が {width_limit_mm} mm に足りません。すき間も {throat_mm} mm で、高さの測定のばらつきだけでも出る大きさ({limit_mm} mm)を超えていません。",
        "The possible path is narrower than {width_limit_mm} mm, and its gap of {throat_mm} mm is not above the noise limit of {limit_mm} mm.",
        "Der mögliche Weg ist schmaler als {width_limit_mm} mm, und sein Spalt von {throat_mm} mm liegt nicht über der Rauschgrenze von {limit_mm} mm.",
        "संभावित रास्ता {width_limit_mm} mm से संकरा है, और उसका {throat_mm} mm का अंतर शोर की सीमा {limit_mm} mm से ऊपर नहीं है।",
        "통로로 보이는 곳의 폭이 {width_limit_mm} mm에 못 미치고 틈 {throat_mm} mm도 잡음 한계 {limit_mm} mm를 넘지 않습니다.",
        "疑似通道宽度不足 {width_limit_mm} mm，间隙 {throat_mm} mm 也未超过噪声界限 {limit_mm} mm。",
        "疑似通道寬度不足 {width_limit_mm} mm，間隙 {throat_mm} mm 也未超過雜訊界限 {limit_mm} mm。"), None),
    "barrier_in_noise": ((
        "ふさいでいる所の押し付けが弱く、高さの測定が {noise_mm} mm ずれていれば、開いているかもしれません。",
        "The closed line is pressed too lightly. A height noise of {noise_mm} mm could open it.",
        "Die geschlossene Linie ist zu schwach gepresst. Ein Höhenrauschen von {noise_mm} mm könnte sie öffnen.",
        "बंद रेखा पर दबाव कम है। {noise_mm} mm का ऊँचाई शोर उसे खोल सकता है।", "막고 있는 곳의 누름이 약해 높이 잡음 {noise_mm} mm로 열릴 수 있습니다.",
        "封闭处压得不够紧，{noise_mm} mm 的高度噪声就可能使其打开。", "封閉處壓得不夠緊，{noise_mm} mm 的高度雜訊就可能使其打開。"), _LESS_HEIGHT_NOISE),
    "barrier_incomplete": ((
        "通り道は見つからず、ふさがっているとも確かめられません。", "No path was found, and a complete closed line could not be confirmed either.",
        "Kein Weg wurde gefunden, eine durchgehend geschlossene Linie ließ sich aber auch nicht bestätigen.",
        "कोई रास्ता नहीं मिला, और पूरी तरह बंद होने की पुष्टि भी नहीं हुई।", "통로를 찾지 못했지만 완전히 막혔는지도 확인할 수 없습니다.",
        "没有找到通道，也无法确认完全封闭。", "沒有找到通道，也無法確認完全封閉。"), None),
    # ---- 照明の選定 / choice of a light
    "only_one_light": ((
        "照明が 1 つだけなので、比べられません。",
        "There is only one light, so there is nothing to compare.",
        "Es gibt nur eine Beleuchtung, also nichts zu vergleichen.",
        "केवल एक प्रकाश है, इसलिए तुलना नहीं हो सकती।",
        "조명이 하나뿐이라 비교할 수 없습니다.",
        "只有一种照明，无法比较。",
        "只有一種照明，無法比較。"), (
        "比べる照明を 2 つ以上渡してください。",
        "Pass two or more lights.",
        "Geben Sie zwei oder mehr Beleuchtungen an.",
        "दो या अधिक प्रकाश दें।",
        "조명을 두 개 이상 넘기세요.",
        "请传入两种或更多照明。",
        "請傳入兩種或更多照明。")),
    "lights_tie": ((
        "{first} と {second} では、傷の見えやすさが同じです。",
        "{first} and {second} show the groove equally well.",
        "{first} und {second} zeigen die Kerbe gleich gut.",
        "{first} और {second} में खरोंच बराबर दिखती है।",
        "{first}와 {second}에서 흠집이 똑같이 잘 보입니다.",
        "{first} 与 {second} 下划痕同样明显。",
        "{first} 與 {second} 下刮痕同樣明顯。"), None),
    "checks_disabled": ((
        "1 位が確かかを調べる計算を切ってあります。",
        "The checks of first place are switched off.",
        "Die Prüfung des ersten Platzes ist abgeschaltet.",
        "पहले स्थान की जाँच बंद है।",
        "1위가 확실한지 확인하는 계산이 꺼져 있습니다.",
        "对第一名的核对已关闭。",
        "對第一名的核對已關閉。"), (
        "check_size=True にしてください。",
        "Set check_size=True.",
        "Setzen Sie check_size=True.",
        "check_size=True रखें।",
        "check_size=True로 하세요.",
        "请设 check_size=True。",
        "請設 check_size=True。")),
    "finer_check_too_large": ((
        "もっと細かく計算して確かめるには点が多すぎます({points} 点、上限 {limit} 点)。",
        "The finer check needs too many points ({points}, the limit is {limit}).",
        "Die feinere Prüfung braucht zu viele Punkte ({points}, Grenze {limit}).",
        "और महीन जाँच के लिए बहुत अधिक बिंदु चाहिए ({points}, सीमा {limit})।",
        "더 촘촘히 확인하기에는 점이 너무 많습니다({points}개, 상한 {limit}개).",
        "更精细的核对需要的点太多（{points}，上限 {limit}）。",
        "更精細的核對需要的點太多（{points}，上限 {limit}）。"), (
        "supersample を {supersample} より小さくするか、傷の周りだけを切り出してください。",
        "Set supersample below {supersample}, or crop the part around the groove.",
        "Setzen Sie supersample unter {supersample} oder schneiden Sie den Bereich um die Kerbe aus.",
        "supersample को {supersample} से कम रखें या खरोंच के आसपास का हिस्सा काटें।",
        "supersample을 {supersample}보다 작게 하거나 흠집 주변만 잘라 내세요.",
        "请将 supersample 设为小于 {supersample}，或只裁剪划痕周围。",
        "請將 supersample 設為小於 {supersample}，或只裁切刮痕周圍。")),
    "light_order_noise": ((
        "カメラのざらつきが 2 倍になると、{first} が 1 位でなくなるか、同点になります。",
        "With twice the camera noise {first} loses first place or ties.",
        "Bei doppeltem Kamerarauschen verliert {first} den ersten Platz oder liegt gleichauf.",
        "कैमरे का शोर दोगुना होने पर {first} पहले स्थान पर नहीं रहता या बराबरी हो जाती है।",
        "카메라 잡음이 두 배가 되면 {first}가 1위가 아니거나 동점이 됩니다.",
        "相机噪声加倍时，{first} 不再是第一或出现并列。",
        "相機雜訊加倍時，{first} 不再是第一或出現並列。"), (
        "ざらつきの小さい撮り方にして、その値を noise に渡してください(今は {noise})。",
        "Use a camera setting with less noise and pass its value as noise (now {noise}).",
        "Nehmen Sie mit weniger Rauschen auf und geben Sie den Wert als noise an (jetzt {noise}).",
        "कम शोर वाली सेटिंग से तस्वीर लें और उसका मान noise में दें (अभी {noise})।",
        "잡음이 적은 촬영 조건으로 바꾸고 그 값을 noise로 넘기세요(지금 {noise}).",
        "请改用噪声更小的拍摄条件，并把其值传给 noise（现为 {noise}）。",
        "請改用雜訊更小的拍攝條件，並把其值傳給 noise（現為 {noise}）。")),
    "light_order_direction": ((
        "調べた向きの間の傷では、{first} が 1 位でなくなるか、同点になります。",
        "For groove directions between the tested ones {first} loses first place or ties.",
        "Für Kerbenrichtungen zwischen den geprüften verliert {first} den ersten Platz oder liegt gleichauf.",
        "जाँची गई दिशाओं के बीच की खरोंच पर {first} पहले स्थान पर नहीं रहता या बराबरी हो जाती है।",
        "조사한 방향 사이의 흠집에서는 {first}가 1위가 아니거나 동점이 됩니다.",
        "对于介于已测方向之间的划痕，{first} 不再是第一或出现并列。",
        "對於介於已測方向之間的刮痕，{first} 不再是第一或出現並列。"), (
        "調べる向きの数 n_angles を増やすか、傷の向きが分かるなら angle_deg に渡してください。",
        "Raise n_angles, or pass angle_deg if the direction is known.",
        "Erhöhen Sie n_angles oder geben Sie angle_deg an, wenn die Richtung bekannt ist.",
        "n_angles बढ़ाएँ, या दिशा ज्ञात हो तो angle_deg दें।",
        "조사할 방향의 수 n_angles를 늘리거나, 방향을 알면 angle_deg로 넘기세요.",
        "请增大 n_angles；若已知划痕方向，请传入 angle_deg。",
        "請增大 n_angles；若已知刮痕方向，請傳入 angle_deg。")),
    "light_order_finer": ((
        "もっと細かく計算すると、{first} が 1 位でなくなるか、同点になります。",
        "In a finer calculation {first} loses first place or ties.",
        "In einer feineren Rechnung verliert {first} den ersten Platz oder liegt gleichauf.",
        "और महीन गणना में {first} पहले स्थान पर नहीं रहता या बराबरी हो जाती है।",
        "더 촘촘히 계산하면 {first}가 1위가 아니거나 동점이 됩니다.",
        "更精细地计算时，{first} 不再是第一或出现并列。",
        "更精細地計算時，{first} 不再是第一或出現並列。"), (
        "計算の細かさ supersample を大きくしてください。",
        "Raise supersample.",
        "Erhöhen Sie supersample.",
        "supersample बढ़ाएँ।",
        "supersample을 늘리세요.",
        "请增大 supersample。",
        "請增大 supersample。")),
    "reflection_too_narrow": ((
        "{lights} の光の反射が細すぎて、傷がどう見えるかを計算しきれません。",
        "The reflection of {lights} is too narrow to calculate how the groove looks.",
        "Die Reflexion von {lights} ist zu schmal, um das Bild der Kerbe zu berechnen.",
        "{lights} का प्रतिबिंब इतना पतला है कि खरोंच कैसी दिखेगी, यह गिना नहीं जा सकता।",
        "{lights}의 반사가 너무 가늘어 흠집이 어떻게 보이는지 계산할 수 없습니다.",
        "{lights} 的反射太细，无法算出划痕的样子。",
        "{lights} 的反射太細，無法算出刮痕的樣子。"), (
        "照明を部品からもっと離してください。",
        "Move the light farther away from the part.",
        "Rücken Sie die Beleuchtung weiter vom Teil weg.",
        "प्रकाश को पुर्ज़े से और दूर रखें।",
        "조명을 부품에서 더 멀리 두세요.",
        "请让照明离零件更远。",
        "請讓照明離零件更遠。")),
    "light_lead_unclear": ((
        "{first} と {lights} の差が、計算の誤差の見込みより小さいです。",
        "The difference between {first} and {lights} is smaller than the estimated error of the calculation.",
        "Der Abstand zwischen {first} und {lights} ist kleiner als der geschätzte Rechenfehler.",
        "{first} और {lights} का अंतर गणना की अनुमानित त्रुटि से छोटा है।",
        "{first}와 {lights}의 차이가 계산의 예상 오차보다 작습니다.",
        "{first} 与 {lights} 的差小于计算的预计误差。",
        "{first} 與 {lights} 的差小於計算的預計誤差。"), (
        "計算の細かさ supersample を大きくしてください。",
        "Raise supersample.",
        "Erhöhen Sie supersample.",
        "supersample बढ़ाएँ।",
        "supersample을 늘리세요.",
        "请增大 supersample。",
        "請增大 supersample。")),
    "light_lead_below_error": ((
        "1 位の {first} と 2 位の {second} の得点の差は {margin} で、誤差の見込み {error} を超えていません。",
        "The lead of {first} over {second} is {margin}, not above the estimated error of {error}.",
        "Der Vorsprung von {first} vor {second} ist {margin} und liegt nicht über dem geschätzten Fehler {error}.",
        "{second} पर {first} की बढ़त {margin} है, जो अनुमानित त्रुटि {error} से अधिक नहीं है।",
        "1위 {first}와 2위 {second}의 점수 차이는 {margin}로 예상 오차 {error}를 넘지 않습니다.",
        "{first} 领先 {second} 的分数为 {margin}，未超过预计误差 {error}。",
        "{first} 領先 {second} 的分數為 {margin}，未超過預計誤差 {error}。"), (
        "計算の細かさ supersample を大きくしてください。傷の向きが不明なら、調べる向きの数 n_angles も増やしてください。",
        "Raise supersample. If the groove direction is unknown, raise n_angles too.",
        "Erhöhen Sie supersample. Ist die Kerbenrichtung unbekannt, erhöhen Sie auch n_angles.",
        "supersample बढ़ाएँ। खरोंच की दिशा अज्ञात हो तो n_angles भी बढ़ाएँ।",
        "supersample을 늘리세요. 흠집의 방향을 모르면 n_angles도 늘리세요.",
        "请增大 supersample。若划痕方向未知，也请增大 n_angles。",
        "請增大 supersample。若刮痕方向未知，也請增大 n_angles。")),
    "size_check_impossible": ((
        "傷の寸法を 1 割変えて確かめる {total} 通りのうち {count} 通りは、傷が 2 画素より細くなるか、範囲からはみ出すため計算できません。",
        "{count} of the {total} trials with a dimension changed by 10% are impossible, because the groove becomes narrower than 2 pixels or leaves the map.",
        "{count} von {total} Versuchen mit um 10 % geänderten Maßen sind nicht möglich, weil die Kerbe schmaler als 2 Pixel wird oder aus der Karte ragt.",
        "माप 10% बदलने की {total} में से {count} जाँचें संभव नहीं, क्योंकि खरोंच 2 पिक्सेल से पतली हो जाती है या नक्शे से बाहर जाती है।",
        "흠집 치수를 10% 바꾸는 {total}가지 중 {count}가지는 흠집이 2화소보다 가늘어지거나 범위를 벗어나 계산할 수 없습니다.",
        "将划痕尺寸改变 10% 的 {total} 种情况中有 {count} 种无法计算，因为划痕会窄于 2 个像素或超出范围。",
        "將刮痕尺寸改變 10% 的 {total} 種情況中有 {count} 種無法計算，因為刮痕會窄於 2 個像素或超出範圍。"), (
        "もっと細かい画素の高さを渡すか、傷の周りを広く取ってください。",
        "Pass heights with finer pixels, or a wider part around the groove.",
        "Geben Sie Höhen mit feineren Pixeln oder einen größeren Bereich um die Kerbe an.",
        "और महीन पिक्सेल वाली ऊँचाइयाँ या खरोंच के आसपास का बड़ा हिस्सा दें।",
        "더 촘촘한 화소의 높이를 넘기거나 흠집 주변을 넓게 잡으세요.",
        "请提供像素更细的高度，或扩大划痕周围的范围。",
        "請提供像素更細的高度，或擴大刮痕周圍的範圍。")),
    "light_order_size": ((
        "傷の寸法を 1 割変えると、{total} 通りのうち {count} 通りで {first} が 1 位でなくなるか、同点になります。",
        "With a dimension changed by 10%, {first} loses first place or ties in {count} of {total} trials.",
        "Bei um 10 % geänderten Maßen verliert {first} in {count} von {total} Versuchen den ersten Platz oder liegt gleichauf.",
        "माप 10% बदलने पर {total} में से {count} जाँचों में {first} पहले स्थान पर नहीं रहता या बराबरी हो जाती है।",
        "흠집 치수를 10% 바꾸면 {total}가지 중 {count}가지에서 {first}가 1위가 아니거나 동점이 됩니다.",
        "划痕尺寸改变 10% 时，{total} 种情况中有 {count} 种 {first} 不再是第一或出现并列。",
        "刮痕尺寸改變 10% 時，{total} 種情況中有 {count} 種 {first} 不再是第一或出現並列。"), None),
    "part_mostly_dark": ((
        "{lights} では、傷の無い面の半分以上に光が当たらず、明るさの基準を決められません。",
        "With {lights} at least half of the plain surface is dark, so the exposure cannot be set.",
        "Mit {lights} ist mindestens die Hälfte der unbeschädigten Fläche dunkel, daher lässt sich die Belichtung nicht festlegen.",
        "{lights} में बिना खरोंच वाली सतह का कम से कम आधा भाग अँधेरा है, इसलिए एक्सपोज़र तय नहीं हो सकता।",
        "{lights}에서는 흠집 없는 면의 절반 이상이 어두워 노출을 정할 수 없습니다.",
        "使用 {lights} 时，完好表面至少有一半是暗的，无法确定曝光。",
        "使用 {lights} 時，完好表面至少有一半是暗的，無法決定曝光。"), (
        "その照明を外すか、面の全体に光が当たる位置へ動かしてください。",
        "Leave this light out, or move it to where it reaches the whole surface.",
        "Lassen Sie diese Beleuchtung weg oder rücken Sie sie so, dass sie die ganze Fläche erreicht.",
        "इस प्रकाश को हटाएँ या ऐसी जगह रखें जहाँ से पूरी सतह पर पड़े।",
        "그 조명을 빼거나 면 전체에 빛이 닿는 위치로 옮기세요.",
        "请去掉该照明，或将其移到能照到整个表面的位置。",
        "請去掉該照明，或將其移到能照到整個表面的位置。")),
    # ---- 腕の姿勢 / arm postures
    "lock_outside_range": ((
        "固定した関節 {joint} の角度 {value} rad が、動く範囲 {lower}〜{upper} rad の外です。",
        "The locked joint {joint} is at {value} rad, outside of its range {lower} to {upper} rad.",
        "Das feste Gelenk {joint} steht auf {value} rad, außerhalb seines Bereichs {lower} bis {upper} rad.",
        "स्थिर जोड़ {joint} {value} rad पर है, जो उसकी सीमा {lower} से {upper} rad के बाहर है।",
        "고정한 관절 {joint}의 각도 {value} rad가 가동 범위 {lower}~{upper} rad 밖입니다.",
        "固定的关节 {joint} 位于 {value} rad，超出其范围 {lower} 至 {upper} rad。",
        "固定的關節 {joint} 位於 {value} rad，超出其範圍 {lower} 至 {upper} rad。"), (
        "その関節の start_rad を範囲の中にしてください。", "Give that joint a start_rad inside of its range.",
        "Geben Sie diesem Gelenk ein start_rad innerhalb seines Bereichs.", "उस जोड़ का start_rad उसकी सीमा के भीतर दें।",
        "그 관절의 start_rad를 범위 안으로 하세요.", "请把该关节的 start_rad 设在范围内。", "請把該關節的 start_rad 設在範圍內。")),
    "no_posture": ((
        "関節の動く範囲と固定した関節の条件の中では、手先が目標に届く姿勢がありません。", "No posture reaches the target within the joint ranges and locks.",
        "Keine Haltung erreicht das Ziel innerhalb der Gelenkbereiche und Sperren.", "जोड़ों की सीमाओं और स्थिर जोड़ों के साथ कोई मुद्रा लक्ष्य तक नहीं पहुँचती।",
        "관절 범위와 고정한 관절 아래에서 목표에 닿는 자세가 없습니다.", "在关节范围和固定关节的条件下，没有姿态能到达目标。",
        "在關節範圍和固定關節的條件下，沒有姿態能到達目標。"), None),
    "no_posture_found": ((
        "手先が目標に届く姿勢は見つかりませんでした。全部は調べていないので、無いとは言い切れません。",
        "The search found no posture that reaches the target. It was not exhaustive, so one may still exist.",
        "Die Suche fand keine Haltung, die das Ziel erreicht. Sie war nicht vollständig, es kann also eine geben.",
        "खोज में लक्ष्य तक पहुँचने वाली कोई मुद्रा नहीं मिली। खोज पूरी नहीं थी, इसलिए कोई हो भी सकती है।",
        "탐색한 범위에는 목표에 닿는 자세가 없습니다. 모두 조사한 것은 아니므로 있을 수도 있습니다.",
        "搜索中没有找到能到达目标的姿态。搜索并不穷尽，因此仍可能存在。", "搜尋中沒有找到能到達目標的姿態。搜尋並非窮盡，因此仍可能存在。"), None),
}

#: 結果の鍵の呼び名 / names of the result keys, in the order of LANGUAGES.
_ABOUT = {
    "roundness_confirmed": ("真円度", "Roundness", "Rundheit", "गोलाई", "진원도", "圆度", "真圓度"),
    "lobe_count": ("山の数", "Number of lobes", "Zahl der Wellen", "उभारों की संख्या", "봉우리 수", "波峰数", "波峰數"),
    "well_determined": ("寸法と向き", "Size and position", "Maß und Lage", "माप और स्थिति", "치수", "尺寸和位置", "尺寸和位置"),
    "ambiguity_warning": ("縁の選び方", "Choice of edge", "Wahl der Kante", "किनारे का चुनाव", "에지 선택", "边缘的选择", "邊緣的選擇"),
    "extrema_confirmed": ("一番細い所・太い所", "Narrowest and widest place", "Schmalste und breiteste Stelle",
                          "सबसे पतली और चौड़ी जगह", "가장 좁은 곳과 넓은 곳", "最窄处与最宽处", "最窄處與最寬處"),
    "found": ("部品の位置", "Position of the part", "Lage des Teils", "पुर्ज़े की स्थिति", "부품 위치", "零件位置", "零件位置"),
    "trained_edges_confirmed": ("教えた縁の確認", "Check of the taught edges", "Prüfung der eingelernten Kanten",
                                "सिखाए गए किनारों की जाँच", "가르친 에지 확인", "示教边缘的确认", "示教邊緣的確認"),
    "field_confirmed": ("曲がり方の確認", "Check of the bend", "Prüfung der Biegung", "मोड़ की जाँच", "굽은 정도 확인",
                        "弯曲的确认", "彎曲的確認"),
    "ambiguous": ("向き", "Direction", "Ausrichtung", "दिशा", "방향", "朝向", "朝向"),
    "cs": ("縁", "Edges", "Kanten", "किनारे", "에지", "边缘", "邊緣"),
    "refined": ("細かい位置", "Fine position", "Genaue Lage", "सूक्ष्म स्थिति", "정밀 위치", "精细位置", "精細位置"),
    "standard_error": ("位置の誤差", "Position error", "Lagefehler", "स्थिति की त्रुटि", "위치 오차", "位置误差", "位置誤差"),
    "status": ("漏れの道", "Leak path", "Leckweg", "रिसाव का रास्ता", "누설 통로", "泄漏通道", "洩漏通道"),
    "settled": ("照明の順位", "Order of the lights", "Reihenfolge der Beleuchtungen", "प्रकाशों का क्रम", "조명 순위", "照明的排名", "照明的排名"),
    "reached": ("腕の姿勢", "Arm posture", "Armhaltung", "भुजा की मुद्रा", "팔 자세", "手臂姿态", "手臂姿態"),
}

_NOT_RECORDED = ("理由は記録されていません。", "No reasons were recorded.", "Es wurden keine Gründe aufgezeichnet.",
                 "कारण दर्ज नहीं किए गए।", "이유가 기록되어 있지 않습니다.", "没有记录理由。", "沒有記錄理由。")
_NOTHING_OPEN = ("決まらなかった答えはありません。", "Nothing was left undecided.", "Nichts blieb offen.",
                 "कुछ भी अनिर्णीत नहीं रहा।", "정해지지 않은 답은 없습니다.", "没有未决定的结果。", "沒有未決定的結果。")
_COLON = (":", ":", ":", ":", ":", "：", "：")
_COMMA = ("、", ", ", ", ", ", ", ", ", "、", "、")


def codes() -> tuple[str, ...]:
    """登録済みの語 / the registered codes."""
    return tuple(_TABLE)


def _shown(value):
    """文に入れる数 / A number as it is written in a sentence."""
    if isinstance(value, float):
        if not math.isfinite(value):
            return "∞" if value > 0 else str(value)
        if abs(value) >= 1000:
            return f"{value:.0f}"
        # 0.0000395 のように、指数を使わず有効 3 桁で書く。 / Three digits, without an exponent such as 3.95e-05.
        return f"{value:.3g}" if value == 0 or abs(value) >= 1e-4 or abs(value) < 1e-9 else (
            f"{value:.{2 - math.floor(math.log10(abs(value)))}f}".rstrip("0"))
    return str(value)


def _sentences(code, values, language):
    text, remedy = _TABLE[code]
    shown = {name: _shown(value) for name, value in values.items()}
    return text[language].format(**shown), None if remedy is None else remedy[language].format(**shown)


def reason(code, about, *, where=None, **values) -> dict:
    """1 つの理由。 / One reason: ``code``, ``about``, ``text``, ``remedy``, ``values`` and ``where``.

    ``about`` は決まらなかった結果の鍵の名。``values`` は判定に使った数、``where`` は場所。
    ``about`` names the result key that is undecided, ``values`` holds the numbers of the decision, and
    ``where`` its place. An unregistered code or name raises KeyError.
    """
    if about not in _ABOUT:
        raise KeyError(f"reason: unregistered result key {about!r}")
    plain = {name: value.item() if hasattr(value, "item") else value for name, value in values.items()}
    text, remedy = _sentences(code, plain, 1)
    place = None if where is None else [float(x) for x in where]
    return {"code": code, "about": about, "text": text, "remedy": remedy, "values": plain, "where": place}


def _recorded(result, name=""):
    """(名前, 理由の並び) を結果から集める / Collect (name, reasons) pairs from a result."""
    if isinstance(result, dict):
        if isinstance(result.get("reasons"), (list, tuple)):
            return [(name, result["reasons"])]
        # 一段下の表も見る(漏れの結果など) / Look one level down, as in a leak inside of a contact result.
        return [pair for key, value in result.items() if isinstance(value, dict) and "reasons" in value
                for pair in _recorded(value, str(key))]
    if isinstance(result, (list, tuple)):
        return [pair for i, item in enumerate(result) if isinstance(item, dict) for pair in _recorded(item, f"[{i}]")]
    return []


def explain_result(result, lang="ja") -> str:
    """結果に残した理由を文にする。 / Put the reasons recorded in a result into words.

    ``result`` は op の結果(表か、表の並び)。``lang`` は ja・en・de・hi・ko・zh・tw。
    決まらなかった答えごとに 1 行で、直し方が分かっていれば続けて書く。理由の無い古い結果には
    「理由は記録されていません」と答え、推測はしない。

    ``result`` is the result of an operator, a table or a list of tables. Each undecided answer gets one
    line, followed by a remedy if one is known. For a result without ``reasons`` the answer says that none
    were recorded. Nothing is guessed. Raises ValueError for an unknown language.
    """
    if lang not in LANGUAGES:
        raise ValueError(f"explain_result: lang must be one of {', '.join(LANGUAGES)}, got {lang!r}")
    language = LANGUAGES.index(lang)
    recorded = _recorded(result)
    if not recorded:
        return _NOT_RECORDED[language]
    lines = []
    for name, entries in recorded:
        merged = {}                                     # 同じ文はまとめる / Merge equal sentences.
        for entry in entries:
            if entry["code"] in _TABLE:
                said = _sentences(entry["code"], entry["values"], language)
            else:                                       # 新しい版が書いた語 / A code of a later version.
                said = entry["text"], entry["remedy"]
            merged.setdefault(said, []).append(_ABOUT.get(entry["about"], (entry["about"],) * len(LANGUAGES))[language])
        for (text, remedy), about in merged.items():
            head = f"{name} " if name and len(recorded) > 1 else ""
            space = "" if lang in ("ja", "zh", "tw") else " "
            lines.append(f"{head}{_COMMA[language].join(dict.fromkeys(about))}{_COLON[language]} {text}"
                         + (space + remedy if remedy else ""))
    return "\n".join(lines) if lines else _NOTHING_OPEN[language]
