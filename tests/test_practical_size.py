"""Practical series 2 (fullseye/practical/size.py): known sizes, and no OK or NG that the measurement cannot carry."""
import numpy as np
import pytest
from scipy import ndimage

from fullseye.practical import size

SCALE = {"mm_per_px": 0.1, "u": 0.0, "lens": 0.0, "tilt": 0.3}


def plate(blur=0.8, noise=0.004, squeeze=1.0):
    """A bright plate, 50 mm high, with holes of 8 and 5 mm, 40 mm apart; 0.1 mm per px. ``squeeze`` shortens x."""
    a = np.zeros((640, 900))
    y, x = np.mgrid[:640, :900].astype(float)
    for dy in (-0.375, -0.125, 0.125, 0.375):
        for dx in (-0.375, -0.125, 0.125, 0.375):
            u, v = (x + dx - 450.3) / squeeze, y + dy - 320.2
            m = (np.abs(u) < 400) & (np.abs(v) < 250) & (np.hypot(u + 200, v) > 40) & (np.hypot(u - 200, v) > 25)
            a += m / 16
    return ndimage.gaussian_filter(0.15 + 0.6 * a, blur) + np.random.default_rng(1).normal(0, noise, a.shape)


def items(squeeze=1.0, tol=0.05, **nominal):
    want = {"A": 8.0, "B": 5.0, "width": 50.0, "pitch": 40.0, **nominal}
    return [{"name": "A", "circle": [450 - 200 * squeeze + 3, 318, 42], "nominal": want["A"], "tol": tol},
            {"name": "B", "circle": [450 + 200 * squeeze - 3, 322, 23], "nominal": want["B"], "tol": tol},
            {"name": "width", "across": [450, 72, 450, 568], "nominal": want["width"], "tol": tol},
            {"name": "pitch", "between": ["A", "B"], "nominal": want["pitch"], "tol": tol}]


@pytest.mark.parametrize("blur", [0.8, 2.0])
def test_known_sizes_lie_inside_of_the_uncertainty(blur):
    r = size.run(plate(blur), items(), SCALE)
    for name, true in {"A": 8.0, "B": 5.0, "width": 50.0, "pitch": 40.0}.items():
        c = r["items"][name]
        assert abs(c["value"] - true) < c["seen"] < 0.04 and c["verdict"] == "unknown" and "without a master" in c["reason"]
    assert r["verdict"] == "unknown"                                  # an estimate is never OK or NG


@pytest.mark.parametrize("scale, word", [(None, "scale is not known"), ({"mm_per_px": 0.1, "u": 0.0}, "bend of the lens")])
def test_without_scale_or_lens_nothing_is_judged(scale, word):
    r = size.run(plate(), items(), scale)
    assert {c["verdict"] for c in r["items"].values()} == {"unknown"} and word in r["items"]["A"]["reason"]


def test_a_tilt_and_a_blur_are_told():
    tilted = size.run(plate(squeeze=0.97), items(squeeze=0.97), SCALE)
    assert {c["verdict"] for c in tilted["items"].values()} == {"unknown"} and "tilted" in tilted["items"]["A"]["reason"]
    soft = size.run(plate(blur=5.0), items(), SCALE)
    assert "blurred" in soft["items"]["A"]["reason"] and soft["verdict"] == "unknown"


def test_a_missing_hole_is_unknown_and_so_is_what_needs_it():
    want = items()
    want[1]["circle"] = [450, 200, 20]
    r = size.run(plate(), want, SCALE)
    assert r["items"]["B"]["value"] is None and r["items"]["pitch"]["verdict"] == "unknown" and r["verdict"] == "unknown"


def test_a_known_circle_gives_the_scale():
    r = size.run(plate(), items()[1:3], {"circle": [250, 320, 40], "diameter": 8.0, "lens": 0.0, "tilt": 0.3})
    assert r["items"]["B"]["value"] == pytest.approx(5.0, abs=r["items"]["B"]["seen"])
    assert r["items"]["width"]["value"] == pytest.approx(50.0, abs=r["items"]["width"]["seen"])


def _seen(discs, tilt=0.0, size=(600, 1200), focal=900.0, rings=False):
    """Discs (x, y, r in px of the flat plane) seen by a camera tilted about the short axis of the photo; 3 x 3 samples in a pixel."""
    n = 3
    y, x = (np.mgrid[0:size[0] * n, 0:size[1] * n] + 0.5) / n - 0.5
    u, v = x - size[1] / 2, y - size[0] / 2
    a = np.radians(tilt)
    d = np.cos(a) - u / focal * np.sin(a)                             # where the ray meets the tilted plane
    px, py = u / d + size[1] / 2, v / d + size[0] / 2                 # along the slope u / d, across it v / d, both in px of the plane
    im = np.full(px.shape, 0.2)
    for cx, cy, r in discs:
        q = np.hypot(px - cx, py - cy)
        im[q < r] = 0.6
        if rings:                                                     # a pattern whose edges are stronger than the rim
            wave = np.sin(24 * np.arctan2(py - cy, px - cx)) > 0
            im[(q < 0.86 * r) & (q > 0.76 * r) & wave] = 1.0
            im[(q < 0.70 * r) & (q > 0.60 * r) & ~wave] = 0.0
    im = im.reshape(size[0], n, size[1], n).mean((1, 3))
    return np.clip(ndimage.gaussian_filter(im, 0.8) + np.random.default_rng(0).normal(0, 0.004, im.shape), 0, 1)


def test_u_covers_the_near_side_of_a_tilted_camera():
    """Real coins showed it: a tilt of 5 degrees hardly makes a circle oval (0.4 %), but the same coin is 5 % larger on the near side."""
    im = _seen([(150, 300, 60), (1050, 300, 60)], tilt=5.0)
    scale = {"circle": [150, 300, 58], "diameter": 20.0, "lens": 0.0}
    r = size.run(im, [{"name": "far", "circle": [1050, 300, 62], "nominal": 20.0, "tol": 0.3}], scale)["items"]["far"]
    assert abs(r["value"] - 20.0) > 0.5 and abs(r["value"] - 20.0) < r["seen"]
    flat = {**scale, "tilt": 0.05, "distance": float("inf")}           # a fixture and a telecentric lens: U is small again
    r = size.run(_seen([(150, 300, 60), (1050, 300, 60)]), [{"name": "far", "circle": [1050, 300, 62], "nominal": 20.0, "tol": 0.3}], flat)["items"]["far"]
    assert abs(r["value"] - 20.0) < r["seen"] < 0.1


def test_outer_takes_the_rim_and_not_the_pattern():
    im = _seen([(300, 300, 100), (800, 300, 80)], rings=True)
    r = size.run(im, [{"name": "coin", "circle": [805, 296, 76], "outer": True}], {"circle": [296, 303, 104], "outer": True, "diameter": 25.0, "lens": 0.0})["items"]["coin"]
    assert abs(r["value"] - 20.0) < min(0.1, r["seen"])


def test_outer_says_when_the_rim_is_not_clear():
    im = _seen([(300, 300, 100)])
    im = np.clip(im + 1.5 * ndimage.gaussian_filter(np.random.default_rng(1).normal(0, 1, im.shape), 1.2), 0, 1)      # a coarse cloth
    r = size.run(im, [{"name": "coin", "circle": [300, 300, 100], "outer": True}], {"mm_per_px": 0.1, "u": 0.0, "lens": 0.0})["items"]["coin"]
    assert r["value"] is None and "rim is not clear" in r["reason"] and r["verdict"] == "unknown"


def test_an_unknown_error_of_the_scale_is_said():
    r = size.run(plate(), items(), {"mm_per_px": 0.1, "lens": 0.0})
    assert r["verdict"] == "unknown" and "how sure" in r["items"]["A"]["reason"] and r["unit"] == "mm"


# ---- against a master ----

def lit(seed, hole=0.0, lamp=30.0, blur=1.0, gain=1.0, zoom=1.0, tilt=0.0, at=None, chamfer=2.5):
    """A plate with two holes (80 and 50 px) whose chamfer shines on the side of the lamp, laid down a little differently each time.

    ``hole`` = how much larger both holes are, in px. The true size is the inner edge of the chamfer."""
    from scipy import ndimage
    rng = np.random.default_rng(seed)
    dx, dy = rng.uniform(-6, 6, 2) if at is None else at
    n, im, L = 4, np.zeros((360, 520)), np.radians(lamp)
    y, x = np.mgrid[:360, :520].astype(float)
    for sy in (np.arange(n) + 0.5) / n - 0.5:
        for sx in (np.arange(n) + 0.5) / n - 0.5:
            u, v = (x + sx - 260) / zoom / np.cos(np.radians(tilt)) - dx, (y + sy - 180) / zoom - dy
            val = np.where((np.abs(u) < 220) & (np.abs(v) < 140), 0.7, 0.15)
            for cx, d in ((-110, 80 + hole), (110, 50 + hole)):
                r = np.hypot(u - cx, v)
                val[r < d / 2] = 0.15
                ring = (r >= d / 2) & (r < d / 2 + chamfer)
                val[ring] = 0.7 * (0.6 + 0.5 * ((u[ring] - cx) * np.cos(L) + v[ring] * np.sin(L)) / r[ring])
            im += val / n ** 2
    return np.clip(ndimage.gaussian_filter(im, blur) * gain + rng.normal(0, 0.004, im.shape), 0, 1)


def wanted(tol=0.06, **more):
    return [{"name": "A", "circle": [150, 180, 42], "nominal": 8.0, "tol": tol, "master": 8.0, "u_master": 0.001, **more},
            {"name": "B", "circle": [370, 180, 27], "nominal": 5.0, "tol": tol, "master": 5.0, "u_master": 0.001, **more}]


@pytest.fixture(scope="module")
def master():
    return [lit(0, at=(0, 0))] + [lit(s) for s in range(1, 5)]


def test_the_master_takes_away_what_light_and_chamfer_do(master):
    photo = lit(20, hole=0.3)                                         # 0.03 mm larger than the master
    alone = size.run(photo, [{"name": "A", "circle": [150, 180, 42]}], {"mm_per_px": 0.1, "u": 0.0, "lens": 0.0, "tilt": 0.0})["items"]["A"]
    assert abs(alone["value"] - 8.03) > 0.05                          # the chamfer is in it
    r = size.run(photo, wanted(), master=master)
    for name, true in (("A", 8.03), ("B", 5.03)):
        c = r["items"][name]
        assert abs(c["value"] - true) < 0.012 and c["U"] < 0.025 and c["verdict"] == "OK"
    assert r["verdict"] == "OK"
    assert size.run(lit(21, hole=1.5), wanted(), master=master)["verdict"] == "NG"
    near = size.run(lit(22, hole=0.6), wanted(), master=master)["items"]["A"]
    assert near["verdict"] == "unknown" and "limit lies inside" in near["reason"]
    assert "narrower" in size.run(lit(20), wanted(tol=0.001), master=master)["items"]["A"]["reason"]
    assert size.run(photo, wanted(tol=0.001), master=master)["items"]["A"]["verdict"] == "NG"      # 8.03 +- 0.02 lies outside of 8 +- 0.001 all the same


@pytest.mark.parametrize("other, word", [({"gain": 0.6}, "light"), ({"blur": 2.6}, "focus"), ({"tilt": 12.0}, "oval")])
def test_a_part_taken_otherwise_than_the_master_is_not_judged(master, other, word):
    r = size.run(lit(23, **other), wanted(tol=1.0), master=master)
    assert r["verdict"] == "unknown" and any(word in c["reason"] for c in r["items"].values())


@pytest.mark.parametrize("other", [{"zoom": 1.004}, {"zoom": 0.996}, {"tilt": 3.0}])
def test_a_camera_that_moved_a_little_is_in_u(master, other):
    """0.4 % nearer adds 0.03 mm to 8 mm: it must not become an NG, nor hide in a small U."""
    r = size.run(lit(25, **other), wanted(tol=0.02), master=master)
    for name, true in (("A", 8.0), ("B", 5.0)):
        c = r["items"][name]
        assert c["verdict"] != "NG" and abs(c["value"] - true) < c["U"]


def test_what_is_not_known_of_the_master_is_not_ok(master):
    photo = lit(24)
    r = size.run(photo, wanted(), master=master[:1])
    assert r["verdict"] == "unknown" and "at least 5" in r["items"]["A"]["reason"]
    two, five = (size.run(photo, wanted(), master=master[:n])["items"]["A"]["U"] for n in (2, 5))
    assert two > five
    left = [{k: v for k, v in it.items() if k != "u_master"} for it in wanted()]
    assert "how sure" in size.run(photo, left, master=master)["items"]["A"]["reason"]
    left = [wanted()[0], {k: v for k, v in wanted()[1].items() if k not in ("nominal", "tol")}]
    r = size.run(photo, left, master=master)
    assert r["verdict"] == "OK" and any("not part of the verdict: B" in n for n in r["notes"])
    with pytest.raises(ValueError, match="not both"):
        size.run(photo, wanted(), {"mm_per_px": 0.1}, master=master)
    with pytest.raises(ValueError, match="does not look like|not found"):
        size.run(np.random.default_rng(0).random((360, 520)), wanted(), master=master)


def test_a_verdict_without_edge_tol_never_stands_alone(master, tmp_path):
    import json
    photo = lit(20, hole=0.3)
    r = size.run(photo, wanted(), master=master)
    assert r["verdict"] == "OK" and size.verdict_text(r, "OK") == "OK(面取りと厚みの違いは見ていない)"
    files = size.write(r, tmp_path / "a", "en")
    said = json.loads(open(files["json"], encoding="utf-8").read())
    assert said["verdict_text"] == said["items"][0]["verdict_text"] == "OK (differences in chamfer and thickness were not looked at)"
    assert open(files["html"], encoding="utf-8").read().count("differences in chamfer and thickness were not looked at") >= 3
    assert "differences in chamfer" in open(files["table"], encoding="utf-8-sig").read()
    r = size.run(photo, wanted(tol=0.5), master=master, edge_tol=0.1)
    c = r["items"]["A"]
    assert size.verdict_text(r, "OK") == "OK(厚みの違いは見ていない)" and c["verdict"] == "OK" and c["U"] > 0.2      # 2 x 0.1 / sqrt(3), k = 2
    assert "edge form" in size.run(photo, wanted(tol=0.06), master=master, edge_tol=0.1)["items"]["A"]["reason"] and size.chart(r).shape[1] == 900
    with pytest.raises(ValueError, match="at least 4"):
        size.run(photo, wanted(), master=master, anchor=[[1, 2, 3], [4, 5, 6]])


def test_the_command_shows_the_answer_even_when_the_report_cannot_be_written(tmp_path, capsys):
    out = tmp_path / "out"
    assert size.main(["--out", str(out)]) == 0
    said = capsys.readouterr().out
    assert "判定: NG(面取りと厚みの違いは見ていない)" in said and (out / "report.html").exists() and (out / "chart.png").exists()
    (out / "report.xlsx").unlink()
    (out / "report.xlsx").mkdir()
    assert size.main(["--out", str(out), "--edge-tol", "0.005", "--lang", "en"]) == 2
    said = capsys.readouterr()
    assert "verdict: NG (a different thickness was not looked at)\n" in said.out and "report.xlsx" in said.err
    assert size.main(["nothing.png", "--out", str(out)]) == 2


def test_the_mcp_tool_gives_the_answer_of_the_command(tmp_path, monkeypatch):
    from fullseye import imgio
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool
    monkeypatch.setenv("FULLSEYE_MCP_ROOT", str(tmp_path))
    part, masters, items = size.sample()
    for n, a in [("part", part)] + [("m%d" % i, a) for i, a in enumerate(masters)]:
        imgio.save(str(tmp_path / (n + ".png")), a)
    r = call_tool("fullseye_measure_size", {"path": "part.png", "masters": ["m%d.png" % i for i in range(5)], "items": items}, Catalog.load(), HandleStore())
    s = r["structuredContent"]
    assert not r.get("isError") and s["verdict"] == "NG" and "面取りと厚みの違いは見ていない" in s["verdict_text"] and "面取り" in r["content"][0]["text"]
    assert s["items"][0]["value"] == pytest.approx(8.10, abs=0.015) and s["items"][1]["verdict"] == "OK"


def test_marks_on_the_fixture_tell_a_nearer_camera_from_a_larger_part():
    marks = [(-235, -155), (235, -155), (-235, 155), (235, 155)]

    def shot(seed, zoom=1.0, **kw):
        y, x = np.mgrid[:360, :520].astype(float)
        im = lit(seed, zoom=zoom, **kw)
        for u, v in marks:
            im = im + 0.6 / (1 + np.exp(np.clip((np.hypot(x - 260 - u * zoom, y - 180 - v * zoom) - 9 * zoom) / 0.5, -50, 50)))
        return np.clip(im, 0, 1)
    masters = [shot(0, at=(0, 0))] + [shot(i) for i in range(1, 5)]
    part = shot(30, zoom=1.01, hole=0.3)                              # the camera is 1 % nearer, the holes are 0.03 mm larger
    places = [[260 + u, 180 + v, 9] for u, v in marks]
    plain, held = (size.run(part, wanted(), master=masters, anchor=a) for a in (None, places))
    assert plain["verdict"] == "unknown" and held["verdict"] == "OK"
    assert abs(held["items"]["A"]["value"] - 8.03) < min(0.015, held["items"]["A"]["U"])


def test_an_estimate_shows_no_uncertainty(tmp_path, capsys):
    part = size.sample()[0]
    r = size.run(part, [{"name": "A", "circle": [150, 180, 42], "nominal": 8.0, "tol": 0.05}], {"mm_per_px": 0.1})
    said = size.plain(r, "ja")["items"][0]
    assert said["U"] is None and said["u_parts"] == {} and "見本がない" in said["u_reason"] and said["value"] == pytest.approx(8.31)
    assert said["value_text"] == "目安 8.31 mm(どれだけ外れるかは分からない。見本が要る)"
    long = size.run(part, [{"name": "穴の名前" * 30, "circle": [150, 180, 42]}], {"mm_per_px": 0.1})
    assert size.answer_picture(long).shape[1:] == (part.shape[1], 3)  # a label wider than the photo is made smaller
    files = size.write(r, tmp_path, "ja")
    assert not any("0.114" in open(files[n], encoding="utf-8").read() for n in ("html", "json", "table")) and "±" not in said["value_text"]


def test_the_differences_from_the_master_are_numbers_with_a_limit(master):
    r = size.run(lit(20, hole=0.3), wanted(), master=master)
    checks = size.plain(r)["items"][0]["checks"]
    assert set(checks) == {"light", "focus", "tilt", "place", "turn", "edge", "form", "blunt"} and all(0 <= q["value"] < q["limit"] for q in checks.values())
    row = size.check_rows(r, "ja")[0]
    assert "明るさの違い [段差の %]" in row and "限り: 傾きの違い" in row


def test_every_sentence_has_its_japanese():
    import ast
    import inspect
    found = set()
    for node in ast.walk(ast.parse(inspect.getsource(size))):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
            found.add(node.exc.args[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "append" and getattr(node.func.value, "id", "") == "notes":
            found.add(node.args[0])
        elif isinstance(node, ast.Assign):
            pairs = [(t, node.value) for t in node.targets]
            pairs += [q for t, v in pairs if isinstance(t, ast.Tuple) and isinstance(v, ast.Tuple) for q in zip(t.elts, v.elts)]
            for left, v in pairs:
                if getattr(left, "id", "") in ("why", "blocked") or (isinstance(left, ast.Subscript) and getattr(left.slice, "value", "") == "reason"):
                    found.add(v)
    texts = {c.value for v in found for c in ast.walk(v) if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.count(" ") >= 3}
    assert len(texts) > 35
    texts -= {"%d numbers with commas are needed, got %r"}             # said by argparse, which speaks English everywhere
    assert not {t for t in texts if t not in size.JA and t not in size.PARTS}
    assert size.say("in a photo of the master: only 40 % of the circle has an edge") == "見本の写真で: 円の 40 % にしか縁がない"
    assert size.say("the tolerance is narrower than the measurement (U = 0.2266 mm, mostly from the edge form)").endswith("一番大きい元は面取りの公差)")


def test_a_different_thickness_is_added_to_u_in_full(master):
    photo = lit(20, hole=0.3)
    plain, held = (size.run(photo, wanted(tol=0.5), master=master, edge_tol=0.01, **k) for k in ({}, {"height_tol": 1.0, "distance": 300.0}))
    for name, c in held["items"].items():
        assert c["U"] - plain["items"][name]["U"] == pytest.approx(c["value"] / 299, rel=1e-9)            # not a root of squares
    assert size.verdict_text(held, "OK") == "OK" and size.verdict_text(plain, "NG", "en") == "NG (a different thickness was not looked at)"
    assert size.verdict_text(size.run(photo, wanted(), master=master, height_tol=1.0, distance=300.0), "OK") == "OK(面取りの違いは見ていない)"
    for k in ({"height_tol": 1.0}, {"distance": 300.0}):
        with pytest.raises(ValueError, match="go together"):
            size.run(photo, wanted(), master=master, **k)
    with pytest.raises(ValueError, match="smaller than distance"):
        size.run(photo, wanted(), master=master, height_tol=300.0, distance=300.0)


# ---- the independent review of 2026-12-27 ----

def test_one_width_and_a_tilted_camera_is_unknown():
    """A tilt can make a width look right; that nothing is seen at the width itself is no proof that the camera stood still."""
    def tilted(seed, tilt=0.0):
        im = lit(seed)
        if not tilt:
            return im
        from scipy import ndimage
        y, x = np.mgrid[:im.shape[0], :im.shape[1]].astype(float)
        u, v = x - im.shape[1] / 2, y - im.shape[0] / 2
        q = 1 + np.tan(np.radians(tilt)) * u / 1500
        return ndimage.map_coordinates(im, [v * q + im.shape[0] / 2, u * q + im.shape[1] / 2], order=3, mode="nearest")
    masters = [tilted(0)] + [tilted(i) for i in range(1, 5)]
    item = [{"name": "w", "across": [260, 40, 260, 320], "master": 28.0, "u_master": 0.001, "nominal": 28.0, "tol": 0.06}]
    still, moved = (size.run(tilted(30, t), item, master=masters)["items"][item[0]["name"]] for t in (0.0, 3.0))
    assert moved["verdict"] == "unknown" and moved["u_parts"]["view"] > 3 * still["u_parts"]["view"] >= 3 * size.STILL * item[0]["master"] / 2


def test_a_part_in_another_place_is_not_judged(master):
    r = size.run(np.roll(lit(20, hole=0.3), 40, 1), wanted(), master=master)
    c = r["items"]["A"]
    assert c["verdict"] == "unknown" and "same place" in c["reason"] and c["checks"]["place"][0] > c["checks"]["place"][1]
    near = size.run(lit(20, hole=0.3), wanted(), master=master, lens=0.0)["items"]["A"]
    assert near["u_parts"]["lens"] == 0 and near["verdict"] == "OK"


def test_dirt_or_a_chip_on_the_edge_is_not_judged(master):
    photo = lit(20, hole=0.3)
    c = size.run(photo, wanted(), master=master)["items"]["A"]
    (cy, cx), r = c["centre"], c["r"]
    y, x = np.mgrid[:photo.shape[0], :photo.shape[1]]
    for angle, value in ((0.5, photo[int(cy), int(cx)]), (2.5, 1.0 - photo[int(cy), int(cx)])):
        bad = photo.copy()
        bad[np.hypot(y - cy - r * np.sin(angle), x - cx - r * np.cos(angle)) < 0.2 * r] = value
        c = size.run(bad, wanted(), master=master)["items"]["A"]
        assert c["verdict"] == "unknown" and "dirt or a chip" in c["reason"]


def test_slips_of_the_pen_are_named(master):
    photo = lit(20, hole=0.3)
    with pytest.raises(ValueError, match="item A: the master .* differ by more than 10 %"):
        size.run(photo, [{**i, "master": i["master"] / 10} if i["name"] == "A" else i for i in wanted()], master=master)
    free = [{k: v for k, v in i.items() if k not in ("nominal", "tol")} for i in wanted()]
    if len(free) > 1:
        with pytest.raises(ValueError, match="do not fit together.*A"):
            size.run(photo, [{**i, "master": i["master"] / 10} if i["name"] == "A" else i for i in free], master=master)
    a = wanted()[0]
    for change, said in (({"edgetol": 0.1}, "edgetol"), ({"tol": "0.05"}, "tol has to be a number"), ({"tol": -1}, "too small"), ({"across": [1, 2, 3, 4]}, "one of circle")):
        with pytest.raises(ValueError, match=said):
            size.run(photo, [{**a, **change}], master=master)
    with pytest.raises(ValueError, match="go together"):
        size.run(photo, [{k: v for k, v in a.items() if k != "tol"}], master=master)


def test_the_same_photo_counts_once_and_the_order_of_the_items_is_free(master):
    photo = lit(20, hole=0.3)
    r = size.run(photo, wanted(), master=[master[0]] * 5)
    assert r["masters"] == 1 and r["verdict"] == "unknown" and any("counts once" in n for n in r["notes"])
    part, masters, items = size.sample()
    pitch = {"name": "p", "between": ["A", "B"], "master": 22.0, "u_master": 0.001, "nominal": 22.0, "tol": 0.05}
    a, b = (size.run(part, q, master=masters)["items"]["p"] for q in ([pitch, *items], [*items, pitch]))
    assert a["value"] == pytest.approx(b["value"], rel=2.3e-10) and a["value"] == pytest.approx(22.0, abs=0.02)


def test_items_as_windows_writes_them(tmp_path):
    text = '[{"name": "穴", "circle": [1, 2, 3]}]'
    for i, code in enumerate(("utf-8", "utf-8-sig", "cp932", "utf-16")):
        (tmp_path / ("%d.json" % i)).write_bytes(text.encode(code))
        assert size.read_items(tmp_path / ("%d.json" % i))[0]["name"] == "穴"
    (tmp_path / "bad.json").write_text('[{"name": "A" "tol": 1}]', "utf-8")
    with pytest.raises(ValueError, match="bad.json is not valid JSON at line 1, column 15"):
        size.read_items(tmp_path / "bad.json")
    with pytest.raises(ValueError, match="no such file"):
        size.read_items(tmp_path / "none.json")


# ---- the second review ----

def chamfered(seed, band=0.3, chamfer=2.0, half=None, slot=40.0):
    """A dark plate before a light ground with a hole (r = 40) and a slot; the chamfer has its own brightness, on one half its own again."""
    rng = np.random.default_rng(seed)
    dx, dy = rng.uniform(-3, 3, 2) if seed else (0.0, 0.0)
    y, x = np.mgrid[:360, :520].astype(float)
    u, v = x - 260 - dx, y - 180 - dy
    look = np.where(u < -110, half, band) if half is not None else np.full(u.shape, band)

    def cover(d):
        return np.clip(0.5 - d, 0, 1)
    out = np.maximum(np.abs(u) - 220, np.abs(v) - 140)
    d = np.maximum.reduce([out, 40 - np.hypot(u + 110, v), np.minimum(slot / 2 - np.abs(u - 100), 60 - np.abs(v))])
    a, b = cover(d), cover(d + chamfer)
    im = 0.82 * (1 - a) + 0.2 * b + look * (a - b)
    return np.clip(ndimage.gaussian_filter(im, 0.9) + rng.normal(0, 0.008, im.shape), 0, 1)


SLOT = [{"name": "hole", "circle": [150, 180, 40], "master": 8.0, "u_master": 0.001, "nominal": 8.0, "tol": 0.2},
        {"name": "slot", "across": [340, 180, 380, 180], "master": 4.0, "u_master": 0.001, "nominal": 4.0, "tol": 0.2}]


def test_a_chamfer_that_looks_different_is_in_u_or_not_judged():
    master = [chamfered(i) for i in range(5)]
    same = size.run(chamfered(20), SLOT, master=master)["items"]
    assert all(c["verdict"] == "OK" and c["U"] < 0.05 and c["checks"]["form"][0] < c["checks"]["form"][1] for c in same.values())
    stopped, reasons = 0, ""
    for k, look in enumerate(({"band": 0.34}, {"band": 0.45}, {"band": 0.7}, {"band": 0.05}, {"half": 0.6}, {"band": 0.5, "chamfer": 1.4})):
        for name, c in size.run(chamfered(30 + k, **look), SLOT, master=master)["items"].items():
            if c["verdict"] == "unknown":
                stopped += 1
                reasons += c["reason"]
            else:
                assert abs(c["value"] - {"hole": 8.0, "slot": 4.0}[name]) < c["U"] + 0.01, (look, name)
    assert stopped >= 8 and "look like that of the master" in reasons


def test_a_clean_slot_and_a_line_over_a_corner_are_no_dirt():
    items = [SLOT[1],
             {"name": "edge", "across": [40, 60, 480, 60], "master": 44.0, "u_master": 0.001, "nominal": 44.0, "tol": 1.0}]
    master = [chamfered(i) for i in range(5)]                             # the line of "edge" runs 15 px over the corner at y = 40
    for seed in range(40, 46):
        r = size.run(chamfered(seed), items, master=master)["items"]
        assert not [c["reason"] for c in r.values() if "piece of the edge" in c["reason"]]


def test_the_form_of_an_edge_with_a_wider_chamfer_is_allowed_by_its_tolerance():
    t = np.arange(-70, 71) * 0.1

    def edge(width, height=0.2):
        from scipy.special import erf
        return height * (1 + erf(t / 1.5)) / 2 + (1 - height) * (1 + erf((t - width) / 1.5)) / 2
    assert size._unlike(edge(2.0), edge(2.0)) < 1e-9 and size._unlike(edge(3.5), edge(2.0)) > size.FORM
    plain, allowed = size._unlike(edge(3.5), edge(2.0)), size._unlike(edge(3.5), edge(2.0), 1.6)
    assert allowed < 0.5 * plain                                       # the width is allowed for
    assert size._unlike(edge(2.0, 0.6), edge(2.0), 0.3) > 0.5 * size._unlike(edge(2.0, 0.6), edge(2.0))      # another brightness is not


# ---- the edge of the part is blunter or sharper than that of the master ----

@pytest.mark.parametrize("chamfer, how", [(2.9, "blunter"), (3.0, "blunter"), (2.0, "sharper")])
def test_a_chamfer_a_little_wider_or_narrower_is_not_silent(master, chamfer, how):
    """0.05 mm more chamfer looks like a hole 0.05 mm larger. It was taken for a little blur, and U stayed at 0.03 mm (21 of 64 drawn photos)."""
    r = size.run(lit(40, chamfer=chamfer), wanted(tol=0.05), master=master, edge_tol=0.01)
    for name, true in (("A", 8.0), ("B", 5.0)):
        c = r["items"][name]
        assert 0.03 < abs(c["value"] - true) < c["U"] and c["verdict"] == "unknown"
        assert how in c["reason"] and "chamfer, focus or movement may be the cause" in c["reason"]
        assert c["checks"]["blunt"][0] > c["checks"]["blunt"][1]
    assert "見本より" in size.say(r["items"]["A"]["reason"]) and "面取り・ピント・動きの可能性" in size.say(r["items"]["A"]["reason"])


def test_a_blunter_edge_is_judged_when_the_tolerance_is_wide_and_said_in_a_note(master):
    r = size.run(lit(41, blur=1.12), wanted(tol=0.4), master=master, edge_tol=0.01)
    assert r["verdict"] == "OK" and all(0.05 < c["U"] < 0.4 for c in r["items"].values())
    note = [size.say(n) for n in r["notes"] if "blunter" in n]
    assert note == ["A, B: 縁が見本より鈍いので U を広げた。面取り・ピント・動きの可能性。部品を見て確かめる"]


def test_photos_like_the_master_are_not_called_blunt(master):
    """Another place, light within 10 % and three times the noise: U stays small."""
    rng = np.random.default_rng(5)
    for seed in range(50, 55):
        photo = lit(seed, gain=0.92 + 0.04 * (seed - 50), hole=0.2)
        photo = np.clip(photo + rng.normal(0, 0.008, photo.shape), 0, 1)
        r = size.run(photo, wanted(tol=0.08), master=master, edge_tol=0.01)
        assert r["verdict"] == "OK" and not [n for n in r["notes"] if "than that of the master" in n]


def test_the_change_of_the_edge_width_is_measured_in_px2_and_the_masters_set_its_limit():
    from scipy.special import erf
    t = np.arange(-70, 71) * 0.1

    def edge(var):
        return (1 + erf(t / np.sqrt(2 * var))) / 2
    assert size._wider(edge(1.6), edge(1.5)) == pytest.approx(0.1, abs=0.01) and size._wider(edge(1.4), edge(1.5)) == pytest.approx(-0.1, abs=0.01)

    def item(*forms):
        return {"form": np.array(forms), "width": 2.563 * 1.3}

    def two(var, w):                                                   # a chamfer w px wide, half as bright as the plate
        return (edge(var) + (1 + erf((t - w) / np.sqrt(2 * var))) / 2) / 2
    still, wander = ([(item(*[edge(1.5 + d)] * 5), {}) for d in q] for q in ((0, 0, 0, 0, 0), (-0.1, 0.1, 0, -0.05, 0.05)))
    part = item(*[edge(1.6)] * 5)
    seen, limit, px, how = size._blunt_change(part, {}, still, 0.0)
    assert seen == pytest.approx(0.1, abs=0.01) and limit == size.BLUNT and px == pytest.approx(2 * size.CHAMFER * np.sqrt(0.1), rel=0.05) and how == "blunter"
    assert size._blunt_change(part, {}, wander, 0.0)[2:] == (0.0, "")  # the focus of the masters wandered as much
    assert size._blunt_change(part, {}, still, 0.7)[2:] == (0.0, "")   # a chamfer 0.7 px wide was allowed for
    mixed = size._blunt_change(item(*map(edge, (1.5, 1.7, 1.3, 1.5, 1.5))), {}, still, 0.0)
    assert mixed[3] == "blunter in places and sharper in others" and mixed[2] > 0.5
    assert size._bare(edge(0.8)) and not size._bare(two(0.8, 2.0))
    with_chamfer = [(item(*[two(0.8, 2.0)] * 5), {})] * 5
    assert size._blunt_change(item(*[two(0.8, 2.1)] * 5), {}, with_chamfer, 0.0)[2:] == (0.0, "")     # good parts are not all alike: 0.1 px
    assert size._blunt_change(item(*[two(0.8, 2.4)] * 5), {}, with_chamfer, 0.0)[3] == "blunter"


# ---- the independent review of 2026-12-28 ----

def posed(seed, part=(0.0, 0.0), camera=(0.0, 0.0), distance=300.0, pitch=18.0, shift=(0.0, 0.0)):
    """A plate of 36 x 22 mm with holes of 8 and 5.2 mm on a fixture with four marks, drawn through a pinhole camera, 0.1 mm per px.

    ``part`` and ``camera`` = (angle, direction) in degrees; the lowest corner of the plate rests on the fixture."""
    from scipy import ndimage

    def turn(angle, toward):                                          # the side ``toward`` comes nearer to the camera
        a, b = np.radians(angle), np.radians(toward)
        k = np.array([[0, 0, np.cos(b)], [0, 0, np.sin(b)], [-np.cos(b), -np.sin(b), 0]])
        return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k

    def back(R, at):                                                   # mm in the picture -> mm on a plane
        M = np.c_[turn(*camera) @ R[:, :2], turn(*camera) @ at + (0, 0, distance)]
        return np.linalg.inv(np.diag([distance, distance, 1.0]) @ M)
    R = turn(*part)
    lift = max((R @ (x, y, 0))[2] for x in (-18, 18) for y in (-11, 11))
    planes, out = (back(np.eye(3), np.zeros(3)), back(R, np.array([*shift, -lift]))), np.zeros((280, 420))
    for sy in (-0.375, -0.125, 0.125, 0.375):
        for sx in (-0.375, -0.125, 0.125, 0.375):
            v, u = (np.mgrid[:280, :420] + np.array([sy - 139.5, sx - 209.5])[:, None, None]) * 0.1
            (X, Y), (x, y) = ((q[:2] / q[2] for q in (np.tensordot(M, np.array([u, v, np.ones_like(u)]), 1) for M in planes)))
            val = np.full(u.shape, 0.14)
            for mx, my in MARKS:
                val[np.hypot(X - mx, Y - my) < 0.85] = 0.6
            val[(np.abs(x) < 18) & (np.abs(y) < 11)] = 0.78
            for cx, d in ((-pitch / 2, 8.0), (pitch / 2, 5.2)):
                val[np.hypot(x - cx, y + 1) < d / 2] = 0.14
            out += val / 16
    return ndimage.gaussian_filter(out, 0.8) + np.random.default_rng(seed).normal(0, 0.002, out.shape)


MARKS = [(x, y) for x in (-19.4, 19.4) for y in (-12.4, 12.4)]


def posed_run(photo, masters, tol=0.05, **more):
    geo = {"A": (8.0, {"circle": [119.5, 129.5, 40]}), "B": (5.2, {"circle": [299.5, 129.5, 26]}), "pitch": (18.0, {"between": ["A", "B"]})}
    items = [{"name": k, "master": m, "u_master": 0.001, "nominal": m, "tol": tol, **g} for k, (m, g) in geo.items()]
    places = [[209.5 + 10 * x, 139.5 + 10 * y, 8.5] for x, y in MARKS]
    return size.run(photo, items, master=masters, edge_tol=0.01, lens=0.0, **{"anchor": places, **more})


def posed_masters(distance):
    return [posed(i, distance=distance, shift=q) for i, q in enumerate([(0, 0), (0.07, -0.05), (-0.09, 0.03), (0.04, 0.08), (-0.02, -0.07)])]


@pytest.fixture(scope="module")
def from_300():
    return posed_masters(300.0)


@pytest.mark.parametrize("part, pitch", [((4.8, 0.0), 18.064), ((2.0, 180.0), 18.0), ((3.0, 60.0), 18.0), ((6.0, 0.0), 18.1)])
def test_a_part_that_leans_on_the_fixture_is_in_u(from_300, part, pitch):
    """Marks take out what the camera did. They say nothing of a part with a chip under one side, which is nearer there and looks shorter."""
    r = posed_run(posed(50, part=part, pitch=pitch), from_300)
    for name, true in (("A", 8.0), ("B", 5.2), ("pitch", pitch)):
        c = r["items"][name]
        assert abs(c["value"] - true) < c["U"] and c["verdict"] != ("NG" if abs(true - c["spec"]["nominal"]) < 0.05 else "OK")
    assert any("lean against the fixture" in q for q in r["notes"]) and "傾き" in size.say(r["items"]["pitch"]["reason"])


def test_a_part_that_lies_flat_is_still_judged_with_marks(from_300):
    for seed, pitch, verdict in ((60, 18.0, "OK"), (61, 18.01, "OK"), (62, 18.12, "NG")):
        r = posed_run(posed(seed, pitch=pitch, shift=(0.03, 0.06)), from_300)
        assert r["items"]["pitch"]["verdict"] == verdict and r["items"]["A"]["verdict"] == r["items"]["B"]["verdict"] == "OK"
        assert not any("lean" in q for q in r["notes"]) and abs(r["items"]["pitch"]["value"] - pitch) < r["items"]["pitch"]["U"] < 0.035
    wide = posed_run(posed(63, part=(2.0, 30.0)), from_300, tol=0.3)   # it leans, but the tolerance is wide
    assert wide["verdict"] == "OK"


@pytest.mark.parametrize("toward", [0.0, 130.0])
def test_marks_take_out_a_camera_that_is_tilted_and_near(toward):
    """The middle of a hole seen at an angle is not the middle of its picture: 0.03 mm in the distance of two holes at 45 mm and 3 degrees."""
    masters = posed_masters(45.0)
    for pitch, verdict in ((18.0, "OK"), (18.09, "NG")):
        r = posed_run(posed(70, camera=(3.0, toward), distance=45.0, pitch=pitch), masters)
        for name, true in (("A", 8.0), ("B", 5.2), ("pitch", pitch)):
            assert abs(r["items"][name]["value"] - true) < 0.01
        assert [r["items"][k]["verdict"] for k in ("A", "B", "pitch")] == ["OK", "OK", verdict]


def test_a_part_longer_by_what_the_tilt_hides_is_not_judged_without_marks_either():
    """Seen from far away a tilt only shortens; the outline and the distance of the holes look right, the holes are oval."""
    far = 1e5
    c = posed_run(posed(80, part=(6.0, 0.0), distance=far, pitch=18.0 / np.cos(np.radians(6.0))), posed_masters(far), anchor=None)["items"]["pitch"]
    assert c["verdict"] != "OK" and abs(c["value"] - 18.0 / np.cos(np.radians(6.0))) < c["U"]


@pytest.mark.parametrize("spec, value, verdict, word", [
    ({"nominal": 8.0, "tol": 0.2, "min": 7.995, "max": 8.005}, 7.9985, "unknown", "narrower"),      # was NG: each end broke another limit
    ({"min": 7.995, "max": 8.005}, 7.9985, "unknown", "narrower"),
    ({"nominal": 8.0, "tol": 0.02}, 8.1423, "NG", "outside"),                                        # was unknown: U is wider than the tolerance
    ({"nominal": 8.0, "tol": 0.02}, 7.85, "NG", "outside"),
    ({"nominal": 8.0, "tol": 0.2, "max": 8.05}, 8.1, "NG", "outside"),
    ({"nominal": 8.0, "tol": 0.2, "max": 8.05}, 8.04, "unknown", "limit lies inside"),
    ({"nominal": 8.0, "tol": 0.2, "max": 8.05}, 8.0, "OK", ""),
    ({"min": 7.9}, 8.0, "OK", ""), ({"min": 7.9}, 7.8, "NG", "outside"), ({"max": 8.0}, 8.01, "unknown", "limit lies inside")])
def test_the_limits_of_a_drawing_are_one_interval(spec, value, verdict, word):
    c = {"spec": spec, "value": value, "U": 0.025, "u_parts": {"edge form": 0.01}}
    size._limits(c)
    assert c["verdict"] == verdict and word in c["reason"]


def test_limits_that_leave_no_size_are_a_slip(master):
    with pytest.raises(ValueError, match="no size fits"):
        size.run(master[0], wanted(min=8.2), master=master)
