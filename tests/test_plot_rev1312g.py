"""REV1312G の回帰と通常時の描画 / Regressions and ordinary scenes for REV1312G."""
import hashlib
import json
import math

import numpy as np
import pytest

from fullseye import plot
from fullseye_plot import MORE, from_item, pack
from fullseye_plot_draw import View
from fullseye_view_chart_model import Look
from fullseye_view_chart_words import LANGUAGES


def draw(chart, size=(960, 600), lang="en"):
    # フォントの有無に依存しない描画テスト / Use deterministic text metrics for scene comparisons.
    look = Look(False, lang, 14, lambda text, size, bold=False: len(text) * size * 0.6)
    view = View(chart)
    return view, view.draw(*size, look)


def sample(kind, long=False):
    names = [f"{n} 仕上げ検査工程・組立ライン北側（夜勤）" for n in range(1, 7)] if long else list("ABCDEF")
    if kind in ("pie", "treemap", "waterfall"):
        return plot([30, 15, 10, 22, 19, 16], kind, names=names)
    if kind == "bubble":
        return plot([[6, 1, 1], [5, 2, 4], [4, 3, 9], [2, 5, 16], [1, 6, 0], [0, 7, 25]], kind, names=names)
    series = ["Diameter before finishing", "Diameter after finishing", "外径の検査測定結果（夜勤）"] if long else list("XYZ")
    options = {"second": series[-1]} if kind == "combo" else {}
    return plot([[30, 31, 10], [19, 21, 17], [37, 22, 24], [28, 37, 39], [32, 26, 40], [34, 23, 17]],
                kind, names=names, series=series, **options)


def isolines(scene):
    return [shape[1] for shape in scene if shape[0] == "line" and shape[2] == "#111111"]


@pytest.mark.parametrize("hidden", [[1000, 0], [1e308, 1e308]])
def test_area_range_uses_only_drawn_stacks(hidden):
    view, _ = draw(plot([[1, 2, 0], [*hidden, None], [3, 2, 0], [2, 1, 0]], "area"))
    panel, = view.frame["panels"]
    assert panel["y"][1] == pytest.approx(5 * 1.06)
    assert {cell // 3 for _, _, cell in view.frame["hits"]} == {0, 2, 3}


@pytest.mark.parametrize("kind", [*MORE, "horizontal"])
@pytest.mark.parametrize("size", [(320, 200), (480, 280), (160, 120)])
def test_small_charts_keep_their_marks(kind, size):
    chart = sample(kind, long=True) if kind != "horizontal" else plot(
        [[1, 7], [3, 9], [7, 10]], "bar", horizontal=True,
        names=["長い工程名" * 12] * 3, series=["Before treatment" * 3, "After treatment" * 3])
    view, scene = draw(chart, size)
    panel, = view.frame["panels"]
    x, y, w, h = panel["box"]
    assert 0 <= x < x + w <= size[0] and 0 <= y < y + h <= size[1]
    assert view.frame["hits"] or any(shape[0] == "image" for shape in scene)


def test_one_contour_is_at_the_midpoint_and_round_trips():
    chart = plot([[0, 1], [0, 1]], "contour", levels=1)
    assert chart.fig["levels"] == [0.5]
    view, scene = draw(from_item(pack(chart)))
    line, = isolines(scene)
    left, top, w, h = view.frame["panels"][0]["box"]
    np.testing.assert_allclose(line[:, 0], left + w / 2)
    assert sorted(line[[0, -1], 1]) == pytest.approx([top, top + h])
    field = next(s[5] for s in scene if s[0] == "image")
    assert len(np.unique(field.reshape(-1, 4), axis=0)) == 2


def test_one_contour_crosses_a_complete_cell_when_there_is_a_gap():
    chart = plot([[0, 1, None, 100], [0, 1, None, 100]], "contour", levels=1)
    assert chart.fig["levels"] == [0.5]
    assert len(isolines(draw(chart)[1])) == 1


def test_contour_ends_at_the_edge_of_a_complete_cell():
    chart = plot({"C1": [1, 2, np.nan, 6], "C2": [3, 7, 5, 8]}, "contour")
    view, scene = draw(from_item(pack(chart)))
    lines = isolines(scene)
    assert len(lines) == len(chart.fig["levels"])
    left, top, width, height = view.frame["panels"][0]["box"]
    for level, line in zip(chart.fig["levels"], lines):
        assert np.isfinite(line).all()
        u, v = (line[:, 0] - left) / width, (line[:, 1] - top) / (height / 3)
        assert np.all((v >= 0) & (v <= 1 + 1e-12))
        np.testing.assert_allclose(1 + 2 * u + v + 3 * u * v, level, atol=1e-12)
        assert any(np.isclose(v[[0, -1]], 1))


def test_contour_draws_separate_lines_on_both_sides_of_a_gap():
    z = [[0, 1], [0, 1], [np.nan, np.nan], [0, 1], [0, 1]]
    view, scene = draw(plot(z, "contour", levels=[0.5]))
    upper, lower = isolines(scene)
    left, top, width, height = view.frame["panels"][0]["box"]
    for line, ends in ((upper, [0, 0.25]), (lower, [0.75, 1])):
        np.testing.assert_allclose(line[:, 0], left + width / 2)
        v = (line[:, 1] - top) / height
        np.testing.assert_allclose(sorted(v[[0, -1]]), ends, atol=1e-12)
        assert v.min() >= ends[0] - 1e-12 and v.max() <= ends[1] + 1e-12


@pytest.mark.parametrize(("lang", "row_total"), list(zip(LANGUAGES, (
    "sum of each row", "各行の合計", "各行合计", "每橫列合計", "각 행 합계", "Summe jeder Zeile", "somme de chaque ligne",
))))
def test_percent_caption_and_geometry_use_row_totals(lang, row_total):
    view, scene = draw(plot([[2, 8], [30, 70]], "bar", stacked="percent"), lang=lang)
    assert row_total in " ".join(s[3] for s in scene if s[0] == "text")
    height = view.frame["panels"][0]["box"][3]
    assert [box[3] / height for _, box, _ in view.frame["hits"]] == pytest.approx([0.2, 0.8, 0.3, 0.7])


@pytest.mark.parametrize(("values", "x", "y"), [([[7]], [1.7e18], [1]), ([[8], [9]], [-1.7e18], [2, 3]),
                                               ([[7, 12]], [1.7e18, math.nextafter(1.7e18, math.inf)], [2]),
                                               ([[7, 12]], [-1e308, 1e308], [2])])
def test_epoch_heatmap_cells_can_be_drawn_and_selected(values, x, y):
    view, scene = draw(plot(values, "heatmap", x=x, y=y))
    _, left, top, w, h, _, _ = next(s for s in scene if s[0] == "image")
    x_ticks = [float(s[3].replace("−", "-")) for s in scene if s[0] == "text" and s[2] == top + h + 1.05 * 14]
    assert x_ticks == x
    for r, row in enumerate(values):
        for c, value in enumerate(row):
            px, py = left + w * (c + 0.5) / len(x), top + h * (1 - (r + 0.5) / len(y))
            assert view.plot.values[view.at(px, py)[1]] == value
    view.press(left + 1, top + 1)
    view.drag(left + w - 1, top + h - 1)
    view.release()
    assert view.selection()["values"] == np.ravel(values).tolist()


@pytest.mark.parametrize("horizontal", [False, True])
@pytest.mark.parametrize("factor", [1e307, 8e307])
def test_extreme_bars_have_finite_lengths(horizontal, factor):
    view, scene = draw(plot([factor, 2 * factor], "bar", horizontal=horizontal))
    panel, = view.frame["panels"]
    axis, size = ("x", 2) if horizontal else ("y", 3)
    end = panel[axis][1]
    expected = [panel["box"][size] * (v / end) for v in (factor, 2 * factor)]
    assert [box[size] for _, box, _ in view.frame["hits"]] == pytest.approx(expected)
    assert all(np.isfinite(s[1:5]).all() for s in scene if s[0] == "rect")


def test_extreme_heatmap_key_matches_the_cells():
    _, scene = draw(plot([[-1e308, 0, 1e308]] * 2, "heatmap"))
    field, key = [s[5] for s in scene if s[0] == "image"]
    np.testing.assert_array_equal(field[0, [0, -1]], key[[-1, 0], 0])
    np.testing.assert_array_equal(key[key.shape[0] // 2, 0], field[0, field.shape[1] // 2])
    assert len(np.unique(key.reshape(-1, 4), axis=0)) > 200


@pytest.mark.parametrize("factor", [1e160, 1e-180])
def test_contour_keeps_the_bilinear_curve_at_extreme_scales(factor):
    z = np.array([[1, 7], [2, -6]])
    view, scene = draw(plot(z * factor, "contour", levels=[0.5 * factor]))
    line, = isolines(scene)
    left, top, w, h = view.frame["panels"][0]["box"]
    u, v = (line[:, 0] - left) / w, (line[:, 1] - top) / h
    np.testing.assert_allclose((1 - u) * (1 - v) + 7 * u * (1 - v) + 2 * (1 - u) * v - 6 * u * v, 0.5, atol=1e-10)


@pytest.mark.parametrize("factor", [1e-305, 1e-320])
def test_tiny_treemap_tile_areas_are_their_shares(factor):
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        view, _ = draw(plot([factor, 2 * factor, 3 * factor], "treemap"))
    _, _, w, h = view.frame["panels"][0]["box"]
    areas = {i: box[2] * box[3] for _, box, i in view.frame["hits"]}
    assert [areas[i] / (w * h) for i in range(3)] == pytest.approx([1 / 6, 1 / 3, 1 / 2])


@pytest.mark.parametrize(("kind", "data", "why"), [
    ("bar", [[1, 2], [2, 3], [3, math.inf]], "infinite"),
    ("pie", [1, 2, -3], "negative"),
    ("treemap", [1, 2, -3], "negative"),
    ("bubble", [[1, 1, 2], [2, 2, 3], [3, 3, -4]], "negative"),
])
def test_invalid_value_reports_the_displayed_row(kind, data, why):
    with pytest.raises(ValueError, match=rf"{why} .*\(row 3\)"):
        plot(data, kind)


def ordinary_charts():
    return {
        "1-area": plot([[1, 2], [4, 1], [3, 2], [2, 1]], "area"),
        **{f"2-{kind}": sample(kind, long=True) for kind in MORE},
        "4-levels": plot([[0, 4], [0, 4]], "contour", levels=4),
        "6-percent": plot([[2, 8], [30, 70]], "bar", stacked="percent"),
        "9-grid": plot([[7]], "heatmap", x=[1], y=[1]),
        "10-bars": plot([1, 2], "bar"),
        "11-heatmap": plot([[-4, 0, 4]] * 2, "heatmap"),
        "12-contour": plot([[1, 7], [2, -6]], "contour", levels=[0.5]),
        "13-tiles": plot([1, 2, 3], "treemap"),
        **{f"18-{kind}": sample(kind) for kind in ("bar", "pie", "treemap", "bubble")},
    }


def scene_digest(scene):
    def canonical(v):
        if isinstance(v, np.ndarray):
            if v.dtype == np.uint8:
                return [v.shape, hashlib.sha256(v.tobytes()).hexdigest()]
            return canonical(v.tolist())
        if isinstance(v, (tuple, list)):
            return [canonical(x) for x in v]
        return round(v, 8) + 0.0 if isinstance(v, float) else v

    return hashlib.sha256(json.dumps(canonical(scene)).encode()).hexdigest()


# 修正前のシーンから計測 / Measured from the scenes before the repairs.
ORDINARY = {
    "1-area": "b475fdf06daa5b7cbfb8b9065b5ac5a6a487d3f4398e27835d6fe48ddf07f492",
    "10-bars": "af5a6f906e36d2ed07edada177cebb3de7df55aef9243ef933b7de35f4e4b0ef",
    "11-heatmap": "cb5e4bc4441bb68a423819a54c801a92df9841f014c806374e9cd0922e8528a0",
    "12-contour": "6d90d4fbb8a2a3c4af257c9cce1027764cc6598b5014fc0faaf58878563c01d2",
    "13-tiles": "fd917287043d80d57dbf9b63a3197282df930816497a3e6b0fe0ecbd297587a8",
    "18-bar": "45a0cafa0f3bef4fe8ad8cecf3f805d59df41a34408991140c62fffd181ffd01",
    "18-bubble": "21839563eff480365c6a2aec173ce5f0d302ad6dcfd3b9db1a7773803b4aa195",
    "18-pie": "4f2ebcbc489691151c9d00a12b340f0931b01d0ef545c6b007c31a5215d2bdf6",
    "18-treemap": "70a7096a1a52fb318b4fb78a6e0fd6a551c3460abd64acb2803e31b032ed8268",
    "2-area": "4835aff97ce1a2ef28b44863150f90ec1959a8c353ff8b7d2b65021bcf80ef9d",
    "2-bar": "45129bacc1799f5ee4101ffb34d113cd2e90859fbb013537849f22dbdc52a62b",
    "2-bubble": "b059e9bfd5c517d205ad3e0138db4e3db5406c85ad2488510e95bb52762072ba",
    "2-combo": "4e3b906f13fc31453379834e961e4c94ba99441fd4a3c7574361271c2e692360",
    "2-contour": "6758a06e4649f3dcab4aa6122fa82872723fdd1628a0782fdec3bd230ba3c380",
    "2-heatmap": "5f241fb2b43faa4ea8d2040326081018da68985ada4d215f9b032adbc301c282",
    "2-pie": "343ee15216011a0b6d4b2de8ed4a4c80095986cd883879d20b8cc3551d1d4c50",
    "2-radar": "9b85c177c809055e2b1270e8ec6d43e9117a5bbfd0aa6473a4e18133691ddbca",
    "2-treemap": "9b56eeb99e5a4187012f9e0dfe8de5d677a5ff34fbb629e9fec2f07c74b1ce8a",
    "2-waterfall": "1e9f57b425592db3f3c538ce356dc1fa3d083ede2a9c9943ad3ac46dc0990f89",
    "4-levels": "30ce792b96c91d18b0afa69c3e387067dade9a1fad5cdfbf241c5ea146c4f284",
    "6-percent": "e6e80bd4c55b60a8cfc4ebe874584ba617fc445eaa6749434cbb9c449bb98e76",
    "9-grid": "20d4d0122ebb8c36664b6194f1365cac89cc08a09ff245b5bfb8bcb66d68dabf",
}


@pytest.mark.parametrize(("name", "chart"), ordinary_charts().items())
def test_ordinary_picture_is_unchanged(name, chart):
    view, scene = draw(chart)
    assert view.frame["panels"]
    assert scene_digest(scene) == ORDINARY[name]
