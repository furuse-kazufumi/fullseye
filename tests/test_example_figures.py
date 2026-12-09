# -*- coding: utf-8 -*-
"""例が図を吐く仕組み(`examplefig`)の門。

2026-09-06、ユーザー 3 連の指摘で入れた層:
「Studio 上で動くような PoC になってる?」/「表は Excel にコピーできるといいね」/
「画像にはクリップボードにコピーする機能があるといいね(Windows)」。

ここで守るのは 3 つ:

1. **環境変数が無いときは完全に無処理**。既存 31 本の PoC の数値も速度も
   1 ビットも変えない、というのがこの設計の前提。
2. 環境変数があるときは **PNG + figures.json** が出る。表なら **CSV(BOM つき)
   と TSV** も出る(Excel へ貼るのは TSV、開くのは CSV)。
3. 図の失敗が**例を落とさない**。数値を出すのが例の仕事で、絵はおまけ。
   ただし失敗は :func:`examplefig.errors` に残す(黙って消さない)。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import examplefig


def _size_floor(key):
    """``docs/COLLECTION_SIZES.json`` の記録値(床を 1 か所に集める)。

    ★2026-09-08 まで、ここは「昔の小さい定数」だった。台帳と門の詳細は
    ``tests/test_collection_sizes.py``。
    """
    import json as _json
    import os as _os
    _p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                       "..", "docs", "COLLECTION_SIZES.json")
    with open(_p, encoding="utf-8") as _fh:
        return _json.load(_fh)["sizes"][key]

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    examplefig.reset()
    monkeypatch.delenv(examplefig.ENV_DIR, raising=False)
    yield
    examplefig.reset()


def _ramp(n=48):
    return np.linspace(0.0, 1.0, n)[None, :] * np.ones((n, 1))


def test_japanese_font_path_keeps_weight_separate_and_reports_every_path(tmp_path, monkeypatch):
    regular = tmp_path / "regular.ttc"
    bold = tmp_path / "bold.ttc"
    regular.touch()
    bold.touch()
    monkeypatch.setattr(examplefig, "_JAPANESE_FONT_PATHS",
                        {False: (regular,), True: (bold,)})
    monkeypatch.setattr(examplefig, "_JAPANESE_FONT_FAMILIES", ())

    assert examplefig._japanese_font_path() == regular
    assert examplefig._japanese_font_path(bold=True) == bold

    missing_regular = tmp_path / "missing-regular.ttc"
    missing_bold = tmp_path / "missing-bold.ttc"
    monkeypatch.setattr(examplefig, "_JAPANESE_FONT_PATHS",
                        {False: (missing_regular,), True: (missing_bold,)})
    with pytest.raises(RuntimeError, match="探したパス") as exc:
        examplefig._japanese_font_path(bold=True)
    assert str(missing_bold) in str(exc.value)
    assert str(missing_regular) not in str(exc.value)
    assert examplefig._japanese_font_path(bold=True, fail_closed=False) is None


def test_depth_kind_appends_turbo_colourbar(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    src = np.linspace(-2.0, 3.0, 12000).reshape(100, 120)
    path = examplefig.save("depth", src, kind="depth", unit="mm")
    out = np.asarray(Image.open(path))
    assert out.shape[0] == src.shape[0]
    assert out.shape[1] > src.shape[1]
    assert np.ptp(out[:, :src.shape[1], 0]) > 100
    assert np.any(out[:, src.shape[1]:] < 80), "colour bar labels must be drawn"


def test_depth_kind_refuses_gray_even_when_output_is_disabled(monkeypatch):
    monkeypatch.delenv(examplefig.ENV_DIR, raising=False)
    with pytest.raises(ValueError, match="kind=.*gray=True"):
        examplefig.save("bad", np.zeros((4, 4)), kind="depth", gray=True)


def test_grid_colourbar_options_are_per_panel(tmp_path, monkeypatch):
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    a = np.arange(12000.0).reshape(100, 120)
    path = examplefig.save_grid(
        "maps", [a, -a], captions=["depth", "displacement"], ncols=2,
        kind=["depth", "displacement"], unit=["mm", "mm"],
        vrange=[(0, 11999), (-11999, 11999)],
    )
    assert path is not None
    assert examplefig.errors() == []


# --------------------------------------------------------------------------- #
# 1. 既定では何もしない                                                         #
# --------------------------------------------------------------------------- #
def test_no_env_means_no_output_and_no_work(tmp_path):
    """環境変数が無ければ ``None`` を返し、ファイルを 1 つも作らない。"""
    assert examplefig.target_dir() is None
    assert examplefig.enabled() is False
    assert examplefig.save("x", _ramp()) is None
    assert examplefig.save_grid("g", [_ramp(), _ramp()]) is None
    assert examplefig.save_plot("p", [("a", [0, 1], [0, 1])]) is None
    assert examplefig.save_table("t", ["a"], [["1"]]) is None
    assert examplefig.manifest() == []
    assert list(tmp_path.iterdir()) == []


def test_empty_env_value_is_also_off(monkeypatch):
    """空文字は「設定されていない」と同じ扱い(誤って CWD に書かない)。"""
    monkeypatch.setenv(examplefig.ENV_DIR, "   ")
    assert examplefig.target_dir() is None


# --------------------------------------------------------------------------- #
# 2. 環境変数があるときの出力                                                   #
# --------------------------------------------------------------------------- #
def test_single_figure_writes_png_and_manifest(tmp_path, monkeypatch):
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    p = examplefig.save("ramp", _ramp(), "説明の文")
    assert p is not None and p.exists() and p.name == "01_ramp.png"
    man = json.loads((tmp_path / "figures.json").read_text(encoding="utf-8"))
    assert man[0]["name"] == "ramp" and man[0]["caption"] == "説明の文"


def test_png_is_not_black(tmp_path, monkeypatch):
    """★中身が黒くないこと。

    `colorize_depth` は **float [0,1]** を返すので `np.asarray(..., np.uint8)`
    で受けると 0.x が全部 0 に落ちて真っ黒になる。実際に踏んだ(2026-09-06)。
    """
    import cv2

    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    p = examplefig.save("ramp", _ramp())
    img = cv2.imread(str(p))
    assert img is not None
    assert img.mean() > 20.0, "真っ黒に近い(平均 %.1f)" % img.mean()
    assert img.max() > 200, "明るい画素が無い"


def test_grid_and_plot_and_table_all_write(tmp_path, monkeypatch):
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    x = np.linspace(0.0, 6.0, 40)
    assert examplefig.save_grid("g", [_ramp(), 1 - _ramp()], ["左", "右"],
                                title="題") is not None
    assert examplefig.save_plot("p", [("sin", x, np.sin(x)), ("cos", x, np.cos(x)),
                                      ("半分", x, 0.5 * np.sin(x))],
                                title="題") is not None
    assert examplefig.save_table("t", ["a", "b"], [["1", "2"]]) is not None
    assert examplefig.errors() == [], examplefig.errors()


def test_plot_colour_roles_are_valid_for_five_series(tmp_path, monkeypatch):
    """★5 本まで色役が実在すること。

    最初の版は 3 本目に ``"accent"`` を使っていて、annotate の配色表に
    その役が無いため 3 本以上のグラフが**全部**黙って落ちていた。
    """
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    x = np.linspace(0.0, 1.0, 10)
    series = [("s%d" % k, x, x * k) for k in range(5)]
    assert examplefig.save_plot("five", series) is not None
    assert examplefig.errors() == [], examplefig.errors()


# --------------------------------------------------------------------------- #
# 3. Excel へ持ち出す                                                           #
# --------------------------------------------------------------------------- #
def test_table_also_writes_csv_and_tsv(tmp_path, monkeypatch):
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    examplefig.save_table("depth", ["深さ mm", "推定 mm"], [["0.5", "0.48"],
                                                            ["1.0", "0.97"]])
    csv = tmp_path / "01_depth.csv"
    tsv = tmp_path / "01_depth.tsv"
    assert csv.exists() and tsv.exists()
    # Excel が cp932 と誤読しないよう BOM を付ける。
    assert csv.read_bytes().startswith(b"\xef\xbb\xbf")
    lines = tsv.read_text(encoding="utf-8").strip().split("\n")
    assert lines[0].split("\t") == ["深さ mm", "推定 mm"]
    assert lines[1].split("\t") == ["0.5", "0.48"]
    man = json.loads((tmp_path / "figures.json").read_text(encoding="utf-8"))
    assert man[0]["csv"] == "01_depth.csv" and man[0]["tsv"] == "01_depth.tsv"


def test_table_measures_bilingual_cells_without_any_intersections():
    """固定幅や幅の上限で、日英併記を隣の数値列へ押し出さない。"""
    header = ["形状\nshape", "第1候補 度\nfirst candidate [deg]", "点数\npoints"]
    rows = [["非対称当て金\nasymmetric bracket", "4.66", "24002"],
            ["対照: 変換なし・欠陥なし・雑音なし\ncontrol: no transform, defects or noise",
             "4.54", "24002"]]
    layout = examplefig._table_layout(header, rows, col_w=60, scale=2)
    rects = layout["cell_rects"]
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]), (a, b)
    # 60 px の固定指定や旧上限 320 px ではなく、最長セルの実測幅が列幅を決める。
    assert layout["widths"][0] > 60 * 2
    assert examplefig._column_widths(["W" * 100], [], scale=1)[0] > 320


def test_only_tables_get_csv(tmp_path, monkeypatch):
    """画像の図に CSV は付かない(付けると Studio が空の表を出す)。"""
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    examplefig.save("ramp", _ramp())
    man = json.loads((tmp_path / "figures.json").read_text(encoding="utf-8"))
    assert "csv" not in man[0] and "tsv" not in man[0]


# --------------------------------------------------------------------------- #
# 4. 失敗しても例を落とさない                                                   #
# --------------------------------------------------------------------------- #
def test_bad_shape_is_recorded_not_raised(tmp_path, monkeypatch):
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    assert examplefig.save("weird", np.zeros((2, 3, 4, 5))) is None
    assert any("weird" in e for e in examplefig.errors())


def test_figure_cap_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    monkeypatch.setattr(examplefig, "MAX_FIGURES", 2)
    for k in range(4):
        examplefig.save("f%d" % k, _ramp(16))
    assert len(examplefig.manifest()) == 2
    assert any("上限" in e for e in examplefig.errors())


# --------------------------------------------------------------------------- #
# 5. 実際の PoC が図を出す(端から端まで)                                        #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("script", ["poc_dic_strain.py"])
def test_a_real_poc_emits_figures_only_when_asked(tmp_path, script):
    """★配線が生きていること。PoC を**別プロセスで 2 回**走らせて比べる。

    1 回目は環境変数なし(図が出ないこと)、2 回目はあり(出ること)。
    どちらも exit 0 —— 図の有無で例の合否が変わらないのが約束。
    """
    path = ROOT / "examples" / script
    env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=str(ROOT))
    env.pop(examplefig.ENV_DIR, None)
    off = tmp_path / "off"
    off.mkdir()
    r1 = subprocess.run([sys.executable, str(path)], env=env, cwd=str(off),
                        capture_output=True, timeout=600)
    assert r1.returncode == 0, r1.stderr.decode("utf-8", "replace")[-2000:]
    assert not list(off.iterdir()), "環境変数が無いのにファイルを作った"

    on = tmp_path / "on"
    env[examplefig.ENV_DIR] = str(on)
    r2 = subprocess.run([sys.executable, str(path)], env=env, cwd=str(tmp_path),
                        capture_output=True, timeout=600)
    assert r2.returncode == 0, r2.stderr.decode("utf-8", "replace")[-2000:]
    pngs = sorted(p.name for p in on.glob("*.png"))
    assert pngs, "図が 1 枚も出ていない"
    assert (on / "figures.json").exists()
    assert b"\xe5\x9b\xb3\xe3\x81\xae\xe6\x9b\xb8\xe3\x81\x8d\xe5\x87\xba" \
        not in r2.stdout, "図の書き出しで失敗している: %s" % (
            r2.stdout.decode("utf-8", "replace")[-1500:])


# --------------------------------------------------------------------------- #
# 6. Studio 側 —— 図を並べ、右クリックから持ち出せる                             #
# --------------------------------------------------------------------------- #
def test_studio_figures_tab_lists_and_offers_copy(tmp_path, monkeypatch):
    """Figures タブが図を並べ、**右クリックの品目**が揃っていること。

    この repo の Studio UI 規約 ——「表示系は右クリックからも一通り」。
    ボタンだけ足して右クリックを忘れる、が起きないように品目を数える。
    """
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets

    import studio

    monkeypatch.setenv(examplefig.ENV_DIR, str(tmp_path))
    examplefig.save("ramp", _ramp(), "ただの画像")
    examplefig.save_table("depth", ["深さ", "推定"], [["0.5", "0.48"]], title="表")

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    area, show = studio._figures_tab(QtWidgets, QtCore, QtGui)
    n = show(str(tmp_path))
    assert n == 2

    labels = area.findChildren(QtWidgets.QLabel)
    pics = [w for w in labels if w.pixmap() is not None and not w.pixmap().isNull()]
    assert len(pics) == 2, "図が 2 枚とも表示されていない"
    for w in pics:
        assert w.contextMenuPolicy() == QtCore.Qt.CustomContextMenu, \
            "図に右クリックが付いていない"

    texts = [b.text() for b in area.findChildren(QtWidgets.QPushButton)]
    assert texts.count("Copy image") == 2
    assert "Copy for Excel" in texts and "Save CSV…" in texts
    app.processEvents()


def test_studio_figures_tab_says_so_when_there_are_none(tmp_path):
    """図を出さない例では**空白ではなく理由**を出すこと。"""
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets

    import studio

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    area, show = studio._figures_tab(QtWidgets, QtCore, QtGui)
    assert show(str(tmp_path)) == 0
    said = [w.text() for w in area.findChildren(QtWidgets.QLabel) if w.text()]
    assert any("produces no figures" in t for t in said), said
    app.processEvents()


# --------------------------------------------------------------------------- #
# 7. 全 PoC が図を出す(恒久の不変条件)                                          #
# --------------------------------------------------------------------------- #
def _poc_paths():
    return sorted((ROOT / "examples").glob("poc_*.py"))


def _figure_calls(tree):
    """``figs.<何か>`` の呼び出し名を集める。"""
    import ast

    out = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "figs"):
            out.append(node.func.attr)
    return out


@pytest.mark.parametrize("path", _poc_paths(), ids=lambda p: p.stem)
def test_every_poc_is_wired_to_emit_figures(path):
    """★PoC は 1 本残らず図を出すこと。

    2026-09-06 の最初の版は 31 本中 3 本しか配線しておらず、残り 28 本は
    Studio の Figures タブが空だった。**「絵の出ない画像処理の例」を作らない**
    のがこの門の趣旨で、新しい PoC を足したときも自動で効く。

    走らせて確かめるのは重い(1 本で分単位)ので、ここは静的に見る ——
    実際に絵が出るところは :func:`test_a_real_poc_emits_figures_only_when_asked`
    が端から端まで確かめる。
    """
    import ast

    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))

    imported = any(
        isinstance(n, ast.Import) and any(a.name == "examplefig" for a in n.names)
        for n in ast.walk(tree))
    assert imported, "%s が examplefig を import していない" % path.name

    calls = _figure_calls(tree)
    savers = [c for c in calls if c.startswith("save")]
    assert savers, "%s が図を 1 枚も出さない(figs.save* が無い)" % path.name
    # 失敗を黙って捨てない —— 書けなかった理由は本文に出す。
    assert "errors" in calls, (
        "%s が figs.errors() を見ていない(図の失敗が誰にも届かない)" % path.name)


def test_the_wiring_gate_actually_sees_all_of_them():
    """門が空振りしていないこと(``poc_*.py`` を数える側の検算)。"""
    assert len(_poc_paths()) >= _size_floor("examples_poc_files"), \
        [p.name for p in _poc_paths()]
