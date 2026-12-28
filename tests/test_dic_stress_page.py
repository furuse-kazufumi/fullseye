# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""照明・縁・公開例の回帰 / Lighting, edge, and published example regressions."""

import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

import fullseye as fs
from examples import poc_dic_stress as poc


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs/pocs/dic-stress.md"


@pytest.fixture(scope="module")
def tension():
    trial = poc.SpeckleTrial(280, contrast=0.30)
    slope = 100e6 / poc.YOUNG_PA
    photos = trial.pair(lambda x, y: (slope * x, -poc.POISSON * slope * y),
                        lambda x, y: np.ones_like(x, dtype=bool), angle=0.3, shift=(2, 1))
    a, b = poc._noisy_photos(photos, 42, 0.01)
    x, y = trial.x, trial.y
    core = (np.abs(x) < 100) & (np.abs(y) < 100)
    spot = np.exp(-((x - 20)**2 + (y + 15)**2) / (2 * 5**2))
    return a, b, x, y, core, spot


def _measure(a, b, region):
    d = fs.dic_displacement(a, b, region=region)
    strain = fs.strain_from_displacement(d["u"], d["v"], 41, "green", region=region)
    return d, fs.stress_from_strain(*strain, poc.YOUNG_PA, poc.POISSON, "plane_stress", poc.YIELD_PA)


@pytest.mark.parametrize("change", ("gain", "offset", "gradient", "shadow", "rgb"))
def test_local_lighting_preserves_signed_tension(tension, change):
    a, b, x, y, core, _ = tension
    region = np.ones_like(a, dtype=bool)
    _, baseline = _measure(a, b, region)
    if change == "gain":
        b = 1.10 * b
    elif change == "offset":
        b = b + 0.08
    elif change == "gradient":
        b = b * (1 + 0.10 * x / 140)
    elif change == "shadow":
        b = b * (1 - 0.30 * np.exp(-((x - 20)**2 + (y + 15)**2) / (2 * 50**2)))
    elif change == "rgb":
        tint = np.array([1.0, 0.92, 0.80])
        a, b = (np.round(q[..., None] * tint * 255).astype(np.uint8) for q in (a, 1.10 * b + 0.03))
    _, stress = _measure(a, b, region)
    good = core & stress["valid"]
    assert good.sum() > 0.99 * core.sum() > 30_000
    assert np.median(stress["sx"][good]) / 1e6 == pytest.approx(100, abs=4)
    assert np.median(stress["sy"][good]) / 1e6 == pytest.approx(0, abs=4)
    assert np.median(stress["txy"][good]) / 1e6 == pytest.approx(0, abs=4)
    assert np.percentile(stress["von_mises"][good], 95) <= 1.1 * np.percentile(
        baseline["von_mises"][core & baseline["valid"]], 95)


@pytest.mark.parametrize("change", ("highlight", "clipping", "gamma"))
def test_unmatched_light_removes_stress_where_flagged(tension, change):
    a, b, x, y, core, spot = tension
    region = np.ones_like(a, dtype=bool)
    affected = spot > 0.5
    if change == "highlight":
        b = b + 0.45 * spot
    elif change == "clipping":
        b = np.minimum(b + spot, 1.0)
    elif change == "gamma":
        b = b**1.3
        affected = core
    flow, stress = _measure(a, b, region)
    assert affected.sum() > 50
    assert flow["lighting_failed"][affected].all()
    assert np.isnan(flow["u"][affected]).all() and np.isnan(flow["v"][affected]).all()
    assert np.isnan(stress["von_mises"][affected]).all()
    share = 100 * flow["lighting_failed"].mean()
    text = [n for n in flow["notes"] if "lighting_failed" in n]
    assert len(text) == (share > 1)
    assert share <= 1 or (f"{share:.1f} %" in text[0] and "out of focus" in text[0])
    assert share > 1 or change != "gamma"
    if change != "gamma":
        distant = core & (np.hypot(x - 20, y + 15) > 60)
        assert stress["valid"][distant].sum() > 20_000
        assert np.median(stress["von_mises"][distant & stress["valid"]]) / 1e6 == pytest.approx(100, abs=7)


def test_uniform_tension_marks_hole_mask_and_image_edges():
    y, x = np.mgrid[:100, :120]
    region = (x >= 12) & ((x - 68)**2 + (y - 50)**2 >= 10**2)
    strain = fs.strain_from_displacement(0.001 * x, -0.00033 * y, 21, "infinitesimal", region=region)
    s = fs.stress_from_strain(*strain, poc.YOUNG_PA, poc.POISSON, "plane_stress", poc.YIELD_PA,
                              region=region.astype(np.uint8) * 255, strain_window=21)
    edge = s["near_edge"]
    assert s["valid"].shape == edge.shape == region.shape and edge.dtype == bool
    assert edge[9, 42] and not edge[10, 42]    # 画像端 / Image edge
    assert edge[30, 21] and not edge[30, 22]   # マスク境界 / Mask boundary
    assert edge[50, 49] and not edge[50, 48]   # 穴 / Hole
    assert not edge[~region].any()
    good = edge & s["valid"]
    assert good.sum() > 2_000
    np.testing.assert_allclose(s["sx"][good] / 1e6, 70, rtol=0, atol=1e-9)
    assert "uniform tension" in " ".join(s["notes"])


def test_sound_photographs_bring_no_lighting_note(tension):
    """正常な写真の 1 % 以下の印では文を出さない / A few flagged windows are normal and not worth a note."""
    a, b, x, y, *_ = tension
    b = b + 0.6 * ((np.abs(x - 20) < 2) & (np.abs(y) < 2))      # ほこり 1 粒 / One speck of dust
    flow = fs.dic_displacement(a, b, region=np.ones_like(a, dtype=bool))
    assert 0 < flow["lighting_failed"].mean() < 0.01
    assert "lighting_failed" not in " ".join(flow["notes"])


def test_edge_band_follows_the_larger_window():
    zero, region = np.zeros((90, 90)), np.ones((90, 90), dtype=bool)

    def band(**windows):
        s = fs.stress_from_strain(zero, zero, zero, 70e9, 0.3, "plane_stress", 1e8, region=region, **windows)
        return int(s["near_edge"][45].argmin()), " ".join(s["notes"])

    assert band(strain_window=21, displacement_window=41)[0] == 20
    assert band(strain_window=41, displacement_window=21)[0] == 20
    width, notes = band(strain_window=21)
    assert width == 10 and "Pass displacement_window too" in notes
    with pytest.raises(ValueError, match="needs region"):
        fs.stress_from_strain(0.0, 0.0, 0.0, 70e9, 0.3, "plane_stress", 1e8, displacement_window=21)


def test_page_code_runs_on_png_files(tension, tmp_path, monkeypatch):
    """手順書のコードを、自分の PNG で文字どおり動かす / The code of the page, word for word, on PNG files."""
    a, b, x, y, *_ = tension
    region = np.hypot(x, y) >= 40
    for name, picture in (("reference", a), ("loaded", b), ("reference-mask", region)):
        Image.fromarray(np.rint(255 * np.clip(picture, 0, 1)).astype(np.uint8)).save(tmp_path / f"{name}.png")
    code = PAGE.read_text(encoding="utf-8").split("```python\n")
    monkeypatch.chdir(tmp_path)
    space = {}
    for block in code[1:3]:
        exec(block.split("```")[0], space)
    assert np.median(space["maps"]["sx_mpa"][space["shown"]]) == pytest.approx(100, abs=6)
    picture = np.asarray(Image.open(tmp_path / "stress-map.png").convert("RGB")).astype(int)
    assert picture.shape == (280, 390, 3)
    grey = np.abs(picture[:, :280] - (166, 171, 181)).max(axis=2) <= 1
    np.testing.assert_array_equal(grey, space["s"]["near_edge"])
    assert (picture[130:150, 130:150] == 255).all()
    coloured = picture[:, :280][space["shown"]]
    assert np.ptp(coloured, axis=0).max() > 60 and (np.ptp(coloured, axis=1) > 20).mean() > 0.95


def test_page_reports_real_no_load_floor_and_requires_matched_handling():
    text = PAGE.read_text(encoding="utf-8")
    evidence = text.split("### 無荷重の実写 / Real unloaded photographs", 1)
    assert len(evidence) == 2
    section = evidence[1].split("\n## ", 1)[0]
    assert "10.5281/zenodo.13375616" in section and "CC BY 4.0" in section
    assert "27 MPa" in section and "73 MPa" in section and "21–39%" in section
    assert "in-plane normal stress" in section and "same handling as the loaded pair" in section


def test_exhibit_archives_current_grey_edge_band(tmp_path):
    manifest = json.loads((ROOT / "docs/pocs/exhibits.json").read_text(encoding="utf-8"))
    entry = next(r for r in manifest["exhibits"] if r["id"] == "poc_dic_stress")
    archived = ROOT / "docs" / entry["media_path"]
    rendered = tmp_path / "stress.png"
    with Image.open(archived) as image:
        a = np.asarray(image.convert("RGB"))
    grey = (166, 171, 180)
    old_band = np.all(a == grey, axis=-1)
    assert old_band.sum() > 20_000
    poc.coverage_trial(figure=rendered)
    with Image.open(rendered) as image:
        new_band = np.all(np.asarray(image.convert("RGB")) == grey, axis=-1)
    assert new_band.sum() == old_band.sum()
    np.testing.assert_array_equal(old_band[old_band.any(axis=1)], new_band[new_band.any(axis=1)])
