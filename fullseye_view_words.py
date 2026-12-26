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
           "look at": "show", **dict.fromkeys(("point cloud", "point clouds", "height map", "depth map", "depth image", "포인트 클라우드"), "solid")}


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
    "windows": (
        "window", None, None,
        {"ja": "開いている窓の一覧、移動、整列(左右に並べる)、倍率、保存、閉じる。",
         "en": "List, move, arrange side by side, zoom, save and close the windows that are open.",
         "zh": "列出、移动、并排排列、缩放、保存和关闭已打开的窗口。",
         "tw": "列出、移動、並排排列、縮放、儲存和關閉已開啟的視窗。",
         "ko": "열린 창의 목록, 이동, 나란히 정렬, 확대, 저장, 닫기.",
         "de": "Offene Fenster auflisten, verschieben, nebeneinander anordnen, zoomen, speichern und schließen.",
         "hi": "खुली विंडो की सूची, स्थान बदलना, साथ-साथ लगाना, ज़ूम, सहेजना और बंद करना।"},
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
