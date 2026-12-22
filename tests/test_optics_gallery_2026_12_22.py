"""検算済みの光学の処方の見本集(``fullseye/optics_gallery/``)の門 / Gates for the verified optical prescriptions.

見本集の処方を 1 本ずつ読んで、次を確かめる / For every prescription in the gallery:

1. ``raytrace.lens_system`` でそのまま組めること / it builds with ``raytrace.lens_system`` as stored.
2. 近軸の EFL が出典の公表値と許容差の内で一致すること。許容差はこの試験の中で**測って**決める:
   硝材の屈折率を 1 面ずつ +2e-4 ずらした EFL の変化の和 + 出典の印刷の桁(R・厚さの最後の桁の半分)の
   変化の和 + 公表値の最後の桁の半分(数値で公表された物だけ)。閉形式(単レンズ・放物面鏡)は相対 1e-9。
   The paraxial EFL matches the published value within a tolerance that is *measured* here: the summed EFL change
   for a +2e-4 index shift of each glass, plus the summed change for half the last printed digit of every R and
   spacing, plus half the last digit of the published EFL when it was published as a number. Closed form: 1e-9.
   公表の BFL がある物も BFL を同じ作りの許容差で見る。閉形式の値はこの試験の中で式から計算し直す。
3. 許容差が空でないこと: 第 1 の屈折力のある面の R を 2 % 変えた処方は、同じ許容差で**外れる**。
   The tolerance is not vacuous: scaling the first powered radius by 1.02 must fall outside it.
4. 近軸の EFL・BFL を、この試験の中の独立の y-nu 追跡(``raytrace`` の近軸の関数を使わない)で再計算して一致する。
   An independent y-nu trace written here reproduces ``paraxial_trace``.
5. ``lens_section_drawing`` → ``drawing_svg`` → ``svg_entities`` で読み戻した図の面の数と全長(鏡の系は光路長)と
   像面の位置が処方と一致し、描いた光線が 1 本もケラレていない。
   The drawing read back from the SVG has the prescription's surfaces, total length (path length for mirrors)
   and image position, and no drawn ray is vignetted.
6. JSON に書いた実測値(``measured_2026_12_22``)がこの実行の値と一致し、索引(README.md)と頁(.md)がそろう。
"""
import json
import math
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import optdraw as OD  # noqa: E402
import raytrace as RT  # noqa: E402

GALLERY = os.path.join(ROOT, "fullseye", "optics_gallery")
#: 見本集の処方の名前(索引と同じ順)/ the gallery entries, in index order.
NAMES = ["planoconvex_nbk7_f100", "biconvex_nbk7_f100", "achromat_telescope_48in_f8", "cooke_triplet_geiser_f50_f4",
         "tessar_4in_f4p5", "triplet_field_corrector_5in_f3p5", "double_gauss_us2784643_f100_f1p7",
         "paraboloid_mirror_f100_f2", "hubble_ritchey_chretien_f24"]
#: 硝材の屈折率のずれ(カタログの版・代替の硝材の差の上限として)/ index shift used for the glass term.
DN_GLASS = 2e-4


def _load(name):
    with open(os.path.join(GALLERY, name + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


def _surfaces(doc):
    return [dict(s) for s in doc["lens_system"]["surfaces"]]


def _build(doc, surfaces=None):
    kw = dict(doc["lens_system"])
    if surfaces is not None:
        kw["surfaces"] = surfaces
    return RT.lens_system(**kw)


def _is_glass(n):
    return not (isinstance(n, (int, float)) and float(n) == 1.0)


def _with_index_offset(n, delta):
    g = RT.glass_catalog(n) if isinstance(n, str) else dict(n)
    g = dict(g)
    g["offset"] = float(g.get("offset", 0.0)) + delta
    return g


def _paraxial(doc, surfaces=None):
    p = RT.paraxial_trace(_build(doc, surfaces))
    return p["efl"], p["bfl"]


def _bounds(doc, which):
    """(glass term, rounding term) of *which* ("efl" / "bfl"): summed |change| / 硝材の項と丸めの項。"""
    k = 0 if which == "efl" else 1
    base = _paraxial(doc)[k]
    glass = 0.0
    for i, s in enumerate(_surfaces(doc)):
        if _is_glass(s["n"]) and not s.get("mirror"):
            srf = _surfaces(doc)
            srf[i]["n"] = _with_index_offset(s["n"], DN_GLASS)
            glass += abs(_paraxial(doc, srf)[k] - base)
    rnd = 0.0
    pd = doc["printed_decimals"]
    if pd is not None:
        n = len(doc["lens_system"]["surfaces"])
        for i, s in enumerate(_surfaces(doc)):
            if s["R"] != "inf":
                srf = _surfaces(doc)
                srf[i]["R"] = float(s["R"]) + 0.5 * 10.0 ** -pd["R"] * pd["unit_mm"]
                rnd += abs(_paraxial(doc, srf)[k] - base)
            if i < n - 1:
                srf = _surfaces(doc)
                srf[i]["t"] = float(s["t"]) + 0.5 * 10.0 ** -pd["t"] * pd["unit_mm"]
                rnd += abs(_paraxial(doc, srf)[k] - base)
    return glass, rnd


def _tolerance(doc, which="efl"):
    """測った許容差(mm)/ the measured tolerance in mm."""
    pub = doc["published"]
    if pub["efl_kind"] == "closed_form":
        return 1e-9 * abs(pub[which + "_mm"])
    glass, rnd = _bounds(doc, which)
    half = 0.0
    if which == "efl" and pub["efl_kind"] == "numeric":
        half = 0.5 * 10.0 ** -pub["efl_printed_decimals"]
    return glass + rnd + half


def _closed_form(doc):
    """閉形式の EFL・BFL をここで式から計算する / the textbook closed forms, recomputed here."""
    lsd = doc["lens_system"]
    s = lsd["surfaces"]
    if doc["kind"] == "paraboloid_mirror":
        assert s[0]["mirror"] and s[0]["k"] == -1.0
        return abs(s[0]["R"]) / 2.0, abs(s[0]["R"]) / 2.0
    n = RT.refractive_index(s[0]["n"], lsd.get("wavelength_um", RT.WL_D))
    r1, t = float(s[0]["R"]), float(s[0]["t"])
    if doc["kind"] == "singlet_planoconvex":
        assert s[1]["R"] == "inf"
        f = r1 / (n - 1.0)                                # 平面があれば厚さに依らない
        return f, f - t / n
    assert doc["kind"] == "singlet_biconvex"
    r2 = float(s[1]["R"])
    f = 1.0 / ((n - 1.0) * (1.0 / r1 - 1.0 / r2 + (n - 1.0) * t / (n * r1 * r2)))
    return f, f * (1.0 - (n - 1.0) * t / (n * r1))


def _ynu(doc):
    """独立の y-nu 近軸追跡 / an independent y-nu paraxial trace -> (|EFL|, |BFL|)."""
    lsd = doc["lens_system"]
    wl = lsd.get("wavelength_um", RT.WL_D)
    y, nu, n = 1.0, 0.0, 1.0
    surf = lsd["surfaces"]
    for i, s in enumerate(surf):
        c = 0.0 if s["R"] == "inf" else 1.0 / float(s["R"])
        if s.get("mirror"):
            n2 = -n
        else:
            n2 = math.copysign(RT.refractive_index(s["n"], wl), n)
        nu = nu - y * (n2 - n) * c
        n = n2
        if i < len(surf) - 1:
            y = y + float(s["t"]) * math.copysign(1.0, n) * nu / n      # 鏡の後は −z へ進む(符号つきの間隔)
    u = nu / n
    return abs(1.0 / u), abs(y / u)


def _first_powered(doc):
    for i, s in enumerate(doc["lens_system"]["surfaces"]):
        if s["R"] != "inf":
            return i
    raise AssertionError("no powered surface")


@pytest.fixture(scope="module", params=NAMES)
def entry(request):
    doc = _load(request.param)
    return doc, _build(doc)


def test_gallery_has_every_entry_and_nothing_else():
    on_disk = sorted(f[:-5] for f in os.listdir(GALLERY) if f.endswith(".json"))
    assert on_disk == sorted(NAMES)
    assert len(on_disk) == 9
    pages = sorted(f[:-3] for f in os.listdir(GALLERY) if f.endswith(".md") and f != "README.md")
    assert pages == sorted(NAMES)


def test_builds_and_matches_its_ledger(entry):
    doc, system = entry
    p = RT.paraxial_trace(system)
    m = doc["measured_2026_12_22"]
    assert len(system["surfaces"]) == m["n_surfaces"]
    assert abs(p["efl"] / m["efl_mm"] - 1.0) < 1e-7
    assert abs(p["bfl"] / m["bfl_mm"] - 1.0) < 1e-7
    assert abs(p["fno"] / m["fno"] - 1.0) < 1e-6
    assert abs(sum(s["t"] for s in system["surfaces"]) - m["vertex_to_image_mm"]) < 1e-6


def test_every_entry_names_a_source(entry):
    doc, _ = entry
    src = doc["published"]["sources"]
    assert src and all(isinstance(s, str) and len(s) > 40 for s in src), doc["name"]


def test_independent_ynu_trace_agrees(entry):
    doc, system = entry
    p = RT.paraxial_trace(system)
    efl, bfl = _ynu(doc)
    assert abs(efl / abs(p["efl"]) - 1.0) < 1e-10
    assert abs(bfl / abs(p["bfl"]) - 1.0) < 1e-10
    assert p["efl"] > 0.0 and p["bfl"] > 0.0          # 実像を結ぶ正の系だけを載せている


def test_efl_matches_published_within_measured_tolerance(entry):
    doc, system = entry
    pub = doc["published"]["efl_mm"]
    tol = _tolerance(doc, "efl")
    efl = RT.paraxial_trace(system)["efl"]
    assert abs(efl - pub) <= tol, (doc["name"], efl, pub, tol)
    assert tol < 5e-3 * pub                           # 0.5 % より緩い許容差は検算にならない


@pytest.mark.parametrize("name", [n for n in NAMES if _load(n)["published"]["efl_kind"] == "closed_form"])
def test_closed_form_values_are_the_formula(name):
    """閉形式の公表値は JSON の数ではなく、ここで式から計算した値と比べる。"""
    doc = _load(name)
    f, b = _closed_form(doc)
    assert abs(doc["published"]["efl_mm"] / f - 1.0) < 1e-9
    assert abs(doc["published"]["bfl_mm"] / b - 1.0) < 1e-9
    p = RT.paraxial_trace(_build(doc))
    assert abs(p["efl"] / f - 1.0) < 1e-9 and abs(p["bfl"] / b - 1.0) < 1e-9


def test_tolerance_is_not_vacuous(entry):
    doc, _ = entry
    i = _first_powered(doc)
    srf = _surfaces(doc)
    srf[i]["R"] = 1.02 * float(srf[i]["R"])
    efl = RT.paraxial_trace(_build(doc, srf))["efl"]
    assert abs(efl - doc["published"]["efl_mm"]) > _tolerance(doc, "efl"), doc["name"]


@pytest.mark.parametrize("name", [n for n in NAMES if _load(n)["published"]["bfl_mm"] is not None])
def test_bfl_matches_published_where_published(name):
    doc = _load(name)
    bfl = RT.paraxial_trace(_build(doc))["bfl"]
    assert abs(bfl - doc["published"]["bfl_mm"]) <= _tolerance(doc, "bfl"), (name, bfl)


def test_published_bfl_count():
    assert sum(_load(n)["published"]["bfl_mm"] is not None for n in NAMES) == 4


@pytest.mark.parametrize("name", [n for n in NAMES if _load(n)["published"].get("epd_mm")])
def test_fnumber_from_published_pupil(name):
    """入射瞳径が公表されている物は、F 値 = EFL / 入射瞳径 が公表の F 値と 0.1 % で合う(ap はその瞳径から決めた)。
    Double Gauss の公表 f/1.7 は 2 桁の丸め(100.2 / 58.941 = 1.700)なので 0.1 % に収まる。"""
    doc = _load(name)
    p = RT.paraxial_trace(_build(doc))
    assert abs(2.0 * p["ep_radius"] - doc["published"]["epd_mm"]) < 1e-5
    assert abs(p["efl"] / doc["published"]["epd_mm"] / doc["published"]["fno"] - 1.0) < 1e-3


def _texts(ents, key):
    out = []
    for e in ents:
        if e["type"] == "text":
            m = re.search(r"\b%s (-?\d+\.\d+)" % key, e["text"])
            if m:
                out.append(float(m.group(1)))
    return out


def test_drawing_reads_back_surfaces_length_and_image(entry):
    doc, system = entry
    d = OD.lens_section_drawing(system)
    ents = OD.svg_entities(OD.drawing_svg(d))["entities"]
    surf = system["surfaces"]
    mirror = any(s["mirror"] for s in surf)
    drawn = {int(e["tag"].split(":")[1]) for e in ents if str(e.get("tag", "")).startswith("surface:")}
    # 屈折の系で空気中の平面の絞りは面ではなく絞りの記号で描かれる(鏡の系はダミー面も面として描かれる)
    stop_only = {i for i, s in enumerate(surf) if i == system["stop"] and s["R"] == RT.INF and not mirror
                 and not _is_glass(s["n"]) and (i == 0 or not _is_glass(surf[i - 1]["n"]))}
    assert drawn | stop_only == set(range(len(surf))) and not (drawn & stop_only), (drawn, stop_only)
    assert d["values"]["rays_vignetted"] == 0
    assert sum(1 for e in ents if str(e.get("tag", "")).startswith("ray:")) >= 3
    length = sum(s["t"] for s in surf)
    img = [e for e in ents if e.get("tag") == "image"]
    assert len(img) == 1
    if mirror:
        path = _texts(ents, "PATH")
        assert path and all(abs(v - length) <= 0.005 + 1e-9 for v in path), path
        z_img, sgn = 0.0, 1.0
        for s in surf:
            if s["mirror"]:
                sgn = -sgn
            z_img += sgn * s["t"]
    else:
        oal = _texts(ents, "OAL")                      # 寸法線と諸元の行の 2 か所に書かれる
        assert len(oal) == 2 and all(abs(v - length) <= 0.005 + 1e-9 for v in oal), oal
        assert abs(d["values"]["total_track"] - length) < 1e-9
        z_img = length
    assert abs(img[0]["points"][0][0] - z_img) < 1e-5 and abs(img[0]["points"][1][0] - z_img) < 1e-5


def test_index_and_pages_name_every_entry():
    with open(os.path.join(GALLERY, "README.md"), encoding="utf-8") as fh:
        idx = fh.read()
    n = 0
    for name in NAMES:
        assert "(%s.md)" % name in idx and "%s.json" % name in idx, name
        with open(os.path.join(GALLERY, name + ".md"), encoding="utf-8") as fh:
            page = fh.read()
        assert name + ".json" in page and "EFL" in page
        doc = _load(name)
        # 頁に書いた公表値と実測の EFL(小数 3 桁)が JSON と食い違わない
        assert ("%.3f" % doc["measured_2026_12_22"]["efl_mm"]) in page, name
        n += 1
    assert n == len(NAMES) == 9


@pytest.mark.parametrize("name", NAMES)
def test_page_drawing_example_runs(name, tmp_path, monkeypatch):
    """頁の「図の作り方」の例をそのまま走らせ、SVG が書けて読み戻せる / the page's example runs as written."""
    with open(os.path.join(GALLERY, name + ".md"), encoding="utf-8") as fh:
        blocks = re.findall(r"```python\n(.*?)```", fh.read(), re.S)
    assert len(blocks) == 1, name
    monkeypatch.chdir(tmp_path)
    exec(compile(blocks[0], name + ".md", "exec"), {"__name__": "__optics_gallery_page__"})
    with open(tmp_path / (name + ".svg"), encoding="utf-8") as fh:
        ents = OD.svg_entities(fh.read())["entities"]
    assert any(str(e.get("tag", "")).startswith("surface:") for e in ents)
