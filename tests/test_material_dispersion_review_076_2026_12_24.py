"""材料の分散の直しの独立レビュー(R119_DISP-1〜-5・-7・-M1)。

数表だけの区間の 2 階微分は、窓の幅を選んで当てた多項式から取り、見積もった誤差が値の 10 % を超え、しかも
2 ps/(nm·km) を超えれば断る。表の端に近く両側に窓が取れない所、2・3 行の曲線も断る。式が覆う波長は、差分の点が
式の区間の端を少し越えても式から。
"""
import numpy as np
import pytest

import fiberoptics as F
import materials as M
import octscan as O


def _formula(name):
    rec = M._record(name, "t")
    return [d for d in rec["datasets"] if d["type"] == "formula"][0]


def _true_gvd(name, lam_um):
    f = _formula(name)
    h = 1e-4
    g = M._formula(f["formula"], f["coefficients"], np.array([lam_um - h, lam_um, lam_um + h]))
    return -(lam_um / F.LIGHT_C_UM_PER_PS) * (g[0] - 2 * g[1] + g[2]) / h ** 2 * 1e6


def _curve(name, w_nm, decimals):
    f = _formula(name)
    n = np.round(M._formula(f["formula"], f["coefficients"], np.asarray(w_nm) / 1000.0), decimals)
    return M.material_from_curves(n_curve=list(zip(np.asarray(w_nm, float), n)))


@pytest.mark.parametrize("rows", [
    [(400.0, 1.53), (1000.0, 1.5)],
    [(486.13, 1.52238), (587.56, 1.51680), (656.27, 1.51432)],
])
def test_two_or_three_rows_are_refused_not_fabricated(rows):
    # R119_DISP-1: 2・3 行の曲線で、階数の足りない 3 次式から作った分散を返していた
    with pytest.raises(ValueError, match="too close to an end of the table, or the table has too few rows"):
        F.material_gvd(M.material_from_curves(n_curve=rows), 500, 640, 3)


def test_the_bundled_four_row_example_is_refused():
    # R119_DISP-2: 同梱の 4 点の例は、N-BK7 と符号まで違う値を返していた
    with pytest.raises(ValueError, match="tabulated index"):
        F.material_gvd(M.material_from_curves(), 500, 900, 5)


def test_returned_dispersion_of_rounded_curves_is_within_twenty_percent():
    # R119_DISP-2: 断らずに返した値が 13〜95 % ずれ、符号も逆があった
    rng = np.random.default_rng(7)
    names = ["N-BK7", "SILICA", "P-SF68", "CAF2", "PMMA", "POLYCARBONATE", "SAPPHIRE_O", "N-SF11"]
    names = [n for n in names if n in M.MATERIALS]
    got = bad = 0
    for trial in range(40):
        name = names[trial % len(names)]
        lo, hi = _formula(name)["range_um"]
        a = rng.uniform(max(lo, 0.45), min(hi, 1.6) - 0.3)
        b = min(min(hi, 1.6), a + rng.uniform(0.3, 0.8))
        step = float(rng.choice([0.005, 0.01, 0.02, 0.05]))
        rec = _curve(name, np.arange(a, b + 1e-9, step) * 1000, int(rng.choice([4, 5, 6, 7])))
        for x in np.linspace(a, b, 6)[1:-1]:
            try:
                d = F.material_gvd(rec, x * 1000, x * 1000 + 1e-6, 2)[0, 1]
            except ValueError:
                continue
            got += 1
            t = _true_gvd(name, x)
            bad += abs(d - t) > max(0.2 * abs(t), 2.0)
    assert got >= 40 and bad == 0


def test_denser_data_is_not_refused_more_readily():
    # R119_DISP-5: 点の多い曲線ほど断られた(P-SF68 を 5 nm ごと、小数 6 桁)
    rec = _curve("P-SF68", np.arange(800, 1401, 5.0), 6)
    got = F.material_gvd(rec, 900, 1300, 5)[:, 1]
    truth = [_true_gvd("P-SF68", x / 1000) for x in np.linspace(900, 1300, 5)]
    assert np.allclose(got, truth, rtol=0.03)


def test_an_exactly_linear_or_constant_curve_gives_zero():
    # R119_DISP-M1: 直線・一定の n で、正しい答え D = 0 を断るか、でたらめな値を返していた
    for slope in (-1.234567891e-4, 0.0):
        rec = M.material_from_curves(n_curve=[(w, 1.6 + slope * (w - 500)) for w in range(400, 1001, 50)])
        assert np.allclose(F.material_gvd(rec, 600, 800, 5)[:, 1], 0.0, atol=1e-6)


def test_a_linear_curve_rounded_to_three_decimals_is_refused_with_its_uncertainty():
    # R121_DISP-2: 傾き 1e-4 の直線は 3 桁に丸めても丸めが値を変えない(正確な直線で、分散 0 を返す)。丸めの見える
    # 傾きで、丸めた直線の分散が分からない事を見る
    rec = M.material_from_curves(n_curve=[(w, round(1.6 - 1.234e-4 * (w - 500), 3)) for w in range(400, 1001, 50)])
    with pytest.raises(ValueError, match=r"known only to about \+-\d"):
        F.material_gvd(rec, 600, 800, 5)


def test_the_water_seam_uses_the_formula_up_to_its_end():
    # R119_DISP-3: 式の区間の終わりの手前で、古いでたらめな値(82511)が残っていた
    d = F.material_gvd("WATER", 1000, 1128.5, 5)[:, 1]
    assert np.allclose(d, [_true_gvd("WATER", x / 1000) for x in np.linspace(1000, 1128.5, 5)], rtol=1e-4)
    gi = F.material_group_index("WATER", 1126, 1128.9, 11)[:, 1]
    assert np.ptp(gi) < 1e-3
    oct_ = [O.oct_dispersion_broadening("WATER", 1.0, x, 50.0)["gvd_fs2_per_mm"] for x in (1124.0, 1126.0, 1128.0)]
    assert np.all(np.diff(oct_) < 0) and max(abs(v) for v in oct_) < 50


def test_the_start_of_a_formula_range_is_not_refused():
    # R119_DISP-4: 式の区間の始め(Ge 2000 nm、Si 1357 nm)を断っていた
    d = F.material_gvd("GE", 2000, 14000, 5)[:, 1]
    assert d[0] == pytest.approx(_true_gvd("GE", 2.0), rel=1e-4)
    O.oct_dispersion_broadening("GE", 1.0, 2003.0, 50.0)
    O.oct_dispersion_broadening("SI", 1.0, 1357.0, 50.0)


def test_the_oct_op_takes_the_record_the_refusal_suggests():
    # R119_DISP-7: 断りの文が勧める material_from_sellmeier の記録を、OCT の op が受けなかった
    r = O.oct_dispersion_broadening(M.material_from_sellmeier(), 1.0, 840.0, 50.0)
    assert r["gvd_fs2_per_mm"] == pytest.approx(O.oct_dispersion_broadening("N-BK7", 1.0, 840.0, 50.0)["gvd_fs2_per_mm"])


def test_a_repeated_table_row_does_not_refuse_by_itself():
    # タングステンの表は 0.07755 um の行が重なっている。重なりで落ちない(断るなら丸めと窓の理由で)
    for lo, hi in ((77.0, 78.0), (1000.0, 1001.0)):
        try:
            F.material_gvd("W", lo, hi, 2)
        except ValueError as e:
            assert "tabulated index" in str(e) and "distinct" not in str(e)
    assert np.allclose(F.material_group_index("W", 500, 600, 3)[:, 1], [1.9936954, 3.47117593, 2.54398966], atol=1e-6)
