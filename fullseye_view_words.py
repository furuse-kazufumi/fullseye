# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Everyday questions to the search of ops: show a picture, a table or text, read or save a file, close a window. Standard library only.

"PNG を表示する", "view the result" and "Fenster schliessen" ask for no image processing, and the ranking by words answers them with
ops that happen to share a word. Here such a question is recognised as a whole: when every word of it is a verb of showing, reading or
saving, a word for a picture or a window, or a filler, the search puts the matching function first. As soon as anything else is asked
("show the edges", "display panel inspection", "window function") nothing is recognised and the search stays as it is.
"""
from __future__ import annotations

import re
import unicodedata

#: Words by what they say. Longer words win over shorter ones; Latin words match as whole words only.
WORDS = {
    "show": """show shows showing display displays displaying view viewing viewer visualize visualise imshow see look preview
        anzeigen anzeige anzeigt zeige zeigen zeig darstellen ansehen anschauen vorschau
        表示する 表示して 表示したい 表示 見せてください 見せて 見せる 見せたい 見る 見たい 見て 見られる 見える プレビュー ビューア
        显示 查看 看看 看 展示 预览 顯示 檢視 預覽
        표시하기 표시해 표시 보여주세요 보여줘 보여주기 보여 보기 볼래 보고싶어 띄우기 띄워줘 띄워
        दिखाएँ दिखाएं दिखाओ दिखाना दिखाइए दिखा देखें देखना देखो प्रदर्शित प्रदर्शन""",
    "put": "plot put bring 出す 出して 出したい 映す 映して 出力して見せて 放 放在",                 # they show only together with a picture or a window
    "read": """load loads loading read reads reading import laden lade einlesen lesen
        読み込む 読み込んで 読み込み 読込 読む 読んで 読み取る ロードする ロードして ロード
        读取 加载 读入 载入 导入 讀取 載入 讀入 匯入 읽기 읽어줘 읽어 불러오기 불러와줘 불러와 로드 पढ़ें पढ़ना पढ़ो लोड""",
    "open": "open opens öffnen öffne oeffnen 開く 開いて 开启 打开 開啟 打開 열기 열어줘 열어 खोलें खोलना खोलो",
    "save": """save saves saving write writes writing store export speichern speichere sichern exportieren
        保存する 保存して 保存したい 保存 書き出す 書き出して 書き出し 書き込む 書き込み 書く セーブ
        存储 导出 写入 另存为 另存 儲存 存檔 匯出 寫入 저장하기 저장해줘 저장 내보내기 सहेजें सहेजना सहेजो सेव""",
    "beside": """side-by-side nebeneinander 左右に並べて 左右に並べる 横に並べて 横に並べる 并排 並排 나란히 साथ-साथ""",
    "change": """close closes closing remove remove hide shut move moves resize arrange tile rearrange enlarge shrink minimize list delete
        schließen schließe schliessen entfernen verschieben anordnen
        閉じる 閉じて 閉じたい 消す 消して 移動する 移動して 移動 動かす 動かして 並べる 並べて 整列する 整列 大きくする 大きくして
        小さくする 小さくして サイズを変える サイズ変更 一覧 列挙
        关闭 关掉 移动 排列 关上 關閉 關掉 移動 排列 닫기 닫아줘 닫아 이동 옮기기 정렬 बंद हटाएँ हटाएं""",
    "window": "window windows fenster 窓 ウィンドウ ウインドウ ウィンドー 窗口 視窗 窗 창 윈도우 विंडो खिड़की",
    "picture": """image images picture pictures photo photos photograph png jpg jpeg tif tiff bmp gif webp result results output outputs
        file files bild bilder ergebnis ergebnisse foto fotos datei dateien grafik
        画像ファイル 処理結果 画像 写真 イメージ 結果 出力 ファイル 絵 図
        图像文件 图像 图片 影像 照片 图 结果 文件 圖像 圖片 圖 結果 檔案 이미지 영상 사진 그림 결과 파일 छवि चित्र तस्वीर परिणाम नतीजा इमेज फ़ाइल फाइल""",
    "content": """table tables csv tsv text texts markdown graph graphs chart charts curve curves number numbers value values report reports dashboard
        tabelle tabellen texte zahl zahlen wert werte graphen diagramm diagramme kurve kurven bericht
        表 テーブル 文字 文章 テキスト グラフ チャート 曲線 数値 数字 値 レポート 報告 ダッシュボード
        表格 文本 图表 曲线 数值 数字 报告 仪表板 圖表 數值 數字 報告 儀表板
        표 테이블 텍스트 글자 그래프 차트 곡선 숫자 수치 값 보고서 대시보드 तालिका टेबल पाठ टेक्स्ट ग्राफ़ ग्राफ चार्ट संख्या मान रिपोर्ट डैशबोर्ड""",
    "solid": """3d 3-d ply stl obj pcd las laz glb gltf pointcloud pointclouds mesh meshes heightmap punktwolke punktwolken höhenkarte tiefenkarte 3d-modell
        点群データ 点群 メッシュ 立体 3次元 三次元 高さマップ ハイトマップ 深度マップ 深度画像 距離画像
        点云 网格 三维 高度图 深度图 點雲 網格 三維 高度圖 深度圖 포인트클라우드 점군 메쉬 3차원 입체 높이맵 깊이맵 मेश""",
    "drawing": """diagram diagrams flowchart flowcharts mermaid uml sequence-diagram state-diagram block-diagram timing-chart timing-diagram
        ablaufdiagramm blockdiagramm zeitdiagramm sequenzdiagramm
        フローチャート ブロック図 シーケンス図 状態遷移図 状態図 タイミングチャート タイミング図 構成図 流れ図 ダイアグラム
        流程图 框图 时序图 状态图 流程圖 方塊圖 時序圖 狀態圖 순서도 블록도 시퀀스다이어그램 상태도 타이밍차트 다이어그램 आरेख फ़्लोचार्ट""",
    "film": """video videos movie movies film filme mp4 avi 動画 ビデオ 映像 ムービー 视频 影片 錄影 동영상 비디오 वीडियो""",
    "optics": """lightpath light-path raypath ray-path zmx strahlengang 光路図 光路 レンズ断面図 光路图 光路圖 광로도 광로 प्रकाश-पथ""",
    "colours": """false-colour false-color pseudocolor pseudocolour pseudo-color colormap colourmap colorbar falschfarben farbskala
        疑似カラー 擬似カラー カラーマップ カラーバー 伪彩色 伪彩 偽彩色 偽彩 의사색상 의사컬러 컬러맵 컬러바 कलरमैप कलरबार""",
    "formula": """formula formulas equation equations latex formel formeln gleichung gleichungen 数式 方程式 公式 方程 수식 방정식 सूत्र समीकरण""",
    "timing": """processing-time cycle-time runtime rechenzeit taktzeit laufzeit 処理時間 計算時間 実行時間 サイクルタイム タクトタイム
        处理时间 计算时间 运行时间 處理時間 計算時間 執行時間 처리시간 계산시간 실행시간 प्रसंस्करण-समय""",
    "": """a an the my this that these those it its them me us you i we of in on at to into onto for from with as by and then now again please
        how can could would do does is are be want like need user person human python cv2 cv plt matplotlib opencv pil mcp fullseye
        screen monitor desktop new another all both two before after left right one ones first last every everything large big 大きく 大きな
        der die das den dem des ein eine einen mir uns bitte im am auf in und wie kann ich man alle zwei bildschirm
        ください 下さい する して したい した です ます たい 方法 やり方 には どう どうやって 教えて 欲しい ほしい 人 ユーザー ユーザ 画面 新しい
        すべて 全て 全部 両方 二つ 2つ 前後 左 右 上 下 前 後 枚 つ 個 番 を が の に へ で と は も や
        的 一下 给我 给 我 请 把 将 在 屏幕 屏幕上 中 里 怎么 如何 出来 所有 两张 两 张 個 这个 給我 給 請 將 螢幕 裡 怎麼 出來 兩張 兩 張 這個 這
        하기 하는 해줘 해주세요 하다 해 주세요 줘 방법 화면 에서 에 를 을 의 이 가 로 와 과 모든 모두 두 장 개
        को का की के में पर से और करें करना करो कर दें दो मुझे हमें स्क्रीन सभी सब कृपया कैसे""",
}
_FILE = re.compile(r"[^\s\"'「」]+\.(?:png|jpe?g|tiff?|bmp|gif|webp|npy)(?![0-9a-z])")
_COLUMNS = re.compile(r"[^\s\"'「」]+\.(?:csv|tsv|md|txt|dat)(?![0-9a-z])")
_FILE_3D = re.compile(r"[^\s\"'「」]+\.(?:ply|stl|obj|off|xyz|pcd|pts|las|laz|glb|gltf|splat|nii|nrrd|mha)(?![0-9a-z])")
_LETTER = "0-9a-zß-ÿ_"
_ALWAYS = {**dict.fromkeys(("並べて表示する", "並べて表示", "並べて見せて", "并排显示", "並排顯示"), "beside show"),
           "imread": "read picture", "imwrite": "save picture", "imsave": "save picture", "destroyallwindows": "change window",
           "destroywindow": "change window", "namedwindow": "show window", "side by side": "beside", "next to each other": "beside",
           "look at": "show", **dict.fromkeys(("point cloud", "point clouds", "height map", "depth map", "depth image", "포인트 클라우드"), "solid"),
           **dict.fromkeys(("flow chart", "sequence diagram", "state diagram", "block diagram", "timing chart", "timing diagram"), "drawing"),
           **dict.fromkeys(("light path", "light paths", "optical path", "ray path"), "optics"),
           **dict.fromkeys(("false colour", "false colours", "false color", "false colors", "pseudo color", "pseudo colour", "color map",
                            "colour map", "color bar", "colour bar"), "colours"),
           **dict.fromkeys(("processing time", "processing times", "cycle time", "cycle times"), "timing")}


def _table():
    words = {word.casefold().replace("ß", "ss"): (kind or "filler",)
             for kind, text in reversed(list(WORDS.items())) for word in unicodedata.normalize("NFKC", text).split()}
    words.update({word: tuple(kinds.split()) for word, kinds in _ALWAYS.items()})
    parts = []
    for word in sorted(words, key=lambda w: (-len(w), w)):
        latin = re.match("[%s]" % _LETTER, word)
        parts.append(("(?<![%s])%s(?![%s])" % (_LETTER, re.escape(word), _LETTER)) if latin else re.escape(word))
    return words, re.compile("|".join(parts))


_TABLE = None
#: Words of Chinese characters only, but Japanese: a question such as "表示" or "画像表示" has no kana that would tell the language.
_JAPANESE = re.compile("表示|画像|写真|窓|読込")


def kinds(query):
    """The kinds of words in *query*, or an empty set when it asks for anything that is not known here."""
    global _TABLE
    if _TABLE is None:
        _TABLE = _table()
    words, pattern = _TABLE
    found = set()

    def take(match):
        found.update(words[match.group()])
        return " "

    text = _FILE.sub(" png ", unicodedata.normalize("NFKC", str(query)).casefold().replace("ß", "ss"))
    text = _FILE_3D.sub(" 3d ", _COLUMNS.sub(" csv ", text))
    if re.search("移[動动](?:窓|窗|視窗|ウィンドウ|ウインドウ)", text):          # a moving window (filter), not a window to be moved
        return set()
    rest = pattern.sub(take, re.sub(r"(?<![%s])w?\d+(?![%s])" % (_LETTER, _LETTER), " ", text))
    if re.sub(r"[\W_]+", "", re.sub("[\u0900-\u0903\u093a-\u094f]", "", rest)):
        return set()
    return found - {"filler"}


def doors(query):
    """The functions that answer *query*, the best one first: ``show_image``, ``show``, ``windows``, ``read_image``, ``write_image``."""
    found = kinds(query)
    picture, window, show = "picture" in found, "window" in found, "show" in found
    if "solid" in found:                                         # reading and saving 3-D data have ops of their own
        if not found & {"show", "put", "open", "beside"} or found & {"read", "save", "change"}:
            return []
        return ["show 3d", "windows"] if window or "beside" in found else ["show 3d"]
    special = [k for k in ("drawing", "film", "optics", "colours", "formula", "timing") if k in found]
    if special:
        if not found & {"show", "put", "open", "beside"} or found & {"read", "save", "change"}:
            return []
        return ["show " + special[0]] + (["windows"] if window or "beside" in found else [])
    if "content" in found:                                       # a table, text, a number, a graph; "read text" is another question
        if "change" in found or not (show or found & {"put", "beside"}) or found & {"read", "save", "open"}:
            return ["windows", "show"] if window and "change" in found and not found & {"read", "save", "open"} else []
        return ["show"] + (["show_image"] if picture else []) + (["windows"] if window or "beside" in found else [])
    if "beside" in found:
        return ["show_image", "windows"] if picture or show else ["windows", "show_image"]
    if "change" in found:
        if window and not found & {"read", "save"}:
            return ["windows", "show_image"]
        return ["show_image", "windows"] if show and picture and not found & {"read", "save", "open"} else []
    show = show or "put" in found and (picture or window)
    if "save" in found:
        return ["write_image"] + (["show_image"] if show else []) if picture else []
    if "read" in found:
        return (["show_image", "read_image"] if show else ["read_image"]) if picture else []
    if "open" in found:
        return ["show_image", "windows"] if window else (["show_image", "read_image"] if show else ["read_image", "show_image"]) if picture else []
    if show:
        return ["show_image", "windows"] if window else ["show_image"]
    return []


#: The functions for the screen. The searches answer with them when the question as a whole asks for it (:func:`rows`), not because
#: a question about something else contains "picture", "window" or "result".
NAMES = frozenset(("show_image", "show", "windows"))

#: What the search says about each function: category, input, output, sentences, call by door (and the call for two pictures side by side).
ABOUT = {
    "show_image": (
        "window", "image2d", "image2d",
        {"ja": "画像・結果・PNG ファイルを窓に出して人に見せる。次の結果は同じ窓で入れ替わる。",
         "en": "Show a picture, a result or a PNG file to the person in a window; the next one replaces it in the same window.",
         "zh": "在窗口中向用户显示图像、结果或 PNG 文件;下一个结果在同一窗口中替换它。",
         "tw": "在視窗中向使用者顯示影像、結果或 PNG 檔案;下一個結果在同一視窗中取代它。",
         "ko": "이미지, 결과 또는 PNG 파일을 창에 띄워 사용자에게 보여준다. 다음 결과는 같은 창에서 바뀐다.",
         "de": "Zeigt ein Bild, ein Ergebnis oder eine PNG-Datei in einem Fenster; das nächste ersetzt es im selben Fenster.",
         "hi": "छवि, परिणाम या PNG फ़ाइल को विंडो में दिखाता है; अगला परिणाम उसी विंडो में आता है।"},
        {"python": 'fullseye.show(img) or fullseye.show("out.png")',
         "mcp": 'fullseye_show(handle=<handle>) or fullseye_show(path="out.png"); show=true on fullseye_load_image, fullseye_apply and '
                'fullseye_pipeline computes and shows',
         "cli": "fullseye show out.png; or --show on fullseye apply and fullseye pipeline"},
        {"python": 'fullseye.show(a, window="before", place="left"); fullseye.show(b, window="after", place="right")',
         "mcp": 'fullseye_show(handle=<a>, window="before", place="left"), then fullseye_show(handle=<b>, window="after", place="right")',
         "cli": "fullseye show a.png b.png; or fullseye show a.png --window before --place left"}),
    "show": (
        "window", None, None,
        {"ja": "文字(Markdown、色)、表、数、グラフを窓に出して人に見せる。人はそこからコピーできる(表は Excel のセルになる)。",
         "en": "Show text (Markdown, colours), a table, a number or a graph to the person in a window, from which it can be copied.",
         "zh": "在窗口中向用户显示文字(Markdown、颜色)、表格、数值或图表,用户可以从窗口中复制。",
         "tw": "在視窗中向使用者顯示文字(Markdown、顏色)、表格、數值或圖表,使用者可以從視窗中複製。",
         "ko": "텍스트(Markdown, 색), 표, 숫자, 그래프를 창에 띄워 사용자에게 보여준다. 사용자는 창에서 복사할 수 있다.",
         "de": "Zeigt Text (Markdown, Farben), eine Tabelle, eine Zahl oder einen Graphen in einem Fenster; von dort lässt es sich kopieren.",
         "hi": "टेक्स्ट (Markdown, रंग), तालिका, संख्या या ग्राफ़ को विंडो में दिखाता है; वहाँ से उसे कॉपी किया जा सकता है।"},
        {"python": 'fullseye.show(table=rows) or fullseye.show("grains.csv"); the same with text="...", number=3.02 or graph=[3, 5, 4]',
         "mcp": 'fullseye_show(table=<rows or handle>); the same with text="...", number=3.02 or graph=[3, 5, 4]',
         "cli": "fullseye show grains.csv; fullseye show report.md; fullseye show --number 3.02; fullseye show --graph 3,5,4"},
        {"python": 'fullseye.show(img, place="left"); fullseye.show(table=rows, place="right")',
         "mcp": 'fullseye_show(handle=<picture>, place="left"), then fullseye_show(table=<rows or handle>, place="right")',
         "cli": "fullseye show photo.png --place left; fullseye show grains.csv --place right"}),
    "show 3d": (
        "window", None, None,
        {"ja": "点群・メッシュ・高さマップ・3-D ファイル(PLY・STL・OBJ など)を窓に出す。向きは view で指定し、人はマウスで回せる。",
         "en": "Show a point cloud, a mesh, a height map or a 3-D file (PLY, STL, OBJ ...) in a window; view sets the side, the mouse turns it.",
         "zh": "在窗口中显示点云、网格、高度图或 3-D 文件(PLY、STL、OBJ 等);用 view 指定方向,也可用鼠标旋转。",
         "tw": "在視窗中顯示點雲、網格、高度圖或 3-D 檔案(PLY、STL、OBJ 等);用 view 指定方向,也可用滑鼠旋轉。",
         "ko": "점군, 메쉬, 높이맵 또는 3-D 파일(PLY, STL, OBJ 등)을 창에 띄운다. view로 방향을 정하고 마우스로 돌릴 수 있다.",
         "de": "Zeigt eine Punktwolke, ein Netz, eine Höhenkarte oder eine 3-D-Datei (PLY, STL, OBJ ...) in einem Fenster; view gibt die Seite an, "
               "die Maus dreht.",
         "hi": "पॉइंट क्लाउड, मेश, ऊँचाई मानचित्र या 3-D फ़ाइल (PLY, STL, OBJ ...) को विंडो में दिखाता है; दिशा view से, घुमाना माउस से।"},
        {"python": 'fullseye.show("part.ply", view="top"); fullseye.show(P, kind="points", unit="mm"); kind="height" or "depth" for a 2-D array',
         "mcp": 'fullseye_show(path="part.ply", view="top") or fullseye_show(handle=<handle>, kind="points"); kind="depth" for a depth picture',
         "cli": "fullseye show part.ply --view top --unit mm; a depth picture: fullseye show depth.png --kind depth"}),
    "show drawing": (
        "window", None, None,
        {'ja': '図(フローチャート・シーケンス図・状態遷移図・ブロック図・タイミングチャート)を窓に出す。検索・段送り・SVG/PDF/Mermaid への保存ができる。', 'en': 'Show a diagram (flow chart, sequence, states, blocks, timing chart) in a window: search, go step by step, save as SVG, PDF or Mermaid.', 'zh': '在窗口中显示图(流程图、时序图、状态图、框图),可搜索、逐步查看、保存为 SVG/PDF/Mermaid。', 'tw': '在視窗中顯示圖(流程圖、時序圖、狀態圖、方塊圖),可搜尋、逐步檢視、儲存為 SVG/PDF/Mermaid。', 'ko': '다이어그램(순서도, 시퀀스, 상태, 블록, 타이밍 차트)을 창에 띄운다. 검색, 단계 이동, SVG/PDF/Mermaid 저장이 된다.', 'de': 'Zeigt ein Diagramm (Ablauf, Sequenz, Zustände, Blöcke, Zeitdiagramm) in einem Fenster: suchen, schrittweise gehen, als SVG, PDF oder Mermaid speichern.', 'hi': 'आरेख (फ़्लोचार्ट, क्रम, अवस्था, ब्लॉक, समय चार्ट) को विंडो में दिखाता है; SVG, PDF या Mermaid में सहेजें।'},
        {"python": 'fullseye.show("flow.json", kind="diagram") or fullseye.show(fullseye.Drawing(...))',
         "mcp": 'fullseye_show(path="flow.json", kind="diagram")',
         "cli": 'fullseye show flow.json --kind diagram'}),
    "show film": (
        "window", None, None,
        {'ja': '動画・連番画像・フレームの列を窓に出す。1 コマずつ送り、処理(op)とコマごとの値の曲線を付けられる。', 'en': 'Show a film or a sequence of pictures in a window: frame by frame, with a processing and a curve of its values.', 'zh': '在窗口中显示视频或图像序列:逐帧查看,可附加处理和每帧数值曲线。', 'tw': '在視窗中顯示影片或影像序列:逐格檢視,可附加處理和每格數值曲線。', 'ko': '동영상이나 연속 이미지를 창에 띄운다. 한 프레임씩 넘기고 처리와 값의 곡선을 붙일 수 있다.', 'de': 'Zeigt einen Film oder eine Bildfolge in einem Fenster: Bild für Bild, mit einer Verarbeitung und einer Kurve der Werte.', 'hi': 'वीडियो या चित्रों का क्रम विंडो में दिखाता है: एक-एक फ़्रेम, प्रक्रिया और मानों के वक्र के साथ।'},
        {"python": 'fullseye.show("line.mp4", op="gaussian | threshold", curve="mean")',
         "mcp": 'fullseye_show(path="line.npy", kind="video", options={"curve": "mean"})',
         "cli": 'fullseye show line.mp4 --set curve=mean'}),
    "show optics": (
        "window", None, None,
        {'ja': 'レンズと光路を窓に出す(.zmx も)。面の曲率・間隔・絞りをマウスか命令で変えると、光線と収差がその場で変わる。', 'en': 'Show a lens with its light paths in a window (.zmx, too); rays and aberrations follow when a surface is changed by mouse or command.', 'zh': '在窗口中显示镜头及光路(也支持 .zmx);用鼠标或命令更改表面时,光线和像差随之变化。', 'tw': '在視窗中顯示鏡頭及光路(也支援 .zmx);用滑鼠或命令更改表面時,光線和像差隨之變化。', 'ko': '렌즈와 광로를 창에 띄운다(.zmx 포함). 면을 바꾸면 광선과 수차가 바로 바뀐다.', 'de': 'Zeigt ein Objektiv mit seinem Strahlengang in einem Fenster (auch .zmx); Strahlen und Fehler folgen jeder Änderung einer Fläche.', 'hi': 'लेंस और प्रकाश पथ को विंडो में दिखाता है (.zmx भी); सतह बदलने पर किरणें तुरंत बदलती हैं।'},
        {"python": 'fullseye.show("triplet.zmx")',
         "mcp": 'fullseye_show(path="triplet.zmx"), then fullseye_windows(action="do", window="lens", what="set S1 radius 23")',
         "cli": 'fullseye show triplet.zmx'}),
    "show colours": (
        "window", None, None,
        {'ja': '画像を疑似カラーで見せ、目盛りとヒストグラムの付いた色の帯を横に出す。数値は変えない。帯の両端はマウスで動かせる。', 'en': 'Show a picture in false colours with a colour bar (ticks, histogram) beside it; the numbers stay, the ends of the bar can be dragged.', 'zh': '以伪彩色显示图像,旁边带有刻度和直方图的色条;数值不变,可拖动色条两端。', 'tw': '以偽彩色顯示影像,旁邊帶有刻度和直方圖的色條;數值不變,可拖曳色條兩端。', 'ko': '이미지를 의사 색상으로 보여주고 옆에 눈금과 히스토그램이 있는 색 막대를 붙인다. 값은 그대로다.', 'de': 'Zeigt ein Bild in Falschfarben mit einer Farbskala (Werte, Histogramm) daneben; die Zahlen bleiben, die Enden der Skala lassen sich ziehen.', 'hi': 'चित्र को कृत्रिम रंगों में रंग-पट्टी के साथ दिखाता है; संख्याएँ नहीं बदलतीं।'},
        {"python": 'fullseye.show(height, lut="turbo", range=(0, 2.5), unit="mm")',
         "mcp": 'fullseye_show(handle=<handle>, options={"lut": "turbo", "range": "0,2.5"}); lut="turbo" also on fullseye_apply',
         "cli": 'fullseye show height.tif --lut turbo --range 0,2.5'}),
    "show formula": (
        "window", None, None,
        {"ja": "数式(LaTeX)を組んで窓に出す。値を渡すと、式・値を入れた式・答え(単位と誤差つき)を並べる。Word・PowerPoint・HTML に保存。",
         "en": "Typeset a formula (LaTeX) in a window. With values: the formula, the formula with its numbers, and the answer with unit and error. Saves as Word, PowerPoint, HTML.",
         "zh": "在窗口中排版显示公式(LaTeX)。给出数值时,并列显示公式、代入数值的式子和答案(带单位和误差)。可保存为 Word、PowerPoint、HTML。",
         "tw": "在視窗中排版顯示公式(LaTeX)。給出數值時,並列顯示公式、代入數值的式子和答案(帶單位和誤差)。可儲存為 Word、PowerPoint、HTML。",
         "ko": "수식(LaTeX)을 조판해 창에 표시. 값을 주면 식, 값을 넣은 식, 답(단위와 오차 포함)을 나란히 표시. Word, PowerPoint, HTML로 저장.",
         "de": "Eine Formel (LaTeX) gesetzt im Fenster zeigen. Mit Werten: Formel, Formel mit Zahlen und Ergebnis mit Einheit und Fehler. Speichert als Word, PowerPoint, HTML.",
         "hi": "सूत्र (LaTeX) को विंडो में दिखाएँ। मान देने पर: सूत्र, मानों वाला सूत्र और इकाई व त्रुटि सहित उत्तर। Word, PowerPoint, HTML में सहेजें।"},
        {"python": 'fullseye.show(r"C = \\frac{4\\pi A}{P^2}", kind="formula", values={"A": (812.4, 1.5), "P": (103.7, 0.3)})',
         "mcp": 'fullseye_show(text="C = \\\\frac{4\\\\pi A}{P^2}", kind="formula", options={"values": {"A": 812.4, "P": 103.7}})',
         "cli": 'fullseye show "C = \\frac{4\\pi A}{P^2}" --kind formula --set values="{\\"A\\": 812.4, \\"P\\": 103.7}"'}),
    "show timing": (
        "window", None, None,
        {'ja': '処理時間を測って窓に出す(段ごと・繰り返し・p99・上限との合否)。1 回でも超えたら不合格にもできる。', 'en': 'Measure a computation and show its times in a window: by step, repeated, p99, pass or fail against a limit (one run over it can be enough to fail).', 'zh': '测量处理时间并在窗口中显示:按步骤、重复、p99、与上限比较是否合格。', 'tw': '測量處理時間並在視窗中顯示:按步驟、重複、p99、與上限比較是否合格。', 'ko': '처리 시간을 재어 창에 보여준다: 단계별, 반복, p99, 한도 합격 여부.', 'de': 'Misst eine Berechnung und zeigt die Zeiten in einem Fenster: je Schritt, wiederholt, p99, bestanden oder nicht gegen eine Grenze.', 'hi': 'गणना का समय मापकर विंडो में दिखाता है: चरणवार, दोहराव, p99, सीमा के साथ पास या फेल।'},
        {"python": 'cycles = fullseye.Cycles(limit="33ms"); with cycles.work(): ...; cycles.tick(); fullseye.show(cycles)',
         "mcp": 'fullseye_apply(handle=<handle>, op="median", timing=true)',
         "cli": 'fullseye apply median in.png --time --limit 20ms --timeline --show'}),
    "windows": (
        "window", None, None,
        {"ja": "開いている窓の一覧、移動、整列、倍率、保存、閉じる。応答しないビューアーは force-close と PID で対象の窓を確認し、人の依頼時だけ確認トークンを渡して終了する。",
         "en": "List, move, arrange, zoom, save and close windows. For an unresponsive viewer, preview force-close by PID and pass the confirmation token only at the person's request.",
         "zh": "列出、移动、排列、缩放、保存和关闭窗口。查看器无响应时，使用 force-close 和 PID 预览受影响的窗口，只在用户要求时提交确认令牌。",
         "tw": "列出、移動、排列、縮放、儲存和關閉視窗。檢視器無回應時，以 force-close 和 PID 預覽受影響的視窗，僅在使用者要求時提交確認權杖。",
         "ko": "창을 나열, 이동, 정렬, 확대, 저장, 닫기. 뷰어가 응답하지 않으면 force-close와 PID로 영향을 받는 창을 확인하고 사용자 요청이 있을 때만 확인 토큰을 전달합니다.",
         "de": "Fenster auflisten, verschieben, anordnen, zoomen, speichern und schließen. Bei einem Viewer ohne Antwort zeigt force-close mit PID die betroffenen Fenster. Das Bestätigungstoken nur auf Wunsch der Person übergeben.",
         "hi": "विंडो की सूची, स्थान बदलना, सजाना, ज़ूम, सहेजना और बंद करना। व्यूअर जवाब न दे तो force-close और PID से प्रभावित विंडो देखें और उपयोगकर्ता के कहने पर ही पुष्टि टोकन दें।"},
        {"python": 'fullseye.windows("close", "all"); fullseye.windows("tile") puts them side by side; fullseye.windows() lists them',
         "mcp": 'fullseye_windows(action="close", window="all"); action="tile" puts them side by side; without arguments it lists them',
         "cli": "fullseye windows close all; fullseye windows tile puts them side by side; fullseye windows lists them"},
        {"python": 'fullseye.windows("tile")', "mcp": 'fullseye_windows(action="tile")', "cli": "fullseye windows tile"}),
    "read_image": (
        "file", None, "image2d",
        {"ja": "画像ファイル(PNG・JPEG・TIFF・BMP など)を読む。", "en": "Read a picture file (PNG, JPEG, TIFF, BMP ...).",
         "zh": "读取图像文件(PNG、JPEG、TIFF、BMP 等)。", "tw": "讀取影像檔(PNG、JPEG、TIFF、BMP 等)。",
         "ko": "이미지 파일(PNG, JPEG, TIFF, BMP 등)을 읽는다.", "de": "Liest eine Bilddatei (PNG, JPEG, TIFF, BMP ...).",
         "hi": "छवि फ़ाइल (PNG, JPEG, TIFF, BMP ...) पढ़ता है।"},
        {"python": 'fullseye.read_image("in.png")', "mcp": 'fullseye_load_image(path="in.png")',
         "cli": 'fullseye apply OP in.png out.png (the commands take file names); in Python: fullseye.read_image("in.png")'}),
    "write_image": (
        "file", "image2d", None,
        {"ja": "画像をファイル(PNG・JPEG・TIFF・BMP など)に保存する。", "en": "Save a picture to a file (PNG, JPEG, TIFF, BMP ...).",
         "zh": "将图像保存为文件(PNG、JPEG、TIFF、BMP 等)。", "tw": "將影像儲存為檔案(PNG、JPEG、TIFF、BMP 等)。",
         "ko": "이미지를 파일(PNG, JPEG, TIFF, BMP 등)로 저장한다.", "de": "Speichert ein Bild in einer Datei (PNG, JPEG, TIFF, BMP ...).",
         "hi": "छवि को फ़ाइल (PNG, JPEG, TIFF, BMP ...) में सहेजता है।"},
        {"python": 'fullseye.write_image("out.png", img)',
         "mcp": 'fullseye_windows(action="save", window="main", path="out.png") saves what a window shows (first fullseye_show)',
         "cli": 'fullseye windows save main out.png; or name the output file: fullseye apply OP in.png out.png'}),
}


def rows(query, surface="python", lang="en"):
    """The answers of :func:`doors` in the form of the search results, with the call for this *surface* (python, mcp or cli)."""
    result, beside = [], "beside" in kinds(query)
    if lang != "ja" and _JAPANESE.search(unicodedata.normalize("NFKC", str(query))):
        lang = "ja"
    for name in doors(query):
        category, source, target, text, *calls = ABOUT[name]
        result.append({"name": name, "dim": "display" if category == "window" else "api", "category": category, "in_sort": source,
                       "out_sort": target, "summary": text.get(lang) or text["en"], "next_call": calls[-1 if beside else 0][surface]})
    return result
