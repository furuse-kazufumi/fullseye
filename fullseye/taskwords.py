# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Everyday requests to the search of ops, in English and Japanese, whatever the form of the word. Standard library only.

The ranking by words compares spellings, so "separate touching coins" found an operator and "count coins that touch each other" did not,
and "画像を小さくする" shares no word with "zoom". Here a request is read as a *task*: a few concepts that must all be named (each with all
its word forms), and words that show that something else is meant. A task lists the operators that do it, the best one first; the search
puts them in front of the ranking by words, which stays as it is behind them. A request that names no task is answered as before.

``FUNCTIONS`` are public functions for a whole task (a folder of pictures, the choice of a lens). They are no operators, so the index of
operators does not hold them. Any other public function is found by its own name (:func:`public_function`).

日常の言い方(英語・日本語)を「作業」として読む表。語形の違いは正規表現で吸収し、当たった作業の op を語の順位の前に置く。
"""
from __future__ import annotations

import re
import unicodedata

#: name -> (category, input, output, {language: what it does}, how it is called).
FUNCTIONS = {
    "inspect_batch": (
        "batch", "image", "table",
        {"en": "Process a whole folder of images: the same steps and measurements on every file, with verdicts, a summary and an Excel "
               "or JSON report.",
         "ja": "フォルダの画像をまとめて処理する: 全部のファイルに同じ前処理と計測を行い、良否・集計・Excel / JSON の報告書を作る。"},
        'fullseye.inspect_batch("folder", [("otsu", 0.5, 0.5)], measure=lambda region: {"count": fullseye.op.blob_count(region)}, '
        'report_path="report.xlsx")'),
    "judge": (
        "batch", "measurements", "verdict",
        {"en": "Compare measured values with a specification (limits) and return pass or fail with the reason.",
         "ja": "計測値を仕様(上限・下限)と照らし、合否と理由を返す。"},
        'fullseye.judge({"width_mm": 4.02}, {"width_mm": {"min": 3.9, "max": 4.1}})'),
    "compare_to_golden": (
        "compare", "image", "table",
        {"en": "Compare an image with a good reference image: align, subtract, and list the places that differ.",
         "ja": "良品の基準画像と比べる: 位置を合わせて差を取り、違う場所を列挙する。"},
        "fullseye.compare_to_golden(img, golden)"),
    "diagnose_stages": (
        "diagnosis", "stages", "table",
        {"en": "Check the steps of a pipeline without running them: unknown operators and steps that do not fit together, with the place.",
         "ja": "手順(パイプライン)を走らせずに点検する: 無い op、つながらない段とその場所を返す。"},
        'fullseye.diagnose_stages([("gaussian", 0.5, 0.5), ("blob_count", 0.5, 0.5)])'),
    "fallbacks": (
        "diagnosis", None, "table",
        {"en": "What went wrong quietly in the calls so far: converted inputs and operators that returned a substitute result. Look here "
               "first when a result is strange.",
         "ja": "これまでの呼び出しで静かに起きた事: 変換された入力、代わりの値を返した op。結果がおかしい時に最初に見る。"},
        "fullseye.fallbacks()"),
    "explain_pipeline": (
        "diagnosis", "stages", "table",
        {"en": "Explain a pipeline before it runs: the type of every step and whether it runs on the CPU or the GPU, with the reason.",
         "ja": "パイプラインを走らせる前に説明する: 各段の型と、CPU・GPU のどちらで走るか、その理由。"},
        'fullseye.explain_pipeline(["gaussian", "otsu"], shape=(1024, 1024))'),
    "system_feasibility": (
        "optics", None, "table",
        {"en": "Can this lens and camera see a defect of a given size? Field of view, resolution and depth of field with a verdict.",
         "ja": "このレンズとカメラで、その大きさの欠陥が見えるか。視野・分解能・被写界深度と判定を返す。"},
        "fullseye.system_feasibility(defect_um=50, focal_mm=25, working_distance_mm=300)"),
    "system_geometry": (
        "optics", None, "table",
        {"en": "What the camera covers on the part: field of view, magnification and millimetres per pixel from lens and distance.",
         "ja": "カメラに写る範囲: レンズと距離から視野・倍率・1 画素の大きさ(mm)を求める。"},
        "fullseye.system_geometry(focal_mm=25, working_distance_mm=300)"),
    "undistort_image": (
        "calibration", "image", "image",
        {"en": "Remove the lens distortion from an image, with the camera matrix and the distortion coefficients.",
         "ja": "画像からレンズの歪みを取り除く(カメラ行列と歪み係数を使う)。"},
        "fullseye.undistort_image(img, K, dist)"),
    "apply_cmap": (
        "color", "image", "rgbimage",
        {"en": "Show a grey image or a map of values in false colours (viridis and others).",
         "ja": "灰色の画像や数値の分布を疑似カラー(viridis など)で見せる。"},
        'fullseye.apply_cmap(img, "viridis")'),
    "explain_result": (
        "report", "result", "text",
        {"en": "Say in plain words why a result is undecided, missing or uncertain, and what to change in the picture or the settings.",
         "ja": "結果が決まらない・測れない・確かでない理由と、撮り方や設定の直し方を、普通の言葉で返す。"},
        'fullseye.explain_result(fullseye.op.edges_sub_pix_step(img), lang="en")'),
}

_IMG = r"\b(image|picture|photo|photograph|scan|pic)s?\b|画像|写真|イメージ|スキャン|(?<!地)図"
_OBJ = (r"\b(object|part|piece|item|thing|component|particle|grain|coin|cell|seed|pill|tablet|bead|bolt|nut|screw|washer|product|dot|drop"
        r"|bubble|hole|fish|egg|fruit|bean|stone|ball|box|bottle|pin|chip)s?(es)?\b"
        r"|部品|物体|もの|対象|製品|粒|粒子|コイン|硬貨|細胞|種|錠剤|薬|ビーズ|ボルト|ナット|ねじ|ネジ|ワッシャ|穴|気泡|泡|豆|石|玉|卵|ワーク")
_FIND = r"\b(find\w*|found|detect\w*|locat\w*|spot(?:ting)?|see|show\w*|look\w*|search\w*|check\w*|inspect\w*|any|where|is there|are there)\b" \
        r"|見つけ|見つか|検出|探|さが|調べ|確か|検査|あるか|どこ|チェック"
_MEASURE = r"\b(measur\w*|how|what|find\w*|get\w*|determin\w*|calculat\w*|comput\w*|know|tell)\b|測|計|はか|求め|知り|調べ|どのくらい|どれくらい|何度|何mm|何ミリ"
_FIX = r"\b(remov\w*|clean\w*|reduc\w*|get\w* rid|rid|smooth\w*|suppress\w*|less|lower\w*|fix\w*|eliminat\w*|filter\w*|correct\w*|delet\w*" \
       r"|eras\w*|tidy\w*|tidied|wip(?:e|ed|ing)|drop\w*|even\w*|level\w*|flatten\w*|without)\b|除|取り|取っ|取る|とる|とって|消|きれい|綺麗|減ら|抑え|なめらか|滑らか|なくす|無くす|なくし|補正|直し|直す|均一|ならす|掃除|片付|片づけ|落とす|落とし"
_COUNT = r"\b(count\w*|how many|number of|tally)\b|数え|数を|個数|いくつ|何個|何本(?!も)|何枚(?!も)|何粒|本数|枚数"
_TOUCH = (r"\b(touch\w*|stuck|stick\w*|overlap\w*|joined|joining|clump\w*|merged|adjoin\w*|glued|connected|lying on each other|on top of each other)\b"
          r"|くっつ|くっ付|接触|触れ|重な|つなが|繋が|癒着|密着|固まっ")
_SPLIT = r"\b(separat\w*|split\w*|divid\w*|cut\w* apart|take\w* apart|tell\w* apart|individual\w*)\b|分け|分離|離す|離し|切り離|ばらばら|1つずつ|一つずつ|1個ずつ|一個ずつ"
_3D = r"\b(3-?d|volumes?|voxels?|ct|point clouds?)\b|3次元|三次元|体積|点群|ボリューム"

#: Words of the rows below, in English, Japanese, Chinese (both scripts), Korean and German. / 下の行で使う語(6 言語)。
_CLOUD = (r"\bpoint ?clouds?\b|\bpoints? (?:of|in|from) (?:the|a) cloud\b|\bpunktwolken?\b|\blidar\b|\blaser scans?\b|\b3-?d scans?\b"
          r"|\bscan points?\b|\bpoints? (?:of|in|from) (?:the|a|my) scan\b|スキャン(?:の|した|に混じった)?.{0,3}点|点群|点云|點雲|점군")
_GS = r"\bsplats?\b|\bsplatting\b|3dgs|高斯泼溅|高斯潑濺|스플랫|スプラット|ガウシアンスプラ|ガウススプラ|\bgauß-splats?\b"
_KEEP = (r"\b(select\w*|keep\w*|pick\w*|filter\w*|choos\w*|only|crop\w*|cut out|nur|behalten|auswähl\w*|wähl\w*|zuschneid\w*)\b"
         r"|選|残|だけ|抜き出|取り出|切り出|絞り|选|只留|只保留|保留|裁剪|裁切|고르|골라|남기|잘라")
_OPEN = r"\b(open\w*|read\w*|load\w*|import\w*|öffnen|laden|lesen|einlesen)\b|開[きくい]|読[みむ]|打开|打開|读取|讀取|열[기고]|읽"
_SAVE = r"\b(sav(?:e|ing)|writ(?:e|ing)|export\w*|stor(?:e|ing)|speichern|schreiben)\b|保存|書き出|写入|寫入|存成|저장"
_GROUPS = r"\b(groups?|clusters?|gruppen?|gruppieren)\b|グループ|クラスタ|分组|分組|[几幾两兩二三四五0-9]\s*[组組]|按[组組]|组里|組裡|一[组組]|그룹"
_PHOTO = r"\b(photos?|pictures?|images?|fotos?|bilder\w*)\b|写真|画像|照片|图像|影像|사진|이미지"
_COLOUR = r"\b(colou?r\w*|farbe\w*|einfärb\w*)\b|色|색"
_CAMERA = r"\bcameras?\b|\bkamera\w*|カメラ|相机|相機|카메라"
_CONVENTION = r"\bconventions?\b|\bkonvention\w*|決まり|規約|约定|約定|규약"
_THING = r"\b(objects?|regions?|blobs?|parts?|particles?|objekte?n?|teile?|bereiche?)\b|物|部品|領域|区域|區域|粒子|물체|영역|부품"
_MESH = r"\bmesh\w*\b|\b3-?d[- ]mode(?:ls?|lle?)\b|メッシュ|3dモデル|三维模型|三維模型|3d ?모델|网格|網格|메시|메쉬"
_POLYGON = r"\bpolygon\w*\b|多角形|多边形|多邊形|다각형"
_POINT3 = r"\b3-?d[- ](?:points?|positions?|punkte?)\b|(?:3|三)次元の点|3dの点|三维点|三維點|3차원 점"
_CLUMP = r"\b(clusters?|clumps?|lumps?|haufens?)\b|かたまり|塊|クラスタ|团|團|덩어리"
_HIDDEN = r"\b(hid(?:den|es?)|occlu\w*|verdeckt)\b|隠れ|隠さ|遮挡|遮擋|가려"

#: Words of the rows for robot arms, coordinate frames and good and bad parts (1.3.7). / ロボットの腕・座標系・良品と不良品の行で使う語。
_ROBOT = r"\b(robot\w*|manipulators?)\b|ロボット|机械臂|機械臂|机器人|機器人|机械手|機械手|로봇"
_JOINT = r"\b(joints?|gelenk\w*)\b|関節|关节|關節|관절"
_PEN = r"\b(pens?|stifte?n?)\b|ペン|笔|筆|펜"
_LINE = r"\b(lines?|curves?|paths?|linien?|kurven?|bahn)\b|線|軌跡|曲线|线|轨迹|선을|선이|곡선|궤적"
_GOOD_PARTS = r"\bgood (?:and bad )?(?:parts?|samples?|ones|products?)\b|\bgutteile?n?\b|\bguten? (?:und schlechten? )?(?:teile?n?|mustern?)\b|(?<!不)良品|양품"
_BAD_PARTS = r"\bbad\b|\bschlechten?\b|不良|불량"
_FRAMES = r"\bcoordinate (?:frames?|systems?)\b|\bkoordinatensystem\w*|座標系|坐标系|座標の木|좌표계"

#: Words of the rows for 1.3.8. / 1.3.8 の行で使う語。
_FORMULA = r"\b(formulas?|equations?|latex|formeln?)\b|数式|公式|수식"
_ARM = r"\b(robot\w*|arm|roboterarm\w*)\b|ロボット|腕|机械臂|機械臂|로봇"
_HELD = r"\b(held|holds?|gehalten\w*)\b|つかんだ|抓住的|잡은"
_RUBBER = r"\b(rubber|foam|silicone|gummi|schaum\w*)\b|ゴム|スポンジ|シリコーン|橡胶|橡膠|고무|스펀지"
_CAN = r"\b(cans?|bottles?|cylinders?|cylindrical|tubes?|dosen?|flaschen?|zylinders?)\b|缶|ボトル|円柱|円筒|罐|瓶|圆柱|圓柱|캔|병(?!렬)|원기둥"
_CUP = r"\b(cones?|conical|cups?|bechers?|kegels?)\b|コップ|円すい|円錐|杯|圆锥|圓錐|컵|원뿔"
_LABEL = r"\b(labels?|etikett\w*|print|printing)\b|ラベル|印刷|标签|標籤|라벨"
_FLAT = r"\b(flat\w*|unwrap\w*|unroll\w*|open|abwickeln|flach)\b|平らに|平らな|展開|展开|開く|펴|펼|평평"
_CURVED = r"\b(curved|bent|gekrümmt\w*|gebogen\w*)\b|曲がった|曲げた|曲面|弯曲|彎曲|휜|곡면"
_UNFOLD = (r"\b(unfold\w*|unroll\w*|flatten\w*|lay\w* flat|flat pattern|abwickeln|abwicklung)\b"
           r"|平らに(?:広げ|展開|開|伸ば)|展開|展平|展开|展開成|펼|전개도")
_TUBE = r"\b(tubes?|tubular|pipes?|cylind\w*|cans?|rohr\w*)\b|筒|管|缶|罐|통|관"
_DUCT = r"\b(ducts?|pipes?|channels?|grooves?|tubes?|rohr\w*|kanal\w*|kanäle\w*|nut)\b|管|溝|流路|ダクト|管道|沟槽|溝槽|통로|관|홈"
_CABLE = r"\b(cables?|hoses?|wires?|kabeln?)\b|ケーブル|ホース|电缆|電纜|케이블"
_INSPECT = r"\b(inspection\w*|scores?|prüfung\w*)\b|検査|检测|檢測|검사"
_SCRATCH = r"\b(scratch\w*|kratzer\w*)\b|傷|划痕|刮痕|스크래치|긁힘"
_GOOD_IMAGE = r"\bgood (?:images?|pictures?|parts?|samples?)\b|\bgutbilde\w*|(?<!不)良品|양품"
_DROP = r"\b(drops?|droplets?|tropfens?)\b|水滴|液滴|물방울"
_SMOKE = r"\b(smoke|gas|mist|rauch)\b|煙|ガス|烟|煙霧|연기"
_MADE_SURFACE = r"\b(surfaces?|oberflächen?)\b|表面|표면"

#: The operators of 1.3.6 (clouds, splats, groups, tables of regions, cameras, planes, solids) and 1.3.7 (robot arms, frames, good and bad
#: parts), and the choice at a place of 1.3.5. Each row
#: names its kind of data, so it stands in front of the general rows of :data:`TASKS`.
_ROLLING = r"\brolling[- ]?shutters?\b|ローリング ?シャッター?|卷帘快门|捲簾快門|롤링 ?셔터"
_OUTLINE = r"\b(outlines?|contours?|silhouettes?|umriss\w*|kontur\w*)\b|輪郭|外形|轮廓|輪廓|윤곽"
_TASKS_NAMED_DATA = (
    ((_GS, _OPEN), _CLOUD, ("gs_read",)),
    ((_GS, _CLOUD), None, ("gs_to_cloud",)),
    ((_GS, _SAVE), _CLOUD, ("gs_write",)),
    ((_GS, r"\b(floaters?|floating|haze|junk)\b|浮い|ゴミ|ごみ|もやもや|掃除|漂浮|떠다니|찌꺼기"), None, ("gs_remove_floaters",)),
    ((_GS, r"\b(index|indices|numbers?)\b|番号|编号|編號|번호"), None, ("gs_take",)),
    ((_GS + r"|不透明的高斯", _KEEP + r"|除い"), r"\bfloaters?\b|番号|\bindex\b", ("gs_select",)),
    ((_GS + r"|每个高斯|每個高斯", r"\b(measur\w*|sizes?|opacit\w*|messen)\b|大きさ|濃さ|調べ|大小|크기"), _KEEP, ("gs_features",)),
    ((_CLOUD, _PHOTO, _COLOUR), _GS, ("view_carry_to_points",)),
    ((_CLOUD, _COLOUR + r"|\bnormals?\b|法線|法线", r"\b(coordinates?|koordinaten)\b|座標|坐标|좌표"), _GS + "|" + _PHOTO, ("cloud_make",)),
    ((_CLOUD, r"\b(merg\w*|join\w*|combin\w*|zusammenfüg\w*|vereinig\w*)\b|(?:1|一|ひと)つに|合并|合併|합치|합쳐"),
     r"\b(align\w*|regist\w*|colou?rs?|koordinaten)\b|位置合わせ|座標|坐标|좌표|" + _GS, ("cloud_merge",)),
    ((_CLOUD, r"\b(stray|outliers?|nois[ey]|ausreißer|flying|wrong)\b|変な点|おかしな点|飛んだ点|浮いた|外れた点|外れ値|ノイズ|ゴミ|ごみ|杂点|雜點|噪点|噪點|튀는"), _GS,
     ("cloud_remove_outliers", "statistical_outlier_removal")),
    ((_CLOUD, _CLUMP, _KEEP + r"|捨て|\b(remov\w*|drop\w*)\b"), _GS, ("cloud_select_groups",)),
    ((_CLOUD, _CLUMP, r"\b(sizes?|numbers?|largest|measur\w*|größe|anzahl|punktzahl)\b|大きさ|点の数|点数|大小|點數|크기|개수"), _KEEP, ("cloud_groups",)),
    ((_CLOUD, _KEEP, r"\b(box|cub(?:e|oid)|sphere|cylinder|quader|kugel)\b|箱|直方体|球|円柱|盒|상자"), _CLUMP, ("cloud_select_in",)),
    ((_CLOUD, _KEEP, r"\b(near|close to|around|nähe|within \d+)\b|近く|周り|まわり|靠近|附近|가까"), _CLUMP, ("cloud_select_near",)),
    ((_CLOUD, _KEEP + r"|\b(take|get)\b", r"\b(index|indices|row numbers?)\b|番号|编号|編號|번호"), None, ("cloud_take",)),
    ((_CLOUD, _KEEP + r"|\b(get|extract)\b", r"\b(only|just) the coordinates\b|座標だけ|只要坐标|只要座標|좌표만|\bnur die koordinaten\b"), None, ("cloud_points",)),
    ((_CLOUD, _KEEP, r"\b(high\w*|above|below|lower|height|curvature|slope|höher|höhe)\b|高さ|傾き|曲が|より上|より下|高い所|低い所|高于|高於|高度|높이|\bunder \d+|\bover \d+"),
     _CLUMP + r"|近く|靠近|箱|\bbox\b", ("cloud_select",)),
    ((_CLOUD, r"\b(every|each|per) point\b|点ごと|1点ずつ|每个点|每個點|점마다|\bjedem punkt\b"), _KEEP, ("cloud_features",)),
    ((_CLOUD, _OPEN, r"\b(files?|ply|pcd|datei\w*)\b|ファイル|文件|檔案|파일"), _GS + r"|\b(show|window)\b|見せ|窓", ("cloud_read",)),
    ((_CLOUD, _SAVE), _GS, ("cloud_write",)),
    ((_MESH, _PHOTO, _COLOUR), None, ("view_carry_to_faces",)),
    ((r"\bcontours?\b|\bkonturen?\b|輪郭|轮廓|輪廓|윤곽", _KEEP + r"|\b(drop|remov\w*|discard|throw away)\b|除|捨て|拾", r"\b(long\w*|short\w*|round\w*|closed|length|lange?n?|kurzen?|runden?)\b|長[いさ的]|短い|丸|閉じ|长的|圆|圓|긴 |짧은|둥근"),
     r"\b(crop\w*|draw\w*)\b", ("contour_select", "select_contours_xld")),
    ((r"\bcontours?\b|\bkontur\w*|輪郭|轮廓|輪廓|윤곽", r"\b(each|every|jeder)\b|1本ずつ|一本ずつ|ごと|每条|每條|마다"), _KEEP, ("contour_features", "length_xld")),
    ((r"\bline segments?\b|\b(?:vertical|horizontal) lines\b|\blinien\b|\b(?:long|short|straight) lines?\b|線分|[縦横]の線|[長短]い(?:直線|線)|斜めの線|线段|線段|선분", _KEEP + r"|\b(drop|remov\w*|discard)\b|除|捨て",
      r"\b(vertical|horizontal|long\w*|short\w*|angle|senkrechte|waagerechte)\b|縦|横|斜め|長い|短い|竖直|水平|垂直|세로|가로|긴"),
     r"\bscan\b|走査|" + _CLOUD, ("line_select",)),
    ((r"\bparallele?n?\b|平行|평행", r"\b(lines?|linien|edges?)\b|線|线|선", r"\b(distances?|gaps?|spacing|abstand)\b|間隔|距離|间距|間距|간격"),
     r"\bplanes?\b|平面|平行平板|光|\blight\b", ("line_parallel_pairs",)),
    ((r"\bline segments?\b|\bstrecken?\b|線分|线段|線段|선분", r"\b(length|angle|länge|winkel)\b|長さ|角度|长度|長度|길이|각도"), _KEEP + r"|平行|\bparallel\b", ("line_features",)),
    ((r"\btables?\b|\btabellen?\b|の表|表[のか]|表格|표에서", r"\brows?\b|\bzeilen?\b|行|列|행", r"\b(conditions?|bedingung\w*)\b|条件|條件|조건"), None, ("select_rows",)),
    ((_GROUPS, r"\b(new|neue)\b|新しい|新零件|新的|새 ", r"\b(assign\w*|put|into|zuordnen)\b|振り分け|割り当て|分到|배정"), None, ("group_assign",)),
    ((_GROUPS + r"|何種類", r"\b(how many|wie ?viele)\b|何種類|いくつ|何グループ|几[组組]|幾[组組]|몇 그룹", r"\b(data|values?|rows?|daten|there)\b|データ|分かれ|分け|数据|資料|데이터|나뉘"),
     r"\b(images?|objects?)\b|画像|個数", ("group_count",)),
    ((_GROUPS + r"|まとめ|归为|歸為|묶", r"\bclose together\b|\bnah(?:e)? beieinander\w*|近くに集ま|近い物同士|靠近的|가까이 모인"), _CLOUD, ("group_density",)),
    ((_GROUPS, r"\b(paint\w*|colou?r\w*|einfärben)\b|塗|涂色|칠하", _THING), None, ("group_labelimage",)),
    ((_GROUPS, r"\b(overlap\w*|überlapp\w*)\b|重な|重叠|重疊|겹치", r"\b(elongated|long|längliche?)\b|細長|细长|길쭉"), None, ("group_mixture",)),
    ((_GROUPS, r"\b(numbers?|numbering)\b|番号", _CLOUD, r"\b(convert\w*|chang\w*)\b|変え|変換|直"), None, ("group_label_convert",)),
    ((_COLOUR, r"\b(similar|alike|same|ähnlich\w*)\b|似[たてい]|同じ色|按颜色|按顏色|비슷한", r"\b(split\w*|parts|segment\w*|group\w*|divid\w*|aufteilen)\b|分け|分割|まとめ|分成|나누"),
     _CLOUD, ("group_pixels",)),
    ((_GROUPS, r"\b(split\w*|divid\w*|group|sort|aufteilen)\b|分け|分割|分成|나누", r"\b(data|values?|rows?|measurements?|daten)\b|データ|計測値|測定値|数据|資料|데이터"),
     r"\bhow many\b|何種類|" + _CLOUD, ("group_kmeans", "group_density", "group_mixture")),
    ((r"\bclick\w*|\bmausklick\b|\bat this (?:pixel|point|place)\b|クリック|指定した(?:座標|点|場所)|点击|點擊|클릭", _POLYGON), None, ("polygon_select_at",)),
    ((r"\bclick\w*|\bmausklick\b|\bat this (?:pixel|point|place)\b|クリック|指定した(?:座標|点|場所)|点击|點擊|클릭", _THING), r"\b(window|button|menu)\b|窓|ボタン", ("blob_select_at", "region_select_at")),
    ((r"\b(rectangle|box|frame|rechteck)\b|四角|矩形|框选|框選|사각형", r"\b(inside|within|in an?|in the|in einem|dragged|drew|touch\w*)\b|の中|ドラッグ|囲|範囲|范围|範圍|안에", _KEEP, _POLYGON), None,
     ("polygon_select_in",)),
    ((r"\b(rectangle|box|frame|rechteck)\b|四角|矩形|框选|框選|사각형", r"\b(inside|within|in an?|in the|in einem|dragged|drew|touch\w*)\b|の中|ドラッグ|囲|範囲|范围|範圍|안에", _KEEP, _THING),
     r"\b(crop\w*|draw\w*|detect\w*|3-?d)\b|切り|描|検出|" + _CLOUD, ("blob_select_in", "region_select_in")),
    ((r"\bgood\b|\bguten\b|良品|良い部品|양품", r"\b(bad|faulty|defective|defects?|schlechten)\b|不良|悪い部品|불량", r"\b(conditions?|criteri\w*|rules?|bedingung)\b|条件|條件|基準|決まり|見分け|조건"), None, ("object_suggest",)),
    ((r"\b(what|which)\b.*\b(measured|features)\b|何が測れ|測れる(?:物|もの|項目)|能测什么|能測什麼", _THING), r"\bselect\w*\b", ("object_items",)),
    ((_THING, r"\btables?\b|\btabelle\b|表に|一覧に|成表|표로", r"\b(area|size|roundness|circularity|measur\w*|features|fläche)\b|面積|大きさ|丸さ|面积|면적|測|量"),
     _KEEP + r"|" + _CLOUD, ("object_table", "blob_features")),
    ((_CAMERA, _CONVENTION, r"\b(which|unknown|not know|welche)\b|どの|どれ|分から|哪种|哪種|모르"), None, ("camera_convention_find",)),
    ((_CAMERA, _CONVENTION, r"\b(list|table|liste)\b|一覧|表|목록"), None, ("camera_conventions",)),
    ((_CAMERA, r"opengl|blender|colmap|\bconventions?\b", r"\b(convert\w*|chang\w*|from|umrechnen)\b|直す|直し|変換|変え|转成|轉成|바꾸"), r"\b(which|list)\b",
     ("camera_pose_convert", "camera_world_to_cv")),
    ((_CAMERA, r"\bintrinsics?\b|\bkameramatrix\b|内部行列|内部パラメータ|内参|內參|내부 행렬", r"\bpose\b|姿勢|姿态|姿態|자세"),
     r"\b(calibrat\w*|estimat\w*|find|refine)\b|校正|標定|标定|推定|求め", ("camera_model",)),
    ((r"\b(floor|boden)\b|床|地面|바닥", r"\b(detect\w*|persons?|people|pedestrians?|box|erkannte?)\b|検出|人|枠|检测|檢測|검출", r"\b(where|position|place|wo)\b|どこ|位置|哪里|哪裡|어디"),
     _CLOUD, ("view_box_to_floor",)),
    ((r"\bpixels?\b|画素|像素|픽셀", r"\b(depth|tiefe)\b|奥行|深さ|深度|깊이", r"\b3-?d\b|次元|三维|三維|3차원"), r"\bfocus\b|焦点|ずれ|\b(error|wrong)\b|误差|誤差|" + _CLOUD, ("view_pixels_to_points",)),
    ((r"\bpixels?\b|画素|像素|픽셀", r"\b(looks?|viewing ray|rays?|blickrichtung)\b|向いている方向|視線|视线|바라보"), r"\b(gradient|edges?)\b|勾配|手前|\bbehind\b", ("view_pixels_to_rays",)),
    ((_POINT3, _HIDDEN), r"\bhow much\b|割合|多少", ("view_visible_points",)),
    ((_CAMERA, r"\b(points?|punkte?)\b|点|點|점", _HIDDEN), r"\bhow much\b|割合|パーセント|" + _CLOUD, ("view_visible_points",)),
    ((_THING, _HIDDEN, r"\b(how much|share|percent\w*|wie ?viel)\b|割合|どれだけ|どれくらい|パーセント|%|多少|얼마"), None, ("view_visible_share",)),
    ((_POINT3, _PHOTO + r"|\bbild\w*", r"\b(where|appears?|wo|project\w*|overlay)\b|どこ|写る|重ね|哪里|哪裡|어디"), _HIDDEN, ("view_points_to_pixels", "project_points")),
    ((_POINT3, _PHOTO + r"|\bbild\w*", r"\b(regions?|marked|markiert\w*)\b|囲んだ|領域|区域|區域|영역"), r"\bwhere\b|どこ", ("view_region_to_points",)),
    ((_CAMERA + r"|相机视角|相機視角", r"\b3-?d[- ](?:objects?|objekte|scene)\b|次元の物|三维物|三維物|3차원 물체", r"\b(draw\w*|render\w*|zeichnen)\b|描|渲染|算繪|그리"), None, ("view_render",)),
    ((r"\bangles?\b|\bwinkel\b|角度|각도", r"-\s*180|0\D{1,8}360"), r"\brotat\w*\b|回転", ("angle_wrap",)),
    ((_POLYGON, r"\b(points?|punkte?)\b|点|點|점", r"\b(inside|within|in the|liegt)\b|の中|内側|内|內|안에"), _KEEP + r"|平面|集まり|\bplane\b|" + _CLOUD, ("points_in_polygon",)),
    ((_POLYGON, r"\b(regions?|masks?|bereich)\b|領域|区域|區域|영역", r"\b(?:in|into|to) (?:an? |ein )?polygons?\b|多角形に|成多边形|成多邊形|다각형으로"), None, ("plane_region_to_polygon",)),
    ((r"\bcircles?\b|\bkreise?\b|円|丸|圆|圓|원", r"\brectangles?\b|\brechtecke?\b|四角|長方形|矩形|사각형", r"\b(find|detect\w*|finden|recogni[sz]\w*)\b|見つけ|検出|認識|找出|찾"), None, ("detect_shapes",)),
    ((r"\b(detected|found) shapes\b|図形|形の表", r"\b(text|describe\w*|words)\b|文章|文字|言葉"), r"\b(write|label)\b|画像に", ("shapes_text",)),
    ((r"\b(thick\w*|extru\w*)\b|厚み|厚さ|押し出|拉伸|두께", r"\b(flat|shapes?|polygons?|outline|flache?|form)\b|平ら|平面|多角形|図形|輪郭|形|평평", r"\b(solid|mesh|3-?d|body|körper|extru\w*)\b|立体|立體|メッシュ|3dモデル|입체"),
     r"\bmeasur\w*\b|測", ("mesh_extrude_polygon",)),
    ((r"\b(profile|cross.?section|outline|profil)\b|断面|截面|단면", r"\b(spin\w*|revolv\w*|rotat\w*|turn\w*|around|drehen)\b|回して|回転|旋转|旋轉|돌려", r"\b(solid|mesh|body|\w*körper)\b|立体|立體|メッシュ|입체"),
     None, ("mesh_revolve_polygon",)),
    ((r"\bsolids? of revolution\b|回転体|回转体|迴轉體|회전체|\brotationskörper\b",), r"\b(area|volume|measur\w*)\b|体積|測", ("mesh_revolve_polygon",)),
    ((_MESH, r"\b(slic\w*|cut\w*|section|schneiden|schnitt)\b|輪切り|切る|切った|断面|切开|切開|截面|잘라|단면"), r"\b(profile|spin\w*|slic\w* thickness|gcode|print\w*)\b|回し|印刷", ("mesh_cut_by_plane",)),
    ((_MESH, r"\b(box|cube|sphere|cylinder|quader|kugel)\b|箱|球|円柱|盒|상자", r"\b(make|making|create|generate|build|erzeugen)\b|作[りるっ]|用意|生成|產生|만들"), r"\bfit\w*\b|当てはめ", ("mesh_from_shape",)),
    ((_MESH + r"|\bsolid\b|立体|立體", r"\b(shadows?|schatten)\b|影(?!像)|그림자"), r"\bremov\w*\b|消|除", ("mesh_shadow_region",)),
    ((r"目印", _PHOTO, r"位置|向き|姿勢"), r"描|書き込|付けたい", ("frame_from_marks",)),
    # labels on cans, bottles and cups (1.3.9)
    ((_CAN, _LABEL, r"\b(turntable|drehteller|full turn|all round|stitch\w*|join\w*)\b|回転台|1 ?周|一周|つな|转台|轉台|拼接|회전대|잇"), None,
     ("cylinder_stitch", "cylinder_flatten")),
    ((_CUP, _LABEL + "|" + _PHOTO, _FLAT), None, ("cone_flatten", "surface_from_edges")),
    ((_CAN, _LABEL + "|" + _PHOTO, _FLAT), r"\b(volume|ct|voxels?)\b|ボリューム", ("cylinder_flatten", "cylinder_from_edges")),
    ((_CAN, _CUP, _PHOTO), None, ("surface_from_edges", "cylinder_from_edges")),
    ((_CAN, r"\b(axis|achse)\b|軸|轴|軸線|축", _PHOTO + r"|\b(edges?|outline|kanten)\b|縁|輪郭|轮廓|輪廓|윤곽"), r"\b(point cloud|3-?d)\b|点群",
     ("cylinder_from_edges",)),
    # curved surfaces laid flat, flow along ducts (1.3.9)
    ((_MESH + "|" + _CURVED, _UNFOLD, r"\b(length|laenge|länge)\b|長さ|长度|長度|길이"), None, ("mesh_unfold_length", "mesh_unfold")),
    ((_MESH, _TUBE, r"\b(cut\w*|open|aufschneiden|slit)\b|切り開|切って開|剪开|剪開|잘라"), None, ("mesh_cut_open", "mesh_unfold")),
    ((_MESH + "|" + _CURVED, _UNFOLD), r"\b(label|etikett\w*|qr|barcode)\b|ラベル|标签|標籤|라벨", ("mesh_unfold", "mesh_unfold_raster", "mesh_cut_open")),
    ((_DUCT, r"\b(flow\w*|pressure drop|durchfluss|druckabfall|druckverlust)\b|流量|流れ|圧力の落ち|圧力損失|压降|壓降|유량|압력 ?강하"),
     r"\b(piv|particles?|open channel)\b|粒子", ("duct_flow",)),
    # formulas, held parts, soft bodies, cables, drops, liquids, smoke, grown surfaces, lines and drift (1.3.8)
    ((_FORMULA, r"\b(position|size|layout)\b|置き場所|大きさ|位置|위치", _IMG), None, ("annotate_formula_layout", "annotate_formula")),
    ((_FORMULA, r"\b(turn|convert|into|as|umwandeln)\b|にしたい|変換|转成|轉成|변환", _IMG), None, ("formula_image", "annotate_formula")),
    ((r"\bnames?\b", r"\bdimensions?\b", r"\bshapes?\b", _IMG), None, ("annotate_shapes",)),
    ((_FORMULA, _IMG + "|影像|图像|이미지|\\b(?:bild|picture)\\b", r"\b(writ\w*|draw\w*|schreib\w*)\b|書き|写公式|寫公式|쓰기"), None, ("annotate_formula",)),
    ((r"\b(formula|equation|formel)\b|計算式|数式|公式|수식", r"\b(operators?|ops?|this step)\b|この処理|演算子|オペレータ|算子|연산자"), None, ("op_formula",)),
    ((_ARM, r"\b(reach\w*|erreich\w*)\b|届く|届か|够到|夠到|닿"), None, ("arm_reach",)),
    ((_HELD, r"\b(attach\w*|befestig\w*)\b|付ける|取り付け|装到|裝到|붙이"), None, ("arm_attach", "arm_grasp")),
    ((r"\b(arm|robot\w*|gripper)\b|腕|ロボット|ハンド|机械臂|機械臂|로봇", r"\b(grasps?|grasping|greif\w*)\b|つかんだ状態|つかむ|抓住|잡"), r"\b(force|soft)\b|力|柔らか", ("arm_grasp", "arm_attach")),
    ((_HELD, r"\b(releas\w*|put\w* down|loslassen)\b|放して|放す|離す|松开|鬆開|놓"), None, ("arm_release",)),
    ((_ARM + r"|\broboters?\b", r"\b(collision[- ]free|avoid\w*|obstacles?|hindernis\w*)\b|よけ|避け|障害物|避开|避開|장애물|피하"), None, ("arm_free_path", "arm_motion_clearance")),
    ((r"\bgripper\b|ハンド|夹爪|夾爪|그리퍼", r"\b(clearance|clos\w*|collid\w*)\b|ぶつか|閉じ|すき間|碰|부딪"), None, ("arm_gripper_clearance",)),
    ((_ARM, r"\bclearance\b|すき間|隙間|间隙|間隙|틈", r"\b(motion|path|bewegung)\b|動き|経路|途中|运动|運動|움직"), None, ("arm_motion_clearance",)),
    ((r"\bmoveit\b|\bplanning scene\b", _SAVE), None, ("arm_scene_write", "arm_scene_read")),
    ((r"\bmoveit\b|\bplanning scene\b",), _SAVE, ("arm_scene_read", "arm_scene_write")),
    ((r"\bsrdf\b",), None, ("arm_srdf_read",)),
    ((r"\burdf\b", _SAVE), None, ("arm_urdf_write", "arm_from_urdf")),
    ((_ARM, r"\brods?\b|\bstäbe?n?\b|棒|막대"), None, ("arm_with_rods",)),
    ((_RUBBER, r"\b(constants?|stiff\w*|hardness|material)\b|硬さ|定数|材料|硬度|경도"), r"\b(deform\w*|stress)\b|応力", ("soft_material",)),
    ((_RUBBER, r"\b(deform\w*|stress|load\w*|press\w*|\w*verform\w*)\b|応力|押し|変形|变形|變形|변형"), None, ("soft_equilibrium", "soft_material")),
    ((_CABLE, r"\b(stiff\w*|biegesteif\w*)\b|硬さ|刚度|剛度|강성", r"\bshape\b|形から|形状|모양"), None, ("cable_stiffness_from_shape",)),
    ((_CABLE, r"\b(shape|sag\w*|hang\w*|slack|durchhang\w*)\b|たるみ|垂れ|形|下垂|처짐"), r"\bstiff\w*|硬さ", ("cable_shape",)),
    ((_PHOTO + r"|\bphotographs?\b", r"\bdisplacements?\b|変位|位移|변위", r"\bload\w*|荷重|载荷|載荷|하중"), None, ("dic_displacement", "cad_compare_photo")),
    ((_INSPECT, r"\b(baseline|good period)\b|調子|良い時|基线|基線|기준선"), None, ("drift_baseline", "drift_monitor")),
    ((_INSPECT, r"\bdrift\w*\b|ずれて|ずれが|漂移|드리프트"), r"\blog\b|記録", ("drift_monitor", "drift_baseline")),
    ((r"\b(log|record)\b|記録|日志|日誌|기록", r"\b(altered|tamper\w*|changed)\b|書き換え|改ざん|篡改|竄改|위조"), None, ("drift_audit_check",)),
    ((_SCRATCH, _GOOD_IMAGE), None, ("scratch_reference", "line_reference")),
    ((r"\bline defects?\b|線の欠陥|線状の欠陥|线状缺陷|線狀缺陷|선 결함", _GOOD_IMAGE), None, ("line_reference", "scratch_reference")),
    ((r"\b(cracks?|risse?)\b|ひび|線状の傷|亀裂|裂纹|裂紋|균열", r"\b(length|width|länge|breite)\b|長さ|幅|长度|長度|길이"), None, ("line_defects", "scratch_regions")),
    ((_SCRATCH, _FIND + r"|見つけ|찾|找"), _GOOD_IMAGE, ("scratch_regions", "line_defects")),
    ((r"\bgr[ea]y card\b|\bgraukarte\b|グレーカード|灰卡|그레이 ?카드",), None, ("illuminant_estimate", "white_balance")),
    ((r"\bwhite balance\b|\bweißabgleich\b|ホワイトバランス|白平衡|화이트 ?밸런스",), None, ("white_balance", "illuminant_estimate", "awb_gains")),
    ((_DROP, r"\b(contact angles?|kontaktwinkel)\b|接触角|接觸角|접촉각"), None, ("drop_contact_angles", "drop_shape_fit")),
    ((_DROP, r"\bbaseline\b|載っている|基线|基線|기준선"), None, ("drop_baseline_detect",)),
    ((_DROP, r"\b(profile|shape)\b|形|形状|모양"), r"\btension\b|張力|张力|장력", ("drop_profile", "drop_shape_fit")),
    ((r"\btanks?\b|タンク|水槽|水箱|탱크", r"\b(drain\w*|empt\w*|leer\w*)\b|抜け|排水|排空|배수"), None, ("tank_drain",)),
    ((_SMOKE, r"\b(exact|solution|puff)\b|かたまり|正解|精确解|精確解|정확한"), None, ("gaussian_puff",)),
    ((_SMOKE, r"\b(3-?d|volume)\b|立体|三次元|三维|三維|3차원"), None, ("scalar_transport_3d", "scalar_transport_2d")),
    ((_SMOKE, r"\b(flow|spread\w*|carried|wind|ausbreitung|strömung)\b|広が|流れ|扩散|擴散|퍼지"), None, ("scalar_transport_2d", "scalar_transport_3d")),
    ((r"\b(shallow water|sloshing in a bowl)\b|浅い水|浅水|淺水|얕은 물", r"\b(exact|solution)\b|正解|確かめ|精确|精確|정확"), None, ("thacker_bowl", "shallow_water_2d")),
    ((r"\b(water|spill\w*|wasser)\b|水|물", r"\b(floor|spill\w*|boden)\b|床|地面|바닥"), None, ("shallow_water_2d",)),
    ((_MADE_SURFACE, r"\brecipes?\b|\brezepte?\b|作り方|配方|레시피", r"\blist\b|一覧|列表|목록"), r"\bsteps?\b|工程", ("surface_recipes", "surface_parts")),
    ((_MADE_SURFACE, r"\bsteps?\b|\bschritte?\b|工程|步骤|步驟|단계"), None, ("surface_parts", "surface_recipes")),
    ((_MADE_SURFACE, r"\b(simulat\w*|grow\w*|generat\w*)\b|模擬|作った|作る|模拟|시뮬", r"\b(light|render\w*|illuminat\w*)\b|照明|写し|光照|조명"), None, ("surface_image", "grow_surface")),
    ((_MADE_SURFACE, r"\b(simulat\w*|grow\w*|generat\w*)\b|模擬|模拟|시뮬"), None, ("grow_surface", "surface_image")),
    # how the outline of good parts varies (1.3.9)
    ((_GOOD_PARTS, _OUTLINE, r"\b(correspond\w*|same number)\b|対応|对应|對應|대응"), None, ("good_shape_outline", "good_shape_model")),
    ((_GOOD_PARTS, _OUTLINE, r"\b(false alarms?|fehlalarm\w*)\b|誤報|虚警|误报|誤報|오경보"), None, ("good_shape_calibrate", "good_shape_inspect")),
    ((_GOOD_PARTS, _OUTLINE, r"\b(drift\w*|process changed|batch)\b|工程.*変わ|ロット|漂移|드리프트"), None, ("good_shape_drift", "good_shape_inspect")),
    ((_GOOD_PARTS, _OUTLINE, r"\b(learn\w*|vary|varies|variation|lernen|streu\w*)\b|学|覚え|ばらつき|学习|學習|학습"), None, ("good_shape_model", "good_shape_inspect")),
    ((_GOOD_PARTS, _OUTLINE, r"\b(inspect\w*|check\w*|compare\w*|differ\w*|deviat\w*|prüfen|abweich\w*)\b|検査|比べ|外れ|違|检查|檢查|검사"), None, ("good_shape_inspect", "good_shape_model")),
    # rows read one after another, holes in a depth image (1.3.9)
    ((_ROLLING, r"\b(simulat\w*|synthe\w*|mak(?:e|ing) a|test (?:picture|image)s?|erzeugen|simulier\w*)\b|模擬|作りたい|作る|模拟|시뮬"), None, ("rs_distort", "rs_correct")),
    ((_ROLLING, r"\b(vibrat\w*|shak\w*|wobbl\w*|straight (?:edge|line)|schwing\w*|gerade\w*)\b|振動|揺れ|直線|まっすぐ|振动|직선|진동"), None, ("rs_estimate_from_line", "rs_correct")),
    ((_ROLLING, r"\b(speeds?|velocit\w*|how fast|\w*geschwindigkeit)\b|速さ|速度|속도"), None, ("rs_estimate_motion", "rs_correct")),
    ((_ROLLING,), r"\b(what is|explain)\b|とは", ("rs_correct", "rs_estimate_motion")),
    ((r"\b(moving|moves|conveyor|bewegt\w*)\b|動く|動いて|流れる|移动|移動|움직이", r"\b(slant\w*|skew\w*|leans?|leaning|schief|schräg)\b|斜めに|傾いて|歪んで|倾斜|傾斜|기울", _PHOTO + r"|\bbild\w*"),
     r"\b(camera is|tilted camera)\b", ("rs_correct", "rs_estimate_motion")),
    ((r"\b(depth|range) (?:images?|maps?|pictures?|data)\b|\btiefenbild\w*|深度画像|距離画像|深度マップ|深度图|深度圖|깊이 ?(?:영상|이미지|맵)", r"\b(holes?|missing|gaps?|fill\w*|complet\w*|löcher\w*|lücken\w*)\b|穴|欠け|抜け|埋め|空洞|缺失|补全|補全|구멍|채우"),
     r"\b(measur\w*|drill\w*|diameter)\b|直径|測", ("depth_complete", "fill_holes")),
    # robot arms, coordinate frames, good and bad parts (1.3.7)
    ((_ROBOT, r"\b(writ(?:e|es|ing)|schreib\w*|handwriting)\b|字を書|書かせ|写字|寫字|글씨"),
     r"\b(files?|pose|program\w*|code|datei)\b|姿勢|位姿|ファイル|文件|檔案|자세|파일", ("arm_writing_path", "text_strokes", "arm_path")),
    ((r"\b(text|letters?|buchstaben)\b|文字|字を|글자|글씨", r"\b(strokes?|\w*striche?n?)\b|ペンで書|笔画|筆畫|펜으로"),
     r"\b(width|thick\w*|read\w*|segment\w*|robot\w*)\b|太さ|読|認識|识别|識別|" + _PHOTO, ("text_strokes",)),
    ((_ROBOT, r"\b(collid\w*|collisions?|hits?|clearance|stößt|kolli\w*)\b|ぶつか|衝突|干渉|碰到|碰撞|撞|부딪|충돌"),
     r"\b(grasp\w*|grip\w*|finger\w*|mobile|obstacles?)\b|把持|つか[みむん]|障害物|障碍|잡", ("arm_clearance",)),
    ((_ROBOT, _LINE, r"\b(errors?|far|off|deviat\w*|weicht|abweich\w*)\b|ずれ|誤差|误差|偏|벗어|오차"), _CAMERA, ("arm_path_error",)),
    ((_ROBOT, _PEN, _JOINT), None, ("arm_ik_pen", "arm_path")),
    ((_ROBOT, _PEN + r"|\b(tools?|werkzeuge?)\b|工具|공구", r"\b(attach\w*|mount\w*|put|add|fit|anbring\w*)\b|付け|装上|裝上|安装|달기|달고|붙이"),
     _CAMERA + "|" + _JOINT, ("arm_with_tool",)),
    ((_ROBOT, _LINE, r"\b(follow\w*|along|trac(?:e|ing)|folgt|folgen|entlang)\b|沿|なぞ|따라"),
     r"\b(floor|road|lane|optical)\b|床|道|ずれ|誤差|偏", ("arm_path", "arm_ik_pen")),
    ((_ROBOT, _JOINT, r"\b(speeds?|velocit\w*|\w*geschwindigkeit\w*)\b|速さ|速度|속도"), None, ("arm_jacobian",)),
    ((_ROBOT, r"\b(singular\w*|manipulability|singulär\w*)\b|特異|奇异|奇異|動けなくなる|특이"), None, ("arm_manipulability",)),
    ((r"\burdf\b", _ROBOT + r"|" + _OPEN), None, ("arm_from_urdf",)),
    ((r"\b(dh|denavit\w*)\b", _ROBOT + r"|\b(table|parameters?)\b|パラメータ|参数|參數"), None, ("arm_from_dh",)),
    ((r"(?<![a-z0-9])ur(?:3|5|10|16|20|30)e?(?![a-z0-9])|\buniversal robots\b",), r"\burdf\b", ("arm_preset",)),
    ((_ROBOT, _JOINT, r"\b(7|seven)[- ]?(?:axis|axes|joints?|dof|achs\w*)\b|[7七][軸轴]|7축|\bredundant\b|冗長"), None, ("arm_ik_numeric",)),
    ((_ROBOT, _JOINT, r"\b(bring\w*|reach\w*|inverse|erreich\w*)\b|持って(?:いく|行く)|届|逆運動|到达|到達|逆解|보내|역기구"),
     _PEN + r"|\b(speeds?|forward)\b|速", ("arm_ik", "arm_ik_numeric")),
    ((_ROBOT, _JOINT, r"\b(?:given|from the|from) (?:the )?joints?\b|\bforward\b|関節(?:の)?角度?から|関節の角度から|順運動|关节角度?求|關節角度?求|정기구"),
     r"\b(speeds?|velocit\w*|inverse|reach\w*)\b|速", ("arm_fk",)),
    ((_FRAMES, r"\b(trees?|baum)\b|の木|ツリー|树|樹|트리", r"\b(seen|from|lookup|lage|aus)\b|から見|求め|看|기준"), None, ("frame_lookup", "frame_tree")),
    ((_FRAMES, r"\b(connect\w*|link\w*|chain\w*|join\w*|verbind\w*|trees?)\b|つな[ぐげい]|繋|连|連|연결"), r"\b(seen|baum)\b|から見|看|기준", ("frame_tree", "frame_lookup")),
    ((_GOOD_PARTS, r"\b(how far|distance|entfernt|abstand)\b|離れ|多远|多遠|떨어"),
     r"\b(limits?|thresholds?|bad)\b|しきい|閾|不良|阈|불량|" + _PHOTO, ("mt_distance", "mt_space")),
    ((_GOOD_PARTS, _BAD_PARTS, r"\b(limit|threshold|cut-?off|\w*grenze)\b|しきい値|閾値|阈值|閾值|기준"),
     r"\b(features?|merkmale?|lower|upper)\b|特徴|特征|特徵|특징|上限|下限|" + _PHOTO, ("mt_limit", "mt_ranges")),
    ((_GOOD_PARTS, r"\b(learn\w*|train\w*|lernen)\b|学|覚え|배우|학습"), _BAD_PARTS + r"|\b(textures?|surfaces?)\b|表面|" + _PHOTO,
     ("mt_space", "patchdist_fit", "varmodel_fit")),
)

_BENT_PART = (r"\b(bent|flex\w*|deform\w*|warp\w*|bend\w*|soft|rubber|curved)\b|曲がっ|たわん|たわみ|ゆがん|歪んだ|変形し|変形する|反った|しなっ|柔らかい")
_POSTURE = r"\b(postures?|poses?|robot\w*|arms?|joints?|manipulators?)\b|姿勢|ロボット|アーム|腕|関節"
_BEAD = r"\b(beads?|curv\w+|cent(?:er|re) ?lines?|winding|wavy|hoses?|cables?|glue|sealant|weld\w*)\b|曲線|曲がった|曲がり|ビード|中心線|うねっ|ケーブル|ホース|接着剤|溶接|シール剤|くねっ"
_ROUGH = r"\b(rough\w*|surfaces?|faces?|elastic|height maps?|asperit\w*)\b|粗い|粗さ|粗面|ざらざら|凹凸|面どうし|面同士|表面|高さマップ|弾性|2 ?つの面|二つの面"
_STEP_EDGE = r"\b(edges?|steps?|borders?|boundar(?:y|ies))\b|エッジ|縁|段差|境目|境界"
#: 1.4.0 の機能 / The features of 1.4.0.
_TASKS_140 = (
    ((r"\b(why|reasons?|explain\w*|what (?:to do|can i do)|how (?:do|can) i fix)\b|なぜ|なんで|どうして|理由|原因|わけ",
      r"\b(results?|undecided|unsettled|uncertain|not (?:found|settled|measured|decided)|fail\w*|no answer|missing|measur\w*|inspection)\b"
      r"|結果|決まら|測れな|測れま|見つから|出ない|判定|答え"),
     r"\b(crash\w*|import\w*|install\w*|pipelines?|shader|window)\b|パイプライン|インストール|ウィンドウ|窓", ("explain_result",)),
    ((r"\b(roundness|lob(?:e|es|ing)|out[- ]of[- ]round\w*|how round|run ?out)\b|真円度|真円|丸さ|まるさ|どれくらい丸|どのくらい丸|三角おむすび|おむすび形",
      r"\b(measur\w*|check\w*|profile|holes?|shafts?|rings?|circles?|outlines?|parts?|discs?|disks?|bearings?|how|number|harmonics?|lobes?)\b"
      r"|測|調べ|穴|軸|輪郭|円|部品|どれくらい|どのくらい|山の数"),
     r"\b(regions?|blobs?|select\w*|filter\w*|table)\b|領域|選ぶ|選び|表に|一覧|3-?d|点群|1 ?本ずつ|長さ|\b(?:each|length)\b", ("roundness_profile", "circularity", "fit_circle_geometric")),
    ((r"\b(widths?|how wide|thickness|thick)\b|幅|太さ", _BEAD, _MEASURE), r"\b(text|strokes?|letters?|beam|spectr\w*|line profile|peaks?)\b|文字|ビーム|スペクトル|山の幅",
     ("measure_curved_width", "measure_pairs")),
    ((_BENT_PART, r"\b(straighten\w*|unbend\w*|rectif\w*|flatten\w*|undo)\b|まっすぐ|真っ直ぐ|真っすぐ|平らに戻|元の形|伸ばして比べ",
      _OBJ + r"|\b(match\w*|shape|picture|image)\b|型|絵|画像|製品|物"),
     r"\b(mesh|text|page|document|lens|label|can|bottle|sheet metal)\b|メッシュ|文字|書類|ページ|レンズ|ラベル|缶|ボトル|板金|展開",
     ("rectify_deformable_shape_match", "find_deformable_shape_model")),
    ((_BENT_PART, _FIND, _OBJ + r"|\b(shapes?|outlines?|templates?|objects?|gaskets?)\b|形|輪郭|型|製品|パッキン|物"),
     r"\b(stress|mesh|lines?|beads?|widths?|cables?|text|labels?|cans?|bottles?|surface normals?|curvature|straighten\w*|3-?d)\b"
     r"|応力|メッシュ|線|ビード|幅|ケーブル|文字|ラベル|缶|ボトル|曲率|まっすぐ|点群",
     ("find_deformable_shape_model", "rectify_deformable_shape_match")),
    ((r"\b(same|equal\w*|equally)\b|同じ|等し", r"\b(bright\w*|luminance|gr[ae]y|lightness)\b|明るさ|輝度|明度", _COLOUR, _STEP_EDGE), None,
     ("edges_color_sub_pix_dizenzo", "edges_color")),
    ((_COLOUR + r"|\b(red|green|blue|paints?)\b|塗り分け", _STEP_EDGE, r"\b(sub-?pixels?|precis\w*|accurate\w*|exact\w*|trace\w*|between)\b|サブピクセル|正確|精密|細かく|1 ?画素より|なぞ|の間"),
     r"\b(segment\w*|flat colou?r|palette|label\w*)\b|領域分割|ラベル", ("edges_color_sub_pix_dizenzo", "edges_color")),
    ((_STEP_EDGE, r"\b(uncertaint\w*|standard errors?|error bars?|nois[ey]\w*|how (?:sure|certain|reliable))\b|不確かさ|標準誤差|誤差つき|誤差付き|どれくらい確か|ざらつ|ノイズ(?:の多い|がある|があって|まじり)",
      r"\b(positions?|locat\w*|sub-?pixels?|fit\w*|measur\w*|where|precis\w*)\b|位置|サブピクセル|測|どこ|正確"),
     r"\b(depth|3-?d|colou?r\w*|remove|denoise)\b|奥行き|深度|色|取り除|消す|除去", ("edges_sub_pix_step", "edges_sub_pix")),
    ((r"\b(metrology|gaug\w*|probes?|callipers?|calipers?|measure lines?)\b|計測モデル|計測線|測定線|測る線|プローブ|キャリパ|メトロロジ",
      r"\b(first|last|strongest|select\w*|pick\w*|choos\w*|which|masks?|ignor\w*)\b|最初|最後|一番強い|選ぶ|選び|選んで|どの縁|マスク|無視",
      _STEP_EDGE + r"|\b(points?|masks?)\b|点|マスク"), None, ("apply_metrology_model_select", "apply_metrology_model")),
    ((r"\b(circles?|ellips\w*|radius|diameter)\b|円|楕円|半径|直径|圆|椭圆", r"\b(measur\w*|metrology|fit\w*|gaug\w*)\b|測|計測|求め|当てはめ|测量|计量|拟合",
      r"\b(only|ignor\w*|exclud\w*|reject\w*|skip\w*|avoid\w*|strongest|first|last|dark to (?:light|bright)|(?:light|bright) to dark)\b"
      r"|だけで|だけを使|無視|除いて|避けて|捨てた|使わない|一番強い|最初の|最後の|明から暗|暗から明|只|忽略|排除",
      _STEP_EDGE + r"|\b(part|reflections?|arc)\b|一部|反射|弧|捨てた点|边缘"),
     r"\b(outliers?|clouds?|3-?d|holes?|count\w*|hough)\b|外れ値|点群|穴|数え|個数", ("apply_metrology_model_select", "apply_metrology_model")),
    ((r"\bmetrology\b|計測モデル|计量模型|測定線|計測線|\bmeasured points?\b|測った点|測定点", r"\b(reject\w*|dropped|why|reasons?|select\w*|first|last|strongest)\b"
      r"|捨て|理由|選|採否|第一个|最后|最强"), None, ("apply_metrology_model_select", "apply_metrology_model")),
    ((r"\b(compliance|kernel|influence)\b|たわみやすさ|影響係数|カーネル|核|へこみ方", r"\b(elastic\w*|surface|half-?space|contact|love|load\w*|press\w*)\b|弾性|半空間|接触|荷重|押し|押す",),
     r"\b(blur|convolution|gaussian)\b|ぼか|畳み込み", ("love_kernel", "rough_contact")),
    ((r"\b(point|small|unit|square) (?:load|force|patch)\b|一点を押|1 ?点を押|1 ?マス|一部を押", r"\b(surface|sink\w*|deflect\w*|displace\w*|dent\w*|deform\w*)\b|沈|へこ|変位"),
     r"\b(beam|plate|cloth)\b|梁|布", ("love_kernel", "rough_contact")),
    ((r"\b(influence coefficients?|influence matrix|love'?s? (?:integral|solution|kernel))\b|影響係数|影响系数",), None,
     ("love_kernel", "boussinesq_surface_displacement")),
    ((r"\b(surface|half-?space|elastic\w*)\b|表面|半空間|半空间|弾性|弹性", r"\b(displace\w*|dent\w*|deflect\w*|sink\w*|indent\w*|deform\w*)\b|へこ|凹|沈|変位|変形|位移|变形",
      r"\b(pressures?|pressed|press|loads?|loaded|forces?|half-?space)\b|圧力|押し|押す|荷重|力をかけ|半空間|受压|压力|荷载"),
     r"\b(beams?|plates?|cloths?|sheets?|spheres?|balls?|cylinders?|rollers?|punch\w*|robots?|tactile|fingers?|depth (?:map|image)|inspect\w*|defects?)\b"
     r"|梁|板|布|球|円柱|円筒|ローラ|押し型|ロボット|触覚|指|傷|検査|欠陥",
     ("love_kernel", "boussinesq_surface_displacement", "rough_contact")),
    ((_ROUGH, r"\b(contact\w*|press\w* (?:together|against)|touch\w*|pressed)\b|接触|押し付け|押しつけ|触れ|当たる|押し当て",
      r"\b(pressures?|area|gaps?|elastic|real|rough\w*|forces?)\b|圧力|面積|すき間|隙間|弾性|力|粗"),
     r"\b(tactile|finger|gripper|robot|sensor|coins?|cells?|blobs?)\b|触覚|指|ロボット|センサ|コイン|細胞", ("rough_contact", "love_kernel")),
    ((r"\b(potential energy|gravitational energy|energy)\b|位置エネルギ|エネルギ", _POSTURE + r"|\b(gravit\w*|height)\b|重力|高さ", _POSTURE), None,
     ("potential_energy", "gravity_torque")),
    ((r"\b(least|less|lowest|minimum|minimal|smallest|easiest|little|low)\b|一番楽|楽な|最小|最も少な|少ない|小さい|負担",
      r"\b(effort|torques?|loads?|strain|motors?|gravity)\b|力|トルク|負荷|負担|重力|モータ|楽", _POSTURE), r"\b(rank\w*|scores?|compare\w*|costs?)\b|点数|採点|比べ|順位",
     ("least_effort_pose", "effort_cost", "gravity_torque")),
    ((r"\b(costs?|scores?|rank\w*|compare\w*|effort)\b|点数|採点|比べ|順位|コスト|負担を数", _POSTURE, r"\b(torques?|efforts?|travel|loads?|gravity|motion)\b|トルク|力|負担|負荷|動く量|重力"),
     None, ("effort_cost", "least_effort_pose", "gravity_torque")),
    ((r"\b(torques?|loads? on|hold\w*|weight|heavy|forces?)\b|トルク|支える|支えて|重さ|かかる力|自重|負荷", r"\b(gravity|weight|payloads?|heavy|own weight|hold\w* (?:up|still))\b|重力|重さ|自重|荷物|重い|支え",
      _POSTURE), r"\b(energy|vision|camera)\b|エネルギ|カメラ", ("gravity_torque", "effort_cost", "least_effort_pose")),
)

#: The operators of 1.4.1: people near a robot, depth pictures of a model and their noise, holes in a cut part.
#: 1.4.1 の op: ロボットの近くの人、モデルから作る深度の絵とその雑音、切った断面の穴。
_ROBOT = r"\b(robots?|cobots?|robot arm)\b|ロボット|机器人"
_DEPTH = r"\b(depth|range) (?:image|picture|map|camera|frame|sensor)s?\b|\bdepth\b|深度|奥行き"
_HOLES = r"\b(holes?|bores?|slots?|drill\w*)\b|穴|孔"
_TASKS_141 = (
    ((_ROBOT, r"\b(draw\w*|picture|plot|show|figure|map|visuali[sz]\w*)\b|図|絵|描|見える形",
      r"\b(safety|separation|protective|zones?|keep-?out|unseen|blind|people|persons?|humans?|workers?)\b|安全|離隔|人との|見えていない|死角|立ち入り"),
     r"\b(grasp\w*|grip\w*|joints?|trajector\w*)\b|つか|把持|関節|軌道", ("separation_picture", "separation_check")),
    ((r"\b(safety|separation|protective) (?:distances?|zones?)\b|安全距離|離隔距離|保護距離", r"\b(draw\w*|picture|plot|figure|visuali[sz]\w*)\b|図|絵|描"),
     r"\b(vehicles?|cars?|lanes?|driving|rss)\b|車|走行|運転", ("separation_picture", "separation_check")),
    ((_ROBOT, r"\b(people|persons?|humans?|workers?|someone|anyone|safety|separation|protective|cells?)\b|人|作業者|安全|離隔|人体",
      r"\b(close\w*|near\w*|distances?|far|separation|enter\w*|approach\w*|around)\b|近|距離|離れ|離隔|入って|周り|接近|距离"),
     r"\b(grasp\w*|grip\w*|humanoids?|imitat\w*|follow\w*|calibrat\w*|kinematic\w*)\b|つか|把持|人型|ヒューマノイド|まね|校正", ("separation_check", "separation_picture")),
    ((_DEPTH, r"\bnois[ey]\w*\b|ノイズ|雑音|噪声", r"\b(add\w*|simulat\w*|realistic|synthetic|put|like a real|generat\w*|make|give)\b|足|加え|付け|載せ|乗せ|模擬|本物らし|再現|添加"),
     r"\b(remov\w*|denois\w*|reduc\w*|clean\w*|smooth\w*)\b|取り除|消す|除去|減ら|滑らか", ("depth_noise", "depth_image")),
    ((_DEPTH, r"\b(render\w*|make|creat\w*|draw\w*|simulat\w*|synthetic|generat\w*)\b|作る|作り|描|生成|模擬|レンダ|渲染",
      r"\b(mesh\w*|3-?d|models?|cad|stl|scenes?|cameras?)\b|メッシュ|模型|モデル|3 ?次元|三次元|カメラ|网格"),
     r"\b(stereo|height ?maps?|terrain|points?|clouds?|decod\w*|carla|focus|normals?|estimat\w*|nois[ey]\w*|disparity|two (?:images|pictures|photos))\b"
     r"|ステレオ|視差|地形|点群|復号|焦点|ピント|法線|推定|ノイズ|雑音|写真から", ("depth_image", "view_render")),
    ((_HOLES, r"\b(cross-?sections?|sections?|cuts?|sliced?|mesh\w*|cad|stl|step (?:file|part)|part)\b|断面|切った|切り口|メッシュ|部品の|截面",
      r"\b(diameters?|widths?|lengths?|sizes?|dimensions?|measur\w*|radius|thick\w*|between)\b|直径|径|幅|長さ|寸法|測|大きさ|厚|間"),
     r"\b(fill\w*|clos\w*|remov\w*|images?|photos?|pictures?|count\w*|threads?|screws?)\b|埋め|塞|ふさ|取り除|画像|写真|数え|ねじ|ネジ", ("section_holes", "mesh_cut_by_plane")),
    ((r"\b(wall|web|ligament|material|thickness)\b|肉|壁|残り", r"\bbetween (?:the |two |neighbou?ring |adjacent )*(?:holes|bores|slots)\b|穴と穴の間|穴の間|隣の穴"),
     r"\b(images?|photos?|pictures?|pixels?)\b|画像|写真|画素", ("section_holes", "measure_pairs")),
    ((r"\b(slotted holes?|long holes?|oblong holes?|slots?)\b|長穴", r"\b(widths?|lengths?|sizes?|dimensions?|measur\w*)\b|幅|長さ|寸法|測"),
     r"\b(images?|photos?|pictures?|time|memory|parking|antenna)\b|画像|写真|時間|駐車|アンテナ", ("section_holes", "detect_shapes")),
)

#: (all of these must be named, none of these may be named, the operators, the best one first).
#: The operators of 1.4.2: recordings of sound and dimensions of a cut sheet. / 1.4.2 の op: 音の録音と、切った板の寸法。
_SOUND = r"\b(sounds?|audio|noise levels?|loud\w*|microphones?|mics?|recordings?)\b|音|騒音|録音|マイク|声|声音|噪音"
_NOT_SOUND = r"\b(images?|photos?|pictures?|videos?|ultraso\w*)\b|画像|写真|動画|超音波"
_TASKS_142 = (
    ((r"\b(wav|recordings?|audio files?|sound files?)\b|録音|音声ファイル|音のファイル|录音", r"\b(open|read|load|import|channels?)\b|開|読|チャンネル|打开"),
     _NOT_SOUND + r"|\b(write|save|export)\b|書|保存", ("read_wav_channels", "read_wav")),
    ((_SOUND, r"\b(calibrat\w*|pascals?|spl)\b|校正|パスカル|音圧"), _NOT_SOUND + r"|\b(cameras?|lens\w*)\b|カメラ|レンズ",
     ("calibrate_sound_pressure",)),
    ((_SOUND + r"|うるさ|\bmachines?\b|機械", r"\b(when|how long|intervals?|duration)\b|いつ|時間|区間", r"\b(loud\w*|above|over|exceed\w*|quiet\w*)\b|うるさ|大き|超え|静か"),
     _NOT_SOUND, ("signal_level_intervals",)),
    ((_SOUND + r"|\bhz\b|ヘルツ", r"\bspectrograms?\b|スペクトログラム|声谱|频谱图"), _NOT_SOUND, ("spectrogram_calibrated", "spectrogram")),
    ((r"\b(sheet metal|sheets?|plates?|brackets?)\b|板金|板", r"\b(bent|bends?|bending|folded|unfold\w*|flat (?:length|pattern)|developed length)\b|曲げ|展開"),
     r"\b(mesh\w*|cylinders?|origami|images?|photos?|stress|deflect\w*|force|stiffness)\b|メッシュ|円筒|折り紙|画像|写真|応力|たわみ|力|剛性", ("bent_sheet",)),
    ((r"\b(sections?|cross-?sections?|profiles?|extrusions?)\b|断面|切り口|截面", r"\b(wall\w*|thick\w*|thin\w*)\b|肉厚|厚|薄"),
     r"\b(images?|photos?|pictures?|volumes?|ct|holes?|films?|optical)\b|画像|写真|体積|ボリューム|穴|膜", ("section_wall_thickness", "vol_wall_thickness")),
)

#: 1.4.3: the grey values inside one region.
_TASKS_143 = (
    ((r"\b(gr[ea]y (values?|levels?|statistics)|brightness|intensit(y|ies))\b|明るさ|輝度|濃淡", r"\b(mean|average|deviation|statistics|min\w*|max\w*)\b|平均|標準偏差|統計|最大|最小",
      r"\b(regions?|blobs?|inside|masked?)\b|領域|の中|マスク"),
     r"\b(select\w*|threshold\w*|segment\w*|replac\w*|fill\w*|colou?rs?|lamps?|glare|video|frames?|volumes?|local|filter\w*)\b|選|しきい|置き換え|塗|色|ランプ|動画|体積|局所",
     ("gray_features", "intensity")),
)

#: 1.4.5: the operators that got one shared name. / 1.4.5: 1 つの名前にまとまった op。
_TASKS_145 = (
    ((r"\bnois[ey]\w*\b|ノイズ|雑音", r"\b(remov\w*|clean\w*|reduc\w*|delet\w*|eras\w*)\b|消|除|取り|減", r"\b(regions?|masks?|binary)\b|領域|マスク|二値|2値"),
     r"\b(sound|audio|signal|point cloud|volume|depth|ct|3-?d|labels?|contours?)\b|音|信号|点群|体積|奥行|深度|立体|輪郭",
     ("opening_circle", "median_image", "bilateral")),
    ((r"\b(binar\w*|threshold\w*)\b|二値化|2値化|しきい値|閾値", r"\bautomatic\w*\b|自動"),
     r"\b(local\w*|adaptive\w*|uneven\w*|multi\w*|hysteresis|edges?|colou?r\w*|volumes?|3-?d|shading|video|depth)\b|局所|適応|ムラ|むら|複数|エッジ|カラー|体積|動画|奥行",
     ("otsu",)),
    ((r"\b(add|make|simulat\w*|synthetic)\b|足|加え|(?<!片)付け|のせ|合成", r"\b(nois[ey]\w*|grain\w*)\b|ノイズ|雑音|ざらざら", _IMG),
     r"\b(remov\w*|denois\w*|reduc\w*|clean\w*|clear\w*|tidy\w*|eliminat\w*|suppress\w*|filter\w*|smooth\w*|get(?:ting)? rid|fix\w*|wip(?:e|ed|ing)|better|sharp\w*|without|less|depth|salt|sound|audio)\b|除|消|減|取り|取る|きれい|綺麗|抑え|なくす|なくし|無くす|無くし|直す|見やす|滑らか|なめらか|掃除|片付|片づけ|落とす|落とし|奥行|深度|ごま塩|音声|録音", ("add_gaussian_noise",)),
    ((r"\bpixels?\b|画素|ピクセル", r"\b(between|within)\b|間|範囲", r"\b(two (?:limits|thresholds|values|levels)|limits|range|bright\w*|gr[ea]y)\b|上限|下限|明るさ|輝度|濃度"),
     r"\b(distance|how (?:many|far)|registration|shift|frames?|hysteresis|interpolat\w*|gap|middle|midpoint)\b|真ん中|距離|何画素|補間|動画|ずれ", ("band_threshold",)),
    ((r"\b(convex|rubber band)\b|凸|へこみを埋め|輪ゴム", r"\b(regions?|shapes?|blobs?|masks?|objects?|fill\w*)\b|領域|形|マスク|埋め"),
     r"\b(lens\w*|mirrors?|mesh\w*|points?|3-?d|contours?|polygons?|defects?|select\w*|measure\w*|ratio|convexity|count\w*|numbers?|how many|parts?|bumps?)\b|レンズ|鏡|メッシュ|点|立体|輪郭|多角形|測|選|度合|数|いくつ|何個|欠陥|凸部|凸凹|凹凸", ("convex_fill_mask",)),
    ((r"\b(fourier|fft|frequency content|spectrum)\b|フーリエ|周波数|スペクトル", _IMG + r"|\b2-?d\b", r"\bphases?\b|位相"),
     r"\b(shift|unwrap\w*|fringes?|correlation|correct\w*|sound|audio)\b|ずれ|縞|相関|アンラップ", ("fft_phase_display",)),
    ((r"\b(fourier|fft|frequency content|spectrum)\b|フーリエ|周波数の強さ", _IMG + r"|\b2-?d\b", r"\b(show|see|display|view|magnitude|power|look)\b|表示|見|強さ"),
     r"\b(phases?|inverse|filter\w*|remov\w*|back|sound|audio|colou?r|wavelength|light)\b|位相|逆|フィルタ|除|戻|音声|波長|光", ("fft_log_magnitude",)),
    ((r"\b(thin|fine|narrow)\b|細い|細かい枝", r"\b(branch\w*|fib(?:re|er)s?|nerves?|neurites?|dendrites?|vessels?)\b|枝|繊維|神経|血管"),
     r"\b(measur\w*|width|count\w*|length|diameter|3-?d|volumes?)\b|測|幅|数|長さ|直径|体積|立体", ("meijering", "sk_frangi")),
    ((r"\b(middle|midpoint|halfway)\b|真ん中|中間の値", r"\b(dark\w*|low\w*|min\w*)\b|暗|最小", r"\b(bright\w*|high\w*|max\w*)\b|明る|最大"),
     r"\b(threshold\w*|edges?|time|frames?)\b|しきい|エッジ|時間", ("percentile_midpoint",)),
    ((r"\b(fourier|fft)\b|フーリエ", r"\breal (?:part|component)\b|実部"), r"\b(inverse|phases?)\b|逆|位相", ("fft_real_magnitude",)),
    ((r"\bsignals?\b|信号", r"\b(when|how long|intervals?|duration)\b|いつ|時間|区間", r"\b(above|over|exceed\w*|below|under)\b|超え|上回|下回"),
     r"\b(images?|traffic|lamps?)\b|画像|交通|信号機|ランプ", ("signal_level_intervals",)),
    ((_SOUND + r"|\bpitch\w*\b", r"デシベル|\b(decibels?|db)\b", r"\b(pitch\w*|frequenc\w*)\b|高さ|周波数", r"\btime\b|時間"), _NOT_SOUND,
     ("spectrogram_calibrated", "spectrogram")),
    ((r"\bwalls?\b|壁|肉", r"\b(thick\w*|thin\w*)\b|厚", r"\bcut (?:part|piece|open)\b|切った"),
     r"\b(images?|volumes?|ct|holes?|rooms?|buildings?)\b|画像|穴|部屋|建物", ("section_wall_thickness", "vol_wall_thickness")),
)

TASKS = _TASKS_145 + _TASKS_143 + _TASKS_142 + _TASKS_141 + _TASKS_140 + _TASKS_NAMED_DATA + (
    # touching objects before plain counting: the first task that matches wins the first places
    ((_TOUCH, _SPLIT + "|" + _COUNT + "|" + _OBJ), r"\b(pads?|screen|sensor|force|tactile|robot|graph|lens|points?|noise)\b|力|センサ|触覚|パッド|" + _3D,
     ("blob_count_interval", "xsk2_h_maxima", "blob_split")),
    ((_TOUCH, _SPLIT, _3D), None, ("separate_touching",)),
    ((_COUNT, _OBJ + "|" + _IMG), _TOUCH + r"|\b(channels?|photons?|corners?|features?|levels?|colou?rs?|arms?|why|wrong|branch\w*|labels?|edges?|contours?|neurons?|graph)\b|"
     r"光子|特徴|チャンネル|コーナー|なぜ|おかしい|間違|違う|枝|鋳物|" + _3D, ("blob_count", "count_obj", "blob_count_interval")),
    # noise and sharpness
    ((r"\b(nois[ey]\w*|grainy|graininess|speckl\w*|salt and pepper|sandy)\b|ノイズ|雑音|ざらざら|ザラザラ|ざらつ|ザラつ|粒状感|砂嵐", _FIX),
     r"\b(sound|audio|signal|point cloud|sinogram|volume|depth|ct|how|estimat\w*|measur\w*|read|shot|video|frames?)\b|音|信号|点群|体積|測|見積|推定|動画|深度|エッジ",
     ("median_image", "bilateral", "macro_denoise")),
    ((r"\bnois[ey]\w*\b|ノイズ|雑音", r"\b(how|measur\w*|estimat\w*|amount|level|much|strong)\b|どれくらい|どのくらい|量|測|見積|推定|強さ"),
     r"\b(remov\w*|reduc\w*|sensor|budget|camera|shot|lock-?in|quantum|photons?)\b|除去|センサ|カメラ|光子", ("noise_sigma", "estimate_noise")),
    ((r"\b(blurr?y|blurred|blur|fuzzy|soft|out of focus|not sharp|unsharp)\b|ぼけ|ぼやけ|ボケ|にじん",
      r"\b(sharp\w*|sharpen\w*|fix\w*|clear\w*|crisp\w*|restor\w*|deblur\w*|improv\w*|rescue|repair\w*)\b|くっきり|はっきり|シャープ|直|戻|鮮明|復元|改善"),
     r"\b(mask|motion|lens|psf|simulat\w*)\b|レンズ|手ぶれ|手ブレ", ("unsharp", "iv_richardson_lucy", "cv_sharpen")),
    ((r"\b(in focus|focus(?:s?ed)?|sharp enough|blurr?y|sharpness)\b|ピント|ピンぼけ|ピンボケ|ぼけて", r"\b(is|are|check\w*|whether|if|test\w*|how|measur\w*|find|which)\b|合って|合う|確か|調べ|判定|かどうか|測|確認|いるか|ないか"),
     r"\b(lens|pixel|depth|stack|fix|refocus|height|make|diffraction)\b|レンズ|深度|高さ|直|くっきり", ("sk_blur_effect", "xcv2_lap_var", "frame_quality")),
    # geometry of the picture
    ((r"\b(tilt\w*|crooked|slant\w*|skew\w*|askew|not straight|leaning)\b|傾い|斜め|ななめ|曲がっ|傾き", r"\b(straight\w*|correct\w*|fix\w*|level\w*|deskew\w*|upright)\b|まっすぐ|真っ直ぐ|真っすぐ|直し|直す|補正|水平"),
     r"\b(camera|lens|road|sensor)\b|カメラ|レンズ", ("deskew", "rotate_image")),
    ((r"\b(rotat\w*|turn\w*|spin)\b|回転|回す|回し|回して|まわし|まわす", _IMG + r"|\b(degrees?|clockwise|sideways|upside)\b|°|度"),
     r"\b(symmetr\w*|cent(?:er|re) of|camera|matrix|pose|vehicle|speed|into|turn on|black|gray|grey|white|colou?r)\b|対称|中心|カメラ|行列|姿勢|速度",
     ("rotate_image",)),
    ((r"\b(smaller|bigger|larger|shrink\w*|enlarg\w*|resiz\w*|scale (?:it |the image )?(?:down|up)|half (?:the )?size|size of (?:the|an|my) (?:image|picture|photo))\b"
      r"|小さく|大きく|縮小|拡大|リサイズ|サイズを変|サイズ変更|半分の大きさ", _IMG), r"\b(window|holes?|region|objects?|parts?|file size)\b|窓|ウィンドウ|穴|領域|部品|容量",
     ("zoom_image_factor", "zoom_image_size")),
    ((r"\b(crop\w*|cut(?:ting)? (?:out|off)|trim\w*|only the (?:middle|cent(?:er|re)|left|right|top|bottom))\b|切り抜|切り出|切り取|トリミング",),
     r"\b(contours?|volume|text|background|circle|word)\b|輪郭|体積|文字|背景|3次元", ("it_crop_rectangle1", "it_crop_part", "crop_rectangle2")),
    ((r"\b(mirror\w*|flip\w*)\b|左右反転|上下反転|反転させ|裏返", _IMG), r"\b(lens|telescope|convex|label)\b|レンズ|凸面", ("mirror_image",)),
    ((r"\bbackgrounds?\b|背景", r"\b(cut\w*|separat\w*|remov\w*|isolat\w*|extract\w*|split\w*)\b|切り|分け|分離|抜き|抜く|消し|消す|だけ", _OBJ + r"|\b(foreground|person|cut\w* out)\b|物|人"),
     r"\b(uneven\w*|shading|light\w*|noise|audio|video|frames?|spectr\w*|fluoresc\w*)\b|ムラ|むら|照明|動画|ノイズ", ("otsu", "xcv_grabcut", "threshold")),
    # brightness and colour
    ((r"\b(dark|darker|dim|underexposed|brighter|brighten\w*|lighten\w*)\b|暗い|暗く|暗すぎ|明るく", r"\b(make|making|fix\w*|bright\w*|lighten\w*|too|correct\w*|improv\w*)\b|明る|直|補正|すぎ|見やす"),
     r"\b(field|current|frames?|corners?|edges?|parts of|side|shadows?|spots?|half|uneven|screen)\b|片側|隅|ムラ|むら|影|暗視野|部分|画面",
     ("gamma_image", "clahe", "equalize")),
    ((r"\b(contrast|washed[ -]?out|faded|hazy)\b|コントラスト|白っぽ|色あせ|かすんで|めりはり|メリハリ", r"\b(more|increas\w*|rais\w*|improv\w*|enhanc\w*|stretch\w*|boost\w*|higher|stronger|fix\w*|low|make)\b|上げ|強|高|改善|直|はっきり|出し"),
     r"\b(phase|lens|mtf|measur\w*|sensitiv\w*|illusion)\b|位相|レンズ|測", ("clahe", "xpil_autocontrast", "equalize")),
    ((r"\b(uneven\w*|shading|shadow\w*|vignett\w*|darker (?:side|corners?|edges?)|(?:side|corners?|edges?|half)\b.*\bdarker|illumination|lighting)\b|ムラ|むら|影|照明|周辺減光|片側だけ暗|隅が暗|まだら",
      _FIX + r"|\b(darker|background)\b|暗|明る|そろえ|揃え|均"), r"\b(simulat\w*|ring|dome|coaxial|darkfield|design|angle|choose|which|light source)\b|選|リング|ドーム|同軸|設計|どの照明|影の長さ|暗視野|明視野",
     ("background_flatten", "flat_field_correct", "sk_rolling_ball")),
    ((r"\b(black[ -]and[ -]white|two colou?rs|only black|pure black)\b|白黒|白と黒|2色|二色|2値|二値", r"\b(make|turn\w*|convert\w*|into|mask|to|image|picture)\b|する|して|したい|変え|変換|分け|化"),
     r"\b(gr[ae]y\w*|colou?rize|film)\b|グレー|灰色|カラー化|検出器", ("otsu", "threshold", "sk_sauvola")),
    ((r"\b(false|pseudo)[ -]?colou?r\w*\b|\bheat ?map\b|疑似カラー|擬似カラー|ヒートマップ|色で強さ",), r"\bmetric\b|指標", ("apply_cmap", "color_lut", "annotate_colorbar")),
    # masks
    ((r"\b(tiny|small|little|minor)\b.*\b(specks?|dots?|spots?|blobs?|objects?|pieces?|regions?|bits|islands?|particles?)\b|\b(specks?|crumbs?|debris|dust)\b"
      r"|小さい(ゴミ|ごみ|点|粒|領域|もの|塊|斑点)|小さな(ゴミ|ごみ|点|粒|領域|もの|塊|斑点)|細かい(ゴミ|ごみ|点|粒)|ゴミ|ごみ|ほこり|ホコリ|埃", _FIX), r"\bholes?\b|" + _COUNT,
     ("remove_small", "opening_circle", "blob_select")),
    ((r"\b(big+est|largest|main) (?:\w+ )?(?:object|part|piece|blob|region|one|item|component|shape)\w*\b|(?:一番|いちばん|最も)大きい|最大の(?:部品|物|領域|塊|もの)", r"\b(keep\w*|only|select\w*|pick\w*|leav\w*|extract\w*|isolat\w*)\b|残|だけ|選|取り出|抜き出"),
     _3D, ("select_largest", "blob_select_largest")),
    ((r"\b(holes?|gaps?)\b|穴|隙間|すき間|すきま|抜け", r"\b(fill\w*|clos\w*|plug\w*)\b|埋め|うめ|塞|ふさ"), r"\b(depth|terrain|dem|mesh|point|data)\b|深度|地形|メッシュ|点群|" + _3D, ("fill_holes", "fill_up", "closing_circle")),
    # defects
    ((r"\b(scratch\w*|crack\w*|scrape\w*|hairline)\b|傷|キズ|きず|ひび|ヒビ|割れ目|クラック|亀裂", _FIND + "|" + _MEASURE + r"|\blength\b|長さ"),
     r"\b(growth|simulat\w*|paris|tip|stress|generat\w*|render\w*)\b|進展|応力|合成", ("bothat", "tophat", "lines_gauss")),
    ((r"\b(stain\w*|dirt\w*|smudge\w*|blemish\w*|discolou?r\w*|dark spots?|marks)\b|シミ|しみ|染み|汚れ|斑点|変色|よごれ", _FIND), r"\b(cell|tissue|histolog\w*)\b|染色|細胞", ("background_flatten", "bothat", "tophat")),
    # comparing
    ((r"\b(align\w*|register\w*|shift\w*|offset|line up|moved)\b|ずれ|ズレ|位置合わせ|位置を合わせ", r"\b(two|both|images|pictures|photos|shots)\b|2枚|二枚|両方|2つの画像|画像の"),
     r"\b(clouds?|3-?d|moire|lens|focus|phase shift|cad)\b|点群|モアレ|レンズ|位相シフト|焦点|用の?(?:マーク|印)", ("phase_correlation_shift", "register_image", "abs_diff_image")),
    ((r"\b(chang\w*|differ\w*|compar\w*|missing|deviat\w*)\b|違い|違う|異な|差分|差を|変わった|変化|比べ|比較|間違い探し|間違いさがし",
      r"\b(two|between|before|after|golden|reference|good|master|other|sample|original|second)\b|2枚|二枚|2つの|二つの|前|良品|見本|基準|お手本|手本|正常|元の"),
     r"\b(similar\w*|ssim|psnr|colou?rs?|side by side|next to|lens(?:es)?|depth|format|curves?|graphs?|filters?|prescriptions?|material|spectr\w*)\b|並べ|色差|レンズ|グラフ|曲線|スペクトル|類似|点群",
     ("abs_diff_image", "compare_to_golden", "ssim_map")),
    ((r"\b(side[ -]by[ -]side|next to each other|beside each other|in one figure)\b|並べ", _IMG + r"|\b(before|after|two)\b|前後|結果"), r"\bwindows?\b|窓|ウィンドウ|並べ替え", ("compare_frame", "annotate_figure_grid")),
    ((r"\b(template|logo|same (?:part|pattern|shape|picture)|this (?:part|pattern|shape|piece)|small(?:er)? (?:picture|image|piece))\b|見本|テンプレート|同じ(?:模様|部品|形|絵|マーク)|ロゴ|この(?:模様|部品|形|マーク)",
      r"\b(where|find\w*|locat\w*|appear\w*|search\w*|position)\b|どこ|位置|探|見つけ|さが"), r"\b(3-?d|cad|cloud|make|resize)\b|点群|3次元|小さくする", ("ncc_locate", "find_ncc_models", "shape_locate")),
    ((r"\b(alignment|registration|fiducial|reference|position(?:ing)?) marks?\b|位置合わせ(?:用)?の?(?:マーク|印|目印)|アライメントマーク|目印", _FIND), None, ("ncc_locate", "shape_locate", "find_ncc_models")),
    # shapes and measuring
    ((r"\b(circles?|dis[ck]s?|holes?)\b|円|丸|穴", r"\b(cent(?:er|re)s?|size|big|large|wide)\b|中心|大きさ|サイズ", _MEASURE), r"\b(friction|between|fill\w*|cloud|two)\b|間|二つ|2つ|点群|摩擦|埋め|楕円",
     ("fit_circle_xld", "area_center", "diameter_region")),
    ((r"\b(length|how long)\b|長さ|全長", _OBJ, _MEASURE), r"\b(focal|wave|path|scratch\w*|crack\w*|time|curve|cable)\b|焦点|波長|経路|傷|キズ|きず|ひび|時間|曲線", ("measure_pairs", "diameter_region", "mm_per_px_from_reference")),
    ((r"\b(round|circular|circles?|dis[ck]s?|rings?)\b|円|丸い|まるい|丸を|円形", r"\b(find\w*|detect\w*|locat\w*|search\w*)\b|見つけ|検出|探|さが"), r"\b(cloud|sphere|3-?d|friction|packing)\b|点群|球|楕円|円筒|円錐|摩擦",
     ("hough_circle_trans", "cv_hough_circles", "circularity")),
    ((r"\b(outlines?|contours?|silhouettes?|borders? of|boundar(?:y|ies) of)\b|輪郭|ふち|縁を|外形", _FIND + r"|\b(extract\w*|trac\w*|draw\w*|get\w*)\b|取り出|抽出|なぞ|描|取りたい|取る"), r"\b(smooth\w*|lens|text|annotat\w*|3-?d|fit\w*|length|simplif\w*|count\w*|drawing)\b|平滑|レンズ|当てはめ|長さ|滑らか|数え|図面",
     ("edges_sub_pix", "canny", "edges_image")),
    ((r"\b(diameter|radius)\b|直径|外径|内径|半径", _MEASURE + r"|\b(hole|disc|washer|circle|ring|part)\b|穴|円|ワッシャ|部品"), r"\b(lens|beam|fib(?:er|re)|airy|curvature|mode|point cloud|aperture)\b|レンズ|ビーム|ファイバ|曲率|点群",
     ("fit_circle_xld", "diameter_region", "edges_sub_pix")),
    ((r"\b(distance|how far|spacing|gap)\b|距離|間隔|離れ", _OBJ + r"|\b(cent(?:er|re)s?|circles?|points?)\b|中心|円|点", r"\b(between|apart|from|two)\b|間|二つ|2つ|まで|どうし|同士|中心"),
     r"\b(camera|depth|3-?d|disparity|lens|stereo|clouds?|curves?|working|vehicles?|lines?|planes?)\b|カメラ|深度|レンズ|ステレオ|点群|曲線|車|直線|平面", ("blob_features", "area_center", "table_px_to_mm")),
    ((r"\b(area|how big|how large|size)\b|面積|大きさ", _OBJ, _MEASURE + r"|\b(area|of|each)\b|面積|それぞれ|ごと"), r"\b(resiz\w*|mak\w*|chang\w*|bigger|smaller|fraction|surface area|distribution|pore|image size)\b|変え|分布|合わせ|表面積|揃え|検出",
     ("blob_features", "area_center")),
    ((r"\b(width|widest|narrowest)\b|幅|太さ", r"\b(curved?|curving|along|cent(?:er|re)\s*line)\b|曲線|中心線|沿",
      r"\b(beads?|wires?|grooves?|cracks?|lines?|strips?|curved?)\b|ビード|線|溝|ひび|曲線"), "",
     ("measure_curved_width",)),
    ((r"\b(width|wide|thick\w*|narrow\w*)\b|幅|太さ|厚み|厚さ", _MEASURE + "|" + _OBJ + r"|\b(wire|line|bar|rib|strip|thread|of)\b|線|棒"), r"\b(film|coat\w*|lens|layers?|slit|beam|band|line ?width|3-?d|pulse|image|window|scratch\w*|crack\w*|cuts?)\b|膜|塗|レンズ|層|スリット|パルス|視野|傷|きず|キズ|切断",
     ("measure_pairs", "get_region_thickness", "local_thickness")),
    ((r"\b(angle|tilt|orientation|which way|which direction|direction|pointing|rotated|facing|crooked|slanted|straight)\b|傾き|角度|向き|方向|何度", _OBJ, _MEASURE + r"|\b(which|angle of|check\w*|whether|if|is)\b|向い"),
     r"\b(straighten\w*|fix\w*|camera|lens|light|gradient|contact|steer\w*|fringe|polari\w*|chief|scatter\w*|rays?)\b|カメラ|レンズ|照明|光|勾配|接触角|操舵|偏光", ("orientation_region", "xg_orientation", "orientation_xld")),
    # reading
    ((r"\b(qr|bar ?codes?|data ?matrix)\b|qr|バーコード|データマトリク", r"\b(read\w*|scan\w*|decod\w*|what)\b|読|デコード|スキャン"), r"\b(profile|grade\w*|quality|print\w*|make|encode)\b|品質|作|評価", ("symbol_read", "qr_read", "decode_barcode")),
    ((r"\b(texts?|letters?|writing|words?|characters?|serial number|digits?|numbers? (?:printed|on|engraved)|lettering|expiry date)\b|文字|刻印|印字|数字|番号|日付|文章", r"\b(read\w*|recogni[sz]\w*|extract\w*|ocr|what does)\b|読|認識|識別"),
     r"\b(qr|bar ?codes?|seven|segment|gauge|file)\b|バーコード|QR|qr|7セグ|セグメント|メーター|ファイル", ("ocr_read_line", "ocr_segment_line", "text_lines")),
    # figures for a report
    ((r"\b(scale ?bars?|rulers?)\b|縮尺|スケールバー|目盛り?を", r"\b(add\w*|draw\w*|put\w*|insert\w*|show\w*|with|plac\w*)\b|入れ|付け|つけ|描|追加|載せ|表示"), r"\b(3-?d|gray)\b|3次元", ("annotate_scale_bar", "scale_bar")),
    ((r"\b(arrows?|dimension lines?|dimensions|callouts?|labels?|captions?|notes?)\b|矢印|寸法線|寸法|ラベル|注釈|説明の文字|引き出し線", r"\b(add\w*|draw\w*|put\w*|insert\w*|annotat\w*|writ\w*|plac\w*|mark\w*)\b|入れ|描|付け|つけ|書き|引く|引き|追加|載せ"),
     r"\b(3-?d|lens|components?|connected|read|class|train\w*)\b|レンズ|3次元|連結|学習|番号を付|読", ("annotate_leader", "annotate_dimension", "arrow")),
    # whole tasks
    ((r"\b(folders?|director(?:y|ies)|(?:all|many|every|multiple|hundreds? of|thousands? of|lots of)(?: \w+){0,2} (?:files?|images?|pictures?|photos?)|batch\w*|each (?:file|image|photo|picture))\b"
      r"|フォルダ|まとめて|一括|(?:全部|全て|すべて|たくさん|大量|多数|複数|何枚も|何百枚も)の?(?:の)?(?:画像|写真|ファイル|枚)|画像を全部|写真を全部",),
     r"\b(open\w*|point|align\w*|stack\w*|averag\w*|merg\w*|normali[sz]\w*|gradient|window\w*|stitch\w*|sources?|adversarial|clouds?)\b|(?:1|一|ひと)つの|グループ|開く|重ね|平均|合成|窓|つなぎ|繋ぎ|並べ|位置合わせ", ("inspect_batch",)),
    ((r"\b(why|reason|cause|wrong|strange|odd|weird|incorrect|unexpected|debug\w*|troubleshoot\w*)\b|なぜ|どうして|おかし|原因|変な|変だ|合わない|間違って",
      r"\b(results?|counts?|measure\w*|answers?|values?|numbers?|outputs?|pipelines?|steps?|processing|empty)\b|結果|数|値|測定|計測|処理|手順|出力"),
     r"\b(fault|fract\w*|machine|vibration|camera shake|bearing)\b|故障|破壊|振動|軸受", ("diagnose_stages", "fallbacks", "explain_pipeline")),
    ((r"\b(lens(?:es)?|focal length|cameras?)\b|レンズ|焦点距離|カメラ", r"\b(which|choos\w*|need|select\w*|suitable|pick\w*|buy|right|enough|recommend\w*)\b|どの|どれ|選|必要|決め|何ミリ|買|足り|見える"),
     r"\b(diffraction|sharp|distort\w*|calibrat\w*|drawings?|sign\w*|glass|coating|robot|mtf|surfaces?|design|optimi[sz]\w*|glasses|align|polari\w*|2d|pose|conventions?)\b|歪|校正|図面|ガラス|設計|最適化|被写界深度|姿勢|位置|回折|偏光|面を",
     ("system_feasibility", "system_geometry", "optical_budget")),
    ((r"\b(distort\w*|barrel|bent lines|fish-?eye)\b|歪み|ゆがみ|歪ん|ゆがん", _FIX + r"|\b(undo\w*|undistort\w*|straight\w*)\b|まっすぐ", r"\b(lens|camera|image|picture|photo|barrel|fish-?eye)\b|レンズ|カメラ|" + _IMG),
     r"\b(harmonic|calibrat\w*|points|perspective)\b|校正|点の|台形", ("undistort_image", "change_radial_distortion_image")),
    ((r"\b(calibrat\w*)\b|校正|較正|キャリブレーション|キャリブ", r"\bcameras?\b|カメラ"), r"\b(stereo|hand|eye|plenoptic|two|photon|photometric|colou?r|radiometric|light)\b|ステレオ|ハンド|ロボット|色|光|2台|二台|不確か|次の",
     ("camera_calibration", "camera_calibration_lm")),
    # R087 SELECT-SHAPE: keep or choose regions by a feature. object_select (1.3.6) takes every feature and joined conditions, so it is first.
    ((_KEEP,
      r"\b(area|size|circular\w*|round\w*|compact\w*|elongat\w*|aspect|shapes?|rectangular\w*|convex\w*|(?:big|large|small|bright|dark) (?:\w+ )?(?:objects?|parts?|regions?|particles?)|fläche|rundheit|großen objekte)\b"
      r"|面積|大きさ|サイズ|円形|丸い|丸さ|真円|細長|形状|形で|矩形|凸|(?:大きい|大きくて明るい|明るい|暗い)(?:物|部品|領域)|面积|圆度|圓度|大的物[体體]|면적|원형도|큰 물체"),
     r"\b(lens|contours?|konturen?|xld|3-?d|points?|colou?rs?|images?|pictures?|how|measur\w*|largest|biggest|font|file|tables?|gaussians?|clouds?)\b|輪郭|轮廓|輪廓|윤곽|レンズ|点群|点云|點雲|점군|色|画像|写真|图像|影像|知り|測|計|一番|最大|ファイル|表に|成表|표로",
     ("object_select", "select_shape", "blob_select")),
)

_COMPILED = None


def _tasks():
    global _COMPILED
    if _COMPILED is None:
        _COMPILED = [([re.compile(n) for n in needs], re.compile(refused) if refused else None, ops) for needs, refused, ops in TASKS]
    return _COMPILED


def ops_for(query: str) -> list[str]:
    """The operators and functions for the tasks that *query* names, the best one first; empty when no task is recognised."""
    text = unicodedata.normalize("NFKC", str(query)).lower()
    out: list[str] = []
    for needs, refused, ops in _tasks():
        if all(n.search(text) for n in needs) and not (refused and refused.search(text)):
            out += [op for op in ops if op not in out]
    return out


def function_row(name: str, lang: str = "en", surface: str = "python") -> dict | None:
    """A result row of the search for a public function that is no operator, or ``None``."""
    if name in FUNCTIONS:
        category, in_sort, out_sort, summary, call = FUNCTIONS[name]
        text = summary.get(lang) or summary["en"]
    else:
        found = public_function(name)
        if found is None:
            return None
        category, in_sort, out_sort, (call, text) = "function", None, None, found
    return {"name": name, "dim": None, "category": category, "in_sort": in_sort, "out_sort": out_sort, "halcon": None, "note": None,
            "summary": text, "kind": "function",
            "next_call": call if surface == "python" else "call from Python: import fullseye; " + call}


def public_function(name: str) -> tuple[str, str] | None:
    """``(call, first line of its text)`` of a function that ``import fullseye`` offers under exactly this *name*, or ``None``."""
    import inspect
    import sys
    package = sys.modules.get("fullseye")
    name = str(name).strip()
    if package is None or not name.isidentifier() or name.startswith("_"):
        return None
    # Use the attribute hook for advertised lazy names. / 公開一覧にある遅延属性だけフックで引く。
    function = vars(package).get(name)
    if function is None and name in dir(package):
        function = getattr(package, name, None)
    if not inspect.isfunction(function):
        return None
    try:
        names = [p.name for p in inspect.signature(function).parameters.values()
                 if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    except (TypeError, ValueError):
        names = ["..."]
    first = " ".join((inspect.getdoc(function) or "").split("\n\n")[0].split())
    return "fullseye.%s(%s)" % (name, ", ".join(names)), first[:157] + "..." if len(first) > 160 else first
