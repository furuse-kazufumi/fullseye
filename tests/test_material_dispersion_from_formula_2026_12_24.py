"""材料の分散の直し(作者の決定 2026-12-24): 分散式が覆う区間は微分を式から、数表だけで粗い区間は分散の op を断る。

1.3.1 では、n が数表(小数 3 桁、線形補間)の区間で 2 階微分を中心差分で取っていたので、Ge 2.05〜2.45 µm で
D の符号が 22 回、Si 1.37〜1.44 µm で 15 回反転し、水 1.3 µm の OCT の分散は 0 だった。n の値は変えない。
"""
import numpy as np
import pytest

import fiberoptics as F
import materials as M
import octscan as O


def _formula_D(name, lam_um):
    rec = M._record(name, "t")
    f = [d for d in rec["datasets"] if d["type"] == "formula"][0]
    g = lambda x: M._formula(f["formula"], f["coefficients"], x)                    # noqa: E731
    h = lam_um * 1e-3
    d2 = (g(lam_um + h) - 2 * g(lam_um) + g(lam_um - h)) / h ** 2
    return -(lam_um / F.LIGHT_C_UM_PER_PS) * d2 * 1e6


@pytest.mark.parametrize("name,lo,hi", [("GE", 2050.0, 2450.0), ("SI", 1370.0, 1440.0)])
def test_dispersion_comes_from_the_formula_where_one_covers(name, lo, hi):
    d = F.material_gvd(name, lo, hi, 41)
    assert int((np.diff(np.sign(d[:, 1])) != 0).sum()) == 0
    assert np.allclose(d[:, 1], _formula_D(name, d[:, 0] / 1000.0), rtol=1e-9)


def test_the_index_itself_does_not_change():
    rec = M._record("GE", "t")
    tab = M._rows([d for d in rec["datasets"] if d["type"] == "nk"][0])
    o = np.argsort(tab[:, 0])
    n = M.material_dispersion("GE", 2100.0, 2300.0, 3)[:, 1]
    assert np.allclose(n, np.interp([2.1, 2.2, 2.3], tab[o, 0], tab[o, 1]), rtol=0, atol=1e-12)


@pytest.mark.parametrize("call", [
    lambda: F.material_gvd("WATER", 1150.0, 1600.0, 11),
    lambda: F.material_gvd("SI", 1000.0, 1300.0, 11),
    lambda: O.oct_dispersion_broadening("WATER", 1.0, 1300.0, 50.0),
])
def test_coarse_tables_are_refused_with_the_usable_range(call):
    with pytest.raises(ValueError, match="too coarse for a dispersion") as e:
        call()
    assert "formula covers" in str(e.value)


def test_formula_materials_keep_their_values():
    # 式だけの材料(溶融石英・N-BK7)と、式の区間の水は前と同じ
    assert F.material_gvd("SILICA", 1270.0, 1274.0, 3)[1, 1] == pytest.approx(_formula_D("SILICA", np.array([1.272]))[0])
    r = O.oct_dispersion_broadening("WATER", 1.0, 1060.0, 50.0)
    assert r["gvd_fs2_per_mm"] == pytest.approx(-5.29, abs=0.01)


def test_group_index_in_a_table_region_is_unchanged():
    # 1 階(群屈折率)は数表の区間でも今までどおり(線形補間の差分)
    rec = M._record("SI", "t")
    lam = np.array([1.0])
    h = lam * 1e-3
    n = lambda x: M._nk(rec, x, "t")[0]                                              # noqa: E731
    old = n(lam) - lam * (n(lam + h) - n(lam - h)) / (2 * h)
    assert F.material_group_index("SI", 999.0, 1001.0, 3)[1, 1] == pytest.approx(old[0], rel=1e-12)


def test_user_curves_keep_their_interpolation_and_meet_the_same_rule():
    rec = M.material_from_curves()                       # 4 点、小数 6 桁
    n = M.material_dispersion(rec, 400.0, 1000.0, 3)[:, 1]
    assert np.allclose(n, [1.530849, np.interp(0.7, [0.4, 0.55, 0.7, 1.0], [1.530849, 1.518522, 1.513064, 1.507502]),
                           1.507502])
    d = F.material_gvd(rec, 500.0, 900.0, 5)[:, 1]
    assert np.isfinite(d).all() and (np.abs(d) > 1.0).all()   # 線形補間の折れ線の 0 ではない
    coarse = M.material_from_curves(n_curve=[(400, 1.53), (550, 1.52), (700, 1.51), (1000, 1.51)])
    with pytest.raises(ValueError, match="too coarse"):
        F.material_gvd(coarse, 500.0, 900.0, 5)
